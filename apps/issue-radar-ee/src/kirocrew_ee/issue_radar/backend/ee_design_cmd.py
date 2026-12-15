"""``ee-design``: the design chat's one way to ask the gateway for a write (issues
plan D2; ``docs/modules/identities.md``, "The design chat acts as the person").

The chat holds nothing. ``ee-design push|propose|status`` is one more name of the
role shim: it works out WHICH design is asking from the folder it runs in (a
design clone, below a folder with the gateway's marker), writes a request into
``<EE home>/design-inbox/<binding>/<number>/`` and waits for the answer. The
gateway's loop takes the request and does the work in ``ee_design``; the person's
token is read there, in the gateway, and never reaches this side.

What this is and is not: the folder is bookkeeping, not proof of who calls. Any
process of the same OS user can write the same request file. What a caller gets
is bounded by the rules of the push in ``ee_design``, whoever it is.

This module is imported by the shim process, so its top level needs only the
standard library, ``ee_creds`` and ``ee_crew_inbox`` (file helpers); the gateway
half imports ``ee_design`` lazily.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import contextvars
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any

from . import ee_creds
from . import ee_crew_inbox as _files  # the same private-file helpers and limits

logger = logging.getLogger("kirocrew.app.issue-radar-ee.design-inbox")

DESIGN_CLI = "ee-design"
DESIGN_MARKER = ".ee-design"
COMMANDS = ("push", "propose", "status")
#: #583: a proposal of 24 steps of 8000 characters each (`ee_design.MAX_PARTS`,
#: `ee_design.MAX_PART_TEXT`): up to four bytes a character in UTF-8, as `client_call` sends it,
#: with room for the titles and the rest.
MAX_REQUEST = 2 * 1024 * 1024
POLL_SECS = 0.25
#: A push fetches and pushes; the client waits a little longer than the gateway works.
REQUEST_TIMEOUT_SECS = 240.0
CLIENT_TIMEOUT_SECS = REQUEST_TIMEOUT_SECS + 20
STALE_SECS = CLIENT_TIMEOUT_SECS + 10
CONCURRENCY = 4
_RID_RE = re.compile(r"^[0-9a-f]{32}$")
_NUMBER_RE = re.compile(r"^[1-9][0-9]{0,9}$")

USAGE = (
    "usage: ee-design push                     publish the design: this clone's current commit, to its feature branch\n"
    "       ee-design propose '<json>'         record the design file and its steps; or the JSON on stdin:\n"
    "                                          {\"design_path\": \"docs/designs/x.md\", \"parts\": [{\"title\": \"...\", \"text\": \"...\", \"after\": []}]}\n"
    "                                          after: the numbers of the steps it comes after, [] when it waits for nothing\n"
    "       ee-design status                   the design's state, branch and steps\n"
    "Run it from the design's clone: the folder says which design it is."
)

#: The three refusals a design chat meets, each as two plain sentences: what is
#: refused, and what the person does instead (issues plan, view 11). One table for
#: the shim (a plain ``git push``, an approval, a merge) and the gateway.
REFUSALS = {
    "push_default": "I cannot push to {branch} as you. This chat publishes only the design, on its own feature "
                    "branch, with `ee-design push`; open a merge request from that branch, and it is merged after "
                    "an approval.",
    "push_protected": "I cannot push to {branch} as you: that branch is protected on the code host. Choose a "
                      "feature branch name that no protection covers (`git switch -c feature/<other-name>`) and run "
                      "`ee-design push` again.",
    "push_plain": "I cannot push with `git push` as you. This chat publishes only the design, on its own feature "
                  "branch: commit the design file and run `ee-design push`.",
    "approve": "I cannot approve a merge request as you. An approval has to come from a person. Open {item} and "
               "approve it there.",
    "merge": "I cannot merge. After you approve, the merger merges it on its own, usually within a minute.",
}


def ws_root() -> Path:
    return ee_creds.ee_home() / "design_ws"


def inbox_root() -> Path:
    return ee_creds.ee_home() / "design-inbox"


def _real_dir(path: Path) -> bool:
    return path.is_dir() and not os.path.islink(path)


def read_marker(binding: str, number: str | int) -> dict[str, Any] | None:
    """The marker of design *binding*/*number*: a regular file of this user, below
    real directories, never through a link; ``None`` otherwise."""
    d = ws_root() / binding / str(number)
    if not (_real_dir(ws_root()) and _real_dir(d.parent) and _real_dir(d)):
        return None
    raw = _files._read_file(d / DESIGN_MARKER, 4096)
    try:
        doc = json.loads(raw.decode("utf-8")) if raw is not None else None
    except (UnicodeDecodeError, ValueError):
        return None
    ok = isinstance(doc, dict) and doc.get("binding") == binding and str(doc.get("number")) == str(number) \
        and isinstance(doc.get("id"), str)
    return doc if ok else None


def design_of(cwd: str) -> tuple[str, str] | None:
    """``(binding, number)`` when *cwd* is inside a design clone
    (``design_ws/<binding>/<number>/repo``) whose folder carries a marker."""
    try:
        parts = Path(os.path.realpath(cwd)).relative_to(os.path.realpath(ws_root())).parts
    except ValueError:
        return None
    if len(parts) < 3 or parts[2] != "repo" or not ee_creds.REF_RE.match(parts[0]) or not _NUMBER_RE.match(parts[1]):
        return None
    return (parts[0], parts[1]) if read_marker(parts[0], parts[1]) is not None else None


# ------------------------------------------------------------- refusals in a design clone


def _item(tool: str, args: list[str]) -> str:
    """How the chat named the merge request: ``!58`` / ``#58``, else a plain word."""
    number = next((a for a in args[2:] if a.isdigit()), "")
    if not number:
        return "the merge request"
    return f"!{number}" if tool == "glab" else f"#{number}"


def forge_refusal(tool: str, args: list[str]) -> str | None:
    """The design chat's own words for an approval or a merge it tried with ``glab``
    or ``gh`` (any spelling, the ``api`` ones included); ``None`` for anything else,
    which keeps the shim's ordinary refusal."""
    # `-R <repo>` may stand before the command; its value is not the command.
    args = [a for i, a in enumerate(args) if not (i and args[i - 1] in ("-R", "--repo"))]
    words = [a for a in args if not a.startswith("-")]
    group, verb = (words + ["", ""])[:2]
    if group == "api":
        path = next((a for a in args[1:] if not a.startswith("-") and "/" in a), "").split("?")[0].rstrip("/").lower()
        if path.endswith("/approve") or re.search(r"/pulls/\d+/reviews$", path):
            return REFUSALS["approve"].format(item="the merge request")
        if path.endswith("/merge"):
            return REFUSALS["merge"]
        return None
    if group not in ("mr", "pr"):
        return None
    if verb == "approve" or (verb == "review" and any(a in ("--approve", "-a") for a in args)):
        return REFUSALS["approve"].format(item=_item(tool, args))
    if verb == "merge":
        return REFUSALS["merge"]
    return None


# ------------------------------------------------------------- the ee-design side


def client_call(binding: str, number: str, doc: dict[str, Any], timeout: float = CLIENT_TIMEOUT_SECS) -> tuple[int, Any]:
    """Send one request for design *binding*/*number* and wait for the gateway's
    answer: ``(HTTP-like status, answer)``. Raises ``TimeoutError`` (saying whether
    the request was taken) and ``OSError``/``ValueError`` when it cannot be sent."""
    data = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_REQUEST:
        raise ValueError(f"the request is {len(data)} bytes; at most {MAX_REQUEST} are accepted")
    d = inbox_root() / binding / number
    for level in (inbox_root(), d.parent, d):
        _files._mkdir_private(level)
    rid = secrets.token_hex(16)
    tmp, req, resp = d / f".{rid}.tmp", d / f"{rid}.req", d / f"{rid}.resp"
    _files._write_new(tmp, data)
    os.replace(tmp, req)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        raw = _files._read_file(resp, 1024 * 1024)
        if raw is not None:
            with contextlib.suppress(OSError):
                resp.unlink()
            try:
                answer = json.loads(raw.decode("utf-8"))
                return int(answer.get("status") or 500), answer.get("body")
            except (UnicodeDecodeError, ValueError, AttributeError):
                return 500, {"error": "bad_answer", "message": "the gateway's answer could not be read"}
        time.sleep(POLL_SECS / 2)
    try:
        req.unlink()
    except FileNotFoundError:
        raise TimeoutError("the gateway took the request but did not answer in time; the outcome is unknown: "
                           "run `ee-design status` before you repeat it") from None
    raise TimeoutError("the gateway did not take the request (is it running?); nothing was changed")


# ------------------------------------------------------------ the gateway side

_task: asyncio.Task | None = None
#: The requests' own threads: a request that outlives its answer (git has longer
#: timeouts than the client waits) keeps one of these, never the loop's shared pool.
_pool: concurrent.futures.ThreadPoolExecutor | None = None


def _threads() -> concurrent.futures.ThreadPoolExecutor:
    global _pool
    if _pool is None:
        _pool = concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY, thread_name_prefix="ee-design")
    return _pool


def running() -> bool:
    return _task is not None and not _task.done()


async def start() -> None:
    """Serve the design inbox from the gateway's loop."""
    global _task
    if running():
        return
    _files._mkdir_private(inbox_root())
    _task = asyncio.create_task(_serve_forever(), name="ee-design-inbox")


async def stop() -> None:
    global _task
    task, _task = _task, None
    if task is not None:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _serve_forever() -> None:
    busy: set[asyncio.Task] = set()
    passes = 0
    try:
        while True:
            try:
                for binding, number, taken in await asyncio.to_thread(_take_pending, CONCURRENCY - len(busy)):
                    t = asyncio.create_task(_serve(binding, number, taken))
                    busy.add(t)
                    t.add_done_callback(busy.discard)
                passes += 1
                if passes % 240 == 0:
                    await asyncio.to_thread(_sweep)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad pass must not end the channel
                logger.exception("issue-radar-ee: design inbox pass failed")
            await asyncio.sleep(POLL_SECS)
    finally:
        for t in list(busy):
            t.cancel()


def _design_dirs() -> list[tuple[str, str, str]]:
    """``(binding, number, path)`` of every inbox folder with a well-formed name;
    real directories only."""
    root = inbox_root()
    out: list[tuple[str, str, str]] = []
    if not _real_dir(root):
        return out
    with os.scandir(root) as bindings:
        for b in bindings:
            if not ee_creds.REF_RE.match(b.name) or not b.is_dir(follow_symlinks=False):
                continue
            with os.scandir(b.path) as numbers:
                out += [(b.name, n.name, n.path) for n in numbers
                        if _NUMBER_RE.match(n.name) and n.is_dir(follow_symlinks=False)]
    return out


def _take_pending(limit: int = CONCURRENCY) -> list[tuple[str, str, Path]]:
    """Take up to *limit* waiting requests, oldest first (``.req`` renamed to
    ``.taken``, so a request is either the gateway's or still its client's)."""
    found: list[tuple[float, str, str, Path]] = []
    try:
        for binding, number, path in _design_dirs():
            with os.scandir(path) as files:
                for f in files:
                    rid, dot, ext = f.name.partition(".")
                    if not (dot and ext == "req" and _RID_RE.match(rid)) or f.is_dir(follow_symlinks=False):
                        continue
                    with contextlib.suppress(OSError):
                        found.append((f.stat(follow_symlinks=False).st_mtime, binding, number, Path(f.path)))
    except OSError:
        return []
    out: list[tuple[str, str, Path]] = []
    for _, binding, number, req in sorted(found)[:max(limit, 0)]:
        taken = req.with_suffix(".taken")
        try:
            os.rename(req, taken)
        except OSError:
            continue
        out.append((binding, number, taken))
    return out


def _sweep() -> None:
    now = time.time()
    with contextlib.suppress(OSError):
        for _b, _n, path in _design_dirs():
            with os.scandir(path) as files:
                for f in files:
                    with contextlib.suppress(OSError):
                        if not f.is_dir(follow_symlinks=False) and f.name.endswith((".resp", ".tmp", ".taken", ".req")) \
                                and now - f.stat(follow_symlinks=False).st_mtime > STALE_SECS:
                            os.unlink(f.path)


def _read_taken(taken: Path) -> dict[str, Any] | str:
    """As ``ee_crew_inbox._read_taken``, with this channel's limits."""
    try:
        try:
            st = os.lstat(taken)
        except OSError:
            return "stale"
        if time.time() - st.st_mtime > STALE_SECS:
            return "stale"
        raw = _files._read_file(taken, MAX_REQUEST)
    finally:
        with contextlib.suppress(OSError):
            taken.unlink()
    if raw is None or len(raw) > MAX_REQUEST:
        return f"the request is not a regular file of this user, or larger than {MAX_REQUEST} bytes"
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "the request is not JSON"
    return doc if isinstance(doc, dict) else "the request is not a JSON object"


def _handle(binding: str, number: str, doc: dict[str, Any] | str) -> tuple[int, Any]:
    """One request, in a worker thread. Every refusal is ``{error, message}``."""
    from . import ee_design

    if isinstance(doc, str):
        return 400, {"error": "bad_request", "message": doc}
    try:
        status, answer = 200, ee_design.command(binding, int(number), doc)
    except ee_design.DesignError as exc:
        status, answer = exc.status, {"error": exc.code, "message": exc.message}
    except ee_creds.CredentialError as exc:
        status, answer = 409, {"error": exc.code, "message": exc.message}
    except Exception:  # noqa: BLE001 - answer the chat, log the cause
        logger.exception("issue-radar-ee: design request for %s#%s failed", binding, number)
        return 500, {"error": "internal", "message": "the app failed to handle the request; run `ee-design status`"}
    try:
        # As the crews' channel: credential material scrubbed from everything sent back.
        return status, _files._redact(answer)
    except Exception:  # noqa: BLE001 - never send an answer that could not be scrubbed
        logger.exception("issue-radar-ee: could not scrub a design answer")
        return 500, {"error": "internal", "message": "the answer could not be scrubbed; run `ee-design status`"}


async def _serve(binding: str, number: str, taken: Path) -> bool:
    doc = await asyncio.to_thread(_read_taken, taken)
    if doc == "stale":
        return False
    try:
        work = asyncio.get_running_loop().run_in_executor(
            _threads(), contextvars.copy_context().run, _handle, binding, number, doc)
        status, answer = await asyncio.wait_for(work, REQUEST_TIMEOUT_SECS)
    except asyncio.TimeoutError:
        status, answer = 504, {"error": "timeout", "message": "the app did not finish in time; the outcome is "
                               "unknown: run `ee-design status` before you repeat it"}
    try:
        await asyncio.to_thread(_files._answer, taken, status, answer)
    except OSError:
        logger.warning("issue-radar-ee: could not answer design request %s", taken.name, exc_info=True)
        return False
    return True


async def process_once() -> int:
    """Take and answer every waiting request (tests)."""
    taken = await asyncio.to_thread(_take_pending, 10_000)
    done = await asyncio.gather(*(_serve(b, n, t) for b, n, t in taken))
    return sum(1 for d in done if d)

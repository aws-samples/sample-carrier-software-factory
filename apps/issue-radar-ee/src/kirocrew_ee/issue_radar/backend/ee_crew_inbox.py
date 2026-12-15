"""The crews' way to their ledger on a core without app agent routes (T20).

A crew records its work through three app routes: ``GET /crew``, ``PUT /crew/work``
and ``PUT /investigation`` (the manifest's ``agentRoutes``). A core with app agent
routes (KiroCrew#17015) lets the crew call them with its ``app_request`` tool. A
stock release does not have that tool: ``v0.12.0``, and every desktop package,
whose core sits signed inside the app and cannot be patched. There the crew runs
the ``ee-crew`` command instead (``docs/modules/core-boundary.md``, "Without the
core patch"):

- ``ee-crew`` is one more name of the role shim (``ee_shim``). Like the ``git``
  shim it works out WHICH crew is calling from the working directory (the crew's
  session folder or its folder under the crew workspace), never from an argument or
  a variable. It writes the request into ``<EE home>/crew-inbox/<crew id>/`` and
  waits for the answer next to it.
- The gateway runs :func:`start`'s loop. It takes each request (an atomic rename to
  ``.taken``, so the request is either the gateway's or still the client's), finds
  the crew by the folder's name, and runs the SAME route handler the agent route
  runs, with the crew's own session key and the internal-caller mark, so every
  check of the agent path (the crew's identity, the gateway's switches, scope triage,
  the store's rules) applies unchanged. The request body is scrubbed the way the
  core's ``app_request`` scrubs it, and so is the answer.

Trust: the folder is the crew's identity, the same evidence the shims use to hand a
crew its forge token. A process of the same OS user can write into another crew's
folder, as it can run the git shim from another crew's folder; that is inside the
boundary on every core (``core-boundary.md``, "Without the core patch").

This module is imported by the shim process too, so its top level needs only the
standard library and ``ee_creds``; the gateway half imports aiohttp lazily.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import secrets
import stat
import time
from pathlib import Path
from typing import Any

from . import ee_creds, ee_investigate

logger = logging.getLogger("kirocrew.app.issue-radar-ee.crew-inbox")

PREFIX = "/api/apps/issue-radar-ee"
#: ``ee-crew <command>`` -> the agent route it calls. The manifest's ``agentRoutes``
#: (``app.json``) names the same three; a test keeps them equal.
COMMANDS: dict[str, tuple[str, str]] = {
    "read": ("GET", "/crew"),
    "record": ("PUT", "/crew/work"),
    "investigation": ("PUT", "/investigation"),
}
ROUTES = frozenset(COMMANDS.values())
#: The largest request the gateway reads, and the answer cap of the core's
#: ``app_request`` (characters of the redacted text).
MAX_REQUEST = 256 * 1024
MAX_ANSWER = 60_000
POLL_SECS = 0.25
#: How long ``ee-crew`` waits for the answer.
CLIENT_TIMEOUT_SECS = 120.0
#: How long the gateway lets one request run before it answers "outcome unknown";
#: inside the client's wait, so the crew always gets that answer.
REQUEST_TIMEOUT_SECS = 100.0
#: A request this old was given up by its ``ee-crew`` (killed before it could take
#: it back) and is dropped unread; answers and leftovers this old are removed.
STALE_SECS = CLIENT_TIMEOUT_SECS + 10
#: Requests served at the same time; the rest wait for the next pass.
CONCURRENCY = 8
CREW_ID_RE = re.compile(r"^c_[0-9a-f]{8}$")
#: The inbox folder of callers that are no crew: an Investigate chat storing its
#: findings (``ee_investigate``). Served on every core.
CHAT = "chat"
_RID_RE = re.compile(r"^[0-9a-f]{32}$")
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


def inbox_root() -> Path:
    return ee_creds.ee_home() / "crew-inbox"


def _mkdir_private(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    if d.is_symlink() or not d.is_dir():
        raise OSError(f"{d} is not a directory")
    os.chmod(d, 0o700)


def _read_file(path: Path, limit: int) -> bytes | None:
    """At most *limit* bytes of a regular file of this user, never through a link;
    ``None`` when it is gone, a link, another user's or larger."""
    try:
        fd = os.open(path, os.O_RDONLY | _NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or (hasattr(os, "getuid") and st.st_uid != os.getuid()):
            return None
        if st.st_size > limit:
            return None
        return os.read(fd, limit + 1)
    finally:
        os.close(fd)


def _write_new(path: Path, data: bytes) -> None:
    """*data* into a new 0600 file at *path* (never through a link)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


# ------------------------------------------------------------- the ee-crew side


def client_call(crew_id: str, method: str, path: str, body: Any = None,
                timeout: float = CLIENT_TIMEOUT_SECS) -> tuple[int, Any]:
    """Send one request for *crew_id* and wait for the gateway's answer.

    Returns ``(HTTP status, answer)``. Raises ``TimeoutError`` with a message that
    says whether the request was taken (outcome unknown) or never read (safe to
    retry), and ``OSError`` when the inbox cannot be written.
    """
    if crew_id != CHAT and not CREW_ID_RE.match(crew_id):
        raise ValueError(f"not a crew id: {crew_id!r}")
    root = inbox_root()
    _mkdir_private(root)
    d = root / crew_id
    _mkdir_private(d)
    rid = secrets.token_hex(16)
    data = json.dumps({"method": method, "path": path, "body": body}, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_REQUEST:
        raise ValueError(f"the request is {len(data)} bytes; at most {MAX_REQUEST} are accepted")
    tmp = d / f".{rid}.tmp"
    _write_new(tmp, data)
    req, resp = d / f"{rid}.req", d / f"{rid}.resp"
    os.replace(tmp, req)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        raw = _read_file(resp, 8 * MAX_ANSWER + 4096)  # UTF-8 and JSON escapes of a capped answer
        if raw is not None:
            with contextlib.suppress(OSError):
                resp.unlink()
            try:
                answer = json.loads(raw.decode("utf-8"))
                return int(answer.get("status") or 500), answer.get("body")
            except (UnicodeDecodeError, ValueError, AttributeError):
                return 500, {"error": "the gateway's answer could not be read", "code": "bad_answer"}
        time.sleep(POLL_SECS / 2)
    # Take the request back. If the gateway renamed it first, it is the gateway's.
    try:
        req.unlink()
    except FileNotFoundError:
        raise TimeoutError("the gateway took the request but did not answer in time; the outcome is "
                           "unknown: read the ledger again before you repeat a write") from None
    raise TimeoutError("the gateway did not take the request (is it running?); nothing was changed, "
                       "it is safe to try again")


# ------------------------------------------------------------ the gateway side


_task: asyncio.Task | None = None
#: Whether crews' folders are served. Not on a core with app agent routes: its
#: crews use ``app_request``, and only the :data:`CHAT` folder is read.
_crews = True


def running() -> bool:
    return _task is not None and not _task.done()


def _self_test() -> None:
    """The request builder this module uses works with this core's aiohttp."""
    from aiohttp import web
    from aiohttp.test_utils import make_mocked_request

    request = make_mocked_request("GET", PREFIX + "/crew", app=web.Application(), payload=_Body(b""))
    request["internal_auth"] = True
    if request.get("internal_auth") is not True or request.method != "GET":
        raise RuntimeError("aiohttp's request builder does not work as expected")


async def start(app: Any, handlers: dict[tuple[str, str], Any], crews: bool = True) -> None:
    """Serve the inbox from the gateway's loop. *handlers*: the app's route
    handlers for :data:`ROUTES`, as the app registered them (``routes.py``).
    With *crews* false only the :data:`CHAT` folder is served."""
    global _task, _crews
    if running():
        return
    missing = (ROUTES if crews else {ee_investigate.ROUTE}) - set(handlers)
    if missing:
        raise ValueError(f"no handler for {sorted(missing)}")
    _self_test()
    _mkdir_private(inbox_root())
    _crews = crews
    _task = asyncio.create_task(_serve_forever(app, dict(handlers)), name="ee-crew-inbox")
    logger.info("issue-radar-ee: the ee-crew inbox is served (%s; %s)", inbox_root(),
                "crews and the Investigate chat" if crews else "the Investigate chat only")


async def stop() -> None:
    global _task
    task, _task = _task, None
    if task is not None:
        task.cancel()
        # The task's own cancellation comes back as a result; stop()'s own does not
        # get swallowed.
        await asyncio.gather(task, return_exceptions=True)


async def _serve_forever(app: Any, handlers: dict[tuple[str, str], Any]) -> None:
    gate = asyncio.Semaphore(CONCURRENCY)
    busy: set[asyncio.Task] = set()
    passes = 0
    try:
        while True:
            try:
                for crew_id, taken in await asyncio.to_thread(_take_pending, CONCURRENCY - len(busy)):
                    t = asyncio.create_task(_serve(app, handlers, crew_id, taken, gate))
                    busy.add(t)
                    t.add_done_callback(busy.discard)
                passes += 1
                if passes % 240 == 0:  # about once a minute
                    await asyncio.to_thread(_sweep)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad pass must not end the channel
                logger.exception("issue-radar-ee: crew inbox pass failed")
            await asyncio.sleep(POLL_SECS)
    finally:
        for t in list(busy):
            t.cancel()


def _crew_dirs() -> list[os.DirEntry]:
    root = inbox_root()
    if root.is_symlink() or not root.is_dir():
        return []
    with os.scandir(root) as it:
        return [c for c in it if (c.name == CHAT or (_crews and CREW_ID_RE.match(c.name)))
                and c.is_dir(follow_symlinks=False)]


def _take_pending(limit: int = CONCURRENCY) -> list[tuple[str, Path]]:
    """Take up to *limit* waiting requests, oldest first: rename each
    ``<32 hex>.req`` to ``.taken``. A request its client took back first is skipped.
    Only real directories named like a crew id are read; a directory named like a
    request is ignored."""
    found: list[tuple[float, str, Path]] = []
    try:
        for c in _crew_dirs():
            with os.scandir(c.path) as files:
                for f in files:
                    rid, dot, ext = f.name.partition(".")
                    if not (dot and ext == "req" and _RID_RE.match(rid)) or f.is_dir(follow_symlinks=False):
                        continue
                    with contextlib.suppress(OSError):
                        found.append((f.stat(follow_symlinks=False).st_mtime, c.name, Path(f.path)))
    except OSError:
        return []
    out: list[tuple[str, Path]] = []
    for _, crew, req in sorted(found)[:max(limit, 0)]:
        taken = req.with_suffix(".taken")
        try:
            os.rename(req, taken)
        except OSError:
            continue  # its client took it back
        out.append((crew, taken))
    return out


def _sweep() -> None:
    """Remove answers nobody read and leftovers older than :data:`STALE_SECS`."""
    now = time.time()
    with contextlib.suppress(OSError):
        for c in _crew_dirs():
            with os.scandir(c.path) as files:
                for f in files:
                    if f.is_dir(follow_symlinks=False):
                        continue
                    with contextlib.suppress(OSError):
                        if now - f.stat(follow_symlinks=False).st_mtime > STALE_SECS and f.name.endswith(
                                (".resp", ".tmp", ".taken", ".req")):
                            os.unlink(f.path)


def _read_taken(taken: Path) -> dict[str, Any] | str:
    """The taken request as a dict, or why it is refused (``"stale"``: drop it
    without an answer). The file is removed either way."""
    try:
        try:
            st = os.lstat(taken)
        except OSError:
            return "stale"
        if time.time() - st.st_mtime > STALE_SECS:
            return "stale"
        raw = _read_file(taken, MAX_REQUEST)
        if raw is None or len(raw) > MAX_REQUEST:
            return f"the request is not a regular file of this user, or larger than {MAX_REQUEST} bytes"
    finally:
        with contextlib.suppress(OSError):
            taken.unlink()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "the request is not JSON"
    if not isinstance(doc, dict):
        return "the request is not a JSON object"
    return doc


def _answer(taken: Path, status: int, body: Any) -> None:
    resp = taken.with_suffix(".resp")
    tmp = taken.with_name(f".{taken.stem}.resp.tmp")
    with contextlib.suppress(FileNotFoundError):
        tmp.unlink()
    _write_new(tmp, json.dumps({"status": status, "body": body}, ensure_ascii=False).encode("utf-8"))
    os.replace(tmp, resp)


def _redact(value: Any) -> Any:
    """What ``app_request`` does to a body and to an answer: hidden characters out,
    credential material scrubbed, in every string (keys included)."""
    from kiro_crew.platform import redact_via_context as redact
    from kiro_crew.validation_parts.text_sanitizer import sanitize_json_values

    def walk(v: Any) -> Any:
        if isinstance(v, str):
            return redact(v)
        if isinstance(v, dict):
            return {walk(k): walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        return v

    return walk(sanitize_json_values(value))


def _crew_by_id(crew_id: str) -> dict[str, Any] | None:
    """The crew record with this id in a connected repository (retired included, so
    the route answers ``crew_retired`` itself)."""
    from . import crew_store, provider, routes, store

    for entry in store.list_connected_repos():
        owner, repo = str(entry.get("owner") or ""), str(entry.get("repo") or "")
        if not owner or not repo:
            continue
        key = provider.key_from_parts(owner, repo, entry.get("provider"), entry.get("host"))
        for crew in crew_store.list_crews(owner, repo, routes._scope(key), include_retired=True):
            if str(crew.get("id") or "") == crew_id:
                return crew
    return None


class _Body:
    """The request payload ``web.Request.read`` reads: the whole body, then EOF."""

    def __init__(self, data: bytes) -> None:
        self._data = data

    def set_read_chunk_size(self, _size: int) -> None:
        pass

    def at_eof(self) -> bool:
        return not self._data

    async def readany(self) -> bytes:
        data, self._data = self._data, b""
        return data


async def _dispatch(app: Any, handler: Any, method: str, path: str, slot_key: str, body: Any) -> tuple[int, Any]:
    from aiohttp.test_utils import make_mocked_request

    from . import identity

    data = b"" if method == "GET" else json.dumps(body if body is not None else {}, ensure_ascii=False).encode("utf-8")
    # A request object for the handler, built in the gateway process: the same keys
    # the core's agent-route arm sets (internal caller, the session it is for).
    request = make_mocked_request(
        method, PREFIX + path, headers={"X-Session-Key": slot_key, "Content-Type": "application/json"},
        app=app, payload=_Body(data), client_max_size=2 * MAX_REQUEST,
    )
    request["internal_auth"] = True
    request["kirocrew_agent_session"] = slot_key
    with identity.acting_as(identity.AUTOMATION):
        response = await handler(request)
    raw = getattr(response, "body", None)
    try:
        answer: Any = json.loads(raw.decode("utf-8")) if isinstance(raw, bytes) else None
    except (UnicodeDecodeError, ValueError):
        answer = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else None
    return int(response.status), answer


async def _handle(app: Any, handlers: dict[tuple[str, str], Any], crew_id: str, doc: dict[str, Any] | str) -> tuple[int, Any]:
    if isinstance(doc, str):
        return 400, {"error": doc, "code": "bad_request"}
    method, path, body = doc.get("method"), doc.get("path"), doc.get("body")
    if (method, path) not in ROUTES:
        return 403, {"error": f"{method} {path} is not a crew route", "code": "agent_route_denied"}
    if method != "GET" and body is not None and not isinstance(body, dict):
        return 400, {"error": "request body must be a JSON object", "code": "invalid_json"}
    slot_key = ""
    if crew_id == CHAT:
        if (method, path) != ee_investigate.ROUTE:  # no ledger outside a crew: one write, by ticket
            return 403, {"error": "this folder is not an Issue Radar crew's, so it has no ledger",
                         "code": "not_a_crew_session"}
    else:
        crew = await asyncio.to_thread(_crew_by_id, crew_id)
        slot_key = str((crew or {}).get("slot_key") or "")
        if not slot_key:
            return 403, {"error": "this folder is not an Issue Radar crew's, so it has no ledger",
                         "code": "not_a_crew_session"}
    try:
        clean = _redact(body) if body is not None else None
    except Exception:  # noqa: BLE001 - never pass an unscrubbed body on
        logger.exception("issue-radar-ee: could not scrub a crew inbox body for %s", crew_id)
        return 500, {"error": "the request could not be scrubbed", "code": "internal"}
    handler = handlers[(method, path)]
    work = (ee_investigate.record(app, handler, clean) if crew_id == CHAT
            else _dispatch(app, handler, method, path, slot_key, clean))
    try:
        return await asyncio.wait_for(work, REQUEST_TIMEOUT_SECS)
    except asyncio.TimeoutError:
        logger.warning("issue-radar-ee: crew inbox %s %s for %s took over %ss", method, path, crew_id,
                       REQUEST_TIMEOUT_SECS)
        return 504, {"error": "the app did not finish in time; the outcome is unknown: read the ledger "
                              "again before you repeat a write", "code": "timeout"}
    except Exception:  # noqa: BLE001 - answer the crew, log the cause
        logger.exception("issue-radar-ee: crew inbox %s %s for %s failed", method, path, crew_id)
        return 500, {"error": "the app failed to handle the request", "code": "internal"}


def _final_answer(status: int, answer: Any) -> tuple[int, Any]:
    """Scrub and cap the answer as ``app_request`` does. An answer that cannot be
    scrubbed is never sent."""
    try:
        text = json.dumps(_redact(answer), ensure_ascii=False)
    except Exception:  # noqa: BLE001
        logger.exception("issue-radar-ee: could not scrub a crew inbox answer")
        return 500, {"error": "the answer could not be scrubbed", "code": "internal"}
    if len(text) > MAX_ANSWER:
        # As app_request: the redacted text, cut, and said so.
        return status, {"truncated": text[:MAX_ANSWER],
                        "note": f"the answer is {len(text)} characters; cut to {MAX_ANSWER}"}
    return status, json.loads(text)


async def _serve(app: Any, handlers: dict[tuple[str, str], Any], crew_id: str, taken: Path,
                 gate: asyncio.Semaphore) -> bool:
    async with gate:
        doc = await asyncio.to_thread(_read_taken, taken)
        if doc == "stale":
            return False
        status, answer = _final_answer(*(await _handle(app, handlers, crew_id, doc)))
        try:
            await asyncio.to_thread(_answer, taken, status, answer)
        except OSError:
            logger.warning("issue-radar-ee: could not answer crew inbox request %s", taken.name, exc_info=True)
            return False
        return True


async def process_once(app: Any, handlers: dict[tuple[str, str], Any]) -> int:
    """Take and answer every waiting request (tests; the loop does the same in the
    background). Returns how many were answered."""
    gate = asyncio.Semaphore(CONCURRENCY)
    taken = await asyncio.to_thread(_take_pending, 10_000)
    done = await asyncio.gather(*(_serve(app, handlers, c, t, gate) for c, t in taken))
    return sum(1 for d in done if d)

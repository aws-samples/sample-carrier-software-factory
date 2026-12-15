"""``ee-owner``: an agent asks to act as the owner, and she approves each request (#139).

The owner's chats are agent sessions like any other, so the shim runs their
``glab``/``gh`` as ``automation``: no issue created, no tier or crew label set.
Telling her chat apart from a crew by anything the session itself controls (a
variable, a folder) would let a crew pass for her. So nothing is told apart:
any agent may ASK, and the person decides each time (``docs/modules/identities.md``,
"The owner's approval").

* ``ee-owner issue create --title T [--body B | --body-file F] [--label L]... [-R repo]``
* ``ee-owner label issue|mr N [--add L]... [--remove L]... [-R repo]``
* ``ee-owner status <id>``

``ee-owner`` is one more name of the role shim. It names the repository (``-R``,
else the folder's ``origin``), refuses outside a connected repository and in a
crew's or a step's folder, writes the request into ``<EE home>/owner-inbox/`` and
waits for the answer. The gateway's loop keeps the request PENDING
(``<EE home>/owner-requests.json``); the dashboard shows it to the owner with the
exact title, text and labels, and runs it as ``operator`` only after she presses
Approve (``POST /owner-requests/{id}/approve``, owner only). Rejected, expired
(:data:`PENDING_TTL_SECS`) or failed requests run nothing. ``ee-owner`` does not wait
for her decision (#173): it prints a link to the card and returns; the decision comes
back to the dashboard chat that asked (:func:`tell_chat`), and ``status`` reads it.

Only these two kinds exist: an issue and its labels, a merge request's labels.
No merge, approval, push, comment or setting goes through here. The request
file is bookkeeping, not proof of who asks (any process of the user can write
one); what a request can do is bounded by the two kinds and by her click.

The shim process imports this module: its top level needs only the standard
library, ``ee_creds`` and ``ee_crew_inbox`` (file helpers).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

from . import ee_creds
from . import ee_crew_inbox as _files

logger = logging.getLogger("kirocrew.app.issue-radar-ee.owner-inbox")

OWNER_CLI = "ee-owner"
MAX_REQUEST = 96 * 1024
MAX_TITLE = 255
MAX_BODY = 64 * 1024
MAX_LABELS = 20
MAX_LABEL = 255
#: Requests waiting for her at once; one more is refused, so a loop cannot bury the list.
MAX_PENDING = 20
#: A request nobody decided on runs nothing after this.
PENDING_TTL_SECS = 24 * 3600
#: Decided requests kept for ``status``, without their text, and at most this many.
KEEP_DECIDED_SECS = 7 * 24 * 3600
MAX_DECIDED = 200
#: The store is at most MAX_PENDING full requests and MAX_DECIDED short ones, far below this.
MAX_STORE = 8 * 1024 * 1024
#: A request still ``running`` this long after her approval was cut by a gateway stop:
#: it ends ``failed``, with a word that the write may have happened.
RUNNING_STALE_SECS = 600
POLL_SECS = 0.25
CLIENT_TIMEOUT_SECS = 20.0
STALE_SECS = CLIENT_TIMEOUT_SECS + 10
_RID_RE = re.compile(r"^[0-9a-f]{32}$")
_ID_RE = re.compile(r"^[0-9a-f]{12}$")
#: A GitLab quick action: a line of the text that starts with ``/`` and a letter
#: (``/label``, ``/close``, ``/assign``). GitLab runs them when the issue is created,
#: which would be writes the card does not list, so the text is refused.
_QUICK_ACTION = re.compile(r"^[ \t]*/[A-Za-z]", re.M)
PENDING, RUNNING, DONE, FAILED, REJECTED, EXPIRED = "pending", "running", "done", "failed", "rejected", "expired"
DECIDED = (DONE, FAILED, REJECTED, EXPIRED)

USAGE = (
    "usage: ee-owner issue create --title T [--body B | --body-file F] [--label L]... [-R repo]\n"
    "       ee-owner label issue|mr N [--add L]... [--remove L]... [-R repo]\n"
    "       ee-owner status <id>\n"
    "Asks the owner to do this as herself: she sees the request on the dashboard and approves or\n"
    "rejects it. It returns at once with the request id; her decision comes to the chat that asked,\n"
    "and `ee-owner status <id>` reads it. Labels may be repeated or comma-separated. The repository\n"
    "is -R, else origin."
)


class UsageError(ValueError):
    """The command line is not one :data:`USAGE` describes."""


class OwnerError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


# ------------------------------------------------------------------ the command line


def _labels(values: list[str]) -> list[str]:
    out: list[str] = []
    for v in values:
        out += [x.strip() for x in v.split(",") if x.strip()]
    return list(dict.fromkeys(out))


def parse_args(args: list[str], read_file=None) -> tuple[dict[str, Any], str]:
    """``(request, repo)`` of an ``ee-owner`` command line; *repo* is the ``-R``
    value or ``""``. ``status`` gives ``({"command": "status", "id": ...}, "")``."""
    if args[:1] == ["status"]:
        if len(args) != 2 or not _ID_RE.match(args[1]):
            raise UsageError("status takes the request's id")
        return {"command": "status", "id": args[1]}, ""
    words: list[str] = []
    opts: dict[str, list[str]] = {}
    i = 0
    takes = {"--title", "--body", "--body-file", "--label", "--add", "--remove", "-R", "--repo"}
    while i < len(args):
        a = args[i]
        name, eq, val = a.partition("=")
        if name in takes:
            if not eq:
                if i + 1 >= len(args):
                    raise UsageError(f"{name} needs a value")
                i, val = i + 1, args[i + 1]
            opts.setdefault("-R" if name == "--repo" else name, []).append(val)
        elif a.startswith("-"):
            raise UsageError(f"unknown option {a}")
        else:
            words.append(a)
        i += 1
    repo = (opts.get("-R") or [""])[-1]
    if words == ["issue", "create"]:
        if set(opts) - {"--title", "--body", "--body-file", "--label", "-R"}:
            raise UsageError("issue create takes --title, --body or --body-file, --label and -R")
        if "--body" in opts and "--body-file" in opts:
            raise UsageError("give --body or --body-file, not both")
        body = (opts.get("--body") or [""])[-1]
        if "--body-file" in opts:
            path = opts["--body-file"][-1]
            try:
                body = (read_file or _read_text)(path)
            except OSError as exc:
                raise UsageError(f"cannot read {path}: {exc.strerror or exc}") from None
            except UnicodeDecodeError:
                raise UsageError(f"{path} is not UTF-8 text") from None
        op = {"kind": "issue_create", "title": (opts.get("--title") or [""])[-1], "body": body,
              "labels": _labels(opts.get("--label") or [])}
    elif len(words) == 3 and words[0] == "label" and words[1] in ("issue", "mr"):
        if set(opts) - {"--add", "--remove", "-R"}:
            raise UsageError("label takes --add, --remove and -R")
        if not words[2].isdigit():
            raise UsageError("the number must be digits")
        op = {"kind": "labels", "target": words[1], "number": int(words[2]),
              "add": _labels(opts.get("--add") or []), "remove": _labels(opts.get("--remove") or [])}
    else:
        raise UsageError("unknown command")
    return {"command": "submit", "op": validate_op(op, UsageError)}, repo


def _read_text(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read(MAX_BODY + 1)


def hidden_char(text: str) -> str | None:
    """The first character of *text* that the card would not show as written: a
    format character (bidirectional controls, zero-width ones: Unicode ``Cf``) or a
    control character other than a line break or a tab. ``None`` when there is none."""
    for c in text:
        # ZWNJ and ZWJ only shape the letters or emoji around them; they reorder nothing.
        if unicodedata.category(c) in ("Cf", "Cc") and c not in "\n\t\u200c\u200d":
            return f"U+{ord(c):04X}"
    return None


def validate_op(op: Any, err=None) -> dict[str, Any]:
    """*op* checked and normalized; raises *err* (default :class:`OwnerError` 400).
    What she approves must read as what is written: text with a hidden character
    (:func:`hidden_char`) is refused, never cleaned."""
    def bad(message: str):
        return err(message) if err else OwnerError(400, "bad_request", message)

    def shown(value: str, what: str) -> str:
        hit = hidden_char(value)
        if hit:
            raise bad(f"{what} holds the invisible character {hit}, which would show the owner other text than "
                      "is written; remove it")
        return value

    def names(value: Any, what: str) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise bad(f"{what} must be a list of names")
        value = [shown(x.strip(), what) for x in value if x.strip()]
        if len(value) > MAX_LABELS or any(len(x) > MAX_LABEL or "," in x or any(ord(c) < 32 for c in x) for x in value):
            raise bad(f"{what}: at most {MAX_LABELS} names of at most {MAX_LABEL} characters, no commas")
        return list(dict.fromkeys(value))

    if not isinstance(op, dict):
        raise bad("the request has no operation")
    if op.get("kind") == "issue_create":
        title, body = op.get("title"), op.get("body", "")
        if isinstance(body, str):
            body = body.replace("\r\n", "\n")
        if not isinstance(title, str) or not title.strip() or len(title) > MAX_TITLE or "\n" in title:
            raise bad(f"the title is one line of 1 to {MAX_TITLE} characters")
        if not isinstance(body, str) or len(body) > MAX_BODY:
            raise bad(f"the text is at most {MAX_BODY} characters")
        action = _QUICK_ACTION.search(body)
        if action:
            line = body[action.start():].split("\n", 1)[0].strip()[:40]
            raise bad(f"the text has a line that starts with a command ({line!r}); the code host would run it as a "
                      "quick action. Put it in a code span or remove it")
        return {"kind": "issue_create", "title": shown(title.strip(), "the title"), "body": shown(body, "the text"),
                "labels": names(op.get("labels", []), "labels")}
    if op.get("kind") == "labels":
        number = op.get("number")
        if op.get("target") not in ("issue", "mr"):
            raise bad("label works on an issue or an mr")
        if isinstance(number, bool) or not isinstance(number, int) or not 0 < number < 10**10:
            raise bad("the number must be a positive integer")
        add, remove = names(op.get("add", []), "--add"), names(op.get("remove", []), "--remove")
        if not add and not remove:
            raise bad("say which labels to --add or --remove")
        if {x.casefold() for x in add} & {x.casefold() for x in remove}:
            raise bad("a label cannot be added and removed at once")
        return {"kind": "labels", "target": op["target"], "number": number, "add": add, "remove": remove}
    raise bad("unknown operation")


def describe(op: dict[str, Any], project: str) -> str:
    """One plain line for the person and for ``ee-owner``'s own output."""
    if op["kind"] == "issue_create":
        labels = f" with the labels {', '.join(op['labels'])}" if op["labels"] else ""
        return f"Create an issue in {project}: \"{op['title']}\"{labels}"
    item = f"{'issue #' if op['target'] == 'issue' else 'merge request !'}{op['number']}"
    parts = ([f"add {', '.join(op['add'])}"] if op["add"] else []) + \
            ([f"remove {', '.join(op['remove'])}"] if op["remove"] else [])
    return f"Labels on {item} in {project}: {'; '.join(parts)}"


# ------------------------------------------------------------------ the ee-owner side


def inbox_root() -> Path:
    return ee_creds.ee_home() / "owner-inbox"


def store_path() -> Path:
    return ee_creds.ee_home() / "owner-requests.json"


def client_call(doc: dict[str, Any], timeout: float = CLIENT_TIMEOUT_SECS) -> tuple[int, Any]:
    """One request to the gateway and its answer: ``(HTTP-like status, body)``."""
    data = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_REQUEST:
        raise ValueError(f"the request is {len(data)} bytes; at most {MAX_REQUEST} are accepted")
    d = inbox_root()
    _files._mkdir_private(d)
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
        raise TimeoutError("the gateway took the request but did not answer in time") from None
    raise TimeoutError("the gateway did not take the request (is it running?); nothing was asked")


#: Parent process ids the shim sends (#173), and the most kept.
MAX_PIDS = 16


def ancestor_pids(start: int | None = None, run=None) -> list[int]:
    """The shim's parent, its parent and so on, at most :data:`MAX_PIDS`, stopping at 1.

    The gateway compares them with each chat's agent process to know which chat
    asked (#173). Read with ``ps``, which macOS and Linux both have; a failure
    ends the list. A hint only: the request file is the asker's to write."""
    import subprocess

    def parent(pid: int) -> int:
        if run is not None:
            return run(pid)
        out = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True,
                             timeout=2, check=False).stdout
        return int(out.strip() or 0)

    pids: list[int] = []
    pid = os.getppid() if start is None else start
    while pid > 1 and pid not in pids and len(pids) < MAX_PIDS:
        pids.append(pid)
        try:
            pid = parent(pid)
        except (OSError, ValueError, subprocess.SubprocessError):
            break
    return pids


def _pids(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        return []
    return [p for p in raw[:MAX_PIDS] if isinstance(p, int) and not isinstance(p, bool) and p > 1]


def page_link(rec: dict[str, Any]) -> str:
    """The dashboard address of request *rec*'s card (#173): the Issue Radar Overview of
    its repository, which brings the card into view (ui ``ee/needsLink.ts``). Relative,
    like the bell's notes: the dashboard is where she opens it."""
    from urllib.parse import quote

    from .app_page import PAGE

    owner, _, repo = str(rec.get("project") or "").rpartition("/")
    parts = {"owner": owner, "repo": repo, "provider": rec.get("provider"), "host": rec.get("host")}
    query = "&".join(f"{k}={quote(str(v), safe='')}" for k, v in parts.items() if v)
    return f"{PAGE}?{query + '&' if query else ''}request={rec.get('id')}"


def outcome_line(rec: dict[str, Any]) -> str:
    """What ``ee-owner`` prints for a request's state."""
    state = rec.get("state")
    if state == DONE:
        result = rec.get("result") or {}
        where = f" {result['url']}" if result.get("url") else ""
        return f"done: the owner approved it and it ran as her.{where}"
    if state == REJECTED:
        return "rejected: the owner did not approve it; nothing ran."
    if state == EXPIRED:
        return "expired: nobody decided in time; nothing ran."
    if state == FAILED:
        return f"failed after her approval: {rec.get('error') or 'the code host refused it'}"
    return (f"waiting: the owner has not decided yet. She approves or rejects it on the dashboard: "
            f"{page_link(rec)} . Asked from a dashboard chat, her decision comes back to that chat; "
            f"`ee-owner status {rec.get('id')}` reads it anywhere. It expires if nobody decides within a day.")



# ------------------------------------------------------------------ the store (gateway)

_lock = threading.Lock()


def _load() -> list[dict[str, Any]]:
    """The stored requests. A store that is there but cannot be read (too large, not
    this user's regular file, not JSON) is never taken for an empty one: that would
    drop every pending request at the next write. It refuses, until a person looks."""
    path = store_path()
    if not os.path.lexists(path):
        return []
    raw = _files._read_file(path, MAX_STORE + 1)
    try:
        if raw is None or len(raw) > MAX_STORE:
            raise ValueError("unreadable or too large")
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        logger.warning("issue-radar-ee: %s cannot be read; owner requests are refused until it is fixed", path)
        raise OwnerError(503, "store_unreadable", f"the list of requests ({path.name}) cannot be read; nothing was "
                         "changed. Move the file aside to start a new list") from None
    rows = doc.get("requests") if isinstance(doc, dict) else None
    return [r for r in rows or [] if isinstance(r, dict) and isinstance(r.get("id"), str)]


def _save(rows: list[dict[str, Any]]) -> None:
    path = store_path()
    _files._mkdir_private(path.parent)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    _files._write_new(tmp, json.dumps({"schema": 1, "requests": rows}, ensure_ascii=False).encode("utf-8"))
    os.replace(tmp, path)


def _tidy(rows: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """Expire, end cut runs, and keep decided requests short (no text) and few."""
    out = []
    for r in rows:
        if r.get("state") == PENDING and now - float(r.get("created") or 0) > PENDING_TTL_SECS:
            r = {**r, "state": EXPIRED, "decided": now}
        if r.get("state") == RUNNING and now - float(r.get("decided") or 0) > RUNNING_STALE_SECS:
            r = {**r, "state": FAILED, "decided": now,
                 "error": "the gateway stopped while it ran: it may or may not have been written; check the code host "
                          "before you ask again"}
        if r.get("state") in DECIDED and now - float(r.get("decided") or 0) > KEEP_DECIDED_SECS:
            continue
        if r.get("state") in DECIDED and isinstance(r.get("op"), dict) and r["op"].get("body"):
            r = {**r, "op": {**r["op"], "body": ""}}  # the issue itself holds the text now, or nothing does
        out.append(r)
    decided = [r for r in out if r.get("state") in DECIDED]
    if len(decided) > MAX_DECIDED:
        drop = {id(r) for r in sorted(decided, key=lambda r: float(r.get("decided") or 0))[:len(decided) - MAX_DECIDED]}
        out = [r for r in out if id(r) not in drop]
    return out


def digest(r: dict[str, Any]) -> str:
    """What the card shows and an approval would write, as one value: the operation
    and its repository. The page sends it back with Approve; a request whose file
    changed in between (an agent can write that file) is refused, not run."""
    shown = {k: r.get(k) for k in ("op", "binding", "host", "project", "provider")}
    return hashlib.sha256(json.dumps(shown, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _public(r: dict[str, Any]) -> dict[str, Any]:
    """A request as the page and ``status`` show it. The summary is made again from
    the operation and the folder hint filtered again, so what the card says comes
    from what the digest covers, not from the file's own words."""
    keys = ("id", "state", "op", "project", "host", "provider", "binding", "created", "decided", "result", "error")
    out = {k: r.get(k) for k in keys if k in r}
    try:
        out["summary"] = describe(r["op"], str(r.get("project") or ""))
    except (KeyError, TypeError):
        out["summary"] = "A request the app cannot read"
    asked = r.get("asked_from") if isinstance(r.get("asked_from"), str) else ""
    out["asked_from"] = "".join(c if hidden_char(c) is None else "?" for c in asked)[:500]
    return {**out, "digest": digest(r)}


def _target(host: str, path: str) -> dict[str, Any]:
    """The connected repository *host*/*path* names: binding, provider, owner, repo."""
    from . import provider, routes

    roles = ee_creds.load_roles(ee_creds.roles_path())
    from .ee_shim import binding_of, norm_host  # pure helpers

    bid = binding_of(roles, host, path) if isinstance(host, str) and isinstance(path, str) else None
    binding = (roles.get("bindings") or {}).get(bid) if bid else None
    forge = (roles.get("forges") or {}).get((binding or {}).get("forge")) if binding else None
    project = str((binding or {}).get("project") or "").strip("/")
    if not (binding and isinstance(forge, dict) and "/" in project):
        raise OwnerError(404, "repo_not_connected", f"{host}/{path} is not a repository this gateway works")
    owner, _, repo = project.rpartition("/")
    kind = "github" if forge.get("kind") == "github" else "gitlab"
    key = provider.key_from_parts(owner, repo, kind, norm_host(forge.get("host") or host))
    if not routes._connected(key):
        raise OwnerError(404, "repo_not_connected", f"{project} is not connected")
    return {"binding": bid, "provider": kind, "host": key.host, "owner": owner, "repo": repo, "project": project}


def submit(doc: dict[str, Any]) -> dict[str, Any]:
    op = validate_op(doc.get("op"))
    target = _target(doc.get("host"), doc.get("path"))
    asked = doc.get("cwd") if isinstance(doc.get("cwd"), str) else ""
    asked = "".join(c if hidden_char(c) is None else "?" for c in asked)  # only a hint, shown as such
    now = time.time()
    with _lock:
        rows = _tidy(_load(), now)
        if sum(1 for r in rows if r.get("state") == PENDING) >= MAX_PENDING:
            raise OwnerError(429, "too_many_pending", f"{MAX_PENDING} requests already wait for the owner; "
                             "wait for her decisions before you ask again")
        rec = {"id": secrets.token_hex(6), "state": PENDING, "op": op, "summary": describe(op, target["project"]),
               "asked_from": asked[:500], "created": now, **target}
        chat = asking_chat(_pids(doc.get("pids")))
        if chat:
            rec["asked_chat"] = chat
        rows.append(rec)
        _save(rows)
    return _public(rec)


def status(rid: Any) -> dict[str, Any]:
    if not isinstance(rid, str) or not _ID_RE.match(rid):
        raise OwnerError(400, "bad_request", "status takes the request's id")
    with _lock:
        rows = _tidy(_load(), time.time())
    for r in rows:
        if r["id"] == rid:
            return _public(r)
    raise OwnerError(404, "not_found", f"no request {rid}")


def list_requests(_body: Any = None) -> dict[str, Any]:
    """``GET /owner-requests``: the requests that wait for her (and one that runs)."""
    with _lock:
        rows = _tidy(_load(), time.time())
        _save(rows)
    return {"pending": [_public(r) for r in rows if r.get("state") in (PENDING, RUNNING)]}


def _claim(rid: Any, to: str, seen: Any = None) -> dict[str, Any]:
    """Move pending request *rid* to *to*. With *seen* (an approval), only when the
    request still is what the page showed (:func:`digest`)."""
    if not isinstance(rid, str) or not _ID_RE.match(rid):
        raise OwnerError(400, "bad_request", "unknown request")
    with _lock:
        rows = _tidy(_load(), time.time())
        for r in rows:
            if r["id"] == rid:
                if r.get("state") != PENDING:
                    raise OwnerError(409, "already_decided", f"this request is {r.get('state')}")
                if to == RUNNING and seen != digest(r):
                    raise OwnerError(409, "request_changed", "this request is not the one the page showed: it "
                                     "changed or the page is old. Read it again before you approve it")
                r["state"], r["decided"] = to, time.time()
                _save(rows)
                return dict(r)
    raise OwnerError(404, "not_found", "no such request (it may have expired)")


def _finish(rid: str, **fields: Any) -> dict[str, Any]:
    with _lock:
        rows = _load()
        for r in rows:
            if r["id"] == rid:
                r.update(fields, decided=time.time())
                _save(rows)
                return _public(r)
    return {"id": rid, **fields}


def reject(rid: str) -> dict[str, Any]:
    rec = _claim(rid, REJECTED)
    tell_chat(rec)
    return _public(rec)


def approve(rid: str, seen: Any = None) -> dict[str, Any]:
    """Run request *rid* as the owner, if it is still the one her page showed
    (*seen*: its :func:`digest`). Called only from her own dashboard."""
    rec = _claim(rid, RUNNING, seen)
    try:
        result = _run(rec)
    except OwnerError as exc:
        done = _finish(rid, state=FAILED, error=exc.message[:500])
    except Exception as exc:  # noqa: BLE001 - the request ends failed, never stuck running
        logger.exception("issue-radar-ee: owner request %s failed", rid)
        done = _finish(rid, state=FAILED, error=f"the app failed: {type(exc).__name__}")
    else:
        done = _finish(rid, state=DONE, result=result)
    tell_chat({**rec, **done})
    return done


# ------------------------------------------------------------------ the asking chat (#173)

#: The meta kind of the line a decision leaves in the chat that asked.
CHAT_LINE_KIND = "ee_owner_result"
#: The gateway's event loop, kept by :func:`start`: a decision is made off it.
_loop: asyncio.AbstractEventLoop | None = None


def _gateway_state() -> Any:
    from . import ee_design

    return ee_design._gateway_state()


def agent_pid(provider: Any) -> int | None:
    """The process id of the agent a chat's provider runs, or ``None`` (#449).

    The core keeps it as ``_pid`` on the process's own client: an ``AcpClient``, or an
    ``AcpSessionProvider`` on a shared runtime (``_pid`` reads ``runtime.pid``). A
    dashboard chat's provider is the ``AcpProvider`` that wraps that client as
    ``_client`` and has no ``_pid`` of its own, so the pid is read there too."""
    for obj in (provider, getattr(provider, "_client", None)):
        try:
            pid = getattr(obj, "_pid", None)
        except Exception:  # noqa: BLE001 - a client that cannot say has no pid
            pid = None
        if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0:
            return pid
    return None


def asking_chat(pids: list[int]) -> str:
    """The dashboard chat whose agent process is one of *pids* (the shim's parents), or "".

    Each open chat's agent is ``sessions.get_provider("dashboard:<slot>")``, whose
    process id :func:`agent_pid` reads. Nothing here is proof of who asked: it
    picks where the decision is told, and her click is still what runs it."""
    if not pids:
        return ""
    state = _gateway_state()
    slots = getattr(state, "_slots", None)
    sessions = getattr(state, "sessions", None)
    get = getattr(sessions, "get_provider", None)
    if not isinstance(slots, dict) or not callable(get):
        return ""
    wanted = set(pids)
    for key in list(slots):
        try:
            pid = agent_pid(get(f"dashboard:{key}"))
        except Exception:  # noqa: BLE001 - one chat must not hide the others
            continue
        if pid is not None and pid in wanted:
            return str(key)
    return ""


def chat_line(rec: dict[str, Any]) -> str:
    """The one line the asking chat gets: what was asked and how it ended."""
    return f"ee-owner {rec.get('id')}: {outcome_line(rec)}"


def tell_chat(rec: dict[str, Any]) -> bool:
    """Put :func:`chat_line` into the chat that asked, without starting a turn.

    Appended on the gateway's loop (a decision is made in a worker thread). A
    chat that is gone, or no loop, tells nothing; ``ee-owner status`` still
    answers. True when the line was handed to the loop."""
    key = rec.get("asked_chat")
    loop = _loop
    if not isinstance(key, str) or not key or loop is None or loop.is_closed():
        return False
    line = chat_line(rec)

    def append() -> None:
        state = _gateway_state()
        slot = getattr(state, "get_slot", lambda _k: None)(key)
        if slot is None:
            return
        try:
            # A live append (``broadcast`` on) sends the row to the open dashboards as a
            # chat message; the slots update then refreshes the chat list's last line.
            slot.append("assistant", line, "msg msg-a", meta={"kind": CHAT_LINE_KIND, "request": rec.get("id")})
            push = getattr(state, "push_slots_update", None)
            if callable(push):
                push()
        except Exception:  # noqa: BLE001 - telling the chat must not fail the decision
            logger.warning("issue-radar-ee: could not tell chat %s about owner request %s", key, rec.get("id"),
                           exc_info=True)

    try:
        loop.call_soon_threadsafe(append)
    except RuntimeError:  # the loop closed in between
        return False
    return True


def _run(rec: dict[str, Any]) -> dict[str, Any]:
    """The request's one forge write, as ``operator`` on its binding, after the
    checks of the needs-you actions (her token is here, it is not an app account,
    she can write)."""
    from . import ee_creds as creds, ee_needs_you_actions as nya, identity, provider, routes
    from .ee_setup_routes import SetupError
    from .errors import ProviderCliError

    target = _target(rec["host"], rec["project"])  # still connected, same binding
    key = provider.key_from_parts(target["owner"], target["repo"], target["provider"], target["host"])
    op = validate_op(rec.get("op"))
    if identity.operator_not_carried(key.host or None):
        raise OwnerError(409, "credential_not_carried", "your own access token is not on this gateway" + creds.NOT_CARRIED_HINT)
    try:
        with identity.acting_as(identity.OPERATOR, target["binding"]):
            nya._refuse_an_app_account(key)
            if routes._repo_can_write(key) is not True:
                raise OwnerError(403, "repo_read_only", f"your account cannot edit {key.slug}")
            wanted = op["labels"] if op["kind"] == "issue_create" else op["add"]
            if wanted:  # as /labels/apply: only labels the repository has; no label is created
                known = {str(x.get("name")) for x in nya._repo_labels(key) if isinstance(x, dict)}
                unknown = [n for n in wanted if n not in known]
                if unknown:
                    raise OwnerError(400, "unknown_label", f"{key.slug} has no label {', '.join(unknown)}; "
                                     "nothing was written")
            if op["kind"] == "issue_create":
                return _create_issue(key, op)
            return _change_labels(key, op)
    except SetupError as exc:
        raise OwnerError(exc.status, exc.code, exc.message) from None
    except ProviderCliError as exc:
        raise OwnerError(502, "forge_error", f"the code host refused it: {str(exc)[:300]}") from None


def _create_issue(key, op: dict[str, Any]) -> dict[str, Any]:
    if key.provider == "github":
        from . import github_client_writes as ghw

        data = ghw._run_gh_write("POST", f"repos/{key.owner}/{key.repo}/issues",
                                 {"title": op["title"], "body": op["body"], "labels": op["labels"]})
        data = data if isinstance(data, dict) else {}
        number, url = data.get("number"), data.get("html_url")
    else:
        from . import gitlab_client as gl

        data = gl._obj(gl._glab_api(f"projects/{gl.project_path(key.owner, key.repo)}/issues", host=key.host,
                                    method="POST", body={"title": op["title"], "description": op["body"],
                                                         "labels": ",".join(op["labels"])}))
        number, url = data.get("iid"), data.get("web_url")
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        raise OwnerError(502, "forge_error", "the code host did not say which issue it created")
    return {"number": number, "url": url if isinstance(url, str) else None}


def _change_labels(key, op: dict[str, Any]) -> dict[str, Any]:
    from . import routes

    if op["target"] == "issue" or key.provider == "github":  # a GitHub pull request's labels are its issue's
        labels = routes._apply_label_change(key, op["number"], op["add"], op["remove"])
        if labels is None:
            labels = routes._reread_labels_and_patch(key, op["number"])
        names = [x.get("name") if isinstance(x, dict) else x for x in labels or []]
        return {"number": op["number"], "labels": [n for n in names if isinstance(n, str)]}
    from . import gitlab_client as gl

    body: dict[str, Any] = {}
    if op["add"]:
        body["add_labels"] = ",".join(op["add"])
    if op["remove"]:
        body["remove_labels"] = ",".join(op["remove"])
    data = gl._obj(gl._glab_api(f"projects/{gl.project_path(key.owner, key.repo)}/merge_requests/{op['number']}",
                                host=key.host, method="PUT", body=body))
    labels = data.get("labels") if isinstance(data.get("labels"), list) else []
    return {"number": op["number"], "labels": [x for x in labels if isinstance(x, str)],
            "url": data.get("web_url") if isinstance(data.get("web_url"), str) else None}


# ------------------------------------------------------------------ the inbox loop (gateway)

_task: asyncio.Task | None = None


def running() -> bool:
    return _task is not None and not _task.done()


async def start() -> None:
    global _task, _loop
    _loop = asyncio.get_running_loop()
    if running():
        return
    _files._mkdir_private(inbox_root())
    _task = asyncio.create_task(_serve_forever(), name="ee-owner-inbox")


async def stop() -> None:
    global _task
    task, _task = _task, None
    if task is not None:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _serve_forever() -> None:
    passes = 0
    while True:
        try:
            await process_once()
            passes += 1
            if passes % 240 == 0:
                await asyncio.to_thread(_sweep)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - one bad pass must not end the channel
            logger.exception("issue-radar-ee: owner inbox pass failed")
        await asyncio.sleep(POLL_SECS)


def _take_pending(limit: int = 50) -> list[Path]:
    root = inbox_root()
    found: list[tuple[float, Path]] = []
    if not root.is_dir() or root.is_symlink():
        return []
    try:
        with os.scandir(root) as files:
            for f in files:
                rid, dot, ext = f.name.partition(".")
                if dot and ext == "req" and _RID_RE.match(rid) and not f.is_dir(follow_symlinks=False):
                    with contextlib.suppress(OSError):
                        found.append((f.stat(follow_symlinks=False).st_mtime, Path(f.path)))
    except OSError:
        return []
    out = []
    for _, req in sorted(found)[:limit]:
        taken = req.with_suffix(".taken")
        try:
            os.rename(req, taken)
        except OSError:
            continue
        out.append(taken)
    return out


def _sweep() -> None:
    now = time.time()
    with contextlib.suppress(OSError), os.scandir(inbox_root()) as files:
        for f in files:
            with contextlib.suppress(OSError):
                if not f.is_dir(follow_symlinks=False) and f.name.endswith((".resp", ".tmp", ".taken", ".req")) \
                        and now - f.stat(follow_symlinks=False).st_mtime > STALE_SECS:
                    os.unlink(f.path)


def _read_taken(taken: Path) -> dict[str, Any] | str:
    try:
        raw = _files._read_file(taken, MAX_REQUEST)
    finally:
        with contextlib.suppress(OSError):
            taken.unlink()
    try:
        doc = json.loads(raw.decode("utf-8")) if raw is not None else None
    except (UnicodeDecodeError, ValueError):
        doc = None
    return doc if isinstance(doc, dict) else "the request is not a JSON object of this user"


def handle(doc: dict[str, Any] | str) -> tuple[int, Any]:
    """One inbox request: ``submit`` or ``status``. Every refusal is ``{error, message}``."""
    if isinstance(doc, str):
        return 400, {"error": "bad_request", "message": doc}
    try:
        if doc.get("command") == "submit":
            return 200, submit(doc)
        if doc.get("command") == "status":
            return 200, status(doc.get("id"))
        return 400, {"error": "bad_request", "message": "unknown command"}
    except OwnerError as exc:
        return exc.status, {"error": exc.code, "message": exc.message}
    except ee_creds.CredentialError as exc:
        return 409, {"error": exc.code, "message": exc.message}
    except Exception:  # noqa: BLE001 - answer the agent, log the cause
        logger.exception("issue-radar-ee: owner request failed")
        return 500, {"error": "internal", "message": "the app failed to handle the request"}


async def process_once() -> int:
    """Take and answer every waiting request."""
    done = 0
    for taken in await asyncio.to_thread(_take_pending):
        doc = await asyncio.to_thread(_read_taken, taken)
        status_code, body = await asyncio.to_thread(handle, doc)
        try:
            await asyncio.to_thread(_files._answer, taken, status_code, body)
            done += 1
        except OSError:
            logger.warning("issue-radar-ee: could not answer owner request %s", taken.name, exc_info=True)
    return done


# ------------------------------------------------------------------ routes (owner only)


def _route(fn):
    def call(*args):
        from .ee_setup_routes import SetupError

        try:
            return fn(*args)
        except OwnerError as exc:
            raise SetupError(exc.status, exc.code, exc.message) from None
    call.__name__ = fn.__name__
    return call


ROUTES = (
    ("GET", "/owner-requests", "owner_requests", _route(lambda: list_requests()), (), False),
    ("POST", "/owner-requests/{id}/approve", "owner_request_approve", _route(lambda rid, b: approve(rid, (b or {}).get("digest"))), ("id",), True),
    ("POST", "/owner-requests/{id}/reject", "owner_request_reject", _route(lambda rid, _b: reject(rid)), ("id",), True),
)

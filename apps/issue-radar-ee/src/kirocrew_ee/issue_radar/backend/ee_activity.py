"""What the gateway's own processes did (#710): one append-only log, ``activity.jsonl``.

The watcher, the crew wakes, the step runs and the built-in merger write here; the Activity tab
(``GET /activity``) and the door's ``ee-gateway activity`` read it. One JSON object per line:

* ``at``: UTC time; ``process``: :data:`PROCESSES`; ``event``: a fixed word (:data:`EVENTS`);
* ``binding``, ``kind`` (``issue`` or ``mr``), ``number``, ``crew_id``: when there is one;
* ``reason``: a fixed code where the code has one; ``text``: the short sentence the tab shows;
* ``ref``: a step run's ``run_id``, so the run's own record is linked and not copied;
* ``since``: on a ``cleared`` line, when the state it ends began.

**Changes only.** A condition that repeats (the same merge request not merged for the same
reason, the same wake refused for the same reason, a failing pass) is written once when it
appears (:func:`condition`) and once more when it ends (:func:`clear`, ``event`` ``cleared``, or
``pass_recovered`` for the watcher). What holds now is kept beside the log in
``activity-open.json``: one entry per (process, binding, item, reason) with ``since`` and
``seen_at``; a repeat moves ``seen_at`` and writes no line.

**Bounds.** As the step runs (``ee_steps._append_run``): past :data:`LINES_MAX` lines or
:data:`MAX_BYTES`, the last :data:`LINES_KEPT` lines are kept, at most half of the byte cap. A
rotation writes a new file and replaces the old one; no line is ever changed in place.

No secret is written: the texts are fixed words, numbers and the sentences the merger and the
step runner already keep (a step's summary is scrubbed of its values by the runner).
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .ee_should import CODES as _SHOULD_CODES

logger = logging.getLogger(__name__)

# #711: ``check`` is what the gateway is set to do and cannot (``ee_should``), event ``cannot``.
PROCESSES = ("watcher", "wake", "step", "merger", "check")
EVENTS = ("woken", "wake_dropped", "wake_refused", "merged", "not_merged", "pass_failed", "pass_recovered",
          "step_run", "cleared", "cannot")
KINDS = ("issue", "mr")
FILE = "activity.jsonl"
OPEN_FILE = "activity-open.json"
LINES_MAX = 5000
LINES_KEPT = 3000
MAX_BYTES = 2 * 1024 * 1024
TEXT_MAX = 300
READ_MAX = 500

_lock = threading.Lock()


def _codes(sentences: tuple[str, ...]) -> frozenset[str]:
    return frozenset(code(s) for s in sentences)
_appends: dict[Path, int] = {}
#: Per process: when it last ran and how it ended (``{"at", "ok", "text"}``), in this gateway's memory.
_last: dict[str, dict[str, Any]] = {}


def _dir() -> Path:
    from .store import APP_NAME, app_data_dir

    return app_data_dir(APP_NAME)


def _now() -> float:
    return time.time()


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _clip(text: Any) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= TEXT_MAX else s[: TEXT_MAX - 1] + "…"


def code(why: Any) -> str:
    """A fixed code of a sentence such as "waiting for the pipeline (running)": its words before any
    bracket or colon, in lower case with ``_``, so two passes that give the same reason meet."""
    head = re.split(r"[(:;]", str(why or ""), maxsplit=1)[0]
    words = re.findall(r"[a-z0-9]+", head.lower())
    return "_".join(words)[:60] or "other"


#: The reasons that are fixed words of this code, never the code host's (#710, the GPT review of
#: 19f34fc1): what the door passes on as ``reason``. A merger reason that names a check, a branch
#: or a status the code host sends ("waiting for <check>", "targets <branch>") is not here, and the
#: door says ``other`` for it; the tab shows its sentence.
_SENTENCES = (
    # the crew wakes
    "started", "queued", "mid turn", "not run here", "no session", "no readable record", "stopped",
    # the watcher's parts
    "new issues", "needs-you notes", "list reconcile", "routes", "crew sweep",
    # the built-in merger's own sentences (ee_merger: gitlab_ready, github_ready, the sweeps)
    "draft", "unreadable", "not readable", "no head commit", "waiting for GitLab to record the head commit",
    "already merged", "already closed", "already locked", "already not open", "merge state unreadable",
    "waiting for a pipeline", "waiting for a pipeline that a push or a person started",
    "waiting for the head commit's pipeline", "no CI job ran on the head commit",
    "waiting for the pipeline", "no CI job succeeded on the head commit", "no human approval on the head commit",
    "no check succeeded on the head commit", "the merge was refused", "the code host did not merge it",
)
#: A step run's reason: its outcome, and the runner's own error code after it.
_STEP_REASON = re.compile(r"^(ok|failed|refused)(_[a-z_]{1,40})?$")
# #711: the codes of what the gateway is set to do and cannot (``ee_should``) are fixed words too.
FIXED_REASONS = _codes(_SENTENCES) | frozenset(_SHOULD_CODES)


def fixed_reason(reason: Any) -> str | None:
    """*reason* when it is one of this code's fixed words, else ``None``."""
    if not isinstance(reason, str):
        return None
    return reason if reason in FIXED_REASONS or _STEP_REASON.match(reason) else None


def _line(process: str, event: str, *, binding: str | None = None, kind: str | None = None,
          number: int | None = None, crew_id: str | None = None, reason: str | None = None,
          text: str = "", ref: str | None = None, since: str | None = None, at: str | None = None) -> dict[str, Any]:
    assert process in PROCESSES and event in EVENTS, (process, event)
    rec: dict[str, Any] = {"at": at or _iso(_now()), "process": process, "event": event, "text": _clip(text)}
    for name, value in (("binding", binding), ("crew_id", crew_id), ("reason", reason), ("ref", ref),
                        ("since", since)):
        if value:
            rec[name] = str(value)
    if kind in KINDS and isinstance(number, int) and not isinstance(number, bool):
        rec["kind"], rec["number"] = kind, number
    return rec


def _count(p: Path) -> int:
    try:
        with open(p, "rb") as fh:
            return sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 20), b""))
    except FileNotFoundError:
        return 0


def _rotate(p: Path) -> int:
    lines = p.read_text(encoding="utf-8").splitlines()[-LINES_KEPT:]
    size = sum(len(x.encode("utf-8")) + 1 for x in lines)
    while len(lines) > 1 and size > MAX_BYTES // 2:
        size -= len(lines.pop(0).encode("utf-8")) + 1
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, p)
    return len(lines)


def _append(rec: dict[str, Any]) -> None:
    p = _dir() / FILE
    line = json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n"
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if p not in _appends:
        _appends[p] = _count(p)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(line)
    _appends[p] += 1
    if _appends[p] > LINES_MAX or p.stat().st_size > MAX_BYTES:
        _appends[p] = _rotate(p)


def _key(process: str, binding: str | None, item: str, reason: str) -> str:
    return "|".join((process, binding or "", item, reason))


def _load_open() -> dict[str, dict[str, Any]]:
    try:
        data = json.loads((_dir() / OPEN_FILE).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    entries = data.get("open") if isinstance(data, dict) else None
    return {k: v for k, v in (entries or {}).items() if isinstance(k, str) and isinstance(v, dict)}


def _save_open(entries: dict[str, dict[str, Any]]) -> None:
    p = _dir() / OPEN_FILE
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"version": 1, "open": entries}, fh, sort_keys=True, ensure_ascii=False)
    os.replace(tmp, p)


def _item(kind: str | None, number: int | None, crew_id: str | None, extra: str = "") -> str:
    parts = [f"{kind}{number}" if kind and number is not None else "", crew_id or "", extra]
    return ":".join(parts)


def _safe(fn):
    """A view's bookkeeping never fails the process it watches."""
    def wrapped(*args: Any, **kw: Any) -> Any:
        try:
            return fn(*args, **kw)
        except Exception:  # noqa: BLE001
            logger.warning("issue-radar activity: %s not written", fn.__name__, exc_info=True)
            return None
    wrapped.__name__ = fn.__name__
    wrapped.__doc__ = fn.__doc__
    return wrapped


@_safe
def record(process: str, event: str, **fields: Any) -> None:
    """Write one line now: something that happened once (a turn started, a merge request merged)."""
    with _lock:
        _append(_line(process, event, **fields))


@_safe
def condition(process: str, event: str, *, reason: str, binding: str | None = None, kind: str | None = None,
         number: int | None = None, crew_id: str | None = None, text: str = "", item: str = "",
         key: str | None = None, ref: str | None = None) -> bool:
    """A condition seen now. Written once, when it is new; a repeat moves ``seen_at`` only.
    Returns whether a line was written. *key*: what the condition is about, when that is not the
    item the line names (a crew's refused wakes are one condition whatever issue woke it)."""
    k = _key(process, binding, key if key is not None else _item(kind, number, crew_id, item), reason)
    now = _iso(_now())
    with _lock:
        entries = _load_open()
        if k in entries:
            entries[k]["seen_at"] = now
            _save_open(entries)
            return False
        rec = _line(process, event, binding=binding, kind=kind, number=number, crew_id=crew_id, reason=reason,
                    text=text, ref=ref, at=now)
        _append(rec)
        entries[k] = {"process": process, "event": event, "reason": reason, "since": now, "seen_at": now,
                      "text": rec["text"], **{n: rec[n] for n in ("binding", "kind", "number", "crew_id", "ref") if n in rec}}
        _save_open(entries)
        return True


@_safe
def clear(process: str, *, binding: str | None = None, kind: str | None = None, number: int | None = None,
          crew_id: str | None = None, item: str = "", keep: set[str] | frozenset[str] = frozenset(),
          event: str = "cleared", text: str = "", key: str | None = None) -> int:
    """End what was held for this item (every reason but those in *keep*): one ``cleared`` line each.
    Returns how many ended. *key*: as :func:`condition`."""
    prefix = _key(process, binding, key if key is not None else _item(kind, number, crew_id, item), "")
    with _lock:
        entries = _load_open()
        done = [k for k in entries if k.startswith(prefix) and k[len(prefix):] not in keep]
        for k in done:
            e = entries.pop(k)
            _append(_line(process, event, binding=binding, kind=e.get("kind"), number=e.get("number"),
                          crew_id=e.get("crew_id"), reason=e.get("reason"),
                          text=text or f"ended: {e.get('text', '')}", since=e.get("since")))
        if done:
            _save_open(entries)
        return len(done)


@_safe
def clear_others(process: str, binding: str | None, seen: set[tuple[str | None, int | None, str]]) -> int:
    """After a whole pass of *process* on *binding*: end what it held for any item it did not see
    again with the same reason. *seen*: ``(kind, number, reason)`` of what still holds."""
    still = {_key(process, binding, _item(k, n, None), r) for k, n, r in seen}
    prefix = _key(process, binding, "", "").rsplit("|", 2)[0] + "|"
    with _lock:
        entries = _load_open()
        done = [k for k in entries if k.startswith(prefix) and k not in still]
        for k in done:
            e = entries.pop(k)
            _append(_line(process, "cleared", binding=binding, kind=e.get("kind"), number=e.get("number"),
                          crew_id=e.get("crew_id"), reason=e.get("reason"), text=f"ended: {e.get('text', '')}",
                          since=e.get("since")))
        if done:
            _save_open(entries)
        return len(done)


def ran(process: str, ok: bool, text: str = "") -> None:
    """That *process* ran now and how it ended, for the tab's top line (memory only)."""
    _last[process] = {"at": _iso(_now()), "ok": bool(ok), "text": _clip(text)}


# ------------------------------------------------------------------ the read


def _last_lines(p: Path, n: int) -> list[str]:
    with open(p, "rb") as fh:
        pos = fh.seek(0, os.SEEK_END)
        buf = b""
        while pos > 0 and buf.count(b"\n") <= n:
            size = min(64 * 1024, pos)
            pos -= size
            fh.seek(pos)
            buf = fh.read(size) + buf
    lines = buf.split(b"\n")
    if pos > 0:
        lines = lines[1:]
    return [x.decode("utf-8", errors="replace") for x in lines if x.strip()][-n:]


def read(*, limit: int = 200, process: str | None = None, binding: str | None = None,
         number: int | None = None) -> dict[str, Any]:
    """``GET /activity``: the last lines, newest first, filtered; what holds now; each process's last run."""
    limit = max(1, min(int(limit), READ_MAX))
    try:
        # A filter reads further back, so it still finds *limit* lines.
        lines = _last_lines(_dir() / FILE, LINES_KEPT if (process or binding or number is not None) else limit)
    except FileNotFoundError:
        lines = []
    rows: list[dict[str, Any]] = []
    for raw in reversed(lines):
        with contextlib.suppress(ValueError):
            rec = json.loads(raw)
            if not isinstance(rec, dict):
                continue
            if process and rec.get("process") != process:
                continue
            if binding and rec.get("binding") != binding:
                continue
            if number is not None and rec.get("number") != number:
                continue
            rows.append(rec)
            if len(rows) >= limit:
                break
    with _lock:
        held = [e for e in _load_open().values()
                if (not process or e.get("process") == process) and (not binding or e.get("binding") == binding)
                and (number is None or e.get("number") == number)]
    held.sort(key=lambda e: str(e.get("since", "")), reverse=True)
    return {"rows": rows, "open": held, "last": {p: _last.get(p) for p in PROCESSES}, "repos": _repos()}


def _repos() -> dict[str, dict[str, str]]:
    """Each binding's repository ``{provider, host, owner, repo}``, so the tab links a line to its
    issue or merge request. Read from ``roles.json``; an unreadable store gives none."""
    from . import ee_creds

    try:
        roles = ee_creds.load_roles()
    except Exception:  # noqa: BLE001 - the links are left out, the lines are still shown
        return {}
    out: dict[str, dict[str, str]] = {}
    forges = roles.get("forges") or {}
    for bid, b in (roles.get("bindings") or {}).items():
        forge = forges.get(b.get("forge")) if isinstance(b, dict) else None
        owner, _, repo = str((b or {}).get("project") or "").rpartition("/")
        if isinstance(forge, dict) and owner and repo and forge.get("host"):
            out[str(bid)] = {"provider": str(forge.get("kind") or "gitlab"), "host": str(forge["host"]),
                             "owner": owner, "repo": repo}
    return out


def query(raw: dict[str, str]) -> dict[str, Any]:
    """The filters of ``GET /activity`` and ``ee-gateway activity``, checked: ``process``, ``binding``,
    ``number`` and ``limit``. Raises ``ValueError`` with what is wrong."""
    out: dict[str, Any] = {}
    process = (raw.get("process") or "").strip()
    if process:
        if process not in PROCESSES:
            raise ValueError(f"process must be one of {', '.join(PROCESSES)}")
        out["process"] = process
    binding = (raw.get("binding") or "").strip()
    if binding:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", binding):
            raise ValueError("binding is not a binding id")
        out["binding"] = binding
    for name in ("number", "limit"):
        text = (raw.get(name) or "").strip().lstrip("#!")
        if text:
            if not text.isascii() or not text.isdigit() or int(text) < 1:
                raise ValueError(f"{name} must be a positive integer")
            out[name] = int(text)
    return out


async def handle(request: Any) -> Any:
    """``GET /activity`` (#710): the owner's read, as the other set-up reads are."""
    import asyncio
    from functools import partial

    from aiohttp import web

    from . import ee_setup_routes

    denied = await ee_setup_routes._gate(request, "activity")
    if denied is not None:
        return denied
    try:
        args = query(dict(request.query))
    except ValueError as exc:
        return ee_setup_routes._err(400, "bad_request", str(exc))
    return web.json_response(await asyncio.to_thread(partial(read, **args)))

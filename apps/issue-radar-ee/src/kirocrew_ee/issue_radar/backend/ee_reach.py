"""EE (#611): whether the radar can read a repository's code host.

The sweep reads one page of open issues per repository and pass
(``crew_runtime._read_updated_open_issues``); a failed read was only a log line. This module
counts, per repository, the passes in a row in which that read failed and none succeeded:
``note`` is called on each read, ``end_pass`` once per repository at the end of the watcher's
pass. From ``FAILED_PASSES`` passes on, ``stopped(key)`` gives the reason, and "Needs you"
shows one Stopped row for the repository (``ee_needs_you._stopped``); the first good read
clears it. A pass that made no read changes nothing.

In memory only: a restart starts the count again, which errs on the side of no row. The
reason is the kind of failure, never the exception's text, which may quote an address.
"""

from __future__ import annotations

import socket
import threading
import urllib.error

FAILED_PASSES = 5
CODE = "code_host_unreadable"

_lock = threading.Lock()
#: (host, slug casefolded) -> {"ok": bool, "failed": bool, "reason": str} of this pass
_pass: dict[tuple[str, str], dict[str, object]] = {}
#: (host, slug casefolded) -> (passes failed in a row, last reason)
_count: dict[tuple[str, str], tuple[int, str]] = {}


def _key(key) -> tuple[str, str]:
    return (str(key.host or "").casefold(), str(key.slug).casefold())


def reason_of(exc: BaseException | None) -> str:
    """What kind of failure *exc* is, in words, without its text."""
    if exc is None:
        return "the read failed"
    status = getattr(exc, "status", None) or getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if isinstance(status, int) and 500 <= status <= 599:
        return f"it answered HTTP {status}"
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timeout" in type(exc).__name__.casefold():
        return "the read timed out"
    if isinstance(exc, (ConnectionError, urllib.error.URLError, OSError)):
        return f"the network failed ({type(exc).__name__})"
    if isinstance(status, int) and 400 <= status <= 499:
        return f"it answered HTTP {status}"
    return f"the read failed ({type(exc).__name__})"


def note(key, ok: bool, exc: BaseException | None = None) -> None:
    """One read of *key*'s code host in this pass: it answered (*ok*), or failed with *exc*."""
    with _lock:
        cur = _pass.setdefault(_key(key), {"ok": False, "failed": False, "reason": ""})
        if ok:
            cur["ok"] = True
        else:
            cur["failed"] = True
            cur["reason"] = reason_of(exc)


def end_pass(key) -> None:
    """Fold this pass's reads of *key* into the count."""
    k = _key(key)
    with _lock:
        cur = _pass.pop(k, None)
        if cur is None:
            return
        if cur["ok"]:
            _count.pop(k, None)
        elif cur["failed"]:
            n, _why = _count.get(k, (0, ""))
            _count[k] = (n + 1, str(cur["reason"]))


def stopped(key) -> str | None:
    """The reason, once the read of *key* failed ``FAILED_PASSES`` passes in a row; else None."""
    with _lock:
        n, why = _count.get(_key(key), (0, ""))
    return why if n >= FAILED_PASSES else None


def _reset() -> None:
    """For tests."""
    with _lock:
        _pass.clear()
        _count.clear()

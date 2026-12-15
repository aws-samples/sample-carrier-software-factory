"""The gateway reads every repository's code host in the background (#569).

Before #569 the page's own request started each read of the code host, and one read stopped
after 60 seconds: a busy repository needed many rounds, and only while the page stayed open.
Now the app's ``on_startup`` hook (``app.json``, ``hooks.py``) starts one loop in a thread
of its own. It reads every repository the radar serves (radar.py), one after another, with no
deadline for the read as a whole (each request keeps its own timeout), then waits
:data:`INTERVAL_S` and reads them all again. ``on_shutdown`` stops it: the read that runs ends
at its next request. The hooks live in ``hooks.py``, not here (#597): the core's loader makes
a new copy of every module a hook names, and this module's state must have one copy only.

The page never starts a read and never waits for one: ``routes`` answers from
:func:`result`, the last read of each repository that ended, with the time it ended
(``read_at``). Until the first read of a repository has ended, :func:`result` is ``None`` and
:func:`progress` says how far it got ("merge requests N of M, CI records N of M"). "Refresh"
is :func:`read_now`: the loop starts its next round at once.

Both code hosts keep what they read on disk (mrstore.py), so a read after a restart goes on
from there and a read after a whole window asks only for what changed.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from typing import Any

from . import forge, mrstore, radar

logger = logging.getLogger("kirocrew.app.factory-costs.reader")

#: Seconds between the end of one round and the start of the next.
INTERVAL_S = 120.0
#: The window a round reads, in days (routes.FETCH_DAYS); a page that asks for more widens it.
FETCH_DAYS = 30
MAX_DAYS = 90

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop: threading.Event | None = None
_wake = threading.Event()
_results: dict[str, dict[str, Any]] = {}
_progress: dict[str, dict[str, int]] = {}
_days = FETCH_DAYS


def key(repo: radar.Repo) -> str:
    """One repository as the loop knows it: the radar's binding, its code host and its bots."""
    return f"{repo.binding}|{repo.kind}|{repo.base}|{repo.project}|{','.join(sorted(repo.bots))}"


def result(repo: radar.Repo) -> dict[str, Any] | None:
    """The last read of *repo* that ended, with ``read_at``; ``None`` before the first one."""
    with _lock:
        hit = _results.get(key(repo))
        return dict(hit) if hit else None


def progress(repo: radar.Repo) -> dict[str, int]:
    """How far the read that runs got: ``mrs``, ``mrs_total``, ``ci``, ``ci_total`` (0 before it
    started)."""
    with _lock:
        got = dict(_progress.get(key(repo)) or {})
    return {k: int(got.get(k) or 0) for k in ("mrs", "mrs_total", "ci", "ci_total")}


def read_now() -> None:
    """"Refresh": the loop starts its next round now (the one that runs is not cut short)."""
    _wake.set()


def want_days(days: int) -> None:
    """A page asked for *days*: the loop reads at least that far back from its next round on."""
    global _days
    days = max(FETCH_DAYS, min(MAX_DAYS, int(days)))
    with _lock:
        if days <= _days:
            return
        _days = days
    read_now()


def running() -> bool:
    with _lock:
        return _thread is not None and _thread.is_alive() and _stop is not None and not _stop.is_set()


def _read(repo: radar.Repo, days: int, stop: threading.Event) -> dict[str, Any] | None:
    """One read of one repository, or ``None`` when the loop was stopped during it."""
    k = key(repo)

    def tell(**counts: int) -> None:
        with _lock:
            _progress.setdefault(k, {}).update(counts)

    if repo.reason:
        return forge.unread(repo.reason, "radar", **({"fix": repo.fix} if repo.fix else {}))
    try:
        token = repo.token()
    except Exception as exc:  # noqa: BLE001 - the radar's reason, whatever its type
        return forge.unread(f"the radar cannot give its read account's token: {str(exc)[:200]}", "radar")
    res = forge.collect(repo.kind, repo.base, token, repo.project, days=days, deadline_s=math.inf,
                        bots=frozenset(repo.bots), progress=tell, cancel=stop)
    del token
    return None if stop.is_set() else res


def _round(stop: threading.Event) -> None:
    repos, reason = radar.repositories()
    if repos and not reason:
        # Only against a real list (as routes did): a radar that cannot list its repositories
        # must never cost the records the code host has deleted since.
        mrstore.prune([(r.base, r.project) for r in repos if r.kind in forge.KINDS])
        live = {key(r) for r in repos}
        with _lock:
            for k in [k for k in _results if k not in live]:
                del _results[k]
    for repo in repos:
        if stop.is_set():
            return
        with _lock:
            days = _days
        started = time.time()
        try:
            res = _read(repo, days, stop)
        except Exception:  # noqa: BLE001 - one repository never stops the loop
            logger.warning("factory-costs: the read of %s failed", repo.project, exc_info=True)
            res = forge.unread("the read failed; see the gateway's log", "other")
        if res is None:
            return
        with _lock:
            _results[key(repo)] = {**res, "read_at": time.time(), "read_days": days, "read_started": started}
            _progress.pop(key(repo), None)


def _loop(stop: threading.Event) -> None:
    logger.info("factory-costs: the background read starts")
    while not stop.is_set():
        _wake.clear()
        try:
            _round(stop)
        except Exception:  # noqa: BLE001 - the loop keeps going; the next round tries again
            logger.warning("factory-costs: a round of the background read failed", exc_info=True)
        if stop.is_set():
            break
        _wake.wait(INTERVAL_S)
    logger.info("factory-costs: the background read stopped")


def start() -> bool:
    """Start the loop; ``False`` when one runs already (a second start starts none)."""
    global _thread, _stop
    with _lock:
        if _thread is not None and _thread.is_alive() and _stop is not None and not _stop.is_set():
            return False
        old = _thread
        _stop = threading.Event()
        _thread = threading.Thread(target=_loop, args=(_stop,), name="factory-costs-reader", daemon=True)
    if old is not None and old.is_alive():
        old.join(timeout=30)  # a stopped loop ends at its next request
    _thread.start()
    return True


def stop(timeout: float = 30.0) -> None:
    """Stop the loop; the read that runs ends at its next request."""
    global _thread
    with _lock:
        thread, ev = _thread, _stop
    if ev is not None:
        ev.set()
    _wake.set()
    if thread is not None and thread.is_alive():
        thread.join(timeout=timeout)

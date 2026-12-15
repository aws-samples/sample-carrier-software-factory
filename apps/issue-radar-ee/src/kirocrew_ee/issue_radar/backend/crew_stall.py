"""EE (#477): the stall check, the net under every signal wake, with no model call.

Since #446 a crew on GitLab is woken for each change on the forge the sweep knows how to
read. Two cases were left to the idle timer, ``crew_idle_secs``:

1. **A working phase with no turn.** The item is in ``claimed``, ``investigating``,
   ``implementing`` or ``addressing-review``, the crew has no turn running, and its last
   turn ended more than :data:`STALL_AFTER_SECS` ago: a turn that ended early (its ceiling,
   a restart, an idle stop) and left work half done.
2. **A change no signal read.** The item is in a waiting phase, and its issue or merge
   request changed on the forge (``updated_at``, the pipeline's state, a comment count)
   more than :data:`STALL_AFTER_SECS` ago, and the crew took no turn since: a change the
   code has no signal for yet.

Each is a wake with the reason ``#N stalled (<cause>)``. One wake per item and change: a
second one needs a new change, or another :data:`STALL_AFTER_SECS` of a working phase
with no turn. Every wake that started a turn is counted (:func:`counts`), with its issue
and cause.

When the last turn ended is not read from any log: the sweep runs every minute and sees
whether the crew's slot is running, and the last minute it saw it running is the end of
its last turn (``busy_at``), to within one sweep. A crew seen for the first time counts as
having just ended a turn, and so does every crew after a gap of more than
:data:`SWEEP_GAP_SECS` between two sweeps (a restart, a stopped gateway), so nothing wakes
on first sight or for the time nobody watched.

A change made by the crew itself is no stall. An item is read on its phase's own cadence
(``RECHECK_SEC``, up to 5 minutes), so a write the crew made in a turn may be read only after
it. A new reading therefore counts as someone else's change only when the reading before it
was taken after the crew's last turn ended; otherwise, and while the turn runs or the item is
in a working phase, it refreshes the item's reading and starts no clock. A wake that started
a turn counts as the crew's activity at once (:func:`turn_started`), so a turn shorter than
one sweep is not missed.

The state is one file beside ``crew-signals.json``, ``crew-stall.json``, never inside
``crews/``. A missing, unreadable or foreign file is empty: the next sweep seeds it and
wakes nobody, which costs at most one stall delay.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from kiro_crew.atomic_write import atomic_write, read_json_or

from . import store

logger = logging.getLogger("kirocrew.app.issue-radar")

#: How long a working phase may sit with no turn, and a forge change with no turn after it,
#: before the crew is woken: 15 minutes (#477).
STALL_AFTER_SECS = 900

SIGNAL = "stalled"
STALL_SCHEMA = 1

#: The phases a crew acts in: one of these with no turn running is a stall (case 1).
WORKING_PHASES = frozenset({"claimed", "investigating", "implementing", "addressing-review"})

#: Phases with nothing to wake for: ``selected`` is local, the rest are terminal.
_QUIET_PHASES = frozenset({"selected", "resolved", "skipped", "yielded", "handed-back", "preempted"})

#: The fingerprint fields that say the forge changed (case 2). ``issue_updated_at`` and
#: ``pr_updated_at`` move on most changes; the pipeline's state and the comment counts are
#: read too, because a pipeline that ends is not known to move a merge request's
#: ``updated_at`` on every forge.
CHANGE_FIELDS = ("issue_updated_at", "pr_updated_at", "checks", "issue_comments", "pr_comments")

#: Wakes kept for :func:`counts`, newest last.
MAX_WAKES = 500

#: A gap between two sweeps longer than this is downtime (a stopped gateway, a restart): every
#: crew's ``busy_at`` is then set to now, as for a crew seen for the first time, so nothing
#: wakes on the first sweep after it for the time the gateway was not watching. Well above
#: the watcher's longest poll interval (300 s) plus a slow sweep.
SWEEP_GAP_SECS = 1800


def stall_path(owner: str, repo: str, root: Path | None = None) -> Path:
    return store.repo_data_dir(owner, repo, root) / "crew-stall.json"


def read_stall(owner: str, repo: str, root: Path | None = None) -> dict[str, Any]:
    """The state, every section present; empty when missing, unreadable or foreign."""
    out: dict[str, Any] = {"crews": {}, "items": {}, "wakes": []}
    path = stall_path(owner, repo, root)
    if not path.is_file():
        return out
    doc = read_json_or(path, None, logger=logger, what="crew stall checks")
    if not isinstance(doc, dict) or doc.get("schema") != STALL_SCHEMA:
        return out
    for section, kind in (("crews", dict), ("items", dict), ("wakes", list)):
        value = doc.get(section)
        if isinstance(value, kind):
            out[section] = value
    if isinstance(doc.get("swept_at"), (int, float)):
        out["swept_at"] = doc["swept_at"]  # the downtime check (SWEEP_GAP_SECS) needs it
    return out


def write_stall(owner: str, repo: str, state: Mapping[str, Any], root: Path | None = None) -> None:
    atomic_write(
        stall_path(owner, repo, root),
        json.dumps({"schema": STALL_SCHEMA, **state}, indent=2, sort_keys=True),
    )


def change_token(fp: Mapping[str, Any] | None) -> list[Any] | None:
    """What the forge showed of an item, as one comparable value; None with no reading."""
    if not isinstance(fp, Mapping):
        return None
    return [fp.get(name) for name in CHANGE_FIELDS]


def _minutes(secs: float) -> int:
    return max(1, int(secs // 60))


def _clock(stamp: float) -> str:
    return time.strftime("%H:%M UTC", time.gmtime(stamp))


def detect(
    state: dict[str, Any],
    items: Iterable[tuple[str, Mapping[str, Any]]],
    running: Mapping[str, bool],
    fingerprints: Mapping[str, Any],
    now: float,
) -> dict[str, list[tuple[str, int, str]]]:
    """The stalled items, as ``{crew_id: [(item key, number, cause), ...]}``.

    ``items`` are ``(crew_id, item)`` for every open work item of the live crews, and
    ``running`` says for each of those crews whether a turn is running. ``fingerprints``
    are the sweep's marks (``crew-signals.json``), each ``{"fp": ...}``. Updates
    ``state`` in place (``busy_at`` per crew, each item's change token), except the
    marks that say an item was woken: those :func:`commit` writes, and only for a wake
    that started a turn.
    """
    crews = state.setdefault("crews", {})
    marks = state.setdefault("items", {})
    last = state.get("swept_at")
    gap = not isinstance(last, (int, float)) or now - float(last) > SWEEP_GAP_SECS or now < float(last)
    state["swept_at"] = now
    for crew_id, busy in running.items():
        rec = crews.setdefault(crew_id, {})
        if busy or gap or not isinstance(rec.get("busy_at"), (int, float)):
            rec["busy_at"] = now
    out: dict[str, list[tuple[str, int, str]]] = {}
    seen: set[str] = set()
    read_at: dict[str, float] = {}
    for crew_id, item in items:
        number = item.get("number")
        if not isinstance(number, int) or isinstance(number, bool) or number <= 0:
            continue
        phase = str(item.get("phase") or "")
        ikey = f"{crew_id}:{number}"
        seen.add(ikey)
        if phase in _QUIET_PHASES or crew_id not in running:
            continue
        mark = marks.setdefault(ikey, {})
        busy_at = float(crews[crew_id]["busy_at"])
        entry = fingerprints.get(ikey)
        token = change_token(entry.get("fp") if isinstance(entry, Mapping) else None)
        checked = entry.get("checked_at") if isinstance(entry, Mapping) else None
        checked = float(checked) if isinstance(checked, (int, float)) else now
        if token is not None and token != mark.get("token") and (
            "token" not in mark  # first sight: what is there now is known
            or running[crew_id]
            or phase in WORKING_PHASES
            or float(mark.get("read_at") or 0.0) <= busy_at  # read before the turn ended
        ):
            # The crew's own work, or what was there before: read, no clock started.
            mark["token"] = token
            mark.pop("changed_at", None)
            mark.pop("woke_for", None)
        if token is not None:
            read_at[ikey] = checked
        if phase in WORKING_PHASES:
            # Case 1. Measured from the later of the last turn and the last stall wake, so a
            # wake that did not move the item waits another full delay before the next.
            since = max(busy_at, float(mark.get("woke_at") or 0.0))
            if not running[crew_id] and now - since >= STALL_AFTER_SECS:
                cause = f"{phase}, no turn for {_minutes(now - busy_at)} min"
                out.setdefault(crew_id, []).append((ikey, number, cause))
            continue
        # Case 2: a waiting phase.
        if token is None:
            continue
        if token != mark.get("token"):
            mark["token"] = token
            mark["changed_at"] = now
            mark.pop("woke_for", None)
        mark["read_at"] = read_at[ikey]
        changed = mark.get("changed_at")
        if (
            isinstance(changed, (int, float))
            and mark.get("woke_for") != changed
            and not running[crew_id]
            and busy_at < changed
            and now - changed >= STALL_AFTER_SECS
        ):
            cause = f"{phase}, the forge changed at {_clock(changed)}, no turn since"
            out.setdefault(crew_id, []).append((ikey, number, cause))
    for ikey, at in read_at.items():
        marks.setdefault(ikey, {})["read_at"] = at
    for ikey in [k for k in marks if k not in seen]:
        marks.pop(ikey, None)  # a finished item's mark is dead weight
    return out


def turn_started(state: dict[str, Any], started: Mapping[str, bool], now: float) -> None:
    """A wake that started a turn is the crew's activity now, whatever woke it: a turn that
    ends before the next sweep is otherwise never seen running."""
    crews = state.setdefault("crews", {})
    for crew_id, ok in started.items():
        if ok:
            crews.setdefault(crew_id, {})["busy_at"] = now


def commit(
    state: dict[str, Any],
    stalls: Mapping[str, list[tuple[str, int, str]]],
    started: Mapping[str, bool],
    now: float,
) -> None:
    """Mark the stalls whose wake started a turn as woken, and count them."""
    marks = state.setdefault("items", {})
    wakes = state.setdefault("wakes", [])
    for crew_id, found in stalls.items():
        if not started.get(crew_id):
            continue  # no turn: the same stall is found again next sweep
        for ikey, number, cause in found:
            mark = marks.setdefault(ikey, {})
            mark["woke_at"] = now
            if isinstance(mark.get("changed_at"), (int, float)):
                mark["woke_for"] = mark["changed_at"]
            wakes.append({"at": now, "crew_id": crew_id, "number": number, "cause": cause})
    del wakes[:-MAX_WAKES]


def reasons(stalls: Mapping[str, list[tuple[str, int, str]]]) -> dict[str, list[str]]:
    """The wake reasons, ``#N stalled (<cause>)``, per crew."""
    return {cid: [f"#{number} {SIGNAL} ({cause})" for _k, number, cause in found] for cid, found in stalls.items()}


def counts(owner: str, repo: str, root: Path | None = None, window_secs: float = 86400.0,
           now: float | None = None) -> dict[str, dict[str, Any]]:
    """Per crew, the stalled wakes of the last ``window_secs``: ``{count, last}`` with the
    newest wake's issue, cause and time. Read by ``GET /crews``."""
    now = time.time() if now is None else now
    out: dict[str, dict[str, Any]] = {}
    for w in read_stall(owner, repo, root).get("wakes", []):
        if not isinstance(w, dict) or not isinstance(w.get("at"), (int, float)):
            continue
        if now - float(w["at"]) > window_secs:
            continue
        rec = out.setdefault(str(w.get("crew_id") or ""), {"count": 0, "last": None})
        rec["count"] += 1
        rec["last"] = {
            "number": w.get("number"),
            "cause": w.get("cause"),
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(w["at"]))),
        }
    return out

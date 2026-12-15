"""Work items whose issue was closed on the code host, kept in ``crew-forge-closed.json`` (#137).

A crew's work item leaves its open phase only when the crew records it. When the crew
has stopped, or a person or another crew closed the issue, the item stays open on the
crew page and keeps one of the crew's slots. The gateway cannot record into the
crew's ledger for it: a ledger write goes into the crew's own session log, which a
stopped crew does not have (``crew_store_ledger._require_crew_log``).

So the watcher's list reconcile (:mod:`ee_reconcile`) marks such an item here, in a
file the app owns, the way a person's answer to a needs-human pass is kept in
``crew-answer-checks.json``. The ledger reads overlay the mark
(:func:`crew_store_ledger.read_ledger`): the item reads as ``resolved``, ``why``
"closed on the forge", and frees its slot. A mark counts only while it is newer than
the item's own last progress, so a crew that records on the item again (a reopened
issue) is read as it recorded.

A mark is made only for a closed issue (#649): an open issue whose merge request merged
is not done. When a later pass sees a marked issue open again, the mark is dropped only
when its crew is working (not paused, stopped or retired) and has a free slot: the item
then reads as the crew left it, and the crew is woken once for it (``#N reopened``,
:func:`note_reopened`). Otherwise the mark stays for good (``kept``), the item stays
resolved and holds no slot, and the reopened issue is new work for any free crew in scope.

``{"schema": 1, "crews": {crew_id: {str(number): {"at": ISO8601 Z, "why": str,
"by": "issue"|"pr", "pr": n, "kept": true}}}, "reopened": {crew_id: [number, ...]}}``. A ``by: pr``
mark was made before #649; it is read as before and dropped the same way.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kiro_crew.atomic_write import atomic_write, read_json_or

from . import store

logger = logging.getLogger(__name__)

SCHEMA = 1
WHY = "closed on the forge"
#: Marks kept per crew; past it the oldest go (an old mark's item is long terminal).
PER_CREW_LIMIT = 200
_LOCK = threading.Lock()


def path(owner: str, repo: str, root: Path | None = None) -> Path:
    return store.repo_data_dir(owner, repo, root) / "crew-forge-closed.json"


def _read(owner: str, repo: str, root: Path | None) -> dict[str, Any]:
    file = path(owner, repo, root)
    doc = read_json_or(file, None, logger=logger, what="crew forge-closed marks") if file.is_file() else None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or not isinstance(doc.get("crews"), dict):
        return {"schema": SCHEMA, "crews": {}}
    return doc


def marks(owner: str, repo: str, crew_id: str, root: Path | None = None) -> dict[int, dict[str, Any]]:
    """*crew_id*'s marks, ``{number: {"at", "why", "by", "pr", "kept"}}``: ``by`` is
    ``issue`` (the issue was closed) or ``pr`` (merge request ``pr`` was merged or closed,
    before #649). ``kept``: the issue was reopened while the crew could not take it back,
    so the item stays closed for good (#649)."""
    with _LOCK:
        rows = _read(owner, repo, root)["crews"].get(str(crew_id)) or {}
    out: dict[int, dict[str, Any]] = {}
    for k, v in rows.items():
        if isinstance(v, dict) and str(k).isdigit():
            pr = v.get("pr")
            out[int(k)] = {"at": str(v.get("at") or ""), "why": str(v.get("why") or WHY),
                           "by": "pr" if v.get("by") == "pr" else "issue",
                           "pr": pr if isinstance(pr, int) and not isinstance(pr, bool) else None,
                           "kept": v.get("kept") is True}
    return out


def mark(owner: str, repo: str, crew_id: str, number: int, root: Path | None = None, *,
         why: str = WHY, pr: int | None = None) -> None:
    """Mark *crew_id*'s item *number* as done on the code host, now: its issue closed,
    or (*pr* given) that merge request merged or closed."""
    with _LOCK:
        doc = _read(owner, repo, root)
        rows = doc["crews"].setdefault(str(crew_id), {})
        row: dict[str, Any] = {"at": now_stamp(), "why": why, "by": "pr" if pr is not None else "issue"}
        if pr is not None:
            row["pr"] = int(pr)
        rows[str(int(number))] = row
        if len(rows) > PER_CREW_LIMIT:
            for k in sorted(rows, key=lambda k: str(rows[k].get("at") or ""))[: len(rows) - PER_CREW_LIMIT]:
                rows.pop(k, None)
        atomic_write(path(owner, repo, root), json.dumps(doc, indent=2, sort_keys=True))


def clear(owner: str, repo: str, crew_id: str, numbers: list[int], root: Path | None = None) -> None:
    """Drop *crew_id*'s marks of *numbers*: the issue (or merge request) is open again."""
    if not numbers:
        return
    with _LOCK:
        doc = _read(owner, repo, root)
        rows = doc["crews"].get(str(crew_id)) or {}
        for n in numbers:
            rows.pop(str(int(n)), None)
        atomic_write(path(owner, repo, root), json.dumps(doc, indent=2, sort_keys=True))


def keep(owner: str, repo: str, crew_id: str, numbers: list[int], root: Path | None = None) -> None:
    """#649: *crew_id*'s marks of *numbers* stay for good: their issue was reopened while
    the crew could not take it back, so it is new work, and another crew may hold it now."""
    if not numbers:
        return
    with _LOCK:
        doc = _read(owner, repo, root)
        rows = doc["crews"].get(str(crew_id)) or {}
        for n in numbers:
            if isinstance(rows.get(str(int(n))), dict):
                rows[str(int(n))]["kept"] = True
        atomic_write(path(owner, repo, root), json.dumps(doc, indent=2, sort_keys=True))


def note_reopened(owner: str, repo: str, crew_id: str, numbers: list[int], root: Path | None = None) -> None:
    """#649: *crew_id* gets one ``#N reopened`` wake for each of *numbers*."""
    if not numbers:
        return
    with _LOCK:
        doc = _read(owner, repo, root)
        rows = doc.setdefault("reopened", {})
        have = [n for n in rows.get(str(crew_id)) or [] if isinstance(n, int) and not isinstance(n, bool)]
        rows[str(crew_id)] = sorted(set(have) | {int(n) for n in numbers})[-PER_CREW_LIMIT:]
        atomic_write(path(owner, repo, root), json.dumps(doc, indent=2, sort_keys=True))


def reopened(owner: str, repo: str, crew_id: str, root: Path | None = None) -> list[int]:
    """The issues *crew_id* is still to be woken for as reopened."""
    with _LOCK:
        rows = (_read(owner, repo, root).get("reopened") or {}).get(str(crew_id))
    return sorted(n for n in rows or [] if isinstance(n, int) and not isinstance(n, bool)) if isinstance(rows, list) else []


def drop_reopened(owner: str, repo: str, crew_id: str, numbers: list[int], root: Path | None = None) -> None:
    """*crew_id*'s ``reopened`` wake for *numbers* started a turn (or the crew is gone)."""
    if not numbers:
        return
    with _LOCK:
        doc = _read(owner, repo, root)
        rows = doc.get("reopened")
        if not isinstance(rows, dict) or str(crew_id) not in rows:
            return
        left = [n for n in rows.get(str(crew_id)) or [] if n not in set(numbers)]
        if left:
            rows[str(crew_id)] = left
        else:
            rows.pop(str(crew_id), None)
        atomic_write(path(owner, repo, root), json.dumps(doc, indent=2, sort_keys=True))


def now_stamp() -> str:
    """UTC, the crew log's own spelling, so it compares with ``last_progress_at`` as text."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

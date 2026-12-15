"""EE (#653): the wake a crew gets after Resume.

Before this, Resume gave a turn to every live crew the sweep did not wake, also one
with nothing to do (#166). An upgrade or a Resume then spent credits on a turn per idle
crew that read the ledger, found nothing and ended.

Now a crew the sweep did not wake gets a turn after Resume only when it holds an item in
a working phase (:data:`crew_stall.WORKING_PHASES`) -- work a turn cut by Stop, Hard stop
or an upgrade left half done. A crew holding no such item gets no turn.

The wake is persisted here, beside ``crew-signals.json`` and ``crew-stall.json``, so a
wake that started no turn (the crew was mid-turn, or the wake failed) is given again at
the next sweep pass, until a turn starts. One mark per crew: ``{crew_id: {"number",
"phase"}}``. A mark is dropped once the crew's wake started a turn, or the crew no longer
holds a working-phase item (it finished it, or moved it to a waiting phase). A missing,
unreadable or foreign file is empty, which costs at most the crews not being re-woken on
the next pass -- the stall check (:mod:`crew_stall`) still catches the held item after
its own delay.

#654: Resume on one crew's page uses the same mark, with ``"by": "crew"``
(:func:`mark_crew`): the crew is woken for its held working item with ``#N: you hold it
in <phase>; you were resumed``, until a turn starts. A pause of the crew drops its mark
(:func:`drop`). Resume of one crew gives no other turn: the pass it asks for wakes the
crew for what changed while it was paused, from the marks a pause now keeps.

Every write takes one lock per repository (``crew-resume.lock``) and reads the file again
inside it, so a Resume click and a watcher pass never write from two snapshots: a pass
settles only the marks it read (:func:`settle`), and a mark written since stays (#654,
review of 050174f5).
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kiro_crew import platform_compat
from kiro_crew.atomic_write import atomic_write, read_json_or

from . import store
from .crew_stall import WORKING_PHASES

logger = logging.getLogger("kirocrew.app.issue-radar")

RESUME_SCHEMA = 1

#: A mark written by Resume on the crew's own page (#654), not by the factory's Resume.
BY_CREW = "crew"


def resume_path(owner: str, repo: str, root: Path | None = None) -> Path:
    return store.repo_data_dir(owner, repo, root) / "crew-resume.json"


def _lock_path(owner: str, repo: str, root: Path | None = None) -> Path:
    return store.repo_data_dir(owner, repo, root) / "crew-resume.lock"


@contextmanager
def _locked(owner: str, repo: str, root: Path | None) -> Iterator[None]:
    """The one lock of this file's writers. Call off the event loop (``asyncio.to_thread``)."""
    path = _lock_path(owner, repo, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600, exist_ok=True)
    with open(path, "r+") as fd:
        with platform_compat.file_lock(fd.fileno(), exclusive=True):
            yield


def update(
    owner: str,
    repo: str,
    change: Callable[[dict[str, dict[str, Any]]], None],
    root: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Read, change in place and write the pending wakes under the lock; returns the result."""
    with _locked(owner, repo, root):
        pending = read_pending(owner, repo, root)
        change(pending)
        write_pending(owner, repo, pending, root)
        return pending


def settle(
    owner: str,
    repo: str,
    seen: Mapping[str, Mapping[str, Any]],
    kept: Mapping[str, Mapping[str, Any]],
    root: Path | None = None,
) -> None:
    """A pass's result, merged into the file as it is now. ``seen`` is what the pass read;
    ``kept`` what it still owes. A mark the pass read is replaced by its kept one, or
    removed, only while the file still holds what the pass read; a mark written since
    (a Resume during the pass) stays. A mark the pass adds (``kept`` but not ``seen``)
    is written unless one was written since."""

    def change(pending: dict[str, dict[str, Any]]) -> None:
        for cid in set(seen) | set(kept):
            if pending.get(cid) != (dict(seen[cid]) if cid in seen else None):
                continue  # written since the pass read it: not the pass's to settle
            if cid in kept:
                pending[cid] = dict(kept[cid])
            else:
                pending.pop(cid, None)

    update(owner, repo, change, root)


def read_pending(owner: str, repo: str, root: Path | None = None) -> dict[str, dict[str, Any]]:
    """The crews with a resume wake still owed, as ``{crew_id: {"number", "phase"}}``.

    Empty when the file is missing, unreadable or foreign, and any mark that is not a
    ``{"number": int, "phase": str}`` is dropped rather than read as a wake for #0."""
    path = resume_path(owner, repo, root)
    if not path.is_file():
        return {}
    doc = read_json_or(path, None, logger=logger, what="crew resume wakes")
    if not isinstance(doc, dict) or doc.get("schema") != RESUME_SCHEMA:
        return {}
    crews = doc.get("crews")
    if not isinstance(crews, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for crew_id, mark in crews.items():
        if not isinstance(mark, Mapping):
            continue
        number = mark.get("number")
        phase = mark.get("phase")
        if (
            isinstance(number, int)
            and not isinstance(number, bool)
            and number > 0
            and isinstance(phase, str)
            and phase in WORKING_PHASES
        ):
            out[str(crew_id)] = {"number": number, "phase": phase}
            if mark.get("by") == BY_CREW:
                out[str(crew_id)]["by"] = BY_CREW
    return out


def write_pending(
    owner: str, repo: str, pending: Mapping[str, Mapping[str, Any]], root: Path | None = None
) -> None:
    """Write the pending wakes; an empty set removes the file so no stale mark lingers."""
    path = resume_path(owner, repo, root)
    if not pending:
        path.unlink(missing_ok=True)
        return
    atomic_write(
        path,
        json.dumps(
            {"schema": RESUME_SCHEMA, "crews": {str(k): dict(v) for k, v in pending.items()}},
            indent=2,
            sort_keys=True,
        ),
    )


def held_working_item(items: Iterable[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The first item (newest progress first) the crew holds in a working phase, as the
    mark ``{"number", "phase"}``; ``None`` when it holds none."""
    for item in items:
        number = item.get("number")
        phase = str(item.get("phase") or "")
        if (
            isinstance(number, int)
            and not isinstance(number, bool)
            and number > 0
            and phase in WORKING_PHASES
        ):
            return {"number": number, "phase": phase}
    return None


def reason(mark: Mapping[str, Any]) -> str:
    """The wake reason of point 1: ``#N: you hold it in <phase>; the factory was resumed``,
    or ``...; you were resumed`` for a mark of the crew's own Resume (#654)."""
    who = "you were resumed" if mark.get("by") == BY_CREW else "the factory was resumed"
    return f"#{mark['number']}: you hold it in {mark['phase']}; {who}"


def mark_crew(
    owner: str, repo: str, crew_id: str, items: Iterable[Mapping[str, Any]], root: Path | None = None
) -> bool:
    """#654: Resume on a crew's page. Marks the crew when it holds a working-phase item and
    answers whether it did; a crew that holds none gets no mark and so no turn of its own."""
    held = held_working_item(items)

    def change(pending: dict[str, dict[str, Any]]) -> None:
        if held is None:
            pending.pop(crew_id, None)
        else:
            pending[crew_id] = {**held, "by": BY_CREW}

    update(owner, repo, change, root)
    return held is not None


def drop(owner: str, repo: str, crew_id: str, root: Path | None = None) -> None:
    """#654: a pause of the crew drops its mark, whoever wrote it."""
    update(owner, repo, lambda pending: pending.pop(crew_id, None), root)

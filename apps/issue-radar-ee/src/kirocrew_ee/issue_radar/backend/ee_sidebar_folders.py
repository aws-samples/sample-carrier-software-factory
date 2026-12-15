"""Each repository's two sidebar folders, and the crews' chats filed into one of them (#566).

The owner's decisions of 2026-11-30: Issue Radar EE files a crew's chat itself; the crews'
folder is a top-level folder of its own, next to the folder of the person's chats and not
inside it, one per repository; a folder name that is already taken gets a number.

* **Two folders per repository.** "Crews - <repository>" holds the repository's crew chats,
  its triage crew's included. "Issue Radar - <repository>" holds the chats a person opens from
  Issue Radar's pages: an investigation, a design chat and a route chat (the UI files those,
  ``repoChatFolder`` in ``ui/issue-radar-ee/lib/agentSession.ts``). "New product on the
  factory" keeps its folder "Issue Radar - factory" by name: it has no repository yet. Both
  are top-level.
* **Kept by id.** Each folder's id is kept for its repository in the app's data dir
  (``sidebar_folders.json``, next to ``config.json``, which holds the repositories' settings),
  and found by that id afterwards, so a person may rename or move the folder. A kept id whose
  folder is gone (the person deleted it) is made again.
* **A taken name gets a number.** When another top-level folder already has the name, the
  folder is "<name> 2", then 3. Before #566 the person's folder was found by its name, so two
  repositories called ``calc`` shared one; now the second gets "Issue Radar - calc 2". A
  folder of this app with the plain name that no repository keeps yet (one made before #566)
  is taken over by the first repository that asks, so the chats already filed there stay with
  it.
* **A crew chat is filed once.** The record keeps, per chat, the ``created_at`` of the chat it
  filed. A crew's chat whose ``created_at`` is not that one (a new chat, or one made before
  #566) is filed when it has no folder, and left where it is when the person filed it
  somewhere. Either way it is noted, so a chat the person moves later stays where they put it,
  also across a restart (the core keeps a chat's ``created_at`` and ``folder_id`` with its
  metadata). This is what the first start after the upgrade does for the crew chats already
  there: :func:`file_repo_crews` runs from the watcher's start pass.

The core's own paths do the writes: ``create_folder_record`` (the app as ``owner_app``) for a
folder, and for a chat the same span as the core's cron placement
(``dashboard/cron_inject.py``): the slot-metadata lock, then ``save_slot_off_loop``. Both are
behind :func:`_create_folder` and :func:`_place`, which tests replace. A failure is logged and
retried on the next pass: filing must never stop a crew.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from pathlib import Path
from typing import Any

from kiro_crew.atomic_write import atomic_write, read_bytes_with_retry
from kiro_crew.loop_lock import LoopBoundLock

from . import provider
from .store_repos import APP_NAME, data_dir

logger = logging.getLogger(__name__)

CREWS = "crews"
CHATS = "chats"
#: The folder name of each kind, before the repository's name.
PREFIX = {CREWS: "Crews - ", CHATS: "Issue Radar - "}
RECORD = "sidebar_folders.json"
#: The core cuts a folder's name at 100 characters.
MAX_NAME = 100

_LOCK = threading.Lock()
#: One lock for every folder decision of every repository: a takeover and a number read the
#: folders and the ids other repositories keep, so two repositories of one name asking at
#: once must not both take the same folder or the same number.
_FOLDER_LOCK = LoopBoundLock()


def repo_id(key: provider.RepoKey) -> str:
    """The record's key for a repository: its code host and its path."""
    return f"{key.provider}|{key.host}|{key.owner}/{key.repo}"


def _path(data: Path | None) -> Path:
    return data_dir(data) / RECORD


def _read(data: Path | None) -> dict[str, Any]:
    path = _path(data)
    if not path.is_file():
        return {}
    try:
        doc = json.loads(read_bytes_with_retry(path).decode("utf-8"))
    except (OSError, ValueError):
        return {}
    repos = doc.get("repos") if isinstance(doc, dict) else None
    return repos if isinstance(repos, dict) else {}


def read_record(key: provider.RepoKey, data: Path | None = None) -> dict[str, Any]:
    """The repository's record: ``crews`` and ``chats`` (folder ids) and ``filed``."""
    with _LOCK:
        entry = _read(data).get(repo_id(key))
    return dict(entry) if isinstance(entry, dict) else {}


def _update(key: provider.RepoKey, data: Path | None, change: Any) -> dict[str, Any]:
    with _LOCK:
        repos = _read(data)
        entry = repos.get(repo_id(key))
        entry = dict(entry) if isinstance(entry, dict) else {}
        change(entry)
        repos[repo_id(key)] = entry
        atomic_write(_path(data), json.dumps({"repos": repos}, indent=2, sort_keys=True))
    return entry


def _kept_ids(data: Path | None) -> set[str]:
    with _LOCK:
        repos = _read(data)
    return {str(e.get(k)) for e in repos.values() if isinstance(e, dict) for k in (CREWS, CHATS) if e.get(k)}


def folder_name(kind: str, repo: str) -> str:
    """The folder's plain name: "Crews - <repository>" or "Issue Radar - <repository>"."""
    return (PREFIX[kind] + repo)[:MAX_NAME]


def free_name(base: str, taken: set[str]) -> str:
    """*base*, or "<base> <n>" from 2 on, the first that no name in *taken* is (case-folded)."""
    folded = {t.strip().casefold() for t in taken}
    if base.strip().casefold() not in folded:
        return base
    n = 2
    while True:
        suffix = f" {n}"
        candidate = base[: MAX_NAME - len(suffix)] + suffix
        if candidate.casefold() not in folded:
            return candidate
        n += 1


def _folders(state: Any) -> list[dict[str, Any]]:
    return [f for f in (getattr(state, "_folders", None) or ()) if isinstance(f, dict)]


async def _create_folder(state: Any, name: str) -> str:
    """Make a top-level folder through the core's single create path; its id, ``""`` refused."""
    from kiro_crew.dashboard.chat_folders import (
        FolderCreateError,
        FolderNameExistsError,
        create_folder_record,
    )

    try:
        folder = await create_folder_record(state, name=name, request_app=APP_NAME, refuse_duplicate_name=True)
    except FolderNameExistsError:
        return ""
    except FolderCreateError as exc:
        logger.warning("issue-radar: sidebar folder %r not made: %s", name, exc)
        return ""
    if folder.get("reused"):
        return ""  # a twin of this name: the caller numbers the next one
    push = getattr(state, "push_slots_update", None)
    if callable(push):
        push()
    return str(folder.get("id") or "")


async def ensure_folder(state: Any, key: provider.RepoKey, kind: str, data: Path | None = None) -> str:
    """The id of the repository's folder of *kind*, made (or taken over) on first use.

    ``""`` when the core refused to make it; the next pass asks again."""
    if not hasattr(state, "_folders"):
        return ""
    async with _FOLDER_LOCK:
        kept = str((await asyncio.to_thread(read_record, key, data)).get(kind) or "")
        folders = _folders(state)
        if kept and any(str(f.get("id")) == kept for f in folders):
            return kept
        base = folder_name(kind, key.repo)
        top = [f for f in folders if not f.get("parent_id")]
        kept_anywhere = await asyncio.to_thread(_kept_ids, data)
        # A folder of this app with the plain name that no repository keeps: one made before
        # #566 found it by its name; the first repository to ask takes it over.
        for f in top:
            fid = str(f.get("id") or "")
            if (fid and fid not in kept_anywhere and str(f.get("owner_app") or "") == APP_NAME
                    and str(f.get("name") or "").strip().casefold() == base.casefold()):
                await asyncio.to_thread(_update, key, data, lambda e: e.__setitem__(kind, fid))
                return fid
        taken = {str(f.get("name") or "") for f in top}
        for _ in range(20):
            name = free_name(base, taken)
            fid = await _create_folder(state, name)
            if fid:
                await asyncio.to_thread(_update, key, data, lambda e: e.__setitem__(kind, fid))
                return fid
            if name in taken:  # pragma: no cover - free_name never returns a taken name
                break
            taken.add(name)  # made meanwhile by someone else, or refused: try the next number
        return ""


async def _place(state: Any, slot: Any, folder_id: str) -> bool:
    """File *slot* into *folder_id* as the core's cron placement does; whether it committed."""
    from kiro_crew.dashboard.chat_folders import _slot_meta_txn_lock, note_folder_filed
    from kiro_crew.dashboard.chat_persistence import save_slot_off_loop
    from kiro_crew.dashboard.chat_utils import slot_history_key

    async with _slot_meta_txn_lock(state):
        if str(getattr(slot, "folder_id", "") or ""):
            return False  # filed meanwhile (the person): leave it
        slot.folder_id = folder_id
        slot._folder_changed = True
        committed = False
        try:
            committed = bool(await save_slot_off_loop(
                state, slot, force=True, best_effort=False,
                expected_history_key=slot_history_key(slot), expected_slot_name=slot.key,
            ))
        except Exception:  # noqa: BLE001 - a placement must never fail the crew's pass
            logger.warning("issue-radar: persisting %s's folder failed", slot.key, exc_info=True)
        if not committed:
            if getattr(slot, "folder_id", "") == folder_id:
                slot.folder_id = ""
            return False
        note_folder_filed(state, folder_id)
    push = getattr(state, "push_slots_update", None)
    if callable(push):
        push()
    return True


async def file_crew_slot(state: Any, key: provider.RepoKey, slot: Any, data: Path | None = None) -> str:
    """File one crew's chat into the repository's crews folder, once per chat.

    Returns what happened: ``"filed"``, ``"kept"`` (the person filed it elsewhere),
    ``"done"`` (this chat was handled before) or ``"retry"`` (no folder or the write did
    not commit: the next pass tries again). Never raises."""
    if not hasattr(state, "_folders"):
        return "retry"  # not the dashboard's state (a stand-in): no sidebar to file into
    try:
        skey = str(getattr(slot, "key", "") or "")
        created = str(getattr(slot, "created_at", "") or "")
        if not skey:
            return "retry"
        record = await asyncio.to_thread(read_record, key, data)
        filed = record.get("filed") if isinstance(record.get("filed"), dict) else {}
        if skey in filed and filed.get(skey) == created:
            return "done"
        outcome = "kept"
        if not str(getattr(slot, "folder_id", "") or ""):
            fid = await ensure_folder(state, key, CREWS, data)
            if not fid or not await _place(state, slot, fid):
                if str(getattr(slot, "folder_id", "") or ""):
                    outcome = "kept"  # the person filed it while this ran
                else:
                    return "retry"
            else:
                outcome = "filed"

        def note(entry: dict[str, Any]) -> None:
            marks = entry.get("filed") if isinstance(entry.get("filed"), dict) else {}
            entry["filed"] = {**marks, skey: created}

        await asyncio.to_thread(_update, key, data, note)
        return outcome
    except Exception:  # noqa: BLE001 - filing must never stop a crew
        logger.warning("issue-radar: filing a crew chat of %s failed", key.slug, exc_info=True)
        return "retry"


async def file_repo_crews(state: Any, key: provider.RepoKey, crews: list[dict[str, Any]],
                          data: Path | None = None) -> int:
    """The start pass: every crew of the repository whose chat the gateway holds; how many
    were filed now."""
    from .crew_runtime_session import _slot_key

    get = getattr(state, "get_slot", None)
    n = 0
    for crew in crews:
        slot = get(_slot_key(crew)) if callable(get) else None
        if slot is not None and await file_crew_slot(state, key, slot, data) == "filed":
            n += 1
    return n


"""Issue Radar EE: the list caches compared with the code host, on a timer (#137).

The open issue and open merge request lists are cached with no age limit, and until
this pass only a person's page load or Refresh read them again. With no dashboard tab
open the crews' briefings, Needs you and the crew pages kept serving lists from days
before: a merged merge request still open, a closed issue still waiting.

:func:`reconcile_due` runs from the watcher's loop (``watch._poll_once``), the only
always-on loop in the app, for every connected repository: at the first cycle after
the gateway starts and then every :data:`RECONCILE_SECS`. Each pass reads the open
issues and the open merge requests through the repository's own provider client
(``provider.client_for``), so GitHub, GitLab and Azure DevOps go through the same
code, and rewrites the two list caches:

* the issue list, as ``GET /issues?refresh=1`` writes it;
* the merge request list, enriched as ``GET /pulls?refresh=1`` writes it. A list
  whose enrichment is not complete is not written (its rows would read as "checks
  unknown" until the next refresh); the cached rows that are no longer open are
  dropped from it instead, so a merged or closed change leaves the list either way;
* every crew's open work items: one whose issue is closed is marked closed on the forge
  (:mod:`crew_forge_closed`), and reads as ``resolved``, its slot free, even when its
  crew has stopped. A merged merge request alone marks nothing (#649). A marked issue
  that is open again goes back to its crew when the crew is working and has a free
  slot, with one ``#N reopened`` wake; otherwise it is new work for any crew.

A failed read changes no cache and is remembered: :func:`freshness` answers when the
list was last read and whether the last read failed, and the list routes put it in
their answer, so a page can say "as of <time>" instead of passing old rows off as
current.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any

from . import provider, store

logger = logging.getLogger("kirocrew.app.issue-radar")

#: How often each connected repository's lists are read again.
RECONCILE_SECS = 600

_LOCK = threading.Lock()
#: slot -> {"at": last attempt, "ok_at": last good read, "error": "" or the failure}
_STATE: dict[str, dict[str, Any]] = {}


def _slot(key: provider.RepoKey) -> str:
    return f"{key.provider}|{key.host}|{key.owner}/{key.repo}".lower()


def freshness(key: provider.RepoKey) -> dict[str, Any]:
    """``{"reconciled_at", "reconcile_error"}`` of the last pass for *key*: when the
    lists were last read from the code host by this pass (0: not yet since the
    gateway started) and why the last pass failed ("" when it did not)."""
    with _LOCK:
        row = dict(_STATE.get(_slot(key)) or {})
    return {"reconciled_at": float(row.get("ok_at") or 0), "reconcile_error": str(row.get("error") or "")}


def is_due(key: provider.RepoKey, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    with _LOCK:
        row = _STATE.get(_slot(key))
    return row is None or now - float(row.get("at") or 0) >= RECONCILE_SECS


def reconcile(key: provider.RepoKey, root: Path | None = None) -> dict[str, Any]:
    """Read *key*'s open issues and open merge requests and rewrite the list caches.

    Never raises. ``{"issues": n | None, "pulls": n | None, "dropped": [numbers],
    "error": ""}``: ``None`` for a list that could not be read."""
    if root is None:
        root = store.provider_root(root=None, provider=key.provider, host=key.host)
    out: dict[str, Any] = {"issues": None, "pulls": None, "dropped": [], "error": ""}
    errors: list[str] = []
    try:
        client, pkw = provider.client_for(key), provider.call_kwargs(key)
    except Exception as exc:  # noqa: BLE001 - an unknown provider is a failed read
        client, pkw = None, {}
        errors.append(f"client: {type(exc).__name__}")
    if client is not None:
        open_issues: set | None = None
        open_pulls: set | None = None
        try:
            issues = store.refresh_issues_cache(
                key.owner, key.repo, lambda: client.list_open_issues(key.owner, key.repo, **pkw),
                root=root, state="open",
            )
            out["issues"] = len(issues)
            open_issues = {i.get("number") for i in issues if isinstance(i, dict)}
        except Exception as exc:  # noqa: BLE001 - the cache stays as it was
            errors.append(f"issues: {type(exc).__name__}")
        try:
            out["pulls"], out["dropped"], open_pulls = _reconcile_pulls(key, root, client, pkw)
        except Exception as exc:  # noqa: BLE001 - the cache stays as it was
            errors.append(f"pulls: {type(exc).__name__}")
        if open_issues is not None and open_pulls is not None:
            locked: list[str] = []
            try:
                out["closed_items"] = _mark_closed_items(key, root, client, pkw, open_issues, open_pulls, locked)
            except Exception as exc:  # noqa: BLE001 - the ledgers read as they were
                errors.append(f"ledgers: {type(exc).__name__}")
            if locked:
                # #772: a crew whose log was locked was not read; its items stay as they are.
                out["locked_crews"] = locked
                errors.append(f"locked crew logs: {', '.join(locked)}")
    out["error"] = "; ".join(errors)
    now = time.time()
    with _LOCK:
        row = _STATE.setdefault(_slot(key), {})
        row["at"] = now
        row["error"] = out["error"]
        if not errors:
            row["ok_at"] = now
    if errors:
        logger.warning("issue-radar-ee: the lists of %s were not read again: %s", key.slug, out["error"])
    return out


def read_open_issues(key: provider.RepoKey, root: Path | None = None) -> bool:
    """Read *key*'s open issues into the list cache now, as a pass does, between passes (#508).
    ``True`` when the list was read. Never raises; a failed read leaves the cache as it was."""
    if root is None:
        root = store.provider_root(root=None, provider=key.provider, host=key.host)
    try:
        client, pkw = provider.client_for(key), provider.call_kwargs(key)
        store.refresh_issues_cache(key.owner, key.repo, lambda: client.list_open_issues(key.owner, key.repo, **pkw),
                                   root=root, state="open")
        return True
    except Exception as exc:  # noqa: BLE001 - the next walk or pass reads again
        logger.warning("issue-radar-ee: the open issues of %s were not read: %s", key.slug, type(exc).__name__)
        return False


def _reconcile_pulls(key: provider.RepoKey, root: Path | None, client: Any, pkw: dict) -> tuple[int, list[int], set]:
    pulls = client.list_open_pulls(key.owner, key.repo, **pkw)
    open_numbers = {p.get("number") for p in pulls if isinstance(p, dict)}
    enriched = client.enrich_pulls(key.owner, key.repo, pulls, "open", **pkw)
    snapshot = store.read_pulls_snapshot(key.owner, key.repo, root=root, state="open")
    cached = list((snapshot or {}).get("rows") or [])
    dropped = sorted(p.get("number") for p in cached
                     if isinstance(p, dict) and p.get("number") not in open_numbers)
    if client.enrichment_complete(enriched):
        store.write_pulls_cache(key.owner, key.repo, enriched, root=root, state="open")
    elif dropped:
        # Not enriched: keep the cached rows that are still open, drop the rest. The
        # rows kept are as old as they were, so the write keeps their read time.
        kept = [p for p in cached if isinstance(p, dict) and p.get("number") in open_numbers]
        store.write_pulls_cache(key.owner, key.repo, kept, root=root, state="open",
                                fetched_at=time.time() - float((snapshot or {}).get("age_sec") or 0))
    return len(pulls), dropped, open_numbers


def _mark_closed_items(key: provider.RepoKey, root: Path | None, client: Any, pkw: dict,
                       open_issues: set, open_pulls: set, locked: list[str] | None = None
                       ) -> list[tuple[str, int]]:
    """Mark every crew's open work item whose issue is closed on the code host
    (:mod:`crew_forge_closed`). Each candidate is read once more on its own before it is
    marked (a list can be capped, and a mark frees a crew's slot); one failed read skips
    that item only. A merged or closed merge request alone marks nothing (#649): an open
    issue is not done because of its merge request.

    A marked issue that is open again (#649) goes back to its crew when the crew is
    working and has a free slot: the mark is dropped, whatever made it, and the crew is
    woken once (``#N reopened``). Otherwise the mark stays: the item stays resolved and
    holds no slot, and the issue is new work for any free crew in scope.

    #772: a crew whose log could not be locked is skipped in this pass (its items stay as they
    are) and named in *locked*; it is never read as a crew with no items."""
    from . import crew_forge_closed, crew_store
    from .crew_runtime_session import is_live

    marked: list[tuple[str, int]] = []
    for crew in crew_store.list_crews(key.owner, key.repo, root):
        cid = str(crew.get("id") or "")
        if not cid:
            continue
        try:
            _give_back(key, root, crew, cid, open_issues, open_pulls, is_live(crew))
            items = crew_store.list_work_items(key.owner, key.repo, cid, root, open_only=True)
        except crew_store.CrewLogLocked:
            if locked is not None:
                locked.append(cid)
            continue
        for item in items:
            number = item.get("number")
            if not isinstance(number, int) or number in open_issues:
                continue
            try:
                if _state(client.get_issue_detail(key.owner, key.repo, number, **pkw)) != "closed":
                    continue
                crew_forge_closed.mark(key.owner, key.repo, cid, number, root)
            except Exception as exc:  # noqa: BLE001 - one item must not stop the others
                logger.warning("issue-radar-ee: #%s of %s was not checked against the code host: %s",
                               number, key.slug, type(exc).__name__)
                continue
            marked.append((cid, number))
    if marked:
        logger.info("issue-radar-ee: %d work item(s) of %s done on the code host: %s", len(marked), key.slug, marked)
    return marked


def _give_back(key: provider.RepoKey, root: Path | None, crew: dict[str, Any], cid: str,
               open_issues: set, open_pulls: set, live: bool) -> None:
    """#649: *crew*'s marks whose issue is open again. A ``by: pr`` mark made before #649
    on an open issue counts as such too, and so does one whose merge request is open
    again. They are dropped, and the crew woken, only while the crew is *live* and has a
    free slot for them. The others are kept for good: the issue is new work, and a crew
    that takes it must not lose it when this crew is working again."""
    from . import crew_forge_closed, crew_store

    marks = crew_forge_closed.marks(key.owner, key.repo, cid, root)
    back = sorted(n for n, m in marks.items() if not m["kept"]
                  and (n in open_issues or (m["by"] == "pr" and m["pr"] in open_pulls)))
    if not back:
        return
    room = len(back) if live else 0
    limit = crew.get("max_open")
    if live and isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
        room = limit - len(crew_store.list_work_items(key.owner, key.repo, cid, root, open_only=True))
    back, kept = back[:max(0, room)], back[max(0, room):]
    crew_forge_closed.keep(key.owner, key.repo, cid, kept, root)
    if not back:
        return
    # Only an item the overlay closed comes back: one the crew itself finished stays as
    # the crew recorded it, and its issue is new work (``crew_runtime``).
    items = {it.get("number"): it for it in crew_store.list_work_items(key.owner, key.repo, cid, root)}
    wake = [n for n in back if (items.get(n) or {}).get("closed_on_forge")]
    crew_forge_closed.clear(key.owner, key.repo, cid, back, root)
    crew_forge_closed.note_reopened(key.owner, key.repo, cid, wake, root)
    if wake:
        logger.info("issue-radar-ee: %s of %s reopened, back with crew %s", wake, key.slug, cid)


def _state(detail: Any) -> str:
    return str((detail or {}).get("state") or "").lower() if isinstance(detail, dict) else ""

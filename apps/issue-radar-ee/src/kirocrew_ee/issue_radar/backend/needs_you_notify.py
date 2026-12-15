"""One bell note when something starts to need the person (#100).

Since #99, T1 and T2 merge without a person, so the person is needed only when a
change waits for them: an approval (the Approve rows of ``GET /needs-you``) or a
thing no crew can clear (its Fix rows), or, since #347, a step or a route that needs them (the
Route rows: a person's step that is free, a question on a step, a dropped step, a held merge
request, a refused or a finished route, and the rows of design section 10 for what is stuck).
The watcher (``watch.py``) calls :func:`poll` for every connected repository each cycle (60 s by default, as the
merger's tick). It reads the same rows the Overview shows, from local files
(:func:`ee_needs_you.needs_you`), and pushes one note on the Kiro Crew
notification bus for each row that is new or whose reason changed. A row that
stays as it was pushes nothing; a row that went away is forgotten, so it pushes
again if it comes back.

The note: title ``!N needs you: <reason>`` (``#N`` for an issue), body the action
and the title, ``group_key`` ``needs-you:<owner>/<repo>!<N>``, and the Overview as
its address with the row in the query (the bus takes a dashboard path only). It
goes through the ``needs-you`` channel the manifest declares and the same per-app
rate limiter as every other push of the app; a note the limiter defers, or one
the history did not keep, is tried again on the next cycle.

What was pushed is kept in ``<repository data>/ee-needs-you-notified.json``
(``{"!58": "<signature>"}``). A Route row is kept under ``route:<kind>:<parent>:<step>:<merge
request>`` (:func:`route_ref`, ``0`` for a part that does not apply) with a signature of its kind,
parent, step and reason: it rings once, and again only when one of them changes. The first pass on a repository, with no such file,
only writes it, and only from a complete answer (not stale, and not while the merger's last runs
failed): turning the app on announces nothing that was already waiting.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any
from urllib.parse import quote

from aiohttp import web

from kirocrew_ee.issue_radar.backend import ee_creds, ee_needs_you, provider, route_view, store
from kirocrew_ee.issue_radar.backend.app_page import PAGE
from kiro_crew.apps.manager import app_lifecycle_lock
from kiro_crew.dashboard.handlers import notifications_push
from kiro_crew.notifications.bus import NotificationPayload, NotificationValidationError

logger = logging.getLogger("kirocrew.app.issue-radar")

APP_NAME = "issue-radar-ee"
#: Channel id, as ``app.json``'s ``notifications.channels`` declares it.
CHANNEL = "needs-you"
STATE_FILE = "ee-needs-you-notified.json"
#: Rows kept in the state file; the Overview has far fewer.
KEPT_MAX = 500
_MAX_TITLE_CHARS = 200
_MAX_BODY_CHARS = 1000

DELIVERED, DROPPED, DEFERRED = "delivered", "dropped", "deferred"

#: The groups whose rows wait for the person on a change, and the action the note names.
GROUPS = {"approve": "Approve", "fix": "Fix", "route": "Route"}
#: #611: the Stopped row "The radar cannot read <host>" (``ee_reach``) and its key in the state file.
UNREADABLE_CODE = "code_host_unreadable"
UNREADABLE_REF = "unreadable"


def _path(key: provider.RepoKey) -> Path:
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    return store.repo_data_dir(key.owner, key.repo, root) / STATE_FILE


def _read(key: provider.RepoKey) -> dict[str, str] | None:
    """What was pushed, or ``None`` when nothing was ever kept (the first pass)."""
    try:
        doc = json.loads(_path(key).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}
    rows = doc.get("notified") if isinstance(doc, dict) else None
    return {k: v for k, v in rows.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(rows, dict) else {}


def _write(key: provider.RepoKey, rows: dict[str, str]) -> None:
    rows = dict(list(rows.items())[-KEPT_MAX:])
    ee_creds._write_private(_path(key), json.dumps({"version": 1, "notified": rows}, indent=2) + "\n")


def rows_of(key: provider.RepoKey, answer: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """``{ref: row}`` of the rows a note is pushed for. ``ref`` is ``!N`` for a merge
    request (``#N`` on GitHub, which shares one number space) and ``#N`` for an issue.
    An Approve row of a built design (``final_merge``) is the person's next step on an
    issue, not a wait: it is left out."""
    mr = "!" if key.provider == "gitlab" else "#"
    out: dict[str, dict[str, Any]] = {}
    for group in answer.get("groups") or []:
        if group.get("key") == "stopped":
            # #611: the one Stopped row that rings: the radar cannot read the code host. It
            # rings once when it comes, and again only when it went away and came back.
            for row in group.get("rows") or []:
                if (row.get("stopped") or {}).get("code") == UNREADABLE_CODE:
                    out[UNREADABLE_REF] = {**row, "_action": "Fix"}
            continue
        action = GROUPS.get(group.get("key"))
        for row in group.get("rows") or [] if action else []:
            ref = row.get("ref") or {}
            number = ref.get("number")
            if row.get("kind") == "route" and isinstance(row.get("route"), dict):
                # #347: one row each by what it is about, whether or not it has an issue to point at.
                out[route_ref(row)] = {**row, "_action": action}
                continue
            if not isinstance(number, int) or row.get("kind") not in ("approve", "fix"):
                continue
            sigil = mr if ref.get("type") == "pull" else "#"
            out[f"{sigil}{number}"] = {**row, "_action": action}
    return out


def route_ref(row: dict[str, Any]) -> str:
    """The key of a route row (#347): its kind, parent and step, and the merge request of a held one.
    ``route:held_pr:300:306:58``; a part that does not apply is ``0``."""
    route = row["route"]
    number = (row.get("ref") or {}).get("number") if route.get("kind") == "held_pr" else None
    return f"route:{route_view.route_key(route)}:{number or 0}"


def signature(row: dict[str, Any]) -> str:
    """What makes a row the same state: its group, its kind and reason, and the head it is at. A
    route row (#347): the kind of the route row, its parent, its step and its reason."""
    if isinstance(row.get("route"), dict):
        route = row["route"]
        return json.dumps([row["_action"], route.get("kind"), route.get("parent"), route.get("step"),
                           row.get("reason") or ""])
    if (row.get("stopped") or {}).get("code") == UNREADABLE_CODE:
        # #611: once while it lasts, whatever the reason of the latest failed read.
        return json.dumps([row["_action"], UNREADABLE_CODE])
    head = (row.get("approve") or row.get("fix") or {}).get("head_sha") or ""
    return json.dumps([row["_action"], (row.get("fix") or {}).get("kind", ""), row.get("reason") or "", head])


def payload(key: provider.RepoKey, ref: str, row: dict[str, Any]) -> NotificationPayload:
    reason = ee_needs_you._text(row.get("reason")) or "waits for your approval"
    # A route row (#347) may point at no issue (the routes of the repository are not kept): its note
    # then says "Routes", and its address is the Overview alone.
    number = (row.get("ref") or {}).get("number")
    label = ref
    if ref == UNREADABLE_REF:
        label = key.slug
    if row.get("route"):
        sigil = "!" if key.provider == "gitlab" and row["ref"] and row["ref"].get("type") == "pull" else "#"
        label = f"{sigil}{number}" if number else "Routes"
    title = f"{label} needs you: {reason}"
    body = f"{row['_action']}: {ee_needs_you._text(row.get('title'))}"
    kind = "pull" if (row.get("ref") or {}).get("type") == "pull" else "issue"
    # The whole identity: a slug alone names a repository on public GitHub (ui ee/needsLink.ts).
    url = (f"{PAGE}?owner={quote(key.owner, safe='')}&repo={quote(key.repo, safe='')}"
           f"&provider={quote(key.provider, safe='')}&host={quote(key.host, safe='')}"
           + (f"&needs={kind}-{number}" if number else "")
           # #347: the exact route row (``route_view.route_key``; the page's ``data-route-key``).
           + (f"&route={quote(route_view.route_key(row['route']), safe='')}" if isinstance(row.get("route"), dict) else ""))
    return NotificationPayload(
        source=f"app:{APP_NAME}", channel=f"{APP_NAME}.{CHANNEL}",
        title=title[:_MAX_TITLE_CHARS], body=body[:_MAX_BODY_CHARS],
        group_key=f"needs-you:{key.owner}/{key.repo}{':' if row.get('route') else ''}{ref}".lower(), url=url,
        meta={"app": APP_NAME, "owner": key.owner, "repo": key.repo, "ref": ref,
              **({"number": number} if number else {}), "action": row["_action"].lower(),
              "url": str((row.get("approve") or row.get("fix") or {}).get("url") or "")})


async def push(state: Any, note: NotificationPayload, *, channel: str = CHANNEL) -> str:
    """Push *note* as ``ci_watch.push_ci_failure`` does: the *channel* the manifest
    declares (``needs-you`` by default; the release notice's bell uses ``release``, #271),
    the app's rate limiter, delivered once the history kept it. Never raises."""
    bus = getattr(state, "notification_bus", None) if state is not None else None
    if bus is None:
        return DROPPED
    try:
        async with app_lifecycle_lock(APP_NAME):
            declared = await asyncio.to_thread(notifications_push._resolve_app_channels, APP_NAME) or {}
            if channel not in declared:
                logger.warning("issue-radar: the %r channel is not available", channel)
                return DROPPED
            if not bus.is_registered(note.channel):
                bus.register_channel(note.channel, declared[channel])
        note.validate()
    except NotificationValidationError as exc:
        logger.warning("issue-radar: dropped an invalid needs-you note: %s", exc)
        return DROPPED
    except Exception as exc:  # noqa: BLE001 - never fatal to a watch cycle
        logger.warning("issue-radar: could not register the needs-you channel: %s", exc)
        return DROPPED
    limiter = getattr(state, "notification_rate_limiter", None)
    if limiter is not None and not limiter.allow(APP_NAME):
        logger.info("issue-radar: notification rate limit reached, deferring a needs-you note")
        return DEFERRED
    try:
        bus.push(note)
    except Exception as exc:  # noqa: BLE001
        logger.warning("issue-radar: needs-you notification failed: %s", exc)
        return DEFERRED
    persist = getattr(state, "last_notification_persist", None)
    if persist is not None:
        try:
            if not await persist:
                return DEFERRED
        except Exception as exc:  # noqa: BLE001
            logger.warning("issue-radar: needs-you note persistence raised: %s", exc)
            return DEFERRED
    return DELIVERED


async def poll(app: web.Application, key: provider.RepoKey) -> int:
    """One pass over *key*: push a note for each row that is new or changed. Returns
    how many were delivered."""
    answer = await asyncio.to_thread(ee_needs_you.needs_you, key)
    rows = rows_of(key, answer)
    kept = await asyncio.to_thread(_read, key)
    now = {ref: signature(row) for ref, row in rows.items()}
    if kept is None:  # the first pass: what already waits is not news
        # Seeded only from a complete answer: a list built from no cache or an old one, or while the
        # merger's last runs failed, may lack what already waits, and the next pass would announce it.
        # A merger that does not report at all (`none`, `words`) is as complete as it gets.
        if answer.get("stale") or answer.get("merger_report") == "failed":
            return 0
        await asyncio.to_thread(_write, key, now)
        return 0
    state, delivered, out = app.get("state"), 0, {}
    for ref, sig in now.items():
        if kept.get(ref) == sig:
            out[ref] = sig
            continue
        result = await push(state, payload(key, ref, rows[ref]))
        if result == DELIVERED:
            delivered += 1
        if result != DEFERRED:
            out[ref] = sig  # a dropped note cannot succeed later; a deferred one is tried again
        elif ref in kept:
            out[ref] = kept[ref]
    if out != kept:
        await asyncio.to_thread(_write, key, out)
    return delivered

"""EE U1: who an action will be recorded as, shown BEFORE the action.

``GET /api/apps/issue-radar-ee/acting-as?owner&repo[&provider&host]`` answers, for
one repository, the login every role acts under on the code host and, when the
repository's issues live in a separate tracker, on the tracker:

    {"you":        {"code_host": "ee-operator",   "tracker": "operator"},
     "background": {"code_host": "ee-automation", "tracker": "ee-automation"},
     "merge":      {"code_host": "ee-merger"},
     "triage":     {"code_host": "ee-triager"},
     "crews":      {"c_16218cc3": {"code_host": "ee-crew-alpha", "tracker": "ee-automation"}},
     "per_role":   true}

``per_role`` is false when no role identities are configured (no ``roles.json``
and no legacy ``identities.json`` entry for the code host): then every action,
human or crew, is recorded as the one gateway login, and the UI says exactly that.
``you`` and ``background`` are resolved without a binding, as the dashboard and
app-tool calls run; ``merge``, ``triage`` and the crews with the repository's
binding (``identity.binding_for``), as the merger loop and crews run.

Logins are read from the forge under each role's own credential and cached for
``_TTL`` seconds, so a page that shows the line on every detail pane costs one
read per role, not one per render. On GitHub a personal access token answers
``GET /user``; a GitHub App answers ``GET /app`` and is shown as ``<slug>[bot]``.
A role whose call would be refused (no credential) shows as blank.
"""

from __future__ import annotations

import asyncio
import time
from functools import partial
from typing import Any

from aiohttp import web

from . import crew_store, ee_creds, identity, provider, redmine_tracker, routes

_TTL = 600.0
_cache: dict[tuple[str, str, str, str], tuple[float, str]] = {}
_REFUSED = object()


def _ref(host: str, role: str, binding: str | None) -> object:
    """The credential *role* would use on *host* for *binding*; ``None`` for the
    owner's login, or ``_REFUSED`` when the call would be refused."""
    try:
        return identity.credential_for(host, role, binding)
    except ee_creds.CredentialError:
        return _REFUSED


def _login(kind: str, scope: str, role: str, read, binding: str | None = None) -> str:
    k = (kind, scope, role, binding or "")
    hit = _cache.get(k)
    now = time.monotonic()
    if hit and now - hit[0] < _TTL:
        return hit[1]
    try:
        with identity.acting_as(role, binding):
            value = str(read() or "")
    except Exception:  # noqa: BLE001 - an unreadable login shows as unknown, never fails the page
        value = ""
    _cache[k] = (now, value)
    return value


def acting_as(key: provider.RepoKey, root: Any) -> dict[str, Any]:
    legacy = identity.load_identities().get(key.host) or {}
    store = ee_creds.load_roles()
    # Any role store at all (even one broken, or one for other hosts only) means
    # crews and steps here are per-role or refused, not "one gateway login".
    configured = bool(store.get("broken") or store["credentials"] or store["forges"] or store["bindings"])
    binding_id = identity.binding_for(key.host, f"{key.owner}/{key.repo}")
    code = provider._CLIENTS.get(key.provider)
    kwargs = provider.call_kwargs(key)
    binding = (
        redmine_tracker.binding_for(key.host, key.owner, key.repo) if key.host else None
    )

    def code_login(role: str, scope: str | None = None) -> str:
        if not code:
            return ""
        ref = _ref(key.host, role, scope)
        if ref is _REFUSED:
            return ""  # the call would be refused: do not spawn gh/glab to learn that
        # The reference is part of the cache key, so a changed roles.json shows
        # the new account at once instead of after the TTL. A GitHub App role is
        # answered as <slug>[bot] by get_current_login itself (GET /app).
        return _login(f"code:{ref or ''}", key.host, role, partial(code.get_current_login, **kwargs), scope)

    def tracker_login(role: str) -> str:
        if binding is None:
            return ""
        return _login(
            "tracker",
            binding["url"],
            role,
            partial(redmine_tracker.get_current_login, binding),
        )

    def pair(role: str, scope: str | None = None) -> dict[str, str]:
        out = {"code_host": code_login(role, scope)}
        if binding is not None:
            out["tracker"] = tracker_login(role)
        return out

    def step(role: str) -> dict[str, str]:
        # Shown when the step has a credential (its own or automation's, which is
        # what its actions are recorded as) or a legacy entry; empty when EE is
        # not set up or the role is refused (its calls never run).
        ref = _ref(key.host, role, binding_id)
        if role in legacy or (ref is not None and ref is not _REFUSED):
            return {"code_host": code_login(role, binding_id)}
        return {}

    crews: dict[str, dict[str, str]] = {}
    for crew in crew_store.list_crews(key.owner, key.repo, root):
        cid = str(crew.get("id") or "")
        if cid:
            crews[cid] = pair(identity.crew_role(cid), binding_id)
    op_ref = _ref(key.host, identity.OPERATOR, None)
    op_spec = store["credentials"].get(op_ref) if isinstance(op_ref, str) else None
    # T19: a bundle left the person's token out, so their dashboard actions are refused
    # here; their login is not read (that call would only be refused).
    not_carried = isinstance(op_spec, dict) and op_spec.get("kind") == ee_creds.NOT_CARRIED
    return {
        "per_role": bool(legacy) or configured,
        "tracker": "redmine" if binding is not None else "",
        "you_not_carried": not_carried,
        "you": {"code_host": "", **({"tracker": ""} if binding is not None else {})}
        if not_carried else pair(identity.OPERATOR),
        "background": pair(identity.AUTOMATION),
        "merge": step(identity.MERGER),
        "triage": step(identity.TRIAGER),
        "crews": crews,
    }


async def handle_acting_as(request: web.Request) -> web.Response:
    from . import crew_routes

    key, early = await crew_routes._query_preamble(request)
    if early is not None:
        return early
    body = await asyncio.to_thread(acting_as, key, routes._scope(key))
    return web.json_response({**routes._identity(key), **body})

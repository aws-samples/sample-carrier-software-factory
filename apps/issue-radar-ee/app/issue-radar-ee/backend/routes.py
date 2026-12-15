"""Bridge: run the forked Issue Radar (``kirocrew_ee.issue_radar``) as a third-party app.

The fork keeps the builtin convention -- ``register_routes(aiohttp_app)`` adding
absolute ``/api/apps/issue-radar-ee/...`` routes and ``on_startup`` hooks -- so the
3600-odd forked tests keep running unchanged. A third-party app cannot add routes
to the gateway router (it is frozen by the time hooks run); it hands the
gateway's catch-all ``RouteRegistry`` a list of ``AppRoute``. This shim records
what the fork registers on a throwaway Application and translates it.
"""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import web

from kiro_crew.apps.route_registry import AppRoute

from . import _vendor  # noqa: F401 - vendor/ on sys.path before kirocrew_ee is imported

logger = logging.getLogger("kirocrew.app.issue-radar-ee")

PREFIX = "/api/apps/issue-radar-ee"


def _collect(fork_register) -> tuple[list[tuple[str, str, Any]], web.Application]:
    probe = web.Application()
    fork_register(probe)
    out: list[tuple[str, str, Any]] = []
    for route in probe.router.routes():
        method = route.method.upper()
        if method == "HEAD":
            continue
        info = route.resource.get_info() if route.resource is not None else {}
        path = info.get("path") or info.get("formatter") or ""
        if not path.startswith(PREFIX):
            logger.warning("issue-radar-ee: skipping route outside the app prefix: %s %s", method, path)
            continue
        out.append((method, path[len(PREFIX):] or "/", route.handler))
    return out, probe


def _adapt(handler):
    async def _h(request: web.Request, ctx) -> web.StreamResponse:  # noqa: ARG001
        # U1: a cookie-authenticated request is a PERSON pressing a button, so its
        # forge calls run under the operator identity; an internal-secret caller
        # (a crew's MCP tool) stays on the app's automation identity.
        from kirocrew_ee.issue_radar.backend import identity

        role = identity.AUTOMATION if request.get("internal_auth") else identity.OPERATOR
        with identity.acting_as(role):
            return await handler(request)

    return _h


def register_routes(ctx) -> list[AppRoute]:
    from kirocrew_ee.issue_radar.backend import routes as fork_routes

    collected, probe = _collect(fork_routes.register_routes)
    ctx.logger.info("issue-radar-ee: bridging %d forked routes", len(collected))
    # The fork's startup/cleanup hooks (watcher, deps refresh) are run from
    # backend.hooks with the real gateway Application.
    globals()["_STARTUP"] = list(probe.on_startup)
    globals()["_CLEANUP"] = list(probe.on_cleanup)
    # The handlers of the crews' agent routes, for the ee-crew inbox on a core
    # without app agent routes (backend.hooks, kirocrew_ee...ee_crew_inbox).
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox

    globals()["_AGENT_HANDLERS"] = {(m, p): h for m, p, h in collected if (m, p) in ee_crew_inbox.ROUTES}
    return [AppRoute(method=m, path=p, handler=_adapt(h)) for m, p, h in collected]

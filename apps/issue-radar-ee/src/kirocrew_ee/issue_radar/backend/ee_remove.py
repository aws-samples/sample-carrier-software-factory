"""Remove a repository from this gateway: ``POST /bindings/{id}/remove`` (#202,
``ee-config remove <binding> [--gateway-only]``). Contract:
``docs/modules/config.md``, "Removing a repository from the gateway"; design:
``docs/designs/operation-d-remove.md``, "The order".

Owner only and JSON only, through ``ee_setup_routes._handler`` like every setup
route. Refused unless the factory is stopped on this gateway (``ee_gateway``)
and nothing is still finishing there (``ee_gateway.finishing``: a crew turn, a
step or the old merger sweep that Stop let run to its end), so no crew turn, step
or sweep runs while the parts go. In this order:

1. Each claim a crew of the binding holds (an open item of its ledger with a
   claim comment) is released AS THAT CREW: the claim label comes off the issue
   and the claim comment is rewritten with ``phase=handed-back``, so another
   crew, on another gateway, takes the issue through the normal claim.
2. Those crews are retired.
3. The binding's steps, the binding with its stored access check, and the
   repository's connection go.
4. Without ``gateway_only``: every account only this binding uses is removed
   through ``ee_account_manage.account_remove``, so a GitLab token the app made
   is revoked on the forge. With ``gateway_only`` an account is only forgotten
   here. The person's own token (an ``operator`` of a forge or of any binding,
   this one included, or one not carried in a bundle) is never removed: it is
   listed.

The answer says what was done. Without ``gateway_only`` it lists under
``not_revoked`` every account the app did not revoke on the forge, with its login
and kind: the start of the person's list. With ``gateway_only`` the repository
stays with its other gateways, so ``not_revoked`` is empty and every account this
gateway forgot, the person's own token too, is under ``kept_on_code_host`` (#595):
the code host keeps them, and none is the person's to delete while the repository
stays.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from . import (
    crew_store,
    crew_store_ledger,
    ee_account_manage,
    ee_account_record,
    ee_accounts,
    ee_config,
    ee_creds,
    ee_gateway,
    ee_steps,
    identity,
    provider,
    store,
)
from . import ee_setup_routes as setup
from .crew_runtime_prompt import CLAIM_LABEL
from .crew_store_records import TERMINAL_PHASES
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

RELEASED = "released: the factory was removed from this gateway"
#: The phase a released claim's marker carries: a finished claim, never a live one.
RELEASED_PHASE = "handed-back"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _released_body(crew: dict[str, Any], crew_id: str, pr: Any) -> str:
    name = str(crew.get("name") or crew_id)
    return (f"👻 **{name}** · Kiro Crew Issue Radar\n{RELEASED}\n\n"
            f"<!-- kirocrew-crew v=1 id={crew_id} phase={RELEASED_PHASE} "
            f"pr={pr if isinstance(pr, int) else ''} updated={_now()} -->")


def _edit_claim_comment(key: provider.RepoKey, number: int, comment_id: int, body: str) -> None:
    """Rewrite one claim comment under the acting role (the crew's own account)."""
    if key.provider == provider.GITLAB:
        from . import gitlab_client

        gitlab_client._glab_api(
            f"projects/{gitlab_client.project_path(key.owner, key.repo)}/issues/{int(number)}/notes/{int(comment_id)}",
            host=key.host, method="PUT", body={"body": body})
        return
    from . import github_client

    github_client.update_issue_comment(key.owner, key.repo, int(comment_id), body)


#: A ledger phase before the claim comment is posted: there is no claim to release.
_BEFORE_CLAIM = frozenset({"selected"})


def _claim_comment_from_marker(client: Any, key: provider.RepoKey, number: int, crew_id: str) -> int | None:
    """The crew's own live claim comment on the issue, read from its public marker:
    for a ledger item that lost its ``claim_comment_id``. Run as the crew: only a
    comment the crew's own account wrote counts, because anyone who can comment can
    write a marker naming the crew. ``None`` when the login cannot be read."""
    from .github_client_detail import CLAIM_HISTORY_PHASES, find_crew_claim

    login = str(client.get_current_login(**provider.call_kwargs(key)) or "").strip().casefold()
    if not login:
        return None
    rows = client.list_issue_timeline(key.owner, key.repo, number, **provider.call_kwargs(key))
    live = [c for c in find_crew_claim([r for r in rows or [] if isinstance(r, dict)], crew_id)
            if c["phase"] not in CLAIM_HISTORY_PHASES and isinstance(c["comment_id"], int)
            and str(c.get("actor") or "").strip().casefold() == login]
    return live[0]["comment_id"] if live else None


def _release_claims(key: provider.RepoKey, root: Any, bid: str, crew_id: str,
                    crew: dict[str, Any]) -> tuple[list[int], list[dict[str, Any]]]:
    """Release every claim *crew_id* holds, as the crew: ``(released numbers,
    failures)``. A failure is reported, never retried another way. An item that
    lost its comment id gets it from the crew's marker on the issue; with no marker
    found the label still comes off and the issue is reported."""
    ledger = crew_store_ledger.read_ledger(key.owner, key.repo, crew_id, root)
    released: list[int] = []
    failed: list[dict[str, Any]] = []
    client = provider.client_for(key)
    for item in ledger.get("items") or []:
        number, comment = item.get("number"), item.get("claim_comment_id")
        phase = item.get("phase")
        if phase in TERMINAL_PHASES or phase in _BEFORE_CLAIM or not isinstance(number, int):
            continue
        try:
            with identity.acting_as(identity.crew_role(crew_id), bid):
                if not isinstance(comment, int):
                    comment = _claim_comment_from_marker(client, key, number, crew_id)
                client.remove_issue_label(key.owner, key.repo, number, CLAIM_LABEL, **provider.call_kwargs(key))
                if comment is None:
                    failed.append({"crew": crew_id, "number": number, "error": "claim_comment_not_found"})
                    continue
                _edit_claim_comment(key, number, comment, _released_body(crew, crew_id, item.get("pr_number")))
        except Exception as exc:
            failed.append({"crew": crew_id, "number": number, "error": type(exc).__name__})
            continue
        released.append(number)
    return released, failed


#: Fields of ``account_remove``'s answer (or its error) carried into this answer.
_DETAIL = ("left_token_id", "left_token_place", "message", "strays")


def _kind(spec: dict[str, Any], entry: dict[str, Any]) -> str:
    if spec.get("kind") == "github-app":
        return "github_app"
    if ee_account_manage._app_made(spec, entry):
        return "app_made"
    return "pasted"


def _accounts_of(roles: dict[str, Any], bid: str) -> list[str]:
    """Accounts this binding uses and nothing else does, by reference: every use
    names this binding. A use with no binding (a forge's ``fallback``, or a forge
    role no repository takes) is the forge's, so that account stays."""
    not_accounts = ee_accounts._not_accounts(roles)
    out = []
    for ref, uses in sorted(ee_accounts._uses(roles).items()):
        if ref in not_accounts or ref not in roles["credentials"]:
            continue
        if uses and all(u.get("binding") == bid for u in uses):
            out.append(ref)
    return out


def remove_binding(bid: str, body: dict[str, Any]) -> dict[str, Any]:
    """``POST /bindings/{id}/remove`` ``{confirm: id, gateway_only?: bool}``."""
    setup._only(body, ("confirm", "gateway_only"))
    setup._check_id(bid, "binding id")
    gateway_only = body.get("gateway_only", False)
    if not isinstance(gateway_only, bool):
        raise SetupError(400, "bad_request", "gateway_only must be true or false")
    if not ee_gateway.stopped():
        raise SetupError(409, "gateway_not_stopped",
                         "stop the factory on this gateway first (carrier pause <name> --force), then remove")
    roles = setup._load()
    binding = roles["bindings"].get(bid)
    if binding is None:
        raise SetupError(404, "binding_not_found", f"no binding {bid}")
    if body.get("confirm") != bid:
        raise SetupError(400, "bad_request", "confirm must repeat the binding's id")
    forge = roles["forges"].get(binding.get("forge")) or {}
    key = setup._repo_key(forge, str(binding.get("project") or ""))
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    from . import redmine_tracker

    if redmine_tracker.binding_for(key.host, key.owner, key.repo):
        # Its issues and claim comments are in Redmine, which this removal does not release yet.
        raise SetupError(409, "tracker_not_supported",
                         "this repository's issues are in Redmine; removing it is not supported yet, "
                         "because its crews' claims there would stay live")
    accounts = _accounts_of(roles, bid)  # before the binding goes: afterwards nothing names them
    try:  # before anything changes: a step file that cannot be read would leave this binding's steps behind
        steps = sorted(ee_steps.load_steps().get(bid) or {})
    except ee_steps.StepError as exc:
        raise SetupError(409, "steps_unreadable",
                         f"the steps file cannot be read, so this binding's steps cannot be removed: {exc.message}; "
                         "fix or delete it, then remove") from None
    own = ee_config.human_refs(roles)[0]  # the binding's own operator too, before it goes

    # 1-2. Claims, as each crew; then the crews.
    released: dict[str, list[int]] = {}
    not_released: list[dict[str, Any]] = []
    retired: list[str] = []
    for crew_id in sorted(binding.get("crews") or {}):
        crew = crew_store.read_crew(key.owner, key.repo, crew_id, root) or {}
        if crew and not crew.get("retired_at"):
            done, failed = _release_claims(key, root, bid, crew_id, crew)
            if done:
                released[crew_id] = done
            not_released += failed
            crew_store.retire_crew(key.owner, key.repo, crew_id, root)
            retired.append(crew_id)

    # 3. Steps, the binding (with its access check), the connection.
    for step in steps:
        ee_steps.delete_step(bid, step)

    def unmap(roles_: dict[str, Any]) -> None:
        if bid in roles_["bindings"]:
            roles_["bindings"][bid]["crews"] = {}

    setup._mutate(unmap)
    setup.delete_binding(bid)
    disconnected = store.remove_connected_repo(key.owner, key.repo, provider=key.provider, host=key.host)

    # 4. Accounts only this binding used.
    roles = setup._load()
    removed, kept = [], []
    for ref in accounts:
        spec = roles["credentials"].get(ref) or {}
        entry = ee_account_record.get(ref)
        check = entry.get("check") if isinstance(entry.get("check"), dict) else {}
        item = {"ref": ref, "login": check.get("login"), "kind": _kind(spec, entry)}
        if ref in own or spec.get("kind") == ee_creds.NOT_CARRIED:
            kept.append({**item, "kind": "own_token", "why": "your own token: delete it yourself if you wish"})
            continue
        try:
            if gateway_only:
                ee_account_manage._forget(ref)
                said: dict[str, Any] = {}
            else:
                said = ee_account_manage.account_remove(ref, {"confirm": ref})
            on_forge = said.get("on_forge", "none")
            # What account_remove says about a token it could not show was its own, and
            # other live tokens of the name: for the person's list.
            detail = {k: said[k] for k in _DETAIL if k in said}
        except SetupError as exc:
            kept.append({**item, "why": exc.code, **{k: v for k, v in (exc.extra or {}).items() if k in _DETAIL}})
            continue
        removed.append({**item, "on_forge": on_forge, **detail})
    # An account revoked here is listed too when GitLab holds other live tokens of its name (``strays``).
    not_revoked = [a for a in removed if a["on_forge"] != "revoked" or (a.get("strays") or {}).get("found")] + kept
    kept_on_code_host: list[dict[str, Any]] = []
    if gateway_only:
        # #595: a removal from this gateway only leaves the repository with its other gateways,
        # and the code host keeps every account for them: none is the person's to delete for it,
        # their own token neither (review of !627: its "delete it yourself" reason would say so).
        # An account that could not be forgotten keeps the code of why.
        kept_on_code_host = [{**a, "why": "gateway_only"} for a in removed] + [
            {**a, "why": "gateway_only"} if a["kind"] == "own_token" else a for a in kept]
        not_revoked = []
    setup._audit("binding_remove", "success", resources=bid)
    return {"id": bid, "removed": True, "gateway_only": gateway_only,
            "released": released, "not_released": not_released, "retired": retired,
            "steps": steps, "disconnected": disconnected,
            "accounts": removed, "not_revoked": not_revoked, "kept_on_code_host": kept_on_code_host}


async def handle(request: Any) -> Any:
    """``POST /bindings/{id}/remove``: the setup routes' gate and body, plus the
    check that nothing is finishing, which reads the slots on the event loop."""
    from aiohttp import web

    op = "binding_remove"
    denied = await setup._gate(request, op)
    if denied is not None:
        return denied
    try:
        body = await setup._body(request)
        if ee_gateway.stopped():
            n = ee_gateway.finishing(request.app.get("state"))
            if n:
                raise SetupError(409, "gateway_finishing",
                                 f"{n} crew turn(s) or step(s) are still finishing after Stop: wait for them, "
                                 "or use carrier pause <name> --force, then remove", {"finishing": n})
        result = await asyncio.to_thread(remove_binding, request.match_info.get("id", ""), body)
    except SetupError as exc:
        setup._audit(op, "denied" if exc.status < 500 else "error", error=exc.code)
        return setup._err(exc.status, exc.code, exc.message, exc.extra)
    except ee_creds.CredentialError as exc:
        setup._audit(op, "denied", error=setup._code(exc))
        return setup._err(400, setup._code(exc), exc.message)
    return web.json_response(result)


def register(app: Any) -> None:
    from . import routes

    app.router.add_post(f"{setup.BASE}/bindings/{{id}}/remove", routes._require_enabled(handle))

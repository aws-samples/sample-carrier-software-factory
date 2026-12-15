"""The "Merging and triage" block of a repository (#496, #517): who merges and who
triages it on this gateway, the app's own account there (``automation``), with which
account each, and whether the merger and the triager are on.

Routes (owner only and JSON only, through ``ee_setup_routes._handler``; none is an
agent route, and ``_gate`` refuses an agent's or a crew's session):

* ``GET /bindings/{id}/roles``: one row for the merger, one for the triager and one
  for the app's account (``automation``, #517: no switch, and never the fallback of
  another row).
  A row names the account (``name``, ``login``, ``expires_at`` as the Accounts
  page knows them), how its secret is held here (``token``, ``github-app`` or
  ``none``: a merger or a triager never falls back to automation, #568), the other repositories that use the same
  account for the role (``shared_with``), and the repository's own switch for the
  role on this gateway (``on``, with ``why_off`` when it cannot be turned on). It
  never carries a token or a key, and asks no code host.
* ``PUT /bindings/{id}/roles/{role}/token {value}``: save a token for the role.
  It is checked on the code host first (``POST /credentials/{ref}/verify``); only
  a token that signs in is stored. A row that holds a token gets it replaced in
  place (every repository that shares it gets the new one); a row with none here
  gets an account of its own, named on this repository. A merger token goes into Kiro Crew's vault, as the Setup
  page does, so no crew can read it.
* ``POST /bindings/{id}/roles/{role}/token/read``: the token's value, for the
  owner's eye and "Copy" only. Each read writes one audit line
  (``binding_role_token_read``) with the role and the repository, never the value.
  A GitHub App has no token to show (a person makes a new key on github.com).
* ``POST /bindings/{id}/roles/{role}/create`` (#517): a new account for the role on
  this gateway, made on GitLab with the person's token as the Setup page makes it
  (``ee_account_create``), on any gateway. A merger or a triager made this way starts
  with this repository's switch off.
* ``POST /bindings/{id}/roles/{role}/rotate`` (#517): a new token for the same account
  (GitLab's self-rotation: the old token stops working at once), stored in place of
  the old one. The answer never carries a token.
* ``PUT /bindings/{id}/triager {enabled}``: triage on or off for this repository
  on this gateway (``triager_off`` on the binding, ``ee_gateway.triager_switched_off``).
  The merger's switch is ``PUT /bindings/{id}/merger`` (``ee_repo_state``).

These rows are the one place that says whether this gateway merges and triages the
repository (#568, ``ee_gateway.role_here``): there is no gateway-wide switch.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from . import ee_account_record, ee_accounts, ee_creds, ee_gateway, ee_permissions, ee_repo_state, identity
from . import ee_setup_routes as setup
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

ROLES = (identity.MERGER, identity.TRIAGER, identity.AUTOMATION)
TOKEN, APP, NONE = "token", "github-app", "none"
NOT_HELD_TEXT = "this gateway holds no account of its own for it; create one or paste one here"
#: #568: turning triage on needs a triager account of its own on this gateway.
NO_TRIAGER = "triager_no_account"
AUTOMATION_MISSING_TEXT = ("this gateway has no app account for this repository: Factory Costs and the app's "
                           "background reads do not work; create one or paste one")


def _role(role: str) -> str:
    if role not in ROLES:
        raise SetupError(404, "role_not_found", "role must be merger, triager or automation")
    return role


def _forge(roles: dict[str, Any], binding: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    fid = str(binding.get("forge") or "")
    return fid, roles["forges"].get(fid) or {}


def _account_ref(roles: dict[str, Any], binding: dict[str, Any], role: str) -> tuple[str | None, bool]:
    """``(reference, False)``: the role's own account on the binding or its forge, as the
    role store resolves it (``identity.resolve``) without asking anything; ``None`` when
    it has none. No row falls back to automation's account (#568); the second item stays
    for the callers and is always false."""
    own = ee_repo_state._ref(roles, binding, role)
    return (own, False) if isinstance(own, str) and own else (None, False)


def _holding(spec: dict[str, Any] | None) -> str:
    if not isinstance(spec, dict) or spec.get("kind") == ee_creds.NOT_CARRIED:
        return NONE  # a not-carried placeholder holds no account here
    return APP if spec.get("kind") == APP else TOKEN


def _merger_why(roles: dict[str, Any], steps: Any, bid: str, binding: dict[str, Any]) -> str | None:
    """Why merging cannot be turned on now, from the stored state (the switch
    route asks the code host too)."""
    if steps is None:
        return "steps.json cannot be read; no step runs"
    merger_step = (steps.get(bid) or {}).get(identity.MERGER)
    if not binding.get("humans") and not ee_repo_state._by_file(merger_step, bid) \
            and ("humans" in binding or not merger_step):
        return "name who approves merges first"
    problem = ee_repo_state._merger_problem(roles, bid)
    return problem[1] if problem else None


def _row(roles: dict[str, Any], steps: Any, bid: str, role: str, accounts: dict[str, dict[str, Any]]) -> dict[str, Any]:
    binding = roles["bindings"][bid]
    ref, fallback = _account_ref(roles, binding, role)
    spec = roles["credentials"].get(ref) if ref else None
    holding = _holding(spec)
    acct = accounts.get(ref or "") or {}
    row: dict[str, Any] = {"role": role, "ref": ref if holding != NONE else None, "holding": holding,
                           "automation": fallback, "held": holding in (TOKEN, APP)}
    if holding in (TOKEN, APP):
        row["account"] = {k: acct.get(k) for k in ("name", "login", "expires_at", "days_left", "state")}
    if holding == APP and isinstance(spec, dict):
        row["app"] = {"id": spec.get("app_id"), "name": acct.get("name")}
    # The other repositories that use this account: a group token, or one forge-wide account.
    row["shared_with"] = sorted({str(u.get("project")) for u in acct.get("used_by") or []
                                 if u.get("binding") and u.get("binding") != bid and u.get("project")})
    # Whether a token saved here replaces this account for all of them (else this repository gets its own).
    row["replaces_shared"] = bool(
        row["shared_with"] and holding == TOKEN and not fallback and isinstance(spec, dict)
        and spec.get("kind") in ("file", "crew-vault") and _own_users(roles, ref, role))
    # Automation's account is not the role's: its token is shown on the Accounts page, not here.
    row["readable"] = holding == TOKEN and row["held"] and not fallback
    gitlab = (_forge(roles, binding)[1].get("kind") == "gitlab")
    # #517: "Create" where this gateway has no account of its own for the role, "Rotate"
    # where it holds one of its own as a token. GitLab only (a GitHub App gets a new key on github.com).
    row["can_create"] = gitlab and holding == NONE
    from . import ee_account_create

    # Only a secret the app keeps in its own place for this role alone: rotation revokes every other copy.
    row["can_rotate"] = (gitlab and holding == TOKEN and row["held"] and not fallback and bool(ref)
                         and ee_account_create.rotatable(roles, str(ref), role) is None)
    if role == identity.AUTOMATION:
        # No switch: the app's account works wherever it is held.
        row["switch"] = None
        row["on"] = holding in (TOKEN, APP)
        row["why_off"] = None if row["on"] else (
            AUTOMATION_MISSING_TEXT if gitlab else AUTOMATION_MISSING_TEXT.replace("create one or paste one", "paste one"))
        return row
    if role == identity.MERGER:
        # The switch is the repository's merger_off; merging also needs approvers and a merger of its own.
        switch = not ee_gateway.binding_switched_off(binding)
        mine = switch and ee_repo_state.merging_on(roles, steps, bid)
        why = None if mine else _merger_why(roles, steps, bid, binding)
    else:
        switch = mine = not ee_gateway.binding_switched_off(binding, "triager_off")
        why = None
    # The row's switch is this repository's, and the only one (#568).
    row["switch"] = switch
    row["on"] = row["held"] and mine
    # Review of !611: "create one" only where the row offers Create (GitLab).
    row["why_off"] = (NOT_HELD_TEXT if gitlab else NOT_HELD_TEXT.replace("create one or paste one", "paste one")) \
        if not row["held"] else why
    return row


def has_app_account(roles: dict[str, Any], binding: dict[str, Any]) -> bool:
    """Whether this gateway holds an app account (``automation``) for *binding*: one set on
    it or on its code host, stored here (not a ``not-carried`` placeholder)."""
    ref = ee_repo_state._ref(roles, binding, identity.AUTOMATION)
    spec = (roles.get("credentials") or {}).get(ref) if isinstance(ref, str) and ref else None
    return isinstance(spec, dict) and spec.get("kind") != ee_creds.NOT_CARRIED


def app_account_missing(project: str, kind: Any = "gitlab") -> str:
    """The one sentence for a repository without an app account here (#517): the setup
    check, the Overview's notice, ``ee-config apply`` and Factory Costs say it alike.
    "Create" only where the row has it (GitLab); elsewhere the account is added by hand."""
    todo = "Create one or paste one" if kind == "gitlab" else "Add one in its row"
    return (f"This gateway has no app account for {project}: Factory Costs and the app's background reads "
            f"do not work. {todo}")


def forge_kind(roles: dict[str, Any], binding: dict[str, Any]) -> Any:
    """The kind of the code host of *binding* (``gitlab``, ``github``), or ``None``."""
    return ((roles.get("forges") or {}).get(binding.get("forge")) or {}).get("kind")


def app_account_link(roles: dict[str, Any], binding: dict[str, Any]) -> str:
    """The address of the repository's app-account row (``ee/setupLink.ts``): the settings
    page of the repository, scrolled to the "App account (automation)" row. The code host
    is named when another connected repository has the same path."""
    from urllib.parse import quote

    project = str(binding.get("project") or "")
    host = str((roles.get("forges") or {}).get(binding.get("forge"), {}).get("host") or "")
    same = [b for b in (roles.get("bindings") or {}).values() if str(b.get("project") or "") == project]
    link = f"/apps/issue-radar-ee?setup=app-account&repo={quote(project, safe='/')}"
    return link + (f"&host={quote(host, safe='')}" if len(same) > 1 and host else "")


def get_roles(bid: str) -> dict[str, Any]:
    """``GET /bindings/{id}/roles``: the merger's and the triager's rows."""
    setup._check_id(bid, "binding id")
    roles = setup._load()
    binding = ee_repo_state._binding(roles, bid)
    accounts = {r["ref"]: r for r in ee_accounts.list_accounts()["accounts"]}
    steps = ee_repo_state._steps()
    return {"id": bid, "project": binding.get("project"),
            "rows": [_row(roles, steps, bid, role, accounts) for role in ROLES]}


def _own_ref(bid: str, role: str) -> str:
    """The reference a repository's own account for *role* gets: ``<role>-<binding>``."""
    return f"{role}-{bid}"[:63].rstrip("-")


def _pending_ref(bid: str, role: str) -> str:
    return f"new-{role}-{bid}"[:63].rstrip("-")


def _vault_name(ref: str) -> str:
    """The vault entry a merger token goes under (the Setup page's rule: ``gl-merger`` -> ``IR_EE_GL_MERGER``)."""
    return "IR_EE_" + re.sub(r"[^A-Za-z0-9]", "_", ref).upper()


def _vault_drop(name: str) -> None:
    """Remove a vault entry this module wrote for a check (best effort: it holds a token).
    Never one a credential of the role store names: that is another account's secret."""
    roles = setup._load()
    if any(isinstance(s, dict) and s.get("kind") == "crew-vault" and s.get("name") == name
           for s in roles["credentials"].values()):
        return
    try:
        from kiro_crew.config.paths import config_dir
        from kiro_crew.secrets import SecretVault

        SecretVault(config_dir()).delete_sync(name)
    except Exception:  # noqa: BLE001 - the reference is gone; the entry is the owner's to remove then
        logger.warning("issue-radar-ee: could not remove the vault entry %s", name)


def _own_users(roles: dict[str, Any], ref: str, role: str) -> bool:
    """Whether everything that names *ref* names it as *role* (a forge's or a binding's
    role entry): only then is its secret this role's to replace in place."""
    users = setup._users(roles, ref)
    return bool(users) and all(u.endswith(f": {role}") and u.startswith(("forge ", "binding ")) for u in users)


def _refuse_person(roles: dict[str, Any], binding: dict[str, Any], role: str, login: Any) -> None:
    """A merger token must not be a person who approves: the merger would count its own work."""
    if role != identity.MERGER or not isinstance(login, str):
        return
    humans = {str(h).casefold() for h in binding.get("humans") or [] if isinstance(h, str)}
    if login.casefold() in humans:
        raise SetupError(409, "merger_is_approver",
                         f"{login} approves merges here; the merger needs an account of its own")


def _refuse_shared_login(roles: dict[str, Any], bid: str, binding: dict[str, Any], login: Any) -> None:
    """A merger token must sign in as an account of its own: not automation's, the person's,
    the triager's or a crew's (``ee_repo_state._merger_login_problem`` asks the same when
    merging is turned on; a replacement while merging is on must not skip it). A login of
    another account that cannot be read is skipped, as that check does with a recorded one."""
    if not isinstance(login, str) or not login:
        return
    from . import ee_merger

    _fid, forge = _forge(roles, binding)
    host, kind = str(forge.get("host") or ""), str(forge.get("kind") or "")
    mine = ee_repo_state._ref(roles, binding, identity.MERGER)
    known = ee_merger._ref_logins(host)
    pairs = [(identity.AUTOMATION, bid), (identity.OPERATOR, bid), (identity.TRIAGER, bid), *identity.own_accounts(host)]
    for other, scope in pairs:
        if other == identity.MERGER:
            continue
        try:
            ref = identity.credential_for(host, other, scope)
        except ee_creds.CredentialError:
            continue
        if not ref or ref == mine:
            continue
        try:
            theirs = ee_merger._login(host, other, scope, kind)
        except Exception:  # noqa: BLE001 - a token that does not answer: the login recorded for it
            theirs = known.get(ref, "")
        if theirs and theirs.casefold() == login.casefold():
            raise SetupError(409, "merger_login_shared",
                             f"this token signs in as the account {other} uses; the merger needs an account of its own")


def save_token(bid: str, role: str, body: dict[str, Any]) -> dict[str, Any]:
    """``PUT /bindings/{id}/roles/{role}/token {value}``: check the token on the
    code host, then store it for the role (see the module text)."""
    setup._check_id(bid, "binding id")
    _role(role)
    setup._only(body, ("value",))
    value = body.get("value")
    if not isinstance(value, str) or not value.strip():
        raise SetupError(400, "bad_request", "value must be a non-empty string")
    roles = setup._load()
    binding = ee_repo_state._binding(roles, bid)
    fid, _forge_doc = _forge(roles, binding)
    cur = ee_repo_state._ref(roles, binding, role)
    cur = cur if isinstance(cur, str) else None
    spec = roles["credentials"].get(cur) if cur else None
    if _holding(spec) == APP:
        raise SetupError(409, "app_has_no_token", f"the {role} is a GitHub App: replace its key instead")
    merger = role == identity.MERGER
    # Checked first under a reference of its own: a token that does not sign in is never stored.
    # The merger's goes into the vault for that too: no crew may read it, not even for a moment.
    pending = _pending_ref(bid, role)
    if pending in roles["credentials"]:
        setup.delete_credential(pending)  # left by a save that stopped half-way: nothing names it
    pending_vault = _vault_name(pending) if merger else None
    if pending_vault:
        _vault_drop(pending_vault)  # this module's own name: left only by a save that stopped half-way
    setup.store_secret(pending, {"value": value, "forge": fid, **({"vault": pending_vault} if pending_vault else {})},
                       new_only=True)
    try:
        checked = setup.verify_credential(pending, {"forge": fid})
        # The table's scopes and levels are GitLab's: a GitHub token is checked where it is used.
        rights = (_rights_problem(role, (ee_account_record.get(pending).get("check") or {}))
                  if _forge_doc.get("kind") == "gitlab" else None)
    finally:
        setup.delete_credential(pending)
        if pending_vault:
            _vault_drop(pending_vault)
    if rights:
        raise SetupError(409, "token_rights", rights)
    _refuse_person(roles, binding, role, checked.get("login"))
    if merger:
        _refuse_shared_login(roles, bid, binding, checked.get("login"))
    in_place = (_holding(spec) == TOKEN and isinstance(spec, dict) and spec.get("kind") in ("file", "crew-vault")
                and _own_users(roles, cur, role))
    target = cur if in_place else _own_ref(bid, role)
    # The vault entry stays where it is, when it is one of the app's own names (store_secret writes
    # only those); any other name gets the app's own name for the reference.
    kept = spec.get("name") if in_place and spec.get("kind") == "crew-vault" else None
    kept = kept if isinstance(kept, str) and kept.startswith("IR_EE_") else None
    vault = kept or (_vault_name(target) if merger or (in_place and spec.get("kind") == "crew-vault") else None)
    new = target not in roles["credentials"]
    setup.store_secret(target, {"value": value, "forge": fid, **({"vault": vault} if vault else {})})
    if target != cur:
        def change(r: dict[str, Any]) -> None:
            entry = ee_repo_state._binding(r, bid)
            entry.setdefault("roles", {})[role] = target

        try:
            setup._mutate(change)
        except BaseException:
            if new:  # a secret nothing names would stay behind
                setup.delete_credential(target)
            raise
    try:
        setup.verify_credential(target, {"forge": fid})  # kept as the account's last check, for its row
    except (SetupError, ee_creds.CredentialError) as exc:  # stored and checked above; the row says the rest
        logger.warning("issue-radar-ee: the check after saving %s failed (%s)", target, getattr(exc, "code", exc))
    logger.warning("issue-radar-ee: a %s token for %s was saved from the setup page (%s)", role, bid, target)
    return {"id": bid, "role": role, "ref": target, "login": checked.get("login"), **get_roles(bid)}


def _rights_problem(role: str, check: dict[str, Any]) -> str | None:
    """Why a checked GitLab token lacks the rights the role needs (``ee-permissions.json``),
    from what credential verify read: its scopes and, for a group or project access token,
    its role where it belongs. ``None`` when it has them or that could not be read (a
    person's token has a role per project, which is checked where it is used)."""
    try:
        need = ee_permissions.TABLE[role]["gitlab"]
    except KeyError:
        return None
    scopes = check.get("scopes")
    if isinstance(scopes, list) and scopes and not set(need["scopes"]) <= set(scopes):
        return (f"this token has the scopes {', '.join(scopes)}; the {role} needs {', '.join(need['scopes'])}: "
                "make a token with those scopes")
    access = check.get("access")
    levels = {v: k for k, v in setup.GITLAB_ACCESS.items()}
    # The edition is not known here: the lowest level the table allows for the role counts
    # (a merger is a Developer on Premium and Ultimate, a Maintainer on Free).
    least = min(int(need.get("level") or 0), int(need.get("premium_level") or need.get("level") or 0))
    if isinstance(access, str) and access in levels and levels[access] < least:
        return (f"this token's account is a {access} here; the {role} needs at least "
                f"{setup.GITLAB_ACCESS.get(least, least)}: make a token with that role")
    return None


def create(bid: str, role: str) -> dict[str, Any]:
    """``POST /bindings/{id}/roles/{role}/create``: a new account for *role* on this
    gateway, made on GitLab with the person's stored token (``ee_account_create``). A
    merger or a triager made this way starts with this repository's switch off."""
    from . import ee_account_create

    setup._check_id(bid, "binding id")
    _role(role)
    made = ee_account_create.create_here(bid, role)
    return {"id": bid, "role": role, "account": made, **get_roles(bid)}


def rotate(bid: str, role: str) -> dict[str, Any]:
    """``POST /bindings/{id}/roles/{role}/rotate``: a new token for the role's own
    account, by GitLab's self-rotation, stored in place of the old one. The old token
    stops working on the code host, here and on any other gateway that holds a copy."""
    from . import ee_account_create

    setup._check_id(bid, "binding id")
    _role(role)
    roles = setup._load()
    binding = ee_repo_state._binding(roles, bid)
    ref, auto = _account_ref(roles, binding, role)
    spec = roles["credentials"].get(ref) if ref else None
    holding = _holding(spec)
    if holding == NONE or ref is None or auto:
        raise SetupError(404, "credential_not_found", f"the {role} has no account of its own here")
    if holding == APP:
        raise SetupError(409, "app_has_no_token", f"the {role} is a GitHub App: a person makes a new key on github.com")
    fid, forge = _forge(roles, binding)
    if forge.get("kind") != "gitlab":
        raise SetupError(409, "forge_unsupported", "tokens are rotated on GitLab only")
    expires = ee_account_create.rotate_in_place(ref, fid, role)
    logger.warning("issue-radar-ee: the %s token of %s was rotated (%s)", role, bid, ref)
    return {"id": bid, "role": role, "ref": ref, "expires_at": expires, **get_roles(bid)}


def read_token(bid: str, role: str) -> dict[str, Any]:
    """``POST /bindings/{id}/roles/{role}/token/read``: the token, for the owner's eye and
    "Copy". Every call writes exactly one audit line, success or refusal, never the value
    (the handler writes none for it, ``ee_setup_routes.SELF_AUDITED``)."""
    where = f"role={str(role)[:20]} binding={str(bid)[:63]}"
    try:
        out = _read_token(bid, role)
    except SetupError as exc:
        setup._audit("binding_role_token_read", "denied", error=exc.code, resources=where)
        raise
    except ee_creds.CredentialError as exc:
        setup._audit("binding_role_token_read", "denied", error=setup._code(exc), resources=where)
        raise
    setup._audit("binding_role_token_read", "success", resources=f"{where} project={out.pop('project')} ref={out['ref']}")
    return out


def _read_token(bid: str, role: str) -> dict[str, Any]:
    setup._check_id(bid, "binding id")
    _role(role)
    roles = setup._load()
    binding = ee_repo_state._binding(roles, bid)
    ref, auto = _account_ref(roles, binding, role)
    spec = roles["credentials"].get(ref) if ref else None
    holding = _holding(spec)
    if holding == NONE or ref is None or auto:
        raise SetupError(404, "credential_not_found", f"the {role} has no account of its own here")
    if holding == APP:
        raise SetupError(409, "app_has_no_token", f"the {role} is a GitHub App: a person makes a new key on github.com")
    tok = ee_creds.token(ref)
    return {"id": bid, "role": role, "ref": ref, "value": tok.value, "project": binding.get("project")}


def set_triager(bid: str, body: dict[str, Any]) -> dict[str, Any]:
    """``PUT /bindings/{id}/triager {enabled}``: triage on or off for this repository
    on this gateway. On is refused (409 ``triager_no_account``) while the triager row
    has no account of its own here (#568: it never acts as automation)."""
    setup._check_id(bid, "binding id")
    setup._only(body, ("enabled",))
    enabled = body.get("enabled")
    if not isinstance(enabled, bool):
        raise SetupError(400, "bad_request", "enabled must be true or false")
    if enabled:
        roles = setup._load()
        ee_repo_state._binding(roles, bid)  # 404 first for an unknown binding
        if not ee_gateway.has_own_account(roles, bid, identity.TRIAGER):
            raise SetupError(409, NO_TRIAGER, "the triager has no account of its own for this repository on this "
                                              "gateway; create one or paste one in the Triager row first")

    def change(roles: dict[str, Any]) -> None:
        ee_repo_state._binding(roles, bid)["triager_off"] = not enabled

    setup._mutate(change)
    logger.warning("issue-radar-ee: triage on %s was turned %s", bid, "on" if enabled else "off")
    return {"id": bid, "enabled": enabled}


def triages_here(bid: str, body: dict[str, Any]) -> dict[str, Any]:
    """``PUT /bindings/{id}/triager``, the page's "Triages here" (#708): :func:`set_triager`, and
    when it turned triage on, the head of the default branch read again (as the triager) and,
    where the factory and its triage prompt are there and no crew of the repository has the
    triager's role, the ``Triage`` crew made (``ee_use_factory.place_triage_crew``). The answer
    says it: ``triage_crew: {made, note}`` (``default_branch_unread`` when the read failed and no
    earlier reading says the factory is there). Off keeps the crew; it stops working here.
    ``ee-config`` and the door call :func:`set_triager` itself."""
    out = set_triager(bid, body)
    if not out.get("enabled"):
        return out
    from . import ee_steps, ee_use_factory

    unread = False
    try:
        ee_steps.read_default_branch_facts(bid, identity.TRIAGER)
    except (ee_steps.StepError, ee_creds.CredentialError) as exc:
        logger.warning("issue-radar-ee: could not read the default branch of %s: %s", bid, exc.code)
        unread = True
    try:
        made = ee_use_factory.place_triage_crew(bid)
        if unread and made.get("note") == "factory_not_installed":
            # Not known to be absent: the read failed, and nothing was kept before it.
            made = {"made": None, "note": "default_branch_unread"}
    except Exception as exc:  # noqa: BLE001 - triage is on; the setup check names a missing crew
        logger.warning("issue-radar-ee: could not make the Triage crew of %s", bid, exc_info=True)
        made = {"made": None, "note": getattr(exc, "code", "internal")}
    return {**out, "triage_crew": made}


ROUTES = (
    ("GET", "/bindings/{id}/roles", "binding_roles", get_roles, ("id",), False),
    ("PUT", "/bindings/{id}/roles/{role}/token", "binding_role_token", save_token, ("id", "role"), True),
    ("POST", "/bindings/{id}/roles/{role}/token/read", "binding_role_token_read", read_token, ("id", "role"), False),
    ("POST", "/bindings/{id}/roles/{role}/create", "binding_role_create", create, ("id", "role"), False),
    ("POST", "/bindings/{id}/roles/{role}/rotate", "binding_role_rotate", rotate, ("id", "role"), False),
    ("PUT", "/bindings/{id}/triager", "binding_triager", triages_here, ("id",), True),
)

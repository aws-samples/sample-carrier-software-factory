"""What each connected repository still needs, and the two settings a person
makes per repository: who approves merges and whether merging is on.

Routes (owner only and JSON only, through ``ee_setup_routes._handler``):

* ``PUT /bindings/{id}/approvers`` ``{humans: [login]}``: the people whose
  approval the merger counts (``humans`` on the binding in ``roles.json``). A
  repository's rule file can narrow that list, never widen it.
* ``PUT /bindings/{id}/merger`` ``{enabled: bool}``: merging on or off for this
  repository.
* ``GET /bindings/{id}/verify``: the last stored answer of
  ``POST /bindings/{id}/verify`` and whether the accounts changed since.
* ``GET /repos/state``: per connected repository ``working`` / ``unfinished`` /
  ``problem``, how many lines are left and the lines. It reads local files only
  and never calls a forge: the left rail polls it.

Merging is off for a binding while its ``merger_off`` is true in ``roles.json``:
neither its merger step nor the old sweep runs (``ee_gateway.step_runs``). A
binding without the key behaves as before these routes (``merger.md``).

Nothing here weakens the merge rule. The merger itself still counts only a named
person's approval, never an app account's, and runs only under a merger account
of its own; the refusals below say so earlier, when the setting is made.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any

from . import ee_account_record, ee_creds, ee_gateway, ee_layout, ee_merger, ee_permissions, ee_steps, ee_via, identity, store
from . import ee_setup_routes as setup
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

#: The rule file a merger step added by ``PUT /bindings/{id}/merger`` reads (``merger.md``).
DEFAULT_RULES_FILE = ".issue-radar-ee/merge.yml"
STEP_ROLES = (identity.AUTOMATION, identity.TRIAGER, identity.MERGER)
#: Access-check warnings that keep the line open: the person can and should fix them.
OPEN_WARNINGS = ("branch_unprotected",)


# ------------------------------------------------------------- shared reads


def _binding(roles: dict[str, Any], bid: str) -> dict[str, Any]:
    binding = roles["bindings"].get(bid)
    if binding is None:
        raise SetupError(404, "binding_not_found", f"no binding {bid}")
    return binding


def _steps() -> dict[str, dict[str, dict[str, Any]]] | None:
    """``steps.json``, or ``None`` when it cannot be used (then no step and no sweep runs)."""
    try:
        return ee_steps.load_steps()
    except ee_steps.StepError:
        return None


def _ref(roles: dict[str, Any], binding: dict[str, Any], role: str) -> str | None:
    """The reference *role* itself is given on *binding* or its forge (no fallback)."""
    forge = roles["forges"].get(binding.get("forge")) or {}
    return (binding.get("roles") or {}).get(role) or (forge.get("roles") or {}).get(role) or None


def _off(binding: dict[str, Any]) -> bool:
    return ee_gateway.binding_switched_off(binding)


def _merger_problem(roles: dict[str, Any], bid: str) -> tuple[str, str] | None:
    """What the role store itself says against the merger of *bid*, as ``(code,
    message)``, or ``None``. The merger must have an account of its own: not
    automation's (a row may name the same reference) and not the person's."""
    binding = roles["bindings"][bid]
    ref = _ref(roles, binding, identity.MERGER)
    if not ref or (roles["credentials"].get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED:
        return "merger_no_credential", "the merger has no account of its own on this gateway, so nothing is merged"
    if ref == _ref(roles, binding, identity.AUTOMATION):
        return "merger_is_automation", "the merger uses automation's account, so nothing is merged"
    if ref == _ref(roles, binding, identity.OPERATOR):
        return "merger_is_owner", "the merger uses your own account"
    return None


def _merger_login_problem(roles: dict[str, Any], bid: str) -> tuple[str, str] | None:
    """The same question asked of the forge, when merging is turned on: the merger
    must sign in, and not as automation or as the person (two tokens of one
    account look like two accounts in the role store). A login that cannot be
    read refuses: the accounts could not be told apart."""
    binding = roles["bindings"][bid]
    forge = roles["forges"].get(binding.get("forge")) or {}
    host, kind = str(forge.get("host") or ""), str(forge.get("kind") or "")

    def login(role: str) -> str:
        try:
            return ee_merger._login(host, role, bid, kind).casefold()
        except Exception:  # noqa: BLE001 - unreadable: handled by the caller
            return ""

    merger = login(identity.MERGER)
    if not merger:
        return "merger_no_credential", f"the merger's account cannot sign in on {host}"
    others = {identity.AUTOMATION: login(identity.AUTOMATION)}
    operator = _ref(roles, binding, identity.OPERATOR)
    if (roles["credentials"].get(operator or "") or {}).get("kind") != ee_creds.NOT_CARRIED:
        # A moved config leaves the person's token behind: nothing to compare with here.
        others[identity.OPERATOR] = login(identity.OPERATOR)
    if not all(others.values()):
        return "merger_unverified", (f"could not read automation's or your own login on {host}, so the merger's "
                                     "account cannot be told apart from them; try again")
    if merger == others[identity.AUTOMATION]:
        return "merger_is_automation", "the merger signs in as automation's account; give it an account of its own"
    if merger == others.get(identity.OPERATOR):
        return "merger_is_owner", "the merger signs in as your own account; give it an account of its own"
    # Nor as the triager or a crew: an account a crew holds a token of must not be able to merge.
    known = ee_merger._ref_logins(host)
    mine = _ref(roles, binding, identity.MERGER)
    for role, scope in identity.own_accounts(host):
        try:
            ref = identity.credential_for(host, role, scope)
        except ee_creds.CredentialError:
            continue
        if not ref or ref == mine or role in (identity.AUTOMATION, identity.MERGER):
            continue
        try:
            other = ee_merger._login(host, role, scope, kind).casefold()
        except Exception:  # noqa: BLE001 - a token that no longer answers: the login recorded for it
            other = known.get(ref, "")
        if other and other == merger:
            return "merger_login_shared", (f"the merger signs in as the account {role} uses; "
                                           "give it an account of its own")
    return None


def merging_on(roles: dict[str, Any], steps: dict[str, Any] | None, bid: str) -> bool:
    """Whether anything merges on binding *bid* as far as its settings go: it is
    not switched off, and it has a merger step or the old sweep takes it (a GitLab
    binding with a merger account of its own and named people, ``ee_merger.sweep_once``)."""
    binding = roles["bindings"][bid]
    if _off(binding) or steps is None:
        return False
    if (steps.get(bid) or {}).get("merger"):
        return True
    forge = roles["forges"].get(binding.get("forge")) or {}
    ref = _ref(roles, binding, identity.MERGER)
    return bool(forge.get("kind") == "gitlab" and binding.get("humans") and ref
                and ref != _ref(roles, binding, identity.AUTOMATION))


# ---------------------------------------------------------- approvers (B5)


def _app_logins(host: str, forge_kind: str) -> tuple[set[str], list[str]]:
    """``(logins, unreadable roles)``: the logins (case-folded) of the app's own
    accounts on *host*, as recorded in ``own-logins.json`` and as they answer now.
    An account that does not answer counts with the login recorded for its
    reference; with none recorded its role is returned as unreadable."""
    past = ee_merger.past_logins()
    if past is None:
        return set(), ["own-logins.json"]
    known = ee_merger._ref_logins(host)
    out, unreadable = set(past.get(host, [])) | set(known.values()), []
    for role, scope in identity.own_accounts(host):
        try:
            login = ee_merger._login(host, role, scope, forge_kind)
        except Exception:  # noqa: BLE001 - unreadable: handled below
            login = ""
        if login:
            out.add(login.casefold())
            continue
        try:
            ref = identity.credential_for(host, role, scope)
        except ee_creds.CredentialError:
            ref = None
        if not (ref and known.get(ref)):
            unreadable.append(role)
    return out, unreadable


def _refuse_named(humans: list[str], own: set[str]) -> None:
    refused = [h for h in humans if h.casefold() in own]
    if refused:
        raise SetupError(400, "approver_is_app_account",
                         f"{', '.join(refused)}: an account this app acts through cannot approve; name people")


def _login_of_ref(roles: dict[str, Any], forge: dict[str, Any], ref: str) -> str | None:
    """The login credential *ref* signs in with on *forge*, asked with its own
    token as ``POST /credentials/{ref}/verify`` asks; ``None`` when it cannot be
    read. A GitHub App signs in as ``<slug>[bot]``, which is never a person's name."""
    try:
        if (roles["credentials"].get(ref) or {}).get("kind") in ("github-app", ee_creds.NOT_CARRIED):
            return None
        host = setup._forge_host_allowed(forge)
        setup._check_sendable(ref, roles, host)
        tok = ee_creds.token(ref, for_host=host)
        if forge.get("kind") == "gitlab":
            user, _ = setup._get_json(host, f"{ee_via.api_base(host)}/user", {"PRIVATE-TOKEN": tok.value})
            return str(user.get("username") or "") or None
        user, _ = setup._get_json(host, f"{ee_creds.GITHUB_API}/user", {"Authorization": f"Bearer {tok.value}"})
        return str(user.get("login") or "") or None
    except Exception:  # noqa: BLE001 - unreadable: left out, the merger run reads it again
        return None


def refuse_app_accounts(roles: dict[str, Any], bid: str, humans: list[str]) -> None:
    """``PUT /bindings/{id}`` with ``humans`` (the route and ``ee-config apply``):
    refuse a name that is one of the app's accounts, as the approvers route does.
    *roles* is the store as it would be saved, so the crews and role accounts the
    same body adds count too. Checked against every login in ``own-logins.json``
    and the login of every machine account of a binding on the host that answers
    now. Unlike the approvers route, an account that does not answer is left out
    here, so a config with a retired crew's revoked token still applies; the
    merger run reads the accounts again and merges nothing while one is unread."""
    forge = roles["forges"].get(roles["bindings"][bid].get("forge")) or {}
    host = str(forge.get("host") or "")
    own = set((ee_merger.past_logins() or {}).get(host, [])) | set(ee_merger._ref_logins(host).values())
    refs = {r for role, r in (forge.get("roles") or {}).items() if role != identity.OPERATOR}
    for binding in roles["bindings"].values():
        if (roles["forges"].get(binding.get("forge")) or {}).get("host") == host:
            refs |= {r for role, r in (binding.get("roles") or {}).items() if role != identity.OPERATOR}
            refs |= set((binding.get("crews") or {}).values())
    for ref in sorted(r for r in refs if isinstance(r, str)):
        login = _login_of_ref(roles, forge, ref)
        if login:
            own.add(login.casefold())
    _refuse_named(humans, own)


def _humans(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > setup.MAX_HUMANS:
        raise SetupError(400, "bad_request", f"humans must be a list of at most {setup.MAX_HUMANS} forge logins")
    out: dict[str, str] = {}
    for h in value:
        login = h.strip().lstrip("@") if isinstance(h, str) else ""
        if not setup.HUMAN_LOGIN_RE.match(login):
            raise SetupError(400, "bad_request", "humans must be forge logins of people (no bots)")
        out.setdefault(login.casefold(), login)  # one spelling per login
    return sorted(out.values(), key=str.casefold)


def _by_file(step: Any, bid: str | None = None) -> bool:
    """Whether a merger step is the repository's own factory merger (as ``factory_state`` reads
    it): it is handed no list of people, so ``factory.yml`` decides who approves, not the page."""
    from . import ee_needs_you  # imports this module

    return (isinstance(step, dict) and step.get("kind") != "builtin" and isinstance(step.get("run"), list)
            and ee_layout.is_merger_run(step["run"], ee_needs_you.is_source(bid)))


def set_approvers(bid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Name the people whose approval counts on binding *bid*. An app account
    (automation, triager, merger, a crew) is refused, and so is the whole list
    while one of those accounts cannot be read (409 ``app_accounts_unreadable``).
    The list is a ceiling: a built-in merger step's rule file can narrow it with
    ``merge.approvers`` and never add to it (``ee_merger.with_people``). An empty
    list is allowed and means "the binding names nobody": nothing is merged then,
    whatever the rule file names. Naming or swapping people never changes whether
    merging is switched on; removing the last one switches it off, and the answer
    says so (``merging_switched_off``)."""
    setup._check_id(bid, "binding id")
    setup._only(body, ("humans",))
    humans = _humans(body.get("humans"))
    _binding(setup._load(), bid)
    steps = _steps()
    if steps is None:
        # Whether the binding merges now cannot be told, so neither can whether to leave its switch alone.
        raise SetupError(409, "config_invalid", f"{ee_steps.steps_path().name} cannot be read; fix it first")

    def change(roles: dict[str, Any]) -> None:
        binding = _binding(roles, bid)
        if humans:
            # Inside the locked save: the accounts compared are the ones of the store being saved.
            forge = roles["forges"].get(binding.get("forge")) or {}
            own, unreadable = _app_logins(str(forge.get("host") or ""), str(forge.get("kind") or ""))
            _refuse_named(humans, own)
            if unreadable:
                raise SetupError(409, "app_accounts_unreadable",
                                 f"cannot read the login of {', '.join(unreadable)}, so the names cannot be checked "
                                 "against the app's own accounts; fix that account (or run the access check) and "
                                 "try again")
        if "merger_off" not in binding:
            # The first change through this route writes the switch down as it is
            # now, so that naming people never starts merging (on GitLab the old
            # sweep would take a binding with a merger account as soon as it has
            # humans). Swapping people is one PUT and leaves the switch alone.
            binding["merger_off"] = not merging_on(roles, steps, bid)
        if not humans and binding.get("humans") and not ee_gateway.binding_switched_off(binding):
            # Removing the last person named is a restriction and must act as one:
            # merging is switched off with it, and comes back only through
            # PUT /bindings/{id}/merger. A list that was empty already is left as it is.
            binding["merger_off"] = True
            switched_off.append(True)
        binding["humans"] = humans

    switched_off: list[bool] = []
    setup._mutate(change)
    logger.warning("issue-radar-ee: the people whose approval counts on %s are now: %s%s", bid,
                   ", ".join(humans) or "nobody", "; merging was switched off with it" if switched_off else "")
    # merging_switched_off: this call switched merging off because nobody is named any more.
    return {"id": bid, "humans": humans, "merging_switched_off": bool(switched_off)}


# ------------------------------------------------------- merger on/off (B5)


def set_merger(bid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Turn merging on or off for binding *bid*.

    On is refused (409) without named people (``merger_no_approvers``), without a
    merger account that signs in (``merger_no_credential``), when the merger is
    automation's account (``merger_is_automation``) or the person's
    (``merger_is_owner``), by reference or by login, and when those logins cannot
    be read (``merger_unverified``). On a GitLab binding the old sweep then merges
    with its fixed rule; elsewhere a built-in merger step is added, which reads the
    repository's rule file. A binding that already merges is left as it is."""
    setup._check_id(bid, "binding id")
    setup._only(body, ("enabled",))
    enabled = body.get("enabled")
    if not isinstance(enabled, bool):
        raise SetupError(400, "bad_request", "enabled must be true or false")
    steps = _steps()

    def check(roles: dict[str, Any]) -> dict[str, Any]:
        binding = _binding(roles, bid)
        if not enabled:
            return binding
        if steps is None:
            raise SetupError(409, "config_invalid", f"{ee_steps.steps_path().name} cannot be read; no step runs")
        if not binding.get("humans") and not _by_file((steps.get(bid) or {}).get("merger"), bid) \
                and ("humans" in binding or not (steps.get(bid) or {}).get("merger")):
            # Nobody named. Only a binding with no humans key at all and a merger
            # step may go on without: its rule file names the people (ee-config path).
            # The factory's merger asks factory.yml, not this list.
            raise SetupError(409, "merger_no_approvers", "name who approves merges first")
        problem = _merger_problem(roles, bid)
        if problem:
            raise SetupError(409, *problem)
        return binding

    added_step = False
    if enabled:
        roles = setup._load()
        _binding(roles, bid)
        if merging_on(roles, steps, bid):
            return {"id": bid, "enabled": True}  # already on: nothing to change
        forge = roles["forges"].get(check(roles).get("forge")) or {}
        if forge.get("kind") != "gitlab" and not (steps or {}).get(bid, {}).get("merger"):
            # Before the switch, so merging never starts without its step.
            try:
                ee_steps.put_step(bid, "merger", {"kind": "builtin", "rules_file": DEFAULT_RULES_FILE})
            except ee_steps.StepError as exc:
                raise SetupError(exc.status, exc.code, exc.message) from None
            added_step = True

    def change(roles: dict[str, Any]) -> None:
        binding = check(roles)  # under the lock, on what is saved
        if enabled:
            # The logins too: asked of the forge inside the locked save, so no other
            # change of the accounts can land between the check and the switch.
            problem = _merger_login_problem(roles, bid)
            if problem:
                raise SetupError(409, *problem)
        binding["merger_off"] = not enabled  # written both ways: later changes of the people leave it alone

    try:
        setup._mutate(change)
    except BaseException:
        if added_step:  # refused after all: leave no step behind that a later change could start
            ee_steps.delete_step(bid, "merger")
        raise
    now = merging_on(setup._load(), _steps(), bid)
    logger.warning("issue-radar-ee: merging on %s was turned %s (it is %s)", bid, "on" if enabled else "off",
                   "on" if now else "off")
    return {"id": bid, "enabled": now}


#: #708: the answer of "Merges here" turned on where the factory is in the repository and its
#: merger is not the step yet: nothing is switched; the page shows the plan of the factory's
#: merger (``POST /bindings/{id}/factory-merger``), and after the person's yes turns it on again.
NEEDS_YES = "factory_merger"


def merges_here(bid: str, body: dict[str, Any]) -> dict[str, Any]:
    """``PUT /bindings/{id}/merger``, the page's "Merges here" (#708). Turning it on first reads
    the head of the default branch (``ee_steps.read_default_branch_facts``, as the merger): where
    the factory is there and its merger is not this repository's merger step, nothing is switched
    and the answer says ``needs_yes: factory_merger``; the page shows that plan, the person says
    yes, and the step is in place before merging starts. Everywhere else, and for off, it is
    :func:`set_merger`. ``ee-config`` and the door call :func:`set_merger` itself."""
    setup._check_id(bid, "binding id")
    setup._only(body, ("enabled",))
    if body.get("enabled") is True:
        roles = setup._load()
        _binding(roles, bid)
        if merging_on(roles, _steps(), bid):
            # Already on stays on, as before; where the factory arrived since, the factory line offers the switch.
            return set_merger(bid, body)
    if body.get("enabled") is True and _factory_needs_yes(bid):
        logger.warning("issue-radar-ee: merging on %s waits for a yes to the factory's merger", bid)
        return {"id": bid, "enabled": False, "needs_yes": NEEDS_YES}
    return set_merger(bid, body)


def _factory_needs_yes(bid: str) -> bool:
    """Whether the factory is in *bid*'s repository and its merger is not the merger step."""
    from . import ee_needs_you

    roles = setup._load()
    _binding(roles, bid)  # 404 first for an unknown binding
    steps = _steps()
    spec = ((steps or {}).get(bid) or {}).get("merger")
    if isinstance(spec, dict) and ee_layout.is_merger_run(spec.get("run"), ee_needs_you.is_source(bid)):
        return False  # its merger is in place already
    if not ee_gateway.has_own_account(roles, bid, identity.MERGER):
        return False  # set_merger refuses, and says why
    try:
        ee_steps.read_default_branch_facts(bid, identity.MERGER)
    except (ee_steps.StepError, ee_creds.CredentialError) as exc:
        # The kept reading stands; the merger reads it again before every sweep (ee_merger.factory_waits).
        logger.warning("issue-radar-ee: could not read the default branch of %s: %s", bid, exc.code)
    return ee_merger.factory_in(ee_needs_you.factory_files(bid))


def migrate_empty_humans() -> int:
    """Once per gateway, at start: remove ``humans: []`` from every binding.

    Before the list became a ceiling, ``ee-config apply`` wrote ``humans: []`` for
    every binding whose config named nobody, and an empty list meant the same as no
    key: the rule file's own list counted. Now an empty list says "nobody counts",
    so those old entries would stop an install that names its people only in the
    rule file. They are turned into what they meant, a missing key. A marker file
    makes this run once; an empty list written after it is one somebody chose.
    Returns how many bindings were changed."""
    marker = ee_steps._data_dir() / "humans-key-migrated"
    if marker.exists():
        return 0
    changed: list[str] = []

    def change(roles: dict[str, Any]) -> None:
        for bid, binding in roles["bindings"].items():
            if binding.get("humans") == []:
                del binding["humans"]
                changed.append(bid)

    try:
        roles = ee_creds.load_roles()
        if roles.get("broken"):
            return 0  # tried again at the next start
        if any(b.get("humans") == [] for b in roles["bindings"].values()):
            setup._mutate(change)
        ee_creds._write_private(marker, "1\n")
    except Exception:  # noqa: BLE001 - never stops the gateway; tried again at the next start
        logger.warning("issue-radar-ee: could not migrate empty humans lists", exc_info=True)
        return 0
    if changed:
        logger.warning("issue-radar-ee: bindings %s had an empty humans list from an earlier ee-config apply; "
                       "removed, so their rule file's own approvers count as before", ", ".join(sorted(changed)))
    return len(changed)


# ------------------------------------------------- stored access check (B6)


def _verify_path(bid: str):
    return ee_steps._data_dir() / "verify" / f"{bid}.json"


def _basis(roles: dict[str, Any], bid: str) -> str:
    """A hash of what an access check of *bid* depends on: the forge, the project,
    the role and crew references and where each credential's secret is. A ``file``
    secret's modification time is included, so a replaced token makes the stored
    check stale. No secret value is read.

    shortcut: a secret replaced in a vault or a keychain under the same name is
    not seen; "Check access" again after replacing one there."""
    binding = roles["bindings"].get(bid) or {}
    forge = roles["forges"].get(binding.get("forge")) or {}
    refs = {*(forge.get("roles") or {}).values(), *(binding.get("roles") or {}).values(),
            *(binding.get("crews") or {}).values()}
    creds: dict[str, Any] = {}
    for ref in sorted(r for r in refs if isinstance(r, str)):
        spec = dict(roles["credentials"].get(ref) or {})
        if spec.get("kind") == "file":
            try:
                spec["mtime"] = os.stat(os.path.expanduser(str(spec.get("path") or ""))).st_mtime_ns
            except OSError:
                spec["mtime"] = None
        if spec.get("kind") == "github-app":
            # The App signs with another credential's key: a replaced key is a changed account too.
            key = dict(roles["credentials"].get(str(spec.get("private_key"))) or {})
            if key.get("kind") == "file":
                try:
                    key["mtime"] = os.stat(os.path.expanduser(str(key.get("path") or ""))).st_mtime_ns
                except OSError:
                    key["mtime"] = None
            spec["key"] = key
        creds[ref] = spec
    doc = [forge, binding.get("project"), binding.get("roles") or {}, binding.get("crews") or {}, creds]
    return hashlib.sha256(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest()


def save_verify(roles: dict[str, Any], result: dict[str, Any]) -> None:
    """Keep the answer of ``verify_binding`` (0600; logins, levels and problem
    texts, never a secret). *roles* is the store the check ran on."""
    bid = result["binding"]
    _verify_path(bid).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    doc = {"version": 1, "binding": bid,
           "at": datetime.fromtimestamp(setup._now(), tz=timezone.utc).isoformat(timespec="seconds"),
           **{k: result[k] for k in ("ok", "problems", "warnings", "roles")}, "basis": _basis(roles, bid)}
    ee_creds._write_private(_verify_path(bid), json.dumps(doc, indent=2, sort_keys=True) + "\n")


def _read_verify(bid: str) -> dict[str, Any] | None:
    try:
        doc = json.loads(_verify_path(bid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok = isinstance(doc, dict) and doc.get("version") == 1 and isinstance(doc.get("ok"), bool) and all(
        isinstance(doc.get(k), list) for k in ("problems", "warnings", "roles"))
    return doc if ok else None


def _last_verify(roles: dict[str, Any], bid: str) -> dict[str, Any] | None:
    """The stored check of *bid* with ``stale``, or ``None`` when it never ran."""
    doc = _read_verify(bid)
    if doc is None:
        return None
    return {"binding": bid, **{k: doc.get(k) for k in ("at", "ok", "problems", "warnings", "roles")},
            "factory_logins": setup.factory_logins(doc.get("roles") if isinstance(doc.get("roles"), list) else []),
            "stale": doc.get("basis") != _basis(roles, bid)}


def get_verify(bid: str) -> dict[str, Any]:
    setup._check_id(bid, "binding id")
    roles = setup._load()
    _binding(roles, bid)
    return _last_verify(roles, bid) or {"binding": bid, "at": None, "ok": None, "problems": [], "warnings": [],
                                        "roles": [], "factory_logins": setup.factory_logins([]), "stale": False}


# ------------------------------------------------- per-repository state (B7)


def _item(key: str, state: str, detail: str, code: str | None = None) -> dict[str, Any]:
    return {"key": key, "state": state, "detail": detail, **({"code": code} if code else {})}


# Also the factory merger's older form, ``merged !14@fcd54560``.
_MERGED = re.compile(r"^merged \S*?([!#]\d+)(?:[ @]|$)")


def _last_merge(bid: str) -> dict[str, str] | None:
    """``{ref, at}`` of the newest merge in the merger's run log (the last 50 runs
    of the step or the old sweep): ``!12`` on GitLab, ``#5`` on GitHub, and when
    that run ended. ``None`` when the log names none."""
    try:
        runs = ee_steps.read_runs(bid, "merger", limit=50)
    except OSError:
        return None
    for run in runs:
        actions = run.get("actions") if isinstance(run.get("actions"), list) else []
        for action in reversed(actions):
            m = _MERGED.match(action) if isinstance(action, str) else None
            if m:
                return {"ref": m.group(1), "at": str(run.get("ended_at") or "")}
    return None


def _token_state(roles: dict[str, Any], fid: str, ref: str, last: dict[str, Any] | None) -> tuple[str, Any]:
    """``("ok" | "expired" | "rejected" | "not_carried", expires_at)`` for *ref*, from
    what is already known: the expiry ``GET /setup/check`` last read (its cache) or,
    without one, the last access check that still fits. Nothing is asked now."""
    if (roles["credentials"].get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED:
        return "not_carried", None
    with setup._EXPIRY_LOCK:
        hit = setup._EXPIRY_CACHE.get((ref, fid))
    outcome = hit[2] if hit is not None and hit[2][0] in ("rejected", "expires") else None
    if outcome is None and last is not None and not last["stale"]:
        # Nothing read (or not readable) since this gateway started: the last access check.
        entry = next((e for e in last["roles"] if isinstance(e, dict) and e.get("ref") == ref), {})
        outcome = ("rejected", None) if entry.get("error") == "credential_rejected" else ("expires", entry.get("expires_at"))
    if outcome is None:
        return "ok", None
    if outcome[0] == "rejected":
        return "rejected", None
    return ("expired" if setup.expiry_state(outcome[1])[0] == "expired" else "ok"), outcome[1]


def _token_problem(who: str, state: str, expires: Any, host: str) -> tuple[str, str] | None:
    """``(code, sentence)`` for a token that does not work, or ``None``."""
    if state == "expired":
        return "token_expired", f"{who} access token expired on {expires}."
    if state == "rejected":
        return "credential_rejected", f"{who} access token was refused by {host}."
    if state == "not_carried":
        return "credential_not_carried", f"{who} access token was not brought to this gateway."
    return None


def _question_label_problems(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """The needs-human label writes for a crew's question the code host refused (#585)."""
    try:
        from . import crew_question_label

        root = store.provider_root(root=None, provider=str(entry.get("provider") or ""), host=str(entry.get("host") or ""))
        return crew_question_label.problems(str(entry.get("owner")), str(entry.get("repo")), root)
    except Exception:  # noqa: BLE001 - an unreadable file reads as no problem
        return []


def _crews(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """The repository's crews that are not retired. A repository that never had a
    crew has no crew directory, and this read does not make one."""
    try:
        from . import crew_store

        owner, repo = str(entry.get("owner")), str(entry.get("repo"))
        root = store.provider_root(root=None, provider=str(entry.get("provider") or ""), host=str(entry.get("host") or ""))
        if not crew_store._crews_path(owner, repo, root).is_dir():
            return []
        return crew_store.list_crews(owner, repo, root)
    except Exception:  # noqa: BLE001 - an unreadable crew store reads as no crew
        return []


def _made_by_app(refs: list[Any], host: str) -> dict[str, Any]:
    """``{created_at, expires_at}`` for a done line whose accounts *refs* were ALL
    created by the app ("Created today at 14:02 … They expire on …"), else
    nothing. From the account record (``accounts.json``): no forge call.
    ``created_at`` is the newest of them. ``expires_at`` is the earliest expiry
    the last check of each account read on *host*; ``None`` when no check read
    one (not checked yet, or a token that does not expire). Times are compared
    as times, whatever form they were written in."""
    if not refs or not all(isinstance(ref, str) and ref for ref in refs):
        return {}
    records = ee_account_record.read()
    entries = [records.get(ref) or {} for ref in refs]
    made = [(setup._expiry_epoch(e.get("created_at")) if e.get("created_by") == "app" else None, e) for e in entries]
    if any(when is None for when, _e in made):
        return {}
    checks = [e.get("check") for e in entries]
    expiries = [(setup._expiry_epoch(c.get("expires_at")), c.get("expires_at")) for c in checks
                if isinstance(c, dict) and c.get("host") == host and isinstance(c.get("expires_at"), str)]
    expiries = [(when, text) for when, text in expiries if when is not None]
    return {"created_at": max(made, key=lambda pair: pair[0])[1]["created_at"],
            "expires_at": min(expiries)[1] if expiries else None}


def _account_refs(roles: dict[str, Any], host: str, bid: str | None) -> dict[str, str | None]:
    """The reference of the person and of each role account on a repository: its
    binding's, else (no binding) what the forge of *host* would give it."""
    binding = roles["bindings"].get(bid) if bid else None
    if binding is None:
        fid = next((f for f, forge in sorted(roles["forges"].items()) if forge.get("host") == host), None)
        binding = {"forge": fid}
    return {role: _ref(roles, binding, role) for role in (identity.OPERATOR, *STEP_ROLES)}


#: Where the factory comes from, as its bundle names itself and its guide. No address: the
#: person has the bundle they installed this app from.
FACTORY_GUIDE = 'the Carrier factory installer puts it there (its README.md, "Use it")'
#: The factory's line when no step of the repository runs on this gateway: nothing
#: reads its files here. The line is left like any other: a repository whose
#: factory this gateway has not read is never called set up by it.
NOT_READ_HERE = "factory_not_read_here"


def factory_state(steps: dict[str, Any] | None, bid: str | None) -> dict[str, Any]:
    """The repository's counterpart of this app, read from what the last step run
    found at the head of the default branch (``ee_needs_you.factory_files``; no
    forge is called here).

    ``read_here``: a step of the repository runs on this gateway now
    (``ee_gateway.step_runs``), so every run refreshes the reading. Without one
    (no step, the switch off on this gateway, merging switched off, the shims
    down) an older reading says nothing about today, and ``state`` is ``unknown``.

    ``state``: ``installed`` (``factory.yml`` readable and the factory's merger
    file both there), ``missing`` (a file is not on the default branch;
    ``missing`` names them), ``unreadable`` (both there, one cannot be used;
    ``unreadable`` names them), ``unknown`` (not read here, or no run has looked
    yet). ``merger_step`` is what merges for this repository: ``factory`` (a
    command step that runs the repository's own merger file), ``builtin``,
    ``other`` or ``None`` (no step). ``steps`` names the steps the repository has
    in this gateway's config, whether they run here or not; ``stopped_by`` says
    why none of them runs here (``shims_down``, ``merging_off``, ``merger_no_account``,
    ``triage_off``, ``triager_no_account``), empty when one does or there is none."""
    from . import ee_needs_you  # imports this module

    by_step = ((steps or {}).get(bid) or {}) if bid else {}
    spec = by_step.get("merger")
    if not isinstance(spec, dict):
        merger_step = None
    elif spec.get("kind") == "builtin":
        merger_step = "builtin"
    elif ee_layout.is_merger_run(spec.get("run"), ee_needs_you.is_source(bid)):  # either path (#72, #576)
        merger_step = "factory"
    else:
        merger_step = "other"
    read_here = bool(bid) and (any(ee_gateway.step_runs(bid, step) for step in by_step)
                               or ("merger" not in by_step and old_sweep_here(bid)))
    # Why none of them runs, in the order ee_gateway.step_runs decides it.
    stopped_by: list[str] = []
    if bid and by_step and not read_here:
        if ee_gateway._shims_down():
            stopped_by = ["shims_down"]
        else:
            # #568: the repository's own switch, or no account of its own for the role here.
            if "merger" in by_step and ee_gateway.merger_switched_off(bid):
                stopped_by.append("merging_off")
            elif "merger" in by_step and not ee_gateway.role_here(bid, "merger"):
                stopped_by.append("merger_no_account")
            if "triager" in by_step and ee_gateway.triager_switched_off(bid):
                stopped_by.append("triage_off")  # #496: the repository's own triager switch
            elif "triager" in by_step and not ee_gateway.role_here(bid, "triager"):
                stopped_by.append("triager_no_account")
    files = ee_needs_you.factory_files(bid) if read_here else None
    names = ((ee_needs_you.FACTORY_FILE, "config"), (ee_needs_you.merger_file(bid), "merger"))
    missing = [name for name, k in names if files and files[k] == "absent"]
    unreadable = [name for name, k in names if files and files[k] == "unreadable"]
    state = "unknown" if files is None else "missing" if missing else "unreadable" if unreadable else "installed"
    return {"state": state, "read_here": read_here, "config": files["config"] if files else None,
            "merger_file": files["merger"] if files else None, "missing": missing, "unreadable": unreadable,
            "merger_step": merger_step, "steps": sorted(str(s) for s in by_step), "stopped_by": stopped_by,
            # #708: this gateway merges the repository ("Merges here" on and an account of its own).
            "merger_here": bool(bid) and ee_gateway.step_runs(bid, "merger")}


def old_sweep_here(bid: str) -> bool:
    """#708: whether the old sweep takes *bid* on this gateway as far as the switches go: a GitLab
    repository with no merger step whose merger runs here (``ee_gateway.step_runs``). It reads the
    default branch itself (``ee_merger.factory_waits``), so its reading of the factory is today's."""
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        return False
    binding = (roles.get("bindings") or {}).get(bid)
    forge = (roles.get("forges") or {}).get((binding or {}).get("forge")) if isinstance(binding, dict) else None
    return isinstance(forge, dict) and forge.get("kind") == "gitlab" and ee_gateway.step_runs(bid, "merger")


#: #708: "Merges here" is on, the factory is in the repository, and its merger is not the step.
MERGER_STEP_MISSING = "merger_step_missing"
#: #708: "Triages here" is on, the factory and its triage prompt are there, and no crew triages.
TRIAGE_CREW_MISSING = "triage_crew_missing"


def role_gaps(factory: dict[str, Any], bid: str, project: str) -> list[dict[str, Any]]:
    """#708: the setup check's warnings for a repository whose switch is on and that lacks what
    it then needs; *factory* is :func:`factory_state` of *bid*. A triage store that cannot be
    read names no missing crew (its own problem is said)."""
    from . import ee_needs_you, ee_triage

    out: list[dict[str, Any]] = []
    if factory.get("state") != "installed":
        return out
    if factory.get("merger_here") and factory.get("merger_step") in ("builtin", None):
        out.append({"code": MERGER_STEP_MISSING, "binding": bid,
                    "detail": f"{project}: Merges here is on and the factory is in the repository, but the factory's "
                              "merger is not its merger step, so nothing is merged",
                    "fix": "On the repository's settings page, say yes to the switch to the factory's merger."})
    if ee_gateway.step_runs(bid, identity.TRIAGER) and ee_needs_you.triage_prompt(bid) is True:
        try:
            triage_crews = set(ee_triage.load())
        except ValueError:
            return out
        key = _key_of(bid)
        crews = ee_config_crews(key) if key is not None else []
        if not any(str(c.get("id") or "") in triage_crews for c in crews):
            out.append({"code": TRIAGE_CREW_MISSING, "binding": bid,
                        "detail": f"{project}: Triages here is on and the factory's triage prompt is in the "
                                  "repository, but no crew of it triages, so new issues get no tier",
                        "fix": "Turn Triages here off and on again on the repository's settings page: it makes "
                               "the Triage crew, or says why it cannot."})
    return out


def _key_of(bid: str) -> Any:
    roles = ee_creds.load_roles()
    binding = (roles.get("bindings") or {}).get(bid) if not roles.get("broken") else None
    forge = (roles.get("forges") or {}).get((binding or {}).get("forge")) if isinstance(binding, dict) else None
    if not isinstance(forge, dict) or not binding.get("project"):
        return None
    return setup._repo_key(forge, str(binding["project"]))


def ee_config_crews(key: Any) -> list[dict[str, Any]]:
    from . import ee_config  # imports this module

    return ee_config._crews_of(key)


def _merger_reports(factory: dict[str, Any], bid: str | None) -> bool | None:
    """Whether the factory's own merger, where it is this repository's merger step
    and runs here, reports what it did (``ee_merger_report.latest``): ``False``
    when its newest run that ended well carried no report, ``True`` when it
    carried one this build reads, ``None`` when that is not known (no such run,
    another merger, not read here)."""
    if not (bid and factory["read_here"] and factory["merger_step"] == "factory"):
        return None
    from . import ee_merger_report

    try:
        state = ee_merger_report.latest(bid)[0]
    except OSError:  # an unreadable run log must not fail the whole answer
        return None
    return False if state == "none" else True if state == "ok" else None


def _why_no_step(factory: dict[str, Any]) -> str:
    """What keeps the repository's steps from running here and what turns that, as
    ``ee_gateway.step_runs`` decides it: the shims, and the repository's own row for each
    step (an account of its own here and its switch, #568)."""
    if not factory["steps"]:
        return "It has no triager or merger step in this gateway's config."
    if factory["stopped_by"] == ["shims_down"]:
        return "The app's shims are not installed on this gateway (see the Setup page), so no step runs."
    ways = [f"give the {s} an account of its own in its row (Merging and triage)"
            for s in ("triager", "merger") if f"{s}_no_account" in factory["stopped_by"]]
    if "merging_off" in factory["stopped_by"]:
        ways.append("turn merging on for this repository")
    if "triage_off" in factory["stopped_by"]:
        ways.append("turn triage on for this repository (Merging and triage)")
    return f"To read it here, {' or '.join(ways)}." if ways else "Its steps do not run on this gateway."


def merger_rights(bid: str | None) -> dict[str, str] | None:
    """``{login, missing}``: the rights of the factory's merger (``ee_permissions``, the merger's
    ``factory`` option) that the merger's GitHub App lacked when the last access check read its
    installation. ``None`` when it lacks none, is no App, was never checked, or nobody named a merger
    (the entry is then the automation account's, which must not get a merger's rights). Nothing is asked now."""
    checked = next((e for e in ((_read_verify(bid) if bid else None) or {}).get("roles") or []
                    if isinstance(e, dict) and e.get("role") == identity.MERGER
                    and not e.get("falls_back_to")  # a check stored before #568
                    and isinstance(e.get("app_permissions"), dict)), None)
    if checked is None:
        return None
    lacks = setup._app_against_table(checked, identity.MERGER, set(), ee_permissions.FACTORY_OPTION)[1]
    # #713: Environments: Read-only is the setup check's read of the Kiro key's environment, not a
    # right the merger's runs use: its lack is the access check's warning, not this line's.
    lacks.pop("environments", None)
    return {"login": str(checked.get("login") or ""), "missing": ee_permissions.github_line(lacks)} if lacks else None


def _factory_item(factory: dict[str, Any], *, reports: bool | None = None,
                  rights: dict[str, str] | None = None) -> dict[str, Any]:
    """The set-up line of the factory. *reports*: :func:`_merger_reports`. *rights*: :func:`merger_rights`."""
    if factory["state"] == "unknown" and not factory["read_here"]:
        return _item("factory", "wait", "Not read here: no step of this repository runs on this gateway, so it has "
                                        f"not read the repository's factory. {_why_no_step(factory)} If another "
                                        "gateway runs this repository's steps, look there.", NOT_READ_HERE)
    if factory["state"] == "unknown":
        return _item("factory", "wait", "Not read yet: no step of this repository has read its default branch on "
                                        "this gateway.", "factory_unread")
    if factory["state"] == "missing":
        lacks = factory["missing"]
        return {**_item("factory", "todo", f"The factory is not installed in this repository: {' and '.join(lacks)} "
                                           f"{'was' if len(lacks) == 1 else 'were'} not on the default branch when a step last read it; "
                                           f"{FACTORY_GUIDE}.", "factory_not_installed"), "missing": lacks}
    if factory["state"] == "unreadable":
        odd = factory["unreadable"]
        return {**_item("factory", "todo", f"{' and '.join(odd)} on the default branch cannot be used: "
                                           "factory.yml must be a regular text file of at most 256 KB with a "
                                           "mapping at the top, the merger a regular file.", "factory_unreadable"),
                "unreadable": odd}
    read = "Installed, as a step last read the default branch."
    if rights and factory["merger_step"] == "factory":  # before the report: its runs fail, an older one may have ended well
        return _item("factory", "warn", f"{read} The merger's GitHub App {rights['login']} had no {rights['missing']} "
                                        "at the last access check. The factory's merger uses them, and its runs fail "
                                        f"until the App has them. To fix it, {setup.GRANT_ON_GITHUB}. Then check "
                                        "access again.", "factory_merger_rights")
    if reports is False:
        return _item("factory", "warn", "The merger in this repository does not report; update the factory.",
                     "factory_merger_no_report")
    if factory["merger_step"] == "other" and factory.get("merger_here"):
        # A command step of its own runs and is not held; the factory's merger can still take its place.
        return _item("factory", "todo", f"{read} Its merger step is not the factory's own merger file; the switch "
                                        "puts the factory's merger in its place.", "factory_merger_not_used")
    if factory["merger_step"] != "factory" and factory.get("merger_here"):
        # #708: the factory arrived where this gateway merges by the built-in rule. Nothing merges
        # until a person says yes to the switch (ee_use_factory), offered on this line.
        return _item("factory", "todo", f"{read} This gateway merges it, and not with the factory's own merger, so "
                                        "nothing is merged until you say yes to the switch.", "factory_merger_not_used")
    if factory["merger_step"] != "factory":
        # #708: turning on "Merges here" puts the factory's merger in place, after its plan is shown.
        return _item("factory", "done", f"{read} This gateway does not merge it; turning on Merges here (Merging "
                                        "and triage) puts the factory's merger in place.")
    return _item("factory", "done", read)


def _items(roles: dict[str, Any], steps: dict[str, Any] | None, entry: dict[str, Any], bid: str | None,
           earlier: list[tuple[str, dict[str, str | None]]]) -> list[dict[str, Any]]:
    """*earlier*: ``(owner/repo, account references)`` of the repositories with a
    binding on the same host that were connected before this one."""
    host = str(entry.get("host") or "")
    mine = _account_refs(roles, host, bid)
    # The first repository connected before this one that uses the same accounts.
    you = next((name for name, refs in earlier
                if mine[identity.OPERATOR] and refs[identity.OPERATOR] == mine[identity.OPERATOR]), None)
    same = next((name for name, refs in earlier
                 if all(mine[r] and refs[r] == mine[r] for r in STEP_ROLES)), None)
    out = _lines(roles, steps, entry, bid)
    out[0]["shared_with"], out[1]["shared_with"] = you, same
    return out


def _lines(roles: dict[str, Any], steps: dict[str, Any] | None, entry: dict[str, Any], bid: str | None) -> list[dict[str, Any]]:
    host = str(entry.get("host") or "")
    binding = roles["bindings"].get(bid) if bid else None
    fid = binding.get("forge") if binding else next(
        (f for f, forge in sorted(roles["forges"].items()) if forge.get("host") == host), None)
    forge = roles["forges"].get(fid) if fid else None
    last = _last_verify(roles, bid) if bid else None
    logins = ee_merger._ref_logins(host)

    def token(ref: str) -> tuple[str, Any]:
        return _token_state(roles, str(fid), ref, last)

    # your account
    if forge is None:
        account = _item("account", "todo", "No account for this address yet.", "no_forge")
    else:
        ref = _ref(roles, binding or {"forge": fid}, identity.OPERATOR)
        state, expires = token(ref) if ref else ("ok", None)
        bad = _token_problem("Your", state, expires, host)
        login = next((e.get("login") for e in (last or {}).get("roles") or []
                      if isinstance(e, dict) and e.get("role") == identity.OPERATOR and e.get("login")), None)
        # Without the person's own token the line is not done (#32): "Design in chat" pushes the
        # design as that person and refuses with `operator_missing` (ee_design), so a green line
        # here said something the issue's page then took back. The line keeps its token field.
        if ref is None:
            account = _item("account", "warn", "You act under this computer's own sign-in. Designing in chat does "
                            "not work until you add your own access token here.", "owner_login")
        elif state == "not_carried":
            # A moved config leaves the person's token behind on purpose (config.md).
            account = _item("account", "warn", "Your token is not on this gateway; act on the code host itself. "
                            "Designing in chat does not work here until you add your own access token.",
                            "credential_not_carried")
        elif bad:
            account = _item("account", "bad", bad[1], bad[0])
        else:
            account = _item("account", "done", f"You act as {login}." if login else "Your access token is saved.")
    if binding is None:
        return [account,
                _item("role_accounts", "todo", "No accounts are attached to this repository yet.", "no_binding"),
                _item("crews", "wait", "None yet."), _item("access_check", "wait", "Not run yet."),
                _item("approvers", "wait", "Nobody yet."), _item("merging", "wait", "Off.")]

    # accounts for automation, triager and merger
    refs = {role: _ref(roles, binding, role) for role in STEP_ROLES}
    # #568: each row is this repository's own on this gateway; a not-carried placeholder (an
    # earlier added gateway's mark, before its migration) is no account, so the row offers Create.
    for role in STEP_ROLES:
        if refs[role] and token(str(refs[role]))[0] == "not_carried" and role != identity.AUTOMATION:
            refs[role] = None
    missing = [role for role in STEP_ROLES if not refs[role]]
    broken = next(((role, p) for role in STEP_ROLES if refs[role]
                   for p in [_token_problem(f"The {role}'s", *token(refs[role]), host)] if p), None)
    if broken:
        role_accounts = _item("role_accounts", "bad", broken[1][1], broken[1][0])
    elif missing:
        role_accounts = _item("role_accounts", "todo", f"No account yet for: {', '.join(missing)}.",
                              "role_account_missing")
    else:
        names = [logins.get(str(refs[role])) for role in STEP_ROLES]
        role_accounts = _item("role_accounts", "done",
                              "Automation acts as {}, triager as {}, merger as {}.".format(*names) if all(names)
                              else "Automation, triager and merger each have an account.")
    if role_accounts["state"] == "done":
        role_accounts.update(_made_by_app([refs[role] for role in STEP_ROLES], host))

    # crews
    mapping = binding.get("crews") or {}
    crews = _crews(entry)
    unmapped = [str(c.get("name") or c.get("id")) for c in crews if c.get("id") not in mapping]
    broken = next((p for c in crews if c.get("id") in mapping
                   for p in [_token_problem(f"Crew {c.get('name') or c.get('id')}'s", *token(mapping[c["id"]]), host)]
                   if p), None)
    if not crews:
        crew_item = _item("crews", "todo", "This repository has none yet.", "no_crew")
    elif broken:
        crew_item = _item("crews", "bad", broken[1], broken[0])
    elif unmapped:
        crew_item = _item("crews", "todo", f"Crew {unmapped[0]} is added but has no account of its own, "
                                           "so it cannot start.", "crew_no_account")
        # #56: the crews that do have their own account still take issues; the header
        # says "Issues are not picked up" only when none can start.
        crew_item["can_start"] = len(crews) - len(unmapped)
    else:
        crew_item = _item("crews", "done", ", ".join(
            f"{c.get('name')}, acting as {logins[mapping[c['id']]]}" if logins.get(mapping[c["id"]])
            else str(c.get("name")) for c in crews) + ".")
    if crew_item["state"] == "done":
        crew_item.update(_made_by_app([mapping.get(c.get("id")) for c in crews], host))
        refused = _question_label_problems(entry) if crews else []
        if refused:
            # #585: a crew's question is listed under "Needs you" anyway; the label is not on the issue.
            where = ", ".join(f"#{p['number']} ({p['error']})" for p in refused[:3])
            more = f" and {len(refused) - 3} more" if len(refused) > 3 else ""
            crew_item = {**crew_item, "state": "warn", "code": "question_label_refused",
                         "detail": f"{crew_item['detail']} The needs-human label for a crew's question could not "
                                   f"be put on or taken off on {where}{more}; tried again every sweep."}

    # access check
    count = len((last or {}).get("roles") or [])
    open_warnings = [w for w in (last or {}).get("warnings") or []
                     if isinstance(w, dict) and w.get("code") in OPEN_WARNINGS]
    if missing and last is None:
        check = _item("access_check", "wait", "Runs when the accounts above are saved.", "accounts_missing")
    elif last is None:
        check = _item("access_check", "todo", "Not run yet.", "not_run")
    elif last["stale"]:
        check = _item("access_check", "todo", "The accounts or crews changed since the last check.", "stale")
    elif not last["ok"]:
        n = len(last["problems"])
        check = _item("access_check", "bad", f"Checked {count} accounts, {n} problem{'s' if n != 1 else ''}.",
                      "access_check_failed")
    elif open_warnings:
        n = len(open_warnings)
        check = _item("access_check", "warn", f"Checked {count} accounts, {n} problem{'s' if n != 1 else ''}.",
                      str(open_warnings[0].get("code")))
    else:
        check = _item("access_check", "done", f"Passed at {last['at']}.")

    # who approves, and merging
    humans = [h for h in binding.get("humans") or [] if isinstance(h, str)]
    step = ((steps or {}).get(bid) or {}).get("merger")
    try:
        runs = ee_steps.read_runs(str(bid), "merger", limit=1) if step else []
    except OSError:  # an unreadable run log must not fail the whole answer
        runs = []
    # The list the built-in merger's last run had in force: the repository's rule
    # file can narrow the people named here (ee_merger.with_people). A record that
    # names somebody outside today's list is from before the list changed.
    ruled = runs[0].get("approvers") if runs and step.get("kind") == "builtin" \
        and isinstance(runs[0].get("approvers"), list) else None
    named = {h.casefold() for h in humans}
    if ruled is not None and humans and not all(isinstance(p, str) and p.casefold() in named for p in ruled):
        ruled = None
    keyless = "humans" not in binding  # set up with ee-config alone: the rule file's own list counts
    # The factory's merger is handed no list: factory.yml on the default branch decides, not this page.
    from . import ee_needs_you  # imports this module

    if _by_file(step, bid):
        who = ee_needs_you.decides(bid)
        lead = "factory.yml on the default branch decides, not a list on this page"
        if who is None:
            approvers = _item("approvers", "warn", f"{lead}. Its people are not known here: no step of this "
                                                   "repository has read them yet, or the file cannot be read.",
                              "factory_decides")
        else:
            free = (f"Merged with no approval: {', '.join(who['automerge'])}." if who["automerge"]
                    else "Nothing is merged with no approval.")
            approvers = {**_item("approvers", "done" if who["humans"] else "warn",
                                 f"{lead}. As a step last read it: {', '.join(who['humans']) or 'it names nobody'}. "
                                 f"{free}", "factory_decides"),
                         "factory_humans": who["humans"], "factory_automerge": who["automerge"]}
        keyless = True  # the people named here do not gate the merging line either
    elif not humans and not keyless:
        approvers = _item("approvers", "todo", "Nobody named: nothing is merged until somebody is.", "no_approvers")
    elif not humans and ruled:
        approvers = _item("approvers", "done", f"{', '.join(ruled)} (named in the repository's merge rule file; "
                                               "name people here to limit who counts).", "rule_file_approvers")
    elif not humans and step and step.get("kind") == "builtin":
        approvers = _item("approvers", "todo", "Nobody named here. The repository's merge rule file decides who "
                                               "counts, if it names anybody.", "no_approvers")
    elif not humans:
        approvers = _item("approvers", "todo", "Nobody yet.", "no_approvers")
    elif ruled is not None and not ruled:
        approvers = _item("approvers", "warn", f"Nobody counts: the repository's merge rule file names none of "
                                               f"{', '.join(humans)}.", "rule_file_excludes_all")
    elif ruled is not None and len(ruled) < len(humans):
        approvers = _item("approvers", "done", f"{', '.join(ruled)} (the repository's merge rule file narrows the "
                                               f"list named here: {', '.join(humans)}).", "rule_file_narrows")
    else:
        approvers = _item("approvers", "done", ", ".join(humans))
    if not merging_on(roles, steps, bid):
        if not humans and not (step and keyless):
            merging = _item("merging", "wait", "Off. Approved merge requests stay open. Name who approves first.",
                            "no_approvers")
        else:
            merging = _item("merging", "todo", "Off. Approved merge requests stay open.", "merging_off")
    elif not humans and not keyless:
        merging = _item("merging", "wait", "On, but nobody is named for this repository, so nothing is merged. "
                                           "Name who approves first.", "no_approvers")
    elif _merger_problem(roles, bid):
        code, why = _merger_problem(roles, bid)
        merging = _item("merging", "bad", f"On, but {why}.", code)
    else:
        merging = _item("merging", "done", "On.")
        if runs and runs[0].get("outcome") == "refused":
            merging = _item("merging", "warn", "On, but the last run merged nothing: "
                            + str(runs[0].get("summary") or runs[0].get("error") or "")[:200],
                            str(runs[0].get("error") or "refused"))
        elif runs and runs[0].get("outcome") in ("failed", "timeout"):
            # Any merger's newest run, in its own words: "On." alone would say it merges.
            merging = _item("merging", "warn", "On, but the merger's last run failed: "
                            + str(runs[0].get("summary") or runs[0].get("error") or "no reason was recorded")[:300],
                            str(runs[0].get("error") or "merger_run_failed"))
    if merging_on(roles, steps, bid):
        merging["last_merge"] = _last_merge(str(bid))
    return [account, role_accounts, crew_item, check, approvers, merging]


def _copy_behind(bid: str | None, project: str, factory: dict[str, Any]) -> dict[str, Any] | None:
    """#579: ``{copy, gateway, phrase, sentence, message}`` of :func:`ee_copy_release.behind`, or ``None``
    (no binding, no copy of the factory, at the release, or not known)."""
    if not bid or factory.get("state") not in ("installed", "unknown"):
        return None
    from . import ee_copy_release

    # Local files only: the kept answer. A fact a step run here keeps current counts; one an earlier
    # run left while no step reads the repository here any more gives way to the last read.
    late = ee_copy_release.behind(bid, project, live=False, kept=bool(factory.get("read_here")))
    return {**{k: late[k] for k in ("copy", "gateway", "phrase", "sentence")},
            # The first message of the chat the page's button opens (upgrade.md, the second phrase).
            "message": late["phrase"]} if late else None


def repos_state() -> dict[str, Any]:
    """Every connected repository with its setup lines. ``left`` counts the lines
    that are not ``done``; ``status`` is ``problem`` with any ``bad`` line, else
    ``unfinished`` with any line left, else ``working``. The last line is the
    factory in the repository (``factory``, :func:`factory_state`): a repository
    without it, or whose factory this gateway has not read (not yet, or because
    no step of the repository runs here, :data:`NOT_READ_HERE`), is never
    ``working``."""
    roles = setup._load()
    steps = _steps()
    out = []
    earlier: dict[str, list[tuple[str, dict[str, str | None]]]] = {}
    for entry in store.list_connected_repos():
        if not isinstance(entry, dict):
            continue
        host, project = str(entry.get("host") or ""), f"{entry.get('owner')}/{entry.get('repo')}"
        # The rule of identity.binding_for, on the store read once above; keep the two the same.
        bid = next((b for b, binding in sorted(roles["bindings"].items())
                    if (roles["forges"].get(binding.get("forge")) or {}).get("host") == host
                    and str(binding.get("project") or "").casefold() == project.casefold()), None)
        items = _items(roles, steps, entry, bid, earlier.setdefault(host, []))
        factory = factory_state(steps, bid)
        # Last, so the six lines a person works through keep their order.
        items.append(_factory_item(factory, reports=_merger_reports(factory, bid), rights=merger_rights(bid)))
        if bid:
            earlier[host].append((project, _account_refs(roles, host, bid)))
        states = [i["state"] for i in items]
        left = sum(s != "done" for s in states)
        created = roles["bindings"][bid].get("created_at") if bid else None
        out.append({"host": host, "owner": entry.get("owner"), "repo": entry.get("repo"), "binding": bid,
                    "connected_at": created if isinstance(created, str) else None,
                    "factory": factory,
                    # #579: the copy of the factory, when it is older than this gateway's release.
                    "copy": _copy_behind(bid, project, factory),
                    "status": "problem" if "bad" in states else "unfinished" if left else "working",
                    "left": left, "items": items})
    return {"repos": out}


ROUTES = (
    ("PUT", "/bindings/{id}/approvers", "binding_approvers", set_approvers, ("id",), True),
    ("PUT", "/bindings/{id}/merger", "binding_merger", merges_here, ("id",), True),
    ("GET", "/bindings/{id}/verify", "binding_verify_last", get_verify, ("id",), False),
    ("GET", "/repos/state", "repos_state", repos_state, (), False),
)

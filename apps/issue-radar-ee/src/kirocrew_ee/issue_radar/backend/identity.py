"""Who is acting (requirement U1): one forge identity per ROLE, not one per gateway.

Upstream Issue Radar runs every forge call -- the dashboard owner's buttons, the
background watcher, every crew -- under the single ``glab``/``gh`` login of the OS
user that runs the gateway. That makes "who approved this merge request" and
"which crew opened it" unanswerable, and lets a crew merge its own work.

Here each forge call runs under the role that caused it:

* ``operator``   -- a person pressing a button in the dashboard (cookie-authenticated
                    request). Approve and merge carry their name.
* ``automation`` -- the app's own background reads (watcher, sync), and a call that
                    sets ``IR_EE_ROLE=automation``: issue comments and ordinary
                    labels only (``ee_permissions``, the one table of what each role
                    may write). No chat uses it since #379: a crew's chat is its crew
                    in any folder, any other chat the session map names is the
                    person (``operator``).
* ``crew:<id>``  -- one identity per crew, used by that crew's shell.
* ``triager``    -- the triage crew's labels.
* ``merger``     -- the only role whose token can merge to a protected branch.
                    No agent path selects it.

The current role is the pair ``(role, binding id)``, kept in a ``contextvar``.
Which credential reference a role uses is in ``<app data>/roles.json`` (see
``ee_creds`` and ``docs/modules/identities.md``); :func:`credential_for` resolves
it. A call with no credential runs as upstream does, under the owner's login.

Legacy: ``<app data>/identities.json`` (role -> ``glab`` config directory) is
read only by :func:`migrate_identities`, which converts it into ``roles.json``
once, at startup, and by :func:`config_dir_for`, kept for the migration tests.
The app's own GitLab and Redmine calls use :func:`credential_for`.
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import ee_creds

logger = logging.getLogger(__name__)

OPERATOR = "operator"
AUTOMATION = "automation"
MERGER = "merger"
TRIAGER = "triager"

# Roles a step acts under. One not configured is refused: never automation (#568: a
# repository's merger and triager act only under an account of their own), never
# operator (a person's rights).
_STEP_ROLES = (MERGER, TRIAGER)

_ROLE: contextvars.ContextVar[tuple[str, str | None]] = contextvars.ContextVar(
    "ir_ee_role", default=(AUTOMATION, None)
)


def crew_role(crew_id: str) -> str:
    return f"crew:{crew_id}"


def current_role() -> str:
    return _ROLE.get()[0]


def current_binding() -> str | None:
    return _ROLE.get()[1]


@contextlib.contextmanager
def acting_as(role: str, binding: str | None = None) -> Iterator[None]:
    """Run the block as *role* on *binding* (``None``: no binding known)."""
    token = _ROLE.set((role, binding))
    try:
        yield
    finally:
        _ROLE.reset(token)


def set_role(role: str, binding: str | None = None) -> contextvars.Token:
    """Set the role for the rest of the current task (a request handler)."""
    return _ROLE.set((role, binding))


# ----------------------------------------------------------- roles.json


def resolve(roles: dict[str, Any], host: str, role: str, binding_id: str | None) -> str | None:
    """The credential reference for *role* on *host* in the role store *roles*.

    1. ``crew:<id>`` -> the binding on *host* whose ``crews`` holds ``<id>``;
       nothing else. A crew never falls back to another role.
    2. Other roles -> ``bindings[binding_id].roles[role]`` when both are known,
       else ``forges[<forge with host>].roles[role]``.
    3. ``merger``, ``triager`` not found -> nothing: they never fall back to
       ``automation`` or ``operator`` (#568; a row with no account does nothing).
       ``automation`` itself with no binding tied to the call and none on the forge
       -> the account of the one binding on *host* that holds an ``automation``
       account, when there is exactly one and credential verify read it as a project
       access token of that binding's project (#298: the page saves project-token
       accounts on the binding; such a token is the one project's, so the call
       cannot reach another repository with it). A group, personal or not yet
       verified token, or two or more bindings -> none.
    4. A crew, or a step role (``merger``, ``triager``), still without a
       credential -> :class:`ee_creds.CredentialError` ``credential_not_found``.
       The call is refused; a caller must never turn this into the owner's login
       (usually a Maintainer).
    5. Any other role still without one (``operator``, ``automation``, a call from
       neither a crew nor a step) -> ``None``: it runs under the owner's own login,
       except where a caller refuses it (the shim refuses an agent's ``automation``
       call then, ``ee_shim.credential_ref``).

    A store with no forge at all (no ``roles.json``, EE not set up) gives ``None``
    for every role, as upstream: one login for everything. A store that exists but
    is unusable (``"broken"`` from ``ee_creds.load_roles``) refuses every role, so
    a hand-edit typo never puts a crew, or the app's background work, under the
    owner's login. With forges for some hosts only, a crew or step on any
    other host (for example GitHub when only GitLab is configured) is refused.

    A ``glab-config`` credential that names a host is used only on that host;
    anywhere else the call is refused, so a migrated token never goes to another
    forge.
    """
    forges = roles.get("forges") or {}
    bindings = roles.get("bindings") or {}
    is_step_or_crew = role.startswith("crew:") or role in _STEP_ROLES

    def refuse(why: str = "") -> ee_creds.CredentialError:
        return ee_creds.CredentialError(
            "credential_not_found", why or f"{role} has no credential on {host}; the call is refused"
        )

    broken = roles.get("broken")
    if broken:
        # Every role, operator and automation included: automation also carries the
        # crews' app-tool writes, so a typo must not move them onto the owner's login.
        raise refuse(f"{role} on {host} is refused: role store unusable ({broken})")
    if not forges and not bindings and not roles.get("credentials"):
        return None  # a truly empty store: EE not set up, one login as upstream
    ref = _lookup(roles, forges, bindings, host, role, binding_id)
    if ref is None and role == AUTOMATION and not binding_id:
        held = automation_holders(roles, host)
        if len(held) == 1:
            one = bindings[held[0]]
            cand = one["roles"][AUTOMATION]
            if project_token_of(roles, cand, host, str(one.get("project") or "")):
                ref = cand
    if ref is None and is_step_or_crew:
        raise refuse()
    spec = (roles.get("credentials") or {}).get(ref) if ref else None
    if isinstance(spec, dict) and spec.get("kind") == "glab-config" and spec.get("host") not in (None, "", host):
        raise refuse(f"{role}: credential {ref} is for {spec.get('host')}, not {host}; the call is refused")
    return ref


def automation_holders(roles: dict[str, Any], host: str) -> list[str]:
    """The ids of the bindings on *host* that hold an ``automation`` account of their own."""
    forges = roles.get("forges") or {}
    out = []
    for bid, binding in sorted((roles.get("bindings") or {}).items()):
        forge = forges.get(binding.get("forge")) if isinstance(binding, dict) else None
        if isinstance(forge, dict) and forge.get("host") == host and (binding.get("roles") or {}).get(AUTOMATION):
            out.append(bid)
    return out


#: ``token-scopes.json`` beside the ``roles.json`` a shim was installed with (``ee_shim``
#: sets it); ``None``: the gateway's own, next to ``ee_creds.roles_path()``.
SCOPES_FILE: Path | None = None


def _scopes() -> dict[str, Any]:
    if SCOPES_FILE is None:
        from . import ee_connect  # lazy: ee_connect imports this module
        return ee_connect._read_scopes()
    try:
        doc = json.loads(SCOPES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    refs = doc.get("refs") if isinstance(doc, dict) else None
    return refs if isinstance(refs, dict) else {}


def token_scope(roles: dict[str, Any], ref: str, host: str, project: str) -> str:
    """What credential verify last read about *ref* on *host*, for the credential's current
    source (``token-scopes.json``, #298): ``project`` (a project access token of *project*),
    ``other`` (a group, personal or another project's token) or ``unverified``."""
    entry = _scopes().get(ref)
    spec = (roles.get("credentials") or {}).get(ref) or {}
    if not (isinstance(entry, dict) and entry.get("host") == host and entry.get("spec") == ee_creds._spec_hash(spec)):
        return "unverified"
    if entry.get("scope") == "project" and project and str(entry.get("scoped_to") or "").casefold() == project.casefold():
        return "project"
    return "other"


def project_token_of(roles: dict[str, Any], ref: str, host: str, project: str) -> bool:
    return token_scope(roles, ref, host, project) == "project"


def _lookup(
    roles: dict[str, Any], forges: dict[str, Any], bindings: dict[str, Any],
    host: str, role: str, binding_id: str | None,
) -> str | None:
    def on_host(binding: dict[str, Any]) -> bool:
        forge = forges.get(binding.get("forge"))
        return isinstance(forge, dict) and forge.get("host") == host

    if role.startswith("crew:"):
        crew_id = role[len("crew:"):]
        for binding in bindings.values():
            ref = (binding.get("crews") or {}).get(crew_id)
            if ref and on_host(binding):
                return ref
        return None

    def lookup(r: str) -> str | None:
        binding = bindings.get(binding_id) if binding_id else None
        if binding and on_host(binding):
            ref = (binding.get("roles") or {}).get(r)
            if ref:
                return ref
        for forge in forges.values():
            if forge.get("host") == host:
                return (forge.get("roles") or {}).get(r) or None
        return None

    return lookup(role)


def credential_for(host: str, role: str | None = None, binding_id: str | None = None) -> str | None:
    """The credential reference *role* uses on *host* for *binding_id*; ``None``
    means "the owner's own login". Raises ``ee_creds.CredentialError``
    (``credential_not_found``) for a crew or step role without a credential:
    refuse the call then, never fall back to the owner (see :func:`resolve`).

    *role* and *binding_id* default to the current context. Turn the reference
    into a token with ``ee_creds.token(ref)``.
    """
    return resolve(
        ee_creds.load_roles(),
        host,
        role if role is not None else current_role(),
        binding_id if binding_id is not None else current_binding(),
    )


def binding_for(host: str, project: str) -> str | None:
    """The id of the binding for repository *project* (``owner/repo``) on *host*,
    or ``None``. Loops that work one repository at a time and the acting-as
    preview pass it to :func:`acting_as`, so a binding's own ``merger`` and
    ``triager`` credentials are used."""
    roles = ee_creds.load_roles()
    forges = roles.get("forges") or {}
    for bid, binding in sorted((roles.get("bindings") or {}).items()):
        forge = forges.get(binding.get("forge"))
        # GitLab project paths are case-insensitive; the connected-repo store may
        # spell them differently from the binding.
        bound = str(binding.get("project") or "")
        if isinstance(forge, dict) and forge.get("host") == host and bound.casefold() == project.casefold():
            return bid
    return None


def operator_not_carried(host: str | None = None) -> bool:
    """Whether the forge of *host* (any forge when ``None``) names a ``not-carried``
    credential as its ``operator``: an ee-config bundle left the person's token out
    (T19). Their dashboard actions are then refused; the dashboard's reads run as
    ``automation``. Forge-level only, like the dashboard's own requests."""
    roles = ee_creds.load_roles()
    creds = roles.get("credentials") or {}
    for forge in (roles.get("forges") or {}).values():
        if not isinstance(forge, dict) or (host and forge.get("host") != host):
            continue
        ref = (forge.get("roles") or {}).get(OPERATOR)
        if isinstance(ref, str) and (creds.get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED:
            return True
    return False


def automated_roles(host: str, binding_id: str | None = None) -> list[str]:
    """Every role on *host* that is NOT a person and has a credential:
    ``automation``, every role a forge or binding on the host names (``merger``,
    ``triager``, ``assistant``; resolved for *binding_id*), and every crew of every
    binding on the host. Empty when EE is not set up (upstream behaviour).

    "Ours vs a person" checks read the login of each of these roles. A role that
    resolves to no credential runs under the owner's login, so it is left out: the
    owner's login is often the person whose answers those checks look for. A role
    that is refused is left out too; its calls never run.

    GitLab and GitHub forges alike: both forges' calls run under the broker.
    """
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        return []
    forges = roles.get("forges") or {}
    if not any(isinstance(f, dict) and f.get("host") == host for f in forges.values()):
        return []
    # automation and every role name the store gives on this host except operator,
    # as the old identities.json reader did (``assistant`` of a migrated store
    # included). A step role named nowhere is refused, so it is left out (#568).
    candidates = [AUTOMATION]
    for forge in forges.values():
        if isinstance(forge, dict) and forge.get("host") == host:
            candidates += list(forge.get("roles") or {})
    for binding in (roles.get("bindings") or {}).values():
        forge = forges.get(binding.get("forge"))
        if isinstance(forge, dict) and forge.get("host") == host:
            candidates += list(binding.get("roles") or {})
            candidates += [crew_role(c) for c in (binding.get("crews") or {})]
    candidates = [r for r in candidates if r != OPERATOR]
    out: list[str] = []
    for role in dict.fromkeys(candidates):
        try:
            if resolve(roles, host, role, binding_id):
                out.append(role)
        except ee_creds.CredentialError:
            continue
    return sorted(out)


def own_accounts(host: str) -> list[tuple[str, str | None]]:
    """``(role, binding)`` pairs covering every non-person account the app acts
    through on *host*: :func:`automated_roles` for the host's forge and again for
    each binding on it, so binding B's own merger and triager count while binding A
    is swept. One pair per credential reference; read each pair's login under
    ``acting_as(role, binding)``."""
    roles = ee_creds.load_roles()
    forges = roles.get("forges") or {}
    scopes: list[str | None] = [None]
    for bid, binding in sorted((roles.get("bindings") or {}).items()):
        forge = forges.get(binding.get("forge"))
        if isinstance(forge, dict) and forge.get("host") == host:
            scopes.append(bid)
    seen: dict[str, tuple[str, str | None]] = {}
    for scope in scopes:
        for role in automated_roles(host, scope):
            try:
                ref = resolve(roles, host, role, scope)
            except ee_creds.CredentialError:
                continue
            if ref and ref not in seen:
                seen[ref] = (role, scope)
    return sorted(seen.values(), key=lambda p: (p[0], p[1] or ""))


# ------------------------------------------------- legacy identities.json


def _identities_file() -> Path:
    override = os.environ.get("IR_EE_IDENTITIES", "")
    if override:
        return Path(override)
    from .store import APP_NAME, app_data_dir

    return app_data_dir(APP_NAME) / "identities.json"


def load_identities() -> dict[str, dict[str, str]]:
    try:
        raw = json.loads(_identities_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, str]] = {}
    for host, roles in raw.items():
        if isinstance(host, str) and isinstance(roles, dict):
            out[host] = {
                str(k): str(v) for k, v in roles.items() if isinstance(v, str) and v
            }
    return out


def config_dir_for(host: str, role: str | None = None) -> str:
    """Legacy: the glab config dir for *role* on *host* from ``identities.json``.

    A role with no entry falls back to ``automation``, never to ``operator`` or
    ``merger``. No forge call uses it any more (they use :func:`credential_for`);
    it stays so the migration tests can compare the old answer with the new one.
    """
    roles = load_identities().get(host) or {}
    if not roles:
        return ""
    want = role or current_role()
    return roles.get(want) or roles.get(AUTOMATION, "")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:63] or "x"


def _unique(name: str, taken: dict[str, Any]) -> str:
    name = name[:63].rstrip("-")
    n = 2
    candidate = name
    while candidate in taken:
        suffix = f"-{n}"
        candidate = name[: 63 - len(suffix)].rstrip("-") + suffix
        n += 1
    return candidate


def roles_from_identities(ids: dict[str, dict[str, str]]) -> dict[str, Any]:
    """Convert ``identities.json`` into a ``roles.json`` document.

    One ``glab-config`` credential per distinct directory (per directory and host
    when a directory serves several hosts), one GitLab forge per host. Every role
    of the old file is kept, ``assistant`` included. Crew roles go into one binding per host, ``<forge>-migrated``, whose
    ``project`` is empty because the old file does not say which repository a crew
    works; reconcile replaces it with the real bindings.
    """
    out = ee_creds.empty_roles()
    # One credential per (directory, host): a directory used on two hosts holds
    # two tokens, and each credential names its host so neither is lost.
    ref_of: dict[tuple[str, str], str] = {}
    for d, host in sorted({(d, h) for h, roles in ids.items() for d in roles.values()}):
        ref = _unique("glab-" + _slug(Path(d).name), out["credentials"])
        out["credentials"][ref] = {"kind": "glab-config", "dir": d, "host": host}
        ref_of[(d, host)] = ref
    for host in sorted(ids):
        forge_id = _unique(_slug(host), out["forges"])
        forge_roles: dict[str, str] = {}
        crews: dict[str, str] = {}
        for role, d in sorted(ids[host].items()):
            if role.startswith("crew:"):
                crews[role[len("crew:"):]] = ref_of[(d, host)]
            else:
                forge_roles[role] = ref_of[(d, host)]
        out["forges"][forge_id] = {"kind": "gitlab", "host": host, "roles": forge_roles, "fallback": "none"}
        if crews:
            binding_id = _unique(forge_id[: 63 - len("-migrated")] + "-migrated", out["bindings"])
            out["bindings"][binding_id] = {"forge": forge_id, "project": "", "roles": {}, "crews": crews}
    return out


def migrate_identities() -> bool:
    """At startup: write ``roles.json`` from ``identities.json`` when only the old
    file exists. The old file is left in place. True when it converted."""
    try:
        target = ee_creds.roles_path()
        if target.exists():
            return False
        ids = load_identities()
        if not ids:
            return False
        doc = roles_from_identities(ids)
        ee_creds.save_roles(doc, target)
    except (OSError, ValueError) as exc:
        logger.warning("issue-radar-ee: could not convert identities.json into roles.json (%s)", exc)
        return False
    logger.info(
        "issue-radar-ee: converted %s into %s (%d credential(s), %d forge(s))",
        _identities_file(), target, len(doc["credentials"]), len(doc["forges"]),
    )
    return True

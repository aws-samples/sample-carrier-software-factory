"""Accounts the app creates for a repository on GitLab: what it would create
(``POST /accounts/plan``) and creating one (``POST /accounts/create``).
Contract: ``docs/modules/identities.md``, "Accounts the app creates".

Owner only and JSON only, through ``ee_setup_routes._handler`` like every setup
route; not an agent route.

Rules this module keeps:

* What is created is fixed here, per role (:data:`ROLE_TABLE`, :data:`CREW`):
  name, access level and scopes. A request names a binding and a role or a
  crew, nothing else.
* Accounts are created with the person's own token as it is stored today
  (the ``operator`` role), and only when that person already is Owner of the
  group (group access tokens) or Maintainer or Owner of the project (project
  access tokens). Nothing here asks for, or stores, a stronger token.
* ``plan`` reads; it creates and writes nothing.
* The person's token goes to the forge's own host only
  (``ee_creds.token(ref, for_host=host)``).
* A token GitLab creates goes from its answer straight into storage (Kiro
  Crew's vault for the merger, a 0600 file for the others) and is held to the
  forge's host. It is in no answer, log line, audit record or error. The
  forge's answer is read for the fields needed and never echoed.
* A token that was created and could not be stored or assigned is revoked
  again, and the answer says whether that worked.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import logging
import re
import threading
import urllib.error
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from . import (
    ee_account_record,
    ee_connect,
    ee_creds,
    ee_permissions,
    ee_repo_state,
    ee_steps,
    gitlab_client,
    identity,
)
from . import ee_setup_routes as setup
from . import ee_via
from .ee_forge_write import ForgeAnswer, ForgeWriteError, forge_write
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

#: GitLab access levels by the name the pages show (credential verify's table).
ACCESS = setup.GITLAB_ACCESS
#: What each role's account is: token name, access level, scopes. The level and
#: the scopes are the one permission table's (``ee_permissions``, #48), which the
#: setup page's texts are built from too; only the names are this module's.
#: shortcut: the merger is a Maintainer (GitLab Free / Community Edition). On
#: Premium / Ultimate a person can lower it to Developer and name it under
#: "Allowed to merge"; upgrade when the app reads the edition before creating.
def _account(name: str, role: str) -> tuple[str, int, tuple[str, ...]]:
    return name, ee_permissions.gitlab_level(role), tuple(ee_permissions.TABLE[role]["gitlab"]["scopes"])


ROLE_TABLE: dict[str, tuple[str, int, tuple[str, ...]]] = {
    identity.AUTOMATION: _account("ee-automation", identity.AUTOMATION),
    identity.TRIAGER: _account("ee-triager", identity.TRIAGER),
    identity.MERGER: _account("ee-merger", identity.MERGER),
}
#: A crew's account; ``{name}`` is the crew's name in lower case, other characters as ``-``.
CREW: tuple[str, int, tuple[str, ...]] = _account("ee-crew-{name}", ee_permissions.CREW)
#: GitLab's default and longest lifetime of an access token (a self-managed
#: 19.5 accepts today + 365 days and words its limit "must be before" that date).
LIFETIME_DAYS = 365
REASONS = ("not_maintainer", "plan_has_no_tokens", "tokens_disabled", "operator_not_a_person", "token_scope",
           "forge_unsupported", "unknown")
#: One create at a time on this gateway: two for one role must not both make a
#: token, and each reads the role store, calls the forge and writes the store.
_CREATE_LOCK = threading.Lock()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].rstrip("-") or "crew"


@dataclass
class _Plan:
    """The answer of ``plan`` and, for ``create``, where and as whom to create."""

    answer: dict[str, Any]
    roles: dict[str, Any]
    host: str = ""
    #: ``/api/v4/groups/<id>`` or ``/api/v4/projects/<id>``: where the tokens are made.
    target: str = ""
    headers: dict[str, str] = field(default_factory=dict, repr=False)  # carries the person's token


def _int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _get(host: str, url: str, headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    """``(status, JSON object)`` of a read with the person's token. A refusal
    (4xx) is its status with an empty object. A forge that does not answer, or
    answers 429, 5xx or a redirect, is an error: such an answer says nothing, so
    it must not read as "no" (or as "yes")."""
    try:
        status, _headers, raw = setup._http_get(url, headers)
    except urllib.error.HTTPError as exc:
        if exc.code == 429 or not 400 <= exc.code < 500:
            raise SetupError(502, "forge_error", f"{host} answered HTTP {exc.code}") from None
        return exc.code, {}
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        raise SetupError(502, "forge_error", f"cannot reach {host} ({type(exc).__name__})") from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        data = None
    return status, data if isinstance(data, dict) else {}


def _reaches(roles: dict[str, Any], host: str, ref: str, project: str) -> bool:
    """Whether the account *ref* works on *project*, from what credential verify
    last read about it (``token-scopes.json``). No forge call. Not known, or a
    person's token: true, so nothing is created over an account on a guess."""
    entry = ee_connect._read_scopes().get(ref)
    spec = roles["credentials"].get(ref) or {}
    if not isinstance(entry, dict) or entry.get("host") != host or entry.get("spec") != ee_creds._spec_hash(spec):
        return True
    scope, scoped_to = entry.get("scope"), str(entry.get("scoped_to") or "").casefold()
    if scope == "group" and scoped_to:
        return project.casefold().startswith(scoped_to + "/")
    if scope == "project" and scoped_to:
        return project.casefold() == scoped_to
    return True


def _current(roles: dict[str, Any], bid: str, role: str, crew_id: str | None = None) -> str | None:
    """The reference of the account the role (or the crew) has on binding *bid*,
    or ``None``: the repository's own account (set on its binding) whatever is
    kept about its reach, else the code host's account when that reaches this
    repository. An account set for the repository itself is never passed over on
    what a file remembers; whether it works is what credential verify says."""
    binding = roles["bindings"][bid]
    forge = roles["forges"].get(binding.get("forge")) or {}
    own = (binding.get("crews") or {}).get(crew_id) if crew_id else (binding.get("roles") or {}).get(role)
    if own or crew_id:
        return own if own in roles["credentials"] else None
    ref = (forge.get("roles") or {}).get(role)
    if ref and ref in roles["credentials"] and _reaches(roles, str(forge.get("host")), ref, str(binding.get("project"))):
        return ref
    return None


def _crew(roles: dict[str, Any], bid: str, crew_id: Any) -> dict[str, Any]:
    """The live crew *crew_id* of the binding's repository, as ``{id, name}``."""
    binding = roles["bindings"][bid]
    forge = roles["forges"].get(binding.get("forge")) or {}
    owner, _, repo = str(binding.get("project") or "").rpartition("/")
    crews = ee_repo_state._crews({"provider": forge.get("kind"), "host": forge.get("host"), "owner": owner, "repo": repo})
    found = next((c for c in crews if isinstance(crew_id, str) and c.get("id") == crew_id), None)
    if found is None:
        raise SetupError(404, "crew_not_found", "crew must be the id of a crew of this repository")
    return {"id": found["id"], "name": str(found.get("name") or found["id"])}


def _not_carried(roles: dict[str, Any], ref: str | None) -> bool:
    """*ref* is a `not-carried` placeholder: no account of this gateway (#388, #470)."""
    return bool(ref) and (roles["credentials"].get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED


def _row(roles: dict[str, Any], bid: str, role: str, crew: dict[str, Any] | None = None) -> dict[str, Any]:
    name, level, scopes = ROLE_TABLE[role] if crew is None else CREW
    current = _current(roles, bid, role, crew["id"] if crew else None)
    return {"role": role, **({"crew": crew} if crew else {}),
            "name": name.format(name=_slug(crew["name"])) if crew else name,
            "access": ACCESS[level], "scopes": list(scopes),
            # A `not-carried` placeholder holds no account here, so it is never "created and stored".
            "exists": current is not None and not _not_carried(roles, current)}


def _plan(bid: Any, crew_id: Any = None) -> _Plan:
    """Read, with the person's stored token, whether and where the accounts of
    binding *bid* (or of its crew *crew_id*) can be created. Creates nothing."""
    roles = setup._load()
    binding = roles["bindings"].get(bid) if isinstance(bid, str) else None
    if binding is None:
        raise SetupError(404, "binding_not_found", "binding must name a connected repository's binding")
    forge = roles["forges"].get(binding.get("forge")) or {}
    project = str(binding.get("project") or "")
    answer: dict[str, Any] = {"can_create": False, "accounts": []}
    plan = _Plan(answer, roles)

    def cannot(reason: str) -> _Plan:
        answer["reason"] = reason
        return plan

    if forge.get("kind") != "gitlab":
        return cannot("forge_unsupported")
    crew = _crew(roles, bid, crew_id) if crew_id is not None else None
    # #568: every row is this gateway's own, so all three are planned on any gateway.
    answer["accounts"] = ([_row(roles, bid, "crew", crew)] if crew
                          else [_row(roles, bid, role) for role in ee_repo_state.STEP_ROLES])
    try:
        host = plan.host = setup._forge_host_allowed(forge)
    except SetupError:
        return cannot("forge_unsupported")  # the address is not allowed on this gateway (any more)
    op = ee_repo_state._ref(roles, binding, identity.OPERATOR)
    if not op:
        return cannot("unknown")  # the person acts under this computer's own sign-in: no token is stored
    try:
        setup._check_sendable(op, roles, host)
        token = ee_creds.token(op, for_host=host)
    except (SetupError, ee_creds.CredentialError):
        return cannot("unknown")  # not on this gateway, unreadable, or not a token of this host
    if not re.fullmatch(r"[\x21-\x7e]+", token.value):
        # Not one token (a stored value with a line break). It is never sent: the
        # HTTP library would refuse it with an error that quotes it.
        return cannot("unknown")
    api, headers = ee_via.api_base(host), {"PRIVATE-TOKEN": token.value}

    status, user = _get(host, f"{api}/user", headers)
    if status in (401, 403):
        return cannot("unknown")  # the token is refused; the block's own account line says so
    if status != 200 or not _int(user.get("id")):
        raise SetupError(502, "forge_error", f"{host} answered HTTP {status} reading the account")
    if setup._gitlab_token_kind(user) != "pat":
        # An access token's bot cannot create access tokens (GitLab refuses it).
        return cannot("operator_not_a_person")
    # shortcut: a fine-grained personal token lists permissions, not scopes, and is
    # read as lacking `api` here; upgrade when GitLab's answer for one is known.
    _status, own = _get(host, f"{api}/personal_access_tokens/self", headers)
    if isinstance(own.get("scopes"), list) and "api" not in own["scopes"]:
        return cannot("token_scope")
    status, details = _get(host, f"{api}/projects/{quote(project, safe='')}", headers)
    if status != 200 or not _int(details.get("id")):
        if status in (401, 403, 404):
            return cannot("not_maintainer")  # the person does not see the project
        raise SetupError(502, "forge_error", f"{host} answered HTTP {status} reading {project}")
    level = gitlab_client._access_level(details)
    namespace = details.get("namespace") if isinstance(details.get("namespace"), dict) else {}
    in_group = namespace.get("kind") == "group" and _int(namespace.get("id"))
    owns_group = False
    if in_group and crew is None:
        # The group that directly holds the repository, never a parent of it.
        # members/all counts a role inherited from a parent group. Not a member: 404.
        _status, member = _get(host, f"{api}/groups/{namespace['id']}/members/all/{user['id']}", headers)
        owns_group = _int(member.get("access_level")) and member["access_level"] >= 50
    # Who the person is here and with which role, also when that role is too low
    # to create (the page says "You are a Developer of ..."): the real role in
    # the project, or Owner of the group. `access` is null for no role at all.
    answer["as"] = {"login": user.get("username"), "access": ACCESS.get(50 if owns_group else level)}
    if owns_group:
        scope, plan.target = "group", f"/api/v4/groups/{namespace['id']}"
        scoped_to = str(namespace.get("full_path") or "")
    elif level >= 40:
        # A crew's account is always a project access token: it works in one repository.
        scope, plan.target = "project", f"/api/v4/projects/{details['id']}"
        scoped_to = str(details.get("path_with_namespace") or project)
    else:
        return cannot("not_maintainer")
    root = quote(str(namespace.get("full_path") or "").split("/")[0], safe="")
    if host == "gitlab.com" and root:
        # GitLab.com: access tokens need Premium or Ultimate. A trial has no group
        # tokens and one project token, fewer than a repository needs, so it is
        # refused as well. Read from the documentation, not tried live.
        # shortcut: a person who is not shown the plan (GitLab may show it to the
        # group's Owners only) is not refused here; create then is, with `unknown`.
        _status, top = _get(host, f"{api}/namespaces/{root}", headers)
        if top.get("plan") == "free" or top.get("trial") is True:
            return cannot("plan_has_no_tokens")
    if in_group and root:
        # shortcut: the group setting "Users can create group access tokens and
        # project access tokens in this group" has no documented REST field; this
        # is its name in GitLab's own settings. Tried live on a self-managed
        # Community Edition 19.5 (2026-11-11): the field is not sent, a write of it
        # over REST is accepted and ignored, and tokens are still created, so the
        # switch cannot be read there. Not tried on Enterprise Edition or
        # GitLab.com; a GitLab that does not send the field is found out when
        # create is refused (`unknown`, with GitLab's sentence).
        _status, top = _get(host, f"{api}/groups/{root}", headers)
        if top.get("resource_access_token_creation_allowed") is False:
            return cannot("tokens_disabled")
    expires = datetime.fromtimestamp(setup._now(), tz=timezone.utc).date() + timedelta(days=LIFETIME_DAYS)
    answer.update(can_create=True, scope=scope, scoped_to=scoped_to, expires_at=expires.isoformat())
    plan.headers = headers
    return plan


def accounts_plan(body: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/plan`` ``{binding, crew?: id}``: what "create the accounts
    for me" would create on this repository (or for one crew of it), or why it
    cannot (``reason``, one of :data:`REASONS`). It creates nothing."""
    setup._only(body, ("binding", "crew"))
    return _plan(body.get("binding"), body.get("crew")).answer


# ------------------------------------------------------------------ create


def _refused(reason: str, message: str, detail: str | None = None) -> SetupError:
    return SetupError(409, "account_create_refused", message,
                      extra={"reason": reason, **({"detail": detail} if detail else {})})


#: What a sentence of the forge must not contain to be shown: a token or key
#: prefix in any letter case, a JWT, a bearer credential, markup, or any long
#: unbroken run of token characters (a token without a known prefix).
_NOT_A_SENTENCE = re.compile(
    r"gl[a-z]{2,8}-|gh[a-z]_|github_pat_|-----BEGIN|eyJ|bearer\s|[<>]|[A-Za-z0-9_\-+/=.]{20,}", re.IGNORECASE)


def _said(value: Any, depth: int = 0) -> list[str]:
    """The strings of a forge's ``message``: the text itself, or for GitLab's
    ``{field: [sentence, ...]}`` form each field name before its sentences."""
    if isinstance(value, str):
        return [value]
    if depth < 2 and isinstance(value, list):
        return [s for item in value[:10] for s in _said(item, depth + 1)]
    if depth < 2 and isinstance(value, dict):
        return [s for key, item in list(value.items())[:10] for s in (str(key), *_said(item, depth + 1))]
    return []


def _forge_sentence(answer: ForgeAnswer, plan: _Plan) -> str | None:
    """What the forge itself said in a refusal that created nothing, for the
    page's "Details": the ``message`` (or ``error_description``) of its JSON
    answer as one line of plain text, at most 300 characters. The page shows
    it as text.

    ``None`` unless every check passes on the WHOLE text, before it is cut:
    nothing shaped like a token or a key (:data:`_NOT_A_SENTENCE`), not the
    person's token even split by blanks, no markup, only printable characters.
    When in doubt nothing is shown: the page then has the status only."""
    doc = answer.json()
    if not isinstance(doc, dict):
        return None
    said = " ".join(" ".join(_said(doc.get("message") or doc.get("error_description"))).split())
    secret = plan.headers.get("PRIVATE-TOKEN", "")
    if not said or not said.isprintable() or _NOT_A_SENTENCE.search(said):
        return None
    if secret and secret in said.replace(" ", ""):
        return None
    return said[:300]


def _shorter_limit(answer: ForgeAnswer, asked: str) -> str | None:
    """The last day GitLab allows, when its refusal of *asked* names an earlier
    date than that, else ``None``. The refusal's text is searched, never kept."""
    text = answer.text()
    if "expir" not in text.lower():
        return None
    today = datetime.fromtimestamp(setup._now(), tz=timezone.utc).date()
    days = []
    for found in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text):
        if found == asked:
            continue  # the refusal quoting what was asked is not a limit
        with contextlib.suppress(ValueError):
            # "must be before <date>": the day before it is allowed for certain.
            days.append(datetime.strptime(found, "%Y-%m-%d").date() - timedelta(days=1))
    days = [d for d in days if today < d and d.isoformat() < asked]
    return min(days).isoformat() if days else None  # of several dates the earliest: never longer than allowed


def _make_token(plan: _Plan, name: str, level: int, scopes: tuple[str, ...]) -> tuple[int, str, str]:
    """Create the access token on the forge: ``(its ID there, its value, when it
    expires)``. On any refusal nothing was created."""
    host, expires = plan.host, str(plan.answer["expires_at"])
    for last in (False, True):
        payload = {"name": name, "scopes": list(scopes), "access_level": level, "expires_at": expires}
        try:
            answer = forge_write("POST", host, f"{plan.target}/access_tokens", plan.headers, payload)
        except ForgeWriteError as exc:
            if exc.kind == "redirect":  # the forge answered, with a redirect that is not followed: it made nothing
                raise SetupError(502, "forge_error", f"{exc}; {name} was not created", extra={"made": "no"}) from None
            # No answer: whether the forge made the token is not known, and the app
            # does not look for it by name (it could find one a person pasted).
            raise SetupError(502, "forge_error", f"{exc}. Nothing was stored here. If {host} did create {name}, "
                             "revoke it there under Settings → Access tokens", extra={"made": "unknown"}) from None
        if answer.ok:
            break
        shorter = None if last or answer.status != 400 else _shorter_limit(answer, expires)
        if shorter is None:
            if answer.status == 401:
                raise SetupError(400, "credential_rejected", f"{host} refused your access token (HTTP 401)")
            if answer.status >= 500:
                # An error of the forge (or of a proxy in front of it), not a
                # refusal: it does not say whether the token was made.
                raise SetupError(502, "forge_error", f"{host} answered HTTP {answer.status}. Nothing was stored "
                                 f"here. If {host} did create {name}, revoke it there under Settings → Access tokens",
                                 extra={"made": "unknown"})
            doc = answer.json()
            scope = isinstance(doc, dict) and doc.get("error") == "insufficient_scope"
            # Any refusal this code has no name for sends the person to the paste
            # fields (`unknown`), with the forge's own sentence for "Details".
            # Seen live (19.5): a person GitLab does not let create answers HTTP 400,
            # "User does not have permission to create group access token" (or
            # "project access token"). That is GitLab's one sentence for a role that
            # is too low and, as far as is known, for a group or a plan that does
            # not allow tokens; the plan above read the role as high enough, so it
            # is not named `not_maintainer` here.
            raise _refused("token_scope" if scope else "unknown",
                           f"{host} refused to create {name} (HTTP {answer.status})",
                           None if scope else _forge_sentence(answer, plan))
        expires = shorter  # the forge allows a shorter life only: once more with its limit
    doc = answer.json()
    doc = doc if isinstance(doc, dict) else {}
    token_id, value = doc.get("id"), doc.get("token")
    if not _int(token_id) or not isinstance(value, str) or not re.fullmatch(r"[\x21-\x7e]+", value):
        # Created, but with no ID or with a value that is not one token (a line
        # break in it would later be quoted by the HTTP library's error): nothing
        # to store. Revoke it when its ID is known.
        exc = _not_stored(name, host, _int(token_id) and _revoke(plan, token_id))
        exc.token_id = int(token_id) if _int(token_id) else None  # for a caller that names the token by its ID
        raise exc
    told = doc.get("expires_at")
    return token_id, value, told if isinstance(told, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", told) else expires


def _revoke(plan: _Plan, token_id: int) -> bool:
    """Revoke the token just created, with the person's token. True when the forge confirmed it."""
    try:
        return forge_write("DELETE", plan.host, f"{plan.target}/access_tokens/{int(token_id)}", plan.headers).ok
    except ForgeWriteError:
        return False


def _not_stored(name: str, host: str, revoked: bool) -> SetupError:
    # After a revoke GitLab still lists the token, as inactive, and keeps its bot
    # user for a while (seen live, 19.5): no working token is left, not "nothing".
    left = (f"It was revoked again, so no working token is left on {host}." if revoked else
            f"It could not be revoked either: delete the token {name} on {host} under Settings → Access tokens.")
    return SetupError(500, "account_not_stored", f"{name} was created on {host} but could not be stored here. {left}",
                      extra={"revoked": revoked})


def _place(plan: _Plan, bid: str, role: str, current: str | None) -> str:
    """Where a role's new account is assigned: ``binding`` (this repository) or
    ``forge`` (every repository of the code host that has no account of its own).

    On the forge only a group token, and only while every repository connected on
    this code host is in that group; another repository would otherwise be given
    an account that cannot reach it, in place of "no account yet". A project
    token always belongs to its one repository. A repository that has its own
    account for the role, or whose code host has another one, keeps both."""
    roles = plan.roles
    binding = roles["bindings"][bid]
    fid = binding.get("forge")
    on_forge = ((roles["forges"].get(fid) or {}).get("roles") or {}).get(role)
    if (binding.get("roles") or {}).get(role) or on_forge not in (None, current):
        return "binding"
    return "forge" if _covers(plan, roles, fid) else "binding"


def _covers(plan: _Plan, roles: dict[str, Any], fid: Any) -> bool:
    """Whether the planned token is a group token and every repository connected
    on forge *fid* (in the store *roles*) is in its group."""
    group = str(plan.answer.get("scoped_to") or "").casefold() + "/"
    return plan.answer.get("scope") == "group" and all(
        str(b.get("project") or "").casefold().startswith(group)
        for b in roles["bindings"].values() if b.get("forge") == fid)


def _holder(roles: dict[str, Any], bid: str, role: str, crew_id: str | None, place: str) -> tuple[dict[str, Any], str]:
    """``(the map that names the account, its key)``: the binding's crews, the
    binding's roles or the forge's roles."""
    binding = roles["bindings"][bid]
    if crew_id:
        return binding.setdefault("crews", {}), crew_id
    if place == "binding":
        return binding.setdefault("roles", {}), role
    return roles["forges"][binding["forge"]].setdefault("roles", {}), role


def _assign(plan: _Plan, bid: str, role: str, crew_id: str | None, ref: str, place: str, expect: str | None,
            *, dry_run: bool = False, start_off: bool = False) -> None:
    """Point the role (or the crew) at *ref* in one read-check-write of the role
    store, if nothing changed since the create began: the role still names
    *expect*, and an account for the forge still covers every repository there.
    A change made meanwhile by the setup page is not overwritten.

    With *dry_run* nothing is written and *ref* need not exist yet: the checks a
    save would make (a crew mapped twice on the host, an account of another
    host, ...) run before anything is created on the forge."""
    host = plan.host

    def change(roles: dict[str, Any]) -> None:
        holder, key = _holder(roles, bid, role, crew_id, place)
        moved = place == "forge" and not crew_id and not _covers(plan, roles, roles["bindings"][bid].get("forge"))
        if holder.get(key) != expect or moved or (dry_run and ref in roles["credentials"]):
            raise SetupError(409, "config_invalid", "the accounts of this repository changed meanwhile; try again")
        if dry_run:
            roles["credentials"][ref] = {"kind": "file", "path": str(setup._own_file(ref))}
        if start_off and not crew_id and role in (identity.MERGER, identity.TRIAGER):
            # #517, #568: a merger or a triager made from its row starts with this
            # repository's switch off; a person turns it on in the Merging and triage block.
            roles["bindings"][bid]["merger_off" if role == identity.MERGER else "triager_off"] = True
        if role == identity.MERGER and not crew_id:
            # Creating a merger never starts merging. On GitLab the old sweep takes a
            # binding as soon as it has a merger account and named people, so every
            # repository the new account will serve (this one, or every one of the
            # code host that has no merger of its own) whose merging switch was
            # never written gets it written down as it is now, before the account
            # is set, as the approvers route does. A repository merges now only
            # if it had a merger account: one with a merger step and no account
            # is written off too, or its step would start with the new account.
            fid, steps = roles["bindings"][bid].get("forge"), ee_repo_state._steps()
            if steps is None:
                # Whether a repository merges now cannot be told, so its switch
                # cannot be written down as it is (the approvers route refuses too).
                raise SetupError(409, "config_invalid", f"{ee_steps.steps_path().name} cannot be read; fix it first")
            for other, entry in roles["bindings"].items():
                served = other == bid or (place == "forge" and entry.get("forge") == fid
                                          and not (entry.get("roles") or {}).get(identity.MERGER))
                if served and entry.get("merger_off") is None:
                    had_merger = bool(ee_repo_state._ref(roles, entry, identity.MERGER))
                    entry["merger_off"] = not (had_merger and ee_repo_state.merging_on(roles, steps, other))
        if role == identity.AUTOMATION and place == "forge" and not crew_id:
            # A merger that was also the automation account merged nothing; with an
            # automation account of its own the code host gains a working merger.
            fid = roles["bindings"][bid].get("forge")
            forge = roles["forges"].get(fid) or {}
            setup.write_switches_for_forge_merger(roles, fid, {**forge, "roles": {**(forge.get("roles") or {}), role: ref}})
        holder[key] = ref
        # The rules of PUT /forges and PUT /bindings: no account of another host,
        # no secret that is not a forge account. The token itself is read (may it
        # go to this host?) only once it exists.
        setup._check_refs_host(roles, {ref}, host)
        if dry_run:
            setup._not_a_forge_token(ref, roles)
        else:
            setup._check_refs_sendable(roles, {ref}, host)

    setup._mutate(change, dry_run=dry_run)


def _drop(ref: str, vault: str | None, value: str) -> None:
    """Remove what a failed create wrote here, and only that: the credential *ref*
    when the secret behind it is the token this call created (whatever names it,
    its file, what is recorded about it), the vault entry when it holds that
    token, and the token's hold on the host. A credential or a vault entry that
    somebody else made under the same name meanwhile holds another value and is
    left alone. Best effort, step by step: one step failing does not stop the others."""
    def change(roles: dict[str, Any]) -> dict[str, Any] | None:
        try:
            ours = ee_creds._token(ref, roles, 300, depth=0).value == value
        except ee_creds.CredentialError:
            ours = False  # not stored, or not readable: nothing of this call's is behind it
        if not ours:
            return None
        for entry in (*roles["forges"].values(), *roles["bindings"].values()):
            for field_name in ("roles", "crews"):
                for key in [k for k, r in (entry.get(field_name) or {}).items() if r == ref]:
                    del entry[field_name][key]
        return roles["credentials"].pop(ref)

    def forget(roles: dict[str, Any], spec: dict[str, Any] | None) -> None:
        if spec is not None:
            setup._drop_own_file(roles, ref, spec)
            setup._forget_login(ref)

    def vault_entry() -> None:
        from kiro_crew.config.paths import config_dir
        from kiro_crew.secrets import SecretVault

        held = SecretVault(config_dir()).get(str(vault))
        if held is not None and held.reveal() == value:
            ee_connect._drop_vault_entry(setup._load(), str(vault))  # unless a credential names it

    steps = [lambda: setup._mutate(change, after=forget), lambda: ee_creds.hold(value, None)]
    if vault:
        steps.append(vault_entry)
    for step in steps:
        try:
            step()
        except Exception as exc:  # noqa: BLE001
            logger.error("issue-radar-ee: a failed account create left a part of %s behind (%s)", ref, type(exc).__name__)


def _answer(ref: str, role: str, crew: dict[str, Any] | None, name: str, who: dict[str, Any],
            kind: str, scoped_to: Any, expires: Any) -> dict[str, Any]:
    return {"ref": ref, "role": role, **({"crew": crew} if crew else {}), "login": who.get("login"), "name": name,
            "kind": who.get("kind") or kind, "scoped_to": scoped_to, "expires_at": who.get("expires_at") or expires}


def _create(bid: Any, role: str, crew_id: str | None, replace: bool, start_off: bool = False) -> dict[str, Any]:
    plan = _plan(bid, crew_id)
    roles = plan.roles
    binding = roles["bindings"][bid]
    fid, forge = binding["forge"], roles["forges"].get(binding["forge"]) or {}
    if forge.get("kind") != "gitlab":
        raise _refused("forge_unsupported", "accounts are created for GitLab repositories here")
    row = (plan.answer["accounts"][0] if crew_id
           else next((a for a in plan.answer["accounts"] if a["role"] == role), None))
    # #517 (the owner, 2026-11-29): a role the plan did not list is created here too when
    # asked; it gets this repository's own account and starts off.
    here_only = row is None
    if here_only:
        row = _row(roles, bid, role)
        start_off = True
    crew = row.get("crew")
    name, level, scopes = (row["name"], *CREW[1:]) if crew_id else ROLE_TABLE[role]
    current = _current(roles, bid, role, crew_id)
    if _not_carried(roles, current):
        current = None  # a placeholder of an added gateway: no account here to check or keep
    if current:
        try:
            who = setup.verify_credential(current, {"forge": fid})
        except (SetupError, ee_creds.CredentialError) as exc:
            # Not working. Only a refused or unreadable account is replaced, and
            # only when asked; a forge that is down says nothing about the account.
            if not replace or getattr(exc, "code", "") == "forge_error":
                raise
        except Exception as exc:  # noqa: BLE001
            # For example the HTTP library refusing a stored value with a line
            # break in it: its error quotes the value, so only its type goes on.
            if not replace:
                raise SetupError(400, "credential_unreadable",
                                 f"{current} could not be checked ({type(exc).__name__}); replace it") from None
        else:
            # Already there and working: answered as it is, nothing new is made.
            kept = ee_connect._read_scopes().get(current) or {}
            return _answer(current, role, crew, str(who.get("name") or name), who, "unknown",
                           kept.get("scoped_to"), None)
    if not plan.answer["can_create"]:
        raise _refused(plan.answer["reason"], f"{name} cannot be created with your access token "
                       f"({plan.answer['reason']}); create it on GitLab and paste its token")
    merger = role == identity.MERGER
    if merger and not ee_connect._has_vault():
        # The merger's token must be where no crew can read it; a file is not.
        # Not a refusal of the forge: nothing was asked of it. The code is the one
        # the vault store itself answers without a vault.
        raise SetupError(409, "credential_unreadable", "this Kiro Crew has no secrets vault to keep the merger's "
                         "token in, so the merger is not created here; create its token on GitLab and paste it")
    # A merger or a triager made switched off ("Create" in a row, #517) belongs to this
    # repository alone: on the code host it would serve every sibling repository there,
    # whose switch nobody turned off (review of !548, round 4).
    place = "binding" if crew or here_only or start_off else _place(plan, bid, role, current)
    base = f"{bid}-crew-{_slug(crew['name'])}" if crew else f"{fid if place == 'forge' else bid}-{role}"
    ref, vault = ee_connect.fresh_ref(base, roles, vault=merger)
    # What the role names now, where the new account will be set: nothing, or the
    # account being replaced (it did not sign in, and replace was asked).
    expect = _holder(roles, bid, role, crew_id, place)[0].get(crew_id or role)
    # Everything a save would refuse is refused now, before GitLab makes a token.
    _assign(plan, bid, role, crew_id, ref, place, expect, dry_run=True, start_off=start_off)

    token_id, value, expires = _make_token(plan, name, level, scopes)
    try:
        # From the forge's answer straight into storage; "forge" holds it to the
        # forge's host, as a typed secret is (so it works on a host allowed from
        # the setup page too). new_only: a credential or a vault entry somebody
        # made under this name during the forge call is theirs and is not written over.
        setup.store_secret(ref, {"value": value, "forge": fid, **({"vault": vault} if vault else {})}, new_only=True)
        # After the store: storing a secret drops what was recorded for the name.
        ee_account_record.record_created(ref, created_by="app", token_id=token_id)
        _assign(plan, bid, role, crew_id, ref, place, expect, start_off=start_off)
    except Exception as exc:  # noqa: BLE001 - whatever failed, the token must not stay alive unused
        revoked = _revoke(plan, token_id)
        _drop(ref, vault, value)
        # The type only: no text of a failure in the middle of handling a secret.
        logger.error("issue-radar-ee: %s was created on %s but not stored (%s); revoked again: %s",
                     name, plan.host, type(exc).__name__, revoked)
        raise _not_stored(name, plan.host, revoked) from None
    if expect and expect != ref:
        # The account this one replaced (it did not sign in): gone here when
        # nothing else names it. Its token on the forge is left to the person.
        spec = roles["credentials"].get(expect) or {}
        try:
            setup.delete_credential(expect)
            if spec.get("kind") == "crew-vault" and spec.get("name") == ee_connect._vault_name(expect):
                ee_connect._drop_vault_entry(setup._load(), ee_connect._vault_name(expect))
        except SetupError:
            pass  # still used elsewhere
        except Exception as exc:  # noqa: BLE001
            logger.warning("issue-radar-ee: could not remove the replaced credential %s (%s)", expect, type(exc).__name__)
    try:
        who = setup.verify_credential(ref, {"forge": fid})
    except Exception as exc:  # noqa: BLE001 - created, stored and assigned: the answer stands
        # The access check will say what is wrong. The type only, as above.
        logger.warning("issue-radar-ee: %s was created but its first check failed (%s)", ref, type(exc).__name__)
        who = {}
    return _answer(ref, role, crew, name, who, f"{plan.answer['scope']}-token", plan.answer["scoped_to"], expires)


def accounts_create(body: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/create`` ``{binding, role}`` or ``{binding, crew: id}``,
    with ``replace: true`` for a role whose account stopped working: create ONE
    access token on GitLab with the person's stored token, store it, assign it
    and verify it. The answer names the account; it never carries the token."""
    setup._only(body, ("binding", "role", "crew", "replace"))
    role, crew_id, replace = body.get("role"), body.get("crew"), body.get("replace", False)
    if (role is None) == (crew_id is None):
        raise SetupError(400, "bad_request", "name one account: role or crew")
    if role is not None and (not isinstance(role, str) or role not in ROLE_TABLE):
        raise SetupError(400, "bad_request", f"role must be one of {', '.join(ROLE_TABLE)}")
    if crew_id is not None and not (isinstance(crew_id, str) and setup.CREW_ID_RE.match(crew_id)):
        raise SetupError(404, "crew_not_found", "crew must be the id of a crew of this repository")
    if not isinstance(replace, bool):
        raise SetupError(400, "bad_request", "replace must be true or false")
    with _CREATE_LOCK:
        try:
            return _create(body.get("binding"), role or "crew", crew_id, replace)
        except SetupError as exc:
            if exc.code == "forge_error":
                # `made` tells the page whether it is KNOWN that nothing was made on
                # the forge: "no" (a read failed before any write, or the forge
                # answered without making it) or "unknown" (the create got no answer).
                exc.extra = {"made": "no", **(getattr(exc, "extra", None) or {})}
            raise


def create_here(bid: Any, role: str) -> dict[str, Any]:
    """#517, "Create" in a row of the "Merging and triage" block: ONE new account for
    *role* (``merger``, ``triager`` or ``automation``) of binding *bid* on this gateway,
    a first gateway or an added one, made as ``POST /accounts/create`` makes it. A
    merger or a triager starts with this repository's switch off."""
    if role not in ROLE_TABLE:
        raise SetupError(404, "role_not_found", f"role must be one of {', '.join(ROLE_TABLE)}")
    with _CREATE_LOCK:
        try:
            return _create(bid, role, None, False, start_off=role in (identity.MERGER, identity.TRIAGER))
        except SetupError as exc:
            if exc.code == "forge_error":
                exc.extra = {"made": "no", **(getattr(exc, "extra", None) or {})}
            raise


def rotatable(roles: dict[str, Any], ref: str, role: str) -> str | None:
    """Why the token behind *ref* cannot be rotated in place, or ``None``. Only a secret
    the app stores itself, in its own place for *ref* (its own file, or its own vault
    entry), and that only *role* uses: GitLab revokes the old token at once, so a copy of
    it anywhere else here would stop working without being replaced."""
    spec = roles["credentials"].get(ref) or {}
    kind = spec.get("kind")
    if kind == "file":
        own = spec.get("path") == str(setup._own_file(ref)) and not spec.get("key")
    elif kind == "crew-vault":
        own = isinstance(spec.get("name"), str) and spec["name"].startswith("IR_EE_")
    else:
        own = False
    if not own:
        return f"{ref} is not kept by the app in its own place ({kind}): replace its token where it is kept"
    users = setup._users(roles, ref)
    if not users or not all(u.endswith(f": {role}") and u.startswith(("forge ", "binding ")) for u in users):
        return f"{ref} is used by more than the {role} ({', '.join(users) or 'nothing'}): replace its token instead"
    return None


def rotate_in_place(ref: str, fid: str, role: str) -> str:
    """#517, "Rotate": a new token for the GitLab account behind *ref*, made by the
    token itself (``POST /personal_access_tokens/self/rotate``: GitLab revokes the old
    one at once), stored under the same reference. Answers when the new one expires.
    The token is in no answer, log line or error."""
    roles = setup._load()
    spec = roles["credentials"].get(ref) or {}
    why = rotatable(roles, ref, role)
    if why:
        raise SetupError(409, "credential_not_stored_here", why)
    forge = roles["forges"].get(fid) or {}
    host = setup._forge_host_allowed(forge)
    setup._check_sendable(ref, roles, host)
    old = ee_creds.token(ref, for_host=host).value
    if not re.fullmatch(r"[\x21-\x7e]+", old):
        raise SetupError(400, "credential_unreadable", f"{ref} is not one token; replace it")
    plan = _Plan({"expires_at": (datetime.fromtimestamp(setup._now(), tz=timezone.utc).date()
                                 + timedelta(days=LIFETIME_DAYS)).isoformat()}, roles, host=host,
                 headers={"PRIVATE-TOKEN": old})
    expires = str(plan.answer["expires_at"])
    for last in (False, True):
        try:
            answer = forge_write("POST", host, "/api/v4/personal_access_tokens/self/rotate", plan.headers,
                                 {"expires_at": expires})
        except ForgeWriteError as exc:
            raise SetupError(502, "forge_error", f"{exc}; whether {host} rotated the token is not known. "
                             "Press Rotate again; if the old token stopped working, create a new account",
                             extra={"made": "unknown"}) from None
        if answer.ok:
            break
        if answer.status >= 500:
            # A code host (or its proxy) that fails may have rotated the token before it did.
            raise SetupError(502, "forge_error", f"{host} answered HTTP {answer.status}; whether it rotated the "
                             "token is not known. Press Rotate again; if the old token stopped working, "
                             "create a new account", extra={"made": "unknown"})
        shorter = None if last or answer.status != 400 else _shorter_limit(answer, expires)
        if shorter is None:
            if answer.status == 401:
                raise SetupError(400, "credential_rejected", f"{host} refused the token (HTTP 401); paste a new one")
            if answer.status == 403:
                raise _refused("token_scope", f"{host} does not let this token rotate itself (HTTP 403): "
                               "it needs the api scope; paste a new token instead")
            raise _refused("unknown", f"{host} refused to rotate the token (HTTP {answer.status})",
                           _forge_sentence(answer, plan))
        expires = shorter
    doc = answer.json()
    doc = doc if isinstance(doc, dict) else {}
    value, token_id = doc.get("token"), doc.get("id")
    if not isinstance(value, str) or not re.fullmatch(r"[\x21-\x7e]+", value):
        raise SetupError(500, "account_not_stored", f"{host} rotated the token of {ref} but sent no usable new one: "
                         "the old token no longer works; create a new account for the role")
    kept = ee_account_record.get(ref)
    vault = spec.get("name") if spec.get("kind") == "crew-vault" else None
    vault = vault if isinstance(vault, str) and vault.startswith("IR_EE_") else (
        ee_connect._vault_name(ref) if spec.get("kind") == "crew-vault" else None)
    try:
        setup.store_secret(ref, {"value": value, "forge": fid, **({"vault": vault} if vault else {})})
    except Exception as exc:  # noqa: BLE001 - the type only: no text of a failure while handling a secret
        logger.error("issue-radar-ee: %s was rotated on %s but the new token could not be stored (%s)",
                     ref, host, type(exc).__name__)
        raise SetupError(500, "account_not_stored", f"the token of {ref} was rotated on {host} but could not be "
                         "stored here: the old token no longer works; create a new account for the role") from None
    with contextlib.suppress(Exception):
        # Storing a secret drops what was recorded about the one before; who made it stays.
        if kept.get("created_by"):
            ee_account_record.record_created(ref, created_by=str(kept["created_by"]),
                                             token_id=token_id if _int(token_id) else None)
    told = doc.get("expires_at")
    try:
        setup.verify_credential(ref, {"forge": fid})
    except Exception as exc:  # noqa: BLE001 - rotated and stored: the answer stands
        logger.warning("issue-radar-ee: %s was rotated but its first check failed (%s)", ref, type(exc).__name__)
    return told if isinstance(told, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", told) else expires


ROUTES = (
    ("POST", "/accounts/plan", "accounts_plan", accounts_plan, (), True),
    ("POST", "/accounts/create", "accounts_create", accounts_create, (), True),
)

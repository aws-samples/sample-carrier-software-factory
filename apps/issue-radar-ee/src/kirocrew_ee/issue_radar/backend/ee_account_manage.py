"""What a person does to an account from the Accounts page: renew it (``POST
/accounts/{ref}/renew``). Contract: ``docs/modules/identities.md``, "Renewing
and removing an account".

Owner only and JSON only, through ``ee_setup_routes._handler`` like every setup
route; not an agent route. Nothing here runs on a timer: a renewal happens on
the person's click only.

Rules this module keeps:

* Only an account the app created on GitLab is renewed (the account record says
  so and holds GitLab's ID of its token). The person's own token, a GitHub App
  and a token the person pasted are never touched on the forge.
* A renewal never leaves the role without a working token. A NEW token is
  created with the person's stored token, with the same fixed name, access
  level and scopes (``ee_account_create``'s table); it replaces the old one in
  storage; only then is the old one revoked. GitLab's own "rotate" call revokes
  the old token first, so it is not used.
* The new token goes from GitLab's answer straight into the place the old one
  is kept (the vault for the merger, the 0600 file otherwise) and is in no
  answer, log line, audit record or error.
* Every answer says what is known about the forge: ``made`` on a
  ``forge_error``, ``revoked`` on ``account_not_stored``, ``old_revoked`` on
  success.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from . import ee_account_create as create
from . import ee_account_record, ee_accounts, ee_creds, ee_repo_state, ee_via, identity
from . import ee_setup_routes as setup
from .ee_forge_write import ForgeWriteError, forge_write
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)


def _unsupported(message: str) -> SetupError:
    return SetupError(409, "renew_unsupported", message)


def _account(ref: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[dict[str, Any]], str | None]:
    """``(roles, credential, account record, where it is used, its forge id)`` of
    account *ref*. The forge is the one that names it, else the one of the host it
    was last used or checked on."""
    setup._check_id(ref, "ref")
    roles = setup._load()
    spec = roles["credentials"].get(ref)
    if spec is None or ref in ee_accounts._not_accounts(roles):
        raise SetupError(404, "credential_not_found", "ref must name an account in GET /accounts")
    entry = ee_account_record.get(ref)
    uses = sorted(ee_accounts._uses(roles).get(ref, []), key=lambda u: ee_accounts._ORDER[u["role"]])
    if uses:
        return roles, spec, entry, uses, uses[0]["forge"]
    check = entry.get("check") if isinstance(entry.get("check"), dict) else {}
    use = entry.get("use") if isinstance(entry.get("use"), dict) else {}
    host = check.get("host") or use.get("host")
    fid = next((f for f, forge in sorted(roles["forges"].items()) if host and forge.get("host") == host), None)
    return roles, spec, entry, uses, fid


def _persons_headers(roles: dict[str, Any], forge: dict[str, Any], uses: list[dict[str, Any]], host: str) -> dict[str, str]:
    """The header that carries the person's stored token for *host*, or ``{}``
    when there is none that may be sent there. Read with the host hold."""
    binding = next((roles["bindings"].get(u.get("binding")) for u in uses if u.get("binding")), None)
    op = ee_repo_state._ref(roles, binding or {"forge": None}, identity.OPERATOR) if binding else None
    op = op or (forge.get("roles") or {}).get(identity.OPERATOR)
    if not op:
        return {}
    try:
        setup._check_sendable(op, roles, host)
        value = ee_creds.token(op, for_host=host).value
    except (SetupError, ee_creds.CredentialError):
        return {}
    # A value with a line break would be quoted by the HTTP library's error: never sent.
    return {"PRIVATE-TOKEN": value} if re.fullmatch(r"[\x21-\x7e]+", value) else {}


def _target(entry: dict[str, Any], login: Any = None) -> str | None:
    """``/api/v4/groups/<id>`` or ``/api/v4/projects/<id>``: where the account's
    token lives on GitLab. The ID is in the bot's login (``group_7_bot_…``),
    which survives a rename: *login* when the caller just read it, else the one
    of the last check; else the path that check read. ``None`` when none is known."""
    check = entry.get("check") if isinstance(entry.get("check"), dict) else {}
    bot = re.match(r"(group|project)_(\d+)_bot", str(login or check.get("login") or ""))
    if bot:
        return f"/api/v4/{bot.group(1)}s/{bot.group(2)}"
    scope, where = check.get("scope"), check.get("scoped_to")
    if scope not in ("group", "project") or not isinstance(where, str) or not where:
        return None
    return f"/api/v4/{scope}s/{quote(where, safe='')}"


def _stored_is(ref: str, value: str) -> bool | None:
    """Whether the secret behind *ref* is *value* now; ``None`` when it cannot be read."""
    try:
        return ee_creds.token(ref).value == value
    except Exception:  # noqa: BLE001 - unreadable is "not known", whatever the reason
        return None


def _token_list(host: str, url: str, headers: dict[str, str]) -> tuple[list[Any], bool] | None:
    """``(a JSON list read from the forge, whether it says another page follows)``,
    or ``None`` when it did not give a list."""
    try:
        status, answered, raw = setup._http_get(url, headers)
        data = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001 - whatever failed, the list is not known; the error text is not used
        return None
    if status != 200 or not isinstance(data, list):
        return None
    return data, bool(str((answered or {}).get("x-next-page") or "").strip())


def _held_tokens_ids(roles: dict[str, Any], host: str) -> set[int] | None:
    """GitLab's IDs of the tokens the accounts of this gateway hold on *host*
    (each asked with itself, the account being renewed or removed too: its
    stored secret may be a token pasted by hand), so that a token this app
    holds is not listed as one it does not hold. ``None`` when one of them
    cannot be told: a secret that cannot be read, one whose host is not known
    (never used or checked yet; it is sent nowhere), one that does not answer
    with its ID."""
    ids: set[int] = set()
    not_accounts = ee_accounts._not_accounts(roles)
    for other, spec in setup._load()["credentials"].items():  # as stored now, not as read when the request began
        if spec.get("kind") == "github-app" or other in not_accounts:
            continue
        if spec.get("kind") == "glab-config":
            if str(spec.get("host") or "").lower() != host:
                continue
        try:
            value = ee_creds.token(other).value
        except Exception:  # noqa: BLE001
            return None
        if spec.get("kind") != "glab-config":
            held = ee_creds.held(value)
            if held is None:
                return None  # not known which host it is for: it is not sent anywhere
            if held != host:
                continue
        if not re.fullmatch(r"[\x21-\x7e]+", value):
            return None
        try:
            status, itself = create._get(host, f"{ee_via.api_base(host)}/personal_access_tokens/self",
                                         {"PRIVATE-TOKEN": value})
        except SetupError:
            return None
        if status == 401:
            continue  # GitLab no longer accepts it: it is no live token of any name
        if status != 200 or not create._int(itself.get("id")):
            return None
        ids.add(int(itself["id"]))
    return ids


def _strays(ref: str, roles: dict[str, Any], entry: dict[str, Any], forge: dict[str, Any],
            uses: list[dict[str, Any]], keep: set[int], target: str | None = None) -> dict[str, Any] | None:
    """LIST the other live tokens named like account *ref* in its group or project
    on GitLab that this app does not hold. It only reads: nothing is ever
    revoked by its name. Such a token may be left over from a create or renewal
    that got no answer (``made: "unknown"``), and it may as well belong to
    another Kiro Crew bound to a repository of the same group, or to a person;
    GitLab's list does not say which, and a revoked token cannot be brought
    back. So the answer only names them, for the person to judge.

    ``None`` when the whole list was read and held none; else ``{checked,
    found: [IDs]}`` (IDs of GitLab, no secret). Not counted: the tokens in
    *keep*, every ID in the account record, and the tokens the accounts of
    this gateway hold. When those cannot be told they are not filtered out,
    and the answer says so with ``held_known: false``.
    Never raises: the renewal or the removal it follows is done."""
    out: dict[str, Any] = {"checked": False, "found": []}
    try:
        host = setup._forge_host_allowed(forge)
        name = _what(ref, uses)[0]
        headers = _persons_headers(roles, forge, uses, host)
        if not target and headers:
            # The caller did not read the place from GitLab: it is what the record says (a file
            # other sessions can write), so it must be the place of the account's repositories.
            target = _target(entry)
            if target:
                try:
                    _place_must_be_the_repositorys(ref, host, ee_via.api_base(host), headers, target, uses)
                except SetupError:
                    return out
        if not (target and headers):
            return out
        found: list[int] = []
        for page in range(1, 11):
            listed = _token_list(host, f"{ee_via.git_base(host)}{target}/access_tokens?per_page=100&page={page}", headers)
            if listed is None:
                return out
            items, more = listed
            found += [int(t["id"]) for t in items
                      if isinstance(t, dict) and t.get("name") == name and create._int(t.get("id"))
                      and t.get("revoked") is False and t.get("active") is not False]
            if not more and len(items) < 100:
                break
        else:
            return out  # more than ten pages: the list is not complete
        out["checked"] = True
        recorded = {int(e["token_id"]) for e in ee_account_record.read().values() if create._int(e.get("token_id"))}
        out["found"] = sorted(set(found) - keep - recorded)
        if out["found"]:
            held = _held_tokens_ids(roles, host)
            if held is None:
                # One of this gateway's accounts could not be told: a token it holds
                # (one a person pasted under this name) may be among the found ones.
                out["held_known"] = False
            out["found"] = sorted(set(out["found"]) - (held or set()))
        if not out["found"]:
            return None
        logger.info("issue-radar-ee: %s lists other live tokens named %s at %s that this app does not hold: %s",
                    host, name, target, out["found"])
        return out
    except Exception as exc:  # noqa: BLE001 - the type only
        logger.warning("issue-radar-ee: could not list the other tokens named like %s (%s)", ref, type(exc).__name__)
        return out


def _what(ref: str, uses: list[dict[str, Any]]) -> tuple[str, int, tuple[str, ...]]:
    """The fixed name, access level and scopes of the account, from the ONE thing
    it is used as. An account used for two roles, or for a role and a crew, has
    no single right answer and is not renewed (a merger renewed as automation
    could no longer merge); nor is one of a crew that no longer exists."""
    kinds = {(u["role"], (u.get("crew") or {}).get("id")) for u in uses}
    if len(kinds) != 1:
        raise _unsupported(f"{ref} is used for more than one role, so it is not renewed here; give each role an "
                           "account of its own")
    role, crew_id = next(iter(kinds))
    if crew_id:
        crew = uses[0]["crew"]
        if crew.get("name") == crew_id:  # the crew store no longer knows it by a name
            raise _unsupported(f"the crew of {ref} no longer exists; remove the account instead of renewing it")
        return (create.CREW[0].format(name=create._slug(str(crew["name"]))), *create.CREW[1:])
    if role not in create.ROLE_TABLE:
        raise _unsupported(f"{ref} is used as {role}, which has no account of its own to renew")
    return create.ROLE_TABLE[role]


def _place_must_be_the_repositorys(ref: str, host: str, api: str, headers: dict[str, str], target: str,
                                   uses: list[dict[str, Any]]) -> None:
    """Refuse a renewal whose token lives somewhere else than the repositories
    the account is used for: a project token in that very project, a group token
    in a group that holds every one of them. Read with the person's token."""
    kind, _, number = target.rpartition("/")
    projects = {str(u["project"]).casefold() for u in uses if u.get("project")}
    status, place = create._get(host, f"{api}/{'groups' if kind.endswith('groups') else 'projects'}/{number}", headers)
    if kind.endswith("groups"):
        path = str(place.get("full_path") or "").casefold()
        fits = bool(path) and all(p.startswith(path + "/") for p in projects)
    else:
        fits = projects == {str(place.get("path_with_namespace") or "").casefold()}
    if status != 200 or not projects or not fits:
        raise _unsupported(f"the token of {ref} is not in the group or project of the repository it is used for "
                           f"(or {host} does not show you that place), so it is not renewed here; replace the account")


def _renew(ref: str) -> dict[str, Any]:
    roles, spec, entry, uses, fid = _account(ref)
    forge = roles["forges"].get(fid) or {}
    old_id = entry.get("token_id")
    if any(u["role"] == identity.OPERATOR for u in uses):
        raise _unsupported("this is your own access token; make a new one on the code host and replace it here")
    if spec.get("kind") == "github-app" or forge.get("kind") != "gitlab":
        raise _unsupported("only an access token on GitLab is renewed; a GitHub App renews its own token")
    if entry.get("created_by") != "app" or not create._int(old_id):
        raise _unsupported(f"{ref} was not created by Issue Radar, so it is not renewed here; make a new token "
                           "on GitLab and replace it")
    if not uses:
        raise _unsupported(f"nothing uses {ref}; remove it instead of renewing it")
    name, level, scopes = _what(ref, uses)
    vault = spec.get("name") if spec.get("kind") == "crew-vault" else None
    own_file = spec.get("kind") == "file" and str(spec.get("path")) == str(setup._own_file(ref))
    if not own_file and not (isinstance(vault, str) and vault.startswith("IR_EE_")):
        raise _unsupported(f"the secret of {ref} is kept outside Issue Radar, so it is not replaced here")
    try:
        host = setup._forge_host_allowed(forge)
    except SetupError:
        raise create._refused("forge_unsupported", f"{forge.get('host')} is not allowed on this gateway") from None
    headers = _persons_headers(roles, forge, uses, host)
    if not headers:
        raise create._refused("unknown", "no access token of yours is stored for this code host; "
                              "make a new token on GitLab and replace it")

    # The secret that IS stored must be the token the record speaks of: its ID and
    # its group or project are read with the token itself, now. A secret swapped
    # by hand since would otherwise send the renewal, and the revoke, elsewhere.
    api = ee_via.api_base(host)
    try:
        old_value = ee_creds.token(ref, for_host=host).value
    except ee_creds.CredentialError:
        raise _unsupported(f"the secret of {ref} cannot be read; replace the account") from None
    if not re.fullmatch(r"[\x21-\x7e]+", old_value):
        raise _unsupported(f"the stored secret of {ref} is not one token; replace the account")
    own_headers = {"PRIVATE-TOKEN": old_value}
    status, me = create._get(host, f"{api}/user", own_headers)
    if status != 200:
        raise SetupError(400, "credential_rejected", f"{host} refuses the token of {ref} (HTTP {status}); "
                         "it cannot be renewed any more: create a new one")
    _status, own = create._get(host, f"{api}/personal_access_tokens/self", own_headers)
    # Where the new token is made comes from GitLab, never from the account record
    # (a file other sessions can write): the bot's own login names its group or
    # project, and that place must be the one of the repository the account serves.
    target = _target({}, me.get("username"))
    if own.get("id") != old_id or target is None:
        raise _unsupported(f"the secret stored for {ref} is not the token Issue Radar created (it was replaced), "
                           "so it is not renewed here; check the account or replace it")
    _place_must_be_the_repositorys(ref, host, api, headers, target, uses)

    expires = datetime.fromtimestamp(setup._now(), tz=timezone.utc).date() + timedelta(days=create.LIFETIME_DAYS)
    plan = create._Plan({"expires_at": expires.isoformat()}, roles, host=host, target=target, headers=headers)

    def not_in_use(revoked: bool, token_id: int | None, old_in_use: bool = True) -> SetupError:
        """A new token was made and did not go into use. GitLab then lists two tokens
        of the account's name, so the message says which is which."""
        if revoked:
            return SetupError(500, "account_not_stored",
                              f"A new token for {name} was created on {host} but could not be put into use here. "
                              "It was revoked again. "
                              + ("The old token is still in use and nothing changed." if old_in_use else
                                 "What is stored here was changed meanwhile and was left as it is."),
                              extra={"revoked": True})
        # Never by its name alone: GitLab lists at least two tokens of this name now (the old
        # one in use and the new one), perhaps another gateway's too, and a delete cannot be undone.
        which = (f"the token with ID {token_id}, created about {made_at}" if token_id else
                 f"the token created about {made_at} (GitLab did not give its ID)")
        return SetupError(500, "account_not_stored",
                          f"A new token for {name} was created on {host} but could not be put into use here, and "
                          f"it could not be revoked either. Under Settings → Access tokens on {host}, delete "
                          f"{which}, and no other token of that name. "
                          + ("The older one is the one in use: leave it." if old_in_use else
                             "What is stored here was changed meanwhile: check the account before deleting another."),
                          extra={"revoked": False, "left_token_created_at": made_at,
                                 **({"left_token_id": token_id} if token_id else {})})

    def take_back(why: str, old_in_use: bool = True) -> SetupError:
        """The new token does not go into use: revoke it again; the old one stays stored and working."""
        revoked = create._revoke(plan, new_id)
        try:
            ee_creds.hold(value, None)
        except Exception:  # noqa: BLE001 - a leftover mark of a revoked token names no token
            pass
        logger.error("issue-radar-ee: the new token of %s was not put into use (%s); revoked again: %s; "
                     "the old one is still in use", ref, why, revoked)
        return not_in_use(revoked, new_id, old_in_use)

    # 1. A new token. A refusal or a lost answer leaves the old one working.
    # This gateway's clock, to the minute, just before GitLab is asked: "about", not GitLab's own stamp.
    made_at = datetime.fromtimestamp(setup._now(), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    try:
        new_id, value, expires_at = create._make_token(plan, name, level, scopes)
    except SetupError as exc:
        if exc.code == "forge_error" and exc.extra.get("made") == "unknown":
            # Create's sentence names the token by its name alone ("if GitLab did create ee-merger,
            # revoke it"). In a renew GitLab lists the old token of that name too, and it is the
            # one in use: say which one may be left over, by when it was made.
            raise SetupError(502, "forge_error",
                             f"{host} gave no answer to creating a new token for {name}, so it is not known whether "
                             "it made one. Nothing changed here: the old token is still in use. If GitLab lists "
                             f"a token of that name created about {made_at}, that one is left over: delete it, "
                             "and no other token of that name.",
                             extra={"made": "unknown", "left_token_created_at": made_at}) from None
        if exc.code != "account_not_stored":
            raise
        # GitLab made a token and its answer could not be used (no value that is one token, or
        # no ID); create's sentence ("no working token is left") is wrong here.
        raise not_in_use(bool(exc.extra.get("revoked")), getattr(exc, "token_id", None)) from None
    # 2. It must work, and be held to this host like a typed secret, BEFORE it
    #    replaces the old one: the old one is revoked at the end, so a new one
    #    that cannot be used would leave the role with nothing.
    try:
        status, _me = create._get(host, f"{api}/user", {"PRIVATE-TOKEN": value})
        if status != 200:
            raise take_back(f"HTTP {status} to its first use")
        ee_creds.hold(value, host)
    except SetupError as exc:
        raise (exc if exc.code == "account_not_stored" else take_back(exc.code)) from None
    except Exception as exc:  # noqa: BLE001
        raise take_back(type(exc).__name__) from None
    # 3. Nobody changed the account while GitLab was asked.
    if _stored_is(ref, old_value) is not True:
        raise take_back("the stored secret changed meanwhile", old_in_use=False) from None
    # 4. It replaces the old one in storage, in the place the old one is kept.
    try:
        setup.store_secret(ref, {"value": value, "forge": fid, **({"vault": vault} if vault else {})})
    except Exception as exc:  # noqa: BLE001 - whatever failed, decide by what IS stored now
        stored = _stored_is(ref, value)
        if stored is False:
            raise take_back(type(exc).__name__) from None
        if stored is None:
            # Not known which token is in place: revoke neither, and say so.
            logger.error("issue-radar-ee: storing the new token of %s failed (%s) and what is stored cannot be read",
                         ref, type(exc).__name__)
            raise SetupError(500, "account_not_stored",
                             f"A new token for {name} was created on {host} (ID {new_id}, created about {made_at}), and it "
                             "is not known whether it or the older one is stored here. Neither was revoked: delete "
                             "neither yet; check the account, then renew or replace it.",
                             extra={"revoked": False, "stored": "unknown", "left_token_id": new_id,
                                    "left_token_created_at": made_at}) from None
        logger.warning("issue-radar-ee: the new token of %s is stored, a later step failed (%s)", ref, type(exc).__name__)
    # 5. The record: the app made it, and GitLab's ID of the NEW token. Storing a
    #    secret notes it as the person's, so until this line the account reads as
    #    pasted. If it fails the answer says so; the IDs (no secrets) go to the log.
    recorded = True
    try:
        ee_account_record.record_created(ref, created_by="app", token_id=new_id)
    except Exception as exc:  # noqa: BLE001
        recorded = False
        logger.error("issue-radar-ee: %s was renewed but could not be recorded as the app's (%s); "
                     "token %s replaces token %s at %s", ref, type(exc).__name__, new_id, old_id, target)
    # Not recorded, the account reads as pasted: a later Remove forgets it and revokes nothing. So the
    # answer itself carries both of GitLab's IDs, for the person to revoke the token there when it goes.
    unrecorded = {} if recorded else {"old_token_id": int(old_id), "new_token_id": new_id}
    # 6. The first check of the new token: its login and expiry, kept for the page.
    try:
        who = setup.verify_credential(ref, {"forge": fid})
    except Exception as exc:  # noqa: BLE001 - stored and in use: the answer stands
        logger.warning("issue-radar-ee: %s was renewed but its first check failed (%s)", ref, type(exc).__name__)
        who = {}
    # 7. Only now the old token is revoked. Already gone there (404) is revoked too.
    try:
        answer = forge_write("DELETE", host, f"{target}/access_tokens/{int(old_id)}", headers)
        # A 404 counts as "gone" only because this same call read the token's group or project
        # with the person's token and got 200 (`_place_must_be_the_repositorys`): the person
        # sees the place, so the 404 is about the token and not about the place.
        old_revoked = answer.ok or answer.status == 404
    except ForgeWriteError:
        old_revoked = False
    left_old: dict[str, Any] = {}
    if not old_revoked:
        logger.warning("issue-radar-ee: %s was renewed; its old token %s could not be revoked on %s", ref, old_id, host)
        # The record now holds the NEW token's ID, so the app cannot revoke the old
        # one later: the answer names it, and tells the person which of the two to revoke.
        old_expires = own.get("expires_at") if isinstance(own.get("expires_at"), str) else None
        left_old = {"old_token": {"id": int(old_id), "expires_at": old_expires},
                    "message": f"The old token could not be revoked. {host} now lists two tokens named {name} under "
                               f"Settings → Access tokens: revoke the OLDER one, the one that was there before this renewal (ID {int(old_id)}"
                               + (f", expires {old_expires}" if old_expires else "")
                               + "). The one created today is the one in use: do not revoke it."}
    # 8. Read only: other live tokens of this name that this app does not hold. None is revoked.
    strays = _strays(ref, roles, entry, forge, uses, {int(old_id), new_id}, target)
    return {"ref": ref, "expires_at": who.get("expires_at") or expires_at, "login": who.get("login"),
            "old_revoked": old_revoked, "recorded": recorded, **unrecorded, **left_old,
            **({"strays": strays} if strays else {})}


def account_renew(ref: str, body: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/{ref}/renew`` (no body fields): give an account the app
    created on GitLab a new token with a new expiry. The answer is ``{ref,
    expires_at, login, old_revoked}``; it never carries a token."""
    setup._only(body, ())
    with create._CREATE_LOCK:
        try:
            return _renew(ref)
        except SetupError as exc:
            if exc.code == "forge_error":
                # As for create: "no" = known that no new token was made, "unknown" = the create got no answer.
                exc.extra = {"made": "no", **(getattr(exc, "extra", None) or {})}
            raise


# ------------------------------------------------------------------ remove

#: What stops in a repository when the account of a role goes.
EFFECTS = {identity.MERGER: "merging", identity.AUTOMATION: "automation", identity.TRIAGER: "triage",
           ee_accounts.CREW: "crew", identity.OPERATOR: "own_actions", ee_accounts.FALLBACK: "automation"}
#: What acts in its place afterwards (``identity.resolve``). ``nothing``: merging is
#: switched off with the merger, a triager without an account labels nothing (#568: it
#: never falls back to automation), and a crew without an account is refused.
#: ``owner_login``: the app's own calls run under this computer's own sign-in.
THEN = {identity.MERGER: "nothing", ee_accounts.CREW: "nothing", identity.TRIAGER: "nothing",
        identity.AUTOMATION: "owner_login", ee_accounts.FALLBACK: "owner_login", identity.OPERATOR: "owner_login"}


def _stops(roles: dict[str, Any], ref: str, uses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the account is used as, per repository (``binding`` is ``None`` for a
    use on the code host that no repository takes), what stops and what acts in
    its place. A role name the app does not know (a store migrated from an older
    setup) is listed too: removing the account takes it off that role as well."""
    out = [{"binding": u.get("binding"), "project": u.get("project"),
            "as": f"crew {u['crew']['name']}" if u.get("crew") else u["role"],
            "effect": EFFECTS[u["role"]], "then": THEN[u["role"]]} for u in uses]
    for bid, entry in (*((None, f) for f in roles["forges"].values()), *sorted(roles["bindings"].items())):
        for role, named in sorted((entry.get("roles") or {}).items()):
            if named == ref and role not in setup.ROLE_NAMES:
                out.append({"binding": bid, "project": entry.get("project"), "as": role,
                            "effect": "automation", "then": "owner_login"})
    return out


def _app_made(spec: dict[str, Any], entry: dict[str, Any]) -> bool:
    """Whether the account is an access token the app itself created: the only kind
    that is revoked on the forge. A pasted token, the person's own and a GitHub
    App are only forgotten here."""
    return (spec.get("kind") != "github-app" and entry.get("created_by") == "app"
            and create._int(entry.get("token_id")))


def _record_must_read() -> None:
    """Whether the app made an account is in the account record. A record that is
    there and cannot be read would make every account read as pasted, and an
    app-made token would be forgotten while it stays valid on the forge."""
    try:
        doc = json.loads(ee_account_record.path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return  # nothing recorded yet: no account was made by the app
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict) or not isinstance(doc.get("refs"), dict):
        raise SetupError(409, "account_record_unreadable",
                         "what Issue Radar noted about the accounts cannot be read, so it is not known whether it "
                         "created this one on the code host. Nothing is removed; check the account (Check now) "
                         "or restore the file, then remove it again")


def account_remove_preview(ref: str, body: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/{ref}/remove/preview``: what removing the account would
    stop, said before anything is removed. It reads stored state only."""
    setup._only(body, ())
    _record_must_read()
    roles, spec, entry, uses, _fid = _account(ref)
    check = entry.get("check") if isinstance(entry.get("check"), dict) else {}
    out: dict[str, Any] = {"ref": ref, "login": check.get("login"), "stops": _stops(roles, ref, uses),
                           "on_forge": "revoke" if _app_made(spec, entry) else "none"}
    if any(u["role"] == identity.OPERATOR for u in uses):
        out["refused"] = "operator_in_use"
    return out


def _not_revoked(known: str, message: str) -> SetupError:
    """The forge side of a remove did not happen (``revoked: "no"``) or its outcome
    is not known (``"unknown"``). Nothing was removed here either way."""
    return SetupError(502, "forge_error", message + " Nothing was removed here; remove it again later.",
                      extra={"revoked": known})


def _revoke_on_forge(ref: str, roles: dict[str, Any], entry: dict[str, Any], forge: dict[str, Any],
                     uses: list[dict[str, Any]]) -> tuple[str, int | None]:
    """Revoke the app-made token of *ref* on GitLab. ``("revoked", None)``; or
    ``("none", <the recorded token ID>)`` when the secret stored here turns out
    not to be that token; raises when the forge side fails or cannot be judged.

    The stored token is asked who it is first, and only a clear answer counts:

    * 401 to itself: GitLab no longer accepts it. It cannot be asked whose it is,
      so nothing is revoked and the recorded ID goes back to the caller.
    * Its ID is not the recorded one (a secret swapped by hand): what is stored
      is somebody's pasted token, which is only forgotten. The token the app
      made is then not found from here; its ID goes back to the caller.
    * Its ID is the recorded one: it is revoked by that ID in its own group or
      project with the person's stored token. A 5xx or no answer stops the
      remove (not known). Any other answer but success (a 404 can mean "you
      may not see this group") leads to the token revoking itself, which is
      proof either way: success, or 401 because it is gone.
    """
    try:
        host = setup._forge_host_allowed(forge)
    except SetupError:
        raise _not_revoked("no", f"{forge.get('host')} is not allowed on this gateway, so the token of {ref} "
                           "cannot be revoked there.") from None
    by_hand = f"revoke it on {host} under Settings → Access tokens."
    try:
        own = ee_creds.token(ref, for_host=host).value
    except ee_creds.CredentialError:
        raise _not_revoked("no", f"the secret of {ref} cannot be read, so its token cannot be told apart on "
                           f"{host}; {by_hand}") from None
    if not re.fullmatch(r"[\x21-\x7e]+", own):
        raise _not_revoked("no", f"the stored secret of {ref} is not one token; {by_hand}")
    own_headers, api = {"PRIVATE-TOKEN": own}, ee_via.api_base(host)
    try:
        status, me = create._get(host, f"{api}/user", own_headers)
        if status == 401:
            # GitLab no longer accepts the stored secret, so it cannot be asked whether it is the
            # token the app made, and the recorded ID and place alone prove nothing: the account
            # record is a file other sessions can write. NOTHING is revoked on this path. The
            # removal goes on here (a retry after "revoked on GitLab, not removed here" ends
            # this way too), and the recorded ID goes back to the person.
            if ee_via.of_host(host):
                # Through a local sign-in proxy a 401 must be GitLab's, not the proxy's for a
                # sign-in that has expired: a read without a token is answered by GitLab itself,
                # with its own 401 or (a proxy that carries GitLab's own session) with the
                # version. Anything else, and the secret stays where it is.
                probe, said = create._get(host, f"{api}/version", {})
                if not (probe == 401 or (probe == 200 and "version" in said)):
                    raise _not_revoked("no", f"{host} could not be asked through its local sign-in proxy whether "
                                       f"the token of {ref} is still valid (HTTP {probe}); sign in again, then "
                                       "remove the account.")
            return "none", int(entry["token_id"])
        if status != 200:
            raise _not_revoked("no", f"{host} answers HTTP {status} to the token of {ref}, so it cannot be told "
                               f"whether it is still valid; {by_hand}")
        status, itself = create._get(host, f"{api}/personal_access_tokens/self", own_headers)
    except SetupError as exc:
        if exc.code != "forge_error" or "revoked" in exc.extra:
            raise
        raise _not_revoked("no", exc.message + ".") from None  # a READ got no answer: nothing was asked to change
    if status != 200 or not create._int(itself.get("id")):
        raise _not_revoked("no", f"{host} does not say which token {ref} holds (HTTP {status}); {by_hand}")
    if itself["id"] != entry.get("token_id"):
        return "none", int(entry["token_id"])
    # The place comes from the token's own login on GitLab, never from the record.
    target, headers = _target({}, me.get("username")), _persons_headers(roles, forge, uses, host)
    if target and headers:
        try:
            answer = forge_write("DELETE", host, f"{target}/access_tokens/{int(entry['token_id'])}", headers)
        except ForgeWriteError as exc:
            raise _not_revoked("unknown" if exc.kind == "unreachable" else "no", f"{exc}.") from None
        if answer.ok:
            return "revoked", None
        if answer.status >= 500:
            raise _not_revoked("unknown", f"{host} answered HTTP {answer.status}.")
    if target is None:
        # Its ID is the recorded one, and its login on GitLab is not an access token's bot: the app
        # makes group and project access tokens only, so this is not a token the app made (a
        # record changed to name a personal token somebody pasted). Nothing is revoked.
        return "none", int(entry["token_id"])
    # The person's token is not here, may not revoke it, or could not see it: the token revokes itself.
    try:
        answer = forge_write("DELETE", host, "/api/v4/personal_access_tokens/self", own_headers)
    except ForgeWriteError as exc:
        raise _not_revoked("unknown" if exc.kind == "unreachable" else "no", f"{exc}.") from None
    if answer.ok or answer.status == 401:  # 401 to itself: GitLab no longer accepts it
        return "revoked", None
    raise _not_revoked("unknown" if answer.status >= 500 else "no",
                       f"{host} answered HTTP {answer.status} to revoking the token of {ref}; {by_hand}")


def _removal(ref: str, gone: list[tuple[str, dict[str, Any]]]):
    """The change of the role store that removes account *ref*, judged on the
    store as it is when the change runs (not as it was when the remove began):
    your own token in use is refused, every repository that uses it as merger
    gets merging switched off, everything that names it lets go of it. *gone*
    receives the credentials taken out: the account, and a GitHub App's private
    key when nothing else uses it."""
    def change(roles: dict[str, Any]) -> None:
        uses = ee_accounts._uses(roles).get(ref, [])
        if any(u["role"] == identity.OPERATOR for u in uses):
            raise SetupError(409, "operator_in_use", f"{ref} is your own access token and a repository uses it; "
                             "replace it instead of removing it")
        for use in uses:
            # Merging stops with the merger's account and comes back only through
            # PUT /bindings/{id}/merger: nothing merges as automation or as another account.
            if use["role"] == identity.MERGER and use.get("binding") in roles["bindings"]:
                roles["bindings"][use["binding"]]["merger_off"] = True
        for entry in (*roles["forges"].values(), *roles["bindings"].values()):
            for field_name in ("roles", "crews"):
                for key in [k for k, r in (entry.get(field_name) or {}).items() if r == ref]:
                    del entry[field_name][key]
            if entry.get("fallback") == ref:
                entry["fallback"] = "none"
        spec = roles["credentials"].pop(ref, None)
        if spec is None:
            raise SetupError(404, "credential_not_found", "ref must name an account in GET /accounts")
        gone[:] = [(ref, spec)]
        key = spec.get("private_key") if spec.get("kind") == "github-app" else None
        if key in roles["credentials"] and not setup._users(roles, key):
            gone.append((key, roles["credentials"].pop(key)))

    return change


def _forget(ref: str) -> None:
    """Remove the account here: every place that names it, the credential, its
    secret (file or the app's own vault entry), its cached token, its hold on a
    host and everything recorded about it. Once the role store is saved the
    account is gone; what follows is tidying, each step on its own."""
    from . import ee_connect

    try:
        value = ee_creds.token(ref).value if (setup._load()["credentials"].get(ref) or {}).get("kind") != "github-app" else None
    except ee_creds.CredentialError:
        value = None
    gone: list[tuple[str, dict[str, Any]]] = []

    def tidy(roles: dict[str, Any], _result: Any) -> None:
        # Under the store lock, so a secret stored for the same reference meanwhile is not taken for the old one.
        for name, spec in gone:
            steps = [lambda name=name, spec=spec: setup._drop_own_file(roles, name, spec),
                     lambda name=name: setup._forget_login(name),
                     lambda name=name: [(ee_creds._cache_dir() / f"{name}{end}").unlink(missing_ok=True)
                                        for end in (".json", ".lock")]]
            if spec.get("kind") == "crew-vault":
                # Only the app's own entries (IR_EE_…), and only when no credential names it any more.
                steps.append(lambda spec=spec: ee_connect._drop_vault_entry(roles, str(spec.get("name"))))
            if name == ref and value:
                # The hold goes with the value, unless another account stores the same one.
                steps.append(lambda: None if any(_stored_is(other, value) for other in roles["credentials"])
                             else ee_creds.hold(value, None))
            for step in steps:
                try:
                    step()
                except Exception as exc:  # noqa: BLE001
                    logger.error("issue-radar-ee: removing %s left a part behind (%s)", name, type(exc).__name__)

    setup._mutate(_removal(ref, gone), after=tidy)


def account_remove(ref: str, body: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/{ref}/remove`` ``{confirm: ref}``: revoke an app-made
    token on GitLab, then remove the account here. The forge comes first: the
    token's ID is in the account record, which goes with the credential. A
    token the person pasted, the person's own and a GitHub App are never touched
    on the forge, only forgotten here."""
    setup._only(body, ("confirm",))
    with create._CREATE_LOCK:
        _record_must_read()
        roles, spec, entry, uses, fid = _account(ref)
        if body.get("confirm") != ref:
            raise SetupError(400, "bad_request", "confirm must repeat the account's reference")
        # Everything the save would refuse (your own token in use, a store that
        # would become invalid) is refused now, before the forge is asked.
        setup._mutate(_removal(ref, []), dry_run=True)
        forge = roles["forges"].get(fid) or {}
        on_forge, left, strays = "none", None, None
        if _app_made(spec, entry):
            if forge.get("kind") != "gitlab":
                raise SetupError(409, "account_host_unknown",
                                 f"{ref} is an access token Issue Radar created, and it is not known any more on "
                                 "which code host: nothing uses it and its address is gone. It is not removed, "
                                 "because its token would stay valid there; assign it to a role or delete the "
                                 "token on the code host first")
            try:
                on_forge, left = _revoke_on_forge(ref, roles, entry, forge, uses)
            except SetupError:
                raise
            except Exception as exc:  # noqa: BLE001 - the type only: its text may quote a header value
                raise _not_revoked("unknown", f"revoking the token of {ref} failed ({type(exc).__name__}).") from None
            # While the record still says what the app made: LIST other live tokens of the name. None is revoked.
            strays = _strays(ref, roles, entry, forge, uses, {int(entry["token_id"])})
        said: dict[str, Any] = {"on_forge": on_forge, **({"strays": strays} if strays else {})}
        if left:
            # The app could not show that the recorded token is the one it made (the stored secret is
            # another token, or one GitLab no longer accepts), so it revoked nothing. The place is what
            # the record says, for the person to look there; it is not used for any call.
            place = (_target(entry) or "").removeprefix("/api/v4/") or None
            said.update(left_token_id=left, left_token_place=place,
                        message=f"This app could not show that the token with ID {left} is the one it made, so it "
                                "revoked nothing on the code host. If GitLab still lists it"
                                + (f" (under {place})" if place else "") + ", revoke it there.")
        try:
            _forget(ref)
        except SetupError as exc:
            if exc.code in ("operator_in_use", "credential_not_found", "config_invalid"):
                # The store changed while the forge was asked: nothing was removed here.
                exc.extra = {**(exc.extra or {}), **said}
                raise
            raise SetupError(500, "account_not_removed", f"{ref} could not be removed here ({exc.code}). "
                             "Remove it again.", extra=said) from None
        except Exception as exc:  # noqa: BLE001 - the forge side is done; say so and let the person try again
            logger.error("issue-radar-ee: %s could not be removed here (%s); on the forge: %s", ref,
                         type(exc).__name__, on_forge)
            raise SetupError(500, "account_not_removed",
                             f"{ref} could not be removed here"
                             + ("; its token is revoked on the code host already" if on_forge == "revoked" else "")
                             + ". Remove it again.", extra=said) from None
        # `left_token_id`: the stored secret was not the token the app made, so that
        # token (this ID, no secret) was not revoked and may still exist on the forge.
        # `strays`: other live tokens of the account's name on the forge that this app does not hold; listed only.
        return {"removed": True, **said}


ROUTES = (
    ("POST", "/accounts/{ref}/renew", "account_renew", account_renew, ("ref",), True),
    ("POST", "/accounts/{ref}/remove/preview", "account_remove_preview", account_remove_preview, ("ref",), True),
    ("POST", "/accounts/{ref}/remove", "account_remove", account_remove, ("ref",), True),
)

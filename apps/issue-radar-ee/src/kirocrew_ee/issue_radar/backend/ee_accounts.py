"""The Accounts list: every account Issue Radar acts as, on every code host.

``GET /accounts`` joins what is already stored and asks no code host: the role
store (``roles.json``: forges, bindings, crews), what is known about each account
(``ee_account_record``: who made it, its last check), the kept token scope
(``token-scopes.json``), the expiry ``GET /setup/check`` last read, and where the
secret is kept. ``POST /accounts/check`` checks one account or all of them on
their code hosts (``ee_setup_routes.verify_credential``, which keeps the outcome)
and answers with the same rows.

Both routes are owner-only like every setup route (``ee_setup_routes._gate``) and
are not agent routes. A row carries names, dates and states, never a token or a key.
"""

from __future__ import annotations

import concurrent.futures
import logging
import threading
from datetime import datetime
from typing import Any

from . import ee_account_record as record
from . import ee_creds, ee_repo_state, identity
from . import ee_setup_routes as setup
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

CREW = "crew"
#: Named only as a forge's ``fallback``: in use, but for no role.
FALLBACK = "fallback"
#: Never used for anything, as far as this gateway remembers.
UNKNOWN = "unknown"
#: A failed check with one of these codes means the code host refuses the account.
REFUSED = ("credential_rejected", "app_refused", "app_not_installed", "app_key_invalid")
STATES = ("working", "expiring", "expired", "rejected", "unused")
# One "check all" at a time: a second click waits instead of doubling the requests.
_CHECK_LOCK = threading.Lock()
# Which of an account's uses names its row: a role in the roles' own order, then a crew.
_ORDER = {r: i for i, r in enumerate((*setup.ROLE_NAMES, CREW, FALLBACK, UNKNOWN))}


def _crew_names(forge: dict[str, Any], binding: dict[str, Any]) -> dict[str, str]:
    try:  # the app's own split: a GitLab project in a subgroup has its owner before the last "/"
        key = setup._repo_key(forge, str(binding.get("project") or ""))
    except (SetupError, KeyError):
        return {}
    crews = ee_repo_state._crews({"provider": forge.get("kind"), "host": forge.get("host"),
                                  "owner": key.owner, "repo": key.repo})
    return {str(c.get("id")): str(c.get("name") or c.get("id")) for c in crews if isinstance(c, dict)}


def _uses(roles: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Per credential reference, where it is named: ``{role, crew?, forge, binding?,
    project?}``. A role named on the forge is used by every repository of that
    forge that does not name its own account for the role."""
    out: dict[str, list[dict[str, Any]]] = {}
    bindings = sorted(roles["bindings"].items())
    for fid, forge in sorted(roles["forges"].items()):
        mine = [(bid, b) for bid, b in bindings if b.get("forge") == fid]
        for role in setup.ROLE_NAMES:
            ref = (forge.get("roles") or {}).get(role)
            if not ref:
                continue
            repos = [(bid, b) for bid, b in mine if not (b.get("roles") or {}).get(role)]
            for bid, b in repos:
                out.setdefault(ref, []).append({"role": role, "forge": fid, "binding": bid, "project": b.get("project")})
            if not repos:
                out.setdefault(ref, []).append({"role": role, "forge": fid})
        if forge.get("fallback") not in (None, "none"):
            out.setdefault(forge["fallback"], []).append({"role": FALLBACK, "forge": fid})
        for bid, b in mine:
            for role in setup.ROLE_NAMES:
                ref = (b.get("roles") or {}).get(role)
                if ref:
                    out.setdefault(ref, []).append({"role": role, "forge": fid, "binding": bid, "project": b.get("project")})
            names = _crew_names(forge, b) if b.get("crews") else {}
            for cid, ref in sorted((b.get("crews") or {}).items()):
                out.setdefault(ref, []).append({"role": CREW, "crew": {"id": cid, "name": names.get(cid, cid)},
                                                "forge": fid, "binding": bid, "project": b.get("project")})
    return out


def _not_accounts(roles: dict[str, Any]) -> set[str]:
    """References that are no account of their own: a GitHub App's private key, a Redmine key."""
    from . import redmine_tracker

    out = {str(s.get("private_key")) for s in roles["credentials"].values() if s.get("kind") == "github-app"}
    for tracker in redmine_tracker.load_bindings().values():
        keys = tracker.get("keys") if isinstance(tracker.get("keys"), dict) else {}
        out |= {str(v) for v in keys.values()}
    from . import ee_github_pass  # the key of a GitHub App that is created and not installed yet

    return out | ee_github_pass.key_refs(roles)


def _storage(roles: dict[str, Any], spec: dict[str, Any]) -> str:
    if spec.get("kind") == "github-app":  # an App is where its private key is
        spec = roles["credentials"].get(str(spec.get("private_key"))) or {}
    return {"file": "file", "crew-vault": "vault"}.get(str(spec.get("kind")), "other")


def _epoch(iso: Any) -> float:
    try:
        return datetime.fromisoformat(str(iso)).timestamp()
    except ValueError:
        return 0.0


def _state(ref: str, fid: str | None, app: bool, check: dict[str, Any]) -> tuple[str, Any, int | None]:
    """``(state, expires_at, days left)`` from what is stored: the last check, or
    what ``GET /setup/check`` read from the code host after it."""
    refused = check.get("ok") is False and check.get("code") in REFUSED
    known = check.get("ok") is True
    expires = check.get("expires_at")
    with setup._EXPIRY_LOCK:
        hit = setup._EXPIRY_CACHE.get((ref, fid)) if fid else None
    if hit is not None and hit[2][0] in ("rejected", "expires") and hit[1] > _epoch(check.get("at")):
        refused, known = hit[2][0] == "rejected", hit[2][0] == "expires"
        expires = hit[2][1] if known else expires
    if refused and not app and setup.expiry_state(expires)[0] == "expired":
        # A code host refuses an expired token like a revoked one; the date says which it is.
        return "expired", expires, setup.expiry_state(expires)[1]
    if refused:
        return "rejected", None if app else expires, None
    if not known:
        return UNKNOWN, None if app else expires, None
    if app:  # an installation token lasts an hour and is issued again on use
        return "working", None, None
    state, days = setup.expiry_state(expires)
    return {"ok": "working", UNKNOWN: "working"}.get(state, state), expires or None, days


def _actions(role: str, forge_kind: str | None, kind: str) -> list[str]:
    if role == identity.OPERATOR:  # the person's own token is never renewed or revoked here
        return ["check", "replace"]
    if kind == "github-app" or forge_kind != "gitlab":  # GitHub renews nothing on request; nor an unknown host
        return ["check", "replace", "remove"]
    return ["check", "renew", "replace", "remove"]


def _connected(roles: dict[str, Any], use: dict[str, Any]) -> tuple[bool, float, str, int]:
    """Sort key of one use: repositories in the order they were connected, oldest
    first (the binding's ``created_at``, which ``GET /repos/state`` shows as
    ``connected_at``); one connected before that was recorded comes last; then by
    binding id, then roles before crews."""
    at = _epoch((roles["bindings"].get(use["binding"]) or {}).get("created_at"))
    return (not at, at, str(use["binding"]), _ORDER[use["role"]])


def _row(roles: dict[str, Any], ref: str, uses: list[dict[str, Any]], named: bool, entry: dict[str, Any],
         scope: dict[str, Any]) -> dict[str, Any]:
    spec = roles["credentials"][ref]
    check = entry.get("check") if isinstance(entry.get("check"), dict) else {}
    was = entry.get("use") if isinstance(entry.get("use"), dict) else {}
    # What it is used as: the first role in the roles' own order, then a crew; an
    # account nothing names any more keeps what it was last used as.
    first = min(uses, key=lambda u: _ORDER[u["role"]]) if uses else was
    role = first.get("role") if isinstance(first.get("role"), str) and first["role"] in _ORDER else UNKNOWN
    fid = first.get("forge") if uses else None
    host = check.get("host") or was.get("host") or scope.get("host")
    app = spec.get("kind") == "github-app"
    if fid is None:
        # Nothing names it: the forge of the host it was last checked on or last used
        # on (an App is on GitHub). By host, not by forge id (a forge may have been
        # pointed elsewhere since), and never a guess: POST /accounts/check sends the
        # token to this forge's host.
        fid = next((f for f, forge in sorted(roles["forges"].items())
                    if (host and forge.get("host") == host)
                    or (app and not host and forge.get("kind") == "github")), None)
    forge = roles["forges"].get(fid) or {}
    kind = "github-app" if app else str(check.get("kind") or scope.get("kind") or UNKNOWN)
    state, expires, days = _state(ref, fid, app, check)
    row: dict[str, Any] = {
        "ref": ref, "role": role, "forge": fid, "host": forge.get("host") or host or None, "kind": kind,
        "login": check.get("login") or scope.get("login") or None,
        "used_by": [{"binding": u["binding"], "project": u["project"],
                     "as": f"crew {u['crew']['name']}" if u["role"] == CREW else u["role"]}
                    for u in sorted((u for u in uses if u.get("binding")), key=lambda u: _connected(roles, u))],
        "expires_at": expires, "renews": app, "state": state if named else "unused",
        "storage": _storage(roles, spec),
        "created_by": entry.get("created_by") if entry.get("created_by") in record.CREATED_BY else UNKNOWN,
        "actions": _actions(role, forge.get("kind"), kind),
    }
    if role == CREW and isinstance(first.get("crew"), dict):
        row["crew"] = {"id": first["crew"].get("id"), "name": first["crew"].get("name")}
    if days is not None:
        row["days_left"] = days
    for name, value in (("scoped_to", check.get("scoped_to") or scope.get("scoped_to")), ("name", check.get("name")),
                        ("created_at", entry.get("created_at")), ("access", check.get("access")),
                        ("scopes", check.get("scopes"))):
        if value:
            row[name] = value
    if check.get("at"):
        row["last_check"] = {"at": check["at"], "ok": bool(check.get("ok")),
                             **({"code": check["code"]} if check.get("code") else {})}
    return row


def _accounts(roles: dict[str, Any]) -> list[tuple[str, list[dict[str, Any]], bool]]:
    """``(reference, where it is used, whether anything names it)`` for every account."""
    uses, skip = _uses(roles), _not_accounts(roles)
    return [(ref, uses.get(ref, []), bool(setup._users(roles, ref)))
            for ref in sorted(roles["credentials"]) if ref not in skip]


def remember_uses(roles: dict[str, Any]) -> None:
    """Keep what each account is used as (role, crew, host), so that an account
    nothing uses any more (its crew was deleted) can still be named. Called after
    every save of the role store (``ee_setup_routes._mutate``) and by ``POST
    /accounts/check``; never by ``GET /accounts``, which writes nothing."""
    uses: dict[str, dict[str, Any]] = {}
    for ref, named, _is_named in _accounts(roles):
        if not named:
            continue
        first = min(named, key=lambda u: _ORDER[u["role"]])
        uses[ref] = {**{k: first[k] for k in ("role", "crew") if k in first},
                     "host": (roles["forges"].get(first["forge"]) or {}).get("host")}
    record.record_uses(uses, known=set(roles["credentials"]))


def _scope(entry: Any, spec: dict[str, Any]) -> dict[str, Any]:
    """The kept token scope, when it is of this credential as it is now (``ee_connect._scope_of``)."""
    return entry if isinstance(entry, dict) and entry.get("spec") == ee_creds._spec_hash(spec) else {}


def list_accounts() -> dict[str, Any]:
    """``GET /accounts``: one row per account, from stored state only."""
    roles = setup._load()
    from . import ee_connect  # imports ee_setup_routes

    kept, scopes = record.read(), ee_connect._read_scopes()
    accounts = _accounts(roles)
    rows = [_row(roles, ref, uses, named, kept.get(ref) or {}, _scope(scopes.get(ref), roles["credentials"][ref]))
            for ref, uses, named in accounts]
    rows.sort(key=lambda r: (str(r["forge"] or "~"), _ORDER[r["role"]], str((r.get("crew") or {}).get("name") or ""), r["ref"]))
    counts = {"total": len(rows), **{s: sum(r["state"] == s for r in rows) for s in STATES}}
    return {"accounts": rows, "counts": counts}


def _held_forge(roles: dict[str, Any], ref: str) -> str | None:
    """The forge whose host the token of *ref* is held to (it was entered for that
    forge, or first used there), or ``None``."""
    if (roles["credentials"].get(ref) or {}).get("kind") == "github-app":
        return None  # reading an App's token asks GitHub for one
    try:
        host = ee_creds.held(ee_creds.token(ref).value)
    except ee_creds.CredentialError:
        return None
    return next((f for f, forge in sorted(roles["forges"].items()) if host and forge.get("host") == host), None)


def _check_forge(roles: dict[str, Any], row: dict[str, Any]) -> str | None:
    """The forge an account is checked on, or ``None`` when it may not be sent. An
    account in use: the forge that names it. One that nothing names: only the forge
    whose host its token is already held to, so that a check never makes the first
    send of a token (a secret swapped outside the app would go to the host the
    reference was last used on). A GitHub App goes to GitHub only, whatever it holds."""
    if row["state"] != "unused" or row["kind"] == "github-app":
        return row["forge"]
    return _held_forge(roles, row["ref"])


def _check_one(roles: dict[str, Any], row: dict[str, Any]) -> None:
    ref = row["ref"]
    fid = host = before = generation = None
    try:
        fid = _check_forge(roles, row)
        if fid is None:
            return
        host = str(roles["forges"][fid].get("host") or "")
        before, generation = record.get(ref).get("check"), record.generation(ref)
        setup.verify_credential(ref, {"forge": fid})
        return
    except SetupError as exc:
        code = exc.code
    except ee_creds.CredentialError as exc:
        code = setup._code(exc)
    except Exception as exc:  # noqa: BLE001 - one odd account must not fail the whole check
        # The kind of error only: its text may carry a header value, that is, the token.
        logger.warning("issue-radar-ee: check of %s failed (%s)", ref, type(exc).__name__)
        code = "internal"
    if fid is None:
        return
    # verify keeps a failed check itself once the token may go to the host; the
    # failures before that (a host that is not allowed, a token held elsewhere) are
    # kept here. Not for an account nothing names: that its token is held to another
    # host only says the row's host was the wrong one to ask.
    if record.get(ref).get("check") == before and (row["state"] != "unused" or code != "credential_not_for_forge"):
        setup._record_check(ref, str(host), ok=False, code=code, generation=generation)


def check_accounts(body: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/check {ref?}``: check one account, or all of them, on their
    code hosts (one request set per account, in parallel), then the rows of
    ``GET /accounts``. A check that fails is an outcome in the row, not an error."""
    setup._only(body, ("ref",))
    roles = setup._load()
    rows = list_accounts()["accounts"]
    ref = body.get("ref")
    if ref is not None:
        rows = [r for r in rows if r["ref"] == ref]
        if not rows:
            raise SetupError(404, "credential_not_found", "ref must name an account in GET /accounts")
        if _check_forge(roles, rows[0]) is None:
            # Asked for by name: say why nothing is sent ("check all" just leaves such a row as it is).
            raise SetupError(409, "account_host_unknown",
                             f"{ref} is not used by anything and its token was never sent to a code host from here, "
                             "so it is not known where it belongs. Assign it to a role or a crew, or check it for "
                             f"one code host with POST /credentials/{ref}/verify")
    try:
        remember_uses(roles)
    except Exception as exc:  # noqa: BLE001 - the check itself does not depend on the note
        logger.warning("issue-radar-ee: could not note what the accounts are used as (%s)", type(exc).__name__)
    if rows:
        with _CHECK_LOCK, concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(rows))) as pool:
            list(pool.map(lambda r: _check_one(roles, r), rows))
    return list_accounts()


ROUTES = (
    ("GET", "/accounts", "accounts_list", list_accounts, (), False),
    ("POST", "/accounts/check", "accounts_check", check_accounts, (), True),
)

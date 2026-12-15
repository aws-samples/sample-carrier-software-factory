"""The return from GitHub after "Create GitHub App": ``GET /accounts/github/return``,
and ``POST /accounts/github/pass/forget``.
Contract: ``docs/modules/identities.md``, "GitHub Apps the app creates".

GitHub sends the person's browser here with a one-time ``code`` and the
``state`` the pass handed out. This is the only GET of the app that changes
anything, so it has rules of its own:

* It needs the owner's dashboard session AND a ``state`` this gateway issued to
  that owner for one App within the last hour, not used before
  (``ee_github_pass.claim_state``). Anything else stores nothing and is
  answered with a redirect to the app's page (``?apps=ignored``).
* The code is exchanged from here (``POST /app-manifests/{code}/conversions``
  on api.github.com, no credential). The answer holds the App's private key: it
  is read for the fields needed and never echoed, logged or raised
  (``ee_forge_write``).
* The App GitHub made must be the one that was asked for: owned by the
  repository's owner, with no permission above the role's row of the permission
  table. Otherwise nothing is stored for it.
* The key goes from GitHub's answer straight into storage: Kiro Crew's vault for
  the merger, a 0600 secret file for the others (a crew's shim reads its own).
  It is in no answer, page, address, log line, audit record or error.
* The answer is always a redirect, never JSON: on to the App's install page on
  github.com, or back to the app's page. Neither address carries the code, the
  state or anything of GitHub's answer.

shortcut: the code and the state arrive in this request's own address, so a
gateway that logs request addresses logs them. Both are used up by the time the
answer is sent (the state is single-use here, the code is exchanged at once).
Upgrade to a page that posts them when the live trial of the flow shows a need.

Nothing in this module was tried on github.com.
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import time
from datetime import datetime, timezone
from functools import partial
from typing import Any
from urllib.parse import quote, urlsplit

from . import ee_account_create, ee_account_record, ee_connect, ee_creds, ee_permissions, identity
from . import ee_github_pass as gp
from . import ee_setup_routes as setup
from .ee_forge_write import ForgeWriteError, forge_write
from .ee_setup_routes import SetupError
from .app_page import PAGE as _APP_PAGE

logger = logging.getLogger(__name__)

API_HOST = "api.github.com"
#: The app's own page in the dashboard (``app_page.PAGE``): where the browser lands when nothing is
#: left to do on GitHub.
PAGE = _APP_PAGE
_CODE_RE = re.compile(r"[A-Za-z0-9_.-]{1,200}\Z")
_SLUG_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,98}[a-z0-9])?\Z")
# A GitHub App's name as the page shows it: printable, no line break, at most 100 characters.
_NAME_RE = re.compile(r"[^\x00-\x1f\x7f]{1,100}\Z")
_RANK = {None: 0, ee_permissions.READ: 1, ee_permissions.WRITE: 2}
#: How often the exchange is tried when GitHub does not answer, and the pauses
#: between the tries. A code that was not exchanged stays good on GitHub for an
#: hour and gives the App's key to whoever has it, so giving up is the last resort.
EXCHANGE_PAUSES_SECS = (1.0, 2.0)
_sleep = time.sleep  # a seam for tests
#: One return at a time: each reads the role store, calls GitHub and writes the store.
_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.fromtimestamp(setup._now(), tz=timezone.utc).isoformat(timespec="seconds")


#: The answers by which GitHub says a code is not good: unknown or used (404),
#: not valid (422). Any other refusal (403: a rate or abuse limit; 408, 425 from
#: something in between) says nothing about the code, which may still be good.
CODE_DEAD = (404, 422)


def _exchange(code: str) -> tuple[dict[str, Any] | None, str]:
    """``(GitHub's answer to the code as a JSON object, or None; the outcome)``.
    The answer carries the private key. Outcomes: ``ok``; ``unreadable`` (GitHub
    accepted the code, so it is used up, but the answer is no JSON object);
    ``refused`` (the code is not good: used up or never valid); ``no_answer``
    (the code may still be good).

    No answer at all, 429 and 5xx are tried again after a pause: the exchange is
    what uses the code up. Another refusal is not hammered at."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "issue-radar-ee",
               "X-GitHub-Api-Version": "2022-11-28"}
    for pause in (*EXCHANGE_PAUSES_SECS, None):
        try:
            answer = forge_write("POST", API_HOST, f"/app-manifests/{quote(code, safe='')}/conversions", headers)
        except ForgeWriteError:
            answer = None
        if answer is not None and answer.ok:
            doc = answer.json()
            return (doc, "ok") if isinstance(doc, dict) else (None, "unreadable")
        if answer is not None and answer.status in CODE_DEAD:
            return None, "refused"
        if answer is not None and answer.status != 429 and answer.status < 500:
            return None, "no_answer"
        if pause is not None:
            _sleep(pause)
    return None, "no_answer"


def _more_than_asked(got: Any, role: str) -> bool:
    """Whether the App's permissions *got* (GitHub's answer) go beyond the
    manifest's for *role*: a permission that was not asked for, or write where
    read was asked. Unreadable counts as more."""
    if not isinstance(got, dict):
        return True
    asked = gp.permissions(role)
    for name, access in got.items():
        if access not in _RANK or _RANK[access] > _RANK[asked.get(name)]:
            return True
    return False


def _key_ref(roles: dict[str, Any], bid: str, want: dict[str, Any]) -> tuple[str, str | None]:
    """``(a new reference for the App's key, its vault entry or None)``: the vault
    for the merger, whose key no crew may read; a file for the others."""
    crew = want.get("crew")
    base = f"{bid}-crew-{ee_account_create._slug(crew['name'])}-key" if crew else f"{bid}-{want['role']}-key"
    return ee_connect.fresh_ref(base, roles, vault=want["role"] == identity.MERGER)


def finish(claim: dict[str, Any], code: str) -> str:
    """Exchange *code* for the App of *claim* (a used-up ``state``) and store its
    key. Returns where the browser goes next: the App's install page, or the
    app's page with ``apps=ignored`` (nothing was done) or ``apps=failed`` (the
    App exists on GitHub and is not usable here; the pass says why)."""
    ignored, failed = f"{PAGE}?apps=ignored", f"{PAGE}?apps=failed"
    bid, key = claim["binding"], claim["key"]
    roles = setup._load()
    try:
        _binding, owner, _repo = gp._github_binding(roles, bid)
    except SetupError:
        return ignored  # the repository was disconnected meanwhile
    want = next((w for w in gp.wanted(roles, bid) if w["key"] == key), None)
    if want is None:
        return ignored  # the crew is gone
    crew = want.get("crew")
    if ee_account_create._current(roles, bid, want["role"], crew["id"] if crew else None):
        return ignored  # the role got an account another way meanwhile
    with gp._LOCK:
        record = dict(((gp._read()["bindings"].get(bid) or {}).get("apps") or {}).get(key) or {})
    if record.get("app_id") or record.get("problem"):
        return ignored  # this App was created already: never a second key for it
    if want["role"] == identity.MERGER and not ee_connect._has_vault():
        return ignored

    def note(**fields: Any) -> None:
        def put(doc: dict[str, Any]) -> None:
            record = gp.app_record(doc, bid, key)
            record.pop("exchanging_at", None)
            record.update(at=_now_iso(), **fields)

        gp.change(put)

    # From here on a start hands out no second form for this App (ee_github_pass.exchanging).
    gp.change(lambda doc: gp.app_record(doc, bid, key).update(exchanging_at=setup._now()))
    try:
        return _exchange_and_store(roles, bid, want, owner, code, note)
    except Exception as exc:  # noqa: BLE001 - the state is used up and the App may exist: it must be on record
        # The type only: no text of a failure in the middle of handling a key.
        logger.error("issue-radar-ee: the return from GitHub failed for an App (%s)", type(exc).__name__)
        note(problem="store_failed")
        return failed


def _exchange_and_store(roles: dict[str, Any], bid: str, want: dict[str, Any], owner: str, code: str, note: Any) -> str:
    failed = f"{PAGE}?apps=failed"
    doc, outcome = _exchange(code)
    if doc is None:
        # no_answer: the person pressed Create, so the App most likely exists, and
        # its code may still be good for up to an hour: the page tells the person
        # to delete the App on GitHub now. refused: the code is used up or was
        # never good. unreadable: GitHub made the exchange and the key is lost.
        # In all three, which App was made is not known here.
        note(problem={"refused": "exchange_refused", "unreadable": "answer_unreadable"}.get(outcome, "exchange_failed"))
        return failed
    app_id, slug, pem, name = doc.get("id"), doc.get("slug"), doc.get("pem"), doc.get("name")
    made_by = (doc.get("owner") or {}).get("login") if isinstance(doc.get("owner"), dict) else None
    granted = doc.get("permissions")
    del doc  # from here on only the fields above; the answer itself is let go
    known = isinstance(app_id, int) and not isinstance(app_id, bool) and app_id > 0 \
        and isinstance(slug, str) and bool(_SLUG_RE.match(slug))
    # The App's real name: the person may have edited the proposed one on GitHub's
    # page (a taken name, #530). Without a usable name in the answer, the slug.
    real = name.strip() if isinstance(name, str) and _NAME_RE.match(name.strip()) else slug
    facts = {"app_id": app_id, "slug": slug, "name": real} if known else {}
    if not known or not isinstance(pem, str) or "PRIVATE KEY-----" not in pem:
        note(problem="answer_unreadable", **facts)
        return failed
    if not isinstance(made_by, str) or made_by.casefold() != owner.casefold():
        # Created under another account than the repository's owner: a private App
        # cannot be installed on this repository, and it is not what was asked for.
        note(problem="owner_differs", **facts)
        return failed
    if _more_than_asked(granted, want["role"]):
        note(problem="permissions_differ", **facts)
        return failed
    key_ref = vault = None
    try:
        key_ref, vault = _key_ref(roles, bid, want)
        # From GitHub's answer straight into storage. new_only: a credential or a
        # vault entry somebody made under this name meanwhile is not written over.
        setup.store_secret(key_ref, {"value": pem, **({"vault": vault} if vault else {})}, new_only=True)
        # After the store (storing drops what was recorded for the name): the app made this, not the person.
        ee_account_record.record_created(key_ref, created_by="app")
    except Exception as exc:  # noqa: BLE001 - whatever failed, the key is not kept
        # The type only: no text of a failure in the middle of handling a key.
        logger.error("issue-radar-ee: the key of a new GitHub App could not be stored (%s)", type(exc).__name__)
        if key_ref:
            _drop_key(key_ref, vault, pem)
        note(problem="store_failed", **facts)
        return failed
    finally:
        del pem
    note(key_ref=key_ref, **facts)
    return f"https://{setup.GITHUB_HOST}/apps/{quote(slug, safe='')}/installations/new"


def _drop_key(key_ref: str, vault: str | None, pem: str) -> None:
    """Remove what a failed store left here, and only that: the credential
    *key_ref* when the secret behind it is this key, and its vault entry when it
    holds this key. Best effort; a step failing does not stop the other."""
    try:
        roles = setup._load()
        # A stored secret is read back without its last line break.
        if key_ref in roles["credentials"] and (_stored_value(key_ref, roles) or "").strip() == pem.strip():
            setup.delete_credential(key_ref)
    except Exception as exc:  # noqa: BLE001
        logger.error("issue-radar-ee: a key that could not be stored was left behind as %s (%s)", key_ref, type(exc).__name__)
    if vault:
        try:
            from kiro_crew.config.paths import config_dir
            from kiro_crew.secrets import SecretVault

            held = SecretVault(config_dir()).get(vault)
            if held is not None and held.reveal().strip() == pem.strip():
                ee_connect._drop_vault_entry(setup._load(), vault)  # unless a credential names it
        except Exception as exc:  # noqa: BLE001
            logger.error("issue-radar-ee: a vault entry of a failed store was left behind (%s)", type(exc).__name__)


def _stored_value(ref: str, roles: dict[str, Any]) -> str | None:
    """The secret behind *ref* as it is stored, or ``None`` when it cannot be read."""
    try:
        return ee_creds._token(ref, roles, 300, depth=0).value
    except ee_creds.CredentialError:
        return None


async def handle(request: Any) -> Any:
    from aiohttp import web

    def go(where: str) -> Any:
        # Never JSON, never the code or the state; and no address of this request
        # is handed on to the next page.
        return web.Response(status=302, headers={"Location": where, "Cache-Control": "no-store",
                                                 "Referrer-Policy": "no-referrer"})

    op = "github_return"
    denied = await setup._gate(request, op)  # the owner's session; never a crew, an agent or an internal caller
    if denied is not None:
        return go(f"{PAGE}?apps=ignored")
    code, state = request.query.get("code"), request.query.get("state")
    who = str(request.get("user") or "")
    if not isinstance(code, str) or not _CODE_RE.match(code):
        setup._audit(op, "denied", error="no_code")
        return go(f"{PAGE}?apps=ignored")
    try:
        claim = await asyncio.to_thread(partial(gp.claim_state, state, who, request.cookies.get(gp.COOKIE)))
    except Exception as exc:  # noqa: BLE001 - a redirect whatever happened (the pass file could not be written)
        logger.error("issue-radar-ee: the return from GitHub could not read its state (%s)", type(exc).__name__)
        claim = None
    # The browser came back to the address the pass was started on, and nowhere else.
    if claim is not None and urlsplit(claim["origin"]).netloc.lower() != str(request.host or "").lower():
        claim = None
    if claim is None:
        setup._audit(op, "denied", error="state_refused")
        return go(f"{PAGE}?apps=ignored")

    session = request.cookies.get(gp.COOKIE)

    def run() -> str:
        with _LOCK:
            where = finish(claim, code)
        if where.startswith("https://"):
            # #531: the App is stored; the form page GitHub sends the person to after Install (the manifest's
            # setup_url) shows the next App's form. Never in the way of the redirect.
            try:
                gp.hand_out_next(claim["binding"], claim["key"], who, claim["origin"], session)
            except Exception as exc:  # noqa: BLE001 - the type only; the page then says to go back
                logger.error("issue-radar-ee: the next App's form was not made ready (%s)", type(exc).__name__)
        return where

    try:
        where = await asyncio.to_thread(run)
    except Exception as exc:  # noqa: BLE001 - a redirect whatever happened; the type only
        logger.error("issue-radar-ee: the return from GitHub failed (%s)", type(exc).__name__)
        where = f"{PAGE}?apps=failed"
    outcome = "success" if where.startswith("https://") else ("denied" if where.endswith("ignored") else "error")
    setup._audit(op, outcome, resources=f"{claim['binding']}:{claim['key']}")
    if not where.startswith("https://"):
        # Back on the app's page: which repository the pass was for, so the page
        # shows the outcome on that repository's block. The binding's id only; it
        # is known here because the state was this gateway's own.
        where += f"&binding={quote(claim['binding'], safe='')}"
    return go(where)


# ------------------------------------------------------------------ forget


def forget(body: dict[str, Any], _caller: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/github/pass/forget`` ``{binding, role}`` or ``{binding,
    crew: id}``: drop what the pass keeps about one App that is not in use (after
    the person deleted it on GitHub), so the pass creates it again. A key stored
    for it goes too. An App whose role has its account is not touched."""
    setup._only(body, ("binding", "role", "crew"))
    roles = setup._load()
    bid = body.get("binding")
    gp._github_binding(roles, bid)
    bid = str(bid)
    role, crew_id = body.get("role"), body.get("crew")
    if (role is None) == (crew_id is None):
        raise SetupError(400, "bad_request", "name one App: role or crew")
    key = role if role is not None else f"crew:{crew_id}"
    want = next((w for w in gp.wanted(roles, bid) if w["key"] == key), None)
    if want is None or not isinstance(key, str):
        raise SetupError(404, "app_not_found", "role or crew must name an App of this repository's pass")
    crew = want.get("crew")
    if ee_account_create._current(roles, bid, want["role"], crew["id"] if crew else None):
        raise SetupError(409, "app_in_use", "this App is the role's account; remove the account instead")

    def drop(doc: dict[str, Any]) -> Any:
        doc["states"] = {h: s for h, s in doc["states"].items() if (s.get("binding"), s.get("key")) != (bid, key)}
        return ((doc["bindings"].get(bid) or {}).get("apps") or {}).pop(key, None)

    with _LOCK:
        record = gp.change(drop) or {}
        _remove_key(record.get("key_ref"))
        with gp._LOCK:
            return gp.view(setup._load(), bid, gp._read())


def _remove_key(key_ref: Any) -> None:
    """Remove the key the pass stored under *key_ref*, with its vault entry,
    unless a credential names it as its key (then it is an account's)."""
    roles = setup._load()
    if not isinstance(key_ref, str) or key_ref not in roles["credentials"]:
        return
    if ee_account_record.get(key_ref).get("created_by") != "app":
        return  # not the key the app stored: somebody put a secret of their own under this name
    spec = roles["credentials"][key_ref]
    try:
        setup.delete_credential(key_ref)
        if spec.get("kind") == "crew-vault":
            ee_connect._drop_vault_entry(setup._load(), str(spec.get("name")))
    except SetupError:
        pass  # in use: an App that is a role's account keeps its key


def drop_binding(bid: str) -> None:
    """A binding was deleted: its pass goes with it. The records of its Apps, the
    forms that are out for them, and the keys stored for Apps that never became
    an account. A binding made again under the same id starts a new pass. Apps
    on GitHub are not touched (the app cannot delete one)."""
    def drop(doc: dict[str, Any]) -> dict[str, Any]:
        doc["states"] = {h: s for h, s in doc["states"].items() if s.get("binding") != bid}
        return doc["bindings"].pop(bid, None) or {}

    with _LOCK:
        if not gp.path().exists():
            return
        apps = (gp.change(drop).get("apps") or {})
        for record in apps.values():
            if isinstance(record, dict):
                _remove_key(record.get("key_ref"))


def register(app: Any) -> None:
    """Add the return and the forget route; ``routes._require_enabled`` runs them as ``operator``."""
    from . import routes

    app.router.add_get(f"{setup.BASE}{gp.RETURN_PATH}", routes._require_enabled(handle))
    app.router.add_post(f"{setup.BASE}/accounts/github/pass/forget",
                        routes._require_enabled(gp._route("github_pass_forget", forget, body=True)))


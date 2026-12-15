"""GitHub Apps for a repository, created in one pass through GitHub's App
Manifest flow: the pass and its start (``POST`` and ``GET /accounts/github/pass``).
Contract: ``docs/modules/identities.md``, "GitHub Apps the app creates".

A *pass* is what the gateway remembers per binding while the person creates the
Apps on github.com: which App each role (automation, triager, merger) and each
crew gets, whether it is created, installed or refused. It is kept in
``github-pass.json`` next to ``roles.json`` (0600), so a closed tab or a
restart continues where it stopped. The file holds no secret: an App's key goes
into the vault or a 0600 secret file (``ee_github_return``), and a ``state`` is
kept as its SHA-256 only.

Rules this module keeps:

* The manifest is built here, never by the page: name, the repository's address,
  a switched-off webhook, the return address, the form page as the address after
  Install (``setup_url``, #531), ``public: false``, no events, and
  the role's permissions from the one permission table (``ee_permissions``).
  A request names a binding and the address the dashboard is open at.
* The return address is the gateway's own return route on that address, and the
  address is accepted only when it is this very request's origin and is loopback
  or https. No other address can be put into a manifest.
* Each ``state`` is random, single-use, lives one hour and is bound to the owner
  who started the pass, to the browser it was started in (a cookie of this
  route, kept as its SHA-256), to the binding and to the App. Comparing is
  constant-time.
* Owner only and JSON only, like every setup route; not an agent route. A crew
  can never start a pass.
* The one read of GitHub here (is the repository's owner an organization?) carries the
  token the person stored at "Connect a repository" for the binding (``operator``), held to
  github.com, when the gateway has one; else none (#800). Without it, the read spends the
  machine's anonymous allowance of 60 calls an hour, which other tools on the same public
  address may have used up. An allowance used up is ``github_rate_limited`` with the reset
  time, never "GitHub did not answer".
* The manifest goes to github.com as a form, and the dashboard's own pages may
  send a form only to the gateway (the core's ``form-action 'self'``, which an
  empty tab opened by a page inherits). So the form is a page of its own
  (``GET /accounts/github/form``): no script, one button, its one style block,
  and its own policy that lets it send a form to github.com and nowhere else. The core's policy is
  not changed: its middleware sets a policy only on a response that has none.
  The form that is out is kept for that page in this process's memory (the
  gateway is one process); a ``state`` is still written down as its SHA-256 only.

Nothing in this module was tried on github.com: what GitHub accepts and answers
is from its documentation and from one manual run of the same flow.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import html
import http.client
import ipaddress
import json
import re
import secrets
import threading
import time
import urllib.error
from functools import partial
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, urlsplit

from . import ee_account_create, ee_account_record, ee_connect, ee_creds, ee_permissions, ee_repo_state, identity
from . import ee_setup_routes as setup
from .ee_setup_routes import SetupError

FILE = "github-pass.json"
RETURN_PATH = "/accounts/github/return"
FORM_PATH = "/accounts/github/form"
#: #531: the look of the pass's pages, inline: nothing is loaded for it. The dashboard's font and spacing, one
#: centred column, the button as a primary button, light and dark by the system's setting.
STYLE = (":root{color-scheme:light dark;--bg:#fafafa;--fg:#1f2328;--muted:#59636e;--line:#d1d9e0;--action:#7c3aed;"
         "--on-action:#fff}"
         "@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--fg:#e6edf3;--muted:#9198a1;--line:#3d444d;"
         "--action:#7c3aed}}"
         "body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.55 ui-sans-serif,system-ui,-apple-system,"
         "'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif}"
         "main{max-width:34rem;margin:12vh auto;padding:0 1.25rem}"
         ".step{margin:0 0 .25rem;color:var(--muted);font-size:12px;font-weight:600;letter-spacing:.02em}"
         "h1{margin:0 0 .75rem;font-size:20px;font-weight:600;line-height:1.3}"
         "p{margin:.6rem 0}.note{color:var(--muted);font-size:13px}"
         ".done{padding:.6rem .8rem;border:1px solid var(--line);border-radius:8px}"
         "button{margin:.4rem 0;padding:.5rem 1rem;border:1px solid var(--action);border-radius:8px;"
         "background:var(--action);color:var(--on-action);font:inherit;font-weight:600;cursor:pointer}"
         "button:hover{filter:brightness(1.08)}button:focus-visible{outline:2px solid var(--fg);outline-offset:2px}")
#: The form page's own policy: nothing loads, nothing runs, its one style block (by its hash), and a form goes
#: to github.com only.
FORM_CSP = ("default-src 'none'; style-src 'sha256-" + base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()
            + "'; form-action https://github.com; base-uri 'none'; frame-ancestors 'none'")
#: Every answer of the form page carries these, with or without a form.
#: ``strict-origin``, not ``no-referrer``: with no referrer the browser sends ``Origin: null`` with the form, which
#: GitHub is not known to take. This sends the gateway's origin only (no path, no query), which GitHub gets in
#: the manifest's return address anyway; the ``state`` is not in this page's address under any policy.
FORM_HEADERS = {"Content-Security-Policy": FORM_CSP, "Cache-Control": "no-store", "Referrer-Policy": "strict-origin",
                "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff",
                # A page that opened this address keeps no handle on the tab.
                "Cross-Origin-Opener-Policy": "same-origin"}
#: GitHub's "new App" page of an account or of an organization, and nothing else on github.com.
_NEW_APP_PATH = re.compile(r"/(?:organizations/[A-Za-z0-9-]{1,39}/)?settings/apps/new\Z")
#: How long the person has between "Create the Apps" and GitHub's return.
STATE_TTL_SECS = 3600
#: The cookie that ties a ``state`` to the browser the pass was started in.
COOKIE = "ee_github_pass"
#: How long an App counts as "being created right now" after its return began.
EXCHANGE_SECS = 120
#: GitHub: an App's name is at most 34 characters and unique on all of GitHub.
MAX_NAME = 34
#: The webhook is off; GitHub still wants an address in the manifest. Never called.
HOOK_PLACEHOLDER = "https://example.invalid/no-webhook"
STATES = ("todo", "not_finished", "waiting_install", "waiting_owner", "refused_all_repos", "refused_other_repo",
          "ready", "key_lost")
#: Why an App that exists on GitHub cannot be used here (``state: key_lost``).
PROBLEMS = ("exchange_failed", "exchange_refused", "answer_unreadable", "owner_differs", "permissions_differ",
            "store_failed", "app_refused", "key_missing")
_LOGIN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?\Z")
_LOCK = threading.RLock()
#: The form that is out, per binding, for the form page: ``{state_hash, owner, session, project, action, manifest,
#: name}``. In memory only (a ``state`` is never written down as itself), so a restart ends it: the page starts
#: again. An entry goes when the next start replaces it or the form page finds it dead.
_FORMS: dict[str, dict[str, str]] = {}


def path() -> Path:
    return ee_creds.roles_path().with_name(FILE)


# ------------------------------------------------------------------ the file


def _read() -> dict[str, Any]:
    """The pass file. Missing or damaged: an empty one (every App reads as not
    created yet; an App that does exist on GitHub is then created under a new
    name, never guessed at)."""
    try:
        doc = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict):
        doc = {}
    for key in ("bindings", "states"):
        if not isinstance(doc.get(key), dict):
            doc[key] = {}
    return doc


def _keep_damaged() -> None:
    """A pass file that is there and cannot be read is moved aside before it is
    written over: it may be the only place that names an App's key."""
    p = path()
    if not p.exists():
        return
    try:
        ok = isinstance(json.loads(p.read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        ok = False
    if not ok:
        with contextlib.suppress(OSError):
            p.replace(p.with_name(FILE + ".damaged"))


def _write(doc: dict[str, Any]) -> None:
    ee_creds._write_private(path(), json.dumps({**doc, "version": 1}, indent=2, sort_keys=True) + "\n")


def change(fn: Callable[[dict[str, Any]], Any]) -> Any:
    """Read the pass file, apply *fn*, write it; under the lock. Expired states go."""
    with _LOCK:
        _keep_damaged()
        doc = _read()
        now = setup._now()
        doc["states"] = {h: s for h, s in doc["states"].items()
                         if isinstance(s, dict) and now - float(s.get("at") or 0) < STATE_TTL_SECS}
        result = fn(doc)
        _write(doc)
        return result


def app_record(doc: dict[str, Any], bid: str, key: str) -> dict[str, Any]:
    """The record of one App of binding *bid* (made when missing). *key* is the
    role, or ``crew:<id>``."""
    apps = doc["bindings"].setdefault(bid, {}).setdefault("apps", {})
    if not isinstance(apps.get(key), dict):
        apps[key] = {}
    return apps[key]


#: A GitHub App's slug as it appears in its bot login (``<slug>[bot]``).
_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,33}\Z")


def permissions_url(bid: str, project: str, login: Any) -> str | None:
    """The page on github.com where the App behind bot *login* is given more rights
    (#570): its settings' Permissions and events. Whether the App belongs to an
    organization is taken from this pass (the App's own record, else the binding's,
    which the pass asked of GitHub for the repository's owner *project*). ``None``
    when it is not known or *login* is no App's: nothing is guessed."""
    slug = login.removesuffix("[bot]") if isinstance(login, str) and login.endswith("[bot]") else ""
    if not _SLUG.match(slug):
        return None
    entry = _read()["bindings"].get(bid)
    entry = entry if isinstance(entry, dict) else {}
    apps = entry.get("apps") if isinstance(entry.get("apps"), dict) else {}
    app = next((a for a in apps.values() if isinstance(a, dict) and a.get("slug") == slug), {})
    if isinstance(app.get("organization"), bool) and isinstance(app.get("owner"), str) and app["owner"]:
        organization, owner = app["organization"], app["owner"]
    elif isinstance(entry.get("organization"), bool) and "/" in project:
        organization, owner = entry["organization"], project.split("/", 1)[0]
    else:
        return None
    base = (f"https://{setup.GITHUB_HOST}/organizations/{quote(owner, safe='')}/settings/apps"
            if organization else f"https://{setup.GITHUB_HOST}/settings/apps")
    return f"{base}/{quote(slug, safe='')}/permissions"


def key_refs(roles: dict[str, Any]) -> set[str]:
    """The references of the keys stored for the Apps of a pass of a repository
    that is still connected. They are keys, not accounts (``GET /accounts``
    leaves them out). The key of a pass whose repository is gone is not hidden:
    it shows there as a secret nothing uses."""
    with _LOCK:
        doc = _read()
    return {str(app["key_ref"]) for bid, b in doc["bindings"].items() if isinstance(b, dict) and bid in roles["bindings"]
            for app in (b.get("apps") or {}).values() if isinstance(app, dict) and isinstance(app.get("key_ref"), str)}


# ------------------------------------------------------------------ states


def _hash(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8", "replace")).hexdigest()


def _issue_state(doc: dict[str, Any], bid: str, key: str, owner: str, origin: str, session: str) -> str:
    """A new ``state`` for one App. Earlier unused ones of that App stop working:
    one form is out at a time, the one the page just got."""
    doc["states"] = {h: s for h, s in doc["states"].items() if (s.get("binding"), s.get("key")) != (bid, key)}
    state = secrets.token_urlsafe(32)
    doc["states"][_hash(state)] = {"binding": bid, "key": key, "owner": owner, "origin": origin,
                                   "session": _hash(session), "at": setup._now()}
    return state


def claim_state(state: Any, owner: str, session: Any) -> dict[str, Any] | None:
    """Use up *state*: ``{binding, key, origin}`` when this gateway issued it to
    *owner*, in the browser that holds *session* (the pass cookie), within the
    last hour, and it was not used before; else ``None``. It is removed either
    way once found, so it works once. Every stored hash is compared, in constant
    time each."""
    if not isinstance(state, str) or not 20 <= len(state) <= 200 or not owner:
        return None
    want = _hash(state)
    browser = _hash(session if isinstance(session, str) else "")

    def take(doc: dict[str, Any]) -> dict[str, Any] | None:
        found = None
        for held in list(doc["states"]):
            if hmac.compare_digest(held, want):
                found = doc["states"].pop(held)
        if (found is None or not isinstance(session, str) or not session
                or not hmac.compare_digest(str(found.get("owner") or ""), owner)
                or not hmac.compare_digest(str(found.get("session") or ""), browser)):
            return None
        return {"binding": str(found.get("binding")), "key": str(found.get("key")), "origin": str(found.get("origin"))}

    return change(take)


# ------------------------------------------------------------------ what a pass is about


def _github_binding(roles: dict[str, Any], bid: Any) -> tuple[dict[str, Any], str, str]:
    """``(binding, owner, repo)`` of a GitHub binding, or the refusal."""
    binding = roles["bindings"].get(bid) if isinstance(bid, str) else None
    if binding is None:
        raise SetupError(404, "binding_not_found", "binding must name a connected repository's binding")
    forge = roles["forges"].get(binding.get("forge")) or {}
    if forge.get("kind") != "github":
        raise SetupError(409, "forge_unsupported", "GitHub Apps are created for repositories on github.com")
    owner, _, repo = str(binding.get("project") or "").partition("/")
    if not _LOGIN_RE.match(owner) or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", repo):
        raise SetupError(409, "forge_unsupported", "the binding does not name a GitHub repository as owner/name")
    return binding, owner, repo


def wanted(roles: dict[str, Any], bid: str) -> list[dict[str, Any]]:
    """The Apps a repository needs, in the order they are created: one per machine
    role, then one per crew. ``{key, role, crew?}``."""
    binding = roles["bindings"][bid]
    owner, _, repo = str(binding.get("project") or "").partition("/")
    out: list[dict[str, Any]] = [{"key": role, "role": role} for role in ee_repo_state.STEP_ROLES]
    for crew in ee_repo_state._crews({"provider": "github", "host": setup.GITHUB_HOST, "owner": owner, "repo": repo}):
        if isinstance(crew.get("id"), str) and setup.CREW_ID_RE.match(crew["id"]):
            out.append({"key": f"crew:{crew['id']}", "role": ee_permissions.CREW,
                        "crew": {"id": crew["id"], "name": str(crew.get("name") or crew["id"])}})
    return out


def app_name(owner: str, repo: str, role: str, crew: dict[str, Any] | None = None) -> str:
    """``<owner>-ee-<repo>-<role>`` (a crew: ``<owner>-ee-<repo>-crew-<name>``),
    at most 34 characters. App names are unique on all of GitHub, so the repository
    is in the name: a second repository of the same owner gets Apps of its own (#530).
    #689: the owner's and the repository's parts are cut to fit the longest role
    (``automation``), the owner's first, so every App of one repository, a crew's
    too, has the same ``<owner>-ee-<repo>-`` and the bots read as one set on a pull
    request; before, each role's name was cut to fit itself, and the three differed
    (``...-col-automation``, ``...-coldte-triager``, ``...-coldtes-merger``). A role is
    kept whole; a crew's ``crew-<name>`` is cut to what is left, and a cut one ends in
    four hex characters of the crew's id, so two crews never share a name. The person can still
    edit the name on GitHub's page; the name GitHub answers is the one stored
    (ee_github_return).
    #753: a cut repository part ends in four hex characters of the owner and the whole
    repository name, so two repositories of one owner whose names start alike
    (``cold704new``, ``cold704rw4``) keep two sets of names; GitHub refused the second
    set with "Name is already taken". Every App of the repository gets the same mark,
    so the #689 rule holds."""
    room = MAX_NAME - len("-ee--") - max(len(r) for r in ee_repo_state.STEP_ROLES)
    whole = ee_account_create._slug(repo) or "x"
    head = ee_account_create._slug(owner)[:max(1, room - len(whole))].rstrip("-") or "x"
    rest = whole[:max(1, room - len(head))].rstrip("-") or "x"
    if rest != whole:
        mark = hashlib.sha256(f"{owner}/{repo}".lower().encode()).hexdigest()[:4]
        rest = f"{whole[:max(1, room - len(head) - len(mark) - 1)].rstrip('-') or 'x'}-{mark}"
    prefix = f"{head}-ee-{rest}-"
    room = MAX_NAME - len(prefix)
    if not crew:
        return prefix + role
    tail = f"crew-{ee_account_create._slug(crew['name'])}"
    if len(tail) > room:
        # Cut: two crews whose names start alike would get one name, which GitHub refuses (names
        # are unique on all of GitHub). Four hex characters of the crew's id keep them apart.
        mark = hashlib.sha256(str(crew.get("id") or crew["name"]).encode()).hexdigest()[:4]
        tail = f"{tail[:room - len(mark) - 1].rstrip('-')}-{mark}"
    return prefix + tail


def permissions(role: str) -> dict[str, str]:
    """The manifest's ``default_permissions`` of a role: the one table's row, with
    the Metadata read GitHub gives every App spelled out. The merger's App is made
    with its row's ``factory`` option: the merger is the repository's own factory
    merger, whose every run fails with fewer rights."""
    return {"metadata": ee_permissions.READ, **ee_permissions.github_with(role, ee_permissions.FACTORY_OPTION)}


def manifest(owner: str, repo: str, name: str, role: str, origin: str, binding: str = "") -> dict[str, Any]:
    """The App manifest GitHub is sent: exactly these fields. ``setup_url`` (#531): where GitHub sends the
    person after Install, the form page of the binding, which shows the next App's form."""
    return {
        "name": name,
        "url": f"https://{setup.GITHUB_HOST}/{owner}/{repo}",
        "hook_attributes": {"url": HOOK_PLACEHOLDER, "active": False},
        "redirect_url": f"{origin}{setup.BASE}{RETURN_PATH}",
        "setup_url": f"{origin}{setup.BASE}{FORM_PATH}?binding={quote(binding, safe='')}",
        "public": False,
        "default_permissions": permissions(role),
        "default_events": [],
    }


def form_action(owner: str, organization: bool, state: str) -> str:
    """Where the page posts the manifest: the account's or the organization's
    "new App" page. A private App can be installed only on the account that owns
    it, so the App is made under the repository's owner."""
    base = (f"https://{setup.GITHUB_HOST}/organizations/{quote(owner, safe='')}/settings/apps/new" if organization
            else f"https://{setup.GITHUB_HOST}/settings/apps/new")
    return f"{base}?state={quote(state, safe='')}"


#: #800: GitHub's hourly allowance is used up (its 403 or 429 with ``X-RateLimit-Remaining: 0``).
RATE_LIMITED = "github_rate_limited"


def _owner_token(bid: str) -> str | None:
    """The token the person stored for *bid* at "Connect a repository" (``operator``), held to
    github.com, or ``None``: no such account here, or it cannot be read (#800). The read then
    goes without one, as before."""
    try:
        ref = identity.credential_for(setup.GITHUB_HOST, identity.OPERATOR, bid)
        if not ref:
            return None
        return ee_creds.token(ref, for_host=setup.GITHUB_HOST).value
    except ee_creds.CredentialError:
        return None


def _rate_limited(exc: urllib.error.HTTPError, with_token: bool) -> SetupError | None:
    """#800: the refusal for a 403 or 429 that says the hourly allowance is used up, with the
    reset time (``X-RateLimit-Reset``, seconds since 1970) as ``resets_at`` (UTC, ISO 8601 with a
    ``Z``) and whose allowance it was (``limit``: ``token`` or ``address``); else ``None``."""
    headers = exc.headers if exc.headers is not None else {}
    if exc.code not in (403, 429) or str(headers.get("X-RateLimit-Remaining") or "").strip() != "0":
        return None
    extra: dict[str, Any] = {"limit": "token" if with_token else "address"}
    whose = "of your token" if with_token else "of this machine's address"
    try:
        reset = int(str(headers.get("X-RateLimit-Reset") or "").strip())
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(reset))
    except (ValueError, OverflowError, OSError):
        at = ""
    if at:
        extra["resets_at"] = at
    return SetupError(429, RATE_LIMITED, f"GitHub's hourly limit of calls {whose} is used up"
                      + (f"; it resets at {at[11:16]} UTC" if at else ""), extra)


def _owner_is_organization(owner: str, bid: str | None = None) -> bool:
    """Whether the repository's owner is an organization (public data), asked of GitHub with
    the binding's ``operator`` token when there is one (:func:`_owner_token`), else without a
    credential. A token GitHub refuses (401) is not used again for this read: it is asked once
    more without one. An allowance used up is ``github_rate_limited`` (:func:`_rate_limited`)."""
    url = f"{ee_creds.GITHUB_API}/users/{quote(owner, safe='')}"
    base = {"Accept": "application/vnd.github+json", "User-Agent": "issue-radar-ee"}
    tok = _owner_token(bid) if bid else None
    try:
        try:
            _status, _headers, raw = setup._http_get(url, {**base, "Authorization": f"Bearer {tok}"} if tok else base)
        except urllib.error.HTTPError as exc:
            if not (tok and exc.code == 401):
                raise
            tok = None
            _status, _headers, raw = setup._http_get(url, base)
        kind = json.loads(raw.decode("utf-8")).get("type")
    except urllib.error.HTTPError as exc:
        limited = _rate_limited(exc, bool(tok))
        if limited is not None:
            raise limited from None
        raise SetupError(502, "forge_error", f"github.com answered HTTP {exc.code} reading who owns the repository") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError, AttributeError) as exc:
        raise SetupError(502, "forge_error", f"cannot read who owns the repository ({type(exc).__name__})") from None
    if kind not in ("User", "Organization"):
        raise SetupError(502, "forge_error", "github.com did not say whether the repository's owner is an organization")
    return kind == "Organization"


# ------------------------------------------------------------------ the return address


def _loopback(host: str) -> bool:
    if host == "localhost":
        return True
    with contextlib.suppress(ValueError):
        return ipaddress.ip_address(host).is_loopback
    return False


def check_origin(origin: Any, caller: dict[str, Any]) -> str:
    """*origin* (the address the dashboard is open at) as it goes into the
    manifest, or the refusal ``return_address_refused``.

    It must be a bare origin, the origin of this very request (the browser's own
    ``Origin`` header when it sent one, and the ``Host`` the request came to), and
    either loopback or https: GitHub is known to send a browser back to
    ``http://127.0.0.1:<port>``; a plain-http address of another kind is not
    known to work, and the return carries a one-time code."""
    refused = SetupError(400, "return_address_refused",
                         "open this dashboard through http://127.0.0.1:<port> or an https address to create the Apps")
    if not isinstance(origin, str) or len(origin) > 300:
        raise refused
    try:
        parts = urlsplit(origin)
        host = parts.hostname or ""
        parts.port  # noqa: B018 - a port that is not a number raises here
    except ValueError:
        raise refused from None
    netloc = parts.netloc
    if (parts.scheme not in ("http", "https") or not host or origin != f"{parts.scheme}://{netloc}"
            or "@" in netloc or not re.fullmatch(r"[A-Za-z0-9.\-\[\]:]+", netloc)):
        raise refused
    sent = caller.get("origin")
    if (sent and sent != origin) or netloc.lower() != str(caller.get("host") or "").lower():
        raise refused
    if not _loopback(host) and parts.scheme != "https":
        raise refused
    return origin


# ------------------------------------------------------------------ the view


def exchanging(app: dict[str, Any]) -> bool:
    """Whether the App's return from GitHub is being handled right now."""
    at = app.get("exchanging_at")
    return isinstance(at, (int, float)) and not isinstance(at, bool) and 0 <= setup._now() - at < EXCHANGE_SECS


def _state_of(app: dict[str, Any], current: str | None, pending: bool) -> str:
    if current:
        return "ready"
    if app.get("problem"):
        return "key_lost"
    if exchanging(app):
        return "not_finished"
    if app.get("app_id"):
        install = app.get("install")
        return install if install in ("waiting_owner", "refused_all_repos", "refused_other_repo") else "waiting_install"
    return "not_finished" if pending else "todo"


def view(roles: dict[str, Any], bid: str, doc: dict[str, Any]) -> dict[str, Any]:
    """The pass of binding *bid* as the page shows it. No forge call, no secret."""
    rows = _rows(roles, bid, doc)
    apps = [row for _key, row in rows]
    return {"binding": bid, "created": sum(1 for a in apps if a["state"] not in ("todo", "not_finished")),
            "total": len(apps), "apps": apps}


def _rows(roles: dict[str, Any], bid: str, doc: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """``(the App's key in the pass, its row for the page)`` per App, in order."""
    _binding, owner, repo = _github_binding(roles, bid)
    apps_doc = (doc["bindings"].get(bid) or {}).get("apps") or {}
    pending = {(s.get("binding"), s.get("key")) for s in doc["states"].values()}
    records = ee_account_record.read()
    apps = []
    for want in wanted(roles, bid):
        app = apps_doc.get(want["key"]) if isinstance(apps_doc.get(want["key"]), dict) else {}
        crew = want.get("crew")
        current = ee_account_create._current(roles, bid, want["role"], crew["id"] if crew else None)
        state = _state_of(app, current, (bid, want["key"]) in pending)
        slug = app.get("slug") if isinstance(app.get("slug"), str) else None
        row: dict[str, Any] = {
            "role": want["role"], **({"crew": crew} if crew else {}),
            "name": str(app.get("name") or app_name(owner, repo, want["role"], crew)),
            "permissions": ee_permissions.github_line(
                ee_permissions.github_with(want["role"], ee_permissions.FACTORY_OPTION)),
            "state": state,
        }
        check = (records.get(current) or {}).get("check") if current else None
        login = (check or {}).get("login") if current else (f"{slug}[bot]" if slug else None)
        if isinstance(login, str) and login:
            row["login"] = login
        if slug and state != "ready":
            row["install_url"] = f"https://{setup.GITHUB_HOST}/apps/{quote(slug, safe='')}/installations/new"
            row["settings_url"] = (
                f"https://{setup.GITHUB_HOST}/organizations/{quote(str(app.get('owner')), safe='')}/settings/apps/"
                f"{quote(slug, safe='')}" if app.get("organization") else
                f"https://{setup.GITHUB_HOST}/settings/apps/{quote(slug, safe='')}")
        if state == "key_lost" and app.get("problem") in PROBLEMS:
            row["problem"] = app["problem"]
            # Where the person finds the App to delete it, also when which App it is is not known.
            row["apps_url"] = (f"https://{setup.GITHUB_HOST}/organizations/{quote(owner, safe='')}/settings/apps"
                               if app.get("organization") else f"https://{setup.GITHUB_HOST}/settings/apps")
        if state == "refused_other_repo" and isinstance(app.get("other_repos"), list):
            row["other_repos"] = [r for r in app["other_repos"] if isinstance(r, str)][:20]
        if isinstance(app.get("at"), str):
            row["at"] = app["at"]
        apps.append((want["key"], row))
    return apps


def get_pass(query: dict[str, Any], _caller: dict[str, Any]) -> dict[str, Any]:
    """``GET /accounts/github/pass?binding=``: the pass as it stands. The page
    polls it; each poll also asks GitHub, at most every few seconds per App,
    whether a created App is installed by now (``ee_github_install.look``)."""
    from . import ee_github_install  # imports this module

    roles = setup._load()
    bid = query.get("binding")
    _github_binding(roles, bid)
    ee_github_install.look(roles, str(bid))
    with _LOCK:
        return view(setup._load(), str(bid), _read())


def start(body: dict[str, Any], caller: dict[str, Any]) -> dict[str, Any]:
    """``POST /accounts/github/pass`` ``{binding, origin}``: start the pass or go
    on with it. The answer is the pass, plus ``next``: the form the page submits
    to github.com for the first App that is not created yet. Nothing is created
    by this call; the person creates each App on GitHub's own page."""
    setup._only(body, ("binding", "origin"))
    roles = setup._load()
    bid = body.get("binding")
    _binding, owner, repo = _github_binding(roles, bid)
    bid = str(bid)
    origin = check_origin(body.get("origin"), caller)
    who = str(caller.get("user") or "")
    if not who:
        raise SetupError(403, "owner_only", "the setup routes are for the gateway owner only")
    if not setup._can_sign_app_jwt():
        raise SetupError(409, "github_app_unsupported",
                         "this gateway's Python cannot sign for a GitHub App (PyJWT with cryptography is missing)")
    session = caller.get("session")
    if not isinstance(session, str) or not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", session):
        # A new browser: the cookie the route sets with its answer.
        session = caller["set_session"] = secrets.token_urlsafe(32)

    def open_apps(doc: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        return _open_apps(roles, bid, doc)

    with _LOCK:
        doc = _read()
        todo = [row for _key, row in open_apps(doc)]
        known = (doc["bindings"].get(bid) or {}).get("organization")
    if todo and todo[0]["role"] == identity.MERGER and not ee_connect._has_vault():
        # The merger's key must be where no crew can read it; a file is not.
        raise SetupError(409, "no_vault", "this Kiro Crew has no secrets vault to keep the merger App's key in; "
                         "create the merger's App on GitHub and enter it by hand")
    organization = known if isinstance(known, bool) or not todo else _owner_is_organization(owner, bid)

    def go(doc: dict[str, Any]) -> dict[str, Any]:
        open_now = open_apps(doc)
        if not open_now:
            return view(roles, bid, doc)
        doc["bindings"].setdefault(bid, {})["organization"] = bool(organization)
        nxt = _hand_out(doc, roles, bid, open_now[0], owner, repo, bool(organization), who, origin, session)
        out = view(roles, bid, doc)  # after the state: the App now reads "not_finished"
        out["next"] = nxt
        return out

    return change(go)


def _open_apps(roles: dict[str, Any], bid: str, doc: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The Apps a form can be handed out for: not created, and not being created right now."""
    records = (doc["bindings"].get(bid) or {}).get("apps") or {}
    return [(key, row) for key, row in _rows(roles, bid, doc) if row["state"] in ("todo", "not_finished")
            and not exchanging(records.get(key) if isinstance(records.get(key), dict) else {})]


def _hand_out(doc: dict[str, Any], roles: dict[str, Any], bid: str, app: tuple[str, dict[str, Any]], owner: str,
              repo: str, organization: bool, who: str, origin: str, session: str, after: str = "") -> dict[str, str]:
    """A form for *app*: its one-time state, and what the form page of this browser shows (replaced by the next
    hand-out, like the state). *after*: the App just finished, which the page names above it (#531)."""
    key, first = app
    record = app_record(doc, bid, key)
    record.update(name=first["name"], owner=owner, organization=organization)
    state = _issue_state(doc, bid, key, who, origin, session)
    nxt = {"action": form_action(owner, organization, state),
           "manifest": json.dumps(manifest(owner, repo, first["name"], first["role"], origin, bid)),
           "state": state}
    keys = [k for k, _row in _rows(roles, bid, doc)]
    _FORMS[bid] = {"state_hash": _hash(state), "owner": who, "session": _hash(session), "name": first["name"],
                   "project": f"{owner}/{repo}", "action": nxt["action"], "manifest": nxt["manifest"],
                   "index": str(keys.index(key) + 1 if key in keys else 1), "total": str(len(keys)), "after": after}
    return nxt


def hand_out_next(bid: str, key: str, who: str, origin: str, session: Any) -> None:
    """#531: after GitHub's return stored the App of *key* (the one GET that changes anything, under its
    used-up state), the next App's form is made ready for the same owner and browser, so the form page GitHub
    sends the person to after Install (``setup_url``) shows it. Nothing for an App that cannot be created
    here now (the merger without a vault, the owner's kind unknown): the page then says to go back."""
    if not who or not isinstance(session, str) or not session:
        return
    roles = setup._load()
    _binding, owner, repo = _github_binding(roles, bid)

    def go(doc: dict[str, Any]) -> None:
        _FORMS.pop(bid, None)  # the form that was out was this App's: used up
        organization = (doc["bindings"].get(bid) or {}).get("organization")
        after = str((((doc["bindings"].get(bid) or {}).get("apps") or {}).get(key) or {}).get("name") or "")
        open_now = _open_apps(roles, bid, doc)
        if not open_now or not isinstance(organization, bool):
            return
        if open_now[0][1]["role"] == identity.MERGER and not ee_connect._has_vault():
            return
        _hand_out(doc, roles, bid, open_now[0], owner, repo, organization, who, origin, session, after)

    with _LOCK:
        change(go)


# ------------------------------------------------------------------ the form page


def _github_action(action: str) -> bool:
    """Whether *action* is GitHub's "new App" page: https, github.com itself, no user part, no port."""
    try:
        parts = urlsplit(action)
        return (parts.scheme == "https" and parts.hostname == setup.GITHUB_HOST and parts.port is None
                and "@" not in parts.netloc and bool(_NEW_APP_PATH.match(parts.path)))
    except ValueError:
        return False


def _page(title: str, body: str, step: str = "") -> str:
    """One page of the pass: its style inline (``STYLE``, allowed by its hash), *step* ("App 2 of 3") above the
    heading."""
    above = f'<p class="step">{html.escape(step)}</p>\n' if step else ""
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="color-scheme" content="light dark">\n'
            f"<title>{html.escape(title)}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n<main>\n{above}"
            f"<h1>{html.escape(title)}</h1>\n{body}\n</main>\n</body>\n</html>\n")


def form_page(query: dict[str, Any], caller: dict[str, Any]) -> tuple[int, str]:
    """``GET /accounts/github/form?binding=``: ``(status, HTML)`` of the page that
    carries the manifest form of the App whose form is out. It changes nothing:
    the form is the one the last start made for this browser (the pass cookie)
    and this owner, and it is shown only while its ``state`` is still unused and
    its App is still to be created. Anything else gets a page without a form."""
    gone = (409, _page("This form is no longer good",
                       "<p>Go back to Issue Radar and press the button there again.</p>"))
    try:
        roles = setup._load()
        _binding, owner, repo = _github_binding(roles, query.get("binding"))
    except SetupError as exc:
        return exc.status, _page("There is no GitHub App to create here", "<p>Go back to Issue Radar.</p>")
    bid = str(query.get("binding"))
    session = caller.get("session")
    who = str(caller.get("user") or "")
    with _LOCK:
        form = _FORMS.get(bid)
        if form is None:
            rows = _rows(roles, bid, _read())
            if rows and not [row for _key, row in rows if row["state"] in ("todo", "not_finished")]:
                # #531: GitHub sent the person here after the last Install: nothing is left to create.
                return 200, _page(f"All {len(rows)} GitHub Apps are created",
                                  "<p>You can close this tab and go back to Issue Radar.</p>")
            return gone
        doc = _read()
        held = doc["states"].get(form["state_hash"]) or {}
        row = dict(_rows(roles, bid, doc)).get(str(held.get("key"))) or {}
        if (held.get("binding") != bid or setup._now() - float(held.get("at") or 0) >= STATE_TTL_SECS
                or row.get("state") not in ("todo", "not_finished") or form["project"] != f"{owner}/{repo}"):
            # Used, replaced, an hour old, its App set, or the binding names another repository by now:
            # nobody can use it any more, so it is not kept either.
            _FORMS.pop(bid, None)
            return gone
        if (not who or not isinstance(session, str) or not session
                or not hmac.compare_digest(form["owner"], who)
                or not hmac.compare_digest(form["session"], _hash(session))):
            return gone  # somebody else's, or another browser's: kept for the one who started it
    if not _github_action(form["action"]):  # built here from fixed parts; checked all the same
        return 500, _page("This form cannot be sent", "<p>Go back to Issue Radar.</p>")
    name = html.escape(form["name"])
    after = (f'<p class="done"><b>{html.escape(form["after"])}</b> is created.</p>\n'
             if form.get("after") else "")
    return 200, _page(f"Create the GitHub App {form['name']}", after + (
        f"<p>The button sends the settings of <b>{name}</b> to github.com. Nothing is created yet: "
        "GitHub shows them on its own page, where you press <b>Create GitHub App</b>.</p>\n"
        f'<form method="post" action="{html.escape(form["action"], quote=True)}">\n'
        f'<input type="hidden" name="manifest" value="{html.escape(form["manifest"], quote=True)}">\n'
        '<button type="submit">Continue on github.com</button>\n</form>\n'
        '<p class="note">This form is good once and for one hour. You can close this tab and start again from '
        "Issue Radar at any time.</p>"), step=f"App {form.get('index') or 1} of {form.get('total') or 1}")


async def form_route(request: Any) -> Any:
    """The form page, for the gateway owner only. Its own headers; the core adds a policy only where none is set."""
    from aiohttp import web

    denied = await setup._gate(request, "github_pass_form")
    if denied is not None:
        return denied
    status, page = await asyncio.to_thread(partial(form_page, dict(request.query), caller_of(request)))
    if status == 200 and "<form " in page:
        # A form with a one-time state was handed out; the "All are created" page (#531) carries none.
        setup._audit("github_pass_form", "success")
    return web.Response(status=status, text=page, content_type="text/html", charset="utf-8", headers=FORM_HEADERS)


# ------------------------------------------------------------------ routes


def caller_of(request: Any) -> dict[str, Any]:
    """What a pass route reads of the request besides its body: the owner's
    subject, and where the request came to and from."""
    return {"user": str(request.get("user") or ""), "host": str(request.host or ""),
            "origin": str(request.headers.get("Origin") or ""), "session": request.cookies.get(COOKIE)}


def _route(op: str, fn: Callable[[dict[str, Any], dict[str, Any]], Any], *, body: bool):
    async def handle(request: Any) -> Any:
        from aiohttp import web

        denied = await setup._gate(request, op)  # the owner only; never a crew, an agent or an internal caller
        if denied is not None:
            return denied
        try:
            args = await setup._body(request) if body else dict(request.query)
            caller = caller_of(request)
            result = await asyncio.to_thread(partial(fn, args, caller))
        except SetupError as exc:
            setup._audit(op, "denied" if exc.status < 500 else "error", error=exc.code)
            return setup._err(exc.status, exc.code, exc.message, exc.extra)
        if request.method != "GET":
            setup._audit(op, "success")
        response = web.json_response(result)
        if caller.get("set_session"):
            # Ties the states of this pass to this browser. Not readable by a page's
            # script; sent back on GitHub's return (a top-level navigation).
            response.set_cookie(COOKIE, caller["set_session"], max_age=STATE_TTL_SECS, httponly=True, samesite="Lax",
                                secure=str(args.get("origin") or "").startswith("https://"),
                                path=f"{setup.BASE}/accounts/github")
        return response

    handle.__name__ = f"setup_{op}"
    return handle


def register(app: Any) -> None:
    """Add the pass routes; ``routes._require_enabled`` runs them as ``operator``."""
    from . import routes

    app.router.add_post(f"{setup.BASE}/accounts/github/pass",
                        routes._require_enabled(_route("github_pass_start", start, body=True)))
    app.router.add_get(f"{setup.BASE}/accounts/github/pass",
                       routes._require_enabled(_route("github_pass_get", get_pass, body=False)))
    app.router.add_get(f"{setup.BASE}{FORM_PATH}", routes._require_enabled(form_route))


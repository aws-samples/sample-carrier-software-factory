"""Connecting a repository in one call (``POST /repos/connect``) and the preview
the connect dialog shows before it (``POST /repos/connect/preview``).

Both are setup routes: owner only, JSON only, registered in
``ee_setup_routes.ROUTES``. Contract: ``docs/modules/config.md``, "Connecting a
repository".

Security:

* The address decides the code host. A token is stored and sent only after the
  host passed the same allowlist every other setup route applies
  (``ee_setup_routes._forge_host_allowed``).
* The operator's token arrives once, in the request body, and is never logged,
  echoed or put into an error: an address that carries a user name or a
  token-shaped string is refused with a fixed message, because the address
  parsers quote what they refuse; a query string and a fragment are dropped.
* The operator's token is a person's. It goes into Kiro Crew's vault
  (``store_secret`` with ``vault``), which the crews' sandbox does not show, as
  the merger's does: with it a crew could approve its own merge request as that
  person. Only a Kiro Crew without a vault gets a 0600 file, and then ``GET
  /setup/check`` warns ``operator_secret_crew_readable``.
* A connect that fails undoes what it wrote: the forge it created, the
  credential it stored (its vault entry or file included), the token's hold on
  the host and the connected-repository entry. The undo steps are in memory: a
  gateway stopped in the middle of a connect leaves what was written so far,
  visible in ``GET /credentials``.
* The preview answers logins and scopes, never a secret. It writes no setup
  state; what a token is limited to is read when the credential is verified
  (the preview verifies one that has no entry yet) and kept in
  ``token-scopes.json`` next to ``roles.json`` (0600).
"""

from __future__ import annotations

import contextlib
import json
import logging
import re
import threading
import urllib.error
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlparse

from . import ee_creds, ee_via, gitlab_client, identity, provider, store
from . import ee_setup_routes as setup
from .errors import ProviderCliError, RepoUrlError
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

MAX_URL = 2048
#: One connect at a time: two for the same repository must not both pick its ids.
_CONNECT_LOCK = threading.Lock()
_SCOPE_LOCK = threading.Lock()
_ADDRESS_HELP = ("give the https address of the repository page, for example "
                 "https://gitlab.example.com/group/project (no user name, token or ssh form)")


class Target(NamedTuple):
    kind: str  # "gitlab" | "github"
    host: str
    owner: str
    repo: str
    allowed: bool  # the host may be called (gitlab.com, github.com, or in dashboard.gitlab_hosts)

    @property
    def project(self) -> str:
        return f"{self.owner}/{self.repo}"

    @property
    def key(self) -> provider.RepoKey:
        return provider.RepoKey(provider=self.kind, host=self.host, owner=self.owner, repo=self.repo)


def parse_target(url: Any) -> Target:
    """The code host and repository a pasted address names. Nothing is called.

    A host that is not allowed yet still parses (``allowed`` False), so the
    preview can show "allow this address". Query and fragment are dropped."""
    if not isinstance(url, str) or not url.strip():
        raise SetupError(400, "bad_request", "url is required: " + _ADDRESS_HELP)
    url = url.strip()
    if len(url) > MAX_URL or setup.VALUE_SHAPED.search(url) or any(c.isspace() or ord(c) < 32 for c in url):
        raise SetupError(400, "bad_request", _ADDRESS_HELP)  # never echoed: it may hold a token
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        raise SetupError(400, "bad_request", _ADDRESS_HELP) from None
    if parsed.scheme != "https" or not host or parsed.username is not None or parsed.password is not None:
        raise SetupError(400, "bad_request", _ADDRESS_HELP)
    if not host.isascii():
        # A look-alike letter in a host name reads like the real one. The answer
        # carries the host exactly as it will be called, so it must be plain ASCII.
        raise SetupError(400, "bad_request", "the host name has letters outside ASCII; " + _ADDRESS_HELP
                         + ". Write an international name in its xn-- form")
    clean = f"https://{parsed.netloc}{parsed.path}"
    kind = provider._provider_for_url_host(host)
    try:
        if kind == provider.GITHUB:
            if port not in (None, 443):
                raise SetupError(400, "bad_request", _ADDRESS_HELP)
            key = provider.parse_repo_url(f"https://{host}{parsed.path}")
            return Target(provider.GITHUB, key.host, key.owner, key.repo, True)
        if kind != provider.GITLAB:
            raise SetupError(400, "forge_unsupported", "Issue Radar EE connects GitHub and GitLab repositories only")
        named = f"{host}:{port}" if port and port != 443 else host
        hosts = gitlab_client.allowed_hosts()
        if host in ("gitlab.com", "www.gitlab.com"):
            if named != host:  # the parser would read gitlab.com:8443 as gitlab.com
                raise SetupError(400, "bad_request", _ADDRESS_HELP)
            allowed = True
        else:
            allowed = named in hosts
        # Lexical only: the host is added for the parse, not to the allowlist.
        h, owner, repo = gitlab_client.parse_gitlab_repo_url(clean, allowed_hosts=hosts | {named})
        return _known_spelling(Target(provider.GITLAB, h, owner, repo, allowed))
    except RepoUrlError as exc:
        raise SetupError(400, "bad_request", str(exc)) from None


def _known_spelling(target: Target) -> Target:
    """GitLab paths are case-insensitive, the connected list and the bindings are
    not: an address that differs only in case from a repository the app already
    knows names that repository, in the spelling it is known by."""
    project = target.project.casefold()
    known = [f"{r.get('owner')}/{r.get('repo')}" for r in store.list_connected_repos()
             if isinstance(r, dict) and r.get("provider") == target.kind and r.get("host") == target.host]
    roles = ee_creds.load_roles()
    known += [str(b.get("project") or "") for b in roles["bindings"].values()
              if (roles["forges"].get(b.get("forge")) or {}).get("host") == target.host]
    for path in known:
        if path.casefold() == project and "/" in path:
            owner, repo = path.rsplit("/", 1)
            return target._replace(owner=owner, repo=repo)
    return target


def _forge_for(roles: dict[str, Any], target: Target) -> tuple[str | None, dict[str, Any] | None]:
    for fid, forge in sorted(roles["forges"].items()):
        if forge.get("host") == target.host:
            if forge.get("kind") != target.kind:
                raise SetupError(409, "config_invalid",
                                 f"forge {fid} is set up for {target.host} as {forge.get('kind')}, not {target.kind}")
            return fid, forge
    return None, None


def _new_id(text: str, taken: dict[str, Any]) -> str:
    """A reference-shaped id from *text* that is not in *taken*."""
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:56] or "repo"
    candidate, n = base, 1
    while candidate in taken:
        n += 1
        candidate = f"{base}-{n}"
    return candidate


def _connected(target: Target) -> bool:
    return store.is_repo_connected(target.owner, target.repo, provider=target.kind, host=target.host)


def _bound_and_connected(target: Target) -> tuple[str | None, bool]:
    """``(binding id or None, the repository is connected AND has a binding)``."""
    bid = identity.binding_for(target.host, target.project)
    return bid, bool(bid) and _connected(target)


# ------------------------------------------------------------------ connect


def _asks_sign_in(host: str) -> bool:
    """Whether *host*, asked directly and without a token, answers with a sign-in
    page or a redirect (#389): a GitLab behind single sign-on, which needs its
    local sign-in proxy. Anything else (GitLab's 401, nothing at all) is False."""
    try:
        _status, _headers, body = setup._http_get(f"https://{host}/api/v4/version", {})
    except ee_creds.RedirectRefused:
        return True
    except urllib.error.HTTPError as exc:
        try:
            answer = exc.read(64 * 1024) if exc.fp is not None else b""
        except OSError:
            answer = b""
        return exc.code < 500 and ee_via.is_page(answer)
    except Exception:  # noqa: BLE001 - unreachable or unreadable: not known to be a sign-in
        return False
    return ee_via.is_page(body)


def _checked_via(value: Any, target: Target) -> str:
    """The ``via`` of a connect body, checked, and answering as GitLab (#389)."""
    if target.kind != provider.GITLAB:
        raise SetupError(400, "config_invalid", "via is for a GitLab forge only")
    try:
        via = ee_via.check(value)
    except ValueError as exc:
        raise SetupError(400, "config_invalid", str(exc)) from None
    found = ee_via.reach(via)
    if found == ee_via.REACH_SIGN_IN:
        raise SetupError(502, ee_via.SIGN_IN_CODE, ee_via.sign_in_message(target.host))
    if found == ee_via.REACH_NONE:
        raise SetupError(502, "via_unreachable",
                         f"nothing answers at {via}: start the local sign-in proxy for {target.host}, then connect again")
    if found != ee_via.REACH_GITLAB:
        raise SetupError(502, "via_not_gitlab",
                         f"{via} did not answer as GitLab: check that it is the local sign-in proxy for {target.host}")
    return via


_FORGE_FIELDS = ("kind", "host", "roles", "fallback", "via", "git_ssh")


def _set_via(fid: str, forge: dict[str, Any], via: str | None) -> None:
    """Write *via* (``None``: none) on the stored forge *fid*, its other fields as they are."""
    setup.put_forge(fid, {**{k: forge[k] for k in _FORGE_FIELDS if k in forge}, "via": via})


def connect_repo(body: dict[str, Any]) -> dict[str, Any]:
    """``POST /repos/connect`` ``{url, operator_token?, via?}``: find or create the
    forge of the address, store and verify the operator's token when one is
    given, connect the repository and write its binding. The binding names no
    role of its own, so it uses the accounts already set for the code host.

    ``via`` (#389): the address of the local sign-in proxy of a GitLab behind single
    sign-on. It is checked as ``PUT /forges/{id}`` checks it, must answer as GitLab,
    and is stored on the forge before the token is verified through it. A GitLab
    without ``via`` that answers the connect with a sign-in page or a redirect is
    answered ``sign_in_page``, so the window can ask for that address.

    A repository that is connected without a binding gets its binding; one that
    is connected with a binding answers ``already_connected``. On any failure
    what this call wrote is undone."""
    setup._only(body, ("url", "operator_token", "via"))
    target = parse_target(body.get("url"))
    token = body.get("operator_token")
    if token is not None and (
        not isinstance(token, str) or not token.strip() or any(c.isspace() or ord(c) < 32 for c in token.strip())
        or len(token) > 4096
    ):
        raise SetupError(400, "bad_request", "operator_token must be one access token")
    if not target.allowed:
        raise SetupError(400, "forge_unsupported",
                         f"{target.host} is not gitlab.com and not in the dashboard.gitlab_hosts allowlist")
    with _CONNECT_LOCK, contextlib.ExitStack() as undo:
        roles = setup._load()
        fid, forge = _forge_for(roles, target)
        bid, done = _bound_and_connected(target)
        if done:
            raise SetupError(409, "already_connected", f"{target.project} on {target.host} is already connected")
        via = _checked_via(body["via"], target) if body.get("via") is not None else None
        try:
            return _connect(target, token, roles, fid, forge, bid, via, undo)
        except SetupError as exc:
            # #389: a GitLab behind single sign-on, asked directly, answers with its sign-in.
            if (exc.code == "forge_error" and target.kind == provider.GITLAB and via is None
                    and not (forge or {}).get("via") and _asks_sign_in(target.host)):
                raise SetupError(502, ee_via.SIGN_IN_PAGE_CODE, ee_via.asks_sign_in_message(target.host)) from None
            raise


def _connect(target: Target, token: Any, roles: dict[str, Any], fid: str | None,
             forge: dict[str, Any] | None, bid: str | None, via: str | None,
             undo: contextlib.ExitStack) -> dict[str, Any]:
    """The rest of :func:`connect_repo`, under its lock and its undo steps."""
    replaced: str | None = None
    replaced_spec: dict[str, Any] = {}
    if token is not None:
        replaced = ((forge or {}).get("roles") or {}).get(identity.OPERATOR)
        replaced_spec = roles["credentials"].get(replaced) or {}
        if _left_off(roles, forge, bid):
            # Left out on purpose (a config brought from another gateway): putting
            # the person's token here is a decision for the setup page or
            # ee-config, made knowingly, not a side effect of a connect.
            raise SetupError(409, "credential_not_carried",
                             f"the operator's token for {target.host} was left off this gateway on purpose; "
                             "connect without a token, or set the operator on the setup page")
    if fid is None:
        fid = _new_id(target.host, roles["forges"])
        setup.put_forge(fid, {"kind": target.kind, "host": target.host, **({"via": via} if via else {})})
        undo.callback(_undo, "forge", _drop_forge(fid))
    elif via and (forge or {}).get("via") != via:
        # The code host's entry is kept; only its proxy address is set, and put back on a failure.
        before, old_via = dict(forge or {}), (forge or {}).get("via")
        _set_via(fid, before, via)
        undo.callback(_undo, "proxy address", lambda: _set_via(fid, before, old_via))
    if token is not None:
        # A new reference, so a refused token never overwrites a working one.
        # shortcut: the id is picked from the snapshot read above; a setup write
        # of the same reference by the owner in these seconds is overwritten.
        ref, vault = _operator_ref(fid, roles)
        undo.callback(_undo, "credential", lambda: _drop_operator(fid, ref, replaced, vault))
        # Typed for this forge: the token is held to its host (ee_creds.hold). A
        # connect that fails puts the hold back where it was, so a token of
        # another address pasted here by mistake keeps working there.
        held_before = ee_creds.held(token.strip())
        undo.callback(_undo, "token host", lambda: ee_creds.hold(token.strip(), held_before))
        setup.store_secret(ref, {"value": token, "forge": fid, **({"vault": vault} if vault else {})})
        who = setup.verify_credential(ref, {"forge": fid})
        _check_is_a_person(roles, forge, target.host, who)
        _set_operator(fid, ref)
    was_connected = _connected(target)
    if not was_connected:
        undo.callback(_undo, "repository", lambda: store.remove_connected_repo(
            target.owner, target.repo, provider=target.kind, host=target.host))
    if bid is None:
        bid = _new_id(target.project, roles["bindings"])
        setup.put_binding(bid, {"forge": fid, "project": target.project})
    else:
        # Bound, but disconnected since: connect it again, the binding stays as it is.
        setup.connect_read(target.key, bid)
    undo.pop_all()
    if replaced:
        # The token the new one replaced: gone when nothing else names it. The
        # connect is done either way.
        try:
            setup.delete_credential(replaced)
            # Only the entry this route itself names for that reference: one the
            # owner made by hand in Settings -> Secrets is the owner's to remove.
            if replaced_spec.get("kind") == "crew-vault" and replaced_spec.get("name") == _vault_name(replaced):
                _drop_vault_entry(setup._load(), _vault_name(replaced))
        except SetupError:
            pass  # still used elsewhere
        except Exception:  # noqa: BLE001
            logger.warning("issue-radar-ee: could not remove the replaced credential %s", replaced, exc_info=True)
    return {"binding": bid, "repo": {"provider": target.kind, "host": target.host,
                                     "owner": target.owner, "repo": target.repo}}


def _has_vault() -> bool:
    """Whether this Kiro Crew has a secrets vault (every supported release does)."""
    try:
        from kiro_crew.secrets import SecretVault  # noqa: F401
    except ImportError:
        return False
    return True


def _vault_name(ref: str) -> str:
    """The vault entry of a typed secret, as the setup page names the merger's
    (``gl-operator`` -> ``IR_EE_GL_OPERATOR``)."""
    return "IR_EE_" + re.sub(r"[^A-Z0-9]", "_", ref.upper())


def _vault_names() -> set[str]:
    from kiro_crew.config.paths import config_dir
    from kiro_crew.secrets import SecretVault

    return set(SecretVault(config_dir()).list_names())


def _operator_ref(fid: str, roles: dict[str, Any]) -> tuple[str, str | None]:
    """``(a new reference for the forge's operator, its vault entry name or None
    without a vault)``."""
    return fresh_ref(f"{fid}-operator", roles, vault=_has_vault())


def fresh_ref(base: str, roles: dict[str, Any], *, vault: bool) -> tuple[str, str | None]:
    """``(a new reference named after *base*, its vault entry name or None)``. With
    *vault* the entry name is one no credential names and the vault does not hold:
    the caller's write must not replace another role's secret, and its undo
    removes only what it wrote."""
    if not vault:
        return _new_id(base, roles["credentials"]), None
    used = _vault_names() | {str(s.get("name")) for s in roles["credentials"].values() if s.get("kind") == "crew-vault"}
    taken = dict(roles["credentials"])
    while True:
        ref = _new_id(base, taken)
        if _vault_name(ref) not in used:
            return ref, _vault_name(ref)
        taken[ref] = {}


def _left_off(roles: dict[str, Any], forge: dict[str, Any] | None, bid: str | None) -> bool:
    """Whether the operator of the forge, or of the repository's own binding, is a
    ``not-carried`` credential: the person's token was left off this gateway."""
    holders = [forge or {}, (roles["bindings"].get(bid) or {}) if bid else {}]
    refs = [(h.get("roles") or {}).get(identity.OPERATOR) for h in holders]
    return any((roles["credentials"].get(r) or {}).get("kind") == ee_creds.NOT_CARRIED for r in refs if r)


def _drop_vault_entry(roles: dict[str, Any], name: str) -> None:
    """Remove the app's own vault entry *name* once no credential names it."""
    if not name.startswith("IR_EE_") or any(
        s.get("kind") == "crew-vault" and s.get("name") == name for s in roles["credentials"].values()
    ):
        return
    from kiro_crew.config.paths import config_dir
    from kiro_crew.secrets import SecretVault

    SecretVault(config_dir()).delete_sync(name)


def _check_is_a_person(roles: dict[str, Any], forge: dict[str, Any] | None, host: str, who: dict[str, Any]) -> None:
    """The operator is a person. Refuse a group or project access token, and a
    token of an account one of the code host's machine roles is known to use
    (the logins credential verify recorded; a role never verified is not known).

    Best effort: it looks at the forge's own roles. A crew's account, a binding's
    own merger or triager, and a GitLab service account are not caught here; the
    access check reports a login two roles share (``role_login_shared``,
    ``operator_login_shared``) and the merger never counts such a login as a person."""
    login = str(who.get("login") or "")
    if who.get("kind") != "pat":
        raise SetupError(400, "config_invalid",
                         f"{login or 'this token'} is a {who.get('kind')}, not a person's access token: "
                         "the operator is you; give your own personal access token")
    scopes = _read_scopes()
    for role, ref in sorted(((forge or {}).get("roles") or {}).items()):
        entry = scopes.get(ref) or {}
        same = entry.get("host") == host and str(entry.get("login") or "").casefold() == login.casefold()
        if role != identity.OPERATOR and login and same and ref in roles["credentials"]:
            raise SetupError(400, "config_invalid",
                             f"{login} is the account of the {role} role: the operator needs a person's own account")


def _undo(what: str, fn: Callable[[], Any]) -> None:
    """Run one undo step; a failure is logged and never hides the connect's own error."""
    try:
        fn()
    except Exception:  # noqa: BLE001
        logger.error("issue-radar-ee: connect failed and its %s could not be removed", what, exc_info=True)


def _drop_forge(fid: str) -> Callable[[], Any]:
    def drop() -> None:
        def change(roles: dict[str, Any]) -> None:
            if not any(b.get("forge") == fid for b in roles["bindings"].values()):
                roles["forges"].pop(fid, None)

        setup._mutate(change)

    return drop


def _set_operator(fid: str, ref: str) -> None:
    def change(roles: dict[str, Any]) -> None:
        roles["forges"][fid].setdefault("roles", {})[identity.OPERATOR] = ref

    setup._mutate(change)


def _drop_operator(fid: str, ref: str, previous: str | None, vault: str | None) -> None:
    """Remove credential *ref* and its secret (the vault entry *vault*, or its
    file); the forge's operator goes back to *previous* (or to none)."""
    def change(roles: dict[str, Any]) -> dict[str, Any] | None:
        forge_roles = (roles["forges"].get(fid) or {}).get("roles") or {}
        if forge_roles.get(identity.OPERATOR) == ref:
            if previous and previous in roles["credentials"]:
                forge_roles[identity.OPERATOR] = previous
            else:
                del forge_roles[identity.OPERATOR]
        return roles["credentials"].pop(ref, None)

    def after(roles: dict[str, Any], spec: dict[str, Any] | None) -> None:
        setup._drop_own_file(roles, ref, spec)
        setup._forget_login(ref)

    try:
        setup._mutate(change, after=after)
    finally:
        if vault:
            # Also when the store was never saved: store_secret writes the vault
            # entry before roles.json, and a refused token must not stay in it.
            _drop_vault_entry(setup._load(), vault)


# ------------------------------------------------------- what a token reaches


def _scopes_path() -> Path:
    return ee_creds.roles_path().parent / "token-scopes.json"


def _read_scopes() -> dict[str, Any]:
    try:
        doc = json.loads(_scopes_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    refs = doc.get("refs") if isinstance(doc, dict) else None
    return refs if isinstance(refs, dict) else {}


def remember_scope(ref: str, spec: dict[str, Any], host: str, info: dict[str, Any]) -> None:
    """Keep what credential verify read about *ref* on *host*: login, token kind,
    scope and, for a group or project access token, the path it belongs to.

    shortcut: the entry is tied to the credential's source, not to the secret; a
    secret file replaced outside the app keeps its old entry until the credential
    is verified again."""
    entry = {"spec": ee_creds._spec_hash(spec), "host": host,
             "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             **{k: info[k] for k in ("login", "kind", "scope", "scoped_to") if info.get(k) is not None}}
    with _SCOPE_LOCK:
        refs = _read_scopes()
        refs[ref] = entry
        ee_creds._write_private(_scopes_path(), json.dumps({"version": 1, "refs": refs}, indent=2, sort_keys=True) + "\n")


def forget_scope(ref: str) -> None:
    """*ref*'s secret or source changed: what was read about it no longer holds."""
    with _SCOPE_LOCK:
        refs = _read_scopes()
        if refs.pop(ref, None) is not None:
            ee_creds._write_private(_scopes_path(), json.dumps({"version": 1, "refs": refs}, indent=2, sort_keys=True) + "\n")


def _scope_of(roles: dict[str, Any], fid: str, host: str, ref: str) -> dict[str, Any]:
    """The kept entry for *ref*, read from the code host now when there is none.
    Empty when it cannot be read: the caller reports ``unknown``."""
    spec = roles["credentials"].get(ref)
    if not isinstance(spec, dict):
        return {}

    def kept() -> dict[str, Any] | None:
        entry = _read_scopes().get(ref)
        ok = isinstance(entry, dict) and entry.get("host") == host and entry.get("spec") == ee_creds._spec_hash(spec)
        return entry if ok else None

    entry = kept()
    if entry is None:
        try:
            setup.verify_credential(ref, {"forge": fid})  # checks the token may go to this host, then records
        except (SetupError, ee_creds.CredentialError):
            return {}
        entry = kept()
    return entry or {}


def _app_reaches(ref: str, spec: dict[str, Any], target: Target) -> bool | None:
    """Whether GitHub App *ref* is installed on the repository through the
    installation its credential names. ``None``: could not be read.

    The read is ``GET /repos/{owner}/{repo}/installation`` with the App's JWT:
    GitHub answers 404 unless this App is installed on that repository, public
    or private, and the id ties the answer to the credential's installation.
    Reading the repository with the App's installation token would not do: such
    a token reads every PUBLIC repository, installed there or not.

    This asks only where the App is installed, nothing about what it may do,
    so it does not go through the broker's reading of an App's permissions
    (``ee_creds.token``, ``identities.md``, "What a GitHub App may do"); a check
    that decides on the App's rights must."""
    url = f"{ee_creds.GITHUB_API}/repos/{target.owner}/{target.repo}/installation"
    try:
        _status, _headers, raw = setup._http_get(url, ee_creds.github_headers(ee_creds.github_app_jwt(ref)))
        data = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return False if exc.code == 404 else None
    except (ee_creds.CredentialError, urllib.error.URLError, OSError, ValueError):
        return None
    return isinstance(data, dict) and data.get("id") == spec.get("installation_id")


def _account(roles: dict[str, Any], fid: str, target: Target, role: str, ref: str) -> dict[str, Any]:
    """One row of the preview: ``reaches`` is true only when it is known."""
    entry = _scope_of(roles, fid, target.host, ref)
    out: dict[str, Any] = {"role": role, "login": entry.get("login"), "reaches": False, "scope": "unknown"}
    scope, scoped_to = entry.get("scope"), entry.get("scoped_to")
    project = target.project.casefold()
    if scope == "user":
        # A person's token is not limited to a group or project; whether the
        # person is a member is what the access check reads.
        out.update(reaches=True, scope="user")
    elif scope in ("group", "project") and isinstance(scoped_to, str) and scoped_to:
        inside = project == scoped_to.casefold() if scope == "project" else project.startswith(scoped_to.casefold() + "/")
        out.update(reaches=inside, scope=scope, scoped_to=scoped_to)
    elif scope == "app":
        installed = _app_reaches(ref, roles["credentials"][ref], target)
        if installed is not None:
            out.update(reaches=installed, scope="app")
    return out


#: #679: what a connect read that failed says about the person's token and the repository.
_NOT_REACHED = frozenset({"repo_not_visible", "repo_not_found", "credential_rejected"})


def _operator_reaches(target: Target) -> bool | None:
    """#679: whether the person's stored token reads *target*, by the read the connect
    itself makes (``ee_setup_routes.connect_read``, under the request's role, the
    operator): ``True`` when it reads, ``False`` when the code host answers that this
    token may not see it or refuses the token, ``None`` when it cannot be told
    (unreachable, a sign-in to renew, a token the broker cannot give)."""
    key = target.key
    try:
        provider.client_for(key).verify_repo_access(key.owner, key.repo, **provider.call_kwargs(key))
    except ProviderCliError as exc:
        return False if setup._connect_failure(exc, key, ask_missing=False).code in _NOT_REACHED else None
    except Exception:  # noqa: BLE001 - the preview answers whatever this read does
        logger.debug("issue-radar-ee: the preview could not read %s on %s", target.project, target.host, exc_info=True)
        return None
    return True


def connect_preview(body: dict[str, Any]) -> dict[str, Any]:
    """``POST /repos/connect/preview`` ``{url}``: what a connect of this address
    would use. Per role of the code host's forge: its login and whether its
    credential reaches this repository. The person's own row (#679): the
    repository read with their stored token, ``reaches`` true, false or null
    (not known)."""
    setup._only(body, ("url",))
    target = parse_target(body.get("url"))
    roles = setup._load()
    fid, forge = _forge_for(roles, target)
    out: dict[str, Any] = {"host": target.host, "project": target.project, "forge": fid,
                           "host_allowed": target.allowed, "operator": None, "roles": [],
                           "already_connected": _bound_and_connected(target)[1]}
    if fid is None or not target.allowed:
        return out
    for role, ref in sorted(((forge or {}).get("roles") or {}).items()):
        if role == identity.OPERATOR:
            if _left_off(roles, forge, identity.binding_for(target.host, target.project)):
                # Left off this gateway on purpose: not "no operator yet", so the
                # dialog must not ask for a token (connect refuses one).
                out["operator"] = {"login": None, "not_carried": True}
                continue
            login = _scope_of(roles, fid, target.host, ref).get("login")
            out["operator"] = {"login": login, "reaches": _operator_reaches(target)} if login else None
        else:
            out["roles"].append(_account(roles, fid, target, role, ref))
    return out

"""Credential broker and role store (#6, design v0.1 task T1).

A *credential reference* is a name such as ``stand-merger`` that says where a
role's secret is. ``roles.json`` holds the references and which role uses which
one; it never holds a secret. :func:`token` turns a reference into a token at
the moment of use.

Source kinds (``docs/modules/identities.md``, "Credential sources"):

==================== ============================================ ===============
kind                 fields                                       cached
==================== ============================================ ===============
file                 path, key? (a name in a YAML secrets file)   no
keychain             service, account (macOS ``security``)        no
env                  name                                         no
crew-vault           name (Kiro Crew's Settings -> Secrets)       no
aws-secretsmanager   secret_id, region, profile?, json_key?       300 s on disk
github-app           app_id, installation_id, private_key (ref)   until expiry
glab-config          dir, host? (migration from identities.json)  no
==================== ============================================ ===============

This module runs in the gateway and, later, inside every shim, so it imports
nothing from the app at module level. PyJWT and boto3 are imported only by the
source kinds that need them.

No secret value is ever logged, put into an exception message or shown by
``repr(Token)``.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import secrets as _secrets
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: A person's credential an ee-config bundle left out (T19): it gives no token, so
#: the role is refused on this gateway instead of running under the owner's login.
NOT_CARRIED = "not-carried"
#: Added to a refused call's message: what the person sees on the dashboard.
NOT_CARRIED_HINT = ": the person's token is not on this gateway; act on the code host itself"
KINDS = ("file", "keychain", "env", "crew-vault", "aws-secretsmanager", "github-app", "glab-config", NOT_CARRIED)
#: Kinds whose secret a crew's shell cannot read: Kiro Crew's agent sandbox hides
#: its own secrets vault (``<data home>/.vault``) on every platform and in every
#: mode. A ``file`` or ``env`` secret is readable by a crew on the same OS user.
CREW_HIDDEN_KINDS = ("crew-vault",)
REF_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
TIMEOUT_SECS = 20
MAX_SECRET_BYTES = 64 * 1024  # a secrets.yaml with a few PEM keys fits many times over
AWS_CACHE_SECS = 300
GITHUB_API = "https://api.github.com"
_SECURITY = "/usr/bin/security"

# Seams for tests: a fake clock and a fake HTTP POST.
_now: Callable[[], float] = time.time


class CredentialError(Exception):
    """A reference that cannot give a token. ``code`` is the app's error code."""

    def __init__(self, code: str, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        # A finer reason the setup page explains (``app_refused``, ...); ``code`` stays as it was.
        self.hint = hint


@dataclass(frozen=True)
class Token:
    value: str = field(repr=False)
    kind: str
    expires_at: float | None = None  # epoch seconds; None = not known / does not expire
    login_hint: str | None = None
    # A GitHub App only (#45), as GitHub answered when it issued the token:
    # ``{"issues": "write", "contents": "read", ...}``. ``None`` = not known.
    permissions: dict[str, str] | None = field(default=None, compare=False)
    # ``"all"`` or ``"selected"`` repositories of the installation; ``None`` = not known.
    repository_selection: str | None = None


# --------------------------------------------------------------------- paths


#: This gateway's EE home. Set by the app at start (:func:`pin_home`) and by the
#: shim from its own directory, so a crew's environment cannot move it.
HOME_ENV = "IR_EE_HOME"
#: The app data path :data:`HOME_ENV` was pinned for. A gateway started from a shell
#: of another gateway inherits both and so can tell the other's pin from an operator's.
HOME_FOR_ENV = "IR_EE_HOME_FOR"


def ee_home() -> Path:
    """This gateway's EE home: shims, typed secrets, token caches, step checkouts,
    the token-free glab/gh config dirs. Outside ``~/.kiro/crew`` (a crew's sandbox
    cannot run programs there). ``~/.issue-radar-ee`` unless :data:`HOME_ENV` names
    another (absolute) folder."""
    v = os.environ.get(HOME_ENV, "")
    return Path(v) if v and os.path.isabs(v) else Path.home() / ".issue-radar-ee"


def home_for(data_dir: Path) -> Path:
    """The EE home of the gateway whose app data is *data_dir* (T19): two gateways
    of one OS user must not share shims (one ``roles.json`` each), secrets or step
    checkouts. The default Kiro Crew home (``~/.kiro/crew``) keeps
    ``~/.issue-radar-ee``, as before; any other ``KIROCREW_HOME`` gets
    ``~/.issue-radar-ee/gw/<12 hex of its app data path>``, also one below
    ``~/.kiro/crew`` (a test gateway in a session's scratch folder). *data_dir* is
    ``<KIROCREW_HOME>/apps/<app>/data``."""
    base = Path.home() / ".issue-radar-ee"
    real = os.path.realpath(data_dir)
    if os.path.realpath(Path(data_dir).parent.parent.parent) == os.path.realpath(Path.home() / ".kiro" / "crew"):
        return base
    return base / "gw" / hashlib.sha256(real.encode("utf-8")).hexdigest()[:12]


def legacy_home() -> Path:
    return Path.home() / ".issue-radar-ee"


def pin_home(data_dir: Path) -> Path:
    """At app start: fix this gateway's EE home in its environment (crews, steps and
    shims inherit it). An absolute :data:`HOME_ENV` the operator set is kept; one
    pinned for ANOTHER gateway's data (this gateway was started from a shell of that
    one) is not."""
    v, mine = os.environ.get(HOME_ENV, ""), os.path.realpath(data_dir)
    pinned_for = os.environ.get(HOME_FOR_ENV)
    if not (v and os.path.isabs(v)) or (pinned_for is not None and pinned_for != mine):
        os.environ[HOME_ENV] = str(home_for(data_dir))
    os.environ[HOME_FOR_ENV] = mine
    home = ee_home()
    if _within(os.path.realpath(home), os.path.realpath(legacy_home() / "gw")):
        # The list of gateway folders is nobody else's business.
        gw = legacy_home() / "gw"
        gw.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(legacy_home(), 0o700)
        os.chmod(gw, 0o700)
    return home


def roles_path() -> Path:
    """``<app data>/roles.json``. No environment variable can move it: a crew must
    not be able to pick its credentials by setting one. A shim passes the path it
    was installed with explicitly (``load_roles(path)``, ``token(..., roles_file=)``)."""
    from .store import APP_NAME, app_data_dir

    return app_data_dir(APP_NAME) / "roles.json"


def secrets_dir() -> Path:
    """``<EE home>/secrets``: where the setup page stores a typed secret and where a
    bundle's values go."""
    return ee_home() / "secrets"


def secret_roots(roles: dict[str, Any]) -> list[str]:
    """Directories a ``file`` credential may read from, resolved with ``realpath``:
    the secrets directory and each config directory reconcile registered in
    ``roles.json`` ``secret_dirs``. An entry :func:`secret_dir_problem` refuses is
    dropped here too, so a hand-edited ``roles.json`` cannot re-open ``~/.ssh``."""
    # Only this gateway's own secrets folder: a gateway with its own EE home (T19)
    # does not read the default home's ~/.issue-radar-ee/secrets (security review
    # Low 2). Upgrade note in identities.md: such a gateway enters its typed secrets
    # again, or copies them into <its EE home>/secrets.
    roots = [os.path.realpath(secrets_dir())]
    for d in roles.get("secret_dirs") or []:
        why = secret_dir_problem(d)
        if why:
            logger.warning("issue-radar-ee: roles.json secret_dirs entry ignored: %s", why)
        else:
            roots.append(os.path.realpath(d))
    return roots


def check_secret_path(path: str, roots: list[str]) -> str | None:
    """Why *path* may not be a ``file`` credential, or ``None`` when it may.

    The file, after ``realpath`` (so a symlink counts where it points), must sit
    directly in one of *roots* and must not be a dotfile. That keeps a reference
    from handing ``~/.ssh/id_rsa``, ``~/.aws/credentials`` or ``~/.netrc`` to a
    forge host even when it is 0600.
    """
    if not os.path.isabs(path):
        # Reconcile writes absolute paths (a config's relative path is taken from
        # the config file's directory), so a relative one here has no safe base.
        return f"path {path} is not absolute"
    real = os.path.realpath(path)
    if os.path.basename(real).startswith("."):
        return f"{path} is a hidden file"
    if os.path.dirname(real) not in roots:
        return f"{path} is not directly in {secrets_dir()} or a registered config directory"
    return None


def _within(path: str, base: str) -> bool:
    return path == base or path.startswith(base.rstrip(os.sep) + os.sep)


def _crew_data_home() -> str | None:
    try:
        from kiro_crew.config.paths import config_dir
    except ImportError:  # a shim without the core on its path
        return None
    try:
        return os.path.realpath(config_dir())
    except Exception:  # noqa: BLE001 - an unresolvable home just adds no fence
        return None


def secret_dir_problem(d: Any) -> str | None:
    """Why *d* may not be a ``secret_dirs`` entry, or ``None`` when it may.

    Refused, all after ``realpath``: a relative path; the home directory or
    anything above it; any directory below home with a component starting with a
    dot (``~/.ssh``, ``~/.aws``, ``~/.config/gh``, ``~/.kiro``, so every
    ``~/.issue-radar-ee/...`` EE home); this gateway's EE home and everything in it
    wherever ``IR_EE_HOME`` puts it (its ``secrets/`` is allowed already); the Kiro Crew data
    home and everything in it, wherever ``KIROCREW_HOME`` puts it.

    shortcut: outside the home directory only the data home is fenced (for example
    ``/etc`` passes); a config directory lives under home in every setup we know.
    """
    if not isinstance(d, str) or not os.path.isabs(d):
        return f"{d!r} is not an absolute path"
    real = os.path.realpath(d)
    home = os.path.realpath(Path.home())
    if _within(home, real):
        return f"{d} is the home directory or above it"
    if _within(real, home) and any(p.startswith(".") for p in Path(os.path.relpath(real, home)).parts):
        return f"{d} is a hidden directory or inside one"
    if _within(real, os.path.realpath(Path.home() / "Library")):
        # macOS keeps 0600 credential files without a leading dot here
        # (~/Library/Application Support/glab-cli/config.yml, keychains).
        return f"{d} is inside ~/Library"
    if _within(real, os.path.realpath(ee_home())):
        return f"{d} is inside {ee_home()}"
    data_home = _crew_data_home()
    if data_home and _within(real, data_home):
        return f"{d} is inside the Kiro Crew data home"
    return None


def _check_secret_dirs(dirs: Any) -> None:
    if not isinstance(dirs, list):
        raise ValueError("secret_dirs must be a list")
    for d in dirs:
        why = secret_dir_problem(d)
        if why:
            raise ValueError(f"secret_dirs: {why}")


def _write_private(path: Path, text: str) -> None:
    """Write *text* as a 0600 file: a fresh O_EXCL temp file, then ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{_secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


# ---------------------------------------------------------------- role store


def empty_roles() -> dict[str, Any]:
    return {"version": 1, "credentials": {}, "forges": {}, "bindings": {}, "secret_dirs": []}


def _broken(p: Path, why: str) -> dict[str, Any]:
    # An existing store that cannot be used fails CLOSED: identity.resolve refuses
    # crews and step roles while "broken" is set; only an absent file means "EE
    # not set up". GET /setup/check reports the same text (roles_problem()).
    message = f"{p}: {why}; every role's forge calls are refused until it is fixed"
    # Logged once per distinct problem: the store is re-read on every forge call.
    if message not in _LOGGED_BROKEN:
        _LOGGED_BROKEN.add(message)
        logger.error("issue-radar-ee: role store unusable: %s", message)
    return {**empty_roles(), "broken": message}


_LOGGED_BROKEN: set[str] = set()


def load_roles(path: Path | None = None) -> dict[str, Any]:
    """Read ``roles.json``.

    Missing -> an empty store: EE is not set up, every call runs under the owner's
    own login, as upstream. Present but unreadable, not JSON, not version 1, or with
    a section of the wrong type -> an empty store carrying ``"broken": <message>``,
    which makes :func:`identity.resolve` refuse crews and step roles.
    """
    p = path or roles_path()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return empty_roles()
    except (OSError, ValueError) as exc:
        return _broken(p, f"unreadable or not JSON ({type(exc).__name__})")
    if not isinstance(raw, dict):
        return _broken(p, "not a JSON object")
    if raw.get("version") != 1:
        return _broken(p, f"unknown version {raw.get('version')!r}, expected 1")
    unknown = sorted(set(raw) - set(empty_roles()))
    if unknown:
        # A misspelt section ("froges") must not read as "no forges, EE not set up".
        return _broken(p, f"unknown top-level key(s) {', '.join(map(repr, unknown))}")
    out = empty_roles()
    for section in ("credentials", "forges", "bindings"):
        value = raw.get(section, {})
        if not isinstance(value, dict) or not all(isinstance(v, dict) for v in value.values()):
            return _broken(p, f"section {section!r} is not an object of objects")
        out[section] = dict(value)
    dirs = raw.get("secret_dirs", [])
    if not isinstance(dirs, list) or not all(isinstance(d, str) for d in dirs):
        return _broken(p, "secret_dirs is not a list of strings")
    out["secret_dirs"] = dirs
    why = _inconsistency(out)
    if why:
        return _broken(p, why)
    _LOGGED_BROKEN.clear()  # fixed: a later break is logged again
    return out


def _inconsistency(roles: dict[str, Any]) -> str | None:
    """A version 1 store whose parts do not fit together, or ``None``. A binding
    always names a forge in ``forges``, so bindings with ``forges`` empty or missing
    land here."""
    for fid, forge in roles["forges"].items():
        if not isinstance(forge.get("roles", {}), dict):
            return f"forge {fid!r}: roles is not an object"
    for bid, binding in roles["bindings"].items():
        if binding.get("forge") not in roles["forges"]:
            return f"binding {bid!r} names forge {binding.get('forge')!r}, which is not in forges"
        for field_name in ("roles", "crews", "authors"):
            if not isinstance(binding.get(field_name, {}), dict):
                return f"binding {bid!r}: {field_name} is not an object"
    return None


def roles_problem(path: Path | None = None) -> str | None:
    """What is wrong with ``roles.json``, or ``None`` (absent or fine). For
    ``GET /setup/check``. Besides a broken store this reports credentials with no
    forge: valid mid-setup, but every crew and step is refused until a forge exists."""
    roles = load_roles(path)
    if roles.get("broken"):
        return roles["broken"]
    if roles["credentials"] and not roles["forges"]:
        return f"{path or roles_path()}: credentials are set but forges is empty or missing; crews and steps are refused"
    return None


def save_roles(data: dict[str, Any], path: Path | None = None) -> None:
    """Write ``roles.json`` (0600, atomic). Refuses bad reference names and kinds,
    a ``secret_dirs`` entry at or above the home directory, and a ``file`` path
    outside the allowed directories (:func:`check_secret_path`)."""
    dirs = data.get("secret_dirs") or []
    _check_secret_dirs(dirs)
    roots = secret_roots({"secret_dirs": dirs})
    for ref, spec in (data.get("credentials") or {}).items():
        if not REF_RE.match(ref):
            raise ValueError(f"bad credential reference name: {ref!r}")
        if spec.get("kind") not in KINDS:
            raise ValueError(f"credential {ref}: unknown kind {spec.get('kind')!r}")
        if spec.get("kind") == "file":
            why = check_secret_path(os.path.expanduser(str(spec.get("path") or "")), roots)
            if why:
                raise ValueError(f"credential {ref}: {why}")
        if spec.get("kind") == "glab-config" and not (isinstance(spec.get("host"), str) and spec["host"]):
            # The host binds the migrated token to its forge (identity.resolve, token(for_host=)).
            raise ValueError(f"credential {ref}: glab-config needs a host")
    why = _inconsistency({**empty_roles(), **{k: data.get(k) or {} for k in ("credentials", "forges", "bindings")}})
    if why:
        raise ValueError(why)
    doc = {"version": 1, **{k: data.get(k) or {} for k in ("credentials", "forges", "bindings")}, "secret_dirs": dirs}
    _write_private(path or roles_path(), json.dumps(doc, indent=2, sort_keys=True) + "\n")


# --------------------------------------------------------------------- token


def token(
    ref: str, *, min_valid_secs: int = 300, roles_file: Path | None = None, for_host: str | None = None
) -> Token:
    """The token for credential reference *ref*, read or issued now.

    ``github-app`` tokens are reused from the disk cache while at least
    *min_valid_secs* remain, else issued again. *roles_file* defaults to
    :func:`roles_path`. With *for_host*, a ``glab-config`` credential for another
    host is refused, so a caller that skips ``identity.credential_for`` still
    cannot send the token to the wrong forge. Raises :class:`CredentialError` with
    ``credential_not_found``, ``credential_unreadable`` or ``credential_mode``.
    """
    roles = load_roles(roles_file)
    spec = roles["credentials"].get(ref)
    if for_host and isinstance(spec, dict) and spec.get("kind") == "glab-config" and spec.get("host") != for_host:
        raise CredentialError("credential_not_found", f"{ref} is for {spec.get('host')}, not {for_host}")
    tok = _token(ref, roles, min_valid_secs, depth=0)
    if for_host and spec.get("kind") != "glab-config":
        _hold_to_host(ref, spec.get("kind"), tok.value, for_host.lower(), roles_file or roles_path())
    return tok


#: Next to ``roles.json``: ``hosts`` says which host each stored token is held to,
#: as ``{sha256 of the token: host}`` (no token, no reference name); ``typed_only``
#: lists the hosts that were allowed from the setup page.
HOSTS_FILE = "credential-hosts.json"


def _value_mark(value: str) -> str:
    return hashlib.sha256(b"issue-radar-ee token host\0" + value.encode("utf-8")).hexdigest()


def _read_hosts(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        hosts, typed_only = doc.get("hosts", {}), doc.get("typed_only", [])
        if not isinstance(hosts, dict) or not isinstance(typed_only, list):
            raise ValueError
    except (OSError, ValueError, AttributeError):
        # Closed: a damaged record must not turn into "every token may go anywhere".
        raise CredentialError("credential_unreadable", f"{path.name} next to roles.json is damaged; delete it") from None
    return {"hosts": hosts, "typed_only": typed_only}


def _change_hosts(roles_file: Path | None, change: Callable[[dict[str, Any]], None]) -> None:
    """Read the record, apply *change*, write it back: one writer at a time across
    the gateway's threads, its steps and the shims (a lock file next to it)."""
    path = (roles_file or roles_path()).with_name(HOSTS_FILE)
    lock = path.with_name(path.name + ".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 3.0
    while True:
        try:
            fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            break
        except FileExistsError:
            with contextlib.suppress(OSError):
                if time.time() - lock.stat().st_mtime > 10:  # left by a writer that died
                    lock.unlink()
                    continue
            if time.monotonic() > deadline:
                raise OSError(f"{lock.name} is held") from None
            time.sleep(0.02)
    try:
        record = _read_hosts(path)
        change(record)
        _write_private(path, json.dumps({"version": 1, **record}, indent=1, sort_keys=True))
    finally:
        os.close(fd)
        with contextlib.suppress(OSError):
            lock.unlink()


def hold(value: str, host: str | None, roles_file: Path | None = None) -> None:
    """Hold the token *value* to *host*, or with ``None`` forget where it is held.

    Called when a person types the secret (``POST /credentials/{ref}/secret``):
    typing it for a forge holds it to that forge's host, whatever it was held to
    before. That is the only way a hold moves; whoever can type the value has it."""
    def change(record: dict[str, Any]) -> None:
        if host is None:
            record["hosts"].pop(_value_mark(value), None)
        else:
            record["hosts"][_value_mark(value)] = host.lower()

    _change_hosts(roles_file, change)


def held(value: str, roles_file: Path | None = None) -> str | None:
    """The host the token *value* is held to, or ``None``."""
    return _read_hosts((roles_file or roles_path()).with_name(HOSTS_FILE))["hosts"].get(_value_mark(value))


def typed_only(host: str, roles_file: Path | None = None) -> None:
    """Mark *host* as allowed from the setup page: it only ever gets tokens that
    were typed for it (:func:`hold`), never the first use of any other secret."""
    def change(record: dict[str, Any]) -> None:
        if host.lower() not in record["typed_only"]:
            record["typed_only"].append(host.lower())

    _change_hosts(roles_file, change)


def sendable(ref: str, host: str, roles_file: Path | None = None) -> None:
    """Raise ``credential_not_for_forge`` when *ref*'s token may not go to *host*.
    Checks only: reads the token, records nothing."""
    roles = load_roles(roles_file)
    spec = roles["credentials"].get(ref) or {}
    if spec.get("kind") == "glab-config":
        return  # held by its own host field
    if spec.get("kind") == "github-app":
        _hold_to_host(ref, "github-app", "", host.lower(), roles_file or roles_path(), record=False)
        return  # no token read: that would issue one on GitHub
    value = _token(ref, roles, 300, depth=0).value
    _hold_to_host(ref, spec.get("kind"), value, host.lower(), roles_file or roles_path(), record=False)


def _hold_to_host(ref: str, kind: Any, value: str, host: str, roles_file: Path, *, record: bool = True) -> None:
    """Let a stored token go to ONE host only.

    Whoever can change ``roles.json`` (the setup routes, a config file) can point a
    forge or a new reference at another host; without this the next call would send
    the token there. The record is keyed by the token's value, so renaming the
    reference, naming the same secret a second way or unassigning it first changes
    nothing. Three rules:

    * A token that is held goes to that host only. The hold is set when the secret
      is typed for a forge (:func:`hold`), else by its first use.
    * A host that was allowed from the setup page (:func:`typed_only`) never gets a
      first use: a value with no hold is refused there. So a secret kept outside
      the app (Kiro Crew's vault, the keychain, the environment, AWS) that someone
      points a reference at cannot be sent to a host added that way.
    * A GitHub App's token goes to github.com only.
    """
    if kind == "github-app":
        if host != "github.com":
            raise CredentialError("credential_not_for_forge", f"{ref} is a GitHub App; it is not an account on {host}")
        return
    path = roles_file.with_name(HOSTS_FILE)
    state = _read_hosts(path)
    mark = _value_mark(value)
    known = state["hosts"].get(mark)
    if known == host:
        return
    if known is not None:
        raise CredentialError(
            "credential_not_for_forge",
            f"{ref}: this token is held to {known} and is not sent to {host}. If it is a token of {host}, "
            f"enter it again for {host}; otherwise add the accounts for {host} with their own tokens",
        )
    name = host.partition(":")[0]
    if any(str(h).partition(":")[0] == name for h in state["typed_only"]):
        raise CredentialError(
            "credential_not_for_forge",
            f"{ref}: {host} was allowed from the setup page, so it only gets tokens entered there for it. "
            f"Enter the token for {host}. A secret kept elsewhere (Kiro Crew's Secrets, the keychain, an "
            "environment variable, AWS) is used with a self-hosted address only after the address is allowed "
            "in a terminal: kirocrew config set dashboard.gitlab_hosts",
        )
    if not record:
        return
    try:
        # Under the lock, and only if still unset: a hold made meanwhile is kept.
        _change_hosts(roles_file, lambda rec: rec["hosts"].setdefault(mark, host))
    except OSError:
        # A crew's shim may not write here; the gateway's own next use records it.
        logger.debug("issue-radar-ee: could not record the host of %s", ref, exc_info=True)


def _token(ref: str, roles: dict[str, Any], min_valid_secs: int, *, depth: int) -> Token:
    creds = roles["credentials"]
    spec = creds.get(ref) if isinstance(ref, str) and REF_RE.match(ref) else None
    if spec is None:
        raise CredentialError("credential_not_found", f"no credential reference {ref!r}")
    kind = spec.get("kind")
    if kind == "file":
        return Token(_read_file(ref, spec, secret_roots(roles)), "file")
    if kind == "keychain":
        return Token(_read_keychain(ref, spec), "keychain")
    if kind == "env":
        return Token(_read_env(ref, spec), "env")
    if kind == "crew-vault":
        return Token(_read_crew_vault(ref, spec), "crew-vault")
    if kind == "glab-config":
        value, user = _read_glab_config(ref, spec)
        return Token(value, "glab-config", login_hint=user)
    if kind == "aws-secretsmanager":
        return _aws_token(ref, spec)
    if kind == "github-app":
        if depth > 0:
            raise CredentialError("credential_unreadable", f"{ref}: a github-app key cannot be another github-app")
        return _github_app_token(ref, spec, roles, min_valid_secs)
    if kind == NOT_CARRIED:
        raise CredentialError("credential_not_carried",
                              f"{ref}: a person's token, not brought to this gateway; act on the forge itself, "
                              "or set it on the setup page")
    raise CredentialError("credential_unreadable", f"{ref}: unknown kind {kind!r}")


def _str_field(ref: str, spec: dict[str, Any], name: str) -> str:
    value = spec.get(name)
    if not isinstance(value, str) or not value:
        raise CredentialError("credential_unreadable", f"{ref}: field {name!r} is missing")
    return value


def _strip_newline(text: str) -> str:
    if text.endswith("\r\n"):
        return text[:-2]
    return text[:-1] if text.endswith("\n") else text


def _nonempty(ref: str, value: str) -> str:
    if not value:
        raise CredentialError("credential_unreadable", f"{ref}: the secret is empty")
    return value


def _read_file(ref: str, spec: dict[str, Any], roots: list[str]) -> str:
    """One secret per file, or with ``key`` one named value of a YAML secrets file."""
    text = _read_private_text(ref, os.path.expanduser(_str_field(ref, spec, "path")), roots)
    if "key" not in spec:
        return _nonempty(ref, _strip_newline(text))
    key = _str_field(ref, spec, "key")
    try:
        import yaml
    except ImportError:
        raise CredentialError("credential_unreadable", f"{ref}: a secrets file with keys needs PyYAML") from None
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        # The parser's message can quote the file's lines, so it is not passed on.
        raise CredentialError("credential_unreadable", f"{ref}: {spec['path']} is not valid YAML") from None
    value = doc.get(key) if isinstance(doc, dict) else None
    if value is None or value == "":
        raise CredentialError("credential_unreadable", f"{ref}: {spec['path']} has no value for key {key!r}")
    if not isinstance(value, str):
        raise CredentialError("credential_unreadable", f"{ref}: key {key!r} in {spec['path']} is not a string")
    return _strip_newline(value)


def _read_private_text(ref: str, path: str, roots: list[str]) -> str:
    """The text of *path*, refused unless it is in an allowed directory and is a
    regular 0600 file of the gateway user, at most :data:`MAX_SECRET_BYTES`.

    Known limit (issue #1): ``O_NOFOLLOW`` guards only the last component, so the
    same OS user could swap an intermediate directory between the check and the
    open. Attribution, not isolation.
    """
    why = check_secret_path(path, roots)
    if why:
        raise CredentialError("credential_unreadable", f"{ref}: {why}")
    real = os.path.realpath(path)
    # O_NONBLOCK: opening a FIFO must not hang the gateway; O_NOFOLLOW: the
    # resolved path must not be swapped for a symlink between the check and here.
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(real, flags)
    except OSError as exc:
        raise CredentialError("credential_unreadable", f"{ref}: cannot open {path} ({exc.strerror})") from None
    # Every exit below closes fd, and every OSError becomes a CredentialError.
    try:
        st = os.fstat(fd)  # on the open descriptor, before fdopen and before any read
        if not stat.S_ISREG(st.st_mode):
            raise CredentialError("credential_unreadable", f"{ref}: {path} is not a regular file")
        mode = stat.S_IMODE(st.st_mode)
        if mode != 0o600 or (hasattr(os, "getuid") and st.st_uid != os.getuid()):
            raise CredentialError(
                "credential_mode",
                f"{ref}: {path} must be mode 0600 and owned by the gateway user (is {mode:04o})",
            )
        data = os.read(fd, MAX_SECRET_BYTES + 1)
        while len(data) <= MAX_SECRET_BYTES:
            more = os.read(fd, MAX_SECRET_BYTES + 1 - len(data))
            if not more:
                break
            data += more
    except OSError as exc:
        raise CredentialError("credential_unreadable", f"{ref}: cannot read {path} ({exc.strerror})") from None
    finally:
        os.close(fd)
    if len(data) > MAX_SECRET_BYTES:
        raise CredentialError("credential_unreadable", f"{ref}: {path} is larger than {MAX_SECRET_BYTES} bytes")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise CredentialError("credential_unreadable", f"{ref}: {path} is not UTF-8") from None


def _read_keychain(ref: str, spec: dict[str, Any]) -> str:
    if sys.platform != "darwin":
        raise CredentialError("credential_unreadable", f"{ref}: the keychain source is macOS only")
    service = _str_field(ref, spec, "service")
    if service.startswith("glab:") and service.endswith(":token"):
        # glab's own per-host item: shared by every glab login on the machine,
        # the owner's included (see _read_glab_config).
        raise CredentialError("credential_unreadable", f"{ref}: glab's own keychain item is shared by every glab login")
    return _security_password(ref, service, _str_field(ref, spec, "account"))


def _security_password(ref: str, service: str, account: str | None) -> str:
    argv = [_SECURITY, "find-generic-password", "-s", service]
    if account is not None:
        argv += ["-a", account]
    argv.append("-w")
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT_SECS, check=False)
    except subprocess.TimeoutExpired:
        raise CredentialError("credential_unreadable", f"{ref}: security timed out after {TIMEOUT_SECS} s") from None
    except OSError as exc:
        raise CredentialError("credential_unreadable", f"{ref}: cannot run security ({exc.strerror})") from None
    if out.returncode != 0:
        raise CredentialError("credential_unreadable", f"{ref}: keychain item not found (security exit {out.returncode})")
    return _nonempty(ref, _strip_newline(out.stdout))


def _read_env(ref: str, spec: dict[str, Any]) -> str:
    name = _str_field(ref, spec, "name")
    return _nonempty(ref, os.environ.get(name, ""))


def _read_crew_vault(ref: str, spec: dict[str, Any]) -> str:
    """A secret from Kiro Crew's own vault (dashboard Settings -> Secrets), read in
    this process. Inside a crew's sandbox the vault is hidden, so a shim asking for
    such a role gets ``credential_unreadable``: only the gateway reads it."""
    name = _str_field(ref, spec, "name")
    try:
        from kiro_crew.config.paths import config_dir
        from kiro_crew.secrets import SecretVault

        value = SecretVault(config_dir()).get(name)
    except ImportError:
        raise CredentialError("credential_unreadable", f"{ref}: this Kiro Crew has no secrets vault") from None
    except Exception:  # noqa: BLE001 - a corrupt store raises InvalidTag; no value can be in the message
        raise CredentialError("credential_unreadable", f"{ref}: cannot read Kiro Crew's secrets vault") from None
    if value is None:
        raise CredentialError("credential_unreadable",
                              f"{ref}: no secret {name!r} in Kiro Crew's vault (Settings -> Secrets)")
    return _nonempty(ref, value.reveal())


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _glab_hosts(text: str) -> dict[str, dict[str, str]]:
    """The ``hosts:`` map of a glab ``config.yml``, flat ``key: value`` per host.

    shortcut: a line parser for the layout glab writes (no YAML dependency, and a
    host key with a ``:port`` is not supported); only used to convert an old setup.
    """
    hosts: dict[str, dict[str, str]] = {}
    in_hosts = False
    host_indent: int | None = None
    cur: dict[str, str] | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        s = line.lstrip()
        if not s or s.startswith("#"):
            continue
        indent = len(line) - len(s)
        if indent == 0:
            in_hosts = s == "hosts:"
            host_indent, cur = None, None
            continue
        if not in_hosts:
            continue
        key, sep, val = s.partition(":")
        if not sep:
            continue
        if host_indent is None:
            host_indent = indent
        if indent == host_indent:
            cur = hosts.setdefault(_unquote(key.strip()), {})
        elif cur is not None and indent > host_indent and val.strip():
            cur.setdefault(key.strip(), _unquote(val.strip()))
    return hosts


def _read_glab_config(ref: str, spec: dict[str, Any]) -> tuple[str, str | None]:
    """The ``token:`` of the host in ``<dir>/config.yml``.

    A host kept in the keyring (``use_keyring: true``) is refused. glab keeps such
    a token in ONE keychain item per host, ``glab:<host>:token``, whatever
    ``GLAB_CONFIG_DIR`` is, so that item holds whoever logged in last on the
    machine: another role, or the owner from their own terminal (a Maintainer).
    Nothing the app can read proves which account it is, so a role would act as
    the owner. Sign the role's directory in with ``glab auth login
    --insecure-storage`` or point the reference at a ``file`` secret.
    """
    path = Path(os.path.expanduser(_str_field(ref, spec, "dir"))) / "config.yml"
    try:
        hosts = _glab_hosts(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        raise CredentialError("credential_unreadable", f"{ref}: cannot read {path}") from None
    def keyring(e: dict[str, str]) -> bool:
        return e.get("use_keyring", "").lower() == "true"

    host = spec.get("host")
    if not (isinstance(host, str) and host):
        usable = [h for h, e in hosts.items() if e.get("token") or keyring(e)]
        host = usable[0] if len(usable) == 1 else ""
    entry = hosts.get(host) or {}
    if keyring(entry):
        raise CredentialError(
            "credential_unreadable",
            f"{ref}: glab keeps the token for {host} in the keychain, whose one item per host may "
            "hold another account (the owner's own login included); sign this directory in with "
            "`glab auth login --insecure-storage` or use a file credential",
        )
    if entry.get("token"):
        return entry["token"], entry.get("user") or None
    raise CredentialError("credential_unreadable", f"{ref}: no token for the host in {path}")


# ------------------------------------------------------------- cached kinds


def _cache_dir() -> Path:
    d = ee_home() / "cache"
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(d, 0o700)
    return d


def _fingerprint(spec: dict[str, Any]) -> str:
    """A cache entry is valid only for the spec it was made from."""
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()


@contextlib.contextmanager
def _locked(ref: str) -> Iterator[None]:
    """Hold ``<ref>.lock`` so concurrent shims and the gateway issue a token once."""
    try:
        import fcntl
    except ImportError:  # shortcut: no cross-process lock on Windows; add msvcrt locking if EE runs there
        yield
        return
    fd = os.open(_cache_dir() / f"{ref}.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _cache_read(ref: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    try:
        entry = json.loads((_cache_dir() / f"{ref}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(entry, dict) or entry.get("spec") != _fingerprint(spec):
        return None
    if not isinstance(entry.get("value"), str) or not entry["value"]:
        return None
    return entry


def _cache_write(ref: str, spec: dict[str, Any], entry: dict[str, Any]) -> None:
    _write_private(_cache_dir() / f"{ref}.json", json.dumps({**entry, "spec": _fingerprint(spec)}))


def _cached(
    ref: str,
    spec: dict[str, Any],
    fresh: Callable[[dict[str, Any]], bool],
    fetch: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    entry = _cache_read(ref, spec)
    if entry is not None and fresh(entry):
        return entry
    with _locked(ref):
        entry = _cache_read(ref, spec)  # another process may have issued it meanwhile
        if entry is not None and fresh(entry):
            return entry
        entry = fetch()
        _cache_write(ref, spec, entry)
        return entry


def _aws_client(spec: dict[str, Any]) -> Any:
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        raise CredentialError("credential_unreadable", "aws-secretsmanager needs boto3 in the gateway's Python") from None
    session = boto3.session.Session(profile_name=spec.get("profile") or None, region_name=spec.get("region") or None)
    cfg = Config(connect_timeout=TIMEOUT_SECS, read_timeout=TIMEOUT_SECS, retries={"max_attempts": 2})
    return session.client("secretsmanager", config=cfg)


def _aws_token(ref: str, spec: dict[str, Any]) -> Token:
    secret_id = _str_field(ref, spec, "secret_id")

    def fetch() -> dict[str, Any]:
        try:
            answer = _aws_client(spec).get_secret_value(SecretId=secret_id)
        except CredentialError:
            raise
        except Exception as exc:  # noqa: BLE001 - botocore raises many types; the name is enough
            raise CredentialError("credential_unreadable", f"{ref}: Secrets Manager read failed ({type(exc).__name__})") from None
        value = answer.get("SecretString")
        if not isinstance(value, str):
            raise CredentialError("credential_unreadable", f"{ref}: the secret has no SecretString")
        key = spec.get("json_key")
        if key:
            try:
                value = json.loads(value)[key]
            except (ValueError, KeyError, TypeError):
                raise CredentialError("credential_unreadable", f"{ref}: the secret has no JSON key {key!r}") from None
            if not isinstance(value, str):
                raise CredentialError("credential_unreadable", f"{ref}: JSON key {key!r} is not a string")
        logger.info("issue-radar-ee: read %s from Secrets Manager", ref)
        return {"value": _nonempty(ref, value), "fetched_at": _now()}

    entry = _cached(ref, spec, lambda e: 0 <= _now() - float(e.get("fetched_at", 0)) < AWS_CACHE_SECS, fetch)
    return Token(entry["value"], "aws-secretsmanager")


class RedirectRefused(urllib.error.HTTPError):
    """A 3xx answer to a request that carries a credential. urllib would follow
    it and copy ``Authorization`` / ``X-Redmine-API-Key`` to the new host, so it is
    refused. ``target`` is ``scheme://host`` of the ``Location``, never its path
    or query (they could carry a token)."""

    def __init__(self, url: str, code: int, newurl: str, hdrs: Any, fp: Any) -> None:
        parts = urllib.parse.urlsplit(newurl)
        self.target = f"{parts.scheme}://{parts.hostname}" if parts.scheme and parts.hostname else "another location"
        super().__init__(url, code, f"redirect to {self.target} refused", hdrs, fp)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001 - urllib's signature
        raise RedirectRefused(req.full_url, code, newurl, headers, fp)


_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirect)
#: For a forge's local sign-in proxy (``ee_via``): no outbound web proxy either.
#: Such a request is plain http with the role's token in a header, and urllib
#: would hand all of it to ``http_proxy`` or the system's proxy, which do not
#: skip loopback addresses on their own. Only a configured ``via`` address gets
#: this opener; any other request, loopback included, keeps the default handling.
_LOOPBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
_LOOPBACK = ("127.0.0.1", "::1", "localhost")


def open_no_redirect(req: urllib.request.Request, *, timeout: float) -> Any:
    """``urlopen`` that never follows a redirect: every request of the app that
    carries a credential goes through here. A 3xx raises :class:`RedirectRefused`
    (an ``HTTPError``) and nothing is sent to the ``Location``. A request to a
    forge's ``via`` address never goes through an outbound proxy."""
    local = False
    if urllib.parse.urlsplit(req.full_url).hostname in _LOOPBACK:  # the store is read for these only
        from . import ee_via

        local = ee_via.host_behind(req.full_url) is not None
    return (_LOOPBACK_OPENER if local else _NO_REDIRECT_OPENER).open(req, timeout=timeout)


def open_via(req: urllib.request.Request, *, timeout: float) -> Any:
    """:func:`open_no_redirect` for a request the caller built from a forge's
    checked ``via`` itself (``ee_via.of_host``): no redirect, no outbound proxy,
    and no second look into the role store."""
    return _LOOPBACK_OPENER.open(req, timeout=timeout)


def _http_post(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    """POST with an empty body; (status, body). A seam for tests. A redirect
    raises :class:`RedirectRefused`."""
    req = urllib.request.Request(url, data=b"", headers=headers, method="POST")
    try:
        with open_no_redirect(req, timeout=TIMEOUT_SECS) as resp:
            return resp.status, resp.read()
    except RedirectRefused:
        raise
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _positive_int(ref: str, spec: dict[str, Any], name: str) -> int:
    value = spec.get(name)
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise CredentialError("credential_unreadable", f"{ref}: field {name!r} must be a positive integer")
    return value


def _app_jwt(ref: str, spec: dict[str, Any], roles: dict[str, Any], min_valid_secs: int) -> str:
    """An App JWT (RS256, ``iat`` = now - 60, ``exp`` = now + 540) signed with the
    key behind ``private_key``, which may not itself be a ``github-app``."""
    app_id = _positive_int(ref, spec, "app_id")
    key_ref = _str_field(ref, spec, "private_key")
    try:
        import jwt
    except ImportError:
        raise CredentialError("credential_unreadable", "github-app needs PyJWT[crypto] in the gateway's Python",
                              hint="github_app_unsupported") from None
    pem = _token(key_ref, roles, min_valid_secs, depth=1).value
    now = int(_now())
    try:
        return jwt.encode({"iat": now - 60, "exp": now + 540, "iss": str(app_id)}, pem, algorithm="RS256")
    except NotImplementedError:  # PyJWT without cryptography: no RS256
        raise CredentialError("credential_unreadable", "github-app needs PyJWT[crypto] in the gateway's Python",
                              hint="github_app_unsupported") from None
    except Exception:  # noqa: BLE001 - a bad PEM; never echo it
        raise CredentialError("credential_unreadable", f"{ref}: the private key {key_ref} is not a valid RSA PEM",
                              hint="app_key_invalid") from None


def github_app_jwt(ref: str, *, roles_file: Path | None = None) -> str:
    """The App JWT for ``github-app`` credential *ref*, for calls that need the App
    itself (``GET /app``) rather than an installation token. Never log it."""
    roles = load_roles(roles_file)
    spec = roles["credentials"].get(ref) if REF_RE.match(ref or "") else None
    if not isinstance(spec, dict) or spec.get("kind") != "github-app":
        raise CredentialError("credential_not_found", f"{ref!r} is not a github-app credential")
    return _app_jwt(ref, spec, roles, 300)


def github_headers(assertion: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {assertion}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "issue-radar-ee",
    }


def _github_app_token(ref: str, spec: dict[str, Any], roles: dict[str, Any], min_valid_secs: int) -> Token:
    _positive_int(ref, spec, "app_id")
    installation_id = _positive_int(ref, spec, "installation_id")
    _str_field(ref, spec, "private_key")

    def fetch() -> dict[str, Any]:
        assertion = _app_jwt(ref, spec, roles, min_valid_secs)
        now = int(_now())
        url = f"{GITHUB_API}/app/installations/{installation_id}/access_tokens"
        try:
            status, body = _http_post(url, github_headers(assertion))
        except RedirectRefused as exc:
            raise CredentialError(
                "credential_unreadable", f"{ref}: GitHub answered HTTP {exc.code}, {exc.reason}"
            ) from None
        except (OSError, TimeoutError) as exc:
            raise CredentialError("credential_unreadable", f"{ref}: GitHub did not answer ({type(exc).__name__})") from None
        if status != 201:
            # 401: the JWT (App ID + key) is refused; 404: no such installation of this App.
            hint = {401: "app_refused", 404: "app_not_installed"}.get(status)
            raise CredentialError("credential_unreadable",
                                  f"{ref}: GitHub refused the installation token (HTTP {status})", hint=hint)
        try:
            doc = json.loads(body)
            value = doc["token"]
            expires_at = datetime.fromisoformat(doc["expires_at"]).timestamp()
        except (ValueError, KeyError, TypeError):
            raise CredentialError("credential_unreadable", f"{ref}: unexpected answer from GitHub") from None
        logger.info("issue-radar-ee: issued a GitHub App token for %s, %d s left", ref, int(expires_at - now))
        # What the App may do, kept with the token (#45): the token itself cannot
        # read it back. Both keys are always written; None = GitHub sent none.
        perms, selection = doc.get("permissions"), doc.get("repository_selection")
        return {"value": value, "expires_at": expires_at,
                "permissions": _app_permissions(perms),
                "repository_selection": selection if selection in ("all", "selected") else None}

    # An entry written before #45 has no "permissions" key: issue the token again.
    fresh = lambda e: "permissions" in e and float(e.get("expires_at", 0)) - _now() >= min_valid_secs  # noqa: E731
    key_spec = (roles.get("credentials") or {}).get(spec.get("private_key")) or {}
    if key_spec.get("kind") in CREW_HIDDEN_KINDS:
        # The key is kept from the crews, so its installation token (same rights)
        # is too: this process's memory only, never the disk cache crews can read.
        mkey = (ref, _spec_hash(spec))
        entry = _MEM_CACHE.get(mkey)
        if entry is None or not fresh(entry):
            entry = _MEM_CACHE[mkey] = fetch()
    else:
        entry = _cached(ref, spec, fresh, fetch)
    selection = entry.get("repository_selection")
    return Token(entry["value"], "github-app", expires_at=float(entry["expires_at"]),
                 permissions=_app_permissions(entry.get("permissions")),
                 repository_selection=selection if selection in ("all", "selected") else None)


#: ``min_valid_secs`` no cached GitHub App token meets, so a new one is issued and
#: the caller reads the App's permissions as they are on GitHub now (binding verify).
REISSUE_SECS = 10**9


def _app_permissions(value: Any) -> dict[str, str] | None:
    """The ``permissions`` of an installation token answer, or ``None`` when it is
    not an object. Only string values are kept (``read``, ``write``, ``admin``);
    with none left it is not known either (GitHub always grants ``metadata``)."""
    if not isinstance(value, dict):
        return None
    return {str(k): v for k, v in value.items() if isinstance(v, str)} or None


#: In-process tokens of GitHub Apps whose key is in a crew-hidden source.
_MEM_CACHE: dict[tuple[str, str], dict[str, Any]] = {}


def _spec_hash(spec: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()

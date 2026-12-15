"""Config and reconcile (#43, design v0.1 task T6).

A version 1 config file (``docs/modules/config.md``) says what one gateway's
Issue Radar EE should look like; reconcile brings the app there through the same
service functions the setup routes use (``ee_setup_routes``): credentials and
forges through ``_mutate`` with the routes' own validators, bindings through
``put_binding``, crews through the crew store the crew routes call. Reconcile
creates and updates; it never deletes (decision 10): what exists and is not in
the file is reported as ``unmanaged`` and left alone.

Routes (owner only, the setup routes' gate):

* ``POST /config/plan``  ``{"path": "/abs/issue-radar-ee.yaml"}`` or ``{"config": {...}}``
* ``POST /config/apply`` the same, plus ``"verify": false`` to skip binding verify
* ``GET /config/export[?format=yaml]`` the current state as a config, no secret values
* ``POST /config/export-bundle`` ``{"path": "/abs/new-file.yaml"}``: the gateway writes
  the config plus the ``file`` secret values it references to a new 0600 file. A
  person's credential (one only ``operator`` names) is left out as ``kind:
  not-carried`` unless ``"include_human_credentials": true`` (T19).

Security (``identities.md``, "Conditions for the tasks that write roles.json"):

* The gateway reads the config file itself. ``roles.json`` ``secret_dirs`` gets
  only the directory of the file it read (after ``realpath``), and only when a
  ``file`` credential of that file lives there; never a value from a request
  body or from the file's content. A relative ``path:`` is taken from that
  directory. A config sent as a JSON document registers no directory.
* Credentials and forges are written in one save, so a store never has
  credentials without a forge.
* No answer, log line or error carries a secret value. A bundle's values are
  read from a 0600 file and written to the gateway's own 0600 secrets file;
  they never cross HTTP. The export of a bundle is written by the gateway into
  a new 0600 file (``O_EXCL``), and the answer names only references.
* Forge calls: ``put_binding`` and ``verify_binding`` (``identity.credential_for``
  under ``acting_as``); a ``CredentialError`` is an answer, never a call under
  the owner's login.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import hmac
import json
import logging
import os
import re
import stat
import sys
import threading
import urllib.parse
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

from aiohttp import web

from . import ee_creds, ee_gateway, ee_steps, ee_triage, ee_via, identity, provider, store
from . import ee_setup_routes as setup
from .crew_routes import SCOPE_ANY, scope_alternatives, scope_never_matches
from . import crew_scope
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
MAX_CONFIG_BYTES = 1024 * 1024
TOP_KEYS = ("version", "credentials", "forges", "workspace_root", "gateway", "bindings", "own_logins",
            "release_look_secs")
BUNDLE_KEY = "secrets"
BINDING_KEYS = ("id", "forge", "project", "tracker", "roles", "humans", "merger_off", "triager_off", "settings",
                "crews", "steps")
CREW_KEYS = ("name", "credential", "role", "prompt_file", "author", "scope", "model", "extra_prompt", "paused",
             "auto_merge", "account", "retired")
#: #582: a crew whose own account the gateway makes when it creates the crew, as the page's "Add a
#: crew" does (GitLab: with the person's token on the gateway; GitHub: the repository's Apps pass).
ACCOUNT_NEW = "new"
STEP_KEYS = ("kind", "run", "rules_file", "every_secs", "timeout_secs", "env", "secrets")
REDMINE_KEYS = ("kind", "url", "project", "primary", "roles", "open_status", "closed_status")
#: Repository settings reconcile writes (``crew_store.write_settings``), with their type.
SETTINGS: dict[str, type] = {
    "claim_ttl_hours": int,
    "needs_human_label": str,
    "commit_trailer": str,
    "crew_answer_mentions": bool,
    # #455 (D2): upstream's switch for new-work wakes; on by default in EE.
    "crew_wake_on_new_work": bool,
    "crew_writable_labels": list,
    "crew_idle_secs": int,
    "release_channel": str,
}
#: What a refused value is told, where the type alone does not say it.
SETTING_HINTS = {"crew_idle_secs": "a whole number of seconds from 15 to 86400",
                 "release_channel": "an https:// address of a release channel, with no login, query or fragment"}
#: Settings with no default: exported only when the repository has them.
OPTIONAL_SETTINGS = ("release_channel",)
STEP_ENV_REFUSED = re.compile(r"TOKEN|SECRET|KEY|PASSWORD", re.IGNORECASE)
#: A step gets a role's token by name. Never ``operator``: a step is a command
#: from the config, and an approval made with the person's token counts as human.
STEP_SECRET_RE = re.compile(r"^role:(automation|triager|merger)$")
MIN_EVERY_SECS = 30
MAX_TIMEOUT_SECS = 1800
MAX_CREW_NAME = 64
MAX_PROMPT = 20000
#: A credential whose value is in the bundle's ``secrets`` section.
BUNDLED = "bundled"
#: A person's credential a bundle left out (T19): the role is refused on the target.
NOT_CARRIED = ee_creds.NOT_CARRIED
#: Roles a person holds. Their credentials stay off another machine by default: crews
#: run as the same OS user there and could approve as the person.
HUMAN_ROLES = (identity.OPERATOR,)
#: Roles a second-gateway bundle leaves out (operation C, #194, #568): it carries no account
#: for them and switches both off on every repository, so the gateway it is applied on
#: merges and triages a repository only once a person gives the row an account there.
NOT_HERE_ROLES = (identity.MERGER, identity.TRIAGER)
SECOND_GATEWAY_LINE = "# Second gateway: merger and triager not carried\n"
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?$")
LOGIN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,254}(\[bot\])?$")
MAX_OWN_LOGINS = 1000
PAUSE_REASON = "paused by ee-config"
OPS = ("create", "update", "noop", "unmanaged", "unsupported", "error")
#: The detail of an ``unmanaged`` row, and the line under the table when there is one (#395):
#: "unmanaged" alone reads as broken, while apply only leaves the thing as it is.
UNMANAGED_DETAIL = "exists, not in this file: left as it is"
UNMANAGED_LINE = "{n} not in this file: apply does not change or remove them."

BUNDLE_HEADER = """\
# Issue Radar EE config bundle WITH SECRET VALUES (ee-config export --with-secrets).
#
# Anyone who can read this file can act as every role below on its forge.
# Keep it mode 0600, move it only over an encrypted channel (scp, ssm), apply it
# on the other gateway with `ee-config apply <this file>`, then delete it.
# Never commit it, attach it to a ticket or paste it into a chat.
#
# Both gateways may stay up. Their crews share the issues through their claims.
# Which gateway merges and triages a repository is said in that repository's
# Merging and triage block on each gateway's Setup page.
#
# Carried here (section `secrets`): {carried}
# Not carried, read from their own source on the target machine: {not_carried}
# People's credentials: {human}
"""
HUMAN_LEFT_OUT = ("not carried: {refs}. Set up by the person on the new machine if wanted (setup page); "
                  "until then their dashboard actions there are refused, and approvals they make on the "
                  "forge still count")
HUMAN_INCLUDED = ("CARRIED: {refs} (--include-human-credentials). Crews on the target run as the same OS "
                  "user and could act, and approve, as that person")

# One reconcile at a time in this process (plan reads what apply would write).
# Reentrant: ee_use_factory holds it across reading the state, comparing the
# plan that was shown, and the apply.
_APPLY_LOCK = threading.RLock()


class ConfigInvalid(SetupError):
    """``config_invalid`` with every problem found, as ``{path, message}``."""

    def __init__(self, problems: list[dict[str, str]]) -> None:
        super().__init__(400, "config_invalid", "; ".join(f"{p['path']}: {p['message']}" for p in problems[:20]))
        self.problems = problems


# ------------------------------------------------------------------ reading


def _yaml() -> Any:
    try:
        import yaml
    except ImportError:
        raise SetupError(500, "config_invalid", "reading a config needs PyYAML (pyyaml>=6)") from None
    return yaml


def read_config_file(path: Any) -> tuple[Any, str]:
    """``(document, directory)`` of the config file at *path*, read by the gateway.

    Refused unless it is a regular file of the gateway user that no one else can
    write (a config names where secrets are), at most 1 MiB. A file with a
    ``secrets`` section (a bundle) must be mode 0600. A YAML error is reported by
    line only: the parser's message can quote the file."""
    if not isinstance(path, str) or not os.path.isabs(path) or "\x00" in path or len(path) > 4096:
        raise SetupError(400, "bad_request", "path must be an absolute file path")
    real = os.path.realpath(path)
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(real, flags)
    except OSError as exc:
        raise SetupError(400, "config_invalid", f"cannot open {path} ({exc.strerror})") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise SetupError(400, "config_invalid", f"{path} is not a regular file")
        if hasattr(os, "getuid") and st.st_uid != os.getuid():
            raise SetupError(400, "config_invalid", f"{path} must belong to the user that runs the gateway")
        mode = stat.S_IMODE(st.st_mode)
        if mode & 0o022:
            raise SetupError(400, "config_invalid", f"{path} is writable by others (mode {mode:04o})")
        data = b""
        while len(data) <= MAX_CONFIG_BYTES:
            more = os.read(fd, MAX_CONFIG_BYTES + 1 - len(data))
            if not more:
                break
            data += more
    finally:
        os.close(fd)
    if len(data) > MAX_CONFIG_BYTES:
        raise SetupError(400, "config_invalid", f"{path} is larger than {MAX_CONFIG_BYTES} bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise SetupError(400, "config_invalid", f"{path} is not UTF-8") from None
    yaml = _yaml()
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark is not None else ""
        raise SetupError(400, "config_invalid", f"{path} is not valid YAML{where}") from None
    if isinstance(doc, dict) and BUNDLE_KEY in doc and mode & 0o077:
        raise SetupError(
            400, "credential_mode", f"{path} carries secret values and must be mode 0600 (is {mode:04o})"
        )
    return doc, os.path.dirname(real)


# ---------------------------------------------------------------- the model


@dataclass
class Crew:
    name: str
    credential: str | None = None  # a triage crew: the binding's triager reference
    triage: bool = False
    prompt_file: str | None = None
    author: dict[str, str] | None = None
    labels: list[str] | None = None
    model: str | None = None
    extra_prompt: str | None = None
    paused: bool | None = None
    #: "Arm auto-merge when green". ``None``: the file does not say; a new crew is then
    #: created with it off, and an existing crew keeps what it has.
    auto_merge: bool | None = None
    #: #582, ``account: new``: the gateway makes this crew's own account when it creates it.
    account_new: bool = False
    #: #582, ``retired: true``: retire this crew (its claims are released, its account removed).
    retire: bool = False


@dataclass
class Binding:
    id: str
    forge: str
    project: str
    key: provider.RepoKey
    roles: dict[str, str]
    tracker: dict[str, Any] | None  # the managed fields of a trackers.json entry; None: {kind: forge}
    tracker_managed: bool
    settings: dict[str, Any] | None
    crews: list[Crew]
    steps: dict[str, dict[str, Any]]  # step name -> spec, checked by ee_steps.check_step
    humans: list[str] | None = None  # people whose approval the built-in merger counts; None: left alone
    merger_off: bool = False  # true: merging switched off for this binding (merger.md); no key: left alone
    triager_off: bool = False  # true: triage switched off for this binding (#496); no key: left alone
    #: ``merger_off: false`` / ``triager_off: false`` (#568): the file wants it on, as a moved
    #: bundle carries a repository that merged or triaged; turned on after the binding is
    #: written, through the page's own route and its checks.
    merger_on: bool = False
    triager_on: bool = False


@dataclass
class Desired:
    creds: dict[str, dict[str, Any]] = field(default_factory=dict)
    bundled: dict[str, str] = field(default_factory=dict)
    forges: dict[str, dict[str, Any]] = field(default_factory=dict)
    secret_dir: str | None = None
    workspace_root: str | None = None
    bindings: list[Binding] = field(default_factory=list)
    not_carried: set[str] = field(default_factory=set)
    own_logins: dict[str, set[str]] = field(default_factory=dict)
    #: #602: how often the gateway looks for a new release (``ee_release_notice``), or None.
    release_look_secs: int | None = None
    #: A move's crew ids (#311): binding id -> crew name -> crew id. A crew this apply
    #: makes gets its id from here; empty means new ids, as always.
    crew_ids: dict[str, dict[str, str]] = field(default_factory=dict)


def own_secrets_file() -> Path:
    """The gateway's own secrets file: where an applied bundle's values go (0600)."""
    return ee_creds.secrets_dir() / "secrets.yaml"


def _scope(key: provider.RepoKey) -> Path:
    return store.provider_root(root=None, provider=key.provider, host=key.host)


def _tracker_key(key: provider.RepoKey) -> str:
    return f"{key.host}/{key.owner}/{key.repo}"


class _Problems:
    def __init__(self) -> None:
        self.items: list[dict[str, str]] = []

    def add(self, path: str, message: str) -> None:
        self.items.append({"path": path, "message": message})

    def check(self, path: str, fn: Any, *args: Any) -> Any:
        """``fn(*args)``, with a ``SetupError`` recorded at *path* (returns ``None``)."""
        try:
            return fn(*args)
        except SetupError as exc:
            self.add(path, exc.message)
            return None


def _keys_only(p: _Problems, path: str, body: dict[str, Any], allowed: tuple[str, ...]) -> None:
    extra = sorted(k for k in body if k not in allowed)
    if extra:
        shown = ", ".join(k for k in extra if isinstance(k, str) and setup.FIELD_NAME_RE.match(k)) or "?"
        p.add(path, f"unknown key(s): {shown}; allowed: {', '.join(allowed)}")


def _scan_values(p: _Problems, value: Any, path: str) -> None:
    """A value-shaped string anywhere outside ``secrets`` is a validation error;
    the message names the place, never the value."""
    if isinstance(value, str):
        if setup.VALUE_SHAPED.search(value):
            p.add(path, "looks like a secret value; the config holds references, values go into secrets.yaml")
    elif isinstance(value, dict):
        for k, v in value.items():
            _scan_values(p, k, f"{path} (key)")
            _scan_values(p, v, f"{path}.{k}" if isinstance(k, str) and len(k) < 64 else path)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _scan_values(p, v, f"{path}[{i}]")


def _str(p: _Problems, path: str, value: Any, *, max_len: int = 1024, required: bool = True) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or (required and not value) or len(value) > max_len or "\x00" in value:
        p.add(path, f"must be a string of at most {max_len} characters")
        return None
    return value


def parse(doc: Any, base_dir: str | None, roles: dict[str, Any]) -> Desired:
    """Check the whole document against *roles* (the current store) and return
    what it asks for. Nothing is written; every problem is collected and raised
    as one :class:`ConfigInvalid`."""
    p = _Problems()
    if not isinstance(doc, dict):
        raise ConfigInvalid([{"path": "$", "message": "the config must be a mapping"}])
    bundle = doc.get(BUNDLE_KEY)
    _keys_only(p, "$", doc, (*TOP_KEYS, BUNDLE_KEY))
    if doc.get("version") != SCHEMA_VERSION:
        p.add("version", f"must be {SCHEMA_VERSION}")
    _scan_values(p, {k: v for k, v in doc.items() if k != BUNDLE_KEY}, "$")
    if bundle is not None and base_dir is None:
        p.add(BUNDLE_KEY, "a bundle carries secret values: send its path, not its content")
    if bundle is not None and not (
        isinstance(bundle, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in bundle.items())
    ):
        p.add(BUNDLE_KEY, "must map credential references to string values")
        bundle = {}
    out = Desired()
    roots = ee_creds.secret_roots(roles)
    config_dir = os.path.realpath(base_dir) if base_dir else None
    dir_problem = ee_creds.secret_dir_problem(config_dir) if config_dir else "no config file"

    # credentials
    creds = doc.get("credentials") or {}
    if not isinstance(creds, dict):
        p.add("credentials", "must be a mapping of reference -> source")
        creds = {}
    for ref, body in creds.items():
        where = f"credentials.{ref}" if isinstance(ref, str) and ee_creds.REF_RE.match(ref) else "credentials"
        if not isinstance(ref, str) or not ee_creds.REF_RE.match(ref):
            p.add(where, f"reference names must match {ee_creds.REF_RE.pattern}")
            continue
        if not isinstance(body, dict):
            p.add(where, "must be a mapping with kind")
            continue
        if body.get("kind") == BUNDLED:
            _keys_only(p, where, body, ("kind",))
            value = (bundle or {}).get(ref)
            if bundle is None:
                p.add(where, "kind bundled is only valid in a bundle (a file with a secrets section)")
            elif not value or "\x00" in value or len(value.encode("utf-8")) > ee_creds.MAX_SECRET_BYTES:
                p.add(where, f"secrets.{ref} must be a non-empty value of at most {ee_creds.MAX_SECRET_BYTES} bytes")
            else:
                out.bundled[ref] = value
                out.creds[ref] = {"kind": "file", "path": str(own_secrets_file()), "key": ref}
            continue
        if body.get("kind") == NOT_CARRIED:
            _keys_only(p, where, body, ("kind",))
            out.not_carried.add(ref)
            out.creds[ref] = {"kind": NOT_CARRIED}
            continue
        spec = p.check(where, setup._spec_from_body, body)
        if spec is None:
            continue
        if spec["kind"] == "file":
            path = os.path.expanduser(spec["path"])
            if not os.path.isabs(path):
                if base_dir is None:
                    p.add(where, "a relative path needs the config file: send its path")
                    continue
                path = os.path.join(base_dir, path)
            path = os.path.normpath(path)
            spec["path"] = path
            real_dir = os.path.dirname(os.path.realpath(path))
            allowed = [*roots]
            if config_dir and real_dir == config_dir and config_dir not in roots and bundle is None:
                if dir_problem:
                    if not any(x["path"] == "credentials" and dir_problem in x["message"] for x in p.items):
                        p.add("credentials", f"the config's folder cannot hold secrets ({dir_problem}); "
                                             "move the config and secrets.yaml to a plain folder")
                    continue
                allowed.append(config_dir)
                out.secret_dir = config_dir
            why = ee_creds.check_secret_path(path, allowed)
            if why:
                p.add(where, f"{why} (a secrets file must be next to the config or in {ee_creds.secrets_dir()})")
                continue
            try:
                # Read now (mode, owner, the key), so a missing value stops the plan
                # before any write. The value is dropped; messages name paths and keys.
                ee_creds._read_file(ref, spec, allowed)
            except ee_creds.CredentialError as exc:
                p.add(where, f"{exc.code}: {exc.message}")
                continue
        out.creds[ref] = spec
    for ref in sorted(set(bundle or {}) - set(out.bundled)):
        if not (isinstance(creds.get(ref), dict) and creds[ref].get("kind") == BUNDLED):
            p.add(f"{BUNDLE_KEY}.{ref}" if ee_creds.REF_RE.match(ref) else BUNDLE_KEY,
                  "has no credential of kind bundled")

    # forges
    forges = doc.get("forges") or {}
    if not isinstance(forges, dict):
        p.add("forges", "must be a mapping of forge id -> forge")
        forges = {}
    for fid, body in forges.items():
        where = f"forges.{fid}" if isinstance(fid, str) and ee_creds.REF_RE.match(fid) else "forges"
        if not isinstance(body, dict):
            p.add(where, "must be a mapping")
            continue
        forge = p.check(where, setup.forge_from_body, fid, body)
        if forge is not None:
            out.forges[fid] = forge
    via_of: dict[str, str] = {}  # a local sign-in proxy (ee_via) serves one forge host
    for fid, forge in out.forges.items():
        if forge.get("via") is not None and via_of.setdefault(forge["via"], forge["host"]) != forge["host"]:
            p.add(f"forges.{fid}.via", f"is already the local sign-in proxy of {via_of[forge['via']]}")

    root = doc.get("workspace_root")
    if root is not None:
        text = _str(p, "workspace_root", root)
        if text:
            expanded = os.path.normpath(os.path.expanduser(text))
            if not os.path.isabs(expanded):
                p.add("workspace_root", "must be an absolute path or start with ~")
            elif why := ee_creds.secret_dir_problem(expanded):
                # The shims' crew workspace (shims.json crew_ws): not home itself, not
                # hidden, not ~/.issue-radar-ee or the data home.
                p.add("workspace_root", f"cannot hold crew workspaces: {why}")
            else:
                out.workspace_root = expanded

    if "gateway" in doc:
        # #568: no gateway-wide triager or merger switch any more.
        p.add("gateway", "not a key any more: " + ee_gateway.ROLES_PER_REPOSITORY
              + " (merger_off and triager_off on a binding)")

    # bindings
    bindings = doc.get("bindings") or []
    if not isinstance(bindings, list):
        p.add("bindings", "must be a list")
        bindings = []
    seen: set[str] = set()
    for i, body in enumerate(bindings):
        b = _parse_binding(p, f"bindings[{i}]", body, out, roles)
        if b is None:
            continue
        if b.id in seen:
            p.add(f"bindings[{i}].id", f"binding id {b.id} is used twice")
        seen.add(b.id)
        out.bindings.append(b)

    _parse_own_logins(p, doc.get("own_logins"), out)
    if "release_look_secs" in doc:
        # #602: the gateway's own value, as the Settings page's line sets it.
        from . import ee_release_notice as notice

        look = doc["release_look_secs"]
        if type(look) is not int or look not in notice.LOOK_CHOICES:
            p.add("release_look_secs", "must be one of " + ", ".join(str(c) for c in notice.LOOK_CHOICES)
                  + " (seconds; 0 is only at start and on Check now)")
        else:
            out.release_look_secs = look
    _drop_legacy_marks(out)
    _check_not_carried(p, out)
    if not p.items:
        _check_final(p, out, roles)
    if p.items:
        raise ConfigInvalid(p.items)
    return out


def _parse_own_logins(p: _Problems, value: Any, out: Desired) -> None:
    """``own_logins: {host: [login]}``: logins the app's own accounts had (the
    merger's ``own-logins.json``), so an approval by a retired crew never counts as
    a person's here either."""
    if value is None:
        return
    if not isinstance(value, dict):
        p.add("own_logins", "must map a forge host to a list of logins")
        return
    for host, logins in value.items():
        if not isinstance(host, str) or not HOST_RE.match(host):
            p.add("own_logins", "keys must be forge host names")
            continue
        where = f"own_logins.{host}"
        if not isinstance(logins, list) or len(logins) > MAX_OWN_LOGINS or not all(
            isinstance(x, str) and LOGIN_RE.match(x) for x in logins
        ):
            p.add(where, f"must be a list of at most {MAX_OWN_LOGINS} logins")
            continue
        out.own_logins[host.lower()] = {x.casefold() for x in logins}


def _drop_legacy_marks(d: Desired) -> None:
    """#568: a second-gateway bundle of an earlier release names a ``not-carried`` credential
    as the merger and the triager (the "added gateway" mark). It is read as the start-up
    migration reads such a gateway: the reference goes, and that role is off on each binding
    it reached. A marker nothing names any more is dropped with it."""
    if not d.not_carried:
        return
    roles_ = (identity.MERGER, identity.TRIAGER)
    for fid, forge in d.forges.items():
        named = forge.get("roles") or {}
        for role in roles_:
            if named.get(role) in d.not_carried:
                del named[role]
                for b in d.bindings:
                    if b.forge == fid:
                        setattr(b, f"{role}_off", True)
    for b in d.bindings:
        keys = (b.tracker or {}).get("keys") or {}
        for role in roles_:
            if b.roles.get(role) in d.not_carried:
                del b.roles[role]
                setattr(b, f"{role}_off", True)
            if keys.get(role) in d.not_carried:
                del keys[role]
                setattr(b, f"{role}_off", True)
    used = {ref for forge in d.forges.values() for ref in (forge.get("roles") or {}).values()}
    used |= {forge.get("fallback") for forge in d.forges.values()}
    for b in d.bindings:
        used |= set(b.roles.values()) | set(((b.tracker or {}).get("keys") or {}).values())
        used |= {c.credential for c in b.crews if c.credential}
    for ref in sorted(d.not_carried - used):
        d.not_carried.discard(ref)
        d.creds.pop(ref, None)


def _check_not_carried(p: _Problems, d: Desired) -> None:
    """A ``not-carried`` credential is a person's: only ``operator`` may name it, and,
    in a second-gateway bundle (#194), ``merger`` and ``triager``."""
    if not d.not_carried:
        return
    users: list[tuple[str, str, str]] = []  # (where, role, ref)
    for fid, forge in d.forges.items():
        users += [(f"forges.{fid}.roles", r, ref) for r, ref in (forge.get("roles") or {}).items()]
        if forge.get("fallback") not in (None, "none"):
            users.append((f"forges.{fid}.fallback", "fallback", forge["fallback"]))
    for b in d.bindings:
        users += [(f"binding {b.id} roles", r, ref) for r, ref in b.roles.items()]
        users += [(f"binding {b.id} tracker", r, ref) for r, ref in ((b.tracker or {}).get("keys") or {}).items()]
        # A triage crew acts as the triager (its credential is the triager's).
        users += [(f"binding {b.id} crew {c.name}", identity.TRIAGER if c.triage else "crew", c.credential)
                  for c in b.crews if c.credential]
    for where, role, ref in users:
        if ref in d.not_carried and role not in HUMAN_ROLES:
            p.add(where, f"{role} names {ref}, which is not carried (a person's credential); only operator may")


def human_refs(roles: dict[str, Any]) -> tuple[set[str], dict[str, set[str]]]:
    """``(people's credentials, shared)``: every reference a person's role
    (``operator``) names on a forge, a binding or a Redmine tracker, and those of
    them another role also names (a forge ``fallback``, a tracker key), with those
    roles. The setup routes and the config refuse most sharing; these two are not
    checked there."""
    from . import redmine_tracker

    named: dict[str, set[str]] = {}

    def add(role: str, ref: Any) -> None:
        if isinstance(ref, str) and ee_creds.REF_RE.match(ref):  # a tracker key file path is no reference
            named.setdefault(ref, set()).add(role)

    for forge in (roles.get("forges") or {}).values():
        for r, ref in (forge.get("roles") or {}).items():
            add(r, ref)
        if forge.get("fallback") not in (None, "none"):
            add("fallback", forge["fallback"])
    for binding in (roles.get("bindings") or {}).values():
        for r, ref in (binding.get("roles") or {}).items():
            add(r, ref)
        for ref in (binding.get("crews") or {}).values():
            add("crew", ref)
    for t in redmine_tracker.load_bindings().values():
        keys = t.get("keys") if isinstance(t, dict) else None
        for r, ref in (keys.items() if isinstance(keys, dict) else ()):
            add(r, ref)
    human = {ref for ref, rs in named.items() if rs & set(HUMAN_ROLES)}
    return human, {ref: named[ref] - set(HUMAN_ROLES) for ref in human if named[ref] - set(HUMAN_ROLES)}


def _parse_binding(p: _Problems, where: str, body: Any, out: Desired, roles: dict[str, Any]) -> Binding | None:
    if not isinstance(body, dict):
        p.add(where, "must be a mapping")
        return None
    _keys_only(p, where, body, BINDING_KEYS)
    bid = p.check(f"{where}.id", setup._check_id, body.get("id"), "binding id")
    fid = body.get("forge")
    forge = out.forges.get(fid) if isinstance(fid, str) else None
    if forge is None and isinstance(fid, str):
        forge = roles["forges"].get(fid)
    if forge is None:
        p.add(f"{where}.forge", "must name a forge in this file or in GET /forges")
        return None
    key = p.check(f"{where}.project", setup._repo_key, forge, body.get("project"))
    roles_map = p.check(f"{where}.roles", setup._ref_map, body.get("roles"), "roles",
                        lambda r: r in setup.ROLE_NAMES) or {}
    if bid is None or key is None:
        return None
    b = Binding(id=bid, forge=fid, project=f"{key.owner}/{key.repo}", key=key, roles=roles_map,
                tracker=None, tracker_managed="tracker" in body, settings=None,
                crews=[], steps={})
    if "humans" in body:
        h = body.get("humans")
        if not (isinstance(h, list) and len(h) <= setup.MAX_HUMANS
                and all(isinstance(x, str) and setup.HUMAN_LOGIN_RE.match(x) for x in h)):
            p.add(f"{where}.humans", f"must be a list of at most {setup.MAX_HUMANS} forge logins of people (no bots)")
        else:
            b.humans = sorted(set(h), key=str.casefold)
    for key, route in (("merger_off", "merger"), ("triager_off", "triager")):
        if key not in body:
            continue
        # #568: false turns it on after the binding is written, through PUT
        # /bindings/{id}/merger or /triager and their checks (who approves, an account of
        # its own); a refusal there leaves it off and is named (`_switches_on`).
        if body.get(key) is True:
            setattr(b, key, True)
        elif body.get(key) is False:
            setattr(b, key.replace("_off", "_on"), True)
        else:
            p.add(f"{where}.{key}", f"must be true or false, or left out (false turns it on with "
                                    f"PUT /bindings/{{id}}/{route} and its checks)")

    # No tracker key: trackers.json is left alone (reconcile never deletes).
    tracker = body.get("tracker", {"kind": "forge"})
    if not isinstance(tracker, dict) or tracker.get("kind") not in ("forge", "redmine"):
        p.add(f"{where}.tracker", "tracker_unsupported: kind must be forge or redmine")
    elif tracker["kind"] == "redmine":
        _keys_only(p, f"{where}.tracker", tracker, REDMINE_KEYS)
        url = _str(p, f"{where}.tracker.url", tracker.get("url"))
        parsed = urllib.parse.urlparse(url or "")
        if url and (parsed.scheme not in ("http", "https") or not parsed.hostname):
            p.add(f"{where}.tracker.url", "must be an http(s) URL")
        project = _str(p, f"{where}.tracker.project", tracker.get("project"), max_len=200)
        primary = tracker.get("primary", True)
        if not isinstance(primary, bool):
            p.add(f"{where}.tracker.primary", "must be true or false")
        keys = p.check(f"{where}.tracker.roles", setup._ref_map, tracker.get("roles"), "tracker.roles",
                       lambda r: r in setup.ROLE_NAMES) or {}
        b.tracker = {"kind": "redmine", "url": (url or "").rstrip("/"), "project": project,
                     "primary": primary, "keys": keys}
        for name in ("open_status", "closed_status"):
            if name in tracker:
                v = tracker[name]
                if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
                    p.add(f"{where}.tracker.{name}", "must be a Redmine status id (a positive integer)")
                else:
                    b.tracker[name] = v
    else:
        _keys_only(p, f"{where}.tracker", tracker, ("kind",))

    settings = body.get("settings")
    if settings is not None:
        if not isinstance(settings, dict):
            p.add(f"{where}.settings", "must be a mapping")
        else:
            b.settings = {}
            for name, value in settings.items():
                typ = SETTINGS.get(name) if isinstance(name, str) else None
                if typ is None:
                    p.add(f"{where}.settings", f"unknown setting; known: {', '.join(SETTINGS)}")
                else:
                    norm = _setting(name, value)
                    if norm is None:
                        p.add(f"{where}.settings.{name}", f"not a valid {name} ({SETTING_HINTS.get(name, typ.__name__)})")
                    else:
                        b.settings[name] = norm

    crews = body.get("crews") or []
    if not isinstance(crews, list):
        p.add(f"{where}.crews", "must be a list")
        crews = []
    names: set[str] = set()
    for j, cbody in enumerate(crews):
        crew = _parse_crew(p, f"{where}.crews[{j}]", cbody)
        if crew is None:
            continue
        if crew.name in names:
            p.add(f"{where}.crews[{j}].name", f"crew name {crew.name} is used twice in this binding")
        names.add(crew.name)
        if crew.triage:
            # The triager's own account (triage.md); never automation's, which a step
            # role falls back to, and never the owner's.
            crew.credential = roles_map.get(identity.TRIAGER) or (forge.get("roles") or {}).get(identity.TRIAGER)
            if not crew.credential:
                p.add(f"{where}.crews[{j}].role", "a triage crew acts as the triager: name roles.triager "
                                                  "on this binding or on its forge")
        b.crews.append(crew)

    steps = body.get("steps") or {}
    if not isinstance(steps, dict):
        p.add(f"{where}.steps", "must be a mapping of step name -> step")
        steps = {}
    for name, sbody in steps.items():
        if not isinstance(name, str) or not ee_creds.REF_RE.match(name):
            p.add(f"{where}.steps", f"step names must match {ee_creds.REF_RE.pattern}")
            continue
        if _check_step(p, f"{where}.steps.{name}", sbody):
            # The runner's own rules on top (step names, which roles a secret may name).
            problems = ee_steps.check_step(name, sbody)
            for problem in problems:
                p.add(f"{where}.steps.{name}", problem)
            if not problems:
                b.steps[name] = dict(sbody)
    return b


def _setting(name: str, value: Any) -> Any:
    """*value* as the crew store would keep it (its own validators), or ``None``
    when the store would drop it; comparing stored and wanted values then agrees."""
    from . import crew_store_records as rec

    if name == "claim_ttl_hours":
        return rec._validated_ttl_hours(value) if isinstance(value, int) and not isinstance(value, bool) else None
    if name in ("crew_answer_mentions", "crew_wake_on_new_work"):
        return value if isinstance(value, bool) else None
    if name in ("needs_human_label", "commit_trailer"):
        return rec._validated_text_setting(value) if isinstance(value, str) else None
    if name == "crew_idle_secs":
        # Refused outside the store's range instead of clamped: the file would say
        # one number and the crews would run on another.
        low, high = rec.CREW_IDLE_SECS_RANGE
        return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None
    if name == "release_channel":
        return rec._validated_release_channel(value) if isinstance(value, str) else None
    if name == "crew_writable_labels":
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value) or len(value) > 50:
            return None
        norm = rec._validated_label_list(value)
        return norm if norm is not None and len(norm) == len({x.strip() for x in value if x.strip()}) else None
    return None


def _scope_in(scope: Any) -> list[str] | None:
    """A config ``scope`` as the crew store keeps it, or ``None`` when it is not one.

    EE (#147): a flat list of conditions; the string ``"||"`` on its own is an OR
    between its neighbours, rows without it between them are joined by AND, and AND
    binds tighter (``crew_scope``). The form before #147 is still read: an entry that
    is a list means "any of" (#47). Either way the store gets ``crew_scope.to_stored``
    (#154): the form a release before #147 reads, where that says the same, so a roll
    back does not switch the crew off; the plan compares scopes by meaning
    (``crew_scope.same``), so a store in either form plans no change for the same
    scope. No name may contain ``" || "``, a name inside a list may not start or end
    with ``||``, and a list inside an inner list is refused."""
    def name(x: Any, inner: bool = False) -> bool:
        if not isinstance(x, str) or not x.strip() or SCOPE_ANY in x or any(c in x for c in "\n\r\x00"):
            return False
        return not (inner and (x.strip().startswith("||") or x.strip().endswith("||")))

    if not isinstance(scope, list):
        return None
    out: list[str] = []
    for entry in scope:
        if isinstance(entry, str) and entry.strip() == crew_scope.OR:
            out.append(crew_scope.OR)
        elif name(entry):
            out.append(entry.strip())
        elif isinstance(entry, list) and entry and all(name(x, inner=True) for x in entry):
            out.append(SCOPE_ANY.join(x.strip() for x in entry))
        else:
            return None
    if crew_scope.too_deep(out):  # #381: a scope this deep takes no issue
        return None
    return crew_scope.to_stored(out)


def _scope_out(labels: Any) -> list[Any]:
    """A stored scope as a config writes it (#147): the new form, conditions and
    ``"||"`` rows. A scope whose new form would be too long keeps its old form, an
    any-of entry written as a list. An entry typed by hand with one alternative left
    (``a || ``) is written as that name, and one with none is left out."""
    out: list[Any] = []
    rows = crew_scope.to_rows([str(x) for x in labels or []])
    for entry in rows:
        if entry == crew_scope.OR:
            if out and out[-1] != crew_scope.OR:
                out.append(entry)
            continue
        alternatives = scope_alternatives(str(entry))
        if alternatives:
            out.append(alternatives if len(alternatives) > 1 else alternatives[0])
    while out and out[-1] == crew_scope.OR:
        out.pop()
    return out


def _parse_crew(p: _Problems, where: str, body: Any) -> Crew | None:
    if not isinstance(body, dict):
        p.add(where, "must be a mapping")
        return None
    _keys_only(p, where, body, CREW_KEYS)
    name = body.get("name")
    if not isinstance(name, str) or not name.strip() or name != name.strip() or len(name) > MAX_CREW_NAME or any(
        c in name for c in "\n\r\x00"
    ):
        p.add(f"{where}.name", f"must be a one-line name of at most {MAX_CREW_NAME} characters")
        return None
    crew = Crew(name=name)
    # #582: `retired: true` names a crew to retire; nothing else of the entry is read.
    if "retired" in body:
        if body["retired"] is not True:
            p.add(f"{where}.retired", "must be true; leave it out for a crew that stays")
            return None
        if set(body) - {"name", "retired"}:
            p.add(where, "a crew to retire has only name and retired: true")
            return None
        crew.retire = True
        return crew
    role = body.get("role")
    if role is not None and role != identity.TRIAGER:
        p.add(f"{where}.role", "the only crew role is triager")
    crew.triage = role == identity.TRIAGER
    cred = body.get("credential")
    account = body.get("account")
    if account is not None and account != ACCOUNT_NEW:
        p.add(f"{where}.account", f"the only value is {ACCOUNT_NEW}: the gateway makes the crew's own account")
    crew.account_new = account == ACCOUNT_NEW
    if [crew.triage, cred is not None, account is not None].count(True) != 1:
        p.add(where, f"a crew has one of credential, account: {ACCOUNT_NEW} or role: triager, and only one")
    if cred is not None:
        if not isinstance(cred, str) or not ee_creds.REF_RE.match(cred):
            p.add(f"{where}.credential", "must be a credential reference")
        else:
            crew.credential = cred
    if "prompt_file" in body:
        if not crew.triage:
            p.add(f"{where}.prompt_file", "only a crew with role: triager has a prompt_file")
        path = _str(p, f"{where}.prompt_file", body["prompt_file"], max_len=300)
        if path and (not ee_steps._repo_path_ok(path) or "." in path.split("/") or path.startswith(":")):
            p.add(f"{where}.prompt_file", "must be a path inside the repository, relative to its root")
        elif path:
            crew.prompt_file = path
    elif crew.triage:
        p.add(f"{where}.prompt_file", "a crew with role: triager needs a prompt_file on the default branch")
    if crew.triage and "extra_prompt" in body:
        p.add(f"{where}.extra_prompt", "a triage crew's prompt is its prompt_file; extra_prompt is not used")
    author = body.get("author")
    if author is not None:
        if not isinstance(author, dict) or set(author) - {"name", "email"} or not all(
            isinstance(v, str) and 0 < len(v) <= 200 and "\n" not in v for v in author.values()
        ):
            p.add(f"{where}.author", "must be {name, email}")
        else:
            crew.author = dict(author)
    scope = body.get("scope")
    if scope is not None:
        labels = _scope_in([scope] if isinstance(scope, str) else scope)
        if labels is None:
            p.add(f"{where}.scope", "must be a label name or a list of them, with the entry '||' for OR "
                                    "between its neighbours (AND binds tighter); an entry may also be a list "
                                    f"of label names, meaning any of them; no name may contain '{SCOPE_ANY}'; "
                                    f"'(' and ')' bracket a group, at most {crew_scope.MAX_DEPTH} deep")
        else:
            crew.labels = labels
    if "model" in body:
        crew.model = _str(p, f"{where}.model", body["model"], max_len=200, required=False) or ""
    if "extra_prompt" in body:
        text = body["extra_prompt"]
        if not isinstance(text, str) or len(text) > MAX_PROMPT or "\x00" in text:
            p.add(f"{where}.extra_prompt", f"must be a string of at most {MAX_PROMPT} characters")
        else:
            crew.extra_prompt = text
    if "paused" in body:
        if not isinstance(body["paused"], bool):
            p.add(f"{where}.paused", "must be true or false")
        else:
            crew.paused = body["paused"]
    if "auto_merge" in body:
        if crew.triage:
            p.add(f"{where}.auto_merge", "a triage crew opens no merge request; auto_merge is not used")
        elif not isinstance(body["auto_merge"], bool):
            p.add(f"{where}.auto_merge", "must be true or false")
        else:
            crew.auto_merge = body["auto_merge"]
    return crew


def _check_step(p: _Problems, where: str, body: Any) -> bool:
    """The step schema (``merger.md``); ``ee_steps.check_step`` adds the runner's own
    rules."""
    if not isinstance(body, dict):
        p.add(where, "must be a mapping")
        return False
    before = len(p.items)
    _keys_only(p, where, body, STEP_KEYS)
    kind = body.get("kind")
    if kind == "command":
        run = body.get("run")
        if not isinstance(run, list) or not run or not all(isinstance(x, str) and x and "\x00" not in x for x in run):
            p.add(f"{where}.run", "must be a non-empty list of strings (argv)")
    elif kind == "builtin":
        if not isinstance(body.get("rules_file"), str) or not body["rules_file"]:
            p.add(f"{where}.rules_file", "a builtin step needs rules_file")
    else:
        p.add(f"{where}.kind", "must be command or builtin")
    every = body.get("every_secs", 60)
    if isinstance(every, bool) or not isinstance(every, int) or every < MIN_EVERY_SECS:
        p.add(f"{where}.every_secs", f"must be an integer >= {MIN_EVERY_SECS}")
    if "timeout_secs" in body:
        t = body["timeout_secs"]
        if isinstance(t, bool) or not isinstance(t, int) or not 0 < t <= MAX_TIMEOUT_SECS:
            p.add(f"{where}.timeout_secs", f"must be an integer from 1 to {MAX_TIMEOUT_SECS}")
    env = body.get("env") or {}
    if not isinstance(env, dict):
        p.add(f"{where}.env", "must be a mapping")
    else:
        for name, value in env.items():
            if not isinstance(name, str) or not setup.ENV_NAME_RE.match(name):
                p.add(f"{where}.env", "names must be environment variable names")
            elif STEP_ENV_REFUSED.search(name):
                p.add(f"{where}.env.{name}", "a TOKEN, SECRET, KEY or PASSWORD goes into secrets, not env")
            if not isinstance(value, str):
                p.add(f"{where}.env", "values must be strings")
    secrets = body.get("secrets") or {}
    if not isinstance(secrets, dict):
        p.add(f"{where}.secrets", "must be a mapping")
    else:
        for name, value in secrets.items():
            if not isinstance(name, str) or not setup.ENV_NAME_RE.match(name):
                p.add(f"{where}.secrets", "names must be environment variable names")
            if not isinstance(value, str) or not STEP_SECRET_RE.match(value):
                p.add(f"{where}.secrets", "values must be role:<automation|triager|merger> (never the operator's token)")
    return len(p.items) == before


# ------------------------------------------------------------- current state


def _state_path() -> Path:
    return store.app_data_dir(store.APP_NAME) / "config-state.json"


def _load_state() -> dict[str, dict[str, str]]:
    try:
        raw = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    crews = raw.get("crews") if isinstance(raw, dict) else None
    if not isinstance(crews, dict):
        return {}
    return {b: {n: i for n, i in m.items() if isinstance(n, str) and isinstance(i, str)}
            for b, m in crews.items() if isinstance(b, str) and isinstance(m, dict)}


def _save_state(state: dict[str, dict[str, str]]) -> None:
    ee_creds._write_private(_state_path(), json.dumps({"version": 1, "crews": state}, indent=2, sort_keys=True) + "\n")


def _trackers_raw() -> dict[str, Any]:
    from . import redmine_tracker

    path = redmine_tracker._trackers_file()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise SetupError(409, "config_invalid", f"{path} cannot be read as JSON; fix it by hand first") from None
    if not isinstance(raw, dict):
        raise SetupError(409, "config_invalid", f"{path} is not a JSON object; fix it by hand first")
    return raw


def _write_tracker(tkey: str, entry: dict[str, Any] | None) -> None:
    from . import redmine_tracker

    raw = _trackers_raw()
    if entry is None:
        raw.pop(tkey, None)
    else:
        raw[tkey] = entry
    ee_creds._write_private(redmine_tracker._trackers_file(), json.dumps(raw, indent=2, sort_keys=True) + "\n")


def _has_store(key: provider.RepoKey) -> bool:
    from . import crew_store_records

    return crew_store_records._crews_path(key.owner, key.repo, _scope(key)).is_dir()


def _crews_of(key: provider.RepoKey) -> list[dict[str, Any]]:
    """The repository's live crews; no directory is created for a repository
    that has none (a plan writes nothing)."""
    from . import crew_store

    return crew_store.list_crews(key.owner, key.repo, _scope(key)) if _has_store(key) else []


def _settings_of(key: provider.RepoKey) -> dict[str, Any]:
    from . import crew_store

    if not _has_store(key):
        return dict(crew_store.DEFAULT_SETTINGS)
    return crew_store.read_settings(key.owner, key.repo, _scope(key))


def _find_crew(live: list[dict[str, Any]], state_ids: dict[str, str], name: str) -> dict[str, Any] | None:
    """The crew *name* stands for: the id reconcile created it with, if that crew
    is still live in the repository, else a live crew of that name (a crew made by
    hand with the same name is adopted, not duplicated)."""
    cid = state_ids.get(name)
    by_id = next((c for c in live if c.get("id") == cid), None) if cid else None
    return by_id or next((c for c in live if c.get("name") == name), None)


def _norm_tracker(t: Any) -> dict[str, Any] | None:
    """The fields of a ``trackers.json`` entry a config manages, read the way the
    tracker reads them (``primary`` defaults to true, no trailing ``/``)."""
    if not isinstance(t, dict):
        return None
    keys = t.get("keys") if isinstance(t.get("keys"), dict) else {}
    out = {"kind": t.get("kind"), "url": str(t.get("url") or "").rstrip("/"), "project": t.get("project"),
           "primary": t.get("primary", True), "keys": dict(keys)}
    for name in ("open_status", "closed_status"):
        if name in t:
            out[name] = t[name]
    return out


def _norm_binding(b: dict[str, Any] | None) -> dict[str, Any] | None:
    if b is None:
        return None
    out = {k: (b.get(k) or ({} if k in ("roles", "crews", "authors") else None))
           for k in ("forge", "project", "roles", "crews", "authors")}
    # None: the binding has no humans key (nobody named ON THE BINDING, the rule
    # file's own list counts). An empty list is something else: nobody counts.
    out["humans"] = list(b["humans"]) if isinstance(b.get("humans"), list) else None
    return out


def _norm_forge(f: dict[str, Any] | None) -> dict[str, Any] | None:
    if f is None:
        return None
    out = {"kind": f.get("kind"), "host": f.get("host"), "roles": f.get("roles") or {},
           "fallback": f.get("fallback", "none")}
    if f.get("via") is not None:
        out["via"] = f["via"]  # the local sign-in proxy (ee_via); absent stays absent
    if f.get("git_ssh") is not None:
        out["git_ssh"] = f["git_ssh"]  # git over SSH (ee_git_ssh); absent stays absent
    return out


def _diff(cur: dict[str, Any], new: dict[str, Any]) -> list[str]:
    return sorted(k for k in set(cur) | set(new) if cur.get(k) != new.get(k))


def _same_secret(ref: str, value: str) -> bool:
    try:
        have = ee_creds.token(ref).value
    except ee_creds.CredentialError:
        return False
    return hmac.compare_digest(have.encode("utf-8"), ee_creds._strip_newline(value).encode("utf-8"))


def _desired_binding(b: Binding, cur: dict[str, Any] | None, ids: dict[str, str]) -> dict[str, Any]:
    """The ``roles.json`` binding *b* asks for. *ids* maps the file's crew names to
    crew ids known so far. Crews the file does not name keep their mapping (they
    are unmanaged, not removed)."""
    cur = _norm_binding(cur) or {"crews": {}, "authors": {}, "humans": None}
    managed = set(ids.values())
    crews = {c: r for c, r in cur["crews"].items() if c not in managed}
    authors = {c: a for c, a in cur["authors"].items() if c not in managed}
    for crew in b.crews:
        cid = ids.get(crew.name)
        if cid is None:
            continue
        # #582: `account: new` names no credential; the crew keeps the one it was given.
        ref = crew.credential or cur["crews"].get(cid)
        if ref:
            crews[cid] = ref
        if crew.author:
            authors[cid] = crew.author
    # No key in the file: left as it is, a missing key included (PUT /bindings
    # writes no humans key for a body without one).
    humans = cur["humans"] if b.humans is None else b.humans
    return {"forge": b.forge, "project": b.project, "roles": b.roles, "crews": crews, "authors": authors,
            "humans": humans}


def _via_clashes(wanted: dict[str, Any], merged: dict[str, Any]) -> list[tuple[str, str]]:
    """``(forge id, other host)`` for each forge of *wanted* whose ``via`` is also the
    local sign-in proxy (``ee_via``) of another forge host in *merged*, the store
    as it is after the file's forges are put into it. Both forges would refuse
    every call (``via_shared``)."""
    out = []
    for fid, forge in sorted(wanted.items()):
        other = ee_via.shared_with(forge["via"], forge["host"], merged) if forge.get("via") is not None else None
        if other:
            out.append((fid, other))
    return out


def _check_final(p: _Problems, d: Desired, roles: dict[str, Any]) -> None:
    """The store as it would be after apply passes the setup routes' own checks."""
    sim = copy.deepcopy(roles)
    sim["credentials"].update(d.creds)
    sim["forges"].update(d.forges)
    named = {f["host"] for f in d.forges.values()}
    for fid, other in _via_clashes(d.forges, sim):
        if other not in named:  # two forges of the file itself: `parse` said so
            p.add(f"forges.{fid}.via", f"is already the local sign-in proxy of {other}")
    state = _load_state()
    for i, b in enumerate(d.bindings):
        try:
            live = _crews_of(b.key)
        except Exception:  # noqa: BLE001 - an unreadable store reads as no crews
            live = []
        ids: dict[str, str] = {}
        for n, crew in enumerate(b.crews):
            found = _find_crew(live, state.get(b.id, {}), crew.name)
            # Unique per binding: two bindings on one host that each create a crew
            # must not look like one crew mapped twice.
            ids[crew.name] = found["id"] if found else f"new-{i}-{n}"
        sim["bindings"][b.id] = _desired_binding(b, sim["bindings"].get(b.id), ids)
        for role, ref in sorted((b.tracker or {}).get("keys", {}).items()):
            if ref not in sim["credentials"]:
                p.add(f"binding {b.id} tracker", f"role {role} names credential {ref}, which does not exist")
    if sim["credentials"] and not sim["forges"]:
        p.add("forges", "credentials need a forge: a store with credentials and no forge refuses every crew and step")
    for problem in setup._new_problems(sim, setup.store_problems(roles)):
        p.add("$", problem)


# ------------------------------------------------------------------ reconcile


@dataclass
class Run:
    write: bool
    verify: bool = True
    changes: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    post: list[tuple[str, dict[str, Any], provider.RepoKey]] = field(default_factory=list)
    #: #582: takes a crew's armed loop and trust grant away now, from apply's thread; ``None``
    #: where no gateway loop is reachable (the post action and the watchdog still do it).
    revoke: Any = None

    def rec(self, op: str, kind: str, rid: str, **extra: Any) -> dict[str, Any]:
        entry = {"op": op, "kind": kind, "id": rid, **{k: v for k, v in extra.items() if v not in (None, [])}}
        self.changes.append(entry)
        return entry


class _Stop(Exception):
    pass


def _safe_text(exc: BaseException) -> str:
    """What an unexpected error may say in an answer: only the crew store's own
    messages (a taken name) are passed on; anything else (a parser quoting a
    line, an OS error naming a file) is reported by its class only."""
    if type(exc).__name__ == "CrewStoreError":
        return f"CrewStoreError: {str(exc)[:300]}"
    return type(exc).__name__


def _guard(run: Run, entry: dict[str, Any], fn: Any, *args: Any, **kw: Any) -> Any:
    """Run one write for *entry*; a failure turns it into an ``error`` and stops apply."""
    try:
        return fn(*args, **kw)
    except (SetupError, ee_creds.CredentialError) as exc:
        code = exc.code
        message = exc.message
    except Exception as exc:  # noqa: BLE001 - the store's own errors (CrewStoreError, OSError)
        code, message = "apply_failed", _safe_text(exc)
    entry["planned"] = entry["op"]
    entry.update(op="error", error=code, detail=message)
    raise _Stop


def _scopes_outside_factory(d: Desired, run: Run) -> None:
    """#535: a crew the file creates, or whose scope it changes, with a scope that can take an
    issue the repository's ``factory.yml`` leaves out (``scope.mode: own``, as the last step run
    read it) is an error, ``scope_outside_factory``, before anything is written. A crew whose
    stored scope the file leaves as it is keeps it (Verify names it)."""
    from . import crew_routes, ee_needs_you

    bad = False
    for b in d.bindings:
        label = ee_needs_you.scope_label(b.id)
        if not label:
            continue
        have = {str(c.get("name")): list(c.get("labels") or []) for c in _crews_of(b.key)}
        for crew in b.crews:
            if crew.retire:
                continue  # #582: a crew to retire takes no issue
            if crew.labels is None and crew.name in have:
                continue  # the file leaves this crew's scope as it is
            # A new crew with no scope takes every open issue: checked as an empty scope.
            labels = list(crew.labels or [])
            why = crew_routes.scope_outside_factory(labels, label)
            if not why:
                continue
            if crew.name in have and crew_scope.same(have[crew.name], labels):
                continue
            run.rec("error", "crew", f"{b.id}/{crew.name}", error="scope_outside_factory", detail=why)
            bad = True
    if bad and run.write:
        raise _Stop


def reconcile(d: Desired, run: Run) -> None:
    roles = setup._load()
    state = _load_state()
    _scopes_outside_factory(d, run)  # #535: before any write
    # First: add-only, and a binding written before them could let B's merger count
    # a retired crew's approval as a person's.
    _own_logins(d, run)
    _release_look(d, run)
    _shims(d, run)
    _roles_store(d, roles, run)
    for b in d.bindings:
        for crew in b.crews:
            # #47: a scope no issue can be in means a crew that never wakes.
            # Read in the new form: the stored form (#154) may hold any-of entries.
            if crew.labels and (why := scope_never_matches(crew_scope.to_rows(crew.labels))):
                run.warnings.append({"binding": b.id, "code": "scope_never_matches",
                                     "detail": f"crew {crew.name} would get no issue: {why}"})
        _binding(d, b, run, state)
    _switches_on(d, run)
    _unmanaged(d, run, setup._load(), state)
    if run.write and run.verify:
        for b in d.bindings:
            _verify(b, run, state)


def _switches_on(d: Desired, run: Run) -> None:
    """#568: ``merger_off: false`` / ``triager_off: false`` turn that repository's merging or
    triage on after its binding is written, with the page's own checks (``PUT
    /bindings/{id}/merger`` and ``/triager``): a moved bundle keeps what the old gateway did."""
    from . import ee_repo_state, ee_role_rows

    roles = setup._load()
    for b in d.bindings:
        cur = roles["bindings"].get(b.id)
        for want, key, fn in ((b.merger_on, "merger_off", ee_repo_state.set_merger),
                              (b.triager_on, "triager_off", ee_role_rows.set_triager)):
            if not want:
                continue
            rid = f"{b.id}.{key[:-len('_off')]}"
            if cur is not None and not ee_gateway.binding_switched_off(cur, key):
                run.rec("noop", "switch", rid)
                continue
            # What the role store already says against it (the route would refuse): named,
            # and not counted as a change, so a plan --check after such an apply is quiet.
            why = _switch_refusal(setup._load(), b.id, key) if cur is not None or run.write else None
            if why:
                run.rec("unsupported", "switch", rid, error=why[0], detail=why[1])
                run.warnings.append({"binding": b.id, "code": why[0], "detail": f"{rid} stays off: {why[1]}"})
                continue
            entry = run.rec("update", "switch", rid, fields=["on"])
            if not run.write:
                continue
            try:
                fn(b.id, {"enabled": True})
            except SetupError as exc:
                # The rest of the file is applied; this repository stays off, and the answer
                # says why. A refusal the role store predicts is named the same way on the next
                # plan (no change); one the forge gave (a login) shows there as an update.
                entry.update(planned="update", op="unsupported", error=exc.code, detail=exc.message)
                run.warnings.append({"binding": b.id, "code": exc.code,
                                     "detail": f"{rid} stays off: {exc.message}"})


def _switch_refusal(roles: dict[str, Any], bid: str, key: str) -> tuple[str, str] | None:
    """``(code, message)`` when the role store itself says the switch *key* of *bid* cannot be
    turned on (no account of its own; for merging, nobody named and no step), else ``None``.
    The route's checks of the forge (who signs in) still run when it is turned on."""
    from . import ee_repo_state

    if bid not in roles["bindings"]:
        return None
    if key == "triager_off":
        if not ee_gateway.has_own_account(roles, bid, identity.TRIAGER):
            return ("triager_no_account", "the triager has no account of its own on this gateway")
        return None
    problem = ee_repo_state._merger_problem(roles, bid)
    if problem:
        return problem
    steps, _err = _steps_now()
    if not roles["bindings"][bid].get("humans") and not ((steps or {}).get(bid) or {}).get("merger"):
        return ("merger_no_approvers", "nobody is named who approves merges")
    return None


def _own_logins(d: Desired, run: Run) -> None:
    """The file's ``own_logins`` added to the merger's ``own-logins.json`` (never removed)."""
    from . import ee_merger

    if not d.own_logins:
        return
    why = "own-logins.json is not readable JSON; fix it by hand"
    have = ee_merger.past_logins()
    for host, logins in sorted(d.own_logins.items()):
        if have is None:
            run.rec("error", "own_logins", host, error="own_logins_unreadable", detail=why)
            if run.write:
                raise _Stop
            continue
        new = logins - set(have.get(host, []))
        if not new:
            run.rec("noop", "own_logins", host)
            continue
        entry = run.rec("update" if host in have else "create", "own_logins", host, detail=f"{len(new)} login(s)")
        if run.write and not _guard(run, entry, ee_merger.remember_logins, host, logins):
            entry.update(planned=entry["op"], op="error", error="own_logins_unreadable", detail=why)
            raise _Stop


def _release_look(d: Desired, run: Run) -> None:
    """#602: the file's ``release_look_secs`` kept as the gateway's value, as the page keeps it."""
    from . import ee_release_notice as notice

    if d.release_look_secs is None:
        return
    have = notice.look_setting()
    if have == d.release_look_secs:
        run.rec("noop", "release_look", "gateway")
        return
    entry = run.rec("create" if have is None else "update", "release_look", "gateway",
                    detail=f"every {d.release_look_secs} s" if d.release_look_secs else "only at start and on Check now")
    if run.write:
        _guard(run, entry, notice.set_look_every, d.release_look_secs)


def _shims(d: Desired, run: Run) -> None:
    """The shims (T4): installed, with ``shims.json`` naming the real programs found
    now, this gateway's role store and the config's ``workspace_root`` as the crew
    workspace (kept as it is when the file has none)."""
    mod = setup._shim_module()
    if mod is None:
        run.rec("unsupported", "shims", "shims", detail="this build has no shims; nothing written")
        return
    sdir = mod.shim_dir()
    other = mod.owned_elsewhere(sdir)
    if other:
        run.rec("error", "shims", "shims", error="shims_other_gateway",
                detail=f"{sdir} belongs to the gateway with app data {other}")
        if run.write:
            raise _Stop
        return
    cfg = mod._read_config(sdir) or {}
    ws = d.workspace_root or cfg.get("crew_ws") or str(mod.default_crew_ws())
    want = {
        "real": {t: mod.pick_real(t, sdir, mod.kept_real(cfg, t)) for t in mod.TOOLS},
        "roles_file": str(ee_creds.roles_path()),
        "crew_ws": ws,
        "steps_root": str(mod.steps_root()),
    }
    try:
        launcher = mod.render_launcher(mod._launcher_source(setup._app_dir()).read_text(encoding="utf-8"),
                                       python=sys.executable, src=mod._src_root())
        same_launcher = (sdir / mod.LAUNCHER).read_text(encoding="utf-8") == launcher
    except OSError:
        same_launcher = False
    installed = bool(setup.shim_status().get("installed"))  # false while the last install failed
    fields = [k for k in want if cfg.get(k) != want[k]] + ([] if same_launcher else ["launcher"])
    if installed and not fields:
        run.rec("noop", "shims", "shims")
        return
    entry = run.rec("update" if installed else "create", "shims", "shims", fields=sorted(fields) if installed else None)
    if run.write:
        _guard(run, entry, setup.install_shims, Path(ws))


def _roles_store(d: Desired, roles: dict[str, Any], run: Run) -> None:
    """Credentials, forges and the config's directory: compared one by one, then
    written in ONE save, so a forge is never missing next to a credential."""
    pending: list[dict[str, Any]] = []
    changed: list[str] = []  # credential refs this apply creates or changes
    if d.secret_dir and d.secret_dir not in [os.path.realpath(x) for x in roles["secret_dirs"]]:
        pending.append(run.rec("create", "secret_dir", d.secret_dir))
    for ref, spec in sorted(d.creds.items()):
        cur = roles["credentials"].get(ref)
        if ref in d.not_carried and cur is not None:
            # The person may have set their own token here: never replaced by the marker.
            run.rec("noop", "credential", ref,
                    detail=None if cur.get("kind") == NOT_CARRIED else "kept: not carried in the file")
            continue
        fields = [] if cur is None else _diff(cur, spec)
        if ref in d.bundled and cur is not None and not fields and not _same_secret(ref, d.bundled[ref]):
            # Compared only when the spec is already our own file: no other source is read.
            fields.append("value")
        if cur is None:
            pending.append(run.rec("create", "credential", ref))
            changed.append(ref)
        elif fields:
            pending.append(run.rec("update", "credential", ref, fields=sorted(set(fields))))
            changed.append(ref)
        else:
            run.rec("noop", "credential", ref)
    crew_refs = {c.credential for b in d.bindings for c in b.crews if c.credential}
    for ref in sorted(crew_refs):
        if (d.creds.get(ref) or {}).get("kind") in ("env", "keychain"):
            # A config from elsewhere could point a crew at a token the machine holds.
            run.warnings.append({"binding": "-", "code": "ambient_source",
                                 "detail": f"crew credential {ref} is read from {d.creds[ref]['kind']} on this machine; "
                                           "check it is the crew's own token"})
    for fid, forge in sorted(d.forges.items()):
        cur = _norm_forge(roles["forges"].get(fid))
        if cur is None:
            pending.append(run.rec("create", "forge", fid))
        elif cur != forge:
            pending.append(run.rec("update", "forge", fid, fields=_diff(cur, forge)))
            try:  # so a plan already says what the apply will refuse
                setup.check_forge_tokens(roles, fid, forge)
            except SetupError as exc:
                run.warnings.append({"binding": "-", "code": exc.code, "detail": exc.message})
        else:
            run.rec("noop", "forge", fid)
    if not run.write or not pending:
        return
    def change(r: dict[str, Any]) -> None:
        if d.secret_dir and d.secret_dir not in [os.path.realpath(x) for x in r["secret_dirs"]]:
            r["secret_dirs"] = [*r["secret_dirs"], d.secret_dir]
        # A person's token set here is never replaced by a bundle's not-carried marker.
        r["credentials"].update({k: v for k, v in d.creds.items()
                                 if not (k in d.not_carried and k in r["credentials"])})
        # As PUT /forges: a config does not move a forge that has accounts to another
        # host; it adds a forge with its own accounts instead.
        for fid, forge in d.forges.items():
            setup.check_forge_tokens(r, fid, forge)
            # A merger named for a code host starts no merging in its repositories (as PUT /forges).
            setup.write_switches_for_forge_merger(r, fid, forge)
        r["forges"].update(d.forges)
        # As PUT /forges, on the store as it is under the lock: one proxy serves one forge host.
        for fid, other in _via_clashes(d.forges, r):
            raise SetupError(400, "config_invalid", f"forges.{fid}.via is already the local sign-in proxy of {other}")

    # One save under the setup routes' lock; a bundle's values are written just before it.
    # Unlike PUT /credentials, a secret typed on the setup page is kept when the file
    # gives its reference another source: reconcile never deletes.
    try:
        _guard(run, pending[0], setup._mutate, change,
               before_save=(lambda _r: _write_bundle_secrets(d.bundled)) if d.bundled else None)
    except _Stop:
        for entry in pending[1:]:  # one save: none of them was written
            entry["attempted"] = False
        raise
    # T15b: a reference with a new source or value may name another account.
    for ref in changed:
        setup._forget_login(ref)


def _write_bundle_secrets(values: dict[str, str]) -> None:
    """Put a bundle's values into the gateway's own secrets file (0600, directory
    0700), keeping the values already there."""
    from kiro_crew import platform_compat

    yaml = _yaml()
    target = own_secrets_file()
    d = ee_creds.secrets_dir()
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(ee_creds.ee_home(), 0o700)
    os.chmod(d, 0o700)
    # One writer at a time (two applies on this gateway): read, merge and write under one lock.
    fd = os.open(d / ".secrets.yaml.lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with platform_compat.file_lock(fd, exclusive=True):
            doc: dict[str, Any] = {}
            if target.exists():
                text = ee_creds._read_private_text("secrets", str(target), [os.path.realpath(d)])
                try:
                    loaded = yaml.safe_load(text)
                except yaml.YAMLError:
                    # The parser's message can quote a line of the file: never passed on.
                    raise SetupError(409, "credential_unreadable",
                                     f"{target} is not valid YAML; fix it by hand first") from None
                if loaded is not None and not isinstance(loaded, dict):
                    raise SetupError(409, "credential_unreadable", f"{target} is not a mapping; fix it by hand first")
                doc = dict(loaded or {})
            doc.update(values)
            ee_creds._write_private(
                target, "# Issue Radar EE: secrets applied from a bundle. Mode 0600; never commit.\n"
                + yaml.safe_dump(doc, default_flow_style=False, sort_keys=True)
            )
    finally:
        os.close(fd)


def _binding(d: Desired, b: Binding, run: Run, state: dict[str, dict[str, str]]) -> None:
    from . import crew_runtime, crew_store

    roles = setup._load()
    key = b.key
    root = _scope(key)
    live = _crews_of(key)
    ids: dict[str, str] = {}
    for crew in b.crews:
        found = _find_crew(live, state.get(b.id, {}), crew.name)
        if found:
            ids[crew.name] = found["id"]
    cur = roles["bindings"].get(b.id)
    want = _desired_binding(b, cur, ids)
    connected = store.is_repo_connected(key.owner, key.repo, provider=key.provider, host=key.host)
    body = {k: want[k] for k in ("forge", "project", "roles", "crews", "authors", "humans")}
    # merger_off and triager_off: true are written in the same save as the binding (no
    # request body sets them); a file without the key leaves the switch as it is. A new
    # binding starts with both off anyway (#568).
    switched = [k for k in ("merger_off", "triager_off")
                if getattr(b, k) and not ee_gateway.binding_switched_off(cur or {}, k)]
    if cur is None:
        entry = run.rec("create", "binding", b.id)
    else:
        fields = _diff(_norm_binding(cur), want) + switched + ([] if connected else ["connected"])
        entry = run.rec("update" if fields else "noop", "binding", b.id, fields=fields)
    if run.write and entry["op"] != "noop":
        _guard(run, entry, setup.put_binding, b.id, body, merger_off=b.merger_off, triager_off=b.triager_off)
    elif entry["op"] != "noop" and want["humans"] and roles["forges"].get(b.forge):
        # Plan says what apply would say: a human that is one of the app's accounts
        # is refused (PUT /bindings/{id}). Only what this gateway can know now:
        # on a gateway without the forge yet, the accounts are not there to ask.
        from . import ee_repo_state

        candidate = {**roles, "bindings": {**roles["bindings"], b.id: {**want, "forge": b.forge}}}
        try:
            ee_repo_state.refuse_app_accounts(candidate, b.id, want["humans"])
        except SetupError as exc:
            entry.update(planned=entry["op"], op="error", error=exc.code, detail=exc.message)

    # tracker
    tkey = _tracker_key(key)
    cur_t = _trackers_raw().get(tkey)
    if not b.tracker_managed:
        pass
    elif b.tracker is None:
        if isinstance(cur_t, dict):
            entry = run.rec("update", "tracker", b.id, fields=["kind"], detail="back to the forge's own issues")
            if run.write:
                _guard(run, entry, _write_tracker, tkey, None)
        else:
            run.rec("noop", "tracker", b.id)
    else:
        have = _norm_tracker(cur_t)
        # Only what the file names is compared (and merged on write).
        fields = [] if have is None else _diff(
            {**{k: have.get(k) for k in b.tracker}, "keys": {k: have["keys"].get(k) for k in b.tracker["keys"]}},
            b.tracker)
        if have is None or fields:
            entry = run.rec("create" if have is None else "update", "tracker", b.id, fields=fields)
            if run.write:
                # Merged into the entry: keys the file does not name (a key file path) stay.
                merged = {**(cur_t if isinstance(cur_t, dict) else {}), **b.tracker,
                          "keys": {**(have or {"keys": {}})["keys"], **b.tracker["keys"]}}
                _guard(run, entry, _write_tracker, tkey, merged)
        else:
            run.rec("noop", "tracker", b.id)

    # settings
    if b.settings is not None:
        have = _settings_of(key)
        fields = sorted(k for k, v in b.settings.items() if have.get(k) != v)
        entry = run.rec("update" if fields else "noop", "settings", b.id, fields=fields)
        if run.write and fields:
            _guard(run, entry, crew_store.write_settings, key.owner, key.repo,
                   {k: b.settings[k] for k in fields}, root)
            if set(fields) & set(crew_runtime.NUDGE_SETTINGS_FIELDS):  # in every crew's nudge (#146)
                run.post.extend(("refresh", c, key) for c in live)

    # crews
    created: list[tuple[Crew, dict[str, Any], dict[str, Any]]] = []
    for crew in b.crews:
        cid = f"{b.id}/{crew.name}"
        found = next((c for c in live if c.get("id") == ids.get(crew.name)), None)
        if crew.retire:
            # #582: retire a crew the file names; one already retired, or none, is a noop.
            if found is None or found.get("retired_at"):
                run.rec("noop", "crew", cid, detail="no live crew of that name to retire")
                continue
            from . import redmine_tracker

            if redmine_tracker.binding_for(key.host, key.owner, key.repo):
                # As a repository's removal (ee_remove): its claims are in Redmine, not released yet.
                run.rec("error", "crew", cid, error="tracker_not_supported",
                        detail="this repository's issues are in Redmine; retiring a crew here is not supported "
                               "yet: retire it on the page")
                if run.write:
                    raise _Stop
                continue
            entry = run.rec("update", "crew", cid, fields=["retired"], detail=_retire_detail(key, root, b, found))
            if run.write:
                run.post.append(("revoke", found, key))  # also when a step below stops apply
                _guard(run, entry, _retire_crew, b, found, key, root, run.revoke)
            continue
        if found is None:
            entry = run.rec("create", "crew", cid, detail=_new_crew_detail(b, crew, key, d),
                            credential=None if crew.triage else crew.credential)
            if run.write:
                rec = _guard(run, entry, _create_crew, b, crew, d.workspace_root, state,
                             d.crew_ids.get(b.id, {}).get(crew.name))
                ids[crew.name] = rec["id"]
                created.append((crew, rec, entry))
            continue
        _update_crew(b, crew, found, d.workspace_root, run, state)
        if crew.account_new and _forge_kind(b, d) == "gitlab" and not _own_account(setup._load(), b.id, found["id"])[0]:
            # #582: its account was not made (GitLab refused, or the apply stopped first): make it now.
            entry = run.rec("update", "crew", cid, fields=["account"],
                            detail="its own account is made with your token, as Add a crew does")
            if run.write:
                from . import ee_account_create

                _guard(run, entry, ee_account_create.accounts_create, {"binding": b.id, "crew": found["id"]})
    if created and run.write:
        # Map the new crews to their credentials (the same put_binding), then run them.
        body = _desired_binding(b, setup._load()["bindings"].get(b.id), ids)
        _guard(run, created[0][2], setup.put_binding, b.id, body)
        # #582: a crew with `account: new` gets its own account now, as "Add a crew" makes it.
        for crew, rec, entry in created:
            if crew.account_new and _forge_kind(b, d) == "gitlab":
                from . import ee_account_create

                said = _guard(run, entry, ee_account_create.accounts_create, {"binding": b.id, "crew": rec["id"]})
                if isinstance(said, dict) and said.get("ref"):
                    entry["detail"] = f"{entry.get('detail') or ''}; its account {said['ref']} is made".lstrip("; ")
        for crew, rec, entry in created:
            entry["crew_id"] = rec["id"]
            if crew.paused is False or crew.paused is None:  # a new crew runs unless the file pauses it
                _resume_later(run, entry)

    # steps (T7): written through the step runner's store; never deleted (decision 10)
    steps_now, steps_err = _steps_now()
    if steps_err is not None:
        # An unusable steps.json stops the steps, not the rest of the config.
        for name in sorted(b.steps):
            run.rec("error", "step", f"{b.id}/{name}", error=steps_err.code, detail=steps_err.message)
        return
    have_steps = steps_now.get(b.id, {})
    for name, spec in sorted(b.steps.items()):
        cur = have_steps.get(name)
        if cur is None:
            entry = run.rec("create", "step", f"{b.id}/{name}")
        else:
            fields = _diff(_norm_step(cur), _norm_step(spec))
            entry = run.rec("update" if fields else "noop", "step", f"{b.id}/{name}", fields=fields)
        if run.write and entry["op"] != "noop":
            _guard(run, entry, _put_step, b.id, name, spec)


def _steps_now() -> tuple[dict[str, dict[str, dict[str, Any]]], ee_steps.StepError | None]:
    """``(steps, None)``, or ``({}, error)`` when ``steps.json`` cannot be used.
    The callers report the error on the steps only: plan, apply and export of
    everything else go on (fix or remove the file by hand)."""
    try:
        return ee_steps.load_steps(), None
    except ee_steps.StepError as exc:
        # The message quotes keys from the file: no control character may reach a
        # YAML comment of the export or bundle, or the export's header.
        text = f"{exc.message}; fix or remove {ee_steps.steps_path()} by hand"
        exc.message = re.sub(r"[\x00-\x1f\x7f]", "?", text)
        return {}, exc


def _put_step(binding: str, name: str, spec: dict[str, Any]) -> dict[str, Any]:
    try:
        return ee_steps.put_step(binding, name, spec)
    except ee_steps.StepError as exc:
        raise SetupError(exc.status, exc.code, exc.message) from None


def _norm_step(spec: dict[str, Any]) -> dict[str, Any]:
    """A step as compared: defaults filled in, empty env and secrets dropped."""
    out = ee_steps._normal(spec)
    for k in ("env", "secrets"):
        if not out.get(k):
            out.pop(k, None)
    return out


def _extra(crew: Crew) -> str | None:
    """The crew record's extra prompt. A triage crew's record holds a fixed
    do-nothing text; its turns get the prompt file instead (``ee_triage``)."""
    return ee_triage.RECORD_PROMPT if crew.triage else crew.extra_prompt


def _workspace(root: str | None, cid: str) -> dict[str, str]:
    if not root:
        return {}
    path = os.path.join(root, cid)
    return {"workspace": path, "worktree_root": path}


def revoker(app: Any, on_loop: Any) -> Any:
    """#582: ``revoke(crew)`` for :class:`Run`: ``crew_runtime.revoke_crew_execution`` run on the
    gateway's loop through *on_loop* (which takes a function that returns the awaitable); ``None``
    without the gateway's state."""
    state = app.get("state") if app is not None else None
    if state is None:
        return None

    def revoke(crew: dict[str, Any]) -> None:
        from . import crew_runtime

        on_loop(lambda: crew_runtime.revoke_crew_execution(state, crew, "retired"))

    return revoke


def _forge_kind(b: Binding, d: Any = None) -> str:
    """The kind of binding *b*'s forge (``gitlab``, ``github``): as it is stored now, else as the
    file *d* (a :class:`Desired`) names it; empty when neither says."""
    forge = (setup._load().get("forges") or {}).get(b.forge) or {}
    if not (isinstance(forge, dict) and forge.get("kind")) and d is not None:
        forge = (getattr(d, "forges", None) or {}).get(b.forge) or {}
    return str(forge.get("kind") or "") if isinstance(forge, dict) else ""


def _new_crew_detail(b: Binding, crew: Crew, key: provider.RepoKey, d: Any = None) -> str:
    """#582: what the plan says of a new crew: what it takes, its model, whether it starts
    working, what it costs, and how its own account comes about."""
    takes = crew_scope.text(crew.labels) if crew.labels else "every open issue"
    parts = [f"takes {takes}", f"model {crew.model or 'auto'}",
             "starts paused" if crew.paused is True else "starts working",  # as apply resumes it
             "one more agent that wakes on its own"]
    if crew.account_new:
        kind = _forge_kind(b, d)
        if kind == "github":
            repo = f"github:{key.host}:{key.owner}/{key.repo}"
            parts.append(f"its GitHub App: one pass for all new crews at /apps/issue-radar-ee#/settings/repo?repo={repo}")
        elif kind == "gitlab":
            parts.append("its own account is made with your token, as Add a crew does")
        else:
            parts.append("its own account is not made here: the code host is not known yet; make it on the Setup page")
    return "; ".join(parts)


def _log_readable(key: provider.RepoKey, root: Path | None, crew_id: str) -> bool:
    """Whether crew *crew_id*'s work log reads whole (a non-strict read takes an unreadable log
    for the empty record, which would hide the claims it holds)."""
    from . import crew_store_ledger

    try:
        crew_store_ledger.list_work_items_strict(key.owner, key.repo, crew_id, root, open_only=True)
    except Exception:  # noqa: BLE001 - any failure: the log cannot be trusted
        return False
    return True


def _held(key: provider.RepoKey, root: Path | None, crew_id: str) -> list[int]:
    """The issues crew *crew_id* holds: its open work items' numbers."""
    from . import crew_store

    try:
        items = crew_store.list_work_items(key.owner, key.repo, crew_id, root, open_only=True)
    except Exception:  # noqa: BLE001 - the plan still names the crew
        return []
    from .ee_remove import _BEFORE_CLAIM

    return sorted({i["number"] for i in items if isinstance(i.get("number"), int) and i.get("phase") not in _BEFORE_CLAIM})


def _own_account(roles: dict[str, Any], bid: str, crew_id: str) -> tuple[str | None, bool]:
    """``(the account crew *crew_id* of binding *bid* uses, whether it is the crew's alone)``.
    An account anything else names (another crew, the triager, the merger, a forge role) is
    never removed with the crew: those stay the person's (#582, ``accounts_are_the_persons``)."""
    from . import ee_accounts

    ref = ((roles.get("bindings") or {}).get(bid, {}).get("crews") or {}).get(crew_id)
    if not ref:
        return None, False
    uses = ee_accounts._uses(roles).get(ref, [])
    alone = all(u.get("role") == ee_accounts.CREW and (u.get("crew") or {}).get("id") == crew_id for u in uses)
    return ref, alone


def _retire_detail(key: provider.RepoKey, root: Path | None, b: Binding, found: dict[str, Any]) -> str:
    if not _log_readable(key, root, str(found.get("id"))):
        return "retire: its work log cannot be read, so its claims are not known; apply stops before anything changes"
    held = _held(key, root, str(found.get("id")))
    ref, alone = _own_account(setup._load(), b.id, str(found.get("id")))
    claims = ("releases its claims on " + ", ".join(f"#{n}" for n in held)) if held else "holds no issue"
    spec = (setup._load().get("credentials") or {}).get(ref) if ref else None
    if not ref:
        account = "has no account here"
    elif not alone:
        account = (f"keeps the account {ref}: the triager, the merger, a code host role or another crew "
                   "uses it")
    elif isinstance(spec, dict) and spec.get("kind") == "github-app":
        account = f"forgets its GitHub App {ref} here; delete the App on GitHub yourself"
    else:
        account = f"removes its account {ref}"
    return f"retire: {claims}; {account}"


def _retire_crew(b: Binding, found: dict[str, Any], key: provider.RepoKey, root: Path | None,
                 revoke: Any = None) -> dict[str, Any]:
    """#582: retire *found* as the page and a binding's removal do, in an order a failed step
    can be applied again from: pause it; release its claims as the crew
    (``ee_remove._release_claims``); remove its account when nothing else uses it
    (``ee_account_manage.account_remove``, which also takes it off the binding); then retire its
    record and take it off the binding. A claim that is not released or an account that is not
    removed stops here with an error, and the crew stays live, so the next apply retries it."""
    from . import crew_store, ee_account_manage, ee_remove

    crew_id = str(found.get("id"))
    if not _log_readable(key, root, crew_id):  # before any write: the plan row says nothing changes
        raise SetupError(409, "ledger_unreadable", "the crew's work log cannot be read, so the claims it holds are "
                         "not known; nothing was changed: fix the log, then apply again")
    if found.get("enabled") is not False:
        crew_store.set_crew_paused(key.owner, key.repo, crew_id, True, PAUSE_REASON, root)
    if revoke is not None:
        # Before any claim is released: an armed loop must not give the crew another turn.
        try:
            revoke(found)
        except Exception:  # noqa: BLE001 - the post action and the watchdog revoke it again
            logger.warning("issue-radar-ee: revoking crew %s before its retire failed", crew_id, exc_info=True)
    released, failed = ee_remove._release_claims(key, root, b.id, crew_id, found)
    if failed:
        numbers = ", ".join(f"#{f.get('number')} ({f.get('error')})" for f in failed)
        raise SetupError(409, "claims_not_released", f"the claims on {numbers} were not released; the crew is "
                         "paused, not retired: apply again")
    ref, alone = _own_account(setup._load(), b.id, crew_id)
    removed: str | None = None
    if ref and alone:
        ee_account_manage.account_remove(ref, {"confirm": ref})  # a failure stops here, the crew stays live
        removed = ref
    crew_store.retire_crew(key.owner, key.repo, crew_id, root)

    def unmap(roles_: dict[str, Any]) -> None:
        entry = (roles_.get("bindings") or {}).get(b.id)
        if isinstance(entry, dict):
            (entry.get("crews") or {}).pop(crew_id, None)

    setup._mutate(unmap)
    return {"released": released, "account_removed": removed}


def _create_crew(b: Binding, crew: Crew, ws_root: str | None, state: dict[str, dict[str, str]],
                 crew_id: str | None = None) -> dict[str, Any]:
    """Create the crew paused: it gets its credential mapping right after, and
    runs only once that is written (and verify passed). *crew_id*: a move's id
    (:func:`read_crew_ids`), else a new one."""
    from . import crew_store

    key, root = b.key, _scope(b.key)
    spec: dict[str, Any] = {"name": crew.name, "enabled": False, "paused_reason": PAUSE_REASON}
    for name, value in (("labels", crew.labels), ("model", crew.model), ("extra_prompt", _extra(crew)),
                        ("auto_merge", crew.auto_merge)):
        if value is not None:
            spec[name] = value
    rec = crew_store.create_crew(key.owner, key.repo, spec, root, crew_id=crew_id)
    state.setdefault(b.id, {})[crew.name] = rec["id"]
    _save_state(state)
    if crew.triage:  # while the new crew is still paused
        ee_triage.put(rec["id"], b.id, crew.prompt_file)
    if ws_root:
        rec = crew_store.update_crew(key.owner, key.repo, rec["id"], _workspace(ws_root, rec["id"]), root)
    return rec


def _update_crew(b: Binding, crew: Crew, found: dict[str, Any], ws_root: str | None, run: Run,
                 state: dict[str, dict[str, str]]) -> None:
    from . import crew_routes, crew_runtime, crew_store

    key, root = b.key, _scope(b.key)
    patch: dict[str, Any] = {}
    if found.get("name") != crew.name:
        patch["name"] = crew.name
    extra = _extra(crew)
    if extra is None and found.get("extra_prompt") == ee_triage.RECORD_PROMPT:
        extra = ""  # no longer a triage crew: drop the do-nothing text
    for name, value in (("labels", crew.labels), ("model", crew.model), ("extra_prompt", extra),
                        ("auto_merge", crew.auto_merge)):
        if name == "labels" and value is not None and crew_scope.same(found.get("labels") or [], value):
            continue  # #154: the same scope in the other form is no change
        if value is not None and found.get(name) != value:
            patch[name] = value
    for name, value in _workspace(ws_root, found["id"]).items():
        if found.get(name) != value:
            patch[name] = value
    paused_now = found.get("enabled") is False
    pause = crew.paused is not None and crew.paused != paused_now
    if crew.paused is None and paused_now and found.get("paused_reason") == PAUSE_REASON:
        # No paused key means the default, running; only ee-config's own pause is
        # undone (a person's pause stays). It still waits for a clean verify.
        pause = True
    try:
        have_triage = ee_triage.load().get(found["id"])
    except ValueError:
        # Unreadable: a triage crew's entry is rewritten; a plain crew has none to drop.
        have_triage = {} if crew.triage else None
    want_triage = {"binding": b.id, "prompt_file": crew.prompt_file} if crew.triage else None
    triage_moved = have_triage != want_triage
    fields = sorted([*patch, *(["paused"] if pause else []), *(["prompt_file"] if triage_moved else [])])
    cid = f"{b.id}/{crew.name}"
    entry = run.rec("update" if fields else "noop", "crew", cid, fields=fields)
    if run.write:
        entry["_crew_id"] = found["id"]
    if state.get(b.id, {}).get(crew.name) != found["id"] and run.write:
        state.setdefault(b.id, {})[crew.name] = found["id"]
        _save_state(state)
    if not run.write or not fields:
        return
    rec = found
    if triage_moved:
        if want_triage:
            _guard(run, entry, ee_triage.put, found["id"], b.id, crew.prompt_file)
        else:
            _guard(run, entry, ee_triage.remove, found["id"])
        run.post.append(("refresh", rec, key))
    if patch:
        was_armed = crew_routes._auto_approve_armed(found)
        rec = _guard(run, entry, crew_store.update_crew, key.owner, key.repo, found["id"], patch, root)
        if was_armed and not crew_routes._auto_approve_armed(rec):
            run.post.append(("revoke", rec, key))
        if any(f in patch for f in crew_runtime.NUDGE_CREW_FIELDS):  # in the armed loop's cached prompt (#146)
            run.post.append(("refresh", rec, key))
    if pause and crew.paused is True:
        rec = _guard(run, entry, crew_store.set_crew_paused, key.owner, key.repo, found["id"], True, PAUSE_REASON, root)
        run.post.append(("revoke", rec, key))
    elif pause:
        _resume_later(run, entry)


def _resume_later(run: Run, entry: dict[str, Any]) -> None:
    """A crew is set running only after binding verify passed for it (``_verify``);
    with ``verify: false`` it stays paused and the record says why."""
    if run.verify:
        entry["_resume_after_verify"] = True
    else:
        entry["detail"] = "left paused: a crew is set running only after binding verify (apply without --no-verify)"


def _verify(b: Binding, run: Run, state: dict[str, dict[str, str]]) -> None:
    """``POST /bindings/{id}/verify`` after the writes; its problems are ``error``
    records. A crew of the file is set running only here, after a clean check;
    a crew of the file that verify flags (a Maintainer token, a shared login) is
    paused, whoever started it."""
    from . import crew_store

    crews = [e for e in run.changes if e.get("kind") == "crew" and e["id"].startswith(f"{b.id}/")
             and (e.get("crew_id") or e.get("_crew_id"))]
    try:
        out = setup.verify_binding(b.id)
    except (SetupError, ee_creds.CredentialError) as exc:
        out = None
        run.rec("error", "binding", b.id, error=exc.code, detail=exc.message, _verify=True)
    except Exception as exc:  # noqa: BLE001 - a forge or store failure is an answer, not a 500
        out = None
        run.rec("error", "binding", b.id, error="unverified", detail=_safe_text(exc), _verify=True)
    if out is None:
        for entry in crews:
            if entry.pop("_resume_after_verify", False):
                entry["detail"] = "left paused: binding verify did not run"
        return
    bad_roles: set[str] = set()
    for problem in out["problems"]:
        run.rec("error", "binding", b.id, error=problem["code"], role=problem.get("role"), detail=problem.get("detail"),
                _verify=True)
        bad_roles.update(str(problem.get("role") or "").split(","))
    run.warnings += [{"binding": b.id, **w} for w in out["warnings"]]
    key, root = b.key, _scope(b.key)
    triage = {f"{b.id}/{c.name}" for c in b.crews if c.triage}
    for entry in crews:
        cid = entry.get("crew_id") or entry.get("_crew_id")
        resume = entry.pop("_resume_after_verify", False)
        try:
            # A triage crew acts as the triager, so a flagged triager stops it too.
            if identity.crew_role(cid) in bad_roles or (entry["id"] in triage and identity.TRIAGER in bad_roles):
                rec = crew_store.read_crew(key.owner, key.repo, cid, root)
                if rec is not None and rec.get("enabled") is not False:
                    rec = crew_store.set_crew_paused(key.owner, key.repo, cid, True, PAUSE_REASON, root)
                    run.post.append(("revoke", rec, key))
                    entry["detail"] = "paused: binding verify reported a problem for this crew"
                else:
                    entry["detail"] = "left paused: binding verify reported a problem for this crew"
            elif resume:
                crew_store.set_crew_paused(key.owner, key.repo, cid, False, "", root)
        except Exception as exc:  # noqa: BLE001 - reported, the crew stays as it was
            entry["detail"] = f"pause state not changed: {_safe_text(exc)}"


def _unmanaged(d: Desired, run: Run, roles: dict[str, Any], state: dict[str, dict[str, str]]) -> None:
    for ref in sorted(set(roles["credentials"]) - set(d.creds)):
        run.rec("unmanaged", "credential", ref, detail=UNMANAGED_DETAIL)
    for fid in sorted(set(roles["forges"]) - set(d.forges)):
        run.rec("unmanaged", "forge", fid, detail=UNMANAGED_DETAIL)
    file_ids = {b.id for b in d.bindings}
    for bid in sorted(set(roles["bindings"]) - file_ids):
        run.rec("unmanaged", "binding", bid, detail=UNMANAGED_DETAIL)
    bound: set[tuple[str, str, str]] = set()
    for bid, binding in roles["bindings"].items():
        forge = roles["forges"].get(binding.get("forge")) or {}
        with contextlib.suppress(Exception):
            k = setup._repo_key(forge, str(binding.get("project") or ""))
            bound.add((k.host, k.owner, k.repo))
    for b in d.bindings:
        bound.add((b.key.host, b.key.owner, b.key.repo))
        named = {c.name for c in b.crews}
        managed_ids = {i for n, i in state.get(b.id, {}).items() if n in named}
        for crew in _crews_of(b.key):
            if crew.get("name") not in named and crew.get("id") not in managed_ids:
                run.rec("unmanaged", "crew", f"{b.id}/{crew.get('name')}", detail=UNMANAGED_DETAIL)
    for repo in store.list_connected_repos():
        k = (str(repo.get("host") or ""), str(repo.get("owner") or ""), str(repo.get("repo") or ""))
        if k not in bound:
            run.rec("unmanaged", "repo", "/".join(k), detail="connected, no binding")
    file_steps = {(b.id, n) for b in d.bindings for n in b.steps}
    steps_now, steps_err = _steps_now()
    if steps_err is not None and not file_steps:
        # Said once here when no binding of the file names a step (then it is
        # said on each of those steps).
        run.rec("error", "step", "steps.json", error=steps_err.code, detail=steps_err.message)
    for bid, by_step in sorted(steps_now.items()):
        for name in sorted(by_step):
            if (bid, name) not in file_steps:
                run.rec("unmanaged", "step", f"{bid}/{name}", detail=UNMANAGED_DETAIL)
    file_trackers = {_tracker_key(b.key) for b in d.bindings}
    for tkey in sorted(set(_trackers_raw()) - file_trackers):
        run.rec("unmanaged", "tracker", tkey, detail=UNMANAGED_DETAIL)


def _result(run: Run, applied: bool) -> dict[str, Any]:
    counts = {op: 0 for op in OPS}
    unverified = 0      # error rows of the verify step after the writes (#17)
    for c in run.changes:
        counts[c["op"]] = counts.get(c["op"], 0) + 1
        if c["op"] == "error" and c.get("_verify"):
            unverified += 1
        for k in [k for k in c if k.startswith("_")]:
            del c[k]
    out: dict[str, Any] = {"applied": applied, "changes": run.changes, "counts": counts,
                           "unverified": unverified}
    if applied:
        run.warnings += _app_account_warnings()
    if run.warnings:
        out["warnings"] = run.warnings
    return out


def _app_account_warnings() -> list[dict[str, str]]:
    """#517: after an apply, one line per repository of this gateway without an app account
    here (an added gateway is set up without one), in the setup check's words."""
    from . import ee_role_rows

    roles = ee_creds.load_roles()
    if roles.get("broken"):
        return []
    return [{"binding": bid, "code": "automation_missing",
             "detail": ee_role_rows.app_account_missing(str(b.get("project") or bid),
                                                       ee_role_rows.forge_kind(roles, b))}
            for bid, b in sorted((roles.get("bindings") or {}).items())
            if isinstance(b, dict) and not ee_role_rows.has_app_account(roles, b)]


def read_crew_ids(path: Any) -> dict[str, dict[str, str]]:
    """A move's crew ids (#311, design move-carries-state, step 2): the file
    ``ee-config apply --crew-ids <file>`` names, in the shape of ``config-state.json``,
    ``{"version": 1, "crews": {"<binding id>": {"<crew name>": "c_<8 hex>"}}}``.
    An id of another shape, or one id named twice, is refused."""
    if not isinstance(path, str) or not os.path.isabs(path):
        raise SetupError(400, "bad_request", "crew_ids_path must be an absolute path")
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SetupError(400, "bad_request", f"{path} cannot be read as JSON ({type(exc).__name__})") from None
    crews = raw.get("crews") if isinstance(raw, dict) and raw.get("version") == 1 else None
    if not isinstance(crews, dict) or not all(isinstance(m, dict) for m in crews.values()):
        raise SetupError(400, "bad_request", f"{path} is not a crew ids file: "
                         '{"version": 1, "crews": {"<binding>": {"<crew name>": "<crew id>"}}}')
    from . import crew_store_records

    out: dict[str, dict[str, str]] = {}
    seen: set[str] = set()
    for bid, names in crews.items():
        for name, cid in names.items():
            if not isinstance(cid, str) or not crew_store_records._CREW_ID_RE.fullmatch(cid):
                raise SetupError(400, "crew_id_invalid", f"{bid}/{name}: {cid!r} is not a crew id (c_<8 hex digits>)")
            if cid in seen:
                raise SetupError(400, "crew_id_invalid", f"{cid} is named twice in {path}")
            seen.add(cid)
            out.setdefault(str(bid), {})[str(name)] = cid
    return out


def _check_crew_ids(d: Desired) -> None:
    """Before anything is written (#311): each given id is free in this data home,
    or already the id of that very crew (a second apply). Else ``crew_id_taken``
    and nothing is applied. A crew of that name that holds another id is refused
    the same way: the move would otherwise keep the wrong id."""
    from . import crew_store_records

    bindings = {b.id: b for b in d.bindings}
    for bid, names in sorted(d.crew_ids.items()):
        b = bindings.get(bid)
        if b is None or any(n not in {c.name for c in b.crews} for n in names):
            missing = sorted(n for n in names if b is None or n not in {c.name for c in b.crews})
            raise SetupError(400, "bad_request",
                             f"the crew ids name {', '.join(f'{bid}/{n}' for n in missing)}, which the config does not have")
        live = _crews_of(b.key)
        for name, cid in sorted(names.items()):
            mine = next((c for c in live if c.get("id") == cid), None)
            if mine is not None and mine.get("name") == name:
                continue  # that crew already: a second apply
            named = next((c for c in live if c.get("name") == name), None)
            if named is not None:
                raise SetupError(409, "crew_id_taken",
                                 f"crew {bid}/{name} exists here with the id {named.get('id')}, not {cid}; nothing was applied")
            if mine is not None or crew_store_records._crew_id_in_use(cid, _scope(b.key)):
                raise SetupError(409, "crew_id_taken",
                                 f"crew id {cid} ({bid}/{name}) is held by another crew of this gateway; nothing was applied")


def _source(body: dict[str, Any]) -> tuple[Any, str | None]:
    setup._only(body, ("path", "config", "verify", "crew_ids_path"))
    if ("path" in body) == ("config" in body):
        raise SetupError(400, "bad_request", "send either path (the config file) or config (the document)")
    if "path" in body:
        return read_config_file(body["path"])
    return body["config"], None


def plan_or_apply(body: dict[str, Any], *, write: bool,
                  source: tuple[Any, str | None] | None = None,
                  revoke: Any = None) -> tuple[dict[str, Any], list[Any]]:
    """``POST /config/plan`` and ``/config/apply``: ``(answer, post actions)``.

    *source*: ``(document, its folder)`` as :func:`read_config_file` read it once, for a
    caller that must apply exactly what was shown (the door's yes, #293); *body* then
    names nothing to read."""
    verify = body.get("verify", True)
    if not isinstance(verify, bool):
        raise SetupError(400, "bad_request", "verify must be true or false")
    doc, base_dir = source if source is not None else _source(body)
    crew_ids = read_crew_ids(body["crew_ids_path"]) if "crew_ids_path" in body else {}
    with _APPLY_LOCK:
        desired = parse(doc, base_dir, setup._load())
        desired.crew_ids = crew_ids
        _check_crew_ids(desired)
        plan = Run(write=False)
        reconcile(desired, plan)
        if not write:
            return _result(plan, False), []
        run = Run(write=True, verify=verify, revoke=revoke)
        try:
            try:
                reconcile(desired, run)
            except (SetupError, ee_creds.CredentialError) as exc:
                # A read between writes failed: keep what was done in the answer.
                run.rec("error", "config", "apply", error=exc.code, detail=exc.message)
                raise _Stop from None
            except _Stop:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("issue-radar-ee: config apply stopped by %s", type(exc).__name__)
                run.rec("error", "config", "apply", error="apply_failed", detail=_safe_text(exc))
                raise _Stop from None
        except _Stop:
            done = {(c["kind"], c["id"]) for c in run.changes}
            for c in plan.changes:
                if (c["kind"], c["id"]) not in done and c["op"] in ("create", "update"):
                    run.changes.append({**c, "attempted": False})
            return _result(run, False), run.post
        return _result(run, True), run.post


# ------------------------------------------------------------------- export


def export_doc(*, bundle: bool = False, include_human: bool = False, human: list[str] | None = None,
               second_gateway: bool = False) -> tuple[dict[str, Any], dict[str, str], list[str]]:
    """The current state as a version 1 config: ``(document, secret values,
    references not carried)``. Values are read only for *bundle*, and only for
    ``file`` credentials; ``glab-config`` (migration only) is left out. In a
    bundle, a person's credential (:func:`human_refs`) is written as ``kind:
    not-carried`` and named in *human*, unless *include_human*. With
    *second_gateway* (a bundle only), see :func:`_leave_out_merger_and_triager`."""
    from . import ee_merger, ee_repo_state, redmine_tracker

    roles = setup._load()
    doc: dict[str, Any] = {"version": SCHEMA_VERSION, "credentials": {}, "forges": {}}
    values: dict[str, str] = {}
    not_carried: list[str] = []
    people, shared = human_refs(roles)
    if bundle and shared and not include_human:
        ref, others = sorted(shared.items())[0]
        raise SetupError(409, "config_invalid",
                         f"operator shares credential {ref} with {', '.join(sorted(others))}: a person's token "
                         "stays off the bundle, so give that role its own credential, or pass "
                         "include_human_credentials")
    for ref, spec in sorted(roles["credentials"].items()):
        kind = spec.get("kind")
        if kind == "glab-config":
            not_carried.append(ref)
            continue
        if ref in people and human is not None:
            human.append(ref)
        if bundle and ref in people and (not include_human or kind == NOT_CARRIED):
            doc["credentials"][ref] = {"kind": NOT_CARRIED}
            continue
        if bundle and kind == "file":
            values[ref] = ee_creds.token(ref).value
            doc["credentials"][ref] = {"kind": BUNDLED}
            continue
        if bundle:
            not_carried.append(ref)
        doc["credentials"][ref] = {k: v for k, v in spec.items() if k in ("kind", *setup.FIELDS.get(str(kind), {}))}
    for fid, forge in sorted(roles["forges"].items()):
        f = copy.deepcopy(_norm_forge(forge))  # a copy: a second-gateway bundle rewrites its roles
        if f["fallback"] == "none":
            del f["fallback"]
        doc["forges"][fid] = f
    trackers = redmine_tracker.load_bindings()
    steps, steps_err = _steps_now()
    if steps_err is not None:
        not_carried.append(f"steps ({steps_err.message})")
    try:
        triage = ee_triage.load()
    except ValueError as exc:
        raise SetupError(409, "store_unreadable", str(exc)) from None
    bindings: list[dict[str, Any]] = []
    workspaces: list[tuple[str, str]] = []
    for bid, binding in sorted(roles["bindings"].items()):
        forge = roles["forges"].get(binding.get("forge")) or {}
        try:
            key = setup._repo_key(forge, str(binding.get("project") or ""))
        except SetupError:
            continue  # a migrated binding with no project cannot be written as a config
        out: dict[str, Any] = {"id": bid, "forge": binding["forge"], "project": binding["project"]}
        t = _norm_tracker(trackers.get(_tracker_key(key)))
        if t is not None and t["kind"] == "redmine":
            # Key file paths cannot be written as references; they stay in trackers.json.
            out["tracker"] = {"kind": "redmine", "url": t["url"], "project": t["project"], "primary": t["primary"],
                              "roles": {r: v for r, v in t["keys"].items() if ee_creds.REF_RE.match(str(v))},
                              **{k: t[k] for k in ("open_status", "closed_status") if k in t}}
            for r, v in sorted(t["keys"].items()):
                if not ee_creds.REF_RE.match(str(v)):
                    not_carried.append(f"tracker {bid} {r} (a key file path, not a reference)")
        else:
            out["tracker"] = {"kind": "forge"}
        out["roles"] = dict(binding.get("roles") or {})
        if isinstance(binding.get("humans"), list):
            # An empty list is exported too: it says "nobody counts" (merger.md).
            out["humans"] = list(binding["humans"])
        # #568: a bundle says both ways, so a move writes each repository as it was; a plain
        # export names only what is off. "On" is written only for a role that runs here (its
        # row has an account of its own): a switch left on beside no account would be refused
        # on the target (review of !611); that row arrives as a new one, off.
        for switch in ("merger_off", "triager_off"):
            role = switch[:-len("_off")]
            if ee_gateway.binding_switched_off(binding, switch):
                out[switch] = True
            elif bundle and ee_gateway.role_here(bid, role, roles) and (
                    role != "merger" or ee_repo_state.merging_on(roles, steps, bid)):
                # Merging also needs what "Merges here" checks (people named, a step or the
                # sweep): on is written only where it merges now (review of !611).
                out[switch] = False
        have = _settings_of(key)
        out["settings"] = {k: have.get(k) for k in SETTINGS if k not in OPTIONAL_SETTINGS or have.get(k) is not None}
        crews = []
        mapping = binding.get("crews") or {}
        for crew in _crews_of(key):
            tri = triage.get(crew["id"])
            prompt_file = tri["prompt_file"] if tri and tri["binding"] == bid else None
            if crew["id"] not in mapping or not _exportable(crew, prompt_file):
                continue  # left out: plan of the export shows it unmanaged
            entry: dict[str, Any] = {"name": crew["name"]}
            if prompt_file:
                entry.update(role=identity.TRIAGER, prompt_file=prompt_file)
            else:
                entry["credential"] = mapping[crew["id"]]
            author = (binding.get("authors") or {}).get(crew["id"])
            if author:
                entry["author"] = author
            entry.update(scope=_scope_out(crew.get("labels")), model=crew.get("model") or "")
            if not prompt_file:
                entry["extra_prompt"] = crew.get("extra_prompt") or ""
            entry["paused"] = crew.get("enabled") is False
            if crew.get("auto_merge") is True:
                # Only an explicit ON is written: without the key a crew is created with it off.
                entry["auto_merge"] = True
            workspaces.append((crew["id"], str(crew.get("workspace") or "")))
            crews.append(entry)
        out["crews"] = crews
        if steps.get(bid):
            out["steps"] = {name: _norm_step(spec) for name, spec in sorted(steps[bid].items())}
        bindings.append(out)
    parents = {os.path.dirname(w) for cid, w in workspaces if w and os.path.basename(w) == cid}
    if workspaces and len(parents) == 1 and all(w for _c, w in workspaces):
        ws = parents.pop()
        home = os.path.realpath(Path.home())
        # Under home it is written as ~/..., so the file still fits on another machine.
        doc["workspace_root"] = "~/" + os.path.relpath(ws, home) if ws.startswith(home + os.sep) else ws
    doc["bindings"] = bindings
    own = ee_merger.past_logins()
    if own is None:
        not_carried.append("own_logins (own-logins.json is not readable JSON)")
    elif own:
        doc["own_logins"] = own
    from . import ee_release_notice

    look = ee_release_notice.look_setting()
    if look is not None:
        # #602: only a value a person set; without it the gateway that applies the file keeps
        # its own (the default).
        doc["release_look_secs"] = look
    if bundle and second_gateway:
        not_carried += _leave_out_merger_and_triager(doc, values)
    if bundle:
        doc[BUNDLE_KEY] = values
    return doc, values, not_carried


def _leave_out_merger_and_triager(doc: dict[str, Any], values: dict[str, str]) -> list[str]:
    """Rewrite a bundle *doc* for an added gateway (operation C, #194, #568): no forge, no
    binding and no Redmine tracker names a ``merger`` or a ``triager``, and every binding
    has ``merger_off: true`` and ``triager_off: true``, so the gateway it is applied on
    merges and triages nothing until a person gives a row an account there and turns it on.
    No crew travels (#387): an added gateway makes its own crews with "Add a crew", so every
    binding's ``crews`` is empty. Every credential nothing names after that is dropped with
    its value. Returns the dropped references."""
    creds = doc["credentials"]
    crew_refs: set[str] = set()
    for b in doc["bindings"]:
        crew_refs |= {c["credential"] for c in b.get("crews") or [] if isinstance(c.get("credential"), str)}
        b["crews"] = []
    # A crew's GitHub App names its private key as another credential.
    crew_refs |= {creds[ref]["private_key"] for ref in list(crew_refs)
                  if isinstance((creds.get(ref) or {}).get("private_key"), str)}
    for f in doc["forges"].values():
        f["roles"] = {r: v for r, v in (f.get("roles") or {}).items() if r not in NOT_HERE_ROLES}
    for b in doc["bindings"]:
        b["roles"] = {r: v for r, v in (b.get("roles") or {}).items() if r not in NOT_HERE_ROLES}
        b["merger_off"] = True
        b["triager_off"] = True
        tracker = b.get("tracker") or {}
        if tracker.get("kind") == "redmine":
            # A Redmine tracker has its own merger and triager keys (review of !243).
            tracker["roles"] = {r: v for r, v in (tracker.get("roles") or {}).items() if r not in NOT_HERE_ROLES}
    used: set[str] = set()
    for f in doc["forges"].values():
        used |= {v for v in f["roles"].values() if isinstance(v, str)}
        if f.get("fallback") not in (None, "none"):
            used.add(f["fallback"])
    for b in doc["bindings"]:
        used |= {v for v in b["roles"].values() if isinstance(v, str)}
        used |= {v for v in ((b.get("tracker") or {}).get("roles") or {}).values() if isinstance(v, str)}
    # A GitHub App names its private key as another credential.
    used |= {spec["private_key"] for ref, spec in creds.items()
             if ref in used and isinstance(spec.get("private_key"), str)}
    dropped = sorted(ref for ref in creds if ref not in used)
    for ref in dropped:
        del creds[ref]
        values.pop(ref, None)
    return [f"{ref} (a crew's: the added gateway makes its own crews)" if ref in crew_refs
            else f"{ref} (merger and triager not carried)" for ref in dropped]


def _exportable(crew: dict[str, Any], prompt_file: str | None = None) -> bool:
    """Whether *crew* can be written as a config entry that :func:`parse` accepts."""
    p = _Problems()
    who = {"role": identity.TRIAGER, "prompt_file": prompt_file} if prompt_file else {"credential": "x"}
    _parse_crew(p, "crew", {"name": crew.get("name"), **who, "scope": _scope_out(crew.get("labels"))})
    return not p.items


def export_yaml(doc: dict[str, Any]) -> str:
    return _yaml().safe_dump(doc, default_flow_style=False, sort_keys=False, allow_unicode=True)


def export_bundle(body: dict[str, Any]) -> dict[str, Any]:
    """Write the config and the ``file`` secret values it references into a NEW
    0600 file at ``path`` (``O_EXCL``: an existing file is never overwritten).
    The answer names references only."""
    setup._only(body, ("path", "include_human_credentials", "second_gateway"))
    include_human = body.get("include_human_credentials", False)
    if not isinstance(include_human, bool):
        raise SetupError(400, "bad_request", "include_human_credentials must be true or false")
    second = body.get("second_gateway", False)
    if not isinstance(second, bool):
        raise SetupError(400, "bad_request", "second_gateway must be true or false")
    if second and include_human:
        raise SetupError(400, "bad_request", "a second-gateway bundle never carries a person's credential: "
                         "send second_gateway or include_human_credentials, not both")
    path = body.get("path")
    if not isinstance(path, str) or not os.path.isabs(path) or "\x00" in path or len(path) > 4096:
        raise SetupError(400, "bad_request", "path must be an absolute file path")
    parent = os.path.realpath(os.path.dirname(path))
    # The home folder itself is fine for a bundle; hidden folders, ~/Library, the
    # data home and ~/.issue-radar-ee are not.
    why = None if parent == os.path.realpath(Path.home()) else ee_creds.secret_dir_problem(parent)
    if why or not os.path.isdir(parent):
        raise SetupError(400, "bad_request", f"cannot write a bundle there: {why or 'no such directory'}")
    name = os.path.basename(path)
    if not name or name.startswith("."):
        raise SetupError(400, "bad_request", "the bundle needs a file name that does not start with a dot")
    human: list[str] = []
    with _APPLY_LOCK:
        doc, values, not_carried = export_doc(bundle=True, include_human=include_human, human=human,
                                              second_gateway=second)
    lost = [n for n in not_carried if n.startswith(("steps (", "own_logins ("))]
    if lost:
        # A bundle moves the config to another gateway; without its steps that
        # gateway would run no merger at all, and without the app's past logins its
        # merger could count a retired crew as a person. Refuse instead of dropping them.
        raise SetupError(409, "config_invalid", f"no bundle written: {lost[0]}")
    # Left out: written as not-carried (also one that is already not-carried here).
    included = sorted(r for r in human if r in values)
    left_out = sorted(r for r in human if doc["credentials"].get(r, {}).get("kind") == NOT_CARRIED)
    # With the flag, a person's keychain/env reference travels as a reference: on the
    # target it reads that machine's own keychain or environment.
    by_ref = sorted(r for r in human if r not in included and r not in left_out)
    lines = []
    if by_ref:
        lines.append("REFERENCE ONLY: " + ", ".join(by_ref) + " (read from that source on the target machine; "
                     "check it is the person's own)")
    if left_out:
        lines.append(HUMAN_LEFT_OUT.format(refs=", ".join(left_out)))
    if included:
        lines.append(HUMAN_INCLUDED.format(refs=", ".join(included)))
    people = "; ".join(lines) or "none"
    text = (SECOND_GATEWAY_LINE if second else "") + BUNDLE_HEADER.format(
        carried=", ".join(sorted(values)) or "none", not_carried=", ".join(not_carried) or "none",
        human=people) + export_yaml(doc)
    target = os.path.join(parent, name)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(target, flags, 0o600)
    except FileExistsError:
        raise SetupError(409, "bad_request", f"{target} exists; choose a new file name") from None
    except OSError as exc:
        raise SetupError(400, "bad_request", f"cannot create {target} ({exc.strerror})") from None
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(target)
        raise
    return {"path": target, "mode": "0600", "carried": sorted(values), "not_carried": not_carried,
            "human_left_out": left_out, "human_included": included}


# ------------------------------------------------------------------- routes


def render_text(result: dict[str, Any]) -> str:
    """The table ``bin/ee-config`` prints; its last line is the counts."""
    lines = [f"{'OP':<12}{'KIND':<12}{'ID':<34}DETAIL"]
    for c in result["changes"]:
        op = c["op"] + ("*" if c.get("attempted") is False else "")
        detail = c.get("error") or ""
        if c.get("fields"):
            detail = (detail + " " if detail else "") + ",".join(c["fields"])
        if c.get("detail"):
            detail = (detail + ": " if detail else "") + str(c["detail"])
        if c.get("file"):
            detail = (detail + " " if detail else "") + f"[{c['file']}]"
        lines.append(f"{op:<12}{c['kind']:<12}{c['id']:<34}{detail}".rstrip())
    for w in result.get("warnings") or []:
        lines.append(f"{'warning':<12}{'binding':<12}{w.get('binding', ''):<34}{w.get('code')}: {w.get('detail')}")
    unmanaged = sum(1 for c in result["changes"] if c["op"] == "unmanaged")
    if unmanaged:
        lines.append(UNMANAGED_LINE.format(n=unmanaged))
    if any(c.get("attempted") is False for c in result["changes"]):
        lines.append("* not attempted: apply stopped at the first error; run it again after fixing it")
    counts = " ".join(f"{op}={n}" for op, n in result["counts"].items())
    # Applied, and every error is the verify step's: say so above the counts (#17).
    unverified = int(result.get("unverified") or 0)
    if result["applied"] and unverified and unverified == result["counts"].get("error", 0):
        lines.append(f"applied, but verification failed for {unverified} row(s): fix them and run apply again")
    lines.append(f"counts {counts} applied={'true' if result['applied'] else 'false'} unverified={unverified}")
    return "\n".join(lines) + "\n"


async def _post_actions(request: web.Request, actions: list[Any]) -> None:
    """What the crew routes do after a write: revoke a crew that stopped, refresh
    the armed loop's prompt. Never raises (the writes are done)."""
    from . import crew_routes, crew_runtime

    state = request.app.get("state")
    for kind, crew, key in actions:
        try:
            if kind == "revoke":
                await crew_routes._revoke_execution(request, crew, PAUSE_REASON)
            elif kind == "refresh" and state is not None:
                await crew_runtime.refresh_crew_loop_message(state, key.owner, key.repo, crew, _scope(key), key)
        except Exception:  # noqa: BLE001 - the watchdog catches up on its next cycle
            logger.warning("issue-radar-ee: ee-config %s for crew %s failed", kind, crew.get("id"), exc_info=True)


def _handler(op: str, write: bool | None):
    async def handle(request: web.Request) -> web.Response:
        denied = await setup._gate(request, op)
        if denied is not None:
            return denied
        actions: list[Any] = []
        try:
            if op == "config_export":
                doc, _values, not_carried = await asyncio.to_thread(export_doc)
                # Only what could not be read (steps.json); the plain export carries
                # no secret values by design, so those are not listed.
                missing = [n for n in not_carried if n.startswith(("steps (", "own_logins ("))]
                note = "; ".join(missing)[:1000].encode("ascii", "replace").decode()
                headers = {"X-Issue-Radar-Not-Carried": note} if missing else None
                if request.query.get("format") == "yaml":
                    head = "".join(f"# Not carried: {n}\n" for n in missing)
                    return web.Response(text=head + export_yaml(doc), content_type="application/yaml",
                                        headers=headers)
                return web.json_response(doc, headers=headers)
            body = await setup._body(request)
            if op == "config_export_bundle":
                result = await asyncio.to_thread(partial(export_bundle, body))
            else:
                loop = asyncio.get_running_loop()
                revoke = revoker(request.app,
                                 lambda fn: asyncio.run_coroutine_threadsafe(fn(), loop).result(timeout=60))
                result, actions = await asyncio.to_thread(partial(plan_or_apply, body, write=bool(write),
                                                                  revoke=revoke))
        except ConfigInvalid as exc:
            setup._audit(op, "denied", error=exc.code)
            return web.json_response({"error": exc.code, "message": exc.message, "problems": exc.problems},
                                     status=400)
        except SetupError as exc:
            setup._audit(op, "denied" if exc.status < 500 else "error", error=exc.code)
            return setup._err(exc.status, exc.code, exc.message)
        except ee_creds.CredentialError as exc:
            setup._audit(op, "denied", error=exc.code)
            return setup._err(400, exc.code, exc.message)
        await _post_actions(request, actions)
        if request.method != "GET":
            setup._audit(op, "success")
        if "text/plain" in request.headers.get("Accept", "") and "changes" in result:
            return web.Response(text=render_text(result), content_type="text/plain")
        return web.json_response(result)

    handle.__name__ = f"setup_{op}"
    return handle


ROUTES = (
    ("POST", "/config/plan", "config_plan", False),
    ("POST", "/config/apply", "config_apply", True),
    ("GET", "/config/export", "config_export", None),
    ("POST", "/config/export-bundle", "config_export_bundle", None),
)


def register_routes(app: web.Application) -> None:
    """Add the config routes; ``routes._require_enabled`` runs them as ``operator``."""
    from . import routes

    for method, path, op, write in ROUTES:
        app.router.add_route(method, f"{setup.BASE}{path}", routes._require_enabled(_handler(op, write)))

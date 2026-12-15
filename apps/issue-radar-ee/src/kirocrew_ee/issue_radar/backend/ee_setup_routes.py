"""Setup API (#40, design v0.1 task T5).

The routes the setup page and ``ee-config`` call to take a gateway from nothing to
a working binding: environment check, credential references, forges, bindings,
binding verify and the shims. Contract: ``docs/design/v0.1.md`` ("Shared app
API"), ``docs/modules/identities.md`` and ``docs/modules/config.md``. The service
functions here (``put_credential``, ``put_forge``, ``put_binding``, ...) are what
reconcile (T6) calls in-process; the handlers are thin wrappers over them.

Security (``identities.md``, "Conditions for the tasks that write roles.json"):

* Every route answers to the gateway owner only (dashboard cookie, or the
  ``kirocrew token`` sign-in): ``require_owner_dashboard_request``, plus an
  explicit refusal of any internal-secret caller, so a crew's MCP tool never
  reaches them on any core. None of them is in the manifest's ``agentRoutes``.
  The core's CSRF middleware checks the ``Origin`` of every POST/PUT/DELETE;
  POST and PUT here also demand ``Content-Type: application/json``, which a
  cross-site form cannot send.
* No answer, log line or error carries a secret value. The routes that take a
  secret (``POST /credentials/{ref}/secret``, and ``POST /repos/connect`` for the
  operator's token, ``ee_connect``) write it to a 0600 file and answer without
  it. Fields that look like a token are refused where a reference is expected.
* ``PUT /credentials/{ref}`` refuses ``glab-config`` (migration only).
* ``secret_dirs`` is never taken from a request: it is carried over from the
  store as it is.
* A credential can be added only once a forge exists: a store with credentials
  and no forge refuses every crew and step.
* Forge calls go through ``identity.credential_for`` (binding verify, under
  ``acting_as``) or through ``ee_creds.token(ref, for_host=)`` (credential verify).
  A ``CredentialError`` is an answer, never a call under the owner's login.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import copy
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import quote

from aiohttp import web

from . import (
    core_compat,
    ee_account_record,
    ee_creds,
    ee_forge_gate,
    ee_gateway,
    ee_git_ssh,
    ee_permissions,
    ee_via,
    identity,
    provider,
    store,
)
from .errors import ProviderCliError, ProviderNotFoundError, ProviderPermissionError, ProviderSetupError

logger = logging.getLogger(__name__)

BASE = "/api/apps/issue-radar-ee"
HTTP_TIMEOUT_SECS = ee_creds.TIMEOUT_SECS
GITHUB_HOST = "github.com"
FORGE_KINDS = ("gitlab", "github")
ROLE_NAMES = (identity.OPERATOR, identity.AUTOMATION, identity.TRIAGER, identity.MERGER)
CREW_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
ENV_REFUSED_RE = re.compile(
    r"^(AWS_|KIROCREW_|KIRO_)|SECRET_ACCESS|SESSION_TOKEN"
    # the owner's own gh/glab login: a role on it would act as the owner
    r"|^(GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITHUB_ENTERPRISE_TOKEN|GITLAB_TOKEN|GITLAB_ACCESS_TOKEN|OAUTH_TOKEN)$",
    re.IGNORECASE,
)
FIELD_NAME_RE = re.compile(r"^[a-z_]{1,32}$")
VAULT_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
MIN_GIT = (2, 31)
#: A role token that expires sooner than this is a warning (GET /setup/check, binding verify).
EXPIRY_WARN_DAYS = 14

#: Fields of each source kind that ``PUT /credentials`` accepts and ``GET
#: /credentials`` shows. None of them is a secret: they say where the secret is.
FIELDS: dict[str, dict[str, type]] = {
    "file": {"path": str, "key": str},
    "keychain": {"service": str, "account": str},
    "env": {"name": str},
    "crew-vault": {"name": str},
    "aws-secretsmanager": {"secret_id": str, "region": str, "profile": str, "json_key": str},
    "github-app": {"app_id": int, "installation_id": int, "private_key": str},
    "glab-config": {"dir": str, "host": str},  # shown for a migrated store; PUT refuses it
    ee_creds.NOT_CARRIED: {},  # a person's token a bundle left out (T19); PUT refuses it
}
REQUIRED: dict[str, tuple[str, ...]] = {
    "file": ("path",),
    "keychain": ("service",),
    "env": ("name",),
    "crew-vault": ("name",),
    "aws-secretsmanager": ("secret_id", "region"),
    "github-app": ("app_id", "installation_id", "private_key"),
}
#: A string that looks like a token or a key where a reference or a place is expected.
VALUE_SHAPED = re.compile(r"(glpat-|gldt-|glptt-|glrt-|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|-----BEGIN)")

# One writer at a time for roles.json inside this process (routes and reconcile).
_LOCK = threading.Lock()


class SetupError(Exception):
    """An answer other than 200: ``{"error": code, "message": message}``, plus the
    fields of *extra* a route's contract names (never a secret)."""

    def __init__(self, status: int, code: str, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra or {}


def _err(status: int, code: str, message: str, extra: dict[str, Any] | None = None) -> web.Response:
    return web.json_response({**(extra or {}), "error": code, "message": message}, status=status)


def _audit(op: str, outcome: str, *, error: str = "", resources: str = "", who: str = "") -> None:
    if who:
        resources = f"{resources} who={who}".strip()
    try:
        from kiro_crew.sel import sel

        sel().log_api_access(
            caller="app:issue-radar-ee",
            operation=f"issue_radar_ee.setup.{op}",
            outcome=outcome,
            source="dashboard",
            error=error[:200],
            resources=resources,
        )
    except Exception:  # noqa: BLE001 - audit never changes the answer
        logger.debug("issue-radar-ee: setup audit failed", exc_info=True)


# ------------------------------------------------------------------ role store


def _load() -> dict[str, Any]:
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        raise SetupError(409, "config_invalid", roles["broken"])
    return roles


def _users(roles: dict[str, Any], ref: str) -> list[str]:
    """Who uses credential *ref*: ``forge <id>: <role>``, ``binding <id>: crew <id>``, ..."""
    out: list[str] = []
    for fid, forge in sorted(roles["forges"].items()):
        out += [f"forge {fid}: {role}" for role, r in sorted((forge.get("roles") or {}).items()) if r == ref]
        if forge.get("fallback") == ref:
            out.append(f"forge {fid}: fallback")
    for bid, binding in sorted(roles["bindings"].items()):
        out += [f"binding {bid}: {role}" for role, r in sorted((binding.get("roles") or {}).items()) if r == ref]
        out += [f"binding {bid}: crew {cid}" for cid, r in sorted((binding.get("crews") or {}).items()) if r == ref]
    for other, spec in sorted(roles["credentials"].items()):
        if spec.get("kind") == "github-app" and spec.get("private_key") == ref:
            out.append(f"credential {other}: private_key")
    from . import redmine_tracker

    # trackers.json Redmine keys may name a reference (read through the broker).
    for repo, tracker in sorted(redmine_tracker.load_bindings().items()):
        keys = tracker.get("keys") if isinstance(tracker.get("keys"), dict) else {}
        out += [f"redmine {repo}: {role}" for role, r in sorted(keys.items()) if r == ref]
    return out


def store_problems(roles: dict[str, Any]) -> list[str]:
    """What makes *roles* unfit to save, beyond ``ee_creds.save_roles``'s own checks.

    Every named reference exists; forge kinds and hosts are known and each host has
    one forge; role names are known; a GitHub App is used on GitHub only; no
    reference is used by a crew and the merger; the operator's reference is used by
    no other role (``config.md``, "Validation")."""
    creds = roles["credentials"]
    out: list[str] = []
    uses: dict[str, set[str]] = {}

    def named(where: str, ref: Any, role: str, forge_kind: str | None) -> None:
        if not isinstance(ref, str) or ref not in creds:
            out.append(f"{where} names credential {ref!r}, which does not exist")
            return
        uses.setdefault(ref, set()).add(role)
        if creds[ref].get("kind") == "github-app" and forge_kind != "github":
            out.append(f"{where}: {ref} is a GitHub App, usable on a GitHub forge only")

    hosts: dict[str, str] = {}
    for fid, forge in sorted(roles["forges"].items()):
        kind, host = forge.get("kind"), forge.get("host")
        if kind not in FORGE_KINDS:
            out.append(f"forge {fid}: kind {kind!r} is not one of {', '.join(FORGE_KINDS)}")
        if kind == "github" and host != GITHUB_HOST:
            out.append(f"forge {fid}: GitHub forges are on {GITHUB_HOST} only in v0.1")
        if not isinstance(host, str) or not host:
            out.append(f"forge {fid}: host is missing")
        elif host in hosts:
            out.append(f"forges {hosts[host]} and {fid} have the same host {host}")
        else:
            hosts[host] = fid
        for role, ref in sorted((forge.get("roles") or {}).items()):
            if role not in ROLE_NAMES:
                out.append(f"forge {fid}: unknown role {role!r}")
            named(f"forge {fid} role {role}", ref, role, kind)
        fallback = forge.get("fallback", "none")
        if fallback != "none":
            named(f"forge {fid} fallback", fallback, "fallback", kind)
    crew_at: dict[tuple[str, str], str] = {}
    for bid, binding in sorted(roles["bindings"].items()):
        forge = roles["forges"].get(binding.get("forge")) or {}
        kind = forge.get("kind")
        for cid in sorted(binding.get("crews") or {}):
            # identity resolves a crew by the first binding on the host that maps it.
            other = crew_at.setdefault((str(forge.get("host")), str(cid)), bid)
            if other != bid:
                out.append(f"crew {cid} is mapped in bindings {other} and {bid} on the same host")
        for role, ref in sorted((binding.get("roles") or {}).items()):
            if role not in ROLE_NAMES:
                out.append(f"binding {bid}: unknown role {role!r}")
            named(f"binding {bid} role {role}", ref, role, kind)
        for cid, ref in sorted((binding.get("crews") or {}).items()):
            if not CREW_ID_RE.match(str(cid)):
                out.append(f"binding {bid}: bad crew id {cid!r}")
            named(f"binding {bid} crew {cid}", ref, "crew", kind)
    for ref, spec in sorted(creds.items()):
        if spec.get("kind") == "github-app":
            key = spec.get("private_key")
            if key not in creds or creds[key].get("kind") == "github-app":
                out.append(f"credential {ref}: private_key {key!r} must name a credential that is not a GitHub App")
    for ref, role_set in sorted(uses.items()):
        if (creds.get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED and not role_set & {identity.OPERATOR}:
            # #194: an added gateway's merger and triager (and its triage crew, which acts
            # as the triager) name one not-carried credential. It gives no token, so the
            # sharing below cannot hand one role's token to another.
            continue
        if "crew" in role_set and identity.MERGER in role_set:
            out.append(f"credential {ref} is used by a crew and by the merger")
        if identity.OPERATOR in role_set and role_set - {identity.OPERATOR}:
            others = ", ".join(sorted(role_set - {identity.OPERATOR}))
            out.append(f"credential {ref} is the operator's and also used by {others}")
    return out


def _new_problems(roles: dict[str, Any], before: list[str]) -> list[str]:
    """The :func:`store_problems` of *roles* that were not there *before* the change.
    A store migrated from ``identities.json`` keeps roles such as ``assistant`` and
    may share the operator's directory with them; those stay editable (and are
    reported by ``GET /setup/check``), while a change cannot add a new problem."""
    return [p for p in store_problems(roles) if p not in before]


def _mutate(
    change: Callable[[dict[str, Any]], Any],
    *,
    dry_run: bool = False,
    before_save: Callable[[dict[str, Any]], None] | None = None,
    on_save_error: Callable[[], None] | None = None,
    after: Callable[[dict[str, Any], Any], Any] | None = None,
) -> Any:
    """Read ``roles.json``, apply *change* to it, check it, run *before_save*, save
    it, then run *after*; all under the lock. A broken store is never overwritten.
    ``secret_dirs`` is carried over as it is."""
    with _LOCK:
        roles = _load()
        before = store_problems(roles)
        if dry_run:
            roles = copy.deepcopy(roles)
        result = change(roles)
        problems = _new_problems(roles, before)
        if problems:
            raise SetupError(400, "config_invalid", "; ".join(problems))
        if dry_run:
            return result
        if before_save:
            before_save(roles)
        try:
            ee_creds.save_roles(roles)
        except BaseException as exc:
            if on_save_error:
                on_save_error()
            if isinstance(exc, ValueError):
                raise SetupError(400, "config_invalid", str(exc)) from None
            raise
        _remember_uses(roles)
        return after(roles, result) if after else result


def _remember_uses(roles: dict[str, Any]) -> None:
    """After a save: note what each account is used as (``ee_accounts``), so the
    Accounts list can still name an account once nothing uses it. Best effort."""
    try:
        from . import ee_accounts  # imports this module

        ee_accounts.remember_uses(roles)
    except Exception as exc:  # noqa: BLE001 - the store is saved; the note is a convenience
        logger.warning("issue-radar-ee: could not note what the accounts are used as (%s)", type(exc).__name__)


def _require_forge(roles: dict[str, Any]) -> None:
    if not roles["forges"]:
        raise SetupError(
            409,
            "forge_required",
            "add a forge first (PUT /forges/{id}): a store with credentials and no forge refuses every crew and step",
        )


def _check_id(value: str, what: str) -> str:
    if not isinstance(value, str) or not ee_creds.REF_RE.match(value):
        raise SetupError(400, "bad_request", f"{what} must match {ee_creds.REF_RE.pattern}")
    return value


def _only(body: dict[str, Any], allowed: tuple[str, ...]) -> None:
    extra = sorted(set(body) - set(allowed))
    if extra:
        # Unknown names are echoed only when they look like field names.
        shown = ", ".join(n for n in extra if isinstance(n, str) and FIELD_NAME_RE.match(n)) or "?"
        raise SetupError(400, "bad_request", f"unknown field(s): {shown}; allowed: {', '.join(allowed)}")


def _ref_map(value: Any, what: str, key_ok: Callable[[str], bool]) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise SetupError(400, "bad_request", f"{what} must be an object")
    out: dict[str, str] = {}
    for k, v in value.items():
        if not isinstance(k, str) or not key_ok(k):
            raise SetupError(400, "bad_request", f"{what}: bad key")
        if not isinstance(v, str) or not ee_creds.REF_RE.match(v):
            raise SetupError(400, "bad_request", f"{what}.{k} must be a credential reference")
        out[k] = v
    return out


# ------------------------------------------------------------- credentials


def _code(exc: ee_creds.CredentialError) -> str:
    """The code the setup page explains: the broker's finer hint when it has one."""
    return exc.hint or exc.code


def _status(ref: str, spec: dict[str, Any]) -> str:
    """``ok`` or an error code for the kinds that are cheap to read; ``unchecked``
    for the rest (``POST /credentials/{ref}/verify`` checks them)."""
    if spec.get("kind") == ee_creds.NOT_CARRIED:
        return "not_carried"
    if spec.get("kind") not in ("file", "env"):
        return "unchecked"
    try:
        ee_creds.token(ref)
    except ee_creds.CredentialError as exc:
        return _code(exc)
    return "ok"


def public_credential(ref: str, spec: dict[str, Any], roles: dict[str, Any]) -> dict[str, Any]:
    kind = spec.get("kind")
    out: dict[str, Any] = {"ref": ref, "kind": kind}
    for name in FIELDS.get(str(kind), {}):
        if name in spec:
            out[name] = spec[name]
    out["status"] = _status(ref, spec)
    out["used_by"] = _users(roles, ref)
    return out


def list_credentials() -> dict[str, Any]:
    roles = _load()
    return {"credentials": [public_credential(r, s, roles) for r, s in sorted(roles["credentials"].items())]}


def _spec_from_body(body: dict[str, Any]) -> dict[str, Any]:
    kind = body.get("kind")
    if kind == "glab-config":
        raise SetupError(400, "credential_kind_refused", "glab-config is only for converting an old setup")
    if kind not in REQUIRED:
        raise SetupError(400, "bad_request", f"kind must be one of {', '.join(REQUIRED)}")
    fields = FIELDS[kind]
    _only(body, ("kind", *fields))
    spec: dict[str, Any] = {"kind": kind}
    for name, typ in fields.items():
        if name not in body:
            continue
        value = body[name]
        if typ is int:
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise SetupError(400, "bad_request", f"{name} must be a positive integer")
        else:
            if not isinstance(value, str) or not value or len(value) > 1024 or "\x00" in value:
                raise SetupError(400, "bad_request", f"{name} must be a non-empty string")
            if VALUE_SHAPED.search(value):
                raise SetupError(
                    400,
                    "config_invalid",
                    f"{name} looks like a secret value; store the value with POST /credentials/{{ref}}/secret "
                    "and keep only references here",
                )
        spec[name] = value
    missing = [n for n in REQUIRED[kind] if n not in spec]
    if missing:
        raise SetupError(400, "bad_request", f"{kind} needs {', '.join(missing)}")
    if kind == "env" and not ENV_NAME_RE.match(spec["name"]):
        raise SetupError(400, "bad_request", "name must be an environment variable name")
    if kind == "env" and ENV_REFUSED_RE.search(spec["name"]):
        # Verify would send the value to a forge: not the gateway's cloud or core secrets.
        raise SetupError(400, "config_invalid", f"{spec['name']} is a cloud, Kiro Crew or the owner's own gh/glab variable, not a role's token")
    if kind == "crew-vault" and not VAULT_NAME_RE.match(spec["name"]):
        raise SetupError(400, "bad_request", "name must be the name of a secret in Settings -> Secrets")
    if kind == "keychain" and (spec["service"].startswith(("gh:", "glab:"))):
        # gh's and glab's own keychain items hold whoever logged in last, the owner included.
        raise SetupError(400, "config_invalid", "gh and glab keychain items are the owner's login, not a role's")
    if kind == "github-app" and not ee_creds.REF_RE.match(spec["private_key"]):
        raise SetupError(400, "bad_request", "private_key must be a credential reference")
    return spec


def _own_file(ref: str) -> Path:
    """Where ``POST /credentials/{ref}/secret`` writes *ref*'s secret."""
    return ee_creds.secrets_dir() / ref


def _drop_own_file(roles: dict[str, Any], ref: str, old: dict[str, Any] | None) -> bool:
    """Remove *ref*'s own secret file when *old* (the spec before the change)
    pointed at it and no credential in *roles* names that file any more. Called
    under the lock, after the save."""
    own = os.path.realpath(_own_file(ref))
    if not old or old.get("kind") != "file" or os.path.realpath(str(old.get("path") or "")) != own:
        return False
    if any(s.get("kind") == "file" and os.path.realpath(str(s.get("path") or "")) == own
           for s in roles["credentials"].values()):
        return False
    with contextlib.suppress(FileNotFoundError):
        os.unlink(own)
        return True
    return False


def put_credential(ref: str, body: dict[str, Any]) -> dict[str, Any]:
    _check_id(ref, "ref")
    spec = _spec_from_body(body)

    def change(roles: dict[str, Any]) -> dict[str, Any] | None:
        _require_forge(roles)
        old = roles["credentials"].get(ref)
        roles["credentials"][ref] = spec
        return old

    def after(roles: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
        # A reference that moved away from its typed secret leaves no file behind.
        _drop_own_file(roles, ref, old)
        _forget_login(ref)
        return public_credential(ref, roles["credentials"][ref], roles)

    return _mutate(change, after=after)


def _typed_for(roles: dict[str, Any], ref: str, fid: Any) -> str | None:
    """The host a secret typed for *ref* is held to: the forge the body names,
    else the one host that already uses *ref*, else none."""
    if fid is not None:
        forge = roles["forges"].get(fid) if isinstance(fid, str) else None
        if forge is None:
            raise SetupError(404, "forge_not_found", "forge must name a forge in GET /forges")
        return str(forge.get("host"))
    hosts = _hosts_using(roles, ref)
    return next(iter(hosts)) if len(hosts) == 1 else None


def _hold_typed(value: str, host: str | None) -> None:
    """A typed secret is held to the host it was typed for, whatever it was held
    to before (``ee_creds.hold``); typed for no host, it is held to none."""
    try:
        ee_creds.hold(value, host)
    except OSError:
        raise SetupError(
            500, "credential_unreadable",
            f"the secret is stored, but {ee_creds.HOSTS_FILE} next to roles.json could not be written; "
            "enter the secret again",
        ) from None


def _new_only(roles: dict[str, Any], ref: str, new_only: bool) -> None:
    if new_only and ref in roles["credentials"]:
        raise SetupError(409, "credential_exists", f"credential {ref} already exists")


def store_secret(ref: str, body: dict[str, Any], *, new_only: bool = False) -> dict[str, Any]:
    """Write the typed secret to ``<EE home>/secrets/<ref>`` (0600; directory
    0700; O_EXCL temp file, then rename) and point *ref* at it. With ``vault``
    (a vault entry name), the secret goes into Kiro Crew's vault instead
    (Settings -> Secrets, hidden from the crews' sandbox) and *ref* becomes
    ``{kind: crew-vault, name: <vault>}``: the setup page sends it for the
    merger, whose token no crew may read. With ``forge`` (a forge id), the token
    is held to that forge's host from now on: that is how a token gets to a host
    that was allowed from the setup page, and how a token entered for the wrong
    address is moved to the right one. *new_only* (never from a request: the
    account create passes it) refuses with ``credential_exists``, before anything
    is written, when *ref* exists: a credential somebody else made is not replaced."""
    _check_id(ref, "ref")
    _only(body, ("value", "vault", "forge"))
    value = body.get("value")
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise SetupError(400, "bad_request", "value must be a non-empty string")
    if "\n" not in value.strip():
        value = value.strip()  # a pasted token: surrounding blanks would make the forge refuse it
    if len(value.encode("utf-8")) > ee_creds.MAX_SECRET_BYTES:
        raise SetupError(400, "bad_request", f"value is larger than {ee_creds.MAX_SECRET_BYTES} bytes")
    vault = body.get("vault")
    if vault is not None:
        # Only the app's own names: this route must not overwrite another vault entry.
        if not isinstance(vault, str) or not VAULT_NAME_RE.match(vault) or not vault.startswith("IR_EE_"):
            raise SetupError(400, "bad_request", "vault must be a name that starts with IR_EE_ (letters, digits, _ . : -)")
        return _store_in_vault(ref, vault, value, body.get("forge"), new_only=new_only)
    target = _own_file(ref)
    existed = [False]
    typed_for: list[str | None] = [None]

    def change(roles: dict[str, Any]) -> None:
        _require_forge(roles)
        _new_only(roles, ref, new_only)
        typed_for[0] = _typed_for(roles, ref, body.get("forge"))
        roles["credentials"][ref] = {"kind": "file", "path": str(target)}

    def write_file(_roles: dict[str, Any]) -> None:
        # After the checks, so a refused change leaves no file.
        d = ee_creds.secrets_dir()
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(ee_creds.ee_home(), 0o700)
        os.chmod(d, 0o700)
        existed[0] = target.exists()
        ee_creds._write_private(target, value)

    def save_failed() -> None:
        # roles.json was not written: a new file would be a secret nothing names.
        if not existed[0]:
            with contextlib.suppress(FileNotFoundError):
                target.unlink()

    def after(roles: dict[str, Any], _r: Any) -> dict[str, Any]:
        _hold_typed(value, typed_for[0])
        _forget_login(ref)
        _note_typed(ref)
        return public_credential(ref, roles["credentials"][ref], roles)

    return _mutate(change, before_save=write_file, on_save_error=save_failed, after=after)


def _note_typed(ref: str) -> None:
    """A secret that came through ``POST /credentials/{ref}/secret`` was made by the
    person (the Accounts page says "pasted by you"). Best effort: the secret is stored."""
    try:
        ee_account_record.record_created(ref, created_by="person")
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: could not record who made %s", ref, exc_info=True)


def _forget_login(ref: str) -> None:
    """T15b: a reference with a new secret or source may name another account; the
    merger must not fall back to the login recorded for the old one. Its cached
    expiry goes too, so ``GET /repos/state`` does not keep calling a replaced
    token expired or refused."""
    with _EXPIRY_LOCK:
        for key in [k for k in _EXPIRY_CACHE if k[0] == ref]:
            del _EXPIRY_CACHE[key]
    try:
        from . import ee_connect, ee_merger

        ee_merger.forget_ref_login(ref)
        ee_connect.forget_scope(ref)
    except Exception:  # noqa: BLE001 - best effort
        logger.warning("issue-radar-ee: could not forget the recorded login of %s", ref, exc_info=True)
    try:  # on its own: a failure above must not leave the old account's check on the new secret
        ee_account_record.forget(ref)
    except Exception:  # noqa: BLE001 - best effort
        logger.warning("issue-radar-ee: could not forget what is known about %s", ref, exc_info=True)


def _store_in_vault(ref: str, name: str, value: str, fid: Any = None, *, new_only: bool = False) -> dict[str, Any]:
    """``store_secret`` into Kiro Crew's vault. A file this route wrote for *ref*
    before is removed once nothing names it (a crew could read it)."""
    try:
        from kiro_crew.config.paths import config_dir
        from kiro_crew.secrets import SecretVault
    except ImportError:
        raise SetupError(409, "credential_unreadable", "this Kiro Crew has no secrets vault") from None

    typed_for: list[str | None] = [None]

    def change(roles: dict[str, Any]) -> dict[str, Any] | None:
        _require_forge(roles)
        _new_only(roles, ref, new_only)
        if new_only and (name in SecretVault(config_dir()).list_names() or any(
                s.get("kind") == "crew-vault" and s.get("name") == name for s in roles["credentials"].values())):
            # The entry would be written over: it is another secret's.
            raise SetupError(409, "credential_exists", f"the vault entry {name} already exists")
        typed_for[0] = _typed_for(roles, ref, fid)
        old = roles["credentials"].get(ref)
        roles["credentials"][ref] = {"kind": "crew-vault", "name": name}
        return old

    def write_vault(_roles: dict[str, Any]) -> None:
        # After the checks, so a refused change writes nothing. shortcut: a failed
        # roles.json save leaves the entry in the vault (Settings -> Secrets shows it).
        try:
            SecretVault(config_dir()).set_sync(name, value)
        except OSError as exc:
            raise SetupError(500, "credential_unreadable", f"cannot write Kiro Crew's vault ({exc.strerror})") from None

    def after(roles: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
        _hold_typed(value, typed_for[0])
        _drop_own_file(roles, ref, old)
        _forget_login(ref)
        _note_typed(ref)
        return public_credential(ref, roles["credentials"][ref], roles)

    return _mutate(change, before_save=write_vault, after=after)


def delete_credential(ref: str) -> dict[str, Any]:
    _check_id(ref, "ref")

    def change(roles: dict[str, Any]) -> dict[str, Any]:
        spec = roles["credentials"].get(ref)
        if spec is None:
            raise SetupError(404, "credential_not_found", f"no credential reference {ref}")
        users = _users(roles, ref)
        if users:
            raise SetupError(409, "credential_in_use", f"{ref} is used by {'; '.join(users)}")
        del roles["credentials"][ref]
        return spec

    def after(roles: dict[str, Any], spec: dict[str, Any]) -> bool:
        removed = _drop_own_file(roles, ref, spec)
        _forget_login(ref)  # a reference re-created under this name must not inherit the login
        return removed

    removed_file = _mutate(change, after=after)
    return {"ref": ref, "deleted": True, "secret_file_removed": removed_file}


def _http_get(url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
    """GET without following redirects (a redirect would carry the token elsewhere).

    For a forge reached through its local sign-in proxy (``ee_via``), a web page
    or a redirect is the sign-in that has expired: ``sign_in_required``, never an
    answer a caller could read as "no"."""
    behind = ee_via.host_behind(url)
    req = urllib.request.Request(url, headers={"Accept": "application/json", **headers}, method="GET")
    try:
        with ee_creds.open_no_redirect(req, timeout=HTTP_TIMEOUT_SECS) as resp:
            status, answered, body = resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read(1024 * 1024)
    except ee_creds.RedirectRefused:
        if behind:
            raise SetupError(502, ee_via.SIGN_IN_CODE, ee_via.expired(behind)) from None
        raise
    except urllib.error.HTTPError as exc:
        # A proxy may answer an expired sign-in with 401 or 403 (a page, nothing, its
        # own words). Only GitLab's own JSON is GitLab saying "this token is no
        # longer accepted"; a caller that drops an account on a 401 depends on it.
        if behind:
            answer = exc.read(64 * 1024)
            if ee_via.is_page(answer) or (exc.code in (401, 403) and not ee_via.is_forge_refusal(answer)):
                raise SetupError(502, ee_via.SIGN_IN_CODE, ee_via.expired(behind)) from None
        raise
    if behind and ee_via.is_page(body):
        raise SetupError(502, ee_via.SIGN_IN_CODE, ee_via.expired(behind))
    if behind:
        ee_via.note_answer(behind)
    return status, answered, body


def _get_json(host: str, url: str, headers: dict[str, str]) -> tuple[dict[str, Any], dict[str, str]]:
    try:
        _status_code, resp_headers, body = _http_get(url, headers)
    except urllib.error.HTTPError as exc:
        # Only the status: a response body is not echoed.
        code = "credential_rejected" if exc.code in (401, 403) else "forge_error"
        raise SetupError(400 if code == "credential_rejected" else 502, code, f"{host} answered HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise SetupError(502, "forge_error", f"cannot reach {host} ({type(exc).__name__})") from None
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise SetupError(502, "forge_error", f"{host} did not answer with JSON") from None
    return (data if isinstance(data, dict) else {}), resp_headers


def _iso(epoch: float | None) -> str | None:
    if epoch is None:
        return None
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds")


def _forge_host_allowed(forge: dict[str, Any]) -> str:
    host = str(forge.get("host") or "")
    if forge.get("kind") == "github":
        if host != GITHUB_HOST:
            raise SetupError(400, "forge_unsupported", f"GitHub forges are on {GITHUB_HOST} only in v0.1")
        return host
    from . import gitlab_client

    if host != "gitlab.com" and host not in gitlab_client.allowed_hosts():
        raise SetupError(
            400, "forge_unsupported", f"{host} is not gitlab.com and not in the dashboard.gitlab_hosts allowlist"
        )
    return host


def allow_host(body: dict[str, Any]) -> dict[str, Any]:
    """``POST /forges/allow-host``: see ``ee_allow_host`` (imported late: it imports this module)."""
    from . import ee_allow_host

    return ee_allow_host.allow_host(body)


def _hosts_using(roles: dict[str, Any], ref: str) -> set[str]:
    """Forge hosts whose forge or bindings name *ref* for a role or a crew."""
    forges = roles["forges"]
    hosts = {str(f.get("host")) for f in forges.values()
             if ref in (f.get("roles") or {}).values() or f.get("fallback") == ref}
    for b in roles["bindings"].values():
        if ref in (b.get("roles") or {}).values() or ref in (b.get("crews") or {}).values():
            hosts.add(str((forges.get(b.get("forge")) or {}).get("host")))
    return hosts


def _named(entry: dict[str, Any]) -> set[str]:
    """The credential references a forge or binding entry names."""
    refs = set((entry.get("roles") or {}).values()) | set((entry.get("crews") or {}).values())
    return refs | ({entry["fallback"]} if entry.get("fallback") not in (None, "none") else set())


def _check_refs_host(roles: dict[str, Any], refs: set[str], host: str) -> None:
    """Refuse to name, for *host*, a reference the store uses on another host."""
    for ref in sorted(refs):
        other = _hosts_using(roles, ref) - {host}
        if other:
            raise SetupError(
                400, "credential_not_for_forge",
                f"{ref} is an account on {', '.join(sorted(other))}, and tokens from one address do not work on "
                f"another: add the accounts for {host} with their own tokens",
            )


def _check_refs_sendable(roles: dict[str, Any], refs: set[str], host: str) -> None:
    """Refuse to name, for *host*, an account whose token may not go there: one
    held to another host, one with no hold on a host that was allowed from the
    setup page (``ee_creds.sendable``), a GitHub App's private key, a Redmine key.
    Checks only, so a refused or dry-run change records nothing. A reference that
    gives no token yet (not stored, a locked keychain) is judged on its first use."""
    for ref in sorted(refs):
        _not_a_forge_token(ref, roles)
        try:
            ee_creds.sendable(ref, host)
        except ee_creds.CredentialError as exc:
            if exc.code == "credential_not_for_forge":
                raise SetupError(400, exc.code, exc.message) from None


def check_forge_tokens(roles: dict[str, Any], fid: str, forge: dict[str, Any]) -> None:
    """Before forge *fid* is written (here and in reconcile): its tokens stay on
    their host. A forge that has accounts does not change its host, and a forge
    does not name an account of another host. Otherwise whoever can write a forge
    could send the stored tokens to a host of their choice. ``ee_creds.token`` holds
    each token to its host as well; this is the early, readable answer."""
    host, old = forge["host"], roles["forges"].get(fid)
    if old is not None and old.get("host") != host:
        named = _named(old).union(*(_named(b) for b in roles["bindings"].values() if b.get("forge") == fid))
        if named:
            raise SetupError(
                400, "credential_not_for_forge",
                f"forge {fid} has the accounts of {old.get('host')}, and tokens from one address do not work on "
                f"another: add a new forge for {host} and add its accounts there",
            )
    _check_refs_host(roles, _named(forge), host)


def _not_a_forge_token(ref: str, roles: dict[str, Any]) -> None:
    """Refuse a secret that is no forge account at all: a GitHub App's private key, a Redmine key."""
    if any(s.get("kind") == "github-app" and s.get("private_key") == ref for s in roles["credentials"].values()):
        raise SetupError(400, "credential_not_for_forge", f"{ref} is a GitHub App's private key; verify the App instead")
    from . import redmine_tracker

    if any(ref in (t.get("keys") or {}).values() for t in redmine_tracker.load_bindings().values()):
        raise SetupError(400, "credential_not_for_forge", f"{ref} is a Redmine key")


def _check_sendable(ref: str, roles: dict[str, Any], host: str) -> None:
    """Refuse to send *ref*'s secret to *host* when it belongs elsewhere: a GitHub
    App's private key, a Redmine key, or a token the store uses on other hosts."""
    _not_a_forge_token(ref, roles)
    hosts = _hosts_using(roles, ref)
    if hosts and host not in hosts:
        raise SetupError(400, "credential_not_for_forge", f"{ref} is used on {', '.join(sorted(hosts))}, not {host}")


def verify_credential(ref: str, body: dict[str, Any]) -> dict[str, Any]:
    """Who *ref* is on the forge named in the body: login, token kind, expiry.
    The outcome, good or bad, is kept as the account's last check
    (``ee_account_record``), with what was read about it."""
    _check_id(ref, "ref")
    _only(body, ("forge",))
    roles = _load()
    spec = roles["credentials"].get(ref)
    if spec is None:
        raise SetupError(404, "credential_not_found", f"no credential reference {ref}")
    fid = body.get("forge")
    forge = roles["forges"].get(fid) if isinstance(fid, str) else None
    if forge is None:
        raise SetupError(404, "forge_not_found", "forge must name a forge in GET /forges")
    host = _forge_host_allowed(forge)
    if spec.get("kind") == "github-app" and forge.get("kind") != "github":
        raise SetupError(400, "forge_unsupported", f"{ref} is a GitHub App; {fid} is not a GitHub forge")
    _check_sendable(ref, roles, host)
    generation = ee_account_record.generation(ref)  # before the secret is read
    try:
        out, facts = _read_account(ref, fid, spec, forge, host)
    except (SetupError, ee_creds.CredentialError) as exc:
        code = exc.code if isinstance(exc, SetupError) else _code(exc)
        if code != "credential_not_for_forge":  # the wrong address was asked: says nothing about the account
            _record_check(ref, host, ok=False, code=code, generation=generation)
        raise
    _record_check(ref, host, ok=True, facts=facts, generation=generation)
    return out


def _read_account(ref: str, fid: str, spec: dict[str, Any], forge: dict[str, Any],
                  host: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(verify's answer, what is kept about the account: the answer's facts plus
    scope, scoped_to, scopes, access)``. A code host that sends the token back in
    one of its answers gets that text dropped from both."""
    tok = ee_creds.token(ref, for_host=host)
    out: dict[str, Any] = {"ref": ref, "forge": fid}
    more: dict[str, Any] = {}
    if forge.get("kind") == "gitlab":
        api = ee_via.api_base(host)
        headers = {"PRIVATE-TOKEN": tok.value}
        user, _ = _get_json(host, f"{api}/user", headers)
        own: dict[str, Any] = {}
        with contextlib.suppress(SetupError):
            # Answers for group and project access tokens too (see _token_expiry).
            own, _ = _get_json(host, f"{api}/personal_access_tokens/self", headers)
        expires = own.get("expires_at")
        out.update(login=user.get("username"), name=user.get("name"), kind=_gitlab_token_kind(user),
                   expires_at=expires if isinstance(expires, str) and expires else None)
        scope = _gitlab_token_scope(host, headers, user, out["kind"])
        if isinstance(own.get("scopes"), list):
            more["scopes"] = [s for s in own["scopes"] if isinstance(s, str)]
        more["access"] = _gitlab_bot_access(host, headers, user)
    elif spec.get("kind") == "github-app":
        try:
            app, _ = _get_json(host, f"{ee_creds.GITHUB_API}/app",
                               ee_creds.github_headers(ee_creds.github_app_jwt(ref)))
        except SetupError as exc:
            if exc.code == "credential_rejected":
                raise SetupError(400, "app_refused", f"{ref}: {exc.message}") from None
            raise
        slug = app.get("slug")
        # An installation token lasts an hour and is issued again on use: it never needs renewing.
        out.update(login=f"{slug}[bot]" if slug else None, name=app.get("name"), kind="github-app",
                   expires_at=_iso(tok.expires_at))
        scope = {"scope": "app"}
        owner = app.get("owner") if isinstance(app.get("owner"), dict) else {}
        more["scoped_to"] = owner.get("login")  # the account the App belongs to
    else:
        user, headers = _get_json(host, f"{ee_creds.GITHUB_API}/user", {"Authorization": f"Bearer {tok.value}"})
        out.update(
            login=user.get("login"), name=user.get("name"), kind="pat",
            expires_at=headers.get("github-authentication-token-expiration"),
        )
        # A fine-grained token is limited to chosen repositories, which it cannot list.
        scope = {"scope": "unknown" if tok.value.startswith("github_pat_") else "user"}
        if "x-oauth-scopes" in headers:  # a classic token; a fine-grained one has no such header
            more["scopes"] = [s.strip() for s in headers["x-oauth-scopes"].split(",") if s.strip()]
    for name, value in out.items():
        if name not in ("ref", "forge") and isinstance(value, str) and tok.value in value:
            out[name] = None
    scope = {k: v for k, v in scope.items() if tok.value not in json.dumps(v)}
    _remember_scope(ref, spec, host, {"login": out.get("login"), "kind": out.get("kind"), **scope})
    facts = {k: v for k, v in {**out, **scope, **more}.items() if tok.value not in json.dumps(v)}
    return out, facts


def _record_check(ref: str, host: str, *, ok: bool, code: str | None = None,
                  facts: dict[str, Any] | None = None, generation: int | None = None) -> None:
    """Keep the check for the Accounts page. Best effort: verify's answer stands."""
    try:
        ee_account_record.record_check(ref, host=host, ok=ok, code=code, facts=facts, generation=generation)
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: could not record the check of %s", ref, exc_info=True)


#: GitLab's access levels by name, as its pages show them.
GITLAB_ACCESS = {10: "Guest", 15: "Planner", 20: "Reporter", 30: "Developer", 40: "Maintainer", 50: "Owner"}


def _gitlab_bot_access(host: str, headers: dict[str, str], user: dict[str, Any]) -> str | None:
    """The role a group or project access token has where it belongs: its bot user
    is a direct member there. ``None`` for a person's token (their role differs by
    project) and when it cannot be read."""
    m = re.match(r"^(group|project)_(\d+)_bot", str(user.get("username") or "")) if user.get("bot") else None
    uid = user.get("id")
    if not m or isinstance(uid, bool) or not isinstance(uid, int):
        return None
    try:
        member, _ = _get_json(host, f"{ee_via.api_base(host)}/{m.group(1)}s/{m.group(2)}/members/{uid}", headers)
    except SetupError:
        return None
    level = member.get("access_level")
    return GITLAB_ACCESS.get(level) if isinstance(level, int) and not isinstance(level, bool) else None


def _gitlab_token_scope(host: str, headers: dict[str, str], user: dict[str, Any], kind: str) -> dict[str, Any]:
    """What a GitLab token is limited to: ``user`` for a person's token (as far as
    that person's memberships go), ``group`` or ``project`` with its full path for
    an access token, read from the bot's name (``group_<id>_bot_…``) and ``GET
    groups/<id>`` or ``projects/<id>`` with the token itself. ``unknown`` when
    that cannot be read: never a guess."""
    if kind == "pat":
        return {"scope": "user"}
    m = re.match(r"^(group|project)_(\d+)_bot", str(user.get("username") or ""))
    if not m:
        return {"scope": "unknown"}
    what, field = ("groups", "full_path") if m.group(1) == "group" else ("projects", "path_with_namespace")
    try:
        data, _ = _get_json(host, f"{ee_via.api_base(host)}/{what}/{m.group(2)}", headers)
    except SetupError:
        return {"scope": "unknown"}
    path = data.get(field)
    if not isinstance(path, str) or not path:
        return {"scope": "unknown"}
    return {"scope": m.group(1), "scoped_to": path}


def _remember_scope(ref: str, spec: dict[str, Any], host: str, info: dict[str, Any]) -> None:
    """Keep what verify read about *ref* for the connect preview. Best effort."""
    try:
        from . import ee_connect

        ee_connect.remember_scope(ref, spec, host, info)
    except Exception:  # noqa: BLE001 - verify's answer stands
        logger.warning("issue-radar-ee: could not record the scope of %s", ref, exc_info=True)


def _gitlab_token_kind(user: dict[str, Any]) -> str:
    """``pat`` for a person's token; a group or project access token signs in as a
    bot user named ``group_<id>_bot_…`` or ``project_<id>_bot_…``."""
    if not user.get("bot"):
        return "pat"
    return "group-token" if str(user.get("username") or "").startswith("group_") else "project-token"


def _token_expiry(tok: ee_creds.Token, forge: dict[str, Any], host: str) -> str | None:
    """When the token expires, as the forge says it: GitLab ``GET
    /personal_access_tokens/self`` (answers for group and project access tokens
    too), GitHub the ``github-authentication-token-expiration`` header of ``GET
    /user`` (absent for a token without expiry). Raises :class:`SetupError`."""
    if forge.get("kind") == "gitlab":
        info, _ = _get_json(host, f"{ee_via.api_base(host)}/personal_access_tokens/self", {"PRIVATE-TOKEN": tok.value})
        expires = info.get("expires_at")
    else:
        _user, headers = _get_json(host, f"{ee_creds.GITHUB_API}/user", {"Authorization": f"Bearer {tok.value}"})
        expires = headers.get("github-authentication-token-expiration")
    # A date, never the token sent back as one (it would be kept and shown).
    return expires if isinstance(expires, str) and expires and tok.value not in expires else None


def _now() -> float:
    return time.time()


def _expiry_epoch(value: Any) -> float | None:
    """``2026-12-01`` (GitLab: the token stops working at 00:00 UTC that day) or
    ``2026-12-01 10:00:00 UTC`` (GitHub) as epoch seconds; ``None`` if unreadable."""
    text = str(value or "").strip().replace(" UTC", "+00:00")
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        try:
            when = datetime.strptime(text, "%Y-%m-%d %H:%M:%S %z")
        except ValueError:
            return None
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp()


def expiry_state(expires_at: Any) -> tuple[str, int | None]:
    """``("expired" | "expiring" | "ok" | "unknown", whole days left)``;
    ``expiring`` is within :data:`EXPIRY_WARN_DAYS`."""
    epoch = _expiry_epoch(expires_at) if expires_at else None
    if epoch is None:
        return "unknown", None
    left = epoch - _now()
    days = int(left // 86400)
    if left <= 0:
        return "expired", days
    return ("expiring" if left < EXPIRY_WARN_DAYS * 86400 else "ok"), days


def _expiry_note(who: str, expires_at: Any, state: str, days: int | None) -> str:
    if state == "expired":
        return f"{who}: the token expired on {expires_at}"
    left = "less than a day left" if not days else f"{days} days left"
    return f"{who}: the token expires on {expires_at} ({left})"


# ------------------------------------------------------------------ forges


def list_forges() -> dict[str, Any]:
    return {"forges": _load()["forges"]}


def forge_from_body(fid: str, body: dict[str, Any]) -> dict[str, Any]:
    """The checked ``roles.json`` forge entry for a ``PUT /forges/{id}`` body
    (reconcile uses it too, so the page and the config validate one way)."""
    _check_id(fid, "forge id")
    _only(body, ("kind", "host", "roles", "fallback", "via", "git_ssh"))
    kind = body.get("kind")
    if kind not in FORGE_KINDS:
        raise SetupError(400, "forge_unsupported", f"kind must be one of {', '.join(FORGE_KINDS)}")
    host = body.get("host", GITHUB_HOST if kind == "github" else None)
    if not isinstance(host, str) or not host:
        raise SetupError(400, "bad_request", "host is required")
    if VALUE_SHAPED.search(host):
        raise SetupError(400, "config_invalid", "host looks like a secret value")
    host = host.strip().lower().rstrip(".")
    forge = {
        "kind": kind,
        "host": host,
        "roles": _ref_map(body.get("roles"), "roles", lambda r: r in ROLE_NAMES),
        "fallback": body.get("fallback", "none"),
    }
    if not isinstance(forge["fallback"], str) or not (
        forge["fallback"] == "none" or ee_creds.REF_RE.match(forge["fallback"])
    ):
        raise SetupError(400, "bad_request", "fallback must be 'none' or a credential reference")
    _forge_host_allowed(forge)
    if body.get("via") is not None:
        # The local sign-in proxy of a GitLab behind single sign-on (ee_via): the
        # roles' tokens are sent there, so it is loopback only.
        if kind != "gitlab":
            raise SetupError(400, "config_invalid", "via is for a GitLab forge only")
        try:
            forge["via"] = ee_via.check(body["via"])
        except ValueError as exc:
            raise SetupError(400, "config_invalid", str(exc)) from None
    if body.get("git_ssh") is not None:
        # A GitLab that takes git over SSH only (ee_git_ssh): where its git goes.
        if kind != "gitlab":
            raise SetupError(400, "config_invalid", "git_ssh is for a GitLab forge only")
        try:
            forge["git_ssh"] = ee_git_ssh.check(body["git_ssh"])
        except ValueError as exc:
            raise SetupError(400, "config_invalid", str(exc)) from None
    return forge


def write_switches_for_forge_merger(roles: dict[str, Any], fid: str, forge: dict[str, Any]) -> None:
    """A code host that gains a merger account never starts merging. Call it in
    the change that writes *forge* as forge *fid*, BEFORE the forge is set.

    On GitLab the old sweep takes a repository as soon as it has a merger account
    and named people. So when *forge* names a merger the code host did not have
    (or another one), every repository of that host without a merger of its own
    whose merging switch was never written gets it written down as it is now: on
    only when it had a merger account and its settings merge. Whatever route
    gives the code host its merger (``PUT /forges/{id}``, ``ee-config apply``)
    calls this; ``POST /accounts/create`` does the same in its own write."""
    was = (roles["forges"].get(fid) or {}).get("roles") or {}
    new, new_auto = ((forge.get("roles") or {}).get(r) for r in (identity.MERGER, identity.AUTOMATION))
    old, old_auto = was.get(identity.MERGER), was.get(identity.AUTOMATION)
    # A merger that is also the automation account merges nothing (the sweep and the
    # merger step skip it), so a code host also "gains" its merger when automation
    # gets another account and the merger keeps its own.
    had = bool(old) and old != old_auto
    if not new or new == new_auto or (new == old and had):
        return
    todo = [bid for bid, entry in roles["bindings"].items()
            if entry.get("forge") == fid and not (entry.get("roles") or {}).get(identity.MERGER)
            and entry.get("merger_off") is None]
    if not todo:
        return
    from . import ee_repo_state, ee_steps  # they import this module

    steps = ee_repo_state._steps() if had else {}  # with no merger before, nothing merged: no need to read it
    if steps is None:
        # Whether a repository merges now cannot be told, so its switch cannot be written down as it is.
        raise SetupError(409, "config_invalid", f"{ee_steps.steps_path().name} cannot be read; fix it first")
    for bid in todo:
        roles["bindings"][bid]["merger_off"] = not (had and ee_repo_state.merging_on(roles, steps, bid))


def put_forge(fid: str, body: dict[str, Any]) -> dict[str, Any]:
    forge = forge_from_body(fid, body)

    def change(roles: dict[str, Any]) -> None:
        check_forge_tokens(roles, fid, forge)
        _check_refs_sendable(roles, _named(forge), forge["host"])
        write_switches_for_forge_merger(roles, fid, forge)
        old = roles["forges"].get(fid) or {}
        if "via" not in body and old.get("via") is not None and old.get("host") == forge["host"]:
            # The setup page does not know `via` and sends a forge without it: saving
            # the roles there must not take the forge off its local sign-in proxy.
            # `"via": null` removes it; ee-config apply writes what the file says.
            forge["via"] = old["via"]
        if "git_ssh" not in body and old.get("git_ssh") is not None and old.get("host") == forge["host"]:
            forge["git_ssh"] = old["git_ssh"]  # as `via`: the page has no field for it
        if forge.get("via") is not None:
            others = {**roles, "forges": {k: v for k, v in roles["forges"].items() if k != fid}}
            other = ee_via.shared_with(forge["via"], forge["host"], others)
            if other:
                raise SetupError(400, "config_invalid", f"via is already the local sign-in proxy of {other}")
        roles["forges"][fid] = forge

    _mutate(change)
    return {"id": fid, **forge}


# ---------------------------------------------------------------- bindings


def _repo_key(forge: dict[str, Any], project: str) -> provider.RepoKey:
    from .errors import RepoUrlError

    if not isinstance(project, str) or not project or project.startswith("/") or "//" in project:
        raise SetupError(400, "bad_request", "project must be a path such as group/name")
    if VALUE_SHAPED.search(project):
        raise SetupError(400, "config_invalid", "project looks like a secret value")
    try:
        return provider.parse_repo_url(f"https://{forge['host']}/{project}")
    except RepoUrlError as exc:
        raise SetupError(400, "bad_request", str(exc)) from None


def list_bindings() -> dict[str, Any]:
    roles = _load()
    out = []
    for bid, binding in sorted(roles["bindings"].items()):
        forge = roles["forges"].get(binding.get("forge")) or {}
        connected = False
        with contextlib.suppress(Exception):
            key = _repo_key(forge, str(binding.get("project") or ""))
            connected = store.is_repo_connected(key.owner, key.repo, provider=key.provider, host=key.host)
        out.append({"id": bid, **binding, "humans": list(binding.get("humans") or []), "connected": connected})
    return {"bindings": out}


#: The people whose approval the built-in merger counts (``humans``, T22): forge
#: logins, never a bot (``[bot]``, ``project_N_bot``/``group_N_bot``).
# ASCII only and \Z: no look-alike letter that IGNORECASE would let through (a dotless i), no trailing newline.
HUMAN_LOGIN_RE = re.compile(r"^(?!(?:project|group)_\d+_bot)[A-Za-z0-9][A-Za-z0-9_.-]{0,254}\Z",
                            re.IGNORECASE | re.ASCII)
MAX_HUMANS = 100


def merger_people_problems(roles: dict[str, Any], last_error: Any = None) -> list[dict[str, str]]:
    """``merger_no_humans`` for each binding whose built-in merger (the step, or
    the old sweep) runs on this gateway and would count nobody: no ``humans`` on the
    binding, and the old sweep (no rule file) or a step whose last run found no
    ``merge.approvers`` either (*last_error*: ``(binding) -> error code``)."""
    from . import ee_gateway, ee_steps

    out: list[dict[str, str]] = []
    try:
        steps = ee_steps.load_steps()
    except Exception:  # noqa: BLE001 - an unreadable steps.json is reported elsewhere
        return out
    for bid, binding in sorted((roles.get("bindings") or {}).items()):
        if binding.get("humans") or not ee_gateway.step_runs(bid, "merger"):
            continue
        forge = (roles.get("forges") or {}).get(binding.get("forge")) or {}
        step = (steps.get(bid) or {}).get("merger")
        if step is None:
            legacy = forge.get("kind") == "gitlab" and bool((binding.get("roles") or {}).get(identity.MERGER)
                                                          or (forge.get("roles") or {}).get(identity.MERGER))
            if not legacy:
                continue
        elif step.get("kind") != "builtin" or (last_error is not None and last_error(bid) != "no_approvers"):
            continue
        out.append({"code": "merger_no_humans", "role": identity.MERGER, "binding": bid,
                    "detail": f"{bid}: the built-in merger counts nobody's approval: add humans: [<login>, ...] "
                              "to the binding in the ee-config file (or merge.approvers to its rule file)"})
    return out


def _last_merger_error(bid: str) -> Any:
    from . import ee_steps

    try:
        runs = ee_steps.read_runs(bid, "merger", limit=1)
    except Exception:  # noqa: BLE001
        return None
    return runs[0].get("error") if runs else None


def _binding_from_body(body: dict[str, Any]) -> dict[str, Any]:
    _only(body, ("forge", "project", "roles", "crews", "authors", "tracker", "humans"))
    tracker = body.get("tracker")
    if tracker is not None and tracker != {"kind": "forge"}:
        raise SetupError(
            400, "tracker_unsupported", "this route sets tracker {kind: forge} only; Redmine stays in trackers.json"
        )
    authors = body.get("authors") or {}
    if not isinstance(authors, dict) or not all(
        isinstance(k, str)
        and CREW_ID_RE.match(k)
        and isinstance(v, dict)
        and set(v) <= {"name", "email"}
        and all(isinstance(x, str) and 0 < len(x) <= 200 and "\n" not in x for x in v.values())
        for k, v in authors.items()
    ):
        raise SetupError(400, "bad_request", "authors must map crew ids to {name, email}")
    humans = body.get("humans")
    if humans is not None and not (
        isinstance(humans, list) and len(humans) <= MAX_HUMANS
        and all(isinstance(h, str) and HUMAN_LOGIN_RE.match(h) for h in humans)
    ):
        raise SetupError(400, "bad_request", f"humans must be a list of at most {MAX_HUMANS} forge logins (no bots)")
    if not isinstance(body.get("forge"), str):
        raise SetupError(400, "bad_request", "forge is required")
    return {
        "forge": body["forge"],
        "project": body.get("project"),
        "roles": _ref_map(body.get("roles"), "roles", lambda r: r in ROLE_NAMES),
        "crews": _ref_map(body.get("crews"), "crews", lambda c: bool(CREW_ID_RE.match(c))),
        "authors": authors,
        **({"humans": sorted(set(humans), key=str.casefold)} if humans is not None else {}),
    }


def put_binding(bid: str, body: dict[str, Any], *, merger_off: bool = False,
                triager_off: bool = False) -> dict[str, Any]:
    """Connect the repository (the ``POST /connect`` service, under the request's
    role) and write the binding into ``roles.json``. The binding is checked before
    the repository is connected, so a refused binding connects nothing.
    A new binding starts with merging and triage switched off (#568, on any gateway):
    they go on in its Merging and triage block (``PUT /bindings/{id}/merger`` and
    ``/triager``) once its rows have accounts of their own.
    *merger_off* and *triager_off* (``ee-config apply`` only, never a request body)
    write an existing binding with merging or triage switched off in the same save.

    shortcut: a concurrent change to ``roles.json`` between the check and the save
    can still refuse the save after the connect; the repository then stays
    connected without a binding (harmless: no crew resolves to it); repeat the PUT."""
    _check_id(bid, "binding id")
    binding = _binding_from_body(body)
    forge = _load()["forges"].get(binding["forge"])
    if forge is None:
        raise SetupError(404, "forge_not_found", "forge must name a forge in GET /forges")
    _forge_host_allowed(forge)
    key = _repo_key(forge, binding["project"])
    binding["project"] = f"{key.owner}/{key.repo}"

    sent_humans = "humans" in binding

    def change(roles: dict[str, Any]) -> None:
        # The same rule as for a forge: a binding names no account of another host.
        host = str((roles["forges"].get(binding["forge"]) or {}).get("host"))
        _check_refs_host(roles, _named(binding), host)
        _check_refs_sendable(roles, _named(binding), host)
        # Read under the lock, from the store being saved: a body without humans
        # (the setup page's binding form, a crew token save) keeps the people who
        # approve, and no body changes whether merging or triage is switched off
        # (PUT /bindings/{id}/merger and /triager do, #496).
        old = roles["bindings"].get(bid)
        kept = ("merger_off", "triager_off", "created_at")
        for name in kept if sent_humans else (*kept, "humans"):
            binding.pop(name, None)
            if old and name in old:
                binding[name] = old[name]
        if old is None:
            # When the repository got its accounts (GET /repos/state, "connected_at").
            binding["created_at"] = _iso(_now())
            # #568: a new repository merges and triages nowhere until a person turns
            # each on in its Merging and triage block, whatever the gateway.
            binding["merger_off"] = True
            binding["triager_off"] = True
        if merger_off:
            binding["merger_off"] = True
        if triager_off:
            binding["triager_off"] = True
        roles["bindings"][bid] = binding
        return roles

    candidate = _mutate(change, dry_run=True)
    if sent_humans and binding.get("humans"):
        # An app account is never counted as a person, whatever route or config
        # file names it: the refusal of PUT /bindings/{id}/approvers, made on the
        # store as it would be saved, before anything is connected or written.
        from . import ee_repo_state

        ee_repo_state.refuse_app_accounts(candidate, bid, binding["humans"])
    connect_read(key, bid)
    _mutate(change)
    return {"id": bid, **binding, "connected": True}


def connect_read(key: provider.RepoKey, bid: str) -> None:
    """Read the repository under the request's role and add it to the connected
    repositories. A refusal is a :class:`SetupError` that names its cause."""
    client = provider.client_for(key)
    with _connect_role(key.host, bid):
        try:
            summary = client.verify_repo_access(key.owner, key.repo, **provider.call_kwargs(key))
        except ProviderCliError as exc:
            raise _connect_failure(exc, key) from None
    store.add_connected_repo(
        key.owner, key.repo, permissions=summary.get("permissions"), provider=key.provider, host=key.host
    )


def _connect_failure(exc: ProviderCliError, key: provider.RepoKey, *, ask_missing: bool = True) -> SetupError:
    """Why the connect read of *key* failed, as the code the page explains:

    * ``credential_rejected``: the code host refused the token (401, 403, or the
      CLI has no sign-in for the host);
    * ``repo_not_found``: 404 and the account would see the repository if it
      existed (GitLab: it is in the account's own namespace, or the account is a
      member of the group);
    * ``repo_not_visible``: any other 404. The code hosts answer 404 both for a
      repository that does not exist and for one the account may not see;
    * ``forge_error``: the rest (network, timeout, 5xx, rate limit, no CLI).

    Called under the role that made the read. *ask_missing* False (the connect
    preview, #679): a 404 is ``repo_not_visible`` without the read that tells it
    from ``repo_not_found``."""
    project = f"{key.owner}/{key.repo}"
    text = str(exc)[:300]
    refused = re.search(r"refused for role \S+ (credential_[a-z_]+)", text.replace(":", ""))
    if refused:
        # The broker could not give the role its token (unreadable, not carried, ...).
        return SetupError(400, refused.group(1), f"cannot read {project} on {key.host}: {text}")
    if re.search(r"rate limit|too many requests|HTTP 429\b", text, re.IGNORECASE):
        # GitHub answers a spent rate limit with 403: the token is fine, try later.
        return SetupError(502, "forge_error", f"cannot read {project} on {key.host}: {text}")
    not_signed_in = isinstance(exc, ProviderSetupError) and exc.reason == "not_authenticated"
    from . import ee_glab_probe

    if isinstance(exc, ProviderSetupError) and exc.reason == ee_glab_probe.REASON:
        return SetupError(502, ee_glab_probe.REASON, f"cannot read {project} on {key.host}: {text}")
    # The status as the CLIs print it ("HTTP 401", "401 Unauthorized"), not a bare
    # number: the text also quotes the project path, which may hold one.
    if not_signed_in or isinstance(exc, ProviderPermissionError) or re.search(
            r"HTTP 40[13]\b|\b401 Unauthorized|\b403 Forbidden", text, re.IGNORECASE):
        return SetupError(400, "credential_rejected", f"{key.host} refused the credential reading {project}: {text}")
    if isinstance(exc, ProviderNotFoundError) or re.search(
            r"HTTP 404\b|\b404 [a-z ]*not found|could not resolve to a repository", text, re.IGNORECASE):
        # A glab that dropped the role's token also gets 404 for a private project (#25).
        note = ee_glab_probe.dropped_token_note(key.host) if key.provider == provider.GITLAB else None
        if note:
            return SetupError(502, ee_glab_probe.REASON, f"cannot read {project} on {key.host}: {note}")
        missing, login = _surely_missing(key) if ask_missing else (False, None)
        who = f" as {login}" if login else ""
        if missing:
            return SetupError(404, "repo_not_found", f"there is no repository {project} on {key.host} (read{who}): {text}")
        return SetupError(404, "repo_not_visible", f"cannot see {project} on {key.host}{who}: {text}")
    return SetupError(502, "forge_error", f"cannot read {project} on {key.host}: {text}")


def _surely_missing(key: provider.RepoKey) -> tuple[bool, str | None]:
    """After a 404 for *key*: ``(the acting account would see it if it existed,
    its login)``. True on GitLab for the account's own namespace and for a group
    the account is a member of (Guest or more: members see every project of the
    group). Anything else, or an unreadable answer, is False: not known.

    shortcut: on GitHub it is never known. A token limited to chosen
    repositories gets 404 for the account's own private repository, and an
    organization member does not necessarily see its private repositories; upgrade
    when GitHub offers a read that tells the two apart."""
    login: str | None = None
    try:
        if key.provider == provider.GITLAB:
            from . import gitlab_client as gl

            user = gl._obj(gl._glab_api("user", host=key.host))
            login = str(user.get("username") or "") or None
            if login and key.owner.casefold() == login.casefold():
                return True, login
            member = gl._obj(gl._glab_api(f"groups/{gl.group_path(key.owner)}/members/all/{int(user['id'])}",
                                          host=key.host))
            return int(member.get("access_level") or 0) >= 10, login
        from . import github_client as gh

        return False, gh.get_current_login()
    except Exception:  # noqa: BLE001 - not known: the caller answers repo_not_visible
        return False, login


def _connect_role(host: str, bid: str) -> Any:
    """The role the connect read runs as: the request's, except a person whose
    token an ee-config bundle left out (T19). Their calls are refused on this
    gateway, so the read runs as the app's automation account instead."""
    role = identity.current_role()
    if role == identity.OPERATOR:
        try:
            ref = identity.credential_for(host, role, None)
        except ee_creds.CredentialError:
            ref = None
        if ref and (_load()["credentials"].get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED:
            return identity.acting_as(identity.AUTOMATION, bid)
    return contextlib.nullcontext()


def delete_binding(bid: str) -> dict[str, Any]:
    """Remove the binding from ``roles.json``. The repository stays connected
    (``DELETE /repos`` disconnects it). A binding that still maps crews is kept:
    its crews would lose their credential."""
    _check_id(bid, "binding id")

    def change(roles: dict[str, Any]) -> None:
        binding = roles["bindings"].get(bid)
        if binding is None:
            raise SetupError(404, "binding_not_found", f"no binding {bid}")
        if binding.get("crews"):
            raise SetupError(409, "binding_in_use", f"binding {bid} still maps crews; PUT it with crews {{}} first")
        del roles["bindings"][bid]  # #568: one made again starts off, as every new binding

    _mutate(change)
    with contextlib.suppress(Exception):  # its stored access check: a binding made again under this id starts unchecked
        from . import ee_repo_state

        ee_repo_state._verify_path(bid).unlink()
    try:  # its pass of GitHub Apps, with the keys of Apps that never became an account
        from . import ee_github_return

        ee_github_return.drop_binding(bid)
    except Exception as exc:  # noqa: BLE001 - the binding is deleted; the type only (keys are handled here)
        logger.error("issue-radar-ee: the GitHub App pass of %s was not cleaned up (%s)", bid, type(exc).__name__)
    return {"id": bid, "deleted": True}


def _gitlab_facts(host: str, owner: str, repo: str, *, merger: bool, push: bool = False) -> dict[str, Any]:
    """Login and project access of the acting role (``identity.acting_as``).
    *merger*: also ``can_merge`` into the default branch; *push*: also
    ``can_push_default`` (T21, for automation)."""
    from . import gitlab_client as gl
    from . import gitlab_transport

    user = gl._obj(gl._glab_api("user", host=host))
    pp = gl.project_path(owner, repo)
    details = gl._obj(gl._glab_api(f"projects/{pp}", host=host))
    level = gl._access_level(details)
    # A group or project access token's bot is a member like a person: its level
    # comes from the same permissions object (group_access for a group token).
    out: dict[str, Any] = {"login": user.get("username"), "name": user.get("name"), "access_level": level}
    if not (merger or push):
        return out
    keys = (["can_merge"] if merger else []) + (["can_push_default"] if push else [])
    branch = details.get("default_branch")
    if not branch:
        out.update(dict.fromkeys(keys, "unverified"))
        return out
    try:
        pb = gl._obj(gl._glab_api(f"projects/{pp}/protected_branches/{quote(str(branch), safe='')}", host=host))
    except ProviderCliError as exc:
        if gitlab_transport.is_not_found(str(exc)):
            out["branch_protected"] = False
            out.update(dict.fromkeys(keys, level >= 30))
        else:
            out.update(dict.fromkeys(keys, "unverified"))
        return out
    uid = user.get("id")

    def allowed(field: str) -> tuple[bool, bool]:
        """(this account is allowed, an entry names a group, which is not read)."""
        ok = group = False
        for entry in pb.get(field) or []:
            if not isinstance(entry, dict):
                continue
            if entry.get("user_id") is not None:
                ok = ok or entry.get("user_id") == uid
            elif entry.get("group_id") is None:
                with contextlib.suppress(TypeError, ValueError):
                    need = int(entry.get("access_level") or 0)
                    ok = ok or (need > 0 and level >= need)
            else:
                group = True
        return ok, group

    out["branch_protected"] = True
    if merger:
        out["can_merge"] = allowed("merge_access_levels")[0] if level >= 30 else False
    if push:
        ok, group = allowed("push_access_levels")
        out["can_push_default"] = False if level < 30 else (True if ok else ("unverified" if group else False))
    return out


_GH_LEVELS = (("admin", 50), ("maintain", 40), ("push", 30), ("triage", 20), ("pull", 10))


#: The GitHub App permission that gives each access level, highest first, under
#: the name the installation token answer uses: Administration (of the repository
#: or of the organization, whose rulesets cover it) changes branch rules, Contents
#: pushes and merges, Issues labels.
_GH_APP_LEVELS = (("administration", 50), ("organization_administration", 50), ("contents", 30), ("issues", 20))
#: The same permissions as the App's settings page names them.
_GH_APP_NAMES = {"administration": "Administration: write",
                 "organization_administration": "Organization Administration: write",
                 "contents": "Contents: write", "issues": "Issues: write"}


def _app_writes(permissions: dict[str, str], name: str) -> bool:
    return permissions.get(name) in ("write", "admin")


def _app_has(permissions: dict[str, str], name: str, access: str) -> bool:
    """Whether an App's *permissions* give at least *access* (read or write) to *name*."""
    return permissions.get(name) in (("write", "admin") if access == ee_permissions.WRITE else ("read", "write", "admin"))


def _app_against_table(entry: dict[str, Any], row: str, named: set[str], option: str = "") -> tuple[list[str], dict[str, str]]:
    """A GitHub App role against the one permission table (``ee_permissions``, #48):
    the permissions it can write that the table does not give *row* (a table role),
    and the table's permissions it lacks. One rule for every role and every
    permission, checks, commit statuses and workflows included. *named*:
    permissions a problem of this role already names, not repeated. *option*: an
    option of the row that is in use, whose permissions the App needs too."""
    app = entry.get("app_permissions") or {}
    extra = sorted(p for p in app if p not in named and _app_writes(app, p) and not ee_permissions.may_write(row, p))
    missing = {p: access for p, access in ee_permissions.github_with(row, option).items()
               if p not in named and not _app_has(app, p, access)}
    return extra, missing


#: Where a person gives a GitHub App more rights. The app cannot do it for them.
GRANT_ON_GITHUB = ("grant this on GitHub: the App's settings, Permissions and events, Save changes; then accept the "
                   "new permissions on the App's installation (Settings, Applications, Installed GitHub Apps). "
                   "This app cannot change an App's permissions")


def _factory_merger_step(bid: str) -> bool:
    """Whether *bid*'s merger step runs the repository's own factory merger (then
    the merger's App needs its row's ``factory`` option). An unreadable
    ``steps.json`` reads as no: nothing more is asked of the App."""
    from . import ee_repo_state

    return ee_repo_state.factory_state(ee_repo_state._steps(), bid)["merger_step"] == "factory"


def _github_app_level(permissions: dict[str, str]) -> int:
    """The access level a GitHub App's *permissions* amount to, for the "too
    privileged" checks: 10 without any of ``_GH_APP_LEVELS``. An App's permissions
    do not include each other, so what a role needs is asked by name (``can_label``,
    ``can_merge``), never by this level."""
    return next((n for p, n in _GH_APP_LEVELS if _app_writes(permissions, p)), 10)


def _app_too_much(entry: dict[str, Any], limit: int, named: set[str] | None = None) -> str:
    """For a GitHub App role: its permissions that give level *limit* or more, as
    the App's settings page names them; ``""`` when it has none (or is no App).
    The permissions are added to *named*."""
    app = entry.get("app_permissions") or {}
    over = [p for p, n in _GH_APP_LEVELS if n >= limit and _app_writes(app, p)]
    if named is not None:
        named.update(over)
    return " and ".join(_GH_APP_NAMES[p] for p in over)


def _github_level(perms: Any, app: dict[str, str] | None) -> int | str:
    """The access level of the acting account on a repository, or ``unverified``.

    *perms* is ``permissions`` of ``GET /repos/{owner}/{repo}``. GitHub answers a
    GitHub App's installation token with every field false (#45), so a dict with
    no true value says nothing, whatever the token. *app* is what the App may do
    as GitHub said when it issued the token (``Token.permissions``), ``None`` for
    another credential or when not known. With both, the higher level counts."""
    level: int | str = "unverified"
    if isinstance(perms, dict) and any(perms.get(p) for p, _ in _GH_LEVELS):
        level = next(n for p, n in _GH_LEVELS if perms.get(p))
    if app is not None:
        level = max(_github_app_level(app), level if isinstance(level, int) else 0)
    return level


def _github_facts(owner: str, repo: str, *, merger: bool, push: bool = False,
                  app: dict[str, str] | None = None) -> dict[str, Any]:
    """Login and repository access of the acting role. *app*: the permissions of a
    GitHub App role (``Token.permissions``), which the App's own token cannot read."""
    from . import github_client as gh

    login = gh.get_current_login()
    perms = gh.verify_repo_access(owner, repo).get("permissions")
    out: dict[str, Any] = {"login": login, "access_level": _github_level(perms, app)}
    level = out["access_level"]
    if app is not None:
        seen = _github_level(perms, None)  # what the repository answer itself shows, if anything

        def can(name: str, need: int) -> bool:
            return _app_writes(app, name) or (isinstance(seen, int) and seen >= need)

        out.update(app_permissions=dict(app), can_label=can("issues", 20))
        if merger:
            out["can_merge"] = can("contents", 30)
    elif merger:
        out["can_merge"] = level >= 30 if isinstance(level, int) else "unverified"
    if push:
        # T21: an account with push (an App with Contents: write) can push to an
        # unprotected default branch. Branch rules themselves need admin to read.
        if isinstance(level, int) and level < 30:
            out["can_push_default"] = False
        else:
            try:
                rows = gh._run_gh_api(f"repos/{owner}/{repo}", "{b: .default_branch}", paginate=False)
                branch = str((rows[0] if rows else {}).get("b") or "")
                rows = gh._run_gh_api(f"repos/{owner}/{repo}/branches/{quote(branch, safe='')}",
                                      "{p: .protected}", paginate=False) if branch else []
                protected = (rows[0] if rows else {}).get("p")
            except ProviderCliError:
                protected = None
            out["branch_protected"] = protected if isinstance(protected, bool) else "unverified"
            if protected is True:
                out["can_push_default"] = False
            else:  # unprotected or unread; a level that was not readable stays unverified
                out["can_push_default"] = True if protected is False and isinstance(level, int) else "unverified"
    return out


#: #577: a branch name no ref has; the probe below never creates it.
_PROBE_REF = "refs/heads/ee-access-check-never-created"


def _github_can_write_contents(owner: str, repo: str) -> bool | str:
    """Whether the acting token may write the repository's contents on GitHub, or
    ``unverified``. A fine-grained token's own permissions cannot be read, and the
    repository answer gives the person's role, not the token's. So the gateway asks GitHub
    to create a ref at the all-zero commit, which no repository has: a token with
    Contents: write is told 422 (that object does not exist), one without is refused with
    403. Nothing is created either way."""
    from . import github_client_writes as ghw
    from .errors import ProviderCliError as _Cli

    try:
        ghw._run_gh_write("POST", f"repos/{owner}/{repo}/git/refs", {"ref": _PROBE_REF, "sha": "0" * 40})
    except ghw.GhPermissionError:
        return False
    except _Cli as exc:
        return True if re.search(r"\b422\b", str(exc)) else "unverified"
    return "unverified"  # GitHub never accepts a ref at that commit


def _operator_design_problems(entry: dict[str, Any], forge: dict[str, Any], key: provider.RepoKey,
                              bid: str) -> list[dict[str, str]]:
    """#577: ``operator_cannot_publish_designs`` when the repository's ``factory.yml`` (as the
    last step run read it) has a design tier and the person's own token cannot write the
    repository's contents: a design is published as the person (``ee_design.push``). Without
    a design tier, nothing is asked of the token."""
    from . import ee_design, ee_needs_you

    design = ((ee_needs_you._facts(bid) or {}).get("tiers") or {}).get("design") or []
    if not design:
        return []
    kind = str(forge.get("kind") or "")
    if kind == "gitlab":
        level = entry.get("access_level")
        can = level >= 30 if isinstance(level, int) else "unverified"
    else:
        with identity.acting_as(identity.OPERATOR, bid):
            can = _github_can_write_contents(key.owner, key.repo)
    entry["can_publish_designs"] = can
    if can is not False:
        return []
    tiers = ", ".join(str(x) for x in design)
    return [{"code": "operator_cannot_publish_designs", "role": identity.OPERATOR,
             "detail": f"{ee_design.no_publish(kind)} (factory.yml has the design tiers {tiers}, and a design is "
                       "published as you)"}]


def _gate_status(exc: ProviderCliError) -> int | None:
    if isinstance(exc, ProviderPermissionError):
        return 403
    if isinstance(exc, ProviderNotFoundError):
        return 404
    m = re.search(r"\b(40[0-9]|5[0-9][0-9])\b", str(exc))
    return int(m.group(1)) if m else None


def _gate_get(call: Callable[[str], Any]) -> Callable[[str], Any]:
    """*call* with a forge error turned into ``GateHttpError`` (its status)."""
    def get(path: str) -> Any:
        try:
            return call(path)
        except ProviderCliError as exc:
            status = _gate_status(exc)
            if status is None:
                raise
            raise ee_forge_gate.GateHttpError(status, str(exc)[:300]) from None
    return get


def forge_gate(roles: dict[str, Any], bid: str) -> dict[str, Any]:
    """Whether the forge of binding *bid* itself needs a person's approval on its
    default branch (``ee_forge_gate``), read as the merger: the rule must bind
    the account that merges. Without a merger here it is not read."""
    binding = roles["bindings"][bid]
    forge = (roles.get("forges") or {}).get(binding.get("forge")) or {}
    out: dict[str, Any] = {"binding": bid, "forge": binding.get("forge"), "kind": forge.get("kind"),
                           "project": binding.get("project")}
    if forge.get("kind") not in ("gitlab", "github"):
        out.update(ee_forge_gate.unverified("no GitLab or GitHub forge for this binding"))
        return out
    try:
        host = _forge_host_allowed(forge)
        key = _repo_key(forge, str(binding.get("project") or ""))
        try:
            ref = identity.credential_for(host, identity.MERGER, bid)
        except ee_creds.CredentialError as exc:
            if exc.code != "credential_not_found":
                raise
            ref = None  # #568: no merger account here, never automation's
        if ref is None or not _explicit(roles, binding, identity.MERGER) \
                or (roles["credentials"].get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED:
            if forge["kind"] == "gitlab" and forge.get("git_ssh") is not None:
                # Git of this forge runs under the person's own key (ee_git_ssh), merger or
                # not: whether anyone may push to the default branch is read as the person.
                from . import gitlab_client as gl

                with identity.acting_as(identity.OPERATOR, bid):
                    get = _gate_get(lambda p: gl._glab_api(p, host=host))
                    details = get(f"projects/{gl.project_path(key.owner, key.repo)}")
                    branch = details.get("default_branch") if isinstance(details, dict) else None
                    open_push = ee_forge_gate._gitlab_push(
                        get, quote(f"{key.owner}/{key.repo}", safe=""), str(branch), None, 0, nobody=True) if branch else []
                if open_push:
                    out.update(ee_forge_gate._result(ee_forge_gate.MISSING, reasons=open_push), read_as=identity.OPERATOR)
                    return out
            out.update(ee_forge_gate.unverified("no merger on this gateway: the rule binds the merger, so it was not read"))
            return out
        with identity.acting_as(identity.MERGER, bid):
            if forge["kind"] == "gitlab":
                from . import gitlab_client as gl

                get = _gate_get(lambda p: gl._glab_api(p, host=host))
                details = get(f"projects/{gl.project_path(key.owner, key.repo)}")
                branch = details.get("default_branch") if isinstance(details, dict) else None
                if not branch:
                    out.update(ee_forge_gate.unverified("the project has no default branch"))
                    return out
                user = get("user")
                uid = user.get("id") if isinstance(user, dict) else None
                # The effective level, inherited and shared-group access included:
                # project details show only direct project or group membership, so
                # they are never a fallback. Unread, the gate answers unverified.
                level = None
                if isinstance(uid, int):
                    with contextlib.suppress(ee_forge_gate.GateHttpError):
                        member = get(f"projects/{gl.project_path(key.owner, key.repo)}/members/all/{uid}")
                        if isinstance(member, dict) and isinstance(member.get("access_level"), int):
                            level = member["access_level"]
                out.update(ee_forge_gate.gitlab_gate(
                    get, f"{key.owner}/{key.repo}", str(branch),
                    merger_id=uid, merger_level=level, git_as_person=forge.get("git_ssh") is not None,
                    machine_logins=_machine_logins(roles, bid, host, lambda: gl._glab_api("user", host=host).get("username"))))
            else:
                from . import github_client as gh

                def call(p: str) -> Any:
                    rows = gh._run_gh_api(p, "{v: .}", paginate=False)
                    return rows[0].get("v") if rows else None

                get = _gate_get(call)
                repo = get(f"repos/{key.owner}/{key.repo}")
                repo = repo if isinstance(repo, dict) else {}
                # Unread (an all-false answer, an App whose permissions are not known)
                # is unknown, not "no admin".
                # A GitHub App's token is issued again (as in verify): the gate judges
                # GitHub's answer of this moment, not the token cache on disk.
                tok = ee_creds.token(ref, for_host=host, min_valid_secs=ee_creds.REISSUE_SECS)
                level = _github_level(repo.get("permissions"), tok.permissions)
                admin = level >= 50 if isinstance(level, int) else None
                out.update(ee_forge_gate.github_gate(
                    get, key.owner, key.repo, str(repo.get("default_branch") or "main"), gh.get_current_login(),
                    merger_admin=admin, machine_logins=_machine_logins(roles, bid, host, gh.get_current_login)))
                # #713: whether a branch's own workflow file can get the Kiro key (Environments:
                # Read-only). Its own field: it never changes the gate's state, so a read that
                # fails with no HTTP status (a timeout, the network) is this field's unverified
                # and leaves the gate as it was read.
                try:
                    out["key_env"] = ee_forge_gate.github_key_env(
                        get, key.owner, key.repo, str(repo.get("default_branch") or "main"),
                        repo.get("private") if isinstance(repo.get("private"), bool) else None)
                except ProviderCliError as exc:
                    out["key_env"] = {"state": ee_forge_gate.KEY_ENV_UNVERIFIED,
                                      "detail": f'environment "{ee_forge_gate.KEY_ENV}": {str(exc)[:200]}'}
        out["read_as"] = identity.MERGER
    except (ee_creds.CredentialError, SetupError, ProviderCliError, ee_forge_gate.GateHttpError) as exc:
        out.update(ee_forge_gate.unverified(str(getattr(exc, "message", None) or exc)[:300]))
    except Exception as exc:  # noqa: BLE001 - an unexpected answer must not fail /setup/check
        logger.warning("forge gate of %s: %s", bid, type(exc).__name__, exc_info=True)
        out.update(ee_forge_gate.unverified(f"unexpected answer ({type(exc).__name__})"))
    return out


def _machine_logins(roles: dict[str, Any], bid: str, host: str, login: Callable[[], Any]) -> frozenset[str]:
    """The logins (case-folded) of the binding's other machine roles: automation,
    triager and every crew. None of them may count as a person's approval. A role
    whose login cannot be read is left out (verify reports it)."""
    binding = roles["bindings"][bid]
    out: set[str] = set()
    for role in (identity.AUTOMATION, identity.TRIAGER, *(identity.crew_role(c) for c in sorted(binding.get("crews") or {}))):
        try:
            ref = identity.credential_for(host, role, bid)
            if ref is None or (roles["credentials"].get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED:
                continue
            # The refusal verify makes: a token that may not go to this forge is never sent.
            _check_sendable(ref, roles, host)
            with identity.acting_as(role, bid):
                name = login()
        except Exception:  # noqa: BLE001 - one unreadable role must not hide the others
            continue
        if isinstance(name, str) and name:
            out.add(name.lstrip("@").casefold())
    return frozenset(out)


#: The warning of each gate state but ``enforced`` (``GET /setup/check``, verify).
GATE_CODES = {ee_forge_gate.MISSING: "forge_gate_missing", ee_forge_gate.UNAVAILABLE: "forge_gate_unavailable",
              ee_forge_gate.UNVERIFIED: "forge_gate_unverified"}


def _gate_warning(gate: dict[str, Any]) -> dict[str, str] | None:
    code = GATE_CODES.get(gate.get("state", ""))
    if code is None:
        return None
    # The rule must bind the merger: it is the account that merges.
    return {"code": code, "role": identity.MERGER, "binding": gate["binding"], "forge_kind": str(gate.get("kind") or ""),
            "detail": f"{gate['project']}: " + "; ".join(gate.get("reasons") or [gate["state"]])}


def _key_env_warning(gate: dict[str, Any]) -> dict[str, str] | None:
    """#713: the warning of the Kiro key's environment, read with the gate (GitHub only). All
    states are warnings (docs/designs/workflow-key.md, section 5): shown, and nothing stops."""
    env = gate.get("key_env")
    if not isinstance(env, dict) or not env.get("state"):
        return None
    return {"code": str(env["state"]), "role": identity.MERGER, "binding": gate["binding"], "forge_kind": "github",
            "detail": f"{gate['project']}: {env.get('detail') or env['state']}"}


def _explicit(roles: dict[str, Any], binding: dict[str, Any], role: str) -> bool:
    forge = roles["forges"].get(binding.get("forge")) or {}
    return bool((binding.get("roles") or {}).get(role) or (forge.get("roles") or {}).get(role))


def verify_binding(bid: str) -> dict[str, Any]:
    """Per role of binding *bid*: login, access level and problems
    (``config.md``, ``POST /bindings/{id}/verify``). Each role's calls run under
    that role (``acting_as``), so they use its own credential or are refused."""
    _check_id(bid, "binding id")
    roles = _load()
    binding = roles["bindings"].get(bid)
    if binding is None:
        raise SetupError(404, "binding_not_found", f"no binding {bid}")
    forge = roles["forges"][binding["forge"]]
    host = _forge_host_allowed(forge)
    key = _repo_key(forge, str(binding.get("project") or ""))
    problems: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    checks: list[dict[str, Any]] = []
    role_list = [*ROLE_NAMES, *(identity.crew_role(c) for c in sorted(binding.get("crews") or {}))]
    try:
        from . import ee_triage

        triage_crews = set(ee_triage.load())
    except ValueError:
        triage_crews = set()  # unreadable: such a crew's turns do nothing (ee_triage.RECORD_PROMPT)
    for role in role_list:
        entry: dict[str, Any] = {"role": role}
        checks.append(entry)
        try:
            ref = identity.credential_for(host, role, bid)
        except ee_creds.CredentialError as exc:
            entry.update(ref=None, error=exc.code)
            unset = role in (identity.TRIAGER, identity.MERGER) and not _explicit(roles, binding, role)
            if unset and role == identity.MERGER:
                # #568: no merger account here, so this gateway does not merge this repository.
                warnings.append({"code": "merger_not_on_gateway", "role": role,
                                 "detail": "no merger account for this repository on this gateway: approved merge "
                                           "requests wait until one is set"})
                continue
            # A step role nobody configured: its steps are refused, it never acts as automation (#568).
            (warnings if unset else problems).append({"code": exc.code, "role": role, "detail": exc.message})
            continue
        entry["ref"] = ref
        if ref is None:
            entry["owner_login"] = True
            if role == identity.AUTOMATION:
                warnings.append({"code": "owner_login", "role": role,
                                 "detail": "no automation credential: the app's background work runs under the owner's login"})
            continue
        if (roles["credentials"].get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED:
            # T19: a bundle left the person's token out. The operator's dashboard
            # actions are refused here; approvals made on the forge still count.
            entry.update(error="credential_not_carried", not_carried=True)
            (warnings if role == identity.OPERATOR else problems).append(
                {"code": "credential_not_carried", "role": role,
                 "detail": f"{ref} was not brought to this gateway: {role} actions here are refused"})
            continue
        if role == identity.MERGER and _vault_entry_missing(roles["credentials"].get(ref)):
            # A second gateway gets the merger's token only when it works the
            # binding (docs/beta-instance.md): until then it does not merge.
            entry["error"] = "merger_secret_missing"
            warnings.append(_merger_missing_note(ref, roles["credentials"][ref]))
            continue
        try:
            # The refusal setup_check and credential verify make: an App's key or a
            # Redmine key is never sent to the forge as this role's token.
            _check_sendable(ref, roles, host)
        except SetupError as exc:
            entry["error"] = exc.code
            problems.append({"code": exc.code, "role": role, "detail": exc.message})
            continue
        try:
            # Read first so an unreadable secret is named by its own code, not as a
            # refused forge call.
            # A GitHub App's token is issued again here (other kinds ignore the
            # argument), so its permissions are GitHub's answer of this moment: a
            # permission fixed on GitHub passes at once, and the disk cache is not
            # what verify believes.
            tok = ee_creds.token(ref, for_host=host, min_valid_secs=ee_creds.REISSUE_SECS)
            with identity.acting_as(role, bid):
                push = role == identity.AUTOMATION
                if forge["kind"] == "gitlab":
                    entry.update(_gitlab_facts(host, key.owner, key.repo, merger=role == identity.MERGER, push=push))
                else:
                    entry.update(_github_facts(key.owner, key.repo, merger=role == identity.MERGER, push=push,
                                               app=tok.permissions if tok.kind == "github-app" else None))
        except ee_creds.CredentialError as exc:
            entry["error"] = _code(exc)
            problems.append({"code": _code(exc), "role": role, "detail": exc.message})
            continue
        except ProviderCliError as exc:
            # An expired or revoked token answers 401 on every call, its expiry included;
            # 404: the token (or the App's installation) does not include the repository.
            app = (roles["credentials"].get(ref) or {}).get("kind") == "github-app"
            if re.search(r"\b401\b", str(exc)):
                code = "credential_rejected"
            elif re.search(r"\b404\b", str(exc)):
                code = "app_repo_missing" if app else "repo_not_visible"
            else:
                code = "unverified"
            entry["error"] = code
            problems.append({"code": code, "role": role, "detail": str(exc)[:300]})
            continue
        _role_expiry(entry, ref, roles, tok, forge, host, problems, warnings)
        if role == identity.OPERATOR:
            problems += _operator_design_problems(entry, forge, key, bid)  # #577
        level = entry.get("access_level")
        # A GitHub App is told which permissions to change on its settings page (#45).
        is_app = "app_permissions" in entry
        # The levels of the one table (#48): a role above its own is too privileged.
        above_triager = ee_permissions.gitlab_level(identity.TRIAGER) + 10
        above_crew = ee_permissions.gitlab_level(identity.AUTOMATION if role == identity.TRIAGER else role) + 10
        named: set[str] = set()  # permissions of an App a problem below already names
        triage_crew = role.startswith("crew:") and role[len("crew:"):] in triage_crews
        if isinstance(level, int):
            if triage_crew and level >= above_triager:
                # T17: a triage crew acts as a triager, whatever its mapping says.
                much = _app_too_much(entry, above_triager, named)
                problems.append({"code": "role_too_privileged", "role": role, "detail": (
                    f"triage crew acts as {entry.get('login')}, a GitHub App with {much} on {binding['project']}: "
                    "remove that, a triager needs Issues: write only" if much else
                    f"triage crew acts as {entry.get('login')}, access level {level} "
                    f"(Developer or more, can merge) on {binding['project']}; needs Reporter (20)")})
            elif (role.startswith("crew:") or role in (identity.TRIAGER, identity.AUTOMATION)) and level >= above_crew:
                # A named triager is told everything it must lose in one round.
                named_triager = role == identity.TRIAGER
                much = _app_too_much(entry, above_triager if named_triager else above_crew, named)
                problems.append({"code": "role_too_privileged", "role": role, "detail": (
                    f"{entry.get('login')} is a GitHub App with {much} on {binding['project']}: remove that, "
                    + ("a triager needs Issues: write only" if named_triager else "it can change branch rules")
                    if much else
                    f"{entry.get('login')} has access level {level} (Maintainer or more) on {binding['project']}")})
            elif role == identity.TRIAGER and level >= above_triager:
                # T17: the triager labels and comments (Reporter); Developer can
                # push and merge, which no triage turn may do.
                much = _app_too_much(entry, above_triager, named)
                problems.append({"code": "role_too_privileged", "role": role, "detail": (
                    f"{entry.get('login')} is a GitHub App with {much} on {binding['project']}: "
                    "remove that, a triager needs Issues: write only" if much else
                    f"{entry.get('login')} has access level {level} (Developer or more, can merge) "
                    f"on {binding['project']}; the triager needs Reporter (20)")})
            if role == identity.OPERATOR and level > ee_permissions.gitlab_level(identity.OPERATOR):
                warnings.append({"code": "operator_privileged", "role": role,
                                 "detail": f"{entry.get('login')} has access level {level} (GitLab Maintainer, GitHub Maintain, or more) on {binding['project']}"})
            if role == identity.TRIAGER and (entry["can_label"] is False if is_app
                                             else level < ee_permissions.gitlab_level(identity.TRIAGER)):
                named.add("issues")
                problems.append({"code": "role_cannot_label", "role": role, "detail": (
                    f"{entry.get('login')} is a GitHub App without the permission Issues: write on "
                    f"{binding['project']}; labels need Issues: Read and write" if is_app else
                    f"{entry.get('login')} has access level {level}; labels need Reporter (20)")})
        elif level == "unverified" and (
            role == identity.TRIAGER
            or (role.startswith("crew:") and role[len("crew:"):] in triage_crews)
        ):
            # The level was not readable (a GitHub App whose permissions GitHub did
            # not send): whether it can merge is unknown.
            warnings.append({"code": "unverified", "role": role,
                             "detail": "could not read the access level: check that this account cannot push or merge"})
        if role == identity.MERGER and entry.get("can_merge") is False:
            named.add("contents")  # merger_cannot_merge below names it
        if is_app and role != identity.OPERATOR:
            # #48: one table says what each role may write.
            row = identity.TRIAGER if triage_crew else ee_permissions.table_role(role)
            # The factory's own merger as the repository's merger step uses the row's factory option.
            uses_factory = role == identity.MERGER and _factory_merger_step(bid)
            extra, missing = _app_against_table(entry, row, named,
                                                ee_permissions.FACTORY_OPTION if uses_factory else "")
            if "workflows" in missing and row in (ee_permissions.CREW, ee_permissions.MERGER):
                # #570: an App made before Workflows: write was a crew's and the merger's
                # default. GitHub does not give it by itself: one problem of its own per
                # App, with the page where its owner adds it.
                from . import ee_github_pass

                del missing["workflows"]
                named.add("workflows")
                link = ee_github_pass.permissions_url(bid, str(binding.get("project") or ""), entry.get("login"))
                app_name = str(entry.get("login") or role).removesuffix("[bot]")
                problems.append({"code": "app_no_workflows", "role": role, **({"link": link} if link else {}),
                                 "detail": f"`{app_name}` has no Workflows: Read and write: it cannot "
                                           f"{'merge' if row == ee_permissions.MERGER else 'push'} a change to "
                                           f"`.github/workflows/`. "
                                           + (f"Add it here: {link}" if link else f"To add it, {GRANT_ON_GITHUB}")})
            if extra:
                problems.append({"code": "app_extra_permissions", "role": role,
                                 "detail": f"{entry.get('login')} is a GitHub App that can also write: {', '.join(extra)}; "
                                           f"the {row} role does not write these, remove them on the App's settings page"})
            if missing:
                # A write the role lives by is a problem (the first beta: automation
                # with Issues: Read-only passed, and chats could not comment); a
                # read it lacks is a warning, the role still works in part.
                cannot = ee_permissions.WRITE in missing.values()
                (problems if cannot else warnings).append({
                    "code": "app_missing_permissions", "role": role,
                    "detail": f"{entry.get('login')} is a GitHub App without "
                              f"{ee_permissions.github_line(missing)}, which the "
                              f"{'factory merger' if uses_factory else f'{row} role'} uses on "
                              f"{binding['project']}; {GRANT_ON_GITHUB}"})
        if role == identity.AUTOMATION and entry.get("can_push_default") in (True, "unverified"):
            # T21: automation needs no push rights. The shim refuses an agent's push
            # as automation; the forge must refuse the rest.
            warnings.append({"code": "automation_can_push", "role": role,
                             "detail": f"{entry.get('login')} (automation) "
                                       f"{'can' if entry['can_push_default'] is True else 'may be able to'} push to "
                                       f"the default branch of {binding['project']}; protect it so only the merger "
                                       "merges into it"})
        if role == identity.MERGER:
            if entry.get("can_merge") is False:
                problems.append({"code": "merger_cannot_merge", "role": role, "detail": (
                    f"{entry.get('login')} cannot merge into the default branch of {binding['project']}"
                    + ("; it is a GitHub App without the permission Contents: write, merging needs "
                       "Contents: Read and write" if is_app else ""))})
            elif entry.get("can_merge") == "unverified":
                warnings.append({"code": "unverified", "role": role, "detail": "could not read the merge rights"})
            if entry.get("branch_protected") is False:
                warnings.append({"code": "branch_unprotected", "role": role,
                                 "detail": "the default branch is not protected: crews can push to it"})
    _shared_logins(checks, problems, warnings)
    problems += _git_ssh_problems(forge, host, str(binding.get("project") or ""))
    problems += [p for p in merger_people_problems(roles, _last_merger_error) if p["binding"] == bid]
    gate = _cached_gate(roles, bid, fresh=True)
    note = _gate_warning(gate)
    if note:
        warnings.append(note)
    key_note = _key_env_warning(gate)   # #713
    if key_note:
        warnings.append(key_note)
    # T15b: a retired crew never acts again. A problem with its account (its token
    # revoked after retiring) is a warning: the merger needs only the login it
    # recorded for that crew, not a working token.
    retired = {identity.crew_role(c) for c in _retired_crews(key)}
    for prob in [x for x in problems if x.get("role") in retired]:
        problems.remove(prob)
        warnings.append({**prob, "retired": True,
                         "detail": "retired crew, kept for its login: " + str(prob.get("detail") or "")})
    problems += _crew_scope_problems(key, bid)
    try:
        from . import ee_merger

        # The logins read here, for the merger to fall back on once a token stops working.
        ee_merger.record_ref_logins(host, {e["ref"]: str(e["login"]) for e in checks
                                           if e.get("ref") and e.get("login") and e["role"] != identity.OPERATOR})
    except Exception:  # noqa: BLE001 - recording is best effort; verify's answer stands
        logger.warning("issue-radar-ee: could not record the logins verify read", exc_info=True)
    result = {"binding": bid, "forge": binding["forge"], "project": binding["project"],
              "roles": checks, "problems": problems, "warnings": warnings, "forge_gate": gate, "ok": not problems,
              "factory_logins": factory_logins(checks)}
    try:
        from . import ee_repo_state

        ee_repo_state.save_verify(roles, result)  # for GET /bindings/{id}/verify and GET /repos/state
    except Exception:  # noqa: BLE001 - storing is best effort; verify's answer stands
        logger.warning("issue-radar-ee: could not store the access check of %s", bid, exc_info=True)
    return result


def _git_ssh_problems(forge: dict[str, Any], host: str, project: str) -> list[dict[str, str]]:
    """For a forge with ``git_ssh`` (``ee_git_ssh``): one read of the repository over
    SSH, as every git of this forge runs. A failure is a problem that says why."""
    if forge.get("git_ssh") is None:
        return []
    from . import ee_steps

    try:
        ee_steps._git(["ls-remote", ee_steps.remote_url("gitlab", host, project), "HEAD"],
                      cwd=Path.home(), ceiling=Path.home(), host=host)
    except ee_creds.CredentialError as exc:
        return [{"code": exc.code, "role": identity.OPERATOR, "detail": exc.message}]
    except ee_steps.StepError as exc:
        code = exc.code if exc.code == ee_git_ssh.SIGN_IN_CODE else "git_ssh_failed"
        return [{"code": code, "role": identity.OPERATOR, "detail": exc.message}]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [{"code": "git_ssh_failed", "role": identity.OPERATOR,
                 "detail": ee_git_ssh.hint(str(forge["git_ssh"]), "timed out" if isinstance(
                     exc, subprocess.TimeoutExpired) else "")}]
    return []


def _retired_crews(key: provider.RepoKey) -> set[str]:
    """Ids of *key*'s retired crews (``DELETE /crew``); an unreadable store gives none."""
    from . import crew_store

    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    try:
        crews = crew_store.list_crews(key.owner, key.repo, root, include_retired=True)
    except Exception:  # noqa: BLE001 - best effort: then every mapped crew is checked as active
        return set()
    return {str(c.get("id")) for c in crews if c.get("retired_at")}


def _crew_scope_problems(key: provider.RepoKey, bid: str) -> list[dict[str, str]]:
    """EE (#535): ``crew_scope_outside_factory`` for each crew that is not retired and whose
    scope can take an issue the repository's ``factory.yml`` leaves out (``scope.mode:
    own``, read by the last step run). Nothing is changed for the crew; an unreadable store
    or a ``factory.yml`` not read yet gives none."""
    from . import crew_routes, crew_store, ee_needs_you

    label = ee_needs_you.scope_label(bid)
    if not label:
        return []
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    try:
        crews = crew_store.list_crews(key.owner, key.repo, root)
    except Exception:  # noqa: BLE001 - best effort, like _retired_crews
        return []
    out = []
    for crew in crews:
        why = crew_routes.scope_outside_factory(crew.get("labels"), label)
        if why and not crew.get("retired_at"):
            out.append({"code": "crew_scope_outside_factory", "role": identity.crew_role(str(crew.get("id") or "")),
                        "detail": f"crew {crew.get('name') or crew.get('id')}: {why}"})
    return out


def _role_expiry(entry: dict[str, Any], ref: str, roles: dict[str, Any], tok: ee_creds.Token, forge: dict[str, Any],
                 host: str, problems: list[dict[str, str]], warnings: list[dict[str, str]]) -> None:
    # verify_binding has made the _check_sendable refusal for *ref* before any call.
    """``expires_at`` of one verified role, and ``token_expired`` /
    ``token_expiring`` for it. A GitHub App's token is issued again on use, so it
    has no expiry to watch. An unreadable expiry is left out: the role checked out."""
    if (roles["credentials"].get(ref) or {}).get("kind") == "github-app":
        entry["token_renews"] = True
        return
    try:
        expires = _token_expiry(tok, forge, host)
    except SetupError:
        return
    entry["expires_at"] = expires
    state, days = expiry_state(expires)
    if state in ("expired", "expiring"):
        note = {"code": f"token_{state}", "role": entry["role"],
                "detail": _expiry_note(str(entry.get("login") or entry["role"]), expires, state, days)}
        (problems if state == "expired" else warnings).append(note)


def factory_logins(checks: list[dict[str, Any]]) -> dict[str, list[str]]:
    """The logins ``factory.yml`` names, read off verify's own rows (#530): ``crew``
    (each crew's login, once; not a triage crew that acts as the triager), and
    ``triager`` and ``merger`` (each only with an account of its own: a row with
    none has no login to name, #568). The Configure skill copies
    these and nothing else: a login the forge knows can be another repository's
    App."""
    def login(e: dict[str, Any]) -> str | None:
        name = e.get("login")
        return str(name) if isinstance(name, str) and name else None

    triager_ref = next((e.get("ref") for e in checks if e.get("role") == identity.TRIAGER and login(e)), None)
    out: dict[str, list[str]] = {"crew": [], "triager": [], "merger": []}
    for e in checks:
        name, role = login(e), str(e.get("role") or "")
        if name is None:
            continue
        if role.startswith("crew:"):
            if not (triager_ref and e.get("ref") == triager_ref) and name not in out["crew"]:
                out["crew"].append(name)
        elif role in (identity.TRIAGER, identity.MERGER):
            out[role] = [name]
    return out


def _shared_logins(checks: list[dict[str, Any]], problems: list[dict[str, str]], warnings: list[dict[str, str]]) -> None:
    """``role_login_shared`` when two of crew, triager, merger have one login (a
    triage crew mapped to the triager's own reference is the triager, not a second
    account); a warning when the operator shares a login with any other role.

    A merger or triager with no account of its own has no login and is not
    compared (#568: neither falls back to automation)."""
    def separate(e: dict[str, Any]) -> bool:
        return bool(e.get("login")) and (
            e["role"].startswith("crew:") or e["role"] in (identity.TRIAGER, identity.MERGER)
        )

    own = [e for e in checks if separate(e)]
    for i, a in enumerate(own):
        for b in own[i + 1:]:
            if str(a["login"]).casefold() != str(b["login"]).casefold():
                continue
            pair = {a["role"], b["role"]}
            if a["ref"] == b["ref"] and identity.TRIAGER in pair and any(r.startswith("crew:") for r in pair):
                continue
            problems.append({"code": "role_login_shared", "role": f"{a['role']},{b['role']}",
                             "detail": f"{a['role']} and {b['role']} both act as {a['login']}"})
    op = next((e for e in checks if e["role"] == identity.OPERATOR and e.get("login")), None)
    if op:
        for e in checks:
            if e is not op and e.get("login") and str(e["login"]).casefold() == str(op["login"]).casefold():
                warnings.append({"code": "operator_login_shared", "role": e["role"],
                                 "detail": f"{e['role']} acts as the operator's account {op['login']}"})


# ------------------------------------------------------------------- shims


def _shim_module() -> Any:
    """``ee_shim`` (T4), or ``None`` on a build without it."""
    try:
        from . import ee_shim
    except ImportError:
        return None
    return ee_shim


def _app_dir() -> Path | None:
    """The installed app's directory (``app.json``, ``bin/``), or ``None``."""
    try:
        from kiro_crew.apps.manager_records import app_dir
    except ImportError:
        return None
    d = app_dir(store.APP_NAME)
    return d if (d / "app.json").is_file() else None


def shim_status() -> dict[str, Any]:
    mod = _shim_module()
    if mod is None:
        return {"available": False, "installed": False, "first_on_path": False, "real": {}}
    return {"available": True, **mod.status()}


def install_shims(crew_ws: Path | None = None) -> dict[str, Any]:
    """(Re)write the shims; *crew_ws* is the crew workspace root (reconcile passes
    the config's ``workspace_root``; the route keeps the default)."""
    mod = _shim_module()
    if mod is None:
        raise SetupError(501, "shims_unavailable", "this build has no shims")
    try:
        mod.install(_app_dir(), crew_ws=crew_ws)
    except mod.OwnedElsewhere as exc:
        mod._start_problem = str(exc)[:500]  # fail closed, as at app start
        raise SetupError(409, "shims_other_gateway", str(exc)) from None
    except (OSError, ValueError) as exc:
        mod._start_problem = str(exc)[:500] or type(exc).__name__
        raise SetupError(500, "shim_install_failed", str(exc)) from None
    # The same as at app start: pin the app's own glab/gh to the real programs and
    # put the shim directory first on the gateway's PATH (idempotent).
    mod.startup(_app_dir(), logger)
    return shim_status()


# ------------------------------------------------------------- setup check


def _core_version() -> str:
    try:
        import importlib.metadata as md

        return md.version("kirocrew")
    except Exception:  # noqa: BLE001
        return "unknown"


def _install_kind() -> str:
    prefix = os.path.realpath(sys.prefix)
    managed = os.path.realpath(Path.home() / ".kiro" / "crew-venv")
    if prefix == managed or prefix.startswith(managed + os.sep):
        return "managed-venv"
    if "pipx" in Path(prefix).parts:
        return "pipx"
    # The desktop packages carry their core in backend-dist/kirocrew-backend of the app.
    if Path(prefix).name == "kirocrew-backend" and Path(prefix).parent.name == "backend-dist":
        return "desktop"
    return "other"


def _agent_routes() -> bool:
    return core_compat.has_agent_routes()


#: ``core.mode`` of ``GET /setup/check``: which of the supported setups this gateway is.
#: The crews' identity without app agent routes (core-boundary.md, "Without the core patch").
_FOLDER_IDENTITY = ("; ee-crew knows a crew by its folder, so an agent session of this user can act "
                    "as another crew (KiroCrew#17015 would let the core name the session)")
MODES = {
    "desktop": "the Kiro Crew desktop app; its core is never patched" + _FOLDER_IDENTITY,
    "cli-patched": "a one-line-installer Kiro Crew with the core patch (KiroCrew#17015, app agent "
                   "routes) until a release ships it; crews use app_request",
    "cli": "a one-line-installer Kiro Crew without the core patch" + _FOLDER_IDENTITY,
    "cli-mixed": "a Kiro Crew whose core files are neither stock nor patched "
                 "(an interrupted core-patch apply or a changed core file)",
    "restart-pending": "the core patch on disk differs from the code this gateway runs; restart the gateway",
    "source": "a Kiro Crew run from a source checkout (development); crew_channel says how crews reach the app",
    "unknown": "the core patch state could not be read",
    "agent-routes": "a Kiro Crew that ships app agent routes itself; no patch, crews use app_request",
}


def _mode(install: str, agent_routes: bool, core_patch: str) -> str:
    """Which supported setup this gateway is. A half-patched or unreadable core is
    said as such, never taken for a release that ships agent routes."""
    if install == "desktop":
        return "desktop"
    if core_patch == "applied":
        # Applied on disk, but the running code has no agent routes: not restarted yet.
        return "cli-patched" if agent_routes else "restart-pending"
    if core_patch == "absent" and agent_routes:
        return "restart-pending"  # reverted on disk, the patched code still runs
    if core_patch == "source":
        return "source"
    if core_patch == "mixed":
        return "cli-mixed"
    if core_patch == "unknown":
        return "unknown"
    return "agent-routes" if agent_routes else "cli"


def _crew_channel(agent_routes: bool, shims_installed: bool) -> tuple[str, str | None]:
    """How crews reach their ledger, and why they cannot when they cannot.

    ``app_request`` with app agent routes; otherwise the ``ee-crew`` command, which
    needs its shim link and the gateway's inbox loop (``ee_crew_inbox``)."""
    if agent_routes:
        return "app_request", None
    from . import ee_crew_inbox

    if not shims_installed:
        return "ee-crew", None  # the shims' own problem says it (ee-crew is one of them)
    if not ee_crew_inbox.running():
        return "ee-crew", "the gateway's ee-crew inbox is not running (see the gateway log)"
    return "ee-crew", None


def _core_from_source() -> bool:
    """``kiro_crew`` is loaded from outside the interpreter's prefix (an editable
    install of a checkout); install.sh refuses to patch such a core."""
    try:
        import kiro_crew

        pkg = os.path.realpath(Path(kiro_crew.__file__).parent)
        return not pkg.startswith(os.path.realpath(sys.prefix) + os.sep)
    except Exception:  # noqa: BLE001
        return False


def _core_patch(version: str, agent_routes: bool) -> str:
    """What ``install.sh core-patch status`` would print as ``status:``."""
    import kirocrew_ee

    if _install_kind() == "desktop":
        return "not-patchable"
    if _core_from_source():
        # A source checkout (editable install), as in the development core:
        # install.sh never patches one, so its files are not compared.
        return "source"

    roots = [d for d in (_app_dir(), Path(kirocrew_ee.__file__).resolve().parents[2]) if d is not None]
    manifest = next((r / "core-patches" / f"kc{version}" / "manifest.json" for r in roots
                     if (r / "core-patches" / f"kc{version}" / "manifest.json").is_file()), None)
    if manifest is None:
        return "not-needed" if agent_routes else "other-core"
    try:
        import kiro_crew

        site = Path(kiro_crew.__file__).resolve().parents[1]
        states = set()
        for rel, h in json.loads(manifest.read_text(encoding="utf-8"))["files"].items():
            p = site / rel
            if not p.is_file():
                states.add("missing")
                continue
            d = hashlib.sha256(p.read_bytes()).hexdigest()
            states.add("after" if d == h["after"] else "before" if d == h["before"] else "other")
    except (OSError, ValueError, KeyError, TypeError):
        return "unknown"
    return {frozenset({"after"}): "applied", frozenset({"before"}): "absent"}.get(frozenset(states), "mixed")


def _trusted() -> bool:
    try:
        from kiro_crew.config.loader import KiroCrewConfig

        return store.APP_NAME in (KiroCrewConfig.load().agent.apps_trusted or [])
    except Exception:  # noqa: BLE001 - unreadable config: not shown as trusted
        return False


def _app_version() -> str:
    d = _app_dir()
    if d is None:
        return ""
    try:
        return str(json.loads((d / "app.json").read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def app_version() -> dict[str, str]:
    """#688, ``GET /setup/app``: the installed app's version, the one Setup's step 1 shows, for
    the rail. It reads app.json only: no code host, no token, so the rail can ask on every load."""
    return {"version": _app_version()}


def _git_version(git: str | None) -> str | None:
    if not git:
        return None
    try:
        proc = subprocess.run([git, "--version"], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", proc.stdout or "")
    return m.group(0) if m else None


def _version_tuple(v: str | None) -> tuple[int, ...]:
    return tuple(int(x) for x in (v or "0").split(".")[:2] if x.isdigit())


def _login_shell(shim_dir: str, tools: list[str]) -> dict[str, Any]:
    """Which ``git``, ``glab`` and ``gh`` a login shell of ``$SHELL`` finds
    (macOS ``path_helper`` and profiles can put the real ones first)."""
    shell = os.environ.get("SHELL", "")
    if not (os.path.isabs(shell) and os.path.isfile(shell) and os.access(shell, os.X_OK)):
        return {"checked": False, "reason": "SHELL is not set to a program"}
    try:
        proc = subprocess.run(
            [shell, "-lc", "command -v git glab gh"],
            capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL, cwd=str(Path.home()),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"checked": False, "reason": f"{shell} -lc failed ({type(exc).__name__})"}
    found: dict[str, str] = {}
    for line in (proc.stdout or "").splitlines():
        p = line.strip()
        if os.path.isabs(p) and os.path.basename(p) in ("git", "glab", "gh"):
            found.setdefault(os.path.basename(p), p)
    real_dir = os.path.realpath(shim_dir)
    first = all(os.path.realpath(os.path.dirname(found.get(t, ""))) == real_dir for t in tools)
    return {"checked": True, "shell": shell, "found": found, "shims_first": first}


#: How to install each code host's program (INSTALL.md, "What you need").
FORGE_CLI_INSTALL = {
    "glab": "install glab (macOS: brew install glab; Linux: the linux_amd64 package of the latest release "
            "from https://gitlab.com/gitlab-org/cli/-/releases)",
    "gh": "install gh (macOS: brew install gh; Linux: https://github.com/cli/cli#installation)",
}


def _forge_clis_needed(roles: dict[str, Any]) -> dict[str, str]:
    """``{program: what needs it}`` for the code hosts of this gateway: its forges,
    and on a gateway with no forge yet the core's ``dashboard.gitlab_hosts`` (a GitHub
    gateway may keep GitLab hosts listed without needing glab)."""
    from . import gitlab_client

    out: dict[str, str] = {}
    kinds = {str(f.get("kind")) for f in (roles.get("forges") or {}).values() if isinstance(f, dict)}
    if "gitlab" in kinds:
        out["glab"] = "a GitLab forge"
    elif not kinds and gitlab_client.allowed_hosts():  # only a gateway with no forge yet
        out["glab"] = "dashboard.gitlab_hosts"
    if "github" in kinds:
        out["gh"] = "a GitHub forge"
    return out


#: #579: the warning of a repository whose copy of the factory is older than this gateway's release.
COPY_BEHIND = "factory_copy_behind"
#: #579: how long one setup check reads copies at the head of the default branch, all repositories together.
COPY_READ_SECS = 30


def setup_check(agent_ready: bool | None = None, fresh: bool = False) -> dict[str, Any]:
    """*agent_ready*: the core's latched answer to "can an agent session start"
    (kiro-cli installed and signed in, or the KAS route signed in); ``None`` when
    the gateway has no prerequisite service to ask (then it is not checked).
    *fresh*: read every token's expiry from its forge now ("Check again"), not
    from the cache (:data:`EXPIRY_CACHE_SECS`)."""
    problems: list[dict[str, str]] = []

    def problem(code: str, message: str) -> None:
        problems.append({"code": code, "message": message})

    version = _core_version()
    agent_routes = _agent_routes()
    core = {"version": version, "install": _install_kind(), "agent_routes": agent_routes,
            "core_patch": _core_patch(version, agent_routes)}
    core["mode"] = _mode(core["install"], agent_routes, core["core_patch"])
    core["mode_note"] = MODES[core["mode"]]
    if agent_routes:  # a desktop release with #17015: crews use app_request, no folder identity
        core["mode_note"] = core["mode_note"].replace(_FOLDER_IDENTITY, "; crews use app_request")
    if core["mode"] == "cli-mixed":
        problem("core_patch_mixed",
                "the core's patched files are neither stock nor patched; stop the gateway and run "
                "`bash install.sh core-patch revert` (it restores them from the backup), then start it again; "
                "if it finds no backup, reinstall Kiro Crew of this version")
    elif core["mode"] == "restart-pending":
        problem("core_restart_pending", "the core patch on disk is not what this gateway runs; restart the gateway")
    elif core["mode"] == "unknown":
        problem("core_patch_unknown", "the core patch state could not be read; run `bash install.sh core-patch status`")
    shims = shim_status()
    # Without app agent routes crews use ee-crew (T20): no core patch is needed.
    core["crew_channel"], channel_problem = _crew_channel(agent_routes, bool(shims.get("installed")))
    if channel_problem:
        problem("crew_channel_missing", f"crews cannot reach their ledger: {channel_problem}; restart the gateway")
    if agent_ready is False:
        problem("agent_not_ready",
                "Kiro Crew's agent engine is not installed or not signed in, so no crew can run; "
                "install kiro-cli and run `kiro-cli login`, or sign in from the dashboard, then restart the gateway; "
                "on a factory gateway on a machine with no browser, put your Kiro API key into its home "
                "with `carrier kiro-key <name>` in your own terminal")
    core["agent_ready"] = agent_ready
    app = {"trusted": _trusted(), "version": _app_version()}
    if not app["trusted"]:
        problem("app_untrusted", f"{store.APP_NAME} is not in agent.apps_trusted")

    mod = _shim_module()
    recorded = dict(shims.get("real") or {})
    current: dict[str, str | None] = {}
    if mod is not None:
        for t in ("glab", "gh", "git"):
            with contextlib.suppress(Exception):
                current[t] = mod.pick_real(t, mod.shim_dir(), recorded.get(t))
    else:
        current = {t: shutil.which(t) for t in ("glab", "gh", "git")}
    tools: dict[str, Any] = {t: recorded.get(t) or current.get(t) for t in ("glab", "gh", "git")}
    tools["git_version"] = _git_version(tools["git"])
    if not tools["git"]:
        problem("git_missing", "no git found")
    elif _version_tuple(tools["git_version"]) < MIN_GIT:
        problem("git_too_old", f"git {tools['git_version']} is older than 2.31; the git shim needs GIT_CONFIG_COUNT")
    if recorded and mod is not None:
        tools["resolved_now"] = current
        changed = sorted(t for t in ("glab", "gh", "git") if (recorded.get(t) or None) != (current.get(t) or None))
        if changed:
            problem("shims_stale",
                    f"shims.json names other programs than found now for {', '.join(changed)}; POST /shims/install")

    if not shims.get("available"):
        problem("shims_unavailable", "this build has no shims; crews run glab, gh and git under the owner's login")
    else:
        if shims.get("other_gateway"):
            problem("shims_other_gateway", f"{shims.get('dir')} belongs to the gateway with app data "
                                           f"{shims['other_gateway']}; {ee_creds.HOME_ENV} points two gateways at one EE home")
        elif shims.get("start_problem"):
            problem("shims_start_failed", f"the last shim install failed ({shims['start_problem']}); no bound "
                                          "repository is worked until POST /shims/install succeeds")
        elif not shims.get("installed"):
            problem("shims_not_installed", "POST /shims/install")
        if not shims.get("first_on_path"):
            problem("shims_not_first", "the shim directory is not first on the gateway's PATH")
        wrapped = ["git", "glab", "gh"]  # every tool has its link now, a refusing one included
        shims["login_shell"] = _login_shell(str(shims.get("dir") or ""), wrapped)
        if shims["login_shell"].get("checked") and not shims["login_shell"].get("shims_first"):
            # Not the gateway's .env: the core appends .env PATH entries after its
            # own (identities.md, "Login shells and rc files").
            problem("shims_not_first_in_login_shell",
                    f"a login shell ({shims['login_shell'].get('shell')}) finds the real programs first; put "
                    f"{shims.get('dir')} first on PATH at the end of the login profile (for example ~/.zprofile), "
                    "then restart the gateway; with two gateways of one user, put "
                    "${IR_EE_HOME:-$HOME/.issue-radar-ee}/bin there instead, so each gateway's crews find "
                    "their own shims (T19)")

    from . import ee_glab_probe

    # #383: the start check found a glab that does not pass the role's token.
    for _host, note in sorted(ee_glab_probe.start_notes().items()):
        problem(ee_glab_probe.REASON, f"{note}; {ee_glab_probe.START_REMEDY}")
    roles = ee_creds.load_roles()
    roles_problem = ee_creds.roles_problem()
    if roles_problem:
        problem("roles_invalid", roles_problem)
    # #233: the code host's program, like git. Its forges say which one is needed; an
    # empty gateway (a move, before its config) knows its GitLab hosts from
    # dashboard.gitlab_hosts, which `install.sh factory --gitlab-host` sets.
    for cli, why in _forge_clis_needed(roles).items():
        if not tools.get(cli):
            problem(f"{cli}_missing", f"no {cli} found, and {why} needs it; {FORGE_CLI_INSTALL[cli]}, "
                                      "then restart the gateway")
    if not roles.get("broken"):
        for why in store_problems(roles):
            problem("roles_policy", why)
    if not roles.get("broken") and not (roles.get("bindings") or {}):
        problem("no_binding",
                "no repository is bound yet, so no issue goes through the app; "
                "add a binding on the setup page or with `ee-config apply`")
    forges = {}
    for fid, forge in sorted((roles.get("forges") or {}).items()):
        on_forge = [b for b in (roles.get("bindings") or {}).values() if b.get("forge") == fid]
        has_auto = bool((forge.get("roles") or {}).get(identity.AUTOMATION)) or (
            bool(on_forge) and all((b.get("roles") or {}).get(identity.AUTOMATION) for b in on_forge)
        )
        forges[fid] = {"kind": forge.get("kind"), "host": forge.get("host"), "automation": has_auto}
        if not has_auto and not on_forge:
            problems.append({"code": "automation_missing", "forge": fid,
                             "message": f"forge {fid} ({forge.get('host')}) has no automation credential: "
                                        "the app's background work there runs under the owner's login"})
    if not roles.get("broken"):
        # #517: one problem per repository of this gateway without an app account of its own
        # here (an added gateway is set up without one), with the link to its row.
        from . import ee_role_rows

        for bid, binding in sorted((roles.get("bindings") or {}).items()):
            if not ee_role_rows.has_app_account(roles, binding):
                project = str(binding.get("project") or bid)
                problems.append({"code": "automation_missing", "binding": bid, "project": project,
                                 "link": ee_role_rows.app_account_link(roles, binding),
                                 "message": ee_role_rows.app_account_missing(
                                     project, ee_role_rows.forge_kind(roles, binding))})
    if any(isinstance(c, dict) and c.get("kind") == "github-app" for c in (roles.get("credentials") or {}).values()) \
            and not _can_sign_app_jwt():
        problem("github_app_unsupported", "GitHub Apps need PyJWT with cryptography in the gateway's Python")
    warnings: list[dict[str, str]] = []
    tokens = [] if roles.get("broken") else _token_expiries(roles, problems, warnings, fresh=fresh)
    gates = []
    if not roles.get("broken"):
        warnings += merger_secret_warnings(roles)
        warnings += operator_secret_warnings(roles)
        warnings += not_carried_warnings(roles)
        for bid in sorted(roles.get("bindings") or {}):
            gates.append(_cached_gate(roles, bid, fresh=fresh))
            note = _gate_warning(gates[-1])
            if note:
                warnings.append(note)
            key_note = _key_env_warning(gates[-1])   # #713
            if key_note:
                warnings.append(key_note)
    if not roles.get("broken"):
        for p in merger_people_problems(roles, _last_merger_error):
            # #538: with its binding, so the page names its repository.
            problems.append({"code": p["code"], "message": p["detail"],
                             **{k: p[k] for k in ("role", "binding") if p.get(k)}})
    # The repository's counterpart. Warnings, not problems: `ok` is about this install, and
    # a repository without the factory is said on its own set-up block.
    factory = []
    if not roles.get("broken"):
        from . import ee_repo_state

        steps = ee_repo_state._steps()
        copy_deadline = time.monotonic() + COPY_READ_SECS
        for bid, binding in sorted((roles.get("bindings") or {}).items()):
            found = {"binding": bid, **ee_repo_state.factory_state(steps, bid)}
            factory.append(found)
            line = ee_repo_state._factory_item(found, reports=ee_repo_state._merger_reports(found, bid),
                                               rights=ee_repo_state.merger_rights(bid))
            if line.get("code") in ("factory_not_installed", "factory_unreadable", "factory_merger_no_report",
                                    "factory_merger_rights",
                                    ee_repo_state.NOT_READ_HERE):
                warnings.append({"code": line["code"], "binding": bid,
                                 "detail": f"{binding.get('project')}: {line['detail']}",
                                 **_unread_fix(line, found)})
            # #708: a switch that is on and does nothing, said by the check.
            warnings += ee_repo_state.role_gaps(found, bid, str(binding.get("project") or bid))
            if found.get("state") in ("installed", "unknown"):
                # #579: a copy of the factory older than this gateway's release, beside any line above.
                # The check waits for reads at the head of the default branch for COPY_READ_SECS in
                # all, so `carrier upgrade`'s end check (120 s) is never cut by them; a read that
                # takes longer goes on alone and keeps its answer for the next check.
                from . import ee_copy_release

                late = ee_copy_release.behind(bid, str(binding.get("project") or bid),
                                              kept=bool(found.get("read_here")),
                                              wait=max(0.0, copy_deadline - time.monotonic()))
                if late:
                    warnings.append({"code": COPY_BEHIND, "binding": bid, "detail": late["sentence"],
                                     "copy": late["copy"], "release": late["gateway"],
                                     "phrase": late["phrase"],
                                     "fix": f"Say \"{late['phrase']}\" in this gateway's chat: it brings "
                                            "the repository's copy to this release in one merge request."})
        # #349: a repository whose forge refused a "blocked by" link of a route.
        from . import route_mirror

        warnings += route_mirror.off_lines(roles.get("bindings") or {})
    gateway = ee_gateway.state()  # T22: what this gateway runs
    if gateway["problem"]:
        problem("gateway_switches_invalid", f"{gateway['problem']}; until then the factory is stopped on this gateway")
    elif gateway["stopped"]:
        warnings.append({"code": "gateway_stopped", "detail": f"the factory is stopped on this gateway by "
                                                              f"{gateway['stopped_by']} at {gateway['stopped_at']}"})
    # #568: whether this gateway merges or triages a repository is that repository's own row;
    # there is no gateway-wide switch to warn about.
    serves = _serves_any(roles) if not roles.get("broken") else True
    warnings, as_expected = expected_of_added(warnings, serves, gateway)
    for w in [*problems, *warnings]:  # #538: what each one is about, for the page to name it
        where = warning_where(roles, w)
        if where:
            w["where"], w["where_kind"] = where
    return {"core": core, "app": app, "tools": tools, "shims": shims, "gateway": gateway,
            "roles": {"problem": roles_problem, "forges": forges, "tokens": tokens, "forge_gates": gates},
            "factory": factory, "problems": problems, "warnings": warnings, "as_expected": as_expected,
            "ok": not problems}


def _unread_fix(line: dict[str, Any], found: dict[str, Any]) -> dict[str, str]:
    """#538: for ``factory_not_read_here``, the switch to turn on (``To read it here, ...``) as the
    warning's own fix; nothing otherwise (no step configured, the shims down), so the page's own
    fix for the code, which names both, stays."""
    from . import ee_repo_state

    if line.get("code") != ee_repo_state.NOT_READ_HERE or "steps" not in found:
        return {}
    why = ee_repo_state._why_no_step(found)
    # Only an action (a switch to turn on); otherwise the page's own fix, which names the step and the shims.
    # The card keeps the other way out, as the page's own fix does (review of !565, round 5).
    return {"fix": f"Nothing to do if another gateway runs this repository's steps. {why}"} \
        if why.startswith("To read it here") else {}


def warning_where(roles: dict[str, Any], w: dict[str, Any]) -> tuple[str, str] | None:
    """#538: ``(name, kind)`` of the one repository (``owner/name``, kind ``repository``) or code
    host (kind ``host``) a problem or warning of the setup check is about, or ``None`` when it is
    about the gateway as a whole (a switch, Stop, a role this gateway does not hold). It names its
    ``binding``, or the credential (``ref``) and the forge it is read on: a credential that only
    bindings of one repository use is about that repository; one a code host's own roles name, or
    several repositories of one code host share, is about that host."""
    if roles.get("broken"):
        return None
    bindings = roles.get("bindings") or {}
    forges = roles.get("forges") or {}

    def host_of(fid: Any) -> str | None:
        host = (forges.get(fid) or {}).get("host") if isinstance(fid, str) else None
        return str(host) if host else None

    bid = w.get("binding")
    if isinstance(bid, str) and bid in bindings:
        return str((bindings[bid] or {}).get("project") or bid), "repository"
    ref = w.get("ref")
    if isinstance(ref, str) and ref:
        on_forges = sorted(fid for fid, f in forges.items()
                           if ref in ((f or {}).get("roles") or {}).values())
        users = [b for b in bindings.values() if isinstance(b, dict)
                 and ref in [*((b.get("roles") or {}).values()), *((b.get("crews") or {}).values())]]
        projects = sorted({str(b.get("project")) for b in users if b.get("project")})
        if not on_forges and len(projects) == 1:
            return projects[0], "repository"
        hosts = {host_of(fid) for fid in on_forges} | {host_of(b.get("forge")) for b in users}
        hosts.discard(None)
        if len(hosts) == 1:
            return hosts.pop(), "host"
    host = host_of(w.get("forge"))
    return (host, "host") if host else None


#: #518, #568: the warnings that are the normal state of a gateway that merges and triages no
#: repository (each repository's Merging and triage block says so), said together in ``as_expected``.
ADDED_EXPECTED = ("merger_not_on_gateway", "factory_not_read_here")
ADDED_GATEWAY = "serves_no_repository"


def _serves_any(roles: dict[str, Any]) -> bool:
    """Whether this gateway merges or triages at least one repository (``ee_gateway.role_here``)."""
    return any(ee_gateway.role_here(bid, role, roles) for bid in (roles.get("bindings") or {})
               for role in ee_gateway.ROLES)


def expected_of_added(warnings: list[dict[str, Any]], serves: bool,
                      gateway: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """#518: on a gateway that merges and triages no repository (*serves* false, the switch
    file readable) the warnings of that state move into one ``as_expected`` entry, which keeps
    their codes and lines; anywhere else every warning stays one."""
    added = not serves and not gateway.get("problem")
    moved = [w for w in warnings if added and w.get("code") in ADDED_EXPECTED]
    if not moved:
        return warnings, []
    detail = ("This gateway merges and triages no repository: each repository's Merging and triage block "
              "on that repository's settings page says who does.")
    if any(w.get("code") == "factory_not_read_here" for w in moved):
        detail += (" So it did not read the factory files (factory.yml and the merger) of those repositories; "
                   "it reads them once it merges or triages one: turn on Merges here or Triages here there.")
    entry = {"code": ADDED_GATEWAY, "detail": detail, "codes": [str(w.get("code")) for w in moved], "lines": moved}
    return [w for w in warnings if w not in moved], [entry]


def _can_sign_app_jwt() -> bool:
    """PyJWT with its RSA support (cryptography) importable, as ``ee_creds`` needs it."""
    try:
        from jwt.algorithms import has_crypto
    except ImportError:
        return False
    return bool(has_crypto)


#: How long GET /setup/check reuses a token's expiry read from the forge. A changed
#: credential (another token value, host or reference) is read again at once.
EXPIRY_CACHE_SECS = 3600
#: An expiry the forge did not answer (unreachable, a timeout, a 5xx) is tried again sooner.
EXPIRY_RETRY_SECS = 300
# (ref, forge id) -> (fingerprint, read at, outcome). The fingerprint is a keyed
# hash of host and token value with a per-process key: no token value is kept.
_EXPIRY_CACHE: dict[tuple[str, str], tuple[bytes, float, tuple[str, Any]]] = {}
_EXPIRY_LOCK = threading.Lock()
_FP_KEY = os.urandom(32)


# binding id -> (what was read, read at, result) for GET /setup/check; same reuse
# times as the expiries. "What was read" holds names and references, no secret.
_GATE_CACHE: dict[str, tuple[str, float, dict[str, Any]]] = {}


def _cached_gate(roles: dict[str, Any], bid: str, *, fresh: bool) -> dict[str, Any]:
    binding = roles["bindings"][bid]
    forge = roles["forges"].get(binding.get("forge")) or {}
    merger = (binding.get("roles") or {}).get(identity.MERGER) or (forge.get("roles") or {}).get(identity.MERGER)
    what = json.dumps([forge, binding.get("project"), merger, roles["credentials"].get(merger)
                       if isinstance(merger, str) else None], sort_keys=True, default=str)
    now = time.time()
    with _EXPIRY_LOCK:
        hit = _GATE_CACHE.get(bid)
    if hit and not fresh and hit[0] == what:
        ttl = EXPIRY_RETRY_SECS if hit[2].get("state") == ee_forge_gate.UNVERIFIED else EXPIRY_CACHE_SECS
        if now - hit[1] < ttl:
            return hit[2]
    gate = forge_gate(roles, bid)
    with _EXPIRY_LOCK:
        _GATE_CACHE[bid] = (what, now, gate)
    return gate


def _fingerprint(host: str, value: str) -> bytes:
    return hashlib.blake2b(f"{host}\0{value}".encode(), key=_FP_KEY, digest_size=32).digest()


def _token_expiries(roles: dict[str, Any], problems: list[dict[str, str]],
                    warnings: list[dict[str, str]], *, fresh: bool = False) -> list[dict[str, Any]]:
    """The expiry of every credential a forge or binding names for a role or a crew,
    read from its forge (in parallel: one request per token). ``token_expired`` and
    ``credential_rejected`` (most often an expired or revoked token) are problems,
    ``token_expiring`` a warning. A credential that cannot be read or sent is left
    to binding verify, which names its own code. An expiry read from the forge is
    reused for :data:`EXPIRY_CACHE_SECS` unless *fresh* or the token changed, so a
    page that checks often does not send every role token to the forge each time."""
    work: list[tuple[str, str, dict[str, Any]]] = []
    seen: set[tuple[str, str]] = set()
    for fid, forge in sorted(roles["forges"].items()):
        refs = set((forge.get("roles") or {}).values())
        for b in roles["bindings"].values():
            if b.get("forge") == fid:
                refs |= set((b.get("roles") or {}).values()) | set((b.get("crews") or {}).values())
        for ref in sorted(r for r in refs if isinstance(r, str) and r):
            if (ref, fid) not in seen:
                seen.add((ref, fid))
                work.append((ref, fid, forge))

    def one(ref: str, fid: str, forge: dict[str, Any]) -> dict[str, Any] | None:
        spec = roles["credentials"].get(ref) or {}
        row: dict[str, Any] = {"ref": ref, "forge": fid, "used_by": _users(roles, ref)}
        if spec.get("kind") == "github-app":
            return {**row, "state": "renews", "expires_at": None}
        try:
            host = _forge_host_allowed(forge)
            _check_sendable(ref, roles, host)
            tok = ee_creds.token(ref, for_host=host)
        except SetupError as exc:
            return {**row, "state": "unknown", "expires_at": None, "reason": exc.code}
        except ee_creds.CredentialError as exc:
            return {**row, "state": "unknown", "expires_at": None, "reason": exc.code}
        except Exception:  # one odd credential must not fail the whole check
            logger.warning("issue-radar-ee: expiry of %s not read", ref, exc_info=True)
            return {**row, "state": "unknown", "expires_at": None, "reason": "internal"}
        fp = _fingerprint(host, tok.value)
        with _EXPIRY_LOCK:
            hit = _EXPIRY_CACHE.get((ref, fid))
        ttl = EXPIRY_RETRY_SECS if hit and hit[2][0] == "unknown" else EXPIRY_CACHE_SECS
        if not fresh and hit and hit[0] == fp and _now() - hit[1] < ttl:
            outcome = hit[2]
        else:
            try:
                outcome = ("expires", _token_expiry(tok, forge, host))
            except SetupError as exc:
                # Rejected, or not read (host unreachable, an old GitLab): binding verify names why.
                outcome = ("rejected", None) if exc.code == "credential_rejected" else ("unknown", exc.code)
            except Exception:  # one odd credential must not fail the whole check
                logger.warning("issue-radar-ee: expiry of %s not read", ref, exc_info=True)
                outcome = ("unknown", "internal")
            with _EXPIRY_LOCK:
                _EXPIRY_CACHE[(ref, fid)] = (fp, _now(), outcome)
        if outcome[0] == "rejected":
            return {**row, "state": "rejected", "expires_at": None}
        if outcome[0] == "unknown":
            return {**row, "state": "unknown", "expires_at": None, "reason": outcome[1]}
        expires = outcome[1]
        state, days = expiry_state(expires)
        return {**row, "state": state, "expires_at": expires, "days_left": days}

    if not work:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(work))) as pool:
        rows = [r for r in pool.map(lambda w: one(*w), work) if r is not None]
    for r in rows:
        who = f"{r['ref']} ({', '.join(r['used_by']) or 'unused'})"
        if r["state"] == "rejected":
            host = roles["forges"][r["forge"]].get("host")
            problems.append({"code": "credential_rejected", "ref": r["ref"], "forge": r["forge"],
                             "message": f"{who}: {host} refused the token"})
        elif r["state"] in ("expired", "expiring"):
            note = {"code": f"token_{r['state']}", "ref": r["ref"], "forge": r["forge"],
                    "message": _expiry_note(who, r["expires_at"], r["state"], r["days_left"])}
            (problems if r["state"] == "expired" else warnings).append(note)
    return rows


def _vault_entry_missing(spec: Any) -> bool:
    """Whether *spec* is a ``crew-vault`` credential whose entry this gateway's
    vault does not hold (names only; no value is kept)."""
    if not isinstance(spec, dict) or spec.get("kind") != "crew-vault":
        return False
    try:
        from kiro_crew.config.paths import config_dir
        from kiro_crew.secrets import SecretVault

        return SecretVault(config_dir()).get(str(spec.get("name"))) is None
    except Exception:  # noqa: BLE001 - unreadable is reported by the credential read itself
        return False


def _merger_missing_note(ref: str, spec: dict[str, Any]) -> dict[str, str]:
    return {"code": "merger_secret_missing", "role": identity.MERGER, "ref": ref,
            "detail": f"{ref}: Kiro Crew's vault on this gateway has no {spec.get('name')}; "
                      "the merger does not merge here until it is put under Settings -> Secrets"}


def merger_secret_warnings(roles: dict[str, Any]) -> list[dict[str, str]]:
    """One ``merger_secret_crew_readable`` warning per merger credential whose
    secret a crew can read. Crews run as the gateway's OS user, so a ``file`` or
    ``env`` secret (and the ``file`` key of a GitHub App) is theirs to read, and
    with the merger's token a crew could merge its own merge request without a
    person's approval. Kiro Crew's vault is hidden from the agent sandbox."""
    creds = roles.get("credentials") or {}
    refs: set[str] = set()
    for holder in [*(roles.get("forges") or {}).values(), *(roles.get("bindings") or {}).values()]:
        ref = ((holder or {}).get("roles") or {}).get(identity.MERGER) if isinstance(holder, dict) else None
        if isinstance(ref, str) and ref:
            refs.add(ref)
    out = []
    for ref in sorted(refs):
        spec = creds.get(ref) or {}
        if spec.get("kind") == ee_creds.NOT_CARRIED:
            continue  # a placeholder holds no secret here (an earlier added gateway's, before its migration)
        secret_ref, secret = ref, spec
        if spec.get("kind") == "github-app":
            secret_ref = str(spec.get("private_key") or "")
            secret = creds.get(secret_ref) or {}
        if secret.get("kind") in ee_creds.CREW_HIDDEN_KINDS:
            if _vault_entry_missing(secret):
                out.append(_merger_missing_note(ref, secret))
            continue
        out.append({"code": "merger_secret_crew_readable", "role": identity.MERGER, "ref": ref,
                    "detail": f"{ref}: its secret ({secret_ref}, kind {secret.get('kind') or 'unknown'}) can be read by "
                              "every crew on this OS user; keep it in Settings -> Secrets and point the merger at "
                              "kind crew-vault (that stops reads, not a crew that rewrites the gateway's code: "
                              "the forge's own approval rule is the backstop for that)"})
    return out


def not_carried_warnings(roles: dict[str, Any]) -> list[dict[str, str]]:
    """One ``credential_not_carried`` warning per role credential of kind ``not-carried``
    that a binding of this gateway uses, the operator's included, until a value is
    entered (#235). A moved bundle leaves the person's token out this way, and step 8 of
    the move reads the code here. The merger and the triager (and a credential they name)
    are left out: such a placeholder is an earlier added gateway's mark, which the start-up
    migration removes (#568), and the row shows no account."""
    creds = roles.get("credentials") or {}
    forges = roles.get("forges") or {}

    def not_carried(ref: Any) -> bool:
        return isinstance(ref, str) and (creds.get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED

    placeholders: set[str] = set()
    for holder in [*forges.values(), *(roles.get("bindings") or {}).values()]:
        for role in (identity.TRIAGER, identity.MERGER):
            ref = ((holder or {}).get("roles") or {}).get(role) if isinstance(holder, dict) else None
            if isinstance(ref, str):
                placeholders.add(ref)
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for bid, binding in sorted((roles.get("bindings") or {}).items()):
        if not isinstance(binding, dict):
            continue
        forge = forges.get(binding.get("forge")) or {}
        uses = [(role, (binding.get("roles") or {}).get(role) or (forge.get("roles") or {}).get(role))
                for role in ROLE_NAMES if role not in (identity.TRIAGER, identity.MERGER)]
        uses += [(identity.crew_role(c), ref) for c, ref in sorted((binding.get("crews") or {}).items())]
        for role, ref in uses:
            if not not_carried(ref) or ref in placeholders or (ref, role) in seen:
                continue
            seen.add((ref, role))
            out.append({"code": "credential_not_carried", "role": role, "ref": ref, "forge": binding.get("forge"),
                        "detail": f"{ref} ({role}, binding {bid}) was not brought to this gateway: {role} actions "
                                  "here are refused until its value is entered on the Setup page"})
    return out


def operator_secret_warnings(roles: dict[str, Any]) -> list[dict[str, str]]:
    """One ``operator_secret_crew_readable`` warning per operator credential whose
    secret a crew can read (a ``file`` or ``env`` secret, see
    :func:`merger_secret_warnings`). The operator is a person: with that token a
    crew could approve its own merge request as that person, and the merger and
    the code host's approval rule would both take it for a person's approval.
    ``POST /repos/connect`` puts the token into Kiro Crew's vault."""
    creds = roles.get("credentials") or {}
    refs: set[str] = set()
    for holder in [*(roles.get("forges") or {}).values(), *(roles.get("bindings") or {}).values()]:
        ref = ((holder or {}).get("roles") or {}).get(identity.OPERATOR) if isinstance(holder, dict) else None
        if isinstance(ref, str) and ref:
            refs.add(ref)
    out = []
    for ref in sorted(refs):
        spec = creds.get(ref) or {}
        if spec.get("kind") == "github-app":  # as for the merger: its private key's kind decides
            spec = creds.get(str(spec.get("private_key") or "")) or {}
        kind = spec.get("kind")
        if not kind or kind in ee_creds.CREW_HIDDEN_KINDS or kind == ee_creds.NOT_CARRIED:
            continue  # a reference that names nothing is reported elsewhere
        out.append({"code": "operator_secret_crew_readable", "role": identity.OPERATOR, "ref": ref,
                    "detail": f"{ref}: your own token (kind {kind}) can be read by every crew on this OS user, so a "
                              "crew could approve its own merge request as you. Put it into Settings -> Secrets "
                              "(for example IR_EE_OPERATOR_TOKEN), point the operator at {kind: crew-vault, name: "
                              "IR_EE_OPERATOR_TOKEN} with ee-config apply, then delete and rotate the old token. A "
                              "token given when a repository is connected goes into the vault by itself"})
    return out


# ------------------------------------------------------------------ routes


async def _gate(request: web.Request, op: str) -> web.Response | None:
    """Owner only; never an internal-secret caller; JSON for POST and PUT."""
    if request.get("internal_auth") is True or request.get("kirocrew_agent_session"):
        _audit(op, "denied", error="internal caller")
        return _err(403, "owner_only", "the setup routes are for the gateway owner only")
    from kiro_crew.dashboard.handlers._shared import require_owner_dashboard_request

    denied = await require_owner_dashboard_request(request, f"issue_radar_ee.setup.{op}")
    if denied is not None:
        return denied
    if request.method in ("POST", "PUT") and request.content_type != "application/json":
        return _err(415, "json_required", "send Content-Type: application/json")
    return None


async def _body(request: web.Request) -> dict[str, Any]:
    if not request.can_read_body:
        return {}
    try:
        raw = await request.json()
    except Exception:  # noqa: BLE001 - the parser's message is not echoed
        raise SetupError(400, "bad_request", "request body must be JSON") from None
    if not isinstance(raw, dict):
        raise SetupError(400, "bad_request", "request body must be a JSON object")
    return raw


async def _agent_ready(request: web.Request) -> bool | None:
    """The core's latched session readiness for ``GET /setup/check``
    (:func:`core_agent_ready`)."""
    return await core_agent_ready(request.app.get("kiro_prerequisite_service"))


async def core_agent_ready(service: Any) -> bool | None:
    """The core's latched session readiness (``KiroPrerequisiteService``), which
    never probes; ``None`` when this gateway has no such service. The one answer of
    ``GET /setup/check`` and of the chat's ``ee-gateway check`` (``ee_door``).

    #785: that readiness can say yes while every KAS chat is refused ("Sign in to Kiro
    to send a prompt"): the next spawn takes Kiro Crew's own engine and nothing signs
    it in. So a "ready" answer is also asked :func:`_kas_lacks_sign_in`, and the setup
    check names ``agent_not_ready`` then too."""
    ready = getattr(service, "session_ready", None)
    if ready is None:
        return None
    try:
        answer = bool(await ready())
    except Exception:  # noqa: BLE001 - an unreadable answer is "not checked", not "not ready"
        return None
    if answer and await asyncio.to_thread(_kas_lacks_sign_in):
        return False
    return answer


def _kas_lacks_sign_in() -> bool:
    """Whether a new chat of this gateway would be refused for lack of a Kiro sign-in
    (#785): KAS is the main harness and the core says its next spawn takes Kiro Crew's
    own engine with no usable Kiro Crew sign-in and no ``KIRO_API_KEY`` the engine
    signs in with. The same question the core's dashboard asks
    (``dashboard/handlers/kas_bundle._chat_needs_sign_in`` of Kiro Crew 0.14.0), so
    the check never guesses the route. ``False`` on a core without that answer and
    whenever it cannot be read. Blocking."""
    try:
        from kiro_crew.agent_sdk import kas_bundle
        from kiro_crew.agent_sdk.backends import ACP_BACKEND_KAS
        from kiro_crew.config.loader import KiroCrewConfig

        if KiroCrewConfig.load().agent.acp_backend != ACP_BACKEND_KAS:
            return False
        return bool(kas_bundle.bundle_route_lacks_sign_in())
    except Exception:  # noqa: BLE001 - an older core or an unreadable answer: not checked
        return False


#: Operations whose function writes its own audit line, success or refusal, with what it was
#: about (#496: one line per token read, naming the role and the repository), so the handler
#: adds none.
SELF_AUDITED = frozenset({"binding_role_token_read"})


def _handler(op: str, fn: Callable[..., Any], *, params: tuple[str, ...] = (), body: bool = False):
    async def handle(request: web.Request) -> web.Response:
        denied = await _gate(request, op)
        if denied is not None:
            return denied
        try:
            args = [request.match_info.get(p, "") for p in params]
            if body:
                args.append(await _body(request))
            if fn is setup_check:
                args.append(await _agent_ready(request))
                args.append(request.query.get("fresh") == "1")
            result = await asyncio.to_thread(partial(fn, *args))
        except SetupError as exc:
            if op not in SELF_AUDITED:
                _audit(op, "denied" if exc.status < 500 else "error", error=exc.code)
            return _err(exc.status, exc.code, exc.message, exc.extra)
        except ee_creds.CredentialError as exc:
            # The broker's messages name references and paths, never values.
            if op not in SELF_AUDITED:
                _audit(op, "denied", error=_code(exc))
            return _err(400, _code(exc), exc.message)
        if request.method != "GET" and op not in SELF_AUDITED:
            _audit(op, "success")
        return web.json_response(result)

    handle.__name__ = f"setup_{op}"
    return handle


def _connect_repo(body: dict[str, Any]) -> dict[str, Any]:
    from . import ee_connect  # imports this module

    return ee_connect.connect_repo(body)


def _connect_preview(body: dict[str, Any]) -> dict[str, Any]:
    from . import ee_connect

    return ee_connect.connect_preview(body)


ROUTES: tuple[tuple[str, str, str, Callable[..., Any], tuple[str, ...], bool], ...] = (
    ("GET", "/setup/check", "check", setup_check, (), False),
    ("GET", "/setup/app", "app_version", app_version, (), False),
    ("GET", "/credentials", "credentials_list", list_credentials, (), False),
    ("PUT", "/credentials/{ref}", "credential_put", put_credential, ("ref",), True),
    ("POST", "/credentials/{ref}/secret", "credential_secret", store_secret, ("ref",), True),
    ("DELETE", "/credentials/{ref}", "credential_delete", delete_credential, ("ref",), False),
    ("POST", "/credentials/{ref}/verify", "credential_verify", verify_credential, ("ref",), True),
    ("GET", "/forges", "forges_list", list_forges, (), False),
    ("PUT", "/forges/{id}", "forge_put", put_forge, ("id",), True),
    ("POST", "/forges/allow-host", "forge_allow_host", allow_host, (), True),
    ("GET", "/bindings", "bindings_list", list_bindings, (), False),
    ("PUT", "/bindings/{id}", "binding_put", put_binding, ("id",), True),
    ("DELETE", "/bindings/{id}", "binding_delete", delete_binding, ("id",), False),
    ("POST", "/bindings/{id}/verify", "binding_verify", verify_binding, ("id",), False),
    ("GET", "/shims", "shims", shim_status, (), False),
    ("POST", "/shims/install", "shims_install", install_shims, (), False),
    ("POST", "/repos/connect", "repo_connect", _connect_repo, (), True),
    ("POST", "/repos/connect/preview", "repo_connect_preview", _connect_preview, (), True),
)


def register_routes(app: web.Application) -> None:
    """Add the setup routes; ``routes._require_enabled`` runs them as ``operator``."""
    from . import ee_account_create, ee_account_manage, ee_accounts, ee_remove, ee_repo_state, routes

    from . import ee_role_rows  # #496: the "Merging and triage" block of each repository

    for method, path, op, fn, params, body in (*ROUTES, *ee_repo_state.ROUTES, *ee_accounts.ROUTES,
                                               *ee_account_create.ROUTES, *ee_account_manage.ROUTES,
                                               *ee_role_rows.ROUTES):
        app.router.add_route(method, f"{BASE}{path}", routes._require_enabled(_handler(op, fn, params=params, body=body)))
    # #202: removal also checks that nothing is finishing, which reads the slots, so it has its own handler.
    ee_remove.register(app)
    from . import ee_needs_you_actions  # on its own lines: the tables above change often

    from . import ee_owner_cmd  # #139: what an agent asks to do as the owner, and her decision

    for method, path, op, fn, params, body in (*ee_needs_you_actions.ROUTES, *ee_owner_cmd.ROUTES):
        app.router.add_route(method, f"{BASE}{path}", routes._require_enabled(_handler(op, fn, params=params, body=body)))
    from . import ee_factory_start  # "New product on the factory" (#80)

    from . import ee_mr_chat  # "Chat about this MR" (#660)

    for method, path, op, fn, params, body in (*ee_factory_start.ROUTES, *ee_mr_chat.ROUTES):
        app.router.add_route(method, f"{BASE}{path}", routes._require_enabled(_handler(op, fn, params=params, body=body)))
    from . import ee_release  # the release channel's reading side (#260)

    for method, path, op, fn, params, body in ee_release.ROUTES:
        app.router.add_route(method, f"{BASE}{path}", routes._require_enabled(_handler(op, fn, params=params, body=body)))
    from . import ee_release_notice  # the notice (#271): the look reaches the bell, so its own handler

    ee_release_notice.register(app)
    from . import ee_release_update  # the update after the yes (#272): it starts the updater

    ee_release_update.register(app)
    from . import ee_design

    ee_design.register(app)
    from . import ee_github_pass  # GitHub Apps in one pass; its routes read the request's own address

    ee_github_pass.register(app)
    from . import ee_github_return  # the one GET that stores something: its own gate, a redirect for an answer

    ee_github_return.register(app)
    from . import ee_pull_files  # reads the query string, so it has its own handler

    app.router.add_get(f"{BASE}/pull/files", routes._require_enabled(ee_pull_files.handle))
    # Stop, Hard stop and Resume reach the event loop and the slots (#166), so /gateway has its own handler.
    app.router.add_get(f"{BASE}/gateway", routes._require_enabled(ee_gateway.handle))
    app.router.add_put(f"{BASE}/gateway", routes._require_enabled(ee_gateway.handle))
    from . import ee_activity  # what the gateway's own processes did (#710); reads the query string

    app.router.add_get(f"{BASE}/activity", routes._require_enabled(ee_activity.handle))
    from . import ee_uploads  # answers with a picture, not JSON (#37)

    app.router.add_get(f"{BASE}/upload", routes._require_enabled(ee_uploads.handle))

"""The app's own ``gh`` calls under the acting role's GitHub account (#6, design v0.1 T3).

:func:`run_gh` does what upstream ``kiro_crew.github_runner.run_gh`` does, in the
same order, and adds the acting role's token:

1. ``argv[0]`` must be an absolute path (the caller resolved and validated it);
2. a SEL ``invoked`` event is written before anything else happens; if it cannot
   be written the call is refused (audit or deny);
3. the role's credential is resolved through ``identity.credential_for`` and
   turned into a token by the broker (``ee_creds.token``). A
   :class:`ee_creds.CredentialError` refuses the call; it never falls back to
   the host's own ``gh`` login;
4. the child gets ``github_runner.gh_env(pin_host)`` with ``GH_TOKEN`` set to
   the role's token, ``GITHUB_TOKEN`` and the enterprise tokens removed and
   ``GH_CONFIG_DIR`` pointed at ``~/.issue-radar-ee/gh``, which holds no login,
   so the owner's ``~/.config/gh`` is never read under a role;
5. bytes are decoded as strict UTF-8 and an outcome event is written.

When ``identity.credential_for`` gives no credential (the role store is empty,
or the call is ``operator``/``automation`` with nothing configured for them:
decision 13 of the plan) the environment is exactly ``gh_env(pin_host)``, as
upstream: the owner's own login.

GitHub is github.com only in v0.1 (decision 7). The token goes into the child's
``GH_TOKEN`` and nowhere else: not into argv, not into a log line, not into an
exception message.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

from kiro_crew import github_runner

from . import ee_creds, identity

logger = logging.getLogger(__name__)

GITHUB_HOST = "github.com"
# Ambient tokens a role's child must not see next to its own GH_TOKEN: gh prefers
# GH_TOKEN, but an enterprise token or a GITHUB_TOKEN of the gateway is still the
# owner's credential and has no business in a role's process.
_OWNER_TOKEN_KEYS = ("GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
_JWT_PACKAGES = ("jwt", "cryptography")


def gh_config_dir() -> str:
    """``~/.issue-radar-ee/gh``: an empty gh config directory for role calls."""
    d = ee_creds.ee_home() / "gh"
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(d, 0o700)
    return str(d)


def _missing_jwt_packages() -> list[str]:
    return [name for name in _JWT_PACKAGES if importlib.util.find_spec(name) is None]


def _jwt_missing_error(ref: str) -> ee_creds.CredentialError | None:
    missing = _missing_jwt_packages()
    if not missing:
        return None
    return ee_creds.CredentialError(
        "credential_unreadable",
        f"{ref}: a GitHub App credential needs PyJWT[crypto] in the gateway's Python "
        f"(missing: {', '.join(missing)}); install it, or use a personal access token",
    )


def _spec(ref: str) -> dict[str, Any]:
    spec = ee_creds.load_roles(ee_creds.roles_path())["credentials"].get(ref)
    return spec if isinstance(spec, dict) else {}


def role_token(host: str = GITHUB_HOST) -> ee_creds.Token | None:
    """The acting role's token for *host*, or ``None`` for "the owner's own login".

    Raises :class:`ee_creds.CredentialError`: the call must be refused then.
    """
    ref = identity.credential_for(host)
    if ref is None:
        return None
    try:
        return ee_creds.token(ref, for_host=host, roles_file=ee_creds.roles_path())
    except ee_creds.CredentialError:
        # ee_creds reports a missing `cryptography` as a bad PEM; name the package.
        if _spec(ref).get("kind") == "github-app":
            better = _jwt_missing_error(ref)
            if better is not None:
                raise better from None
        raise


def role_env(pin_host: str = GITHUB_HOST) -> dict[str, str]:
    """The child environment for a ``gh`` call by the acting role."""
    env = github_runner.gh_env(pin_host=pin_host)
    tok = role_token(pin_host or GITHUB_HOST)
    if tok is None:
        return env
    for key in [k for k in env if k.upper() in _OWNER_TOKEN_KEYS]:
        del env[key]
    env["GH_TOKEN"] = tok.value
    env["GH_CONFIG_DIR"] = gh_config_dir()
    env["GH_HOST"] = pin_host or GITHUB_HOST
    return env


def _audit(caller: str, target: str, outcome: str, *, error: str = "", critical: bool = False) -> None:
    """SEL event for a gh spawn, under the same operation name as upstream
    (``core:issue-radar`` -> ``issue_radar.gh_run``). ``critical`` failures
    propagate so the caller can refuse the spawn."""
    namespace = caller.split(":", 1)[-1].replace("-", "_") or "github_runner"
    try:
        from kiro_crew.sel import sel

        sel().log_api_access(
            caller=caller,
            operation=f"{namespace}.gh_run",
            outcome=outcome,
            source="builtin-app",
            resources=target[:200],
            error=error[:200] if error else "",
            critical=critical,
        )
    except Exception:
        if critical:
            raise
        logger.warning("SEL gh spawn audit failed for %s", caller, exc_info=True)


def run_gh(
    argv: Sequence[str],
    *,
    timeout: float,
    input_text: str | None = None,
    audit_caller: str,
    pin_host: str = "",
) -> subprocess.CompletedProcess[str]:
    """``github_runner.run_gh`` under the acting role's GitHub credential.

    Same contract as upstream: :class:`github_runner.SetupError` for a relative
    ``argv[0]``, an unwritable audit log or undecodable output;
    ``FileNotFoundError`` and ``subprocess.TimeoutExpired`` re-raised after the
    outcome event; a non-zero exit returned as it is. In addition
    :class:`ee_creds.CredentialError` when the role's credential is missing or
    unreadable; no process is started then.
    """
    if not argv or not os.path.isabs(argv[0]):
        raise github_runner.SetupError(
            "run_gh requires a validated absolute gh path as argv[0] — resolve it with resolve_gh()"
        )
    operation = f"gh {' '.join(argv[1:3])}"
    try:
        _audit(audit_caller, operation, "invoked", critical=True)
    except Exception as exc:
        raise github_runner.SetupError("gh spawn audit unavailable — refusing to run gh unaudited") from exc
    try:
        env = role_env(pin_host)
    except ee_creds.CredentialError as exc:
        _audit(audit_caller, operation, "failure", error=exc.code)
        raise
    except Exception as exc:  # e.g. an unwritable ~/.issue-radar-ee: refuse, audited
        _audit(audit_caller, operation, "failure", error=type(exc).__name__)
        raise ee_creds.CredentialError(
            "credential_unreadable", f"cannot prepare the role's gh environment ({type(exc).__name__})"
        ) from None
    try:
        # Bytes, decoded strictly below, for the reason upstream run_gh gives.
        proc = subprocess.run(
            list(argv),
            capture_output=True,
            timeout=timeout,
            check=False,
            input=input_text.encode("utf-8") if input_text is not None else None,
            env=env,
        )
    except FileNotFoundError:
        _audit(audit_caller, operation, "failure", error="gh not found")
        raise
    except subprocess.TimeoutExpired:
        _audit(audit_caller, operation, "failure", error=f"timeout after {timeout}s")
        raise
    except OSError as exc:
        _audit(audit_caller, operation, "failure", error=type(exc).__name__)
        raise
    try:
        decoded = subprocess.CompletedProcess(
            proc.args,
            proc.returncode,
            stdout=proc.stdout.decode("utf-8") if proc.stdout is not None else None,
            stderr=proc.stderr.decode("utf-8") if proc.stderr is not None else None,
        )
    except UnicodeDecodeError as exc:
        _audit(audit_caller, operation, "failure", error="undecodable output")
        raise github_runner.SetupError(f"gh returned output that is not valid UTF-8 (at byte {exc.start})") from exc
    if decoded.returncode != 0:
        _audit(audit_caller, operation, "failure", error=f"exit {decoded.returncode}")
    else:
        _audit(audit_caller, operation, "ok")
    return decoded


# ------------------------------------------------------------ GitHub App login


def _http_get(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    """GET; (status, body). A seam for tests. Never follows a redirect: a 3xx
    raises ``ee_creds.RedirectRefused`` and the JWT goes nowhere else."""
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with ee_creds.open_no_redirect(req, timeout=ee_creds.TIMEOUT_SECS) as resp:
            return resp.status, resp.read()
    except ee_creds.RedirectRefused:
        raise
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def is_github_app(ref: str | None) -> bool:
    return bool(ref) and _spec(str(ref)).get("kind") == "github-app"


_APP_LOGIN_TTL = 600.0
_app_logins: dict[tuple[str, str], tuple[float, str]] = {}


def app_login_for_current_role(host: str = GITHUB_HOST) -> str | None:
    """``<slug>[bot]`` when the acting role on *host* uses a GitHub App, else
    ``None`` (the caller reads ``GET /user`` as usual). An installation token
    cannot read ``/user``, so ``github_client.get_current_login`` asks this first.
    Cached per reference and spec for ten minutes. Raises
    :class:`ee_creds.CredentialError` for a refused role."""
    ref = identity.credential_for(host)
    if not is_github_app(ref):
        return None
    k = (str(ref), json.dumps(_spec(str(ref)), sort_keys=True))
    hit = _app_logins.get(k)
    now = time.monotonic()
    if hit and now - hit[0] < _APP_LOGIN_TTL:
        return hit[1]
    login = github_app_login(str(ref))
    _app_logins[k] = (now, login)
    return login


def github_app_login(ref: str) -> str:
    """``<slug>[bot]`` for the GitHub App behind credential *ref* (``GET /app``).

    An installation token cannot read ``/user`` or ``/app``, so this uses the
    App's own JWT from the broker (``ee_creds.github_app_jwt``)."""
    missing = _jwt_missing_error(ref)
    if missing is not None and is_github_app(ref):
        raise missing
    assertion = ee_creds.github_app_jwt(ref, roles_file=ee_creds.roles_path())
    try:
        status, body = _http_get(f"{ee_creds.GITHUB_API}/app", ee_creds.github_headers(assertion))
    except ee_creds.RedirectRefused as exc:
        raise ee_creds.CredentialError(
            "credential_unreadable", f"{ref}: GitHub answered HTTP {exc.code}, {exc.reason}"
        ) from None
    except (OSError, TimeoutError) as exc:
        raise ee_creds.CredentialError(
            "credential_unreadable", f"{ref}: GitHub did not answer ({type(exc).__name__})"
        ) from None
    if status != 200:
        raise ee_creds.CredentialError("credential_unreadable", f"{ref}: GitHub refused GET /app (HTTP {status})")
    try:
        slug = json.loads(body)["slug"]
    except (ValueError, KeyError, TypeError):
        raise ee_creds.CredentialError("credential_unreadable", f"{ref}: unexpected answer from GitHub") from None
    if not isinstance(slug, str) or not slug:
        raise ee_creds.CredentialError("credential_unreadable", f"{ref}: GitHub returned no app slug")
    return f"{slug}[bot]"

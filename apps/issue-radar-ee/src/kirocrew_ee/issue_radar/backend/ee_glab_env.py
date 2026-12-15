"""The acting role's GitLab token in a ``glab`` child's environment (EE #6, design v0.1 T2).

``gitlab_client._glab_env`` builds upstream's minimal, host-pinned environment and
then calls :func:`apply_role`:

* the acting role (``identity.current_role``/``current_binding``) has a credential
  on the host -> ``GITLAB_TOKEN`` is that role's token, read through the broker
  with ``for_host`` and an explicit ``roles_file``; ``GITLAB_HOST`` is the pinned
  host; ``GLAB_CONFIG_DIR`` is ``~/.issue-radar-ee/glab``, which holds no token, so
  the owner's own glab login (config file or keychain) is never read under a role.
  Upstream withholds the ambient ``GITLAB_TOKEN`` from non-gitlab.com hosts because
  it has no host binding; this one is issued for the one pinned host, so that
  reason does not apply.
* no credential (EE not set up, or ``operator``/``automation`` not configured) ->
  the environment is left as upstream built it: the owner's own login.
* the role is refused (a crew or step role without a credential, a broken
  ``roles.json``, an unreadable secret) -> ``ee_creds.CredentialError`` propagates
  and ``gitlab_client._glab_run`` refuses the call without spawning.

The token goes into the child's environment only, never into argv (``ps`` shows
argv to every local user), a log line or an exception message.
"""

from __future__ import annotations

import logging
import os

from . import ee_creds, identity
from .errors import ProviderPermissionError

logger = logging.getLogger(__name__)

#: The whole ``config.yml`` of the role config directory: no hosts, no token. The
#: crew shim uses the same directory (T4); ``git_protocol: https`` makes ``glab
#: repo clone`` give an HTTPS remote, which the role's credential helper serves.
GLAB_CONFIG = "check_update: false\ngit_protocol: https\n"


def _needs_reset(text: str | None) -> bool:
    """Whether ``config.yml`` must be rewritten: missing, unreadable, with a
    ``hosts:`` section or a token (``glab auth login`` run by hand with this
    directory), or without ``check_update: false`` or ``git_protocol: https``.
    glab itself adds keys such as ``last_seen_version`` on its first run; those
    are kept, otherwise glab prints its release notes on every call."""
    if text is None:
        return True
    lines = [line.strip() for line in text.splitlines()]
    if "check_update: false" not in lines or "git_protocol: https" not in lines:
        return True
    return any(line.startswith(("hosts:", "token:")) or "token" in line.split(":", 1)[0] for line in lines)


def config_dir() -> str:
    """``~/.issue-radar-ee/glab``, a glab config directory that holds no token."""
    d = ee_creds.ee_home() / "glab"
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    # mkdir's mode applies only to directories it creates; ~/.issue-radar-ee also
    # holds secrets/ and cache/.
    os.chmod(ee_creds.ee_home(), 0o700)
    os.chmod(d, 0o700)
    cfg = d / "config.yml"
    try:
        current: str | None = cfg.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        current = None
    if _needs_reset(current):
        ee_creds._write_private(cfg, GLAB_CONFIG)  # 0600: glab refuses any other mode
    return str(d)


def apply_role(env: dict[str, str], host: str) -> dict[str, str]:
    """*env* with the acting role's token for *host* (see the module docstring).
    Raises ``ee_creds.CredentialError`` when the role is refused."""
    # glab sends `POST /api/v4/usage_data/track_event` with the token after each call (#26): a
    # second token-bearing, write-shaped request for nothing. Off for every role.
    env = {**env, "GLAB_SEND_TELEMETRY": "false"}
    ref = identity.credential_for(host)
    if not ref:
        return env
    tok = ee_creds.token(ref, for_host=host, roles_file=ee_creds.roles_path())
    try:
        cfg = config_dir()
    except OSError as exc:
        # Without the token-free directory glab would read the owner's config.
        raise ee_creds.CredentialError(
            "credential_unreadable", f"cannot prepare {ee_creds.ee_home() / 'glab'} ({exc.strerror})"
        ) from None
    from . import ee_via

    # A GitLab behind single sign-on: glab's own two variables send the API calls
    # to the forge's local sign-in proxy. Read from the store, never from the caller.
    return {**env, "GITLAB_TOKEN": tok.value, "GITLAB_HOST": host, "GLAB_CONFIG_DIR": cfg, **ee_via.glab_env(host)}


def refusal(role: str, exc: ee_creds.CredentialError) -> ProviderPermissionError:
    """The error a refused glab call raises. The broker's detail (reference names,
    paths) goes to the gateway log for the operator; the caller, which may be a
    crew, gets only the role and the code."""
    logger.warning("issue-radar-ee: GitLab call refused for %s: %s", role, exc.message)
    hint = ee_creds.NOT_CARRIED_HINT if exc.code == "credential_not_carried" else ""
    return ProviderPermissionError(f"GitLab call refused for {role} ({exc.code}){hint}")

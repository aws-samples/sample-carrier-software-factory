"""Whether the ``glab`` EE runs drops the role's token (#25).

EE gives each role's ``glab`` call its token in ``GITLAB_TOKEN`` (``ee_glab_env``).
A ``glab`` on the gateway's ``PATH`` that is a person's wrapper script can unset
that variable before it calls the real program; every role's call then reaches
GitLab with no token, and glab says it is not signed in, or GitLab answers 404.
Neither points at the wrapper.

So after such a failure (the owner's choice on #25), and once at every gateway start
(:func:`check_at_start`, which #383 asked for), :func:`dropped_token_note` asks for the
account twice with the same role: ``glab api user`` and the GitLab API directly with the role's token.
When the direct answer names the account and glab's does not (it fails, or names
another), the token is fine and the ``glab`` in between lost it: the note says so,
with the glab's path. A project that is really missing answers both the same way,
so a plain 404 is not taken for a dropped token.
"""

from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)

#: ``ProviderSetupError.reason`` of a glab call whose glab dropped the token.
REASON = "glab_token_dropped"


def message(glab: str, host: str) -> str:
    return (f"the glab at {glab} does not pass the role's token to {host} (the direct API accepts it): "
            "a wrapper may be dropping GITLAB_TOKEN; put the real glab first on the gateway's PATH")


def _glab_login(host: str) -> str:
    """``glab api user`` under the current role: the login, or ``""`` when glab
    fails. Its own failure is not probed again (:data:`_probing`)."""
    from . import gitlab_client
    from .errors import ProviderCliError

    try:
        data = gitlab_client._glab_api("user", host=host)
    except ProviderCliError:
        return ""
    return str(data.get("username") or "") if isinstance(data, dict) else ""


#: Set while a probe runs, so the probe's own glab failure does not start another.
_probing = threading.local()


def dropped_token_note(host: str) -> str | None:
    """After a role's glab call on *host* failed as not signed in, or with 404, and at
    start (:func:`check_at_start`): the sentence for the person when GitLab names the account for the role's token
    directly and ``glab api user`` does not; ``None`` when both agree, when the
    call ran under the owner's own login, or when a read cannot be made. Two reads,
    never raised out of."""
    from . import ee_creds, ee_setup_routes, ee_via, gitlab_client, identity

    if getattr(_probing, "on", False):
        return None
    _probing.on = True
    try:
        ref = identity.credential_for(host)
        if not ref:
            return None  # the owner's own glab login: no token of EE's to compare
        roles = ee_creds.load_roles()
        if (roles["credentials"].get(ref) or {}).get("kind") in ("github-app", ee_creds.NOT_CARRIED):
            return None
        ee_setup_routes._check_sendable(ref, roles, host)  # the token goes to its own host only
        tok = ee_creds.token(ref, for_host=host, roles_file=ee_creds.roles_path())
        user, _ = ee_setup_routes._get_json(host, f"{ee_via.api_base(host)}/user", {"PRIVATE-TOKEN": tok.value})
        direct = str(user.get("username") or "")
        if not direct:
            return None
        via_glab = _glab_login(host)
    except Exception as exc:  # noqa: BLE001 - not known: the glab's own error stands
        logger.debug("issue-radar-ee: direct check after a glab failure on %s not made: %s", host, type(exc).__name__)
        return None
    finally:
        _probing.on = False
    if via_glab.casefold() == direct.casefold():
        return None
    return message(gitlab_client.glab_path(), host)


#: ``{host: sentence}`` of the last start check (:func:`check_at_start`), for ``GET /setup/check``.
_start_notes: dict[str, str] = {}


#: What the start check's problem asks the person to do (``GET /setup/check``).
START_REMEDY = ("this gateway looks its glab up again at its next start: give it a PATH with the real "
                "glab first (for a home of install.sh, run its upgrade with --new-path from a shell "
                "where `command -v glab` is the real one), then restart the gateway")


def start_notes() -> dict[str, str]:
    return dict(_start_notes)


def check_at_start() -> None:
    """#383: each time the shims are installed (``ee_shim.startup``: app start, ``POST
    /shims/install``, an ``ee-config apply`` that changes them), for each GitLab host where a role has a credential, the
    comparison of :func:`dropped_token_note` under one such role (``automation`` when it has
    one). The owner asked for this call on #383, after a glab that dropped the token went
    unnoticed for 25 minutes: crews only saw "401 Unauthorized" and "404 Project Not Found".
    The finding goes to ``GET /setup/check`` as a problem (:data:`REASON`) that names the
    glab's path; no token is printed. The glab is also marked in ``shims.json`` to be looked
    up again at the next start (``ee_shim.recheck_real``): a kept glab that drops the token
    would otherwise stay the real one whatever the ``PATH``. Never raised out of."""
    from . import ee_creds, ee_shim, gitlab_client, identity

    notes: dict[str, str] = {}
    try:
        roles = ee_creds.load_roles()
        forges = [] if roles.get("broken") else (roles.get("forges") or {}).values()
        hosts = sorted({str(f["host"]) for f in forges
                        if isinstance(f, dict) and f.get("kind") == "gitlab" and f.get("host")})
        for host in hosts:
            picked = identity.automated_roles(host)
            if not picked:
                continue
            role = identity.AUTOMATION if identity.AUTOMATION in picked else picked[0]
            with identity.acting_as(role):
                # Twice: one failed read (a timeout, a 5xx) also leaves glab naming no account.
                note = dropped_token_note(host) and dropped_token_note(host)
            if note:
                notes[host] = note
                logger.warning("issue-radar-ee: %s", note)
        if notes:
            ee_shim.recheck_real("glab", gitlab_client.glab_path())
    except Exception as exc:  # noqa: BLE001 - a check that cannot run must not stop the start
        logger.debug("issue-radar-ee: glab start check not made: %s", type(exc).__name__)
    _start_notes.clear()
    _start_notes.update(notes)

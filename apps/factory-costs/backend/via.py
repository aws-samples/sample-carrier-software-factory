"""A GitLab behind single sign-on, read through the forge's local sign-in proxy (#306).

Some GitLab installs answer every request with the company's sign-in page (a 302) until the
caller has signed in; a token alone does not get through. The factory then reaches the code
host through a local sign-in proxy: Issue Radar EE's ``roles.json`` names, for that GitLab
forge, its ``host`` and the proxy's loopback address ``via`` (Issue Radar EE's
``docs/modules/config.md``, "A GitLab behind single sign-on").

Factory Costs reads that file at each refresh, so a forge changed later is followed and the
app keeps no copy of it. For the GitLab forge whose ``host`` is the Forge URL's host and that
has a ``via``, every call goes to ``<via>/api/v4/...`` and ``<via>/api/graphql`` with the same
token, exactly as Issue Radar EE's own client sends it (``backend/ee_via.py``). The rules are
that module's:

* ``via`` is checked at every use: http(s), on 127.0.0.1, [::1] or localhost, with a port and
  nothing else. Any other value stops the read with an error and sends nothing: the token
  never goes to an address that is not on this machine.
* one ``via`` for two forge hosts stops the read too: the proxy could not tell them apart.
* a call to ``via`` never goes through an outbound web proxy (it is plain http with the token
  in a header) and never follows a redirect.

No radar, no forge for the host, or a forge without ``via``: nothing changes, the calls go to
the Forge URL as before.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .common import NoRedirect

#: The app whose forges the factory uses.
RADAR_APP = "issue-radar-ee"
#: ``localhost`` is a name, which each client resolves on its own; the two others are addresses.
LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
#: For calls to a ``via`` address: no outbound web proxy, no redirect.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
_MAX_ROLES_BYTES = 1 << 20


class ViaError(ValueError):
    """The forge's ``via`` cannot be used; the message names the host and the reason, never a secret."""


def roles_file() -> Path | None:
    """Issue Radar EE's ``roles.json`` on this gateway, or ``None`` outside a gateway."""
    try:
        from kiro_crew.apps.manager_records import app_dir
    except ImportError:
        return None
    return app_dir(RADAR_APP) / "data" / "roles.json"


def _roles() -> dict[str, Any]:
    path = roles_file()
    if path is None:
        return {}
    try:
        with path.open("rb") as fh:
            raw = fh.read(_MAX_ROLES_BYTES + 1)
        if len(raw) > _MAX_ROLES_BYTES:
            return {}
        data = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def check(value: object) -> str:
    """*value* as ``scheme://host:port``, or ``ViaError`` with the reason (``ee_via.check``)."""
    if not isinstance(value, str) or not value or value != value.strip():
        raise ViaError("via must be an address like http://127.0.0.1:9000")
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        raise ViaError("via must be an address like http://127.0.0.1:9000") from None
    if parts.scheme not in ("http", "https"):
        raise ViaError("via must start with http:// or https://")
    if parts.username is not None or parts.password is not None or parts.path not in ("", "/") \
            or parts.query or parts.fragment:
        raise ViaError("via must be only an address and a port, with no login, path or query")
    host = (parts.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise ViaError("via must be on this machine: 127.0.0.1, [::1] or localhost")
    if not port:
        raise ViaError("via needs a port")
    return f"{parts.scheme}://{'[' + host + ']' if ':' in host else host}:{port}"


def _norm(host: object) -> str:
    return str(host or "").strip().lower().rstrip(".")


def _forges(roles: dict[str, Any]) -> list[dict[str, Any]]:
    forges = roles.get("forges")
    return [f for f in forges.values() if isinstance(f, dict)] if isinstance(forges, dict) else []


def of_base(base: str, roles: dict[str, Any] | None = None) -> str | None:
    """The checked ``via`` of the GitLab forge on *base*'s host, or ``None`` when it has none.

    Raises :class:`ViaError` when the stored value cannot be used: the read must not run."""
    roles = _roles() if roles is None else roles
    try:
        host = _norm(urlsplit(base).hostname)
    except ValueError:
        return None
    if not host:
        return None
    for forge in _forges(roles):
        if forge.get("kind") != "gitlab" or forge.get("via") is None or _norm(forge.get("host")) != host:
            continue
        try:
            address = check(forge["via"])
        except ViaError as exc:
            raise ViaError(f"the radar's sign-in proxy (via) for {host}: {exc}") from None
        for other in _forges(roles):
            if _norm(other.get("host")) in ("", host) or other.get("via") is None:
                continue
            try:
                same = check(other["via"]) == address
            except ViaError:
                continue  # that forge refuses on its own
            if same:
                raise ViaError(f"the radar's sign-in proxy (via) for {host} is also set for another host")
        return address
    return None

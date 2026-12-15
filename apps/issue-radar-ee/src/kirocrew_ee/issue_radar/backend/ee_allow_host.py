"""Allow a self-hosted GitLab address from the setup page (``POST /forges/allow-host``).

The gateway talks to gitlab.com and to the hosts in the core's
``dashboard.gitlab_hosts`` list, nothing else (``gitlab_client``, rule 1). Before
this route the list could only be changed in a terminal (``kirocrew config set``).

What the route does, and does not do:

* It appends ONE host to ``dashboard.gitlab_hosts`` in ``config.json`` through the
  core's own locked writer (``kiro_crew.config.loader.update_config_locked``, the
  writer ``kirocrew config set`` uses). That writer drops the core's config cache,
  and the app reads the list on every request, so the host works at once: no
  restart. Hosts already listed are kept as they are.
* It never calls the host. It only resolves its name, to refuse an address that is
  not public.
* It is no second allowlist and no way around the core's: every later call is
  still checked against ``dashboard.gitlab_hosts`` where it always was.

Refused, each with its own code (``docs/modules/config.md``, "Allowing a GitLab
address"): anything but a lowercase ``host`` or ``host:port``; a host that is, or
resolves to, a loopback, private, link-local or otherwise non-public address; a
name that does not resolve (it cannot be checked); a host another host list of the
dashboard already has. A host that is already allowed is answered ``added: false``
without any of these checks, so a private GitLab the owner allowed in a terminal
keeps working.

Allowing a host moves no stored token to it: ``ee_creds.token`` holds every token
to the host it was first used on, and ``PUT /forges`` refuses to move a forge that
has accounts (``ee_setup_routes.check_forge_tokens``).

shortcut: the address check runs once, when the host is added. A public name that
is later pointed at a private address is not noticed. Later calls rely on HTTPS
with certificate checks (an internal service cannot answer for the name); check
the address on every call if plain HTTP or skipped checks are ever allowed.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
import threading
from typing import Any

from .ee_setup_routes import SetupError, _audit

logger = logging.getLogger(__name__)

HOST_RE = re.compile(r"[a-z0-9.-]+(:[0-9]+)?")  # [0-9], not \d: \d takes digits of other scripts
LABEL_RE = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
MAX_HOST_CHARS = 255
DNS_TIMEOUT_SECS = 5.0
#: Self-hosted GitLab hosts this route lets the list grow to.
MAX_HOSTS = 32
#: The dashboard's other host lists: one host is one product. For the GitHub,
#: Bitbucket and Gerrit lists the core also drops a host that ``gitlab_hosts`` has
#: too, so adding it here would switch that setup off.
OTHER_HOST_LISTS = ("jira_hosts", "github_hosts", "bitbucket_server_hosts", "gerrit_hosts")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
#: Special-purpose ranges that Python's ``is_global`` calls global (the last one
#: only before Python 3.12.4).
_NOT_PUBLIC = (
    ipaddress.ip_network("192.88.99.0/24"), ipaddress.ip_network("2001:20::/28"),
    ipaddress.ip_network("64:ff9b:1::/48"),
)


def canonical_host(raw: Any) -> str:
    """*raw* if it is exactly a lowercase ``host`` or ``host:port``, else ``host_invalid``.

    Nothing is repaired (no lowercasing, no stripped dot or scheme): what is stored
    is what the person saw. Stricter than the core's own grammar for the list, so
    the core never drops an entry this route wrote.
    """
    bad = SetupError(
        400, "host_invalid",
        "give the host name only, in lowercase, with an optional port: gitlab.example.com or gitlab.example.com:8443",
    )
    if not isinstance(raw, str) or len(raw) > MAX_HOST_CHARS or not HOST_RE.fullmatch(raw):
        raise bad
    name, _, port = raw.partition(":")
    labels = name.split(".")
    if not all(LABEL_RE.fullmatch(label) for label in labels) or name == "www.gitlab.com":  # it is gitlab.com
        raise bad
    if labels[-1].isdigit() or labels[-1].startswith("0x"):
        # Only a plain dotted IPv4 address may end in a number: "127.1", "2130706433",
        # "0x7f000001" and "0x7f.1" are other spellings of an address that some
        # resolvers accept.
        try:
            ipaddress.IPv4Address(name)
        except ValueError:
            raise bad from None
    # 443 is refused, not dropped: the core stores "host:443" as "host", so the
    # entry in effect would not be the one that was asked for.
    if port and (port.startswith("0") or len(port) > 5 or int(port) > 65535 or port == "443"):
        raise bad
    return raw


def _is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        # An IPv4 address carried inside an IPv6 one is judged as that IPv4 address.
        inner = ip.ipv4_mapped or ip.sixtofour
        if inner is None and ip in _NAT64:
            inner = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if inner is not None:
            ip = inner
    # is_global alone lets multicast (224.0.0.0/4, ff00::/8) and site-local (fec0::/10) through.
    special = ip.is_multicast or ip.is_reserved or ip.is_unspecified or getattr(ip, "is_site_local", False)
    return ip.is_global and not special and not any(ip in net for net in _NOT_PUBLIC)


def _resolve(name: str) -> list[str]:
    """Every address *name* resolves to; empty when it does not resolve in time."""
    found: list[str] = []

    def lookup() -> None:
        try:
            found.extend(str(info[4][0]) for info in socket.getaddrinfo(name, None, type=socket.SOCK_STREAM))
        except (OSError, UnicodeError):
            pass

    worker = threading.Thread(target=lookup, daemon=True)  # daemon: a hung lookup never holds up shutdown
    worker.start()
    worker.join(DNS_TIMEOUT_SECS)
    return [] if worker.is_alive() else list(found)


def _require_public(host: str) -> None:
    name = host.partition(":")[0]
    addresses = _resolve(name)
    if not addresses:
        raise SetupError(
            400, "host_unresolved",
            f"{name} does not resolve from this computer, so it cannot be checked; check the spelling and the network",
        )
    if not all(_is_public(a) for a in addresses):
        raise SetupError(
            400, "host_not_public",
            f"{name} is a local or private network address; such a host can only be allowed in a terminal: "
            "kirocrew config set dashboard.gitlab_hosts (keep the hosts already listed)",
        )


def _append(host: str) -> None:
    """Add *host* to ``dashboard.gitlab_hosts`` with the core's locked config writer."""
    from kiro_crew.config.loader import update_config_locked

    def mutate(doc: dict[str, Any]) -> dict[str, Any] | None:
        dash = doc.setdefault("dashboard", {})
        hosts = dash.get("gitlab_hosts", []) if isinstance(dash, dict) else None
        if not isinstance(hosts, list):
            raise SetupError(409, "config_unwritable", "dashboard.gitlab_hosts in config.json is not a list; fix it by hand")
        for key in OTHER_HOST_LISTS:
            other = dash.get(key)
            # Compared the way the core reads them: lowercase, no trailing dot.
            if isinstance(other, list) and host in {str(h).strip().lower().rstrip(".") for h in other}:
                raise SetupError(409, "host_in_use", f"{host} is listed in dashboard.{key}; a host can be in one list only")
        if host in hosts:
            return None  # another request added it meanwhile
        if len(hosts) >= MAX_HOSTS:
            raise SetupError(409, "too_many_hosts", f"dashboard.gitlab_hosts already has {len(hosts)} hosts; remove one first")
        dash["gitlab_hosts"] = [*hosts, host]
        return doc

    try:
        update_config_locked(mutate=mutate)
    except SetupError:
        raise
    except Exception as exc:  # noqa: BLE001 - unreadable or unwritable config: nothing was changed
        logger.warning("issue-radar-ee: could not add a GitLab host to config.json: %s", type(exc).__name__)
        raise SetupError(
            500, "config_unwritable", "config.json could not be read or written; nothing was changed"
        ) from None


def allow_host(body: dict[str, Any]) -> dict[str, Any]:
    """``POST /forges/allow-host`` ``{host}`` -> ``{host, added, restart_required}``."""
    from . import ee_creds, gitlab_client

    host = canonical_host(body.get("host"))
    if host == "gitlab.com" or host in gitlab_client.allowed_hosts():
        return {"host": host, "added": False, "restart_required": False}
    try:
        _require_public(host)
        try:
            # Before the host is allowed: from the first moment it only gets tokens
            # that a person entered for it, never the first use of another secret.
            ee_creds.typed_only(host)
        except (OSError, ee_creds.CredentialError):
            raise SetupError(
                500, "config_unwritable",
                f"{ee_creds.HOSTS_FILE} next to roles.json could not be read or written; nothing was changed",
            ) from None
        _append(host)
    except SetupError as exc:
        # The handler records the refusal; this row adds which host was asked for.
        _audit("forge_allow_host", "denied" if exc.status < 500 else "error", error=exc.code, resources=host)
        raise
    if host not in gitlab_client.allowed_hosts():
        # Written, but the gateway does not see it: config.local.json outranks
        # config.json. Recorded with the host, because the entry stays in the file.
        _audit("forge_allow_host", "error", error="host_not_applied", resources=host)
        raise SetupError(
            409, "host_not_applied",
            f"{host} was saved to config.json but is not in effect (it stays there); if config.local.json "
            "sets dashboard.gitlab_hosts, add the host there",
        )
    _audit("forge_allow_host", "success", resources=host)
    return {"host": host, "added": True, "restart_required": False}

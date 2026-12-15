"""A GitLab behind single sign-on, reached through a local sign-in proxy
(``docs/modules/config.md``, "A GitLab behind single sign-on").

A forge may carry ``via``: the loopback address of a program on this machine that
adds the person's sign-in to each request and passes it on to the GitLab. This
module is the only place that turns a forge host into the address a request is
sent to. Without ``via`` it returns ``https://<host>``, as before.

The role's token then goes to an address that is not the forge host, so ``via``
is loopback only, checked when it is written (:func:`check`, from
``ee_setup_routes.forge_from_body``) and again each time it is used
(:func:`of_host`): a store edited by hand to another address refuses every call
for that forge; it never falls back to sending the token there.
"""

from __future__ import annotations

import http.client
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from . import ee_creds

#: ``localhost`` is a name, which every client resolves on its own (to ``::1``,
#: to ``127.0.0.1``, or to one after the other); the two others are addresses.
LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
SIGN_IN_CODE = "sign_in_required"
_SENTENCE = (
    "The sign-in page came back instead of GitLab's answer. Your sign-in for {host} through the "
    'local proxy has expired. Sign in again the way you do for your own work, then press "Check again".'
)


def check(value: object) -> str:
    """*value* as ``scheme://host:port``, or ``ValueError`` with the reason."""
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("via must be an address like http://127.0.0.1:9000")
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        raise ValueError("via must be an address like http://127.0.0.1:9000") from None
    if parts.scheme not in ("http", "https"):
        raise ValueError("via must start with http:// or https://")
    if parts.username is not None or parts.password is not None or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("via must be only an address and a port, with no login, path or query")
    host = (parts.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise ValueError("via must be on this machine: 127.0.0.1, [::1] or localhost")
    if not port:
        raise ValueError("via needs a port")
    return f"{parts.scheme}://{'[' + host + ']' if ':' in host else host}:{port}"


def _norm(host: object) -> str:
    return str(host or "").strip().lower().rstrip(".")


def is_forge_refusal(body: str | bytes | None) -> bool:
    """Whether the body of a 401 or 403 is GitLab's own: a JSON object with
    ``message`` or ``error``. Anything else from a forge's local sign-in proxy (an
    empty answer, a page, the proxy's own words) is the sign-in, not GitLab saying
    "this token is no longer accepted"."""
    import json

    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else (body or ""))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return False
    return isinstance(data, dict) and ("message" in data or "error" in data)


def of_host(host: str, roles: dict[str, Any] | None = None) -> str | None:
    """The checked ``via`` of the GitLab forge on *host*, or ``None`` when it has
    none. Raises ``ee_creds.CredentialError`` when the stored value is not a
    loopback address: the call must not run."""
    roles = ee_creds.load_roles() if roles is None else roles
    forges = [f for f in (roles.get("forges") or {}).values() if f.get("kind") == "gitlab" and f.get("via") is not None]
    for forge in forges:
        if _norm(forge.get("host")) != _norm(host):
            continue
        try:
            via = check(forge["via"])
        except ValueError as exc:
            raise ee_creds.CredentialError("via_not_loopback", f"forge host {host}: {exc}") from None
        if shared_with(via, host, roles):
            # One address for two hosts could not tell their tokens apart.
            raise ee_creds.CredentialError("via_shared", f"forge host {host}: another forge host has the same via")
        return via
    return None


def shared_with(via: str, host: str, roles: dict[str, Any]) -> str | None:
    """Another forge host in *roles* whose ``via`` is *via* (as :func:`check` returns it), or ``None``."""
    for forge in (roles.get("forges") or {}).values():
        other = forge.get("host")
        if other and other != host and forge.get("via") is not None:
            try:
                same = check(forge["via"]) == via
            except ValueError:
                continue  # that forge refuses on its own
            if same:
                return str(other)
    return None


def host_behind(url: str, roles: dict[str, Any] | None = None) -> str | None:
    """The forge host whose ``via`` *url* is sent to, or ``None``."""
    roles = ee_creds.load_roles() if roles is None else roles
    for forge in (roles.get("forges") or {}).values():
        if forge.get("kind") != "gitlab" or forge.get("via") is None:
            continue
        try:
            via = check(forge["via"])
        except ValueError:
            continue
        if url.startswith(via + "/"):
            return str(forge.get("host") or "") or None
    return None


def git_base(host: str, roles: dict[str, Any] | None = None) -> str:
    """Where git and web requests for *host* go: ``via``, or ``https://<host>``."""
    return of_host(host, roles) or f"https://{host}"


def api_base(host: str, roles: dict[str, Any] | None = None) -> str:
    """The GitLab API address for *host*."""
    return f"{git_base(host, roles)}/api/v4"


def glab_env(host: str, roles: dict[str, Any] | None = None) -> dict[str, str]:
    """glab's own two variables for another API address, or nothing without ``via``."""
    via = of_host(host, roles)
    if not via:
        return {}
    parts = urlsplit(via)
    return {"GITLAB_API_HOST": parts.netloc, "API_PROTOCOL": parts.scheme}


def is_page(body: str | bytes | None) -> bool:
    """Whether *body* is a web page where data was expected. Data that only
    starts with ``<`` (a file's content) is not."""
    if not body:
        return False
    head = body[:400].decode("utf-8", "replace") if isinstance(body, bytes) else body[:400]
    return head.lstrip().lower().startswith(("<!doctype html", "<html"))


def sign_in_message(host: str) -> str:
    return _SENTENCE.format(host=host)


_NO_VIA_SENTENCE = (
    "{host} answered with a web page (a sign-in page) instead of GitLab's answer: from this machine "
    "GitLab is not reachable with a token alone. If {host} needs a sign-in, run a local sign-in proxy "
    "and set the forge's `via` (config.md, \"A GitLab behind single sign-on\")."
)


def page_message(host: str) -> str:
    """What to say when a forge WITHOUT ``via`` answered with a web page (#16)."""
    return _NO_VIA_SENTENCE.format(host=host)


#: Forge hosts whose sign-in this process last saw expired. One "stopped" row per
#: repository in the needs-you list reads it (``ee_needs_you._stopped``); the next
#: answer that comes through the proxy clears it.
_EXPIRED: set[str] = set()


def expired(host: str) -> str:
    """Note that the sign-in for *host* has expired; returns the sentence to say."""
    _EXPIRED.add(_norm(host))
    return sign_in_message(host)


def note_answer(host: str) -> None:
    """The forge on *host* answered through its proxy: the sign-in works."""
    _EXPIRED.discard(_norm(host))


def sign_in_expired(host: str) -> bool:
    return _norm(host) in _EXPIRED


def probe_expired(via: str) -> bool:
    """One read without a token through the proxy *via*: whether the sign-in page
    (or a redirect, or a 401 or 403 that is not GitLab's own) comes back. False
    when GitLab answers and when nothing answers at all: a proxy that is not
    running is the tool's own error to report."""
    req = urllib.request.Request(f"{via}/api/v4/version", headers={"Accept": "application/json"}, method="GET")
    try:
        with ee_creds.open_via(req, timeout=5) as resp:
            return is_page(resp.read(64 * 1024))
    except ee_creds.RedirectRefused:
        return True
    except urllib.error.HTTPError as exc:
        if exc.code >= 500:
            # The proxy's or GitLab's own error page (GitLab down, #26): signing in again would
            # not help, so it is not the expired sign-in; the tool then says what failed.
            return False
        answer = exc.read(64 * 1024)
        return is_page(answer) or (exc.code in (401, 403) and not is_forge_refusal(answer))
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError):
        return False


#: What :func:`reach` found at a local sign-in proxy address (#389).
REACH_GITLAB, REACH_SIGN_IN, REACH_NONE, REACH_OTHER = "gitlab", "sign_in", "none", "other"
SIGN_IN_PAGE_CODE = "sign_in_page"
_ASKS_SIGN_IN = (
    "{host} asks for a sign-in before it takes a token: it answered with a sign-in page or a redirect to one. "
    "Run your local sign-in proxy for {host} on this computer, sign in through it, and give its address "
    "(for example http://127.0.0.1:9000)."
)


def asks_sign_in_message(host: str) -> str:
    """What the connect window says when *host*, asked directly, answers with a sign-in."""
    return _ASKS_SIGN_IN.format(host=host)


def reach(via: str) -> str:
    """One read without a token of ``<via>/api/v4/version`` through the checked
    loopback address *via* (no outbound proxy, nothing followed): what answers there.

    ``gitlab``: GitLab's own JSON (its version, or its 401/403 for no token);
    ``sign_in``: a sign-in page, a redirect, or a 401/403 that is not GitLab's own
    (as :func:`probe_expired` reads it); ``none``: nothing answers; ``other``:
    anything else, such as a program that is not a GitLab proxy."""
    req = urllib.request.Request(f"{via}/api/v4/version", headers={"Accept": "application/json"}, method="GET")
    try:
        with ee_creds.open_via(req, timeout=10) as resp:
            body = resp.read(64 * 1024)
    except ee_creds.RedirectRefused:
        return REACH_SIGN_IN
    except urllib.error.HTTPError as exc:
        try:
            answer = exc.read(64 * 1024) if exc.fp is not None else b""
        except (OSError, http.client.HTTPException):
            answer = b""
        if exc.code >= 500:
            return REACH_OTHER
        if is_page(answer):
            return REACH_SIGN_IN
        if exc.code in (401, 403):
            return REACH_GITLAB if is_forge_refusal(answer) else REACH_SIGN_IN
        return REACH_OTHER
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError):
        return REACH_NONE
    if is_page(body):
        return REACH_SIGN_IN
    import json

    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return REACH_OTHER
    return REACH_GITLAB if isinstance(data, dict) else REACH_OTHER

"""The one way the app writes to a code host over HTTP: a POST or DELETE with a
JSON body (``docs/modules/identities.md``, "Accounts the app creates").

Everything else the app sends to a forge is a read, or goes through ``glab`` /
``gh`` under a role. A write that creates an account gets an answer that IS a
secret (the new token), so this helper has rules of its own:

* The answer reaches exactly one caller, as a :class:`ForgeAnswer`. Its body is
  not in ``repr()``, is never logged here and is never put into an exception:
  a refusal is returned like a success (status and body), not raised.
* What is raised (:class:`ForgeWriteError`) carries the host and the kind of
  failure, nothing the forge sent and nothing of the request.
* The address is built here from a host and a path, so a caller cannot hand in
  the address of another host than the one it read the credential for
  (``ee_creds.token(ref, for_host=host)``). It is ``https://<host>``, or the
  forge's own local sign-in proxy when the forge has ``via`` (``ee_via``); a web
  page from that proxy with a 2xx, 401 or 403 is "the forge did nothing", raised
  as kind ``redirect``. A page with a 5xx (the proxy's own error) is returned
  like any answer: the forge may have acted on the request.
* No redirect is followed (``ee_creds.open_no_redirect``): the request carries
  a credential.

A caller must keep the same rules: read what it needs from the answer and let
the rest go; never log, echo or raise the body.
"""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from . import ee_creds, ee_via

METHODS = ("POST", "DELETE")
MAX_ANSWER_BYTES = 1024 * 1024
_HOST_RE = re.compile(r"[a-z0-9.-]+(:[0-9]+)?\Z")
#: A header name or value this helper sends: printable ASCII. http.client refuses
#: anything else with an error that quotes the value, which may be a token.
_HEADER_RE = re.compile(r"[\x20-\x7e]+\Z")


class ForgeWriteError(Exception):
    """The write got no answer. ``kind`` is ``unreachable`` (network, timeout:
    whether the forge acted on it is not known) or ``redirect``: the forge did
    nothing (a 3xx, refused, nothing was sent on; or, for a forge with ``via``, its
    local sign-in proxy answered with the sign-in page, or ``via`` is refused)."""

    def __init__(self, kind: str, host: str, detail: str) -> None:
        super().__init__(f"{host}: {detail}")
        self.kind = kind
        self.host = host


@dataclass(frozen=True)
class ForgeAnswer:
    status: int
    _body: bytes = field(repr=False, default=b"")

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> Any:
        """The body as JSON, or ``None`` when it is not JSON. The parser's own
        message (it can quote the body) is dropped."""
        try:
            return json.loads(self._body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):  # a body nested too deep to parse
            return None

    def text(self) -> str:
        """The body as text, for the caller to search; never to show or log."""
        return self._body.decode("utf-8", "replace")


def _send(req: urllib.request.Request) -> tuple[int, bytes]:
    """A seam for tests. An HTTP error status is an answer, not an exception."""
    try:
        with ee_creds.open_no_redirect(req, timeout=ee_creds.TIMEOUT_SECS) as resp:
            return resp.status, resp.read(MAX_ANSWER_BYTES)
    except ee_creds.RedirectRefused:
        raise
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read(MAX_ANSWER_BYTES)
        finally:
            exc.close()


def forge_write(method: str, host: str, path: str, headers: dict[str, str], body: dict[str, Any] | None = None) -> ForgeAnswer:
    """Send *method* ``https://<host><path>`` with *body* as JSON and return the
    forge's answer, whatever its status. Raises :class:`ForgeWriteError` when
    there is no answer, ``ValueError`` for a call this helper does not make."""
    if method not in METHODS:
        raise ValueError(f"forge_write sends {' and '.join(METHODS)} only")
    if not _HOST_RE.match(host) or not path.startswith("/") or any(c.isspace() or ord(c) < 32 for c in path):
        raise ValueError("forge_write needs a plain host name and an absolute path")
    if not all(isinstance(k, str) and isinstance(v, str) and _HEADER_RE.match(k) and _HEADER_RE.match(v)
               for k, v in headers.items()):
        raise ValueError("forge_write needs header names and values in printable ASCII")  # never quotes them
    data = None if body is None else json.dumps(body).encode("utf-8")
    send_headers = {"Accept": "application/json", **headers}
    if data is not None:
        send_headers["Content-Type"] = "application/json"
    try:
        via = ee_via.of_host(host)
    except ee_creds.CredentialError:
        raise ForgeWriteError("redirect", host, "its via is not an address on this machine; nothing was sent") from None
    req = urllib.request.Request(f"{via or 'https://' + host}{path}", data=data, headers=send_headers, method=method)
    try:
        status, raw = _send(req)
        refusal = status in (401, 403)
        if via and ((ee_via.is_page(raw) and (200 <= status < 300 or refusal))
                    or (refusal and not ee_via.is_forge_refusal(raw))):
            # The local sign-in proxy answered, not the forge: the forge did nothing.
            # (A 401 or 403 is GitLab's only with GitLab's own JSON.) A page with any
            # other status, a 5xx above all, is an answer: the forge may have acted
            # before the proxy's error page came back, so the caller reads its status.
            raise ForgeWriteError("redirect", host, f"{ee_via.SIGN_IN_CODE}: {ee_via.expired(host)}")
    except ForgeWriteError:
        raise
    except ee_creds.RedirectRefused as exc:
        # Only the status: the Location could carry anything.
        raise ForgeWriteError("redirect", host, f"answered HTTP {exc.code} with a redirect, which is not followed") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        # The type only: a URLError's reason can quote the address, and a broken
        # answer (BadStatusLine, IncompleteRead) carries what the forge sent.
        raise ForgeWriteError("unreachable", host, f"no answer ({type(exc).__name__})") from None
    return ForgeAnswer(status, raw)

"""A file GitLab stores with the project, for the issue and merge request pages (#37).

GitLab keeps a file attached to a description or a comment in the text as a path
relative to the project, ``![shot](/uploads/<secret>/<file>)`` for a picture and
``[log](/uploads/<secret>/<file>)`` for any other file. The page cannot load that path
itself: it is not on the dashboard, and a private project needs a sign-in the browser
does not have. So the page asks the gateway::

    GET /upload?owner=&repo=&provider=gitlab&host=&path=/uploads/<secret>/<file>

and the gateway reads the file from GitLab (``GET /projects/:id/uploads/:secret/:filename``)
with the repository's read account (role ``automation``) and answers with its bytes.

The rules, each of them a refusal before anything is sent to GitLab:

* Owner only (``ee_setup_routes._gate``), never an agent route.
* GitLab only (#541), a connected repository on an allowed host, and a path of exactly the
  shape GitLab writes (:data:`UPLOAD_RE`): no other path of the code host is read.

How the answer is sent:

* A picture by its extension (PNG, JPEG, GIF, WebP: :data:`TYPES`) is sent to be
  shown: its type comes from the extension, never from the code host, and its first
  bytes must be that kind of picture.
* Any other file, an SVG among them (a document that can carry script), is sent as a
  download: ``application/octet-stream`` and ``Content-Disposition: attachment``.
* Every answer carries ``nosniff`` and a sandbox, so the browser cannot be told to
  run it as something else.
* At most :data:`MAX_BYTES`; no redirect is followed; a forge with ``via`` is read
  through its local sign-in proxy, and a sign-in page there is ``sign_in_required``.
* Without a credential for the read account (EE not set up on this forge) nothing
  is read: the owner's own login is never used for a request the browser makes.
"""

from __future__ import annotations

import asyncio
import http.client
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from aiohttp import web

from . import ee_creds, ee_setup_routes, ee_via, gitlab_client, identity, provider, routes

logger = logging.getLogger(__name__)

#: The path GitLab writes for an attachment of the project, as ``ee_needs_you._UPLOAD``.
UPLOAD_RE = re.compile(r"/uploads/([0-9a-f]{8,64})/([A-Za-z0-9._%-]{1,255})")
#: The pictures shown, by extension; the answer's type.
TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
#: Every other file is a download of this type.
DOWNLOAD = "application/octet-stream"
MAX_BYTES = 25 * 1024 * 1024
#: An attachment never changes under its secret: the browser may keep it for a day.
CACHE_SECS = 86400
HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
    "Cache-Control": f"private, max-age={CACHE_SECS}",
}


class UploadError(Exception):
    """No file: ``status`` and ``code`` for the answer; the message names no secret."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code = status, code


def _is(kind: str, head: bytes) -> bool:
    """Whether *head* starts as a picture of *kind* (its MIME type)."""
    if kind == "image/png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if kind == "image/jpeg":
        return head.startswith(b"\xff\xd8\xff")
    if kind == "image/gif":
        return head.startswith((b"GIF87a", b"GIF89a"))
    return head[:4] == b"RIFF" and head[8:12] == b"WEBP"  # image/webp


def parse_path(path: str) -> tuple[str, str, str | None]:
    """``(secret, file, picture type or None)`` of an attachment path, or :class:`UploadError`."""
    m = UPLOAD_RE.fullmatch(path or "")
    if not m:
        raise UploadError(400, "bad_request", "path must be /uploads/<secret>/<file>")
    secret, name = m[1], m[2]
    ext = urllib.parse.unquote(name).rsplit(".", 1)[-1].lower() if "." in name else ""
    return secret, name, TYPES.get(ext)


def headers_for(name: str, kind: str | None) -> dict[str, str]:
    """The answer's headers: a picture is shown, any other file is downloaded under its
    own name (already only the characters :data:`UPLOAD_RE` allows)."""
    disposition = "inline" if kind else f"attachment; filename*=UTF-8''{name}"
    return {**HEADERS, "Content-Disposition": disposition}


def _read(url: str, value: str) -> tuple[int, bytes]:
    """A seam for tests: ``(status, at most MAX_BYTES + 1 bytes)``; an HTTP error
    status is an answer, a redirect raises ``ee_creds.RedirectRefused``."""
    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": value, "Accept": "*/*"}, method="GET")
    try:
        with ee_creds.open_no_redirect(req, timeout=ee_creds.TIMEOUT_SECS) as resp:
            return resp.status, resp.read(MAX_BYTES + 1)
    except ee_creds.RedirectRefused:
        raise
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read(64 * 1024)
        finally:
            exc.close()


def read_upload(key: provider.RepoKey, path: str) -> tuple[bytes, str | None]:
    """``(bytes, picture type or None)`` of the attachment *path* of *key*, or :class:`UploadError`."""
    secret, name, kind = parse_path(path)
    host = key.host
    project = f"{key.owner}/{key.repo}"
    try:
        ref = identity.credential_for(host, identity.AUTOMATION, identity.binding_for(host, project))
        if ref is None:
            raise UploadError(404, "no_read_account",
                              f"{host} has no read account here; attachments are shown once EE is set up for it")
        value = ee_creds.token(ref, for_host=host).value
        via = ee_via.of_host(host)
    except ee_creds.CredentialError as exc:
        raise UploadError(502, exc.code, f"the read account for {host} cannot be used ({exc.code})") from None
    url = f"{ee_via.api_base(host)}/projects/{urllib.parse.quote(project, safe='')}/uploads/{secret}/{name}"
    try:
        status, body = _read(url, value)
    except ee_creds.RedirectRefused:
        if via:
            raise UploadError(502, ee_via.SIGN_IN_CODE, ee_via.expired(host)) from None
        raise UploadError(502, "forge_error", f"{host} answered with a redirect, which is not followed") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        raise UploadError(502, "forge_error", f"cannot reach {host} ({type(exc).__name__})") from None
    # Through the sign-in proxy a web page is the expired sign-in, except a file that is
    # itself a page: a 2xx for a download is the file (an `.html` attachment), sent as a
    # download whatever it holds. A picture must be a picture, so a page there is the sign-in.
    page_is_sign_in = ee_via.is_page(body) and (status in (401, 403) or (200 <= status < 300 and kind is not None))
    if via and (page_is_sign_in or status in (401, 403) and not ee_via.is_forge_refusal(body)):
        raise UploadError(502, ee_via.SIGN_IN_CODE, ee_via.expired(host))
    if via:
        ee_via.note_answer(host)
    if status == 404:
        raise UploadError(404, "not_found", f"{host} has no such file in {project}")
    if status in (401, 403):
        raise UploadError(502, "forbidden", f"{host} does not let the read account read files of {project}")
    if not 200 <= status < 300:
        raise UploadError(502, "forge_error", f"{host} answered HTTP {status}")
    if len(body) > MAX_BYTES:
        raise UploadError(502, "too_large", f"the file is larger than {MAX_BYTES // (1024 * 1024)} MB")
    if kind and not _is(kind, body[:16]):
        raise UploadError(502, "not_an_image", "the file is not the picture its name says")
    return body, kind


async def handle(request: web.Request) -> web.StreamResponse:
    denied = await ee_setup_routes._gate(request, "upload")
    if denied is not None:
        return denied
    key = routes._key_from_request(request)
    path = request.query.get("path") or ""
    if not key.owner or not key.repo or not path:
        return ee_setup_routes._err(400, "bad_request", "owner, repo and path are required")
    if key.provider != provider.GITLAB:
        return ee_setup_routes._err(400, "not_supported", "attachments are read from GitLab only")  # GitLab only (#541)
    try:
        _secret, name, _kind = parse_path(path)
    except UploadError as exc:
        return ee_setup_routes._err(exc.status, exc.code, str(exc))
    if key.host not in await asyncio.to_thread(gitlab_client.allowed_hosts):
        return ee_setup_routes._err(403, "host_not_allowed", f"{key.host} is not an allowed GitLab host")
    if not await asyncio.to_thread(routes._connected, key):
        return ee_setup_routes._err(404, "repo_not_connected", f"{key.slug} is not connected")
    try:
        body, kind = await asyncio.to_thread(read_upload, key, path)
    except UploadError as exc:
        logger.info("issue-radar-ee: attachment of %s not served: %s", key.slug, exc.code)
        return ee_setup_routes._err(exc.status, exc.code, str(exc))
    return web.Response(body=body, content_type=kind or DOWNLOAD, headers=headers_for(name, kind))

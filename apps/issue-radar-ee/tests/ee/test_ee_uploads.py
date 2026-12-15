"""#37: ``GET /upload``, a file GitLab stores with the project, for the issue page.

The route runs on the setup tests' aiohttp server (the real owner gate) with a stand
set up through the setup routes. GitLab is faked at the route's one transport,
``ee_uploads._read``: hand-written answers, not verified live (the uploads API
``GET /projects/:id/uploads/:secret/:filename`` was seen answering a PNG on GitLab
18.11 for a token).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import ee_crew_inbox, ee_creds, ee_uploads, ee_via

from .test_ee_setup_routes import BASE, HOST, SECRETS, _app, _setup_stand, gw, run  # noqa: F401 - gw is a fixture

AUTOMATION = "glpat-auto-0002"
SECRET = "3296e5a71309ba07e30ae5431cfd3109"
PATH = f"/uploads/{SECRET}/6.png"
Q = f"owner=ee-probe&repo=calc&provider=gitlab&host={HOST}"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PAGE = b"<!DOCTYPE html>\n<html><body>Sign in</body></html>"


@pytest.fixture
def forge(gw, monkeypatch):  # noqa: F811
    """``answer`` is what GitLab sends back; ``calls`` holds ``(url, token)``."""
    state = SimpleNamespace(calls=[], answer=(200, PNG), error=None)

    def read(url, value):
        state.calls.append((url, value))
        if state.error:
            raise state.error
        return state.answer

    monkeypatch.setattr(ee_uploads, "_read", read)
    run(_setup_stand)
    gw.connected.add((HOST, "ee-probe", "calc"))
    monkeypatch.setattr(ee_via, "_EXPIRED", set())
    return state


def fetch(query, *, caller="owner"):
    """``(status, headers, body)`` of one GET of the route."""
    async def main():
        async with TestClient(TestServer(_app())) as client:
            resp = await client.get(f"{BASE}/upload?{query}", headers={"X-Test-Caller": caller})
            body = await resp.read()
            assert not [s for s in SECRETS if s.encode() in body], "answer contains a secret"
            return resp.status, resp.headers, body

    return asyncio.run(main())


def path(p=PATH):
    from urllib.parse import quote

    return f"{Q}&path={quote(p, safe='')}"


def test_a_picture_of_the_project_is_read_with_the_read_account_and_served(forge):
    status, headers, body = fetch(path())
    assert status == 200 and body == PNG
    assert headers["Content-Type"] == "image/png"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in headers["Content-Security-Policy"] and "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"].startswith("private")
    assert forge.calls == [(f"https://{HOST}/api/v4/projects/ee-probe%2Fcalc/uploads/{SECRET}/6.png", AUTOMATION)]


def test_the_type_comes_from_the_name_and_the_bytes_must_match_it(forge):
    forge.answer = (200, JPEG)
    status, headers, body = fetch(path(f"/uploads/{SECRET}/shot.JPG"))
    assert (status, headers["Content-Type"], body) == (200, "image/jpeg", JPEG)
    forge.answer = (200, b"<svg onload=alert(1)>")  # a png name, other bytes
    status, _, body = fetch(path())
    assert status == 502 and b"not_an_image" in body


@pytest.mark.parametrize("name", ["drawing.svg", "page.html", "server.log", "noext"])
def test_any_other_file_is_a_download_never_shown(forge, name):
    forge.answer = (200, b"<svg onload=alert(1)>")
    status, headers, body = fetch(path(f"/uploads/{SECRET}/{name}"))
    assert (status, body) == (200, b"<svg onload=alert(1)>")
    assert headers["Content-Type"] == "application/octet-stream"
    assert headers["Content-Disposition"] == f"attachment; filename*=UTF-8''{name}"
    assert headers["X-Content-Type-Options"] == "nosniff" and "sandbox" in headers["Content-Security-Policy"]
    assert forge.calls == [(f"https://{HOST}/api/v4/projects/ee-probe%2Fcalc/uploads/{SECRET}/{name}", AUTOMATION)]


def test_a_picture_is_shown_in_place(forge):
    _, headers, _ = fetch(path())
    assert headers["Content-Disposition"] == "inline"


@pytest.mark.parametrize("p", [
    "/uploads/../x.png", f"/uploads/{SECRET}/../../x.png", f"/uploads/{SECRET}/a/b.png", "/api/v4/user",
    f"https://evil.example/uploads/{SECRET}/6.png", f"/uploads/NOTHEX{SECRET}/6.png", "",
])
def test_no_other_path_of_the_code_host_is_read(forge, p):
    status, _, _ = fetch(path(p))
    assert status == 400 and forge.calls == []


def test_a_file_gitlab_does_not_have_is_not_found(forge):
    forge.answer = (404, b'{"message": "404 Not found"}')
    status, _, body = fetch(path())
    assert status == 404 and b"not_found" in body


def test_a_larger_picture_than_allowed_is_refused(forge, monkeypatch):
    monkeypatch.setattr(ee_uploads, "MAX_BYTES", 32)
    status, _, body = fetch(path())
    assert status == 502 and b"too_large" in body


def test_a_redirect_is_not_followed(forge):
    forge.error = ee_creds.RedirectRefused("u", 302, "https://elsewhere.example/", {}, None)
    status, _, body = fetch(path())
    assert status == 502 and b"forge_error" in body and len(forge.calls) == 1


def test_through_the_sign_in_proxy_a_sign_in_page_is_said_in_plain_words(forge):
    async def via(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "via": "http://127.0.0.1:9",
                                            "roles": {"operator": "stand-operator", "automation": "stand-automation"}})
    run(via)
    forge.answer = (200, PAGE)
    status, _, body = fetch(path())
    assert status == 502 and b"sign_in_required" in body and ee_via.sign_in_expired(HOST)
    assert forge.calls[0][0].startswith("http://127.0.0.1:9/api/v4/projects/ee-probe%2Fcalc/uploads/")
    forge.answer = (200, PNG)  # signed in again: served, and the note is gone
    status, _, body = fetch(path())
    assert (status, body) == (200, PNG) and not ee_via.sign_in_expired(HOST)


@pytest.mark.parametrize("query,status,code", [
    (f"owner=ee-probe&repo=calc&provider=github&path=%2Fuploads%2F{SECRET}%2F6.png", 400, b"not_supported"),
    (f"owner=ee-probe&repo=other&provider=gitlab&host={HOST}&path=%2Fuploads%2F{SECRET}%2F6.png", 404,
     b"repo_not_connected"),
    (f"owner=ee-probe&repo=calc&provider=gitlab&host=gitlab.other.test&path=%2Fuploads%2F{SECRET}%2F6.png", 403,
     b"host_not_allowed"),
    (f"owner=ee-probe&repo=calc&provider=gitlab&host={HOST}", 400, b"bad_request"),
])
def test_another_forge_an_unconnected_repository_or_host_asks_nothing(forge, query, status, code):
    got, _, body = fetch(query)
    assert got == status and code in body and forge.calls == []


@pytest.mark.parametrize("answer,status,code", [
    ((401, b'{"message": "401 Unauthorized"}'), 502, b"forbidden"),
    ((403, b'{"message": "403 Forbidden"}'), 502, b"forbidden"),
    ((500, b"oops"), 502, b"forge_error"),
])
def test_gitlabs_own_refusal_or_error_is_named_not_served(forge, answer, status, code):
    forge.answer = answer
    got, _, body = fetch(path())
    assert got == status and code in body


@pytest.mark.parametrize("answer", [(401, PAGE), (403, b"Unauthorized: sign in"), (401, b"")])
def test_through_the_proxy_a_refusal_not_in_gitlabs_words_is_the_sign_in(forge, answer):
    async def via(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "via": "http://127.0.0.1:9",
                                            "roles": {"operator": "stand-operator", "automation": "stand-automation"}})
    run(via)
    forge.answer = answer
    got, _, body = fetch(path())
    assert got == 502 and b"sign_in_required" in body
    forge.answer = (403, b'{"message": "403 Forbidden"}')  # GitLab itself refusing is that
    got, _, body = fetch(path())
    assert got == 502 and b"forbidden" in body


def test_through_the_proxy_an_html_attachment_is_the_file_not_the_sign_in(forge):
    async def via(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "via": "http://127.0.0.1:9",
                                            "roles": {"operator": "stand-operator", "automation": "stand-automation"}})
    run(via)
    forge.answer = (200, PAGE)
    got, headers, body = fetch(path(f"/uploads/{SECRET}/report.html"))
    assert (got, body) == (200, PAGE) and headers["Content-Type"] == "application/octet-stream"
    assert headers["Content-Disposition"].startswith("attachment") and not ee_via.sign_in_expired(HOST)


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_gets_the_pictures(forge, caller):
    status, _, body = fetch(path(), caller=caller)
    assert status == 403 and b"owner_only" in body and forge.calls == []
    assert ("GET", "/upload") not in set(ee_crew_inbox.ROUTES)


def test_without_a_read_account_nothing_is_read_and_no_login_is_used(gw, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setattr(ee_uploads, "_read", lambda url, value: calls.append(url) or (200, PNG))
    gw.connected.add((HOST, "ee-probe", "calc"))  # connected, but EE has no forge here
    status, _, body = fetch(path())
    assert status == 404 and b"no_read_account" in body and calls == []

"""#306: Factory Costs reads a GitLab behind single sign-on through the forge's local sign-in proxy.

Issue Radar EE's ``roles.json`` names, for a GitLab forge, its ``host`` and the loopback address of
the proxy (``via``) that adds the person's sign-in to each request. Called directly, such a code
host answers 302 to the company sign-in before the token is seen. These tests stand a small HTTP
server on 127.0.0.1 in for the proxy.
"""

from __future__ import annotations

import http.server
import json
import threading

import pytest

from backend import gitlab, via

HOST = "gitlab.corp.example"
BASE = f"https://{HOST}"
TOKEN = "glpat-test-token"


class _Proxy:
    """A local sign-in proxy: answers like GitLab, or with a redirect to the sign-in."""

    def __init__(self, redirect_to: str | None = None) -> None:
        self.requests: list[tuple[str, str, str | None]] = []  # (method, path, PRIVATE-TOKEN)
        proxy = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):  # noqa: ANN002 - quiet
                pass

            def _answer(self) -> None:
                proxy.requests.append((self.command, self.path, self.headers.get("PRIVATE-TOKEN")))
                if redirect_to:
                    self.send_response(302)
                    self.send_header("Location", redirect_to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if self.path.startswith("/api/graphql"):
                    body = {"data": {"project": {"mergeRequests": {"nodes": [], "pageInfo": {"hasNextPage": False}}}}}
                else:
                    body = []
                raw = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:  # noqa: N802
                self._answer()

            def do_POST(self) -> None:  # noqa: N802
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self._answer()

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def proxies():
    made: list[_Proxy] = []

    def make(**kw) -> _Proxy:
        made.append(_Proxy(**kw))
        return made[-1]

    yield make
    for p in made:
        p.close()


def _roles(tmp_path, monkeypatch, forges: dict) -> None:
    path = tmp_path / "roles.json"
    path.write_text(json.dumps({"forges": forges}), encoding="utf-8")
    monkeypatch.setattr(via, "roles_file", lambda: path)


# --- which via -----------------------------------------------------------------------------


def test_the_via_of_the_forge_on_the_forge_urls_host(tmp_path, monkeypatch):
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST, "via": "http://127.0.0.1:9849"},
                                   "other": {"kind": "gitlab", "host": "gitlab.other.example"}})
    assert via.of_base(BASE) == "http://127.0.0.1:9849"
    assert via.of_base(f"https://{HOST.upper()}/") == "http://127.0.0.1:9849"
    assert via.of_base("https://gitlab.other.example") is None
    assert via.of_base("https://gitlab.unknown.example") is None


def test_no_radar_or_no_via_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(via, "roles_file", lambda: tmp_path / "absent.json")
    assert via.of_base(BASE) is None
    monkeypatch.setattr(via, "roles_file", lambda: None)
    assert via.of_base(BASE) is None
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(via, "roles_file", lambda: tmp_path / "bad.json")
    assert via.of_base(BASE) is None


def test_a_github_forge_has_no_via(tmp_path, monkeypatch):
    _roles(tmp_path, monkeypatch, {"gh": {"kind": "github", "host": HOST, "via": "http://127.0.0.1:9849"}})
    assert via.of_base(BASE) is None


@pytest.mark.parametrize("value", ["http://10.0.0.5:9849", "http://proxy.example:9849", "http://127.0.0.1",
                                   "ftp://127.0.0.1:9849", "http://u:p@127.0.0.1:9849", "http://127.0.0.1:9849/x"])
def test_a_via_that_is_not_a_loopback_address_refuses(tmp_path, monkeypatch, value):
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST, "via": value}})
    with pytest.raises(via.ViaError):
        via.of_base(BASE)


def test_a_via_shared_by_two_hosts_refuses(tmp_path, monkeypatch):
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST, "via": "http://127.0.0.1:9849"},
                                   "two": {"kind": "gitlab", "host": "gitlab.two.example", "via": "http://127.0.0.1:9849/"}})
    with pytest.raises(via.ViaError):
        via.of_base(BASE)


# --- the calls ------------------------------------------------------------------------------


def test_with_a_via_every_call_goes_to_the_proxy_with_the_token(tmp_path, monkeypatch, proxies):
    proxy = proxies()
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST, "via": proxy.address}})
    # An outbound web proxy must not see a call to the local sign-in proxy (it carries the token).
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    res = gitlab.collect_gitlab(BASE, TOKEN, "grp/app", days=1)
    assert res["error"] == ""
    paths = [p for _m, p, _t in proxy.requests]
    assert any(p.startswith("/api/v4/projects/grp%2Fapp/issues?") for p in paths)
    assert ("POST", "/api/graphql", TOKEN) in proxy.requests
    assert all(t == TOKEN for _m, _p, t in proxy.requests)


def test_with_a_via_the_store_keeps_the_code_hosts_address(tmp_path, monkeypatch, proxies):
    proxy = proxies()
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST, "via": proxy.address}})
    gl = gitlab.GitLab(BASE, TOKEN, "grp/app", via=via.of_base(BASE))
    assert gl.base == BASE
    assert gl.store.base == BASE
    assert gl.api == proxy.address + "/api/v4"


def test_without_a_via_the_calls_go_to_the_code_host(tmp_path, monkeypatch):
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST}})
    urls: list[str] = []

    def fake_open(self, req, max_bytes=None):
        urls.append(req.full_url)
        if req.full_url.endswith("/api/graphql"):
            return json.dumps({"data": {"project": {"mergeRequests": {"nodes": []}}}}).encode(), "application/json"
        return b"[]", "application/json"

    monkeypatch.setattr(gitlab.GitLab, "_open", fake_open)
    res = gitlab.collect_gitlab(BASE, TOKEN, "grp/app", days=1)
    assert res["error"] == ""
    assert urls and all(u.startswith(BASE + "/api/") for u in urls)


def test_a_redirect_through_the_proxy_is_not_followed(tmp_path, monkeypatch, proxies):
    sign_in = proxies()
    proxy = proxies(redirect_to=sign_in.address + "/sign-in")
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST, "via": proxy.address}})
    res = gitlab.collect_gitlab(BASE, TOKEN, "grp/app", days=1)
    assert res["error"] == "HTTP 302 from GitLab"
    assert proxy.requests
    assert sign_in.requests == []


def test_a_refused_via_sends_nothing(tmp_path, monkeypatch):
    _roles(tmp_path, monkeypatch, {"corp": {"kind": "gitlab", "host": HOST, "via": "http://10.0.0.5:9849"}})
    sent: list[str] = []
    monkeypatch.setattr(gitlab.GitLab, "_open", lambda self, req, max_bytes=None: sent.append(req.full_url))
    res = gitlab.collect_gitlab(BASE, TOKEN, "grp/app", days=1)
    assert sent == []
    assert res["calls"] == 0
    assert "via" in res["error"] and TOKEN not in res["error"]

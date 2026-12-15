"""The real HTTP transport of factory/forges.py: the token goes only to the forge's own address.

Two servers on the loopback: A answers every request with a redirect to B. urllib's default
opener would follow it and resend PRIVATE-TOKEN / Authorization to B."""

from __future__ import annotations

import http.server
import threading

import pytest

import harness  # noqa: F401 - puts factory/ on the path
from fcore import ForgeError
from forges import check_url, make_forge


class _Server:
    def __init__(self, handler):
        self.seen = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                outer.seen.append(dict(self.headers.items()))
                handler(self)

            def log_message(self, *a):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def servers():
    def ok(h):
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.end_headers()
        h.wfile.write(b'{"default_branch": "main"}')

    b = _Server(ok)

    def redirect(h):
        h.send_response(302)
        h.send_header("Location", b.url + h.path)
        h.end_headers()

    a = _Server(redirect)
    yield a, b
    a.close()
    b.close()


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_redirect_to_another_origin_does_not_carry_the_token(kind, servers):
    a, b = servers
    forge = make_forge(kind, a.url, "grp/app", "s3cr3t-tok")
    with pytest.raises(ForgeError) as e:
        forge.default_branch()
    msg = str(e.value)
    assert "HTTP 302" in msg and f"redirected to {b.url}/" in msg and "repository moved or URL changed" in msg
    assert "?" not in msg.split("redirected to", 1)[1]  # no query: a signed Location stays out
    assert a.seen and any("s3cr3t-tok" in v for v in a.seen[0].values())  # A did get it: it is the forge
    assert b.seen == []  # B never got a request, so never the token


def test_check_url_names_scheme_and_host_only():
    with pytest.raises(ValueError) as e:
        check_url("http://bob:hunter2@gitlab.example/grp?private_token=abc")
    assert "http://gitlab.example" in str(e.value)
    assert not any(s in str(e.value) for s in ("bob", "hunter2", "abc", "grp"))
    with pytest.raises(ValueError) as e:
        check_url("bob:hunter2@gitlab.example")
    assert "hunter2" not in str(e.value)


def test_backlog_and_mirror_check_their_urls():
    from backlog import Reader
    from mirror import GitHubMirror, GitHubSource, GitLabMirror, GitLabSource, Live

    for kind in ("gitlab", "github"):
        with pytest.raises(ValueError):
            Reader(kind, "http://gitlab.example", "grp/app", "tok")
    bad = {"gitlab": Live("gitlab", "http://gitlab.example", "grp/app"),
           "github": Live("github", "http://ghe.example", "grp/app")}
    for cls, kind in ((GitLabSource, "gitlab"), (GitLabMirror, "gitlab"),
                      (GitHubSource, "github"), (GitHubMirror, "github")):
        with pytest.raises(ValueError):
            cls(bad[kind], "tok")


@pytest.mark.parametrize("url", ["https://gitlab.example", "https://github.com", "http://127.0.0.1:8080",
                                 "http://localhost", "http://[::1]:9"])
def test_https_or_loopback_http_is_accepted(url):
    check_url(url)


@pytest.mark.parametrize("url", ["http://gitlab.example", "gitlab.example", "ftp://gitlab.example",
                                 "http://127.0.0.1.evil.example", "https://"])
@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_other_urls_are_refused(kind, url):
    with pytest.raises(ValueError):
        make_forge(kind, url, "grp/app", "tok")

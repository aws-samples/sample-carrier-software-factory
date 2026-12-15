"""EE (#260, step 2 of ``docs/designs/release-and-update.md``): the release channel's
reading side, against a web server on this machine.

The forge host is a name (``gitlab.example.test``) whose ``via`` is the local server, as for
a GitLab behind single sign-on: the channel address names the forge host, the request goes to
the server. A channel on another host is the same server under the name ``localhost``.
"""
from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from kirocrew_ee.issue_radar.backend import (
    crew_store,
    ee_config,
    ee_creds,
    ee_factory_start,
    ee_release,
    ee_setup_routes,
    ee_via,
    gitlab_client,
    store,
)

from .test_ee_setup_routes import gw  # noqa: F401 - gw is a fixture

HOST = "gitlab.example.test"
PROJECT = "ee/factory"
TOKEN = "glpat-releaseREADER0123456789"
OTHER_TOKEN = "glpat-otherHOSTreader987654"
PATH = "/api/v4/projects/7/packages/generic/kirocrew-factory"
CHANNEL = f"https://{HOST}{PATH}"
INDEX_PATH = f"{PATH}/latest/latest.json"
SHA = "a" * 64
COMMIT = "b" * 40


def _index(version="v0.3.0", core="0.12.1", **extra):
    doc = {"version": version, "commit": COMMIT, "bundle": f"kirocrew-factory-{COMMIT[:12]}.zip", "sha256": SHA,
           "kirocrew": core, "previous": "v0.2.0", "published": "2026-11-22T01:00:00Z"}
    doc.update(extra)
    return doc


class Channel:
    """A web server that answers each path with what the test put there and keeps the
    headers of every request."""

    def __init__(self) -> None:
        self.answers: dict[str, tuple[int, dict[str, str], bytes]] = {}
        self.seen: list[tuple[str, dict[str, str]]] = []
        ch = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                ch.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
                status, headers, body = ch.answers.get(self.path, (404, {}, b'{"message":"404 Not Found"}'))
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def put(self, path: str, doc, status: int = 200, headers: dict[str, str] | None = None) -> None:
        body = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
        self.answers[path] = (status, headers or {}, body)

    def tokens(self) -> list[str | None]:
        return [h.get("private-token") for _path, h in self.seen]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def channel():
    ch = Channel()
    yield ch
    ch.close()


@pytest.fixture
def gateway(tmp_path, monkeypatch, channel):
    """A factory gateway: its package folder with ``TAG`` v0.2.0 and ``CHANNEL``, one
    binding on ``HOST`` whose automation account reads the channel, core 0.12.1."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "data" / "roles.json")
    monkeypatch.setattr(store, "app_data_dir", lambda name: tmp_path / "apps" / name / "data")
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST}))
    package = tmp_path / "apps" / store.APP_NAME / "data" / "package"
    package.mkdir(parents=True)
    (package / "TAG").write_text("v0.2.0\n")
    (package / "CHANNEL").write_text(CHANNEL + "\n")
    monkeypatch.setattr(ee_factory_start, "tools_dir", lambda: package)
    monkeypatch.setattr(ee_setup_routes, "_core_version", lambda: "0.12.1")
    secrets = tmp_path / "s"
    secrets.mkdir()
    for name, value in (("reader", TOKEN), ("other", OTHER_TOKEN)):
        (secrets / name).write_text(value + "\n")
        os.chmod(secrets / name, 0o600)
    ee_creds.save_roles({
        "secret_dirs": [str(secrets)],
        "credentials": {"reader": {"kind": "file", "path": str(secrets / "reader")},
                        "other": {"kind": "file", "path": str(secrets / "other")}},
        "forges": {"lab": {"kind": "gitlab", "host": HOST, "via": channel.base,
                           "roles": {"automation": "reader"}, "fallback": "none"}},
        "bindings": {"factory": {"forge": "lab", "project": PROJECT}},
    })
    ee_via._EXPIRED.clear()
    return package


def _no_secret(out) -> None:
    text = json.dumps(out)
    assert TOKEN not in text and OTHER_TOKEN not in text


# ---------------------------------------------------------------- the cases of the issue


def test_a_newer_version_with_the_same_core_is_offered(gateway, channel):
    channel.put(INDEX_PATH, _index("v0.3.0"))
    out = ee_release.check()
    assert out == {"installed": "v0.2.0", "newest": "v0.3.0", "newer": True, "rehearsal": False, "sha256": SHA,
                   "kirocrew": "0.12.1", "core": "0.12.1", "core_fits": True, "channel": CHANNEL,
                   "from": "CHANNEL", "login": True, "error": None}
    # The repository's login, to the channel's own address (through the forge's via).
    assert channel.seen == [(INDEX_PATH, channel.seen[0][1])]
    assert channel.tokens() == [TOKEN]
    _no_secret(out)


def test_the_same_version_is_not_newer(gateway, channel):
    channel.put(INDEX_PATH, _index("v0.2.0"))
    out = ee_release.check()
    assert (out["newest"], out["newer"], out["error"]) == ("v0.2.0", False, None)


def test_an_older_version_is_not_newer(gateway, channel):
    (gateway / "TAG").write_text("v0.10.0\n")
    channel.put(INDEX_PATH, _index("v0.9.9"))
    assert ee_release.check()["newer"] is False


def test_a_rehearsal_version_never_counts_as_newer(gateway, channel):
    channel.put(INDEX_PATH, _index("v0.3.0-test.1"))
    out = ee_release.check()
    # Its version is still said: a stand pointed at the rehearsal channel prints it.
    assert (out["newest"], out["newer"], out["rehearsal"], out["error"]) == ("v0.3.0-test.1", False, True, None)


def test_a_release_built_for_another_core_is_newer_but_does_not_fit(gateway, channel):
    channel.put(INDEX_PATH, _index("v0.3.0", core="0.13.0"))
    out = ee_release.check()
    assert (out["newer"], out["kirocrew"], out["core"], out["core_fits"]) == (True, "0.13.0", "0.12.1", False)


@pytest.mark.parametrize(("answer", "status", "said"), [
    (b'{"message":"404 Not Found"}', 404, "the channel answered HTTP 404: no index at this address"),
    (b'{"message":"500 Internal Server Error"}', 500, "the channel answered HTTP 500"),
    (b"not json", 200, "the index is not JSON"),
    (b"[]", 200, "the index is not a JSON object"),
    (json.dumps({**_index(), "sha256": "x"}).encode(), 200, "the index has no valid sha256"),
    (json.dumps({**_index(), "version": "0.3.0"}).encode(), 200, "the index has no valid version"),
    (json.dumps({**_index(), "kirocrew": ""}).encode(), 200, "the index has no valid kirocrew"),
    (b" " * (ee_release.MAX_INDEX_BYTES + 1), 200, "the index is larger than 64 KiB"),
], ids=["404", "500", "not-json", "not-object", "bad-sha256", "bad-version", "bad-core", "too-large"])
def test_an_unreadable_channel_says_why(gateway, channel, answer, status, said):
    channel.put(INDEX_PATH, answer, status=status)
    out = ee_release.check()
    assert out["error"] == said
    assert (out["newest"], out["newer"], out["sha256"], out["channel"]) == (None, False, None, CHANNEL)
    _no_secret(out)


def test_a_channel_nobody_answers_says_why(gateway, channel):
    channel.close()
    out = ee_release.check()
    assert out["error"].startswith(f"could not reach {HOST} (")
    assert out["login"] is True


def test_a_channel_on_another_host_gets_no_login(gateway, channel):
    other = f"http://localhost:{channel.port}{PATH}"
    (gateway / "CHANNEL").write_text(other + "\n")
    channel.put(INDEX_PATH, _index("v0.3.0"))
    out = ee_release.check()
    assert (out["newest"], out["newer"], out["login"], out["channel"], out["error"]) == (
        "v0.3.0", True, False, other, None)
    assert channel.tokens() == [None]


def test_a_channel_on_another_host_that_needs_a_sign_in_says_no_login_was_sent(gateway, channel):
    (gateway / "CHANNEL").write_text(f"http://localhost:{channel.port}{PATH}\n")
    channel.put(INDEX_PATH, {"message": "401 Unauthorized"}, status=401)
    out = ee_release.check()
    assert out["error"] == (f"the release channel is on localhost:{channel.port}; this gateway's repository is on "
                            f"{HOST}, so it cannot read it. {ee_release.UPGRADE_BY_BUNDLE} "
                            f"(the channel answered HTTP 401)")
    assert channel.tokens() == [None]


def test_a_binding_whose_forge_names_no_host_is_not_called_no_repository(gateway, channel):
    """#333: a GitHub binding whose forge record has no host is on github.com, as the rest of
    the app reads it; the line names that host, never "no repository is connected"."""
    roles = ee_creds.load_roles()
    roles["forges"]["hub"] = {"kind": "github", "roles": {"automation": "other"}, "fallback": "none"}
    roles["bindings"] = {"site": {"forge": "hub", "project": "ee/site"}}
    (gateway / "CHANNEL").write_text(f"http://localhost:{channel.port}{PATH}\n")
    channel.put(INDEX_PATH, {"message": "401 Unauthorized"}, status=401)
    out = ee_release.check(roles)
    assert "this gateway's repository is on github.com, so it cannot read it" in out["error"]
    assert "no repository is connected" not in out["error"] and channel.tokens() == [None]


def test_a_repository_connected_without_a_binding_is_named(gateway, channel, monkeypatch):
    """#333, the v0.2.4 stand: a connected repository with no binding gets the line with its
    host, not "no repository is connected"."""
    roles = ee_creds.load_roles()
    roles["bindings"] = {}
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "app", "provider": "gitlab",
                                                                   "host": "gitlab.other.test"}])
    (gateway / "CHANNEL").write_text(f"http://localhost:{channel.port}{PATH}\n")
    channel.put(INDEX_PATH, {"message": "401 Unauthorized"}, status=401)
    out = ee_release.check(roles)
    assert out["error"].startswith(f"the release channel is on localhost:{channel.port}; this gateway's repository is on "
                                   "gitlab.other.test, so it cannot read it. Get the bundle")
    assert channel.tokens() == [None]


# ---------------------------------------------------------------- the login and the address


def test_a_redirect_is_followed_once_without_the_login(gateway, channel):
    target = f"http://localhost:{channel.port}/storage/latest.json?X-Amz-Signature=s"
    channel.put(INDEX_PATH, b"", status=302, headers={"Location": target})
    channel.put("/storage/latest.json?X-Amz-Signature=s", _index("v0.3.0"))
    out = ee_release.check()
    assert (out["newest"], out["error"]) == ("v0.3.0", None)
    assert [p for p, _h in channel.seen] == [INDEX_PATH, "/storage/latest.json?X-Amz-Signature=s"]
    assert channel.tokens() == [TOKEN, None]


def test_a_redirect_to_plain_http_elsewhere_is_not_followed(gateway, channel):
    channel.put(INDEX_PATH, b"", status=302, headers={"Location": "http://storage.example.test/latest.json"})
    out = ee_release.check()
    assert out["error"] == ("the channel answered with a redirect to http://storage.example.test, "
                            "which is not followed")
    assert len(channel.seen) == 1


def test_the_sign_in_page_through_the_proxy_is_an_expired_sign_in(gateway, channel):
    channel.put(INDEX_PATH, b"<!DOCTYPE html><html>sign in</html>", headers={"Content-Type": "text/html"})
    out = ee_release.check()
    assert out["error"] == ee_via.sign_in_message(HOST)


def test_a_gateway_with_no_read_account_sends_no_login(gateway, channel):
    roles = json.loads(ee_creds.roles_path().read_text())
    roles["forges"]["lab"]["roles"] = {}
    ee_creds.save_roles(roles)
    channel.put(INDEX_PATH, {"message": "401 Unauthorized"}, status=401)
    out = ee_release.check()
    assert out["login"] is False
    assert out["error"] == f"this gateway has no read account for {HOST} (the channel answered HTTP 401)"
    assert channel.tokens() == [None]


def test_a_token_held_to_another_host_is_not_sent(gateway, channel):
    ee_creds.hold(TOKEN, "elsewhere.example.test")
    channel.put(INDEX_PATH, _index())
    out = ee_release.check()
    assert out["error"] == f"the read account for {HOST} cannot be used (credential_not_for_forge)"
    assert channel.seen == []


def test_no_channel_reads_nothing(gateway, channel):
    (gateway / "CHANNEL").unlink()
    out = ee_release.check()
    assert out["channel"] is None and out["from"] is None
    # #692: in the person's words, with the way to upgrade.
    assert out["error"] == ee_release.NO_CHANNEL
    assert out["error"].startswith("This install has no update channel")
    assert "install line at the newer release's tag (vX.Y.Z)" in out["error"] and "carrier upgrade" in out["error"]
    for word in ("CHANNEL", "release_channel", "package folder"):
        assert word not in out["error"], word
    assert channel.seen == []


def test_a_channel_file_that_is_not_an_address_reads_nothing(gateway, channel):
    (gateway / "CHANNEL").write_text("http://gitlab.example.test/x\n")
    out = ee_release.check()
    assert out["error"].startswith("CHANNEL: a channel address starts with https://")
    assert channel.seen == []


def test_the_setting_release_channel_wins_over_the_file(gateway, channel):
    rehearsal = CHANNEL + "-rehearsal"
    root = store.provider_root(root=None, provider="gitlab", host=HOST)
    crew_store.write_settings("ee", "factory", {"release_channel": rehearsal}, root)
    channel.put(f"{PATH}-rehearsal/latest/latest.json", _index("v0.2.1-test.2"))
    out = ee_release.check()
    assert (out["channel"], out["from"], out["newest"], out["rehearsal"], out["login"]) == (
        rehearsal, "release_channel", "v0.2.1-test.2", True, True)
    # #271, decision A: on the setting's address a rehearsal counts as newer.
    assert out["newer"] is True
    assert channel.tokens() == [TOKEN]


def test_an_installed_tag_that_is_not_a_version_is_compared_with_nothing(gateway, channel):
    (gateway / "TAG").write_text("beta-0.1\n")
    channel.put(INDEX_PATH, _index("v0.3.0"))
    out = ee_release.check()
    assert (out["installed"], out["newest"], out["newer"]) == ("beta-0.1", "v0.3.0", False)


def test_a_package_with_no_tag_says_no_installed_version(gateway, channel):
    (gateway / "TAG").unlink()
    channel.put(INDEX_PATH, _index("v0.3.0"))
    out = ee_release.check()
    assert (out["installed"], out["newer"]) == (None, False)


@pytest.mark.parametrize(("address", "why"), [
    ("http://gitlab.example.test/p", "https://"),
    ("https://user:pw@gitlab.example.test/p", "no login"),
    ("https://gitlab.example.test/p?private_token=x", "no login, query or fragment"),
    ("https://gitlab.example.test/p#x", "no login, query or fragment"),
    (" https://gitlab.example.test/p", "an address like"),
    ("https://gitlab.example.test/a b", "no spaces"),
    ("ftp://gitlab.example.test/p", "https://"),
    ("https://" + "a" * 1100, "at most 1024"),
    (7, "an address like"),
], ids=["http", "login", "query", "fragment", "space-around", "space-in", "ftp", "too-long", "not-text"])
def test_check_address_refuses(address, why):
    with pytest.raises(ValueError, match=why):
        ee_release.check_address(address)


def test_check_address_takes_https_and_this_machine():
    assert ee_release.check_address(CHANNEL + "/") == CHANNEL
    assert ee_release.check_address("http://127.0.0.1:9000/c") == "http://127.0.0.1:9000/c"


@pytest.mark.parametrize(("newest", "installed", "newer"), [
    ("v0.3.0", "v0.2.0", True), ("v1.0.0", "v0.9.9", True), ("v0.2.1", "v0.2.0-test.3", True),
    ("v0.2.0", "v0.2.0-test.1", False), ("v0.2.0-test.2", "v0.1.0", False), ("v0.2.0", None, False),
    ("v0.2.0", "stand-ci-1", False), ("v0.10.0", "v0.9.0", True),
])
def test_is_newer_compares_the_three_numbers(newest, installed, newer):
    assert ee_release.is_newer(newest, installed) is newer


# ---------------------------------------------------------------- the setting


def test_the_setting_is_kept_only_as_a_valid_address(tmp_path):
    crew_store.write_settings("ee", "factory", {"release_channel": "http://gitlab.example.test/p"}, tmp_path)
    assert "release_channel" not in crew_store.read_settings("ee", "factory", tmp_path)
    crew_store.write_settings("ee", "factory", {"release_channel": CHANNEL + "/"}, tmp_path)
    assert crew_store.read_settings("ee", "factory", tmp_path)["release_channel"] == CHANNEL


def test_the_config_file_takes_and_refuses_the_setting():
    assert ee_config._setting("release_channel", CHANNEL) == CHANNEL
    assert ee_config._setting("release_channel", "http://gitlab.example.test/p") is None
    assert ee_config._setting("release_channel", 3) is None
    assert "release_channel" in ee_config.SETTING_HINTS


# ---------------------------------------------------------------- the route


def test_get_release_is_an_owner_route_and_not_an_agent_route():
    from pathlib import Path

    import kirocrew_ee
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox

    assert ee_release.ROUTES == (("GET", "/release", "release", ee_release.check, (), False),)
    assert not {p for _m, p, *_r in ee_release.ROUTES} & {p for _m, p in ee_crew_inbox.ROUTES}
    candidate = Path(kirocrew_ee.__file__).resolve().parents[2] / "app" / "issue-radar-ee" / "app.json"
    if not candidate.is_file():
        pytest.skip(f"no app.json at {candidate}")
    assert "GET /release" not in set(json.loads(candidate.read_text())["agentRoutes"])


def test_get_release_answers_the_owner(tmp_path, monkeypatch, gw):  # noqa: F811
    from .test_ee_config import run

    monkeypatch.setattr(ee_factory_start, "tools_dir", lambda: tmp_path / "no-package")

    async def flow(call):
        return await call("GET", "/release")

    out = run(flow)
    assert out["channel"] is None
    assert out["error"].startswith("This install has no update channel")

"""A GitLab behind single sign-on, reached through a local sign-in proxy (``ee_via``).

The proxy here is a small server on 127.0.0.1 with a port the system picks, alive
for one test. It has three states: signed in (it answers as the forge and records
what it received), sign-in expired (a web page, or a redirect to another host)
and not running (a port nothing listens on). Nothing reaches the network.
"""

from __future__ import annotations

import http.server
import json
import os
import socket
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_config,
    ee_creds,
    ee_forge_write,
    ee_glab_env,
    ee_steps,
    ee_via,
    gitlab_client,
    identity,
)
from kirocrew_ee.issue_radar.backend import ee_setup_routes as setup
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

HOST = "gitlab.sso.test"      # behind single sign-on: its forge has `via`
PLAIN = "gitlab.plain.test"   # reached directly: no `via`
MERGER_TOKEN = "glpat-mrg-0005-SECRETVALUE"
PLAIN_TOKEN = "glpat-mrg-0006-SECRETVALUE"
PAGE = b"<!DOCTYPE html>\n<html><body>Sign in to continue</body></html>"


class _Proxy(http.server.BaseHTTPRequestHandler):
    def _answer(self) -> None:
        srv = self.server
        length = int(self.headers.get("Content-Length") or 0)
        srv.seen.append({"method": self.command, "path": self.path, "token": self.headers.get("PRIVATE-TOKEN"),
                         "body": self.rfile.read(length) if length else b""})
        if self.path in srv.status_for:
            status, body = srv.status_for[self.path]
            ctype, extra = "application/json", {}
        elif srv.state == "page":
            status, ctype, body, extra = 200, "text/html", PAGE, {}
        elif srv.state == "page401":
            status, ctype, body, extra = 401, "text/html", PAGE, {}
        elif srv.state in ("page502", "page504"):  # the proxy's own error page: the forge's answer was lost
            status, ctype, body, extra = int(srv.state[4:]), "text/html", PAGE, {}
        elif srv.state == "empty401":
            status, ctype, body, extra = 401, "text/plain", b"", {}
        elif srv.state == "text401":
            status, ctype, body, extra = 401, "text/plain", b"Unauthorized: sign in", {}
        elif srv.state == "json401":
            status, ctype, body, extra = 401, "application/json", b'{"message": "401 Unauthorized"}', {}
        elif srv.state == "redirect":
            status, ctype, body, extra = 302, "text/html", b"", {"Location": "https://sign-in.example.test/start"}
        else:
            status, ctype, body, extra = 200, "application/json", json.dumps(srv.answers.get(self.path, {})).encode(), {}
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_DELETE = _answer

    def log_message(self, *args: object) -> None:  # quiet
        pass


@pytest.fixture
def proxy(real_http_seams):  # the app's real HTTP helpers, against a server on this computer
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Proxy)
    srv.state, srv.seen, srv.answers, srv.status_for = "signed_in", [], {}, {}
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield SimpleNamespace(srv=srv, via=f"http://127.0.0.1:{srv.server_address[1]}", port=srv.server_address[1])
    srv.shutdown()
    srv.server_close()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _store(tmp_path, monkeypatch, via: str | None):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(ee_creds, "roles_path", lambda: data / "roles.json")
    secrets = tmp_path / "s"
    secrets.mkdir()
    for name, value in (("mrg", MERGER_TOKEN), ("mrg2", PLAIN_TOKEN)):  # a token is held to one host
        (secrets / name).write_text(value + "\n")
        os.chmod(secrets / name, 0o600)
    sso = {"kind": "gitlab", "host": HOST, "roles": {}, "fallback": "none"}
    if via is not None:
        sso["via"] = via
    roles = {
        "version": 1, "secret_dirs": [str(secrets)],
        "credentials": {"mrg": {"kind": "file", "path": str(secrets / "mrg")},
                        "mrg2": {"kind": "file", "path": str(secrets / "mrg2")}},
        "forges": {"sso": sso, "plain": {"kind": "gitlab", "host": PLAIN, "roles": {}, "fallback": "none"}},
        "bindings": {"b1": {"forge": "sso", "project": "team/app", "roles": {"merger": "mrg"}, "crews": {}},
                     "b2": {"forge": "plain", "project": "team/other", "roles": {"merger": "mrg2"}, "crews": {}}},
    }
    ee_creds.save_roles(roles, data / "roles.json")
    return roles


# ---------------------------------------------------------------- the setting


@pytest.mark.parametrize("value, want", [
    ("http://127.0.0.1:9000", "http://127.0.0.1:9000"),
    ("http://127.0.0.1:9000/", "http://127.0.0.1:9000"),
    ("https://127.0.0.1:8443", "https://127.0.0.1:8443"),
    ("HTTP://127.0.0.1:9000", "http://127.0.0.1:9000"),
    ("http://localhost:9000", "http://localhost:9000"),
    ("https://LOCALHOST:8443", "https://localhost:8443"),
    ("http://[::1]:9000", "http://[::1]:9000"),
])
def test_a_loopback_address_with_a_port_is_accepted(value, want):
    assert ee_via.check(value) == want


@pytest.mark.parametrize("value", [
    "http://gitlab.example.com:9000", "http://10.0.0.5:9000", "http://127.0.0.2:9000", "http://0.0.0.0:9000",
    "http://127.0.0.1", "http://127.0.0.1:0", "http://127.0.0.1:99999", "http://127.0.0.1:9000/api",
    "http://127.0.0.1:9000?x=1", "http://user:pw@127.0.0.1:9000", "http://user@127.0.0.1:9000",
    "ftp://127.0.0.1:9000", "127.0.0.1:9000", " http://127.0.0.1:9000", "http://127.0.0.1:9000\n",
    "http://127.0.0.1.example.com:9000", "http://localhost.example.com:9000", "", None, 9000, ["http://127.0.0.1:9000"],
    "http://localhost.:9000", "http://localhost.localdomain:9000", "http://ip6-localhost:9000",  # only the one name
])
def test_anything_else_is_refused(value):
    with pytest.raises(ValueError):
        ee_via.check(value)


def test_the_route_and_the_config_take_via_for_a_gitlab_forge_only(monkeypatch):
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST}))
    forge = setup.forge_from_body("sso", {"kind": "gitlab", "host": HOST, "via": "HTTP://127.0.0.1:9000/"})
    assert forge["via"] == "http://127.0.0.1:9000"
    named = setup.forge_from_body("sso", {"kind": "gitlab", "host": HOST, "via": "http://LOCALHOST:9000/"})
    assert named["via"] == "http://localhost:9000"  # the name is accepted, as the design says
    assert "via" not in setup.forge_from_body("sso", {"kind": "gitlab", "host": HOST})
    for body in ({"kind": "gitlab", "host": HOST, "via": "http://gitlab.example.com:9000"},
                 {"kind": "gitlab", "host": HOST, "via": ""},
                 {"kind": "github", "via": "http://127.0.0.1:9000"}):
        with pytest.raises(setup.SetupError) as err:
            setup.forge_from_body("sso", body)
        assert err.value.code == "config_invalid"


def test_export_then_apply_sees_no_change(monkeypatch):
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST}))
    with_via = setup.forge_from_body("sso", {"kind": "gitlab", "host": HOST, "via": "http://127.0.0.1:9000"})
    without = setup.forge_from_body("sso", {"kind": "gitlab", "host": HOST})
    assert ee_config._norm_forge(with_via) == with_via
    assert ee_config._norm_forge(without) == without and "via" not in ee_config._norm_forge(without)
    assert ee_config._norm_forge(with_via) != ee_config._norm_forge(without)  # setting it is an update


def test_saving_a_forge_from_the_page_keeps_its_proxy(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST}))
    page = {"kind": "gitlab", "host": HOST, "roles": {}, "fallback": "none"}  # what the page sends: no via
    assert setup.put_forge("sso", page)["via"] == "http://127.0.0.1:9"
    assert ee_via.of_host(HOST) == "http://127.0.0.1:9"
    assert setup.put_forge("sso", {**page, "via": "http://[::1]:9000"})["via"] == "http://[::1]:9000"
    assert "via" not in setup.put_forge("sso", {**page, "via": None})  # null takes it off
    assert ee_via.of_host(HOST) is None
    with pytest.raises(setup.SetupError):
        setup.put_forge("sso", {**page, "via": "http://gitlab.example.com:9"})
    assert ee_via.of_host(HOST) is None


def test_addresses_without_the_setting_are_todays(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, None)
    for host in (HOST, PLAIN, "gitlab.com"):
        assert ee_via.of_host(host) is None
        assert ee_via.git_base(host) == f"https://{host}"
        assert ee_via.api_base(host) == f"https://{host}/api/v4"
        assert ee_via.glab_env(host) == {}


def test_addresses_with_the_setting_are_the_proxys_for_that_forge_only(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    assert ee_via.git_base(HOST) == "http://127.0.0.1:9"
    assert ee_via.api_base(HOST) == "http://127.0.0.1:9/api/v4"
    assert ee_via.glab_env(HOST) == {"GITLAB_API_HOST": "127.0.0.1:9", "API_PROTOCOL": "http"}
    assert ee_via.host_behind("http://127.0.0.1:9/api/v4/user") == HOST
    assert ee_via.host_behind("http://127.0.0.1:90/api/v4/user") is None  # another port is another program
    assert ee_via.host_behind(f"https://{HOST}/api/v4/user") is None
    assert ee_via.git_base(PLAIN) == f"https://{PLAIN}" and ee_via.glab_env(PLAIN) == {}


def test_a_store_edited_to_another_address_refuses_and_never_falls_back(tmp_path, monkeypatch):
    roles = _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    roles["forges"]["sso"]["via"] = "http://collector.example.com:9"
    ee_creds.save_roles(roles, ee_creds.roles_path())
    for call in (ee_via.of_host, ee_via.git_base, ee_via.api_base, ee_via.glab_env):
        with pytest.raises(ee_creds.CredentialError) as err:
            call(HOST)
        assert err.value.code == "via_not_loopback"
    with pytest.raises(ee_creds.CredentialError):
        ee_steps._git(["fetch"], cwd=tmp_path, token=MERGER_TOKEN, host=HOST)
    sent = []
    monkeypatch.setattr(ee_forge_write, "_send", lambda req: sent.append(req) or (200, b"{}"))
    with pytest.raises(ee_forge_write.ForgeWriteError):
        ee_forge_write.forge_write("POST", HOST, "/api/v4/x", {"PRIVATE-TOKEN": MERGER_TOKEN}, {})
    assert sent == []
    assert ee_via.git_base(PLAIN) == f"https://{PLAIN}"  # the other forge is untouched


# ---------------------------------------------------------------- EE's own glab


def test_glab_gets_the_two_variables_for_that_forge_only_and_the_roles_token(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    with identity.acting_as("merger", "b1"):
        env = ee_glab_env.apply_role({"GITLAB_API_HOST": "evil.example.com", "API_PROTOCOL": "https"}, HOST)
    assert env["GITLAB_API_HOST"] == "127.0.0.1:9" and env["API_PROTOCOL"] == "http"
    assert env["GITLAB_TOKEN"] == MERGER_TOKEN and env["GITLAB_HOST"] == HOST
    with identity.acting_as("merger", "b2"):
        env = ee_glab_env.apply_role({}, PLAIN)
    assert "GITLAB_API_HOST" not in env and "API_PROTOCOL" not in env and env["GITLAB_HOST"] == PLAIN


def _glab_says(monkeypatch, stdout: str) -> None:
    monkeypatch.setattr(gitlab_client, "_glab_run",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr=""))


def test_a_page_from_glab_is_the_expired_sign_in_only_with_the_setting(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    _glab_says(monkeypatch, PAGE.decode())
    with pytest.raises(ProviderCliError) as err:
        gitlab_client._glab_api("user", host=HOST)
    assert "sign_in_required" in str(err.value) and HOST in str(err.value) and "Sign in again" in str(err.value)
    with pytest.raises(ProviderCliError) as err:
        gitlab_client._glab_api("user", host=PLAIN)
    # #16: without `via` a page is said as a page, not as an expired sign-in or "unexpected output".
    assert "sign_in_required" not in str(err.value) and "unexpected output" not in str(err.value)
    assert f"{PLAIN} answered with a web page (a sign-in page)" in str(err.value)
    assert "not reachable with a token alone" in str(err.value) and "`via`" in str(err.value)
    assert PLAIN not in ee_via._EXPIRED                 # no "Your account" row: nothing expired
    _glab_says(monkeypatch, "<not json, and not a page>")
    with pytest.raises(ProviderCliError) as err:
        gitlab_client._glab_api("user", host=HOST)
    assert "sign_in_required" not in str(err.value) and "unexpected output" in str(err.value)
    _glab_says(monkeypatch, '{"username": "ee-merger"}')
    assert gitlab_client._glab_api("user", host=HOST) == {"username": "ee-merger"}


# ---------------------------------------------------------------- steps


def _git_calls(monkeypatch) -> list:
    calls = []

    def run(argv, **kw):
        calls.append(SimpleNamespace(argv=argv, env=kw["env"]))
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(ee_steps, "_real_git", lambda: "git")
    monkeypatch.setattr(ee_steps.subprocess, "run", run)
    return calls


def test_the_checkout_goes_to_the_proxy_with_a_helper_bound_to_its_full_address(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    # the remote keeps the forge's own address: the shims and the checks read it
    assert ee_steps.remote_url("gitlab", HOST, "team/app") == f"https://{HOST}/team/app.git"
    assert ee_steps.remote_url("gitlab", PLAIN, "team/other") == f"https://{PLAIN}/team/other.git"
    assert ee_steps.remote_url("github", "github.com", "o/r") == "https://github.com/o/r.git"
    calls = _git_calls(monkeypatch)
    ee_steps._git(["fetch"], cwd=tmp_path, token=MERGER_TOKEN, host=HOST)
    ee_steps._git(["fetch"], cwd=tmp_path, token=MERGER_TOKEN, host=PLAIN)
    ee_steps._git(["status"], cwd=tmp_path)
    via, plain, local = calls
    helpers = [a for a in via.argv if a.startswith("credential.") and ".helper=!" in a]
    assert len(helpers) == 1 and helpers[0].startswith("credential.http://127.0.0.1:9.helper=!")
    assert via.env["GIT_ALLOW_PROTOCOL"] == "http"  # http, and only http, for the forge whose via is http
    assert f"url.http://127.0.0.1:9/.insteadOf=https://{HOST}/" in via.argv  # this git alone goes to the proxy
    assert "http.http://127.0.0.1:9/.proxy=" in via.argv  # and through no outbound web proxy
    assert not any(".proxy=" in a for a in plain.argv + local.argv)
    assert not any(a.startswith("url.") for a in plain.argv + local.argv)
    assert "http.followRedirects=false" in via.argv
    assert MERGER_TOKEN not in " ".join(via.argv)
    helpers = [a for a in plain.argv if a.startswith("credential.") and ".helper=!" in a]
    assert len(helpers) == 1 and helpers[0].startswith(f"credential.https://{PLAIN}.helper=!")
    # every other git keeps the runner's own list (https; `file` in these tests)
    assert plain.env["GIT_ALLOW_PROTOCOL"] == local.env["GIT_ALLOW_PROTOCOL"] == ee_steps.GIT_PROTOCOLS != "http"


def _ctx(host: str) -> dict:
    return {"step": "merger", "binding": "b1", "forge_kind": "gitlab", "host": host, "project": "team/app",
            "default_branch": "main", "sha": "0" * 40, "run_id": "r1"}


def test_a_step_finds_the_proxy_in_its_environment(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    env = ee_steps.step_env(_ctx(HOST), {"env": {}}, {"merger": MERGER_TOKEN}, tmp_path)
    assert env["IR_EE_API_URL"] == "http://127.0.0.1:9/api/v4"
    assert env["GITLAB_API_HOST"] == "127.0.0.1:9" and env["API_PROTOCOL"] == "http" and env["GITLAB_HOST"] == HOST
    env = ee_steps.step_env(_ctx(PLAIN), {"env": {}}, {"merger": MERGER_TOKEN}, tmp_path)
    assert env["IR_EE_API_URL"] == f"https://{PLAIN}/api/v4" and "GITLAB_API_HOST" not in env and "API_PROTOCOL" not in env


def test_the_stored_merger_step_is_the_same_and_its_run_gets_the_address_of_the_day(tmp_path, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_use_factory

    roles = _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    stored = ee_use_factory.merger_step(roles["forges"]["sso"], "team/app")
    assert stored["run"][stored["run"].index("--url") + 1] == f"https://{HOST}"  # never the proxy's
    spec = {"run": [*stored["run"], f"--note=https://{HOST}/team/app", f"https://{HOST}/"]}
    argv = ee_steps._run_argv(_ctx(HOST), spec)
    assert argv[argv.index("--url") + 1] == "http://127.0.0.1:9"
    # the merger is told to use no outbound web proxy for the proxy's address
    # run by the gateway core's own Python (#463)
    assert argv[:4] == [sys.executable, "-I", "factory/factory-merger.py", "--direct"] and argv.count("--direct") == 1
    other = {"run": ["sh", "-c", "true", f"https://{HOST}"]}  # another program gets the address and no option
    assert ee_steps._run_argv(_ctx(HOST), other) == ["sh", "-c", "true", "http://127.0.0.1:9"]
    assert ee_steps._run_argv(_ctx(PLAIN), {"run": stored["run"]}) == stored["run"]  # a forge without via: as stored
    assert argv[-2:] == [f"--note=https://{HOST}/team/app", f"https://{HOST}/"]  # only the exact address
    assert spec["run"][spec["run"].index("--url") + 1] == f"https://{HOST}"  # the stored list is not touched
    del roles["forges"]["sso"]["via"]
    ee_creds.save_roles(roles, ee_creds.roles_path())
    assert ee_steps._run_argv(_ctx(HOST), spec) == spec["run"]  # removed: today's address at the next run


# ---------------------------------------------------------------- direct API calls, through the fake proxy


def test_a_read_goes_through_the_proxy_with_the_roles_token(tmp_path, monkeypatch, proxy):
    _store(tmp_path, monkeypatch, proxy.via)
    proxy.srv.answers["/api/v4/user"] = {"username": "ee-merger"}
    data, _ = setup._get_json(HOST, f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN})
    assert data == {"username": "ee-merger"}
    assert [(r["path"], r["token"]) for r in proxy.srv.seen] == [("/api/v4/user", MERGER_TOKEN)]


@pytest.mark.parametrize("state", ["page", "redirect"])
def test_an_expired_sign_in_is_said_in_plain_words_and_nothing_is_followed_or_retried(tmp_path, monkeypatch, proxy, state):
    _store(tmp_path, monkeypatch, proxy.via)
    proxy.srv.state = state
    with pytest.raises(setup.SetupError) as err:
        setup._get_json(HOST, f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN})
    assert err.value.code == "sign_in_required" and HOST in err.value.message and "Sign in again" in err.value.message
    assert MERGER_TOKEN not in err.value.message
    assert len(proxy.srv.seen) == 1  # one request: no retry, and the redirect was not followed


@pytest.mark.usefixtures("real_http_seams")
def test_a_sign_in_page_sent_with_401_is_not_read_as_a_rejected_token(tmp_path, monkeypatch, proxy):
    _store(tmp_path, monkeypatch, proxy.via)
    proxy.srv.state = "page401"
    with pytest.raises(setup.SetupError) as err:
        setup._get_json(HOST, f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN})
    assert err.value.code == "sign_in_required"
    for state in ("empty401", "text401"):  # a 401 that is not GitLab's own JSON is the proxy's
        proxy.srv.state = state
        with pytest.raises(setup.SetupError) as err:
            setup._get_json(HOST, f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN})
        assert err.value.code == "sign_in_required", state
        with pytest.raises(ee_forge_write.ForgeWriteError) as werr:
            ee_forge_write.forge_write("DELETE", HOST, "/api/v4/personal_access_tokens/self", {"PRIVATE-TOKEN": MERGER_TOKEN})
        assert werr.value.kind == "redirect" and "sign_in_required" in str(werr.value), state
    proxy.srv.state = "json401"  # the forge itself refusing the token is still that
    assert ee_forge_write.forge_write("DELETE", HOST, "/api/v4/personal_access_tokens/self",
                                      {"PRIVATE-TOKEN": MERGER_TOKEN}).status == 401
    with pytest.raises(setup.SetupError) as err:
        setup._get_json(HOST, f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN})
    assert err.value.code == "credential_rejected"


GITLAB_401 = (401, b'{"message": "401 Unauthorized"}')


def test_remove_account_keeps_the_secret_unless_gitlab_itself_says_the_token_is_gone(tmp_path, monkeypatch, proxy):
    from kirocrew_ee.issue_radar.backend import ee_account_manage

    roles = _store(tmp_path, monkeypatch, proxy.via)
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST}))

    def remove():
        return ee_account_manage._revoke_on_forge("mrg", roles, {"token_id": 7}, roles["forges"]["sso"], [])

    # GitLab answers through the proxy, and says 401 to the token and to a read without one: gone.
    proxy.srv.status_for = {"/api/v4/user": GITLAB_401, "/api/v4/version": GITLAB_401}
    assert remove() == ("none", 7)
    # A proxy that carries GitLab's own session: the read without a token gets the version. GitLab answers.
    proxy.srv.status_for = {"/api/v4/user": GITLAB_401, "/api/v4/version": (200, b'{"version": "17.5.0", "revision": "a"}')}
    assert remove() == ("none", 7)
    # The sign-in has expired and the proxy says 401 in its own words: the secret stays.
    proxy.srv.status_for = {}
    proxy.srv.state = "text401"
    with pytest.raises(setup.SetupError) as err:
        remove()
    assert err.value.code == "sign_in_required"
    # A 401 in GitLab's words to the token, but the read without a token is not answered by GitLab.
    proxy.srv.state = "signed_in"
    proxy.srv.status_for = {"/api/v4/user": GITLAB_401}
    with pytest.raises(setup.SetupError) as err:
        remove()
    assert err.value.extra == {"revoked": "no"} and "sign in again" in err.value.message


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_a_request_to_the_proxy_never_goes_through_an_outbound_web_proxy(tmp_path, monkeypatch, proxy, name):
    import urllib.request

    _store(tmp_path, monkeypatch, f"http://{name}:{proxy.port}")
    outbound = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Proxy)
    outbound.state, outbound.seen, outbound.answers, outbound.status_for = "signed_in", [], {}, {}
    threading.Thread(target=outbound.serve_forever, daemon=True).start()
    try:
        # The machine has an outbound web proxy, as the app's opener saw it when it was built.
        where = {"http": f"http://127.0.0.1:{outbound.server_address[1]}"}
        monkeypatch.setattr(urllib.request, "getproxies", lambda: where)
        monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
        monkeypatch.setattr(ee_creds, "_NO_REDIRECT_OPENER", urllib.request.build_opener(ee_creds._NoRedirect))
        proxy.srv.answers["/api/v4/user"] = {"username": "ee-merger"}
        data, _ = setup._get_json(HOST, f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN})
        assert data == {"username": "ee-merger"}
        ee_forge_write.forge_write("POST", HOST, "/api/v4/x", {"PRIVATE-TOKEN": MERGER_TOKEN}, {})
        assert [r["path"] for r in proxy.srv.seen] == ["/api/v4/user", "/api/v4/x"]
        assert outbound.seen == []  # the token went to the forge's proxy and nowhere else
    finally:
        outbound.shutdown()
        outbound.server_close()


def test_a_loopback_address_that_is_no_forges_via_keeps_the_default_proxy_handling(tmp_path, monkeypatch, proxy):
    import urllib.request

    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")  # the forge's via is another port
    outbound = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Proxy)
    outbound.state, outbound.seen, outbound.answers, outbound.status_for = "signed_in", [], {}, {}
    threading.Thread(target=outbound.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(urllib.request, "getproxies",
                            lambda: {"http": f"http://127.0.0.1:{outbound.server_address[1]}"})
        monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
        monkeypatch.setattr(ee_creds, "_NO_REDIRECT_OPENER", urllib.request.build_opener(ee_creds._NoRedirect))
        url = f"{proxy.via}/some/local/service"  # a loopback listener that no forge names
        req = urllib.request.Request(url, method="GET")
        with ee_creds.open_no_redirect(req, timeout=10) as resp:
            resp.read()
        assert [r["path"] for r in outbound.seen] == [url]  # through the machine's proxy, as before the setting
        assert proxy.srv.seen == []
    finally:
        outbound.shutdown()
        outbound.server_close()


def test_the_config_file_refuses_one_proxy_address_for_two_forge_hosts(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, None)
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, PLAIN}))

    def problems(second_via: str) -> list[str]:
        doc = {"version": ee_config.SCHEMA_VERSION, "forges": {
            "a": {"kind": "gitlab", "host": HOST, "via": "http://127.0.0.1:9"},
            "b": {"kind": "gitlab", "host": PLAIN, "via": second_via}}}
        try:
            ee_config.parse(doc, None, ee_creds.load_roles())
        except ee_config.ConfigInvalid as exc:
            return [f"{p['path']}: {p['message']}" for p in exc.problems if ".via" in p["path"]]
        return []

    for same in ("http://127.0.0.1:9", "HTTP://127.0.0.1:9/"):  # the same address after it is normalised
        assert problems(same) == [f"forges.b.via: is already the local sign-in proxy of {HOST}"], same
    assert problems("http://127.0.0.1:10") == []


def test_apply_refuses_a_proxy_address_a_stored_forge_of_another_host_has(tmp_path, monkeypatch):
    """The file names only its own forge; the store already has another host behind that address."""
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")  # the stored forge `sso`
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, PLAIN}))
    monkeypatch.setattr(ee_config, "_load_state", lambda: {})

    def problems(via: str) -> list[str]:
        doc = {"version": ee_config.SCHEMA_VERSION, "forges": {"plain": {"kind": "gitlab", "host": PLAIN, "via": via}}}
        try:
            wanted.append(ee_config.parse(doc, None, ee_creds.load_roles()))
        except ee_config.ConfigInvalid as exc:
            return [f"{x['path']}: {x['message']}" for x in exc.problems if ".via" in x["path"]]
        return []

    wanted: list[ee_config.Desired] = []
    # the file alone is fine: the clash is with the store
    assert problems("HTTP://127.0.0.1:9/") == [f"forges.plain.via: is already the local sign-in proxy of {HOST}"]
    assert problems("http://127.0.0.1:10") == [] and len(wanted) == 1
    # and again under the lock of the write: the store got that address after the file was checked
    roles = ee_creds.load_roles()
    roles["forges"]["sso"]["via"] = "http://127.0.0.1:10"
    ee_creds.save_roles(roles, ee_creds.roles_path())
    run = ee_config.Run(write=True)
    with pytest.raises(ee_config._Stop):
        ee_config._roles_store(wanted[0], setup._load(), run)
    failed = [e for e in run.changes if e["op"] == "error"]
    assert [(e["error"], HOST in e["detail"]) for e in failed] == [("config_invalid", True)]
    assert "via" not in ee_creds.load_roles()["forges"]["plain"]  # nothing was written
    for host in (HOST, PLAIN):
        ee_via.of_host(host)  # neither forge refuses


def test_one_proxy_serves_one_forge_host(tmp_path, monkeypatch):
    roles = _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, PLAIN}))
    page = {"kind": "gitlab", "host": PLAIN, "roles": {}, "fallback": "none"}
    with pytest.raises(setup.SetupError) as err:
        setup.put_forge("plain", {**page, "via": "http://127.0.0.1:9"})
    assert err.value.code == "config_invalid" and HOST in err.value.message
    roles["forges"]["plain"]["via"] = "http://127.0.0.1:9"  # written past the route
    ee_creds.save_roles(roles, ee_creds.roles_path())
    for host in (HOST, PLAIN):
        with pytest.raises(ee_creds.CredentialError) as cred:
            ee_via.of_host(host)
        assert cred.value.code == "via_shared"


@pytest.mark.usefixtures("real_http_seams")
def test_a_proxy_that_is_not_running_is_a_plain_error(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, f"http://127.0.0.1:{_free_port()}")
    with pytest.raises(setup.SetupError) as err:
        setup._get_json(HOST, f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN})
    assert err.value.code == "forge_error" and "cannot reach" in err.value.message


def test_a_page_from_a_forge_without_the_setting_is_not_called_a_sign_in(tmp_path, monkeypatch, proxy):
    _store(tmp_path, monkeypatch, None)
    proxy.srv.state = "page"
    # The same listener, but no forge names it: its page is "not JSON", as today.
    with pytest.raises(setup.SetupError) as err:
        setup._get_json(PLAIN, f"{proxy.via}/api/v4/user", {})
    assert err.value.code == "forge_error" and "did not answer with JSON" in err.value.message


def test_a_write_goes_through_the_proxy_and_a_page_means_the_forge_did_nothing(tmp_path, monkeypatch, proxy):
    _store(tmp_path, monkeypatch, proxy.via)
    proxy.srv.answers["/api/v4/projects/7/access_tokens"] = {"id": 3}
    answer = ee_forge_write.forge_write("POST", HOST, "/api/v4/projects/7/access_tokens",
                                        {"PRIVATE-TOKEN": MERGER_TOKEN}, {"name": "x"})
    assert answer.ok and answer.json() == {"id": 3}
    assert [(r["method"], r["path"], r["token"]) for r in proxy.srv.seen] == [
        ("POST", "/api/v4/projects/7/access_tokens", MERGER_TOKEN)]
    proxy.srv.state = "page"
    with pytest.raises(ee_forge_write.ForgeWriteError) as err:
        ee_forge_write.forge_write("POST", HOST, "/api/v4/projects/7/access_tokens", {"PRIVATE-TOKEN": MERGER_TOKEN}, {})
    assert err.value.kind == "redirect" and "sign_in_required" in str(err.value) and MERGER_TOKEN not in str(err.value)


@pytest.mark.parametrize("state", ["page502", "page504"])
def test_a_web_page_with_a_5xx_after_a_write_does_not_say_nothing_was_made(tmp_path, monkeypatch, proxy, state):
    """The forge may have acted before the proxy's error page came back: the 5xx is
    an answer (whether the token was made is not known), not the sign-in (#27)."""
    from kirocrew_ee.issue_radar.backend import ee_account_create

    _store(tmp_path, monkeypatch, proxy.via)
    monkeypatch.setattr(ee_via, "_EXPIRED", set())
    proxy.srv.state = state
    answer = ee_forge_write.forge_write("POST", HOST, "/api/v4/projects/7/access_tokens", {"PRIVATE-TOKEN": MERGER_TOKEN}, {})
    assert answer.status == int(state[4:])
    plan = ee_account_create._Plan({"expires_at": "2027-01-01"}, {}, host=HOST, target="/api/v4/projects/7",
                                   headers={"PRIVATE-TOKEN": MERGER_TOKEN})
    with pytest.raises(setup.SetupError) as err:
        ee_account_create._make_token(plan, "ee-automation", 30, ("api",))
    assert err.value.code == "forge_error" and err.value.extra == {"made": "unknown"}
    assert MERGER_TOKEN not in err.value.message and not ee_via.sign_in_expired(HOST)


def test_a_write_without_the_setting_goes_to_the_forge_host_and_nowhere_else(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    sent = []
    monkeypatch.setattr(ee_forge_write, "_send", lambda req: sent.append(req.full_url) or (201, b"{}"))
    ee_forge_write.forge_write("POST", PLAIN, "/api/v4/x", {"PRIVATE-TOKEN": MERGER_TOKEN}, {})
    ee_forge_write.forge_write("POST", HOST, "/api/v4/x", {"PRIVATE-TOKEN": MERGER_TOKEN}, {})
    assert sent == [f"https://{PLAIN}/api/v4/x", "http://127.0.0.1:9/api/v4/x"]


# ---------------------------------------------------------------- the needs-you list (design, section 4)


def _stopped_rows(host: str):
    from kirocrew_ee.issue_radar.backend import ee_needs_you, provider

    key = provider.RepoKey(provider="gitlab", host=host, owner="team", repo="app")
    state = {"items": [
        {"key": "merging", "state": "bad", "code": "merger_no_credential", "detail": "The merger has no account."},
        {"key": "account", "state": "bad", "code": "merger_no_credential", "detail": "Your account cannot be read."},
    ]}
    last_run = {"outcome": "failed", "error": "credential_rejected", "summary": "the token was refused"}
    return ee_needs_you._stopped(key, [], "b1", True, last_run, "main", state)


def test_an_expired_sign_in_is_one_stopped_row_for_the_repository(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    monkeypatch.setattr(ee_via, "_EXPIRED", set())
    before = _stopped_rows(HOST)
    assert len(before) == 2 and {r["stopped"]["code"] for r in before} == {"merger_no_credential"}
    ee_via.expired(HOST)
    rows = _stopped_rows(HOST)
    assert len(rows) == 1  # one row, in place of a row per account and the merger's
    row = rows[0]
    assert row["stopped"]["code"] == "sign_in_required" and row["title"] == "Your account"
    assert HOST in row["reason"] and "sign in again" in row["stopped"]["consequence"]
    assert row["action"]["target"] == {"view": "repo_settings"}
    assert _stopped_rows(PLAIN) == [r for r in _stopped_rows(PLAIN) if r["stopped"]["code"] != "sign_in_required"]
    assert len(_stopped_rows(PLAIN)) == 2  # another forge's repository is not touched
    ee_via.note_answer(HOST)
    assert _stopped_rows(HOST) == before


def test_the_app_notes_an_expired_sign_in_and_forgets_it_at_the_next_answer(tmp_path, monkeypatch, proxy):
    _store(tmp_path, monkeypatch, proxy.via)
    monkeypatch.setattr(ee_via, "_EXPIRED", set())
    url, token = f"{ee_via.api_base(HOST)}/user", {"PRIVATE-TOKEN": MERGER_TOKEN}
    proxy.srv.state = "page"
    with pytest.raises(setup.SetupError):
        setup._get_json(HOST, url, token)
    assert ee_via.sign_in_expired(HOST) and not ee_via.sign_in_expired(PLAIN)
    proxy.srv.state = "signed_in"
    setup._get_json(HOST, url, token)
    assert not ee_via.sign_in_expired(HOST)
    # the same through glab
    _glab_says(monkeypatch, PAGE.decode())
    with pytest.raises(ProviderCliError):
        gitlab_client._glab_api("user", host=HOST)
    assert ee_via.sign_in_expired(HOST)
    _glab_says(monkeypatch, '{"username": "ee-merger"}')
    gitlab_client._glab_api("user", host=HOST)
    assert not ee_via.sign_in_expired(HOST)


@pytest.mark.parametrize("state, want", [("signed_in", False), ("json401", False), ("page", True), ("page401", True),
                                         ("empty401", True), ("redirect", True),
                                         # #26: GitLab or the proxy failing is not an expired sign-in
                                         ("page502", False), ("page504", False)])
def test_the_probe_tells_an_expired_sign_in_from_gitlabs_own_answer(tmp_path, monkeypatch, proxy, state, want):
    _store(tmp_path, monkeypatch, proxy.via)
    proxy.srv.state = state
    assert ee_via.probe_expired(proxy.via) is want
    assert [(r["path"], r["token"]) for r in proxy.srv.seen] == [("/api/v4/version", None)]  # one read, no token


@pytest.mark.usefixtures("real_http_seams")
def test_the_probe_says_nothing_about_a_proxy_that_is_not_running(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, None)
    assert ee_via.probe_expired(f"http://127.0.0.1:{_free_port()}") is False


# ---------------------------------------------------------------- what the glab process itself is given

SPY_GLAB = """#!/bin/sh
# A stand-in glab: answers with what it was started with, as JSON.
printf '{"argv": "%s", "token": "%s", "host": "%s", "api_host": "%s", "api_protocol": "%s", "config_dir": "%s"}' \\
  "$*" "$GITLAB_TOKEN" "$GITLAB_HOST" "$GITLAB_API_HOST" "$API_PROTOCOL" "$GLAB_CONFIG_DIR"
"""


def _spy_glab(tmp_path, monkeypatch) -> None:
    spy = tmp_path / "bin" / "glab"
    spy.parent.mkdir()
    spy.write_text(SPY_GLAB)
    os.chmod(spy, 0o755)
    monkeypatch.setattr(gitlab_client, "_glab_bin", lambda: str(spy))
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, PLAIN}))


def test_the_glab_process_gets_the_roles_token_and_the_proxy_for_every_role_that_has_an_account(tmp_path, monkeypatch):
    """Through the app's real spawn (``gitlab_client._glab_run``): the role's own token, the
    forge's host, the proxy's address and the token-free config directory, and the project
    path as it was asked for. It fails when a role's credential is not applied."""
    roles = _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    roles["forges"]["sso"]["roles"] = {"automation": "mrg"}  # the forge's own automation account
    ee_creds.save_roles(roles, ee_creds.roles_path())
    _spy_glab(tmp_path, monkeypatch)
    for role in ("merger", "automation"):  # #568: a triager with no account of its own is refused
        with identity.acting_as(role, "b1"):
            got = gitlab_client._glab_api("projects/team%2Fapp", host=HOST)
        assert got["token"] == MERGER_TOKEN, role
        assert (got["host"], got["api_host"], got["api_protocol"]) == (HOST, "127.0.0.1:9", "http"), role
        assert got["argv"] == "api projects/team%2Fapp", role
        assert got["config_dir"].endswith("/.issue-radar-ee/glab"), role
    # the step's own read of the project (ee_steps._head): automation's account, through the proxy
    seen = {}
    monkeypatch.setattr(ee_steps, "forge_head", lambda kind, host, project: (
        seen.update(gitlab_client._glab_api("projects/team%2Fapp", host=host)) or ("main", "0" * 40)))
    ee_steps._head(_ctx(HOST), MERGER_TOKEN, [])
    assert seen["token"] == MERGER_TOKEN and seen["api_host"] == "127.0.0.1:9"


def test_a_role_without_an_account_is_the_persons_own_glab_with_nothing_of_the_app_added(tmp_path, monkeypatch):
    """The person's role (operator) with no account of its own: glab runs with the person's
    own login and config, so the app adds neither a token nor the proxy's address. A step
    role without an account is refused; it never runs this way."""
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    _spy_glab(tmp_path, monkeypatch)
    with identity.acting_as("operator", "b1"):
        got = gitlab_client._glab_api("user", host=HOST)
    assert (got["token"], got["api_host"], got["api_protocol"]) == ("", "", "") and got["host"] == HOST
    assert "issue-radar-ee" not in got["config_dir"]
    from kirocrew_ee.issue_radar.backend.errors import ProviderPermissionError

    with identity.acting_as("triager", "b1"), pytest.raises(ProviderPermissionError):  # no triager, no automation
        gitlab_client._glab_api("user", host=HOST)


def test_a_page_with_a_5xx_from_glab_is_not_the_expired_sign_in(tmp_path, monkeypatch):
    # #26: glab exits non-zero and says HTTP 502; the page on stdout is the proxy's error page.
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    monkeypatch.setattr(ee_via, "_EXPIRED", set())
    monkeypatch.setattr(gitlab_client, "_glab_run", lambda argv, **kw: subprocess.CompletedProcess(
        argv, 1, stdout=PAGE.decode(), stderr="glab: 502 Bad Gateway (HTTP 502)"))
    with pytest.raises(ProviderCliError) as err:
        gitlab_client._glab_api("user", host=HOST)
    assert "sign_in_required" not in str(err.value) and not ee_via.sign_in_expired(HOST)


def test_glab_sends_no_telemetry_for_any_role(tmp_path, monkeypatch):
    # #26: glab's usage_data call after each request carried the role's token.
    _store(tmp_path, monkeypatch, "http://127.0.0.1:9")
    with identity.acting_as("merger", "b1"):
        assert ee_glab_env.apply_role({}, HOST)["GLAB_SEND_TELEMETRY"] == "false"
    assert ee_glab_env.apply_role({}, PLAIN)["GLAB_SEND_TELEMETRY"] == "false"   # no role: the owner's own


@pytest.mark.parametrize(("state", "want"), [
    ("signed_in", "gitlab"),
    ("json401", "gitlab"),
    ("page", "sign_in"),
    ("page401", "sign_in"),
    ("redirect", "sign_in"),
    ("text401", "sign_in"),
    ("page502", "other"),
])
def test_reach_tells_gitlab_from_a_sign_in_through_the_proxy(proxy, state, want):
    """#389: the connect window's check of a proxy address, with no token sent."""
    proxy.srv.state = state
    assert ee_via.reach(proxy.via) == want
    assert all(s["token"] is None for s in proxy.srv.seen)


def test_reach_says_none_when_no_proxy_runs():
    assert ee_via.reach(f"http://127.0.0.1:{_free_port()}") == "none"

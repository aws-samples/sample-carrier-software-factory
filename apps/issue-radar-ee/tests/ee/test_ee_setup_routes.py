"""EE #40 (design v0.1 T5): the setup API.

The routes run on a real aiohttp server with the fork's ``_require_enabled``
wrapper. A middleware plays the gateway's auth: by default the request is the
dashboard owner; ``X-Test-Caller`` turns it into a crew (internal secret), an app
token or a non-owner subject. The forge is faked at ``gitlab_client._glab_api``
(the app's own calls; the fake answers for the token the broker put into glab's
environment) and at ``ee_setup_routes._http_get`` (credential verify).

Every answer of every test passes through ``call``, which fails the test when a
secret value appears in it.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import stat
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import (
    ee_creds,
    ee_setup_routes,
    gitlab_client,
    identity,
    routes,
    store,
)
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

OWNER = "owner-user"
HOST = "gitlab.stand.test"
BASE = "/api/apps/issue-radar-ee"

# token -> (login, user id, access level on the project)
FORGE = {
    "glpat-op-0001": ("ee-operator", 1, 50),
    "glpat-auto-0002": ("ee-automation", 2, 30),
    "glpat-crew-0003": ("ee-crew-alpha", 3, 30),
    "glpat-trg-0004": ("ee-triager", 4, 20),
    "glpat-mrg-0005": ("ee-merger", 5, 40),
    "glpat-boss-0006": ("ee-crew-boss", 6, 40),  # a crew token with Maintainer
    "glpat-twin-0007": ("ee-merger", 5, 40),  # another token of the merger's account
}
SECRETS = tuple(FORGE)
# token -> expires_at (GET /personal_access_tokens/self); others 2027-01-01
EXPIRES: dict[str, str | None] = {}
# token -> (username, display name) of a group or project access token's bot user
BOTS: dict[str, tuple[str, str]] = {}
# "groups/<id>" or "projects/<id>" -> full path, as the token's own bot reads it
# (credential verify records what an access token is limited to); others answer 404
PATHS: dict[str, str] = {}
#: The tests' "now": 2026-11-08 00:00 UTC.
NOW = 1794096000.0


@pytest.fixture
def gw(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    roles_file = tmp_path / "data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles_file)
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST}))
    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: NOW)
    monkeypatch.setattr(ee_setup_routes, "_EXPIRY_CACHE", {})  # each test reads expiries afresh
    monkeypatch.setattr(ee_setup_routes, "_GATE_CACHE", {})  # and the forge-side gate
    connected: set[tuple[str, str, str]] = set()
    monkeypatch.setattr(
        store, "add_connected_repo",
        lambda owner, repo, *, permissions=None, provider="", host="": connected.add((host, owner, repo)),
    )
    monkeypatch.setattr(
        store, "is_repo_connected",
        lambda owner, repo, *, provider="", host="", **_kw: (host, owner, repo) in connected,
    )
    calls: list[tuple[str, str]] = []

    def glab_api(path, *, host, **_kw):
        token = gitlab_client._glab_env(host).get("GITLAB_TOKEN", "")
        calls.append((identity.current_role(), path))
        if token not in FORGE:
            raise ProviderCliError("glab api failed: 401 Unauthorized")
        login, uid, level = FORGE[token]
        if path == "user":
            if token in BOTS:
                return {"username": BOTS[token][0], "name": BOTS[token][1], "id": uid, "bot": True}
            return {"username": login, "id": uid}
        if "/members/all/" in path:  # the effective level (forge gate)
            return {"id": uid, "username": login, "access_level": level}
        if path == "metadata":  # the stand is GitLab CE: no approval rules (forge gate)
            return {"version": "19.5.3", "enterprise": False}
        if path.endswith("/protected_branches/main"):
            return {"name": "main", "merge_access_levels": [{"access_level": 40, "user_id": None, "group_id": None}]}
        if path.startswith("projects/"):
            # A group access token's bot is a member of the group, not the project.
            access = {"project_access": None, "group_access": {"access_level": level}} if token in BOTS else {
                "project_access": {"access_level": level}}
            return {"path_with_namespace": unquote(path.split("/", 1)[1]), "default_branch": "main",
                    "visibility": "private", "permissions": access}
        raise AssertionError(path)

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)

    def http_get(url, headers):
        token = headers.get("PRIVATE-TOKEN", "")
        if token not in FORGE:
            import urllib.error

            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        login, uid, _level = FORGE[token]
        if url.endswith("/api/v4/user"):
            if token in BOTS:
                return 200, {}, json.dumps({"username": BOTS[token][0], "name": BOTS[token][1], "id": uid, "bot": True}).encode()
            return 200, {}, json.dumps({"username": login, "id": uid, "bot": False}).encode()
        if url.endswith("/personal_access_tokens/self"):
            return 200, {}, json.dumps({"expires_at": EXPIRES.get(token, "2027-01-01")}).encode()
        what = "/".join(url.split("/api/v4/", 1)[-1].split("/")[:2])
        if what.startswith(("groups/", "projects/")):
            if what not in PATHS:
                import urllib.error

                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            field = "full_path" if what.startswith("groups/") else "path_with_namespace"
            return 200, {}, json.dumps({field: PATHS[what]}).encode()
        raise AssertionError(url)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    return SimpleNamespace(tmp=tmp_path, home=home, roles_file=roles_file, connected=connected, calls=calls)


@web.middleware
async def _auth(request, handler):
    caller = request.headers.get("X-Test-Caller", "owner")
    if caller == "owner":
        request["user"], request["app"] = OWNER, ""
    elif caller == "crew":
        request["internal_auth"] = True
    elif caller == "app":
        request["user"], request["app"] = "issue-radar-ee", "issue-radar-ee"
    else:
        request["user"], request["app"] = caller, ""
    return await handler(request)


def _app(extra: dict | None = None) -> web.Application:
    app = web.Application(middlewares=[_auth])
    app["state"] = SimpleNamespace(owner_id=OWNER)
    for key, value in (extra or {}).items():
        app[key] = value
    ee_setup_routes.register_routes(app)
    return app


def run(fn, *, app_extra: dict | None = None):
    async def main():
        async with TestClient(TestServer(_app(app_extra))) as client:
            async def call(method, path, body=None, *, caller="owner", status=200, content_type="application/json"):
                headers = {"X-Test-Caller": caller}
                kw = {}
                if method in ("POST", "PUT"):
                    headers["Content-Type"] = content_type
                    kw["data"] = json.dumps(body if body is not None else {})
                resp = await client.request(method, BASE + path, headers=headers, **kw)
                text = await resp.text()
                leaked = [s for s in SECRETS if s in text]
                assert not leaked, (method, path, "answer contains a secret")
                assert resp.status == status, (method, path, resp.status, text)
                return json.loads(text) if text else None

            return await fn(call)

    return asyncio.run(main())


async def _setup_stand(call, *, crew_token="glpat-crew-0003", merger_token="glpat-mrg-0005"):
    """Empty gateway -> forge, credentials, binding, using only the setup routes."""
    await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
    tokens = {"stand-operator": "glpat-op-0001", "stand-automation": "glpat-auto-0002",
              "stand-crew-alpha": crew_token, "stand-triager": "glpat-trg-0004", "stand-merger": merger_token}
    for ref, value in tokens.items():
        out = await call("POST", f"/credentials/{ref}/secret", {"value": value + "\n"})
        assert out["kind"] == "file" and out["status"] == "ok"
    await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST,
                                        "roles": {"operator": "stand-operator", "automation": "stand-automation"}})
    return await call("PUT", "/bindings/stand-calc", {
        "forge": "stand", "project": "ee-probe/calc",
        "roles": {"triager": "stand-triager", "merger": "stand-merger"},
        "crews": {"c_16218cc3": "stand-crew-alpha"}, "humans": ["ee-operator"],
        "authors": {"c_16218cc3": {"name": "EE Crew Alpha", "email": "ee-crew-alpha@example.invalid"}},
    })


def test_an_empty_gateway_reaches_a_working_gitlab_binding(gw, caplog):
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        assert (await call("GET", "/credentials")) == {"credentials": []}
        assert (await call("GET", "/forges")) == {"forges": {}}
        binding = await _setup_stand(call)
        assert binding["connected"] is True and binding["project"] == "ee-probe/calc"
        who = await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})
        assert who == {"ref": "stand-merger", "forge": "stand", "login": "ee-merger", "name": None, "kind": "pat",
                       "expires_at": "2027-01-01"}
        verify = await call("POST", "/bindings/stand-calc/verify")
        listed = await call("GET", "/bindings")
        creds = await call("GET", "/credentials")
        return verify, listed, creds

    verify, listed, creds = run(flow)
    assert verify["ok"] is True, verify["problems"]
    logins = {e["role"]: e.get("login") for e in verify["roles"]}
    assert logins == {"operator": "ee-operator", "automation": "ee-automation", "triager": "ee-triager",
                      "merger": "ee-merger", "crew:c_16218cc3": "ee-crew-alpha"}
    assert listed["bindings"][0]["connected"] is True
    assert {c["ref"]: c["used_by"] for c in creds["credentials"]}["stand-crew-alpha"] == [
        "binding stand-calc: crew c_16218cc3"]
    # Working: the crew's and the merger's forge calls now carry their own tokens.
    with identity.acting_as(identity.crew_role("c_16218cc3")):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == "glpat-crew-0003"
    with identity.acting_as(identity.MERGER, "stand-calc"):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == "glpat-mrg-0005"
    assert ee_creds.roles_problem() is None
    # Each verify call ran under the role it checked.
    assert ("crew:c_16218cc3", "user") in gw.calls and ("merger", "projects/ee-probe%2Fcalc/protected_branches/main") in gw.calls
    # Typed secrets are 0600 files in a 0700 directory.
    d = ee_creds.secrets_dir()
    assert stat.S_IMODE(d.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in d.iterdir())
    assert not [s for s in SECRETS if s in caplog.text]


def test_verify_reports_a_maintainer_crew_and_a_shared_login(gw):
    async def flow(call):
        await _setup_stand(call, crew_token="glpat-boss-0006")
        await call("POST", "/credentials/stand-crew-beta/secret", {"value": "glpat-twin-0007"})
        await call("PUT", "/bindings/stand-calc", {
            "forge": "stand", "project": "ee-probe/calc",
            "roles": {"triager": "stand-triager", "merger": "stand-merger"},
            "crews": {"c_16218cc3": "stand-crew-alpha", "c_beta": "stand-crew-beta"},
        })
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    assert out["ok"] is False
    codes = {(p["code"], p["role"]) for p in out["problems"]}
    assert ("role_too_privileged", "crew:c_16218cc3") in codes
    assert any(code == "role_login_shared" and set(role.split(",")) == {"merger", "crew:c_beta"}
               for code, role in codes)


def test_a_retired_crews_revoked_token_is_a_warning_and_its_login_is_recorded(gw, monkeypatch):
    """T15b: verify records each account's login (for the merger to fall back on);
    once the crew is retired and its token revoked, its 401 is a warning, not a
    problem that keeps the binding red."""
    from kirocrew_ee.issue_radar.backend import crew_store, ee_merger, provider

    logins = gw.tmp / "own-logins.json"
    monkeypatch.setattr(ee_merger, "_past_logins_path", lambda: logins)
    key = provider.parse_repo_url(f"https://{HOST}/ee-probe/calc")
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    beta = crew_store.create_crew("ee-probe", "calc", {"name": "Beta"}, root)["id"]

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/stand-crew-beta/secret", {"value": "glpat-twin-0007"})
        await call("PUT", "/bindings/stand-calc", {
            "forge": "stand", "project": "ee-probe/calc",
            "roles": {"triager": "stand-triager", "merger": "stand-merger"},
            "crews": {"c_16218cc3": "stand-crew-alpha", beta: "stand-crew-beta"},
        })
        first = await call("POST", "/bindings/stand-calc/verify")
        crew_store.retire_crew("ee-probe", "calc", beta, root)
        monkeypatch.delitem(FORGE, "glpat-twin-0007")  # the Owner revokes the token on the forge
        return first, await call("POST", "/bindings/stand-calc/verify")

    first, after = run(flow)
    recorded = json.loads(logins.read_text())["refs"][HOST]  # kept: the reference was not changed
    assert recorded["stand-crew-beta"] == "ee-merger" and recorded["stand-crew-alpha"] == "ee-crew-alpha"
    assert "stand-operator" not in recorded  # a person's login is not the app's
    assert any(p["role"] == f"crew:{beta}" for p in first["problems"])  # shares the merger's login
    assert not [p for p in after["problems"] if p["role"] == f"crew:{beta}"]
    assert [w["code"] for w in after["warnings"] if w.get("role") == f"crew:{beta}" and w.get("retired")] == [
        "credential_rejected"]


def test_a_new_secret_forgets_the_references_recorded_login(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_merger

    logins = gw.tmp / "own-logins.json"
    monkeypatch.setattr(ee_merger, "_past_logins_path", lambda: logins)

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/bindings/stand-calc/verify")
        before = dict(json.loads(logins.read_text())["refs"][HOST])
        await call("POST", "/credentials/stand-crew-alpha/secret", {"value": "glpat-boss-0006"})
        return before, json.loads(logins.read_text())["refs"][HOST]

    before, after = run(flow)
    assert before["stand-crew-alpha"] == "ee-crew-alpha" and "stand-crew-alpha" not in after
    assert after["stand-merger"] == "ee-merger"


def test_every_credential_writer_forgets_the_recorded_login(gw, monkeypatch):
    """T15b security review, Low 2: the vault store and DELETE forget too, so a
    reference re-pointed or re-created under the same name inherits no old login."""
    import kiro_crew.config.paths as paths
    from kirocrew_ee.issue_radar.backend import ee_merger

    data_home = gw.tmp / "kc-home"
    data_home.mkdir()
    monkeypatch.setattr(paths, "config_dir", lambda: data_home)
    forgot: list[str] = []
    monkeypatch.setattr(ee_merger, "forget_ref_login", forgot.append)

    async def flow(call):
        await _setup_stand(call)
        forgot.clear()
        await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-mrg-0008", "vault": "IR_EE_STAND_MERGER"})
        await call("POST", "/credentials/spare/secret", {"value": "glpat-twin-0009"})
        await call("DELETE", "/credentials/spare")
        await call("DELETE", "/credentials/stand-merger", status=409)  # in use: nothing changes

    run(flow)
    assert forgot == ["stand-merger", "spare", "spare"]


def test_a_triage_crew_on_the_triagers_credential_is_not_a_shared_login(gw):
    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc", {
            "forge": "stand", "project": "ee-probe/calc",
            "roles": {"triager": "stand-triager", "merger": "stand-merger"},
            "crews": {"c_16218cc3": "stand-crew-alpha", "c_triage": "stand-triager"},
        })
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    assert out["ok"] is True, out["problems"]


def test_a_crew_and_the_merger_cannot_share_a_reference(gw):
    async def flow(call):
        await _setup_stand(call)
        return await call("PUT", "/bindings/stand-calc", {
            "forge": "stand", "project": "ee-probe/calc", "roles": {"merger": "stand-merger"},
            "crews": {"c_16218cc3": "stand-merger"}}, status=400)

    assert run(flow)["error"] == "config_invalid"


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
@pytest.mark.parametrize("method,path", [
    ("GET", "/setup/check"), ("GET", "/credentials"), ("PUT", "/credentials/x"),
    ("POST", "/credentials/x/secret"), ("DELETE", "/credentials/x"), ("POST", "/credentials/x/verify"),
    ("GET", "/forges"), ("PUT", "/forges/x"), ("GET", "/bindings"), ("PUT", "/bindings/x"),
    ("DELETE", "/bindings/x"), ("POST", "/bindings/x/verify"), ("GET", "/shims"), ("POST", "/shims/install"),
])
def test_only_the_owner_reaches_any_setup_route(gw, caller, method, path):
    async def flow(call):
        return await call(method, path, {"value": "glpat-op-0001"}, caller=caller, status=403)

    out = run(flow)
    assert "owner_only" in (out.get("code"), out.get("error"))
    assert not gw.roles_file.exists() and not ee_creds.secrets_dir().exists()


def test_no_setup_route_is_an_agent_route():
    import kirocrew_ee

    candidate = Path(kirocrew_ee.__file__).resolve().parents[2] / "app" / "issue-radar-ee" / "app.json"
    if not candidate.is_file():
        pytest.skip(f"no app.json at {candidate}")
    agent = set(json.loads(candidate.read_text())["agentRoutes"])
    for method, path, *_ in ee_setup_routes.ROUTES:
        assert f"{method} {path}" not in agent


def test_a_write_needs_a_json_content_type(gw):
    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST}, content_type="text/plain", status=415)
        return await call("POST", "/credentials/x/secret", {"value": "v"}, content_type="application/x-www-form-urlencoded", status=415)

    assert run(flow)["error"] == "json_required"
    assert not gw.roles_file.exists()


def test_credential_rules(gw):
    async def flow(call):
        # No forge yet: a store with credentials and no forge would refuse every crew.
        assert (await call("POST", "/credentials/a/secret", {"value": "glpat-op-0001"}, status=409))["error"] == "forge_required"
        assert not ee_creds.secrets_dir().exists()
        # #18, identities.md "A forge first": the same for a reference and for the vault.
        assert (await call("PUT", "/credentials/a", {"kind": "env", "name": "X"}, status=409))["error"] == "forge_required"
        assert (await call("POST", "/credentials/m/secret", {"value": "glpat-op-0002", "vault": "IR_EE_M"},
                           status=409))["error"] == "forge_required"
        assert not ee_creds.secrets_dir().exists()
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        out = [
            await call("PUT", "/credentials/old", {"kind": "glab-config", "dir": "/x", "host": HOST}, status=400),
            await call("PUT", "/credentials/a", {"kind": "env", "name": "glpat-op-0001"}, status=400),
            await call("PUT", "/credentials/a", {"kind": "file", "path": "/x", "secret_dirs": ["/etc"]}, status=400),
            await call("PUT", "/credentials/a", {"kind": "file", "path": "/etc/passwd"}, status=400),
            await call("PUT", "/credentials/Bad_Ref", {"kind": "env", "name": "X"}, status=400),
            await call("PUT", "/forges/gh", {"kind": "github", "host": "ghe.example"}, status=400),
            await call("PUT", "/forges/other", {"kind": "gitlab", "host": "evil.example"}, status=400),
        ]
        ok = await call("PUT", "/credentials/ci-token", {"kind": "env", "name": "CI_TOKEN"})
        return out, ok

    out, ok = run(flow)
    assert [o["error"] for o in out] == ["credential_kind_refused", "config_invalid", "bad_request",
                                         "config_invalid", "bad_request", "forge_unsupported", "forge_unsupported"]
    assert ok == {"ref": "ci-token", "kind": "env", "name": "CI_TOKEN", "status": "credential_unreadable", "used_by": []}
    assert json.loads(gw.roles_file.read_text())["secret_dirs"] == []


def test_delete_refuses_a_used_reference_and_removes_its_own_file(gw):
    async def flow(call):
        await _setup_stand(call)
        used = await call("DELETE", "/credentials/stand-merger", status=409)
        await call("POST", "/credentials/spare/secret", {"value": "glpat-twin-0007"})
        gone = await call("DELETE", "/credentials/spare")
        missing = await call("DELETE", "/credentials/spare", status=404)
        busy = await call("DELETE", "/bindings/stand-calc", status=409)
        return used, gone, missing, busy

    used, gone, missing, busy = run(flow)
    assert used["error"] == "credential_in_use" and "binding stand-calc: merger" in used["message"]
    assert gone == {"ref": "spare", "deleted": True, "secret_file_removed": True}
    assert not (ee_creds.secrets_dir() / "spare").exists()
    assert missing["error"] == "credential_not_found" and busy["error"] == "binding_in_use"


def test_a_broken_store_is_reported_and_never_overwritten(gw):
    gw.roles_file.parent.mkdir(parents=True)
    gw.roles_file.write_text('{"version": 1, "froges": {}}')

    async def flow(call):
        put = await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST}, status=409)
        check = await call("GET", "/setup/check")
        return put, check

    put, check = run(flow)
    assert put["error"] == "config_invalid"
    assert gw.roles_file.read_text() == '{"version": 1, "froges": {}}'
    assert check["ok"] is False and "froges" in check["roles"]["problem"]
    assert "roles_invalid" in {p["code"] for p in check["problems"]}


def test_setup_check_reports_the_environment(gw, monkeypatch):
    shim_dir = gw.home / ".issue-radar-ee" / "bin"
    shim_dir.mkdir(parents=True)
    fake = types.ModuleType("kirocrew_ee.issue_radar.backend.ee_shim")
    fake.shim_dir = lambda: shim_dir
    fake.status = lambda: {"dir": str(shim_dir), "installed": True, "first_on_path": True,
                           "real": {"glab": "/opt/homebrew/bin/glab", "gh": None, "git": "/usr/bin/git"}}
    fake.real_program = lambda name, _skip: {"glab": "/opt/homebrew/Cellar/glab/2/bin/glab", "git": "/usr/bin/git"}.get(name)
    # #383: a recorded program is kept while it passes; here it counts as gone, so the new one is picked.
    fake.pick_real = lambda name, skip, kept=None: fake.real_program(name, skip)
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    # With the real ee_shim (T4) imported earlier on this worker, `from . import
    # ee_shim` returns the package attribute, so replace that too.
    import kirocrew_ee.issue_radar.backend as backend_pkg

    monkeypatch.setattr(backend_pkg, "ee_shim", fake, raising=False)
    shell = gw.tmp / "fake-shell"
    shell.write_text(f"#!/bin/sh\necho {shim_dir}/git\necho /opt/homebrew/bin/glab\n")
    os.chmod(shell, 0o755)
    monkeypatch.setenv("SHELL", str(shell))
    monkeypatch.setattr(ee_setup_routes, "_agent_routes", lambda: False)
    monkeypatch.setattr(ee_setup_routes, "_git_version", lambda _git: "2.39.5")

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        return await call("GET", "/setup/check")

    out = run(flow)
    codes = {p["code"] for p in out["problems"]}
    # T20: no app agent routes is no longer a problem by itself; crews use ee-crew,
    # whose inbox loop is not running in this test.
    assert out["core"]["agent_routes"] is False and out["core"]["crew_channel"] == "ee-crew"
    assert "agent_routes_missing" not in codes and "crew_channel_missing" in codes
    assert "automation_missing" in codes and out["roles"]["forges"]["stand"]["automation"] is False
    assert out["tools"]["glab"] == "/opt/homebrew/bin/glab"
    assert out["tools"]["resolved_now"]["glab"] == "/opt/homebrew/Cellar/glab/2/bin/glab" and "shims_stale" in codes
    assert out["shims"]["login_shell"]["found"]["glab"] == "/opt/homebrew/bin/glab"
    assert out["shims"]["login_shell"]["shims_first"] is False and "shims_not_first_in_login_shell" in codes
    msg = next(p["message"] for p in out["problems"] if p["code"] == "shims_not_first_in_login_shell")
    # The real shim directory and the login profile, not the gateway's .env (the core appends .env PATH).
    assert str(out["shims"]["dir"]) in msg and ".env" not in msg
    assert out["ok"] is False


def test_a_refused_role_is_reported_not_run_as_the_owner(gw):
    async def flow(call):
        await _setup_stand(call)
        # The crew's secret file loses its 0600 mode: the crew is refused.
        os.chmod(ee_creds.secrets_dir() / "stand-crew-alpha", 0o644)
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    crew = next(e for e in out["roles"] if e["role"] == "crew:c_16218cc3")
    assert crew["error"] == "credential_mode" and "login" not in crew
    assert not any(role.startswith("crew:") for role, _path in gw.calls)


def test_a_store_migrated_from_identities_json_stays_editable(gw, tmp_path):
    # Old setups kept an `assistant` role, often on the operator's own glab directory.
    owner_dir, auto_dir = tmp_path / "glab-owner", tmp_path / "glab-auto"
    doc = identity.roles_from_identities(
        {HOST: {"operator": str(owner_dir), "assistant": str(owner_dir), "automation": str(auto_dir),
                "crew:c_1": str(auto_dir)}})
    ee_creds.save_roles(doc, gw.roles_file)
    before = gw.roles_file.read_text()

    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("POST", "/credentials/gh-crew/secret", {"value": "ghp_x"})
        # A change may not add a new problem, though.
        bad = await call("PUT", "/forges/gh", {"kind": "github", "roles": {"operator": "gh-crew", "automation": "gh-crew"}}, status=400)
        return bad, await call("GET", "/setup/check")

    bad, check = run(flow)
    assert bad["error"] == "config_invalid" and "operator's and also used by automation" in bad["message"]
    roles = json.loads(gw.roles_file.read_text())
    assert "gh" in roles["forges"] and "assistant" in json.dumps(roles) and before != gw.roles_file.read_text()
    assert "roles_policy" in {p["code"] for p in check["problems"]}


def test_verify_never_sends_a_secret_to_a_host_it_does_not_belong_to(gw, monkeypatch):
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, "other.test"}))

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": "other.test"})
        await call("POST", "/credentials/app-key/secret", {"value": "-----BEGIN KEY-----\nabc\n-----END KEY-----\n"})
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("PUT", "/credentials/gh-app", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                  "private_key": "app-key"})
        # The setup above reads its accounts' logins on their own host (a binding
        # saved with humans checks them against the app's accounts); the two
        # verifies below must send nothing at all.
        del sent[:]
        return [
            await call("POST", "/credentials/stand-crew-alpha/verify", {"forge": "other"}, status=400),
            await call("POST", "/credentials/app-key/verify", {"forge": "stand"}, status=400),
        ]

    sent: list[str] = []
    monkeypatch.setattr(ee_setup_routes, "_http_get", lambda url, headers: sent.append(url) or (200, {}, b"{}"))
    out = run(flow)
    assert [o["error"] for o in out] == ["credential_not_for_forge", "credential_not_for_forge"]
    assert sent == []


def test_one_crew_in_two_bindings_on_a_host_is_refused(gw):
    async def flow(call):
        await _setup_stand(call)
        return await call("PUT", "/bindings/stand-calc2", {
            "forge": "stand", "project": "ee-probe/calc2", "crews": {"c_16218cc3": "stand-crew-alpha"}}, status=400)

    out = run(flow)
    assert out["error"] == "config_invalid" and "mapped in bindings" in out["message"]
    assert (HOST, "ee-probe", "calc2") not in gw.connected


def test_an_unset_step_role_is_a_warning_and_a_pasted_token_is_trimmed(gw):
    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await call("POST", "/credentials/op/secret", {"value": "  glpat-op-0001 \n"})
        await call("POST", "/credentials/crew/secret", {"value": "glpat-crew-0003"})
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "op"}})
        await call("PUT", "/bindings/b", {"forge": "stand", "project": "ee-probe/calc", "crews": {"c_1": "crew"}})
        return await call("POST", "/bindings/b/verify")

    out = run(flow)
    assert out["ok"] is True, out["problems"]
    assert {(w["code"], w["role"]) for w in out["warnings"]} >= {
        ("merger_not_on_gateway", "merger"), ("credential_not_found", "triager"), ("owner_login", "automation")}
    assert next(e for e in out["roles"] if e["role"] == "operator")["login"] == "ee-operator"


def test_an_unnamed_merger_is_no_account_a_crew_can_share(gw, monkeypatch):
    """#568: a merger nobody named does not act as automation, so a crew on another token of
    the automation account shares no login with a merger."""
    monkeypatch.setitem(FORGE, "glpat-auto2-0008", ("ee-automation", 2, 30))  # a second token of automation

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/stand-auto2/secret", {"value": "glpat-auto2-0008"})
        await call("PUT", "/bindings/stand-calc", {
            "forge": "stand", "project": "ee-probe/calc", "crews": {"c_16218cc3": "stand-auto2"}})
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    shared = {p["role"] for p in out["problems"] if p["code"] == "role_login_shared"}
    assert not any("merger" in r.split(",") for r in shared)
    assert ("merger_not_on_gateway", "merger") in {(w["code"], w["role"]) for w in out["warnings"]}


def test_a_redmine_key_reference_counts_as_used(gw, tmp_path, monkeypatch):
    trackers = tmp_path / "trackers.json"
    trackers.write_text(json.dumps({f"{HOST}/ee-probe/calc": {
        "kind": "redmine", "url": "http://rm.test", "project": "shop", "keys": {"automation": "rm-key"}}}))
    monkeypatch.setenv("IR_EE_TRACKERS", str(trackers))

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await call("POST", "/credentials/rm-key/secret", {"value": "redmine-key-value"})
        listed = await call("GET", "/credentials")
        return listed, await call("DELETE", "/credentials/rm-key", status=409)

    listed, deleted = run(flow)
    assert listed["credentials"][0]["used_by"] == [f"redmine {HOST}/ee-probe/calc: automation"]
    assert deleted["error"] == "credential_in_use"
    assert (ee_creds.secrets_dir() / "rm-key").exists()


def test_typed_secret_files_follow_their_reference(gw):
    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        # Kind change: the typed secret file goes.
        await call("POST", "/credentials/a/secret", {"value": "glpat-op-0001"})
        await call("PUT", "/credentials/a", {"kind": "env", "name": "CI_TOKEN"})
        gone = not (ee_creds.secrets_dir() / "a").exists()
        # A file another reference names stays when its own reference is deleted.
        await call("POST", "/credentials/b/secret", {"value": "glpat-auto-0002"})
        await call("PUT", "/credentials/c", {"kind": "file", "path": str(ee_creds.secrets_dir() / "b")})
        out = await call("DELETE", "/credentials/b")
        return gone, out

    gone, out = run(flow)
    assert gone is True
    assert out["secret_file_removed"] is False and (ee_creds.secrets_dir() / "b").exists()


def test_a_failed_save_leaves_no_new_secret_file(gw, monkeypatch):
    ee_creds.save_roles({"forges": {"stand": {"kind": "gitlab", "host": HOST, "roles": {}}}})

    def full_disk(*_a, **_kw):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ee_creds, "save_roles", full_disk)
    with pytest.raises(OSError):
        ee_setup_routes.store_secret("new-ref", {"value": "glpat-op-0001"})
    assert not (ee_creds.secrets_dir() / "new-ref").exists()


def test_cloud_and_core_variables_are_not_forge_credentials(gw):
    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        return [await call("PUT", "/credentials/x", {"kind": "env", "name": n}, status=400)
                for n in ("AWS_SECRET_ACCESS_KEY", "KIROCREW_INTERNAL_SECRET", "MY_SESSION_TOKEN")]

    assert {o["error"] for o in run(flow)} == {"config_invalid"}


class _Prerequisite:
    """The core's KiroPrerequisiteService as far as /setup/check reads it."""

    def __init__(self, ready: bool) -> None:
        self.ready = ready

    async def session_ready(self) -> bool:
        return self.ready


@pytest.mark.parametrize(("found", "forge", "hosts", "want"), [
    ({"git"}, None, {HOST}, {"glab_missing"}),  # an empty gateway: dashboard.gitlab_hosts names a GitLab
    ({"git"}, None, set(), set()),  # nothing says which code host yet
    ({"git"}, "gitlab", {HOST}, {"glab_missing"}),
    ({"git", "glab"}, "github", {HOST}, {"gh_missing"}),
    ({"git", "glab", "gh"}, "github", {HOST}, set()),
    ({"git", "gh"}, "github", {HOST}, set()),  # review of !278: listed GitLab hosts, a GitHub-only gateway
    (set(), None, set(), {"git_missing"}),
])
def test_setup_check_names_a_missing_code_host_program(gw, monkeypatch, found, forge, hosts, want):
    """#233 item 1: like git_missing, the program the gateway's code hosts need."""
    monkeypatch.setattr(ee_setup_routes, "_shim_module", lambda: None)
    monkeypatch.setattr(ee_setup_routes, "shim_status", lambda: {"available": False})
    monkeypatch.setattr(ee_setup_routes.shutil, "which", lambda t: f"/usr/bin/{t}" if t in found else None)
    monkeypatch.setattr(ee_setup_routes, "_git_version", lambda _git: "2.39.5")
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset(hosts))

    async def flow(call):
        if forge == "gitlab":
            await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        elif forge == "github":
            await call("PUT", "/forges/gh", {"kind": "github", "host": "github.com"})
        return await call("GET", "/setup/check")

    out = run(flow)
    codes = {p["code"] for p in out["problems"]} & {"git_missing", "glab_missing", "gh_missing"}
    assert codes == want, out["problems"]
    for p in out["problems"]:
        if p["code"] in ("glab_missing", "gh_missing"):
            assert "restart the gateway" in p["message"] and "install " in p["message"]


def test_setup_check_is_not_green_while_no_crew_can_run(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_setup_routes

    monkeypatch.setattr(ee_setup_routes, "_kas_lacks_sign_in", lambda: False)  # #785: its own test below

    async def unbound(call):
        return await call("GET", "/setup/check")

    async def bound(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": "ee-probe/calc"})
        return await call("GET", "/setup/check")

    def codes(out):
        return {p["code"] for p in out["problems"]}

    # Nothing bound, engine not signed in: both reported, never ok.
    out = run(unbound, app_extra={"kiro_prerequisite_service": _Prerequisite(False)})
    assert {"no_binding", "agent_not_ready"} <= codes(out) and out["ok"] is False
    assert out["core"]["agent_ready"] is False
    # A binding and a signed-in engine clear both.
    out = run(bound, app_extra={"kiro_prerequisite_service": _Prerequisite(True)})
    assert not {"no_binding", "agent_not_ready"} & codes(out)
    assert out["core"]["agent_ready"] is True
    # A gateway without the service: readiness is not checked, not guessed.
    out = run(unbound)
    assert "agent_not_ready" not in codes(out) and out["core"]["agent_ready"] is None


def test_setup_check_is_not_green_while_every_kas_chat_is_refused_for_a_sign_in(gw, monkeypatch):
    """#785: the core's readiness said yes and `carrier check` said all green on a moved
    gateway whose every crew turn ended with SignInRequiredError: KAS took Kiro Crew's own
    engine and nothing signed it in. The check asks the core the dashboard's question too."""
    from kirocrew_ee.issue_radar.backend import ee_setup_routes

    async def bound(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": "ee-probe/calc"})
        return await call("GET", "/setup/check")

    ready = {"kiro_prerequisite_service": _Prerequisite(True)}
    monkeypatch.setattr(ee_setup_routes, "_kas_lacks_sign_in", lambda: True)
    out = run(bound, app_extra=ready)
    problem = next(p for p in out["problems"] if p["code"] == "agent_not_ready")
    assert "not signed in" in problem["message"] and "carrier kiro-key" in problem["message"]
    assert out["ok"] is False and out["core"]["agent_ready"] is False
    monkeypatch.setattr(ee_setup_routes, "_kas_lacks_sign_in", lambda: False)
    out = run(bound, app_extra=ready)
    assert "agent_not_ready" not in {p["code"] for p in out["problems"]} and out["core"]["agent_ready"] is True


def test_the_kas_sign_in_question_is_the_cores_and_only_for_kas(monkeypatch):
    """#785: KAS as the main harness and the core's own answer; another harness, or a core
    that cannot answer, is not checked."""
    from kiro_crew.agent_sdk import kas_bundle
    from kiro_crew.config.loader import KiroCrewConfig

    from kirocrew_ee.issue_radar.backend import ee_setup_routes

    class _Cfg:
        def __init__(self, backend):
            self.agent = type("A", (), {"acp_backend": backend})()

    asked = []
    monkeypatch.setattr(kas_bundle, "bundle_route_lacks_sign_in", lambda pin="": asked.append(pin) or True)
    monkeypatch.setattr(KiroCrewConfig, "load", classmethod(lambda cls, *a, **k: _Cfg("kas")))
    assert ee_setup_routes._kas_lacks_sign_in() is True and asked == [""]
    monkeypatch.setattr(KiroCrewConfig, "load", classmethod(lambda cls, *a, **k: _Cfg("kiro")))
    assert ee_setup_routes._kas_lacks_sign_in() is False and asked == [""]

    def broken(pin=""):
        raise RuntimeError("no answer")

    monkeypatch.setattr(KiroCrewConfig, "load", classmethod(lambda cls, *a, **k: _Cfg("kas")))
    monkeypatch.setattr(kas_bundle, "bundle_route_lacks_sign_in", broken)
    assert ee_setup_routes._kas_lacks_sign_in() is False


def test_setup_check_says_whether_the_factory_is_in_each_repository(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_gateway, ee_needs_you, ee_repo_state

    async def bound(call):
        await _setup_stand(call)
        return await call("GET", "/setup/check")

    def notes(out):
        return [x for x in (*out["problems"], *out["warnings"]) if x["code"].startswith("factory_")]

    # No step of the repository runs here: this gateway has not read its factory, and the check says so.
    out = run(bound)
    assert out["factory"] == [{"binding": "stand-calc", "state": "unknown", "read_here": False, "config": None,
                               "merger_file": None, "missing": [], "unreadable": [], "merger_step": None, "steps": [],
                               "stopped_by": [], "merger_here": False}]
    # #568: a new repository starts with merging and triage off, so this gateway serves none yet
    # and the line is the normal state of such a gateway (`as_expected`), not a warning.
    assert notes(out) == []
    (said,) = [w for e in out["as_expected"] for w in e["lines"] if w["code"].startswith("factory_")]
    assert said["code"] == "factory_not_read_here"
    assert said["detail"] == ("ee-probe/calc: Not read here: no step of this repository runs on this gateway, so it "
                              "has not read the repository's factory. It has no triager or merger step in this "
                              "gateway's config. If another gateway runs this repository's steps, look there.")
    # A step that runs here and has not run yet.
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"stand-calc": {"merger": {"kind": "builtin"}}})
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: True)
    out = run(bound)
    assert out["factory"][0]["read_here"] is True and notes(out) == []  # for a moment after every connect: no warning
    # Its run found neither file: said with where the factory comes from. A warning: `ok` is about this install.
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _bid: {"config": "absent", "merger": "absent"})
    out = run(bound)
    (said,) = notes(out)
    assert said in out["warnings"] and said["code"] == "factory_not_installed"
    assert said["detail"] == ("ee-probe/calc: The factory is not installed in this repository: factory.yml and "
                              "factory/factory-merger.py were not on the default branch when a step last read it; the Carrier factory "
                              'installer puts it there (its README.md, "Use it").')
    assert out["factory"][0]["missing"] == ["factory.yml", "factory/factory-merger.py"]
    assert "factory_not_installed" not in {p["code"] for p in out["problems"]}
    # Both files there: nothing is said of the files.
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _bid: {"config": "ok", "merger": "ok"})
    out = run(bound)
    assert out["factory"][0]["state"] == "installed" and notes(out) == []
    # #708: but Merges here is on and the built-in merger is the step, so nothing merges: the check says so.
    (gap,) = [w for w in out["warnings"] if w["code"] == "merger_step_missing"]
    assert gap["binding"] == "stand-calc" and gap["detail"].startswith("ee-probe/calc: Merges here is on and the factory")


def test_a_group_access_token_bot_verifies_like_a_member(gw, monkeypatch):
    # T10b: a group access token signs in as a bot user (group_<id>_bot_…, display
    # name = the token's name) whose level comes from the group membership.
    bot = "glpat-gbot-0009"
    monkeypatch.setitem(FORGE, bot, ("group_7_bot_ab12", 9, 30))
    monkeypatch.setitem(BOTS, bot, ("group_7_bot_ab12", "ee-crew-alpha"))
    monkeypatch.setattr(sys.modules[__name__], "SECRETS", (*SECRETS, bot))

    async def flow(call):
        await _setup_stand(call, crew_token=bot)
        who = await call("POST", "/credentials/stand-crew-alpha/verify", {"forge": "stand"})
        return who, await call("POST", "/bindings/stand-calc/verify")

    who, verify = run(flow)
    assert (who["login"], who["name"], who["kind"]) == ("group_7_bot_ab12", "ee-crew-alpha", "group-token")
    assert verify["ok"] is True, verify["problems"]
    crew = next(e for e in verify["roles"] if e["role"] == "crew:c_16218cc3")
    assert (crew["login"], crew["name"], crew["access_level"]) == ("group_7_bot_ab12", "ee-crew-alpha", 30)


def test_token_expiry_is_checked_on_every_role(gw, monkeypatch):
    # T10b: GET /setup/check and binding verify warn 14 days ahead and fail on an
    # expired or refused token; a GitHub App's token renews itself (no forge call).
    dead = "glpat-dead-0010"
    monkeypatch.setattr(sys.modules[__name__], "SECRETS", (*SECRETS, dead))
    monkeypatch.setitem(EXPIRES, "glpat-crew-0003", "2026-11-15")  # 7 days after NOW
    monkeypatch.setitem(EXPIRES, "glpat-trg-0004", "2026-11-01")
    monkeypatch.setitem(EXPIRES, "glpat-auto-0002", None)  # no expiry

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/app-key/secret", {"value": "-----BEGIN KEY-----\nabc\n-----END KEY-----\n"})
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("PUT", "/credentials/gh-app", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                  "private_key": "app-key"})
        await call("PUT", "/forges/gh", {"kind": "github", "roles": {"automation": "gh-app"}})
        await call("POST", "/credentials/stand-dead/secret", {"value": dead})
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {
            "operator": "stand-operator", "automation": "stand-automation", "merger": "stand-dead"}})
        return await call("GET", "/setup/check"), await call("POST", "/bindings/stand-calc/verify")

    check, verify = run(flow)
    rows = {r["ref"]: r for r in check["roles"]["tokens"]}
    assert {ref: r["state"] for ref, r in rows.items()} == {
        "stand-operator": "ok", "stand-automation": "unknown", "stand-crew-alpha": "expiring",
        "stand-triager": "expired", "stand-merger": "ok", "stand-dead": "rejected", "gh-app": "renews"}
    assert rows["stand-crew-alpha"]["days_left"] == 7 and rows["stand-crew-alpha"]["expires_at"] == "2026-11-15"
    assert rows["stand-triager"]["used_by"] == ["binding stand-calc: triager"]
    warn = [w for w in check["warnings"] if w["code"] == "token_expiring"]
    assert len(warn) == 1 and "stand-crew-alpha" in warn[0]["message"] and "7 days left" in warn[0]["message"]
    codes = [(p["code"], p["message"].split(" ")[0]) for p in check["problems"]
             if p["code"] in ("token_expired", "credential_rejected")]
    assert sorted(codes) == [("credential_rejected", "stand-dead"), ("token_expired", "stand-triager")]
    assert check["ok"] is False

    crew = next(e for e in verify["roles"] if e["role"] == "crew:c_16218cc3")
    assert crew["expires_at"] == "2026-11-15"
    assert ("token_expiring", "crew:c_16218cc3") in {(w["code"], w["role"]) for w in verify["warnings"]}
    assert ("token_expired", "triager") in {(p["code"], p["role"]) for p in verify["problems"]}


def test_setup_check_reuses_token_expiries_until_fresh_stale_or_changed(gw, monkeypatch):
    # T10b security review (Low 2): GET /setup/check must not send every role token
    # to the forge on each call. An expiry is reused for an hour, read again on
    # ?fresh=1 ("Check again"), after the hour, and at once for a changed token.
    reads: list[str] = []
    real = ee_setup_routes._http_get

    def http_get(url, headers):
        if url.endswith("/personal_access_tokens/self"):
            reads.append(headers.get("PRIVATE-TOKEN", ""))
        return real(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    clock = [NOW]
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: clock[0])
    monkeypatch.setitem(EXPIRES, "glpat-twin-0007", "2026-11-12")

    async def flow(call):
        await _setup_stand(call)
        out = {}
        await call("GET", "/setup/check")
        out["first"] = len(reads)
        await call("GET", "/setup/check")
        out["cached"] = len(reads)
        await call("GET", "/setup/check?fresh=1")
        out["fresh"] = len(reads)
        clock[0] += ee_setup_routes.EXPIRY_CACHE_SECS + 1
        await call("GET", "/setup/check")
        out["stale"] = len(reads)
        await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-twin-0007"})
        out["check"] = await call("GET", "/setup/check")
        out["changed"] = len(reads)
        return out

    out = run(flow)
    assert out["first"] == 5  # operator, automation, triager, merger, crew
    assert out["cached"] == 5
    assert out["fresh"] == 10
    assert out["stale"] == 15
    assert out["changed"] == 16 and reads[-1] == "glpat-twin-0007"
    row = next(r for r in out["check"]["roles"]["tokens"] if r["ref"] == "stand-merger")
    assert (row["state"], row["expires_at"]) == ("expiring", "2026-11-12")
    # Days left follow the clock, not the time of the read.
    assert row["days_left"] == 3  # 4 days after NOW, read an hour later


def test_binding_verify_checks_a_role_token_may_go_to_the_forge_before_its_expiry(gw, monkeypatch):
    # T10b security review (Low 1): verify's expiry lookup makes the same
    # _check_sendable refusal as setup_check and credential verify; a refused
    # token is not sent for its expiry.
    seen: list[tuple[str, str]] = []
    real = ee_setup_routes._check_sendable

    def check_sendable(ref, roles, host):
        seen.append((ref, host))
        if ref == "stand-triager":
            raise ee_setup_routes.SetupError(400, "credential_not_for_forge", "test")
        return real(ref, roles, host)

    monkeypatch.setattr(ee_setup_routes, "_check_sendable", check_sendable)
    reads: list[str] = []
    real_get = ee_setup_routes._http_get

    def http_get(url, headers):
        if url.endswith("/personal_access_tokens/self"):
            reads.append(headers.get("PRIVATE-TOKEN", ""))
        return real_get(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call)
        reads.clear()
        seen.clear()
        return await call("POST", "/bindings/stand-calc/verify")

    verify = run(flow)
    assert {ref for ref, _host in seen} >= {"stand-operator", "stand-automation", "stand-triager",
                                           "stand-merger", "stand-crew-alpha"}
    assert all(host == HOST for _ref, host in seen)
    # The refused token reaches the forge neither for its facts nor for its expiry.
    assert "glpat-trg-0004" not in reads and "glpat-mrg-0005" in reads
    assert not [path for role, path in gw.calls if role == "triager"]
    triager = next(e for e in verify["roles"] if e["role"] == "triager")
    assert triager["error"] == "credential_not_for_forge" and "expires_at" not in triager
    assert ("credential_not_for_forge", "triager") in {(p["code"], p["role"]) for p in verify["problems"]}


def test_an_unread_expiry_is_tried_again_after_five_minutes(gw, monkeypatch):
    # Review of the cache: a forge that did not answer once is asked again soon,
    # not after the full hour.
    fail = [True]
    reads: list[str] = []
    real = ee_setup_routes._http_get

    def http_get(url, headers):
        if url.endswith("/personal_access_tokens/self") and headers.get("PRIVATE-TOKEN") == "glpat-trg-0004":
            reads.append("trg")
            if fail[0]:
                raise urllib.error.HTTPError(url, 503, "Unavailable", {}, None)
        return real(url, headers)

    import urllib.error

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    clock = [NOW]
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: clock[0])

    async def flow(call):
        await _setup_stand(call)
        states = [next(r for r in (await call("GET", "/setup/check"))["roles"]["tokens"] if r["ref"] == "stand-triager")["state"]]
        fail[0] = False
        clock[0] += 60
        states.append(next(r for r in (await call("GET", "/setup/check"))["roles"]["tokens"] if r["ref"] == "stand-triager")["state"])
        clock[0] += ee_setup_routes.EXPIRY_RETRY_SECS
        states.append(next(r for r in (await call("GET", "/setup/check"))["roles"]["tokens"] if r["ref"] == "stand-triager")["state"])
        return states

    assert run(flow) == ["unknown", "unknown", "ok"]
    assert reads == ["trg", "trg"]


@pytest.mark.parametrize(("value", "state", "days"), [
    ("2026-11-22", "ok", 14), ("2026-11-21", "expiring", 13), ("2026-11-08", "expired", 0),
    ("2026-11-09 12:00:00 UTC", "expiring", 1), ("2026-11-09T00:00:00+00:00", "expiring", 1),
    ("2026-11-09 12:00:00 +0200", "expiring", 1),
    (None, "unknown", None), ("soon", "unknown", None),
])
def test_expiry_state(gw, value, state, days):
    assert ee_setup_routes.expiry_state(value) == (state, days)


def test_a_refused_token_is_named_as_such_and_an_unread_expiry_as_unknown(gw, monkeypatch):
    # T10b review: an expired or revoked token answers 401 on every call, so verify
    # says credential_rejected (with the renew fix), not "unverified"; an expiry
    # the forge does not answer shows as unknown with its reason.
    dead = "glpat-dead-0011"
    monkeypatch.setattr(sys.modules[__name__], "SECRETS", (*SECRETS, dead))
    real = ee_setup_routes._http_get

    def http_get(url, headers):
        if url.endswith("/personal_access_tokens/self") and headers.get("PRIVATE-TOKEN") == "glpat-trg-0004":
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return real(url, headers)

    import urllib.error

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call, crew_token=dead)
        return await call("GET", "/setup/check"), await call("POST", "/bindings/stand-calc/verify")

    check, verify = run(flow)
    crew = next(e for e in verify["roles"] if e["role"] == "crew:c_16218cc3")
    assert crew["error"] == "credential_rejected"
    assert ("credential_rejected", "crew:c_16218cc3") in {(p["code"], p["role"]) for p in verify["problems"]}
    rows = {r["ref"]: r for r in check["roles"]["tokens"]}
    assert rows["stand-crew-alpha"]["state"] == "rejected"
    assert (rows["stand-triager"]["state"], rows["stand-triager"]["reason"]) == ("unknown", "forge_error")


def _rsa_pem() -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                             serialization.NoEncryption()).decode()


@pytest.mark.parametrize(("status", "code"), [(404, "app_not_installed"), (401, "app_refused")])
def test_a_github_app_failure_names_its_cause(gw, monkeypatch, status, code):
    # T10b: a newcomer's App mistakes get their own codes (and fixes on the page):
    # a wrong installation ID (404), an App ID and key that do not belong together (401).
    monkeypatch.setattr(ee_creds, "_http_post", lambda url, headers: (status, b'{"message": "no"}'))

    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("POST", "/credentials/gh-merger-key/secret", {"value": _rsa_pem()})
        await call("PUT", "/credentials/gh-merger", {"kind": "github-app", "app_id": 12, "installation_id": 34,
                                                     "private_key": "gh-merger-key"})
        return await call("POST", "/credentials/gh-merger/verify", {"forge": "gh"}, status=400)

    out = run(flow)
    assert out["error"] == code and "HTTP" in out["message"]


def test_a_bad_app_key_is_named_as_such(gw):
    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("POST", "/credentials/gh-k/secret", {"value": "-----BEGIN KEY-----\nabc\n-----END KEY-----\n"})
        await call("PUT", "/credentials/gh-app", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                  "private_key": "gh-k"})
        return await call("POST", "/credentials/gh-app/verify", {"forge": "gh"}, status=400)

    assert run(flow)["error"] == "app_key_invalid"


def test_verify_warns_about_a_maintainer_operator_and_names_an_invisible_repo(gw, monkeypatch):
    # T10b: the operator token on this machine with Maintainer or more is a warning;
    # a token that cannot see the project (404) is repo_not_visible, not "unverified".
    real = gitlab_client._glab_api

    def glab_api(path, *, host, **kw):
        if identity.current_role() == identity.crew_role("c_16218cc3") and path.startswith("projects/"):
            raise ProviderCliError("glab api failed: HTTP 404 Not Found")
        return real(path, host=host, **kw)

    async def flow(call):
        await _setup_stand(call)
        monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    assert ("operator_privileged", "operator") in {(w["code"], w["role"]) for w in out["warnings"]}
    assert ("repo_not_visible", "crew:c_16218cc3") in {(p["code"], p["role"]) for p in out["problems"]}


def test_setup_check_says_when_github_apps_cannot_sign(gw, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_can_sign_app_jwt", lambda: False)

    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        before = await call("GET", "/setup/check")  # tokens only: Apps need not sign
        await call("POST", "/credentials/gh-k/secret", {"value": _rsa_pem()})
        await call("PUT", "/credentials/gh-app", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                  "private_key": "gh-k"})
        return before, await call("GET", "/setup/check")

    before, after = run(flow)
    assert "github_app_unsupported" not in {p["code"] for p in before["problems"]}
    assert "github_app_unsupported" in {p["code"] for p in after["problems"]}


def test_setup_check_warns_about_a_crew_readable_merger_secret_without_failing(gw):
    async def flow(call):
        await _setup_stand(call)
        before = await call("GET", "/setup/check")
        await call("PUT", "/credentials/stand-merger", {"kind": "crew-vault", "name": "IR_EE_MERGER_TOKEN"})
        after = await call("GET", "/setup/check")
        return before, after

    before, after = run(flow)
    assert [w["code"] for w in before["warnings"] if w["code"].startswith("merger_")] == ["merger_secret_crew_readable"]
    assert not any(p["code"] == "merger_secret_crew_readable" for p in before["problems"])
    assert not [w for w in after["warnings"] if w["code"] == "merger_secret_crew_readable"]


def test_verify_of_a_binding_without_a_merger_warns_and_passes(gw):
    """No merger named (none set up yet): the merger role
    falls back to automation, which cannot merge. That is the safe state, so it is
    a warning, not merger_cannot_merge."""
    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc", {
            "forge": "stand", "project": "ee-probe/calc",
            "roles": {"triager": "stand-triager"},
            "crews": {"c_16218cc3": "stand-crew-alpha"},
        })
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    assert out["ok"] is True, out["problems"]
    assert ("merger_not_on_gateway", "merger") in {(w["code"], w["role"]) for w in out["warnings"]}


def test_crew_channel_follows_the_core(monkeypatch):
    """T20: app_request with app agent routes; ee-crew without, which needs the shims
    and the gateway's inbox loop. No core patch is asked for in either case."""
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox

    assert ee_setup_routes._crew_channel(True, False) == ("app_request", None)
    # Shims missing: their own problem (shims_not_installed) says it, once.
    assert ee_setup_routes._crew_channel(False, False) == ("ee-crew", None)
    monkeypatch.setattr(ee_crew_inbox, "running", lambda: False)
    assert "inbox" in ee_setup_routes._crew_channel(False, True)[1]
    monkeypatch.setattr(ee_crew_inbox, "running", lambda: True)
    assert ee_setup_routes._crew_channel(False, True) == ("ee-crew", None)


def test_install_kind_names_a_desktop_core(monkeypatch, tmp_path):
    prefix = tmp_path / "KiroCrew.app" / "Contents" / "Resources" / "backend-dist" / "kirocrew-backend"
    prefix.mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(prefix))
    assert ee_setup_routes._install_kind() == "desktop"


@pytest.mark.parametrize("install,agent_routes,patch,mode", [
    ("desktop", False, "not-patchable", "desktop"),
    ("desktop", True, "not-patchable", "desktop"),  # a desktop app is never the patched mode
    ("managed-venv", True, "applied", "cli-patched"),
    ("managed-venv", False, "absent", "cli"),
    ("pipx", True, "not-needed", "agent-routes"),
    # A half-patched core may already know agentRoutes: it is never "agent-routes".
    ("managed-venv", True, "mixed", "cli-mixed"),
    ("managed-venv", False, "mixed", "cli-mixed"),
    ("other", True, "unknown", "unknown"),
    ("pipx", False, "absent", "cli"),
    ("other", False, "other-core", "cli"),
    ("managed-venv", False, "not-needed", "cli"),
    ("other", True, "source", "source"),
    ("other", False, "source", "source"),
    # Restart pending: the files on disk and the running code disagree.
    ("managed-venv", False, "applied", "restart-pending"),
    ("managed-venv", True, "absent", "restart-pending"),
])
def test_setup_check_names_the_mode(install, agent_routes, patch, mode):
    assert ee_setup_routes._mode(install, agent_routes, patch) == mode
    assert ee_setup_routes.MODES[mode]
    folder = "knows a crew by its folder"
    assert (folder in ee_setup_routes.MODES[mode]) == (mode in ("desktop", "cli"))


def test_a_half_patched_core_reads_mixed_and_is_a_problem(gw, monkeypatch, tmp_path):
    """A core whose patched files are part stock, part other (an interrupted apply):
    core_patch ``mixed``, mode ``cli-mixed`` and the core_patch_mixed problem."""
    import hashlib

    import kiro_crew

    site = Path(kiro_crew.__file__).resolve().parents[1]
    stock = "kiro_crew/__init__.py"
    changed = "kiro_crew/apps/manifest.py"
    sha = lambda rel: hashlib.sha256((site / rel).read_bytes()).hexdigest()  # noqa: E731
    pdir = tmp_path / "app" / "core-patches" / "kc9.9.9"
    pdir.mkdir(parents=True)
    (pdir / "manifest.json").write_text(json.dumps({"files": {
        stock: {"before": sha(stock), "after": "0" * 64},           # still stock
        changed: {"before": "1" * 64, "after": "2" * 64},           # neither: half way
    }}))
    monkeypatch.setattr(ee_setup_routes, "_app_dir", lambda: tmp_path / "app")
    monkeypatch.setattr(ee_setup_routes, "_install_kind", lambda: "managed-venv")
    monkeypatch.setattr(ee_setup_routes, "_core_from_source", lambda: False)  # test cores are editable
    assert ee_setup_routes._core_patch("9.9.9", True) == "mixed"

    monkeypatch.setattr(ee_setup_routes, "_core_version", lambda: "9.9.9")
    monkeypatch.setattr(ee_setup_routes, "_agent_routes", lambda: True)

    async def flow(call):
        return await call("GET", "/setup/check")

    out = run(flow)
    assert out["core"]["core_patch"] == "mixed" and out["core"]["mode"] == "cli-mixed"
    codes = {p["code"] for p in out["problems"]}
    assert "core_patch_mixed" in codes and out["ok"] is False


@pytest.mark.parametrize("patch,code", [("unknown", "core_patch_unknown"), ("applied", "core_restart_pending")])
def test_mode_problems_reach_the_check(gw, monkeypatch, patch, code):
    monkeypatch.setattr(ee_setup_routes, "_core_patch", lambda _v, _a: patch)
    monkeypatch.setattr(ee_setup_routes, "_install_kind", lambda: "managed-venv")
    monkeypatch.setattr(ee_setup_routes, "_agent_routes", lambda: False)

    async def flow(call):
        return await call("GET", "/setup/check")

    out = run(flow)
    assert code in {p["code"] for p in out["problems"]} and out["ok"] is False


def test_desktop_with_agent_routes_does_not_claim_folder_identity(gw, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_install_kind", lambda: "desktop")
    monkeypatch.setattr(ee_setup_routes, "_agent_routes", lambda: True)

    async def flow(call):
        return await call("GET", "/setup/check")

    out = run(flow)
    assert out["core"]["mode"] == "desktop" and "by its folder" not in out["core"]["mode_note"]
    assert "app_request" in out["core"]["mode_note"]


def test_a_typed_merger_secret_goes_into_the_vault_and_its_old_file_goes(gw, monkeypatch):
    """T18c: the setup page sends the merger's token with ``vault``; it lands in
    Kiro Crew's vault (hidden from the sandbox), never in a crew-readable file."""
    import kiro_crew.config.paths as paths
    from kiro_crew.secrets import SecretVault

    data_home = gw.tmp / "kc-home"
    data_home.mkdir()
    monkeypatch.setattr(paths, "config_dir", lambda: data_home)

    async def flow(call):
        await _setup_stand(call)
        old = ee_creds.secrets_dir() / "stand-merger"
        assert old.exists()
        await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-mrg-0005", "vault": "a b"}, status=400)
        # Not another vault entry (a core token, say): only the app's own names.
        await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-mrg-0005", "vault": "GITHUB_TOKEN"},
                   status=400)
        out = await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-mrg-0005\n", "vault": "IR_EE_STAND_MERGER"})
        return old, out, await call("GET", "/setup/check"), await call("POST", "/bindings/stand-calc/verify")

    old, out, check, verify = run(flow)
    assert out["kind"] == "crew-vault"
    assert not old.exists()
    assert SecretVault(data_home).get("IR_EE_STAND_MERGER").reveal() == "glpat-mrg-0005"
    assert json.loads(gw.roles_file.read_text())["credentials"]["stand-merger"] == {
        "kind": "crew-vault", "name": "IR_EE_STAND_MERGER"}
    assert "merger_secret_crew_readable" not in {w["code"] for w in check["warnings"]}
    assert {e["role"]: e.get("login") for e in verify["roles"]}["merger"] == "ee-merger"


def test_verify_and_setup_check_say_the_stand_has_no_forge_side_gate(gw):
    """T18c: GitLab CE has no approval rules; that is a warning, not a failure, and
    /setup/check reuses the answer until ?fresh=1."""
    async def flow(call):
        await _setup_stand(call)
        verify = await call("POST", "/bindings/stand-calc/verify")
        first = await call("GET", "/setup/check")
        second = await call("GET", "/setup/check")
        n = sum(1 for c in gw.calls if c[1] == "metadata")
        await call("GET", "/setup/check?fresh=1")
        return verify, first, second, n

    verify, first, second, n = run(flow)
    assert verify["ok"] is True
    assert verify["forge_gate"]["state"] == "unavailable" and verify["forge_gate"]["read_as"] == "merger"
    assert ("forge_gate_unavailable", "merger") in {(w["code"], w["role"]) for w in verify["warnings"]}
    gates = first["roles"]["forge_gates"]
    assert [(g["binding"], g["kind"], g["state"]) for g in gates] == [("stand-calc", "gitlab", "unavailable")]
    assert "forge_gate_unavailable" in {w["code"] for w in first["warnings"]}
    assert not [p for p in first["problems"] if p["code"].startswith("forge_gate")]
    assert second["roles"]["forge_gates"] == gates
    assert n == 1  # verify read it; both checks reused that answer
    assert sum(1 for c in gw.calls if c[1] == "metadata") == 2
    assert ("merger", "metadata") in gw.calls


def test_verify_reads_gitlab_ee_approval_rules_as_the_merger(gw, monkeypatch):
    """T18c: on GitLab EE the gate holds with a human-only rule, strict settings,
    and a merger below Maintainer that may merge but not push."""
    plain = gitlab_client._glab_api
    rule = {"id": 1, "name": "humans", "rule_type": "regular", "approvals_required": 1,
            "eligible_approvers": [{"id": 1, "username": "ee-operator"}], "protected_branches": []}
    settings = {"reset_approvals_on_push": True, "merge_requests_author_approval": False,
                "disable_overriding_approvers_per_merge_request": True}
    seen = []
    effective = {"level": 30}

    def glab_api(path, *, host, **kw):
        if path == "metadata":
            seen.append(identity.current_role())
            return {"version": "18.11.13-ee", "enterprise": True}
        if path.endswith("/approvals"):
            return settings
        if path.endswith("/approval_rules?per_page=100"):
            return [rule]
        if path.endswith("/members/all/5"):
            return {"id": 5, "username": "ee-merger", "access_level": effective["level"]}
        out = plain(path, host=host, **kw)
        if path == "projects/ee-probe%2Fcalc" and identity.current_role() == identity.MERGER:
            # Direct access hidden (a shared group): only members/all says the real level.
            out["permissions"] = {"project_access": None, "group_access": None}
        if path.endswith("/protected_branches/main"):
            out = {"name": "main", "push_access_levels": [{"access_level": 0}],
                   "merge_access_levels": [{"user_id": 5}]}
        return out

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)

    async def flow(call):
        await _setup_stand(call)
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    assert seen == ["merger"]
    assert out["forge_gate"]["state"] == "enforced", out["forge_gate"]
    assert out["forge_gate"]["via"] == "approval rule 'humans'"
    assert not [w for w in out["warnings"] if w["code"].startswith("forge_gate_")]
    settings["reset_approvals_on_push"] = False
    out = run(flow)
    assert out["forge_gate"]["state"] == "missing"
    assert [w["detail"] for w in out["warnings"] if w["code"] == "forge_gate_missing"] == [
        "ee-probe/calc: approvals are not reset when new commits are pushed"]
    # Maintainer through the shared group: it could edit the rules.
    settings["reset_approvals_on_push"] = True
    effective["level"] = 40
    out = run(flow)
    assert out["forge_gate"]["state"] == "missing" and "the merger is Maintainer" in out["forge_gate"]["reasons"][0]


def test_an_unexpected_forge_answer_leaves_the_gate_unverified_not_a_500(gw, monkeypatch):
    plain = gitlab_client._glab_api

    def glab_api(path, *, host, **kw):
        if path == "metadata":
            return ["not", "a", "mapping"]  # shape surprise: .get on a list
        if path.endswith("/approvals"):
            raise ValueError("boom")
        return plain(path, host=host, **kw)

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)

    async def flow(call):
        await _setup_stand(call)
        return await call("POST", "/bindings/stand-calc/verify"), await call("GET", "/setup/check?fresh=1")

    verify, check = run(flow)
    assert verify["forge_gate"]["state"] == "unverified"
    assert verify["forge_gate"]["reasons"] == ["unexpected answer (ValueError)"]
    assert check["roles"]["forge_gates"][0]["state"] == "unverified"


def test_without_a_merger_the_gate_is_not_read(gw):
    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc", {
            "forge": "stand", "project": "ee-probe/calc", "roles": {"triager": "stand-triager"},
            "crews": {"c_16218cc3": "stand-crew-alpha"}})
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    assert out["forge_gate"]["state"] == "unverified" and "no merger" in out["forge_gate"]["reasons"][0]
    assert not [c for c in gw.calls if c[1] == "metadata"]


def test_a_gateway_without_the_merger_vault_entry_warns_and_does_not_fail(gw, monkeypatch):
    """T18c: gateway B gets the merger's token only while it works the binding.
    Without the vault entry, verify and /setup/check warn merger_secret_missing
    (an apply of the bundle still succeeds); once the entry is there, the warning goes."""
    import kiro_crew.config.paths as paths

    data_home = gw.tmp / "kc-b"
    data_home.mkdir()
    monkeypatch.setattr(paths, "config_dir", lambda: data_home)

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/credentials/stand-merger", {"kind": "crew-vault", "name": "IR_EE_MERGER_TOKEN"})
        before = await call("POST", "/bindings/stand-calc/verify"), await call("GET", "/setup/check")
        await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-mrg-0005", "vault": "IR_EE_MERGER_TOKEN"})
        after = await call("POST", "/bindings/stand-calc/verify"), await call("GET", "/setup/check")
        return before, after

    (verify, check), (verify2, check2) = run(flow)
    assert verify["ok"] is True, verify["problems"]
    assert ("merger_secret_missing", "merger") in {(w["code"], w["role"]) for w in verify["warnings"]}
    assert {e["role"]: e.get("error") for e in verify["roles"]}["merger"] == "merger_secret_missing"
    assert "merger_secret_missing" in {w["code"] for w in check["warnings"]}
    assert "merger_secret_missing" not in {w["code"] for w in verify2["warnings"] + check2["warnings"]}
    assert {e["role"]: e.get("login") for e in verify2["roles"]}["merger"] == "ee-merger"


def test_an_unreadable_merger_level_is_unverified_never_the_direct_project_level(gw, monkeypatch):
    """T18d: when projects/:id/members/all/:id fails, the gate does not fall back to
    the level in the project details (it misses shared-group access)."""
    plain = gitlab_client._glab_api

    def glab_api(path, *, host, **kw):
        if path == "metadata":
            return {"version": "18.11.13-ee", "enterprise": True}
        if "/members/all/" in path:
            raise ProviderCliError("glab api failed: 403 Forbidden")
        if path.endswith("/approvals"):
            return {"reset_approvals_on_push": True, "merge_requests_author_approval": False,
                    "disable_overriding_approvers_per_merge_request": True}
        if path.endswith("/approval_rules?per_page=100"):
            return [{"id": 1, "name": "humans", "rule_type": "regular", "approvals_required": 1,
                     "eligible_approvers": [{"id": 1, "username": "ee-operator"}], "protected_branches": []}]
        out = plain(path, host=host, **kw)
        if path == "projects/ee-probe%2Fcalc" and identity.current_role() == identity.MERGER:
            out["permissions"] = {"project_access": {"access_level": 30}}  # would pass as Developer
        return out

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)

    async def flow(call):
        await _setup_stand(call)
        return await call("POST", "/bindings/stand-calc/verify")

    gate = run(flow)["forge_gate"]
    assert gate["state"] == "unverified"
    assert gate["reasons"] == ["the merger's access level on the project could not be read"]


@pytest.mark.parametrize("protection,warn", [
    ({"name": "main", "merge_access_levels": [{"access_level": 40}], "push_access_levels": [{"access_level": 0}]}, False),
    ({"name": "main", "merge_access_levels": [{"access_level": 40}], "push_access_levels": [{"access_level": 30}]}, True),
    ({"name": "main", "push_access_levels": [{"user_id": 2}]}, True),  # automation's own user
    (None, True),  # not protected (404)
])
def test_verify_warns_when_automation_can_push_to_the_default_branch(gw, monkeypatch, protection, warn):
    """T21: automation needs no push rights; pushing to the default
    branch is a warning, and the read runs as automation."""
    real = gitlab_client._glab_api

    def glab_api(path, *, host, **kw):
        if path.endswith("/protected_branches/main") and identity.current_role() == identity.AUTOMATION:
            if protection is None:
                raise ProviderCliError("glab api failed: HTTP 404 Not Found")
            return protection
        return real(path, host=host, **kw)

    async def flow(call):
        await _setup_stand(call)
        monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    auto = next(e for e in out["roles"] if e["role"] == "automation")
    assert auto["can_push_default"] is warn
    assert (("automation_can_push", "automation") in {(w["code"], w["role"]) for w in out["warnings"]}) is warn
    assert out["ok"] is True  # a warning, not a problem


def test_every_code_the_setup_routes_can_send_has_a_title_and_a_fix_on_the_page():
    """#538: a code with no words on the page is drawn as "Problem: <code>." with the fix "Read the
    details below." (`problemCopy`). Every code the setup routes and the gateway check can send,
    read from their source and from the constants the check uses, has its title and fix in
    `PROBLEMS` of setupCopy.ts."""
    import re
    from pathlib import Path

    from kirocrew_ee.issue_radar.backend import ee_glab_probe, ee_repo_state

    src = Path(ee_setup_routes.__file__).read_text(encoding="utf-8")
    copy_path = Path(ee_setup_routes.__file__).resolve().parents[4] / "ui" / "issue-radar-ee" / "ee" / "setupCopy.ts"
    if not copy_path.is_file():
        pytest.skip(f"no setupCopy.ts at {copy_path}")
    codes = set()
    for pattern in (r'"code":\s*"([a-z_]+)"', r'\bproblem\("([a-z_]+)"', r'SetupError\(\s*\d+,\s*"([a-z_]+)"',
                    r'_err\(\s*\d+,\s*"([a-z_]+)"'):
        codes |= set(re.findall(pattern, src))
    check = src[src.index("def setup_check("):src.index("def warning_where(")]
    # The factory lines the check lists, and the codes it builds from names and constants.
    codes |= set(re.findall(r'"(factory_[a-z_]+)"', check))
    codes |= {"token_expiring", "token_expired"} | {"glab_missing", "gh_missing"}
    codes |= {ee_repo_state.NOT_READ_HERE, ee_glab_probe.REASON, *ee_setup_routes.GATE_CODES.values()}
    assert {"factory_not_read_here", "merger_not_on_gateway", "merger_secret_crew_readable"} <= codes
    # #568: no gateway-wide switch and no added-gateway mark any more
    assert not {"triager_off", "merger_off", "role_not_on_this_gateway"} & codes
    copy = copy_path.read_text(encoding="utf-8")
    block = copy[copy.index("const PROBLEMS"):copy.index("/** The sentence and fix")]
    # One entry per key: its title and its fix, each a string literal of some length.
    heads = list(re.finditer(r"^  '?([a-z_]+)'?: \{", block, re.M))
    words: dict[str, tuple[str, str]] = {}
    for i, head in enumerate(heads):
        chunk = block[head.end():heads[i + 1].start() if i + 1 < len(heads) else len(block)]
        said = {k: m.group(2) for k in ("title", "fix")
                for m in [re.search(k + r":\s*(['\"`])((?:\\.|(?!\1).)*)\1", chunk, re.S)] if m}
        words[head.group(1)] = (said.get("title", ""), said.get("fix", ""))
    assert len(words) > 50
    titled = {k for k, (t, _f) in words.items() if len(t) >= 10}
    fixed = {k for k, (_t, f) in words.items() if len(f) >= 5}
    missing = sorted(c for c in codes if c not in titled or c not in fixed)
    assert not missing, f"no title or no fix in setupCopy.ts for {missing}"


def test_setup_app_answers_the_installed_apps_version_and_reads_no_code_host(gw, monkeypatch, tmp_path):
    """#688: the rail's version is the installed app's app.json version, the one step 1 shows."""
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "app.json").write_text(json.dumps({"id": "issue-radar-ee", "version": "0.1.5"}))
    monkeypatch.setattr(ee_setup_routes, "_app_dir", lambda: tmp_path / "app")

    async def flow(call):
        return await call("GET", "/setup/app")

    assert run(flow) == {"version": "0.1.5"}
    monkeypatch.setattr(ee_setup_routes, "_app_dir", lambda: None)
    assert ee_setup_routes.app_version() == {"version": ""}

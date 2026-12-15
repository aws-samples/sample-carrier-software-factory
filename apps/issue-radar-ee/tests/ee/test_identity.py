"""EE #6 (T2): every glab call runs under the acting role's own token from the broker."""

from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_glab_env, gitlab_client, identity
from kirocrew_ee.issue_radar.backend.errors import ProviderPermissionError

HOST = "gitlab.example.test"
OTHER = "other.example.test"
SECRETS = {
    "op": "glpat-operatorSECRET01",
    "auto": "glpat-automationSECRET02",
    "alpha": "glpat-crewalphaSECRET03",
    "calc-merger": "glpat-mergerSECRET04",
}


@pytest.fixture
def home(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    roles_file = tmp_path / "data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles_file)
    monkeypatch.delenv("GLAB_CONFIG_DIR", raising=False)
    monkeypatch.delenv("GITLAB_TOKEN", raising=False)
    return tmp_path


@pytest.fixture
def roles(home):
    s = home / "s"
    s.mkdir()
    creds = {}
    for ref, value in SECRETS.items():
        (s / ref).write_text(value + "\n")
        os.chmod(s / ref, 0o600)
        creds[ref] = {"kind": "file", "path": str(s / ref)}
    ee_creds.save_roles({
        "secret_dirs": [str(s)],
        "credentials": creds,
        "forges": {"stand": {"kind": "gitlab", "host": HOST,
                             "roles": {"operator": "op", "automation": "auto"}, "fallback": "none"}},
        "bindings": {"calc": {"forge": "stand", "project": "ee/calc",
                              "roles": {"merger": "calc-merger"}, "crews": {"c_1": "alpha"}}},
    })
    return home


def test_without_roles_json_the_env_is_upstreams(home):
    env = gitlab_client._glab_env(HOST)
    assert "GLAB_CONFIG_DIR" not in env
    assert "GITLAB_TOKEN" not in env
    assert not (home / "home" / ".issue-radar-ee").exists()


def test_background_work_runs_as_automation(roles):
    env = gitlab_client._glab_env(HOST)
    assert env["GITLAB_TOKEN"] == SECRETS["auto"]
    assert env["GITLAB_HOST"] == HOST
    cfg = Path(env["GLAB_CONFIG_DIR"])
    assert cfg == roles / "home" / ".issue-radar-ee" / "glab"
    assert (cfg / "config.yml").read_text() == ee_glab_env.GLAB_CONFIG


def test_a_dashboard_action_runs_as_the_operator(roles):
    with identity.acting_as(identity.OPERATOR):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == SECRETS["op"]
    assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == SECRETS["auto"]


def test_a_crew_and_a_bindings_merger_use_their_own_tokens(roles):
    with identity.acting_as(identity.crew_role("c_1")):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == SECRETS["alpha"]
    with identity.acting_as(identity.MERGER, "calc"):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == SECRETS["calc-merger"]
    # Without the binding the merger has no account: refused, never automation or operator (#568).
    with identity.acting_as(identity.MERGER):
        with pytest.raises(ee_creds.CredentialError):
            gitlab_client._glab_env(HOST)


def test_a_token_saved_into_the_role_config_dir_is_wiped(roles):
    d = Path(gitlab_client._glab_env(HOST)["GLAB_CONFIG_DIR"])
    (d / "config.yml").write_text(f"hosts:\n  {HOST}:\n    token: glpat-owner\n")
    gitlab_client._glab_env(HOST)
    assert (d / "config.yml").read_text() == ee_glab_env.GLAB_CONFIG
    assert oct((d / "config.yml").stat().st_mode & 0o777) == "0o600"


def test_the_keys_glab_adds_itself_are_kept(roles):
    d = Path(gitlab_client._glab_env(HOST)["GLAB_CONFIG_DIR"])
    seen = 'check_update: false\ngit_protocol: https\nglamour_style_auto_migrated: "true"\nlast_seen_version: v1.125.0\n'
    (d / "config.yml").write_text(seen)
    gitlab_client._glab_env(HOST)
    assert (d / "config.yml").read_text() == seen


@pytest.fixture
def spawn(monkeypatch):
    calls: list[dict] = []

    def fake_run(argv, **kw):
        calls.append({"argv": argv, **kw})
        return subprocess.CompletedProcess(argv, 0, stdout=b'{"username": "x"}', stderr=b"")

    monkeypatch.setattr(gitlab_client.subprocess, "run", fake_run)
    monkeypatch.setattr(gitlab_client, "_glab_bin", lambda: "/usr/bin/glab")
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, OTHER}))
    return calls


def test_the_token_is_in_the_childs_env_and_never_in_argv(roles, spawn):
    gitlab_client._glab_run(["glab", "api", "user"], host=HOST, timeout=5)
    (call,) = spawn
    assert call["env"]["GITLAB_TOKEN"] == SECRETS["auto"]
    assert not any(SECRETS["auto"] in str(a) for a in call["argv"])


def test_a_crew_without_a_credential_is_refused_and_nothing_runs(roles, spawn, caplog):
    caplog.set_level(logging.DEBUG)
    with identity.acting_as(identity.crew_role("c_unknown")):
        with pytest.raises(ProviderPermissionError) as err:
            gitlab_client._glab_run(["glab", "api", "user"], host=HOST, timeout=5)
    assert "credential_not_found" in str(err.value)
    assert spawn == []
    for secret in SECRETS.values():
        assert secret not in str(err.value) and secret not in caplog.text


def test_a_crew_on_a_host_without_a_forge_is_refused(roles, spawn):
    with identity.acting_as(identity.crew_role("c_1")):
        with pytest.raises(ProviderPermissionError):
            gitlab_client._glab_run(["glab", "api", "user"], host=OTHER, timeout=5)
    assert spawn == []
    # operator/automation on a host EE does not know run under the owner's login.
    with identity.acting_as(identity.OPERATOR):
        gitlab_client._glab_run(["glab", "api", "user"], host=OTHER, timeout=5)
    assert "GITLAB_TOKEN" not in spawn[-1]["env"]
    assert "GLAB_CONFIG_DIR" not in spawn[-1]["env"]


def test_a_broken_roles_json_refuses_every_role_and_never_uses_the_owners_login(roles, spawn):
    ee_creds.roles_path().write_text(json.dumps({"version": 1, "froges": {}}))
    for role in (identity.crew_role("c_1"), identity.MERGER, identity.TRIAGER,
                 identity.OPERATOR, identity.AUTOMATION):
        with identity.acting_as(role, "calc"):
            with pytest.raises(ProviderPermissionError):
                gitlab_client._glab_run(["glab", "api", "user"], host=HOST, timeout=5)
    assert spawn == []


def test_an_unreadable_secret_refuses_the_call(roles, spawn):
    os.chmod(roles / "s" / "auto", 0o644)
    with pytest.raises(ProviderPermissionError) as err:
        gitlab_client._glab_run(["glab", "api", "user"], host=HOST, timeout=5)
    assert "credential_mode" in str(err.value)
    assert spawn == []


def test_a_glab_config_credential_is_used_only_on_its_host(roles, spawn):
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["credentials"]["mig"] = {"kind": "glab-config", "dir": str(roles / "cfg"), "host": OTHER}
    doc["forges"]["stand"]["roles"]["automation"] = "mig"
    ee_creds.roles_path().write_text(json.dumps(doc))
    with pytest.raises(ProviderPermissionError):
        gitlab_client._glab_run(["glab", "api", "user"], host=HOST, timeout=5)
    assert spawn == []


def test_automated_roles_and_binding_for(roles):
    assert identity.binding_for(HOST, "ee/calc") == "calc"
    assert identity.binding_for(HOST, "EE/Calc") == "calc"  # GitLab paths ignore case
    assert identity.binding_for(HOST, "ee/other") is None
    assert identity.automated_roles(HOST, "calc") == ["automation", "crew:c_1", "merger"]
    assert identity.automated_roles(OTHER) == []


def test_automated_roles_leave_out_roles_running_as_the_owner(home):
    # No credential for automation: it runs as the owner, whose login is often the
    # person; counting it as "ours" would hide that person's answers.
    s = home / "s"
    s.mkdir()
    (s / "alpha").write_text("x")
    os.chmod(s / "alpha", 0o600)
    ee_creds.save_roles({
        "secret_dirs": [str(s)],
        "credentials": {"alpha": {"kind": "file", "path": str(s / "alpha")}},
        "forges": {"stand": {"kind": "gitlab", "host": HOST, "roles": {}}},
        "bindings": {"calc": {"forge": "stand", "project": "ee/calc", "crews": {"c_1": "alpha"}}},
    })
    assert identity.automated_roles(HOST, "calc") == ["crew:c_1"]


def test_automated_roles_count_github_now_that_gh_runs_under_the_broker(roles):
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["forges"]["gh"] = {"kind": "github", "host": "github.com", "roles": {"automation": "auto"}}
    ee_creds.roles_path().write_text(json.dumps(doc))
    assert identity.automated_roles("github.com") == ["automation"]
    # A broken store refuses every role (T2), GitHub included.
    ee_creds.roles_path().write_text('{"version": 1, "froges": {}}')
    with pytest.raises(ee_creds.CredentialError):
        identity.credential_for("github.com", identity.AUTOMATION)


def test_a_migrated_assistant_role_counts_as_ours(roles):
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["forges"]["stand"]["roles"]["assistant"] = "auto"
    ee_creds.roles_path().write_text(json.dumps(doc))
    assert "assistant" in identity.automated_roles(HOST)


def test_needs_human_sees_no_hand_back_while_an_own_login_is_unknown(roles, monkeypatch):
    from kirocrew_ee.issue_radar.backend import crew_runtime, provider

    key = provider.RepoKey(provider="gitlab", host=HOST, owner="ee", repo="calc")
    logins = {"automation": "ee-automation", "crew:c_1": "", "merger": "ee-merger", "triager": "ee-automation"}
    monkeypatch.setattr(crew_runtime, "_forge_identity_one", lambda k: logins[identity.current_role()])
    assert crew_runtime._forge_identity(key) == ""
    logins["crew:c_1"] = "ee-crew-alpha"
    assert crew_runtime._forge_identity(key) == "ee-automation\nee-crew-alpha\nee-merger"


def test_an_unwritable_role_config_dir_refuses_the_call(roles, spawn, monkeypatch):
    def boom():
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(ee_glab_env, "config_dir", boom)
    with pytest.raises(ProviderPermissionError):
        gitlab_client._glab_run(["glab", "api", "user"], host=HOST, timeout=5)
    assert spawn == []


def test_own_accounts_cover_every_binding_on_the_host(roles):
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["bindings"]["web"] = {"forge": "stand", "project": "ee/web", "roles": {"triager": "op"}}
    ee_creds.roles_path().write_text(json.dumps(doc))
    pairs = identity.own_accounts(HOST)
    assert ("merger", "calc") in pairs and ("triager", "web") in pairs
    refs = [identity.credential_for(HOST, r, b) for r, b in pairs]
    assert len(refs) == len(set(refs))  # one read per credential


def test_a_refusal_tells_the_caller_only_the_role_and_code(roles, spawn, caplog):
    with identity.acting_as(identity.crew_role("c_unknown")):
        with pytest.raises(ProviderPermissionError) as err:
            gitlab_client._glab_run(["glab", "api", "user"], host=HOST, timeout=5)
    assert str(err.value) == "GitLab call refused for crew:c_unknown (credential_not_found)"
    assert "crew:c_unknown has no credential" in caplog.text


def test_the_ee_home_is_private(roles):
    os.chmod(ee_creds.ee_home(), 0o755) if ee_creds.ee_home().exists() else None
    gitlab_client._glab_env(HOST)
    assert ee_creds.ee_home().stat().st_mode & 0o777 == 0o700


def test_a_keyring_glab_config_is_refused_even_alone_on_its_host(home, monkeypatch):
    monkeypatch.setattr(ee_creds.sys, "platform", "darwin")
    called = []
    monkeypatch.setattr(ee_creds.subprocess, "run", lambda *a, **k: called.append(a))
    creds = {}
    # The owner's own glab login (not in roles.json) writes the same item.
    for name in ("crew",):
        d = home / name
        d.mkdir()
        (d / "config.yml").write_text(f"hosts:\n    {HOST}:\n        use_keyring: true\n        user: ee-{name}\n")
        creds[f"g-{name}"] = {"kind": "glab-config", "dir": str(d), "host": HOST}
    ee_creds.save_roles({"credentials": creds,
                         "forges": {"f": {"kind": "gitlab", "host": HOST, "roles": {"automation": "g-crew"}}}})
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("g-crew", for_host=HOST)
    assert "--insecure-storage" in err.value.message
    assert called == []


def _not_carried(home):
    data = json.loads(ee_creds.roles_path().read_text())
    data["credentials"]["op"] = {"kind": "not-carried"}
    ee_creds.save_roles(data)


def test_a_not_carried_operator_is_refused_never_the_owner(roles):
    """T19: a bundle left the person's token out. The operator role is refused
    (no token, no owner login); machine roles are untouched."""
    assert identity.operator_not_carried() is False
    _not_carried(roles)
    assert identity.operator_not_carried() is True
    assert identity.operator_not_carried(HOST) is True and identity.operator_not_carried(OTHER) is False
    with identity.acting_as(identity.OPERATOR), pytest.raises(ee_creds.CredentialError) as exc:
        gitlab_client._glab_env(HOST)
    assert exc.value.code == "credential_not_carried"
    with identity.acting_as(identity.MERGER, "calc"):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == SECRETS["calc-merger"]
    assert identity.OPERATOR not in identity.automated_roles(HOST)


def test_dashboard_reads_run_as_automation_when_the_operator_is_not_carried(roles, monkeypatch):
    import asyncio

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)

    async def who(_request):
        return web.json_response({"role": identity.current_role()})

    async def main():
        app = web.Application()
        app.router.add_route("GET", "/who", routes._require_enabled(who))
        app.router.add_route("POST", "/who", routes._require_enabled(who))
        async with TestClient(TestServer(app)) as client:
            out = []
            for method in ("GET", "POST"):
                resp = await client.request(method, "/who")
                out.append((method, (await resp.json())["role"]))
            return out

    assert asyncio.run(main()) == [("GET", "operator"), ("POST", "operator")]
    _not_carried(roles)
    # A person's actions (POST) stay refused as operator; the page's reads work.
    assert asyncio.run(main()) == [("GET", "automation"), ("POST", "operator")]


#: Every place the backend starts work that outlives the call (a task, a thread, an
#: executor job). Such work inherits the caller's role. A dashboard GET on a gateway
#: whose operator token was not carried runs as automation (T19, routes._require_enabled),
#: so a spawn reachable from a GET must only read. Reviewed list (security review Low 1):
#: a new entry means checking that before adding it here.
SPAWN_SITES = {
    ("http_routes/deps.py", "asyncio.create_task"),       # GET /deps: background deps refresh, reads only
    ("routes.py", "asyncio.ensure_future"),               # GET lists: open-list probe, reads only
    ("ee_steps.py", "threading.Thread("),                 # a step's output reader; started by the step loop
    ("ee_steps.py", "run_in_executor"),                   # _spawn: steps, POST /steps/run only
    ("ee_steps.py", "asyncio.create_task"),               # the step loop, app start
    ("crew_runtime_session.py", "asyncio.ensure_future"), # a crew turn's settle watcher, crew runtime
    ("watch.py", "asyncio.create_task"),                  # the watcher, app start
    ("ee_crew_inbox.py", "asyncio.create_task"),          # the ee-crew inbox loop, app start; each request acting_as automation
    ("ee_design_cmd.py", "asyncio.create_task"),          # the ee-design inbox loop, app start; never reachable from a GET
    ("ee_design_cmd.py", "run_in_executor"),              # one ee-design request in the inbox's own threads; the push sets its roles itself
    ("ee_owner_cmd.py", "asyncio.create_task"),           # the ee-owner inbox loop, app start (#139); a request runs only from her approve route, which sets operator itself
    ("ee_allow_host.py", "threading.Thread("),            # POST /forges/allow-host: one DNS lookup, bounded; no forge call, no role
    # GET /needs-you, when the merger's report names a change the cached list lacks: one read of the
    # repository's open merge requests (the list, then its checks and sizes: reads only), as whoever
    # asked (the person; automation where the person's token is not carried), the checks included
    # (github_client_pulls.enrich_pulls hands the role to its two workers). One at a time for a
    # repository and at most one a minute, then 2, 4, 8, 15 minutes. Every forge call in it has the
    # CLI's own time limit (20 s, 120 s for the paged list); their number grows with the open merge
    # requests. A daemon thread, so a gateway that stops does not wait for it. The same site runs
    # the read of the closed list for the designs' steps (#124): at most every 15 minutes, reads only.
    ("ee_needs_you.py", "threading.Thread("),
    # #166: Hard stop's second call after HARD_STOP_WAIT_SECS, from PUT /gateway (the owner only).
    # It calls the core's stop function on crew slots still running; no forge call, no role.
    ("ee_gateway.py", "asyncio.create_task"),
    # #271: the look at the release channel, started once by the app's on_startup (never by a
    # request) and every 6 hours after. It only reads: the channel's index and the note, with the
    # repository's `automation` account named explicitly (ee_release._login, the broker with
    # for_host), and on another host with no login; it writes only the app's own file of rung
    # versions and pushes the bell. POST /release/check runs the same look inline, not spawned.
    ("ee_release_notice.py", "asyncio.create_task"),
    # #272: the update after the person's yes, from POST /release/update (the owner only, never a
    # GET). It downloads the release's bundle with the channel's read account (as the look does)
    # and checks its sha256, then starts the updater as its own process (subprocess.Popen, outside
    # the gateway's group), which holds no token and runs install.sh factory upgrade on this home.
    ("ee_release_update.py", "asyncio.create_task"),
    # #383: the start check of the pinned glab, from ee_shim.startup (the app's on_startup,
    # POST /shims/install, or an ee-config apply that changes the shims; never a GET). Per GitLab host it reads the account twice, `glab api user`
    # and GitLab's /user, under a role it sets itself (identity.acting_as); it writes only the
    # recheck mark in shims.json and the setup check's note. No other forge call.
    ("ee_shim.py", "threading.Thread("),
}


def test_every_background_spawn_is_a_reviewed_one():
    import re

    from kirocrew_ee.issue_radar import backend

    root = Path(backend.__file__).parent
    found = set()
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).as_posix()
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split("#", 1)[0]
            for pat in ("asyncio.create_task", "asyncio.ensure_future", "run_in_executor", "threading.Thread("):
                if pat in code and not re.match(r"\s*(def |from |import )", code):
                    found.add((rel, pat))
    assert found == SPAWN_SITES, sorted(found ^ SPAWN_SITES)


def test_the_checks_of_a_github_list_are_read_as_whoever_asked(monkeypatch):
    """The two enrichment queries run on pool threads. They ran as automation with no binding,
    whoever asked: on a repository where that account cannot read checks no list was complete."""
    from kirocrew_ee.issue_radar.backend import github_client_pulls

    seen = []

    def family(name, value):
        def read(owner, repo, pulls, state):
            seen.append((name, identity.current_role(), identity.current_binding()))
            return value
        return read

    monkeypatch.setattr(github_client_pulls, "_enrich_summaries", family("summaries", {}))
    monkeypatch.setattr(github_client_pulls, "_enrich_readiness", family("readiness", {}))
    with identity.acting_as(identity.OPERATOR, "calc"):
        github_client_pulls.enrich_pulls("octo", "shop", [{"number": 1}], "open")
    assert sorted(seen) == [("readiness", identity.OPERATOR, "calc"), ("summaries", identity.OPERATOR, "calc")]


def test_me_has_no_login_when_the_operator_is_not_carried(roles, monkeypatch):
    """General review finding 10: on B the read would run as automation, so /me
    must not hand the bot's login to the 'assigned to me' filter."""
    import asyncio

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import provider, routes
    from kirocrew_ee.issue_radar.backend.http_routes import repositories

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(provider, "client_for",
                        lambda key: type("C", (), {"get_current_login": staticmethod(lambda **kw: "the-bot")})())

    async def main():
        app = web.Application()
        app.router.add_get("/me", routes._require_enabled(repositories._handle_me))
        async with TestClient(TestServer(app)) as client:
            resp = await client.get("/me", params={"provider": "gitlab", "host": HOST})
            return (await resp.json())["login"]

    assert asyncio.run(main()) == "the-bot"
    _not_carried(roles)
    assert asyncio.run(main()) is None

"""EE #6 (T3): the app's gh calls run under the acting role's GitHub account."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
from pathlib import Path

import pytest

from kiro_crew import github_runner
from kirocrew_ee.issue_radar.backend import (
    ee_acting_as,
    ee_creds,
    ee_gh,
    errors,
    github_transport,
    identity,
    provider,
)

GH = "github.com"
CREW_PAT = "github_pat_crewSECRET0001"
AUTO_PAT = "github_pat_autoSECRET0002"
APP_TOKEN = "ghs_installationSECRET0003"
OWNER_TOKEN = "gho_ownerSECRET0004"
SECRETS = (CREW_PAT, AUTO_PAT, APP_TOKEN, OWNER_TOKEN)
_REAL_HTTP_POST = ee_creds._http_post


@pytest.fixture
def home(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    roles_file = tmp_path / "data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles_file)
    monkeypatch.setenv("IR_EE_IDENTITIES", str(tmp_path / "data" / "identities.json"))
    # The gateway's own ambient GitHub tokens: a role's child must not see them.
    monkeypatch.setenv("GITHUB_TOKEN", OWNER_TOKEN)
    monkeypatch.setenv("GH_TOKEN", OWNER_TOKEN)
    events: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        ee_gh, "_audit", lambda caller, target, outcome, **kw: events.append((outcome, target, kw.get("error", "")))
    )
    monkeypatch.setenv("GH_ENTERPRISE_TOKEN", OWNER_TOKEN)
    ee_acting_as._cache.clear()
    ee_gh._app_logins.clear()
    return tmp_path, events


@pytest.fixture
def fake_gh(tmp_path):
    """An absolute 'gh' that prints its environment as JSON and its argv."""
    script = tmp_path / "bin" / "gh"
    script.parent.mkdir()
    script.write_text(
        "#!/bin/sh\n"
        'printf \'%s\\n\' "$*" >&2\n'
        "exec /usr/bin/env\n"
    )
    script.chmod(0o755)
    return str(script)


def _secret(tmp: Path, name: str, value: str) -> str:
    p = tmp / "s" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value + "\n")
    os.chmod(p, 0o600)
    return str(p)


def _store(tmp: Path, credentials: dict, forges: dict, bindings: dict | None = None) -> None:
    ee_creds.save_roles(
        {"credentials": credentials, "forges": forges, "bindings": bindings or {}, "secret_dirs": [str(tmp / "s")]}
    )


@pytest.fixture
def pat_store(home):
    tmp, _ = home
    _store(
        tmp,
        {
            "gh-auto": {"kind": "file", "path": _secret(tmp, "gh-auto", AUTO_PAT)},
            "gh-crew": {"kind": "file", "path": _secret(tmp, "gh-crew", CREW_PAT)},
        },
        {"gh": {"kind": "github", "host": GH, "roles": {"automation": "gh-auto"}, "fallback": "none"}},
        {"gh-calc": {"forge": "gh", "project": "acme/calc", "roles": {}, "crews": {"c_1": "gh-crew"}}},
    )
    return home


def _env_of(proc: subprocess.CompletedProcess) -> dict[str, str]:
    return dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)


def _run(gh: str, *args: str) -> subprocess.CompletedProcess:
    return ee_gh.run_gh([gh, "api", *args], timeout=10, audit_caller="core:issue-radar", pin_host=GH)


def test_the_child_gets_the_roles_token_and_not_the_owners(pat_store, fake_gh, caplog):
    caplog.set_level(logging.DEBUG)
    with identity.acting_as(identity.crew_role("c_1")):
        proc = _run(fake_gh, "user")
    env = _env_of(proc)
    assert env["GH_TOKEN"] == CREW_PAT
    assert "GITHUB_TOKEN" not in env and "GH_ENTERPRISE_TOKEN" not in env
    assert env["GH_HOST"] == GH
    assert env["GH_CONFIG_DIR"] == str(ee_creds.ee_home() / "gh")
    assert stat_mode(env["GH_CONFIG_DIR"]) == 0o700
    assert CREW_PAT not in " ".join(proc.args) and CREW_PAT not in proc.stderr
    for secret in SECRETS:
        assert secret not in caplog.text


def stat_mode(path: str) -> int:
    return os.stat(path).st_mode & 0o777


def test_background_work_uses_the_automation_account(pat_store, fake_gh):
    with identity.acting_as(identity.AUTOMATION):
        assert _env_of(_run(fake_gh, "user"))["GH_TOKEN"] == AUTO_PAT


def test_without_roles_json_the_env_is_upstream_gh_env(home, fake_gh):
    proc = _run(fake_gh, "user")
    assert ee_gh.role_env(GH) == github_runner.gh_env(pin_host=GH)
    env = _env_of(proc)
    assert env["GH_TOKEN"] == OWNER_TOKEN  # upstream passes the owner's token through
    assert env.get("GITHUB_TOKEN") == OWNER_TOKEN


def test_an_operator_without_a_credential_runs_as_the_owner(pat_store):
    # Decision 13: operator and automation without a credential act as the owner.
    with identity.acting_as(identity.OPERATOR):
        assert ee_gh.role_env(GH) == github_runner.gh_env(pin_host=GH)


@pytest.mark.parametrize("role", ["crew:c_unknown", "merger", "triager"])
def test_a_crew_or_step_without_a_credential_is_refused_and_nothing_runs(home, fake_gh, monkeypatch, role):
    tmp, events = home
    # GitLab configured, GitHub not: a crew on GitHub must not fall back to the owner.
    _store(
        tmp,
        {"gl-auto": {"kind": "file", "path": _secret(tmp, "gl-auto", "glpat-x")}},
        {"gl": {"kind": "gitlab", "host": "gitlab.example", "roles": {"automation": "gl-auto"}}},
    )
    spawned = []
    monkeypatch.setattr(ee_gh.subprocess, "run", lambda *a, **k: spawned.append(a))
    with identity.acting_as(role), pytest.raises(ee_creds.CredentialError) as exc:
        _run(fake_gh, "user")
    assert exc.value.code == "credential_not_found"
    assert spawned == []
    assert [e[0] for e in events] == ["invoked", "failure"]
    assert events[-1][2] == "credential_not_found"


def test_an_unreadable_credential_is_refused_not_run_as_the_owner(pat_store, monkeypatch, fake_gh):
    tmp, _ = pat_store
    os.chmod(tmp / "s" / "gh-crew", 0o644)
    monkeypatch.setattr(ee_gh.subprocess, "run", lambda *a, **k: pytest.fail("spawned"))
    with identity.acting_as(identity.crew_role("c_1")), pytest.raises(ee_creds.CredentialError) as exc:
        _run(fake_gh, "user")
    assert exc.value.code == "credential_mode"


def test_the_transport_turns_a_refusal_into_a_permission_error(home, fake_gh):
    tmp, _ = home
    _store(tmp, {}, {"gh": {"kind": "github", "host": GH, "roles": {}}})
    with identity.acting_as(identity.crew_role("c_9")), pytest.raises(errors.ProviderPermissionError) as exc:
        github_transport.run(["gh", "api", "user"], timeout=10, input_text=None, gh_bin=lambda: fake_gh)
    assert "credential_not_found" in str(exc.value)
    assert "crew:c_9" in str(exc.value)


def test_a_relative_argv0_is_refused_before_audit_or_credentials(pat_store, monkeypatch):
    _, events = pat_store
    monkeypatch.setattr(ee_gh, "role_env", lambda *a: pytest.fail("credentials read"))
    with pytest.raises(github_runner.SetupError):
        ee_gh.run_gh(["gh", "api", "user"], timeout=10, audit_caller="core:issue-radar")
    assert events == []


def test_the_invoked_event_is_written_before_the_spawn_and_fails_closed(pat_store, fake_gh, monkeypatch):
    order: list[str] = []
    real_run = subprocess.run

    def audit(caller, target, outcome, **kw):
        order.append(outcome)

    def spawn(*a, **k):
        order.append("spawn")
        return real_run(*a, **k)

    monkeypatch.setattr(ee_gh, "_audit", audit)
    monkeypatch.setattr(ee_gh.subprocess, "run", spawn)
    with identity.acting_as(identity.AUTOMATION):
        _run(fake_gh, "user")
    assert order == ["invoked", "spawn", "ok"]

    def no_audit(caller, target, outcome, **kw):
        if kw.get("critical"):
            raise OSError("SEL full")

    order.clear()
    monkeypatch.setattr(ee_gh, "_audit", no_audit)
    with pytest.raises(github_runner.SetupError):
        _run(fake_gh, "user")
    assert order == []


def test_the_broker_is_asked_for_the_host_and_the_roles_file(pat_store, fake_gh, monkeypatch):
    seen = {}
    real = ee_creds.token

    def token(ref, **kw):
        seen.update(kw, ref=ref)
        return real(ref, **kw)

    monkeypatch.setattr(ee_creds, "token", token)
    with identity.acting_as(identity.AUTOMATION):
        _run(fake_gh, "user")
    assert seen == {"ref": "gh-auto", "for_host": GH, "roles_file": ee_creds.roles_path()}


def test_no_app_code_spawns_gh_through_the_upstream_runner():
    # Every gh call goes through ee_gh.run_gh; the upstream runner would run it
    # under the host's own login. Comments may still name it.
    pkg = Path(ee_gh.__file__).parent.parent.parent
    call = re.compile(r"github_runner\.run_gh\s*\(|from kiro_crew\.github_runner import[^\n]*\brun_gh\b")
    hits = sorted(str(p.relative_to(pkg)) for p in pkg.rglob("*.py") if call.search(p.read_text(encoding="utf-8")))
    assert hits == []


# ------------------------------------------------------------- GitHub App


def _pem() -> str:
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


@pytest.fixture
def app_store(home, monkeypatch):
    tmp, _ = home
    _store(
        tmp,
        {
            "gh-key": {"kind": "file", "path": _secret(tmp, "gh.pem", _pem())},
            "gh-merger": {"kind": "github-app", "app_id": 7, "installation_id": 8, "private_key": "gh-key"},
            "gh-auto": {"kind": "file", "path": _secret(tmp, "gh-auto", AUTO_PAT)},
        },
        {"gh": {"kind": "github", "host": GH, "roles": {"merger": "gh-merger", "automation": "gh-auto"}}},
    )
    posts: list[str] = []

    def post(url, headers):
        posts.append(url)
        return 201, json.dumps({"token": APP_TOKEN, "expires_at": "2099-01-01T00:00:00Z"}).encode()

    monkeypatch.setattr(ee_creds, "_http_post", post)
    return posts


def test_a_github_app_role_gets_an_installation_token(app_store, fake_gh):
    with identity.acting_as(identity.MERGER):
        env = _env_of(_run(fake_gh, "user"))
    assert env["GH_TOKEN"] == APP_TOKEN
    assert app_store == ["https://api.github.com/app/installations/8/access_tokens"]


def test_a_missing_jwt_package_is_named(app_store, fake_gh, monkeypatch):
    def broken(ref, **kw):
        raise ee_creds.CredentialError("credential_unreadable", f"{ref}: the private key gh-key is not a valid RSA PEM")

    monkeypatch.setattr(ee_creds, "token", broken)
    monkeypatch.setattr(ee_gh, "_missing_jwt_packages", lambda: ["cryptography"])
    with identity.acting_as(identity.MERGER), pytest.raises(ee_creds.CredentialError) as exc:
        _run(fake_gh, "user")
    assert "PyJWT[crypto]" in exc.value.message and "cryptography" in exc.value.message


def test_the_app_login_is_its_slug_bot(app_store, monkeypatch):
    seen = {}

    def get(url, headers):
        seen["url"] = url
        seen["auth"] = headers["Authorization"]
        return 200, b'{"slug": "ee-merger-app"}'

    monkeypatch.setattr(ee_gh, "_http_get", get)
    assert ee_gh.github_app_login("gh-merger") == "ee-merger-app[bot]"
    assert seen["url"] == "https://api.github.com/app"
    assert seen["auth"].startswith("Bearer ey")


# ------------------------------------------------------------- acting-as


def _key() -> provider.RepoKey:
    return provider.RepoKey(provider="github", host=GH, owner="acme", repo="calc")


def test_acting_as_reads_each_roles_github_login(app_store, monkeypatch):
    logins = {AUTO_PAT: "ee-automation", OWNER_TOKEN: "the-owner"}

    def fake_run(argv, **kw):
        login = logins.get(kw["env"].get("GH_TOKEN"), "")
        return subprocess.CompletedProcess(argv, 0, stdout=login.encode(), stderr=b"")

    monkeypatch.setattr(ee_gh.subprocess, "run", fake_run)
    monkeypatch.setattr(ee_gh, "_http_get", lambda url, headers: (200, b'{"slug": "ee-merger-app"}'))
    monkeypatch.setattr(github_transport, "resolve_binary", lambda **kw: "/usr/bin/true")
    monkeypatch.setattr(ee_acting_as.crew_store, "list_crews", lambda *a, **k: [{"id": "c_1"}])
    out = ee_acting_as.acting_as(_key(), None)
    assert out["per_role"] is True
    assert out["you"] == {"code_host": "the-owner"}  # operator has no credential: owner's login
    assert out["background"] == {"code_host": "ee-automation"}
    assert out["merge"] == {"code_host": "ee-merger-app[bot]"}
    assert out["crews"] == {"c_1": {"code_host": ""}}  # no credential: refused, shown blank


def test_acting_as_without_a_store_is_one_login(home, monkeypatch):
    monkeypatch.setattr(ee_acting_as.crew_store, "list_crews", lambda *a, **k: [])
    monkeypatch.setattr(provider._CLIENTS["github"], "get_current_login", lambda **kw: "the-owner", raising=False)
    out = ee_acting_as.acting_as(_key(), None)
    assert out["per_role"] is False
    assert out["you"] == {"code_host": "the-owner"} and out["merge"] == {}


def test_get_current_login_names_a_github_app_role_as_its_bot(app_store, monkeypatch):
    from kirocrew_ee.issue_radar.backend import github_client

    monkeypatch.setattr(ee_gh, "_http_get", lambda url, headers: (200, b'{"slug": "ee-merger-app"}'))
    monkeypatch.setattr(ee_gh.subprocess, "run", lambda *a, **k: pytest.fail("GET /user spawned for an App"))
    with identity.acting_as(identity.MERGER):
        assert github_client.get_current_login() == "ee-merger-app[bot]"


def test_a_refused_crew_is_blank_without_spawning_gh(home, monkeypatch):
    tmp, events = home
    _store(tmp, {}, {"gh": {"kind": "github", "host": GH, "roles": {}}})
    monkeypatch.setattr(ee_acting_as.crew_store, "list_crews", lambda *a, **k: [{"id": "c_9"}])
    monkeypatch.setattr(provider._CLIENTS["github"], "get_current_login", lambda **kw: "the-owner", raising=False)
    out = ee_acting_as.acting_as(_key(), None)
    assert out["crews"] == {"c_9": {"code_host": ""}}
    assert out["per_role"] is True and out["merge"] == {}


def test_a_broken_store_is_not_shown_as_one_login(home, monkeypatch):
    ee_creds.roles_path().parent.mkdir(parents=True, exist_ok=True)
    ee_creds.roles_path().write_text("{not json")
    monkeypatch.setattr(ee_acting_as.crew_store, "list_crews", lambda *a, **k: [])
    monkeypatch.setattr(provider._CLIENTS["github"], "get_current_login", lambda **kw: "the-owner", raising=False)
    assert ee_acting_as.acting_as(_key(), None)["per_role"] is True


def test_an_unwritable_ee_home_refuses_the_call_with_an_audit(pat_store, fake_gh, monkeypatch):
    _, events = pat_store

    def boom():
        raise PermissionError("read-only")

    monkeypatch.setattr(ee_gh, "gh_config_dir", boom)
    with identity.acting_as(identity.AUTOMATION), pytest.raises(ee_creds.CredentialError) as exc:
        _run(fake_gh, "user")
    assert exc.value.code == "credential_unreadable"
    assert [e[0] for e in events] == ["invoked", "failure"] and events[-1][2] == "PermissionError"


def test_every_github_role_in_roles_json_is_an_app_login(app_store):
    # Crews' own comments and label changes must not read as a person's (B1 of the review).
    assert identity.automated_roles(GH) == ["automation", "merger"]


def test_automated_roles_lists_crews_and_binding_roles_on_the_host(home):
    tmp, _ = home
    _store(
        tmp,
        {"a": {"kind": "env", "name": "A"}, "c": {"kind": "env", "name": "C"}, "t": {"kind": "env", "name": "T"}},
        {
            "gh": {"kind": "github", "host": GH, "roles": {"operator": "a", "automation": "a"}},
            "gl": {"kind": "gitlab", "host": "gitlab.example", "roles": {"automation": "a"}},
        },
        {
            "gh-calc": {"forge": "gh", "project": "acme/calc", "roles": {"triager": "t"}, "crews": {"c_1": "c"}},
            "gl-x": {"forge": "gl", "project": "g/x", "roles": {}, "crews": {"c_2": "c"}},
        },
    )
    # #568: the triager of gh-calc has no account at the code host's level, so it is no role there
    assert identity.automated_roles(GH) == ["automation", "crew:c_1"]
    assert identity.automated_roles(GH, "gh-calc") == ["automation", "crew:c_1", "triager"]
    assert identity.automated_roles("gitlab.example") == ["automation", "crew:c_2"]


# ------------------------------------------- credentials never follow a redirect


@pytest.fixture
def servers():
    """Two loopback HTTP servers: ``origin`` answers every request with the 3xx
    set in ``origin.reply`` (Location pointing at ``second``); ``second`` records
    any request that reaches it, which must stay empty."""
    import http.server
    import threading

    seen: dict[str, list[dict[str, str]]] = {"origin": [], "second": []}
    reply = {"code": 302, "location": ""}

    def handler(name):
        class H(http.server.BaseHTTPRequestHandler):
            def _any(self):
                seen[name].append({"path": self.path, **{k.lower(): v for k, v in self.headers.items()}})
                if name == "origin":
                    self.send_response(reply["code"])
                    self.send_header("Location", reply["location"])
                else:
                    self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST = do_PUT = _any

            def log_message(self, *a):
                pass

        return H

    started = []
    for name in ("origin", "second"):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler(name))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        started.append(srv)
    origin, second = (f"http://127.0.0.1:{s.server_address[1]}" for s in started)
    reply["location"] = f"{second}/steal?token=x"
    yield {"origin": origin, "second": second, "seen": seen, "reply": reply}
    for srv in started:
        srv.shutdown()
        srv.server_close()


@pytest.mark.usefixtures("real_http_seams")  # the real helpers, against two servers on this computer
def test_a_redirect_is_refused_and_names_only_scheme_and_host(servers):
    import urllib.request

    req = urllib.request.Request(servers["origin"] + "/x", headers={"Authorization": "Bearer SECRET"})
    with pytest.raises(ee_creds.RedirectRefused) as exc:
        ee_creds.open_no_redirect(req, timeout=10)
    assert exc.value.code == 302
    assert exc.value.target == "http://127.0.0.1" and "steal" not in str(exc.value)
    assert servers["seen"]["second"] == []


@pytest.mark.usefixtures("real_http_seams")  # the real helpers, against two servers on this computer
def test_the_app_jwt_does_not_follow_a_302_to_another_host(app_store, servers, monkeypatch):
    servers["reply"]["location"] = "http://evil.invalid/"
    monkeypatch.setattr(ee_creds, "GITHUB_API", servers["origin"])
    with pytest.raises(ee_creds.CredentialError) as exc:
        ee_gh.github_app_login("gh-merger")
    assert "HTTP 302" in exc.value.message and "http://evil.invalid" in exc.value.message
    assert servers["seen"]["origin"][0]["authorization"].startswith("Bearer ey")
    assert servers["seen"]["second"] == []


@pytest.mark.usefixtures("real_http_seams")  # the real helpers, against two servers on this computer
def test_the_token_mint_does_not_follow_a_301_on_post(app_store, servers, monkeypatch):
    servers["reply"]["code"] = 301
    monkeypatch.setattr(ee_creds, "_http_post", _REAL_HTTP_POST)
    monkeypatch.setattr(ee_creds, "GITHUB_API", servers["origin"])
    with identity.acting_as(identity.MERGER), pytest.raises(ee_creds.CredentialError) as exc:
        ee_gh.role_token(GH)
    assert "HTTP 301" in exc.value.message
    assert servers["seen"]["origin"][0]["path"] == "/app/installations/8/access_tokens"
    assert servers["seen"]["second"] == []


@pytest.mark.usefixtures("real_http_seams")  # the real helpers, against two servers on this computer
def test_the_redmine_key_does_not_follow_a_302(servers, monkeypatch):
    from kirocrew_ee.issue_radar.backend import redmine_tracker

    monkeypatch.setattr(redmine_tracker, "_key", lambda binding: "rm-SECRET-key")
    with pytest.raises(errors.ProviderCliError) as exc:
        redmine_tracker._call({"url": servers["origin"]}, "GET", "/users/current.json")
    assert "HTTP 302" in str(exc.value) and "rm-SECRET" not in str(exc.value)
    assert servers["seen"]["origin"][0]["x-redmine-api-key"] == "rm-SECRET-key"
    assert servers["seen"]["second"] == []


def test_the_app_login_refuses_a_private_key_that_is_another_app(home):
    tmp, _ = home
    _store(
        tmp,
        {
            "a1": {"kind": "github-app", "app_id": 7, "installation_id": 8, "private_key": "a2"},
            "a2": {"kind": "github-app", "app_id": 9, "installation_id": 10, "private_key": "a1"},
        },
        {"gh": {"kind": "github", "host": GH, "roles": {"merger": "a1"}}},
    )
    pytest.importorskip("jwt")
    with pytest.raises(ee_creds.CredentialError) as exc:
        ee_gh.github_app_login("a1")
    assert "cannot be another github-app" in exc.value.message


def test_the_app_login_validates_app_id(home):
    tmp, _ = home
    _store(
        tmp,
        {
            "k": {"kind": "file", "path": _secret(tmp, "k.pem", "x")},
            "a1": {"kind": "github-app", "app_id": "seven", "installation_id": 8, "private_key": "k"},
        },
        {"gh": {"kind": "github", "host": GH, "roles": {}}},
    )
    with pytest.raises(ee_creds.CredentialError) as exc:
        ee_gh.github_app_login("a1")
    assert "app_id" in exc.value.message

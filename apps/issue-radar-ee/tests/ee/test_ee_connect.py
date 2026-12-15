"""Connecting a repository in one call: ``POST /repos/connect``, its preview, and
the distinct causes a failed connect names (``ee_connect``, ``ee_setup_routes``).

The gateway, its auth and the fake GitLab are those of ``test_ee_setup_routes``;
every answer passes through its ``call``, which fails the test when a secret
appears in it. GitHub is tested on hand-written API answers only.
"""

from __future__ import annotations

import json
import logging
import stat
import urllib.error

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_connect,
    ee_creds,
    ee_setup_routes,
    github_client,
    gitlab_client,
    identity,
    provider,
    store,
)
from kirocrew_ee.issue_radar.backend.errors import (
    ProviderCliError,
    ProviderPermissionError,
    ProviderSetupError,
)

from . import test_ee_setup_routes as base
from .test_ee_setup_routes import BOTS, FORGE, HOST, PATHS, _setup_stand, gw, run  # noqa: F401 - gw is a fixture

CALC = f"https://{HOST}/ee-probe/calc"
KABOO = f"https://{HOST}/ee-probe/ka-boo"
OP = "glpat-op-0001"
BAD = "glpat-bad-9999"  # a token the fake forge does not know


@pytest.fixture
def cgw(gw, monkeypatch):  # noqa: F811
    """``gw`` plus a disconnect that undoes the fake connect, the connected list,
    and Kiro Crew's vault in a folder of the test."""
    import kiro_crew.config.paths as paths

    vault_home = gw.tmp / "kc-home"
    vault_home.mkdir()
    monkeypatch.setattr(paths, "config_dir", lambda: vault_home)
    gw.vault_home = vault_home
    monkeypatch.setattr(
        store, "remove_connected_repo",
        lambda owner, repo, *, provider="", host="", **_kw: gw.connected.discard((host, owner, repo)),
    )
    monkeypatch.setattr(
        store, "list_connected_repos",
        lambda root=None: [{"provider": "github" if h == "github.com" else "gitlab", "host": h, "owner": o, "repo": r}
                           for h, o, r in sorted(gw.connected)],
    )
    return gw


def _leaks(caplog, secrets) -> list[str]:
    """Log records that carry a secret, in the message or in a traceback."""
    out = []
    for r in caplog.records:
        text = r.getMessage() + (r.exc_text or "") + (logging.Formatter().formatException(r.exc_info) if r.exc_info else "")
        if any(s in text for s in secrets):
            out.append(r.name)
    return out


def _secrets(monkeypatch, *more):
    """Tell ``call`` (and this file's own checks) about more secret values."""
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, *more))


def _roles(g) -> dict:
    return json.loads(g.roles_file.read_text()) if g.roles_file.exists() else ee_creds.empty_roles()


def _secret_files() -> list[str]:
    d = ee_creds.secrets_dir()
    return sorted(p.name for p in d.iterdir()) if d.exists() else []


def _vault(g) -> dict[str, str]:
    """Every entry of the test's vault, revealed."""
    from kiro_crew.secrets import SecretVault

    v = SecretVault(g.vault_home)
    return {name: v.get(name).reveal() for name in v.list_names()}


def _nothing_written(g) -> bool:
    roles = _roles(g)
    return not (roles["forges"] or roles["credentials"] or roles["bindings"] or _secret_files() or g.connected
                or _vault(g))


def _failing(monkeypatch, exc, *, member=None):
    """The project read fails with *exc*; *member*: the account's level in the group, or 404."""
    real = gitlab_client._glab_api

    def glab_api(path, *, host, **kw):
        if "/members/all/" in path:
            if member is None:
                raise ProviderCliError("glab api failed: HTTP 404 Not Found")
            return {"access_level": member}
        if path.startswith("projects/"):
            raise exc
        return real(path, host=host, **kw)

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)


async def _forge_with_operator(call):
    await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
    await call("POST", "/credentials/stand-operator/secret", {"value": OP})
    await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"}})


# --------------------------------------------------------------- B1: codes


NOT_FOUND = "glab api failed: HTTP 404 Not Found"


@pytest.mark.parametrize(("exc", "member", "status", "code"), [
    (ProviderCliError("glab api failed: 401 Unauthorized"), None, 400, "credential_rejected"),
    (ProviderPermissionError("glab api was forbidden: 403 Forbidden - insufficient_scope"), None, 400, "credential_rejected"),
    (ProviderSetupError("the `glab` CLI is not authenticated", reason="not_authenticated"), None, 400, "credential_rejected"),
    (ProviderCliError(NOT_FOUND), None, 404, "repo_not_visible"),
    (ProviderCliError(NOT_FOUND), 5, 404, "repo_not_visible"),  # Minimal Access sees no project
    (ProviderCliError(NOT_FOUND), 30, 404, "repo_not_found"),
    (ProviderCliError("glab api failed: HTTP 502 Bad Gateway"), None, 502, "forge_error"),
    (ProviderCliError("`glab` timed out after 20s"), None, 502, "forge_error"),
    (ProviderSetupError("the `glab` CLI is not installed", reason="not_installed"), None, 502, "forge_error"),
])
def test_a_failed_binding_connect_names_its_cause(cgw, monkeypatch, exc, member, status, code):
    async def flow(call):
        await _forge_with_operator(call)
        _failing(monkeypatch, exc, member=member)
        return await call("PUT", "/bindings/b", {"forge": "stand", "project": "ee-probe/calc"}, status=status)

    out = run(flow)
    assert out["error"] == code
    assert "ee-probe/calc" in out["message"]
    assert not cgw.connected and _roles(cgw)["bindings"] == {}


def test_a_missing_repository_in_the_accounts_own_namespace_is_not_found(cgw, monkeypatch):
    async def flow(call):
        await _forge_with_operator(call)
        _failing(monkeypatch, ProviderCliError(NOT_FOUND))
        return await call("PUT", "/bindings/b", {"forge": "stand", "project": "EE-Operator/notes"}, status=404)

    out = run(flow)
    assert out["error"] == "repo_not_found" and "as ee-operator" in out["message"]


def test_a_host_that_is_not_allowed_is_forge_unsupported(cgw, monkeypatch):
    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset())
        return await call("PUT", "/bindings/b", {"forge": "stand", "project": "ee-probe/calc"}, status=400)

    assert run(flow)["error"] == "forge_unsupported"


@pytest.mark.parametrize(("text", "login", "code"), [
    ("could not read octo/app (exit 1): gh: Not Found (HTTP 404)", "someone", "repo_not_visible"),
    # The account's own namespace too: a token limited to other repositories gets 404 there.
    ("could not read octo/app (exit 1): gh: Not Found (HTTP 404)", "Octo", "repo_not_visible"),
    ("could not read octo/app (exit 1): gh: API rate limit exceeded for user ID 1. (HTTP 403)", "someone", "forge_error"),
    ("could not read octo/app (exit 1): gh: Resource protected by organization SAML enforcement (HTTP 403)", "someone", "credential_rejected"),
    ("could not read octo/app (exit 1): GraphQL: Could not resolve to a Repository", "someone", "repo_not_visible"),
    ("could not read octo/app (exit 1): gh: Bad credentials (HTTP 401)", "someone", "credential_rejected"),
    ("GitHub call refused for role operator: credential_unreadable: gh-op: no such file", "someone", "credential_unreadable"),
    ("could not read octo/app (exit 1): dial tcp: i/o timeout", "someone", "forge_error"),
    # A number in the repository's own name is not a status.
    ("could not read octo/401 (exit 1): gh: Bad Gateway (HTTP 502)", "someone", "forge_error"),
    ("glab api projects/octo%2F404 failed (exit 1): 500 Internal Server Error", "someone", "forge_error"),
])
def test_github_connect_failures_map_the_same_way(monkeypatch, text, login, code):
    # Hand-written gh answers; not verified live on GitHub.
    monkeypatch.setattr(github_client, "get_current_login", lambda **_kw: login)
    key = provider.RepoKey(provider="github", host="github.com", owner="octo", repo="app")
    assert ee_setup_routes._connect_failure(ProviderCliError(text), key).code == code


# ------------------------------------------------------------- B2: connect


def test_the_first_repository_connects_with_the_operators_token(cgw, caplog):
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        # Pasted with blanks around it, as from a web page.
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": f"  {OP}\n"})

    out = run(flow)
    assert out == {"binding": "ee-probe-calc",
                   "repo": {"provider": "gitlab", "host": HOST, "owner": "ee-probe", "repo": "calc"}}
    roles = _roles(cgw)
    fid = "gitlab-stand-test"
    assert roles["forges"][fid] == {"kind": "gitlab", "host": HOST, "fallback": "none",
                                    "roles": {"operator": f"{fid}-operator"}}
    assert roles["bindings"]["ee-probe-calc"] == {"forge": fid, "project": "ee-probe/calc", "roles": {},
                                                  "crews": {}, "authors": {},
                                                  # when it was connected (GET /repos/state, connected_at)
                                                  "created_at": "2026-11-08T00:00:00+00:00",
                                                  # #568: a new repository merges and triages nowhere yet
                                                  "merger_off": True, "triager_off": True}
    # A person's token: in Kiro Crew's vault, which a crew's sandbox does not show,
    # and in no file under secrets/ (crews read those).
    assert roles["credentials"][f"{fid}-operator"] == {"kind": "crew-vault", "name": "IR_EE_GITLAB_STAND_TEST_OPERATOR"}
    assert _vault(cgw) == {"IR_EE_GITLAB_STAND_TEST_OPERATOR": OP}
    assert _secret_files() == []
    assert (HOST, "ee-probe", "calc") in cgw.connected
    # The repository was read as the operator, with the token just given.
    assert ("operator", "projects/ee-probe%2Fcalc") in cgw.calls
    assert identity.binding_for(HOST, "ee-probe/calc") == "ee-probe-calc"
    assert _leaks(caplog, base.SECRETS) == []


def test_a_second_repository_reuses_the_code_hosts_accounts(cgw):
    async def flow(call):
        await _setup_stand(call)
        before = _roles(cgw)
        out = await call("POST", "/repos/connect", {"url": KABOO})
        again = await call("POST", "/repos/connect", {"url": KABOO}, status=409)
        return before, out, again

    before, out, again = run(flow)
    after = _roles(cgw)
    assert out["binding"] == "ee-probe-ka-boo" and again["error"] == "already_connected"
    assert after["credentials"] == before["credentials"] and after["forges"] == before["forges"]
    assert after["bindings"]["stand-calc"] == before["bindings"]["stand-calc"]
    assert after["bindings"]["ee-probe-ka-boo"]["forge"] == "stand"
    # No role of its own: the forge's operator and automation apply to it.
    assert identity.resolve(after, HOST, "automation", "ee-probe-ka-boo") == "stand-automation"


def test_a_repository_connected_without_a_binding_gets_one(cgw):
    async def flow(call):
        await _setup_stand(call)
        cgw.connected.add((HOST, "ee-probe", "ka-boo"))  # the upstream dialog: POST /connect
        assert identity.binding_for(HOST, "ee-probe/ka-boo") is None
        return await call("POST", "/repos/connect", {"url": KABOO})

    assert run(flow)["binding"] == "ee-probe-ka-boo"
    assert identity.binding_for(HOST, "ee-probe/ka-boo") == "ee-probe-ka-boo"


def test_every_repository_has_a_fallback_turn_once_a_day_and_a_stored_value_stays(cgw):
    """#611 (reverses one line of #477): the store's default is 86400, so a repository
    connected before #477, with no settings file, gets one fallback turn a day too. A value a
    person stored is kept, and connecting writes no settings file."""
    from kirocrew_ee.issue_radar.backend import crew_runtime_session, crew_store

    root = store.provider_root(root=None, provider="gitlab", host=HOST)

    async def flow(call):
        await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP})
        cgw.connected.add((HOST, "ee-probe", "ka-boo"))  # the upstream dialog: POST /connect
        await call("POST", "/repos/connect", {"url": KABOO})

    run(flow)
    assert not crew_store.settings_path("ee-probe", "calc", root).is_file()
    assert crew_store.read_settings("ee-probe", "calc", root)["crew_idle_secs"] == 86400
    assert crew_store.read_settings("ee-probe", "ka-boo", root)["crew_idle_secs"] == 86400
    assert crew_store.DEFAULT_SETTINGS["crew_idle_secs"] == 86400 == crew_runtime_session.DEFAULT_IDLE_SECS
    crew_store.write_settings("ee-probe", "ka-boo", {"crew_idle_secs": 300}, root)
    assert crew_store.read_settings("ee-probe", "ka-boo", root)["crew_idle_secs"] == 300


def test_a_bound_repository_that_was_disconnected_connects_again_unchanged(cgw):
    async def flow(call):
        await _setup_stand(call)
        before = _roles(cgw)["bindings"]
        cgw.connected.clear()
        out = await call("POST", "/repos/connect", {"url": CALC})
        return before, out

    before, out = run(flow)
    assert out["binding"] == "stand-calc" and (HOST, "ee-probe", "calc") in cgw.connected
    assert _roles(cgw)["bindings"] == before


def test_a_refused_token_leaves_nothing_behind(cgw, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    _secrets(monkeypatch, BAD)

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": BAD}, status=400)

    assert run(flow)["error"] == "credential_rejected"
    assert _nothing_written(cgw)
    assert not (cgw.roles_file.parent / "token-scopes.json").exists()
    assert _leaks(caplog, [BAD]) == []


def test_a_good_token_that_cannot_see_the_repository_leaves_nothing_behind(cgw, monkeypatch):
    _failing(monkeypatch, ProviderCliError(NOT_FOUND))

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP}, status=404)

    assert run(flow)["error"] == "repo_not_visible"
    assert _nothing_written(cgw)
    assert ee_connect._read_scopes() == {}


def test_a_refused_new_token_keeps_the_working_one(cgw, monkeypatch):
    _secrets(monkeypatch, BAD)

    async def flow(call):
        await _setup_stand(call)
        before = _roles(cgw)
        files = _secret_files()
        out = await call("POST", "/repos/connect", {"url": KABOO, "operator_token": BAD}, status=400)
        return before, files, out

    before, files, out = run(flow)
    assert out["error"] == "credential_rejected"
    assert _roles(cgw) == before and _secret_files() == files
    assert (ee_creds.secrets_dir() / "stand-operator").read_text() == OP


def test_a_new_token_replaces_the_operators_old_one(cgw, monkeypatch):
    new = "glpat-op2-0012"
    monkeypatch.setitem(FORGE, new, ("ee-operator", 1, 50))
    _secrets(monkeypatch, new)

    async def flow(call):
        await _setup_stand(call)
        return await call("POST", "/repos/connect", {"url": KABOO, "operator_token": new})

    run(flow)
    roles = _roles(cgw)
    assert roles["forges"]["stand"]["roles"] == {"operator": "stand-operator-2", "automation": "stand-automation"}
    assert "stand-operator" not in roles["credentials"] and "stand-operator" not in _secret_files()
    assert _vault(cgw) == {"IR_EE_STAND_OPERATOR_2": new} and "stand-operator-2" not in _secret_files()


def test_a_replaced_vault_token_leaves_the_vault(cgw, monkeypatch):
    new = "glpat-op2-0012"
    monkeypatch.setitem(FORGE, new, ("ee-operator", 1, 50))
    _secrets(monkeypatch, new)

    async def flow(call):
        await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP})
        await call("POST", "/repos/connect", {"url": KABOO, "operator_token": new})
        return await call("GET", "/setup/check"), await call("POST", "/bindings/ee-probe-ka-boo/verify")

    check, verify = run(flow)
    assert _vault(cgw) == {"IR_EE_GITLAB_STAND_TEST_OPERATOR_2": new}
    assert "operator_secret_crew_readable" not in {w["code"] for w in check["warnings"]}
    # The gateway itself reads the vault: the operator still signs in.
    assert {e["role"]: e.get("login") for e in verify["roles"]}["operator"] == "ee-operator"


def test_the_vault_entry_of_another_role_is_never_overwritten_or_removed(cgw, monkeypatch):
    # The merger's secret was put under the very name a new operator reference would get.
    from kiro_crew.secrets import SecretVault

    mine, theirs = "IR_EE_STAND_OPERATOR_2", "glpat-mrg-0005"
    _secrets(monkeypatch, BAD)

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/stand-merger/secret", {"value": theirs, "vault": mine})
        SecretVault(cgw.vault_home).set_sync("IR_EE_STAND_OPERATOR_3", "by hand, named by nothing")
        await call("POST", "/repos/connect", {"url": KABOO, "operator_token": BAD}, status=400)
        after_refusal = _vault(cgw)
        await call("POST", "/repos/connect", {"url": KABOO, "operator_token": OP})
        return after_refusal

    after_refusal = run(flow)
    kept = {mine: theirs, "IR_EE_STAND_OPERATOR_3": "by hand, named by nothing"}
    assert after_refusal == kept
    # The new operator got a name nothing else used; the two entries are as they were.
    assert _vault(cgw) == {**kept, "IR_EE_STAND_OPERATOR_4": OP}
    assert _roles(cgw)["forges"]["stand"]["roles"]["operator"] == "stand-operator-4"


def test_a_replaced_operators_hand_made_vault_entry_is_left_alone(cgw, monkeypatch):
    from kiro_crew.secrets import SecretVault

    new = "glpat-op2-0012"
    monkeypatch.setitem(FORGE, new, ("ee-operator", 1, 50))
    _secrets(monkeypatch, new)

    async def flow(call):
        await _setup_stand(call)
        SecretVault(cgw.vault_home).set_sync("IR_EE_MY_TOKEN", OP)
        await call("PUT", "/credentials/stand-operator", {"kind": "crew-vault", "name": "IR_EE_MY_TOKEN"})
        return await call("POST", "/repos/connect", {"url": KABOO, "operator_token": new})

    run(flow)
    assert _vault(cgw) == {"IR_EE_MY_TOKEN": OP, "IR_EE_STAND_OPERATOR_2": new}
    assert "stand-operator" not in _roles(cgw)["credentials"]


def test_a_good_new_token_that_cannot_see_the_repository_puts_the_old_operator_back(cgw, monkeypatch):
    new = "glpat-op2-0012"
    monkeypatch.setitem(FORGE, new, ("ee-other-person", 12, 30))
    _secrets(monkeypatch, new)

    async def flow(call):
        await _setup_stand(call)
        before = _roles(cgw)
        _failing(monkeypatch, ProviderCliError(NOT_FOUND))
        out = await call("POST", "/repos/connect", {"url": KABOO, "operator_token": new}, status=404)
        return before, out

    before, out = run(flow)
    assert out["error"] == "repo_not_visible"
    assert _roles(cgw) == before and _vault(cgw) == {}


def test_without_a_vault_the_token_is_a_file_and_the_check_warns(cgw, monkeypatch):
    monkeypatch.setattr(ee_connect, "_has_vault", lambda: False)

    async def flow(call):
        await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP})
        return await call("GET", "/setup/check")

    check = run(flow)
    secret = ee_creds.secrets_dir() / "gitlab-stand-test-operator"
    assert secret.read_text() == OP and stat.S_IMODE(secret.stat().st_mode) == 0o600 and _vault(cgw) == {}
    notes = [w for w in check["warnings"] if w["code"] == "operator_secret_crew_readable"]
    assert len(notes) == 1 and "approve its own merge request as you" in notes[0]["detail"]


def test_a_token_left_off_this_gateway_on_purpose_is_not_replaced_by_a_connect(cgw):
    async def flow(call):
        await _setup_stand(call)
        roles = _roles(cgw)
        roles["credentials"]["stand-operator"] = {"kind": "not-carried"}  # as an ee-config bundle leaves it
        cgw.roles_file.write_text(json.dumps(roles))
        (ee_creds.secrets_dir() / "stand-operator").unlink()
        before = _roles(cgw)
        preview = await call("POST", "/repos/connect/preview", {"url": KABOO})
        refused = await call("POST", "/repos/connect", {"url": KABOO, "operator_token": OP}, status=409)
        same = _roles(cgw) == before and _vault(cgw) == {}
        return preview, refused, same, await call("POST", "/repos/connect", {"url": KABOO})

    preview, refused, same, plain = run(flow)
    assert preview["operator"] == {"login": None, "not_carried": True}
    assert refused["error"] == "credential_not_carried" and "on purpose" in refused["message"] and same
    # Without a token the connect works: the read runs as the app's automation account.
    assert plain["binding"] == "ee-probe-ka-boo" and ("automation", "projects/ee-probe%2Fka-boo") in cgw.calls
    assert _roles(cgw)["credentials"]["stand-operator"] == {"kind": "not-carried"}


def test_a_bindings_own_operator_left_off_on_purpose_counts_too(cgw):
    async def flow(call):
        await _setup_stand(call)
        roles = _roles(cgw)
        roles["credentials"]["calc-operator"] = {"kind": "not-carried"}
        roles["bindings"]["stand-calc"]["roles"]["operator"] = "calc-operator"
        cgw.roles_file.write_text(json.dumps(roles))
        cgw.connected.clear()  # bound, disconnected: a connect of it would take a token
        return (await call("POST", "/repos/connect/preview", {"url": CALC}),
                await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP}, status=409),
                await call("POST", "/repos/connect/preview", {"url": KABOO}))

    own, refused, other = run(flow)
    assert own["operator"] == {"login": None, "not_carried": True} and refused["error"] == "credential_not_carried"
    assert other["operator"] == {"login": "ee-operator", "reaches": True}  # another repository of the forge is not affected


@pytest.mark.parametrize("username", ["group_7_bot_ab12", "project_9_bot_cd34"])
def test_an_access_tokens_bot_cannot_be_the_operator(cgw, monkeypatch, username):
    tok = "glpat-gbot-0021"
    monkeypatch.setitem(FORGE, tok, (username, 9, 30))
    monkeypatch.setitem(BOTS, tok, (username, "EE automation"))
    _secrets(monkeypatch, tok)

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": tok}, status=400)

    out = run(flow)
    assert out["error"] == "config_invalid" and "person" in out["message"]
    assert _nothing_written(cgw) and ee_connect._read_scopes() == {}


def test_a_machine_roles_account_cannot_be_the_operator(cgw, monkeypatch):
    twin = "glpat-auto2-0031"  # another token of the automation account
    monkeypatch.setitem(FORGE, twin, ("ee-automation", 2, 30))
    _secrets(monkeypatch, twin)

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/stand-automation/verify", {"forge": "stand"})  # its login is known
        before = _roles(cgw)
        out = await call("POST", "/repos/connect", {"url": KABOO, "operator_token": twin}, status=400)
        return before, out

    before, out = run(flow)
    assert out["error"] == "config_invalid" and "automation" in out["message"]
    assert _roles(cgw) == before and "stand-operator-2" not in _secret_files()


@pytest.mark.parametrize("url", [f"https://{HOST}/EE-Probe/Calc", f"https://{HOST}/ee-probe/CALC.git"])
def test_another_letter_case_of_a_connected_repository_is_that_repository(cgw, url):
    async def flow(call):
        await _setup_stand(call)
        again = await call("POST", "/repos/connect", {"url": url}, status=409)
        preview = await call("POST", "/repos/connect/preview", {"url": url})
        cgw.connected.clear()
        cgw.connected.add((HOST, "ee-probe", "ka-boo"))  # connected the old way
        other = await call("POST", "/repos/connect", {"url": f"https://{HOST}/EE-PROBE/KA-BOO"})
        back = await call("POST", "/repos/connect", {"url": url})  # bound, disconnected: the binding's spelling
        return again, preview, other, back

    again, preview, other, back = run(flow)
    assert again["error"] == "already_connected"
    assert (preview["project"], preview["already_connected"]) == ("ee-probe/calc", True)
    assert other["repo"]["owner"] == "ee-probe" and other["repo"]["repo"] == "ka-boo"
    assert back["binding"] == "stand-calc"
    assert cgw.connected == {(HOST, "ee-probe", "ka-boo"), (HOST, "ee-probe", "calc")}


def test_an_undo_step_that_fails_does_not_hide_the_error_or_stop_the_others(cgw, monkeypatch, caplog):
    _failing(monkeypatch, ProviderCliError(NOT_FOUND))

    def broken(*_a, **_kw):
        raise OSError("disk")

    monkeypatch.setattr(store, "remove_connected_repo", broken)

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP}, status=404)

    assert run(flow)["error"] == "repo_not_visible"
    assert _nothing_written(cgw)  # the credential and the forge were still removed
    assert any("could not be removed" in r.getMessage() for r in caplog.records)
    assert _leaks(caplog, base.SECRETS) == []


def test_a_failed_cleanup_of_the_replaced_token_does_not_fail_the_connect(cgw, monkeypatch):
    new = "glpat-op2-0012"
    monkeypatch.setitem(FORGE, new, ("ee-operator", 1, 50))
    _secrets(monkeypatch, new)

    def broken(_ref):
        raise OSError("disk")

    async def flow(call):
        await _setup_stand(call)
        monkeypatch.setattr(ee_setup_routes, "delete_credential", broken)
        return await call("POST", "/repos/connect", {"url": KABOO, "operator_token": new})

    assert run(flow)["binding"] == "ee-probe-ka-boo"


def test_a_failed_save_after_the_connect_disconnects_the_repository_again(cgw, monkeypatch):
    real = ee_setup_routes.put_binding

    def put_binding(bid, body):
        real(bid, body)
        raise ee_setup_routes.SetupError(400, "config_invalid", "changed meanwhile")

    async def flow(call):
        await _setup_stand(call)
        monkeypatch.setattr(ee_setup_routes, "put_binding", put_binding)
        return await call("POST", "/repos/connect", {"url": KABOO}, status=400)

    assert run(flow)["error"] == "config_invalid"
    assert (HOST, "ee-probe", "ka-boo") not in cgw.connected and (HOST, "ee-probe", "calc") in cgw.connected


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
@pytest.mark.parametrize("path", ["/repos/connect", "/repos/connect/preview"])
def test_only_the_owner_connects_or_previews(cgw, caller, path):
    async def flow(call):
        return await call("POST", path, {"url": CALC, "operator_token": OP}, caller=caller, status=403)

    out = run(flow)
    assert "owner_only" in (out.get("code"), out.get("error"))
    assert not cgw.roles_file.exists() and not ee_creds.secrets_dir().exists() and not cgw.connected


def test_connect_needs_json_and_knows_its_fields(cgw):
    async def flow(call):
        return (
            await call("POST", "/repos/connect", {"url": CALC}, content_type="text/plain", status=415),
            await call("POST", "/repos/connect", {"url": CALC, "token": OP}, status=400),
            await call("POST", "/repos/connect", {"url": CALC, "operator_token": ""}, status=400),
            await call("POST", "/repos/connect", {"url": CALC, "operator_token": f"{OP} {OP}"}, status=400),
            await call("POST", "/repos/connect", {"url": CALC, "operator_token": 7}, status=400),
            await call("POST", "/repos/connect", {}, status=400),
        )

    out = run(flow)
    assert [o["error"] for o in out] == ["json_required", *["bad_request"] * 5]
    assert not cgw.roles_file.exists()


def test_the_token_is_in_no_log_answer_or_address(cgw, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    urls: list[str] = []
    real = ee_setup_routes._http_get

    def http_get(url, headers):
        urls.append(url)
        return real(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    _secrets(monkeypatch, BAD)

    async def flow(call):
        await call("POST", "/repos/connect", {"url": CALC, "operator_token": BAD}, status=400)
        await call("POST", "/repos/connect", {"url": f"https://oauth2:{OP}@{HOST}/ee-probe/calc"}, status=400)
        await call("POST", "/repos/connect", {"url": f"{CALC}?private_token={OP}"}, status=400)
        await call("POST", "/repos/connect", {"url": f"{CALC}?private_token=hunter2", "operator_token": OP})
        await call("POST", "/repos/connect/preview", {"url": KABOO})

    run(flow)  # `call` fails on a secret in any answer
    assert urls and not [u for u in urls if any(s in u for s in base.SECRETS)]
    assert not [p for _role, p in cgw.calls if any(s in p for s in base.SECRETS)]
    assert _leaks(caplog, base.SECRETS) == []
    for name in ("roles.json", "token-scopes.json"):
        text = (cgw.roles_file.parent / name).read_text()
        assert not any(s in text for s in base.SECRETS)


@pytest.mark.parametrize(("url", "project"), [
    (f"https://{HOST}/ee-probe/calc.git", "ee-probe/calc"),
    (f"https://{HOST}/ee-probe/calc/", "ee-probe/calc"),
    (f"https://{HOST.upper()}/ee-probe/calc", "ee-probe/calc"),
    (f"https://{HOST}:443/ee-probe/calc", "ee-probe/calc"),
    (f"  https://{HOST}/ee-probe/calc  ", "ee-probe/calc"),
    (f"https://{HOST}/ee-probe/tools/sub/calc", "ee-probe/tools/sub/calc"),
    (f"https://{HOST}/ee-probe/calc/-/issues/3", "ee-probe/calc"),
    (f"https://{HOST}/ee-probe/calc?tab=readme#top", "ee-probe/calc"),
])
def test_odd_addresses_of_one_repository_connect_it(cgw, url, project):
    async def flow(call):
        return await call("POST", "/repos/connect", {"url": url, "operator_token": OP})

    out = run(flow)
    assert (out["repo"]["host"], f"{out['repo']['owner']}/{out['repo']['repo']}") == (HOST, project)
    assert _roles(cgw)["bindings"][out["binding"]]["project"] == project


@pytest.mark.parametrize(("url", "code", "preview"), [
    (f"git@{HOST}:ee-probe/calc.git", "bad_request", 400),
    (f"ssh://git@{HOST}/ee-probe/calc.git", "bad_request", 400),
    (f"http://{HOST}/ee-probe/calc", "bad_request", 400),
    (f"https://{HOST}/ee-probe", "bad_request", 400),
    (f"https://{HOST}/ee-probe/../calc", "bad_request", 400),
    (f"https://oauth2:{OP}@{HOST}/ee-probe/calc", "bad_request", 400),
    (f"https://{HOST}/ee-probe/{OP}", "bad_request", 400),
    ("https://github.com:8443/octo/app", "bad_request", 400),
    ("https://gitlab.com:8443/group/project", "bad_request", 400),
    ("https://gitl\u0430b.com/group/project", "bad_request", 400),  # a Cyrillic "a": not ASCII
    ("https://gitl\u00e4b.example.com/group/project", "bad_request", 400),
    ("", "bad_request", 400),
    (7, "bad_request", 400),
    ("https://dev.azure.com/org/project/_git/repo", "forge_unsupported", 400),
    # A host that is not allowed: the preview answers (host_allowed false), the connect refuses.
    (f"https://{HOST}:8443/ee-probe/calc", "forge_unsupported", 200),  # the allowlist names no port
    ("https://gitlab.other.example/ee-probe/calc", "forge_unsupported", 200),
])
def test_addresses_that_are_refused_write_nothing(cgw, url, code, preview):
    async def flow(call):
        return (await call("POST", "/repos/connect", {"url": url, "operator_token": OP}, status=400),
                await call("POST", "/repos/connect/preview", {"url": url}, status=preview))

    out, seen = run(flow)
    assert out["error"] == code
    assert seen.get("error", code) == code and seen.get("host_allowed", False) is False
    assert not cgw.roles_file.exists() and not ee_creds.secrets_dir().exists() and not cgw.connected
    assert cgw.calls == []


def test_a_look_alike_host_is_answered_exactly_as_it_will_be_called(cgw):
    async def flow(call):
        return (await call("POST", "/repos/connect/preview", {"url": "https://GitLab.com.Attacker.example/g/p"}),
                await call("POST", "/repos/connect/preview", {"url": "https://xn--gitlb-9ua.example.com/g/p"}))

    spoof, puny = run(flow)
    assert (spoof["host"], spoof["host_allowed"]) == ("gitlab.com.attacker.example", False)
    assert (puny["host"], puny["host_allowed"]) == ("xn--gitlb-9ua.example.com", False)


def test_a_host_with_a_port_is_its_own_allowed_address(cgw, monkeypatch):
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, f"{HOST}:8443"}))

    async def flow(call):
        return await call("POST", "/repos/connect/preview", {"url": f"https://{HOST}:8443/ee-probe/calc"})

    out = run(flow)
    assert (out["host"], out["host_allowed"], out["forge"]) == (f"{HOST}:8443", True, None)


def test_a_forge_of_another_kind_on_the_host_is_refused(cgw):
    cgw.roles_file.parent.mkdir(parents=True)
    cgw.roles_file.write_text(json.dumps({**ee_creds.empty_roles(), "forges": {"odd": {"kind": "github", "host": HOST}}}))

    async def flow(call):
        return (await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP}, status=409),
                await call("POST", "/repos/connect/preview", {"url": CALC}, status=409))

    assert [o["error"] for o in run(flow)] == ["config_invalid", "config_invalid"]
    assert _secret_files() == [] and not cgw.connected


def test_github_connects_through_the_same_call(cgw, monkeypatch):
    # Hand-written API answers; not verified live on GitHub.
    pat = "ghp_" + "operator" + "0" * 28
    _secrets(monkeypatch, pat)

    def http_get(url, headers):
        assert url == "https://api.github.com/user" and headers["Authorization"] == f"Bearer {pat}"
        return 200, {}, json.dumps({"login": "octo-operator", "name": "Octo"}).encode()

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    monkeypatch.setattr(github_client, "verify_repo_access",
                        lambda owner, repo, **_kw: {"full_name": f"{owner}/{repo}", "permissions": {"push": True}})

    async def flow(call):
        out = await call("POST", "/repos/connect", {"url": "https://github.com/Octo/App.git", "operator_token": pat})
        return out, await call("POST", "/repos/connect/preview", {"url": "https://github.com/octo/other"})

    out, preview = run(flow)
    assert out == {"binding": "octo-app", "repo": {"provider": "github", "host": "github.com", "owner": "Octo", "repo": "App"}}
    assert _roles(cgw)["forges"]["github-com"]["roles"] == {"operator": "github-com-operator"}
    assert preview["operator"] == {"login": "octo-operator", "reaches": True} and preview["forge"] == "github-com"


# ------------------------------------------------------------- B3: preview


def _bot(monkeypatch, token, username, where, path):
    monkeypatch.setitem(FORGE, token, (username, 9, 30))
    monkeypatch.setitem(BOTS, token, (username, "EE automation"))
    if path:
        monkeypatch.setitem(PATHS, where, path)
    _secrets(monkeypatch, token)


async def _forge_with_automation(call, token):
    await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
    await call("POST", "/credentials/stand-operator/secret", {"value": OP})
    await call("POST", "/credentials/stand-automation/secret", {"value": token})
    await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST,
                                        "roles": {"operator": "stand-operator", "automation": "stand-automation"}})


async def _preview(call, project):
    out = await call("POST", "/repos/connect/preview", {"url": f"https://{HOST}/{project}"})
    return out["roles"][0]


def test_preview_lists_the_forges_accounts_and_people_reach_everything(cgw):
    async def flow(call):
        await _setup_stand(call)
        return (await call("POST", "/repos/connect/preview", {"url": KABOO}),
                await call("POST", "/repos/connect/preview", {"url": CALC}))

    new, old = run(flow)
    assert new == {"host": HOST, "project": "ee-probe/ka-boo", "forge": "stand", "host_allowed": True,
                   "operator": {"login": "ee-operator", "reaches": True}, "already_connected": False,
                   "roles": [{"role": "automation", "login": "ee-automation", "reaches": True, "scope": "user"}]}
    assert old["already_connected"] is True


def test_preview_reads_the_repository_with_the_persons_stored_token(cgw):
    """#679: the person's row is the repository read with their own token, as the
    connect reads it, and not only the stored login."""
    async def flow(call):
        await _forge_with_operator(call)
        cgw.calls.clear()
        return await call("POST", "/repos/connect/preview", {"url": KABOO})

    assert run(flow)["operator"] == {"login": "ee-operator", "reaches": True}
    assert (identity.OPERATOR, "projects/ee-probe%2Fka-boo") in cgw.calls


@pytest.mark.parametrize(("exc", "reaches"), [
    (ProviderCliError(NOT_FOUND), False),  # a repository this token may not see
    (ProviderCliError("glab api failed: 401 Unauthorized"), False),  # the code host refuses the token
    (ProviderCliError("glab api failed: HTTP 502 Bad Gateway"), None),  # not known: never a guess
    (ProviderSetupError("the `glab` CLI is not installed", reason="not_installed"), None),
])
def test_preview_says_when_the_persons_token_does_not_reach_the_repository(cgw, monkeypatch, exc, reaches):
    """#679: the cold run's second repository: the stored token cannot see it, so the
    dialog must not mark it as reaching it."""
    async def flow(call):
        await _forge_with_operator(call)
        _failing(monkeypatch, exc)
        return await call("POST", "/repos/connect/preview", {"url": KABOO})

    out = run(flow)
    assert out["operator"] == {"login": "ee-operator", "reaches": reaches}
    assert not cgw.connected and "ee-probe-ka-boo" not in _roles(cgw)["bindings"]  # a preview writes nothing


def test_preview_of_a_github_repository_the_persons_token_cannot_see(cgw, monkeypatch):
    # Hand-written API answers; not verified live on GitHub.
    from kirocrew_ee.issue_radar.backend.errors import ProviderNotFoundError

    pat = "github_pat_" + "operator" + "0" * 30
    _secrets(monkeypatch, pat)
    monkeypatch.setattr(ee_setup_routes, "_http_get",
                        lambda url, headers: (200, {}, json.dumps({"login": "octo-operator"}).encode()))
    seen: list[str] = []

    def verify(owner, repo, **_kw):
        seen.append(f"{owner}/{repo}")
        if repo == "first":
            return {"full_name": f"{owner}/{repo}", "permissions": {"push": True}}
        raise ProviderNotFoundError("gh api failed: HTTP 404: Not Found")

    monkeypatch.setattr(github_client, "verify_repo_access", verify)

    async def flow(call):
        await call("POST", "/repos/connect", {"url": "https://github.com/octo/first", "operator_token": pat})
        return await call("POST", "/repos/connect/preview", {"url": "https://github.com/migh/coldtest"})

    assert run(flow)["operator"] == {"login": "octo-operator", "reaches": False}
    assert seen[-1] == "migh/coldtest"


def test_preview_of_a_group_token_inside_and_outside_its_group(cgw, monkeypatch):
    tok = "glpat-gbot-0021"
    _bot(monkeypatch, tok, "group_7_bot_ab12", "groups/7", "EE-Probe")

    async def flow(call):
        await _forge_with_automation(call, tok)
        return [await _preview(call, p) for p in ("ee-probe/calc", "ee-probe/tools/sub/x", "other/calc", "ee-probe-2/calc")]

    rows = run(flow)
    assert rows[0] == {"role": "automation", "login": "group_7_bot_ab12", "reaches": True,
                       "scope": "group", "scoped_to": "EE-Probe"}
    assert [r["reaches"] for r in rows] == [True, True, False, False]
    assert {(r["scope"], r["scoped_to"]) for r in rows} == {("group", "EE-Probe")}


def test_preview_of_a_project_token_on_its_project_and_another(cgw, monkeypatch):
    tok = "glpat-pbot-0022"
    _bot(monkeypatch, tok, "project_9_bot_cd34", "projects/9", "ee-probe/calc")

    async def flow(call):
        await _forge_with_automation(call, tok)
        return [await _preview(call, p) for p in ("ee-probe/calc", "ee-probe/ka-boo", "ee-probe/calc/sub")]

    rows = run(flow)
    assert [r["reaches"] for r in rows] == [True, False, False]
    assert rows[1] == {"role": "automation", "login": "project_9_bot_cd34", "reaches": False,
                       "scope": "project", "scoped_to": "ee-probe/calc"}


@pytest.mark.parametrize("username", ["group_7_bot_ab12", "service_account_ci"])
def test_a_scope_that_cannot_be_read_is_unknown_not_a_guess(cgw, monkeypatch, username):
    tok = "glpat-ubot-0023"
    _bot(monkeypatch, tok, username, "groups/7", None)  # GET groups/7 answers 404

    async def flow(call):
        await _forge_with_automation(call, tok)
        return await _preview(call, "ee-probe/calc")

    assert run(flow) == {"role": "automation", "login": username, "reaches": False, "scope": "unknown"}


def test_an_unreadable_credential_is_unknown_and_the_preview_still_answers(cgw):
    async def flow(call):
        await _forge_with_automation(call, "glpat-auto-0002")
        (ee_creds.secrets_dir() / "stand-automation").unlink()
        (ee_creds.secrets_dir() / "stand-operator").unlink()
        return await call("POST", "/repos/connect/preview", {"url": CALC})

    out = run(flow)
    assert out["operator"] is None
    assert out["roles"] == [{"role": "automation", "login": None, "reaches": False, "scope": "unknown"}]


def test_the_scope_is_kept_at_verify_time_without_the_secret_and_forgotten_with_it(cgw, monkeypatch):
    tok, other = "glpat-gbot-0021", "glpat-pbot-0022"
    _bot(monkeypatch, tok, "group_7_bot_ab12", "groups/7", "ee-probe")
    _bot(monkeypatch, other, "project_9_bot_cd34", "projects/9", "ee-probe/calc")
    seen: list[str] = []
    real = ee_setup_routes._http_get

    def http_get(url, headers):
        seen.append(url)
        return real(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    scopes = cgw.roles_file.parent / "token-scopes.json"

    async def flow(call):
        await _forge_with_automation(call, tok)
        await call("POST", "/credentials/stand-automation/verify", {"forge": "stand"})
        kept = json.loads(scopes.read_text())["refs"]["stand-automation"]
        mode = stat.S_IMODE(scopes.stat().st_mode)
        await call("POST", "/credentials/stand-operator/verify", {"forge": "stand"})
        seen.clear()
        first = await _preview(call, "ee-probe/calc")
        quiet = list(seen)  # both accounts were verified: the preview calls nothing
        await call("POST", "/credentials/stand-automation/secret", {"value": other})
        forgotten = "stand-automation" not in json.loads(scopes.read_text())["refs"]
        return kept, mode, first, quiet, forgotten, await _preview(call, "ee-probe/calc")

    kept, mode, first, quiet, forgotten, second = run(flow)
    assert {k: kept[k] for k in ("host", "login", "kind", "scope", "scoped_to")} == {
        "host": HOST, "login": "group_7_bot_ab12", "kind": "group-token", "scope": "group", "scoped_to": "ee-probe"}
    assert mode == 0o600 and not any(s in scopes.read_text() for s in base.SECRETS)
    assert first["scope"] == "group" and quiet == [] and forgotten
    assert (second["login"], second["scope"], second["scoped_to"]) == ("project_9_bot_cd34", "project", "ee-probe/calc")


def test_preview_of_a_host_that_is_not_allowed_calls_nothing(cgw):
    async def flow(call):
        await _setup_stand(call)
        cgw.calls.clear()
        return await call("POST", "/repos/connect/preview", {"url": "https://GitLab.Other.example/team/app.git"})

    assert run(flow) == {"host": "gitlab.other.example", "project": "team/app", "forge": None, "host_allowed": False,
                         "operator": None, "roles": [], "already_connected": False}
    assert cgw.calls == []


def test_a_fine_grained_github_token_has_an_unknown_scope(cgw, monkeypatch):
    # Hand-written API answers; not verified live on GitHub.
    fine = "github_pat_" + "fine" + "0" * 30
    classic = "ghp_" + "classic" + "0" * 29
    _secrets(monkeypatch, fine, classic)
    monkeypatch.setattr(ee_setup_routes, "_http_get",
                        lambda url, headers: (200, {}, json.dumps({"login": "octo-bot"}).encode()))

    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("POST", "/credentials/gh-auto/secret", {"value": fine})
        await call("POST", "/credentials/gh-triage/secret", {"value": classic})
        await call("PUT", "/forges/gh", {"kind": "github", "roles": {"automation": "gh-auto", "triager": "gh-triage"}})
        return await call("POST", "/repos/connect/preview", {"url": "https://github.com/octo/app"})

    assert run(flow)["roles"] == [
        {"role": "automation", "login": "octo-bot", "reaches": False, "scope": "unknown"},
        {"role": "triager", "login": "octo-bot", "reaches": True, "scope": "user"}]


@pytest.mark.parametrize(("answer", "row"), [
    ({"id": 34}, {"reaches": True, "scope": "app"}),
    ({"id": 99}, {"reaches": False, "scope": "app"}),  # installed there, through another installation
    # Not installed on the repository. GitHub answers this for a PUBLIC repository
    # too, which the App's installation token could read all the same.
    (404, {"reaches": False, "scope": "app"}),
    (500, {"reaches": False, "scope": "unknown"}),
    ("unreadable", {"reaches": False, "scope": "unknown"}),  # the App's key cannot sign
])
def test_preview_of_a_github_app_installed_or_not_on_the_repository(cgw, monkeypatch, answer, row):
    # Hand-written API answers; nothing on GitHub. Not verified live on GitHub.
    spec = {"kind": "github-app", "app_id": 12, "installation_id": 34, "private_key": "gh-app-key"}
    inst = "ghs_" + "installation" + "0" * 24  # the App's installation token: must not be what decides
    _secrets(monkeypatch, inst)

    def jwt(ref, **_kw):
        if answer == "unreadable":
            raise ee_creds.CredentialError("credential_unreadable", f"{ref}: no key")
        return "jwt-for-" + ref

    monkeypatch.setattr(ee_creds, "github_app_jwt", jwt)
    real_token = ee_creds.token

    def token(ref, **kw):
        assert ref != "gh-app", "the reach decision must not read the repository with the installation token"
        return real_token(ref, **kw)

    monkeypatch.setattr(ee_creds, "token", token)

    def http_get(url, headers):
        # A public repository outside the installation: the repository itself is
        # readable with any installation token, the /installation read says 404.
        if url == "https://api.github.com/repos/octo/app":
            return 200, {}, json.dumps({"full_name": "octo/app", "private": False}).encode()
        assert url == "https://api.github.com/repos/octo/app/installation"
        assert headers["Authorization"] == "Bearer jwt-for-gh-app"
        if isinstance(answer, int):
            raise urllib.error.HTTPError(url, answer, "no", {}, None)
        return 200, {}, json.dumps(answer).encode()

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("POST", "/credentials/gh-app-key/secret", {"value": base._rsa_pem()})
        await call("PUT", "/credentials/gh-app", spec)
        await call("PUT", "/forges/gh", {"kind": "github", "roles": {"automation": "gh-app"}})
        # What credential verify records for an App (GET /app), written by hand.
        ee_connect.remember_scope("gh-app", _roles(cgw)["credentials"]["gh-app"], "github.com",
                                  {"login": "ee-auto[bot]", "kind": "github-app", "scope": "app"})
        return await call("POST", "/repos/connect/preview", {"url": "https://github.com/octo/app"})

    out = run(flow)
    assert out["roles"] == [{"role": "automation", "login": "ee-auto[bot]", **row}]
    assert out["host_allowed"] is True and out["operator"] is None


def test_the_connect_routes_are_registered():
    paths = {(m, p) for m, p, *_ in ee_setup_routes.ROUTES}
    assert {("POST", "/repos/connect"), ("POST", "/repos/connect/preview")} <= paths


# ------------------------------------------------- #25: a glab that drops the token


def _dropping_glab(monkeypatch):
    """A glab on PATH that loses GITLAB_TOKEN: every call reaches GitLab with no
    token. The direct API (``_http_get``) still gets the role's token."""
    def glab_api(path, *, host, **_kw):
        if path.startswith("projects/"):
            raise ProviderCliError(NOT_FOUND)  # GitLab answers a private project with 404
        raise ProviderCliError("glab api failed: 401 Unauthorized")

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)
    monkeypatch.setattr(gitlab_client, "glab_path", lambda: "/home/me/bin/glab")


def test_a_glab_that_drops_the_roles_token_is_named_not_a_missing_repository(cgw, monkeypatch):
    async def flow(call):
        await _forge_with_operator(call)
        _dropping_glab(monkeypatch)
        return await call("PUT", "/bindings/b", {"forge": "stand", "project": "ee-probe/calc"}, status=502)

    out = run(flow)
    assert out["error"] == "glab_token_dropped"
    assert ("the glab at /home/me/bin/glab does not pass the role's token to " + HOST) in out["message"]
    assert "a wrapper may be dropping GITLAB_TOKEN; put the real glab first on the gateway's PATH" in out["message"]
    assert not cgw.connected


def test_a_repository_that_is_really_missing_is_not_taken_for_a_dropped_token(cgw, monkeypatch):
    # glab names the same account as the direct API: the 404 is the project's own.
    async def flow(call):
        await _forge_with_operator(call)
        _failing(monkeypatch, ProviderCliError(NOT_FOUND))
        return await call("PUT", "/bindings/b", {"forge": "stand", "project": "ee-probe/calc"}, status=404)

    assert run(flow)["error"] == "repo_not_visible"


def test_glab_not_signed_in_names_the_wrapper_when_the_direct_api_accepts_the_token(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_glab_probe

    marker = gitlab_client._GLAB_AUTH_MARKERS[0]
    monkeypatch.setattr(ee_glab_probe, "dropped_token_note", lambda host: "the glab at /x/glab does not pass ...")
    with pytest.raises(ProviderSetupError) as e:
        gitlab_client._raise_if_auth_failure(f"glab: {marker}", "gitlab.com")
    assert (e.value.reason, str(e.value)) == ("glab_token_dropped", "the glab at /x/glab does not pass ...")
    # GitLab refuses the token directly too: the old sentence, "run glab auth login".
    monkeypatch.setattr(ee_glab_probe, "dropped_token_note", lambda host: None)
    with pytest.raises(ProviderSetupError) as e:
        gitlab_client._raise_if_auth_failure(f"glab: {marker}", "gitlab.com")
    assert e.value.reason == "not_authenticated" and "glab auth login" in str(e.value)
    # Any other failure is not probed at all.
    called = []
    monkeypatch.setattr(ee_glab_probe, "dropped_token_note", lambda host: called.append(host))
    gitlab_client._raise_if_auth_failure("glab: 500 Internal Server Error", "gitlab.com")
    assert called == []


def test_the_probe_compares_nothing_under_the_owners_own_login(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_glab_probe

    monkeypatch.setattr(identity, "credential_for", lambda host: None)
    asked = []
    monkeypatch.setattr(ee_setup_routes, "_get_json", lambda *a: asked.append(a))
    assert ee_glab_probe.dropped_token_note("gitlab.com") is None and asked == []


def test_a_failing_probe_glab_call_does_not_probe_again(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_glab_probe

    monkeypatch.setattr(identity, "credential_for", lambda host: "ref")
    monkeypatch.setattr(ee_creds, "load_roles", lambda: {"credentials": {"ref": {"kind": "token"}}})
    monkeypatch.setattr(ee_setup_routes, "_check_sendable", lambda *a: None)
    monkeypatch.setattr(ee_creds, "token", lambda *a, **k: type("T", (), {"value": "glpat-x"})())
    monkeypatch.setattr(ee_setup_routes, "_get_json", lambda *a: ({"username": "ee-bot"}, {}))
    monkeypatch.setattr(gitlab_client, "glab_path", lambda: "/x/glab")
    inner = []

    def glab_api(path, *, host, **_kw):
        # The probe's own glab call fails as not signed in: the classifier runs, and
        # must not start a second probe.
        inner.append(ee_glab_probe.dropped_token_note(host))
        raise ProviderCliError("glab: not authenticated")

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)
    assert ee_glab_probe.dropped_token_note("gitlab.com").startswith("the glab at /x/glab ")
    assert inner == [None]
    # glab names the same account (any case): no note.
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, *, host, **_kw: {"username": "EE-Bot"})
    assert ee_glab_probe.dropped_token_note("gitlab.com") is None


# ------------------------------------------- #25: a glab that is a link to a launcher


def test_the_app_runs_the_checked_glab_under_the_name_it_was_found_by(monkeypatch):
    seen = {}

    def run(args, **kw):
        seen.update(args=args, executable=kw.get("executable"))
        return gitlab_client.subprocess.CompletedProcess(args, 0, b"{}", b"")

    monkeypatch.setattr(gitlab_client, "_glab_bin", lambda: "/opt/launcher/bin/multi")
    monkeypatch.setattr(gitlab_client, "_glab_found", {"/opt/launcher/bin/multi": "/home/me/bin/glab"})
    monkeypatch.setattr(gitlab_client, "_glab_env", lambda host: {})
    monkeypatch.setattr(gitlab_client, "_audit", lambda *a, **k: None)
    monkeypatch.setattr(gitlab_client.subprocess, "run", run)
    gitlab_client._glab_run(["glab", "api", "user"], host="gitlab.com", timeout=5)
    # The file run is the checked one; the launcher reads its tool from argv[0].
    assert seen == {"args": ["/home/me/bin/glab", "api", "user"], "executable": "/opt/launcher/bin/multi"}


def test_the_shim_runs_the_checked_glab_under_the_name_it_was_found_by(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_shim

    seen = []
    monkeypatch.setattr(ee_shim, "_runnable", lambda path: "/opt/launcher/bin/multi")
    monkeypatch.setattr(ee_shim.os, "execve", lambda prog, argv, env: seen.append((prog, argv)))
    ee_shim._exec("/home/me/bin/glab", "glab", ["api", "user"], {"PATH": "/usr/bin"})
    assert seen == [("/opt/launcher/bin/multi", ["/home/me/bin/glab", "api", "user"])]


# --------------------------------- #25: every reader of a setup reason knows the new one

DROPPED = ProviderSetupError("the glab at /x/glab does not pass the role's token to gitlab.example", reason="glab_token_dropped")


def test_a_connect_read_that_glab_classified_as_dropped_answers_its_code(cgw, monkeypatch):
    # The classifier (_raise_if_auth_failure) already named the wrapper: the
    # connect route keeps that code, not credential_rejected's "replace the token".
    async def flow(call):
        await _forge_with_operator(call)
        _failing(monkeypatch, DROPPED)
        return await call("PUT", "/bindings/b", {"forge": "stand", "project": "ee-probe/calc"}, status=502)

    out = run(flow)
    assert out["error"] == "glab_token_dropped" and "the glab at /x/glab does not pass" in out["message"]


def test_the_graph_names_a_dropped_token_as_a_fetch_failure_not_a_sign_in(monkeypatch):
    import asyncio

    from aiohttp.test_utils import make_mocked_request

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(store, "is_repo_connected", lambda *a, **k: True)
    monkeypatch.setattr(store, "read_deps_cache", lambda *a, **k: None)

    async def load(key):
        raise DROPPED

    monkeypatch.setattr(routes, "_load_open_issues_for_reco", load)
    req = make_mocked_request("GET", "/api/apps/issue-radar-ee/deps?owner=o&repo=r&provider=gitlab&host=gitlab.com")
    res = asyncio.run(routes._handle_deps(req))
    body = json.loads(res.body.decode())
    assert (res.status, body["code"]) == (502, "deps_fetch_failed")
    assert "loginCommand" not in body and "does not pass the role's token" in body["error"]


def test_the_repository_picker_names_a_dropped_token_as_an_error_not_a_setup_step(monkeypatch):
    import asyncio

    from aiohttp.test_utils import make_mocked_request

    from kirocrew_ee.issue_radar.backend import routes

    def login(**_kw):
        raise DROPPED

    monkeypatch.setattr(routes.github_client, "get_current_login", login)
    res = asyncio.run(routes._handle_recent_repos(make_mocked_request("GET", "/api/apps/issue-radar-ee/recent-repos")))
    body = json.loads(res.body.decode())
    assert res.status == 502 and "setup_required" not in body and "does not pass" in body["error"]


# --------------------------------------------------------------- #389: a GitLab behind single sign-on

PROXY = "http://127.0.0.1:9100"
PAGE = b"<!DOCTYPE html>\n<html><body>Sign in to continue</body></html>"


def _behind_sign_in(monkeypatch, how: str) -> list[str]:
    """Asked directly, the host answers every read with its sign-in: a redirect or a page.
    Through PROXY it is the fake GitLab. Returns the addresses asked, in order."""
    real = ee_setup_routes._http_get
    asked: list[str] = []

    def http_get(url, headers):
        asked.append(url)
        if url.startswith(PROXY + "/"):
            return real(url, headers)
        if how == "redirect":
            raise ee_creds.RedirectRefused(url, 302, "https://sign-in.example.test/start?x=1", {}, None)
        return 200, {"content-type": "text/html"}, PAGE

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    return asked


@pytest.mark.parametrize("how", ["redirect", "page"])
def test_a_gitlab_that_answers_with_its_sign_in_is_named_so_and_nothing_stays(cgw, monkeypatch, how):
    _behind_sign_in(monkeypatch, how)

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP}, status=502)

    out = run(flow)
    assert out["error"] == "sign_in_page"
    assert f"{HOST} asks for a sign-in before it takes a token" in out["message"]
    assert "sign-in.example.test" not in out["message"]  # where it sends the person is not repeated
    assert _nothing_written(cgw)


def test_a_connect_through_the_sign_in_proxy_stores_it_and_reads_through_it(cgw, monkeypatch):
    asked = _behind_sign_in(monkeypatch, "redirect")
    reached: list[str] = []
    monkeypatch.setattr(ee_connect.ee_via, "reach", lambda via: reached.append(via) or "gitlab")

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP, "via": PROXY})

    out = run(flow)
    assert out["binding"] == "ee-probe-calc"
    assert reached == [PROXY]
    fid = "gitlab-stand-test"
    assert _roles(cgw)["forges"][fid]["via"] == PROXY
    # The token was checked through the proxy, never sent to the host itself.
    assert asked and all(u.startswith(PROXY + "/api/v4/") for u in asked), asked


def test_an_existing_code_host_gets_the_proxy_and_a_failed_connect_takes_it_off_again(cgw, monkeypatch):
    _behind_sign_in(monkeypatch, "redirect")
    monkeypatch.setattr(ee_connect.ee_via, "reach", lambda via: "gitlab")
    _secrets(monkeypatch, BAD)

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        refused = await call("POST", "/repos/connect", {"url": CALC, "operator_token": BAD, "via": PROXY}, status=400)
        after_refused = _roles(cgw)["forges"]["stand"]
        done = await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP, "via": PROXY})
        return refused, after_refused, done

    refused, after_refused, done = run(flow)
    assert refused["error"] == "credential_rejected"
    assert "via" not in after_refused
    assert done["binding"] == "ee-probe-calc"
    assert _roles(cgw)["forges"]["stand"]["via"] == PROXY


@pytest.mark.parametrize(("found", "status", "code"), [
    ("sign_in", 502, "sign_in_required"),
    ("none", 502, "via_unreachable"),
    ("other", 502, "via_not_gitlab"),
])
def test_a_proxy_that_does_not_answer_as_gitlab_is_named_and_nothing_stays(cgw, monkeypatch, found, status, code):
    monkeypatch.setattr(ee_connect.ee_via, "reach", lambda via: found)

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP, "via": PROXY}, status=status)

    assert run(flow)["error"] == code
    assert _nothing_written(cgw)


@pytest.mark.parametrize(("url", "via"), [
    (CALC, "http://10.0.0.5:9100"),       # not on this computer
    (CALC, "http://127.0.0.1"),          # no port
    ("https://github.com/o/r", PROXY),   # GitHub has no proxy
])
def test_a_proxy_address_that_is_refused_writes_nothing(cgw, monkeypatch, url, via):
    monkeypatch.setattr(ee_connect.ee_via, "reach", lambda v: pytest.fail("a refused address is never asked"))

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": url, "operator_token": OP, "via": via}, status=400)

    assert run(flow)["error"] == "config_invalid"
    assert _nothing_written(cgw)


def test_a_host_that_simply_does_not_answer_stays_forge_error(cgw, monkeypatch):
    def http_get(url, headers):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP}, status=502)

    assert run(flow)["error"] == "forge_error"


@pytest.mark.parametrize(("answer", "code"), [
    (PAGE, "sign_in_page"),                              # a sign-in page sent with 401
    (b'{"message": "401 Unauthorized"}', "forge_error"),  # GitLab's own 401: not a sign-in
])
def test_a_401_to_the_check_is_a_sign_in_only_with_a_page(cgw, monkeypatch, answer, code):
    """Review of d0e59663: the connect failed as forge_error; the check without a token gets a 401."""
    import io

    def http_get(url, headers):
        if url.endswith("/api/v4/version") and not headers:
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, io.BytesIO(answer))
        raise urllib.error.HTTPError(url, 502, "Bad Gateway", {}, None)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": CALC, "operator_token": OP}, status=502)

    assert run(flow)["error"] == code
    assert _nothing_written(cgw)

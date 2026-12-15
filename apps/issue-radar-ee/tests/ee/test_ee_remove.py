"""Removing a repository from a gateway: ``POST /bindings/{id}/remove``
(``ee_remove``, #202, ``ee-config remove <binding> [--gateway-only]``).

The gateway, its auth and the fake GitLab are those of ``test_ee_account_manage``
(``gl``: access tokens are created and revoked there). The crews' own GitLab calls
(``glab api``) go to a fake that records the acting role of each call. A crew's
ledger is read through ``crew_store_ledger.read_ledger``, replaced here by the
items each test names. Nothing here was tried on a real GitLab.
"""

from __future__ import annotations

import json

import pytest

from kirocrew_ee.issue_radar.backend import (
    crew_store,
    ee_config,
    ee_creds,
    ee_gateway,
    ee_remove,
    ee_steps,
    gitlab_client,
    identity,
    provider,
    store,
)

from . import test_ee_setup_routes as base
from .test_ee_account_create import MADE, PROJECT, _connected, _crew, _roles, forge  # noqa: F401 - gl needs forge
from .test_ee_account_manage import _pasted, gl  # noqa: F401 - gl is a fixture
from .test_ee_connect import cgw  # noqa: F401
from .test_ee_setup_routes import HOST, gw, run  # noqa: F401

STEP = {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"}


@pytest.fixture
def rm(gl, monkeypatch):
    """``gl``, a data folder for steps and the gateway switch, and a fake for the
    crews' ``glab api`` calls: ``rm.glab`` is ``(method, path, body, role, binding)``."""
    data = gl.gw.tmp / "data"
    data.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: data)
    monkeypatch.setattr(ee_gateway, "_cache", None)
    gl.glab = []
    gl.ledgers = {}

    def glab_api(path, *, host, method="GET", body=None, **_kw):
        assert host == HOST
        gl.glab.append((method, path, body, identity.current_role(), identity.current_binding()))
        return [] if method == "GET" else {"labels": []}

    gl.fake_glab = lambda: monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)  # after the connect, which reads
    monkeypatch.setattr(ee_remove.crew_store_ledger, "read_ledger",
                        lambda owner, repo, cid, root=None, **_kw: {"items": gl.ledgers.get(cid, [])})
    return gl


def _key():
    return provider.parse_repo_url(f"https://{HOST}/{PROJECT}")


def _root():
    key = _key()
    return store.provider_root(root=None, provider=key.provider, host=key.host)


def _claim(number, comment, phase="awaiting-ci", pr=None):
    return {"number": number, "claim_comment_id": comment, "phase": phase, "pr_number": pr,
            "labels_applied": ["crew: in progress"]}


def _remove(rm, *, gateway_only=False, stopped=True, status=200, caller="owner", before=None, crews=("Epsilon Team",),
            pasted=True, body=None):
    """Connect stand-calc with an app-made automation account, a crew with its own
    app-made account for each name in *crews*, a pasted triager and a merger step;
    stop the gateway (*stopped*), run *before(call)*, then remove stand-calc."""
    cids = [_crew(name) for name in crews]

    async def flow(call):
        await _connected(call)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        for cid in cids:
            await call("POST", "/accounts/create", {"binding": "stand-calc", "crew": cid})
        if pasted:
            await _pasted("pasted-triager", "glpat-trg-0004", "triager")(call)
        ee_steps.put_step("stand-calc", "merger", STEP)
        if stopped:
            ee_gateway.set_stopped(True, "the owner via ee-config")
        rm.fake_glab()
        if before:
            await before(call, cids)
        sent = {"confirm": "stand-calc", "gateway_only": gateway_only} if body is None else body
        return await call("POST", "/bindings/stand-calc/remove", sent, status=status, caller=caller)

    return run(flow), cids


def test_a_running_gateway_removes_nothing(rm):
    out, cids = _remove(rm, stopped=False, status=409)
    assert out["error"] == "gateway_not_stopped"
    roles = _roles(rm)
    assert "stand-calc" in roles["bindings"] and roles["bindings"]["stand-calc"]["crews"]
    assert ee_steps.load_steps()["stand-calc"]["merger"]["kind"] == "builtin"
    assert rm.glab == [] and not [w for w in rm.writes if w[0] == "DELETE"]
    assert crew_store.read_crew("ee-probe", "calc", cids[0], _root())["retired_at"] is None


def test_a_stopped_gateway_releases_the_claims_as_each_crew_and_removes_the_repository(rm):
    async def claims(_call, cids):
        rm.ledgers[cids[0]] = [_claim(5, 901, pr=12), _claim(6, 902, phase="resolved"), _claim(7, None)]

    out, cids = _remove(rm, before=claims)
    cid = cids[0]
    # The claim on #5 is released AS THE CREW: label off, claim comment rewritten as a finished claim.
    crew_calls = [c for c in rm.glab if c[0] == "PUT"]
    assert [(c[1], c[3], c[4]) for c in crew_calls] == [
        ("projects/ee-probe%2Fcalc/issues/5", identity.crew_role(cid), "stand-calc"),
        ("projects/ee-probe%2Fcalc/issues/5/notes/901", identity.crew_role(cid), "stand-calc"),
        # #7 lost its comment id and no marker of the crew is on the issue: only the label comes off
        ("projects/ee-probe%2Fcalc/issues/7", identity.crew_role(cid), "stand-calc")]
    assert crew_calls[0][2] == {"remove_labels": "crew: in progress"}
    note = crew_calls[1][2]["body"]
    assert ee_remove.RELEASED in note and f"id={cid} phase=handed-back pr=12 " in note
    assert out["released"] == {cid: [5]} and out["retired"] == [cid]
    assert out["not_released"] == [{"crew": cid, "number": 7, "error": "claim_comment_not_found"}]
    # The crew is retired; the step, the binding and the connection are gone.
    assert out["steps"] == ["merger"] and "stand-calc" not in ee_steps.load_steps()
    roles = _roles(rm)
    assert "stand-calc" not in roles["bindings"]  # the fake disconnect in `cgw` returns None
    key = _key()
    assert not store.is_repo_connected(key.owner, key.repo, provider=key.provider, host=key.host)
    # Accounts only this repository used: the app-made ones are revoked, the pasted one listed.
    revoked = {a["ref"]: a["on_forge"] for a in out["accounts"]}
    assert revoked == {"stand-automation": "revoked", "stand-calc-crew-epsilon-team": "revoked", "pasted-triager": "none"}
    assert all(t["revoked"] for t in rm.tokens.values())
    assert {a["ref"]: a["kind"] for a in out["not_revoked"]} == {"pasted-triager": "pasted", "stand-operator": "own_token"}
    assert out["kept_on_code_host"] == []  # #595: only a --gateway-only removal keeps accounts for other gateways
    assert set(roles["credentials"]) == {"stand-operator"}  # the person's own token stays


def test_gateway_only_forgets_the_accounts_with_no_forge_call_but_the_claims(rm):
    async def claims(_call, cids):
        rm.ledgers[cids[0]] = [_claim(5, 901)]
        rm.writes.clear()

    out, cids = _remove(rm, gateway_only=True, before=claims)
    assert out["released"] == {cids[0]: [5]} and out["gateway_only"] is True
    assert rm.writes == []  # no token is revoked from here
    assert not any(t["revoked"] for t in rm.tokens.values())
    assert {a["ref"] for a in out["accounts"]} == {"stand-automation", "stand-calc-crew-epsilon-team", "pasted-triager"}
    assert {a["on_forge"] for a in out["accounts"]} == {"none"}
    # #595: the repository stays with its other gateways, so nothing it forgot is the person's to
    # delete: every account is kept on the code host, with its kind, and none is not_revoked
    assert out["not_revoked"] == []
    assert {a["ref"]: a["kind"] for a in out["kept_on_code_host"]} == {
        "stand-automation": "app_made", "stand-calc-crew-epsilon-team": "app_made", "pasted-triager": "pasted",
        "stand-operator": "own_token"}
    why = {a["ref"]: a["why"] for a in out["kept_on_code_host"]}
    # review of !627: the person's own token too, with no "delete it yourself" left in the answer
    assert why["stand-automation"] == why["stand-operator"] == "gateway_only"
    assert "delete" not in json.dumps(out["kept_on_code_host"])
    assert set(_roles(rm)["credentials"]) == {"stand-operator"}


def test_a_second_binding_is_left_exactly_as_it_was(rm):
    seen = []

    def other():
        doc = ee_config.export_doc()[0]
        return json.dumps([b for b in doc.get("bindings", []) if b.get("id") == "stand-other"], sort_keys=True)

    async def second(call, _cids):
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["bindings"]["stand-other"] = {"forge": "stand", "project": "ee-probe/other", "roles": {}, "crews": {},
                                            "authors": {}, "humans": ["maria.keller"]}
        ee_creds.roles_path().write_text(json.dumps(roles))
        ee_steps.put_step("stand-other", "merger", STEP)
        seen.append(other())

    out, _ = _remove(rm, before=second, pasted=False)
    assert out["removed"] is True and other() == seen[0]
    assert "stand-other" in _roles(rm)["bindings"] and "stand-other" in ee_steps.load_steps()
    # the forge's automation account serves stand-other too: it is kept and not revoked
    assert "stand-automation" in _roles(rm)["credentials"]
    assert "stand-automation" not in {a["ref"] for a in out["accounts"]}


def test_a_claim_the_forge_refuses_to_release_is_reported_and_the_rest_goes_on(rm, monkeypatch):
    def refuse(path, *, host, method="GET", body=None, **_kw):
        if method == "PUT":
            raise gitlab_client.ProviderCliError("403 Forbidden")
        return []

    async def claims(_call, cids):
        rm.ledgers[cids[0]] = [_claim(5, 901)]
        monkeypatch.setattr(gitlab_client, "_glab_api", refuse)

    out, cids = _remove(rm, before=claims)
    assert out["released"] == {} and out["not_released"] == [
        {"crew": cids[0], "number": 5, "error": "ProviderCliError"}]
    assert out["retired"] == cids and "stand-calc" not in _roles(rm)["bindings"]

def test_a_github_app_is_only_forgotten_and_listed(rm, monkeypatch):
    """An App is never deleted from here: it is forgotten with its key, no forge call,
    and listed with kind ``github_app`` for the person to remove on its settings page."""
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, "-----BEGIN RSA PRIVATE KEY-----"))

    async def an_app(call, _cids):
        await call("PUT", "/forges/github", {"kind": "github"})
        await call("POST", "/credentials/gh-key/secret", {"value": "-----BEGIN RSA PRIVATE KEY-----\nx\n"})
        await call("PUT", "/credentials/gh-triager", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                      "private_key": "gh-key"})
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["bindings"]["stand-calc"].setdefault("roles", {})["triager"] = "gh-triager"
        ee_creds.roles_path().write_text(json.dumps(roles))
        rm.writes.clear()

    out, _ = _remove(rm, before=an_app, pasted=False)
    app = [a for a in out["accounts"] if a["ref"] == "gh-triager"]
    assert app and app[0]["kind"] == "github_app" and app[0]["on_forge"] == "none"
    assert {"ref": "gh-triager", "kind": "github_app"}.items() <= next(
        a for a in out["not_revoked"] if a["ref"] == "gh-triager").items()
    creds = _roles(rm)["credentials"]
    assert "gh-triager" not in creds and "gh-key" not in creds
    assert not any("github" in str(w) for w in rm.writes)


def test_a_stopped_gateway_with_work_still_finishing_removes_nothing(rm, monkeypatch):
    """Review of !272: plain Stop lets a running crew turn or step end on its own;
    until it has, removal answers 409 and changes nothing."""
    async def finishing(_call, cids):
        rm.ledgers[cids[0]] = [_claim(5, 901)]
        monkeypatch.setattr(ee_gateway, "finishing", lambda state_: 1)

    out, _ = _remove(rm, status=409, before=finishing)
    assert out["error"] == "gateway_finishing" and out["finishing"] == 1
    assert "stand-calc" in _roles(rm)["bindings"] and "stand-calc" in ee_steps.load_steps()
    assert [c for c in rm.glab if c[0] == "PUT"] == []


def test_an_unreadable_steps_file_removes_nothing(rm):
    """Review of !272: a steps file that cannot be read is no "no steps"; removal
    answers 409 before any claim, crew, binding or account changes."""
    async def broken(_call, cids):
        rm.ledgers[cids[0]] = [_claim(5, 901)]
        ee_steps.steps_path().write_text("{not json")

    out, cids = _remove(rm, status=409, before=broken)
    assert out["error"] == "steps_unreadable"
    assert [c for c in rm.glab if c[0] == "PUT"] == []
    roles = _roles(rm)
    assert "stand-calc" in roles["bindings"] and "stand-automation" in roles["credentials"]
    assert not any(t["revoked"] for t in rm.tokens.values())
    key = _key()
    assert not (crew_store.read_crew(key.owner, key.repo, cids[0], _root()) or {}).get("retired_at")


def test_a_repository_tracked_in_redmine_is_refused(rm, monkeypatch):
    """Review of !272 (advisory): its claims are in Redmine, which removal does not
    release, so nothing changes."""
    from kirocrew_ee.issue_radar.backend import redmine_tracker

    async def redmine(_call, cids):
        rm.ledgers[cids[0]] = [_claim(5, 901)]
        monkeypatch.setattr(redmine_tracker, "binding_for", lambda host, owner, repo: {"kind": "redmine"})

    out, _ = _remove(rm, status=409, before=redmine)
    assert out["error"] == "tracker_not_supported"
    assert [c for c in rm.glab if c[0] == "PUT"] == [] and "stand-calc" in _roles(rm)["bindings"]


def test_the_bindings_own_operator_token_is_kept(rm):
    """Review of !272: a binding may name the person's own token as its operator; it
    goes with the binding from roles.json but stays a credential, listed as own_token."""
    async def own(call, _cids):
        await call("POST", "/credentials/maria-own/secret", {"value": "glpat-own-0009", "forge": "stand"})
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["bindings"]["stand-calc"].setdefault("roles", {})["operator"] = "maria-own"
        ee_creds.roles_path().write_text(json.dumps(roles))

    out, _ = _remove(rm, before=own, pasted=False)
    assert "maria-own" not in {a["ref"] for a in out["accounts"]}
    assert {a["ref"]: a["kind"] for a in out["not_revoked"]}["maria-own"] == "own_token"
    assert "maria-own" in _roles(rm)["credentials"]


def test_a_claim_on_github_is_released_as_the_crew(monkeypatch):
    """Review of !272 (advisory): on GitHub the label goes through the provider's
    client and the comment through ``github_client.update_issue_comment``, both as
    the crew; a finished item is left alone."""
    from kirocrew_ee.issue_radar.backend import github_client

    key = provider.parse_repo_url("https://github.com/northwind-labs/calc")
    calls = []

    class Client:
        def remove_issue_label(self, owner, repo, number, label, **_kw):
            calls.append(("label", owner, repo, number, label, identity.current_role(), identity.current_binding()))

    monkeypatch.setattr(provider, "client_for", lambda k: Client())
    monkeypatch.setattr(github_client, "update_issue_comment",
                        lambda owner, repo, cid, body: calls.append(
                            ("comment", owner, repo, cid, body, identity.current_role(), identity.current_binding())))
    monkeypatch.setattr(ee_remove.crew_store_ledger, "read_ledger", lambda *a, **k: {"items": [
        _claim(7, 701, pr=3), {**_claim(8, 801), "phase": "resolved"}]})

    released, failed = ee_remove._release_claims(key, None, "gh-calc", "c_1", {"name": "Delta"})
    role = identity.crew_role("c_1")
    assert released == [7] and failed == []
    assert calls[0] == ("label", "northwind-labs", "calc", 7, "crew: in progress", role, "gh-calc")
    assert calls[1][:4] == ("comment", "northwind-labs", "calc", 701) and calls[1][5:] == (role, "gh-calc")
    assert ee_remove.RELEASED in calls[1][4] and "id=c_1 phase=handed-back pr=3 " in calls[1][4]
    assert len(calls) == 2


def _marker(cid, phase="awaiting-ci"):
    return f"claim\n<!-- kirocrew-crew v=1 id={cid} phase={phase} pr= updated=2026-11-21T10:00:00Z -->"


def test_a_claim_that_lost_its_comment_id_is_found_by_its_marker(rm, monkeypatch):
    """Review of !272: a ledger item can lose ``claim_comment_id`` while its marker
    is on the issue; the crew's own live marker, written by the crew's own account,
    names the comment to rewrite. A history marker, another crew's, and an older
    marker naming the crew that someone else wrote (round 5: a forged one) never do."""
    logins = []

    def login(**_kw):
        logins.append(identity.current_role())
        return "Stand-Calc-Crew-Bot"

    async def lost(_call, cids):
        rm.ledgers[cids[0]] = [{**_claim(5, 901), "claim_comment_id": None}]
        monkeypatch.setattr(gitlab_client, "get_current_login", login)
        monkeypatch.setattr(gitlab_client, "list_issue_timeline", lambda *a, **k: [
            {"kind": "comment", "id": 870, "body": _marker(cids[0]), "actor": "mallory"},
            {"kind": "comment", "id": 880, "body": _marker(cids[0], "yielded"), "actor": "stand-calc-crew-bot"},
            {"kind": "comment", "id": 890, "body": _marker("c_other"), "actor": "stand-calc-crew-bot"},
            {"kind": "comment", "id": 902, "body": _marker(cids[0]), "actor": "stand-calc-crew-bot"}])

    out, cids = _remove(rm, before=lost)
    puts = [c[1] for c in rm.glab if c[0] == "PUT"]
    assert puts == ["projects/ee-probe%2Fcalc/issues/5", "projects/ee-probe%2Fcalc/issues/5/notes/902"]
    assert out["released"] == {cids[0]: [5]} and out["not_released"] == []
    assert logins == [identity.crew_role(cids[0])]  # the login read is the crew's own


def test_a_marker_only_someone_else_wrote_is_not_used(rm, monkeypatch):
    async def forged(_call, cids):
        rm.ledgers[cids[0]] = [{**_claim(5, 901), "claim_comment_id": None}]
        monkeypatch.setattr(gitlab_client, "get_current_login", lambda **_kw: "stand-calc-crew-bot")
        monkeypatch.setattr(gitlab_client, "list_issue_timeline", lambda *a, **k: [
            {"kind": "comment", "id": 870, "body": _marker(cids[0]), "actor": "mallory"}])

    out, cids = _remove(rm, before=forged)
    assert [c[1] for c in rm.glab if c[0] == "PUT"] == ["projects/ee-probe%2Fcalc/issues/5"]
    assert out["not_released"] == [{"crew": cids[0], "number": 5, "error": "claim_comment_not_found"}]


def test_a_claim_with_no_comment_found_loses_its_label_and_is_reported(rm, monkeypatch):
    async def lost(_call, cids):
        rm.ledgers[cids[0]] = [{**_claim(5, 901), "claim_comment_id": None}, {**_claim(6, 0), "phase": "selected"}]
        monkeypatch.setattr(gitlab_client, "list_issue_timeline", lambda *a, **k: [])

    out, cids = _remove(rm, before=lost)
    assert [c[1] for c in rm.glab if c[0] == "PUT"] == ["projects/ee-probe%2Fcalc/issues/5"]
    assert out["released"] == {} and out["not_released"] == [
        {"crew": cids[0], "number": 5, "error": "claim_comment_not_found"}]


def test_what_account_remove_says_about_a_token_it_left_is_in_the_answer(rm, monkeypatch):
    """Advisory of the claude review on !272: a token the app could not show was its
    own, and other live tokens of the name, reach the person's list."""
    real = ee_remove.ee_account_manage.account_remove
    said = {"left_token_id": 77, "left_token_place": "groups/7/access_tokens", "message": "revoke it there",
            "strays": {"checked": True, "found": [78]}}

    def left(ref, body):
        out = real(ref, body)
        return {**out, "on_forge": "none", **said} if ref == "stand-automation" else out

    async def patch(_call, _cids):
        monkeypatch.setattr(ee_remove.ee_account_manage, "account_remove", left)

    out, _ = _remove(rm, before=patch, pasted=False)
    entry = next(a for a in out["not_revoked"] if a["ref"] == "stand-automation")
    assert {k: entry[k] for k in said} == said
    assert next(a for a in out["accounts"] if a["ref"] == "stand-automation")["left_token_id"] == 77


def test_an_account_that_is_also_the_forges_fallback_is_kept(rm):
    """Review of !272: a use with no binding (here the forge's ``fallback``) is the
    forge's, so the account is not this repository's alone and is neither revoked nor
    forgotten."""
    async def fallback(_call, _cids):
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["forges"]["stand"]["fallback"] = "stand-automation"
        ee_creds.roles_path().write_text(json.dumps(roles))

    out, _ = _remove(rm, before=fallback, pasted=False)
    assert "stand-automation" not in {a["ref"] for a in out["accounts"]}
    assert "stand-automation" in _roles(rm)["credentials"]
    assert rm.tokens[MADE[0]]["revoked"] is False
    assert {a["ref"] for a in out["accounts"]} == {"stand-calc-crew-epsilon-team"}


def test_an_account_the_forge_refuses_to_remove_is_listed_with_why(rm, monkeypatch):
    real = ee_remove.ee_account_manage.account_remove

    def refuse(ref, body):
        if ref == "stand-automation":
            raise ee_remove.SetupError(502, "forge_error", "GitLab answered 500")
        return real(ref, body)

    async def broken(_call, _cids):
        monkeypatch.setattr(ee_remove.ee_account_manage, "account_remove", refuse)

    out, _ = _remove(rm, before=broken, pasted=False)
    kept = {a["ref"]: a for a in out["not_revoked"]}
    assert kept["stand-automation"]["why"] == "forge_error" and kept["stand-automation"]["kind"] == "app_made"
    assert "stand-automation" not in {a["ref"] for a in out["accounts"]}
    assert out["removed"] is True and "stand-calc" not in _roles(rm)["bindings"]


def test_a_gateway_only_account_that_cannot_be_forgotten_keeps_its_code(rm, monkeypatch):
    """Review of !627 (advisory): under --gateway-only an account whose forget fails is kept on the
    code host with the code of why, not with `gateway_only`, and is still not the person's."""
    real = ee_remove.ee_account_manage._forget

    def refuse(ref):
        if ref == "stand-automation":
            raise ee_remove.SetupError(409, "account_busy", "the account is in use")
        return real(ref)

    async def broken(_call, _cids):
        monkeypatch.setattr(ee_remove.ee_account_manage, "_forget", refuse)

    out, _ = _remove(rm, gateway_only=True, before=broken, pasted=False)
    why = {a["ref"]: a["why"] for a in out["kept_on_code_host"]}
    assert why["stand-automation"] == "account_busy"
    assert why["stand-calc-crew-epsilon-team"] == why["stand-operator"] == "gateway_only"
    assert out["not_revoked"] == [] and out["removed"] is True


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_removes(rm, caller):
    out, _ = _remove(rm, status=403, caller=caller)
    assert "owner_only" in (out.get("code"), out.get("error"))
    assert "stand-calc" in _roles(rm)["bindings"]


@pytest.mark.parametrize(("body", "code"), [
    ({}, "bad_request"),
    ({"confirm": "stand-other"}, "bad_request"),
    ({"confirm": "stand-calc", "gateway_only": "yes"}, "bad_request"),
    ({"confirm": "stand-calc", "extra": 1}, "bad_request"),
])
def test_remove_needs_the_id_repeated_and_knows_its_fields(rm, body, code):
    out, _ = _remove(rm, status=400, body=body)
    assert out["error"] == code and "stand-calc" in _roles(rm)["bindings"]


def test_a_second_remove_answers_binding_not_found(rm):
    async def first(call, _cids):
        await call("POST", "/bindings/stand-calc/remove", {"confirm": "stand-calc"})

    out, _ = _remove(rm, before=first, status=404)
    assert out["error"] == "binding_not_found"


def test_a_remove_at_the_door_after_the_persons_named_yes_retires_the_crews_and_releases_their_claims(rm, monkeypatch):
    """#294, design step 4: `ee-gateway propose remove`, the person's `yes, remove stand-calc`,
    `ee-gateway run`: the same removal as the route, after the checks of the door."""
    from kirocrew_ee.issue_radar.backend import ee_door, ee_door_yes, ee_owner_cmd

    from .test_ee_door import CHAT, CHAT_PID, _Slot, _YesState

    cids = [_crew("Epsilon Team")]

    async def flow(call):
        await _connected(call)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        await call("POST", "/accounts/create", {"binding": "stand-calc", "crew": cids[0]})
        ee_steps.put_step("stand-calc", "merger", STEP)

    run(flow)
    ee_gateway.set_stopped(True, "the owner via ee-config")
    rm.fake_glab()
    rm.ledgers[cids[0]] = [_claim(5, 901, pr=12)]
    state = _YesState({CHAT: CHAT_PID})
    monkeypatch.setattr(ee_owner_cmd, "_gateway_state", lambda: state)
    monkeypatch.setattr(ee_door_yes, "_loop", None)
    monkeypatch.setattr(ee_door_yes, "_app", lambda: None)
    ee_door_yes.forget_all()

    def ask(*args):
        return ee_door.handle(ee_door.parse_args(list(args)), None, [4242, CHAT_PID])

    status, body = ask("propose", "remove", "stand-calc")
    assert status == 200, body
    slot: _Slot = state._slots[CHAT]
    slot.says("user", "yes, remove stand-calc", owner=True)
    status, body = ask("run")
    assert status == 200, body
    cid = cids[0]
    assert body["retired"] == [cid] and body["released"] == {cid: [5]}
    assert crew_store.read_crew("ee-probe", "calc", cid, _root())["retired_at"] is not None
    puts = [(c[1], c[3]) for c in rm.glab if c[0] == "PUT"]
    assert puts == [("projects/ee-probe%2Fcalc/issues/5", identity.crew_role(cid)),
                    ("projects/ee-probe%2Fcalc/issues/5/notes/901", identity.crew_role(cid))]
    assert "stand-calc" not in _roles(rm)["bindings"]
    ee_door_yes.forget_all()

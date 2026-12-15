"""#496: the "Merging and triage" block of a repository (``ee_role_rows``).

The routes run on the setup tests' aiohttp server and fake forge
(``test_ee_setup_routes``). Each test states one point of the issue's "Done when".
"""

from __future__ import annotations

import asyncio
import json

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import ee_creds, ee_gateway, ee_merger, ee_repo_state, ee_setup_routes, ee_steps, ee_triage

from .test_ee_setup_routes import BASE, HOST, OWNER, _setup_stand, gw  # noqa: F401 - gw is a fixture

MERGER_TOKEN, TRIAGER_TOKEN = "glpat-mrg-0005", "glpat-trg-0004"


@pytest.fixture
def rgw(gw, monkeypatch):  # noqa: F811
    """``gw`` plus this gateway's switch file, steps and triage store in tmp, Kiro Crew's
    vault in a folder of the test, and no crews to read."""
    import kiro_crew.config.paths as paths

    data = gw.tmp / "app-data"
    data.mkdir()
    vault_home = gw.tmp / "kc-home"
    vault_home.mkdir()
    monkeypatch.setattr(paths, "config_dir", lambda: vault_home)
    monkeypatch.setattr(ee_gateway, "_path", lambda: data / ee_gateway.FILE)
    monkeypatch.setattr(ee_gateway, "_cache", None)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: data)
    monkeypatch.setattr(ee_merger, "_past_logins_path", lambda: data / "own-logins.json")
    monkeypatch.setattr(ee_triage, "store_path", lambda: data / "triage-crews.json")
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: [])
    audit: list[dict] = []
    real = ee_setup_routes._audit

    def record(op, outcome, **kw):
        audit.append({"op": op, "outcome": outcome, **kw})
        real(op, outcome, **kw)

    monkeypatch.setattr(ee_setup_routes, "_audit", record)
    gw.audit = audit
    return gw


@web.middleware
async def _auth(request, handler):
    caller = request.headers.get("X-Test-Caller", "owner")
    if caller == "owner":
        request["user"], request["app"] = OWNER, ""
    elif caller == "crew":
        request["internal_auth"] = True  # a crew's session reaches the gateway with the internal secret
    elif caller == "agent":
        request["user"], request["app"] = OWNER, ""
        request["kirocrew_agent_session"] = "s-1"  # the owner's own agent chat
    return await handler(request)


def _run(fn):
    """``test_ee_setup_routes.run`` without its leak check: the token read answers a token."""
    async def main():
        app = web.Application(middlewares=[_auth])
        from types import SimpleNamespace

        app["state"] = SimpleNamespace(owner_id=OWNER)
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            async def call(method, path, body=None, *, caller="owner", status=200):
                headers = {"X-Test-Caller": caller}
                kw = {}
                if method in ("POST", "PUT"):
                    headers["Content-Type"] = "application/json"
                    kw["data"] = json.dumps(body if body is not None else {})
                resp = await client.request(method, BASE + path, headers=headers, **kw)
                text = await resp.text()
                assert resp.status == status, (method, path, resp.status, text)
                return json.loads(text) if text else None

            return await fn(call)

    return asyncio.run(main())


def _as_added_gateway():
    """Rewrite the stand's role store as a second-gateway bundle leaves it (#568): no merger
    and no triager named, their tokens gone, and both of the repository's switches off."""
    roles = ee_creds.load_roles()
    binding = roles["bindings"]["stand-calc"]
    binding["roles"] = {k: v for k, v in binding["roles"].items() if k not in ("merger", "triager")}
    binding.update(merger_off=True, triager_off=True)
    for ref in ("stand-merger", "stand-triager"):
        roles["credentials"].pop(ref)
    ee_creds.save_roles(roles)


def _row(answer, role):
    return next(r for r in answer["rows"] if r["role"] == role)


def test_a_token_pasted_in_the_merger_row_of_an_added_gateway_makes_it_merge_there(rgw):
    async def flow(call):
        await _setup_stand(call)
        _as_added_gateway()
        before = {"gateway": await call("GET", "/gateway"), "rows": await call("GET", "/bindings/stand-calc/roles")}
        refused = await call("PUT", "/bindings/stand-calc/merger", {"enabled": True}, status=409)
        assert refused["error"] == "merger_no_credential"  # no merger token on this gateway yet
        await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": "glpat-bad-9999"}, status=400)
        saved = await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": MERGER_TOKEN})
        after = await call("GET", "/gateway")
        on = await call("PUT", "/bindings/stand-calc/merger", {"enabled": True})
        return before, saved, after, on, await call("GET", "/bindings/stand-calc/roles")

    before, saved, after, on, rows = _run(flow)
    assert before["gateway"]["merges"] == 0 and "holds" not in before["gateway"]
    row = _row(before["rows"], "merger")
    assert (row["holding"], row["held"], row["on"], row["readable"], row["can_create"]) == (
        "none", False, False, False, True)
    assert saved["login"] == "ee-merger" and saved["ref"] == "merger-stand-calc"
    assert after["merges"] == 0  # the account alone merges nothing: its switch is still off
    assert on == {"id": "stand-calc", "enabled": True}
    row = _row(rows, "merger")
    assert (row["holding"], row["held"], row["on"], row["account"]["login"]) == ("token", True, True, "ee-merger")
    roles = ee_creds.load_roles()
    # The merger's token is in Kiro Crew's vault, where no crew reads it; the bad token left nothing behind.
    assert roles["credentials"]["merger-stand-calc"] == {"kind": "crew-vault", "name": "IR_EE_MERGER_STAND_CALC"}
    assert not [ref for ref in roles["credentials"] if ref.startswith("new-")]
    assert _row(rows, "triager")["held"] is False  # no triager account here yet
    assert ee_gateway.merges_count() == 1


def test_a_token_is_read_by_the_owner_only_and_each_read_is_one_audit_line(rgw):
    async def flow(call):
        await _setup_stand(call)
        out = [await call("POST", "/bindings/stand-calc/roles/triager/token/read") for _ in range(2)]
        for caller in ("agent", "crew"):
            await call("POST", "/bindings/stand-calc/roles/triager/token/read", caller=caller, status=403)
        return out

    first, second = _run(flow)
    assert first["value"] == second["value"] == TRIAGER_TOKEN
    reads = [a for a in rgw.audit if a["op"] == "binding_role_token_read"]
    assert [a["outcome"] for a in reads] == ["success", "success", "denied", "denied"]
    assert all("role=triager" in a.get("resources", "") and "project=ee-probe/calc" in a["resources"]
               for a in reads[:2])
    assert not [a for a in rgw.audit if TRIAGER_TOKEN in json.dumps(a)]


def test_with_no_gateway_switch_written_a_repository_row_turns_merging_and_triage_on_and_off(rgw):
    triage = {"id": "c_triage", "name": "Triage"}

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": False})
        await call("PUT", "/bindings/stand-calc/triager", {"enabled": False})
        off = await call("GET", "/bindings/stand-calc/roles")
        state_off = (ee_gateway.step_runs("stand-calc", "merger"), ee_gateway.step_runs("stand-calc", "triager"))
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": True})
        await call("PUT", "/bindings/stand-calc/triager", {"enabled": True})
        on = await call("GET", "/bindings/stand-calc/roles")
        state_on = (ee_gateway.step_runs("stand-calc", "merger"), ee_gateway.step_runs("stand-calc", "triager"))
        return off, state_off, on, state_on

    ee_triage.put("c_triage", "stand-calc", "factory/triage-prompt.md")
    off, state_off, on, state_on = _run(flow)
    assert not (rgw.tmp / "app-data" / ee_gateway.FILE).exists()  # the whole gateway's switch was never written
    assert state_off == (False, False) and state_on == (True, True)
    assert [(r["role"], r["on"]) for r in off["rows"]][:2] == [("merger", False), ("triager", False)]
    assert [(r["role"], r["on"]) for r in on["rows"]][:2] == [("merger", True), ("triager", True)]
    ee_setup_routes._mutate(lambda r: r["bindings"]["stand-calc"].__setitem__("triager_off", True))
    assert ee_gateway.crew_off_reason(HOST, "ee-probe", "calc", triage) == ee_gateway.REASON_TRIAGE_REPO_OFF
    assert ee_gateway.crew_off_reason(HOST, "ee-probe", "calc", {"id": "c_16218cc3", "name": "Alpha"}) is None


def test_triage_off_on_one_repository_leaves_the_other_triaged(rgw):
    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-web", {"forge": "stand", "project": "ee-probe/web",
                                                  "roles": {"triager": "stand-triager", "merger": "stand-merger"}})
        await call("PUT", "/bindings/stand-web/triager", {"enabled": True})  # #568: a new repository starts off
        await call("PUT", "/bindings/stand-calc/triager", {"enabled": False})
        return await call("GET", "/bindings/stand-calc/roles"), await call("GET", "/bindings/stand-web/roles")

    ee_triage.put("c_triage_calc", "stand-calc", "factory/triage-prompt.md")
    ee_triage.put("c_triage_web", "stand-web", "factory/triage-prompt.md")
    calc, web_ = _run(flow)
    assert (ee_gateway.step_runs("stand-calc", "triager"), ee_gateway.step_runs("stand-web", "triager")) == (False, True)
    assert ee_gateway.crew_off_reason(HOST, "ee-probe", "calc", {"id": "c_triage_calc"}) == ee_gateway.REASON_TRIAGE_REPO_OFF
    assert ee_gateway.crew_off_reason(HOST, "ee-probe", "web", {"id": "c_triage_web"}) is None
    assert (_row(calc, "triager")["on"], _row(web_, "triager")["on"]) == (False, True)
    # Both repositories use one triager account: each row names the other one.
    assert _row(calc, "triager")["shared_with"] == ["ee-probe/web"]
    assert _row(web_, "triager")["shared_with"] == ["ee-probe/calc"]


def test_a_role_set_on_the_code_host_names_every_repository_and_an_app_has_no_token_to_show(rgw):
    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-web", {"forge": "stand", "project": "ee-probe/web",
                                                  "roles": {"merger": "stand-merger"}})
        # The triager named once, on the code host, for every repository of it.
        roles = ee_creds.load_roles()
        roles["forges"]["stand"]["roles"]["triager"] = "stand-triager"
        roles["bindings"]["stand-calc"]["roles"].pop("triager")
        roles["credentials"]["gh-app-key"] = {"kind": "env", "name": "EE_NO_SUCH_KEY"}
        roles["credentials"]["app-merger"] = {"kind": "github-app", "app_id": 4242, "installation_id": 7,
                                              "private_key": "gh-app-key"}
        roles["bindings"]["stand-web"]["roles"]["merger"] = "app-merger"
        ee_creds.save_roles(roles)
        calc, web_ = await call("GET", "/bindings/stand-calc/roles"), await call("GET", "/bindings/stand-web/roles")
        refused = await call("POST", "/bindings/stand-web/roles/merger/token/read", status=409)
        return calc, web_, refused

    calc, web_, refused = _run(flow)
    assert _row(calc, "triager")["shared_with"] == ["ee-probe/web"]
    assert _row(web_, "triager")["shared_with"] == ["ee-probe/calc"]
    app = _row(web_, "merger")
    assert (app["holding"], app["readable"], app["app"]["id"]) == ("github-app", False, 4242)
    assert refused["error"] == "app_has_no_token" and "value" not in refused


def test_the_rows_alone_decide_and_put_binding_keeps_triager_off(rgw):
    """#568: on a gateway set up from a second-gateway bundle a pasted merger token and the
    row's switch make it merge; nothing gateway-wide is written. A later PUT /bindings (the
    page's binding form) keeps the repository's own triage switch."""
    async def flow(call):
        await _setup_stand(call)
        _as_added_gateway()
        await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": MERGER_TOKEN})
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": True})
        merger = _row(await call("GET", "/bindings/stand-calc/roles"), "merger")
        refused = await call("PUT", "/bindings/stand-calc/triager", {"enabled": True}, status=409)
        await call("PUT", "/bindings/stand-calc/roles/triager/token", {"value": TRIAGER_TOKEN})
        binding = ee_creds.load_roles()["bindings"]["stand-calc"]
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": "ee-probe/calc", "roles": binding["roles"],
                                                   "crews": binding["crews"]})
        return merger, refused

    merger, refused = _run(flow)
    assert (merger["held"], merger["switch"], merger["on"], merger["why_off"]) == (True, True, True, None)
    assert refused["error"] == "triager_no_account"  # no triager account here yet: never as automation
    assert not (rgw.tmp / "app-data" / ee_gateway.FILE).exists()  # nothing gateway-wide
    assert ee_gateway.step_runs("stand-calc", "merger") is True
    assert ee_creds.load_roles()["bindings"]["stand-calc"]["triager_off"] is True  # kept by PUT /bindings
    assert ee_gateway.step_runs("stand-calc", "triager") is False


def test_a_merger_token_never_lands_in_a_file_and_never_overwrites_another_roles_secret(rgw):
    async def flow(call):
        await _setup_stand(call)  # the merger's token is a file there, and its own reference
        await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": "glpat-twin-0007"})
        replaced = ee_creds.load_roles()["credentials"]["stand-merger"]
        # A triager that uses automation's account by name: replacing it must not touch automation's token.
        roles = ee_creds.load_roles()
        roles["bindings"]["stand-calc"]["roles"]["triager"] = "stand-automation"
        ee_creds.save_roles(roles)
        await call("PUT", "/bindings/stand-calc/roles/triager/token", {"value": TRIAGER_TOKEN})
        approver = await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": "glpat-op-0001"}, status=409)
        return replaced, approver

    replaced, approver = _run(flow)
    assert replaced == {"kind": "crew-vault", "name": "IR_EE_STAND_MERGER"}  # moved out of the file, in place
    assert not (ee_creds.secrets_dir() / "stand-merger").exists()
    roles = ee_creds.load_roles()
    assert ee_creds.token("stand-automation").value == "glpat-auto-0002"
    assert roles["bindings"]["stand-calc"]["roles"]["triager"] == "triager-stand-calc"
    assert approver["error"] == "merger_is_approver"  # ee-operator approves merges in this repository
    assert ee_creds.token("stand-merger").value == "glpat-twin-0007"  # the refused one stored nothing


def test_a_refused_read_is_one_audit_line_too_and_automations_account_is_not_shown(rgw):
    async def flow(call):
        await _setup_stand(call)
        roles = ee_creds.load_roles()
        roles["bindings"]["stand-calc"]["roles"].pop("triager")  # no triager of its own: never automation's (#568)
        ee_creds.save_roles(roles)
        row = _row(await call("GET", "/bindings/stand-calc/roles"), "triager")
        refused = await call("POST", "/bindings/stand-calc/roles/triager/token/read", status=404)
        return row, refused

    row, refused = _run(flow)
    assert (row["automation"], row["readable"], row["holding"], row["ref"]) == (False, False, "none", None)
    assert refused["error"] == "credential_not_found" and "value" not in refused
    reads = [a for a in rgw.audit if a["op"] == "binding_role_token_read"]
    assert [a["outcome"] for a in reads] == ["denied"]


def test_the_merger_row_says_why_merging_cannot_be_turned_on_without_approvers(rgw):
    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": False})
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": []})
        return _row(await call("GET", "/bindings/stand-calc/roles"), "merger")

    row = _run(flow)
    assert (row["on"], row["why_off"]) == (False, "name who approves merges first")


def test_a_save_never_removes_a_vault_entry_another_credential_names(rgw):
    """The check of a merger token uses the vault name IR_EE_NEW_MERGER_<binding>; a credential
    that already uses that name keeps its secret, and the save is refused without touching it."""
    from kiro_crew.config.paths import config_dir
    from kiro_crew.secrets import SecretVault

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/someone-else/secret", {"value": "glpat-auto-0002", "vault": "IR_EE_NEW_MERGER_STAND_CALC"})
        return await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": MERGER_TOKEN}, status=409)

    refused = _run(flow)
    assert refused["error"] == "credential_exists"
    assert SecretVault(config_dir()).get("IR_EE_NEW_MERGER_STAND_CALC").reveal() == "glpat-auto-0002"


def test_a_merger_token_replaced_while_merging_is_on_must_be_an_account_of_its_own(rgw):
    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": True})
        out = {who: await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": tok}, status=409)
               for who, tok in (("automation", "glpat-auto-0002"), ("crew", "glpat-crew-0003"), ("triager", TRIAGER_TOKEN))}
        await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": "glpat-twin-0007"})  # the merger's own account
        return out

    out = _run(flow)
    assert {who: a["error"] for who, a in out.items()} == {w: "merger_login_shared" for w in ("automation", "crew", "triager")}
    assert ee_creds.token("stand-merger").value == "glpat-twin-0007"

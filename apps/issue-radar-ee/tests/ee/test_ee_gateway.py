"""What this gateway runs (T22, ``ee_gateway``): no gateway-wide triager or merger switch
(#568); each repository's own Merging and triage rows decide it."""

import asyncio
import json
import os
import stat

import pytest

from kirocrew_ee.issue_radar.backend import core_compat, ee_creds, ee_gateway, ee_setup_routes, ee_shim, ee_steps, ee_triage

RUN = {"stopped": False, "stopped_by": None, "stopped_at": None,  # #166: the Stop keys while running
       "draining": False, "draining_by": None, "draining_at": None}  # #393: and the Drain keys


@pytest.fixture
def gw(tmp_path, monkeypatch):
    monkeypatch.setattr(ee_gateway, "_path", lambda: tmp_path / ee_gateway.FILE)
    monkeypatch.setattr(ee_gateway, "_migrated_path", lambda: tmp_path / ee_gateway.MIGRATED_FILE)
    monkeypatch.setattr(ee_gateway, "_cache", None)
    monkeypatch.setattr(ee_triage, "store_path", lambda: tmp_path / "triage-crews.json")
    monkeypatch.setattr(ee_shim, "_start_problem", None)
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "roles.json")
    return tmp_path


def _store(gw, *, merger="merge", triager="tri", merger_off=None, triager_off=None, forge_roles=None,
           extra_bindings=None, creds=None):
    """A role store with one repository, stand-calc on gl.test. *merger* / *triager*: the
    binding's own reference (``None``: none)."""
    own = {k: v for k, v in (("merger", merger), ("triager", triager)) if v}
    binding = {"forge": "stand", "project": "ee/calc", "roles": {"automation": "auto", **own}}
    if merger_off is not None:
        binding["merger_off"] = merger_off
    if triager_off is not None:
        binding["triager_off"] = triager_off
    roles = {"version": 1, "secret_dirs": [],
             "credentials": {"auto": {"kind": "env", "name": "EE_AUTO"}, "merge": {"kind": "env", "name": "EE_MERGE"},
                             "tri": {"kind": "env", "name": "EE_TRI"}, **(creds or {})},
             "forges": {"stand": {"kind": "gitlab", "host": "gl.test", "roles": dict(forge_roles or {})}},
             "bindings": {"stand-calc": binding, **(extra_bindings or {})}}
    (gw / "roles.json").write_text(json.dumps(roles))
    return roles


def _read_store(gw):
    return json.loads((gw / "roles.json").read_text())


def test_no_file_means_the_factory_runs(gw):
    assert ee_gateway.state() == {"problem": None, **RUN}
    assert not (gw / ee_gateway.FILE).exists()


def test_an_earlier_file_with_the_two_switches_is_read_as_valid_and_kept_until_the_migration(gw):
    p = gw / ee_gateway.FILE
    p.write_text(json.dumps({"version": 1, "triager": False, "merger": True}))
    assert ee_gateway.state() == {"problem": None, **RUN}
    ee_gateway.set_stopped(True, "ee-test via ee-config")
    doc = json.loads(p.read_text())
    assert doc["triager"] is False and doc["merger"] is True and doc["stopped"] is True
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    ee_gateway.set_stopped(False, "ee-test via ee-config")
    assert json.loads(p.read_text()) == {"version": 1, "triager": False, "merger": True}


@pytest.mark.parametrize("text", ["{", "[]", '{"version": 2}', '{"version": 1, "merger": "no"}',
                                  '{"version": 1, "lease": true}', b"\xff\xfe{", "[" * 100000], ids=["truncated", "list", "v2", "not-bool", "unknown-key", "not-utf8", "deep"])
def test_a_broken_file_fails_closed_and_says_so(gw, text):
    (gw / ee_gateway.FILE).write_bytes(text if isinstance(text, bytes) else text.encode())
    st = ee_gateway.state()
    assert st["problem"] and st["stopped"] is True
    assert "triager" not in st and "merger" not in st
    check = ee_setup_routes.setup_check()
    assert "gateway_switches_invalid" in [p["code"] for p in check["problems"]]


@pytest.mark.parametrize("body", [{}, {"merger": False}, {"triager": True}, {"merger": "off"}, {"lease": True}, []])
def test_put_refuses_the_gateway_wide_switches_and_anything_else(gw, body):
    with pytest.raises(ee_setup_routes.SetupError) as err:
        ee_gateway._parse(body)
    assert (err.value.status, err.value.code) == (400, "bad_request")
    if isinstance(body, dict) and {"triager", "merger"} & set(body):
        assert err.value.message == ee_gateway.ROLES_PER_REPOSITORY
    assert not (gw / ee_gateway.FILE).exists()


def test_setup_check_names_no_gateway_wide_switch(gw):
    check = ee_setup_routes.setup_check()
    assert check["gateway"] == {"problem": None, **RUN}
    assert not {"triager_off", "merger_off", "role_not_on_this_gateway"} & {w["code"] for w in check["warnings"]}


def test_a_step_runs_only_where_its_repository_row_has_an_account_and_is_on(gw, monkeypatch):
    _store(gw, merger_off=False, triager_off=False)
    assert ee_gateway.step_runs("stand-calc", "merger") and ee_gateway.step_runs("stand-calc", "triager")
    assert ee_steps.may_run("stand-calc", "merger") is True
    _store(gw, merger_off=True, triager_off=False)
    assert ee_gateway.step_runs("stand-calc", "merger") is False and ee_gateway.step_runs("stand-calc", "triager")
    assert ee_steps.may_run("stand-calc", "merger") is False
    _store(gw, merger=None, triager=None, merger_off=False, triager_off=False)  # no account of its own
    assert ee_gateway.step_runs("stand-calc", "merger") is False
    assert ee_gateway.step_runs("stand-calc", "triager") is False  # never as automation (#568)
    _store(gw, merger=None, triager=None, merger_off=False, triager_off=False,
           forge_roles={"merger": "merge", "triager": "tri"})  # the code host's own accounts count
    assert ee_gateway.step_runs("stand-calc", "merger") and ee_gateway.step_runs("stand-calc", "triager")
    _store(gw, merger_off=False, triager_off=False)
    monkeypatch.setattr(ee_shim, "_start_problem", "install failed")
    assert ee_gateway.step_runs("stand-calc", "merger") is False
    assert ee_gateway.step_runs(None, "merger") is True  # a repository without a binding


def test_merger_accounts_count_the_rows_with_an_account_whatever_their_switch(gw):
    # review of !611: the first gateway holds its merger account also while "Merges here" is off
    _store(gw, merger_off=True, extra_bindings={
        "stand-two": {"forge": "stand", "project": "ee/two", "roles": {"triager": "tri"}}})
    assert ee_gateway.merges_count() == 0
    assert ee_gateway.merger_accounts_count() == 1
    (gw / "roles.json").write_text("{not json")
    assert ee_gateway.merger_accounts_count() is None


def test_merges_counts_the_repositories_this_gateway_merges(gw):
    assert ee_gateway.merges_count() == 0  # no role store: no repository
    _store(gw, merger_off=False, extra_bindings={
        "stand-two": {"forge": "stand", "project": "ee/two", "roles": {"merger": "merge"}, "merger_off": True},
        "stand-three": {"forge": "stand", "project": "ee/three", "roles": {}}})
    assert ee_gateway.merges_count() == 1
    (gw / "roles.json").write_text("{")
    assert ee_gateway.merges_count() is None  # cannot say: the release update asks as on the first gateway


def _triage_crew(gw, cid="c_triage"):
    ee_triage.put(cid, "stand-calc", "factory/triage-prompt.md")
    return {"id": cid, "name": "Triage"}


def test_a_triage_crew_works_only_where_its_repository_is_triaged_here(gw):
    triage, alpha = _triage_crew(gw), {"id": "c_alpha", "name": "Alpha"}
    _store(gw, triager_off=False)
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", triage) is None
    _store(gw, triager_off=True)
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", triage) == ee_gateway.REASON_TRIAGE_REPO_OFF
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", alpha) is None
    _store(gw, triager=None, triager_off=False)
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", triage) == ee_gateway.REASON_TRIAGER_NO_ACCOUNT
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", alpha) is None
    _store(gw, merger_off=True, triager_off=False)  # the merger has nothing to do with crews
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", triage) is None
    # #227: Stop (#166) comes first; it holds every crew of the gateway
    ee_gateway.set_stopped(True, "ee-test via ee-config")
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", triage) == ee_gateway.REASON_STOPPED
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", alpha) == ee_gateway.REASON_STOPPED


def test_without_shims_only_bound_repositories_stop(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import identity

    monkeypatch.setattr(identity, "binding_for", lambda host, project: "b1" if project == "ee/calc" else None)
    monkeypatch.setattr(ee_shim, "_start_problem", "install failed")
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", {"id": "c1"}) == ee_gateway.SHIMS_DOWN
    assert ee_gateway.crew_off_reason("gl.test", "up", "stream", {"id": "c1"}) is None


class _Key:
    host, owner, repo = "gl.test", "ee", "calc"


def test_the_sweep_stands_down_only_the_crews_that_do_not_run_here(gw, monkeypatch):
    triage, alpha = _triage_crew(gw), {"id": "c_alpha", "name": "Alpha"}
    revoked = []

    async def stand_down(state, crews, reason):
        revoked.append(([c["id"] for c in crews], reason))
        return len(crews)

    monkeypatch.setattr(ee_gateway, "stand_down", stand_down)
    _store(gw, triager_off=False)
    assert asyncio.run(ee_gateway.on_sweep(object(), _Key, [triage, alpha])) == [triage, alpha]
    assert revoked == []
    _store(gw, triager_off=True)
    assert asyncio.run(ee_gateway.on_sweep(object(), _Key, [triage, alpha])) == [alpha]
    assert revoked == [(["c_triage"], ee_gateway.REASON_TRIAGE_REPO_OFF)]


def test_stand_down_spares_a_crew_mid_turn(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import crew_runtime_supervision as sup
    from kirocrew_ee.issue_radar.backend.crew_runtime_session import _slot_key

    calls = []

    async def revoke(state, crew, reason=""):
        calls.append(crew["id"])
        return True

    monkeypatch.setattr(sup, "revoke_crew_execution", revoke)
    busy, idle = {"id": "c_busy", "name": "Busy"}, {"id": "c_idle", "name": "Idle"}

    class Slot:
        running = True

    class State:
        def get_slot(self, key):
            return Slot() if key == _slot_key(busy) else None

    assert asyncio.run(ee_gateway.stand_down(State(), [busy, idle], "x")) == 1
    assert calls == ["c_idle"]


def test_the_triage_prompt_says_how_two_gateways_stay_harmless(gw, monkeypatch):
    triage = _triage_crew(gw)
    monkeypatch.setattr(ee_creds, "load_roles", lambda: {"bindings": {"stand-calc": {"project": "ee/calc"}}})
    monkeypatch.setattr(ee_steps, "read_default_branch_file", lambda *a, **k: ("Sort issues.", "a" * 40))
    text = ee_triage.extra_prompt("ee", "calc", triage)
    assert ee_triage.TWO_GATEWAYS in text and text.index(ee_triage.TWO_GATEWAYS) < text.index("Sort issues.")
    assert "tier label" in ee_triage.TWO_GATEWAYS and "<!-- factory-triage -->" in ee_triage.TWO_GATEWAYS
    # #88: a person's request for a new triage is not blocked by the tier or comment it replaces.
    assert ("still carries `factory::for_triage`" in ee_triage.TWO_GATEWAYS
            and "a triage comment newer than the label" in ee_triage.TWO_GATEWAYS)


def test_an_unreadable_triage_store_says_why(gw):
    (gw / "triage-crews.json").write_text("{")
    _store(gw, triager_off=True)
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", {"id": "c_x"}) == ee_gateway.REASON_TRIAGE_UNREADABLE


def test_the_gateway_routes_are_owner_only_json_and_never_agent_routes(gw, monkeypatch):
    import json as _json
    from pathlib import Path as _P
    from types import SimpleNamespace

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    owner = "owner-1"

    @web.middleware
    async def auth(request, handler):
        caller = request.headers.get("X-Test-Caller", "owner")
        if caller == "owner":
            request["user"], request["app"] = owner, ""
        elif caller == "crew":
            request["internal_auth"] = True
        else:
            request["user"], request["app"] = caller, ""
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[auth])
        app["state"] = SimpleNamespace(owner_id=owner)
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            async def call(method, body=None, *, caller="owner", ctype="application/json"):
                headers = {"X-Test-Caller": caller}
                kw = {}
                if body is not None:
                    headers["Content-Type"] = ctype
                    kw["data"] = _json.dumps(body)
                resp = await client.request(method, "/api/apps/issue-radar-ee/gateway", headers=headers, **kw)
                return resp.status, await resp.text()

            return {"get": await call("GET"),
                    "crew_get": await call("GET", caller="crew"),
                    "crew_put": await call("PUT", {"stopped": True}, caller="crew"),
                    "other_put": await call("PUT", {"stopped": True}, caller="someone-else"),
                    "text_put": await call("PUT", {"stopped": True}, ctype="text/plain"),
                    "switch_put": await call("PUT", {"merger": False}),
                    "put": await call("PUT", {"stopped": True})}

    out = asyncio.run(main())
    assert out["get"][0] == 200 and _json.loads(out["get"][1]) == {
        "problem": None, **RUN, "file": str(gw / ee_gateway.FILE), "written": False,
        "layouts": ["legacy", "kcfactory"], "finishing": 0, "hard_stop": core_compat.has_stop_slot_turn(),
        "held": None, "merges": 0, "merger_accounts": 0, "migrated": None}
    assert _json.loads(out["put"][1])["written"] is True  # #46: the answer says where, and whether it is there
    assert out["crew_get"][0] == 403 and out["crew_put"][0] == 403 and out["other_put"][0] == 403
    assert out["text_put"][0] == 415
    assert out["switch_put"][0] == 400 and ee_gateway.ROLES_PER_REPOSITORY in out["switch_put"][1]
    assert out["put"][0] == 200 and ee_gateway.state()["stopped"] is True
    manifest = _P(ee_gateway.__file__).resolve().parents[4] / "app" / "issue-radar-ee" / "app.json"
    if manifest.exists():
        agent = _json.loads(manifest.read_text()).get("agentRoutes") or []
        assert not [r for r in agent if "gateway" in str(r)]


def test_wake_crew_refuses_a_triage_crew_of_a_repository_not_triaged_here(gw, monkeypatch):
    from types import SimpleNamespace

    from kirocrew_ee.issue_radar.backend import crew_runtime_supervision as sup
    from kirocrew_ee.issue_radar.backend import provider

    triage = _triage_crew(gw)

    async def body(*a, **k):
        return True

    async def current(*a, **k):
        return None

    async def revoke(*a, **k):
        raise AssertionError("nothing to revoke from the wake itself")

    monkeypatch.setattr(sup, "_wake_crew_body", body)
    monkeypatch.setattr(sup, "_current_crew", current)
    monkeypatch.setattr(sup, "revoke_crew_execution", revoke)
    key = provider.key_from_parts("ee", "calc", "gitlab", "gl.test")
    _store(gw, triager_off=True)
    assert asyncio.run(sup.wake_crew(SimpleNamespace(), "ee", "calc", triage, "signal", None, key)) is False


# ------------------------------------------------- #568: the migration of the gateway-wide switches


MARK = ee_gateway.LEGACY_MARK_REF


def test_migration_a_role_off_for_the_gateway_is_off_for_every_repository(gw):
    _store(gw, merger_off=False, extra_bindings={
        "stand-two": {"forge": "stand", "project": "ee/two", "roles": {"merger": "merge", "triager": "tri"}}})
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, "triager": False, "merger": True}))
    merged = {b for b in ("stand-calc", "stand-two") if ee_gateway.role_here(b, "merger")}
    report = ee_gateway.migrate_role_switches()
    roles = _read_store(gw)
    assert report["triager_off"] == ["stand-calc", "stand-two"] and report["merger_off"] == []
    assert all(b["triager_off"] is True for b in roles["bindings"].values())
    # what merged before merges after, and nothing else starts
    assert {b for b in ("stand-calc", "stand-two") if ee_gateway.role_here(b, "merger")} == merged
    assert not any(ee_gateway.role_here(b, "triager") for b in ("stand-calc", "stand-two"))
    assert json.loads((gw / ee_gateway.FILE).read_text()) == {"version": 1}  # the two keys are gone
    assert ee_gateway.migrated() == report and ee_gateway.get_state()["migrated"] == report
    assert ee_gateway.migrate_role_switches() is None  # once


def test_migration_a_row_that_carried_the_mark_has_no_account_and_is_off(gw):
    _store(gw, merger=MARK, triager=MARK, forge_roles={"merger": MARK, "triager": MARK},
           creds={MARK: {"kind": "not-carried"}})
    report = ee_gateway.migrate_role_switches()
    roles = _read_store(gw)
    binding = roles["bindings"]["stand-calc"]
    assert "merger" not in binding["roles"] and "triager" not in binding["roles"]
    assert binding["merger_off"] is True and binding["triager_off"] is True
    assert roles["forges"]["stand"]["roles"] == {}
    assert MARK not in roles["credentials"]  # nothing names it any more
    assert sorted((m["binding"], m["role"]) for m in report["mark_removed"]) == [
        ("stand-calc", "merger"), ("stand-calc", "triager")]
    assert report["needs_account"] == []
    assert not ee_gateway.role_here("stand-calc", "merger") and not ee_gateway.role_here("stand-calc", "triager")


def _redmine(gw, monkeypatch, keys):
    from kirocrew_ee.issue_radar.backend import redmine_tracker

    path = gw / "trackers.json"
    monkeypatch.setattr(redmine_tracker, "TRACKERS_FILE", path)
    path.write_text(json.dumps({"gl.test/ee/calc": {"kind": "redmine", "url": "https://rm.test", "keys": keys},
                                "gl.test/ee/other": {"kind": "redmine", "url": "https://rm.test",
                                                     "keys": {"automation": "auto"}}}))
    return path


def test_migration_drops_the_mark_from_a_redmine_tracker_before_its_credential(gw, monkeypatch):
    # review of !611: an older second-gateway bundle could name the mark in a Redmine
    # tracker's keys; deleting the credential then left those keys naming nothing.
    _store(gw, merger="merge", triager="tri", creds={MARK: {"kind": "not-carried"}})
    path = _redmine(gw, monkeypatch, {"automation": "auto", "merger": MARK, "triager": MARK})
    report = ee_gateway.migrate_role_switches()
    trackers = json.loads(path.read_text())
    assert trackers["gl.test/ee/calc"]["keys"] == {"automation": "auto"}
    assert trackers["gl.test/ee/other"]["keys"] == {"automation": "auto"}  # another tracker as it was
    roles = _read_store(gw)
    assert MARK not in roles["credentials"]
    binding = roles["bindings"]["stand-calc"]
    assert binding["merger_off"] is True and binding["triager_off"] is True
    assert {(m["binding"], m["role"], m.get("tracker")) for m in report["mark_removed"]} == {
        ("stand-calc", "merger", "gl.test/ee/calc"), ("stand-calc", "triager", "gl.test/ee/calc")}
    assert ee_setup_routes._users(roles, MARK) == []  # nothing names it, a tracker key included


def test_migration_keeps_both_stores_when_the_role_store_cannot_be_saved(gw, monkeypatch):
    _store(gw, creds={MARK: {"kind": "not-carried"}})
    path = _redmine(gw, monkeypatch, {"merger": MARK})
    before = path.read_text()

    def refuse(_roles):
        raise OSError("disk full")

    monkeypatch.setattr(ee_creds, "save_roles", refuse)
    assert ee_gateway.migrate_role_switches() is None  # tried again at the next start
    assert path.read_text() == before  # the tracker key is back
    assert MARK in _read_store(gw)["credentials"] and not (gw / ee_gateway.MIGRATED_FILE).exists()


def test_a_cleanup_that_cannot_write_never_stops_the_start(gw, monkeypatch):
    # review of !611: dropping the old keys writes the switch file; a full or read-only
    # volume must not stop the gateway's start, before or after the record exists.
    _store(gw, merger_off=False)
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, "triager": False, "merger": True}))

    def refuse(_doc):
        raise OSError("read-only file system")

    monkeypatch.setattr(ee_gateway, "_write", refuse)
    report = ee_gateway.migrate_role_switches()
    assert report is not None and report["triager_off"] == ["stand-calc"]
    assert (gw / ee_gateway.MIGRATED_FILE).exists()
    assert ee_gateway.migrate_role_switches() is None  # the next start: the cleanup fails again, quietly
    assert not ee_gateway.role_here("stand-calc", "triager")  # the left-over key counts for nothing


def test_migration_a_role_that_ran_on_automation_is_off_and_named(gw):
    _store(gw, merger=None, triager=None, merger_off=False)  # both ran on automation by fallback
    report = ee_gateway.migrate_role_switches()
    binding = _read_store(gw)["bindings"]["stand-calc"]
    assert binding["merger_off"] is True and binding["triager_off"] is True
    assert sorted((n["binding"], n["role"]) for n in report["needs_account"]) == [
        ("stand-calc", "merger"), ("stand-calc", "triager")]
    assert report["mark_removed"] == [] and report["triager_off"] == [] and report["merger_off"] == []


def test_a_start_cut_off_after_the_roles_save_still_reports_what_it_changed(gw, monkeypatch):
    # review of !611: roles.json is saved, then the start stops before the record is written;
    # the next start sees the switches already off, and must still name what needs an account.
    _store(gw, merger=None, triager=None, merger_off=False)  # both ran on automation by fallback
    real = ee_creds._write_private

    def cut_off(path, text):
        if path == gw / ee_gateway.MIGRATED_FILE:
            raise OSError("the gateway stopped here")
        return real(path, text)

    monkeypatch.setattr(ee_creds, "_write_private", cut_off)
    assert ee_gateway.migrate_role_switches() is None
    assert _read_store(gw)["bindings"]["stand-calc"]["merger_off"] is True  # the roles save went through
    assert (gw / ee_gateway.PENDING_FILE).exists()
    monkeypatch.setattr(ee_creds, "_write_private", real)
    report = ee_gateway.migrate_role_switches()
    assert sorted((n["binding"], n["role"]) for n in report["needs_account"]) == [
        ("stand-calc", "merger"), ("stand-calc", "triager")]
    assert ee_gateway.migrated() == report and not (gw / ee_gateway.PENDING_FILE).exists()


def test_migration_keeps_a_repository_that_merges_and_triages_with_its_own_accounts(gw):
    _store(gw, merger_off=False, triager_off=False)
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, "triager": True, "merger": True,
                                                  "stopped": True, "stopped_by": "x via ee-config",
                                                  "stopped_at": "2026-11-30T10:00:00Z"}))
    report = ee_gateway.migrate_role_switches()
    assert not any(report[k] for k in ("triager_off", "merger_off", "mark_removed", "needs_account"))
    assert ee_gateway.role_here("stand-calc", "merger") and ee_gateway.role_here("stand-calc", "triager")
    doc = json.loads((gw / ee_gateway.FILE).read_text())
    assert "merger" not in doc and "triager" not in doc and doc["stopped"] is True  # Stop is kept


def test_until_the_migration_ran_a_legacy_off_switch_still_holds_the_role(gw, monkeypatch):
    """Review of !611: a migration that fails is tried again at the next start; until then the
    switch file's `"triager": false` keeps that role off on every repository, as before."""
    from kirocrew_ee.issue_radar.backend import ee_setup_routes

    _store(gw, merger_off=False, triager_off=False)
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, "triager": False, "merger": True}))

    def broken(change):
        raise OSError("disk full")

    monkeypatch.setattr(ee_setup_routes, "_mutate", broken)
    assert ee_gateway.migrate_role_switches() is None
    assert json.loads((gw / ee_gateway.FILE).read_text())["triager"] is False  # kept for the next start
    assert not ee_gateway.role_here("stand-calc", "triager")
    assert ee_gateway.role_here("stand-calc", "merger")
    assert not ee_gateway.step_runs("stand-calc", "triager")


def test_once_migrated_a_left_over_legacy_key_holds_nothing_and_goes(gw):
    """Review of !611: a switch file that was not valid at the migration keeps its old keys;
    once the record is written they decide nothing, and the next start drops them."""
    _store(gw, merger_off=False, triager_off=False)
    (gw / ee_gateway.MIGRATED_FILE).write_text(json.dumps({"version": 1}))
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, "triager": False, "merger": False}))
    assert ee_gateway.role_here("stand-calc", "triager") and ee_gateway.role_here("stand-calc", "merger")
    assert ee_gateway.migrate_role_switches() is None
    assert json.loads((gw / ee_gateway.FILE).read_text()) == {"version": 1}


def test_migration_waits_for_a_role_store_it_can_read(gw):
    (gw / "roles.json").write_text("{")
    assert ee_gateway.migrate_role_switches() is None
    assert not (gw / ee_gateway.MIGRATED_FILE).exists()  # tried again at the next start


# ------------------------------------------------- #518, #568: a gateway that serves no repository


def _marked(gw):
    """A role store as an earlier second-gateway bundle wrote it, before its migration."""
    return _store(gw, merger=MARK, triager=MARK, forge_roles={"automation": "auto", "merger": MARK, "triager": MARK},
                  creds={MARK: {"kind": "not-carried"}})


def _moved(gw, operator: dict):
    """A role store as a moved bundle leaves it: the merger and triager carried, the person's
    operator token left out (`not-carried`) until the person types it."""
    roles = {"version": 1, "secret_dirs": [],
             "credentials": {"op": operator, "auto": {"kind": "env", "name": "EE_AUTO"},
                             "merge": {"kind": "env", "name": "EE_MERGE"}, "crew-a": {"kind": "env", "name": "EE_A"}},
             "forges": {"stand": {"kind": "gitlab", "host": "gl.test",
                                  "roles": {"automation": "auto", "merger": "merge", "triager": "auto",
                                            "operator": "op"}}},
             "bindings": {"stand-calc": {"forge": "stand", "project": "ee/calc", "crews": {"c_a": "crew-a"}}}}
    (gw / "roles.json").write_text(json.dumps(roles))
    return roles


def _offline_check(monkeypatch):
    """setup_check without the forge: no token expiries, gates or repository reads."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    monkeypatch.setattr(ee_setup_routes, "_token_expiries", lambda roles, problems, warnings, fresh=False: [])
    monkeypatch.setattr(ee_setup_routes, "_cached_gate", lambda roles, bid, fresh=False: {"binding": bid})
    monkeypatch.setattr(ee_setup_routes, "_gate_warning", lambda gate: None)
    monkeypatch.setattr(ee_setup_routes, "merger_people_problems", lambda roles, last: [])
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {})
    monkeypatch.setattr(ee_repo_state, "factory_state", lambda steps, bid: {})
    monkeypatch.setattr(ee_repo_state, "_merger_reports", lambda found, bid: [])
    monkeypatch.setattr(ee_repo_state, "merger_rights", lambda bid: None)
    monkeypatch.setattr(ee_repo_state, "_factory_item", lambda found, reports=None, rights=None: {})
    return ee_setup_routes.setup_check


def test_setup_check_lists_a_not_carried_operator_until_its_value_is_set(gw, monkeypatch):
    """#235: after a moved bundle the operator's credential is `not-carried`; GET /setup/check
    lists `credential_not_carried` for it (step 8 of the move reads that), and once the person
    has entered a value it is gone."""
    check = _offline_check(monkeypatch)
    _moved(gw, {"kind": "not-carried"})
    found = [w for w in check()["warnings"] if w["code"] == "credential_not_carried"]
    assert [(w["role"], "op" in w["detail"]) for w in found] == [("operator", True)], found
    _moved(gw, {"kind": "crew-vault", "name": "IR_EE_OPERATOR_TOKEN"})
    assert not [w for w in check()["warnings"] if w["code"] == "credential_not_carried"]


def test_not_carried_notes_name_every_role_a_binding_uses_and_spare_the_old_mark(gw):
    roles = _moved(gw, {"kind": "not-carried"})
    roles["credentials"]["crew-a"] = {"kind": "not-carried"}
    notes = ee_setup_routes.not_carried_warnings(roles)
    assert sorted((n["role"], n["code"]) for n in notes) == [("crew:c_a", "credential_not_carried"),
                                                             ("operator", "credential_not_carried")]
    # The mark of an earlier added gateway, before its migration: the rows show no account.
    assert ee_setup_routes.not_carried_warnings(_marked(gw)) == []


def test_the_old_mark_holds_no_merger_secret_to_warn_about(gw):
    roles = _marked(gw)
    assert ee_setup_routes.merger_secret_warnings(roles) == []
    roles["credentials"]["merge-file"] = {"kind": "file", "path": str(gw / "merger.token")}
    roles["forges"]["stand"]["roles"]["merger"] = "merge-file"
    roles["bindings"]["stand-calc"]["roles"]["merger"] = "merge-file"
    assert [w["code"] for w in ee_setup_routes.merger_secret_warnings(roles)] == ["merger_secret_crew_readable"]


def _unread_factory(monkeypatch):
    """The set-up line of a repository no step of this gateway reads: `factory_not_read_here`."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    monkeypatch.setattr(ee_repo_state, "_factory_item", lambda found, reports=None, rights=None: {
        "code": ee_repo_state.NOT_READ_HERE, "detail": "no step of this repository runs on this gateway"})


def test_a_gateway_that_serves_no_repository_says_its_normal_state_once(gw, monkeypatch):
    check = _offline_check(monkeypatch)
    _unread_factory(monkeypatch)
    _store(gw, merger=None, triager=None, merger_off=True, triager_off=True)
    out = check()
    assert "factory_not_read_here" not in [w["code"] for w in out["warnings"]], out["warnings"]
    (entry,) = out["as_expected"]
    assert entry["code"] == "serves_no_repository" and "factory_not_read_here" in entry["codes"]
    assert entry["detail"] == ("This gateway merges and triages no repository: each repository's Merging and "
                               "triage block on that repository's settings page says who does. So it did not read "
                               "the factory files (factory.yml and the merger) of those repositories; it reads them "
                               "once it merges or triages one: turn on Merges here or Triages here there.")
    assert [w["code"] for w in entry["lines"]] == entry["codes"]
    assert out["ok"] is (not out["problems"])  # as_expected never changes ok


def test_a_gateway_that_merges_a_repository_warns_as_before(gw, monkeypatch):
    check = _offline_check(monkeypatch)
    _unread_factory(monkeypatch)
    _store(gw, merger_off=False, triager_off=True)
    out = check()
    assert out["as_expected"] == []
    assert "factory_not_read_here" in [w["code"] for w in out["warnings"]]


# ------------------------------------------------- #538: each warning names what it is about


def test_on_a_gateway_with_two_repositories_each_warning_names_its_repository_or_host(gw, monkeypatch):
    """The walk of 2026-11-29: a GitLab repository connected earlier and a GitHub one just set up.
    A warning about one repository names it, and one about a code host's own account names the host."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    check = _offline_check(monkeypatch)
    monkeypatch.setattr(ee_setup_routes, "_token_expiries", lambda roles, problems, warnings, fresh=False: warnings.append(
        {"code": "token_expiring", "ref": "auto", "forge": "stand", "message": "auto (automation): expires in 5 days"}) or [])
    monkeypatch.setattr(ee_repo_state, "factory_state", lambda steps, bid: {
        "state": "unknown", "read_here": False, "steps": ["triager"], "stopped_by": ["triager_no_account"]})
    monkeypatch.setattr(ee_repo_state, "_factory_item", lambda found, reports=None, rights=None: {
        "code": ee_repo_state.NOT_READ_HERE, "detail": "no step runs here"} if found["binding"] == "gh-dogwalk" else {})
    roles = {"version": 1, "secret_dirs": [],
             "credentials": {"auto": {"kind": "env", "name": "EE_AUTO"}, "gl-merger": {"kind": "crew-vault", "name": "M"},
                             "gh-merger": {"kind": "env", "name": "EE_GH_MERGER"}},
             "forges": {"stand": {"kind": "gitlab", "host": "gl.test", "roles": {"automation": "auto", "merger": "gl-merger"}},
                        "github-com": {"kind": "github", "host": "github.com", "roles": {}},
                        "lone": {"kind": "gitlab", "host": "gl.lone.test", "roles": {}}},
             "bindings": {"stand-calc": {"forge": "stand", "project": "ee/calc", "roles": {}},
                          "gh-dogwalk": {"forge": "github-com", "project": "migh000/DOGWALK",
                                         "roles": {"automation": "auto", "merger": "gh-merger"}}}}
    (gw / "roles.json").write_text(json.dumps(roles))
    monkeypatch.setattr(ee_setup_routes, "_vault_entry_missing", lambda spec: False)
    out = check()
    where = {w["code"]: w.get("where") for w in out["warnings"]}
    assert where["factory_not_read_here"] == "migh000/DOGWALK"
    assert where["merger_secret_crew_readable"] == "migh000/DOGWALK"  # only that repository's merger uses it
    assert where["token_expiring"] == "gl.test"  # the code host's own automation, shared by both
    kinds = {w["code"]: w.get("where_kind") for w in out["warnings"]}
    assert kinds["factory_not_read_here"] == "repository" and kinds["token_expiring"] == "host"
    # A problem is named the same way: a code host with no app account and no repository yet.
    lone = next(p for p in out["problems"] if p["code"] == "automation_missing" and p.get("forge") == "lone")
    assert (lone["where"], lone["where_kind"]) == ("gl.lone.test", "host")
    unread = next(w for w in out["warnings"] if w["code"] == "factory_not_read_here")
    assert unread["fix"] == ("Nothing to do if another gateway runs this repository's steps. To read it here, "
                            "give the triager an account of its own in its row (Merging and triage).")
    assert unread["detail"].startswith("migh000/DOGWALK: ")  # the terminal's check still names it


def test_get_gateway_with_running_1_names_what_runs(gw, monkeypatch):
    """#574, review of !608: `carrier stop --force` asks GET /gateway?running=1; the route maps the
    query to `running`, and a plain GET while not stopped leaves it out."""
    import json as _json
    from types import SimpleNamespace

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)

    @web.middleware
    async def auth(request, handler):
        request["user"], request["app"] = "owner-1", ""
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[auth])
        app["state"] = SimpleNamespace(owner_id="owner-1")
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            plain = await client.get("/api/apps/issue-radar-ee/gateway")
            asked = await client.get("/api/apps/issue-radar-ee/gateway?running=1")
            return _json.loads(await plain.text()), _json.loads(await asked.text())

    plain, asked = asyncio.run(main())
    assert "running" not in plain
    assert asked["running"] == {"crews": [], "steps": []}

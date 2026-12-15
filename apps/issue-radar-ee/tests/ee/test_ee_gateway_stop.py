"""Stop, Hard stop and Resume for the factory on one gateway (#166,
``docs/designs/gateway-stop.md``). The numbers in the test names are the design's
done-check tests; the step runner's part is in ``test_ee_steps.py`` and the CLI's in
``tests/install/test_ee_config_cli.py``."""

import asyncio
import json

import pytest
from test.eefork.ee_issue_radar_crew_runtime_helpers import _FakeSlot, _FakeState

from kirocrew_ee.issue_radar.backend import (
    core_compat,
    crew_runtime_session,
    crew_runtime_supervision,
    crew_store,
    ee_gateway,
    ee_setup_routes,
    ee_shim,
    ee_steps,
    ee_triage,
    store,
    watch,
)

WHO = "owner-1 via dashboard"


@pytest.fixture
def gw(tmp_path, monkeypatch):
    monkeypatch.setattr(ee_gateway, "_path", lambda: tmp_path / ee_gateway.FILE)
    monkeypatch.setattr(ee_gateway, "_cache", None)
    monkeypatch.setattr(ee_gateway, "_hard_task", None)
    monkeypatch.setattr(ee_triage, "store_path", lambda: tmp_path / "triage-crews.json")
    monkeypatch.setattr(ee_shim, "_start_problem", None)
    monkeypatch.setattr(ee_steps, "_running", set())
    monkeypatch.setattr(ee_steps, "_legacy", None)
    monkeypatch.setattr(ee_steps, "hard_stop_steps", lambda: 0)
    monkeypatch.setattr(watch, "_pass_event", None)
    monkeypatch.setattr(watch, "_resume_requested", False)
    return tmp_path


class _State(_FakeState):
    """The fake gateway state with the core's slot registry (``_slots``)."""

    def __init__(self) -> None:
        super().__init__()
        self._slots = self.slots

    def add(self, key: str, running: bool = False) -> _FakeSlot:
        slot = _FakeSlot(key)
        slot.running = running
        slot._stop_state = None
        self.slots[key] = slot
        return slot


def _crews(monkeypatch, crews):
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(crew_store, "list_crews", lambda owner, repo, scope=None: list(crews))


def _revokes(monkeypatch):
    revoked = []

    async def revoke(state, crew, reason=""):
        revoked.append((crew["id"], reason))
        return True

    monkeypatch.setattr(crew_runtime_supervision, "revoke_crew_execution", revoke)
    return revoked


class _Recorder:
    """``core_compat.stop_slot_turn`` as the design's tests use it: each call is
    recorded and marks the slot ``soft_pending``; "ignores the cancel" means the slot
    keeps ``running``."""

    def __init__(self, monkeypatch, ends=()):
        self.calls: list[str] = []
        self.subagents: list[str] = []
        self.ends = set(ends)

        async def stop(state, slot, *, source, escalate=True):
            assert source == "ee-hard-stop" and escalate is True
            self.calls.append(slot.key)
            slot._stop_state = "soft_pending"
            if slot.key in self.ends:
                slot.running = False
            return {"ok": True}

        async def cancel(state, slot):
            self.subagents.append(slot.key)

        monkeypatch.setattr(core_compat, "has_stop_slot_turn", lambda: True)
        monkeypatch.setattr(core_compat, "stop_slot_turn", stop)
        monkeypatch.setattr(core_compat, "cancel_subagents", cancel)


class _Key:
    host, owner, repo = "gl.test", "ee", "calc"


# ------------------------------------------------------------------ the file


def test_stop_writes_the_three_keys_and_resume_removes_them(gw):
    st = ee_gateway.set_stopped(True, WHO)
    assert (st["stopped"], st["stopped_by"]) == (True, WHO) and ee_gateway.STOPPED_AT_RE.match(st["stopped_at"])
    doc = json.loads((gw / ee_gateway.FILE).read_text())
    assert doc == {"version": 1, "stopped": True, "stopped_by": WHO, "stopped_at": st["stopped_at"]}
    again = ee_gateway.set_stopped(True, "someone else via ee-config")  # a second Stop keeps the first
    assert (again["stopped_by"], again["stopped_at"]) == (WHO, st["stopped_at"])
    ee_gateway.set_stopped(False, WHO)
    assert json.loads((gw / ee_gateway.FILE).read_text()) == {"version": 1}
    assert ee_gateway.stopped() is False


@pytest.mark.parametrize("doc", [
    {"stopped": True},
    {"stopped": False, "stopped_by": "x", "stopped_at": "2026-11-20T15:00:00Z"},
    {"stopped": True, "stopped_by": "", "stopped_at": "2026-11-20T15:00:00Z"},
    {"stopped": True, "stopped_by": "x" * 256, "stopped_at": "2026-11-20T15:00:00Z"},
    {"stopped": True, "stopped_by": "x", "stopped_at": "yesterday"},
], ids=["alone", "false", "empty-who", "long-who", "bad-time"])
def test_stop_keys_that_do_not_fit_make_the_file_invalid(gw, doc):
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, **doc}))
    st = ee_gateway.state()
    assert st["problem"] and st["stopped"] is True


def test_5_a_gateway_wide_switch_is_refused_and_never_resumes(gw):
    """Design test 5, since #568: there is no gateway-wide switch; asking for one is refused
    and leaves the Stop as it was (the CLI's half is in ``tests/install``)."""
    ee_gateway.set_stopped(True, WHO)
    with pytest.raises(ee_setup_routes.SetupError):
        ee_gateway._parse({"merger": True})
    st = ee_gateway.state()
    assert (st["stopped"], st["stopped_by"]) == (True, WHO)


def test_5_a_config_cannot_carry_stopped(gw):
    from kirocrew_ee.issue_radar.backend import ee_config

    with pytest.raises(ee_config.ConfigInvalid) as err:
        ee_config.parse({"version": ee_config.SCHEMA_VERSION, "gateway": {"stopped": True}}, None, {})
    assert err.value.code == "config_invalid"
    assert "gateway" in [p["path"] for p in err.value.problems]  # #568: no gateway key at all


def test_6_a_stopped_file_read_at_start_up_keeps_everything_stopped(gw, monkeypatch):
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, "stopped": True, "stopped_by": WHO,
                                                  "stopped_at": "2026-11-20T15:00:00Z"}))
    monkeypatch.setattr(ee_gateway, "_cache", None)  # a fresh process
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", {"id": "c_alpha"}) == ee_gateway.REASON_STOPPED
    assert ee_steps.may_run("b1", "merger") is False and ee_steps.may_run("b1", "triager") is False


def test_6_an_unreadable_file_counts_as_stopped_and_resume_writes_nothing(gw):
    p = gw / ee_gateway.FILE
    p.write_text("{")
    assert ee_gateway.stopped() is True
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", {"id": "c_alpha"}) == ee_gateway.REASON_STOPPED
    with pytest.raises(ee_gateway.GatewayError) as err:
        ee_gateway.set_stopped(False, WHO)
    assert (err.value.status, err.value.code) == (409, "gateway_switches_invalid")
    assert p.read_text() == "{"
    check = ee_setup_routes.setup_check()
    bad = next(x for x in check["problems"] if x["code"] == "gateway_switches_invalid")
    assert "the factory is stopped" in bad["message"]
    st = ee_gateway.set_stopped(True, WHO)  # Stop still works
    assert (st["problem"], st["stopped"]) == (None, True)


def test_setup_check_warns_while_stopped(gw):
    assert "gateway_stopped" not in {w["code"] for w in ee_setup_routes.setup_check()["warnings"]}
    ee_gateway.set_stopped(True, WHO)
    warn = next(w for w in ee_setup_routes.setup_check()["warnings"] if w["code"] == "gateway_stopped")
    assert WHO in warn["detail"]


# ------------------------------------------------------------------ Stop


def test_1_stop_stands_down_idle_crews_before_it_answers(gw, monkeypatch):
    idle, busy = {"id": "c_idle"}, {"id": "c_busy"}
    _crews(monkeypatch, [idle, busy])
    revoked = _revokes(monkeypatch)
    state = _State()
    state.add(crew_runtime_session._slot_key(busy), running=True)
    assert asyncio.run(ee_gateway.stop(state, WHO)) == {}
    assert revoked == [("c_idle", ee_gateway.REASON_STOPPED)]  # no watcher pass in between
    assert ee_gateway.crew_off_reason("gl.test", "ee", "calc", idle) == ee_gateway.REASON_STOPPED


def test_1_a_watcher_pass_wakes_no_crew_while_stopped(gw, monkeypatch):
    revoked = _revokes(monkeypatch)
    ee_gateway.set_stopped(True, WHO)
    alpha = {"id": "c_alpha"}
    assert asyncio.run(ee_gateway.on_sweep(_State(), _Key, [alpha])) == []
    assert revoked == [("c_alpha", ee_gateway.REASON_STOPPED)]


def test_1_wake_crew_refuses_while_stopped(gw, monkeypatch):
    from types import SimpleNamespace

    from kirocrew_ee.issue_radar.backend import provider

    async def body(*a, **k):
        raise AssertionError("no turn while stopped")

    async def current(*a, **k):
        return None

    monkeypatch.setattr(crew_runtime_supervision, "_wake_crew_body", body)
    monkeypatch.setattr(crew_runtime_supervision, "_current_crew", current)
    ee_gateway.set_stopped(True, WHO)
    key = provider.key_from_parts("ee", "calc", "gitlab", "gl.test")
    assert asyncio.run(crew_runtime_supervision.wake_crew(SimpleNamespace(), "ee", "calc", {"id": "c_a"}, "x",
                                                          None, key)) is False


def test_2_a_queued_prompt_does_not_start_while_stopped(gw, monkeypatch):
    """Design test 2: the one place a crew turn starts drops a prompt that comes up
    while stopped (one queued before Stop, or one that waited for a permit)."""
    started = []

    async def run_chat(*a, **k):
        started.append(a[2])

    told = []

    async def tell(slot, prompt, admitted):
        told.append(admitted)

    monkeypatch.setattr(crew_runtime_session, "_run_chat", run_chat)
    monkeypatch.setattr(crew_runtime_session, "_tell_admission", tell)
    state, slot = _State(), _FakeSlot("crew-c_0000000d")
    asyncio.run(crew_runtime_session._capped_run_chat(state, slot, "before"))
    ee_gateway.set_stopped(True, WHO)
    asyncio.run(crew_runtime_session._capped_run_chat(state, slot, "queued"))
    assert started == ["before"] and told[-1] is False


def test_2_finishing_counts_running_turns_and_steps(gw, monkeypatch):
    state = _State()
    state.add("crew-c_0000000d", running=True)
    state.add("crew-c_0000000e")
    state.add("design-chat", running=True)  # not a crew
    monkeypatch.setattr(ee_steps, "_running", {("b1", "merger")})
    assert ee_gateway.finishing(state) == 2
    state.slots["crew-c_0000000d"].running = False
    assert ee_gateway.get_state(state)["finishing"] == 1


# ------------------------------------------------------------------ Hard stop


def test_3_hard_stop_cancels_once_and_kills_what_keeps_running(gw, monkeypatch):
    monkeypatch.setattr(ee_gateway, "HARD_STOP_WAIT_SECS", 0.05)
    _crews(monkeypatch, [])
    rec = _Recorder(monkeypatch, ends={"crew-c_0000000a"})
    state = _State()
    state.add("crew-c_0000000a", running=True)
    state.add("crew-c_0000000b", running=True)
    state.add("crew-c_0000000c")

    async def flow():
        out = await ee_gateway.stop(state, WHO, hard=True)
        first = sorted(rec.calls)
        await asyncio.sleep(0.2)
        return out, first

    out, first = asyncio.run(flow())
    assert out == {"hard_done": True, "ended": [{"crew_id": "c_0000000a", "name": "", "number": None},
                                                {"crew_id": "c_0000000b", "name": "", "number": None}]}
    assert first == ["crew-c_0000000a", "crew-c_0000000b"]
    assert sorted(rec.subagents) == ["crew-c_0000000a", "crew-c_0000000b", "crew-c_0000000b"]  # sub-agents too
    assert sorted(rec.calls) == ["crew-c_0000000a", "crew-c_0000000b", "crew-c_0000000b"]  # the kill is the 2nd call


def test_3_resume_during_the_wait_means_no_second_call(gw, monkeypatch):
    monkeypatch.setattr(ee_gateway, "HARD_STOP_WAIT_SECS", 0.1)
    _crews(monkeypatch, [])
    rec = _Recorder(monkeypatch)
    state = _State()
    state.add("crew-c_0000000b", running=True)

    async def flow():
        await ee_gateway.stop(state, WHO, hard=True)
        await ee_gateway.resume({"state": state}, WHO)
        await asyncio.sleep(0.3)

    asyncio.run(flow())
    assert rec.calls == ["crew-c_0000000b"]


def test_3_hard_stop_ends_the_running_steps(gw, monkeypatch):
    _crews(monkeypatch, [])
    _Recorder(monkeypatch)
    ended = []
    monkeypatch.setattr(ee_steps, "hard_stop_steps", lambda: ended.append(True) or 1)
    asyncio.run(ee_gateway.stop(_State(), WHO, hard=True))
    assert ended == [True]


def test_hard_stop_without_the_core_function_is_a_plain_stop(gw, monkeypatch):
    _crews(monkeypatch, [])
    monkeypatch.setattr(core_compat, "has_stop_slot_turn", lambda: False)
    monkeypatch.setattr(ee_steps, "hard_stop_steps", lambda: pytest.fail("a plain Stop ends no step"))
    state = _State()
    state.add("crew-c_0000000d", running=True)
    assert asyncio.run(ee_gateway.stop(state, WHO, hard=True)) == {"hard_done": False, "ended": []}
    assert ee_gateway.stopped() and ee_gateway.get_state(state)["hard_stop"] is False


def test_hard_stop_names_the_crews_it_ended_with_their_issue(gw, monkeypatch):
    """#313 (design move-carries-state, section 5, step 3): the answer's ``ended`` names each
    crew whose turn ran, with the open work item it progressed last; a crew that was idle and a
    slot that is no crew's are not in it."""
    _crews(monkeypatch, [{"id": "c_0000000a", "name": "Jrr"}, {"id": "c_0000000b", "name": "Bode"},
                         {"id": "c_0000000c", "name": "Idle"}])
    items = {"c_0000000a": [{"number": 15, "phase": "implementing"}, {"number": 9, "phase": "awaiting-ci"}],
             "c_0000000b": []}
    monkeypatch.setattr(crew_store, "list_work_items",
                        lambda owner, repo, cid, scope=None, open_only=False: items[cid])
    _Recorder(monkeypatch)
    state = _State()
    state.add("crew-c_0000000a", running=True)
    state.add("crew-c_0000000b", running=True)
    state.add("crew-c_0000000c")
    state.add("crew-c_0000000f", running=True)  # its record is not found: named by its slot alone
    state.add("design-chat", running=True)      # not a crew
    out = asyncio.run(ee_gateway.stop(state, WHO, hard=True))
    assert out == {"hard_done": True, "ended": [{"crew_id": "c_0000000a", "name": "Jrr", "number": 15},
                                                {"crew_id": "c_0000000b", "name": "Bode", "number": None},
                                                {"crew_id": "c_0000000f", "name": "", "number": None}]}


def test_hard_stop_names_each_ended_slot_when_the_crews_cannot_be_read(gw, monkeypatch):
    """The review of !379: a lookup that fails still leaves every cut turn in ``ended``."""
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(crew_store, "list_crews", lambda owner, repo, scope=None: (_ for _ in ()).throw(OSError("unreadable")))
    _Recorder(monkeypatch)
    state = _State()
    state.add("crew-c_0000000a", running=True)
    out = asyncio.run(ee_gateway.stop(state, WHO, hard=True))
    assert out == {"hard_done": True, "ended": [{"crew_id": "c_0000000a", "name": "", "number": None}]}


def test_7_chats_a_person_opened_get_no_cancel(gw, monkeypatch):
    _crews(monkeypatch, [])
    rec = _Recorder(monkeypatch)
    state = _State()
    for key in ("design-97", "investigate-166", "crew-notes", "dashboard:main"):
        state.add(key, running=True)
    state.add("crew-c_0000000d", running=True)
    monkeypatch.setattr(ee_gateway, "HARD_STOP_WAIT_SECS", 0.01)

    async def flow():
        await ee_gateway.stop(state, WHO, hard=True)
        await asyncio.sleep(0.1)

    asyncio.run(flow())
    assert set(rec.calls) == {"crew-c_0000000d"} and set(rec.subagents) == {"crew-c_0000000d"}


# ------------------------------------------------------------------ Resume


def test_4_resume_keeps_paused_crews_and_asks_for_a_pass(gw, monkeypatch):
    # EE (#653): the resumed live crew is woken only because it holds a working-phase item,
    # with the reason of point 1; the paused crew is kept and a pass is asked for.
    from kirocrew_ee.issue_radar.backend import crew_runtime

    root = gw / "crews"
    paused = crew_store.create_crew("ee", "calc", {"name": "Paused"}, root)
    paused = crew_store.update_crew("ee", "calc", paused["id"], {"enabled": False, "paused_reason": "by hand"}, root)
    live = crew_store.create_crew("ee", "calc", {"name": "Live"}, root)
    path = next(p for p in root.rglob("*.json") if paused["id"] in p.name)
    before = path.read_bytes()
    _revokes(monkeypatch)
    asyncio.run(ee_gateway.stop(None, WHO))
    woken = []

    async def wake(state, owner, repo, crew, reason="", root=None, key=None):
        woken.append((crew["id"], reason))
        return True

    monkeypatch.setattr(crew_runtime, "wake_crew", wake)
    monkeypatch.setattr(
        crew_store,
        "list_work_items",
        lambda owner, repo, cid, r=None, *, open_only=False: (
            [{"number": 7, "phase": "implementing"}] if cid == live["id"] else []
        ),
    )

    async def flow():
        watch._pass_event = asyncio.Event()
        await ee_gateway.resume({"state": object()}, WHO)
        assert watch._pass_event.is_set() and watch._resume_requested is True
        from kirocrew_ee.issue_radar.backend import provider

        await crew_runtime.wake_on_resume({"state": object()}, provider.key_from_parts("ee", "calc"), set(), root)

    asyncio.run(flow())
    assert path.read_bytes() == before
    st = ee_gateway.state()
    assert st["stopped"] is False
    assert woken == [(live["id"], "#7: you hold it in implementing; the factory was resumed")]


def test_653_resume_wakes_only_a_crew_that_holds_a_working_phase_item(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import crew_resume, crew_runtime, provider

    root = gw / "crews"
    done = crew_store.create_crew("ee", "calc", {"name": "Done"}, root)  # sweep already woke it
    busy = crew_store.create_crew("ee", "calc", {"name": "Busy"}, root)  # holds an item
    idle = crew_store.create_crew("ee", "calc", {"name": "Idle"}, root)  # holds nothing
    items = {busy["id"]: [{"number": 42, "phase": "addressing-review"}]}
    monkeypatch.setattr(
        crew_store,
        "list_work_items",
        lambda owner, repo, cid, r=None, *, open_only=False: list(items.get(cid, [])),
    )
    woken = []

    async def wake(state, owner, repo, crew, reason="", root=None, key=None):
        woken.append((crew["id"], reason))
        return True

    monkeypatch.setattr(crew_runtime, "wake_crew", wake)
    key = provider.key_from_parts("ee", "calc")
    # ``done`` was woken by the sweep already, so it is passed in ``woken`` and skipped here.
    asyncio.run(crew_runtime.wake_on_resume({"state": object()}, key, {done["id"]}, root))

    assert woken == [(busy["id"], "#42: you hold it in addressing-review; the factory was resumed")]
    # Its wake started a turn, so nothing is left owed.
    assert crew_resume.read_pending("ee", "calc", root) == {}


def test_653_a_resume_wake_that_started_no_turn_is_kept_for_the_next_pass(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import crew_resume, crew_runtime, provider

    root = gw / "crews"
    busy = crew_store.create_crew("ee", "calc", {"name": "Busy"}, root)
    monkeypatch.setattr(
        crew_store,
        "list_work_items",
        lambda owner, repo, cid, r=None, *, open_only=False: [{"number": 42, "phase": "implementing"}],
    )

    async def wake(state, owner, repo, crew, reason="", root=None, key=None):
        return False  # the crew was mid-turn, or the wake failed

    monkeypatch.setattr(crew_runtime, "wake_crew", wake)
    key = provider.key_from_parts("ee", "calc")
    asyncio.run(crew_runtime.wake_on_resume({"state": object()}, key, set(), root))

    # No turn started, so the mark is kept: the next sweep pass wakes it again.
    assert crew_resume.read_pending("ee", "calc", root) == {
        busy["id"]: {"number": 42, "phase": "implementing"}
    }


def test_4_the_resume_pass_runs_before_the_interval(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import crew_runtime

    passes = []

    async def poll(app, *, resume=False):
        passes.append(resume)

    monkeypatch.setattr(watch, "_poll_once", poll)
    monkeypatch.setattr(watch, "poll_interval_secs", lambda: 3600)
    monkeypatch.setattr(crew_runtime, "install_slot_close_hook", lambda: None)
    monkeypatch.setattr(crew_runtime, "install_app_disable_hook", lambda state: True)

    async def flow():
        task = asyncio.create_task(watch._watch_loop({"state": None}))
        await asyncio.sleep(0.05)
        watch.request_pass(resume=True)
        for _ in range(100):
            if passes:
                break
            await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(flow())
    assert passes == [True]


# ------------------------------------------------------------------ the route


def test_8_the_route_is_owner_only_audits_each_action_and_refuses_mixed_bodies(gw, monkeypatch):
    from types import SimpleNamespace

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    _crews(monkeypatch, [])
    _Recorder(monkeypatch)
    audits = []
    monkeypatch.setattr(ee_setup_routes, "_audit",
                        lambda op, outcome, *, error="", resources="", who="": audits.append((op, outcome, who)))
    owner = "owner-1"

    @web.middleware
    async def auth(request, handler):
        caller = request.headers.get("X-Test-Caller", "owner")
        request["user"], request["app"] = (owner if caller == "owner" else caller), ""
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[auth])
        app["state"] = SimpleNamespace(owner_id=owner, _slots={})
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            async def put(body, caller="owner"):
                resp = await client.put("/api/apps/issue-radar-ee/gateway", data=json.dumps(body),
                                        headers={"X-Test-Caller": caller, "Content-Type": "application/json"})
                return resp.status, await resp.json()

            return {"other": await put({"stopped": True}, caller="someone-else"),
                    "mixed": await put({"stopped": True, "merger": False}),
                    "hard_alone": await put({"hard": True}),
                    "hard_resume": await put({"stopped": False, "hard": True}),
                    "stop": await put({"stopped": True}),
                    "hard": await put({"stopped": True, "hard": True, "via": "ee-config"}),
                    "resume": await put({"stopped": False})}

    out = asyncio.run(main())
    assert out["other"][0] == 403  # the core's owner gate, before the body is read
    for k in ("mixed", "hard_alone", "hard_resume"):
        assert out[k][0] == 400 and out[k][1]["error"] == "bad_request", k
    assert out["stop"][0] == 200 and out["stop"][1]["stopped"] is True and out["stop"][1]["stopped_by"] == f"{owner} via dashboard"
    assert out["hard"][0] == 200 and out["hard"][1]["hard_done"] is True
    assert out["resume"][0] == 200 and out["resume"][1]["stopped"] is False
    done = [a for a in audits if a[1] == "success"]
    assert done == [("gateway_stop", "success", f"{owner} via dashboard"),
                    ("gateway_hard_stop", "success", f"{owner} via ee-config"),
                    ("gateway_resume", "success", f"{owner} via dashboard")]


def test_who_falls_back_to_the_os_user(gw, monkeypatch):
    import getpass

    monkeypatch.setattr(getpass, "getuser", lambda: "ada")
    assert ee_gateway._who({}, "ee-config") == "ada via ee-config"
    assert ee_gateway._who({"user": "owner-1"}, "dashboard") == "owner-1 via dashboard"
    # #239: `local-app` is the core's subject for a local token with no owner (`ee-config`),
    # not a name: the record names the OS user, as the design says.
    assert ee_gateway._who({"user": "local-app"}, "ee-config") == "ada via ee-config"


def test_a_stopped_gateway_lists_its_crews_as_paused_with_the_stop_reason(gw):
    """#239: while stopped, GET /crews gives each crew the design's reason in `paused_reason`
    and status `paused`; the record is not written, and a crew paused by hand keeps its reason."""
    from kirocrew_ee.issue_radar.backend import crew_routes

    root = gw / "crews"
    live = crew_store.create_crew("ee", "calc", {"name": "Live"}, root)
    by_hand = crew_store.create_crew("ee", "calc", {"name": "Paused"}, root)
    crew_store.update_crew("ee", "calc", by_hand["id"], {"enabled": False, "paused_reason": "by hand"}, root)
    running = {c["id"]: c for c in crew_routes._crews_page("ee", "calc", root)["crews"]}
    assert (running[live["id"]]["status"], running[live["id"]]["paused_reason"]) == ("idle", "")
    ee_gateway.set_stopped(True, WHO)
    page = crew_routes._crews_page("ee", "calc", root)
    crews = {c["id"]: c for c in page["crews"]}
    assert (crews[live["id"]]["status"], crews[live["id"]]["paused_reason"]) == ("paused", ee_gateway.REASON_STOPPED)
    assert crews[by_hand["id"]]["paused_reason"] == "by hand"
    assert page["counts"]["paused"] == 2
    assert crew_store.read_crew("ee", "calc", live["id"], root)["paused_reason"] == ""


def test_a_gateway_wide_switch_is_refused_and_asks_for_no_pass(gw, monkeypatch):
    """#568: the gateway-wide triager and merger switches are gone; a body that asks for one
    is 400 and asks the watcher for nothing."""
    from types import SimpleNamespace

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    asked = []
    monkeypatch.setattr(watch, "request_pass", lambda *, resume=False: asked.append(resume))

    @web.middleware
    async def auth(request, handler):
        request["user"], request["app"] = "owner-1", ""
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[auth])
        app["state"] = SimpleNamespace(owner_id="owner-1")
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            out = []
            for body in ({"triager": False, "merger": False}, {"triager": True, "merger": True}):
                resp = await client.put("/api/apps/issue-radar-ee/gateway", data=json.dumps(body),
                                        headers={"Content-Type": "application/json"})
                out.append((resp.status, list(asked)))
            return out

    off, on = asyncio.run(main())
    assert off == (400, []) and on == (400, [])


def test_a_refused_resume_keeps_hard_stops_second_call(gw, monkeypatch):
    monkeypatch.setattr(ee_gateway, "HARD_STOP_WAIT_SECS", 0.1)
    _crews(monkeypatch, [])
    rec = _Recorder(monkeypatch)
    state = _State()
    state.add("crew-c_0000000b", running=True)

    async def flow():
        await ee_gateway.stop(state, WHO, hard=True)
        (gw / ee_gateway.FILE).write_text("{")  # the file breaks meanwhile: Resume is refused
        with pytest.raises(ee_gateway.GatewayError):
            await ee_gateway.resume({"state": state}, WHO)
        await asyncio.sleep(0.3)

    asyncio.run(flow())
    assert rec.calls == ["crew-c_0000000b", "crew-c_0000000b"]


def test_resume_waits_for_a_hard_stop_in_progress(gw, monkeypatch):
    """One action at a time, whole: a Resume sent while a Hard stop is still ending
    turns runs after it, so the Hard stop cannot undo the Resume."""
    _crews(monkeypatch, [])
    order = []
    gate = {}

    async def stop_turn(state, slot, *, source, escalate=True):
        order.append("hard stop ends a turn")
        await gate["release"].wait()
        slot.running = False

    async def cancel(state, slot):
        pass

    monkeypatch.setattr(core_compat, "has_stop_slot_turn", lambda: True)
    monkeypatch.setattr(core_compat, "stop_slot_turn", stop_turn)
    monkeypatch.setattr(core_compat, "cancel_subagents", cancel)
    real = ee_gateway.set_stopped

    def recorded(on, who):
        order.append("resume writes" if not on else "stop writes")
        return real(on, who)

    monkeypatch.setattr(ee_gateway, "set_stopped", recorded)
    state = _State()
    state.add("crew-c_0000000b", running=True)

    async def flow():
        gate["release"] = asyncio.Event()
        hard = asyncio.create_task(ee_gateway.stop(state, WHO, hard=True))
        while "hard stop ends a turn" not in order:
            await asyncio.sleep(0.01)
        back = asyncio.create_task(ee_gateway.resume({"state": state}, WHO))
        await asyncio.sleep(0.05)
        assert "resume writes" not in order
        gate["release"].set()
        await asyncio.gather(hard, back)

    asyncio.run(flow())
    assert order == ["stop writes", "hard stop ends a turn", "resume writes"]
    assert ee_gateway.stopped() is False and ee_gateway._hard_task is None


@pytest.mark.parametrize("present", [True, False])
def test_core_compat_stop_helpers_with_and_without_the_core_function(monkeypatch, present):
    import sys
    import types

    calls = []

    async def core_stop(state, slot, *, source, escalate):
        calls.append((slot, source, escalate))
        return {"ok": True}

    mod = types.ModuleType("kiro_crew.dashboard.chat_api.turn_stop")
    if present:
        mod.stop_slot_turn = core_stop
    monkeypatch.setitem(sys.modules, "kiro_crew.dashboard.chat_api.turn_stop", mod)
    assert core_compat.has_stop_slot_turn() is present
    out = asyncio.run(core_compat.stop_slot_turn(object(), "slot", source="ee-hard-stop"))
    assert out == ({"ok": True} if present else None)
    assert calls == ([("slot", "ee-hard-stop", True)] if present else [])


def test_cancel_subagents_uses_the_slots_session_and_never_raises(monkeypatch):
    from kiro_crew.dashboard import chat_utils_slots

    seen = []

    class Subagents:
        async def cancel_for_parent(self, key):
            seen.append(key)
            if key == "boom":
                raise RuntimeError("x")
            return (1, 0)

    class State:
        subagents = Subagents()

    monkeypatch.setattr(chat_utils_slots, "effective_session_key", lambda slot: slot)
    asyncio.run(core_compat.cancel_subagents(State(), "crew-c_0000000a"))
    asyncio.run(core_compat.cancel_subagents(State(), "boom"))
    asyncio.run(core_compat.cancel_subagents(object(), "no-manager"))
    assert seen == ["crew-c_0000000a", "boom"]


def test_4_the_resume_pass_wakes_through_the_real_poll(gw, monkeypatch):
    """``_poll_once(resume=True)``: after each repository's sweep, ``wake_on_resume``."""
    from kirocrew_ee.issue_radar.backend import crew_runtime

    monkeypatch.setattr(watch, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(store, "read_repo_settings", lambda *a, **k: {})
    seen = []

    async def sweep(app, key):
        seen.append(("sweep", key.repo))
        return {"c_0000000a": ["merge"]}

    async def wake(app, key, woken, root=None):
        seen.append(("wake", key.repo, sorted(woken)))

    async def nothing(*a, **k):
        return None

    monkeypatch.setattr(crew_runtime, "sweep_repo", sweep)
    monkeypatch.setattr(crew_runtime, "wake_on_resume", wake)
    monkeypatch.setattr(watch.needs_you_notify, "poll", nothing)
    monkeypatch.setattr(watch.ee_reconcile, "is_due", lambda key: False)
    monkeypatch.setattr(watch.ci_watch, "opted_in", lambda settings, key: False)
    asyncio.run(watch._poll_once({"state": None}, resume=True))
    asyncio.run(watch._poll_once({"state": None}))
    assert seen == [("sweep", "calc"), ("wake", "calc", ["c_0000000a"]), ("sweep", "calc")]


def test_4_a_failed_sweep_does_not_swallow_resumes_wake(gw, monkeypatch):
    """#220 (the gpt-5.6-sol review of !233): Resume's flag is consumed once, so a sweep that
    fails for one repository must not skip that repository's wake; a failing wake must not
    stop the next repository."""
    from kirocrew_ee.issue_radar.backend import crew_runtime

    monkeypatch.setattr(watch, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "a"},
                                                                {"owner": "ee", "repo": "b"},
                                                                {"owner": "ee", "repo": "c"}])
    monkeypatch.setattr(store, "read_repo_settings", lambda *a, **k: {})
    seen = []

    async def sweep(app, key):
        seen.append(("sweep", key.repo))
        if key.repo == "a":
            raise RuntimeError("forge down")
        return {"c_0000000a": ["merge"]}

    async def wake(app, key, woken, root=None):
        seen.append(("wake", key.repo, sorted(woken)))
        if key.repo == "b":
            raise RuntimeError("wake failed")

    async def nothing(*a, **k):
        return None

    monkeypatch.setattr(crew_runtime, "sweep_repo", sweep)
    monkeypatch.setattr(crew_runtime, "wake_on_resume", wake)
    monkeypatch.setattr(watch.needs_you_notify, "poll", nothing)
    monkeypatch.setattr(watch.ee_reconcile, "is_due", lambda key: False)
    monkeypatch.setattr(watch.ci_watch, "opted_in", lambda settings, key: False)
    asyncio.run(watch._poll_once({"state": None}, resume=True))
    assert seen == [("sweep", "a"), ("wake", "a", []), ("sweep", "b"), ("wake", "b", ["c_0000000a"]),
                    ("sweep", "c"), ("wake", "c", ["c_0000000a"])]


def test_a_pass_asked_for_before_the_watchers_first_wait_is_not_lost(gw):
    """#226 (advisory of !233's review): Resume before the watcher's first wait still
    gives a pass at once, not after the whole interval."""
    import time as _time

    assert watch._pass_event is None

    async def flow():
        watch.request_pass(resume=True)  # no wait has made the event yet
        t0 = _time.monotonic()
        await watch._wait_for_pass(30)
        return _time.monotonic() - t0

    assert asyncio.run(flow()) < 1.0
    assert watch._resume_requested is True


def test_a_dashboard_stop_names_the_persons_code_host_login(gw, monkeypatch):
    """#337, point 2: a Stop pressed on the dashboard of a local gateway (the core's subject is
    `local-app`) names the person's login on the code host, the one their operator account
    signs in as, not the machine's user; with none known it names the person, not the machine.
    A Stop from a terminal (`ee-config`) keeps the machine's user and its `via ee-config`, which
    the upgrade and the move read."""
    import getpass

    from kirocrew_ee.issue_radar.backend import ee_account_record, ee_creds

    monkeypatch.setattr(getpass, "getuser", lambda: "ec2-user")
    assert ee_gateway._who({"user": "local-app"}, "dashboard") == "the person signed in to the dashboard via dashboard"
    doc = ee_creds.load_roles()
    doc["credentials"]["oper"] = {"kind": "env", "name": "IR_EE_TEST_OPER"}
    doc["forges"]["stand"] = {"kind": "gitlab", "host": "gitlab.stand.example", "roles": {"operator": "oper"}}
    ee_creds.save_roles(doc)
    ee_account_record.record_check("oper", host="gitlab.stand.example", ok=True, facts={"login": "ada"})
    assert ee_gateway._who({"user": "local-app"}, "dashboard") == "ada via dashboard"
    assert ee_gateway._who({}, "dashboard") == "ada via dashboard"
    assert ee_gateway._who({"user": "local-app"}, "ee-config") == "ec2-user via ee-config"


# ------------------------------------------------------------------ #574: what still runs


def test_get_while_stopped_names_the_turns_and_steps_that_still_run(gw, monkeypatch):
    """#574: `carrier stop` names what it waits for. While stopped, GET /gateway's `running`
    names each crew whose turn runs (with its issue, as a Hard stop names them) and each step;
    a crew that is idle and a slot that is no crew's are not in it."""
    _crews(monkeypatch, [{"id": "c_0000000a", "name": "Cigar"}, {"id": "c_0000000c", "name": "Idle"}])
    monkeypatch.setattr(crew_store, "list_work_items",
                        lambda owner, repo, cid, scope=None, open_only=False: [{"number": 571, "phase": "implementing"}])
    monkeypatch.setattr(ee_steps, "_running", {("b1", "triager")})
    _Recorder(monkeypatch)
    state = _State()
    state.add("crew-c_0000000a", running=True)
    state.add("crew-c_0000000c")
    state.add("crew-c_0000000f", running=True)  # its record is not found: named by its slot alone
    state.add("design-chat", running=True)      # not a crew
    assert "running" not in asyncio.run(ee_gateway._get_with_held(state))  # not stopped: not read
    asyncio.run(ee_gateway.stop(state, WHO))
    out = asyncio.run(ee_gateway._get_with_held(state))
    assert out["finishing"] == 3
    assert out["running"] == {"crews": [{"crew_id": "c_0000000a", "name": "Cigar", "number": 571},
                                        {"crew_id": "c_0000000f", "name": "", "number": None}],
                              "steps": [{"binding": "b1", "step": "triager"}]}


def test_get_while_stopped_still_answers_when_the_crews_cannot_be_read(gw, monkeypatch):
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(crew_store, "list_crews", lambda owner, repo, scope=None: (_ for _ in ()).throw(OSError("unreadable")))
    _Recorder(monkeypatch)
    state = _State()
    state.add("crew-c_0000000a", running=True)
    asyncio.run(ee_gateway.stop(state, WHO))
    out = asyncio.run(ee_gateway._get_with_held(state))
    assert out["running"]["crews"] == [{"crew_id": "c_0000000a", "name": "", "number": None}]


def test_get_with_running_names_them_also_while_not_stopped(gw, monkeypatch):
    """#574: `carrier stop --force` names the turns it cuts; the gateway is not stopped then."""
    _crews(monkeypatch, [{"id": "c_0000000a", "name": "Cigar"}])
    monkeypatch.setattr(crew_store, "list_work_items", lambda owner, repo, cid, scope=None, open_only=False: [])
    state = _State()
    state.add("crew-c_0000000a", running=True)
    out = asyncio.run(ee_gateway._get_with_held(state, running=True))
    assert out["stopped"] is False
    assert out["running"] == {"crews": [{"crew_id": "c_0000000a", "name": "Cigar", "number": None}], "steps": []}

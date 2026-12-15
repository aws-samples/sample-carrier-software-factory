"""Drain (#393, ``docs/designs/gateway-drain.md``): a gateway or a crew takes no new issue,
finishes the ones it holds, then stops (the gateway) or pauses ``drained`` (the crew). The
numbers in the test names are the design's done-check tests; the CLI's part is in
``tests/install/test_ee_config_cli.py`` and the UI's in ``ui/tests-ee/GatewayDrain.test.tsx``."""

import asyncio
import json
from pathlib import Path
from unittest import mock

import pytest
from test.eefork.ee_issue_radar_crew_routes_helpers import OWNER, REPO, _CrewRouteCase, _payload

from kirocrew_ee.issue_radar.backend import (
    crew_runtime_prompt,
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
    monkeypatch.setattr(watch, "_pass_event", None)
    monkeypatch.setattr(watch, "_resume_requested", False)
    return tmp_path


def _file(gw: Path) -> dict:
    return json.loads((gw / ee_gateway.FILE).read_text())


# ------------------------------------------------------------------ the file (test 3)


def test_3_drain_writes_its_keys_and_keeps_the_first(gw):
    st = ee_gateway.set_draining(WHO)
    assert (st["draining"], st["draining_by"], st["stopped"]) == (True, WHO, False)
    assert ee_gateway.STOPPED_AT_RE.match(st["draining_at"])
    assert _file(gw) == {"version": 1, "draining": True, "draining_by": WHO, "draining_at": st["draining_at"]}
    again = ee_gateway.set_draining("someone else via ee-config")
    assert (again["draining_by"], again["draining_at"]) == (WHO, st["draining_at"])
    assert ee_gateway.draining() and _file(gw)["draining_by"] == WHO


def test_3_stop_replaces_a_drain_resume_ends_it_and_a_stopped_gateway_refuses_drain(gw):
    ee_gateway.set_draining(WHO)
    st = ee_gateway.set_stopped(True, "ada via ee-config")
    assert (st["stopped"], st["draining"], st["stopped_by"]) == (True, False, "ada via ee-config")
    assert not {"draining", "draining_by", "draining_at"} & set(_file(gw))
    with pytest.raises(ee_gateway.GatewayError) as refused:
        ee_gateway.set_draining(WHO)
    assert (refused.value.status, refused.value.code) == (409, "gateway_stopped")
    ee_gateway.set_stopped(False, WHO)
    ee_gateway.set_draining(WHO)
    st = ee_gateway.set_stopped(False, WHO)  # Resume ends a drain
    assert (st["stopped"], st["draining"]) == (False, False)
    assert _file(gw) == {"version": 1}


@pytest.mark.parametrize("doc", [
    {"draining": True, "draining_by": WHO, "draining_at": "2026-11-24T22:00:00Z",
     "stopped": True, "stopped_by": WHO, "stopped_at": "2026-11-24T22:00:00Z"},
    {"draining": True, "draining_by": WHO},
    {"draining": False, "draining_by": WHO, "draining_at": "2026-11-24T22:00:00Z"},
    {"draining": True, "draining_by": WHO, "draining_at": "yesterday"},
])
def test_drain_keys_that_do_not_fit_make_the_file_invalid(gw, doc):
    (gw / ee_gateway.FILE).write_text(json.dumps({"version": 1, **doc}))
    st = ee_gateway.state()
    assert st["problem"] and st["stopped"] is True and st["draining"] is False


def test_drain_reason_names_the_gateway_first_then_the_crew(gw):
    crew = {"id": "c_0000000a", "draining_since": ""}
    assert ee_gateway.drain_reason(crew) is None
    assert ee_gateway.drain_reason({**crew, "draining_since": "2026-11-24T22:00:00Z"}) == ee_gateway.REASON_CREW_DRAINING
    ee_gateway.set_draining(WHO)
    assert ee_gateway.drain_reason(crew) == ee_gateway.REASON_DRAINING


def test_a_triage_crew_keeps_working_while_the_gateway_drains(gw, monkeypatch):
    """Review of !413: the triager keeps working while the gateway drains, so its triage crew is
    not held by the gateway's drain; its own drain still holds it, and an unreadable triage store
    holds every crew."""
    triage = {"id": "c_0000000t", "draining_since": ""}
    monkeypatch.setattr(ee_triage, "load", lambda: {"c_0000000t": {}})
    ee_gateway.set_draining(WHO)
    assert ee_gateway.drain_reason(triage) is None
    assert ee_gateway.drain_reason({"id": "c_0000000a"}) == ee_gateway.REASON_DRAINING
    ee_gateway.set_stopped(False, WHO)
    assert ee_gateway.drain_reason({**triage, "draining_since": "2026-11-24T22:00:00Z"}) == ee_gateway.REASON_CREW_DRAINING

    def broken():
        raise ValueError("triage-crews.json cannot be read")

    monkeypatch.setattr(ee_triage, "load", broken)
    ee_gateway.set_draining(WHO)
    assert ee_gateway.drain_reason(triage) == ee_gateway.REASON_DRAINING


# ------------------------------------------------------------------ the end of a drain (tests 2, 4)


class _Key:
    host, owner, repo = "gl.test", "ee", "calc"


def _holding(monkeypatch, crews, held):
    """Connected repository ``ee/calc`` with *crews*; *held* maps a crew id to its open items
    (an exception when the ledger cannot be read)."""
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(crew_store, "list_crews", lambda owner, repo, scope=None: list(crews))

    def items(owner, repo, crew_id, root=None, *, open_only=False):
        assert open_only is True
        n = held[crew_id]
        if isinstance(n, Exception):
            raise n
        return [{"number": i + 1, "phase": "implementing"} for i in range(n)]

    monkeypatch.setattr(crew_store, "list_work_items_strict", items)
    revoked = []

    async def revoke(state, crew, reason=""):
        revoked.append((crew["id"], reason))
        return True

    monkeypatch.setattr(crew_runtime_supervision, "revoke_crew_execution", revoke)
    return revoked


def test_2_the_pass_keeps_a_gateway_draining_while_an_issue_is_held_then_stops_it(gw, monkeypatch):
    crews = [{"id": "c_0000000a", "enabled": True}, {"id": "c_0000000b", "enabled": True}]
    held = {"c_0000000a": 1, "c_0000000b": 0}
    _holding(monkeypatch, crews, held)
    monkeypatch.setattr(crew_store, "set_crew_paused_if",
                        lambda owner, repo, cid, on, reason="", root=None, *, when: {"id": cid})
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(None))
    assert ee_gateway.draining() and not ee_gateway.stopped()
    assert ee_gateway.held_count() == 1
    held["c_0000000a"] = 0  # its merge request merged, the item resolved
    asyncio.run(ee_gateway.drain_pass(None))
    st = ee_gateway.state()
    assert (st["stopped"], st["draining"]) == (True, False)
    assert st["stopped_by"] == f"the drain asked by {WHO}"


def test_2_the_drains_stop_waits_for_a_pass_with_no_crew_turn_running(gw, monkeypatch):
    """Review of !413: a turn that runs when no issue is held may still try to claim; the route
    refuses it while the gateway drains, so the drain stops only on a pass with no turn running."""
    from types import SimpleNamespace

    _holding(monkeypatch, [{"id": "c_0000000a", "enabled": True}], {"c_0000000a": 0})
    slot = SimpleNamespace(running=True)
    state_ = SimpleNamespace(_slots={"crew-c_0000000a": slot})
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(state_))
    assert ee_gateway.draining() and not ee_gateway.stopped()
    slot.running = False
    asyncio.run(ee_gateway.drain_pass(state_))
    assert ee_gateway.stopped()


def test_2_a_ledger_that_cannot_be_read_holds_the_drain(gw, monkeypatch):
    _holding(monkeypatch, [{"id": "c_0000000a", "enabled": True}], {"c_0000000a": OSError("gone")})
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(None))
    assert ee_gateway.draining() and not ee_gateway.stopped()
    assert ee_gateway.held_count() is None  # no number rather than too small a one


def test_2_a_crew_log_that_cannot_be_listed_holds_the_drain(gw, monkeypatch):
    """Review of !413: the real strict reader raises on a crew log it cannot list, where the
    plain reader would read the empty record and let the gateway stop over claimed work."""
    from kirocrew_ee.issue_radar.backend import crew_store_ledger

    _holding(monkeypatch, [{"id": "c_0000000a", "enabled": True}], {})
    # The real strict reader again, over a crew log whose listing fails.
    monkeypatch.setattr(crew_store, "list_work_items_strict", crew_store_ledger.list_work_items_strict)

    def units(*_a, strict=False, **_k):
        if strict:
            raise OSError("the crew log folder cannot be read")
        return ()

    monkeypatch.setattr(crew_store_ledger, "crew_log_units", units)
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(None))
    assert ee_gateway.draining() and not ee_gateway.stopped()


def test_2_a_pass_with_nothing_draining_stops_nothing_and_reads_no_ledger(gw, monkeypatch):
    _holding(monkeypatch, [{"id": "c_0000000a", "enabled": True, "draining_since": ""}], {})
    reads = []
    monkeypatch.setattr(crew_store, "list_work_items_strict", lambda *a, **k: reads.append(a) or [])
    asyncio.run(ee_gateway.drain_pass(None))
    assert reads == []
    assert not ee_gateway.stopped() and not ee_gateway.draining()


def test_4_a_draining_crew_that_holds_nothing_is_paused_drained(gw, monkeypatch):
    crews = [{"id": "c_0000000a", "enabled": True, "draining_since": "2026-11-24T22:00:00Z"},
             {"id": "c_0000000b", "enabled": True, "draining_since": "2026-11-24T22:00:00Z"},
             {"id": "c_0000000c", "enabled": True, "draining_since": ""}]
    revoked = _holding(monkeypatch, crews, {"c_0000000a": 0, "c_0000000b": 1, "c_0000000c": 0})
    paused = []

    def pause(owner, repo, crew_id, on, reason="", root=None, *, when):
        paused.append((crew_id, on, reason))
        return {"id": crew_id}

    monkeypatch.setattr(crew_store, "set_crew_paused_if", pause)
    asyncio.run(ee_gateway.drain_pass(object()))
    assert paused == [("c_0000000a", True, ee_gateway.DRAINED)]
    assert revoked == [("c_0000000a", ee_gateway.DRAINED)]
    assert not ee_gateway.stopped()  # the gateway itself does not drain


def test_4_a_draining_crew_mid_turn_is_paused_on_a_later_pass(gw, monkeypatch):
    """Review of !413: a turn that runs may still try to claim; pausing the crew then would clear
    its drain and let the claim through, so the crew is paused on a pass with no turn running."""
    from types import SimpleNamespace

    from kirocrew_ee.issue_radar.backend.crew_runtime_session import _slot_key

    crew = {"id": "c_0000000a", "enabled": True, "draining_since": "2026-11-24T22:00:00Z"}
    _holding(monkeypatch, [crew], {"c_0000000a": 0})
    paused = []
    monkeypatch.setattr(crew_store, "set_crew_paused_if",
                        lambda owner, repo, cid, on, reason="", root=None, *, when: paused.append(cid) or {"id": cid})
    slot = SimpleNamespace(key=_slot_key(crew), running=True)
    state_ = SimpleNamespace(_slots={slot.key: slot})
    asyncio.run(ee_gateway.drain_pass(state_))
    assert paused == []
    slot.running = False
    asyncio.run(ee_gateway.drain_pass(state_))
    assert paused == ["c_0000000a"]


def _pausing(monkeypatch, crews):
    """``set_crew_paused_if`` that records each pause and writes it into *crews* (a list of dicts)."""
    paused = []

    def pause(owner, repo, crew_id, on, reason="", root=None, *, when):
        for c in crews:
            if c["id"] == crew_id:
                if not when(c):
                    return None
                paused.append((crew_id, reason))
                c.update(enabled=not on, paused_reason=reason if on else "", draining_since="")
        return {"id": crew_id}

    monkeypatch.setattr(crew_store, "set_crew_paused_if", pause)
    return paused


def test_484_the_gateways_drain_pauses_each_crew_once_it_holds_no_issue(gw, monkeypatch):
    """#484: while the gateway drains, a crew that holds no issue is paused at once, the others
    one after another as their issues end; then the gateway goes to Stop."""
    crews = [{"id": "c_0000000a", "enabled": True}, {"id": "c_0000000b", "enabled": True}]
    held = {"c_0000000a": 1, "c_0000000b": 0}
    revoked = _holding(monkeypatch, crews, held)
    paused = _pausing(monkeypatch, crews)
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(object()))
    assert paused == [("c_0000000b", ee_gateway.GATEWAY_DRAINED)]
    assert revoked == [("c_0000000b", ee_gateway.GATEWAY_DRAINED)]
    assert crews[0]["enabled"] and ee_gateway.draining() and not ee_gateway.stopped()
    held["c_0000000a"] = 0  # its merge request merged, the item resolved
    asyncio.run(ee_gateway.drain_pass(object()))
    assert paused == [("c_0000000b", ee_gateway.GATEWAY_DRAINED), ("c_0000000a", ee_gateway.GATEWAY_DRAINED)]
    st = ee_gateway.state()
    assert (st["stopped"], st["stopped_by"]) == (True, f"the drain asked by {WHO}")


def test_484_the_gateways_drain_waits_for_a_crews_running_turn(gw, monkeypatch):
    from types import SimpleNamespace

    from kirocrew_ee.issue_radar.backend.crew_runtime_session import _slot_key

    crews = [{"id": "c_0000000a", "enabled": True}]
    _holding(monkeypatch, crews, {"c_0000000a": 0})
    paused = _pausing(monkeypatch, crews)
    slot = SimpleNamespace(key=_slot_key(crews[0]), running=True)
    state_ = SimpleNamespace(_slots={slot.key: slot})
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(state_))
    assert paused == [] and ee_gateway.draining()
    slot.running = False
    asyncio.run(ee_gateway.drain_pass(state_))
    assert paused == [("c_0000000a", ee_gateway.GATEWAY_DRAINED)]


def test_484_a_resume_during_the_pass_leaves_the_crew_running(gw, monkeypatch):
    """Review of !508: Resume between the pass's read of the drain and its pause would miss that
    pause; the pause is taken under the action lock and only while the same drain still runs."""
    crews = [{"id": "c_0000000a", "enabled": True}]
    _holding(monkeypatch, crews, {})
    paused = _pausing(monkeypatch, crews)
    ee_gateway.set_draining(WHO)

    def items(owner, repo, crew_id, root=None, *, open_only=False):
        ee_gateway.set_stopped(False, WHO)  # Resume lands while the pass reads the ledgers
        return []

    monkeypatch.setattr(crew_store, "list_work_items_strict", items)
    asyncio.run(ee_gateway.drain_pass(object()))
    assert paused == [] and crews[0]["enabled"]
    assert not ee_gateway.draining() and not ee_gateway.stopped()


def test_484_the_gateways_drain_never_pauses_the_triage_crew(gw, monkeypatch):
    crews = [{"id": "c_0000000t", "enabled": True}, {"id": "c_0000000a", "enabled": True}]
    _holding(monkeypatch, crews, {"c_0000000t": 0, "c_0000000a": 1})
    paused = _pausing(monkeypatch, crews)
    monkeypatch.setattr(ee_triage, "load", lambda: {"c_0000000t": {}})
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(object()))
    assert paused == []


def test_484_a_crew_drain_keeps_its_own_reason_while_the_gateway_drains(gw, monkeypatch):
    crews = [{"id": "c_0000000a", "enabled": True, "draining_since": "2026-11-24T22:00:00Z"}]
    _holding(monkeypatch, crews, {"c_0000000a": 0})
    paused = _pausing(monkeypatch, crews)
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.drain_pass(object()))
    assert paused == [("c_0000000a", ee_gateway.DRAINED)]


def test_484_resume_runs_the_crews_the_gateways_drain_paused_and_no_other(gw, monkeypatch):
    """#484: Resume of the gateway resumes the crews its drain paused; a crew paused by a person,
    or by its own drain, stays paused (the real crew store, in a temporary folder)."""
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": OWNER, "repo": REPO}])
    monkeypatch.setattr(store, "provider_root", lambda root=None, provider=None, host=None: gw)
    ids = {}
    for name, reason in (("Bode", ee_gateway.GATEWAY_DRAINED), ("Homer", "paused by ada"),
                         ("Juno", ee_gateway.DRAINED), ("Vega", None)):
        crew = crew_store.create_crew(OWNER, REPO, {"name": name}, gw)
        if reason is not None:
            crew_store.set_crew_paused(OWNER, REPO, crew["id"], True, reason, gw)
        ids[name] = crew["id"]
    ee_gateway.set_draining(WHO)

    async def go():
        await ee_gateway.resume(None, WHO)

    asyncio.run(go())
    now = {name: crew_store.read_crew(OWNER, REPO, cid, gw) for name, cid in ids.items()}
    assert {name: c["enabled"] for name, c in now.items()} == {"Bode": True, "Homer": False, "Juno": False,
                                                                "Vega": True}
    assert now["Bode"]["paused_reason"] == "" and now["Homer"]["paused_reason"] == "paused by ada"
    assert not ee_gateway.draining() and watch._resume_requested


def _real_repo(monkeypatch, gw):
    """The real crew store for one connected repository, in the temporary folder *gw*."""
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": OWNER, "repo": REPO}])
    monkeypatch.setattr(store, "provider_root", lambda root=None, provider=None, host=None: gw)


def test_484_a_persons_pause_during_the_pass_is_kept(gw, monkeypatch):
    """Review of !508: a person pauses a crew after the pass read it as running; the gateway's
    pause is written only if the record still runs, so the person's pause stays, and Resume of
    the gateway leaves that crew paused."""
    _real_repo(monkeypatch, gw)
    crew = crew_store.create_crew(OWNER, REPO, {"name": "Bode"}, gw)
    ee_gateway.set_draining(WHO)

    def items(owner, repo, crew_id, root=None, *, open_only=False):
        crew_store.set_crew_paused(OWNER, REPO, crew_id, True, "paused by ada", gw)  # the person's pause
        return []

    monkeypatch.setattr(crew_store, "list_work_items_strict", items)
    asyncio.run(ee_gateway.drain_pass(None))
    assert crew_store.read_crew(OWNER, REPO, crew["id"], gw)["paused_reason"] == "paused by ada"
    asyncio.run(ee_gateway.resume(None, WHO))
    now = crew_store.read_crew(OWNER, REPO, crew["id"], gw)
    assert (now["enabled"], now["paused_reason"]) == (False, "paused by ada")


def test_484_a_crew_drain_started_during_the_pass_keeps_its_drain(gw, monkeypatch):
    """Review of !508: a crew drain that starts after the pass read the crew is not replaced by
    the gateway's pause; a later pass pauses the crew with its own reason."""
    _real_repo(monkeypatch, gw)
    crew = crew_store.create_crew(OWNER, REPO, {"name": "Bode"}, gw)
    ee_gateway.set_draining(WHO)

    def items(owner, repo, crew_id, root=None, *, open_only=False):
        crew_store.set_crew_draining(OWNER, REPO, crew_id, True, gw)
        return []

    monkeypatch.setattr(crew_store, "list_work_items_strict", items)
    asyncio.run(ee_gateway.drain_pass(None))
    now = crew_store.read_crew(OWNER, REPO, crew["id"], gw)
    assert now["enabled"] and now["draining_since"]
    monkeypatch.setattr(crew_store, "list_work_items_strict", lambda *a, **k: [])
    asyncio.run(ee_gateway.drain_pass(None))
    now = crew_store.read_crew(OWNER, REPO, crew["id"], gw)
    assert (now["enabled"], now["paused_reason"]) == (False, ee_gateway.DRAINED)


def test_484_resume_keeps_a_persons_pause_that_lands_after_its_read(gw, monkeypatch):
    """Review of !508: Resume read the crew as paused by the gateway's drain, then a person
    paused it; the resume is written only if the record still names the gateway's drain."""
    _real_repo(monkeypatch, gw)
    crew = crew_store.create_crew(OWNER, REPO, {"name": "Bode"}, gw)
    crew_store.set_crew_paused(OWNER, REPO, crew["id"], True, ee_gateway.GATEWAY_DRAINED, gw)
    real_list = crew_store.list_crews

    def crews(owner, repo, root=None):
        out = real_list(owner, repo, root)
        crew_store.set_crew_paused(OWNER, REPO, crew["id"], True, "paused by ada", gw)
        return out

    monkeypatch.setattr(crew_store, "list_crews", crews)
    assert ee_gateway.resume_gateway_drained() == 0
    now = crew_store.read_crew(OWNER, REPO, crew["id"], gw)
    assert (now["enabled"], now["paused_reason"]) == (False, "paused by ada")


def test_484_resume_succeeds_when_the_repositories_cannot_be_read(gw, monkeypatch):
    """Review of !508: Resume has made the gateway run before it looks for the crews its drain
    paused; a list of repositories that cannot be read is logged, and Resume still succeeds and
    asks for its pass."""
    def broken():
        raise OSError("repos.json cannot be read")

    monkeypatch.setattr(store, "list_connected_repos", broken)
    ee_gateway.set_draining(WHO)
    asyncio.run(ee_gateway.resume(None, WHO))
    st = ee_gateway.state()
    assert (st["stopped"], st["draining"]) == (False, False)
    assert watch._resume_requested


def test_484_resume_waits_for_the_gateways_pause_it_then_undoes(gw, monkeypatch):
    """Review of !508, through the real Resume: a Resume that comes while the pass writes the
    gateway's pause waits for that write (the action lock), then resumes the crew."""
    import threading

    _real_repo(monkeypatch, gw)
    crew = crew_store.create_crew(OWNER, REPO, {"name": "Bode"}, gw)
    monkeypatch.setattr(crew_store, "list_work_items_strict", lambda *a, **k: [])
    ee_gateway.set_draining(WHO)
    real_pause = crew_store.set_crew_paused_if
    writing, release = threading.Event(), threading.Event()

    def pause(*a, **k):
        if a[3]:  # the gateway's pause, not Resume's
            writing.set()
            release.wait(5)
        return real_pause(*a, **k)

    monkeypatch.setattr(crew_store, "set_crew_paused_if", pause)

    async def go():
        drain = asyncio.create_task(ee_gateway.drain_pass(None))
        while not writing.is_set():
            await asyncio.sleep(0.01)
        resume = asyncio.create_task(ee_gateway.resume(None, WHO))
        await asyncio.sleep(0.1)
        waited = not resume.done()
        release.set()
        await asyncio.gather(drain, resume)
        return waited

    assert asyncio.run(go())
    now = crew_store.read_crew(OWNER, REPO, crew["id"], gw)
    assert (now["enabled"], now["paused_reason"]) == (True, "")
    assert not ee_gateway.draining() and not ee_gateway.stopped()


def test_484_the_compare_and_set_pause_writes_only_when_the_record_fits(tmp_path):
    crew = crew_store.create_crew(OWNER, REPO, {"name": "Andromeda"}, tmp_path)
    assert crew_store.set_crew_paused_if(OWNER, REPO, crew["id"], True, "x", tmp_path, when=lambda c: False) is None
    assert crew_store.read_crew(OWNER, REPO, crew["id"], tmp_path)["enabled"]
    done = crew_store.set_crew_paused_if(OWNER, REPO, crew["id"], True, "x", tmp_path, when=lambda c: c["enabled"])
    assert (done["enabled"], done["paused_reason"]) == (False, "x")
    assert crew_store.set_crew_paused_if(OWNER, REPO, "c_0000ffff", True, "x", tmp_path, when=lambda c: True) is None


def test_4_a_crews_drain_starts_once_and_pause_or_resume_ends_it(tmp_path):
    crew = crew_store.create_crew(OWNER, REPO, {"name": "Andromeda"}, tmp_path)
    assert crew["draining_since"] == ""
    on = crew_store.set_crew_draining(OWNER, REPO, crew["id"], True, tmp_path)
    assert on["draining_since"]
    assert crew_store.set_crew_draining(OWNER, REPO, crew["id"], True, tmp_path)["draining_since"] == on["draining_since"]
    assert crew_store.set_crew_paused(OWNER, REPO, crew["id"], True, "by hand", tmp_path)["draining_since"] == ""
    crew_store.set_crew_paused(OWNER, REPO, crew["id"], False, "", tmp_path)
    crew_store.set_crew_draining(OWNER, REPO, crew["id"], True, tmp_path)
    assert crew_store.set_crew_paused(OWNER, REPO, crew["id"], False, "", tmp_path)["draining_since"] == ""
    assert crew_store.set_crew_draining(OWNER, REPO, crew["id"], False, tmp_path)["draining_since"] == ""


def test_the_watcher_runs_the_drain_pass_after_the_repositories(gw, monkeypatch):
    from kirocrew_ee.issue_radar.backend import crew_runtime

    monkeypatch.setattr(watch, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(store, "read_repo_settings", lambda *a, **k: {})
    seen = []

    async def sweep(app, key):
        seen.append("sweep")
        return {}

    async def drained(state_):
        seen.append("drain")

    async def nothing(*a, **k):
        return None

    monkeypatch.setattr(crew_runtime, "sweep_repo", sweep)
    monkeypatch.setattr(ee_gateway, "drain_pass", drained)
    monkeypatch.setattr(watch.needs_you_notify, "poll", nothing)
    monkeypatch.setattr(watch.ee_reconcile, "is_due", lambda key: False)
    monkeypatch.setattr(watch.ci_watch, "opted_in", lambda settings, key: False)
    asyncio.run(watch._poll_once({"state": None}))
    assert seen == ["sweep", "drain"]


# ------------------------------------------------------------------ the nudge (test 1)


def _snapshot(**over):
    return {"name": "Andromeda", "id": "c_0000000a", "owner": "o", "repo": "r", "provider": "github",
            "labels": [], "writable_labels": ["crew: in progress"], "open_count": 0, "max_open": 3,
            "auto_merge": False, "triage_model": "", "extra_prompt": "", "items": [], "draining": None, **over}


def test_1_the_nudge_says_the_crew_drains():
    plain = crew_runtime_prompt.compose_nudge(_snapshot())
    assert "Pick up new work" in plain and "Draining" not in plain
    nudge = crew_runtime_prompt.compose_nudge(_snapshot(draining=ee_gateway.REASON_DRAINING))
    assert "Open work items: none. Draining: take no new issue." in nudge
    assert "Pick up new work" not in nudge
    assert f"Draining: {ee_gateway.REASON_DRAINING}. Take no new issue; finish the ones you hold" in nudge
    held = crew_runtime_prompt.compose_nudge(_snapshot(
        draining=ee_gateway.REASON_CREW_DRAINING, open_count=1,
        items=[{"number": 7, "phase": "awaiting-merge", "pr_number": 9, "next": "wait for the merger"}]))
    assert "- #7 awaiting-merge" in held and f"Draining: {ee_gateway.REASON_CREW_DRAINING}." in held


def test_1_the_snapshot_of_a_draining_crew_carries_the_drain_into_the_nudge(gw, tmp_path):
    """Review of !413: the field build_snapshot fills is the one compose_nudge reads, for the
    gateway's drain and for the crew's own."""
    crew = crew_store.create_crew(OWNER, REPO, {"name": "Andromeda"}, tmp_path)
    plain = crew_runtime_prompt.compose_nudge(crew_runtime_prompt.build_snapshot(OWNER, REPO, crew, tmp_path))
    assert "Pick up new work" in plain and "Draining" not in plain
    ee_gateway.set_draining(WHO)
    nudge = crew_runtime_prompt.compose_nudge(crew_runtime_prompt.build_snapshot(OWNER, REPO, crew, tmp_path))
    assert "Open work items: none. Draining: take no new issue." in nudge
    assert f"Draining: {ee_gateway.REASON_DRAINING}." in nudge
    ee_gateway.set_stopped(False, WHO)
    crew = crew_store.set_crew_draining(OWNER, REPO, crew["id"], True, tmp_path)
    nudge = crew_runtime_prompt.compose_nudge(crew_runtime_prompt.build_snapshot(OWNER, REPO, crew, tmp_path))
    assert f"Draining: {ee_gateway.REASON_CREW_DRAINING}." in nudge


# ------------------------------------------------------------------ PUT /gateway


def test_the_route_drains_audits_and_refuses_mixed_bodies(gw, monkeypatch):
    from types import SimpleNamespace

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    _holding(monkeypatch, [{"id": "c_0000000a", "enabled": True}], {"c_0000000a": 2})
    audits = []
    monkeypatch.setattr(ee_setup_routes, "_audit",
                        lambda op, outcome, *, error="", resources="", who="": audits.append((op, outcome, who)))
    owner = "owner-1"

    @web.middleware
    async def auth(request, handler):
        request["user"], request["app"] = owner, ""
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[auth])
        app["state"] = SimpleNamespace(owner_id=owner, _slots={})
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            async def put(body):
                resp = await client.put("/api/apps/issue-radar-ee/gateway", data=json.dumps(body),
                                        headers={"Content-Type": "application/json"})
                return resp.status, await resp.json()

            running = await client.get("/api/apps/issue-radar-ee/gateway")
            out = {"running": (running.status, await running.json()),
                   "mixed": await put({"draining": True, "stopped": True}),
                   "off": await put({"draining": False}),
                   "drain": await put({"draining": True, "via": "ee-config"})}
            got = await client.get("/api/apps/issue-radar-ee/gateway")
            out["get"] = (got.status, await got.json())
            out["stop"] = await put({"stopped": True})
            out["again"] = await put({"draining": True})
            return out

    out = asyncio.run(main())
    assert out["running"][1]["draining"] is False and out["running"][1]["held"] is None
    for k in ("mixed", "off"):
        assert out[k][0] == 400 and out[k][1]["error"] == "bad_request", k
    assert out["drain"][0] == 200 and out["drain"][1]["draining"] is True
    assert out["drain"][1]["draining_by"] == f"{owner} via ee-config" and out["drain"][1]["held"] == 2
    assert out["get"][1]["held"] == 2
    assert out["stop"][1]["stopped"] is True and out["stop"][1]["draining"] is False
    assert out["again"][0] == 409 and out["again"][1]["error"] == "gateway_stopped"
    done = [a for a in audits if a[1] == "success"]
    assert done == [("gateway_drain", "success", f"{owner} via ee-config"),
                    ("gateway_stop", "success", f"{owner} via dashboard")]


# ------------------------------------------------------------------ PUT /crew/work (tests 1, 4)


class TestNoNewIssueWhileDraining(_CrewRouteCase):
    def setUp(self) -> None:
        super().setUp()
        for target, value in ((ee_gateway, "_path"), (ee_gateway, "_cache")):
            patcher = mock.patch.object(target, value, (lambda: self.root / ee_gateway.FILE) if value == "_path" else None)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.crew_id = self.crew("Andromeda")["id"]

    async def write(self, number: int, phase: str, kind: str = "claim"):
        return await self.call(
            "PUT", "/crew/work",
            body={"owner": OWNER, "repo": REPO, "crew_id": self.crew_id, "number": number, "phase": phase,
                  "event": f"{phase} #{number}", "event_kind": kind},
        )

    async def test_1_a_draining_gateway_refuses_a_new_claim_and_takes_the_rest(self):
        self.assertEqual((await self.write(5, "claimed")).status, 200)  # held before the drain
        ee_gateway.set_draining(WHO)
        res = await self.write(6, "claimed")
        self.assertEqual(res.status, 409)
        body = _payload(res)
        self.assertEqual(body["code"], "draining")
        self.assertIn(ee_gateway.REASON_DRAINING, body["error"])
        self.assertIn("record phase yielded", body["error"])
        # Review of !413: a first write with no phase opens an item too, so it is refused as well.
        phaseless = await self.call(
            "PUT", "/crew/work",
            body={"owner": OWNER, "repo": REPO, "crew_id": self.crew_id, "number": 10,
                  "next": "look at it", "event": "noted #10", "event_kind": "investigate"})
        self.assertEqual(phaseless.status, 409)
        self.assertEqual(_payload(phaseless)["code"], "draining")
        # ... while a phase-less write on the issue it holds goes through.
        held = await self.call(
            "PUT", "/crew/work",
            body={"owner": OWNER, "repo": REPO, "crew_id": self.crew_id, "number": 5,
                  "next": "wait for CI", "event": "noted #5", "event_kind": "investigate"})
        self.assertEqual(held.status, 200)
        # Review of !413: a claim comment posted before the refusal is yielded, which the route takes.
        self.assertEqual((await self.write(9, "yielded", "yield")).status, 200)
        self.assertEqual((await self.write(5, "implementing", "implement")).status, 200)
        self.assertEqual((await self.write(6, "skipped", "skip")).status, 200)
        sweep = await self.call(
            "PUT", "/crew/work",
            body={"owner": OWNER, "repo": REPO, "crew_id": self.crew_id, "event": "nothing taken",
                  "event_kind": "sweep"})
        self.assertEqual(sweep.status, 200)
        ee_gateway.set_stopped(False, WHO)
        self.assertEqual((await self.write(7, "claimed")).status, 200)

    async def test_4_a_draining_crew_is_refused_a_new_claim_and_keeps_the_one_it_holds(self):
        self.assertEqual((await self.write(5, "claimed")).status, 200)
        crew_store.set_crew_draining(OWNER, REPO, self.crew_id, True, self.root)
        res = await self.write(8, "claimed")
        self.assertEqual(res.status, 409)
        self.assertIn(ee_gateway.REASON_CREW_DRAINING, _payload(res)["error"])
        self.assertEqual((await self.write(5, "awaiting-ci", "ci")).status, 200)

    async def test_the_crew_drain_route_sets_and_clears_the_field(self):
        on = await self.call("POST", "/crew/drain",
                             body={"owner": OWNER, "repo": REPO, "id": self.crew_id, "draining": True})
        self.assertEqual(on.status, 200)
        self.assertTrue(_payload(on)["crew"]["draining_since"])
        off = await self.call("POST", "/crew/drain",
                              body={"owner": OWNER, "repo": REPO, "id": self.crew_id, "draining": False})
        self.assertEqual(_payload(off)["crew"]["draining_since"], "")
        bad = await self.call("POST", "/crew/drain",
                              body={"owner": OWNER, "repo": REPO, "id": self.crew_id, "draining": "yes"})
        self.assertEqual(bad.status, 400)


# ------------------------------------------------------------------ no new-work wake (test 1)


class TestNoScopeWakeWhileDraining(__import__("unittest").IsolatedAsyncioTestCase):
    """Driven like ``test_ee_two_gateways.py``: a fake forge, the real crew store and sweep."""

    def setUp(self):
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.draining = False

    async def _sweep(self):
        from test.eefork.ee_issue_radar_crew_runtime_helpers import _app, _FakeState
        from test.eefork.test_issue_radar_crew_runtime_wake import _WakeClient  # noqa: F401

        from kirocrew_ee.issue_radar.backend import crew_runtime as cr
        from kirocrew_ee.issue_radar.backend import provider

        wake = mock.AsyncMock(return_value=True)
        state = {"triager": True, "merger": True, "problem": None, "stopped": False, "draining": self.draining}
        with (
            mock.patch.object(provider, "client_for", return_value=self.forge),
            mock.patch.object(cr.provider, "client_for", return_value=self.forge),
            mock.patch.object(cr, "wake_crew", new=wake),
            mock.patch.object(ee_gateway, "state", side_effect=lambda: dict(state)),
            mock.patch.object(ee_triage, "load", side_effect=lambda: {}),
        ):
            await cr.sweep_repo(_app(_FakeState()), provider.key_from_parts(self.owner, self.repo), self.root)
        return [(call.args[3]["id"], call.args[4]) for call in wake.await_args_list]

    async def test_1_a_draining_gateway_sends_no_scope_label_wake_and_its_end_does(self):
        from test.eefork.ee_issue_radar_crew_runtime_helpers import OWNER as R_OWNER
        from test.eefork.ee_issue_radar_crew_runtime_helpers import REPO as R_REPO
        from test.eefork.ee_issue_radar_crew_runtime_helpers import _crew
        from test.eefork.test_issue_radar_crew_runtime_wake import _WakeClient

        self.owner, self.repo = R_OWNER, R_REPO
        self.forge = _WakeClient()
        alpha = _crew(self.root, name="Alpha", labels=["tier::1"])
        await self._sweep()  # first look: seeds, wakes nobody
        self.draining = True
        self.forge.add_issue(6, ["tier::1"])
        self.assertEqual(await self._sweep(), [])
        self.draining = False  # Resume: the mark was kept, so #6 wakes it now
        self.assertEqual(await self._sweep(), [(alpha["id"], "#6 scope-label")])

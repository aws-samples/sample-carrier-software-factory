"""#711: what the gateway is set to do and cannot (``ee_should``): each state is written to the
Activity log once when it appears, not again while it holds, and a ``cleared`` line when it ends;
the two role states are "Needs you" rows; the three causes of a waiting issue; the free-hands
table's words.

The role store, the steps and the triage store are replaced by plain values, as ``ee_gateway``
reads them; the log is ``test_ee_activity``'s fixture.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import (crew_runtime, ee_activity, ee_coverage, ee_gateway, ee_needs_you,
                                             ee_should, ee_steps, ee_triage)

from .test_ee_activity import log  # noqa: F401 - the fixture

B = "calc"


def roles(kind: str = "github") -> dict:
    return {"bindings": {B: {"forge": "f", "project": "northwind/calc"}},
            "forges": {"f": {"kind": kind, "host": "github.com" if kind == "github" else "gitlab.example.com"}}}


@pytest.fixture
def gw(monkeypatch, log):  # noqa: F811 - the log fixture
    """Merging and triage on for the binding, no step, no triage crew, the shims up, not stopped."""
    on = {"merger": True, "triager": True}
    s = SimpleNamespace(on=on, steps={}, triage={}, crews=[], roles=roles(), shims_down=False, stopped=False, log=log)
    monkeypatch.setattr(ee_gateway, "role_here", lambda b, role, r=None: s.on.get(role, False))
    monkeypatch.setattr(ee_gateway, "_shims_down", lambda: s.shims_down)
    monkeypatch.setattr(ee_gateway, "stopped", lambda: s.stopped)
    monkeypatch.setattr(ee_steps, "load_steps", lambda: s.steps)
    monkeypatch.setattr(ee_triage, "load", lambda: s.triage)
    monkeypatch.setattr(ee_should, "_crews_of", lambda r, b: s.crews)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.ee_creds.load_roles", lambda: s.roles)
    return s


def check_lines(log) -> list[dict]:  # noqa: F811
    return [r for r in log.lines() if r["process"] == "check"]


# ------------------------------------------------------------------ the two role states


def test_merging_on_and_no_merger_step_is_written_once_and_cleared(gw):
    ee_should.check_repo(B)
    ee_should.check_repo(B)  # holds: no second line
    lines = check_lines(gw.log)
    assert [(r["event"], r["reason"]) for r in lines if "merg" in r["reason"]] == [("cannot", "merging_no_merger")]
    assert lines[0]["text"] == ("Merging is on here and nothing merges: this repository has no merger step in this "
                                "gateway's config.")
    gw.steps = {B: {"merger": {"kind": "builtin"}}}
    ee_should.check_repo(B)
    merging = [r for r in check_lines(gw.log) if "merg" in (r.get("reason") or "")]
    assert [r["event"] for r in merging] == ["cannot", "cleared"] and merging[1]["since"]


def test_on_gitlab_with_no_step_the_old_sweep_merges_so_it_is_no_case(gw):
    gw.roles = roles("gitlab")
    assert ee_should.merging_idle(B) is None
    gw.on["merger"] = False  # "Merges here" off: nothing is expected to merge
    gw.roles = roles("github")
    assert ee_should.merging_idle(B) is None


def test_merging_with_a_step_and_the_shims_down_names_that_cause(gw):
    gw.steps = {B: {"merger": {"kind": "builtin"}}}
    gw.shims_down = True
    code, text = ee_should.merging_idle(B)
    assert code == "merging_shims_down" and "shims are not installed" in text


def test_triage_on_and_no_triage_crew_then_a_paused_one_then_a_running_one(gw):
    assert ee_should.triage_idle(B)[0] == "triage_no_crew"
    gw.triage = {"c_t": {"binding": B, "prompt_file": "triage.md"}}
    gw.crews = [{"id": "c_t", "name": "Tess", "enabled": False}]
    code, text = ee_should.triage_idle(B)
    assert code == "triage_crew_paused" and text.endswith("its triage crew Tess is paused.")
    ee_should.check_repo(B)
    gw.crews = [{"id": "c_t", "name": "Tess", "enabled": True}]
    assert ee_should.triage_idle(B) is None
    ee_should.check_repo(B)
    triage = [r for r in check_lines(gw.log) if "triage" in r["reason"]]
    assert [(r["event"], r["reason"]) for r in triage] == [("cannot", "triage_crew_paused"), ("cleared", "triage_crew_paused")]


def test_a_changed_cause_ends_the_old_line_and_writes_the_new_one(gw):
    ee_should.check_repo(B)
    gw.triage = {"c_t": {"binding": B, "prompt_file": "triage.md"}}
    gw.crews = [{"id": "c_t", "name": "Tess", "enabled": False}]
    ee_should.check_repo(B)
    triage = [(r["event"], r["reason"]) for r in check_lines(gw.log) if "triage" in r["reason"]]
    assert triage == [("cannot", "triage_no_crew"), ("cleared", "triage_no_crew"), ("cannot", "triage_crew_paused")]


def test_2026_12_11_both_states_give_both_needs_you_rows_and_both_log_lines(gw, monkeypatch):
    """The evening of 2026-12-11: "Merges here" on and no merger step, "Triages here" on and no
    triage crew. Both are rows of "Needs you" and both are lines of the log, in the same words."""
    ee_should.check_repo(B)
    lines = {r["reason"]: r["text"] for r in check_lines(gw.log)}
    assert set(lines) == {"merging_no_merger", "triage_no_crew"}
    assert ee_activity._last["check"]["ok"] and ee_activity._last["check"]["text"] == "calc: merging_no_merger, triage_no_crew"
    for name, fn in (("ee_git_ssh", "sign_in_expired"), ("ee_via", "sign_in_expired")):
        monkeypatch.setattr(f"kirocrew_ee.issue_radar.backend.{name}.{fn}", lambda host: False)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.ee_reach.stopped", lambda key: None)
    key = SimpleNamespace(provider="github", host="github.com", owner="northwind", repo="calc", slug="northwind/calc")
    rows = ee_needs_you._stopped(key, [], B, True, None, "main", None)
    idle = [r for r in rows if r["kind"] == "role_idle"]
    assert [(r["stopped"]["who"], r["stopped"]["code"]) for r in idle] == [
        ("merger", "merging_no_merger"), ("triager", "triage_no_crew")]
    assert [r["reason"] + "." for r in idle] == [lines["merging_no_merger"], lines["triage_no_crew"]]
    assert all(r["action"]["type"] == "repair" for r in idle)
    # On GitHub the code host's own word, as the other rows.
    assert idle[0]["stopped"]["consequence"] == "Nothing merges in this repository until a merger runs for it"


def test_nothing_on_means_no_row_and_no_line(gw):
    gw.on.update(merger=False, triager=False)
    assert ee_should.check_repo(B) == [] and ee_should.needs_you_rows(B) == [] and check_lines(gw.log) == []


# ------------------------------------------------------------------ a due step that is not run


def test_a_due_step_not_run_says_why_once_and_ends_when_it_runs(gw):
    gw.stopped = True
    ee_should.note_step(B, "merger", ran=False)
    ee_should.note_step(B, "merger", ran=False)
    gw.stopped = False
    ee_should.note_step(B, "merger", ran=True)
    lines = check_lines(gw.log)
    assert [(r["event"], r["reason"]) for r in lines] == [("cannot", "step_stopped"), ("cleared", "step_stopped")]
    assert lines[0]["text"] == "The merger step is due and is not run: the factory is stopped on this gateway."


@pytest.mark.parametrize("stopped, shims, code", [(False, True, "step_shims_down"), (False, False, "step_off_here")])
def test_the_other_causes_of_a_step_not_run(gw, stopped, shims, code):
    gw.stopped, gw.shims_down = stopped, shims
    assert ee_should.step_refused(B, "triager")[0] == code


def test_the_tick_writes_a_due_step_it_does_not_run(gw, monkeypatch):
    import asyncio

    monkeypatch.setattr(ee_steps, "due_steps", lambda now=None: [(B, "merger")])
    monkeypatch.setattr(ee_steps, "may_run", lambda b, s: False)
    monkeypatch.setattr(ee_steps, "_legacy_at", 10 ** 12)  # no old sweep in this tick
    assert asyncio.run(ee_steps.tick()) == []
    assert [r["reason"] for r in check_lines(gw.log)] == ["step_off_here"]


# ------------------------------------------------------------------ the issues


class Slot:
    def __init__(self, running: bool) -> None:
        self.running = running


def test_each_of_the_three_causes_for_the_same_waiting_issue(log, monkeypatch):  # noqa: F811
    """A crew at max_open, a crew mid-turn and a crew with an acting-phase item each give their own
    cause, and the issue they all cover gets one line naming each."""
    full = {"id": "c_full", "name": "Cigar", "max_open": 3, "labels": ["factory"]}
    busy = {"id": "c_busy", "name": "Grus", "max_open": 3, "labels": ["factory"]}
    acting = {"id": "c_act", "name": "Draco", "max_open": 3, "labels": ["factory"]}
    slots = {"c_busy": Slot(True)}
    state = SimpleNamespace(get_slot=lambda k: slots.get(k))
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.crew_runtime_session._slot_key", lambda c: c["id"])
    items = {"c_full": [{"phase": "awaiting-ci"}] * 3, "c_busy": [], "c_act": [{"phase": "implementing"}]}
    causes = {c["id"]: crew_runtime.take_block(state, c, items[c["id"]]) for c in (full, busy, acting)}
    assert causes == {"c_full": "at_limit", "c_busy": "mid_turn", "c_act": "acting_item"}
    assert crew_runtime._can_take(state, full, items["c_full"]) is False
    assert crew_runtime._can_take(state, {"id": "c_x", "max_open": 3}, []) is True

    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: "factory")
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: None)
    key = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="calc")
    rows = [(131, {"factory", "tier::2"}, ""), (140, {"factory"}, ""), (150, {"docs"}, "")]
    crew_runtime._note_waiting(key, [full, busy, acting], rows, lambda n, lab: False, set(), {}, causes, [])
    lines = [r for r in log.lines() if r["process"] == "check"]
    assert [r["number"] for r in lines] == [131, 140]  # #150 is not the factory's issue
    assert lines[0]["text"] == ("Waiting: Cigar is at its limit of 3, Grus is in a turn, Draco is working on "
                                "another item.")
    # Again: no new line. Grus's turn ends: the line changes, the old one ends.
    crew_runtime._note_waiting(key, [full, busy, acting], rows, lambda n, lab: False, set(), {}, causes, [])
    assert len([r for r in log.lines() if r["process"] == "check"]) == 2
    causes["c_busy"] = None  # Grus can take it now: the issue does not wait, Grus is woken
    crew_runtime._note_waiting(key, [full, busy, acting], rows, lambda n, lab: False, set(), {}, causes, [])
    tail = [(r["event"], r["number"]) for r in log.lines() if r["process"] == "check"][2:]
    assert tail == [("cleared", 131), ("cleared", 140)]


def test_an_issue_no_live_crew_covers_and_a_taken_one(log, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: "factory")
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: None)
    key = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="calc")
    crews = [{"id": "c_a", "name": "Alpha", "labels": ["factory", "tier::5"]}]
    rows = [(144, {"factory", "tier::2"}, ""), (145, {"factory", "tier::5"}, ""), (146, {"factory", "tier::2"}, "")]
    held = {"c_a": ({146}, set())}  # #146 is taken by a crew
    crew_runtime._note_waiting(key, crews, rows, lambda n, lab: False, set(), held, {"c_a": None}, [])
    lines = [r for r in log.lines() if r["process"] == "check"]
    assert [(r["number"], r["reason"]) for r in lines] == [(144, "no_crew_covers")]
    assert lines[0]["text"] == "No crew takes this: no scope covers `factory, tier::2`."


def test_an_issue_off_the_page_keeps_its_line(log, monkeypatch):  # noqa: F811
    """The GPT review of 98643f8d: the sweep reads one page of open issues. A waiting issue that
    fell off the page still waits: its line holds until a page shows it no longer waiting."""
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: "factory")
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: None)
    key = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="calc")
    crews = [{"id": "c_a", "name": "Alpha", "labels": ["factory", "tier::5"]}]
    page1 = [(144, {"factory", "tier::2"}, ""), (145, {"factory", "tier::5"}, "")]
    crew_runtime._note_waiting(key, crews, page1, lambda n, lab: False, set(), {}, {"c_a": None}, [])
    page2 = [(150, {"factory", "tier::5"}, ""), (145, {"factory", "tier::5"}, "")]  # #144 fell off
    crew_runtime._note_waiting(key, crews, page2, lambda n, lab: False, set(), {}, {"c_a": None}, [])
    assert [(r["event"], r["number"]) for r in check_lines(log)] == [("cannot", 144)]
    page3 = [(144, {"factory", "tier::5"}, "")]  # back on the page, and a crew covers it now
    crew_runtime._note_waiting(key, crews, page3, lambda n, lab: False, set(), {}, {"c_a": None}, [])
    assert [(r["event"], r["number"]) for r in check_lines(log)] == [("cannot", 144), ("cleared", 144)]


def test_two_repositories_without_a_binding_keep_their_own_lines(log, monkeypatch):  # noqa: F811
    """The GPT review of 98643f8d: without a binding, the repository names the keys, so one
    repository's pass never ends the other's lines."""
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: None)
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: None)
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: None)
    crews = [{"id": "c_a", "name": "Alpha", "labels": ["tier::5"]}]
    calc = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="calc")
    shop = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="shop")
    crew_runtime._note_waiting(calc, crews, [(7, {"tier::2"}, "")], lambda n, lab: False, set(), {}, {"c_a": None}, [])
    crew_runtime._note_waiting(shop, crews, [(7, {"tier::5"}, "")], lambda n, lab: False, set(), {}, {"c_a": None}, [])
    crew_runtime._note_waiting(shop, crews, [(8, {"tier::3"}, "")], lambda n, lab: False, set(), {}, {"c_a": None}, [])
    assert [(r["event"], r["number"]) for r in check_lines(log)] == [("cannot", 7), ("cannot", 8)]
    assert len(log.held()) == 2


def test_a_draining_crew_still_covers_and_is_its_own_cause(log, monkeypatch):  # noqa: F811
    """The GPT review of 1e7307dd: the only crew whose scope covers the issue is draining. The
    issue is covered: it waits, and the line says why, not that no scope covers it."""
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: None)
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: "retiring" if c["id"] == "c_d" else None)
    key = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="calc")
    crews = [{"id": "c_d", "name": "Draco", "labels": ["tier::2"]}]
    crew_runtime._note_waiting(key, crews, [(9, {"tier::2"}, "")], lambda n, lab: False, set(), {}, {"c_d": None}, [])
    (line,) = check_lines(log)
    assert (line["reason"], line["text"]) == ("waiting", "Waiting: Draco is finishing its work and takes no new issue.")


def test_a_waiting_issue_that_closed_ends_its_line(log, monkeypatch):  # noqa: F811
    """The GPT review of 1e7307dd: a closed issue is on no page again. The open list (the cache)
    does not have it, so its line ends; one off the page that is still open keeps its line."""
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: None)
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: None)
    key = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="calc")
    crews = [{"id": "c_a", "name": "Alpha", "labels": ["tier::5"]}]
    rows = [(20, {"tier::2"}, ""), (21, {"tier::2"}, "")]
    crew_runtime._note_waiting(key, crews, rows, lambda n, lab: False, set(), {}, {"c_a": None}, [], {20, 21})
    crew_runtime._note_waiting(key, crews, [(30, {"tier::5"}, "")], lambda n, lab: False, set(), {}, {"c_a": None}, [],
                               {21, 30})  # #20 closed, #21 fell off the page
    assert [(r["event"], r["number"]) for r in check_lines(log)] == [("cannot", 20), ("cannot", 21), ("cleared", 20)]


def test_a_removed_step_and_a_removed_binding_end_their_lines(gw):
    """The GPT review of 1e7307dd: a step removed from steps.json, or a binding removed from the
    role store, is never seen again; the next check of a repository ends their lines."""
    gw.stopped = True
    gw.steps = {B: {"merger": {}}, "other": {"triager": {}}}
    gw.roles["bindings"]["other"] = {"forge": "f", "project": "northwind/other"}
    ee_should.note_step(B, "merger", ran=False)
    ee_should.note_step("other", "triager", ran=False)
    gw.on.update(merger=False, triager=False)
    ee_should.check_repo(B)
    assert check_lines(gw.log)[-1]["event"] == "cannot"  # both still there
    gw.steps = {}
    del gw.roles["bindings"]["other"]
    ee_should.check_repo(B)
    ended = [(r["binding"], r["reason"]) for r in check_lines(gw.log) if r["event"] == "cleared"]
    assert sorted(ended) == [("calc", "step_stopped"), ("other", "step_stopped")]
    assert gw.log.held() == {}


def test_the_door_passes_the_check_process():
    """The GPT review of 1e7307dd: the door's shape for ``process`` is every process of the log."""
    from kirocrew_ee.issue_radar.backend import ee_door

    for p in ee_activity.PROCESSES:
        assert ee_door._ACTIVITY_SHAPES["process"].match(p), p
    assert ee_door._activity_fields({"process": "check", "event": "cannot", "reason": "waiting"})["process"] == "check"
    assert "process=<watcher|wake|step|merger|check>" in ee_door.USAGE


def test_the_sweep_checks_the_issues_with_new_work_waking_off(log, monkeypatch, tmp_path):  # noqa: F811
    """The GPT review of 2e5a7f88: the issue check runs on every pass, also with new-work waking off
    (no page is read then: the open list of the cache is used). Driven through detect_new_work,
    with a crew at its limit, so the wiring from the crew's items to the line is tested too."""
    import asyncio

    from kirocrew_ee.issue_radar.backend import crew_store, identity, store

    cigar = {"id": "c_cigar", "name": "Cigar", "max_open": 3, "labels": ["tier::5"], "enabled": True}
    monkeypatch.setattr(identity, "binding_for", lambda host, project: "calc")
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: None)
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: None)
    monkeypatch.setattr(crew_store, "read_settings", lambda *a, **k: {"crew_wake_on_new_work": False})
    monkeypatch.setattr(crew_store, "list_work_items",
                        lambda *a, **k: [{"number": n, "phase": "awaiting-ci"} for n in (1, 2, 3)])
    monkeypatch.setattr(crew_store, "read_skips", lambda *a, **k: {})
    monkeypatch.setattr(store, "read_routes_in_force", lambda *a, **k: {})
    monkeypatch.setattr(store, "read_issues_cache", lambda *a, **k: [
        {"number": 9, "labels": [{"name": "tier::5"}], "updated_at": "2026-12-11T21:00:00Z"},
        {"number": 1, "labels": [{"name": "tier::5"}, {"name": "crew: in progress"}], "updated_at": "2026-12-11T21:00:00Z"}])
    monkeypatch.setattr(crew_runtime, "_read_open_issues", lambda key: pytest.fail("no page is read with waking off"))
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.crew_runtime_session._slot_key", lambda c: c["id"])
    key = SimpleNamespace(provider="gitlab", host="gitlab.example.com", owner="northwind", repo="calc")
    state = SimpleNamespace(get_slot=lambda k: None)
    found, _plan = asyncio.run(crew_runtime.detect_new_work(state, key, [cigar], tmp_path))
    assert found == {}
    assert [(r["number"], r["text"]) for r in check_lines(log)] == [(9, "Waiting: Cigar is at its limit of 3.")]


def test_a_repository_with_no_live_crew_says_no_crew_takes_its_issues(log, monkeypatch, tmp_path):  # noqa: F811
    """The GPT reviews of 2e5a7f88 and fb7380cf: with no live crew the sweep returns before the
    new-work pass; a repository of the factory still gets its issue check, on the cache. Driven
    through sweep_repo on a repository with no crew record at all."""
    import asyncio

    from kirocrew_ee.issue_radar.backend import crew_store, identity, store

    monkeypatch.setattr(identity, "binding_for", lambda host, project: "calc")
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: None)
    monkeypatch.setattr(crew_store, "read_settings", lambda *a, **k: {})
    monkeypatch.setattr(crew_store, "read_skips", lambda *a, **k: {})
    monkeypatch.setattr(store, "read_routes_in_force", lambda *a, **k: {})
    monkeypatch.setattr(store, "read_issues_cache", lambda *a, **k: [
        {"number": 4, "labels": [{"name": "tier::2"}], "updated_at": "2026-12-11T21:00:00Z"}])
    key = SimpleNamespace(provider="gitlab", host="gitlab.example.com", owner="northwind", repo="calc")
    assert crew_store.list_crews("northwind", "calc", tmp_path) == []  # no crew record at all
    assert asyncio.run(crew_runtime.sweep_repo({}, key, tmp_path)) == {}
    assert [(r["number"], r["reason"]) for r in check_lines(log)] == [(4, "no_crew_covers")]
    monkeypatch.setattr(identity, "binding_for", lambda host, project: None)  # not the factory's: nothing
    key2 = SimpleNamespace(provider="gitlab", host="gitlab.example.com", owner="northwind", repo="other")
    asyncio.run(crew_runtime._check_without_crews(key2, tmp_path))
    assert len(check_lines(log)) == 1


def test_free_hands_gives_the_cause_the_issue_check_gives(monkeypatch):
    """The GPT review of 2e5a7f88: a crew at its limit with an acting item is "working on another
    item" on the issue page; free hands says the same (take_block), not "at its limit"."""
    from kirocrew_ee.issue_radar.backend import crew_store, ee_needs_you as ny

    crew = {"id": "c_bob", "name": "Bob", "labels": ["area::api"], "max_open": 2}
    monkeypatch.setattr(ny, "_crews", lambda owner, repo, root: [crew])
    monkeypatch.setattr(ee_coverage, "_crew_state", lambda key, c: "running")
    monkeypatch.setattr(crew_store, "list_work_items",
                        lambda *a, **k: [{"number": 1, "phase": "implementing"}, {"number": 2, "phase": "awaiting-ci"}])
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.store.read_issues_snapshot",
                        lambda *a, **k: {"rows": [{"number": 3, "labels": [{"name": "area::api"}]}]})
    key = SimpleNamespace(provider="gitlab", host="gitlab.example.com", owner="northwind", repo="calc")
    out = ee_coverage.coverage(key)
    (api, _none) = next(c["rows"] for c in out["cuts"] if c["family"] == "area::")
    assert api["verdict"] == "hands_busy"
    assert api["why"] == "Waiting: Bob is working on another item."


def test_a_first_sight_says_how_many_it_marked(log, monkeypatch):  # noqa: F811
    checks = {"scope": {}, "new_mark": {}}
    free = [(1, {"factory"}), (2, {"factory"}), (3, {"docs"})]
    seeded = crew_runtime._scope_wakes(checks, "c_a", ["factory"], free, {}, {}, False)
    assert seeded == 2
    assert crew_runtime._scope_wakes(checks, "c_a", ["factory"], free, {}, {}, False) is None
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda b: None)
    monkeypatch.setattr(ee_gateway, "drain_reason", lambda c: None)
    key = SimpleNamespace(host="gitlab.example.com", owner="northwind", repo="calc")
    crew = {"id": "c_a", "name": "Alpha", "labels": ["factory"]}
    crew_runtime._note_waiting(key, [crew], [], lambda n, lab: False, set(), {}, {}, [(crew, seeded)])
    (line,) = [r for r in log.lines() if r["process"] == "check"]
    assert (line["reason"], line["crew_id"]) == ("first_sight", "c_a")
    assert line["text"] == "Alpha: marked 2 open issues as seen; the next change wakes it."


def test_the_codes_are_fixed_words_the_door_passes_on():
    for code in ee_should.CODES:
        assert ee_activity.fixed_reason(code) == code
    assert "check" in ee_activity.PROCESSES and "cannot" in ee_activity.EVENTS


# ------------------------------------------------------------------ the free-hands table


def test_the_free_hands_table_says_why_it_waits_in_the_same_words():
    crews = [{"id": "c_bob", "name": "Bob", "scope": ["area::api"], "running": True, "max_open": 3, "open": 3}]
    out = ee_coverage.build(crews, [{"number": 1, "labels": ["area::api"]}], "crew: in progress")
    (api, _none) = next(c["rows"] for c in out["cuts"] if c["family"] == "area::")
    assert api["verdict"] == "hands_busy"
    assert api["why"] == ee_should.waiting_text([({"name": "Bob", "max_open": 3}, ee_should.AT_LIMIT)])
    assert api["why"] == "Waiting: Bob is at its limit of 3."
    assert _none["why"] is None


# ------------------------------------------------------------------ the pages' fixture

ITEM_FIXTURE = (__import__("pathlib").Path(ee_should.__file__).resolve().parents[4]
                / "ui" / "tests-ee" / "itemActivityFixtures.ts")


def item_scenario(monkeypatch) -> dict:
    """The answer of ``GET /activity`` the issue and merge request pages read: a merge request the
    merger holds, an issue a crew was woken for, one whose crews cannot take it and one no scope
    covers. The issues and their labels are the screenshot pages' own (``needsYouFixtures.ts``:
    #131, #136 with ``tier::2`` only, !58 waiting for an approval). The UI test of the line and its
    screenshots read this, as ``ITEM_ACTIVITY`` of ``ui/tests-ee/itemActivityFixtures.ts``."""
    import itertools

    t0 = 1797025200.0  # 2026-12-11T21:40:00Z
    ticks = itertools.count()
    monkeypatch.setattr(ee_activity, "_now", lambda: t0 + 60 * next(ticks))
    monkeypatch.setattr(ee_activity, "_repos", lambda: {"northwind-storefront": {
        "provider": "gitlab", "host": "gitlab.example.com", "owner": "northwind", "repo": "storefront"}})
    b = "northwind-storefront"
    cigar = {"id": "c_cigar", "name": "Cigar", "max_open": 3}
    ee_activity.condition("merger", "not_merged", reason="no_human_approval_on_the_head_commit", binding=b, kind="mr",
                          number=58, text="!58 not merged: no human approval on the head commit")
    ee_activity.record("wake", "woken", binding=b, kind="issue", number=140, crew_id="c_cigar", reason="started",
                       text="woken (#140 scope-label): turn started")
    ee_should.note_issues(b, {
        131: (ee_should.WAITING, ee_should.waiting_text([(cigar, ee_should.AT_LIMIT),
                                                          ({"id": "c_bf", "name": "Butterfly"}, ee_should.MID_TURN)])),
        136: (ee_should.NO_CREW_COVERS, ee_should.uncovered_text({"tier::2"}))})
    for p, text in (("watcher", "northwind/storefront: ok"), ("wake", ""), ("step", "northwind-storefront merger: ok"),
                    ("merger", "0 merged, 1 waiting"), ("check", "northwind-storefront: ok")):
        ee_activity.ran(p, True, text)
    return ee_activity.read()


def test_the_pages_fixture_is_the_backends_own_answer(log, monkeypatch):  # noqa: F811
    out = json.loads(json.dumps(item_scenario(monkeypatch)))
    by = {(r.get("kind"), r.get("number")): r["text"] for r in out["rows"]}
    assert by[("issue", 131)] == "Waiting: Cigar is at its limit of 3, Butterfly is in a turn."
    assert by[("issue", 136)] == "No crew takes this: no scope covers `tier::2`."
    written = ITEM_FIXTURE.read_text().split("export const ITEM_ACTIVITY = ", 1)[1]
    assert out == json.loads(written), "run item_scenario() again and write its answer into " + str(ITEM_FIXTURE)

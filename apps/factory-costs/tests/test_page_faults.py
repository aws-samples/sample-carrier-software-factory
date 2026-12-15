"""#308: single faults of the Factory Costs page, the parts the backend answers."""

from __future__ import annotations

import json

from backend import collect, metrics, names

NOW = 1792990800.0  # a fixed instant, 05:00 UTC
DAY = 86400


def _att(**kw):
    a = {"id": "a", "ts": NOW - 60, "end": NOW - 50, "source": "session", "slot": "chat-1", "agent": "",
         "model": "m", "credits": 1.0, "metered": True, "agent_ms": 10, "outcome": "end_turn", "issue": None,
         "mr": None, "stage": "", "attribution": "none", "human": False}
    a.update(kw)
    return a


# --- 3: the average per day counts the days the factory ran ------------------------------------

def test_the_window_counts_days_from_the_first_run_not_the_whole_window():
    runs = [_att(id="a", ts=NOW - 3 * DAY, end=NOW - 3 * DAY + 10), _att(id="b")]
    k = metrics.build({"attempts": runs}, window_days=30, now=NOW)["kpis"]
    assert k["active_days"] == 4          # the day of the first run, two days between, and today
    empty = metrics.build({"attempts": []}, window_days=30, now=NOW)["kpis"]
    assert empty["active_days"] == 0


def test_a_factory_older_than_the_window_counts_the_whole_window():
    runs = [_att(id="a", ts=NOW - 40 * DAY, end=NOW - 6 * DAY - 3600), _att(id="b")]
    k = metrics.build({"attempts": runs}, window_days=7, now=NOW)["kpis"]
    assert k["active_days"] == 7


# --- 2: what the spend that was no task's work went to ------------------------------------------

def test_the_spend_that_was_no_tasks_work_is_split_by_what_it_was():
    runs = [_att(id="t", issue=7, credits=73.0, slot="crew-c_11111111"),
            _att(id="p", credits=20.0, slot="crew-c_11111111", stage=collect.PATROL),
            _att(id="c", credits=5.0, slot="chat-1"),
            _att(id="s", credits=1.0, source="subagent", slot="sub-1"),
            _att(id="o", credits=1.0, source="cron", slot="cron:cron-x")]
    k = metrics.build({"attempts": runs}, window_days=1, now=NOW)["kpis"]
    assert k["attributed_share"] == 0.73
    assert k["unattributed"] == {"patrol": 20.0, "chat": 5.0, "helpers": 1.0, "other": 1.0}


# --- 4: crews by name -----------------------------------------------------------------------------

def test_a_crew_is_shown_by_its_name_and_its_id_is_kept():
    runs = [_att(slot="crew-c_62822c5e", credits=2.0)]
    rows = metrics.build({"attempts": runs}, window_days=1, now=NOW,
                         crew_names={"c_62822c5e": "Alpha"})["breakdown"]["agent"]
    assert rows[0]["key"] == "Crew Alpha" and rows[0]["id"] == "c_62822c5e"
    unnamed = metrics.build({"attempts": runs}, window_days=1, now=NOW)["breakdown"]["agent"]
    assert unnamed[0]["key"] == "Crew c_62822c5e"


def test_two_crews_with_one_name_stay_two_rows():
    # Names are unique within one repository; a gateway can serve several.
    runs = [_att(id="a", slot="crew-c_11111111", credits=2.0), _att(id="b", slot="crew-c_22222222", credits=1.0)]
    rows = metrics.build({"attempts": runs}, window_days=1, now=NOW,
                         crew_names={"c_11111111": "Alpha", "c_22222222": "Alpha"})["breakdown"]["agent"]
    assert [r["key"] for r in rows] == ["Crew Alpha (c_11111111)", "Crew Alpha (c_22222222)"]


def test_crew_names_are_read_from_the_radars_crew_records(tmp_path, monkeypatch):
    data = tmp_path / "data"
    for rel, name in (("repos/me/app/crews/c_62822c5e.json", "Alpha"),
                      ("gitlab/gitlab/gitlab.example/repos/grp/app/crews/c_0000aaaa.json", "Beta")):
        (data / rel).parent.mkdir(parents=True)
        (data / rel).write_text(json.dumps({"id": rel.rsplit("/", 1)[1][:-5], "name": name}))
    (data / "repos/me/app/crews/settings.json").write_text("{}")
    (data / "repos/me/app/crews/c_bad.json").write_text("not json")
    monkeypatch.setattr(names, "radar_data", lambda: data)
    assert names.crew_names() == {"c_62822c5e": "Alpha", "c_0000aaaa": "Beta"}
    monkeypatch.setattr(names, "radar_data", lambda: None)
    assert names.crew_names() == {}


# --- 5: a word that is not one of the factory's stages ------------------------------------------

def test_a_phase_that_is_not_one_of_the_factorys_stages_is_other():
    # Not "Other": that is the folded row of a ranked list.
    assert collect.stage_of_phase("done") == collect.OTHER_STAGE == "Other stage"
    assert collect.stage_of_phase("implementing") == "Implement"
    assert collect.stage_of_phase("awaiting-reply", turn=False) == "Waiting for reporter"
    assert collect.stage_of_phase("awaiting-reply") == "Triage"


# --- 1, 6, 10: the runs behind a badge or a row ---------------------------------------------------

def test_the_runs_behind_a_badge_or_a_row_can_be_listed():
    rows = [_att(id="m", issue=7), _att(id="u", issue=7, metered=False, outcome="failed"),
            _att(id="b", metered=False, source="background"), _att(id="i", outcome="interrupted", metered=False)]
    pick = lambda **q: [a["id"] for a in rows if metrics.pick_attempt(a, **q)]  # noqa: E731
    assert pick(issue="7") == ["m", "u"]
    assert pick(issue="") == ["b", "i"]
    # "ended before a cost was reported": the badge counts no gateway background turn.
    assert pick(unmetered=True) == ["u", "i"]
    assert pick(outcome="failed") == ["u"]


def test_the_attempts_route_lists_the_runs_of_a_badge_or_a_row(monkeypatch, tmp_path):
    import asyncio
    import sys
    import types

    import pytest

    pytest.importorskip("aiohttp")
    fake = types.ModuleType("kiro_crew.apps.route_registry")
    fake.AppRoute = lambda *a: a
    for name in ("kiro_crew", "kiro_crew.apps"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "kiro_crew.apps.route_registry", fake)
    from backend import routes

    now = NOW
    monkeypatch.setattr(routes.time, "time", lambda: NOW)
    rows = [_att(id="m", issue=7, ts=now - 60, end=now - 50),
            _att(id="u", issue=7, metered=False, outcome="failed", ts=now - 40, end=now - 30),
            _att(id="n", ts=now - 20, end=now - 10),
            # Tagged with its MR only: the summary counts it for the MR's issue, so does the list.
            _att(id="r", mr=3, ts=now - 15, end=now - 12),
            # Three days ago: in the 7-day window, not on today's picked day.
            _att(id="old", issue=7, ts=now - 3 * DAY, end=now - 3 * DAY + 10)]
    # #319: the local runs and the radar's repositories' code host data, as _gather gives them.
    monkeypatch.setattr(routes, "_gather", lambda *a, **k: (
        {"attempts": rows}, {"attempts": [], "mrs": {"3": {"iid": 3, "issue": 7}}}, {}))
    ctx = types.SimpleNamespace(storage=None)

    def answer(query):
        req = types.SimpleNamespace(query=query)
        return json.loads(asyncio.run(routes.attempts(req, ctx)).body)

    def ids(query):
        return [a["id"] for a in answer(query)["attempts"]]

    assert ids({"issue": "7", "days": "1"}) == ["m", "u", "r"]
    assert ids({"issue": "7", "days": "7"}) == ["old", "m", "u", "r"]
    today = metrics._day(now, metrics.zone(None))
    assert ids({"issue": "7", "days": "7", "day": today}) == ["m", "u", "r"]
    # A day that is not a day, or not one of the window, is the whole window, as on the summary.
    for bad in ("not-a-day", "2026-02-30", "2001-01-01"):
        assert ids({"issue": "7", "days": "7", "day": bad}) == ["old", "m", "u", "r"]
    assert answer({"issue": "7", "days": "7"})["total"] == 4
    # More runs than one answer holds: the newest, and the total says how many there are.
    monkeypatch.setattr(routes, "MAX_RUNS", 2)
    cut = answer({"issue": "7", "days": "7"})
    assert [a["id"] for a in cut["attempts"]] == ["u", "r"] and cut["total"] == 4
    monkeypatch.setattr(routes, "MAX_RUNS", 500)
    assert ids({"days": "1"}) == ["n"]              # as before: the runs of no issue
    assert ids({"days": "1", "unmetered": "1"}) == ["u"]
    assert ids({"days": "1", "outcome": "failed"}) == ["u"]


# --- the page's words and wiring (App.tsx; the app has no browser test runner) ---------------

def _app():
    from pathlib import Path
    return (Path(__file__).resolve().parent.parent / "ui" / "src" / "App.tsx").read_text(encoding="utf-8")


def test_the_badges_say_what_they_count_and_open_their_runs():
    app = _app()
    assert "ended before a cost was reported</Chip>" in app and "turns not metered" not in app
    assert "query: 'unmetered=1'" in app
    assert "Their cost is unknown and is not counted in any amount on this page." in app
    assert "of the spend was work on a task</Chip>" in app and "attributed to an issue" not in app
    assert "crews that woke, checked the tracker, found nothing to take and stopped:" in app
    assert "known costs only" in app


def test_the_average_per_day_divides_by_the_days_the_factory_ran():
    app = _app()
    assert "const ran = several ? (k.active_days ?? dayUsd.length) : 1" in app and "k.usd / dayUsd.length" not in app
    assert "over {daysWord(ran)}" in app


def test_a_row_of_cost_per_issue_and_of_the_failed_runs_opens_its_runs():
    app = _app()
    # #319: a row of several repositories asks for its runs by its key (<binding>:<number>).
    assert "query: `issue=${encodeURIComponent(r.repo ? r.key ?? String(r.issue) : String(r.issue))}`" in app
    assert "query: `outcome=${encodeURIComponent(o)}`" in app
    assert "${BASE}/attempts?days=${days}" in app and "&day=${day}" in app
    assert "`The newest ${runs.length} of ${total} runs, newest first`" in app
    # A run with no stage is named as "Where the credits go" names it: a chat is "Chat", not "session".
    assert "<td>{runStage(r)}</td>" in app and "r.stage || r.source" not in app
    assert "{ subagent: 'Subagent', background: 'Overhead', cron: 'Cron', ci: 'CI agent' }" in app
    assert "${k!.issues === 1 ? 'issue' : 'issues'}" in app
    # Enter on the issue's own link opens the issue, not the runs.
    assert "if (e.target !== e.currentTarget) return" in app


def test_a_click_on_a_days_bar_picks_the_bar_under_the_pointer():
    app = _app()
    # Before, the click used the last mouse-move's bar, so a click with no move before it did nothing.
    assert "hover != null && pts[hover].v > 0) { onPick" not in app
    assert "const i = at(e)" in app
    # Each day owns one equal slot: the right half of a bar is still that day.
    assert "Math.floor(f * pts.length)" in app


def test_set_a_budget_opens_the_budget_field():
    app = _app()
    assert "onSetBudget={() => setShowSettings('budget')}" in app
    assert "getElementById('fc-budget_usd')" in app
    settings = app[app.index("function SettingsPanel("):app.index("// ---- states ----")]
    assert settings.index("field('budget_usd'") < settings.index("<ThemePicker")


def test_time_by_stage_has_two_labelled_columns_and_failed_runs_count_runs():
    app = _app()
    stage = app[app.index("function StageTime("):app.index("function Outcomes(")]
    assert "<th scope=\"col\">Agent working</th><th scope=\"col\">Waiting</th>" in stage
    assert "maxRun" in stage and "maxWait" in stage and "b.running_ms - a.running_ms" in stage
    outcomes = app[app.index("function Outcomes("):app.index("// ---- the runs behind")]
    assert ">Runs</th>" in outcomes and "not reported" in outcomes and "Turns</th>" not in outcomes
    assert "failed or ${n === 1 ? 'was' : 'were'} cut off ${period}" in app

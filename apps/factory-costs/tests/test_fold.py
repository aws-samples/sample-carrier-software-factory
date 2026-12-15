"""End-to-end fold over a synthetic data home shaped like a real Kiro Crew one."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from backend import collect, metrics

T0 = 0.0  # one hour ago; set when each test starts (_clock), never at import (#475)


@pytest.fixture(autouse=True)
def _clock():
    """#475: the time the test compares with is read when the test starts, not at import, so a
    slow suite before it does not age it."""
    global T0
    T0 = time.time() - 3600


def _w(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def _ev(seq: int, typ: str, dt: float, **data) -> dict:
    return {"type": typ, "seq": seq, "time": int((T0 + dt) * 1000), "src": "gateway", "data": data}


def _radar(seq, dt, number, phase, **kw):
    return _ev(seq, "radar/recorded", dt, crew_id="c1", owner="team", repo="app",
               number=number, phase=phase, event="x", event_kind="phase", **kw)


def make_home(tmp_path: Path) -> Path:
    home = tmp_path / "crew"
    crew = [
        {"type": "session", "version": 1, "id": "s1", "agent": "kirocrew", "slot": "crew-c1", "cwd": "/w"},
        _radar(1, 0, 7, "claimed"),
        _radar(2, 1, 7, "implementing", branch="crew/c1/issue-7"),
        _ev(3, "turn/started", 2, turn=1, actor="user"),
        _ev(4, "subagent/spawned", 3, agent_id="sub1", turn=1),
        _ev(5, "turn/completed", 62, turn=1, stop_reason="end_turn", duration_ms=60000,
            model="claude-opus-5.5", credits=10.0),
        _radar(6, 63, 7, "awaiting-ci", pr_number=3),
        # 20 minutes waiting for CI, then review fixes
        _radar(7, 1263, 7, "addressing-review", pr_number=3),
        _ev(8, "message/received", 1264, turn=2, role="user", source="dashboard", text="also rename it"),
        _ev(9, "turn/started", 1264, turn=2, actor="user"),
        _ev(10, "turn/completed", 1294, turn=2, stop_reason="failed", duration_ms=30000,
            model="claude-sonnet-5.5", credits=2.0),
        _radar(11, 1300, 7, "awaiting-merge", pr_number=3),
        _radar(12, 1900, 7, "resolved", pr_number=3, outcome="merged"),
        # crew moves on to issue 9
        _radar(13, 1950, 9, "investigating"),
        _ev(14, "turn/started", 1950, turn=3, actor="user"),
        _ev(15, "turn/completed", 1960, turn=3, stop_reason="end_turn", duration_ms=10000,
            model="claude-opus-5.5", credits=1.5),
    ]
    _w(home / "crew-log/sessions/s1-aa/log.jsonl", crew)
    chat = [
        {"type": "session", "version": 1, "id": "s2", "agent": "kirocrew", "slot": "chat-1", "cwd": "/repo"},
        _ev(1, "message/received", 10, turn=1, role="user", source="dashboard", text="design for issue 9"),
        _ev(2, "turn/started", 10, turn=1, actor="user"),
        _ev(3, "turn/completed", 40, turn=1, stop_reason="end_turn", duration_ms=30000,
            model="claude-opus-5.5", credits=4.0),
        _ev(4, "ledger/recorded", 41, slot="chat-1", artifacts={"issue": "11", "stage": "Design"}),
        _ev(5, "turn/started", 50, turn=2, actor="user"),
        _ev(6, "turn/completed", 70, turn=2, stop_reason="end_turn", duration_ms=20000,
            model="claude-opus-5.5"),  # unmetered: no credits field
    ]
    _w(home / "crew-log/sessions/s2-bb/log.jsonl", chat)
    iso = lambda dt: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(T0 + dt))  # noqa: E731
    _w(home / "usage/tokens/today.jsonl", [
        # counted already via the crew log: must be skipped
        {"_type": "tokens", "ts": iso(62), "slot": "crew-c1", "credits": 10.0, "duration_ms": 60000},
        {"_type": "tokens", "ts": iso(50), "slot": "subagent:sub1", "credits": 3.0, "duration_ms": 45000,
         "model": "claude-sonnet-5.5", "surface": "subagent"},
        {"_type": "tokens", "ts": iso(5), "slot": "_bg", "credits": 0.5, "duration_ms": 900, "surface": "bg:title"},
    ])
    return home


def test_attribution_and_totals(tmp_path):
    home = make_home(tmp_path)
    got = collect.collect(home=home, days=1)
    m = metrics.build(got, usd_per_credit=0.02, window_days=1)
    k = m["kpis"]
    assert k["credits"] == 10 + 2 + 1.5 + 4 + 3 + 0.5  # crew + chat + subagent + bg, no double count
    assert k["usd"] == round(21.0 * 0.02, 2)
    assert k["unmetered_attempts"] == 1
    issues = {r["issue"]: r for r in m["issues"]}
    assert issues[7]["credits"] == 10 + 2 + 3  # subagent inherits issue 7 from its spawn point
    assert issues[7]["mrs"] == [3]
    assert issues[7]["wasted_credits"] == 2.0
    assert issues[7]["human"] == 1
    assert issues[9]["credits"] == 1.5 + 4.0  # crew turn + chat turn that named "issue 9"
    assert issues[11]["credits"] == 0.0  # ledger tag arrived after the metered turn; next one unmetered
    st = {s["stage"]: s for s in m["stages"]}
    assert st["Implement"]["credits"] == 13.0
    assert st["Review fixes"]["credits"] == 2.0
    assert abs(st["Waiting for CI"]["waiting_ms"] - 1200_000) < 2000
    assert abs(st["Approval"]["waiting_ms"] - 600_000) < 2000
    assert m["outcomes"][0]["outcome"] == "failed"


def test_a_timed_out_turn_is_counted_as_wasted(tmp_path):
    """#606: a turn killed by its ceiling reports stop_reason `timeout`; it produced nothing, so
    its spend is wasted like a failed or cancelled turn."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s9", "agent": "kirocrew", "slot": "crew-c9", "cwd": ""},
        _ev(1, "turn/started", 1, turn=1),
        _radar(2, 2, 42, "implementing"),
        _ev(3, "turn/completed", 61, turn=1, stop_reason="timeout", duration_ms=60000, credits=5.0),
    ]
    _w(home / "crew-log/sessions/s9-aa/log.jsonl", log)
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    issues = {r["issue"]: r for r in m["issues"]}
    assert issues[42]["wasted_credits"] == 5.0
    assert any(o["outcome"] == "timeout" for o in m["outcomes"])


def test_a_dead_turn_recovers_its_credits_from_the_usage_row(tmp_path):
    """#606: a failed or timed-out turn ends with no credits in the crew log; the usage/tokens
    row of the same slot and end second carries them. Recover them and keep the turn wasted."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s7", "agent": "kirocrew", "slot": "crew-c7", "cwd": ""},
        _ev(1, "turn/started", 10, turn=1),
        _rk(2, 11, 30, "implementing", "implement"),
        _ev(3, "turn/completed", 70, turn=1, stop_reason="timeout", duration_ms=60000),  # no credits
    ]
    _w(home / "crew-log/sessions/s7-aa/log.jsonl", log)
    iso = lambda dt: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(T0 + dt))  # noqa: E731
    _w(home / "usage/tokens/today.jsonl", [
        {"_type": "tokens", "ts": iso(70), "slot": "crew-c7", "credits": 7.5, "duration_ms": 60000},
    ])
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[30]["credits"] == 7.5           # recovered from the usage row, not 0
    assert by[30]["wasted_credits"] == 7.5    # timeout is a wasted outcome
    assert m["kpis"]["unmetered_attempts"] == 0


def test_recovery_does_not_steal_a_metered_turns_usage_row(tmp_path):
    """#606: a slot with a metered turn and a creditless turn close together, each with its own
    usage row, recovers only the creditless turn's own row -- the metered turn's credits are not
    counted twice (nearest-turn assignment)."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s7b", "agent": "kirocrew", "slot": "crew-c7b", "cwd": ""},
        _ev(1, "turn/started", 10, turn=1),
        _rk(2, 11, 70, "implementing", "implement"),
        _ev(3, "turn/completed", 40, turn=1, stop_reason="end_turn", duration_ms=30000, credits=5.0),
        _ev(4, "turn/started", 100, turn=2),
        _rk(5, 101, 70, None, "implement"),  # still working #70; this turn dies with no credits
        _ev(6, "turn/completed", 130, turn=2, stop_reason="failed", duration_ms=30000),
    ]
    _w(home / "crew-log/sessions/s7b-aa/log.jsonl", log)
    iso = lambda dt: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(T0 + dt))  # noqa: E731
    _w(home / "usage/tokens/today.jsonl", [
        {"_type": "tokens", "ts": iso(40), "slot": "crew-c7b", "credits": 5.0, "duration_ms": 30000},   # turn 1's own row
        {"_type": "tokens", "ts": iso(130), "slot": "crew-c7b", "credits": 9.0, "duration_ms": 30000},  # turn 2's own row
    ])
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    assert m["kpis"]["credits"] == 14.0        # 5 (metered) + 9 (recovered), the 5 row is not re-added
    by = {r["issue"]: r for r in m["issues"]}
    assert by[70]["wasted_credits"] == 9.0     # only the dead turn is wasted, with its own row's credits


def test_a_dead_multi_issue_turn_splits_recovered_credits_across_its_shares(tmp_path):
    """#606 (review of !657): a failed turn that touched two issues is split into shares that
    end at the same time; its usage row's credits spread across them by weight, not onto one."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s8c", "agent": "kirocrew", "slot": "crew-c8c", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 80, "implementing", "implement"),
        _rk(3, 2, 80, "implementing", "implement"),      # 2 records for #80
        _rk(4, 3, 81, "investigating", "investigate"),   # 1 record for #81
        _ev(5, "turn/completed", 40, turn=1, stop_reason="failed", duration_ms=30000),  # no credits
    ]
    _w(home / "crew-log/sessions/s8c-aa/log.jsonl", log)
    iso = lambda dt: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(T0 + dt))  # noqa: E731
    _w(home / "usage/tokens/today.jsonl", [
        {"_type": "tokens", "ts": iso(40), "slot": "crew-c8c", "credits": 12.0, "duration_ms": 30000},
    ])
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[80]["credits"] == pytest.approx(8.0)   # 2 of 3 records
    assert by[81]["credits"] == pytest.approx(4.0)   # 1 of 3
    assert m["kpis"]["credits"] == pytest.approx(12.0)  # nothing lost, nothing doubled
    assert by[80]["wasted_credits"] == pytest.approx(8.0) and by[81]["wasted_credits"] == pytest.approx(4.0)


def test_a_polling_only_issue_gets_a_row_and_its_runs_in_the_drilldown(tmp_path):
    """#606 (review of !657): an issue only polled in the window (held and waiting, no work) still
    gets a row carrying its Polling, is not counted as worked, and its drill-down finds the polls."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "sp", "agent": "kirocrew", "slot": "crew-cp", "cwd": ""},
        _ev(1, "radar/recorded", 1, crew_id="cp", owner="team", repo="app", number=95,
            phase="awaiting-ci", pr_number=9),                  # hold established outside a turn
        _ev(2, "message/received", 100, turn=1, source="dashboard", text="[auto-nudge cycle 1]"),
        _ev(3, "turn/started", 100, turn=1),
        _ev(4, "turn/completed", 110, turn=1, duration_ms=10000, credits=3.0),
        _ev(5, "message/received", 200, turn=2, source="dashboard", text="[auto-nudge cycle 2]"),
        _ev(6, "turn/started", 200, turn=2),
        _ev(7, "turn/completed", 210, turn=2, duration_ms=10000, credits=2.0),
    ]
    _w(home / "crew-log/sessions/sp-aa/log.jsonl", log)
    got = collect.collect(home=home, days=1)
    m = metrics.build(got, usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"] if r["issue"] is not None}
    assert 95 in by and by[95]["credits"] == 0.0
    assert by[95]["polling_credits"] == pytest.approx(5.0) and by[95].get("polling_only") is True
    assert m["kpis"]["issues"] == 0  # polled, not worked this window
    poll = [a for a in got["attempts"] if a.get("polling_issue") == 95]
    assert poll and all(metrics.pick_attempt(a, issue="95") for a in poll)


def test_polling_stops_when_the_held_issue_closes(tmp_path):
    """#606 (review of !657): after a held issue closes, a later idle poll is not charged to it
    as Polling; it is reclassified `No issue held`."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s9c", "agent": "kirocrew", "slot": "crew-c9c", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 90, "implementing", "implement"),
        _rk(3, 2, 90, "awaiting-ci", "implement", pr_number=9),
        _ev(4, "turn/completed", 20, turn=1, duration_ms=20000, credits=10.0),
        _ev(5, "message/received", 100, turn=2, source="dashboard", text="[auto-nudge cycle 2]"),
        _ev(6, "turn/started", 100, turn=2),
        _rk(7, 101, 90, None, "ci"),                     # poll before close
        _ev(8, "turn/completed", 110, turn=2, duration_ms=10000, credits=3.0),
        _ev(9, "message/received", 300, turn=3, source="dashboard", text="[auto-nudge cycle 3]"),
        _ev(10, "turn/started", 300, turn=3),
        _rk(11, 301, 90, None, "ci"),                    # poll after close
        _ev(12, "turn/completed", 310, turn=3, duration_ms=10000, credits=4.0),
    ]
    _w(home / "crew-log/sessions/s9c-aa/log.jsonl", log)
    forge = {"issues": {"90": {"state": "closed", "closed": T0 + 200, "created": T0, "lead_ms": 200000}},
             "mrs": {}, "attempts": []}
    m = metrics.build(collect.collect(home=home, days=1), forge, usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"] if r["issue"] is not None}
    assert by[90]["polling_credits"] == pytest.approx(3.0)   # only the pre-close poll
    waits = {r["wait"]: r["credits"] for r in m["idle"]}
    assert waits.get("Waiting for CI") == pytest.approx(3.0)
    assert waits.get("No issue held") == pytest.approx(4.0)  # the post-close poll


def test_a_waiting_span_ends_at_the_issue_close_not_now(tmp_path):
    """#606: when the radar dropped a merged/closed item without a terminal record, its last
    waiting span must end at the issue's close time, not run on to now (the #471 case)."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s6", "agent": "kirocrew", "slot": "crew-c6", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 50, "awaiting-merge", "implement", pr_number=5),
        _ev(3, "turn/completed", 10, turn=1, duration_ms=10000, credits=4.0),
    ]
    _w(home / "crew-log/sessions/s6-aa/log.jsonl", log)
    got = collect.collect(home=home, days=1)
    # the forge says the issue closed 110 s after the window start; the span must stop there,
    # not run to `now` (one hour on), which was the 111 h-against-16 h-lead bug.
    forge = {"issues": {"50": {"state": "closed", "closed": T0 + 110, "created": T0, "lead_ms": 110_000}},
             "mrs": {}, "attempts": []}
    m = metrics.build(got, forge, usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[50]["waiting_ms"] is not None
    assert 100_000 <= by[50]["waiting_ms"] <= 110_000  # ~109 s, not ~3600 s to now


def test_an_idle_poll_while_holding_a_waiting_item_is_patrol_not_the_issue(tmp_path):
    """#606 case 1: a timer wake of a crew that holds an awaiting-ci item and changes nothing --
    a bare status poll, or no record at all -- is idle (Patrol, sub-labelled by the waiting),
    not charged to that issue."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s5", "agent": "kirocrew", "slot": "crew-c5", "cwd": ""},
        # turn 1: the crew drives the issue to awaiting-ci (real work)
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 60, "implementing", "implement"),
        _rk(3, 2, 60, "awaiting-ci", "implement", pr_number=6),
        _ev(4, "turn/completed", 20, turn=1, duration_ms=20000, credits=10.0),
        # turn 2: a timer wake; only a status progress line, no phase change
        _ev(5, "message/received", 100, turn=2, source="dashboard", text="[auto-nudge cycle 5]"),
        _ev(6, "turn/started", 100, turn=2),
        _rk(7, 101, 60, None, "ci"),  # "still waiting on CI": a poll, not a phase change
        _ev(8, "turn/completed", 110, turn=2, duration_ms=10000, credits=3.0),
        # turn 3: a timer wake that records nothing at all
        _ev(9, "message/received", 200, turn=3, source="dashboard", text="[auto-nudge cycle 6]"),
        _ev(10, "turn/started", 200, turn=3),
        _ev(11, "turn/completed", 205, turn=3, duration_ms=5000, credits=2.0),
    ]
    _w(home / "crew-log/sessions/s5-aa/log.jsonl", log)
    got = collect.collect(home=home, days=1)
    attempts = got["attempts"]
    m = metrics.build(got, usd_per_credit=0.02, window_days=1)
    by = {r["issue"] if r["issue"] is not None else r["label"]: r for r in m["issues"]}
    assert by[60]["credits"] == 10.0            # only the working turn, not the two polls
    idle = [a for a in attempts if a["stage"] == "Patrol"]
    assert {a["idle_wait"] for a in idle} == {"Waiting for CI"}
    assert all(a["polling_issue"] == 60 for a in idle)
    assert sum(a["credits"] for a in idle) == 5.0
    # the idle tile sub-rows and the issue's Polling column (apart from its work cost)
    assert m["idle"] == [{"wait": "Waiting for CI", "turns": 2, "credits": 5.0, "usd": pytest.approx(0.1)}]
    assert by[60]["polling_credits"] == 5.0 and by[60]["polling_usd"] == pytest.approx(0.1)


def test_chat_text_and_ledger_tags(tmp_path):
    home = make_home(tmp_path)
    got = collect.collect(home=home, days=1)
    chat = [a for a in got["attempts"] if a["slot"] == "chat-1"]
    assert chat[0]["issue"] == 9 and chat[0]["attribution"] == "text"
    assert chat[1]["issue"] == 11 and chat[1]["stage"] == "Design" and chat[1]["attribution"] == "ledger"
    assert chat[1]["metered"] is False


def _rk(seq, dt, number, phase=None, kind="phase", **kw):
    return _ev(seq, "radar/recorded", dt, crew_id="c2", owner="team", repo="app",
               number=number, phase=phase, event="x", event_kind=kind, **kw)


def test_in_turn_records_split_and_patrol(tmp_path):
    """Shape of the real test stand log: a crew claims, implements and opens the MR
    inside ONE turn; one turn touches several issues; idle sweeps touch none."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s3", "agent": "kirocrew", "slot": "crew-c2", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 10, 3, "claimed", "claim"),
        _rk(3, 20, 3, "implementing", "implement"),
        _rk(4, 30, 3, "awaiting-ci", "implement", pr_number=4),
        _ev(5, "turn/completed", 40, turn=1, duration_ms=40000, credits=18.0),
        _ev(6, "turn/started", 50, turn=2),
        _rk(7, 51, 3, None, "review"),  # AI review asked for changes: not CI
        _ev(8, "turn/completed", 60, turn=2, duration_ms=10000, credits=6.0),
        _ev(9, "turn/started", 70, turn=3),
        _rk(10, 71, 2, "skipped", "skip"),
        _rk(11, 72, 5, "investigating", "investigate"),
        _rk(12, 73, 5, "skipped", "skip"),
        _rk(13, 74, 3, "resolved", "merge"),
        _ev(14, "turn/completed", 80, turn=3, duration_ms=10000, credits=8.0),
        _ev(15, "message/received", 90, turn=4, source="dashboard", text="[auto-nudge cycle 7]"),
        _ev(16, "turn/started", 90, turn=4),
        _ev(17, "radar/recorded", 91, crew_id="c2", event="Checked queue. Took nothing.", event_kind="sweep"),
        _ev(18, "turn/completed", 95, turn=4, duration_ms=5000, credits=6.0),
        _ev(19, "turn/started", 100, turn=5),
        _ev(20, "turn/completed", 105, turn=5, duration_ms=5000, credits=6.0),
    ]
    _w(home / "crew-log/sessions/s3-cc/log.jsonl", log)
    got = collect.collect(home=home, days=1)
    m = metrics.build(got, usd_per_credit=0.02, window_days=1)
    by = {r["issue"] if r["issue"] is not None else r["label"]: r for r in m["issues"]}
    # #606: turn 3 worked issues 2 and 5 (investigate/skip) and only marked issue 3 resolved.
    # Issue 3's record is bookkeeping -> a small fixed share; the worked two split the rest 1:2.
    assert by[3]["stages"]["Implement"] == 18.0 and by[3]["stages"]["Review fixes"] == 6.0
    assert by[3]["stages"]["Approval"] == pytest.approx(8 * 0.03)
    assert by[3]["mrs"] == [4]
    assert by[2]["stages"]["Investigate"] == pytest.approx(8 * 0.97 / 3)   # 1 of 3 worked records
    assert by[5]["stages"]["Investigate"] == pytest.approx(8 * 0.97 * 2 / 3)  # 2 of 3
    assert by["crew patrol"]["credits"] == 12.0
    assert m["kpis"]["patrol_usd"] == 0.24 and m["kpis"]["patrol_turns"] == 2
    assert m["kpis"]["credits"] == 18 + 6 + 8 + 12  # the split loses nothing
    assert [r["issue"] for r in m["issues"]][-1] is None


def test_bookkeeping_records_take_a_small_share_not_an_even_split(tmp_path):
    """#606 acceptance: a long turn that implemented one issue and only marked two others
    resolved gives the implemented issue at least 90% of the cost, not a third each."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s8", "agent": "kirocrew", "slot": "crew-c8", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 20, "implementing", "implement"),
        _rk(3, 2, 20, "awaiting-ci", "implement", pr_number=20),
        _rk(4, 3, 21, "resolved", "merge"),
        _rk(5, 4, 22, "resolved", "merge"),
        _ev(6, "turn/completed", 50, turn=1, duration_ms=5280000, credits=100.0),
    ]
    _w(home / "crew-log/sessions/s8-aa/log.jsonl", log)
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[20]["credits"] >= 90.0
    assert by[21]["credits"] + by[22]["credits"] <= 10.0
    assert m["kpis"]["credits"] == pytest.approx(100.0)  # the split loses nothing


def test_text_mention_in_a_crew_tags_only_its_own_turn(tmp_path):
    """A person tells the crew 'look at issue 9'; that turn is #9's, later sweeps are patrol."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s4", "agent": "kirocrew", "slot": "crew-c4", "cwd": ""},
        _ev(1, "message/received", 0, turn=1, source="dashboard", text="please look at issue 9"),
        _ev(2, "turn/started", 0, turn=1),
        _ev(3, "turn/completed", 10, turn=1, duration_ms=10000, credits=3.0),
        _ev(4, "message/received", 20, turn=2, source="dashboard", text="[auto-nudge cycle 2]"),
        _ev(5, "turn/started", 20, turn=2),
        _ev(6, "turn/completed", 25, turn=2, duration_ms=5000, credits=6.0),
    ]
    _w(home / "crew-log/sessions/s4-dd/log.jsonl", log)
    got = collect.collect(home=home, days=1)["attempts"]
    assert [(a["issue"], a["stage"], a["attribution"]) for a in got] == [
        (9, "", "text"), (None, "Patrol", "patrol")]


def test_idle_turns_are_split_by_what_started_them_and_stalled_wakes_are_counted(tmp_path):
    """#477: "Crew patrol, idle" says how many turns the timer started and how many a signal
    did, and the window counts the turns the stall check started (`#N stalled (...)`)."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s4", "agent": "kirocrew", "slot": "crew-c4", "cwd": "/w"},
        _ev(1, "message/received", 0, turn=1, source="dashboard", text="[auto-nudge cycle 9]\nbrief"),
        _ev(2, "turn/started", 0, turn=1),
        _ev(3, "turn/completed", 5, turn=1, duration_ms=5000, credits=2.0),
        _ev(4, "message/received", 10, turn=2, source="dashboard", text="[crew wake: #8 scope-label]"),
        _ev(5, "turn/started", 10, turn=2),
        _ev(6, "turn/completed", 15, turn=2, duration_ms=5000, credits=2.0),
        _ev(7, "message/received", 20, turn=3, source="dashboard",
            text="[crew wake: #9 stalled (implementing, no turn for 16 min); #3 ci-changed]"),
        _ev(8, "turn/started", 20, turn=3),
        _ev(9, "turn/completed", 25, turn=3, duration_ms=5000, credits=2.0),
        _ev(10, "message/received", 30, turn=4, source="dashboard", text="[auto-nudge cycle 10]"),
        _ev(11, "turn/started", 30, turn=4),
        _ev(12, "turn/completed", 35, turn=4, duration_ms=5000, credits=2.0),
    ]
    _w(home / "crew-log/sessions/s4-cc/log.jsonl", log)
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    k = m["kpis"]
    assert k["patrol_turns"] == 4
    assert (k["patrol_timer_turns"], k["patrol_signal_turns"]) == (2, 2)
    assert k["stalled_wakes"] == 1


def test_what_started_a_turn_is_read_from_its_first_line():
    assert collect.wake_of("[auto-nudge cycle 3]") == "timer"
    assert collect.wake_of("  [crew wake: #4 ci-changed]\n#5 stalled (x)") == "signal"
    assert collect.wake_of("[crew wake: #4 stalled (awaiting-ci, the forge changed at 06:05 UTC, no turn since)]") == "stalled"
    assert collect.wake_of("please look at #4") == ""


def test_547_a_chat_that_names_its_repository_carries_it_from_then_on(tmp_path):
    """#547: ``artifacts.repo`` in the chat's session ledger names the repository the chat works
    on: its runs after that record and its helpers started after it carry it; the runs before do
    not, a later name replaces it, and a value that is no binding id is ignored."""
    home = tmp_path / "crew"
    _w(home / "crew-log/sessions/s9-cc/log.jsonl", [
        {"type": "session", "version": 1, "id": "s9", "agent": "kirocrew", "slot": "chat-5", "cwd": "/w"},
        _ev(1, "turn/started", 1, turn=1, actor="user"),
        _ev(2, "turn/completed", 5, turn=1, stop_reason="end_turn", duration_ms=4000, model="m", credits=1.0),
        _ev(3, "ledger/recorded", 6, slot="chat-5", artifacts={"repo": "calc"}),
        _ev(4, "turn/started", 7, turn=2, actor="user"),
        _ev(5, "subagent/spawned", 8, agent_id="h1", turn=2),
        _ev(6, "turn/completed", 9, turn=2, stop_reason="end_turn", duration_ms=2000, model="m", credits=2.0),
        _ev(7, "ledger/recorded", 10, slot="chat-5", artifacts={"repo": "../../x"}),
        _ev(8, "ledger/recorded", 11, slot="chat-5", artifacts={"repo": "app"}),
        _ev(9, "turn/started", 12, turn=3, actor="user"),
        _ev(10, "turn/completed", 13, turn=3, stop_reason="end_turn", duration_ms=1000, model="m", credits=3.0),
    ])
    iso = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(T0 + 9))
    _w(home / "usage/tokens/today.jsonl", [{"_type": "tokens", "ts": iso, "slot": "subagent:h1", "credits": 0.5,
                                            "duration_ms": 500, "model": "m", "surface": "subagent"}])
    got = {a["credits"]: a["bound"] for a in collect.collect(home=home, days=1)["attempts"]}
    assert got == {1.0: "", 2.0: "calc", 0.5: "calc", 3.0: "app"}


def test_606_a_branch_linked_merge_does_not_cap_an_open_issues_polling(tmp_path):
    """#606 (review of !657): an MR linked to an issue only by its `issue-N` branch name (no
    `Closes #N`) that merges while the issue stays open must not end the issue's waiting -- only
    a real closing reference caps it, else later polling silently vanishes."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "sf1", "agent": "kirocrew", "slot": "crew-cf1", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 50, "awaiting-ci", "implement", pr_number=5),
        _ev(3, "turn/completed", 10, turn=1, duration_ms=10000, credits=10.0),
        _ev(4, "message/received", 100, turn=2, source="dashboard", text="[auto-nudge cycle 2]"),
        _ev(5, "turn/started", 100, turn=2),
        _rk(6, 101, 50, None, "ci"),  # idle poll after the MR merged, issue still open
        _ev(7, "turn/completed", 110, turn=2, duration_ms=10000, credits=4.0),
    ]
    _w(home / "crew-log/sessions/sf1-aa/log.jsonl", log)
    forge = {"issues": {"50": {"state": "opened", "created": T0}},
             "mrs": {"5": {"iid": 5, "issue": 50, "issues": [50], "closes": [], "merged": T0 + 50}},
             "attempts": []}
    m = metrics.build(collect.collect(home=home, days=1), forge, usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"] if r["issue"] is not None}
    assert by[50]["polling_credits"] == pytest.approx(4.0)  # not capped away by the branch-only merge
    waits = {r["wait"]: r["credits"] for r in m["idle"]}
    assert waits.get("Waiting for CI") == pytest.approx(4.0)


def test_606_a_closing_merge_still_caps_the_issue_polling(tmp_path):
    """The cap still fires for an MR that actually closes the issue (`Closes #N`): a poll after
    the merge is idle on nothing, reclassified `No issue held`."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "sf1b", "agent": "kirocrew", "slot": "crew-cf1b", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 50, "awaiting-merge", "implement", pr_number=5),
        _ev(3, "turn/completed", 10, turn=1, duration_ms=10000, credits=10.0),
        _ev(4, "message/received", 100, turn=2, source="dashboard", text="[auto-nudge cycle 2]"),
        _ev(5, "turn/started", 100, turn=2),
        _rk(6, 101, 50, None, "ci"),  # poll after the closing merge
        _ev(7, "turn/completed", 110, turn=2, duration_ms=10000, credits=4.0),
    ]
    _w(home / "crew-log/sessions/sf1b-aa/log.jsonl", log)
    forge = {"issues": {"50": {"state": "opened", "created": T0}},
             "mrs": {"5": {"iid": 5, "issue": 50, "issues": [50], "closes": [50], "merged": T0 + 50}},
             "attempts": []}
    m = metrics.build(collect.collect(home=home, days=1), forge, usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"] if r["issue"] is not None}
    assert by[50]["polling_credits"] == pytest.approx(0.0)   # the post-merge poll is capped away
    waits = {r["wait"]: r["credits"] for r in m["idle"]}
    assert waits.get("No issue held") == pytest.approx(4.0)


def test_606_a_dead_turn_recovers_credits_from_a_surface_prefixed_shard(tmp_path):
    """#606 (review of !657): a usage shard may record the crew slot with its surface prefix
    (`web:crew-x`) while the crew log records it bare (`crew-x`). The dead-turn recovery must
    normalize the two to the same key, so a creditless turn still recovers its usage-row credits."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "sf2", "agent": "kirocrew", "slot": "crew-cf2", "cwd": ""},
        _ev(1, "turn/started", 10, turn=1),
        _rk(2, 11, 30, "implementing", "implement"),
        _ev(3, "turn/completed", 70, turn=1, stop_reason="timeout", duration_ms=60000),  # no credits
    ]
    _w(home / "crew-log/sessions/sf2-aa/log.jsonl", log)
    iso = lambda dt: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(T0 + dt))  # noqa: E731
    _w(home / "usage/tokens/today.jsonl", [
        {"_type": "tokens", "ts": iso(70), "slot": "web:crew-cf2", "credits": 7.5, "duration_ms": 60000},
    ])
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[30]["credits"] == 7.5           # recovered despite the surface prefix on the shard slot
    assert by[30]["wasted_credits"] == 7.5
    assert m["kpis"]["unmetered_attempts"] == 0


def test_648_a_one_turn_fix_is_charged_to_implement_not_triage(tmp_path):
    """#648: a crew takes an issue and writes the change in one turn, recording (claimed, claim)
    then (awaiting-ci, implement) with no `implementing` phase. The `implement` kind decides the
    stage, so the turn is Implement, not Triage/Waiting for CI."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s648a", "agent": "kirocrew", "slot": "crew-c648a", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 30, "claimed", "claim"),
        _rk(3, 2, 30, "awaiting-ci", "implement", pr_number=30),
        _ev(4, "turn/completed", 40, turn=1, duration_ms=40000, credits=12.0),
    ]
    _w(home / "crew-log/sessions/s648a-aa/log.jsonl", log)
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[30]["stages"] == {"Implement": 12.0}   # the whole turn, not Triage or Waiting for CI


def test_648_an_investigate_and_ask_turn_is_charged_to_investigate(tmp_path):
    """#648: a turn that investigates and asks the reporter records (claimed, claim) then
    (awaiting-reply, investigate); the `investigate` kind decides the stage."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s648b", "agent": "kirocrew", "slot": "crew-c648b", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 31, "claimed", "claim"),
        _rk(3, 2, 31, "awaiting-reply", "investigate"),
        _ev(4, "turn/completed", 30, turn=1, duration_ms=30000, credits=9.0),
    ]
    _w(home / "crew-log/sessions/s648b-aa/log.jsonl", log)
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[31]["stages"] == {"Investigate": 9.0}


def test_648_a_claim_only_turn_stays_triage(tmp_path):
    """#648: a kind that names no work keeps its phase's stage -- a turn that only claims is
    still Triage."""
    home = tmp_path / "crew"
    log = [
        {"type": "session", "version": 1, "id": "s648c", "agent": "kirocrew", "slot": "crew-c648c", "cwd": ""},
        _ev(1, "turn/started", 0, turn=1),
        _rk(2, 1, 32, "claimed", "claim"),
        _ev(3, "turn/completed", 20, turn=1, duration_ms=20000, credits=5.0),
    ]
    _w(home / "crew-log/sessions/s648c-aa/log.jsonl", log)
    m = metrics.build(collect.collect(home=home, days=1), usd_per_credit=0.02, window_days=1)
    by = {r["issue"]: r for r in m["issues"]}
    assert by[32]["stages"] == {"Triage": 5.0}

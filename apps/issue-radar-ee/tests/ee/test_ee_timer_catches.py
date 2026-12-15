"""#446: ``tools/timer_catches.py`` counts the timer turns that moved an issue to another phase."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

import kirocrew_ee

TOOLS = Path(kirocrew_ee.__file__).resolve().parents[2] / "tools"


def _tool():
    if not (TOOLS / "timer_catches.py").is_file():
        pytest.skip("the app's tools/ folder is not next to this install")
    sys.path.insert(0, str(TOOLS))
    try:
        spec = importlib.util.spec_from_file_location("ee_timer_catches", TOOLS / "timer_catches.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        return mod
    finally:
        sys.path.remove(str(TOOLS))


T0 = 1_795_600_000_000  # ms


def _turn(n: int, t: int, text: str, writes: list[tuple[int, str]]) -> list[dict]:
    out = [{"type": "message/received", "time": t, "data": {"turn": n, "text": text}},
           {"type": "turn/started", "time": t + 1, "data": {"turn": n, "depth": 0}}]
    for i, (number, phase) in enumerate(writes):
        kind = "claim" if phase == "claimed" else "implement"
        out.append({"type": "radar/recorded", "time": t + 10 + i,
                    "data": {"crew_id": "c_1", "number": number, "phase": phase, "event_kind": kind}})
    out.append({"type": "turn/completed", "time": t + 100, "data": {"turn": n, "depth": 0, "stop_reason": "end_turn"}})
    return out


def _log() -> list[dict]:
    return [
        *_turn(1, T0, "[crew wake: #7 new-issue]\n...", [(7, "claimed"), (7, "implementing"), (7, "awaiting-ci")]),
        *_turn(2, T0 + 1000, "[auto-nudge cycle 3]\nbrief", []),  # nothing moved
        # a timer turn finds CI ended: the catch; its second move is the crew's own work
        *_turn(3, T0 + 2000, "[auto-nudge cycle 4]\nbrief", [(7, "addressing-review"), (7, "awaiting-ci")]),
        *_turn(4, T0 + 3000, "[crew wake: #7 ci-changed]", [(7, "awaiting-merge")]),  # a signal: no catch
        *_turn(5, T0 + 4000, "[auto-nudge cycle 5]", [(7, "awaiting-merge"), (8, "claimed")]),  # same phase, a claim
    ]


def test_a_timer_turn_that_moves_an_issue_is_one_catch():
    tc = _tool()
    r = tc.timer_catches("c_1", _log(), T0, T0 + 10_000)
    assert r["timer_turns"] == 3
    assert r["catches"] == 1 and r["by_from"] == {"awaiting-ci": 1}
    assert [(c["issue"], c["from"], c["to"]) for c in r["list"]] == [(7, "awaiting-ci", "addressing-review")]
    # turn 5's first write is not a claim (#7 again), so its claim of #8 is not listed
    assert r["claims"] == []


def test_a_timer_turn_that_begins_with_a_claim_is_listed():
    tc = _tool()
    log = [*_log(), *_turn(6, T0 + 5000, "[auto-nudge cycle 6]", [(9, "claimed"), (9, "investigating")])]
    r = tc.timer_catches("c_1", log, T0, T0 + 10_000)
    assert [c["issue"] for c in r["claims"]] == [9]


def test_the_window_is_respected_and_earlier_writes_give_the_phase():
    tc = _tool()
    r = tc.timer_catches("c_1", _log(), T0 + 2500, T0 + 10_000)
    assert r["catches"] == 0 and r["timer_turns"] == 1


def test_the_cli_reads_a_crew_log(tmp_path, capsys):
    tc = _tool()
    unit = tmp_path / "crew-log" / "sessions" / "u1"
    unit.mkdir(parents=True)
    lines = [json.dumps({"type": "session", "slot": "crew-c_1"}), *(json.dumps(e) for e in _log())]
    (unit / "log.jsonl").write_text("\n".join(lines) + "\n")
    assert tc._iso(T0) == "2026-11-25T09:46:40Z"
    assert tc.main(["--home", str(tmp_path), "--hours", "1", "--until", "2026-11-25T10:00:00Z", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["crew"] == "c_1" and rows[0]["timer_turns"] == 3 and rows[0]["catches"] == 1

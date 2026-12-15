"""Idle stops of a crew (#148): apps/issue-radar-ee/tools/idle_stops.py."""
from __future__ import annotations

import importlib.util
import json
import os
import re

from harness import ROOT

_spec = importlib.util.spec_from_file_location("idle_stops", os.path.join(ROOT, "apps", "issue-radar-ee", "tools",
                                                                          "idle_stops.py"))
ist = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ist)

BRIEF = os.path.join(ROOT, "apps", "issue-radar-ee", "src", "kirocrew_ee", "issue_radar", "backend", "crew_brief.md")
T0 = 1_800_000_000_000
MIN = 60_000


def _unit(home, name, slot, entries):
    d = home / "crew-log" / "sessions" / name
    d.mkdir(parents=True)
    lines = [{"type": "session", "id": name, "slot": slot}]
    lines += [{"type": t, "seq": i + 1, "time": at, "data": data} for i, (t, at, data) in enumerate(entries)]
    (d / "log.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))


def _turn(n, start, end, reason="end_turn"):
    return [("turn/started", start, {"turn": n, "depth": 0}),
            ("turn/completed", end, {"turn": n, "depth": 0, "stop_reason": reason, "duration_ms": end - start})]


def _phase(at, number, phase, crew="c_1"):
    return ("radar/recorded", at, {"crew_id": crew, "number": number, "phase": phase})


def test_acting_is_the_list_in_the_brief_rule():
    brief = open(BRIEF, encoding="utf-8").read()
    start = brief.index("**When a turn may end.**")
    rule = brief[start:brief.index("\n\n", start)]
    acting = rule[:rule.index("End the turn only")]
    assert set(re.findall(r"`([a-z-]+)`", acting)) == ist.ACTING


def test_a_stop_counts_only_when_the_crew_ended_the_turn_with_an_item_acting(tmp_path):
    log = [("message/received", T0, {"text": "[auto-nudge cycle 1]\n---\n[crew turn] Factory · o/r · id c_1"})]
    log += [_phase(T0 - 60 * MIN, 7, "implementing")]  # before the window: still folded
    log += _turn(1, T0, T0 + 2 * MIN)  # idle stop, waits 3 min
    log += _turn(2, T0 + 5 * MIN, T0 + 6 * MIN, reason="cancelled")  # cut: not counted
    log += _turn(3, T0 + 7 * MIN, T0 + 8 * MIN)  # idle stop, waits 2 min
    log += [_phase(T0 + 11 * MIN, 7, "awaiting-ci"), _phase(T0 + 11 * MIN, 9, "implementing", crew="c_other")]
    log += _turn(4, T0 + 10 * MIN, T0 + 12 * MIN)  # waiting on CI: a fine stop
    log += [_phase(T0 + 20 * MIN, 8, "claimed")]
    log += _turn(5, T0 + 19 * MIN, T0 + 21 * MIN)  # idle stop, waits to the window's end (9 min)
    log.sort(key=lambda e: e[1])
    _unit(tmp_path, "sess_a", "crew-c_1", log)
    _unit(tmp_path, "sess_b", "chat-1", _turn(1, T0, T0 + MIN))
    units = ist.crew_units(tmp_path)
    assert list(units) == ["c_1"]
    r = ist.idle_stops("c_1", ist.entries(units["c_1"]), T0 - MIN, T0 + 30 * MIN)
    assert (r["name"], r["turns_ended"], r["ended_by_crew"], r["idle_stops"]) == ("Factory", 5, 4, 3)
    assert [s["items"] for s in r["stops"]] == [{7: "implementing"}, {7: "implementing"}, {8: "claimed"}]
    assert [s["wait_s"] for s in r["stops"]] == [180, 120, 540]
    assert r["idle_wait_s"] == 840 and r["idle_share"] == round(840 / (31 * 60), 3)


def test_the_cli_prints_one_row_per_crew(tmp_path, capsys):
    _unit(tmp_path, "sess_a", "crew-c_1", [_phase(T0, 1, "investigating")] + _turn(1, T0, T0 + MIN))
    assert ist.main(["--home", str(tmp_path), "--until", "2027-01-15T09:00:00Z", "--hours", "2"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1].split() == ["c_1", "1", "1", "1", "59m", "49%"]
    assert out[2] == "window 2027-01-15T07:00:00Z .. 2027-01-15T09:00:00Z"

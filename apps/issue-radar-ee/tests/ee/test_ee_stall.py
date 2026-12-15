"""EE (#477): the stall check wakes a crew for a stalled item with no model call, so that
``crew_idle_secs`` can be one day. Two cases, each one wake per change: a working phase with
no turn for 15 minutes, and a forge change no signal read with no turn for 15 minutes after
it. An item that waits on a person with no change is never woken, and a change the crew made
itself starts no clock. The sweep runs each minute; these tests tick it the same way."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kirocrew_ee.issue_radar.backend import crew_stall as stall

T0 = 1_800_000_000.0
LATE = stall.STALL_AFTER_SECS


def _fp(**kw):
    base = {"issue_updated_at": "2026-11-27T06:00:00Z", "pr_updated_at": "2026-11-27T06:00:00Z",
            "checks": "success", "issue_comments": 3, "pr_comments": 2}
    base.update(kw)
    return {"fp": base}


class _Sweeps:
    """The sweep, once a minute: ``run(to)`` ticks from the last time to ``to`` and returns
    each wake found, as ``(time, number)``, committing it as started (or not)."""

    def __init__(self, items, fps=None, started=True):
        self.st: dict = {}
        self.items, self.fps, self.started = items, fps or {}, started
        self.running = {"c1": False}
        self.t = T0
        self.found: list[tuple[float, int]] = []
        stall.detect(self.st, self.items, self.running, self.fps, self.t)

    def run(self, to):
        out = []
        while self.t + 60 <= to:
            self.t += 60
            got = stall.detect(self.st, self.items, self.running, self.fps, self.t)
            stall.commit(self.st, got, {"c1": self.started}, self.t)
            out += [(self.t, n) for _k, n, _c in got.get("c1", [])]
            self.last = got
        return out


class TestWorkingPhase(unittest.TestCase):
    def test_a_working_phase_with_no_turn_for_15_minutes_wakes_once_then_every_15_minutes(self):
        s = _Sweeps([("c1", {"number": 7, "phase": "implementing"})])
        self.assertEqual(s.run(T0 + 2 * LATE + 120), [(T0 + LATE, 7), (T0 + 2 * LATE, 7)])
        cause = s.st["wakes"][0]["cause"]
        self.assertTrue(cause.startswith("implementing, no turn for 15 min"), cause)

    def test_a_turn_resets_the_clock(self):
        s = _Sweeps([("c1", {"number": 7, "phase": "addressing-review"})])
        s.run(T0 + LATE - 120)
        s.running["c1"] = True
        s.run(T0 + LATE - 60)
        s.running["c1"] = False
        self.assertEqual(s.run(T0 + 2 * LATE - 120), [])

    def test_a_wake_that_started_no_turn_is_found_again_and_not_counted(self):
        s = _Sweeps([("c1", {"number": 7, "phase": "claimed"})], started=False)
        got = s.run(T0 + LATE + 120)
        self.assertEqual(got, [(T0 + LATE, 7), (T0 + LATE + 60, 7), (T0 + LATE + 120, 7)])
        self.assertEqual(s.st["wakes"], [])

    def test_a_crew_seen_for_the_first_time_is_not_woken(self):
        st: dict = {}
        items = [("c1", {"number": 7, "phase": "investigating"})]
        self.assertEqual(stall.detect(st, items, {"c1": False}, {}, T0), {})

    def test_after_downtime_the_clock_starts_again(self):
        """A gateway that did not sweep for an hour does not wake every crew at its first sweep."""
        s = _Sweeps([("c1", {"number": 7, "phase": "implementing"})])
        s.run(T0 + 300)
        s.t = T0 + 3600  # an hour with no sweep; the next one, at +3660, starts the clock again
        self.assertEqual(s.run(T0 + 3660 + LATE - 60), [])
        self.assertEqual(s.run(T0 + 3660 + LATE), [(T0 + 3660 + LATE, 7)])


class TestWaitingPhase(unittest.TestCase):
    def test_a_change_no_signal_read_wakes_once_after_15_minutes(self):
        fps = {"c1:9": _fp()}
        s = _Sweeps([("c1", {"number": 9, "phase": "awaiting-ci"})], fps)
        s.run(T0 + 600)
        fps["c1:9"] = _fp(pr_updated_at="2026-11-27T06:30:00Z")
        self.assertEqual(s.run(T0 + 600 + 10 * LATE), [(T0 + 660 + LATE, 9)])
        self.assertIn("awaiting-ci, the forge changed at", s.st["wakes"][0]["cause"])
        fps["c1:9"] = _fp(pr_updated_at="2026-11-27T07:30:00Z", checks="failed")  # a new change
        self.assertEqual(len(s.run(s.t + LATE + 120)), 1)

    def test_a_turn_after_the_change_means_no_stall(self):
        fps = {"c1:9": _fp()}
        s = _Sweeps([("c1", {"number": 9, "phase": "awaiting-merge"})], fps)
        s.run(T0 + 600)
        fps["c1:9"] = _fp(issue_comments=4)
        s.run(T0 + 660)
        s.running["c1"] = True  # a signal's turn
        s.run(T0 + 720)
        s.running["c1"] = False
        self.assertEqual(s.run(T0 + 3 * LATE), [])

    def test_the_crews_own_change_starts_no_clock(self):
        """Review of 6fdf19f8: the crew comments or pushes in its turn, then waits."""
        fps = {"c1:9": _fp()}
        s = _Sweeps([("c1", {"number": 9, "phase": "implementing"})], fps)
        s.running["c1"] = True
        s.run(T0 + 600)
        fps["c1:9"] = _fp(issue_comments=4, pr_updated_at="x")  # its own comment and push
        s.run(T0 + 660)
        s.items[0] = ("c1", {"number": 9, "phase": "awaiting-reply"})
        s.running["c1"] = False
        self.assertEqual(s.run(T0 + 660 + 3 * LATE), [])
        # Written in its last minute and read only after the turn: still its own.
        s.running["c1"] = True
        s.run(s.t + 60)
        s.running["c1"] = False
        fps["c1:9"] = _fp(issue_comments=5, pr_updated_at="y")
        self.assertEqual(s.run(s.t + 3 * LATE), [])

    def test_an_item_waiting_on_a_person_with_no_change_is_not_woken(self):
        s = _Sweeps([("c1", {"number": 5, "phase": "awaiting-reply"})], {"c1:5": _fp()})
        self.assertEqual(s.run(T0 + 86400), [])

    def test_each_reading_counts_as_a_change(self):
        for field, value in (("issue_updated_at", "x"), ("pr_updated_at", "x"), ("checks", "failed"),
                             ("issue_comments", 9), ("pr_comments", 9)):
            fps = {"c1:9": _fp()}
            s = _Sweeps([("c1", {"number": 9, "phase": "awaiting-ci"})], fps)
            s.run(T0 + 600)
            fps["c1:9"] = _fp(**{field: value})
            self.assertEqual(len(s.run(T0 + 600 + 2 * LATE)), 1, field)


class TestQuietAndCount(unittest.TestCase):
    def test_selected_and_terminal_items_and_unknown_crews_wake_nobody(self):
        s = _Sweeps([("c1", {"number": 1, "phase": "selected"}), ("c1", {"number": 2, "phase": "resolved"}),
                     ("c2", {"number": 3, "phase": "implementing"})])
        self.assertEqual(s.run(T0 + 2 * LATE), [])

    def test_wakes_are_counted_per_crew_and_kept_across_a_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = _Sweeps([("c1", {"number": 7, "phase": "implementing"})])
            s.run(T0 + LATE)
            stall.write_stall("o", "r", s.st, root)
            counts = stall.counts("o", "r", root, now=T0 + LATE + 60)
            self.assertEqual(counts["c1"]["count"], 1)
            self.assertEqual(counts["c1"]["last"]["number"], 7)
            self.assertIn("no turn for 15 min", counts["c1"]["last"]["cause"])
            self.assertEqual(stall.counts("o", "r", root, now=T0 + LATE + 2 * 86400), {})

    def test_the_reason_names_the_issue_and_the_cause(self):
        self.assertEqual(stall.reasons({"c1": [("c1:7", 7, "implementing, no turn for 15 min")]}),
                         {"c1": ["#7 stalled (implementing, no turn for 15 min)"]})

    def test_an_unreadable_file_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = stall.stall_path("o", "r", root)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{not json")
            self.assertEqual(stall.read_stall("o", "r", root), {"crews": {}, "items": {}, "wakes": []})

    def test_the_last_sweep_time_is_kept_across_a_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            st: dict = {}
            stall.detect(st, [], {"c1": False}, {}, T0)
            stall.write_stall("o", "r", st, root)
            self.assertEqual(stall.read_stall("o", "r", root)["swept_at"], T0)


if __name__ == "__main__":
    unittest.main()

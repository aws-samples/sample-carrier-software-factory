"""EE (#477): the sweep wakes a stalled item's crew with ``#N stalled (<cause>)``, once, and
only through the wake every other signal takes: a paused crew is not woken, and a crew a
signal woke in the same sweep gets no second reason."""

from __future__ import annotations

import tempfile
import time as _time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _app,
    _app_is_on,
    _crew,
    _FakeSlot,
    _FakeState,
    _isolated_crew_log,
    _item,
    _private_sel_root_per_test,
)

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_stall, crew_store, provider

HOST = "gitlab.example"
KEY = provider.RepoKey(provider=provider.GITLAB, host=HOST, owner=OWNER, repo=REPO)
T0 = 1_800_000_000.0


class TestStallInTheSweep(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.issue = {"comments": 1, "state": "open", "updated_at": "2026-11-27T06:00:00Z"}
        self.state = _FakeState()

    async def _sweep(self, at: float, started: bool = True, human: dict | None = None):
        clock = SimpleNamespace(time=lambda: at, monotonic=_time.monotonic, strftime=_time.strftime,
                                gmtime=_time.gmtime)
        client = SimpleNamespace(get_issue_detail=lambda *a, **k: dict(self.issue))
        with (
            mock.patch.object(cr, "time", clock),
            mock.patch.object(provider, "client_for", return_value=client),
            mock.patch.object(cr.provider, "client_for", return_value=client),
            mock.patch.object(cr, "_read_or_refresh_deps", return_value=None),
            mock.patch.object(cr, "detect_human_answers", new=mock.AsyncMock(return_value=human or {})),
            mock.patch.object(cr, "detect_new_work", new=mock.AsyncMock(return_value=({}, {}))),
            mock.patch.object(cr, "wake_crew", new=mock.AsyncMock(return_value=started)) as wake,
        ):
            woken = await cr.sweep_repo(_app(self.state), KEY, self.root)
        return woken, wake

    async def _until(self, start: float, to: float, **kw):
        """A sweep each minute from ``start`` to ``to``: the wakes, as ``(time, woken, wake)``."""
        out, at = [], start
        while at <= to:
            woken, wake = await self._sweep(at, **kw)
            if woken:
                out.append((at, woken, wake))
            at += 60
        return out

    async def test_a_working_item_with_no_turn_wakes_its_crew_once(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="implementing")
        got = await self._until(T0, T0 + crew_stall.STALL_AFTER_SECS + 300)
        self.assertEqual([(t, w) for t, w, _ in got], [(T0 + crew_stall.STALL_AFTER_SECS, {crew["id"]: [crew_stall.SIGNAL]})])
        reason = got[0][2].await_args.args[4]
        self.assertTrue(reason.startswith("#477 stalled (implementing, no turn for 15 min"), reason)
        self.assertEqual(crew_stall.counts(OWNER, REPO, self.root, now=T0 + 2000)[crew["id"]]["count"], 1)

    async def test_a_change_no_signal_reads_wakes_the_crew_15_minutes_later(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="awaiting-reply")
        # awaiting-reply is read every 300 s: at T0, +300, +600, ... A change is someone else's
        # once a reading after the crew's last turn came before it (the crew is first seen at T0).
        self.assertEqual(await self._until(T0, T0 + 600), [])
        self.issue["updated_at"] = "2026-11-27T06:15:00Z"  # e.g. a label: no signal reads it
        got = await self._until(T0 + 660, T0 + 900 + crew_stall.STALL_AFTER_SECS + 300)
        self.assertEqual([t for t, _w, _ in got], [T0 + 900 + crew_stall.STALL_AFTER_SECS])
        self.assertEqual(got[0][1], {crew["id"]: [crew_stall.SIGNAL]})
        self.assertIn("awaiting-reply, the forge changed at", got[0][2].await_args.args[4])

    async def test_a_waiting_item_with_no_change_is_never_woken(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="awaiting-reply")
        self.assertEqual(await self._until(T0, T0 + 4 * 3600), [])

    async def test_a_paused_crew_is_not_woken(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="implementing")
        await self._sweep(T0)
        crew_store.update_crew(OWNER, REPO, crew["id"], {"enabled": False, "paused_reason": "test"}, self.root)
        self.assertEqual(await self._until(T0 + 60, T0 + 2 * crew_stall.STALL_AFTER_SECS), [])

    async def test_a_wake_that_starts_no_turn_is_tried_again(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="claimed")
        got = await self._until(T0, T0 + crew_stall.STALL_AFTER_SECS + 60, started=False)
        self.assertEqual([t for t, _w, _ in got], [T0 + crew_stall.STALL_AFTER_SECS, T0 + crew_stall.STALL_AFTER_SECS + 60])

    async def test_a_crew_another_signal_woke_gets_no_stall_reason(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="implementing")
        await self._until(T0, T0 + crew_stall.STALL_AFTER_SECS - 60)
        woken, wake = await self._sweep(T0 + crew_stall.STALL_AFTER_SECS, human={crew["id"]: [(9, "owner")]})
        self.assertEqual(woken, {crew["id"]: [cr.SIG_HUMAN_ANSWERED]})
        self.assertNotIn("stalled", wake.await_args.args[4])

    async def test_a_running_turn_holds_the_stall_wake(self):
        """Review of 469bd977: the slot lookup is what tells a running turn."""
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="implementing")
        slot = _FakeSlot(key=cr._slot_key(crew))
        slot.running = True
        self.state.slots[cr._slot_key(crew)] = slot
        self.assertEqual(await self._until(T0, T0 + 2 * crew_stall.STALL_AFTER_SECS), [])

    async def test_a_turn_a_wake_started_counts_even_when_no_sweep_saw_it_run(self):
        """Review of 469bd977: a turn shorter than a sweep is the wake's own record."""
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 477, phase="implementing")
        await self._until(T0, T0 + 600)
        woken, _ = await self._sweep(T0 + 660, human={crew["id"]: [(9, "owner")]})  # a short turn
        self.assertEqual(woken, {crew["id"]: [cr.SIG_HUMAN_ANSWERED]})
        got = await self._until(T0 + 720, T0 + 660 + crew_stall.STALL_AFTER_SECS)
        self.assertEqual([t for t, _w, _ in got], [T0 + 660 + crew_stall.STALL_AFTER_SECS])


if __name__ == "__main__":
    unittest.main()

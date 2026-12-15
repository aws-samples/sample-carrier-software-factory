"""EE (#654): a paused crew keeps the marks of its items, so the pass after Resume wakes it
for what changed while it was paused; Resume itself gives no turn, a working item held is
a reason until a wake starts a turn, and a crew with nothing changed and nothing held takes
no turn. The mark of a closed item and of a retired crew's item still goes."""

from __future__ import annotations

import tempfile
import time as _time
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _app,
    _app_is_on,
    _crew,
    _FakeState,
    _isolated_crew_log,
    _item,
    _private_sel_root_per_test,
    off_loop,
)

from kirocrew_ee.issue_radar.backend import crew_resume, crew_store, provider
from kirocrew_ee.issue_radar.backend import crew_runtime as cr

HOST = "gitlab.example"
KEY = provider.RepoKey(provider=provider.GITLAB, host=HOST, owner=OWNER, repo=REPO)
T0 = 1_800_000_000.0


class TestPauseKeepsMarks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.state = _FakeState()
        #: issue number -> what the code host shows for it (the fingerprint the sweep reads).
        self.forge: dict[int, dict[str, Any]] = {}

    def _fp(self, _key, item, _enriched, _prev, _deps=None):
        return {"phase": item.get("phase") or "", **self.forge.get(int(item["number"]), {})}

    async def _sweep(self, at: float, started: bool = True):
        clock = SimpleNamespace(time=lambda: at, monotonic=_time.monotonic, strftime=_time.strftime,
                                gmtime=_time.gmtime)
        with (
            mock.patch.object(cr, "time", clock),
            mock.patch.object(cr, "fingerprint_item", side_effect=self._fp),
            mock.patch.object(cr, "_enrich", new=mock.AsyncMock(return_value={})),
            mock.patch.object(cr, "_read_or_refresh_deps", return_value=None),
            mock.patch.object(cr, "detect_human_answers", new=mock.AsyncMock(return_value={})),
            mock.patch.object(cr, "detect_new_work", new=mock.AsyncMock(return_value=({}, {}))),
            mock.patch.object(cr, "wake_crew", new=mock.AsyncMock(return_value=started)) as wake,
        ):
            woken = await cr.sweep_repo(_app(self.state), KEY, self.root)
        return woken, wake

    def _marks(self) -> dict[str, Any]:
        return cr.read_signals(OWNER, REPO, self.root)

    def _pause(self, crew: dict[str, Any]) -> None:
        off_loop(crew_store.set_crew_paused, OWNER, REPO, crew["id"], True, "hold", self.root)
        off_loop(crew_resume.drop, OWNER, REPO, crew["id"], self.root)

    def _resume(self, crew: dict[str, Any]) -> None:
        """What ``POST /crew/pause`` with ``paused: false`` does (its own test is in
        ``test_ee_crew_resume_wakes.py``)."""
        off_loop(crew_store.set_crew_paused, OWNER, REPO, crew["id"], False, "", self.root)
        items = off_loop(crew_store.list_work_items, OWNER, REPO, crew["id"], self.root, open_only=True)
        off_loop(crew_resume.mark_crew, OWNER, REPO, crew["id"], items, self.root)

    async def test_a_paused_crew_keeps_its_marks_and_resume_wakes_it_for_what_changed(self):
        other = _crew(self.root, "Lyra", unattended=True)
        paused = _crew(self.root, "Andromeda", unattended=True)
        _item(self.root, other["id"], 11, phase="awaiting-ci", pr_number=21)
        _item(self.root, paused["id"], 10, phase="awaiting-ci", pr_number=20)
        self.forge[10] = {"checks": "running", "pr_comments": 1, "pr_comment_by_other": False}
        self.forge[11] = {"checks": "running", "pr_comments": 0}
        self.assertEqual((await self._sweep(T0))[0], {})  # first sight seeds the marks
        seeded = self._marks()[cr._item_key(paused["id"], 10)]["fp"]

        self._pause(paused)
        # While it is paused its merge request gets a comment and its pipeline ends.
        self.forge[10] = {"checks": "success", "pr_comments": 2, "pr_comment_by_other": True}
        for at in (T0 + 120, T0 + 240, T0 + 360):
            woken, _ = await self._sweep(at)
            self.assertEqual(woken, {})
            self.assertEqual(self._marks()[cr._item_key(paused["id"], 10)]["fp"], seeded)

        self._resume(paused)
        woken, wake = await self._sweep(T0 + 480)
        self.assertEqual(woken, {paused["id"]: [cr.SIG_CI, cr.SIG_PR_COMMENT]})
        self.assertEqual(wake.await_count, 1)
        self.assertEqual(wake.await_args.args[4], "#10 ci-changed, pr-comment")
        # It holds nothing in a working phase: no resume mark, no other reason.
        self.assertEqual(crew_resume.read_pending(OWNER, REPO, self.root), {})

    async def test_a_resumed_crew_holding_working_item_is_woken_until_a_turn_starts(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], 5, phase="implementing")
        self.forge[5] = {"issue_comments": 1}
        await self._sweep(T0)
        self._pause(crew)
        await self._sweep(T0 + 60)
        self._resume(crew)

        reason = "#5: you hold it in implementing; you were resumed"
        for at in (T0 + 120, T0 + 180):
            _, wake = await self._sweep(at, started=False)  # mid-turn, or no session
            self.assertEqual(wake.await_count, 1)
            self.assertEqual(wake.await_args.args[3]["id"], crew["id"])
            self.assertEqual(wake.await_args.args[4], reason)
        _, wake = await self._sweep(T0 + 240, started=True)
        self.assertEqual(wake.await_args.args[4], reason)
        self.assertEqual(crew_resume.read_pending(OWNER, REPO, self.root), {})
        # The turn started: the next pass has no reason left for it.
        woken, wake = await self._sweep(T0 + 300)
        self.assertEqual(woken, {})
        wake.assert_not_called()

    async def test_resumed_with_nothing_changed_and_nothing_held_takes_no_turn(self):
        idle = _crew(self.root, "Lyra", unattended=True)
        waiting = _crew(self.root, "Andromeda", unattended=True)
        _item(self.root, waiting["id"], 10, phase="awaiting-ci", pr_number=20)
        self.forge[10] = {"checks": "running", "pr_comments": 0}
        await self._sweep(T0)
        for c in (idle, waiting):
            self._pause(c)
        await self._sweep(T0 + 120)
        for c in (idle, waiting):
            self._resume(c)
        woken, wake = await self._sweep(T0 + 240)
        self.assertEqual(woken, {})
        wake.assert_not_called()
        self.assertEqual(crew_resume.read_pending(OWNER, REPO, self.root), {})

    async def test_a_closed_item_and_a_retired_crews_item_lose_their_marks(self):
        live = _crew(self.root, "Lyra", unattended=True)
        gone = _crew(self.root, "Andromeda", unattended=True)
        _item(self.root, live["id"], 11, phase="awaiting-ci", pr_number=21)
        _item(self.root, live["id"], 12, phase="awaiting-ci", pr_number=22)
        _item(self.root, gone["id"], 10, phase="awaiting-ci", pr_number=20)
        for n in (10, 11, 12):
            self.forge[n] = {"checks": "running"}
        await self._sweep(T0)
        self.assertEqual(
            set(self._marks()),
            {cr._item_key(live["id"], 11), cr._item_key(live["id"], 12), cr._item_key(gone["id"], 10)},
        )
        _item(self.root, live["id"], 12, phase="resolved", outcome="merged")
        off_loop(crew_store.retire_crew, OWNER, REPO, gone["id"], self.root)
        await self._sweep(T0 + 120)
        self.assertEqual(set(self._marks()), {cr._item_key(live["id"], 11)})

    async def test_a_resume_during_a_pass_is_not_lost(self):
        """Review of 050174f5: the pass settles only the marks it read; a Resume of another
        crew written while the pass woke the first one stays in the file."""
        first = _crew(self.root, "Lyra", unattended=True)
        second = _crew(self.root, "Andromeda", unattended=True)
        _item(self.root, first["id"], 5, phase="implementing")
        _item(self.root, second["id"], 6, phase="claimed")
        self.forge[5] = self.forge[6] = {"issue_comments": 1}
        await self._sweep(T0)
        self._resume(first)

        async def wake(_state, _owner, _repo, crew, _why, *_rest):
            if crew["id"] == first["id"]:
                self._resume(second)  # a person clicks Resume on another crew mid-pass
            return True

        with mock.patch.object(cr, "time", SimpleNamespace(time=lambda: T0 + 60, monotonic=_time.monotonic,
                                                           strftime=_time.strftime, gmtime=_time.gmtime)), \
                mock.patch.object(cr, "fingerprint_item", side_effect=self._fp), \
                mock.patch.object(cr, "_enrich", new=mock.AsyncMock(return_value={})), \
                mock.patch.object(cr, "_read_or_refresh_deps", return_value=None), \
                mock.patch.object(cr, "detect_human_answers", new=mock.AsyncMock(return_value={})), \
                mock.patch.object(cr, "detect_new_work", new=mock.AsyncMock(return_value=({}, {}))), \
                mock.patch.object(cr, "wake_crew", side_effect=wake):
            await cr.sweep_repo(_app(self.state), KEY, self.root)
        self.assertEqual(
            crew_resume.read_pending(OWNER, REPO, self.root),
            {second["id"]: {"number": 6, "phase": "claimed", "by": "crew"}},
        )


class TestSettle(unittest.TestCase):
    """``crew_resume.settle``: a pass changes only the marks still as it read them."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _pending(self):
        return crew_resume.read_pending(OWNER, REPO, self.root)

    def test_a_mark_written_since_the_read_stays(self):
        a = {"number": 1, "phase": "implementing"}
        crew_resume.write_pending(OWNER, REPO, {"a": a}, self.root)
        seen = self._pending()
        crew_resume.mark_crew(OWNER, REPO, "b", [{"number": 2, "phase": "claimed"}], self.root)
        crew_resume.mark_crew(OWNER, REPO, "a", [{"number": 3, "phase": "claimed"}], self.root)
        crew_resume.settle(OWNER, REPO, seen, {}, self.root)  # the pass woke a and started a turn
        self.assertEqual(self._pending(), {
            "a": {"number": 3, "phase": "claimed", "by": "crew"},
            "b": {"number": 2, "phase": "claimed", "by": "crew"},
        })

    def test_a_pause_during_the_pass_is_not_undone(self):
        a = {"number": 1, "phase": "implementing"}
        crew_resume.write_pending(OWNER, REPO, {"a": a}, self.root)
        seen = self._pending()
        crew_resume.drop(OWNER, REPO, "a", self.root)
        crew_resume.settle(OWNER, REPO, seen, {"a": a}, self.root)  # the wake started no turn
        self.assertEqual(self._pending(), {})

    def test_an_unchanged_mark_is_settled(self):
        a = {"number": 1, "phase": "implementing"}
        crew_resume.write_pending(OWNER, REPO, {"a": a, "b": a}, self.root)
        seen = self._pending()
        crew_resume.settle(OWNER, REPO, seen, {"b": a, "c": a}, self.root)
        self.assertEqual(self._pending(), {"b": a, "c": a})


if __name__ == "__main__":
    unittest.main()

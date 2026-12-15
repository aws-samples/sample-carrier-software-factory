"""EE (U5): the repository setting ``crew_idle_secs`` is kept by the crew store and
times the crews' fallback loop. The re-fork onto the upstream app dropped it, so
the settings page and ``ee-config`` wrote a value nothing read (E0, #43)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _crew,
    _FakeLoop,
    _FakeNudge,
    _FakeState,
    _isolated_crew_log,
    _private_sel_root_per_test,
)
from off_loop_helpers import off_loop

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_store as cs


class TestCrewIdleSecs(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_the_default_is_once_a_day(self):
        # #611: also for a repository connected before #477, which has no settings file.
        self.assertEqual(cs.read_settings(OWNER, REPO, self.root)["crew_idle_secs"], 86400)
        self.assertEqual(cr.DEFAULT_IDLE_SECS, 86400)

    def test_it_is_kept_and_clamped_on_write(self):
        cases = ((900, 900), (0, 15), (-5, 15), (5, 15), (10**9, 86400), ("x", 300), (True, 300), (None, 300),
                 (float("inf"), 300))
        for raw, expected in cases:
            with self.subTest(raw=raw):
                cs.write_settings(OWNER, REPO, {"crew_idle_secs": 300}, self.root)
                cs.write_settings(OWNER, REPO, {"crew_idle_secs": raw}, self.root)
                self.assertEqual(cs.read_settings(OWNER, REPO, self.root)["crew_idle_secs"], expected)

    def test_a_hand_edited_file_is_clamped_on_read(self):
        cs.write_settings(OWNER, REPO, {"crew_idle_secs": 600}, self.root)
        path = cs.settings_path(OWNER, REPO, self.root)
        path.write_text(path.read_text().replace("600", "1"))
        self.assertEqual(cs.read_settings(OWNER, REPO, self.root)["crew_idle_secs"], 15)

    def test_another_setting_written_later_keeps_it(self):
        cs.write_settings(OWNER, REPO, {"crew_idle_secs": 1800}, self.root)
        cs.write_settings(OWNER, REPO, {"claim_ttl_hours": 24}, self.root)
        self.assertEqual(cs.read_settings(OWNER, REPO, self.root)["crew_idle_secs"], 1800)

    async def test_a_new_loop_is_armed_with_the_default_and_retimed_on_the_next_pass(self):
        """The arm path has no extra await (the close-versus-arm ordering depends on
        it); the setting reaches a new loop through the watchdog."""
        off_loop(cs.write_settings, OWNER, REPO, {"crew_idle_secs": 1800}, self.root)
        crew = _crew(self.root, unattended=True)
        svc = _FakeNudge()
        armed: list[int] = []
        plain_add = svc.add

        async def add(slot_key="", message="", **kw):
            armed.append(kw.get("idle_secs"))
            loop = await plain_add(slot_key, message, **kw)
            loop.idle_secs = kw.get("idle_secs")  # what the real service keeps
            return loop

        svc.add = add  # type: ignore[method-assign]
        state = _FakeState()
        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)  # no loop yet: launches
            self.assertEqual(armed, [cr.DEFAULT_IDLE_SECS])
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
        self.assertEqual([u for u in svc.updates if "idle_secs" in u[1]], [(svc.loops[0].id, {"idle_secs": 1800})])

    async def test_the_watchdog_retimes_a_loop_armed_before_the_setting_changed(self):
        crew = _crew(self.root, unattended=True)
        state = _FakeState()
        await cr.ensure_crew_session(state, OWNER, REPO, crew)
        loop = _FakeLoop("nl_0", cr._slot_key(crew))
        loop.idle_secs = 300  # type: ignore[attr-defined]
        svc = _FakeNudge([loop])
        def retimes():
            return [u for u in svc.updates if "idle_secs" in u[1]]

        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            # #611, "Done when" 1: a loop an older build armed at 300 s, in a repository with no
            # stored value, runs once a day after the first pass of the new build.
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
            self.assertEqual(retimes(), [("nl_0", {"idle_secs": 86400})])
            loop.idle_secs = 86400  # type: ignore[attr-defined]  # what the real service does
            svc.updates.clear()
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
            self.assertEqual(retimes(), [])  # the setting is what the loop runs on: no write
            off_loop(cs.write_settings, OWNER, REPO, {"crew_idle_secs": 600}, self.root)
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
            self.assertEqual(retimes(), [("nl_0", {"idle_secs": 600})])
            loop.idle_secs = 600  # type: ignore[attr-defined]  # what the real service does
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
            self.assertEqual(len(retimes()), 1)  # once, not on every pass

    async def test_a_failed_retime_does_not_stop_the_pass(self):
        crew = _crew(self.root, unattended=True)
        state = _FakeState()
        await cr.ensure_crew_session(state, OWNER, REPO, crew)
        loop = _FakeLoop("nl_0", cr._slot_key(crew))
        loop.idle_secs = 300  # type: ignore[attr-defined]
        svc = _FakeNudge([loop])
        plain_update = svc.update

        async def update(loop_id, **kw):
            if "idle_secs" in kw:
                raise OSError("disk full")
            await plain_update(loop_id, **kw)

        svc.update = update  # type: ignore[method-assign]
        off_loop(cs.write_settings, OWNER, REPO, {"crew_idle_secs": 600}, self.root)
        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)  # does not raise

    async def test_an_unreadable_store_falls_back_to_the_default(self):
        with mock.patch.object(cs, "read_settings", side_effect=OSError("gone")):
            self.assertEqual(await cr.crew_idle_secs(OWNER, REPO, self.root), 86400)

"""#51: after a gateway restart a crew that ran unattended runs unattended again from
its first turn, not after the watcher's first pass a poll interval later.

The core fires a loop that was overdue at the restart at once; its turn asked for its
first tool approval, nobody answered, and 180 s later the crew was declined and parked."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _app,
    _app_is_on,
    _crew,
    _effectively_trusted,
    _FakeSlot,
    _FakeState,
    _isolated_crew_log,
    _private_sel_root_per_test,
)

from kiro_crew import platform_compat
from kiro_crew.apps import teardown
from kiro_crew.safety_override import reset_singleton
from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import ee_gateway, watch


class _RestartedCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(platform_compat.rmtree_force, self._tmp.name)
        self.addCleanup(teardown.unregister_slot_close_hook, cr.APP_NAME)
        self.root = Path(self._tmp.name)
        reset_singleton()
        self.addCleanup(reset_singleton)

    async def _restarted(self, **spec):
        """A crew that ran trusted, then a restart: no grant, and the core's own slot."""
        crew = _crew(self.root, unattended=True, **spec)
        before = _FakeState()
        self.assertTrue(_effectively_trusted(await cr.ensure_crew_session(before, OWNER, REPO, crew)))
        reset_singleton()  # the process is gone: no grant in memory
        state = _FakeState()
        slot = _FakeSlot(cr._slot_key(crew))
        state.slots[slot.key] = slot  # the core restored the session from its transcript
        self.assertFalse(_effectively_trusted(slot))
        return crew, state, slot


class TestTheGrantIsBackBeforeTheFirstPass(_RestartedCase):
    async def test_an_unattended_crew_is_trusted_again_without_a_poll(self):
        crew, state, slot = await self._restarted()
        self.assertEqual(await cr.restore_trust_at_start(state, OWNER, REPO, [crew], self.root), 1)
        self.assertTrue(_effectively_trusted(slot))

    async def test_a_paused_or_attended_crew_gets_no_grant(self):
        crew, state, slot = await self._restarted()
        from kirocrew_ee.issue_radar.backend import crew_store as cs

        paused = cs.update_crew(OWNER, REPO, crew["id"], {"paused_reason": "operator paused"}, self.root)
        self.assertEqual(await cr.restore_trust_at_start(state, OWNER, REPO, [paused], self.root), 0)
        self.assertFalse(_effectively_trusted(slot))
        attended = cs.update_crew(OWNER, REPO, crew["id"], {"paused_reason": "", "unattended": False}, self.root)
        self.assertEqual(await cr.restore_trust_at_start(state, OWNER, REPO, [attended], self.root), 0)
        self.assertFalse(_effectively_trusted(slot))

    async def test_the_watcher_restores_the_grants_before_its_first_sleep(self):
        crew, state, slot = await self._restarted()
        entries = [{"owner": OWNER, "repo": REPO}]

        async def passthrough(_state, _key, crews):
            return crews

        with mock.patch.object(watch, "is_app_enabled", return_value=True), \
                mock.patch.object(watch.store, "list_connected_repos", return_value=entries), \
                mock.patch.object(watch.store, "provider_root", return_value=self.root), \
                mock.patch.object(ee_gateway, "on_sweep", passthrough):
            self.assertEqual(await watch._restore_crew_trust(_app(state)), 1)
        self.assertTrue(_effectively_trusted(slot))

    async def test_on_a_disabled_app_the_watcher_restores_nothing(self):
        crew, state, slot = await self._restarted()
        with mock.patch.object(watch, "is_app_enabled", return_value=False):
            self.assertEqual(await watch._restore_crew_trust(_app(state)), 0)
        self.assertFalse(_effectively_trusted(slot))


class _HeldNudge:
    """AutoNudgeService stubbed at the release: one loop held for an approval."""

    def __init__(self, slot_key: str, on_release=None) -> None:
        self.slot_key = slot_key
        self.held = True
        self.on_release = on_release
        self.released: list[str] = []

    async def release_approval_hold(self, slot_key: str, *, why: str) -> bool:
        if self.on_release is not None:
            self.on_release()
        if slot_key != self.slot_key or not self.held:
            return False
        self.held = False
        self.released.append(slot_key)
        return True


class TestResumeFromTheCrewPage(_RestartedCase):
    """#51: Resume gives the crew its grant back BEFORE the hold ends, or its next
    turn asks for the same approval and is parked again."""

    async def test_resume_restores_the_grant_then_ends_the_hold(self):
        crew, state, slot = await self._restarted()
        trusted_at_release: list[bool] = []
        svc = _HeldNudge(cr._slot_key(crew), lambda: trusted_at_release.append(_effectively_trusted(slot)))
        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            self.assertTrue(await cr.release_approval_hold(state, OWNER, REPO, crew, self.root))
            self.assertFalse(await cr.release_approval_hold(state, OWNER, REPO, crew, self.root))
        self.assertEqual(trusted_at_release[0], True)
        self.assertEqual(svc.released, [cr._slot_key(crew)])

    async def test_a_paused_crew_is_neither_trusted_nor_released(self):
        crew, state, slot = await self._restarted()
        from kirocrew_ee.issue_radar.backend import crew_store as cs

        paused = cs.update_crew(OWNER, REPO, crew["id"], {"paused_reason": "operator paused"}, self.root)
        svc = _HeldNudge(cr._slot_key(crew))
        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            self.assertFalse(await cr.release_approval_hold(state, OWNER, REPO, paused, self.root))
        self.assertFalse(_effectively_trusted(slot))
        self.assertEqual(svc.released, [])


class TestTheWatchLoopOrder(unittest.IsolatedAsyncioTestCase):
    async def test_the_grants_come_back_before_the_first_sleep(self):
        order: list[str] = []

        async def restore(_app):
            order.append("restore")
            return 0

        async def sleep(_secs):
            order.append("sleep")
            raise __import__("asyncio").CancelledError

        # The wait between passes is watch._wait_for_pass since #166 (Resume asks for a pass now).
        with mock.patch.object(watch, "_restore_crew_trust", restore), \
                mock.patch.object(watch, "_wait_for_pass", sleep), \
                mock.patch.object(watch.crew_runtime, "install_slot_close_hook", lambda *a, **k: None), \
                mock.patch.object(watch.crew_runtime, "install_app_disable_hook", lambda *a, **k: True):
            await watch._watch_loop(_app(_FakeState()))
        self.assertEqual(order, ["restore", "sleep"])

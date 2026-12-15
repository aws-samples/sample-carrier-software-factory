"""#252: after Stop and Resume every crew that had a wake loop has one again.

Driven against the REAL ``AutoNudgeService``, as ``TestAStoodDownLoopStaysDown`` in
``test_issue_radar_crew_runtime.py``: Stop deactivates the loop in the core's store,
and whether the next pass switches it back on, with a timer, is the interaction
between EE and the core that a fake recording calls cannot show.
"""

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _crew,
    _FakeState,
    _isolated_crew_log,
    _private_sel_root_per_test,
    _runtime_modules,
)

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_store as cs
from kirocrew_ee.issue_radar.backend import ee_gateway, ee_shim, ee_steps, ee_triage, provider, store, watch
from kiro_crew.safety_override import reset_singleton

WHO = "owner-1 via dashboard"


class TestResumeBringsTheLoopsBack(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        reset_singleton()
        self.addCleanup(reset_singleton)
        from kiro_crew.autonudge import AutoNudgeService

        self.svc = AutoNudgeService(base_dir=self.root / "autonudge")
        await self.svc.start()
        self.state = _FakeState()
        self.state._slots = self.state.slots
        self.crews = [_crew(self.root, name="Andromeda", unattended=True),
                      _crew(self.root, name="Bode", unattended=True)]
        self.key = provider.key_from_parts(OWNER, REPO, None, None)
        for target, attr, value in (
            (cr, "_autonudge_instance", lambda: self.svc),
            (ee_gateway, "_path", lambda: self.root / ee_gateway.FILE),
            (ee_gateway, "_cache", None),
            (ee_gateway, "_hard_task", None),
            (ee_triage, "store_path", lambda: self.root / "triage-crews.json"),
            (ee_shim, "_start_problem", None),
            (ee_steps, "_running", set()),
            (ee_steps, "_legacy", None),
            (watch, "_pass_event", None),
            (watch, "_resume_requested", False),
            (store, "list_connected_repos", lambda: [{"owner": OWNER, "repo": REPO}]),
            (store, "provider_root", lambda **_kw: self.root),
        ):
            patcher = mock.patch.object(target, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        # A running gateway: both crews launched by the watcher's pass, each with its loop.
        await self._pass()
        self.loop_ids = {c["id"]: self.svc.get_by_slot(f"crew-{c['id']}").id for c in self.crews}

    async def asyncTearDown(self):
        await asyncio.gather(*list(self.svc._inflight_adds), return_exceptions=True)
        tasks = list(self.svc._timers.values())
        if self.svc._reconciler is not None:
            tasks.append(self.svc._reconciler)
        self.svc.stop()
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(*list(self.svc._inflight_adds), return_exceptions=True)

    async def _pass(self) -> None:
        """The watcher's crew pass for the repository, as ``crew_runtime.sweep_repo``
        begins it: the gateway's stand-down, then the watchdog over the crews it keeps."""
        crews = [cs.read_crew(OWNER, REPO, c["id"], self.root) for c in self.crews]
        crews = await ee_gateway.on_sweep(self.state, self.key, crews)
        if crews:
            await cr.watchdog_cycle(self.state, OWNER, REPO, crews, self.root, self.key)

    def _running(self) -> dict[str, bool]:
        """crew id -> whether its loop is active with a timer armed (it gets turns)."""
        out = {}
        for c in self.crews:
            loop = self.svc.get_by_slot(f"crew-{c['id']}")
            out[c["id"]] = bool(loop is not None and loop.active and loop.id in self.svc._timers)
        return out

    async def test_stop_then_resume_every_crew_has_its_loop_again(self):
        self.assertEqual(set(self._running().values()), {True})
        await ee_gateway.stop(self.state, WHO)
        self.assertEqual(set(self._running().values()), {False})
        # A pass while stopped keeps them down.
        await self._pass()
        self.assertEqual(set(self._running().values()), {False})

        await ee_gateway.resume({"state": self.state}, WHO)
        await self._pass()

        self.assertEqual(self._running(), {c["id"]: True for c in self.crews})
        # The same loops, switched back on: not new ones.
        self.assertEqual({c["id"]: self.svc.get_by_slot(f"crew-{c['id']}").id for c in self.crews}, self.loop_ids)

    async def test_a_crew_paused_before_the_stop_stays_without_a_turn(self):
        paused = self.crews[1]
        cs.set_crew_paused(OWNER, REPO, paused["id"], True, "by hand", self.root)
        await self._pass()
        await ee_gateway.stop(self.state, WHO)
        await ee_gateway.resume({"state": self.state}, WHO)
        await self._pass()
        running = self._running()
        self.assertTrue(running[self.crews[0]["id"]])
        self.assertFalse(running[paused["id"]])

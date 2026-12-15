"""#172: the idle-timer nudge lists the crew's items as the ledger has them now, not as
it had them at the last wake.

An idle-timer fire sends the armed loop's stored message. Before #172 that text was
composed only at launch, at a wake, or on a record or settings edit, so a merge request
merged or an item resolved after the last wake still went out as open. The watchdog
pass now compares the ledger's part of it on every pass and recomposes when it moved.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any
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
    _unit_for,
)
from off_loop_helpers import off_loop

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_runtime_prompt as prompt
from kirocrew_ee.issue_radar.backend import crew_runtime_supervision as sup
from kirocrew_ee.issue_radar.backend import ee_triage
from kirocrew_ee.issue_radar.backend import crew_store as cs

SEEN = "2026-11-20T14:00:00+00:00"


class _StoringNudge(_FakeNudge):
    """The fake service, plus what the real one does with ``message=``: store it."""

    async def update(self, loop_id: str, **kw: Any) -> None:
        await super().update(loop_id, **kw)
        for lp in self.loops:
            if lp.id == loop_id and "message" in kw:
                lp.message = kw["message"]  # type: ignore[attr-defined]


class TestTheIdleNudgeIsFresh(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for name, value in (("PROCESS_STARTED_AT", "2026-11-01T00:00:00+00:00"), ("_off_books", {})):
            patcher = mock.patch.object(prompt, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(sup, "_composed_views", {}, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def _armed(self):
        crew = _crew(self.root, unattended=True)
        state = _FakeState()
        slot = await cr.ensure_crew_session(state, OWNER, REPO, crew)
        # The session holds the brief, so no composition carries it (#150).
        slot.messages[:] = [{"role": "user", "content": prompt.brief_text() + "\n\n---\n\n[crew turn] first",
                             "ts": SEEN}]
        loop = _FakeLoop("nl_0", cr._slot_key(crew))
        # The copy composed at the last wake, before any item below was written.
        loop.message = await prompt.compose_turn_prompt_async(slot, OWNER, REPO, crew, self.root)  # type: ignore[attr-defined]
        svc = _StoringNudge([loop])
        return crew, state, loop, svc

    def _write(self, crew, number, kind, **patch):
        off_loop(cs.commit_work_progress, OWNER, REPO, crew["id"], number, patch, kind, "test step",
                 root=self.root, session_id=_unit_for(crew["id"]))

    def _messages(self, svc):
        return [u[1]["message"] for u in svc.updates if "message" in u[1]]

    async def _pass(self, state, crew, svc):
        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)

    async def test_an_item_resolved_after_the_last_wake_leaves_the_next_idle_message(self):
        crew, state, loop, svc = await self._armed()
        self._write(crew, 5, "claim", phase="awaiting-ci", pr_number=7)
        await self._pass(state, crew, svc)
        self.assertIn("#5 awaiting-ci", loop.message)  # type: ignore[attr-defined]
        self._write(crew, 5, "merge", phase="resolved", outcome="merged")
        await self._pass(state, crew, svc)
        self.assertNotIn("#5 ", loop.message)  # type: ignore[attr-defined]
        self.assertIn("Open work items: none.", loop.message)  # type: ignore[attr-defined]

    async def test_a_new_phase_and_merge_request_after_the_last_wake_show_in_the_next_idle_message(self):
        crew, state, loop, svc = await self._armed()
        self._write(crew, 5, "claim", phase="implementing")
        await self._pass(state, crew, svc)
        self.assertIn("#5 implementing", loop.message)  # type: ignore[attr-defined]
        self._write(crew, 5, "ci", phase="awaiting-ci", pr_number=9)
        await self._pass(state, crew, svc)
        message = loop.message  # type: ignore[attr-defined]
        self.assertIn("#5 awaiting-ci", message)
        self.assertIn("9", message.split("#5 awaiting-ci", 1)[1].splitlines()[0])
        self.assertNotIn("#5 implementing", message)

    async def test_no_change_since_the_last_pass_keeps_the_stored_message_and_sends_no_brief(self):
        crew, state, loop, svc = await self._armed()
        self._write(crew, 5, "claim", phase="awaiting-ci", pr_number=7)
        await self._pass(state, crew, svc)
        await self._pass(state, crew, svc)
        await self._pass(state, crew, svc)
        sent = self._messages(svc)
        self.assertEqual(len(sent), 1)
        self.assertNotIn(prompt.BRIEF_SENTINEL, sent[0])

    async def test_an_unchanged_ledger_composes_nothing_so_a_triage_crew_reads_no_forge(self):
        crew, state, loop, svc = await self._armed()
        self._write(crew, 5, "claim", phase="awaiting-ci", pr_number=7)
        calls = []
        real = sup.compose_turn_prompt_async

        async def counting(*a, **kw):
            calls.append(1)
            return await real(*a, **kw)

        with mock.patch.object(sup, "compose_turn_prompt_async", counting):
            await self._pass(state, crew, svc)
            await self._pass(state, crew, svc)
            await self._pass(state, crew, svc)
            self.assertEqual(len(calls), 1)
            self._write(crew, 5, "merge", phase="resolved", outcome="merged")
            await self._pass(state, crew, svc)
            self.assertEqual(len(calls), 2)

    async def test_items_that_moved_and_came_back_between_two_passes_still_recompose(self):
        crew, state, loop, svc = await self._armed()
        self._write(crew, 5, "claim", phase="awaiting-ci", pr_number=7)
        await self._pass(state, crew, svc)
        a = loop.message  # type: ignore[attr-defined]
        # Between two passes: the item moves, a wake composes that text, the item moves back.
        self._write(crew, 5, "review", phase="addressing-review")
        loop.message = "[crew turn] composed by a wake while #5 was addressing-review"  # type: ignore[attr-defined]
        self._write(crew, 5, "ci", phase="awaiting-ci")
        await self._pass(state, crew, svc)
        self.assertEqual(loop.message, a)  # type: ignore[attr-defined]

    async def test_a_refresh_that_failed_is_tried_again_on_the_next_pass(self):
        crew, state, loop, svc = await self._armed()
        self._write(crew, 5, "claim", phase="awaiting-ci", pr_number=7)
        real = svc.update
        fails = [1]

        async def flaky(loop_id, **kw):
            if fails:
                fails.pop()
                raise OSError("the loop store was busy")
            await real(loop_id, **kw)

        with mock.patch.object(svc, "update", flaky):
            await self._pass(state, crew, svc)
            self.assertNotIn("#5 awaiting-ci", loop.message)  # type: ignore[attr-defined]
            await self._pass(state, crew, svc)
            self.assertIn("#5 awaiting-ci", loop.message)  # type: ignore[attr-defined]

    async def test_a_triage_prompt_not_read_this_time_is_read_again_on_the_next_pass(self):
        crew, state, loop, svc = await self._armed()
        self._write(crew, 5, "claim", phase="awaiting-ci", pr_number=7)
        reads = []

        def triage_prompt(*a, **kw):
            reads.append(1)
            return ee_triage.NOT_READ_NOW if len(reads) == 1 else "the triage prompt"

        with mock.patch.object(ee_triage, "extra_prompt", triage_prompt):
            await self._pass(state, crew, svc)
            self.assertIn(ee_triage.NOT_READ_NOW, loop.message)  # type: ignore[attr-defined]
            await self._pass(state, crew, svc)
            self.assertNotIn(ee_triage.NOT_READ_NOW, loop.message)  # type: ignore[attr-defined]
            self.assertIn("the triage prompt", loop.message)  # type: ignore[attr-defined]
            await self._pass(state, crew, svc)
            self.assertEqual(len(reads), 2)

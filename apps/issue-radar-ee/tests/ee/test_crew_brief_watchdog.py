"""#150: the watchdog keeps the armed loop's cached message carrying the brief
exactly while the session has lost it, and flags a crew working off the books."""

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

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_runtime_prompt as prompt

OLD, MID, NEW = "2026-11-16T06:34:00+00:00", "2026-11-17T10:45:00+00:00", "2026-11-19T22:12:00+00:00"


class TestTheWatchdogKeepsTheBrief(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for name, value in (("PROCESS_STARTED_AT", "2026-11-01T00:00:00+00:00"), ("_off_books", {})):
            patcher = mock.patch.object(prompt, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def _armed(self):
        crew = _crew(self.root, unattended=True)
        state = _FakeState()
        slot = await cr.ensure_crew_session(state, OWNER, REPO, crew)
        loop = _FakeLoop("nl_0", cr._slot_key(crew))
        loop.message = "[crew turn] cached nudge"  # type: ignore[attr-defined]
        svc = _FakeNudge([loop])
        return crew, state, slot, loop, svc

    def _messages(self, svc):
        return [u[1]["message"] for u in svc.updates if "message" in u[1]]

    async def test_a_brief_lost_to_a_compaction_goes_out_on_the_next_idle_turn_and_only_once(self):
        crew, state, slot, loop, svc = await self._armed()
        slot.messages[:] = [
            {"role": "user", "content": prompt.brief_text() + "\n\n---\n\n[crew turn] first", "ts": OLD},
            {"role": "assistant", "content": "🔄 Auto-compacted at 80%.", "ts": MID, "meta": {"kind": "compaction"}},
        ]
        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
            sent = self._messages(svc)
            self.assertEqual(len(sent), 1)
            self.assertIn(prompt.BRIEF_SENTINEL, sent[0])
            # The idle timer fires it: the brief is in the session again, so the
            # cached message drops it rather than sending 48 KB on every idle turn.
            loop.message = sent[0]  # type: ignore[attr-defined]
            slot.messages.append({"role": "user", "content": sent[0], "ts": NEW})
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
            sent = self._messages(svc)
            self.assertEqual(len(sent), 2)
            self.assertNotIn(prompt.BRIEF_SENTINEL, sent[1])
            loop.message = sent[1]  # type: ignore[attr-defined]
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
            self.assertEqual(len(self._messages(svc)), 2)

    async def test_three_working_turns_without_a_ledger_line_flag_the_crew_and_resend_the_brief(self):
        crew, state, slot, loop, svc = await self._armed()
        loop.message = "[crew turn] cached nudge"  # type: ignore[attr-defined]
        slot.messages[:] = [{"role": "user", "content": prompt.brief_text() + "\n\n---\n\n[crew turn] first",
                             "ts": OLD}]
        for minute in ("10", "20", "30"):
            ts = f"2026-11-19T22:{minute}:00+00:00"
            slot.messages += [{"role": "user", "content": "[crew turn] Superman", "ts": ts},
                              {"role": "tool", "content": "session_ledger_record", "ts": ts}]
        with mock.patch.object(cr, "_autonudge_instance", lambda: svc):
            await cr.watchdog_cycle(state, OWNER, REPO, [crew], self.root)
        self.assertTrue(prompt.off_the_books(cr._slot_key(crew)))
        sent = self._messages(svc)
        self.assertEqual(len(sent), 1)
        self.assertIn(prompt.BRIEF_SENTINEL, sent[0])

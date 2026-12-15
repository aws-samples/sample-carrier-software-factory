"""Issues plan N3: the crew that asked wakes after ``POST /needs-you/answer``.

The action's own forge writes (the comment, the label removal under the person's
login) are what the watcher's needs-human sweep then reads; nothing else tells it.
"""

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
    _FakeClient,
    _FakeState,
    _isolated_crew_log,
    _private_sel_root_per_test,
    _unit_for,
)
from off_loop_helpers import off_loop

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_store as cs
from kirocrew_ee.issue_radar.backend import ee_needs_you_actions as actions
from kirocrew_ee.issue_radar.backend import identity, provider, routes

from .test_issue_radar_crew_runtime_sweep import _NEEDS_HUMAN, _T0_MS, _iso

_KEY = provider.key_from_parts(OWNER, REPO)
LOGINS = {identity.OPERATOR: "maria.keller"}  # every other role is the app's own account


class _Forge(_FakeClient):
    """Issue 7 with the needs-human label; each write is stamped with who made it."""

    def __init__(self):
        super().__init__()
        self.labels = ["bug", _NEEDS_HUMAN]
        self.events: list[dict] = []
        self.comments: list[tuple[str, str]] = []
        self.at_ms = _T0_MS + 60_000

    def _login(self):
        return LOGINS.get(identity.current_role(), "ee-automation")

    def get_current_login(self, **_kw):
        return self._login()

    def get_issue_detail(self, owner, repo, number, **_kw):
        return {"number": number, "state": "open", "url": "", "labels": [{"name": n} for n in self.labels]}

    def add_issue_comment(self, owner, repo, number, body, **_kw):
        self.comments.append((self._login(), body))
        return {"id": 1, "url": "https://example.test/o/r/issues/7#c1"}

    def remove_issue_label(self, owner, repo, number, label, **_kw):
        self.labels.remove(label)
        self.events.append({"kind": "unlabeled", "actor": self._login(), "created_at": _iso(self.at_ms),
                            "label": {"name": label}})
        return [{"name": n} for n in self.labels]

    def list_issue_timeline(self, owner, repo, number, **_kw):
        return list(self.events)

    def list_open_issues_first_page(self, owner, repo, **_kw):
        return [{"number": 7, "state": "open", "labels": list(self.labels), "updated_at": _iso(self.at_ms)}]


class TestTheCrewWakesAfterAnAnswer(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = [_T0_MS]
        from kiro_crew.crew_log import store as crew_log_store

        for patch in (
            mock.patch.object(crew_log_store, "now_ms", side_effect=lambda: self.now[0]),
            mock.patch.object(routes, "_scope", return_value=self.root),
            mock.patch.object(routes, "_connected", return_value=True),
            mock.patch.object(routes, "_repo_can_write", return_value=True),
            mock.patch.object(actions, "_posted", {}),
            mock.patch.object(actions, "_tiered", {}),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.cid = _crew(self.root, unattended=True)["id"]
        # The crew asked a person and passed on the issue (the needs-human flow).
        off_loop(
            cs.commit_work_progress, OWNER, REPO, self.cid, 7, {"phase": "skipped"}, "skip",
            "asked which fix to take", skip_reason="two valid fixes; a maintainer has to pick",
            skip_scope="needs-decision", root=self.root, session_id=_unit_for(self.cid),
        )

    async def _sweep(self, forge):
        with (
            mock.patch.object(provider, "client_for", return_value=forge),
            mock.patch.object(cr, "wake_crew", new=mock.AsyncMock(return_value=True)) as wake,
        ):
            return await cr.sweep_repo(_app(_FakeState()), _KEY, self.root), wake

    async def test_send_answer_wakes_the_crew_that_asked(self):
        forge = _Forge()
        woken, _wake = await self._sweep(forge)
        self.assertEqual(woken, {})  # the label is on: nobody is woken

        self.now[0] = _T0_MS + 120_000
        with mock.patch.object(provider, "client_for", return_value=forge):
            out = off_loop(actions.answer, {"owner": OWNER, "repo": REPO, "number": 7,
                                            "body": "Take the second fix.", "release": True})
        self.assertTrue(out["released"])
        self.assertEqual(forge.comments, [("maria.keller", "Take the second fix.")])

        woken, wake = await self._sweep(forge)
        self.assertEqual(woken, {self.cid: [cr.SIG_HUMAN_ANSWERED]})
        self.assertEqual(wake.await_args.args[4], "#7 human-answered by @maria.keller")
        self.assertNotIn(7, {row["number"] for row in off_loop(cs.read_skips, OWNER, REPO, self.root).values()})

    async def test_ask_the_reporter_wakes_nobody(self):
        forge = _Forge()
        with mock.patch.object(provider, "client_for", return_value=forge):
            off_loop(actions.answer, {"owner": OWNER, "repo": REPO, "number": 7,
                                      "body": "Which version?", "release": False})
        woken, _wake = await self._sweep(forge)
        self.assertEqual(woken, {})

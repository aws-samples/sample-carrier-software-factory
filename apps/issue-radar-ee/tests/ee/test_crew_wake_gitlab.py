"""#446: on GitLab a crew is woken by the forge, not only by the idle timer.

Each test reads recorded GitLab answers through the real client (``gitlab_client`` with its
``_glab_api`` answered from the recording): the merge request's head pipeline wakes the crew
with ``ci-changed``, an approval in the merge request's own notes with ``review-verdict``, a
comment on an open merge request with ``pr-comment`` (the app's own comment wakes nobody), and
a signal that came while the crew was mid-turn is delivered on the next sweep.
"""

from __future__ import annotations

import copy
import unittest
from types import SimpleNamespace
from typing import Any
from unittest import mock

import pytest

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
)

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import gitlab_client as gl
from kirocrew_ee.issue_radar.backend import provider

HOST = "gitlab.example"
KEY = provider.RepoKey(provider=provider.GITLAB, host=HOST, owner=OWNER, repo=REPO)
MR = 7
ISSUE = 446
CREW_BOT = "project_1_bot_crew"
REVIEW_BOT = "project_1_bot_review"


def _mr(status: str | None, notes: int = 3, updated: str = "2026-11-25T20:00:00.000Z") -> dict[str, Any]:
    """``GET projects/:id/merge_requests/:iid`` as GitLab answers it (the fields read)."""
    return {
        "id": 9007, "iid": MR, "title": "Fix the wake", "state": "opened", "draft": True,
        "web_url": f"https://{HOST}/{OWNER}/{REPO}/-/merge_requests/{MR}",
        "author": {"username": CREW_BOT}, "source_branch": "crew/x/issue-446", "target_branch": "main",
        "sha": "a" * 40, "diff_refs": {"head_sha": "a" * 40}, "labels": [], "assignees": [], "reviewers": [],
        "created_at": "2026-11-25T19:00:00.000Z", "updated_at": updated, "merged_at": None, "closed_at": None,
        "description": f"Fixes #{ISSUE}", "changes_count": "4", "commits_count": 1,
        "user_notes_count": notes, "has_conflicts": False, "merge_status": "can_be_merged",
        "detailed_merge_status": "draft_status", "merge_when_pipeline_succeeds": False,
        "head_pipeline": None if status is None else {
            "id": 4263546, "iid": 4100, "sha": "a" * 40, "ref": f"refs/merge-requests/{MR}/head",
            "status": status, "source": "merge_request_event",
            "web_url": f"https://{HOST}/{OWNER}/{REPO}/-/pipelines/4263546",
        },
    }


def _note(nid: int, author: str, body: str, system: bool = False) -> dict[str, Any]:
    return {"id": nid, "type": None, "body": body, "author": {"username": author}, "system": system,
            "created_at": f"2026-11-25T20:{nid % 60:02d}:00.000Z", "noteable_type": "MergeRequest"}


def _discussions(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``GET .../merge_requests/:iid/discussions``: one discussion per note."""
    return [{"id": f"d{n['id']}", "individual_note": True, "notes": [n]} for n in notes]


class _Recording:
    """The GitLab API answers of one moment; every path asked is kept."""

    def __init__(self, mr: dict[str, Any], notes: list[dict[str, Any]], issue_comments: int = 1):
        self.mr, self.notes, self.asked, self.issue_comments = mr, notes, [], issue_comments

    def api(self, path: str, **kw: Any) -> Any:
        self.asked.append(path)
        base = f"projects/{gl.project_path(OWNER, REPO)}/merge_requests/{MR}"
        if path == base:
            return copy.deepcopy(self.mr)
        if path == f"{base}/discussions":
            return _discussions(copy.deepcopy(self.notes))
        if path.startswith(f"{base}/resource_"):
            return []
        # #661: get_pr_detail now reads the code host's own closing links (best-effort).
        if path == f"{base}/closes_issues":
            return []
        raise AssertionError(f"not recorded: {path}")


def _client(rec: _Recording) -> Any:
    """The real GitLab client for the merge request; the issue itself is not under test."""
    return SimpleNamespace(
        get_issue_detail=lambda *a, **k: {"comments": rec.issue_comments, "state": "open"},
        get_pr_detail=gl.get_pr_detail,
        list_pr_timeline=gl.list_pr_timeline,
        list_issue_timeline=mock.Mock(side_effect=AssertionError("an issue timeline was read for a merge request")),
        enrich_pulls_by_number=gl.enrich_pulls_by_number,
    )


def _fingerprint(monkeypatch, rec: _Recording, prev: dict[str, Any] | None, phase: str = "awaiting-ci") -> dict:
    monkeypatch.setattr(gl, "_glab_api", rec.api)
    item = {"number": ISSUE, "phase": phase, "pr_number": MR}
    with mock.patch.object(cr.provider, "client_for", return_value=_client(rec)):
        rows = gl.enrich_pulls_by_number(OWNER, REPO, [{"number": MR}], host=HOST)
        return cr.fingerprint_item(KEY, item, {r["number"]: r for r in rows}, prev, None)


def test_the_head_pipeline_wakes_the_crew_when_it_ends(monkeypatch):
    """Expected 1: running -> success, and running -> failed, is ``ci-changed``."""
    running = _fingerprint(monkeypatch, _Recording(_mr("running"), []), None)
    assert running["checks"] is not None
    for end in ("success", "failed"):
        done = _fingerprint(monkeypatch, _Recording(_mr(end), []), running)
        assert done["checks"] != running["checks"], end
        assert cr.SIG_CI in cr.detect_unblocks(running, done), end
    again = _fingerprint(monkeypatch, _Recording(_mr("running"), []), running)
    assert cr.SIG_CI not in cr.detect_unblocks(running, again)  # no change, no wake


def test_a_merge_request_without_a_pipeline_reads_unknown_and_wakes_nobody(monkeypatch):
    fp = _fingerprint(monkeypatch, _Recording(_mr(None), []), None)
    assert fp["checks"] is None
    assert cr.SIG_CI not in cr.detect_unblocks({**fp, "checks": "success"}, fp)


def test_an_approval_in_the_merge_requests_own_notes_is_review_verdict(monkeypatch):
    """Expected 2: read from the merge request's timeline, never the issue of that number."""
    before = _fingerprint(monkeypatch, _Recording(_mr("success"), [_note(1, CREW_BOT, "Answers")]), None)
    assert before["review_decision"] == ""
    rec = _Recording(_mr("success"), [_note(1, CREW_BOT, "Answers"),
                                      _note(2, "maintainer", "approved this merge request", system=True)])
    after = _fingerprint(monkeypatch, rec, before, phase="awaiting-merge")
    assert after["review_decision"] == "approved"
    assert cr.detect_unblocks(before, after) == [cr.SIG_REVIEW]
    assert not any("/issues/" in p for p in rec.asked), rec.asked
    rec = _Recording(_mr("success"), [*rec.notes, _note(3, "maintainer", "unapproved this merge request", system=True)])
    withdrawn = _fingerprint(monkeypatch, rec, after, phase="awaiting-merge")
    assert withdrawn["review_decision"] == ""


def test_gitlab_approval_notes_are_reviewed_events_in_the_timeline(monkeypatch):
    rec = _Recording(_mr("success"), [_note(2, "maintainer", "approved this merge request", system=True),
                                      _note(3, "maintainer", "unapproved this merge request", system=True)])
    monkeypatch.setattr(gl, "_glab_api", rec.api)
    events = [e for e in gl.list_pr_timeline(OWNER, REPO, MR, host=HOST) if e["kind"] == "reviewed"]
    assert [(e["actor"], e["review_state"]) for e in events] == [("maintainer", "approved"), ("maintainer", "dismissed")]


def test_a_review_comment_on_an_open_merge_request_wakes_and_the_apps_own_does_not(monkeypatch):
    """Expected 3: ``pr-comment``; the crew's own comment (any of the app's own accounts) is none."""
    notes = [_note(1, CREW_BOT, "Draft opened")]
    seen = _fingerprint(monkeypatch, _Recording(_mr("running", notes=1), notes), None)
    notes = [*notes, _note(2, REVIEW_BOT, "### AI review: BLOCK")]
    review = _fingerprint(monkeypatch, _Recording(_mr("running", notes=2), notes), seen)
    cr._mark_own_comments(review, f"{CREW_BOT}\nproject_1_bot_merger")
    assert cr.detect_unblocks(seen, review) == [cr.SIG_PR_COMMENT]
    notes = [*notes, _note(3, CREW_BOT, "Answers to round 1")]
    own = _fingerprint(monkeypatch, _Recording(_mr("running", notes=3), notes), review)
    cr._mark_own_comments(own, f"{CREW_BOT}\nproject_1_bot_merger")
    assert cr.SIG_PR_COMMENT not in cr.detect_unblocks(review, own)


def test_a_comment_after_the_merge_stays_post_merge_comment():
    prev = {"merged": True, "pr_comments": 1}
    assert cr.detect_unblocks(prev, {**prev, "pr_comments": 2, "pr_comment_by_other": True}) == [cr.SIG_POST_MERGE]


class TestMidTurn(unittest.IsolatedAsyncioTestCase):
    """Expected 4: a signal whose wake started no turn is found again by the next sweep."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    async def _sweep(self, rec: _Recording, started: bool):
        with (
            mock.patch.object(gl, "_glab_api", rec.api),
            mock.patch.object(provider, "client_for", return_value=_client(rec)),
            mock.patch.object(cr.provider, "client_for", return_value=_client(rec)),
            mock.patch.object(cr, "_read_or_refresh_deps", return_value=None),
            mock.patch.object(cr, "detect_human_answers", new=mock.AsyncMock(return_value={})),
            mock.patch.object(cr, "detect_new_work", new=mock.AsyncMock(return_value=({}, {}))),
            mock.patch.object(cr, "wake_crew", new=mock.AsyncMock(return_value=started)) as wake,
        ):
            woken = await cr.sweep_repo(_app(_FakeState()), KEY, self.root)
        return woken, wake

    def _backdate(self):
        stored = cr.read_signals(OWNER, REPO, self.root)
        for entry in stored.values():
            entry["checked_at"] = 0
        cr.write_signals(OWNER, REPO, stored, self.root)

    async def test_a_signal_while_the_crew_is_mid_turn_is_delivered_on_the_next_sweep(self):
        """The issue's reply is used, a signal the sweep already read before #446, so the
        test shows the keeping alone."""
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], ISSUE, phase="awaiting-ci", pr_number=MR)
        await self._sweep(_Recording(_mr("running"), [], issue_comments=1), started=True)  # seeds the mark
        self._backdate()
        woken, wake = await self._sweep(_Recording(_mr("running"), [], issue_comments=2), started=False)  # mid-turn
        assert woken == {crew["id"]: [cr.SIG_REPLY]}
        wake.assert_awaited_once()
        self._backdate()
        woken, wake = await self._sweep(_Recording(_mr("running"), [], issue_comments=2), started=True)
        assert woken == {crew["id"]: [cr.SIG_REPLY]}, "the change was not kept for the next sweep"
        self._backdate()
        woken, wake = await self._sweep(_Recording(_mr("running"), [], issue_comments=2), started=True)
        assert woken == {}  # delivered once a turn started
        wake.assert_not_awaited()

    async def test_the_pipeline_ending_mid_turn_is_delivered_on_the_next_sweep(self):
        crew = _crew(self.root, unattended=True)
        _item(self.root, crew["id"], ISSUE, phase="awaiting-ci", pr_number=MR)
        await self._sweep(_Recording(_mr("running"), []), started=True)
        self._backdate()
        woken, _ = await self._sweep(_Recording(_mr("success"), []), started=False)
        assert woken == {crew["id"]: [cr.SIG_CI]}
        self._backdate()
        woken, _ = await self._sweep(_Recording(_mr("success"), []), started=True)
        assert woken == {crew["id"]: [cr.SIG_CI]}


def _inline(nid: int, author: str, body: str) -> dict[str, Any]:
    return {**_note(nid, author, body), "type": "DiffNote",
            "position": {"new_path": "a.py", "new_line": 3, "position_type": "text"}}


def test_an_inline_comment_by_a_reviewer_wakes_the_crew(monkeypatch):
    """Review of !456: ``user_notes_count`` counts an inline (diff) note, which the timeline
    gives as ``review_comment``; its author is the one read, not an older plain comment's."""
    notes = [_note(1, CREW_BOT, "Draft opened")]
    seen = _fingerprint(monkeypatch, _Recording(_mr("running", notes=1), notes), None)
    notes = [*notes, _inline(2, "maintainer", "this line is wrong")]
    fp = _fingerprint(monkeypatch, _Recording(_mr("running", notes=2), notes), seen)
    cr._mark_own_comments(fp, CREW_BOT)
    assert cr.detect_unblocks(seen, fp) == [cr.SIG_PR_COMMENT]


def test_a_failed_timeline_read_keeps_the_approval(monkeypatch):
    """Review of !456: a failed read must not read as a withdrawn approval."""
    rec = _Recording(_mr("success"), [_note(2, "maintainer", "approved this merge request", system=True)])
    approved = _fingerprint(monkeypatch, rec, None, phase="awaiting-merge")
    assert approved["review_decision"] == "approved"
    broken = _Recording(_mr("success"), [])
    real = broken.api

    def fail_discussions(path, **kw):
        if path.endswith("/discussions"):
            raise gl.ProviderCliError("502")
        return real(path, **kw)

    broken.api = fail_discussions  # type: ignore[method-assign]
    fp = _fingerprint(monkeypatch, broken, approved, phase="awaiting-merge")
    assert fp["review_decision"] == "approved"
    assert cr.SIG_REVIEW not in cr.detect_unblocks(approved, fp)


def test_github_gets_no_pr_comment_signal():
    """The new signal is GitLab's; a GitHub pull request reads no timeline for it."""
    key = provider.key_from_parts(OWNER, REPO)
    client = SimpleNamespace(
        get_issue_detail=lambda *a, **k: {"comments": 1, "state": "open"},
        get_pr_detail=lambda *a, **k: {"comments": 5, "merged": False, "updated_at": "t0"},
        list_pr_timeline=mock.Mock(side_effect=AssertionError("no timeline read on GitHub")),
        list_issue_timeline=lambda *a, **k: [],
    )
    prev = {"phase": "awaiting-ci", "pr_comments": 4, "pr_updated_at": "t0", "merged": False}
    with mock.patch.object(cr.provider, "client_for", return_value=client):
        fp = cr.fingerprint_item(key, {"number": ISSUE, "phase": "awaiting-ci", "pr_number": MR}, {}, prev, None)
    assert "pr_new_commenters" not in fp and cr.SIG_PR_COMMENT not in cr.detect_unblocks(prev, fp)


# ── Expected 5: new work is a check of the state ────────────────────────────


from test.eefork.ee_issue_radar_crew_runtime_helpers import _unit_for  # noqa: E402
from test.eefork.test_issue_radar_crew_runtime_wake import _KEY as _WAKE_KEY  # noqa: E402
from test.eefork.test_issue_radar_crew_runtime_wake import _WakeClient  # noqa: E402

from kirocrew_ee.issue_radar.backend import crew_store as cs  # noqa: E402
from off_loop_helpers import off_loop  # noqa: E402


class TestNewWorkAgain(unittest.IsolatedAsyncioTestCase):
    """A free issue in scope wakes a crew that can take one, also when it was woken for it
    before; a busy crew is woken only for what it was not told about."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    async def _sweep(self, client):
        wake = mock.AsyncMock(return_value=True)
        with (
            mock.patch.object(provider, "client_for", return_value=client),
            mock.patch.object(cr.provider, "client_for", return_value=client),
            mock.patch.object(cr, "wake_crew", new=wake),
        ):
            woken = await cr.sweep_repo(_app(_FakeState()), _WAKE_KEY, self.root)
        return woken, {call.args[3]["id"]: call.args[4] for call in wake.await_args_list}

    def _phase(self, crew, number, phase, **more):
        off_loop(cs.commit_work_progress, OWNER, REPO, crew["id"], number, {"phase": phase, **more},
                 "claim", "test", root=self.root, session_id=_unit_for(crew["id"]))

    async def test_a_crew_busy_when_the_issue_came_is_woken_for_it_when_its_work_waits(self):
        # A crew with room for a second issue (#629: the default is 1, so it asks for 3).
        crew = _crew(self.root, labels=["bug"], max_open=3)
        client = _WakeClient()
        self._phase(crew, 10, "implementing")
        await self._sweep(client)  # first sight: seeds, wakes nobody
        client.add_issue(6, ["bug"])
        _, why = await self._sweep(client)
        assert why == {crew["id"]: "#6 scope-label"}  # told once while it works its own item
        _, why = await self._sweep(client)
        assert why == {}  # still working: not again
        self._phase(crew, 10, "awaiting-ci")
        _, why = await self._sweep(client)
        assert why == {crew["id"]: "#6 scope-label"}, "a free crew was not woken for an issue it was told about"

    async def test_an_issue_another_crew_handed_back_wakes_the_crews_woken_for_it_before(self):
        a = _crew(self.root, name="Andromeda", labels=["bug"])
        b = _crew(self.root, name="Bode", labels=["bug"])
        client = _WakeClient()
        await self._sweep(client)
        client.add_issue(8, ["bug"])
        _, why = await self._sweep(client)
        assert set(why) == {a["id"], b["id"]}
        client.add_issue(8, ["bug", cr.CLAIM_LABEL])  # crew A claims it
        self._phase(a, 8, "claimed")
        _, why = await self._sweep(client)
        assert why == {}
        client.add_issue(8, ["bug"])  # A hands it back
        self._phase(a, 8, "handed-back")
        _, why = await self._sweep(client)
        assert why.get(b["id"]) == "#8 scope-label"
        assert a["id"] not in why  # its own issue, which it handed back, is not new work for it

    async def test_a_crew_that_finished_its_item_is_woken_for_a_free_issue_it_has_seen(self):
        crew = _crew(self.root)  # an empty scope: new-issue
        client = _WakeClient()
        self._phase(crew, 10, "implementing")
        await self._sweep(client)
        client.add_issue(11)
        _, why = await self._sweep(client)
        assert why == {crew["id"]: "#11 new-issue"}
        self._phase(crew, 10, "resolved")
        _, why = await self._sweep(client)
        assert why == {crew["id"]: "#11 new-issue"}

    async def test_a_skipped_issue_wakes_nobody(self):
        crew = _crew(self.root, labels=["bug"])
        client = _WakeClient()
        await self._sweep(client)
        client.add_issue(12, ["bug"])
        _, why = await self._sweep(client)
        assert why == {crew["id"]: "#12 scope-label"}
        off_loop(cs.commit_work_progress, OWNER, REPO, crew["id"], 12, {"phase": "skipped"}, "skip",
                 "needs a decision", skip_reason="needs a decision", skip_scope="needs-decision",
                 root=self.root, session_id=_unit_for(crew["id"]))
        for _ in range(2):
            _, why = await self._sweep(client)
            assert why == {}

    async def test_a_crew_at_its_open_item_limit_is_not_woken_again(self):
        crew = _crew(self.root, labels=["bug"], max_open=1)
        client = _WakeClient()
        self._phase(crew, 10, "awaiting-ci")
        await self._sweep(client)
        client.add_issue(6, ["bug"])
        _, why = await self._sweep(client)
        assert why == {crew["id"]: "#6 scope-label"}
        _, why = await self._sweep(client)
        assert why == {}

    async def _sweep_wake(self, client, started):
        """A sweep whose ``wake_crew`` returns *started* (a turn began, or did not)."""
        wake = mock.AsyncMock(return_value=started)
        with (
            mock.patch.object(provider, "client_for", return_value=client),
            mock.patch.object(cr.provider, "client_for", return_value=client),
            mock.patch.object(cr, "wake_crew", new=wake),
        ):
            await cr.sweep_repo(_app(_FakeState()), _WAKE_KEY, self.root)
        return {call.args[3]["id"]: call.args[4] for call in wake.await_args_list}

    async def test_653_a_held_item_the_resume_wake_missed_is_woken_on_the_next_sweep(self):
        # EE (#653): Resume seeds a wake for a crew holding a working-phase item. A wake that
        # started no turn is given again at the next sweep pass, until a turn starts.
        from kirocrew_ee.issue_radar.backend import crew_resume

        reason = "#10: you hold it in implementing; the factory was resumed"
        crew = _crew(self.root, labels=["bug"])
        client = _WakeClient()
        self._phase(crew, 10, "implementing")  # a half-done item a cut turn left
        await self._sweep(client)  # first sight: seeds signals, wakes nobody
        crew_resume.write_pending(OWNER, REPO, {crew["id"]: {"number": 10, "phase": "implementing"}}, self.root)

        why = await self._sweep_wake(client, started=False)  # the crew was mid-turn
        assert why.get(crew["id"]) == reason
        assert crew_resume.read_pending(OWNER, REPO, self.root) == {
            crew["id"]: {"number": 10, "phase": "implementing"}
        }, "a resume wake that started no turn must be kept for the next pass"

        why = await self._sweep_wake(client, started=True)  # now a turn starts
        assert why.get(crew["id"]) == reason
        assert crew_resume.read_pending(OWNER, REPO, self.root) == {}, "a started turn clears the mark"

        why = await self._sweep_wake(client, started=True)  # cleared: no resume wake any more
        assert crew["id"] not in why

    async def test_653_the_resume_mark_is_dropped_when_the_item_leaves_its_working_phase(self):
        # EE (#653): a crew that moved its item to a waiting phase (or finished it) no longer
        # holds half-done work, so its resume mark is dropped with no wake.
        from kirocrew_ee.issue_radar.backend import crew_resume

        crew = _crew(self.root, labels=["bug"])
        client = _WakeClient()
        self._phase(crew, 10, "awaiting-ci")  # waiting on CI, not a working phase
        await self._sweep(client)
        crew_resume.write_pending(OWNER, REPO, {crew["id"]: {"number": 10, "phase": "implementing"}}, self.root)

        why = await self._sweep_wake(client, started=True)
        assert crew["id"] not in why
        assert crew_resume.read_pending(OWNER, REPO, self.root) == {}

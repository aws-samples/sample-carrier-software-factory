"""#149: on GitLab, a merge request that is only not ready to merge (CI running, no
approval, open threads, a draft) is not a merge conflict, and wakes no crew for one."""

import pytest

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import gitlab_client as gl
from kirocrew_ee.issue_radar.backend import gitlab_normalization as gn

NOT_READY = ["ci_still_running", "ci_must_pass", "not_approved", "discussions_not_resolved", "draft_status",
             "blocked_status", "not_open", "requested_changes", "jira_association_missing"]


def _raw(status, has_conflicts=False):
    return {"iid": 7, "title": "t", "state": "opened", "has_conflicts": has_conflicts,
            "merge_status": "can_be_merged" if not has_conflicts else "cannot_be_merged",
            "detailed_merge_status": status, "sha": "a" * 40, "author": {"username": "crew"},
            "source_branch": "b", "target_branch": "main", "web_url": "https://x/7"}


@pytest.mark.parametrize("status", NOT_READY)
def test_not_ready_to_merge_is_no_conflict(status):
    raw = _raw(status)
    assert gl._mergeable(raw) is False  # not ready to merge: the readiness checks keep that
    assert gn._conflicted(raw) is False
    detail = {"mergeable": gl._mergeable(raw), "mergeable_state": status, "conflicted": gn._conflicted(raw)}
    assert cr._conflicted_from(detail, detail["mergeable"], status) is False


@pytest.mark.parametrize("raw", [_raw("conflict", has_conflicts=True), _raw("conflict"), _raw("need_rebase"),
                                 _raw("ci_still_running", has_conflicts=True)])
def test_a_real_conflict_is_one(raw):
    assert gn._conflicted(raw) is True
    detail = {"mergeable": gl._mergeable(raw), "mergeable_state": raw["detailed_merge_status"],
              "conflicted": gn._conflicted(raw)}
    assert cr._conflicted_from(detail, detail["mergeable"], detail["mergeable_state"]) is True


@pytest.mark.parametrize("status", ["checking", "unchecked", "preparing"])
def test_still_checking_is_no_conflict(status):
    raw = _raw(status)
    assert gn._conflicted(raw) is None
    assert cr._conflicted_from({"conflicted": None}, None, status) is False


def test_github_keeps_its_rule():
    """No ``conflicted`` from the client: mergeable False or mergeable_state dirty."""
    assert cr._conflicted_from({}, False, "unknown") is True
    assert cr._conflicted_from({}, None, "dirty") is True
    assert cr._conflicted_from({}, None, "unknown") is False
    assert cr._conflicted_from({}, True, "clean") is False


def test_the_detail_carries_conflicted(monkeypatch):
    raw = {**_raw("ci_still_running"), "changes_count": "3", "user_notes_count": 1}
    monkeypatch.setattr(gl, "_glab_api", lambda *a, **k: raw)
    detail = gl.get_pr_detail("o", "r", 7, host="gitlab.example")
    assert detail["mergeable"] is False and detail["conflicted"] is False


def test_a_ci_run_starting_wakes_no_crew():
    """The sweep's unblock signals: the same item before and while CI runs."""
    base = {"phase": "awaiting-ci", "pr_number": 7, "checks": "pending", "conflicted": False}
    detail = {"mergeable": False, "mergeable_state": "ci_still_running", "conflicted": False}
    cur = {**base, "conflicted": cr._conflicted_from(detail, False, "ci_still_running")}
    assert cr.SIG_CONFLICT not in cr.detect_unblocks(base, cur)

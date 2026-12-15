"""#661: the GitHub issue page's "Closed by !N" line and its AI review result.

``closedByPullRequestsReferences`` gives the closing pull requests; the same
GraphQL call carries each head commit's check rollup, from which the factory AI
review verdict is read inline. A check counts only when it is one of the jobs the
repository's ``factory.yml`` configures AND it is a GitHub Actions run of the
factory's own workflow file — the merger's trust (`factory-merger.py`); a check an
author adds, or a commit status, does not (the security reviews of !693).
"""
from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import _ai_review
from kirocrew_ee.issue_radar.backend import github_client_detail as gd

# The two configured review models, as review_job maps them, and factory.yml as the
# contents API answers it (base64 JSON).
_ALLOWED = frozenset({"ai-review-gpt-5-6-sol", "ai-review-claude-opus-5-5"})
_FACTORY_YML = base64.b64encode(b"review:\n  models: [gpt-5.6-sol, claude-opus-5.5]\n").decode()
_WF = ".github/workflows/factory.yml"


@pytest.fixture(autouse=True)
def _clear_cache():
    _ai_review._cache.clear()
    yield
    _ai_review._cache.clear()


def _proc(stdout: str = "", returncode: int = 0, stderr: str = "") -> SimpleNamespace:
    return SimpleNamespace(stdout=stdout, returncode=returncode, stderr=stderr)


def _rollup(*contexts: dict) -> dict:
    return {"commits": {"nodes": [{"commit": {"statusCheckRollup": {"contexts": {"nodes": list(contexts)}}}}]}}


def _check(name: str, conclusion: str | None, *, status: str = "COMPLETED",
           app: str = "github-actions", path: str = _WF) -> dict:
    """A CheckRun with its check-suite app and workflow file path."""
    return {"__typename": "CheckRun", "name": name, "conclusion": conclusion, "status": status,
            "checkSuite": {"app": {"slug": app}, "workflowRun": {"file": {"path": path}}}}


def test_verdict_counts_only_the_factory_workflow_and_app():
    # A configured name alone is not enough: a job on another workflow, a non-Actions
    # app, or a commit status an author can set must NOT read as a factory review.
    node = _rollup(
        _check("ai-review-gpt-5-6-sol", "SUCCESS"),                       # genuine -> pass
        _check("ai-review-claude-opus-5-5", "SUCCESS", path=".github/workflows/evil.yml"),  # other workflow
        _check("ai-review-claude-opus-5-5", "SUCCESS", app="selfhosted"),  # not github-actions
        _check("ai-review-fake", "FAILURE"),                              # unconfigured name
        {"__typename": "StatusContext", "context": "ai-review-gpt-5-6-sol", "state": "FAILURE"},  # commit status
    )
    assert gd._ai_review_verdict(node, _ALLOWED) == "pass"


def test_block_wins_over_pass_and_running():
    node = _rollup(
        _check("ai-review-claude-opus-5-5", "SUCCESS"),
        _check("ai-review-gpt-5-6-sol", "FAILURE"),
        _check("ai-review-gpt-5-6-sol", None, status="IN_PROGRESS"),
    )
    assert gd._ai_review_verdict(node, _ALLOWED) == "block"


def test_pass_running_and_none():
    assert gd._ai_review_verdict(_rollup(_check("ai-review-gpt-5-6-sol", "SUCCESS")), _ALLOWED) == "pass"
    assert gd._ai_review_verdict(
        _rollup(_check("ai-review-gpt-5-6-sol", "SUCCESS"), _check("ai-review-claude-opus-5-5", None, status="QUEUED")),
        _ALLOWED,
    ) == "running"
    # No configured factory check -> no verdict.
    assert gd._ai_review_verdict(_rollup(_check("build", "SUCCESS")), _ALLOWED) is None
    # No configured jobs at all -> no verdict whatever the checks say.
    assert gd._ai_review_verdict(_rollup(_check("ai-review-gpt-5-6-sol", "SUCCESS")), frozenset()) is None


def test_tolerates_a_headless_or_rollup_less_node():
    assert gd._ai_review_verdict({"number": 7}, _ALLOWED) is None
    assert gd._ai_review_verdict({"commits": {"nodes": []}}, _ALLOWED) is None
    assert gd._ai_review_verdict({"commits": {"nodes": [{"commit": {"statusCheckRollup": None}}]}}, _ALLOWED) is None


def _dispatch(nodes, factory=_FACTORY_YML):
    """A ``_gh_run`` stub: the contents call answers factory.yml, the graphql call the nodes."""
    def run(argv, timeout):
        if "graphql" in argv:
            return _proc(stdout=json.dumps(nodes))
        if any("contents/factory.yml" in a for a in argv):
            return _proc(stdout=json.dumps({"encoding": "base64", "content": factory})) if factory \
                else _proc(returncode=1, stderr="not found")
        return _proc(stdout="{}")
    return run


def test_closed_by_attaches_the_ai_review_verdict(monkeypatch):
    nodes = [
        dict(number=33, state="OPEN", url="https://github.com/g/p/pull/33",
             **_rollup(_check("ai-review-gpt-5-6-sol", "FAILURE"))),
        dict(number=34, state="MERGED", url="https://github.com/g/p/pull/34",
             **_rollup(_check("ai-review-claude-opus-5-5", "SUCCESS"))),
        dict(number=35, state="CLOSED", url="https://github.com/g/p/pull/35",
             **_rollup(_check("ai-review-gpt-5-6-sol", "SUCCESS", path=".github/workflows/evil.yml"))),  # spoof
    ]
    monkeypatch.setattr(gd, "_gh_run", _dispatch(nodes))
    assert gd._closed_by("g", "p", 7) == [
        {"number": 33, "state": "open", "merged": False, "url": "https://github.com/g/p/pull/33",
         "ai_review": {"verdict": "block"}},
        {"number": 34, "state": "merged", "merged": True, "url": "https://github.com/g/p/pull/34",
         "ai_review": {"verdict": "pass"}},
        {"number": 35, "state": "closed", "merged": False, "url": "https://github.com/g/p/pull/35"},
    ]


def test_closed_by_omits_the_verdict_without_factory_config(monkeypatch):
    nodes = [dict(number=33, state="OPEN", url="https://github.com/g/p/pull/33",
                  **_rollup(_check("ai-review-gpt-5-6-sol", "SUCCESS")))]
    monkeypatch.setattr(gd, "_gh_run", _dispatch(nodes, factory=""))  # no factory.yml
    assert gd._closed_by("g", "p", 7) == [
        {"number": 33, "state": "open", "merged": False, "url": "https://github.com/g/p/pull/33"},
    ]


def test_closed_by_is_empty_when_the_call_fails(monkeypatch):
    monkeypatch.setattr(gd, "_gh_run", lambda argv, timeout: _proc(returncode=1, stderr="boom"))
    assert gd._closed_by("g", "p", 7) == []


def _pr(number, state, *, repo="g/p", body=None, **extra):
    pr = {"__typename": "PullRequest", "number": number, "state": state,
          "url": f"https://github.com/{repo}/pull/{number}", "repository": {"nameWithOwner": repo}, **extra}
    if body is not None:
        pr["body"] = body
    return pr


def _timeline_dispatch(refs, events, factory=_FACTORY_YML):
    """#751: the closing-references call answers *refs*, the timeline call *events*."""
    calls = []

    def run(argv, timeout):
        query = next((a for a in argv if a.startswith("query=")), "")
        if "graphql" in argv:
            calls.append("timeline" if "timelineItems" in query else "refs")
            return _proc(stdout=json.dumps(events if "timelineItems" in query else refs))
        if any("contents/factory.yml" in a for a in argv):
            return _proc(stdout=json.dumps({"encoding": "base64", "content": factory}))
        return _proc(stdout="{}")
    return run, calls


def test_751_a_closed_issue_with_no_closing_reference_names_the_pull_request_the_timeline_holds(monkeypatch):
    """#751: the trial's issue, closed by the merger after its pull request merged into a branch
    that is not the default one: GitHub links no closing reference, so the page had no "Closed by"
    line. The merged pull request whose closing line names the issue is the one that closed it."""
    events = [
        {"__typename": "CrossReferencedEvent", "source": _pr(5, "OPEN", body="Fixes #7")},       # not merged
        {"__typename": "CrossReferencedEvent", "source": _pr(6, "MERGED", body="Fixes #7\n\nThe fix.",
                                                             **_rollup(_check("ai-review-gpt-5-6-sol", "SUCCESS")))},
        {"__typename": "CrossReferencedEvent", "source": _pr(8, "MERGED", body="See #7, no closing line")},
        {"__typename": "CrossReferencedEvent", "source": _pr(9, "MERGED", repo="g/other", body="Fixes #7")},
        {"__typename": "CrossReferencedEvent", "source": {"__typename": "Issue", "number": 10}},
        {"__typename": "ClosedEvent", "closer": None},  # closed through the API: no closer
    ]
    run, calls = _timeline_dispatch([], events)
    monkeypatch.setattr(gd, "_gh_run", run)
    assert gd._closed_by("g", "p", 7, closed=True) == [
        {"number": 6, "state": "merged", "merged": True, "url": "https://github.com/g/p/pull/6",
         "ai_review": {"verdict": "pass"}},
    ]
    assert calls == ["refs", "timeline"]


def test_751_the_closer_of_the_closed_event_wins_and_an_open_issue_reads_no_timeline(monkeypatch):
    events = [
        {"__typename": "CrossReferencedEvent", "source": _pr(6, "MERGED", body="Fixes #7")},
        {"__typename": "ClosedEvent", "closer": _pr(11, "MERGED")},
        {"__typename": "ClosedEvent", "closer": {"__typename": "Commit"}},
    ]
    run, calls = _timeline_dispatch([], events)
    monkeypatch.setattr(gd, "_gh_run", run)
    assert gd._closed_by("g", "p", 7, closed=True) == [
        {"number": 11, "state": "merged", "merged": True, "url": "https://github.com/g/p/pull/11"},
    ]
    calls.clear()
    assert gd._closed_by("g", "p", 7) == []  # an open issue: no closing reference is the answer
    assert calls == ["refs"]


def test_751_a_closing_reference_is_used_as_before_and_no_timeline_is_read(monkeypatch):
    run, calls = _timeline_dispatch([dict(number=34, state="MERGED", url="https://github.com/g/p/pull/34")], [])
    monkeypatch.setattr(gd, "_gh_run", run)
    assert gd._closed_by("g", "p", 7, closed=True) == [
        {"number": 34, "state": "merged", "merged": True, "url": "https://github.com/g/p/pull/34"},
    ]
    assert calls == ["refs"]


def test_751_get_issue_detail_asks_for_the_timeline_only_of_a_closed_issue(monkeypatch):
    seen = []
    monkeypatch.setattr(gd, "_closed_by", lambda *a, **k: seen.append(k.get("closed")) or [])
    for state in ("closed", "open"):
        monkeypatch.setattr(gd, "_gh_run", lambda argv, timeout, s=state: _proc(stdout=json.dumps({"number": 7, "state": s})))
        gd.get_issue_detail("g", "p", 7)
    assert seen == [True, False]


def test_get_issue_detail_wires_closing_prs(monkeypatch):
    # The GitHub issue detail must carry closing_prs (a regression dropping the
    # assignment would pass the helper tests but lose the line — gpt's advisory).
    refs = [{"number": 60, "state": "open", "merged": False, "url": None, "ai_review": {"verdict": "pass"}}]
    monkeypatch.setattr(gd, "_gh_run", lambda argv, timeout: _proc(stdout=json.dumps({"number": 7, "title": "t"})))
    monkeypatch.setattr(gd, "_closed_by", lambda *a, **k: refs)
    out = gd.get_issue_detail("g", "p", 7)
    assert out["closing_prs"] == refs

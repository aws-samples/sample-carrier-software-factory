"""#322: Factory Costs reads the merge requests of a busy GitLab project.

One query that asked for 100 merge requests with their notes, pipelines and jobs took about
30 s on a project with 340 merge requests in 30 days, and the app gave up after 10 s, so the
page never had a merge request. These tests stand in for the code host's GraphQL API.
"""

from __future__ import annotations

import threading
import time
import urllib.error
from datetime import datetime, timezone

import pytest

from backend import common, gitlab, metrics, mrstore

NOW = 0.0  # set when each test starts (_clock), never at import (#475)


@pytest.fixture
def clock_offset(request):
    """Seconds the clock is moved forward before the test starts; 0 unless a test asks (#475)."""
    return getattr(request, "param", 0)


@pytest.fixture(autouse=True)
def _clock(monkeypatch, clock_offset):
    """#475: NOW is read when the test starts, not at import, so a slow suite before it does not
    age it; a test can move the clock with ``clock_offset`` to show that."""
    global NOW
    if clock_offset:
        real = time.time
        monkeypatch.setattr(time, "time", lambda: real() + clock_offset)
    NOW = time.time()


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Server:
    """The project's merge requests, as the code host's GraphQL API returns them."""

    def __init__(self, n: int, state: str = "merged") -> None:
        self.lock = threading.Lock()
        self.nodes = {i: self._node(i, NOW - i * 7000, state) for i in range(1, n + 1)}
        self.detail_calls: list[list[str]] = []
        self.list_calls = 0
        self.fail = set()          # iids whose detail query times out
        self.fail_list_after = None  # the list query fails after this many pages
        self.budget = None         # detail queries left before the refresh runs out of time
        self.list_since: list[str] = []
        self.usage: dict[int, object] = {}   # job id -> kiro-usage records, or an exception
        self.issues: list[dict] = []

    @staticmethod
    def _node(i: int, updated: float, state: str) -> dict:
        return {"iid": str(i), "state": state, "createdAt": _iso(updated - 3600), "updatedAt": _iso(updated),
                "mergedAt": _iso(updated) if state == "merged" else None, "webUrl": f"http://gl/mr/{i}",
                "description": "", "sourceBranch": f"crew/x/issue-{i}", "notes": {"nodes": []},
                "pipelines": {"nodes": []}}

    def touch(self, i: int, state: str | None = None) -> None:
        old = self.nodes[i]
        self.nodes[i] = self._node(i, time.time(), state or old["state"])

    def answer(self, query: str, variables: dict) -> dict:
        with self.lock:
            if "iids" in variables:
                hook, self.on_detail = getattr(self, "on_detail", None), None
                if hook:
                    hook()
                iids = list(variables["iids"])
                self.detail_calls.append(iids)
                if self.budget is not None:
                    self.budget -= 1
                    if self.budget < 0:
                        raise common.Deadline()
                if self.fail & {int(i) for i in iids}:
                    raise TimeoutError("timed out")
                nodes = [self.nodes[int(i)] for i in iids if int(i) in self.nodes]
                return {"project": {"mergeRequests": {"nodes": nodes}}}
            self.list_calls += 1
            self.list_since.append(variables.get("since"))
            if self.fail_list_after is not None and self.list_calls > self.fail_list_after:
                raise TimeoutError("timed out")
            since = common.ts(variables.get("since")) or 0
            rows = sorted((n for n in self.nodes.values() if common.ts(n["updatedAt"]) >= since),
                          key=lambda n: n["updatedAt"], reverse=True)
            start = int(variables.get("after") or 0)
            page = rows[start:start + 100]
            return {"project": {"mergeRequests": {
                "pageInfo": {"hasNextPage": start + 100 < len(rows), "endCursor": str(start + 100)},
                "nodes": [{"iid": n["iid"], "state": n["state"], "updatedAt": n["updatedAt"]} for n in page]}}}


@pytest.fixture
def server(monkeypatch):
    srv = _Server(0)

    class Stub(gitlab.GitLab):
        def _graphql(self, query, variables):
            with self._calls_lock:
                self.calls += 1
            return srv.answer(query, variables)

        def _get(self, path, **params):
            return srv.issues if path == "/issues" and params.get("page", 1) == 1 else []

        def usage_records(self, job_id):
            v = srv.usage.get(int(job_id), [])
            if isinstance(v, BaseException):
                raise v
            return v

        def project_path(self):
            return "team/app"

    monkeypatch.setattr(gitlab, "GitLab", Stub)
    yield srv


def _collect():
    return gitlab.collect_gitlab("http://gl", "t", "team/app", days=30)


def test_no_call_asks_for_more_than_five_and_all_340_are_read(server):
    server.nodes = {i: server._node(i, NOW - i * 7000, "merged") for i in range(1, 341)}
    res = _collect()
    assert res["error"] == "" and len(res["mrs"]) == 340 and res["mrs_reach"] is None
    assert server.detail_calls and max(len(c) for c in server.detail_calls) <= 5
    assert sorted(int(i) for c in server.detail_calls for i in c) == list(range(1, 341))
    # Newest first, five at a time: the pages are the list cut in fives, in that order.
    assert sorted(sorted(int(i) for i in c) for c in server.detail_calls) == \
        [list(range(k, k + 5)) for k in range(1, 341, 5)]


def test_a_page_that_times_out_keeps_the_others_and_says_how_far_back(server):
    server.nodes = {i: server._node(i, NOW - i * 7000, "merged") for i in range(1, 41)}
    server.fail = {23}
    res = _collect()
    read = {int(k) for k in res["mrs"]}
    assert 23 not in read and {1, 2, 3, 40} <= read and len(read) == 35   # one page of five is missing
    assert res["error"].startswith("cannot reach GitLab")
    # Every merge request updated after the reach was read: the reach is the oldest one before the gap.
    gap = min(i for i in range(1, 41) if i not in read)
    assert res["mrs_reach"] == common.ts(server.nodes[gap - 1]["updatedAt"])
    # The next refresh asks for the missing page only, and then has them all.
    server.fail, server.detail_calls = set(), []
    res = _collect()
    assert sorted(int(i) for c in server.detail_calls for i in c) == [21, 22, 23, 24, 25]
    assert len(res["mrs"]) == 40 and res["error"] == "" and res["mrs_reach"] is None


def test_the_list_failing_part_way_keeps_what_was_listed(server):
    server.nodes = {i: server._node(i, NOW - i * 7000, "merged") for i in range(1, 251)}
    server.fail_list_after = 1
    res = _collect()
    assert len(res["mrs"]) == 100 and res["error"].startswith("cannot reach GitLab")
    assert res["mrs_reach"] == common.ts(server.nodes[100]["updatedAt"])


def test_a_second_refresh_asks_only_for_what_changed(server):
    server.nodes = {i: server._node(i, NOW - i * 7000, "merged") for i in range(1, 31)}
    server.nodes[7] = server._node(7, NOW - 7 * 7000, "opened")
    assert len(_collect()["mrs"]) == 30
    server.detail_calls.clear()
    server.touch(12)                      # a merged one with a new note
    res = _collect()
    asked = sorted(int(i) for c in server.detail_calls for i in c)
    assert asked == [7, 12]               # the open one, and the one updated since
    assert len(res["mrs"]) == 30 and res["error"] == "" and res["mrs_reach"] is None


def test_what_was_read_is_on_disk_and_a_restart_asks_for_nothing_older(server):
    """The owner on #322: remembered on disk, read back at start; a test restarts the backend
    between two refreshes. Every refresh loads the store from disk, so a new GitLab object and an
    empty memory are what a restarted backend has."""
    server.nodes = {i: server._node(i, NOW - i * 7000, "merged") for i in range(1, 31)}
    first = _collect()
    files = list(mrstore.DIR.glob("*.json"))
    assert len(first["mrs"]) == 30 and len(files) == 1 and oct(files[0].stat().st_mode & 0o777) == "0o600"
    newest = max(n["updatedAt"] for n in server.nodes.values())
    server.detail_calls.clear()
    second = _collect()                   # a new backend: nothing in memory, the store on disk
    assert server.detail_calls == [] and len(second["mrs"]) == 30
    assert server.list_since[-1] >= _iso(common.ts(newest) - 1)   # nothing older than the first had
    assert second["mrs"] == first["mrs"]
    assert len(mrstore.Store.load("http://gl", "team/app").mrs) == 30
    # It is the file that remembers, not the process: without it everything is asked for again.
    files[0].unlink()
    server.detail_calls.clear()
    assert len(_collect()["mrs"]) == 30 and len([i for c in server.detail_calls for i in c]) == 30
    # #319: another repository's records stay beside this one's; prune drops those of a
    # repository the radar no longer serves.
    other = mrstore.Store("http://gl", "team/other")
    other.save()
    _collect()
    assert len(list(mrstore.DIR.glob("*.json"))) == 2
    mrstore.prune([("http://gl", "team/app")])
    assert [f.name for f in mrstore.DIR.glob("*.json")] == [files[0].name]


def _review_node(i: int, jobs: list[dict]) -> dict:
    node = _Server._node(i, NOW - i * 7000, "merged")
    node["pipelines"] = {"nodes": [{"id": f"gid://gitlab/Ci::Pipeline/{i}", "status": "SUCCESS",
                                    "updatedAt": node["updatedAt"], "jobs": {"nodes": jobs}}]}
    return node


def _job(jid: int, name: str, finished: float | None, archive: bool = True, duration: float | None = 60) -> dict:
    return {"id": f"gid://gitlab/Ci::Build/{jid}", "name": name, "duration": duration, "queuedDuration": 1,
            "finishedAt": _iso(finished) if finished else None, "stage": {"name": "review"},
            "artifacts": {"nodes": [{"fileType": "ARCHIVE", "size": "1000"}] if archive else []}}


def _rec(model: str, credits: float, at: float) -> dict:
    return {"schema": "kirocrew.ci-usage/v1", "credits": credits, "metered": True, "model": model,
            "finished_at_ms": at * 1000, "started_at_ms": (at - 60) * 1000, "exit_code": 0, "_step": "review"}


def test_the_review_agents_spend_reaches_the_totals_and_says_from_which_day(server):
    """Asked by the owner on #322: the cost of the AI reviewers comes from the pipelines; a stub code
    host whose review jobs carry kiro-usage artifacts shows their credits in the totals, per model and
    under the task of their merge request. #607: the badge counts the review runs that have no cost
    here and about what they cost, apart from short runs and jobs that never started, and names the
    first day from which 90% of runs have a record."""
    old, recent = NOW - 20 * 86400, NOW - 3600
    server.nodes = {5: _review_node(5, [_job(101, "ai-review-claude-opus-5-5", recent, duration=900),
                                        _job(102, "ai-review-gpt-5-6-sol", recent, duration=900)]),
                    9: _review_node(9, [_job(103, "ai-review-gpt-5-6-sol", old, duration=900),        # expired: 404
                                        _job(106, "ai-review-gpt-5-6-sol", old, duration=30),         # skipped itself
                                        _job(107, "ai-review-gpt-5-6-sol", old, duration=None),       # ended, never ran
                                        _job(108, "ai-review-gpt-5-6-sol", None, duration=None)]),    # still running
                    11: _review_node(11, [_job(104, "ai-review-claude-opus-5-5", old, archive=False, duration=900),
                                          # posts the comment, keeps no usage file: not a review run
                                          _job(105, "review-comment-claude-opus-5-5", recent, archive=False)])}
    server.usage = {101: [_rec("claude-opus-5.5", 3.0, recent)], 102: [_rec("gpt-5.6-sol", 2.0, recent)],
                    103: urllib.error.HTTPError("http://gl", 404, "gone", {}, None)}
    server.issues = [{"iid": 5, "title": "a task", "state": "closed", "labels": ["tier::2"],
                      "created_at": _iso(NOW - 86400), "closed_at": _iso(recent), "updated_at": _iso(recent)}]
    res = _collect()
    assert res["error"] == ""
    day = lambda t: time.strftime("%Y-%m-%d", time.gmtime(t))  # noqa: E731
    assert res["review"] == {"runs": 4, "jobs": 2, "no_cost": 2, "credits": 5.0, "short": 1, "not_started": 1,
                             "days": {day(old): [2, 0], day(recent): [2, 2]}}
    m = metrics.build({"attempts": []}, res, window_days=30)
    assert m["kpis"]["credits"] == pytest.approx(5.0)
    assert {r["key"]: r["credits"] for r in m["breakdown"]["model"]} == {"claude-opus-5.5": 3.0, "gpt-5.6-sol": 2.0}
    row = next(r for r in m["issues"] if r["issue"] == 5)
    assert row["credits"] == pytest.approx(5.0)
    # 2 runs with no cost at the recorded runs' mean (2.5 credits) and 0.02 USD a credit.
    assert m["coverage"]["forge_review"] == {"runs": 4, "jobs": 2, "no_cost": 2, "no_cost_usd": 0.1,
                                             "full_from": day(recent), "short": 1, "not_started": 1}
    # The expired archive is remembered: the next refresh does not ask for it again.
    server.usage[103] = AssertionError("asked again")
    assert _collect()["review"] == res["review"]


def test_a_project_larger_than_one_refresh_is_whole_after_the_refreshes_it_takes(server):
    server.nodes = {i: server._node(i, NOW - i * 7000, "merged") for i in range(1, 341)}
    seen, refreshes = 0, 0
    while seen < 340 and refreshes < 10:
        server.budget = 20                # 20 pages of five per refresh, then the time is up
        res = _collect()
        refreshes += 1
        assert len(res["mrs"]) > seen or seen == 340
        seen = len(res["mrs"])
        if refreshes == 1:  # the newest first: only pages among the first ones asked for were read
            assert max(int(k) for k in res["mrs"]) <= (20 + gitlab.MR_WORKERS) * 5
        if seen < 340:
            assert res["error"].startswith("stopped after") and res["mrs_reach"] is not None
    assert seen == 340 and refreshes == 4 and res["mrs_reach"] is None


def test_a_refused_token_promises_nothing(server):
    server.nodes = {1: server._node(1, NOW - 7000, "merged")}
    server.fail_list_after = 0
    res = _collect()
    assert res["mrs"] == {} and res["mrs_reach"] is None and res["error"].startswith("cannot reach GitLab")


def test_a_merged_mr_with_a_running_pipeline_is_asked_for_again(server):
    """Review of 48fe5501: a merge request merged while its pipeline still ran is not kept as it
    is; its CI time and usage arrive with the next refresh."""
    node = _review_node(3, [_job(301, "ai-review-gpt-5-6-sol", NOW - 3600)])
    node["pipelines"]["nodes"][0]["status"] = "RUNNING"
    server.nodes = {3: node, 4: _review_node(4, [])}
    _collect()
    server.detail_calls.clear()
    server.nodes[3]["pipelines"]["nodes"][0]["status"] = "SUCCESS"   # no new updatedAt
    _collect()
    assert [int(i) for c in server.detail_calls for i in c] == [3]
    server.detail_calls.clear()
    _collect()
    assert server.detail_calls == []


def test_a_closing_reference_past_the_kept_text_still_names_the_issue():
    mr = {"iid": 1, "description": "x" * 9000 + " Closes #77", "notes": [{"body": "approved this merge request" + "y" * 500}]}
    kept = mrstore.trim(mr)
    assert len(kept["description"]) <= mrstore.MAX_DESCRIPTION and common.mr_issues(kept["description"], "")[0] == 77
    assert kept["notes"][0]["body"].startswith("approved this merge request")


def test_usage_records_go_with_their_merge_requests(server):
    server.nodes = {5: _review_node(5, [_job(101, "ai-review-claude-opus-5-5", NOW - 3600)])}
    server.usage = {101: [_rec("claude-opus-5.5", 3.0, NOW - 3600)]}
    _collect()
    st = mrstore.Store.load("http://gl", "team/app")
    st.usage["999"] = []                  # a job of a merge request no longer kept
    st.save()
    _collect()
    assert set(mrstore.Store.load("http://gl", "team/app").usage) == {"101"}


def test_a_shorter_window_does_not_cut_a_later_wider_one(server):
    """Review of 4b654343: a 90-day read, then a 30-day one (which keeps 30 days), then 90 again:
    the third lists its whole range and has every merge request."""
    server.nodes = {i: server._node(i, NOW - i * 86400 + 600, "merged") for i in range(1, 81)}
    wide = lambda: gitlab.collect_gitlab("http://gl", "t", "team/app", days=90)  # noqa: E731
    assert len(wide()["mrs"]) == 80
    assert len(_collect()["mrs"]) == 30
    assert len(wide()["mrs"]) == 80


@pytest.mark.parametrize("clock_offset", [3600], indirect=True)
def test_the_window_test_holds_when_the_suite_ran_an_hour_before_it(server, clock_offset):
    """#475: the clock is an hour past the import of this module when the test runs, as on a slow
    machine; the window test still holds, because it compares with the time the test started."""
    test_a_shorter_window_does_not_cut_a_later_wider_one(server)


def test_the_cursor_comes_from_the_list_not_from_a_newer_detail(server):
    """Review of 4dbc6aa3: the list is read, then an MR it did not show is made and an open one it
    showed is updated before its detail is read. The next refresh still lists the new one."""
    server.nodes = {i: server._node(i, NOW - i * 7000, "merged") for i in range(1, 6)}
    server.nodes[2] = server._node(2, NOW - 2 * 7000, "opened")
    _collect()

    def meanwhile():                      # after the list was read, before the details are
        time.sleep(2)
        server.nodes[99] = server._node(99, time.time(), "opened")
        time.sleep(2)
        server.touch(2)                   # newer than 99, read by this refresh's detail query
    server.on_detail = meanwhile
    server.touch(4)                       # something to list, so this refresh asks for details
    _collect()
    assert "99" in _collect()["mrs"]

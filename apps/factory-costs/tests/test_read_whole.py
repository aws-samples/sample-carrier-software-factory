"""#607: the background read keeps everything in its window, and says what it could not read."""

from __future__ import annotations

import json
import time
import urllib.error
from datetime import datetime, timezone

import pytest

from backend import common, gitlab, metrics, mrstore


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _job(jid: int, name: str, at: float) -> dict:
    return {"id": f"gid://gitlab/Ci::Build/{jid}", "name": name, "duration": 900, "queuedDuration": 1,
            "finishedAt": _iso(at), "stage": {"name": "review"},
            "artifacts": {"nodes": [{"fileType": "ARCHIVE", "size": "9000000"}]}}


def _pipe(pid: int, at: float, jobs: list[dict] | None = None) -> dict:
    return {"id": f"gid://gitlab/Ci::Pipeline/{pid}", "status": "SUCCESS", "updatedAt": _iso(at),
            "jobs": {"nodes": jobs or []}}


class _Host:
    """A GitLab GraphQL API with one merge request whose notes and pipelines take several pages."""

    def __init__(self, now: float, pipes: int, notes: int, description: str = "", fail_more: bool = False) -> None:
        self.now = now
        self.pipes = [_pipe(1000 + k, now - 600 - k) for k in range(pipes)]
        self.notes = [{"system": True, "body": "approved this merge request", "createdAt": _iso(now - 60), "author": {"username": f"p{k}"}}
                      for k in range(notes)]
        self.description = description
        self.fail_more = fail_more
        self.more_calls = 0
        self.updated = now - 60   # the MR's updatedAt: a later round does not move it

    @staticmethod
    def page(items: list, size: int, after: str | None) -> dict:
        start = int(after or 0)
        return {"pageInfo": {"hasNextPage": start + size < len(items), "endCursor": str(start + size)},
                "nodes": items[start:start + size]}

    def answer(self, query: str, v: dict) -> dict:
        if "mergeRequest(iid" in query:
            self.more_calls += 1
            if self.fail_more:
                raise TimeoutError("timed out")
            out = {}
            if v["notes"]:
                out["notes"] = self.page(self.notes, 100, v["na"])
            if v["pipes"]:
                out["pipelines"] = self.page(self.pipes, 20, v["pa"])
            return {"project": {"mergeRequest": out}}
        if "iids" in v:
            node = {"iid": "1", "state": "merged", "createdAt": _iso(self.now - 7200), "updatedAt": _iso(self.updated),
                    "mergedAt": _iso(self.updated), "webUrl": "http://gl/mr/1", "description": self.description,
                    "sourceBranch": "probe-1", "notes": self.page(self.notes, 100, None),
                    "pipelines": self.page(self.pipes, 20, None)}
            return {"project": {"mergeRequests": {"nodes": [node]}}}
        since = common.ts(v.get("since")) or 0
        nodes = [{"iid": "1", "state": "merged", "updatedAt": _iso(self.updated)}]
        return {"project": {"mergeRequests": {"pageInfo": {"hasNextPage": False},
                                              "nodes": [n for n in nodes if common.ts(n["updatedAt"]) >= since]}}}


@pytest.fixture
def host(monkeypatch):
    state = {}

    class Stub(gitlab.GitLab):
        def _graphql(self, query, variables):
            return state["host"].answer(query, variables)

        def _get(self, path, **params):
            if path == "/issues":
                return state.get("issues", {}).get(params.get("page", 1), [])
            return []

        def usage_records(self, job_id):
            return state.get("usage", {}).get(int(job_id), [])

        def project_path(self):
            return "team/app"

    monkeypatch.setattr(gitlab, "GitLab", Stub)
    return state


def _collect():
    return gitlab.collect_gitlab("http://gl", "t", "team/app", days=30)


def test_every_page_of_a_merge_requests_pipelines_and_notes_is_read(host):
    now = time.time()
    host["host"] = _Host(now, pipes=33, notes=216)          # !611: 33 pipelines, notes past 100
    res = _collect()
    assert res["error"] == ""
    st = mrstore.Store.load("http://gl", "team/app")
    assert len(st.mrs["1"]["pipelines"]) == 33 and len(st.mrs["1"]["notes"]) == 216
    assert res["mrs"]["1"]["human_events"] == 216 and not res["mrs"]["1"].get("incomplete")


def test_a_page_that_cannot_be_read_marks_the_row_cost_incomplete(host):
    now = time.time()
    h = _Host(now, pipes=25, notes=3, description="Closes #7", fail_more=True)
    h.pipes[0] = _pipe(1000, now - 600, [_job(55, "ai-review-claude-opus-5-5", now - 600)])
    host["host"] = h
    host["usage"] = {55: [{"schema": common.USAGE_SCHEMA, "credits": 1.0, "metered": True, "_step": "review",
                           "finished_at_ms": (now - 600) * 1000, "exit_code": 0}]}
    host["issues"] = {1: [{"iid": 7, "title": "t", "state": "closed", "labels": [], "created_at": _iso(now - 9000),
                           "closed_at": _iso(now - 60), "updated_at": _iso(now - 60)}]}
    res = _collect()
    assert res["mrs"]["1"]["incomplete"] is True
    assert len(mrstore.Store.load("http://gl", "team/app").mrs["1"]["pipelines"]) == 20   # the first page stays
    m = metrics.build({"attempts": []}, res, window_days=30)
    row = next(r for r in m["issues"] if r["issue"] == 7)
    assert row["incomplete"] is True


def test_a_merge_request_that_closes_five_issues_shares_its_review_cost(host):
    now = time.time()
    h = _Host(now, pipes=1, notes=0, description="Closes #1, closes #2\nFixes #3. Resolves #4 and closes #5")
    h.pipes = [_pipe(1000, now - 600, [_job(55, "ai-review-claude-opus-5-5", now - 600)])]
    host["host"] = h
    host["issues"] = {1: [{"iid": n, "title": f"t{n}", "state": "closed", "labels": [], "created_at": _iso(now - 9000),
                           "closed_at": _iso(now - 60), "updated_at": _iso(now - 60)} for n in range(1, 6)]}
    host["usage"] = {55: [{"schema": common.USAGE_SCHEMA, "credits": 10.0, "metered": True, "_step": "review",
                           "finished_at_ms": (now - 600) * 1000, "exit_code": 0}]}
    res = _collect()
    assert res["mrs"]["1"]["issues"] == [1, 2, 3, 4, 5]
    assert all(res["issues"][str(n)]["mrs"] == [1] for n in range(1, 6))
    m = metrics.build({"attempts": []}, res, window_days=30)
    per = {r["issue"]: r["credits"] for r in m["issues"] if r["issue"] is not None}
    assert per == {n: pytest.approx(2.0) for n in range(1, 6)}
    assert m["kpis"]["credits"] == pytest.approx(10.0)


def test_every_issue_of_the_window_is_read_not_the_newest_500(host):
    now = time.time()
    host["host"] = _Host(now, pipes=0, notes=0)
    row = lambda n: {"iid": n, "title": f"t{n}", "state": "opened", "labels": ["tier::2"],  # noqa: E731
                     "created_at": _iso(now - 9000), "closed_at": None, "updated_at": _iso(now - 60)}
    host["issues"] = {p: [row((p - 1) * 100 + k) for k in range(100 if p < 6 else 92)] for p in range(1, 7)}
    res = _collect()
    assert len(res["issues"]) == 592


def test_a_review_jobs_record_is_asked_for_as_one_file(monkeypatch):
    gl = gitlab.GitLab("http://gl", "t", "team/app")
    gl.review_jobs = {"55"}
    asked = []

    class Resp:
        def __init__(self, body):
            self.body, self.headers = body, {"Content-Type": "application/json"}

        def read(self, n=None):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def open_(req, timeout=None):
        asked.append(req.full_url)
        if req.full_url.endswith("/jobs/56/artifacts/kiro-usage/56-review.json"):
            raise urllib.error.HTTPError(req.full_url, 404, "no", {}, None)
        return Resp(json.dumps({"schema": common.USAGE_SCHEMA, "credits": 4.0, "pad": "x"}).encode())

    monkeypatch.setattr(common.OPENER, "open", open_)
    recs = gl.usage_records(55)
    assert asked == ["http://gl/api/v4/projects/team%2Fapp/jobs/55/artifacts/kiro-usage/55-review.json"]
    assert recs == [{"schema": common.USAGE_SCHEMA, "credits": 4.0, "_step": "review"}]
    gl.review_jobs.add("56")
    assert gl.usage_records(56) == []        # the job wrote no record: no cost here


def test_the_store_keeps_every_closing_reference_of_a_long_description():
    text = "Closes #1\n" + "x" * 5000 + "\nCloses #2\nFixes #3"
    kept = mrstore.trim({"description": text})["description"]
    assert len(kept) <= mrstore.MAX_DESCRIPTION
    assert common.mr_issues(kept, None) == [1, 2, 3]
    split = "y" * (mrstore.MAX_DESCRIPTION - 6) + " Closes #123"   # a reference the cut would split
    assert common.mr_issues(mrstore.trim({"description": split})["description"], None) == [123]


def test_an_overlong_closing_reference_is_no_reference_and_stops_nothing():
    # Review of !634: a description anyone can write; int() of 5000 digits raises ValueError.
    text = "Closes #7\nCloses #" + "9" * 5000 + "\nFixes #8"
    assert common.mr_issues(text, None) == [7, 8]
    assert common.mr_issues(mrstore.trim({"description": text})["description"], None) == [7, 8]
    assert common.mr_issues("", "crew/x/issue-" + "1" * 5000) == []
    assert common.mr_issues("Closes #123456789", None) == [123456789]


def test_the_badge_names_the_first_day_from_which_90_percent_of_runs_have_a_record():
    days = {"2026-11-24": [10, 2], "2026-11-25": [10, 9], "2026-11-26": [10, 10]}
    got = metrics.review_badge({"runs": 30, "jobs": 21, "no_cost": 9, "credits": 42.0, "days": days}, 0.04)
    assert got["full_from"] == "2026-11-25" and got["no_cost"] == 9
    assert got["no_cost_usd"] == pytest.approx(9 * 2.0 * 0.04)
    assert metrics.review_badge(None, 0.04) is None


def test_one_merge_requests_pages_are_bounded_and_the_rest_is_said(host, monkeypatch):
    # Review of !634: anyone who may comment can add notes, so one MR's pages are bounded.
    monkeypatch.setattr(gitlab, "MAX_MORE_PAGES", 3)
    now = time.time()
    host["host"] = h = _Host(now, pipes=0, notes=1000)
    res = _collect()
    assert h.more_calls == 3 and res["mrs"]["1"]["incomplete"] is True
    assert len(mrstore.Store.load("http://gl", "team/app").mrs["1"]["notes"]) == 400


def test_a_merge_request_whose_read_stopped_is_read_again(host):
    now = time.time()
    host["host"] = h = _Host(now, pipes=25, notes=0, fail_more=True)
    assert _collect()["mrs"]["1"]["incomplete"] is True
    h.fail_more = False
    res = _collect()
    assert not res["mrs"]["1"].get("incomplete")
    assert len(mrstore.Store.load("http://gl", "team/app").mrs["1"]["pipelines"]) == 25


def test_a_run_of_five_issues_counts_once_everywhere_but_the_rows():
    a = {"id": "ci:1:review", "ts": 1.0, "end": 2.0, "source": "ci", "slot": "ci:x", "session": "", "agent": "ai-review",
         "model": "m", "credits": 10.0, "metered": True, "agent_ms": 1000, "outcome": "end_turn", "issue": 1, "mr": 9,
         "stage": "CI: review", "attribution": "ci", "human": False, "queued_ms": 500}
    (run,) = common.shared(a, [1, 2, 3, 4, 5])
    assert run["issues"] == [1, 2, 3, 4, 5] and run["credits"] == 10.0 and run["queued_ms"] == 500
    assert all(metrics.pick_attempt(run, str(n)) for n in range(1, 6)) and not metrics.pick_attempt(run, "6")


def test_the_tiers_count_a_merge_requests_human_events_once():
    # Review of !634: an MR that closes five issues is on five rows; its 10 human events are not 50 in the tiers.
    now = time.time()
    a = {"id": "ci:1:review", "ts": now - 600, "end": now - 300, "source": "ci", "slot": "ci:x", "session": "",
         "agent": "ai-review", "model": "m", "credits": 10.0, "metered": True, "agent_ms": 1000, "outcome": "end_turn",
         "issue": 1, "mr": 9, "stage": "CI: review", "attribution": "ci", "human": False, "queued_ms": 0}
    (run,) = common.shared(a, [1, 2, 3, 4, 5])
    issues = {str(n): {"title": f"t{n}", "state": "open", "tier": "T2" if n < 4 else "T3", "url": "", "mrs": [9]}
              for n in range(1, 6)}
    res = {"issues": issues, "mrs": {"9": {"iid": 9, "issue": 1, "issues": [1, 2, 3, 4, 5], "human_events": 10}},
           "attempts": [run], "error": "", "forge": "gitlab"}
    # #608: each issue has a crew turn too; a row with review runs only is listed apart, not in a tier.
    crew = [{**a, "id": f"t{n}", "source": "session", "slot": "crew-c_1", "issue": n, "stage": "Implement",
             "attribution": "radar", "credits": 1.0} for n in range(1, 6)]
    m = metrics.build({"attempts": crew}, res, window_days=1, now=now)
    assert all(r["human"] == 10 for r in m["issues"] if r["issue"] is not None)  # each row shows its MR
    assert sum(t["human"] for t in m["tiers"]) == 10
    assert m["kpis"]["human_interventions"] == 10


def test_trimming_never_cuts_an_earlier_reference():
    head = "z" * (mrstore.MAX_DESCRIPTION - 30) + "\nCloses #11\n"   # complete, just before the cut
    text = head + "w" * 200 + "\nCloses #12\nCloses #13\nCloses #14"
    kept = mrstore.trim({"description": text})["description"]
    assert len(kept) <= mrstore.MAX_DESCRIPTION and common.mr_issues(kept, None) == [11, 12, 13, 14]


def test_an_incomplete_merge_request_is_read_again_by_an_incremental_round(host):
    # Review of !634: the next round lists only what was updated since; the incomplete MR is
    # not among them and is still read again.
    now = time.time()
    host["host"] = h = _Host(now, pipes=25, notes=0, fail_more=True)
    _collect()
    h.fail_more = False
    st = mrstore.Store.load("http://gl", "team/app")
    assert st.mrs["1"].get("incomplete") and st.complete_from   # the next round is incremental
    listed = []
    real = h.answer

    def spy(query, v):
        out = real(query, v)
        if "iids" not in v and "mergeRequest(iid" not in query:
            # The incremental list shows only what changed since the newest record; MR 1 did not.
            conn = out["project"]["mergeRequests"]
            conn["nodes"] = [n for n in conn["nodes"] if n["iid"] != "1"]
            listed.append(v.get("since"))
        if "iids" in v:
            listed.append(tuple(v["iids"]))
        return out
    h.answer = spy
    res = _collect()
    assert ("1",) in listed                   # read again from the retry list, not from the list
    assert not res["mrs"]["1"].get("incomplete")


def test_a_review_job_that_is_still_running_is_not_counted_as_never_started():
    mr = {"pipelines": [{"jobs": [
        {"id": 1, "name": "ai-review-a", "finished_at": None, "duration": None},
        {"id": 2, "name": "ai-review-a", "finished_at": _iso(time.time()), "duration": None},
    ]}]}
    got = gitlab.review_runs([mr], set(), 0.0)
    assert got["not_started"] == 1 and got["runs"] == 0


def test_collect_asks_for_a_review_jobs_one_file(monkeypatch):
    # The review_jobs wiring of collect_gitlab: an ai-review job's record is asked for as one file,
    # whatever its archive size, and its credits reach the attempts.
    now = time.time()
    asked = []

    class Real(gitlab.GitLab):
        def _graphql(self, query, variables):
            return _Host(now, pipes=0, notes=0).answer(query, variables) if "iids" not in variables else {
                "project": {"mergeRequests": {"nodes": [{
                    "iid": "1", "state": "merged", "createdAt": _iso(now - 7200), "updatedAt": _iso(now - 60),
                    "mergedAt": _iso(now - 60), "webUrl": "u", "description": "", "sourceBranch": "x",
                    "notes": {"nodes": []},
                    "pipelines": {"nodes": [_pipe(9, now - 600, [_job(55, "ai-review-claude-opus-5-5", now - 600)])]}}]}}}

        def _get(self, path, **params):
            return []

        def project_path(self):
            return "team/app"

        def _open(self, req, max_bytes=None):
            asked.append(req.full_url)
            return json.dumps({"schema": common.USAGE_SCHEMA, "credits": 3.0, "metered": True}).encode(), "application/json"

    monkeypatch.setattr(gitlab, "GitLab", Real)
    res = gitlab.collect_gitlab("http://gl", "t", "team/app", days=30)
    assert [u for u in asked if "/jobs/" in u] == ["http://gl/api/v4/projects/team%2Fapp/jobs/55/artifacts/kiro-usage/55-review.json"]
    assert sum(a["credits"] for a in res["attempts"]) == 3.0


def test_a_merge_request_cut_at_the_page_bound_is_not_read_again_until_it_changes(host, monkeypatch):
    # Review of !634, round 3: a commenter must not make every round repeat the bounded pages.
    monkeypatch.setattr(gitlab, "MAX_MORE_PAGES", 1)
    now = time.time()
    host["host"] = h = _Host(now, pipes=0, notes=500)
    assert _collect()["mrs"]["1"]["incomplete"] is True and h.more_calls == 1
    _collect()
    assert h.more_calls == 1


def test_a_review_job_whose_read_failed_is_no_run_with_no_record():
    now = time.time()
    mr = {"pipelines": [{"jobs": [
        {"id": 1, "name": "ai-review-a", "finished_at": _iso(now), "duration": 900},
        {"id": 2, "name": "ai-review-a", "finished_at": _iso(now), "duration": 900},
    ]}]}
    got = gitlab.review_runs([mr], {"1"}, 2.0, {"2"})
    assert got["runs"] == 1 and got["jobs"] == 1 and got["no_cost"] == 0


def test_an_oversized_review_record_is_no_record(monkeypatch):
    gl = gitlab.GitLab("http://gl", "t", "team/app")
    gl.review_jobs = {"55"}
    monkeypatch.setattr(gitlab.GitLab, "_open", lambda self, req, max_bytes=None: (_ for _ in ()).throw(ValueError("response too large")))
    assert gl.usage_records(55) == []


def test_a_store_of_schema_1_keeps_its_usage_records_and_reads_its_merge_requests_again(tmp_path):
    # Review of !634, round 4: an expired archive cannot give its records again, so they stay.
    st = mrstore.Store("http://gl", "team/app")
    st.path.parent.mkdir(parents=True, exist_ok=True)
    st.path.write_text(json.dumps({"schema": 1, "base": "http://gl", "project": "team/app",
                                   "mrs": {"1": {"iid": 1}}, "usage": {"55": [{"credits": 2.0}], "56": None},
                                   "complete_from": "2026-11-01T00:00:00Z", "newest": "2026-12-01T00:00:00Z"}))
    got = mrstore.Store.load("http://gl", "team/app")
    assert got.usage == {"55": [{"credits": 2.0}], "56": None}
    assert got.mrs == {} and got.complete_from is None and got.newest is None
    got.save()
    assert json.loads(st.path.read_text())["schema"] == mrstore.SCHEMA


def test_a_list_past_its_bound_is_cut_and_the_read_says_it_is_partial(host, monkeypatch):
    # Review of !634, round 6: a list someone outside can grow is bounded, and the cut is said.
    monkeypatch.setattr(common, "MAX_LIST", 150)
    now = time.time()
    host["host"] = _Host(now, pipes=0, notes=0)
    row = lambda n: {"iid": n, "title": f"t{n}", "state": "opened", "labels": [],  # noqa: E731
                     "created_at": _iso(now - 9000), "closed_at": None, "updated_at": _iso(now - 60)}
    host["issues"] = {p: [row((p - 1) * 100 + k) for k in range(100)] for p in range(1, 4)}
    res = _collect()
    assert len(res["issues"]) == 150
    assert "stopped after 150 items of /issues; showing partial data" in res["error"]


def test_an_open_merge_request_cut_at_the_bound_keeps_its_pages_and_asks_no_more(host, monkeypatch):
    # Review of !634, round 6: an open MR is read every round for its newest pipelines, but an
    # unchanged one cut at the bound gets no follow-up pages again, and keeps what was read.
    monkeypatch.setattr(gitlab, "MAX_MORE_PAGES", 1)
    now = time.time()
    host["host"] = h = _Host(now, pipes=0, notes=300)
    h.state = "opened"
    real = h.answer

    def opened(query, v):
        out = real(query, v)
        for n in ((out.get("project") or {}).get("mergeRequests") or {}).get("nodes") or []:
            n["state"] = "opened"
        return out
    h.answer = opened
    _collect()
    assert h.more_calls == 1
    kept = len(mrstore.Store.load("http://gl", "team/app").mrs["1"]["notes"])
    res = _collect()
    assert h.more_calls == 1                                   # no follow-up page this round
    assert len(mrstore.Store.load("http://gl", "team/app").mrs["1"]["notes"]) == kept == 200
    assert res["mrs"]["1"]["incomplete"] is True

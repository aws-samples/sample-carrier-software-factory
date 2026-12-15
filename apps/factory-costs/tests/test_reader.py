"""#569: the gateway reads every repository's code host in the background (reader.py).

The page never starts a read and never waits for one; GitHub keeps what it read, as GitLab
does; only the archives that can hold usage records are downloaded; the error line counts
failed requests only.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
import types
import urllib.error
import urllib.parse

import pytest

from test_github import API, Recorded, _Store, iso, rec, redirect, routes, scenario, usage_zip  # noqa: F401
from test_gitlab_pages import _iso, _job, _rec, _review_node, server  # noqa: F401

from backend import common, forge, github, mrstore, radar, reader

@pytest.fixture(autouse=True)
def _clocks():
    """#475: the borrowed fixtures read their module's clock; set it when the test starts."""
    import test_github
    import test_gitlab_pages
    test_github.NOW = test_gitlab_pages.NOW = time.time()


GL = radar.Repo(binding="calc", kind="gitlab", base="http://gl", project="team/app", token=lambda: "t")
GH = radar.Repo(binding="app", kind="github", base="https://github.com", project="team/app", token=lambda: "t")


def _serve(monkeypatch, *repos):
    monkeypatch.setattr(radar, "repositories", lambda: (list(repos), ""))


def _github(monkeypatch, pages):
    fake = Recorded(pages)
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: (
        setattr(self, "calls", self.calls + 1), fake(req, max_bytes))[1])
    return fake


def _summary(r, **query):
    req = types.SimpleNamespace(query={"days": "7", **query})
    res = asyncio.run(r.summary(req, types.SimpleNamespace(storage=_Store())))
    return json.loads(res.text)


def _no_local(r, monkeypatch):
    monkeypatch.setattr(r.collect, "collect", lambda days=30, project="": {"attempts": [], "radar": [],
                                                                         "human_messages": []})


# --- the loop reads, the page answers ------------------------------------------------------------

def test_the_loop_reads_both_code_hosts_with_no_page_and_the_page_answers_from_the_store(
        routes, server, monkeypatch):  # noqa: F811
    recent = time.time() - 3600
    server.nodes = {5: _review_node(5, [_job(101, "ai-review-claude-opus-5-5", recent)])}
    server.usage = {101: [_rec("claude-opus-5.5", 3.0, recent)]}
    _github(monkeypatch, scenario())
    _serve(monkeypatch, GL, GH)
    reader._round(threading.Event())  # the gateway's loop, with no page open
    files = sorted(f.name for f in mrstore.DIR.glob("*.json"))
    assert len(files) == 2  # one store file per repository, GitLab's and GitHub's
    # The page asks: it answers from what the loop read, with no call to a code host.
    monkeypatch.setattr(forge, "collect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("called")))
    _no_local(routes, monkeypatch)
    out = _summary(routes)
    assert out["coverage"]["forge_error"] == "" and not out["coverage"]["forge_unread"]
    assert out["coverage"]["forge_first_read"] == [] and out["coverage"]["forge_read_at"]
    assert out["kpis"]["credits"] == pytest.approx(3.0 + 4.5)  # GitLab's review and GitHub's


def test_a_page_request_while_the_first_read_runs_returns_at_once_with_the_notice(routes, monkeypatch):  # noqa: F811
    release, started = threading.Event(), threading.Event()

    def slow(kind, base, token, project, days=30, deadline_s=0, bots=frozenset(), progress=None, cancel=None):
        progress(mrs=12, mrs_total=40)
        progress(ci=3, ci_total=90)
        started.set()
        release.wait(10)
        return {"issues": {}, "mrs": {}, "attempts": [], "error": "", "calls": 1}

    monkeypatch.setattr(forge, "collect", slow)
    _serve(monkeypatch, GL)
    _no_local(routes, monkeypatch)
    assert reader.start()
    try:
        assert started.wait(5)
        t0 = time.monotonic()
        out = _summary(routes)
        assert time.monotonic() - t0 < 2  # it did not wait for the read
        cov = out["coverage"]
        assert cov["forge_cause"] == "first_read" and cov["forge_error"] == ""
        assert cov["forge_first_read"] == [{"repo": "team/app", "mrs": 12, "mrs_total": 40, "ci": 3, "ci_total": 90}]
        assert not cov["forge_review"]  # no "Review spend from 0 CI jobs"
    finally:
        release.set()
        reader.stop()


def test_refresh_asks_the_loop_to_read_now_and_returns_at_once(routes, monkeypatch):  # noqa: F811
    reader._wake.clear()
    res = asyncio.run(routes.refresh(types.SimpleNamespace(), None))
    assert json.loads(res.text)["ok"] is True and reader._wake.is_set()


def test_on_shutdown_ends_the_loop_and_a_second_on_startup_starts_exactly_one(monkeypatch):
    _serve(monkeypatch)

    def loops():
        return [t for t in threading.enumerate() if t.name == "factory-costs-reader" and t.is_alive()]

    from backend import hooks  # #597: the hooks live in hooks.py

    asyncio.run(hooks.on_startup(None))
    asyncio.run(hooks.on_startup(None))
    assert len(loops()) == 1
    asyncio.run(hooks.on_shutdown(None))
    assert loops() == []
    asyncio.run(hooks.on_startup(None))
    assert len(loops()) == 1
    asyncio.run(hooks.on_shutdown(None))
    assert loops() == []


# --- GitHub keeps what it read -------------------------------------------------------------------

class _Pulls(Recorded):
    """A repository with *n* pull requests, paged as GitHub pages them, newest updated first."""

    def __init__(self, n: int) -> None:
        super().__init__({f"{API}/issues": [], f"{API}/actions/runs": {"workflow_runs": []}})
        now = time.time()
        self.pulls = [{"number": i, "state": "closed", "merged_at": None, "created_at": self.iso(now - i * 600 - 60),
                       "updated_at": self.iso(now - i * 600), "html_url": f"https://github.com/team/app/pull/{i}",
                       "body": "", "head": {"ref": f"crew/issue-{i}"}} for i in range(1, n + 1)]

    @staticmethod
    def iso(t: float) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))

    def touch(self, i: int) -> None:
        p = next(p for p in self.pulls if p["number"] == i)
        p["updated_at"] = self.iso(time.time())
        self.pulls.sort(key=lambda p: p["updated_at"], reverse=True)

    def __call__(self, req, max_bytes=None):
        url = req.full_url
        path, _, query = url.partition("?")
        if path == f"{API}/pulls":
            self.requests.append((url, {}))
            page = int(dict(kv.split("=") for kv in query.split("&")).get("page", "1"))
            return json.dumps(self.pulls[(page - 1) * 100:page * 100]).encode(), "application/json"
        return super().__call__(req, max_bytes)


def test_github_reads_300_pull_requests_whole_and_a_second_read_asks_only_for_what_changed(monkeypatch):
    fake = _Pulls(300)
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    res = github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert res["error"] == "" and len(res["mrs"]) == 300  # no limit of 100 any more
    st = mrstore.Store.load("https://github.com", "team/app")
    assert len(st.mrs) == 300 and st.complete_from and st.newest
    fake.requests.clear()
    fake.touch(7)
    res = github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert len(res["mrs"]) == 300
    asked = [u for u, _ in fake.requests if "/reviews" in u]
    assert asked == [f"{API}/pulls/7/reviews?per_page=100&page=1"]  # only the one that changed
    pulls = [u for u, _ in fake.requests if u.startswith(f"{API}/pulls?")]
    assert len(pulls) == 1  # the list stopped at the first one older than the newest record


# --- only archives that can hold usage records ---------------------------------------------------

def test_gitlab_downloads_only_the_archives_of_the_review_and_the_replays_review_and_triage(server):  # noqa: F811
    recent = time.time() - 3600
    names = ["factory-plan", "factory-replay-plan", "factory-replay-merger", "check", "ai-review-gpt-5-6-sol",
             "factory-replay-review", "factory-replay-triage", "review-comment-gpt-5-6-sol"]
    server.nodes = {5: _review_node(5, [_job(200 + i, n, recent) for i, n in enumerate(names)])}
    asked = []
    server.usage = type("U", (dict,), {"get": lambda self, k, d=None: asked.append(k) or []})()
    res = gitlab_collect()
    assert res["error"] == ""
    assert sorted(asked) == [204, 205, 206]


def gitlab_collect():
    from backend import gitlab
    return gitlab.collect_gitlab("http://gl", "t", "team/app", days=30, deadline_s=float("inf"))


def test_github_downloads_only_the_review_artifacts(monkeypatch):
    pages = scenario(**{f"{API}/actions/runs/100/artifacts": {"artifacts": [
        {"id": 555, "name": "review-claude-x", "size_in_bytes": 48_000, "expired": False},
        {"id": 560, "name": "screenshots", "size_in_bytes": 10, "expired": False},
        {"id": 561, "name": "kiro-usage", "size_in_bytes": 10, "expired": False},
        {"id": 562, "name": "factory-plan", "size_in_bytes": 10, "expired": False}]}})
    fake = _github(monkeypatch, pages)
    res = github.collect_github("https://github.com", "t", "team/app", days=30)
    zips = sorted(u.rsplit("/", 2)[-2] for u, _ in fake.requests if u.endswith("/zip"))
    assert zips == ["555"] and len(res["attempts"]) == 1


# --- the error line ------------------------------------------------------------------------------

def test_three_failed_requests_show_the_first_error_and_two_more():
    assert common.join_errors(["HTTP 500 from GitLab", "HTTP 502 from GitLab", "HTTP 500 from GitLab"]) \
        == "HTTP 500 from GitLab (+2 more)"


def test_a_read_cut_short_counts_no_unread_job_as_an_error():
    stop = common.safe_error(common.Deadline())
    assert common.join_errors([stop] * 2154) == stop
    assert common.join_errors([stop] * 40 + ["HTTP 500 from GitLab"]) == f"{stop} (+1 more)"


# --- review of !599 ------------------------------------------------------------------------------

def test_a_pull_request_whose_read_failed_is_read_again_in_the_next_round(monkeypatch):
    fake = _Pulls(3)
    fake.pages[f"{API}/pulls/2/reviews"] = urllib.error.HTTPError(f"{API}/pulls/2/reviews", 500, "boom", None, None)
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    res = github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert res["error"]  # the failed request is said
    assert mrstore.Store.load("https://github.com", "team/app").mrs["2"].get("dirty")
    del fake.pages[f"{API}/pulls/2/reviews"]
    fake.requests.clear()
    res = github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert res["error"] == ""
    asked = [u for u, _ in fake.requests if "/reviews" in u]
    assert asked == [f"{API}/pulls/2/reviews?per_page=100&page=1"]  # only the one whose read failed
    assert not mrstore.Store.load("https://github.com", "team/app").mrs["2"].get("dirty")


def test_a_pull_request_with_more_runs_than_are_read_becomes_fresh(monkeypatch):
    fake = _Pulls(1)
    now = time.time()
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [
        {"id": 900 + i, "status": "completed", "conclusion": "success", "created_at": fake.iso(now - 3000 + i * 60),
         "updated_at": fake.iso(now - 2900 + i * 60), "pull_requests": [{"number": 1}], "head_branch": "crew/issue-1"}
        for i in range(25)]}   # #607: more than one page of the old bound of 20, all read
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    assert github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))["error"] == ""
    fake.requests.clear()
    github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert [u for u, _ in fake.requests if "/reviews" in u or "/jobs" in u] == []  # nothing left to read


def test_a_first_read_does_not_hide_another_repositorys_error():
    from backend import metrics
    local = {"attempts": [], "radar": [], "human_messages": []}
    merged = {"issues": {}, "mrs": {}, "attempts": [], "error": "team/calc: HTTP 500 from GitLab", "unread": False,
              "cause": "", "forge": "gitlab", "first_read": [{"repo": "team/app", "mrs": 1, "mrs_total": 9,
                                                             "ci": 0, "ci_total": 0}]}
    cov = metrics.build(local, merged, usd_per_credit=0.02, window_days=1)["coverage"]
    assert cov["forge_error"] == "team/calc: HTTP 500 from GitLab" and cov["forge_first_read"]
    alone = forge.unread("first read of team/app", "first_read", first_read=merged["first_read"])
    assert metrics.build(local, alone, usd_per_credit=0.02, window_days=1)["coverage"]["forge_error"] == ""


def test_a_wider_window_than_the_last_read_is_partial_until_a_wider_read_ends(routes, monkeypatch):  # noqa: F811
    monkeypatch.setitem(reader._results, reader.key(GH), {"issues": {}, "mrs": {}, "attempts": [], "error": "",
                                                          "read_at": time.time(), "read_days": 30})
    assert routes._fetch(GH, 30, frozenset())["error"] == ""
    assert routes._fetch(GH, 90, frozenset())["error"] == "the last read covers 30 days; a read of 90 days is on its way"


def test_a_first_read_and_another_repositorys_failure_name_the_failure(routes):  # noqa: F811
    first = forge.unread("first read of team/app", "first_read",
                         first_read=[{"repo": "team/app", "mrs": 1, "mrs_total": 9, "ci": 0, "ci_total": 0}])
    failed = forge.unread("HTTP 302 from GitLab", "sign_in")
    for results in ([(GH, first), (GL, failed)], [(GL, failed), (GH, first)]):
        merged = routes._merge(results)
        assert merged["unread"] and merged["cause"] == "sign_in"
        assert merged["error"] == "team/app: HTTP 302 from GitLab" and merged["first_read"]
    assert routes._merge([(GH, first)])["cause"] == "first_read"


def test_a_run_list_at_githubs_own_cap_is_partial_and_never_marks_the_window_whole(monkeypatch):
    # Review of !634: GitHub answers a filtered run list with at most 1,000 runs.
    fake = _Pulls(1)
    now = time.time()
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [
        {"id": 700 + i, "status": "completed", "conclusion": "success", "created_at": fake.iso(now - 900 + i),
         "updated_at": fake.iso(now - 800 + i), "pull_requests": [{"number": 1}], "head_branch": "crew/issue-1"}
        for i in range(3)]}
    monkeypatch.setattr(github, "RUN_LIST_CAP", 3)
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    res = github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert res["error"].startswith("stopped after 3 workflow runs")
    assert not mrstore.Store.load("https://github.com", "team/app").complete_from


def test_the_run_list_is_read_to_the_end_of_the_window_and_marks_it_whole(monkeypatch):
    # #607: no bound on the runs listed: the window's runs are read page by page to its end.
    fake = _Pulls(1)
    now = time.time()
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [
        {"id": 700 + i, "status": "completed", "conclusion": "success", "created_at": fake.iso(now - 900 + i),
         "updated_at": fake.iso(now - 800 + i), "pull_requests": [{"number": 1}], "head_branch": "crew/issue-1"}
        for i in range(3)]}
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    res = github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert res["error"] == ""
    assert mrstore.Store.load("https://github.com", "team/app").complete_from


@pytest.mark.parametrize("repo", [GH, GL], ids=["github", "gitlab"])
def test_a_stopped_loop_sends_no_request_after_the_stop(monkeypatch, repo):
    stop = threading.Event()
    sent = []

    class Resp:
        headers = {"Content-Type": "application/json"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return b"[]"

    def opened(req, timeout=None):
        sent.append(req.full_url)
        stop.set()  # the gateway stops while the first request is on its way
        return Resp()

    monkeypatch.setattr(common.OPENER, "open", opened)
    assert reader._read(repo, 30, stop) is None
    assert len(sent) == 1  # the adapter checks the stop before each request


# --- what one review archive may unpack to (#569) --------------------------------------------------

def test_a_review_archive_past_its_bound_gives_no_record_and_is_not_asked_for_again(monkeypatch):
    many = usage_zip({f"kiro-usage/100-1-r{i}-replay.json": rec(100, f"r{i}", "replay")
                      for i in range(common.MAX_ARCHIVE_RECORDS + 1)})
    with pytest.raises(common.ArchiveTooLarge):
        common.usage_from_zip(many, lambda name, step: True)
    assert len(common.usage_from_zip(usage_zip({f"kiro-usage/100-1-r{i}-replay.json": rec(100, f"r{i}", "replay")
                                                for i in range(3)}), lambda name, step: True)) == 3
    pages = scenario(**{f"{API}/actions/runs/100/artifacts": {"artifacts": [
        {"id": 555, "name": "review-claude-x", "size_in_bytes": 48_000, "expired": False}]},
        f"{API}/actions/artifacts/555/zip": many})
    fake = _github(monkeypatch, pages)
    res = github.collect_github("https://github.com", "t", "team/app", days=30)
    assert res["error"] == "" and res["attempts"] == []
    assert mrstore.Store.load("https://github.com", "team/app").usage == {"555": None}
    fake.requests.clear()
    github.collect_github("https://github.com", "t", "team/app", days=30)
    assert not [u for u, _ in fake.requests if u.endswith("/zip")]


def test_a_review_archive_that_unpacks_past_its_byte_bound_gives_no_record(monkeypatch):
    big = {f"kiro-usage/100-1-r{i}-replay.json": {**rec(100, f"r{i}", "replay"), "pad": "x" * 60_000}
           for i in range(common.MAX_ARCHIVE_UNPACKED_BYTES // 60_000 + 1)}
    with pytest.raises(common.ArchiveTooLarge):
        common.usage_from_zip(usage_zip(big), lambda name, step: True)


# --- GitHub runs that change after they were read (#569) -------------------------------------------

def _one_run(fake, rid, status="completed", attempt=1, age=900):
    now = time.time()
    return {"id": rid, "status": status, "conclusion": "success" if status == "completed" else None,
            "created_at": fake.iso(now - age), "updated_at": fake.iso(now - age + 100), "run_attempt": attempt,
            "pull_requests": [{"number": 1}], "head_branch": "crew/issue-1"}


class _Runs(_Pulls):
    """_Pulls whose run list keeps only the runs created on or after its ``created>=`` day, as GitHub does."""

    def __call__(self, req, max_bytes=None):
        path, _, query = req.full_url.partition("?")
        if path == f"{API}/actions/runs" and "page=2" not in query:
            self.requests.append((req.full_url, {}))
            day = urllib.parse.unquote(dict(kv.split("=", 1) for kv in query.split("&")).get("created", "")).lstrip(">=")
            runs = [r for r in self.pages[path]["workflow_runs"] if r["created_at"][:10] >= day]
            return json.dumps({"workflow_runs": runs}).encode(), "application/json"
        return super().__call__(req, max_bytes)


def _gh(monkeypatch, fake):
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    return github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))


def test_a_rerun_of_a_finished_workflow_is_read_again(monkeypatch):
    fake = _Runs(1)
    old = 3 * 86400  # created days before the newest pull request: a list from there would leave it out
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [_one_run(fake, 800, age=old)]}
    assert _gh(monkeypatch, fake)["error"] == ""
    rerun = {**_one_run(fake, 800, attempt=2, age=old), "updated_at": fake.iso(time.time())}  # same id, same created_at
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [rerun]}
    fake.requests.clear()
    assert _gh(monkeypatch, fake)["error"] == ""
    assert any(u.startswith(f"{API}/actions/runs/800/jobs") for u, _ in fake.requests)
    fake.requests.clear()
    _gh(monkeypatch, fake)
    assert not any("/actions/runs/800/" in u for u, _ in fake.requests)  # read once, then kept


def test_an_unfinished_run_that_ends_outside_the_run_list_is_fetched_by_id(monkeypatch):
    fake = _Pulls(1)
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [_one_run(fake, 801, status="in_progress")]}
    assert _gh(monkeypatch, fake)["error"] == ""
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": []}
    fake.pages[f"{API}/actions/runs/801"] = _one_run(fake, 801)
    fake.requests.clear()
    assert _gh(monkeypatch, fake)["error"] == ""
    asked = [u.split("?")[0] for u, _ in fake.requests if "/actions/runs/801" in u]
    assert f"{API}/actions/runs/801" in asked and f"{API}/actions/runs/801/jobs" in asked
    fake.requests.clear()
    _gh(monkeypatch, fake)
    assert not any("/actions/runs/801" in u for u, _ in fake.requests)  # finished and read: kept


# --- what the store keeps, and for how long (#569) -------------------------------------------------

def test_a_read_takes_no_more_usage_records_than_its_budget_and_says_it_is_partial(monkeypatch):
    monkeypatch.setattr(common, "MAX_READ_RECORDS", 0)
    fake = _github(monkeypatch, scenario())
    res = github.collect_github("https://github.com", "t", "team/app", days=30)
    assert res["error"].startswith("stopped after 0 usage records")
    assert not [a for a in res["attempts"] if a.get("source") == "ci"]
    assert fake.requests  # the read itself ran


def test_a_usage_record_keeps_only_the_fields_that_are_read():
    big = {**rec(100, "r1", "replay"), "pad": "x" * 30_000, "model": "m" * 500}
    out = common.usage_from_zip(usage_zip({"kiro-usage/100-1-r1-replay.json": big}), lambda name, step: True)
    assert "pad" not in out[0] and len(out[0]["model"]) == 200 and out[0]["credits"] == big["credits"]


def test_the_store_keeps_every_run_of_a_pull_request_in_the_window(monkeypatch):
    # #607: the old bound kept the newest 20; every run of the window is now read and kept.
    fake = _Runs(1)
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [
        _one_run(fake, 900 + i, age=3000 - i * 60) for i in range(25)]}
    assert _gh(monkeypatch, fake)["error"] == ""
    kept = mrstore.Store.load("https://github.com", "team/app").mrs["1"]["runs"]
    assert sorted(kept) == [str(900 + i) for i in range(25)]


def test_a_run_whose_read_failed_is_read_again_after_it_finished(monkeypatch):
    fake = _Pulls(1)
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [_one_run(fake, 801, status="in_progress")]}
    assert _gh(monkeypatch, fake)["error"] == ""
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": []}
    fake.pages[f"{API}/actions/runs/801"] = _one_run(fake, 801)
    fake.pages[f"{API}/actions/runs/801/jobs"] = urllib.error.HTTPError(f"{API}/actions/runs/801/jobs", 500, "x", None, None)
    assert _gh(monkeypatch, fake)["error"]
    del fake.pages[f"{API}/actions/runs/801/jobs"]
    fake.requests.clear()
    assert _gh(monkeypatch, fake)["error"] == ""
    assert any(u.startswith(f"{API}/actions/runs/801/jobs") for u, _ in fake.requests)


def test_a_fork_run_goes_to_the_pull_request_of_its_head_repository_and_never_to_a_guess(monkeypatch):
    fake = _Pulls(2)
    for p, owner in zip(sorted(fake.pulls, key=lambda p: p["number"]), ("alice", "bob")):
        p["head"] = {"ref": "fix", "repo": {"full_name": f"{owner}/app"}}
    run = {**_one_run(fake, 950), "pull_requests": [], "head_branch": "fix"}
    fake.pages[f"{API}/actions/runs"] = {"workflow_runs": [
        {**run, "head_repository": {"full_name": "bob/app"}},
        {**run, "id": 951, "head_repository": {"full_name": "carol/app"}}]}
    assert _gh(monkeypatch, fake)["error"] == ""
    st = mrstore.Store.load("https://github.com", "team/app")
    assert sorted(st.mrs["2"]["runs"]) == ["950"] and st.mrs["1"]["runs"] == {}



def test_a_github_pull_request_that_closes_two_issues_counts_for_both(monkeypatch):
    # Review of !634: the GitHub adapter keeps every closing reference too.
    fake = _Pulls(1)
    fake.pulls[0]["body"] = "Closes #4, closes #5"
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    res = github.collect_github("https://github.com", "t", "team/app", days=30, deadline_s=float("inf"))
    assert res["mrs"]["1"]["issues"] == [4, 5] and res["mrs"]["1"]["issue"] == 4

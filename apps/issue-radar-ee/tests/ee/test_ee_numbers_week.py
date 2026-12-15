"""The week's numbers (#101): review rounds, hours to merge and the person's clicks
per merged merge request, kept by the merger's tick and read by the route."""

from datetime import datetime, timezone

import pytest

from kirocrew_ee.issue_radar.backend import ee_numbers_week as nw

HUMANS = ("ada",)
NOW = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)


def review(head, verdict, name="ai-review-claude-opus-5-5"):
    return {"name": name, "head": head, "verdict": verdict}


def act(kind, actor="ada", at="2026-11-18T10:00:00Z"):
    return {"kind": kind, "actor": actor, "at": at}


#: Five merged merge requests, each value counted by hand below.
FIXTURE = [
    # !1: two heads with a verdict each; three hours to merge; no person.
    {"number": 1, "created_at": "2026-11-18T07:00:00Z", "merged_at": "2026-11-18T10:00:00Z",
     "reviews": [review("a1", "BLOCK"), review("a2", "PASS"), review("a2", "PASS", "ai-review-gpt-5-6-sol")],
     "actions": [act("label", actor="crew-bot")]},
    # !2: a rerun on the same head after an infra failure (no verdict) is not a round;
    # the person retried the job once.
    {"number": 2, "created_at": "2026-11-17T08:00:00Z", "merged_at": "2026-11-17T09:30:00Z",
     "reviews": [review("b1", None), review("b1", "PASS")],
     "actions": [act("retry", at="2026-11-17T09:00:00Z")]},
    # !3: an override comment and an answer on the issue; a comment after the merge is not a click.
    {"number": 3, "created_at": "2026-11-16T08:00:00Z", "merged_at": "2026-11-16T20:00:00Z",
     "reviews": [review("c1", "BLOCK"), review("c2", "BLOCK"), review("c3", "PASS")],
     "actions": [act("override", at="2026-11-16T12:00:00Z"), act("answer", at="2026-11-16T09:00:00Z"),
                 act("answer", at="2026-11-16T21:00:00Z")]},
    # !4: approved on the forge's page and through the dashboard: the same approval, once.
    {"number": 4, "created_at": "2026-11-15T08:00:00Z", "merged_at": "2026-11-15T08:30:00Z",
     "reviews": [review("d1", "PASS"), review("d1", "PASS", "unit-tests")],
     "actions": [act("approval", at="2026-11-15T08:20:00Z")], "dashboard_approvals": 1},
    # !5: approved only through the dashboard (the forge's notes miss it) and a label set by the person.
    {"number": 5, "created_at": "2026-11-14T08:00:00Z", "merged_at": "2026-11-14T13:00:00Z",
     "reviews": [review("e1", "PASS")],
     "actions": [act("label", actor="Ada", at="2026-11-14T09:00:00Z")], "dashboard_approvals": 1},
]
BY_HAND = {  # number: (rounds, hours_to_merge, person_clicks)
    1: (2, 3.0, 0), 2: (1, 1.5, 1), 3: (3, 12.0, 2), 4: (1, 0.5, 1), 5: (1, 5.0, 2)}


def test_values_by_hand():
    for mr in FIXTURE:
        got = nw.values(mr, HUMANS)
        assert (got["rounds"], got["hours_to_merge"], got["person_clicks"]) == BY_HAND[mr["number"]], mr["number"]


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_steps

    monkeypatch.setattr(ee_steps, "_data_dir", lambda: tmp_path)
    return tmp_path


def test_refresh_then_week_medians(data_dir):
    by_number = {m["number"]: m for m in FIXTURE}
    merged = [{"number": m["number"], "merged_at": m["merged_at"]} for m in FIXTURE]
    assert nw.refresh("b1", merged, lambda row: by_number[row["number"]], HUMANS, now=NOW) == 5
    got = nw.week("b1", now=NOW)
    assert "why" not in got
    assert got["rounds"]["median"] == 1 and got["rounds"]["count"] == 5
    assert got["hours_to_merge"]["median"] == 3.0
    assert got["person_clicks"]["median"] == 1
    assert got["rounds"]["items"][0] == {"number": 1, "value": 2}  # newest first
    # A second tick reads nothing again: merged merge requests do not change.
    assert nw.refresh("b1", merged, lambda row: pytest.fail("read twice"), HUMANS, now=NOW) == 0


def test_a_failed_read_waits_for_the_next_tick(data_dir):
    merged = [{"number": 7, "merged_at": "2026-11-18T10:00:00Z"}]

    def broken(row):
        raise RuntimeError("forge down")

    assert nw.refresh("b1", merged, broken, HUMANS, now=NOW) == 0
    # Listed but not read: "not read yet", never "none merged".
    assert nw.week("b1", now=NOW)["why"]["rounds"] == nw.NOT_READ
    assert nw.refresh("b1", merged, lambda row: {**FIXTURE[0], "number": 7}, HUMANS, now=NOW) == 1
    assert nw.week("b1", now=NOW)["rounds"]["count"] == 1


def test_the_gitlab_tick_lists_reads_and_keeps(data_dir, monkeypatch):
    """The GitLab branch of tick: the merged list through the merger's API call, one
    merge request read, its values kept."""
    from kirocrew_ee.issue_radar.backend import ee_merger, gitlab_client

    class Ctx:
        binding, forge_kind, project, host = "b1", "gitlab", "o/r", "gitlab.example"

    base = "projects/o%2Fr/merge_requests/5"
    answers = {
        "projects/o%2Fr/merge_requests?state=merged": [
            {"iid": 5, "created_at": "2026-11-18T06:00:00Z", "merged_at": "2026-11-18T10:00:00Z", "description": ""}],
        f"{base}/pipelines": [{"id": 11, "sha": "h1"}],
        "projects/o%2Fr/pipelines/11/jobs": [{"id": 1, "name": "ai-review-gpt", "status": "success"}],
        f"{base}/notes": [], f"{base}/resource_label_events": [], f"{base}/closes_issues": [],
    }
    asked = []

    def api(path, host, *, role, binding=None, paginate=False, **kw):
        asked.append((path, host, role, binding))
        return next(v for k, v in answers.items() if path.startswith(k))

    monkeypatch.setattr(ee_merger, "_api", api)
    monkeypatch.setattr(gitlab_client, "project_path", lambda owner, repo: f"{owner}%2F{repo}")
    assert nw.tick(Ctx, "automation", HUMANS, set(), now=NOW) == 1
    assert asked[0][1:] == ("gitlab.example", "automation", "b1")
    assert "updated_after=2026-11-05T12:00:00Z" in asked[0][0]
    assert nw.week("b1", now=NOW)["hours_to_merge"] == {"median": 4.0, "count": 1, "items": [{"number": 5, "value": 4.0}]}


def test_week_with_none_merged(data_dir):
    nw.refresh("b1", [], lambda row: {}, HUMANS, now=NOW)
    got = nw.week("b1", now=NOW)
    assert got["rounds"] is None and got["why"]["rounds"] == nw.NONE_MERGED


def test_week_before_any_tick(data_dir):
    got = nw.week("b1", now=NOW)
    assert got["hours_to_merge"] is None and got["why"]["hours_to_merge"] == nw.NOT_READ


def test_old_values_leave_the_window_and_the_file(data_dir):
    merged = [{"number": 9, "merged_at": "2026-11-10T10:00:00Z"}]  # 9 days back: kept, not in the window
    nw.refresh("b1", merged, lambda row: {**FIXTURE[0], "number": 9, "merged_at": "2026-11-10T10:00:00Z"},
               HUMANS, now=NOW)
    assert nw.week("b1", now=NOW)["rounds"] is None
    nw.refresh("b1", [], lambda row: {}, HUMANS, now=datetime(2026, 11, 30, tzinfo=timezone.utc))
    assert nw.load("b1")["items"] == {}


def test_closes_and_override():
    assert nw.closes("T5: x\n\nFixes #87, closes #3") == [3, 87]
    assert nw.is_override("/factory override review: the gpt finding is wrong")
    assert not nw.is_override("please /factory override")


# ------------------------------------------------------------- the forges' readers


def gitlab_api(answers):
    def api(path, paginate=False):
        for prefix, answer in answers.items():
            if path.startswith(prefix):
                return answer
        raise AssertionError(f"not recorded: {path}")
    return api


def test_gitlab_read():
    base = "projects/o%2Fr/merge_requests/5"
    api = gitlab_api({
        f"{base}/pipelines": [{"id": 11, "sha": "h1"}, {"id": 12, "sha": "h2"}],
        "projects/o%2Fr/pipelines/11/jobs": [
            {"id": 1, "name": "ai-review-gpt", "status": "failed", "failure_reason": "runner_system_failure",
             "user": {"username": "crew"}, "created_at": "2026-11-18T08:00:00Z"},
            {"id": 2, "name": "ai-review-gpt", "status": "success",
             "user": {"username": "ada"}, "created_at": "2026-11-18T08:10:00Z"}],
        "projects/o%2Fr/pipelines/12/jobs": [
            {"id": 3, "name": "ai-review-gpt", "status": "failed", "failure_reason": "script_failure",
             "user": {"username": "crew"}, "created_at": "2026-11-18T09:00:00Z"}],
        f"{base}/notes": [
            {"system": True, "body": "approved this merge request", "author": {"username": "ada"},
             "created_at": "2026-11-18T09:30:00Z"},
            {"system": False, "body": "/factory override review: wrong", "author": {"username": "ada"},
             "created_at": "2026-11-18T09:20:00Z"}],
        f"{base}/resource_label_events": [{"action": "add", "user": {"username": "crew"}}],
        f"{base}/closes_issues": [{"iid": 7}],
        "projects/o%2Fr/issues/7/notes": [
            {"system": False, "author": {"username": "ada"}, "created_at": "2026-11-18T07:00:00Z"},
            {"system": True, "author": {"username": "ada"}, "created_at": "2026-11-18T07:01:00Z"}],
        "projects/o%2Fr/issues/7/resource_label_events": [
            {"action": "add", "user": {"username": "ada"}, "created_at": "2026-11-17T07:00:00Z"},
            {"action": "remove", "user": {"username": "ada"}, "created_at": "2026-11-17T07:05:00Z"}],
    })
    row = {"number": 5, "created_at": "2026-11-18T06:00:00Z", "merged_at": "2026-11-18T10:00:00Z",
           "description": "Fixes #7"}
    got = nw.values(nw.gitlab_read(api, "o%2Fr", row, set()), HUMANS)
    # Rounds: h1 (PASS after an infra failure) and h2 (BLOCK). Clicks: the retry, the
    # approval, the override, the answer on #7 and the label on #7.
    assert got == {"merged_at": row["merged_at"], "rounds": 2, "hours_to_merge": 4.0, "person_clicks": 5}


def test_github_read():
    calls = []

    def gh(path, jq):
        calls.append(path)
        table = {
            "repos/o/r/pulls/5/commits": [{"sha": "h1"}],
            "repos/o/r/commits/h1/check-runs": [{"name": "ai-review-gpt", "conclusion": "success"},
                                                {"name": "ai-review-claude", "conclusion": "cancelled"}],
            "repos/o/r/actions/runs?head_sha=h1": [{"run_attempt": 2, "actor": "ada", "at": "2026-11-18T08:00:00Z"},
                                                    {"run_attempt": 1, "actor": "crew", "at": "2026-11-18T07:00:00Z"}],
            "repos/o/r/pulls/5/reviews": [{"state": "APPROVED", "actor": "ada", "at": "2026-11-18T09:00:00Z"},
                                          {"state": "COMMENTED", "actor": "ada", "at": "2026-11-18T09:00:00Z"}],
            "repos/o/r/issues/5/comments": [{"body": "/factory override x", "actor": "ada", "at": "2026-11-18T08:30:00Z"}],
            "repos/o/r/issues/5/events": [],
            "repos/o/r/issues/7/comments": [{"body": "yes", "actor": "ada", "at": "2026-11-18T07:30:00Z"}],
            "repos/o/r/issues/7/events": [{"actor": "crew", "at": "2026-11-18T07:00:00Z"}],
        }
        for prefix, answer in table.items():
            if path.startswith(prefix):
                return answer
        raise AssertionError(f"not recorded: {path}")

    row = {"number": 5, "created_at": "2026-11-18T06:00:00Z", "merged_at": "2026-11-18T10:00:00Z",
           "description": "Closes #7"}
    got = nw.values(nw.github_read(gh, "o/r", row, {5}), HUMANS)
    # Rounds: h1. Clicks: the rerun, the approval (the dashboard's is the same one), the override, the answer.
    assert got == {"merged_at": row["merged_at"], "rounds": 1, "hours_to_merge": 4.0, "person_clicks": 4}


def test_a_list_that_is_not_a_list_fails_the_read():
    with pytest.raises(ValueError):
        nw.gitlab_read(lambda path, paginate=False: {"message": "403"}, "o%2Fr", {"number": 5}, set())


def test_tick_waits_ten_minutes(data_dir, monkeypatch):
    class Ctx:
        binding, forge_kind, project, host = "b1", "github", "o/r", "github.com"

    nw._save("b1", {"version": nw.VERSION, "read_at": "2026-11-19T11:55:00Z", "items": {}})
    assert nw.tick(Ctx, "automation", HUMANS, set(), now=NOW) is None


def test_a_description_naming_many_issues_reads_five_of_them():
    """A description can name any number of issues; each costs forge calls, so both
    readers follow the lowest CLOSES_READ only."""
    many = " ".join(f"Fixes #{i}" for i in range(100, 1100))
    row = {"number": 5, "created_at": "2026-11-18T06:00:00Z", "merged_at": "2026-11-18T10:00:00Z", "description": many}
    seen = []

    def api(path, paginate=False):
        seen.append(path)
        return []

    nw.gitlab_read(api, "o%2Fr", row, set())
    issues = {p.split("/issues/")[1].split("/")[0] for p in seen if "/issues/" in p}
    assert issues == {str(i) for i in range(100, 100 + nw.CLOSES_READ)}

    asked = []

    def gh(path, jq):
        asked.append(path)
        return []

    nw.github_read(gh, "o/r", row, set())
    issues = {p.split("/issues/")[1].split("/")[0] for p in asked if "/issues/" in p}
    assert issues == {"5", *(str(i) for i in range(100, 100 + nw.CLOSES_READ))}


def test_failed_reads_count_against_the_per_tick_cap(data_dir):
    """A forge that refuses every read does not make the tick try the whole backlog."""
    merged = [{"number": n, "merged_at": "2026-11-18T10:00:00Z"} for n in range(1, 26)]
    tried = []

    def refused(row):
        tried.append(row["number"])
        raise RuntimeError("429")

    assert nw.refresh("b1", merged, refused, HUMANS, now=NOW) == 0
    assert len(tried) == nw.PER_TICK


def test_github_merged_reads_past_the_first_page():
    """A merge in the window on page two is found; paging stops at an update before it."""
    since = datetime(2026, 11, 5, tzinfo=timezone.utc)
    newer = [{"number": 1000 - i, "merged_at": None, "created_at": "2026-11-18T00:00:00Z",
              "updated_at": "2026-11-18T00:00:00Z"} for i in range(100)]
    page2 = [{"number": 7, "merged_at": "2026-11-10T00:00:00Z", "created_at": "2026-11-09T00:00:00Z",
              "updated_at": "2026-11-10T00:00:00Z"},
             *({"number": 600 - i, "merged_at": None, "created_at": "2026-10-01T00:00:00Z",
                "updated_at": "2026-10-02T00:00:00Z"} for i in range(99))]
    pages = []

    def gh(path, jq):
        page = int(path.rsplit("page=", 1)[1])
        pages.append(page)
        if page not in (1, 2):
            pytest.fail(f"page {page} read")
        return {1: newer, 2: page2}[page]

    assert [r["number"] for r in nw.github_merged(gh, "o/r", since)] == [7]
    assert pages == [1, 2]


def test_a_merged_list_that_fails_waits_ten_minutes_and_is_not_none_merged(data_dir, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_merger

    class Ctx:
        binding, forge_kind, project, host = "b1", "github", "o/r", "github.com"

    calls = []

    def down(path, jq, **kw):
        calls.append(path)
        raise RuntimeError("502")

    monkeypatch.setattr(ee_merger, "_gh", down)
    with pytest.raises(RuntimeError):
        nw.tick(Ctx, "automation", HUMANS, set(), now=NOW)
    assert nw.week("b1", now=NOW)["why"]["rounds"] == nw.NOT_READ  # not "none merged"
    assert nw.tick(Ctx, "automation", HUMANS, set(), now=NOW) is None and len(calls) == 1

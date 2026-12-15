"""#608: the tiles and labels name what they count.

Each test is one line of the issue's "What we want": the same days for counts and money, a
person's messages and steps only, review-only rows apart, the Rework tile, the stage names, and
the runs of one issue without `&repo=` and in pages.
"""

from __future__ import annotations

import asyncio
import json
import time
import types
from pathlib import Path

import pytest

from backend import collect, common, metrics
from test_github import routes  # noqa: F401 - the fixture

DAY = 86400
NOW = 1796400000.0  # a fixed now: 2026-12-04 16:00 UTC


def _att(i, end, credits, **kw):
    a = {"id": f"a{i}", "ts": end - 60, "end": end, "source": "session", "slot": "crew-c_1", "session": "s",
         "agent": "", "model": "m", "credits": credits, "metered": True, "agent_ms": 60_000, "outcome": "end_turn",
         "issue": 7, "mr": None, "stage": "Implement", "attribution": "radar", "human": False}
    return {**a, **kw}


def _review(i, end, credits, mr=9, issue=7, agent="ai-review-gpt", **kw):
    return {**_att(i, end, credits, source="ci", slot=f"ci:{agent}", agent=agent, issue=issue, mr=mr,
                   stage=common.REVIEW_CI_STAGE, attribution="ci"), **kw}


# --- the same days for counts and money ------------------------------------------------------


def test_counts_and_money_cover_the_days_from_the_first_gateway_turn():
    # 30-day window; the gateway's records start 8 days ago, the code host's merges 30 days ago.
    local = {"attempts": [_att(n, NOW - (7 - n) * DAY - 3600, 100.0) for n in range(8)]}  # $2 a day at 0.02
    mrs = {str(n): {"iid": n, "issue": n, "merged": NOW - n * 3 * DAY - 7200, "updated": NOW - n * 3 * DAY}
           for n in range(1, 10)}  # merged 3, 6, ... 27 days ago: two in the last 8 days
    forge = {"issues": {}, "mrs": mrs, "attempts": [_review(90, NOW - 20 * DAY, 50.0)], "error": "", "forge": "gitlab"}
    m = metrics.build(local, forge, window_days=30, now=NOW, usd_per_credit=0.02)
    k = m["kpis"]
    first = NOW - 7 * DAY - 3600 - 60                       # the first gateway turn's start
    assert k["active_days"] == 8 and k["covered_since"] == first - first % DAY   # its UTC midnight
    assert k["window_since"] < k["covered_since"]
    assert k["merged_mrs"] == 2                        # not the 9 of 30 days
    assert k["usd"] == pytest.approx(16.0)             # the review run 20 days ago is not in it
    assert k["usd_per_merged_mr"] == pytest.approx(8.0)
    assert k["last7_days"] == 7 and k["last7_usd"] == pytest.approx(14.0)
    assert len(m["daily"]["stage"]) == 30              # the chart still shows every day of the window


def test_one_picked_day_is_not_cut_again():
    local = {"attempts": [_att(1, NOW - 3600, 10.0)]}
    day = metrics._day(NOW - 3600, metrics.zone(None))
    m = metrics.build(local, None, window_days=7, now=NOW, day=day)
    assert m["kpis"]["covered_since"] == m["since"]


# --- a person's messages and steps ---------------------------------------------------------------


def _ev(seq, typ, t, **data):
    return {"type": typ, "seq": seq, "time": int(t * 1000), "src": "gateway", "data": data}


def _home(tmp_path: Path, events: list[dict]) -> Path:
    home = tmp_path / "crew"
    path = home / "crew-log/sessions/s1-aa/log.jsonl"
    path.parent.mkdir(parents=True)
    head = {"type": "session", "version": 1, "id": "s1", "agent": "kirocrew", "slot": "chat-1", "cwd": "/w"}
    path.write_text("".join(json.dumps(r) + "\n" for r in [head, *events]))
    return home


def test_a_message_is_a_persons_only_when_its_turn_actor_is_user(tmp_path):
    t = time.time() - 3600
    events = []
    for turn, actor in enumerate(("user", "crew", "gateway", "user", None), start=1):
        base = t + turn * 60
        events.append(_ev(turn * 3, "message/received", base, turn=turn, role="user", source="dashboard",
                          text=f"message {turn}"))
        events.append(_ev(turn * 3 + 1, "turn/started", base, turn=turn, **({"actor": actor} if actor else {})))
        events.append(_ev(turn * 3 + 2, "turn/completed", base + 10, turn=turn, stop_reason="end_turn",
                          duration_ms=10_000, credits=1.0))
    got = collect.collect(home=_home(tmp_path, events), days=1)
    # turns 1 and 4 a person started; 2 (the radar's wake) and 3 (the gateway) are not; 5 has no
    # actor (an older log) and keeps the text rule.
    assert len(got["human_messages"]) == 3
    assert [a["human"] for a in sorted(got["attempts"], key=lambda a: a["ts"])] == [True, False, False, True, True]


def test_the_code_host_counts_approvals_and_overrides_only():
    assert common.human_step("approved this merge request", system=True)
    assert not common.human_step("added 1 commit", system=True)
    assert common.human_step("/factory override ai-review abc owner-decision: keep the text")
    assert common.human_step("For the owner:\n/factory override ai-review abc false-positive: wrong")
    assert not common.human_step("Approved at abc by the agent on the owner's behalf")
    assert not common.human_step("see /factory override in the docs")


def test_a_newline_heavy_comment_is_read_in_linear_time():
    # Review of !665, round 3: `\s*` at each line start crossed the newlines after it, so a
    # comment of many empty lines took quadratic time; the match is now line-local.
    body = "\n" * 200_000 + "x"
    t = time.monotonic()
    assert not common.human_step(body)
    assert time.monotonic() - t < 1.0
    assert common.human_step("For the owner:\n  \t/factory override ai-review abc infra-failure: job")


def test_an_override_after_a_long_preamble_still_counts_once_its_note_is_kept():
    # Review of !665: a kept note is cut to its head, so the answer is read from the whole body.
    from backend import mrstore
    body = "For the owner: " + "the review is wrong about the note text, see the thread. " * 3 \
        + "\n/factory override ai-review abc false-positive: wrong"
    assert len(body.split("/factory")[0]) > mrstore.MAX_NOTE_BODY
    kept = mrstore.trim({"notes": [{"body": body, "system": False},
                                   {"body": "x" * 200, "system": False},
                                   {"body": "approved this merge request", "system": True}]})["notes"]
    assert all(len(n["body"]) <= mrstore.MAX_NOTE_BODY for n in kept)
    assert [mrstore.is_human(n) for n in kept] == [True, False, True]
    assert [mrstore.is_human(dict(n)) for n in json.loads(json.dumps(kept))] == [True, False, True]


def test_a_store_of_schema_2_keeps_its_usage_records_and_reads_its_merge_requests_again(tmp_path):
    # Review of !665: a store of 2 holds notes cut before the new rule judged them, and GitHub's
    # human times counted by the old rule; reading its MRs again counts them by the new one.
    from backend import mrstore
    st = mrstore.Store("http://gl", "team/app")
    st.path.parent.mkdir(parents=True, exist_ok=True)
    st.path.write_text(json.dumps({"schema": 2, "base": "http://gl", "project": "team/app",
                                   "mrs": {"1": {"iid": 1, "human_ts": [1.0]}}, "usage": {"55": [{"credits": 2.0}]},
                                   "complete_from": "2026-11-01T00:00:00Z", "newest": "2026-12-01T00:00:00Z"}))
    got = mrstore.Store.load("http://gl", "team/app")
    assert got.usage == {"55": [{"credits": 2.0}]}
    assert got.mrs == {} and got.complete_from is None and got.newest is None
    got.save()
    assert json.loads(st.path.read_text())["schema"] == mrstore.SCHEMA == 3


@pytest.mark.parametrize("rec,timed_out", [
    ({"exit_code": 124}, True), ({"exit_code": 143}, True), ({"exit_code": 0, "stop_reason": "timeout"}, True),
    ({"exit_code": 1, "stop_reason": "cancelled"}, True), ({"exit_code": 0}, False), ({"exit_code": 1}, False),
])
def test_a_review_run_the_timeout_cut_is_timed_out(rec, timed_out):
    a = common.ci_attempt({**rec, "credits": 1.0, "metered": True, "_step": "review"},
                          {"id": 5, "name": "ai-review-gpt"}, 7, 9)
    assert a["timed_out"] is timed_out


# --- review-only rows -----------------------------------------------------------------------------


def test_rows_with_review_runs_only_are_apart_and_out_of_counts_and_tiers():
    local = {"attempts": [_att(n, NOW - 3600 - n, c, issue=n) for n, c in ((1, 10.0), (2, 20.0), (3, 30.0))]}
    issues = {str(n): {"title": "t", "state": "open", "tier": "T2", "url": "", "mrs": []} for n in (1, 2, 3, 4, 5)}
    forge = {"issues": issues, "mrs": {}, "error": "", "forge": "gitlab",
             "attempts": [_review(40, NOW - 3000, 0.5, issue=4, mr=40), _review(50, NOW - 3000, 0.3, issue=5, mr=50),
                          _review(10, NOW - 3000, 2.0, issue=1, mr=10)]}
    m = metrics.build(local, forge, window_days=1, now=NOW)
    rows = {r["issue"]: r for r in m["issues"] if r["issue"] is not None}
    assert [n for n, r in rows.items() if r["review_only"]] == [4, 5]
    assert not rows[1]["review_only"] and rows[1]["review_runs"] == 1
    assert m["kpis"]["issues"] == 3 and m["kpis"]["review_only_issues"] == 2
    (t2,) = m["tiers"]
    # 12 (10 + its review run), 20, 30: the median is 20; with the cents of #4 and #5 it would be 12.
    assert t2["issues"] == 3 and t2["median_credits"] == 20.0
    assert not rows[4]["runaway"] and not rows[5]["runaway"]


# --- the Rework tile ------------------------------------------------------------------------------


def test_rework_is_the_review_rounds_after_the_first_and_the_crews_fixes():
    local = {"attempts": [_att(1, NOW - 9000, 20.0),
                          _att(2, NOW - 5000, 6.0, stage="Review fixes"),     # fixed a review finding
                          _att(3, NOW - 4000, 1.0, stage="Waiting for CI")]}
    forge = {"issues": {}, "mrs": {}, "error": "", "forge": "gitlab", "attempts": [
        _review(10, NOW - 8000, 5.0), _review(11, NOW - 8000, 4.0, agent="ai-review-claude"),   # round 1
        _review(12, NOW - 4500, 5.0), _review(13, NOW - 4500, 4.0, agent="ai-review-claude"),   # round 2
        _review(14, NOW - 3000, 5.0, timed_out=True),                                          # round 3, one
        _review(20, NOW - 3000, 7.0, mr=20, issue=8)]}                                         # another MR's first
    k = metrics.build(local, forge, window_days=1, now=NOW, usd_per_credit=1.0)["kpis"]
    assert k["rework_review_usd"] == 14.0 and k["rework_crew_usd"] == 6.0 and k["rework_usd"] == 20.0
    m = metrics.build(local, forge, window_days=1, now=NOW, usd_per_credit=1.0)
    row = next(r for r in m["issues"] if r["issue"] == 7)
    assert (row["review_runs"], row["review_rounds"], row["review_timed_out"]) == (5, 3, 1)


# --- the stage names ------------------------------------------------------------------------------


def test_the_stages_say_what_ran():
    assert common.ci_stage({"name": "ai-review-gpt-5-6-sol", "stage": "test"}) == "AI review (CI)"
    assert common.ci_stage({"name": "factory-replay-review", "stage": "factory"}) == "Replay (CI)"
    assert common.ci_stage({"name": "lint", "stage": "check"}) == "CI: check"
    assert collect.RADAR_STAGE["awaiting-ci"] == "Waiting for CI"
    # The stage is named when a run is read from its usage record, so older runs read again
    # (nothing keeps a stage on disk) are named the new way too.
    job = {"id": 5, "name": "ai-review-gpt-5-6-sol", "stage": "test"}
    a = common.ci_attempt({"credits": 1.0, "metered": True, "exit_code": 0, "finished_at_ms": (NOW - 60) * 1000},
                          job, 7, 9)
    local = {"attempts": [_att(1, NOW - 3600, 1.0)]}
    stages = {r["key"] for r in metrics.build(local, {"attempts": [a], "issues": {}, "mrs": {}},
                                              window_days=1, now=NOW)["breakdown"]["stage"]}
    assert stages == {"Implement", "AI review (CI)"}


def test_memory_consolidation_rows_are_named_so(tmp_path):
    home = tmp_path / "crew"
    at = time.gmtime(time.time() - 600)
    shard = home / f"usage/tokens/{time.strftime('%Y-%m-%d', at)}.jsonl"  # the shard of the row's own day
    shard.parent.mkdir(parents=True)
    iso = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", at)
    shard.write_text(json.dumps({"_type": "tokens", "ts": iso, "slot": "_consolidate", "credits": 2.0,
                                 "duration_ms": 5000}) + "\n")
    (a,) = collect.collect(home=home, days=1)["attempts"]
    assert (a["stage"], a["source"]) == ("Memory consolidation", "background")


# --- the runs of one issue ------------------------------------------------------------------------


@pytest.fixture
def route(routes, monkeypatch):  # noqa: F811 - test_github's fixture stubs kiro_crew, so CI runs this
    monkeypatch.setattr(routes.time, "time", lambda: NOW)
    data = {"local": [_att(n, NOW - 1000 + n, 1.0, issue=568, repo="calc") for n in range(5)]
                     + [_att(9, NOW - 900, 1.0, issue=12, repo="app")],
            "forge": []}
    monkeypatch.setattr(routes, "_gather", lambda *a, **k: (
        {"attempts": data["local"]}, {"attempts": data["forge"], "mrs": {}}, {}))

    def answer(query):
        resp = asyncio.run(routes.attempts(types.SimpleNamespace(query=query), types.SimpleNamespace(storage=None)))
        return resp.status, json.loads(resp.body)

    return routes, answer, data


def test_a_bare_number_names_the_one_repository_that_has_it_and_the_runs_come_in_pages(route, monkeypatch):
    routes, answer, _data = route
    status, got = answer({"issue": "568", "days": "1"})
    assert status == 200 and got["total"] == 5 and got["pages"] == 1
    monkeypatch.setattr(routes, "MAX_RUNS", 2)
    pages = [answer({"issue": "568", "days": "1", "page": str(p)})[1] for p in (1, 2, 3, 4)]
    assert [[a["id"] for a in p["attempts"]] for p in pages] == [["a3", "a4"], ["a1", "a2"], ["a0"], []]
    assert pages[0]["pages"] == 3 and all(p["total"] == 5 for p in pages)


def test_a_number_two_repositories_have_needs_the_repo_parameter(route):
    _routes, answer, data = route
    data["local"].append(_att(20, NOW - 800, 1.0, issue=568, repo="app"))
    status, got = answer({"issue": "568", "days": "1"})
    assert status == 400 and got["code"] == "repo_needed" and got["repos"] == ["app", "calc"]
    assert "&repo=" in got["error"]
    status, got = answer({"issue": "calc:568", "days": "1"})
    assert status == 200 and got["total"] == 5


def test_the_runs_of_a_row_start_where_the_summarys_days_start(route):
    # Review of !665: a code-host run from before the gateway's first record is not listed, as
    # the summary does not count it.
    _routes, answer, data = route
    data["forge"] += [{**_review(30, NOW - 3 * DAY, 2.0, issue=568), "repo": "calc"},
                      {**_review(31, NOW - 950, 2.0, issue=568), "repo": "calc"}]
    status, got = answer({"issue": "568", "days": "7"})
    assert status == 200 and sorted(a["id"] for a in got["attempts"]) == ["a0", "a1", "a2", "a3", "a31", "a4"]

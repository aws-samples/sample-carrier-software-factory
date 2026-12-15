"""Issue #79, slice 1: the screens read what a merger REPORTS, from any merger.

``ee_merger_report`` is the one reader. The factory's merger (a ``command`` step)
writes ``report`` in its last output line, the built-in merger in its result; the
step runner keeps it in the run record. Fixtures only: no forge is called.
"""

from __future__ import annotations

import json

import pytest

from kirocrew_ee.issue_radar.backend import ee_design, ee_merger_report, ee_needs_you, ee_repo_state, ee_steps, provider, store

from .test_ee_design_progress import BRANCH, _design
from .test_ee_design_progress import _get as _design_view
from .test_ee_needs_you import HEAD58, HEAD61, HOST, KEY, Ledgers, Repo, _at, _issue, _pull, _root  # noqa: F401
from .test_ee_repo_state import Stand, app_data  # noqa: F401 - app_data is a fixture
from .test_ee_setup_routes import gw  # noqa: F401 - gw is a fixture
from .test_merger import (
    GH,
    GH_GREEN,
    GH_JENKINS,
    HEAD,
    JENKINS_OK,
    FakeGitHub,
    FakeGitLab,
    _ctx,
    _gh_review,
    _github,
    _gitlab,
    _roles,
    _run,
    needs_jq,
    needs_jq_fixture,  # noqa: F401 - the fixture behind needs_jq
)

#: The example of the contract (c1-report-contract.md), with full commit ids.
EXAMPLE = {
    "version": 1, "default_branch": "main",
    "waiting": [{"number": 20, "head": "a" * 40, "target": "main", "reason": "approval",
                 "url": f"https://{HOST}/northwind/storefront/-/merge_requests/20", "title": "Add a glossary page"}],
    "merged": [{"number": 18, "head": "b" * 40, "target": "feature/glossary", "merge_commit": "c" * 40,
                "closes": [25], "by": "ee-merger", "at": "2026-11-12T03:49:17Z"}],
}


#: A merge request no crew can clear (#100), as the factory's merger reports it.
BLOCKED = {"number": 21, "head": "e" * 40, "target": "main", "kind": "infra",
           "text": "check not green: ai-review-m-one=review infra failure: failed twice, see the job's log (T2: tier::2)",
           "url": f"https://{HOST}/northwind/storefront/-/merge_requests/21", "title": "Retry the reviews"}


def _waiting(number, head, target="main", **more):
    return {"number": number, "head": head, "target": target, "reason": "approval",
            "url": f"https://{HOST}/northwind/storefront/-/merge_requests/{number}", "title": f"Change {number}", **more}


def _done(number, head, target="main", closes=(), at="", **more):
    return {"number": number, "head": head, "target": target, "merge_commit": None, "closes": list(closes),
            "by": "factory-merger", "at": at, **more}


def _report(waiting=(), merged=(), **more):
    return {"version": 1, "default_branch": "main", "waiting": list(waiting), "merged": list(merged), **more}


def _ran(report=None, *, kind="command", outcome="ok", ended_at="2026-11-07T23:59:00Z", **more):
    """A merger run as the step runner records it."""
    rec = {"outcome": outcome, "summary": "", **more}
    if report is not None:
        ee_steps._keep_report(rec, {"report": report})
    ee_steps._append_run({"run_id": ee_steps.new_run_id(), "binding": "storefront", "step": "merger", "kind": kind,
                          "ended_at": ended_at, **rec})


@pytest.fixture
def factory(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    """northwind/storefront on a factory install: the merger is a ``command`` step."""
    monkeypatch.setattr(ee_needs_you, "_LIST_READS", {})  # which lists were read again, and when
    return Repo(Stand(tmp_path, monkeypatch), monkeypatch, step="command")


# ------------------------------------------------------------- the reader


def test_the_contracts_example_is_read_as_it_is_written():
    # A merger older than #100 has no `blocked`: it is read as an empty list.
    assert ee_merger_report.clean(EXAMPLE) == {**EXAMPLE, "blocked": []}
    assert ee_merger_report.of({"report": EXAMPLE}) == {**EXAMPLE, "blocked": []}
    with_blocked = {**EXAMPLE, "blocked": [BLOCKED]}
    assert ee_merger_report.clean(with_blocked) == with_blocked


def test_a_blocked_entry_that_is_not_of_the_contracts_shape_is_left_out():
    # #100: only the kinds a person fixes, with the merger's refusal as one line of plain text.
    report = ee_merger_report.clean(_report(blocked=[
        BLOCKED, {**BLOCKED, "kind": "approval"}, {**BLOCKED, "kind": None}, {**BLOCKED, "text": ""},
        {**BLOCKED, "head": "abc"}, {**BLOCKED, "number": 0}, "x",
        {**BLOCKED, "number": 22, "kind": "forge", "text": "merge refused\n<b>by</b>" + "x" * 400,
         "url": "javascript:alert(1)"},
        {**BLOCKED, "number": 23, "kind": "setup"}]))
    assert [(e["number"], e["kind"]) for e in report["blocked"]] == [(21, "infra"), (22, "forge"), (23, "setup")]
    assert report["blocked"][1]["url"] == "" and "\n" not in report["blocked"][1]["text"]
    assert len(report["blocked"][1]["text"]) == 300
    assert ee_merger_report.clean(_report(blocked={"x": 1}))["blocked"] == []


@pytest.mark.parametrize("value", [
    None, "report", [], {}, {"version": "1", "waiting": [], "merged": []}, {"version": True, "waiting": [], "merged": []},
    {"version": 1}, {"version": 1, "waiting": []}, {"version": 1, "merged": []},  # a list left out: it did not look
    {"version": 1, "waiting": {}, "merged": []},
])
def test_what_is_not_a_report_is_no_report(value):
    assert ee_merger_report.clean(value) is None


def test_a_version_this_build_does_not_know_is_kept_as_only_that():
    assert ee_merger_report.clean({**EXAMPLE, "version": 2}) == {"version": 2}
    assert ee_merger_report.of({"report": {**EXAMPLE, "version": 2}}) is None


def test_an_entry_that_is_not_of_the_contracts_shape_is_left_out_and_text_is_cleaned():
    good = EXAMPLE["waiting"][0]
    report = ee_merger_report.clean(_report(
        waiting=[good, "x", {**good, "number": "20"}, {**good, "number": True}, {**good, "number": 0},
                 {**good, "head": "abc1234"}, {**good, "head": None}, {**good, "target": ""},
                 {**good, "target": "main\nx"}, {**good, "reason": None},
                 {**good, "number": 21, "url": "javascript:alert(1)", "title": "A\x00 <b>title</b>\n" + "x" * 400},
                 {**good, "number": 22, "url": "http://plain.example/x", "reason": "something new"}],
        merged=[_done(18, "b" * 40, closes=[25, "26", True, -1, 25]), _done(19, "short"), {"number": 30},
                _done(31, "d" * 64, merge_commit="nope", at="yesterday", by=["x"])],
        default_branch="main\nfeature"))
    assert [e["number"] for e in report["waiting"]] == [20, 21, 22]
    assert report["waiting"][1]["url"] == "" and report["waiting"][2]["url"] == ""  # only a plain https address
    assert "\n" not in report["waiting"][1]["title"] and "\x00" not in report["waiting"][1]["title"]
    assert len(report["waiting"][1]["title"]) == 300 and report["waiting"][2]["reason"] == "something new"
    assert [(e["number"], e["closes"]) for e in report["merged"]] == [(18, [25]), (31, [])]
    assert report["merged"][1] == {"number": 31, "head": "d" * 64, "target": "main", "merge_commit": None,
                                   "closes": [], "by": "", "at": ""}
    assert report["default_branch"] == ""


def test_a_long_report_is_cut_to_what_a_run_can_look_at():
    many = [_waiting(n, "a" * 40) for n in range(1, 400)]
    report = ee_merger_report.clean(_report(waiting=many, merged=[_done(n, "b" * 40) for n in range(1, 400)]))
    assert (len(report["waiting"]), len(report["merged"])) == (ee_merger_report.ENTRIES_MAX, ee_merger_report.ENTRIES_MAX)


def test_the_step_runner_keeps_the_report_of_a_command_and_of_a_builtin(monkeypatch):
    kept: dict = {}
    ee_steps._keep_report(kept, {"summary": "x", "actions": [], "report": EXAMPLE})
    assert kept == {"report": {**EXAMPLE, "blocked": []}}
    kept = {}
    ee_steps._keep_report(kept, {"summary": "x", "report": "merged everything"})  # not a report: nothing kept
    ee_steps._keep_report(kept, {"summary": "x"})
    assert kept == {}
    # a built-in step's result goes the same way
    monkeypatch.setitem(ee_steps._builtins, "merger", lambda _ctx: {"summary": "s", "report": EXAMPLE, "x": 1})
    ctx = {"run_id": "r_1", "binding": "storefront", "step": "merger", "forge_kind": "gitlab", "host": HOST,
           "project": "northwind/storefront", "default_branch": "main", "sha": "a" * 40}
    out = ee_steps._run_builtin(ctx, {"kind": "builtin"}, None)
    assert out["report"] == {**EXAMPLE, "blocked": []} and "x" not in out


def test_latest_is_the_newest_run_that_reports(factory):
    assert ee_merger_report.latest("storefront") == ("no_runs", None, "")
    assert ee_merger_report.latest(None) == ("no_runs", None, "")
    _ran(None, summary="merged !14@fcd54560")  # the factory's merger before it reports
    assert ee_merger_report.latest("storefront") == ("none", None, "")
    _ran(_report(waiting=[_waiting(20, "a" * 40)]), ended_at="2026-11-08T00:01:00Z")
    state, report, when = ee_merger_report.latest("storefront")
    assert (state, when, [e["number"] for e in report["waiting"]]) == ("ok", "2026-11-08T00:01:00Z", [20])
    _ran(None, outcome="failed", ended_at="2026-11-08T00:02:00Z")  # a run that failed before it could look
    assert ee_merger_report.latest("storefront")[0:3:2] == ("ok", "2026-11-08T00:01:00Z")
    _ran(_report(waiting=[_waiting(21, "b" * 40)]), outcome="failed", ended_at="2026-11-08T00:02:30Z")
    assert ee_merger_report.latest("storefront")[1]["waiting"][0]["number"] == 20  # a failed run says nothing
    _ran({"version": 7, "items": []}, ended_at="2026-11-08T00:03:00Z")
    assert ee_merger_report.latest("storefront") == ("unknown_version", None, "")
    _ran(None, ended_at="2026-11-08T00:04:00Z")  # the newest run that ended well decides
    assert ee_merger_report.latest("storefront") == ("none", None, "")
    _ran(None, kind="builtin", ended_at="2026-11-08T00:05:00Z")  # the app's own merger, before it reported
    assert ee_merger_report.latest("storefront") == ("words", None, "")
    for minute in range(6, 6 + ee_merger_report.RUNS_LOOKED_AT):
        _ran(_report(), outcome="refused", ended_at=f"2026-11-08T00:{minute:02d}:00Z")
    assert ee_merger_report.latest("storefront") == ("failed", None, "")


# ------------------------------------------------------- the Approve row


def test_the_approve_row_comes_from_waiting_on_a_factory_install(factory, monkeypatch):
    """Seen live: with the factory's merger no row ever came on GitLab (no notes of
    the built-in merger, and GitLab's list row carries no checks state)."""
    factory.cache([_issue(129, "Show the version", "tier::1")],
                  [_pull(58, "Show the app version in the footer", HEAD58, checks=None, checks_counts=None,
                         body="Fixes #129"),
                   _pull(61, "Green but not named by the merger", HEAD61),
                   _pull(62, "Named at another head", "c" * 40),
                   _pull(64, "Waits for something else", "f" * 40)])
    _ran(_report(waiting=[
        {**_waiting(58, HEAD58), "title": "Fix a typo", "url": f"https://{HOST}/someone/else/-/merge_requests/1"},
        _waiting(62, "d" * 40), _waiting(63, "e" * 40, title="Not in the cached list"),
        {**_waiting(64, "f" * 40), "reason": "open thread"}]))
    monkeypatch.setattr(ee_needs_you, "_read_list_again", lambda *_a: False)  # tested below, with the list
    out, groups = factory.get()
    rows = groups["approve"]
    # !63 is not in the cached list: no row is made from the report's own words
    assert [(r["kind"], r["ref"]["number"], r["action"]["type"]) for r in rows] == [("approve", 58, "approve")]
    # the title and the address are the forge's (the cached list's), never the report's
    assert rows[0]["title"] == "Show the app version in the footer"
    assert rows[0]["approve"]["url"] == f"https://{HOST}/northwind/storefront/-/merge_requests/58"
    assert rows[0]["approve"]["head_sha"] == HEAD58 and rows[0]["closes"] == 129  # what the Approve route is sent
    # GitLab's list row carries no checks: the merger named it ready but for an approval, so they passed
    assert rows[0]["approve"]["checks"] == {"passed": 0, "total": 0, "state": "success"}
    assert out["merger_report"] == "ok" and out["stale"] is False  # the default branch: from the report
    # !62 (another head in the list) and !63 wait without a row yet: counted, and said
    assert out["counts"]["pulls"] == 3 and out["waiting_unlisted"] == 2


# ------------------------------------------------------- the Fix row (#100)


def test_the_fix_row_comes_from_blocked_at_the_head_the_merger_judged(factory, monkeypatch):
    factory.cache([], [_pull(58, "Show the app version in the footer", HEAD58),
                       _pull(61, "Judged at another head", HEAD61)])
    _ran(_report(blocked=[
        {**BLOCKED, "number": 58, "head": HEAD58, "title": "Not the forge's title",
         "url": f"https://{HOST}/someone/else/-/merge_requests/1"},
        {**BLOCKED, "number": 61, "head": "c" * 40, "kind": "forge"},
        {**BLOCKED, "number": 63, "head": "d" * 40}]))  # not in the cached list
    monkeypatch.setattr(ee_needs_you, "_read_list_again", lambda *_a: False)
    out, groups = factory.get()
    rows = groups["fix"]
    assert [(r["kind"], r["ref"], r["action"]["type"]) for r in rows] == [
        ("fix", {"type": "pull", "number": 58}, "fix")]
    assert rows[0]["title"] == "Show the app version in the footer"  # the forge's, never the report's
    assert rows[0]["fix"] == {"kind": "infra", "head_sha": HEAD58,
                              "url": f"https://{HOST}/northwind/storefront/-/merge_requests/58"}
    assert "failed twice" in rows[0]["reason"]
    assert out["counts"]["fix"] == 1 and list(groups) == ["fix"]


def test_an_older_merger_without_blocked_gives_no_fix_row(factory, monkeypatch):
    factory.cache([], [_pull(58, "Show the app version in the footer", HEAD58)])
    _ran(_report())
    monkeypatch.setattr(ee_needs_you, "_read_list_again", lambda *_a: False)
    out, groups = factory.get()
    assert "fix" not in groups and out["counts"]["fix"] == 0


def test_a_change_has_one_row_whatever_else_could_name_it(factory, tmp_path):
    """The cached list would name !61 (green, into the default branch) and the old
    notes !62: with a report neither is asked."""
    wt = tmp_path / "wt"
    wt.mkdir()
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    factory.cache([], [_pull(58, "A", HEAD58), _pull(61, "B", HEAD61), _pull(62, "C", "c" * 40, checks="failure")])
    assert [r["ref"]["number"] for r in factory.get()[1]["approve"]] == [58, 61]  # no report yet: the cached list
    _ran(_report(waiting=[_waiting(58, HEAD58)]), summary="!62: no human approval on the head commit")
    rows = factory.get()[1]["approve"]
    assert [r["ref"]["number"] for r in rows] == [58]
    _ran(_report())  # the merger looked and nothing waits for an approval
    assert factory.get()[1] == {}


def test_the_persons_approval_takes_the_row_away_until_the_merger_says_it_still_waits(factory):
    factory.cache([], [_pull(58, "A", HEAD58)])
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2026-11-07T23:59:00Z")
    assert [r["ref"]["number"] for r in factory.get()[1]["approve"]] == [58]
    ee_needs_you.remember_approval("northwind", "storefront", 58, HEAD58, _root())
    assert factory.get()[1] == {}
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2099-01-01T00:00:00Z")  # a later run: still not counted
    assert [r["ref"]["number"] for r in factory.get()[1]["approve"]] == [58]


def test_the_approve_row_on_github(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    key = provider.key_from_parts("octo", "shop", "github", "github.com")
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    monkeypatch.setattr(ee_needs_you, "_read_counts", lambda *_a: {"changed_files": 1, "additions": 2, "deletions": 0})
    monkeypatch.setattr(ee_needs_you, "_read_evidence", lambda *_a: {"reviews": [], "shot_count": 0, "shots": []})
    report = ee_merger_report.clean(_report(waiting=[
        {**_waiting(7, HEAD58), "url": "https://github.com/octo/shop/pull/7", "title": "Add the glossary"}]))
    waiting = {e["number"]: e for e in report["waiting"]}
    pulls = [{**_pull(7, "Add the glossary", HEAD58, checks="running"), "url": "https://github.com/octo/shop/pull/7"},
             _pull(8, "Green, not named", HEAD61)]
    rows = ee_needs_you._approve_rows(key, root, pulls, {}, [], set(), None, "2026-11-07T23:59:00Z", "main", False, "",
                                      None, waiting)
    assert [(r["kind"], r["ref"], r["approve"]["head_sha"], r["approve"]["url"]) for r in rows] == [
        ("approve", {"type": "pull", "number": 7}, HEAD58, "https://github.com/octo/shop/pull/7")]


def test_a_merger_that_does_not_report_is_said_so_and_the_old_ways_still_give_one_row(factory, tmp_path):
    wt = tmp_path / "wt"
    wt.mkdir()
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    factory.cache([], [_pull(58, "A", HEAD58)])
    assert factory.get()[0]["merger_report"] == "no_runs"
    _ran(None)
    out, groups = factory.get()
    assert out["merger_report"] == "none" and [r["ref"]["number"] for r in groups["approve"]] == [58]
    _ran({"version": 2, "waiting": [_waiting(61, HEAD61)], "merged": []})
    out, groups = factory.get()
    assert out["merger_report"] == "unknown_version" and [r["ref"]["number"] for r in groups["approve"]] == [58]
    assert ee_needs_you.numbers(KEY)["merger_report"] == "unknown_version"


def test_an_older_record_of_the_builtin_merger_is_still_read_from_its_notes(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    repo = Repo(Stand(tmp_path, monkeypatch), monkeypatch)  # the built-in merger
    repo.cache([], [_pull(58, "A", HEAD58), _pull(61, "B", HEAD61)])
    repo.ran("!58: no human approval on the head commit; !61: waiting for unit")  # written before this build
    out, groups = repo.get()
    assert out["merger_report"] == "words" and [r["ref"]["number"] for r in groups["approve"]] == [58]
    _ran(_report(waiting=[_waiting(61, HEAD61)]), kind="builtin", ended_at="2026-11-08T00:00:00Z",
         summary="!58: waiting for unit; !61: no human approval on the head commit")
    out, groups = repo.get()
    assert out["merger_report"] == "ok" and [r["ref"]["number"] for r in groups["approve"]] == [61]


# ------------------------------------------------- the Overview's "merged"


def test_merged_is_counted_from_the_reports_over_the_runs_each_merge_once(factory, monkeypatch):
    led = Ledgers(monkeypatch)
    led.item("c_alpha", 129, "resolved", pull=14, opened=0)
    factory.cache([_issue(129, "Show the app version in the footer")], [])
    _ran(_report(merged=[_done(9, "9" * 40, at=_at(1, 12))]), ended_at=_at(1, 12))  # yesterday
    _ran(_report(merged=[_done(14, "a" * 40, at=_at(0, 10, 5))]), ended_at=_at(0, 10, 6),
         actions=["merged !14@aaaaaaaa"])  # the same merge in the report and in the words: once
    _ran(_report(merged=[_done(14, "a" * 40, at=_at(0, 10, 7)), _done(15, "b" * 40)]), ended_at=_at(0, 11))
    _ran(_report(), ended_at=_at(0, 12))  # a run that merged nothing
    out = ee_needs_you.numbers(KEY)
    own = out["on_its_own"]
    assert own["merged"] == 2 and out["merger_report"] == "ok"
    items = {i["number"]: i for i in own["items"] if i["type"] == "merged"}
    assert items[14] == {"type": "merged", "number": 14, "at": _at(0, 10, 5), "title": "Show the app version in the footer",
                         "crew": {"id": "c_alpha", "name": "Alpha"}, "closes": 129}
    assert items[15]["at"] == _at(0, 11)  # an entry without a time: its run's end
    assert [e["number"] for e in ee_merger_report.merged("storefront")] == [9, 14, 15]


def test_the_factory_mergers_older_words_are_counted_too(factory, monkeypatch):
    """``merged !14@fcd54560``: the pattern did not match the ``@`` (seen live: "merged 0")."""
    Ledgers(monkeypatch)
    assert ee_repo_state._MERGED.match("merged !14@fcd54560").group(1) == "!14"
    assert ee_repo_state._MERGED.match("merged northwind/storefront!5 (approved by x)").group(1) == "!5"
    assert ee_repo_state._MERGED.match("merged !14x") is None and ee_repo_state._MERGED.match("refused !12: draft") is None
    _ran(None, actions=["merged !14@fcd54560", "refused !12: no approval"], ended_at=_at(0, 12))
    out = ee_needs_you.numbers(KEY)
    assert out["on_its_own"]["merged"] == 1 and out["merger_report"] == "none"
    assert ee_repo_state._last_merge("storefront") == {"ref": "!14", "at": _at(0, 12)}


def test_a_zero_that_was_not_read_from_a_merger_is_marked(factory, monkeypatch):
    Ledgers(monkeypatch)
    _ran(None, ended_at=_at(0, 12))
    out = ee_needs_you.numbers(KEY)
    assert (out["on_its_own"]["merged"], out["merger_report"]) == (0, "none")  # the page says "does not report"
    _ran(_report(), ended_at=_at(0, 13))
    out = ee_needs_you.numbers(KEY)
    assert (out["on_its_own"]["merged"], out["merger_report"]) == (0, "ok")  # a zero the merger did report


def test_in_progress_tells_waiting_for_an_approval_from_approved(factory, monkeypatch):
    led = Ledgers(monkeypatch)
    led.item("c_alpha", 129, "awaiting-merge", pull=58, opened=0)   # the merger says it waits for an approval
    led.item("c_beta", 126, "awaiting-merge", pull=61, opened=0)    # the person approved it on the dashboard
    led.item("c_beta", 127, "awaiting-merge", pull=62, opened=0)    # not named by the merger, nobody approved here
    factory.cache([], [_pull(58, "A", HEAD58), _pull(61, "B", HEAD61), _pull(62, "C", "c" * 40, checks="failure")])
    ee_needs_you.remember_approval("northwind", "storefront", 61, HEAD61, _root())
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2099-01-01T00:00:00Z")
    progress = ee_needs_you.numbers(KEY)["in_progress"]
    # a change the report does not name is not thereby "approved", and (#339) it does not wait
    # for an approval either: the merger did not say so, and the Approve group has no row for it
    assert (progress["waiting_approval"], progress["approved_not_merged"], progress["in_review"]) == (1, 1, 1)


# --------------------------------------------------------- a design's parts


def _recorded(report, **more):
    """A merger run that went through the step runner's own end of a run."""
    rec = {"run_id": ee_steps.new_run_id(), "binding": "storefront", "step": "merger", "kind": "command",
           "outcome": "ok", "summary": "", "ended_at": "2026-11-08T00:00:00Z", **more}
    ee_steps._keep_report(rec, {"report": report})
    ee_merger_report.keep("storefront", rec.get("report"))
    ee_steps._append_run(rec)


def test_a_part_is_merged_and_the_design_built_from_what_the_factorys_merger_reports(factory):
    """Seen live: the factory's merger closed each part's issue, the parts read
    "Closed without a merge" and the design was never built."""
    _design()
    factory.cache([_issue(142, "Offline mode for the cart", "tier::3"), _issue(145, "c"), _issue(146, "d")], [])
    design = _design_view(factory)
    assert [p["state"] for p in design["parts"]][:2] == ["closed", "closed"] and design["state"] == "handed_over"
    _recorded(_report(merged=[_done(70, "1" * 40, BRANCH, [143]), _done(71, "2" * 40, BRANCH, [144, 999])]))
    design = _design_view(factory)
    assert [(p["state"], p.get("pull")) for p in design["parts"]][:2] == [("merged", 70), ("merged", 71)]
    assert (design["state"], design["merged"], design["total"]) == ("handed_over", 2, 4)
    assert ee_design.read_merged("storefront", 142) == {143: 70, 144: 71}  # #999 is no part of this design
    factory.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    _recorded(_report(merged=[_done(72, "3" * 40, BRANCH, [145, 146])]))
    design = _design_view(factory)
    assert (design["state"], design["merged"]) == ("built", 4)
    out, groups = factory.get()
    assert [(r["kind"], r["ref"], r["reason"]) for r in groups["approve"]] == [
        ("final_merge", {"type": "issue", "number": 142}, "All 4 steps are built")]
    assert out["designs"]["142"] == {"state": "built", "merged": 4, "total": 4}


def test_only_a_merge_into_the_designs_own_branch_that_closes_a_part_counts(factory):
    _design()
    factory.cache([_issue(142, "x", "tier::3")], [])
    _recorded(_report(merged=[_done(70, "1" * 40, "main", [143]),                 # into the default branch
                              _done(71, "2" * 40, "feature/other", [144]),        # another design's branch
                              _done(72, "3" * 40, BRANCH, []),                    # closes nothing
                              _done(73, "4" * 40, BRANCH.upper(), [145])]))       # not that branch
    assert ee_design.read_merged("storefront", 142) == {}
    assert _design_view(factory)["merged"] == 0
    _recorded({"version": 2, "merged": [_done(74, "5" * 40, BRANCH, [143])], "waiting": []})
    _recorded("merged everything")
    assert ee_design.read_merged("storefront", 142) == {}


def test_what_a_report_said_of_the_parts_outlives_the_run_log_and_a_restart(factory):
    _design()
    factory.cache([_issue(142, "x", "tier::3")], [])
    _recorded(_report(merged=[_done(70 + i, str(i) * 40, BRANCH, [143 + i]) for i in range(4)]))
    ee_steps._log_path("storefront", "merger").unlink()  # the log is rotated away; a new process reads the file
    assert ee_merger_report.latest("storefront")[0] == "no_runs"
    assert _design_view(factory)["state"] == "built"


def test_the_designs_last_merge_request_is_merged_when_a_report_says_so(factory):
    _design(final_pull=80)
    factory.cache([_issue(142, "x", "tier::3")], [])
    _recorded(_report(merged=[_done(70 + i, str(i) * 40, BRANCH, [143 + i]) for i in range(4)]))
    assert _design_view(factory)["state"] == "built"
    _recorded(_report(merged=[_done(80, "8" * 40, BRANCH, [])]))  # not into the default branch: not the last one
    assert _design_view(factory)["state"] == "built"
    _recorded(_report(merged=[_done(80, "8" * 40, "main", [142])]))
    design = _design_view(factory)
    assert design["state"] == "merged" and design["final"]["pull"] == 80


def test_a_run_that_did_not_end_well_is_not_counted_and_not_kept(factory, monkeypatch):
    Ledgers(monkeypatch)
    _design()
    _ran(_report(merged=[_done(70, "1" * 40, BRANCH, [143], at=_at(0, 12))]), outcome="failed", ended_at=_at(0, 12))
    assert ee_merger_report.merged("storefront") == [] and ee_needs_you.numbers(KEY)["on_its_own"]["merged"] == 0


def test_keeping_never_fails_a_run(factory, monkeypatch):
    _design()
    monkeypatch.setattr(ee_design, "note_merged", lambda *_a: 1 / 0)
    ee_merger_report.keep("storefront", _report(merged=[_done(70, "1" * 40, BRANCH, [143])]))  # does not raise


# ------------------------------------------ the built-in merger writes it too


def test_the_builtin_merger_reports_what_it_merged_on_gitlab(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    _gitlab(monkeypatch, FakeGitLab(["ee-operator"], statuses=JENKINS_OK))
    res = _run(_ctx(tmp_path))
    report = ee_merger_report.clean(res["report"])
    assert report["default_branch"] == "main" and report["waiting"] == []
    (entry,) = report["merged"]
    assert (entry["number"], entry["head"], entry["target"], entry["closes"]) == (1, HEAD, "main", [])
    assert ee_merger_report._AT.match(entry["at"])
    assert res["actions"] == ["merged ee/calc!1 (approved by ee-operator)"]  # its words stay as they were


@pytest.mark.parametrize("fake_kw, waits", [
    ({"approvers": ["ee-crew-alpha"], "statuses": JENKINS_OK}, True),   # ready, but only an app account approved
    ({"approvers": [], "statuses": JENKINS_OK}, True),
    ({"approvers": [], "statuses": []}, False),                         # no approval AND a check is missing
    ({"approvers": [], "statuses": JENKINS_OK, "mr": {"draft": True}}, False),
    ({"approvers": ["ee-operator"], "statuses": []}, False),            # approved; waits for a check
])
def test_the_builtin_merger_lists_a_change_as_waiting_only_when_an_approval_is_all_it_lacks(
        monkeypatch, tmp_path, fake_kw, waits):
    _roles(monkeypatch, tmp_path)
    _gitlab(monkeypatch, FakeGitLab(**fake_kw))
    res = _run(_ctx(tmp_path))
    report = ee_merger_report.clean(res["report"])
    assert report["merged"] == [] and res["actions"] == []
    assert [(e["number"], e["head"], e["target"], e["reason"]) for e in report["waiting"]] == (
        [(1, HEAD, "main", "approval")] if waits else [])


#: Two AI reviews as CI jobs, both required, as the factory's tiers name `ai-review` (#480).
REVIEWED = """\
version: 1
merge:
  approvals: 1
  checks: [unit, ai-review-gpt, ai-review-claude]
  pipeline: success
"""


def _reviewed(pipeline, gpt, claude):
    jobs = [{"id": 97, "name": "unit", "status": "success", "allow_failure": False},
            {"id": 98, "name": "ai-review-gpt", "status": gpt, "allow_failure": False},
            {"id": 99, "name": "ai-review-claude", "status": claude, "allow_failure": False}]
    return FakeGitLab([], jobs=jobs, mr={"head_pipeline": {"id": 35, "sha": HEAD, "status": pipeline,
                                                          "source": "merge_request_event",
                                                          "user": {"username": "ee-crew-alpha"}}})


def test_a_ready_merge_request_gets_its_approve_row_only_once_its_pipeline_and_both_reviews_passed(
        factory, monkeypatch, tmp_path):
    """#480: crews open merge requests ready, not as Drafts. "Needs you" still shows
    one only when an approval is all it lacks at its head: while its pipeline runs, or
    after a review failed, the merger does not name it as waiting, so it has no row."""
    monkeypatch.setattr(ee_needs_you, "_read_list_again", lambda *_a: False)
    factory.cache([], [_pull(1, "Ready from the start", HEAD, checks=None, checks_counts=None)])
    (tmp_path / "m").mkdir()

    def judged(fake):
        with monkeypatch.context() as mp:  # the merger's own accounts, only for its run
            _roles(mp, tmp_path / "m")
            _gitlab(mp, fake)
            report = _run(_ctx(tmp_path / "m", rules=REVIEWED))["report"]
        _ran(report, kind="builtin")
        return [r["ref"]["number"] for r in factory.get()[1].get("approve", [])]

    assert judged(_reviewed("running", "running", "running")) == []
    assert judged(_reviewed("running", "success", "running")) == []
    assert judged(_reviewed("failed", "success", "failed")) == []
    assert judged(_reviewed("success", "success", "success")) == [1]


@pytest.mark.parametrize("status, waits", [("not_approved", True), ("conflict", False), ("ci_still_running", False)])
def test_a_forge_that_asks_for_an_approval_itself_still_lists_the_change_as_waiting(monkeypatch, tmp_path, status, waits):
    """GitLab with its own approval rule says ``not_approved`` of a change nobody
    approved: that is the approval, not another thing it waits for."""
    _roles(monkeypatch, tmp_path)
    _gitlab(monkeypatch, FakeGitLab([], statuses=JENKINS_OK, mr={"detailed_merge_status": status}))
    report = ee_merger_report.clean(_run(_ctx(tmp_path))["report"])
    assert [e["number"] for e in report["waiting"]] == ([1] if waits else [])


@needs_jq
@pytest.mark.parametrize("state, waits", [("blocked", True), ("dirty", False)])
def test_github_with_a_required_review_still_lists_the_change_as_waiting(monkeypatch, tmp_path, state, waits):
    _roles(monkeypatch, tmp_path, host=GH, kind="github")
    _github(monkeypatch, FakeGitHub([], GH_GREEN, GH_JENKINS, pr={"mergeable_state": state}))
    report = ee_merger_report.clean(_run(_ctx(tmp_path, kind="github", host=GH))["report"])
    assert [e["number"] for e in report["waiting"]] == ([5] if waits else [])


@needs_jq
@pytest.mark.parametrize("reviews, waits, merged", [
    ([_gh_review(1, "octo-person")], [], [5]),
    ([_gh_review(1, "ee-crew-alpha")], [5], []),
    ([], [5], []),
])
def test_the_builtin_merger_reports_on_github(monkeypatch, tmp_path, reviews, waits, merged):
    _roles(monkeypatch, tmp_path, host=GH, kind="github")
    _github(monkeypatch, FakeGitHub(reviews, GH_GREEN, GH_JENKINS))
    res = _run(_ctx(tmp_path, kind="github", host=GH))
    report = ee_merger_report.clean(res["report"])
    assert [e["number"] for e in report["waiting"]] == waits and [e["number"] for e in report["merged"]] == merged
    for entry in report["waiting"]:
        assert (entry["head"], entry["target"], entry["url"]) == (HEAD, "main", "https://github.com/ee/calc/pull/5")


def test_a_run_of_the_builtin_merger_that_is_refused_writes_no_report(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    _gitlab(monkeypatch, FakeGitLab([]))
    res = _run(_ctx(tmp_path, rules=None))
    assert res["outcome"] == "refused" and "report" not in res


# ------------------------------------------- the factory merger's real output

#: The last output line of the factory's merger in eight cases, as its own tests
#: write it (the producer's fixture of the contract; copied, not edited).
PRODUCER = json.loads(r'''
{
 "github_feature_waits_for_approval": {
  "actions": [
   "refused #7: merges feature branch feature/glossary into main: only a person ships a whole feature, approve the pull request"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [],
   "version": 1,
   "waiting": [
    {
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "number": 7,
     "reason": "approval",
     "target": "main",
     "title": "Fix the counter",
     "url": "https://github.com/grp/app/pull/7"
    }
   ]
  },
  "summary": "merger: merged none; refused #7: merges feature branch feature/glossary into main: only a person ships a whole feature, approve the pull request"
 },
 "github_merged_into_default": {
  "actions": [
   "merged #7@aaaaaaaa"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [
    {
     "at": "2026-01-04T05:06:07Z",
     "by": "merger-bot[bot]",
     "closes": [
      1
     ],
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "merge_commit": "cccccccccccccccccccccccccccccccccccccccc",
     "number": 7,
     "target": "main"
    }
   ],
   "version": 1,
   "waiting": []
  },
  "summary": "merger: merged #7@aaaaaaaa"
 },
 "github_merged_into_feature": {
  "actions": [
   "merged #7@aaaaaaaa"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [
    {
     "at": "2026-01-04T05:06:07Z",
     "by": "merger-bot[bot]",
     "closes": [
      1
     ],
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "merge_commit": "cccccccccccccccccccccccccccccccccccccccc",
     "number": 7,
     "target": "feature/glossary"
    }
   ],
   "version": 1,
   "waiting": []
  },
  "summary": "merger: merged #7@aaaaaaaa"
 },
 "github_waiting_for_approval": {
  "actions": [
   "refused #7: T2 (Small addition) is not merged alone: a person approves the pull request (#1 is T2); every other rule holds, so it would merge on that approval"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [],
   "version": 1,
   "waiting": [
    {
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "number": 7,
     "reason": "approval",
     "target": "main",
     "title": "Fix the counter",
     "url": "https://github.com/grp/app/pull/7"
    }
   ]
  },
  "summary": "merger: merged none; refused #7: T2 (Small addition) is not merged alone: a person approves the pull request (#1 is T2); every other rule holds, so it would merge on that approval"
 },
 "gitlab_feature_waits_for_approval": {
  "actions": [
   "refused !7: merges feature branch feature/glossary into main: only a person ships a whole feature, approve the merge request"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [],
   "version": 1,
   "waiting": [
    {
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "number": 7,
     "reason": "approval",
     "target": "main",
     "title": "Fix the counter",
     "url": "https://git.example/gitlab/grp/app/-/merge_requests/7"
    }
   ]
  },
  "summary": "merger: merged none; refused !7: merges feature branch feature/glossary into main: only a person ships a whole feature, approve the merge request"
 },
 "gitlab_merged_into_default": {
  "actions": [
   "merged !7@aaaaaaaa"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [
    {
     "at": "2026-01-04T05:06:07Z",
     "by": "merger-bot",
     "closes": [
      1
     ],
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "merge_commit": "cccccccccccccccccccccccccccccccccccccccc",
     "number": 7,
     "target": "main"
    }
   ],
   "version": 1,
   "waiting": []
  },
  "summary": "merger: merged !7@aaaaaaaa"
 },
 "gitlab_merged_into_feature": {
  "actions": [
   "merged !7@aaaaaaaa"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [
    {
     "at": "2026-01-04T05:06:07Z",
     "by": "merger-bot",
     "closes": [
      1
     ],
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "merge_commit": "cccccccccccccccccccccccccccccccccccccccc",
     "number": 7,
     "target": "feature/glossary"
    }
   ],
   "version": 1,
   "waiting": []
  },
  "summary": "merger: merged !7@aaaaaaaa"
 },
 "gitlab_waiting_for_approval": {
  "actions": [
   "refused !7: T2 (Small addition) is not merged alone: a person approves the merge request (#1 is T2); every other rule holds, so it would merge on that approval"
  ],
  "report": {
   "blocked": [],
   "default_branch": "main",
   "merged": [],
   "version": 1,
   "waiting": [
    {
     "head": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "number": 7,
     "reason": "approval",
     "target": "main",
     "title": "Fix the counter",
     "url": "https://git.example/gitlab/grp/app/-/merge_requests/7"
    }
   ]
  },
  "summary": "merger: merged none; refused !7: T2 (Small addition) is not merged alone: a person approves the merge request (#1 is T2); every other rule holds, so it would merge on that approval"
 }
}
''')


@pytest.mark.parametrize("case", sorted(PRODUCER))
def test_the_factory_mergers_real_output_is_read_without_loss(case):
    line = PRODUCER[case]
    kept: dict = {}
    ee_steps._keep_report(kept, line)
    assert kept["report"] == line["report"]  # nothing dropped, nothing rewritten
    merged_words = [a for a in line["actions"] if ee_repo_state._MERGED.match(a)]
    assert len(merged_words) == len(line["report"]["merged"])  # its words and its fields name the same merges


def test_the_factory_mergers_real_output_builds_a_design_and_gives_the_approve_row(factory):
    done = PRODUCER["gitlab_merged_into_feature"]["report"]["merged"][0]
    waits = PRODUCER["gitlab_waiting_for_approval"]["report"]["waiting"][0]
    parts = [{"n": 1, "title": "Page", "summary": "s", "issue": done["closes"][0], "tier": "tier::2"}]
    _design(branch=done["target"], proposal={"head": "c" * 40, "design_path": "docs/designs/x.md", "parts": parts})
    factory.cache([_issue(142, "Offline mode for the cart", "tier::3")],
                  [_pull(waits["number"], "Fix the counter", waits["head"], checks=None, checks_counts=None)])
    _recorded(PRODUCER["gitlab_merged_into_feature"]["report"])
    _recorded(PRODUCER["gitlab_waiting_for_approval"]["report"])
    view = _design_view(factory)
    assert (view["state"], view["merged"], view["total"]) == ("built", 1, 1)
    out, groups = factory.get()
    # #618: Approve comes oldest first; the design's issue (22:00) waits longer than the merge request (23:40).
    assert [(r["kind"], r["ref"]["number"]) for r in groups["approve"]] == [
        ("final_merge", 142), ("approve", waits["number"])]
    assert out["merger_report"] == "ok"



# ------------------------------- a list the merger's report has run ahead of


class Lister:
    """The code host's open merge requests, as the list route's client reads them."""

    def __init__(self, monkeypatch):
        self.open, self.calls, self.error, self.complete = [], [], None, True
        monkeypatch.setattr(provider, "client_for", lambda _key: self)
        monkeypatch.setattr(ee_needs_you, "_LIST_READS", {})
        monkeypatch.setattr(ee_needs_you, "_in_background", lambda fn, *args: fn(*args))  # at once, in the test

    def list_open_pulls(self, owner, repo, **_kw):
        self.calls.append("list")
        if self.error:
            raise self.error
        return [dict(p) for p in self.open]

    def enrich_pulls(self, owner, repo, pulls, state, **_kw):
        self.calls.append(f"enrich:{state}")
        return pulls

    def enrichment_complete(self, pulls):
        return self.complete

    def later(self, secs):
        for read in ee_needs_you._LIST_READS.values():
            read["at"] -= secs


def _rows_of(factory):
    out, groups = factory.get()
    return out, [r["ref"]["number"] for r in groups.get("approve", [])]


def test_a_blocked_change_the_cached_list_does_not_have_gets_its_fix_row_after_one_read(factory, monkeypatch):
    """The review of !143: the watcher reads no list itself, so a blocked change the list lacked
    would have had no Fix row and no bell note until someone opened the dashboard."""
    forge = Lister(monkeypatch)
    forge.open = [_pull(23, "Bump the parser", "3" * 40)]
    factory.cache([], [])
    _ran(_report(blocked=[{**BLOCKED, "number": 23, "head": "3" * 40}]))
    out, groups = factory.get()
    assert forge.calls == ["list", "enrich:open"]  # read again, in the background
    out, groups = factory.get()
    assert [r["ref"]["number"] for r in groups["fix"]] == [23] and forge.calls == ["list", "enrich:open"]


def test_a_waiting_change_the_cached_list_does_not_have_gets_its_row_without_a_person(factory, monkeypatch):
    """Seen live: the merger reported !22 as waiting, the tile said "1 waits for
    approval", and no row came for six minutes, until "Refresh merge requests"."""
    forge = Lister(monkeypatch)
    old = _pull(21, "Merged a while ago", "1" * 40)
    forge.open = [_pull(22, "Add the scoring guide", "2" * 40, checks=None, checks_counts=None)]
    factory.cache([], [old])
    _ran(_report(waiting=[{**_waiting(22, "2" * 40), "title": "Something else", "url": f"https://{HOST}/x/y/-/merge_requests/9"}]))
    out, rows = _rows_of(factory)
    # this read: no row yet (never one from the report's own words), the page is told, and the list is read
    assert rows == [] and out["waiting_unlisted"] == 1 and forge.calls == ["list", "enrich:open"]
    assert out["counts"] == {"total": 1, "issues": 0, "pulls": 1, "stopped": 0, "fix": 0, "route": 0}  # the tile does not say "0 need you"
    out, rows = _rows_of(factory)
    assert rows == [22] and "waiting_unlisted" not in out and forge.calls == ["list", "enrich:open"]
    row = factory.get()[1]["approve"][0]
    assert row["title"] == "Add the scoring guide"  # the list's title, not the report's
    assert row["approve"]["url"] == f"https://{HOST}/northwind/storefront/-/merge_requests/22"


def test_the_list_is_not_read_again_and_again_for_a_change_it_never_gets(factory, monkeypatch):
    forge = Lister(monkeypatch)
    factory.cache([], [])
    _ran(_report(waiting=[_waiting(22, "2" * 40)]))
    for _ in range(5):
        assert factory.get()[0]["waiting_unlisted"] == 1
    assert forge.calls.count("list") == 1  # five polls, one read
    waits = []
    for _ in range(6):  # the same change stays unknown: 1, 2, 4, 8, 15, 15 minutes
        last = forge.calls.count("list")
        secs = 0
        while forge.calls.count("list") == last:
            forge.later(30)
            secs += 30
            factory.get()
        waits.append(secs)
    assert waits == [60, 120, 240, 480, 900, 900]
    # another change is another question: asked after the least wait, not the longest
    _ran(_report(waiting=[_waiting(23, "3" * 40)]), ended_at="2026-11-08T00:01:00Z")
    last = forge.calls.count("list")
    forge.later(30)
    factory.get()
    assert forge.calls.count("list") == last
    forge.later(30)
    factory.get()
    assert forge.calls.count("list") == last + 1


def test_a_change_the_list_has_at_another_head_and_a_merged_one_it_still_shows_are_read_again(factory, monkeypatch):
    forge = Lister(monkeypatch)
    forge.open = [_pull(22, "Pushed again", "9" * 40)]
    factory.cache([], [_pull(22, "Pushed again", "2" * 40)])
    _ran(_report(waiting=[_waiting(22, "9" * 40)]))
    out, rows = _rows_of(factory)
    assert rows == [] and out["waiting_unlisted"] == 1
    assert _rows_of(factory)[1] == [22]
    # the merger merged it: the cached list still shows it as open, and is read again
    forge.open = []
    forge.later(3600)
    _ran(_report(merged=[_done(22, "9" * 40)]), ended_at="2026-11-08T00:01:00Z")
    out, rows = _rows_of(factory)
    assert rows == [] and "waiting_unlisted" not in out and forge.calls.count("list") == 2
    assert store.read_pulls_cache("northwind", "storefront", _root()) == []


def test_a_list_read_that_fails_or_is_not_complete_keeps_the_older_list_and_never_fails_the_page(factory, monkeypatch, caplog):
    forge = Lister(monkeypatch)
    kept = [_pull(21, "Older", "1" * 40)]
    factory.cache([], kept)
    _ran(_report(waiting=[_waiting(22, "2" * 40)]))
    forge.error = RuntimeError("502 from the code host, with glpat-op-0001 in it")
    assert factory.get()[0]["waiting_unlisted"] == 1
    assert "glpat" not in caplog.text and "RuntimeError" in caplog.text
    forge.error, forge.complete = None, False
    forge.open = [_pull(22, "Rows without their checks", "2" * 40)]
    forge.later(60)
    assert factory.get()[0]["waiting_unlisted"] == 1 and forge.calls.count("list") == 2
    assert [p["number"] for p in store.read_pulls_cache("northwind", "storefront", _root())] == [21]
    assert not any(read["running"] for read in ee_needs_you._LIST_READS.values())


def test_a_blocked_change_gets_its_fix_row_from_a_list_whose_checks_could_not_be_read(factory, monkeypatch):
    """The review of !143: on GitHub with unreadable checks no list is kept; the rows the report
    names are held, and that has to hold for a blocked change as for a waiting one."""
    forge = Lister(monkeypatch)
    forge.complete = False
    forge.open = [_pull(23, "Bump the parser", "3" * 40, checks=None, checks_counts=None)]
    _ran(_report(blocked=[{**BLOCKED, "number": 23, "head": "3" * 40}]))
    out, groups = factory.get()
    assert "fix" not in groups and forge.calls == ["list", "enrich:open"]
    out, groups = factory.get()
    assert [(r["ref"]["number"], r["title"]) for r in groups["fix"]] == [(23, "Bump the parser")]
    assert not store.read_pulls_cache("northwind", "storefront", _root())


def test_a_waiting_change_gets_its_row_from_a_list_whose_checks_could_not_be_read(factory, monkeypatch, caplog):
    """Seen live on GitHub: the checks were not readable with the person's access, so no list read was
    ever complete, none was kept (no pulls-cache.json at all), and the page said "its row will be here
    in a moment" for ever while the merger reported the change as waiting for an approval."""
    forge = Lister(monkeypatch)
    forge.complete = False  # every read: rows without their checks
    forge.open = [_pull(22, "Add the scoring guide", "2" * 40, checks=None, checks_counts=None),
                  _pull(23, "Not named by the merger", "3" * 40, checks=None, checks_counts=None)]
    _ran(_report(waiting=[{**_waiting(22, "2" * 40), "title": "The report's own words",
                           "url": f"https://{HOST}/northwind/storefront/-/merge_requests/9"}]))
    out, rows = _rows_of(factory)
    assert rows == [] and out["waiting_unlisted"] == 1 and forge.calls == ["list", "enrich:open"]
    out, rows = _rows_of(factory)  # the next poll: the row, from what the list read did return
    assert rows == [22] and "waiting_unlisted" not in out
    assert out["counts"] == {"total": 1, "issues": 0, "pulls": 1, "stopped": 0, "fix": 0, "route": 0}
    row = factory.get()[1]["approve"][0]
    assert (row["kind"], row["title"]) == ("approve", "Add the scoring guide")  # the code host's title
    assert row["approve"]["head_sha"] == "2" * 40
    assert row["approve"]["url"] == f"https://{HOST}/northwind/storefront/-/merge_requests/22"
    # the merger vouched for the checks at this head; their tally was not read and is not made up
    assert row["approve"]["checks"]["state"] == "success"
    # nothing of the incomplete list is kept on disk, and it is said in the log
    assert not store.read_pulls_cache("northwind", "storefront", _root())
    assert "read without its checks" in caplog.text
    # the list is not read again while what the merger names has its row
    forge.later(3600)
    assert _rows_of(factory)[1] == [22] and forge.calls.count("list") == 1
    # the crew pushes: the merger's next report names another head, and the row of the old head is gone
    _ran(_report(waiting=[_waiting(22, "9" * 40)]), ended_at="2026-11-08T00:01:00Z")
    out, rows = _rows_of(factory)
    assert rows == [] and out["waiting_unlisted"] == 1 and forge.calls.count("list") == 2  # read again: still 2222…
    assert _rows_of(factory)[1] == []  # the list's head is not the report's: no row
    forge.open = [_pull(22, "Add the scoring guide", "9" * 40, checks=None, checks_counts=None)]
    forge.later(60)
    _rows_of(factory)
    assert _rows_of(factory)[1] == [22] and factory.get()[1]["approve"][0]["approve"]["head_sha"] == "9" * 40
    # the merger no longer names it (merged, closed, or it waits for something else): no row
    _ran(_report(waiting=[{**_waiting(22, "9" * 40), "reason": "checks"}]), ended_at="2026-11-08T00:02:00Z")
    assert _rows_of(factory)[1] == []
    # a read that fails keeps what was held; a complete one moves the rows to the cache
    _ran(_report(waiting=[_waiting(22, "9" * 40), _waiting(24, "4" * 40)]), ended_at="2026-11-08T00:03:00Z")
    forge.error = RuntimeError("502")
    forge.later(3600)
    assert _rows_of(factory)[1] == [22] and _rows_of(factory)[1] == [22]
    forge.error, forge.complete = None, True
    forge.open.append(_pull(24, "Another", "4" * 40))
    forge.later(3600)
    _rows_of(factory)
    assert sorted(_rows_of(factory)[1]) == [22, 24]
    assert not any(read["rows"] for read in ee_needs_you._LIST_READS.values())


def test_on_github_rows_without_a_check_tally_are_not_a_complete_list_and_still_give_the_row(gw, app_data, monkeypatch):  # noqa: F811
    """The same with GitHub's own rule for "complete" (every row has its check tally) and GitHub's rows."""
    from kirocrew_ee.issue_radar.backend import github_client_pulls

    key = provider.key_from_parts("octo", "shop", "github", "github.com")
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    monkeypatch.setattr(ee_needs_you, "_read_counts", lambda *_a: {"changed_files": 1, "additions": 2, "deletions": 0})
    monkeypatch.setattr(ee_needs_you, "_read_evidence", lambda *_a: {"reviews": [], "shot_count": 0, "shots": []})
    monkeypatch.setattr(ee_needs_you, "_LIST_READS", {})
    head = "2659e709a59990b7429f2082649fdce32b175b00"
    listed = [{**_pull(12, "README: say which CI file runs on which event", head, checks=None, checks_counts=None),
               "url": "https://github.com/octo/shop/pull/12"},
              {**_pull(13, "A draft", "d" * 40, checks=None, checks_counts=None), "draft": True}]

    class Client:
        list_open_pulls = staticmethod(lambda owner, repo, **_kw: [dict(p) for p in listed])
        enrich_pulls = staticmethod(lambda owner, repo, pulls, state, **_kw: pulls)  # the GraphQL call failed
        enrichment_complete = staticmethod(github_client_pulls.enrichment_complete)

    monkeypatch.setattr(provider, "client_for", lambda _key: Client)
    report = ee_merger_report.clean(_report(waiting=[
        {**_waiting(12, head), "url": "https://github.com/octo/shop/pull/12"}, _waiting(13, "d" * 40), _waiting(14, "e" * 40)]))
    waiting = {e["number"]: e for e in report["waiting"]}
    slot = ee_needs_you._slot(key)
    ee_needs_you._LIST_READS[slot] = {"at": 0, "want": ee_needs_you._unlisted(report, [])[0], "tries": 1, "running": True, "rows": []}
    ee_needs_you._read_list(key, root, slot)
    assert not store.read_pulls_cache("octo", "shop", root)  # not complete: not kept
    pulls = ee_needs_you._held(key, waiting, [])
    assert [p["number"] for p in pulls] == [12, 13]  # #14 is not in the list: no row from the report's words
    rows = ee_needs_you._approve_rows(key, root, pulls, {}, [], set(), None, "2026-11-07T23:59:00Z", "main", False, "",
                                      None, waiting)
    assert [(r["kind"], r["ref"]["number"], r["approve"]["head_sha"], r["approve"]["url"], r["approve"]["checks"]["state"])
            for r in rows] == [("approve", 12, head, "https://github.com/octo/shop/pull/12", "success")]  # a draft has no row
    # a row of the cached list at the report's head is the cache's own; a held row at another head is not used
    assert ee_needs_you._held(key, waiting, [dict(listed[0])]) == [dict(listed[0])] + [pulls[1]]
    assert ee_needs_you._held(key, {12: {**waiting[12], "head": "f" * 40}}, []) == []
    assert ee_needs_you._held(key, {12: {**waiting[12], "target": "release"}}, []) == []  # into another branch


def test_no_list_is_read_when_the_list_and_the_report_agree_or_nothing_reports(factory, monkeypatch):
    forge = Lister(monkeypatch)
    factory.cache([], [_pull(58, "A", HEAD58)])
    factory.get()                                  # no run at all
    _ran(None)
    factory.get()                                  # a merger that does not report
    _ran(_report(waiting=[_waiting(58, HEAD58), {**_waiting(70, "7" * 40), "reason": "open thread"}],
                 merged=[_done(40, "4" * 40)]))
    out, rows = _rows_of(factory)                  # the list has what waits; !40 is not shown as open
    assert rows == [58] and "waiting_unlisted" not in out and forge.calls == []


def test_the_list_is_read_in_the_background_as_whoever_asked():
    from kirocrew_ee.issue_radar.backend import identity

    seen, done = [], __import__("threading").Event()
    with identity.acting_as(identity.OPERATOR):
        ee_needs_you._in_background(lambda: (seen.append(identity.current_role()), done.set()))
    assert done.wait(5) and seen == [identity.OPERATOR]


# ------------------------------------------- #339: a list read before the change was ready

REFUSED_58 = ("refused !58: T2 (Addition) is not merged alone: a person approves the merge request "
              "(#129 is T2); every other rule holds, so it would merge on that approval.")


def test_a_change_the_list_read_as_a_draft_before_the_mergers_run_gets_its_row(factory, monkeypatch):
    """Seen on the stand (#339): the list was read at 13:30:50 with !3 still a draft, the crew
    marked it ready at 13:34:14, the merger named it as waiting at 13:34:16, and the Approve
    row came only with the list's next read at 13:41:18. The merger's run is the newer read."""
    forge = Lister(monkeypatch)
    forge.open = [_pull(58, "Show the version", HEAD58, checks=None, checks_counts=None, body="Fixes #129")]
    factory.cache([_issue(129, "Show the version", "tier::2")],
                  [_pull(58, "Draft: Show the version", HEAD58, checks=None, checks_counts=None, draft=True,
                         body="Fixes #129")])
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2099-01-01T00:00:00Z", actions=[REFUSED_58])
    monkeypatch.setattr(ee_needs_you, "_in_background", lambda *_a: None)  # the list's read comes later
    out, groups = factory.get()
    rows = groups["approve"]
    assert [(r["kind"], r["ref"]["number"]) for r in rows] == [("approve", 58)]
    assert rows[0]["title"] == "Show the version"  # not the stale "Draft: " of the older read
    assert rows[0]["reason"] == REFUSED_58.split(": ", 1)[1]  # why a person is needed, in the merger's words
    assert rows[0]["approve"]["tier"] == "tier::2" and rows[0]["approve"]["head_sha"] == HEAD58
    assert out["counts"]["pulls"] == 1 and "waiting_unlisted" not in out
    # the list is read again, so that its own row (ready, its title) comes soon
    assert ee_needs_you._LIST_READS[ee_needs_you._slot(KEY)]["want"] == frozenset({(58, HEAD58)})


def test_a_draft_the_list_read_after_the_mergers_run_stays_without_a_row(factory, monkeypatch):
    """The other way round: the list is the newer read, and it says draft."""
    Lister(monkeypatch)
    factory.cache([], [_pull(58, "Draft: A", HEAD58, draft=True)])
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2026-11-07T23:59:00Z")
    out, rows = _rows_of(factory)
    assert rows == []
    # a draft at the merger's head, at another head, or one the merger does not name: no row either way
    factory.cache([], [_pull(58, "Draft: A", "c" * 40, draft=True), _pull(61, "Draft: B", HEAD61, draft=True)])
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2099-01-01T00:00:00Z")
    out, rows = _rows_of(factory)
    assert rows == [] and out["waiting_unlisted"] == 1  # !58 at another head waits, said as before


def test_the_tile_counts_what_the_approve_group_shows(factory, monkeypatch):
    """#339: the tile's "waits for approval" is the merger's `waiting`, the source of the group.
    A crew's merge request the merger has not named (a draft, red checks) is still in review."""
    led = Ledgers(monkeypatch)
    led.item("c_alpha", 129, "awaiting-merge", pull=58, opened=0)   # named by the merger
    led.item("c_beta", 127, "awaiting-merge", pull=62, opened=0)    # a draft: the merger refused it as one
    factory.cache([], [_pull(58, "A", HEAD58), _pull(62, "Draft: C", "c" * 40, draft=True)])
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2099-01-01T00:00:00Z")
    monkeypatch.setattr(ee_needs_you, "_read_list_again", lambda *_a: False)
    progress = ee_needs_you.numbers(KEY)["in_progress"]
    _out, groups = factory.get()
    assert progress["waiting_approval"] == len(groups["approve"]) == 1
    assert progress["in_review"] == 1 and progress["approved_not_merged"] == 0
    # The review of !364: a list read after the merger's run that says draft gives no row, and the
    # tile does not count it as waiting either. The same check decides both.
    factory.cache([], [_pull(58, "Draft: A", HEAD58, draft=True), _pull(62, "Draft: C", "c" * 40, draft=True)])
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2026-11-07T23:59:00Z")
    progress = ee_needs_you.numbers(KEY)["in_progress"]
    _out, groups = factory.get()
    assert "approve" not in groups
    assert (progress["waiting_approval"], progress["in_review"]) == (0, 2)
    # ...and the same draft read before the run is a row, and is counted.
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2099-01-01T00:00:00Z")
    progress = ee_needs_you.numbers(KEY)["in_progress"]
    _out, groups = factory.get()
    assert progress["waiting_approval"] == len(groups["approve"]) == 1

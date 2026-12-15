"""The `report` key of the merger's last output line (merger/README.md, "The report"): what waits
only for a person's approval, and what this tick merged. Run through the one-file build's `main`,
on both forges, against the recorded answers of the harness.

`tests/fixtures/merger-report-v1.json` holds real output lines of these scenarios, for readers of
the report to test against. Set UPDATE_MERGER_REPORT_FIXTURE=1 to write it again."""

from __future__ import annotations

import json
import os

import pytest

from harness import HEAD, ROOT, Scn, factory_yml, merged
from test_merger_cli import _cli, _load, _wire

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "merger-report-v1.json")
WEB = {"gitlab": "https://git.example/gitlab/grp/app/-/merge_requests/7", "github": "https://github.com/grp/app/pull/7"}
MERGE_COMMIT = "c" * 40
MERGED_AT = "2026-01-04T05:06:07Z"
ALL_GREEN = [("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")]
T2_ISSUE = {1: {"events": [("2026-01-01", "add", "tier::2", "alice")], "open": True}}


@pytest.fixture(params=["gitlab", "github"])
def kind(request):
    return request.param


def _live(fake, kind, merge_answers=True):
    """Give the recorded merge request its web address, and make the forge answer after the merge
    as a real one does: merged, by whom, when, with which commit."""
    if kind == "gitlab":
        mr = fake.routes[("GET", "/projects/grp/app/merge_requests/7")]
        mr["web_url"] = WEB[kind]
        key = ("PUT", "/projects/grp/app/merge_requests/7/merge")

        def done(_data):
            if merge_answers:
                mr.update(state="merged", merge_commit_sha=MERGE_COMMIT, merged_at="2026-01-04T05:06:07.123Z",
                          merged_by={"username": "merger-bot"})
            return {"state": "merged"}
    else:
        mr = fake.routes[("GET", "/repos/grp/app/pulls/7")]
        mr["html_url"] = WEB[kind]
        key = ("PUT", "/repos/grp/app/pulls/7/merge")

        def done(_data):
            if merge_answers:
                mr.update(merged=True, merge_commit_sha=MERGE_COMMIT, merged_at=MERGED_AT,
                          merged_by={"login": "merger-bot[bot]"})
            return {"merged": True}
    fake.routes[key] = done


def _run(kind, scn, monkeypatch, capsys, cfg_text=None, merge_answers=True):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "tok")
    if cfg_text is not None:
        monkeypatch.setitem(scn.files, ("main", "factory.yml"), cfg_text)
    fake, _seen = _wire(monkeypatch, mod, kind, scn)
    _live(fake, kind, merge_answers)
    code, line = _cli(mod, kind, capsys)
    return code, line, fake


SCENARIOS = {
    # A T2 change, all green, nobody approved: it waits for a person and nothing else.
    "waiting_for_approval": Scn(checks=ALL_GREEN, issues=T2_ISSUE),
    # The same after a person in `humans` approved the head: merged into the default branch.
    "merged_into_default": Scn(checks=ALL_GREEN, issues=T2_ISSUE, approvers=[("alice", None)]),
    # A part of a design: merged into its feature branch with no approval; the merger closes #1 itself.
    "merged_into_feature": Scn(target="feature/glossary", branches={"main", "feature/glossary"}),
    # A feature branch going into the default branch, all green: only a person ships it.
    "feature_waits_for_approval": Scn(source="feature/glossary", target="main", checks=ALL_GREEN,
                                      body="The whole feature.\n\nCloses #1\n", issues=T2_ISSUE),
}


def test_a_change_that_lacks_only_an_approval_is_listed_as_waiting(kind, monkeypatch, capsys):
    code, line, fake = _run(kind, SCENARIOS["waiting_for_approval"], monkeypatch, capsys)
    assert code == 0 and not merged(fake)
    assert list(line) == ["summary", "actions", "report"]
    assert line["report"] == {"version": 1, "default_branch": "main", "merged": [], "blocked": [], "waiting": [
        {"number": 7, "head": HEAD, "target": "main", "reason": "approval", "url": WEB[kind],
         "title": "Fix the counter"}]}
    assert line["actions"][0].startswith("refused ") and "is not merged alone" in line["actions"][0]


def test_it_is_listed_again_on_the_next_tick_although_the_comment_is_posted_once(kind, monkeypatch, capsys):
    word = "merge request" if kind == "gitlab" else "pull request"
    said = ("Merger: not merged at `aaaaaaaa`: T2 (Small addition) is not merged alone: a person approves the "
            f"{word} (#1 is T2); every other rule holds, so it would merge on that approval.\n\n"
            f"<!-- factory-merger sha={HEAD} reason=T2 (Small addition) is not merged alone: -->")
    scn = Scn(checks=ALL_GREEN, issues=T2_ISSUE, comments=[("merger-bot", said)])
    code, line, _fake = _run(kind, scn, monkeypatch, capsys)
    assert code == 0 and line["actions"] == []  # nothing new to say
    assert [w["number"] for w in line["report"]["waiting"]] == [7]


@pytest.mark.parametrize("name,scn", [
    ("a gate path", Scn(paths=["factory/x.py"])),
    ("a feature branch into the default branch", SCENARIOS["feature_waits_for_approval"]),
])
def test_the_other_two_approval_rules_are_waiting_too(kind, name, scn, monkeypatch, capsys):
    code, line, fake = _run(kind, scn, monkeypatch, capsys)
    assert code == 0 and not merged(fake), name
    assert [(w["number"], w["reason"], w["target"]) for w in line["report"]["waiting"]] == [(7, "approval", "main")]


@pytest.mark.parametrize("name,scn", [
    ("a red check", Scn(checks=[("check", "failed"), ("e2e", "success"), ("ai-review-m-one", "success"),
                               ("ai-review-m-two", "success")], issues=T2_ISSUE)),
    ("a check that did not run", Scn(checks=[("check", "success"), ("ai-review-m-one", "success"),
                                            ("ai-review-m-two", "success")], issues=T2_ISSUE)),
    ("a running pipeline", Scn(checks=[("check", "pending"), ("e2e", "success"), ("ai-review-m-one", "success"),
                                      ("ai-review-m-two", "success")], issues=T2_ISSUE)),
    ("a draft", Scn(checks=ALL_GREEN, issues=T2_ISSUE, draft=True)),
    ("a hold label", Scn(checks=ALL_GREEN, issues=T2_ISSUE, labels=["hold"])),
    ("an open thread", Scn(checks=ALL_GREEN, issues=T2_ISSUE, open_threads=1)),
    ("conflicts as well as no approval", Scn(checks=ALL_GREEN, issues=T2_ISSUE, mergeable="conflict")),
    ("mergeability not known yet", Scn(checks=ALL_GREEN, issues=T2_ISSUE, mergeable="checking")),
    ("a red default branch", Scn(checks=ALL_GREEN, issues=T2_ISSUE, main="red")),
])
def test_a_change_that_waits_for_anything_else_is_not_listed(kind, name, scn, monkeypatch, capsys):
    _code, line, fake = _run(kind, scn, monkeypatch, capsys)
    assert not merged(fake), name
    assert line["report"]["waiting"] == [] and line["report"]["merged"] == [], name


def test_a_merge_into_the_default_branch_is_reported(kind, monkeypatch, capsys):
    code, line, fake = _run(kind, SCENARIOS["merged_into_default"], monkeypatch, capsys)
    assert code == 0 and merged(fake)
    assert line["report"]["waiting"] == []
    assert line["report"]["merged"] == [
        {"number": 7, "head": HEAD, "target": "main", "merge_commit": MERGE_COMMIT, "closes": [1],
         "by": "merger-bot" if kind == "gitlab" else "merger-bot[bot]", "at": MERGED_AT}]
    ref = "!7" if kind == "gitlab" else "#7"
    assert line["actions"] == [f"merged {ref}@aaaaaaaa"] and line["summary"] == f"merger: merged {ref}@aaaaaaaa"


def test_a_part_merged_into_a_feature_branch_names_that_branch_and_its_issue(kind, monkeypatch, capsys):
    code, line, fake = _run(kind, SCENARIOS["merged_into_feature"], monkeypatch, capsys)
    assert code == 0 and merged(fake)
    (m,) = line["report"]["merged"]
    assert (m["number"], m["target"], m["closes"], m["head"]) == (7, "feature/glossary", [1], HEAD)
    assert line["report"]["default_branch"] == "main"


def test_a_part_whose_closing_line_goes_on_is_reported_with_its_issue(kind, monkeypatch, capsys):
    """The crew's real first line of a part (stand run of 2026-11-12): the issue, a full stop and
    the rest of the paragraph on one line. The merger read no issue in it: it said "closes no
    open issue", left the issue for the crew to close and reported `closes: []`, so a reader
    of the report could not tell which step of the design was merged."""
    body = ("Closes #1. Step 1 of docs/designs/host-checklist.md: new docs/guides/host-checklist.md with "
            "the four groups in order (Prepare, Tell the players, Check the big screen, If something "
            "goes wrong), 17 tick-box items. Only that file changes. make check left to CI.")
    scn = Scn(target="feature/glossary", branches={"main", "feature/glossary"}, body=body)
    code, line, fake = _run(kind, scn, monkeypatch, capsys)
    assert code == 0 and merged(fake)
    (m,) = line["report"]["merged"]
    assert (m["number"], m["target"], m["closes"]) == (7, "feature/glossary", [1])
    assert "closes no open issue" not in line["summary"]
    # The merger closes the step's issue itself (the forge does that only on the default branch).
    assert [c for c in fake.calls if c[0] in ("PUT", "PATCH") and c[1].endswith("/issues/1")], fake.calls


def test_a_forge_that_says_nothing_about_the_merge_leaves_nulls_and_the_ticks_own_time(kind, monkeypatch, capsys):
    code, line, fake = _run(kind, SCENARIOS["merged_into_default"], monkeypatch, capsys, merge_answers=False)
    assert code == 0 and merged(fake)
    (m,) = line["report"]["merged"]
    assert m["merge_commit"] is None and m["by"] is None
    assert m["at"].endswith("Z") and len(m["at"]) == 20  # the tick's own clock, as UTC


def test_a_tick_that_could_not_look_writes_no_report(kind, monkeypatch, capsys):
    code, line, _fake = _run(kind, Scn(), monkeypatch, capsys, cfg_text=factory_yml(kind) + "tiers: nonsense\n")
    assert code == 1 and "factory.yml on main is invalid" in line["summary"]
    assert list(line) == ["summary", "actions"]


def test_a_repository_without_factory_yml_writes_no_report(kind, monkeypatch, capsys):
    scn = Scn()
    monkeypatch.setitem(scn.files, ("main", "factory.yml"), None)
    code, line, _fake = _run(kind, scn, monkeypatch, capsys)
    assert code == 0 and list(line) == ["summary", "actions"] and line["actions"] == []


def test_the_fixture_is_what_the_merger_prints(monkeypatch, capsys):
    lines = {}
    for forge in ("gitlab", "github"):
        for name, scn in SCENARIOS.items():
            _code, line, _fake = _run(forge, scn, monkeypatch, capsys)
            lines[f"{forge}_{name}"] = line
    text = json.dumps(lines, indent=2, sort_keys=False) + "\n"
    if os.environ.get("UPDATE_MERGER_REPORT_FIXTURE"):
        os.makedirs(os.path.dirname(FIXTURE), exist_ok=True)
        with open(FIXTURE, "w", encoding="utf-8") as fh:
            fh.write(text)
    with open(FIXTURE, encoding="utf-8") as fh:
        assert fh.read() == text, "run with UPDATE_MERGER_REPORT_FIXTURE=1 and review the change"

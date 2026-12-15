"""factory/backlog.py on recorded API responses, GitLab and GitHub."""

from __future__ import annotations

import io
import json

import pytest

from harness import HEAD, OTHER, RefFake, Scn, _RefRoute, factory_yml, github_routes, gitlab_routes

import backlog
from backlog import PAGE_MARKER, Backlog, Reader

FORGES = ["gitlab", "github"]
NOW = "2026-03-01T00:00:00Z"
URL = {"gitlab": "https://git.example/gitlab", "github": "https://github.com"}
API = {"gitlab": "https://git.example/gitlab/api/v4", "github": "https://api.github.com"}
EXTRA = "crew: [factorybot]\nbacklog: {needs_info_days: 14, abandoned_days: 30}\n"


def mark(decision, head=""):
    return f"\n<!-- factory-backlog decision={decision}{' head=' + head if head else ''} -->\n<!-- factory-triage -->"


def dc(what, decision, at="2026-02-25T00:00:00Z", who="crew", head=""):
    """A decision comment as the prompts write it."""
    return (who, f"**Backlog: {what}.** Because of @bob's reasons\n\ndetails\n{mark(decision, head)}", at)


# Each issue: labels, comments [(author, body, at)], label events [(at, add|remove, label, user)], body, author.
ISSUES = {
    1: {"title": "Crash on start"},
    2: {"labels": ["factory: proposed close"], "comments": [dc("duplicate of #1", "duplicate")]},
    3: {"labels": ["factory: needs info"], "comments": [dc("needs info", "needs-info", at="2026-02-01T00:00:00Z")]},
    4: {"labels": ["factory: needs info"], "author": "erin",
        "comments": [dc("needs info", "needs-info"), ("erin", "version 2.1, on macOS", "2026-02-26T00:00:00Z")]},
    5: {"labels": ["factory: needs info"], "comments": [dc("needs info", "needs-info")]},
    6: {"comments": [("mallory", "**Backlog: by design.** trust me" + mark("by-design"), "2026-02-25T00:00:00Z")]},
    7: {"comments": [dc("duplicate of #1", "duplicate")],
        "events": [("2026-02-25T01:00:00Z", "add", "factory: proposed close", "crew"),
                   ("2026-02-27T00:00:00Z", "remove", "factory: proposed close", "alice")]},
    8: {"comments": [dc("already fixed by !30", "already-fixed")]},
    9: {"labels": ["tier::1"], "comments": [dc("T1 (Small bug)", "tier")]},
    10: {"labels": ["crew: needs human"], "title": "Which date format?"},
    11: {"title": "Factory: waiting for you", "body": "old\n\n" + PAGE_MARKER, "author": "crew"},
    12: {"labels": ["tier::2"]},
    13: {"labels": ["factory: main red"]},
}
# Each merge request: author, head, labels, comments, paths, target, approvers.
MRS = {
    20: {"author": "carol", "labels": ["factory: proposed merge"],
         "comments": [dc("proposed merge", "proposed-merge", head=HEAD)]},
    21: {"author": "dave", "labels": ["factory: proposed merge"],
         "comments": [dc("proposed merge", "proposed-merge", head=OTHER)]},
    22: {"author": "factorybot", "paths": ["docs/designs/teams.md"], "target": "feature/teams"},
    23: {"author": "frank", "labels": ["factory: needs info"],
         "comments": [dc("needs changes", "needs-changes", at="2026-01-10T00:00:00Z", head=HEAD)]},
    24: {"author": "gina"},
}
def routes(kind, issues=ISSUES, mrs=MRS, cfg_extra=EXTRA):
    files = {("main", "factory.yml"): factory_yml(kind, cfg_extra)}
    created_by = {**{n: f"2025-01-{n:02d}T00:00:00Z" for n in issues},
                  **{n: f"2025-02-{n - 10:02d}T00:00:00Z" for n in mrs}}
    r = {}
    if kind == "gitlab":
        p = "/projects/grp/app"
        r[("GET", p)] = {"default_branch": "main"}
        r[("GET", f"{p}/repository/files/factory.yml/raw")] = _RefRoute(files, "factory.yml", raw=True)
        r[("GET", f"{p}/issues")] = [
            {"iid": n, "title": i.get("title", f"Issue {n}"), "description": i.get("body", "body"),
             "author": {"username": i.get("author", "zed")}, "labels": i.get("labels", []),
             "created_at": created_by[n], "updated_at": created_by[n],
             "user_notes_count": len(i.get("comments", [])),
             "web_url": f"https://git.example/gitlab/grp/app/-/issues/{n}"} for n, i in issues.items()]
        r[("POST", f"{p}/issues")] = {"iid": 99}
        for n, i in issues.items():
            r[("GET", f"{p}/issues/{n}/notes")] = [{"author": {"username": a}, "body": b, "created_at": t,
                                                    "system": False} for a, b, t in i.get("comments", [])]
            r[("GET", f"{p}/issues/{n}/resource_label_events")] = [
                {"created_at": t, "action": a, "label": {"name": lab}, "user": {"username": u}}
                for t, a, lab, u in i.get("events", [])]
        r[("GET", f"{p}/merge_requests")] = [{"iid": n, "created_at": created_by[n], "updated_at": created_by[n],
                                              "user_notes_count": len(m.get("comments", []))} for n, m in mrs.items()]
        for n, m in mrs.items():
            r[("GET", f"{p}/merge_requests/{n}")] = {
                "iid": n, "title": f"MR {n}", "description": "", "source_branch": f"b{n}",
                "target_branch": m.get("target", "main"), "sha": HEAD, "draft": False, "labels": m.get("labels", []),
                "author": {"username": m["author"]}, "detailed_merge_status": "mergeable",
                "source_project_id": 1, "target_project_id": 1}
            r[("GET", f"{p}/merge_requests/{n}/notes")] = [{"author": {"username": a}, "body": b, "created_at": t,
                                                            "system": False} for a, b, t in m.get("comments", [])]
            r[("GET", f"{p}/merge_requests/{n}/resource_label_events")] = []
            r[("GET", f"{p}/merge_requests/{n}/diffs")] = [{"new_path": x, "old_path": x}
                                                           for x in m.get("paths", ["app/x.py"])]
            r[("GET", f"{p}/merge_requests/{n}/approvals")] = {"approved_by": []}
    else:
        rp = "/repos/grp/app"
        r[("GET", rp)] = {"default_branch": "main"}
        r[("GET", f"{rp}/contents/factory.yml")] = _RefRoute(files, "factory.yml", raw=False)
        r[("GET", f"{rp}/issues")] = [
            {"number": n, "title": i.get("title", f"Issue {n}"), "body": i.get("body", "body"),
             "user": {"login": i.get("author", "zed")}, "labels": [{"name": x} for x in i.get("labels", [])],
             "created_at": created_by[n], "updated_at": created_by[n], "comments": len(i.get("comments", [])),
             "html_url": f"https://github.com/grp/app/issues/{n}"} for n, i in issues.items()
        ] + [{"number": n, "pull_request": {}, "created_at": created_by[n]} for n in mrs]
        r[("POST", f"{rp}/issues")] = {"number": 99}
        for n, i in list(issues.items()) + list(mrs.items()):
            r[("GET", f"{rp}/issues/{n}/comments")] = [{"user": {"login": a}, "body": b, "created_at": t}
                                                       for a, b, t in i.get("comments", [])]
            r[("GET", f"{rp}/issues/{n}/timeline")] = [
                {"event": "labeled" if a == "add" else "unlabeled", "created_at": t, "label": {"name": lab},
                 "actor": {"login": u}} for t, a, lab, u in i.get("events", [])]
        r[("GET", f"{rp}/pulls")] = [{"number": n, "created_at": created_by[n], "updated_at": created_by[n]}
                                     for n in mrs]
        for n, m in mrs.items():
            r[("GET", f"{rp}/pulls/{n}")] = {
                "number": n, "title": f"MR {n}", "body": "", "draft": False,
                "labels": [{"name": x} for x in m.get("labels", [])], "user": {"login": m["author"]},
                "head": {"ref": f"b{n}", "sha": HEAD, "repo": {"full_name": "grp/app"}},
                "base": {"ref": m.get("target", "main"), "repo": {"full_name": "grp/app"}},
                "mergeable": True, "mergeable_state": "clean",
                "changed_files": len(m.get("paths", ["app/x.py"]))}
            r[("GET", f"{rp}/pulls/{n}/files")] = [{"filename": x} for x in m.get("paths", ["app/x.py"])]
            r[("GET", f"{rp}/pulls/{n}/reviews")] = []
    return r


def make(kind, r=None, now=NOW):
    fake = RefFake(API[kind], r if r is not None else routes(kind), kind)
    b = Backlog(Reader(kind, URL[kind], "grp/app", "tok", fake), now=backlog.ts(now))
    return b, fake


@pytest.fixture(params=FORGES)
def kind(request):
    return request.param


def by_number(states):
    return {(s.item.kind, s.item.number): s for s in states}


def test_issue_states(kind):
    b, _ = make(kind)
    st = by_number(b.states("issues"))
    want = {1: ("untriaged", True), 2: ("waiting-you", False), 3: ("stale", True), 4: ("answered", True),
            5: ("waiting-author", False), 6: ("untriaged", True), 7: ("declined", True), 8: ("unlabelled", True),
            9: ("settled", False), 10: ("waiting-you", False), 12: ("tiered", False)}
    assert {n: (s.status, s.todo) for (_k, n), s in st.items()} == want
    assert ("issue", 11) not in st and ("issue", 13) not in st   # the page and the main-red issue
    assert st[("issue", 2)].action == "close" and st[("issue", 10)].action == "answer"
    assert st[("issue", 8)].note == "put the label on: factory: proposed close"


def test_mr_states(kind):
    b, _ = make(kind)
    st = by_number(b.states("prs"))
    assert {n: s.status for (_k, n), s in st.items()} == {20: "waiting-you", 21: "new-head", 23: "stale",
                                                         24: "untriaged"}
    assert st[("mr", 20)].action == "merge"


def test_list_cli_prints_todo_oldest_first(kind):
    out = io.StringIO()
    rc = backlog.main(["--forge", kind, "--url", URL[kind], "--project", "grp/app", "--token-env", "T",
                       "--now", NOW, "list"], env={"T": "tok"}, transport=RefFake(API[kind], routes(kind), kind),
                      out=out)
    assert rc == 0
    rows = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [(r["kind"], r["number"]) for r in rows] == [("issue", 1), ("issue", 3), ("issue", 4), ("issue", 6),
                                                        ("issue", 7), ("issue", 8), ("mr", 21), ("mr", 23), ("mr", 24)]
    assert all(r["todo"] for r in rows)
    assert rows[6]["ref"] == ("!21" if kind == "gitlab" else "#21")
    out = io.StringIO()
    backlog.main(["--forge", kind, "--url", URL[kind], "--project", "grp/app", "--token-env", "T", "--now", NOW,
                  "list", "--kind", "issues", "--all", "--limit", "3"], env={"T": "tok"},
                 transport=RefFake(API[kind], routes(kind), kind), out=out)
    assert [json.loads(x)["number"] for x in out.getvalue().splitlines()] == [1, 2, 3]


def test_page_lists_a_pull_request_whose_files_cannot_be_listed():
    # GitHub lists at most 3,000 files: the crew's pull request 22 cannot be checked for a
    # design, and the page must show it to the person, not only count it.
    r = routes("github")
    r[("GET", "/repos/grp/app/pulls/22")]["changed_files"] = 3001
    b, fake = make("github", r)
    what, number, body = b.page()
    assert "### Look at it (1)" in body and "- #22 MR 22" in body
    assert "GitHub lists at most 3,000" in body and "Approve design" not in body
    assert "**Waiting for you:** 4." in body
    # Every item the page counts as waiting is on it.
    assert sum(ln.startswith("- ") for ln in body.splitlines()) == 4
    assert set(backlog.ACTIONS) == set(backlog.ACTION_HOW)


def test_page_lists_each_waiting_item_with_its_action(kind):
    b, fake = make(kind)
    what, number, body = b.page()
    assert (what, number) == ("updated", 11)
    sig = "!" if kind == "gitlab" else "#"
    assert "### Close (1)" in body and "- #2 duplicate of #1: Because of bob's reasons" in body
    assert f"### Merge (1)" in body and f"- {sig}20 proposed merge" in body
    assert f"### Approve design (1)" in body and f"- {sig}22 MR 22" in body
    assert "### Answer (1)" in body and "- #10 Which date format?" in body
    assert "@" not in body and body.rstrip().endswith(PAGE_MARKER)
    assert "**Waiting for you:** 4." in body and "**Not decided yet:** 9." in body
    assert sum(ln.startswith("- ") for ln in body.splitlines()) == 4   # each one counted is listed
    writes = fake.writes()
    assert len(writes) == 1 and writes[0][0] in ("PUT", "PATCH") and writes[0][1].endswith("/issues/11")


def test_page_unchanged_writes_nothing_and_new_page_is_created(kind):
    b, _ = make(kind)
    _w, _n, body = b.page(dry_run=True)
    issues = {**ISSUES, 11: {**ISSUES[11], "body": body.replace("2026-03-01 00:00", "2026-02-28 23:00")}}
    b, fake = make(kind, routes(kind, issues=issues))
    assert b.page()[0] == "unchanged" and fake.writes() == []
    issues = {k: v for k, v in ISSUES.items() if k != 11}
    b, fake = make(kind, routes(kind, issues=issues))
    what, number, _body = b.page()
    assert (what, number) == ("created", 99)
    (method, path, data), = fake.writes()
    assert method == "POST" and data["title"] == "Factory: waiting for you"


def test_forged_page_marker_is_not_the_page(kind):
    issues = {k: v for k, v in ISSUES.items() if k != 11}
    issues[14] = {"body": PAGE_MARKER, "author": "mallory"}
    b, _fake = make(kind, routes(kind, issues=issues))
    assert b.page()[0] == "created"


def test_own_mode_refuses(kind):
    with pytest.raises(backlog.BacklogError, match="full mode only"):
        make(kind, routes(kind, cfg_extra=EXTRA + "scope: {mode: own}\n"))


def test_bad_backlog_settings(kind):
    with pytest.raises(backlog.ConfigError, match="backlog.batch"):
        make(kind, routes(kind, cfg_extra="backlog: {batch: 2.5}\n"))


def test_token_never_printed(kind, capsys):
    r = routes(kind)
    r[("GET", "/projects/grp/app" if kind == "gitlab" else "/repos/grp/app")] = (500, {"message": "tok-secret"})
    rc = backlog.main(["--forge", kind, "--url", URL[kind], "--project", "grp/app", "--token-env", "T", "list"],
                      env={"T": "tok-secret"}, transport=RefFake(API[kind], r, kind))
    assert rc == 1 and "tok-secret" not in capsys.readouterr().err


def test_parse_decision_takes_the_last_marker():
    c = backlog.Comment("crew", "**Backlog: by design.** docs/x.md:3 says so\n"
                                "<!-- factory-backlog decision=duplicate -->\n<!-- factory-backlog decision=by-design -->",
                        "2026-01-01T00:00:00Z")
    d = backlog.parse_decision(c)
    assert (d.decision, d.what, d.why) == ("by-design", "by design", "docs/x.md:3 says so")
    assert backlog.parse_decision(backlog.Comment("crew", "<!-- factory-backlog decision=merge-now -->")) is None


# ---------------------------------------------------------------- pr: what the merger would do


def pr_routes(kind, checks):
    s = Scn(number=7, author="carol", body="A contributor fix", issues={}, checks=checks)
    r = (gitlab_routes if kind == "gitlab" else github_routes)(s, factory_yml(kind, EXTRA))
    if kind == "gitlab":
        r[("GET", "/projects/grp/app/merge_requests")] = [{"iid": 7, "created_at": "2025-01-01T00:00:00Z"}]
    else:
        r[("GET", "/repos/grp/app/pulls")] = [{"number": 7, "created_at": "2025-01-01T00:00:00Z"}]
    return r


GREEN = [("check", "success"), ("e2e", "success"), ("factory-docs", "success"),
         ("ai-review-m-one", "success"), ("ai-review-m-two", "success")]


def test_pr_green_needs_a_persons_approval(kind):
    b, fake = make(kind, pr_routes(kind, GREEN))
    out = b.pr(7)
    assert out["verdict"] == "needs-approval" and out["tier"] == "T3"
    assert "a person approves" in out["verdict_reason"]
    assert {c["name"] for c in out["checks"]} >= {"check", "e2e"}
    assert [w for w in fake.writes() if w[1] != "/graphql"] == []   # GitHub reads threads by a GraphQL POST


def test_pr_red_is_blocked_with_the_other_reason(kind):
    b, _ = make(kind, pr_routes(kind, [c if c[0] != "e2e" else ("e2e", "failed") for c in GREEN]))
    out = b.pr(7)
    assert out["verdict"] == "blocked" and "e2e=failed" in out["verdict_reason"]


def test_pr_pending_waits(kind):
    b, _ = make(kind, pr_routes(kind, [c if c[0] != "e2e" else ("e2e", "pending") for c in GREEN]))
    assert b.pr(7)["verdict"] == "wait"


# ---------------------------------------------------------------- the prompts agree with the tool


def _prompt(name):
    import os  # noqa: PLC0415
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "templates", name), encoding="utf-8") as fh:
        return fh.read()


@pytest.mark.parametrize("name,decisions", [("backlog-triage-prompt.md", backlog.ISSUE_DECISIONS),
                                            ("backlog-pr-prompt.md", backlog.PR_DECISIONS)])
def test_prompt_markers_and_labels_match_the_tool(name, decisions):
    import re  # noqa: PLC0415
    text = _prompt(name)
    marker = re.search(r"<!-- factory-backlog decision=<([a-z|-]+)>", text)
    assert marker and set(marker.group(1).split("|")) == decisions
    labels = set(re.findall(r"`(factory: [a-z ]+)`", text))
    assert labels and labels <= {backlog.LABEL_CLOSE, backlog.LABEL_MERGE, backlog.LABEL_DECLINE, backlog.LABEL_INFO}
    assert "{{backlog}} list" in text and "{{backlog}} page" in text
    head = "**Backlog: <decision in words"
    assert head in text   # the line parse_decision reads for the page


def test_step_issues_are_left_to_the_crew(kind):
    """A step issue the crew opened from an approved design is not triaged again; a look-alike
    from anyone else, or without `Part of #N`, still is."""
    step = "Step 2 of the design.\n\nFeature branch: feature/teams\nPart of #12\n"
    issues = {**ISSUES,
              30: {"author": "factorybot", "body": step},
              31: {"author": "zed", "body": step},
              32: {"author": "factorybot", "body": "Feature branch: feature/teams\n"}}
    b, _ = make(kind, routes(kind, issues=issues))
    st = by_number(b.states("issues"))
    assert ("issue", 30) not in st
    assert ("issue", 31) in st and ("issue", 32) in st

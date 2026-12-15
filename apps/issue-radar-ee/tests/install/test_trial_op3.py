"""The checks of operation 3 of the life-cycle trial (docs/designs/lifecycle-stand.md, step 10).

Run: python3 -m pytest tests/install/test_trial_op3.py

`testenv/trial/checks/op3.py`, it#d1 to it#d5, against the loopback fake forge and fake factory
gateway of test_trial_op2.py, answering as a repository looks after the move from `factory/` to
`.kcfactory/` (docs/designs/factory-lifecycle.md, "Operation 3"). A moved repository passes on
GitLab and on GitHub; each line of operation 3's Done when broken fails, naming its check. The two
lines that tests show instead of the trial are cited in op3.py and tester.md by test names that
must exist. Nothing here needs a stand, a token or a network.
"""

from __future__ import annotations

import copy
import re
import sys
import urllib.parse
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
INSTALLER = EE.parents[1]
TRIAL = EE / "testenv" / "trial"
sys.path[:0] = [str(TRIAL / "checks"), str(TRIAL), str(EE / "testenv" / "e2e")]
import op3  # noqa: E402
import run as check_run  # noqa: E402
import step  # noqa: E402
from test_trial_op2 import DASH_TOKEN, PERSON_TOKEN, _serve, b64  # noqa: E402

FACTORY_YML = """version: 1
humans: [{human}]
crew: [{crew}]
tiers:
  T1:
    automerge: false
    label: "tier::1"
gate_paths:
  - factory.yml
  - ".kcfactory/**"
  - .gitlab-ci.yml
"""
PACKAGE = ("# Written by the Kiro Crew factory installer (tools/upgrade.py).\n"
           "package 0123456789abcdef\ntag v0.2.0\n"
           f"file {'a' * 64} fcore.py\nfile {'b' * 64} factory-merger.py\nfile {'c' * 64} review/review.sh\n")
CI = "stages: [test]\ninclude:\n  - local: .kcfactory/ci.gitlab.yml\n"
WORKFLOW = "name: factory\njobs:\n  tier:\n    steps:\n      - run: python3 .kcfactory/tier.py factory.yml\n"
MERGER_RUN = ["python3", "-I", ".kcfactory/factory-merger.py", "--once", "--forge", "gitlab"]

# The times of the move: item 1 merged, item 4 merged, the test issue filed after.
T1, T4, T_ISSUE = "2026-11-21T10:00:00.000Z", "2026-11-21T11:00:00.000Z", "2026-11-21T11:30:00Z"
RUNS = [  # newest first, as GET /steps/runs answers
    {"run_id": "r_00000004", "started_at": "2026-11-21T11:05:00Z", "ended_at": "2026-11-21T11:05:20Z", "outcome": "ok"},
    # The run that merges item 4: it starts before item 4's merge and ends after it.
    {"run_id": "r_00000003", "started_at": "2026-11-21T10:59:00Z", "ended_at": "2026-11-21T11:00:20Z", "outcome": "ok"},
    {"run_id": "r_00000002", "started_at": "2026-11-21T10:05:00Z", "ended_at": "2026-11-21T10:05:20Z", "outcome": "ok"},
    {"run_id": "r_00000001", "started_at": "2026-11-21T09:59:00Z", "ended_at": "2026-11-21T10:00:20Z", "outcome": "ok"},
]

GW = "/api/apps/issue-radar-ee"
GL = "/api/v4/projects/ee-trial%2Ftrial-1"
GH = "/repos/acct/trial-1"


def gateway(merger: str = MERGER_RUN, prompt: str = ".kcfactory/triage-prompt.md") -> dict:
    return {
        f"{GW}/bindings": {"bindings": [{"id": "trial-1", "forge": "trial", "project": "REPO"}]},
        f"{GW}/steps": {"steps": [{"binding": "trial-1", "step": "merger", "kind": "command", "run": list(merger)},
                                  {"binding": "other", "step": "merger", "kind": "command",
                                   "run": ["python3", "-I", "factory/factory-merger.py"]}]},
        f"{GW}/config/export": {"version": 1, "bindings": [{"id": "trial-1", "crews": [
            {"name": "Triage", "role": "triager", "prompt_file": prompt},
            {"name": "Alpha", "credential": "trial-crew"}]}]},
        f"{GW}/steps/runs": {"runs": copy.deepcopy(RUNS), "next_offset": None},
    }


def gitlab_answers() -> tuple[dict, dict]:
    p = GL
    files = {"factory.yml": FACTORY_YML.format(human="ee-operator", crew="project_1_bot_crew"),
             ".kcfactory/PACKAGE": PACKAGE, ".kcfactory/factory-merger.py": "# merger\n", ".gitlab-ci.yml": CI}
    tree = lambda path: f"{p}/repository/tree?path={urllib.parse.quote(path, safe='')}&ref=main&per_page=100"  # noqa: E731
    forge = {
        "/api/v4/user": {"username": "ee-operator"},
        p: {"default_branch": "main"},
        tree(".kcfactory"): [{"name": n, "type": t, "path": f".kcfactory/{n}"} for n, t in (
            ("PACKAGE", "blob"), ("fcore.py", "blob"), ("factory-merger.py", "blob"), ("ci.gitlab.yml", "blob"),
            ("review", "tree"), ("journal", "tree"))],
        tree(".kcfactory/journal"): [{"name": "01-installed.md", "type": "blob", "path": ".kcfactory/journal/01-installed.md"}],
        f"{p}/issues/7/resource_label_events?per_page=100": [
            {"action": "add", "label": {"name": "tier::1"}, "user": {"username": "project_1_bot_triager"}}],
        f"{p}/merge_requests?state=all&per_page=100": [
            {"iid": 12, "author": {"username": "project_1_bot_crew"}, "description": "Fix the example.\n\nFixes #7\n"},
            {"iid": 11, "author": {"username": "ee-operator"}, "description": "Item 4 of the move."},
            {"iid": 10, "author": {"username": "ee-operator"}, "description": "The move to .kcfactory/."},
            {"iid": 9, "author": {"username": "ee-operator"}, "description": "Something else.", "state": "closed"}],
        f"{p}/merge_requests/10/diffs?per_page=100": [
            {"old_path": "factory/fcore.py", "new_path": ".kcfactory/fcore.py", "renamed_file": True},
            {"old_path": "factory.yml", "new_path": "factory.yml"}],
        f"{p}/merge_requests/11/diffs?per_page=100": [
            {"old_path": "factory/factory-merger.py", "new_path": "factory/factory-merger.py", "deleted_file": True},
            {"old_path": "factory.yml", "new_path": "factory.yml"}],
        f"{p}/merge_requests/9/diffs?per_page=100": [{"old_path": "README.md", "new_path": "README.md"}],
        f"{p}/merge_requests/12/diffs?per_page=100": [{"old_path": "docs/trial.md", "new_path": "docs/trial.md"}],
        f"{p}/merge_requests/10": {"iid": 10, "state": "merged", "merged_at": T1,
                                   "merged_by": {"username": "project_1_bot_merger"}},
        f"{p}/merge_requests/11": {"iid": 11, "state": "merged", "merged_at": T4,
                                   "merged_by": {"username": "project_1_bot_merger"}},
        f"{p}/merge_requests/12": {"iid": 12, "state": "merged", "merged_by": {"username": "project_1_bot_merger"},
                                   "merged_at": "2026-11-21T12:00:00.000Z", "head_pipeline": {"status": "success"}},
        f"{p}/merge_requests/10/approvals": {"approved_by": [{"user": {"username": "ee-operator"}}]},
        f"{p}/merge_requests/11/approvals": {"approved_by": [{"user": {"username": "ee-operator"}}]},
        f"{p}/merge_requests/12/approvals": {"approved_by": [{"user": {"username": "ee-operator"}}]},
        f"{p}/issues/7": {"iid": 7, "state": "closed", "created_at": T_ISSUE},
    }
    for path, text in files.items():
        forge[f"{p}/repository/files/{urllib.parse.quote(path, safe='')}?ref=main"] = b64(text)
    gw = gateway()
    gw[f"{GW}/bindings"]["bindings"][0]["project"] = "ee-trial/trial-1"
    gw[f"{GW}/acting-as"] = {
        "per_role": True, "you": {"code_host": "ee-operator"},
        "background": {"code_host": "project_1_bot_automation"}, "merge": {"code_host": "project_1_bot_merger"},
        "triage": {"code_host": "project_1_bot_triager"}, "crews": {"c_1": {"code_host": "project_1_bot_crew"}}}
    return forge, gw


def github_answers() -> tuple[dict, dict]:
    r = GH
    files = {"factory.yml": FACTORY_YML.format(human="acct", crew="kf-crew[bot]"),
             ".kcfactory/PACKAGE": PACKAGE, ".kcfactory/factory-merger.py": "# merger\n",
             ".github/workflows/factory.yml": WORKFLOW}
    forge = {
        "/user": {"login": "acct"},
        r: {"default_branch": "main"},
        f"{r}/contents/.kcfactory?ref=main": [{"name": n, "type": t, "path": f".kcfactory/{n}"} for n, t in (
            ("PACKAGE", "file"), ("fcore.py", "file"), ("factory-merger.py", "file"), ("journal", "dir"))],
        f"{r}/contents/.kcfactory/journal?ref=main": [{"name": "01-installed.md", "type": "file"}],
        f"{r}/issues/3/events?per_page=100": [
            {"event": "labeled", "label": {"name": "tier::1"}, "actor": {"login": "kf-triager[bot]"}}],
        # As GitHub lists them: a merged pull request is `closed`, with its merged_at.
        f"{r}/pulls?state=all&per_page=100": [
            {"number": 7, "user": {"login": "acct"}, "body": "Closed unmerged.", "state": "closed", "merged_at": None},
            {"number": 6, "user": {"login": "kf-crew[bot]"}, "body": "Fixes #3", "state": "closed",
             "merged_at": "2026-11-21T12:00:00Z"},
            {"number": 5, "user": {"login": "acct"}, "body": "Item 4.", "state": "closed",
             "merged_at": "2026-11-21T11:00:00Z"},
            {"number": 4, "user": {"login": "acct"}, "body": "The move.", "state": "closed",
             "merged_at": "2026-11-21T10:00:00Z"}],
        f"{r}/pulls/7/files?per_page=100": [{"filename": "factory/factory-merger.py", "status": "removed"}],
        f"{r}/pulls/4/files?per_page=100": [{"filename": ".kcfactory/fcore.py", "status": "renamed",
                                              "previous_filename": "factory/fcore.py"}],
        f"{r}/pulls/5/files?per_page=100": [{"filename": "factory/factory-merger.py", "status": "removed"}],
        f"{r}/pulls/6/files?per_page=100": [{"filename": "docs/trial.md", "status": "modified"}],
        f"{r}/pulls/4": {"number": 4, "merged": True, "merged_at": "2026-11-21T10:00:00Z",
                         "merged_by": {"login": "kf-merger[bot]"}},
        f"{r}/pulls/5": {"number": 5, "merged": True, "merged_at": "2026-11-21T11:00:00Z",
                         "merged_by": {"login": "kf-merger[bot]"}},
        f"{r}/pulls/6": {"number": 6, "merged": True, "merged_at": "2026-11-21T12:00:00Z",
                         "merged_by": {"login": "kf-merger[bot]"}},
        f"{r}/issues/3": {"number": 3, "state": "closed", "created_at": T_ISSUE},
    }
    for n in (4, 5, 6):
        forge[f"{r}/pulls/{n}/reviews?per_page=100"] = [{"state": "APPROVED", "user": {"login": "acct"}}]
    for path, text in files.items():
        forge[f"{r}/contents/{path}?ref=main"] = b64(text)
    gw = gateway()
    gw[f"{GW}/bindings"]["bindings"][0]["project"] = "acct/trial-1"
    gw[f"{GW}/accounts/github/pass?binding=trial-1"] = {"apps": [
        {"role": role, "name": f"kf-{role}", "state": "ready", "login": f"kf-{role}[bot]"}
        for role in ("automation", "triager", "merger", "crew")]}
    return forge, gw


@pytest.fixture
def stand(tmp_path, monkeypatch):
    """start(kind, forge answers, gateway answers) -> exit code; the run folder is tmp_path/run."""
    monkeypatch.setenv("TRIAL_WAIT_SECS", "0")
    servers = []
    (tmp_path / "person").write_text(PERSON_TOKEN + "\n")
    (tmp_path / "dash").write_text(DASH_TOKEN + "\n")

    def start(kind, forge_ans, gw_ans):
        fsrv, _ = _serve("forge", forge_ans)
        gsrv, ghandler = _serve("gateway", gw_ans)
        servers.extend([fsrv, gsrv])
        repo, issue = ("ee-trial/trial-1", "7") if kind == "gitlab" else ("acct/trial-1", "3")
        rc = check_run.main(["run.py", "3", "--forge", kind, "--repo", repo, "--issue", issue,
                             "--run", str(tmp_path / "run"), "--api-base", f"http://127.0.0.1:{fsrv.server_port}",
                             "--token-file", str(tmp_path / "person"),
                             "--gateway-url", f"http://127.0.0.1:{gsrv.server_port}",
                             "--gateway-token-file", str(tmp_path / "dash")])
        start.gateway_seen = ghandler.seen
        return rc

    yield start
    for s in servers:
        s.shutdown()


def recs(tmp_path) -> dict:
    return step._latest(tmp_path / "run")


def statuses(tmp_path) -> dict:
    return {k: v["status"] for k, v in recs(tmp_path).items()}


GOOD = {"it#d1": "ok", "it#d2": "ok", "it#d3": "ok", "it#d4": "ok", "it#d5": "ok", "it#k1": "ok"}


# ---------------------------------------------------------------- a moved repository passes

@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_moved_repository_passes(tmp_path, stand, kind, capsys):
    f, g = gitlab_answers() if kind == "gitlab" else github_answers()
    rc = stand(kind, f, g)
    assert statuses(tmp_path) == GOOD, {k: v["actual"] for k, v in recs(tmp_path).items()}
    assert rc == 0, capsys.readouterr().out


def test_the_checks_are_operation_3s_and_the_frame_runs_them():
    assert [c[0] for c in op3.CHECKS] == ["it#d1", "it#d2", "it#d3", "it#d4", "it#d5"]
    checks, fn = check_run.operation_checks("3")
    assert checks is op3.CHECKS and fn is op3.run


def test_the_merger_runs_are_read_page_by_page_for_the_binding(tmp_path, stand):
    f, g = gitlab_answers()
    page1 = {"runs": RUNS[:2], "next_offset": 2}
    g[f"{GW}/steps/runs?binding=trial-1&step=merger&limit=100&offset=0"] = page1
    g[f"{GW}/steps/runs?binding=trial-1&step=merger&limit=100&offset=2"] = {"runs": RUNS[2:], "next_offset": None}
    g.pop(f"{GW}/steps/runs")
    stand("gitlab", f, g)
    assert statuses(tmp_path) == GOOD, {k: v["actual"] for k, v in recs(tmp_path).items()}
    seen = [p for _, p in stand.gateway_seen if "/steps/runs" in p]
    assert seen == [f"{GW}/steps/runs?binding=trial-1&step=merger&limit=100&offset=0",
                    f"{GW}/steps/runs?binding=trial-1&step=merger&limit=100&offset=2"]


# ---------------------------------------------------------------- each line broken fails, naming it

def _f(path):
    return f"{GL}/repository/files/{urllib.parse.quote(path, safe='')}?ref=main"


def _tree(path):
    return f"{GL}/repository/tree?path={urllib.parse.quote(path, safe='')}&ref=main&per_page=100"


def _no_tag(f, g):
    f[_f(".kcfactory/PACKAGE")] = b64(PACKAGE.replace("tag v0.2.0\n", ""))


def _no_merger(f, g):
    f.pop(_f(".kcfactory/factory-merger.py"))


def _package_file_left(f, g):
    f[_f("factory/fcore.py")] = b64("# fcore\n")


def _journal_at_root(f, g):
    f[_tree(".kcfactory")].append({"name": "01-installed.md", "type": "blob", "path": ".kcfactory/01-installed.md"})


def _journal_empty(f, g):
    f[_tree(".kcfactory/journal")] = []


def _old_gate_kept(f, g):
    f[_f("factory.yml")] = b64(FACTORY_YML.format(human="ee-operator", crew="project_1_bot_crew") + '  - "factory/**"\n')


def _new_gate_missing(f, g):
    f[_f("factory.yml")] = b64(FACTORY_YML.format(human="ee-operator", crew="project_1_bot_crew")
                               .replace('  - ".kcfactory/**"\n', ""))


def _ci_names_old(f, g):
    f[_f(".gitlab-ci.yml")] = b64("include:\n  - local: factory/ci.gitlab.yml\n")


def _step_old_path(f, g):
    g[f"{GW}/steps"]["steps"][0]["run"] = ["python3", "-I", "factory/factory-merger.py", "--once"]


def _no_step(f, g):
    g[f"{GW}/steps"]["steps"].pop(0)


def _prompt_old(f, g):
    g[f"{GW}/config/export"]["bindings"][0]["crews"][0]["prompt_file"] = "factory/triage-prompt.md"


def _no_item_4(f, g):
    f[f"{GL}/merge_requests?state=all&per_page=100"] = [m for m in f[f"{GL}/merge_requests?state=all&per_page=100"]
                                                       if m["iid"] != 11]


def _item_1_by_person(f, g):
    f[f"{GL}/merge_requests/10"]["merged_by"]["username"] = "ee-operator"


def _item_4_not_approved(f, g):
    f[f"{GL}/merge_requests/11/approvals"] = {"approved_by": [{"user": {"username": "project_1_bot_crew"}}]}


def _no_ok_run_between(f, g):
    for r in g[f"{GW}/steps/runs"]["runs"]:
        if T1 < r["started_at"].replace("Z", ".000Z") < T4:
            r["outcome"] = "failed"


def _only_item_4s_run_between(f, g):
    # The one run that starts between the merges is the run that merges item 4: it ends after it.
    g[f"{GW}/steps/runs"]["runs"] = [r for r in g[f"{GW}/steps/runs"]["runs"] if r["run_id"] != "r_00000002"]


def _no_ok_run_after_4(f, g):
    g[f"{GW}/steps/runs"]["runs"] = [r for r in g[f"{GW}/steps/runs"]["runs"] if r["started_at"] < "2026-11-21T11:00"]


def _issue_not_closed(f, g):
    f[f"{GL}/issues/7"]["state"] = "opened"


def _issue_before_move(f, g):
    f[f"{GL}/issues/7"]["created_at"] = "2026-11-21T10:30:00Z"


BROKEN = [
    # it#d1: the package is in .kcfactory/, on a release, with the merger and the journal moved
    ("it#d1", _no_tag, "no `tag` line"),
    ("it#d1", _no_merger, ".kcfactory/factory-merger.py"),
    ("it#d1", _package_file_left, "factory/fcore.py"),
    ("it#d1", _journal_at_root, ".kcfactory/01-installed.md"),
    ("it#d1", _journal_empty, ".kcfactory/journal/"),
    # it#d2: the gate paths and the CI entry name the new folder only
    ("it#d2", _old_gate_kept, "factory/**"),
    ("it#d2", _new_gate_missing, ".kcfactory/**"),
    ("it#d2", _ci_names_old, "factory/ci.gitlab.yml"),
    # it#d3: the gateway runs the factory's merger and the triager's prompt from .kcfactory/
    ("it#d3", _step_old_path, "factory/factory-merger.py"),
    ("it#d3", _no_step, "no merger step"),
    ("it#d3", _prompt_old, "factory/triage-prompt.md"),
    # it#d4: one run of the merger step between each item, and the run after item 1 merges
    ("it#d4", _no_item_4, "item 4"),
    ("it#d4", _item_1_by_person, "!10 merged by ee-operator"),
    ("it#d4", _item_4_not_approved, "!11 is not approved by the person"),
    ("it#d4", _no_ok_run_between, "after item 1"),
    ("it#d4", _only_item_4s_run_between, "ended before item 4 merged"),
    ("it#d4", _no_ok_run_after_4, "after item 4"),
    # it#d5: the test issue went the whole way after the move
    ("it#d5", _issue_not_closed, "not closed"),
    ("it#d5", _issue_before_move, "before item 4"),
]


@pytest.mark.parametrize("cid, brk, why", BROKEN, ids=[f"{c}-{b.__name__}" for c, b, _ in BROKEN])
def test_each_line_broken_fails_naming_it(tmp_path, stand, cid, brk, why):
    f, g = gitlab_answers()
    brk(f, g)
    assert stand("gitlab", f, g) != 0
    st, r = statuses(tmp_path), recs(tmp_path)
    assert st[cid] == "mismatch", r[cid]["actual"]
    assert why in r[cid]["actual"], r[cid]["actual"]
    # The other checks still read what they read: only it#d5 needs it#d4's item 4.
    others = {k: v for k, v in st.items() if k != cid and not (cid == "it#d4" and k == "it#d5")}
    assert set(others.values()) == {"ok"}, {k: r[k]["actual"] for k in others if others[k] != "ok"}


def test_without_item_4_the_test_issue_is_blocked_not_passed(tmp_path, stand):
    f, g = gitlab_answers()
    _no_item_4(f, g)
    stand("gitlab", f, g)
    st, r = statuses(tmp_path), recs(tmp_path)
    assert st["it#d5"] == "blocked" and "it#d4" in r["it#d5"]["actual"]


def test_a_used_dashboard_token_blocks_what_reads_the_gateway(tmp_path, stand):
    f, g = gitlab_answers()
    (tmp_path / "dash").write_text("an-old-token-0123456789\n")
    stand("gitlab", f, g)
    st = statuses(tmp_path)
    assert st["it#d1"] == "ok" and st["it#d2"] == "ok"
    assert st["it#d3"] == "blocked" and st["it#d4"] == "blocked"


def test_without_the_persons_token_every_check_is_blocked(tmp_path, stand):
    f, g = gitlab_answers()
    f["/api/v4/user"] = (401, {"message": "401"})
    assert stand("gitlab", f, g) != 0
    st = statuses(tmp_path)
    assert all(st[f"it#d{i}"] == "blocked" for i in range(1, 6))


# ---------------------------------------------------------------- what tests show instead of the trial

def test_the_cited_tests_exist():
    """The two lines of operation 3's Done when that tests show are cited by name, not repeated:
    each name must be a test of the file op3.CITED gives."""
    assert set(op3.CITED) == {"each refusal of the table", "a crew's merge request that adds .kcfactory/"}
    for _line, (path, names) in op3.CITED.items():
        text = (INSTALLER / path).read_text(encoding="utf-8")
        for name in names:
            assert re.search(rf"(?m)^def {re.escape(name)}\(", text), f"{path}::{name}"
    doc = op3.__doc__
    for _line, (path, names) in op3.CITED.items():
        for name in names:
            assert name in doc, name

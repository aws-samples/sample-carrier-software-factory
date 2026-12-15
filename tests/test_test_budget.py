"""tools/test_budget.py (#102): test lines against product lines, and the weekly issue."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import urllib.parse

import pytest

from harness import ROOT

_spec = importlib.util.spec_from_file_location("test_budget", os.path.join(ROOT, "tools", "test_budget.py"))
tb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tb)


def _git(repo, *args, date=None):
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True, env=env)


def _commit(repo, files, date):
    for p, body in files.items():
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text(body)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "c", date=date)


def test_kinds():
    assert tb.kind("tests/test_x.py") == "test"
    assert tb.kind("apps/factory-costs/tests/test_y.py") == "test"
    assert tb.kind("apps/issue-radar-ee/ui/tests-ee/A.test.tsx") == "test"
    assert tb.kind("factory/fcore.py") == "product" and tb.kind("review/review.sh") == "product"
    assert tb.kind("apps/issue-radar-ee/ui/issue-radar-ee/ee/X.tsx") == "product"
    for skipped in ("README.md", "tests/README.md", ".factory/replay/merger/1.json", "tests/fixtures/a.py",
                    "apps/factory-costs/ui/dist/app.js", "factory.yml"):
        assert tb.kind(skipped) is None, skipped


def test_counts_at_head_and_lines_added_in_the_window(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    old = "2020-01-01T00:00:00+00:00"
    _commit(repo, {"factory/a.py": "a\n\nb\n", "tests/test_a.py": "t\n", "docs/x.md": "words\n" * 50}, old)
    now = __import__("datetime").datetime.now().astimezone().isoformat()
    _commit(repo, {"factory/b.py": "x\ny\n", "tests/test_a.py": "t\nu\nv\nw\n", "tests/fixtures/f.py": "f\n" * 9}, now)
    rec = tb.measure(str(repo), 7)
    assert (rec["test_lines"], rec["product_lines"]) == (4, 4)      # blank lines and docs not counted
    assert rec["ratio"] == 1.0
    assert (rec["test_added"], rec["product_added"]) == (3, 2)      # the old commit is outside the window
    assert rec["churn"] == 1.5
    assert rec["grew_most"] == [{"file": "tests/test_a.py", "added": 3}]


class _Fake:
    def __init__(self, issues):
        self.issues, self.calls = issues, []

    def __call__(self, req, timeout):
        body = urllib.parse.parse_qs(req.data.decode()) if req.data else {}
        self.calls.append((req.get_method(), req.full_url, {k: v[0] for k, v in body.items()}))
        out = self.issues if req.get_method() == "GET" else {"iid": 9}
        return io.BytesIO(json.dumps(out).encode())


REC = {"date": "2026-11-17", "commit": "c" * 40, "test_lines": 10, "product_lines": 20, "ratio": 0.5,
       "days": 7, "test_added": 8, "product_added": 10, "churn": 0.8,
       "grew_most": [{"file": "tests/test_a.py", "added": 8}]}
ENV = {"FACTORY_ISSUE_TOKEN": "tok", "CI_API_V4_URL": "https://gl.example/api/v4", "CI_PROJECT_ID": "7"}


def test_a_high_churn_opens_one_issue_then_updates_it(monkeypatch):
    fake = _Fake([{"iid": 3, "description": "a person's issue"}])
    monkeypatch.setattr(tb.urllib.request, "urlopen", fake)
    assert tb.report_issue(REC, ENV) == "opened #9"
    post = fake.calls[-1]
    assert post[0] == "POST" and post[2]["labels"] == "factory"
    assert post[2]["title"] == "Test budget: churn ratio 0.8 this week" and post[2]["description"].startswith(tb.MARK)
    assert "`tests/test_a.py` | 8" in post[2]["description"]
    fake = _Fake([{"iid": 3, "description": "a person's issue"}, {"iid": 9, "description": tb.MARK + "\nold"}])
    monkeypatch.setattr(tb.urllib.request, "urlopen", fake)
    assert tb.report_issue(REC, ENV) == "updated #9"
    assert [c[0] for c in fake.calls] == ["GET", "PUT"] and fake.calls[-1][1].endswith("/projects/7/issues/9")


def test_no_issue_under_the_limit_or_without_a_token(monkeypatch):
    def refuse(req, timeout):
        raise AssertionError("no call")
    monkeypatch.setattr(tb.urllib.request, "urlopen", refuse)
    assert tb.report_issue(dict(REC, churn=0.5), ENV) == "under"
    assert tb.report_issue(dict(REC, churn=None, test_added=0), ENV) == "under"
    assert tb.report_issue(REC, {k: v for k, v in ENV.items() if k != "FACTORY_ISSUE_TOKEN"}) == "no token"


def test_a_week_with_tests_and_no_product_line_opens_the_issue(monkeypatch):
    # The review of 106ba63 (claude-opus-5.5, advisory): churn has no value then.
    fake = _Fake([])
    monkeypatch.setattr(tb.urllib.request, "urlopen", fake)
    assert tb.report_issue(dict(REC, churn=None, product_added=0), ENV) == "opened #9"
    assert "unbounded" in fake.calls[-1][2]["title"]


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_the_script_the_weekly_job_runs_with_an_issue_token_is_a_gate_path():
    # #153: the test-budget job gives the script FACTORY_ISSUE_TOKEN; a T2 merge request merges
    # without a person, so a change to the script must be one a person approves.
    import yaml
    from fcore import match_any
    from test_ci_plan import load_ci
    job = load_ci()["test-budget"]
    assert any("tools/test_budget.py" in line and "--issue" in line for line in job["script"])
    with open(os.path.join(ROOT, "factory.yml"), encoding="utf-8") as fh:
        gates = yaml.safe_load(fh)["gate_paths"]
    assert match_any("tools/test_budget.py", gates)

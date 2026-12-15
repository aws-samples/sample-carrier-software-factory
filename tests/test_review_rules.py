"""The review rules file (#156): review/repo_rules.py, prepare.py's selection, review.sh and publish.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
import yaml

import prepare
import publish
import repo_rules
from fcore import CREW_NEVER, glob_re, load_yaml, match_any
from test_review import CFG, _head, _tail, commit_files, git, make_repo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = os.path.join(ROOT, ".factory", "review-rules.yaml")


def _rule(**kw):
    r = {"id": "r-one", "paths": ["src/**"], "blocking": False, "rule": "Flag X.", "case": "#1"}
    r.update(kw)
    return r


# ------------------------------------------------------------------ the file


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_this_repositorys_rules_file_checks():
    rules = repo_rules.parse(load_yaml(open(RULES, encoding="utf-8").read()), glob_re)
    ids = {r["id"]: r for r in rules}
    assert {"one-state-two-copies", "timer-is-not-a-signal", "no-internal-names"} <= set(ids)
    assert ids["one-state-two-copies"]["blocking"] is False and ids["timer-is-not-a-signal"]["blocking"] is False
    assert all("Allowed, do not flag" in r["rule"] for r in rules)
    assert subprocess.run([sys.executable, os.path.join(ROOT, "review", "repo_rules.py"), "check", RULES],
                          capture_output=True).returncode == 0


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_factory_yml_names_the_rules_file():
    cfg = prepare.parse_config(open(os.path.join(ROOT, "factory.yml"), encoding="utf-8").read())
    assert cfg.review_rules == ".factory/review-rules.yaml"
    assert prepare.parse_config(CFG).review_rules == "factory/review-rules.yaml"
    assert ".factory/**" in cfg.gate_paths


def test_the_calibration_keeps_boundaries_and_do_not_report_only():
    cal = open(os.path.join(ROOT, ".factory", "review-calibration.md"), encoding="utf-8").read()
    assert "## Trust boundaries" in cal and "## Do not report" in cal
    assert "## Always report" not in cal


@pytest.mark.parametrize("rows, says", [
    ({"rules": [_rule(), _rule()]}, "used twice"),
    ({"rules": [_rule(case="")]}, "missing case"),
    ({"rules": [{k: v for k, v in _rule().items() if k != "case"}]}, "missing case"),
    ({"rules": [_rule(case="see the chat")]}, "case is"),
    ({"rules": [_rule(colour="red")]}, "unknown key"),
    ({"rules": [_rule(blocking="no")]}, "true or false"),
    ({"rules": [_rule(id="Bad Id")]}, "lower-case"),
    ({"rules": [_rule(regex="(")]}, "regex does not compile"),
    ({"rules": [_rule(paths="src/**")]}, "list of globs"),
    ({"rules": "x"}, "is a list"),
    ({"rules": [], "extra": 1}, "one key"),
])
def test_a_rules_file_that_is_not_valid_is_refused(rows, says):
    with pytest.raises(repo_rules.RulesError, match=says):
        repo_rules.parse(rows, glob_re)


def test_cases_may_be_an_issue_a_merge_request_or_a_commit():
    for case in ("#142", "!158", "e3e4a2ef"):
        assert repo_rules.parse({"rules": [_rule(case=case)]}, glob_re)[0]["case"] == case


# ------------------------------------------------------------------ selection


PATCH = """diff --git a/apps/issue-radar-ee/ui/x.ts b/apps/issue-radar-ee/ui/x.ts
--- a/apps/issue-radar-ee/ui/x.ts
+++ b/apps/issue-radar-ee/ui/x.ts
@@ -1,1 +1,2 @@
 const a = 1;
+const SETTLE_MS = 500;
diff --git a/docs/y.md b/docs/y.md
--- a/docs/y.md
+++ b/docs/y.md
@@ -1 +1,2 @@
+setTimeout( in a doc
"""


def test_a_rule_is_given_only_for_a_matching_path_and_added_line():
    rules = repo_rules.parse(load_yaml(open(RULES, encoding="utf-8").read()), glob_re)
    added = repo_rules.added_lines(PATCH)
    assert added["apps/issue-radar-ee/ui/x.ts"] == ["const SETTLE_MS = 500;"]
    ui = {r["id"] for r in repo_rules.select(rules, ["apps/issue-radar-ee/ui/x.ts"], added, match_any)}
    assert {"timer-is-not-a-signal", "one-state-two-copies"} <= ui
    # The regex runs on the lines added to a path the rule covers, not on other files' lines.
    docs = {r["id"] for r in repo_rules.select(rules, ["docs/y.md"], added, match_any)}
    assert "timer-is-not-a-signal" not in docs and "one-state-two-copies" not in docs
    # A matching path without a matching added line: a rule with a regex is not given.
    quiet = {"apps/issue-radar-ee/ui/x.ts": ["const a = 2;"]}
    assert "timer-is-not-a-signal" not in {
        r["id"] for r in repo_rules.select(rules, ["apps/issue-radar-ee/ui/x.ts"], quiet, match_any)}


def _rules_repo(tmp_path, rules_text, files):
    cfg = CFG.replace("review: {models: [m-one, m-two]}", "review: {models: [m-one, m-two], rules: .factory/r.yaml}")
    root = make_repo(tmp_path, cfg)
    if rules_text is not None:
        commit_files(root, {".factory/r.yaml": rules_text}, "rules")
    base = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    git(root, "checkout", "-qb", "crew/x")
    # The merge request's own copy of the rules is never read.
    commit_files(root, {**files, ".factory/r.yaml": "rules: [{id: planted}]\n"}, "change")
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    return root, base, head


RULES_TEXT = yaml.safe_dump({"rules": [
    _rule(id="timer", paths=["web/**"], regex=r"SETTLE_MS\s*=", rule="A fixed wait.\nAllowed, do not flag: tests."),
    _rule(id="engine-only", paths=["src/engine/**"], blocking=True),
]})


def test_prepare_gives_the_lenses_the_rules_of_the_paths_changed(tmp_path):
    root, base, head = _rules_repo(tmp_path, RULES_TEXT, {"web/a.ts": "const SETTLE_MS = 500;\n"})
    out = tmp_path / "out"
    res = prepare.build(str(root), "main", "main", head, base, str(out))
    rules_md = (out / "rules.md").read_text()
    assert "`timer` (advisory: a finding under it never blocks; case #1; paths web/**)" in rules_md
    assert "Allowed, do not flag: tests." in rules_md
    assert "engine-only" not in rules_md
    assert (out / "advisory-rules.txt").read_text() == "timer\n"
    assert "rules .factory/r.yaml: 2 on main, given: timer" in res["log"]
    prompt = (out / "prompt.md").read_text()
    assert f"{out}/rules.md" in prompt and '"rule": "<the id from rules.md' in prompt


def test_a_change_that_touches_no_rule_path_gets_no_rule(tmp_path):
    root, base, head = _rules_repo(tmp_path, RULES_TEXT, {"docs/x.md": "SETTLE_MS = 1\n"})
    out = tmp_path / "out"
    prepare.build(str(root), "main", "main", head, base, str(out))
    assert (out / "rules.md").read_text().startswith("No repository rule applies")
    assert (out / "advisory-rules.txt").read_text() == ""


def test_no_rules_file_means_no_rules_and_a_broken_one_stops_the_review(tmp_path):
    root, base, head = _rules_repo(tmp_path, None, {"web/a.ts": "x\n"})
    out = tmp_path / "out"
    res = prepare.build(str(root), "main", "main", head, base, str(out))
    assert "rules .factory/r.yaml: none on main" in res["log"]
    (tmp_path / "b").mkdir()
    root2, base2, head2 = _rules_repo(tmp_path / "b", "rules: [{id: x}]\n", {"web/a.ts": "x\n"})
    with pytest.raises(SystemExit, match="are not valid: rule 1: missing paths"):
        prepare.build(str(root2), "main", "main", head2, base2, str(tmp_path / "out2"))


# ------------------------------------------------------------------ review.sh and publish.py


def _run(tmp_path, findings, advisory="", verdict="BLOCK"):
    sh = open(os.path.join(ROOT, "review", "review.sh"), encoding="utf-8").read()
    out = tmp_path / "out"
    out.mkdir()
    block = json.dumps({"findings": findings, "lens_errors": []})
    (out / "raw.md").write_text(f"[FACTORY-REVIEWED] abc123\n```json\n{block}\n```\nVERDICT: {verdict}\n")
    (out / "advisory-rules.txt").write_text(advisory)
    return subprocess.run(["bash", "-c", _head(out) + _tail(sh)], capture_output=True, text=True, timeout=30)


TIMER = {"severity": "blocking", "anchor": "broken-contract", "rule": "timer", "headline": "waits 500 ms"}


def test_a_block_under_an_advisory_rule_alone_passes(tmp_path):
    r = _run(tmp_path, [TIMER], "timer\n")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASS at abc123: the review blocked only on findings under advisory review rules (1)" in r.stdout
    assert "[FACTORY-ANCHORS] abc123 none" in r.stdout


@pytest.mark.parametrize("findings, advisory, anchors", [
    ([TIMER], "", "broken-contract"),                     # the rule was not given as advisory
    ([TIMER], "other\n", "broken-contract"),
    ([TIMER, {"severity": "blocking", "anchor": "none"}], "timer\n", "none"),  # one real block is left
    ([{**TIMER, "rule": ""}], "timer\n", "broken-contract"),
])
def test_any_other_block_still_blocks(tmp_path, findings, advisory, anchors):
    r = _run(tmp_path, findings, advisory)
    assert r.returncode == 1 and "BLOCK at abc123" in r.stdout, r.stdout + r.stderr
    assert f"[FACTORY-ANCHORS] abc123 {anchors}" in r.stdout


@pytest.mark.parametrize("anchor", sorted(CREW_NEVER) + ["unknown", "infra", ""])
def test_an_advisory_rule_never_softens_a_finding_a_person_owns(tmp_path, anchor):
    r = _run(tmp_path, [{**TIMER, "anchor": anchor}], "timer\n")
    assert r.returncode == 1 and "BLOCK at abc123" in r.stdout, r.stdout + r.stderr
    assert repo_rules.demote([{**TIMER, "anchor": anchor}], {"timer"})[0]["severity"] == "blocking"


def test_demotable_is_the_known_anchors_less_what_the_crew_may_never_release():
    assert repo_rules.DEMOTABLE == set(publish.ANCHORS) - CREW_NEVER


def test_the_comment_lists_a_finding_under_an_advisory_rule_as_advisory_with_its_rule(tmp_path):
    block = json.dumps({"findings": [TIMER, {"severity": "advisory", "rule": "one-state", "headline": "two copies"}]})
    text = f"[FACTORY-REVIEWED] {'a' * 40}\n```json\n{block}\n```\nVERDICT: BLOCK\n"
    d = tmp_path / ".review" / "m-one"
    d.mkdir(parents=True)
    (d / "advisory-rules.txt").write_text("timer\none-state\n")
    advisory = publish.read_advisory(str(tmp_path), "m-one")
    assert advisory == {"timer", "one-state"}
    body = publish.comment_body("m-one", "a" * 40, 0, text, "full", True, False, advisory)
    assert "**Blocking" not in body and "**Advisory (2)**" in body
    assert "(rule `timer`, advisory: never blocks)" in body and "(rule `one-state`)" in body
    assert publish.read_advisory(str(tmp_path), "other") == set()

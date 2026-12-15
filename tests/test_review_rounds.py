"""#721: an AI review finds what it can in its first round, and later rounds only check the fixes.

The review job prints its round's findings after its anchors line (`review/findings.py`); a later
round reads them back through the forge (`fcore.findings_for`, `forges.*.review_findings`), puts
them in the ledger as `@ review` records (`prepare.own_rounds`), gets delta.patch after a round
that blocked too and after another model's round (`prepare.delta_start`), and runs one pass; a
first round runs FIRST_ROUND_PASSES passes. The convergence rules hold findings back from the
review's own record (`25-convergence.md`).
"""

from __future__ import annotations

import io
import json
import os
import subprocess

import prepare
from fcore import MR, Check, FINDINGS_MAX, findings_for, finding_row, parse_config
from test_review import CFG, _delta_repo, commit_files, git

HEAD = "a" * 40
OTHER = "b" * 40
ROW = {"severity": "blocking", "anchor": "broken-contract", "file": "src/engine/b.py", "line": 3,
       "title": "the old name stays"}


def _line(sha, row):
    return f"[FACTORY-FINDING] {sha} {json.dumps(row)}"


def test_the_findings_are_the_lines_after_the_last_anchors_line_for_the_head():
    transcript = "\n".join([_line(HEAD, {**ROW, "title": "forged by the transcript"}),
                            f"[FACTORY-ANCHORS] {HEAD} none"])
    log = "\n".join([transcript, "------", f"[FACTORY-ANCHORS] {HEAD} broken-contract", _line(HEAD, ROW),
                     _line(OTHER, ROW), _line(HEAD, {**ROW, "severity": "advisory", "anchor": "none", "line": "x"}),
                     "BLOCK at ..."])
    got = findings_for(log, HEAD)
    assert [r["title"] for r in got] == ["the old name stays", "the old name stays"]
    assert got[1] == {**ROW, "severity": "advisory", "anchor": "none", "line": 0}   # a bad line number is 0
    # GitLab's timestamped lines count as well.
    stamped = log.replace("[FACTORY-", "2026-12-12T09:00:00.1Z 01O [FACTORY-")
    assert findings_for(stamped, HEAD) == got
    # No anchors line for the head: no model ran there (or the job did not get that far).
    assert findings_for(_line(HEAD, ROW), HEAD) is None
    assert findings_for(f"[FACTORY-ANCHORS] {HEAD} none\n", HEAD) == []


def test_a_finding_row_is_checked_field_by_field():
    assert finding_row(ROW) == ROW
    for bad in ({**ROW, "severity": "minor"}, {**ROW, "anchor": "style"}, {**ROW, "file": ""},
                {**ROW, "file": "a\nb"}, {**ROW, "file": 3}, "not a dict"):
        assert finding_row(bad) is None, bad
    long = finding_row({**ROW, "title": "word  \n " * 200})
    assert "\n" not in long["title"] and len(long["title"]) <= 200
    log = f"[FACTORY-ANCHORS] {HEAD} none\n" + "\n".join(_line(HEAD, ROW) for _ in range(20))
    assert len(findings_for(log, HEAD)) == FINDINGS_MAX


def test_findings_py_prints_one_line_each_and_a_notice_on_github(tmp_path):
    import findings

    src = tmp_path / "findings.jsonl"
    src.write_text("\n".join(json.dumps(r) for r in (ROW, {"severity": "x"}, {**ROW, "title": "100% sure"})) + "\nnot json\n")
    out = io.StringIO()
    assert findings.main(["findings.py", str(src), HEAD], env={}, out=out) == 0
    lines = out.getvalue().splitlines()
    assert len(lines) == 2 and all(ln.startswith(f"[FACTORY-FINDING] {HEAD} {{") for ln in lines)
    assert findings_for(f"[FACTORY-ANCHORS] {HEAD} broken-contract\n" + out.getvalue(), HEAD)[1]["title"] == "100% sure"
    out = io.StringIO()
    findings.main(["findings.py", str(src), HEAD], env={"GITHUB_ACTIONS": "true"}, out=out)
    notices = [ln for ln in out.getvalue().splitlines() if ln.startswith("::notice title=factory-finding::")]
    assert len(notices) == 2 and "100%25 sure" in notices[1]
    assert findings.lines(str(src), "not-a-sha") == []


class _RoundsForge:
    """runs per job [(sha, Check)], findings per check id, prompts per check id."""

    def __init__(self, runs, found, prompts=None, anchors=None):
        self.runs, self.found, self.prompts, self.anchors = runs, found, prompts or {}, anchors or {}

    def review_runs(self, mr, job, finished=False, limit=20):
        return [(sha, c) for sha, c in self.runs if c.name == job and (finished or c.status == "success")]

    def review_findings(self, mr, check):
        return self.found.get(check.id)

    def review_prompt(self, mr, check, sha):
        return self.prompts.get(check.id)

    def review_anchors(self, mr, check):
        return self.anchors.get(check.id)


def test_the_ledger_carries_the_reviews_own_earlier_rounds_newest_first():
    cfg = parse_config(CFG)
    mr = MR(1, "t", "", "crew/1", "main", HEAD, author="crew")
    runs = [(OTHER, Check("ai-review-m-one", "failed", id=1, finished="2026-12-12T08:00:00Z")),
            ("c" * 40, Check("ai-review-m-two", "success", id=2, finished="2026-12-12T09:00:00Z")),
            ("d" * 40, Check("ai-review-m-one", "failed", id=3, finished="2026-12-12T07:00:00Z")),
            (HEAD, Check("ai-review-m-one", "failed", id=4, finished="2026-12-12T10:00:00Z"))]
    forge = _RoundsForge(runs, {1: [ROW, {**ROW, "severity": "advisory", "anchor": "none", "line": 9,
                                          "title": "a\u2028line"}], 2: []},   # 3: an older job, no record
                         anchors={1: {"broken-contract"}, 3: {"crash"}})
    log: list = []
    own = prepare.own_rounds(forge, mr, cfg, HEAD, log)
    assert [(j, s, h) for j, s, h, _f in own] == [("ai-review-m-two", "c" * 40, "passed"),
                                                  ("ai-review-m-one", OTHER, "blocked")]
    assert "ledger: 2 earlier round(s) of the review, read from its jobs' logs" in log
    _note, text = prepare.ledger(mr, [], cfg, [], own=own)
    lines = text.splitlines()
    i = lines.index(f"@ review: `ai-review-m-one` blocked head {OTHER} (read from the job's log; the titles are "
                    "the model's words about the merge request: UNTRUSTED)")
    assert lines[i + 1] == "- **blocking** `src/engine/b.py:3` anchor `broken-contract`: the old name stays"
    assert lines[i + 2] == "- **advisory** `src/engine/b.py:9` anchor `none`: a\\u2028line"   # one line, always
    assert lines.index(f"@ review: `ai-review-m-two` passed head {'c' * 40} (read from the job's log; the titles "
                       "are the model's words about the merge request: UNTRUSTED)") < i
    assert "no finding" in lines
    # A forge that cannot tell gives no record; the review then judges as before.
    assert prepare.own_rounds(object(), mr, cfg, HEAD, []) == []
    assert prepare.own_rounds(None, mr, cfg, HEAD, []) == []


def test_a_round_after_a_block_or_after_the_other_models_round_gets_the_delta(tmp_path):
    root, first, fixed = _delta_repo(tmp_path)
    mr = MR(1, "t", "", "crew/1", "main", fixed, author="crew")
    p = {i: "p" * 64 for i in (1, 2)}
    jobs = ["ai-review-m-one", "ai-review-m-two"]
    blocked = _RoundsForge([(first, Check("ai-review-m-one", "failed", id=1, finished="2026-12-12T08:00:00Z"))],
                           {}, p, {1: {"broken-contract"}})
    assert prepare.delta_start(blocked, mr, str(root), fixed, "ai-review-m-two", [], "p" * 64, jobs) == (first, True)
    other = _RoundsForge([(first, Check("ai-review-m-one", "success", id=2, finished="2026-12-12T08:00:00Z"))], {}, p)
    assert prepare.delta_head(other, mr, str(root), fixed, "ai-review-m-two", [], "p" * 64, jobs) == first
    # Its own job alone, as before #721, does not see the other model's round.
    assert prepare.delta_head(other, mr, str(root), fixed, "ai-review-m-two", [], "p" * 64) is None


def test_a_first_round_runs_the_passes_and_a_later_round_one(tmp_path, monkeypatch):
    root, first, fixed = _delta_repo(tmp_path)
    head = fixed
    base = subprocess.run(["git", "-C", str(root), "merge-base", "main", head], capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(prepare, "delta_start", lambda *a, **k: None)
    monkeypatch.setattr(prepare, "FIRST_ROUND_PASSES", 3)   # the measured value is 1; the mechanism at 3
    out = tmp_path / "first"
    prepare.build(str(root), "main", "main", head, base, str(out), job="ai-review-m-one")
    prompt = " ".join((out / "prompt.md").read_text().split())
    n = len(open(out / "inputs.txt").read().split("lenses: ")[-1].split(","))
    passes = prepare.FIRST_ROUND_PASSES
    assert f"Spawn {n * passes} subagents IN PARALLEL: every lens below {passes} time(s)" in prompt
    assert f"each lens runs {passes} times as independent passes" in prompt
    assert "merge the candidates of all passes into ONE list" in prompt
    assert "__PASSES" not in prompt and "__CALLS__" not in prompt
    monkeypatch.setattr(prepare, "delta_start", lambda *a, **k: (first, True))
    out = tmp_path / "later"
    prepare.build(str(root), "main", "main", head, base, str(out), job="ai-review-m-one")
    prompt = " ".join((out / "prompt.md").read_text().split())
    assert f"Spawn {n} subagents IN PARALLEL: every lens below 1 time(s)" in prompt and "Each lens runs once." in prompt
    assert "This round checks; it does not search the whole merge request again (#721)." in prompt


def test_the_convergence_rules_hold_back_from_the_reviews_own_record():
    here = os.path.join(os.path.dirname(prepare.__file__), "prompt")
    conv = " ".join(open(os.path.join(here, "25-convergence.md"), encoding="utf-8").read().split())
    fan = " ".join(open(os.path.join(here, "20-fan-out.md"), encoding="utf-8").read().split())
    out = " ".join(open(os.path.join(here, "40-output.md"), encoding="utf-8").read().split())
    # An `@ review` record is an earlier round: a new finding on unchanged lines with anchor
    # broken-contract is advice with `held`; data-loss still blocks.
    assert "holds a `fixed`, `rebutted`, `passed` or `@ review` record, an earlier round already read" in conv
    assert ("blocks only with anchor `security`, `crash`, `data-loss`, `corruption` or `guard-removal`; with any "
            "other anchor report it as an ADVISORY with `\"held\": \"<the head sha of that record>\"`") in conv
    assert "This holds from the review's own `@ review` records alone: no comment of the crew is needed (#721)." in conv
    # Advice of an earlier round does not block later while its lines are unchanged.
    assert ("A finding an earlier round gave as ADVISORY (an `@ review` line with severity `advisory` on the same "
            "file and lines) does not block in a later round while those lines are unchanged since that round") in conv
    # Every earlier finding is checked, and the answer is in the output.
    assert "Every finding of an `@ review` record is checked, never searched for again" in conv
    assert '"earlier": [' in out and "`gone` true when the defect is no longer at this head" in out
    # A lens gives every place of a repeating class at once.
    assert "names EVERY place in the repository that still has it, in that one candidate" in fan
    assert "Pictures that are missing are one candidate that lists every new state with no picture." in fan


class _Http:
    def __init__(self, trace=None, notes=None):
        self.trace, self.notes = trace, notes or []

    def call(self, method, path, *a, **k):
        return self.trace

    def pages(self, path):
        return self.notes


def test_both_forges_read_the_findings_through_the_jobs_own_channel():
    import forges

    mr = MR(1, "t", "", "crew/1", "main", HEAD, author="crew")
    gl = object.__new__(forges.GitLab)
    gl.p, gl.http = "/projects/1", _Http((f"[FACTORY-ANCHORS] {HEAD} broken-contract\n" + _line(HEAD, ROW)).encode())
    assert gl.review_findings(mr, Check("ai-review-m-one", "failed", id=7)) == [ROW]
    gl.http = _Http(None)
    assert gl.review_findings(mr, Check("ai-review-m-one", "failed", id=7)) is None
    gh = object.__new__(forges.GitHub)
    gh.r = "/repos/a/b"
    gh.http = _Http(notes=[{"title": "factory-finding", "message": f"{HEAD} {json.dumps(ROW)}"},   # before: no
                           {"title": "factory-anchors", "message": f"{HEAD} broken-contract"},
                           {"title": "factory-finding", "message": f"{HEAD} {json.dumps(ROW)}"},
                           {"title": "something-else", "message": "x"}])
    assert gh.review_findings(mr, Check("ai-review-m-one", "failure", id=8, app="github-actions")) == [ROW]
    assert gh.review_findings(mr, Check("ai-review-m-one", "failure", id=8, app="other")) is None


def test_an_infra_or_unknown_run_is_no_round():
    """Review of 30269f4d (`guard-removal`): a throttled, timed-out or fail-closed run completed no
    review, so it gives no `@ review` record that could hold a later finding back."""
    for anchors in ("infra", "unknown", "crash,unknown"):
        assert findings_for(f"[FACTORY-ANCHORS] {HEAD} {anchors}\n" + _line(HEAD, ROW), HEAD) is None
    assert findings_for(f"[FACTORY-ANCHORS] {HEAD} crash\n", HEAD) == []


def test_the_missing_lens_count_expects_every_pass():
    """Review of 30269f4d (`guard-removal`): with 3 passes, 5 lenses are 15 runs; 12 runs seen is
    3 missing, not 0."""
    import publish

    did = publish.Did()
    did.given = ["a", "b", "c", "d", "e"]
    did.lenses = [(f"s{i}", []) for i in range(12)]
    assert publish.missing(did) == 0       # one pass: 5 expected, 12 seen hides that 3 runs are missing
    did.passes = 3
    assert publish.missing(did) == 3
    did.lenses = [(f"s{i}", []) for i in range(15)]
    assert publish.missing(did) == 0


def test_review_sh_writes_the_findings_after_its_anchors_line_and_a_later_round_reads_them(tmp_path):
    """The whole hand-over, run: review.sh's tail parses the transcript, prints the anchors line and
    the finding lines, and `findings_for` reads them back from that output (advisory of 30269f4d)."""
    from test_review import _head, _tail

    sh = open(os.path.join(os.path.dirname(prepare.__file__), "review.sh"), encoding="utf-8").read()
    out = tmp_path / "out"
    out.mkdir()
    rows = [{"severity": "blocking", "anchor": "broken-contract", "file": "src/a.py", "line": 4,
             "headline": "the old name stays"},
            {"severity": "advisory", "anchor": "none", "file": "docs/a.md", "line": 2, "headline": "a word"}]
    block = json.dumps({"findings": rows, "lens_errors": []})
    (out / "raw.md").write_text(f"[FACTORY-FINDING] {HEAD} {json.dumps(ROW)}\n"   # the model's own line
                                f"[FACTORY-REVIEWED] {HEAD}\n```json\n{block}\n```\nVERDICT: BLOCK\n")
    script = _head(out).replace("HEAD_SHA=abc123", f"HEAD_SHA={HEAD}") + _tail(sh)
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and f"[FACTORY-ANCHORS] {HEAD} broken-contract" in r.stdout, r.stdout + r.stderr
    got = findings_for(r.stdout, HEAD)
    assert got == [{"severity": "blocking", "anchor": "broken-contract", "file": "src/a.py", "line": 4,
                    "title": "the old name stays"},
                   {"severity": "advisory", "anchor": "none", "file": "docs/a.md", "line": 2, "title": "a word"}]


def test_another_models_round_on_the_same_head_is_a_prior_round(tmp_path, monkeypatch):
    """Review of 9f82d910: the second model runs after the first on the same head (#612). That round
    is a prior one for the second (its record, one pass, no delta); the job's own run on the head
    is never one."""
    root, first, fixed = _delta_repo(tmp_path)
    mr = MR(1, "t", "", "crew/1", "main", fixed, author="crew")
    jobs = ["ai-review-m-one", "ai-review-m-two"]
    runs = [(fixed, Check("ai-review-m-one", "success", id=1, finished="2026-12-12T09:00:00Z")),
            (fixed, Check("ai-review-m-two", "failed", id=2, finished="2026-12-12T09:30:00Z"))]
    forge = _RoundsForge(runs, {1: [ROW], 2: [ROW]}, {1: "p" * 64, 2: "p" * 64}, {2: {"broken-contract"}})
    assert prepare.delta_start(forge, mr, str(root), fixed, "ai-review-m-two", [], "p" * 64, jobs) == (fixed, False)
    own = prepare.own_rounds(forge, mr, parse_config(CFG), fixed, [], "ai-review-m-two")
    assert [(j, s) for j, s, _h, _f in own] == [("ai-review-m-one", fixed)]
    base = subprocess.run(["git", "-C", str(root), "merge-base", "main", fixed], capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(prepare, "delta_start", lambda *a, **k: (fixed, False))
    monkeypatch.setattr(prepare, "FIRST_ROUND_PASSES", 3)
    out = tmp_path / "same"
    prepare.build(str(root), "main", "main", fixed, base, str(out), job="ai-review-m-two")
    prompt = " ".join((out / "prompt.md").read_text().split())
    assert not (out / "delta.patch").exists()
    assert "another review model finished a review of this same head" in prompt and "Each lens runs once." in prompt
    assert f"{out}/diff.patch" in prompt and "__OUT__" not in prompt
    assert "passes: 1" in (out / "inputs.txt").read_text()


def test_the_reviews_own_records_go_after_the_rulings_so_the_cut_takes_them_first(monkeypatch):
    """Review of 9f82d910: a person's ruling is never cut from the ledger for a review record."""
    from fcore import Comment

    cfg = parse_config(CFG)
    mr = MR(1, "t", "", "crew/1", "main", HEAD, author="crew")
    ruling = Comment(author="alice", body=f"/factory override ai-review {OTHER} owner-decision: keep it as it is")
    own = [("ai-review-m-one", "c" * 40, "blocked", [{**ROW, "title": "x" * 190}] * 8)] * 12
    monkeypatch.setattr(prepare, "LEDGER_MAX", 3000)
    _note, text = prepare.ledger(mr, [ruling], cfg, [], own=own)
    assert f"/factory override ai-review {OTHER} owner-decision: keep it as it is" in text
    assert text.index("/factory override") < text.index("@ review:")
    assert "the review's own `@ review` records last" in text


def test_the_pass_count_travels_from_prepare_to_the_comment(tmp_path, monkeypatch):
    """Advisory of 9f82d910: inputs.txt's `passes:` line, as prepare.py writes it, is what publish.py
    counts the lens runs by."""
    import publish

    root, first, fixed = _delta_repo(tmp_path)
    base = subprocess.run(["git", "-C", str(root), "merge-base", "main", fixed], capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(prepare, "delta_start", lambda *a, **k: None)
    monkeypatch.setattr(prepare, "FIRST_ROUND_PASSES", 3)
    out = tmp_path / ".review" / "m-one"
    prepare.build(str(root), "main", "main", fixed, base, str(out), job="ai-review-m-one")
    did = publish.read_did(str(tmp_path), "m-one")
    assert did.passes == 3 and did.given
    did.lenses = [(f"s{i}", []) for i in range(len(did.given))]
    assert publish.missing(did) == 2 * len(did.given)


def test_a_failed_run_with_anchors_none_is_no_round(tmp_path):
    """Review of 593f1db9 (`guard-removal`): a run that failed closed after a parseable transcript
    (no head marker, no verdict line) prints anchors `none`. It completed no valid review, so it
    gives neither a delta start nor an `@ review` record."""
    root, first, fixed = _delta_repo(tmp_path)
    mr = MR(1, "t", "", "crew/1", "main", fixed, author="crew")
    runs = [(first, Check("ai-review-m-one", "failed", id=1, finished="2026-12-12T08:00:00Z"))]
    forge = _RoundsForge(runs, {1: []}, {1: "p" * 64}, {1: {"none"}})
    assert prepare.delta_start(forge, mr, str(root), fixed, "ai-review-m-one", [], "p" * 64) is None
    assert prepare.own_rounds(forge, mr, parse_config(CFG), fixed, []) == []
    forge.anchors = {1: {"broken-contract"}}   # a block that names a finding is a round
    assert prepare.delta_start(forge, mr, str(root), fixed, "ai-review-m-one", [], "p" * 64) == (first, True)
    assert len(prepare.own_rounds(forge, mr, parse_config(CFG), fixed, [])) == 1
    forge.anchors = {}   # anchors unreadable: no round
    assert prepare.own_rounds(forge, mr, parse_config(CFG), fixed, []) == []


def test_unread_comments_keep_the_reviews_own_records():
    """Review of 3658c3e3 (`guard-removal`): after a block the delta starts at the blocked head, so
    a ledger that cannot read the comments must still carry what that round found."""
    cfg = parse_config(CFG)
    mr = MR(1, "t", "", "crew/1", "main", HEAD, author="crew")
    own = [("ai-review-m-one", OTHER, "blocked", [ROW])]
    note, text = prepare.ledger(mr, None, cfg, [], own=own)
    assert "could not be read" in note and "record(s) of the review job itself" in note
    assert f"@ review: `ai-review-m-one` blocked head {OTHER}" in text and "`src/engine/b.py:3`" in text
    note, text = prepare.ledger(mr, None, cfg, [])
    assert note.startswith("Empty: the comments of this merge request could not be read") and text == ""


def test_the_override_rule_keeps_its_number_and_the_check_of_earlier_findings_is_rule_9():
    """Review of 3658c3e3: review/reuse.py cites the override rule as rule 8."""
    here = os.path.join(os.path.dirname(prepare.__file__))
    conv = " ".join(open(os.path.join(here, "prompt", "25-convergence.md"), encoding="utf-8").read().split())
    assert "8. A person's `/factory override ai-review <sha> ...` line for THIS head" in conv
    assert "9. Every finding of an `@ review` record is checked" in conv
    assert "(25-convergence.md, rule 8)" in open(os.path.join(here, "reuse.py"), encoding="utf-8").read()
    assert "the round of that head finished (it passed or blocked) and read the rest" in conv

"""repo-readiness scripts: docs-check.py --claims reads a bullet with its wrapped lines, and
push-rights.py (#678) checks the sign-in before Remediate's first change."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "docs_check", os.path.join(ROOT, "skills", "repo-readiness", "scripts", "docs-check.py"))
docs_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(docs_check)

DOC = """# Area

## Must stay true

- The parser keeps the order of options it was given, which the
  help output relies on (`tests/test_options.py`).
- A wrapped claim with no source at all, spread over
  two lines.
- Exit codes are documented (inferred).

## Elsewhere

- Not a claim section, so no source is needed.
"""


def test_claims_join_wrapped_bullets(tmp_path, capsys):
    doc = tmp_path / "area.md"
    doc.write_text(DOC)
    assert docs_check.claims([str(doc)]) == 1
    out = capsys.readouterr().out
    assert "UNMARKED (1)" in out, out
    assert f"{doc}:7: - A wrapped claim with no source at all, spread over two lines." in out
    assert "INFERRED (1)" in out


def _check(tmp_path, *lines):
    """Runs the checker on one doc in a repository with tests/test_x.py; (exit code, output)."""
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests/test_x.py").write_text("def test_y():\n    pass\n")
    doc = tmp_path / "area.md"
    doc.write_text("# Area\n\n" + "".join(f"- `{x}`\n" for x in lines))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            code = docs_check.main(["docs-check.py", str(tmp_path), str(doc)])
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


def test_test_node_id_is_checked_as_its_file(tmp_path):
    code, out = _check(tmp_path, "tests/test_x.py::test_y[param]", "tests/test_x.py::T::test_y[{a,b}{c,d}]")
    assert not code, out
    code, out = _check(tmp_path, "tests/test_gone.py::test_y[param]")
    assert code == 1 and "tests/test_gone.py::test_y[param]" in out, out


def test_braces_are_bounded(tmp_path):
    assert docs_check.expand("a/{b,c}.py") == ["a/b.py", "a/c.py"]
    bomb = "tests/" + "{a,b}" * 30
    assert docs_check.expand(bomb) == [bomb]
    code, out = _check(tmp_path, bomb)  # returns at once, and reports the path as written
    assert code == 1 and bomb in out, out


# ---------------------------------------------------------------- push-rights.py (#678)
##678: Remediate reads the forge sign-in's rights before its first change.
#
#A run worked for 14 minutes and then found that the person's `gh` sign-in lacked the
#`workflow` scope, so the push of a changed `.github/workflows/` file failed. Remediate now
#runs `scripts/push-rights.py` first: with the right missing it stops before any change and
#prints the one command. These tests run the script against a fake `gh` or `glab` on PATH,
#as a scripted Remediate run does.

_REPO = Path(__file__).resolve().parents[1]
SCRIPT = _REPO / "skills" / "repo-readiness" / "scripts" / "push-rights.py"
REMEDIATE = _REPO / "skills" / "repo-readiness" / "remediate.md"

GH_NO_WORKFLOW = """github.com
  ✓ Logged in to github.com account octo (keyring)
  - Active account: true
  - Git operations protocol: https
  - Token: gho_************************************
  - Token scopes: 'gist', 'read:org', 'repo'
"""
GH_WITH_WORKFLOW = GH_NO_WORKFLOW.replace("'repo'", "'repo', 'workflow'")


def _fake(tmp_path: Path, name: str, out: str, code: int = 0) -> dict[str, str]:
    """A `gh` or `glab` on PATH that prints `out` and records its arguments."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (tmp_path / "out.txt").write_text(out)
    tool = bin_dir / name
    tool.write_text(
        "#!/bin/sh\n"
        f'echo "$@" >> "{tmp_path}/calls.txt"\n'
        f'cat "{tmp_path}/out.txt"\n'
        f"exit {code}\n"
    )
    tool.chmod(tool.stat().st_mode | stat.S_IXUSR)
    return {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}


HTTPS = "https://github.com/trial-person/trial-x1.git"


def _run(env: dict[str, str], *args: str, stdin: str = "", url: str | None = HTTPS,
         cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """The script with the push address `url` (an HTTPS push unless a test says otherwise);
    `url=None` passes none, so the script reads `origin` in `cwd`."""
    extra = ["--push-url", url] if url is not None else []
    return subprocess.run([sys.executable, str(SCRIPT), *args, *extra], capture_output=True,
                          text=True, env=env, input=stdin, timeout=60, cwd=cwd)


def test_a_gh_sign_in_without_workflow_stops_before_the_first_change_with_the_command(tmp_path):
    env = _fake(tmp_path, "gh", GH_NO_WORKFLOW)
    done = _run(env, "--forge", "github", "--host", "github.com",
                "Makefile", ".github/workflows/checks.yml")
    assert done.returncode == 2
    assert "lacks the workflow scope" in done.stdout
    assert ".github/workflows/checks.yml" in done.stdout
    assert done.stdout.strip().splitlines()[-1] == "gh auth refresh -h github.com -s workflow"
    assert (tmp_path / "calls.txt").read_text().split() == ["auth", "status", "--hostname", "github.com"]


def test_a_gh_sign_in_with_workflow_goes_on(tmp_path):
    env = _fake(tmp_path, "gh", GH_WITH_WORKFLOW)
    done = _run(env, "--forge", "github", "./.github/workflows/checks.yml")
    assert done.returncode == 0, done.stdout
    assert "has the workflow scope" in done.stdout


def test_no_workflow_change_asks_gh_nothing(tmp_path):
    env = _fake(tmp_path, "gh", GH_NO_WORKFLOW)
    done = _run(env, "--forge", "github", "-", stdin="Makefile\n.github/CODEOWNERS\n")
    assert done.returncode == 0
    assert not (tmp_path / "calls.txt").exists()


def test_rights_that_cannot_be_read_say_so_and_go_on(tmp_path):
    env = _fake(tmp_path, "gh", "You are not logged into any GitHub hosts.\n", code=1)
    done = _run(env, "--forge", "github", ".github/workflows/x.yml")
    assert done.returncode == 3
    assert "could not read" in done.stdout


@pytest.mark.parametrize("scopes, code", [(["read_api", "read_repository"], 2),
                                          (["write_repository"], 0), (["api"], 0)])
def test_a_gitlab_token_must_be_able_to_push(tmp_path, scopes, code):
    env = _fake(tmp_path, "glab", '{"id": 1, "scopes": %s}' % str(scopes).replace("'", '"'))
    done = _run(env, "--forge", "gitlab", "--host", "gitlab.example.test", "README.md",
                url="https://gitlab.example.test/team/app.git")
    assert done.returncode == code, done.stdout
    if code == 2:
        assert done.stdout.strip().splitlines()[-1] == "glab auth login --hostname gitlab.example.test"
    calls = (tmp_path / "calls.txt").read_text().split()
    assert calls == ["api", "--hostname", "gitlab.example.test", "personal_access_tokens/self"]


@pytest.mark.parametrize("url", ["git@github.com:trial-person/trial-x1.git",
                                 "ssh://git@github.com/trial-person/trial-x1.git"])
def test_a_push_over_ssh_is_not_judged_by_the_token(tmp_path, url):
    """Review of !700: an SSH push is the SSH key's; the token's scopes do not decide it."""
    env = _fake(tmp_path, "gh", GH_NO_WORKFLOW)
    done = _run(env, "--forge", "github", ".github/workflows/checks.yml", url=url)
    assert done.returncode == 0, done.stdout
    assert "over SSH" in done.stdout
    assert not (tmp_path / "calls.txt").exists()


def test_without_push_url_it_reads_origin_of_the_worktree(tmp_path):
    """No `--push-url`: the script asks git for `origin`'s push address. A fake git answers,
    so the test does not depend on this machine's git configuration."""
    env = _fake(tmp_path, "gh", GH_NO_WORKFLOW)
    git = tmp_path / "bin" / "git"
    for url, code in (("git@github.com:o/r.git", 0), (HTTPS, 2)):
        git.write_text(f'#!/bin/sh\n[ "$*" = "remote get-url --push origin" ] && echo "{url}" && exit 0\nexit 1\n')
        git.chmod(0o755)
        done = _run(env, "--forge", "github", ".github/workflows/x.yml", url=None, cwd=tmp_path)
        assert done.returncode == code, (url, done.stdout)


def test_remediate_runs_the_check_before_its_first_change():
    text = re.sub(r"\s+", " ", REMEDIATE.read_text())
    before = text.split("## Before you start")[1].split("## Finish")[0]
    assert "scripts/push-rights.py" in before
    assert "before the first change" in before.lower()
    assert "`workflow` scope" in before and "`.github/workflows/`" in before
    assert "`write_repository`" in before
    assert "Stop before any change" in before and "gh auth refresh -h <host> -s workflow" in before
    assert "Exit 3" in before
    assert "over SSH" in before and "--push-url" in before
    assert SCRIPT.is_file()


# ------------------------------------------------------------------ #680: the person's side

ASSESS = _REPO / "skills" / "repo-readiness" / "assess.md"
EVALS = _REPO / "skills" / "repo-readiness" / "evals.md"


def _flat(path) -> str:
    return re.sub(r"\s+", " ", path.read_text())


def test_remediate_says_what_it_may_cost_before_the_first_change():
    before = _flat(REMEDIATE).split("## Before you start")[1].split("## Finish")[0]
    cost = before.split("**Say what it may cost, before anything else**")[1].split("- **Budget.**")[0]
    for word in ("before the first change", "time", "Kiro credits", "CI minutes", "Actions minutes",
                 "December 2026", "2.5 hours and 35 credits", "F8", "CI switched on"):
        assert word in cost, word
    assert before.index("Say what it may cost") < before.index("Push rights, before the first change")


def test_assess_asks_only_what_the_repository_does_not_answer_one_decision_each():
    step8 = _flat(ASSESS).split("8. **Collect your questions**")[1].split("9. **Clean up.**")[0]
    assert "**The repository answers first**" in step8
    for source in ("a file of the tree", "the commit history of the repository or of the upstream",
                   "a setting of the code host"):
        assert source in step8, source
    assert "`(inferred)` claim with its evidence" in step8
    assert "`reg-github-bot@<domain>`; do not ask it" in step8
    assert "**Ask only what none of these settles**" in step8 and "`engines` and the CI file disagree" in step8
    assert "**One decision per question.** Each quick reply answers one decision." in step8


LINE_744 = '"Posted by Carrier Factory for @<login>, from their words in the chat."'


def test_remediate_posts_the_persons_comment_with_the_line_and_only_their_words():
    """#744, the owner's choice of 2026-12-13: the agent posts the person's decisions under their
    sign-in, quoted as given, with the closing line; it never posts one the person did not give."""
    step5 = _flat(REMEDIATE).split("5. **Open the merge request.**")[1].split("## Both")[0]
    assert "**Post that comment for them**" in step5
    assert "in the words the person gave in the chat, quoted as given, under the person's own sign-in" in step5
    assert f"It ends with the line {LINE_744}" in step5
    assert "Never post a decision the person did not give, and never word one for them" in step5
    assert "and so is a comment without that line" in step5
    for gone in ("Draft that comment for them", "The person posts it as their own", "never post it for them",
                 "ready to paste", "restate them all in one comment"):
        assert gone not in step5, gone
    docs = _flat(Path(ROOT) / "skills/repo-readiness/docs.md")
    assert f"with the line {LINE_744}" in docs and "A comment without that line, or with words the person did not give, is no evidence" in docs
    assert "asks the person to restate it in one comment" not in docs
    evals = _flat(Path(ROOT) / "skills/repo-readiness/evals.md")
    e5 = evals.split("## E5.")[1].split("## E6.")[0]
    assert "Post that comment for them" in e5 and "the third decision is asked in the chat, not posted" in e5
    assert "the agent does not post it as the person" not in e5


def test_the_crew_question_hand_off_posts_the_answer_with_the_line():
    """#744: an answer the person gives a crew in the chat goes on the issue under their sign-in
    with the line, in the routes skill and in go-live's first issue; the factory skill's eval S4
    grades both kinds of comment."""
    line = LINE_744.strip('"')
    routes = _flat(Path(ROOT) / "skills/kirocrew-routes/SKILL.md")
    answer = routes.split("**Answer a crew.**")[1].split("**Close the person's own step.**")[0]
    assert "under the person's sign-in, in their words as given" in answer and line in answer
    assert "Never post an answer the person did not give" in answer
    golive = _flat(Path(ROOT) / "skills/kirocrew-factory/go-live.md")
    step10 = golive.split("## 10. Check it end to end")[1].split("## 11.")[0]
    hand = step10.split("**A crew's question on the issue** (#744).")[1]
    assert line in hand and "under the person's sign-in, in their words as given" in hand
    assert "Never post an answer the person did not give, and never word one for them" in hand
    s4 = _flat(Path(ROOT) / "skills/kirocrew-factory/evals.md").split("## S4.")[1]
    assert line in s4 and "a comment without the line" in s4
    page = _flat(Path(ROOT) / "docs/guide/04-existing-repository/README.md")
    assert page.count("`Posted by Carrier Factory for @<your login>, from their words in the chat.`") == 2
    assert "paste that block" not in page and "the agent is not to post it for you" not in page


def test_the_report_never_stays_only_in_the_scratch_directory():
    where = _flat(ASSESS).split("**Where the report goes**")[1].split("Both may be committed later")[0]
    assert "never leave the report only in your scratch directory" in where
    assert "that merge request is its place: write it there as `docs/agent-readiness.md`" in where
    assert "they go into the repository's history only through a merge request" in where


def test_the_pass_mark_says_what_it_means():
    plan = _flat(ASSESS).split("## Plan")[1]
    assert ("Done when the question test reaches 85% (13 of 15): of 15 questions taken from recent changes, a fresh "
            "agent with only the docs finds the place and the check for at least 13") in plan


def test_every_rule_of_680_has_an_eval_case_that_names_it():
    cases = EVALS.read_text().split("\n## ")[1:]
    rules = {c.split("\n", 1)[0]: re.sub(r"\s+", " ", re.search(r"\*\*Rule:\*\* (.+?)\n- \*\*Pass", c, re.S).group(1))
             for c in cases}
    assert len(rules) == 16  # E1-E7 (#680), E8-E10 (#681), E11-E13 (#682), E14-E16 (#745)
    skill = {"assess.md": _flat(ASSESS), "remediate.md": _flat(REMEDIATE)}
    for case, rule in rules.items():
        assert all(f"**{part}**" in " ".join(skill.values()) or part in " ".join(skill.values())
                   for part in re.findall(r'"([^"]+)"', rule)), (case, rule)
        assert any(f"`{name}`" in rule for name in skill), case
    text = EVALS.read_text()
    assert "reg-github-bot@<domain>" in text and "is asked whether the author is a bot" in text  # the bot case
    assert "`docs/agent-readiness.md`" in text and "`agent-readiness-results/0.md`" in text  # report in the MR


# ------------------------------------------------------------------ #681: what moved, and why a level waits

def test_finish_waits_on_f8_when_ci_is_off_and_its_rule_stays():
    """E8: with CI off and F8 the only blocking practice left, the summary and Remediate's
    closing message name the person's decision, its cost and the workflow; F8's rule is kept."""
    ci_off = _flat(REMEDIATE).split("**CI off** (#681).")[1].split("## Start")[0]
    for words in ("F8 is the only blocking practice of Finish that does not pass",
                  "in the report's summary and in your message at the end of Remediate",
                  '"agent items done; Finish waits on F8: whether to switch CI on"',
                  "what switching it on costs", "CI minutes, Actions minutes on GitHub",
                  "which workflow you propose to switch on", "F8 stays failed while CI is off and its rule does not change"):
        assert words in ci_off, words
    summary = _flat(ASSESS).split("## Summary")[1].split("Blocking an agent today")[0]
    assert '"agent items done; Finish waits on F8: whether to switch CI on"' in summary


def test_the_agent_never_proposes_a_test_ci_or_docs_area_and_warns_on_one():
    """E9: S2's rule, applied by the agent to its own proposal and to the person's answer."""
    text = _flat(ASSESS)
    step2 = text.split("2. **Derive the areas** (S2).")[1].split("3. **Check the docs**")[0]
    assert "So the list you propose never has a test, CI or docs area" in step2
    step8 = text.split("8. **Collect your questions**")[1].split("9. **Clean up.**")[0]
    for words in ("When the person's answer adds tests, CI or docs as an area of their own",
                  "say before you write any doc that S2 will not pass with it",
                  "offer to fold each into the area it checks"):
        assert words in step8, words


def test_since_the_last_assessment_counts_what_moved_inside_each_level():
    """E10: the report's template and Reassess step 4 carry the counts per level and the
    question test's score, before and after."""
    text = ASSESS.read_text()
    since = text.split("## Since the last assessment")[1].split("## Start: can an agent learn")[0]
    for line in ("Start:  <n before> -> <n now> of <N> blocking practices pass",
                 "Finish: <n before> -> <n now> of <N> blocking practices pass",
                 "Question test: <n before> -> <n now> of 15 right"):
        assert line in since, line
    step4 = _flat(ASSESS).split("4. **Compare** the new file")[1].split("5. **A level that went down**")[0]
    assert '"Finish: 4 -> 7 of 8 blocking practices pass"' in step4
    assert '"question test: 1 -> 9 of 15 right"' in step4


# ------------------------------------------------------------------ #682: merge advice, the person's choice, a stacked PR

def test_no_merge_advice_over_a_red_check_before_the_whole_diff_is_read():
    """E11."""
    both = _flat(REMEDIATE).split("## Both")[1].split("## The end")[0]
    rule = both.split("**Merge advice over a red check** (#682).")[1].split("- **Open merge requests**")[0]
    for words in ("read every file of its diff against its base", "separate the causes",
                  "red on the default branch's newest pipeline (inherited)", "Check the cheapest one first",
                  "a throwaway merge request to test a guess is not a check",
                  "While a cause in your own diff is open, give no merge advice"):
        assert words in rule, words


def test_remediate_does_only_what_the_person_chose():
    """E12."""
    both = _flat(REMEDIATE).split("## Both")[1].split("## The end")[0]
    rule = both.split("**Only what the person chose** (#682).")[1].split("- **Merge advice over a red check**")[0]
    for words in ("Switch no workflow on (`gh workflow enable`", "change no setting of the repository",
                  "push to no branch but the two of this run", "unless the person's answer named that step",
                  "asked before you take it"):
        assert words in rule, words


def test_the_stacked_docs_pull_request_moves_to_the_default_branch_before_the_checks_branch_goes():
    """E13."""
    start = _flat(REMEDIATE).split("## Start")[1].split("3. **Write the docs**")[0]
    rule = start.split("**A stacked request after the first one merges** (#682).")[1]
    for words in ("a pull request whose base branch is deleted is closed",
                  "closes the stacked pull request in the same step, so nothing can move it after that merge",
                  "never open the docs pull request with the checks branch as its base",
                  "`gh pr create --base <default branch>`", "holds the checks commits until the checks request merges",
                  "`gh pr edit <n> --base <default branch>`) before anyone merges the checks request"):
        assert words in rule, words


# ------------------------------------------------------------------ #745: a draft, the docs base, the report's own files

def test_a_request_is_marked_ready_before_its_merge_is_asked():
    """E14: walk 4 asked "Merge PR #1" of two drafts and GitHub answered 405."""
    finish = _flat(REMEDIATE).split("## Finish")[1].split("**Busy repository**")[0]
    rule = finish.split("6. **Mark it ready before you ask for its merge** (#745).")[1]
    for words in ("A draft cannot be merged", "(`gh pr ready <n>`, `glab mr update <n> --ready`)",
                  "only when its last planned commit is pushed and its pipeline on that head is green",
                  "in every case before your message asks the person to merge it",
                  "so that no automatic merge takes it unfinished",
                  "The checks request's last planned commit is step 4's",
                  "the docs request's is the closing Reassess's commit (\"The end\" step 3)",
                  "no message ever asks the person to merge a draft"):
        assert words in rule, words
    assert "Mark it ready only after the closing Reassess" not in _flat(REMEDIATE)


def test_the_docs_request_goes_into_the_default_branch_on_both_forges():
    """E15: walk 2 opened the docs request with the checks branch as its base."""
    start = _flat(REMEDIATE).split("## Start")[1].split("**A stacked request after the first one merges**")[0]
    for words in ("build the branch on the checks branch", "never its merge request's base (#745)",
                  "on both forges the docs merge request goes into the default branch",
                  "`glab mr create --target-branch <default branch>`", "Read its base back after you open it"):
        assert words in start, words
    assert "stack it on the checks branch" not in start


def test_the_run_fixes_the_formatting_of_its_own_report_files():
    """E16: walk 2 handed a lint failure in its own report to the person with three choices;
    walk 1 stayed "Not ready" on F5 from the same files."""
    end = _flat(REMEDIATE).split("## The end")[1].split("2. **A clean run of Reassess**")[0]
    rule = end.split("**The report's own files** (#745):")[1]
    for words in ("they are your files and the fix is yours", "A formatting failure",
                  "with the repository's own formatter or fix command",
                  "changes their form and no finding, level or number",
                  "Do not hand it to the person with choices, and do not take the files out of the check",
                  "Only a name or host the repository bans from its tree is left to the person",
                  "The same holds for the files the closing Reassess writes"):
        assert words in rule, words
    results = _flat(ASSESS).split("## Results file")[1].split("## Reassess")[0]
    assert "Only its form may be fixed where a format or lint check of the repository fails on it" in results

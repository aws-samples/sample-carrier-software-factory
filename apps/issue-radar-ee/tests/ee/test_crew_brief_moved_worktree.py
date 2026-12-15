"""#316: a crew whose worktree is not on this machine makes it again, from the files a move
brought (step 7 of ``docs/designs/move-carries-state.md``, its section 4).

A move carries a crew's ledger but not its worktrees; the work it had not pushed arrives as
``moved-in/issue-<n>.bundle`` and ``moved-in/issue-<n>.patch``. Only a crew turn can write
its ledger, so the brief carries the rule, with its five actions in this order."""

from __future__ import annotations

from kirocrew_ee.issue_radar.backend import crew_runtime_prompt

HEADING = "### A worktree that is not on this machine"


def _section() -> str:
    brief = crew_runtime_prompt.brief_text()
    start = brief.index(HEADING)
    return " ".join(brief[start:brief.index("\n## ", start + 1)].split())


def test_the_rule_is_in_implementing():
    brief = crew_runtime_prompt.brief_text()
    assert brief.index("## Implementing") < brief.index(HEADING) < brief.index("## Verifying")


def test_the_rule_has_its_five_actions_in_order():
    section = _section()
    actions = [
        "1. Read your ledger",
        "2. For each open work item whose worktree is not on this machine, make the worktree again "
        "at the usual place, from its branch on the code host.",
        "3. When `moved-in/issue-<n>.bundle` exists, take the branch from that file first",
        "4. When `moved-in/issue-<n>.patch` exists, apply it",
        "5. Write the new worktree path into the ledger, then delete the two files.",
    ]
    at = [section.index(a) for a in actions]
    assert at == sorted(at)


def test_the_rule_names_where_the_files_are():
    section = _section()
    assert "folder `moved-in/`" in section and "`<worktree-root>`" in section


def test_a_branch_never_pushed_is_made_from_the_bundle():
    """Review of !360: a crew moved before its first push has a bundle and no branch on the
    code host. The rule makes the worktree from the default branch and takes the branch from
    the bundle; only an item with neither starts again from the start."""
    section = _section()
    assert "When the code host has no such branch (you never pushed it), make it from the default branch" in section
    assert "`git checkout -B <branch> FETCH_HEAD`" in section
    assert "Only an item with neither a branch on the code host nor a bundle starts again from the start." in section
    assert "a branch the code host does not have" not in section


def test_the_rule_is_the_last_part_of_implementing():
    """Review of !360: no later guidance of Implementing sits under the rule's heading."""
    section = _section()
    assert "Install dependencies" not in section and "Commit authorship" not in section

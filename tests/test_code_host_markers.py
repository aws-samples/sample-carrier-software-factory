"""#545: what the factory does on one code host only is marked, with the issue for the other.

The owner, 2026-11-29: the two code hosts drifting apart is a defect. A walk on GitHub found four
things done on GitLab only, each known only from a comment in the code. Every such marker in the
merger, the review, the tier job and the `ee-crew` commands now names the open issue that brings
the other code host along, and the release note's section is built from the same list.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import code_host_markers as chm  # noqa: E402


def test_every_code_host_marker_names_its_issue():
    bad = [f"{m.path}:{m.line}: {m.text}" for m in chm.markers() if m.issue is None]
    assert not bad, ("write `GitLab only (#<issue>)` or `GitHub only (#<issue>)`, the open issue that "
                     "brings the other code host along (AGENTS.md, \"The merge request\"):\n" + "\n".join(bad))


def test_the_four_gaps_of_the_github_walk_carry_their_issues():
    """The four gaps of the GitHub walk are done, so none carries a marker: screenshots (#541),
    where `ee-crew picture` works on GitHub now (the dashboard's view of an attachment,
    `ee_uploads.py`, still reads GitLab's only), the merge result tested before the merge (#542),
    one main-red issue per red (#543) and the review comment published again after a retried
    review (#544), all on both code hosts now."""
    issues = {m.issue for m in chm.markers()}
    assert not {542, 543, 544} & issues, issues
    where = {(m.issue, m.path) for m in chm.markers()}
    assert (541, f"{chm.EE}/ee_shim.py") not in where

def test_a_marker_without_its_issue_is_found(tmp_path):
    (tmp_path / "merger").mkdir()
    (tmp_path / "merger" / "m.py").write_text("x = 1  # GitLab only for now\ny = 2  # GitHub only (#9)\n")
    found = chm.markers(tmp_path)
    assert [(m.line, m.host, m.issue) for m in found] == [(1, "", None), (2, "GitHub", 9)]


def test_the_merger_script_is_not_listed_twice():
    assert not [m for m in chm.markers() if m.path in chm.SKIP]


def test_the_note_section_is_built_from_the_list(tmp_path):
    (tmp_path / "factory").mkdir()
    (tmp_path / "factory" / "f.py").write_text("# GitLab only (#7)\n# GitLab only (#7)\n# GitHub only (#3)\n")
    text = chm.note(chm.markers(tmp_path))
    assert text.splitlines() == [
        "## Differs by code host", "",
        "- On GitHub only, not yet on GitLab: #3 (`factory/f.py`).",
        "- On GitLab only, not yet on GitHub: #7 (`factory/f.py`).",
    ]
    assert chm.note([]).splitlines()[2] == "Nothing: the factory does the same on GitLab and GitHub."

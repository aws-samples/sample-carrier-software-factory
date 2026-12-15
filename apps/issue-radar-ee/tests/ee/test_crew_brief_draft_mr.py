"""#480: a crew opens ONE merge request per item, ready from the start, not as a Draft;
#193: it never opens a throwaway "probe" merge request first.

On 2026-11-20 four crews had probe merge requests open at once, so every change ran CI
twice and the review comments on a probe were lost when it closed (#193, which then
asked for a Draft marked ready when green). On 2026-11-26 a finished merge request
(!482) waited for its crew to take the Draft off, and the owner decided on 2026-11-27
that crews stop opening Drafts: a red pipeline or a blocking review says "not ready"."""

from __future__ import annotations

from kirocrew_ee.issue_radar.backend import crew_runtime_prompt


def _opening_section() -> str:
    brief = crew_runtime_prompt.brief_text()
    start = brief.index("## Opening the PR")
    return " ".join(brief[start:brief.index("\n## ", start + 1)].split())


def test_the_brief_asks_for_one_merge_request_ready_from_the_start():
    section = _opening_section()
    assert "Open ONE PR per item, ready from the start, not as a Draft." in section
    assert "Push to it until CI is green." in section
    assert "mark it ready" not in section and "per item, as a Draft" not in section


def test_the_brief_forbids_a_probe_merge_request():
    section = _opening_section()
    assert 'Never open a second "probe" PR for the same change' in section
    assert "never close a green one only to open it again" in section


def test_the_brief_says_what_says_not_ready_and_that_the_merger_still_skips_a_draft():
    section = _opening_section()
    assert "A red pipeline or a blocking review already says it is not ready" in section
    assert "A Draft is for a person who opens one by hand: the merger skips it." in section

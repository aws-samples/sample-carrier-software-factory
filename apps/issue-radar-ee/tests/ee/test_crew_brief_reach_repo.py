"""#386: the brief says how a crew reaches the repository when git is refused.

On 2026-11-24 four crews woke on a gateway whose GitLab refuses git over HTTPS and whose
SSH did not start inside the crew's sandbox. Two handed their issues back at the first
clone, two found the code host's API by themselves. The brief named only git, so whether
a crew found the way was luck. The section gives the order of the ways and three rules."""

from __future__ import annotations

import pytest

from kirocrew_ee.issue_radar.backend import crew_runtime_prompt

HEADING = "## Reaching the repository"


@pytest.fixture(autouse=True)
def _fresh_brief(monkeypatch):
    monkeypatch.setattr(crew_runtime_prompt, "_brief_cache", None)
    yield
    monkeypatch.setattr(crew_runtime_prompt, "_brief_cache", None)


def _section() -> str:
    brief = crew_runtime_prompt.brief_text()
    start = brief.index(HEADING)
    return " ".join(brief[start:brief.index("\n## ", start + 1)].split())


def test_the_section_comes_before_implementing():
    brief = crew_runtime_prompt.brief_text()
    assert brief.index("## Claiming") < brief.index(HEADING) < brief.index("## Implementing")


def test_the_three_ways_are_in_order():
    section = _section()
    ways = [
        "1. **git, as the gateway is set up**",
        "2. **When git cannot fetch or push: the code host's API, with your own token**",
        "3. **When neither works:** stop, hand the issue back, and quote the error word for word",
    ]
    at = [section.index(w) for w in ways]
    assert at == sorted(at)


def test_the_api_way_has_its_four_parts_in_order():
    section = _section()
    parts = ["*A working copy:*", "*The checks:*", "*The change:*", "*Keeping up with the target branch:*"]
    at = [section.index(p) for p in parts]
    assert at == sorted(at)
    assert "`crew/<name>/issue-<n>`" in section


def test_the_section_names_both_code_hosts():
    section = _section()
    for gitlab in ("`repository/archive`", "`repository/commits`", "`rebase`"):
        assert gitlab in section, gitlab
    for github in ("`tarball`", "git data API", "`contents`", "`update-branch`"):
        assert github in section, github


def test_the_three_rules():
    section = _section()
    assert ("Never another account's token, never the person's login, never a way round the sandbox, "
            "and never a request to loosen it.") in section
    assert "No commit is sent before the checks the change needs have run on a working copy." in section
    assert 'which way you used, "git" or "API"' in section


def test_the_archive_gap_is_named():
    """Found taking #386 itself: an archive leaves out what `.gitattributes` marks
    `export-ignore`, here `AGENTS.md` and `factory.yml`, the very files the checks read."""
    assert "`export-ignore`" in _section()

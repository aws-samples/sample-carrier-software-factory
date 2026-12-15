"""tools/app_versions.py check (#469): the apps' numbers go up in a release where they changed,
and each release's note merge request adds one section to CHANGELOG.md, on top, while shipped
sections never change. Each case is a small repository with a release tag."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from harness import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import app_versions  # noqa: E402

RADAR = "apps/issue-radar-ee/app/issue-radar-ee/app.json"
COSTS = "apps/factory-costs/app.json"
S026 = "## [0.2.6] - 2026-11-26\n\nThe release of carrier.\n\nIssue Radar EE 0.1.0, Factory Costs 0.4.0\n"
S027 = "## [0.2.7] - 2026-12-01\n\nApp numbers.\n\nIssue Radar EE 0.1.1, Factory Costs 0.4.0\n"
TOP = "# Changelog\n\nWhat each release of the factory brings.\n\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def write(repo: Path, files: dict[str, str | None]) -> None:
    for path, text in files.items():
        p = repo / path
        if text is None:
            p.unlink()
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def commit(repo: Path, files: dict[str, str | None], msg: str = "change") -> str:
    write(repo, files)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


def radar(v: str) -> dict[str, str]:
    return {RADAR: json.dumps({"id": "issue-radar-ee", "version": v}, indent=2) + "\n",
            "apps/issue-radar-ee/pyproject.toml": f'[project]\nname = "x"\nversion = "{v}+kc0.12.1"\n'}


def costs(v: str) -> dict[str, str]:
    return {COSTS: json.dumps({"id": "factory-costs", "version": v}, indent=2) + "\n"}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository released as v0.2.6, with CHANGELOG.md holding that release's section."""
    r = tmp_path / "r"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "t@example.invalid")
    git(r, "config", "user.name", "t")
    commit(r, {**radar("0.1.0"), **costs("0.4.0"), "apps/issue-radar-ee/src/a.py": "a = 1\n",
               "apps/factory-costs/b.py": "b = 1\n", "UPGRADE-NOTE.md": "# Upgrade note: next\n\nv0.2.6\n",
               "CHANGELOG.md": TOP + S026})
    git(r, "tag", "v0.2.6")
    git(r, "tag", "v0.2.6-test.1")
    return r


def run(repo: Path, base: str | None = None) -> list[str]:
    return app_versions.check(str(repo), base, env={})


def note_mr(repo: Path, files: dict[str, str | None]) -> tuple[str, list[str]]:
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {"UPGRADE-NOTE.md": "# Upgrade note: next\n\nv0.2.7\n", **files})
    return base, run(repo, base)


def test_an_app_changed_and_its_number_not_raised_fails_naming_the_app(repo):
    commit(repo, {"apps/issue-radar-ee/src/a.py": "a = 2\n"})
    _, bad = note_mr(repo, {"CHANGELOG.md": TOP + S027 + S026})
    assert len(bad) == 1 and bad[0].startswith("Issue Radar EE:") and "still 0.1.0" in bad[0]


def test_an_app_not_changed_keeps_its_number_and_the_raised_one_passes(repo):
    commit(repo, {"apps/issue-radar-ee/src/a.py": "a = 2\n"})
    _, bad = note_mr(repo, {**radar("0.1.1"), "CHANGELOG.md": TOP + S027 + S026})
    assert bad == []


def test_a_lowered_number_fails_on_any_commit(repo):
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, costs("0.3.9"))
    bad = run(repo, base)
    assert len(bad) == 1 and bad[0].startswith("Factory Costs: its number went down")


def test_the_two_numbers_of_the_radar_must_agree(repo):
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {RADAR: json.dumps({"version": "0.1.1"}) + "\n"})
    assert any("raise both together" in b for b in run(repo, base))


def test_an_edited_shipped_section_fails(repo):
    commit(repo, {"apps/issue-radar-ee/src/a.py": "a = 2\n"})
    _, bad = note_mr(repo, {**radar("0.1.1"), "CHANGELOG.md": TOP + S027 + S026.replace("carrier", "Carrier")})
    assert any("'## [0.2.6] - 2026-11-26' shipped in v0.2.6" in b for b in bad)


def test_two_added_sections_fail(repo):
    s028 = S027.replace("0.2.7", "0.2.8")
    _, bad = note_mr(repo, {"CHANGELOG.md": TOP + s028 + S027 + S026})
    assert bad == ["CHANGELOG.md: the note's merge request adds exactly one section, on top, and "
                   "changes nothing else (2 added)"]


def test_a_note_merge_request_without_its_section_fails(repo):
    _, bad = note_mr(repo, {})
    assert any("adds exactly one section" in b and "(0 added)" in b for b in bad)


def test_a_section_added_below_the_top_fails(repo):
    _, bad = note_mr(repo, {"CHANGELOG.md": TOP + S026 + S027})
    assert any("adds exactly one section, on top" in b for b in bad)


def test_a_later_note_change_before_the_release_leaves_the_changelog_as_it_is(repo):
    note_mr(repo, {"CHANGELOG.md": TOP + S027 + S026})
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {"UPGRADE-NOTE.md": "# Upgrade note: next\n\nv0.2.7, more\n"})
    assert run(repo, base) == []
    commit(repo, {"CHANGELOG.md": TOP + S027.replace("0.2.7", "0.2.8") + S027 + S026})
    assert any("a later change of the note does not change CHANGELOG.md" in b for b in run(repo, base))


def test_a_new_heading_in_another_shape_fails(repo):
    _, bad = note_mr(repo, {"CHANGELOG.md": TOP + S027.replace(" - 2026-12-01", " (2026-12-01)") + S026})
    assert any("is not '## [X.Y.Z] - YYYY-MM-DD'" in b for b in bad)


def test_a_merge_request_without_a_note_change_that_touches_the_changelog_fails(repo):
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {"CHANGELOG.md": TOP + S027 + S026})
    bad = run(repo, base)
    assert bad == ["CHANGELOG.md: changed by a merge request that does not change UPGRADE-NOTE.md; "
                   "only the merge request of a release's note writes its section"]


def test_an_ordinary_merge_request_that_changes_an_app_passes(repo):
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {"apps/issue-radar-ee/src/a.py": "a = 2\n", "apps/factory-costs/b.py": "b = 2\n"})
    assert run(repo, base) == []


def test_the_default_branch_after_the_note_and_after_its_release_passes(repo):
    commit(repo, {"apps/issue-radar-ee/src/a.py": "a = 2\n"})
    note_mr(repo, {**radar("0.1.1"), "CHANGELOG.md": TOP + S027 + S026})
    assert run(repo) == []                      # the base is the first parent
    git(repo, "tag", "v0.2.7")
    commit(repo, {"apps/factory-costs/b.py": "b = 3\n"})
    assert run(repo) == []


def test_the_merge_request_that_creates_the_file_with_the_released_section_passes(repo):
    commit(repo, {"CHANGELOG.md": None})
    git(repo, "tag", "-f", "v0.2.6")
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {"CHANGELOG.md": TOP + S026})
    assert run(repo, base) == []
    commit(repo, {"CHANGELOG.md": TOP + S027 + S026})   # not that release's section: refused
    assert any("does not change UPGRADE-NOTE.md" in b for b in run(repo, base))


def test_the_first_note_after_a_release_without_the_file_at_its_tag(repo):
    """v0.2.7's note: the tag v0.2.6 has no CHANGELOG.md, the base has the section of v0.2.6."""
    commit(repo, {"CHANGELOG.md": None})
    git(repo, "tag", "-f", "v0.2.6")
    commit(repo, {"CHANGELOG.md": TOP + S026})
    _, bad = note_mr(repo, {"CHANGELOG.md": TOP + S027 + S026.replace("carrier", "Carrier")})
    assert any("'## [0.2.6] - 2026-11-26' of the base must stay" in b for b in bad)


FEATURE_MR = {"CI_DEFAULT_BRANCH": "main", "CI_MERGE_REQUEST_TARGET_BRANCH_NAME": "feature"}


def _feature_takes_the_default_branch(repo):
    """A feature branch from v0.2.6; the default branch writes v0.2.7's note and section and
    releases it; the feature merges the default branch in. Returns the feature's tip before the
    merge, the merge request's base."""
    git(repo, "checkout", "-q", "-b", "feature")
    feature = commit(repo, {"apps/factory-costs/c.py": "c = 1\n"})
    git(repo, "checkout", "-q", "main")
    commit(repo, {"apps/issue-radar-ee/src/a.py": "a = 2\n"})
    note_mr(repo, {**radar("0.1.1"), "CHANGELOG.md": TOP + S027 + S026})
    git(repo, "tag", "v0.2.7")
    git(repo, "checkout", "-q", "feature")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge main", "main")
    return feature


def test_a_feature_branch_that_merges_the_default_branch_in_passes(repo):
    """#481: the note and the section came from the default branch, which checked them."""
    feature = _feature_takes_the_default_branch(repo)
    assert app_versions.check(str(repo), feature, env=FEATURE_MR) == []
    # #499: without the merge request's branches the release tag is the base, which passes too.
    assert run(repo, feature) == []


def test_a_shallow_feature_pipeline_finds_the_merge_after_the_default_branch_moved(repo, tmp_path):
    """#481 (AI review of !506): CI clones a few commits deep and the default branch has moved on
    since the merge; the check still finds the default-branch commit the feature holds."""
    feature = _feature_takes_the_default_branch(repo)
    git(repo, "checkout", "-q", "main")
    for i in range(3):
        commit(repo, {"apps/factory-costs/b.py": f"b = {i + 5}\n"})
    git(repo, "checkout", "-q", "feature")
    git(repo, "config", "uploadpack.allowAnySHA1InWant", "true")
    ci = tmp_path / "ci"
    subprocess.run(["git", "clone", "-q", "--depth=1", "--no-tags", "-b", "feature",
                    f"file://{repo}", str(ci)], check=True, capture_output=True)
    assert app_versions.check(str(ci), feature, env=FEATURE_MR) == []


def test_a_feature_branch_that_also_edits_the_changelog_is_still_checked(repo):
    feature = _feature_takes_the_default_branch(repo)
    commit(repo, {"CHANGELOG.md": TOP + S027.replace("App numbers", "Numbers") + S026})
    bad = app_versions.check(str(repo), feature, env=FEATURE_MR)
    assert any("shipped in v0.2.7 and must stay" in b for b in bad)
    assert any("does not change UPGRADE-NOTE.md" in b for b in bad)


def behind(repo: Path) -> str:
    """#499: a branch cut at v0.2.6, then v0.2.7 released on main (Issue Radar EE 0.1.1 and its
    section). The branch is checked out; its base (the branch point) is returned."""
    cut = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", "older")
    git(repo, "checkout", "-q", "main")
    commit(repo, {"apps/issue-radar-ee/src/a.py": "a = 2\n"})
    commit(repo, {**radar("0.1.1"), "UPGRADE-NOTE.md": "# Upgrade note: next\n\nv0.2.7\n",
                  "CHANGELOG.md": TOP + S027 + S026}, "note")
    git(repo, "tag", "v0.2.7")
    git(repo, "checkout", "-q", "older")
    return cut


def test_a_branch_cut_before_the_release_that_changes_no_number_passes(repo):
    base = behind(repo)
    commit(repo, {"apps/issue-radar-ee/src/b.py": "b = 1\n"})
    assert run(repo, base) == []


def test_a_branch_cut_before_the_release_that_lowers_a_number_fails_against_its_base(repo):
    base = behind(repo)
    commit(repo, costs("0.3.9"))
    bad = run(repo, base)
    assert bad == [f"Factory Costs: its number went down, 0.4.0 at the base {base[:8]} and 0.3.9 now"]


def test_a_branch_cut_before_the_release_that_edits_a_section_of_its_base_fails(repo):
    base = behind(repo)
    commit(repo, {"CHANGELOG.md": TOP + S026.replace("carrier", "the carrier")})
    # v0.2.6 is the branch's own release: its section is a shipped one there.
    assert any("the section '## [0.2.6] - 2026-11-26' shipped in v0.2.6 and must stay" in b for b in run(repo, base))


def test_the_release_merged_into_a_branch_cut_before_it_passes_and_its_own_change_is_judged(repo):
    """#499, !515: the default branch merged into an older branch brings the release's note and
    section; against the branch's own base that is no change of the merge request."""
    base = behind(repo)
    commit(repo, {"apps/issue-radar-ee/src/b.py": "b = 1\n"})
    git(repo, "merge", "-q", "--no-edit", "main")
    assert run(repo, base) == []
    commit(repo, {"CHANGELOG.md": TOP + S027 + S026.replace("carrier", "the carrier")})
    assert any("'## [0.2.6] - 2026-11-26' shipped in v0.2.7" in b for b in run(repo, base))


def test_a_note_on_a_branch_behind_the_release_still_adds_one_section(repo):
    """Review of !523: behind v0.2.7, rule 4 is judged against v0.2.6, the branch's own release:
    a note merge request that adds two sections stays red."""
    base = behind(repo)
    commit(repo, {"UPGRADE-NOTE.md": "# Upgrade note: next\n\nv0.2.7b\n",
                  "CHANGELOG.md": TOP + S027 + S027.replace("0.2.7", "0.2.8") + S026})
    assert any("adds exactly one section" in b for b in run(repo, base))


def test_a_branch_behind_the_release_without_a_base_fails(repo):
    """Review of !523: behind the release and no base to read, nothing could be compared, so the
    check fails instead of passing in silence."""
    behind(repo)
    commit(repo, costs("0.3.9"))
    bad = run(repo, "0" * 40)
    assert bad == ["the release v0.2.7 is not in this commit's history and no base could be read: "
                   "rules 1, 2 and 5 cannot be checked; pass --base <commit>"]


def test_a_shallow_clone_that_contains_the_release_is_not_taken_for_one_behind_it(repo, tmp_path):
    """Review of !523: CI clones shallow; a branch that has the release beyond the clone's depth
    is deepened to the tag and judged against the tag, as a full clone is."""
    commit(repo, {**radar("0.1.1"), "UPGRADE-NOTE.md": "# Upgrade note: next\n\nv0.2.7\n",
                  "CHANGELOG.md": TOP + S027 + S026}, "note")
    git(repo, "tag", "v0.2.7")
    for i in range(3):
        commit(repo, {"apps/issue-radar-ee/src/c.py": f"c = {i}\n"})
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, radar("0.1.0"))                      # lowers the number the release raised
    clone = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth=1", f"file://{repo}", str(clone)], check=True)
    git(clone, "fetch", "-q", "--depth=1", "origin", "+refs/tags/v0.2.7:refs/tags/v0.2.7")
    assert git(clone, "rev-parse", "--is-shallow-repository") == "true"
    assert subprocess.run(["git", "-C", str(clone), "merge-base", "--is-ancestor", "v0.2.7", "HEAD"]).returncode != 0
    assert app_versions.check(str(clone), base, env={}) == [
        "Issue Radar EE: its number went down, 0.1.1 at v0.2.7 and 0.1.0 now"]
    assert subprocess.run(["git", "-C", str(clone), "merge-base", "--is-ancestor", "v0.2.7", "HEAD"]).returncode == 0


def test_a_branch_that_contains_the_release_and_lowers_a_number_fails_as_before(repo):
    behind(repo)
    git(repo, "checkout", "-q", "main")
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, radar("0.1.0"))
    assert run(repo, base) == [
        "Issue Radar EE: its number went down, 0.1.1 at v0.2.7 and 0.1.0 now"]


def test_the_cli_is_silent_on_a_pass_and_names_each_failure(repo, capsys):
    base = git(repo, "rev-parse", "HEAD")
    assert app_versions.main(["check", "--repo", str(repo), "--base", base]) == 0
    assert capsys.readouterr().out == ""
    commit(repo, costs("0.3.0"))
    assert app_versions.main(["check", "--repo", str(repo), "--base", base]) == 1
    assert capsys.readouterr().out.startswith("app_versions: Factory Costs: its number went down")


@pytest.mark.repo_wide
def test_every_section_of_this_changelog_has_the_release_heading():
    """Every section of the CHANGELOG.md this repository carries has the heading the rules ask for."""
    _, secs = app_versions.sections((Path(ROOT) / "CHANGELOG.md").read_text())
    assert secs and all(app_versions.HEADING.match(h) for h, _ in secs)

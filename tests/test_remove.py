"""tools/remove.py: taking the factory's part out of a repository (operation D, step 1 of
docs/designs/operation-d-remove.md), on temporary git repositories made by tools/upgrade.py."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys

import pytest

from harness import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import remove  # noqa: E402
import upgrade  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "ee_layout", os.path.join(ROOT, "apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/ee_layout.py"))
ee_layout = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ee_layout)

PKG = {
    "factory/fcore.py": "core\n",
    "factory/tier.py": "tier\n",
    "factory/mirror.py": "stays in the package\n",
    "review/review.sh": "#!/bin/sh\necho review\n",
    "merger/factory-merger.py": "merger\n",
    "templates/ci.gitlab.yml": "ci\n",
    "COMMIT": "a" * 40 + "\n",
    "TAG": "v0.2.0\n",  # a release or a stand build only (#74)
}
AGENTS_TEXT = ("# Agents\n\nBuild with make.\n\n<!-- factory:start -->\n## Factory rules\n\nCrews ...\n"
               "<!-- factory:end -->\n\n## Style\n\nShort lines.\n")
JOURNAL = {".kcfactory/README.md": "# Journal\n", ".kcfactory/01-plan.md": "# Plan\n"}


def put(root, files):
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return root


def git(repo, *args):
    done = subprocess.run(["git", "-C", str(repo), "-c", "user.name=Pat Person", "-c", "user.email=p@example.com",
                           "-c", "core.autocrlf=false", *args], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


def commit(repo, msg="change"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)


def files(repo):
    """Every file of the work tree but .git, with its bytes."""
    out = {}
    for d, dirs, names in os.walk(repo):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in names:
            p = os.path.join(d, n)
            out[os.path.relpath(p, repo)] = open(p, "rb").read()
    return out


def run(repo, *args):
    return remove.main(["remove.py", str(repo), "--by", "Pat Person", *args])


def release(root):
    """PKG as a release has it (#74): COMMIT, TAG, and a SHA256SUMS that lists every file."""
    put(root, PKG)
    lines = []
    for d, _, names in os.walk(root):
        for n in names:
            rel = os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
            lines.append(f"{hashlib.sha256(open(os.path.join(d, n), 'rb').read()).hexdigest()}  {rel}\n")
    (root / "SHA256SUMS").write_text("".join(sorted(lines, key=lambda x: x.split("  ", 1)[1])))
    return root


def make(tmp_path, *, layout="legacy", forge="gitlab", ci_extra="", agents=AGENTS_TEXT):
    """A repository with the factory installed by upgrade.py into `.kcfactory/`, gated, next to
    the onboarding journal, and committed. The legacy layout is the same copy moved by hand to
    `factory/`, as configure vendored it before #74."""
    pkg = release(tmp_path / "pkg")
    repo = put(tmp_path / "repo", {"README.md": "app\n", "AGENTS.md": agents, **JOURNAL})
    git(repo, "init", "-q")
    commit(repo, "start")
    assert upgrade.main(["upgrade.py", str(repo), "--package", str(pkg)]) == 0
    commit(repo, "install the factory")
    if layout == "legacy":  # the copy in factory/ and the journal at the top of .kcfactory/
        os.mkdir(repo / "factory")
        for f in sorted(os.listdir(repo / ".kcfactory")):
            if f != upgrade.JOURNAL:
                git(repo, "mv", f".kcfactory/{f}", f"factory/{f}")
        for k in JOURNAL:
            git(repo, "mv", f".kcfactory/journal/{k.split('/', 1)[1]}", k)
        os.rmdir(repo / ".kcfactory/journal")  # git keeps no empty folder
        commit(repo, "the copy where configure vendored it before #74")
    folder = "factory" if layout == "legacy" else ".kcfactory"
    put(repo, {"factory.yml": f"version: 1\ngate_paths:\n  - {folder}/**\ndesigns:\n  dir: docs/designs\n",
               f"{folder}/ci.gitlab.yml": "factory jobs\n", f"{folder}/triage-prompt.md": "triage\n",
               f"{folder}/docs-baseline.txt": "debt\n", "docs/designs/one.md": "# A design\n"})
    if forge == "gitlab":
        put(repo, {".gitlab-ci.yml": f"stages: [test]\n{ci_extra}include:\n  - local: {folder}/ci.gitlab.yml\n\n"
                                     "unit:\n  stage: test\n  script: [make test]\n"})
    else:
        put(repo, {".github/workflows/factory.yml": "name: factory\n", ".github/workflows/ci.yml": "name: ci\n"})
    commit(repo, "configure the factory")
    return repo


@pytest.mark.parametrize("forge", ["gitlab", "github"])
@pytest.mark.parametrize("layout", ["legacy", "kcfactory"])
def test_each_layout_ends_with_no_factory_part(tmp_path, layout, forge):
    repo = make(tmp_path, layout=layout, forge=forge)
    # The upgrade keeps the journal in .kcfactory/journal/ (#74); the legacy layout has it at the top.
    kept = [k if layout == "legacy" else k.replace(".kcfactory/", ".kcfactory/journal/") for k in JOURNAL]
    journal = {k: (repo / k).read_bytes() for k in kept}
    designs = (repo / "docs/designs/one.md").read_bytes()
    assert run(repo) == 0
    assert not (repo / "factory.yml").exists()
    assert not (repo / "factory").exists()
    assert not (repo / ".kcfactory/fcore.py").exists() and not (repo / ".kcfactory/PACKAGE").exists()
    top = ["01-plan.md", "README.md", "REMOVED.md"] if layout == "legacy" else ["REMOVED.md", "journal"]
    assert sorted(os.listdir(repo / ".kcfactory")) == top
    assert {k: (repo / k).read_bytes() for k in kept} == journal
    assert (repo / "docs/designs/one.md").read_bytes() == designs
    if forge == "gitlab":
        ci = (repo / ".gitlab-ci.yml").read_text()
        assert "ci.gitlab.yml" not in ci and "include" not in ci
        assert "unit:" in ci and "stages: [test]" in ci
    else:
        assert not (repo / ".github/workflows/factory.yml").exists()
        assert (repo / ".github/workflows/ci.yml").exists()
    agents = (repo / "AGENTS.md").read_text()
    assert "factory:start" not in agents and "factory:end" not in agents and "Factory rules" not in agents
    assert agents == "# Agents\n\nBuild with make.\n\n## Style\n\nShort lines.\n"
    text = (repo / ".kcfactory/REMOVED.md").read_text()
    assert text.startswith("The Carrier factory was removed from this repository on ")
    assert "by Pat Person, with installer " + "a" * 40 in text.splitlines()[0]
    assert [line for line in text.splitlines() if line.startswith("## ")] == list(remove.HEADINGS)
    plan = ".kcfactory/01-plan.md" if layout == "legacy" else ".kcfactory/journal/01-plan.md"
    assert "`docs/designs`" in text and f"`{plan}`" in text
    assert ee_layout.choose(repo, None) == {"layout": None, "dir": None, "why": ""}


def test_a_second_run_changes_nothing(tmp_path):
    repo = make(tmp_path, layout="kcfactory")
    assert run(repo) == 0
    commit(repo, "remove the factory")
    before = files(repo)
    assert run(repo) == 0
    assert files(repo) == before
    assert git(repo, "status", "--porcelain") == ""


def test_check_writes_nothing(tmp_path, capsys):
    repo = make(tmp_path)
    before = files(repo)
    assert run(repo, "--check") == 0
    assert files(repo) == before
    out = capsys.readouterr().out
    assert "delete factory.yml" in out and "delete factory/fcore.py" in out and "write  .kcfactory/REMOVED.md" in out


def test_a_dirty_tree_is_refused_with_nothing_changed(tmp_path, capsys):
    repo = make(tmp_path)
    put(repo, {"README.md": "app, edited\n"})
    before = files(repo)
    assert run(repo) == 2
    assert files(repo) == before
    assert "uncommitted changes" in capsys.readouterr().err


@pytest.mark.parametrize("layout", ["legacy", "kcfactory"])
def test_a_stray_file_in_the_copy_is_refused_and_named(tmp_path, capsys, layout):
    repo = make(tmp_path, layout=layout)
    folder = "factory" if layout == "legacy" else ".kcfactory"
    put(repo, {f"{folder}/local_hack.py": "mine\n"})
    commit(repo, "a file of our own")
    before = files(repo)
    assert run(repo) == 2
    assert files(repo) == before
    assert f"{folder}/local_hack.py" in capsys.readouterr().err


def test_the_forge_and_person_lines_go_into_their_sections(tmp_path):
    repo = make(tmp_path)
    forge = put(tmp_path / "in", {"forge.md": "- CI variable `KIRO_API_KEY` deleted\n",
                                  "person.md": "- the GitLab user `ee-merger`: Admin > Users\n"})
    assert run(repo, "--forge", str(forge / "forge.md"), "--person", str(forge / "person.md")) == 0
    text = (repo / ".kcfactory/REMOVED.md").read_text()
    removed = text[text.index("## Removed"):text.index("## Left on purpose")]
    person = text[text.index("## For a person"):text.index("## To install again")]
    assert "`KIRO_API_KEY` deleted" in removed
    assert "`ee-merger`" in person


def test_the_include_of_kcfactory_is_not_read_as_the_legacy_one():
    text = "include:\n  - local: .kcfactory/ci.gitlab.yml\n  - local: other.yml\n"
    assert remove.gitlab_ci(text, "factory") is None
    assert remove.gitlab_ci(text, ".kcfactory") == "include:\n  - local: other.yml\n"


@pytest.mark.parametrize("line", ["include: { local: factory/ci.gitlab.yml }\n",
                                  "include: factory/ci.gitlab.yml\n",
                                  "include:\n  - { local: '/factory/ci.gitlab.yml' }\n"])
def test_the_one_line_and_quoted_include_forms_go(line):
    assert remove.gitlab_ci("stages: [test]\n" + line, "factory") == "stages: [test]\n"


def test_the_rest_of_the_ci_file_keeps_every_byte():
    # Blank lines inside a block scalar are content (review of #201).
    rest = "unit:\n  script: |\n    echo a\n\n\n\n    echo b\n"
    before = "stages: [test]\ninclude:\n  - local: factory/ci.gitlab.yml\n" + rest
    assert remove.gitlab_ci(before, "factory") == "stages: [test]\n" + rest
    assert remove.gitlab_ci("include: factory/ci.gitlab.yml\n\n\n\n" + rest, "factory") == "\n\n\n" + rest


def test_an_include_with_keys_under_it_is_refused():
    # Its rules: would be left behind, or attach to the next include (review of #201).
    with pytest.raises(remove.Refused, match="more keys under it"):
        remove.gitlab_ci("include:\n  - local: factory/ci.gitlab.yml\n    rules:\n      - if: $X\n", "factory")
    assert remove.gitlab_ci("include:\n  - local: factory/ci.gitlab.yml\n  - local: b.yml\n    rules: []\n",
                            "factory") == "include:\n  - local: b.yml\n    rules: []\n"


def test_the_legacy_merger_left_by_the_move_goes_too(tmp_path):
    repo = make(tmp_path, layout="kcfactory")
    put(repo, {"factory/factory-merger.py": "merger\n"})
    commit(repo, "the move keeps the old merger path")
    assert run(repo) == 0
    assert not (repo / "factory").exists()
    assert ee_layout.choose(repo, None) == {"layout": None, "dir": None, "why": ""}


def test_another_file_left_in_factory_during_the_move_is_refused(tmp_path, capsys):
    repo = make(tmp_path, layout="kcfactory")
    put(repo, {"factory/factory-merger.py": "merger\n", "factory/notes.md": "ours\n"})
    commit(repo, "two files in factory/")
    before = files(repo)
    assert run(repo) == 2
    assert files(repo) == before
    err = capsys.readouterr().err
    assert "factory/notes.md" in err and "factory/factory-merger.py" in err


def test_an_include_in_another_form_is_refused():
    with pytest.raises(remove.Refused):
        remove.gitlab_ci("include:\n  - project: x\n    file: factory/ci.gitlab.yml\n", "factory")


def test_broken_agents_markers_are_refused(tmp_path, capsys):
    repo = make(tmp_path, agents="# A\n<!-- factory:start -->\nrules\n")
    before = files(repo)
    assert run(repo) == 2
    assert files(repo) == before
    assert "markers" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["AGENTS.md", ".gitlab-ci.yml"])
def test_a_file_to_edit_that_is_not_utf8_is_refused_with_nothing_changed(tmp_path, capsys, name):
    # Decoding it loosely would rewrite the bytes around the factory's part (review of #201).
    repo = make(tmp_path)
    put(repo, {name: (repo / name).read_bytes() + "# caf\xe9\n".encode("latin-1")})
    commit(repo, "a latin-1 line")
    before = files(repo)
    assert run(repo) == 2
    assert files(repo) == before
    assert f"{name} is not UTF-8" in capsys.readouterr().err


def test_a_copy_without_its_record_is_refused(tmp_path, capsys):
    repo = make(tmp_path)
    git(repo, "rm", "-q", "factory/PACKAGE")
    commit(repo, "no record")
    assert run(repo) == 2
    assert "no PACKAGE" in capsys.readouterr().err


@pytest.mark.parametrize("forge", ["gitlab", "github"])
@pytest.mark.parametrize("layout", ["legacy", "kcfactory"])
def test_upgrade_installs_into_the_removed_repository_as_a_first_install(tmp_path, capsys, layout, forge):
    """Operation D step 4 (#204), "A later install starts clean": tools/upgrade.py runs on the
    result of the removal as on a repository that never had the factory, with the same files
    written and the same report."""
    repo = make(tmp_path / "removed", layout=layout, forge=forge)
    assert run(repo) == 0
    commit(repo, "remove the factory")
    assert ee_layout.choose(repo, None) == {"layout": None, "dir": None, "why": ""}
    # The same work tree, in a repository the factory was never installed in.
    fresh = put(tmp_path / "fresh", files(repo))
    git(fresh, "init", "-q")
    commit(fresh, "start")
    pkg = tmp_path / "removed" / "pkg"
    capsys.readouterr()

    assert upgrade.main(["upgrade.py", str(repo), "--package", str(pkg)]) == 0
    again = capsys.readouterr()
    assert upgrade.main(["upgrade.py", str(fresh), "--package", str(pkg)]) == 0
    first = capsys.readouterr()
    assert again.out == first.out and again.err == first.err == ""
    # #74: a first install goes into .kcfactory/, where REMOVED.md waits for configure to delete it.
    assert f"{upgrade.DEST}/{upgrade.RECORD} written: the record the next upgrade starts from" in again.out
    for word in ("Replaced", "Merged", "Put back", "No longer in the package", "Differs", "not from the package"):
        assert word not in again.out, again.out
    assert files(repo) == files(fresh)
    assert ee_layout.choose(repo, None) == ee_layout.choose(fresh, None)


def test_a_repository_the_factory_was_removed_from_installs_as_a_first_install(tmp_path, capsys):
    """Operation D, "A later install starts clean": upgrade.py on what remove.py left installs as on
    a repository that never had the factory, and leaves REMOVED.md for configure to delete."""
    repo = make(tmp_path, layout="kcfactory")
    assert run(repo) == 0
    commit(repo, "remove the factory")
    removed = (repo / ".kcfactory/REMOVED.md").read_bytes()
    journal = {k: (repo / k).read_bytes() for k in tracked_journal(repo)}
    capsys.readouterr()
    assert upgrade.main(["upgrade.py", str(repo), "--package", str(tmp_path / "pkg")]) == 0
    out = capsys.readouterr().out
    assert "no installed copy; the package goes into .kcfactory/" in out
    assert (repo / ".kcfactory/fcore.py").exists() and (repo / ".kcfactory/PACKAGE").exists()
    assert (repo / ".kcfactory/REMOVED.md").read_bytes() == removed
    assert {k: (repo / k).read_bytes() for k in journal} == journal


def tracked_journal(repo):
    return [f for f in git(repo, "ls-files", ".kcfactory/journal").splitlines()]

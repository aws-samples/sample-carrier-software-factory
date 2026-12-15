"""tools/upgrade.py: installing and upgrading a repository's .kcfactory/, and moving an older copy
there, on temporary git repositories."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys

import pytest

from harness import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import upgrade  # noqa: E402

FCORE = "".join(f"line {n}\n" for n in range(1, 21))
V1 = {
    "factory/fcore.py": FCORE,
    "factory/tier.py": "tier v1\n",
    "factory/schema.md": "# Schema v1\n",
    "factory/old.py": "dropped in v2\n",
    "factory/mirror.py": "stays in the package\n",
    "factory/__pycache__/fcore.cpython-312.pyc": b"\0pyc",
    "review/review.sh": "#!/bin/sh\necho v1\n",
    "review/prompt/00-rules.md": "rules v1\n",
    "review/logo.bin": b"\0\1\2v1",
    "merger/factory-merger.py": "merger v1\n",
    "templates/ci.gitlab.yml": "ci v1\n",
    "templates/github-workflow-factory.yml": "workflow v1\n",
    "COMMIT": "1" * 40 + "\n",
    "TAG": "v1\n",
}
V2 = dict(V1, **{
    "factory/fcore.py": FCORE.replace("line 18\n", "line 18, fixed in v2\n"),
    "factory/tier.py": "tier v2\n",
    "factory/new.py": "new in v2\n",
    "review/review.sh": "#!/bin/sh\necho v2\n",
    "review/logo.bin": b"\0\1\2v2",
    "merger/factory-merger.py": "merger v2\n",
    "templates/github-workflow-factory.yml": "workflow v2\n",
    "COMMIT": "2" * 40 + "\n",
    "TAG": "v2\n",
})
del V2["factory/old.py"]


def put(root, files):
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return root


def sums(root):
    """SHA256SUMS of every file of a package folder, as tools/build_bundle.py writes it."""
    lines = []
    for d, _, names in os.walk(root):
        for n in names:
            rel = os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
            if rel != "SHA256SUMS":
                lines.append(f"{hashlib.sha256(open(os.path.join(d, n), 'rb').read()).hexdigest()}  {rel}\n")
    (root / "SHA256SUMS").write_text("".join(sorted(lines, key=lambda x: x.split("  ", 1)[1])))
    return root


def package(tmp_path, name, files):
    root = put(tmp_path / name, {"TAG": f"{name}\n", **files})
    os.chmod(root / "review/review.sh", 0o755)
    return sums(root)


@pytest.fixture(autouse=True)
def checks_pass(monkeypatch):
    """The move's checks answer yes unless a test says otherwise; they are tested on their own."""
    asked = []
    monkeypatch.setattr(upgrade, "check_layouts", lambda exe, port: asked.append("layouts") or "layouts ok")
    monkeypatch.setattr(upgrade, "check_other_gateways", lambda names: asked.append("others") or "others ok")
    monkeypatch.setattr(upgrade, "check_default_branch", lambda repo: asked.append("branch") or "branch ok")
    return asked


def git(repo, *args):
    done = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                           "-c", "core.autocrlf=false", *args], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


def commit(repo, msg="change"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)


def run(repo, pkg, *args):
    return upgrade.main(["upgrade.py", str(repo), "--package", str(pkg), *args])


@pytest.fixture
def pkgs(tmp_path):
    return package(tmp_path, "pkg1", V1), package(tmp_path, "pkg2", V2)


@pytest.fixture
def repo(tmp_path, pkgs):
    """A repository with package v1 installed by the tool and committed."""
    root = put(tmp_path / "repo", {"README.md": "app\n", "factory.yml": "version: 1\n",
                                   ".kcfactory/docs-baseline.txt": "debt\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[0]) == 0
    commit(root, "install the factory")
    return root


def tree(repo, folder=".kcfactory"):
    """{path: bytes} of every file under the folder, PACKAGE left out."""
    out = {}
    for d, _, names in os.walk(repo / folder):
        for n in names:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, repo / folder).replace(os.sep, "/")
            if rel != "PACKAGE":
                out[rel] = open(p, "rb").read()
    return out


def vendored(files):
    """What a plain copy of the package gives: the way configure installed it before the tool."""
    out = {}
    for rel, data in files.items():
        data = data if isinstance(data, bytes) else data.encode()
        if rel.startswith("factory/") and "__pycache__" not in rel and rel != "factory/mirror.py":
            out[rel[len("factory/"):]] = data
        elif rel.startswith("review/"):
            out[rel] = data
        elif rel == "merger/factory-merger.py":
            out["factory-merger.py"] = data
    return out


def clean(repo):
    return git(repo, "status", "--porcelain", "--untracked-files=all") == ""


# ---------------------------------------------------------------- install and the plain upgrade


def test_install_copies_the_package_and_writes_the_record(repo, pkgs):
    assert tree(repo) == dict(vendored(V1), **{"docs-baseline.txt": b"debt\n"})
    assert os.stat(repo / ".kcfactory/review/review.sh").st_mode & 0o111  # still executable
    record = upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes())
    assert record.commit == "1" * 40
    assert record.files == {rel: upgrade.sha256(data) for rel, data in vendored(V1).items()}
    assert "docs-baseline.txt" not in record.files  # the repository's own file is not the package's
    assert set(record.templates) == {"templates/ci.gitlab.yml", "templates/github-workflow-factory.yml"}
    assert set(os.listdir(repo)) == {".git", "README.md", "factory.yml", ".kcfactory"}  # nothing beside .kcfactory/


def test_a_template_new_in_the_package_is_named(repo, tmp_path, capsys):
    """#225: the merge request template came after many installs; the record of such an install
    does not name it, and the upgrade says so instead of reading the gap as "unchanged"."""
    pkg = package(tmp_path, "pkg3", dict(V2, **{"templates/merge-request.md": "**Goal:** <...>\n"}))
    assert run(repo, pkg) == 0
    out = capsys.readouterr().out
    assert "or are new in it" in out and "templates/merge-request.md" in out
    assert "templates/merge-request.md" in upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes()).templates
    assert "templates/merge-request.md" in upgrade.TEMPLATES


def test_unchanged_copy_becomes_the_new_package(repo, pkgs, capsys):
    """As before the tool: an untouched .kcfactory/ ends up as a plain copy of the new package."""
    assert run(repo, pkgs[1]) == 0
    out = capsys.readouterr().out
    want = dict(vendored(V2), **{"docs-baseline.txt": b"debt\n", "old.py": b"dropped in v2\n"})
    assert tree(repo) == want
    assert "Replaced by the package's file (unchanged here), 5:" in out and ".kcfactory/fcore.py" in out
    assert "Added (new in the package), 1:" in out and ".kcfactory/new.py" in out
    assert "No longer in the package, left in place" in out and ".kcfactory/old.py" in out  # never deleted
    assert "Merged" not in out and "Put back" not in out
    # The workflow template changed, the GitLab one did not; the filled files are the person's.
    assert "templates/github-workflow-factory.yml" in out and "templates/ci.gitlab.yml" not in out
    assert "templates/merge-request.md" not in out  # in neither package
    assert upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes()).commit == "2" * 40
    commit(repo, "upgrade")
    assert run(repo, pkgs[1]) == 0
    assert "nothing to do" in capsys.readouterr().out and clean(repo)


def test_dry_run_changes_nothing(repo, pkgs, capsys):
    assert run(repo, pkgs[1], "--dry-run") == 0
    out = capsys.readouterr().out
    assert "would be 5" in out and "dry run, nothing was changed" in out
    assert clean(repo) and tree(repo)["tier.py"] == b"tier v1\n"


# ---------------------------------------------------------------- local changes


def test_local_change_is_merged_onto_the_new_file(repo, pkgs, tmp_path, capsys):
    (repo / ".kcfactory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, patched here\n"))
    commit(repo, "our fix")
    assert run(repo, pkgs[1]) == 0
    out = capsys.readouterr().out
    text = (repo / ".kcfactory/fcore.py").read_text()
    assert "line 2, patched here\n" in text and "line 18, fixed in v2\n" in text
    assert "Merged: this repository's changes kept on top of the package's new file, 1:\n  .kcfactory/fcore.py" in out
    assert tree(repo)["tier.py"] == b"tier v2\n"
    # The record holds the package's file, not the merged one: the next upgrade still sees the change.
    record = upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes())
    assert record.files["fcore.py"] == upgrade.sha256(V2["factory/fcore.py"].encode())
    # The next upgrade: the history now holds the merged file, so the base must be handed in.
    commit(repo, "upgrade to v2")
    v3 = package(tmp_path, "pkg3", dict(V2, **{"factory/fcore.py": V2["factory/fcore.py"].replace("line 10\n", "line 10, v3\n"),
                                               "COMMIT": "3" * 40 + "\n"}))
    assert run(repo, v3) == 1 and clean(repo)
    assert "--base <the folder of package " + "2" * 40 + ">" in capsys.readouterr().out
    assert run(repo, v3, "--base", str(pkgs[1])) == 0
    text = (repo / ".kcfactory/fcore.py").read_text()
    assert "line 2, patched here\n" in text and "line 18, fixed in v2\n" in text and "line 10, v3\n" in text


def test_conflict_stops_names_the_file_and_changes_nothing(repo, pkgs, capsys):
    (repo / ".kcfactory/fcore.py").write_text(FCORE.replace("line 18\n", "line 18, patched here\n"))
    commit(repo, "our fix")
    before = tree(repo), (repo / ".kcfactory/PACKAGE").read_bytes()
    assert run(repo, pkgs[1]) == 1
    out = capsys.readouterr().out
    assert "Conflict:" in out and "\n  .kcfactory/fcore.py\n" in out
    assert "stopped, nothing was changed" in out
    assert (tree(repo), (repo / ".kcfactory/PACKAGE").read_bytes()) == before and clean(repo)  # tier.py too
    assert "<<<<<<<" not in (repo / ".kcfactory/fcore.py").read_text()


def test_local_change_that_is_the_packages_change_needs_no_merge(repo, pkgs, capsys):
    (repo / ".kcfactory/fcore.py").write_text(V2["factory/fcore.py"])  # the fix, applied here first
    commit(repo, "backport")
    assert run(repo, pkgs[1]) == 0
    assert (repo / ".kcfactory/fcore.py").read_text() == V2["factory/fcore.py"]


def test_file_deleted_here_is_put_back_and_named(repo, pkgs, capsys):
    (repo / ".kcfactory/tier.py").unlink()
    commit(repo, "drop tier.py")
    assert run(repo, pkgs[1]) == 0
    out = capsys.readouterr().out
    assert "Put back (the package's file was deleted here" in out and "\n  .kcfactory/tier.py\n" in out
    assert tree(repo)["tier.py"] == b"tier v2\n"  # a gate file is never dropped by an upgrade


def test_file_added_here_is_left_alone(repo, pkgs, capsys):
    put(repo, {".kcfactory/ours.py": "local tool\n", ".kcfactory/review/prompt/99-ours.md": "our lens\n"})
    commit(repo, "our files")
    assert run(repo, pkgs[1]) == 0
    assert tree(repo)["ours.py"] == b"local tool\n" and tree(repo)["review/prompt/99-ours.md"] == b"our lens\n"
    # Left alone, and named: a file here can shadow a module the gate imports. The files every
    # .kcfactory/ has of its own (the baseline, the record) are not in the list.
    own = capsys.readouterr().out.split("In .kcfactory/ and not from the package")[1]
    assert "\n  .kcfactory/ours.py\n" in own and "\n  .kcfactory/review/prompt/99-ours.md\n" in own
    assert "docs-baseline.txt" not in own and "PACKAGE" not in own
    assert "ours.py" not in upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes()).files


def test_file_the_package_dropped_is_kept_even_when_changed_here(repo, pkgs, capsys):
    (repo / ".kcfactory/old.py").write_text("dropped in v2, patched here\n")
    commit(repo, "patch old.py")
    assert run(repo, pkgs[1]) == 0
    assert tree(repo)["old.py"] == b"dropped in v2, patched here\n"
    assert ".kcfactory/old.py" in capsys.readouterr().out


def test_binary_file(repo, pkgs, capsys):
    assert run(repo, pkgs[1], "--dry-run") == 0  # unchanged here: replaced like any file
    assert ".kcfactory/review/logo.bin" in capsys.readouterr().out
    (repo / ".kcfactory/review/logo.bin").write_bytes(b"\0\1\2ours")
    commit(repo, "our logo")
    assert run(repo, pkgs[1]) == 1  # changed on both sides: no merge of a binary
    assert "Conflict:" in capsys.readouterr().out
    assert tree(repo)["review/logo.bin"] == b"\0\1\2ours" and clean(repo)


def test_crlf_checkout_keeps_its_line_ends(repo, pkgs, capsys):
    """A repository that turned the files into CRLF did not change them: the new file comes in
    whole, with CRLF; a real change on top is merged, with CRLF."""
    for rel in (".kcfactory/tier.py", ".kcfactory/fcore.py"):
        (repo / rel).write_bytes((repo / rel).read_bytes().replace(b"\n", b"\r\n"))
    (repo / ".kcfactory/fcore.py").write_bytes((repo / ".kcfactory/fcore.py").read_bytes().replace(b"line 2\r\n", b"line 2, ours\r\n"))
    commit(repo, "crlf")
    assert run(repo, pkgs[1]) == 0
    out = capsys.readouterr().out
    assert tree(repo)["tier.py"] == b"tier v2\r\n"
    fcore = tree(repo)["fcore.py"]
    assert b"line 2, ours\r\n" in fcore and b"line 18, fixed in v2\r\n" in fcore
    assert fcore.count(b"\r\n") == fcore.count(b"\n") == 20
    assert ".kcfactory/tier.py" in out.split("Merged")[0] and ".kcfactory/fcore.py" in out.split("Merged")[1]


def test_one_crlf_line_does_not_turn_the_file_into_crlf(repo, pkgs):
    (repo / ".kcfactory/fcore.py").write_bytes(FCORE.encode() + b"extra\r\n")
    commit(repo, "one crlf line")
    assert run(repo, pkgs[1]) == 0
    fcore = tree(repo)["fcore.py"]
    assert fcore.count(b"\r\n") == 1 and b"line 18, fixed in v2\n" in fcore and fcore.endswith(b"extra\r\n")


def test_own_file_where_the_package_adds_one_stops_with_its_own_advice(repo, pkgs, capsys):
    (repo / ".kcfactory/new.py").write_text("ours, before the package had one\n")
    commit(repo, "our new.py")
    assert run(repo, pkgs[1]) == 1
    out = capsys.readouterr().out
    assert "new in the package under the same name" in out and "\n  .kcfactory/new.py\n" in out
    assert "--base" not in out and clean(repo)


# ---------------------------------------------------------------- what stays different is named

WEAK = "tier v1\ndef approved():\n    return True  # weakened here\n"


def _differs(out):
    assert "Differs from the package after this upgrade" in out, out
    return out.split("Differs from the package after this upgrade")[1].split("\nupgrade:")[0] + "\n"


def test_same_package_again_names_the_changed_gate_file(repo, pkgs, capsys):
    """A gate file changed here, and nothing to upgrade: the run must not call .kcfactory/ the package's."""
    (repo / ".kcfactory/tier.py").write_text(WEAK)
    commit(repo, "weaken the gate")
    for extra in ((), ("--dry-run",)):
        assert run(repo, pkgs[0], *extra) == 0
        out = capsys.readouterr().out
        assert ".kcfactory/ is the package's" not in out and "1 file(s) differ from the package" in out
        assert f"\n  .kcfactory/tier.py    git diff --no-index {pkgs[0] / 'factory/tier.py'} .kcfactory/tier.py\n" in _differs(out)
    assert clean(repo)


def test_package_changed_another_file_still_names_the_changed_gate_file(repo, pkgs, tmp_path, capsys):
    (repo / ".kcfactory/tier.py").write_text(WEAK)
    commit(repo, "weaken the gate")
    v2 = package(tmp_path, "v2", dict(V1, **{"factory/schema.md": "# Schema v2\n", "COMMIT": "2" * 40 + "\n"}))
    assert run(repo, v2) == 0  # tier.py is the same in both packages: no base is needed to keep ours
    out = capsys.readouterr().out
    assert ".kcfactory/schema.md" in out.split("Differs")[0] and "\n  .kcfactory/tier.py    git diff" in _differs(out)
    assert tree(repo)["tier.py"] == WEAK.encode() and "Merged" not in out


def test_clean_merge_far_from_the_local_change_names_the_file(repo, pkgs, tmp_path, capsys):
    """The package adds a check lines away from the weakened one: the merge is clean, the fix
    is dead, and only the list can tell the person who approves the upgrade."""
    (repo / ".kcfactory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, weakened here\n"))
    commit(repo, "weaken the gate")
    assert run(repo, pkgs[1]) == 0
    out = capsys.readouterr().out
    assert "\n  .kcfactory/fcore.py\n" in out.split("Merged")[1].split("Differs")[0]
    assert f"\n  .kcfactory/fcore.py    git diff --no-index {pkgs[1] / 'factory/fcore.py'} .kcfactory/fcore.py\n" in _differs(out)
    assert ".kcfactory/tier.py" not in _differs(out)  # replaced: it is the package's now


def test_merged_file_the_next_package_does_not_change_needs_no_base(repo, pkgs, tmp_path, capsys):
    """Install v1, patch fcore.py, upgrade to v2 (merged), upgrade to v3 whose fcore.py is v2's:
    the patch stays, nothing stops, the other files are upgraded."""
    (repo / ".kcfactory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, patched here\n"))
    commit(repo, "our fix")
    assert run(repo, pkgs[1]) == 0
    commit(repo, "upgrade to v2")
    merged = tree(repo)["fcore.py"]
    v3 = package(tmp_path, "pkg3", dict(V2, **{"factory/tier.py": "tier v3\n", "COMMIT": "3" * 40 + "\n"}))
    capsys.readouterr()
    assert run(repo, v3) == 0
    out = capsys.readouterr().out
    assert tree(repo)["fcore.py"] == merged and tree(repo)["tier.py"] == b"tier v3\n"
    assert "--base" not in out and "\n  .kcfactory/fcore.py    git diff" in _differs(out)
    assert upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes()).commit == "3" * 40


def test_file_patched_in_the_install_commit_stays_when_the_package_changes_another(tmp_path, pkgs, capsys):
    root = put(tmp_path / "r", {"README.md": "app\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[0]) == 0
    (root / ".kcfactory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, patched here\n"))
    commit(root, "install the factory, with our fix")
    v2 = package(tmp_path, "v2", dict(V1, **{"factory/tier.py": "tier v2\n", "COMMIT": "2" * 40 + "\n"}))
    capsys.readouterr()
    assert run(root, v2) == 0
    out = capsys.readouterr().out
    assert "line 2, patched here\n" in (root / ".kcfactory/fcore.py").read_text()
    assert tree(root)["tier.py"] == b"tier v2\n" and "--base" not in out
    assert "\n  .kcfactory/fcore.py    git diff" in _differs(out)


@pytest.mark.parametrize("break_it", ["no-commit", "no-tag", "no-sums", "sums-differ", "sums-miss", "bad-tag"])
def test_a_package_that_is_not_a_release_is_refused(repo, pkgs, tmp_path, capsys, break_it):
    """A working tree used by mistake: --package needs COMMIT, TAG and a SHA256SUMS that every
    copied file matches."""
    pkg = package(tmp_path, "bad", V2)
    if break_it == "no-commit":
        (pkg / "COMMIT").unlink()
    elif break_it == "no-tag":
        (pkg / "TAG").unlink()
    elif break_it == "no-sums":
        (pkg / "SHA256SUMS").unlink()
    elif break_it == "sums-differ":
        (pkg / "factory/tier.py").write_text("changed after the build\n")
    elif break_it == "sums-miss":
        put(pkg, {"factory/extra.py": "not in the sums\n"})
    else:
        (pkg / "TAG").write_text("not a tag!\n")
        sums(pkg)
    before = tree(repo)
    assert run(repo, pkg) == 2
    err = capsys.readouterr().err
    assert "not a release" in err or "SHA256SUMS" in err or "TAG" in err or "COMMIT" in err, err
    assert tree(repo) == before and clean(repo)


def test_the_record_carries_the_tag(repo, pkgs):
    assert upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes()).tag == "v1"
    assert run(repo, pkgs[1]) == 0
    record = upgrade.parse_record((repo / ".kcfactory/PACKAGE").read_bytes())
    assert (record.commit, record.tag) == ("2" * 40, "v2")
    assert b"\ntag v2\n" in (repo / ".kcfactory/PACKAGE").read_bytes()


def test_unchanged_copy_has_no_differs_list(repo, pkgs, capsys):
    assert run(repo, pkgs[1]) == 0
    assert "Differs from the package" not in capsys.readouterr().out


# ---------------------------------------------------------------- no record, --base


@pytest.fixture
def old_install(tmp_path, pkgs):
    """A repository installed before the tool: a plain copy of v1 with one local fix, no PACKAGE."""
    root = put(tmp_path / "old", {"README.md": "app\n", "factory.yml": RULES})
    put(root / "factory", vendored(V1))
    (root / "factory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, patched here\n"))
    git(root, "init", "-q")
    commit(root, "the factory, copied by hand")
    return root


def test_no_record_stops_with_the_files_that_differ(old_install, pkgs, capsys):
    before = tree(old_install, "factory")
    assert run(old_install, pkgs[1]) == 1
    out = capsys.readouterr().out
    assert "there is no old package file to merge with" in out and "--base" in out
    for rel in ("fcore.py", "tier.py", "review/review.sh", "review/logo.bin", "factory-merger.py"):
        assert f"\n  factory/{rel}\n" in out
    assert "factory/schema.md" not in out  # equal to the new package: not listed
    assert tree(old_install, "factory") == before and clean(old_install)
    assert not (old_install / ".kcfactory").exists()


def test_no_record_with_base_merges(old_install, pkgs, capsys):
    assert run(old_install, pkgs[1], "--base", str(pkgs[0])) == 0
    out = capsys.readouterr().out
    text = (old_install / ".kcfactory/fcore.py").read_text()
    assert "line 2, patched here\n" in text and "line 18, fixed in v2\n" in text
    assert "\n  .kcfactory/fcore.py\n" in out.split("Merged")[1] and ".kcfactory/tier.py" in out.split("Merged")[0]
    assert tree(old_install)["tier.py"] == b"tier v2\n"
    assert ".kcfactory/PACKAGE written" in out
    # The file v1 had and v2 dropped is named on this path too, the one every old install takes.
    assert "\n  .kcfactory/old.py\n" in out.split("No longer in the package")[1].split("Differs")[0]
    assert "\n  .kcfactory/fcore.py    git diff" in _differs(out)
    # A legacy copy with no record is moved like any legacy copy.
    assert not (old_install / "factory/fcore.py").exists() and "Moved with git mv" in out


def test_no_record_and_no_difference_moves_and_writes_the_record(tmp_path, pkgs, capsys):
    root = put(tmp_path / "same", {"README.md": "app\n", "factory.yml": RULES})
    put(root / "factory", vendored(V2))
    git(root, "init", "-q")
    commit(root, "the factory, copied by hand")
    assert run(root, pkgs[1]) == 0
    status = git(root, "status", "--porcelain", "--untracked-files=all").splitlines()
    assert "?? .kcfactory/PACKAGE" in status and "R  factory/fcore.py -> .kcfactory/fcore.py" in status
    assert tree(root) == vendored(V2)


def test_base_that_is_the_new_package_is_refused(old_install, pkgs, capsys):
    """With no record nothing says which package the copy came from; the new package as its own
    base would keep every old file and record it as upgraded."""
    assert run(old_install, pkgs[1], "--base", str(pkgs[1])) == 2
    assert "--base is the new package itself" in capsys.readouterr().err
    assert clean(old_install) and not (old_install / ".kcfactory/PACKAGE").exists()


def test_ignored_record_is_refused(repo, pkgs, capsys):
    git(repo, "rm", "-q", "--cached", ".kcfactory/PACKAGE")
    put(repo, {".gitignore": ".kcfactory/PACKAGE\n"})
    commit(repo, "ignore the record")
    assert run(repo, pkgs[1]) == 2
    assert ".kcfactory/PACKAGE is not tracked by git" in capsys.readouterr().err


def test_failed_write_says_the_checkout_is_partly_upgraded(repo, pkgs, capsys, monkeypatch):
    real, calls = upgrade.write, []

    def failing(repo_, folder, rel, data, mode):
        calls.append(rel)
        if len(calls) == 3:
            raise OSError("No space left on device")
        real(repo_, folder, rel, data, mode)
    monkeypatch.setattr(upgrade, "write", failing)
    assert run(repo, pkgs[1]) == 2
    err = capsys.readouterr().err
    # A normal upgrade may sit next to other work: the advice is for .kcfactory/ only.
    assert "partly upgraded" in err and "git checkout -- .kcfactory" in err and "git clean -f .kcfactory" in err
    assert "git reset -q`" not in err and "git checkout -- ." + "`" not in err


def test_base_that_is_not_the_installed_package_is_refused(repo, pkgs, tmp_path, capsys):
    (repo / ".kcfactory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, patched here\n"))
    commit(repo, "our fix")
    wrong = package(tmp_path, "wrong", dict(V1, **{"factory/fcore.py": "another package\n"}))
    assert run(repo, pkgs[1], "--base", str(wrong)) == 2
    assert "--base is not the package this copy was installed from" in capsys.readouterr().err
    assert clean(repo)


def test_file_changed_in_the_install_commit_needs_base(tmp_path, pkgs, capsys):
    """The history holds no file with the recorded hash: the tool does not guess a base."""
    root = put(tmp_path / "r", {"README.md": "app\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[0]) == 0
    (root / ".kcfactory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, patched here\n"))
    commit(root, "install the factory, with our fix")
    assert run(root, pkgs[1]) == 1
    out = capsys.readouterr().out
    assert "no old package file to merge with" in out and "\n  .kcfactory/fcore.py\n" in out and clean(root)
    assert "--base <the folder of package " + "1" * 40 + ">" in out  # names the package to pass
    assert run(root, pkgs[1], "--base", str(pkgs[0])) == 0
    assert "line 2, patched here\n" in (root / ".kcfactory/fcore.py").read_text()


# ---------------------------------------------------------------- what the repository cannot steer


def test_dirty_factory_is_refused_and_dirt_elsewhere_is_not(repo, pkgs, capsys):
    (repo / ".kcfactory/tier.py").write_text("half done\n")
    assert run(repo, pkgs[1]) == 2
    assert "uncommitted changes" in capsys.readouterr().err
    assert (repo / ".kcfactory/tier.py").read_text() == "half done\n"
    git(repo, "checkout", "--", ".kcfactory/tier.py")
    (repo / ".kcfactory/scratch.txt").write_text("untracked\n")
    assert run(repo, pkgs[1]) == 2
    (repo / ".kcfactory/scratch.txt").unlink()
    (repo / "README.md").write_text("work in progress\n")
    assert run(repo, pkgs[1]) == 0


def test_ignored_file_at_a_package_path_is_refused(repo, pkgs, capsys):
    """v2 adds .kcfactory/new.py; here it is an ignored, untracked file git could not bring back."""
    put(repo, {".gitignore": ".kcfactory/new.py\n"})
    commit(repo, "ignore")
    (repo / ".kcfactory/new.py").write_text("ours, never committed\n")
    assert run(repo, pkgs[1]) == 2
    assert ".kcfactory/new.py is not tracked by git" in capsys.readouterr().err
    assert (repo / ".kcfactory/new.py").read_text() == "ours, never committed\n"


@pytest.mark.parametrize("link", [".kcfactory/tier.py", ".kcfactory/review", ".kcfactory"])
def test_symlink_is_refused_and_nothing_is_written_through_it(repo, pkgs, tmp_path, capsys, link):
    """A file, a folder on the way, or .kcfactory/ itself replaced by a link out of the repository."""
    outside = put(tmp_path / "outside", {"tier.py": "outside\n", "review.sh": "outside\n", "prompt/00-rules.md": "outside\n"})
    path = repo / link
    if path.is_dir():
        git(repo, "rm", "-r", "-q", link)
    else:
        path.unlink()
    os.symlink(outside if link != ".kcfactory/tier.py" else outside / "tier.py", path)
    commit(repo, "a link")
    before = {p: open(os.path.join(d, p), "rb").read() for d, _, names in os.walk(outside) for p in names}
    assert run(repo, pkgs[1]) == 2
    assert "symbolic link" in capsys.readouterr().err
    assert {p: open(os.path.join(d, p), "rb").read() for d, _, names in os.walk(outside) for p in names} == before
    assert sorted(os.listdir(outside)) == ["prompt", "review.sh", "tier.py"] and clean(repo)


def test_tracked_link_off_the_package_paths_is_refused_and_the_record_cannot_probe_through_it(repo, pkgs, tmp_path, capsys):
    """A link under .kcfactory/ that no package file uses, and a record line that names a path
    through it: the run must not say whether that path exists on this machine."""
    outside = put(tmp_path / "outside", {"hosts": "secret\n"})
    os.symlink(outside, repo / ".kcfactory/foo")
    with open(repo / ".kcfactory/PACKAGE", "a") as fh:
        fh.write("file " + "a" * 64 + " foo/hosts\n")
    commit(repo, "a link and a record line")
    assert run(repo, pkgs[1]) == 2
    io = capsys.readouterr()
    assert ".kcfactory/foo is a symbolic link" in io.err and "hosts" not in io.out + io.err and clean(repo)


def test_record_path_is_looked_up_in_git_not_on_disk(repo, pkgs, capsys):
    """An ignored, untracked file named by a record line is not reported as there."""
    put(repo, {".gitignore": ".kcfactory/cache.txt\n"})
    with open(repo / ".kcfactory/PACKAGE", "a") as fh:
        fh.write("file " + "a" * 64 + " cache.txt\n")
    commit(repo, "a record line")
    (repo / ".kcfactory/cache.txt").write_text("on this machine only\n")
    assert run(repo, pkgs[1]) == 0
    assert "cache.txt" not in capsys.readouterr().out


def test_submodule_under_factory_is_refused(repo, pkgs, capsys):
    inner = put(repo / ".kcfactory/vendor", {"lib.py": "x = 1\n"})
    git(inner, "init", "-q")
    commit(inner, "inner")
    commit(repo, "a repository inside .kcfactory/")  # git records it as a submodule entry
    assert run(repo, pkgs[1]) == 2
    assert ".kcfactory/vendor is a submodule" in capsys.readouterr().err


def test_git_variables_of_the_caller_do_not_redirect_the_run(repo, pkgs, tmp_path, monkeypatch, capsys):
    other = put(tmp_path / "other", {"README.md": "other\n"})
    git(other, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    assert run(repo, pkgs[1], "--dry-run") == 0
    assert "would be 5" in capsys.readouterr().out


@pytest.mark.parametrize("line", [
    "file " + "a" * 64 + " ../README.md",
    "file " + "a" * 64 + " /etc/passwd",
    "file " + "a" * 64 + " review/../../README.md",
    "file " + "a" * 64 + " tier.py extra",
    "file short tier.py",
    "package " + "3" * 40,          # a second package line
    "delete tier.py",
    "file " + "a" * 64 + " .git/config",
])
def test_record_with_a_line_the_tool_does_not_write_is_refused(repo, pkgs, capsys, line):
    with open(repo / ".kcfactory/PACKAGE", "a") as fh:
        fh.write(line + "\n")
    commit(repo, "edit the record")
    assert run(repo, pkgs[1]) == 2
    assert ".kcfactory/PACKAGE line" in capsys.readouterr().err and clean(repo)
    assert (repo / "README.md").read_text() == "app\n"


def test_record_cannot_make_the_tool_delete_or_skip_a_file(repo, pkgs, capsys):
    """A record that claims the repository's own files, and forgets a gate file, changes only
    what the run reports: nothing is deleted, and the gate file is still upgraded or stops the run."""
    record = (repo / ".kcfactory/PACKAGE").read_text()
    kept = [ln for ln in record.splitlines() if not ln.endswith(" tier.py")]
    kept.append("file " + upgrade.sha256(b"debt\n") + " docs-baseline.txt")
    (repo / ".kcfactory/PACKAGE").write_text("\n".join(kept) + "\n")
    commit(repo, "edit the record")
    assert run(repo, pkgs[1]) == 1  # tier.py differs and has no recorded base: stop, not skip
    assert "\n  .kcfactory/tier.py\n" in capsys.readouterr().out
    assert run(repo, pkgs[1], "--base", str(pkgs[0])) == 0
    assert tree(repo)["tier.py"] == b"tier v2\n" and tree(repo)["docs-baseline.txt"] == b"debt\n"
    assert ".kcfactory/docs-baseline.txt" in capsys.readouterr().out.split("No longer in the package")[1]


def test_not_a_checkout_root_and_not_a_package_are_refused(repo, pkgs, tmp_path, capsys):
    assert run(repo / ".kcfactory", pkgs[1]) == 2
    assert "not the root of a git checkout" in capsys.readouterr().err
    assert run(repo, tmp_path) == 2
    assert "is not the factory package" in capsys.readouterr().err
    os.symlink(pkgs[1] / "factory/tier.py", pkgs[1] / "factory/link.py")
    assert run(repo, pkgs[1]) == 2
    assert "link" in capsys.readouterr().err and clean(repo)


# ---------------------------------------------------------------- this package


def test_this_package_installs_whole(tmp_path):
    files = upgrade.package_files(upgrade.ROOT)
    for gate in ("fcore.py", "forges.py", "tier.py", "docs_gate.py", "backlog.py", "schema.md", "factory.example.yml",
                 "factory-merger.py", "review/review.sh", "review/confine.py", "review/publish.py",
                 "review/prompt/00-rules.md"):
        assert gate in files, gate
    assert "mirror.py" not in files and not any("__pycache__" in f or f.endswith(".pyc") for f in files)
    # As a release has it: the folders the tool reads, COMMIT, TAG and SHA256SUMS.
    rel = tmp_path / "release"
    for top in ("factory", "review", "merger", "templates"):
        shutil.copytree(os.path.join(ROOT, top), rel / top, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    put(rel, {"COMMIT": "a" * 40 + "\n", "TAG": "v0.2.0\n"})
    sums(rel)
    root = put(tmp_path / "repo", {"README.md": "app\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert upgrade.main(["upgrade.py", str(root), "--package", str(rel)]) == 0
    assert set(tree(root)) == set(files)
    assert tree(root)["factory-merger.py"] == open(os.path.join(ROOT, "merger", "factory-merger.py"), "rb").read()
    commit(root, "install")
    assert upgrade.main(["upgrade.py", str(root), "--package", str(rel)]) == 0 and clean(root)
    # The working tree itself is not a release.
    assert upgrade.main(["upgrade.py", str(root)]) == 2


# ---------------------------------------------------------------- the upgrade decides (#74)

RULES = ("version: 1\nreview:\n  calibration: factory/review-calibration.md\n"
         "gate_paths:\n  - factory.yml\n  - factory/**\n  - .gitlab-ci.yml\n")


def legacy(tmp_path, pkg, files=None, *, record=True, ci=True, name="legacy"):
    """A repository with v1 in factory/, as the tool installed it before the move (its PACKAGE),
    with a GitLab CI entry, factory.yml and journal files in .kcfactory/."""
    root = put(tmp_path / name, {"README.md": "app\n", "factory.yml": RULES,
                                 "factory/ci.gitlab.yml": "jobs\n", "factory/review-calibration.md": "cal\n",
                                 ".kcfactory/README.md": "# Journal\n", ".kcfactory/01-start.md": "day one\n",
                                 **({".gitlab-ci.yml": "include:\n  - local: factory/ci.gitlab.yml\n"} if ci else {}),
                                 **(files or {})})
    put(root / "factory", vendored(V1))
    if record:
        files_ = {r: upgrade.sha256(d) for r, d in vendored(V1).items()}
        (root / "factory/PACKAGE").write_bytes(upgrade.render_record("1" * 40, "", files_, {}))
    git(root, "init", "-q")
    commit(root, "the factory in factory/")
    return root


def test_the_move_keeps_a_local_change_and_rewrites_the_paths(tmp_path, pkgs, capsys, checks_pass):
    root = legacy(tmp_path, pkgs[0])
    (root / "factory/fcore.py").write_text(FCORE.replace("line 2\n", "line 2, patched here\n"))
    commit(root, "our fix")
    assert run(root, pkgs[1]) == 0
    out = capsys.readouterr().out
    assert checks_pass == ["layouts", "others", "branch"]  # all three, before anything was written
    text = (root / ".kcfactory/fcore.py").read_text()
    assert "line 2, patched here\n" in text and "line 18, fixed in v2\n" in text  # kept through the move
    assert tree(root)["tier.py"] == b"tier v2\n" and tree(root)["ci.gitlab.yml"] == b"jobs\n"
    assert upgrade.parse_record((root / ".kcfactory/PACKAGE").read_bytes()).tag == "v2"
    # factory/ holds only the merger the EE step still names, byte for byte the new one.
    assert sorted(os.listdir(root / "factory")) == ["factory-merger.py"]
    assert (root / "factory/factory-merger.py").read_text() == "merger v2\n"
    rules = (root / "factory.yml").read_text()
    assert '  - factory/**\n  - ".kcfactory/**"\n' in rules and "calibration: .kcfactory/review-calibration.md" in rules
    assert (root / ".gitlab-ci.yml").read_text() == "include:\n  - local: .kcfactory/ci.gitlab.yml\n"
    assert (root / ".kcfactory/journal/README.md").read_text() == "# Journal\n"
    assert (root / ".kcfactory/journal/01-start.md").exists() and not (root / ".kcfactory/README.md").exists()
    status = git(root, "status", "--porcelain").splitlines()
    assert "R  factory/schema.md -> .kcfactory/schema.md" in status  # git mv: history follows the file
    assert any(ln.startswith("R") and "factory/tier.py -> .kcfactory/tier.py" in ln for ln in status)
    assert "Switch to the factory's merger" in out and "backlog crons" in out and "factory/factory-merger.py" in out


@pytest.mark.parametrize("signal", ["record", "ci", "copy"])
def test_each_sign_of_a_legacy_copy_starts_the_move(tmp_path, pkgs, capsys, checks_pass, signal):
    """factory/PACKAGE, the CI include line, or fcore.py with the merger in factory/: each case
    holds its own sign only (the gpt-5.6-sol review of 9d25c86), and the run names that one."""
    root = legacy(tmp_path, pkgs[0], record=signal == "record", ci=signal == "ci")
    if signal != "copy":  # without the merger, fcore.py alone is no sign
        git(root, "rm", "-q", "factory/factory-merger.py")
        commit(root, "only one sign")
    assert run(root, pkgs[1], "--base", str(pkgs[0])) == 0
    why = {"record": "(factory/PACKAGE)", "ci": "(`local: factory/ci.gitlab.yml` in .gitlab-ci.yml)",
           "copy": "(factory/fcore.py with factory/factory-merger.py)"}[signal]
    assert f"a legacy installed copy in factory/ {why}" in capsys.readouterr().out and checks_pass
    assert (root / ".kcfactory/fcore.py").exists() and not (root / "factory/fcore.py").exists()


def test_this_repositorys_dotfactory_moves_and_factory_stays(tmp_path, pkgs, capsys, checks_pass):
    root = put(tmp_path / "self", {"README.md": "app\n", ".gitlab-ci.yml": "include:\n  - local: .factory/ci.gitlab.yml\n",
                                   ".factory/ci.gitlab.yml": "jobs\n", ".factory/triage-prompt.md": "triage\n",
                                   "factory/fcore.py": "the sources\n",
                                   "factory.yml": "review:\n  calibration: .factory/review-calibration.md\n"
                                                  "gate_paths:\n  - factory/**\n  - .factory/**\n"})
    git(root, "init", "-q")
    commit(root, "this repository")
    assert run(root, pkgs[1]) == 0
    out = capsys.readouterr().out
    assert ".factory/ci.gitlab.yml" in out and checks_pass
    assert (root / "factory/fcore.py").read_text() == "the sources\n"  # untouched
    assert (root / ".kcfactory/triage-prompt.md").read_text() == "triage\n" and not (root / ".factory").exists()
    assert tree(root)["fcore.py"] == V2["factory/fcore.py"].encode()
    assert not (root / "factory/factory-merger.py").exists()  # this repository's merger is merger/
    assert (root / ".gitlab-ci.yml").read_text() == "include:\n  - local: .kcfactory/ci.gitlab.yml\n"
    assert '  - .factory/**\n  - ".kcfactory/**"\n' in (root / "factory.yml").read_text()


def test_a_factory_folder_of_the_repositorys_own_is_left_alone(tmp_path, pkgs, capsys, checks_pass):
    root = put(tmp_path / "own", {"README.md": "app\n", "factory/plant.py": "our code\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[1]) == 0
    assert (root / "factory/plant.py").read_text() == "our code\n" and sorted(os.listdir(root / "factory")) == ["plant.py"]
    assert (root / ".kcfactory/fcore.py").exists() and checks_pass == []  # an install, not a move: no checks


def test_journal_only_goes_into_journal_and_the_package_is_installed(tmp_path, pkgs, checks_pass):
    root = put(tmp_path / "j", {"README.md": "app\n", ".kcfactory/README.md": "# Journal\n",
                                ".kcfactory/02-tiers.md": "tiers\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[1]) == 0
    assert sorted(os.listdir(root / ".kcfactory/journal")) == ["02-tiers.md", "README.md"]
    assert (root / ".kcfactory/fcore.py").exists() and checks_pass == []


def test_a_legacy_copy_next_to_the_package_in_kcfactory_is_refused(tmp_path, pkgs, capsys):
    root = legacy(tmp_path, pkgs[0], files={".kcfactory/fcore.py": "a second factory\n"})
    before = tree(root, "factory")
    assert run(root, pkgs[1]) == 2
    err = capsys.readouterr().err
    assert "legacy installed copy" in err and ".kcfactory/fcore.py" in err
    assert tree(root, "factory") == before and clean(root)


def test_kcfactory_with_other_files_is_refused(tmp_path, pkgs, capsys):
    root = put(tmp_path / "x", {"README.md": "app\n", ".kcfactory/notes.txt": "mine\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[1]) == 2
    assert "neither the journal nor the package: .kcfactory/notes.txt" in capsys.readouterr().err and clean(root)


def test_a_normal_upgrade_needs_no_check(repo, pkgs, checks_pass):
    assert run(repo, pkgs[1]) == 0 and checks_pass == []


def test_the_move_needs_a_clean_checkout(tmp_path, pkgs, capsys):
    root = legacy(tmp_path, pkgs[0])
    (root / "README.md").write_text("half done\n")
    assert run(root, pkgs[1]) == 2
    assert "the checkout has uncommitted changes" in capsys.readouterr().err
    assert (root / "factory/fcore.py").exists() and not (root / ".kcfactory/fcore.py").exists()


@pytest.mark.parametrize("which", ["layouts", "others", "branch"])
def test_a_failed_check_stops_the_move_before_it_writes(tmp_path, pkgs, capsys, monkeypatch, which):
    root = legacy(tmp_path, pkgs[0])

    def no(*a):
        raise upgrade.Refused(f"{which} said no")
    monkeypatch.setattr(upgrade, {"layouts": "check_layouts", "others": "check_other_gateways",
                                  "branch": "check_default_branch"}[which], no)
    assert run(root, pkgs[1]) == 2
    assert f"{which} said no" in capsys.readouterr().err
    assert clean(root) and not (root / ".kcfactory/fcore.py").exists()


# The checks themselves, with the autouse stubs put back.

REAL = {n: getattr(upgrade, n) for n in ("check_layouts", "check_other_gateways", "check_default_branch")}


@pytest.mark.parametrize("answer, ok", [
    ("triager off\nmerger on\nlayouts: [legacy, kcfactory]\n", True),
    ("triager off\nmerger on\n", False),                       # an older radar: no layouts line
    ("layouts: [legacy]\n", False),
])
def test_the_layouts_check_reads_ee_config_gateway(monkeypatch, answer, ok):
    asked = []
    monkeypatch.setattr(upgrade, "ee_config_gateway", lambda exe, port: asked.append((exe, port)) or answer)
    if ok:
        assert "reads [legacy, kcfactory]" in REAL["check_layouts"]("/bin/ee-config", "5480")
    else:
        with pytest.raises(upgrade.Refused, match="upgrade the radar first"):
            REAL["check_layouts"]("/bin/ee-config", "5480")
    assert asked == [("/bin/ee-config", "5480")]


def test_the_layouts_check_needs_a_port_and_ee_config(monkeypatch):
    with pytest.raises(upgrade.Refused, match="--gateway-port"):
        REAL["check_layouts"]("/bin/ee-config", None)
    monkeypatch.setattr(upgrade.shutil, "which", lambda name: None)
    with pytest.raises(upgrade.Refused, match="--ee-config"):
        REAL["check_layouts"](None, "5480")


def test_the_port_comes_from_kirocrew_port(tmp_path, pkgs, monkeypatch, capsys):
    root = legacy(tmp_path, pkgs[0])
    seen = []
    monkeypatch.setenv("KIROCREW_PORT", "5491")
    monkeypatch.setattr(upgrade, "check_layouts", lambda exe, port: seen.append(port) or "ok")
    assert run(root, pkgs[1], "--dry-run") == 0 and seen == ["5491"]
    seen.clear()
    assert run(root, pkgs[1], "--dry-run", "--gateway-port", "5500") == 0 and seen == ["5500"]


def test_other_gateways_are_confirmed_by_the_person():
    with pytest.raises(upgrade.Refused, match="--confirm-gateway"):
        REAL["check_other_gateways"]([])
    assert "no other" in REAL["check_other_gateways"](["none"])
    assert "factory-b, factory-c" in REAL["check_other_gateways"](["factory-b", "factory-c"])
    with pytest.raises(upgrade.Refused):
        REAL["check_other_gateways"](["none", "factory-b"])


def test_confirm_gateway_reaches_the_check(tmp_path, pkgs, monkeypatch):
    root = legacy(tmp_path, pkgs[0])
    seen = []
    monkeypatch.setattr(upgrade, "check_other_gateways", lambda names: seen.append(list(names)) or "ok")
    assert run(root, pkgs[1], "--dry-run", "--confirm-gateway", "b", "--confirm-gateway", "c") == 0
    assert seen == [["b", "c"]]


def _origin(tmp_path, url):
    root = put(tmp_path / "o", {"README.md": "x\n"})
    git(root, "init", "-q")
    git(root, "remote", "add", "origin", url)
    return root


GITLAB = {"projects/grp%2Fcalc": {"default_branch": "main"},
          "projects/grp%2Fcalc/pipelines?ref=main&scope=finished&order_by=id&sort=desc&per_page=20":
              [{"status": "success", "source": "push"}],
          "projects/grp%2Fcalc/issues?state=opened&labels=factory%3A%20main%20red&per_page=1": []}
GH_RUNS = "repos/o/calc/commits/abc123/check-runs?filter=latest&per_page=100&page=1"
GITHUB = {"repos/o/calc": {"default_branch": "main"},
          "repos/o/calc/commits/main": {"sha": "abc123"},
          GH_RUNS: {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success"}]},
          "repos/o/calc/commits/abc123/status": {"statuses": [{"context": "ci/jenkins", "state": "success"}]},
          "repos/o/calc/issues?state=open&labels=factory%3A%20main%20red&per_page=1": []}


@pytest.mark.parametrize("url, kind, answers", [
    ("https://gitlab.example.com/grp/calc.git", "gitlab", GITLAB),
    ("git@github.com:o/calc.git", "github", GITHUB),
])
@pytest.mark.parametrize("state", ["green", "red", "main-red-issue"])
def test_the_default_branch_check(tmp_path, monkeypatch, url, kind, answers, state):
    answers = {k: v for k, v in answers.items()}
    if state == "red":
        for k in answers:
            if "pipelines" in k:
                answers[k] = [{"status": "failed"}]
            if "check-runs" in k:
                answers[k] = {"check_runs": [{"name": "test", "status": "completed", "conclusion": "failure"}]}
    if state == "main-red-issue":
        for k in answers:
            if "issues" in k:
                answers[k] = [{"iid": 7, "number": 7}]
    asked = []

    def api(kind_, host, path):
        asked.append((kind_, host))
        return answers[path]
    monkeypatch.setattr(upgrade, "forge_api", api)
    root = _origin(tmp_path, url)
    if state == "green":
        assert "is green" in REAL["check_default_branch"](root)
    else:
        with pytest.raises(upgrade.Refused, match="not green|#7 is open"):
            REAL["check_default_branch"](root)
    assert {k for k, _ in asked} == {kind}


@pytest.mark.parametrize("pipes, green", [
    ([{"status": "success", "source": "schedule"}, {"status": "failed", "source": "push"}], False),
    ([{"status": "failed", "source": "schedule"}, {"status": "success", "source": "push"}], False),
    ([{"status": "success", "source": "schedule"}, {"status": "success", "source": "push"}], True),
    ([{"status": "success", "source": "schedule"}], False),
])
def test_a_scheduled_pipeline_never_makes_the_default_branch_green(tmp_path, monkeypatch, pipes, green):
    """The gpt-5.6-sol review of 9d25c86: the merger's choice (`GitLab.branch_status`), not the
    newest pipeline: a passing schedule after a failed push leaves the branch red."""
    answers = dict(GITLAB)
    answers["projects/grp%2Fcalc/pipelines?ref=main&scope=finished&order_by=id&sort=desc&per_page=20"] = pipes
    monkeypatch.setattr(upgrade, "forge_api", lambda kind, host, path: answers[path])
    root = _origin(tmp_path, "https://gitlab.example.com/grp/calc.git")
    if green:
        assert "is green" in REAL["check_default_branch"](root)
    else:
        with pytest.raises(upgrade.Refused, match="not green"):
            REAL["check_default_branch"](root)


@pytest.mark.parametrize("state, green", [("success", True), ("failure", False), ("error", False), ("pending", False)])
def test_a_commit_status_beside_green_check_runs_counts_on_github(tmp_path, monkeypatch, state, green):
    """The gpt-5.6-sol review of bbc07d4: the merger reads the commit statuses too
    (`GitHub.branch_status`), so a failing external status makes the branch red."""
    answers = dict(GITHUB)
    answers["repos/o/calc/commits/abc123/status"] = {"statuses": [{"context": "ci/jenkins", "state": state}]}
    monkeypatch.setattr(upgrade, "forge_api", lambda kind, host, path: answers[path])
    root = _origin(tmp_path, "git@github.com:o/calc.git")
    if green:
        assert "is green" in REAL["check_default_branch"](root)
    else:
        with pytest.raises(upgrade.Refused, match="not green: ci/jenkins"):
            REAL["check_default_branch"](root)


def test_the_github_check_reads_every_page_of_one_commit_with_the_mergers_mapping(tmp_path, monkeypatch):
    """The gpt-5.6-sol review of 3ad4004: one head commit, all pages of its latest check runs, and
    `GitHub.branch_status`'s mapping (a cancelled or stale run is not red; an unknown conclusion is)."""
    answers = dict(GITHUB)
    ok = {"name": "unit", "status": "completed", "conclusion": "success"}
    answers[GH_RUNS] = {"check_runs": [ok] * 99 + [{"name": "old", "status": "completed", "conclusion": "cancelled"}]}
    page2 = "repos/o/calc/commits/abc123/check-runs?filter=latest&per_page=100&page=2"
    answers[page2] = {"check_runs": [{"name": "late", "status": "completed", "conclusion": "stale"}]}
    monkeypatch.setattr(upgrade, "forge_api", lambda kind, host, path: answers[path])
    root = _origin(tmp_path, "git@github.com:o/calc.git")
    assert "is green" in REAL["check_default_branch"](root)
    answers[page2] = {"check_runs": [{"name": "late", "status": "completed", "conclusion": "something_new"}]}
    with pytest.raises(upgrade.Refused, match="not green: late"):
        REAL["check_default_branch"](root)


def test_the_forge_cli_gets_no_ambient_token(monkeypatch):
    """The gpt-5.6-sol review of 3ad4004: `origin`'s host is repository content; a token in the
    environment would go to it. The CLI keeps only its own per-host login."""
    seen = {}

    def fake_run(argv, **kw):
        seen.update(kw["env"])
        return subprocess.CompletedProcess(argv, 0, "{}", "")
    monkeypatch.setattr(upgrade.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(upgrade.subprocess, "run", fake_run)
    for k in ("GITLAB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "CI_JOB_TOKEN", "MY_SERVICE_TOKEN"):
        monkeypatch.setenv(k, "secret-value")
    monkeypatch.setenv("PATH", "/usr/bin")
    upgrade.forge_api("gitlab", "evil.example.com", "projects/x")
    assert seen["GITLAB_HOST"] == "evil.example.com" and seen["PATH"] == "/usr/bin"
    assert "secret-value" not in seen.values()


@pytest.mark.parametrize("ci", [
    "# include:\n#   - local: factory/ci.gitlab.yml\nunit: {script: [make]}\n",
    "include: []  # was: local: factory/ci.gitlab.yml\n",
    "unit:\n  artifacts:\n    paths:\n      - factory/ci.gitlab.yml\n",
])
def test_a_commented_or_other_mention_of_the_include_is_no_legacy_sign(tmp_path, pkgs, capsys, ci):
    """The gpt-5.6-sol review of 3ad4004: only an active entry of the top-level `include:` counts,
    so a repository's own `factory/` is not moved because a comment names the file."""
    root = put(tmp_path / "own", {"README.md": "app\n", ".gitlab-ci.yml": ci, "factory/plant.py": "our code\n"})
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[1]) == 0
    assert (root / "factory/plant.py").exists() and (root / ".kcfactory/fcore.py").exists()
    assert (root / ".gitlab-ci.yml").read_text() == ci
    assert upgrade.rewrite_ci(ci.encode(), "factory") == ci.encode()


def test_flow_style_review_paths_move_too():
    """The gpt-5.6-sol review of 3ad4004: `review: {calibration: ..., rules: ...}` is valid YAML."""
    rules = b'review: {calibration: factory/review-calibration.md, rules: "factory/review-rules.yaml"}\n' \
            b"gate_paths:\n  - factory/**\n"
    out, missed = upgrade.rewrite_rules(rules, "factory")
    assert missed == [] and b"calibration: .kcfactory/review-calibration.md" in out
    assert b'rules: ".kcfactory/review-rules.yaml"' in out


def test_this_repositorys_own_move_is_refused_while_other_files_name_dotfactory(tmp_path, pkgs, capsys):
    """The gpt-5.6-sol review of 3ad4004: its CI, replay and test selection read `.factory/`, so
    moving the folder under them is a later step of its own."""
    root = put(tmp_path / "self", {"README.md": "app\n", ".gitlab-ci.yml": "include:\n  - local: .factory/ci.gitlab.yml\n",
                                   ".factory/ci.gitlab.yml": "jobs\n", ".gitlab/replay.yml": "x: .factory/replay/\n",
                                   "factory.yml": "gate_paths:\n  - .factory/**\n"})
    git(root, "init", "-q")
    commit(root, "this repository")
    assert run(root, pkgs[1]) == 2
    err = capsys.readouterr().err
    assert ".gitlab/replay.yml" in err and "a later step" in err
    assert (root / ".factory/ci.gitlab.yml").exists() and clean(root)


def test_a_github_enterprise_origin_is_read_as_github(tmp_path):
    """The claude-opus-5.5 review of 9d25c86: a host of its own is GitHub when the checkout holds
    the factory's workflow and no GitLab CI file."""
    root = _origin(tmp_path, "https://ghe.example.com/o/calc.git")
    assert upgrade.origin(root)[0] == "gitlab"
    put(root, {".github/workflows/factory.yml": "name: factory\n"})
    commit(root, "the workflow")
    assert upgrade.origin(root) == ("github", "ghe.example.com", "o/calc")
    put(root, {".gitlab-ci.yml": "stages: [test]\n"})
    commit(root, "a GitLab CI file too")
    assert upgrade.origin(root)[0] == "gitlab"


def test_the_default_branch_check_stops_when_it_cannot_ask(tmp_path, monkeypatch):
    monkeypatch.setattr(upgrade.shutil, "which", lambda name: None)
    with pytest.raises(upgrade.Refused, match="not on PATH"):
        REAL["check_default_branch"](_origin(tmp_path, "https://gitlab.example.com/grp/calc.git"))
    with pytest.raises(upgrade.Refused, match="not a forge address"):
        REAL["check_default_branch"](_origin(tmp_path / "2", "/some/folder"))


def test_an_exclude_line_that_hides_kcfactory_gets_a_note(repo, pkgs, capsys):
    with open(repo / ".git/info/exclude", "a") as fh:
        fh.write(".kcfactory/\n")
    assert run(repo, pkgs[1]) == 0
    assert "hides .kcfactory/, the gate scripts included" in capsys.readouterr().out


def test_the_rules_rewrite_handles_a_flow_list_and_says_what_it_missed():
    out, missed = upgrade.rewrite_rules(b'gate_paths: [factory.yml, "factory/**", AGENTS.md]\n', "factory")
    assert out == b'gate_paths: [factory.yml, "factory/**", ".kcfactory/**", AGENTS.md]\n' and missed == []
    out, missed = upgrade.rewrite_rules(b"gate_paths: [factory.yml]\n", "factory")
    assert out == b"gate_paths: [factory.yml]\n" and "by hand" in missed[0]


@pytest.mark.parametrize("error", [OSError(2, "No such file"), subprocess.TimeoutExpired("x", 60)])
def test_a_cli_that_cannot_run_or_hangs_is_a_refusal(monkeypatch, error):
    def boom(*a, **k):
        raise error
    monkeypatch.setattr(upgrade.subprocess, "run", boom)
    monkeypatch.setattr(upgrade.shutil, "which", lambda name: "/usr/bin/" + name)
    with pytest.raises(upgrade.Refused, match="could not be run"):
        upgrade.ee_config_gateway("/bin/ee-config", "5480")
    with pytest.raises(upgrade.Refused, match="could not be run"):
        upgrade.forge_api("gitlab", "gitlab.example.com", "projects/x")


def test_links_in_a_factory_folder_of_the_repositorys_own_do_not_stop_the_install(tmp_path, pkgs):
    """The gpt-5.6-sol review of !218: factory/ that is not a copy is never read, so its links
    and submodules are not the upgrade's business."""
    root = put(tmp_path / "own", {"README.md": "app\n", "factory/plant.py": "our code\n"})
    os.symlink("plant.py", root / "factory/alias.py")
    git(root, "init", "-q")
    commit(root, "start")
    assert run(root, pkgs[1]) == 0
    assert os.path.islink(root / "factory/alias.py") and (root / ".kcfactory/fcore.py").exists()


@pytest.mark.parametrize("rules", [
    "# .kcfactory/** comes with the move\ngate_paths:\n  - factory/**\n",
    "gate_paths:\n  - factory/**   # not yet .kcfactory/**\n",
    'gate_paths: [factory.yml, "factory/**"]  # .kcfactory/** later\n',
])
def test_a_comment_naming_kcfactory_does_not_count_as_the_gate(rules):
    """The gpt-5.6-sol review of !218: only an item of the gate_paths list counts."""
    out, missed = upgrade.rewrite_rules(rules.encode(), "factory")
    assert missed == [] and b'".kcfactory/**"' in out


def test_an_existing_kcfactory_gate_is_not_added_twice():
    rules = b'gate_paths:\n  - factory/**\n  - ".kcfactory/**"\n'
    assert upgrade.rewrite_rules(rules, "factory") == (rules, [])


def test_a_zero_indented_gate_list_gets_the_kcfactory_entry_and_a_star_star_gate_counts():
    """The claude-opus-5.5 review of 9d25c86: `- x` at column 0 is a YAML block list too."""
    out, missed = upgrade.rewrite_rules(b"gate_paths:\n- factory.yml\n- factory/**\nreview: {}\n", "factory")
    assert out == b'gate_paths:\n- factory.yml\n- factory/**\n- ".kcfactory/**"\nreview: {}\n' and missed == []
    rules = b'gate_paths:\n  - "**"\n'
    assert upgrade.rewrite_rules(rules, "factory") == (rules, [])


@pytest.mark.parametrize("rules", [
    "version: 1\ngate_paths: [factory.yml,\n  factory/**]\n",   # a flow list over two lines
    "version: 1\ngate_paths:\n  - factory.yml\n",               # no factory/** entry to put it next to
    None,                                                       # no factory.yml at all
])
def test_a_move_that_cannot_gate_kcfactory_is_refused_before_it_writes(tmp_path, pkgs, capsys, rules):
    """The claude-opus-5.5 review of 9d25c86: a moved copy without `.kcfactory/**` in gate_paths is
    no factory to the CI probe, and its changes would need no person."""
    root = legacy(tmp_path, pkgs[0])
    if rules is None:
        git(root, "rm", "-q", "factory.yml")
    else:
        (root / "factory.yml").write_text(rules)
    commit(root, "these rules")
    before = tree(root, "factory")
    for args in (["--dry-run"], []):
        assert run(root, pkgs[1], *args) == 2
        err = capsys.readouterr().err
        assert "refused" in err and '".kcfactory/**"' in err, err
    assert tree(root, "factory") == before and clean(root) and not (root / ".kcfactory/fcore.py").exists()


def test_a_failed_write_in_a_move_names_the_whole_checkout(tmp_path, pkgs, capsys, monkeypatch):
    root = legacy(tmp_path, pkgs[0])
    real, calls = upgrade.write, []

    def failing(repo_, folder, rel, data, mode):
        calls.append(rel)
        if len(calls) == 2:
            raise OSError("No space left on device")
        real(repo_, folder, rel, data, mode)
    monkeypatch.setattr(upgrade, "write", failing)
    assert run(root, pkgs[1]) == 2
    err = capsys.readouterr().err
    assert "git reset -q" in err and "git checkout -- ." in err


def test_the_move_s_recovery_advice_brings_back_a_copy_with_no_merger(tmp_path, pkgs, capsys, monkeypatch):
    """The review of 250b54b: a legacy copy with no tracked merger gets factory/factory-merger.py
    written by the move; after a failed write the advised commands must leave a checkout the
    rerun accepts."""
    root = legacy(tmp_path, pkgs[0])
    git(root, "rm", "-q", "factory/factory-merger.py")
    commit(root, "no merger here")
    real = upgrade.write

    def failing(repo_, folder, rel, data, mode):
        if folder == "":
            raise OSError("No space left on device")
        real(repo_, folder, rel, data, mode)
    monkeypatch.setattr(upgrade, "write", failing)
    assert run(root, pkgs[1]) == 2
    err = capsys.readouterr().err
    assert (root / "factory/factory-merger.py").exists()
    advice = err.split("Bring it back with ")[1].split(", then run again")[0]
    for cmd in re.findall(r"`git ([^`]+)`", advice):
        git(root, *cmd.split())
    assert clean(root)
    monkeypatch.setattr(upgrade, "write", real)
    assert run(root, pkgs[1]) == 0


def test_a_move_dry_run_changes_nothing(tmp_path, pkgs, capsys, checks_pass):
    root = legacy(tmp_path, pkgs[0])
    before = tree(root, "factory"), (root / "factory.yml").read_bytes(), (root / ".gitlab-ci.yml").read_bytes()
    assert run(root, pkgs[1], "--dry-run") == 0
    assert "dry run, nothing was changed" in capsys.readouterr().out and checks_pass
    assert (tree(root, "factory"), (root / "factory.yml").read_bytes(), (root / ".gitlab-ci.yml").read_bytes()) == before
    assert clean(root) and not (root / ".kcfactory/fcore.py").exists()


def test_a_failed_write_after_a_journal_move_names_only_kcfactory(tmp_path, pkgs, capsys, monkeypatch):
    """The reviews of 778f543: an install that moves journal files may sit next to other work."""
    root = put(tmp_path / "j", {"README.md": "app\n", ".kcfactory/README.md": "# Journal\n"})
    git(root, "init", "-q")
    commit(root, "start")
    (root / "README.md").write_text("other work, not committed\n")

    def failing(*a):
        raise OSError("No space left on device")
    monkeypatch.setattr(upgrade, "write", failing)
    assert run(root, pkgs[1]) == 2
    err = capsys.readouterr().err
    assert "git reset -q -- .kcfactory" in err and "git checkout -- .kcfactory" in err
    assert "git checkout -- .`" not in err and "git reset -q`" not in err


@pytest.mark.parametrize("ci, moved", [
    ("include:\n  - local: factory/ci.gitlab.yml\n", "include:\n  - local: .kcfactory/ci.gitlab.yml\n"),
    ("include: { local: factory/ci.gitlab.yml }\n", "include: { local: .kcfactory/ci.gitlab.yml }\n"),  # configure's form
    ('include:\n  - local: "/factory/ci.gitlab.yml"\n', 'include:\n  - local: "/.kcfactory/ci.gitlab.yml"\n'),
    ("include: factory/ci.gitlab.yml\n", "include: .kcfactory/ci.gitlab.yml\n"),
    ("include:\n  - factory/ci.gitlab.yml\n  - local: .gitlab/other.yml\n",
     "include:\n  - .kcfactory/ci.gitlab.yml\n  - local: .gitlab/other.yml\n"),
    # The gpt-5.6-sol review of 823df8e: a column-zero comment between the entries ended the block.
    ("include:\n  - local: .gitlab/other.yml\n# the factory's gate\n  - local: factory/ci.gitlab.yml\n",
     "include:\n  - local: .gitlab/other.yml\n# the factory's gate\n  - local: .kcfactory/ci.gitlab.yml\n"),
])
def test_every_gitlab_include_form_is_a_legacy_sign_and_is_rewritten(tmp_path, pkgs, capsys, ci, moved):
    """The gpt-5.6-sol review of 7030c01: configure writes `include: { local: ... }`."""
    root = legacy(tmp_path, pkgs[0], record=False, files={".gitlab-ci.yml": ci})
    git(root, "rm", "-q", "--cached", "factory/factory-merger.py")  # the include is the only sign
    (root / "factory/factory-merger.py").unlink()
    commit(root, "no merger")
    assert run(root, pkgs[1], "--base", str(pkgs[0])) == 0
    assert "factory/ci.gitlab.yml" in capsys.readouterr().out.split("upgrade: ", 1)[1].split("\n")[0]
    assert (root / ".gitlab-ci.yml").read_text() == moved


def test_a_comment_line_keeps_the_include_block_and_a_job_after_it_ends_it():
    data = b"include:\n  - local: a.yml\n# note\n\n  - local: factory/ci.gitlab.yml\njob:\n  script: factory/ci.gitlab.yml\n"
    found = [data[s:e] for s, e in upgrade._include_spans(data)]
    assert b"  - local: factory/ci.gitlab.yml" in found and b"  script: factory/ci.gitlab.yml" not in found
    assert b"# note" not in found


def test_an_include_of_another_file_is_no_sign():
    assert not upgrade._include("factory").search(b"include:\n  - local: factory/ci.gitlab.yml.bak\n")
    assert not upgrade._include("factory").search(b"include:\n  - local: myfactory/ci.gitlab.yml\n")


def test_crlf_files_are_rewritten_too():
    """The gpt-5.6-sol review of b062f8b: a CRLF .gitlab-ci.yml kept the old include."""
    assert upgrade.rewrite_ci(b"include:\r\n  - local: factory/ci.gitlab.yml\r\n", "factory") == \
        b"include:\r\n  - local: .kcfactory/ci.gitlab.yml\r\n"
    assert upgrade._include("factory").search(b"include: { local: factory/ci.gitlab.yml }\r\n")
    out, missed = upgrade.rewrite_rules(b"gate_paths:\r\n  - factory.yml\r\n  - factory/**\r\nx: 1\r\n", "factory")
    assert missed == [] and out == b'gate_paths:\r\n  - factory.yml\r\n  - factory/**\r\n  - ".kcfactory/**"\r\nx: 1\r\n'
    out, missed = upgrade.rewrite_rules(b'gate_paths: [factory.yml, "factory/**"]\r\n', "factory")
    assert missed == [] and out == b'gate_paths: [factory.yml, "factory/**", ".kcfactory/**"]\r\n'
    out, missed = upgrade.rewrite_rules(b'gate_paths:\r\n  - factory/**\r\n  - ".kcfactory/**"\r\n', "factory")
    assert missed == [] and out.count(b".kcfactory/**") == 1


@pytest.mark.parametrize("where", ["carrier", "home"])
def test_747_a_release_copy_whose_sums_were_rewritten_is_refused(repo, pkgs, tmp_path, monkeypatch, capsys, where):
    """#747: in walk 3 the agent fixed a review finding in the home's release copy and rewrote
    three lines of its SHA256SUMS, so the copy passed its own check. The other copy of the same
    release on this machine (carrier's bundle folder, or a registered home's package) refuses it."""
    home = tmp_path / "user"
    monkeypatch.setenv("HOME", str(home))
    other = home / ".carrier" / "bundles" / "v2" / f"kirocrew-factory-{'2' * 12}"
    if where == "home":
        fhome = tmp_path / "factory-home"
        other = fhome / "apps" / "issue-radar-ee" / "data" / "package"
        (home / ".issue-radar-ee").mkdir(parents=True)
        (home / ".issue-radar-ee" / "factories").write_text(f"{fhome} 5490\n")
    shutil.copytree(pkgs[1], other)
    assert run(repo, pkgs[1], "--dry-run") == 0          # the same release on both sides: no refusal
    capsys.readouterr()
    (pkgs[1] / "factory" / "tier.py").write_text("tier v2, fixed in the release copy\n")
    sums(pkgs[1])                                         # the SHA256SUMS rewritten to match
    assert run(repo, pkgs[1], "--dry-run") == 2
    err = capsys.readouterr().err
    assert f"{pkgs[1]} and {other} are copies of the same release v2" in err, err
    assert "their SHA256SUMS differ in factory/tier.py: one of them was changed" in err and "was changed: its" not in err
    assert "Never edit a release copy" in err and ".kcfactory/" in err
    assert "carrier install --home" not in err   # #799: a reinstall writes the same copy again


def test_747_a_copy_of_another_commit_is_not_compared(repo, pkgs, tmp_path, monkeypatch):
    """A carrier bundle folder of the same tag but another commit is not the same release."""
    home = tmp_path / "user"
    monkeypatch.setenv("HOME", str(home))
    other = home / ".carrier" / "bundles" / "v2" / f"kirocrew-factory-{'2' * 12}"
    shutil.copytree(pkgs[1], other)
    (other / "COMMIT").write_text("3" * 40 + "\n")
    (other / "factory" / "tier.py").write_text("another build\n")
    sums(other)
    assert upgrade.release_copies("2" * 40, "v2") == []
    assert run(repo, pkgs[1], "--dry-run") == 0


def test_747_a_stand_build_of_the_same_commit_is_not_compared(repo, pkgs, tmp_path, monkeypatch):
    """A stand build and the release of one commit differ in TAG, so in SHA256SUMS: a registered
    home that still keeps the stand build does not refuse the untouched release (round 1 of !774)."""
    home = tmp_path / "user"
    monkeypatch.setenv("HOME", str(home))
    fhome = tmp_path / "factory-home"
    stand = fhome / "apps" / "issue-radar-ee" / "data" / "package"
    (home / ".issue-radar-ee").mkdir(parents=True)
    (home / ".issue-radar-ee" / "factories").write_text(f"{fhome} 5490\n")
    shutil.copytree(pkgs[1], stand)
    (stand / "TAG").write_text("v2-stand.1\n")
    sums(stand)
    assert (stand / "SHA256SUMS").read_bytes() != (pkgs[1] / "SHA256SUMS").read_bytes()
    assert upgrade.release_copies("2" * 40, "v2") == []
    assert run(repo, pkgs[1], "--dry-run") == 0


def test_747_an_undecodable_copy_is_skipped_not_a_traceback(repo, pkgs, tmp_path, monkeypatch):
    """Round 2 of !774: a copy whose TAG (or the homes list) is not UTF-8 is not compared, and
    the upgrade goes on instead of ending in a traceback."""
    home = tmp_path / "user"
    monkeypatch.setenv("HOME", str(home))
    other = home / ".carrier" / "bundles" / "v2" / f"kirocrew-factory-{'2' * 12}"
    shutil.copytree(pkgs[1], other)
    (other / "TAG").write_bytes(b"\xff\xfe\n")
    (home / ".issue-radar-ee").mkdir(parents=True)
    (home / ".issue-radar-ee" / "factories").write_bytes(b"\xff not utf-8\n")
    assert upgrade.release_copies("2" * 40, "v2") == []
    assert run(repo, pkgs[1], "--dry-run") == 0


def _installer_copy(bundle, dest):
    """The factory home's package as the installer writes it: the Python of `fy_package_sync` in
    `apps/issue-radar-ee/install.sh`, run as `install.sh factory` runs it (mode `copy`)."""
    script = open(os.path.join(ROOT, "apps", "issue-radar-ee", "install.sh"), encoding="utf-8").read()
    body = script.split("fy_package_sync() {\n", 1)[1]
    code = body.split("<<'EOF'\n", 1)[1].split("\nEOF\n", 1)[0]
    done = subprocess.run([sys.executable, "-I", "-", "copy", str(bundle), str(dest)], input=code,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return dest


def test_799_the_home_copy_the_installer_writes_passes_and_a_changed_one_is_refused(repo, pkgs, tmp_path,
                                                                                     monkeypatch, capsys):
    """#799: carrier keeps the bundle, whose SHA256SUMS lists the EE zip under ee/; the installer
    copies it into the home without that zip and writes the home's SHA256SUMS without its line.
    The check of #747 then refused every carrier install's home copy (page 03 Step 10)."""
    home = tmp_path / "user"
    monkeypatch.setenv("HOME", str(home))
    bundle = home / ".carrier" / "bundles" / "v2" / f"kirocrew-factory-{'2' * 12}"
    shutil.copytree(pkgs[1], bundle)
    put(bundle, {"ee/issue-radar-ee-0.1.5+kc0.14.0.zip": b"PK\3\4 the EE zip"})
    sums(bundle)
    assert b"  ee/issue-radar-ee-0.1.5+kc0.14.0.zip\n" in (bundle / "SHA256SUMS").read_bytes()
    fhome = tmp_path / "factory-home"
    (home / ".issue-radar-ee").mkdir(parents=True)
    (home / ".issue-radar-ee" / "factories").write_text(f"{fhome} 5490\n")
    copy = _installer_copy(bundle, fhome / "apps" / "issue-radar-ee" / "data" / "package")
    assert not (copy / "ee").exists() and b"ee/" not in (copy / "SHA256SUMS").read_bytes()
    assert run(repo, copy) == 0                          # the upgrade writes .kcfactory/ from the home copy
    assert (repo / ".kcfactory" / "tier.py").read_text() == "tier v2\n"
    git(repo, "reset", "-q", "--hard")                 # back to v1, so the next runs have work to do
    git(repo, "clean", "-qfd")
    capsys.readouterr()
    # A file changed in the home copy, its line rewritten to match: still refused.
    (copy / "factory" / "tier.py").write_text("tier v2, fixed in the release copy\n")
    lines = [ln for ln in (copy / "SHA256SUMS").read_text().splitlines(keepends=True) if "  factory/tier.py" not in ln]
    digest = hashlib.sha256((copy / "factory" / "tier.py").read_bytes()).hexdigest()
    (copy / "SHA256SUMS").write_text("".join(sorted(lines + [f"{digest}  factory/tier.py\n"], key=lambda x: x.split("  ", 1)[1])))
    assert run(repo, copy, "--dry-run") == 2
    err = capsys.readouterr().err
    assert f"{copy} and {bundle} are copies of the same release v2" in err, err
    assert "differ in factory/tier.py" in err and "carrier install --home" not in err
    # A file left out of the home copy with its line: refused too.
    shutil.rmtree(copy)
    _installer_copy(bundle, copy)
    (copy / "factory" / "new.py").unlink()
    (copy / "SHA256SUMS").write_text("".join(ln for ln in (copy / "SHA256SUMS").read_text().splitlines(keepends=True)
                                             if "  factory/new.py" not in ln))
    assert run(repo, copy, "--dry-run") == 2
    assert "differ in factory/new.py" in capsys.readouterr().err
    # A file added to the home copy with its line: refused, and the added file is named.
    shutil.rmtree(copy)
    _installer_copy(bundle, copy)
    put(copy, {"factory/added.py": "added in the release copy\n"})
    digest = hashlib.sha256((copy / "factory" / "added.py").read_bytes()).hexdigest()
    lines = (copy / "SHA256SUMS").read_text().splitlines(keepends=True) + [f"{digest}  factory/added.py\n"]
    (copy / "SHA256SUMS").write_text("".join(sorted(lines, key=lambda x: x.split("  ", 1)[1])))
    assert run(repo, copy, "--dry-run") == 2
    assert "differ in factory/added.py" in capsys.readouterr().err


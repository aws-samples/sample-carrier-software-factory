"""tools/build_bundle.py (installer files at a commit + the pinned EE zip + SHA256SUMS) and
tools/ee_pin.py (the EE zip and the installed app against ee.lock; a release's own EE, #262)."""

from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from harness import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_bundle  # noqa: E402
import ee_pin  # noqa: E402

COMMIT = "a" * 40
ZIP = "issue-radar-ee-0.1.0+kc0.12.0.zip"
APP_FILES = {"app.json": b'{"name": "issue-radar-ee"}\n', "backend/routes.py": b"x = 1\n", "bin/ee-config": b"#!/bin/sh\n"}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def make_ee_zip(where: Path, *, commit: str = COMMIT, files: dict[str, bytes] = APP_FILES) -> Path:
    top = ZIP[:-4]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{top}/COMMIT", commit + "\n")
        z.writestr(f"{top}/app/issue-radar-ee/MANIFEST.sha256",
                   "".join(f"{_sha(c)}  {p}\n" for p, c in sorted(files.items())))
        for p, c in files.items():
            z.writestr(f"{top}/app/issue-radar-ee/{p}", c)
    path = where / ZIP
    path.write_bytes(buf.getvalue())
    return path


def lock_text(zip_path: Path, *, commit: str = COMMIT) -> str:
    return f"# pin\nzip={ZIP}\nsha256={_sha(zip_path.read_bytes())}\ncommit={commit}\nkirocrew=0.12.0\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def note(release: str, previous: str = "v0.0.9") -> str:
    """The note for the agent (#169), as UPGRADE-NOTE.md of the installer's tree."""
    return (f"# Upgrade note: {release}\n\nPrevious release: {previous}\n\n## What changed\n\n- a change\n\n"
            "## After the upgrade\n\n- nothing else to do\n")


@pytest.fixture
def setup(tmp_path):
    ee_repo = tmp_path / "ee-src"
    (ee_repo / "docs" / "modules").mkdir(parents=True)
    git(ee_repo, "init", "-q")
    (ee_repo / "docs" / "modules" / "merger.md").write_text("# Merger\n")
    (ee_repo / "docs" / "modules" / "notes.txt").write_text("not a doc\n")
    os.symlink("merger.md", ee_repo / "docs" / "modules" / "link.md")
    git(ee_repo, "add", "-A")
    git(ee_repo, "commit", "-q", "-m", "ee")
    ee_commit = git(ee_repo, "rev-parse", "HEAD")
    (ee_repo / "docs" / "modules" / "merger.md").write_text("# local edit\n")  # never shipped
    ee = make_ee_zip(tmp_path, commit=ee_commit)
    repo = tmp_path / "installer"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "README.md").write_text("hi\n")
    (repo / "UPGRADE-NOTE.md").write_text(note("v0.1.0"))
    (repo / "tools").mkdir()
    (repo / "tools" / "run.sh").write_text("#!/bin/sh\n")
    os.chmod(repo / "tools" / "run.sh", 0o755)
    (repo / "ee.lock").write_text(lock_text(ee, commit=ee_commit))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    git(repo, "tag", "v0.1.0")
    return repo, ee, ee_repo, tmp_path / "out"


# --- ee.lock -------------------------------------------------------------------------------

def test_the_repository_lock_parses_and_the_skills_read_it():
    lock = ee_pin.load_lock()
    assert lock["zip"].startswith("issue-radar-ee-") and lock["kirocrew"] in lock["zip"]
    for f in ("setup.md", "go-live.md", "diagnose.md"):
        assert "ee.lock" in Path(ROOT, "skills", "kirocrew-factory", f).read_text(), f


@pytest.mark.parametrize("text", [
    "zip=a.zip\n",                                                       # bad name, keys missing
    f"zip={ZIP}\nsha256=xyz\ncommit={COMMIT}\nkirocrew=0.12.0\n",        # bad sha256
    f"zip={ZIP}\nzip={ZIP}\n",                                           # twice
    f"zip={ZIP}\nsha256={'0' * 64}\ncommit={COMMIT}\nkirocrew=0.12.0\nother=1\n",  # unknown key
])
def test_a_bad_lock_is_refused(text):
    with pytest.raises(ee_pin.PinError):
        ee_pin.read_lock(text)


def test_zip_check(tmp_path):
    ee = make_ee_zip(tmp_path)
    lock = ee_pin.read_lock(lock_text(ee))
    assert ee_pin.check_zip(ee, lock) == []
    assert "ee.lock pins" in ee_pin.check_zip(ee, {**lock, "sha256": "0" * 64})[0]
    assert "built from" in ee_pin.check_zip(ee, {**lock, "commit": "b" * 40})[0]
    other = tmp_path / "issue-radar-ee-0.2.0+kc0.13.0.zip"
    other.write_bytes(ee.read_bytes())
    assert "ee.lock pins" in ee_pin.check_zip(other, lock)[0]


# --- the installed app ---------------------------------------------------------------------

def install(app: Path, files: dict[str, bytes] = APP_FILES) -> None:
    for p, c in files.items():
        (app / p).parent.mkdir(parents=True, exist_ok=True)
        (app / p).write_bytes(c)


def run_pin(tmp_path, app: Path) -> tuple[int, str]:
    ee = tmp_path / ZIP
    lock = tmp_path / "ee.lock"
    lock.write_text(lock_text(ee))
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "ee_pin.py"), "installed", str(ee),
                        "--app-dir", str(app), "--lock", str(lock)], capture_output=True, text=True)
    return p.returncode, p.stdout


def test_installed_app_matches(tmp_path):
    make_ee_zip(tmp_path)
    app = tmp_path / "apps" / "issue-radar-ee"
    install(app)
    # What the core and the app write there is not the release's and does not count.
    (app / "data").mkdir()
    (app / "data" / "roles.json").write_text("{}")
    (app / "installed.json").write_text("{}")
    (app / "backend" / "__pycache__").mkdir()
    (app / "backend" / "__pycache__" / "routes.pyc").write_bytes(b"\0")
    code, out = run_pin(tmp_path, app)
    assert code == 0, out
    assert "has the pinned release's files" in out


@pytest.mark.parametrize("change, kind", [
    (lambda app: (app / "backend" / "routes.py").write_text("x = 2\n"), "changed: backend/routes.py"),
    (lambda app: (app / "backend" / "routes.py").unlink(), "missing: backend/routes.py"),
    (lambda app: (app / "backend" / "planted.py").write_text(""), "extra: backend/planted.py"),
])
def test_installed_app_differs(tmp_path, change, kind):
    make_ee_zip(tmp_path)
    app = tmp_path / "app"
    install(app)
    change(app)
    code, out = run_pin(tmp_path, app)
    assert code == 1 and kind in out, out


def test_not_installed(tmp_path):
    make_ee_zip(tmp_path)
    code, out = run_pin(tmp_path, tmp_path / "nothing")
    assert code == 1 and "not installed" in out


def test_a_zip_that_is_not_the_pin_stops_before_the_app_is_read(tmp_path):
    ee = make_ee_zip(tmp_path)
    lock = tmp_path / "ee.lock"
    lock.write_text(lock_text(ee))
    ee.write_bytes(ee.read_bytes() + b"\0")
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "ee_pin.py"), "installed", str(ee),
                        "--app-dir", str(tmp_path), "--lock", str(lock)], capture_output=True, text=True)
    assert p.returncode == 1 and "does not match ee.lock" in p.stdout


# --- the bundle ----------------------------------------------------------------------------

def test_bundle_layout_and_sums(setup):
    repo, ee, ee_repo, out = setup
    target, digest = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    sha = git(repo, "rev-parse", "HEAD")
    top = f"kirocrew-factory-{sha[:12]}"
    assert target.name == f"{top}.zip"
    assert target.stat().st_mode & 0o777 == 0o644
    with zipfile.ZipFile(target) as z:
        names = set(z.namelist())
        # EE's module docs from the pinned commit: .md only, no link, not the working copy.
        assert names == {f"{top}/{p}" for p in ("README.md", "UPGRADE-NOTE.md", "tools/run.sh", "ee.lock", "COMMIT", "TAG",
                                                  f"ee/{ZIP}", "ee-docs/merger.md", "SHA256SUMS")}
        assert z.read(f"{top}/TAG") == b"v0.1.0\n"
        assert z.read(f"{top}/ee-docs/merger.md") == b"# Merger\n"
        assert z.read(f"{top}/COMMIT").decode() == sha + "\n"
        assert z.read(f"{top}/ee/{ZIP}") == ee.read_bytes()
        sums = dict(reversed(ln.split("  ", 1)) for ln in z.read(f"{top}/SHA256SUMS").decode().splitlines())
        assert set(sums) == {n[len(top) + 1:] for n in names} - {"SHA256SUMS"}
        for rel, d in sums.items():
            assert _sha(z.read(f"{top}/{rel}")) == d, rel
        assert (z.getinfo(f"{top}/tools/run.sh").external_attr >> 16) & 0o111
        assert not (z.getinfo(f"{top}/README.md").external_attr >> 16) & 0o111
    assert (out / "SHA256SUMS").read_text() == f"{digest}  {target.name}\n"
    assert _sha(target.read_bytes()) == digest


def test_bundle_writes_the_readiness_skills_version(setup):
    """#438 item 8: a report names the skill's commit as "Judged by"; the bundle writes it into
    the skill's folder, and refuses a tree that already has the file."""
    repo, ee, ee_repo, out = setup
    (repo / "skills" / "repo-readiness").mkdir(parents=True)
    (repo / "skills" / "repo-readiness" / "SKILL.md").write_text("# skill\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--amend", "-m", "one")
    git(repo, "tag", "-f", "v0.1.0")
    sha = git(repo, "rev-parse", "HEAD")
    target, _ = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    with zipfile.ZipFile(target) as z:
        assert z.read(f"kirocrew-factory-{sha[:12]}/skills/repo-readiness/VERSION").decode() == sha + "\n"
    (repo / "skills" / "repo-readiness" / "VERSION").write_text("x\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--amend", "-m", "one")
    git(repo, "tag", "-f", "v0.1.0")
    with pytest.raises(SystemExit, match="VERSION"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)


def test_bundle_is_reproducible_and_ignores_the_working_copy(setup):
    repo, ee, ee_repo, out = setup
    first = build_bundle.build(repo, ee, ee_repo, "HEAD", out)[0].read_bytes()
    (repo / "README.md").write_text("local edit\n")
    (repo / "untracked.txt").write_text("x")
    target, _ = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert target.read_bytes() == first
    assert len((out / "SHA256SUMS").read_text().splitlines()) == 1


def test_bundle_keeps_other_lines_of_the_outer_sums(setup):
    repo, ee, ee_repo, out = setup
    out.mkdir()
    (out / "SHA256SUMS").write_text(f"{'0' * 64}  older.zip\n")
    target, digest = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert (out / "SHA256SUMS").read_text().splitlines() == [f"{digest}  {target.name}", f"{'0' * 64}  older.zip"]


def test_bundle_refuses_an_ee_zip_that_is_not_the_pin(setup):
    repo, ee, ee_repo, out = setup
    ee.write_bytes(ee.read_bytes() + b"\0")
    with pytest.raises(SystemExit, match="does not match ee.lock"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert not out.exists() or not list(out.iterdir())


def test_bundle_refuses_an_ee_checkout_without_the_pinned_commit(setup, tmp_path):
    repo, ee, _ee_repo, out = setup
    empty = tmp_path / "empty"
    empty.mkdir()
    git(empty, "init", "-q")
    with pytest.raises(SystemExit, match="has no commit"):
        build_bundle.build(repo, ee, empty, "HEAD", out)


def test_bundle_reads_the_lock_of_the_commit_it_ships(setup, tmp_path):
    repo, ee, ee_repo, out = setup
    first = git(repo, "rev-parse", "HEAD")
    other = tmp_path / "other"
    other.mkdir()
    (repo / "ee.lock").write_text(lock_text(make_ee_zip(other, commit="c" * 40), commit="c" * 40))
    git(repo, "commit", "-q", "-am", "repin")
    with pytest.raises(SystemExit, match="does not match"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert build_bundle.build(repo, ee, ee_repo, first, out)[0].name == f"kirocrew-factory-{first[:12]}.zip"


@pytest.mark.parametrize("path", ["COMMIT", "TAG", "SHA256SUMS", "ee/x.zip", "ee-docs/x.md"])
def test_bundle_refuses_a_tree_with_a_path_it_adds(setup, path):
    repo, ee, ee_repo, out = setup
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text("x")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "clash")
    with pytest.raises(SystemExit, match="already has"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)


def test_bundle_refuses_a_link_in_the_tree(setup):
    repo, ee, ee_repo, out = setup
    os.symlink("README.md", repo / "link")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "link")
    with pytest.raises(SystemExit, match="not a regular file"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)


def test_bundle_cli(setup):
    repo, ee, ee_repo, out = setup
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_bundle.py"), "--repo", str(repo),
                        "--ee-zip", str(ee), "--ee-repo", str(ee_repo), "--out", str(out)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert p.stdout.splitlines()[1].startswith("sha256 ")


def test_a_linked_folder_in_the_app_counts_as_extra(tmp_path):
    make_ee_zip(tmp_path)
    app = tmp_path / "app"
    install(app)
    (tmp_path / "elsewhere").mkdir()
    os.symlink(tmp_path / "elsewhere", app / "backend" / "linked")
    code, out = run_pin(tmp_path, app)
    assert code == 1 and "extra: backend/linked" in out, out


def test_bundle_refuses_an_ee_lock_older_than_the_ee_it_carries(tmp_path):
    # #13: EE's source lives in this repository; a bundle built from a commit whose
    # apps/issue-radar-ee/ changed after ee.lock's commit would ship an older EE.
    repo = tmp_path / "mono"
    (repo / "apps" / "issue-radar-ee" / "docs" / "modules").mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / "apps" / "issue-radar-ee" / "docs" / "modules" / "merger.md").write_text("# Merger\n")
    (repo / "README.md").write_text("hi\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ee")
    pinned = git(repo, "rev-parse", "HEAD")
    ee = make_ee_zip(tmp_path, commit=pinned)
    (repo / "ee.lock").write_text(lock_text(ee, commit=pinned))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pin")
    out = tmp_path / "out"
    # The pin's own EE, and a later commit that does not touch EE: built.
    build_bundle.check_pin_is_current(repo, git(repo, "rev-parse", "HEAD"), pinned)
    (repo / "README.md").write_text("hi again\n")
    git(repo, "commit", "-qam", "docs")
    build_bundle.check_pin_is_current(repo, git(repo, "rev-parse", "HEAD"), pinned)
    # A change to EE after the pin: refused, and nothing is written.
    (repo / "apps" / "issue-radar-ee" / "app.py").write_text("x = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ee change")
    with pytest.raises(SystemExit, match=r"1 commit\(s\) after it change apps/issue-radar-ee/"):
        build_bundle.build(repo, ee, repo, "HEAD", out)
    assert not out.exists()


def test_a_pin_from_another_repository_is_not_compared(setup):
    repo, ee, ee_repo, out = setup
    # The installer repo has no apps/issue-radar-ee/: built as before.
    target, _ = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert target.exists()
    # It has the folder, but not the pinned EE commit (EE built in another repository):
    # the ancestor check skips the comparison, and the bundle is built.
    (repo / "apps" / "issue-radar-ee").mkdir(parents=True)
    (repo / "apps" / "issue-radar-ee" / "app.py").write_text("x = 1\n")
    (repo / "UPGRADE-NOTE.md").write_text(note("v0.1.1", "v0.1.0"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ee source here too")
    git(repo, "tag", "v0.1.1")
    target, _ = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert target.exists()


def test_a_pin_on_ee_inside_this_repository_reads_its_docs_there(tmp_path):
    # #177: EE lives in apps/issue-radar-ee/ of this repository, and so do its module docs
    # and permissions.json. A pin on such a commit builds, with ee-docs/ from that folder.
    repo = tmp_path / "mono"
    docs = repo / "apps" / "issue-radar-ee" / "docs" / "modules"
    docs.mkdir(parents=True)
    git(repo, "init", "-q")
    (docs / "merger.md").write_text("# Merger, in the app\n")
    (docs / "permissions.json").write_text('{"roles": {}}\n')
    (repo / "ee-permissions.json").write_text('{"roles": {}}\n')
    (repo / "README.md").write_text("hi\n")
    (repo / "UPGRADE-NOTE.md").write_text(note("v0.1.0"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ee")
    pinned = git(repo, "rev-parse", "HEAD")
    ee = make_ee_zip(tmp_path, commit=pinned)
    (repo / "ee.lock").write_text(lock_text(ee, commit=pinned))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pin")
    git(repo, "tag", "v0.1.0")  # #74: a bundle is built from a tagged commit only
    target, _ = build_bundle.build(repo, ee, repo, "HEAD", tmp_path / "out")
    top = target.name[:-4]
    with zipfile.ZipFile(target) as z:
        names = set(z.namelist())
        assert f"{top}/ee-docs/merger.md" in names
        assert z.read(f"{top}/ee-docs/merger.md") == b"# Merger, in the app\n"
        assert not any(n.startswith(f"{top}/apps/") for n in names)  # EE ships as its zip only
    # Its permission table is compared too: a copy that differs is refused.
    (repo / "ee-permissions.json").write_text('{"roles": {"x": 1}}\n')
    git(repo, "commit", "-qam", "drift")
    git(repo, "tag", "v0.1.1")
    with pytest.raises(SystemExit, match=r"apps/issue-radar-ee/docs/modules/permissions.json"):
        build_bundle.build(repo, ee, repo, "HEAD", tmp_path / "out2")


def test_a_pin_without_either_docs_folder_is_refused(setup, tmp_path):
    repo, ee, ee_repo, out = setup
    git(ee_repo, "rm", "-rqf", "docs")  # -f: the fixture left a local edit there
    git(ee_repo, "commit", "-q", "-m", "no docs")
    bare = git(ee_repo, "rev-parse", "HEAD")
    (tmp_path / "z").mkdir()
    ee2 = make_ee_zip(tmp_path / "z", commit=bare)
    (repo / "ee.lock").write_text(lock_text(ee2, commit=bare))
    git(repo, "commit", "-qam", "pin bare")
    with pytest.raises(SystemExit, match=r"no apps/issue-radar-ee/docs/modules or docs/modules"):
        build_bundle.build(repo, ee2, ee_repo, "HEAD", out)


def test_bundle_refuses_an_untagged_commit(setup):
    """#74: tools/upgrade.py installs from a release or a stand build only, and reads its TAG."""
    repo, ee, ee_repo, out = setup
    (repo / "README.md").write_text("after the tag\n")
    git(repo, "commit", "-q", "-am", "untagged")
    with pytest.raises(SystemExit, match="has no tag"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert not out.exists() or not list(out.glob("*.zip"))


def test_a_release_tag_wins_over_a_stand_tag(setup):
    repo, ee, ee_repo, out = setup
    git(repo, "tag", "stand-2026-11-20")
    assert build_bundle.release_tag(repo, git(repo, "rev-parse", "HEAD")) == "v0.1.0"
    git(repo, "tag", "-d", "v0.1.0")
    assert build_bundle.release_tag(repo, git(repo, "rev-parse", "HEAD")) == "stand-2026-11-20"


def test_a_tag_the_upgrade_cannot_read_is_not_used(setup):
    """The gpt-5.6-sol review of !218: git allows `@` in a tag, tools/upgrade.py's TAG grammar does
    not, so such a tag is never written into TAG (one grammar: upgrade.TAG_RE)."""
    repo, ee, ee_repo, out = setup
    sha = git(repo, "rev-parse", "HEAD")
    git(repo, "tag", "-d", "v0.1.0")
    git(repo, "tag", "rel@1")
    with pytest.raises(SystemExit, match="not names tools/upgrade.py reads"):
        build_bundle.release_tag(repo, sha)
    git(repo, "tag", "v0.1.0")
    assert build_bundle.release_tag(repo, sha) == "v0.1.0"
    import upgrade
    assert upgrade.TAG_RE.match(build_bundle.release_tag(repo, sha))


# --- the note for the agent (#169) ------------------------------------------------------------

def _commit_note(repo: Path, text: str | None, tag: str) -> None:
    if text is None:
        git(repo, "rm", "-q", "UPGRADE-NOTE.md")
    else:
        (repo / "UPGRADE-NOTE.md").write_text(text)
        git(repo, "add", "UPGRADE-NOTE.md")
    git(repo, "commit", "-q", "-m", "note")
    git(repo, "tag", tag)


def test_a_release_without_the_note_for_the_agent_is_refused(setup):
    repo, ee, ee_repo, out = setup
    _commit_note(repo, None, "v0.2.0")
    with pytest.raises(SystemExit, match="the tree has no UPGRADE-NOTE.md"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    assert not out.exists() or not list(out.glob("*.zip"))


@pytest.mark.parametrize("text, why", [
    ("Upgrade note v0.2.0\n\nPrevious release: v0.1.0\n\n## What changed\n\nx\n\n## After the upgrade\n\ny\n",
     "its first line is not"),
    ("# Upgrade note: v0.2.0\n\n## What changed\n\nx\n\n## After the upgrade\n\ny\n", "no line `Previous release"),
    ("# Upgrade note: v0.2.0\n\nPrevious release: v0.1.0\n\n## What changed\n\nx\n", "no section `## After the upgrade`"),
    ("# Upgrade note: v0.2.0\n\nPrevious release: v0.1.0\n\n## What changed\n\n\n## After the upgrade\n\ny\n",
     "section `## What changed` is empty"),
])
def test_a_note_without_its_parts_is_refused(setup, text, why):
    repo, ee, ee_repo, out = setup
    _commit_note(repo, text, "v0.2.0")
    with pytest.raises(SystemExit, match=re.escape(why)):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)


def test_a_release_whose_note_names_another_release_is_refused(setup):
    repo, ee, ee_repo, out = setup
    git(repo, "commit", "-q", "--allow-empty", "-m", "next")
    git(repo, "tag", "v0.2.0")  # the note still names v0.1.0
    with pytest.raises(SystemExit, match="names the release v0.1.0, and this build is the release v0.2.0"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    _commit_note(repo, note("v0.2.1", "v0.1.0"), "v0.2.1")
    target, _ = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    with zipfile.ZipFile(target) as z:
        top = target.name[:-4]
        assert z.read(f"{top}/UPGRADE-NOTE.md").startswith(b"# Upgrade note: v0.2.1\n")
        assert "  UPGRADE-NOTE.md\n" in z.read(f"{top}/SHA256SUMS").decode()


def test_a_stand_build_ships_the_note_of_the_release_it_builds_towards(setup):
    repo, ee, ee_repo, out = setup
    git(repo, "commit", "-q", "--allow-empty", "-m", "stand")
    git(repo, "tag", "stand-b-new")
    assert build_bundle.build(repo, ee, ee_repo, "HEAD", out)[0].is_file()
    _commit_note(repo, None, "stand-b-newer")
    with pytest.raises(SystemExit, match="the tree has no UPGRADE-NOTE.md"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)


def test_this_repositorys_note_is_one_the_build_takes():
    """The note at this commit passes the check for the release it names, or for any release tag
    when it says `next` (the release button numbers it, tools/release.py)."""
    with open(os.path.join(ROOT, "UPGRADE-NOTE.md"), "rb") as fh:
        content = fh.read()
    release = content.decode().splitlines()[0].removeprefix("# Upgrade note: ").strip()
    build_bundle.check_upgrade_note([("UPGRADE-NOTE.md", content, False)],
                                    "v0.2.0" if release == build_bundle.NEXT else release)
    build_bundle.check_upgrade_note([("UPGRADE-NOTE.md", content, False)], "stand-ci-x")


# --- a release builds the EE of its own commit (#262, decision D9 of the release design) -----

CORE_LINE = next(line for line in Path(ROOT, "apps/issue-radar-ee/install.sh").read_text().splitlines()
                 if line.startswith("CORE_OWNED = {"))


@pytest.fixture
def mono(tmp_path):
    """A repository like this one: EE's source in apps/issue-radar-ee/, ee.lock pinning an older
    commit of it, and a later commit that changes EE: the pin is behind, and the commit is tagged."""
    repo = tmp_path / "mono"
    docs = repo / "apps" / "issue-radar-ee" / "docs" / "modules"
    docs.mkdir(parents=True)
    git(repo, "init", "-q")
    (docs / "merger.md").write_text("# Merger\n")
    (docs / "permissions.json").write_text('{"roles": {}}\n')
    (repo / "apps" / "issue-radar-ee" / "install.sh").write_text(f"#!/bin/bash\n{CORE_LINE}\n")
    (repo / "ee-permissions.json").write_text('{"roles": {}}\n')
    (repo / "README.md").write_text("hi\n")
    (repo / "UPGRADE-NOTE.md").write_text(note("v0.1.0"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ee")
    pinned = git(repo, "rev-parse", "HEAD")
    (tmp_path / "pinned").mkdir()
    old = make_ee_zip(tmp_path / "pinned", commit=pinned)
    (repo / "ee.lock").write_text("# The pin; this comment stays.\n" + lock_text(old, commit=pinned).split("\n", 1)[1])
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pin")
    (repo / "apps" / "issue-radar-ee" / "app.py").write_text("x = 2\n")
    (docs / "merger.md").write_text("# Merger, newer\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ee change after the pin")
    git(repo, "tag", "v0.1.0")
    head = git(repo, "rev-parse", "HEAD")
    (tmp_path / "own").mkdir()
    own = make_ee_zip(tmp_path / "own", commit=head)
    return {"repo": repo, "head": head, "pinned": pinned, "old": old, "own": own, "out": tmp_path / "out"}


def _bundle_lock(target: Path) -> str:
    with zipfile.ZipFile(target) as z:
        return z.read(f"{target.name[:-4]}/ee.lock").decode()


def test_a_release_with_the_pin_behind_builds_with_the_ee_of_its_own_commit(mono):
    m = mono
    # Without --own-ee the pin that is behind refuses, as before (#13).
    with pytest.raises(SystemExit, match=r"commit\(s\) after it change apps/issue-radar-ee/"):
        build_bundle.build(m["repo"], m["old"], m["repo"], "HEAD", m["out"])
    target, _ = build_bundle.build(m["repo"], m["own"], m["repo"], "HEAD", m["out"], own_ee=True)
    lock = _bundle_lock(target)
    assert ee_pin.read_lock(lock) == {"zip": ZIP, "sha256": _sha(m["own"].read_bytes()), "commit": m["head"],
                                      "kirocrew": "0.12.0"}
    assert lock.startswith("# The pin; this comment stays.\n")   # only the four lines change
    top = target.name[:-4]
    with zipfile.ZipFile(target) as z:
        assert z.read(f"{top}/ee/{ZIP}") == m["own"].read_bytes()
        assert z.read(f"{top}/ee-docs/merger.md") == b"# Merger, newer\n"   # the docs of its own EE
        sums = z.read(f"{top}/SHA256SUMS").decode()
    assert f"{hashlib.sha256(lock.encode()).hexdigest()}  ee.lock" in sums
    # The repository's own ee.lock is not touched: nothing is committed.
    assert git(m["repo"], "show", "HEAD:ee.lock") == (m["repo"] / "ee.lock").read_text().rstrip("\n")
    assert ee_pin.read_lock((m["repo"] / "ee.lock").read_text())["commit"] == m["pinned"]


def test_own_ee_is_reproducible(mono):
    m = mono
    a, da = build_bundle.build(m["repo"], m["own"], m["repo"], "HEAD", m["out"], own_ee=True)
    first = a.read_bytes()
    b, db = build_bundle.build(m["repo"], m["own"], m["repo"], "HEAD", m["out"], own_ee=True)
    assert da == db and b.read_bytes() == first


def test_own_ee_refuses_a_zip_of_another_commit(mono):
    m = mono
    with pytest.raises(SystemExit, match=r"built from .*, not from the commit"):
        build_bundle.build(m["repo"], m["old"], m["repo"], "HEAD", m["out"], own_ee=True)
    assert not m["out"].exists()


def test_own_ee_refuses_a_commit_without_ee_source(setup):
    repo, ee, ee_repo, out = setup
    with pytest.raises(SystemExit, match=r"no apps/issue-radar-ee/ at"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out, own_ee=True)


def test_own_ee_leaves_a_changed_core_owned_list_to_a_person(mono):
    m = mono
    install = m["repo"] / "apps" / "issue-radar-ee" / "install.sh"
    install.write_text(install.read_text().replace('"data", ', '"data", "logs", '))
    git(m["repo"], "commit", "-qam", "core owned changes")
    git(m["repo"], "tag", "v0.1.1")
    (m["out"].parent / "own2").mkdir()
    own = make_ee_zip(m["out"].parent / "own2", commit=git(m["repo"], "rev-parse", "HEAD"))
    with pytest.raises(SystemExit, match=r"CORE_OWNED"):
        build_bundle.build(m["repo"], own, m["repo"], "HEAD", m["out"], own_ee=True)


def test_own_ee_compares_the_permission_table_with_its_own_commit(mono):
    m = mono
    (m["repo"] / "apps" / "issue-radar-ee" / "docs" / "modules" / "permissions.json").write_text('{"roles": {"x": 1}}\n')
    git(m["repo"], "commit", "-qam", "new right")
    git(m["repo"], "tag", "v0.1.1")
    (m["out"].parent / "own2").mkdir()
    own = make_ee_zip(m["out"].parent / "own2", commit=git(m["repo"], "rev-parse", "HEAD"))
    with pytest.raises(SystemExit, match=r"ee-permissions.json is not apps/issue-radar-ee/docs/modules/permissions.json"):
        build_bundle.build(m["repo"], own, m["repo"], "HEAD", m["out"], own_ee=True)


def test_own_ee_from_the_command_line(mono):
    m = mono
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_bundle.py"), "--ee-zip", str(m["own"]),
                        "--ee-repo", str(m["repo"]), "--repo", str(m["repo"]), "--out", str(m["out"]), "--own-ee"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    target = Path(r.stdout.splitlines()[0])
    assert ee_pin.read_lock(_bundle_lock(target))["commit"] == m["head"]


def test_the_pin_move_commands_are_gone():
    """Decision D9 replaces them (#262): a release never waits for a pin."""
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "ee_pin.py"), "prepare", "--head", "a" * 40],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 2 and "invalid choice" in r.stderr
    assert not hasattr(ee_pin, "prepare") and not hasattr(ee_pin, "merge_request")
    assert "FACTORY_PIN_TOKEN" not in Path(ROOT, "tools", "ee_pin.py").read_text()


def test_the_bundle_carries_the_guide_and_its_pictures_but_not_the_runs(setup):
    """#267: a page, its pictures and the front page ship, and README.md links to the front page;
    a trial's run pictures and the walk reports stay in the repository."""
    repo, ee, ee_repo, out = setup
    (repo / "docs" / "guide" / "03-new-project").mkdir(parents=True)
    (repo / "docs" / "guide" / "README.md").write_text("# The guide\n\n1. [Install](03-new-project/)\n")
    (repo / "docs" / "guide" / "03-new-project" / "README.md").write_text("# Install\n")
    (repo / "docs" / "guide" / "03-new-project" / "start-chat.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (repo / "docs" / "runs" / "run-7-shots-gitlab").mkdir(parents=True)
    (repo / "docs" / "runs" / "run-7-shots-gitlab" / "01-start-chat.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (repo / "docs" / "runs" / "guide-walks").mkdir()
    (repo / "docs" / "runs" / "guide-walks" / "03-new-project.md").write_text("Page: x\n")
    (repo / "docs" / "runs" / "run-7.md").write_text("# A trial's report\n")
    (repo / "README.md").write_text("# Kiro Crew Factory\n\nThe guide: [docs/guide/README.md](docs/guide/README.md).\n")
    (repo / "UPGRADE-NOTE.md").write_text(note("v0.2.0", "v0.1.0"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "guide")
    git(repo, "tag", "v0.2.0")
    target, _ = build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    top = target.name[:-4]
    with zipfile.ZipFile(target) as z:
        names = set(z.namelist())
        for kept in ("docs/guide/README.md", "docs/guide/03-new-project/README.md",
                     "docs/guide/03-new-project/start-chat.png", "docs/runs/run-7.md"):
            assert f"{top}/{kept}" in names, kept
        assert not any(n.startswith((f"{top}/docs/runs/run-7-shots-gitlab/", f"{top}/docs/runs/guide-walks/"))
                       for n in names)
        assert "(docs/guide/README.md)" in z.read(f"{top}/README.md").decode()


@pytest.mark.repo_wide
def test_the_carrier_package_tests_pass(tmp_path: Path) -> None:
    """#396: the package carrier-cli (`carrier/`, step 1 of docs/designs/carrier-by-uv.md) keeps
    its own tests in `carrier/tests`; the `test` job runs `tests/` only, so they run here, with
    this interpreter and the package's `src` on the path (it needs the standard library only)."""
    env = {**os.environ, "PYTHONPATH": str(Path(ROOT) / "carrier" / "src")}
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", str(tmp_path / "t"),
         str(Path(ROOT) / "carrier" / "tests")],
        # 900 s: each step of the design adds its git-heavy cases (111 after step 7, #402; 5.5 min on
        # a Mac whose git starts slowly), and a time-out here reads as a failure of the package.
        capture_output=True, text=True, env=env, cwd=Path(ROOT) / "carrier", timeout=900)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]


@pytest.mark.repo_wide
def test_a_build_of_carrier_leaves_nothing_git_sees() -> None:
    """#473: the wheel carrier's tests build leaves `carrier/build/` and an `*.egg-info/` folder;
    both are ignored, so the working copy is clean after the checks (readiness F6)."""
    paths = ["carrier/build/x", "carrier/src/carrier_cli.egg-info/PKG-INFO"]
    r = subprocess.run(["git", "-C", ROOT, "check-ignore", "--no-index", *paths],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.split() == paths, r.stdout + r.stderr


# ---------------------------------------------------------------- uv.lock of the two packages (#625)
# apps/issue-radar-ee and carrier each commit a uv.lock, so a dependency scanner sees the exact
# versions. The lock must say what pyproject.toml says: what `uv lock --check` compares, read here
# from the two files with no network (the test job has no uv). Out of date: run `uv lock` in that
# folder and commit the lock.

import tomllib  # noqa: E402

from packaging.requirements import Requirement  # noqa: E402
from packaging.specifiers import SpecifierSet  # noqa: E402
from packaging.utils import canonicalize_name  # noqa: E402

_LOCKED = ("apps/issue-radar-ee", "carrier")


def _req_key(name, extras=(), specifier="", marker=""):
    spec = ",".join(sorted(str(s) for s in SpecifierSet(str(specifier or ""))))
    return (canonicalize_name(name), tuple(sorted(extras or ())), spec, str(marker or ""))


def _declared(pyproject: dict) -> tuple[set, set, dict]:
    """(requires-dist, provides-extras, dependency groups) of a pyproject, as uv's lock writes them."""
    proj = pyproject["project"]
    reqs = set()
    for r in proj.get("dependencies", []):
        q = Requirement(r)
        reqs.add(_req_key(q.name, q.extras, q.specifier, q.marker or ""))
    for extra, items in (proj.get("optional-dependencies") or {}).items():
        for r in items:
            q = Requirement(r)
            reqs.add(_req_key(q.name, q.extras, q.specifier, f"extra == '{extra}'"))
    groups = {g: {_req_key(Requirement(r).name, Requirement(r).extras, Requirement(r).specifier,
                           Requirement(r).marker or "") for r in items}
              for g, items in (pyproject.get("dependency-groups") or {}).items()}
    return reqs, set(proj.get("optional-dependencies") or {}), groups


def _locked(lock: dict, name: str) -> tuple[dict, set, set, dict]:
    root = next(p for p in lock["package"] if canonicalize_name(p["name"]) == canonicalize_name(name))
    meta = root.get("metadata") or {}
    reqs = {_req_key(r["name"], r.get("extras"), r.get("specifier", ""), r.get("marker", ""))
            for r in meta.get("requires-dist", [])}
    groups = {g: {_req_key(r["name"], r.get("extras"), r.get("specifier", ""), r.get("marker", "")) for r in items}
              for g, items in (meta.get("requires-dev") or {}).items()}
    return root, reqs, set(meta.get("provides-extras") or []), groups


@pytest.mark.parametrize("folder", _LOCKED)
def test_the_uv_lock_says_what_pyproject_says(folder):
    root_dir = Path(__file__).resolve().parent.parent / folder
    assert (root_dir / "uv.lock").is_file(), f"{folder}/uv.lock is missing: run `uv lock` there"
    py = tomllib.loads((root_dir / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((root_dir / "uv.lock").read_text(encoding="utf-8"))
    fix = f"{folder}/uv.lock is out of date with its pyproject.toml: run `uv lock` in {folder} and commit it"
    assert lock.get("requires-python") == py["project"].get("requires-python"), fix
    root, reqs, extras, groups = _locked(lock, py["project"]["name"])
    want_reqs, want_extras, want_groups = _declared(py)
    assert (reqs, extras, groups) == (want_reqs, want_extras, want_groups), fix
    if "version" in py["project"]:
        assert root.get("version") == py["project"]["version"], fix
    for p in lock["package"]:
        if p is not root:
            assert (p.get("source") or {}).get("registry") == "https://pypi.org/simple", \
                f"{folder}/uv.lock: {p['name']} is not from the public index"


# ---------------------------------------------------------------- third-party notices (#624)
# Every npm package in a committed built UI is in THIRD-PARTY-LICENSES.md. Each UI build writes
# dist/THIRD-PARTY-NOTICES.txt (thirdPartyNotices in the two vite configs); ee-ui-dist keeps the
# Issue Radar EE file equal to a rebuild from the Kiro Crew release's lockfile, and Factory Costs
# has its own package-lock.json here.

import json  # noqa: E402

_TP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TP_LICENCES = os.path.join(_TP_ROOT, "THIRD-PARTY-LICENSES.md")
_TP_SEP = "\n" + "-" * 72 + "\n\n"
_TP_UIS = {
    "ee": ("apps/issue-radar-ee/app/issue-radar-ee/ui/dist/THIRD-PARTY-NOTICES.txt",
           "## npm packages in the built UI of `apps/issue-radar-ee`"),
    "costs": ("apps/factory-costs/ui/dist/THIRD-PARTY-NOTICES.txt",
              "## npm packages of `apps/factory-costs/ui`"),
}


def _tp_notices(rel: str) -> list[tuple[str, str, str]]:
    """(name, version, licence text) of every package a built UI's notices file names."""
    text = open(os.path.join(_TP_ROOT, rel), encoding="utf-8").read()
    if text.startswith("No third-party npm package is bundled here."):
        return []
    out = []
    for block in text.split(_TP_SEP):
        head, _, body = block.partition("\n")
        name, version, _licence = head.split(" ", 2)
        out.append((name, version, body.strip()))
    return out


def _tp_table(heading: str) -> dict[tuple[str, str], str]:
    """(name, version) -> the use column (or the licence) of one section's package rows."""
    md = open(_TP_LICENCES, encoding="utf-8").read()
    sec = md[md.index(heading):]
    sec = sec[:sec.find("\n## ", 1)] if "\n## " in sec[1:] else sec
    rows = re.findall(r"(?m)^\| `([^`]+)` \| ([^ |]+) \| (.+) \|$", sec)
    return {(n, v): rest for n, v, rest in rows}


def test_every_package_in_a_built_ui_is_listed_at_its_version():
    for key, (rel, heading) in _TP_UIS.items():
        listed = _tp_table(heading)
        missing = [f"{n} {v}" for n, v, _t in _tp_notices(rel) if (n, v) not in listed]
        assert not missing, f"{rel}: not in {heading} of THIRD-PARTY-LICENSES.md: {', '.join(missing)}"


def test_the_ee_table_names_exactly_the_bundled_packages():
    rel, heading = _TP_UIS["ee"]
    bundled = {(n, v) for n, v, _t in _tp_notices(rel)}
    assert bundled, "the EE built UI bundles npm packages: its notices file cannot be empty"
    extra = sorted(f"{n} {v}" for n, v in set(_tp_table(heading)) - bundled)
    assert not extra, f"listed but not in the built EE UI: {', '.join(extra)}"


def test_every_bundled_package_carries_its_licence_text():
    for rel, _heading in _TP_UIS.values():
        for name, version, text in _tp_notices(rel):
            assert text and "(the package has no licence file)" not in text, f"{rel}: {name} {version} has no licence text"
            assert re.search(r"(?i)licen[cs]e|copyright|permission", text), f"{rel}: {name} {version}: not a licence text"


def test_the_factory_costs_table_matches_its_lockfile():
    lock = json.load(open(os.path.join(_TP_ROOT, "apps/factory-costs/ui/package-lock.json"), encoding="utf-8"))
    locked = {(p.rsplit("node_modules/", 1)[1], v["version"]) for p, v in lock["packages"].items() if p}
    listed = set(_tp_table(_TP_UIS["costs"][1]))
    assert listed == locked, (sorted(locked - listed), sorted(listed - locked))
    rel = _TP_UIS["costs"][0]
    assert all((n, v) in locked for n, v, _t in _tp_notices(rel))


# ---------------------------------------------------------------- no LGPL heic-to (#664)
# The licence review of the public sample asked to build without heic-to (LGPL-3.0), which only
# the host's upload path reaches and no Issue Radar EE screen uses. ui/vite.ee.config.ts swaps
# `heic-to/csp` for ee/noImageConversion.ts. The bare word "heic" cannot be the check: the host's
# own upload code (utils/heicImage.ts, kept equal to upstream) and its catalog keys
# (`utils.heicImage.*`) stay in the bundle, and base64 data in the CSS holds the letters by chance.
# What must be gone is the package: no file named for it, no text naming it, no libheif build.

_EE_DIST = os.path.join(_TP_ROOT, "apps/issue-radar-ee/app/issue-radar-ee/ui/dist")


def test_the_ee_built_ui_carries_no_heic_to():
    names, texts = [], []
    for top, _dirs, files in os.walk(_EE_DIST):
        for f in files:
            p = os.path.join(top, f)
            rel = os.path.relpath(p, _EE_DIST)
            if "heic" in f.lower():
                names.append(rel)
            body = open(p, "rb").read()
            if b"heic-to" in body or b"libheif" in body:
                texts.append(rel)
    assert os.path.isfile(os.path.join(_EE_DIST, "index.mjs")), "the EE built UI is not here"
    assert not names, f"a built UI file is named for heic: {names}"
    assert not texts, f"built UI files carry heic-to or libheif: {texts}"
    listed = {n for (n, _v) in _tp_table(_TP_UIS["ee"][1])}
    assert "heic-to" not in listed, "THIRD-PARTY-LICENSES.md still lists heic-to for the EE UI"


def test_the_heic_to_swap_points_at_the_stub():
    cfg = open(os.path.join(_TP_ROOT, "apps/issue-radar-ee/ui/vite.ee.config.ts"), encoding="utf-8").read()
    assert "source === 'heic-to/csp'" in cfg and "noImageConversion.ts" in cfg
    stub = open(os.path.join(_TP_ROOT, "apps/issue-radar-ee/ui/issue-radar-ee/ee/noImageConversion.ts"),
                encoding="utf-8").read()
    assert "export async function heicTo" in stub
    assert "HEIC conversion is not part of this build" in stub


# ---------------------------------------------------------------- NOTICE names the synced commit (#664)

def test_notice_names_the_commit_upstream_holds():
    upstream = open(os.path.join(_TP_ROOT, "apps/issue-radar-ee/UPSTREAM"), encoding="utf-8").read().strip()
    assert re.fullmatch(r"[0-9a-f]{40}", upstream), upstream
    notice = open(os.path.join(_TP_ROOT, "NOTICE"), encoding="utf-8").read()
    named = set(re.findall(r"\b[0-9a-f]{40}\b", notice))
    assert named == {upstream}, f"NOTICE names {sorted(named)}, apps/issue-radar-ee/UPSTREAM holds {upstream}"
    # Kiro Crew's own NOTICE is reproduced between the two marker lines, its first line first.
    begin = f"----- BEGIN Kiro Crew NOTICE (commit {upstream}) -----"
    assert begin in notice and "----- END Kiro Crew NOTICE -----" in notice
    body = notice.split(begin, 1)[1].split("----- END Kiro Crew NOTICE -----", 1)[0].strip()
    assert body.startswith("KiroCrew\nCopyright Amazon.com, Inc. or its affiliates."), body[:80]


# ---------------------------------------------------------------- the built UI is marked generated (#703)
# GitHub's language bar and code search skip a path marked `linguist-generated`. The mark changes
# nothing else: the files stay in the tree and `git archive` takes them.

def _check_attr(attr: str, path: str) -> str:
    out = subprocess.run(["git", "-C", _TP_ROOT, "check-attr", attr, "--", path],
                         check=True, capture_output=True, text=True).stdout
    return out.rsplit(": ", 1)[1].strip()


def test_the_ee_built_ui_is_marked_generated_and_still_shipped():
    rel = os.path.relpath(_EE_DIST, _TP_ROOT)
    files = sorted(os.path.relpath(os.path.join(t, f), _TP_ROOT) for t, _d, fs in os.walk(_EE_DIST) for f in fs)
    assert any(f.endswith("/index.mjs") for f in files), "the EE built UI is not here"
    for f in (f"{rel}/index.mjs", next(f for f in files if "/chunks/" in f)):
        assert _check_attr("linguist-generated", f) == "set", f
        assert _check_attr("export-ignore", f) == "unspecified", f
    # The UI's sources are not generated.
    assert _check_attr("linguist-generated", "apps/issue-radar-ee/ui/vite.ee.config.ts") == "unspecified"

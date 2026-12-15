"""The bundle folder, step 5 of the amendment of docs/designs/carrier-by-uv.md (#408, #413).

A local repository plays the fetched source folder: one commit holding this repository's tree
at HEAD, so the real ``build-release.sh`` and ``tools/build_bundle.py`` run on it. A stand-in
``uv`` on PATH makes the wheel from ``src/kirocrew_ee`` and puts it in ``vendor/``, so no network
is needed (it installs nothing for the PyJWT requirements line).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from carrier import assemble as A
from carrier import carried as C
from carrier import install as I

REPO = Path(__file__).resolve().parents[2]
#: The committed line of the source folder's factory.yml (#415). `git archive` leaves the real
#: factory.yml out (export-ignore), and `carried.fetch` has it, so the fixture writes one.
CHANNEL = "https://forge.example.invalid/api/v4/projects/1/packages/generic/kirocrew-factory"

pytestmark = pytest.mark.skipif(shutil.which("zip") is None or not (REPO / ".git").exists(),
                                reason="needs zip and a git checkout of the repository")

STAND_IN_UV = f"""#!{sys.executable}
# A stand-in uv for build-release.sh: `uv build --wheel --out-dir D ... SRC` zips SRC/src into a
# wheel; `uv pip install --target T ... X.whl` unzips it into T; `-r <requirements>` does nothing.
import os, sys, zipfile
a = sys.argv[1:]
if os.environ.get("STAND_IN_UV_FAILS"):
    sys.exit("uv: the stand-in was told to fail")
if a[0] == "build":
    out, src = a[a.index("--out-dir") + 1], a[-1]
    os.makedirs(out, exist_ok=True)
    with zipfile.ZipFile(os.path.join(out, "kirocrew_ee-0.1.0-py3-none-any.whl"), "w") as z:
        for root, _, files in os.walk(os.path.join(src, "src")):
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, os.path.join(src, "src")))
elif a[:2] == ["pip", "install"] and a[-1].endswith(".whl"):
    zipfile.ZipFile(a[-1]).extractall(a[a.index("--target") + 1])
"""


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org", "GIT_CONFIG_GLOBAL": os.devnull}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


@pytest.fixture(scope="module")
def source(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """A source folder at one commit: this repository's tree at HEAD (made once; slow to copy)."""
    src = tmp_path_factory.mktemp("src") / "checkout"
    src.mkdir()
    tree = subprocess.run(["git", "-C", str(REPO), "archive", "HEAD"], check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", str(src)], input=tree, check=True)
    (src / "factory.yml").write_text(f"version: 1\nrelease_channel: {CHANNEL}  # the channel\n")
    git(src, "init", "-q", "-b", "main")
    git(src, "add", "-A")
    git(src, "commit", "-q", "-m", "the commit")
    return src, git(src, "rev-parse", "HEAD")


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text(STAND_IN_UV)
    uv.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    return tmp_path / "home" / ".carrier" / "bundles"


def stand(commit: str) -> C.Resolved:
    return C.Resolved(commit, f"stand-{commit[:12]}")


def failed(fn, *a, **k) -> str:
    with pytest.raises(I.Failed) as e:
        fn(*a, **k)
    return str(e.value)


def test_a_bundle_folder_with_today_s_layout(source, env) -> None:
    src, commit = source
    pkg = A.assemble(src, stand(commit))
    assert pkg == env / f"stand-{commit[:12]}" / f"kirocrew-factory-{commit[:12]}"
    assert (pkg / "TAG").read_text().strip() == f"stand-{commit[:12]}"
    assert (pkg / "COMMIT").read_text().strip() == commit
    assert (pkg / "UPGRADE-NOTE.md").is_file() and (pkg / "ee.lock").is_file() and (pkg / "skills").is_dir()
    assert sorted(p.name for p in (pkg / "ee-docs").iterdir())
    zip_path = I.ee_zip(pkg)
    I.check_sums(pkg)  # the checks the callers run next, as today
    with zipfile.ZipFile(zip_path) as z:
        name = zip_path.name[: -len(".zip")]
        assert z.read(f"{name}/COMMIT").decode().strip() == commit
        assert f"{name}/app/issue-radar-ee/ui/dist/index.mjs" in z.namelist()  # the committed UI
        assert f"{name}/app/issue-radar-ee/vendor/kirocrew_ee/issue_radar/backend/ee_tracker.py" in z.namelist()
    assert sorted(p.name for p in env.iterdir()) == [f"stand-{commit[:12]}"]  # no build folder left
    assert f"stand-{commit[:12]}" in git(src, "tag", "--points-at", commit).split()  # the source folder's own


def test_the_release_tag_is_the_bundle_s_tag(source, env) -> None:
    src, commit = source
    pkg = A.assemble(src, C.Resolved(commit, "v0.2.9"))
    assert (pkg / "TAG").read_text().strip() == "v0.2.9"
    assert pkg.parent == env / "v0.2.9"


def test_a_folder_of_that_commit_is_used_again(source, env) -> None:
    src, commit = source
    pkg = A.assemble(src, stand(commit))
    marker = pkg / "kept"
    marker.write_text("kept\n")
    assert A.assemble(src, stand(commit)) == pkg and marker.exists()


def test_a_folder_of_another_commit_is_made_again(source, env) -> None:
    src, commit = source
    old = env / f"stand-{commit[:12]}" / f"kirocrew-factory-{commit[:12]}"
    old.mkdir(parents=True)
    (old / "COMMIT").write_text("0" * 40 + "\n")
    pkg = A.assemble(src, stand(commit))
    assert (pkg / "COMMIT").read_text().strip() == commit


def test_a_failed_build_release_leaves_no_folder(source, env, monkeypatch) -> None:
    src, commit = source
    monkeypatch.setenv("STAND_IN_UV_FAILS", "1")
    text = failed(A.assemble, src, stand(commit))
    assert "build-release.sh failed" in text
    assert not env.exists() or list(env.iterdir()) == []


def test_a_failed_build_bundle_leaves_no_folder(source, env) -> None:
    """build_bundle.py refuses a tree without a valid upgrade note: a commit on top of the
    source folder's one takes the note away."""
    src, _ = source
    (src / "UPGRADE-NOTE.md").write_text("no note\n")
    git(src, "commit", "-q", "-am", "a broken note")
    broken = git(src, "rev-parse", "HEAD")
    git(src, "checkout", "-q", "HEAD~1")  # the other tests' commit stays checked out
    text = failed(A.assemble, src, stand(broken))
    assert "build_bundle.py failed" in text
    assert list(env.iterdir()) == []


@pytest.mark.parametrize("tag", ["v0.2.9", "stand"])
def test_the_bundle_folder_holds_channel_with_the_committed_line(source, env, tag) -> None:
    """Step 8 (#415): a release's folder and one commit's (``--commit``) hold ``CHANNEL``."""
    src, commit = source
    pkg = A.assemble(src, stand(commit) if tag == "stand" else C.Resolved(commit, tag))
    assert (pkg / "CHANNEL").read_text() == CHANNEL + "\n"
    I.check_sums(pkg)


def test_a_commit_without_the_line_gets_no_channel(source, env) -> None:
    src, _ = source
    (src / "factory.yml").write_text("version: 1\n")
    git(src, "commit", "-q", "-am", "no channel line")
    bare = git(src, "rev-parse", "HEAD")
    git(src, "checkout", "-q", "HEAD~1")  # the other tests' commit stays checked out
    assert A.channel(src, bare) is None
    pkg = A.assemble(src, stand(bare))
    assert not (pkg / "CHANNEL").exists() and (pkg / "COMMIT").read_text().strip() == bare

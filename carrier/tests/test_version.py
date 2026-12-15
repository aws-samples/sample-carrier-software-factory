"""The carrier's version (#598): what the build bakes from the tag (``build_version``) and what
``carrier --version`` prints from the installed metadata (``line``).

The build-time cases use a throwaway git repository (as ``test_source.py`` does) and a plain
folder with the bundle's ``TAG``/``COMMIT``; no wheel is built, so the exact string the build
would pick is read straight from the function the build calls. The run-time cases drive
``line`` with a stand-in version and ``direct_url.json``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from carrier import carried as C
from carrier import cli
from carrier import version as V

CARRIER_DIR = Path(__file__).resolve().parents[1]
REPO_SKILLS = Path(__file__).resolve().parents[2] / "skills"
needs_checkout = pytest.mark.skipif(not (REPO_SKILLS / "kirocrew-factory" / "SKILL.md").is_file(),
                                    reason="outside the repository")


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org", "GIT_CONFIG_GLOBAL": os.devnull}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


def repo_with_carrier(root: Path) -> Path:
    """A git repository at *root* with an empty ``carrier/`` folder in it; returns the folder
    ``build_version`` is given (the repository root is its parent)."""
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    (root / "carrier").mkdir()
    (root / "README.md").write_text("installer\n")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "first")
    return root / "carrier"


def commit(root: Path, name: str) -> str:
    (root / name).write_text(name + "\n")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", name)
    return git(root, "rev-parse", "HEAD")


# ---------------------------------------------------------------- build time (the tag)


def test_a_checkout_at_a_release_tag_is_the_plain_number(tmp_path: Path) -> None:
    carrier_dir = repo_with_carrier(tmp_path / "r")
    git(tmp_path / "r", "tag", "-a", "v0.4.0", "-m", "Release v0.4.0")
    assert V.build_version(carrier_dir) == "0.4.0"


def test_a_checkout_after_a_tag_says_the_tag_distance_and_commit(tmp_path: Path) -> None:
    root = tmp_path / "r"
    carrier_dir = repo_with_carrier(root)
    git(root, "tag", "-a", "v0.4.0", "-m", "Release v0.4.0")
    commit(root, "one")
    head = commit(root, "two")
    assert V.build_version(carrier_dir) == f"0.4.0+2.g{head[:12]}"


def test_a_commit_with_no_release_tag_behind_it_is_0_0_0_with_the_commit(tmp_path: Path) -> None:
    root = tmp_path / "r"
    carrier_dir = repo_with_carrier(root)
    head = git(root, "rev-parse", "HEAD")
    assert V.build_version(carrier_dir) == f"0.0.0+g{head[:12]}"


def test_a_rehearsal_tag_nearest_the_commit_is_skipped_for_the_release(tmp_path: Path) -> None:
    # A `-test.N` rehearsal tag (and a `stand-...` tag) carries a hyphen, so `--exclude "*-*"`
    # skips it and the plain release behind the commit is described -- not a 0.0.0 version.
    root = tmp_path / "r"
    carrier_dir = repo_with_carrier(root)
    git(root, "tag", "-a", "v0.4.0", "-m", "Release v0.4.0")
    head = commit(root, "after")
    git(root, "tag", "-a", "v0.5.0-test.1", "-m", "rehearsal")  # on HEAD, must be ignored
    git(root, "tag", "stand-" + head[:12], head)                # a stand tag, also ignored
    assert V.build_version(carrier_dir) == f"0.4.0+1.g{head[:12]}"


# ---------------------------------------------------------------- build time (the bundle)


def _bundle(up: Path, tag: str | None, commit_sha: str | None) -> Path:
    """A folder with no git that carries the bundle's ``TAG``/``COMMIT`` one level up from
    ``carrier/`` (the bundle's own layout)."""
    (up / "carrier").mkdir(parents=True)
    if tag is not None:
        (up / "TAG").write_text(tag + "\n")
    if commit_sha is not None:
        (up / "COMMIT").write_text(commit_sha + "\n")
    return up / "carrier"


def test_a_bundle_folder_with_tag_and_commit_uses_the_tags_number(tmp_path: Path) -> None:
    sha = "a093b5e34460d3526b12a12bc12eb11e42e4c620"
    carrier_dir = _bundle(tmp_path / "b", "v0.4.0", sha)
    assert V.build_version(carrier_dir) == f"0.4.0+g{sha[:12]}"


def test_a_bundle_folder_with_a_stand_tag_cannot_claim_a_release_number(tmp_path: Path) -> None:
    sha = "a093b5e34460d3526b12a12bc12eb11e42e4c620"
    carrier_dir = _bundle(tmp_path / "b", "stand-a093b5e34460", sha)
    assert V.build_version(carrier_dir) == f"0.0.0+g{sha[:12]}"


def test_a_folder_with_neither_git_nor_tag_commit_is_unknown(tmp_path: Path) -> None:
    carrier_dir = _bundle(tmp_path / "b", None, None)
    assert V.build_version(carrier_dir) == V.UNKNOWN == "0.0.0+unknown"


# ---------------------------------------------------------------- run time (carrier --version)


def test_line_prints_the_version_and_the_commit_from_direct_url(monkeypatch) -> None:
    monkeypatch.setattr(V, "installed_version", lambda: "0.4.0")
    monkeypatch.setattr(C, "direct_url", lambda: {
        "url": "git+ssh://git@host/g/kirocrew-factory-installer",
        "vcs_info": {"vcs": "git", "requested_revision": "v0.4.0", "commit_id": "a" * 40}})
    assert V.line() == f"carrier 0.4.0 (commit {'a' * 40})"


def test_line_takes_the_commit_from_the_version_when_no_direct_url(monkeypatch) -> None:
    monkeypatch.setattr(V, "installed_version", lambda: "0.4.0+2.gabcdef123456")
    monkeypatch.setattr(C, "direct_url", lambda: None)
    assert V.line() == "carrier 0.4.0+2.gabcdef123456 (commit abcdef123456)"


def test_line_says_unknown_plainly_for_the_unknown_sentinel(monkeypatch) -> None:
    monkeypatch.setattr(V, "installed_version", lambda: V.UNKNOWN)
    monkeypatch.setattr(C, "direct_url", lambda: None)
    out = V.line()
    assert "unknown" in out and "0.0.0" not in out


def test_line_says_unknown_when_not_installed_as_a_distribution(monkeypatch) -> None:
    # No metadata for carrier-cli (run straight from a source tree): the lookup raises
    # PackageNotFoundError, so the version is None and the line says unknown.
    def absent(name: str):
        raise V.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(V.metadata, "version", absent)
    monkeypatch.setattr(C, "direct_url", lambda: None)
    assert V.installed_version() is None
    assert "unknown" in V.line()


# ---------------------------------------------------------------- the command


def test_version_is_in_the_usage_text() -> None:
    assert "--version" in cli.USAGE


def test_the_version_flag_prints_the_line_and_touches_no_gateway(monkeypatch, capsys) -> None:
    def fail() -> None:
        raise AssertionError("carrier --version must not sync skills or touch the gateway")

    monkeypatch.setattr(cli, "sync_skills", fail)
    for flag in ("--version", "-V"):
        assert cli.main([flag]) == 0
        assert capsys.readouterr().out.startswith("carrier")


@needs_checkout
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv builds the wheel")
def test_the_built_wheel_bakes_exactly_what_build_version_computes(tmp_path: Path) -> None:
    # The whole wiring: `setup.py` builds a real wheel whose metadata version is exactly what
    # `build_version` returns for this checkout -- so a broken `setup.py` is caught, not only the
    # function in isolation. `uv build` runs in place, so the sibling `skills/` and `.git` are there.
    r = subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path), str(CARRIER_DIR)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    wheel = next(tmp_path.glob("carrier_cli-*.whl"))
    with zipfile.ZipFile(wheel) as z:
        meta = next(z.read(n) for n in z.namelist() if n.endswith(".dist-info/METADATA")).decode("utf-8")
    baked = next(ln.split(": ", 1)[1] for ln in meta.splitlines() if ln.startswith("Version: "))
    assert baked == V.build_version(CARRIER_DIR)

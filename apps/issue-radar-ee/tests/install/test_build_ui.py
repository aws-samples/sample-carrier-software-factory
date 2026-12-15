"""The committed built UI (#409): tools/compare_ui.py, tools/build-ui.sh and what is committed.

The rebuild itself needs node and a Kiro Crew checkout at CORE, so it is not run here; the
CI job that compares a rebuild with the commit is its own issue. These tests check the
compare script's three lists and its command, the committed built UI against itself, the
committed core-versions, and the script's refusals before it builds anything.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
COMPARE = EE / "tools" / "compare_ui.py"
BUILD_UI = EE / "tools" / "build-ui.sh"
DIST = EE / "app" / "issue-radar-ee" / "ui" / "dist"
VERSIONS = EE / "core-patches" / "core-versions"
REBUILD = "bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>"


def compare(a: Path, b: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(COMPARE), str(a), str(b)], capture_output=True, text=True)


def tree(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def section(out: str, title: str) -> list[str]:
    """The names listed under ``<title> (n):`` in the compare script's report."""
    lines = out.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"{title} ("))
    names = []
    for line in lines[start + 1:]:
        if not line.startswith("  "):
            break
        names.append(line.strip())
    return names


def test_compare_gives_the_three_lists_and_the_command(tmp_path):
    committed = tree(tmp_path / "committed", {
        "index.mjs": "export default 1\n",
        "chunks/a-1234.js": "a\n",
        "assets/old.css": "old\n",
    })
    rebuilt = tree(tmp_path / "rebuilt", {
        "index.mjs": "export default 2\n",
        "chunks/a-1234.js": "a\n",
        "chunks/b-5678.js": "b\n",
    })
    run = compare(committed, rebuilt)
    assert run.returncode == 1, run.stdout + run.stderr
    assert section(run.stdout, "differ") == ["index.mjs"]
    assert section(run.stdout, "missing") == ["chunks/b-5678.js"]
    assert section(run.stdout, "extra") == ["assets/old.css"]
    assert REBUILD in run.stdout


def test_compare_of_the_same_folders_gives_nothing(tmp_path):
    files = {"index.mjs": "x\n", "chunks/c.js": "y\n"}
    run = compare(tree(tmp_path / "a", files), tree(tmp_path / "b", files))
    assert run.returncode == 0, run.stdout
    assert "differ" not in run.stdout and REBUILD not in run.stdout


def test_compare_refuses_a_missing_folder(tmp_path):
    run = compare(tmp_path / "none", tmp_path)
    assert run.returncode == 2
    assert "no folder" in run.stderr


def test_the_committed_built_ui_against_itself_gives_nothing():
    assert (DIST / "index.mjs").is_file(), "the built UI is committed (bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>)"
    run = compare(DIST, DIST)
    assert run.returncode == 0, run.stdout
    assert run.stdout.strip() == "the committed built UI is the same as the rebuild"


def test_the_committed_built_ui_is_tracked_by_git():
    """`dist/` is ignored in .gitignore: the built UI needs its own exception, or a rebuild is
    never committed."""
    root = EE.parents[1]
    # --no-index: without it, check-ignore never names a file git already tracks.
    run = subprocess.run(["git", "-C", str(root), "check-ignore", "--no-index", "-q", str(DIST / "index.mjs")])
    assert run.returncode == 1, "apps/issue-radar-ee/app/issue-radar-ee/ui/dist/ is ignored by git"


def test_the_committed_core_versions_names_the_core_of_the_package_version():
    """install.sh reads the first line as the core the bundle is built for; the package
    version ends in +kc<that core>."""
    lines = VERSIONS.read_text(encoding="utf-8").splitlines()
    assert lines and all(lines), lines
    version = next(line.split('"')[1] for line in (EE / "pyproject.toml").read_text().splitlines()
                   if line.startswith("version = "))
    assert version.endswith("+kc" + lines[0]), (version, lines)


def test_no_committed_built_ui_file_is_over_8_mib():
    """The gateway serves an app UI file only up to 8 MiB (vite.ee.config.ts)."""
    big = [p.name for p in DIST.rglob("*") if p.is_file() and p.stat().st_size > 8 * 1024 * 1024]
    assert not big, big


def run_build(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(BUILD_UI), *args], capture_output=True, text=True, cwd=cwd)


def test_build_ui_prints_its_usage_without_arguments():
    run = run_build()
    assert run.returncode == 2
    assert "build-ui.sh <Kiro Crew git dir>" in run.stdout
    assert "compare_ui.py" in run.stdout and "Needs: git, node/npm" in run.stdout


def test_build_ui_refuses_a_folder_that_is_not_there(tmp_path):
    run = run_build(str(tmp_path / "none"))
    assert run.returncode != 0
    assert "no Kiro Crew git dir" in run.stderr


@pytest.mark.skipif(not all(subprocess.run(["sh", "-c", f"command -v {t}"], capture_output=True).returncode == 0
                            for t in ("node", "npm", "npx")), reason="needs node, npm and npx on PATH")
def test_build_ui_refuses_a_clone_without_the_core_commit_and_writes_nothing(tmp_path):
    kc = tmp_path / "kc"
    subprocess.run(["git", "init", "-q", str(kc)], check=True)
    out = tmp_path / "out"
    run = run_build(str(kc), "--out", str(out))
    assert run.returncode != 0
    assert "is not in" in run.stderr and "fetch" in run.stderr
    assert not (out / "app").exists() and not (out / "core-patches").exists()

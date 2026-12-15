"""T20: `install.sh` on a Kiro Crew whose core it must not patch.

Run: uv run --no-project --with pytest pytest tests/install

The desktop packages keep their core in `<app>/Contents/Resources/backend-dist/
kirocrew-backend` (macOS) with their own Python and no `kirocrew` on PATH. The
fake here moves test_app.py's fake core there. Without the core patch crews use
the ee-crew command, so `all` installs the app and leaves the core alone; the same
holds for a venv core this user cannot write and for a core this bundle has no
patch for.
"""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

import pytest

from test_app import APP, AppInstall
from test_core_patch import AS_ROOT, pytestmark  # noqa: F401 - same skip rule


class DesktopInstall(AppInstall):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        core = self.home / "Applications" / "KiroCrew.app" / "Contents" / "Resources" / "backend-dist" / "kirocrew-backend"
        core.parent.mkdir(parents=True)
        shutil.move(str(self.venv), str(core))
        self.venv = core
        self.site = Path(str(self.site).replace(str(self.home / ".kiro" / "crew-venv"), str(core)))
        py312 = core / "bin" / "python3.12"
        if not py312.exists():
            py312.symlink_to("python")
        # bin/kirocrew runs the python beside it (py_launcher), so it moves along.
        (self.home / ".local" / "bin" / "kirocrew").unlink()

    def sh_env(self, extra: dict[str, str], *args: str):
        import subprocess

        env = {"HOME": str(self.home), "PATH": self.path, "USER": os.environ.get("USER", ""), **extra}
        return subprocess.run(
            ["bash", str(self.bundle / "install.sh"), *args], capture_output=True, text=True, env=env, timeout=60,
            stdin=subprocess.DEVNULL,   # never the test runner's terminal (#526: --confirm asks there)
        )


def test_desktop_all_installs_the_app_and_leaves_the_core_alone(tmp_path: Path) -> None:
    inst = DesktopInstall(tmp_path)
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "status: not-patchable" in r.stdout and "ee-crew" in r.stdout
    assert "open the Kiro Crew app again" in r.stdout
    assert inst.contents() == inst.stock()
    assert not (inst.home / ".issue-radar-ee" / "core-backup").exists()
    st = inst.state()
    assert st["trusted"] == ["other-app", APP] and st["apps"][APP]["enabled"] is True
    assert (inst.installed / "vendor" / "kirocrew_ee" / "__init__.py").is_file()


def test_desktop_core_patch_is_refused_and_check_names_the_desktop(tmp_path: Path) -> None:
    inst = DesktopInstall(tmp_path)
    applied = inst.sh("core-patch", "apply")
    assert applied.returncode == 1 and "never patched" in applied.stderr
    assert inst.contents() == inst.stock()
    assert "status: not-patchable" in inst.sh("core-patch", "status").stdout
    reverted = inst.sh("core-patch", "revert")
    assert reverted.returncode == 0 and "nothing to revert" in reverted.stdout
    check = inst.sh("check")
    assert "(desktop)" in check.stdout and "core patch: not-patchable" in check.stdout


def test_kirocrew_core_names_the_core_to_use(tmp_path: Path) -> None:
    inst = DesktopInstall(tmp_path)
    moved = inst.root / "elsewhere" / "backend-dist" / "kirocrew-backend"
    moved.parent.mkdir(parents=True)
    shutil.move(str(inst.venv), str(moved))
    assert inst.sh("check").returncode == 1  # not found any more
    env_core = {"KIROCREW_CORE": str(moved)}
    r = inst.sh_env(env_core, "core-patch", "status")
    assert r.returncode == 0 and "status: not-patchable" in r.stdout, r.stderr


@AS_ROOT
def test_a_read_only_venv_core_is_not_patched_by_all(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    apps = inst.site / "kiro_crew" / "apps"
    os.chmod(apps, stat.S_IRUSR | stat.S_IXUSR)
    try:
        r = inst.sh("all", "--no-wait")
        applied = inst.sh("core-patch", "apply")
    finally:
        os.chmod(apps, 0o755)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "cannot write the core's files" in r.stdout
    assert inst.contents() == inst.stock() and inst.state()["apps"][APP]["enabled"] is True
    assert applied.returncode == 1 and "does not need the patch" in applied.stderr


def test_another_core_version_is_refused_unless_any_core(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path, "0.13.0")
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 1 and "built for Kiro Crew 0.12.0 and this Kiro Crew is 0.13.0" in r.stderr
    assert not inst.calls() or not [c for c in inst.calls() if c.startswith("app install")]
    assert inst.sh("app").returncode == 1
    r = inst.sh("all", "--no-wait", "--any-core")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "status: other-core" in r.stdout and "ee-crew" in r.stdout and "warning:" in r.stdout
    assert inst.contents() == inst.stock() and inst.state()["apps"][APP]["enabled"] is True


def test_all_skips_the_patch_when_the_patch_program_is_missing(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    bindir = inst.root / "nopatch"
    bindir.mkdir()
    for tool in ("bash", "sh", "cat", "grep", "sed", "awk", "pgrep", "cut", "dirname", "basename", "mktemp", "rm",
                 "head", "tail", "seq", "sleep", "curl", "readlink", "env", "mkdir", "cp", "mv", "ln", "chmod", "wc",
                 "tr", "sort", "uname", "date", "ls", "touch", "find", "xargs", "id", "true", "false"):
        real = shutil.which(tool, path="/usr/bin:/bin:/usr/sbin:/sbin")
        if real:
            (bindir / tool).symlink_to(real)
    inst.path = str(bindir)
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "'patch' program is missing" in r.stdout
    assert inst.contents() == inst.stock() and inst.state()["apps"][APP]["enabled"] is True


def _versions(inst: AppInstall, *versions: str) -> None:
    (inst.bundle / "core-patches" / "core-versions").write_text("".join(v + "\n" for v in versions))


def test_the_exact_core_version_installs_without_a_note(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    _versions(inst, "0.12.0", "0.12.0-rc.10")
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "same release commit" not in r.stdout
    assert "status: applied" in inst.sh("core-patch", "status").stdout


def test_another_tag_of_the_same_commit_installs_and_finds_the_patch(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path, "0.12.0-rc.10")
    _versions(inst, "0.12.0", "0.12.0-rc.10")
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "note: Kiro Crew 0.12.0-rc.10 is the same release commit as 0.12.0" in r.stdout
    assert "warning:" not in r.stdout and inst.state()["apps"][APP]["enabled"] is True
    # The kc0.12.0 patch serves the alias: same files.
    assert "status: applied" in inst.sh("core-patch", "status").stdout


def test_a_version_missing_from_core_versions_is_still_refused(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path, "0.12.1")
    _versions(inst, "0.12.0", "0.12.0-rc.10")
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 1 and "built for Kiro Crew 0.12.0 and this Kiro Crew is 0.12.1" in r.stderr
    assert "same release commit" not in r.stdout


def _bundle_for_0_12_1(inst: AppInstall) -> None:
    """The release for Kiro Crew 0.12.1: no core patch, core-versions alone names the core."""
    shutil.rmtree(inst.bundle / "core-patches" / "kc0.12.0")
    _versions(inst, "0.12.1")


def test_a_bundle_without_a_core_patch_installs_on_its_own_core(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path, "0.12.1")
    _bundle_for_0_12_1(inst)
    # As in the release zip: core-patches/ is inside the app folder.
    (inst.bundle / "core-patches").rename(inst.app_src / "core-patches")
    inst.write_manifest()
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "status: other-core" in r.stdout and "ee-crew" in r.stdout
    assert "warning:" not in r.stdout and "same release commit" not in r.stdout
    assert inst.contents() == inst.stock() and inst.state()["apps"][APP]["enabled"] is True
    assert not (inst.home / ".issue-radar-ee" / "core-backup").exists()
    applied = inst.sh("core-patch", "apply")
    assert applied.returncode == 1 and "no patch for kirocrew 0.12.1" in applied.stderr
    assert inst.contents() == inst.stock()


def test_a_bundle_without_a_core_patch_refuses_another_core(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path, "0.12.0")
    _bundle_for_0_12_1(inst)
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 1 and "built for Kiro Crew 0.12.1 and this Kiro Crew is 0.12.0" in r.stderr
    assert not [c for c in inst.calls() if c.startswith("app install")]
    r = inst.sh("all", "--no-wait", "--any-core")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "warning: this bundle is built for Kiro Crew 0.12.1, this one is 0.12.0" in r.stdout
    assert inst.contents() == inst.stock() and inst.state()["apps"][APP]["enabled"] is True


def test_core_versions_names_the_core_ahead_of_a_patch_folder(tmp_path: Path) -> None:
    # A bundle with a patch for one core and a core-versions file: the file decides.
    inst = AppInstall(tmp_path, "0.12.1")
    _versions(inst, "0.12.1")
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "warning:" not in r.stdout and "status: other-core" in r.stdout
    assert inst.contents() == inst.stock()


@pytest.mark.parametrize("versions", [None, "", "\n0.12.1\n"])
def test_a_bundle_that_names_no_core_is_refused(tmp_path: Path, versions: str | None) -> None:
    inst = AppInstall(tmp_path, "0.12.1")
    shutil.rmtree(inst.bundle / "core-patches" / "kc0.12.0")
    if versions is not None:
        (inst.bundle / "core-patches" / "core-versions").write_text(versions)
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 1 and "does not say which Kiro Crew it is built for" in r.stderr
    assert not [c for c in inst.calls() if c.startswith("app install")]
    r = inst.sh("all", "--no-wait", "--any-core")
    assert r.returncode == 0 and "warning:" in r.stdout

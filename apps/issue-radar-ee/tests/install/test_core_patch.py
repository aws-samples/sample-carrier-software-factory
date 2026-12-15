"""`install.sh core-patch` against a fake stock install.

Run: uv run --no-project --with pytest pytest tests/install

Each test builds a throwaway HOME with a real venv that carries a tiny fake
`kiro_crew` package and a `kirocrew` dist-info, linked from ~/.local/bin the way
the one-line installer links it, plus a bundle with install.sh and a patch for
that fake core. The venv's `kirocrew` is a stub whose `status` prints
$HOME/gateway-status-out and exits with $HOME/gateway-status-rc; without those
files it answers like a stock CLI with no gateway (the "not running" line, 1).
Nothing outside tmp_path is touched.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import venv
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
# Two files, so an apply can stop with one patched and one stock.
FILES = {
    "kiro_crew/apps/manifest.py": ("FIELDS = ['name', 'version']\n", "FIELDS = ['name', 'version', 'agentRoutes']\n"),
    "kiro_crew/apps/route_registry.py": ("ARM = False\n", "ARM = True\n"),
}
REL = "kiro_crew/apps/manifest.py"
STOCK, PATCHED = FILES[REL]
REL2 = "kiro_crew/apps/route_registry.py"

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("patch") is None, reason="needs bash and patch"
)

AS_ROOT = pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores file modes, so the file stays writable or readable"
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Install:
    def __init__(self, root: Path, version: str) -> None:
        self.root = root
        self.home = root / "home"
        self.venv = self.home / ".kiro" / "crew-venv"
        venv.create(self.venv, with_pip=False, symlinks=True)
        site = subprocess.run(
            [str(self.venv / "bin" / "python"), "-I", "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.site = Path(site)
        self._write_package(self.site)
        dist = self.site / f"kirocrew-{version}.dist-info"
        dist.mkdir()
        (dist / "METADATA").write_text(f"Metadata-Version: 2.1\nName: kirocrew\nVersion: {version}\n")
        launcher = self.venv / "bin" / "kirocrew"
        launcher.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = status ]; then\n'
            '  cat "$HOME/gateway-status-out" 2>/dev/null || echo "Kiro Crew gateway is not running."\n'
            '  exit "$(cat "$HOME/gateway-status-rc" 2>/dev/null || echo 1)"\n'
            "fi\n"
            "exit 0\n"
        )
        launcher.chmod(0o755)
        (self.home / ".local" / "bin").mkdir(parents=True)
        (self.home / ".local" / "bin" / "kirocrew").symlink_to(launcher)
        self.path = "/usr/bin:/bin:/usr/sbin:/sbin"

        self.bundle = root / "bundle"
        self.bundle.mkdir()
        shutil.copy(REPO / "install.sh", self.bundle / "install.sh")
        # As unpacked from the zip: CI checks the repo out with every file open
        # to all (0777), and --autostart refuses an install.sh others can change.
        (self.bundle / "install.sh").chmod(0o755)
        shutil.copy(REPO / "carrier", self.bundle / "carrier")   # #282: beside install.sh, as in the zip
        self._write_patch("0.12.0")

    @staticmethod
    def _write_package(site: Path) -> None:
        (site / "kiro_crew" / "apps").mkdir(parents=True)
        (site / "kiro_crew" / "__init__.py").write_text("raise SystemExit('kiro_crew must not be imported')\n")
        for rel, (stock, _) in FILES.items():
            (site / rel).write_text(stock)

    def _write_patch(self, version: str) -> None:
        pdir = self.bundle / "core-patches" / f"kc{version}"
        pdir.mkdir(parents=True)
        diff = ""
        for rel, (stock, patched) in FILES.items():
            a, b = self.root / "a.py", self.root / "b.py"
            a.write_text(stock)
            b.write_text(patched)
            diff += subprocess.run(
                ["diff", "-u", "--label", rel, "--label", rel, str(a), str(b)], capture_output=True, text=True
            ).stdout
        (pdir / "0001-app-agent-routes.patch").write_text(diff)
        manifest = {
            "core_version": version,
            "source": "test",
            "files": {rel: {"before": _sha(s.encode()), "after": _sha(p.encode())} for rel, (s, p) in FILES.items()},
        }
        (pdir / "manifest.json").write_text(json.dumps(manifest))

    @property
    def backup(self) -> Path:
        """This core's backup: one per core path (`core_backup` in install.sh)."""
        number = subprocess.run(["cksum"], input=os.path.realpath(self.venv).encode(),
                                capture_output=True, check=True).stdout.split()[0].decode()
        return self.home / ".issue-radar-ee" / "core-backup" / f"0.12.0@{number}"

    @property
    def target(self) -> Path:
        return self.site / REL

    def contents(self) -> dict[str, str]:
        return {rel: (self.site / rel).read_text() for rel in FILES}

    def stock(self) -> dict[str, str]:
        return {rel: s for rel, (s, _) in FILES.items()}

    def patched(self) -> dict[str, str]:
        return {rel: p for rel, (_, p) in FILES.items()}

    def gateway_status(self, rc: int, out: str) -> None:
        (self.home / "gateway-status-rc").write_text(str(rc))
        (self.home / "gateway-status-out").write_text(out)

    def gateway_stopped(self) -> None:
        for name in ("gateway-status-rc", "gateway-status-out"):
            (self.home / name).unlink(missing_ok=True)

    def interrupting_patch(self, signal: str) -> None:
        """Put a `patch` first on PATH that patches only the first file, then
        sends `signal` to install.sh, as a Ctrl-C or a kill would mid-apply."""
        real = shutil.which("patch")
        bindir = self.root / "fakebin"
        bindir.mkdir()
        (bindir / "patched.py").write_text(PATCHED)
        fake = bindir / "patch"
        fake.write_text(
            "#!/bin/bash\n"
            f'for a in "$@"; do [ "$a" = --dry-run ] && exec {real} "$@"; done\n'
            'while [ $# -gt 0 ]; do [ "$1" = -d ] && D=$2; shift; done\n'
            f'cp {bindir / "patched.py"} "$D/{REL}"\n'
            f"kill -{signal} $PPID\n"
        )
        fake.chmod(0o755)
        self.path = f"{bindir}:{self.path}"

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {"HOME": str(self.home), "PATH": self.path, "USER": os.environ.get("USER", "")}
        return subprocess.run(
            ["bash", str(self.bundle / "install.sh"), "core-patch", *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            preexec_fn=_default_signals,
        )


def _default_signals() -> None:
    # bash cannot trap a signal that was ignored when it started: `&` in a
    # non-interactive shell ignores SIGINT and `nohup` ignores SIGHUP, so a
    # backgrounded run would lose the interrupt the trap tests send.
    for s in (signal.SIGINT, signal.SIGHUP):
        signal.signal(s, signal.SIG_DFL)


def test_apply_status_revert_round_trip(tmp_path: Path) -> None:
    inst = Install(tmp_path, "0.12.0")
    pyc = inst.target.parent / "__pycache__" / "manifest.cpython-312.pyc"
    pyc.parent.mkdir()
    pyc.write_bytes(b"stale")

    assert "status: absent" in inst.run("status").stdout

    applied = inst.run("apply")
    assert applied.returncode == 0, applied.stderr
    assert inst.contents() == inst.patched()
    assert not pyc.exists()
    assert "status: applied" in inst.run("status").stdout
    assert inst.run("apply").returncode == 0  # a second apply changes nothing
    assert inst.contents() == inst.patched()

    reverted = inst.run("revert")
    assert reverted.returncode == 0, reverted.stderr
    assert inst.contents() == inst.stock()
    assert "status: absent" in inst.run("status").stdout

    record = json.loads((inst.backup / "record.json").read_text())
    assert [e["event"] for e in record["events"]] == ["before-apply", "applied", "reverted"]
    assert record["events"][0]["sha256"][REL] == _sha(STOCK.encode())
    assert record["events"][1]["sha256"][REL] == _sha(PATCHED.encode())


def test_apply_refuses_another_core_version_before_touching_anything(tmp_path: Path) -> None:
    inst = Install(tmp_path, "0.11.0")
    before = inst.target.stat()

    result = inst.run("apply")

    assert result.returncode == 1
    assert "status: other-core" in result.stdout
    assert inst.contents() == inst.stock()
    assert inst.target.stat().st_mtime_ns == before.st_mtime_ns
    assert not (inst.home / ".issue-radar-ee").exists()


def test_apply_refuses_a_changed_stock_file(tmp_path: Path) -> None:
    inst = Install(tmp_path, "0.12.0")
    inst.target.write_text(STOCK + "# local edit\n")

    result = inst.run("apply")

    assert result.returncode == 1
    assert "status: mixed" in result.stdout
    assert inst.target.read_text() == STOCK + "# local edit\n"
    assert not (inst.home / ".issue-radar-ee").exists()


@pytest.mark.parametrize("damage", ["", "FIELDS = ['na", None])  # empty, cut short, deleted
def test_revert_restores_a_cut_short_or_unknown_file_from_a_verified_backup(tmp_path: Path, damage) -> None:
    inst = Install(tmp_path, "0.12.0")
    assert inst.run("apply").returncode == 0
    if damage is None:
        inst.target.unlink()
    else:
        inst.target.write_text(damage)
    assert "status: mixed" in inst.run("status").stdout

    result = inst.run("revert")

    assert result.returncode == 0, result.stderr
    assert inst.contents() == inst.stock()
    assert not list(inst.target.parent.glob("*.ire-restore.*"))


def test_status_not_needed_when_the_core_has_agent_routes(tmp_path: Path) -> None:
    inst = Install(tmp_path, "0.13.0")
    inst.target.write_text(PATCHED)

    result = inst.run("status")

    assert result.returncode == 0
    assert "status: not-needed" in result.stdout


@pytest.mark.parametrize("signal", ["TERM", "INT", "HUP"])
def test_an_interrupted_apply_puts_the_stock_files_back(tmp_path: Path, signal: str) -> None:
    inst = Install(tmp_path, "0.12.0")
    inst.interrupting_patch(signal)

    result = inst.run("apply")

    assert result.returncode == 1
    assert "interrupted" in result.stderr
    assert inst.contents() == inst.stock()
    assert "status: absent" in inst.run("status").stdout


def test_revert_recovers_an_apply_killed_half_way(tmp_path: Path) -> None:
    inst = Install(tmp_path, "0.12.0")
    inst.interrupting_patch("KILL")  # cannot be trapped
    inst.run("apply")
    assert inst.contents() == {REL: PATCHED, REL2: FILES[REL2][0]}

    status = inst.run("status")
    assert "status: mixed" in status.stdout
    refused = inst.run("apply")
    assert refused.returncode == 1
    assert "core-patch revert" in refused.stderr

    reverted = inst.run("revert")
    assert reverted.returncode == 0, reverted.stderr
    assert inst.contents() == inst.stock()
    assert "status: absent" in inst.run("status").stdout


def test_a_backup_an_earlier_release_kept_per_version_is_still_reverted_from(tmp_path: Path) -> None:
    """#69: apply writes only this core's own backup (<version>@<number>);
    revert still reads a <version>/ backup of an earlier release."""
    inst = Install(tmp_path, "0.12.0")
    assert inst.run("apply").returncode == 0
    root = inst.home / ".issue-radar-ee" / "core-backup"
    assert sorted(p.name for p in root.iterdir()) == [inst.backup.name]
    inst.backup.rename(root / "0.12.0")
    reverted = inst.run("revert")
    assert reverted.returncode == 0, reverted.stderr
    assert inst.contents() == inst.stock()


def test_revert_of_a_half_way_apply_refuses_a_changed_backup(tmp_path: Path) -> None:
    inst = Install(tmp_path, "0.12.0")
    inst.interrupting_patch("KILL")
    inst.run("apply")
    backup = inst.backup / "files" / REL2
    backup.write_text("tampered\n")

    result = inst.run("revert")

    assert result.returncode == 1
    assert "backup" in result.stderr
    assert inst.contents() == {REL: PATCHED, REL2: FILES[REL2][0]}


@pytest.mark.parametrize(
    ("rc", "out"),
    [
        (0, "Kiro Crew gateway is running (token auth enabled).\n"),
        (0, "Kiro Crew gateway is running on port 5476 but is busy (did not answer).\n"),
        (1, "Traceback (most recent call last):\nImportError: boom\n"),  # a crashed CLI exits 1 too
        (1, ""),
        (2, "Kiro Crew gateway is not running.\n"),
    ],
)
def test_apply_and_revert_refuse_unless_status_says_not_running(tmp_path: Path, rc: int, out: str) -> None:
    inst = Install(tmp_path, "0.12.0")
    inst.gateway_status(rc, out)

    refused = inst.run("apply")
    assert refused.returncode == 1
    assert "kirocrew stop" in refused.stderr
    assert inst.contents() == inst.stock()

    inst.gateway_stopped()
    assert inst.run("apply").returncode == 0
    inst.gateway_status(rc, out)
    assert inst.run("revert").returncode == 1
    assert inst.contents() == inst.patched()
    assert "status: applied" in inst.run("status").stdout  # status needs no stopped gateway


def test_apply_refuses_a_kiro_crew_loaded_from_outside_the_venv(tmp_path: Path) -> None:
    inst = Install(tmp_path, "0.12.0")
    shutil.rmtree(inst.site / "kiro_crew")
    clone = tmp_path / "clone" / "src"
    Install._write_package(clone)
    (inst.site / "kirocrew-editable.pth").write_text(f"{clone}\n")

    result = inst.run("apply")

    assert result.returncode == 1
    assert "outside the venv" in result.stderr
    assert (clone / REL).read_text() == STOCK


@pytest.mark.parametrize("via_link", [False, True])
def test_apply_and_revert_refuse_while_a_process_of_the_venv_runs(tmp_path: Path, via_link: bool) -> None:
    """A gateway on another port or data home: `kirocrew status` says "not
    running", but a process runs an executable of this venv, also when it was
    started through the managed crew-venv-current link."""
    inst = Install(tmp_path, "0.12.0")
    bindir = inst.venv / "bin"
    if via_link:
        link = inst.venv.parent / "crew-venv-current"
        link.symlink_to(inst.venv)
        bindir = link / "bin"
    proc = subprocess.Popen([str(bindir / "python"), "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
    try:
        refused = inst.run("apply")
        assert refused.returncode == 1
        assert "processes of this install" in refused.stderr
        assert inst.contents() == inst.stock()
    finally:
        proc.stdin.close()
        proc.wait(timeout=30)

    assert inst.run("apply").returncode == 0


@AS_ROOT
def test_a_failed_restore_copy_leaves_the_file_whole(tmp_path: Path) -> None:
    """The patch fails after changing both files and one backup copy cannot be
    read: the other file is restored, the unreadable one is left whole as it
    was (never cut short), no temporary file stays, and revert finishes the job."""
    inst = Install(tmp_path, "0.12.0")
    backup2 = inst.backup / "files" / REL2
    real = shutil.which("patch")
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    fake = bindir / "patch"
    fake.write_text(
        "#!/bin/bash\n"
        f'for a in "$@"; do [ "$a" = --dry-run ] && exec {real} "$@"; done\n'
        f'{real} "$@" || exit 1\n'
        f"chmod 000 {backup2}\n"
        "exit 1\n"
    )
    fake.chmod(0o755)
    inst.path = f"{bindir}:{inst.path}"

    result = inst.run("apply")

    assert result.returncode == 1
    assert "core-patch revert" in result.stderr
    assert inst.contents() == {REL: STOCK, REL2: FILES[REL2][1]}
    assert not list(inst.target.parent.glob("*.ire-restore.*"))

    backup2.chmod(0o644)
    inst.path = "/usr/bin:/bin:/usr/sbin:/sbin"
    assert inst.run("revert").returncode == 0
    assert inst.contents() == inst.stock()

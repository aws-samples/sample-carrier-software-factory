"""#675: `carrier kiro-key [NAME]` (the bash carrier, so the release zip's carrier has it too) copies the own gateway's KIRO_API_KEY line into the factory
home's `.env` (0600), restarts the factory gateway, and never prints the key.

Each test makes a HOME of its own with a factory home on disk and runs `carrier` as the console
script does (`python -m carrier`). The home keeps a fake `install.sh` that only notes what it was
asked, so the restart is seen without a gateway. The person's terminal is a pty on stdin.
"""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1] / "src"
REPO_COPY = Path(__file__).resolve().parents[2] / "apps" / "issue-radar-ee" / "carrier"
KEY = "ksk_NEVER-PRINT-THIS-0123456789abcdef"

FAKE_INSTALL = """#!/bin/bash
# carrier-capability: graceful-stop
echo "$*" >> "$(dirname "$0")/asked"
echo "Restarting the gateway."
"""


# #758: not 5490, the port of a factory gateway this machine may run: carrier now refuses to
# restart a gateway of another home on the port.
def _home(root: Path, name: str = "kirocrew-factory", port: int = 59490) -> Path:
    h = root / name
    (h / "apps" / "issue-radar-ee" / "data" / "package").mkdir(parents=True)
    (h / ".ir-ee-factory").write_text("")
    (h / "carrier" / "ee").mkdir(parents=True)
    (h / "carrier" / "ee" / "install.sh").write_text(FAKE_INSTALL)
    reg = root / ".issue-radar-ee" / "factories"
    reg.parent.mkdir(exist_ok=True)
    with reg.open("a") as f:
        f.write(f"{h}\t{port}\n")
    return h


def _own_env(root: Path, text: str) -> Path:
    env = root / ".kiro" / "crew" / ".env"
    env.parent.mkdir(parents=True, exist_ok=True)
    env.write_text(text)
    env.chmod(0o600)
    return env


def _carrier(root: Path, *args: str, terminal: bool = True, bash: bool = False) -> subprocess.CompletedProcess[str]:
    """`python -m carrier`, or with `bash` the release zip's bash carrier (review of !728)."""
    env = {"HOME": str(root), "PATH": os.environ["PATH"], "PYTHONPATH": str(PKG), "USER": "p"}
    cmd = ["bash", str(REPO_COPY)] if bash else [sys.executable, "-m", "carrier"]
    master, slave = os.openpty() if terminal else (None, None)
    try:
        return subprocess.run([*cmd, "kiro-key", *args], capture_output=True,
                              text=True, env=env, timeout=60,
                              stdin=slave if terminal else subprocess.DEVNULL)
    finally:
        if terminal:
            os.close(master)
            os.close(slave)


def _asked(home: Path) -> list[str]:
    f = home / "carrier" / "ee" / "asked"
    return f.read_text().splitlines() if f.exists() else []


@pytest.mark.parametrize("bash", [False, True], ids=["carrier-cli", "release-zip-bash"])
def test_a_home_on_an_api_key_gets_the_line_at_0600_and_a_restart_and_the_key_is_in_no_output(tmp_path: Path, bash):
    home = _home(tmp_path)
    _own_env(tmp_path, f"OTHER=1\nKIRO_API_KEY={KEY}\n")
    (home / ".env").write_text("KEEP=me\nKIRO_API_KEY=old-key\n")
    (home / ".env").chmod(0o644)
    r = _carrier(tmp_path, "kirocrew-factory", bash=bash)
    assert r.returncode == 0, r.stderr
    dest = home / ".env"
    assert dest.read_text() == f"KEEP=me\nKIRO_API_KEY={KEY}\n"
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    assert _asked(home) == [f"factory restart --home {home}"]
    assert KEY not in r.stdout + r.stderr
    assert "mode 0600, the key not shown" in r.stderr and "restarting kirocrew-factory" in r.stderr
    assert not [p for p in home.iterdir() if p.name.startswith(".env.")]  # no temporary file left


def test_with_one_factory_the_name_may_be_left_out_and_a_new_env_is_made_0600(tmp_path: Path):
    home = _home(tmp_path)
    _own_env(tmp_path, f"export KIRO_API_KEY='{KEY}'\n")
    r = _carrier(tmp_path)
    assert r.returncode == 0, r.stderr
    assert (home / ".env").read_text() == f"export KIRO_API_KEY='{KEY}'\n"
    assert stat.S_IMODE((home / ".env").stat().st_mode) == 0o600
    assert len(_asked(home)) == 1 and KEY not in r.stdout + r.stderr


@pytest.mark.parametrize("bash", [False, True], ids=["carrier-cli", "release-zip-bash"])
def test_with_no_terminal_nothing_is_read_or_changed_and_the_line_for_the_person_is_given(tmp_path: Path, bash):
    home = _home(tmp_path)
    _own_env(tmp_path, f"KIRO_API_KEY={KEY}\n")
    r = _carrier(tmp_path, "kirocrew-factory", terminal=False, bash=bash)
    assert r.returncode == 1
    assert "runs only in your own terminal" in r.stderr and "carrier kiro-key kirocrew-factory" in r.stderr
    assert not (home / ".env").exists() and _asked(home) == []
    assert KEY not in r.stdout + r.stderr


@pytest.mark.parametrize("own", [None, "OTHER=1\n", "KIRO_API_KEY=\n"])
def test_an_own_gateway_with_no_key_line_changes_nothing_and_names_the_factorys_own_sign_in(tmp_path: Path, own):
    home = _home(tmp_path)
    if own is not None:
        _own_env(tmp_path, own)
    r = _carrier(tmp_path, "kirocrew-factory")
    assert r.returncode == 1
    assert "no KIRO_API_KEY line" in r.stderr
    assert "Settings -> Agent Harness -> Kiro Agent -> Kiro sign-in" in r.stderr
    assert "carrier open kirocrew-factory" in r.stderr and "kiro-cli login" not in r.stderr
    assert not (home / ".env").exists() and _asked(home) == []


def test_an_unknown_name_or_an_option_is_refused_and_nothing_changes(tmp_path: Path):
    home = _home(tmp_path)
    _own_env(tmp_path, f"KIRO_API_KEY={KEY}\n")
    r = _carrier(tmp_path, "nosuch")
    assert r.returncode == 1 and "no factory named nosuch" in r.stderr
    r = _carrier(tmp_path, "--force")
    assert r.returncode == 2 and "usage: carrier kiro-key [NAME]" in r.stderr
    assert not (home / ".env").exists() and _asked(home) == []

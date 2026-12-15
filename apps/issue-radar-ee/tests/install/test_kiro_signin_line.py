"""#675: the install's closing lines name `carrier kiro-key` when the own gateway signs in with
a Kiro API key, and never `kiro-cli login` then.

The function runs on its own, from install.sh's text, with a fake `kiro-cli` on PATH, so the
test needs no gateway and reads no key.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

INSTALL = Path(__file__).resolve().parents[2] / "install.sh"


def _func(name: str) -> str:
    m = re.search(rf"(?ms)^({name}\(\) \{{.*?^\}}$)", INSTALL.read_text())
    assert m, f"no {name} in install.sh"
    return m.group(0)


def _line(tmp_path: Path, codes: str, whoami: str | None) -> str:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if whoami is not None:
        fake = bin_dir / "kiro-cli"
        fake.write_text(f'#!/bin/sh\n[ "$1" = whoami ] && echo "{whoami}"\n')
        fake.chmod(0o755)
    prog = _func("fy_kiro_signin_line") + '\nFY_SETTLED_CODES=$1\nfy_kiro_signin_line carrier kirocrew-factory\n'
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}
    r = subprocess.run(["bash", "-c", prog, "_", codes], capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_an_own_gateway_on_an_api_key_gets_the_one_carrier_command_and_no_kiro_cli_login(tmp_path: Path):
    out = _line(tmp_path, "agent_not_ready\nno_binding", "Authenticated with API key")
    assert "in your own terminal, run: carrier kiro-key kirocrew-factory" in out
    assert "kiro-cli login" not in out


@pytest.mark.parametrize("whoami", ["Logged in with Builder ID", "Not logged in", None])
def test_another_sign_in_gets_the_factorys_own_sign_in(tmp_path: Path, whoami):
    out = _line(tmp_path, "agent_not_ready", whoami)
    assert "carrier open kirocrew-factory" in out
    assert "Settings -> Agent Harness -> Kiro Agent -> Kiro sign-in" in out
    assert "then: carrier restart kirocrew-factory" in out and "kiro-key" not in out


def test_a_factory_gateway_that_runs_agents_gets_no_sign_in_line(tmp_path: Path):
    assert _line(tmp_path, "no_binding", "Authenticated with API key") == ""
    other = tmp_path / "never-answered"
    other.mkdir()
    assert _line(other, "", None) == ""


def test_the_install_keeps_the_codes_for_the_line_and_the_wait_names_carrier_kiro_key():
    text = INSTALL.read_text()
    # Review of !728: every closing of `install.sh factory`, also the one that changes nothing.
    calls = re.findall(r"(?m)^\s+fy_next_steps$", text)
    assert len(calls) == 2
    assert text.count('FY_SETTLED_CODES=$(setup_settled) || FY_SETTLED_CODES=""') == len(calls)
    current = text.split('echo "the factory gateway runs with this bundle\'s app, tools and $FY_FC"')[1].split("return 0")[0]
    assert "FY_SETTLED_CODES=$(setup_settled)" in current and "fy_next_steps" in current
    steps = _func("fy_next_steps")
    assert 'fy_kiro_signin_line "$c" "$ref"' in steps
    settled = _func("setup_settled")
    assert "carrier kiro-key, in your own terminal" in settled
    assert "on this machine (kiro-cli login)" not in settled

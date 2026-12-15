"""#390: after `install.sh factory`, a crew's login shell finds the gateway's shims before the
real programs, on bash and on zsh, with no edit by the person; where it still does not, the
install's setup check prints the one line to add.
"""
from __future__ import annotations

import json
import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest
from test_factory import Factory, _newer_bundle, _service_files, _upgrade, factory  # noqa: F401 - the fixture


def _service_env(fy: Factory) -> dict[str, str]:
    (svc,) = _service_files(fy)
    if fy.system == "Darwin":
        return plistlib.loads(svc.read_bytes())["EnvironmentVariables"]
    env = {}
    for line in svc.read_text().splitlines():
        if line.startswith('Environment="'):
            k, _, v = line[len('Environment="'):-1].partition("=")
            env[k] = v
    return env


def _installed(fy: Factory) -> dict[str, str]:
    r = fy.factory("--home", str(fy.fy), "--port", str(fy.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    return _service_env(fy)


@pytest.mark.parametrize("shell,profile", [("bash", ".bash_profile"), ("zsh", ".zprofile")])
def test_a_crews_login_shell_finds_the_shims_first(factory: Factory, tmp_path: Path, shell: str, profile: str) -> None:
    program = shutil.which(shell)
    if program is None:
        pytest.skip(f"needs {shell}")
    env = _installed(factory)
    assert env["BASH_ENV"] == f"{factory.fy}/zdotdir/bash_env" and env["ZDOTDIR"] == f"{factory.fy}/zdotdir"
    # The person's own profile puts the real programs first, as a Linux desktop's does.
    (factory.home / profile).write_text('export PATH="/opt/real/bin:$PATH"\n')
    ee_home = tmp_path / "ee-home"  # IR_EE_HOME, which the app sets for its crews
    run_env = {"HOME": str(factory.home), "PATH": "/usr/bin:/bin", "BASH_ENV": env["BASH_ENV"],
               "ZDOTDIR": env["ZDOTDIR"], "IR_EE_HOME": str(ee_home)}
    out = subprocess.run([program, "-lc", 'echo "$PATH"'], capture_output=True, text=True, timeout=20,
                         env=run_env, cwd=str(factory.home)).stdout.strip().split(":")
    assert out[0] == str(ee_home / "bin"), out
    assert "/opt/real/bin" in out  # the person's profile still ran
    if shell != "bash":
        return
    # A bash started from that bash does not add them again (macOS path_helper moves them).
    again = subprocess.run([program, "-lc", f'{program} -lc \'echo "$PATH"\''], capture_output=True, text=True,
                           timeout=20, env=run_env, cwd=str(factory.home)).stdout.strip().split(":")
    assert again.count(str(ee_home / "bin")) == 1, again


@pytest.mark.parametrize("shell,where", [("/bin/bash", "~/.bash_profile"), ("/bin/zsh", "~/.zprofile"),
                                         ("/usr/bin/fish", "the login profile of /usr/bin/fish")])
def test_the_setup_check_prints_the_line_to_add_when_the_shell_still_finds_the_real_programs(
        factory: Factory, shell: str, where: str) -> None:
    _installed(factory)
    (factory.fy / "setup-check.json").write_text(json.dumps({
        "ok": False,
        "problems": [{"code": "shims_not_first_in_login_shell", "message": f"a login shell ({shell}) finds the real programs first"}],
        "shims": {"dir": "/x/bin", "login_shell": {"checked": True, "shell": shell, "shims_first": False}},
    }))
    # The install ends with this same setup check (setup_check); `check --home` reads it again.
    r = factory.sh_env({}, "check", "--home", str(factory.fy))
    assert f"    add this line at the end of {where}, then restart the gateway:" in r.stdout, r.stdout + r.stderr
    assert '    export PATH="${IR_EE_HOME:-$HOME/.issue-radar-ee}/bin:$PATH"' in r.stdout, r.stdout


def test_an_upgrade_writes_the_bash_env_its_service_names(factory: Factory) -> None:
    """Review of !403: a home made before #390 has no bash_env; the upgrade writes the service
    with BASH_ENV, so it writes the file too."""
    _installed(factory)
    (factory.fy / "zdotdir" / "bash_env").unlink()
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _service_env(factory)["BASH_ENV"] == f"{factory.fy}/zdotdir/bash_env"
    assert "IR_EE_HOME/bin" in (factory.fy / "zdotdir" / "bash_env").read_text()


def test_the_setup_check_of_an_added_gateway_is_all_green_with_one_as_expected_line(factory: Factory) -> None:
    """#518: an added gateway's normal state is no warning: `check` says all green and one line."""
    _installed(factory)
    detail = "This gateway does not triage or merge: another gateway of this factory does."
    (factory.fy / "setup-check.json").write_text(json.dumps({
        "ok": True, "problems": [], "warnings": [],
        "as_expected": [{"code": "added_gateway", "detail": detail, "codes": ["triager_off", "merger_off"],
                         "lines": []}],
    }))
    r = factory.sh_env({}, "check", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "setup check: all green" in r.stdout, r.stdout
    assert f"as expected: {detail} (triager_off, merger_off)" in r.stdout.splitlines(), r.stdout

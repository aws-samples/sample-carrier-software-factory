"""#383: a start file written again keeps the PATH it records.

On 2026-11-24 `install.sh sandbox upgrade` wrote the PATH of the person who ran it into the
factory gateway's LaunchAgent; its first glab was that person's wrapper, which unsets
GITLAB_TOKEN, and every crew's glab reached GitLab with no token. Only a start file written
the first time takes the caller's PATH; --new-path takes it again and prints both values.

The writers are run on their own, from install.sh's text, so the test needs neither launchd
nor systemd.
"""

from __future__ import annotations

import plistlib
import re
import subprocess
from pathlib import Path

INSTALL = Path(__file__).resolve().parents[2] / "install.sh"
VENV = "/h/fy-core/.venv"


def _funcs(*names: str) -> str:
    text = INSTALL.read_text()
    out = []
    for name in names:
        m = re.search(rf"(?ms)^({name}\(\) \{{.*?^\}}$)", text) or re.search(rf"(?m)^{name}\(\) \{{.*\}}$", text)
        assert m, f"no {name} in install.sh"
        out.append(m.group(0))
    return "\n".join(out)


PRELUDE = (
    'die() { echo "install.sh: $*" >&2; exit 1; }\n'
    + _funcs("xml_escape", "xml_unescape", "sd_quote", "sd_path", "sb_start_path", "fy_write_plist", "fy_write_unit")
    + "\n"
    # fy_command as install.sh builds it: the core's bin/ in front of SB_PATH.
    + 'fy_command() { FY_ENV=("PATH=$VENV/bin:$SB_PATH" "KIROCREW_HOME=$SB"); FY_CMD=(/bin/true); }\n'
    + 'fy_label() { echo issue-radar-ee.factory.test; }\n'
    + 'fy_write_launcher() { :; }\n'  # #384's <home>/bin/kirocrew: not what these tests look at
)


def _write(kind: str, file: Path, path: str, new_path: bool = False) -> subprocess.CompletedProcess[str]:
    prog = (PRELUDE + f'fy_plist() {{ echo "{file}"; }}\nfy_unit_file() {{ echo "{file}"; }}\n'
            f'SB=/h/fy\nVENV={VENV}\nHOME=/h\nNEW_PATH={int(new_path)}\nSB_PATH="$1"\n'
            f'fy_write_{kind}\necho "after: $SB_PATH"\n')
    r = subprocess.run(["bash", "-c", prog, "_", path], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _plist_path(file: Path) -> str:
    return plistlib.loads(file.read_bytes())["EnvironmentVariables"]["PATH"]


def _unit_path(file: Path) -> str:
    line = next(x for x in file.read_text().splitlines() if x.startswith('Environment="PATH='))
    return line[len('Environment="PATH='):-1]


def test_an_upgrade_from_another_shell_keeps_the_launchagents_path(tmp_path: Path) -> None:
    plist = tmp_path / "LaunchAgents" / "fy.plist"
    first = _write("plist", plist, "/opt/homebrew/bin:/usr/bin:/bin")
    assert _plist_path(plist) == f"{VENV}/bin:/opt/homebrew/bin:/usr/bin:/bin"
    assert "PATH of the gateway" not in first.stdout  # a first write says nothing about PATH
    # A person's shell with their own glab wrapper first.
    again = _write("plist", plist, "/Users/me/.local/bin:/opt/homebrew/bin:/usr/bin:/bin")
    assert _plist_path(plist) == f"{VENV}/bin:/opt/homebrew/bin:/usr/bin:/bin"
    assert f"PATH of the gateway: kept from {plist} (--new-path takes this shell's)" in again.stdout
    # The writer's own SB_PATH is local: the rest of the run keeps the caller's.
    assert "after: /Users/me/.local/bin:" in again.stdout


def test_new_path_takes_this_shells_path_and_prints_both(tmp_path: Path) -> None:
    plist = tmp_path / "fy.plist"
    _write("plist", plist, "/usr/bin:/bin")
    r = _write("plist", plist, "/usr/local/bin:/usr/bin:/bin", new_path=True)
    assert _plist_path(plist) == f"{VENV}/bin:/usr/local/bin:/usr/bin:/bin"
    assert "PATH of the gateway (--new-path): was /usr/bin:/bin" in r.stdout
    assert "PATH of the gateway (--new-path): now /usr/local/bin:/usr/bin:/bin" in r.stdout


def test_the_systemd_unit_keeps_its_path_too(tmp_path: Path) -> None:
    unit = tmp_path / "fy.service"
    _write("unit", unit, "/srv/50%/bin:/usr/bin:/bin")
    assert _unit_path(unit) == f"{VENV}/bin:/srv/50%%/bin:/usr/bin:/bin"
    r = _write("unit", unit, "/home/me/.local/bin:/usr/bin:/bin")
    # Kept as written: no second core bin/ in front, the % read back from its escape.
    assert _unit_path(unit) == f"{VENV}/bin:/srv/50%%/bin:/usr/bin:/bin"
    assert "kept from" in r.stdout


def test_the_sandboxs_launchagent_path_is_read_back_with_its_escapes(tmp_path: Path) -> None:
    plist = tmp_path / "sb.plist"
    plist.write_text("<dict>\n    <key>PATH</key><string>/a&amp;b/bin:/usr/bin</string>\n</dict>\n")
    prog = PRELUDE + f'NEW_PATH=0\nSB_PATH=/x:/usr/bin\nsb_start_path "{plist}" ""\necho "now: $SB_PATH"\n'
    r = subprocess.run(["bash", "-c", prog], capture_output=True, text=True)
    assert r.returncode == 0 and "now: /a&b/bin:/usr/bin" in r.stdout, r.stdout + r.stderr


def test_new_path_is_refused_where_nothing_is_written(tmp_path: Path) -> None:
    # #382: `install.sh sandbox` is gone; its refusal is tested in test_factory_convert.py.
    for argv in (["factory", "restart", "--new-path"], ["factory", "stop", "--new-path"]):
        r = subprocess.run(["bash", str(INSTALL), *argv], capture_output=True, text=True,
                           env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
        assert r.returncode == 2, (argv, r.stdout, r.stderr)


def test_an_upgrade_does_not_roll_back_on_the_glab_start_check() -> None:
    """The review of 4f6591f8: the start check runs on its own thread, so its code could appear
    only after an upgrade, and verify rolled back the upgrade that was meant to repair it."""
    prog = _funcs("fy_new_problems") + '\nfy_new_problems "$1" "$2"\n'

    def new(before: str, after: str) -> str:
        r = subprocess.run(["bash", "-c", prog, "_", before, after], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    assert new("no_binding", "no_binding\nglab_token_dropped\ngateway_stopped") == ""
    assert new("no_binding", "glab_token_dropped\nroles_invalid\ngit_missing") == "git_missing,roles_invalid"
    assert new("", "") == ""


def test_the_agent_wait_goes_on_when_only_the_glab_check_is_new() -> None:
    """The review of 6d3ac08e: setup_settled stopped waiting for the agent engine as soon as
    glab_token_dropped appeared, and the verify then rolled the upgrade back on agent_not_ready."""
    prog = (_funcs("fy_new_problems", "setup_settled") + "\n"
            'C=$1\nfy_problems() { echo read >>"$C"; '
            'if [ "$(wc -l <"$C")" -lt 3 ]; then printf "agent_not_ready\\nglab_token_dropped\\nno_binding\\n"; '
            'else printf "glab_token_dropped\\nno_binding\\n"; fi; }\n'
            'IR_EE_CHECK_POLL=0\nafter=$(setup_settled "no_binding")\n'
            'printf "%s\\n" "$after" | paste -sd, -\nfy_new_problems "no_binding" "$after"\n')

    import tempfile

    with tempfile.NamedTemporaryFile() as count:
        r = subprocess.run(["bash", "-c", prog, "_", count.name], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    settled, new = (r.stdout.splitlines() + ["", ""])[:2]
    assert settled == "glab_token_dropped,no_binding" and new == "", r.stdout

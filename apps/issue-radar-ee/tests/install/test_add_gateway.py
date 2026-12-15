"""T22c, #568: `deploy/beta-instance/add-gateway.sh` brings up gateway B.

Run: uv run --no-project --with pytest pytest tests/install

Since #568 there is no gateway-wide triager or merger switch: each repository B gets from the
bundle arrives with merging and triage off, so the script writes no switch file and checks
after the apply that B merges no repository. The script needs root and systemd, so this
checks its order as written.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "beta-instance" / "add-gateway.sh"
MERGES_STEP = 'step "gateway $NAME merges no repository (the first gateway triages and merges)"'


def _lines() -> list[str]:
    return SCRIPT.read_text(encoding="utf-8").splitlines()


def _first(pattern: str, lines: list[str]) -> int:
    hits = [i for i, line in enumerate(lines) if re.search(pattern, line)]
    assert hits, f"no line matches {pattern!r} in {SCRIPT.name}"
    return hits[0]


def test_no_gateway_wide_switch_is_written_and_b_is_checked_after_the_apply() -> None:
    lines = _lines()
    code = [line for line in lines if not line.lstrip().startswith("#")]
    assert not [line for line in code if "gateway-switches.json" in line or re.search(r"gateway (triager|merger)", line)]
    check = _first(re.escape(MERGES_STEP), code)
    assert _first(r'"\$EECFG" apply', code) < check
    assert "merges: 0 repositories" in "\n".join(code[check:check + 8])


# --- the wait before ee-config (the script asked for the token too early) ---

def _functions() -> str:
    """`wait_ready`, `main_pid` and `same_process` as the script has them."""
    lines = _lines()
    start = lines.index("wait_ready() {")
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("same_process() {"))
    end = next(i for i in range(end, len(lines)) if lines[i] == "}")
    return "\n".join(lines[start:end + 1])


def _stubs(tmp_path: Path, token_after: int, pid: str = "4242") -> Path:
    """curl says healthy at once; `kirocrew token` gives a link from call `token_after` on."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    link = "http://127.0.0.1:5477/?token=SECRETVALUE"
    scripts = {
        "curl": 'echo \'{"ok": true}\'\n',
        "kirocrew": (f'n=$(cat "{tmp_path}/calls" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "{tmp_path}/calls"\n'
                     f'[ $n -ge {token_after} ] || {{ echo "no token yet" >&2; exit 1; }}\necho "Open: {link}"\n'),
        "systemctl": f'case "$1" in show) cat "{tmp_path}/pid" ;; is-active) echo active ;; esac\n',
        "journalctl": "exit 0\n",
    }
    for name, body in scripts.items():
        f = bin_dir / name
        f.write_text("#!/bin/bash\n" + body, encoding="utf-8")
        f.chmod(0o755)
    (tmp_path / "pid").write_text(pid + "\n", encoding="utf-8")
    return bin_dir


def _run(tmp_path: Path, bin_dir: Path, body: str, secs: int = 5) -> subprocess.CompletedProcess[str]:
    prelude = (f'set -euo pipefail\nPATH="{bin_dir}:$PATH"\nKC="{bin_dir}/kirocrew"\nREADY_SECS={secs}\nREADY_STEP=0\n'
               'fail() { echo "add-gateway: $*" >&2; exit 1; }\nas_b() { "$@"; }\n')
    return subprocess.run(["bash", "-c", prelude + _functions() + "\n" + body], capture_output=True, text=True,
                          timeout=60, check=False)


def test_the_script_waits_for_the_token_before_every_ee_config_call() -> None:
    code = [line for line in _lines() if not line.lstrip().startswith("#")]
    b_ready = _first(r'wait_ready "\$UNIT" "\$PORT" as_b', code)
    a_ready = _first(r'wait_ready kirocrew-ee\.service "\$A_PORT" as_user', code)
    calls = [i for i, line in enumerate(code) if re.search(r'bash "\$EECFG" ', line)]
    assert calls and min(calls) > b_ready > a_ready
    assert _first(r'systemctl enable --now "\$UNIT"', code) < b_ready
    assert _first(r"systemctl start kirocrew-ee\.service$", code) < a_ready
    # Health alone is not the wait any more: no loop in the script breaks on /api/health.
    assert not [line for line in code if "api/health" in line and "break" in line]


def test_wait_ready_returns_when_the_token_is_there_and_never_prints_it(tmp_path: Path) -> None:
    r = _run(tmp_path, _stubs(tmp_path, token_after=3), 'wait_ready kirocrew-ee-b.service 5477 as_b')
    assert r.returncode == 0, r.stderr
    assert "kirocrew-ee-b.service: ready for ee-config after" in r.stdout
    assert (tmp_path / "calls").read_text().strip() == "3"  # healthy from the first try, the token from the third
    assert "SECRETVALUE" not in r.stdout + r.stderr


def test_wait_ready_gives_up_at_the_limit_and_names_what_it_waited_for(tmp_path: Path) -> None:
    r = _run(tmp_path, _stubs(tmp_path, token_after=10**9), 'wait_ready kirocrew-ee-b.service 5477 as_b; echo after',
             secs=1)
    assert r.returncode == 1 and "after" not in r.stdout
    assert ("kirocrew-ee-b.service on 127.0.0.1:5477 was not ready for ee-config within 1 s: /api/health ok: yes, "
            "a sign-in link from 'kirocrew token --port 5477': no") in r.stderr
    assert "run the same command again" in r.stderr


def test_a_gateway_that_was_started_again_stops_the_run_by_name(tmp_path: Path) -> None:
    bin_dir = _stubs(tmp_path, token_after=1)
    same = _run(tmp_path, bin_dir, 'same_process kirocrew-ee.service 4242 "during \'ee-config apply\'"; echo went-on')
    assert same.returncode == 0 and "went-on" in same.stdout
    (tmp_path / "pid").write_text("5151\n", encoding="utf-8")
    r = _run(tmp_path, bin_dir, 'same_process kirocrew-ee.service 4242 "during \'ee-config apply\'"; echo went-on')
    assert r.returncode == 1 and "went-on" not in r.stdout
    assert "kirocrew-ee.service restarted during 'ee-config apply' (its process was 4242, now 5151)" in r.stderr
    (tmp_path / "pid").write_text("0\n", encoding="utf-8")  # between two starts systemd reports 0
    assert _run(tmp_path, bin_dir, 'same_process kirocrew-ee.service 0 "x"').returncode == 1


def test_the_bundle_brings_new_repositories_off_and_leaves_bs_own_as_set() -> None:
    """Review of !611: a bundle says each repository's merging and triage as the first gateway
    has them (a move keeps them so). Before B applies it, a repository B has not got yet is
    written off, and one B has loses both keys, so a rerun keeps what a person set on B."""
    import re
    import subprocess

    code = SCRIPT.read_text(encoding="utf-8")
    prog = re.search(r"OFF_AWK='(.*?)'\n", code, re.S).group(1)
    bundle = ("version: 1\nbindings:\n- id: calc\n  forge: stand\n  merger_off: false\n  triager_off: false\n"
              "  settings:\n    crew_idle_secs: 60\n- id: site\n  forge: stand\n  merger_off: false\n"
              "  triager_off: true\n")
    out = subprocess.run(["awk", "-v", "have= site ", prog], input=bundle, capture_output=True, text=True, check=True).stdout
    assert out == ("version: 1\nbindings:\n- id: calc\n  forge: stand\n  merger_off: true\n  triager_off: true\n"
                   "  settings:\n    crew_idle_secs: 60\n- id: site\n  forge: stand\n")
    assert code.index("OFF_AWK=") < code.index('"$EECFG" apply "$BUNDLE"')

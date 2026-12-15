"""#725: install.sh reads the pid of the last background job only where bash 4.2 allows it.

Bash 4.2 (Amazon Linux 2) calls `$!` unbound under `set -u` until the shell started a job, also
as `${!:-}` or `${!-}`: `carrier stop` and `carrier restart` then ended with "$!: unbound
variable" after the factory was told to stop, and left the gateway running. Bash 5 reads it
empty, and CI's image has bash 5, so this test reads the script's text instead of running it on
bash 4.2. A `$!` is allowed right after a background job (an `&` on its line or the line
before) and in `fy_last_pid`, which turns `-u` off for that one read.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

INSTALL = Path(__file__).resolve().parents[2] / "install.sh"
# `${!` followed by a modifier, or closed at once: `${!:-}`, `${!-}`, `${!}`. `${!name...}` is
# indirect expansion of a variable, a different thing.
MODIFIED = re.compile(r"\$\{!(?:[:\-+=?#%}])")
# A plain `$!`, not inside a `${!...}`.
PLAIN = re.compile(r"(?<!\{)\$!")
BACKGROUND = re.compile(r"(^|[^&])&\s*($|[^&>])")


def offending(text: str) -> list[str]:
    lines = text.splitlines()
    bad = []
    for i, line in enumerate(lines):
        code = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
        if not code:
            continue
        if MODIFIED.search(code):
            bad.append(f"install.sh:{i + 1}: {line.strip()}")
            continue
        if not PLAIN.search(code):
            continue
        before = lines[i - 1].split("#", 1)[0] if i else ""
        if BACKGROUND.search(code) or BACKGROUND.search(before) or "set +u;" in code:
            continue
        bad.append(f"install.sh:{i + 1}: {line.strip()}")
    return bad


def test_no_read_of_the_last_job_pid_that_bash_4_2_refuses():
    bad = offending(INSTALL.read_text(encoding="utf-8"))
    assert not bad, ("bash 4.2 ends a `set -u` script at a `$!` read before any background job "
                     "(\"$!: unbound variable\", #725); read it with fy_last_pid:\n  " + "\n  ".join(bad))


def test_the_check_finds_the_reads_bash_4_2_refuses():
    """The check itself: the form that failed on Amazon Linux 2, and the forms that work."""
    assert offending('  FY_GS_JOB=started FY_GS_PREV=${!:-}\n')
    assert offending('x=${!-}\n') and offending('x=${!}\n')
    assert offending('  if [ "$!" = 1 ]; then :; fi\n')
    assert not offending('  fy_gs_wait "$verb" &\n  FY_GS_JOB=$!\n')
    assert not offending('  sleep 1 & pid=$!\n')
    assert not offending('  [ -z "${!v:-}" ] || SB_ENV+=("$v=${!v}")\n')  # indirect expansion
    assert not offending('  set +u; FY_LAST_PID=$!\n')
    assert offending('  a && b\n  x=$!\n')  # `&&` starts no job


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_fy_last_pid_reads_empty_before_a_job_and_keeps_set_u():
    """On this machine's bash: empty before any job, the job's pid after one, and `-u` as it was."""
    src = INSTALL.read_text(encoding="utf-8")
    start = src.index("fy_last_pid() {")
    body = src[start:src.index("\n}\n", start) + 3]
    script = body + (
        'set -u; fy_last_pid; echo "first=[$FY_LAST_PID]"; case $- in *u*) echo u-on;; esac\n'
        'sleep 0 & p=$!; wait; fy_last_pid; [ "$FY_LAST_PID" = "$p" ] && echo same\n'
        'set +u; fy_last_pid; case $- in *u*) echo u-on-again;; *) echo u-off;; esac\n')
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["first=[]", "u-on", "same", "u-off"]

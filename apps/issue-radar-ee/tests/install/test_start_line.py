"""#684: the line `install.sh` prints when it starts the factory gateway as a process of its own
(`fy_wait_up`) names the pid when there is one, and leaves the pid part out when there is none,
never an empty "(pid )". The function runs alone, with the calls around it stubbed."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

INSTALL = Path(__file__).resolve().parents[2] / "install.sh"


def _function(name: str) -> str:
    text = INSTALL.read_text(encoding="utf-8")
    m = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.S | re.M)
    assert m, f"{name} is not in install.sh"
    return m.group(0)


def _start_line(pid: str) -> str:
    script = "\n".join([
        "set -euo pipefail",
        "fy_system() { echo plain; }",
        f"fy_service_pid() {{ {'echo ' + pid if pid else ':'}; }}",
        "curl() { echo '{\"ok\": true}'; }",
        "port_listen_addrs() { echo 127.0.0.1:4100; }",
        "fy_service_stop() { :; }",
        "die() { echo \"die: $*\" >&2; exit 1; }",
        "SB_PORT=4100 SB=/nowhere",
        _function("fy_wait_up"),
        "fy_wait_up",
    ])
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout.splitlines()[0]


@pytest.mark.parametrize("pid", ["4242", ""])
def test_the_start_line_names_the_pid_or_leaves_it_out(pid: str) -> None:
    line = _start_line(pid)
    assert "(pid )" not in line
    if pid:
        assert line.startswith("started the factory gateway as a process of its own (pid 4242); waiting up to ")
    else:
        assert line.startswith("started the factory gateway as a process of its own; waiting up to ")

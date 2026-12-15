"""#489: a run of tests/install leaves no stub gateway behind, whether it passes, fails or is
cut off by SIGTERM (gateways.py)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_core_patch import pytestmark  # noqa: F401 - same skip rule

HERE = Path(__file__).resolve().parent

INNER = r'''
from pathlib import Path
from test_factory import _gateway_pid, _installed, factory  # noqa: F401 - the fixture

def test_a_gateway(factory):
    _installed(factory)
    Path(PID_FILE).write_text(str(_gateway_pid(factory)))
    if END == "fail":
        assert False, "a failing test"
    if END == "sigterm":
        import time
        time.sleep(300)
'''


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # A killed gateway not yet reaped by its new parent is a zombie: it no longer runs.
    stat = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(stat) and not stat.startswith("Z")


@pytest.mark.parametrize("end", ["pass", "fail", "sigterm"])
def test_a_run_leaves_no_gateway_whether_it_passes_fails_or_is_cut_off(tmp_path: Path, end: str) -> None:
    pid_file = tmp_path / "gateway.pid"
    inner = tmp_path / "test_inner.py"
    inner.write_text(f"PID_FILE = {str(pid_file)!r}\nEND = {end!r}\n" + INNER)
    env = {**os.environ, "PYTHONPATH": str(HERE), "IR_EE_TEST_SYSTEMS": "Linux"}
    env.pop("IR_EE_TEST_GATEWAYS", None)  # a run of its own, as a crew's run is
    env.pop("PYTEST_XDIST_WORKER", None)
    run = subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "gateways",
                            "--rootdir", str(tmp_path), "--basetemp", str(tmp_path / "t"), str(inner)],
                           cwd=tmp_path, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    pid = 0
    try:
        if end == "sigterm":
            for _ in range(600):
                if pid_file.exists() and pid_file.read_text():
                    break
                assert run.poll() is None, run.stdout.read()
                time.sleep(0.1)
            run.send_signal(signal.SIGTERM)
        out = run.communicate(timeout=120)[0]
        pid = int(pid_file.read_text())
        rc = {"pass": 0, "fail": 1, "sigterm": -signal.SIGTERM}[end]
        assert run.returncode == rc, out
        assert _alive(pid) is False, f"gateway {pid} still runs after the run ended ({end})\n{out}"
    finally:
        run.kill()
        if pid and _alive(pid):
            os.killpg(pid, signal.SIGKILL)

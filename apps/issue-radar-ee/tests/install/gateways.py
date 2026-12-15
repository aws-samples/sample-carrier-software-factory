"""#489: no stub gateway of tests/install outlives the run that started it.

Each stub gateway (sandbox_kit.STUB, `kirocrew gateway`) holds an exclusive lock on a file
named by its pid, in the folder of its test (`held_dir`), for as long as it runs. The lock is
the proof that the pid is still that gateway: once the gateway ends the lock is free, and a pid
whose lock is free is never signalled, since another process may have it by now. So a stop
goes by the recorded pids and never by a process's name: nothing of another run or of a real
gateway is touched.

Three places stop them: the `factory` fixture's teardown (its own folder), the end of the
session (a worker's own folders; the first process, every folder of the run), and a SIGTERM or SIGHUP to the run (every folder of the run, then the signal goes on
as before, so the run still ends by it). The run's folders are under one directory named by
IR_EE_TEST_GATEWAYS, which the first pytest process of a run makes and its xdist workers
inherit. A SIGKILL to the run cannot be caught; nothing stops what it leaves.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import shutil
import signal
import tempfile
import time
from pathlib import Path

ENV = "IR_EE_TEST_GATEWAYS"
_owner: list[str] = []      # the run directory this process made (and removes at the end)
_caught: list[int] = []     # the signal that cut the run off, sent again once all is stopped
_mine: list[Path] = []      # the folders of this process's tests


def held_dir(root: Path) -> Path:
    """Where the gateways of the test in `root` hold their locks: in the run's directory when
    pytest made one, else in `root`."""
    run = os.environ.get(ENV)
    held = Path(run) / hashlib.sha256(str(root).encode()).hexdigest()[:16] if run else root / "test-gateways"
    if held not in _mine:
        _mine.append(held)
    return held


def _held(lock) -> bool:
    try:
        # Shared: two stops at once do not take each other for a gateway; the gateway's
        # exclusive lock is what makes this fail.
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    fcntl.flock(lock, fcntl.LOCK_UN)
    return False


def stop(held: Path) -> None:
    """SIGKILL every gateway that still holds its lock in `held`, its process group when it
    leads one, and wait up to 5 s for each lock to go free."""
    for f in sorted(held.glob("[0-9]*")) if held.is_dir() else []:
        with open(f, "a") as lock:
            if not _held(lock):
                continue
            pid = int(f.name)
            try:
                if os.getpgid(pid) == pid:
                    os.killpg(pid, signal.SIGKILL)
                else:
                    os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
            for _ in range(50):
                if not _held(lock):
                    break
                time.sleep(0.1)


def stop_run() -> None:
    run = os.environ.get(ENV)
    if run and Path(run).is_dir():
        for d in sorted(Path(run).iterdir()):
            stop(d)


def _on_signal(signum, frame) -> None:
    stop_run()
    if not _caught:
        _caught.append(signum)
    # As pytest takes Ctrl-C: the tests stop and every teardown runs.
    raise KeyboardInterrupt


def pytest_configure(config) -> None:
    if not os.environ.get(ENV):
        os.environ[ENV] = tempfile.mkdtemp(prefix="ir-ee-test-gateways-")
        _owner.append(os.environ[ENV])
    for sig in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(sig) == signal.SIG_DFL:
            signal.signal(sig, _on_signal)


def pytest_unconfigure(config) -> None:
    # The process that made the run's directory ends last (xdist's controller): it stops what
    # any process left. A worker stops only its own, as another worker's test may still run.
    if _owner or _caught:
        stop_run()
    for held in _mine:
        stop(held)
    for run in _owner:
        shutil.rmtree(run, ignore_errors=True)
    if _caught:
        signal.signal(_caught[0], signal.SIG_DFL)
        os.kill(os.getpid(), _caught[0])

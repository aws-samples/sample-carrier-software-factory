"""#337, point 1: after `install.sh factory stop`, `factory restart` starts the gateway (what the
person asked for) and says it had been stopped; `factory signin` names the command that starts it.
"""
from __future__ import annotations

import os
import shlex
import signal
import subprocess
import time
from pathlib import Path

import pytest
from test_factory import Factory, _health, _no_user_services, factory  # noqa: F401 - the fixture


def _installed(fy: Factory) -> None:
    r = fy.factory("--home", str(fy.fy), "--port", str(fy.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr


def test_restart_after_a_stop_starts_the_gateway_and_says_so(factory: Factory) -> None:
    _installed(factory)
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    assert not _health(factory.fy_port)
    r = factory.factory("restart", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "had been stopped (install.sh factory stop); starting it as it was installed" in r.stdout, r.stdout
    assert _health(factory.fy_port)
    # A running gateway is restarted as before, with no such line.
    r = factory.factory("restart", "--home", str(factory.fy))
    assert r.returncode == 0 and "had been stopped" not in r.stdout, r.stdout + r.stderr
    assert _health(factory.fy_port)


def test_restart_after_a_stop_starts_a_home_without_user_services(factory: Factory, tmp_path: Path) -> None:
    """Review of !388: a plain home has no service file, and restart must not refuse for that."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    env = _no_user_services(factory, tmp_path, "old-systemd")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env).returncode == 0
    assert factory.factory("stop", "--home", str(factory.fy), env=env).returncode == 0
    assert not _health(factory.fy_port)
    r = factory.factory("restart", "--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "had been stopped (install.sh factory stop); starting it as it was installed" in r.stdout, r.stdout
    assert _health(factory.fy_port)


def test_signin_on_a_stopped_gateway_names_the_command_that_starts_it(factory: Factory) -> None:
    _installed(factory)
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    r = factory.factory("signin", "--home", str(factory.fy))
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"the factory gateway {factory.fy} is stopped; start it with 'bash install.sh factory start --home {factory.fy}'" in r.stderr, r.stderr


# #391: a factory gateway that ends itself with exit 0 left the systemd unit dead
# (Restart=on-failure), and the gateway started again outside the unit held the port, so
# `factory restart` and `factory --home` refused. Linux only: launchd's KeepAlive already starts
# a job again after a clean exit (test_factory.py checks SuccessfulExit false).

def _unit(fy: Factory) -> str:
    return next(iter(fy.manager("systemctl")))


def _systemctl(fy: Factory, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(fy.root / "fakebin" / "systemctl"), "--user", *args], capture_output=True, text=True,
                          env={**os.environ, "HOME": str(fy.home)}, timeout=60)


def _stray(fy: Factory, unit: str) -> subprocess.Popen:
    """The unit's own command, started outside the unit (as Kiro Crew's own restart or a hand
    start does): same home, same port, a process group of its own."""
    text = (fy.home / ".config" / "systemd" / "user" / unit).read_text()
    env, argv = {}, []
    for line in text.splitlines():
        if line.startswith("Environment="):
            k, _, v = shlex.split(line[len("Environment="):])[0].partition("=")
            env[k] = v
        elif line.startswith("ExecStart="):
            argv = shlex.split(line[len("ExecStart="):])
    p = subprocess.Popen(argv, env=env, cwd=str(fy.home), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(100):
        if _health(fy.fy_port):
            return p
        time.sleep(0.1)
    raise AssertionError("the stray gateway did not answer")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    if not Path("/proc").is_dir():
        return True  # no /proc (macOS): the signal is all there is to go by
    # #559: read once; the process can end between the signal and the read, and then it is gone.
    try:
        state = Path(f"/proc/{pid}/stat").read_text().split()[2]
    except (FileNotFoundError, ProcessLookupError):
        return False
    return state != "Z"


def test_a_process_that_ends_before_its_stat_is_read_is_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    """#559: the signal still reaches the process, which then ends before /proc/<pid>/stat is read."""
    if not Path("/proc").is_dir():
        pytest.skip("needs /proc")
    # pid_max itself is never a process's pid, so no /proc entry can exist for it (not even a reused one).
    gone = int(Path("/proc/sys/kernel/pid_max").read_text())
    monkeypatch.setattr(os, "kill", lambda pid, sig: None)  # as if it were still there at the signal
    assert _alive(gone) is False
    monkeypatch.undo()
    assert _alive(os.getpid()) is True


def test_a_gateway_that_exits_0_comes_back_under_its_unit(factory: Factory) -> None:
    if factory.system != "Linux":
        pytest.skip("Linux only")
    _installed(factory)
    unit = _unit(factory)
    first = factory.manager("systemctl")[unit]["pid"]
    os.killpg(first, signal.SIGTERM)          # the stub gateway exits 0 on TERM, as the issue's did
    for _ in range(50):
        if not _alive(first):
            break
        time.sleep(0.1)
    assert _systemctl(factory, "is-active", unit).returncode == 0
    again = factory.manager("systemctl")[unit]["pid"]
    assert again != first and _alive(again)


@pytest.mark.parametrize("how", [("restart",), ()])
def test_restart_and_a_rerun_stop_this_homes_gateway_outside_the_unit_and_start_the_unit(factory: Factory, how) -> None:
    if factory.system != "Linux":
        pytest.skip("Linux only")
    _installed(factory)
    unit = _unit(factory)
    assert _systemctl(factory, "disable", "--now", unit).returncode == 0
    stray = _stray(factory, unit)
    try:
        args = (*how, "--home", str(factory.fy)) if how else ("--home", str(factory.fy), "--port", str(factory.fy_port))
        r = factory.factory(*args)
        assert r.returncode == 0, r.stdout + r.stderr
        assert (f"a gateway of {os.path.realpath(factory.fy)} runs outside its login service and holds "
                f"127.0.0.1:{factory.fy_port} (pid {stray.pid}); stopping it, then starting the service") in r.stdout, r.stdout
        assert "refusing" not in r.stdout + r.stderr
        stray.wait(timeout=10)                   # stopped, by its pid
        if how:
            # Review of !608: the gateway outside the unit gets the same wait as one in it.
            assert "Told the factory to stop: no crew takes new work, no step starts." in r.stdout, r.stdout
            assert "Restarting the gateway." in r.stdout, r.stdout
        assert _systemctl(factory, "is-active", unit).returncode == 0
        assert factory.manager("systemctl")[unit]["pid"] != stray.pid and _health(factory.fy_port)
    finally:
        if stray.poll() is None:
            os.killpg(stray.pid, signal.SIGKILL)


# #574: `factory stop` and `factory restart` tell the factory to stop, name what runs, wait for
# it with no time limit, and only then end the process; `--force` ends it at once and names what
# it cut. The core stub (sandbox_kit.STUB) answers GET and PUT /gateway: gw-finishing is how
# many still run (each GET counts one down), gw-running-now what `running` names.

import json  # noqa: E402

from test_factory import RESUME, STOP, SWITCHES, _puts  # noqa: E402

CIGAR = {"crews": [{"crew_id": "c_0000000a", "name": "Cigar", "number": 571}],
         "steps": [{"binding": "b1", "step": "triager"}]}
FAST = {"IR_EE_QUIET_POLL": "1"}


def _running(fy: Factory, n: int) -> None:
    (fy.fy / "gw-finishing").write_text(str(n))
    (fy.fy / "gw-running-now").write_text(json.dumps(CIGAR))


def _stopped(fy: Factory) -> bool:
    f = fy.fy / SWITCHES
    return f.exists() and "stopped" in json.loads(f.read_text())


def _name(fy: Factory) -> str:
    return fy.fy.name


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_it_waits_for_the_running_turns_and_names_them(factory: Factory, verb: str) -> None:
    _installed(factory)
    _running(factory, 4)
    r = factory.factory(verb, "--home", str(factory.fy), env=FAST)
    assert r.returncode == 0, r.stdout + r.stderr
    out = r.stdout
    assert "Told the factory to stop: no crew takes new work, no step starts." in out, out
    assert "Cigar (#571), the triager step" in out, out
    assert f"To stop without waiting: carrier {verb} {_name(factory)} --force" in out, out
    assert "(the running turns are cut, and what they have not written is lost)" in out, out
    assert "still running (Cigar (#571), the triager step)" in out, out
    # the process ends only after the last one finished
    assert out.index("All turns finished.") < out.index("Stopping the gateway." if verb == "stop" else "Restarting the gateway.")
    assert (factory.fy / "gw-finishing").read_text() == "0"
    if verb == "stop":
        assert _puts(factory) == [STOP] and _stopped(factory)
        assert not _health(factory.fy_port)
        assert f"Stopped. Start it again with: carrier start {_name(factory)}" in out, out
        # item 5: the start ends the Stop this command asked for
        r = factory.factory("start", "--home", str(factory.fy))
        assert r.returncode == 0, r.stdout + r.stderr
        assert "The factory works again" in r.stdout, r.stdout
    else:
        assert _health(factory.fy_port)
        assert "The factory works again" in out, out
    assert _puts(factory) == [STOP, RESUME] and not _stopped(factory)
    assert not (factory.fy / "stop.state.json").exists()


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_force_ends_it_at_once_and_names_what_it_cut(factory: Factory, verb: str) -> None:
    _installed(factory)
    _running(factory, 100000)
    t0 = time.monotonic()
    r = factory.factory(verb, "--home", str(factory.fy), "--force", env=FAST)
    assert r.returncode == 0, r.stdout + r.stderr
    assert time.monotonic() - t0 < 50
    word = "Stopped" if verb == "stop" else "Restarted"
    assert f"{word} at once: it cut 100000 running turns and steps: Cigar (#571), the triager step; " \
           "what they had not written is lost." in r.stdout, r.stdout
    assert _puts(factory) == [] and not _stopped(factory)
    assert _health(factory.fy_port) is (verb == "restart")


def _popen(fy: Factory, *args: str, env: dict[str, str] | None = None) -> subprocess.Popen:
    env = {"HOME": str(fy.home), "PATH": fy.path, "USER": os.environ.get("USER", ""),
           "KIROCREW_CORE": str(fy.venv), "IR_EE_KC_INSTALLER": str(fy.kc_cli), **FAST, **(env or {})}
    # A process group of its own, so the Ctrl-C below reaches it as a terminal's does: the whole
    # foreground group, the sleep of the wait included. SIGINT as a terminal has it: an xdist
    # worker ignores it, and a shell started with it ignored cannot trap it.
    return subprocess.Popen(["bash", str(fy.bundle / "install.sh"), "factory", *args], env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            start_new_session=True,
                            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_an_interrupted_wait_leaves_the_gateway_running_and_says_how_on(factory: Factory, verb: str) -> None:
    _installed(factory)
    _running(factory, 100000)
    p = _popen(factory, verb, "--home", str(factory.fy))
    seen = ""
    deadline = time.monotonic() + 50
    assert p.stdout is not None
    while "(the running turns are cut" not in seen and time.monotonic() < deadline:
        line = p.stdout.readline()
        if not line:
            break
        seen += line
    assert "To stop without waiting" in seen, seen
    os.killpg(p.pid, signal.SIGINT)
    rest, _ = p.communicate(timeout=50)
    out = seen + rest
    assert p.returncode == 130, out
    assert "Stopped waiting. The gateway still runs, and the factory takes no new work." in out, out
    assert f"To let the factory work again: carrier resume {_name(factory)}" in out, out
    assert f"carrier {verb} {_name(factory)} --force (at once)" in out, out
    assert _health(factory.fy_port) and _stopped(factory)
    # the factory works again with the line it printed, here its ee-config, or with a start
    r = factory.factory("start", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "already runs" in r.stdout and "The factory works again" in r.stdout, r.stdout
    assert not _stopped(factory)


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_a_ctrl_c_at_any_point_of_the_wait_ends_with_130_and_the_lines(factory: Factory, verb: str) -> None:
    """#589: the interrupt reached the shell inside a command substitution of the wait and ended
    it with a shell error (exit 2). Every point of the wait, many times over: just after its
    first line (the read and the names), and anywhere in the poll loop (its reads, the
    substitutions that parse them, the sleep).

    The default of 12 runs per verb checks that every point ends with 130 and the lines. It
    rarely catches the race itself, which hit about once in a few hundred interrupts: to see
    it fail on the old wait, run IR_EE_INTERRUPT_RUNS=150 with the CPUs busy (on !621 the old
    install.sh failed at run 42)."""
    import random
    _installed(factory)
    _running(factory, 100000)
    runs = int(os.environ.get("IR_EE_INTERRUPT_RUNS", "12"))
    rnd = random.Random(589)
    for i in range(runs):
        after, most = ("Waiting for", 0.05) if i % 3 == 0 else ("(the running turns are cut", 2.5)
        p = _popen(factory, verb, "--home", str(factory.fy))
        seen = ""
        deadline = time.monotonic() + 50
        assert p.stdout is not None
        while after not in seen and time.monotonic() < deadline:
            line = p.stdout.readline()
            if not line:
                break
            seen += line
        assert after in seen, seen
        time.sleep(rnd.uniform(0, most))
        os.killpg(p.pid, signal.SIGINT)
        rest, _ = p.communicate(timeout=50)
        out = seen + rest
        assert p.returncode == 130, f"run {i}: {out}"
        assert "Stopped waiting. The gateway still runs, and the factory takes no new work." in out, f"run {i}: {out}"
        assert f"carrier {verb} {_name(factory)} --force (at once)" in out, f"run {i}: {out}"
        assert "install.sh:" not in out, f"run {i}: {out}"
    assert _health(factory.fy_port) and _stopped(factory)


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_a_persons_stop_stays_after_the_start(factory: Factory, verb: str) -> None:
    _installed(factory)
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
    doc.update(stopped=True, stopped_by="alice via dashboard", stopped_at="2026-11-21T08:00:00Z")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(doc))
    r = factory.factory(verb, "--home", str(factory.fy), env=FAST)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "The factory was stopped already (alice via dashboard, 2026-11-21T08:00:00Z)" in r.stdout, r.stdout
    if verb == "stop":
        r = factory.factory("start", "--home", str(factory.fy))
        assert r.returncode == 0, r.stdout + r.stderr
    assert "The factory stays stopped (alice via dashboard" in r.stdout, r.stdout
    assert _puts(factory) == [] and _stopped(factory)


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_a_shell_that_may_not_ask_the_gateway_is_refused_and_nothing_is_cut(factory: Factory, verb: str) -> None:
    """The owner's review of !608: from an agent's shell or a sandbox the core mints no
    dashboard token, so GET /gateway cannot be asked. The service runs; refusing changes
    nothing, says why and gives both ways on. --force still stops, and says it cannot know."""
    _installed(factory)
    _running(factory, 100000)
    (factory.fy / "token-refused").write_text("")
    r = factory.factory(verb, "--home", str(factory.fy), env=FAST)
    assert r.returncode == 1, r.stdout + r.stderr
    err = r.stderr
    assert "refusing: the factory gateway runs, and this shell could not ask it what runs (GET /gateway: HTTP 000; " \
           "no dashboard token from 'kirocrew token': " in err, err
    assert "could not verify this process as the local owner" in err, err
    assert f"Run the same command in your own terminal: carrier {verb} {_name(factory)}" in err, err
    assert f"Or stop at once: carrier {verb} {_name(factory)} --force" in err, err
    assert "nothing was changed" in err and _health(factory.fy_port)
    assert _puts(factory) == [] and not _stopped(factory) and not (factory.fy / "stop.state.json").exists()
    if verb == "stop":
        # (A restart's start then waits for the setup check, which needs the token too: not here.)
        r = factory.factory(verb, "--home", str(factory.fy), "--force", env=FAST)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "whether turns ran is not known: the gateway did not answer (HTTP 000)" in r.stdout, r.stdout


def test_an_install_after_a_stop_ends_the_stop_that_stop_asked_for(factory: Factory) -> None:
    """Review of !608: `install.sh factory` starts the gateway again after a `factory stop`, and
    the Stop that stop asked for must not outlive it (the gateway would run and take no work)."""
    _installed(factory)
    _running(factory, 2)
    r = factory.factory("stop", "--home", str(factory.fy), env=FAST)
    assert r.returncode == 0 and _stopped(factory), r.stdout + r.stderr
    r = factory.factory("--home", str(factory.fy), env=FAST)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "The factory works again" in r.stdout, r.stdout
    assert _health(factory.fy_port) and not _stopped(factory)
    assert not (factory.fy / "stop.state.json").exists()


def test_stop_run_again_after_an_interrupted_wait_takes_its_own_stop(factory: Factory) -> None:
    """Claude's advisory on !608: Ctrl-C during the wait, then the printed `carrier stop <name>`:
    the second run finds the Stop is its own, finishes, and a start ends it."""
    _installed(factory)
    _running(factory, 100000)
    p = _popen(factory, "stop", "--home", str(factory.fy))
    seen, deadline = "", time.monotonic() + 50
    assert p.stdout is not None
    while "(the running turns are cut" not in seen and time.monotonic() < deadline:
        line = p.stdout.readline()
        if not line:
            break
        seen += line
    os.killpg(p.pid, signal.SIGINT)
    p.communicate(timeout=50)
    assert p.returncode == 130 and _stopped(factory)
    (factory.fy / "gw-finishing").write_text("0")
    r = factory.factory("stop", "--home", str(factory.fy), env=FAST)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "The factory is stopped already by an earlier 'carrier stop'" in r.stdout, r.stdout
    assert not _health(factory.fy_port)
    r = factory.factory("start", "--home", str(factory.fy))
    assert r.returncode == 0 and "The factory works again" in r.stdout, r.stdout + r.stderr
    assert not _stopped(factory)



@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_a_gateway_that_stops_answering_during_the_wait_is_not_waited_for(factory: Factory, verb: str) -> None:
    """The reviews of !608 (advisories): GET /gateway answers no more for IR_EE_STOP_DOWN seconds
    after the wait began, so the command says so and goes on to end the process."""
    _installed(factory)
    _running(factory, 100000)
    p = _popen(factory, verb, "--home", str(factory.fy), env={"IR_EE_STOP_DOWN": "2"})
    seen, deadline = "", time.monotonic() + 50
    assert p.stdout is not None
    while "(the running turns are cut" not in seen and time.monotonic() < deadline:
        line = p.stdout.readline()
        if not line:
            break
        seen += line
    assert "(the running turns are cut" in seen, seen
    (factory.fy / "gw-no-route").write_text("")
    rest, _ = p.communicate(timeout=50)
    out = seen + rest
    assert p.returncode == 0, out
    assert "GET /gateway answered HTTP 404 for 2 s: ending its process without waiting" in out, out

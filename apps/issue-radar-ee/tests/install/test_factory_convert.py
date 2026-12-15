"""#382 (the owner's decision, 2026-11-24): the sandbox kind of install is gone. A home installed
as a sandbox is converted once into a factory home by `install.sh factory convert --home <home>`,
with its data, its port and its start at login kept, on a core of its own; `factory upgrade` on
a home not yet converted refuses and names that command.

The sandbox home is made from a factory install, as the owner's is: a home with
`.ir-ee-sandbox`, `sandbox.port`, its app data, and its own core beside it (`<home>-core`)
that no factory install marked.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from test_factory import Factory, _health, _newer_bundle, _service_files, _upgrade, factory  # noqa: F401

REG = Path(".issue-radar-ee") / "factories"


def _as_sandbox_home(fy: Factory, keep_core: bool = True) -> Path:
    """A factory install made into what `install.sh sandbox` left on the owner's machine."""
    r = fy.factory("--home", str(fy.fy), "--port", str(fy.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert fy.factory("stop", "--home", str(fy.fy)).returncode == 0
    for svc in _service_files(fy):
        svc.unlink()
    (fy.fy / ".ir-ee-factory").rename(fy.fy / ".ir-ee-sandbox")
    (fy.fy / "sandbox.port").write_text(f"{fy.fy_port}\n")
    (fy.home / REG).unlink()
    core = Path(f"{fy.fy}-core")
    (core / ".ir-ee-factory-core").unlink()  # the owner's core was not made by install.sh factory
    if not keep_core:
        shutil.rmtree(core)
    marker = fy.fy / "apps" / "issue-radar-ee" / "data" / "kept-by-the-conversion"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("data\n")
    return marker


def test_factory_upgrade_on_a_sandbox_home_names_the_convert_command(factory: Factory) -> None:
    _as_sandbox_home(factory)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode != 0
    assert f"convert it once into a factory home: bash install.sh factory convert --home {factory.fy}" in r.stderr, r.stderr


def test_convert_makes_a_sandbox_home_a_factory_home_once_and_it_upgrades(factory: Factory) -> None:
    data = _as_sandbox_home(factory)
    core = Path(f"{factory.fy}-core")
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    out = r.stdout
    # It says what it will do before it does it.
    assert out.index(f"plan: convert {factory.fy} from a sandbox home into a factory home") < out.index("converted:")
    assert f"  core: {core} (kirocrew" in out and "), kept" in out
    assert f"converted: {factory.fy} is a factory home now, on port {factory.fy_port}" in out
    assert (factory.fy / ".ir-ee-factory").exists() and not (factory.fy / ".ir-ee-sandbox").exists()
    assert (core / ".ir-ee-factory-core").read_text().strip() == str(factory.fy)
    assert (factory.home / REG).read_text().split() == [os.path.realpath(factory.fy), str(factory.fy_port)] or \
        (factory.home / REG).read_text().split() == [str(factory.fy), str(factory.fy_port)]
    assert data.read_text() == "data\n"
    assert _service_files(factory) and _health(factory.fy_port)
    # Once: a second convert refuses, and the factory upgrade works.
    again = factory.factory("convert", "--home", str(factory.fy))
    assert again.returncode != 0 and "is not a sandbox home" in again.stderr, again.stderr
    _newer_bundle(factory, 2)
    up = _upgrade(factory, "--home", str(factory.fy))
    assert up.returncode == 0, up.stdout + up.stderr
    assert data.read_text() == "data\n"


def test_convert_that_cannot_finish_puts_the_sandbox_home_back(factory: Factory, tmp_path: Path) -> None:
    _as_sandbox_home(factory, keep_core=False)
    failing = tmp_path / "failing-cli.sh"
    failing.write_text("#!/bin/sh\necho 'installer: no network' >&2\nexit 1\n")
    failing.chmod(0o755)
    r = factory.factory("convert", "--home", str(factory.fy), env={"IR_EE_KC_INSTALLER": str(failing)})
    assert r.returncode != 0
    assert "the conversion failed at the factory install" in r.stderr and "is a sandbox home again" in r.stderr, r.stderr
    assert (factory.fy / ".ir-ee-sandbox").exists() and not (factory.fy / ".ir-ee-factory").exists()
    assert not Path(f"{factory.fy}-core").exists()  # the core it began to make is gone again
    assert not (factory.home / REG).exists() or str(factory.fy) not in (factory.home / REG).read_text()
    assert not _service_files(factory)


def test_convert_refuses_a_port_another_factory_home_has_and_changes_nothing(factory: Factory) -> None:
    _as_sandbox_home(factory)
    (factory.home / REG).write_text(f"{factory.root / 'other'} {factory.fy_port}\n")
    (factory.root / "other").mkdir()
    (factory.root / "other" / ".ir-ee-factory").touch()
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode != 0 and f"port {factory.fy_port} is the port of the factory home" in r.stderr, r.stderr
    assert (factory.fy / ".ir-ee-sandbox").exists() and not (factory.fy / ".ir-ee-factory").exists()


def test_check_of_a_sandbox_home_not_converted_reads_its_core_and_port(factory: Factory) -> None:
    _as_sandbox_home(factory)
    core = Path(f"{factory.fy}-core")
    r = factory.sh_env({"KIROCREW_PORT": "5476"}, "check", "--home", str(factory.fy))
    assert r.stdout.splitlines()[0] == f"checking: the sandbox gateway {factory.fy}, port {factory.fy_port}", r.stdout + r.stderr
    assert f"at {core}" in r.stdout or f"at {os.path.realpath(core)}" in r.stdout, r.stdout


def test_the_sandbox_commands_are_gone_and_name_the_conversion(factory: Factory) -> None:
    for args in (("--home", "x"), ("upgrade", "--home", "x"), ("stop", "--home", "x"), ("remove", "--home", "x")):
        r = factory.sh_env({}, "sandbox", *args)
        assert r.returncode == 1, (args, r.stdout + r.stderr)
        assert "install.sh sandbox is gone (#382)" in r.stderr and "bash install.sh factory convert --home" in r.stderr


def test_a_factory_home_keeps_the_profile_it_was_installed_with(factory: Factory) -> None:
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={"KIROCREW_PROFILE": "standalone"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert (factory.fy / "kirocrew.profile").read_text().strip() == "standalone"
    _newer_bundle(factory, 2)
    up = _upgrade(factory, "--home", str(factory.fy))  # the shell sets no profile
    assert up.returncode == 0, up.stdout + up.stderr
    assert _service_env(factory).get("KIROCREW_PROFILE") == "standalone"


def test_convert_carries_the_profile_the_sandbox_ran_with(factory: Factory) -> None:
    _as_sandbox_home(factory)
    (factory.fy / "sandbox.profile").write_text("standalone\n")
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (factory.fy / "kirocrew.profile").read_text().strip() == "standalone"
    assert _service_env(factory).get("KIROCREW_PROFILE") == "standalone"


def _service_env(fy: Factory) -> dict[str, str]:
    import plistlib
    (svc,) = _service_files(fy)
    if fy.system == "Darwin":
        return plistlib.loads(svc.read_bytes())["EnvironmentVariables"]
    env = {}
    for line in svc.read_text().splitlines():
        if line.startswith('Environment="'):
            k, _, v = line[len('Environment="'):-1].partition("=")
            env[k] = v
    return env


def test_a_moves_commands_refuse_a_sandbox_home_and_name_the_conversion(factory: Factory) -> None:
    _as_sandbox_home(factory)
    for action in ("off",):
        r = factory.factory(action, "--home", str(factory.fy), env={"NO_PACKAGE": "1"})
        assert r.returncode == 1, (action, r.stdout + r.stderr)
        assert f"convert it once into a factory home first: bash install.sh factory convert --home {factory.fy}" in r.stderr


def test_a_failing_step_of_the_install_fails_the_conversion_and_puts_it_back(factory: Factory) -> None:
    """Review of !396: the install runs with errexit on, so a step that fails with no `|| die`
    (here `kirocrew config set`) ends it; the switch file the sandbox did not have is gone again."""
    _as_sandbox_home(factory)
    switches = factory.fy / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    switches.unlink(missing_ok=True)
    (factory.fy / "stub-config-set-fails").touch()
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode != 0 and "converted:" not in r.stdout, r.stdout + r.stderr
    assert "is a sandbox home again" in r.stderr, r.stderr
    assert (factory.fy / ".ir-ee-sandbox").exists() and not (factory.fy / ".ir-ee-factory").exists()
    assert not switches.exists() and not Path(f"{factory.fy}.convert-state").exists()
    assert (Path(f"{factory.fy}-core") / ".ir-ee-factory-core").exists() is False


def test_the_put_back_restores_the_switch_file_as_it_was(factory: Factory) -> None:
    _as_sandbox_home(factory)
    switches = factory.fy / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    switches.write_text('{"version": 1, "triager": true, "merger": true}\n')
    (factory.fy / "stub-config-set-fails").touch()
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode != 0, r.stdout + r.stderr
    assert switches.read_text() == '{"version": 1, "triager": true, "merger": true}\n'


def test_a_conversion_cut_off_half_way_is_finished_by_the_next_run(factory: Factory) -> None:
    """Review of !396: a run killed after its first change leaves convert.state; the next
    `factory convert` finishes it, and `factory upgrade` meanwhile names that command."""
    _as_sandbox_home(factory)
    core = Path(f"{factory.fy}-core")
    # What the run had done when it was killed: the state written, the sandbox stopped, the
    # marks half moved.
    (core / ".ir-ee-convert-kept").touch()  # the core was there before: the run marked it kept
    Path(f"{factory.fy}.convert-state").write_text("core_new=0\ncore_mark=\nwas_running=0\nswitches=absent\n")
    (factory.fy / ".ir-ee-sandbox").rename(factory.fy / ".ir-ee-sandbox.converting")
    up = _upgrade(factory, "--home", str(factory.fy))
    assert up.returncode != 0 and f"finish it: bash install.sh factory convert --home {factory.fy}" in up.stderr, up.stderr
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "an earlier conversion of" in r.stdout and "converted:" in r.stdout
    assert (factory.fy / ".ir-ee-factory").exists() and not Path(f"{factory.fy}.convert-state").exists()
    assert not (factory.fy / ".ir-ee-sandbox").exists() and not (factory.fy / ".ir-ee-sandbox.converting").exists()
    assert (core / ".ir-ee-factory-core").read_text().strip() == str(factory.fy)


def test_convert_keeps_the_profile_the_sandboxs_login_agent_started_it_with(factory: Factory) -> None:
    """Review of !396: an older sandbox kept its profile only in its LaunchAgent."""
    if factory.system != "Darwin":
        pytest.skip("macOS only: a sandbox had a LaunchAgent there")
    import plistlib
    import subprocess
    _as_sandbox_home(factory)
    ck = subprocess.run(["cksum"], input=str(factory.fy), capture_output=True, text=True).stdout.split()[0]
    agent = factory.home / "Library" / "LaunchAgents" / f"issue-radar-ee.sandbox.{ck}.plist"
    agent.parent.mkdir(parents=True, exist_ok=True)
    agent.write_bytes(plistlib.dumps({"Label": agent.stem, "ProgramArguments": ["/bin/bash", "install.sh", "sandbox", "run", "--home", str(factory.fy)],
                                      "EnvironmentVariables": {"KIROCREW_PROFILE": "standalone"}}))
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "its profile (standalone)" in r.stdout
    assert _service_env(factory).get("KIROCREW_PROFILE") == "standalone"
    assert not agent.exists()


def test_sandbox_run_starts_a_home_not_converted_on_its_core_port_and_profile(factory: Factory) -> None:
    """Review of !396: `sandbox run`, what an unconverted home's LaunchAgent starts at login."""
    import json
    import signal
    import subprocess
    import time
    _as_sandbox_home(factory)
    (factory.fy / "sandbox.profile").write_text("standalone\n")
    env = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", "")}
    p = subprocess.Popen(["bash", str(factory.bundle / "install.sh"), "sandbox", "run", "--home", str(factory.fy)],
                         env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(100):
            if _health(factory.fy_port):
                break
            time.sleep(0.3)
        assert _health(factory.fy_port)
        got = json.loads((factory.fy / "gateway-env.json").read_text())
        assert got["KIROCREW_PROFILE"] == "standalone" and got["KIROCREW_PORT"] == str(factory.fy_port)
        # It came up with no KIROCREW_CORE: on the core beside the home (~/.local/bin is another).
    finally:
        os.killpg(p.pid, signal.SIGKILL)


def test_convert_follows_no_link_in_the_home(factory: Factory, tmp_path: Path) -> None:
    """Review of !396: a crew can leave a link in the sandbox home before the person converts it."""
    _as_sandbox_home(factory)
    outside = tmp_path / "persons-file"
    outside.write_text("mine\n")
    (factory.fy / "sandbox.profile").symlink_to(outside)
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 1 and f"{factory.fy}/sandbox.profile is a link" in r.stderr, r.stdout + r.stderr
    assert outside.read_text() == "mine\n"
    assert (factory.fy / ".ir-ee-sandbox").exists() and not Path(f"{factory.fy}.convert-state").exists()


def test_the_put_back_restores_the_homes_settings_files(factory: Factory) -> None:
    """Review of !396: the factory install turns approval cards off in the home's settings; a
    put-back gives the sandbox its own settings back."""
    _as_sandbox_home(factory)
    cfg = factory.fy / "config.json"
    cfg.write_text('{"agent": {"dangerously_skip_permissions": false}}\n')
    (factory.fy / "stub-config-set-fails").touch()
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode != 0, r.stdout + r.stderr
    assert cfg.read_text() == '{"agent": {"dangerously_skip_permissions": false}}\n'
    assert not (factory.fy / "convert.config.json").exists()


def test_an_older_launchagents_start_form_still_starts_a_home_not_converted(factory: Factory) -> None:
    """Review of !396: a LaunchAgent of an earlier release runs `install.sh sandbox --home <home>`
    with IR_EE_AUTOSTART=1; that is the run, not a refused command."""
    import signal
    import subprocess
    import time
    _as_sandbox_home(factory)
    env = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""), "IR_EE_AUTOSTART": "1"}
    p = subprocess.Popen(["bash", str(factory.bundle / "install.sh"), "sandbox", "--home", str(factory.fy)],
                         env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(100):
            if _health(factory.fy_port):
                break
            time.sleep(0.3)
        assert _health(factory.fy_port)
    finally:
        os.killpg(p.pid, signal.SIGKILL)


def test_a_state_file_a_crew_plants_in_the_home_is_never_read(factory: Factory, tmp_path: Path) -> None:
    """Review of !396: a crew can write in the home, so the conversion keeps its state beside the
    home (<home>.convert-state). One planted in a converted home that claims a cut-off run with a
    new core changes nothing and deletes nothing."""
    _as_sandbox_home(factory)
    core = Path(f"{factory.fy}-core")
    assert factory.factory("convert", "--home", str(factory.fy)).returncode == 0
    (factory.fy / "convert.state").write_text("core_new=1\ncore_mark=\nwas_running=0\nswitches=absent\n")
    (factory.fy / "stub-config-set-fails").touch()
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 1 and "is not a sandbox home" in r.stderr, r.stdout + r.stderr
    assert (core / "bin" / "kirocrew").exists() and (factory.fy / ".ir-ee-factory").exists()
    assert (core / ".ir-ee-factory-core").read_text().strip() == str(factory.fy)

def test_pause_and_resume_take_a_sandbox_home_not_converted(factory: Factory) -> None:
    """#382: before a move, a sandbox home is paused, converted and resumed (gateways.md)."""
    import signal
    import subprocess
    import time
    _as_sandbox_home(factory)
    env = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", "")}
    p = subprocess.Popen(["bash", str(factory.bundle / "install.sh"), "sandbox", "run", "--home", str(factory.fy)],
                         env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(100):
            if _health(factory.fy_port):
                break
            time.sleep(0.3)
        assert _health(factory.fy_port)
        r = factory.factory("pause", "--home", str(factory.fy), env={"NO_PACKAGE": "1"})
        assert r.returncode == 0, r.stdout + r.stderr
        r = factory.factory("resume", "--home", str(factory.fy), env={"NO_PACKAGE": "1"})
        assert r.returncode == 0, r.stdout + r.stderr
    finally:
        os.killpg(p.pid, signal.SIGKILL)


def _run_sandbox(fy: Factory, **env: str):
    import subprocess
    import time
    base = {"HOME": str(fy.home), "PATH": fy.path, "USER": os.environ.get("USER", "")}
    p = subprocess.Popen(["bash", str(fy.bundle / "install.sh"), "sandbox", "run", "--home", str(fy.fy)],
                         env={**base, **env}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(100):
        if _health(fy.fy_port):
            break
        time.sleep(0.3)
    assert _health(fy.fy_port)
    return p


def _home_files(fy: Factory) -> dict[str, bytes]:
    """The home's files a conversion reads or writes, and the names at its top, without the
    running gateway's own output."""
    out: dict[str, bytes] = {}
    for f in sorted(fy.fy.iterdir()):
        if f.name in ("gateway.log", "sandbox.out", "sandbox.pid", "tmp", "data", "kiro", ".lock"):
            continue
        out[f.name] = f.read_bytes() if f.is_file() else b"<dir>"
    sw = fy.fy / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    out["switches"] = sw.read_bytes() if sw.exists() else b"<none>"
    return out


def test_a_failed_conversion_puts_the_files_back_and_starts_nothing(factory: Factory, tmp_path: Path) -> None:
    """The owner's steer on !396 (2026-11-25, point 2 and 5): after a failed conversion the
    home's files are as they were, no process was started, the login job's file is unchanged
    byte for byte, and the last lines name the failed step and the one start command."""
    import signal
    import subprocess
    _as_sandbox_home(factory, keep_core=False)
    agent = None
    if factory.system == "Darwin":
        ck = subprocess.run(["cksum"], input=str(factory.fy), capture_output=True, text=True).stdout.split()[0]
        agent = factory.home / "Library" / "LaunchAgents" / f"issue-radar-ee.sandbox.{ck}.plist"
        agent.parent.mkdir(parents=True, exist_ok=True)
        agent.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>Label</key><string>{agent.stem}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>/elsewhere/install.sh</string>
    <string>sandbox</string>
    <string>run</string>
    <string>--home</string>
    <string>{factory.fy}</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>KIROCREW_CORE</key><string>{factory.venv}</string>
  </dict>
</dict>
</plist>
""")
    before_agent = agent.read_bytes() if agent else None
    p = _run_sandbox(factory, KIROCREW_CORE=str(factory.venv))
    before = _home_files(factory)
    log = factory.home / "launchctl.log"
    log_before = log.read_text() if log.exists() else ""
    failing = tmp_path / "failing-cli.sh"
    failing.write_text("#!/bin/sh\necho 'installer: no network' >&2\nexit 1\n")
    failing.chmod(0o755)
    try:
        r = factory.factory("convert", "--home", str(factory.fy), env={"IR_EE_KC_INSTALLER": str(failing)})
        assert r.returncode != 0, r.stdout + r.stderr
        err = r.stderr
        assert "the conversion failed at the factory install" in err and "as it was, and is stopped" in err, err
        assert "start it again as it was, in your own terminal, with: " in err, err
        if agent:
            assert f"launchctl bootstrap gui/{os.getuid()} {agent}" in err, err
            assert agent.read_bytes() == before_agent
        else:
            assert f"sandbox run --home {factory.fy}" in err, err
        assert "runs again" not in err
        assert not _health(factory.fy_port)  # stopped, and nothing started it again
        assert not (factory.fy / "sandbox.pid").exists()
        log_after = log.read_text() if log.exists() else ""
        assert "bootstrap" not in log_after[len(log_before):], log_after
        assert _home_files(factory) == before
        assert not Path(f"{factory.fy}-core").exists() and not Path(f"{factory.fy}.convert-state").exists()
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass


def _tree(root: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for f in sorted(root.rglob("*")):
        if "__pycache__" in f.parts:
            continue
        rel = str(f.relative_to(root))
        out[rel] = (b"->" + os.readlink(f).encode()) if f.is_symlink() else (f.read_bytes() if f.is_file() else b"<dir>")
    return out


def test_a_failure_after_the_app_install_lays_the_sandboxs_apps_back(factory: Factory) -> None:
    """The owner's decision on !396 (2026-11-25, A): the factory install fails at its service
    start, after it replaced the apps; the put-back lays back the copy taken before it, so the
    home's apps, marks and settings equal the ones before, nothing is started and the login job's
    file is unchanged."""
    import subprocess
    _as_sandbox_home(factory)
    app = factory.fy / "apps" / "issue-radar-ee"
    (app / "a-file-of-the-sandboxs-release").write_text("old\n")
    (factory.fy / "config.json").write_text('{"agent": {"dangerously_skip_permissions": false}}\n')
    # The sandbox's own launcher and no profile file: the install writes both (review of 1c787eec).
    (factory.fy / "bin" / "kirocrew").unlink()
    (factory.fy / "bin" / "kirocrew").write_text("#!/bin/sh\n# the sandbox's launcher\n")
    (factory.fy / "kirocrew.profile").unlink(missing_ok=True)
    before_bin = _tree(factory.fy / "bin")
    agent = None
    if factory.system == "Darwin":
        ck = subprocess.run(["cksum"], input=str(factory.fy), capture_output=True, text=True).stdout.split()[0]
        agent = factory.home / "Library" / "LaunchAgents" / f"issue-radar-ee.sandbox.{ck}.plist"
        agent.parent.mkdir(parents=True, exist_ok=True)
        agent.write_text("<plist><dict><key>Label</key><string>x</string><string>%s</string></dict></plist>\n" % factory.fy)
        (factory.home / "launchctl.bootstrap-fails").write_text("always")
    else:
        (factory.home / "systemctl.fails").write_text("Job for x.service failed\n")
    before_apps = _tree(factory.fy / "apps")
    before = _home_files(factory)
    before_agent = agent.read_bytes() if agent else None
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "== app" in r.stdout, r.stdout + r.stderr  # it got as far as the app install
    assert "as it was, and is stopped" in r.stderr and "were NOT" not in r.stderr, r.stderr
    assert _tree(factory.fy / "apps") == before_apps
    assert _tree(factory.fy / "bin") == before_bin
    assert not (factory.fy / "kirocrew.profile").exists()
    after = _home_files(factory)
    # The stand-in core's own records: its call log grows, and its app state is compared as data
    # (a disable and an enable reorder its keys).
    import json
    for name in ("calls.log",):
        before.pop(name, None), after.pop(name, None)
    assert json.loads(after.pop("state.json")) == json.loads(before.pop("state.json"))
    assert after == before
    assert not (factory.fy / "upgrade-backup").exists() and not Path(f"{factory.fy}.convert-state").exists()
    assert not _health(factory.fy_port) and not _service_files(factory)
    if agent:
        assert agent.read_bytes() == before_agent


def test_a_second_conversion_while_one_runs_refuses_and_changes_nothing(factory: Factory) -> None:
    """Review of !396 (0e226c4d): one conversion of a home at a time, from its first check."""
    _as_sandbox_home(factory)
    lock = factory.fy / ".lock"
    lock.mkdir()
    (lock / "pid").write_text(f"{os.getpid()}\n")  # a live run holds it
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 1 and "works on" in r.stderr, r.stdout + r.stderr
    assert (factory.fy / ".ir-ee-sandbox").exists() and not (factory.fy / ".ir-ee-factory").exists()
    assert not Path(f"{factory.fy}.convert-state").exists()
    shutil.rmtree(lock)
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr  # the factory install works under the convert's lock
    assert not lock.exists()


def test_the_converted_service_keeps_the_path_the_sandboxs_login_agent_recorded(factory: Factory) -> None:
    """Review of !396 (0e226c4d, advisory): the sandbox's recorded PATH reaches the factory service (#383)."""
    if factory.system != "Darwin":
        pytest.skip("macOS only: a sandbox had a LaunchAgent there")
    import subprocess
    _as_sandbox_home(factory)
    ck = subprocess.run(["cksum"], input=str(factory.fy), capture_output=True, text=True).stdout.split()[0]
    agent = factory.home / "Library" / "LaunchAgents" / f"issue-radar-ee.sandbox.{ck}.plist"
    agent.parent.mkdir(parents=True, exist_ok=True)
    recorded = f"{factory.root}/the-sandboxs-own-bin:{factory.path}"
    # One line per key, as sb_autostart_add wrote it.
    agent.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>Label</key><string>{agent.stem}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>install.sh</string>
    <string>sandbox</string>
    <string>run</string>
    <string>--home</string>
    <string>{factory.fy}</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>{recorded}</string>
  </dict>
</dict>
</plist>
""")
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"{factory.root}/the-sandboxs-own-bin" in _service_env(factory).get("PATH", ""), _service_env(factory)


def test_a_conversion_writes_no_switch_file_when_it_had_none(factory: Factory) -> None:
    """Review of !396 at 131a13dc, #568: a conversion keeps the repositories' switches as they were
    and writes no gateway-wide one."""
    _as_sandbox_home(factory)
    switches = factory.fy / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    switches.unlink(missing_ok=True)
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "its repositories' merging and triage switches" in r.stdout
    assert not switches.exists(), switches.read_text()


def test_a_conversion_refuses_while_an_earlier_ones_copy_of_the_apps_is_kept(factory: Factory) -> None:
    """Review of !396 at 131a13dc: a put-back that could not lay the apps back keeps the only copy
    of them; a new conversion refuses before anything is written instead of replacing it."""
    _as_sandbox_home(factory)
    kept = factory.fy / "upgrade-backup"
    (kept / "app").mkdir(parents=True)
    (kept / "app" / "the-sandboxs-app").write_text("old\n")
    (factory.fy / "upgrade-backup.done").touch()
    r = factory.factory("convert", "--home", str(factory.fy))
    assert r.returncode == 1 and "holds the copy of the sandbox's apps" in r.stderr, r.stdout + r.stderr
    assert (kept / "app" / "the-sandboxs-app").read_text() == "old\n"
    assert (factory.fy / ".ir-ee-sandbox").exists() and not Path(f"{factory.fy}.convert-state").exists()

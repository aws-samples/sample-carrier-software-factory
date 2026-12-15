"""#69 (design #24, step 4): `install.sh factory`, a permanent factory gateway.

Run: uv run --no-project --with pytest pytest tests/install

The sandbox's fake desktop core (sandbox_kit.py) is the template: a fake
Kiro Crew installer (`cli.sh`, named by IR_EE_KC_INSTALLER, #206) copies it
into the core folder it is given and records the version, HOME and PATH it ran
with. Fake `launchctl` and
`systemctl` start the command of the LaunchAgent or the systemd unit as a
detached process of their own (never a child of install.sh), stop it, and
start it again, as the service managers do. `uname -s` is answered by the test.
Nothing outside tmp_path is touched.
"""

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

import gateways
from test_core_patch import pytestmark  # noqa: F401 - same skip rule
from sandbox_kit import Sandbox, _free_port, _system, _tree

MANAGER = r'''#!PYTHON
"""A fake launchctl / systemctl: state in $HOME/<name>.json, calls in $HOME/<name>.log."""
import json, os, plistlib, shlex, signal, subprocess, sys, time
from pathlib import Path

name = Path(sys.argv[0]).name
home = Path(os.environ["HOME"])
state_file = home / f"{name}.json"
state = json.loads(state_file.read_text()) if state_file.exists() else {}
args = sys.argv[1:]
with open(home / f"{name}.log", "a") as f:
    f.write(" ".join(args) + "\n")

def alive(pid):
    if not pid or pid <= 0:  # kill(0, 0) would ask the whole process group
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

def stop(key):
    hook = home / "on-stop.py"  # a test's step that runs once while a service stops (#286)
    if hook.exists():
        code = hook.read_text()
        hook.unlink()
        exec(code, {"home": home})
    pid = state.get(key, {}).get("pid")
    if pid and alive(pid):
        os.killpg(pid, signal.SIGTERM)
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.1)
    state.get(key, {}).pop("pid", None)

def start(key, argv, env, cwd):
    p = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    state.setdefault(key, {})["pid"] = p.pid

def launchd_spec(plist):
    d = plistlib.loads(Path(plist).read_bytes())
    return d["Label"], d["ProgramArguments"], d["EnvironmentVariables"], d.get("WorkingDirectory", "/")

def unit_spec(unit):
    f = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "systemd" / "user" / unit
    env, argv, cwd = {}, None, "/"
    for line in f.read_text().splitlines():
        if line.startswith("Environment="):
            k, _, v = shlex.split(line[len("Environment="):])[0].partition("=")
            env[k] = v
        elif line.startswith("ExecStart="):
            argv = shlex.split(line[len("ExecStart="):])
        elif line.startswith("WorkingDirectory="):
            # As systemd reads it: the value as it is, no quotes taken off, %% is % (#232).
            cwd = line[len("WorkingDirectory="):].replace("%%", "%")
            if not cwd.startswith("/"):
                print(f"{unit}:{line}: WorkingDirectory= path is not absolute", file=sys.stderr)
                sys.exit(1)
    return argv, env, cwd

rc = 0
# A sandbox's job (and the login-session probe) goes to the sandbox tests'
# launchctl stand-in, which keeps its own jobs.
if name == "launchctl" and (any(".sandbox." in a for a in args) or (args[:1] == ["print"] and args[1].count("/") == 1)):
    os.execv(sys.executable, [sys.executable, "SANDBOX_LAUNCHCTL", *args])
if name == "launchctl":
    if args[0] == "print":
        label = args[1].rsplit("/", 1)[1]
        rc = 0 if label in state and alive(state[label].get("pid", 0)) else 113
        if rc == 0:
            print("%s = {\n\tstate = running\n\tpid = %d\n}" % (label, state[label]["pid"]))
    elif args[0] == "bootstrap" and (home / "launchctl.bootstrap-fails").exists():
        # #327: launchd refuses the bootstrap, as for a label left loaded or disabled:
        # "always", or the number of bootstraps still to refuse.
        f = home / "launchctl.bootstrap-fails"
        left = f.read_text().strip()
        if left != "always":
            f.write_text(str(int(left) - 1)) if int(left) > 1 else f.unlink()
        print("Bootstrap failed: 5: Input/output error", file=sys.stderr)
        print("Try re-running the command as root for richer errors.", file=sys.stderr)
        sys.exit(5)
    elif args[0] in ("enable", "disable"):
        dis_file = home / "launchctl.disabled.json"
        dis = set(json.loads(dis_file.read_text())) if dis_file.exists() else set()
        label = args[1].rsplit("/", 1)[1]
        (dis.add if args[0] == "disable" else dis.discard)(label)
        dis_file.write_text(json.dumps(sorted(dis)))
    elif args[0] == "print-disabled":
        dis_file = home / "launchctl.disabled.json"
        dis = json.loads(dis_file.read_text()) if dis_file.exists() else []
        # As macOS 26 prints it, or older releases' booleans (launchctl.disabled-bool).
        word = "true" if (home / "launchctl.disabled-bool").exists() else "disabled"
        print("disabled services = {\n" + "".join(f'\t"{d}" => {word}\n' for d in dis) + "}")
    elif args[0] == "bootstrap":
        label, argv, env, cwd = launchd_spec(args[2])
        state[label] = {"plist": args[2]}
        start(label, argv, env, cwd)
    elif args[0] == "kickstart":
        label = args[-1].rsplit("/", 1)[1]
        stop(label)
        _, argv, env, cwd = launchd_spec(state[label]["plist"])
        start(label, argv, env, cwd)
    elif args[0] == "bootout":
        label = args[1].rsplit("/", 1)[1]
        stop(label)
        state.pop(label, None)
elif args == ["--version"]:
    # #358: $HOME/systemctl.version names an older systemd (Amazon Linux 2: "systemd 219").
    v = home / "systemctl.version"
    print(v.read_text().strip() if v.exists() else "systemd 252 (252.5)")
else:
    assert args[0] == "--user", args
    cmd = args[1:]
    # #302: a shell with no user bus; systemd's words, and nothing done.
    run = os.environ.get("XDG_RUNTIME_DIR", "")
    if (home / "systemctl.nobus").exists() and not (run and (Path(run) / "bus").exists()):
        print("Failed to connect to bus: No medium found", file=sys.stderr)
        sys.exit(1)
    # #391: as systemd does with Restart=always: a unit whose gateway ended on its own (exit 0
    # too; a stop through systemctl pops the pid, so a stopped unit stays down) runs again.
    for u, e in list(state.items()):
        f = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "systemd" / "user" / u
        if isinstance(e, dict) and e.get("pid") and not alive(e["pid"]) and f.exists() \
                and "Restart=always" in f.read_text().splitlines():
            start(u, *unit_spec(u))
    if cmd[0] == "daemon-reload":
        pass
    elif cmd[0] == "show":
        unit = cmd[-1]
        pid = state.get(unit, {}).get("pid", 0)
        print(pid if alive(pid) else 0)
    elif cmd[0] == "is-active":
        unit = cmd[-1]
        # systemctl.stayson: systemd keeps the unit active after a stop (#302).
        rc = 0 if alive(state.get(unit, {}).get("pid", 0)) or (home / "systemctl.stayson").exists() else 3
    elif cmd[:2] == ["enable", "--now"] or cmd[0] in ("restart", "start"):
        unit = cmd[-1]
        stop(unit)
        if (home / "systemctl.fails").exists():  # a start systemd refuses, in its own words
            print((home / "systemctl.fails").read_text().strip(), file=sys.stderr)
            sys.exit(1)
        argv, env, cwd = unit_spec(unit)
        start(unit, argv, env, cwd)
        state[unit]["enabled"] = True
    elif cmd[:2] == ["disable", "--now"]:
        unit = cmd[-1]
        stop(unit)
        state.pop(unit, None)
state_file.write_text(json.dumps(state))
sys.exit(rc)
'''

KC_CLI = r'''#!/bin/sh
# A fake Kiro Crew installer (cli.sh): records how it was run, then "installs"
# the asked version into $KIROCREW_VENV and links $HOME/.local/bin/kirocrew, as
# the real one does. LOG and TEMPLATE are this test's.
v=""; kas=on
while [ $# -gt 0 ]; do case "$1" in --version) v=$2; shift 2 ;; --no-kas) kas=off; shift ;; *) shift ;; esac; done
pipx=no; command -v pipx >/dev/null 2>&1 && pipx=yes
# The other tools of pipx's folder stay reachable (on Debian that folder is /usr/bin).
tools=no; command -v launchctl >/dev/null 2>&1 && command -v systemctl >/dev/null 2>&1 && tools=yes
printf 'version=%s venv=%s home=%s data=%s pipx-on-path=%s tools=%s cdn=%s kas=%s\n' "$v" "$KIROCREW_VENV" "$HOME" "$KIROCREW_HOME" "$pipx" "$tools" "${KIROCREW_CDN_BASE:-}" "$kas" >>"LOG"
[ -f "LOG.fails" ] && { mkdir -p "$KIROCREW_VENV/bin"; echo "pip failed" >&2; exit 1; }
[ -f "LOG.other" ] && v=$(cat "LOG.other")
cp -R TEMPLATE/. "$KIROCREW_VENV/" || exit 1
site=$(ls -d "$KIROCREW_VENV"/lib/python*/site-packages)
rm -rf "$site"/kirocrew-*.dist-info
mkdir "$site/kirocrew-$v.dist-info"
printf 'Metadata-Version: 2.1\nName: kirocrew\nVersion: %s\n' "$v" >"$site/kirocrew-$v.dist-info/METADATA"
mkdir -p "$HOME/.local/bin" && ln -sf "$KIROCREW_VENV/bin/kirocrew" "$HOME/.local/bin/kirocrew"
# #375: Kiro Crew is installed, then its built-in engine fails on an old glibc, as on Amazon Linux 2.
if [ -f "LOG.kas-fails" ] && [ "$kas" = on ]; then
  echo "this host's glibc (2.26) is older than KAS requires (glibc 2.28+) ... Nothing was installed." >&2
  exit 1
fi
'''


class Factory(Sandbox):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        # The template of a fresh core: the fake one, at no Kiro Crew version yet.
        self.template = root / "core-template"
        shutil.copytree(self.venv, self.template, symlinks=True)
        site = next(self.template.glob("lib/python*/site-packages"))
        for d in site.glob("kirocrew-*.dist-info"):
            shutil.rmtree(d)
        # Kiro Crew's installer (#206): a fake one, and a pipx on PATH it must not see, in the
        # folder of the fake launchctl and systemctl, which it must still see.
        self.kc_log = root / "kc-cli.log"
        self.kc_cli = root / "kc-cli.sh"
        self.kc_cli.write_text(KC_CLI.replace("LOG", str(self.kc_log)).replace("TEMPLATE", str(self.template)))
        fake = root / "fakebin"
        fake.mkdir()
        (fake / "pipx").write_text("#!/bin/sh\necho pipx must not run >&2\nexit 9\n")
        (fake / "pipx").chmod(0o755)
        (fake / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        for name in ("launchctl", "systemctl"):
            (fake / name).write_text(MANAGER.replace("PYTHON", sys.executable, 1)
                                     .replace("SANDBOX_LAUNCHCTL", str(root / "fake-launchctl" / "launchctl"), 1))
            (fake / name).chmod(0o755)
        (fake / "python3").chmod(0o755)
        # #358: loginctl answers Linger=yes when $HOME/loginctl.linger is there, else Linger=no.
        (fake / "loginctl").write_text('#!/bin/sh\n[ -f "$HOME/loginctl.linger" ] && echo Linger=yes || echo Linger=no\n')
        (fake / "loginctl").chmod(0o755)
        # macOS: `open` is the browser; a fake one records what it was given, and of a file it
        # was given (#637) the modes of its folder and of the file, and what it holds.
        for name in ("open", "xdg-open"):
            (fake / name).write_text(f'#!/bin/sh\necho "$*" >>"$HOME/{name}.log"\n'
                                     'for a in "$@"; do [ -f "$a" ] && { ls -ld "$(dirname "$a")" "$a" | cut -c1-10; '
                                     f'cat "$a"; }} >>"$HOME/{name}.files"; done\n')
            (fake / name).chmod(0o755)
        self.path = f"{fake}:{self.path}"
        self.fy = self.home / "kirocrew-factory"
        self.fy_port = _free_port()
        self.package = self.write_package(root / "kirocrew-factory-0123456789ab")

    def factory(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        # The caller's KIROCREW_CORE names the own gateway's core: factory never uses it.
        if (not args or args[0] not in ("start", "stop", "restart", "signin", "config")) and "--package" not in args \
                and not (env or {}).get("NO_PACKAGE"):
            args = (*args, "--package", str(self.package))
        return self.sh_env({"KIROCREW_CORE": str(self.venv), "IR_EE_KC_INSTALLER": str(self.kc_cli), **(env or {})},
                           "factory", *args)

    def write_package(self, root: Path) -> Path:
        """An unpacked installer bundle (tools/build_bundle.py): COMMIT, the
        tools, Factory Costs, the EE zip under ee/ and SHA256SUMS."""
        files = {
            "COMMIT": "0123456789abcdef0123456789abcdef01234567\n",
            "skills/kirocrew-factory/SKILL.md": "# the factory skill\n",
            "templates/AGENTS.md.tmpl": "agents\n",
            "factory/fcore.py": "print('fcore')\n",
            "tools/upgrade.py": "print('upgrade')\n",
            "ee-docs/config.md": "# config\n",
            "ee/issue-radar-ee-0.1.0.zip": "zip bytes\n",
            "apps/factory-costs/app.json": json.dumps({"name": "factory-costs", "version": "0.1.0"}),
            "apps/factory-costs/README.md": "# Factory Costs\n",
            "apps/factory-costs/assets/icon.svg": "<svg/>\n",
            "apps/factory-costs/backend/main.py": "print('costs')\n",
            "apps/factory-costs/ui/dist/index.mjs": "export {}\n",
            "apps/factory-costs/ui/icons/nav-idle.svg": "<svg/>\n",
            "apps/factory-costs/ui/src/App.tsx": "source, not shipped\n",
        }
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        sums = "".join(f"{hashlib.sha256((root / r).read_bytes()).hexdigest()}  {r}\n"
                       for r in sorted(files) if r != "COMMIT")
        (root / "SHA256SUMS").write_text(sums)
        return root

    def uninstall(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return self.sh_env({"KIROCREW_CORE": str(self.venv), **(env or {})}, "uninstall", *args)

    def manager(self, name: str) -> dict:
        f = self.home / f"{name}.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def kill_all(self) -> None:
        pid_file = self.fy / "factory.pid"  # #358: a gateway started as a plain process group
        if pid_file.exists():
            try:
                os.killpg(int(pid_file.read_text().split()[0]), signal.SIGKILL)
            except (OSError, ValueError, IndexError):
                pass
        for name in ("launchctl", "systemctl"):
            for entry in self.manager(name).values():
                pid = entry.get("pid") if isinstance(entry, dict) else None
                if pid:
                    try:
                        os.killpg(pid, signal.SIGKILL)
                    except OSError:
                        pass
        # #489: also every gateway the test started that neither file names any more (a stop
        # that gave up on it, a factory.pid written over, a second home).
        gateways.stop(self.gateways)


def _systems(value: str | None) -> list[str]:
    """The systems the `factory` fixture runs each test as (#416): IR_EE_TEST_SYSTEMS, a comma
    list of Darwin and Linux, or both when it is unset or names neither. factory-plan sets it to
    Linux on a merge request whose change cannot reach an OS branch; the default branch runs both."""
    asked = [s.strip() for s in (value or "").split(",")]
    return [s for s in ("Darwin", "Linux") if s in asked] or ["Darwin", "Linux"]


@pytest.fixture(params=_systems(os.environ.get("IR_EE_TEST_SYSTEMS")))
def factory(tmp_path: Path, request):
    fy = Factory(tmp_path)
    _system(fy, request.param)
    fy.system = request.param
    try:
        yield fy
    finally:
        fy.kill_all()


def test_the_systems_come_from_ir_ee_test_systems() -> None:
    """#416: factory-plan sets IR_EE_TEST_SYSTEMS=Linux on a merge request whose change cannot
    reach an OS branch; unset, or naming neither system, both run."""
    assert _systems(None) == _systems("") == _systems("BSD") == ["Darwin", "Linux"]
    assert _systems("Linux") == ["Linux"] and _systems(" Darwin ") == ["Darwin"]
    assert _systems("Linux,Darwin") == ["Darwin", "Linux"]


def _gateway_pid(fy: Factory) -> int:
    """The pid of the one service the test started (launchd or systemd)."""
    pids = [e["pid"] for name in ("launchctl", "systemctl") for e in fy.manager(name).values() if e.get("pid")]
    assert len(pids) == 1, pids
    return pids[0]


def _parent(pid: int) -> int:
    return int(subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True).stdout.strip() or 0)


def test_two_factory_gateways_with_their_own_homes_ports_cores_and_services(factory: Factory) -> None:
    own_before = factory.main_files()
    second, second_port = factory.home / "factory-two", _free_port()
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    r2 = factory.factory("--home", str(second), "--port", str(second_port))
    assert r2.returncode == 0, r2.stdout + r2.stderr

    for home, port in ((factory.fy, factory.fy_port), (second, second_port)):
        core = Path(f"{home}-core")
        # A1: a core of its own at the bundle's (ee.lock's) version, marked with its home.
        assert (core / ".ir-ee-factory-core").read_text().strip() == os.path.realpath(home)
        assert next(core.glob("lib/python*/site-packages/kirocrew-0.12.0.dist-info")).is_dir()
        env = json.loads((home / "gateway-env.json").read_text())
        assert env["KIROCREW_HOME"] == os.path.realpath(home) and env["KIROCREW_PORT"] == str(port)
        assert env["KIROCREW_BIND"] == "127.0.0.1"
        state = json.loads((home / "state.json").read_text())
        assert state["config"]["auto_update"] == "false"
        # #304: no approval cards on a factory gateway, set before its first start.
        assert state["config"]["agent.dangerously_skip_permissions"] == "true"
        # #683: no "Choose your look" modal on the factory gateway's first sign-in.
        assert state["config"]["dashboard.onboarded"] == "true"
        # #299: every chat of the gateway lists the factory skill of its tools; #460: from a
        # copy outside <home>/apps, where the core counts a skill as an app's and hides it.
        skills = os.path.realpath(home) + "/factory-skills"
        assert json.loads(state["config"]["skills.extra_paths"]) == [skills]
        assert (Path(skills) / "kirocrew-factory" / "SKILL.md").read_bytes() == (
            home / "apps" / "issue-radar-ee" / "data" / "package" / "skills" / "kirocrew-factory" / "SKILL.md").read_bytes()
        assert state["apps"]["issue-radar-ee"]["enabled"] is True
        # #568: no gateway-wide switch is written; each repository starts with merging and triage off.
        assert not (home / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json").exists()
    # One install per core, of the bundle's version, with Kiro Crew's installer into that core,
    # a HOME of its own inside the factory home and no pipx on its PATH (#206).
    runs = factory.kc_log.read_text().splitlines()
    assert len(runs) == 2 and all("version=0.12.0 " in r and "pipx-on-path=no" in r and "tools=yes" in r
                                  for r in runs), runs
    for home, run in zip((factory.fy, second), runs):
        assert f"venv={os.path.realpath(home)}-core " in run and f"data={os.path.realpath(home)} " in run, run
        assert f"home={os.path.realpath(home)}/tmp/kc-install-home " in run, run
    # The person's own `kirocrew` is not moved to a factory's core.
    assert not (factory.home / ".local" / "bin" / "kirocrew").is_symlink() or \
        "-core/" not in os.readlink(factory.home / ".local" / "bin" / "kirocrew")

    if factory.system == "Darwin":
        plists = sorted((factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*.plist"))
        assert len(plists) == 2
        labels = {plistlib.loads(p.read_bytes())["Label"] for p in plists}
        assert labels == set(factory.manager("launchctl"))
        for p in plists:
            d = plistlib.loads(p.read_bytes())
            assert d["StandardOutPath"] == "/dev/null" and d["RunAtLoad"] is True
            # Started again after a crash, not after a clean stop.
            assert d["KeepAlive"] == {"SuccessfulExit": False}
            assert d["ProgramArguments"][0].endswith("-core/bin/kirocrew")
        assert "bootstrap gui/" in (factory.home / "launchctl.log").read_text()
    else:
        units = sorted((factory.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*.service"))
        assert len(units) == 2 and {u.name for u in units} == set(factory.manager("systemctl"))
        assert all("Restart=always" in u.read_text().splitlines() for u in units)   # #391
        assert "--user enable --now" in (factory.home / "systemctl.log").read_text()

    registry = (factory.home / ".issue-radar-ee" / "factories").read_text().split("\n")
    assert f"{os.path.realpath(factory.fy)} {factory.fy_port}" in registry
    assert f"{os.path.realpath(second)} {second_port}" in registry
    # The own gateway's files (data home, shims, kirocrew command) are unchanged.
    assert factory.main_files() == own_before


def test_the_service_file_keeps_no_proxy_password_and_takes_any_home_name(factory: Factory) -> None:
    home = factory.home / "my--factory"
    env = {"HTTPS_PROXY": "http://user:pw-secret@proxy.example:3128", "NO_PROXY": "localhost"}
    r = factory.factory("--home", str(home), "--port", str(factory.fy_port), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "HTTPS_PROXY holds a user and password" in r.stderr
    if factory.system == "Darwin":
        (svc,) = (factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*.plist")
        d = plistlib.loads(svc.read_bytes())  # "--" in the home stays out of the XML comment
        assert d["EnvironmentVariables"]["NO_PROXY"] == "localhost"
        assert "HTTPS_PROXY" not in d["EnvironmentVariables"]
    else:
        (svc,) = (factory.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*.service")
        assert "NO_PROXY=localhost" in svc.read_text()
    assert "pw-secret" not in svc.read_text()


def test_a_busy_port_on_the_first_install_pins_nothing(factory: Factory) -> None:
    import socket
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", factory.fy_port))
        busy.listen()
        r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1 and "something else listens" in r.stderr, r.stdout + r.stderr
    assert not (factory.fy / ".ir-ee-factory").exists()
    assert not (factory.home / ".issue-radar-ee" / "factories").exists()
    # Another port on the same home works at once.
    other = _free_port()
    ok = factory.factory("--home", str(factory.fy), "--port", str(other))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert _health(other)


def test_a_start_by_the_service_never_takes_an_empty_kirocrew_command(factory: Factory) -> None:
    """The core fills an empty ~/.local/bin/kirocrew at every gateway start;
    the service starts it at login, after a crash and on restart, without
    install.sh around it."""
    (factory.home / ".local" / "bin" / "kirocrew").unlink()
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    restarted = factory.factory("restart", "--home", str(factory.fy))
    assert restarted.returncode == 0, restarted.stdout + restarted.stderr
    assert _health(factory.fy_port)
    link = factory.home / ".local" / "bin" / "kirocrew"
    assert not link.exists() and not link.is_symlink()
    env = json.loads((factory.fy / "gateway-env.json").read_text())
    assert env["PATH"].split(":")[0] == f"{factory.fy}-core/bin"


def test_a_zip_for_another_kiro_crew_leaves_the_factory_as_it_is(factory: Factory) -> None:
    """An install keeps the factory's Kiro Crew: a zip for another one is refused before
    anything changes, and the message names both versions (#170)."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    core = Path(f"{factory.fy}-core")
    site = next(core.glob("lib/python*/site-packages"))
    # The core an earlier zip installed: another Kiro Crew version.
    shutil.rmtree(next(site.glob("kirocrew-*.dist-info")))
    (site / "kirocrew-0.11.0.dist-info").mkdir()
    (site / "kirocrew-0.11.0.dist-info" / "METADATA").write_text("Metadata-Version: 2.1\nName: kirocrew\nVersion: 0.11.0\n")
    r = factory.factory("--home", str(factory.fy))
    assert r.returncode == 1 and "the factory's core is kirocrew 0.11.0 and this zip is built for 0.12.0" in r.stderr, \
        r.stdout + r.stderr
    assert "operation B" in r.stderr
    assert "nothing was changed" in r.stderr
    assert [d.name for d in site.glob("kirocrew-*.dist-info")] == ["kirocrew-0.11.0.dist-info"]
    assert factory.kc_log.read_text().count("version=0.12.0 ") == 1
    assert _health(factory.fy_port)  # still running, untouched


def test_a_stop_signals_only_the_services_own_processes(factory: Factory) -> None:
    """A stranger that listens on the factory's port while its service is
    down is never taken for the gateway."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    stranger = subprocess.Popen([sys.executable, "-c",
                                 "import socket,time;s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(('127.0.0.1',%d));s.listen();time.sleep(60)" % factory.fy_port],
                                start_new_session=True)
    try:
        time.sleep(0.5)
        assert stranger.poll() is None  # it listens
        r = factory.factory("stop", "--home", str(factory.fy))
        assert r.returncode == 0, r.stdout + r.stderr
        assert stranger.poll() is None
    finally:
        stranger.kill()
        stranger.wait()


def test_the_own_gateways_configured_port_is_refused(factory: Factory) -> None:
    own = _free_port()
    (factory.home / ".kiro" / "crew" / "config.json").write_text(
        json.dumps({"agent": {"apps_trusted": ["other-app"]}, "dashboard": {"url": f"http://127.0.0.1:{own}"}}))
    r = factory.factory("--home", str(factory.fy), "--port", str(own))
    assert r.returncode == 1 and "your own gateway's port" in r.stderr, r.stdout + r.stderr
    assert not factory.fy.exists()


def test_the_refusals_of_a_home_or_port_another_gateway_uses(factory: Factory) -> None:
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    other = factory.home / "factory-two"
    taken = factory.factory("--home", str(other), "--port", str(factory.fy_port))
    assert taken.returncode == 1 and "uses it" in taken.stderr, taken.stderr
    moved = factory.factory("--home", str(factory.fy), "--port", str(_free_port()))
    assert moved.returncode == 1 and f"uses port {factory.fy_port}" in moved.stderr, moved.stderr
    own = factory.factory("--home", str(other), "--port", "5476")
    assert own.returncode == 1 and "your own gateway's port" in own.stderr, own.stderr
    sandbox_home = factory.home / "ir-ee-sandbox"
    sandbox_home.mkdir()
    (sandbox_home / ".ir-ee-sandbox").touch()
    sb = factory.factory("--home", str(sandbox_home), "--port", str(_free_port()))
    assert sb.returncode == 1 and "sandbox home" in sb.stderr, sb.stderr
    stray = factory.home / "factory-three-core"
    stray.mkdir()
    core = factory.factory("--home", str(factory.home / "factory-three"), "--port", str(_free_port()))
    assert core.returncode == 1 and "is not the core install.sh factory made" in core.stderr, core.stderr
    assert not other.exists()


def test_a_restart_goes_through_the_service(factory: Factory) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    before = _gateway_pid(factory)
    assert _parent(before) != os.getpid()
    r = factory.factory("restart", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    after = _gateway_pid(factory)
    assert after != before
    log = (factory.home / ("launchctl.log" if factory.system == "Darwin" else "systemctl.log")).read_text()
    assert ("kickstart -k" in log) if factory.system == "Darwin" else ("--user restart" in log)
    # A second run with the same bundle leaves the running gateway alone.
    again = factory.factory("--home", str(factory.fy))
    assert again.returncode == 0 and "runs with this bundle's app" in again.stdout, again.stdout + again.stderr
    assert _gateway_pid(factory) == after


def _function(name: str) -> str:
    """The text of one shell function of install.sh, from its line `name() {` to its `}`."""
    text = (Path(__file__).resolve().parents[2] / "install.sh").read_text()
    start = text.index(f"\n{name}() {{\n")
    return text[start:text.index("\n}\n", start)]


def test_no_command_line_of_signin_carries_the_link() -> None:
    """#637: `open` and `xdg-open` are given the page's path. The token reaches the page only
    through the shell's own printf, which starts no process."""
    body = _function("fy_signin")
    calls = [line for line in body.splitlines() if re.search(r"\b(xdg-)?open\b", line) and not line.lstrip().startswith("#")
             and "echo" not in line]
    assert calls and all("tok" not in line and "token=" not in line for line in calls), calls
    assert '"$page"' in "".join(calls)


def test_signin_opens_only_a_loopback_url_of_its_own_port(factory: Factory) -> None:
    """#637: the browser is given a file that redirects to the link, never the link itself: a
    command line is in the process list for every user of the machine, and the link is a password.
    The file is mode 0600 in a folder of mode 0700 and is gone a little later."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    r = factory.factory("signin", "--home", str(factory.fy), env={"IR_EE_SIGNIN_KEEP": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    opener = "open" if factory.system == "Darwin" else "xdg-open"
    opened = (factory.home / f"{opener}.log").read_text().split()
    assert len(opened) == 1 and "tok-" not in opened[0] and "token=" not in opened[0], opened
    page = Path(opened[0])
    assert page.name == "signin.html" and page.parent.parent == factory.fy / "tmp", page
    seen = (factory.home / f"{opener}.files").read_text().splitlines()
    modes, html = seen[:2], "\n".join(seen[2:])
    assert modes == ["drwx------", "-rw-------"], modes
    # #683: the link lands on the Issue Radar EE page, not on the core's start page.
    link = f"http://127.0.0.1:{factory.fy_port}/apps/issue-radar-ee?token=tok-{factory.fy_port}"
    assert f'http-equiv="refresh" content="0;url={link}"' in html and f'location.replace("{link}")' in html, html
    deadline = time.monotonic() + 15
    while page.parent.exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not page.parent.exists(), "the sign-in page is still there"
    # The link is a password: never in the output, never in a file of the home.
    assert "token=" not in r.stdout + r.stderr
    assert not [p for p in factory.fy.rglob("*") if p.is_file() and b"tok-" in p.read_bytes() and p.name != "calls.log"]

    # The link is a password: `--print` prints it to a terminal only (#683, the owner's decision B).
    printed = factory.factory("signin", "--home", str(factory.fy), "--print")
    assert printed.returncode == 1 and "not a terminal" in printed.stderr
    assert "token=" not in printed.stdout + printed.stderr


def test_uninstall_from_another_gateways_shell_changes_nothing_of_that_gateway(factory: Factory) -> None:
    second, second_port = factory.home / "factory-two", _free_port()
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    assert factory.factory("--home", str(second), "--port", str(second_port)).returncode == 0
    keep = _tree(second)
    keep.pop("calls.log", None)
    keep_core = _tree(Path(f"{second}-core"))
    own_before = factory.main_files()

    # A shell of the second gateway (its KIROCREW_HOME and port) removes the first.
    shell = {"KIROCREW_HOME": str(second), "KIROCREW_PORT": str(second_port)}
    nohome = factory.uninstall("--purge", "--yes", env=shell)
    assert nohome.returncode == 1 and "needs --home" in nohome.stderr
    own = factory.uninstall("--home", str(factory.home / ".kiro" / "crew"), "--purge", "--yes", env=shell)
    assert own.returncode == 1 and "own gateway's data home" in own.stderr
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--yes", env=shell)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not factory.fy.exists() and not Path(f"{factory.fy}-core").exists()
    now = _tree(second)
    now.pop("calls.log", None)
    assert now == keep and _tree(Path(f"{second}-core")) == keep_core
    assert (factory.home / ".issue-radar-ee" / "factories").read_text().split() == [os.path.realpath(second), str(second_port)]
    # The second still runs; the shims root stays while it has a gateway folder.
    assert subprocess.run(["curl", "-fsS", f"http://127.0.0.1:{second_port}/api/health"], capture_output=True).returncode == 0
    assert (factory.home / ".issue-radar-ee").is_dir()
    assert factory.main_files() == own_before
    if factory.system == "Darwin":
        assert len(list((factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*"))) == 1
    else:
        assert len(list((factory.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*"))) == 1


def test_purge_of_the_last_factory_keeps_the_root_while_the_own_gateway_has_ee(factory: Factory) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    (factory.home / ".kiro" / "crew" / "apps" / "issue-radar-ee").mkdir(parents=True)
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (factory.home / ".issue-radar-ee" / "bin" / "ee-shim").read_text() == "main gateway's shim\n"
    assert not (factory.home / ".issue-radar-ee" / "factories").exists()
    shutil.rmtree(factory.home / ".kiro" / "crew" / "apps" / "issue-radar-ee")
    # Nothing is left to remove, and a later install starts clean.
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (factory.home / ".issue-radar-ee" / "bin").exists()


def test_the_service_keeps_the_cores_workspace_inside_the_home(factory: Factory) -> None:
    """#238: the core's sessions went to ~/workplace/kirocrew-workspace, an own gateway's folder too."""
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    (svc,) = _service_files(factory)
    # The folder keeps the name kirocrew-workspace: the shims tell a crew's session by
    # `kirocrew-workspace/dashboard_crew-<id>` (ee_shim.pick_role).
    ws = f"{os.path.realpath(factory.fy)}/kirocrew-workspace"

    def workspace() -> str | None:
        if factory.system == "Darwin":
            return plistlib.loads(svc.read_bytes())["EnvironmentVariables"].get("KIROCREW_WORKSPACE")
        found = [x for x in svc.read_text().splitlines() if x.startswith('Environment="KIROCREW_WORKSPACE=')]
        return found[0][len('Environment="KIROCREW_WORKSPACE='):-1] if found else None

    assert workspace() == ws
    # What the core writes outside the home with no setting is named, not "not touched".
    assert "not touched" not in r.stdout
    assert f"~/.kiro/crew/run/gateway-{factory.fy_port}.home" in r.stdout and "crew-auth-staging" in r.stdout
    # A service an earlier release wrote, without the setting, is written again at the next install.
    text = svc.read_text()
    if factory.system == "Darwin":
        old = "".join(x + "\n" for x in text.splitlines() if "KIROCREW_WORKSPACE" not in x)
    else:
        old = "".join(x + "\n" for x in text.splitlines() if not x.startswith('Environment="KIROCREW_WORKSPACE='))
    svc.write_text(old)
    assert workspace() is None
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert workspace() == ws


CDN_OFF = "https://127.0.0.1:9"


def test_a_factory_gateway_offers_no_update_of_kiro_crew_and_its_core_installs_from_the_real_feed(
        factory: Factory) -> None:
    """#652: the gateway, its service file and its launcher carry KIROCREW_CDN_BASE pointing where
    nothing listens, so the dashboard offers no update of Kiro Crew; the core's own install never
    gets it, also from a shell that has it (a chat of the factory gateway). `install.sh check`
    names a service file without it, and the next install writes it again."""
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port),
                        env={"KIROCREW_CDN_BASE": CDN_OFF})
    assert r.returncode == 0, r.stdout + r.stderr
    env = json.loads((factory.fy / "gateway-env.json").read_text())
    assert env["KIROCREW_CDN_BASE"] == CDN_OFF and env["KIRO_NO_AUTO_UPDATE"] == "1"
    (svc,) = _service_files(factory)

    def in_service() -> str | None:
        if factory.system == "Darwin":
            return plistlib.loads(svc.read_bytes())["EnvironmentVariables"].get("KIROCREW_CDN_BASE")
        found = [x for x in svc.read_text().splitlines() if x.startswith('Environment="KIROCREW_CDN_BASE=')]
        return found[0][len('Environment="KIROCREW_CDN_BASE='):-1] if found else None

    assert in_service() == CDN_OFF
    assert f"'KIROCREW_CDN_BASE={CDN_OFF}'" in (factory.fy / "bin" / "kirocrew").read_text()
    # The core's install: no KIROCREW_CDN_BASE, so it reads the real feed.
    (run,) = factory.kc_log.read_text().splitlines()
    assert " cdn= " in run, run
    check_env = {"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}
    r = factory.sh_env(check_env, "check")
    assert "update offer" not in r.stdout, r.stdout + r.stderr
    # A service an earlier release wrote, without it: a problem, and the next install writes it again.
    text = svc.read_text()
    if factory.system == "Darwin":
        old = text.replace(f"    <key>KIROCREW_CDN_BASE</key><string>{CDN_OFF}</string>\n", "")
    else:
        old = "".join(x + "\n" for x in text.splitlines() if not x.startswith('Environment="KIROCREW_CDN_BASE='))
    assert old != text
    svc.write_text(old)
    assert in_service() is None
    r = factory.sh_env(check_env, "check")
    assert r.returncode == 3, r.stdout + r.stderr
    assert "update offer: Kiro Crew's own update offer is on: upgrade the factory to turn it off" in r.stdout
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert in_service() == CDN_OFF
    assert "update offer" not in factory.sh_env(check_env, "check").stdout
    # The person's own gateway is not asked about it.
    other = factory.root / "plain-home"
    other.mkdir()
    assert "update offer" not in factory.sh_env({"KIROCREW_HOME": str(other)}, "check").stdout


def test_the_cores_install_takes_no_environment_of_the_gateway() -> None:
    """#652: fy_kc_install builds its own environment (env -i) and never from sb_env_args, so the
    address that turns the update offer off never reaches Kiro Crew's installer."""
    body = _function("fy_kc_install")
    assert "env -i " in body and "sb_env_args" not in body and "SB_ENV" not in body
    assert "KIROCREW_CDN_BASE" not in body


def test_purge_removes_its_crews_work_folders_and_pointer_and_lists_what_stays(factory: Factory) -> None:
    """#238: `uninstall --purge` left the crews' work folders, the core's pointer and the
    person's credential file, and said nothing about them."""
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    h, fy, port = factory.home, Path(os.path.realpath(factory.fy)), factory.fy_port
    data = fy / "apps" / "issue-radar-ee" / "data"
    crews = data / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    ws = h / "ee-ws"
    ours, theirs, odd = ws / "c_aaaaaa1", ws / "c_bbbbbb2", ws / "shared"
    for d in (ours, theirs, odd):
        (d / "repo").mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": str(ours),
                                                      "worktree_root": str(ours)}))
    # A record whose folder is not named by its id: never removed.
    (crews / "c_cccccc3.json").write_text(json.dumps({"id": "c_cccccc3", "workspace": str(odd)}))
    old = h / "workplace" / "kirocrew-workspace"
    (old / "dashboard_crew-c_aaaaaa1").mkdir(parents=True)
    (old / "dashboard_crew-c_bbbbbb2").mkdir()
    (old / "_consolidate").mkdir()
    run = h / ".kiro" / "crew" / "run"
    run.mkdir(parents=True)
    (run / f"gateway-{port}.home").write_text(f"{fy}\n/x/kirocrew\n")
    (run / f"gateway-{port}.home.lock").write_text("")
    (run / "gateway-5999.home").write_text(f"{h / 'other'}\n")
    # The same port, now another home's (a later gateway took it): see the second purge below.
    (h / ".kiro" / "crew-auth-staging").mkdir()
    token = h / "my-gitlab-token"
    token.write_text("glpat-NotAValue\n")
    (data / "config.json").write_text(json.dumps({"credentials": {
        "op": {"kind": "file", "path": str(token), "key": "x"},
        "own": {"kind": "file", "path": str(fy / "secrets.yaml"), "key": "y"}}}))

    r = factory.uninstall("--home", str(factory.fy), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not ours.exists() and theirs.is_dir() and odd.is_dir()
    assert not (old / "dashboard_crew-c_aaaaaa1").exists() and (old / "dashboard_crew-c_bbbbbb2").is_dir()
    assert not (run / f"gateway-{port}.home").exists() and not (run / f"gateway-{port}.home.lock").exists()
    assert (run / "gateway-5999.home").exists() and token.exists()
    assert f"removed {ours} (a crew's work folder)" in r.stdout
    left = r.stdout.split("left on this machine:\n", 1)[1]
    for want in (f"{h / '.kiro' / 'crew-auth-staging'}: ", f"{old / '_consolidate'}: ", "kiro-cli and its sign-in: ",
                 f"{token}: the person's own credential file"):
        assert want in left, left
    assert str(fy / "secrets.yaml") not in r.stdout
    assert "glpat-NotAValue" not in r.stdout + r.stderr
    # A pointer of the same port that names another home is that home's: it and its lock stay.
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    (run / f"gateway-{port}.home").write_text(f"{h / 'another-factory'}\n")
    (run / f"gateway-{port}.home.lock").write_text("")
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (run / f"gateway-{port}.home").read_text() == f"{h / 'another-factory'}\n"
    assert (run / f"gateway-{port}.home.lock").exists()


def _plan(out: str) -> tuple[list[str], str]:
    """The lines of a printed plan (from `plan:` to before `digest:`) and its digest."""
    lines = out.splitlines()
    i = next(i for i, ln in enumerate(lines) if ln.startswith("plan: "))
    j = next(j for j, ln in enumerate(lines) if ln.startswith("digest: "))
    return lines[i:j], lines[j].removeprefix("digest: ")


def _on_terminal(factory: Factory, *args: str, answer: str, argv: list[str] | None = None,
                 cwd: Path | None = None) -> tuple[int, str]:
    """#526: `install.sh uninstall *args*` (or *argv* + *args*) with a terminal (a pty) on its input
    and output, answering *answer* once it asks for the yes. (exit code, everything it printed)."""
    import pty
    import select

    env = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
           "KIROCREW_CORE": str(factory.venv)}
    master, slave = pty.openpty()
    p = subprocess.Popen([*(argv or ["bash", str(factory.bundle / "install.sh"), "uninstall"]), *args],
                         stdin=slave, stdout=slave, stderr=slave, env=env, close_fds=True, cwd=cwd)
    os.close(slave)
    out, sent, deadline = b"", False, time.monotonic() + 120
    try:
        while time.monotonic() < deadline:
            if not select.select([master], [], [], 1)[0]:
                if p.poll() is not None:
                    break
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError:   # the child closed the terminal
                break
            if not chunk:
                break
            out += chunk
            if not sent and b"type: yes, delete" in out:
                os.write(master, (answer + "\n").encode())
                sent = True
    finally:
        os.close(master)
        if p.poll() is None:
            p.kill()
    return p.wait(timeout=60), out.decode(errors="replace").replace("\r\n", "\n")


def _confirm(factory: Factory, *args: str, cwd: Path | None = None):
    """`install.sh uninstall *args*` (with --confirm) on a terminal, answered `yes, delete <home's
    folder name>` (#526); stdout and stderr are the terminal's one stream."""
    from types import SimpleNamespace

    rc, out = _on_terminal(factory, *args, answer=f"yes, delete {Path(os.path.realpath(factory.fy)).name}", cwd=cwd)
    return SimpleNamespace(returncode=rc, stdout=out, stderr=out)


def _ops(home: Path) -> list[list[str]]:
    """The lines of ~/.issue-radar-ee/operations.log, split at their tabs."""
    log = home / ".issue-radar-ee" / "operations.log"
    return [ln.split("\t") for ln in log.read_text().splitlines()] if log.exists() else []


def test_a_deletion_is_tied_to_the_plan_the_person_was_shown(factory: Factory) -> None:
    """#286, design agent-operates-gateway section 9: `--plan` deletes nothing and prints what would go
    with its digest; `--confirm` with a digest of another plan deletes nothing and prints the plan of
    now; the plan's own digest deletes it, and every changing command leaves a line in operations.log."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = Path(os.path.realpath(factory.fy))
    core = Path(f"{fy}-core")
    made = _ops(factory.home)
    assert len(made) == 1, made
    assert made[0][1].startswith(f"install.sh factory --home {factory.fy} --port {factory.fy_port} --package ")
    assert made[0][2:] == [str(fy), "ok", "-", "-"]

    r = factory.uninstall("--home", str(factory.fy), "--purge", "--plan")
    assert r.returncode == 0, r.stdout + r.stderr
    lines, digest = _plan(r.stdout)
    assert digest == hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()
    plan = "\n".join(lines)
    assert lines[0] == f"plan: install.sh uninstall --home {fy} --purge"
    for want in (f"delete: the home {fy} (about ", f"delete: the core {core}\n", "delete: the login service ",
                 "delete: its line in ~/.issue-radar-ee/factories"):
        assert want in plan + "\n", plan
    assert fy.is_dir() and core.is_dir() and _health(factory.fy_port) and _service_files(factory)
    assert _ops(factory.home) == made   # a plan changes nothing and leaves no line

    # The plan changed after it was shown (a crew made a work folder): refused, nothing deleted.
    ws = factory.home / "ee-ws" / "c_aaaaaa1"
    (ws / "repo").mkdir(parents=True)
    crews = fy / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": str(ws)}))
    said = f"yes, delete {fy.name}"
    rc, out = _on_terminal(factory, "--home", str(factory.fy), "--purge", "--confirm", digest, answer=said)
    assert rc == 1 and "the plan changed since it was shown" in out, out
    now, fresh = _plan(out.split("install.sh: refusing")[0])
    assert fresh != digest and f"delete: {ws} (a crew's work folder)" in now
    assert fy.is_dir() and core.is_dir() and ws.is_dir() and _health(factory.fy_port)
    # --plan never deletes; a plan with --yes or --confirm, or --confirm with no digest, is refused.
    for args in (("--plan", "--yes"), ("--plan", "--confirm", fresh), ("--confirm", "abc"), ("--yes", "--confirm", fresh)):
        assert factory.uninstall("--home", str(factory.fy), "--purge", *args).returncode == 2, args
    assert fy.is_dir()

    # #526: other words on the terminal delete nothing.
    rc, out = _on_terminal(factory, "--home", str(factory.fy), "--purge", "--confirm", fresh, answer="yes")
    assert rc == 1 and f'the answer was not "yes, delete {fy.name}"; nothing was deleted' in out, out
    assert fy.is_dir() and core.is_dir() and ws.is_dir() and _health(factory.fy_port)
    rc, out = _on_terminal(factory, "--home", str(factory.fy), "--purge", "--confirm", fresh, answer=f"  {said} ")
    assert rc == 0, out
    assert f"delete: {ws} (a crew's work folder)" in out and f"type: yes, delete {fy.name}" in out
    assert not fy.exists() and not core.exists() and not ws.exists() and not _service_files(factory)
    refused, wrong, done = _ops(factory.home)[-3:]
    assert refused[1:5] == [f"install.sh uninstall --home {factory.fy} --purge --confirm {digest}", str(fy),
                            "exit 1", digest] and refused[5] == "-"
    assert wrong[3:6] == ["exit 1", fresh, "-"]
    user = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    assert done[1:] == [f"install.sh uninstall --home {factory.fy} --purge --confirm {fresh}", str(fy), "ok", fresh,
                        f"confirmed on the terminal by {user}: {said}"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", done[0])
    # The log is outside the home: it survives the purge, and --yes still works for a person.
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    assert factory.uninstall("--home", str(factory.fy), "--purge", "--yes").returncode == 0
    assert _ops(factory.home)[-1][1:4] == [f"install.sh uninstall --home {factory.fy} --purge --yes", str(fy), "ok"]


def test_a_confirm_with_no_terminal_or_with_said_deletes_nothing(factory: Factory) -> None:
    """#526: `install.sh uninstall --confirm` reads the person's yes on a terminal. Run with no
    terminal on its input (an agent's shell, a pipe), even with the plan's own digest, it deletes
    nothing, exits 1 and names the command for the person's terminal; `--said` is refused the same
    way and leaves no line in operations.log."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = Path(os.path.realpath(factory.fy))
    _lines, digest = _plan(factory.uninstall("--home", str(factory.fy), "--purge", "--plan").stdout)
    before = _ops(factory.home)
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--confirm", digest)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "there is none here; nothing was deleted" in r.stderr, r.stderr
    assert f"uninstall --home {factory.fy} --purge --confirm {digest}" in r.stderr, r.stderr
    assert fy.is_dir() and _health(factory.fy_port) and _service_files(factory)
    assert _ops(factory.home)[-1][3:6] == ["exit 1", digest, "-"]
    # carrier's line, when carrier gave one.
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--confirm", digest,
                          env={"IR_EE_CONFIRM_LINE": f"carrier remove {fy.name} --purge --confirm {digest}"})
    assert r.returncode == 1 and f"terminal: carrier remove {fy.name} --purge --confirm {digest}" in r.stderr, r.stderr
    n = len(_ops(factory.home))
    for args in (("--confirm", digest, "--said", f"yes, delete {fy.name}"), ("--yes", "--said", "yes")):
        r = factory.uninstall("--home", str(factory.fy), "--purge", *args)
        assert r.returncode == 1 and "refusing --said" in r.stderr, (args, r.stdout + r.stderr)
    rc, out = _on_terminal(factory, "--home", str(factory.fy), "--purge", "--confirm", digest, "--said", "yes",
                           answer=f"yes, delete {fy.name}")
    assert rc == 1 and "refusing --said" in out, out
    assert fy.is_dir() and _health(factory.fy_port) and len(_ops(factory.home)) == n
    assert len(before) < n


def test_a_confirmed_purge_deletes_only_what_its_plan_named(factory: Factory) -> None:
    """#286, review of d7812566: a crew record that changes after the plan was checked (here, while
    the service stops) adds nothing to what the confirmed purge deletes."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = Path(os.path.realpath(factory.fy))
    crews = fy / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    shown, late = factory.home / "ee-ws" / "c_aaaaaa1", factory.home / "ee-ws" / "c_bbbbbb2"
    for d in (shown, late):
        (d / "repo").mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": str(shown)}))
    lines, digest = _plan(factory.uninstall("--home", str(factory.fy), "--purge", "--plan").stdout)
    assert f"delete: {shown} (a crew's work folder)" in lines and not [ln for ln in lines if str(late) in ln]
    # #330, review round 3 of !361: a crew process that starts while the service stops (after the
    # plan was checked) is not in the plan: it is left running, and listed.
    pidfile = factory.home / "late.pid"
    (factory.home / "on-stop.py").write_text(
        f"from pathlib import Path\nimport subprocess\nPath({str(crews / 'c_bbbbbb2.json')!r}).write_text("
        f"{json.dumps({'id': 'c_bbbbbb2', 'workspace': str(late)})!r})\n"
        f"p = subprocess.Popen(['sleep', '300'], cwd={str(shown / 'repo')!r}, start_new_session=True)\n"
        f"Path({str(pidfile)!r}).write_text(str(p.pid))\n")
    r = _confirm(factory, "--home", str(factory.fy), "--purge", "--confirm", digest)
    pid = int(pidfile.read_text()) if pidfile.exists() else 0
    try:
        assert r.returncode == 0, r.stdout + r.stderr
        assert not (factory.home / "on-stop.py").exists(), "the service was not stopped through the stand-in"
        assert not shown.exists() and (late / "repo").is_dir() and not fy.exists()
        assert f"{late}: a crew's work folder; not in the plan that was confirmed" in r.stdout
        assert pid and f"stopped pid {pid} " not in r.stdout
        os.kill(pid, 0)   # still running
        left = r.stdout.split("left on this machine:\n", 1)[1]
        assert f"pid {pid} (" in left and "a process its crews started; not in the plan that was confirmed" in left, left
    finally:
        if pid:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_a_purge_names_the_crews_folders_and_processes_and_only_what_exists(factory: Factory) -> None:
    """#330, the stand check of v0.2.3: after `--purge` the crews' work folder (a record that names
    no workspace works in <crew_ws>/<crew id>) and a process a crew had started were still there,
    and the plan named neither; a second plan after a plain uninstall named the service already
    gone but not the pointer's lock; the three files beside the core went unnamed."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = Path(os.path.realpath(factory.fy))
    core, port = Path(f"{fy}-core"), factory.fy_port
    crews = fy / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": "", "worktree_root": ""}))
    ws = factory.home / "ee-ws" / "c_aaaaaa1"
    (ws / "repo").mkdir(parents=True)
    other = factory.home / "ee-ws" / "c_bbbbbb2"   # another gateway's crew: not this factory's
    other.mkdir()
    (Path(f"{core}-python") / "bin").mkdir(parents=True)
    Path(f"{core}.update.lock").write_text("")
    Path(f"{core}-current").symlink_to(core)
    procs: list[subprocess.Popen] = []
    try:
        # A plain uninstall first, as on the stand: the service and the shims' bin go.
        lines, digest = _plan(factory.uninstall("--home", str(factory.fy), "--plan").stdout)
        assert _confirm(factory, "--home", str(factory.fy), "--confirm", digest).returncode == 0
        # The crew's processes start after it (the stand's second round): the plain uninstall
        # stops the ones that run before it (#350).
        # A crew's app server, in its own session, so it outlives the gateway's process group.
        server = subprocess.Popen(["sleep", "300"], cwd=ws / "repo", start_new_session=True)
        # One that ignores TERM: the purge's KILL after 5 s ends it (review round 4 of !361).
        stubborn = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, "
                                     "signal.SIG_IGN); time.sleep(300)"], cwd=ws, start_new_session=True)
        procs += [server, stubborn]
        run = factory.home / ".kiro" / "crew" / "run"
        run.mkdir(parents=True, exist_ok=True)
        lock = run / f"gateway-{port}.home.lock"   # the gateway stopped: its pointer went, its lock stayed
        lock.write_text("")
        (run / f"gateway-{port}.home").unlink(missing_ok=True)

        # Run from the crew's own folder (review round 4 of !361): this command's shells are not
        # a crew's, so the plan is the same twice and its confirm is not refused.
        env = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
               "KIROCREW_CORE": str(factory.venv)}
        inside = lambda *a: subprocess.run(["bash", str(factory.bundle / "install.sh"), "uninstall", *a],
                                           capture_output=True, text=True, env=env, cwd=ws, timeout=120)
        time.sleep(1)
        r = inside("--home", str(factory.fy), "--purge", "--plan")
        assert r.returncode == 0, r.stdout + r.stderr
        lines, digest = _plan(r.stdout)
        assert _plan(inside("--home", str(factory.fy), "--purge", "--plan").stdout)[1] == digest
        plan = "\n".join(lines)
        assert not [ln for ln in lines if ln.startswith("delete: the login service")], plan
        assert len(lines) == len(set(lines)), plan
        for want in (f"delete: {ws} (a crew's work folder)", f"delete: {lock} (the core's pointer to this home",
                     f"delete: {core}-current (the core's launch link)", f"delete: {core}-python (the core's Python)",
                     f"delete: {core}.update.lock (the core's update lock)"):
            assert want in plan, plan
        assert str(other) not in plan
        stops = sorted(ln.rsplit(", pid ", 1)[1] for ln in lines if ln.startswith("stop: "))
        assert stops == sorted(f"{p.pid} (a process its crews started)" for p in (server, stubborn)), plan
        assert [ln for ln in lines if ln.startswith("stop: sleep") or ln.startswith("stop: sleep 300")], plan

        r = _confirm(factory, "--home", str(factory.fy), "--purge", "--confirm", digest, cwd=ws)
        assert r.returncode == 0, r.stdout + r.stderr
        assert server.wait(timeout=10) is not None and stubborn.wait(timeout=10) == -signal.SIGKILL
        assert f"stopped pid {server.pid} (" in r.stdout and f"stopped pid {stubborn.pid} (" in r.stdout
        assert not ws.exists() and other.is_dir() and not lock.exists() and not fy.exists() and not core.exists()
        for gone in (f"{core}-current", f"{core}-python", f"{core}.update.lock"):
            assert not os.path.lexists(gone), gone
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()


def test_a_plain_uninstall_names_and_stops_the_processes_its_crews_started(factory: Factory) -> None:
    """#350, the stand run of !361: a plain uninstall ended a crew's server and neither its plan
    nor its output named it. The plan names it with a `stop:` line, the output says it stopped it,
    and the process table agrees; no folder of the crews goes (that is --purge)."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = Path(os.path.realpath(factory.fy))
    crews = fy / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": "", "worktree_root": ""}))
    ws = factory.home / "ee-ws" / "c_aaaaaa1"
    (ws / "repo").mkdir(parents=True)
    elsewhere = factory.home / "elsewhere"
    elsewhere.mkdir()
    # A crew's server in its own session (it outlives the stand-in service), and a process of
    # this user that no crew started.
    server = subprocess.Popen(["sleep", "301"], cwd=ws / "repo", start_new_session=True)
    other = subprocess.Popen(["sleep", "302"], cwd=elsewhere, start_new_session=True)
    try:
        time.sleep(1)
        r = factory.uninstall("--home", str(factory.fy), "--plan")
        assert r.returncode == 0, r.stdout + r.stderr
        lines, digest = _plan(r.stdout)
        plan = "\n".join(lines)
        stops = [ln for ln in lines if ln.startswith("stop: ")]
        # The command line on Linux (/proc), the program's name on macOS (lsof).
        assert len(stops) == 1 and stops[0].startswith("stop: sleep"), plan
        assert stops[0].endswith(f", pid {server.pid} (a process its crews started)"), plan
        assert not [ln for ln in lines if str(ws) in ln], plan
        assert lines.index(stops[0]) < lines.index(next(ln for ln in lines if ln.startswith("stays: the home"))), plan

        r = _confirm(factory, "--home", str(factory.fy), "--confirm", digest)
        assert r.returncode == 0, r.stdout + r.stderr
        assert server.wait(timeout=10) is not None
        assert re.search(rf"^stopped pid {server.pid} \(sleep[^)]*\), a process its crews started$", r.stdout, re.M), r.stdout
        assert other.poll() is None and f"pid {other.pid}" not in r.stdout
        assert (ws / "repo").is_dir() and fy.is_dir()
        assert "left on this machine:" not in r.stdout, r.stdout
    finally:
        for p in (server, other):
            if p.poll() is None:
                p.kill()


def test_a_plain_uninstall_names_a_crew_process_the_service_stop_already_ended(factory: Factory) -> None:
    """#350, review of !389: on systemd `systemctl --user disable --now` ends every process of the
    unit before the uninstall looks for them, so the step found nothing and named nothing. A
    process the confirmed plan named that is gone by then is still named as stopped."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = Path(os.path.realpath(factory.fy))
    crews = fy / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": "", "worktree_root": ""}))
    ws = factory.home / "ee-ws" / "c_aaaaaa1"
    (ws / "repo").mkdir(parents=True)
    server = subprocess.Popen(["sleep", "303"], cwd=ws / "repo", start_new_session=True)
    try:
        time.sleep(1)
        r = factory.uninstall("--home", str(factory.fy), "--plan")
        assert r.returncode == 0, r.stdout + r.stderr
        lines, digest = _plan(r.stdout)
        assert [ln for ln in lines if ln.startswith("stop: ") and f"pid {server.pid} " in ln], "\n".join(lines)
        # The service stop ends it, as systemd ends the unit's cgroup (the fake's on-stop hook).
        (factory.home / "on-stop.py").write_text(f"import os, signal\nos.kill({server.pid}, signal.SIGKILL)\n")
        r = _confirm(factory, "--home", str(factory.fy), "--confirm", digest)
        assert server.wait(timeout=10) is not None
        assert r.returncode == 0, r.stdout + r.stderr
        assert re.search(rf"^stopped pid {server.pid} \(sleep[^)]*\), a process its crews started "
                         r"\(it ended with the service\)$", r.stdout, re.M), r.stdout
        assert "left on this machine:" not in r.stdout, r.stdout
    finally:
        if server.poll() is None:
            server.kill()


def _purge_py() -> str:
    """The Python of install.sh's fy_purge_py, as the script runs it."""
    script = (Path(__file__).resolve().parents[2] / "install.sh").read_text()
    body = script.split("fy_purge_py() {\n  cat <<'EOF'\n", 1)[1]
    return body.split("\nEOF\n", 1)[0]


def test_a_purge_takes_the_crews_folder_under_the_shims_own_crew_ws(tmp_path: Path) -> None:
    """#330, review of !361: a crew record with no workspace works in <crew_ws>/<crew id>, crew_ws
    of the shims' shims.json. The plan reads it there; the confirmed purge, which runs after the
    shims are gone, reads it from IR_EE_PURGE_CREW_WS (cmd_uninstall reads it before they go)."""
    home, sb = tmp_path / "home", tmp_path / "home" / "fy"
    crews = sb / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": ""}))
    custom = home / "work" / "crews"
    ws = custom / "c_aaaaaa1"
    (ws / "repo").mkdir(parents=True)
    default = home / "ee-ws" / "c_aaaaaa1"
    default.mkdir(parents=True)
    shims = home / ".issue-radar-ee" / "gw" / "0123456789ab"
    (shims / "bin").mkdir(parents=True)
    (shims / "bin" / "shims.json").write_text(json.dumps({"version": 1, "real": {}, "crew_ws": str(custom)}))
    run = lambda env, *a: subprocess.run([sys.executable, "-I", "-c", _purge_py(), str(sb), "5999", str(home), *a],
                                         capture_output=True, text=True, env={**os.environ, **env})
    plan = run({"IR_EE_PURGE_SHIMS": str(shims)}, "plan")
    assert plan.returncode == 0, plan.stderr
    assert f"delete\t{ws}\ta crew's work folder" in plan.stdout.splitlines(), plan.stdout
    assert str(default) not in plan.stdout
    (shims / "bin" / "shims.json").unlink()   # the shims went before the deletion
    done = run({"IR_EE_PURGE_SHIMS": str(shims), "IR_EE_PURGE_CREW_WS": str(custom),
                "IR_EE_PURGE_BOUND": "1", "IR_EE_PURGE_ONLY": str(ws)})
    assert done.returncode == 0, done.stderr
    assert not ws.exists() and custom.is_dir() and default.is_dir()
    assert f"removed {ws} (a crew's work folder)" in done.stdout
    # Review round 2: after a plain uninstall took the shims, the plan says what it could not read.
    again = run({"IR_EE_PURGE_SHIMS": str(shims)}, "plan")
    assert f"left\tcrew folders outside {home / 'ee-ws'}\t" in again.stdout, again.stdout


def test_a_crews_command_line_cannot_draw_on_the_plan(tmp_path: Path) -> None:
    """#330, review round 2 of !361: a process a crew started is shown in the plan, and its name
    or command line is the crew's text; no control character of it reaches the plan."""
    home, sb = tmp_path / "home", tmp_path / "home" / "fy"
    crews = sb / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    ws = home / "ee-ws" / "c_aaaaaa1"
    (ws / "repo").mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": str(ws)}))
    # Its command line carries a terminal's clear-screen (Linux shows the command line; macOS's
    # lsof shows the program's name).
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)", "\x1b[2J\rfake"],
                            cwd=ws / "repo", start_new_session=True)
    time.sleep(1)
    try:
        r = subprocess.run([sys.executable, "-I", "-c", _purge_py(), str(sb), "5999", str(home), "plan"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        stops = [ln for ln in r.stdout.splitlines() if ln.startswith(f"stop\t{proc.pid}\t")]
        assert len(stops) == 1, r.stdout
        assert "\x1b" not in r.stdout and all(c.isprintable() or c == "\t" for c in stops[0])
    finally:
        proc.kill()


def test_a_link_named_like_a_crew_folder_is_neither_deleted_nor_searched(tmp_path: Path) -> None:
    """#330, review round 3 of !361: ~/ee-ws/<crew id> as a link to a person's project is not this
    factory's folder: the plan neither deletes it nor stops the processes that work there."""
    home, sb = tmp_path / "home", tmp_path / "home" / "fy"
    crews = sb / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text(json.dumps({"id": "c_aaaaaa1", "workspace": ""}))
    project = tmp_path / "my-project"
    project.mkdir()
    (home / "ee-ws").mkdir()
    (home / "ee-ws" / "c_aaaaaa1").symlink_to(project)
    proc = subprocess.Popen(["sleep", "300"], cwd=project, start_new_session=True)
    try:
        time.sleep(1)
        r = subprocess.run([sys.executable, "-I", "-c", _purge_py(), str(sb), "5999", str(home), "plan"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert not [ln for ln in r.stdout.splitlines() if ln.startswith(("stop\t", "delete\t"))], r.stdout
    finally:
        proc.kill()


def test_commands_that_change_no_gateway_leave_no_line(factory: Factory) -> None:
    """#286, review of d7812566: `check`, `factory signin`, `sandbox run`, the start at login and a
    usage error write nothing to operations.log."""
    gone = {"KIROCREW_CORE": str(factory.home / "no-core")}
    for env, args in (({}, ("check",)),
                      ({}, ("factory", "signin", "--home", str(factory.fy), "--print")),
                      (gone, ("sandbox", "run", "--home", str(factory.home / "sb"))),
                      ({**gone, "IR_EE_AUTOSTART": "1"}, ("sandbox", "--home", str(factory.home / "sb"))),
                      ({}, ("uninstall", "--home", str(factory.fy), "--bogus"))):
        factory.sh_env(env, *args)
    assert _ops(factory.home) == []
    assert not (factory.home / ".issue-radar-ee" / "operations.log").exists()


def test_a_plan_without_purge_keeps_the_home_and_the_core(factory: Factory) -> None:
    """#286, review of !338: "keep the data" plans and confirms without --purge; the home, its data
    and its core stay, and the plan says so."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = Path(os.path.realpath(factory.fy))
    core = Path(f"{fy}-core")
    r = factory.uninstall("--home", str(factory.fy), "--plan")
    assert r.returncode == 0, r.stdout + r.stderr
    lines, digest = _plan(r.stdout)
    assert lines[0] == f"plan: install.sh uninstall --home {fy}"
    assert f"stays: the home {fy} and the core {core} (--purge deletes them)" in lines
    assert not [ln for ln in lines if ln.startswith(f"delete: the home {fy}")], lines
    # A digest of the plan with --purge is not this plan's.
    purge = _plan(factory.uninstall("--home", str(factory.fy), "--purge", "--plan").stdout)[1]
    rc, out = _on_terminal(factory, "--home", str(factory.fy), "--confirm", purge, answer=f"yes, delete {fy.name}")
    assert rc == 1 and "the plan changed since it was shown" in out and _health(factory.fy_port), out
    rc, out = _on_terminal(factory, "--home", str(factory.fy), "--confirm", digest, answer=f"yes, delete {fy.name}")
    assert rc == 0, out
    assert not _health(factory.fy_port) and not _service_files(factory)
    assert (fy / "apps" / "issue-radar-ee" / "data").is_dir() and core.is_dir()
    assert _ops(factory.home)[-1][1:5] == [f"install.sh uninstall --home {factory.fy} --confirm {digest}", str(fy), "ok",
                                           digest]


def _service_files(factory: Factory) -> list[Path]:
    if factory.system == "Darwin":
        return sorted((factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*.plist"))
    return sorted((factory.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*.service"))


def _gw_folder(factory: Factory, home: Path) -> Path:
    data = os.path.realpath(home / "apps" / "issue-radar-ee" / "data")
    return factory.home / ".issue-radar-ee" / "gw" / hashlib.sha256(data.encode()).hexdigest()[:12]


def test_a_purged_factory_gateway_installs_again_with_a_new_core_and_service(factory: Factory) -> None:
    """Operation D step 4 (#204): `uninstall --purge --yes`, then `install.sh factory`
    with the same home and port, is a first install: a new core, a new service."""
    first = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert first.returncode == 0, first.stdout + first.stderr
    core = Path(f"{factory.fy}-core")
    (core / "leftover").write_text("of the first core\n")
    (factory.fy / "leftover").write_text("of the first home\n")
    (gw := _gw_folder(factory, factory.fy)).mkdir(parents=True, exist_ok=True)
    (gw / "leftover").write_text("of the first shims\n")
    # The own gateway has the app too (decision D2), so the shared shims stay.
    (factory.home / ".kiro" / "crew" / "apps" / "issue-radar-ee").mkdir(parents=True)
    own_before = factory.main_files()
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not factory.fy.exists() and not core.exists() and not gw.exists()
    assert not _service_files(factory) and not _health(factory.fy_port)
    # The service manager has forgotten the old service, so the next one is started anew.
    assert not [e for n in ("launchctl", "systemctl") for e in factory.manager(n).values() if e.get("pid")]

    again = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert again.returncode == 0, again.stdout + again.stderr
    # The setup check names no problem but the binding a new gateway has not got yet.
    assert "setup check: problems" in again.stdout, again.stdout
    # The setup check's block ends at the first empty line (the next steps and #233's
    # "This machine still needs:" list follow it).
    block = again.stdout.split("setup check: problems", 1)[1].split("\n\n", 1)[0]
    problems = [line.split(":")[0].strip() for line in block.splitlines() if line.startswith("  ") and ":" in line]
    assert problems == ["no_binding"], again.stdout
    # A new core: the installer ran once more, into an empty folder.
    runs = factory.kc_log.read_text().splitlines()
    assert len(runs) == 2 and all("version=0.12.0 " in run for run in runs), runs
    assert not (core / "leftover").exists() and not (factory.fy / "leftover").exists()
    assert not (gw / "leftover").exists()
    assert (core / ".ir-ee-factory-core").read_text().strip() == os.path.realpath(factory.fy)
    # A new service, started again, on the same port.
    (svc,) = _service_files(factory)
    assert _gateway_pid(factory) and _health(factory.fy_port)
    if factory.system == "Darwin":
        assert plistlib.loads(svc.read_bytes())["ProgramArguments"][0].endswith("-core/bin/kirocrew")
    else:
        assert "-core/bin/kirocrew" in svc.read_text()
    env = json.loads((factory.fy / "gateway-env.json").read_text())
    assert env["KIROCREW_PORT"] == str(factory.fy_port)
    assert not (factory.fy / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json").exists()  # #568
    assert (factory.home / ".issue-radar-ee" / "factories").read_text().split() == \
        [os.path.realpath(factory.fy), str(factory.fy_port)]
    assert factory.main_files() == own_before


def test_purging_the_added_factory_gateway_leaves_the_first_byte_equal(factory: Factory) -> None:
    """Operation D step 4 (#204): with two factory gateways, purging the added one leaves the
    first one's home, core, service file, `gw/<hex>` and registry line as they were."""
    second, second_port = factory.home / "factory-two", _free_port()
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    first_gw = _gw_folder(factory, factory.fy)
    (first_gw / "secrets").mkdir(parents=True, exist_ok=True)
    (first_gw / "secrets" / "typed").write_text("first secret\n")
    first_svc = {p.name: p.read_bytes() for p in _service_files(factory)}
    assert factory.factory("--home", str(second), "--port", str(second_port)).returncode == 0
    second_gw = _gw_folder(factory, second)
    (second_gw / "secrets").mkdir(parents=True, exist_ok=True)
    (second_gw / "secrets" / "typed").write_text("second secret\n")
    first_line = f"{os.path.realpath(factory.fy)} {factory.fy_port}"
    assert first_line in (factory.home / ".issue-radar-ee" / "factories").read_text().splitlines()

    def first_files() -> dict[str, object]:
        home = _tree(factory.fy)
        home.pop("calls.log", None)  # the fake core's log of its own calls
        return {"home": home, "core": _tree(Path(f"{factory.fy}-core")), "gw": _tree(first_gw),
                "service": {p.name: p.read_bytes() for p in _service_files(factory) if p.name in first_svc}}

    keep, pid = first_files(), _gateway_pid_of(factory, first_svc)
    r = factory.uninstall("--home", str(second), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not second.exists() and not Path(f"{second}-core").exists() and not second_gw.exists()
    assert not _health(second_port)
    assert first_files() == keep and keep["service"] == first_svc
    assert [p.name for p in _service_files(factory)] == list(first_svc)
    assert (factory.home / ".issue-radar-ee" / "factories").read_text().splitlines() == [first_line]
    # The first one still runs, the same process.
    assert _gateway_pid_of(factory, first_svc) == pid and _health(factory.fy_port)


def _gateway_pid_of(factory: Factory, services: dict[str, bytes]) -> int:
    """The pid the fake service manager keeps for the service named by its file."""
    if factory.system == "Darwin":
        (label,) = {plistlib.loads(b)["Label"] for b in services.values()}
        return factory.manager("launchctl")[label]["pid"]
    (unit,) = services
    return factory.manager("systemctl")[unit]["pid"]


def _health(port: int) -> bool:
    return subprocess.run(["curl", "-fsS", "-m", "3", f"http://127.0.0.1:{port}/api/health"],
                          capture_output=True).returncode == 0


def test_a_gateway_listening_beyond_loopback_is_stopped_again(factory: Factory) -> None:
    (factory.home / "stub-bind-all").touch()
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1 and "not only on loopback" in r.stderr, r.stdout + r.stderr
    assert not _health(factory.fy_port)
    assert not [e for n in ("launchctl", "systemctl") for e in factory.manager(n).values() if e.get("pid")]


def test_stop_keeps_it_off_until_the_next_install(factory: Factory) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    r = factory.factory("stop", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert not _health(factory.fy_port)
    if factory.system == "Darwin":
        # launchd loads every LaunchAgent at login: a disabled one stays off.
        assert "disable gui/" in (factory.home / "launchctl.log").read_text()
        assert len(list((factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*"))) == 1
    else:
        assert "--user disable --now" in (factory.home / "systemctl.log").read_text()
    again = factory.factory("--home", str(factory.fy))
    assert again.returncode == 0, again.stdout + again.stderr
    assert _health(factory.fy_port)
    if factory.system == "Darwin":
        assert "enable gui/" in (factory.home / "launchctl.log").read_text()


def _no_bus(factory: Factory, run_user: Path) -> dict[str, str]:
    """A shell with no user session (#302): no XDG_RUNTIME_DIR, systemd answers "Failed to
    connect to bus" until one is given, and /run/user is the test's folder."""
    (factory.home / "systemctl.nobus").touch()
    return {"XDG_RUNTIME_DIR": "", "IR_EE_RUN_USER_DIR": str(run_user)}


def test_with_no_user_bus_stop_restart_and_install_say_so_and_print_no_success(factory: Factory,
                                                                              tmp_path: Path) -> None:
    """#302: `stop` printed "factory gateway stopped" while the gateway ran on."""
    if factory.system != "Linux":
        pytest.skip("systemd only")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    env = _no_bus(factory, tmp_path / "run-user")
    for args in (("stop",), ("restart",), ()):
        r = factory.factory(*args, "--home", str(factory.fy), env=env)
        assert r.returncode == 1, (args, r.stdout + r.stderr)
        assert "Failed to connect to bus" in r.stderr, args
        assert "cannot reach the user's systemd (no user bus), so nothing was done" in r.stderr, args
        assert f"bash install.sh factory {' '.join((*args, ''))}--home" in r.stderr, args
        assert "loginctl enable-linger" in r.stderr and "stopped" not in r.stdout, args
        assert _health(factory.fy_port), args


def test_with_no_xdg_runtime_dir_the_users_own_bus_is_found(factory: Factory, tmp_path: Path) -> None:
    """#302: the user's /run/user/<uid>/bus is there, only the shell does not name it."""
    if factory.system != "Linux":
        pytest.skip("systemd only")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    run = tmp_path / "run-user" / str(os.getuid())
    run.mkdir(parents=True)
    (run / "bus").touch()
    env = _no_bus(factory, tmp_path / "run-user")
    r = factory.factory("restart", "--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"XDG_RUNTIME_DIR was not set; using {run}, the user bus of uid {os.getuid()}" in r.stdout
    assert _health(factory.fy_port)
    r = factory.factory("stop", "--home", str(factory.fy), env=env)
    assert r.returncode == 0 and "factory gateway stopped" in r.stdout, r.stdout + r.stderr
    assert not _health(factory.fy_port)


def _no_user_services(factory: Factory, tmp_path: Path, how: str) -> dict[str, str]:
    """#358: a Linux with no user services: an old systemd (Amazon Linux 2: 219), or no user
    bus although lingering is on. `systemctl --user` fails there, as on the stand."""
    (factory.home / "systemctl.nobus").touch()
    if how == "old-systemd":
        (factory.home / "systemctl.version").write_text("systemd 219\n")
    else:
        (factory.home / "loginctl.linger").touch()
    # #715: the person's own terminal, which maps every uid, whatever the shell that runs the tests.
    return {"XDG_RUNTIME_DIR": "", "IR_EE_RUN_USER_DIR": str(tmp_path / "run-user"),
            "IR_EE_UID_MAP": str(_uid_map(tmp_path, "full"))}


def _uid_map(tmp_path: Path, which: str) -> Path:
    """#715: a /proc/self/uid_map. "full": the person's own terminal; "no-root": an agent's
    sandbox, a user namespace that maps only the person's own uid (the walk's host)."""
    f = tmp_path / f"uid_map.{which}"
    uid = os.getuid()
    f.write_text("         0          0 4294967295\n" if which == "full" else f"{uid:>10} {uid:>10}          1\n")
    return f


def _plain_pid(factory: Factory) -> int:
    lines = (factory.fy / "factory.pid").read_text().split()
    assert lines[0] == lines[1], lines  # the gateway leads its own process group
    return int(lines[0])


@pytest.mark.parametrize("how", ["old-systemd", "no-bus-with-linger"])
def test_without_user_services_the_gateway_runs_as_a_process_of_its_own(factory: Factory, tmp_path: Path,
                                                                       how: str) -> None:
    """#358: install, stop, start, restart and uninstall on a Linux with no user services."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    env = _no_user_services(factory, tmp_path, how)
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    why = "systemd 219" if how == "old-systemd" else "no user bus"
    note = [ln for ln in r.stdout.splitlines() if ln.startswith("this machine has no user services")]
    assert len(note) == 1 and why in note[0], r.stdout
    assert note[0].endswith(f"not started again after a reboot; start it with: "
                            f"bash install.sh factory start --home {factory.fy}"), note[0]
    # Said before anything is done: before the core is made.
    assert r.stdout.index(note[0]) < r.stdout.index("started the factory gateway as a process of its own")
    assert "cannot reach the user's systemd" not in r.stderr
    assert _health(factory.fy_port)
    pid = _plain_pid(factory)
    assert os.getpgid(pid) == pid
    assert not (factory.home / ".config" / "systemd" / "user").exists()
    assert "--user enable" not in (factory.home / "systemctl.log").read_text()

    r = factory.factory("stop", "--home", str(factory.fy), env=env)
    assert r.returncode == 0 and "factory gateway stopped" in r.stdout, r.stdout + r.stderr
    assert not _health(factory.fy_port) and not (factory.fy / "factory.pid").exists()

    r = factory.factory("start", "--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(factory.fy_port) and _plain_pid(factory) != pid
    again = factory.factory("start", "--home", str(factory.fy), env=env)
    assert again.returncode == 0 and "already runs" in again.stdout, again.stdout + again.stderr

    before = _plain_pid(factory)
    r = factory.factory("restart", "--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(factory.fy_port) and _plain_pid(factory) != before

    # The install again (as `install.sh factory` after a reboot) leaves one gateway running.
    r = factory.factory("--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(factory.fy_port)

    last = _plain_pid(factory)
    plan = factory.uninstall("--home", str(factory.fy), "--plan", env=env)
    assert plan.returncode == 0, plan.stdout + plan.stderr
    assert f"stop: the factory gateway, pid {last} (no login service on this machine)" in plan.stdout
    assert _health(factory.fy_port)  # a plan stops nothing
    r = factory.uninstall("--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not _health(factory.fy_port)
    with pytest.raises(ProcessLookupError):
        os.kill(last, 0)


def _from_a_sandbox(factory: Factory, tmp_path: Path) -> dict[str, str]:
    if factory.system != "Linux":
        pytest.skip("Linux only: macOS never runs a plain home")
    if os.getuid() == 0:
        pytest.skip("a map of the person's own uid maps root when the tests run as root")
    return {"IR_EE_UID_MAP": str(_uid_map(tmp_path, "no-root"))}


REFUSED_HERE = "the factory gateway could not be started from this shell (this shell's user namespace does not map root"


def test_a_plain_install_from_a_shell_that_maps_no_root_keeps_the_home_and_hands_over_one_command(
        factory: Factory, tmp_path: Path) -> None:
    """#715: on a Linux with no user services, an install from an agent's sandbox makes and
    registers the home, starts no gateway and names the one command for the person's terminal;
    that command then starts a gateway that answers."""
    sandbox = _from_a_sandbox(factory, tmp_path)
    env = _no_user_services(factory, tmp_path, "old-systemd")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={**env, **sandbox})
    assert r.returncode == 1, r.stdout + r.stderr
    home = os.path.realpath(factory.fy)
    assert REFUSED_HERE in r.stderr, r.stderr
    assert f"the factory home {home} is installed and kept" in r.stderr
    assert f"In your own terminal, run: bash install.sh factory --home {home}" in r.stderr
    assert (factory.fy / "apps" / "issue-radar-ee").is_dir()
    assert not (factory.fy / "factory.pid").exists() and not _health(factory.fy_port)
    assert "started the factory gateway as a process of its own" not in r.stdout
    r = factory.factory("--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(factory.fy_port) and (factory.fy / "factory.pid").exists()


def test_a_plain_install_refused_here_names_carrier_install_when_carrier_runs_it(factory: Factory, tmp_path: Path) -> None:
    """#728: run by `carrier install`, this install.sh is in carrier's bundle folder, which the
    person's folder does not have: the refusal names `carrier install --home <home>`."""
    sandbox = _from_a_sandbox(factory, tmp_path)
    env = _no_user_services(factory, tmp_path, "old-systemd")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port),
                        env={**env, **sandbox, "IR_EE_CARRIER": "install"})
    assert r.returncode == 1, r.stdout + r.stderr
    home = os.path.realpath(factory.fy)
    assert REFUSED_HERE in r.stderr, r.stderr
    assert f"the factory home {home} is installed and kept. In your own terminal, run: carrier install --home {home}" \
        in r.stderr, r.stderr
    assert "run: bash install.sh factory --home" not in r.stderr, r.stderr
    assert not (factory.fy / "factory.pid").exists() and not _health(factory.fy_port)


def test_with_user_services_a_shell_that_maps_no_root_installs_as_today(factory: Factory, tmp_path: Path) -> None:
    """#715: a systemd user unit runs outside the agent's namespace: the question is not asked."""
    sandbox = _from_a_sandbox(factory, tmp_path)
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=sandbox)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(factory.fy_port) and _service_file(factory).is_file()
    assert "could not be started from this shell" not in r.stdout + r.stderr
    r = factory.factory("restart", "--home", str(factory.fy), env=sandbox)
    assert r.returncode == 0 and "could not be started from this shell" not in r.stdout + r.stderr, r.stdout + r.stderr


def test_a_plain_gateway_is_not_stopped_by_a_shell_that_maps_no_root(factory: Factory, tmp_path: Path) -> None:
    """#715: start, restart, upgrade and the install again of a running plain home, from a
    sandbox: each refuses before it changes anything, names the carrier line for the person's
    terminal, and the gateway keeps running with the same pid."""
    sandbox = _from_a_sandbox(factory, tmp_path)
    env = _no_user_services(factory, tmp_path, "old-systemd")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    pid = _plain_pid(factory)
    name = Path(factory.fy).name
    for verb in ("restart", "start"):
        r = factory.factory(verb, "--home", str(factory.fy), env={**env, **sandbox})
        assert r.returncode != 0, (verb, r.stdout + r.stderr)
        assert f"refusing: {REFUSED_HERE}" in r.stderr, (verb, r.stderr)
        assert f"nothing was changed. In your own terminal, run: carrier {verb} {name}" in r.stderr, (verb, r.stderr)
        assert "Restarting the gateway" not in r.stdout, verb
        assert _plain_pid(factory) == pid and _health(factory.fy_port), verb
    r = _upgrade(factory, "--home", str(factory.fy), "--now", env={**env, **sandbox})
    assert r.returncode != 0, r.stdout + r.stderr
    assert f"nothing was changed. In your own terminal, run: carrier upgrade {name}" in r.stderr, r.stderr
    assert not (factory.fy / "upgrade-backup").exists()
    assert _plain_pid(factory) == pid and _health(factory.fy_port)
    # The install again over a home that is not current (a lost trust grant, so it does not take
    # the early return that changes nothing): it refuses before it stops the gateway.
    state_file = factory.fy / "state.json"
    state = json.loads(state_file.read_text())
    state["config"]["agent.apps_trusted_local"] = json.dumps([])
    state_file.write_text(json.dumps(state))
    r = factory.factory("--home", str(factory.fy), env={**env, **sandbox})
    assert r.returncode == 1 and REFUSED_HERE in r.stderr, r.stdout + r.stderr
    assert "runs with this bundle's app, tools" not in r.stdout
    assert _plain_pid(factory) == pid and _health(factory.fy_port)


def test_start_after_a_stop_starts_the_service_as_it_is(factory: Factory) -> None:
    """#358: `factory start` on a machine with a login service: the service file is not written again."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    sf = _service_file(factory)
    before = (sf.read_bytes(), sf.stat().st_mtime_ns)
    r = factory.factory("start", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(factory.fy_port) and "no user services" not in r.stdout
    assert (sf.read_bytes(), sf.stat().st_mtime_ns) == before


def test_without_user_services_a_start_after_a_reboot_starts_it_again(factory: Factory, tmp_path: Path) -> None:
    """#358: after a reboot factory.pid names a process that is gone; `factory start` starts a new one."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    env = _no_user_services(factory, tmp_path, "old-systemd")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env).returncode == 0
    old = _plain_pid(factory)
    os.killpg(old, signal.SIGKILL)
    for _ in range(50):
        if not _health(factory.fy_port):
            break
        time.sleep(0.2)
    assert (factory.fy / "factory.pid").exists()
    r = factory.factory("start", "--home", str(factory.fy), env=env)
    assert r.returncode == 0 and "already runs" not in r.stdout, r.stdout + r.stderr
    assert _health(factory.fy_port) and _plain_pid(factory) != old


def test_a_plain_home_stays_plain_once_the_machine_has_user_services(factory: Factory, tmp_path: Path) -> None:
    """#358 review: a systemd upgrade does not strand the gateway that runs as a process of its own."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    env = _no_user_services(factory, tmp_path, "old-systemd")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env).returncode == 0
    (factory.home / "systemctl.version").unlink()
    (factory.home / "systemctl.nobus").unlink()
    r = factory.factory("stop", "--home", str(factory.fy))
    assert r.returncode == 0 and "factory gateway stopped" in r.stdout, r.stdout + r.stderr
    assert not _health(factory.fy_port)


def test_without_user_services_check_names_the_running_gateway(factory: Factory, tmp_path: Path) -> None:
    """#358: `install.sh check` works on such a home."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    env = _no_user_services(factory, tmp_path, "old-systemd")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env).returncode == 0
    r = factory.sh_env({**env, "KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}, "check")
    assert "gateway: not running" not in r.stdout, r.stdout + r.stderr
    assert "approval cards: off" in r.stdout


def test_without_user_services_an_upgrade_stops_and_starts_the_process(factory: Factory, tmp_path: Path) -> None:
    """#358: `install.sh factory upgrade` on such a home."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    env = _no_user_services(factory, tmp_path, "old-systemd")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env).returncode == 0
    before = _plain_pid(factory)
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "upgraded: the factory gateway" in r.stdout
    assert _health(factory.fy_port) and _plain_pid(factory) != before


def test_a_home_with_a_systemd_unit_stays_on_systemd_in_a_shell_without_a_bus(factory: Factory,
                                                                             tmp_path: Path) -> None:
    """#358 review: a home installed with a unit is never taken for a plain one; a shell that
    cannot reach its systemd says so and leaves the service as it is."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    env = _no_user_services(factory, tmp_path, "no-bus-with-linger")
    for args in (("stop",), ("start",), ()):
        r = factory.factory(*args, "--home", str(factory.fy), env=env)
        assert r.returncode == 1, (args, r.stdout + r.stderr)
        assert "cannot reach the user's systemd (no user bus), so nothing was done" in r.stderr, args
        assert "no user services" not in r.stdout and not (factory.fy / "factory.pid").exists(), args
        assert _health(factory.fy_port), args


def test_with_user_services_and_no_bus_in_this_shell_the_message_stays(factory: Factory, tmp_path: Path) -> None:
    """#358: lingering off and no bus: a machine with user services; the shell has no session."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    env = _no_bus(factory, tmp_path / "run-user")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "cannot reach the user's systemd (no user bus), so nothing was done" in r.stderr
    assert "no user services" not in r.stdout
    assert not (factory.fy / "factory.pid").exists()


def test_stop_says_stopped_only_once_the_service_is_off(factory: Factory) -> None:
    """#302: `stop` reads the service back before it prints "stopped"."""
    if factory.system != "Linux":
        pytest.skip("systemd only")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    (factory.home / "systemctl.stayson").touch()
    r = factory.factory("stop", "--home", str(factory.fy))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "is still on after the stop; it was not stopped" in r.stderr
    assert "factory gateway stopped" not in r.stdout


def _drop_config(home: Path, key: str) -> None:
    state = json.loads((home / "state.json").read_text())
    state.get("config", {}).pop(key, None)
    (home / "state.json").write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def test_check_names_a_factory_gateway_with_approval_cards(factory: Factory) -> None:
    """#304: `install.sh check` of a factory home lists approval cards as a problem, with the
    commands that set the mode back; the person's own gateway is not asked about it."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    env = {"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}
    r = factory.sh_env(env, "check")
    assert "approval cards: off" in r.stdout, r.stdout + r.stderr
    _drop_config(factory.fy, "agent.dangerously_skip_permissions")
    r = factory.sh_env(env, "check")
    assert r.returncode == 3, r.stdout + r.stderr
    assert "approval cards: on: a factory gateway runs without them" in r.stdout
    assert "config set agent.dangerously_skip_permissions true" in r.stdout
    assert f"bash install.sh factory restart --home {factory.fy}" in r.stdout
    other = factory.root / "plain-home"
    other.mkdir()
    assert "approval cards" not in factory.sh_env({"KIROCREW_HOME": str(other)}, "check").stdout


def test_a_mode_that_does_not_change_stops_the_install(factory: Factory) -> None:
    """#304: when the core keeps its approval cards (a value in config.local.json, a policy), the
    install stops with what to do, and check names it also while the gateway is stopped."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    stub = _core_stub(factory)
    text = stub.read_text()
    marker = 'elif args[:2] == ["config", "set"]:'
    assert marker in text
    stub.write_text(text.replace(marker, 'elif args[:3] == ["config", "set", "agent.dangerously_skip_permissions"]:\n'
                                 f'    pass\n{marker}', 1))
    _drop_config(factory.fy, "agent.dangerously_skip_permissions")
    r = factory.factory("--home", str(factory.fy))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "agent.dangerously_skip_permissions did not change" in r.stderr
    # #485: not set in config.local.json, so the hint says Kiro Crew did not save it.
    assert "it is not set in config.local.json: Kiro Crew did not save it" in r.stderr
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    r = factory.sh_env({"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}, "check")
    assert r.returncode == 3 and "approval cards: on" in r.stdout, r.stdout + r.stderr


def test_check_with_a_factory_home_uses_that_homes_own_core(factory: Factory) -> None:
    """#235: on a server the only Kiro Crew is the factory's own core. `install.sh check` with
    KIROCREW_HOME set to a factory home, as setup.md gives it, uses `<home>-core` and does not
    look for another Kiro Crew."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    # No Kiro Crew of its own: nothing at ~/.local/bin/kirocrew, none on PATH, no KIROCREW_CORE.
    (factory.home / ".local" / "bin" / "kirocrew").unlink(missing_ok=True)
    r = factory.sh_env({"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}, "check")
    assert "no Kiro Crew found" not in r.stderr, r.stdout + r.stderr
    core = os.path.realpath(f"{factory.fy}-core")
    assert f"at {core}" in r.stdout, r.stdout + r.stderr
    # A home that is not a factory home keeps today's lookup (here: the desktop app's core).
    other = factory.root / "plain-home"
    other.mkdir()
    r = factory.sh_env({"KIROCREW_HOME": str(other)}, "check")
    assert f"at {core}" not in r.stdout, r.stdout + r.stderr
    # The caller's KIROCREW_CORE still wins.
    r = factory.sh_env({"KIROCREW_HOME": str(factory.fy), "KIROCREW_CORE": str(factory.venv)}, "check")
    assert f"at {core}" not in r.stdout, r.stdout + r.stderr


def _registered_port(factory: Factory, home: Path) -> int:
    for line in (factory.home / ".issue-radar-ee" / "factories").read_text().splitlines():
        h, _, p = line.partition(" ")
        if h == os.path.realpath(home):
            return int(p)
    raise AssertionError(f"{home} is not in the factories file")


def test_a_new_home_without_a_port_takes_the_first_free_one_and_keeps_it(factory: Factory) -> None:
    """#274: the agent's command names no port. `install.sh factory --home <home>` takes the first
    free port from 5490 up (IR_EE_FY_FIRST_PORT in the tests), says which, and keeps it: the next
    run with --home alone uses the same one."""
    import socket

    first = _free_port()
    with socket.socket() as taken:   # the first one is in use: the next free one is taken
        taken.bind(("127.0.0.1", first))
        taken.listen(1)
        r = factory.factory("--home", str(factory.fy), env={"IR_EE_FY_FIRST_PORT": str(first)})
    assert r.returncode == 0, r.stdout + r.stderr
    port = _registered_port(factory, factory.fy)
    assert first < port < first + 50, (first, port)
    assert f"port {port}: the first free one from {first} (--port names another)" in r.stdout, r.stdout
    assert json.loads((factory.fy / "gateway-env.json").read_text())["KIROCREW_PORT"] == str(port)
    again = factory.factory("--home", str(factory.fy), env={"IR_EE_FY_FIRST_PORT": str(first)})
    assert again.returncode == 0 and _registered_port(factory, factory.fy) == port, again.stdout + again.stderr
    assert "the first free one" not in again.stdout
    # restart, stop and signin take the home's port too.
    assert factory.factory("restart", "--home", str(factory.fy)).returncode == 0
    assert _health(port)


def test_the_first_free_port_skips_another_factory_and_the_own_gateway(factory: Factory) -> None:
    """#274: a port another factory home holds, and the own gateway's, are never taken."""
    first = _free_port()
    reg = factory.home / ".issue-radar-ee" / "factories"
    other = factory.home / "other-factory"
    other.mkdir()
    (other / ".ir-ee-factory").write_text("")
    reg.parent.mkdir(parents=True, exist_ok=True)
    reg.write_text(f"{os.path.realpath(other)} {first}\n")
    cfg = factory.home / ".kiro" / "crew" / "config.json"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    keep = cfg.read_text() if cfg.exists() else None
    cfg.write_text(json.dumps({"dashboard": {"url": f"http://127.0.0.1:{first + 1}/"}}))
    try:
        r = factory.factory("--home", str(factory.fy), env={"IR_EE_FY_FIRST_PORT": str(first)})
    finally:
        if keep is None:
            cfg.unlink()
        else:
            cfg.write_text(keep)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _registered_port(factory, factory.fy) >= first + 2


def test_check_with_a_factory_home_and_no_port_asks_that_homes_gateway(factory: Factory) -> None:
    """#274: `KIROCREW_HOME=<home> bash install.sh check`, with no KIROCREW_PORT, reads the port
    of that factory home and checks its gateway."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    r = factory.sh_env({"KIROCREW_HOME": str(factory.fy)}, "check")
    assert "setup check:" in r.stdout and "gateway: not running" not in r.stdout, r.stdout + r.stderr
    # A KIROCREW_PORT inherited from the own gateway does not send the check there.
    r = factory.sh_env({"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(_free_port())}, "check")
    assert "setup check:" in r.stdout and "gateway: not running" not in r.stdout, r.stdout + r.stderr


def test_check_home_checks_that_factory_home(factory: Factory) -> None:
    """#329: `install.sh check --home <home>`, as every other factory command is written, checks
    that home as KIROCREW_HOME=<home> does, and its first line names the home and the port."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    fy = os.path.realpath(factory.fy)
    r = factory.sh_env({}, "check", "--home", str(factory.fy))
    assert "approval cards: off" in r.stdout, r.stdout + r.stderr
    assert "setup check:" in r.stdout and "gateway: not running" not in r.stdout, r.stdout + r.stderr
    assert r.stdout.splitlines()[0] == f"checking: the factory gateway {fy}, port {factory.fy_port}", r.stdout
    assert f"at {os.path.realpath(f'{factory.fy}-core')}" in r.stdout, r.stdout
    # The option wins over a KIROCREW_HOME and a KIROCREW_PORT the shell inherited.
    other = factory.root / "plain-home"
    other.mkdir()
    r = factory.sh_env({"KIROCREW_HOME": str(other), "KIROCREW_PORT": str(_free_port())},
                       "check", "--home", str(factory.fy))
    assert "approval cards: off" in r.stdout and "gateway: not running" not in r.stdout, r.stdout + r.stderr


def test_check_refuses_an_option_it_does_not_know(factory: Factory) -> None:
    """#329: an option `check` does not know is a usage error (exit 2), as for the other commands;
    so is --home with no folder."""
    for args in (("check", "--bogus"), ("check", "--home"), ("check", "extra")):
        r = factory.sh_env({}, *args)
        assert r.returncode == 2, (args, r.stdout, r.stderr)
        assert "bash install.sh check [--home DIR]" in r.stdout, (args, r.stdout)
        assert "checking:" not in r.stdout and "core: kirocrew" not in r.stdout, (args, r.stdout)


def test_check_without_a_home_says_it_checks_the_own_gateway_and_names_the_factories(factory: Factory) -> None:
    """#329: without --home and without KIROCREW_HOME the first line says the person's own gateway
    is checked; when the factories file lists factory homes, one more line names them with the
    command that checks each."""
    r = factory.sh_env({}, "check")
    first = r.stdout.splitlines()[0]
    assert first.startswith(f"checking: your own gateway, {factory.home / '.kiro' / 'crew'}, port "), r.stdout
    assert "factory gateways here" not in r.stdout, r.stdout
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    r = factory.sh_env({}, "check")
    fy = os.path.realpath(factory.fy)
    assert f"factory gateways here, check each with: bash install.sh check --home {fy}" in r.stdout, r.stdout
    # A home named in KIROCREW_HOME that is not a factory home: the line names it.
    other = factory.root / "plain-home"
    other.mkdir()
    r = factory.sh_env({"KIROCREW_HOME": str(other)}, "check")
    assert r.stdout.splitlines()[0].startswith(f"checking: the gateway of {other}, port "), r.stdout


def test_uninstall_without_purge_keeps_the_home_and_core(factory: Factory) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    data = os.path.realpath(factory.fy / "apps" / "issue-radar-ee" / "data")
    gw = factory.home / ".issue-radar-ee" / "gw" / hashlib.sha256(data.encode()).hexdigest()[:12]
    (gw / "bin").mkdir(parents=True, exist_ok=True)
    (gw / "bin" / "ee-shim").write_text("factory shim\n")
    (gw / "secrets").mkdir(exist_ok=True)
    (gw / "secrets" / "typed").write_text("typed secret\n")
    r = factory.uninstall("--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert not _health(factory.fy_port)
    # Its shims go (they run the app just removed); its typed secrets stay.
    assert not (gw / "bin").exists()
    assert (gw / "secrets" / "typed").read_text() == "typed secret\n"
    state = json.loads((factory.fy / "state.json").read_text())
    assert "issue-radar-ee" not in state["apps"] and "issue-radar-ee" not in state["trusted"]
    assert (factory.fy / "apps" / "issue-radar-ee" / "data").is_dir()
    assert Path(f"{factory.fy}-core").is_dir()
    assert not list((factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*")) \
        if factory.system == "Darwin" else \
        not list((factory.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*"))
    # --purge in a script asks for --yes instead of a terminal answer.
    asked = factory.uninstall("--home", str(factory.fy), "--purge")
    assert asked.returncode == 1 and "--yes" in asked.stderr
    assert factory.fy.is_dir()
    # What Kiro Crew's installer leaves beside the core (#206) goes with it.
    core = Path(f"{factory.fy}-core")
    beside = (Path(f"{core}-current"), Path(f"{core}.update.lock"), Path(f"{core}-python"))
    beside[0].symlink_to(core)
    beside[1].touch()
    (beside[2] / "cpython").mkdir(parents=True)
    purged = factory.uninstall("--home", str(factory.fy), "--purge", "--yes")
    assert purged.returncode == 0, purged.stdout + purged.stderr
    assert not gw.exists() and not factory.fy.exists()
    assert not core.exists() and not any(p.exists() or p.is_symlink() for p in beside)


def test_a_core_that_failed_half_way_is_made_again(factory: Factory) -> None:
    fails = Path(f"{factory.kc_log}.fails")
    fails.touch()
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1 and "cannot install kirocrew 0.12.0" in r.stderr, r.stderr
    core = Path(f"{factory.fy}-core")
    # Marked before the install: the next run finishes it instead of refusing it.
    assert (core / ".ir-ee-factory-core").read_text().strip() == os.path.realpath(factory.fy)
    fails.unlink()
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (core / ".ir-ee-factory-core").read_text().strip() == os.path.realpath(factory.fy)


def _glibc(factory: Factory, version: str | None) -> None:
    """#375: `getconf GNU_LIBC_VERSION` answers *version* (None: it cannot say, as on musl)."""
    fake = factory.root / f"getconf-{version}"
    fake.mkdir(exist_ok=True)
    out = f'echo "glibc {version}"' if version else "exit 1"
    (fake / "getconf").write_text(f'#!/bin/sh\n[ "$1" = GNU_LIBC_VERSION ] && {{ {out}; exit; }}\nexit 1\n')
    (fake / "getconf").chmod(0o755)
    (fake / "ldd").write_text("#!/bin/sh\nexit 1\n")
    (fake / "ldd").chmod(0o755)
    factory.path = f"{fake}:{factory.path}"


def test_an_old_glibc_installs_the_core_without_the_engine(factory: Factory) -> None:
    """#375: glibc 2.26 (Amazon Linux 2): the installer gets --no-kas, the line says so first."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    _glibc(factory, "2.26")
    Path(f"{factory.kc_log}.kas-fails").touch()  # the engine would fail here
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    line = ("this machine's glibc (2.26) is older than Kiro Crew's built-in engine needs (2.28+): the factory's "
            "core is installed without that engine, and its agents run on kiro-cli, which must be signed in on "
            "this machine")
    assert line in r.stdout
    assert r.stdout.index(line) < r.stdout.index("core: making")
    assert factory.kc_log.read_text().strip().endswith("kas=off")
    assert (factory.fy / ".ir-ee-factory").exists() and _health(factory.fy_port)


@pytest.mark.parametrize("version", ["2.28", "2.34", None])
def test_a_glibc_the_engine_runs_on_changes_nothing(factory: Factory, version: str | None) -> None:
    if factory.system != "Linux":
        pytest.skip("Linux only")
    _glibc(factory, version)
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "built-in engine" not in r.stdout
    assert factory.kc_log.read_text().strip().endswith("kas=on")


def test_a_home_the_engine_failure_left_half_made_is_finished_by_a_second_run(factory: Factory) -> None:
    """#375: the failure of an earlier release (the engine on an old glibc) left a marked core
    and no running gateway; the same command finishes the home."""
    if factory.system != "Linux":
        pytest.skip("Linux only")
    _glibc(factory, "2.34")  # as an earlier release saw it: no --no-kas
    Path(f"{factory.kc_log}.kas-fails").touch()
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1 and "cannot install kirocrew" in r.stderr, r.stdout + r.stderr
    core = Path(f"{factory.fy}-core")
    assert (core / ".ir-ee-factory-core").exists() and not _health(factory.fy_port)
    _glibc(factory, "2.26")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "older than Kiro Crew's built-in engine needs" in r.stdout and _health(factory.fy_port)


def test_a_core_the_installer_left_at_another_version_is_refused(factory: Factory) -> None:
    """#206: after the install the core is asked its version; another one is refused, naming both."""
    Path(f"{factory.kc_log}.other").write_text("0.11.0")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "kirocrew 0.11.0" in r.stderr and "built for 0.12.0" in r.stderr, r.stderr
    assert not _health(factory.fy_port)


def test_install_sh_never_installs_kirocrew_with_pip() -> None:
    """#206: `kirocrew` on the default index is not Kiro Crew's; the core comes from cli.sh."""
    import re

    text = (Path(__file__).resolve().parents[2] / "install.sh").read_text()
    assert not re.search(r"pip[^\n]*install[^\n]*kirocrew(==|\s|\"|$)", text, re.M)


def _unit(fy: Factory) -> Path:
    (unit,) = (fy.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*.service")
    return unit


def test_the_linux_unit_writes_working_directory_without_quotes(factory: Factory) -> None:
    """#232: systemd takes WorkingDirectory= as it is, so a quote made it "not absolute"."""
    if factory.system != "Linux":
        pytest.skip("the systemd unit is written on Linux only")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    lines = [x for x in _unit(factory).read_text().splitlines() if x.startswith("WorkingDirectory=")]
    assert lines == [f"WorkingDirectory={str(factory.home).replace('%', '%%')}"], lines
    # ExecStart= and Environment= stay quoted, as systemd reads them there.
    text = _unit(factory).read_text()
    assert 'ExecStart="' in text and 'Environment="KIROCREW_HOME=' in text
    analyze = shutil.which("systemd-analyze")
    if not analyze:
        print("systemd-analyze is not on this machine: the unit was not verified by systemd")
        return
    out = subprocess.run([analyze, "verify", "--user", str(_unit(factory))], capture_output=True, text=True)
    assert "WorkingDirectory" not in out.stdout + out.stderr, out.stdout + out.stderr


def test_sd_path_keeps_spaces_escapes_percent_and_refuses_what_systemd_cannot_take(tmp_path: Path) -> None:
    """A home with a space or a % goes into WorkingDirectory= as systemd reads it."""
    script = Path(__file__).resolve().parents[2] / "install.sh"
    body = "\n".join(re.findall(r"(?ms)^(sd_path\(\) \{.*?^\}$)", script.read_text()))
    assert body, "no sd_path in install.sh"

    def sd_path(value: str) -> subprocess.CompletedProcess[str]:
        prog = 'die() { echo "$*" >&2; exit 2; }\n' + body + '\nsd_path "$1"'
        return subprocess.run(["bash", "-c", prog, "_", value], capture_output=True, text=True)

    assert sd_path("/home/a b/50%").stdout == "/home/a b/50%%"
    assert sd_path('/home/"x"').stdout == '/home/"x"'
    for bad in ("relative/home", "/a\nb"):
        r = sd_path(bad)
        assert r.returncode == 2 and "refusing" in r.stderr and r.stdout == ""


def test_a_home_systemd_cannot_take_stops_before_the_unit_is_written(tmp_path: Path) -> None:
    """The reviews of a667be3: the refusal ran inside "echo ...$(...)" and the write went on."""
    text = (Path(__file__).resolve().parents[2] / "install.sh").read_text()
    funcs = "\n".join(re.search(rf"(?ms)^({name}\(\) \{{.*?^\}}$)", text).group(1)
                      for name in ("sd_path", "fy_write_unit"))
    funcs += "\n" + re.search(r"(?m)^sd_quote\(\) \{.*\}$", text).group(0)
    unit = tmp_path / "u" / "x.service"
    prog = ('die() { echo "install.sh: $*" >&2; exit 1; }\n' + funcs + "\n"
            'fy_command() { FY_CMD=(/bin/true); FY_ENV=(A=b); }\n'
            f'fy_unit_file() {{ echo "{unit}"; }}\nSB=sb\nHOME="$1"\nfy_write_unit\necho written\n')
    r = subprocess.run(["bash", "-c", prog, "_", "relative/home"], capture_output=True, text=True)
    assert r.returncode == 1 and "not an absolute path" in r.stderr and "written" not in r.stdout
    assert not unit.exists() and not unit.with_name("x.service.tmp").exists()
    r = subprocess.run(["bash", "-c", prog, "_", "/home/a b"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "WorkingDirectory=/home/a b\n" in unit.read_text()


def test_a_start_systemd_refuses_shows_systemds_words(factory: Factory) -> None:
    """#232: install.sh hid systemd's message and printed only that the start failed."""
    if factory.system != "Linux":
        pytest.skip("systemd only")
    (factory.home / "systemctl.fails").write_text("Job for x.service failed because the control process exited\n")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode != 0
    assert "Job for x.service failed because the control process exited" in r.stderr
    assert "journalctl --user -u issue-radar-ee-factory-" in r.stderr


def _resum(root: Path) -> None:
    """SHA256SUMS again, for the files the bundle now has."""
    rels = sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.is_file() and p.name not in ("SHA256SUMS", "COMMIT"))
    (root / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((root / r).read_bytes()).hexdigest()}  {r}\n" for r in rels))


def _package_matches(factory: Factory) -> None:
    """Every file of the bundle's SHA256SUMS, except the EE zip, sits in the
    app's data/package with that sha256."""
    dest = factory.fy / "apps" / "issue-radar-ee" / "data" / "package"
    lines = [line.split("  ", 1) for line in (factory.package / "SHA256SUMS").read_text().splitlines()]
    want = {rel: digest for digest, rel in lines if not rel.startswith("ee/")}
    got = {str(p.relative_to(dest)): hashlib.sha256(p.read_bytes()).hexdigest()
           for p in dest.rglob("*") if p.is_file() and p.name not in ("SHA256SUMS", "COMMIT")}
    assert got == want
    assert (dest / "COMMIT").read_bytes() == (factory.package / "COMMIT").read_bytes()
    assert not (dest / "ee").exists()


def _factory_costs_on(factory: Factory) -> None:
    state = json.loads((factory.fy / "state.json").read_text())
    assert state["apps"]["factory-costs"]["enabled"] is True
    assert "factory-costs" in state["trusted"]
    assert "factory-costs" in json.loads(state["config"]["agent.apps_trusted_local"])
    inst = factory.fy / "apps" / "factory-costs"
    assert (inst / "ui" / "dist" / "index.mjs").is_file() and not (inst / "ui" / "src").exists()


def test_the_tools_and_factory_costs_come_with_the_factory_gateway(factory: Factory) -> None:
    """#70 (design #24 step 5): after an install and a second install over it."""
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "tools: " in r.stdout and "factory-costs: installed, trusted" in r.stdout
    _package_matches(factory)
    _factory_costs_on(factory)
    # The second install over it: the same files, Factory Costs left as it is.
    calls = factory.fy / "calls.log"
    before = calls.read_text().count("app install")
    again = factory.factory("--home", str(factory.fy))
    assert again.returncode == 0, again.stdout + again.stderr
    _package_matches(factory)
    _factory_costs_on(factory)
    assert calls.read_text().count("app install") == before
    assert "app uninstall factory-costs" not in calls.read_text()
    # A changed Factory Costs in the bundle is installed again, and stays trusted and enabled.
    (factory.package / "apps" / "factory-costs" / "backend" / "main.py").write_text("print('costs 2')\n")
    _resum(factory.package)
    changed = factory.factory("--home", str(factory.fy))
    assert changed.returncode == 0, changed.stdout + changed.stderr
    assert "app uninstall factory-costs" in calls.read_text()
    assert (factory.fy / "apps" / "factory-costs" / "backend" / "main.py").read_text() == "print('costs 2')\n"
    _package_matches(factory)
    _factory_costs_on(factory)
    # A newer bundle of the same Kiro Crew replaces the tools as a whole.
    (factory.package / "skills" / "kirocrew-factory" / "SKILL.md").write_text("# newer\n")
    (factory.package / "templates" / "AGENTS.md.tmpl").unlink()
    _resum(factory.package)
    newer = factory.factory("--home", str(factory.fy))
    assert newer.returncode == 0, newer.stdout + newer.stderr
    _package_matches(factory)
    assert not (factory.fy / "apps" / "issue-radar-ee" / "data" / "package" / "templates" / "AGENTS.md.tmpl").exists()


def test_a_damaged_or_missing_bundle_is_refused_before_anything_is_made(factory: Factory) -> None:
    (factory.package / "factory" / "fcore.py").write_text("changed\n")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1 and "does not match its SHA256SUMS (factory/fcore.py)" in r.stderr, r.stdout + r.stderr
    none = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={"NO_PACKAGE": "1"})
    assert none.returncode == 1 and "pass its folder with --package DIR" in none.stderr, none.stdout + none.stderr
    assert not (factory.home / ".issue-radar-ee" / "factories").exists()


def test_the_bundle_is_found_two_folders_up_without_package(factory: Factory) -> None:
    """INSTALL.md: the EE zip unpacked in the bundle's ee/ folder finds the bundle by itself."""
    inside = factory.package / "ee" / "issue-radar-ee-0.1.0"
    shutil.move(str(factory.bundle), str(inside))
    factory.bundle = inside
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={"NO_PACKAGE": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    _package_matches(factory)
    _factory_costs_on(factory)


def test_a_damaged_ee_zip_in_the_bundle_is_refused_too(factory: Factory) -> None:
    (factory.package / "ee" / "issue-radar-ee-0.1.0.zip").write_text("other bytes\n")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1 and "(ee/issue-radar-ee-0.1.0.zip)" in r.stderr, r.stdout + r.stderr


def test_a_lost_factory_costs_trust_grant_is_given_back(factory: Factory) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    state_file = factory.fy / "state.json"
    state = json.loads(state_file.read_text())
    state["config"]["agent.apps_trusted_local"] = json.dumps([])
    state_file.write_text(json.dumps(state))
    r = factory.factory("--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "runs with this bundle's app, tools" not in r.stdout
    _factory_costs_on(factory)


def _override_local_trust(factory: Factory, value: object) -> subprocess.CompletedProcess[str]:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    (factory.fy / "config.local.json").write_text(json.dumps({"agent.apps_trusted_local": value}))
    return factory.factory("--home", str(factory.fy))


def test_a_trust_list_that_does_not_change_is_refused(factory: Factory) -> None:
    """A value in config.local.json wins over config.json: the grant would do nothing."""
    r = _override_local_trust(factory, [])
    assert r.returncode == 1 and "agent.apps_trusted_local did not change" in r.stderr, r.stdout + r.stderr
    assert "it is set in config.local.json: edit it there" in r.stderr  # #485: only when it is


def test_a_trust_list_that_is_not_a_list_is_refused(factory: Factory) -> None:
    r = _override_local_trust(factory, "factory-costs")
    assert r.returncode == 1 and "agent.apps_trusted_local is not a list" in r.stderr, r.stdout + r.stderr


def _fake_curl(factory: Factory, *, serve: bool) -> Path:
    """A curl that answers the cli.sh URL itself (serving the fake installer, or failing) and
    hands every other call to the real curl, which the health checks use."""
    real = shutil.which("curl")
    calls = factory.kc_log.parent / "curl-cli.log"
    body = (f'for a in "$@"; do [ "$a" = "https://download.crew.kiro.dev/cli.sh" ] && hit=1; done\n'
            f'if [ -n "${{hit:-}}" ]; then\n'
            f'  echo "$*" >>"{calls}"\n'
            + (f'  while [ $# -gt 0 ]; do [ "$1" = -o ] && cp "{factory.kc_cli}" "$2"; shift; done; exit 0\n'
               if serve else '  exit 22\n')
            + f'fi\nexec "{real}" "$@"\n')
    fake = factory.kc_log.parent / "fakebin" / "curl"
    fake.write_text("#!/bin/sh\n" + body)
    fake.chmod(0o755)
    return calls


def test_without_a_local_copy_the_installer_is_downloaded_from_kiro_crew(factory: Factory) -> None:
    """#206: the default path fetches cli.sh over https from download.crew.kiro.dev."""
    calls = _fake_curl(factory, serve=True)
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={"IR_EE_KC_INSTALLER": ""})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "--proto =https" in calls.read_text()
    assert factory.kc_log.read_text().count("version=0.12.0 ") == 1


def test_a_download_that_fails_says_so_and_the_next_run_finishes(factory: Factory) -> None:
    _fake_curl(factory, serve=False)
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={"IR_EE_KC_INSTALLER": ""})
    assert r.returncode == 1 and "cannot download Kiro Crew's installer" in r.stderr, r.stdout + r.stderr
    assert not factory.kc_log.exists()
    _fake_curl(factory, serve=True)
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={"IR_EE_KC_INSTALLER": ""})
    assert r.returncode == 0, r.stdout + r.stderr


# --------------------------------------------------------------- #196: factory config, --gitlab-host

SECOND_LINE = "# Second gateway: merger and triager not carried\n"
BUNDLE_LINE = "# Issue Radar EE config bundle WITH SECRET VALUES (ee-config export --with-secrets).\n"
FAKE_EE_CONFIG = r'''#!/bin/bash
# A fake ee-config (#196): each call is a line of LOGDIR/ee-config.log; the `merges:` line it
# prints (#568) and the exit codes of apply and plan come from files in LOGDIR.
d=LOGDIR
echo "$*" >>"$d/ee-config.log"
case "$1" in
  gateway) cat "$d/switches" 2>/dev/null || printf 'merges: 0 repositories\n'; echo running ;;
  apply) [ -f "$2" ] || { echo "no bundle" >&2; exit 1; }
         [ "${3:-}" != --crew-ids ] || cp "$4" "$d/crew-ids.seen"   # #311: what the move passed
         h=$(printf '%s\n' "$@" | sed -n '/^--home$/{n;p;}')   # #514: the vault the apply finds
         [ ! -f "$h/.vault/secrets.enc" ] || cp "$h/.vault/secrets.enc" "$d/vault-at-apply"
         exit "$(cat "$d/apply-rc" 2>/dev/null || echo 0)" ;;
  plan) echo "noop credential x"; exit "$(cat "$d/plan-rc" 2>/dev/null || echo 0)" ;;
  *) exit 1 ;;
esac
'''


def _ee_config(factory: Factory, switches: str = "merges: 0 repositories\n") -> Path:
    d = factory.kc_cli.parent / "fake-ee-config"
    d.mkdir(exist_ok=True)
    (d / "switches").write_text(switches)
    (d / "ee-config.log").write_text("")
    f = d / "ee-config"
    f.write_text(FAKE_EE_CONFIG.replace("LOGDIR", str(d)))
    f.chmod(0o755)
    return f


def _bundle(factory: Factory, first: str, mode: int = 0o600) -> Path:
    b = factory.kc_cli.parent / "ee-bundle.yaml"
    b.write_text(first + BUNDLE_LINE + "version: 1\ncredentials: {}\n")
    b.chmod(mode)
    return b


def _config(factory: Factory, bundle: Path, kind: str, eec: Path, home: Path | None = None):
    return factory.factory("config", "--home", str(home or factory.fy), "--from", str(bundle), "--as", kind,
                           env={"IR_EE_CONFIG": str(eec)})


def _calls(eec: Path) -> list[str]:
    return [ln.split()[0] for ln in (eec.parent / "ee-config.log").read_text().splitlines() if ln.strip()]


def test_factory_config_applies_then_plans_and_deletes_the_bundle(factory: Factory) -> None:
    """#196 items 4 to 6: apply, then plan --check, the bundle gone, the switches and the
    setup check printed; an added bundle and a moved one both go through."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    for kind, first in (("added", SECOND_LINE), ("moved", "")):
        (eec.parent / "ee-config.log").write_text("")
        bundle = _bundle(factory, first)
        r = _config(factory, bundle, kind, eec)
        assert r.returncode == 0, r.stdout + r.stderr
        assert _calls(eec) == ["gateway", "apply", "plan", "gateway"], _calls(eec)
        log = (eec.parent / "ee-config.log").read_text()
        assert f"apply {bundle} --port {factory.fy_port} --home {factory.fy}" in log
        assert f"plan {bundle} --check --port {factory.fy_port} --home {factory.fy}" in log
        assert not bundle.exists()
        assert "merges: 0 repositories" in r.stdout and "no_binding" in r.stdout
        assert f"deleted {bundle}" in r.stdout


def _state_pack(factory: Factory, manifest: object | None) -> Path:
    """A state pack (design move-carries-state, section 3): a tar with MANIFEST.json at its top."""
    import io
    import tarfile

    pack = factory.kc_cli.parent / "state.tar"
    with tarfile.open(pack, "w") as tar:
        if manifest is not None:
            data = json.dumps(manifest).encode()
            info = tarfile.TarInfo("MANIFEST.json")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        other = tarfile.TarInfo("crew-log/x")
        tar.addfile(other, io.BytesIO(b""))
    pack.chmod(0o600)
    return pack


def test_factory_config_with_a_state_pack_passes_its_crew_ids_and_keeps_the_pack(factory: Factory) -> None:
    """#311 (design move-carries-state, step 2): `config --as moved --state <pack>` makes the crews
    with the ids the pack names: its MANIFEST.json's crew_ids go to ee-config apply and plan as
    --crew-ids; the pack itself is read, never deleted (state unpack needs it)."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    ids = {"stand-calc": {"Bode": "c_1a2b3c4d", "Jrr": "c_5e6f7a8b"}}
    pack = _state_pack(factory, {"version": 1, "crew_ids": ids})
    bundle = _bundle(factory, "")
    r = factory.factory("config", "--home", str(factory.fy), "--from", str(bundle), "--as", "moved",
                        "--state", str(pack), env={"IR_EE_CONFIG": str(eec)})
    assert r.returncode == 0, r.stdout + r.stderr
    log = (eec.parent / "ee-config.log").read_text()
    assert f"apply {bundle} --crew-ids " in log and f"plan {bundle} --check --crew-ids " in log, log
    assert json.loads((eec.parent / "crew-ids.seen").read_text()) == {"version": 1, "crews": ids}
    assert "crew ids from the state pack: 2" in r.stdout
    assert pack.is_file() and not bundle.exists()
    # The ids file is private and gone after the command.
    seen = next(ln for ln in log.splitlines() if ln.startswith("apply ")).split("--crew-ids ")[1].split()[0]
    assert not Path(seen).exists()


@pytest.mark.parametrize("case", ["added", "no-manifest", "not-a-tar", "no-crew-ids"])
def test_a_state_pack_that_cannot_be_used_is_refused_before_anything_is_applied(factory: Factory, case: str) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    manifest = {"no-manifest": None, "no-crew-ids": {"version": 1}}.get(case, {"version": 1, "crew_ids": {}})
    pack = _state_pack(factory, manifest)
    if case == "not-a-tar":
        pack.write_text("not a tar\n")
    bundle = _bundle(factory, SECOND_LINE if case == "added" else "")
    r = factory.factory("config", "--home", str(factory.fy), "--from", str(bundle), "--as",
                        "added" if case == "added" else "moved", "--state", str(pack), env={"IR_EE_CONFIG": str(eec)})
    assert r.returncode == 1 and "refusing --state" in r.stderr, (case, r.stdout + r.stderr)
    assert "apply" not in _calls(eec), (case, _calls(eec))
    assert pack.exists()
    assert not bundle.exists(), case  # a refusal deletes the bundle (step 5); review of 40d9ca06


# #514: the core's vault, faked: .vault/secrets.enc is plain JSON {name: value} (a test's own
# stand-in for the encrypted store; the calls are the ones the installer makes).
FAKE_VAULT = '''import json
from pathlib import Path


class SecretValue:
    def __init__(self, v):
        self._v = v

    def reveal(self):
        return self._v


class SecretVault:
    def __init__(self, config_dir):
        self._f = Path(config_dir) / ".vault" / "secrets.enc"

    def _all(self):
        return json.loads(self._f.read_text()) if self._f.is_file() else {}

    def get(self, name):
        a = self._all()
        return SecretValue(a[name]) if name in a else None

    def set_sync(self, name, value):
        self._f.parent.mkdir(mode=0o700, exist_ok=True)
        self._f.write_text(json.dumps({**self._all(), name: value}))
'''
OPERATOR, MERGER = "IR_EE_GITLAB_EXAMPLE_COM_OPERATOR", "IR_EE_STAND_CALC_MERGER"


def _vault_core(factory: Factory) -> None:
    site = next(Path(f"{factory.fy}-core").glob("lib/python*/site-packages"))
    (site / "kiro_crew" / "secrets").mkdir(parents=True, exist_ok=True)
    (site / "kiro_crew" / "__init__.py").write_text("")
    (site / "kiro_crew" / "secrets" / "__init__.py").write_text("")
    (site / "kiro_crew" / "secrets" / "vault.py").write_text(FAKE_VAULT)


def _vault_bundle(factory: Factory) -> Path:
    """A moved gateway's bundle whose operator and merger tokens are crew-vault credentials."""
    b = factory.kc_cli.parent / "ee-bundle.yaml"
    b.write_text(BUNDLE_LINE + "version: 1\ncredentials:\n"
                 f"  gitlab-operator:\n    kind: crew-vault\n    name: {OPERATOR}\n"
                 f"  stand-calc-merger:\n    kind: crew-vault\n    name: {MERGER}\n"
                 "  bot:\n    kind: file\n    path: /x/bot.token\n")
    b.chmod(0o600)
    return b


def _vault_pack(factory: Factory, secrets: dict | None, damaged: bool = False) -> Path:
    """A state pack as `state pack` writes it; with *secrets* (--with-secrets) its .vault/."""
    import io
    import tarfile

    # A pack of a gateway with no vault (secrets: [], as state pack writes it) has no .vault/.
    files = {} if not secrets else {".vault/secrets.enc": json.dumps(secrets).encode(),
                                    ".vault/.vault_key": b"key bytes\n"}
    manifest = {"format": 1, "version": 1, "crew_ids": {"stand-calc": {"Bode": "c_1a2b3c4d"}},
                "secrets": sorted(secrets) if secrets is not None else "not included",
                "parts": {r: {"size": len(d), "sha256": hashlib.sha256(d).hexdigest()} for r, d in files.items()}}
    if damaged:
        files[".vault/secrets.enc"] = json.dumps({**(secrets or {}), OPERATOR: "swapped"}).encode()
    pack = factory.kc_cli.parent / "state.tar"
    with tarfile.open(pack, "w") as tar:
        for rel, data in {"MANIFEST.json": json.dumps(manifest).encode(), **files}.items():
            info = tarfile.TarInfo(rel)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    pack.chmod(0o600)
    return pack


def _vault_of(factory: Factory) -> dict:
    f = factory.fy / ".vault" / "secrets.enc"
    return json.loads(f.read_text()) if f.is_file() else {}


def test_a_move_takes_the_vault_secrets_its_bundle_needs_from_the_pack_before_the_apply(factory: Factory) -> None:
    """#514: the operator's and the merger's tokens are crew-vault credentials; the apply with
    --state finds them in the new gateway's vault, taken from the pack's .vault/. The pack's value
    wins over one typed here (the unpack after the apply lays the pack's vault in anyway), and a
    secret the bundle does not name is left alone."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    _vault_core(factory)
    (factory.fy / ".vault").mkdir(mode=0o700, exist_ok=True)
    (factory.fy / ".vault" / "secrets.enc").write_text(json.dumps({MERGER: "typed-here", "other": "o"}))
    eec = _ee_config(factory)
    pack = _vault_pack(factory, {OPERATOR: "op-token", MERGER: "old-merger", "docs-key": "d"})
    bundle = _vault_bundle(factory)
    r = factory.factory("config", "--home", str(factory.fy), "--from", str(bundle), "--as", "moved",
                        "--state", str(pack), env={"IR_EE_CONFIG": str(eec)})
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(eec) == ["gateway", "apply", "plan", "gateway"], _calls(eec)
    want = {MERGER: "old-merger", "other": "o", OPERATOR: "op-token"}
    assert json.loads((eec.parent / "vault-at-apply").read_text()) == want == _vault_of(factory)
    assert f"vault secrets from the state pack: 2 set ({OPERATOR}, {MERGER}), 0 already the same here" in r.stdout
    assert "typed-here" not in r.stdout + r.stderr
    assert "op-token" not in r.stdout + r.stderr
    assert pack.is_file() and not bundle.exists()


@pytest.mark.parametrize("secrets", [None, {}], ids=["without-secrets", "no-vault-on-the-old-gateway"])
def test_a_move_with_a_pack_without_a_vault_uses_the_secrets_typed_on_the_new_gateway(factory: Factory,
                                                                                    secrets) -> None:
    """#514: a pack made without --with-secrets, or with it on a gateway that had no vault,
    leaves this gateway's vault as it is (the unpack keeps it too), so secrets typed under
    Settings > Secrets are the ones the apply reads."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    _vault_core(factory)
    typed = {OPERATOR: "typed", MERGER: "typed"}
    (factory.fy / ".vault").mkdir(mode=0o700, exist_ok=True)
    (factory.fy / ".vault" / "secrets.enc").write_text(json.dumps(typed))
    eec = _ee_config(factory)
    r = factory.factory("config", "--home", str(factory.fy), "--from", str(_vault_bundle(factory)), "--as", "moved",
                        "--state", str(_vault_pack(factory, secrets)), env={"IR_EE_CONFIG": str(eec)})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "vault secrets the bundle needs: 2, all on this gateway" in r.stdout
    assert _vault_of(factory) == typed


@pytest.mark.parametrize("case", ["no-state", "pack-without-secrets", "pack-without-them", "only-typed-here",
                                  "pack-damaged"])
def test_a_move_whose_vault_secrets_cannot_be_brought_is_refused_before_anything(factory: Factory, case: str) -> None:
    """#514: without --state, or with a pack that does not carry them, the apply is refused
    before anything is applied; the message names the missing secrets and the two ways to
    bring them; the bundle is kept for the next try and the vault is as it was."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    _vault_core(factory)
    before = {}
    if case == "only-typed-here":
        # Typed here, but the pack's vault (which the unpack lays in) lacks it: it would be gone.
        before = {OPERATOR: "typed-here", MERGER: "typed-here"}
        (factory.fy / ".vault").mkdir(mode=0o700, exist_ok=True)
        (factory.fy / ".vault" / "secrets.enc").write_text(json.dumps(before))
    eec = _ee_config(factory)
    bundle = _vault_bundle(factory)
    args = ["config", "--home", str(factory.fy), "--from", str(bundle), "--as", "moved"]
    if case != "no-state":
        secrets = {"pack-without-secrets": None, "pack-damaged": {OPERATOR: "o", MERGER: "m"}}.get(case, {MERGER: "m"})
        pack = _vault_pack(factory, secrets, damaged=case == "pack-damaged")
        args += ["--state", str(pack)]
    r = factory.factory(*args, env={"IR_EE_CONFIG": str(eec)})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "apply" not in _calls(eec), _calls(eec)
    if case == "pack-damaged":
        # The pack's vault does not match its manifest: refused, nothing set, the bundle deleted.
        assert "does not match its sha256 in the manifest" in r.stderr, r.stderr
        assert not bundle.exists() and _vault_of(factory) == {}
        return
    assert OPERATOR in r.stderr and (MERGER in r.stderr) == (case in ("no-state", "pack-without-secrets")), r.stderr
    why = {"no-state": "no state pack was given", "pack-without-secrets": "made without --with-secrets",
           "pack-without-them": "the state pack's vault does not hold",
           "only-typed-here": "lays that vault in place of this gateway's"}[case]
    assert why in r.stderr and "--with-secrets" in r.stderr and "Settings > Secrets" in r.stderr, r.stderr
    assert f"nothing was applied, and the bundle is kept: {bundle}" in r.stderr, r.stderr
    assert bundle.is_file() and _vault_of(factory) == before


@pytest.mark.parametrize("case", ["no-home", "merges", "readable", "added-without-line", "moved-with-line",
                                  "not-a-bundle"])
def test_each_refusal_of_factory_config_changes_nothing_and_deletes_the_bundle(factory: Factory, case: str) -> None:
    """#196 items 1 to 3 and 5: each refusal applies nothing, and the bundle is gone after it."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory, "merges: 1 repositories\n" if case == "merges" else "merges: 0 repositories\n")
    first = {"added-without-line": "", "moved-with-line": SECOND_LINE}.get(case, SECOND_LINE)
    bundle = _bundle(factory, first, 0o644 if case == "readable" else 0o600)
    if case == "not-a-bundle":
        bundle.write_text("version: 1\n")
        bundle.chmod(0o600)
    kind = "moved" if case in ("moved-with-line", "not-a-bundle") else "added"
    home = factory.home / "not-a-factory" if case == "no-home" else None
    if home:
        home.mkdir()
    r = _config(factory, bundle, kind, eec, home)
    assert r.returncode == 1, (case, r.stdout + r.stderr)
    assert "refusing" in r.stderr, (case, r.stderr)
    assert "apply" not in _calls(eec), (case, _calls(eec))
    # A file that is not a bundle is not this command's to delete (review of !266); a bundle is.
    assert bundle.exists() == (case == "not-a-bundle"), case
    reason = {"no-home": "not a factory home", "merges": "merges: 1 repositories", "readable": "others can read",
              "added-without-line": "not a second-gateway bundle", "moved-with-line": "a second-gateway bundle",
              "not-a-bundle": "not an Issue Radar EE config bundle"}[case]
    assert reason in r.stderr, (case, r.stderr)


@pytest.mark.parametrize("fail", ["apply", "plan"])
def test_a_failed_apply_or_a_plan_with_changes_fails_and_deletes_the_bundle(factory: Factory, fail: str) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    (eec.parent / f"{fail}-rc").write_text("1" if fail == "apply" else "2")
    bundle = _bundle(factory, SECOND_LINE)
    r = _config(factory, bundle, "added", eec)
    assert r.returncode == 1, r.stdout + r.stderr
    assert not bundle.exists()
    assert ("apply failed" if fail == "apply" else "not all noop") in r.stderr, r.stderr
    if fail == "apply":
        assert "plan" not in _calls(eec)


def test_an_apply_whose_verification_failed_still_checks_the_plan(factory: Factory) -> None:
    """Review of !266: apply exit 3 is applied with a failed verification; the plan is still
    checked, the command fails and says so, and the bundle is gone (its config is in)."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    (eec.parent / "apply-rc").write_text("3")
    bundle = _bundle(factory, SECOND_LINE)
    r = _config(factory, bundle, "added", eec)
    assert r.returncode == 1, r.stdout + r.stderr
    assert _calls(eec)[:3] == ["gateway", "apply", "plan"], _calls(eec)
    assert "applied, but the verification after it failed" in r.stderr, r.stderr
    assert not bundle.exists()


def test_a_bundle_in_a_folder_that_does_not_exist_is_refused(factory: Factory) -> None:
    """Review of !266: a --from whose folder is missing never falls back to another path."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    r = _config(factory, factory.home / "no-such-folder" / "ee-bundle.yaml", "added", eec)
    assert r.returncode == 1 and "no folder" in r.stderr, r.stdout + r.stderr
    assert _calls(eec) == []


def test_a_factory_gateway_that_does_not_answer_is_refused(factory: Factory) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    eec = _ee_config(factory)
    bundle = _bundle(factory, SECOND_LINE)
    r = _config(factory, bundle, "added", eec)
    assert r.returncode == 1 and "does not answer" in r.stderr, r.stdout + r.stderr
    assert _calls(eec) == [] and not bundle.exists()


def test_factory_config_needs_its_three_options(factory: Factory) -> None:
    eec = _ee_config(factory)
    for args in (("config", "--home", str(factory.fy)), ("config", "--from", "x", "--as", "added"),
                 ("config", "--home", str(factory.fy), "--from", "x", "--as", "copied"),
                 ("--from", "x"), ("--gitlab-host",)):
        r = factory.factory(*args, env={"IR_EE_CONFIG": str(eec)})
        assert r.returncode == 2, (args, r.stdout + r.stderr)


def test_gitlab_hosts_are_set_before_the_first_start(factory: Factory) -> None:
    """#196 (found 7): --gitlab-host, repeatable, is the core's dashboard.gitlab_hosts before
    the gateway first starts; a host that is not a host name is refused before anything."""
    bad = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), "--gitlab-host", "x;rm -rf /")
    assert bad.returncode == 1 and "not a host name" in bad.stderr, bad.stdout + bad.stderr
    assert not factory.fy.exists()
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port),
                        "--gitlab-host", "gitlab.example.com", "--gitlab-host", "git.corp.example:8443")
    assert r.returncode == 0, r.stdout + r.stderr
    state = json.loads((factory.fy / "state.json").read_text())
    assert json.loads(state["config"]["dashboard.gitlab_hosts"]) == ["gitlab.example.com", "git.corp.example:8443"]
    calls = (factory.fy / "calls.log").read_text().splitlines()
    set_at = next(i for i, c in enumerate(calls) if "dashboard.gitlab_hosts" in c)
    start_at = next(i for i, c in enumerate(calls) if c.split()[:1] == ["gateway"])
    assert set_at < start_at, calls
    # Again with another host on a gateway that runs: set, and the gateway started again.
    r = factory.factory("--home", str(factory.fy), "--gitlab-host", "gitlab.other.example")
    assert r.returncode == 0, r.stdout + r.stderr
    state = json.loads((factory.fy / "state.json").read_text())
    assert json.loads(state["config"]["dashboard.gitlab_hosts"]) == ["gitlab.other.example"]
    # Without --gitlab-host the hosts stay as they are.
    assert factory.factory("--home", str(factory.fy)).returncode == 0
    state = json.loads((factory.fy / "state.json").read_text())
    assert json.loads(state["config"]["dashboard.gitlab_hosts"]) == ["gitlab.other.example"]


def _tools(factory: Factory, *names: str) -> Path:
    """A folder for IR_EE_TOOL_PATH holding fake programs of these names only."""
    d = factory.home / ("tools-" + "-".join(names or ("none",)))
    d.mkdir(exist_ok=True)
    for n in names:
        (d / n).write_text("#!/bin/sh\nexit 0\n")
        (d / n).chmod(0o755)
    return d


def test_the_factory_says_what_this_machine_still_needs(factory: Factory) -> None:
    """#233 item 2: git, the code host's program and kiro-cli, each with how to install it;
    the gateway still runs (exit 0). With all of them there, no list."""
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port),
                        "--gitlab-host", "gitlab.example.com", env={"IR_EE_TOOL_PATH": str(_tools(factory))})
    assert r.returncode == 0, r.stdout + r.stderr
    need = r.stdout[r.stdout.index("This machine still needs:"):]
    assert "  - git: " in need and "  - glab (for the GitLab in dashboard.gitlab_hosts): " in need
    assert "  - kiro-cli: curl -fsSL https://cli.kiro.dev/install | bash, then kiro-cli login" in need
    assert f"Then restart the gateway: bash install.sh factory restart --home {factory.fy}" in need
    r = factory.factory("--home", str(factory.fy), env={"IR_EE_TOOL_PATH": str(_tools(factory, "git", "glab", "kiro-cli"))})
    assert r.returncode == 0 and "still needs" not in r.stdout, r.stdout + r.stderr
    # No GitLab host: glab or gh, whichever the code host is; gh alone is enough.
    state = json.loads((factory.fy / "state.json").read_text())
    state["config"]["dashboard.gitlab_hosts"] = "[]"
    (factory.fy / "state.json").write_text(json.dumps(state))
    r = factory.factory("--home", str(factory.fy), env={"IR_EE_TOOL_PATH": str(_tools(factory, "git", "kiro-cli"))})
    assert "  - glab for GitLab (" in r.stdout and " or gh for GitHub " in r.stdout, r.stdout
    r = factory.factory("--home", str(factory.fy), env={"IR_EE_TOOL_PATH": str(_tools(factory, "git", "gh", "kiro-cli"))})
    assert "still needs" not in r.stdout, r.stdout


@pytest.mark.parametrize("case", ["git_missing", "glab_missing", "bundle-needs-gh"])
def test_factory_config_refuses_a_machine_without_git_or_the_code_hosts_program(factory: Factory, case: str) -> None:
    """#233 item 3: refused before anything is written; the bundle stays for the next try.
    An empty gateway has no forge yet, so the bundle's forges count too."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    bundle = _bundle(factory, "")
    problems = [] if case == "bundle-needs-gh" else [{"code": case, "message": "x"}]
    (factory.fy / "setup-check.json").write_text(json.dumps(
        {"ok": not problems, "problems": problems, "tools": {"git": "/usr/bin/git", "glab": None, "gh": None}}))
    if case == "bundle-needs-gh":
        bundle.write_text(BUNDLE_LINE + "version: 1\nforges:\n  gh: {kind: github, host: github.com}\n")
        bundle.chmod(0o600)
    before = bundle.read_text()
    r = _config(factory, bundle, "moved", eec)
    assert r.returncode == 1, r.stdout + r.stderr
    want = {"git_missing": "git", "glab_missing": "glab", "bundle-needs-gh": "gh"}[case]
    assert f"refusing: missing on this machine: {want};" in r.stderr, r.stderr
    assert f"the bundle is kept: {bundle}" in r.stderr and "This machine still needs:" in r.stderr
    if case == "bundle-needs-gh":  # reviews of !278: the list names the program found missing
        assert "  - gh (for the GitHub of the bundle): " in r.stderr and "glab" not in r.stderr, r.stderr
    assert bundle.read_text() == before and "apply" not in _calls(eec), _calls(eec)


def test_factory_config_goes_on_when_the_bundles_code_host_program_is_there(factory: Factory) -> None:
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    bundle = _bundle(factory, "")
    bundle.write_text(BUNDLE_LINE + "version: 1\ncredentials:\n  k: {kind: github-app, app_id: 1}\n"
                      "forges:\n  stand:\n    kind: gitlab\n    host: gitlab.example.com\n")
    bundle.chmod(0o600)
    (factory.fy / "setup-check.json").write_text(json.dumps(
        {"ok": True, "problems": [], "tools": {"git": "/usr/bin/git", "glab": "/usr/bin/glab", "gh": None}}))
    r = _config(factory, bundle, "moved", eec)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(eec) == ["gateway", "apply", "plan", "gateway"] and not bundle.exists()


@pytest.mark.parametrize("case", ["unreadable-check", "readable-bundle"])
def test_only_a_named_missing_program_keeps_the_bundle(factory: Factory, case: str) -> None:
    """Reviews of !278: a setup check that cannot be read is a plain refusal (bundle deleted,
    no program named); a bundle others can read is refused for that first, and deleted."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    bundle = _bundle(factory, "", 0o644 if case == "readable-bundle" else 0o600)
    (factory.fy / "setup-check.json").write_text(
        "not json" if case == "unreadable-check"
        else json.dumps({"ok": False, "problems": [{"code": "glab_missing", "message": "x"}], "tools": {}}))
    r = _config(factory, bundle, "moved", eec)
    assert r.returncode == 1, r.stdout + r.stderr
    assert not bundle.exists() and "apply" not in _calls(eec)
    assert "is kept" not in r.stderr and "still needs" not in r.stderr, r.stderr
    want = "setup check could not be read" if case == "unreadable-check" else "others can read"
    assert want in r.stderr, r.stderr


def test_a_bundle_with_forges_decides_which_program_is_needed(factory: Factory) -> None:
    """Review of !278: a GitHub bundle on a gateway whose setup check still says glab_missing
    (from dashboard.gitlab_hosts, before any forge) needs gh, not glab."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    eec = _ee_config(factory)
    bundle = _bundle(factory, "")
    bundle.write_text(BUNDLE_LINE + "version: 1\nforges:\n  gh: {kind: github, host: github.com}\n")
    bundle.chmod(0o600)
    (factory.fy / "setup-check.json").write_text(json.dumps(
        {"ok": False, "problems": [{"code": "glab_missing", "message": "x"}],
         "tools": {"git": "/usr/bin/git", "glab": None, "gh": "/usr/bin/gh"}}))
    r = _config(factory, bundle, "moved", eec)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "apply" in _calls(eec) and not bundle.exists()


# ------------------------------------------------------------ factory upgrade (#207)
#
# Operation B, step 1 (docs/designs/operation-b-upgrade.md): `install.sh factory
# upgrade` from one fake bundle to another, its state file and its way back.

NEW_COMMIT = "fedcba9876543210fedcba9876543210fedcba98"
OLD_COMMIT = "0123456789abcdef0123456789abcdef01234567"


def _installed(factory: Factory) -> None:
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr


def _ee_zip(factory: Factory, manifest: bytes | None = None,
            at: str = "issue-radar-ee-0.1.0/app/issue-radar-ee/MANIFEST.sha256") -> None:
    """The bundle's EE zip as build-release.sh makes it: one folder, issue-radar-ee-<version>/,
    with the app in app/issue-radar-ee/; here only its MANIFEST.sha256, the one the upgrade
    compares with the app next to install.sh."""
    import zipfile
    zips = list((factory.package / "ee").glob("*.zip"))
    for z in zips:
        z.unlink()
    with zipfile.ZipFile(factory.package / "ee" / "issue-radar-ee-0.1.0.zip", "w") as z:
        z.writestr(at, manifest if manifest is not None else (factory.app_src / "MANIFEST.sha256").read_bytes())


def _newer_bundle(factory: Factory, version: int) -> None:
    """The next release: the radar, a tool and Factory Costs changed, a new COMMIT."""
    (factory.app_src / "vendor" / "kirocrew_ee" / "__init__.py").write_text(f"VERSION = {version}\n")
    factory.write_manifest()
    _ee_zip(factory)
    (factory.package / "skills" / "kirocrew-factory" / "SKILL.md").write_text(f"# the factory skill {version}\n")
    (factory.package / "apps" / "factory-costs" / "backend" / "main.py").write_text(f"print('costs {version}')\n")
    (factory.package / "COMMIT").write_text(NEW_COMMIT + "\n")
    _resum(factory.package)


def _core_stub(factory: Factory) -> Path:
    return Path(f"{factory.fy}-core") / "bin" / "kirocrew"


def _when_new(factory: Factory, version: int, marker: str, code: str) -> None:
    """The factory's own core runs `code` in the branch `marker` (an `elif ...:` line of the
    stub) once the app of `version` is installed in this home."""
    stub = _core_stub(factory)
    text = stub.read_text()
    assert marker in text and marker.startswith("elif ") and marker.endswith(":")
    test = (f'"VERSION = {version}" in (data_home / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" '
            f'/ "__init__.py").read_text()')
    stub.write_text(text.replace(marker, f"{marker[:-1]} and {test}:\n    {code}\n{marker}", 1))


def _upgrade(factory: Factory, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """`install.sh factory upgrade`, as Factory.factory runs it, with room for its steps: it
    installs, starts and checks the gateway, and a failed step does it again for the way back."""
    full = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
            "KIROCREW_CORE": str(factory.venv), **(env or {})}
    # #340: the mode is said; when it suits unless the test names one (or "--no-mode" for none).
    if "--no-mode" in args:
        args = tuple(a for a in args if a != "--no-mode")
    elif not {"--now", "--force", "--when-it-suits"} & set(args):   # #575: --force is --now
        args = (*args, "--when-it-suits")
    return subprocess.run(["bash", str(factory.bundle / "install.sh"), "factory", "upgrade", *args,
                           "--package", str(factory.package)], capture_output=True, text=True, env=full, timeout=300)


def _fy_state(factory: Factory) -> dict:
    f = factory.fy / "factory.state.json"
    assert f.stat().st_mode & 0o777 == 0o600
    return json.loads(f.read_text())


def _service_file(factory: Factory) -> Path:
    if factory.system == "Darwin":
        return next((factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*.plist"))
    return next((factory.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*.service"))


SWITCHES = Path("apps") / "issue-radar-ee" / "data" / "gateway-switches.json"


def _switches(factory: Factory) -> dict:
    """The switch file as the radar reads it, without the Stop keys: the radar itself
    rewrites the file at Stop and Resume (#208), so its bytes are not the installer's."""
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
    return {k: v for k, v in doc.items() if k not in ("stopped", "stopped_by", "stopped_at")}


def _snapshot(factory: Factory) -> dict:
    """What the way back must put back byte for byte: the app with its data (the tools are in
    it), Factory Costs and its stage, the service file. The switch file is compared by
    content (_switches)."""
    app = _tree(factory.fy / "apps" / "issue-radar-ee")
    app.pop(str(SWITCHES.relative_to(Path("apps") / "issue-radar-ee")), None)
    return {"app": app, "switches": _switches(factory),
            "fc": _tree(factory.fy / "apps" / "factory-costs"),
            "fc-src": _tree(factory.fy / "app-src" / "factory-costs"),
            "service": _tree(_service_file(factory))}


def test_an_upgrade_moves_the_radar_tools_and_factory_costs_and_keeps_the_switches(factory: Factory) -> None:
    _installed(factory)
    switches = factory.fy / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    switches.write_text('{"version": 1, "triager": true, "merger": false}\n')
    kept = _switches(factory)
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "upgraded: the factory gateway" in r.stdout
    assert (factory.fy / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / "__init__.py").read_text() == "VERSION = 2\n"
    _package_matches(factory)
    assert (factory.fy / "apps" / "factory-costs" / "backend" / "main.py").read_text() == "print('costs 2')\n"
    _factory_costs_on(factory)
    assert _health(factory.fy_port)
    assert _switches(factory) == kept   # the switches as before; the installer never writes them
    st = _fy_state(factory)
    assert st == {**st, "result": "ok", "commit": NEW_COMMIT, "previous_commit": OLD_COMMIT, "gateway": "running"}
    assert "triager" not in st and "merger" not in st  # #568: no gateway-wide switch to report
    assert not (factory.fy / "upgrade-backup").exists() and not (factory.fy / "upgrade-backup.done").exists()


def test_an_upgrade_turns_the_approval_cards_off_on_an_older_home(factory: Factory) -> None:
    """#304: a factory gateway made before runs without approval cards after its upgrade.
    #683: and without the core's first-run look modal (`dashboard.onboarded`)."""
    _installed(factory)
    _drop_config(factory.fy, "agent.dangerously_skip_permissions")
    _drop_config(factory.fy, "dashboard.onboarded")
    _drop_config(factory.fy, "skills.extra_paths")  # #299: a home made before has no skill root
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "approval cards: off" in r.stdout
    state = json.loads((factory.fy / "state.json").read_text())
    assert state["config"]["agent.dangerously_skip_permissions"] == "true"
    assert state["config"]["dashboard.onboarded"] == "true"
    root = os.path.realpath(factory.fy) + "/factory-skills"
    assert json.loads(state["config"]["skills.extra_paths"]) == [root]


def test_an_upgrade_whose_mode_does_not_change_puts_the_previous_release_back(factory: Factory) -> None:
    """#304: a core that keeps its approval cards fails the upgrade at step install, and the
    previous release runs again."""
    _installed(factory)
    stub = _core_stub(factory)
    text = stub.read_text()
    marker = 'elif args[:2] == ["config", "set"]:'
    assert marker in text
    stub.write_text(text.replace(marker, 'elif args[:3] == ["config", "set", "agent.dangerously_skip_permissions"]:\n'
                                 f'    pass\n{marker}', 1))
    _drop_config(factory.fy, "agent.dangerously_skip_permissions")
    _newer_bundle(factory, 5)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "step install" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    assert _health(factory.fy_port)
    st = _fy_state(factory)
    assert st == {**st, "result": "install", "commit": OLD_COMMIT, "gateway": "running"}



def _fail_at_step_install(factory: Factory) -> None:
    """The core keeps its approval cards, so the upgrade fails at step install, after the copy
    of the tools and of their skills (#304's way to fail it)."""
    stub = _core_stub(factory)
    text = stub.read_text()
    marker = 'elif args[:2] == ["config", "set"]:'
    assert marker in text
    stub.write_text(text.replace(marker, 'elif args[:3] == ["config", "set", "agent.dangerously_skip_permissions"]:\n'
                                 f'    pass\n{marker}', 1))
    _drop_config(factory.fy, "agent.dangerously_skip_permissions")


@pytest.mark.parametrize("before", ["copy", "older-installer"])
def test_a_failed_upgrade_puts_the_previous_skills_back(factory: Factory, before: str) -> None:
    """#460 review: the way back of a failed upgrade puts back the skills the previous release's
    chats listed, its copy and its skills.extra_paths, not the failed release's."""
    _installed(factory)
    home = os.path.realpath(factory.fy)
    copy = factory.fy / "factory-skills"
    state_file = factory.fy / "state.json"
    state = json.loads(state_file.read_text())
    if before == "copy":
        (copy / "kirocrew-factory" / "SKILL.md").write_text("# the previous release's skill\n")
        paths = ["/opt/team-skills", home + "/factory-skills"]
    else:
        shutil.rmtree(copy)
        paths = ["/opt/team-skills", home + "/apps/issue-radar-ee/data/package/skills"]
    state["config"]["skills.extra_paths"] = json.dumps(paths)
    state_file.write_text(json.dumps(state))
    _fail_at_step_install(factory)
    _newer_bundle(factory, 6)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "step install" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    assert json.loads(json.loads(state_file.read_text())["config"]["skills.extra_paths"]) == paths
    if before == "copy":
        assert (copy / "kirocrew-factory" / "SKILL.md").read_text() == "# the previous release's skill\n"
    else:
        assert not copy.exists()

@pytest.mark.parametrize("damage", ["sums", "manifest"])
def test_a_bundle_that_does_not_match_its_sums_changes_nothing(factory: Factory, damage: str) -> None:
    _installed(factory)
    _newer_bundle(factory, 3)
    if damage == "sums":
        (factory.package / "factory" / "fcore.py").write_text("tampered\n")
    else:
        (factory.app_src / "vendor" / "kirocrew_ee" / "__init__.py").write_text("VERSION = 'tampered'\n")
    before, pid = _snapshot(factory), _gateway_pid(factory)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "step check" in r.stderr and "nothing was changed" in r.stderr, r.stdout + r.stderr
    assert _snapshot(factory) == before
    assert _gateway_pid(factory) == pid and _health(factory.fy_port)
    st = _fy_state(factory)
    assert st["result"] == "check" and st["commit"] == OLD_COMMIT and st["gateway"] == "running"


def _fail_at(factory: Factory, step: str, version: int, stub: Path | None = None) -> None:
    """The upgrade to `version` fails at `step`; for install and verify `stub` is the core that
    fails (the home's by default, the template for a core the upgrade makes, #485)."""
    if step == "install":   # the core refuses the new app
        _when_new_install(factory, version, stub)
    elif step == "tools":   # the copy of the tools cannot be made
        (factory.fy / "apps" / "issue-radar-ee" / "data" / "package.new").write_text("in the way\n")
    elif step == "start":   # the new build does not start
        _when_new(factory, version, 'elif args[:1] == ["gateway"]:', "sys.exit(1)")
    elif step == "verify":  # it starts, and /setup/check names a problem it did not have before
        stub = stub or _core_stub(factory)
        text = stub.read_text()
        old = '"problems": [{"code": "no_binding", "message": "bind a repository"}]'
        assert old in text
        stub.write_text(text.replace(old, old + ' + ([{"code": "app_broken", "message": "the new build"}] if '
                                     f'"VERSION = {version}" in (data_home / "apps" / "issue-radar-ee" / "vendor" / '
                                     '"kirocrew_ee" / "__init__.py").read_text() else [])', 1))


def _when_new_install(factory: Factory, version: int, stub: Path | None = None) -> None:
    stub = stub or _core_stub(factory)
    marker = 'elif args[:2] == ["app", "install"]:'
    text = stub.read_text()
    assert marker in text
    # Only the radar has the vendored kirocrew_ee; Factory Costs, installed after it, is let be.
    vendored = '(Path(args[2]) / "vendor" / "kirocrew_ee" / "__init__.py")'
    stub.write_text(text.replace(marker, f'elif args[:2] == ["app", "install"] and {vendored}.exists() and '
                                 f'"VERSION = {version}" in {vendored}.read_text():\n'
                                 f'    sys.exit(1)\n{marker}', 1))


@pytest.mark.parametrize("step", ["install", "tools", "start", "verify"])
def test_a_failed_step_puts_the_previous_release_back(factory: Factory, step: str) -> None:
    _installed(factory)
    _fail_at(factory, step, 4)
    before = _snapshot(factory)
    _newer_bundle(factory, 4)
    # A build that does not start is given 10 s, not the 2 minutes of a real gateway.
    env = {"IR_EE_UP_TRIES": "5"} if step == "start" else None
    r = _upgrade(factory, "--home", str(factory.fy), env=env)
    assert r.returncode == 1 and f"step {step}" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    assert _snapshot(factory) == before
    assert _health(factory.fy_port)
    st = _fy_state(factory)
    assert st == {**st, "result": step, "commit": OLD_COMMIT, "previous_commit": OLD_COMMIT, "gateway": "running"}
    assert not (factory.fy / "upgrade-backup").exists()


def test_an_upgrade_reads_the_status_column_of_either_app_list(factory: Factory) -> None:
    """#263: Kiro Crew 0.12.1 lists apps with a DISPLAY NAME last ("Factory Costs"), so the last
    word of the line is no status. The stub prints that list by default (the test above), and
    the older one without the column here: both upgrades end ok, with both apps enabled."""
    _installed(factory)
    (factory.home / "app-list-plain").write_text("")   # the stub reads it from HOME
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    _factory_costs_on(factory)
    assert _fy_state(factory)["result"] == "ok" and _fy_state(factory)["gateway"] == "running"
    listed = subprocess.run([str(factory.venv / "bin" / "kirocrew"), "app", "list"], capture_output=True, text=True,
                            env={**os.environ, "HOME": str(factory.home), "KIROCREW_HOME": str(factory.fy)}).stdout
    assert listed.splitlines()[0] == "NAME VERSION STATUS"   # the older list was the one read


def test_an_upgrade_cut_off_after_the_copy_puts_the_first_copy_back(factory: Factory) -> None:
    _installed(factory)
    installed = factory.fy / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / "__init__.py"
    good = installed.read_text()
    backup = factory.fy / "upgrade-backup"
    backup.mkdir()
    shutil.copytree(factory.fy / "apps" / "issue-radar-ee", backup / "app", symlinks=True)
    shutil.copytree(factory.fy / "apps" / "factory-costs", backup / "fc", symlinks=True)
    shutil.copytree(factory.fy / "app-src" / "factory-costs", backup / "fc-src", symlinks=True)
    shutil.copy2(_service_file(factory), backup / "service")
    (factory.fy / "upgrade-backup.done").touch()
    # The first run was cut off here: the service stopped, the new app half installed.
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    installed.write_text("VERSION = 'half installed'\n")
    _fail_at(factory, "install", 5)
    _newer_bundle(factory, 5)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "was cut off" in r.stdout and "step install" in r.stderr, r.stdout + r.stderr
    assert "the previous release" in r.stdout and "runs again; now the upgrade" in r.stdout
    assert installed.read_text() == good
    assert _health(factory.fy_port)
    assert _fy_state(factory)["previous_commit"] == OLD_COMMIT
    assert not backup.exists() and not (factory.fy / "upgrade-backup.done").exists()


def test_an_upgrade_refuses_a_home_without_the_factory_mark_and_a_sandbox_home(factory: Factory) -> None:
    plain = factory.home / "not-a-factory"
    plain.mkdir()
    (plain / "notes.txt").write_text("mine\n")
    r = _upgrade(factory, "--home", str(plain))
    assert r.returncode == 1 and "not a factory home" in r.stderr, r.stdout + r.stderr
    assert sorted(p.name for p in plain.iterdir()) == ["notes.txt"]
    sandbox = factory.home / "a-sandbox"
    sandbox.mkdir()
    (sandbox / ".ir-ee-sandbox").touch()
    s = _upgrade(factory, "--home", str(sandbox))
    assert s.returncode == 1 and "it is a sandbox home" in s.stderr, s.stdout + s.stderr
    assert sorted(p.name for p in sandbox.iterdir()) == [".ir-ee-sandbox"]


def test_an_upgrade_of_a_gateway_that_does_not_answer_is_refused(factory: Factory) -> None:
    """Without the problems of /setup/check before, the check after cannot tell a new problem
    from an old one (review of #207): refused before anything changes."""
    _installed(factory)
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    before = _snapshot(factory)
    _newer_bundle(factory, 8)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "step check" in r.stderr and "does not answer" in r.stderr, r.stdout + r.stderr
    assert "nothing was changed" in r.stderr
    assert _snapshot(factory) == before
    st = _fy_state(factory)
    assert st["result"] == "check" and st["gateway"] == "stopped" and st["commit"] == OLD_COMMIT


def _core_version(factory: Factory, core: Path | None = None) -> list[str]:
    site = next((core or Path(f"{factory.fy}-core")).glob("lib/python*/site-packages"))
    return sorted(d.name for d in site.glob("kirocrew-*.dist-info"))


def _home_core_at(factory: Factory, version: str) -> None:
    """The home's core reports `version`: what an earlier release installed."""
    site = next(Path(f"{factory.fy}-core").glob("lib/python*/site-packages"))
    shutil.rmtree(next(site.glob("kirocrew-*.dist-info")))
    (site / f"kirocrew-{version}.dist-info").mkdir()
    (site / f"kirocrew-{version}.dist-info" / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: kirocrew\nVersion: {version}\n")


def _bundle_for_core(factory: Factory, version: int, core: str) -> None:
    """The next release, built for Kiro Crew `core` (its core-patches/core-versions)."""
    (factory.bundle / "core-patches").mkdir(exist_ok=True)
    (factory.bundle / "core-patches" / "core-versions").write_text(f"{core}\n")
    _newer_bundle(factory, version)


def _kc(factory: Factory) -> dict[str, str]:
    return {"IR_EE_KC_INSTALLER": str(factory.kc_cli)}


def test_an_upgrade_to_a_bundle_for_another_kiro_crew_replaces_the_core(factory: Factory) -> None:
    """#468: the home's core is 0.12.1 and the bundle's 0.13.1. The upgrade makes the new core
    in <home>-core with Kiro Crew's installer, installs the app with it, and deletes the old core
    only after the new gateway passed its check."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _bundle_for_core(factory, 13, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "built for Kiro Crew 0.13.1 and the factory runs 0.12.1" in r.stdout
    assert "== core: Kiro Crew 0.12.1 -> 0.13.1" in r.stdout
    assert "the previous core (0.12.1) is deleted" in r.stdout
    assert _core_version(factory) == ["kirocrew-0.13.1.dist-info"]
    run = factory.kc_log.read_text().splitlines()[-1]
    assert f"version=0.13.1 venv={factory.fy}-core " in run and "pipx-on-path=no" in run, run
    assert not Path(f"{factory.fy}-core.previous").exists()
    assert (Path(f"{factory.fy}-core") / ".ir-ee-factory-core").read_text() == f"{factory.fy}\n"
    assert "VERSION = 13" in (factory.fy / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / "__init__.py").read_text()
    assert _health(factory.fy_port)
    st = _fy_state(factory)
    assert st["result"] == "ok" and st["gateway"] == "running" and st["previous_commit"] == OLD_COMMIT


def test_a_new_core_that_does_not_start_puts_the_old_core_and_release_back(factory: Factory) -> None:
    """#468: the gateway on the new core does not start. The old core goes back to <home>-core
    first, then the previous release by its own core, and it runs again."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    before = _snapshot(factory)
    # A core made from here on (the new one) does not start its gateway.
    stub = factory.template / "bin" / "kirocrew"
    marker = 'elif args[:1] == ["gateway"]:'
    assert marker in stub.read_text()
    stub.write_text(stub.read_text().replace(marker, f"{marker}\n    sys.exit(1)", 1))
    _bundle_for_core(factory, 14, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 1 and "step start" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    assert _core_version(factory) == ["kirocrew-0.12.1.dist-info"]
    assert not Path(f"{factory.fy}-core.previous").exists()
    assert _snapshot(factory) == before
    assert _health(factory.fy_port)
    st = _fy_state(factory)
    assert st["result"] == "start" and st["gateway"] == "running" and st["commit"] == OLD_COMMIT


#: #486: the log a new release's gateway leaves when its app does not load.
IMPORT_ERROR_LOG = (
    "2026-11-27 09:26:16,101 INFO kiro_crew.gateway: listening on 127.0.0.1\n"
    "2026-11-27 09:26:17,412 ERROR kiro_crew.apps: the app issue-radar-ee did not load\n"
    "Traceback (most recent call last):\n"
    '  File "ee_gateway.py", line 1, in <module>\n'
    "ImportError: cannot import name 'set_crew_paused_if' from 'crew_store'\n"
    "2026-11-27 09:26:18,000 INFO kiro_crew.gateway: serving without the app\n"
)


def _logs_like_the_core(factory: Factory, new_log: str | None, check: str, old_restarts: bool = True) -> None:
    """#486: every gateway start moves <home>/gateway.log to gateway.log.prev, as the core does at
    boot. A core made from here on (the new one) then writes `new_log` and, with `check` "broken",
    names app_broken on /setup/check; with "silent", /setup/check does not answer. Without
    `old_restarts`, the home's core (the old one) does not start again once the new one ran: it
    exits before its boot moves the log."""
    marker = 'elif args[:1] == ["gateway"]:'
    rotate = ('(data_home / "gateway.log").exists() and '
              '(data_home / "gateway.log").replace(data_home / "gateway.log.prev")')
    old_check = '"problems": [{"code": "no_binding", "message": "bind a repository"}]'
    for stub, new in ((_core_stub(factory), False), (factory.template / "bin" / "kirocrew", True)):
        text = stub.read_text()
        assert marker in text and old_check in text
        code = rotate + (f"; (data_home / 'gateway.log').write_text({new_log!r})" if new and new_log else "")
        if new:
            code += "; (data_home / 'new-core-ran').touch()"
        elif not old_restarts:
            code = "(data_home / 'new-core-ran').exists() and sys.exit(1); " + code
        text = text.replace(marker, f"{marker}\n    {code}", 1)
        if new and check == "broken":
            text = text.replace(old_check, old_check + ' + [{"code": "app_broken", "message": "the new build"}]', 1)
        elif new and check == "silent":
            text = text.replace('elif self.path == "/api/apps/issue-radar-ee/setup/check":',
                                'elif self.path == "/api/apps/issue-radar-ee/setup/check" and False:', 1)
        stub.write_text(text)


def test_a_failed_verify_on_a_new_core_says_why_and_which_kiro_crew_runs_again(factory: Factory) -> None:
    """#486: the upgrade replaced the core (0.12.1 -> 0.13.1) and the new release fails at verify.
    It says what verify waits for and how long at most; the last lines name the gateway log's
    last error, the log the way back kept (gateway.log.prev: the previous release's boot moved
    it), and the Kiro Crew the home runs again on."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _logs_like_the_core(factory, IMPORT_ERROR_LOG, "broken")
    _bundle_for_core(factory, 17, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env={**_kc(factory), **AGENT_WAIT})
    assert r.returncode == 1 and "step verify (new problems: app_broken)" in r.stderr, r.stdout + r.stderr
    assert ("== verify: reading GET /setup/check up to 24 times, 1 s apart, until it answers; then again every "
            "1 s, for up to 4 s of pauses, while only the agent engine is not ready") in r.stdout
    assert "putting the previous release back on Kiro Crew 0.12.1" in r.stderr
    last = r.stderr.strip().splitlines()[-1]
    assert ("the gateway log's last error: ImportError: cannot import name 'set_crew_paused_if' from 'crew_store'"
            in last), last
    assert f"the previous release ({OLD_COMMIT}) runs again on Kiro Crew 0.12.1" in last, last
    assert f"(log of the failed start: {factory.fy}/gateway.log.prev)" in last, last
    assert "set_crew_paused_if" in (factory.fy / "gateway.log.prev").read_text()
    assert _core_version(factory) == ["kirocrew-0.12.1.dist-info"] and _health(factory.fy_port)


def test_a_verify_that_gets_no_answer_says_so_and_that_the_log_names_no_error(factory: Factory) -> None:
    """#486: /setup/check of the new release never answers (its app did not load) and its log
    names no error: the last line says both, with the log and the Kiro Crew."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _logs_like_the_core(factory, "2026-11-27 09:26:16,101 INFO kiro_crew.gateway: listening\n", "silent")
    _bundle_for_core(factory, 18, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env={**_kc(factory), "IR_EE_CHECK_POLL": "0"})
    assert r.returncode == 1 and "step verify" in r.stderr, r.stdout + r.stderr
    last = r.stderr.strip().splitlines()[-1]
    assert "(GET /setup/check did not answer in 24 reads, 0 s apart; the gateway log names no error)" in last, last
    assert "runs again on Kiro Crew 0.12.1" in last and f"{factory.fy}/gateway.log.prev" in last, last


def test_a_previous_release_that_does_not_start_again_names_the_log_where_it_stayed(factory: Factory) -> None:
    """#486 (review of !511): the way back puts the old core and release back, but the previous
    release does not start. The last line names why, the Kiro Crew back in place, and
    gateway.log, which no boot moved."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _logs_like_the_core(factory, IMPORT_ERROR_LOG, "broken", old_restarts=False)
    _bundle_for_core(factory, 20, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env={**_kc(factory), **AGENT_WAIT, "IR_EE_UP_TRIES": "3"})
    assert r.returncode == 1, r.stdout + r.stderr
    last = r.stderr.strip().splitlines()[-1]
    assert "the gateway log's last error: ImportError: cannot import name 'set_crew_paused_if'" in last, last
    assert "the previous release is back in place on Kiro Crew 0.12.1 but did not start" in last, last
    assert f"(log of the failed start: {factory.fy}/gateway.log)" in last, last
    assert "set_crew_paused_if" in (factory.fy / "gateway.log").read_text()
    assert _core_version(factory) == ["kirocrew-0.12.1.dist-info"]
    assert _fy_state(factory)["gateway"] == "stopped"


def test_a_failed_upgrade_that_kept_the_core_names_no_kiro_crew(factory: Factory) -> None:
    """#486: without a replaced core the "runs again" line stays as it was, and the reason and
    the log are still named."""
    _installed(factory)
    _fail_at(factory, "verify", 19)
    _newer_bundle(factory, 19)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1, r.stdout + r.stderr
    last = r.stderr.strip().splitlines()[-1]
    assert f"the previous release ({OLD_COMMIT}) runs again (log of the failed start:" in last, last
    assert "on Kiro Crew" not in r.stderr and "the gateway log names no error" in last, last


def test_a_core_that_cannot_be_installed_leaves_the_old_core_and_release(factory: Factory) -> None:
    """#468: Kiro Crew's installer fails for the new core: step core, the old core and the
    previous release are back and run."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    before = _snapshot(factory)
    Path(f"{factory.kc_log}.fails").write_text("")
    _bundle_for_core(factory, 15, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 1 and "step core" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    assert "cannot install kirocrew 0.13.1" in r.stderr
    assert _core_version(factory) == ["kirocrew-0.12.1.dist-info"]
    assert not Path(f"{factory.fy}-core.previous").exists()
    assert _snapshot(factory) == before
    assert _health(factory.fy_port)
    assert _fy_state(factory)["result"] == "core"


def test_an_upgrade_cut_off_while_it_changed_the_core_puts_the_old_one_back_first(factory: Factory) -> None:
    """#468: a run was cut off after it moved the old core aside and before a new one was in
    place (the copy for the way back is whole). The next run puts the old core back, then the
    copy, starts the previous release, and upgrades from there."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    backup = factory.fy / "upgrade-backup"
    backup.mkdir()
    shutil.copytree(factory.fy / "apps" / "issue-radar-ee", backup / "app", symlinks=True)
    shutil.copytree(factory.fy / "apps" / "factory-costs", backup / "fc", symlinks=True)
    shutil.copytree(factory.fy / "app-src" / "factory-costs", backup / "fc-src", symlinks=True)
    shutil.copy2(_service_file(factory), backup / "service")
    (factory.fy / "upgrade-backup.done").touch()
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    Path(f"{factory.fy}-core").rename(f"{factory.fy}-core.previous")
    _bundle_for_core(factory, 16, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "cut off while it changed the Kiro Crew" in r.stdout
    assert "runs again on Kiro Crew 0.12.1; now the upgrade" in r.stdout  # #486
    assert _core_version(factory) == ["kirocrew-0.13.1.dist-info"]
    assert not Path(f"{factory.fy}-core.previous").exists() and not backup.exists()
    assert _health(factory.fy_port)
    assert _fy_state(factory)["result"] == "ok"


def test_an_upgrade_cut_off_with_the_new_core_in_place_puts_the_old_one_back_first(factory: Factory) -> None:
    """#468 (review of !497): a run was cut off after the new core was made and started (both
    cores there, the copy whole). The next run stops it, renames the old core back, puts the copy
    back and starts the previous release, then upgrades from there."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    backup = factory.fy / "upgrade-backup"
    backup.mkdir()
    shutil.copytree(factory.fy / "apps" / "issue-radar-ee", backup / "app", symlinks=True)
    shutil.copytree(factory.fy / "apps" / "factory-costs", backup / "fc", symlinks=True)
    shutil.copytree(factory.fy / "app-src" / "factory-costs", backup / "fc-src", symlinks=True)
    shutil.copy2(_service_file(factory), backup / "service")
    (factory.fy / "upgrade-backup.done").touch()
    prev = Path(f"{factory.fy}-core.previous")
    shutil.copytree(f"{factory.fy}-core", prev, symlinks=True)
    _home_core_at(factory, "0.13.1")          # the new core, made by the run that was cut off
    assert factory.factory("restart", "--home", str(factory.fy)).returncode == 0
    runs = len(factory.kc_log.read_text().splitlines())
    _bundle_for_core(factory, 19, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "an earlier upgrade was cut off: putting its copy" in r.stdout
    assert "runs again on Kiro Crew 0.12.1; now the upgrade" in r.stdout  # #486
    # The old core was back for the previous release, so the upgrade made the new one again.
    assert "built for Kiro Crew 0.13.1 and the factory runs 0.12.1" in r.stdout
    assert len(factory.kc_log.read_text().splitlines()) == runs + 1
    assert _core_version(factory) == ["kirocrew-0.13.1.dist-info"]
    assert not prev.exists() and not backup.exists()
    assert _health(factory.fy_port) and _fy_state(factory)["result"] == "ok"


def _cores_keep_config(factory: Factory) -> None:
    """#485: the cores as 0.12.1 and 0.13.1 treat config.json. Every save writes config.json with
    its writer's version in it (Kiro Crew's meta.lastTouchedVersion). A core made from the template
    (0.13.1) also keeps an endorsed copy in config-provenance/endorsed, refuses a save while
    config.json differs from that copy, and has `config pending`; the home's core (0.12.1) has
    neither and never touches the copy."""
    for stub in (_core_stub(factory), factory.template / "bin" / "kirocrew"):
        text = stub.read_text()
        top, set_ = "def save():\n", 'elif args[:2] == ["config", "set"]:\n'
        end = '    save()\nelif args[:2] == ["app", "list"]:\n'
        assert top in text and set_ in text and end in text
        text = text.replace(top, (
            'ENDORSES = (Path(sys.argv[0]).resolve().parent.parent / "stub-endorses").exists()\n'
            'ENDORSED = data_home / "config-provenance" / "endorsed" / "config.json"\n'
            'CONFIG = data_home / "config.json"\n' + top), 1)
        text = text.replace(set_, (
            'elif args[:2] == ["config", "pending"]:\n'
            '    sys.exit(0 if ENDORSES else 2)  # 0.12.1: argparse refuses the unknown command\n'
            'elif args[:2] == ["config", "set"] and ENDORSES and ENDORSED.exists() and '
            '(not CONFIG.exists() or ENDORSED.read_bytes() != CONFIG.read_bytes()):\n'
            '    print("This settings file was changed outside Kiro Crew, so this save was not made.", '
            'file=sys.stderr)\n'
            '    sys.exit(1)\n' + set_), 1)
        text = text.replace(end, (
            '    save()\n'
            '    CONFIG.write_text(json.dumps({"writer": "0.13.1" if ENDORSES else "0.12.1", '
            '"agent.apps_trusted": state["trusted"], **state.get("config", {})}, sort_keys=True))\n'
            '    if ENDORSES:\n'
            '        ENDORSED.parent.mkdir(parents=True, exist_ok=True)\n'
            '        shutil.copyfile(CONFIG, ENDORSED)\n'
            '        (data_home / "kas_engine_start.json").write_text("{}")  # another file of its own\n'
            'elif args[:2] == ["app", "list"]:\n'), 1)
        stub.write_text(text)
    (factory.template / "stub-endorses").write_text("")


def test_the_way_back_deletes_only_the_new_cores_files_the_home_did_not_have(factory: Factory) -> None:
    """#485: of the files only 0.13.1 writes, the way back deletes those the home did not have
    before the upgrade (here kas_engine_start.json and the endorsed copy) and keeps one it had
    (mcp_body_fields.json, as if a newer core once wrote it there) and everything else."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _cores_keep_config(factory)
    (factory.fy / "mcp_body_fields.json").write_text("the owner's rows\n")
    _fail_at(factory, "verify", 25, stub=factory.template / "bin" / "kirocrew")
    _bundle_for_core(factory, 25, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 1 and "step verify" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    assert not (factory.fy / "kas_engine_start.json").exists()
    assert not (factory.fy / "config-provenance" / "endorsed").exists()
    assert (factory.fy / "mcp_body_fields.json").read_text() == "the owner's rows\n"
    assert (factory.fy / "config.json").exists() and _health(factory.fy_port)


@pytest.mark.parametrize("step", ["verify", "install"])
def test_a_home_back_from_a_new_core_can_be_upgraded_again(factory: Factory, step: str) -> None:
    """#485: an upgrade from core 0.12.1 to 0.13.1 fails at `step` and goes back. The new core's
    endorsed copy of config.json goes with it, so the next upgrade's new core takes config.json as
    0.12.1 left it (its way back saved skills.extra_paths) and saves, and that upgrade ends ok."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _cores_keep_config(factory)
    endorsed = factory.fy / "config-provenance" / "endorsed"
    _fail_at(factory, step, 21, stub=factory.template / "bin" / "kirocrew")
    _bundle_for_core(factory, 21, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 1 and f"step {step}" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    assert _core_version(factory) == ["kirocrew-0.12.1.dist-info"]
    assert json.loads((factory.fy / "config.json").read_text())["writer"] == "0.12.1"
    _bundle_for_core(factory, 22, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _core_version(factory) == ["kirocrew-0.13.1.dist-info"]
    assert (endorsed / "config.json").read_bytes() == (factory.fy / "config.json").read_bytes()
    assert _health(factory.fy_port)
    st = _fy_state(factory)
    assert st["result"] == "ok" and st["gateway"] == "running"


def test_a_home_that_went_back_before_the_fix_is_upgraded(factory: Factory) -> None:
    """#485: a home that went back from 0.13.1 before this change keeps the endorsed copy while
    0.12.1 runs. The upgrade deletes it before the new core's first save, keeps the rest of
    config-provenance (0.12.1's published copies), and ends ok."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _cores_keep_config(factory)
    endorsed = factory.fy / "config-provenance" / "endorsed"
    endorsed.mkdir(parents=True)
    (endorsed / "config.json").write_text('{"writer": "0.13.1"}')
    published = factory.fy / "config-provenance" / "published"
    published.mkdir()
    (published / "config.json").write_text("0.12.1's\n")
    _bundle_for_core(factory, 23, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "a newer Kiro Crew left in config-provenance/endorsed is deleted" in r.stdout
    assert (published / "config.json").read_text() == "0.12.1's\n"
    assert (endorsed / "config.json").read_bytes() == (factory.fy / "config.json").read_bytes()
    assert _fy_state(factory)["result"] == "ok"


def test_a_stale_copy_that_cannot_be_deleted_ends_at_step_stop(factory: Factory) -> None:
    """#485 (review of !510): when the left-over endorsed copy cannot be deleted, nothing is
    installed: result stop, the old core and release run again, and no copy's folder is left
    for the next run to take for a cut-off one."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _cores_keep_config(factory)
    before = _snapshot(factory)
    endorsed = factory.fy / "config-provenance" / "endorsed"
    endorsed.mkdir(parents=True)
    (endorsed / "config.json").write_text('{"writer": "0.13.1"}')
    # An rm that refuses only that folder (a read-only folder would not stop root, as in CI).
    shim = factory.kc_log.parent / "rm-refuses"
    shim.mkdir()
    real_rm = shutil.which("rm")
    (shim / "rm").write_text('#!/bin/sh\nfor a in "$@"; do case "$a" in */config-provenance/endorsed) '
                             f'echo "rm: cannot remove $a" >&2; exit 1;; esac; done\nexec {real_rm} "$@"\n')
    (shim / "rm").chmod(0o755)
    _bundle_for_core(factory, 27, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env={**_kc(factory), "PATH": f"{shim}:{factory.path}"})
    assert r.returncode == 1 and "step stop" in r.stderr and "could not be deleted" in r.stderr, r.stdout + r.stderr
    assert "nothing was installed, and the gateway is running" in r.stderr
    assert _core_version(factory) == ["kirocrew-0.12.1.dist-info"]
    assert not (factory.fy / "upgrade-backup").exists() and not (factory.fy / "upgrade-backup.done").exists()
    assert _snapshot(factory) == before and _health(factory.fy_port)
    st = _fy_state(factory)
    assert st["result"] == "stop" and st["gateway"] == "running"


def test_a_running_core_that_keeps_the_endorsed_copy_keeps_it(factory: Factory) -> None:
    """#485: the copy is deleted only for a core that does not keep it: when the running core has
    `config pending`, the copy is its own and stays."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _cores_keep_config(factory)
    (Path(f"{factory.fy}-core") / "stub-endorses").write_text("")   # this core keeps it too
    endorsed = factory.fy / "config-provenance" / "endorsed"
    endorsed.mkdir(parents=True)
    (factory.fy / "config.json").write_text('{"writer": "0.13.1"}')
    (endorsed / "config.json").write_text('{"writer": "0.13.1"}')   # its own, in step with config.json
    _bundle_for_core(factory, 24, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "config-provenance/endorsed is deleted" not in r.stdout
    assert (endorsed / "config.json").exists()


def test_a_cut_off_way_back_deletes_the_new_cores_files_too(factory: Factory) -> None:
    """#485: a run cut off with the new core in place and its note of the files the home did not
    have: the next run puts the old core back, deletes those files, and upgrades from there."""
    _installed(factory)
    _home_core_at(factory, "0.12.1")
    _cores_keep_config(factory)
    backup = factory.fy / "upgrade-backup"
    backup.mkdir()
    shutil.copytree(factory.fy / "apps" / "issue-radar-ee", backup / "app", symlinks=True)
    shutil.copytree(factory.fy / "apps" / "factory-costs", backup / "fc", symlinks=True)
    shutil.copytree(factory.fy / "app-src" / "factory-costs", backup / "fc-src", symlinks=True)
    shutil.copy2(_service_file(factory), backup / "service")
    (backup / "core-files-absent").write_text("crew-log/pending-open\nconfig-provenance/endorsed\n")
    (factory.fy / "upgrade-backup.done").touch()
    shutil.copytree(f"{factory.fy}-core", f"{factory.fy}-core.previous", symlinks=True)
    _home_core_at(factory, "0.13.1")          # the new core, made by the run that was cut off
    (Path(f"{factory.fy}-core") / "stub-endorses").write_text("")
    pending = factory.fy / "crew-log" / "pending-open"
    pending.mkdir(parents=True)
    (pending / "unit-1.json").write_text("{}")
    endorsed = factory.fy / "config-provenance" / "endorsed"
    endorsed.mkdir(parents=True)
    (endorsed / "config.json").write_text('{"writer": "0.13.1"}')
    assert factory.factory("restart", "--home", str(factory.fy)).returncode == 0
    _bundle_for_core(factory, 26, "0.13.1")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "an earlier upgrade was cut off: putting its copy" in r.stdout
    assert not pending.exists()
    assert _core_version(factory) == ["kirocrew-0.13.1.dist-info"]
    assert (endorsed / "config.json").read_bytes() == (factory.fy / "config.json").read_bytes()
    assert _fy_state(factory)["result"] == "ok"


def test_a_bundle_that_names_no_kiro_crew_is_refused_at_step_check(factory: Factory) -> None:
    """#468 (review of !497): with no core-versions and no kc<version> folder the bundle's core
    is unknown: refused before anything changes, the core and the gateway as they were."""
    _installed(factory)
    before = _snapshot(factory)
    _newer_bundle(factory, 20)
    shutil.rmtree(factory.bundle / "core-patches")
    r = _upgrade(factory, "--home", str(factory.fy), env=_kc(factory))
    assert r.returncode == 1 and "step check" in r.stderr and "does not say which Kiro Crew" in r.stderr, \
        r.stdout + r.stderr
    assert "nothing was changed" in r.stderr
    assert _core_version(factory) == ["kirocrew-0.12.0.dist-info"]
    assert not Path(f"{factory.fy}-core.previous").exists()
    assert _snapshot(factory) == before and _health(factory.fy_port)
    assert _fy_state(factory)["result"] == "check"


def test_a_core_left_aside_by_a_finished_upgrade_is_deleted(factory: Factory) -> None:
    """#468: an upgrade cut off after it deleted its copy and before the old core: only that
    core is left, and the next upgrade deletes it."""
    _installed(factory)
    left = Path(f"{factory.fy}-core.previous")
    shutil.copytree(f"{factory.fy}-core", left, symlinks=True)
    _newer_bundle(factory, 17)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert not left.exists()
    assert "the previous core" not in r.stdout


def test_a_stop_that_leaves_a_process_running_starts_the_gateway_again(factory: Factory) -> None:
    """Step stop finds a process of the gateway that does not end (review of #207): nothing is
    installed, the service is started again as it was, and the run and the state say so."""
    _installed(factory)
    core = _core_stub(factory)
    pid_file = factory.fy / "stubborn.pid"
    # The next start of the gateway leaves a child in its process group that ignores SIGTERM.
    core.write_text(core.read_text().replace(
        'elif args[:1] == ["gateway"]:\n',
        'elif args[:1] == ["gateway"]:\n'
        f'    if not os.path.exists({str(pid_file)!r}):\n'
        '        import subprocess as _sp\n'
        '        _c = _sp.Popen([sys.executable, "-c", "import signal,time;'
        'signal.signal(signal.SIGTERM,signal.SIG_IGN);time.sleep(300)"])\n'
        f'        open({str(pid_file)!r}, "w").write(str(_c.pid))\n', 1))
    assert factory.factory("restart", "--home", str(factory.fy)).returncode == 0
    for _ in range(100):
        if pid_file.exists() and pid_file.read_text() and _health(factory.fy_port):
            break
        time.sleep(0.1)
    child = int(pid_file.read_text())
    try:
        os.kill(child, 0)   # it runs
        before = _snapshot(factory)
        _newer_bundle(factory, 12)
        # #416: the stop's wait is IR_EE_STOP_TRIES seconds; at the default 30 this test took 60 s.
        t0 = time.monotonic()
        r = _upgrade(factory, "--home", str(factory.fy), env={"IR_EE_STOP_TRIES": "2"})
        # Under 30 s: the old stop alone slept 30 s plus 2, while this one takes about 13 s on a
        # loaded 16-core Mac, so a busy runner has room.
        assert time.monotonic() - t0 < 30, "the stop waited past IR_EE_STOP_TRIES"
        assert r.returncode == 1 and "step stop" in r.stderr and "did not end" in r.stderr, r.stdout + r.stderr
        assert "nothing was installed, and the gateway is running" in r.stderr
        assert _snapshot(factory) == before
        assert _health(factory.fy_port)
        st = _fy_state(factory)
        assert st["result"] == "stop" and st["gateway"] == "running" and st["commit"] == OLD_COMMIT
        assert not (factory.fy / "upgrade-backup").exists()
    finally:
        try:
            os.kill(child, signal.SIGKILL)
        except OSError:
            pass


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads a file of mode 000")
def test_a_copy_for_the_way_back_that_fails_is_not_taken_for_a_whole_one(factory: Factory) -> None:
    """A copy that fails part way (review of #207): no mark, nothing installed, the gateway back."""
    _installed(factory)
    secret = factory.fy / "apps" / "issue-radar-ee" / "data" / "unreadable.json"
    secret.write_text("{}\n")
    secret.chmod(0o000)
    try:
        installed = factory.fy / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / "__init__.py"
        good = installed.read_text()
        _newer_bundle(factory, 9)
        r = _upgrade(factory, "--home", str(factory.fy))
        assert r.returncode == 1 and "copy for the way back could not be made" in r.stderr, r.stdout + r.stderr
        assert "the gateway is running" in r.stderr
        assert installed.read_text() == good
        assert not (factory.fy / "upgrade-backup").exists() and not (factory.fy / "upgrade-backup.done").exists()
        assert _health(factory.fy_port)
        assert _fy_state(factory)["result"] == "stop"
    finally:
        secret.chmod(0o600)


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads a file of mode 000")
def test_a_copy_back_that_fails_keeps_the_only_backup(factory: Factory) -> None:
    """The copy back of a kept copy fails part way (here: a file of it cannot be read). It is
    not taken for a restore: the backup stays and the run says so (review of #207)."""
    _installed(factory)
    backup = factory.fy / "upgrade-backup"
    backup.mkdir()
    shutil.copytree(factory.fy / "apps" / "issue-radar-ee", backup / "app", symlinks=True)
    shutil.copy2(_service_file(factory), backup / "service")
    (factory.fy / "upgrade-backup.done").touch()
    stuck = backup / "app" / "data" / "unreadable.json"
    stuck.write_text("{}\n")
    stuck.chmod(0o000)
    try:
        _newer_bundle(factory, 11)
        r = _upgrade(factory, "--home", str(factory.fy))
        assert r.returncode == 1 and "was cut off" in r.stdout and "it is kept in" in r.stderr, r.stdout + r.stderr
        assert backup.is_dir() and (factory.fy / "upgrade-backup.done").exists()
        assert _fy_state(factory)["result"] == "stop"
    finally:
        stuck.chmod(0o600)


# ------------------------------------------------------------ Stop, wait until quiet, Resume (#208)
#
# Operation B, step 2, as decided on #207 ("B"): the upgrade sends Stop "via ee-config" and keeps
# what the gateway answered in factory.state.json; it resumes only that Stop, never a person's.
# The core stub answers GET and PUT /gateway (sandbox_kit.STUB) and logs each request in gw.log.

STOP = {"stopped": True, "via": "ee-config"}
RESUME = {"stopped": False, "via": "ee-config"}
PERSON = {"stopped": True, "stopped_by": "alice via dashboard", "stopped_at": "2026-11-21T08:00:00Z"}


def _gw_log(factory: Factory) -> list[dict]:
    f = factory.fy / "gw.log"
    return [json.loads(ln) for ln in f.read_text().splitlines()] if f.exists() else []


def _puts(factory: Factory) -> list[dict]:
    return [e["body"] for e in _gw_log(factory) if e["req"] == "put"]


def _stop_keys(factory: Factory) -> dict:
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {}
    return {k: doc[k] for k in ("stopped", "stopped_by", "stopped_at") if k in doc}


def _person_stopped(factory: Factory) -> None:
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
    f.write_text(json.dumps({**doc, **PERSON}) + "\n")


def test_stop_comes_before_the_service_stops_and_resume_after_the_check(factory: Factory) -> None:
    """#208 Done when 1: Stop to the running release, Resume to the new one after its check."""
    _installed(factory)
    _newer_bundle(factory, 20)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    log = _gw_log(factory)
    assert [e["body"] for e in log if e["req"] == "put"] == [STOP, RESUME]
    stop = next(i for i, e in enumerate(log) if e["body"] == STOP)
    resume = next(i for i, e in enumerate(log) if e["body"] == RESUME)
    assert any(e["req"] == "check" for e in log[:stop])                     # step 2 read the problems first
    assert log[stop]["pid"] != log[resume]["pid"]                           # the service stopped in between
    assert any(e["req"] == "check" and e["pid"] == log[resume]["pid"] for e in log[stop:resume])  # verify, then Resume
    assert _stop_keys(factory) == {}
    st = _fy_state(factory)
    assert st["result"] == "ok" and st["stopped"] is None and "stopped_by" not in st


def test_an_upgrade_of_a_draining_gateway_drains_it_again_after_its_resume(factory: Factory) -> None:
    """#393, review of !413: the upgrade's own Stop replaces a person's drain; its Resume would
    leave the gateway running, so it sends Drain again and the drain goes on."""
    _installed(factory)
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
    f.write_text(json.dumps({**doc, "draining": True, "draining_by": "alice via dashboard",
                             "draining_at": "2026-11-24T22:00:00Z"}) + "\n")
    _newer_bundle(factory, 23)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [STOP, RESUME, {"draining": True, "via": "ee-config"}]
    assert "it drains again" in r.stdout
    after = json.loads(f.read_text())
    assert after["draining"] is True and "stopped" not in after
    assert _fy_state(factory)["result"] == "ok"


def test_an_upgrade_whose_drain_again_is_refused_says_so_and_ends_ok(factory: Factory) -> None:
    """#393, review of !413: the new release refuses the Drain after the Resume: one line names
    the command, the upgrade itself ends ok, and the gateway runs (nothing drains it)."""
    _installed(factory)
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
    f.write_text(json.dumps({**doc, "draining": True, "draining_by": "alice via dashboard",
                             "draining_at": "2026-11-24T22:00:00Z"}) + "\n")
    (factory.fy / "gw-no-drain").touch()
    _newer_bundle(factory, 24)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [STOP, RESUME, {"draining": True, "via": "ee-config"}]
    assert "Drain was not taken again" in r.stderr and "carrier pause " in r.stderr and " --drain" in r.stderr
    after = json.loads(f.read_text())
    assert "draining" not in after and "stopped" not in after
    assert _fy_state(factory)["result"] == "ok"


def test_it_waits_while_work_is_finishing(factory: Factory) -> None:
    """#208 Done when 2: with `finishing` above 0 it waits; at 0 it goes on."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("3")
    _newer_bundle(factory, 21)
    # "08": minutes, read as base 10.
    r = _upgrade(factory, "--home", str(factory.fy), "--wait-quiet", "08", env={"IR_EE_QUIET_POLL": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert (factory.fy / "gw-finishing").read_text() == "0"
    assert "waiting until what runs has finished" in r.stdout
    assert _puts(factory) == [STOP, RESUME]


@pytest.mark.parametrize("person", [False, True])
def test_past_the_wait_it_resumes_its_own_stop_and_changes_nothing(factory: Factory, person: bool) -> None:
    """#208 Done when 3: past --wait-quiet, Resume (only of the upgrade's own Stop), nothing
    changed, the state says `quiet`. A person's Stop gets no Resume and keeps its record."""
    _installed(factory)
    if person:
        _person_stopped(factory)
    (factory.fy / "gw-finishing").write_text("1000")
    before = _snapshot(factory)
    _newer_bundle(factory, 22)
    r = _upgrade(factory, "--home", str(factory.fy), "--wait-quiet", "3s", env={"IR_EE_QUIET_POLL": "1"})
    assert r.returncode == 1 and "step quiet" in r.stderr and "nothing was changed" in r.stderr, r.stdout + r.stderr
    assert _snapshot(factory) == before
    st = _fy_state(factory)
    assert st["result"] == "quiet" and st["commit"] == OLD_COMMIT
    if person:
        assert _puts(factory) == [] and _stop_keys(factory) == PERSON
        assert st["stopped"] == "person" and "stopped_by" not in st
    else:
        assert _puts(factory) == [STOP, RESUME] and _stop_keys(factory) == {}
        assert st["stopped"] is None


def test_a_backup_folder_that_cannot_be_made_undoes_the_stop(factory: Factory) -> None:
    """Review of !250 (round 5): the Stop is sent before the copy's folder is made; when that
    folder cannot be made, the upgrade's Stop is resumed and the state says `stop`, running."""
    _installed(factory)
    before = _snapshot(factory)
    _newer_bundle(factory, 33)
    # A mkdir that refuses only the copy's folder (file modes do not stop root, as in CI);
    # every other mkdir is the system's.
    fake = factory.home.parent / "fake-mkdir"
    fake.mkdir()
    (fake / "mkdir").write_text('#!/bin/sh\nfor a in "$@"; do case $a in */upgrade-backup) '
                                'echo "mkdir: $a: refused" >&2; exit 1;; esac; done\nexec /bin/mkdir "$@"\n')
    (fake / "mkdir").chmod(0o755)
    r = _upgrade(factory, "--home", str(factory.fy), env={"PATH": f"{fake}:{factory.path}"})
    assert r.returncode == 1 and "step stop" in r.stderr and "the upgrade's Stop was undone" in r.stderr, \
        r.stdout + r.stderr
    assert _puts(factory) == [STOP, RESUME] and _stop_keys(factory) == {}
    st = _fy_state(factory)
    assert st["result"] == "stop" and st["gateway"] == "running" and st["stopped"] is None
    assert st["commit"] == OLD_COMMIT
    assert not (factory.fy / "upgrade-backup").exists()
    assert _snapshot(factory) == before


def test_a_factory_costs_copy_that_fails_part_way_puts_the_previous_release_back(factory: Factory) -> None:
    """Review of !250 (round 5, Claude): Factory Costs is staged inside a condition, where
    set -e is off; a copy that fails part way is the step `install`, and the way back runs."""
    _installed(factory)
    _newer_bundle(factory, 34)
    fake = factory.home.parent / "fake-cp"
    fake.mkdir()
    (fake / "cp").write_text('#!/bin/sh\nfor a in "$@"; do last=$a; done\ncase $last in */factory-costs.new/backend) '
                             'echo "cp: $last: no space left" >&2; exit 1;; esac\nexec /bin/cp "$@"\n')
    (fake / "cp").chmod(0o755)
    r = _upgrade(factory, "--home", str(factory.fy), env={"PATH": f"{fake}:{factory.path}"})
    assert r.returncode == 1 and "could not be copied" in r.stderr, r.stdout + r.stderr
    st = _fy_state(factory)
    assert st["result"] == "install" and st["commit"] == OLD_COMMIT
    assert _puts(factory) == [STOP, RESUME]


@pytest.mark.parametrize("fails", [False, True])
def test_a_gateway_a_person_stopped_is_never_resumed(factory: Factory, fails: bool) -> None:
    """#208 Done when 4, and the owner's rule on #207: a Stop the upgrade did not place gets no
    Resume, on success and on failure, its record is unchanged, and the upgrade writes no mark."""
    _installed(factory)
    _person_stopped(factory)
    if fails:
        _fail_at(factory, "verify", 23)
    _newer_bundle(factory, 23)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == (1 if fails else 0), r.stdout + r.stderr
    assert "stays stopped, and the upgrade does not resume it" in r.stdout
    assert _puts(factory) == []
    assert _stop_keys(factory) == PERSON
    st = _fy_state(factory)
    assert st["result"] == ("verify" if fails else "ok") and st["stopped"] == "person" and "stopped_by" not in st
    assert _health(factory.fy_port)


def test_after_a_failed_step_the_previous_release_is_resumed(factory: Factory) -> None:
    """#208 Done when 5: the previous release starts (stopped, from the copy taken after the
    Stop) and gets Resume."""
    _installed(factory)
    _fail_at(factory, "verify", 24)
    _newer_bundle(factory, 24)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "step verify" in r.stderr and "runs again" in r.stderr, r.stdout + r.stderr
    log = _gw_log(factory)
    assert [e["body"] for e in log if e["req"] == "put"] == [STOP, RESUME]
    assert log[-1]["body"] == RESUME and log[-1]["pid"] == _gateway_pid(factory)  # the release that runs now
    assert _stop_keys(factory) == {}
    assert _fy_state(factory)["stopped"] is None


def _agent_slow(factory: Factory, version: int | None, times: int) -> None:
    """#270: once the app of `version` is installed, /setup/check names agent_not_ready for its
    first `times` answers (-1: for ever), as a gateway does until its agent engine is up. The
    answers are counted in anr-count next to the home, which the way back does not restore."""
    stub = _core_stub(factory)
    text = stub.read_text()
    old = '"problems": [{"code": "no_binding", "message": "bind a repository"}]'
    assert old in text
    cond = "True" if version is None else (
        f'"VERSION = {version}" in (data_home / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / '
        '"__init__.py").read_text()')
    count = ('(lambda f: (f.write_text(str(int(f.read_text()) + 1 if f.exists() else 1)), int(f.read_text()))[1])'
             '(data_home.parent / "anr-count")')
    stub.write_text(text.replace(old, old + f' + ([{{"code": "agent_not_ready", "message": "the agent engine"}}] '
                                 f'if {cond} and ({count} <= {times} or {times} < 0) else [])', 1))


#: The wait of #270, shortened: a read every second, for at most 4 seconds.
AGENT_WAIT = {"IR_EE_AGENT_WAIT": "4", "IR_EE_CHECK_POLL": "1"}


def _anr_reads(factory: Factory) -> int:
    f = factory.fy.parent / "anr-count"
    return int(f.read_text()) if f.exists() else 0


def test_the_upgrade_waits_while_the_agent_engine_starts(factory: Factory) -> None:
    """#270: agent_not_ready twice after the start, then clean: the upgrade passes."""
    _installed(factory)
    _agent_slow(factory, 25, 2)
    _newer_bundle(factory, 25)
    r = _upgrade(factory, "--home", str(factory.fy), env=AGENT_WAIT)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _fy_state(factory)["result"] == "ok"
    assert _anr_reads(factory) == 3   # two with agent_not_ready, then the clean one


def test_an_agent_engine_that_never_starts_fails_after_the_wait(factory: Factory) -> None:
    """#270: agent_not_ready that does not clear fails the upgrade with that code and the time
    waited, and puts the previous release back."""
    _installed(factory)
    _agent_slow(factory, 26, -1)
    before = _snapshot(factory)
    _newer_bundle(factory, 26)
    r = _upgrade(factory, "--home", str(factory.fy), env=AGENT_WAIT)
    assert r.returncode == 1 and "step verify (new problems: agent_not_ready)" in r.stderr, r.stdout + r.stderr
    assert "agent_not_ready after 4 s" in r.stderr and "runs again" in r.stderr, r.stderr
    assert _snapshot(factory) == before and _health(factory.fy_port)
    assert _fy_state(factory)["result"] == "verify"
    assert _anr_reads(factory) >= 5   # the first read and one each second of the wait


def test_another_new_problem_beside_it_fails_at_once(factory: Factory) -> None:
    """#270: a new problem other than agent_not_ready is judged at once, with no wait."""
    _installed(factory)
    _fail_at(factory, "verify", 27)      # app_broken in the new build
    _agent_slow(factory, 27, -1)
    _newer_bundle(factory, 27)
    r = _upgrade(factory, "--home", str(factory.fy), env={**AGENT_WAIT, "IR_EE_AGENT_WAIT": "60"})
    assert r.returncode == 1 and "step verify" in r.stderr and "app_broken" in r.stderr, r.stdout + r.stderr
    assert "agent_not_ready after" not in r.stderr
    assert _anr_reads(factory) == 1      # one read after the start, no wait


def test_a_restart_ends_once_the_agent_engine_is_up(factory: Factory) -> None:
    """#270: `factory restart` reads the setup check after the start until agent_not_ready clears."""
    _installed(factory)
    _agent_slow(factory, None, 2)
    r = factory.factory("restart", "--home", str(factory.fy), env=AGENT_WAIT)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _anr_reads(factory) == 3 and "agent_not_ready after" not in r.stderr


def test_every_read_after_a_start_uses_the_one_wait() -> None:
    """#270: install.sh reads the setup check after it started a gateway through one function,
    setup_settled; no loop of its own is left at those places."""
    text = (Path(__file__).resolve().parents[2] / "install.sh").read_text()
    assert text.count("setup_settled() {") == 1
    assert "for i in $(seq 1 24); do after=$(fy_problems)" not in text
    assert "setup_check >/dev/null 2>&1 && break" not in text
    assert "rc=0; setup_check >/dev/null 2>&1 || rc=$?" not in text
    # cmd_all, `install.sh factory` (twice: an install, and one that changes nothing, which reads
    # it for the Kiro sign-in line, #675), `factory start` (#358), `factory restart` and the
    # upgrade's verify (the sandbox's start went with `install.sh sandbox`, #382).
    calls = [line for line in text.splitlines() if "setup_settled" in line and not line.lstrip().startswith("#")
             and "setup_settled() {" not in line]
    assert len(calls) == 6, calls


@pytest.mark.parametrize("radar", ["no-stop", "no-route"])
def test_a_release_without_stop_is_refused_and_nothing_changes(factory: Factory, radar: str) -> None:
    """#208 Done when 6: a radar that answers 400 to Stop (or has no /gateway) is refused."""
    _installed(factory)
    (factory.fy / f"gw-{radar}").touch()
    before, pid = _snapshot(factory), _gateway_pid(factory)
    _newer_bundle(factory, 25)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "the installed release has no Stop" in r.stderr, r.stdout + r.stderr
    assert "nothing was changed" in r.stderr
    assert _snapshot(factory) == before and _gateway_pid(factory) == pid and _stop_keys(factory) == {}
    st = _fy_state(factory)
    assert st["result"] == "check" and st["stopped"] is None


def _cut_off_after_stop(factory: Factory, at: str) -> dict:
    """What an upgrade cut off right after its Stop leaves: the gateway's Stop record, and the
    mark in factory.state.json naming the record the gateway answered (`at` may differ)."""
    record = {"stopped": True, "stopped_by": "someone via ee-config", "stopped_at": "2026-11-21T07:00:00Z"}
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
    f.write_text(json.dumps({**doc, **record}) + "\n")
    state = factory.fy / "factory.state.json"
    state.write_text(json.dumps({"version": 1, "result": "in_progress", "commit": OLD_COMMIT,
                                 "previous_commit": OLD_COMMIT, "gateway": "running", "stopped": "upgrade",
                                 "stopped_by": record["stopped_by"], "stopped_at": at}) + "\n")
    state.chmod(0o600)
    return {k: record[k] for k in ("stopped", "stopped_by", "stopped_at")}


def test_an_upgrade_cut_off_after_its_stop_is_resumed_by_the_next_run(factory: Factory) -> None:
    """#208 Done when 7, as decided on #207: the second run finds the Stop its mark names, goes on
    without a second Stop, and resumes at the end."""
    _installed(factory)
    _cut_off_after_stop(factory, "2026-11-21T07:00:00Z")
    _newer_bundle(factory, 26)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "stopped by an earlier upgrade that was cut off" in r.stdout
    assert _puts(factory) == [RESUME]
    assert _stop_keys(factory) == {}
    st = _fy_state(factory)
    assert st["result"] == "ok" and st["stopped"] is None


def test_a_stop_the_mark_does_not_name_is_a_persons(factory: Factory) -> None:
    """A mark whose stopped_at is not the gateway's (a person stopped again after a Resume) is
    no proof: that Stop is a person's and stays."""
    _installed(factory)
    record = _cut_off_after_stop(factory, "2026-11-21T06:00:00Z")
    _newer_bundle(factory, 27)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [] and _stop_keys(factory) == record
    assert _fy_state(factory)["stopped"] == "person"


def test_an_upgrade_with_no_mode_and_no_terminal_is_refused_naming_both(factory: Factory) -> None:
    """#340: without --when-it-suits or --now and with no terminal to ask in, nothing is changed."""
    _installed(factory)
    _newer_bundle(factory, 40)
    before = _snapshot(factory)
    r = _upgrade(factory, "--home", str(factory.fy), "--no-mode")
    assert r.returncode == 1 and "--when-it-suits" in r.stderr and "--now" in r.stderr, r.stdout + r.stderr
    assert "nothing was changed" in r.stderr and _puts(factory) == [] and _snapshot(factory) == before


def _waiting_upgrade(factory: Factory, env: dict[str, str]):
    full = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
            "KIROCREW_CORE": str(factory.venv), "IR_EE_QUIET_POLL": "1", **env}
    p = subprocess.Popen(["bash", str(factory.bundle / "install.sh"), "factory", "upgrade", "--home", str(factory.fy),
                          "--when-it-suits", "--package", str(factory.package)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=full)
    # The Stop first, and its mark: a busy runner takes a while to get there.
    for _ in range(1200):
        if _puts(factory) == [STOP] and _stop_keys(factory) and (factory.fy / "factory.state.json").exists() \
                and json.loads((factory.fy / "factory.state.json").read_text()).get("stopped") == "upgrade":
            break
        time.sleep(0.1)
    else:
        p.kill()
        pytest.fail("the upgrade never sent its Stop")
    return p


def test_an_upgrade_whose_stop_is_ended_while_it_waits_installs_nothing(factory: Factory) -> None:
    """#340, review of ba3472e8: the wait counts only under its own Stop. A Resume meanwhile (a
    person on the dashboard) ends the upgrade with `quiet`; nothing is installed."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    _newer_bundle(factory, 45)
    before = _snapshot(factory)
    p = _waiting_upgrade(factory, {})
    try:
        f = factory.fy / SWITCHES
        doc = {k: v for k, v in json.loads(f.read_text()).items() if k not in ("stopped", "stopped_by", "stopped_at")}
        f.write_text(json.dumps(doc) + "\n")
        out, err = p.communicate(timeout=180)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode == 1 and "ended or replaced" in err, out + err
    assert _fy_state(factory)["result"] == "quiet" and _snapshot(factory) == before
    # Review of 7442c642: the ended Stop is not left in the state as the upgrade's own.
    assert _fy_state(factory)["stopped"] is None


def test_an_upgrade_whose_stop_is_replaced_while_it_waits_names_it_a_persons(factory: Factory) -> None:
    """#340, review of 7442c642: a Stop that replaced the upgrade's own while it waited is a
    person's in the state file, never the upgrade's, and nothing is installed."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    _newer_bundle(factory, 48)
    before = _snapshot(factory)
    p = _waiting_upgrade(factory, {})
    try:
        f = factory.fy / SWITCHES
        doc = json.loads(f.read_text())
        doc.update(stopped=True, stopped_by="a person via dashboard", stopped_at="2099-01-01T00:00:00Z")
        f.write_text(json.dumps(doc) + "\n")
        out, err = p.communicate(timeout=180)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode == 1 and "ended or replaced" in err, out + err
    state = _fy_state(factory)
    assert state["result"] == "quiet" and state["stopped"] == "person" and _snapshot(factory) == before
    assert RESUME not in _puts(factory)


@pytest.mark.parametrize("mix", [("--now", "--wait-quiet", "5"), ("--when-it-suits", "--now"),
                                 ("--force", "--wait-quiet", "5"), ("--when-it-suits", "--force")])   # #575
def test_an_upgrade_with_both_modes_or_now_and_a_limit_is_a_usage_error(factory: Factory, mix: tuple[str, ...]) -> None:
    """#340, review of 7442c642: the mutually exclusive mode options exit 2 and change nothing."""
    _installed(factory)
    _newer_bundle(factory, 49)
    before = _snapshot(factory)
    puts = _puts(factory)
    r = _upgrade(factory, "--home", str(factory.fy), *mix)
    assert r.returncode == 2, (mix, r.stdout, r.stderr)
    assert _puts(factory) == puts and _snapshot(factory) == before


def test_an_upgrade_whose_gateway_stops_answering_gives_up_and_installs_nothing(factory: Factory) -> None:
    """#340, review of ba3472e8: with no limit, a gateway that does not answer GET /gateway for
    IR_EE_UP_DOWN seconds ends the wait (`quiet`), nothing installed."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    _newer_bundle(factory, 46)
    before = _snapshot(factory)
    p = _waiting_upgrade(factory, {"IR_EE_UP_DOWN": "2"})
    try:
        (factory.fy / "gw-no-route").touch()
        out, err = p.communicate(timeout=180)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode == 1 and "answered HTTP 404 for 2 s" in err and "stays stopped" in err, out + err
    assert _fy_state(factory)["result"] == "quiet" and _snapshot(factory) == before


def test_an_upgrade_right_now_on_a_core_without_hard_stop_resumes_and_installs_nothing(factory: Factory) -> None:
    """#340, review of b98fa2f0: a core that answers hard_done false cuts no turn; the upgrade
    resumes its own Stop, says so, and installs nothing (`quiet`)."""
    _installed(factory)
    (factory.fy / "gw-hard-not-done").touch()
    _newer_bundle(factory, 47)
    before = _snapshot(factory)
    r = _upgrade(factory, "--home", str(factory.fy), "--now", env={"IR_EE_QUIET_POLL": "1"})
    assert r.returncode == 1 and "cannot end a running turn" in r.stderr, r.stdout + r.stderr
    assert "the factory takes work again" in r.stderr
    assert _puts(factory) == [STOP, {"stopped": True, "hard": True, "via": "ee-config"}, RESUME]
    assert _fy_state(factory)["result"] == "quiet" and _snapshot(factory) == before


def test_the_update_button_of_an_earlier_release_still_upgrades_when_it_suits(factory: Factory) -> None:
    """#340, self-review: the updater of the release before runs install.sh from <home>/updates/
    with no mode and no terminal; it gets that release's own way (when it suits, 30 minutes)."""
    _installed(factory)
    _newer_bundle(factory, 44)
    unpacked = factory.fy / "updates" / "v0.3.0-abc" / "unpacked" / "ee" / "issue-radar-ee"
    shutil.copytree(factory.bundle, unpacked, symlinks=True)
    full = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
            "KIROCREW_CORE": str(factory.venv)}
    r = subprocess.run(["bash", str(unpacked / "install.sh"), "factory", "upgrade", "--home", str(factory.fy),
                        "--package", str(factory.package)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       env=full, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "earlier release's Update button: when it suits, at most 30 minutes" in r.stdout
    assert _puts(factory) == [STOP, RESUME] and _fy_state(factory)["result"] == "ok"


@pytest.mark.parametrize("flag", ["--now", "--force"])   # #575, review of !719 round 6: --force is --now
def test_an_upgrade_right_now_sends_a_hard_stop_at_once_and_installs(factory: Factory, flag: str) -> None:
    """#340: right now is the move's Hard stop (the crews it cut are named), then the upgrade."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    (factory.fy / "gw-running").write_text(json.dumps([{"crew_id": "c_5e6f7a8b", "name": "Jrr", "number": 15}]))
    _newer_bundle(factory, 41)
    r = _upgrade(factory, "--home", str(factory.fy), flag, env={"IR_EE_QUIET_POLL": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [STOP, {"stopped": True, "hard": True, "via": "ee-config"}, RESUME]
    assert "Jrr (c_5e6f7a8b) on #15" in r.stdout and _fy_state(factory)["result"] == "ok"


def test_an_upgrade_when_it_suits_waits_with_no_limit_and_never_sends_a_hard_stop(factory: Factory) -> None:
    """#340: when it suits waits for the last turn (no time limit) and installs only then."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("6")
    _newer_bundle(factory, 42)
    r = _upgrade(factory, "--home", str(factory.fy), env={"IR_EE_QUIET_POLL": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [STOP, RESUME] and "with no time limit" in r.stdout
    assert (factory.fy / "gw-finishing").read_text() == "0" and _fy_state(factory)["commit"] == NEW_COMMIT


def test_an_upgrade_called_off_while_it_waits_resumes_and_installs_nothing(factory: Factory) -> None:
    """#340: calling it off while it waits (Ctrl-C, or TERM) leaves the factory resumed and the
    previous release in place."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    _newer_bundle(factory, 43)
    before = _snapshot(factory)
    full = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
            "KIROCREW_CORE": str(factory.venv), "IR_EE_QUIET_POLL": "1"}
    p = subprocess.Popen(["bash", str(factory.bundle / "install.sh"), "factory", "upgrade", "--home", str(factory.fy),
                          "--when-it-suits", "--package", str(factory.package)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=full)
    try:
        for _ in range(300):
            if _puts(factory) == [STOP]:
                break
            time.sleep(0.1)
        time.sleep(1.5)
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=60)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode == 1 and "called off" in err, out + err
    assert _puts(factory) == [STOP, RESUME] and _stop_keys(factory) == {}
    assert _fy_state(factory)["result"] == "called_off" and _snapshot(factory) == before


@pytest.mark.parametrize("value", ["soon", "5ms", "m", "1234567"])
def test_wait_quiet_takes_minutes_or_a_unit(factory: Factory, value: str) -> None:
    r = _upgrade(factory, "--home", str(factory.fy), "--wait-quiet", value)
    assert r.returncode == 2 and "--wait-quiet takes minutes" in r.stderr, r.stdout + r.stderr


def test_a_resume_the_new_release_does_not_take_keeps_the_mark_for_the_next_run(factory: Factory) -> None:
    """The new release runs but answers 400 to Resume (review of !250): exit 1, `resume`, and
    the mark stays, so the next run knows the Stop as its own and resumes it."""
    _installed(factory)
    (factory.fy / "gw-no-resume").touch()
    _newer_bundle(factory, 28)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "the Resume was not taken" in r.stderr, r.stdout + r.stderr
    assert (factory.fy / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / "__init__.py").read_text() == "VERSION = 28\n"
    st = _fy_state(factory)
    record = _stop_keys(factory)
    assert st["result"] == "resume" and st["stopped"] == "upgrade"
    assert (st["stopped_by"], st["stopped_at"]) == (record["stopped_by"], record["stopped_at"])
    (factory.fy / "gw-no-resume").unlink()
    again = _upgrade(factory, "--home", str(factory.fy))
    assert again.returncode == 0, again.stdout + again.stderr
    assert "stopped by an earlier upgrade that was cut off" in again.stdout
    assert _puts(factory) == [STOP, RESUME, RESUME] and _stop_keys(factory) == {}
    assert _fy_state(factory)["stopped"] is None


def test_a_resume_line_names_the_home_when_another_factory_has_its_folder_name(factory: Factory) -> None:
    """#797, reviews of f49197dd: with two registered homes of one folder name, the printed
    'carrier resume <folder>' would be refused by carrier's pick, so the line names the home."""
    _installed(factory)
    twin = factory.home / "elsewhere" / factory.fy.name
    twin.mkdir(parents=True)
    (twin / ".ir-ee-factory").write_text("")
    reg = factory.home / ".issue-radar-ee" / "factories"
    reg.write_text(reg.read_text() + f"{os.path.realpath(twin)} {_free_port()}\n")
    (factory.fy / "gw-no-resume").touch()
    _newer_bundle(factory, 28)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"'carrier resume {os.path.realpath(factory.fy)}'" in r.stderr, r.stderr
    assert f"carrier resume {factory.fy.name}'" not in r.stderr, r.stderr


def test_a_person_s_stop_just_before_the_upgrade_s_is_not_taken_for_its_own(factory: Factory) -> None:
    """Review of !250: a person presses Stop between the upgrade's read and its Stop. The answer
    names the person's record, not one the upgrade placed: no mark, no Resume."""
    _installed(factory)
    (factory.fy / "gw-stop-race").touch()
    _newer_bundle(factory, 29)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "just before the upgrade's Stop" in r.stdout
    assert _puts(factory) == [STOP]
    assert _stop_keys(factory)["stopped_by"] == "bob via dashboard"
    st = _fy_state(factory)
    assert st["result"] == "ok" and st["stopped"] == "person" and "stopped_by" not in st


def test_an_upgrade_cut_off_while_it_copied_starts_the_release_in_place_and_goes_on(factory: Factory) -> None:
    """Review of !250: cut off after the service stopped, during the copy (no whole-copy mark).
    Nothing was installed: the next run drops the partial copy, starts the release in place,
    goes on, and resumes the Stop its mark names."""
    _installed(factory)
    record = _cut_off_after_stop(factory, "2026-11-21T07:00:00Z")
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    partial = factory.fy / "upgrade-backup"
    (partial / "app").mkdir(parents=True)
    (partial / "app" / "half.txt").write_text("cut off here\n")
    _newer_bundle(factory, 30)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "cut off while it copied" in r.stdout and "stopped by an earlier upgrade that was cut off" in r.stdout
    assert (factory.fy / "apps" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / "__init__.py").read_text() == "VERSION = 30\n"
    assert not partial.exists() and not (factory.fy / "upgrade-backup.done").exists()
    assert _puts(factory) == [RESUME] and _stop_keys(factory) == {}
    assert record["stopped"] is True and _fy_state(factory)["stopped"] is None


def test_an_app_that_is_not_the_bundle_s_is_refused(factory: Factory) -> None:
    """Review of !250: the app next to install.sh and the tools of --package come from one
    release: the bundle's EE zip holds the same MANIFEST.sha256, or nothing changes."""
    _installed(factory)
    _newer_bundle(factory, 31)
    _ee_zip(factory, b"another release\n")
    _resum(factory.package)
    before = _snapshot(factory)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "not the one in the bundle's EE zip" in r.stderr, r.stdout + r.stderr
    assert "nothing was changed" in r.stderr
    assert _snapshot(factory) == before and _puts(factory) == []
    assert _fy_state(factory)["result"] == "check"


def test_the_ee_zip_fixture_has_the_layout_build_release_makes() -> None:
    """Review of !250 (round 4): the release zip holds issue-radar-ee-<version>/app/issue-radar-ee/,
    so the fixture's MANIFEST.sha256 path is the one build-release.sh writes."""
    build = (Path(__file__).resolve().parents[2] / "tools" / "build-release.sh").read_text()
    assert "NAME=issue-radar-ee-$VERSION" in build and "STAGE=$WORK/stage/$NAME" in build
    assert "APP=$STAGE/app/issue-radar-ee" in build
    assert "find . -type f ! -name MANIFEST.sha256" in build


def test_a_manifest_elsewhere_in_the_ee_zip_is_not_the_bundle_s(factory: Factory) -> None:
    """Review of !250 (round 4): only <top>/app/issue-radar-ee/MANIFEST.sha256 counts."""
    _installed(factory)
    _newer_bundle(factory, 32)
    _ee_zip(factory, at="issue-radar-ee-0.1.0/MANIFEST.sha256")
    _resum(factory.package)
    before = _snapshot(factory)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 1 and "not the one in the bundle's EE zip" in r.stderr, r.stdout + r.stderr
    assert _snapshot(factory) == before and _puts(factory) == []


def test_an_upgrade_cut_off_between_its_stop_and_its_mark_is_resumed_by_the_next_run(factory: Factory) -> None:
    """Review of !250: the pending mark is written before the Stop, so a run cut off right after
    the Stop still knows it as its own: a Stop via ee-config within a minute of the mark."""
    _installed(factory)
    sent = "2026-11-21T07:00:00Z"
    f = factory.fy / SWITCHES
    doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
    f.write_text(json.dumps({**doc, "stopped": True, "stopped_by": "someone via ee-config",
                             "stopped_at": "2026-11-21T07:00:02Z"}) + "\n")
    state = factory.fy / "factory.state.json"
    state.write_text(json.dumps({"version": 1, "result": "in_progress", "commit": OLD_COMMIT,
                                 "previous_commit": OLD_COMMIT, "gateway": "running", "stopped": "pending",
                                 "stop_sent_at": sent}) + "\n")
    state.chmod(0o600)
    _newer_bundle(factory, 32)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "cut off right after its Stop" in r.stdout
    assert _puts(factory) == [RESUME] and _stop_keys(factory) == {}
    assert _fy_state(factory)["stopped"] is None


def test_the_pending_mark_is_written_before_the_stop(factory: Factory) -> None:
    """The state file holds `stopped: pending` when the Stop reaches the gateway."""
    _installed(factory)
    core = _core_stub(factory)
    seen = factory.fy / "state-at-stop.json"
    core.write_text(core.read_text().replace(
        '            body = json.loads(raw)\n            self.log_gw("put", body)\n',
        '            body = json.loads(raw)\n            self.log_gw("put", body)\n'
        f'            if body.get("stopped") is True and not os.path.exists({str(seen)!r}):\n'
        f'                shutil.copy({str(factory.fy / "factory.state.json")!r}, {str(seen)!r})\n', 1))
    assert factory.factory("restart", "--home", str(factory.fy)).returncode == 0
    _newer_bundle(factory, 33)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    st = json.loads(seen.read_text())
    assert st["stopped"] == "pending" and st["result"] == "in_progress" and "stop_sent_at" in st


def test_an_upgrade_cut_off_between_the_service_stop_and_the_copy_starts_the_release_in_place(factory: Factory) -> None:
    """Review of !250: the copy's folder is made before the service stops, so a run cut off
    there is recovered as one cut off while copying."""
    _installed(factory)
    _cut_off_after_stop(factory, "2026-11-21T07:00:00Z")
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    (factory.fy / "upgrade-backup").mkdir()
    _newer_bundle(factory, 34)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "cut off while it copied" in r.stdout
    assert not (factory.fy / "upgrade-backup").exists()
    assert _puts(factory) == [RESUME]


def test_the_factory_skill_root_is_added_once_and_other_roots_stay(factory: Factory) -> None:
    """#299: install.sh factory adds the tools' skills folder to skills.extra_paths; a root the
    person set stays, and a second install adds nothing."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    state_file = factory.fy / "state.json"
    state = json.loads(state_file.read_text())
    root = os.path.realpath(factory.fy) + "/factory-skills"
    state["config"]["skills.extra_paths"] = json.dumps(["/opt/team-skills"])
    state_file.write_text(json.dumps(state))
    r = factory.factory("--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "every chat of this gateway lists the factory skill" in r.stdout
    paths = json.loads(json.loads(state_file.read_text())["config"]["skills.extra_paths"])
    assert paths == ["/opt/team-skills", root]
    assert factory.factory("--home", str(factory.fy)).returncode == 0
    assert json.loads(json.loads(state_file.read_text())["config"]["skills.extra_paths"]) == paths



def test_the_factory_skill_root_of_an_older_installer_moves_out_of_the_apps_tree(factory: Factory) -> None:
    """#460: a home whose skills.extra_paths names <app data>/package/skills (#299) gets the
    copy outside <home>/apps instead: the core counts a skill under <home>/apps as an app's
    shipped skill, ranks it with its own ~40 and leaves it out of a chat's bounded index."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    state_file = factory.fy / "state.json"
    state = json.loads(state_file.read_text())
    home = os.path.realpath(factory.fy)
    old = home + "/apps/issue-radar-ee/data/package/skills"
    state["config"]["skills.extra_paths"] = json.dumps(["/opt/team-skills", old])
    state_file.write_text(json.dumps(state))
    shutil.rmtree(factory.fy / "factory-skills")
    r = factory.factory("--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    paths = json.loads(json.loads(state_file.read_text())["config"]["skills.extra_paths"])
    assert paths == ["/opt/team-skills", home + "/factory-skills"]
    assert not any(p.startswith(home + "/apps/") for p in paths)
    assert (Path(home) / "factory-skills" / "kirocrew-factory" / "SKILL.md").is_file()


def test_a_changed_copy_of_the_factory_skill_is_made_again(factory: Factory) -> None:
    """#460: the copy follows the tools: a copy that differs from them (an edit, a file left
    from before) is not current, and the next install.sh factory replaces it as a whole."""
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    copy = factory.fy / "factory-skills"
    (copy / "kirocrew-factory" / "SKILL.md").write_text("# edited\n")
    (copy / "stale.md").write_text("left from before\n")
    r = factory.factory("--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    tools = factory.fy / "apps" / "issue-radar-ee" / "data" / "package" / "skills"
    assert (copy / "kirocrew-factory" / "SKILL.md").read_bytes() == (tools / "kirocrew-factory" / "SKILL.md").read_bytes()
    assert not (copy / "stale.md").exists()
    assert not (factory.fy / "factory-skills.new").exists() and not (factory.fy / "factory-skills.old").exists()

# ---------------------------------------------------------------- #320: the loopback check's tools

def _listen_fn() -> str:
    script = Path(__file__).resolve().parents[2] / "install.sh"
    text = script.read_text()
    body = "\n".join(re.findall(r"(?ms)^((?:port|proc)_listen_addrs\(\) \{.*?^\}$)", text))
    tools = re.search(r'(?m)^FY_LISTEN_TOOLS=.*$', text)
    assert body.count("_listen_addrs() {") == 2 and tools, "no port_listen_addrs in install.sh"
    return tools.group(0) + "\n" + body


def _tool(folder: Path, name: str, out: str, code: int = 0) -> None:
    (folder / name).write_text(f"#!/bin/sh\nprintf '%s' '{out}'\nexit {code}\n")
    (folder / name).chmod(0o755)


def _listen(tmp_path: Path, *, lsof=None, ss=None, tcp: str = "", tcp6: str = "", port: int = 5490):
    """port_listen_addrs with only the given tools on PATH (None: not installed) and the given
    kernel tables; awk, sort and the shell's own tools from the real system."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    for name in ("awk", "sort", "cat"):
        os.symlink(shutil.which(name), bin_ / name) if not (bin_ / name).exists() else None
    for name, spec in (("lsof", lsof), ("ss", ss)):
        if (bin_ / name).exists():
            (bin_ / name).unlink()
        if spec is not None:
            _tool(bin_, name, *spec)
    net = tmp_path / "net"
    net.mkdir(exist_ok=True)
    hdr = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
    (net / "tcp").write_text(hdr + tcp)
    (net / "tcp6").write_text(hdr + tcp6)
    prog = _listen_fn() + '\nport_listen_addrs "$1"'
    return subprocess.run(["/bin/bash", "-c", prog, "_", str(port)], capture_output=True, text=True,
                          env={"PATH": str(bin_), "IR_EE_PROC_NET": str(net)})


LSOF_LOOP = "COMMAND PID USER FD TYPE DEVICE SIZE/OFF NODE NAME\npython 1 u 3u IPv4 0 0t0 TCP 127.0.0.1:5490 (LISTEN)\n"


def test_a_blind_lsof_is_no_answer_and_ss_is_asked(tmp_path: Path) -> None:
    # In an agent's sandbox lsof sees no socket and exits 1: ss answers instead.
    r = _listen(tmp_path, lsof=("", 1), ss=("LISTEN 0 4096 127.0.0.1:5490 0.0.0.0:*\nLISTEN 0 4096 [::1]:5490 [::]:*\n",))
    assert (r.returncode, r.stdout.split()) == (0, ["127.0.0.1:5490", "[::1]:5490"]), r.stderr
    # A seeing lsof is still the first answer.
    r = _listen(tmp_path, lsof=(LSOF_LOOP,), ss=("LISTEN 0 4096 0.0.0.0:5490 0.0.0.0:*\n",))
    assert (r.returncode, r.stdout.split()) == (0, ["127.0.0.1:5490"])


def test_with_both_tools_blind_the_kernels_table_answers(tmp_path: Path) -> None:
    tcp = "   0: 0100007F:1572 00000000:0000 0A 00000000:00000000 00:00000000 00000000  501 0 1 1\n" \
          "   1: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000  501 0 2 1\n" \
          "   2: 0100007F:1572 0100007F:C350 01 00000000:00000000 00:00000000 00000000  501 0 3 1\n"
    tcp6 = "   0: 00000000000000000000000001000000:1572 00000000000000000000000000000000:0000 0A 0:0 0:0 0 501 0 4 1\n"
    r = _listen(tmp_path, lsof=("", 1), ss=("", 0), tcp=tcp, tcp6=tcp6)
    assert (r.returncode, r.stdout.split()) == (0, ["127.0.0.1:5490", "[::1]:5490"]), r.stderr
    # Not installed at all: the kernel's table still answers.
    r = _listen(tmp_path, tcp=tcp)
    assert (r.returncode, r.stdout.split()) == (0, ["127.0.0.1:5490"])


def test_a_listener_beyond_loopback_is_shown_whichever_tool_sees_it(tmp_path: Path) -> None:
    r = _listen(tmp_path, lsof=("", 1), ss=("LISTEN 0 4096 0.0.0.0:5490 0.0.0.0:*\n",))
    assert r.stdout.split() == ["0.0.0.0:5490"]
    r = _listen(tmp_path, lsof=("", 1), ss=("", 1),
                tcp="   0: 00000000:1572 00000000:0000 0A 0:0 0:0 0 501 0 1 1\n",
                tcp6="   0: 00000000000000000000000000000000:1572 00000000000000000000000000000000:0000 0A 0:0 0:0 0 501 0 2 1\n")
    assert r.stdout.split() == ["0.0.0.0:5490", "[::]:5490"]


def test_with_every_tool_blind_nothing_is_an_answer(tmp_path: Path) -> None:
    r = _listen(tmp_path, lsof=("", 1), ss=("", 1))
    assert (r.returncode, r.stdout) == (2, "")


def test_an_install_whose_tools_are_all_blind_leaves_the_gateway_running(factory: Factory, tmp_path: Path) -> None:
    """#320: the own agent's shell sees no socket. The install says so, names the tools it asked
    and the command to run in a terminal, and does not stop the gateway it started."""
    fake = tmp_path / "blind"
    fake.mkdir()
    _tool(fake, "lsof", "", 1)
    _tool(fake, "ss", "", 1)
    (tmp_path / "no-net").mkdir()
    env = {"PATH": f"{fake}:{factory.path}", "IR_EE_PROC_NET": str(tmp_path / "no-net")}
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env=env)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "lsof, ss and the kernel's table (/proc/net/tcp, tcp6) showed no listener" in r.stderr
    assert "the gateway was left running" in r.stderr and "install.sh check" in r.stderr
    assert "stopped it" not in r.stderr
    assert _health(factory.fy_port)


def test_an_upgrade_whose_tools_are_all_blind_counts_the_gateway_as_started(factory: Factory, tmp_path: Path) -> None:
    """#320, the claude review of !347: in an upgrade a gateway that answers while no tool sees
    its sockets is started; the verify step reads /setup/check next, and the upgrade ends ok."""
    _installed(factory)
    _newer_bundle(factory, 6)
    fake = tmp_path / "blind"
    fake.mkdir()
    _tool(fake, "lsof", "", 1)
    _tool(fake, "ss", "", 1)
    (tmp_path / "no-net").mkdir()
    env = {"PATH": f"{fake}:{factory.path}", "IR_EE_PROC_NET": str(tmp_path / "no-net")}
    r = _upgrade(factory, "--home", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "listening on: not seen by lsof, ss and the kernel's table" in r.stdout
    assert _health(factory.fy_port)
    st = _fy_state(factory)
    assert st == {**st, "result": "ok", "gateway": "running"}


# ---------------------------------------------------------------- #327: launchctl bootstrap refused

def test_a_refused_bootstrap_is_tried_once_more_after_a_bootout(factory: Factory) -> None:
    """#327: launchd answers "5: Input/output error" for a label left loaded or disabled by an
    earlier install or stop of the same home; the install boots that label out and tries again."""
    if factory.system != "Darwin":
        pytest.skip("launchd only")
    (factory.home / "launchctl.bootstrap-fails").write_text("1")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "booting out this home's label" in r.stderr
    log = (factory.home / "launchctl.log").read_text().splitlines()
    boots = [i for i, line in enumerate(log) if line.startswith("bootstrap gui/")]
    assert len(boots) == 2 and any(line.startswith("bootout gui/") for line in log[boots[0]:boots[1]]), log
    assert _health(factory.fy_port)


def test_a_bootstrap_refused_twice_names_carrier_install_when_carrier_runs_it(factory: Factory) -> None:
    """#728: the macOS refusal names `carrier install --home <home>` when carrier runs the install."""
    if factory.system != "Darwin":
        pytest.skip("launchd only")
    (factory.home / "launchctl.bootstrap-fails").write_text("always")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port), env={"IR_EE_CARRIER": "install"})
    assert r.returncode == 1, r.stdout + r.stderr
    home = os.path.realpath(factory.fy)
    assert "the login service could not be registered from this shell" in r.stderr
    assert f"In your own terminal, run: carrier install --home {home}" in r.stderr
    assert "run: bash install.sh factory --home" not in r.stderr, r.stderr


def test_a_bootstrap_refused_twice_keeps_the_home_and_hands_over_one_command(factory: Factory) -> None:
    """#327: the install does not die half-way: one sentence, the home kept as installed, the one
    command for the person's terminal; check names the state; that command then finishes it."""
    if factory.system != "Darwin":
        pytest.skip("launchd only")
    (factory.home / "launchctl.bootstrap-fails").write_text("always")
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port))
    assert r.returncode == 1, r.stdout + r.stderr
    home = os.path.realpath(factory.fy)
    assert "the login service could not be registered from this shell" in r.stderr
    assert f"the factory home {home} is installed and kept" in r.stderr
    assert f"In your own terminal, run: bash install.sh factory --home {home}" in r.stderr
    assert (factory.fy / "apps" / "issue-radar-ee").is_dir() and not _health(factory.fy_port)
    env = {"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}
    r = factory.sh_env(env, "check")
    assert f"login service: installed, not registered; in your own terminal, run: bash install.sh factory --home {home}" \
        in r.stdout, r.stdout + r.stderr
    (factory.home / "launchctl.bootstrap-fails").unlink()
    r = factory.factory("--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(factory.fy_port)
    assert "login service: installed, not registered" not in factory.sh_env(env, "check").stdout


@pytest.mark.parametrize("bool_form", [False, True], ids=["macos-26", "older-macos"])
def test_check_does_not_call_a_stopped_home_unregistered(factory: Factory, bool_form: bool) -> None:
    """#327: `factory stop` disables the label on purpose; check names no problem for it, in
    either form `launchctl print-disabled` uses (`=> disabled`, or the older `=> true`)."""
    if factory.system != "Darwin":
        pytest.skip("launchd only")
    if bool_form:
        (factory.home / "launchctl.disabled-bool").touch()
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    r = factory.sh_env({"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}, "check")
    assert "login service: installed, not registered" not in r.stdout, r.stdout


def test_check_of_a_registered_home_still_reads_its_running_gateway(factory: Factory) -> None:
    """#327, the gpt review of !350: the login-service check must not leave its home in SB,
    which would point the gateway probe after it at a sandbox and call the gateway stopped."""
    if factory.system != "Darwin":
        pytest.skip("launchd only")
    assert factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port)).returncode == 0
    r = factory.sh_env({"KIROCREW_HOME": str(factory.fy), "KIROCREW_PORT": str(factory.fy_port)}, "check")
    assert "gateway: not running" not in r.stdout and r.returncode != 1, r.stdout + r.stderr
    assert "login service: installed, not registered" not in r.stdout


# ------------------------------------------- a move's pause, resume and off (#313)
#
# Design move-carries-state, step 4, and section 5, steps 3 and 6. The core stub answers GET and
# PUT /gateway (sandbox_kit.STUB): gw-finishing is how many still run (each GET counts one down),
# a Hard stop names the crews of gw-running in `ended` and leaves gw-after-hard running.

HARD = {"stopped": True, "hard": True, "via": "ee-config"}
JRR = {"crew_id": "c_5e6f7a8b", "name": "Jrr", "number": 15}


def _move(factory: Factory, action: str, *args: str, home: Path | None = None,
          env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return factory.factory(action, "--home", str(home or factory.fy), *args,
                           env={"NO_PACKAGE": "1", "IR_EE_QUIET_POLL": "1", **(env or {})})


def _mark(home: Path) -> dict:
    f = home / "move.state.json"
    assert f.stat().st_mode & 0o777 == 0o600
    return json.loads(f.read_text())


MARK_KEYS = ("stopped", "mode", "ended", "quiet_at")


def test_pause_sends_stop_writes_its_mark_and_waits_for_quiet_without_a_hard_stop(factory: Factory) -> None:
    """Step 4: pause sends Stop and writes `stopped` and `mode`; without --now it never sends
    Hard stop and waits for `finishing` to read 0; `quiet_at` is written at the first read of 0."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("4")
    r = _move(factory, "pause")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [STOP]
    assert (factory.fy / "gw-finishing").read_text() == "0"
    mark = _mark(factory.fy)
    keys = _stop_keys(factory)
    assert mark["stopped"] == "move" and mark["mode"] == "when-it-suits"
    assert mark["stopped_by"] == keys["stopped_by"] and mark["stopped_at"] == keys["stopped_at"]
    assert "ended" not in mark and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", mark["quiet_at"])
    assert "still run" in r.stdout and "quiet_at" in r.stdout


def test_a_pause_that_suits_waits_however_long_and_never_sends_a_hard_stop(factory: Factory) -> None:
    """Step 4: no time limit, and no `quiet_at` before `finishing` reads 0."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    with pytest.raises(subprocess.TimeoutExpired):
        subprocess.run(["bash", str(factory.bundle / "install.sh"), "factory", "pause", "--home", str(factory.fy)],
                       capture_output=True, text=True, timeout=8,
                       env={"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
                            "KIROCREW_CORE": str(factory.venv), "IR_EE_QUIET_POLL": "1"})
    assert _puts(factory) == [STOP]
    mark = _mark(factory.fy)
    assert mark["stopped"] == "move" and "quiet_at" not in mark


@pytest.mark.parametrize("flag", ["--now", "--force"])   # #575: --force is --now
def test_pause_now_sends_a_hard_stop_at_once_and_names_the_crews_it_cut(factory: Factory, flag: str) -> None:
    """Step 4: with --now from the start, Stop then Hard stop at once; `ended` names the crews
    that still ran at the Hard stop, with the issue each was on."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("2")
    (factory.fy / "gw-running").write_text(json.dumps([JRR]))
    r = _move(factory, "pause", flag)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [STOP, HARD]
    mark = _mark(factory.fy)
    assert mark["mode"] == "now" and mark["ended"] == [JRR] and mark["quiet_at"]
    assert "Jrr (c_5e6f7a8b) on #15" in r.stdout and "is lost" in r.stdout


def test_pause_now_while_a_pause_waits_takes_it_over(factory: Factory) -> None:
    """Step 4: --now while a pause waits sends Hard stop at once; the waiting pause ends."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    (factory.fy / "gw-running").write_text(json.dumps([JRR]))
    env = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
           "KIROCREW_CORE": str(factory.venv), "IR_EE_QUIET_POLL": "1"}
    waiting = subprocess.Popen(["bash", str(factory.bundle / "install.sh"), "factory", "pause", "--home", str(factory.fy)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        for _ in range(100):
            if _puts(factory) == [STOP] and (factory.fy / "move.state.json").exists() \
                    and _mark(factory.fy).get("stopped") == "move":
                break
            time.sleep(0.1)
        assert waiting.poll() is None, "the pause must still wait"
        r = _move(factory, "pause", "--now")
        assert r.returncode == 0, r.stdout + r.stderr
        out, err = waiting.communicate(timeout=30)
    finally:
        if waiting.poll() is None:
            waiting.kill()
    assert waiting.returncode in (0, 3), out + err   # quiet first, or "taken over" (exit 3): the --now run decides
    assert _puts(factory) == [STOP, HARD]          # one Stop: the second run took the first one's
    mark = _mark(factory.fy)
    assert mark["mode"] == "now" and mark["ended"] == [JRR] and mark["quiet_at"]


def test_a_resume_while_a_pause_waits_ends_the_pause_without_quiet_at(factory: Factory) -> None:
    """quiet_at is the first read of 0 under the pause's own Stop: a Resume meanwhile (a person on
    the dashboard) ends the pause with no quiet_at, however soon `finishing` reads 0."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    env = {"HOME": str(factory.home), "PATH": factory.path, "USER": os.environ.get("USER", ""),
           "KIROCREW_CORE": str(factory.venv), "IR_EE_QUIET_POLL": "1"}
    waiting = subprocess.Popen(["bash", str(factory.bundle / "install.sh"), "factory", "pause", "--home", str(factory.fy)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        for _ in range(100):
            if (factory.fy / "move.state.json").exists() and _mark(factory.fy).get("stopped") == "move":
                break
            time.sleep(0.1)
        f = factory.fy / SWITCHES
        doc = {k: v for k, v in json.loads(f.read_text()).items() if k not in ("stopped", "stopped_by", "stopped_at")}
        f.write_text(json.dumps(doc) + "\n")
        (factory.fy / "gw-finishing").write_text("0")
        out, err = waiting.communicate(timeout=30)
    finally:
        if waiting.poll() is None:
            waiting.kill()
    assert waiting.returncode == 1 and "ended or replaced" in err, out + err
    assert "quiet_at" not in _mark(factory.fy)


def test_pause_now_on_a_core_without_hard_stop_fails_and_keeps_the_factory_stopped(factory: Factory) -> None:
    """A core that answers hard_done false cuts no turn: --now fails as `ee-config gateway
    hard-stop` does, the Stop stays, and the mode is "when it suits" again."""
    _installed(factory)
    (factory.fy / "gw-finishing").write_text("100000")
    (factory.fy / "gw-hard-not-done").touch()
    r = _move(factory, "pause", "--now")
    assert r.returncode == 1 and "cannot end a running turn" in r.stderr, r.stdout + r.stderr
    assert _puts(factory) == [STOP, HARD] and _stop_keys(factory)
    mark = _mark(factory.fy)
    assert mark["mode"] == "when-it-suits" and "ended" not in mark and "quiet_at" not in mark


def test_not_quiet_two_minutes_after_the_hard_stop_resumes_and_says_quiet(factory: Factory) -> None:
    """Step 4: `finishing` not 0 after the Hard stop's time ends with a Resume and `quiet`."""
    _installed(factory)
    (factory.fy / "gw-after-hard").write_text("100000")
    r = _move(factory, "pause", "--now", env={"IR_EE_HARD_QUIET": "3"})
    assert r.returncode == 1 and "step quiet" in r.stderr and "resumed" in r.stderr, r.stdout + r.stderr
    assert _puts(factory) == [STOP, HARD, RESUME]
    assert _stop_keys(factory) == {}
    mark = _mark(factory.fy)
    assert mark["result"] == "quiet" and not any(k in mark for k in MARK_KEYS)


def test_resume_ends_the_moves_own_stop_and_removes_the_four_keys(factory: Factory) -> None:
    _installed(factory)
    (factory.fy / "gw-running").write_text(json.dumps([JRR]))
    assert _move(factory, "pause", "--now").returncode == 0
    r = _move(factory, "resume")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _puts(factory) == [STOP, HARD, RESUME] and _stop_keys(factory) == {}
    mark = _mark(factory.fy)
    assert not any(k in mark for k in (*MARK_KEYS, "stopped_by", "stopped_at"))


def test_resume_never_ends_a_persons_stop(factory: Factory) -> None:
    """Step 4: a Stop that was there before the pause is a person's: the pause waits under it,
    and resume leaves it."""
    _installed(factory)
    _person_stopped(factory)
    assert _move(factory, "pause").returncode == 0
    assert _puts(factory) == [] and _mark(factory.fy)["stopped"] == "person"
    r = _move(factory, "resume")
    assert r.returncode == 0 and "it stays stopped" in r.stdout, r.stdout + r.stderr
    assert _puts(factory) == [] and _stop_keys(factory) == PERSON
    assert not any(k in _mark(factory.fy) for k in MARK_KEYS)


def test_resume_after_a_person_stopped_again_leaves_that_stop(factory: Factory) -> None:
    """A mark whose stopped_at is not the gateway's (a person stopped again after a Resume
    by hand) is not the move's own."""
    _installed(factory)
    assert _move(factory, "pause").returncode == 0
    f = factory.fy / SWITCHES
    f.write_text(json.dumps({**json.loads(f.read_text()), **PERSON}) + "\n")
    r = _move(factory, "resume")
    assert r.returncode == 0 and "it stays stopped" in r.stdout, r.stdout + r.stderr
    assert _puts(factory) == [STOP] and _stop_keys(factory) == PERSON


def _crew_record(home: Path, rel: str, cid: str, **extra) -> Path:
    f = home / "apps" / "issue-radar-ee" / "data" / rel / "crews" / f"{cid}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"id": cid, "name": cid, "enabled": True, "paused_reason": "", **extra}, indent=2))
    f.chmod(0o600)
    return f


ROLES = Path("apps") / "issue-radar-ee" / "data" / "roles.json"


def _three(factory: Factory, crews: list[Path]) -> tuple:
    doc = json.loads((factory.fy / SWITCHES).read_text())
    bindings = json.loads((factory.fy / ROLES).read_text())["bindings"]
    return (doc.get("stopped"), sorted((b, v.get("merger_off"), v.get("triager_off")) for b, v in bindings.items()),
            [(json.loads(c.read_text())["enabled"], json.loads(c.read_text())["paused_reason"]) for c in crews])


def test_off_keeps_the_stop_switches_every_repository_off_pauses_every_crew_and_a_restart_changes_none(
        factory: Factory) -> None:
    """Section 5, step 6: the Stop stays, merging and triage off for every repository (#568:
    `merger_off` and `triager_off` in roles.json), every crew of every binding paused in the
    gateway's config, each read back from the home's files; the gateway is stopped; starting it
    again changes none of the three."""
    _installed(factory)
    roles = factory.fy / ROLES
    roles.parent.mkdir(parents=True, exist_ok=True)
    roles.write_text(json.dumps({"version": 1, "credentials": {}, "forges": {}, "bindings": {
        "calc": {"forge": "f", "project": "ee/calc", "roles": {}, "merger_off": False},
        "app": {"forge": "f", "project": "team/app", "roles": {}}}}))
    roles.chmod(0o600)
    crews = [_crew_record(factory.fy, "repos/ee/calc", "c_1a2b3c4d"),
             _crew_record(factory.fy, "@providers/gitlab/gitlab.example.com/repos/team/app", "c_5e6f7a8b"),
             _crew_record(factory.fy, "@providers/gitlab/gitlab.example.com/repos/group/sub/app", "c_9c0d1e2f")]
    retired = _crew_record(factory.fy, "repos/ee/calc", "c_0000000f", enabled=False, retired_at="2026-11-01T00:00:00Z")
    assert _move(factory, "pause").returncode == 0
    r = _move(factory, "off")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "3 crews paused" in r.stdout and not _health(factory.fy_port)
    stopped, switched, paused = _three(factory, crews)
    assert stopped is True and switched == [("app", True, True), ("calc", True, True)]
    assert "merging and triage off for every repository" in r.stdout
    assert roles.stat().st_mode & 0o777 == 0o600
    assert paused == [(False, "paused by a move (install.sh factory off)")] * 3
    assert all(c.stat().st_mode & 0o777 == 0o600 for c in crews)
    assert json.loads(retired.read_text())["paused_reason"] == ""   # a retired crew is left as it is
    before = _three(factory, crews)
    again = factory.factory("--home", str(factory.fy))
    assert again.returncode == 0, again.stdout + again.stderr
    assert _health(factory.fy_port) and _three(factory, crews) == before


def _launcher_env(fy: Factory, home: Path) -> dict[str, str]:
    """A caller's shell that points everywhere but this factory: another home, another port,
    a PATH without the factory's core and a profile of its own (#384)."""
    other = fy.root / "other-home"
    other.mkdir(exist_ok=True)
    return {"HOME": str(fy.home), "KIROCREW_HOME": str(other), "KIROCREW_PORT": str(_free_port()),
            "KIROCREW_PROFILE": "callers-profile", "PATH": "/usr/bin:/bin"}


def test_the_homes_launcher_reaches_its_own_gateway_whatever_the_callers_shell(factory: Factory) -> None:
    """#384: `install.sh factory` writes <home>/bin/kirocrew, which runs the home's core with
    the home, port and profile the gateway starts with; the closing lines name it."""
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port),
                        env={"KIROCREW_PROFILE": "standalone"})
    assert r.returncode == 0, r.stdout + r.stderr
    launcher = factory.fy / "bin" / "kirocrew"
    assert f"Program: {os.path.realpath(factory.fy)}/bin/kirocrew" in r.stdout, r.stdout
    assert os.access(launcher, os.X_OK) and oct(launcher.stat().st_mode & 0o777) == "0o700"
    assert f"{os.path.realpath(factory.fy)}-core/bin/kirocrew" in launcher.read_text()

    caller = _launcher_env(factory, factory.fy)
    st = subprocess.run([str(launcher), "status"], env=caller, capture_output=True, text=True, timeout=60)
    assert st.returncode == 0 and "is running" in st.stdout, st.stdout + st.stderr
    tok = subprocess.run([str(launcher), "token"], env=caller, capture_output=True, text=True, timeout=60)
    assert f"http://127.0.0.1:{factory.fy_port}/" in tok.stdout, tok.stdout + tok.stderr
    # The call went to the factory home, with its profile, not the caller's.
    calls = (factory.fy / "calls.log").read_text().splitlines()
    assert "status" in calls and "token" in calls, calls
    assert not (factory.root / "other-home" / "calls.log").exists()
    env = json.loads((factory.fy / "gateway-env.json").read_text())
    assert env["KIROCREW_PROFILE"] == "standalone"
    assert "'KIROCREW_PROFILE=standalone'" in launcher.read_text()
    assert "SSH_AUTH_SOCK" not in launcher.read_text()


def test_the_launcher_is_written_with_the_service_file_and_a_restart_keeps_it(factory: Factory) -> None:
    """Review of 96b818c2: the launcher runs with what the service runs. A restart by launchd or
    systemd keeps the service file, so it keeps the launcher too, whatever the restarting
    shell's profile; the purge takes it with the home."""
    r = factory.factory("--home", str(factory.fy), "--port", str(factory.fy_port),
                        env={"KIROCREW_PROFILE": "standalone"})
    assert r.returncode == 0, r.stdout + r.stderr
    launcher = factory.fy / "bin" / "kirocrew"
    written = launcher.read_text()
    r = factory.factory("restart", "--home", str(factory.fy), env={"KIROCREW_PROFILE": "enterprise"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert launcher.read_text() == written and "'KIROCREW_PROFILE=standalone'" in written
    assert factory.uninstall("--home", str(factory.fy), "--purge", "--yes").returncode == 0
    assert not launcher.exists()


def _fy_state_script() -> str:
    """The Python that install.sh's fy_state runs (its heredoc), to call it on a crafted file."""
    text = (Path(__file__).resolve().parents[2] / "install.sh").read_text()
    body = text[text.index("fy_state() {"):]
    return body[body.index("<<'EOF'\n") + len("<<'EOF'\n"):body.index("\nEOF\n")]


def test_the_factory_state_names_no_gateway_wide_switch(tmp_path: Path) -> None:
    """#568: factory.state.json says how the upgrade ended and whether the factory was stopped;
    it carries no triager or merger switch."""
    out = tmp_path / "factory.state.json"
    r = subprocess.run([sys.executable, "-I", "-", str(out), "c" * 12, "", "ok", "running", "", "", ""],
                       input=_fy_state_script(), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    st = json.loads(out.read_text())
    assert (st["result"], st["gateway"], st["stopped"]) == ("ok", "running", None)
    assert "triager" not in st and "merger" not in st


def test_free_ports_are_below_every_ephemeral_range_and_apart_per_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """#467: a port from bind-to-0 is ephemeral and the kernel gives it out again
    (another worker's bind, an outgoing connection) before the test uses it."""
    import sandbox_kit
    seen: dict[str, set[int]] = {}
    for worker in ("gw0", "gw1", "gw7", "gw23"):
        monkeypatch.setenv("PYTEST_XDIST_WORKER", worker)
        monkeypatch.setattr(sandbox_kit, "_next_port", [], raising=False)
        seen[worker] = {_free_port() for _ in range(5)}
        assert len(seen[worker]) == 5, seen[worker]
        assert all(1024 < p < 32768 for p in seen[worker]), seen[worker]
    every = [p for ports in seen.values() for p in ports]
    assert len(every) == len(set(every)), seen

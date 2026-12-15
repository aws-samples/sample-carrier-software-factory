"""The fake desktop install that the factory tests build on (test_factory.py), kept from the
sandbox tests when the sandbox kind of install went (#382).

The fake desktop install of test_desktop.py gets a `kirocrew` stub that keeps
its state in the data home it is run for (KIROCREW_HOME, else ~/.kiro/crew), and
whose `gateway` serves /api/health, the sign-in link and /setup/check on
127.0.0.1:<port> until it gets SIGTERM. Nothing outside tmp_path is touched.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
from pathlib import Path


from gateways import held_dir
from test_app import py_launcher
from test_core_patch import pytestmark  # noqa: F401 - same skip rule
from test_desktop import DesktopInstall

STUB = r'''
import json, os, shutil, signal, socket, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

home = Path(os.environ["HOME"])
data_home = Path(os.environ.get("KIROCREW_HOME") or home / ".kiro" / "crew")
data_home.mkdir(parents=True, exist_ok=True)
state_file = data_home / "state.json"
state = json.loads(state_file.read_text()) if state_file.exists() else {"apps": {}, "trusted": ["other-app"]}
args = sys.argv[1:]
# #490: like the stock core with a profile whose plugins it lacks, every command refuses to
# boot with the profile named in $HOME/stub-refused-profile.
refused = home / "stub-refused-profile"
if refused.exists() and os.environ.get("KIROCREW_PROFILE") == refused.read_text().strip():
    print("Traceback (most recent call last):\n  File \"kirocrew\", line 1, in <module>", file=sys.stderr)
    print("RuntimeError: profile='enterprise' but no 'kirocrew.plugins' entry point is installed; "
          "refusing to boot with open-source defaults (fail-closed)", file=sys.stderr)
    sys.exit(1)
with open(data_home / "calls.log", "a") as f:
    f.write(" ".join(args) + "\n")
port = int(os.environ.get("KIROCREW_PORT") or 5476)

def save():
    state_file.write_text(json.dumps(state))

if args[:1] == ["status"]:
    if "KIROCREW_PORT" not in os.environ:  # the main gateway, as test_core_patch fakes it
        out, rc = home / "gateway-status-out", home / "gateway-status-rc"
        print(out.read_text() if out.exists() else "Kiro Crew gateway is not running.")
        sys.exit(int(rc.read_text()) if rc.exists() else 1)
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except OSError:
        print("Kiro Crew gateway is not running."); sys.exit(1)
    print("Kiro Crew gateway is running."); sys.exit(0)
if args[:1] == ["token"] and (data_home / "token-refused").exists():
    # #574 review: an agent's shell or a sandbox, where the core will not mint a token.
    print("Error: could not verify this process as the local owner (HTTP 403)", file=sys.stderr); sys.exit(1)
elif args[:1] == ["token"]:
    print("Dashboard: http://127.0.0.1:%d/?token=tok-%d" % (port, port))
elif args[:2] == ["setup", "--agent-only"]:
    agents = Path(os.environ["KIRO_HOME"]) / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "kirocrew.json").write_text("{}")
    # Like the real `setup` (ensure_kirocrew_on_path(claim_existing=True)): it
    # takes ~/.local/bin/kirocrew for the core it runs from.
    link = home / ".local" / "bin" / "kirocrew"
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(sys.argv[0])
elif args[:1] == ["gateway"]:
    # #489: held while it runs, so the test's stop knows this pid is still this gateway.
    import fcntl
    Path(GATEWAYS).mkdir(parents=True, exist_ok=True)
    held = open(Path(GATEWAYS) / str(os.getpid()), "w")
    fcntl.flock(held, fcntl.LOCK_EX)
    port = int(args[args.index("--port") + 1])
    (data_home / "gateway-env.json").write_text(json.dumps(dict(os.environ)))
    # A gateway's own output may name a sign-in link.
    print("Dashboard: http://127.0.0.1:%d/?token=tok-%d" % (port, port), flush=True)
    # Like the core's first-run setup: an empty or broken slot is filled.
    link = home / ".local" / "bin" / "kirocrew"
    # Like ensure_kirocrew_on_path: nothing to do when `kirocrew` on PATH is this one.
    on_path = shutil.which("kirocrew")
    if on_path and os.path.realpath(on_path) == os.path.realpath(sys.argv[0]):
        pass
    elif not link.exists():
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.is_symlink():
            link.unlink()
        link.symlink_to(sys.argv[0])
    bind = "0.0.0.0" if (home / "stub-bind-all").exists() else "127.0.0.1"

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/api/health":
                body = b'{"ok": true}'
            elif self.path.startswith("/?token="):
                body = b"signed in"
            elif self.path == "/api/apps/issue-radar-ee/setup/check" and (data_home / "setup-check.json").exists():
                body = (data_home / "setup-check.json").read_bytes()  # a test's own answer (#233)
            elif self.path == "/api/apps/issue-radar-ee/setup/check":
                self.log_gw("check")
                body = json.dumps({"ok": False, "core": {"version": "0.12.0"},
                                   "problems": [{"code": "no_binding", "message": "bind a repository"}]}).encode()
            elif self.path.split("?")[0] == "/api/apps/issue-radar-ee/gateway" and not (data_home / "gw-no-route").exists():
                out = self.gateway(count=True)
                # #574: while stopped, or asked with ?running=1, `running` names what runs:
                # gw-running-now holds it ({"crews": [...], "steps": [...]}).
                now = data_home / "gw-running-now"
                if (out["stopped"] or self.path.endswith("?running=1")) and now.exists():
                    out["running"] = json.loads(now.read_text())
                body = json.dumps(out).encode()
            else:
                self.send_response(404); self.end_headers(); return
            self.send_response(200); self.end_headers(); self.wfile.write(body)

        # GET and PUT /gateway as the radar's ee_gateway answers them (#166): the Stop keys
        # live in the app's switch file; gw-finishing holds how many still run (each GET
        # counts one down), gw-no-stop makes Stop and Resume a 400 as before #166, gw-no-resume
        # only Resume, and
        # gw.log keeps, in order, each GET /setup/check and each PUT with the gateway's pid.
        def log_gw(self, req, body=None):
            with open(data_home / "gw.log", "a") as log:
                log.write(json.dumps({"req": req, "pid": os.getpid(), "body": body}) + "\n")

        def switches(self):
            return data_home / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"

        def write_switches(self, f, doc):
            # A new file renamed over the old one: a test polling the file never reads it half
            # written (review of !413: ee-install read it empty once).
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
            os.replace(tmp, f)

        def gateway(self, count=False):
            f = self.switches()
            doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
            fin = data_home / "gw-finishing"
            n = int(fin.read_text()) if fin.exists() else 0
            if count and n > 0:
                fin.write_text(str(n - 1))
            return {"triager": doc.get("triager", True), "merger": doc.get("merger", True),
                    "stopped": "stopped" in doc, "stopped_by": doc.get("stopped_by"),
                    "stopped_at": doc.get("stopped_at"), "finishing": n,
                    # #393: the Drain keys, never with the Stop keys
                    "draining": "draining" in doc, "draining_by": doc.get("draining_by"),
                    "draining_at": doc.get("draining_at")}

        def do_PUT(self):
            if self.path != "/api/apps/issue-radar-ee/gateway" or (data_home / "gw-no-route").exists():
                self.send_response(404); self.end_headers(); return
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = json.loads(raw)
            self.log_gw("put", body)
            if body.get("draining") is True and "stopped" not in body:
                if (data_home / "gw-no-drain").exists():  # a release that refuses Drain
                    self.send_response(400); self.end_headers(); return
                import getpass, time
                f = self.switches()
                doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
                if "stopped" in doc:
                    self.send_response(409); self.end_headers(); return
                doc.setdefault("draining", True)
                doc.setdefault("draining_by", f"{getpass.getuser()} via {body.get('via') or 'dashboard'}")
                doc.setdefault("draining_at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
                f.parent.mkdir(parents=True, exist_ok=True)
                self.write_switches(f, doc)
                out = json.dumps(self.gateway()).encode()
                self.send_response(200); self.end_headers(); self.wfile.write(out); return
            if "stopped" not in body or (data_home / "gw-no-stop").exists() \
                    or (body["stopped"] is False and (data_home / "gw-no-resume").exists()):
                self.send_response(400); self.end_headers(); return
            f = self.switches()
            doc = json.loads(f.read_text()) if f.exists() else {"version": 1}
            for k in ("draining", "draining_by", "draining_at"):  # Stop and Resume both end a drain
                doc.pop(k, None)
            if body["stopped"] and "stopped" not in doc:
                import getpass, time
                # gw-stop-race: a person presses Stop in the dashboard just before this one, so
                # the gateway keeps theirs (a Stop over a Stop keeps the first record).
                who = "bob via dashboard" if (data_home / "gw-stop-race").exists() \
                    else f"{getpass.getuser()} via {body.get('via') or 'dashboard'}"
                doc.update(stopped=True, stopped_by=who, stopped_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            elif not body["stopped"]:
                for k in ("stopped", "stopped_by", "stopped_at"):
                    doc.pop(k, None)
            f.parent.mkdir(parents=True, exist_ok=True)
            self.write_switches(f, doc)
            extra = {}
            if body.get("hard"):
                # #313: Hard stop ends what runs: gw-running holds the crews it names (`ended`),
                # gw-after-hard how many still run after it (0 when the file is not there).
                running, after = data_home / "gw-running", data_home / "gw-after-hard"
                # gw-hard-not-done: a core without the stop function, as before #166's Hard stop.
                if (data_home / "gw-hard-not-done").exists():
                    extra = {"hard_done": False, "ended": []}
                    running, after = data_home / "gw-no-such-file", data_home / "gw-finishing"
                else:
                    extra = {"hard_done": True, "ended": json.loads(running.read_text()) if running.exists() else []}
                (data_home / "gw-finishing").write_text(after.read_text() if after.exists() else "0")
            out = json.dumps({**self.gateway(), **extra}).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(out)

    srv = HTTPServer((bind, port), H)
    signal.signal(signal.SIGTERM, lambda *a: os._exit(0))
    srv.serve_forever()
elif args[:2] == ["config", "get"]:
    local = data_home / "config.local.json"
    if args[2:3] == ["agent.apps_trusted_local"] and local.exists() and args[2] in json.loads(local.read_text()):
        print(json.dumps(json.loads(local.read_text())[args[2]]))  # a local value wins, as in the core
    elif args[2:3] in (["agent.apps_trusted_local"], ["skills.extra_paths"]):  # skills: #299
        print(state.get("config", {}).get(args[2], "[]"))
    elif args[2] != "agent.apps_trusted" and args[2] in state.get("config", {}):
        print(state["config"][args[2]])  # a value set before, as the core answers it
    else:
        print(json.dumps(state["trusted"]))
elif args[:2] == ["config", "set"] and (data_home / "stub-config-set-fails").exists():
    sys.exit(1)  # #382 review: a step of the install that fails with no `|| die` after it
elif args[:2] == ["config", "set"]:
    if args[2] == "agent.apps_trusted":
        state["trusted"] = json.loads(args[3])
    else:
        state.setdefault("config", {})[args[2]] = args[3]
    save()
elif args[:2] == ["app", "list"]:
    if not state["apps"]:
        print("No apps installed.")
    else:
        # Kiro Crew 0.12.1 prints a DISPLAY NAME column last, with spaces in it (#263); a file
        # app-list-plain in HOME gives the older list without it.
        plain = (home / "app-list-plain").exists()
        print("NAME VERSION STATUS" if plain else "NAME                      VERSION    STATUS     DISPLAY NAME")
        for n, a in state["apps"].items():
            status = "enabled" if a["enabled"] else "disabled"
            print(n, "0.1.0", status) if plain else print(f"{n:<25} 0.1.0      {status:<10} {n.replace('-', ' ').title()}")
elif args[:2] == ["app", "install"]:
    src = Path(args[2]); name = json.loads((src / "app.json").read_text())["name"]
    if name in state["trusted"]:
        print("execution trust predates repository binding", file=sys.stderr); sys.exit(1)
    dest = data_home / "apps" / name
    # Like the real core (checked on v0.12.0): what an uninstall left in data/ stays.
    for p in list(dest.iterdir()) if dest.is_dir() else []:
        if p.name != "data":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
    (dest / "data").mkdir(exist_ok=True)
    state["apps"][name] = {"enabled": False}; save()
elif args[:2] == ["app", "uninstall"]:
    if "--purge-data" in args:
        print("the sandbox must never purge the app's data", file=sys.stderr); sys.exit(1)
    dest = data_home / "apps" / args[-1]
    for p in list(dest.iterdir()):
        if p.name != "data":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    state["apps"].pop(args[-1]); save()
elif args[:2] in (["app", "enable"], ["app", "disable"]):
    state["apps"][args[2]]["enabled"] = args[1] == "enable"; save()
'''


LAUNCHCTL = r'''
"""Stands in for macOS's launchctl (#62): bootstrap runs the agent's command in
a new session, as launchd does; bootout ends it; print answers by label. The
jobs are kept in <HOME>/launchd.json. No restart (KeepAlive) is done."""
import json, os, plistlib, signal, subprocess, sys, time
from pathlib import Path

home = Path(os.environ["HOME"])
db = home / "launchd.json"
jobs = json.loads(db.read_text()) if db.exists() else {}
args = sys.argv[1:]
with open(home / "launchctl.log", "a") as f:
    f.write(" ".join(args) + "\n")

def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

if args[:1] == ["bootstrap"]:
    plist = plistlib.loads(Path(args[2]).read_bytes())
    label = plist["Label"]
    if label in jobs:
        print("Bootstrap failed: 5: Input/output error", file=sys.stderr); sys.exit(5)
    env = {**plist.get("EnvironmentVariables", {}), "HOME": str(home), "USER": os.environ.get("USER", ""),
           "LOGNAME": os.environ.get("USER", ""), "TMPDIR": str(home / "launchd-tmp") + "/"}
    (home / "launchd-tmp").mkdir(exist_ok=True)
    p = subprocess.Popen(plist["ProgramArguments"], cwd="/", env=env, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    jobs[label] = {"pid": p.pid, "plist": args[2], "keepalive": plist.get("KeepAlive"), "runatload": plist.get("RunAtLoad")}
elif args[:1] == ["bootout"]:
    label = args[1].rsplit("/", 1)[1]
    job = jobs.pop(label, None)
    if job is None:
        print("Boot-out failed: 3: No such process", file=sys.stderr); sys.exit(3)
    pid = job["pid"]
    if alive(pid):
        os.kill(pid, signal.SIGTERM)
        for _ in range(50):
            try:
                if os.waitpid(pid, os.WNOHANG)[0]:
                    break
            except ChildProcessError:
                if not alive(pid):
                    break
            time.sleep(0.1)
    try:
        os.killpg(pid, signal.SIGKILL)  # what launchd does to the job's group once it exits
    except OSError:
        pass
elif args[:1] == ["print"] and args[1].count("/") == 1:
    print("gui/%d = {" % os.getuid())  # the user's login session is there
    sys.exit(0)
elif args[:1] == ["print"]:
    label = args[1].rsplit("/", 1)[1]
    if label not in jobs:
        print("Could not find service", file=sys.stderr); sys.exit(113)
    print(json.dumps(jobs[label]))
    sys.exit(0)
else:
    print("launchctl stand-in: not handled: " + " ".join(args), file=sys.stderr); sys.exit(64)
db.write_text(json.dumps(jobs))
'''


# #467: a port taken from the kernel (bind to 0) is an ephemeral one, and it is
# free only until the socket closes: the kernel hands the same port to the next
# bind to 0 or the next outgoing connection, in any xdist worker. So ports come
# from below every ephemeral range (Linux 32768+, macOS 49152+), from a block of
# their own per worker, and each is still checked by a bind before it is given.
PORT_BASE, PORT_BLOCK = 20000, 500
_next_port: list[int] = []


def _worker_index() -> int:
    worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
    return int(worker[2:]) if worker[:2] == "gw" and worker[2:].isdigit() else 0


def _free_port() -> int:
    first = PORT_BASE + (_worker_index() % 24) * PORT_BLOCK
    if not _next_port:
        _next_port.append(0)
    for _ in range(PORT_BLOCK):
        port = first + _next_port[0] % PORT_BLOCK
        _next_port[0] += 1
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise RuntimeError(f"no free port in {first}-{first + PORT_BLOCK - 1}")


def _tree(p: Path) -> dict[str, str]:
    if p.is_file():
        return {".": hashlib.sha256(p.read_bytes()).hexdigest()}
    return {
        str(f.relative_to(p)): hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else "dir"
        for f in sorted(p.rglob("*"))
    } if p.exists() else {}


class Sandbox(DesktopInstall):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        stub = self.venv / "bin" / "kirocrew"
        self.gateways = held_dir(root)
        stub.write_text(py_launcher(f"GATEWAYS = {str(self.gateways)!r}\n" + STUB))
        main = self.home / ".kiro" / "crew"
        (main / "apps" / "other-app").mkdir(parents=True)
        (main / "config.json").write_text('{"agent": {"apps_trusted": ["other-app"]}}')
        (self.home / ".zprofile").write_text('export PATH="/opt/homebrew/bin:$PATH"\n')
        (self.home / ".issue-radar-ee" / "bin").mkdir(parents=True)
        (self.home / ".issue-radar-ee" / "bin" / "ee-shim").write_text("main gateway's shim\n")
        # The user's own `kirocrew` command points at another install.
        (self.home / "other-kirocrew").write_text("#!/bin/sh\n")
        (self.home / ".local" / "bin" / "kirocrew").symlink_to(self.home / "other-kirocrew")
        self.sb = self.home / "ir-ee-sandbox"
        self.port = _free_port()
        # macOS runs the sandbox under launchd: never the real one in a test.
        fake = root / "fake-launchctl"
        fake.mkdir()
        (fake / "launchctl").write_text(f"#!{sys.executable}\n{LAUNCHCTL}")
        (fake / "launchctl").chmod(0o755)
        self.path = f"{fake}:{self.path}"

    def main_files(self) -> dict[str, dict[str, str]]:
        files = {name: _tree(self.home / name) for name in (".kiro/crew", ".zprofile", ".issue-radar-ee/bin")}
        files["kirocrew link"] = {".": os.readlink(self.home / ".local" / "bin" / "kirocrew")}
        return files

    def run(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        # ~/.local/bin/kirocrew is the user's other install: name the desktop core.
        return self.sh_env({"KIROCREW_CORE": str(self.venv), **(env or {})}, "sandbox", *args)

    def gateway_env(self) -> dict[str, str]:
        return json.loads((self.sb / "gateway-env.json").read_text())

    def pid(self) -> int:
        return int((self.sb / "sandbox.pid").read_text().splitlines()[0])

    def sandbox_state(self) -> dict:
        return json.loads((self.sb / "state.json").read_text())


# ------------------------------------------------------------ --autostart (#51)


def _system(sb: Sandbox, name: str) -> None:
    """install.sh asks `uname -s` which system this is; the tests answer for it."""
    fake = sb.home.parent / f"uname-{name}"
    fake.mkdir(exist_ok=True)
    (fake / "uname").write_text(f'#!/bin/sh\n[ "$1" = -s ] && echo {name} || /usr/bin/uname "$@"\n')
    (fake / "uname").chmod(0o755)
    sb.path = f"{fake}:{sb.path}"


# ------------------------------------------------------------ upgrade from another gateway (#62)



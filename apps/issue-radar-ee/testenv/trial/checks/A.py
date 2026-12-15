"""The checks of operation A, create the factory gateway (``docs/designs/lifecycle-stand.md``,
"The checks", the table "Operation A"; the Done when of A in ``docs/designs/factory-lifecycle.md``).

    check.sh A --factory-home <the factory gateway's home> --factory-port <its port>
               --gateway <E2E_ROOT of the trial own gateway> --ee-dir <the unpacked EE zip>

The factory gateway runs on this machine under the trial own gateway's HOME
(``<E2E_ROOT>/home``; this HOME without ``--gateway``). Every command for it runs as ``gw()``
runs ``install.sh``: ``env -i`` with that HOME, the factory core's ``bin`` first on PATH,
``KIROCREW_HOME``, ``KIROCREW_PORT``, ``KIROCREW_VENV`` and ``KIRO_HOME`` (``install.sh``'s
``sb_env``). EE's routes are read with a dashboard link of the factory core's own
``kirocrew token`` (``C.Gateway``). it#a2 restarts the gateway through its login service.
Standard library only.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import time
import urllib.parse
from pathlib import Path

import C
import step
from host import Host
from move import cksum

CHECKS = [
    ("it#a1", "a factory gateway answers on its own port, with its own home and core",
     "the marks of install.sh factory, its port answers for its home, apart from the trial own gateway"),
    ("it#a2", "its login service is registered and restarts it",
     "launchctl or systemctl --user knows it; it answers again after a restart, no crew left paused"),
    ("it#a3", "the factory's skills and Factory Costs are in it",
     "<data>/package with skills/kirocrew-factory; issue-radar-ee and factory-costs enabled"),
    ("it#a4", "its kiro-cli answers whoami", "kiro-cli whoami exits 0 in its environment"),
    ("it#a5", "install.sh check there reports no problem but no_binding",
     "setup check ran; its only problem is no_binding"),
    ("it#a6", "ee-config gateway there shows merges: 0 repositories (#568)", "merges: 0 repositories"),
]

RESTART_WAIT = 120          # seconds for the gateway to answer again after its service restarts it
ONLY_PROBLEM = {"no_binding"}   # A makes no binding (install-gw.sh expects the same)
APP = "issue-radar-ee"
# kiro-cli whoami with KIRO_API_KEY from the .env file $1 when it has one; $2 is kiro-cli.
KEY_SH = r"""k=$(sed -n 's/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}KIRO_API_KEY=//p' "$1" 2>/dev/null | tail -1)
k=${k#[\"\']}; k=${k%[\"\']}
[ -z "$k" ] || export KIRO_API_KEY="$k"
unset k
exec "$2" whoami
"""


def wait_secs() -> float:
    over = os.environ.get("TRIAL_WAIT_SECS", "")
    return float(over) if re.fullmatch(r"\d+(\.\d+)?", over) else float(RESTART_WAIT)


class A:
    def __init__(self, ctx):
        o = getattr(ctx, "opts", {}) or {}
        self.ctx = ctx
        self.here = Host(None, ctx.run)
        homes, ports = list(ctx.factory_homes), list(ctx.factory_ports)
        self.home = str(homes[0]) if homes else ""
        self.port = int(ports[0]) if ports else 0
        self.own = Path(ctx.gateways[0]) if ctx.gateways else None
        self.user_home = str(self.own / "home") if self.own else os.path.expanduser("~")
        self.ee_dir = o.get("ee-dir") or ""
        self.gw = C.Gateway(self.home, self.port, ctx.run, "factory") if self.home else None
        self._sys = ""

    def need(self) -> str | None:
        missing = [f for f, v in (("--factory-home", self.home), ("--factory-port", self.port),
                                  ("--ee-dir", self.ee_dir)) if not v]
        if len(self.ctx.factory_homes) > 1 or len(self.ctx.factory_ports) > 1:
            return "operation A checks one factory gateway: one --factory-home and one --factory-port"
        return f"not given: {', '.join(missing)}" if missing else None

    @property
    def data(self) -> str:
        return f"{self.home}/apps/{APP}/data"

    def env(self) -> list[str]:
        h = self.home
        return ["env", "-i", f"HOME={self.user_home}", f"USER={os.environ.get('USER', '')}",
                f"PATH={h}-core/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin",
                f"KIROCREW_HOME={h}", f"KIROCREW_PORT={self.port}", f"KIROCREW_VENV={h}-core",
                f"KIRO_HOME={h}/kiro", "KIRO_NO_AUTO_UPDATE=1"]

    def system(self) -> str:
        if not self._sys:
            self._sys = self.here.sh(["uname", "-s"])[1].strip()
        return self._sys

    def label(self) -> str:
        return f"issue-radar-ee.factory.{cksum(self.home)}"

    def unit(self) -> str:
        return f"issue-radar-ee-factory-{cksum(self.home)}.service"

    def registered(self) -> tuple[bool, str]:
        if self.system() == "Darwin":
            rc, _ = self.here.sh(["launchctl", "print", f"gui/{os.getuid()}/{self.label()}"])
            return rc == 0, self.label()
        rc, _ = self.here.sh(["systemctl", "--user", "is-enabled", "--quiet", self.unit()])
        unit_file = f"{self.user_home}/.config/systemd/user/{self.unit()}"
        return rc == 0 and self.here.exists(unit_file), self.unit()

    def restart(self) -> tuple[int, str]:
        if self.system() == "Darwin":
            return self.here.sh(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{self.label()}"])
        return self.here.sh(["systemctl", "--user", "restart", self.unit()])

    def held_crews(self) -> set[str]:
        """Crews of every bound repository that are paused or wait on an approval (#51)."""
        bindings = (self._get("/bindings") or {}).get("bindings") or []
        forges = (self._get("/forges") or {}).get("forges") or {}
        held = set()
        for b in bindings:
            owner, _, repo = str(b.get("project") or "").partition("/")
            f = forges.get(b.get("forge")) or {}
            q = urllib.parse.urlencode({"owner": owner, "repo": repo, "provider": f.get("kind") or "",
                                        "host": f.get("host") or ""})
            for c in (self._get(f"/crews?{q}") or {}).get("crews") or []:
                if c.get("status") in ("paused", "awaiting_approval"):
                    held.add(f"{b.get('id')}/{c.get('id')} ({c.get('status')})")
        return held

    def _get(self, path: str) -> object:
        status, body = self.gw.api(path)
        if status != 200:
            raise RuntimeError(f"GET {path} on the factory gateway answered HTTP {status}")
        return body


def _own_port(own: Path) -> int | None:
    """The trial own gateway's port: dashboard.url of its config.json (install.sh own_port)."""
    p = own / "home" / ".kiro" / "crew" / "config.json"
    m = re.search(r'"url"\s*:\s*"https?://(?:localhost|127\.0\.0\.1|\[::1\]):(\d+)', p.read_text() if p.exists() else "")
    return int(m.group(1)) if m else None


def _inside(path: str, root: Path) -> bool:
    p, r = os.path.realpath(path), os.path.realpath(root)
    return p == r or p.startswith(r + os.sep)


# ---------------------------------------------------------------- the checks

def a1(a: A) -> tuple[str, str]:
    bad = []
    if not Path(a.home, ".ir-ee-factory").exists():
        bad.append(f"{a.home} has no .ir-ee-factory mark")
    if not Path(f"{a.home}-core", ".ir-ee-factory-core").exists():
        bad.append(f"no core of its own ({a.home}-core/.ir-ee-factory-core)")
    if not a.gw.answers():
        bad.append(f"nothing answers on port {a.port}")
    else:
        status, body = a.gw.api("/gateway")
        where = str((body or {}).get("file") or "") if isinstance(body, dict) else ""
        if status != 200 or not where.startswith(a.data):
            bad.append(f"the gateway on port {a.port} is not the one of {a.home} ({status}, file {where or '?'})")
    if a.own is None:
        bad.append("no --gateway: cannot tell it apart from the trial own gateway")
    else:
        crew, venv = a.own / "home" / ".kiro" / "crew", a.own / "home" / ".kiro" / "crew-venv"
        if _inside(a.home, crew):
            bad.append(f"its home is the trial own gateway's ({crew})")
        if _inside(f"{a.home}-core", venv):
            bad.append("its core is the trial own gateway's venv")
        own_port = _own_port(a.own)
        if own_port == a.port:
            bad.append(f"port {a.port} is the trial own gateway's")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{a.home} with {a.home}-core answers on port {a.port}, apart from the trial own gateway"


def a2(a: A) -> tuple[str, str]:
    ok, name = a.registered()
    if not ok:
        return "mismatch", f"its login service {name} is not registered ({a.system()})"
    before = a.held_crews()
    rc, out = a.restart()
    if rc != 0:
        return "mismatch", f"restarting {name} failed (exit {rc}): {out.strip()[:200]}"
    end = time.monotonic() + wait_secs()
    time.sleep(min(2.0, wait_secs()))
    while not a.gw.answers() and time.monotonic() < end:
        time.sleep(2)
    a.gw = C.Gateway(a.home, a.port, a.ctx.run, "factory")      # a new session after the restart
    if not a.gw.answers():
        return "mismatch", f"nothing answers on port {a.port} {int(wait_secs())} s after {name} restarted it"
    status, _ = a.gw.api("/gateway")
    if status != 200:
        return "mismatch", f"after the restart GET /gateway answered HTTP {status}"
    left = sorted(a.held_crews() - before)
    if left:
        return "mismatch", f"crews left held after the restart: {', '.join(left[:5])}"
    return "ok", f"{name} registered; the gateway answered again after a restart; no crew left held"


def a3(a: A) -> tuple[str, str]:
    bad = []
    pkg = Path(a.data, "package")
    for rel in ("COMMIT", "skills/kirocrew-factory/SKILL.md"):
        if not (pkg / rel).exists():
            bad.append(f"no {pkg / rel}")
    rc, out = a.here.sh([*a.env(), "kirocrew", "app", "list"])
    status = {}
    for line in out.splitlines()[1:] if rc == 0 else []:
        parts = line.split()
        if len(parts) >= 3:
            status[parts[0]] = parts[2]
    if rc != 0:
        bad.append(f"kirocrew app list exit {rc}")
    else:
        for app in (APP, "factory-costs"):
            if status.get(app) != "enabled":
                bad.append(f"{app} is {status.get(app) or 'not installed'}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", "the installer's skills in data/package; issue-radar-ee and factory-costs enabled"


def _kiro_cli(a: A) -> str:
    for d in (f"{a.user_home}/.local/bin", f"{Path.home()}/.local/bin"):
        if Path(d, "kiro-cli").exists():
            return f"{d}/kiro-cli"
    return shutil.which("kiro-cli") or "kiro-cli"


def a4(a: A) -> tuple[str, str]:
    # The Kiro key trial-kiro-key.sh put into <home>/.env, as the gateway reads it. The shell
    # reads it there, so the value is in no command line, record or saved output.
    rc, out = a.here.sh([*a.env(), "bash", "-c", KEY_SH, "whoami", f"{a.home}/.env", _kiro_cli(a)])
    if rc != 0 or not out.strip():
        return "mismatch", f"kiro-cli whoami exit {rc}: {out.strip()[:200] or 'no answer'}"
    return "ok", "kiro-cli whoami answers"


def a5(a: A) -> tuple[str, str]:
    rc, out = a.here.sh([*a.env(), "bash", f"{a.ee_dir}/install.sh", "check"], timeout=300)
    lines = out.splitlines()
    ran = [i for i, ln in enumerate(lines) if ln.startswith("setup check: ")]
    if not ran:
        return "mismatch", f"install.sh check did not reach the gateway (exit {rc}): {out.strip()[-200:]}"
    problems = {m.group(1) for ln in lines[ran[0] + 1:] if (m := re.match(r"^  ([a-z_]+): ", ln))}
    other = sorted(problems - ONLY_PROBLEM)
    if other or rc not in (0, 3) or (rc == 3 and not problems):
        return "mismatch", f"install.sh check exit {rc}, problems: {', '.join(other) or 'none named'}"
    return "ok", f"install.sh check: {', '.join(sorted(problems)) or 'no problem'}"


def a6(a: A) -> tuple[str, str]:
    rc, out = a.here.sh([*a.env(), "bash", f"{a.ee_dir}/bin/ee-config", "gateway",
                         "--home", a.home, "--port", str(a.port)])
    lines = {ln.strip() for ln in out.splitlines()}
    # #568: no gateway-wide switch; a fresh home merges no repository.
    bad = [f"ee-config gateway does not say {w!r}" for w in ("merges: 0 repositories",) if w not in lines]
    if rc != 0:
        bad.insert(0, f"ee-config gateway exit {rc}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", "merges: 0 repositories"


def run(ctx) -> None:
    a = A(ctx)
    expected = {cid: exp for cid, _, exp in CHECKS}
    why = a.need()
    for cid, fn in (("it#a1", a1), ("it#a3", a3), ("it#a4", a4), ("it#a5", a5), ("it#a6", a6), ("it#a2", a2)):
        if why:
            step.log(ctx.run, cid, "blocked", expected[cid], why)
            continue
        try:
            status, actual = fn(a)
        except (RuntimeError, ValueError, OSError) as e:
            status, actual = "blocked", str(e)
        except Exception as e:  # noqa: BLE001 - its record stays not_checked; the others still run
            print(f"{cid} died: {e.__class__.__name__}: {e}", file=sys.stderr)
            continue
        step.log(ctx.run, cid, status, expected[cid], actual)

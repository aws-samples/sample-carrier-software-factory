"""The factory homes of this machine, read the way the bash carrier reads them.

A *factory home* is a line of ``~/.issue-radar-ee/factories`` (``<home> <port>``) whose folder
carries ``.ir-ee-factory``. A *home not yet converted* is a home of the old sandbox kind
(``.ir-ee-sandbox`` and no ``.ir-ee-factory``), found in that file or at the sandbox's default
home ``~/ir-ee-sandbox`` (``docs/designs/carrier-by-uv.md``, section 13).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path

FACTORY_MARK = ".ir-ee-factory"
SANDBOX_MARK = ".ir-ee-sandbox"
FACTORY = "factory"
NOT_CONVERTED = "not-converted"


@dataclass(frozen=True)
class Home:
    path: str
    port: int | None
    kind: str

    @property
    def name(self) -> str:
        return os.path.basename(self.path.rstrip("/"))


def registry() -> Path:
    return Path.home() / ".issue-radar-ee" / "factories"


def _resolved(path: str) -> str:
    try:
        return os.path.realpath(path)
    except OSError:
        return path


def _kind(path: str) -> str | None:
    p = Path(path)
    if (p / FACTORY_MARK).is_file():
        return FACTORY
    if (p / SANDBOX_MARK).is_file():
        return NOT_CONVERTED
    return None


def homes() -> list[Home]:
    """Every factory home and every home not yet converted, in the file's order."""
    found: list[Home] = []
    seen: set[str] = set()
    reg = registry()
    lines = reg.read_text().splitlines() if reg.is_file() else []
    for line in lines:
        parts = line.split()
        if not parts:
            continue
        path = parts[0]
        port = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        kind = _kind(path)
        if kind is None or _resolved(path) in seen:
            continue
        seen.add(_resolved(path))
        found.append(Home(path, port, kind))
    default = str(Path.home() / "ir-ee-sandbox")
    if _kind(default) == NOT_CONVERTED and _resolved(default) not in seen:
        found.append(Home(default, None, NOT_CONVERTED))
    return found


def find(want: str) -> Home | None:
    """The home a verb's NAME names: a folder name, or the home itself."""
    if "/" in want:
        target = _resolved(want)
        return next((h for h in homes() if _resolved(h.path) == target), None)
    named = [h for h in homes() if h.name == want]
    return named[0] if len(named) == 1 else None


def release_of(home: Home) -> str:
    """The home's TAG, as `carrier` prints it (the bash `release_of`)."""
    pkg = Path(home.path) / "apps" / "issue-radar-ee" / "data" / "package"
    for name, fmt in (("TAG", "{}"), ("COMMIT", "commit {}")):
        f = pkg / name
        if f.is_file() and f.stat().st_size:
            first = f.read_text().splitlines()[0].strip()
            return fmt.format(first[:12] if name == "COMMIT" else first)
    return "unknown"


def has_channel(home: Home) -> bool:
    """#692: whether the home's package folder names a release channel (its ``CHANNEL`` file,
    which ``assemble`` writes from ``factory.yml``'s ``release_channel``). A gateway keeps the
    channel it was installed with; the first release on GitHub has none."""
    f = Path(home.path) / "apps" / "issue-radar-ee" / "data" / "package" / "CHANNEL"
    try:
        return bool(f.read_text().strip())
    except (OSError, UnicodeDecodeError):
        return False


def caller_env() -> dict[str, str]:
    """The caller's environment with nothing of its own Kiro Crew (#490): no ``KIROCREW_*`` at
    all. A terminal of the person's own Kiro Crew exports its home, port, core and profile, and
    a factory home's commands must take none of them (install.sh takes the home's own)."""
    return {k: v for k, v in os.environ.items() if not k.startswith("KIROCREW_")}


def _gateway_env(home: Home) -> dict[str, str]:
    """The caller's environment without its own gateway, with the home's launcher first."""
    env = caller_env()
    env["PATH"] = os.pathsep.join([f"{home.path}/bin", f"{home.path}-core/bin", env.get("PATH", "")])
    return env


def launcher(home: Home) -> Path:
    return Path(home.path) / "bin" / "kirocrew"


def running(home: Home) -> bool:
    """Its launcher answers (`<home>/bin/kirocrew status` exits 0); a home written before the
    launcher (#384) is asked on its port, as the bash carrier does."""
    lau = launcher(home)
    if os.access(lau, os.X_OK):
        try:
            r = subprocess.run([str(lau), "status"], capture_output=True, timeout=20, env=_gateway_env(home))
        except (OSError, subprocess.TimeoutExpired):
            return False
        return r.returncode == 0
    if home.port is None:
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{home.port}/api/health", timeout=3) as resp:
            if not 200 <= resp.status < 300:
                return False
            body = resp.read(4096)
    except (OSError, ValueError):
        return False
    return answers_as(home, body)


def answers_as(home: Home, body: bytes) -> bool:
    """#758: whether a gateway's /api/health answer is the one of this home, as `gateway_of` of
    the bash carrier reads it: its `gateway_id` is the one in `<home>/gateway_id`. An answer with
    no id (a core from before gateway ids) counts as the home's."""
    try:
        gid = json.loads(body).get("gateway_id")
    except (ValueError, AttributeError):
        return True
    if not isinstance(gid, str) or not re.fullmatch(r"[0-9a-f]{32}", gid):
        return True
    try:
        mine = (Path(home.path) / "gateway_id").read_text(encoding="utf-8")[:64].strip()
    except OSError:
        return False
    return gid == mine


def _ee_config(home: Home, *args: str) -> str | None:
    exe = os.environ.get("IR_EE_CONFIG") or f"{home.path}/apps/issue-radar-ee/bin/ee-config"
    try:
        r = subprocess.run(["bash", exe, *args, "--home", home.path], capture_output=True, text=True,
                           timeout=60, env=_gateway_env(home))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def merges(home: Home) -> int | None:
    """How many repositories the gateway merges, from the `merges: <n> repositories` line of
    `ee-config gateway` (#568), or None when not read or `merges: unknown`."""
    out = _ee_config(home, "gateway")
    if out is None:
        return None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "merges:":
            return int(parts[1]) if parts[1].isdigit() else None
    return None


def what_runs(home: Home) -> list[str]:
    """#575: the `finishing:` and `running:` lines of `ee-config gateway`: how many crew turns and
    steps run now, and which. Said before a `--force` cuts them; empty when not read."""
    out = _ee_config(home, "gateway", "--running")   # names them; an older ee-config refuses it
    if out is None:
        out = _ee_config(home, "gateway")
    if out is None:
        return []
    return [ln for ln in out.splitlines() if ln.startswith(("finishing: ", "running: "))]


def repositories(home: Home) -> list[str] | None:
    """Each binding's own `project:` from `ee-config export` (two spaces, as the bash reads it:
    not a tracker's `project:` under it), or None when not read."""
    out = _ee_config(home, "export")
    if out is None:
        return None
    repos: list[str] = []
    in_bindings = False
    for line in out.splitlines():
        if line.startswith("bindings:"):
            in_bindings = True
            continue
        if line and line[0] not in " #-":
            in_bindings = False
        if in_bindings and line.startswith("  project: "):
            repos.append(line.split(None, 1)[1].strip())
    return repos


def conversion_line(home: Home, ee: "Path | None" = None) -> str:
    """The line that names the command converting this home (#382).

    `carrier` does not hold that command's name (section 13): it runs `install.sh factory
    upgrade --home <home>` of the release it carries, which refuses such a home and names the
    command, and returns that refusal's last line. Until a release is carried (step 3), the EE
    folder is the one `CARRIER_EE` names; without one, the line says where the command is.
    *ee*: the carried bundle's EE folder, as `carrier upgrade` has it after its checks (step 6)."""
    folder = str(ee) if ee is not None else os.environ.get("CARRIER_EE", "")
    script = Path(folder) / "install.sh" if folder else None
    if script is None or not script.is_file():
        return "Convert it with the command install.sh factory upgrade names for this home (#382)."
    try:
        r = subprocess.run(["bash", str(script), "factory", "upgrade", "--home", home.path],
                           capture_output=True, text=True, timeout=120, env=_gateway_env(home))
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"install.sh factory upgrade could not be run here ({e.__class__.__name__})."
    lines = [ln.strip() for ln in (r.stderr + "\n" + r.stdout).splitlines() if ln.strip()]
    if r.returncode == 0 or not lines:
        return "install.sh factory upgrade did not refuse this home; run it yourself and read what it says."
    return lines[-1]

"""The common checks of every life-cycle trial (``docs/designs/lifecycle-stand.md``,
"The checks"): it#k1 no key leaked, it#k2 the operator's real own gateway is unchanged,
it#k3 nothing the trial made is left, it#k4 the pictures the brief names for the operation are
there. Standard library only.
"""
from __future__ import annotations

import glob
import hashlib
import io
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRIAL = HERE.parent
E2E = TRIAL.parent / "e2e"
sys.path.insert(0, str(E2E))
sys.path.insert(0, str(TRIAL))
import leakscan  # noqa: E402
import made  # noqa: E402

sys.path.insert(0, str(HERE))
import gateway  # noqa: E402

CHECKS = [
    ("it#k1", "no key leaked", "no secret value or token pattern in what the trial's gateways and checks wrote"),
    ("it#k2", "the operator's real own gateway is unchanged", "its manifest after the trial equals the one taken before"),
    ("it#k3", "nothing the trial made is left", "every line of made.jsonl is gone"),
    ("it#k4", "the run keeps its pictures",
     "every picture tester.md names for the run's operation is in <run>/shots-<forge>/"),
]

# Values made during the run, which no secrets file holds (the design's list).
PATTERNS = [
    r"glpat-[A-Za-z0-9_-]{16,}",
    r"gh[sp]_[A-Za-z0-9]{30,}",
    r"github_pat_[A-Za-z0-9_]{30,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"token=[A-Za-z0-9._~-]{12,}",
]

# What scenario-security.sh scans in a gateway's Kiro Crew home. Not the CLI configs, the
# .env, the credentials and secrets folders or the vault: keys belong there.
CREW_HOME_PATHS = ["gateway.out", "gateway.log*", "logs", "audit.log", "security_events.jsonl",
                   "crew-log", "sessions", "apps/issue-radar-ee/data"]
# In <run>: its logs, page texts, report, the answers the checks read and the outputs of the
# commands they ran (host.py). Never `also/`
# (the needles themselves) or `browser/` (the browser's storage).
RUN_PATHS = ["*.log", "*.txt", "pages", "report.md", "api", "host"]


def _expand(root: Path, patterns: list[str]) -> list[str]:
    out = []
    for p in patterns:
        out += sorted(glob.glob(str(root / p)))
    return out


def scan_targets(run: Path, gateways: list[Path], crew_homes: list[Path]) -> list[str]:
    """Every path it#k1 scans. A gateway is an E2E_ROOT (its run/ and home/.kiro/crew); a
    crew home is a Kiro Crew data home of its own (a factory gateway's KIROCREW_HOME)."""
    targets = _expand(Path(run), RUN_PATHS)
    for g in gateways:
        targets += _expand(Path(g) / "run", ["*.txt", "*.log", "gateway.out"])
        targets += _expand(Path(g) / "home" / ".kiro" / "crew", CREW_HOME_PATHS)
    for h in crew_homes:
        targets += _expand(Path(h), CREW_HOME_PATHS)
    return targets


def k1(run: Path, secrets: Path | None, gateways: list[Path], crew_homes: list[Path]) -> tuple[str, str]:
    """(status, what happened): leakscan over the scan targets, with every <run>/also/* file
    as a needle and the token patterns. The output names files and keys, never a value."""
    run = Path(run)
    also = sorted(p for p in (run / "also").glob("*") if p.is_file()) if (run / "also").is_dir() else []
    empty = None
    if secrets is None or not Path(secrets).is_file():
        empty = run / ".no-secrets.yaml"
        empty.write_text("", encoding="utf-8")
        secrets = empty
    argv = ["leakscan.py", str(secrets)]
    for a in also:
        argv += ["--also", str(a)]
    for p in PATTERNS:
        argv += ["--pattern", p]
    argv += ["--", *scan_targets(run, gateways, crew_homes)]
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = leakscan.main(argv) if len(argv) > argv.index("--") + 1 else 0
    if empty is not None:
        empty.unlink()
    out = buf.getvalue()
    (run / "k1-scan.txt").write_text(out, encoding="utf-8")
    lines = out.strip().splitlines()
    if rc == 0:
        return "ok", lines[-1] if lines else "nothing to scan"
    hits = [ln for ln in lines if ln.startswith("HIT ")]
    return "mismatch", f"{len(hits)} hit(s), see {run / 'k1-scan.txt'}: " + "; ".join(hits[:3])


# ---------------------------------------------------------------- it#k2

def own_paths(home: Path) -> dict[str, list[str]]:
    """What a life-cycle operation could change in the operator's real own gateway, under
    the real HOME `home`. Never chats, memory, logs or cron state."""
    crew = home / ".kiro" / "crew"
    return {
        "files": [str(crew / "config.json"), str(crew / "config.yaml")],
        "trees": [str(crew / "apps"), str(home / ".issue-radar-ee" / "bin")],
        # Folders a factory gateway wrote into (#238), compared by the names in them: the core's
        # port pointers, its default workspace, the default crews' work folders, `~/.kiro/settings`.
        "names": [str(crew / "run"), str(home / "workplace" / "kirocrew-workspace"), str(home / "ee-ws"),
                  str(home / ".kiro" / "settings")],
        # Written by the core of any gateway of this user, with no setting to move them (#238):
        # reported, never a mismatch.
        "known": [str(home / ".kiro" / "crew-auth-staging"), str(home / ".kiro" / "settings" / "mcp.lock")],
        "services": (glob.glob(str(home / "Library" / "LaunchAgents" / "*kirocrew*"))
                     + glob.glob(str(home / "Library" / "LaunchAgents" / "issue-radar-ee.*"))
                     + glob.glob(str(home / ".config" / "systemd" / "user" / "*kirocrew*"))
                     + glob.glob(str(home / ".config" / "systemd" / "user" / "issue-radar-ee.*"))),
        "venvs": [str(home / ".kiro" / "crew-venv")],
    }


def _entry(p: Path) -> dict:
    st = p.lstat()
    if stat.S_ISLNK(st.st_mode):
        return {"link": os.readlink(p)}
    return {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "mode": oct(stat.S_IMODE(st.st_mode))}


def _skip(rel: Path) -> bool:
    # An app's data folder changes while any gateway runs; its code and manifest do not.
    return "data" in rel.parts[1:2] or "__pycache__" in rel.parts


def manifest(home: Path) -> dict[str, dict]:
    """{path: {sha256, mode} or {link}} of the own gateway's files, plus each venv's pip freeze."""
    home = Path(home)
    paths = own_paths(home)
    out: dict[str, dict] = {}
    for f in paths["files"] + paths["services"]:
        p = Path(f)
        if p.exists() or p.is_symlink():
            out[str(p)] = _entry(p)
    for t in paths["trees"]:
        root = Path(t)
        if not root.is_dir():
            continue
        for dirpath, dirs, names in os.walk(root):
            dirs.sort()
            for n in sorted(names):
                p = Path(dirpath) / n
                if not _skip(p.relative_to(root)):
                    out[str(p)] = _entry(p)
    known = {Path(k).name for k in paths.get("known", [])}
    for d in paths.get("names", []):
        root = Path(d)
        if root.is_dir() and not root.is_symlink():
            names = sorted(n for n in os.listdir(root) if n not in known
                           and not gateway.housekeeping(home, root, n)
                           and (root.name != "run" or re.fullmatch(r"gateway-\d+\.home(\.lock)?", n)))
            if names:  # a folder made for the known files only is not a change
                out[f"{root} (names)"] = {"names": names}
    for k in paths.get("known", []):
        p = Path(k)
        out[f"{p} (known)"] = {"exists": p.exists() or p.is_symlink()}
    for v in paths["venvs"]:
        py = Path(v) / "bin" / "python"
        if py.exists():
            r = subprocess.run([str(py), "-m", "pip", "freeze"], capture_output=True, text=True, timeout=120)
            out[f"{v} (pip freeze)"] = {"sha256": hashlib.sha256(r.stdout.encode()).hexdigest()}
    return out


def take(run: Path, home: Path) -> Path:
    run = Path(run)
    run.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest = run / "own-manifest.json"
    dest.write_text(json.dumps(manifest(home), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return dest


def gateways_up(run: Path) -> list[int]:
    """The ports of made.jsonl (not removed yet) on which something answers: a gateway of this run
    that is up. #447: the own gateway's manifest taken then holds that gateway's own files in
    ``~/.kiro/crew/run`` (``gateway-<port>.home``), and it#k2 fails once the trial removed them."""
    done = made.cleaned(Path(run))
    ports = []
    for i, rec in enumerate(made.read(Path(run))):
        if rec.get("kind") == "port" and str(rec.get("id", "")).isdigit() and made.is_open(i, rec, done):
            if not _port_free(int(rec["id"])) and int(rec["id"]) not in ports:
                ports.append(int(rec["id"]))
    return ports


TAKE_FIRST = ("take the own gateway's manifest before the first gateway of the run starts (tester.md, "
              "\"One trial\", steps 1 and 2): stop that gateway, or clean the run and start again")


def take_before_gateways(run: Path, home: Path, with_gateway: bool = False) -> str:
    """``check.sh --take``: the own gateway's manifest, refused while a gateway of this run is up
    (#447). *with_gateway*: a take that comes with a gateway of the run up on purpose (operation B's
    ``--stage before``, operation C's ``--factory-home``) keeps a manifest taken earlier, and
    takes one as before when there is none, saying so."""
    up = gateways_up(run)
    if not up:
        return str(take(run, home))
    ports = ", ".join(map(str, up))
    mine = Path(run) / "own-manifest.json"
    if not with_gateway:
        raise SystemExit(f"check.sh --take: a gateway of this run is up (port {ports}), so the own gateway's "
                         f"manifest would hold its files; {TAKE_FIRST}")
    if mine.exists():
        return f"{mine} (kept: taken before the gateway on port {ports} was up)"
    print(f"check.sh --take: the gateway on port {ports} is up, so it#k2 may name its files; next time "
          f"{TAKE_FIRST.split(':')[0]}", file=sys.stderr)
    return str(take(run, home))


def k2(run: Path, home: Path) -> tuple[str, str]:
    before_path = Path(run) / "own-manifest.json"
    if not before_path.exists():
        return "blocked", "no manifest was taken before the trial (check.sh --take)"
    before = json.loads(before_path.read_text(encoding="utf-8"))
    after = manifest(home)
    is_known = lambda p: p.endswith(" (known)")  # noqa: E731
    known = sorted(p[: -len(" (known)")] for p in before.keys() | after.keys()
                   if is_known(p) and before.get(p) != after.get(p))
    before = {p: v for p, v in before.items() if not is_known(p)}
    # A manifest taken before #442 still holds the working gateway's own housekeeping names.
    for p, v in list(before.items()):
        if p.endswith(" (names)") and "names" in v:
            folder = Path(p[: -len(" (names)")])
            v["names"] = [n for n in v["names"] if not gateway.housekeeping(Path(home), folder, n)]
            if not v["names"]:
                del before[p]
    after = {p: v for p, v in after.items() if not is_known(p)}
    changed = sorted(p for p in before.keys() & after.keys() if before[p] != after[p])
    added, removed = sorted(after.keys() - before.keys()), sorted(before.keys() - after.keys())
    note = f"; the core wrote, with no setting to move it (#238): {', '.join(known)}" if known else ""
    if not (changed or added or removed):
        return "ok", f"{len(after)} entries unchanged{note}"
    parts = [f"{name}: {', '.join(v[:3])}{' ...' if len(v) > 3 else ''}"
             for name, v in (("changed", changed), ("added", added), ("removed", removed)) if v]
    return "mismatch", "; ".join(parts)


# ---------------------------------------------------------------- it#k3

def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _label_gone(label: str) -> bool:
    if shutil.which("launchctl"):
        r = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{label}"], capture_output=True, timeout=30)
        return r.returncode != 0
    if shutil.which("systemctl"):
        r = subprocess.run(["systemctl", "--user", "is-active", "--quiet", label], capture_output=True, timeout=30)
        unit = Path.home() / ".config" / "systemd" / "user" / (label if label.endswith(".service") else label + ".service")
        return r.returncode != 0 and not unit.exists()
    return True


def _cleaned(run: Path | None, rec: dict) -> bool:
    """trial-clean.sh wrote *rec* to <run>/cleaned.jsonl: its tool removed it."""
    p = Path(run) / "cleaned.jsonl" if run else None
    if p is None or not p.is_file():
        return False
    want = (rec.get("kind"), rec.get("forge", ""), rec.get("id"))
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if (r.get("kind"), r.get("forge", ""), r.get("id")) == want:
            return True
    return False


def left(rec: dict, forges: dict, run: Path | None = None) -> str | None:
    """Why this made thing is still there, or None when it is gone."""
    kind, ident = rec.get("kind"), rec.get("id", "")
    if kind == "server":
        # <alias>@<E2E_ROOT>: the alias block and the key pair in that throwaway home's ~/.ssh.
        alias, _, root = str(ident).partition("@")
        d = Path(root) / "home" / ".ssh"
        cfg = d / "config"
        if cfg.is_file() and f"# trial-server {alias} begin" in cfg.read_text(encoding="utf-8").splitlines():
            return f"the alias is still in {cfg}"
        return f"the key pair is still in {d}" if (d / alias).exists() or (d / f"{alias}.pub").exists() else None
    if kind == "sign-in":
        # <host>@<HOME>: trial-clean.sh signed the person out of that host there (#442).
        return None if _cleaned(run, rec) else "trial-clean.sh has not signed it out (no line in cleaned.jsonl)"
    if kind == "machine":
        # <instance>@<trial id>@<profile>@<region> (#497): trial-server.sh machine remove terminated it and read it back.
        return None if _cleaned(run, rec) else "trial-clean.sh has not terminated it (no line in cleaned.jsonl)"
    if kind == "remote-home":
        # Out of reach once its alias is gone: trial-server.sh delete-home looked and removed it.
        return None if _cleaned(run, rec) else "trial-clean.sh has not removed it (no line in cleaned.jsonl)"
    if kind == "home":
        if Path(ident).exists():
            return "the folder still exists"
        return real_home_left(str(ident))
    if kind == "port":
        return None if _port_free(int(ident)) else "something still answers on it"
    if kind == "label":
        return None if _label_gone(ident) else "the login service is still registered"
    forge = forges.get(rec.get("forge"))
    if forge is None:
        return f"no {rec.get('forge') or '?'} forge to ask"
    status = forge.repository(ident) if kind == "repository" else forge.app(ident)
    return None if status == 404 else f"the forge answers {status}, not 404"


def real_home_left(home: str, user_home: Path | None = None) -> str | None:
    """What a factory home made with this user's real HOME (install-gw.sh --factory on Linux,
    #276) would leave there after its uninstall: its line of ~/.issue-radar-ee/factories, its
    shims folder ~/.issue-radar-ee/gw/<12 hex>, its systemd unit file. None when nothing is."""
    uh = Path(user_home or Path.home())
    reg = uh / ".issue-radar-ee" / "factories"
    if reg.is_file() and any(ln.split()[:1] == [home] for ln in reg.read_text(encoding="utf-8").splitlines()):
        return f"{reg} still lists it"
    hexd = hashlib.sha256(os.path.realpath(f"{home}/apps/issue-radar-ee/data").encode()).hexdigest()[:12]
    if (uh / ".issue-radar-ee" / "gw" / hexd).exists():
        return f"its shims folder {uh / '.issue-radar-ee' / 'gw' / hexd} is still there"
    n = subprocess.run(["cksum"], input=os.path.realpath(home), capture_output=True, text=True,
                       timeout=30).stdout.split()[:1]
    unit = uh / ".config" / "systemd" / "user" / f"issue-radar-ee-factory-{n[0] if n else 'x'}.service"
    if unit.exists():
        return f"its unit {unit} is still there"
    return None


def k3(run: Path, forges: dict) -> tuple[str, str]:
    recs = made.read(run)
    if not recs:
        return "ok", "made.jsonl lists nothing"
    # A repository or App is gone only when the person's token gets a 404: without a token
    # that reads the forge, a private repository answers 404 too.
    for kind in sorted({r.get("forge") for r in recs if r.get("kind") in ("repository", "app")}):
        forge = forges.get(kind)
        if forge is None or not forge.signed_in():
            return "blocked", (f"cannot read {kind} as the person (--forge {kind} with --token-file, and "
                               "--api-base on GitLab): a 404 without it proves nothing")
    still = []
    for rec in recs:
        try:
            why = left(rec, forges, run)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            why = f"could not be checked ({e})"
        if why:
            still.append(f"{rec['kind']} {rec['id']}: {why}")
    if still:
        return "mismatch", f"{len(still)} of {len(recs)} left: " + "; ".join(still[:5])
    return "ok", f"all {len(recs)} gone"


# ---------------------------------------------------------------- it#k4

def k4(run: Path, operations: dict[str, tuple[str, str]], forge: str) -> tuple[str, str]:
    """The pictures of the operation whose checks ran in this run (its ids' letter in the step
    log), each in <run>/shots-<forge>/ (``checks/pictures.py``)."""
    sys.path.insert(0, str(HERE))
    import pictures  # noqa: PLC0415
    import step  # noqa: PLC0415
    ids = set(step._latest(Path(run)))
    ran = [op for op, (letter, _) in operations.items() if any(i.startswith(f"it#{letter}") for i in ids)]
    if not ran:
        return "skipped", "no operation's checks ran in this run: nothing says which pictures it keeps"
    if not forge:
        return "blocked", "no --forge: which shots folder to read is not known"
    have = pictures.taken(run).get(forge, set())
    want = [(op, name) for op in ran for name in pictures.required(op, forge)]
    missing = [f"{name} ({op})" for op, name in want if name not in have]
    if missing:
        return "mismatch", f"missing in {pictures.folder(run, forge).name}/: {', '.join(missing)}"
    signin = pictures.sign_in_pictures(run, forge)
    if signin:
        return "mismatch", f"the code host's sign-in page, not the page asked: {', '.join(signin)}"
    return "ok", f"{len(want)} picture(s) of {', '.join(ran)} in {pictures.folder(run, forge).name}/"

"""The checks of operation B, the upgrade of the factory gateway
(``docs/designs/operation-b-upgrade.md``, "The trial's checks"), ids it#e2 to it#e7.

The trial runs the phrase "upgrade my factory gateway" once, to N. it#e1, the broken bundle's way
back, left the walk (#587): ``carrier upgrade`` builds its bundle from a tag or a default-branch
commit and takes no broken zip, and the rollback of a failed step is held by the install tests
(``test_a_failed_step_puts_the_previous_release_back``,
``test_a_new_core_that_does_not_start_puts_the_old_core_and_release_back``). Two reads, with the
same options:

    check.sh --take --stage before --factory-home <home> --factory-port <port> --ee-dir <N's EE folder>
        before the phrase: <run>/B-before.json (the installed commit, ``ee-config export``
        without secrets, ``ee-config gateway``, the core's kirocrew version, ``install.sh check``)
    check.sh B --forge gitlab|github --repo <path> --issue <test issue> --token-file <the person's token>
        --factory-home <home> --factory-port <port> --ee-dir <N's EE folder> --bundle <N's bundle folder>
        --gateway-url <factory gateway> --gateway-token-file <one-use dashboard token>
        after the phrase and the test issue

``ee-config`` and ``install.sh`` are N's (``<ee-dir>``), run against the factory gateway with its
own core first on PATH, as the move's checks run them; ``<ee-dir>`` is an unpacked EE zip or the
checkout's ``apps/issue-radar-ee``. it#e6 is the move's it#g5: it#b5 with the role logins of
``factory.yml``, a role it does not name taken from the factory gateway (#587). Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import types
import urllib.request
from pathlib import Path

import C
import move
import step

CHECKS = [
    ("it#e2", "after N, the new release runs",
     "factory.state.json: result ok, commit N's COMMIT, previous_commit N-1's; the login service is "
     "registered; /api/health answers"),
    ("it#e3", "the tools and Factory Costs are N's",
     "every file of data/package against N's SHA256SUMS; data/package/COMMIT; Factory Costs against the bundle"),
    ("it#e4", "the crews, the merger step and the switches are as before",
     "ee-config export without secrets equal before and after; ee-config gateway: it merges as before "
     "(#568: `merger on` before, or `merges: <n>` with n at least 1, is a gateway that merges), not stopped"),
    ("it#e5", "the core is N's Kiro Crew: unchanged when N-1 and N are built for the same one, N's when not (#468)",
     "the kirocrew version in <home>-core, before and after, against N's core-patches/core-versions"),
    ("it#e6", "the factory works, with the repository part still N-1's", "the test issue goes the whole way, as it#b5"),
    ("it#e7", "install.sh check from N's folder is clean",
     "its exit code and problem codes, against those taken before"),
]

APP = "issue-radar-ee"
FC = "factory-costs"
#: What install.sh copies of Factory Costs into the gateway (FY_FC_PARTS), and what the core owns there.
FC_PARTS = ("app.json", "README.md", "assets", "backend", "ui/dist", "ui/icons")
FC_OWN = {"data", ".app_secret", "installed.json", "approved-grants.json", "MANIFEST.sha256"}
BEFORE = "B-before.json"


class Upgrade:
    def __init__(self, ctx):
        o = getattr(ctx, "opts", {}) or {}
        self.ctx = ctx
        homes, ports = ctx.factory_homes, ctx.factory_ports
        self.home = Path(homes[0]) if len(homes) == 1 else None
        self.port = ports[0] if len(ports) == 1 else None
        self.ee_dir = o.get("ee-dir") or ""
        self.bundle = Path(ctx.bundle) if ctx.bundle else None
        self.gw = C.Gateway(self.home, self.port, ctx.run, "factory") if self.home and self.port else None

    def need(self) -> str | None:
        if self.gw is None:
            return "needs --factory-home and --factory-port once each (the factory gateway)"
        if not self.ee_dir:
            return "needs --ee-dir (N's unpacked EE zip, or the checkout's apps/issue-radar-ee at N's commit)"
        return None

    # -- commands against the factory gateway, with its own core first on PATH
    def env(self) -> dict:
        return {**os.environ, "KIROCREW_HOME": str(self.home), "KIROCREW_PORT": str(self.port),
                "PATH": f"{self.gw.core}/bin:{os.environ.get('PATH', '/usr/bin:/bin')}"}

    def sh(self, argv: list[str], timeout: int = 300) -> tuple[int, str]:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=self.env())
        host = Path(self.ctx.run) / "host"
        host.mkdir(parents=True, exist_ok=True, mode=0o700)
        name = "-".join(Path(a).name for a in argv[1:3]).replace("/", "_") or "cmd"
        (host / f"B-{name}.txt").write_text(r.stdout + r.stderr, encoding="utf-8")   # it#k1 scans it
        return r.returncode, r.stdout

    def ee_file(self, rel: str) -> str:
        """``rel`` of N's EE: at the top of a checkout (``apps/issue-radar-ee``), else inside the
        app of an unpacked EE zip (``app/<APP>/``), the same two places ``bundle_cores`` reads."""
        for p in (Path(self.ee_dir) / rel, Path(self.ee_dir) / "app" / APP / rel):
            if p.is_file():
                return str(p)
        raise RuntimeError(f"--ee-dir {self.ee_dir} has no {rel}, at its top or under app/{APP}/")

    def ee_config(self, *args: str) -> tuple[int, str]:
        return self.sh(["bash", self.ee_file("bin/ee-config"), *args, "--home", str(self.home), "--port", str(self.port)])

    def gateway_lines(self) -> list[str]:
        rc, out = self.ee_config("gateway")
        if rc != 0:
            raise RuntimeError(f"ee-config gateway exit {rc}")
        return [ln.strip() for ln in out.splitlines() if ln.strip()]

    def export(self) -> str:
        rc, out = self.ee_config("export")
        if rc != 0:
            raise RuntimeError(f"ee-config export exit {rc}")
        return out

    def install_check(self) -> dict:
        rc, out = self.sh(["bash", self.ee_file("install.sh"), "check"])
        codes = sorted({ln.split(":", 1)[0].strip() for ln in out.splitlines()
                        if ln.startswith("  ") and ":" in ln and ln.split(":", 1)[0].strip().replace("_", "").isalnum()})
        return {"rc": rc, "codes": codes}

    def health(self) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/health", timeout=10) as r:
                return r.status == 200 and json.loads(r.read() or b"{}").get("ok") is True
        except (OSError, ValueError):
            return False

    def state(self) -> dict | None:
        p = self.home / "factory.state.json"
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def installed_commit(self) -> str:
        p = self.gw.data / "package" / "COMMIT"
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""

    def core_version(self) -> str:
        """The kirocrew version of <home>-core, from its installed package metadata."""
        found = sorted(self.gw.core.glob("lib/python*/site-packages/kirocrew-*.dist-info"))
        return found[-1].name[len("kirocrew-"):-len(".dist-info")] if found else ""

    def bundle_cores(self) -> list[str]:
        """The Kiro Crew versions N's EE is built for (core-patches/core-versions, its own first),
        where install.sh reads them: the top of a checkout, else inside the app; [] without one."""
        for p in (Path(self.ee_dir) / "core-patches", Path(self.ee_dir) / "app" / APP / "core-patches"):
            f = p / "core-versions"
            if f.is_file():
                return [ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()]
        return []

    def saved(self, name: str) -> dict | None:
        p = Path(self.ctx.run) / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def take(ctx, stage: str) -> Path:
    """``check.sh --take --stage before``: what the checks compare with, in <run>."""
    u = Upgrade(ctx)
    why = u.need()
    if why:
        raise SystemExit(f"check.sh --take --stage {stage}: {why}")
    if stage == "before":
        doc = {"commit": u.installed_commit(), "export": u.export(), "gateway": u.gateway_lines(),
               "core": u.core_version(), "check": u.install_check()}
        name = BEFORE
    else:
        raise SystemExit("check.sh: --stage is before (operation B)")
    dest = Path(ctx.run) / name
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(dest, 0o600)
    return dest


# ---------------------------------------------------------------- the checks

def _bundle_commit(u: Upgrade) -> str:
    p = u.bundle / "COMMIT" if u.bundle else None
    if p is None or not p.exists():
        raise RuntimeError("no --bundle with a COMMIT (N's unpacked installer bundle)")
    return p.read_text(encoding="utf-8").strip()


def e2(u: Upgrade, before: dict) -> tuple[str, str]:
    st, n = u.state() or {}, _bundle_commit(u)
    bad = []
    if st.get("result") != "ok":
        bad.append(f"result is {st.get('result')!r}, not 'ok'")
    if st.get("commit") != n:
        bad.append(f"commit is {str(st.get('commit'))[:12]}, not N's {n[:12]}")
    if st.get("previous_commit") != before.get("commit"):
        bad.append(f"previous_commit is {str(st.get('previous_commit'))[:12]}, not N-1's {before.get('commit', '')[:12]}")
    if not C._service_registered(u.gw):
        bad.append(f"the login service {u.gw.label()} is not registered")
    if not u.health():
        bad.append("/api/health does not answer")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"result ok, N ({n[:12]}) after N-1 ({before['commit'][:12]}), {u.gw.label()} registered, /api/health answers"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _tree(root: Path, own: set[str] = frozenset()) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for top, dirs, files in os.walk(root):
        rel_top = os.path.relpath(top, root)
        if rel_top == ".":
            dirs[:] = [d for d in dirs if d not in own and not d.startswith(".kirocrew-deps")]
            files = [f for f in files if f not in own and not f.startswith(".kirocrew-deps")]
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            p = Path(top) / f
            out[os.path.normpath(os.path.join(rel_top, f))] = None if p.is_symlink() else _sha(p)
    return out


def e3(u: Upgrade) -> tuple[str, str]:
    n = _bundle_commit(u)
    pkg = u.gw.data / "package"
    bad, count = [], 0
    for line in (u.bundle / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split("  ", 1)
        rel = rel.lstrip("*")
        if rel.startswith("ee/"):
            continue  # the EE zip is installed as the app, not copied into data/package
        count += 1
        p = pkg / rel
        if not p.is_file() or p.is_symlink() or _sha(p) != digest:
            bad.append(f"data/package/{rel} is not N's")
    have = (pkg / "COMMIT").read_text(encoding="utf-8").strip() if (pkg / "COMMIT").exists() else ""
    if have != n:
        bad.append(f"data/package/COMMIT is {have[:12] or 'missing'}, not N's {n[:12]}")
    stage: dict[str, str | None] = {}
    for part in FC_PARTS:
        src = u.bundle / "apps" / FC / part
        if src.is_dir():
            stage.update({os.path.normpath(os.path.join(part, k)): v for k, v in _tree(src).items()})
        elif src.is_file():
            stage[part] = _sha(src)
    installed = _tree(u.home / "apps" / FC, FC_OWN)
    if not stage:
        bad.append(f"the bundle has no apps/{FC}")
    elif installed != stage:
        diff = sorted(k for k in stage.keys() | installed.keys() if stage.get(k) != installed.get(k))
        bad.append(f"Factory Costs differs from the bundle: {', '.join(diff[:3])}{' ...' if len(diff) > 3 else ''}")
    if bad:
        return "mismatch", "; ".join(bad[:5]) + (f" and {len(bad) - 5} more" if len(bad) > 5 else "")
    return "ok", f"{count} files of data/package and COMMIT {n[:12]} are N's; Factory Costs: {len(stage)} files as in the bundle"


def _switches(lines: list[str]) -> list[str]:
    """Whether the gateway merges, as one line: the release before #568 printed `merger on|off`,
    one after it `merges: <n> repositories` (the upgrade keeps what the gateway did)."""
    for ln in lines:
        if ln.startswith("merges: "):
            n = ln.split(" ")[1]
            return [f"merges: {'unknown' if not n.isdigit() else 'yes' if int(n) > 0 else 'no'}"]
        if ln in ("merger on", "merger off"):
            return [f"merges: {'yes' if ln == 'merger on' else 'no'}"]
    return []


def e4(u: Upgrade, before: dict) -> tuple[str, str]:
    bad = []
    if u.export() != before.get("export"):
        bad.append("ee-config export differs from the one taken before")
    lines = u.gateway_lines()
    if _switches(lines) != _switches(before.get("gateway") or []):
        bad.append(f"ee-config gateway: {', '.join(_switches(lines))}, before {', '.join(_switches(before.get('gateway') or []))}")
    stopped = [ln for ln in lines if ln.startswith("stopped")]
    if stopped:
        bad.append(f"the factory is {stopped[0]}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"ee-config export as before; {', '.join(_switches(lines))}; not stopped"


def e5(u: Upgrade, before: dict) -> tuple[str, str]:
    now, then = u.core_version(), before.get("core") or ""
    if not now or not then:
        return "blocked", f"no kirocrew version in {u.gw.core} (before {then or '?'}, now {now or '?'})"
    # #468: an upgrade to N built for another Kiro Crew replaces the core with N's; a core that is
    # one of N's versions (or N names none) stays.
    cores = u.bundle_cores()
    want = then if not cores or then in cores else cores[0]
    if now != want:
        why = "unchanged" if want == then else f"N's ({want})"
        return "mismatch", f"kirocrew {then} before, {now} now; expected {why}"
    if now != then:
        return "ok", f"kirocrew {then} before, {now} now: N's"
    return "ok", f"kirocrew {now} before and after"


def e6(ctx) -> tuple[str, str]:
    return move.g5(types.SimpleNamespace(ctx=ctx))


def e7(u: Upgrade, before: dict) -> tuple[str, str]:
    now, then = u.install_check(), before.get("check") or {}
    new = sorted(set(now["codes"]) - set(then.get("codes") or []))
    bad = []
    if new:
        bad.append(f"new problem codes {', '.join(new)}")
    if now["rc"] != 0 and now["rc"] != then.get("rc"):
        bad.append(f"exit {now['rc']}, before {then.get('rc')}")
    if bad:
        return "mismatch", "install.sh check: " + "; ".join(bad)
    return "ok", f"install.sh check exit {now['rc']}, codes {', '.join(now['codes']) or 'none'} (before {', '.join(then.get('codes') or []) or 'none'})"


# ---------------------------------------------------------------- the run

def run(ctx) -> None:
    u = Upgrade(ctx)
    expected = {cid: exp for cid, _, exp in CHECKS}
    why = u.need()
    before = u.saved(BEFORE) if not why else None
    if not why and before is None:
        why = f"no {BEFORE}: check.sh --take --stage before was not run before the phrase"
    fns = (("it#e2", lambda: e2(u, before)), ("it#e3", lambda: e3(u)),
           ("it#e4", lambda: e4(u, before)), ("it#e5", lambda: e5(u, before)), ("it#e6", lambda: e6(ctx)),
           ("it#e7", lambda: e7(u, before)))
    for cid, fn in fns:
        if why and cid != "it#e6":
            step.log(ctx.run, cid, "blocked", expected[cid], why)
            continue
        try:
            status, actual = fn()
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
            status, actual = "blocked", str(e)
        step.log(ctx.run, cid, status, expected[cid], actual)

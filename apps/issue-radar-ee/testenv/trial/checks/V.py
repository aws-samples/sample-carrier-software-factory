"""The checks of the carrier trial (step 10 of ``docs/designs/carrier-by-uv.md``; #405), ids it#v1 to it#v5.

The whole design on one clean machine, with two commits A and B of the default branch, nothing
unpacked by hand (the tester's section is ``brief-V.md``):

1. the one line at ``@A``, then ``carrier install --commit A``: factory gateway 1;
2. ``check.sh --take --stage V-installed --factory-home <home 1> --factory-port <port 1> --commit-a A``
   (<run>/V-installed.json, with the own gateway's manifest);
3. the one line again at ``@B``, then ``carrier upgrade <home 1> --commit B``;
4. ``carrier add --commit B``: an added gateway of the factory, on this machine;
5. ``check.sh V --factory-home <home 1> --factory-port <port 1> --factory-home <home 2>
   --factory-port <port 2> --commit-a A --commit-b B``.

The tester keeps each carrier command's output in ``<run>/carrier/install.out``, ``upgrade.out``
and ``add.out`` (``| tee``); its last line is the end check (section 14). The take and the check
read the gateways on this machine with their own ``ee-config`` and ``kirocrew token``, as
operation U does. Standard library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import types
from pathlib import Path

import C
import U
import step

CHECKS = [
    ("it#v1", "carrier came from the code host at each commit",
     "uv's direct_url.json of the tool carrier-cli: a git address over ssh, requested and resolved at A at "
     "V-installed, at B now"),
    ("it#v2", "carrier install --commit A made factory gateway 1 at A",
     "V-installed.json: home 1 has the mark of install.sh factory, data/package COMMIT A and TAG stand-<A12>, "
     "/api/health answered; install.out ends with the end check for stand-<A12> and no problem"),
    ("it#v3", "nothing was unpacked by hand",
     "~/.carrier/src/A and ~/.carrier/src/B are checkouts at their commit; ~/.carrier/bundles/stand-<A12> and "
     "stand-<B12> hold a bundle with COMMIT A and B; no kirocrew-factory-*.zip or issue-radar-ee-*.zip in HOME "
     "outside ~/.carrier and uv's cache"),
    ("it#v4", "carrier upgrade --commit B moved gateway 1 to B, the factory as before",
     "home 1: COMMIT B, TAG stand-<B12>; factory.state.json result ok, previous_commit A; /api/health answers; "
     "ee-config export and the core's kirocrew version as at V-installed; upgrade.out ends with the end check "
     "for stand-<B12> and no problem"),
    ("it#v5", "carrier add --commit B made an added gateway at B",
     "home 2 is not home 1, its port is not port 1; it has the marks of install.sh factory and its own core, "
     "answers, has COMMIT B and TAG stand-<B12>, merges no repository (GET /gateway merges 0), is a line of "
     "~/.issue-radar-ee/factories; add.out ends with the end check for port 2, stand-<B12> and no problem"),
]

STAGE = "V-installed"
FILE = f"{STAGE}.json"
OUTS = ("install", "upgrade", "add")
#: The archives a by-hand install unpacks; with carrier none is ever in the person's HOME.
ARCHIVES = ("kirocrew-factory-", "issue-radar-ee-")
DIST = "carrier_cli"
TOOL = "carrier-cli"


def stand_tag(commit: str) -> str:
    return f"stand-{commit[:12]}"


def _sub(ctx, home: Path, port: int):
    """The context operation U's reads take, for one of the two gateways."""
    return types.SimpleNamespace(opts={}, factory_homes=[home], factory_ports=[port], bundle=None, run=ctx.run)


def _commit(ctx, name: str) -> str:
    c = str((getattr(ctx, "opts", {}) or {}).get(name) or "").strip().lower()
    if len(c) != 40 or any(ch not in "0123456789abcdef" for ch in c):
        raise ValueError(f"--{name} is the full 40-character sha of a commit of the default branch, not {c!r}")
    return c


def tool_dir() -> Path:
    """Where ``uv tool install`` puts a tool: ``UV_TOOL_DIR``, else uv's data folder."""
    if os.environ.get("UV_TOOL_DIR"):
        return Path(os.environ["UV_TOOL_DIR"])
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "uv" / "tools"


def direct_url() -> dict | None:
    """The ``direct_url.json`` uv wrote for carrier-cli (PEP 610), or None."""
    found = sorted((tool_dir() / TOOL).glob(f"lib/python*/site-packages/{DIST}-*.dist-info/direct_url.json"))
    if not found:
        return None
    try:
        doc = json.loads(found[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _from_commit(doc: dict | None, commit: str) -> list[str]:
    if doc is None:
        return [f"no direct_url.json of {TOOL} under {tool_dir()}"]
    vcs = doc.get("vcs_info") or {}
    bad = []
    if not str(doc.get("url") or "").startswith("ssh://") and "git@" not in str(doc.get("url") or ""):
        bad.append(f"the address {doc.get('url')!r} is not git over ssh")
    if vcs.get("vcs") != "git" or vcs.get("commit_id") != commit or str(vcs.get("requested_revision") or "").lower() != commit:
        bad.append(f"requested {vcs.get('requested_revision')!r}, resolved {str(vcs.get('commit_id'))[:12]}, "
                   f"not {commit[:12]}")
    return bad


def last_line(run: Path, name: str) -> str:
    p = Path(run) / "carrier" / f"{name}.out"
    try:
        lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except OSError:
        return ""
    return lines[-1] if lines else ""


def _end_check(run: Path, name: str, port: int, tag: str) -> list[str]:
    line = last_line(run, name)
    want = f"on port {port} runs {tag}; setup check: no problem."
    if not line:
        return [f"no {name}.out under <run>/carrier/ (the tester tees each carrier command's output there)"]
    if not (line.startswith("carrier: ") and line.endswith(want)):
        return [f"{name}.out ends with {line!r}, not the end check '... {want}'"]
    return []


def take(ctx, stage: str) -> Path:
    """``check.sh --take --stage V-installed``: gateway 1 and the carrier after the install at A."""
    if stage != STAGE:
        raise SystemExit(f"check.sh: --stage {STAGE} (the carrier trial)")
    if len(ctx.factory_homes) != 1 or len(ctx.factory_ports) != 1:
        raise SystemExit("check.sh --take --stage V-installed: needs --factory-home and --factory-port once (gateway 1)")
    a = _commit(ctx, "commit-a")
    u = U.Update(_sub(ctx, ctx.factory_homes[0], ctx.factory_ports[0]))
    why = u.need()
    if why:
        raise SystemExit(f"check.sh --take --stage {STAGE}: {why}")
    doc = {"commit_a": a, "home": str(u.home), "port": u.port, "mark": (u.home / ".ir-ee-factory").exists(),
           "tag": u.package("TAG"), "commit": u.package("COMMIT"), "health": u.health(), "export": u.export(),
           "core": u.core_version(), "direct_url": direct_url()}
    dest = Path(ctx.run) / FILE
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(dest, 0o600)
    return dest


# ---------------------------------------------------------------- the checks

def _blocked() -> tuple[str, str]:
    return "blocked", f"no {FILE}: check.sh --take --stage {STAGE} was not run after carrier install"


def v1(saved: dict | None, a: str, b: str) -> tuple[str, str]:
    if saved is None:
        return _blocked()
    bad = [f"at {STAGE}: {w}" for w in _from_commit(saved.get("direct_url"), a)]
    bad += [f"now: {w}" for w in _from_commit(direct_url(), b)]
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{TOOL} from {direct_url().get('url')} at {a[:12]}, then at {b[:12]}"


def v2(run: Path, saved: dict | None, a: str) -> tuple[str, str]:
    if saved is None:
        return _blocked()
    bad = []
    if not saved.get("mark"):
        bad.append("home 1 has no .ir-ee-factory mark")
    if saved.get("commit") != a or saved.get("tag") != stand_tag(a):
        bad.append(f"COMMIT {str(saved.get('commit'))[:12]} and TAG {saved.get('tag')!r}, not {a[:12]} and {stand_tag(a)}")
    if not saved.get("health"):
        bad.append("/api/health did not answer")
    bad += _end_check(run, "install", int(saved.get("port") or 0), stand_tag(a))
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"gateway 1 on port {saved['port']} ran {stand_tag(a)} after carrier install; the end check found no problem"


def _walk_archives(home: Path) -> list[str]:
    skip = {home / ".carrier", home / ".cache" / "uv", tool_dir()}
    found = []
    for root, dirs, files in os.walk(home):
        here = Path(root)
        dirs[:] = [d for d in dirs if here / d not in skip and not (here / d).is_symlink()]
        found += [str(here / f) for f in files if f.endswith(".zip") and f.startswith(ARCHIVES)]
        if len(found) > 5:
            break
    return found


def _checkout_at(folder: Path, commit: str) -> bool:
    try:
        r = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip() == commit


def v3(a: str, b: str) -> tuple[str, str]:
    home = Path.home()
    bad = []
    for c in (a, b):
        src = home / ".carrier" / "src" / c
        if not _checkout_at(src, c):
            bad.append(f"~/.carrier/src/{c[:12]}... is not a checkout at that commit")
        bundles = sorted((home / ".carrier" / "bundles" / stand_tag(c)).glob("kirocrew-factory-*/COMMIT"))
        if not bundles or bundles[0].read_text(encoding="utf-8").strip() != c:
            bad.append(f"~/.carrier/bundles/{stand_tag(c)}/ holds no bundle with COMMIT {c[:12]}")
    archives = _walk_archives(home)
    if archives:
        bad.append(f"an archive of a by-hand install: {', '.join(archives[:3])}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"two source folders and two bundle folders made by carrier ({stand_tag(a)}, {stand_tag(b)}); no archive in HOME"


def v4(ctx, saved: dict | None, a: str, b: str) -> tuple[str, str]:
    if saved is None:
        return _blocked()
    u = U.Update(_sub(ctx, ctx.factory_homes[0], ctx.factory_ports[0]))
    st = u.state() or {}
    bad = []
    if u.package("COMMIT") != b or u.package("TAG") != stand_tag(b):
        bad.append(f"COMMIT {u.package('COMMIT')[:12] or 'missing'} and TAG {u.package('TAG')!r}, not {b[:12]} and {stand_tag(b)}")
    if st.get("result") != "ok" or st.get("previous_commit") != a:
        bad.append(f"factory.state.json result {st.get('result')!r}, previous_commit {str(st.get('previous_commit'))[:12]}, "
                   f"not ok after {a[:12]}")
    if not u.health():
        bad.append("/api/health does not answer")
    if u.export() != saved.get("export"):
        bad.append(f"ee-config export differs from the one at {STAGE}")
    now = u.core_version()
    if not now or now != saved.get("core"):
        bad.append(f"kirocrew {saved.get('core') or '?'} at {STAGE}, {now or '?'} now")
    bad += _end_check(ctx.run, "upgrade", u.port, stand_tag(b))
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"gateway 1 runs {stand_tag(b)} after {a[:12]}; the export and kirocrew {now} as before; no problem"


def _factories() -> set[str]:
    p = Path.home() / ".issue-radar-ee" / "factories"
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()
    return {os.path.realpath(ln.split()[0]) for ln in lines if ln.split()}


def v5(ctx, b: str) -> tuple[str, str]:
    (h1, h2), (p1, p2) = ctx.factory_homes, ctx.factory_ports
    g2 = C.Gateway(h2, p2, ctx.run, "added")
    bad = []
    if os.path.realpath(h1) == os.path.realpath(h2) or p1 == p2:
        bad.append("the added gateway has gateway 1's home or port")
    if not (g2.home / ".ir-ee-factory").exists() or not (g2.core / ".ir-ee-factory-core").exists():
        bad.append("home 2 lacks the mark of install.sh factory or a core of its own")
    u2 = U.Update(_sub(ctx, h2, p2))
    if u2.package("COMMIT") != b or u2.package("TAG") != stand_tag(b):
        bad.append(f"COMMIT {u2.package('COMMIT')[:12] or 'missing'} and TAG {u2.package('TAG')!r}, not {b[:12]} and {stand_tag(b)}")
    if not g2.answers():
        bad.append(f"nothing answers on port {p2}")
    else:
        status, body = g2.api("/gateway")
        merges = (body or {}).get("merges") if isinstance(body, dict) else None
        if status != 200 or merges != 0:
            bad.append(f"GET /gateway merges is {merges!r} (status {status}), not 0 (#568)")
    if os.path.realpath(h2) not in _factories():
        bad.append(f"{h2} is not a line of ~/.issue-radar-ee/factories")
    bad += _end_check(ctx.run, "add", p2, stand_tag(b))
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"the added gateway {h2.name} on port {p2} runs {stand_tag(b)}, merges no repository; the end check found no problem"


# ---------------------------------------------------------------- the run

def run(ctx) -> None:
    expected = {cid: exp for cid, _, exp in CHECKS}
    why = None
    if len(ctx.factory_homes) != 2 or len(ctx.factory_ports) != 2:
        why = "needs --factory-home and --factory-port twice (gateway 1, then the added gateway)"
    try:
        a, b = _commit(ctx, "commit-a"), _commit(ctx, "commit-b")
    except ValueError as e:
        why, a, b = why or str(e), "", ""
    if not why and a == b:
        why = "--commit-a and --commit-b are the same commit: the upgrade needs a second one"
    p = Path(ctx.run) / FILE
    saved = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    if not why and saved is not None and saved.get("commit_a") != a:
        why = f"{FILE} was taken for {str(saved.get('commit_a'))[:12]}, not --commit-a {a[:12]}"
    fns = (("it#v1", lambda: v1(saved, a, b)), ("it#v2", lambda: v2(ctx.run, saved, a)), ("it#v3", lambda: v3(a, b)),
           ("it#v4", lambda: v4(ctx, saved, a, b)), ("it#v5", lambda: v5(ctx, b)))
    for cid, fn in fns:
        if why:
            step.log(ctx.run, cid, "blocked", expected[cid], why)
            continue
        try:
            status, actual = fn()
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
            status, actual = "blocked", str(e)
        step.log(ctx.run, cid, status, expected[cid], actual)

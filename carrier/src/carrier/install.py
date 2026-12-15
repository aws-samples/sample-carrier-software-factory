"""``carrier install`` (sections 4, 5 and 14 of ``docs/designs/carrier-by-uv.md``; step 6 of its
amendment, #408).

In this order, and nothing runs after a failed step:

1. the check of section 4 (:func:`carrier.carried.check`): the release tag uv installed, or one
   commit with ``--commit``;
2. the fetch of that commit into the source folder (:func:`carrier.carried.fetch`) and the bundle
   folder made from it in ``~/.carrier/bundles/<TAG>/`` (:func:`carrier.assemble.assemble`);
3. inside it, every file against ``SHA256SUMS`` and the bundle's own ``tools/ee_pin.py zip``, as an
   upgrade checks them today (``skills/kirocrew-factory/setup.md``, "The factory gateway");
4. the EE zip under ``ee/`` is unpacked there and its ``install.sh factory --home <home> --package
   <the bundle folder>`` runs, with ``--port`` and ``--gitlab-host`` when the person gave them;
5. the end check of section 14, whose result is the last line.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from carrier import carried as C
from carrier import homes as H

USAGE = ("usage: carrier install [--home DIR] [--port N] [--gitlab-host HOST]... "
         "[--commit <full sha, a stand build>]")
BUNDLE_NAME = re.compile(r"^kirocrew-factory-[0-9a-f]{12}\.zip$")


class Failed(Exception):
    """A step after the checks failed; the text is the line to print."""


def parse(args: list[str]) -> dict:
    opts: dict = {"home": None, "port": None, "gitlab_hosts": [], "commit": None}
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--home", "--port", "--gitlab-host", "--commit") and i + 1 < len(args):
            v = args[i + 1]
            if a == "--port" and not v.isdigit():
                raise ValueError(USAGE)
            if a == "--gitlab-host":
                opts["gitlab_hosts"].append(v)
            else:
                opts[a[2:].replace("-", "_")] = v
            i += 2
        else:
            raise ValueError(USAGE)
    return opts


def bundles_root() -> Path:
    return Path.home() / ".carrier" / "bundles"


def _bundle_folder(root: Path) -> Path:
    found = [p for p in root.iterdir() if p.is_dir() and BUNDLE_NAME.match(p.name + ".zip")]
    if len(found) != 1:
        raise Failed(f"the bundle folder holds no single kirocrew-factory-<commit12> folder ({root})")
    return found[0]


def bundle_tag(bundle: Path) -> str:
    """The ``TAG`` file inside the bundle zip (``kirocrew-factory-<commit12>/TAG``)."""
    stem = bundle.name[: -len(".zip")]
    try:
        with zipfile.ZipFile(bundle) as z:
            text = z.read(f"{stem}/TAG").decode("utf-8")
    except (KeyError, zipfile.BadZipFile, OSError):
        raise Failed(f"the bundle {bundle.name} has no {stem}/TAG") from None
    tag = text.splitlines()[0].strip() if text.strip() else ""
    if not tag or "/" in tag or tag.startswith("."):
        raise Failed(f"the bundle {bundle.name} has no usable TAG ({tag!r})")
    return tag


def unpack(bundle: Path, tag: str) -> Path:
    """The bundle's folder under ``~/.carrier/bundles/<TAG>/``: unpacked into a new folder
    beside it, then renamed into place, so a half-written folder is never used."""
    final = bundles_root() / tag
    if final.is_dir():
        return _bundle_folder(final)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{tag}-", dir=final.parent))
    try:
        with zipfile.ZipFile(bundle) as z:
            for info in z.infolist():
                target = (tmp / info.filename).resolve()
                if not str(target).startswith(str(tmp.resolve()) + os.sep):
                    raise Failed(f"the bundle names {info.filename!r}, outside its folder")
            z.extractall(tmp)
        for info in zipfile.ZipFile(bundle).infolist():  # unzip keeps the modes, so does this
            mode = info.external_attr >> 16
            if mode:
                os.chmod(tmp / info.filename, mode & 0o777)
        os.rename(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return _bundle_folder(final)


def check_sums(pkg: Path) -> None:
    """``shasum -a 256 -c SHA256SUMS`` in *pkg*: every file it lists has its sha256."""
    sums = pkg / "SHA256SUMS"
    if not sums.is_file():
        raise Failed(f"the bundle {pkg.name} has no SHA256SUMS")
    bad = []
    for line in sums.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        want, _, rel = line.partition("  ")
        rel = rel.strip().lstrip("*")
        f = (pkg / rel).resolve()
        if not str(f).startswith(str(pkg.resolve()) + os.sep):
            raise Failed(f"SHA256SUMS of {pkg.name} names {rel!r}, outside the bundle")
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != want.strip():
            bad.append(rel)
    if bad:
        raise Failed(f"the bundle {pkg.name} does not match its SHA256SUMS ({', '.join(bad[:5])})")


def ee_zip(pkg: Path) -> Path:
    zips = sorted((pkg / "ee").glob("issue-radar-ee-*.zip"))
    if len(zips) != 1:
        raise Failed(f"the bundle {pkg.name} has no single EE zip under ee/")
    return zips[0]


def check_pin(pkg: Path, zip_path: Path) -> None:
    """The bundle's own ``tools/ee_pin.py zip ee/<zip>``: the EE zip is the one ``ee.lock`` pins."""
    r = subprocess.run([sys.executable, "tools/ee_pin.py", "zip", f"ee/{zip_path.name}"], cwd=pkg,
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        lines = [ln.strip() for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
        raise Failed("tools/ee_pin.py zip: " + ("; ".join(lines[:3]) or f"exit {r.returncode}"))


def ee_folder(pkg: Path, zip_path: Path) -> Path:
    """The EE zip unpacked inside ``ee/`` (``install.sh`` finds the bundle two folders up)."""
    folder = zip_path.with_suffix("")
    if not (folder / "install.sh").is_file():
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(zip_path.parent)
    if not (folder / "install.sh").is_file():
        raise Failed(f"{zip_path.name} has no {folder.name}/install.sh")
    return folder


def install_command(ee: Path, pkg: Path, opts: dict, home: str) -> list[str]:
    cmd = ["bash", str(ee / "install.sh"), "factory", "--home", home, "--package", str(pkg)]
    if opts["port"]:
        cmd += ["--port", opts["port"]]
    for host in opts["gitlab_hosts"]:
        cmd += ["--gitlab-host", host]
    return cmd


def _release_of_bundle(pkg: Path) -> str:
    f = pkg / "TAG"
    return f.read_text().splitlines()[0].strip() if f.is_file() and f.stat().st_size else "unknown"


def _answers(port: int | None) -> bool:
    if port is None:
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as resp:
            return 200 <= resp.status < 300
    except (OSError, ValueError):
        return False


def _setup_check(home: H.Home) -> tuple[int, str]:
    exe = os.environ.get("IR_EE_CONFIG") or f"{home.path}/apps/issue-radar-ee/bin/ee-config"
    try:
        r = subprocess.run(["bash", exe, "setup-check", "--home", home.path], capture_output=True,
                           text=True, timeout=120, env=H._gateway_env(home))
    except (OSError, subprocess.TimeoutExpired) as e:
        return 2, f"ee-config setup-check could not run ({e.__class__.__name__})"
    lines = [ln.strip() for ln in (r.stdout or r.stderr).splitlines() if ln.strip()]
    return r.returncode, lines[-1] if lines else ""


def _codes(doc: object, key: str) -> list[str]:
    items = doc.get(key) if isinstance(doc, dict) else None
    out = []
    for it in items or []:
        out.append(str(it.get("code")) if isinstance(it, dict) else str(it))
    return out


#: The setup check's warning of a repository whose copy is behind (#579, ``ee_setup_routes``).
COPY_BEHIND = "factory_copy_behind"


def behind_lines(doc: object) -> list[str]:
    """One line per repository whose copy of the factory is older than the gateway's release:
    its copy's release, the gateway's and the phrase to say in the factory gateway's chat."""
    out = []
    for w in (doc.get("warnings") if isinstance(doc, dict) else None) or []:
        if isinstance(w, dict) and w.get("code") == COPY_BEHIND and isinstance(w.get("phrase"), str):
            copy = w.get("copy") or "a release before tags were written"
            where = str(w.get("where") or w.get("binding") or "")
            out.append(f"repository {where}: its copy of the factory is {copy}, the gateway runs "
                       f"{w.get('release')}; say \"{w['phrase']}\" in the factory gateway's chat")
    return out


# #558: what a new gateway shows by design right after `carrier install`: no repository bound
# and no Kiro sign-in yet. Not an error; any other problem still is. #568: no gateway-wide
# switch warns any more.
EMPTY_PROBLEMS = frozenset({"agent_not_ready", "no_binding"})
EMPTY_WARNINGS: frozenset[str] = frozenset()
EMPTY_SENTENCE = "The gateway is installed and empty: it has no repository and no Kiro sign-in yet."


def end_check(home_path: str, release: str, *, new: bool = False) -> tuple[bool, list[str]]:
    """Section 14: the lines to print, the last one the result. A failure changes nothing back.

    *new*: the home was just installed (``carrier install``), so the empty gateway's own state
    (``EMPTY_PROBLEMS``, ``EMPTY_WARNINGS``) passes with ``EMPTY_SENTENCE`` (#558)."""
    home = H.find(home_path)
    if home is None:
        return False, [f"carrier: {home_path} is not a factory home in ~/.issue-radar-ee/factories "
                       "after the install; nothing was changed back"]
    where = f"carrier: {home.name} on port {home.port}"
    if not (H.running(home) and _answers(home.port)):
        return False, [f"{where}: the gateway does not answer through {H.launcher(home)}; "
                       f"see `carrier check {home.name}`"]
    runs = H.release_of(home)
    if runs != release:
        return False, [f"{where} runs {runs}, not {release}, the release of this carrier"]
    rc, line = _setup_check(home)
    try:
        doc = json.loads(line)
    except ValueError:
        doc = None
    # #579: a copy behind is said once, by its own line below, not by its code as well.
    lines = [f"setup check warning: {c}" for c in _codes(doc, "warnings") if c != COPY_BEHIND]
    # #579: each repository whose copy of the factory is older than this release, by name, with
    # the phrase of the repository part (`upgrade.md`), so a terminal upgrade does not end silent.
    lines += behind_lines(doc)
    # #518: an added gateway's normal state, one line that is no warning.
    lines += [f"as expected: {e.get('detail')}" for e in (doc.get("as_expected") if isinstance(doc, dict) else None) or []
              if isinstance(e, dict)]
    if rc != 0:
        codes = _codes(doc, "problems")
        if new and codes and set(codes) <= EMPTY_PROBLEMS:
            lines = [ln for ln in lines if ln.removeprefix("setup check warning: ") not in EMPTY_WARNINGS]
            return True, lines + [f"{where} runs {release}; setup check: {EMPTY_SENTENCE}"]
        what = ", ".join(codes) if codes else (line or f"exit {rc}")
        return False, lines + [f"{where} runs {release}; setup check: {what}"]
    return True, lines + [f"{where} runs {release}; setup check: no problem."]


class Prepared:
    """A bundle folder that passed every check before an install (section 4, then
    ``SHA256SUMS`` and ``tools/ee_pin.py zip``): the check's result, its folder, its EE folder
    and its release."""

    def __init__(self, resolved: C.Resolved, pkg: Path, ee: Path) -> None:
        self.resolved = resolved
        self.pkg = pkg
        self.ee = ee
        self.release = _release_of_bundle(pkg)


def build(src: C.Source, resolved: C.Resolved) -> Path:
    """Section 5, items 2 and 3: the fetch of the checked commit, then its bundle folder."""
    from carrier import assemble as A

    return A.assemble(C.fetch(src.url, resolved.commit), resolved)


def resolve(verb: str, *, doc: dict | None = None, commit: str | None = None) -> tuple[C.Source, C.Resolved] | int:
    """The check of section 4, said as *verb*: the source and what it let through, or the exit
    code after the refusal's line. Changes nothing."""
    try:
        doc = C.direct_url() if doc is None else doc
        src = C.source(doc)
        # #684: never a credential of the recorded address in the line (review of !730).
        print(f"carrier {verb}: checking the release of {C.without_credential(src.url)}", flush=True)
        return src, C.check(src, commit)
    except C.Refused as e:
        print(f"carrier {verb}: {e.code}: {e.text}; nothing was changed", file=sys.stderr)
        if e.code == "not_a_release":
            print(f"  {C.one_line(doc)}", file=sys.stderr)
        return 1


def ready(verb: str, src: C.Source, resolved: C.Resolved, *, build_fn=None) -> Prepared | int:
    """The fetch, the bundle folder and its checks (section 5, items 2 to 4), said as *verb*: a
    :class:`Prepared`, or the exit code after the failure's line. Nothing is installed either way.
    *build_fn* is :func:`build` (tests pass a stand-in)."""
    # #684: one line per stage, so a long fetch does not look like a hung install.
    print(f"carrier {verb}: fetching {resolved.tag} ({resolved.commit[:12]}) and building its bundle folder; "
          "this can take a few minutes", flush=True)
    try:
        pkg = (build_fn or build)(src, resolved)
        print(f"carrier {verb}: checking the bundle folder's sums and its EE pin", flush=True)
        check_sums(pkg)
        zip_path = ee_zip(pkg)
        check_pin(pkg, zip_path)
        ee = ee_folder(pkg, zip_path)
    except C.Refused as e:
        print(f"carrier {verb}: {e.code}: {e.text}; nothing was installed", file=sys.stderr)
        return 1
    except (Failed, OSError, zipfile.BadZipFile) as e:
        print(f"carrier {verb}: {e}; nothing was installed", file=sys.stderr)
        return 1
    return Prepared(resolved, pkg, ee)


def prepare(verb: str, *, doc: dict | None = None, commit: str | None = None, build_fn=None) -> Prepared | int:
    """:func:`resolve`, then :func:`ready`."""
    got = resolve(verb, doc=doc, commit=commit)
    if isinstance(got, int):
        return got
    return ready(verb, *got, build_fn=build_fn)


def absolute_home(home: str | None) -> str:
    """Absolute before install.sh runs from the bundle's EE folder (review of !420): a relative
    --home means the person's own working directory, and the end check reads the same path."""
    return os.path.abspath(os.path.expanduser(home)) if home else str(Path.home() / "kirocrew-factory")


def install_into(verb: str, prep: Prepared, opts: dict, home: str) -> int:
    """``install.sh factory`` of the prepared bundle into *home*: its exit code."""
    print(f"carrier {verb}: the bundle folder {prep.pkg.name} is {prep.release}, "
          f"checked; installing into {home}", flush=True)
    env = H.caller_env()
    if verb == "install":
        # #728: install.sh then names `carrier install --home <home>` when it stops before the
        # gateway's start; its own `bash install.sh` is in this bundle folder, not the person's.
        env["IR_EE_CARRIER"] = "install"
    r = subprocess.run(install_command(prep.ee, prep.pkg, opts, home), cwd=prep.ee, env=env)
    if r.returncode != 0:
        print(f"carrier {verb}: install.sh factory ended with exit {r.returncode}; read its lines above",
              file=sys.stderr)
    return r.returncode


def run(args: list[str], *, doc: dict | None = None, build_fn=None) -> int:
    """``carrier install``. *doc* and *build_fn* default to this package's own (tests pass theirs)."""
    try:
        opts = parse(args)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    prep = prepare("install", doc=doc, commit=opts["commit"], build_fn=build_fn)
    if isinstance(prep, int):
        return prep
    home = absolute_home(opts["home"])
    rc = install_into("install", prep, opts, home)
    if rc != 0:
        return rc
    print(f"carrier install: checking the factory gateway in {home}", flush=True)   # #684
    passed, lines = end_check(home, prep.release, new=True)
    print("\n".join(lines))
    return 0 if passed else 1

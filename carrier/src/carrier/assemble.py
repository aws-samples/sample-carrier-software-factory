"""The bundle folder from the fetched source folder: step 5 of the amendment of
``docs/designs/carrier-by-uv.md`` (#408, #413), section 3, items 3 and 4.

In the source folder (``carried.fetch``) ``carrier``:

1. tags the commit with the ``TAG`` the check gave (``vX.Y.Z``, or ``stand-<commit12>`` for one
   commit), in the source folder only, as ``ee-bundle`` does with ``stand-ci-*``;
2. runs ``apps/issue-radar-ee/tools/build-release.sh --ref <commit>``: the EE zip of that commit;
3. runs ``tools/build_bundle.py --own-ee --tag <TAG>`` with that zip: the bundle zip, with
   ``--channel <address>`` when the commit's ``factory.yml`` has the line
   ``release_channel: <address>`` (step 8, #415, decision O5), for a release and for one commit;
   a commit without the line gets no ``CHANNEL``, as before;
4. unpacks it with ``install.unpack`` into ``~/.carrier/bundles/<TAG>/``.

The zips are made in a folder of their own, removed however the build ends, so a failed step
leaves no folder behind. Then, as today: ``check_sums``, ``check_pin``, ``install.sh factory``
from the unpacked EE folder, the end check (section 3, item 4; the callers, step 6).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from carrier import carried as C

BUILD_RELEASE = Path("apps") / "issue-radar-ee" / "tools" / "build-release.sh"
BUILD_BUNDLE = Path("tools") / "build_bundle.py"
#: The committed line with the release channel's address (``tools/release.py``, ``committed_channel``).
CHANNEL_LINE = re.compile(r"release_channel:[ \t]*(['\"]?)([^'\"\s#]+)\1[ \t]*(?:#.*)?")


def _run(step: str, cmd: list[str], cwd: Path) -> None:
    from carrier.install import Failed

    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        lines = (r.stderr.strip() or r.stdout.strip()).splitlines()
        raise Failed(f"{step} failed (exit {r.returncode}): {lines[-1] if lines else 'no output'}")


def _commit_of(folder: Path) -> str | None:
    try:
        return (folder / "COMMIT").read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def channel(src: Path, commit: str) -> str | None:
    """The address of the top-level line ``release_channel: <address>`` of *commit*'s
    ``factory.yml`` in *src*, or ``None`` when the file or the line is not there."""
    r = subprocess.run(["git", "show", f"{commit}:factory.yml"], cwd=src, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    for line in r.stdout.splitlines():
        if m := CHANNEL_LINE.fullmatch(line):
            return m[2]
    return None


def assemble(src: Path, resolved: C.Resolved, *, python: str | None = None) -> Path:
    """The bundle's folder ``~/.carrier/bundles/<TAG>/kirocrew-factory-<commit12>/`` of
    *resolved*, built in the source folder *src*. A folder already there for that commit is
    used again (the caller checks its sums, as today); one for another commit is made again."""
    from carrier import install as I

    tag, commit = resolved.tag, resolved.commit
    final = I.bundles_root() / tag
    if final.is_dir():
        try:
            pkg = I._bundle_folder(final)
        except I.Failed:
            pkg = None
        if pkg is not None and _commit_of(pkg) == commit:
            return pkg
        shutil.rmtree(final)
    final.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".build-{tag}-", dir=final.parent))
    try:
        _run("git tag", ["git", "tag", "-f", tag, commit], src)
        _run("build-release.sh", ["bash", str(BUILD_RELEASE), "--ref", commit, "--out", str(work / "ee")], src)
        zips = sorted((work / "ee").glob("issue-radar-ee-*.zip"))
        if len(zips) != 1:
            raise I.Failed(f"build-release.sh wrote {len(zips)} EE zips, not one")
        address = channel(src, commit)
        _run("build_bundle.py", [python or sys.executable, str(BUILD_BUNDLE), "--ee-zip", str(zips[0]),
                                 "--ee-repo", ".", "--ref", commit, "--out", str(work / "bundle"),
                                 "--tag", tag, "--own-ee", *(["--channel", address] if address else [])], src)
        bundle = work / "bundle" / f"kirocrew-factory-{commit[:12]}.zip"
        if not bundle.is_file():
            raise I.Failed(f"build_bundle.py wrote no {bundle.name}")
        got = I.bundle_tag(bundle)
        if got != tag:
            raise I.Failed(f"the bundle {bundle.name} is {got}, not {tag}")
        pkg = I.unpack(bundle, tag)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if _commit_of(pkg) != commit:
        shutil.rmtree(final, ignore_errors=True)
        raise I.Failed(f"the bundle folder {pkg.name} names commit {_commit_of(pkg)}, not {commit}")
    return pkg

#!/usr/bin/env python3
"""The release channel of trial U on this machine, and the setting that points a gateway at a
channel (``docs/designs/release-and-update.md``, "Step 5. The trial's check"; ``brief-U.md``).

    python3 u-channel.py make <unpacked bundle folder> --like <run>/U-before.json --out <folder>
    python3 u-channel.py setting <ee-config export file> <channel address>

``make`` writes a channel in *folder* that offers the bundle of *unpacked bundle folder* (the
broken copy that ``break-bundle.py`` made) under the version the notice of ``U-before.json``
offered, for the same Kiro Crew, as section 4 lays a channel out. First the folder's ``ee.lock``
is pinned to its EE zip as it is now (and ``SHA256SUMS`` to that ``ee.lock``): the updater checks
the zip against the bundle's own lock, and the broken zip must reach operation B.

    <folder>/<version>/kirocrew-factory-<commit12>.zip   the folder, zipped again
    <folder>/<version>/SHA256SUMS                        its one line
    <folder>/<version>/UPGRADE-NOTE.md                   the folder's note, the version in its first line
    <folder>/latest/latest.json                          the index

Served with ``python3 -m http.server <port> --bind 127.0.0.1 --directory <folder>``, its address
is ``http://127.0.0.1:<port>``: a gateway takes ``http://`` to this machine (release.md).

``setting`` writes ``release_channel: <address>`` into the one ``settings:`` of the export file,
in place (a line there before is replaced), for ``ee-config plan`` and ``apply``. Standard
library only.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

USAGE = __doc__.split("\n\n")[1]
SETTING = "release_channel"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pin(folder: Path) -> None:
    """The folder's ``ee.lock`` pins its EE zip as it is now, and ``SHA256SUMS`` lists that
    ``ee.lock``: the updater's ``tools/ee_pin.py zip`` reads the bundle's own lock, so a zip that
    ``break-bundle.py`` changed would stop the update at that check (result ``check``) before
    operation B could fail at a step of its own."""
    zips = sorted((folder / "ee").glob("issue-radar-ee-*.zip"))
    lock = folder / "ee.lock"
    if len(zips) != 1 or not lock.is_file():
        raise SystemExit(f"u-channel: {folder} has no ee.lock and one EE zip in ee/")
    lines = lock.read_text(encoding="utf-8").splitlines()
    at = [i for i, ln in enumerate(lines) if ln.strip().startswith("sha256=")]
    if len(at) != 1:
        raise SystemExit(f"u-channel: {lock} has {len(at)} sha256 lines, not one")
    lines[at[0]] = f"sha256={_sha(zips[0])}"
    lock.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sums = folder / "SHA256SUMS"
    if sums.is_file():
        out = []
        for line in sums.read_text(encoding="utf-8").splitlines():
            digest, sep, rel = line.partition("  ")
            out.append(f"{_sha(lock)}  {rel}" if sep and rel.lstrip("*") == "ee.lock" else line)
        sums.write_text("\n".join(out) + "\n", encoding="utf-8")


def make(folder: Path, like: Path, out: Path) -> str:
    """Write the channel; return its index's version."""
    notice = (json.loads(like.read_text(encoding="utf-8")).get("notice") or {})
    version, kirocrew, previous = notice.get("version"), notice.get("kirocrew"), notice.get("installed")
    if not version or not kirocrew:
        raise SystemExit(f"u-channel: {like} has no notice with a version and a Kiro Crew: take U-before first")
    commit = (folder / "COMMIT").read_text(encoding="utf-8").strip() if (folder / "COMMIT").is_file() else ""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SystemExit(f"u-channel: {folder} has no COMMIT: give the unpacked bundle folder")
    note = folder / "UPGRADE-NOTE.md"
    if not note.is_file():
        raise SystemExit(f"u-channel: {folder} has no UPGRADE-NOTE.md")
    pin(folder)
    name = f"kirocrew-factory-{commit[:12]}"
    dest = out / version
    dest.mkdir(parents=True, exist_ok=True)
    bundle = dest / f"{name}.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_symlink():
                raise SystemExit(f"u-channel: {p} is a link; a bundle holds none")
            if p.is_file():
                z.write(p, f"{name}/{p.relative_to(folder).as_posix()}")
    sha = _sha(bundle)
    (dest / "SHA256SUMS").write_text(f"{sha}  {bundle.name}\n", encoding="utf-8")
    lines = note.read_text(encoding="utf-8").splitlines()
    (dest / "UPGRADE-NOTE.md").write_text("\n".join([f"# Upgrade note: {version}", *lines[1:]]) + "\n", encoding="utf-8")
    index = {"version": version, "commit": commit, "bundle": bundle.name, "sha256": sha, "kirocrew": kirocrew,
             "previous": previous, "published": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    (out / "latest").mkdir(parents=True, exist_ok=True)
    (out / "latest" / "latest.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    return version


def setting(export: Path, address: str) -> None:
    """``release_channel: <address>`` in the one ``settings:`` block of *export*."""
    if not re.fullmatch(r"https?://[^\s'\"#?]+", address):
        raise SystemExit(f"u-channel: {address!r} is not a channel address")
    lines = export.read_text(encoding="utf-8").splitlines()
    at = [i for i, ln in enumerate(lines) if re.fullmatch(r"\s*settings:\s*", ln)]
    if len(at) != 1:
        raise SystemExit(f"u-channel: {export} has {len(at)} settings: blocks, not one (one repository)")
    head = lines[at[0]]
    inner = " " * (len(head) - len(head.lstrip()) + 2)
    end = at[0] + 1
    while end < len(lines) and (not lines[end].strip() or lines[end].startswith(inner)):
        end += 1
    block = [ln for ln in lines[at[0] + 1:end] if not ln.startswith(f"{inner}{SETTING}:")]
    lines[at[0] + 1:end] = [*block, f"{inner}{SETTING}: {address}"]
    export.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) == 7 and argv[1] == "make" and argv[3] == "--like" and argv[5] == "--out":
        version = make(Path(argv[2]), Path(argv[4]), Path(argv[6]))
        print(f"channel of {version} in {argv[6]}")
        return 0
    if len(argv) == 4 and argv[1] == "setting":
        setting(Path(argv[2]), argv[3])
        print(f"{SETTING}: {argv[3]} in {argv[2]}")
        return 0
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

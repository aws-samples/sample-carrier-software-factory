#!/usr/bin/env python3
"""Make the broken bundle of trial B (``docs/designs/operation-b-upgrade.md``, "The trial's checks").

    python3 break-bundle.py <unpacked installer bundle folder>

The folder is N's installer bundle, unpacked (``tools/build_bundle.py``): ``COMMIT``,
``SHA256SUMS`` and the EE zip under ``ee/``. In the EE zip, one line goes at the end of the app's
``backend/routes.py`` so that the app does not load. Then the zip's ``MANIFEST.sha256`` and the
bundle's ``SHA256SUMS`` are written again. The bundle passes the upgrade's checks of steps 1 to 8
(its sums match) and fails step 9 (the app does not answer). Work on a copy: the folder is changed
in place. Standard library only.
"""
from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

#: The line that keeps the app from loading. Its text says where it came from.
BREAK = 'raise ImportError("broken on purpose by break-bundle.py (trial B): this release must not load")\n'
ROUTES = "app/issue-radar-ee/backend/routes.py"
MANIFEST = "app/issue-radar-ee/MANIFEST.sha256"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def break_zip(zip_path: Path) -> str:
    """Rewrite the EE zip with the line added and MANIFEST.sha256 written again; return the
    name of the file it changed."""
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i) for i in infos}
    tops = {n.split("/", 1)[0] for n in data}
    if len(tops) != 1:
        raise SystemExit(f"break-bundle: {zip_path.name} does not hold one folder ({', '.join(sorted(tops))})")
    top = tops.pop()
    routes, manifest = f"{top}/{ROUTES}", f"{top}/{MANIFEST}"
    if routes not in data or manifest not in data:
        raise SystemExit(f"break-bundle: {zip_path.name} has no {ROUTES} or {MANIFEST}")
    if data[routes].endswith(BREAK.encode()):
        raise SystemExit(f"break-bundle: {zip_path.name} is broken already")
    text = data[routes]
    data[routes] = text + (b"" if text.endswith(b"\n") or not text else b"\n") + BREAK.encode()
    # MANIFEST.sha256: "<sha256>  <path under app/issue-radar-ee/>" for every other file, as
    # build-release.sh writes it; only the changed file's line changes.
    rel = ROUTES.removeprefix("app/issue-radar-ee/")
    lines = data[manifest].decode("utf-8").splitlines()
    out, found = [], False
    for line in lines:
        digest, path = line.split("  ", 1)
        if path == rel:
            line, found = f"{_sha(data[routes])}  {path}", True
        out.append(line)
    if not found:
        raise SystemExit(f"break-bundle: {MANIFEST} does not list {rel}")
    data[manifest] = ("\n".join(out) + "\n").encode("utf-8")
    tmp = zip_path.with_name(zip_path.name + ".new")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for i in infos:
            z.writestr(i, data[i.filename])
    tmp.replace(zip_path)
    return routes


def rewrite_sums(bundle: Path, changed: str) -> None:
    """SHA256SUMS of the bundle with the zip's new sum; every other line as it was."""
    sums = bundle / "SHA256SUMS"
    out = []
    for line in sums.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        digest, rel = line.split("  ", 1)
        if rel.lstrip("*") == changed:
            line = f"{_sha((bundle / changed).read_bytes())}  {rel}"
        out.append(line)
    sums.write_text("\n".join(out) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    bundle = Path(argv[1])
    if not (bundle / "SHA256SUMS").is_file() or not (bundle / "COMMIT").is_file():
        print(f"break-bundle: {bundle} is not an unpacked installer bundle (no SHA256SUMS or COMMIT)", file=sys.stderr)
        return 2
    zips = sorted((bundle / "ee").glob("issue-radar-ee-*.zip"))
    if len(zips) != 1:
        print(f"break-bundle: {bundle}/ee holds {len(zips)} EE zips, not one", file=sys.stderr)
        return 2
    changed = break_zip(zips[0])
    rewrite_sums(bundle, str(zips[0].relative_to(bundle)))
    print(f"broken: {changed} in {zips[0].relative_to(bundle)}; MANIFEST.sha256 and SHA256SUMS written again")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

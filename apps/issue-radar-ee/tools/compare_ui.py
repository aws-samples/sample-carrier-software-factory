#!/usr/bin/env python3
"""Compare the committed built UI with a rebuild of it (#409).

    python3 apps/issue-radar-ee/tools/compare_ui.py <committed folder> <rebuilt folder>

Both folders are compared file by file, by sha256 of the content. Printed: the files that
differ, the files missing from the committed folder (the rebuild has them), the files extra
in it (the rebuild has none), and the one command that rebuilds. Exit 0 when all three lists
are empty, 1 when any is not, 2 when a folder does not exist.

The folders are normally ``apps/issue-radar-ee/app/issue-radar-ee/ui/dist`` and the same
path under a ``build-ui.sh --out <dir>`` (``tools/build-ui.sh``).
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REBUILD = "bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>"


def digests(root: Path) -> dict[str, str]:
    """Every file under *root* by its path relative to *root*, as its sha256."""
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def compare(committed: Path, rebuilt: Path) -> tuple[list[str], list[str], list[str]]:
    """The files that differ, are missing from *committed*, and are extra in it."""
    have, want = digests(committed), digests(rebuilt)
    differ = sorted(p for p in have.keys() & want.keys() if have[p] != want[p])
    missing = sorted(want.keys() - have.keys())
    extra = sorted(have.keys() - want.keys())
    return differ, missing, extra


def report(differ: list[str], missing: list[str], extra: list[str]) -> str:
    """The lists as text, then the command when any list is not empty."""
    if not (differ or missing or extra):
        return "the committed built UI is the same as the rebuild\n"
    lines: list[str] = []
    for title, names in (("differ", differ), ("missing", missing), ("extra", extra)):
        lines.append(f"{title} ({len(names)}):")
        lines.extend(f"  {name}" for name in names)
    lines.append("the committed built UI is not the rebuild of its sources; rebuild it with:")
    lines.append(f"  {REBUILD}")
    lines.append("and commit apps/issue-radar-ee/app/issue-radar-ee/ui/dist and apps/issue-radar-ee/core-patches/core-versions")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write(__doc__.split("\n\n")[1] + "\n")
        return 2
    committed, rebuilt = Path(argv[0]), Path(argv[1])
    for folder in (committed, rebuilt):
        if not folder.is_dir():
            sys.stderr.write(f"compare_ui: no folder {folder}\n")
            return 2
    differ, missing, extra = compare(committed, rebuilt)
    sys.stdout.write(report(differ, missing, extra))
    return 1 if differ or missing or extra else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

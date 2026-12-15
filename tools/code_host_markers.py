#!/usr/bin/env python3
"""What the factory does on one code host and not yet on the other (#545).

A merge request that changes what the merger, the review, the tier job or an `ee-crew` command
does on one code host makes the same change for the other, or names an open issue for it
(`AGENTS.md`, "The merge request"). The code says so where it branches: a comment with
`GitLab only (#<issue>)` or `GitHub only (#<issue>)`, the issue being the one that brings the
other code host along. This lists those markers.

    python3 tools/code_host_markers.py           # the markers, one per line; exit 1 when one has no issue
    python3 tools/code_host_markers.py --note    # the release note's section "Differs by code host"

`tests/test_code_host_markers.py` fails on a marker without its issue. Standard library only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
EE = "apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend"
#: Where the merger, the review, the tier job and the `ee-crew` commands live. The merger's
#: script `merger/factory-merger.py` is built from `merger/merger.py` and `factory/` and is left
#: out, or each marker would be listed twice.
FOLDERS = ("merger", "review", "factory")
FILES = (f"{EE}/ee_shim.py", f"{EE}/ee_shim_upload.py", f"{EE}/ee_uploads.py")
SKIP = ("merger/factory-merger.py",)
SUFFIXES = (".py", ".sh", ".yml", ".yaml")
MARKER = re.compile(r"\b(GitLab|GitHub)[ -]only\b", re.IGNORECASE)
WITH_ISSUE = re.compile(r"\b(GitLab|GitHub) only \(#(\d+)\)")
NOTE_HEAD = "## Differs by code host"


class Marker(NamedTuple):
    path: str
    line: int
    host: str          # "GitLab" or "GitHub"; "" when the marker has not the form
    issue: int | None  # the issue that brings the other code host along
    text: str


def sources(root: Path = ROOT) -> list[Path]:
    found = [p for folder in FOLDERS for p in sorted((root / folder).rglob("*"))
             if p.is_file() and p.suffix in SUFFIXES and p.relative_to(root).as_posix() not in SKIP]
    return found + [root / f for f in FILES if (root / f).is_file()]


def markers(root: Path = ROOT) -> list[Marker]:
    out = []
    for path in sources(root):
        rel = path.relative_to(root).as_posix()
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not MARKER.search(line):
                continue
            hit = WITH_ISSUE.search(line)
            out.append(Marker(rel, n, hit.group(1) if hit else "", int(hit.group(2)) if hit else None, line.strip()))
    return out


def note(found: list[Marker]) -> str:
    """The section for the release note: one line per issue, with the code host it works on."""
    by_issue: dict[int, tuple[str, list[str]]] = {}
    for m in found:
        if m.issue is not None:
            host, paths = by_issue.setdefault(m.issue, (m.host, []))
            if m.path not in paths:
                paths.append(m.path)
    lines = [NOTE_HEAD, ""]
    if not by_issue:
        lines.append("Nothing: the factory does the same on GitLab and GitHub.")
    for issue in sorted(by_issue):
        host, paths = by_issue[issue]
        other = "GitHub" if host == "GitLab" else "GitLab"
        lines.append(f"- On {host} only, not yet on {other}: #{issue} ({', '.join(f'`{p}`' for p in paths)}).")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    found = markers()
    if "--note" in argv:
        sys.stdout.write(note(found))
        return 0
    bad = [m for m in found if m.issue is None]
    for m in found:
        print(f"{m.path}:{m.line}: {m.host or '?'} only, #{m.issue if m.issue else '?'}")
    for m in bad:
        print(f"{m.path}:{m.line}: a code-host marker without `GitLab only (#<issue>)` or "
              f"`GitHub only (#<issue>)`: {m.text}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

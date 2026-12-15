"""What the release zip ships is for external users: no internal tools or hosts.

Run: uv run --no-project --with pytest pytest tests/install

The files are the inputs tools/build-release.sh copies from the source tree
(every ``$SRC/<path>``), the package it builds into the wheel and vendor/
(src/kirocrew_ee), and docs/modules/, which the factory bundle ships as ee-docs/.

The built UI the script copies (app/issue-radar-ee/ui/dist/, #410) is scanned as its sources,
ui/issue-radar-ee/: the rest of the built files is the core's website/ code, and its syntax
grammars name things such as Qt's "ToolBox" widget.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BANNED = re.compile(
    r"toolbox|midway auth|\bmwinit\b|aws\.dev|corp\.amazon|code\.amazon\.com|w\.amazon\.com|a2z\.com"
    r"|\bisengard\b|\bbrazil\b|\bkcws",
    re.IGNORECASE,
)


def shipped() -> list[Path]:
    script = (REPO / "tools" / "build-release.sh").read_text()
    roots = {REPO / "src" / "kirocrew_ee", REPO / "docs" / "modules", REPO / "ui" / "issue-radar-ee"}
    for rel in re.findall(r"\$SRC/([A-Za-z0-9_./-]+)", script):
        if rel.startswith("app/issue-radar-ee/ui/dist"):
            continue
        p = REPO / rel
        # core-patches/kc$CORE_VER: the match stops at the variable.
        roots.add(p if p.exists() else p.parent)
    files: set[Path] = set()
    for r in roots:
        files.update([r] if r.is_file() else (f for f in r.rglob("*") if f.is_file() and "__pycache__" not in f.parts))
    return sorted(files)


def test_shipped_files_name_no_internal_tools_or_hosts() -> None:
    files = shipped()
    assert REPO / "install.sh" in files and REPO / "INSTALL.md" in files
    hits = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if BANNED.search(line):
                hits.append(f"{f.relative_to(REPO)}:{n}: {line.strip()[:120]}")
    assert not hits, "\n".join(hits)

"""#699 (moved from #697): the tracked text is in English, and the Markdown records decisions
as dated statements, never as the owner's direct speech.

Two patterns, each with a case it finds and one it does not:

- Cyrillic letters, in any tracked text file. Two exceptions: `tests/test_docs_gate.py`, which
  tests file names with Cyrillic on purpose, and the built UI under `ui/dist/`.
- The owner's direct speech, `owner[^"\\n]{0,60}: "`, in `*.md` files only. Outside Markdown the
  same form is code (a dict key `"owner": "..."` in a test, for example).

The Cyrillic letters in this file are written as escapes, so it does not find itself.
"""

from __future__ import annotations

import os
import re
import subprocess

import pytest

from harness import ROOT

CYRILLIC = re.compile("[\u0410-\u044f\u0401\u0451]")
SPEECH = re.compile(r'owner[^"\n]{0,60}: "')
NOT_CHECKED = ("tests/test_docs_gate.py",)
NOT_CHECKED_UNDER = ("apps/issue-radar-ee/app/issue-radar-ee/ui/dist/",)


def _tracked_text() -> list[tuple[str, str]]:
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], check=True, capture_output=True, text=True)
    files = []
    for path in out.stdout.split("\0"):
        full = os.path.join(ROOT, path)
        if not path or not os.path.isfile(full) or os.path.islink(full):
            continue
        data = open(full, "rb").read()
        if b"\0" in data:
            continue  # binary
        try:
            files.append((path, data.decode("utf-8")))
        except UnicodeDecodeError:
            continue
    return files


def _hits(files: list[tuple[str, str]], pattern: re.Pattern) -> list[str]:
    return [f"{path}:{n}: {line.strip()[:120]}" for path, text in files
            for n, line in enumerate(text.splitlines(), 1) if pattern.search(line)]


def test_the_patterns_find_what_they_are_for_and_nothing_else():
    russian = "\u043d\u0435 \u0441\u0438\u043b\u044c\u043d\u043e"  # two Russian words
    assert CYRILLIC.search(f"(the owner: \"{russian}\")") and CYRILLIC.search("\u0401\u0436")
    assert not CYRILLIC.search("Decided 2026-11-15: accepted, not guarded. ü é ß")
    assert SPEECH.search('The owner, 2026-11-29: "a careful start is advice".')
    assert SPEECH.search('(the owner, 2026-11-22, #304: "every gateway")')
    assert not SPEECH.search("Decided 2026-11-29: a careful start is advice; the person chooses.")
    assert not SPEECH.search("(#340, the owner's decision of 2026-11-23: the same holds for the upgrade)")
    assert not SPEECH.search('reports kept by the owner, titled "Final Install check"')


@pytest.mark.repo_wide
def test_no_tracked_text_file_holds_cyrillic():
    files = [(p, t) for p, t in _tracked_text() if p not in NOT_CHECKED and not p.startswith(NOT_CHECKED_UNDER)]
    assert any(p == "DESIGN.md" for p, _ in files)
    hits = _hits(files, CYRILLIC)
    assert not hits, "\n".join(hits)


@pytest.mark.repo_wide
def test_no_markdown_file_quotes_the_owner():
    files = [(p, t) for p, t in _tracked_text() if p.endswith(".md")]
    assert any(p.startswith("docs/designs/") for p, _ in files)
    hits = _hits(files, SPEECH)
    assert not hits, "\n".join(hits)

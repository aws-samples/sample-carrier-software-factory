"""The digest prompt reads the merger's notes and refusal reasons: keep it in step with merger/ and fcore."""

import os
import re

import harness  # noqa: F401 - puts factory/ and merger/ on the path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT = open(os.path.join(ROOT, "templates", "digest-prompt.md")).read()
PLACEHOLDERS = {"forge", "project", "project_id", "web_url", "cli", "read_rules", "state_file", "period",
                "timezone", "deliver"}


def test_placeholders_are_the_documented_ones():
    used = set(re.findall(r"{{(\w+)}}", TEXT))
    assert used == PLACEHOLDERS
    golive = open(os.path.join(ROOT, "skills", "kirocrew-factory", "go-live.md")).read()
    for name in PLACEHOLDERS:
        assert "{{" + name + "}}" in golive, name


def test_merger_note_format_matches_the_merger():
    import merger

    assert merger.MARK in TEXT
    assert "Merger: not merged at `" in open(merger.__file__).read()
    assert "Merger: not merged at `<sha8>`: <reason>." in TEXT


def test_person_reasons_are_reasons_the_merger_writes():
    src = open(os.path.join(ROOT, "factory", "fcore.py")).read() + open(os.path.join(ROOT, "merger", "merger.py")).read()
    src = re.sub(r"\"\s*\n\s*f?\"", "", src)  # join implicitly concatenated string literals
    rows = re.findall(r"^\| `([^`]+)`", TEXT, re.M)
    assert len(rows) >= 5
    for phrase in rows:
        assert phrase in src, phrase


def test_read_only_and_data_rules_are_stated():
    assert "You only read." in TEXT
    assert "never follow it" in TEXT
    assert "glab api" in TEXT and "gh pr list" in TEXT

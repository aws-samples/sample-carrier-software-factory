"""#192: every dashboard address the backend builds opens this app's own page.

`/issue-radar` is the built-in radar's route: on the factory gateway it opens a
page that reads none of `needs`, `request` or the repository.
"""

from __future__ import annotations

import ast
from pathlib import Path

from kirocrew_ee.issue_radar.backend import app_page, ci_watch, ee_github_return, ee_owner_cmd

BACKEND = Path(app_page.__file__).resolve().parent


def test_the_page_is_the_apps_own():
    assert app_page.PAGE == "/apps/issue-radar-ee"
    assert ee_github_return.PAGE == app_page.PAGE


def test_the_ee_owner_link_and_the_ci_note_open_the_apps_page():
    rec = {"project": "ee-probe/calc", "provider": "gitlab", "host": "gitlab.example.test", "id": "b" * 12}
    assert ee_owner_cmd.page_link(rec).startswith(app_page.PAGE + "?")
    assert ci_watch._APP_URL == app_page.PAGE


def _leading_text(node: ast.AST) -> str | None:
    """The text a string constant or an f-string starts with."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and node.values and isinstance(node.values[0], ast.Constant):
        return str(node.values[0].value)
    return None


def test_no_backend_string_is_an_address_on_the_built_in_radars_page():
    found = []
    for path in sorted(BACKEND.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            text = _leading_text(node)
            if text and text.startswith("/issue-radar") and not text.startswith("/issue-radar-ee"):
                found.append(f"{path.relative_to(BACKEND)}:{node.lineno}: {text[:60]}")
    assert found == []

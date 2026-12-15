"""The installer states what an EE role may do in ONE place, built from EE's own table.

`ee-permissions.json` is a copy of Issue Radar EE's `docs/modules/permissions.json`; the table
in go-live step 1 is built from it by `tools/ee_permissions.py`. These tests fail when the
table was edited by hand, when another text states a role's rights again, or (with an EE
checkout at hand) when the copy is not EE's file.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_bundle  # noqa: E402
import ee_permissions  # noqa: E402

from test_bundle import git, setup  # noqa: E402,F401 - setup is a fixture

SKILL = ROOT / "skills" / "kirocrew-factory"
DATA = ee_permissions.load()
ROLES = ("operator", "automation", "triager", "merger", "crew")


def _block(text: str) -> str:
    return text[text.index(ee_permissions.BEGIN):text.index(ee_permissions.END)]


def test_the_copy_has_the_five_roles():
    assert tuple(DATA["roles"]) == ROLES
    for role, row in DATA["roles"].items():
        assert row["gitlab"]["level_name"] and row["gitlab"]["scopes"] and row["github"], role


def test_the_go_live_table_is_built_from_the_copy():
    text = ee_permissions.GUIDE.read_text(encoding="utf-8")
    assert text.count(ee_permissions.BEGIN) == 1 and text.count(ee_permissions.END) == 1
    assert ee_permissions.guide_with(ee_permissions.render(DATA), text) == text, \
        "go-live.md is out of date: run `python3 tools/ee_permissions.py --write`"
    assert ee_permissions.main([]) == 0


@pytest.mark.parametrize("role", ROLES)
def test_each_row_says_what_ee_says(role):
    row = DATA["roles"][role]
    (line,) = [x for x in _block(ee_permissions.GUIDE.read_text(encoding="utf-8")).splitlines()
               if f"(EE {'role per crew' if role == 'crew' else f'`{role}`'})" in x]
    _, _label, gitlab, github, _ = (c.strip() for c in line.split("|"))
    assert row["gitlab"]["level_name"] in gitlab
    assert re.findall(r"`([a-z_]+)`", gitlab) == row["gitlab"]["scopes"]
    perms, rest = ee_permissions.github(DATA, role)
    # Everything EE gives the role is in the row, and nothing EE does not give it.
    stated = dict(re.findall(r"(Issues|Pull requests|Contents|Checks|Commit statuses|Actions|Workflows|Environments): "
                             r"(Read and write|Read-only)", github.split(". ")[0]))
    names, access = DATA["github_names"], DATA["github_access"]
    assert stated == {names[n]: access[a] for n, a in perms.items()}
    for opt in rest:
        assert f"{opt['when']}: add {ee_permissions.github_line(DATA, opt['github'])}." in github


def test_the_factory_merger_row_covers_what_the_merger_calls():
    """`merger/factory-merger.py` on GitHub merges and deletes the branch (Contents), updates
    a branch and comments (Pull requests), closes and comments on issues (Issues), reads
    check runs, commit statuses and workflow runs. EE lists the last three as "with the
    factory merger"; the installer always runs it."""
    perms, rest = ee_permissions.github(DATA, "merger")
    # EE #570: Workflows: Read and write is the merger's own right (and a crew's), no option.
    # EE #713: Environments: Read-only, for the setup check's read of the Kiro key's environment.
    assert perms == {"contents": "write", "pull_requests": "write", "checks": "read", "statuses": "read",
                     "workflows": "write", "environments": "read", "issues": "write", "actions": "read"}
    assert {o["id"] for o in rest} == {"factory-rerun"}
    crew, crew_rest = ee_permissions.github(DATA, "crew")
    assert crew["workflows"] == "write" and "workflows" not in {o["id"] for o in crew_rest}
    source = (ROOT / "merger" / "factory-merger.py").read_text(encoding="utf-8")
    for call in ("/pulls/{mr.number}/merge", "/pulls/{mr.number}/update-branch", "/issues/{issue}/comments",
                 "/commits/{mr.head}/check-runs", "/commits/{mr.head}/status", "/actions/runs?head_sha=",
                 "/actions/runs/{w['id']}/rerun"):
        assert call in source, call


def test_automation_writes_issues_and_the_guide_says_why():
    """The first GitHub beta: the guide said "read-only", the App got Issues: Read-only, and
    ordinary chats could no longer comment (EE #48)."""
    assert DATA["roles"]["automation"]["github"]["issues"] == "write"
    assert [n for n, a in DATA["roles"]["automation"]["github"].items() if a == "write"] == ["issues"]
    text = ee_permissions.GUIDE.read_text(encoding="utf-8")
    assert "Automation's Issues permission is Read and write on purpose" in text


#: A role's rights written out again outside the built table. The factory's own tokens (CI
#: read, CI comment, Factory Costs) are not EE roles and keep their lines.
RESTATED = [
    r"read-only permissions \(EE's setup page lists them\)",
    r"GitHub App that only reads",
    r"EE only reads with it",
    r"`contents`, `pull_requests`, `issues` write",
    r"`contents: write`, `pull_requests: write`, `issues: write`",
    r"\(Reporter, `api`\), an automation token",
    r"Developer, scopes `api`, `write_repository`",
    r"Contents, Pull requests and Issues read and write",
    r"permissions in\s+`merger/README\.md`",
]


@pytest.mark.parametrize("path", ["skills/kirocrew-factory/go-live.md", "skills/kirocrew-factory/setup.md",
                                  "merger/README.md"])
def test_no_other_text_states_a_roles_rights_again(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    if path.endswith("go-live.md"):
        text = text.replace(_block(text), "")
    for pattern in RESTATED:
        assert not re.search(pattern, text), f"{path} states a role's rights itself: {pattern}"
    assert "step 1" in text  # it points at the table instead


def test_the_merger_token_command_uses_the_tables_level_and_scope():
    """go-live shows one command that creates the merger's GitLab token."""
    text = ee_permissions.GUIDE.read_text(encoding="utf-8")
    (m,) = re.findall(r"-f name=factory-merger -F access_level=(\d+) -f 'scopes\[\]=([a-z_]+)'", text)
    g = DATA["roles"]["merger"]["gitlab"]
    assert (int(m[0]), [m[1]]) == (g["level"], g["scopes"])


# --- the copy is EE's own file -------------------------------------------------------------


EE_TREE = Path(os.environ.get("IR_EE_REPO") or ROOT / "apps" / "issue-radar-ee")


@pytest.mark.repo_wide  # #407: a change of EE's table alone selects no test of this file
@pytest.mark.skipif(not (EE_TREE / ee_permissions.EE_FILE).is_file(),
                    reason="no EE tree: set IR_EE_REPO to an issue-radar-ee checkout")
def test_the_copy_equals_ees_file():
    """The copy is EE's table byte for byte: EE's own tree in this repository
    (`apps/issue-radar-ee`), or the checkout `IR_EE_REPO` names. #407: !402 changed EE's table
    only, and the release bundle then refused the head."""
    theirs = EE_TREE / ee_permissions.EE_FILE
    assert ee_permissions.COPY.read_bytes() == theirs.read_bytes(), \
        f"run `python3 tools/ee_permissions.py --from {EE_TREE} --write`"


def _with_copy(repo: Path, text: str) -> None:
    (repo / "ee-permissions.json").write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "copy")
    git(repo, "tag", "-f", "v0.1.0")  # a bundle is built from a tagged commit only (#74)


def _ee_with_table(ee_repo: Path, repo: Path, tmp_path: Path, text: str) -> Path:
    """Give the fake EE checkout a permission table, and pin the installer to that commit."""
    from test_bundle import lock_text, make_ee_zip

    git(ee_repo, "checkout", "-q", "--", ".")
    (ee_repo / "docs" / "modules" / "permissions.json").write_text(text)
    git(ee_repo, "add", "-A")
    git(ee_repo, "commit", "-q", "-m", "table")
    commit = git(ee_repo, "rev-parse", "HEAD")
    zips = tmp_path / "second"
    zips.mkdir()
    ee = make_ee_zip(zips, commit=commit)
    (repo / "ee.lock").write_text(lock_text(ee, commit=commit))
    return ee


def test_the_bundle_refuses_a_copy_that_is_not_the_pinned_ees(setup, tmp_path):  # noqa: F811
    repo, _ee, ee_repo, out = setup
    ee = _ee_with_table(ee_repo, repo, tmp_path, json.dumps({"roles": {"automation": "theirs"}}))
    _with_copy(repo, json.dumps({"roles": {"automation": "ours"}}))
    with pytest.raises(SystemExit, match="ee-permissions.json is not docs/modules/permissions.json"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)
    _with_copy(repo, json.dumps({"roles": {"automation": "theirs"}}))
    assert build_bundle.build(repo, ee, ee_repo, "HEAD", out)[0].is_file()


def test_the_bundle_refuses_a_missing_copy_when_ee_has_a_table(setup, tmp_path):  # noqa: F811
    repo, _ee, ee_repo, out = setup
    ee = _ee_with_table(ee_repo, repo, tmp_path, "{}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pin")
    with pytest.raises(SystemExit, match="ee-permissions.json is not"):
        build_bundle.build(repo, ee, ee_repo, "HEAD", out)


def test_an_ee_release_from_before_the_table_is_not_compared(setup):  # noqa: F811
    repo, ee, ee_repo, out = setup
    _with_copy(repo, "{}\n")
    assert build_bundle.build(repo, ee, ee_repo, "HEAD", out)[0].is_file()


def test_the_tool_reports_a_stale_guide(tmp_path, monkeypatch):
    guide = tmp_path / "go-live.md"
    guide.write_text(f"x\n{ee_permissions.BEGIN}\nold\n{ee_permissions.END}\ny\n")
    monkeypatch.setattr(ee_permissions, "GUIDE", guide)
    monkeypatch.setattr(ee_permissions, "ROOT", tmp_path)
    assert ee_permissions.main([]) == 1 and "old" in guide.read_text()
    assert ee_permissions.main(["--write"]) == 0
    assert guide.read_text() == f"x\n{ee_permissions.render(DATA)}\ny\n"
    assert subprocess.run([sys.executable, str(ROOT / "tools" / "ee_permissions.py")]).returncode == 0

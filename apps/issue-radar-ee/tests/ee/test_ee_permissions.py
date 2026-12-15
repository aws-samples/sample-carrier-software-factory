"""EE #48: one table of what each role may read and write (``ee_permissions``).

The table is data; these tests hold the other places to it: the three generated
files, the shim's write allowlist for an agent that acts as automation, and the
access check's levels. The GitHub App side of the access check is in
``test_ee_github_app_verify.py``; the setup page's texts in
``ui/tests-ee/EePermissions.test.tsx``. Nothing here was checked against a code host.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_permissions as perms
from kirocrew_ee.issue_radar.backend import ee_setup_routes, ee_shim, identity

from .test_ee_config import cfg  # noqa: F401 - a fixture
from .test_ee_github_app_verify import ALL_FALSE, _codes, _verify, gh  # noqa: F401 - gh is a fixture
from .test_ee_setup_routes import gw  # noqa: F401 - a fixture

ROOT = Path(perms.__file__).resolve().parents[4]
#: Run from a source checkout (the generated files are not part of an installed package).
IN_CHECKOUT = (ROOT / "docs/modules/identities.md").is_file()


# ---------------------------------------------------------------- the table


def test_the_table_has_the_five_roles_and_only_known_names():
    assert tuple(perms.TABLE) == perms.ROLES == ("operator", "automation", "triager", "merger", "crew")
    assert {perms.OPERATOR, perms.AUTOMATION, perms.TRIAGER, perms.MERGER} == {
        identity.OPERATOR, identity.AUTOMATION, identity.TRIAGER, identity.MERGER}
    for role, row in perms.TABLE.items():
        for grant in (row["github"], *(o["github"] for o in row["options"])):
            assert set(grant) <= set(perms.GITHUB_NAMES), role
            assert set(grant.values()) <= {perms.READ, perms.WRITE}, role
        assert row["gitlab"]["level"] in perms.GITLAB_LEVELS and row["gitlab"]["scopes"], role
        assert len({o["id"] for o in row["options"]}) == len(row["options"]), role
        # An option adds a right; it never repeats what the role has anyway.
        for o in row["options"]:
            assert all(row["github"].get(p) != access for p, access in o["github"].items()), (role, o["id"])
    assert perms.table_role("crew:c_16218cc3") == "crew" and perms.table_role("merger") == "merger"


def test_what_must_never_be_in_the_table():
    """The two product rules, as far as a permission list can hold them: nothing
    but the merger merges without a person, and no role can change the rules."""
    for role in perms.ROLES:
        most = perms.github(role, options=True)
        assert "administration" not in most and "organization_administration" not in most
    # GitHub merges through Contents: write. A crew has it to push its branch (branch
    # rules keep it off the default branch); automation and the triager never do.
    for role in (perms.AUTOMATION, perms.TRIAGER):
        assert not perms.may_write(role, "contents")
        assert not perms.may_write(role, "pull_requests")
        assert perms.gitlab_level(role) < 40
    # The person does not merge from the dashboard: no Contents: write unless they
    # turn on the design chat, which pushes to a feature/ branch.
    assert perms.github(perms.OPERATOR)["contents"] == perms.READ
    assert perms.may_write(perms.OPERATOR, "contents") and not perms.may_write(perms.OPERATOR, "contents", options=False)
    # Automation: issues, and nothing else, with no "add only when".
    assert [p for p in perms.GITHUB_NAMES if perms.may_write(perms.AUTOMATION, p)] == ["issues"]
    assert perms.TABLE[perms.AUTOMATION]["options"] == []
    # The merger is the one Maintainer; nobody is above it.
    assert perms.gitlab_level(perms.MERGER) == 40 == max(perms.gitlab_level(r) for r in perms.ROLES)
    assert perms.TABLE[perms.MERGER]["gitlab"]["premium_level"] == 30


def test_a_token_role_asks_for_no_permission_only_apps_have():
    """#529: the operator is the person's fine-grained token, whose form has no Checks
    (GitHub offers it to Apps only), so the table must not ask a token for it."""
    assert perms.APP_ONLY == {"checks"}
    for role, row in perms.TABLE.items():
        assert row["github_account"] in (perms.APP, perms.TOKEN), role
        if row["github_account"] == perms.TOKEN:
            assert not perms.APP_ONLY & set(perms.github(role, options=True)), role
    assert [r for r, row in perms.TABLE.items() if row["github_account"] == perms.TOKEN] == [perms.OPERATOR]
    assert perms.github_line(perms.github(perms.OPERATOR)) == (
        "Issues: Read and write · Pull requests: Read and write · Contents: Read-only · "
        "Commit statuses: Read-only · Actions: Read-only")


def test_a_crew_and_the_merger_have_workflows_write_by_default():
    """#570: the owner's decision. Without it GitHub refuses a crew's push of a change under
    .github/workflows, and a merger without it cannot merge one; it is no option any more."""
    for role in (perms.CREW, perms.MERGER, "crew:c_1"):
        assert perms.github(role)["workflows"] == perms.WRITE, role
        assert "workflows" not in {o["id"] for o in perms.TABLE[perms.table_role(role)]["options"]}, role
        assert not [o for o in perms.TABLE[perms.table_role(role)]["options"] if "workflows" in o["github"]], role
    # Re-running a workflow run stays an option.
    assert perms.github(perms.CREW)["actions"] == perms.READ and perms.may_write(perms.CREW, "actions")
    for role in (perms.OPERATOR, perms.AUTOMATION, perms.TRIAGER):
        assert "workflows" not in perms.github(role, options=True), role


def test_the_lines_read_as_the_forges_name_things():
    assert perms.github_line(perms.github("triager")) == "Issues: Read and write · Contents: Read-only"
    assert perms.gitlab_line("crew:c_1") == "Developer; scopes `api` and `write_repository`"
    assert perms.gitlab_line("merger") == \
        "Maintainer on GitLab Free / Community Edition, Developer on Premium / Ultimate; scope `api`"
    assert perms.github("merger", options=True) == {
        "contents": "write", "pull_requests": "write", "checks": "read", "statuses": "read",
        "workflows": "write", "environments": "read", "issues": "write", "actions": "write"}


# -------------------------------------------------------- the generated files


@pytest.mark.skipif(not IN_CHECKOUT, reason="the generated files live in the source checkout")
def test_the_generated_files_equal_the_table():
    stale = [str(p.relative_to(ROOT)) for p, text in perms.generated(ROOT).items()
             if not p.is_file() or p.read_text(encoding="utf-8") != text]
    assert not stale, (f"out of date: {stale}; run `uv run --no-project python "
                       "src/kirocrew_ee/issue_radar/backend/ee_permissions.py --write`")
    data = json.loads((ROOT / "docs/modules/permissions.json").read_text(encoding="utf-8"))
    assert data == perms.as_data()
    ts = (ROOT / "ui/issue-radar-ee/ee/permissions.generated.ts").read_text(encoding="utf-8")
    assert json.loads(ts[ts.index("{"):ts.rindex("}") + 1]) == perms.as_data()


@pytest.mark.skipif(not IN_CHECKOUT, reason="reads the source checkout")
def test_the_setup_page_states_no_permission_of_its_own():
    """``setupCopy.ts`` builds its permission lines from the generated file: outside
    the problem texts it spells no ``<Permission>: <Access>`` grant and no token scope."""
    text = (ROOT / "ui/issue-radar-ee/ee/setupCopy.ts").read_text(encoding="utf-8")
    assert "from './permissions.generated'" in text
    block = text[text.index("const P = PERMISSIONS.roles"):]
    names = "|".join(map(re.escape, perms.GITHUB_NAMES.values()))
    spelled = re.findall(rf"(?:{names}): (?:Read and write|Read-only) ·", block)
    assert not spelled, spelled
    code = [line for line in text.splitlines() if not line.lstrip().startswith(("//", "/*", "*"))]
    assert not [line for line in code if "write_repository" in line or "'`api`'" in line]


@pytest.mark.skipif(not IN_CHECKOUT, reason="reads the source checkout")
def test_the_module_doc_carries_the_table_once():
    doc = (ROOT / "docs/modules/identities.md").read_text(encoding="utf-8")
    assert doc.count(perms.BEGIN) == 1 and doc.count(perms.END) == 1
    block = doc[doc.index(perms.BEGIN):doc.index(perms.END)]
    for role in perms.ROLES:
        assert f"| `{role}` |" in block
        assert perms.github_line(perms.github(role)) in block and perms.gitlab_line(role) in block


# ------------------------------------------------------------------ the shim

ISSUE_WRITES = [
    ("glab", ["issue", "note", "3", "-m", "hello"]),
    ("glab", ["issue", "update", "3", "--label", "bug"]),
    ("gh", ["issue", "comment", "3", "-b", "hello"]),
    ("gh", ["issue", "edit", "3", "--add-label", "bug"]),
    ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes", "-f", "body=hello"]),
    ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/3", "-f", "add_labels=bug"]),
    ("gh", ["api", "-X", "POST", "repos/o/r/issues/3/comments", "-f", "body=hello"]),
    ("gh", ["api", "-X", "POST", "repos/o/r/issues/3/labels", "-f", "labels[]=bug"]),
    ("gh", ["api", "-X", "DELETE", "repos/o/r/issues/3/labels/bug"]),
]
#: A write to each thing the table gives automation no write on, by CLI and by api.
OTHER_WRITES = {
    "pull_requests": [("gh", ["pr", "comment", "2", "-b", "x"]), ("glab", ["mr", "note", "2", "-m", "x"]),
                      ("gh", ["api", "-X", "POST", "repos/o/r/pulls", "-f", "title=x"]),
                      ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/2/approve"])],
    "contents": [("gh", ["api", "-X", "PUT", "repos/o/r/pulls/2/merge"]),
                 ("gh", ["api", "-X", "PUT", "repos/o/r/contents/README.md", "-f", "content=eA=="]),
                 ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/merge_requests/2/merge"])],
    "checks": [("gh", ["api", "-X", "POST", "repos/o/r/check-runs", "-f", "name=x"])],
    "statuses": [("gh", ["api", "-X", "POST", "repos/o/r/statuses/0123abc", "-f", "state=success"]),
                 ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/statuses/0123abc", "-f", "state=success"])],
    "actions": [("gh", ["run", "rerun", "1"]), ("gh", ["workflow", "run", "ci.yml"]), ("glab", ["ci", "run"]),
                ("glab", ["job", "retry", "1"]),
                ("gh", ["api", "-X", "POST", "repos/o/r/actions/runs/1/rerun"]),
                ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/pipeline", "-f", "ref=main"])],
    "workflows": [("gh", ["api", "-X", "PUT", "repos/o/r/contents/.github/workflows/ci.yml", "-f", "content=eA=="])],
    # #713: the merger reads the environment `factory`; an agent never changes one.
    "environments": [("gh", ["api", "-X", "PUT", "repos/o/r/environments/factory"])],
}


def test_the_shim_lets_automation_write_exactly_what_the_table_gives_it():
    """An agent that acts as automation: the shim's two write lists cover issues,
    which the table gives automation, and nothing the table does not."""
    assert ee_shim._WRITES_TO == "issues" and perms.may_write(perms.AUTOMATION, ee_shim._WRITES_TO, options=False)
    for tool, args in ISSUE_WRITES:
        assert ee_shim.agent_forge_check(tool, args)[0] is None, (tool, args)
    assert set(OTHER_WRITES) == set(perms.GITHUB_NAMES) - {"issues"}
    for permission, calls in OTHER_WRITES.items():
        assert not perms.may_write(perms.AUTOMATION, permission)
        for tool, args in calls:
            assert ee_shim.agent_forge_check(tool, args)[0], (permission, tool, args)


def test_the_shim_asks_the_table_not_its_own_lists(monkeypatch):
    """With a table that gives automation read-only issues (the other answer to
    #48's question), the same shim refuses an agent's comment and label."""
    row = {**perms.TABLE[perms.AUTOMATION], "github": {**perms.TABLE[perms.AUTOMATION]["github"], "issues": perms.READ}}
    monkeypatch.setitem(perms.TABLE, perms.AUTOMATION, row)
    for tool, args in ISSUE_WRITES:
        why = ee_shim.agent_forge_check(tool, args)[0]
        assert why and ("not a read or an allowed write" in why or " api` " in why), (tool, args, why)
    # Reads are not the table's business: they stay.
    assert ee_shim.agent_forge_check("gh", ["issue", "view", "3"]) == (None, [])
    assert ee_shim.agent_forge_check("glab", ["api", "projects/ee-probe%2Fcalc/issues/3"]) == (None, [])


# ------------------------------------------------- the access check's levels

LEVELS = {10: {"pull": True}, 20: {"pull": True, "triage": True}, 30: {"pull": True, "triage": True, "push": True},
          40: {"pull": True, "triage": True, "push": True, "maintain": True},
          50: {"pull": True, "triage": True, "push": True, "maintain": True, "admin": True}}


@pytest.mark.parametrize("level", sorted(LEVELS))
@pytest.mark.parametrize("role", ["automation", "triager"])
def test_a_token_above_its_table_level_is_too_privileged(gh, monkeypatch, role, level):  # noqa: F811
    """A person's token or an access token is judged by its access level; the
    limits are the table's (a triager Reporter, automation Developer), not
    numbers of the access check's own."""
    monkeypatch.setattr(ee_setup_routes, "_token_expiry", lambda tok, forge, host: None)
    gh["repo"][role] = {**ALL_FALSE, **LEVELS[level]}
    out = _verify(pat_for=role)
    codes = _codes(out["problems"], role)
    assert ("role_too_privileged" in codes) == (level > perms.gitlab_level(role)), (role, level, out["problems"])
    if role == "triager":
        assert ("role_cannot_label" in codes) == (level < perms.gitlab_level("triager"))

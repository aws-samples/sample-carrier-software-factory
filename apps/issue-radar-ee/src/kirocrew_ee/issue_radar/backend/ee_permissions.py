"""What each role may read and write on a code host: the one table (#48).

Every other place that states a role's rights reads this table or is tested to
equal it:

* the shim's write allowlist for an agent that acts as automation (``ee_shim``);
* the access check, ``POST /bindings/{id}/verify`` (``ee_setup_routes``);
* the setup page's texts (``ui/issue-radar-ee/ee/permissions.generated.ts``,
  read by ``setupCopy.ts``);
* the table in ``docs/modules/identities.md`` and ``docs/modules/permissions.json``
  (the factory installer copies the JSON file and builds its go-live table from it).

The three files are generated: after a change here run

    uv run --no-project python src/kirocrew_ee/issue_radar/backend/ee_permissions.py --write

``tests/ee/test_ee_permissions.py`` fails while a generated file differs.

The values come from what the code does (``docs/modules/identities.md``, "What
each role may read and write", names the call behind each right). A right nobody
uses is not listed. Standard library only, no import from the app: the shim and
the generator both load this file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

READ, WRITE = "read", "write"

OPERATOR, AUTOMATION, TRIAGER, MERGER, CREW = "operator", "automation", "triager", "merger", "crew"
ROLES = (OPERATOR, AUTOMATION, TRIAGER, MERGER, CREW)

#: GitHub repository permissions as the App and fine-grained token forms name them.
#: Metadata: Read-only is set by GitHub itself and is not listed per role.
GITHUB_NAMES = {
    "issues": "Issues", "pull_requests": "Pull requests", "contents": "Contents", "checks": "Checks",
    "statuses": "Commit statuses", "actions": "Actions", "workflows": "Workflows",
    "environments": "Environments",
}
GITHUB_ACCESS = {READ: "Read-only", WRITE: "Read and write"}
#: Which kind of account a role is on GitHub (#529): a GitHub App, or a person's
#: fine-grained personal access token. A token's form offers fewer permissions.
APP, TOKEN = "app", "token"
#: Permissions GitHub offers to Apps only: a fine-grained token's form has none of these.
APP_ONLY = frozenset({"checks"})
GITHUB_ACCOUNTS = {APP: "a GitHub App", TOKEN: "the person's fine-grained personal access token"}
#: GitLab project access levels by number.
GITLAB_LEVELS = {10: "Guest", 20: "Reporter", 30: "Developer", 40: "Maintainer", 50: "Owner"}

#: role -> what it does, its GitLab access level and token scopes, its GitHub
#: repository permissions, and ``options``: rights added only for the named use.
#: ``gitlab.premium_level``: the level on GitLab Premium / Ultimate, where a
#: protected branch can name the one account allowed to merge.
TABLE: dict[str, dict[str, Any]] = {
    OPERATOR: {
        "does": "The person's own clicks in the dashboard: comments, labels, closing and reopening, reviews and approvals.",
        "account": "the person's own account, never a bot",
        "gitlab": {"level": 30, "scopes": ["api"]},
        # #529: no Checks. A fine-grained token has no such permission (GitHub offers it to
        # Apps only); an authenticated user reads check runs without it.
        "github_account": TOKEN,
        "github": {"issues": WRITE, "pull_requests": WRITE, "contents": READ, "statuses": READ,
                   "actions": READ},
        "options": [
            {"id": "design", "when": "To design a large issue in chat (the design is pushed to a feature/ branch as you)",
             "github": {"contents": WRITE}},
            {"id": "ci", "when": "To re-run or cancel a workflow run from the dashboard", "github": {"actions": WRITE}},
        ],
    },
    AUTOMATION: {
        "does": "The app's background reads. No chat uses it since #379 (a chat that is not a crew's acts as the person); it may still comment on and label issues.",
        "account": "an account of its own",
        "gitlab": {"level": 30, "scopes": ["api"]},
        "github_account": APP,
        "github": {"issues": WRITE, "contents": READ, "pull_requests": READ, "checks": READ, "statuses": READ,
                   "actions": READ},
        "options": [],
    },
    TRIAGER: {
        "does": "The triage crew: sets tier labels on new issues and comments on them.",
        "account": "an account of its own, never a crew's",
        "gitlab": {"level": 20, "scopes": ["api"]},
        "github_account": APP,
        "github": {"issues": WRITE, "contents": READ},
        "options": [],
    },
    MERGER: {
        "does": "Merges after a person approved. The only account that is not a person and may merge.",
        "account": "an account of its own",
        "gitlab": {"level": 40, "premium_level": 30, "scopes": ["api"]},
        "github_account": APP,
        # #570: Workflows: write by default, to merge a pull request that changes
        # files under .github/workflows (a crew has it to push one).
        # #713: Environments: Read-only, so the setup check reads the environment that holds the
        # Kiro key and its branch rule (docs/designs/workflow-key.md, section 5). It cannot change one.
        "github": {"contents": WRITE, "pull_requests": READ, "checks": READ, "statuses": READ,
                   "workflows": WRITE, "environments": READ},
        "options": [
            {"id": "factory", "when": "With the factory merger (it updates a branch that is behind, comments, closes the issues a merge fixes, and reads workflow runs)",
             "github": {"pull_requests": WRITE, "issues": WRITE, "actions": READ}},
            {"id": "factory-rerun", "when": "With the factory merger adopting pull requests or testing the merge result (it re-runs their workflow runs, and the repo-wide-merge job when the base moved)",
             "github": {"actions": WRITE}},
        ],
    },
    CREW: {
        "does": "Writes code: pushes a branch, opens a merge or pull request, comments, sets its own labels. Never merges.",
        "account": "one account per crew",
        "gitlab": {"level": 30, "scopes": ["api", "write_repository"]},
        "github_account": APP,
        # #570: Workflows: write by default: without it GitHub refuses the push of a
        # branch that changes a file under .github/workflows.
        "github": {"contents": WRITE, "pull_requests": WRITE, "issues": WRITE, "checks": READ, "statuses": READ,
                   "actions": READ, "workflows": WRITE},
        "options": [
            {"id": "rerun", "when": "For a crew that re-runs a failed workflow run", "github": {"actions": WRITE}},
        ],
    },
}


def table_role(role: str) -> str:
    """The table's row for an acting role: every ``crew:<id>`` is ``crew``."""
    return CREW if role.startswith("crew:") else role


def gitlab_level(role: str) -> int:
    """The GitLab access level the role gets (the merger: without Premium)."""
    return TABLE[table_role(role)]["gitlab"]["level"]


def github(role: str, *, options: bool = False) -> dict[str, str]:
    """The role's GitHub repository permissions; with *options*, every option
    added (the most the role may ever have)."""
    row = TABLE[table_role(role)]
    out = dict(row["github"])
    if options:
        for opt in row["options"]:
            for name, access in opt["github"].items():
                if access == WRITE or name not in out:
                    out[name] = access
    return out


#: The option of a role its account is made with, and is checked against where the
#: option is in use: the merger is the repository's own factory merger.
FACTORY_OPTION = "factory"


def github_with(role: str, option: str) -> dict[str, str]:
    """The role's GitHub repository permissions with one named option of its row
    added (a row without that option: the row's own permissions)."""
    row = TABLE[table_role(role)]
    out = dict(row["github"])
    for opt in row["options"]:
        if opt["id"] == option:
            out.update(opt["github"])
    return out


def may_write(role: str, permission: str, *, options: bool = True) -> bool:
    """Whether the table lets *role* write *permission* (a key of
    :data:`GITHUB_NAMES`). The same answer serves both code hosts: GitLab has no
    right per resource, so what a role writes there is stated the same way.
    *options* false: only what the role always has."""
    return github(role, options=options).get(permission) == WRITE


def github_line(perms: dict[str, str]) -> str:
    """*perms* as the setup page writes them: ``Issues: Read and write · …``."""
    return " · ".join(f"{GITHUB_NAMES[name]}: {GITHUB_ACCESS[access]}" for name, access in perms.items())


def gitlab_line(role: str) -> str:
    g = TABLE[table_role(role)]["gitlab"]
    level = GITLAB_LEVELS[g["level"]]
    if "premium_level" in g:
        level += f" on GitLab Free / Community Edition, {GITLAB_LEVELS[g['premium_level']]} on Premium / Ultimate"
    scopes = " and ".join(f"`{s}`" for s in g["scopes"])
    return f"{level}; scope{'s' if len(g['scopes']) > 1 else ''} {scopes}"


# ------------------------------------------------------------- generated files

BEGIN = "<!-- permissions:begin (generated from backend/ee_permissions.py; do not edit by hand) -->"
END = "<!-- permissions:end -->"


def as_data() -> dict[str, Any]:
    """The table with the names a reader needs, for the UI and the installer."""
    return {
        "github_names": GITHUB_NAMES, "github_access": GITHUB_ACCESS,
        "roles": {
            role: {
                "does": row["does"], "account": row["account"],
                "gitlab": {**row["gitlab"], "level_name": GITLAB_LEVELS[row["gitlab"]["level"]],
                           **({"premium_level_name": GITLAB_LEVELS[row["gitlab"]["premium_level"]]}
                              if "premium_level" in row["gitlab"] else {})},
                "github_account": row["github_account"], "github": row["github"], "options": row["options"],
            } for role, row in TABLE.items()
        },
    }


def render_json() -> str:
    return json.dumps(as_data(), indent=2) + "\n"


def render_ts() -> str:
    return (
        "// Generated from backend/ee_permissions.py (#48). Do not edit by hand:\n"
        "//   uv run --no-project python src/kirocrew_ee/issue_radar/backend/ee_permissions.py --write\n"
        f"export const PERMISSIONS = {json.dumps(as_data(), indent=2)} as const\n"
    )


def render_markdown() -> str:
    rows = ["| Role | What it does | GitLab: role and token scopes | GitHub: account | GitHub: repository permissions | GitHub: add only when |",
            "|---|---|---|---|---|---|"]
    for role, row in TABLE.items():
        opts = "<br>".join(f"{o['when']}: {github_line(o['github'])}" for o in row["options"]) or "nothing"
        rows.append(f"| `{role}` | {row['does']} | {gitlab_line(role)} | {GITHUB_ACCOUNTS[row['github_account']]} | "
                    f"{github_line(row['github'])} | {opts} |")
    return "\n".join([BEGIN, *rows, END])


def _root() -> Path:
    return Path(__file__).resolve().parents[4]


def generated(root: Path | None = None) -> dict[Path, str]:
    """Each generated file and the text it must have. The module doc keeps its
    own text around the block between :data:`BEGIN` and :data:`END`."""
    root = root or _root()
    doc = root / "docs/modules/identities.md"
    text = doc.read_text(encoding="utf-8")
    head, _, rest = text.partition(BEGIN)
    _, found, tail = rest.partition(END)
    if not found:
        raise SystemExit(f"{doc}: no {BEGIN} ... {END} block")
    return {
        root / "ui/issue-radar-ee/ee/permissions.generated.ts": render_ts(),
        root / "docs/modules/permissions.json": render_json(),
        doc: head + render_markdown() + tail,
    }


def main(argv: list[str]) -> int:
    write = "--write" in argv
    stale = [p for p, text in generated().items() if not p.exists() or p.read_text(encoding="utf-8") != text]
    for path in stale:
        if write:
            path.write_text(generated()[path], encoding="utf-8")
        print(("wrote " if write else "out of date: ") + str(path))
    return 0 if write or not stale else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

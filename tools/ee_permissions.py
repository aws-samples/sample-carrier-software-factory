"""What each Issue Radar EE role may read and write, as the go-live guide states it.

EE keeps ONE table of its roles' rights and publishes it as
`docs/modules/permissions.json`. `ee-permissions.json` here is a copy of that file, and the
table between the two markers in `skills/kirocrew-factory/go-live.md` is built from the
copy, so the installer never states a role's rights on its own. Standard library only.

    python3 tools/ee_permissions.py                  # exit 1 when go-live.md is out of date
    python3 tools/ee_permissions.py --write          # rebuild the table in go-live.md
    python3 tools/ee_permissions.py --from <issue-radar-ee checkout> --write
                                                     # take EE's file first (after ee.lock moves)

`tests/test_ee_permissions.py` fails while the table differs from the copy;
`tools/build_bundle.py` refuses a bundle whose copy differs from the pinned EE commit's file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPY = ROOT / "ee-permissions.json"
GUIDE = ROOT / "skills" / "kirocrew-factory" / "go-live.md"
EE_FILE = "docs/modules/permissions.json"
BEGIN = "<!-- ee-permissions:begin (built from ee-permissions.json by tools/ee_permissions.py; do not edit by hand) -->"
END = "<!-- ee-permissions:end -->"

# The factory always runs its own merger, so the merger's row includes what EE lists
# as "with the factory merger". The other options stay "add only when".
ALWAYS = {"merger": ("factory",)}
# Row order and the words around the rights: which account it is, and what the factory adds.
ROWS = (
    ("crew", "Crew (EE role per crew)", "a group or project access token", "a GitHub App installed on this repository only", ""),
    ("triager", "Triager (EE `triager`)", "a project or group access token; never the crew's",
     "a GitHub App of its own", ""),
    ("automation", "Automation (EE `automation`)", "a project or group access token", "a GitHub App", ""),
    ("merger", "Merger (EE `merger`)", "a project access token",
     "a second GitHub App", " On the ruleset's bypass list only without the forge gate (step 4)."),
    ("operator", "Operator (EE `operator`)", "the person's own token", "the person's own fine-grained token", ""),
)


def load(path: Path = COPY) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def github_line(data: dict, perms: dict) -> str:
    return " · ".join(f"{data['github_names'][name]}: {data['github_access'][access]}" for name, access in perms.items())


def github(data: dict, role: str) -> tuple[dict, list[dict]]:
    """The role's GitHub permissions with the options the factory always uses merged in,
    and the options left as "add only when"."""
    row = data["roles"][role]
    perms = dict(row["github"])
    rest = []
    for opt in row["options"]:
        if opt["id"] in ALWAYS.get(role, ()):
            perms.update({n: a for n, a in opt["github"].items() if a == "write" or n not in perms})
        else:
            rest.append(opt)
    return perms, rest


def gitlab_line(data: dict, role: str) -> str:
    g = data["roles"][role]["gitlab"]
    level = g["level_name"]
    if "premium_level_name" in g:
        level += f" ({g['premium_level_name']} on Premium or Ultimate with the forge gate: step 4)"
    scopes = ", ".join(f"`{s}`" for s in g["scopes"])
    return f"{level}, scope{'s' if len(g['scopes']) > 1 else ''} {scopes}"


def render(data: dict) -> str:
    lines = ["| | GitLab | GitHub |", "|---|---|---|"]
    for role, label, gl_account, gh_account, gh_note in ROWS:
        perms, rest = github(data, role)
        extra = "".join(f" {o['when']}: add {github_line(data, o['github'])}." for o in rest)
        lines.append(f"| {label} | {gl_account}: {gitlab_line(data, role)} | "
                     f"{gh_account}: {github_line(data, perms)}.{extra}{gh_note} |")
    return "\n".join([BEGIN, *lines, END])


def guide_with(table: str, text: str) -> str:
    head, _, rest = text.partition(BEGIN)
    _, found, tail = rest.partition(END)
    if not found:
        raise SystemExit(f"{GUIDE}: no {BEGIN} ... {END} block")
    return head + table + tail


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    write = "--write" in argv
    if "--from" in argv:
        src = Path(argv[argv.index("--from") + 1]) / EE_FILE
        if COPY.read_bytes() != src.read_bytes():
            if not write:
                print(f"out of date: {COPY.name} differs from {src}")
                return 1
            COPY.write_bytes(src.read_bytes())
            print(f"wrote {COPY.name}")
    text = GUIDE.read_text(encoding="utf-8")
    want = guide_with(render(load()), text)
    if want == text:
        return 0
    if write:
        GUIDE.write_text(want, encoding="utf-8")
        print(f"wrote {GUIDE.relative_to(ROOT)}")
        return 0
    print(f"out of date: {GUIDE.relative_to(ROOT)}; run tools/ee_permissions.py --write")
    return 1


if __name__ == "__main__":
    sys.exit(main())

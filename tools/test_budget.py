#!/usr/bin/env python3
"""Test lines against product lines on the default branch, once a week (#102).

    python3 tools/test_budget.py [--repo .] [--days 7] [--out test-budget.json]

Counts non-blank lines in the files git tracks at HEAD:

- test lines: `tests/**`, `apps/*/tests/**`, `apps/issue-radar-ee/ui/tests-ee/**`;
- product lines: every other `*.py`, `*.sh`, `*.ts`, `*.tsx`.
- not counted: `*.md`, `.factory/replay/**`, anything under a `fixtures/` folder, `ui/dist/**`.

and, from `git log --numstat` of the last `--days` days on HEAD's history, the lines added to
each kind. Writes one JSON record (date, commit, the four counts, `ratio` = test / product,
`churn` = test added / product added, and the five test files that grew most) and prints it.
The 633a11c test budget says a new test needs a reason; this measures whether it holds.
With `--issue` (the weekly CI job), a churn above LIMIT opens one issue labelled `factory`, or
updates the open one this script opened before (its body starts with MARK): the numbers and the
five test files that grew most. It needs FACTORY_ISSUE_TOKEN (a project access token that may
write issues), CI_API_V4_URL and CI_PROJECT_ID; without the token it says so and writes nothing.

Exit 0; 1 when the issue could not be written; 2 on wrong usage or when the folder is not a git
checkout.
"""
from __future__ import annotations

import argparse
import datetime
import fnmatch
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

LIMIT = 0.5
MARK = "<!-- factory-test-budget -->"

TEST = ("tests/*", "apps/*/tests/*", "apps/issue-radar-ee/ui/tests-ee/*")
CODE = ("*.py", "*.sh", "*.ts", "*.tsx")
SKIP = ("*.md", ".factory/replay/*", "*/fixtures/*", "fixtures/*", "*/ui/dist/*", "ui/dist/*")


def kind(path: str) -> str | None:
    """"test", "product" or None (not counted)."""
    if any(fnmatch.fnmatch(path, p) for p in SKIP):
        return None
    if any(fnmatch.fnmatch(path, p) for p in TEST):
        return "test"
    if any(fnmatch.fnmatch(path, p) for p in CODE):
        return "product"
    return None


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True,
                          timeout=300).stdout


def lines_at_head(repo: str) -> dict[str, int]:
    counts = {"test": 0, "product": 0}
    for path in git(repo, "ls-files", "-z").split("\0"):
        k = kind(path) if path else None
        if k is None:
            continue
        try:
            text = git(repo, "show", f"HEAD:{path}")
        except (subprocess.CalledProcessError, UnicodeDecodeError):
            continue
        counts[k] += sum(1 for ln in text.splitlines() if ln.strip())
    return counts


def added_since(repo: str, days: int) -> tuple[dict[str, int], dict[str, int]]:
    """(lines added per kind, lines added per test file) in the last `days` days."""
    added = {"test": 0, "product": 0}
    per_test: dict[str, int] = {}
    out = git(repo, "log", f"--since={days}.days", "--numstat", "--format=", "--no-renames", "HEAD")
    for row in out.splitlines():
        parts = row.split("\t")
        if len(parts) != 3 or not parts[0].isdigit():
            continue                      # a binary file: "-"
        n, path = int(parts[0]), parts[2]
        k = kind(path)
        if k is None:
            continue
        added[k] += n
        if k == "test":
            per_test[path] = per_test.get(path, 0) + n
    return added, per_test


def measure(repo: str, days: int = 7, today: datetime.date | None = None) -> dict:
    at = lines_at_head(repo)
    added, per_test = added_since(repo, days)
    grew = sorted(per_test.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {
        "date": (today or datetime.date.today()).isoformat(),
        "commit": git(repo, "rev-parse", "HEAD").strip(),
        "test_lines": at["test"], "product_lines": at["product"],
        "ratio": round(at["test"] / at["product"], 3) if at["product"] else None,
        "days": days, "test_added": added["test"], "product_added": added["product"],
        "churn": round(added["test"] / added["product"], 3) if added["product"] else None,
        "grew_most": [{"file": f, "added": n} for f, n in grew],
    }


def issue_text(rec: dict) -> tuple[str, str]:
    churn = rec["churn"] if rec["churn"] is not None else "unbounded (no product line added)"
    title = f"Test budget: churn ratio {churn} this week"
    rows = "\n".join(f"| `{g['file']}` | {g['added']} |" for g in rec["grew_most"]) or "| none | |"
    body = (f"{MARK}\n"
            f"In the {rec['days']} days to {rec['date']} (commit {rec['commit'][:12]}), "
            f"{rec['test_added']} test lines were added against {rec['product_added']} product lines: "
            f"a churn ratio of {churn}, above {LIMIT}. At that commit the repository has "
            f"{rec['test_lines']} test lines and {rec['product_lines']} product lines (ratio {rec['ratio']}).\n\n"
            "The test budget (AGENTS.md, Tests) says a new test names the bug, an issue point or a "
            "regression. The test files that grew most:\n\n| File | Lines added |\n|---|---|\n"
            f"{rows}\n\nWritten by `tools/test_budget.py` (the weekly `test-budget` job, #102); "
            "it updates this issue while it is open.")
    return title, body


def _call(method: str, url: str, token: str, data: dict | None = None):
    req = urllib.request.Request(url, method=method, headers={"PRIVATE-TOKEN": token},
                                 data=urllib.parse.urlencode(data).encode() if data else None)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"null")


def report_issue(rec: dict, env=os.environ) -> str:
    """What it did: "under", "no token", "opened #N" or "updated #N"."""
    # A week that added test lines and no product line is above any limit (churn has no value).
    above = rec["churn"] > LIMIT if rec.get("churn") is not None else rec.get("test_added", 0) > 0
    if not above:
        return "under"
    token, api, project = env.get("FACTORY_ISSUE_TOKEN"), env.get("CI_API_V4_URL"), env.get("CI_PROJECT_ID")
    if not (token and api and project):
        return "no token"
    base = f"{api}/projects/{urllib.parse.quote(str(project), safe='')}/issues"
    title, body = issue_text(rec)
    for i in _call("GET", f"{base}?state=opened&labels=factory&per_page=100", token) or []:
        if (i.get("description") or "").startswith(MARK):
            _call("PUT", f"{base}/{int(i['iid'])}", token, {"title": title, "description": body})
            return f"updated #{int(i['iid'])}"
    made = _call("POST", base, token, {"title": title, "description": body, "labels": "factory"})
    return f"opened #{int(made['iid'])}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--out")
    ap.add_argument("--issue", action="store_true", help="open or update the issue when the churn is high")
    a = ap.parse_args(argv)
    try:
        rec = measure(a.repo, a.days)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"test_budget: not a git checkout ({e})", file=sys.stderr)
        return 2
    text = json.dumps(rec, indent=1)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    print(text)
    if a.issue:
        try:
            did = report_issue(rec)
        except (OSError, ValueError) as e:
            print(f"test_budget: the issue could not be written ({e})")
            return 1
        print(f"test_budget: issue: {did}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

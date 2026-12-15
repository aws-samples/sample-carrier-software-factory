#!/usr/bin/env python3
"""#721: print a review round's findings for the job's log, one `[FACTORY-FINDING]` line each.

Usage: findings.py <findings.jsonl> <head sha>

review.sh runs this right after its `[FACTORY-ANCHORS]` line, so `fcore.findings_for` reads these
lines and never one of the transcript before them. On GitHub each line is also a
`factory-finding` notice (the job log there is read through its annotations). Each finding is
checked field by field (`fcore.finding_row`) and printed as one line of ASCII JSON; at most
`fcore.FINDINGS_MAX`, since GitHub keeps ten notices of a step. A later round reads them to know
what the review itself found before (`prepare.own_rounds`): the head, severity, anchor, file, line
and a title. The title is the model's, about the merge request: UNTRUSTED text there.
"""

from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, ".."), os.path.join(HERE, "..", "factory")):  # vendored, package
    if os.path.isfile(os.path.join(p, "fcore.py")):
        sys.path.insert(0, os.path.abspath(p))
        break

from fcore import FINDINGS_MAX, finding_row  # noqa: E402

SHA = re.compile(r"^[0-9a-f]{40}$")


def lines(path: str, head: str) -> list[str]:
    """The `[FACTORY-FINDING] <head> <json>` lines for the findings in `path` (JSON lines)."""
    if not SHA.match(head):
        return []
    rows = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                try:
                    row = finding_row(json.loads(ln))
                except ValueError:
                    row = None
                if row is not None:
                    rows.append(row)
    except OSError:
        return []
    return [f"[FACTORY-FINDING] {head} {json.dumps(r, ensure_ascii=True)}" for r in rows[:FINDINGS_MAX]]


def main(argv: list[str], env=os.environ, out=sys.stdout) -> int:
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    for ln in lines(argv[1], argv[2]):
        print(ln, file=out)
        if env.get("GITHUB_ACTIONS"):
            # A workflow command's message escapes `%` (and CR/LF, which ASCII JSON has none of).
            print("::notice title=factory-finding::" + ln[len("[FACTORY-FINDING] "):].replace("%", "%25"),
                  file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

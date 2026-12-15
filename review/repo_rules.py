#!/usr/bin/env python3
"""The repository's review rules (#156): `.factory/review-rules.yaml`, one entry per rule.

A rule is added when a defect of its kind has shipped or been caught here; `case` names where.
prepare.py reads the file from the TARGET branch (`review.rules` in factory.yml), keeps the rules
whose `paths` match a changed file (and whose `regex`, when set, matches an added line), and
writes them for every lens (`rules.md`) plus the ids of the selected advisory ones
(`advisory-rules.txt`). review.sh and publish.py then read a blocking finding that names an
advisory rule (`"rule": "<id>"`) as advisory, whatever the lens thought of it, unless its
anchor is one a rule may never soften (security, crash, data loss, ...: DEMOTABLE).

Keys of a rule:
- `id`: short name, `[a-z0-9-]+`, unique; findings cite it.
- `paths`: list of repository globs (fcore.glob_re).
- `blocking`: true or false; a finding under a rule with `false` never blocks, unless its anchor
  is outside DEMOTABLE (a security, crash or data-loss finding blocks whatever rule it names).
- `rule`: what to flag, with an "Allowed, do not flag" part.
- `case`: required; `#<issue>`, `!<merge request>` or a commit sha.
- `regex` (optional): a Python pattern run on the lines the diff adds.

    python3 review/repo_rules.py check <file>     # what tests/test_review_rules.py runs on the file
"""

from __future__ import annotations

import re
import sys

KEYS = {"id", "paths", "blocking", "rule", "case", "regex"}
REQUIRED = ("id", "paths", "blocking", "rule", "case")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
CASE = re.compile(r"(?:#\d+|!\d+|[0-9a-f]{7,40})\Z")
ADVISORY_FILE = "advisory-rules.txt"
#: The anchors a finding under an advisory rule may be made advisory from: the known anchors less
#: fcore.CREW_NEVER (a hole, a crash, lost data, a removed guard, and the gates a person owns). A
#: finding with any other anchor keeps its severity whatever rule it names, so a rule can never
#: turn a security block into advice (tests/test_review_rules.py ties this to fcore).
DEMOTABLE = frozenset({"broken-contract", "none"})


class RulesError(ValueError):
    """The rules file is not valid: the review fails closed rather than drop a rule."""


def parse(data, glob_re) -> list[dict]:
    """The rules of a loaded rules file (`{"rules": [...]}`), checked; RulesError when not valid.
    *glob_re* is fcore's, so a glob that does not compile is caught here and not at selection."""
    if not isinstance(data, dict) or set(data) - {"rules"}:
        raise RulesError("the rules file is a mapping with one key, `rules`")
    rows = data.get("rules") or []
    if not isinstance(rows, list):
        raise RulesError("`rules` is a list")
    seen: set[str] = set()
    out = []
    for i, r in enumerate(rows, 1):
        where = f"rule {i}"
        if not isinstance(r, dict):
            raise RulesError(f"{where}: not a mapping")
        if set(r) - KEYS:
            raise RulesError(f"{where}: unknown key(s) {', '.join(sorted(set(r) - KEYS))}")
        missing = [k for k in REQUIRED if k not in r or r[k] in (None, "", [])]
        if missing:
            raise RulesError(f"{where}: missing {', '.join(missing)}")
        rid = r["id"]
        if not isinstance(rid, str) or not ID.match(rid):
            raise RulesError(f"{where}: id {rid!r} is not lower-case words joined by '-'")
        where = f"rule {rid}"
        if rid in seen:
            raise RulesError(f"{where}: the id is used twice")
        seen.add(rid)
        if not isinstance(r["blocking"], bool):
            raise RulesError(f"{where}: blocking is true or false")
        if not isinstance(r["rule"], str):
            raise RulesError(f"{where}: rule is text")
        if not isinstance(r["case"], str) or not CASE.match(r["case"].strip()):
            raise RulesError(f"{where}: case is #<issue>, !<merge request> or a commit sha")
        paths = r["paths"]
        if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
            raise RulesError(f"{where}: paths is a list of globs")
        for p in paths:
            try:
                glob_re(p)
            except re.error as e:
                raise RulesError(f"{where}: glob {p!r} does not compile ({e})") from e
        rx = r.get("regex")
        if rx is not None:
            if not isinstance(rx, str) or not rx:
                raise RulesError(f"{where}: regex is a pattern")
            try:
                re.compile(rx)
            except re.error as e:
                raise RulesError(f"{where}: regex does not compile ({e})") from e
        out.append({"id": rid, "paths": list(paths), "blocking": r["blocking"], "rule": r["rule"].strip(),
                    "case": r["case"].strip(), "regex": rx})
    return out


def added_lines(patch: str) -> dict[str, list[str]]:
    """{path: the lines a unified diff adds to it} (the `+` lines, without the `+`)."""
    out: dict[str, list[str]] = {}
    cur = None
    for ln in patch.splitlines():
        if ln.startswith("+++ "):
            name = ln[4:].strip()
            cur = None if name == "/dev/null" else (name[2:] if name.startswith("b/") else name)
            if cur is not None:
                out.setdefault(cur, [])
        elif ln.startswith("diff --git "):
            cur = None
        elif cur is not None and ln.startswith("+"):
            out[cur].append(ln[1:])
    return out


def select(rules: list[dict], paths: list[str], added: dict[str, list[str]], match_any) -> list[dict]:
    """The rules this change gets: a changed path matches `paths`, and with `regex` an added line of
    such a path matches it."""
    chosen = []
    for r in rules:
        hit = [p for p in paths if match_any(p, r["paths"])]
        if not hit:
            continue
        if r["regex"] and not any(re.search(r["regex"], line) for p in hit for line in added.get(p, [])):
            continue
        chosen.append(r)
    return chosen


def render(chosen: list[dict]) -> str:
    """rules.md: the selected rules as the lenses read them."""
    if not chosen:
        return "No repository rule applies to the files this merge request changes.\n"
    parts = []
    for r in chosen:
        kind = "blocking" if r["blocking"] else "advisory: a finding under it never blocks"
        body = "\n".join("  " + x if x else "" for x in r["rule"].splitlines())
        parts.append(f"- `{r['id']}` ({kind}; case {r['case']}; paths {', '.join(r['paths'])})\n{body}")
    return "\n\n".join(parts) + "\n"


def read_advisory(text: str | None) -> set[str]:
    return {x.strip() for x in (text or "").splitlines() if ID.match(x.strip())}


def demote(findings: list, advisory: set[str]) -> list:
    """*findings* with every blocking one that names an advisory rule and has a DEMOTABLE anchor made
    advisory (a copy, marked `demoted`); anything else as it is."""
    out = []
    for f in findings:
        if isinstance(f, dict) and f.get("severity") == "blocking" and str(f.get("rule") or "") in advisory \
                and f.get("anchor") in DEMOTABLE:
            f = {**f, "severity": "advisory", "demoted": f"advisory rule {f['rule']}"}
        out.append(f)
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] != "check":
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 2
    import os  # noqa: PLC0415
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, ".."), os.path.join(here, "..", "factory")):
        if os.path.isfile(os.path.join(p, "fcore.py")):
            sys.path.insert(0, os.path.abspath(p))
            break
    from fcore import ConfigError, glob_re, load_yaml  # noqa: PLC0415
    try:
        rules = parse(load_yaml(open(argv[2], encoding="utf-8").read()), glob_re)
    except (OSError, ConfigError, RulesError) as e:
        print(f"rules: {argv[2]}: {e}", file=sys.stderr)
        return 1
    print(f"rules: {argv[2]}: {len(rules)} rule(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

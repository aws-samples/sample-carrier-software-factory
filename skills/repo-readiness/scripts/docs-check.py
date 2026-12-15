#!/usr/bin/env python3
"""Check that links, anchors and backticked paths in docs resolve.

Usage: docs-check.py <repo-root> <doc.md> [<doc.md> ...] [--allow <path> ...]
       docs-check.py --claims <doc.md> [<doc.md> ...]

- Markdown links `[x](path#anchor)` resolve relative to the doc; http(s),
  mailto and pure in-page anchors to existing headings are checked or skipped.
- Backticked tokens count as repository paths when their first segment exists
  at the repo root (a top-level file or directory). `path:12` and `path:3-9`
  line suffixes are stripped; of a test node id `tests/test_x.py::test_y` the
  file before `::` is checked; `{a,b}` braces are expanded, up to 256 paths (a
  pattern that stands for more, or is longer than 1024 characters, is checked
  as written); globs and
  `<placeholders>` are skipped.
- `--allow` lists paths that only exist after a build.
- A `path:N` or `path:N-M` reference must point inside the file (N, M <= its
  line count).
- `--claims`: instead of checking, list the bullets under "Talks to", "Must
  stay true" and "Easy to break" that carry neither a source (a backticked
  token or a link) nor `(inferred)`, a bullet read with its wrapped lines,
  then every `(inferred)` with file:line.

Exit code 1 when anything does not resolve. Standard library only.
"""
import os
import re
import sys


def slug(heading):
    h = re.sub(r"[`*_]", "", heading.strip().lower())
    h = re.sub(r"[^\w\- ]", "", h)
    return h.replace(" ", "-")


# One `{a,b}` group, innermost first (the same rule as factory/docs_gate.py).
BRACES = re.compile(r"\{([^{}]*)\}")
MAX_VARIANTS = 256  # the paths one brace pattern may stand for
MAX_GROUPS = 64     # the `{` in one pattern
MAX_LENGTH = 1024   # its length; no path is longer. The three keep the work bounded.


def brace_variants(p):
    """The paths a brace pattern stands for (`a/{b,c}.py`: `a/b.py`, `a/c.py`), or None when
    there are more than MAX_VARIANTS of them, or the pattern is longer than MAX_LENGTH or has
    more than MAX_GROUPS groups.

    Thirty `{a,b}` groups stand for 2**30 paths: the count is checked before a group is
    expanded, so the work is bounded whatever the text is."""
    if len(p) > MAX_LENGTH or p.count("{") > MAX_GROUPS:
        return None
    done, todo = [], [p]
    while todo:
        q = todo.pop()
        m = BRACES.search(q)
        if not m:
            done.append(q)
            continue
        alts = m.group(1).split(",")
        if len(done) + len(todo) + len(alts) > MAX_VARIANTS:
            return None
        todo.extend(q[: m.start()] + x + q[m.end():] for x in reversed(alts))
    return done


def expand(p):
    """The paths `p` stands for, each once; `p` as written when brace_variants gives up on it."""
    return list(dict.fromkeys(brace_variants(p) or [p]))


def headings(path):
    with open(path, encoding="utf-8") as fh:
        return {slug(h) for h in re.findall(r"^#+ (.*)$", fh.read(), re.M)}


SECTIONS = ("talks to", "must stay true", "easy to break")


def bullets(lines):
    """(line number, text) of each bullet, its wrapped continuation lines joined to it."""
    out, cur = [], None
    for n, line in enumerate(lines, 1):
        if re.match(r"^\s*[-*] ", line):
            cur = [n, line.strip()]
            out.append(cur)
        elif cur and line.strip() and not line.startswith("#") and line[:1].isspace():
            cur[1] += " " + line.strip()
        else:
            cur = None
    return [tuple(b) for b in out]


def claims(docs):
    unmarked, inferred = [], []
    for doc in docs:
        with open(doc, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        section, where = "", {}
        for n, line in enumerate(lines, 1):
            h = re.match(r"^#+ (.*)$", line)
            if h:
                section = h.group(1).strip().lower()
            where[n] = section
            if "(inferred" in line:
                inferred.append(f"{doc}:{n}: {line.strip()}")
        for n, text in bullets(lines):
            if where[n] in SECTIONS and "(inferred" not in text and "`" not in text and "](" not in text:
                unmarked.append(f"{doc}:{n}: {text}")
    print(f"UNMARKED ({len(unmarked)})")
    print("\n".join(unmarked))
    print(f"INFERRED ({len(inferred)})")
    print("\n".join(inferred))
    return 1 if unmarked else 0


def lines_in(path):
    with open(path, "rb") as fh:
        return sum(1 for _ in fh)


def main(argv):
    if len(argv) >= 2 and argv[1] == "--claims":
        return claims(argv[2:])
    if len(argv) < 3:
        print(__doc__)
        return 2
    root = os.path.abspath(argv[1])
    args = argv[2:]
    allow = set()
    if "--allow" in args:
        i = args.index("--allow")
        allow = {a.rstrip("/") for a in args[i + 1:]}
        args = args[:i]
    top = set(os.listdir(root))
    checked = bad = 0
    for doc in args:
        doc_abs = doc if os.path.isabs(doc) else (
            os.path.abspath(doc) if os.path.exists(doc) else os.path.join(root, doc))
        with open(doc_abs, encoding="utf-8") as fh:
            text = fh.read()
        # Ignore fenced code blocks for links and paths.
        body = re.sub(r"```.*?```", "", text, flags=re.S)
        base = os.path.dirname(doc_abs)
        rel = os.path.relpath(doc_abs, root)
        for target in re.findall(r"\]\(([^)\s]+)\)", body):
            if re.match(r"^(https?:|mailto:)", target):
                continue
            checked += 1
            path, _, anchor = target.partition("#")
            tgt = os.path.normpath(os.path.join(base, path)) if path else doc_abs
            ok = os.path.exists(tgt)
            if ok and anchor and tgt.endswith(".md"):
                ok = anchor.lower() in headings(tgt)
            if not ok:
                bad += 1
                print(f"LINK  {rel}: {target}")
        for token in re.findall(r"`([^`\s]+)`", body):
            # Of a test node id (`tests/test_x.py::test_y[param]`) the file is the path.
            ref = token.split("::", 1)[0]
            m = re.search(r":([0-9]+)(?:-([0-9]+))?$", ref)
            p = re.sub(r":[0-9][0-9,\-]*$", "", ref).rstrip("/")
            if p.startswith("./"):
                p = p[2:]
            first = p.split("/", 1)[0]
            if first not in top:
                continue
            for q in expand(p):
                if any(c in q for c in "*<>$"):
                    continue
                checked += 1
                full = os.path.join(root, q)
                if q in allow:
                    continue
                if os.path.isfile(full) and m:
                    last = int(m.group(2) or m.group(1))
                    if last > lines_in(full):
                        bad += 1
                        print(f"LINE  {rel}: {token} (file has {lines_in(full)} lines)")
                    continue
                if os.path.exists(full):
                    continue
                bad += 1
                print(f"PATH  {rel}: {token}")
    print(f"checked {checked}, not resolving {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

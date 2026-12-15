#!/usr/bin/env python3
"""Remove the factory's part from a repository: the mirror of `tools/upgrade.py` (operation D,
`docs/designs/operation-d-remove.md`, "In the repository").

Usage: python3 tools/remove.py <repository checkout> [--check] [--by <person>]
                               [--forge <file>] [--person <file>]

Run it in a clean checkout of the repository, on the branch of the removal merge request
(`factory/remove-<date>`). It commits nothing: read `git status` and `git diff`, commit, and open
the merge request. It changes `factory.yml` and the installed copy, so a person merges it by hand.

What it deletes:

  factory.yml
  the installed copy, in the layout its PACKAGE is found in:
    factory/PACKAGE      the whole factory/ folder (a plain factory/ alone reads as installed)
    .kcfactory/PACKAGE   .kcfactory/ without the journal (journal/, or README.md and NN-*.md at the
                         top before the upgrade moves them) and REMOVED.md
  the CI entry: the `local:` include of <copy>/ci.gitlab.yml in .gitlab-ci.yml (the file goes
    when nothing else is left in it), and .github/workflows/factory.yml
  the AGENTS.md section from `<!-- factory:start -->` to `<!-- factory:end -->` (the file goes
    when nothing else is left in it)

It writes `.kcfactory/REMOVED.md`: who removed it, when, with which installer commit, and the
four sections `## Removed`, `## Left on purpose`, `## For a person`, `## To install again`.
`--forge <file>` and `--person <file>` add the agent's lines for the code host (the CI keys,
tokens and labels removed) and the person's list; without them those sections say so.

It refuses, and changes nothing, when: the checkout is not a git root or has uncommitted changes;
the copy's folder holds a file that neither PACKAGE nor the setup lists (it names the file); both
layouts have a PACKAGE; a copy has no PACKAGE; a tracked symbolic link or submodule is in the
copy's folder; the CI file or AGENTS.md names the copy in a form this tool does not recognise.
`--check` prints the plan and writes nothing. A second run finds nothing to remove and changes
nothing.

Exit code: 0 done (or nothing to do), 2 refused (nothing was changed) or a write failed part way
(it says so: `git checkout -- .` and `git clean -fd` bring the checkout back).
Standard library and git.
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

import upgrade

LEGACY, KC = "factory", ".kcfactory"
RECORD = upgrade.RECORD
PROMPTS = {"triage-prompt.md", "design-prompt.md"}
#: Files of the repository's own that a copy's folder may hold besides the package's files.
OWN_FILES = upgrade.OWN_FILES | PROMPTS
JOURNAL = re.compile(r"(README\.md|[0-9][0-9]-[A-Za-z0-9._-]+\.md)\Z")


def is_journal(name: str) -> bool:
    """A journal file of `.kcfactory/`: anything in `journal/` (where the upgrade puts it, #74), or
    README.md and NN-*.md at the top (a repository the upgrade has not moved yet)."""
    return bool(JOURNAL.match(name)) or name.startswith(f"{upgrade.JOURNAL}/")
REMOVED = upgrade.REMOVED
GITLAB_CI = ".gitlab-ci.yml"
GITHUB_WF = ".github/workflows/factory.yml"
AGENTS = "AGENTS.md"
START, END = "<!-- factory:start -->", "<!-- factory:end -->"
HEADINGS = ("## Removed", "## Left on purpose", "## For a person", "## To install again")
MAX_TEXT = 1 << 20

Refused = upgrade.Refused


class Plan(NamedTuple):
    layout: str | None            # "legacy", "kcfactory", or None: no copy
    deletes: list[str]            # repository paths, sorted
    edits: dict[str, bytes]       # repository path -> new content
    kept: list[str]               # journal files left in .kcfactory/
    installer: str                # the PACKAGE `package` commit, "" without a copy


# ---------------------------------------------------------------- reading the checkout


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return upgrade._git(repo, *args)


def check_repo(repo: Path) -> None:
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(os.fsdecode(top.stdout).strip()).resolve() != repo:
        raise Refused(f"{repo} is not the root of a git checkout")
    dirty = _git(repo, "status", "--porcelain", "--untracked-files=all")
    if dirty.returncode != 0:
        raise Refused("git status failed: " + os.fsdecode(dirty.stderr).strip())
    if dirty.stdout.strip():
        shown = os.fsdecode(dirty.stdout).rstrip().splitlines()
        raise Refused("the checkout has uncommitted changes; commit them or take them out first:\n  "
                      + "\n  ".join(shown[:20]) + ("\n  ..." if len(shown) > 20 else ""))


def tracked(repo: Path, folder: str) -> set[str]:
    """Tracked files under *folder*; a link or a submodule there refuses the run."""
    out = _git(repo, "ls-files", "-s", "-z", "--", folder)
    if out.returncode != 0:
        raise Refused("git ls-files failed: " + os.fsdecode(out.stderr).strip())
    files = set()
    for entry in out.stdout.split(b"\0"):
        if not entry:
            continue
        meta, _, name = entry.partition(b"\t")
        path = os.fsdecode(name)
        if meta.startswith(b"120000"):
            raise Refused(f"{path} is a symbolic link; the removal does not follow links")
        if meta.startswith(b"160000"):
            raise Refused(f"{path} is a submodule; the removal changes this repository only")
        files.add(path)
    return files


def _regular(repo: Path, rel: str) -> Path | None:
    """The path of a file of the checkout, None when it is not there. Every folder on the way
    must be a real folder and the file a regular file."""
    path = repo
    parts = rel.split("/")
    for i, part in enumerate(parts):
        path = path / part
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(st.st_mode):
            raise Refused(f"{rel} goes through a symbolic link; the removal does not follow links")
        if i < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            raise Refused(f"{'/'.join(parts[:i + 1])} is not a folder")
        if i == len(parts) - 1 and not stat.S_ISREG(st.st_mode):
            raise Refused(f"{rel} is not a regular file")
    return path


def read(repo: Path, rel: str) -> bytes | None:
    path = _regular(repo, rel)
    if path is None:
        return None
    if path.stat().st_size > MAX_TEXT:
        raise Refused(f"{rel} is larger than this tool reads")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as fh:
        return fh.read()


def _record(repo: Path, folder: str) -> upgrade.Record | None:
    raw = read(repo, f"{folder}/{RECORD}")
    if raw is None:
        return None
    try:
        return upgrade.parse_record(raw)
    except Refused as e:
        raise Refused(str(e).replace(f"{upgrade.DEST}/", f"{folder}/")) from None


def layout(repo: Path) -> tuple[str | None, upgrade.Record | None]:
    legacy, kc = _record(repo, LEGACY), _record(repo, KC)
    if legacy and kc:
        raise Refused(f"both {LEGACY}/{RECORD} and {KC}/{RECORD} are here; a repository has one installed copy")
    if kc:
        return "kcfactory", kc
    if legacy:
        return "legacy", legacy
    for folder in (LEGACY, KC):
        if read(repo, f"{folder}/fcore.py") is not None:
            raise Refused(f"{folder}/ holds an installed copy with no {RECORD}: nothing says which files are the "
                          f"package's. Run tools/upgrade.py on it first, commit, and run again")
    if os.path.isdir(repo / LEGACY) and not os.path.islink(repo / LEGACY) and tracked(repo, LEGACY):
        raise Refused(f"{LEGACY}/ is here with no {RECORD}; a plain {LEGACY}/ folder reads as an installed "
                      f"factory. Delete or rename it by hand if it is not the factory's")
    return None, None


# ---------------------------------------------------------------- the edits


def _include_item(path: str) -> str:
    """One `- local: <path>` item, also `- { local: '<path>' }`; *path* is a regex."""
    return r"-\s*(?:\{\s*)?local\s*:\s*['\"]?/?" + path + r"['\"]?\s*\}?\s*(?:#.*)?"


def gitlab_ci(text: str, folder: str) -> str | None:
    """.gitlab-ci.yml without the include of <folder>/ci.gitlab.yml; None when it has none.
    The forms configure writes: `include:` with a `- local:` item (the `include:` line goes with
    its last item), or `include: { local: ... }` / `include: <path>` on one line."""
    path = re.escape(f"{folder}/ci.gitlab.yml")
    # `factory/ci.gitlab.yml` is also the tail of `.kcfactory/ci.gitlab.yml`: a name, not a substring.
    named = re.compile(r"(?<![\w.-])/?" + path)
    if not named.search(text):
        return None
    lines = text.splitlines(keepends=True)
    item = re.compile(r"\s*" + _include_item(path) + r"\n?\Z")
    one_line = re.compile(r"include\s*:\s*(?:\{\s*local\s*:\s*['\"]?/?" + path + r"['\"]?\s*\}|['\"]?/?" + path
                          + r"['\"]?)\s*(?:#.*)?\n?\Z")
    out, dropped = [], 0
    i = 0
    while i < len(lines):
        line = lines[i]
        if one_line.match(line):
            dropped += 1
            i += 1
            continue
        if re.match(r"include\s*:\s*(?:#.*)?\n?\Z", line):
            j, items, keep = i + 1, [], False
            while j < len(lines) and (lines[j].startswith((" ", "\t")) or not lines[j].strip()):
                items.append(lines[j])
                j += 1
            for k, x in enumerate(items):
                if not item.match(x):
                    continue
                ind = len(x) - len(x.lstrip())
                nxt = next((y for y in items[k + 1:] if y.strip()), None)
                if nxt is not None and len(nxt) - len(nxt.lstrip()) > ind:
                    raise Refused(f"{GITLAB_CI}: the include of {folder}/ci.gitlab.yml has more keys under it "
                                  "(rules:, inputs:, ...); take it out by hand, commit, and run again")
            rest = [x for x in items if not item.match(x)]
            if len(rest) != len(items):
                dropped += len(items) - len(rest)
                keep = any(x.strip() and not x.strip().startswith("#") for x in rest)
                out.extend(([line] + rest) if keep else [x for x in rest if not x.strip()])
                i = j
                continue
        out.append(line)
        i += 1
    new = "".join(out)
    if dropped != 1 or named.search(new):
        raise Refused(f"{GITLAB_CI} names {folder}/ci.gitlab.yml in a form this tool does not take out; "
                      f"take the include out by hand, commit, and run again")
    return new  # every byte outside the include stays: a block scalar may hold blank lines


def agents_md(text: str) -> str | None:
    """AGENTS.md without the factory section; None when it has none."""
    starts, ends = text.count(START), text.count(END)
    if not starts and not ends:
        return None
    s, e = text.find(START), text.find(END)
    if starts != 1 or ends != 1 or e < s:
        raise Refused(f"{AGENTS} has {starts} `{START}` and {ends} `{END}` markers; this tool takes out exactly one "
                      "section. Fix the markers by hand, commit, and run again")
    head = text[:s].rstrip("\n")
    tail = text[e + len(END):].lstrip("\n")
    return (head + ("\n\n" if head and tail else "\n" if head else "") + tail) if (head or tail) else ""


# ---------------------------------------------------------------- the plan


def _text(rel: str, data: bytes) -> str:
    """A file this tool edits, as text. Not UTF-8 refuses the run: decoding it loosely would
    rewrite bytes outside the factory's part."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise Refused(f"{rel} is not UTF-8 text (byte {e.start}); take the factory's part out by hand, commit, "
                      "and run again") from None


def plan(repo: Path) -> Plan:
    lay, record = layout(repo)
    deletes, edits, kept = [], {}, []
    if read(repo, "factory.yml") is not None:
        deletes.append("factory.yml")
    folder = {"legacy": LEGACY, "kcfactory": KC}.get(lay or "")
    if folder:
        package = set(record.files)
        stray = []
        for f in sorted(tracked(repo, folder)):
            name = f[len(folder) + 1:]
            if folder == KC and (name == REMOVED or is_journal(name)):
                continue
            elif name in package or name in OWN_FILES:
                deletes.append(f)
            else:
                stray.append(f)
        if folder == KC:
            # The move keeps factory/factory-merger.py while a repository moves (ee_layout,
            # MERGER_FILES): it goes too. Anything else left in factory/ is not the tool's to judge.
            left = sorted(tracked(repo, LEGACY))
            if left == [f"{LEGACY}/factory-merger.py"]:
                deletes.extend(left)
            elif left:
                stray.extend(left)
        if stray:
            raise Refused(f"{folder}/ holds files that neither {folder}/{RECORD} nor the setup lists; move or delete "
                          "them by hand, commit, and run again:\n  " + "\n  ".join(stray))
    kept = sorted(f for f in tracked(repo, KC) if is_journal(f[len(KC) + 1:]))
    ci = read(repo, GITLAB_CI)
    for f in (LEGACY, KC):
        if ci is not None:
            new = gitlab_ci(_text(GITLAB_CI, ci), f)
            if new is not None:
                ci = new.encode()
                if new.strip():
                    edits[GITLAB_CI] = ci
                else:
                    edits.pop(GITLAB_CI, None)
                    deletes.append(GITLAB_CI)
    if read(repo, GITHUB_WF) is not None:
        deletes.append(GITHUB_WF)
    agents = read(repo, AGENTS)
    if agents is not None:
        new = agents_md(_text(AGENTS, agents))
        if new is not None:
            if new.strip():
                edits[AGENTS] = new.encode()
            else:
                deletes.append(AGENTS)
    return Plan(lay, sorted(set(deletes)), edits, kept, record.commit if record else "")


def _designs_dir(repo: Path) -> str:
    text = (read(repo, "factory.yml") or b"").decode("utf-8", "replace")
    m = re.search(r"^designs\s*:\s*\n(?:[ \t]+.*\n)*?[ \t]+dir\s*:\s*['\"]?([^'\"#\s]+)", text, re.M)
    return m.group(1) if m else "docs/designs"


def removed_md(repo: Path, p: Plan, by: str, day: str, forge: str, person: str) -> bytes:
    lines = [f"The Carrier factory was removed from this repository on {day} by {by}, "
             f"with installer {p.installer or 'unknown'}.", "", HEADINGS[0], "",
             "In the removal merge request:", ""]
    copy = {"legacy": LEGACY, "kcfactory": KC}.get(p.layout or "")
    inside = [d for d in p.deletes if copy and d.startswith(copy + "/")]
    if inside:
        lines.append(f"- the installed copy in `{copy}/`: {len(inside)} files"
                     + (", the whole folder" if copy == LEGACY else ", the journal kept"))
    lines += [f"- `{d}`" for d in p.deletes if d not in inside]
    lines += [f"- `{e}`: the factory's part taken out" for e in sorted(p.edits)]
    lines += ["", "On the code host:", "", forge.strip() or "- (none listed)", "", HEADINGS[1], "",
              "| Left | Why |", "|---|---|",
              "| Git history, merged merge requests, closed issues and their comments | the record of what the factory did |"]
    journal = ", ".join(f"`{k}`" for k in p.kept if not k.endswith(REMOVED)) or "none here"
    lines += [f"| The journal ({journal}) | why the rules were what they were |",
              f"| The designs folder (`{_designs_dir(repo)}`) | the designs are the product's, not the factory's |",
              "| Tier labels, `hold`, the scope label, the backlog's decision labels | deleting a label takes it off "
              "closed issues too; they say how each issue was judged |",
              "| The merge request template, linter ignore entries for the copy's folder, `__pycache__/` in the ignore "
              "file | harmless, and the repository may use them |",
              "| The default branch protection; on GitHub `CODEOWNERS` | the repository stays protected |",
              "", HEADINGS[2], "", person.strip() or "- (nothing listed)", "", HEADINGS[3], "",
              "Delete this file in the setup merge request.", ""]
    return "\n".join(lines).encode()


# ---------------------------------------------------------------- the run


def _write(repo: Path, rel: str, data: bytes) -> None:
    _regular(repo, rel)
    folder = repo
    for part in rel.split("/")[:-1]:
        folder = folder / part
        if not os.path.lexists(folder):
            os.mkdir(folder)
    _regular(repo, rel)
    path = repo / rel
    tmp = path.with_name(f".remove-{os.getpid()}-{path.name}")
    with open(tmp, "xb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def _delete(repo: Path, rel: str) -> None:
    path = _regular(repo, rel)
    if path is None:
        return
    os.unlink(path)
    folder = path.parent
    while folder != repo and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def _text_arg(path: Path | None) -> str:
    if path is None:
        return ""
    data = path.read_bytes()
    if len(data) > MAX_TEXT:
        raise Refused(f"{path} is larger than this tool reads")
    return data.decode("utf-8")


def _person(repo: Path, given: str | None) -> str:
    if given:
        return given
    done = _git(repo, "config", "user.name")
    name = os.fsdecode(done.stdout).strip()
    return name or "unknown"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="remove.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("repo", type=Path, help="a clean checkout of the repository, at its root")
    ap.add_argument("--check", action="store_true", help="print the plan and write nothing")
    ap.add_argument("--by", help="who removes it, for REMOVED.md (default: git config user.name)")
    ap.add_argument("--forge", type=Path, help="markdown lines: what was removed on the code host")
    ap.add_argument("--person", type=Path, help="markdown lines: the person's list")
    a = ap.parse_args(argv[1:])
    try:
        repo = a.repo.resolve()
        if not repo.is_dir():
            raise Refused(f"{a.repo} is not a folder")
        check_repo(repo)
        forge, person = _text_arg(a.forge), _text_arg(a.person)
        p = plan(repo)
        if not p.deletes and not p.edits:
            print("remove: nothing to remove" + (f", {KC}/{REMOVED} is here" if read(repo, f"{KC}/{REMOVED}") else ""))
            return 0
        removed = removed_md(repo, p, _person(repo, a.by), time.strftime("%Y-%m-%d", time.gmtime()), forge, person)
        if read(repo, f"{KC}/{REMOVED}") is not None:
            raise Refused(f"{KC}/{REMOVED} is here already, and so is a factory part; delete one of them by hand")
    except (Refused, OSError, UnicodeDecodeError) as e:
        print(f"remove: refused: {e}", file=sys.stderr)
        return 2
    copy = {"legacy": LEGACY + "/", "kcfactory": KC + "/"}.get(p.layout or "", "")
    print(f"Installed copy: {copy or 'none'}" + (f" (installer {p.installer})" if p.installer else ""))
    for d in p.deletes:
        print(f"  delete {d}")
    for e in sorted(p.edits):
        print(f"  edit   {e} (the factory's part taken out)")
    for k in p.kept:
        print(f"  keep   {k}")
    print(f"  write  {KC}/{REMOVED}")
    if a.check:
        print("remove: check, nothing was changed")
        return 0
    try:
        for rel, data in sorted(p.edits.items()):
            _write(repo, rel, data)
        for rel in p.deletes:
            _delete(repo, rel)
        _write(repo, f"{KC}/{REMOVED}", removed)
    except (OSError, Refused, KeyboardInterrupt) as e:
        print(f"remove: failed while writing, the checkout is partly changed: {e}\n"
              "Bring it back with `git checkout -- .` and `git clean -fd`, then run again.", file=sys.stderr)
        return 2
    print(f"remove: done, {len(p.deletes)} deleted, {len(p.edits)} edited, {KC}/{REMOVED} written. "
          "Read `git status`, commit, and open the merge request; a person merges it by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

#!/usr/bin/env python3
"""The apps' numbers and the history of releases (#469).

    python3 tools/app_versions.py check [--repo .] [--base <commit>]

Each app has its own number. It goes up in a release where the app changed and stays where it
did not; each release adds one section to `CHANGELOG.md`, written by the merge request of its
note (`docs/areas/bundle-and-pins.md`, "The version and the channel"). `check` runs in the
`test` job and fails, naming what is missing, when:

1. the commit's `UPGRADE-NOTE.md` differs from the one at the highest release tag `vX.Y.Z` (a
   note merge request, and the default branch after it), and an app's folder differs from that
   tag while its number is the same as there;
2. an app's number is lower than at that tag, on any commit;
3. the two numbers of Issue Radar EE disagree (`app.json` and the part of `pyproject.toml`
   before `+kc`);
4. a merge request that writes the first note after a release does not add exactly one section,
   on top, to `CHANGELOG.md`, or the new section's heading is not `## [X.Y.Z] - YYYY-MM-DD`;
   a later merge request that changes the note again before the release leaves the file as it is;
5. a section present at the base, or at the highest release tag, is not byte for byte the same;
6. a merge request that does not change `UPGRADE-NOTE.md` changes `CHANGELOG.md`. The one
   exception is the merge request that creates the file with the section of the highest
   release alone (#469 itself).

The base is `--base`, else `CI_MERGE_REQUEST_DIFF_BASE_SHA` (a merge request's pipeline), else
the commit's first parent (the default branch: the merge before it). For points 4 to 6, a merge
request into another branch than `CI_DEFAULT_BRANCH` (a design's feature branch) takes as its
base the newest default-branch commit it holds instead (#481): a merge of the default branch
into the feature brings the default branch's note and sections, which its own pipeline checked. The release tags come
from `git ls-remote --tags origin` when it answers, else from the local tags; a tag or a base
that the clone lacks (a shallow clone) is fetched with `--depth=1`, so the job needs no deeper
clone. Rehearsal tags (`-test.N`) are not releases.

A branch behind the release (#499): when the highest release tag's commit is not an ancestor
of the commit, the branch was cut before that release, so its older numbers and its older
`CHANGELOG.md` are not its own doing. Rules 1, 2 and 5 then compare the commit with the base
instead of the tag: a number lower than at the base, or a section of the base that changed,
fails as above, and what the release added later is not counted. Rules 4 to 6 take the highest
release in the branch's own history as the release, so a note merge request on it still adds
exactly one section. Such a branch without a base that can be read fails: it cannot be checked. In a shallow clone the history
is first deepened back to the tag's date (`--shallow-since`), so a commit that contains the tag
is never taken for one that is behind it. On the default branch and on a branch that contains
the tag nothing changes. A branch that has the release while its base has not (the default
branch merged into a branch cut before it, or into a feature branch) brought the release's note and
section in with that merge: rules 4 to 6 then take the tag as the base, so what the merge request
changes itself is judged and the release's own files are not. In a merge request into a feature
branch (#481) the newest default-branch commit the branch holds is that base instead, when it can
be found.

Exit 0: passes (silent); 1: a rule fails (each failure on its own line); 2: usage, or not a
git checkout. Standard library and git.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

NOTE = "UPGRADE-NOTE.md"
CHANGELOG = "CHANGELOG.md"
RADAR_PYPROJECT = "apps/issue-radar-ee/pyproject.toml"
#: name, folder that decides "changed", file whose "version" is the number.
APPS = (
    ("Issue Radar EE", "apps/issue-radar-ee/", "apps/issue-radar-ee/app/issue-radar-ee/app.json"),
    ("Factory Costs", "apps/factory-costs/", "apps/factory-costs/app.json"),
)
RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)\Z")
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)\Z")
HEADING = re.compile(r"## \[(\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}\Z")
PYPROJECT_VERSION = re.compile(r'^version\s*=\s*"([^"+]*)(?:\+[^"]*)?"', re.M)


def git(repo: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=check,
                          timeout=120)


def has_commit(repo: str, ref: str) -> bool:
    return git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).returncode == 0


def fetch(repo: str, refspec: str) -> None:
    git(repo, "fetch", "--quiet", "--no-tags", "--depth=1", "origin", refspec, check=False)


def show(repo: str, ref: str, path: str) -> str | None:
    """The file at *ref*, or None when it has none."""
    r = git(repo, "show", f"{ref}:{path}", check=False)
    return r.stdout if r.returncode == 0 else None


def differs(repo: str, a: str, b: str, path: str) -> bool:
    return git(repo, "diff", "--quiet", a, b, "--", path, check=False).returncode != 0


def release_tags(repo: str) -> list[str]:
    names: set[str] = set()
    r = git(repo, "ls-remote", "--tags", "origin", check=False)
    if r.returncode == 0:
        for line in r.stdout.splitlines():
            ref = line.split("\t")[-1].removesuffix("^{}")
            names.add(ref.removeprefix("refs/tags/"))
    names.update(git(repo, "tag", "-l").stdout.split())
    return [n for n in names if RELEASE.match(n)]


def highest_release(repo: str) -> str | None:
    tags = release_tags(repo)
    if not tags:
        return None
    top = max(tags, key=lambda t: tuple(int(x) for x in RELEASE.match(t).groups()))
    if not has_commit(repo, top):
        fetch(repo, f"+refs/tags/{top}:refs/tags/{top}")
    return top if has_commit(repo, top) else None


def number(text: str | None) -> tuple[int, int, int] | None:
    if text is None:
        return None
    try:
        v = str(json.loads(text).get("version", ""))
    except (ValueError, AttributeError):
        return None
    m = VERSION.match(v)
    return tuple(int(x) for x in m.groups()) if m else None


def dotted(v: tuple[int, int, int] | None) -> str:
    return ".".join(map(str, v)) if v else "none"


def sections(text: str | None) -> tuple[str, list[tuple[str, str]]]:
    """(the text before the first `## ` heading, [(heading line, the section's whole text)])."""
    if text is None:
        return "", []
    head, out, cur = [], [], None
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            cur = [line.rstrip("\n"), line]
            out.append(cur)
        elif cur is None:
            head.append(line)
        else:
            cur[1] += line
    return "".join(head), [(h, t) for h, t in out]


def own_release(repo: str, below: str) -> str | None:
    """The highest release tag in HEAD's own history, under *below* (the highest release, which it
    lacks): the release a branch cut before *below* was cut after. Tags the clone lacks are
    fetched, highest first, until one is found."""
    key = lambda t: tuple(int(x) for x in RELEASE.match(t).groups())
    for t in sorted((t for t in release_tags(repo) if key(t) < key(below)), key=key, reverse=True):
        if not has_commit(repo, t):
            fetch(repo, f"+refs/tags/{t}:refs/tags/{t}")
        if has_commit(repo, t) and contains(repo, t):
            return t
    return None


def is_ancestor(repo: str, a: str, b: str) -> bool:
    return git(repo, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def contains(repo: str, tag: str, ref: str = "HEAD") -> bool:
    """Whether *ref*'s history has *tag*'s commit. A shallow clone may simply not reach it: *ref*'s
    history is deepened back to a day before the tag's commit first, so "no" means behind."""
    if is_ancestor(repo, tag, ref):
        return True
    if git(repo, "rev-parse", "--is-shallow-repository", check=False).stdout.strip() == "true":
        when = git(repo, "log", "-1", "--format=%ct", tag, check=False).stdout.strip()
        sha = git(repo, "rev-parse", ref, check=False).stdout.strip()
        if when.isdigit() and sha:
            git(repo, "fetch", "--quiet", "--no-tags", f"--shallow-since={int(when) - 86400}", "origin", sha,
                check=False)
        return is_ancestor(repo, tag, ref)
    return False


def check_numbers(repo: str, tag: str | None) -> list[str]:
    bad = []
    radar = number(show(repo, "HEAD", APPS[0][2]))
    py = show(repo, "HEAD", RADAR_PYPROJECT)
    m = PYPROJECT_VERSION.search(py or "")
    if radar and (not m or m.group(1) != dotted(radar)):
        bad.append(f"Issue Radar EE: app.json says {dotted(radar)} and {RADAR_PYPROJECT} says "
                   f"{m.group(1) if m else 'no version'} before +kc; raise both together")
    if tag is None:
        return bad
    note_changed = differs(repo, tag, "HEAD", NOTE)
    for name, folder, path in APPS:
        now, then = number(show(repo, "HEAD", path)), number(show(repo, tag, path))
        if now is None or then is None:
            continue
        if now < then:
            at = tag if RELEASE.match(tag) else f"the base {tag[:8]}"
            bad.append(f"{name}: its number went down, {dotted(then)} at {at} and {dotted(now)} now")
        elif now == then and note_changed and differs(repo, tag, "HEAD", folder):
            bad.append(f"{name}: {folder} changed since {tag} but its number is still {dotted(now)}; "
                       f"raise its third number in this release's note merge request ({path})")
    return bad


def check_history(repo: str, base: str | None, tag: str | None) -> list[str]:
    bad = []
    now = show(repo, "HEAD", CHANGELOG)
    pre_now, secs_now = sections(now)
    by_heading = dict(secs_now)
    if tag is not None:
        for h, t in sections(show(repo, tag, CHANGELOG))[1]:
            if by_heading.get(h) != t:
                bad.append(f"{CHANGELOG}: the section '{h}' shipped in {tag} and must stay byte for byte the same")
    if base is None:
        return bad
    then = show(repo, base, CHANGELOG)
    pre_then, secs_then = sections(then)
    shipped = set(h for h, _ in sections(show(repo, tag, CHANGELOG))[1]) if tag else set()
    for h, t in secs_then:
        if h not in shipped and by_heading.get(h) != t:
            bad.append(f"{CHANGELOG}: the section '{h}' of the base must stay byte for byte the same")
    if not differs(repo, base, "HEAD", NOTE):
        if now == then:
            return bad
        first = then is None and len(secs_now) == 1 and tag is not None \
            and HEADING.match(secs_now[0][0]) and HEADING.match(secs_now[0][0]).group(1) == tag[1:]
        if not first:
            bad.append(f"{CHANGELOG}: changed by a merge request that does not change {NOTE}; only the "
                       f"merge request of a release's note writes its section")
        return bad
    if tag is not None and not differs(repo, tag, base, NOTE):
        # The first note after the release: it adds the release's section.
        added = len(secs_now) - len(secs_then)
        if added != 1 or secs_now[1:] != secs_then or pre_now != pre_then:
            bad.append(f"{CHANGELOG}: the note's merge request adds exactly one section, on top, and "
                       f"changes nothing else ({added} added)")
        elif not HEADING.match(secs_now[0][0]):
            bad.append(f"{CHANGELOG}: the new section's heading '{secs_now[0][0]}' is not "
                       f"'## [X.Y.Z] - YYYY-MM-DD'")
    elif tag is not None and now != then:
        # The note was already written for the next release at the base: its section exists,
        # and is written once.
        bad.append(f"{CHANGELOG}: the next release's section was written by its first note merge "
                   f"request; a later change of the note does not change {CHANGELOG}")
    return bad


def base_of(repo: str, given: str | None, env=os.environ) -> str | None:
    base = given or env.get("CI_MERGE_REQUEST_DIFF_BASE_SHA") or None
    if base is None:
        return "HEAD^1" if has_commit(repo, "HEAD^1") else None
    if not has_commit(repo, base):
        fetch(repo, base)
    return base if has_commit(repo, base) else None


def taken_from_default(repo: str, env=os.environ) -> str | None:
    """#481: in a merge request into another branch than the default one (a design's feature
    branch), the newest commit of the default branch that HEAD holds, or None. What HEAD took
    from there was checked on the default branch already."""
    default = env.get("CI_DEFAULT_BRANCH") or None
    target = env.get("CI_MERGE_REQUEST_TARGET_BRANCH_NAME") or None
    if default is None or target is None or target == default:
        return None
    tip = f"refs/remotes/origin/{default}"
    if not has_commit(repo, tip):
        fetch(repo, f"+refs/heads/{default}:{tip}")
    if not has_commit(repo, tip):
        tip = default
    if not has_commit(repo, tip):
        return None
    # A shallow clone may stop short of the merge: deepen both sides, then the whole history.
    for more in ((), ("--deepen=200",), ("--unshallow",)):
        if more:
            shallow = git(repo, "rev-parse", "--is-shallow-repository", check=False).stdout.strip()
            if shallow != "true":
                break
            git(repo, "fetch", "--quiet", "--no-tags", *more, "origin",
                f"+refs/heads/{default}:refs/remotes/origin/{default}", check=False)
        r = git(repo, "merge-base", "HEAD", tip, check=False)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    return None


def check(repo: str, base: str | None = None, env=os.environ) -> list[str]:
    tag = highest_release(repo)
    # #481: in a merge request into a design's feature branch, what the branch took from the
    # default branch was checked there; the rules on the note and the sections count from there.
    taken = taken_from_default(repo, env)
    base = base_of(repo, base, env)
    if tag is not None and not contains(repo, tag):
        # #499: a branch cut before the release. Its own change is what differs from the base;
        # the release's later numbers and sections are not that. Without a base it cannot be
        # judged at all, and that is a failure, never a silent pass.
        ref = git(repo, "rev-parse", base, check=False).stdout.strip() if base else ""
        if not ref:
            return [f"the release {tag} is not in this commit's history and no base could be read: "
                    f"rules 1, 2 and 5 cannot be checked; pass --base <commit>"]
        # Rules 4 to 6 keep their release: the highest one in the branch's own history, so a note
        # merge request on it still adds exactly one section (review of !523).
        return check_numbers(repo, ref) + check_history(repo, taken or base, own_release(repo, tag))
    if taken is None and tag is not None and base is not None and not contains(repo, tag, base):
        # #499: the branch has the release and its base has not (a merge of the default branch
        # into a branch cut before the release, or into a feature branch): the release's note and
        # section came in with it, so the merge request's own change is what differs from the tag.
        base = tag
    return check_numbers(repo, tag) + check_history(repo, taken or base, tag)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="app_versions.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--repo", default=".")
    c.add_argument("--base")
    a = ap.parse_args(argv)
    if git(a.repo, "rev-parse", "--git-dir", check=False).returncode != 0:
        print(f"app_versions: {a.repo} is not a git checkout", file=sys.stderr)
        return 2
    bad = check(a.repo, a.base)
    for line in bad:
        print(f"app_versions: {line}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

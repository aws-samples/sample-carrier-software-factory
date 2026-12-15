#!/usr/bin/env python3
"""Install the factory's files into a repository's `.kcfactory/` folder, upgrade them there
without losing what the repository changed, or move an older installed copy there.

Usage: python3 tools/upgrade.py <repository checkout> [--base <old package folder>] [--dry-run]
                                [--package <new package folder>]   (default: this package)
                                [--gateway-port <n>] [--ee-config <path>]
                                [--confirm-gateway <name> ...]     (the move only)

Run it from the package (this folder's parent), in a clean checkout of the repository on the
branch of the merge request. It commits nothing: read `git diff` and `git status`, commit, and
open the merge request (`.kcfactory/**` is a gate path, so a person approves it).

The package is a release or a stand build: the folder must hold `COMMIT`, `TAG` (written by
`tools/build_bundle.py`) and a `SHA256SUMS` that every copied file matches. A working tree
used by mistake is refused. A copy whose files and SHA256SUMS were both changed passes that
check, so it is compared with the other copies of the same release (the same COMMIT and TAG)
on this machine (carrier's bundle folder, a registered factory home's data/package) and refused
when their SHA256SUMS differ (#747). A folder forged with no other copy on the machine is not caught.

What it copies (the same files `configure.md` step 5 lists):

  package factory/**                  ->  .kcfactory/**           (without mirror.py and caches)
  package review/**                   ->  .kcfactory/review/**
  package merger/factory-merger.py    ->  .kcfactory/factory-merger.py

The upgrade decides by itself what the repository has (docs/designs/factory-lifecycle.md,
"The upgrade decides"):

  .kcfactory/ with the package's files    a normal upgrade in .kcfactory/
  a legacy installed copy in factory/     the move: factory/ becomes .kcfactory/, then the
    (factory/PACKAGE, factory/fcore.py     normal upgrade onto the new package; see below
    with factory/factory-merger.py, or
    an include of factory/ci.gitlab.yml
    in .gitlab-ci.yml), with or without
    a PACKAGE
  .factory/ named by .gitlab-ci.yml       .factory/ becomes .kcfactory/ and the package is
    (this repository's working copy)       installed there; factory/ is not touched. Refused
                                           while other files name .factory/ (its CI, replay,
                                           test selection): its own move is a later step
  factory/ with none of the above         left alone (the repository's own folder); the
                                           package goes into .kcfactory/
  .kcfactory/ with only journal files     they go into .kcfactory/journal/, the package is
                                           installed
  .kcfactory/ after tools/remove.py        a first install: the journal stays in
    (the journal and REMOVED.md)           .kcfactory/journal/, REMOVED.md is left for
                                           configure to delete
  a legacy copy and the package's files   refused: both are named
    in .kcfactory/
  .kcfactory/ with files that are         refused
    neither journal nor package

A GitHub workflow that probes `factory/fcore.py` is no sign of a legacy copy: the templates
probe both folders since step 8. Nor is a mention of `factory/ci.gitlab.yml` outside an active
entry of the top-level `include:` (a comment, a job's artifacts).

Before a move writes anything it checks that it may run now, and stops when it cannot tell:

  - the radar of this factory gateway reads both layouts: `ee-config gateway --port <n>`
    (`--gateway-port`, default `$KIROCREW_PORT`; `--ee-config`, default `ee-config` on PATH)
    prints `layouts: [legacy, kcfactory]`;
  - every other factory gateway serving this repository was checked by the person: one
    `--confirm-gateway <name>` each, or `--confirm-gateway none` when there is no other;
  - the default branch is green and no `factory: main red` issue is open, read through the
    forge's CLI on PATH (`glab api` or `gh api`, for the host and project of `origin`, with no
    token from the environment: only the CLI's own login for that host; GitHub by
    its host, or by `.github/workflows/factory.yml` in a checkout with no `.gitlab-ci.yml`). On
    GitLab it is the pipeline the merger reads: the newest finished one a push ran, or a newer
    scheduled one that failed;
  - `factory.yml` exists and its `gate_paths` gets `.kcfactory/**` (already there, `**`, or added
    next to the old folder's entry): without it the moved copy is no factory to the CI probe.

The move, one merge request (items 3 and 4 of the design come after it):

  - `git mv` of every tracked file of the old folder into .kcfactory/ (and of the journal into
    .kcfactory/journal/), staged, then the normal upgrade; each file's merge base comes from
    the old folder's PACKAGE and history;
  - from factory/: `factory/factory-merger.py` is kept, byte for byte the new package's merger,
    so the EE step that still names it keeps merging after the merge request lands;
  - `factory.yml`: `.kcfactory/**` added to `gate_paths` next to the old folder's entry (kept
    until item 4), and the old folder's path in `review.calibration` and `review.rules`;
  - `.gitlab-ci.yml`: the `local:` include of the old folder's `ci.gitlab.yml`;
  - it names what it cannot change: the EE merger step and the triager's prompt file (the
    Setup page's "Use the factory's merger"), the backlog crons, linter ignores.

It writes `.kcfactory/PACKAGE`: the package's commit and tag and the sha256 of every file as
the package has it. The next upgrade reads it to tell the repository's own changes from the
package's:

  the file is as the package had it   it is replaced by the new one
  changed here, not in the package    it stays as it is, and the run names it
  changed here and in the package     three-way merge (`git merge-file`) of the change onto the
                                      new file; the old package's file is the base
  the merge conflicts                 the run stops, names the files and changes nothing
  the file was deleted here           it is put back, and the run says so
  the package no longer has the file  it is left in place, and the run says so

Every run, `--dry-run` too, ends with the files that differ from the package afterwards
(merged in this run, or changed here and kept), each with the `git diff --no-index` command
that shows the difference, and with the files in the folder that are not from the package. An
upgrade's own diff shows only what the package changed; this list is where a person sees what
the repository changed in the gate's code.

The base of a merge is the file in the repository's history at the commit that last wrote the
folder's `PACKAGE`, used only when its sha256 is the recorded one. `--base <folder of the old
package>` is needed only when a file was changed here AND in the package and the history does
not hold that base: the file was changed in the commit that installed it, or an earlier
upgrade merged it (the history then holds the merged file, not the package's). The stop names
the package commit to pass. A copy installed before this tool has no `PACKAGE`, so nothing
says what the package changed: pass `--base <folder of the package it was installed from>`, or
the run stops with the files that differ from the new package.

The files configure fills by hand from templates (`.kcfactory/ci.gitlab.yml`,
`.github/workflows/factory.yml`, the `AGENTS.md` section, `.kcfactory/review-calibration.md`,
`.kcfactory/triage-prompt.md`, `.kcfactory/design-prompt.md`, the merge request template) are not
touched; the run names the templates that changed in the package since the install, and those the
package gained since then (#225).

What it never does, whatever the repository holds: write outside `.kcfactory/`, `factory.yml`,
`.gitlab-ci.yml` and (in the move) `factory/factory-merger.py`; read or write through a
symbolic link; delete a file (the move renames with `git mv`); run with uncommitted changes
(the move: anywhere in the checkout), a tracked symbolic link or a submodule in the folder.
Paths come from the package, never from `PACKAGE`.

It notes a line in `.git/info/exclude` that hides `.kcfactory/` (it would hide the gate
scripts): the journal kept local is `.kcfactory/journal/`.

Exit code: 0 done (or nothing to do), 1 stopped on conflicts or a missing base (nothing was
changed), 2 refused (usage, a dirty or unsafe folder, an unreadable `PACKAGE`, a package that
is not a release, a check the move needs that failed or could not be made; nothing was
changed) or a write failed part way (it says so, with the commands that bring the folder back:
for a move, which ran in a clean checkout, the whole checkout; else `.kcfactory/` only).
Standard library, git, and for the move the forge's CLI and `ee-config`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
DEST = ".kcfactory"
LEGACY = "factory"
DOTFACTORY = ".factory"
JOURNAL = "journal"
RECORD = "PACKAGE"
REMOVED = "REMOVED.md"  # tools/remove.py writes it; S/configure.md step 5 deletes it in the setup MR
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
SKIP_FILES = {"mirror.py"}  # an onboarding tool that stays in the package
TEMPLATES = ("templates/ci.gitlab.yml", "templates/github-workflow-factory.yml",
             "templates/agents-factory-section.md", "templates/review-calibration.md",
             "templates/triage-prompt.md", "templates/design-prompt.md", "templates/merge-request.md")
# Files of the repository's own that every installed folder may hold: the record, the files
# configure fills from templates, the docs gate's baseline, the two prompts EE reads.
OWN_FILES = {RECORD, "ci.gitlab.yml", "review-calibration.md", "docs-baseline.txt",
             "triage-prompt.md", "design-prompt.md"}
SAFE_PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
TAG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,99}\Z")
JOURNAL_FILE = re.compile(r"(README\.md|\d\d-[A-Za-z0-9._-]+\.md)\Z")
MAX_RECORD = 1 << 20
#: The checkout-root files the move rewrites.
ROOT_FILES = ("factory.yml", ".gitlab-ci.yml")
MAIN_RED = "factory: main red"
LAYOUTS = ("legacy", "kcfactory")
HEADER = ("# Written by the Carrier factory installer (tools/upgrade.py). Do not edit it: the next\n"
          "# upgrade reads it to tell this repository's changes in .kcfactory/ from the package's.\n")
CANNOT_CHANGE = (
    "the EE merger step and the triager's prompt file: press \"Switch to the factory's merger\" on the "
    "repository's settings page after the merge (or turn on Merges here there), and confirm its plan",
    "the backlog crons in the factory gateway (`python3 <checkout>/factory/backlog.py`)",
    "linter and formatter ignores that name factory/ (configure step 5)",
)


class Refused(Exception):
    """The run cannot start or go on safely; nothing was changed. Exit code 2."""


class Record(NamedTuple):
    commit: str
    files: dict[str, str]
    templates: dict[str, str]
    tag: str = ""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- the package


def _tree(top: Path, prefix: str, skip_files: set[str]) -> dict[str, Path]:
    out = {}
    for d, dirs, names in os.walk(top, followlinks=False):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for n in sorted(names):
            if n.endswith((".pyc", ".pyo")) or n == ".DS_Store" or (Path(d) == top and n in skip_files):
                continue
            src = Path(d) / n
            rel = prefix + src.relative_to(top).as_posix()
            if not SAFE_PATH.match(rel) or rel == RECORD:
                raise Refused(f"the package has a file this tool does not copy by name: {src}")
            if src.is_symlink() or not src.is_file():
                raise Refused(f"the package has a link or a special file: {src}")
            out[rel] = src
    for d in (Path(dd) / x for dd, dirs, _ in os.walk(top, followlinks=False) for x in dirs):
        if d.is_symlink():
            raise Refused(f"the package has a linked folder: {d}")
    return out


def package_files(pkg: Path) -> dict[str, Path]:
    """{path under .kcfactory/: the package's file} for everything a repository vendors."""
    if not (pkg / "factory" / "fcore.py").is_file() or not (pkg / "merger" / "factory-merger.py").is_file():
        raise Refused(f"{pkg} is not the factory package (no factory/fcore.py or merger/factory-merger.py)")
    out = _tree(pkg / "factory", "", SKIP_FILES)
    review = _tree(pkg / "review", "review/", set()) if (pkg / "review").is_dir() else {}
    merger = {"factory-merger.py": pkg / "merger" / "factory-merger.py"}
    for more in (review, merger):
        clash = set(out) & set(more)
        if clash:
            raise Refused(f"the package has two files for {DEST}/{sorted(clash)[0]}")
        out.update(more)
    if merger["factory-merger.py"].is_symlink():
        raise Refused(f"the package has a link: {merger['factory-merger.py']}")
    return out


def _one_line(path: Path, what: str) -> str:
    try:
        if path.is_symlink() or not path.is_file():
            raise OSError
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        raise Refused(f"{path.parent} is not a release or a stand build: it has no readable {what} "
                      "(tools/build_bundle.py writes it)") from None


def package_release(pkg: Path) -> tuple[str, str]:
    """(commit, tag) of a release or stand build, checked against its SHA256SUMS: every file
    this tool copies or compares, and COMMIT and TAG, must be listed with their sha256."""
    commit = _one_line(pkg / "COMMIT", "COMMIT")
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
        raise Refused(f"{pkg}/COMMIT is not a commit")
    tag = _one_line(pkg / "TAG", "TAG")
    if not TAG_RE.match(tag):
        raise Refused(f"{pkg}/TAG is not a tag name")
    sums: dict[str, str] = {}
    for line in _one_line(pkg / "SHA256SUMS", "SHA256SUMS").splitlines():
        digest, sep, path = line.partition("  ")
        if not sep or not SHA.match(digest):
            raise Refused(f"{pkg}/SHA256SUMS has a line that is not `<sha256>  <path>`")
        sums[path] = digest
    want = {"COMMIT": pkg / "COMMIT", "TAG": pkg / "TAG"}
    for rel, src in package_files(pkg).items():
        want[src.relative_to(pkg).as_posix()] = src
    for t in TEMPLATES:
        if (pkg / t).is_file():
            want[t] = pkg / t
    for rel, src in sorted(want.items()):
        if sums.get(rel) != sha256(src.read_bytes()):
            raise Refused(f"{pkg} does not match its SHA256SUMS: {rel} "
                          f"{'is not listed' if rel not in sums else 'differs'}")
    _same_as_other_copies(pkg, commit, tag)
    return commit, tag


def release_copies(commit: str, tag: str) -> list[Path]:
    """#747: the other copies of the release *commit* on this machine that a changed copy is
    compared with: carrier's bundle folder (`~/.carrier/bundles/<tag>/kirocrew-factory-<commit12>`)
    and the package each registered factory home keeps (`<home>/apps/issue-radar-ee/data/package`,
    the homes of `~/.issue-radar-ee/factories`), each only when its `COMMIT` is *commit* and its
    `TAG` is *tag*: a stand build and the release of one commit differ in `TAG`, so in their
    `SHA256SUMS` too."""
    home = Path.home()
    found = [home / ".carrier" / "bundles" / tag / f"kirocrew-factory-{commit[:12]}"]
    try:
        lines = (home / ".issue-radar-ee" / "factories").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    found += [Path(line.split()[0]) / "apps" / "issue-radar-ee" / "data" / "package" for line in lines if line.strip()]
    out = []
    for p in found:
        try:
            if ((p / "COMMIT").read_text(encoding="utf-8").strip() == commit
                    and (p / "TAG").read_text(encoding="utf-8").strip() == tag):
                out.append(p)
        except (OSError, UnicodeDecodeError):   # unreadable metadata: not a copy to compare with
            continue
    return out


def _same_as_other_copies(pkg: Path, commit: str, tag: str) -> None:
    """#747: a release copy whose `SHA256SUMS` was rewritten passes its own check, so it is
    compared with the other copies of the same release on this machine (:func:`release_copies`).
    One that differs from any of them is refused, naming both: which of the two was changed is not
    known from here. A fix of the package goes into the merge
    request's `.kcfactory/`, never into a release copy (`skills/kirocrew-factory/configure.md`,
    step 5, "Its reviews read the vendored package")."""
    own = _sums_lines(pkg / "SHA256SUMS")
    for other in release_copies(commit, tag):
        try:
            if other.resolve() == pkg.resolve():
                continue
            theirs = _sums_lines(other / "SHA256SUMS")
        except OSError:
            continue
        if theirs != own:
            differ = sorted({p for p in set(own) | set(theirs) if own.get(p) != theirs.get(p)})
            named = ", ".join(differ[:5]) + (f" and {len(differ) - 5} more" if len(differ) > 5 else "")
            raise Refused(f"{pkg} and {other} are copies of the same release {tag} ({commit[:12]}), "
                          f"and their SHA256SUMS differ in {named}: one of them was changed. Never edit a "
                          "release copy: put the fix into the merge request's .kcfactory/ (configure.md step 5)")


def _sums_lines(path: Path) -> dict[str, bytes]:
    """{path: its line} of a SHA256SUMS, the lines under `ee/` left out (#799). The installer copies
    the bundle into the factory home without its EE zip under `ee/`, and writes the home's
    SHA256SUMS without that zip's line (`install.sh`, `fy_package_sync`): those lines are the one
    known difference between the copies of one release, and this tool reads no file under `ee/`.
    Every other line is compared byte for byte, so a file added, removed or changed is refused."""
    out: dict[str, bytes] = {}
    for line in path.read_bytes().splitlines():
        if not line.strip():
            continue
        _digest, _sep, rel = line.partition(b"  ")
        rel = rel.lstrip(b"*")
        if rel.startswith(b"ee/"):
            continue
        out[rel.decode("utf-8", "replace")] = line
    return out


def template_hashes(pkg: Path) -> dict[str, str]:
    return {t: sha256((pkg / t).read_bytes()) for t in TEMPLATES if (pkg / t).is_file()}


# ---------------------------------------------------------------- PACKAGE


def render_record(commit: str, tag: str, files: dict[str, str], templates: dict[str, str]) -> bytes:
    lines = [HEADER, f"package {commit}\n"]
    if tag:
        lines.append(f"tag {tag}\n")
    lines += [f"file {h} {p}\n" for p, h in sorted(files.items())]
    lines += [f"template {h} {p}\n" for p, h in sorted(templates.items())]
    return "".join(lines).encode()


def parse_record(data: bytes, folder: str = DEST) -> Record:
    """Strict: the file is repository content, so a line this tool would not write refuses the
    run. Its paths are only ever looked up among the package's own paths."""
    if len(data) > MAX_RECORD:
        raise Refused(f"{folder}/{RECORD} is larger than this tool writes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(f"{folder}/{RECORD} is not text") from None
    commit, tag, files, templates = None, None, {}, {}
    for n, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if not line or line.startswith("#"):
            continue
        parts = line.split(" ")
        if parts[0] == "package" and len(parts) == 2 and commit is None and re.fullmatch(r"[0-9a-f]{7,64}|unknown", parts[1]):
            commit = parts[1]
        elif parts[0] == "tag" and len(parts) == 2 and tag is None and TAG_RE.match(parts[1]):
            tag = parts[1]
        elif (parts[0] in ("file", "template") and len(parts) == 3 and SHA.match(parts[1])
              and SAFE_PATH.match(parts[2]) and ".." not in parts[2].split("/")
              and parts[2] not in (files if parts[0] == "file" else templates)):
            (files if parts[0] == "file" else templates)[parts[2]] = parts[1]
        else:
            raise Refused(f"{folder}/{RECORD} line {n} is not one this tool writes")
    if commit is None:
        raise Refused(f"{folder}/{RECORD} has no `package` line")
    return Record(commit, files, templates, tag or "")


# ---------------------------------------------------------------- the repository


def _env() -> dict[str, str]:
    """The environment for git: without the variables that point it at another repository."""
    return {k: v for k, v in os.environ.items()
            if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR")}


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=_env())


def _dirty(repo: Path, *paths: str) -> list[str]:
    done = _git(repo, "status", "--porcelain", "--untracked-files=all", "--", *paths)
    if done.returncode != 0:
        raise Refused("git status failed: " + os.fsdecode(done.stderr).strip())
    return os.fsdecode(done.stdout).rstrip().splitlines() if done.stdout.strip() else []


def check_repo(repo: Path, *folders: str) -> None:
    """*repo* is a checkout root, and *folders* have no uncommitted change (none: the whole
    checkout)."""
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(os.fsdecode(top.stdout).strip()).resolve() != repo:
        raise Refused(f"{repo} is not the root of a git checkout")
    shown = _dirty(repo, *folders)
    if shown:
        where = ", ".join(f"{f}/" for f in folders) if folders else "the checkout"
        raise Refused(f"{where} has uncommitted changes; commit them or take them out first:\n  "
                      + "\n  ".join(shown[:20]) + ("\n  ..." if len(shown) > 20 else ""))


def tracked(repo: Path, folder: str) -> set[str]:
    """The files git tracks under *folder*. A tracked symbolic link or submodule there refuses
    the run, wherever it is: a link leads out of the folder, and a submodule is another
    repository with its own history and approvals."""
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
            raise Refused(f"{path} is a symbolic link; the upgrade does not follow links")
        if meta.startswith(b"160000"):
            raise Refused(f"{path} is a submodule; the upgrade writes into this repository only")
        files.add(path)
    return files


def target(repo: Path, folder: str, rel: str) -> tuple[Path, os.stat_result | None]:
    """The path of <folder>/<rel> (*folder* "" for a file at the root) and its lstat (None when
    it is not there).

    Every folder on the way from the repository down must be a real folder and the file a
    regular file: a link at any of them would take a read or a write somewhere else."""
    if folder == "" and rel not in ROOT_FILES:
        raise Refused(f"not a file this tool writes at the checkout's root: {rel!r}")
    if folder and (not SAFE_PATH.match(rel) or ".." in rel.split("/")):
        raise Refused(f"not a path under {folder}/: {rel!r}")
    if folder not in ("", DEST, LEGACY, DOTFACTORY):
        raise Refused(f"not a folder this tool writes: {folder!r}")
    path = repo
    parts = [*([folder] if folder else []), *rel.split("/")]
    for i, part in enumerate(parts):
        path = path / part
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return repo.joinpath(*parts), None
        last = i == len(parts) - 1
        if stat.S_ISLNK(st.st_mode):
            raise Refused(f"{path.relative_to(repo)} is a symbolic link; the upgrade does not follow links")
        if not last and not stat.S_ISDIR(st.st_mode):
            raise Refused(f"{path.relative_to(repo)} is not a folder")
        if last and not stat.S_ISREG(st.st_mode):
            raise Refused(f"{path.relative_to(repo)} is not a regular file")
    return path, st


def read(repo: Path, folder: str, rel: str) -> bytes | None:
    path, st = target(repo, folder, rel)
    if st is None:
        return None
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as fh:
        return fh.read()


def write(repo: Path, folder: str, rel: str, data: bytes, mode: int) -> None:
    path, st = target(repo, folder, rel)
    here = repo
    for part in [*([folder] if folder else []), *rel.split("/")[:-1]]:
        here = here / part
        if not os.path.lexists(here):
            os.mkdir(here)
    target(repo, folder, rel)  # the folders just made, checked the same way
    fd, tmp = tempfile.mkstemp(dir=here, prefix=".upgrade-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, stat.S_IMODE(st.st_mode) if st is not None else mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise


def history_base(repo: Path, folder: str, rel: str, want: str) -> bytes | None:
    """<folder>/<rel> at the commit that last wrote <folder>/PACKAGE, when it is the recorded file."""
    commit = _git(repo, "log", "-1", "--format=%H", "--", f"{folder}/{RECORD}")
    sha = os.fsdecode(commit.stdout).strip()
    if commit.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
        return None
    blob = _git(repo, "cat-file", "blob", f"{sha}:{folder}/{rel}")
    return blob.stdout if blob.returncode == 0 and sha256(blob.stdout) == want else None


# ---------------------------------------------------------------- what the repository has


class Layout(NamedTuple):
    kind: str            # "upgrade", "move", "install"
    src: str             # the folder the copy is read from
    journal: list[str]   # .kcfactory/ files that go into .kcfactory/journal/
    why: str


def _include(folder: str) -> re.Pattern[bytes]:
    """`<folder>/ci.gitlab.yml` in a GitLab include, in the block form (`- local: ...`), the
    inline one configure writes (`include: { local: ... }`) and the short ones
    (`include: ...`, `- ...`)."""
    return re.compile(rb"(?P<pre>(?:\blocal:|^include:|^[ \t]*-)[ \t]*['\"]?/?)" + re.escape(folder.encode())
                      + rb"(?P<post>/ci\.gitlab\.yml)(?=['\"]?[ \t]*(?:[,}\]#]|\r?$))", re.M)


def _include_spans(data: bytes) -> list[tuple[int, int]]:
    """The active parts of the top-level `include:` entry: its own line and the lines of its
    block, each without a YAML comment; a line that is only a comment has none, and does not end
    the block, wherever it starts (YAML ignores it). A path that appears anywhere else (a comment,
    a job's artifacts) is not an include."""
    spans, pos, inside = [], 0, False
    for line in data.splitlines(keepends=True):
        body = line.rstrip(b"\r\n")
        if body.startswith(b"include:"):
            inside = True
        elif not (inside and (body[:1] in (b" ", b"\t", b"-") or not body.strip()
                              or body.lstrip().startswith(b"#"))):
            inside = False
        if inside and not body.lstrip().startswith(b"#"):
            cut = re.search(rb"(?:^|[ \t])#", body)
            spans.append((pos, pos + (cut.start() if cut else len(body))))
        pos += len(line)
    return spans


def _ci_includes(repo: Path, folder: str) -> bool:
    data = read(repo, "", ".gitlab-ci.yml")
    if data is None:
        return False
    pattern = _include(folder)
    return any(pattern.search(data[s:e]) for s, e in _include_spans(data))


def _naming(repo: Path, text: str, skip: tuple[str, ...]) -> list[str]:
    """Tracked files that contain *text*, outside the paths in *skip*."""
    done = _git(repo, "grep", "-l", "-F", "-e", text, "--", ".", *[f":(exclude){p}" for p in skip])
    return sorted(os.fsdecode(n) for n in done.stdout.split(b"\n") if n) if done.returncode in (0, 1) else []


def detect(repo: Path, pkg_paths: set[str]) -> Layout:
    """Which row of "The upgrade decides" this repository is."""
    # Only names, no link or submodule check: a factory/ of the repository's own may hold
    # both; tracked() checks the folder the run reads, once it is chosen.
    listed = _git(repo, "ls-files", "-z", "--", LEGACY)
    if listed.returncode != 0:
        raise Refused("git ls-files failed: " + os.fsdecode(listed.stderr).strip())
    legacy_files = {os.fsdecode(n) for n in listed.stdout.split(b"\0") if n}
    dest_files = tracked(repo, DEST)
    legacy_why = ("factory/PACKAGE" if f"{LEGACY}/{RECORD}" in legacy_files
                  else "factory/fcore.py with factory/factory-merger.py"
                  if {f"{LEGACY}/fcore.py", f"{LEGACY}/factory-merger.py"} <= legacy_files
                  else "`local: factory/ci.gitlab.yml` in .gitlab-ci.yml" if _ci_includes(repo, LEGACY) else "")
    inside = {f[len(DEST) + 1:] for f in dest_files}
    package = sorted(r for r in inside if r in pkg_paths or r == RECORD)
    journal = sorted(r for r in inside if JOURNAL_FILE.match(r))
    other = sorted(r for r in inside if r not in package and r not in journal
                   and r not in OWN_FILES and r != REMOVED and not r.startswith(f"{JOURNAL}/"))
    if package:
        if legacy_why:
            raise Refused(f"this repository has a legacy installed copy ({legacy_why}) and the package's "
                          f"files in {DEST}/ ({DEST}/{package[0]}): one of them must go before the upgrade can tell "
                          "which is the factory")
        return Layout("upgrade", DEST, [], f"{DEST}/ holds the package")
    if other:
        raise Refused(f"{DEST}/ holds files that are neither the journal nor the package: "
                      + ", ".join(f"{DEST}/{r}" for r in other[:10]))
    if legacy_why:
        return Layout("move", LEGACY, journal, f"a legacy installed copy in factory/ ({legacy_why})")
    if _ci_includes(repo, DOTFACTORY):
        # This repository's own copy: its CI, replay and test selection read `.factory/` too, and
        # moving the folder under them breaks every pipeline after it. That move is its own later
        # step (`docs/designs/factory-lifecycle.md`, "This repository moves differently").
        others = _naming(repo, f"{DOTFACTORY}/", (DOTFACTORY, "factory.yml", ".gitlab-ci.yml"))
        if others:
            raise Refused(f"{DOTFACTORY}/ is named by other files this tool does not rewrite: "
                          + ", ".join(others[:10]) + (" ..." if len(others) > 10 else "")
                          + "; this repository's own move changes them with it (a later step)")
        return Layout("move", DOTFACTORY, journal, "`local: .factory/ci.gitlab.yml` in .gitlab-ci.yml")
    return Layout("install", DEST, journal, f"no installed copy; the package goes into {DEST}/")


# ---------------------------------------------------------------- the checks before a move


def ee_config_gateway(exe: str, port: str) -> str:
    """`ee-config gateway --port <port>`'s output. A seam for tests."""
    try:
        done = subprocess.run([exe, "gateway", "--port", port], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused(f"`ee-config gateway --port {port}` could not be run ({type(exc).__name__}), so the move "
                      "cannot tell which layouts the radar reads") from None
    if done.returncode != 0:
        raise Refused(f"`ee-config gateway --port {port}` failed ({done.returncode}): "
                      f"{(done.stderr or done.stdout).strip()[:300]}")
    return done.stdout


#: The merger's mapping of GitHub check-run conclusions and commit-status states
#: (`factory/forges.py`, `_GH_DONE`, `_GH_STATE`); anything else is failed.
GH_DONE = {"success": "success", "failure": "failed", "timed_out": "failed", "startup_failure": "failed",
           "action_required": "failed", "cancelled": "cancelled", "skipped": "skipped", "stale": "skipped",
           "neutral": "neutral"}
GH_STATE = {"success": "success", "failure": "failed", "error": "failed", "pending": "pending"}

#: Environment variables the forge CLIs read as a token for any host (`glab`, `gh`).
AMBIENT_TOKENS = {"GITLAB_TOKEN", "GLAB_TOKEN", "OAUTH_TOKEN", "CI_JOB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN",
                  "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"}


def forge_api(kind: str, host: str, path: str) -> object:
    """One read of the forge through its CLI on PATH (`glab api` / `gh api`). A seam for tests."""
    cli = "gh" if kind == "github" else "glab"
    if shutil.which(cli) is None:
        raise Refused(f"`{cli}` is not on PATH, so the upgrade cannot read {host}")
    # `origin` is repository content, so its host may be anyone's: the CLI gets no token from the
    # environment (those go to whatever host it asks) and uses only its own per-host login.
    env = {k: v for k, v in os.environ.items() if k not in AMBIENT_TOKENS and not k.endswith(("_TOKEN", "_PAT"))}
    env.update({"GH_HOST": host} if kind == "github" else {"GITLAB_HOST": host})
    try:
        done = subprocess.run([cli, "api", path], capture_output=True, text=True, env=env, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused(f"`{cli} api {path}` could not be run ({type(exc).__name__}), so the move cannot tell "
                      "whether the default branch is green") from None
    if done.returncode != 0:
        raise Refused(f"`{cli} api {path}` failed: {(done.stderr or done.stdout).strip()[:300]}")
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Refused(f"`{cli} api {path}` did not answer JSON") from None


def origin(repo: Path) -> tuple[str, str, str]:
    """(forge kind, host, project path) of the checkout's `origin`."""
    url = os.fsdecode(_git(repo, "remote", "get-url", "origin").stdout).strip()
    m = re.match(r"^(?:[a-z+]+://(?:[^@/]+@)?([^/:]+)(?::\d+)?/|[^@/]+@([^:/]+):)(.+?)(?:\.git)?/?$", url)
    if not m:
        raise Refused("the checkout's `origin` is not a forge address, so the upgrade cannot read the default "
                      "branch's state")
    host = m[1] or m[2]
    # GitHub by its host, or (GitHub Enterprise on a host of its own) by the factory's workflow
    # file in a checkout with no GitLab CI file; anything else is read as GitLab.
    github = host == "github.com" or (bool(tracked_file(repo, ".github/workflows/factory.yml"))
                                      and not tracked_file(repo, ".gitlab-ci.yml"))
    return ("github" if github else "gitlab"), host, m[3]


def tracked_file(repo: Path, rel: str) -> bool:
    return bool(_git(repo, "ls-files", "--", rel).stdout.strip())


def check_default_branch(repo: Path) -> str:
    """The default branch is green and no `factory: main red` issue is open."""
    kind, host, project = origin(repo)
    label = urllib.parse.quote(MAIN_RED, safe="")
    if kind == "github":
        info = forge_api(kind, host, f"repos/{project}")
        branch = info.get("default_branch") if isinstance(info, dict) else None
        if not isinstance(branch, str) or not branch:
            raise Refused(f"cannot read the default branch of {project}")
        # As the merger reads the branch (`factory/forges.py`, `GitHub.branch_status`): one commit,
        # every latest check run (all pages) and the commit statuses, with its mapping.
        head = forge_api(kind, host, f"repos/{project}/commits/{urllib.parse.quote(branch, safe='')}")
        sha = head.get("sha") if isinstance(head, dict) else None
        if not isinstance(sha, str) or not sha:
            raise Refused(f"cannot read the head commit of {branch} of {project}")
        checks: list = []
        for page in range(1, 11):
            runs = forge_api(kind, host, f"repos/{project}/commits/{sha}/check-runs?filter=latest&per_page=100&page={page}")
            got = runs.get("check_runs") if isinstance(runs, dict) else None
            if not isinstance(got, list):
                raise Refused(f"cannot read the check runs of {branch} of {project}")
            checks += got
            if len(got) < 100:
                break
        combined = forge_api(kind, host, f"repos/{project}/commits/{sha}/status")
        statuses = combined.get("statuses") if isinstance(combined, dict) else None
        if not isinstance(statuses, list) or not (checks or statuses):
            raise Refused(f"no check runs or commit statuses on {branch} of {project}, so the upgrade cannot tell "
                          "that it is green")
        states = [("pending" if c.get("status") != "completed" else GH_DONE.get(c.get("conclusion"), "failed"),
                   c.get("name")) if isinstance(c, dict) else ("failed", "?") for c in checks]
        states += [(GH_STATE.get(s.get("state"), "failed"), s.get("context")) if isinstance(s, dict)
                   else ("failed", "?") for s in statuses]
        red = [str(n) for st, n in states if st in ("failed", "pending")]
        if red:
            raise Refused(f"{branch} of {project} is not green: {', '.join(map(str, red[:5]))}")
        issues = forge_api(kind, host, f"repos/{project}/issues?state=open&labels={label}&per_page=1")
    else:
        enc = urllib.parse.quote(project, safe="")
        info = forge_api(kind, host, f"projects/{enc}")
        branch = info.get("default_branch") if isinstance(info, dict) else None
        if not isinstance(branch, str) or not branch:
            raise Refused(f"cannot read the default branch of {project}")
        # The merger's choice of pipeline (`factory/forges.py`, `GitLab.branch_status`): the newest
        # finished one that a push ran; a scheduled one only when it is the newest and failed, since
        # a schedule may run one job of its own and never makes the branch green (#112).
        pipes = forge_api(kind, host, f"projects/{enc}/pipelines?ref={urllib.parse.quote(branch, safe='')}"
                                      "&scope=finished&order_by=id&sort=desc&per_page=20")
        rows = [p for p in pipes if isinstance(p, dict)] if isinstance(pipes, list) else []
        if rows and rows[0].get("source") == "schedule" and rows[0].get("status") == "failed":
            chosen = rows[0]
        else:
            chosen = next((p for p in rows if p.get("source") != "schedule"), None)
        state = chosen.get("status") if chosen else None
        if state != "success":
            raise Refused(f"the newest finished pipeline of {branch} of {project} is {state or 'not there'}, "
                          "not green")
        issues = forge_api(kind, host, f"projects/{enc}/issues?state=opened&labels={label}&per_page=1")
    if not isinstance(issues, list):
        raise Refused(f"cannot read the `{MAIN_RED}` issues of {project}")
    if issues:
        n = issues[0].get("number", issues[0].get("iid")) if isinstance(issues[0], dict) else "?"
        raise Refused(f"`{MAIN_RED}` issue #{n} is open in {project}: the default branch must be fixed first")
    return f"{branch} of {project} is green and no `{MAIN_RED}` issue is open"


def check_layouts(exe: str | None, port: str | None) -> str:
    if not port:
        raise Refused("the move needs the radar of this factory gateway to read both layouts: pass --gateway-port "
                      "(or set KIROCREW_PORT) so `ee-config gateway` can ask it")
    found = exe or shutil.which("ee-config")
    if not found:
        raise Refused("`ee-config` is not on PATH; pass --ee-config <path to the radar's bin/ee-config>")
    out = ee_config_gateway(found, port)
    line = next((ln for ln in out.splitlines() if ln.startswith("layouts:")), None)
    if line is None:
        raise Refused(f"the radar on port {port} does not say which layouts it reads (no `layouts:` line): it may "
                      f"not read {DEST}/; upgrade the radar first")
    have = {x.strip() for x in line.split(":", 1)[1].strip().strip("[]").split(",")}
    if not set(LAYOUTS) <= have:
        raise Refused(f"the radar on port {port} reads {line.split(':', 1)[1].strip()}, not both of "
                      f"[{', '.join(LAYOUTS)}]; upgrade the radar first")
    return f"the radar on port {port} reads [{', '.join(LAYOUTS)}]"


def check_other_gateways(names: list[str]) -> str:
    if not names:
        raise Refused("other factory gateways serving this repository cannot be asked from here. Run "
                      "`ee-config gateway --home <its home>` on each and check it prints `layouts: [legacy, kcfactory]`, then pass "
                      "--confirm-gateway <name> for each, or --confirm-gateway none when there is no other")
    if "none" in names:
        if len(names) > 1:
            raise Refused("--confirm-gateway none means there is no other gateway; do not name others with it")
        return "no other factory gateway serves this repository (the person said so)"
    return "checked by the person: " + ", ".join(names)


def exclude_note(repo: Path) -> str | None:
    """A line of the checkout's exclude file that hides .kcfactory/ (and so the gate scripts)."""
    where = os.fsdecode(_git(repo, "rev-parse", "--git-path", "info/exclude").stdout).strip()
    path = (repo / where) if where else None
    try:
        lines = path.read_text(encoding="utf-8").splitlines() if path and path.is_file() else []
    except (OSError, UnicodeDecodeError):
        return None
    hit = next((ln.strip() for ln in lines if ln.strip().strip("/") == DEST), None)
    if hit is None:
        return None
    return (f"Note: `{hit}` in .git/info/exclude hides {DEST}/, the gate scripts included. To keep the journal "
            f"local, put `{DEST}/{JOURNAL}/` there instead.")


# ---------------------------------------------------------------- the merge


def merge3(ours: bytes, base: bytes, theirs: bytes, labels: tuple[str, str, str]) -> bytes | None:
    """The repository's change (base -> ours) applied to the package's new file, or None when
    it conflicts or a side is binary. A repository that turned the file's line ends into CRLF
    keeps them."""
    if ours == base:
        return theirs
    if b"\0" in ours or b"\0" in base or b"\0" in theirs:
        return None
    # Only a file whose every line ends in CRLF: one stray CRLF line is a change like any other.
    crlf = (b"\r\n" in ours and ours.count(b"\r\n") == ours.count(b"\n")
            and b"\r\n" not in base and b"\r\n" not in theirs)
    if crlf:
        ours = ours.replace(b"\r\n", b"\n")
    if ours == base:
        merged = theirs
    else:
        with tempfile.TemporaryDirectory() as tmp:
            names = []
            for name, data in zip(("ours", "base", "theirs"), (ours, base, theirs)):
                names.append(os.path.join(tmp, name))
                with open(names[-1], "wb") as fh:
                    fh.write(data)
            done = subprocess.run(["git", "merge-file", "-p", "-L", labels[0], "-L", labels[1], "-L", labels[2],
                                   *names], capture_output=True, cwd=tmp, env=_env())
        if done.returncode != 0:
            return None
        merged = done.stdout
    return merged.replace(b"\n", b"\r\n") if crlf else merged


# ---------------------------------------------------------------- the moved paths


def rewrite_rules(data: bytes, old: str) -> tuple[bytes, list[str]]:
    """factory.yml after the move from *old*: `.kcfactory/**` next to `<old>/**` in
    `gate_paths` (a block list or a `[...]` list on the key's line), and the `<old>/` paths of
    `review.calibration` and `review.rules` moved. Edited as text (no YAML library), so the
    file's own form stays. Returns what it could not do."""
    text = data.decode("utf-8")
    missed = []
    entry = r"""(?P<q>['"]?)""" + re.escape(old) + r"""/\*\*(?P=q)"""
    have = r"""(?P<h>['"]?)(?:""" + re.escape(DEST) + r"""/)?\*\*(?P=h)"""  # `.kcfactory/**`, or `**`
    m = re.search(r"^gate_paths:(?P<rest>[^\r\n]*)\r?$", text, re.M)
    done = False
    if m and "[" in m["rest"]:
        flow = m["rest"].split("#", 1)[0]  # the list itself, not a comment after it
        if re.search(r"[\[,]\s*" + have + r"\s*[,\]]", flow):
            done = True
        else:
            e = re.search(r"(?<=[\[,\s])" + entry, flow)
            if e:
                at = m.start("rest") + e.end()
                text = text[:at] + f', "{DEST}/**"' + text[at:]
                done = True
    elif m:
        # The list's lines: indented ones, and items at column 0 (`- x` right under the key).
        body = re.match(r"(?:\r?\n(?:[ \t]+[^\r\n]*|-[^\r\n]*|[ \t]*))*", text[m.end():]).group(0)
        if re.search(r"^[ \t]*-[ \t]*" + have + r"[ \t]*(#[^\r\n]*)?\r?$", body, re.M):
            done = True  # an item of the list, not a comment that names it
        else:
            item = re.search(r"^(?P<lead>[ \t]*-[ \t]*)" + entry + r"[ \t]*(#[^\r\n]*)?(?=\r?$)", body, re.M)
            if item:
                at = m.end() + item.end()
                nl = "\r\n" if "\r\n" in text else "\n"
                text = text[:at] + f'{nl}{item["lead"]}"{DEST}/**"' + text[at:]
                done = True
    if not done:
        missed.append(f'factory.yml: its gate_paths must hold "{DEST}/**" (next to "{old}/**"), and this tool '
                      'could not add it: add it by hand, commit, and run again')
    # `review.calibration` and `review.rules`, in the block form or a flow mapping
    # (`review: {calibration: factory/...}`): every such value under the old folder moves.
    text = re.sub(r"(?P<k>(?:^[ \t]+|[{,][ \t]*)(?:calibration|rules):[ \t]*['\"]?)" + re.escape(old) + "/",
                  lambda m: m["k"] + DEST + "/", text, flags=re.M)
    return text.encode("utf-8"), missed


def rewrite_ci(data: bytes, old: str) -> bytes:
    """The `include:` entries of *old*'s `ci.gitlab.yml` point at `.kcfactory/`; comments and
    other keys stay as they are (`_include_spans`)."""
    pattern, out, last = _include(old), [], 0
    for s, e in _include_spans(data):
        out += [data[last:s], pattern.sub(lambda m: m["pre"] + DEST.encode() + m["post"], data[s:e])]
        last = e
    return b"".join(out) + data[last:]


# ---------------------------------------------------------------- the run


class Plan(NamedTuple):
    writes: dict[str, bytes]      # path in .kcfactory/ -> new content, PACKAGE not included
    replaced: list[str]
    merged: list[str]
    added: list[str]
    restored: list[str]
    conflicts: list[str]
    no_base: list[str]
    clash: list[str]              # here and new in the package, with different content
    gone: list[str]
    templates: list[str]
    differs: list[str]            # package paths whose content after the run is not the package's
    own: list[str]                # tracked files in the folder that no package file stands behind
    sources: dict[str, Path]      # path -> the package's file, for the diff the run suggests
    record: bytes
    installed: str                # the recorded package commit, "" without a record


def plan(repo: Path, pkg: Path, base_dir: Path | None, src: str = DEST) -> Plan:
    """The upgrade of the copy in *src* onto the package, as it will be in .kcfactory/."""
    new = package_files(pkg)
    new_commit, new_tag = package_release(pkg)
    known = tracked(repo, src)
    raw = read(repo, src, RECORD)
    record = parse_record(raw, src) if raw is not None else None
    base_files = package_files(base_dir) if base_dir is not None else {}
    if raw is not None and f"{src}/{RECORD}" not in known:
        raise Refused(f"{src}/{RECORD} is not tracked by git; commit it with the files it records")
    if base_dir is not None and {r: f.read_bytes() for r, f in base_files.items()} == {r: f.read_bytes() for r, f in new.items()}:
        raise Refused("--base is the new package itself; pass the package this copy was installed from")
    p = Plan({}, [], [], [], [], [], [], [], [], [], [], [], new, b"", record.commit if record else "")
    hashes = {}
    for rel, path in sorted(new.items()):
        theirs = path.read_bytes()
        hashes[rel] = sha256(theirs)
        ours = read(repo, src, rel)
        if ours is not None and f"{src}/{rel}" not in known:
            raise Refused(f"{src}/{rel} is not tracked by git; the upgrade would overwrite it with no way back")
        was = record.files.get(rel) if record else None
        if ours is None:
            p.writes[rel] = theirs
            (p.restored if was else p.added).append(rel)
        elif ours == theirs:
            continue
        elif was and sha256(ours) == was:
            p.writes[rel] = theirs
            p.replaced.append(rel)
        elif was and was == hashes[rel]:
            p.differs.append(rel)  # the package did not change it: this repository's version stays
        else:
            base = None
            if rel in base_files:
                base = base_files[rel].read_bytes()
                if was and sha256(base) != was:
                    raise Refused(f"--base is not the package this copy was installed from: its {rel} "
                                  f"is not the file {src}/{RECORD} records")
            elif was:
                base = history_base(repo, src, rel, was)
            if base is None:
                # With a record or a base folder that does not know the file, it is new in the
                # package and this repository has a file of its own there: no base exists.
                (p.clash if not was and (record or base_dir is not None) else p.no_base).append(rel)
                continue
            old = record.commit[:12] if record else "base"
            out = merge3(ours, base, theirs, (f"{src}/{rel} (this repository)", f"package {old}",
                                             f"package {new_commit[:12]}"))
            if out is None:
                p.conflicts.append(rel)
            elif out != ours:  # equal: the package did not change it, or its change is here already
                p.writes[rel] = out
                (p.replaced if ours.replace(b"\r\n", b"\n") == base else p.merged).append(rel)
            if out is not None and out.replace(b"\r\n", b"\n") != theirs.replace(b"\r\n", b"\n"):
                p.differs.append(rel)
    # What the old package had and the new one does not. Looked up among git's tracked files,
    # never on disk: a path from the record must not say what exists on this machine.
    cut = len(src) + 1
    before = set(record.files if record else ()) | set(base_files)
    p.gone.extend(sorted(r for r in before if r not in new and f"{src}/{r}" in known))
    p.own.extend(sorted(f[cut:] for f in known
                        if f[cut:] not in new and f[cut:] not in before and f[cut:] not in OWN_FILES
                        and not (src == DEST and (JOURNAL_FILE.match(f[cut:]) or f[cut:] == REMOVED
                                                  or f[cut:].startswith(f"{JOURNAL}/")))))
    templates = template_hashes(pkg)
    if record:
        # Changed since the install, or new in the package since then: a template the record does
        # not name was never filled here (#225: the merge request template).
        p.templates.extend(sorted(t for t, h in templates.items() if record.templates.get(t) != h))
    return p._replace(record=render_record(new_commit, new_tag, hashes, templates))


def _list(title: str, items: list[str], prefix: str = DEST + "/") -> None:
    if items:
        print(title)
        for i in items:
            print(f"  {prefix}{i}")


def _git_mv(repo: Path, src: str, dst: str) -> None:
    folder = (repo / dst).parent
    folder.mkdir(parents=True, exist_ok=True)
    done = _git(repo, "mv", "-k", "--", src, dst)
    if done.returncode != 0 or not (repo / dst).is_file() or os.path.lexists(repo / src):
        raise OSError(f"git mv {src} {dst} failed: {os.fsdecode(done.stderr).strip()}")


def _drop_empty(repo: Path, folder: str | None) -> None:
    """The folders the move left empty (only empty ones, never through a link)."""
    if folder is None or not os.path.isdir(repo / folder) or os.path.islink(repo / folder):
        return
    for d, dirs, files in os.walk(repo / folder, topdown=False):
        if not os.path.islink(d) and not os.listdir(d):
            os.rmdir(d)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="upgrade.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("repo", type=Path, help="a clean checkout of the repository, at its root")
    ap.add_argument("--base", type=Path, help="the folder of the package this copy was installed from")
    ap.add_argument("--package", type=Path, default=ROOT, help="the new package (default: this one)")
    ap.add_argument("--dry-run", action="store_true", help="say what would change and change nothing")
    ap.add_argument("--gateway-port", default=os.environ.get("KIROCREW_PORT"),
                    help="the port of this factory gateway, for `ee-config gateway` (default: $KIROCREW_PORT)")
    ap.add_argument("--ee-config", help="the radar's bin/ee-config (default: ee-config on PATH)")
    ap.add_argument("--confirm-gateway", action="append", default=[], metavar="NAME",
                    help="another factory gateway of this repository the person checked; `none` when there is none")
    a = ap.parse_args(argv[1:])
    checks: list[str] = []
    try:
        repo, pkg = a.repo.resolve(), a.package.resolve()
        if not repo.is_dir():
            raise Refused(f"{a.repo} is not a folder")
        if a.base is not None and not a.base.is_dir():
            raise Refused(f"--base {a.base} is not a folder")
        check_repo(repo, DEST)
        layout = detect(repo, set(package_files(pkg)))
        if layout.kind == "move":
            check_repo(repo)  # git mv stages renames: the whole checkout is clean first
            checks = [check_layouts(a.ee_config, a.gateway_port), check_other_gateways(a.confirm_gateway),
                      check_default_branch(repo)]
        p = plan(repo, pkg, a.base.resolve() if a.base is not None else None, layout.src)
        if p.conflicts or p.no_base or p.clash:
            _list("Conflict: changed in this repository and in the package, on the same lines or in a binary "
                  "file. Bring the package's change in by hand, commit, and run again:", p.conflicts, layout.src + "/")
            which = f"package {p.installed}" if p.installed else "the package this copy was installed from"
            _list("Changed in this repository, and there is no old package file to merge with. Run again with "
                  f"--base <the folder of {which}>:", p.no_base, layout.src + "/")
            _list("In this repository, and new in the package under the same name, with other content. Rename "
                  "this repository's file or make it the package's, commit, and run again:", p.clash, layout.src + "/")
            print("upgrade: stopped, nothing was changed")
            return 1
        old = read(repo, layout.src, RECORD)
        todo = dict(p.writes)
        if old != p.record or layout.src != DEST:
            todo[RECORD] = p.record
        roots: dict[str, bytes] = {}
        missed: list[str] = []
        if layout.kind == "move":
            rules = read(repo, "", "factory.yml")
            if rules is not None:
                new_rules, missed = rewrite_rules(rules, layout.src)
                if new_rules != rules:
                    roots["factory.yml"] = new_rules
            else:
                missed.append(f'factory.yml is not there: its gate_paths must hold "{DEST}/**"')
            if missed:
                # Without the gate entry the moved copy is no factory to the CI probe, which then
                # runs a merge request's own scripts with KIRO_API_KEY, and `.kcfactory/**`
                # changes need no person. So the move stops here, before it writes anything.
                raise Refused("; ".join(missed))
            ci = read(repo, "", ".gitlab-ci.yml")
            if ci is not None and rewrite_ci(ci, layout.src) != ci:
                roots[".gitlab-ci.yml"] = rewrite_ci(ci, layout.src)
        moves = [(f"{DEST}/{j}", f"{DEST}/{JOURNAL}/{j}") for j in layout.journal]
        if layout.src != DEST:
            moves += [(f, DEST + f[len(layout.src):]) for f in sorted(tracked(repo, layout.src))]
        keep_merger = layout.kind == "move" and layout.src == LEGACY
        if not a.dry_run:
            modes = {rel: stat.S_IMODE(os.stat(s).st_mode) for rel, s in package_files(pkg).items()}
            try:
                for s, d in moves:
                    _git_mv(repo, s, d)
                _drop_empty(repo, layout.src if layout.src != DEST else None)
                for rel, data in todo.items():
                    write(repo, DEST, rel, data, modes.get(rel, 0o644) & 0o755 | 0o644)
                if keep_merger:
                    write(repo, LEGACY, "factory-merger.py", package_files(pkg)["factory-merger.py"].read_bytes(), 0o755)
                for rel, data in roots.items():
                    write(repo, "", rel, data, 0o644)
                for rel, data in todo.items():  # nothing is missing or half written
                    if read(repo, DEST, rel) != data:
                        raise OSError(f"{DEST}/{rel} is not what was written")
            except (OSError, Refused, KeyboardInterrupt) as e:
                # A move ran in a clean checkout (checked above), so the whole checkout goes back;
                # an install or a normal upgrade may sit next to other work: only .kcfactory/.
                # The move from factory/ writes factory/factory-merger.py again: untracked when the
                # legacy copy had none, so the clean names it too.
                clean = f"{DEST} {LEGACY}/factory-merger.py" if keep_merger else DEST
                back = (f"`git reset -q`, `git checkout -- .` and `git clean -f {clean}`" if layout.kind == "move"
                        else f"`git reset -q -- {DEST}`, `git checkout -- {DEST}` and `git clean -f {DEST}`")
                print(f"upgrade: failed while writing, the checkout is partly upgraded: {e}\n"
                      f"Bring it back with {back}, then run again.", file=sys.stderr)
                return 2
    except Refused as e:
        print(f"upgrade: refused: {e}", file=sys.stderr)
        return 2
    would = "would be " if a.dry_run else ""
    print(f"upgrade: {layout.why}")
    for c in checks:
        print(f"  checked: {c}")
    if moves:
        print(f"Moved with git mv (staged), {would}{len(moves)} file(s):")
        for s, d in moves[:20]:
            print(f"  {s} -> {d}")
        if len(moves) > 20:
            print(f"  ... and {len(moves) - 20} more")
    _list(f"Replaced by the package's file (unchanged here), {would}{len(p.replaced)}:", p.replaced)
    _list(f"Merged: this repository's changes kept on top of the package's new file, {would}{len(p.merged)}:", p.merged)
    _list(f"Added (new in the package), {would}{len(p.added)}:", p.added)
    _list(f"Put back (the package's file was deleted here; delete it again if that was meant), {would}{len(p.restored)}:",
          p.restored)
    _list("No longer in the package, left in place (delete by hand if this repository does not use them):", p.gone)
    if p.differs:
        print("Differs from the package after this upgrade (this repository's own changes to the gate's code; "
              "show each diff in the merge request):")
        for rel in p.differs:
            print(f"  {DEST}/{rel}    git diff --no-index {p.sources[rel]} {DEST}/{rel}")
    _list(f"In {DEST}/ and not from the package (this repository's own files; a .py file here can shadow a "
          "module the gate imports):", p.own)
    _list("Templates that changed in the package since the install, or are new in it. The files filled "
          "from them are not touched: compare and bring the change over by hand:", p.templates, "")
    if keep_merger:
        print(f"factory/factory-merger.py {would}kept as the new package's merger, so the EE merger step that still "
              "names it keeps merging; it goes in the last merge request of the move")
    _list(f"Rewritten for {DEST}/, {would}{len(roots)}:", sorted(roots), "")
    if layout.kind == "move":
        print("Not changed by this tool, to do after the merge:")
        for item in [*missed, *CANNOT_CHANGE]:
            print(f"  {item}")
    elif missed:
        _list("Not changed by this tool:", missed, "")
    note = exclude_note(repo)
    if note:
        print(note)
    if RECORD in todo and old is None:
        print(f"{DEST}/{RECORD} {would}written: the record the next upgrade starts from")
    if not todo and not moves and not roots:
        print("upgrade: nothing to do, " + (f"{len(p.differs)} file(s) differ from the package (above)"
                                             if p.differs else f"{DEST}/ is the package's"))
    elif a.dry_run:
        print("upgrade: dry run, nothing was changed")
    else:
        print(f"upgrade: done, {len(todo) + len(roots)} file(s) written"
              + (f", {len(moves)} moved" if moves else "")
              + ". Read `git status` and `git diff`, commit, and open the merge request.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

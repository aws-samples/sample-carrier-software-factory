"""Which EE UI tests a merge request runs (#118): the CI job `ee-ui`, through ui/port-tests.sh.

`select` reads the merge request's diff and answers `all`, `none`, or a list of paths in the
layout ui/port-tests.sh stages into a Kiro Crew `website/`. On that list ui/vitest-run.sh runs
`vitest related` (the tests whose imports reach a listed file) plus every staged test that
reads files or runs programs (`fs-tests`): their input is not in the import graph. Rules, in
order:

1. All: not a merge request (no base), the label `tests::full`, a diff that cannot be read, or
   a changed path in FULL: what every test runs under (port-tests.sh, vitest-run.sh, the test
   and type configs, CORE and UPSTREAM, which name the dashboard and the upstream tests, the core
   patches, package files, this selector, `.gitlab-ci.yml`, `.gitlab/checks.yml`), the setup file every test loads,
   and the shared type modules (`*types.ts`, `*.d.ts`).
2. All: a staged file deleted or renamed (its importers are not found from a path that is
   gone).
3. A file port-tests.sh stages: its staged path (`ui/issue-radar-ee/<p>` ->
   `src/apps/issue-radar-ee/<p>`, `ui/tests-ee/<n>.test.tsx` and `<n>Fixtures.ts` ->
   `src/test/eeown-<n>`, `tools/check-ui-keys.{mjs,d.mts}` -> `src/test/eeown-check-ui-keys.*`).
4. Any other path under `ui/` that port-tests.sh does not stage and no test reads (`ui/shots/`,
   other files in `ui/tests-ee/`): nothing. Any other path under `ui/`: all.
5. Anything else (the rest of the repository): nothing.

`select` prints the reasons and, as its last line, `SELECT all`, `SELECT none` or `SELECT <n>`;
with `<n>`, the out file holds one staged path per line. Anything unexpected prints `SELECT all`.

    python3 apps/issue-radar-ee/tools/ui_select.py select --repo . --base <sha> --labels <l> --out <file>
    python3 <repo>/apps/issue-radar-ee/tools/ui_select.py fs-tests --website <website dir>
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys

EE = "apps/issue-radar-ee/"
UI = EE + "ui/"
FULL_LABEL = "tests::full"

FULL = [UI + "port-tests.sh", UI + "vitest-run.sh", UI + "vitest.ee.config.ts", UI + "tsconfig.ee.json",
        UI + "vite.ee.config.ts", UI + "*package.json", UI + "*package-lock.json", UI + "*.npmrc",
        EE + "CORE", EE + "UPSTREAM", EE + "core-patches/*", EE + "tools/ui_select.py", ".gitlab-ci.yml",
        ".gitlab/checks.yml", UI + "issue-radar-ee/ee/forkEnglish.setup.ts", UI + "issue-radar-ee/ee/forkEnglish.ts",
        UI + "issue-radar-ee/ee/forkEnglish.json"]
TYPES = re.compile(r"(^|/)[^/]*[Tt]ypes?\.ts$|\.d\.ts$")
NOT_STAGED = [UI + "shots/*", UI + "tests-ee/*"]   # under ui/, read by no test (rule 4)

# A staged test that reads files or starts programs: its input is not in its import graph.
READS_FILES = re.compile(r"node:fs|from ['\"]fs(/promises|-extra)?['\"]|require\(['\"]fs|import\(['\"](node:)?fs|readFileSync|readdirSync|"
                         r"existsSync|statSync|globSync|"
                         r"import\.meta\.(glob|url|dirname)|__dirname|child_process|execSync|spawnSync")


def staged(path: str) -> str | None:
    """The path port-tests.sh copies a repository file to, or None when it copies it nowhere."""
    if path.startswith(UI + "issue-radar-ee/"):
        return "src/apps/issue-radar-ee/" + path[len(UI + "issue-radar-ee/"):]
    if path.startswith(UI + "tests-ee/"):
        name = path[len(UI + "tests-ee/"):]
        if "/" not in name and (name.endswith(".test.tsx") or name.endswith("Fixtures.ts")):
            return "src/test/eeown-" + name
        return None
    if path in (EE + "tools/check-ui-keys.mjs", EE + "tools/check-ui-keys.d.mts"):
        return "src/test/eeown-" + path.rsplit("/", 1)[1]
    return None


def select(changes: list[tuple[str, str]], labels: str = "") -> tuple[str, list[str], list[str]]:
    """changes: (git status letter, path) pairs; a rename gives its old and its new path.
    Returns (all|none|related, staged paths, reasons)."""
    if FULL_LABEL in [x.strip() for x in labels.split(",")]:
        return "all", [], [f"label {FULL_LABEL}"]
    out: list[str] = []
    why: list[str] = []
    for status, path in changes:
        if any(fnmatch.fnmatch(path, p) for p in FULL):
            return "all", [], [f"{path}: every test runs under it"]
        if path.startswith(UI + "issue-radar-ee/") and TYPES.search(path):
            return "all", [], [f"{path}: a shared type module"]
        target = staged(path)
        if target is not None and status[:1] in ("D", "R"):
            return "all", [], [f"{path}: deleted or renamed, its importers are not found from it"]
        if target is not None:
            if target not in out:
                out.append(target)
            why.append(f"{path} -> {target}")
        elif path.startswith(UI):
            if any(fnmatch.fnmatch(path, p) for p in NOT_STAGED):
                why.append(f"{path}: not staged, read by no test")
            else:
                return "all", [], [f"{path}: under ui/, not known to this selector"]
        else:
            why.append(f"{path}: not read by the UI tests")
    return ("related" if out else "none"), out, why


def diff(repo: str, base: str) -> list[tuple[str, str]]:
    # -z: a path with an unusual character comes as it is, not quoted.
    raw = subprocess.run(["git", "-C", repo, "diff", "--name-status", "-z", "-M", base, "HEAD"], capture_output=True,
                         text=True, check=True, timeout=120).stdout
    fields = raw.split("\0")
    if fields and fields[-1] == "":
        fields.pop()
    changes, i = [], 0
    while i < len(fields):
        status = fields[i]
        n = 2 if status[:1] in ("R", "C") else 1
        paths = fields[i + 1:i + 1 + n]
        if not status or len(paths) != n:
            raise ValueError(f"unexpected diff output at {status!r}")
        changes += [(status, p) for p in paths]
        i += 1 + n
    return changes


def fs_tests(website: str) -> list[str]:
    """The staged tests (the set port-tests.sh runs) whose source reads files or runs programs."""
    found = []
    roots = [("src/test", lambda n: (n.startswith("ee-") and re.search(r"\.test\.tsx?$", n))
              or (n.startswith("eeown-") and n.endswith(".test.tsx"))),
             ("src/apps/issue-radar-ee", lambda n: re.search(r"\.test\.tsx?$", n))]
    for root, want in roots:
        top = os.path.join(website, root)
        for d, dirs, files in os.walk(top):
            dirs.sort()
            if root == "src/test":
                dirs[:] = []                       # port-tests.sh stages into src/test itself only
            for n in sorted(files):
                if not want(n):
                    continue
                p = os.path.join(d, n)
                with open(p, encoding="utf-8", errors="replace") as f:
                    if READS_FILES.search(f.read()):
                        found.append(os.path.relpath(p, website))
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--repo", default=".")
    s.add_argument("--base", default="")
    s.add_argument("--labels", default="")
    s.add_argument("--out", required=True)
    f = sub.add_parser("fs-tests")
    f.add_argument("--website", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "fs-tests":
        print("\n".join(fs_tests(a.website)))
        return 0
    try:
        if not a.base:
            mode, paths, why = "all", [], ["no merge request base"]
        else:
            mode, paths, why = select(diff(a.repo, a.base), a.labels)
    except Exception as e:                         # a selection that cannot be made runs everything
        mode, paths, why = "all", [], [f"cannot select: {e}"]
    for w in why:
        print(w)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write("".join(p + "\n" for p in paths))
    print("SELECT " + ({"all": "all", "none": "none"}.get(mode) or str(len(paths))))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Which tests a merge request runs (#98): the map of the default branch, the diff, five rules.

The map (`coverage_map.py`, updated by the `test-map` job after every merge) says which tests
executed each line of each source file. For one job of a merge request (`test`: the package's own
tests; `backend`: EE's backend tests as `run-tests.sh` stages them) this script answers `all`,
`none` or a list of pytest node ids. Rules, in order:

1. The whole job runs when the merge request changes what the map cannot see (dependencies, the
   test harness, CI, this selector, the core pin or patches), when the target branch has no
   map or its map is more than MAX_AGE commits away from the merge request's base,
   when the merge request has the label `tests::full`, and outside a merge request.
2. A changed or new test file runs in full; a changed test helper (a file under the tests that is
   not `test_*.py`) runs the whole job; a deleted test file runs nothing of its own.
3. A changed `.py` source: the functions the diff touches are found at the merge request's head
   and located by name in the map's commit; the tests that executed any line of them run. An
   edit outside any function, a function the map's commit does not have, or a file that does
   not parse runs every test that executed the file.
4. Any other file a test's source names (a template, a prompt, a YAML or JSON file read at run
   time, a doc a test reads): the tests of the files that name it. A data file inside a Python
   package that no test names runs the whole job of that package.
5. Anything else (docs no test names, the UI) runs no Python tests; for `backend`, so does any
   file outside EE that rules 1 to 3 do not take, since `run-tests.sh` stages only EE.

For `test`, every test marked `repo_wide` (#160) is added to whatever rules 2 to 5 select,
`none` included: such a test checks the repository as a whole (the tree, `factory.yml`, the
docs baseline), so no rule above can tell which change it depends on.

Run from the repository root:

    python3 .gitlab/test-select/selection.py --job test|backend --out <ids file>

It prints the reasons and, as its last line, `SELECT all`, `SELECT none` or `SELECT <n>`; with
`<n>`, the ids file holds one node id per line. Anything unexpected prints `SELECT all`: a
selection that cannot be made runs everything.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import gzip
import json
import os
import re
import subprocess
import sys

EE = "apps/issue-radar-ee/"
MAX_AGE = 30
FULL_LABEL = "tests::full"
MAP_JOB = "test-map"
MAP_PATH = "test-map/map.json.gz"

FULL = {  # job -> paths that force the whole job (rule 1)
    "backend": ["requirements*.txt", "factory/requirements-ci.txt", "pyproject.toml", EE + "pyproject.toml", "*conftest.py", EE + "run-tests.sh",
                EE + "CORE", EE + "UPSTREAM", EE + "core-patches/*", EE + "tools/stock-core.sh", ".gitlab-ci.yml",
                ".gitlab/checks.yml", ".gitlab/test-select/*", ".gitlab/ee-ui/trusted.py"],
    "test": ["requirements*.txt", "factory/requirements-ci.txt", "pyproject.toml", "tests/conftest.py", "tests/harness.py",
             "apps/factory-costs/tests/conftest.py", ".gitlab-ci.yml", ".gitlab/checks.yml",
             ".gitlab/test-select/*", ".gitlab/ee-ui/trusted.py"],
}
# Folders whose non-Python files are package data (rule 4: none named means the whole job).
PKG = {"backend": [EE + "src/", EE + "app/"],
       "test": ["factory/", "review/", "merger/", "apps/factory-costs/backend/", "tools/", "templates/"]}
# #720 part 3: inside the package data, the built UI. No backend test names it (ee-ui-dist checks
# it), so a change to it alone is no backend change (rule 5), not the whole job.
NOT_PKG = {"backend": [EE + "app/issue-radar-ee/ui/dist/"], "test": []}


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True,
                          timeout=120).stdout


def staged_test(path: str) -> tuple[str | None, str | None]:
    """A repository test file -> (job, the node id prefix of its tests as the job names them).
    (job, None): a helper of that job's tests. (None, None): not a test file of a selected job."""
    name = path.rsplit("/", 1)[-1]
    if path.startswith(EE + "tests/install/") or path.startswith(EE + "tests/core-coupled/"):
        return None, None                          # ee-install's, and not run in ee-backend
    if path.startswith((EE + "tests/ee/", EE + "tests/up/")):
        if path.count("/") != (EE + "tests/ee/").count("/") or not name.endswith(".py"):
            return "backend", None
        return "backend", (f"test/eefork/{name}" if name.startswith("test_") else None)
    if path.startswith(EE + "tests/inpkg/"):
        if name.startswith("test_") and name.endswith(".py"):
            return "backend", f"test/eefork/test_inpkg_{name[5:]}"
        return "backend", None
    if path.startswith(EE + "tests/"):
        return "backend", None
    if path.startswith(("tests/", "apps/factory-costs/tests/")):
        if name.startswith("test_") and name.endswith(".py"):
            return "test", path
        return "test", None
    return None, None


def changed_lines(repo: str, base: str, head: str) -> tuple[dict[str, set[int]], set[str]]:
    """({path: head-side line numbers the diff adds or changes}, deleted paths). A pure deletion
    inside a file marks the head line where it happened."""
    out: dict[str, set[int]] = {}
    cur, header = None, False
    for line in git(repo, "diff", "-U0", "--no-renames", "--no-ext-diff", base, head).splitlines():
        # File names only in a file's header: an added body line that starts with `++ ` reads
        # `+++ ...` too.
        if line.startswith("diff --git "):
            header = True
        elif header and line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@") and cur is not None:
            header = False
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
            if m:
                start, n = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
                out.setdefault(cur, set()).update(range(start, start + n) if n else {max(start, 1)})
    deleted = set(git(repo, "diff", "--name-only", "--no-renames", "--diff-filter=D", base, head).split())
    for p in git(repo, "diff", "--name-only", "--no-renames", base, head).split():
        out.setdefault(p, set())
    return out, deleted


def defs(src: str | None) -> list[tuple[str, int, int]] | None:
    """[(qualified name, first line, last line)] of every function and class; None: no parse."""
    if src is None:
        return None
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    res: list[tuple[str, int, int]] = []

    def walk(node: ast.AST, prefix: str) -> None:
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = prefix + ch.name
                first = min([ch.lineno] + [d.lineno for d in ch.decorator_list])
                res.append((q, first, ch.end_lineno or ch.lineno))
                walk(ch, q + ".")
    walk(tree, "")
    return res


def show(repo: str, rev: str, path: str) -> str | None:
    try:
        return git(repo, "show", f"{rev}:{path}")
    except subprocess.CalledProcessError:
        return None


def naming_tests(repo: str, tip: str, path: str) -> list[str]:
    """Test files at *tip* whose source names *path*: its repository path, its path inside EE, or
    its file name."""
    needles = {path, path.rsplit("/", 1)[-1]}
    if path.startswith(EE):
        needles.add(path[len(EE):])
    hits: set[str] = set()
    for n in needles:
        try:
            out = git(repo, "grep", "-l", "-F", "-e", n, tip, "--", "*.py")
        except subprocess.CalledProcessError:
            continue                                # git grep exits 1 when nothing matches
        for h in out.splitlines():
            h = h.split(":", 1)[1] if h.startswith(tip + ":") else h
            if staged_test(h)[1]:
                hits.add(h)
    return sorted(hits)


def select(repo: str, base: str, head: str, tip: str, cmap: dict, job: str,
           neutral: tuple[str, ...] = ()) -> tuple[str | list[str], list[str]]:
    """("all" | sorted node ids, the reasons) for *job*, rules 2 to 5 (rule 1's paths too).
    Paths matching a *neutral* pattern are passed over (the map's update, map_update.py)."""
    ids_of_job = [t for t, j in zip(cmap["tests"], cmap["jobs"]) if j == job]
    in_job = set(ids_of_job)
    files = cmap["files"]
    tests = cmap["tests"]
    lines, deleted = changed_lines(repo, base, head)
    sel: set[str] = set()
    whole: set[str] = set()                         # test files run in full (rule 2)
    gone: set[str] = set()                          # test files the merge request deletes
    why: list[str] = []

    def of_file(prefix: str) -> set[str]:
        return {t for t in ids_of_job if t.split("::", 1)[0] == prefix}

    for p in sorted(lines):
        if any(fnmatch.fnmatch(p, pat) for pat in neutral):
            why.append(f"{p}: changes no test's coverage")
            continue
        if any(fnmatch.fnmatch(p, pat) for pat in FULL[job]):
            return "all", why + [f"{p}: the whole job (rule 1)"]
        tjob, prefix = staged_test(p)
        if tjob is not None:
            if tjob != job:
                why.append(f"{p}: a test of another job")
                continue
            if prefix is None:
                return "all", why + [f"{p}: a test helper, the whole job (rule 2)"]
            if p in deleted:
                gone.add(prefix)
                why.append(f"{p}: deleted test file (rule 2)")
                continue
            whole.add(prefix)
            why.append(f"{p}: the test file runs in full (rule 2)")
            continue
        if p.endswith(".py"):
            fm = files.get(p)
            if not fm:
                why.append(f"{p}: no test executed it (rule 3)")
                continue
            head_defs = None if p in deleted else defs(show(repo, head, p))
            tip_defs = defs(show(repo, tip, p))
            module_level = head_defs is None or tip_defs is None
            names: set[str] = set()
            if not module_level:
                for ln in lines[p]:
                    inner = [d for d in head_defs if d[1] <= ln <= d[2]]
                    if not inner:
                        module_level = True
                        break
                    names.add(max(inner, key=lambda d: d[1])[0])
            ranges: list[tuple[int, int]] = []
            if not module_level:
                for n in sorted(names):
                    r = [d for d in tip_defs if d[0] == n]
                    if not r:
                        module_level = True
                        break
                    ranges.append((r[0][1], r[0][2]))
            got: set[str] = set()
            for ln, idx in fm.items():
                if module_level or any(a <= int(ln) <= b for a, b in ranges):
                    got.update(tests[i] for i in idx)
            got &= in_job
            sel |= got
            what = "module level or unknown function" if module_level else ", ".join(sorted(names))
            why.append(f"{p}: {what} -> {len(got)} tests (rule 3)")
            continue
        if job == "backend" and not p.startswith(EE):
            # run-tests.sh stages only EE into a Kiro Crew core: a file outside it is none of
            # those tests' files, even when one names a file of the same name (`factory.yml`).
            why.append(f"{p}: outside {EE}, which is all the backend tests see (rule 5)")
            continue
        named = [h for h in naming_tests(repo, tip, p) if staged_test(h)[0] == job]
        if named:
            for h in named:
                sel |= of_file(staged_test(h)[1])
            why.append(f"{p}: named by {len(named)} test files (rule 4)")
            continue
        if any(p.startswith(x) for x in PKG[job]) and not any(p.startswith(x) for x in NOT_PKG[job]):
            return "all", why + [f"{p}: package data no test names, the whole job (rule 4)"]
        why.append(f"{p}: no Python test reads it (rule 5)")
    sel = {t for t in sel if t.split("::", 1)[0] not in whole | gone}
    out = sorted(sel | whole)
    return out, why


# ---------------------------------------------------------------- CI side


def package_version(branch: str) -> str:
    """The generic package version the map of *branch* is stored under (`beta/v0.2` -> `beta-v0.2`)."""
    return re.sub(r"[^A-Za-z0-9.-]", "-", branch).strip(".-") or "default"


def _trusted():
    """`.gitlab/ee-ui/trusted.py`: who may have uploaded a file of the package registry (#136)."""
    import importlib.util
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "ee-ui", "trusted.py")
    spec = importlib.util.spec_from_file_location("trusted", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MAP_STEM, MAP_SUFFIX = "map", ".json.gz"   # test-map uploads map-<pipeline id>.json.gz (update.sh)


def fetch_map(log: list[str], registry=None) -> dict | None:
    """The newest trusted map of the merge request's target branch, from the project's package
    registry (generic package `test-map`, version package_version(target)): uploaded by a push
    pipeline of the default branch under its own id, started by a person in `humans` or the
    `merger` account, at a commit of the branch, not shadowed, with the recorded sha256
    (`.gitlab/ee-ui/trusted.py`, #136). A merge request's job token can upload there too, and a
    forged map would run fewer tests. The default branch has a map, and so does a feature branch
    (#720): its own, uploaded by a push pipeline of it, the starter read from the default
    branch's factory.yml. Before a feature branch's first map exists, no map."""
    target = os.environ.get("CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "")
    if not target or not os.environ.get("CI_JOB_TOKEN"):
        log.append("no merge request target or job token: no map")
        return None
    try:
        tr = _trusted()
        default = os.environ.get("CI_DEFAULT_BRANCH")
        if target != default and not tr.is_feature(target, default):
            log.append(f"{target} is neither the default branch nor a feature branch: no map")
            return None
        reg = registry or tr.Registry(branch=target)
        hit = tr.newest(reg, MAP_JOB, package_version(target), MAP_STEM, MAP_SUFFIX)
        if hit is None:
            log.append(f"no map of {target} that a push pipeline of it uploaded")
            return None
        f, sha = hit
        cmap = json.loads(gzip.decompress(reg.download(MAP_JOB, package_version(target), f)))
        log.append(f"the map {f['file_name']} of {target} at {sha[:12]}")
        return cmap
    except Exception as e:  # noqa: BLE001 -- any failure means: run everything
        log.append(f"the map of {target} could not be read ({type(e).__name__}: {e})")
        return None


def map_age(repo: str, base: str, sha: str) -> int | None:
    """Commits between the map's commit and the merge request's base, either way; None: unknown."""
    target = os.environ.get("CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "")
    try:
        subprocess.run(["git", "-C", repo, "fetch", "-q", f"--depth={MAX_AGE * 3}", "origin", target],
                       capture_output=True, timeout=120, check=False)
        for rev in (sha, base):
            subprocess.run(["git", "-C", repo, "fetch", "-q", "--depth=1", "origin", rev],
                           capture_output=True, timeout=120, check=False)
        a = int(git(repo, "rev-list", "--count", f"{sha}..{base}").strip())
        b = int(git(repo, "rev-list", "--count", f"{base}..{sha}").strip())
        return max(a, b)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        return None


def decide(repo: str, job: str, cmap: dict | None, base: str, head: str, labels: str,
           log: list[str], age=map_age, source: str = "the given map") -> str | list[str]:
    if FULL_LABEL in [x.strip() for x in labels.split(",")]:
        log.append(f"label {FULL_LABEL}: the whole job (rule 1)")
        return "all"
    if not base:
        log.append("not a merge request pipeline: the whole job (rule 1)")
        return "all"
    if cmap is None:
        log.append("no map: the whole job (rule 1)")
        return "all"
    sha = cmap.get("commit", "")
    age = age(repo, base, sha)
    if age is None or age > MAX_AGE:
        log.append(f"the map's commit {sha[:12]} is {age if age is not None else 'an unknown number of'} "
                   f"commits from the base: the whole job (rule 1)")
        return "all"
    # #720: plan.json names the map and its age (main prints this as its MAP line).
    log.append(f"map: {source} at {sha[:12]}, {age} commits from the base")
    res, why = select(repo, base, head, sha, cmap, job)
    log.extend(why)
    return with_repo_wide(repo, head, job, res, log)


#: The pytest marker of a test that checks the repository as a whole (#160): it walks the tree,
#: reads `factory.yml`, `AGENTS.md` or the docs baseline. It executes no line of a file a merge
#: request adds and names no path it changes, so rules 2 to 4 never select it.
REPO_WIDE = "repo_wide"


def _marked(decorators: list[ast.expr]) -> bool:
    for d in decorators:
        node = d.func if isinstance(d, ast.Call) else d
        if isinstance(node, ast.Attribute) and node.attr == REPO_WIDE:
            return True
    return False


def _module_marked(tree: ast.Module) -> bool:
    for st in tree.body:
        if isinstance(st, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in st.targets):
            vals = st.value.elts if isinstance(st.value, (ast.List, ast.Tuple)) else [st.value]
            if _marked(list(vals)):
                return True
    return False


def repo_wide_tests(repo: str, head: str, job: str) -> list[str]:
    """Node ids of the tests marked `repo_wide`, read from the test files at *head* (a new marked
    test counts at once, before any map knows it). A marked module is one whole file."""
    if job != "test":
        return []
    out: list[str] = []
    for p in git(repo, "ls-tree", "-r", "--name-only", head, "--", "tests", "apps/factory-costs/tests").split():
        tjob, prefix = staged_test(p)
        if tjob != job or prefix is None:
            continue
        src = show(repo, head, p)
        if not src or REPO_WIDE not in src:
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        if _module_marked(tree):
            out.append(prefix)
            continue
        for st in tree.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)) and st.name.startswith("test"):
                if _marked(st.decorator_list):
                    out.append(f"{prefix}::{st.name}")
            elif isinstance(st, ast.ClassDef) and st.name.startswith("Test"):
                if _marked(st.decorator_list):
                    out.append(f"{prefix}::{st.name}")
                    continue
                for m in st.body:
                    if (isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name.startswith("test")
                            and _marked(m.decorator_list)):
                        out.append(f"{prefix}::{st.name}::{m.name}")
    return sorted(out)


def with_repo_wide(repo: str, head: str, job: str, res: str | list[str], log: list[str]) -> str | list[str]:
    """*res* with every `repo_wide` test added: they run on every merge request of the job, so
    `SELECT none` becomes a list of them. A test whose whole file is selected is not named again."""
    if not isinstance(res, list):
        return res
    marked = repo_wide_tests(repo, head, job)
    if not marked:
        return res
    whole = {t for t in res if "::" not in t}
    have = set(res)
    add = [t for t in marked if t not in have and t.split("::", 1)[0] not in whole]
    log.append(f"{len(marked)} tests marked {REPO_WIDE} check the repository as a whole: "
               f"every merge request runs them ({len(add)} added)")
    return sorted(set(res) | set(add))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--job", required=True, choices=sorted(FULL))
    ap.add_argument("--out", required=True)
    ap.add_argument("--map", help="a map file instead of the target branch's artifact (tests, local runs)")
    ap.add_argument("--base", default=os.environ.get("CI_MERGE_REQUEST_DIFF_BASE_SHA", ""))
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    log: list[str] = []
    try:
        labels = os.environ.get("CI_MERGE_REQUEST_LABELS", "")
        if a.map:
            with open(a.map, "rb") as fh:
                raw = fh.read()
            cmap = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        else:
            cmap = fetch_map(log) if a.base and FULL_LABEL not in labels else None
        # #720: which map it is, as fetch_map named it: plan.json says so.
        source = next((ln[len("the map "):].split(" at ")[0] for ln in log if ln.startswith("the map ")),
                      "the given map")
        res = decide(a.repo, a.job, cmap, a.base, a.head, labels, log,
                     age=(lambda *_: 0) if a.map else map_age, source=source)
    except Exception as e:  # noqa: BLE001 -- a selection that cannot be made runs everything
        log.append(f"selection failed ({type(e).__name__}: {e}): the whole job")
        res = "all"
    for line in log:
        print("select:", line)
        if line.startswith("map: "):
            print("MAP", line[len("map: "):])
    with open(a.out, "w", encoding="utf-8") as fh:
        if isinstance(res, list):
            fh.write("".join(t + "\n" for t in res))
    print("SELECT", res if isinstance(res, str) else (len(res) if res else "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Keeps the test-to-code map (#98) current after a merge by updating it, not rebuilding it (#117).

The `test-map` job on the default branch runs this in two steps around the test runs
(`.gitlab/test-select/update.sh`):

    python3 .gitlab/test-select/map_update.py plan --out-dir test-map [--map <file>]
    python3 .gitlab/test-select/map_update.py splice --out-dir test-map --commit <sha> \
        [test=<data file>] [backend=<data file>]

`plan` reads the branch's current map from the package registry, but only when a push pipeline
of the branch that a person or the merger started uploaded it (fetch_trusted, as
`.gitlab/ee-ui/trusted.py` reads: a merge request's job token can write there too, #136), and
takes the diff from the map's commit to HEAD. For each job (`test`, `backend`) it picks the
tests that diff affects with selection.py's own rules, except that the paths in NEUTRAL (CI,
the selector) are passed over: they change no test's coverage, and selection.py runs every test
whenever a merge request touches them, so their own rows are never consulted. A changed test
file also reruns the other tests that executed it (they import from it). It writes
`<job>.mode` (`all`, `none` or `ids`), `<job>.ids` (one node id or test file per line) and a
copy of the map (`old.json.gz`). No map, a map no trusted pipeline of the branch uploaded, a map
whose commit is not in the repository, or TEST_MAP_FULL=1: `all` for both jobs, which builds the
map in full; any other failure to read the map fails the job. Only a push pipeline uploads the
map (update.sh, `trusted.py put`): a pipeline run by hand with TEST_MAP_FULL=1 builds it and
uploads nothing.

`splice` builds the rerun's rows from the coverage data (coverage_map.build) and merges them
into the old map: the rows of the rerun tests, of the tests the new data has, and of the tests
of deleted test files go; the other tests' rows in a changed file move by the diff's hunks (a
row on a changed or deleted line goes); a deleted file goes; the new rows are added. It writes
`map.json.gz` for HEAD, or nothing when the map's commit already is HEAD.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import selection as sel  # noqa: E402

JOBS = ("test", "backend")
NEUTRAL = (".gitlab-ci.yml", ".gitlab/checks.yml", ".gitlab/test-select/*", ".gitlab/ee-ui/trusted.py")

Hunk = tuple[int, int, int, int]                   # old start, old count, new start, new count


def hunks(repo: str, old: str, new: str) -> tuple[dict[str, list[Hunk]], set[str]]:
    """({path at *old*: its -U0 hunks}, paths *old* has and *new* does not)."""
    out: dict[str, list[Hunk]] = {}
    cur, header = None, False
    for line in sel.git(repo, "diff", "-U0", "--no-renames", "--no-ext-diff", old, new).splitlines():
        # File names only in a file's header (after `diff --git`, before its first hunk): a
        # removed body line that starts with `-- ` reads `--- ...` too.
        if line.startswith("diff --git "):
            header = True
        elif header and line.startswith("--- "):
            cur = line[6:] if line.startswith("--- a/") else None
        elif line.startswith("@@") and cur is not None:
            header = False
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if m:
                g = [int(x) if x is not None else 1 for x in m.groups()]
                out.setdefault(cur, []).append((g[0], g[1], g[2], g[3]))
    deleted = set(sel.git(repo, "diff", "--name-only", "--no-renames", "--diff-filter=D", old, new).split())
    return out, deleted


def shift(line: int, hs: list[Hunk]) -> int | None:
    """Where old *line* is after the hunks *hs*; None: the diff changed or deleted it."""
    delta = 0
    for os_, ol, _ns, nl in hs:
        if ol and os_ <= line < os_ + ol:
            return None
        if line >= (os_ + ol if ol else os_ + 1):  # ol == 0: lines were inserted after os_
            delta += nl - ol
        else:
            break
    return line + delta


def matches(test: str, picked: set[str]) -> bool:
    """A node id of *picked*, or in a test file of *picked*."""
    return test in picked or test.split("::", 1)[0] in picked


def splice(old: dict | None, new: dict, modes: dict[str, str], ids: dict[str, list[str]],
           hs: dict[str, list[Hunk]], deleted: set[str], commit: str) -> dict:
    """The map at *commit*: *old* with the rerun tests' rows replaced by *new*'s (see the module
    docstring). *modes*: job -> all | none | ids; *ids*: job -> the node ids or test files rerun."""
    fresh = set(zip(new["jobs"], new["tests"]))
    gone: dict[str, set[str]] = {}
    for p in deleted:
        job, prefix = sel.staged_test(p)
        if job and prefix:
            gone.setdefault(job, set()).add(prefix)
    tests: list[str] = []
    jobs: list[str] = []
    files: dict[str, dict[int, set[int]]] = {}
    rerun = {j: set(v) for j, v in ids.items()}
    if old is not None:
        keep: dict[int, int] = {}
        for i, (t, j) in enumerate(zip(old["tests"], old["jobs"])):
            if (modes.get(j) == "all" or (j, t) in fresh or matches(t, rerun.get(j, set()))
                    or matches(t, gone.get(j, set()))):
                continue
            keep[i] = len(tests)
            tests.append(t)
            jobs.append(j)
        for path, rows in old["files"].items():
            if path in deleted:
                continue
            per = files.setdefault(path, {})
            for ln, idx in rows.items():
                kept = {keep[i] for i in idx if i in keep}
                to = shift(int(ln), hs.get(path, [])) if kept else None
                if to is not None:
                    per.setdefault(to, set()).update(kept)
    index = {(j, t): i for i, (t, j) in enumerate(zip(tests, jobs))}
    for t, j in zip(new["tests"], new["jobs"]):
        index[(j, t)] = len(tests)
        tests.append(t)
        jobs.append(j)
    for path, rows in new["files"].items():
        per = files.setdefault(path, {})
        for ln, idx in rows.items():
            per.setdefault(int(ln), set()).update(index[(new["jobs"][i], new["tests"][i])] for i in idx)
    return {"commit": commit, "tests": tests, "jobs": jobs,
            "files": {p: {str(ln): sorted(ix) for ln, ix in sorted(per.items())}
                      for p, per in sorted(files.items()) if per}}


def fetch_trusted(log: list[str], branch: str, registry=None) -> dict | None:
    """The newest map of *branch* that a push pipeline of the default branch uploaded under its
    own id, started by a person in `humans` or the `merger` account, at a commit of the branch,
    not shadowed, with the recorded sha256 (`.gitlab/ee-ui/trusted.py`, read the same way as by
    selection.py's `fetch_map`, #136); None: no such map, and the map is built in full. Any other
    failure raises (the job fails, and the next merge updates from the older map)."""
    if not (branch and os.environ.get("CI_JOB_TOKEN")):
        log.append("no branch or job token: no map")
        return None
    tr = sel._trusted()
    default = os.environ.get("CI_DEFAULT_BRANCH")
    if branch != default and not tr.is_feature(branch, default):
        log.append(f"{branch} is neither the default branch nor a feature branch: no map")
        return None
    # #720: a feature branch's own map; before its first one, the map is built in full.
    reg = registry or tr.Registry(branch=branch)
    version = sel.package_version(branch)
    hit = tr.newest(reg, sel.MAP_JOB, version, sel.MAP_STEM, sel.MAP_SUFFIX)
    if hit is None:
        log.append(f"no map of {branch} that a push pipeline of it uploaded")
        return None
    f, sha = hit
    body = reg.download(sel.MAP_JOB, version, f)   # raises when the bytes are not the ones recorded
    log.append(f"the map {f['file_name']} at {sha[:12]}")
    return json.loads(gzip.decompress(body))


def importers(cmap: dict, job: str, picked: list[str], deleted: set[str]) -> set[str]:
    """The tests of *job* outside a picked test file that executed it: they import from it."""
    files = {p for p in picked if "::" not in p}
    out: set[str] = set()
    for f in files:
        if f in deleted:
            continue
        for idx in cmap["files"].get(f, {}).values():
            for i in idx:
                t = cmap["tests"][i]
                if cmap["jobs"][i] == job and t.split("::", 1)[0] not in files:
                    out.add(t)
    return out


def has_commit(repo: str, sha: str) -> bool:
    if not re.fullmatch(r"[0-9a-f]{7,64}", sha or ""):
        return False
    def present() -> bool:
        return subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{sha}^{{commit}}"],
                              capture_output=True, timeout=30, check=False).returncode == 0
    if present():
        return True
    r = subprocess.run(["git", "-C", repo, "fetch", "-q", "--depth=1", "origin", sha],
                       capture_output=True, text=True, timeout=120, check=False)
    unknown = ("not our ref", "couldn't find remote ref", "no such remote ref", "does not appear to be a git repository")
    if r.returncode != 0 and not any(u in r.stderr.lower() for u in unknown):
        # A fetch that failed (the network, the forge) says nothing about the commit: fail the
        # job rather than rebuild the whole map, which #111 decision 3 rules out.
        raise RuntimeError(f"git fetch {sha[:12]} failed: {r.stderr.strip()[-200:]}")
    return present()


def plan(repo: str, head: str, cmap: dict | None, log: list[str]) -> dict[str, str | list[str]]:
    """job -> "all" | node ids (and test files) to rerun for the map; [] reruns nothing."""
    if os.environ.get("TEST_MAP_FULL") == "1":
        log.append("TEST_MAP_FULL=1: the map is built in full")
        return {j: "all" for j in JOBS}
    if cmap is None:
        log.append("no map: the map is built in full")
        return {j: "all" for j in JOBS}
    sha = cmap.get("commit", "")
    if not has_commit(repo, sha):
        log.append(f"the map's commit {sha[:12]} cannot be read: the map is built in full")
        return {j: "all" for j in JOBS}
    out: dict[str, str | list[str]] = {}
    _, deleted = hunks(repo, sha, head)
    for j in JOBS:
        res, why = sel.select(repo, sha, head, sha, cmap, j, neutral=NEUTRAL)
        log.extend(f"{j}: {w}" for w in why)
        if isinstance(res, list):
            more = importers(cmap, j, res, deleted) - set(res)
            if more:
                log.append(f"{j}: {len(more)} tests outside the changed test files executed them")
            res = sorted(set(res) | more)
        out[j] = res
    return out


def read_map(path: str) -> dict:
    with open(path, "rb") as fh:
        raw = fh.read()
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def write_map(path: str, m: dict) -> int:
    body = gzip.compress(json.dumps(m, separators=(",", ":")).encode(), mtime=0)
    with open(path, "wb") as fh:
        fh.write(body)
    return len(body)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--map", help="a map file instead of the branch's package (tests, local runs)")
    s = sub.add_parser("splice")
    s.add_argument("--commit", required=True)
    s.add_argument("data", nargs="*", help="job=<coverage data file> of the jobs that reran tests")
    for x in (p, s):
        x.add_argument("--out-dir", required=True)
        x.add_argument("--repo", default=".")
        x.add_argument("--head", default="HEAD")
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    old_path = os.path.join(a.out_dir, "old.json.gz")
    if a.cmd == "plan":
        log: list[str] = []
        if a.map:
            cmap = read_map(a.map)
        else:
            cmap = fetch_trusted(log, os.environ.get("CI_COMMIT_BRANCH", ""))
        res = plan(a.repo, a.head, cmap, log)
        if cmap is not None and all(v == "all" for v in res.values()):
            cmap = None
        if cmap is not None:
            write_map(old_path, cmap)
        elif os.path.exists(old_path):
            os.unlink(old_path)
        for line in log:
            print("map-update:", line)
        for j, v in res.items():
            mode = "all" if v == "all" else ("ids" if v else "none")
            with open(os.path.join(a.out_dir, f"{j}.mode"), "w", encoding="utf-8") as fh:
                fh.write(mode + "\n")
            with open(os.path.join(a.out_dir, f"{j}.ids"), "w", encoding="utf-8") as fh:
                fh.write("".join(t + "\n" for t in v) if isinstance(v, list) else "")
            print(f"map-update: {j} reruns {mode if mode != 'ids' else len(v)}")
        return 0
    out_path = os.path.join(a.out_dir, "map.json.gz")
    if os.path.exists(out_path):
        os.unlink(out_path)
    old = read_map(old_path) if os.path.exists(old_path) else None
    modes, ids = {}, {}
    for j in JOBS:
        with open(os.path.join(a.out_dir, f"{j}.mode"), encoding="utf-8") as fh:
            modes[j] = fh.read().strip()
        with open(os.path.join(a.out_dir, f"{j}.ids"), encoding="utf-8") as fh:
            ids[j] = fh.read().split()
    if old is None and any(modes[j] != "all" for j in JOBS):
        print("map-update: no old map and a job not run in full: no map", file=sys.stderr)
        return 1
    commit = sel.git(a.repo, "rev-parse", a.commit).strip()
    if old is not None and old.get("commit") == commit:
        print(f"map-update: the map already is of {commit[:12]}: nothing to upload")
        return 0
    sources = []
    for d in a.data:
        job, _, path = d.partition("=")
        if modes.get(job, "none") == "none":
            continue
        if not os.path.exists(path):
            print(f"map-update: no data for {job} at {path}", file=sys.stderr)
            return 1
        sources.append((job, path))
    missing = [j for j in JOBS if modes[j] != "none" and j not in {s for s, _ in sources}]
    if missing:
        print(f"map-update: no data for {', '.join(missing)}, which reran tests", file=sys.stderr)
        return 1
    if sources:
        import coverage_map
        new = coverage_map.build(a.repo, commit, sources)
    else:
        new = {"tests": [], "jobs": [], "files": {}}
    hs, deleted = hunks(a.repo, old["commit"], commit) if old else ({}, set())
    m = splice(old, new, modes, ids, hs, deleted, commit)
    size = write_map(out_path, m)
    per_job = {j: m["jobs"].count(j) for j in sorted(set(m["jobs"]))}
    print(f"map-update: {len(m['files'])} files, tests per job {per_job}, {len(new['tests'])} rerun, "
          f"{len(hs)} files shifted, {size} bytes gzipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())

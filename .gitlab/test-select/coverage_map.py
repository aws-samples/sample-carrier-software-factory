"""Builds the test-to-code map (#98) from the `test-map` job's coverage data files.

    python3 .gitlab/test-select/coverage_map.py --root <repository> --commit <sha> \
        --out test-map/map.json.gz test=<data file> backend=<data file> ...

Each data file holds one job's run with a context per test: pytest-cov's `<node id>|run` (and
`|setup`, `|teardown`) in the pytest process, and the bare node id from a script the test ran in
a separate process (covctx.py). Only files under --root count, by their path in the repository.

map.json.gz = {"commit": sha, "tests": [node id], "jobs": [job of each test],
               "files": {path: {line: [test index]}}}
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys

PHASES = ("|run", "|setup", "|teardown")


def test_id(ctx: str) -> str:
    for p in PHASES:
        if ctx.endswith(p):
            return ctx[: -len(p)]
    return ctx


def build(root: str, commit: str, sources: list[tuple[str, str]]) -> dict:
    import coverage

    root = os.path.realpath(root).rstrip("/") + "/"
    index: dict[str, int] = {}
    tests: list[str] = []
    jobs: list[str] = []
    files: dict[str, dict[str, set[int]]] = {}
    for job, path in sources:
        data = coverage.CoverageData(path)
        data.read()
        for f in data.measured_files():
            real = os.path.realpath(f)
            if not real.startswith(root):
                continue
            per = files.setdefault(real[len(root):], {})
            for line, ctxs in (data.contexts_by_lineno(f) or {}).items():
                for c in ctxs:
                    t = test_id(c)
                    if not t:
                        continue
                    key = f"{job}\0{t}"
                    if key not in index:
                        index[key] = len(tests)
                        tests.append(t)
                        jobs.append(job)
                    per.setdefault(str(line), set()).add(index[key])
    return {"commit": commit, "tests": tests, "jobs": jobs,
            "files": {p: {ln: sorted(ix) for ln, ix in sorted(per.items(), key=lambda kv: int(kv[0]))}
                      for p, per in sorted(files.items()) if per}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("data", nargs="+", help="job=<coverage data file>")
    a = ap.parse_args(argv)
    sources = []
    for d in a.data:
        job, _, path = d.partition("=")
        if not os.path.exists(path):
            print(f"coverage_map: no data for {job} at {path}", file=sys.stderr)
            return 1
        sources.append((job, path))
    m = build(a.root, a.commit, sources)
    body = gzip.compress(json.dumps(m, separators=(",", ":")).encode(), mtime=0)
    with open(a.out, "wb") as fh:
        fh.write(body)
    per_job = {j: m["jobs"].count(j) for j in sorted(set(m["jobs"]))}
    print(f"coverage_map: {len(m['files'])} files, tests per job {per_job}, {len(body)} bytes gzipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())

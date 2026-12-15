"""The test map CI would read for a merge request into *target*, for tools/selected-tests.sh (#151).

    python3 tools/selected_tests_map.py <project> <target> <out>

The newest file of the generic package `test-map` (version of *target*) that CI's own rule trusts
(`.gitlab/ee-ui/trusted.py`, `candidates`): uploaded by a push pipeline of *target* under its own
id, started by a person in `humans` or the `merger` account of *target*'s `factory.yml` (read from
`origin/<target>`, not from this branch), not shadowed by a newer file of its name, at a commit of
`origin/<target>`. The file must have the sha256 the registry recorded, and the map's `commit`
must be that commit. A merge request's job token can upload to the package registry, so a map
that fails any of these is never read: its commit reaches `git` as an argument. The registry is
read through `glab api`. Prints the file's name and exits 0, or says why not and exits 3.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEM, SUFFIX = "map", ".json.gz"
SHA = re.compile(r"[0-9a-f]{40}")


def _trusted():
    path = os.path.join(ROOT, ".gitlab", "ee-ui", "trusted.py")
    spec = importlib.util.spec_from_file_location("trusted", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def glab(path: str, raw: bool = False):
    r = subprocess.run(["glab", "api", path], capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"glab api {path.split('?')[0]} failed")
    if raw:
        return r.stdout
    t = r.stdout.decode("utf-8", "replace")
    start = min([i for i in (t.find("["), t.find("{")) if i >= 0] or [0])
    return json.loads(t[start:])


def version_of(branch: str) -> str:
    return re.sub(r"[^A-Za-z0-9.-]", "-", branch).strip(".-") or "default"


def on_target(sha: str, target: str) -> bool:
    r = subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", sha, f"refs/remotes/origin/{target}"],
                       capture_output=True, timeout=60)
    return r.returncode == 0


def find(project: str, target: str, out: str) -> str:
    tr = _trusted()
    version = version_of(target)
    pkgs = glab(f"projects/{project}/packages?package_type=generic&package_name=test-map"
                f"&package_version={version}&per_page=100")
    pkg = next((p for p in pkgs if p.get("name") == "test-map" and p.get("version") == version), None)
    if pkg is None:
        raise LookupError(f"no test-map package {version}")
    files = glab(f"projects/{project}/packages/{pkg['id']}/package_files?order_by=created_at&sort=desc&per_page=100")
    yml = subprocess.run(["git", "-C", ROOT, "show", f"refs/remotes/origin/{target}:factory.yml"],
                         capture_output=True, text=True, timeout=60)
    people = tr.people_of(yml.stdout) if yml.returncode == 0 else set()
    for f, sha in tr.candidates(files, STEM, SUFFIX, target, people):
        if not on_target(sha, target):
            continue
        body = glab(f"projects/{project}/packages/generic/test-map/{version}/{f['file_name']}", raw=True)
        if hashlib.sha256(body).hexdigest() != f.get("file_sha256"):
            raise LookupError(f"{f['file_name']} is not the file the registry recorded")
        cmap = json.loads(gzip.decompress(body))
        if not (isinstance(cmap, dict) and cmap.get("commit") == sha and SHA.fullmatch(sha)):
            raise LookupError(f"{f['file_name']} is not a map of {sha[:12]}")
        if any(str(t).startswith("-") for t in cmap.get("tests") or []):
            raise LookupError(f"{f['file_name']} names a test that reads as an option")
        with open(out, "wb") as fh:
            fh.write(body)
        return f["file_name"]
    raise LookupError(f"no map of {target} from a push pipeline of it that a person in humans or the merger started")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.split("\n\n", 1)[0])
        return 2
    try:
        print(find(*argv))
        return 0
    except Exception as e:  # noqa: BLE001 -- any failure means: no map, every suite runs whole
        print(f"no map: {e}")
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

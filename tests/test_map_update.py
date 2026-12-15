"""The map's update after a merge (#117): .gitlab/test-select/map_update.py plans and splices."""
from __future__ import annotations

import gzip
import importlib.util
import json
import os
import subprocess
import sys

import pytest

from harness import ROOT

sys.path.insert(0, os.path.join(ROOT, ".gitlab", "test-select"))
_spec = importlib.util.spec_from_file_location("map_update", os.path.join(ROOT, ".gitlab", "test-select", "map_update.py"))
mu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mu)

SRC = "import os\n\n\ndef alpha():\n    return 1\n\n\ndef beta():\n    return 2\n\n\ndef delta():\n    return 4\n"
FILES = {
    "factory/core.py": SRC,
    "factory/other.py": "def gamma():\n    return 3\n",
    "tests/test_core.py": "def test_alpha():\n    pass\n\n\ndef test_beta():\n    pass\n",
    "tests/test_old.py": "def test_o():\n    pass\n",
    ".gitlab-ci.yml": "stages: []\n",
}
TESTS = ["tests/test_core.py::test_alpha", "tests/test_core.py::test_beta", "tests/test_old.py::test_o",
         "test/eefork/test_mod.py::test_a"]
JOBS = ["test", "test", "test", "backend"]
MAP_FILES = {"factory/core.py": {"1": [0, 1, 3], "5": [0], "9": [1], "13": [3]},
             "factory/other.py": {"2": [2]},
             "tests/test_old.py": {"1": [0, 2]}}       # test_alpha imports from test_old.py


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(r, edits: dict, delete=()):
    for p, body in edits.items():
        (r / p).parent.mkdir(parents=True, exist_ok=True)
        (r / p).write_text(body)
    for p in delete:
        (r / p).unlink()
    _git(r, "add", "-A")
    _git(r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c")
    return _git(r, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    tip = commit(r, FILES)
    return r, tip, {"commit": tip, "tests": TESTS, "jobs": JOBS, "files": MAP_FILES}


def rows(m: dict, path: str) -> dict[str, list[str]]:
    return {ln: sorted(m["tests"][i] for i in ix) for ln, ix in m["files"].get(path, {}).items()}


def test_line_shift_by_hunks():
    hs = [(3, 0, 4, 2), (5, 1, 7, 1), (8, 2, 9, 0)]    # 2 lines in after 3, 5 changed, 8-9 deleted
    assert [mu.shift(n, hs) for n in (1, 3, 4, 5, 6, 8, 9, 10)] == [1, 3, 6, None, 8, None, None, 10]
    assert mu.shift(1, [(0, 0, 1, 3)]) == 4              # 3 lines inserted at the top


def test_splice_replaces_rerun_rows_drops_deleted_tests_shifts_the_rest_adds_new_ones(repo):
    r, tip, cmap = repo
    # beta grows by two lines; test_old.py is deleted; test_new.py is new.
    head = commit(r, {"factory/core.py": SRC.replace("    return 2", "    x = 1\n    y = 2\n    return 2"),
                      "tests/test_new.py": "def test_n():\n    pass\n"}, delete=["tests/test_old.py"])
    picked = mu.plan(str(r), head, cmap, [])
    assert picked == {"test": ["tests/test_core.py::test_beta", "tests/test_new.py"], "backend": []}
    # What the rerun recorded at head.
    new = {"tests": ["tests/test_core.py::test_beta", "tests/test_new.py::test_n"], "jobs": ["test", "test"],
           "files": {"factory/core.py": {"1": [0], "9": [0], "10": [0], "11": [0]}, "factory/other.py": {"2": [1]}}}
    hs, deleted = mu.hunks(str(r), tip, head)
    m = mu.splice(cmap, new, {"test": "ids", "backend": "none"}, picked, hs, deleted, head)
    assert m["commit"] == head
    assert sorted(m["tests"]) == ["test/eefork/test_mod.py::test_a", "tests/test_core.py::test_alpha",
                                  "tests/test_core.py::test_beta", "tests/test_new.py::test_n"]
    # test_beta's rows are its new ones; the backend test's row below beta moves down two lines;
    # the deleted test's row is gone; the new test's row is added.
    a, b, ee = "tests/test_core.py::test_alpha", "tests/test_core.py::test_beta", "test/eefork/test_mod.py::test_a"
    assert rows(m, "factory/core.py") == {"1": sorted([a, b, ee]), "5": [a], "9": [b], "10": [b], "11": [b],
                                          "15": [ee]}
    assert rows(m, "factory/other.py") == {"2": ["tests/test_new.py::test_n"]}


def test_ci_and_selector_changes_rerun_nothing_and_no_map_builds_it_in_full(repo):
    r, tip, cmap = repo
    head = commit(r, {".gitlab-ci.yml": "stages: [test]\n", ".gitlab/checks.yml": "x: 1\n",
                      ".gitlab/test-select/selection.py": "# x\n"})
    assert mu.plan(str(r), head, cmap, []) == {"test": [], "backend": []}
    assert mu.plan(str(r), head, None, []) == {"test": "all", "backend": "all"}
    assert mu.plan(str(r), head, {**cmap, "commit": "f" * 40}, []) == {"test": "all", "backend": "all"}
    head2 = commit(r, {"requirements-dev.txt": "pytest\n"})        # a dependency: that job in full
    assert mu.plan(str(r), head2, cmap, [])["test"] == "all"


def test_a_changed_test_file_also_reruns_the_tests_that_import_from_it(repo):
    r, tip, cmap = repo
    head = commit(r, {"tests/test_old.py": "def test_o():\n    assert 1\n"})
    assert mu.plan(str(r), head, cmap, [])["test"] == ["tests/test_core.py::test_alpha", "tests/test_old.py"]


def test_only_a_map_a_trusted_pipeline_of_the_branch_uploaded_is_used(monkeypatch):
    import hashlib

    tr = mu.sel._trusted()
    good = gzip.compress(json.dumps({"commit": "c" * 40, "tests": [], "jobs": [], "files": {}}).encode())
    forged = gzip.compress(json.dumps({"commit": "f" * 40, "tests": [], "jobs": [], "files": {}}).encode())

    def row(name, pipeline, body, source="push", user="owner"):
        return {"file_name": name, "file_sha256": hashlib.sha256(body).hexdigest(),
                "pipelines": [{"id": pipeline, "ref": "beta/v0.2", "source": source, "sha": "a" * 40,
                               "user": {"username": user}}]}

    class Reg(tr.Registry):
        def __init__(self, rows, bodies):
            super().__init__({"CI_API_V4_URL": "https://gl/api/v4", "CI_PROJECT_ID": "7", "CI_JOB_TOKEN": "t",
                              "CI_DEFAULT_BRANCH": "beta/v0.2"})
            self.rows, self.bodies = rows, bodies

        def call(self, url, data=None, method="GET"):
            if "package_files" in url:
                return json.dumps(self.rows).encode()
            if "/generic/" in url:
                return self.bodies[url.rsplit("/", 1)[1]]
            return json.dumps([{"id": 5, "name": "test-map", "version": "beta-v0.2"}]).encode()

        def on_branch(self, sha):
            return sha == "a" * 40

        def people(self):
            return {"owner"}

    for k, v in {"CI_JOB_TOKEN": "t", "CI_DEFAULT_BRANCH": "beta/v0.2"}.items():
        monkeypatch.setenv(k, v)
    rows = [row("map.json.gz", 990, forged),                                   # the old name: no pipeline id
            row("map-980.json.gz", 980, forged, source="merge_request_event"),
            row("map-970.json.gz", 970, forged, user="a-developer"),           # pipeline variables pass ref and source
            row("map-950.json.gz", 950, good)]
    assert mu.fetch_trusted([], "beta/v0.2", registry=Reg(rows, {"map-950.json.gz": good}))["commit"] == "c" * 40
    # No trusted map: built in full.
    log = []
    assert mu.fetch_trusted(log, "beta/v0.2", registry=Reg(rows[:3], {})) is None and "no map of" in log[0]
    # The file read is not the file checked: the job fails.
    with pytest.raises(RuntimeError):
        mu.fetch_trusted([], "beta/v0.2", registry=Reg(rows, {"map-950.json.gz": forged}))
    # The map is uploaded under the pipeline's id, and only by a push of the default branch.
    up = Reg([], {})
    up.put_calls = []
    up.call = lambda url, data=None, method="GET": up.put_calls.append((url, method)) or b"{}"
    up.pipeline = "1234"
    env = {"CI_COMMIT_BRANCH": "beta/v0.2", "CI_PIPELINE_SOURCE": "push"}
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "map.json.gz")
        open(p, "wb").write(good)
        assert tr.put(up, "test-map", "beta-v0.2", "map", p, env=env) == 0
        assert up.put_calls == [("https://gl/api/v4/projects/7/packages/generic/test-map/beta-v0.2/map-1234.json.gz", "PUT")]
        up.put_calls.clear()
        assert tr.put(up, "test-map", "beta-v0.2", "map", p, env={**env, "CI_PIPELINE_SOURCE": "web"}) == 0
        assert up.put_calls == []


def test_the_cli_writes_the_map_for_head_and_nothing_when_it_is_current(repo, tmp_path, capsys):
    r, tip, cmap = repo
    head = commit(r, {".gitlab-ci.yml": "x: 1\n", "docs/guide.md": "words\n"})
    m = tmp_path / "map.json.gz"
    m.write_bytes(gzip.compress(json.dumps(cmap).encode()))
    out = tmp_path / "out"
    assert mu.main(["plan", "--out-dir", str(out), "--map", str(m), "--repo", str(r)]) == 0
    assert (out / "test.mode").read_text() == "none\n" and (out / "backend.mode").read_text() == "none\n"
    assert mu.main(["splice", "--out-dir", str(out), "--commit", "HEAD", "--repo", str(r)]) == 0
    got = json.loads(gzip.decompress((out / "map.json.gz").read_bytes()))
    assert got == {**cmap, "commit": head}
    m.write_bytes((out / "map.json.gz").read_bytes())
    assert mu.main(["plan", "--out-dir", str(out), "--map", str(m), "--repo", str(r)]) == 0
    assert mu.main(["splice", "--out-dir", str(out), "--commit", "HEAD", "--repo", str(r)]) == 0
    assert not (out / "map.json.gz").exists()
    assert "nothing to upload" in capsys.readouterr().out


def test_a_removed_line_that_starts_with_two_dashes_is_no_file_header(tmp_path):
    # Review of 211c495 (gpt-5.6-sol): in a -U0 diff, removing the body line `-- x` reads
    # `--- x`; read as a header, it hid the file's later hunks and kept a row at its old line.
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    body = "A = '''\n-- note\n'''\n\n\ndef f():\n    return 1\n\n\ndef g():\n    return 2\n"
    old = commit(r, {"m.py": body})
    new = commit(r, {"m.py": body.replace("-- note\n", "").replace("    return 2\n", "    return 2\n    # end\n")})
    hs, deleted = mu.hunks(str(r), old, new)
    assert len(hs["m.py"]) == 2 and not deleted, hs


def test_splice_with_a_job_rerun_in_full_keeps_only_the_other_jobs_old_rows(repo):
    r, tip, cmap = repo
    head = commit(r, {"factory/core.py": "# one line on top\n" + SRC})
    new = {"tests": ["tests/test_core.py::test_alpha"], "jobs": ["test"], "files": {"factory/core.py": {"6": [0]}}}
    hs, deleted = mu.hunks(str(r), tip, head)
    m = mu.splice(cmap, new, {"test": "all", "backend": "none"}, {"test": [], "backend": []}, hs, deleted, head)
    # Every old row of `test` goes, also of tests the rerun no longer has; `backend`'s row moves down one.
    ee = "test/eefork/test_mod.py::test_a"
    assert sorted(m["tests"]) == [ee, "tests/test_core.py::test_alpha"]
    assert rows(m, "factory/core.py") == {"2": [ee], "6": ["tests/test_core.py::test_alpha"], "14": [ee]}
    assert rows(m, "factory/other.py") == {} and rows(m, "tests/test_old.py") == {}


def test_record_passes_pytest_exit_4_on_and_removes_its_startup_file(tmp_path):
    # A stand-in for <python>: its site-packages is a temp dir, and pytest exits with $RC.
    site = tmp_path / "site"
    site.mkdir()
    py = tmp_path / "py"
    py.write_text(f'#!/bin/bash\nif [ "$1" = -c ]; then echo {site}; exit 0; fi\nexit "$RC"\n')
    py.chmod(0o755)
    script = os.path.join(ROOT, ".gitlab", "test-select", "record.sh")
    for rc, want in (("4", 4), ("1", 1)):   # 1: the suite failed and left no data, so no map either
        p = subprocess.run(["bash", script, str(py), str(tmp_path / "out" / "cov"), str(tmp_path), "pytest", "x"],
                           env=dict(os.environ, RC=rc), capture_output=True, text=True, timeout=60)
        assert p.returncode == want, p.stdout + p.stderr
        assert list(site.iterdir()) == []
        assert not (tmp_path / "out" / "cov").exists()

"""The merge requests' test selection (#98): .gitlab/test-select/selection.py, rules 1 to 5."""
from __future__ import annotations

import gzip
import importlib.util
import json
import os
import subprocess

import pytest

from harness import ROOT

_spec = importlib.util.spec_from_file_location("selection", os.path.join(ROOT, ".gitlab", "test-select", "selection.py"))
sel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sel)

EE = "apps/issue-radar-ee/"
SRC = '''import os


def alpha():
    return 1


def beta():
    return 2
'''
FILES = {
    "factory/core.py": SRC,
    "factory/prompt.md": "a prompt\n",
    "review/lonely.md": "no test names this\n",
    "tests/test_core.py": "def test_alpha():\n    pass\n\n\ndef test_beta():\n    pass\n",
    "tests/test_prompt.py": "PATH = 'factory/prompt.md'\n\n\ndef test_reads():\n    pass\n",
    "tests/harness.py": "",
    "docs/guide.md": "words\n",
    EE + "src/kirocrew_ee/mod.py": SRC,
    EE + "tests/ee/test_mod.py": "CFG = 'factory.yml'\n\n\ndef test_a():\n    pass\n",
    EE + "tests/inpkg/test_pkg.py": "def test_p():\n    pass\n",
    EE + "tests/install/test_install.py": "def test_i():\n    pass\n",
    EE + "ui/app.tsx": "x\n",
    EE + "app/issue-radar-ee/ui/dist/index.mjs": "export {}\n",
    EE + "app/issue-radar-ee/manifest.json": "{}\n",
}
# The map, as coverage_map.py writes it: alpha's lines ran under test_alpha, beta's under
# test_beta, the import line under both; EE's alpha under test_a.
TESTS = ["tests/test_core.py::test_alpha", "tests/test_core.py::test_beta", "tests/test_prompt.py::test_reads",
         "test/eefork/test_ee_mod.py::test_a", "test/eefork/test_mod.py::test_a", "test/eefork/test_inpkg_pkg.py::test_p"]
JOBS = ["test", "test", "test", "backend", "backend", "backend"]
MAP_FILES = {"factory/core.py": {"1": [0, 1], "5": [0], "9": [1]},
             EE + "src/kirocrew_ee/mod.py": {"1": [4], "5": [4], "9": [5]}}


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    for p, body in FILES.items():
        (r / p).parent.mkdir(parents=True, exist_ok=True)
        (r / p).write_text(body)
    _git(r, "add", "-A")
    _git(r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "tip")
    tip = _git(r, "rev-parse", "HEAD")
    return r, tip, {"commit": tip, "tests": TESTS, "jobs": JOBS, "files": MAP_FILES}


def change(r, edits: dict, delete=()):
    for p, body in edits.items():
        (r / p).parent.mkdir(parents=True, exist_ok=True)
        (r / p).write_text(body)
    for p in delete:
        (r / p).unlink()
    _git(r, "add", "-A")
    _git(r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "mr")
    return _git(r, "rev-parse", "HEAD")


def pick(r, tip, cmap, head, job="test"):
    return sel.select(str(r), tip, head, tip, cmap, job)[0]


@pytest.mark.parametrize("path", ["requirements-dev.txt", "tests/conftest.py", ".gitlab-ci.yml",
                                  ".gitlab/test-select/selection.py", "tests/harness.py"])
def test_rule1_and_helpers_run_the_whole_job(repo, path):
    r, tip, cmap = repo
    head = change(r, {path: "changed\n"})
    assert pick(r, tip, cmap, head) == "all"


def test_the_hashed_ci_list_runs_both_jobs_in_full(repo):
    # #622: a bump of pytest, coverage or uv reaches every test of both jobs.
    r, tip, cmap = repo
    head = change(r, {"factory/requirements-ci.txt": "changed\n"})
    assert pick(r, tip, cmap, head) == "all"
    assert pick(r, tip, cmap, head, "backend") == "all"


@pytest.mark.parametrize("path", [EE + "CORE", EE + "core-patches/kc0.12.1/a.patch", EE + "run-tests.sh",
                                  EE + "tests/ee/conftest.py", EE + "tests/ee/core_coupled_expected.py"])
def test_rule1_backend_paths_run_the_whole_backend_job(repo, path):
    r, tip, cmap = repo
    head = change(r, {path: "changed\n"})
    assert pick(r, tip, cmap, head, "backend") == "all"


def test_rule1_label_no_map_no_merge_request_and_an_old_map(repo):
    r, tip, cmap = repo
    head = change(r, {"docs/guide.md": "more words\n"})
    log = []
    assert sel.decide(str(r), "test", cmap, tip, head, "a, tests::full", log, age=lambda *_: 0) == "all"
    assert sel.decide(str(r), "test", None, tip, head, "", log, age=lambda *_: 0) == "all"
    assert sel.decide(str(r), "test", cmap, "", head, "", log, age=lambda *_: 0) == "all"
    assert sel.decide(str(r), "test", cmap, tip, head, "", log, age=lambda *_: sel.MAX_AGE + 1) == "all"
    assert sel.decide(str(r), "test", cmap, tip, head, "", log, age=lambda *_: None) == "all"
    assert sel.decide(str(r), "test", cmap, tip, head, "", log, age=lambda *_: 3) == []


def test_rule2_a_changed_or_new_test_file_runs_in_full(repo):
    r, tip, cmap = repo
    head = change(r, {"tests/test_core.py": FILES["tests/test_core.py"] + "\n\ndef test_gamma():\n    pass\n",
                      "tests/test_new.py": "def test_n():\n    pass\n"})
    assert pick(r, tip, cmap, head) == ["tests/test_core.py", "tests/test_new.py"]


def test_rule2_ee_tests_under_their_staged_names(repo):
    r, tip, cmap = repo
    head = change(r, {EE + "tests/ee/test_mod.py": "def test_a():\n    assert 1\n",
                      EE + "tests/inpkg/test_pkg.py": "def test_p():\n    assert 1\n"})
    assert pick(r, tip, cmap, head, "backend") == ["test/eefork/test_inpkg_pkg.py", "test/eefork/test_mod.py"]
    # The other job's tests, and tests/install (ee-install's), are not this job's.
    assert pick(r, tip, cmap, head, "test") == []
    head = change(r, {EE + "tests/install/test_install.py": "def test_i():\n    assert 1\n"})
    assert sel.select(str(r), head + "~1", head, tip, cmap, "backend")[0] == []


def test_rule2_a_deleted_test_file_runs_nothing_of_its_own(repo):
    r, tip, cmap = repo
    head = change(r, {}, delete=["tests/test_core.py"])
    assert pick(r, tip, cmap, head) == []


def test_rule3_an_edited_function_runs_the_tests_that_executed_it(repo):
    r, tip, cmap = repo
    head = change(r, {"factory/core.py": SRC.replace("return 2", "return 3")})
    assert pick(r, tip, cmap, head) == ["tests/test_core.py::test_beta"]
    head = change(r, {EE + "src/kirocrew_ee/mod.py": SRC.replace("return 1", "return 0")})
    assert pick(r, tip, cmap, head, "backend") == ["test/eefork/test_mod.py::test_a"]


def test_rule3_a_module_level_edit_or_an_unknown_function_runs_every_test_of_the_file(repo):
    r, tip, cmap = repo
    head = change(r, {"factory/core.py": "import sys\n" + SRC})
    assert pick(r, tip, cmap, head) == ["tests/test_core.py::test_alpha", "tests/test_core.py::test_beta"]
    head2 = change(r, {"factory/core.py": SRC + "\n\ndef gamma():\n    return alpha()\n"})
    # gamma is new: the map's commit does not have it.
    assert pick(r, tip, cmap, head2) == ["tests/test_core.py::test_alpha", "tests/test_core.py::test_beta"]
    head3 = change(r, {"factory/core.py": "def broken(:\n"})
    assert pick(r, tip, cmap, head3) == ["tests/test_core.py::test_alpha", "tests/test_core.py::test_beta"]


def test_rule3_a_file_no_test_executed_runs_nothing(repo):
    r, tip, cmap = repo
    head = change(r, {"factory/unused.py": "def x():\n    pass\n"})
    assert pick(r, tip, cmap, head) == []


def test_rule4_a_named_data_file_runs_the_tests_that_name_it(repo):
    r, tip, cmap = repo
    head = change(r, {"factory/prompt.md": "a better prompt\n"})
    assert pick(r, tip, cmap, head) == ["tests/test_prompt.py::test_reads"]


def test_rule4_package_data_no_test_names_runs_the_whole_job(repo):
    r, tip, cmap = repo
    head = change(r, {"review/lonely.md": "changed\n"})
    assert pick(r, tip, cmap, head) == "all"


def test_a_root_file_an_ee_test_names_runs_no_backend_test(repo):
    # The EE backend tests run staged in a Kiro Crew core and name `factory.yml` as a user
    # repository's file: the installer's own factory.yml is no file of theirs (!108).
    r, tip, cmap = repo
    head = change(r, {"factory.yml": "areas: []\n"})
    assert pick(r, tip, cmap, head, "backend") == []


def test_720_a_change_to_the_built_ui_alone_runs_no_backend_test(repo):
    """#720 part 3: ui/dist is no package data of the backend: a change to it alone plans no
    ee-backend job. The app's other package data still runs the whole job."""
    r, tip, cmap = repo
    head = change(r, {EE + "app/issue-radar-ee/ui/dist/index.mjs": "export const x = 1\n"})
    assert pick(r, tip, cmap, head, "backend") == []
    head = change(r, {EE + "app/issue-radar-ee/manifest.json": '{"v": 2}\n'})
    assert pick(r, tip, cmap, head, "backend") == "all"


def test_720_into_a_feature_branch_a_skills_markdown_change_runs_no_backend_and_names_the_map(repo):
    """#720 part 2, done when: with the feature branch's own map, a merge request that changes one
    skills Markdown file selects no ee-backend test, and the log (plan.json's `map`) names the map
    and its age."""
    r, tip, cmap = repo
    head = change(r, {"skills/kirocrew-factory/guide.md": "a step\n"})
    log = []
    res = sel.decide(str(r), "backend", cmap, tip, head, "", log, age=lambda *_: 3,
                     source="map-951.json.gz of feature/x")
    assert res == []
    assert f"map: map-951.json.gz of feature/x at {tip[:12]}, 3 commits from the base" in log


def test_720_a_test_an_earlier_step_of_the_feature_added_is_selected(repo):
    """#720 part 2, done when: the feature branch's map was made on the branch, so it knows a test
    an earlier step added; a merge request that breaks the code that test runs selects it."""
    r, tip, cmap = repo
    step = change(r, {"factory/later.py": "def gamma():\n    return 3\n",
                      "tests/test_later.py": "from later import gamma\n\n\ndef test_gamma():\n    assert gamma() == 3\n"})
    feature_map = {"commit": step, "tests": [*cmap["tests"], "tests/test_later.py::test_gamma"],
                   "jobs": [*cmap["jobs"], "test"],
                   "files": {**cmap["files"], "factory/later.py": {"1": [6], "2": [6]}}}
    head = change(r, {"factory/later.py": "def gamma():\n    return 4\n"})
    assert sel.select(str(r), step, head, step, feature_map, "test")[0] == ["tests/test_later.py::test_gamma"]
    # The default branch's map, from before the step, does not know the test: it cannot select it.
    assert "tests/test_later.py::test_gamma" not in (sel.select(str(r), step, head, tip, cmap, "test")[0] or [])


def test_720_the_map_line_reaches_plan_json_through_the_real_selection_output(repo, tmp_path, monkeypatch, capsys):
    """The Claude review of 5e65ba9a: selection.py's MAP line, as main prints it, is what
    plan.run_selection reads into plan.json's `map`."""
    import importlib.util
    import subprocess as sp
    r, tip, cmap = repo
    head = change(r, {"docs/guide.md": "more\n"})
    mapfile = tmp_path / "map.json"
    mapfile.write_text(json.dumps(cmap))
    sel.main(["--job", "backend", "--out", str(tmp_path / "ids"), "--map", str(mapfile),
              "--base", tip, "--head", head, "--repo", str(r)])
    printed = capsys.readouterr().out
    assert f"MAP the given map at {tip[:12]}, 0 commits from the base" in printed
    spec = importlib.util.spec_from_file_location("plan720b", os.path.join(os.path.dirname(sel.__file__), "plan.py"))
    plan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plan)
    monkeypatch.setattr(plan.subprocess, "run", lambda *a, **k: sp.CompletedProcess(a, 0, printed, ""))
    got = plan.run_selection("backend", str(tmp_path / "ids"))
    assert got[2] == f"the given map at {tip[:12]}, 0 commits from the base"


def test_720_plan_json_names_the_map_the_selection_read():
    import importlib.util
    path = os.path.join(os.path.dirname(sel.__file__), "plan.py")
    spec = importlib.util.spec_from_file_location("plan720", path)
    plan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plan)
    jobs = {"ee-backend": {"variables": {"SELECT_JOB": "backend"}, "rules": [{"changes": ["apps/**/*"]}]}}
    out = plan._decide(jobs, ["apps/issue-radar-ee/src/x.py"],
                       lambda job, out: ("none", "SELECT none", "map-951.json.gz of feature/x at cccc, 3 commits from the base"),
                       "/nonexistent")
    assert out["ee-backend"]["map"] == "map-951.json.gz of feature/x at cccc, 3 commits from the base"
    assert out["ee-backend"]["run"] is False


def test_rule5_docs_and_ui_run_no_python_tests(repo):
    r, tip, cmap = repo
    head = change(r, {"docs/guide.md": "more words\n", EE + "ui/app.tsx": "y\n"})
    assert pick(r, tip, cmap, head) == []
    assert pick(r, tip, cmap, head, "backend") == []


REPO_WIDE = '''import pytest


@pytest.mark.repo_wide
def test_every_file_has_an_area():
    pass


def test_plain():
    pass


class TestTree:
    @pytest.mark.repo_wide
    def test_walks(self):
        pass
'''


def decide(r, tip, cmap, head, job="test"):
    log: list[str] = []
    return sel.decide(str(r), job, cmap, tip, head, "", log, age=lambda *_: 0), log


def test_a_repo_wide_test_runs_on_a_merge_request_that_touches_nothing_it_executes(repo):
    """#160: !171 added a test file without an area; nothing the docs-gate test executes changed,
    so no rule chose it, and the default branch went red after the merge."""
    r, tip, cmap = repo
    change(r, {"tests/test_tree.py": REPO_WIDE})
    tip2 = _git(r, "rev-parse", "HEAD")
    head = change(r, {"docs/guide.md": "more words\n"})
    assert pick(r, tip2, cmap, head) == []                          # rules 2 to 5 alone: none
    got, log = decide(r, tip2, cmap, head)
    assert got == ["tests/test_tree.py::TestTree::test_walks", "tests/test_tree.py::test_every_file_has_an_area"]
    assert "tests/test_tree.py::test_plain" not in got              # unmarked: not selected
    assert any("repo_wide" in line for line in log)
    assert decide(r, tip2, cmap, head, "backend")[0] == []          # the test job's tests only


def test_a_new_marked_test_counts_at_once_and_a_whole_file_is_not_named_twice(repo):
    r, tip, cmap = repo
    head = change(r, {"tests/test_tree.py": REPO_WIDE})              # the map does not know the file
    got, _ = decide(r, tip, cmap, head)
    assert got == ["tests/test_tree.py"]                            # rule 2 runs it in full


def test_a_marked_module_runs_whole_and_the_whole_job_stays_the_whole_job(repo):
    r, tip, cmap = repo
    change(r, {"tests/test_mod_wide.py": "import pytest\n\npytestmark = [pytest.mark.repo_wide]\n\n\n"
                                           "def test_a():\n    pass\n"})
    tip2 = _git(r, "rev-parse", "HEAD")
    head = change(r, {"docs/guide.md": "more\n"})
    assert decide(r, tip2, cmap, head)[0] == ["tests/test_mod_wide.py"]
    head = change(r, {"tests/harness.py": "x = 1\n"})
    assert decide(r, tip2, cmap, head)[0] == "all"


def test_the_cli_writes_the_ids_and_says_what_it_selected(repo, tmp_path, capsys):
    r, tip, cmap = repo
    head = change(r, {"factory/core.py": SRC.replace("return 2", "return 3")})
    m = tmp_path / "map.json.gz"
    m.write_bytes(gzip.compress(json.dumps(cmap).encode()))
    out = tmp_path / "ids.txt"
    for env in ("CI_MERGE_REQUEST_LABELS",):
        os.environ.pop(env, None)
    assert sel.main(["--job", "test", "--out", str(out), "--map", str(m), "--base", tip, "--head", head,
                     "--repo", str(r)]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "SELECT 1"
    assert out.read_text() == "tests/test_core.py::test_beta\n"
    head = change(r, {"docs/guide.md": "x\n"})
    sel.main(["--job", "test", "--out", str(out), "--map", str(m), "--base", head + "~1", "--head", head,
              "--repo", str(r)])
    assert capsys.readouterr().out.splitlines()[-1] == "SELECT none"
    # Anything unexpected runs everything.
    sel.main(["--job", "test", "--out", str(out), "--map", str(tmp_path / "missing"), "--base", tip,
              "--repo", str(r)])
    assert capsys.readouterr().out.splitlines()[-1] == "SELECT all"


def test_coverage_map_keeps_subprocess_lines_under_their_test(tmp_path):
    coverage = pytest.importorskip("coverage")
    _cspec = importlib.util.spec_from_file_location(
        "coverage_map", os.path.join(ROOT, ".gitlab", "test-select", "coverage_map.py"))
    cm = importlib.util.module_from_spec(_cspec)
    _cspec.loader.exec_module(cm)
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    src = root / "pkg" / "m.py"
    src.write_text("a = 1\nb = 2\n")
    data = coverage.CoverageData(str(tmp_path / "d"))
    data.set_context("tests/test_m.py::test_x|run")
    data.add_lines({str(src): [1]})
    data.set_context("tests/test_m.py::test_sub")       # a script the test ran (covctx.py)
    data.add_lines({str(src): [2]})
    data.set_context("")
    data.add_lines({"/elsewhere/x.py": [1]})
    data.write()
    m = cm.build(str(root), "abc", [("test", str(tmp_path / "d"))])
    assert m["tests"] == ["tests/test_m.py::test_x", "tests/test_m.py::test_sub"]
    assert m["files"] == {"pkg/m.py": {"1": [0], "2": [1]}}


class MapRegistry:
    """A stand-in for trusted.Registry (#136): package files newest first, their bytes, and which
    commits are on the default branch."""

    branch = default = "beta/v0.2"

    def __init__(self, rows, bodies, on=("a" * 40,), people=("owner",)):
        self.rows, self.bodies, self.on, self._people, self.asked = rows, bodies, set(on), set(people), []

    def files(self, package, version):
        self.asked.append((package, version))
        return self.rows

    def people(self):
        return self._people

    def on_branch(self, sha):
        return sha in self.on

    def download(self, package, version, f):
        return sel._trusted().Registry.download(self, package, version, f)

    def call(self, url):
        return self.bodies[url.rsplit("/", 1)[1]]

    base = "https://gl/api/v4/projects/7/packages"


def map_row(name, pipeline, body, source="push", sha="a" * 40, user="owner"):
    import hashlib
    return {"file_name": name, "file_sha256": hashlib.sha256(body).hexdigest(),
            "pipelines": [{"id": pipeline, "ref": "beta/v0.2", "source": source, "sha": sha,
                           "user": {"username": user}}]}


def test_the_map_is_read_only_from_a_trusted_pipeline_of_the_default_branch(monkeypatch):
    good = {"commit": "c" * 40, "tests": [], "jobs": [], "files": {}}
    forged = {"commit": "f" * 40, "tests": [], "jobs": [], "files": {}}
    gz = lambda m: gzip.compress(json.dumps(m).encode())  # noqa: E731
    for k, v in {"CI_JOB_TOKEN": "tok", "CI_MERGE_REQUEST_TARGET_BRANCH_NAME": "beta/v0.2",
                 "CI_DEFAULT_BRANCH": "beta/v0.2"}.items():
        monkeypatch.setenv(k, v)
    rows = [map_row("map.json.gz", 990, gz(forged)),                                  # the old name: no pipeline id
            map_row("map-980.json.gz", 980, gz(forged), source="merge_request_event"),  # a merge request uploaded it
            map_row("map-970.json.gz", 970, gz(forged), user="a-developer"),          # a tag pipeline with variables
            map_row("map-960.json.gz", 960, gz(forged), sha="b" * 40),                # off the branch
            map_row("map-950.json.gz", 950, gz(good))]
    reg = MapRegistry(rows, {"map-950.json.gz": gz(good)})
    log = []
    assert sel.fetch_map(log, registry=reg) == good and "map-950.json.gz" in log[0]
    assert reg.asked == [("test-map", "beta-v0.2")]
    assert sel.package_version("feature/a b") == "feature-a-b"
    # None of them trusted: no map, so the job runs in full.
    log = []
    assert sel.fetch_map(log, registry=MapRegistry(rows[:4], {})) is None and "no map of beta/v0.2" in log[0]
    # The bytes read are not the ones recorded.
    log = []
    assert sel.fetch_map(log, registry=MapRegistry(rows, {"map-950.json.gz": gz(forged)})) is None
    assert "could not be read" in log[0]
    # A merge request into a branch that is neither the default branch nor a feature branch:
    # no map (#720: a feature branch has its own, below).
    monkeypatch.setenv("CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "release/x")
    log = []
    assert sel.fetch_map(log, registry=reg) is None and "neither the default branch nor a feature branch" in log[0]


def test_720_a_merge_request_into_a_feature_branch_reads_that_branchs_own_map(monkeypatch):
    """#720 part 2: the newest trusted map of the feature branch itself, uploaded by a push
    pipeline of it; one of the default branch does not stand in."""
    good = {"commit": "c" * 40, "tests": [], "jobs": [], "files": {}}
    other = {"commit": "d" * 40, "tests": [], "jobs": [], "files": {}}
    gz = lambda m: gzip.compress(json.dumps(m).encode())  # noqa: E731
    for k, v in {"CI_JOB_TOKEN": "tok", "CI_MERGE_REQUEST_TARGET_BRANCH_NAME": "feature/x",
                 "CI_DEFAULT_BRANCH": "beta/v0.2"}.items():
        monkeypatch.setenv(k, v)
    mine = map_row("map-951.json.gz", 951, gz(good))
    mine["pipelines"][0]["ref"] = "feature/x"
    rows = [map_row("map-960.json.gz", 960, gz(other)), mine]   # the newest is the default branch's
    reg = MapRegistry(rows, {"map-951.json.gz": gz(good)})
    reg.branch = "feature/x"
    log = []
    assert sel.fetch_map(log, registry=reg) == good and "map-951.json.gz of feature/x" in log[0]
    assert reg.asked == [("test-map", "feature-x")]
    # Before the branch's first map: no map, and the whole job runs.
    log = []
    reg = MapRegistry(rows[:1], {})
    reg.branch = "feature/x"
    assert sel.fetch_map(log, registry=reg) is None and "no map of feature/x" in log[0]


def test_an_added_line_that_starts_with_two_pluses_is_no_file_header(repo):
    # The same parsing in changed_lines: an added body line `++ x` reads `+++ x`.
    r, tip, cmap = repo
    head = change(r, {"factory/core.py": SRC.replace("import os\n", "import os\nX = '''\n++ y\n'''\n", 1)
                      .replace("    return 2\n", "    return 22\n")})
    lines, _ = sel.changed_lines(str(r), tip, head)
    # The second hunk (beta's body, below the added block) must still be read.
    assert set(lines) == {"factory/core.py"} and max(lines["factory/core.py"]) > 9, lines

"""tools/selected-tests.sh (#151): the tests CI will select, run before a push.

The script runs against a small repository with the real selectors copied in and a fake `glab`
on PATH that answers the package registry's three calls from files. No network, no token."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "selected-tests.sh"
URL = "ssh://git@forge.example/grp/app.git"

FAKE_GLAB = r'''#!/bin/bash
# The fake code host: `glab api <path>` answered from $FAKE_DIR, every call logged.
echo "$*" >> "$FAKE_DIR/calls"
[ "$1" = api ] || exit 1
case "$2" in
  "projects/grp%2Fapp") echo '{"default_branch": "main"}' ;;
  "projects/grp%2Fapp/packages?"*) cat "$FAKE_DIR/packages.json" ;;
  "projects/grp%2Fapp/packages/7/package_files?"*) cat "$FAKE_DIR/files.json" ;;
  "projects/grp%2Fapp/packages/generic/test-map/main/"*) f="$FAKE_DIR/${2##*/}"; [ -f "$f" ] && cat "$f" || exit 1 ;;
  *) echo "{\"message\": \"404 Not Found\"}"; exit 1 ;;
esac
'''


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A repository on `main` with the selectors, an `origin` whose address names grp/app, and
    a branch `work` off it; the fake glab answers from tmp_path/fake."""
    bare, work, fake, bin_ = (tmp_path / n for n in ("origin.git", "work", "fake", "bin"))
    fake.mkdir(); bin_.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    for rel in (".gitlab/test-select/selection.py", "apps/issue-radar-ee/tools/ui_select.py", ".gitlab/ee-ui/trusted.py",
                "tools/selected-tests.sh", "tools/selected_tests_map.py"):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, work / rel)
    (work / "factory.yml").write_text("humans: [alice]\nmerger: [merger-bot]\ncrew: [crew]\ntriager: [triage-bot]\n")
    (work / "docs").mkdir()
    (work / "docs" / "guide.md").write_text("# Guide\n")
    (work / "factory").mkdir()
    (work / "factory" / "fcore.py").write_text("def check():\n    return 1\n")
    for k, v in (("user.email", "t@example.com"), ("user.name", "T"), ("remote.origin.url", URL),
                 (f"url.{bare.as_uri()}.insteadOf", URL)):
        git(work, "config", k, v)
    git(work, "add", "-A"); git(work, "commit", "-q", "-m", "base"); git(work, "push", "-q", "origin", "main")
    git(work, "checkout", "-q", "-b", "work")
    glab = bin_ / "glab"
    glab.write_text(FAKE_GLAB)
    glab.chmod(glab.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "FAKE_DIR": str(fake)}
    base = git(work, "rev-parse", "HEAD")
    return work, fake, env, base


def publish(fake: Path, base: str, *names: str, files=None, who="alice", source="push", commit=None):
    """The `test-map` package of `main` with *names* (newest first, as the registry lists them
    when asked): each a map at *base*, uploaded by a *source* pipeline of `main` under its own id,
    started by *who*."""
    (fake / "packages.json").write_text(json.dumps([{"id": 7, "name": "test-map", "version": "main"}]))
    rows = []
    for n in names:
        body = gzip.compress(json.dumps({"commit": base, "tests": [], "jobs": [], "files": {}, **(files or {}),
                                         **({"commit": commit} if commit else {})}).encode())
        (fake / n).write_bytes(body)
        pid = n.split("-")[1].split(".")[0]
        rows.append({"file_name": n, "file_sha256": hashlib.sha256(body).hexdigest(),
                     "pipelines": [{"id": int(pid), "ref": "main", "source": source, "sha": base, "user": {"username": who}}]})
    (fake / "files.json").write_text(json.dumps(rows))


def run(work, env, *args):
    r = subprocess.run(["bash", "tools/selected-tests.sh", *args], cwd=work, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_a_docs_only_branch_needs_no_suite_and_the_newest_map_by_number_is_read(repo):
    work, fake, env, base = repo
    publish(fake, base, "map-12.json.gz", "map-3.json.gz")
    (work / "docs" / "guide.md").write_text("# Guide\n\nMore words.\n")
    git(work, "commit", "-qam", "docs")
    out = run(work, env)
    assert "the map map-12.json.gz of main" in out, out
    assert "test: not needed" in out and "ee-backend: not needed" in out and "ee-ui: not needed" in out
    calls = (fake / "calls").read_text()
    assert "packages/generic/test-map/main/map-12.json.gz" in calls and "map-3.json.gz" not in calls
    assert "order_by=created_at&sort=desc" in calls
    assert (work / ".selected" / "map.json.gz").exists() and (work / ".selected" / "test.log").exists()


def test_without_a_map_every_suite_runs_whole(repo):
    work, fake, env, base = repo
    (fake / "packages.json").write_text("[]")
    (work / "factory" / "fcore.py").write_text("def check():\n    return 2\n")
    git(work, "commit", "-qam", "code")
    out = run(work, env, "--target", "main")
    assert "no map: no test-map package main: every suite runs whole" in out, out
    assert "test: all\n  python3 -m pytest -q tests apps/factory-costs/tests" in out
    assert "ee-backend: all\n  EE_SKIP_INSTALL_TESTS=1 bash apps/issue-radar-ee/run-tests.sh" in out


def test_selected_ids_get_the_command_that_runs_exactly_them(repo):
    work, fake, env, base = repo
    cmap = {"tests": ["tests/test_fcore.py::test_check[Not yet, please]"], "jobs": ["test"],
            "files": {"factory/fcore.py": {"1": [0], "2": [0]}}}
    publish(fake, base, "map-5.json.gz", files=cmap)
    (work / "factory" / "fcore.py").write_text("def check():\n    return 2\n")
    git(work, "commit", "-qam", "code")
    out = run(work, env)
    # An id with spaces stays one argument (the review of !149).
    assert 'test: 1 selected\n  mapfile -t IDS < .selected/test.txt && python3 -m pytest -q "${IDS[@]}"' in out, out
    assert (work / ".selected" / "test.txt").read_text() == "tests/test_fcore.py::test_check[Not yet, please]\n"


@pytest.mark.parametrize("forged", [{"who": "crew"}, {"who": "mallory"}, {"source": "merge_request_event"},
                                    {"commit": "--open-files-in-pager=touch /tmp/x"}])
def test_a_map_ci_would_not_trust_is_never_read(repo, forged):
    # The review of !149: a merge request's job token can upload `map-<big>.json.gz`; its commit
    # reaches git as an argument. Only a push pipeline of the target, started by a person in
    # `humans` or the `merger`, at a commit of the target, with the map's commit that commit.
    work, fake, env, base = repo
    publish(fake, base, "map-99.json.gz", **forged)
    (work / "docs" / "guide.md").write_text("# Guide\n\nMore.\n")
    git(work, "commit", "-qam", "docs")
    out = run(work, env)
    assert "every suite runs whole" in out and not (work / ".selected" / "map.json.gz").exists(), out


def test_the_backend_command_names_its_ids_file(repo):
    work, fake, env, base = repo
    ee = work / "apps" / "issue-radar-ee" / "src" / "ee.py"
    ee.parent.mkdir(parents=True, exist_ok=True)
    ee.write_text("def run():\n    return 1\n")
    git(work, "add", "-A"); git(work, "commit", "-qm", "ee"); git(work, "push", "-q", "origin", "work:main")
    base = git(work, "rev-parse", "HEAD")
    publish(fake, base, "map-8.json.gz", files={"tests": ["test/eefork/test_ee.py::test_run"], "jobs": ["backend"],
                                                 "files": {"apps/issue-radar-ee/src/ee.py": {"1": [0], "2": [0]}}})
    ee.write_text("def run():\n    return 2\n")
    git(work, "commit", "-qam", "ee change")
    out = run(work, env, "--target", "main", "--base", base)
    assert f"merge base {base[:12]}" in out, out
    assert f"ee-backend: 1 selected\n  EE_TEST_IDS={work.resolve()}/.selected/backend.txt" in out or \
        f"ee-backend: 1 selected\n  EE_TEST_IDS={work}/.selected/backend.txt" in out, out


@pytest.mark.parametrize("args", [["--target"], ["--base"], ["--what"]])
def test_an_option_without_its_value_is_a_usage_error(repo, args):
    work, fake, env, base = repo
    r = subprocess.run(["bash", "tools/selected-tests.sh", *args], cwd=work, env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 2 and "usage:" in r.stderr


def test_an_address_that_names_no_project_is_refused(repo):
    work, fake, env, base = repo
    git(work, "config", "remote.origin.url", "nowhere")
    r = subprocess.run(["bash", "tools/selected-tests.sh"], cwd=work, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 2 and "cannot read the project" in r.stderr


# --- --run (#474) ---------------------------------------------------------------------------------

LOG_TEST = 'import os\n\ndef test_ok():\n    open(os.environ["RUN_LOG"], "a").write("test\\n")\n'


def _suites(work: Path, env: dict, backend_exit: int = 0) -> tuple[Path, Path]:
    """The three suites as stand-ins that log their turn to RUN_LOG: a passing test in each
    folder of `test`, and run-tests.sh and port-tests.sh that log what they were given."""
    import sys
    log = work.parent / "run.log"
    for rel in ("tests/test_one.py", "apps/factory-costs/tests/test_two.py"):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(LOG_TEST)
    ee = work / "apps" / "issue-radar-ee"
    (ee / "ui").mkdir(parents=True, exist_ok=True)
    (ee / "run-tests.sh").write_text(f'echo "backend $1" >> "$RUN_LOG"\nexit {backend_exit}\n')
    (ee / "ui" / "port-tests.sh").write_text('echo "ui $(pwd)" >> "$RUN_LOG"\n')
    git(work, "add", "-A"); git(work, "commit", "-qm", "suites")
    kc = work.parent / "kc"
    (kc / "website").mkdir(parents=True, exist_ok=True)
    env["RUN_LOG"] = str(log)
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env['PATH']}"
    (env.setdefault("PYTHONDONTWRITEBYTECODE", "1"))
    return log, kc


def _run(work, env, *args):
    return subprocess.run(["bash", "tools/selected-tests.sh", "--target", "main", *args], cwd=work, env=env,
                          capture_output=True, text=True, timeout=300)


def test_run_runs_each_needed_suite_in_order_and_says_how_each_went(repo):
    work, fake, env, base = repo
    (fake / "packages.json").write_text("[]")
    log, kc = _suites(work, env)
    r = _run(work, env, "--run", "--kirocrew", str(kc))
    assert r.returncode == 0, r.stdout + r.stderr
    assert log.read_text().splitlines() == ["test", "test", f"backend {kc.resolve()}", f"ui {(kc / 'website').resolve()}"]
    tail = r.stdout.rstrip().splitlines()[-3:]
    assert [line.split(" (")[0] for line in tail] == ["test: passed", "ee-backend: passed", "ee-ui: passed"], r.stdout


def test_run_stops_at_the_first_suite_that_fails(repo):
    work, fake, env, base = repo
    (fake / "packages.json").write_text("[]")
    log, kc = _suites(work, env, backend_exit=1)
    r = _run(work, env, "--run", "--kirocrew", str(kc))
    assert r.returncode == 1, r.stdout + r.stderr
    assert log.read_text().splitlines() == ["test", "test", f"backend {kc.resolve()}"]  # ee-ui never started
    assert "ee-backend: failed" in r.stdout and "ee-ui: not run (an earlier suite failed)" in r.stdout, r.stdout


def test_run_without_a_kiro_crew_checkout_runs_test_and_says_what_it_could_not(repo):
    work, fake, env, base = repo
    (fake / "packages.json").write_text("[]")
    log, kc = _suites(work, env)
    r = _run(work, env, "--run")
    assert r.returncode == 3, r.stdout + r.stderr
    assert log.read_text().splitlines() == ["test", "test"]
    assert "ee-backend: not run (needs --kirocrew <checkout>)" in r.stdout and "test: passed" in r.stdout, r.stdout


def test_without_run_nothing_runs(repo):
    work, fake, env, base = repo
    (fake / "packages.json").write_text("[]")
    log, kc = _suites(work, env)
    r = _run(work, env, "--kirocrew", str(kc))
    assert r.returncode == 0 and not log.exists(), r.stdout + r.stderr
    assert "ee-backend: all\n  EE_SKIP_INSTALL_TESTS=1 bash apps/issue-radar-ee/run-tests.sh <Kiro Crew checkout>" in r.stdout

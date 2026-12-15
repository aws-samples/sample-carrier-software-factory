"""The EE UI tests a merge request runs (#118): apps/issue-radar-ee/tools/ui_select.py, rules 1 to 5."""
from __future__ import annotations

import importlib.util
import os
import subprocess

import pytest

from harness import ROOT

_spec = importlib.util.spec_from_file_location("ui_select", os.path.join(ROOT, "apps", "issue-radar-ee", "tools",
                                                                         "ui_select.py"))
us = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(us)

EE = "apps/issue-radar-ee/"
UI = EE + "ui/"
RUN = os.path.join(ROOT, UI, "vitest-run.sh")


def sel(*paths, status="M", labels=""):
    return us.select([(status, p) for p in paths], labels)


@pytest.mark.parametrize("path", [
    UI + "port-tests.sh", UI + "vitest.ee.config.ts", UI + "tsconfig.ee.json", UI + "vite.ee.config.ts",
    UI + "package.json", EE + "CORE", EE + "UPSTREAM", EE + "core-patches/kc9.9.9/0001-x.patch",
    EE + "tools/ui_select.py", ".gitlab-ci.yml", UI + "issue-radar-ee/ee/forkEnglish.setup.ts",
    UI + "issue-radar-ee/ee/forkEnglish.json", UI + "issue-radar-ee/apiTypes.ts", UI + "issue-radar-ee/lib/types.ts",
    UI + "issue-radar-ee/ee/setupTypes.ts", UI + "issue-radar-ee/env.d.ts",
])
def test_rule1_what_every_test_runs_under_runs_all(path):
    mode, paths, why = sel(UI + "issue-radar-ee/ConnectPanel.tsx", path)
    assert (mode, paths) == ("all", []) and path in why[0]


def test_rule1_the_label_runs_all():
    assert sel(UI + "issue-radar-ee/ConnectPanel.tsx", labels="tier::2,tests::full")[0] == "all"
    assert sel(UI + "issue-radar-ee/ConnectPanel.tsx", labels="tests::fuller")[0] == "related"


@pytest.mark.parametrize("status", ["D", "R100"])
def test_rule2_a_deleted_or_renamed_staged_file_runs_all(status):
    assert sel(UI + "issue-radar-ee/ConnectPanel.tsx", status=status)[0] == "all"
    assert sel(UI + "tests-ee/Accounts.test.tsx", status=status)[0] == "all"


def test_rule3_staged_files_map_as_port_tests_copies_them():
    mode, paths, _ = sel(UI + "issue-radar-ee/views/settings/GeneralSettings.tsx", UI + "tests-ee/Accounts.test.tsx",
                         UI + "tests-ee/accountsFixtures.ts", EE + "tools/check-ui-keys.mjs",
                         EE + "tools/check-ui-keys.d.mts", UI + "issue-radar-ee/ConnectPanel.tsx",
                         UI + "issue-radar-ee/ConnectPanel.tsx", status="A")
    assert mode == "related"
    assert paths == ["src/apps/issue-radar-ee/views/settings/GeneralSettings.tsx", "src/test/eeown-Accounts.test.tsx",
                     "src/test/eeown-accountsFixtures.ts", "src/test/eeown-check-ui-keys.mjs",
                     "src/test/eeown-check-ui-keys.d.mts", "src/apps/issue-radar-ee/ConnectPanel.tsx"]


def test_rule4_unstaged_ui_files_run_nothing_and_unknown_ones_all():
    assert sel(UI + "shots/shots.py", UI + "tests-ee/README.md")[0] == "none"
    assert sel(UI + "new-config.json")[0] == "all"


def test_rule5_the_rest_runs_nothing():
    mode, paths, why = sel("docs/areas/x.md", EE + "tools/build-release.sh", EE + "src/kirocrew_ee/mod.py")
    assert (mode, paths) == ("none", []) and len(why) == 3


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_every_ui_file_of_the_repository_is_known():
    files = subprocess.run(["git", "-C", ROOT, "ls-files", "--", UI], capture_output=True, text=True,
                           check=True).stdout.split()
    assert files
    unknown = [f for f in files if sel(f)[2][0].endswith("not known to this selector")]
    assert unknown == []


def _repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    run = lambda *a: subprocess.run(["git", "-C", str(r), *a], check=True, capture_output=True, text=True).stdout
    run("init", "-q")
    run("config", "user.email", "t@t")
    run("config", "user.name", "t")
    f = r / UI / "issue-radar-ee" / "ConnectPanel.tsx"
    f.parent.mkdir(parents=True)
    f.write_text("export const a = 1\n")
    (r / UI / "issue-radar-ee" / "Old.tsx").write_text("export const o = 1\n")
    run("add", "-A")
    run("commit", "-qm", "base")
    base = run("rev-parse", "HEAD").strip()
    return r, run, base


def test_the_cli_writes_the_staged_paths_and_says_what_it_selected(tmp_path, capsys):
    r, run, base = _repo(tmp_path)
    (r / UI / "issue-radar-ee" / "ConnectPanel.tsx").write_text("export const a = 2\n")
    run("commit", "-qam", "change")
    out = tmp_path / "rel.txt"
    assert us.main(["select", "--repo", str(r), "--base", base, "--out", str(out)]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "SELECT 1"
    assert out.read_text() == "src/apps/issue-radar-ee/ConnectPanel.tsx\n"
    # A path git would quote comes as it is.
    odd = r / UI / "issue-radar-ee" / "Ä b.tsx"
    odd.write_text("export const b = 1\n")
    run("add", "-A")
    run("commit", "-qm", "odd")
    us.main(["select", "--repo", str(r), "--base", base, "--out", str(out)])
    assert capsys.readouterr().out.splitlines()[-1] == "SELECT 2"
    assert out.read_text() == "src/apps/issue-radar-ee/ConnectPanel.tsx\nsrc/apps/issue-radar-ee/Ä b.tsx\n"
    # A rename is both paths, and runs all.
    run("mv", f"{UI}issue-radar-ee/Old.tsx", f"{UI}issue-radar-ee/New.tsx")
    run("commit", "-qm", "rename")
    us.main(["select", "--repo", str(r), "--base", base, "--out", str(out)])
    assert capsys.readouterr().out.splitlines()[-1] == "SELECT all"


def test_a_selection_that_cannot_be_made_runs_all(tmp_path, capsys):
    r, _, _ = _repo(tmp_path)
    out = tmp_path / "rel.txt"
    us.main(["select", "--repo", str(r), "--base", "0" * 40, "--out", str(out)])
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == "SELECT all" and lines[0].startswith("cannot select")
    us.main(["select", "--repo", str(r), "--base", "", "--out", str(out)])
    assert capsys.readouterr().out.splitlines() == ["no merge request base", "SELECT all"]


def test_fs_tests_are_the_staged_tests_that_read_files(tmp_path):
    w = tmp_path / "website"
    files = {
        "src/test/ee-Reads.test.ts": "import { readFileSync } from 'node:fs'\n",
        "src/test/ee-Plain.test.tsx": "import x from '../x'\n",
        "src/test/eeown-Dir.test.tsx": "const d = __dirname\n",
        "src/test/eeown-Fixtures.ts": "import { readFileSync } from 'node:fs'\n",   # not a test
        "src/test/other.test.ts": "import fs from 'fs'\n",                          # not staged by port-tests
        "src/test/sub/ee-Deep.test.ts": "import fs from 'fs'\n",                    # not staged by port-tests
        "src/apps/issue-radar-ee/views/V.test.tsx": "const u = import.meta.url\n",
        "src/apps/issue-radar-ee/views/V.tsx": "import fs from 'fs'\n",              # not a test
        "src/apps/issue-radar-ee/Run.test.ts": "import { execSync } from 'node:child_process'\n",
        "src/test/ee-Promises.test.ts": "import { readFile } from 'fs/promises'\n",
        "src/test/ee-Extra.test.ts": "import fse from 'fs-extra'\n",
        "src/test/ee-Exists.test.ts": "const ok = existsSync(p)\n",
        "src/test/ee-Dyn.test.ts": "const fs = await import('fs')\n",
    }
    for p, text in files.items():
        (w / p).parent.mkdir(parents=True, exist_ok=True)
        (w / p).write_text(text)
    assert us.fs_tests(str(w)) == ["src/test/ee-Dyn.test.ts", "src/test/ee-Exists.test.ts", "src/test/ee-Extra.test.ts",
                                   "src/test/ee-Promises.test.ts", "src/test/ee-Reads.test.ts", "src/test/eeown-Dir.test.tsx",
                                   "src/apps/issue-radar-ee/Run.test.ts", "src/apps/issue-radar-ee/views/V.test.tsx"]


@pytest.fixture
def website(tmp_path):
    """A staged website/ with one test that reads files and one that does not, and an `npx`
    that records its arguments and exits with $NPX_RC."""
    w = tmp_path / "website"
    (w / "src" / "test").mkdir(parents=True)
    (w / "src" / "test" / "ee-Reads.test.ts").write_text("import { readFileSync } from 'node:fs'\n")
    (w / "src" / "test" / "eeown-Plain.test.tsx").write_text("import x from './x'\n")
    (w / "src" / "apps" / "issue-radar-ee").mkdir(parents=True)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "npx").write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$NPX_ARGS"; exit "${NPX_RC:-0}"\n')
    (bin_ / "npx").chmod(0o755)
    env = dict(os.environ, PATH=f"{bin_}{os.pathsep}{os.environ['PATH']}", NPX_ARGS=str(tmp_path / "args"))
    env.pop("EE_UI_SELECT", None)

    def run(select=None, rc=0):
        e = dict(env, NPX_RC=str(rc))
        if select is not None:
            e["EE_UI_SELECT"] = select
        (tmp_path / "args").unlink(missing_ok=True)
        p = subprocess.run(["bash", RUN], cwd=w, env=e, capture_output=True, text=True, timeout=60)
        args = (tmp_path / "args").read_text().splitlines() if (tmp_path / "args").exists() else None
        return p.returncode, args, p.stdout + p.stderr
    return tmp_path, run


def test_vitest_run_runs_every_test_unless_told_otherwise(website):
    _, run = website
    for select in (None, "all"):
        rc, args, _ = run(select)
        assert rc == 0 and args == ["vitest", "run", "-c", "vitest.ee.config.ts", "src/test/ee-Reads.test.ts",
                                    "src/test/ee-*.test.tsx", "src/test/eeown-Plain.test.tsx",
                                    "src/apps/issue-radar-ee"]
    assert run(rc=3)[0] == 3                                      # vitest's failure is the step's


def test_vitest_run_none_runs_no_vitest(website):
    _, run = website
    rc, args, out = run("none")
    assert (rc, args) == (0, None) and "changes nothing a UI test reads" in out


def test_vitest_run_related_gets_the_selection_and_the_tests_that_read_files(website):
    tmp, run = website
    sel_file = tmp / "rel.txt"
    sel_file.write_text("src/apps/issue-radar-ee/A b.tsx\nsrc/test/eeown-Plain.test.tsx\n")
    rc, args, out = run(str(sel_file), rc=1)
    assert rc == 1
    assert args == ["vitest", "related", "--run", "--passWithNoTests", "-c", "vitest.ee.config.ts",
                    "src/apps/issue-radar-ee/A b.tsx", "src/test/eeown-Plain.test.tsx", "src/test/ee-Reads.test.ts"]
    assert "and the 1 tests that read files" in out


def test_vitest_run_an_empty_selection_runs_all_and_an_unreadable_one_fails(website):
    tmp, run = website
    (tmp / "empty.txt").write_text("\n")
    rc, args, _ = run(str(tmp / "empty.txt"))
    assert rc == 0 and args[:2] == ["vitest", "run"]
    rc, args, out = run(str(tmp / "missing.txt"))
    assert (rc, args) == (2, None) and "cannot read the selection" in out

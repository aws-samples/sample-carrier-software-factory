"""Every package a CI job installs comes from factory/requirements-ci.txt, at an exact version
with its hashes (#622): here and in the templates written into a repository."""
import os
import re
import shlex
import subprocess

import pytest

from harness import ROOT

REQUIREMENTS = "factory/requirements-ci.txt"
# The CI files of this repository and of the templates; .gitlab/ holds scripts the jobs run too.
CI_FILES = ("templates/ci.gitlab.yml", "templates/github-workflow-factory.yml", ".gitlab-ci.yml")
CI_FOLDERS = (".gitlab", ".factory")
# pip options that take a value. -r and -e name a file or a folder, never a package off the index.
WITH_VALUE = {"-r", "--requirement", "-c", "--constraint", "-e", "--editable", "--python",
              "-i", "--index-url", "--extra-index-url", "-t", "--target", "--prefix", "--root"}


def ci_files():
    out = [f for f in CI_FILES]
    for folder in CI_FOLDERS:
        listed = subprocess.run(["git", "ls-files", "--", folder], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout.split()
        out += [f for f in listed if f.endswith((".yml", ".yaml", ".sh"))]
    return sorted(set(out))


def installs(text):
    """(line number, the words after `pip install`) for each pip install in *text*."""
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        start, line = i, lines[i]
        while line.rstrip().endswith("\\") and i + 1 < len(lines):
            i += 1
            line = line.rstrip()[:-1] + " " + lines[i].strip()
        i += 1
        for m in re.finditer(r"\bpip install\b(.*)", line):
            cmd = re.split(r";|&&|\|\||\||>|\bfi\b|\bthen\b", m.group(1))[0]
            out.append((start + 1, shlex.split(cmd.split("#")[0], posix=True)))
    return out


def named_packages(words):
    """The words that name a package: what pip would fetch from the index by name."""
    names, skip = [], False
    for w in words:
        if skip:
            skip = False
        elif w in WITH_VALUE:
            skip = True
        elif not w.startswith("-"):
            names.append(w)
    return names


def unhashed_lists(words):
    """The -r files of one install that pip reads without --require-hashes. Only a repository's
    own requirements-dev.txt may be: every other list is the hashed one, by path or variable."""
    files = [words[i + 1] for i, w in enumerate(words[:-1]) if w in ("-r", "--requirement")]
    files = [f for f in files if f != "requirements-dev.txt"]
    return [] if "--require-hashes" in words else files


@pytest.mark.parametrize("path", ci_files())
def test_no_ci_file_installs_a_package_by_name(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        found = installs(fh.read())
    bad = [(n, w) for n, w in found if named_packages(w)]
    assert not bad, f"{path}: pip install names a package, not {REQUIREMENTS}: {bad}"


@pytest.mark.parametrize("path", ci_files())
def test_the_requirements_file_is_installed_with_its_hashes(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        found = installs(fh.read())
    for n, words in found:
        assert not unhashed_lists(words), f"{path}:{n}: no --require-hashes: {words}"


def test_the_checker_finds_a_package_by_name():
    text = "    - pip install --quiet pyyaml\n    - python3 -m pip install -q \\\n      uv\n"
    assert [named_packages(w) for _, w in installs(text)] == [["pyyaml"], ["uv"]]
    hashed = "    - python3 -m pip install -q --require-hashes -r factory/requirements-ci.txt\n"
    assert [named_packages(w) for _, w in installs(hashed)] == [[]]


def test_the_checker_finds_a_list_installed_without_hashes():
    # A variable loses its quotes in the shell parse; it still counts as the hashed list.
    text = ('      - run: python3 -m pip install -q -r "$FACTORY_REQUIREMENTS"\n'
            '        python3 -m pip install -q -r "$R"\n'
            '        python3 -m pip install -q -r requirements-dev.txt\n'
            '        python3 -m pip install -q --require-hashes -r "$R"\n')
    assert [unhashed_lists(w) for _, w in installs(text)] == [["$FACTORY_REQUIREMENTS"], ["$R"], [], []]


def _github_requirements(tmp_path, head_has_file):
    """FACTORY_REQUIREMENTS's text after the GitHub unpack, on a head with or without the file."""
    import yaml
    from test_templates import fill, read

    def git(cwd, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=cwd, check=True, capture_output=True)

    def commit(root, files, msg):
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
        git(root, "add", "-A")
        git(root, "commit", "-qm", msg)

    origin = str(tmp_path / "origin")
    os.makedirs(origin)
    git(origin, "init", "-q", "-b", "main")
    commit(origin, {"factory/fcore.py": "x\n", "factory.yml": "x\n"}, "start")
    git(origin, "checkout", "-q", "-b", "crew/1")
    commit(origin, {"factory/tier.py": "x\n"}, "a pull request opened before the upgrade")
    git(origin, "checkout", "-q", "main")
    commit(origin, {"factory/requirements-ci.txt": "default\n"}, "the upgrade")
    if head_has_file:
        git(origin, "checkout", "-q", "crew/1")
        commit(origin, {"factory/requirements-ci.txt": "head\n"}, "the branch, updated")
    work = str(tmp_path / "work")
    git(str(tmp_path), "clone", "-q", "-b", "crew/1", origin, work)
    wf = yaml.safe_load(fill(read("templates/github-workflow-factory.yml")))
    script = wf["env"]["FACTORY_FROM_TARGET"].replace("${{ github.event.repository.default_branch }}", "main")
    env = {**os.environ, "GITHUB_ENV": str(tmp_path / "github.env"), "GITHUB_BASE_REF": "main"}
    subprocess.run(["bash", "-c", script], cwd=work, env=env, check=True, capture_output=True)
    with open(env["GITHUB_ENV"], encoding="utf-8") as fh:
        path = dict(line.split("=", 1) for line in fh.read().split())["FACTORY_REQUIREMENTS"]
    with open(path, encoding="utf-8") as fh:
        return fh.read().strip()


def test_a_github_pull_request_from_before_the_upgrade_takes_the_default_branch_s_list(tmp_path):
    # GitHub runs the new workflow on the pull request's older head, which has no list yet.
    assert _github_requirements(tmp_path / "old", head_has_file=False) == "default"
    # #666: a head with its own list does not choose the packages either: the review jobs hold
    # KIRO_API_KEY, so their packages come from the default branch, as their scripts do.
    assert _github_requirements(tmp_path / "new", head_has_file=True) == "default"


def _pre_622_upgrade(tmp_path, association, install_fails=False):
    """The GitHub unpack on a runner without PyYAML, for a pull request that upgrades an installed
    .kcfactory/ from before #622 (no requirements file on the default branch). Returns the
    finished process, the GITHUB_ENV it wrote and which list the job's environment installed."""
    import sys

    import yaml
    from test_templates import fill, read

    def git(cwd, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=cwd, check=True, capture_output=True)

    def commit(root, files, msg):
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
        git(root, "add", "-A")
        git(root, "commit", "-qm", msg)

    origin = str(tmp_path / "origin")
    os.makedirs(origin)
    git(origin, "init", "-q", "-b", "main")
    commit(origin, {".kcfactory/fcore.py": "default\n",
                    "factory.yml": "gate_paths:\n  - .kcfactory/**\n"}, "installed before #622")
    git(origin, "checkout", "-q", "-b", "crew/1")
    commit(origin, {".kcfactory/fcore.py": "pull request\n",
                    ".kcfactory/requirements-ci.txt": "head\n"}, "the upgrade")
    work = str(tmp_path / "work")
    git(str(tmp_path), "clone", "-q", "-b", "crew/1", origin, work)
    # A runner whose own python3 has no PyYAML; the job's environment is the test's interpreter,
    # and the stub records which list it was asked to install.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    shim = bin_dir / "python3"
    shim.write_text('#!/bin/sh\ncase "$*" in *"import yaml"*) exit 1 ;; esac\nexec "%s" "$@"\n' % sys.executable)
    shim.chmod(0o755)
    runner_temp = tmp_path / "runner"
    runner_temp.mkdir()
    venv_python = bin_dir / "venv-python3"   # a wrapper: a symlink would lose the venv
    venv_python.write_text('#!/bin/sh\nexec "%s" "$@"\n' % sys.executable)
    venv_python.chmod(0o755)
    install = ('set -eu; mkdir -p "$RUNNER_TEMP/factory-venv/bin"; '
               'cp "%s" "$RUNNER_TEMP/factory-venv/bin/python3"; '
               'cat "$FACTORY_REQUIREMENTS" >> "$RUNNER_TEMP/installed"' % venv_python)
    if install_fails:
        # pip fails (a network error), and a later line of the install still succeeds: run as a
        # condition, where `set -e` does not hold, the install's status would be that line's.
        install = 'false; echo "$RUNNER_TEMP/factory-venv/bin" >> "$RUNNER_TEMP/path"'
    wf = yaml.safe_load(fill(read("templates/github-workflow-factory.yml")))
    script = wf["env"]["FACTORY_FROM_TARGET"].replace("${{ github.event.repository.default_branch }}", "main")
    env = {**os.environ, "GITHUB_ENV": str(tmp_path / "github.env"), "GITHUB_BASE_REF": "main",
           "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "RUNNER_TEMP": str(runner_temp),
           "FACTORY_VENV_INSTALL": install, "FACTORY_AUTHOR_ASSOCIATION": association}
    proc = subprocess.run(["bash", "-c", script], cwd=work, env=env, capture_output=True, text=True)
    written = {}
    if os.path.exists(env["GITHUB_ENV"]):
        with open(env["GITHUB_ENV"], encoding="utf-8") as fh:
            written = dict(line.split("=", 1) for line in fh.read().split())
    installed = runner_temp / "installed"
    return proc, written, installed.read_text().strip() if installed.exists() else None


def test_an_upgrade_of_a_factory_from_before_622_keeps_the_default_branchs_scripts(tmp_path):
    """#666 review: with no list on the default branch and no PyYAML on the runner, the gate of
    an installed .kcfactory/ could not be read and the run fell to the bootstrap, so the review
    jobs would run the pull request's scripts. The owner's or a member's list is chosen before
    the gate is read; the scripts stay the default branch's."""
    proc, written, installed = _pre_622_upgrade(tmp_path / "member", "MEMBER")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert written["FACTORY_FOLDER"] == ".kcfactory"
    with open(os.path.join(written["FACTORY_DIR"], "factory", "fcore.py"), encoding="utf-8") as fh:
        assert fh.read() == "default\n"
    assert installed == "head"
    assert "bootstrap" not in proc.stdout
    # Anyone else: no list to read the gate with, so the run stops; it never runs their copy.
    proc, written, installed = _pre_622_upgrade(tmp_path / "other", "CONTRIBUTOR")
    assert proc.returncode != 0
    assert "its gate cannot be read" in proc.stdout
    assert installed is None and "FACTORY_DIR" not in written
    # A member's upgrade whose install fails: the gate cannot be read, so the run stops; it never
    # takes the failure for an ungated factory and runs the pull request's copy (#666, round 2).
    proc, written, installed = _pre_622_upgrade(tmp_path / "failed", "MEMBER", install_fails=True)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "its gate cannot be read" in proc.stdout
    assert "bootstrap" not in proc.stdout and "FACTORY_DIR" not in written


def test_every_requirement_is_pinned_with_hashes():
    with open(os.path.join(ROOT, REQUIREMENTS), encoding="utf-8") as fh:
        text = fh.read()
    entries = []
    for line in text.split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            entries[-1] += line   # a --hash line of the entry above
        else:
            entries.append(line)
    assert entries
    for entry in entries:
        head = entry.split("\\")[0].split(";")[0].strip()
        assert re.fullmatch(r"[A-Za-z0-9._-]+==[A-Za-z0-9.+!-]+", head), entry
        assert "--hash=sha256:" in entry, f"{head} has no hash"


def test_the_requirements_name_what_the_input_lists():
    with open(os.path.join(ROOT, "tools", "requirements-ci.in"), encoding="utf-8") as fh:
        wanted = {ln.strip().lower() for ln in fh if ln.strip() and not ln.startswith("#")}
    with open(os.path.join(ROOT, REQUIREMENTS), encoding="utf-8") as fh:
        pinned = {m.group(1).lower() for m in re.finditer(r"^([A-Za-z0-9._-]+)==", fh.read(), re.M)}
    assert wanted <= pinned, wanted - pinned

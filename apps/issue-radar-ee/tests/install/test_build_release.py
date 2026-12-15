"""`tools/build-release.sh`: the zip of one commit, with no node (#410) and a relative `--out` (#241).

The tests run the real script on a copy of it in a small EE repository that carries its built UI
and `core-patches/core-versions` (tools/build-ui.sh writes both, #409), with `uv` and `zip` stubbed
(no network, no build; the CI image has no zip, and the stub writes where the real one does:
relative to the folder it runs in). The PATH the script gets has every program of the test's own
PATH but `node`, `npm` and `npx`, so a build that still reached for node fails.

CI runs `build-release.sh /tmp/kc --ref "$PIN" --out dist/ee` from the job's folder: the first
argument (a Kiro Crew clone, once) is still accepted and not read, and the zip is written from
inside the stage folder, where a relative path names nothing.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

EE = Path(__file__).resolve().parents[2]
SCRIPT = EE / "tools" / "build-release.sh"
TOP = "issue-radar-ee-0.1.0+kc0.12.1"

# uv build: one wheel; uv pip install --target: the vendor files the shim check reads.
UV = """#!/bin/bash
case "$1 $2" in
  "build -q") out=""; while [ $# -gt 0 ]; do [ "$1" = --out-dir ] && out=$2; shift; done
              mkdir -p "$out"; echo wheel > "$out/kirocrew_ee-0.1.0+kc0.12.1-py3-none-any.whl" ;;
  "pip install") t=""; while [ $# -gt 0 ]; do [ "$1" = --target ] && t=$2; shift; done
                 d="$t/kirocrew_ee/issue_radar/backend"; mkdir -p "$d"
                 echo 'x = 1' > "$d/ee_tracker.py"; echo 'TRACKER = "ee-tracker"' > "$d/ee_shim.py" ;;
esac
exit 0
"""
# zip -qXy -D <zip> -@: the names on stdin into <zip>, a path taken from the folder it runs in.
ZIP = f"""#!{sys.executable}
import sys, zipfile
out = sys.argv[sys.argv.index("-D") + 1]
try:
    zf = zipfile.ZipFile(out, "w")
except OSError as e:
    print(f"zip I/O error: {{e.strerror}}", file=sys.stderr)
    print(f"zip error: Could not create output file ({{out}})", file=sys.stderr)
    sys.exit(15)
with zf:
    for name in sys.stdin.read().split():
        zf.write(name)
"""
NO_NODE = ("node", "npm", "npx")
# The built UI as build-ui.sh commits it, and the version tags of the CORE commit.
UI = {
    "index.mjs": "export default {}\n",
    "assets/index-3f2a.css": "body{}\n",
    "chunks/page-91bc.mjs": "export const p = 1\n",
}
CORE_VERSIONS = "0.12.1\n0.12.1-rc.4\n"
#: #736: the icons the app's app.json names, and the drawing they are made from.
ICONS = {
    "app/issue-radar-ee/assets/icon.png": "light\n", "app/issue-radar-ee/assets/icon-dark.png": "dark\n",
    "app/issue-radar-ee/assets/icon.master.svg": "<svg/>\n", "app/issue-radar-ee/ui/icons/nav-idle.svg": "<svg/>\n",
}


def _exe(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True,
                          env=env).stdout.strip()


def _ee(tmp_path: Path, *, ui: bool = True) -> Path:
    """An EE repository with what the script copies, this script, and (``ui``) its built UI."""
    ee = tmp_path / "ee"
    files = {
        "pyproject.toml": 'version = "0.1.0+kc0.12.1"\n', "CORE": f"{'a' * 40}\n",
        "app/issue-radar-ee/app.json": '{\n  "version": "0.1.0"\n}\n',
        "app/issue-radar-ee/backend/main.py": "print(1)\n",
        **ICONS,
        "tools/build-constraints.txt": "", "tools/release-requirements.txt": "",
        "ui/issue-radar-ee/ee/x.ts": "export {}\n", "ui/vite.ee.config.ts": "export default {}\n",
        "install.sh": "#!/bin/bash\n", "INSTALL.md": "# install\n", "carrier": "#!/bin/bash\n",
        "docs/examples/issue-radar-ee.yaml": "a: 1\n", "docs/examples/secrets.example.yaml": "b: 2\n",
        "bin/ee-shim": "#!/bin/bash\n", "bin/ee-config": "#!/bin/bash\n",
    }
    if ui:
        files.update({f"app/issue-radar-ee/ui/dist/{rel}": text for rel, text in UI.items()})
        files["core-patches/core-versions"] = CORE_VERSIONS
    for rel, text in files.items():
        (ee / rel).parent.mkdir(parents=True, exist_ok=True)
        (ee / rel).write_text(text)
    shutil.copy(SCRIPT, ee / "tools" / "build-release.sh")
    _git(tmp_path, "init", "-q", str(ee))
    _git(ee, "add", "-A")
    _git(ee, "commit", "-qm", "ee")
    return ee


def _path_without_node(tmp_path: Path) -> str:
    """The stubs, then every program of this PATH but node, npm and npx, as links in one folder."""
    stubs = tmp_path / "stubs"
    for name, text in (("uv", UV), ("zip", ZIP)):
        _exe(stubs / name, text)
    progs = tmp_path / "progs"
    progs.mkdir()
    for d in os.environ["PATH"].split(os.pathsep):
        if not os.path.isdir(d):
            continue
        for entry in os.scandir(d):
            if entry.name in NO_NODE or (progs / entry.name).exists():
                continue
            if os.path.isfile(entry.path) and os.access(entry.path, os.X_OK):
                (progs / entry.name).symlink_to(entry.path)
    path = f"{stubs}{os.pathsep}{progs}"
    assert [shutil.which(n, path=path) for n in NO_NODE] == [None, None, None]
    assert shutil.which("git", path=path) and shutil.which("bash", path=path)
    return path


def _build(ee: Path, cwd: Path, path: str, tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(ee / "tools" / "build-release.sh"), *args], cwd=cwd, capture_output=True,
                          text=True, timeout=120, env={**os.environ, "PATH": path, "TMPDIR": str(tmp_path)})


def test_the_zip_carries_the_committed_ui_and_core_versions_with_no_node(tmp_path):
    ee = _ee(tmp_path)
    r = _build(ee, ee, _path_without_node(tmp_path), tmp_path, "--ref", "HEAD", "--out", str(tmp_path / "out"))
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    with zipfile.ZipFile(tmp_path / "out" / f"{TOP}.zip") as zf:
        names = {n for n in zf.namelist() if not n.endswith("/")}
        app = f"{TOP}/app/issue-radar-ee"
        ui = {n[len(f"{app}/ui/dist/"):]: zf.read(n) for n in names if n.startswith(f"{app}/ui/dist/")}
        assert ui == {rel: text.encode() for rel, text in UI.items()}
        assert zf.read(f"{app}/core-patches/core-versions") == CORE_VERSIONS.encode()
        # #736: the icons go with the app, where its app.json names them.
        for rel, text in ICONS.items():
            assert zf.read(f"{TOP}/{rel}") == text.encode(), rel
        # The manifest names the committed files, as it names every other file of the app.
        manifest = zf.read(f"{app}/MANIFEST.sha256").decode()
    assert "ui/dist/chunks/page-91bc.mjs" in manifest and "core-patches/core-versions" in manifest


def test_a_relative_out_gets_the_zip_where_the_caller_named_it(tmp_path):
    ee = _ee(tmp_path)
    job = tmp_path / "job"   # CI's job folder: the script is started from here
    job.mkdir()
    # As CI's ee-bundle calls it: a Kiro Crew clone first (here a folder that does not exist,
    # since it is not read) and a website.
    r = _build(ee, job, _path_without_node(tmp_path), tmp_path, str(tmp_path / "no-kc"), "--ref", "HEAD",
               "--out", "dist/ee", "--website", str(tmp_path / "no-website"))
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    out = job / "dist" / "ee"
    z = out / f"{TOP}.zip"
    assert z.is_file(), sorted(p.name for p in out.iterdir()) if out.exists() else "no dist/ee"
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
    assert f"{TOP}/install.sh" in names
    assert f"{TOP}/carrier" in names   # #282
    assert f"{TOP}/app/issue-radar-ee/MANIFEST.sha256" in names
    assert (out / "SHA256SUMS").read_text().count("\n") == 2


def test_a_commit_without_its_built_ui_is_refused_with_the_command_that_builds_it(tmp_path):
    ee = _ee(tmp_path, ui=False)
    r = _build(ee, ee, _path_without_node(tmp_path), tmp_path, "--out", str(tmp_path / "out"))
    assert r.returncode == 1, r.stdout[-2000:] + r.stderr[-2000:]
    assert "no core-patches/core-versions" in r.stderr
    assert "bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>, then commit" in r.stderr
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").glob("*.zip"))

"""`install.sh app | all | uninstall | check` against a fake stock install.

Run: uv run --no-project --with pytest pytest tests/install

Builds on the fake install of test_core_patch.py and replaces its `kirocrew`
stub with one that keeps apps and `agent.apps_trusted` in $HOME/state.json and
copies an installed app to $HOME/.kiro/crew/apps/<name>, like the stock CLI. Like
the stock core, its `app install` refuses a name that is already trusted. Every
call is appended to $HOME/calls.log. Nothing outside tmp_path is touched.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

from test_core_patch import Install, pytestmark  # noqa: F401 - same skip rule

APP = "issue-radar-ee"


def py_launcher(body: str) -> str:
    """A Python stand-in for bin/kirocrew, run by the `python` beside it.

    Its first line stays short. Linux before 5.1 reads only 127 bytes of it, and
    the CI runner's kernel is 4.14: a `#!<deep tmp path>/bin/python` line is cut
    there and the file runs as a shell script (#29). So `sh` starts it, and the
    second line is both an `exec` for `sh` and a string for Python."""
    return "#!/bin/sh\n''''exec \"$(dirname \"$(readlink -f \"$0\")\")/python\" \"$0\" \"$@\" #'''\n" + body

STUB = r'''
import json, os, shutil, sys
from pathlib import Path

home = Path(os.environ["HOME"])
state_file = home / "state.json"
state = json.loads(state_file.read_text()) if state_file.exists() else {"apps": {}, "trusted": ["other-app"]}
apps_dir = home / ".kiro" / "crew" / "apps"
args = sys.argv[1:]
with open(home / "calls.log", "a") as f:
    f.write(" ".join(args) + "\n")

def save():
    state_file.write_text(json.dumps(state))

if args[:1] == ["status"]:
    out, rc = home / "gateway-status-out", home / "gateway-status-rc"
    print(out.read_text() if out.exists() else "Kiro Crew gateway is not running.")
    sys.exit(int(rc.read_text()) if rc.exists() else 1)
if args[:2] == ["config", "get"]:
    print(json.dumps(state["trusted"]))
elif args[:2] == ["config", "set"]:
    # trust-locked: the value lives in config.local.json, so a set changes nothing.
    if not (home / "trust-locked").exists():
        state["trusted"] = json.loads(args[3]); save()
elif args[:2] == ["app", "list"]:
    if not state["apps"]:
        print("No apps installed.")
    else:
        # Kiro Crew 0.12.1 prints a DISPLAY NAME column last, with spaces in it (#263); a file
        # app-list-plain in HOME gives the older list without it.
        plain = (home / "app-list-plain").exists()
        print("NAME VERSION STATUS" if plain else "NAME                      VERSION    STATUS     DISPLAY NAME")
        for n, a in state["apps"].items():
            status = "enabled" if a["enabled"] else "disabled"
            print(n, "0.1.0", status) if plain else print(f"{n:<25} 0.1.0      {status:<10} {n.replace('-', ' ').title()}")
elif args[:2] == ["app", "install"]:
    src = Path(args[2]); name = json.loads((src / "app.json").read_text())["name"]
    if name in state["trusted"]:
        print("execution trust predates repository binding", file=sys.stderr); sys.exit(1)
    dest = apps_dir / name
    data = dest / "data"
    keep = data.exists()
    if keep:
        shutil.move(str(data), str(home / "data-keep"))
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__"))
    if keep:
        shutil.move(str(home / "data-keep"), str(data))
    data.mkdir(exist_ok=True)
    state["apps"][name] = {"enabled": False}; save()
    print("skipping executable resource registration: not trusted")
elif args[:2] == ["app", "uninstall"]:
    purge = "--purge-data" in args; name = args[-1]
    dest = apps_dir / name
    for p in list(dest.iterdir()):
        if p.name == "data" and not purge:
            continue
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    if purge:
        dest.rmdir()
    state["apps"].pop(name); save()
elif args[:2] in (["app", "enable"], ["app", "disable"]):
    state["apps"][args[2]]["enabled"] = args[1] == "enable"; save()
'''


class AppInstall(Install):
    def __init__(self, root: Path, version: str = "0.12.0") -> None:
        super().__init__(root, version)
        stub = self.venv / "bin" / "kirocrew"
        stub.unlink()
        stub.write_text(py_launcher(STUB))
        stub.chmod(0o755)
        self.app_src = self.bundle / "app" / APP
        (self.app_src / "vendor" / "kirocrew_ee").mkdir(parents=True)
        (self.app_src / "bin").mkdir()
        (self.app_src / "app.json").write_text(json.dumps({"name": APP, "version": "0.1.0"}))
        (self.app_src / "vendor" / "kirocrew_ee" / "__init__.py").write_text("")
        (self.app_src / "bin" / "ee-shim").write_text("#!/usr/bin/env python3\n")
        self.write_manifest()

    def write_manifest(self) -> None:
        lines = []
        for p in sorted(self.app_src.rglob("*")):
            if p.is_file() and p.name != "MANIFEST.sha256":
                lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(self.app_src)}\n")
        (self.app_src / "MANIFEST.sha256").write_text("".join(lines))

    @property
    def installed(self) -> Path:
        return self.home / ".kiro" / "crew" / "apps" / APP

    def state(self) -> dict:
        return json.loads((self.home / "state.json").read_text())

    def calls(self) -> list[str]:
        log = self.home / "calls.log"
        return [c for c in log.read_text().splitlines() if c != "status"] if log.exists() else []

    def sh(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {"HOME": str(self.home), "PATH": self.path, "USER": os.environ.get("USER", "")}
        return subprocess.run(
            ["bash", str(self.bundle / "install.sh"), *args], capture_output=True, text=True, env=env, timeout=60
        )


def test_all_patches_installs_then_trusts_then_enables(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert inst.contents() == inst.patched()
    assert (inst.installed / "vendor" / "kirocrew_ee" / "__init__.py").is_file()
    st = inst.state()
    assert st["trusted"] == ["other-app", APP]  # the other trusted app stays
    assert st["apps"][APP]["enabled"] is True
    calls = inst.calls()
    install = calls.index(f"app install {inst.app_src}")
    trust = calls.index(f'config set agent.apps_trusted ["other-app", "{APP}"]')
    assert install < trust < calls.index(f"app enable {APP}")


def test_app_again_with_the_same_files_does_not_reinstall(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    assert inst.sh("app").returncode == 0
    (inst.home / "calls.log").unlink()
    r = inst.sh("app")
    assert r.returncode == 0, r.stderr
    assert "same files as this bundle" in r.stdout
    assert not [c for c in inst.calls() if c.startswith(("app install", "app uninstall"))]


def test_upgrade_reinstalls_keeps_data_and_untrusts_before_the_install(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    assert inst.sh("app").returncode == 0
    (inst.installed / "data" / "roles.json").write_text("{}")
    (inst.app_src / "vendor" / "kirocrew_ee" / "__init__.py").write_text("VERSION = 2\n")
    inst.write_manifest()
    (inst.home / "calls.log").unlink()
    r = inst.sh("app")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "reinstalling" in r.stdout
    assert (inst.installed / "vendor" / "kirocrew_ee" / "__init__.py").read_text() == "VERSION = 2\n"
    assert (inst.installed / "data" / "roles.json").read_text() == "{}"
    calls = inst.calls()
    untrust = calls.index('config set agent.apps_trusted ["other-app"]')
    assert untrust < calls.index(f"app uninstall {APP}") < calls.index(f"app install {inst.app_src}")
    assert inst.state()["trusted"] == ["other-app", APP]


def test_an_upgrade_that_declares_worker_auto_approve_is_a_fresh_install(tmp_path: Path) -> None:
    """#455: v0.13 holds back a grant an UPDATE adds until the owner approves it, while an
    install is the consent moment for everything the manifest declares. The release adds
    ``permissions.workerAutoApprove`` (the crews' unattended grant), so the upgrade must be
    an uninstall and an install, before the trust and the enable, never an in-place update."""
    inst = AppInstall(tmp_path)
    assert inst.sh("app").returncode == 0
    manifest = {"name": APP, "version": "0.1.0", "permissions": {"workerAutoApprove": True}}
    (inst.app_src / "app.json").write_text(json.dumps(manifest))
    inst.write_manifest()
    (inst.home / "calls.log").unlink()
    r = inst.sh("app")
    assert r.returncode == 0, r.stdout + r.stderr
    calls = inst.calls()
    assert not [c for c in calls if c.startswith("app update")]
    order = [calls.index(f"app uninstall {APP}"), calls.index(f"app install {inst.app_src}"),
             calls.index(f'config set agent.apps_trusted ["other-app", "{APP}"]'), calls.index(f"app enable {APP}")]
    assert order == sorted(order)
    assert json.loads((inst.installed / "app.json").read_text())["permissions"] == {"workerAutoApprove": True}


def test_app_refuses_a_kirocrew_ee_pip_installed_in_the_core_venv(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    dist = inst.site / "kirocrew_ee-0.0.9.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: kirocrew-ee\nVersion: 0.0.9\n")
    r = inst.sh("app")
    assert r.returncode == 1
    assert "pip uninstall -y kirocrew-ee" in r.stderr
    assert not inst.calls()


def test_app_refuses_while_the_gateway_runs(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    inst.gateway_status(0, "Kiro Crew gateway is running (pid 1).")
    r = inst.sh("app")
    assert r.returncode == 1
    assert "gateway is running" in r.stderr
    assert not inst.calls()


def test_all_needs_no_ps_and_still_refuses_a_running_process_of_the_venv(tmp_path: Path) -> None:
    """#181: an agent's shell on macOS may not run /bin/ps (setuid root). With a `ps` first on
    PATH that cannot run, `all` still ends, and a process of the venv is still found."""
    inst = AppInstall(tmp_path)
    bindir = tmp_path / "no-ps"
    bindir.mkdir()
    (bindir / "ps").write_text("#!/bin/sh\necho 'ps: Operation not permitted' >&2\nexit 126\n")
    (bindir / "ps").chmod(0o755)
    inst.path = f"{bindir}:{inst.path}"

    # A script of the venv run by sh: its path stays on the command line on every system (a
    # framework Python on macOS starts again under its own path).
    worker = inst.venv / "bin" / "ee-worker"
    worker.write_text("read -r _\n")
    proc = subprocess.Popen(["/bin/sh", str(worker)], stdin=subprocess.PIPE)
    try:
        refused = inst.sh("all", "--no-wait")
        assert refused.returncode == 1
        assert "processes of this install" in refused.stderr and f"{proc.pid} " in refused.stderr
        assert "Operation not permitted" not in refused.stderr
        assert inst.contents() == inst.stock() and not inst.calls()
    finally:
        proc.stdin.close()
        proc.wait(timeout=30)

    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert inst.contents() == inst.patched() and inst.state()["apps"][APP]["enabled"] is True


def test_install_sh_calls_no_ps() -> None:
    """#181: the check of "Done when", on code lines only (a comment may name `ps`)."""
    import re

    text = (Path(__file__).resolve().parents[2] / "install.sh").read_text()
    calls = [line for line in text.splitlines()
             if not line.lstrip().startswith("#") and re.search(r"(^|[^a-z_])ps ", line)]
    assert calls == []


def test_app_refuses_outside_a_release_bundle(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    (inst.app_src / "vendor" / "kirocrew_ee" / "__init__.py").unlink()
    (inst.app_src / "vendor" / "kirocrew_ee").rmdir()
    r = inst.sh("app")
    assert r.returncode == 1
    assert "release zip" in r.stderr


def test_uninstall_never_acts_on_the_callers_own_gateway(tmp_path: Path) -> None:
    """Operation D (#69): uninstall takes a factory home (test_factory.py) and
    refuses to run without one, or on the default data home."""
    inst = AppInstall(tmp_path)
    assert inst.sh("all", "--no-wait").returncode == 0
    before = inst.state()
    for args in (("uninstall",), ("uninstall", "--purge"),
                 ("uninstall", "--home", str(inst.home / ".kiro" / "crew"), "--purge", "--yes")):
        r = inst.sh(*args)
        assert r.returncode == 1 and "nothing was changed" in r.stderr, (args, r.stderr)
    assert inst.state() == before and inst.installed.is_dir()


def test_check_reports_without_changing_anything(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    assert inst.sh("all", "--no-wait").returncode == 0
    (inst.home / "calls.log").unlink()
    r = inst.sh("check")
    assert r.returncode == 1, r.stderr  # nothing to check against: the gateway is not running
    assert "core patch: applied" in r.stdout
    assert "same files as this bundle: yes" in r.stdout
    assert "trusted: yes" in r.stdout
    assert "gateway: not running" in r.stdout
    assert not [c for c in inst.calls() if c.startswith(("app install", "app uninstall", "config set", "app enable"))]


def test_check_keeps_the_developer_detail_for_the_flag(tmp_path: Path) -> None:
    """#688, review of !735: `install.sh check` says the core patch in a sentence and lists the
    app (`kirocrew app list`) only with `--details`."""
    inst = AppInstall(tmp_path)
    assert inst.sh("all", "--no-wait").returncode == 0
    (inst.home / "calls.log").unlink()
    plain = inst.sh("check")
    assert plain.stdout.splitlines()[[l.startswith("core patch:") for l in plain.stdout.splitlines()].index(True)] \
        .startswith("core patch: applied; ")
    lists = inst.calls().count("app list")   # app_installed reads it once either way
    (inst.home / "calls.log").unlink()
    detailed = inst.sh("check", "--details")
    assert inst.calls().count("app list") == lists + 1, inst.calls()   # and the app's row, for the person
    assert detailed.returncode == plain.returncode


def test_patches_inside_the_app_folder_as_in_the_release_zip(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    (inst.bundle / "core-patches").rename(inst.app_src / "core-patches")
    inst.write_manifest()
    r = inst.sh("all", "--no-wait")
    assert r.returncode == 0, r.stdout + r.stderr
    assert inst.contents() == inst.patched()
    assert "status: applied" in inst.sh("core-patch", "status").stdout


def test_a_file_the_bundle_does_not_list_makes_the_app_reinstall(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    assert inst.sh("app").returncode == 0
    planted = inst.installed / "vendor" / "planted.py"
    planted.write_text("print('x')\n")
    (inst.installed / "installed.json").write_text("{}")  # the core's own record is fine
    r = inst.sh("app")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "reinstalling" in r.stdout
    assert not planted.exists()


def test_app_refuses_to_report_trust_that_did_not_change(tmp_path: Path) -> None:
    inst = AppInstall(tmp_path)
    (inst.home / "trust-locked").write_text("")
    r = inst.sh("app")
    assert r.returncode == 1
    assert "config.local.json" in r.stderr
    assert "app: installed, trusted" not in r.stdout


def test_vendor_is_appended_to_sys_path_once(tmp_path: Path) -> None:
    import importlib.util
    import sys

    repo = Path(__file__).resolve().parents[2]
    backend = tmp_path / "app" / "backend"
    backend.mkdir(parents=True)
    (tmp_path / "app" / "vendor").mkdir()
    (backend / "_vendor.py").write_text((repo / "app" / "issue-radar-ee" / "backend" / "_vendor.py").read_text())
    vendor = str(tmp_path / "app" / "vendor")
    before = list(sys.path)
    try:
        for _ in range(2):
            spec = importlib.util.spec_from_file_location("ee_vendor_probe", backend / "_vendor.py")
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
        assert sys.path[: len(before)] == before  # nothing the core has is shadowed
        assert sys.path.count(vendor) == 1 and sys.path[-1] == vendor
    finally:
        sys.path[:] = before

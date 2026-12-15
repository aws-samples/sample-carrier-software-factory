"""`carrier` (#282): the factory gateways of this machine, with no unpacked bundle.

`install.sh factory` keeps the EE folder of the release it installed in `<home>/carrier/ee` and
puts `carrier` in `~/.local/bin`; carrier lists the factories of `~/.issue-radar-ee/factories` and
runs the kept `install.sh` for open, restart, stop, start and check of one of them, by its name.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from test_factory import (Factory, _free_port, _health, _newer_bundle, _on_terminal, _ops, _plan, _upgrade,  # noqa: F401
                          factory)

FAKE_EE_CONFIG = r'''#!/bin/bash
# A fake ee-config: `gateway` prints the switches, `export` a config with one binding.
case "$1" in
  gateway) printf 'merges: 1 repositories\nrunning\n' ;;
  export) printf 'version: 1\nforges:\n  stand:\n    url: https://gl.example\nbindings:\n- id: calc\n  forge: stand\n  project: team/calc\n  tracker:\n    kind: redmine\n    project: shop\n' ;;
  *) exit 1 ;;
esac
'''


def _install(fy: Factory, home: Path, port: int) -> subprocess.CompletedProcess[str]:
    r = fy.factory("--home", str(home), "--port", str(port))
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _bin(fy: Factory) -> Path:
    return fy.home / ".local" / "bin" / "carrier"


def _carrier(fy: Factory, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    full = {"HOME": str(fy.home), "PATH": fy.path, "USER": os.environ.get("USER", ""), **(env or {})}
    return subprocess.run(["bash", str(_bin(fy)), *args], capture_output=True, text=True, env=full, timeout=120,
                          stdin=subprocess.DEVNULL)


def _without_bundle(fy: Factory) -> None:
    """The person deleted the unpacked bundle and the installer package."""
    shutil.rmtree(fy.bundle)
    shutil.rmtree(fy.package)


def test_the_install_keeps_its_release_and_puts_carrier_on_the_path(factory: Factory) -> None:
    """#282: `install.sh factory` keeps the EE folder it ran from in <home>/carrier/ee, writes
    ~/.local/bin/carrier and ends with the factory's name, its address and how to open it."""
    r = _install(factory, factory.fy, factory.fy_port)
    kept = factory.fy / "carrier" / "ee"
    assert (kept / "install.sh").read_bytes() == (factory.bundle / "install.sh").read_bytes()
    assert (kept / "app" / "issue-radar-ee" / "MANIFEST.sha256").is_file()
    assert os.access(_bin(factory), os.X_OK)
    assert _bin(factory).read_bytes() == (factory.bundle / "carrier").read_bytes()
    name = factory.fy.name
    assert f"Name:      {name}" in r.stdout, r.stdout
    assert f"Address:   http://127.0.0.1:{factory.fy_port}/ (this machine only)" in r.stdout, r.stdout
    assert f"To open it: carrier open {name}" in r.stdout, r.stdout
    assert "bash install.sh factory signin" not in r.stdout, r.stdout


def test_carrier_lists_the_factories_with_their_state(factory: Factory) -> None:
    """#282: `carrier` with no argument lists each factory: name, port, release, whether it runs,
    its home; for one that runs also how many repositories it merges (#568) and its repositories, read from the
    gateway (ee-config), and the command that opens it."""
    second, second_port = factory.home / "factory-two", _free_port()
    _install(factory, factory.fy, factory.fy_port)
    _install(factory, second, second_port)
    assert factory.factory("stop", "--home", str(second)).returncode == 0
    eec = factory.root / "fake-ee-config"
    eec.write_text(FAKE_EE_CONFIG)
    eec.chmod(0o755)
    _without_bundle(factory)
    r = _carrier(factory, env={"IR_EE_CONFIG": str(eec)})
    assert r.returncode == 0, r.stdout + r.stderr
    fy = os.path.realpath(factory.fy)
    assert f"{factory.fy.name}: runs, port {factory.fy_port}, release commit 0123456789ab" in r.stdout, r.stdout
    assert f"  home: {fy}" in r.stdout
    assert "  merges: 1 repositories" in r.stdout, r.stdout
    assert "  repositories: team/calc\n" in r.stdout, r.stdout   # not the tracker's project "shop"
    assert f"  open it: carrier open {factory.fy.name}" in r.stdout
    assert f"factory-two: not running, port {second_port}, release commit 0123456789ab" in r.stdout, r.stdout
    assert "  start it: carrier start factory-two" in r.stdout


def test_carrier_on_a_machine_with_no_factory(factory: Factory) -> None:
    """#282: no factory: the list says so and exits 0; a command for one exits 1 and says so."""
    shutil.copy(factory.bundle / "carrier", factory.root / "carrier")
    _bin(factory).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(factory.root / "carrier", _bin(factory))
    r = _carrier(factory)
    assert r.returncode == 0 and "no factory gateway on this machine" in r.stdout, r.stdout + r.stderr
    r = _carrier(factory, "restart")
    assert r.returncode == 1 and "no factory gateway on this machine" in r.stderr, r.stdout + r.stderr


def test_carrier_refuses_a_name_that_is_not_there_and_asks_for_one_of_several(factory: Factory) -> None:
    """#282: a name no factory has exits 1 with the names there are; with two factories and no
    name, carrier asks for one (exit 2); an unknown command is a usage error."""
    second = factory.home / "factory-two"
    _install(factory, factory.fy, factory.fy_port)
    _install(factory, second, _free_port())
    r = _carrier(factory, "restart", "nope")
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"no factory named nope on this machine; the factories: {factory.fy.name}, factory-two" in r.stderr
    r = _carrier(factory, "stop")
    assert r.returncode == 2 and "name one:" in r.stderr, r.stdout + r.stderr
    assert _health(factory.fy_port)
    r = _carrier(factory, "bogus")
    assert r.returncode == 2 and "carrier open [NAME]" in r.stdout, r.stdout + r.stderr


def test_carrier_restarts_stops_and_starts_one_and_leaves_the_other(factory: Factory) -> None:
    """#282: restart, stop and start act on the factory named, from the home's own copy of its
    release, with the bundle deleted; the other factory keeps running. No command names a port."""
    second, second_port = factory.home / "factory-two", _free_port()
    _install(factory, factory.fy, factory.fy_port)
    _install(factory, second, second_port)
    _without_bundle(factory)
    r = _carrier(factory, "restart", "factory-two")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _health(second_port) and _health(factory.fy_port)
    r = _carrier(factory, "stop", "factory-two")
    assert r.returncode == 0 and "factory gateway stopped" in r.stdout, r.stdout + r.stderr
    assert not _health(second_port) and _health(factory.fy_port)
    r = _carrier(factory, "start", "factory-two")
    assert r.returncode == 0, r.stdout + r.stderr   # #358's start: as installed, then it answers
    assert _health(second_port) and _health(factory.fy_port)
    r = _carrier(factory, "start", str(second))   # the home itself names it too
    assert r.returncode == 0 and "already runs" in r.stdout, r.stdout + r.stderr


def test_carrier_check_checks_that_factory(factory: Factory) -> None:
    """#282: `carrier check <name>` is install.sh check of that home, also when the shell names
    another gateway in KIROCREW_HOME and KIROCREW_PORT."""
    _install(factory, factory.fy, factory.fy_port)
    _without_bundle(factory)
    r = _carrier(factory, "check", env={"KIROCREW_HOME": str(factory.home / ".kiro" / "crew"),
                                        "KIROCREW_PORT": str(_free_port())})
    assert "approval cards: off" in r.stdout, r.stdout + r.stderr
    assert "setup check:" in r.stdout and "gateway: not running" not in r.stdout, r.stdout + r.stderr


def test_carrier_open_signs_in_with_a_browser_and_never_prints_the_link_without_a_terminal(factory: Factory) -> None:
    """#282: with a browser `carrier open` opens the sign-in page. #683 (the owner's decision B):
    with none it can open (over SSH, or no DISPLAY) and no terminal, as an agent runs it, no token
    is printed or written anywhere. It prints the plain address of Issue Radar EE first, then the
    line that sends the person to their own terminal for the one-time link, then the tunnel."""
    _install(factory, factory.fy, factory.fy_port)
    _without_bundle(factory)
    log = factory.home / ("open.log" if factory.system == "Darwin" else "xdg-open.log")
    r = _carrier(factory, "open", env={"DISPLAY": ":0"})
    assert r.returncode == 0, r.stdout + r.stderr
    # #637: the browser gets a page that redirects to the link, never the link on its command line.
    assert "token=" not in log.read_text() and log.read_text().strip().endswith("/signin.html")
    assert f"http://127.0.0.1:{factory.fy_port}/apps/issue-radar-ee?token=" in log.with_suffix(".files").read_text()
    assert "token=" not in r.stdout + r.stderr
    tmp = factory.fy / "tmp"
    # On Linux a shell with no DISPLAY has no browser it can open either; on macOS it has.
    no_display = [] if factory.system == "Darwin" else [({"DISPLAY": "", "WAYLAND_DISPLAY": ""}, "@")]
    for env, host in [({"SSH_CONNECTION": "10.0.0.9 50000 10.0.0.5 22"}, "@10.0.0.5"), *no_display]:
        before = sorted(p.name for p in tmp.iterdir()) if tmp.exists() else []
        r = _carrier(factory, "open", env=env)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "token=" not in r.stdout + r.stderr and "tok-" not in r.stdout + r.stderr, r.stdout
        lines = r.stdout.splitlines()
        at_page = lines.index(f"  http://127.0.0.1:{factory.fy_port}/apps/issue-radar-ee")
        at_terminal = next(i for i, ln in enumerate(lines)
                           if f"run 'carrier open {factory.fy.name}' in your own terminal" in ln)
        at_tunnel = next(i for i, ln in enumerate(lines)
                         if f"ssh -N -L {factory.fy_port}:127.0.0.1:{factory.fy_port} " in ln)
        assert at_page < at_terminal < at_tunnel and host in lines[at_tunnel], r.stdout
        # Nothing with the link is left under the home's tmp.
        after = sorted(p.name for p in tmp.iterdir()) if tmp.exists() else []
        assert after == before, after


def test_carrier_open_with_no_terminal_names_a_stopped_gateway_and_a_shared_folder_name(factory: Factory) -> None:
    """Review of b2042521: with no terminal, a stopped gateway is named with the command that
    starts it, exit 1, no address; and when two factories share a folder name, the line that
    sends the person to their terminal names the home, as `carrier list` does."""
    other = factory.home / "elsewhere" / factory.fy.name
    other.parent.mkdir()
    _install(factory, factory.fy, factory.fy_port)
    _install(factory, other, _free_port())
    _without_bundle(factory)
    env = {"SSH_CONNECTION": "10.0.0.9 50000 10.0.0.5 22"}
    r = _carrier(factory, "open", str(factory.fy), env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"run 'carrier open {os.path.realpath(factory.fy)}' in your own terminal" in r.stdout, r.stdout
    assert _carrier(factory, "stop", str(factory.fy)).returncode == 0
    r = _carrier(factory, "open", str(factory.fy), env=env)
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"start it with 'carrier start {os.path.realpath(factory.fy)}'" in r.stderr, r.stderr
    assert "/apps/issue-radar-ee" not in r.stdout and "token=" not in r.stdout + r.stderr


def test_carrier_open_on_a_terminal_prints_the_one_time_link_first(factory: Factory) -> None:
    """#683: on a terminal with no browser it can open, the one-time link of Issue Radar EE comes
    first and the tunnel line after it."""
    if factory.system == "Darwin":
        pytest.skip("macOS always has a browser carrier can open")
    _install(factory, factory.fy, factory.fy_port)
    _without_bundle(factory)
    rc, out = _on_terminal(factory, "open", answer="", argv=["bash", str(_bin(factory))])
    assert rc == 0, out
    link = out.index(f"http://127.0.0.1:{factory.fy_port}/apps/issue-radar-ee?token=tok-{factory.fy_port}")
    assert link < out.index(f"ssh -N -L {factory.fy_port}:127.0.0.1:{factory.fy_port} "), out


def test_a_home_made_before_carrier_is_named_with_what_to_do(factory: Factory) -> None:
    """#282: a factory installed by a release without carrier keeps no copy: carrier says to run
    carrier install once for that home (#404: never a path into an unpacked zip)."""
    _install(factory, factory.fy, factory.fy_port)
    shutil.rmtree(factory.fy / "carrier")
    r = _carrier(factory, "restart")
    assert r.returncode == 1 and "keeps no copy of its release" in r.stderr, r.stdout + r.stderr
    assert f"carrier install --home {os.path.realpath(factory.fy)}" in r.stderr
    assert "unpacked" not in r.stderr


def test_purge_of_the_last_factory_removes_carrier(factory: Factory) -> None:
    """#282: `uninstall --purge` of one of two factories keeps carrier; of the last one, its plan
    names ~/.local/bin/carrier and the purge removes it."""
    second = factory.home / "factory-two"
    _install(factory, factory.fy, factory.fy_port)
    _install(factory, second, _free_port())
    r = factory.uninstall("--home", str(second), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _bin(factory).is_file()
    plan = factory.uninstall("--home", str(factory.fy), "--purge", "--plan")
    assert "delete: ~/.local/bin/carrier (no other factory on this machine)" in plan.stdout, plan.stdout
    r = factory.uninstall("--home", str(factory.fy), "--purge", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not _bin(factory).exists()


def test_another_program_named_carrier_is_left_alone(factory: Factory) -> None:
    """#282: a ~/.local/bin/carrier that is not this command is neither replaced nor removed."""
    _bin(factory).parent.mkdir(parents=True, exist_ok=True)
    _bin(factory).write_text("#!/bin/sh\necho mine\n")
    r = _install(factory, factory.fy, factory.fy_port)
    assert "is another program; left as it is" in r.stdout, r.stdout
    kept = os.path.realpath(factory.fy) + "/carrier/ee/carrier"
    assert f"To open it: {kept} open {factory.fy.name}" in r.stdout, r.stdout   # never the other program
    assert _bin(factory).read_text() == "#!/bin/sh\necho mine\n"
    assert factory.uninstall("--home", str(factory.fy), "--purge", "--yes").returncode == 0
    assert _bin(factory).read_text() == "#!/bin/sh\necho mine\n"


def test_the_carrier_uv_installed_is_left_alone_and_named(factory: Factory) -> None:
    """#396: a ~/.local/bin/carrier that uv installed (a link to carrier-cli in uv's tool folder)
    is neither replaced nor removed, and the closing lines name `carrier`, not the home's copy."""
    tool = factory.home / ".local" / "share" / "uv" / "tools" / "carrier-cli" / "bin" / "carrier"
    tool.parent.mkdir(parents=True)
    tool.write_text("#!/usr/bin/env python3\nfrom carrier.cli import main\n")
    _bin(factory).parent.mkdir(parents=True, exist_ok=True)
    _bin(factory).symlink_to(tool)
    r = _install(factory, factory.fy, factory.fy_port)
    assert f"carrier: {_bin(factory)} is carrier-cli, installed by uv; left as it is" in r.stdout, r.stdout
    assert f"To open it: carrier open {factory.fy.name}" in r.stdout, r.stdout
    assert _bin(factory).is_symlink() and os.readlink(_bin(factory)) == str(tool)
    assert factory.uninstall("--home", str(factory.fy), "--purge", "--yes").returncode == 0
    assert _bin(factory).is_symlink() and tool.read_text().startswith("#!/usr/bin/env python3")


def test_an_upgrade_puts_the_new_release_in_the_home_and_carrier_in_place(factory: Factory) -> None:
    """#282, review of f1cdc7e9: after a held `factory upgrade` the home keeps the new release and
    ~/.local/bin/carrier is the new release's."""
    _install(factory, factory.fy, factory.fy_port)
    carrier = factory.bundle / "carrier"
    carrier.write_text(carrier.read_text() + "# release 2\n")
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    kept = factory.fy / "carrier" / "ee"
    assert (kept / "carrier").read_text().endswith("# release 2\n")
    assert (kept / "app" / "issue-radar-ee" / "vendor" / "kirocrew_ee" / "__init__.py").read_text() == "VERSION = 2\n"
    assert _bin(factory).read_text().endswith("# release 2\n")


def test_two_homes_with_one_folder_name_are_named_by_their_home(factory: Factory) -> None:
    """#282, review of f1cdc7e9: two factories whose homes share a folder name: the list names
    each by its home, and that name works."""
    a, b = factory.home / "a" / "fy", factory.home / "b" / "fy"
    a.parent.mkdir()
    b.parent.mkdir()
    _install(factory, a, _free_port())
    done = _install(factory, b, _free_port())
    # Review of 5dee8a68: the install's own closing lines name the home, which carrier takes.
    assert f"To open it: carrier open {os.path.realpath(b)}" in done.stdout, done.stdout
    assert f"Restart:   carrier restart {os.path.realpath(b)}" in done.stdout
    r = _carrier(factory)
    assert f"  open it: carrier open {os.path.realpath(a)}" in r.stdout, r.stdout
    assert f"  open it: carrier open {os.path.realpath(b)}" in r.stdout, r.stdout
    r = _carrier(factory, "restart", "fy")
    assert r.returncode == 1 and "names more than one factory" in r.stderr, r.stdout + r.stderr
    r = _carrier(factory, "restart", str(b))
    assert r.returncode == 0, r.stdout + r.stderr


def test_start_starts_the_service_as_it_was_installed(factory: Factory) -> None:
    """#282, review of f1cdc7e9: `factory start` starts the service file the install wrote and
    never rewrites it from the shell it runs in."""
    _install(factory, factory.fy, factory.fy_port)
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    svc = next((factory.home / "Library" / "LaunchAgents").glob("issue-radar-ee.factory.*.plist")) \
        if factory.system == "Darwin" else \
        next((factory.home / ".config" / "systemd" / "user").glob("issue-radar-ee-factory-*.service"))
    before = svc.read_bytes()
    r = _carrier(factory, "start", env={"PATH": factory.path + ":/opt/elsewhere/bin", "EXTRA_VAR": "x"})
    assert r.returncode == 0, r.stdout + r.stderr   # #358's start: as installed, then it answers
    assert svc.read_bytes() == before
    assert _health(factory.fy_port)


def test_carrier_config_runs_the_ee_config_of_the_release_the_install_kept(factory: Factory) -> None:
    """#448: the bundle's install.sh factory keeps the release folder as the zip lays it out,
    ee-config under app/issue-radar-ee/bin; `carrier config NAME gateway` runs that one, with
    the bundle deleted, and the factory's own gateway answers it."""
    eec = factory.app_src / "bin" / "ee-config"
    shutil.copy(Path(__file__).resolve().parents[2] / "bin" / "ee-config", eec)
    eec.chmod(0o755)
    factory.write_manifest()
    _install(factory, factory.fy, factory.fy_port)
    assert (factory.fy / "carrier" / "ee" / "app" / "issue-radar-ee" / "bin" / "ee-config").is_file()
    _without_bundle(factory)
    r = _carrier(factory, "config", factory.fy.name, "gateway", env={"KIROCREW_CORE": str(factory.root / "none")})
    assert r.returncode == 0, r.stdout + r.stderr
    lines = r.stdout.splitlines()
    assert lines[0].startswith("merges: ") and lines[1] == "running", r.stdout + r.stderr
    assert f"ee-config: gateway on port {factory.fy_port}" in r.stderr, r.stderr


def test_carrier_remove_asks_the_person_on_their_terminal_and_never_takes_their_words(factory: Factory) -> None:
    """#526: `carrier remove --confirm` with no terminal on its input (an agent's shell) deletes
    nothing, exits 1 and prints the line for the person's own terminal; `--said` is refused the same
    way. On a terminal the kept install.sh shows the plan of now and reads `yes, delete <name>`:
    other words, and the digest of an older plan, delete nothing; the right words delete it."""
    _install(factory, factory.fy, factory.fy_port)
    _without_bundle(factory)
    name, fy = factory.fy.name, Path(os.path.realpath(factory.fy))
    r = _carrier(factory, "remove", name, "--purge", "--plan")
    assert r.returncode == 0, r.stdout + r.stderr
    old = _plan(r.stdout)[1]
    r = _carrier(factory, "remove", name, "--purge", "--confirm", old)
    assert r.returncode == 1 and "there is none here; nothing was deleted" in r.stderr, r.stdout + r.stderr
    assert f"terminal: carrier remove {name} --purge --confirm {old}" in r.stderr, r.stderr
    r = _carrier(factory, "remove", name, "--purge", "--confirm", old, "--said", f"yes, delete {name}")
    assert r.returncode == 1 and "takes no --said" in r.stderr and f"carrier remove {name} --purge --confirm {old}" in r.stderr
    assert fy.is_dir() and _health(factory.fy_port)
    carrier = ["bash", str(_bin(factory)), "remove", name, "--purge"]
    rc, out = _on_terminal(factory, "--confirm", old, answer=f"yes, delete {name}", argv=carrier)
    assert rc == 0, out   # the plan did not change: the right words delete it
    assert not fy.exists() and f"type: yes, delete {name}" in out
    user = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    assert _ops(factory.home)[-1][5] == f"confirmed on the terminal by {user}: yes, delete {name}"


def test_carrier_remove_on_a_terminal_refuses_other_words_and_an_older_plan(factory: Factory) -> None:
    """#526: on a terminal, an answer that is not `yes, delete <name>` deletes nothing, and so does
    the digest of a plan that is not the plan of now."""
    _install(factory, factory.fy, factory.fy_port)
    name, fy = factory.fy.name, Path(os.path.realpath(factory.fy))
    old = _plan(_carrier(factory, "remove", name, "--purge", "--plan").stdout)[1]
    carrier = ["bash", str(_bin(factory)), "remove", name, "--purge"]
    rc, out = _on_terminal(factory, "--confirm", old, answer="yes", argv=carrier)
    assert rc == 1 and f'the answer was not "yes, delete {name}"' in out and fy.is_dir(), out
    ws = factory.home / "ee-ws" / "c_aaaaaa1"
    (ws / "repo").mkdir(parents=True)
    crews = fy / "apps" / "issue-radar-ee" / "data" / "repos" / "grp" / "calc" / "crews"
    crews.mkdir(parents=True)
    (crews / "c_aaaaaa1.json").write_text('{"id": "c_aaaaaa1", "workspace": "%s"}' % ws)
    rc, out = _on_terminal(factory, "--confirm", old, answer=f"yes, delete {name}", argv=carrier)
    assert rc == 1 and "the plan changed since it was shown" in out and "type: yes, delete" not in out, out
    assert fy.is_dir() and ws.is_dir() and _health(factory.fy_port)

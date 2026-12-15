"""carrier-cli, step 1 of docs/designs/carrier-by-uv.md (section 15, rows 1 and 8a).

Each test makes a HOME of its own with factory homes on disk, and runs `carrier` as the
console script does (`python -m carrier`), beside the carried bash `carrier` where the
output must be the same.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1] / "src"
CARRIED = PKG / "carrier" / "carrier.sh"
REPO_COPY = Path(__file__).resolve().parents[2] / "apps" / "issue-radar-ee" / "carrier"
TOKEN = "glpat-NEVER-PRINT-THIS-0123456789"

FAKE_EE_CONFIG = r'''#!/bin/bash
# `gateway` prints the switches, `export` one binding with a tracker's project under it.
case "$1" in
  gateway) printf 'merges: %s\nrunning\n' "${FAKE_MERGES:-1 repositories}" ;;
  export) printf 'version: 1\nbindings:\n- id: calc\n  forge: stand\n  project: team/calc\n  tracker:\n    kind: redmine\n    project: shop\n' ;;
  *) exit 1 ;;
esac
'''


def _home(root: Path, name: str, port: int, *, tag: str = "v0.2.6", running: bool = False) -> Path:
    h = root / name
    (h / "apps" / "issue-radar-ee" / "data" / "package").mkdir(parents=True)
    (h / ".ir-ee-factory").write_text("")
    (h / "apps" / "issue-radar-ee" / "data" / "package" / "TAG").write_text(tag + "\n")
    (h / "secrets.env").write_text(f"GITLAB_TOKEN={TOKEN}\n")
    (h / "bin").mkdir()
    lau = h / "bin" / "kirocrew"
    lau.write_text(f"#!/bin/sh\n[ \"$1\" = status ] && exit {0 if running else 1}\nexit 2\n")
    lau.chmod(0o755)
    reg = root / ".issue-radar-ee" / "factories"
    reg.parent.mkdir(exist_ok=True)
    with reg.open("a") as f:
        f.write(f"{h}\t{port}\n")
    return h


def _sandbox(root: Path, name: str = "ir-ee-sandbox") -> Path:
    h = root / name
    h.mkdir()
    (h / ".ir-ee-sandbox").write_text("")
    return h


@pytest.fixture()
def machine(tmp_path: Path) -> Path:
    fake = tmp_path / "fake-ee-config"
    fake.write_text(FAKE_EE_CONFIG)
    fake.chmod(0o755)
    return tmp_path


def _env(root: Path, **extra: str) -> dict[str, str]:
    env = {"HOME": str(root), "PATH": os.environ["PATH"], "PYTHONPATH": str(PKG),
           "IR_EE_CONFIG": str(root / "fake-ee-config"), "USER": "p"}
    env.update(extra)
    return env


def _carrier(root: Path, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "carrier", *args], capture_output=True, text=True,
                          env=_env(root, **extra), timeout=60, stdin=subprocess.DEVNULL)


def _bash(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(CARRIED), *args], capture_output=True, text=True,
                          env=_env(root), timeout=60)


@pytest.mark.skipif(not REPO_COPY.is_file(), reason="outside the repository")
def test_the_carried_script_is_the_repository_carrier() -> None:
    """The package carries the bash carrier of apps/issue-radar-ee byte for byte (step 1 moves
    no logic); a change to one is a change to both."""
    assert CARRIED.read_bytes() == REPO_COPY.read_bytes()


@pytest.mark.parametrize("args", [("list",), ("check", "nowhere"), ("restart",), ("bogus",)])
def test_the_verbs_of_today_say_what_the_bash_carrier_says(machine: Path, args: tuple[str, ...]) -> None:
    _home(machine, "kirocrew-factory", 59490)
    _home(machine, "kirocrew-factory-2", 59491)
    py, sh = _carrier(machine, *args), _bash(machine, *args)
    assert (py.returncode, py.stdout, py.stderr) == (sh.returncode, sh.stdout, sh.stderr)


def test_no_factory_on_this_machine(machine: Path) -> None:
    r = _carrier(machine)
    assert r.returncode == 0
    assert "no factory gateway on this machine" in r.stdout
    assert json.loads(_carrier(machine, "--json").stdout) == {"schema": 1, "gateways": []}


def test_list_json_gives_each_field_of_section_12(machine: Path) -> None:
    first = _home(machine, "kirocrew-factory", 59490, running=True)
    added = _home(machine, "kirocrew-factory-2", 59491, tag="v0.2.5")
    r = _carrier(machine, "list", "--json")
    assert r.returncode == 0, r.stderr
    doc = json.loads(r.stdout)
    assert doc["schema"] == 1
    assert doc["gateways"] == [
        {"name": "kirocrew-factory", "home": str(first), "port": 59490, "release": "v0.2.6",
         "running": True, "kind": "factory", "merges": 1,
         "repositories": ["team/calc"]},
        {"name": "kirocrew-factory-2", "home": str(added), "port": 59491, "release": "v0.2.5",
         "running": False, "kind": "factory", "merges": None, "repositories": None},
    ]
    assert TOKEN not in r.stdout + r.stderr


def test_an_added_gateway_merges_no_repository_and_unknown_is_none(machine: Path) -> None:
    """#568: `merges` is the count of `ee-config gateway`; `merges: unknown` reads as None."""
    _home(machine, "kirocrew-factory-2", 59491, running=True)
    g = json.loads(_carrier(machine, "--json", FAKE_MERGES="0 repositories").stdout)["gateways"][0]
    assert (g["merges"], g["running"]) == (0, True) and "triager" not in g and "merger" not in g
    g = json.loads(_carrier(machine, "--json", FAKE_MERGES="unknown").stdout)["gateways"][0]
    assert g["merges"] is None


def test_a_home_not_yet_converted_is_listed(machine: Path) -> None:
    _home(machine, "kirocrew-factory", 59490)
    old = _sandbox(machine)
    doc = json.loads(_carrier(machine, "--json").stdout)
    assert doc["gateways"][1] == {"name": "ir-ee-sandbox", "home": str(old), "kind": "not-converted"}
    plain = _carrier(machine).stdout
    assert "kirocrew-factory: not running, port 59490" in plain
    assert f"ir-ee-sandbox: not converted, a home of the old sandbox kind\n  home: {old}" in plain


def test_a_registered_sandbox_home_is_not_converted_too(machine: Path) -> None:
    old = _sandbox(machine, "old-factory")
    (machine / ".issue-radar-ee").mkdir()
    (machine / ".issue-radar-ee" / "factories").write_text(f"{old}\t59490\n")
    doc = json.loads(_carrier(machine, "--json").stdout)
    assert doc["gateways"] == [{"name": "old-factory", "home": str(old), "kind": "not-converted"}]


@pytest.mark.parametrize("verb", ["open", "restart", "stop", "start", "check"])
def test_every_other_verb_refuses_a_home_not_yet_converted(machine: Path, verb: str) -> None:
    """Until #382 is merged the converting command comes from a stub install.sh; carrier
    prints its refusal's last line after its own first line, and changes nothing."""
    old = _sandbox(machine)
    before = sorted(p.name for p in old.iterdir())
    ee = machine / "ee"
    ee.mkdir()
    (ee / "install.sh").write_text(
        '#!/bin/bash\necho "install.sh: checking $4" >&2\n'
        'echo "refusing: $4 is a sandbox home; convert it with: bash install.sh STUB-CONVERT --home $4" >&2\n'
        'exit 1\n')
    for args in ((verb, "ir-ee-sandbox"), (verb, str(old)), (verb,)):
        r = _carrier(machine, *args, CARRIER_EE=str(ee))
        assert r.returncode == 1, (args, r.stdout, r.stderr)
        assert r.stderr == (f"carrier: {old} is a home of the old sandbox kind. refusing: {old} is a "
                            f"sandbox home; convert it with: bash install.sh STUB-CONVERT --home {old}\n")
    assert sorted(p.name for p in old.iterdir()) == before


def test_without_a_release_folder_the_refusal_says_where_the_command_is(machine: Path) -> None:
    old = _sandbox(machine)
    r = _carrier(machine, "start")
    assert r.returncode == 1
    assert r.stderr.startswith(f"carrier: {old} is a home of the old sandbox kind. ")
    assert "install.sh factory upgrade" in r.stderr


def test_install_from_a_checkout_is_not_a_release_and_names_the_one_line(machine: Path) -> None:
    """The amendment (the row of !416): no verb asks whether a bundle is carried; a carrier uv did
    not install at a release tag (here: run from the checkout, no direct_url.json) is refused by
    the check, with the one line at ``@vX.Y.Z``."""
    r = _carrier(machine, "install")
    assert r.returncode == 1
    assert r.stderr.startswith("carrier install: not_a_release: ") and "nothing was changed" in r.stderr
    # #668: a checkout has no direct_url.json, so the line names the published repository.
    assert ('uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory'
            '@vX.Y.Z#subdirectory=carrier"') in r.stderr


# ---------------------------------------------------------------- step 4: section 9's table


def _kept_release(home: Path, ee_config: str = "app/issue-radar-ee/bin/ee-config", graceful: bool = True) -> Path:
    """The EE folder the home keeps of its own release (`<home>/carrier/ee`), laid out as the
    folder of a release zip (#448: ee-config under app/issue-radar-ee/bin), with an install.sh
    and an ee-config that write the words they were run with, one call a line."""
    ee = home / "carrier" / "ee"
    log = home / "calls.log"
    for rel, path in (("install.sh", "install.sh"), ("bin/ee-config", ee_config)):
        f = ee / path
        f.parent.mkdir(parents=True, exist_ok=True)
        mark = "# carrier-capability: graceful-stop\n" if graceful and rel == "install.sh" else ""  # #574
        f.write_text(f'#!/bin/bash\n{mark}echo "{rel} $*" >>"{log}"\necho "ran {rel}"\n')
        f.chmod(0o755)
    return log


def _calls(log: Path) -> list[str]:
    return log.read_text().splitlines() if log.is_file() else []


@pytest.mark.parametrize("args, call", [
    # Row 1: `ee-config <verb> ... --home <home>` -> `carrier config [name] <verb> ...`.
    (("config", "export", "--with-secrets", "-o", "/tmp/b"), "bin/ee-config export --with-secrets -o /tmp/b --home {h}"),
    (("config", "kirocrew-factory", "gateway", "stop"), "bin/ee-config gateway stop --home {h}"),
    (("config", "{h}", "gateway"), "bin/ee-config gateway --home {h}"),
    # Row 3: `ee-config setup-check --home <home>` -> `carrier config [name] setup-check`.
    (("config", "setup-check"), "bin/ee-config setup-check --home {h}"),
    # Row 5: the uninstall's --plan, passed through (--confirm is the person's, on a terminal: #526).
    (("remove", "--plan"), "install.sh uninstall --home {h} --plan"),
    (("remove", "kirocrew-factory", "--purge", "--plan"), "install.sh uninstall --home {h} --purge --plan"),
    # Row 6: restart, stop and start, which exist.
    (("restart",), "install.sh factory restart --home {h}"),
    (("stop", "kirocrew-factory"), "install.sh factory stop --home {h}"),
    (("start",), "install.sh factory start --home {h}"),
    # #574: --force, before or after the name, for stop and restart.
    (("stop", "--force"), "install.sh factory stop --home {h} --force"),
    (("restart", "kirocrew-factory", "--force"), "install.sh factory restart --home {h} --force"),
    (("stop", "--force", "kirocrew-factory"), "install.sh factory stop --home {h} --force"),
    # check (#575, #688): test_row_2_check_runs_the_kept_install_sh_check_on_that_home and
    # test_check_details_reaches_a_kept_release_that_has_it.
])
def test_each_row_of_section_9_runs_the_command_it_names(machine: Path, args: tuple[str, ...], call: str) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *(a.format(h=h) for a in args))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [call.format(h=h)]


def test_row_2_check_runs_the_kept_install_sh_check_on_that_home(machine: Path) -> None:
    """#575: `carrier check` is this machine's check, then the gateway's setup check and state;
    a gateway that does not run gets the first only, and the answer says how to start it."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, "check")
    assert r.returncode == 1, r.stdout + r.stderr
    assert _calls(log) == ["install.sh check"]
    assert "the gateway does not run: start it with 'carrier start kirocrew-factory'" in r.stdout


def test_row_4_open_runs_the_kept_signin_on_that_home(machine: Path) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    fake = machine / "browser-bin"
    fake.mkdir()
    for b in ("open", "xdg-open"):
        (fake / b).write_text("#!/bin/sh\nexit 0\n")
        (fake / b).chmod(0o755)
    r = _carrier(machine, "open", PATH=f"{fake}{os.pathsep}{os.environ['PATH']}", DISPLAY=":0")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"install.sh factory signin --home {h}"]


def test_config_picks_the_named_factory_of_two(machine: Path) -> None:
    _home(machine, "kirocrew-factory", 59490)
    h2 = _home(machine, "kirocrew-factory-2", 59491)
    log = _kept_release(h2)
    r = _carrier(machine, "config", "kirocrew-factory-2", "gateway")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"bin/ee-config gateway --home {h2}"]
    r = _carrier(machine, "config", "gateway")
    assert r.returncode == 2 and "name one" in r.stderr


def test_config_runs_the_ee_config_of_a_release_kept_from_a_checkout(machine: Path) -> None:
    """#448: install.sh run from a checkout's apps/issue-radar-ee keeps bin/ee-config at the top."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h, ee_config="bin/ee-config")
    r = _carrier(machine, "config", "gateway")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"bin/ee-config gateway --home {h}"]


def test_config_on_a_kept_release_with_no_ee_config_does_not_ask_for_an_install(machine: Path) -> None:
    """#448: the 'run carrier install --home' refusal is only for a home that keeps no release."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    (h / "carrier" / "ee" / "app" / "issue-radar-ee" / "bin" / "ee-config").unlink()
    r = _carrier(machine, "config", "gateway")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "keeps install.sh but no ee-config" in r.stderr and "carrier install" not in r.stderr, r.stderr
    assert _calls(log) == []


@pytest.mark.parametrize("args, said", [
    (("remove", "--yes"), "never takes --yes"),
    (("remove", "--purge", "--yes"), "never takes --yes"),
    (("remove",), "needs --plan"),
    # #526: --confirm with no terminal on the input, and --said at all, delete nothing.
    (("remove", "--confirm", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"), "there is none here; nothing was deleted"),
    (("remove", "--purge", "--confirm", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "--said", "yes, remove it"), "takes no --said"),
    # A digest is 64 hex digits; anything else is refused before a line is printed (review of !563).
    (("remove", "--confirm", "ab12; rm -rf ~"), "64 hex digits"),
    (("config", "export", "--home", "/elsewhere"), "takes no --home"),
])
def test_remove_never_skips_the_yes_and_config_takes_no_home(machine: Path, args: tuple[str, ...], said: str) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *args)
    assert r.returncode == 1 and said in r.stderr, r.stdout + r.stderr
    assert _calls(log) == []


@pytest.mark.parametrize("args", [("config", "gateway"), ("config", "ir-ee-sandbox", "gateway"),
                                  ("remove", "--plan"), ("remove", "ir-ee-sandbox", "--plan")])
def test_config_and_remove_refuse_a_home_not_yet_converted(machine: Path, args: tuple[str, ...]) -> None:
    old = _sandbox(machine)
    r = _carrier(machine, *args)
    assert r.returncode == 1, r.stdout + r.stderr
    assert r.stderr.startswith(f"carrier: {old} is a home of the old sandbox kind. ")


# ---------------------------------------------------------------- #419: the move's commands


@pytest.mark.parametrize("args, call", [
    # #575: the move's steps are `carrier move <step>`; `move pause --force` is install.sh's --now.
    (("move", "pause"), "install.sh factory pause --home {h}"),
    (("move", "pause", "kirocrew-factory", "--force"), "install.sh factory pause --home {h} --now"),
    (("move", "resume", "kirocrew-factory"), "install.sh factory resume --home {h}"),
    (("move", "off"), "install.sh factory off --home {h}"),
    (("move", "state", "pack", "kirocrew-factory", "--with-secrets", "-o", "/tmp/p"),
     "install.sh factory state pack --home {h} --with-secrets -o /tmp/p"),
    (("move", "state", "unpack", "{h}", "--from", "/tmp/p"), "install.sh factory state unpack --home {h} --from /tmp/p"),
    (("move", "state", "report"), "install.sh factory state report --home {h}"),
    (("move", "apply", "kirocrew-factory", "--from", "/tmp/b", "--as", "moved", "--state", "/tmp/p"),
     "install.sh factory config --home {h} --from /tmp/b --as moved --state /tmp/p"),
    (("move", "apply", "--from", "/tmp/b", "--as", "added"), "install.sh factory config --home {h} --from /tmp/b --as added"),
])
def test_each_move_command_reaches_the_kept_install_sh_with_its_options(machine: Path, args: tuple[str, ...],
                                                                       call: str) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *(a.format(h=h) for a in args))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [call.format(h=h)]
    assert r.stdout == "ran install.sh\n"


def test_a_move_command_keeps_install_sh_s_exit_code_and_words(machine: Path) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    _kept_release(h)
    (h / "carrier" / "ee" / "install.sh").write_text('#!/bin/bash\necho "refusing: not quiet ($*)" >&2\nexit 3\n')
    r = _carrier(machine, "move", "state", "pack", "--with-secrets", "-o", "/tmp/p")
    assert r.returncode == 3
    assert r.stderr == f"refusing: not quiet (factory state pack --home {h} --with-secrets -o /tmp/p)\n"


def test_a_move_command_picks_the_named_factory_of_two(machine: Path) -> None:
    _home(machine, "kirocrew-factory", 59490)
    h2 = _home(machine, "kirocrew-factory-2", 59491)
    log = _kept_release(h2)
    r = _carrier(machine, "move", "off", "kirocrew-factory-2")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"install.sh factory off --home {h2}"]
    r = _carrier(machine, "move", "off")
    assert r.returncode == 2 and "name one" in r.stderr


@pytest.mark.parametrize("args", [("move", "pause", "--home", "/elsewhere"), ("move", "state", "report", "--home=/elsewhere"),
                                  ("move", "apply", "--from", "/tmp/b", "--as", "moved", "--home", "/x")])
def test_a_move_command_takes_no_home(machine: Path, args: tuple[str, ...]) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *args)
    assert r.returncode == 1 and "takes no --home: name the factory instead" in r.stderr, r.stderr
    assert _calls(log) == []


@pytest.mark.parametrize("args", [("pause",), ("move", "state", "pack", "-o", "/tmp/p"), ("move", "apply", "--from", "/tmp/b")])
def test_a_home_that_keeps_no_release_is_refused_and_nothing_runs(machine: Path, args: tuple[str, ...]) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    r = _carrier(machine, *args)
    assert r.returncode == 1
    assert r.stderr == (f"carrier: {h} keeps no copy of its release (it was installed before carrier, or its "
                        f"install stopped before it kept one); run "
                        f"'carrier install --home {h}' once with the carrier of a release (the one line at its tag)\n")


def test_state_needs_pack_unpack_or_report(machine: Path) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, "move", "state", "kirocrew-factory")
    assert r.returncode == 2 and "carrier pause [NAME]" in r.stdout + r.stderr
    assert _calls(log) == []


@pytest.mark.parametrize("args", [("move", "pause"), ("move", "off", "ir-ee-sandbox"), ("move", "state", "report", "ir-ee-sandbox"),
                                  ("pause",), ("resume", "ir-ee-sandbox")])
def test_the_move_commands_refuse_a_home_not_yet_converted(machine: Path, args: tuple[str, ...]) -> None:
    old = _sandbox(machine)
    r = _carrier(machine, *args)
    assert r.returncode == 1, r.stdout + r.stderr
    assert r.stderr.startswith(f"carrier: {old} is a home of the old sandbox kind. ")


def _on_terminal(root: Path, *args: str, answer: str) -> tuple[int, str]:
    """#526: the bash carrier with a terminal (a pty) on its input and output, answering *answer* once
    it asks for the yes. (exit code, everything it printed)."""
    import pty
    import select
    import time

    master, slave = pty.openpty()
    p = subprocess.Popen(["bash", str(CARRIED), *args], stdin=slave, stdout=slave, stderr=slave,
                         env=_env(root), close_fds=True)
    os.close(slave)
    out, sent, deadline = b"", False, time.monotonic() + 60
    try:
        while time.monotonic() < deadline:
            if not select.select([master], [], [], 1)[0]:
                if p.poll() is not None:
                    break
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
            if not sent and b"type: yes, delete" in out:
                os.write(master, (answer + "\n").encode())
                sent = True
    finally:
        os.close(master)
        if p.poll() is None:
            p.kill()
    return p.wait(timeout=30), out.decode(errors="replace").replace("\r\n", "\n")


def _older_release(home: Path) -> Path:
    """A kept install.sh of a release from before #526: it prints a plan for --plan and takes the
    yes as --said; it writes the words it was run with, one call a line."""
    ee = home / "carrier" / "ee"
    ee.mkdir(parents=True, exist_ok=True)
    log = home / "calls.log"
    (ee / "install.sh").write_text(
        f'#!/bin/bash\necho "install.sh $*" >>"{log}"\n'
        'case " $* " in *" --plan "*) printf "plan: install.sh uninstall\\ndelete: the home\\ndigest: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\\n" ;; esac\n')
    (ee / "install.sh").chmod(0o755)
    return log


def test_remove_on_a_terminal_asks_for_an_older_release_and_passes_the_words(machine: Path) -> None:
    """#526: a home that keeps a release from before #526 (its install.sh does not ask): carrier
    shows the plan of now and asks itself; the right words go to that release as its --said, with
    who typed them; other words, or a digest that is not the plan of now, run no confirm."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _older_release(h)
    rc, out = _on_terminal(machine, "remove", "--purge", "--confirm", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", answer="yes")
    assert rc == 1 and 'the answer was not "yes, delete kirocrew-factory"' in out, out
    rc, out = _on_terminal(machine, "remove", "--purge", "--confirm", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", answer="yes, delete kirocrew-factory")
    assert rc == 1 and "the plan changed since it was shown" in out and "type: yes, delete" not in out, out
    assert [c for c in _calls(log) if "--confirm" in c] == []
    rc, out = _on_terminal(machine, "remove", "--purge", "--confirm", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", answer="yes, delete kirocrew-factory")
    assert rc == 0 and "delete: the home" in out, out
    user = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    assert _calls(log)[-1] == (f"install.sh uninstall --home {h} --purge --confirm aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --said confirmed on the terminal "
                               f"by {user}, read by carrier: yes, delete kirocrew-factory")


def test_the_line_for_the_persons_terminal_quotes_the_name(machine: Path) -> None:
    """Review of !563, round 5: the line carrier prints for the person's terminal is pasted there,
    so a name with shell characters stays one argument and runs nothing."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, "remove", "x; touch pwned", "--confirm", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "terminal: carrier remove x\\;\\ touch\\ pwned --confirm aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in r.stderr, r.stderr
    assert _calls(log) == []


@pytest.mark.parametrize("args", [("start", "--force"), ("stop", "--force", "--force"), ("stop", "--now")])
def test_force_is_for_stop_and_restart_only(machine: Path, args: tuple[str, ...]) -> None:
    """#574: `start` has no --force, and no other option is passed through."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *args)
    assert r.returncode == 2, r.stdout + r.stderr
    assert _calls(log) == []


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_an_older_home_is_refused_without_force_and_stops_as_it_did_with_it(machine: Path, verb: str) -> None:
    """Review of !608: a home kept from a release before #574 ends its gateway at once; this
    carrier refuses that without --force, and with --force runs that release's stop as it is
    (it takes no --force)."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h, graceful=False)
    r = _carrier(machine, verb)
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"ends the gateway at once on '{verb}'" in r.stderr and "carrier upgrade kirocrew-factory" in r.stderr
    assert f"carrier {verb} kirocrew-factory --force" in r.stderr and _calls(log) == []
    r = _carrier(machine, verb, "--force")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"install.sh factory {verb} --home {h}"]
    log.unlink()
    assert _carrier(machine, "start").returncode == 0 and _calls(log) == [f"install.sh factory start --home {h}"]


# ---------------------------------------------------------------- #575: one word for one action


@pytest.mark.parametrize("args, calls", [
    (("pause",), ["bin/ee-config gateway stop --home {h}"]),
    (("pause", "kirocrew-factory", "--drain"), ["bin/ee-config gateway drain --home {h}"]),
    # --force asks what runs first, to name it, then cuts it.
    (("pause", "--force", "kirocrew-factory"), ["bin/ee-config gateway --running --home {h}", "bin/ee-config gateway hard-stop --home {h}"]),
    (("resume",), ["bin/ee-config gateway resume --home {h}"]),
    (("disconnect", "kirocrew-factory", "calc"), ["bin/ee-config remove calc --home {h}"]),
    (("disconnect", "calc", "--gateway-only"), ["bin/ee-config remove calc --gateway-only --home {h}"]),
])
def test_each_new_command_does_what_the_old_one_did(machine: Path, args: tuple[str, ...], calls: list[str]) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *args)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [c.format(h=h) for c in calls]
    assert "is now" not in r.stderr


@pytest.mark.parametrize("record", ['{"stopped": "move"}', '{"stopped": "pending", "mode": "now"}'])
def test_resume_ends_a_moves_pause_too(machine: Path, record: str) -> None:
    """Rule 3: `carrier resume` ends a pause whoever set it: the move's record first, then the Stop."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    (h / "move.state.json").write_text(record)
    r = _carrier(machine, "resume")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"install.sh factory resume --home {h}", f"bin/ee-config gateway resume --home {h}"]


@pytest.mark.parametrize("record", ['{}', '{"stopped": "person"}', '{"result": "quiet"}'])
def test_resume_leaves_a_record_with_no_pause_of_the_move(machine: Path, record: str) -> None:
    """Review of !719, round 6: a move.state.json that names no Stop of the move's own (left over,
    or a person's Stop it kept) runs no move resume; the gateway's Resume still runs."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    (h / "move.state.json").write_text(record)
    r = _carrier(machine, "resume")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"bin/ee-config gateway resume --home {h}"]


@pytest.mark.parametrize("args, new, calls", [
    (("config", "gateway", "stop"), "carrier pause kirocrew-factory", ["bin/ee-config gateway stop --home {h}"]),
    (("config", "gateway", "drain"), "carrier pause kirocrew-factory --drain", ["bin/ee-config gateway drain --home {h}"]),
    (("config", "gateway", "hard-stop"), "carrier pause kirocrew-factory --force", ["bin/ee-config gateway hard-stop --home {h}"]),
    (("config", "gateway", "resume"), "carrier resume kirocrew-factory", ["bin/ee-config gateway resume --home {h}"]),
    (("config", "setup-check"), "carrier check kirocrew-factory", ["bin/ee-config setup-check --home {h}"]),
    (("config", "remove", "team/calc"), "carrier disconnect kirocrew-factory team/calc", ["bin/ee-config remove team/calc --home {h}"]),
    # Review of !719, round 17: the new line keeps --gateway-only, which spares shared accounts.
    (("config", "remove", "team/calc", "--gateway-only"), "carrier disconnect kirocrew-factory team/calc --gateway-only",
     ["bin/ee-config remove team/calc --gateway-only --home {h}"]),
    (("config", "release"), "carrier list", ["bin/ee-config release --home {h}"]),
    (("pause", "--now"), "carrier move pause kirocrew-factory --force", ["install.sh factory pause --home {h} --now"]),
    # #797: the move's own old word, `carrier move pause --now`.
    (("move", "pause", "--now"), "carrier move pause --force", ["install.sh factory pause --home {h} --now"]),
    (("off",), "carrier move off", ["install.sh factory off --home {h}"]),
    (("state", "report"), "carrier move state", ["install.sh factory state report --home {h}"]),
    (("apply", "--from", "/tmp/b", "--as", "added"), "carrier move apply", ["install.sh factory config --home {h} --from /tmp/b --as added"]),
])
def test_an_old_word_names_the_new_command_and_does_the_same(machine: Path, args: tuple[str, ...], new: str,
                                                             calls: list[str]) -> None:
    """Rule 5: the old words work for one release; each prints one line naming the new command."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *args)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"' is now '{new}'; the old words work in this release only" in r.stderr, r.stderr
    assert len([ln for ln in r.stderr.splitlines() if " is now " in ln]) == 1
    assert _calls(log) == [c.format(h=h) for c in calls]


def test_carrier_with_no_arguments_lists_the_gateways_then_the_commands(machine: Path) -> None:
    """Done when: the commands of the After column, grouped by what a person wants, and none of
    the move's steps; the usage text names no script."""
    _home(machine, "kirocrew-factory", 59490)
    r = _carrier(machine)
    assert r.returncode == 0, r.stderr
    listed, _, usage = r.stdout.partition("\nusage:\n")
    assert listed.startswith("kirocrew-factory: not running")
    for head in (" See them", " Pause the work", " Stop and start the gateway", " Install, upgrade, add, move",
                 " Repositories and the config file", " Delete a gateway"):
        assert head in usage
    for cmd in ("carrier pause [NAME] --drain", "carrier pause [NAME] --force", "carrier resume [NAME]",
                "carrier upgrade [NAME] [--force]", "carrier move [NAME] USER@HOST", "carrier check [NAME]",
                "carrier disconnect NAME REPOSITORY", "carrier config [NAME] plan|apply|export"):
        assert cmd in usage, cmd
    for gone in ("carrier off", "carrier state", "carrier apply", "--now", "--when-it-suits", "USER@HOST --plan",
                 "install.sh", "ee-config", "setup-check"):
        assert gone not in usage, gone


def test_the_bash_carrier_with_no_argument_lists_the_gateways_then_its_usage(machine: Path) -> None:
    """#797: where `carrier` is the bash script, no argument prints the list, an empty line and
    its usage, as the Python carrier does, and exits with the list's code."""
    _home(machine, "kirocrew-factory", 59490)
    r = _bash(machine)
    assert r.returncode == 0, r.stderr
    listed, _, usage = r.stdout.partition("\n\n")
    assert listed.startswith("kirocrew-factory: not running")
    assert "Pause the work and let it go on" in usage and "carrier pause [NAME] --force" in usage
    for gone in ("carrier off", "carrier state", "carrier apply"):
        assert gone not in usage, gone


def test_the_bash_carrier_runs_the_moves_steps_and_names_who_prints_the_plan(machine: Path) -> None:
    """#797: `carrier move <step>` where carrier is the bash script; the plan is the Python one's."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _bash(machine, "move", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"install.sh factory off --home {h}"]
    r = _bash(machine, "move", "kirocrew-factory", "p@new")
    assert r.returncode == 1 and "the move's plan is printed by the carrier" in r.stderr


def test_the_bash_carrier_holds_the_new_words_mark_the_move_reads() -> None:
    """#797: `move.NEW_WORDS` is how a move plan tells a carrier of #575 from an older one; a
    reworded header comment would turn every plan back to the old words."""
    from carrier import move as M

    assert M.NEW_WORDS in CARRIED.read_text(encoding="utf-8")


def test_pause_force_on_an_older_ee_config_names_the_count_of_the_plain_read(machine: Path) -> None:
    """Review of !719, round 17: a kept ee-config from before #575 refuses `gateway --running`;
    the plain `gateway` read then gives the count, printed before the Hard stop."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    eec = h / "carrier" / "ee" / "app" / "issue-radar-ee" / "bin" / "ee-config"
    eec.write_text(f'#!/bin/bash\necho "bin/ee-config $*" >>"{log}"\n'
                   'if [ "$1 $2" = "gateway --running" ]; then echo "usage" >&2; exit 2; fi\n'
                   'if [ "$1" = gateway ] && [ "$#" -le 3 ]; then echo "merges: 1 repositories"; echo "finishing: 1"; fi\n')
    r = _carrier(machine, "pause", "--force")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith("carrier pause --force cuts what runs now on kirocrew-factory:\n  finishing: 1\n"), r.stdout
    assert _calls(log) == [f"bin/ee-config gateway --running --home {h}", f"bin/ee-config gateway --home {h}",
                           f"bin/ee-config gateway hard-stop --home {h}"]


def test_disconnect_by_path_works_where_wc_pads_its_count(machine: Path) -> None:
    """Review of !719, round 17: BSD wc (macOS) prints `       1`; one match is still one."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    _exporting(h, log)
    pad = machine / "padbin"
    pad.mkdir()
    real = shutil.which("wc")
    (pad / "wc").write_text(f'#!/bin/bash\nprintf "%8s\\n" "$({real} "$@" | tr -d " ")"\n')
    (pad / "wc").chmod(0o755)
    r = _carrier(machine, "disconnect", "team/calc", PATH=f"{pad}:{os.environ['PATH']}")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log)[-1] == f"bin/ee-config remove calc --home {h}"


def test_pause_force_names_what_it_cuts_before_it_cuts(machine: Path) -> None:
    """#575 rule 1, review of !719: before the Hard stop, the crews' turns and the steps that run,
    by name, from `ee-config gateway --running`."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    eec = h / "carrier" / "ee" / "app" / "issue-radar-ee" / "bin" / "ee-config"
    eec.write_text(f'#!/bin/bash\necho "bin/ee-config $*" >>"{log}"\n'
                   'if [ "$1 $2" = "gateway --running" ]; then echo "merges: 1 repositories"; echo "finishing: 2";'
                   ' echo "running: Cigar (#571), the triager step"; fi\n')
    r = _carrier(machine, "pause", "--force")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith("carrier pause --force cuts what runs now on kirocrew-factory:\n"
                               "  finishing: 2\n  running: Cigar (#571), the triager step\n"), r.stdout
    assert _calls(log) == [f"bin/ee-config gateway --running --home {h}", f"bin/ee-config gateway hard-stop --home {h}"]


@pytest.mark.parametrize("answer, line", [
    ('{"installed": "v0.2.6", "newest": "v0.3.0", "newer": true, "error": null}', "newer release: v0.3.0 (carrier upgrade)"),
    ('{"installed": "v0.3.0", "newest": "v0.3.0", "newer": false, "error": null}', "newer release: none"),
    ('{"installed": "v0.2.6", "newest": null, "newer": false, "error": "the channel could not be read"}', "newer release: not read"),
    ("not json", "newer release: not read"),
])
def test_list_says_whether_a_newer_release_exists(machine: Path, answer: str, line: str) -> None:
    """#575: "see whether a newer release exists" is a line of `carrier list`, from `ee-config
    release` of the running gateway; an error or an answer that is not the channel's is `not read`."""
    import http.server, socket, threading

    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        _home(machine, "kirocrew-factory", srv.server_address[1])
        fake = machine / "fake-ee-config"
        fake.write_text(FAKE_EE_CONFIG.replace('  *) exit 1 ;;', f"  release) printf '%s\\n' '{answer}' ;;\n  *) exit 1 ;;"))
        r = _carrier(machine, "list")
        assert r.returncode == 0, r.stderr
        assert f"  {line}\n" in r.stdout, r.stdout
    finally:
        srv.shutdown()
        srv.server_close()


EXPORTING_EE_CONFIG = r'''#!/bin/bash
echo "bin/ee-config $*" >>"{log}"
case "$1" in
  export) printf 'version: 1\nbindings:\n- id: calc\n  forge: stand\n  project: team/calc\n  tracker:\n    kind: redmine\n    project: shop\n- id: web\n  project: team/web\n' ;;
  setup-check) echo '{{"ok": {ok}}}'; [ "{ok}" = true ] ;;
  gateway) echo "merges: 1 repositories"; echo running ;;
  *) echo "ran bin/ee-config" ;;
esac
'''


def _exporting(h: Path, log: Path, ok: str = "true") -> None:
    eec = h / "carrier" / "ee" / "app" / "issue-radar-ee" / "bin" / "ee-config"
    eec.write_text(EXPORTING_EE_CONFIG.format(log=log, ok=ok))


@pytest.mark.parametrize("args, binding", [(("disconnect", "kirocrew-factory", "team/calc"), "calc"),
                                           (("disconnect", "team/web", "--gateway-only"), "web --gateway-only")])
def test_disconnect_takes_the_repository_and_removes_its_binding(machine: Path, args, binding) -> None:
    """Review of !719: `carrier disconnect NAME REPOSITORY` takes the repository's path, as `carrier
    list` names it; ee-config remove takes the binding id, read from the gateway's export. A tracker's
    `project:` under a binding is not its repository."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    _exporting(h, log)
    r = _carrier(machine, *args)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log) == [f"bin/ee-config export --home {h}", f"bin/ee-config remove {binding} --home {h}"]


def test_disconnect_of_a_repository_the_gateway_does_not_have_changes_nothing(machine: Path) -> None:
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    _exporting(h, log)
    r = _carrier(machine, "disconnect", "shop/nothing")
    assert r.returncode == 1
    assert "has no repository shop/nothing (its repositories: team/calc team/web); nothing was changed" in r.stderr
    assert _calls(log) == [f"bin/ee-config export --home {h}"]


def test_disconnect_of_a_path_two_code_hosts_hold_names_the_bindings_and_changes_nothing(machine: Path) -> None:
    """Review of !719, round 11: two code hosts each hold a team/calc; the path names no one
    repository, so nothing is removed and the line lists the binding ids to choose from. Each id
    still disconnects its own repository."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    eec = h / "carrier" / "ee" / "app" / "issue-radar-ee" / "bin" / "ee-config"
    two = ("version: 1\\nbindings:\\n- id: calc\\n  forge: stand\\n  project: team/calc\\n"
           "- id: calc-github\\n  forge: github-com\\n  project: team/calc\\n")
    eec.write_text(EXPORTING_EE_CONFIG.format(log=log, ok="true").replace(
        "printf 'version: 1\\nbindings:\\n- id: calc\\n  forge: stand\\n  project: team/calc\\n  tracker:\\n    kind: redmine\\n    project: shop\\n- id: web\\n  project: team/web\\n'",
        f"printf '{two}'"))
    r = _carrier(machine, "disconnect", "team/calc")
    assert r.returncode == 1
    assert ("kirocrew-factory has more than one repository team/calc, on different code hosts (bindings: calc calc-github); "
            "name the one to disconnect by its binding id: carrier disconnect kirocrew-factory <binding id>; nothing was changed") in r.stderr
    assert _calls(log) == [f"bin/ee-config export --home {h}"]
    assert _carrier(machine, "disconnect", "calc-github").returncode == 0
    assert _calls(log)[-1] == f"bin/ee-config remove calc-github --home {h}"


@pytest.mark.parametrize("ok, rc", [("true", 0), ("false", 1)])
def test_check_of_a_running_gateway_reads_its_setup_and_its_state(machine: Path, ok: str, rc: int) -> None:
    """#575: with the gateway up, `carrier check` is this machine's check, then the setup check and
    the gateway's state, in one answer; a setup check that says no is the exit 1."""
    import http.server, threading

    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        h = _home(machine, "kirocrew-factory", srv.server_address[1])
        log = _kept_release(h)
        _exporting(h, log, ok)
        r = _carrier(machine, "check")
        assert r.returncode == rc, r.stdout + r.stderr
        assert _calls(log) == ["install.sh check", f"bin/ee-config setup-check --home {h}", f"bin/ee-config gateway --home {h}"]
        out = r.stdout
        assert out.index("== this machine") < out.index("== the gateway's setup") < out.index("== what it does now")
        assert "merges: 1 repositories" in out
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.parametrize("args", [("check", "kirocrew-factory", "--details"), ("check", "--details")])
def test_check_details_reaches_a_kept_release_that_has_it(machine: Path, args: tuple[str, ...]) -> None:
    """#688: --details, before or after the name, goes to a kept install.sh that knows it; a kept
    release from before #688 gets the plain check, with one line on stderr that says so. The
    gateway does not run here, so the check's answer is no (#575) after this machine's check."""
    h = _home(machine, "kirocrew-factory", 59490)
    log = _kept_release(h)
    r = _carrier(machine, *args)
    assert r.returncode == 1 and "the gateway does not run" in r.stdout, r.stdout + r.stderr
    assert _calls(log) == ["install.sh check"]
    assert "has no 'check --details'; the plain check follows" in r.stderr
    sh = h / "carrier" / "ee" / "install.sh"
    sh.write_text(sh.read_text() + "# case: --details) CHECK_DETAILS=1; shift ;;\n")
    r = _carrier(machine, *args)
    assert r.returncode == 1 and "the gateway does not run" in r.stdout, r.stdout + r.stderr
    assert _calls(log)[-1] == "install.sh check --details" and "plain check follows" not in r.stderr


# --- #758: the gateway on a home's port is that home's --------------------------------------


class _Health:
    """A gateway's /api/health on a free port of 127.0.0.1, answering with `gateway_id` (or with
    no id, as a core from before gateway ids)."""

    def __init__(self, gateway_id: str | None) -> None:
        import http.server
        import threading

        body = json.dumps({"ok": True, "app": "kirocrew", **({"gateway_id": gateway_id} if gateway_id else {})}).encode()

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                code = 200 if self.path == "/api/health" else 404
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if code == 200:
                    self.wfile.write(body)

            def log_message(self, *a: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


A_ID, B_ID = "a" * 32, "b" * 32


@pytest.fixture()
def two_homes(machine: Path):
    """Home A on the port its registry line names, and home B, whose gateway answers on it."""
    other = _Health(B_ID)
    a = _home(machine, "kirocrew-factory", other.port)
    b = _home(machine, "kirocrew-factory-b", other.port + 1)
    (a / "gateway_id").write_text(A_ID + "\n")
    (b / "gateway_id").write_text(B_ID + "\n")
    yield a, b, other
    other.close()


def test_list_does_not_report_another_homes_gateway_as_this_homes(machine: Path, two_homes) -> None:
    """#758: walk 1 printed "runs, port 5490" for a home whose port another home's gateway held."""
    a, _b, other = two_homes
    for run in (_carrier, _bash):
        r = run(machine, "list")
        assert r.returncode == 0, r.stdout + r.stderr
        line = next(ln for ln in r.stdout.splitlines() if ln.startswith("kirocrew-factory:"))
        assert line == f"kirocrew-factory: not running, port {other.port} answers a gateway of another home, not this home's, release v0.2.6"
        assert f"  start it: carrier start kirocrew-factory, once the port is free" in r.stdout
        assert "open it: carrier open kirocrew-factory\n" not in r.stdout


def test_list_reports_this_homes_own_gateway_and_one_with_no_id(machine: Path) -> None:
    """The same answer with the home's own id is the home's gateway; an answer with no id (a core
    from before gateway ids) is read as before."""
    for gid in (A_ID, None):
        own = _Health(gid)
        try:
            root = machine / (gid or "noid")
            root.mkdir()
            (root / "fake-ee-config").write_text(FAKE_EE_CONFIG)
            (root / "fake-ee-config").chmod(0o755)
            a = _home(root, "kirocrew-factory", own.port)
            (a / "gateway_id").write_text(A_ID + "\n")
            r = _bash(root, "list")
            assert r.returncode == 0, r.stdout + r.stderr
            assert f"kirocrew-factory: runs, port {own.port}, release v0.2.6" in r.stdout
        finally:
            own.close()


@pytest.mark.parametrize("verb", ["stop", "restart"])
def test_stop_and_restart_refuse_another_homes_gateway_on_the_port(machine: Path, two_homes, verb: str) -> None:
    """#758: the install agent offered `carrier stop` for a gateway that was another home's."""
    a, _b, other = two_homes
    log = _kept_release(a)
    for args in ((verb, "kirocrew-factory"), (verb, "kirocrew-factory", "--force")):
        r = _carrier(machine, *args)
        assert r.returncode == 1, r.stdout + r.stderr
        assert f"refusing to {verb} kirocrew-factory: port {other.port} answers a gateway of another home, not {a}'s; nothing was changed" in r.stderr
    assert _calls(log) == []
    # Its own gateway on the port: the stop runs as before.
    other.close()
    own = _Health(A_ID)
    try:
        reg = machine / ".issue-radar-ee" / "factories"
        reg.write_text(reg.read_text().replace(f"\t{other.port}\n", f"\t{own.port}\n", 1))
        r = _carrier(machine, verb, "kirocrew-factory")
        assert r.returncode == 0, r.stdout + r.stderr
        assert _calls(log) == [f"install.sh factory {verb} --home {a}"]
    finally:
        own.close()


def test_open_with_no_terminal_refuses_another_homes_gateway(machine: Path, two_homes) -> None:
    a, _b, other = two_homes
    _kept_release(a)
    r = _carrier(machine, "open", "kirocrew-factory")
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"the factory gateway kirocrew-factory is not running: port {other.port} answers a gateway of another home" in r.stderr
    assert f"http://127.0.0.1:{other.port}/apps/issue-radar-ee" not in r.stdout


def test_the_python_reads_the_answer_as_the_bash_does(machine: Path) -> None:
    """`homes.answers_as`, for a home written before its launcher (asked on its port)."""
    sys.path.insert(0, str(PKG))
    from carrier import homes as H

    a = _home(machine, "kirocrew-factory", 59490)
    (a / "gateway_id").write_text(A_ID + "\n")
    h = H.Home(path=str(a), port=59490, kind="factory")
    assert H.answers_as(h, json.dumps({"ok": True, "gateway_id": A_ID}).encode())
    assert not H.answers_as(h, json.dumps({"ok": True, "gateway_id": B_ID}).encode())
    assert H.answers_as(h, json.dumps({"ok": True}).encode())
    (a / "gateway_id").unlink()
    assert not H.answers_as(h, json.dumps({"ok": True, "gateway_id": B_ID}).encode())


def test_check_reads_no_gateway_of_another_home_on_the_port(machine: Path, two_homes) -> None:
    """#575 with #758: `carrier check` runs this machine's check, then reads the gateway's setup and
    state only when the gateway on the port is this home's; another home's is said, exit 1."""
    a, _b, other = two_homes
    log = _kept_release(a)
    _exporting(a, log)
    r = _carrier(machine, "check", "kirocrew-factory")
    assert r.returncode == 1, r.stdout + r.stderr
    assert _calls(log) == ["install.sh check"]
    assert (f"== the gateway of this home is not running: port {other.port} answers a gateway of another "
            "home, not kirocrew-factory's") in r.stdout

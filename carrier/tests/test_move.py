"""``carrier move [NAME] <user@host> --plan`` (#519): the move's lines, printed for a person's
own terminal with this factory's values, changing nothing and asking for no token.

The old gateway is a factory home in a HOME of the test's own: its registry line, its package
``TAG``/``COMMIT``, its ``roles.json`` and its vault. The last test runs the printed lines, in
their order, against stand-ins for ``carrier``, ``ssh`` and ``scp`` on two homes: the stand-in
``carrier off`` pauses every crew record of the old home as ``install.sh factory off`` does, the
stand-in export writes each crew with ``paused`` as ``ee-config export`` does (a crew whose record
is not enabled), and the stand-in apply makes the new home's crews from the bundle.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from carrier import cli
from carrier import move as M

SHA = "bf6856d1" + "0" * 32
URL = "ssh://git@code.example.com/team/kirocrew-factory-installer.git"
STAND_DOC = {"url": f"git+{URL}", "vcs_info": {"vcs": "git", "requested_revision": SHA, "commit_id": SHA}}
RELEASE_DOC = {"url": f"git+{URL}", "vcs_info": {"vcs": "git", "requested_revision": "v0.2.8",
                                                "commit_id": "a" * 40}}
TARGET = "ada@build1"


def _home(user: Path, name: str, port: int, *, tag: str, commit: str | None = None,
          forges: dict | None = None, secrets: list[str] | None = None, new_words: bool = True) -> Path:
    home = user / name
    pkg = home / "apps" / "issue-radar-ee" / "data" / "package"
    pkg.mkdir(parents=True)
    # The bash carrier of the release this home keeps (#575: the server gets that one).
    (home / "carrier" / "ee").mkdir(parents=True)
    (home / "carrier" / "ee" / "carrier").write_text(
        "#!/bin/bash\n# carrier: the factory gateways of this machine (#282).\n"
        + (M.NEW_WORDS + "\n" if new_words else ""))
    (home / ".ir-ee-factory").write_text("")
    (pkg / "TAG").write_text(tag + "\n")
    if commit:
        (pkg / "COMMIT").write_text(commit + "\n")
    if forges is not None:
        (home / "apps" / "issue-radar-ee" / "data" / "roles.json").write_text(json.dumps({"forges": forges}))
    if secrets is not None:
        (home / ".vault").mkdir(mode=0o700)
        (home / ".vault" / "secrets.enc").write_text(json.dumps(
            {"backend": "aes-gcm-v1", "entries": {n: {"nonce": "x", "ct": "y"} for n in secrets}}))
    reg = user / ".issue-radar-ee" / "factories"
    reg.parent.mkdir(exist_ok=True)
    with reg.open("a") as f:
        f.write(f"{home} {port}\n")
    return home


FORGES = {"main": {"kind": "gitlab", "host": "gitlab.example.com"},
          "mirror": {"kind": "gitlab", "host": "git.other.example"},
          "gh": {"kind": "github", "host": "github.com"}}


@pytest.fixture
def user(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    u = tmp_path / "user"
    u.mkdir()
    monkeypatch.setenv("HOME", str(u))
    return u


def _tree(root: Path) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _plan(capsys: pytest.CaptureFixture, args: list[str], doc: dict) -> tuple[int, list[str], str]:
    rc = M.run(args, doc=doc)
    out = capsys.readouterr()
    return rc, out.out.splitlines(), out.err


def _block(lines: list[str]) -> list[str]:
    """The numbered lines, in their order, without their numbers."""
    return [re.sub(r"^\s*\d+\. ", "", ln) for ln in lines if re.match(r"^\s*\d+\. ", ln)]


@pytest.fixture
def no_subprocess(monkeypatch: pytest.MonkeyPatch) -> list:
    """The plan runs nothing: no ee-config (no dashboard token), no ssh, no launcher."""
    calls: list = []

    def refuse(*a, **k):  # noqa: ANN001
        calls.append(a)
        raise AssertionError(f"the plan ran a program: {a}")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    return calls


def test_a_stand_build_plan_names_its_commit_and_each_gitlab_host_and_changes_nothing(
        user: Path, capsys, no_subprocess) -> None:
    old = _home(user, "kirocrew-factory", 5600, tag=f"stand-{SHA[:12]}", commit=SHA, forges=FORGES,
                secrets=["merger-token", "operator-token", "docs-key"])
    before = _tree(user)
    rc, lines, err = _plan(capsys, ["kirocrew-factory", TARGET], STAND_DOC)
    assert rc == 0, err
    block = _block(lines)
    one = next(b for b in block if "uv tool install" in b)
    assert "uv tool install --python 3.12 --force " in one  # #668: the target may have an old Python
    assert f"git+{URL}@{SHA}#subdirectory=carrier" in one
    install = next(b for b in block if "carrier install" in b)
    words = shlex.split(shlex.split(install)[-1])
    assert words[:4] == ["carrier", "install", "--commit", SHA], words
    assert [words[i + 1] for i, w in enumerate(words) if w == "--gitlab-host"] == \
        ["git.other.example", "gitlab.example.com"]
    assert "github.com" not in install
    # No -o path inside a Kiro Crew data home: the old home, its core, the person's own gateway.
    outs = [shlex.split(b)[shlex.split(b).index("-o") + 1] for b in block if " -o " in b]
    assert len(outs) == 2, block
    for o in outs:
        assert not o.startswith(str(old)), o
        assert not o.startswith(str(user / ".kiro")), o
        # The export refuses a hidden folder under home (ee_creds.secret_dir_problem): no dot part.
        assert o.startswith(str(user / "carrier-move-kirocrew-factory") + "/"), o
        assert not any(part.startswith(".") for part in Path(o).relative_to(user).parts), o
    # Nothing changed, no program ran, so no dashboard token was asked for.
    assert _tree(user) == before and no_subprocess == []
    assert "Nothing was changed" in lines[0]


def test_a_release_plan_has_no_commit_and_the_one_line_at_its_tag(user: Path, capsys, no_subprocess) -> None:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={"main": FORGES["main"]})
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 0, err
    block = _block(lines)
    assert any(f"git+{URL}@v0.2.8#subdirectory=carrier" in b for b in block)
    install = next(b for b in block if "carrier install" in b)
    assert "--commit" not in install and "--gitlab-host gitlab.example.com" in install
    assert "release v0.2.8" in "\n".join(lines)


def test_the_order_is_fixed_and_the_export_and_the_pack_come_before_the_off(user: Path, capsys) -> None:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 0, err
    block = _block(lines)

    def at(word: str) -> int:
        return next(i for i, b in enumerate(block) if word in b)

    order = [at("carrier move pause"), at("export --with-secrets --include-human-credentials"),
             at("carrier move state pack"), at("carrier install"), at("scp -p"), at("carrier move apply"),
             at("carrier move state unpack"), at("carrier check"), at("carrier move off"), at("carrier resume")]
    assert order == sorted(order), block
    # #568: no gateway-wide switch to turn on: the bundle carries each repository's rows
    assert not [b for b in block if "gateway triager" in b or "merger on" in b]
    assert at("carrier move off") == len(block) - 3 and len(block) == 19


def test_the_first_lines_name_the_secrets_and_leave_the_running_turns_to_the_pause(
        user: Path, capsys, no_subprocess) -> None:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={}, secrets=["a", "b", "c", "d"])
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 0, err
    head = lines[:lines.index("")]
    assert any("travel in the pack: 4 secrets" in ln for ln in head), head
    assert any("line 1, the pause, prints how many" in ln for ln in head), head
    assert _block(lines)[0] == "carrier move pause kirocrew-factory"
    assert no_subprocess == []


@pytest.mark.parametrize("now", [False, True])
def test_the_lines_before_line_1_say_what_the_agents_plan_message_said(
        user: Path, capsys, no_subprocess, now: bool) -> None:
    """#525: the agent stands nowhere between the program and the person, so before line 1 the
    output names both homes, what travels and what stays, the mode's sentence, the secrets count
    and the sign-ins, and says that running line 1 is the person's yes."""
    old = _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={}, secrets=["a", "b"])
    rc, lines, err = _plan(capsys, [TARGET] + (["--force"] if now else []), RELEASE_DOC)
    assert rc == 0, err
    head = lines[:lines.index("")]
    text = "\n".join(head)
    assert f"kirocrew-factory ({old}) to {TARGET}:~/kirocrew-factory" in head[0]
    order = [text.index(part) for part in (
        "What travels: the settings and every credential, your own token among them; the crews",
        "What stays here: the chats, your own MCP servers",
        "The gateway's secrets travel in the pack: 2 secrets, the merger's and your own token among them.",
        "Right now: the factory stops at once." if now else "When it suits: the factory pauses.",
        "Lines 13 and 14 are your sign-ins on the server",
        "Running line 1 is your yes to this plan.", "and the outputs of lines 16 and 19.")]
    assert order == sorted(order), text
    assert ("When it suits" in text) != now and ("Right now" in text) == now
    assert "Nothing is cut" in text if not now else "are cut, and what they had not written is lost" in text
    assert not any(re.match(r"^\s*\d+\. ", ln) for ln in head)
    assert no_subprocess == []


def test_pause_now_and_a_vault_that_cannot_be_read(user: Path, capsys) -> None:
    old = _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    (old / ".vault").mkdir()
    (old / ".vault" / "secrets.enc").write_text("not json")
    rc, lines, err = _plan(capsys, [TARGET, "--force"], RELEASE_DOC)
    assert rc == 0, err
    assert _block(lines)[0] == "carrier move pause kirocrew-factory --force"
    assert any("could not be read here" in ln for ln in lines)


def test_the_port_is_the_first_no_home_here_uses_and_later_lines_name_the_home(user: Path, capsys) -> None:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    _home(user, "kirocrew-factory-2", 5601, tag="v0.2.8", forges={})
    rc, lines, err = _plan(capsys, ["kirocrew-factory", TARGET, "--home", "~/factory-b"], RELEASE_DOC)
    assert rc == 0, err
    block = _block(lines)
    install = next(b for b in block if "carrier install" in b)
    assert "--port 5602" in install and "--home ~/factory-b" in install
    assert any("port 5602" in ln and "change it" in ln for ln in lines[:lines.index("")])
    later = block[block.index(install) + 1:]
    assert all("5602" not in b for b in later), later
    assert any("carrier move apply factory-b" in b for b in later)


@pytest.mark.parametrize("old, line", [
    (["--plan"], "carrier: 'carrier move ... --plan' is now 'carrier move "),
    (["--plan", "--now"], "carrier: 'carrier move ... --now' is now 'carrier move ... --force'"),
])
def test_the_old_words_print_their_line_and_the_same_plan(user: Path, capsys, old, line) -> None:
    """#575, rule 5: `--plan` and `--now` work for one release; each names the new form."""
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    new = [TARGET] + (["--force"] if "--now" in old else [])
    rc_new, lines_new, _ = _plan(capsys, new, RELEASE_DOC)
    rc, lines, err = _plan(capsys, [TARGET, *old], RELEASE_DOC)
    assert rc == rc_new == 0 and lines == lines_new and line in err


@pytest.mark.parametrize("args, code, said", [
    (["bad host!"], 2, "<user@host>"),
    (["nosuch", TARGET], 1, "no factory home named nosuch"),
    # The one value the lines print unquoted: --home must be a plain path.
    ([TARGET, "--home", "~/x; touch y"], 2, "is not a plain path"),
    ([TARGET, "--home", "~/$(id)"], 2, "is not a plain path"),
])
def test_refusals_change_nothing(user: Path, capsys, args, code, said) -> None:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    before = _tree(user)
    rc, lines, err = _plan(capsys, args, RELEASE_DOC)
    assert rc == code and said in err and lines == []
    assert _tree(user) == before


def test_a_sandbox_home_is_converted_first_and_gets_no_lines(user: Path, capsys, no_subprocess) -> None:
    """#525: running line 1 is the person's yes, and carrier refuses a sandbox home, so a sandbox
    home gets no line: the output says it is converted first, by the agent after its own yes, and
    names this command to run again. Nothing is changed."""
    old = _home(user, "ir-ee-sandbox", 5600, tag="v0.2.8", forges={"main": FORGES["main"]}, secrets=["a"])
    (old / ".ir-ee-factory").unlink()
    (old / ".ir-ee-sandbox").write_text("")
    before = _tree(user)
    rc, lines, err = _plan(capsys, ["ir-ee-sandbox", TARGET, "--force", "--home", "~/factory-b"], RELEASE_DOC)
    assert rc == 1 and lines == []
    assert "home of the old sandbox kind; it is converted once into a factory home first" in err
    assert (f"then run `carrier move ir-ee-sandbox {TARGET} --force --home '~/factory-b'` again; "
            "nothing was changed") in err
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)   # the only home, no NAME
    assert rc == 1 and lines == [] and f"`carrier move {TARGET}`" in err
    assert _tree(user) == before and no_subprocess == []


def test_several_homes_and_no_name_is_refused(user: Path, capsys) -> None:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    _home(user, "kirocrew-factory-2", 5601, tag="v0.2.8", forges={})
    before = _tree(user)
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 1 and "several factory homes" in err and lines == [] and _tree(user) == before


def test_an_ssh_alias_alone_is_a_target(user: Path, capsys) -> None:
    """The move trial gives the agent an ssh alias (trial-<id>), as carrier add takes one."""
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    rc, lines, err = _plan(capsys, ["kirocrew-factory", "trial-ab12"], RELEASE_DOC)
    assert rc == 0, err
    assert any(b.startswith("ssh trial-ab12 ") for b in _block(lines))


@pytest.mark.parametrize("doc, said", [
    ({"url": "file:///tmp/carrier_cli-0.2.8-py3-none-any.whl", "archive_info": {}}, "wheel file"),
    (None, "not_a_release"),
])
def test_a_carrier_without_a_code_host_address_is_refused(user: Path, capsys, monkeypatch, doc, said) -> None:
    """A carrier installed from a wheel file, or with no direct_url.json, knows no code host
    address for the one line there: refused, nothing printed, nothing changed."""
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    monkeypatch.setattr(M.C, "direct_url", lambda: None)
    before = _tree(user)
    rc = M.run([TARGET], doc=doc)
    out = capsys.readouterr()
    assert rc == 1 and said in out.err and out.out == "" and _tree(user) == before


def test_an_unknown_release_is_refused(user: Path, capsys) -> None:
    _home(user, "kirocrew-factory", 5600, tag="something", forges={})
    rc, _, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 1 and "cannot be read" in err


def test_cli_routes_move(user: Path, capsys, monkeypatch) -> None:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    monkeypatch.setattr(cli, "sync_skills", lambda: None)
    monkeypatch.setattr(M.C, "direct_url", lambda: RELEASE_DOC)
    assert cli.main(["move", TARGET]) == 0
    assert "carrier install" in capsys.readouterr().out
    assert "carrier move [NAME] USER@HOST [--force]" in cli.USAGE


# ------------------------------------------------------------- the printed lines, run in order

STAND_IN_CARRIER = r'''#!/usr/bin/env python3
"""carrier on either machine: the move's verbs on crew records, as the real ones change them."""
import json, os, sys
from pathlib import Path
home = Path(os.environ["HOME"])
args = sys.argv[1:]
(home / "carrier-log").open("a").write(" ".join(args) + "\n")
if args[:1] == ["move"]:          # #575: the move's steps are `carrier move <step>`
    args = args[1:]
def crews(name):
    return sorted((home / name / "crews").glob("*.json"))
if args[:1] == ["off"]:            # install.sh factory off: every crew paused by the move
    for f in crews(args[1]):
        d = json.loads(f.read_text()); d.update(enabled=False, paused_reason="paused by a move (install.sh factory off)")
        f.write_text(json.dumps(d))
if args[:1] == ["config"] and args[2:3] == ["export"]:   # ee-config export: paused = not enabled
    out = Path(args[args.index("-o") + 1])
    rows = [{"id": json.loads(f.read_text())["id"], "paused": json.loads(f.read_text())["enabled"] is False}
            for f in crews(args[1])]
    out.write_text(json.dumps({"crews": rows}))
elif args[:1] == ["apply"]:      # install.sh factory config --as moved: the bundle's crews
    bundle = Path(os.path.expanduser(args[args.index("--from") + 1]))
    (home / args[1] / "crews").mkdir(parents=True, exist_ok=True)
    for c in json.loads(bundle.read_text())["crews"]:
        reason = "paused by ee-config" if c["paused"] else ""
        (home / args[1] / "crews" / f"{c['id']}.json").write_text(
            json.dumps({"id": c["id"], "enabled": not c["paused"], "paused_reason": reason}))
    bundle.unlink()
elif args[:2] == ["state", "pack"]:  # the state pack: the crew records as they are now
    out = Path(args[args.index("-o") + 1])
    out.write_text(json.dumps([json.loads(f.read_text()) for f in crews(args[2])]))
elif args[:2] == ["state", "unpack"]:
    Path(os.path.expanduser(args[args.index("--from") + 1])).unlink()
elif args[:1] == ["install"]:
    h = Path(os.path.expanduser(args[args.index("--home") + 1]))
    (h / "crews").mkdir(parents=True, exist_ok=True)
'''

STAND_IN_SSH = r'''#!/bin/bash
while [ "${1:0:1}" = - ]; do case "$1" in -L|-o) shift ;; esac; shift; done
shift
cd "$REMOTE_HOME" && HOME="$REMOTE_HOME" PATH="$BIN:$PATH" bash -c "$*"
'''

STAND_IN_SCP = r'''#!/bin/bash
while [ "${1:0:1}" = - ]; do shift; done
dest="${@: -1}"; dest="$REMOTE_HOME/${dest#*:}"
for f in "${@:1:$#-1}"; do cp -p "$f" "$dest"; done
'''


def _run_lines(user: Path, tmp_path: Path, lines: list[str]) -> Path:
    remote = tmp_path / "remote"
    remote.mkdir()
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, text in (("carrier", STAND_IN_CARRIER), ("ssh", STAND_IN_SSH), ("scp", STAND_IN_SCP),
                       ("uv", "#!/bin/sh\n"), ("loginctl", "#!/bin/sh\n"), ("kiro-cli", "#!/bin/sh\n")):
        (bin_ / name).write_text(text)
        (bin_ / name).chmod(0o755)
    env = {"HOME": str(user), "PATH": f"{bin_}:{os.environ['PATH']}", "BIN": str(bin_), "REMOTE_HOME": str(remote)}
    for line in lines:
        r = subprocess.run(["bash", "-c", line], env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, (line, r.stdout + r.stderr)
    return remote


def _old_with_crews(user: Path) -> Path:
    old = _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    (old / "crews").mkdir()
    for cid in ("c_1a2b3c4d", "c_5e6f7a8b"):
        (old / "crews" / f"{cid}.json").write_text(json.dumps({"id": cid, "enabled": True, "paused_reason": ""}))
    return old


def _moved(remote: Path) -> list[dict]:
    return [json.loads(f.read_text()) for f in sorted((remote / "kirocrew-factory" / "crews").glob("*.json"))]


def test_the_stand_ins_show_the_walk_s_fault_when_the_off_comes_first(user: Path, tmp_path: Path, capsys) -> None:
    """The control: the walk's order (#519, point 5), the switch-off before the export, gives the
    moved crews paused by ee-config, so the next test proves the printed order and not its stand-ins."""
    _old_with_crews(user)
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 0, err
    block = _block(lines)
    off = next(b for b in block if b.startswith("carrier move off"))
    block.remove(off)
    block.insert(1, off)
    moved = _moved(_run_lines(user, tmp_path, block))
    assert moved and all(c["enabled"] is False and c["paused_reason"] == "paused by ee-config" for c in moved)


def test_a_move_done_by_the_printed_lines_leaves_the_moved_crews_running(user: Path, tmp_path: Path, capsys) -> None:
    old = _old_with_crews(user)
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 0, err
    remote = _run_lines(user, tmp_path, _block(lines))
    moved = _moved(remote)
    assert [c["id"] for c in moved] == ["c_1a2b3c4d", "c_5e6f7a8b"]
    assert all(c["enabled"] is True and c["paused_reason"] == "" for c in moved), moved
    # The old gateway is off, its crews paused by the move, and the files are gone on both sides.
    assert all(json.loads(f.read_text())["enabled"] is False for f in (old / "crews").glob("*.json"))
    assert not (user / "carrier-move-kirocrew-factory").exists()
    assert not (remote / "carrier-move-kirocrew-factory").exists()
    # No crew was resumed by hand: the only resume is the new gateway's own, last.
    there = (remote / "carrier-log").read_text().splitlines()
    assert [ln for ln in there if "resume" in ln] == ["resume kirocrew-factory"] == there[-1:]


# #558: on the stand, `loginctl enable-linger` said "Access denied" and exited 1 while
# `loginctl show-user ee-trial -p Linger` printed `Linger=yes`. This stand-in answers the same.
STAND_IN_LOGINCTL = r'''#!/bin/bash
case "$1" in
  show-user) [ "$2" = "$USER" ] && [ "$3 $4" = "-p Linger" ] || exit 2; echo "Linger=$LINGER" ;;
  enable-linger) echo "Could not enable linger: Access denied" >&2; exit 1 ;;
  *) exit 2 ;;
esac
'''


def _line_4(user: Path, tmp_path: Path, capsys, linger: str) -> subprocess.CompletedProcess:
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={})
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 0, err
    line = _block(lines)[3]
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, text in (("ssh", STAND_IN_SSH), ("loginctl", STAND_IN_LOGINCTL)):
        (bin_ / name).write_text(text)
        (bin_ / name).chmod(0o755)
    env = {"HOME": str(user), "PATH": f"{bin_}:{os.environ['PATH']}", "BIN": str(bin_),
           "REMOTE_HOME": str(user), "USER": "ada", "LINGER": linger}
    return subprocess.run(["bash", "-c", line], env=env, capture_output=True, text=True, timeout=60)


def test_line_4_reads_linger_first_and_is_a_no_op_when_it_is_on(user: Path, tmp_path: Path, capsys) -> None:
    r = _line_4(user, tmp_path, capsys, "yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip() == "linger is on already" and "Access denied" not in r.stderr


def test_line_4_turns_linger_on_when_it_is_off_and_a_refusal_is_still_an_error(
        user: Path, tmp_path: Path, capsys) -> None:
    r = _line_4(user, tmp_path, capsys, "no")
    assert r.returncode == 1 and "Could not enable linger: Access denied" in r.stderr, r.stdout + r.stderr


def test_the_server_lines_use_the_words_of_the_release_the_server_gets(user: Path, capsys) -> None:
    """Review of !719: line 5 installs on the server the carrier of the release the old home runs.
    A release from before #575 has no `carrier pause`, `carrier resume` or `carrier move <step>`,
    so the server's lines use the words it knows; the lines run here use this carrier's."""
    _home(user, "kirocrew-factory", 5600, tag="v0.2.8", forges={}, new_words=False)
    rc, lines, err = _plan(capsys, [TARGET], RELEASE_DOC)
    assert rc == 0, err
    block = _block(lines)
    assert block[0] == "carrier move pause kirocrew-factory"
    assert block[2].startswith("carrier move state pack kirocrew-factory")
    assert block[16] == "carrier move off kirocrew-factory"
    server = " ".join(block[3:16] + block[17:])
    for old in ("carrier config kirocrew-factory gateway stop", "carrier apply kirocrew-factory --from",
                "carrier state unpack kirocrew-factory", "carrier state report kirocrew-factory",
                "carrier config kirocrew-factory gateway resume"):
        assert old in server, old
    assert "carrier move apply" not in server and "carrier resume" not in server

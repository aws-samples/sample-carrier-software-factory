"""carrier add, step 7 of docs/designs/carrier-by-uv.md (section 7; section 15, row 8), as step 6
of its amendment (#408, #414) changes it: the bundle folder is made, not carried.

The same stand-ins as ``test_install.py`` (a local bare repository plays the code host; the bundle
folder, made by a stand-in for the fetch and ``assemble``, holds an ``install.sh`` that records its
arguments), and here also: a first gateway in
the registry, an ``ee-config`` that writes the bundle for an added gateway, and for the ssh form
an ``ssh`` and ``scp`` that run on a second "machine" (another HOME on this one), where a
``carrier`` and a ``uv`` stand in for the real ones.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

import test_install as T
from test_install import machine  # noqa: F401 - the fixture, used by `first`
from carrier import add as A
from carrier import cli
from carrier import install as I

SECOND_LINE = "# Second gateway: merger and triager not carried"

FAKE_INSTALL = r'''#!/bin/bash
# install.sh: `factory config` records its arguments and the bundle it was given, then deletes the
# bundle as the real one does; `factory` records its arguments and makes the home.
if [ "$1 $2" = "factory config" ]; then
  printf '%s\n' "$@" > "$HOME/config-args"
  from=""; while [ $# -gt 0 ]; do [ "$1" = --from ] && from=$2; shift; done
  head -n 1 "$from" > "$HOME/config-first-line"
  python3 -c 'import os,sys; print("%o" % (os.stat(sys.argv[1]).st_mode & 0o777))' "$from" > "$HOME/config-mode"
  rm -f "$from"
  exit "${FAKE_CONFIG_RC:-0}"
fi
printf '%s\n' "$@" > "$HOME/install-args"
home=""; while [ $# -gt 0 ]; do [ "$1" = --home ] && home=$2; shift; done
mkdir -p "$home/apps/issue-radar-ee/data/package" "$home/bin" "$HOME/.issue-radar-ee"
: > "$home/.ir-ee-factory"
echo "${FAKE_TAG:-v0.2.7}" > "$home/apps/issue-radar-ee/data/package/TAG"
printf '#!/bin/sh\n[ "$1" = status ] && exit 0\nexit 2\n' > "$home/bin/kirocrew"
chmod +x "$home/bin/kirocrew"
printf '%s\t%s\n' "$home" "${FAKE_PORT:-59490}" >> "$HOME/.issue-radar-ee/factories"
exit "${FAKE_INSTALL_RC:-0}"
'''

FAKE_EE_CONFIG = r'''#!/bin/bash
case "$1" in
  setup-check)
    echo '{"ok": true, "problems": [], "warnings": []}' ;;
  export)
    printf '%s\n' "$@" > "$HOME/export-args"
    if [ "${FAKE_EXPORT:-ok}" = fail ]; then echo "ee-config: export refused: forge_error" >&2; exit 1; fi
    out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; shift; done
    (umask 077; printf '# Second gateway: merger and triager not carried\n# Issue Radar EE config bundle WITH SECRET VALUES\nsecret: glpat-xyz\n' > "$out") ;;
  *) exit 2 ;;
esac
'''

FAKE_SSH = r'''#!/bin/bash
# ssh to the second machine: another HOME, a PATH with its carrier and uv, its own temp folder.
while [ "${1:0:1}" = - ]; do [ "$1" = -o ] && shift; shift; done
host=$1; shift
printf '%s\n' "$*" >> "$LOG/ssh-log"
if [ -n "$FAKE_SSH_FAIL" ]; then echo "Permission denied (publickey,keyboard-interactive)." >&2; exit 255; fi
cd "$REMOTE_HOME" && HOME="$REMOTE_HOME" TMPDIR="$REMOTE_HOME/tmp" PATH="$REMOTE_BIN:$PATH" bash -c "$*"
'''

FAKE_SCP = r'''#!/bin/bash
while [ "${1:0:1}" = - ]; do [ "$1" = -o ] && shift; shift; done
printf '%s %s\n' "$1" "$2" >> "$LOG/scp-log"
cp -p "$1" "${2#*:}"
'''

FAKE_UV = r'''#!/bin/bash
printf '%s\n' "$@" > "$HOME/uv-args"
if [ -n "$FAKE_UV_FAIL" ]; then echo "error: Failed to fetch: Permission denied (publickey)." >&2; exit 2; fi
'''

# The second machine's `carrier`: this package, with the direct_url.json of the test (as uv would
# have written it there) and the same stand-in for the fetch and `assemble`.
REMOTE_CARRIER = '''import json, os, sys
sys.path.insert(0, {src!r})
from pathlib import Path
from carrier import carried as C, cli, install as I
C.direct_url = lambda: json.loads(Path(os.environ["REMOTE_DOC"]).read_text())
I.build = lambda src, resolved: I.unpack(Path(os.environ["REMOTE_BUNDLE"]), resolved.tag)
sys.exit(cli.main(sys.argv[1:]))
'''


class ZipBuild:
    """The stand-in for the fetch and ``assemble`` here: the bundle folder of the check's ``TAG``,
    unpacked from this file's bundle zip; it records each call."""

    def __init__(self, bundle: Path) -> None:
        self.bundle = bundle
        self.calls: list[tuple[str, str]] = []

    def __call__(self, src, resolved) -> Path:
        self.calls.append((resolved.commit, resolved.tag))
        return I.unpack(self.bundle, resolved.tag)


def _script(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(0o755)
    return path


@pytest.fixture(scope="module")
def host(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """The bundle zip with this file's install.sh and the code host with the release tag, made
    once: the tests only read them, and git is the slow part."""
    root = tmp_path_factory.mktemp("host")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(T, "FAKE_INSTALL", FAKE_INSTALL)
        bundle = T.make_bundle(root / T.NAME)
    bare, commit = T.make_host(root)
    return {"bundle": bundle, "bare": bare, "doc": T.doc_for(bare, commit)}


@pytest.fixture()
def first(machine, host, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    """The machine of the first gateway: test_install's machine, with this file's stand-ins, a
    first factory home in the registry and the local temp folder under the test's own."""
    m = machine
    _script(Path(os.environ["IR_EE_CONFIG"]), FAKE_EE_CONFIG)
    fh = m["home"] / "kirocrew-factory"
    (fh / "bin").mkdir(parents=True)
    (fh / ".ir-ee-factory").write_text("")
    _script(fh / "bin" / "kirocrew", '#!/bin/sh\n[ "$1" = status ] && exit 0\nexit 2\n')
    (m["home"] / ".issue-radar-ee").mkdir()
    (m["home"] / ".issue-radar-ee" / "factories").write_text(f"{fh}\t5490\n")
    local_tmp = tmp_path / "local-tmp"
    local_tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(local_tmp))
    m.update(first=fh, local_tmp=local_tmp, bundle=host["bundle"], bare=host["bare"], doc=host["doc"],
             build=ZipBuild(host["bundle"]))
    return m


@pytest.fixture()
def second(first, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The second machine, reached by the stand-in ssh and scp."""
    remote = tmp_path / "remote"
    (remote / "tmp").mkdir(parents=True)
    rbin = tmp_path / "remote-bin"
    rbin.mkdir()
    log = tmp_path / "log"
    log.mkdir()
    src = str(Path(A.__file__).resolve().parents[1])
    py = _script(rbin / "carrier-main.py", REMOTE_CARRIER.format(src=src))
    _script(rbin / "carrier", f'#!/bin/sh\nexec {sys.executable} {py} "$@"\n')
    _script(rbin / "uv", FAKE_UV)
    doc = tmp_path / "remote-doc.json"
    doc.write_text(json.dumps(first["doc"]))
    for k, v in {"REMOTE_HOME": remote, "REMOTE_BIN": rbin, "LOG": log, "REMOTE_DOC": doc,
                 "REMOTE_BUNDLE": first["bundle"]}.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr(A, "SSH", str(_script(tmp_path / "ssh", FAKE_SSH)))
    monkeypatch.setattr(A, "SCP", str(_script(tmp_path / "scp", FAKE_SCP)))
    return {"home": remote, "log": log}


def _empty(folder: Path) -> bool:
    return not any(folder.iterdir())


def test_free_port_skips_the_ports_of_homes_and_a_port_something_listens_on(first) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        busy = s.getsockname()[1]
        reg = first["home"] / ".issue-radar-ee" / "factories"
        reg.write_text(reg.read_text() + f"{first['first']}2\t{busy + 1}\n")
        (Path(f"{first['first']}2") / "x").parent.mkdir()
        (Path(f"{first['first']}2") / ".ir-ee-factory").write_text("")
        port = A.free_port(busy)
    assert port >= busy + 2 and port != busy + 1


def test_the_new_home_is_the_first_free_kirocrew_factory_n(first) -> None:
    assert A.new_home() == str(first["home"] / "kirocrew-factory-2")
    (first["home"] / "kirocrew-factory-2").mkdir()
    assert A.new_home() == str(first["home"] / "kirocrew-factory-3")


def test_carrier_add_here_makes_a_new_home_on_a_free_port_and_applies_the_bundle(first, capfd) -> None:
    rc = A.run([], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    new = str(first["home"] / "kirocrew-factory-2")
    args = (first["home"] / "install-args").read_text().splitlines()
    assert args[:3] == ["factory", "--home", new] and args[5] == "--port" and int(args[6]) >= A.FIRST_PORT
    export = (first["home"] / "export-args").read_text().splitlines()
    assert export[:5] == ["export", "--with-secrets", "--second-gateway", "-o", export[4]]
    assert export[-2:] == ["--home", str(first["first"])]
    config = (first["home"] / "config-args").read_text().splitlines()
    assert config[:4] == ["factory", "config", "--home", new] and config[-2:] == ["--as", "added"]
    assert (first["home"] / "config-first-line").read_text().strip() == SECOND_LINE
    assert (first["home"] / "config-mode").read_text().strip() == "600"
    assert Path(config[5]).parent.parent == first["local_tmp"]   # the 0700 folder ...
    assert _empty(first["local_tmp"])                              # ... is gone
    assert out.out.splitlines()[-1] == (f"carrier: kirocrew-factory-2 on port {first['port']} runs "
                                        "v0.2.7; setup check: no problem.")


def _roles(first, forges: dict) -> None:
    data = first["first"] / "apps" / "issue-radar-ee" / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "roles.json").write_text(json.dumps({"forges": forges}))


def test_the_first_gateways_gitlab_hosts_reach_the_new_install(first, capfd) -> None:
    """#404: the new gateway refuses a GitLab host it does not know, so carrier add gives its
    install.sh factory one --gitlab-host per GitLab host of the first gateway's forges."""
    _roles(first, {"a": {"kind": "gitlab", "host": "gitlab.example.com"}, "b": {"kind": "github", "host": "github.com"},
                   "c": {"kind": "gitlab", "host": "git.corp:8443"}, "d": {"kind": "gitlab", "host": "gitlab.example.com"}})
    rc = A.run([], doc=first["doc"], build_fn=first["build"])
    assert rc == 0, capfd.readouterr().err
    args = (first["home"] / "install-args").read_text().splitlines()
    hosts = [args[i + 1] for i, a in enumerate(args) if a == "--gitlab-host"]
    assert hosts == ["git.corp:8443", "gitlab.example.com"]


def test_a_roles_file_that_cannot_be_read_makes_no_home(first, capfd) -> None:
    data = first["first"] / "apps" / "issue-radar-ee" / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "roles.json").write_text("{not json")
    assert A.run([], doc=first["doc"], build_fn=first["build"]) == 1
    err = capfd.readouterr().err
    assert "roles.json cannot be read" in err and "nothing was changed" in err
    assert not (first["home"] / "install-args").exists() and not (first["home"] / "kirocrew-factory-2").exists()


def test_no_gitlab_forge_gives_no_gitlab_host(first, capfd) -> None:
    _roles(first, {"b": {"kind": "github", "host": "github.com"}})
    assert A.run([], doc=first["doc"], build_fn=first["build"]) == 0, capfd.readouterr().err
    assert "--gitlab-host" not in (first["home"] / "install-args").read_text().splitlines()


def test_the_bundle_folder_is_made_0700(first, monkeypatch) -> None:
    seen = []

    def look(first_home, out):
        seen.append(oct(os.stat(out.parent).st_mode & 0o777))
        return "stop here"

    monkeypatch.setattr(A, "export_bundle", look)
    assert A.run([], doc=first["doc"], build_fn=first["build"]) == 1
    assert seen == ["0o700"] and _empty(first["local_tmp"])


def test_a_failed_export_copies_nothing_and_deletes_the_folder(first, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_EXPORT", "fail")
    rc = A.run([], doc=first["doc"], build_fn=first["build"])
    err = capfd.readouterr().err
    assert rc == 1 and "ee-config export on kirocrew-factory: ee-config: export refused: forge_error" in err
    assert not (first["home"] / "config-args").exists() and _empty(first["local_tmp"])


def _registered(first) -> list[str]:
    return (first["home"] / ".issue-radar-ee" / "factories").read_text().splitlines()


def test_settings_that_cannot_be_read_here_make_no_home_and_name_the_line_for_the_person(first, capfd, monkeypatch) -> None:
    """#515: from an agent's session Kiro Crew refuses the first gateway's dashboard token, so the
    export fails. carrier add reads the settings first: no home, no port, and the line to run in
    the person's own terminal."""
    monkeypatch.setenv("FAKE_EXPORT", "fail")
    before = _registered(first)
    homes_before = sorted(p.name for p in first["home"].iterdir())
    names = lambda: sorted(p.name for p in first["home"].iterdir() if p.name != "export-args")  # noqa: E731 - the stand-in's record
    rc = A.run(["--from", "kirocrew-factory"], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr()
    assert rc == 1 and out.out == ""
    assert out.err.splitlines() == [
        "carrier add: the settings of kirocrew-factory could not be read here: ee-config export on "
        "kirocrew-factory: ee-config: export refused: forge_error. Nothing was made. Run it in your own "
        "terminal, not in a chat:",
        "  carrier add --from kirocrew-factory",
    ]
    assert _registered(first) == before and not (first["home"] / "install-args").exists()
    assert names() == homes_before and _empty(first["local_tmp"])


def test_the_first_line_names_the_home_and_port_and_the_home_made_is_that_one(first, capfd) -> None:
    """#515: carrier add --from names what it will make before it makes it."""
    rc = A.run(["--from", "kirocrew-factory"], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    line = out.out.splitlines()[0]
    new = first["home"] / "kirocrew-factory-2"
    args = (first["home"] / "install-args").read_text().splitlines()
    assert line == f"carrier add: makes {new} on port {args[6]}" and args[:3] == ["factory", "--home", str(new)]
    assert (new / A.ADDED_MARK).read_text().strip() == os.path.realpath(first["first"])


def test_an_empty_added_home_of_the_first_gateway_is_named_and_nothing_is_made(first, capfd, monkeypatch) -> None:
    """#515: an add that stopped at the copy left an added home with no settings; another
    carrier add refuses, names it and prints the lines that fill it, and makes no further home."""
    monkeypatch.setenv("FAKE_CONFIG_RC", "4")   # the first add stops at the copy
    assert A.run([], doc=first["doc"], build_fn=first["build"]) == 4
    capfd.readouterr()
    monkeypatch.delenv("FAKE_CONFIG_RC")
    (first["home"] / "install-args").unlink()
    before = _registered(first)
    rc = A.run(["--from", "kirocrew-factory"], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr()
    assert rc == 1 and out.out == ""
    assert out.err.splitlines() == [
        "carrier add: kirocrew-factory-2 is an added gateway of kirocrew-factory that holds no settings "
        "(an add that stopped at the copy); nothing was made. Fill it in your own terminal:",
        "  carrier config kirocrew-factory export --with-secrets --second-gateway -o <file>",
        "  carrier move apply kirocrew-factory-2 --from <file> --as added",
    ]
    assert _registered(first) == before and not (first["home"] / "install-args").exists()
    assert not (first["home"] / "kirocrew-factory-3").exists()
    # once it holds a binding it is no longer empty, and the next add makes a new home
    data = first["home"] / "kirocrew-factory-2" / "apps" / "issue-radar-ee" / "data"
    (data / "roles.json").write_text(json.dumps({"bindings": {"b": {"project": "g/p"}}}))
    assert A.run(["--from", "kirocrew-factory"], doc=first["doc"], build_fn=first["build"]) == 0, capfd.readouterr().err
    assert (first["home"] / "kirocrew-factory-3").is_dir()


def test_a_failed_apply_still_deletes_the_bundle(first, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_CONFIG_RC", "4")
    rc = A.run([], doc=first["doc"], build_fn=first["build"])
    assert rc == 4 and "install.sh factory config --as added ended with exit 4" in capfd.readouterr().err
    assert _empty(first["local_tmp"])


def test_an_interrupted_add_deletes_the_bundle(first, monkeypatch) -> None:
    def interrupted(prep, home, bundle):
        assert bundle.is_file()
        raise KeyboardInterrupt

    monkeypatch.setattr(A, "apply_and_check", interrupted)
    with pytest.raises(KeyboardInterrupt):
        A.run([], doc=first["doc"], build_fn=first["build"])
    assert _empty(first["local_tmp"])


def test_a_terminated_add_deletes_the_bundle(first, monkeypatch) -> None:
    import signal

    def killed(prep, home, bundle):
        os.kill(os.getpid(), signal.SIGTERM)

    monkeypatch.setattr(A, "apply_and_check", killed)
    with pytest.raises(SystemExit):
        A.run([], doc=first["doc"], build_fn=first["build"])
    assert _empty(first["local_tmp"])


def test_no_first_gateway_or_several_change_nothing(first, capfd) -> None:
    reg = first["home"] / ".issue-radar-ee" / "factories"
    reg.write_text("")
    assert A.run([], doc=first["doc"], build_fn=first["build"]) == 1
    assert "no factory gateway to add one to" in capfd.readouterr().err
    other = first["home"] / "other"
    other.mkdir()
    (other / ".ir-ee-factory").write_text("")
    reg.write_text(f"{first['first']}\t5490\n{other}\t5491\n")
    assert A.run([], doc=first["doc"], build_fn=first["build"]) == 1
    assert "name the first gateway with --from NAME (kirocrew-factory, other)" in capfd.readouterr().err
    T._nothing_done(first)


def test_a_first_gateway_that_does_not_answer_changes_nothing(first, capfd) -> None:
    _script(first["first"] / "bin" / "kirocrew", "#!/bin/sh\nexit 1\n")
    assert A.run([], doc=first["doc"], build_fn=first["build"]) == 1
    assert "the first gateway kirocrew-factory does not answer" in capfd.readouterr().err
    T._nothing_done(first)


def test_a_carrier_that_is_not_a_release_adds_nothing(first, capfd) -> None:
    doc = T.doc_for(first["bare"], first["doc"]["vcs_info"]["commit_id"], "main")
    assert A.run([], doc=doc, build_fn=first["build"]) == 1
    assert capfd.readouterr().err.startswith("carrier add: not_a_release: ")
    T._nothing_done(first)


def test_ssh_that_cannot_start_prints_the_two_lines_and_changes_nothing(first, second, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_SSH_FAIL", "1")
    rc = A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr().out.splitlines()
    assert rc == 1 and out == [
        "carrier add: ssh to p@new-box did not work: Permission denied (publickey,keyboard-interactive).",
        "Run `ssh p@new-box true` in this terminal until it works, then run carrier add again.",
    ]
    assert (second["log"] / "ssh-log").read_text().splitlines() == ["true"]
    assert not (first["home"] / "export-args").exists()
    T._nothing_done(first)


def test_a_one_line_that_fails_there_prints_the_two_lines_and_nothing_leaves(first, second, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_UV_FAIL", "1")
    rc = A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr().out.splitlines()
    host = A.code_host(first["doc"]["url"][len("git+"):])
    assert rc == 1 and out == [
        "carrier add: on p@new-box, uv could not fetch carrier from the code host: "
        "error: Failed to fetch: Permission denied (publickey).",
        f"On p@new-box, check `ssh -T git@{host}` (a certificate may have to be renewed), "
        "then run carrier add again.",
    ]
    assert len((second["log"] / "ssh-log").read_text().splitlines()) == 2
    # #515: the settings were read here first, and the bundle never left this machine.
    assert not (second["log"] / "scp-log").exists() and _empty(first["local_tmp"])


def test_carrier_add_over_ssh_installs_there_and_deletes_the_bundle_on_both_sides(first, second, capfd) -> None:
    rc = A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    remote = second["home"]
    uv = (remote / "uv-args").read_text().splitlines()
    assert uv == ["tool", "install", "--python", "3.12", "--force", f"git+{first['doc']['url'][len('git+'):]}@v0.2.7"
                  "#subdirectory=carrier"]
    new = str(remote / "kirocrew-factory-2")
    assert (remote / "install-args").read_text().splitlines()[:3] == ["factory", "--home", new]
    config = (remote / "config-args").read_text().splitlines()
    assert config[:4] == ["factory", "config", "--home", new] and config[-2:] == ["--as", "added"]
    assert (remote / "config-first-line").read_text().strip() == SECOND_LINE
    assert (remote / "config-mode").read_text().strip() == "600"
    assert Path(config[5]).parent.parent == remote / "tmp"
    assert _empty(remote / "tmp") and _empty(first["local_tmp"])
    assert not (first["home"] / "install-args").exists()   # nothing installed on the first machine
    ssh = (second["log"] / "ssh-log").read_text().splitlines()
    assert ssh[0] == "true" and ssh[1].startswith("uv tool install --python 3.12 --force ")
    assert ssh[2] == "carrier add --make-home" and ssh[-1].startswith("rm -rf ")
    assert out.out.splitlines()[-1] == (f"carrier: kirocrew-factory-2 on port {first['port']} runs "
                                        "v0.2.7; setup check: no problem.")


def test_over_ssh_the_gitlab_hosts_go_to_make_home_there(first, second, capfd) -> None:
    _roles(first, {"a": {"kind": "gitlab", "host": "gitlab.example.com"}})
    assert A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"]) == 0, capfd.readouterr().err
    ssh = (second["log"] / "ssh-log").read_text().splitlines()
    assert ssh[2] == "carrier add --make-home --gitlab-host gitlab.example.com"
    args = (second["home"] / "install-args").read_text().splitlines()
    assert args[args.index("--gitlab-host") + 1] == "gitlab.example.com"


def test_a_failed_apply_there_still_deletes_the_bundle_on_both_sides(first, second, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_CONFIG_RC", "5")
    rc = A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"])
    assert rc == 5, capfd.readouterr().err
    assert _empty(second["home"] / "tmp") and _empty(first["local_tmp"])


def test_a_failed_copy_still_deletes_the_bundle_on_both_sides(first, second, capfd, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(A, "SCP", str(_script(tmp_path / "scp-fails", "#!/bin/sh\necho 'lost connection' >&2\nexit 1\n")))
    rc = A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"])
    assert rc == 1 and "copying the bundle to p@new-box failed: lost connection" in capfd.readouterr().err
    assert _empty(second["home"] / "tmp") and _empty(first["local_tmp"])
    assert not (second["home"] / "config-args").exists()


@pytest.mark.parametrize("args", [["--from"], ["--bogus"], ["a@b", "c@d"], ["--make-home", "a@b"],
                                  ["--gitlab-host", "g.example.com"]])
def test_a_wrong_option_is_usage(first, capfd, args) -> None:
    assert A.run(args, doc=first["doc"], build_fn=first["build"]) == 2
    assert capfd.readouterr().err.startswith("usage: carrier add")
    T._nothing_done(first)


def test_the_console_script_sends_add_here(first, capfd, monkeypatch) -> None:
    from carrier import carried as C

    monkeypatch.setattr(C, "direct_url", lambda: first["doc"])
    monkeypatch.setattr(I, "build", first["build"])
    assert cli.main(["add"]) == 0, capfd.readouterr().err
    assert (first["home"] / "config-args").is_file()


def test_an_ssh_that_cannot_be_started_is_the_refusal_not_a_traceback(first, second, capfd, monkeypatch, tmp_path) -> None:
    """The review of b346361a: a missing ssh raised out of carrier add."""
    monkeypatch.setattr(A, "SSH", str(tmp_path / "no-such-ssh"))
    rc = A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"])
    out = capfd.readouterr().out.splitlines()
    assert rc == 1 and out[0].startswith("carrier add: ssh to p@new-box did not work: no-such-ssh could not be started")
    T._nothing_done(first)


def test_a_copy_that_stalls_still_deletes_the_bundle_on_both_sides(first, second, capfd, monkeypatch) -> None:
    real = subprocess.run

    def stalls(args, *a, **k):
        if args and args[0] == A.SCP:
            raise subprocess.TimeoutExpired(args, k.get("timeout"))
        return real(args, *a, **k)

    monkeypatch.setattr(A.subprocess, "run", stalls)
    rc = A.run(["p@new-box"], doc=first["doc"], build_fn=first["build"])
    err = capfd.readouterr().err
    assert rc == 1 and "copying the bundle to p@new-box failed: scp did not end within 600 s" in err
    assert _empty(second["home"] / "tmp") and _empty(first["local_tmp"])


# ---------------------------------------------------------------- #433: --commit, a stand build


def _at_commit(first, monkeypatch, tmp_path) -> tuple[dict, str]:
    """This carrier as uv installs it at the full sha of the host's commit on main."""
    sha = first["doc"]["vcs_info"]["commit_id"]
    doc = T.doc_for(first["bare"], sha, sha)
    remote_doc = tmp_path / "remote-doc.json"
    if remote_doc.exists():  # the second machine's carrier, installed at the same sha
        remote_doc.write_text(json.dumps(doc))
    return doc, sha


def test_carrier_add_here_with_commit_installs_a_stand_build(first, capfd, monkeypatch, tmp_path) -> None:
    doc, sha = _at_commit(first, monkeypatch, tmp_path)
    rc = A.run(["--commit", sha], doc=doc, build_fn=first["build"])
    assert rc == 0, capfd.readouterr().err
    assert first["build"].calls == [(sha, f"stand-{sha[:12]}")]
    args = (first["home"] / "install-args").read_text().splitlines()
    pkg = first["home"] / ".carrier" / "bundles" / f"stand-{sha[:12]}" / f"kirocrew-factory-{T.C12}"
    assert args[:5] == ["factory", "--home", str(first["home"] / "kirocrew-factory-2"), "--package", str(pkg)]
    assert (first["home"] / "config-args").is_file()


def test_carrier_add_at_a_full_sha_without_commit_is_not_a_release(first, capfd, monkeypatch, tmp_path) -> None:
    doc, sha = _at_commit(first, monkeypatch, tmp_path)
    assert A.run([], doc=doc, build_fn=first["build"]) == 1
    err = capfd.readouterr().err
    assert err.startswith("carrier add: not_a_release: ") and "--commit <full sha>" in err
    T._nothing_done(first)


def test_carrier_add_with_a_commit_off_the_default_branch_is_refused(first, capfd, tmp_path) -> None:
    bare, sha = T.make_host(tmp_path / "branchy", off_branch=True)
    rc = A.run(["--commit", sha], doc=T.doc_for(bare, sha, sha), build_fn=first["build"])
    err = capfd.readouterr().err
    assert rc == 1 and err.startswith("carrier add: not_on_default_branch: "), err
    T._nothing_done(first)


def test_carrier_add_over_ssh_with_commit_names_the_sha_there(first, second, capfd, monkeypatch, tmp_path) -> None:
    doc, sha = _at_commit(first, monkeypatch, tmp_path)
    rc = A.run(["p@new-box", "--commit", sha], doc=doc, build_fn=first["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    remote = second["home"]
    uv = (remote / "uv-args").read_text().splitlines()
    assert uv == ["tool", "install", "--python", "3.12", "--force", f"git+{doc['url'][len('git+'):]}@{sha}#subdirectory=carrier"]
    ssh = (second["log"] / "ssh-log").read_text().splitlines()
    assert ssh[2] == f"carrier add --make-home --commit {sha}"
    assert any(ln.startswith("carrier add --apply ") and ln.endswith(f" --commit {sha}") for ln in ssh), ssh
    pkg = remote / ".carrier" / "bundles" / f"stand-{sha[:12]}" / f"kirocrew-factory-{T.C12}"
    args = (remote / "install-args").read_text().splitlines()
    assert args[3:5] == ["--package", str(pkg)]
    assert (remote / "config-args").is_file()

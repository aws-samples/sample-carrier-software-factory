"""carrier install, step 3 of docs/designs/carrier-by-uv.md, as step 6 of its amendment (#408,
#414) changes it: no carried bundle and no ``--sha256``.

A local bare repository plays the code host: the release tag ``v0.2.7`` on the commit uv resolved.
The bundle folder is made by a stand-in for the fetch and ``assemble.py`` (their own tests are
``test_source.py`` and ``test_assemble.py``): it unpacks a small zip with the layout of
``tools/build_bundle.py``: ``COMMIT``, ``TAG``, ``SHA256SUMS``, ``tools/ee_pin.py`` and the EE zip
under ``ee/``, whose ``install.sh`` is a stand-in that records its arguments and makes a home.
"""

from __future__ import annotations

import hashlib
import http.server
import io
import json
import os
import subprocess
import threading
import zipfile
from pathlib import Path

import pytest

from carrier import carried as C
from carrier import install as I

RELEASE = "v0.2.7"
C12 = "0123456789ab"
NAME = f"kirocrew-factory-{C12}.zip"
EE = "issue-radar-ee-0.1.0"

FAKE_INSTALL = r'''#!/bin/bash
# Records its arguments, then makes the home install.sh factory would make.
printf '%s\n' "$@" > "$HOME/install-args"
env | grep '^KIROCREW_' | sort > "$HOME/install-env" || true  # #490: none of the caller's
echo "${IR_EE_CARRIER-unset}" > "$HOME/install-carrier"  # #728: carrier says it runs the install
home=""; while [ $# -gt 0 ]; do [ "$1" = --home ] && home=$2; shift; done
mkdir -p "$home/apps/issue-radar-ee/data/package" "$home/bin" "$HOME/.issue-radar-ee"
: > "$home/.ir-ee-factory"
echo "${FAKE_TAG:-v0.2.7}" > "$home/apps/issue-radar-ee/data/package/TAG"
printf '#!/bin/sh\n[ "$1" = status ] && exit %s\nexit 2\n' "${FAKE_STATUS:-0}" > "$home/bin/kirocrew"
chmod +x "$home/bin/kirocrew"
printf '%s\t%s\n' "$home" "${FAKE_PORT:-59490}" >> "$HOME/.issue-radar-ee/factories"
exit "${FAKE_INSTALL_RC:-0}"
'''

FAKE_PIN = '''import os, sys
if os.environ.get("FAKE_PIN") == "bad":
    print("EE zip does not match ee.lock:\\n  issue-radar-ee-0.1.0.zip: sha256 is not the pinned one")
    sys.exit(1)
print("EE zip: issue-radar-ee-0.1.0.zip matches ee.lock")
'''

FAKE_EE_CONFIG = r'''#!/bin/bash
[ "$1" = setup-check ] || exit 2
case "${FAKE_SETUP:-ok}" in
  ok) echo '{"ok": true, "problems": [], "warnings": [{"code": "agent_slow"}]}' ;;
  problem) echo '{"ok": false, "problems": [{"code": "forge_unreachable"}, {"code": "no_binding"}], "warnings": []}'; exit 1 ;;
  empty) echo '{"ok": false, "problems": [{"code": "agent_not_ready"}, {"code": "no_binding"}], "warnings": []}'; exit 1 ;;
  empty_and) echo '{"ok": false, "problems": [{"code": "agent_not_ready"}, {"code": "no_binding"}, {"code": "git_missing"}], "warnings": [{"code": "gateway_stopped"}]}'; exit 1 ;;
  behind) echo '{"ok": true, "problems": [], "warnings": [{"code": "factory_copy_behind", "binding": "calc", "where": "team/calc", "copy": "v0.2.6", "release": "v0.2.7", "phrase": "finish the upgrade on team/calc", "detail": "The factory'\''s copy in team/calc is v0.2.6; this gateway runs v0.2.7."}, {"code": "factory_copy_behind", "binding": "old", "where": "team/old", "copy": null, "release": "v0.2.7", "phrase": "finish the upgrade on team/old"}]}' ;;
  added) echo '{"ok": true, "problems": [], "warnings": [], "as_expected": [{"code": "serves_no_repository", "detail": "This gateway merges and triages no repository: each repository'\''s Merging and triage block on that repository'\''s settings page says who does.", "codes": ["merger_not_on_gateway"]}]}' ;;
esac
'''


def _zip(files: dict[str, tuple[bytes, int]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, (data, mode) in files.items():
            info = zipfile.ZipInfo(name)
            info.external_attr = (0o100000 | mode) << 16
            z.writestr(info, data)
    return buf.getvalue()


def make_bundle(path: Path, *, corrupt: bool = False, tag: str = RELEASE) -> Path:
    ee_zip = _zip({f"{EE}/install.sh": (FAKE_INSTALL.encode(), 0o755)})
    root = f"kirocrew-factory-{C12}"
    files = {"COMMIT": (b"0123456789abcdef\n", 0o644), "TAG": (f"{tag}\n".encode(), 0o644),
             "tools/ee_pin.py": (FAKE_PIN.encode(), 0o644), f"ee/{EE}.zip": (ee_zip, 0o644)}
    sums = "".join(f"{hashlib.sha256(d).hexdigest()}  {n}\n" for n, (d, _) in sorted(files.items()))
    if corrupt:
        files["COMMIT"] = (b"something else\n", 0o644)
    files["SHA256SUMS"] = (sums.encode(), 0o644)
    path.write_bytes(_zip({f"{root}/{n}": v for n, v in files.items()}))
    return path


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org", "GIT_CONFIG_GLOBAL": os.devnull}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


def make_host(root: Path, *, off_branch: bool = False) -> tuple[Path, str]:
    """The code host as a bare repository with ``v0.2.7`` (annotated, as the release button makes
    it) on its released commit on ``main``; with *off_branch*, one more commit on ``feature``.
    Returns (its path, the released commit, or the feature commit)."""
    work = root / "work"
    work.mkdir(parents=True)
    git(work, "init", "-q", "-b", "main")
    (work / "README.md").write_text("installer\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "release commit")
    commit = git(work, "rev-parse", "HEAD")
    git(work, "tag", "-a", RELEASE, "-m", f"Release {RELEASE}")
    if off_branch:
        git(work, "checkout", "-q", "-b", "feature")
        (work / "f.txt").write_text("feature\n")
        git(work, "add", ".")
        git(work, "commit", "-q", "-m", "on a feature branch")
        commit = git(work, "rev-parse", "HEAD")
        git(work, "checkout", "-q", "main")
    bare = root / "host.git"
    git(root, "clone", "-q", "--bare", str(work), str(bare))
    return bare, commit


def doc_for(bare: Path, commit: str, revision: str | None = RELEASE) -> dict:
    return {"url": f"git+file://{bare}", "vcs_info": {"vcs": "git", "requested_revision": revision,
            "commit_id": commit}, "subdirectory": "carrier"}


class Builds:
    """A stand-in for :func:`carrier.install.build` (the fetch, then ``assemble``): the bundle
    folder of the check's ``TAG``, unpacked from a small bundle zip; it records each call."""

    def __init__(self, root: Path, *, corrupt: bool = False, fail: Exception | None = None) -> None:
        self.root, self.corrupt, self.fail = root, corrupt, fail
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, src: C.Source, resolved: C.Resolved) -> Path:
        self.calls.append((src.url, resolved.commit, resolved.tag))
        if self.fail is not None:
            raise self.fail
        folder = self.root / f"zip-{len(self.calls)}"
        folder.mkdir(parents=True)
        return I.unpack(make_bundle(folder / NAME, corrupt=self.corrupt, tag=resolved.tag), resolved.tag)


class _Health(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        self.send_response(200 if self.path == "/api/health" else 404)
        self.end_headers()

    def log_message(self, *a) -> None:
        pass


@pytest.fixture()
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    home = tmp_path / "person"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    cfg = tmp_path / "fake-ee-config"
    cfg.write_text(FAKE_EE_CONFIG)
    cfg.chmod(0o755)
    monkeypatch.setenv("IR_EE_CONFIG", str(cfg))
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("FAKE_PORT", str(srv.server_port))
    yield {"root": tmp_path, "home": home, "port": srv.server_port, "build": Builds(tmp_path / "zips")}
    srv.shutdown()


def _nothing_done(m) -> None:
    assert not (m["home"] / "install-args").exists()
    assert not (m["home"] / ".carrier").exists()
    assert m["build"].calls == []


def test_a_release_passes_the_check_and_install_runs_its_command_line(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    target = str(machine["home"] / "kirocrew-factory")
    rc = I.run(["--port", "5999", "--gitlab-host", "gitlab.example.org"], doc=doc_for(bare, commit),
               build_fn=machine["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    assert machine["build"].calls == [(f"file://{bare}", commit, RELEASE)]
    pkg = machine["home"] / ".carrier" / "bundles" / RELEASE / f"kirocrew-factory-{C12}"
    args = (machine["home"] / "install-args").read_text().splitlines()
    assert args == ["factory", "--home", target, "--package", str(pkg), "--port", "5999",
                    "--gitlab-host", "gitlab.example.org"]
    assert (pkg / "ee" / EE / "install.sh").is_file()
    assert f"carrier install: the bundle folder kirocrew-factory-{C12} is {RELEASE}, checked" in out.out
    assert out.out.splitlines()[-2:] == [
        "setup check warning: agent_slow",
        f"carrier: kirocrew-factory on port {machine['port']} runs {RELEASE}; setup check: no problem.",
    ]


def test_install_prints_one_line_per_stage_in_order(machine, capfd) -> None:
    """#684: each stage says it started, so a long fetch does not look like a hung install."""
    bare, commit = make_host(machine["root"])
    target = str(machine["home"] / "kirocrew-factory")
    assert I.run([], doc=doc_for(bare, commit), build_fn=machine["build"]) == 0
    out = capfd.readouterr().out
    stages = [f"carrier install: checking the release of file://{bare}",
              f"carrier install: fetching {RELEASE} ({commit[:12]}) and building its bundle folder; "
              "this can take a few minutes",
              "carrier install: checking the bundle folder's sums and its EE pin",
              f"carrier install: the bundle folder kirocrew-factory-{C12} is {RELEASE}, checked; installing into {target}",
              f"carrier install: checking the factory gateway in {target}"]
    at = [out.index(s) for s in stages]
    assert at == sorted(at), out


@pytest.mark.parametrize("url, shown", [
    ("https://person:glpat-secret@gitlab.example.org/g/r.git", "https://gitlab.example.org/g/r.git"),
    ("https://:secret@gitlab.example.org:8443/g/r.git", "https://gitlab.example.org:8443/g/r.git"),
    ("ssh://git@gitlab.example.org/g/r.git", "ssh://git@gitlab.example.org/g/r.git"),
])
def test_the_release_check_line_never_shows_a_credential(monkeypatch, capfd, url, shown) -> None:
    """#684, review of !730: the address uv recorded can carry user info; the stage line drops it
    as the one line does (#668)."""
    monkeypatch.setattr(C, "check", lambda src, commit=None: C.Resolved("a" * 40, RELEASE))
    doc = {"url": f"git+{url}", "vcs_info": {"vcs": "git", "requested_revision": RELEASE, "commit_id": "a" * 40}}
    got = I.resolve("upgrade", doc=doc)
    assert not isinstance(got, int)
    out = capfd.readouterr().out
    assert out == f"carrier upgrade: checking the release of {shown}\n"
    assert "secret" not in out


def test_the_end_check_of_an_added_gateway_says_its_normal_state_and_no_warning(machine, capfd, monkeypatch) -> None:
    """#518: an added gateway's normal state comes back as `as_expected`: one line, no warning."""
    monkeypatch.setenv("FAKE_SETUP", "added")
    bare, commit = make_host(machine["root"])
    rc = I.run(["--port", "5999"], doc=doc_for(bare, commit), build_fn=machine["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    assert out.out.splitlines()[-2:] == [
        "as expected: This gateway merges and triages no repository: each repository's Merging and triage block on that repository's settings page says who does.",
        f"carrier: kirocrew-factory on port {machine['port']} runs {RELEASE}; setup check: no problem.",
    ]
    assert "setup check warning" not in out.out


def test_a_new_empty_gateway_passes_the_end_check_with_one_sentence(machine, capfd, monkeypatch) -> None:
    """#558: right after the install the gateway has no repository and no Kiro sign-in, by design."""
    monkeypatch.setenv("FAKE_SETUP", "empty")
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    out = capfd.readouterr()
    assert rc == 0, out.out
    assert out.out.splitlines()[-1] == (
        f"carrier: kirocrew-factory on port {machine['port']} runs {RELEASE}; setup check: "
        "The gateway is installed and empty: it has no repository and no Kiro sign-in yet.")
    assert "setup check warning" not in out.out


def test_a_new_gateway_with_one_more_problem_fails_the_end_check(machine, capfd, monkeypatch) -> None:
    """#558: only the empty gateway's own state passes; one more problem ends with 1 as before."""
    monkeypatch.setenv("FAKE_SETUP", "empty_and")
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    out = capfd.readouterr().out.splitlines()
    assert rc == 1, out
    assert out[-1].endswith("setup check: agent_not_ready, no_binding, git_missing"), out
    assert "setup check warning: gateway_stopped" in out


def test_install_passes_nothing_of_the_callers_kiro_crew_to_install_sh(machine, capfd, monkeypatch) -> None:
    """#490: run from a terminal of the person's own Kiro Crew, which exports its home, port, core
    and profile, `install.sh factory` gets none of them."""
    for k, v in {"KIROCREW_PROFILE": "amazon", "KIROCREW_HOME": "/elsewhere", "KIROCREW_PORT": "5476",
                 "KIROCREW_CORE": "/elsewhere-core", "KIROCREW_WORKSPACE": "/ws"}.items():
        monkeypatch.setenv(k, v)
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    assert rc == 0, capfd.readouterr().err
    assert (machine["home"] / "install-env").read_text() == ""


def test_install_tells_install_sh_that_carrier_runs_it(machine, capfd) -> None:
    """#728: `install.sh factory` gets IR_EE_CARRIER=install, so a refusal at the gateway's start
    names `carrier install --home <home>` for the person's own terminal, not the bundle's
    `bash install.sh`."""
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    assert rc == 0, capfd.readouterr().err
    assert (machine["home"] / "install-carrier").read_text() == "install\n"


def test_install_without_a_stand_in_fetches_the_commit_then_assembles_it(machine, monkeypatch) -> None:
    """Section 5, items 2 and 3: the default build is the fetch of the checked commit, then
    ``assemble`` of that source folder with the check's result."""
    from carrier import assemble as A

    seen: list = []
    monkeypatch.setattr(C, "fetch", lambda url, commit: seen.append(("fetch", url, commit)) or machine["root"] / "src")
    monkeypatch.setattr(A, "assemble", lambda src, resolved: seen.append(("assemble", src, resolved)) or Path("x"))
    resolved = C.Resolved("a" * 40, RELEASE)
    assert I.build(C.Source(url="file:///host.git", revision=RELEASE, commit="a" * 40), resolved) == Path("x")
    assert seen == [("fetch", "file:///host.git", "a" * 40), ("assemble", machine["root"] / "src", resolved)]


def test_the_bundle_folder_is_still_checked_on_a_second_install(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    assert I.run(["--home", str(machine["home"] / "f1")], doc=doc_for(bare, commit), build_fn=machine["build"]) == 0
    pkg = machine["home"] / ".carrier" / "bundles" / RELEASE / f"kirocrew-factory-{C12}"
    (pkg / "COMMIT").write_text("changed on disk\n")
    rc = I.run(["--home", str(machine["home"] / "f2")], doc=doc_for(bare, commit), build_fn=machine["build"])
    assert rc == 1 and "does not match its SHA256SUMS (COMMIT)" in capfd.readouterr().err
    assert not (machine["home"] / "f2").exists()


@pytest.mark.parametrize("revision", ["main", "v0.2.7-test.1", "carrier-v0.2.7", f"stand-{C12}", None])
def test_not_a_release_is_refused_names_the_one_line_and_nothing_runs(machine, capfd, revision) -> None:
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit, revision), build_fn=machine["build"])
    err = capfd.readouterr().err
    assert rc == 1 and err.startswith("carrier install: not_a_release: ") and "nothing was changed" in err
    # #668: the line names the repository this carrier was installed from.
    assert f'uv tool install --python 3.12 --force "git+file://{bare}@vX.Y.Z#subdirectory=carrier"' in err
    _nothing_done(machine)


@pytest.mark.parametrize(("url", "named"), [
    ("ssh://git@host.example/g/kirocrew-factory-installer", "git+ssh://git@host.example/g/kirocrew-factory-installer"),
    ("git+ssh://git@host.example:2222/g/r", "git+ssh://git@host.example:2222/g/r"),
    ("https://github.com/o/r", "git+https://github.com/o/r"),
    ("https://name:secret@github.com/o/r", "git+https://github.com/o/r"),
    ("https://token@github.com/o/r", "git+https://github.com/o/r"),
    ("https://:secret@github.com/o/r", "git+https://github.com/o/r"),   # review round 2: empty user name
    ("https://@github.com/o/r", "git+https://github.com/o/r"),
    ("ssh://git:secret@host.example/g/r", "git+ssh://host.example/g/r"),
])
def test_the_one_line_is_built_from_the_address_uv_recorded(url, named) -> None:
    """#668: the refusals' line comes from ``direct_url.json``, on either forge, never with a
    credential uv may have kept."""
    doc = {"url": url, "vcs_info": {"vcs": "git", "commit_id": "0" * 40}, "subdirectory": "carrier"}
    assert C.one_line(doc) == f'uv tool install --python 3.12 --force "{named}@vX.Y.Z#subdirectory=carrier"'


@pytest.mark.parametrize("doc", [
    None, {}, {"url": "file:///w/carrier_cli-0.2.7-py3-none-any.whl", "archive_info": {}},
    {"url": 'https://h/o/r"; rm -rf ~; "', "vcs_info": {"vcs": "git"}},
    {"url": "ftp://h/o/r", "vcs_info": {"vcs": "git"}},
])
def test_with_no_repository_recorded_the_one_line_names_the_published_one(doc) -> None:
    """#668: a source checkout, a wheel file or an address that cannot be printed as it is:
    the static line of the README, at the published repository."""
    assert C.one_line(doc) == C.ONE_LINE == ('uv tool install --python 3.12 --force '
        '"git+https://github.com/aws-samples/sample-carrier-software-factory@vX.Y.Z#subdirectory=carrier"')


def test_no_direct_url_is_not_a_release(machine) -> None:
    with pytest.raises(C.Refused) as e:
        C.source(None)
    assert e.value.code == "not_a_release"


def test_a_wheel_file_is_not_a_release(machine, capfd) -> None:
    doc = {"url": f"file://{machine['root']}/carrier_cli-0.2.7-py3-none-any.whl", "archive_info": {}}
    rc = I.run([], doc=doc, build_fn=machine["build"])
    assert rc == 1 and "carrier install: not_a_release: " in capfd.readouterr().err
    _nothing_done(machine)


def test_a_tag_that_moved_is_refused(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, "f" * 40), build_fn=machine["build"])
    err = capfd.readouterr().err
    assert rc == 1 and f"carrier install: tag_moved: {RELEASE} is on {commit[:12]}" in err
    _nothing_done(machine)


def test_tags_that_cannot_be_read_are_refused(machine, capfd) -> None:
    rc = I.run([], doc=doc_for(machine["root"] / "no-such.git", "f" * 40), build_fn=machine["build"])
    assert rc == 1 and "tag_moved: the tags of " in capfd.readouterr().err
    _nothing_done(machine)


def test_a_fetch_that_fails_installs_nothing(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    build = Builds(machine["root"] / "zips", fail=C.Refused("tag_moved", "the commit could not be fetched"))
    rc = I.run([], doc=doc_for(bare, commit), build_fn=build)
    err = capfd.readouterr().err
    assert rc == 1 and "carrier install: tag_moved: the commit could not be fetched; nothing was installed" in err
    assert not (machine["home"] / "install-args").exists()


def test_a_bundle_folder_that_cannot_be_made_installs_nothing(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    build = Builds(machine["root"] / "zips", fail=I.Failed("build-release.sh failed (exit 1): no uv"))
    rc = I.run([], doc=doc_for(bare, commit), build_fn=build)
    err = capfd.readouterr().err
    assert rc == 1 and "carrier install: build-release.sh failed (exit 1): no uv; nothing was installed" in err
    assert not (machine["home"] / "install-args").exists()


def test_a_bundle_that_does_not_match_its_sha256sums_installs_nothing(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=Builds(machine["root"] / "zips", corrupt=True))
    err = capfd.readouterr().err
    assert rc == 1 and "does not match its SHA256SUMS (COMMIT); nothing was installed" in err
    assert not (machine["home"] / "install-args").exists()


def test_an_ee_zip_that_is_not_the_pinned_one_installs_nothing(machine, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_PIN", "bad")
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    err = capfd.readouterr().err
    assert rc == 1 and "tools/ee_pin.py zip: EE zip does not match ee.lock" in err and "nothing was installed" in err
    assert not (machine["home"] / "install-args").exists()


@pytest.mark.parametrize("env, last", [
    ({"FAKE_STATUS": "1"}, "the gateway does not answer through"),
    ({"FAKE_TAG": "v0.2.6"}, "runs v0.2.6, not v0.2.7, the release of this carrier"),
    ({"FAKE_SETUP": "problem"}, "runs v0.2.7; setup check: forge_unreachable, no_binding"),
])
def test_the_end_check_names_the_first_check_that_failed(machine, capfd, monkeypatch, env, last) -> None:
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    out = capfd.readouterr().out.splitlines()
    assert rc == 1 and out[-1].startswith("carrier: kirocrew-factory on port ") and last in out[-1], out
    # A failed end check changes nothing back: the home stays as install.sh made it.
    assert (machine["home"] / "kirocrew-factory" / ".ir-ee-factory").is_file()


def test_a_gateway_that_does_not_answer_on_its_port_fails_the_end_check(machine, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_PORT", "1")
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    assert rc == 1 and "the gateway does not answer through" in capfd.readouterr().out.splitlines()[-1]


def test_a_failed_install_sh_is_its_own_exit_and_no_end_check(machine, capfd, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_INSTALL_RC", "3")
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit), build_fn=machine["build"])
    out = capfd.readouterr()
    assert rc == 3 and "install.sh factory ended with exit 3" in out.err and "setup check" not in out.out


@pytest.mark.parametrize("args", [["--port", "x"], ["--home"], ["--bogus"], ["--sha256", "0" * 64]])
def test_a_wrong_option_is_usage(machine, capfd, args) -> None:
    """``--sha256`` went with the carried bundle (the amendment, section 11)."""
    assert I.run(args, doc={}, build_fn=machine["build"]) == 2
    assert capfd.readouterr().err.startswith("usage: carrier install")
    _nothing_done(machine)


def test_a_relative_home_is_the_persons_working_directory(machine, capfd, monkeypatch) -> None:
    """Review of !420: install.sh runs from the bundle's EE folder, so the home is made absolute
    first, from the folder the person ran carrier in."""
    bare, commit = make_host(machine["root"])
    work = machine["root"] / "here"
    work.mkdir()
    monkeypatch.chdir(work)
    rc = I.run(["--home", "myfactory"], doc=doc_for(bare, commit), build_fn=machine["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    args = (machine["home"] / "install-args").read_text().splitlines()
    assert args[:3] == ["factory", "--home", str(work / "myfactory")]
    assert (work / "myfactory" / ".ir-ee-factory").is_file()
    assert out.out.splitlines()[-1].startswith("carrier: myfactory on port ")


def test_the_console_script_sends_install_to_the_check_with_its_options(machine, capfd, monkeypatch) -> None:
    """The three verbs no longer ask whether a bundle is carried (the amendment, the row of !416)."""
    from carrier import cli

    bare, commit = make_host(machine["root"])
    monkeypatch.setattr(C, "direct_url", lambda: doc_for(bare, commit))
    monkeypatch.setattr(I, "build", machine["build"])
    target = machine["root"] / "f"
    assert cli.main(["install", "--home", str(target), "--gitlab-host", "g.example"]) == 0, capfd.readouterr().err
    args = (machine["home"] / "install-args").read_text().splitlines()
    assert args[:3] == ["factory", "--home", str(target)] and args[-2:] == ["--gitlab-host", "g.example"]
    # #575: `carrier upgrade` takes no mode word; an old one still works, with a line (test_upgrade.py).
    assert cli.main(["upgrade", "--bogus"]) == 2
    assert "--force" in capfd.readouterr().err


# ---------------------------------------------------------------- section 8: --commit, a stand build


def test_one_commit_of_the_default_branch_installs_as_stand(machine, capfd, monkeypatch) -> None:
    bare, commit = make_host(machine["root"])
    c12 = commit[:12]
    monkeypatch.setenv("FAKE_TAG", f"stand-{c12}")
    rc = I.run(["--commit", commit], doc=doc_for(bare, commit, commit), build_fn=machine["build"])
    out = capfd.readouterr()
    assert rc == 0, out.err
    assert machine["build"].calls == [(f"file://{bare}", commit, f"stand-{c12}")]
    pkg = machine["home"] / ".carrier" / "bundles" / f"stand-{c12}" / f"kirocrew-factory-{C12}"
    args = (machine["home"] / "install-args").read_text().splitlines()
    assert args[:5] == ["factory", "--home", str(machine["home"] / "kirocrew-factory"), "--package", str(pkg)]
    assert out.out.splitlines()[-1] == (f"carrier: kirocrew-factory on port {machine['port']} runs stand-{c12}; "
                                        "setup check: no problem.")


def test_a_commit_off_the_default_branch_is_refused(machine, capfd) -> None:
    bare, commit = make_host(machine["root"], off_branch=True)
    rc = I.run(["--commit", commit], doc=doc_for(bare, commit, commit), build_fn=machine["build"])
    err = capfd.readouterr().err
    assert rc == 1 and err.startswith("carrier install: not_on_default_branch: ") and "main" in err, err
    _nothing_done(machine)


@pytest.mark.parametrize("why", ["short sha", "another commit than uv's"])
def test_commit_refusals_change_nothing(machine, capfd, why) -> None:
    bare, commit = make_host(machine["root"])
    flag = {"short sha": commit[:12], "another commit than uv's": "f" * 40}[why]
    rc = I.run(["--commit", flag], doc=doc_for(bare, commit, commit), build_fn=machine["build"])
    err = capfd.readouterr().err
    assert rc == 1 and err.startswith("carrier install: not_a_release: "), err
    _nothing_done(machine)


def test_install_at_a_full_sha_without_commit_is_not_a_release_and_names_commit(machine, capfd) -> None:
    """#433, item 4: without --commit a carrier installed at a full sha is not_a_release, with the
    line that names --commit."""
    bare, commit = make_host(machine["root"])
    rc = I.run([], doc=doc_for(bare, commit, commit), build_fn=machine["build"])
    err = capfd.readouterr().err
    assert rc == 1 and err.startswith("carrier install: not_a_release: ") and "--commit <full sha>" in err
    _nothing_done(machine)


def test_help_names_the_line_of_the_repository_uv_recorded(monkeypatch, capsys) -> None:
    """#668: ``carrier --help`` prints the one line built from ``direct_url.json``, not the
    published repository's static line, for a carrier installed from another repository."""
    from carrier import cli
    doc = {"url": "git+ssh://git@host.example/g/kirocrew-factory-installer",
           "vcs_info": {"vcs": "git", "commit_id": "0" * 40}, "subdirectory": "carrier"}
    monkeypatch.setattr(C, "direct_url", lambda: doc)
    monkeypatch.setattr(cli, "sync_skills", lambda: None)
    assert cli.main(["--help"]) == 0
    out = capsys.readouterr().out
    assert ('uv tool install --python 3.12 --force '
            '"git+ssh://git@host.example/g/kirocrew-factory-installer@vX.Y.Z#subdirectory=carrier"') in out
    assert C.PUBLISHED not in out

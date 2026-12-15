"""tools/release.py, the release button (#257, step 1 of the release design in !308; the cases of
section 12): against a channel in a local folder and a fake of GitLab's releases API."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import zipfile
from pathlib import Path

import pytest

from harness import ROOT
from test_bundle import CORE_LINE, git, lock_text, make_ee_zip, note

sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_bundle  # noqa: E402
import release  # noqa: E402

REAL = "https://forge.example.invalid/api/v4/projects/1/packages/generic/kirocrew-factory"
NOW = datetime.datetime(2026, 11, 22, 9, 0, tzinfo=datetime.timezone.utc)


def nxt(previous: str = "beta-0.1", change: str = "a change") -> str:
    return note("next", previous).replace("a change", change)


class FakeForge:
    """GitLab's releases: creating one creates its tag, here in the test's repository."""

    def __init__(self, repo: Path, fail: bool = False):
        self.repo, self.fail, self.pages = repo, fail, {}

    def exists(self, tag):
        return tag in self.pages

    def create(self, tag, sha, name, description, links, **extra):
        if self.fail:
            raise OSError("403 Forbidden")
        self.pages[tag] = {"sha": sha, "name": name, "description": description, "links": links, **extra}
        if tag not in git(self.repo, "tag", "--points-at", sha).split():
            git(self.repo, "tag", tag, sha)


class FailingChannel(release.Channel):
    """A local channel whose upload of one file fails."""

    def __init__(self, address, fail_on):
        super().__init__(address)
        self.fail_on = fail_on

    def put(self, version, name, data):
        if name == self.fail_on:
            raise OSError("upload refused")
        super().put(version, name, data)


@pytest.fixture
def rel(tmp_path):
    # EE's source is in the repository, as here (#262): a release carries the EE of its own commit.
    repo = tmp_path / "installer"
    (repo / "apps" / "issue-radar-ee" / "docs" / "modules").mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / "apps" / "issue-radar-ee" / "docs" / "modules" / "merger.md").write_text("# Merger\n")
    (repo / "apps" / "issue-radar-ee" / "install.sh").write_text(f"#!/bin/bash\n{CORE_LINE}\n")
    (repo / "README.md").write_text("hi\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ee")
    ee_commit = git(repo, "rev-parse", "HEAD")
    ee = make_ee_zip(tmp_path, commit=ee_commit)   # the pinned EE, for build_bundle without --own-ee
    ee_repo = repo
    (repo / "ee.lock").write_text(lock_text(ee, commit=ee_commit))
    (repo / "factory.yml").write_text(f"version: 1\nrelease_channel: {REAL}\n")   # #415
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    git(repo, "tag", "beta-0.1")   # it has no note, as on the real project
    (repo / "UPGRADE-NOTE.md").write_text(nxt())
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "two")

    class R:
        pass

    r = R()
    r.repo, r.ee, r.ee_repo, r.tmp = repo, ee, ee_repo, tmp_path
    r.forge = FakeForge(repo)
    r.real = tmp_path / "channel"
    r.rehearsal = tmp_path / "channel-rehearsal"

    def own(sha):
        """The EE zip the pipeline's ee-bundle job builds from *sha*: one per commit, as in CI."""
        where = tmp_path / f"ee-{sha[:12]}"
        if not where.exists():
            where.mkdir()
            make_ee_zip(where, commit=sha)
        return next(where.iterdir())

    def press(kind="minor", rehearsal=False, channel=None, forge=None, ee_zip=None):
        address = r.rehearsal if rehearsal else r.real
        sha = git(repo, "rev-parse", "HEAD")
        return release.release(repo, sha, kind, rehearsal,
                               channel=channel or release.Channel(str(address)), real_address=REAL,
                               forge=forge or r.forge, ee_zip=ee_zip or own(sha), ee_repo=ee_repo,
                               out=tmp_path / "out", now=NOW)

    r.own, r.press = own, press
    return r


def commit_note(r, text: str, msg: str = "note") -> None:
    (r.repo / "UPGRADE-NOTE.md").write_text(text)
    git(r.repo, "commit", "-q", "-am", msg)


# --- 1. the version --------------------------------------------------------------------------

@pytest.mark.parametrize("kind", release.KINDS)
def test_with_no_release_tag_every_button_gives_v0_2_0(kind):
    assert release.next_version(["beta-0.1", "stand-x"], [], kind, False) == "v0.2.0"


@pytest.mark.parametrize("kind,want", [("patch", "v0.3.5"), ("minor", "v0.4.0"), ("major", "v1.0.0")])
def test_the_button_raises_the_part_it_names_of_the_highest_release(kind, want):
    tags = ["v0.2.0", "v0.3.4", "v0.10.0-test.1", "v0.3.10x", "beta-0.1", "v0.3.4-test.2"]
    assert release.next_version(tags, [], kind, False) == want
    assert release.next_version(["v0.2.0", "v0.10.1", "v0.9.9"], [], "patch", False) == "v0.10.2"


def test_a_rehearsal_numbers_its_tries_of_one_version():
    assert release.next_version([], [], "minor", True) == "v0.2.0-test.1"
    tags = ["v0.2.0", "v0.3.0-test.1", "v0.3.0-test.2", "v0.2.1-test.1"]
    assert release.next_version(tags, [], "minor", True) == "v0.3.0-test.3"
    assert release.next_version(tags, [], "patch", True) == "v0.2.1-test.2"


def test_a_commit_with_a_release_tag_keeps_its_version_whatever_the_button():
    for kind in release.KINDS:
        assert release.next_version(["v0.2.0", "v0.3.0"], ["v0.2.0", "v0.2.0-test.1"], kind, False) == "v0.2.0"


def test_an_unknown_button_is_refused():
    with pytest.raises(release.ReleaseError, match="step 1"):
        release.next_version([], [], "huge", False)


def test_the_previous_release_is_the_highest_below_the_version():
    assert release.previous_release(["beta-0.1"], "v0.2.0") == "beta-0.1"
    assert release.previous_release(["v0.2.0", "v0.3.0"], "v0.3.0") == "v0.2.0"
    assert release.previous_release(["v0.2.0", "v0.3.0-test.1"], "v0.3.0-test.2") == "v0.2.0"


# --- the whole press -------------------------------------------------------------------------

def test_a_first_press_releases_v0_2_0_into_the_layout(rel):
    sha = git(rel.repo, "rev-parse", "HEAD")
    index = rel.press("major")
    assert index == {"version": "v0.2.0", "commit": sha, "bundle": f"kirocrew-factory-{sha[:12]}.zip",
                     "sha256": index["sha256"], "kirocrew": "0.12.0", "previous": "beta-0.1",
                     "published": "2026-11-22T09:00:00Z"}
    folder = rel.real / "v0.2.0"
    assert sorted(p.name for p in folder.iterdir()) == ["SHA256SUMS", "UPGRADE-NOTE.md", index["bundle"]]
    data = (folder / index["bundle"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == index["sha256"]
    assert (folder / "SHA256SUMS").read_text() == f"{index['sha256']}  {index['bundle']}\n"
    assert (folder / "UPGRADE-NOTE.md").read_text().startswith("# Upgrade note: v0.2.0\n\nPrevious release: beta-0.1\n")
    assert json.loads((rel.real / "latest" / "latest.json").read_text()) == index
    top = index["bundle"][:-4]
    with zipfile.ZipFile(folder / index["bundle"]) as z:
        assert z.read(f"{top}/TAG") == b"v0.2.0\n"
        assert z.read(f"{top}/CHANNEL") == f"{REAL}\n".encode()
        assert z.read(f"{top}/UPGRADE-NOTE.md").startswith(b"# Upgrade note: next\n")
    page = rel.forge.pages["v0.2.0"]
    assert page["sha"] == sha and page["name"] == "v0.2.0" and index["sha256"] in page["description"]
    assert [ln["name"] for ln in page["links"]] == [index["bundle"], "SHA256SUMS", "UPGRADE-NOTE.md"]
    assert "v0.2.0" in git(rel.repo, "tag", "--points-at", sha).split()


def test_a_second_press_on_a_released_commit_publishes_the_same_version(rel):
    first = rel.press("minor")
    (rel.real / "latest" / "latest.json").unlink()
    pages = dict(rel.forge.pages)
    second = rel.press("major")
    assert second["version"] == "v0.2.0" and second["sha256"] == first["sha256"]
    assert rel.forge.pages == pages   # the page and tag are left as they are
    assert json.loads((rel.real / "latest" / "latest.json").read_text())["version"] == "v0.2.0"


def test_a_press_on_an_older_release_never_takes_the_index_back(rel):
    old = git(rel.repo, "rev-parse", "HEAD")
    rel.press("minor")
    (rel.repo / "README.md").write_text("later\n")
    git(rel.repo, "commit", "-q", "-am", "three")
    commit_note(rel, nxt("v0.2.0"))
    assert rel.press("minor")["version"] == "v0.3.0"
    before = (rel.real / "latest" / "latest.json").read_bytes()
    with pytest.raises(release.ReleaseError, match="step 1: .*v0.2.0, and v0.3.0 is newer"):
        release.release(rel.repo, old, "patch", False, channel=release.Channel(str(rel.real)), real_address=REAL,
                        forge=rel.forge, ee_zip=rel.own(old), ee_repo=rel.ee_repo, out=rel.tmp / "out", now=NOW)
    assert (rel.real / "latest" / "latest.json").read_bytes() == before


def test_the_next_release_needs_its_own_note(rel):
    rel.press("minor")
    (rel.repo / "README.md").write_text("later\n")
    git(rel.repo, "commit", "-q", "-am", "three")
    with pytest.raises(release.ReleaseError, match=r"step 2: .*Previous release: v0\.2\.0"):
        rel.press("patch")
    commit_note(rel, nxt("v0.2.0"))
    assert rel.press("patch")["version"] == "v0.2.1"
    assert rel.press("patch")["previous"] == "v0.2.0"   # pressed again: v0.2.1, not v0.2.2


def test_a_note_unchanged_since_the_previous_release_is_refused(rel):
    git(rel.repo, "tag", "v0.2.0")
    (rel.repo / "README.md").write_text("later\n")
    git(rel.repo, "commit", "-q", "-am", "three")
    commit_note(rel, nxt("v0.2.0"))
    git(rel.repo, "tag", "v0.2.1")
    (rel.repo / "README.md").write_text("even later\n")
    git(rel.repo, "commit", "-q", "-am", "four")
    with pytest.raises(release.ReleaseError, match="note of v0.2.1 unchanged"):
        rel.press("patch")
    assert not rel.real.exists()


@pytest.mark.parametrize("text,why", [
    (note("v0.1.0", "beta-0.1"), "first line is not `# Upgrade note: next`"),
    (nxt("v0.1.0"), "Previous release: beta-0.1"),
    (nxt().replace("- a change\n", ""), "`## What changed` is empty"),
])
def test_a_refused_note_writes_nothing(rel, text, why):
    commit_note(rel, text)
    with pytest.raises(release.ReleaseError, match="step 2") as exc:
        rel.press("minor")
    assert why in str(exc.value) and "merge request" in str(exc.value)
    assert not rel.real.exists() and not rel.forge.pages


def test_an_ee_zip_of_another_commit_writes_nothing(rel):
    # The pinned EE, or any zip not built from the commit pressed: refused before anything is written.
    with pytest.raises(release.ReleaseError, match=r"step 3: .*built from .*, not from the commit"):
        rel.press("minor", ee_zip=rel.ee)
    assert not rel.real.exists() and not rel.forge.pages


def test_a_release_with_the_pin_behind_carries_the_ee_of_its_own_commit(rel):
    """#262, the "Done when" of step 6: ee.lock is behind the EE source, and the press is green."""
    (rel.repo / "apps" / "issue-radar-ee" / "app.py").write_text("x = 2\n")
    git(rel.repo, "add", "-A")
    git(rel.repo, "commit", "-q", "-m", "ee changes after the pin")
    sha = git(rel.repo, "rev-parse", "HEAD")
    with pytest.raises(SystemExit, match=r"commit\(s\) after it change apps/issue-radar-ee/"):
        build_bundle.build(rel.repo, rel.ee, rel.repo, "HEAD", rel.tmp / "pin-out", tag="beta-0.1")
    index = rel.press("minor")
    assert index["version"] == "v0.2.0" and index["commit"] == sha and index["kirocrew"] == "0.12.0"
    top = index["bundle"][:-4]
    own = rel.own(sha)
    with zipfile.ZipFile(rel.real / "v0.2.0" / index["bundle"]) as z:
        lock = z.read(f"{top}/ee.lock").decode()
        assert z.read(f"{top}/ee/{own.name}") == own.read_bytes()
    assert f"commit={sha}\n" in lock and f"sha256={hashlib.sha256(own.read_bytes()).hexdigest()}\n" in lock
    assert git(rel.repo, "status", "--porcelain") == ""   # nothing committed or changed in the copy


@pytest.mark.parametrize("fail_on", ["kirocrew-factory-", "SHA256SUMS", "UPGRADE-NOTE.md"])
def test_a_failed_upload_leaves_no_index_and_the_next_press_takes_the_same_version(rel, fail_on):
    name = f"kirocrew-factory-{git(rel.repo, 'rev-parse', 'HEAD')[:12]}.zip" if fail_on.endswith("-") else fail_on
    with pytest.raises(release.ReleaseError, match="step 5"):
        rel.press("minor", channel=FailingChannel(str(rel.real), name))
    assert not (rel.real / "latest").exists() and not rel.forge.pages
    assert git(rel.repo, "tag", "--list", "v*") == ""   # the job's own tag died with it
    assert rel.press("minor")["version"] == "v0.2.0"


def test_a_failed_release_page_leaves_no_index_and_no_tag(rel):
    with pytest.raises(release.ReleaseError, match="step 6: .*403 Forbidden"):
        rel.press("minor", forge=FakeForge(rel.repo, fail=True))
    assert not (rel.real / "latest").exists()
    assert git(rel.repo, "tag", "--list", "v*") == ""
    assert rel.press("patch")["version"] == "v0.2.0"


def test_a_failed_index_leaves_the_tag_and_a_second_press_finishes(rel):
    with pytest.raises(release.ReleaseError, match="step 7: .*press the same button again"):
        rel.press("minor", channel=FailingChannel(str(rel.real), "latest.json"))
    assert not (rel.real / "latest").exists() and "v0.2.0" in rel.forge.pages
    assert rel.press("patch")["version"] == "v0.2.0"
    assert json.loads((rel.real / "latest" / "latest.json").read_text())["version"] == "v0.2.0"


def test_a_rehearsal_never_writes_the_real_channel(rel):
    index = rel.press("minor", rehearsal=True)
    assert index["version"] == "v0.2.0-test.1" and index["previous"] == "beta-0.1"
    assert not rel.real.exists()
    assert json.loads((rel.rehearsal / "latest" / "latest.json").read_text()) == index
    with zipfile.ZipFile(rel.rehearsal / index["version"] / index["bundle"]) as z:
        assert z.read(f"{index['bundle'][:-4]}/CHANNEL") == f"{REAL}\n".encode()
    assert rel.forge.pages["v0.2.0-test.1"]["name"] == "Rehearsal v0.2.0-test.1"
    assert rel.press("minor", rehearsal=True)["version"] == "v0.2.0-test.2"
    assert rel.press("minor")["version"] == "v0.2.0"   # the real press after the rehearsals
    assert json.loads((rel.real / "latest" / "latest.json").read_text())["previous"] == "beta-0.1"


# --- 8. the proof and `verify` ---------------------------------------------------------------

def test_verify_prints_the_version_and_refuses_a_bundle_that_is_not_the_index(rel, capsys):
    index = rel.press("minor", rehearsal=True)
    capsys.readouterr()
    assert release.main(["verify", "--channel", str(rel.rehearsal)], env={}) == 0
    assert capsys.readouterr().out.startswith("v0.2.0-test.1 ")
    bundle = rel.rehearsal / index["version"] / index["bundle"]
    bundle.write_bytes(bundle.read_bytes() + b"x")
    assert release.main(["verify", "--channel", str(rel.rehearsal)], env={}) == 1
    assert "step 8" in capsys.readouterr().err
    with pytest.raises(release.ReleaseError, match="step 8: the bundle"):
        release.verify(release.Channel(str(rel.rehearsal)))


def test_a_redirect_is_refused_and_the_token_goes_nowhere_else():
    import http.server
    import threading

    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("JOB-TOKEN")))
            if self.path.startswith("/channel/"):
                self.send_response(302)
                self.send_header("Location", "/elsewhere/latest.json")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        channel = release.Channel(f"http://127.0.0.1:{server.server_port}/channel", {"JOB-TOKEN": "t0k3n"})
        with pytest.raises(release.ReleaseError, match="step 8: the index cannot be read back: HTTP 302"):
            release.verify(channel)
    finally:
        server.shutdown()
        server.server_close()
    assert seen == [("/channel/latest/latest.json", "t0k3n")]


def test_the_package_and_releases_apis_get_the_requests_gitlab_documents():
    """Channel.put/get and Forge.exists/create against a local stand-in for GitLab's API."""
    import http.server
    import threading

    seen, store, pages = [], {}, {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def _answer(self, code, body=b""):
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))

        def do_PUT(self):
            seen.append(("PUT", self.path, self.headers.get("JOB-TOKEN")))
            store[self.path] = self._body()
            self._answer(201, b"{}")

        def do_GET(self):
            seen.append(("GET", self.path, self.headers.get("JOB-TOKEN")))
            if self.path in store:
                return self._answer(200, store[self.path])
            if self.path.startswith("/api/v4/projects/7/releases/"):
                tag = urllib.parse.unquote(self.path.rsplit("/", 1)[1])
                return self._answer(200, b"{}") if tag in pages else self._answer(404, b'{"message":"404 Not Found"}')
            self._answer(404)

        def do_POST(self):
            seen.append(("POST", self.path, self.headers.get("JOB-TOKEN")))
            assert self.headers.get("Content-Type") == "application/json"
            body = json.loads(self._body())
            pages[body["tag_name"]] = body
            self._answer(201, b"{}")

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        api = f"http://127.0.0.1:{server.server_port}/api/v4"
        head = {"JOB-TOKEN": "t0k3n"}
        channel = release.Channel(f"{api}/projects/7/packages/generic/kirocrew-factory", head)
        channel.put("v0.2.0-test.1", "SHA256SUMS", b"x  y\n")
        assert channel.get("v0.2.0-test.1", "SHA256SUMS") == b"x  y\n"
        forge = release.Forge(api, "7", head)
        assert forge.exists("v0.2.0") is False
        forge.create("v0.2.0", "a" * 40, "v0.2.0", "the note", [{"name": "b.zip", "url": "u", "link_type": "package"}])
        assert forge.exists("v0.2.0") is True
        with pytest.raises(urllib.error.HTTPError):
            channel.get("v9.9.9", "missing")
    finally:
        server.shutdown()
        server.server_close()
    assert pages["v0.2.0"] == {"tag_name": "v0.2.0", "ref": "a" * 40, "name": "v0.2.0", "description": "the note",
                               "assets": {"links": [{"name": "b.zip", "url": "u", "link_type": "package"}]}}
    pkg = "/api/v4/projects/7/packages/generic/kirocrew-factory"
    assert seen == [("PUT", f"{pkg}/v0.2.0-test.1/SHA256SUMS", "t0k3n"), ("GET", f"{pkg}/v0.2.0-test.1/SHA256SUMS", "t0k3n"),
                    ("GET", "/api/v4/projects/7/releases/v0.2.0", "t0k3n"), ("POST", "/api/v4/projects/7/releases", "t0k3n"),
                    ("GET", "/api/v4/projects/7/releases/v0.2.0", "t0k3n"), ("GET", f"{pkg}/v9.9.9/missing", "t0k3n")]


def test_verify_of_a_channel_without_an_index_fails(tmp_path):
    with pytest.raises(release.ReleaseError, match="step 8: the index"):
        release.verify(release.Channel(str(tmp_path)))


# --- the command ------------------------------------------------------------------------------

def test_run_outside_the_pipeline_is_refused(rel, capsys):
    argv = ["run", "--kind", "minor", "--ee-zip", str(rel.ee)]
    assert release.main(argv, env={}) == 1
    assert "CI_JOB_TOKEN" in capsys.readouterr().err
    env = {"CI_JOB_TOKEN": "t0k3n-not-printed", "CI_COMMIT_SHA": git(rel.repo, "rev-parse", "HEAD"),
           "CI_API_V4_URL": "http://plain.example.invalid/api/v4", "CI_PROJECT_ID": "1"}
    assert release.main(argv, env=env) == 1
    err = capsys.readouterr().err
    assert "CI_API_V4_URL" in err and "t0k3n" not in err


def test_the_addresses_come_from_the_pipeline():
    env = {"CI_API_V4_URL": "https://forge.example.invalid/api/v4", "CI_PROJECT_ID": "1"}
    assert release.channel_address(env, release.PACKAGE) == REAL
    assert release.channel_address(env, release.REHEARSAL_PACKAGE) == REAL + "-rehearsal"


def test_the_token_goes_in_a_header_only():
    assert release._token_headers({"CI_JOB_TOKEN": "a", "GITLAB_TOKEN": "b"}) == {"JOB-TOKEN": "a"}
    assert release._token_headers({"GITLAB_TOKEN": "b"}) == {"PRIVATE-TOKEN": "b"}
    assert release._token_headers({}) == {}


# --- build_bundle --tag and --channel --------------------------------------------------------

def test_build_takes_the_tag_it_is_given_and_writes_the_channel(rel):
    git(rel.repo, "tag", "stand-x")
    git(rel.repo, "tag", "v0.2.0")
    target, _ = build_bundle.build(rel.repo, rel.ee, rel.ee_repo, "HEAD", rel.tmp / "out", tag="stand-x",
                                   channel=REAL + "/")
    with zipfile.ZipFile(target) as z:
        top = target.name[:-4]
        assert z.read(f"{top}/TAG") == b"stand-x\n" and z.read(f"{top}/CHANNEL") == f"{REAL}\n".encode()
    plain, _ = build_bundle.build(rel.repo, rel.ee, rel.ee_repo, "HEAD", rel.tmp / "out2")
    with zipfile.ZipFile(plain) as z:
        assert z.read(f"{plain.name[:-4]}/TAG") == b"v0.2.0\n"
        assert f"{plain.name[:-4]}/CHANNEL" not in z.namelist()


@pytest.mark.parametrize("tag,channel,why", [
    ("v9.9.9", None, "does not point at"),
    (None, "file:///etc", r"not one http\(s\) address"),
    (None, "https://a.invalid/x\nhttps://b.invalid", r"not one http\(s\) address"),
])
def test_build_refuses_a_tag_off_the_commit_or_a_channel_that_is_not_one_address(rel, tag, channel, why):
    git(rel.repo, "tag", "v0.2.0")
    with pytest.raises(SystemExit, match=why):
        build_bundle.build(rel.repo, rel.ee, rel.ee_repo, "HEAD", rel.tmp / "out", tag=tag, channel=channel)
    assert not (rel.tmp / "out").exists()


def test_build_refuses_a_tree_that_has_channel(rel):
    (rel.repo / "CHANNEL").write_text("x\n")
    git(rel.repo, "add", "CHANNEL")
    git(rel.repo, "commit", "-q", "-m", "channel")
    git(rel.repo, "tag", "v0.2.0")
    with pytest.raises(SystemExit, match="the bundle adds"):
        build_bundle.build(rel.repo, rel.ee, rel.ee_repo, "HEAD", rel.tmp / "out")


def test_build_cli_takes_tag_and_channel(rel):
    git(rel.repo, "tag", "v0.2.0")
    assert build_bundle.main(["--ee-zip", str(rel.ee), "--ee-repo", str(rel.ee_repo), "--repo", str(rel.repo),
                              "--out", str(rel.tmp / "out"), "--tag", "v0.2.0", "--channel", REAL]) == 0


# --- the jobs ----------------------------------------------------------------------------------

def test_the_button_is_two_manual_jobs_of_the_default_branch_after_its_checks():
    yaml = pytest.importorskip("yaml")

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!reference", lambda loader, node: loader.construct_sequence(node))
    text = Path(ROOT, ".gitlab-ci.yml").read_text(encoding="utf-8")
    ci = yaml.load(text, Loader=Loader)
    base = ci[".release"]
    assert base["parallel"]["matrix"] == [{"KIND": list(release.KINDS)}]
    assert base["rules"][-1] == {"if": "$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH", "when": "manual"}
    assert all("merge_request" not in (r.get("if") or "") for r in base["rules"])
    names = [n if isinstance(n, str) else n["job"] for n in base["needs"]]
    assert names == ["test", "ee-install", "ee-backend", "ee-ui", "ee-bundle"]
    assert base["interruptible"] is False and base["resource_group"] and base["allow_failure"] is True
    assert base["variables"]["GIT_DEPTH"] == "0"
    for name, flag in (("release", False), ("release-rehearsal", True)):
        job = ci[name]
        assert job["extends"] == ".release"
        script = "\n".join(job["script"])
        assert "tools/release.py run" in script and ("--rehearsal" in script) is flag
        assert '--ee-zip "$(ls dist/ee-head/issue-radar-ee-*.zip)"' in script   # the EE of its own commit (#262)
        assert "git push" not in script and "TOKEN" not in script
    assert "beta/v0.2" not in text   # the default branch is named by $CI_DEFAULT_BRANCH only
    # the jobs run release.py with a Maintainer's job token: a person approves every change to it
    sys.path.insert(0, os.path.join(ROOT, "factory"))
    from fcore import match_any
    gates = yaml.safe_load(Path(ROOT, "factory.yml").read_text(encoding="utf-8"))["gate_paths"]
    assert match_any("tools/release.py", gates)


def test_run_in_the_pipeline_releases_its_commit_into_the_package_of_the_project(rel, monkeypatch, capsys):
    got = {}

    def fake(repo, sha, kind, rehearsal, **kw):
        got.update(repo=repo, sha=sha, kind=kind, rehearsal=rehearsal, **kw)
        return {"version": "v0.2.0-test.1"}

    monkeypatch.setattr(release, "release", fake)
    sha = git(rel.repo, "rev-parse", "HEAD")
    env = {"CI_JOB_TOKEN": "t0k3n", "CI_COMMIT_SHA": sha, "CI_PROJECT_DIR": str(rel.repo),
           "CI_API_V4_URL": "https://forge.example.invalid/api/v4", "CI_PROJECT_ID": "1"}
    argv = ["run", "--kind", "minor", "--rehearsal", "--ee-zip", str(rel.ee), "--out", str(rel.tmp / "o")]
    assert release.main(argv, env=env) == 0
    assert (got["repo"], got["sha"], got["kind"], got["rehearsal"]) == (rel.repo, sha, "minor", True)
    assert got["channel"].address == REAL + "-rehearsal" and got["real_address"] == REAL
    assert got["channel"].headers == {"JOB-TOKEN": "t0k3n"} and got["forge"].headers == {"JOB-TOKEN": "t0k3n"}
    assert got["forge"].base == "https://forge.example.invalid/api/v4/projects/1"
    assert (got["ee_zip"], got["ee_repo"], got["out"]) == (rel.ee, rel.repo, rel.tmp / "o")
    out = capsys.readouterr()
    assert "released v0.2.0-test.1" in out.out and "t0k3n" not in out.out + out.err


# --- the channel's committed line (#415, decision O5 of carrier-by-uv.md) ---------------------

@pytest.mark.parametrize("text,why", [
    (f"version: 1\nrelease_channel: {REAL}-rehearsal\n", f"is {REAL}-rehearsal, not the pipeline's channel {REAL}"),
    ("version: 1\nrelease_channel: https://other.example.invalid/api/v4/projects/2/packages/generic/kirocrew-factory\n",
     "not the pipeline's channel"),
    ("version: 1\n", "has no line release_channel: <address>"),
])
def test_a_committed_channel_line_that_is_not_the_pipeline_s_refuses_the_release(rel, text, why):
    (rel.repo / "factory.yml").write_text(text)
    git(rel.repo, "commit", "-q", "-am", "another channel")
    with pytest.raises(release.ReleaseError) as e:
        rel.press()
    assert e.value.step == 4 and why in str(e.value) and "factory.yml" in str(e.value)
    assert not rel.real.exists() and rel.forge.pages == {}
    assert git(rel.repo, "tag", "--list").split() == ["beta-0.1"]   # no tag, not even in this copy


def test_the_committed_line_is_read_as_one_address():
    assert release.committed_channel(f"version: 1\nrelease_channel: {REAL}  # the channel\n") == REAL
    assert release.committed_channel(f'release_channel: "{REAL}"\n') == REAL
    assert release.committed_channel(f"forge:\n  release_channel: {REAL}\n") is None   # top level only
    assert release.committed_channel("release_channel:\n") is None


NO_CHANNEL = ("factory.yml has no top-level release_channel line (a copy without a release channel, "
              "such as the GitHub one): nothing to check")


def _check_channel_line(text: str) -> None:
    """The line names the code host, so the check reads the host from factory.yml too (#265). A text
    with no top-level key ``release_channel`` is skipped with NO_CHANNEL (#716): such a copy is valid and
    gets no ``CHANNEL`` in its bundle. A key that is there but is not one address fails."""
    import yaml

    doc = yaml.safe_load(text) or {}
    if "release_channel" not in doc:
        pytest.skip(NO_CHANNEL)
    line, url = release.committed_channel(text), doc["forge"]["url"]
    assert line is not None, "factory.yml has a release_channel key that is not one address"
    project = line.removeprefix(f"{url}/api/v4/projects/").removesuffix(f"/packages/generic/{release.PACKAGE}")
    assert project.isdigit()
    env = {"CI_API_V4_URL": f"{url}/api/v4", "CI_PROJECT_ID": project}
    assert line == release.channel_address(env, release.PACKAGE) == doc["release_channel"]


def test_this_repository_s_line_is_a_channel_of_its_code_host():
    _check_channel_line(Path(ROOT, "factory.yml").read_text(encoding="utf-8"))


def test_the_channel_check_skips_a_tree_without_the_line_and_fails_an_unreadable_one():
    """#716: no key skips with its reason; an empty or unreadable value fails; a channel of the code host
    passes. A fixed text, so the test checks all three on any copy of this repository."""
    host = "https://gitlab.example.com"
    without = f"version: 1\nforge:\n  kind: gitlab\n  url: {host}\n"
    text = without + f"release_channel: {host}/api/v4/projects/42/packages/generic/{release.PACKAGE}\n"
    with pytest.raises(pytest.skip.Exception, match="no top-level release_channel line"):
        _check_channel_line(without)
    for bad in ("release_channel:\n", "release_channel: two words\n"):
        with pytest.raises(AssertionError):
            _check_channel_line(without + "\n" + bad)
    _check_channel_line(text)


# --- 6. the tag: the release tag only (the amendment of carrier-by-uv.md in #408) ------------

@pytest.mark.parametrize("rehearsal,version", [(False, "v0.2.0"), (True, "v0.2.0-test.1")])
def test_the_release_tag_has_no_message_and_no_carrier_tag_is_made(rel, rehearsal, version, capsys):
    index = rel.press(rehearsal=rehearsal)
    assert index["version"] == version
    assert set(rel.forge.pages[version]) == {"sha", "name", "description", "links"}   # no tag_message
    tags = git(rel.repo, "tag", "--list").split()
    assert sorted(tags) == ["beta-0.1", version] and not [t for t in tags if t.startswith("carrier-")]
    assert "carrier" not in capsys.readouterr().out
    assert not hasattr(release, "CarrierHost") and not hasattr(release, "CARRIER_TOKEN")

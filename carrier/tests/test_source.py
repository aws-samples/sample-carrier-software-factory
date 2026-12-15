"""The check and the fetch, step 4 of the amendment of docs/designs/carrier-by-uv.md (#408, #412).

A local bare repository (``git+file://``) plays the code host: ``main`` with the release tag
``v0.2.9`` (annotated, as the release button makes it) on its last commit, and a ``feature``
branch with one commit off it.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from carrier import carried as C

RELEASE = "v0.2.9"


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org", "GIT_CONFIG_GLOBAL": os.devnull}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Made once: no test writes to the host, and each git call is slow on some machines."""
    tmp_path = tmp_path_factory.mktemp("host")
    work = tmp_path / "work"
    work.mkdir()
    git(work, "init", "-q", "-b", "main")
    (work / "README.md").write_text("installer\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "first")
    first = git(work, "rev-parse", "HEAD")
    (work / "app.txt").write_text("the release\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "the release")
    released = git(work, "rev-parse", "HEAD")
    git(work, "tag", "-a", RELEASE, "-m", f"Release {RELEASE}")
    git(work, "checkout", "-q", "-b", "feature")
    (work / "f.txt").write_text("feature\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "on a feature branch")
    feature = git(work, "rev-parse", "HEAD")
    git(work, "checkout", "-q", "main")
    bare = tmp_path / "host.git"
    git(tmp_path, "clone", "-q", "--bare", str(work), str(bare))
    return {"url": f"file://{bare}", "first": first, "released": released, "feature": feature,
            "bare": bare, "work": work}


@pytest.fixture()
def host(repo: dict, tmp_path: Path) -> dict:
    return {**repo, "root": tmp_path / "carrier-src"}


def src(h: dict, revision: str | None, commit: str) -> C.Source:
    return C.source({"url": f"git+{h['url']}", "vcs_info": {"vcs": "git", "requested_revision": revision,
                     "commit_id": commit}, "subdirectory": "carrier"})


def refused(code: str, fn, *a, **k) -> str:
    with pytest.raises(C.Refused) as e:
        fn(*a, **k)
    assert e.value.code == code, e.value
    return e.value.text


# ---------------------------------------------------------------- the check (section 3, item 1)


def test_a_release_tag_on_the_resolved_commit_passes(host) -> None:
    r = C.check(src(host, RELEASE, host["released"]))
    assert r == C.Resolved(host["released"], RELEASE)


@pytest.mark.parametrize("revision", ["main", "carrier-v0.2.9", "v0.2.9-test.1", None])
def test_anything_but_a_release_tag_is_not_a_release(host, revision) -> None:
    refused("not_a_release", C.check, src(host, revision, host["released"]))


def test_a_wheel_file_is_not_a_release(host) -> None:
    s = C.source({"url": "file:///tmp/carrier_cli-0.2.9-py3-none-any.whl"})
    refused("not_a_release", C.check, s)


def test_a_tag_that_moved_is_tag_moved(host) -> None:
    """uv resolved the tag to one commit; the code host now shows it on another."""
    text = refused("tag_moved", C.check, src(host, RELEASE, host["first"]))
    assert host["released"][:12] in text and host["first"][:12] in text


def test_a_tag_the_host_does_not_have_is_tag_moved(host) -> None:
    refused("tag_moved", C.check, src(host, "v9.9.9", host["released"]))


def test_one_commit_of_the_default_branch_passes_with_its_stand_tag(host) -> None:
    sha = host["first"]
    r = C.check(src(host, sha, sha), commit=sha)
    assert r == C.Resolved(sha, f"stand-{sha[:12]}")


def test_one_commit_off_the_default_branch_is_refused(host) -> None:
    sha = host["feature"]
    text = refused("not_on_default_branch", C.check, src(host, sha, sha), commit=sha)
    assert "main" in text


@pytest.mark.parametrize("why", ["short sha", "another commit"])
def test_commit_refusals(host, why) -> None:
    sha = host["first"]
    flag = sha[:12] if why == "short sha" else host["released"]
    refused("not_a_release", C.check, src(host, sha, sha), commit=flag)


# ---------------------------------------------------------------- the fetch (section 3, item 2)


def test_the_fetch_gives_a_folder_whose_head_is_the_commit(host) -> None:
    folder = C.fetch(host["url"], host["released"], root=host["root"])
    assert folder == host["root"] / host["released"]
    assert git(folder, "rev-parse", "HEAD") == host["released"]
    assert (folder / "app.txt").read_text() == "the release\n"
    assert [p.name for p in host["root"].iterdir()] == [host["released"]]  # no half-made folder left


def test_an_unchanged_folder_is_used_again(host) -> None:
    folder = C.fetch(host["url"], host["released"], root=host["root"])
    marker = folder / ".git" / "carrier-kept"
    marker.write_text("kept\n")  # inside .git: not a file of the tree, so the folder is unchanged
    assert C.fetch(host["url"], host["released"], root=host["root"]) == folder
    assert marker.exists()


@pytest.mark.parametrize("change", ["edited", "added", "deleted"])
def test_a_changed_folder_is_made_again(host, change) -> None:
    folder = C.fetch(host["url"], host["released"], root=host["root"])
    marker = folder / ".git" / "carrier-kept"
    marker.write_text("kept\n")
    {"edited": lambda: (folder / "app.txt").write_text("changed on disk\n"),
     "added": lambda: (folder / "extra.txt").write_text("not in the commit\n"),
     "deleted": lambda: (folder / "app.txt").unlink()}[change]()
    again = C.fetch(host["url"], host["released"], root=host["root"])
    assert again == folder and not marker.exists()
    assert (again / "app.txt").read_text() == "the release\n" and not (again / "extra.txt").exists()
    assert git(again, "rev-parse", "HEAD") == host["released"]


def test_a_commit_the_host_does_not_have_leaves_no_folder(host) -> None:
    refused("tag_moved", C.fetch, host["url"], "0" * 40, root=host["root"])
    assert list(host["root"].iterdir()) == []

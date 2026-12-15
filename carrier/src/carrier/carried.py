"""The check before anything is installed, and the fetch (sections 3 and 4 of the amendment of
``docs/designs/carrier-by-uv.md``, #408, steps 4 and 6).

``carrier`` is installed by uv from the repository itself, at the release tag ``vX.Y.Z``
(the one line). :func:`check` refuses, and changes nothing, when:

- ``not_a_release``: the revision uv installed is not ``vX.Y.Z`` (a branch, a short sha, a
  rehearsal ``-test.N``, a local path or a wheel file), or uv wrote no commit;
- ``tag_moved``: the code host shows ``vX.Y.Z`` on another commit than the one uv resolved.

With ``--commit <full sha>`` (section 8) the build is a stand's: that commit must be the one uv
resolved, and ``not_on_default_branch`` holds when it is not on the code host's default branch.

:func:`fetch` then gets that commit's tree into the source folder ``~/.carrier/src/<commit>``,
which ``carrier.assemble`` makes the bundle folder from.

Standard library and the ``git`` command only. ``git`` reaches the code host over ssh with the
person's own key, as uv did when it installed this ``carrier``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

DIST = "carrier-cli"
RELEASE_TAG = re.compile(r"^v\d+\.\d+\.\d+$")
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
#: The address of the project's published repository (#668): the one address of the project the
#: tree may name, and the one a reader on either forge can reach once it is public.
PUBLISHED = "https://github.com/aws-samples/sample-carrier-software-factory"


def one_line_for(url: str) -> str:
    """The one line (section 3) at the release tag ``vX.Y.Z``, from the repository at *url*."""
    return f'uv tool install --python 3.12 --force "git+{url}@vX.Y.Z#subdirectory=carrier"'


#: The one line of a source checkout, which has no ``direct_url.json``; the README, the guide
#: pages and the setup skill carry the same text.
ONE_LINE = one_line_for(PUBLISHED)


class Refused(Exception):
    """A check failed; ``code`` is the refusal's name, the text says what to do."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(f"{code}: {text}")
        self.code = code
        self.text = text


@dataclass(frozen=True)
class Source:
    """Where this carrier came from, as uv wrote it in ``direct_url.json`` (PEP 610)."""

    url: str
    revision: str | None = None
    commit: str | None = None
    is_file: bool = False


def direct_url() -> dict | None:
    """This package's ``direct_url.json``, or None when it has none (a source checkout)."""
    try:
        text = metadata.distribution(DIST).read_text("direct_url.json")
    except metadata.PackageNotFoundError:
        return None
    return json.loads(text) if text else None


def one_line(doc: dict | None) -> str:
    """The one line the refusals name (#668): built from the repository this carrier was installed
    from, as uv recorded it in *doc* (its ``direct_url.json``), so it is right on either forge.
    :data:`ONE_LINE` when *doc* names no repository (a source checkout, a wheel file)."""
    url = doc.get("url") if isinstance(doc, dict) else None
    if not isinstance(url, str) or not isinstance(doc.get("vcs_info"), dict):
        return ONE_LINE
    url = url[len("git+"):] if url.startswith("git+") else url
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http", "ssh", "file") or any(c in url for c in '"\\\n `$'):
        return ONE_LINE
    return one_line_for(without_credential(url))


def without_credential(url: str) -> str:
    """*url* as it may be shown (#668, #684). Never a credential: any user info but ssh's bare
    ``git@`` goes, an empty user name with a password (``https://:secret@host``) included."""
    parts = urlsplit(url)
    if "@" in parts.netloc and (parts.password is not None or parts.username != "git"):
        parts = parts._replace(netloc=(parts.hostname or "") + (f":{parts.port}" if parts.port else ""))
    return urlunsplit(parts)


def source(doc: dict | None) -> Source:
    """The :class:`Source` of a ``direct_url.json`` document."""
    if not doc or not isinstance(doc.get("url"), str):
        raise Refused("not_a_release", "this carrier was not installed by uv from a release tag "
                      "(no direct_url.json); get it with the one line at a release tag vX.Y.Z")
    url = doc["url"]
    vcs = doc.get("vcs_info")
    if isinstance(vcs, dict):
        return Source(url=url[len("git+"):] if url.startswith("git+") else url,
                      revision=vcs.get("requested_revision"), commit=vcs.get("commit_id"))
    if url.startswith("file:") and url.endswith(".whl"):
        return Source(url=url, is_file=True)
    raise Refused("not_a_release", f"this carrier was installed from {url}, not from the repository at a "
                  "release tag; get it with the one line at a release tag vX.Y.Z")


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=300,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        lines = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"git {args[0]} failed")
    return r.stdout


def _remote_tags(url: str, *tags: str) -> set[str]:
    """Which of *tags* the code host has (``git ls-remote --tags``), without fetching anything."""
    r = subprocess.run(["git", "ls-remote", "--tags", url, *(f"refs/tags/{t}" for t in tags)],
                       capture_output=True, text=True, timeout=300, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        lines = (r.stderr or r.stdout).strip().splitlines()
        raise Refused("tag_moved", f"the tags of {url} could not be read ({lines[-1] if lines else 'git ls-remote'}); "
                      "check the address and your ssh key")
    have = {ln.split()[1][len("refs/tags/"):] for ln in r.stdout.splitlines() if len(ln.split()) == 2}
    return {t[: -len("^{}")] if t.endswith("^{}") else t for t in have}


def _on_default_branch(url: str, commit: str) -> str:
    """The default branch's name when *commit* is on it; else raises ``not_on_default_branch``.
    A blob-less fetch of that branch only, into its own temporary bare repository."""
    r = subprocess.run(["git", "ls-remote", "--symref", url, "HEAD"], capture_output=True, text=True,
                       timeout=300, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    head = next((ln.split()[1] for ln in r.stdout.splitlines() if ln.startswith("ref: ") and ln.endswith("\tHEAD")), None)
    if r.returncode != 0 or not head or not head.startswith("refs/heads/"):
        raise Refused("not_on_default_branch", f"the default branch of {url} could not be read, so "
                      f"{commit[:12]} cannot be shown to be on it")
    branch = head[len("refs/heads/"):]
    with tempfile.TemporaryDirectory(prefix="carrier-branch-") as tmp:
        repo = Path(tmp) / "branch.git"
        subprocess.run(["git", "init", "-q", "--bare", str(repo)], check=True, capture_output=True)
        try:
            _git(repo, "fetch", "-q", "--filter=blob:none", "--no-tags", url, f"{head}:{head}")
        except RuntimeError as e:
            raise Refused("not_on_default_branch", f"the default branch {branch} of {url} could not be "
                          f"fetched ({e})") from None
        r = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, head],
                           capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise Refused("not_on_default_branch", f"the commit {commit[:12]} is not on {branch}, the default "
                      "branch: a stand installs only a build of the default branch")
    return branch


@dataclass(frozen=True)
class Resolved:
    """What the check let through: the commit to fetch and the ``TAG`` its bundle gets."""

    commit: str
    tag: str


def _remote_tag_commit(url: str, tag: str) -> str | None:
    """The commit *tag* names on the code host (the peeled line of an annotated tag), or None."""
    r = subprocess.run(["git", "ls-remote", "--tags", url, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"],
                       capture_output=True, text=True, timeout=300, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        lines = (r.stderr or r.stdout).strip().splitlines()
        raise Refused("tag_moved", f"the tags of {url} could not be read ({lines[-1] if lines else 'git ls-remote'}); "
                      "check the address and your ssh key")
    plain = peeled = None
    for ln in r.stdout.splitlines():
        parts = ln.split()
        if len(parts) != 2:
            continue
        if parts[1] == f"refs/tags/{tag}^{{}}":
            peeled = parts[0]
        elif parts[1] == f"refs/tags/{tag}":
            plain = parts[0]
    return peeled or plain


def check(src: Source, commit: str | None = None) -> Resolved:
    """Section 4 (section 3, item 1 of the amendment). A release: the revision uv installed is ``vX.Y.Z`` and the
    code host shows that tag on the commit uv resolved, else ``tag_moved``. One commit (``--commit``):
    that commit is the one uv resolved and it is on the default branch. Anything else:
    ``not_a_release``. Changes nothing."""
    if src.is_file:
        raise Refused("not_a_release", "this carrier was installed from a wheel file, not from the repository; "
                      "get it with the one line at a release tag vX.Y.Z")
    if not src.commit:
        raise Refused("not_a_release", "uv wrote no commit for this carrier; get it with the one line at a release tag")
    if commit is not None:
        commit = commit.lower()
        if not FULL_SHA.match(commit):
            raise Refused("not_a_release", f"--commit takes the full 40-character sha, not {commit!r}")
        if commit != src.commit:
            raise Refused("not_a_release", f"this carrier was installed at {src.revision or src.commit[:12]} "
                          f"({src.commit[:12]}), not at {commit[:12]}; get it with the one line at @{commit}")
        _on_default_branch(src.url, commit)
        return Resolved(commit, f"stand-{commit[:12]}")
    if not RELEASE_TAG.match(src.revision or ""):
        raise Refused("not_a_release", f"this carrier was installed at {src.revision or 'no tag'}, not at a "
                      "release tag vX.Y.Z; get it with the one line at a release tag, or name one commit of "
                      "the default branch with --commit <full sha>")
    on_host = _remote_tag_commit(src.url, src.revision)
    if on_host != src.commit:
        raise Refused("tag_moved", f"{src.revision} is on {(on_host or 'no commit')[:12]} on {src.url}, not on "
                      f"{src.commit[:12]}, the commit this carrier was installed from")
    return Resolved(src.commit, src.revision)


def src_root() -> Path:
    return Path.home() / ".carrier" / "src"


def _unchanged_at(folder: Path, commit: str) -> bool:
    """*folder* is a checkout at *commit* whose files are as the commit has them."""
    if not (folder / ".git").exists():
        return False
    try:
        head = _git(folder, "rev-parse", "HEAD").strip()
        status = _git(folder, "status", "--porcelain", "--untracked-files=all")
    except RuntimeError:
        return False
    return head == commit and status.strip() == ""


def fetch(url: str, commit: str, root: Path | None = None) -> Path:
    """Section 5, item 2: ``git fetch --depth 1 <address> <commit>`` into ``~/.carrier/src/<commit>``.
    A folder already at that commit with unchanged files is used again; any other is made again, in
    a new folder renamed into place, so a half-made folder is never used."""
    root = src_root() if root is None else root
    folder = root / commit
    if _unchanged_at(folder, commit):
        return folder
    root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{commit[:12]}-", dir=root))
    try:
        subprocess.run(["git", "init", "-q", str(tmp)], check=True, capture_output=True)
        try:
            _git(tmp, "fetch", "-q", "--depth", "1", "--no-tags", url, commit)
            _git(tmp, "-c", "advice.detachedHead=false", "checkout", "-q", "--detach", "FETCH_HEAD")
        except RuntimeError as e:
            raise Refused("tag_moved", f"the commit {commit[:12]} could not be fetched from {url} ({e})") from None
        if _git(tmp, "rev-parse", "HEAD").strip() != commit:
            raise Refused("tag_moved", f"{url} gave another commit than {commit[:12]}")
        if folder.exists():
            shutil.rmtree(folder)
        os.rename(tmp, folder)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return folder

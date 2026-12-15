"""The release button (#257; step 1 of the release design in !308,
sections 2 to 5; the rules in `docs/areas/bundle-and-pins.md`, "The version and the channel").

    python3 tools/release.py run --kind patch|minor|major [--rehearsal] --ee-zip <EE zip of the commit>
    python3 tools/release.py verify --channel <address>

`run` is the manual pipeline jobs `release` and `release-rehearsal` of the default branch. It
releases the commit of the pipeline (`CI_COMMIT_SHA`) in eight steps; a failure stops it, and
only the seventh step, the index, makes a release visible:

1. the version: the release tags `vX.Y.Z` of the repository; none gives `v0.2.0`, else the
   highest with the part the button names raised. A rehearsal adds `-test.N` (one more than the
   rehearsal tags of that number). A commit that already carries a release tag is not given a
   new number: that version is published again (a second press finishes a release that failed
   after its tag), unless a newer release exists: the index never goes back to an older one.
2. the note: `UPGRADE-NOTE.md` of the commit says `# Upgrade note: next` (or the version),
   `Previous release: <the highest release tag before it, or beta-0.1>`, its two sections have
   text, and it differs from the note of that previous release.
3. the EE zip: built from the commit itself (its `COMMIT`), by the pipeline's `ee-bundle` job
   (#262, decision D9 of the release design); the bundle's `ee.lock` is written from it
   (`tools/ee_pin.py`, `own_lock`), so a pin that is behind never stops a release.
4. the bundle: the commit tagged with the version in this copy only, then
   `tools/build_bundle.py --tag <version> --channel <the real channel> --own-ee`.
5. the files: the bundle, `SHA256SUMS` (its one line) and the note (with the version in its first
   line) into `<channel>/<version>/`.
6. the tag and the release page: created through GitLab's releases API, which creates the tag;
   skipped when the release exists. A rehearsal's page is titled "Rehearsal". The tag is a
   lightweight tag with no message, and no other tag is made (the amendment of
   `carrier-by-uv.md` in #408: `carrier` installs from the release tag itself).
7. the index: `<channel>/latest/latest.json` (version, commit, bundle, sha256, kirocrew,
   previous, published).
8. the proof: the index and the bundle downloaded back, their sha256 compared.

The channel is the generic package `kirocrew-factory` of this project; a rehearsal writes
`kirocrew-factory-rehearsal` only, and its bundle's `CHANNEL` still names the real channel. The
address and the job token come from the pipeline's variables (`CI_API_V4_URL`, `CI_PROJECT_ID`,
`CI_JOB_TOKEN`), never from an argument or a file. The commit's `factory.yml` line
`release_channel: <address>` must be that real address (#415): `carrier` writes it into the
`CHANNEL` of a bundle it makes, so the button refuses before step 4 when it differs or is
missing. Nothing is committed or pushed.

`verify` reads the index of a channel, downloads the bundle it names and compares the sha256;
it prints the version. Its token: `CI_JOB_TOKEN`, else `GITLAB_TOKEN` (never printed). A folder
path instead of an address is a channel in a local folder (the tests).

Exit 0: done; 1: a step failed (the message names it); 2: usage. Standard library and git.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_bundle  # noqa: E402
import ee_pin  # noqa: E402

RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)\Z")
REHEARSAL = re.compile(r"v(\d+)\.(\d+)\.(\d+)-test\.(\d+)\Z")
FIRST = (0, 2, 0)
FIRST_PREVIOUS = "beta-0.1"   # the release before the first `vX.Y.Z` (decision D2)
KINDS = ("patch", "minor", "major")
PACKAGE = "kirocrew-factory"
REHEARSAL_PACKAGE = "kirocrew-factory-rehearsal"
NOTE = build_bundle.NOTE
#: The committed line with the channel's address (#415, decision O5 of carrier-by-uv.md).
FACTORY_YML, CHANNEL_KEY = "factory.yml", "release_channel"
HEAD = "# Upgrade note: "
MAX_BYTES = 200 * 1024 * 1024


class ReleaseError(Exception):
    """A step failed; the message says which and why, and holds no token."""

    def __init__(self, step: int, message: str):
        super().__init__(f"step {step}: {message}")
        self.step = step


# ---------------------------------------------------------------- 1. the version

def _version(t: tuple[int, int, int]) -> str:
    return "v%d.%d.%d" % t


def releases(tags: list[str]) -> list[tuple[int, int, int]]:
    return sorted(tuple(int(x) for x in m.groups()) for m in map(RELEASE.match, tags) if m)


def next_version(tags: list[str], own: list[str], kind: str, rehearsal: bool) -> str:
    """The version this press gives the commit (section 2). *tags*: every tag of the repository;
    *own*: the tags on the commit."""
    if kind not in KINDS:
        raise ReleaseError(1, f"the button is patch, minor or major, not {kind!r}")
    if not rehearsal:
        mine = [t for t in own if RELEASE.match(t)]
        if mine:
            return _version(max(releases(mine)))
    found = releases(tags)
    if not found:
        base = FIRST
    else:
        x, y, z = found[-1]
        base = {"patch": (x, y, z + 1), "minor": (x, y + 1, 0), "major": (x + 1, 0, 0)}[kind]
    if not rehearsal:
        return _version(base)
    n = sum(1 for t in tags if (m := REHEARSAL.match(t)) and tuple(int(v) for v in m.groups()[:3]) == base)
    return f"{_version(base)}-test.{n + 1}"


def previous_release(tags: list[str], version: str) -> str:
    """The newest release before *version*: the highest `vX.Y.Z` below it, or `beta-0.1`."""
    m = RELEASE.match(version) or REHEARSAL.match(version)
    mine = tuple(int(v) for v in m.groups()[:3]) if m else None
    older = [r for r in releases(tags) if mine is None or r < mine]
    return _version(older[-1]) if older else FIRST_PREVIOUS


# ---------------------------------------------------------------- git

def git(repo: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    if check and r.returncode:
        raise ReleaseError(1, f"git {args[0]} failed: {r.stderr.strip()[-200:]}")
    return r.stdout


def show(repo: Path, ref: str, path: str) -> bytes | None:
    r = subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{path}"], capture_output=True, check=False)
    return r.stdout if r.returncode == 0 else None


# ---------------------------------------------------------------- 2. the note

def check_note(repo: Path, sha: str, version: str, previous: str) -> str:
    """The note of *sha* as text, or ReleaseError(2) with every problem."""
    raw = show(repo, sha, NOTE)
    if raw is None:
        raise ReleaseError(2, f"{sha[:12]} has no {NOTE}; write the note of this release in a merge request")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ReleaseError(2, f"{NOTE} is not UTF-8 text") from None
    problems = []
    lines = text.splitlines()
    first = lines[0].strip() if lines else ""
    if first not in (f"{HEAD}{build_bundle.NEXT}", f"{HEAD}{version}"):
        problems.append(f"its first line is not `{HEAD}{build_bundle.NEXT}`")
    prev = [ln[len("Previous release: "):].strip() for ln in lines if ln.startswith("Previous release: ")]
    if prev != [previous]:
        problems.append(f"it must say `Previous release: {previous}` (the newest release before this one), "
                        f"not {', '.join(prev) or 'nothing'}")
    try:
        build_bundle.check_upgrade_note([(NOTE, raw, False)], version)
    except SystemExit as exc:
        problems.append(str(exc).removeprefix(f"refusing: {NOTE}: "))
    before = show(repo, previous, NOTE) if git(repo, "tag", "--list", previous).strip() else None
    if before is not None and before == raw:
        problems.append(f"it is the note of {previous} unchanged: every release writes its own")
    if problems:
        raise ReleaseError(2, f"{NOTE}: " + "; ".join(problems) + ". Rewrite the note in a merge request.")
    return text


def note_for(text: str, version: str) -> bytes:
    """The note as the channel and the release page show it: the version in its first line."""
    lines = text.splitlines(keepends=True)
    lines[0] = f"{HEAD}{version}\n"
    return "".join(lines).encode("utf-8")


# ---------------------------------------------------------------- the channel and the forge

class Channel:
    """A generic package: `<address>/<version>/<file>`. An http(s) address goes to GitLab's
    package API with *headers* (the job token); any other value is a folder on this machine."""

    def __init__(self, address: str, headers: dict[str, str] | None = None):
        self.address, self.headers = address.rstrip("/"), headers or {}
        self.web = address.startswith(("https://", "http://"))

    def url(self, version: str, name: str) -> str:
        return f"{self.address}/{urllib.parse.quote(version, safe='')}/{urllib.parse.quote(name, safe='')}"

    def put(self, version: str, name: str, data: bytes) -> None:
        if not self.web:
            p = Path(self.address) / version / name
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{name}.")
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, p)
            return
        _http("PUT", self.url(version, name), self.headers, data)

    def get(self, version: str, name: str) -> bytes:
        if not self.web:
            return (Path(self.address) / version / name).read_bytes()
        return _http("GET", self.url(version, name), self.headers)


class Forge:
    """GitLab's releases of the project (the release page, which creates the tag)."""

    def __init__(self, api: str, project: str, headers: dict[str, str]):
        self.base, self.headers = f"{api.rstrip('/')}/projects/{urllib.parse.quote(project, safe='')}", headers

    def exists(self, tag: str) -> bool:
        try:
            _http("GET", f"{self.base}/releases/{urllib.parse.quote(tag, safe='')}", self.headers)
            return True
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return False
            raise

    def create(self, tag: str, sha: str, name: str, description: str, links: list[dict]) -> None:
        doc = {"tag_name": tag, "ref": sha, "name": name, "description": description, "assets": {"links": links}}
        _http("POST", f"{self.base}/releases", {**self.headers, "Content-Type": "application/json"},
              json.dumps(doc).encode())


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # a redirect would resend the token elsewhere
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _http(method: str, url: str, headers: dict[str, str], data: bytes | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with _OPENER.open(req, timeout=300) as r:
        if r.status >= 300:
            raise urllib.error.HTTPError(url, r.status, "redirect refused", r.headers, None)
        out = r.read(MAX_BYTES + 1)
    if len(out) > MAX_BYTES:
        raise ReleaseError(8, f"{url.rsplit('/', 1)[1]} is larger than {MAX_BYTES} bytes")
    return out


def _why(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        body = b""
        try:
            body = exc.read(500) if exc.fp else b""
        except OSError:
            pass
        return f"HTTP {exc.code} {body.decode('utf-8', 'replace').strip()[:300]}".rstrip()
    return f"{exc.__class__.__name__}: {exc}"


# ---------------------------------------------------------------- the release

def release(repo: Path, sha: str, kind: str, rehearsal: bool, *, channel: Channel, real_address: str,
            forge, ee_zip: Path, ee_repo: Path, out: Path, now: datetime.datetime | None = None) -> dict:
    """The eight steps; returns the index written. *forge* creates the release page and the tag
    (:class:`Forge`, or an object with the same two methods in the tests)."""
    tags = git(repo, "tag", "--list").split()
    own = git(repo, "tag", "--points-at", sha).split()
    version = next_version(tags, own, kind, rehearsal)
    newest = releases(tags)
    if not rehearsal and newest and RELEASE.match(version) and releases([version])[0] < newest[-1]:
        # A second press on an older release would point the index back at it (step 7).
        raise ReleaseError(1, f"{sha[:12]} is {version}, and {_version(newest[-1])} is newer: an older release "
                              "is not published again, so the channel never goes back")
    previous = previous_release(tags, version)
    print(f"step 1: {sha[:12]} is {version} (previous release {previous})")

    text = check_note(repo, sha, version, previous)
    print(f"step 2: {NOTE} is the note of this release")

    lock_text, install_sh = show(repo, sha, "ee.lock"), show(repo, sha, f"{build_bundle.EE_SOURCE}/install.sh")
    if lock_text is None or install_sh is None:
        raise ReleaseError(3, f"{sha[:12]} has no " + ("ee.lock" if lock_text is None else
                                                      f"{build_bundle.EE_SOURCE}/install.sh, so no EE of its own"))
    try:
        lock = ee_pin.read_lock(ee_pin.own_lock(lock_text.decode("utf-8"), ee_zip, sha, install_sh.decode("utf-8")))
    except ee_pin.PinError as exc:
        raise ReleaseError(3, f"the EE zip of the pipeline is not the EE of this commit: {exc}") from None
    print(f"step 3: {ee_zip.name} is the EE of {sha[:12]} (sha256 {lock['sha256']})")
    check_committed_channel(repo, sha, real_address)

    local = version not in own
    if local:
        git(repo, "tag", version, sha)   # this copy only; the real tag comes with the release page
    try:
        return _publish(repo, sha, version, previous, text, lock, rehearsal, channel=channel,
                        real_address=real_address, forge=forge, ee_zip=ee_zip, ee_repo=ee_repo, out=out, now=now)
    except ReleaseError as exc:
        if local and exc.step <= 6:   # no release page, so no tag: it dies with the job, as in CI
            git(repo, "tag", "-d", version, check=False)
        raise


def _publish(repo: Path, sha: str, version: str, previous: str, text: str, lock: dict, rehearsal: bool, *,
             channel: Channel, real_address: str, forge, ee_zip: Path, ee_repo: Path, out: Path,
             now: datetime.datetime | None) -> dict:
    """Steps 4 to 8."""
    try:
        bundle, digest = build_bundle.build(repo, ee_zip, ee_repo, sha, out, tag=version, channel=real_address,
                                            own_ee=True)
    except SystemExit as exc:
        raise ReleaseError(4, f"the bundle: {exc}") from None
    print(f"step 4: {bundle.name} sha256 {digest}")

    sums = f"{digest}  {bundle.name}\n".encode()
    note = note_for(text, version)
    try:
        channel.put(version, bundle.name, bundle.read_bytes())
        channel.put(version, "SHA256SUMS", sums)
        channel.put(version, NOTE, note)
    except (OSError, urllib.error.URLError) as exc:
        raise ReleaseError(5, f"uploading the files of {version}: {_why(exc)}") from None
    print(f"step 5: the bundle, SHA256SUMS and the note are in {version}/ of the channel")

    try:
        if forge.exists(version):
            print(f"step 6: the release {version} and its tag exist; left as they are")
        else:
            links = [{"name": n, "url": channel.url(version, n), "link_type": "package"}
                     for n in (bundle.name, "SHA256SUMS", NOTE)]
            title = f"Rehearsal {version}" if rehearsal else version
            forge.create(version, sha, title, f"{note.decode()}\n\n---\n\nBundle `{bundle.name}`, sha256 `{digest}`.\n",
                         links)
            print(f"step 6: the release page {title} and the tag {version} on {sha[:12]}")
    except (OSError, urllib.error.URLError) as exc:
        raise ReleaseError(6, f"the release page and tag {version}: {_why(exc)}") from None

    index = {"version": version, "commit": sha, "bundle": bundle.name, "sha256": digest,
             "kirocrew": lock["kirocrew"], "previous": previous,
             "published": (now or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    try:
        channel.put("latest", "latest.json", (json.dumps(index, indent=2) + "\n").encode())
    except (OSError, urllib.error.URLError) as exc:
        raise ReleaseError(7, f"writing the index: {_why(exc)}; press the same button again on this commit") from None
    print(f"step 7: latest/latest.json names {version}")

    verify(channel, expect=index)
    print(f"step 8: the index and the bundle read back from the channel; sha256 {digest}")
    return index


def verify(channel: Channel, expect: dict | None = None) -> dict:
    """Read the index, download the bundle it names, compare the sha256 (step 8, and `verify`)."""
    try:
        index = json.loads(channel.get("latest", "latest.json"))
        version, name, want = index["version"], index["bundle"], index["sha256"]
    except (OSError, urllib.error.URLError, ValueError, KeyError, TypeError) as exc:
        raise ReleaseError(8, f"the index cannot be read back: {_why(exc)}") from None
    if expect is not None and index != expect:
        raise ReleaseError(8, "the index read back is not the one written")
    try:
        data = channel.get(version, name)
    except (OSError, urllib.error.URLError) as exc:
        raise ReleaseError(8, f"the bundle {name} of {version} cannot be read back: {_why(exc)}") from None
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        raise ReleaseError(8, f"the bundle {name} of {version} has sha256 {got}, the index says {want}")
    return index


# ---------------------------------------------------------------- the command

def _token_headers(env: dict[str, str]) -> dict[str, str]:
    if env.get("CI_JOB_TOKEN"):
        return {"JOB-TOKEN": env["CI_JOB_TOKEN"]}
    if env.get("GITLAB_TOKEN"):
        return {"PRIVATE-TOKEN": env["GITLAB_TOKEN"]}
    return {}


def committed_channel(text: str) -> str | None:
    """The address of ``factory.yml``'s top-level line ``release_channel: <address>``, or None."""
    for line in text.splitlines():
        m = re.fullmatch(r"release_channel:[ \t]*(['\"]?)([^'\"\s#]+)\1[ \t]*(?:#.*)?", line)
        if m:
            return m[2]
    return None


def check_committed_channel(repo: Path, sha: str, real_address: str) -> None:
    """ReleaseError(4) unless *sha*'s ``factory.yml`` names the pipeline's channel: the line
    ``carrier`` writes into a bundle's ``CHANNEL`` must be the channel this button writes."""
    raw = show(repo, sha, FACTORY_YML)
    line = committed_channel(raw.decode("utf-8", "replace")) if raw is not None else None
    if line is None:
        raise ReleaseError(4, f"{FACTORY_YML} of {sha[:12]} has no line {CHANNEL_KEY}: <address>; "
                              f"the pipeline's channel is {real_address}")
    if line != real_address:
        raise ReleaseError(4, f"{FACTORY_YML}'s {CHANNEL_KEY} of {sha[:12]} is {line}, "
                              f"not the pipeline's channel {real_address}")


def channel_address(env: dict[str, str], package: str) -> str:
    api, project = env.get("CI_API_V4_URL", ""), env.get("CI_PROJECT_ID", "")
    if not api.startswith("https://") or not project.isdigit():
        raise ReleaseError(1, "CI_API_V4_URL and CI_PROJECT_ID are not the pipeline's: run it as the job `release`")
    return f"{api.rstrip('/')}/projects/{project}/packages/generic/{package}"


def main(argv: list[str] | None = None, env: dict[str, str] | None = None) -> int:
    env = dict(os.environ) if env is None else env
    p = argparse.ArgumentParser(prog="release.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="what", required=True)
    r = sub.add_parser("run")
    r.add_argument("--kind", required=True, choices=KINDS)
    r.add_argument("--rehearsal", action="store_true")
    r.add_argument("--ee-zip", type=Path, required=True, help="the EE zip of this commit, built by the pipeline's ee-bundle job")
    r.add_argument("--out", type=Path, default=Path("dist-release"))
    v = sub.add_parser("verify")
    v.add_argument("--channel", required=True, help="the channel's address, or a folder")
    a = p.parse_args(argv)
    headers = _token_headers(env)
    try:
        if a.what == "verify":
            index = verify(Channel(a.channel, headers))
            print(f"{index['version']} {index['bundle']} sha256 {index['sha256']}: read back and matches the index")
            return 0
        if "JOB-TOKEN" not in headers:
            raise ReleaseError(1, "no CI_JOB_TOKEN: the release runs as the pipeline job only")
        sha = env.get("CI_COMMIT_SHA", "")
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ReleaseError(1, "CI_COMMIT_SHA is not a commit")
        repo = Path(env.get("CI_PROJECT_DIR") or ".")
        real = channel_address(env, PACKAGE)
        address = channel_address(env, REHEARSAL_PACKAGE) if a.rehearsal else real
        forge = Forge(env["CI_API_V4_URL"], env["CI_PROJECT_ID"], headers)
        index = release(repo, sha, a.kind, a.rehearsal, channel=Channel(address, headers), real_address=real,
                        forge=forge, ee_zip=a.ee_zip, ee_repo=repo, out=a.out)
        print(f"released {index['version']}: {address}/latest/latest.json")
        return 0
    except ReleaseError as exc:
        print(f"release.py: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

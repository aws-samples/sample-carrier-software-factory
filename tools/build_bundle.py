"""Build the installer bundle: one zip with the installer's files at a commit, the pinned
Issue Radar EE zip, EE's module docs and SHA256SUMS. Standard library and git only.

    python3 tools/build_bundle.py --ee-zip <path>/issue-radar-ee-<version>.zip \
        --ee-repo <a git checkout of issue-radar-ee> [--ref HEAD] [--out dist] \
        [--tag <tag on that commit>] [--channel <the release channel's address>] [--own-ee]

- The installer's files are the commit's tree (`git archive`), not the working copy, so local
  changes never ship. `ee.lock` is read from that same commit.
- The EE zip must match that `ee.lock` (name, sha256 and the commit in its `COMMIT`); the
  build stops otherwise and writes nothing.
- `ee.lock` must pin the EE the commit carries: when a commit after its `commit` changes
  `apps/issue-radar-ee/`, the build stops (#13).
- `--own-ee` (a release, #262, decision D9 of `docs/designs/release-and-update.md`): the EE zip is
  the one built from this same commit, and the bundle's `ee.lock` is written from it (its four
  lines; the comments stay), so a pin that is behind never stops a release. The commit must carry
  `apps/issue-radar-ee/`, the zip must name the commit in its `COMMIT`, and EE's `install.sh` there
  must allow the `CORE_OWNED` files `tools/ee_pin.py` knows. EE's docs and permission table are
  then those of the commit itself. The repository's `ee.lock` is not changed.
- EE's module docs are taken from `--ee-repo` at `ee.lock`'s `commit` (not its working copy), so
  the skills' links to them work offline. The EE zip carries only `INSTALL.md`. They are in
  `apps/issue-radar-ee/docs/modules/` when that commit has the folder (EE inside this repository),
  else in `docs/modules/` (an EE repository of its own, before the move; #177).
- `ee-permissions.json` must equal that commit's `permissions.json` in the same folder when it has
  one, so the go-live table of forge rights is the pinned EE's own; the build stops otherwise.
- Layout: `kirocrew-factory-<commit12>/` holds the tree, `COMMIT` (the installer's commit),
  `TAG` (the tag on that commit), `ee/<EE zip>`, `ee-docs/<module>.md` and `SHA256SUMS` (every
  other file of the folder, for `shasum -a 256 -c`). When the tree has the readiness skill, its
  folder gets `VERSION` too (the installer's commit), which its report names as "Judged by" (#438).
- The commit must carry a tag: a release (`v*` and the like) or a stand build (`stand-*`). An
  untagged ref is refused, and `tools/upgrade.py` refuses a package without `TAG` (#74). With
  several tags on the commit, a release tag wins over a stand tag, then the first by name.
  `--tag <tag>` names the tag instead; it must point at the commit (the release button,
  `tools/release.py`, tags its own copy of the commit with the version before it builds).
- `--channel <address>` adds the file `CHANNEL` with that one line: the release channel a
  gateway reads the index from (`docs/areas/bundle-and-pins.md`, "The version and the channel").
- Next to the zip, `<out>/SHA256SUMS` gets the zip's own sha256 (other lines are kept). The
  sha256 is printed too: publish it on a second channel (the installer MR's description, a
  message to the person), since `SHA256SUMS` travels with the zip.
- The guide (`docs/guide/`) ships with its pictures; the run pictures of `docs/runs/*-shots-*/` and the
  walk reports of `docs/runs/guide-walks/` do not (#267).
- The tree must carry the note for the agent, `UPGRADE-NOTE.md` (#169,
  `skills/kirocrew-factory/upgrade.md`): a first line `# Upgrade note: <release>`, a line
  `Previous release: <tag>`, and the sections `## What changed` and `## After the upgrade`, each
  with text. A release tag must be the release the note names, or the note says `next`: the
  release button gives the number and checks that the note is this release's own
  (`tools/release.py`); a stand build (`stand-*`) ships the note of the release it is built
  towards. A tree without a valid note is refused.
- Two builds of one commit with one EE zip give the same bytes while the commit's tags stay the same:
  the chosen tag goes into `TAG`, so a tag added or removed on that commit changes the bundle.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ee_pin  # noqa: E402
from upgrade import TAG_RE  # noqa: E402  one tag grammar for the bundle and the upgrade (#74)

FIXED_TIME = (1980, 1, 1, 0, 0, 0)
ADDED = ("COMMIT", "TAG", "CHANNEL", "SHA256SUMS", "ee", "ee-docs")
#: The readiness skill's folder: the bundle writes the commit into it as `VERSION` (#438).
READINESS_SKILL = "skills/repo-readiness"
#: The first line of a note whose release the button numbers (docs/areas/bundle-and-pins.md, "The version and the channel").
NEXT = "next"
#: Where EE's module docs are at the pinned commit (#177): the first folder it has. EE moved
#: into `apps/issue-radar-ee/` of this repository; a pin on an EE repository of its own has
#: them at its root.
EE_DOCS_DIRS = ("apps/issue-radar-ee/docs/modules", "docs/modules")
# In the repository, never in the bundle, and not export-ignore: the factory's CI jobs and EE's
# own release build read these with `git archive` too (.gitattributes says why). EE goes into
# the bundle as its release zip (ee.lock), not as source.
NOT_SHIPPED = (".factory/", ".kcfactory/", "apps/issue-radar-ee/")
#: The guide's walk reports and the run pictures a trial's report keeps (`docs/runs/<trial id>-shots-gitlab/`,
#: `-shots-github/`): records of the stand, not for the person. The pictures a guide page shows
#: are in its own folder under `docs/guide/` and ship (docs/designs/guide.md, section 5; #267).
NOT_SHIPPED_RUNS = re.compile(r"^docs/runs/(guide-walks/|[^/]+-shots-(gitlab|github)/)")


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def tree_files(repo: Path, sha: str) -> list[tuple[str, bytes, bool]]:
    """(path, content, executable) of every file in commit *sha*, sorted by path."""
    out = []
    with tarfile.open(fileobj=io.BytesIO(_git(repo, "archive", "--format=tar", sha))) as tar:
        for m in tar.getmembers():
            if (m.isdir() or m.type == tarfile.XGLTYPE or m.name.startswith(NOT_SHIPPED)
                    or NOT_SHIPPED_RUNS.match(m.name)):
                continue
            if not m.isfile():
                raise SystemExit(f"refusing: {m.name} is not a regular file (a link or a submodule)")
            out.append((m.name, tar.extractfile(m).read(), bool(m.mode & 0o111)))
    return sorted(out)


def docs_dir(ee_repo: Path, commit: str) -> str:
    """The folder of EE's module docs at *commit* (:data:`EE_DOCS_DIRS`)."""
    try:
        _git(ee_repo, "cat-file", "-e", f"{commit}^{{commit}}")
    except subprocess.CalledProcessError:
        raise SystemExit(f"refusing: {ee_repo} has no commit {commit[:12]} (ee.lock); fetch it first") from None
    for d in EE_DOCS_DIRS:
        try:
            _git(ee_repo, "cat-file", "-e", f"{commit}:{d}")
            return d
        except subprocess.CalledProcessError:
            continue
    raise SystemExit(f"refusing: no {' or '.join(EE_DOCS_DIRS)} at {commit[:12]} in {ee_repo}")


def ee_docs(ee_repo: Path, commit: str) -> list[tuple[str, bytes, bool]]:
    """EE's module docs at *commit*, as `ee-docs/<name>.md` entries."""
    where = docs_dir(ee_repo, commit)
    out = []
    for line in _git(ee_repo, "ls-tree", "-z", commit, f"{where}/").decode().split("\0"):
        if not line:
            continue
        meta, path = line.split("\t", 1)
        mode, kind, _obj = meta.split()
        if kind == "blob" and mode != "120000" and path.endswith(".md"):
            out.append((f"ee-docs/{path.rsplit('/', 1)[1]}", _git(ee_repo, "show", f"{commit}:{path}"), False))
    if not out:
        raise SystemExit(f"refusing: no {where}/*.md at {commit[:12]} in {ee_repo}")
    return out


def check_permissions(ee_repo: Path, commit: str, files: list[tuple[str, bytes, bool]]) -> None:
    """The installer's copy of EE's permission table must be the pinned EE commit's own
    (`tools/ee_permissions.py`). An EE release from before that table has no such file:
    nothing to compare."""
    table = f"{docs_dir(ee_repo, commit)}/permissions.json"
    try:
        theirs = _git(ee_repo, "show", f"{commit}:{table}")
    except subprocess.CalledProcessError:
        print(f"note: EE {commit[:12]} (ee.lock) has no {table}: ee-permissions.json was not compared; "
              "its setup page may state other rights than go-live step 1", file=sys.stderr)
        return
    ours = next((c for p, c, _x in files if p == "ee-permissions.json"), None)
    if ours != theirs:
        raise SystemExit(f"refusing: ee-permissions.json is not {table} of EE {commit[:12]} (ee.lock); "
                         "run tools/ee_permissions.py --from <that checkout> --write and commit")


#: Where EE's source lives in this repository (#13): a bundle refuses an `ee.lock` older than it.
EE_SOURCE = "apps/issue-radar-ee"


def check_pin_is_current(repo: Path, sha: str, commit: str) -> None:
    """Refuse a bundle whose `ee.lock` pins an EE older than the EE source of the commit it is
    built from (#13): a person installing it would get an EE older than the one tested. Counted as
    the commits after `ee.lock`'s `commit` up to *sha* that change `apps/issue-radar-ee/`. A tree
    without that folder, or a pin this repository does not have (EE built elsewhere), is not
    compared."""
    try:
        _git(repo, "cat-file", "-e", f"{sha}:{EE_SOURCE}")
        _git(repo, "merge-base", "--is-ancestor", commit, sha)
    except subprocess.CalledProcessError:
        return
    newer = _git(repo, "rev-list", "--count", f"{commit}..{sha}", "--", f"{EE_SOURCE}/").decode().strip()
    if newer != "0":
        raise SystemExit(f"refusing: ee.lock pins EE {commit[:12]}, but {newer} commit(s) after it change "
                         f"{EE_SOURCE}/ at {sha[:12]}; build and test that EE and move the pin "
                         "(the steps are in ee.lock's header)")


def release_tag(repo: Path, sha: str, want: str | None = None) -> str:
    """The tag on *sha*: *want* when given (it must point at *sha*), else a release tag first,
    then a stand build's (`stand-*`). None refuses."""
    found = sorted(_git(repo, "tag", "--points-at", sha).decode().split())
    if want is not None:
        if want not in found or not TAG_RE.match(want):
            raise SystemExit(f"refusing: --tag {want} does not point at {sha[:12]}"
                             + (f" (its tags: {', '.join(found)})" if found else " (it has no tag)"))
        return want
    names = [t for t in found if TAG_RE.match(t)]
    if not names:
        why = (f"its tags ({', '.join(found)}) are not names tools/upgrade.py reads (letters, digits and . _ / + -, "
               "starting with a letter or a digit)") if found else "it has no tag"
        raise SystemExit(f"refusing: {sha[:12]}: {why}; a bundle is built from a release or a stand build "
                         "(tag `stand-*`) only")
    return next((t for t in names if not t.startswith("stand-")), names[0])


NOTE = "UPGRADE-NOTE.md"
NOTE_SECTIONS = ("## What changed", "## After the upgrade")


def check_upgrade_note(files: list[tuple[str, bytes, bool]], tag: str) -> None:
    """Refuse a tree without the note for the agent, or a release whose note names another."""
    content = next((c for p, c, _x in files if p == NOTE), None)
    if content is None:
        raise SystemExit(f"refusing: the tree has no {NOTE}, the note for the agent that upgrades a factory "
                         "to this release (skills/kirocrew-factory/upgrade.md); every release carries one")
    try:
        lines = content.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        raise SystemExit(f"refusing: {NOTE} is not UTF-8 text") from None
    problems = []
    first = lines[0].strip() if lines else ""
    head = "# Upgrade note: "
    release = first[len(head):].strip() if first.startswith(head) else ""
    if not release:
        problems.append(f"its first line is not `{head}<release>`")
    if not any(ln.startswith("Previous release: ") and ln[len("Previous release: "):].strip() for ln in lines):
        problems.append("it has no line `Previous release: <tag>`")
    for name in NOTE_SECTIONS:
        if name not in (ln.rstrip() for ln in lines):
            problems.append(f"it has no section `{name}`")
            continue
        at = [ln.rstrip() for ln in lines].index(name)
        body = []
        for ln in lines[at + 1:]:
            if ln.startswith("## "):
                break
            body.append(ln.strip())
        if not any(body):
            problems.append(f"its section `{name}` is empty")
    if release and not tag.startswith("stand-") and release not in (tag, NEXT):
        problems.append(f"it names the release {release}, and this build is the release {tag}: write the note "
                        f"of this release (or `{head}{NEXT}` for the release button to number)")
    if problems:
        raise SystemExit(f"refusing: {NOTE}: " + "; ".join(problems))


def _info(name: str, executable: bool) -> zipfile.ZipInfo:
    zi = zipfile.ZipInfo(name, date_time=FIXED_TIME)
    zi.create_system = 3  # Unix, so the mode below is read
    zi.external_attr = (0o100755 if executable else 0o100644) << 16
    zi.compress_type = zipfile.ZIP_DEFLATED
    return zi


def check_channel(address: str) -> str:
    """The channel's address as `CHANNEL` holds it: one http(s) address, nothing else."""
    if (not isinstance(address, str) or not address.startswith(("https://", "http://")) or address != address.strip()
            or any(c.isspace() for c in address) or len(address) > 500):
        raise SystemExit(f"refusing: --channel {address!r} is not one http(s) address")
    return address.rstrip("/")


def own_lock(repo: Path, sha: str, lock_text: str, ee_zip: Path) -> str:
    """The bundle's `ee.lock` for the EE of its own commit (`--own-ee`, decision D9)."""
    try:
        install_sh = _git(repo, "show", f"{sha}:{EE_SOURCE}/install.sh").decode("utf-8")
    except subprocess.CalledProcessError:
        raise SystemExit(f"refusing: --own-ee: no {EE_SOURCE}/ at {sha[:12]} (its install.sh), so no EE of "
                         "its own to carry") from None
    try:
        return ee_pin.own_lock(lock_text, ee_zip, sha, install_sh)
    except ee_pin.PinError as exc:
        raise SystemExit(f"refusing: --own-ee: {exc}") from None


def build(repo: Path, ee_zip: Path, ee_repo: Path, ref: str, out: Path, *, tag: str | None = None,
          channel: str | None = None, own_ee: bool = False) -> tuple[Path, str]:
    sha = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
    channel = check_channel(channel) if channel is not None else None
    try:
        lock_text = _git(repo, "show", f"{sha}:ee.lock").decode("utf-8")
        lock = ee_pin.read_lock(lock_text)
    except subprocess.CalledProcessError:
        raise SystemExit(f"refusing: {sha[:12]} has no ee.lock") from None
    except ee_pin.PinError as exc:
        raise SystemExit(f"refusing: {exc}") from None
    if own_ee:
        lock_text = own_lock(repo, sha, lock_text, ee_zip)
        lock = ee_pin.read_lock(lock_text)
    else:
        check_pin_is_current(repo, sha, lock["commit"])
    problems = ee_pin.check_zip(ee_zip, lock)
    if problems:
        raise SystemExit("refusing: the EE zip does not match ee.lock of "
                         f"{sha[:12]}:\n  " + "\n  ".join(problems))
    files = tree_files(repo, sha)
    if own_ee:  # the bundle's ee.lock names the EE it carries
        files = [(p, lock_text.encode("utf-8") if p == "ee.lock" else c, x) for p, c, x in files]
    clash = [p for p, _c, _x in files if p.split("/", 1)[0] in ADDED]
    if clash:
        raise SystemExit(f"refusing: the tree already has {', '.join(clash)}, which the bundle adds")
    docs = ee_docs(ee_repo, lock["commit"])
    check_permissions(ee_repo, lock["commit"], files)
    files += docs
    data = ee_zip.read_bytes()
    if hashlib.sha256(data).hexdigest() != lock["sha256"]:  # changed since the check above
        raise SystemExit("refusing: the EE zip changed while the bundle was built")
    files.append(("COMMIT", (sha + "\n").encode(), False))
    if any(p.startswith(f"{READINESS_SKILL}/") for p, _c, _x in files):
        if any(p == f"{READINESS_SKILL}/VERSION" for p, _c, _x in files):
            raise SystemExit(f"refusing: the tree already has {READINESS_SKILL}/VERSION, which the bundle adds")
        files.append((f"{READINESS_SKILL}/VERSION", (sha + "\n").encode(), False))
    tag = release_tag(repo, sha, tag)
    check_upgrade_note(files, tag)
    files.append(("TAG", (tag + "\n").encode(), False))
    if channel is not None:
        files.append(("CHANNEL", (channel + "\n").encode(), False))
    files.append((f"ee/{lock['zip']}", data, False))
    files.sort()
    sums = "".join(f"{hashlib.sha256(c).hexdigest()}  {p}\n" for p, c, _x in files)
    files.append(("SHA256SUMS", sums.encode(), False))

    name = f"kirocrew-factory-{sha[:12]}"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{name}.zip"
    fd, tmp = tempfile.mkstemp(dir=out, prefix=f".{name}.", suffix=".zip")
    try:
        with os.fdopen(fd, "wb") as f, zipfile.ZipFile(f, "w") as z:
            for path, content, executable in files:
                z.writestr(_info(f"{name}/{path}", executable), content)
        os.chmod(tmp, 0o644)  # mkstemp makes it 0600; the bundle holds no secret
        os.replace(tmp, target)
    except BaseException:
        os.unlink(tmp)
        raise
    digest = ee_pin.sha256_file(target)
    _record(out / "SHA256SUMS", target.name, digest)
    return target, digest


def _record(sums: Path, name: str, digest: str) -> None:
    """Put `<digest>  <name>` into *sums*, replacing an older line for the same name."""
    lines = sums.read_text(encoding="utf-8").splitlines() if sums.exists() else []
    lines = [ln for ln in lines if ln.partition("  ")[2] != name] + [f"{digest}  {name}"]
    tmp = sums.with_name(f".{sums.name}.tmp")
    tmp.write_text("\n".join(sorted(lines, key=lambda ln: ln.partition("  ")[2])) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o644)
    os.replace(tmp, sums)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--ee-zip", type=Path, required=True)
    p.add_argument("--ee-repo", type=Path, required=True, help="a git checkout of issue-radar-ee with ee.lock's commit")
    p.add_argument("--ref", default="HEAD")
    p.add_argument("--out", type=Path)
    p.add_argument("--repo", type=Path, default=ee_pin.ROOT, help="the installer checkout (default: this one)")
    p.add_argument("--tag", help="the tag the bundle is (it must point at the commit)")
    p.add_argument("--channel", help="the release channel's address, written to CHANNEL")
    p.add_argument("--own-ee", action="store_true",
                   help="the EE zip is this commit's own; the bundle's ee.lock is written from it (a release, #262)")
    a = p.parse_args(argv)
    target, digest = build(a.repo, a.ee_zip, a.ee_repo, a.ref, a.out or a.repo / "dist", tag=a.tag, channel=a.channel,
                           own_ee=a.own_ee)
    print(f"{target}\nsha256 {digest}\nPublish this sha256 on a second channel (the MR description, a message).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

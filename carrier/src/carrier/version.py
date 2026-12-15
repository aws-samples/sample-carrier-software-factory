"""The version of this carrier, for ``carrier --version`` (#598).

The number of ``carrier-cli`` is the number of the factory's release, taken from the
repository's tag at build time; nobody writes it by hand (#571). :func:`build_version` is what
``setup.py`` bakes into the package's metadata; :func:`line` is what the command prints, read
back from that metadata at run time.

The version the build bakes:

- a git checkout at a release tag ``vX.Y.Z`` (the repository root is one folder up from
  ``carrier/``): ``X.Y.Z``;
- a checkout a few commits after a tag: ``X.Y.Z+<distance>.g<commit12>`` -- the tag, the
  distance and the commit, never the plain number of a release it is not;
- no git, but the bundle's ``TAG`` and ``COMMIT`` one folder up: the tag's number with the
  commit (``X.Y.Z+g<commit12>``);
- neither: ``0.0.0+unknown``. It never falls back to a number written by hand.

At run time the version is read from the installed package's metadata (what the build baked),
and the commit is the one uv recorded in ``direct_url.json`` (PEP 610) when it is there, else
the one the version string carries in its local part. Standard library only.
"""

from __future__ import annotations

import re
import subprocess
from importlib import metadata
from pathlib import Path

DIST = "carrier-cli"
#: Baked when the build can see neither a release tag nor a bundle's ``TAG``/``COMMIT``.
UNKNOWN = "0.0.0+unknown"
_RELEASE_TAG = re.compile(r"^v(\d+\.\d+\.\d+)$")
_DESCRIBE = re.compile(r"^v(\d+\.\d+\.\d+)-(\d+)-g([0-9a-f]+)$")
_LOCAL_COMMIT = re.compile(r"\+(?:\d+\.)?g([0-9a-f]{7,40})")


# -- build time (setup.py) ------------------------------------------------------------------


def _git(root: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=60)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _from_git(root: Path) -> str | None:
    """``vX.Y.Z`` -> ``X.Y.Z`` at the tag; ``X.Y.Z+<distance>.g<commit12>`` after it; a commit
    with no release tag behind it -> ``0.0.0+g<commit12>``. ``None`` when *root* is no git tree."""
    if _git(root, "rev-parse", "--is-inside-work-tree") != "true":
        return None
    head = _git(root, "rev-parse", "HEAD")
    if not head:
        return None
    # `--exclude "*-*"` drops any tag with a hyphen -- a rehearsal tag `vX.Y.Z-test.N` and a
    # `stand-<commit12>` -- so `describe` reports the plain release `vX.Y.Z` behind the commit,
    # never a pre-release tag the `_DESCRIBE` match would then reject into a 0.0.0 version.
    described = _git(root, "describe", "--tags", "--long", "--abbrev=12",
                     "--exclude", "*-*", "--match", "v[0-9]*.[0-9]*.[0-9]*")
    if described:
        m = _DESCRIBE.match(described)
        if m:
            number, distance, sha = m.group(1), int(m.group(2)), m.group(3)
            return number if distance == 0 else f"{number}+{distance}.g{sha}"
    return f"0.0.0+g{head[:12]}"


def _from_bundle(up: Path) -> str | None:
    """The bundle's ``TAG`` and ``COMMIT`` one folder up (``install.bundle_tag``'s layout):
    ``X.Y.Z+g<commit12>`` for a release tag, ``0.0.0+g<commit12>`` for any other tag; ``None``
    when the two files are not both there."""
    try:
        tag = (up / "TAG").read_text(encoding="utf-8").splitlines()[0].strip()
        commit = (up / "COMMIT").read_text(encoding="utf-8").splitlines()[0].strip()
    except (OSError, IndexError):
        return None
    if not tag or not commit:
        return None
    m = _RELEASE_TAG.match(tag)
    number = m.group(1) if m else "0.0.0"
    return f"{number}+g{commit[:12]}"


def build_version(carrier_dir: Path | None = None) -> str:
    """The version ``setup.py`` bakes: from git, else the bundle's ``TAG``/``COMMIT``, else
    :data:`UNKNOWN`. *carrier_dir* holds ``setup.py``; the repository (or bundle) root is one
    folder up."""
    here = Path(carrier_dir) if carrier_dir is not None else Path(__file__).resolve().parents[2]
    root = here.parent
    return _from_git(root) or _from_bundle(root) or UNKNOWN


# -- run time (carrier --version) -----------------------------------------------------------


def installed_version() -> str | None:
    """The version baked into this carrier's metadata, or ``None`` when it is not installed
    as a distribution (run straight from a source tree)."""
    try:
        return metadata.version(DIST)
    except metadata.PackageNotFoundError:
        return None


def _commit(version: str | None) -> str | None:
    from carrier import carried as C

    doc = C.direct_url()
    if isinstance(doc, dict):
        vcs = doc.get("vcs_info")
        if isinstance(vcs, dict) and isinstance(vcs.get("commit_id"), str) and vcs["commit_id"]:
            return vcs["commit_id"]
    if version:
        m = _LOCAL_COMMIT.search(version)
        if m:
            return m.group(1)
    return None


def line() -> str:
    """The one line ``carrier --version`` prints: the version and, when it is known, the
    commit. When the build could see no tag and no bundle, it says so plainly."""
    v = installed_version()
    if not v or v == UNKNOWN:
        return "carrier: version unknown (not built from a release tag)"
    commit = _commit(v)
    return f"carrier {v} (commit {commit})" if commit else f"carrier {v}"

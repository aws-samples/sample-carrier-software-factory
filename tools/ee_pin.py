"""The pinned Issue Radar EE release (`ee.lock`) and the checks against it. Standard library only.

    python3 tools/ee_pin.py zip <EE zip>                         # the zip is the pinned release
    python3 tools/ee_pin.py installed <EE zip> [--app-dir DIR]   # the installed app is that release

`zip` checks the file name, the sha256 and the source commit the zip names in its `COMMIT`.
`installed` does the same, then compares the installed app folder with the zip's
`app/issue-radar-ee/MANIFEST.sha256` by the rules of EE's own `install.sh check` ("same files
as this bundle"): every listed file present with its hash, nothing else but what the core and
the app write there (`data/`, the core's install records, bytecode caches). The app folder
defaults to `$KIROCREW_HOME/apps/issue-radar-ee` (`~/.kiro/crew/apps/issue-radar-ee`); for a
sandbox gateway pass `--app-dir <sandbox home>/apps/issue-radar-ee`.

Exit 0: matches. 1: does not match, or not installed. 2: usage, or `ee.lock` unreadable.

A release does not move the pin (#262, decision D9 of `docs/designs/release-and-update.md`):
the release job builds the EE zip of the commit it releases, and `tools/build_bundle.py --own-ee`
writes the bundle's `ee.lock` from that zip (`own_lock` below). The repository's `ee.lock` stays as
it is; it says which EE a stand build and the `ee-bundle` job check.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = "issue-radar-ee"
KEYS = ("zip", "sha256", "commit", "kirocrew")
_PATTERNS = {
    "zip": re.compile(r"^issue-radar-ee-[0-9A-Za-z.+-]+\.zip$"),
    "sha256": re.compile(r"^[0-9a-f]{64}$"),
    "commit": re.compile(r"^[0-9a-f]{40}$"),
    "kirocrew": re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$"),
}
# What EE's install.sh `app_current` allows in the app folder besides the manifest's files.
# Copied from install.sh at ee.lock's commit (fd361ac6, apps/issue-radar-ee/install.sh `app_current`):
# re-read it there whenever ee.lock changes.
CORE_OWNED = {"data", ".app_secret", "installed.json", "approved-grants.json", "MANIFEST.sha256"}


class PinError(Exception):
    pass


def read_lock(text: str) -> dict[str, str]:
    """`key=value` lines; `#` comments and blank lines ignored; exactly the four keys."""
    out: dict[str, str] = {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or key not in KEYS:
            raise PinError(f"ee.lock line {n}: expected one of {', '.join(KEYS)} as key=value")
        if key in out:
            raise PinError(f"ee.lock line {n}: {key} given twice")
        if not _PATTERNS[key].match(value):
            raise PinError(f"ee.lock line {n}: {key} has an unexpected value {value!r}")
        out[key] = value
    missing = [k for k in KEYS if k not in out]
    if missing:
        raise PinError(f"ee.lock: missing {', '.join(missing)}")
    return out


def load_lock(path: Path | None = None) -> dict[str, str]:
    path = path or ROOT / "ee.lock"
    try:
        return read_lock(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PinError(f"cannot read {path}: {exc.strerror}") from None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def top_folder(lock: dict[str, str]) -> str:
    return lock["zip"][: -len(".zip")]


def check_zip(path: Path, lock: dict[str, str]) -> list[str]:
    """What makes *path* not the pinned release (empty: it is)."""
    if not path.is_file():
        return [f"{path}: no such file"]
    if path.name != lock["zip"]:
        return [f"{path.name}: ee.lock pins {lock['zip']}"]
    digest = sha256_file(path)
    if digest != lock["sha256"]:
        return [f"{path.name}: sha256 {digest}, ee.lock pins {lock['sha256']}"]
    try:
        with zipfile.ZipFile(path) as z:
            commit = z.read(f"{top_folder(lock)}/COMMIT").decode("ascii", "replace").strip()
    except (zipfile.BadZipFile, KeyError):
        return [f"{path.name}: no {top_folder(lock)}/COMMIT in the zip"]
    if commit != lock["commit"]:
        return [f"{path.name}: built from {commit}, ee.lock pins {lock['commit']}"]
    return []


def manifest(path: Path, lock: dict[str, str]) -> dict[str, str]:
    """The app's files and hashes as the zip lists them: relative path -> sha256."""
    with zipfile.ZipFile(path) as z:
        text = z.read(f"{top_folder(lock)}/app/{APP}/MANIFEST.sha256").decode("utf-8")
    want = {}
    for line in text.splitlines():
        digest, sep, rel = line.partition("  ")
        if sep:
            want[rel] = digest
    return want


def compare_app(app_dir: Path, want: dict[str, str]) -> dict[str, list[str]]:
    """Missing, changed and extra files of *app_dir* against *want* (all empty: it matches)."""
    changed: list[str] = []
    extra: list[str] = []
    seen = set()
    for top, dirs, files in os.walk(app_dir):
        rel_top = os.path.relpath(top, app_dir)
        if rel_top == ".":
            dirs[:] = [d for d in dirs if d not in CORE_OWNED and not d.startswith(".kirocrew-deps")]
            files = [f for f in files if f not in CORE_OWNED and not f.startswith(".kirocrew-deps")]
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        # os.walk does not enter a linked folder: count it as a file that is not the app's.
        files = files + [d for d in dirs if os.path.islink(os.path.join(top, d))]
        for f in files:
            rel = os.path.normpath(os.path.join(rel_top, f))
            p = os.path.join(app_dir, rel)
            if rel not in want:
                extra.append(rel)
            elif os.path.islink(p) or sha256_file(Path(p)) != want[rel]:
                changed.append(rel)
            seen.add(rel)
    missing = sorted(set(want) - seen)
    return {"missing": missing, "changed": sorted(changed), "extra": sorted(extra)}


def _default_app_dir() -> Path:
    home = os.environ.get("KIROCREW_HOME") or os.path.join(os.path.expanduser("~"), ".kiro", "crew")
    return Path(home) / "apps" / APP


# ---------------------------------------------------------------- a release's own EE (#262)

EE_SRC = "apps/issue-radar-ee"


def zip_head(path: Path) -> tuple[str, str]:
    """The source commit the EE zip names, and the Kiro Crew version in its name."""
    m = re.fullmatch(r"(issue-radar-ee-[0-9A-Za-z.]+\+kc([0-9]+\.[0-9]+\.[0-9]+))\.zip", path.name)
    if not m:
        raise PinError(f"{path.name}: not an EE release zip (issue-radar-ee-<version>+kc<core>.zip)")
    try:
        with zipfile.ZipFile(path) as z:
            commit = z.read(f"{m.group(1)}/COMMIT").decode("ascii", "replace").strip()
    except (OSError, zipfile.BadZipFile, KeyError):
        raise PinError(f"{path.name}: no {m.group(1)}/COMMIT in the zip") from None
    return commit, m.group(2)


def core_owned_in(install_sh: str) -> set[str]:
    """The `CORE_OWNED` set of EE's install.sh text (`app_current`)."""
    m = re.search(r"^CORE_OWNED = \{([^}]*)\}", install_sh, re.M)
    if not m:
        raise PinError(f"{EE_SRC}/install.sh has no CORE_OWNED line: a person re-reads app_current")
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def lock_with(text: str, new: dict[str, str]) -> str:
    """*text* with the four key lines set to *new*; every other line as it was."""
    read_lock(text)  # the old one must be a valid lock
    lines = [f"{line.split('=', 1)[0].strip()}={new[line.split('=', 1)[0].strip()]}"
             if line.strip() and not line.lstrip().startswith("#") else line
             for line in text.splitlines()]
    out = "\n".join(lines) + "\n"
    read_lock(out)
    return out


def own_lock(lock_text: str, ee_zip: Path, sha: str, install_sh: str) -> str:
    """The `ee.lock` of a bundle that carries the EE of its own commit *sha* (decision D9): the
    commit's `ee.lock` (*lock_text*) with its four lines set from *ee_zip*, which must name *sha* in
    its `COMMIT`. EE's `install.sh` at *sha* must still allow the `CORE_OWNED` files this file
    knows, else a person re-reads `app_current` (`installed` compares the app folder by them)."""
    commit, kirocrew = zip_head(ee_zip)
    if commit != sha:
        raise PinError(f"{ee_zip.name} was built from {commit[:12]}, not from the commit {sha[:12]} it is released with")
    if core_owned_in(install_sh) != CORE_OWNED:
        raise PinError(f"CORE_OWNED in {EE_SRC}/install.sh at {sha[:12]} differs from tools/ee_pin.py: "
                       "a person re-reads app_current and changes both")
    return lock_with(lock_text, {"zip": ee_zip.name, "sha256": sha256_file(ee_zip), "commit": sha, "kirocrew": kirocrew})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("what", choices=("zip", "installed"))
    p.add_argument("ee_zip", type=Path)
    p.add_argument("--app-dir", type=Path)
    p.add_argument("--lock", type=Path, help="default: ee.lock at the installer's root")
    a = p.parse_args(argv)
    try:
        lock = load_lock(a.lock)
    except PinError as exc:
        print(exc)
        return 2
    problems = check_zip(a.ee_zip, lock)
    if problems:
        print("EE zip does not match ee.lock:")
        for line in problems:
            print(f"  {line}")
        return 1
    print(f"EE zip: {lock['zip']} matches ee.lock (sha256 {lock['sha256']}, commit {lock['commit'][:12]})")
    if a.what == "zip":
        return 0
    app_dir = a.app_dir or _default_app_dir()
    if not app_dir.is_dir():
        print(f"installed EE: not installed at {app_dir}")
        return 1
    diff = compare_app(app_dir, manifest(a.ee_zip, lock))
    if not any(diff.values()):
        print(f"installed EE: {app_dir} has the pinned release's files")
        return 0
    print(f"installed EE: {app_dir} is not the pinned release")
    for kind, rels in diff.items():
        for rel in rels[:10]:
            print(f"  {kind}: {rel}")
        if len(rels) > 10:
            print(f"  {kind}: ... {len(rels) - 10} more")
    return 1


if __name__ == "__main__":
    sys.exit(main())

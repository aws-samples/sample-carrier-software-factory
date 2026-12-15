"""`carrier skill`: the folders of the skills this carrier carries (section 10 of
``docs/designs/carrier-by-uv.md``, the owner's decision 6679734).

The skills are the repository's ``skills/kirocrew-factory/``, ``skills/kirocrew-routes/`` and
``skills/repo-readiness/``: the two of decision 6679734, and the routes skill, which a chat on
any gateway loads (``docs/designs/workflow-routes.md``, step 7).
The wheel carries them as ``carrier/skills/<name>/`` (``setup.py`` copies them in at build time,
so the repository keeps one copy). Each run puts them in ``~/.carrier/skills/<name>/`` when that
copy is not the one this carrier carries: a new folder, then a rename into the old one's place.
Nothing in those folders is kept. No command prints a skill's text, only paths and descriptions.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from importlib import resources
from pathlib import Path

STAMP = ".carried"


def carried_root() -> Path | None:
    """The skills inside the installed package, or the repository's `skills/` when `carrier`
    runs from a checkout (`uv run --directory carrier`, the tests)."""
    inside = Path(str(resources.files("carrier").joinpath("skills")))
    if inside.is_dir():
        return inside
    checkout = Path(__file__).resolve().parents[3] / "skills"
    return checkout if checkout.is_dir() else None


def home_root() -> Path:
    return Path.home() / ".carrier" / "skills"


def names(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if (p / "SKILL.md").is_file())


def fingerprint(root: Path, only: list[str] | None = None) -> str:
    """The sha256 of the skills' files, by path and content (of `only` when given)."""
    h = hashlib.sha256()
    for name in names(root) if only is None else only:
        if not (root / name).is_dir():
            h.update(b"missing\0" + name.encode())
            continue
        for f in sorted(p for p in (root / name).rglob("*") if p.is_file()):
            h.update(f.relative_to(root).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def _rmtree(p: Path) -> None:
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.exists():
        shutil.rmtree(p)


def put_in_place(src: Path, dest: Path) -> bool:
    """Make `dest` hold the skills of `src`, each folder replaced whole. False when it already
    did: every carried folder there holds exactly the carried files. The stamp is not trusted
    for that: a folder edited by hand after the last run is replaced too (#400 review)."""
    carried = names(src)
    want = fingerprint(src)
    stamp = dest / STAMP
    before = stamp.read_text().split() if stamp.is_file() else []
    if dest.is_dir() and fingerprint(dest, carried) == want and before[1:] == carried:
        return False
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    for name in carried:
        tag = os.getpid()
        new, old, target = dest / f".{name}.new.{tag}", dest / f".{name}.old.{tag}", dest / name
        _rmtree(new)
        shutil.copytree(src / name, new)
        _rmtree(old)
        if target.exists() or target.is_symlink():
            os.rename(target, old)
        os.rename(new, target)
        _rmtree(old)
    for gone in before[1:]:
        if gone not in carried and not gone.startswith("."):
            _rmtree(dest / gone)
    tmp = dest / f"{STAMP}.new.{os.getpid()}"
    tmp.write_text(" ".join([want, *carried]) + "\n")
    os.replace(tmp, stamp)
    return True


def _own_note() -> Path:
    return Path.home() / ".carrier" / ".own-skill-path"


def own_path_noted(root: Path) -> bool:
    """#502: True when an earlier run saw `root` in the own gateway's skills.extra_paths. A note
    that cannot be read counts as none: the next check asks the core again."""
    note = _own_note()
    try:
        return note.is_file() and note.read_text(encoding="utf-8").strip() == str(root)
    except (OSError, UnicodeDecodeError):
        return False


def note_own_path(root: Path) -> None:
    """Writes the note; one that cannot be written is left out (review of 0bc6b8b3): the path is
    set all the same, and the next command asks the core again."""
    note = _own_note()
    tmp = note.with_name(f"{note.name}.new.{os.getpid()}")
    try:
        note.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(f"{root}\n", encoding="utf-8")
        os.replace(tmp, note)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def description(skill: Path) -> str:
    """The `description:` of a SKILL.md's front matter, on one line."""
    lines = (skill / "SKILL.md").read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("description:"):
            return line.split(":", 1)[1].strip().strip("'\"")
    return ""


def summary(skill: Path) -> str:
    """#684: what the skill does, for a person: the first sentence of its description, without
    the "Use when ..." sentences that tell an agent when to load it."""
    text = description(skill)
    end = text.find(". ")
    return text if end < 0 else text[:end + 1]

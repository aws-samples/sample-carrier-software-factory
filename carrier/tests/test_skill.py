"""`carrier skill` (#400, section 10 of docs/designs/carrier-by-uv.md; section 15, row 6):
the path, the list, and the whole replacement of each skill's folder."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1] / "src"
REPO_SKILLS = Path(__file__).resolve().parents[2] / "skills"
sys.path.insert(0, str(PKG))

from carrier import skill as S  # noqa: E402

needs_checkout = pytest.mark.skipif(not (REPO_SKILLS / "kirocrew-factory" / "SKILL.md").is_file(),
                                    reason="outside the repository")


def _carrier(home: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "PYTHONPATH": str(PKG)}
    return subprocess.run([sys.executable, "-m", "carrier", *args], capture_output=True, text=True, env=env, timeout=60)


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _skill(root: Path, name: str, files: dict[str, str]) -> None:
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: what {name} does\n---\n\n# {name}\n\nBody text.\n")
    for rel, text in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text)


@needs_checkout
def test_carrier_skill_name_prints_one_line_the_path_of_its_folder(tmp_path: Path) -> None:
    r = _carrier(tmp_path, "skill", "kirocrew-factory")
    assert r.returncode == 0, r.stderr
    path = tmp_path / ".carrier" / "skills" / "kirocrew-factory"
    assert r.stdout == f"{path}\n"
    assert _tree(path) == _tree(REPO_SKILLS / "kirocrew-factory")


@needs_checkout
def test_carrier_skill_lists_each_skill_with_its_description_and_path_and_no_text(tmp_path: Path) -> None:
    """#684: one line per skill, for a person: what it does and its folder, never the "Use when"
    sentences meant for an agent; then one line about the skill path."""
    r = _carrier(tmp_path, "skill")
    assert r.returncode == 0, r.stderr
    root = tmp_path / ".carrier" / "skills"
    lines = r.stdout.splitlines()
    names = ("kirocrew-factory", "kirocrew-routes", "repo-readiness")
    for line, name in zip(lines, names):
        assert line == f"{name}: {S.summary(REPO_SKILLS / name)} ({root / name})"
    assert "# Carrier factory" not in r.stdout   # a skill's text is never printed
    assert "Use when" not in r.stdout
    assert len(lines) == 4 and lines[3].startswith("carrier skill: ")


def test_the_summary_is_the_first_sentence_of_the_description(tmp_path: Path) -> None:
    d = tmp_path / "s"
    d.mkdir()
    (d / "SKILL.md").write_text("---\nname: s\ndescription: Set up a factory. Use when the user asks.\n---\n")
    assert S.summary(d) == "Set up a factory."
    (d / "SKILL.md").write_text("---\nname: s\ndescription: One sentence only\n---\n")
    assert S.summary(d) == "One sentence only"


@needs_checkout
def test_carrier_skill_says_it_skipped_the_skill_path_without_an_own_kiro_crew(tmp_path: Path) -> None:
    """#684: with no ~/.kiro/crew the skill path is skipped, and the list says so and why."""
    r = _carrier(tmp_path, "skill")
    assert r.returncode == 0, r.stderr
    root = tmp_path / ".carrier" / "skills"
    assert r.stdout.splitlines()[-1] == (
        f"carrier skill: skipped the skill path: no Kiro Crew of your own on this machine "
        f"(no {tmp_path / '.kiro' / 'crew'}); a chat that runs here finds the skills in {root}")


@needs_checkout
def test_carrier_skill_says_it_skipped_the_skill_path_without_a_kirocrew_command(tmp_path: Path) -> None:
    """#684: ~/.kiro/crew is there, but no `kirocrew` to add the path with."""
    (tmp_path / ".kiro" / "crew").mkdir(parents=True)
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "PYTHONPATH": str(PKG)}
    if shutil.which("kirocrew", path=env["PATH"]):
        pytest.skip("a kirocrew command on /usr/bin or /bin")
    r = subprocess.run([sys.executable, "-m", "carrier", "skill"], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    root = tmp_path / ".carrier" / "skills"
    assert r.stdout.splitlines()[-1] == (
        "carrier skill: skipped the skill path: no `kirocrew` command of your own Kiro Crew "
        f"(not in ~/.local/bin, not on PATH); add {root} under Settings -> Skills -> Extra skill paths")


@needs_checkout
def test_an_unknown_skill_is_refused_with_the_names(tmp_path: Path) -> None:
    r = _carrier(tmp_path, "skill", "nope")
    assert r.returncode == 1
    assert r.stderr == "carrier skill: no skill named nope; the skills: kirocrew-factory, kirocrew-routes, repo-readiness\n"


@needs_checkout
def test_every_command_puts_the_skills_in_place(tmp_path: Path) -> None:
    assert _carrier(tmp_path, "--json").returncode == 0
    assert (tmp_path / ".carrier" / "skills" / "repo-readiness" / "SKILL.md").is_file()


def test_a_newer_carrier_replaces_each_folder_whole(tmp_path: Path) -> None:
    v1, v2, dest = tmp_path / "v1", tmp_path / "v2", tmp_path / "home" / "skills"
    _skill(v1, "alpha", {"a.md": "one", "b.md": "two", "deep/c.md": "three"})
    _skill(v1, "beta", {"x.md": "x"})
    assert S.put_in_place(v1, dest) is True
    assert _tree(dest / "alpha") == _tree(v1 / "alpha")
    (dest / "alpha" / "mine.md").write_text("an edit of the person's")   # nothing in them is kept
    (dest / "alpha" / "a.md").write_text("edited")
    _skill(v2, "alpha", {"a.md": "one, newer", "deep/d.md": "four"})
    assert S.put_in_place(v2, dest) is True
    assert _tree(dest / "alpha") == _tree(v2 / "alpha")
    assert not (dest / "beta").exists()            # a skill this carrier no longer carries goes
    assert sorted(p.name for p in dest.iterdir()) == [".carried", "alpha"]   # no .new or .old left


def test_the_same_carrier_changes_nothing_and_a_lost_folder_comes_back(tmp_path: Path) -> None:
    src, dest = tmp_path / "src", tmp_path / "home" / "skills"
    _skill(src, "alpha", {"a.md": "one"})
    assert S.put_in_place(src, dest) is True
    assert S.put_in_place(src, dest) is False
    shutil.rmtree(dest / "alpha")
    assert S.put_in_place(src, dest) is True
    assert _tree(dest / "alpha") == _tree(src / "alpha")


def test_a_folder_edited_by_hand_is_replaced_on_the_next_run(tmp_path: Path) -> None:
    """#400 review: the stamp alone is not trusted; an edit or an extra file in a carried
    folder is put back to the carried files by the next run of the same carrier."""
    src, dest = tmp_path / "src", tmp_path / "home" / "skills"
    _skill(src, "alpha", {"a.md": "one"})
    S.put_in_place(src, dest)
    (dest / "alpha" / "a.md").write_text("edited by hand")
    assert S.put_in_place(src, dest) is True
    assert _tree(dest / "alpha") == _tree(src / "alpha")
    (dest / "alpha" / "extra.md").write_text("added by hand")
    assert S.put_in_place(src, dest) is True
    assert _tree(dest / "alpha") == _tree(src / "alpha")


@needs_checkout
def test_a_folder_the_carrier_does_not_carry_is_never_listed(tmp_path: Path) -> None:
    root = tmp_path / ".carrier" / "skills"
    assert _carrier(tmp_path, "skill").returncode == 0
    _skill(root, "planted", {"x.md": "x"})
    r = _carrier(tmp_path, "skill")
    assert "planted" not in r.stdout
    r = _carrier(tmp_path, "skill", "planted")
    assert r.returncode == 1 and "no skill named planted" in r.stderr


def test_a_folder_is_swapped_in_by_rename(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A new folder, then a rename into the old one's place: the old folder is never emptied
    file by file, so a reader sees the old skill or the new one."""
    src, dest = tmp_path / "src", tmp_path / "home" / "skills"
    _skill(src, "alpha", {"a.md": "one"})
    S.put_in_place(src, dest)
    (src / "alpha" / "a.md").write_text("two")
    renames: list[tuple[str, str]] = []
    real = os.rename
    monkeypatch.setattr(S.os, "rename", lambda a, b: (renames.append((Path(a).name, Path(b).name)), real(a, b)))
    S.put_in_place(src, dest)
    pid = os.getpid()
    assert renames == [("alpha", f".alpha.old.{pid}"), (f".alpha.new.{pid}", "alpha")]


@needs_checkout
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv builds the wheel")
def test_the_wheel_carries_the_repository_skills(tmp_path: Path) -> None:
    r = subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path), str(PKG.parent)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    wheel = next(tmp_path.glob("carrier_cli-*.whl"))
    with zipfile.ZipFile(wheel) as z:
        got = {n: z.read(n) for n in z.namelist() if n.startswith("carrier/skills/")}
    want = {f"carrier/skills/{k}": v for name in ("kirocrew-factory", "kirocrew-routes", "repo-readiness")
            for k, v in ((f"{name}/{p}", b) for p, b in _tree(REPO_SKILLS / name).items())}
    assert got == want


FAKE_KIROCREW = r'''#!/usr/bin/env python3
# The own gateway's `kirocrew` (#502): `config get|set skills.extra_paths` on a JSON file of its
# data home, every call and its KIROCREW_* written to calls.log.
import json, os, sys
from pathlib import Path
home = Path(os.environ["HOME"])
cfg = home / ".kiro" / "crew" / "fake-config.json"
doc = json.loads(cfg.read_text()) if cfg.exists() else {}
with open(home / "calls.log", "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "env": sorted(k for k in os.environ if k.startswith("KIROCREW_"))}) + "\n")
if sys.argv[1:3] == ["config", "get"]:
    print(json.dumps(doc.get(sys.argv[3], [])))
elif sys.argv[1:3] == ["config", "set"]:
    doc[sys.argv[3]] = json.loads(sys.argv[4])
    cfg.write_text(json.dumps(doc))
'''


def _own_gateway(home: Path, paths: list[str] | None = None) -> Path:
    import json
    (home / ".kiro" / "crew").mkdir(parents=True)
    if paths is not None:
        (home / ".kiro" / "crew" / "fake-config.json").write_text(json.dumps({"skills.extra_paths": paths}))
    kc = home / ".local" / "bin" / "kirocrew"
    kc.parent.mkdir(parents=True)
    kc.write_text(FAKE_KIROCREW.replace("/usr/bin/env python3", sys.executable, 1))
    kc.chmod(0o755)
    return home / ".kiro" / "crew" / "fake-config.json"


def _calls(home: Path) -> list[dict]:
    import json
    log = home / "calls.log"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


@needs_checkout
def test_the_own_gateway_gets_the_skills_folder_on_its_skill_paths_once(tmp_path: Path) -> None:
    """#502 (the owner's decision A): the first run adds ~/.carrier/skills to the own gateway's
    skills.extra_paths, keeping the paths there, says so, and passes no KIROCREW_* of the
    caller; a later run asks the core nothing."""
    import json
    cfg = _own_gateway(tmp_path, ["/opt/skills"])
    env_extra = {"KIROCREW_HOME": str(tmp_path / "factory-home"), "KIROCREW_PROFILE": "amazon"}
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], "PYTHONPATH": str(PKG), **env_extra}
    r = subprocess.run([sys.executable, "-m", "carrier", "skill", "kirocrew-factory"], capture_output=True,
                       text=True, env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    root = tmp_path / ".carrier" / "skills"
    assert r.stdout.splitlines() == [str(root / "kirocrew-factory")]   # the path stays the one line
    assert f"carrier: added {root} to the skill paths of your own Kiro Crew" in r.stderr, r.stderr
    assert json.loads(cfg.read_text())["skills.extra_paths"] == ["/opt/skills", str(root)]
    calls = _calls(tmp_path)
    assert [c["args"][:2] for c in calls] == [["config", "get"], ["config", "set"]]
    assert all(c["env"] == [] for c in calls), calls
    again = _carrier(tmp_path, "skill")
    assert again.returncode == 0 and "added" not in again.stderr, again.stderr
    assert len(_calls(tmp_path)) == 2


@needs_checkout
def test_a_skill_path_already_there_or_no_own_kiro_crew_changes_nothing(tmp_path: Path) -> None:
    """#502: nothing is written when the path is listed already, or when there is no own Kiro
    Crew (no ~/.kiro/crew), where the core is not even asked."""
    import json
    root = tmp_path / ".carrier" / "skills"
    cfg = _own_gateway(tmp_path, [str(root)])
    r = _carrier(tmp_path, "skill")
    assert r.returncode == 0 and "added" not in r.stderr, r.stderr
    assert json.loads(cfg.read_text())["skills.extra_paths"] == [str(root)]
    assert [c["args"][:2] for c in _calls(tmp_path)] == [["config", "get"]]
    bare = tmp_path / "bare"
    bare.mkdir()
    (bare / ".local" / "bin").mkdir(parents=True)
    shutil.copy(tmp_path / ".local" / "bin" / "kirocrew", bare / ".local" / "bin" / "kirocrew")
    r = _carrier(bare, "skill")
    assert r.returncode == 0 and not (bare / "calls.log").exists(), r.stderr


@needs_checkout
def test_a_note_that_cannot_be_read_or_written_stops_no_command(tmp_path: Path) -> None:
    """Review of 0bc6b8b3 (regression: a broken ~/.carrier/.own-skill-path ended every command):
    a note that is not a readable file is no note, its write is left out, and the command and
    the skill path go on."""
    import json
    cfg = _own_gateway(tmp_path, [])
    (tmp_path / ".carrier").mkdir()
    (tmp_path / ".carrier" / ".own-skill-path").mkdir()   # neither readable nor replaceable as a file
    r = _carrier(tmp_path, "skill", "kirocrew-factory")
    assert r.returncode == 0, r.stderr
    assert json.loads(cfg.read_text())["skills.extra_paths"] == [str(tmp_path / ".carrier" / "skills")]

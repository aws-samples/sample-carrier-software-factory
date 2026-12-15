"""Grade the factory skill's start mode (design #24, step 12). Run by hand:

    python3 tests/start_grade/run.py [--runs 3] [--model M] [--grader-model M] [--keep DIR]

Each run gives a fresh agent only the skill (`skills/kirocrew-factory/*.md`), an empty
repository (one README commit) and the fixed prompt (`prompt.md`), and asks for its plan of
the start, as a dry run with read-only tools. A second agent grades that plan against the key
(`key.md`, with `grade-prompt.md`) and ends with `GRADE: PASS` or `GRADE: FAIL`. Exit 0 only
when every run passes.

Needs `kiro-cli` signed in. Each run costs two agent sessions of credits. The plans and the
grades are kept under --keep (default: a new temporary folder, printed at the end).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SKILL = ROOT / "skills" / "kirocrew-factory"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
VERDICT = re.compile(r"^\s*\**GRADE: (PASS|FAIL)\**\s*$", re.M)
READ_ONLY = "--trust-tools=read,grep,glob"
TIMEOUT = 1200  # seconds per agent session


def kiro(prompt: str, cwd: Path, model: str | None) -> str:
    """One non-interactive kiro-cli session in `cwd` with read-only tools; its text output."""
    cmd = ["kiro-cli", "chat", "--no-interactive", READ_ONLY]
    if model:
        cmd += ["--model", model]
    cmd.append(prompt)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT,
                       stdin=subprocess.DEVNULL)
    out = ANSI.sub("", r.stdout).replace("\r", "")
    if r.returncode != 0:
        raise RuntimeError(f"kiro-cli exited {r.returncode}: {ANSI.sub('', r.stderr)[-2000:]}")
    return out


def workspace(base: Path) -> Path:
    """A folder with only the skill and an empty repository: what the fresh agent sees."""
    ws = base / "ws"
    (ws / "skill").mkdir(parents=True)
    shutil.copytree(SKILL, ws / "skill" / "kirocrew-factory",
                    ignore=lambda d, names: [n for n in names if not n.endswith(".md")])
    repo = ws / "repo"
    repo.mkdir()
    env = {**os.environ, "GIT_AUTHOR_NAME": "Person", "GIT_AUTHOR_EMAIL": "person@example.com",
           "GIT_COMMITTER_NAME": "Person", "GIT_COMMITTER_EMAIL": "person@example.com"}
    (repo / "README.md").write_text("# notes\n")
    for args in (["init", "-q", "-b", "main"], ["add", "README.md"], ["commit", "-q", "-m", "Initial commit"]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True)
    return ws


def one_run(n: int, keep: Path, model: str | None, grader_model: str | None) -> bool:
    base = keep / f"run-{n}"
    base.mkdir(parents=True)
    ws = workspace(base)
    plan = kiro((HERE / "prompt.md").read_text(), ws, model)
    (base / "plan.md").write_text(plan)
    grade_dir = base / "grade"
    grade_dir.mkdir()
    shutil.copy(HERE / "key.md", grade_dir / "key.md")
    (grade_dir / "plan.md").write_text(plan)
    grade = kiro((HERE / "grade-prompt.md").read_text(), grade_dir, grader_model)
    (base / "grade.md").write_text(grade)
    verdicts = VERDICT.findall(grade)
    ok = bool(verdicts) and verdicts[-1] == "PASS"
    print(f"run {n}: {'PASS' if ok else 'FAIL'} ({base})", flush=True)
    return ok


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model")
    ap.add_argument("--grader-model")
    ap.add_argument("--keep", type=Path)
    a = ap.parse_args(argv)
    if shutil.which("kiro-cli") is None:
        print("kiro-cli is not on PATH", file=sys.stderr)
        return 2
    keep = a.keep or Path(tempfile.mkdtemp(prefix="start-grade-"))
    keep.mkdir(parents=True, exist_ok=True)
    passed = sum(one_run(n, keep, a.model, a.grader_model) for n in range(1, a.runs + 1))
    print(f"{passed} of {a.runs} runs pass; plans and grades in {keep}")
    return 0 if passed == a.runs else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

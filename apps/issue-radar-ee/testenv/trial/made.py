"""What a life-cycle trial made: one JSON line per thing in ``<run>/made.jsonl``.

    made.py <run> <kind> <id> [--forge gitlab|github] [--by <who>]

``kind`` is one of repository, app, home, port, label, server (``<alias>@<E2E_ROOT>``: the
ssh alias and key pair of the trial's server) and remote-home (``<alias>:<dir>``: the run's folder
on that server) and sign-in (``<host>@<HOME>``: the person's glab or gh sign-in on that host in
that HOME, ``install-gw.sh install --factory``) and machine (``<instance>@<trial id>@<profile>@<region>``: an EC2
instance ``trial-server.sh machine new`` launched for the run, #497). Every trial script that makes
something writes its line here (``add``), before or right after it makes it, so
``trial-clean.sh`` knows what to remove and ``check.sh --after`` (it#k3) proves it is
gone. The file is append-only; a line is never removed. A thing made again after
``trial-clean.sh`` removed it gets a new line, later than the one ``cleaned.jsonl`` covers
(``is_open``: by the line's place in the file, not by the clock). Standard library only.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

KINDS = ("repository", "app", "home", "port", "label", "server", "remote-home", "sign-in", "machine")
FORGES = ("gitlab", "github", "")


def path(run: Path) -> Path:
    return Path(run) / "made.jsonl"


def add(run: Path, kind: str, ident: str, forge: str = "", by: str = "") -> dict:
    """Append one line; refuse a kind or forge the trial does not know, or an empty id."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, not {kind!r}")
    if forge not in FORGES:
        raise ValueError(f"forge must be gitlab or github, not {forge!r}")
    if not str(ident).strip():
        raise ValueError("an empty id")
    if kind in ("repository", "app", "sign-in") and not forge:
        raise ValueError(f"a {kind} needs its forge")
    run = Path(run)
    run.mkdir(parents=True, exist_ok=True, mode=0o700)
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": kind, "forge": forge,
           "id": str(ident), "by": by or os.environ.get("TRIAL_BY", os.path.basename(sys.argv[0]) or "?")}
    with path(run).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read(run: Path) -> list[dict]:
    p = path(run)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


CLEANED = "cleaned.jsonl"   # trial_clean.py writes one line per line of made.jsonl it removed


def key(rec: dict) -> str:
    return f"{rec.get('kind')}\t{rec.get('forge', '')}\t{rec.get('id')}"


def cleaned(run: Path) -> dict[str, dict]:
    """{key: {"line": the last line of made.jsonl it covered (its index), "ts": its last time}}
    from ``<run>/cleaned.jsonl``. A line written before #447 names no ``line``: its time counts."""
    p = Path(run) / CLEANED
    out: dict[str, dict] = {}
    if p.is_file():
        for text in p.read_text(encoding="utf-8").splitlines():
            if not text.strip():
                continue
            rec = json.loads(text)
            got = out.setdefault(key(rec), {"line": -1, "ts": ""})
            if isinstance(rec.get("line"), int):
                got["line"] = max(got["line"], rec["line"])
            else:
                got["ts"] = max(got["ts"], str(rec.get("ts", "")))
    return out


def is_open(index: int, rec: dict, done: dict[str, dict]) -> bool:
    """Line *index* of made.jsonl is not removed yet: cleaned.jsonl covers no line of it up to there
    (#447: a repository made again under the same trial id is a later line, so it is removed too,
    whatever the clock says). made.jsonl is append-only, so a line's index never changes."""
    got = done.get(key(rec))
    if got is None:
        return True
    if index <= got["line"]:
        return False
    return not (got["ts"] and str(rec.get("ts", "")) <= got["ts"])


def main(argv: list[str]) -> int:
    args = argv[1:]
    opts = {"--forge": "", "--by": ""}
    pos = []
    while args:
        a = args.pop(0)
        if a in opts:
            if not args:
                print(__doc__)
                return 2
            opts[a] = args.pop(0)
        else:
            pos.append(a)
    if len(pos) != 3:
        print(__doc__)
        return 2
    try:
        rec = add(Path(pos[0]), pos[1], pos[2], opts["--forge"], opts["--by"])
    except ValueError as e:
        print(f"made.py: {e}", file=sys.stderr)
        return 2
    print(f"made {rec['kind']} {rec['id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

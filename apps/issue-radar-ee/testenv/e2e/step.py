"""Step log, verdict and report for the v0.1 e2e (docs/modules/packaging.md) and the
life-cycle trial (``testenv/trial/check.sh``).

    step.py init    <run dir> <scenario.md>      a not_checked record for every step id
    step.py log     <run dir> <id> <status> <expected> <actual> [account_expected] [account_actual]
    step.py verdict <run dir>                    verdict.json; exit 0 only on pass
    step.py report  <run dir> <report.md>        the report, built from the log only

The log is ``<run dir>/steps.jsonl``, one JSON record per line; the last line per
``id`` wins. An id is ``<page>#<letter><number>``: ``e2e#d3`` (page ``e2e``) or ``it#k1``
(page ``it``); the record keeps its page, and the report sorts by the part after ``#``. Status is one of ok, mismatch, blocked, skipped, not_checked.
Verdict: ``pass`` = every step ok or skipped; ``fail`` = any blocked or mismatch;
otherwise ``incomplete``. Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

STATUSES = ("ok", "mismatch", "blocked", "skipped", "not_checked")
STEP_LINE = re.compile(r"^\|\s*`((?:e2e|it)#[a-z]\d+)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|")
ID = re.compile(r"^([a-z0-9]+)#([a-z])(\d+)$")


def page(sid: str) -> str:
    """The page of an id: the part before ``#``."""
    return sid.split("#", 1)[0]


def sort_key(sid: str) -> tuple:
    """The part after ``#``: its letter, then its number (``it#k2`` before ``it#k10``)."""
    m = ID.match(sid)
    return (m.group(2), int(m.group(3)), sid) if m else ("~", 0, sid)


def _log(run: Path) -> Path:
    run.mkdir(parents=True, exist_ok=True, mode=0o700)
    return run / "steps.jsonl"


def _append(run: Path, rec: dict) -> None:
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rec}
    with _log(run).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _latest(run: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    path = _log(run)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                out[rec["id"]] = rec
    return out


def scenario_steps(md: Path) -> list[tuple[str, str, str]]:
    """(id, step, expected) from the scenario's tables."""
    return [m.groups() for line in md.read_text(encoding="utf-8").splitlines() if (m := STEP_LINE.match(line))]


def init(run: Path, md: Path) -> None:
    init_steps(run, scenario_steps(md))


def init_steps(run: Path, steps) -> None:
    """A not_checked record for each (id, step, expected) the log has none for yet."""
    have = _latest(run)
    for sid, text, expected in steps:
        if sid not in have:
            _append(run, {"id": sid, "page": page(sid), "step": text, "status": "not_checked",
                          "expected": expected, "actual": ""})


def log(run: Path, sid: str, status: str, expected: str, actual: str, acc_exp: str = "", acc_act: str = "") -> None:
    if status not in STATUSES:
        raise SystemExit(f"status must be one of {STATUSES}")
    prev = _latest(run).get(sid, {})
    rec = {"id": sid, "page": prev.get("page") or page(sid), "step": prev.get("step", ""), "status": status,
           "expected": expected or prev.get("expected", ""), "actual": actual}
    if acc_exp or acc_act:
        rec.update(account_expected=acc_exp, account_actual=acc_act)
        if status == "ok" and acc_exp and acc_exp != acc_act:
            rec["status"] = "mismatch"
    _append(run, rec)
    print(f"{sid} {rec['status']}: {actual[:160]}")


def verdict(run: Path) -> int:
    recs = _latest(run)
    states = [r["status"] for r in recs.values()]
    if not states:
        v = "incomplete"
    elif any(s in ("blocked", "mismatch") for s in states):
        v = "fail"
    elif all(s in ("ok", "skipped") for s in states):
        v = "pass"
    else:
        v = "incomplete"
    counts = {s: states.count(s) for s in STATUSES if states.count(s)}
    out = {"verdict": v, "counts": counts, "steps": len(states),
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (run / "verdict.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out))
    return 0 if v == "pass" else 1


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def report(run: Path, dest: Path) -> None:
    recs = _latest(run)
    v = json.loads((run / "verdict.json").read_text()) if (run / "verdict.json").exists() else {"verdict": "?"}
    lines = [f"Verdict: **{v['verdict']}** ({v.get('counts', {})})", "",
             "| Step | Status | At (UTC) | Expected account | Actual account | What happened |",
             "|---|---|---|---|---|---|"]
    for sid in sorted(recs, key=sort_key):
        r = recs[sid]
        lines.append(f"| `{sid}` {_cell(r.get('step', ''))} | {r['status']} | {r['ts']} | "
                     f"{_cell(r.get('account_expected', ''))} | {_cell(r.get('account_actual', ''))} | "
                     f"{_cell(r.get('actual', ''))} |")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    cmd, run = argv[1], Path(argv[2])
    if cmd == "init":
        init(run, Path(argv[3]))
    elif cmd == "log":
        log(run, *argv[3:])
    elif cmd == "verdict":
        return verdict(run)
    elif cmd == "report":
        report(run, Path(argv[3]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

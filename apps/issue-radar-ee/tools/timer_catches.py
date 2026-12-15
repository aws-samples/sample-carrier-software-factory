"""Timer catches (#446): idle-timer turns that moved an issue to another phase.

A timer turn is a top-level turn the idle timer started: its message is the loop's nudge,
`[auto-nudge cycle N]` (a wake's is `[crew wake: ...]`, a person's is neither). A catch is a
ledger write in such a turn that changed the phase an issue had in the crew's ledger, for
example `awaiting-ci` -> `awaiting-merge`. Each one is something the crew learnt from its own
patrol and not from a signal, so it is the count that shows a signal missing. Only an issue's
first move in a turn counts, from the phase it had when the turn started: a later move in the
same turn is the crew's own work (`awaiting-ci` -> `addressing-review` -> `awaiting-ci`). A first
write on an issue (a claim) has no phase to move from and is not a catch; a timer turn whose
first ledger write is a claim (`event_kind: claim`) is listed apart, under `claims`: new work
the crew found by patrol and not through a `scope-label` or `new-issue` wake.

Source: the crew's own crew log, `<KIROCREW_HOME>/crew-log/sessions/<unit>/log*.jsonl`, the units
whose header names the slot `crew-<crew id>`, as `idle_stops.py` reads it: `message/received`
(the turn's message), `turn/started` and `turn/completed` (depth 0), and `radar/recorded` (the
ledger writes, with each item's phase). Ledger writes from before the window are folded too, so
the phase a catch moved from is the last one recorded. Read only; stdlib only.

    python3 apps/issue-radar-ee/tools/timer_catches.py --home "$KIROCREW_HOME" [--crew <id>]... \
        [--hours 24] [--until 2026-11-26T00:00:00Z] [--json]

Without --crew it reports every crew slot it finds.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

try:
    from idle_stops import _iso, _ms, crew_units, entries
except ImportError:  # run as a module from elsewhere
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from idle_stops import _iso, _ms, crew_units, entries

NUDGE = "[auto-nudge cycle"


def timer_catches(crew_id: str, log: list[dict], since: int, until: int) -> dict:
    """The catches of timer turns in [since, until), oldest first."""
    phases: dict[int, str] = {}
    kinds: dict[object, str] = {}  # turn -> "timer" / "other", from its message
    current: object = None  # the top-level turn running now
    moved: set[int] = set()  # issues that already moved in the current turn
    first: bool = False  # the current turn has written nothing yet
    claims: list[dict] = []
    timer_turns = 0
    catches: list[dict] = []
    for e in log:
        t, kind, data = e["time"], e.get("type"), e["data"]
        if t >= until:
            break
        if kind == "message/received":
            text = str(data.get("text") or "").lstrip()
            kinds.setdefault(data.get("turn"), "timer" if text.startswith(NUDGE) else "other")
        elif kind == "turn/started" and not data.get("depth"):
            current = data.get("turn")
            moved = set()
            first = True
            if t >= since and kinds.get(current) == "timer":
                timer_turns += 1
        elif kind == "turn/completed" and not data.get("depth"):
            current = None
        elif kind == "radar/recorded" and data.get("crew_id", crew_id) == crew_id:
            number, phase = data.get("number"), data.get("phase")
            if (first and current is not None and t >= since and kinds.get(current) == "timer"
                    and data.get("event_kind") == "claim" and isinstance(number, int)):
                claims.append({"at": _iso(t), "issue": number})
            if current is not None and data.get("event_kind"):
                first = False
            if not isinstance(number, int) or not phase:
                continue
            before = phases.get(number)
            phases[number] = str(phase)
            if (t >= since and current is not None and kinds.get(current) == "timer"
                    and before is not None and before != phase and number not in moved):
                moved.add(number)
                catches.append({"at": _iso(t), "issue": number, "from": before, "to": str(phase)})
    by_from = Counter(c["from"] for c in catches)
    return {"crew": crew_id, "since": _iso(since), "until": _iso(until), "timer_turns": timer_turns,
            "catches": len(catches), "by_from": dict(sorted(by_from.items())), "list": catches,
            "claims": claims}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--home", required=True, type=Path, help="the gateway's KIROCREW_HOME")
    ap.add_argument("--crew", action="append", default=[], help="crew id (repeat); default: every crew")
    ap.add_argument("--hours", type=float, default=24.0)
    ap.add_argument("--until", help="end of the window, ISO time; default now")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    until = _ms(a.until) if a.until else int(time.time() * 1000)
    since = until - int(a.hours * 3600 * 1000)
    units = crew_units(a.home)
    rows = [timer_catches(c, entries(units.get(c, [])), since, until) for c in (a.crew or sorted(units))]
    if a.json:
        print(json.dumps(rows, indent=1))
        return 0
    print("crew        timer-turns  catches  claims  from")
    for r in rows:
        print(f"{r['crew']:<11} {r['timer_turns']:>11}  {r['catches']:>7}  {len(r['claims']):>6}  "
              + ", ".join(f"{p} {n}" for p, n in r["by_from"].items()))
        for c in r["list"]:
            print(f"  {c['at']}  #{c['issue']}  {c['from']} -> {c['to']}")
        for c in r["claims"]:
            print(f"  {c['at']}  #{c['issue']}  claimed in a timer turn")
    print(f"window {rows[0]['since'] if rows else _iso(since)} .. {_iso(until)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

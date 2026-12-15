"""Idle stops of a crew (#148): turns the crew ended while its item still needed work.

An idle stop is a top-level turn that ended with the provider's `end_turn` (the crew chose to
stop; not `failed`, `interrupted`, `cancelled` or a turn ceiling) while one of the crew's open
items was in an acting phase (ACTING, the phases the crew brief's "When a turn may end" lists).
After such a stop nothing works the item until the next turn starts, so the tool also adds up
that wait: from the stop to the next `turn/started`, or to the end of the window.

Source: the crew's own crew log, `<KIROCREW_HOME>/crew-log/sessions/<unit>/log*.jsonl`, the units
whose header names the slot `crew-<crew id>`. The log has both halves: `turn/completed` (when and
how a turn ended) and `radar/recorded` (the ledger writes, with each item's phase). Ledger writes
from before the window are folded too, so an item's phase at a stop is the last one recorded.
Read only; stdlib only.

    python3 apps/issue-radar-ee/tools/idle_stops.py --home "$KIROCREW_HOME" [--crew <id>]... \
        [--hours 24] [--until 2026-11-20T00:00:00Z] [--json]

Without --crew it reports every crew slot it finds.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

#: The phases in which the crew itself is doing the work. Same set as the EE app's
#: crew_model.ACTING_PHASES and the brief's rule (a test checks the brief).
ACTING = frozenset({"selected", "claimed", "investigating", "implementing", "addressing-review"})

SLOT_PREFIX = "crew-"

#: The nudge's first line names the crew: "[crew turn] Factory · owner/repo · id ...".
_NAME = re.compile(r"\[crew turn\] ([^\n·]+?) ·")


def _ms(text: str) -> int:
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000)


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _header(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as f:
            return json.loads(f.readline())
    except (OSError, ValueError):
        return {}


def crew_units(home: Path) -> dict[str, list[Path]]:
    """crew id -> the unit directories of its slot."""
    found: dict[str, list[Path]] = {}
    for unit in sorted((home / "crew-log" / "sessions").glob("*/")):
        slot = str(_header(unit / "log.jsonl").get("slot") or "")
        if slot.startswith(SLOT_PREFIX):
            found.setdefault(slot[len(SLOT_PREFIX):], []).append(unit)
    return found


def entries(units: list[Path]) -> list[dict]:
    """Every entry of *units* with a time, oldest first."""
    out = []
    for unit in units:
        for seg in sorted(unit.glob("log*.jsonl")):
            with seg.open(encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(e, dict) and isinstance(e.get("time"), int) and isinstance(e.get("data"), dict):
                        out.append(e)
    out.sort(key=lambda e: (e["time"], e.get("seq", 0)))
    return out


def idle_stops(crew_id: str, log: list[dict], since: int, until: int) -> dict:
    """Count the idle stops in [since, until) and the wait after them."""
    phases: dict[int, str] = {}
    name = ""
    ended = by_crew = 0
    stops: list[dict] = []
    waiting: dict | None = None  # the last idle stop, until the next turn starts
    for e in log:
        t, kind, data = e["time"], e.get("type"), e["data"]
        if t >= until:
            break
        if kind == "radar/recorded" and data.get("crew_id", crew_id) == crew_id:
            if isinstance(data.get("number"), int) and data.get("phase"):
                phases[data["number"]] = str(data["phase"])
        elif kind == "message/received" and not name:
            m = _NAME.search(str(data.get("text") or ""))
            name = m.group(1).strip() if m else ""
        elif kind == "turn/started" and not data.get("depth"):
            if waiting is not None:
                waiting["wait_s"] = round((t - waiting["_t"]) / 1000)
                waiting = None
        elif kind == "turn/completed" and not data.get("depth") and t >= since:
            ended += 1
            if data.get("stop_reason") != "end_turn":
                continue
            by_crew += 1
            acting = sorted(n for n, p in phases.items() if p in ACTING)
            if acting:
                waiting = {"at": _iso(t), "items": {n: phases[n] for n in acting}, "_t": t,
                           "turn_s": round(int(data.get("duration_ms") or 0) / 1000)}
                stops.append(waiting)
    if waiting is not None:
        waiting["wait_s"] = round((until - waiting["_t"]) / 1000)
    for s in stops:
        s.pop("_t")
    wait = sum(s["wait_s"] for s in stops)
    return {"crew": crew_id, "name": name, "since": _iso(since), "until": _iso(until), "turns_ended": ended,
            "ended_by_crew": by_crew, "idle_stops": len(stops), "idle_wait_s": wait,
            "idle_share": round(wait / max(1, (until - since) / 1000), 3), "stops": stops}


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
    rows = [idle_stops(c, entries(units.get(c, [])), since, until) for c in (a.crew or sorted(units))]
    if a.json:
        print(json.dumps(rows, indent=1))
        return 0
    print("crew        name         turns  by-crew  idle-stops  idle-wait  share")
    for r in rows:
        print(f"{r['crew']:<11} {r['name'][:12]:<12} {r['turns_ended']:>5}  {r['ended_by_crew']:>7}  {r['idle_stops']:>10}"
              f"  {r['idle_wait_s'] / 60:>7.0f}m  {r['idle_share']:>5.0%}")
    print(f"window {rows[0]['since'] if rows else _iso(since)} .. {_iso(until)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

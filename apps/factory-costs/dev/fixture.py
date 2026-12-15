"""Synthetic factory-day data for the UI preview (no live Kiro Crew or GitLab).

Builds a Kiro Crew-shaped data home (crew logs, usage shards) for one team stand
over the last few hours, plus a GitLab result shaped like gitlab.collect_gitlab,
then folds both with metrics.build exactly as the routes do.

    cd apps/factory-costs && PYTHONPATH=. uv run python dev/fixture.py OUT_DIR

writes OUT_DIR/summary.json and OUT_DIR/settings.json. Pass --empty for a home
with no turns (empty state), --gitlab-error for a partial-data state, and --forge-unread
CAUSE for a code host that answered nothing (#307: sign_in, token, not_found, timeout).
"""

from __future__ import annotations

import argparse
import json
import random
import tempfile
import time
from pathlib import Path

from backend import collect, common, metrics

NOW = time.time()
START = NOW - 5.5 * 3600  # the factory day started 5.5 h ago
OPUS, SONNET, HAIKU = "claude-opus-5.5", "claude-sonnet-5.5", "claude-haiku-5"
PATROL_EVERY_S = 5 * 60  # crew monitor loop interval while the queue is empty

# issue -> (tier, title, phases [(phase, minutes after START, turns [(model, credits, secs, outcome)])])
ISSUES = {
    12: ("T1", "Leaderboard shows NaN for a player with no answers", [
        ("claimed", 8, [(SONNET, 1.2, 40, "end_turn")]),
        ("implementing", 10, [(OPUS, 6.5, 240, "end_turn"), (SONNET, 1.8, 60, "end_turn")]),
        ("awaiting-ci", 22, []),
        ("awaiting-merge", 34, []),
        ("resolved", 52, []),
    ]),
    14: ("T2", "Add a countdown sound toggle to the host screen", [
        ("claimed", 40, [(SONNET, 1.1, 30, "end_turn")]),
        ("investigating", 42, [(OPUS, 4.2, 180, "end_turn")]),
        ("implementing", 50, [(OPUS, 11.4, 420, "end_turn"), (OPUS, 3.9, 160, "failed")]),
        ("awaiting-ci", 75, []),
        ("addressing-review", 95, [(SONNET, 2.6, 90, "end_turn")]),
        ("awaiting-merge", 104, []),
        ("resolved", 130, []),
    ]),
    15: ("T1", "Typo in the join-code error message", [
        ("claimed", 135, [(HAIKU, 0.4, 15, "end_turn")]),
        ("implementing", 136, [(SONNET, 1.6, 50, "end_turn")]),
        ("awaiting-ci", 141, []),
        ("awaiting-merge", 150, []),
        ("resolved", 158, []),
    ]),
    17: ("T3", "Quiz timer: per-question time limits behind a feature flag", [
        ("claimed", 160, [(SONNET, 1.3, 40, "end_turn")]),
        ("investigating", 162, [(OPUS, 9.8, 360, "end_turn")]),
        ("implementing", 180, [(OPUS, 14.2, 600, "end_turn"), (OPUS, 12.7, 540, "end_turn"),
                               (OPUS, 5.1, 200, "max_tokens")]),
        ("awaiting-ci", 225, []),
        ("addressing-review", 245, [(OPUS, 8.3, 300, "end_turn")]),
        ("awaiting-merge", 262, []),
    ]),
    19: ("T2", "Export quiz results as CSV", [
        ("claimed", 200, [(SONNET, 1.0, 30, "end_turn")]),
        ("implementing", 202, [(OPUS, 7.5, 300, "end_turn"), (OPUS, 6.2, 260, "failed"),
                               (OPUS, 5.8, 240, "interrupted")]),
        ("handed-back", 240, []),
    ]),
    21: ("T4", "RFC: team mode (players join as teams)", [
        ("claimed", 250, [(SONNET, 1.4, 40, "end_turn")]),
        ("investigating", 252, [(OPUS, 18.5, 720, "end_turn"), (OPUS, 16.9, 660, "end_turn"),
                                (OPUS, 21.3, 780, "end_turn")]),
        ("implementing", 300, [(OPUS, 19.8, 700, "end_turn")]),
    ]),
}


def _ev(seq: int, typ: str, ts: float, **data) -> dict:
    return {"type": typ, "seq": seq, "time": int(ts * 1000), "src": "gateway", "data": data}


def _w(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(ts))


def make_home(root: Path, empty: bool = False) -> Path:
    home = root / "crew"
    (home / "crew-log" / "sessions").mkdir(parents=True)
    if empty:
        return home
    rnd = random.Random(7)
    crew = [{"type": "session", "version": 1, "id": "s1", "agent": "kirocrew", "slot": "crew-factory", "cwd": "/w"}]
    seq, turn, shards = 1, 0, []
    for num, (_tier, _title, phases) in ISSUES.items():
        mr = 100 + num
        for phase, minute, turns in phases:
            t = START + minute * 60
            extra = {"pr_number": mr} if phase in ("awaiting-ci", "addressing-review", "awaiting-merge", "resolved") else {}
            crew.append(_ev(seq, "radar/recorded", t, crew_id="factory", number=num, phase=phase, **extra))
            seq += 1
            for model, credits, secs, outcome in turns:
                turn += 1
                t += 5
                crew.append(_ev(seq, "turn/started", t, turn=turn, actor="user"))
                seq += 1
                if model == OPUS and credits > 10:
                    crew.append(_ev(seq, "subagent/spawned", t + 2, agent_id=f"sub{turn}", turn=turn))
                    seq += 1
                    shards.append({"_type": "tokens", "ts": _iso(t + secs * 0.6), "slot": f"subagent:sub{turn}",
                                   "credits": round(credits * 0.3, 2), "duration_ms": int(secs * 400),
                                   "model": SONNET, "surface": "subagent", "agent": "explorer"})
                t += secs
                crew.append(_ev(seq, "turn/completed", t, turn=turn, stop_reason=outcome,
                                duration_ms=secs * 1000, model=model, credits=credits))
                seq += 1
    _w(home / "crew-log/sessions/s1-factory/log.jsonl", crew)

    # Crew patrol: a second crew whose label scope matched nothing today. Its monitor
    # loop still wakes it every few minutes to sweep the queue, and each sweep is a full
    # model turn that touches no issue. On a real stand such sweeps are most of the
    # spend, so the preview shows them as their own row instead of hiding them.
    scout = [{"type": "session", "version": 1, "id": "s4", "agent": "kirocrew", "slot": "crew-scout", "cwd": ""}]
    t, cycle = START, 0
    while t < NOW - 60:
        cycle += 1
        secs = rnd.randint(20, 45)
        scout += [_ev(0, "message/received", t, turn=cycle, role="user", source="dashboard",
                      text=f"[auto-nudge cycle {cycle}]"),
                  _ev(0, "turn/started", t, turn=cycle, actor="user"),
                  _ev(0, "radar/recorded", t + secs - 2, crew_id="scout", event_kind="sweep",
                      event="Checked queue: nothing in scope. Took nothing."),
                  _ev(0, "turn/completed", t + secs, turn=cycle, stop_reason="end_turn",
                      duration_ms=secs * 1000, model=SONNET, credits=round(1.5 + rnd.random() * 1.5, 2))]
        t += PATROL_EVERY_S
    for i, e in enumerate(scout[1:], 1):
        e["seq"] = i
    _w(home / "crew-log/sessions/s4-scout/log.jsonl", scout)

    # #606: crews idling while they HOLD an issue that waits -- the timer wakes them, they check
    # and change nothing. The spend is Patrol, sub-labelled by the wait (Waiting for CI/approval),
    # and shows on the held issue's Polling column, apart from its work cost. #17 is open and
    # worked above, so its row carries the Polling; #22 is held by a crew with no other work.
    def _poller(slot: str, num: int, phase: str, pr: int, start_min: int, polls: int) -> None:
        rows = [{"type": "session", "version": 1, "id": slot, "agent": "kirocrew", "slot": slot, "cwd": ""},
                _ev(1, "radar/recorded", START + start_min * 60, crew_id=slot, owner="team", repo="app",
                    number=num, phase=phase, pr_number=pr)]
        t = START + (start_min + 1) * 60
        for i in range(polls):
            rows += [_ev(0, "message/received", t, turn=i + 1, role="user", source="dashboard",
                         text=f"[auto-nudge cycle {i + 1}]"),
                     _ev(0, "turn/started", t, turn=i + 1, actor="user"),
                     _ev(0, "turn/completed", t + 25, turn=i + 1, stop_reason="end_turn", duration_ms=25000,
                         model=SONNET, credits=round(1.0 + rnd.random(), 2))]
            t += PATROL_EVERY_S
        for i, e in enumerate(rows[1:], 1):
            e["seq"] = i
        _w(home / f"crew-log/sessions/{slot}-x/log.jsonl", rows)

    _poller("crew-poll1", 17, "awaiting-merge", 117, 258, 3)   # Waiting for approval, on #17's row
    _poller("crew-poll2", 22, "awaiting-ci", 122, 150, 4)      # Waiting for CI

    # Participant chat: designs the T3 change, tags it through the session ledger.
    chat = [{"type": "session", "version": 1, "id": "s2", "agent": "kirocrew", "slot": "chat-1", "cwd": "/repo"},
            _ev(1, "message/received", START + 150 * 60, turn=1, role="user", source="dashboard",
                text="Draft the design for issue 17, timer per question"),
            _ev(2, "turn/started", START + 150 * 60, turn=1, actor="user"),
            _ev(3, "turn/completed", START + 156 * 60, turn=1, stop_reason="end_turn", duration_ms=360000,
                model=OPUS, credits=8.8),
            _ev(4, "ledger/recorded", START + 157 * 60, slot="chat-1", artifacts={"issue": "17", "stage": "Design"}),
            _ev(5, "message/received", START + 170 * 60, turn=2, role="user", source="dashboard", text="tighten the flag name"),
            _ev(6, "turn/started", START + 170 * 60, turn=2, actor="user"),
            _ev(7, "turn/completed", START + 172 * 60, turn=2, stop_reason="end_turn", duration_ms=120000,
                model=SONNET, credits=2.1),
            _ev(8, "turn/started", START + 300 * 60, turn=3, actor="user"),
            _ev(9, "turn/completed", START + 301 * 60, turn=3, stop_reason="end_turn", duration_ms=60000,
                model=SONNET)]  # unmetered: no credits field
    _w(home / "crew-log/sessions/s2-chat/log.jsonl", chat)

    # Module 1 warm-up chat with no issue, Issue Radar cron and gateway background calls.
    warm = [{"type": "session", "version": 1, "id": "s3", "agent": "kirocrew", "slot": "chat-2", "cwd": "/home"}]
    for i in range(6):
        t = START - 60 * 60 + i * 9 * 60
        warm += [_ev(3 * i + 1, "message/received", t, turn=i + 1, role="user", source="dashboard", text="explain MCP"),
                 _ev(3 * i + 2, "turn/started", t, turn=i + 1, actor="user"),
                 _ev(3 * i + 3, "turn/completed", t + 90, turn=i + 1, stop_reason="end_turn", duration_ms=90000,
                     model=SONNET, credits=round(1.5 + rnd.random() * 2, 2))]
    _w(home / "crew-log/sessions/s3-warmup/log.jsonl", warm)
    for i in range(int((NOW - START) / 900)):
        t = START + i * 900
        shards.append({"_type": "tokens", "ts": _iso(t), "slot": "_bg", "credits": round(0.05 + rnd.random() * 0.1, 3),
                       "duration_ms": 800, "surface": "bg:title", "model": HAIKU})
    by_day: dict[str, list[dict]] = {}
    for row in shards:
        by_day.setdefault(row["ts"][:10], []).append(row)
    for day, rows in by_day.items():
        _w(home / f"usage/tokens/{day}.jsonl", rows)
    return home


def make_gitlab(error: bool = False) -> dict:
    issues, mrs, attempts = {}, {}, []
    for num, (tier, title, phases) in ISSUES.items():
        mr = 100 + num
        created = START + phases[0][1] * 60 - 600
        resolved = next((START + m * 60 for p, m, _ in phases if p == "resolved"), None)
        issues[str(num)] = {"title": title, "state": "closed" if resolved else "opened", "tier": tier,
                            "url": f"https://gitlab.example/team/app/-/issues/{num}",
                            "created": created, "closed": resolved,
                            "lead_ms": int((resolved - created) * 1000) if resolved else None, "mrs": []}
        if not any(p == "awaiting-ci" for p, _, _ in phases):
            continue
        issues[str(num)]["mrs"].append(mr)
        green = next(START + m * 60 for p, m, _ in phases if p == "awaiting-merge") if any(
            p == "awaiting-merge" for p, _, _ in phases) else None
        mrs[str(mr)] = {"iid": mr, "issue": num, "state": "merged" if resolved else "opened",
                        "created": START + phases[1][1] * 60, "merged": resolved,
                        "url": f"https://gitlab.example/team/app/-/merge_requests/{mr}",
                        "ci_ms": 6 * 60000, "queued_ms": 40000,
                        "approval_wait_ms": int((resolved - green) * 1000) if resolved and green else 0,
                        "human_events": 1 if tier in ("T3", "T4") else 0}
        end = START + next(m for p, m, _ in phases if p == "awaiting-ci") * 60 + 240
        attempts.append({"id": f"ci:{mr}:review", "ts": end - 180, "end": end, "source": "ci", "slot": "ci:review",
                         "session": "", "agent": "ai-review-sonnet", "model": SONNET, "credits": 2.4 if tier != "T1" else 1.1,
                         "metered": True, "agent_ms": 180000, "outcome": "end_turn", "issue": num, "mr": mr,
                         "stage": common.REVIEW_CI_STAGE, "attribution": "ci", "human": False, "queued_ms": 40000})
    return {"issues": issues, "mrs": mrs, "attempts": attempts,
            "error": "GitLab request timed out after 60 s; showing partial data" if error else "", "calls": 42}


def _counted(gl: dict) -> None:
    """#608: what the tiles must not mix up. Each merge request had a second review round (one
    of them cut by the timeout); two issues have only review runs here (worked before the
    window); and four merge requests merged before the gateway's first day."""
    for a in list(gl["attempts"]):
        again = a["end"] + 25 * 60
        gl["attempts"].append({**a, "id": a["id"] + ":2", "ts": again - 180, "end": again,
                               **({"timed_out": True, "outcome": "failed"} if a["issue"] == 14 else {})})
    for num, title, cost in ((41, "Show the version in the footer", 0.6), (42, "Retry failed webhook deliveries", 0.4)):
        mr = 100 + num
        gl["issues"][str(num)] = {"title": title, "state": "closed", "tier": "T2", "created": START - 5 * 86400,
                                  "closed": START - 4 * 86400, "lead_ms": 86400000, "mrs": [mr],
                                  "url": f"https://gitlab.example/team/app/-/issues/{num}"}
        end = START + 30 * 60
        gl["attempts"].append({"id": f"ci:{mr}:review", "ts": end - 120, "end": end, "source": "ci",
                               "slot": "ci:ai-review", "session": "", "agent": "ai-review-gpt", "model": SONNET,
                               "credits": cost / 0.02, "metered": True, "agent_ms": 120000, "outcome": "end_turn",
                               "issue": num, "mr": mr, "stage": common.REVIEW_CI_STAGE, "attribution": "ci",
                               "human": False, "queued_ms": 30000})
    for n in range(4):
        gl["mrs"][str(200 + n)] = {"iid": 200 + n, "issue": 60 + n, "state": "merged", "created": START - (n + 3) * 86400,
                                   "merged": START - (n + 2) * 86400, "updated": START - (n + 2) * 86400,
                                   "url": "", "ci_ms": 0, "queued_ms": 0, "approval_wait_ms": 0, "human_events": 0}


def _two_repos(gl: dict, local: dict) -> tuple[dict, dict]:
    """#319: the code host data of two repositories as the routes merge it: issues and merge
    requests keyed <binding>:<number>; the odd issues and their runs are team/calc's."""
    def repo_of(num) -> str:
        return "calc" if num is not None and int(num) % 2 else "app"
    issues = {f"{repo_of(k)}:{k}": {**v, "repo": repo_of(k)} for k, v in gl["issues"].items()}
    mrs = {f"{repo_of(m['issue'])}:{k}": {**m, "repo": repo_of(m["issue"])} for k, m in gl["mrs"].items()}
    attempts = [{**a, "repo": repo_of(a["issue"])} for a in gl["attempts"]]
    for part in ("attempts", "radar", "human_messages"):
        for row in local.get(part, []):
            row["repo"] = repo_of(row["issue"]) if row.get("issue") is not None else None
            # #547: chat-1 is team/calc's design chat (the radar's design record names it).
            row["via"] = "design" if row.get("slot") == "chat-1" else "crew" if row["repo"] else ""
    return {**gl, "issues": issues, "mrs": mrs, "attempts": attempts, "forge": "gitlab", "unread_repos": []}, local


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--empty", action="store_true")
    ap.add_argument("--gitlab-error", action="store_true")
    ap.add_argument("--forge-unread", choices=common.CAUSES[:-1], help="the code host answered nothing (#307)")
    ap.add_argument("--first-read", action="store_true", help="the first background read has not ended (#569)")
    ap.add_argument("--review-gaps", action="store_true",
                    help="#607: review runs without a cost record, and a merge request whose read stopped")
    ap.add_argument("--review-full", action="store_true",
                    help="#607: every review run has its cost record (the chip without a gap)")
    ap.add_argument("--counted", action="store_true",
                    help="#608: a second review round on each merge request, two review-only issues, and "
                         "merges from before the gateway's first day (use with --days 7)")
    ap.add_argument("--spread", type=int, default=0,
                    help="#608: the gateway's turns repeated on the N-1 days before, lighter each day back "
                         "(use with --days 30, so the spend panel shows its last-7-days row)")
    ap.add_argument("--days", type=int, default=1)
    ap.add_argument("--day", default=None,
                    help="#647: the summary of one local day of the window, as the page's Yesterday asks for "
                         "it (YYYY-MM-DD, or 'yesterday'; use with --days 2 --spread 2)")
    ap.add_argument("--budget", type=float, default=15.0)
    ap.add_argument("--two-repos", action="store_true", help="the radar serves two repositories (#319)")
    ap.add_argument("--partial", action="store_true", help="with --cut: team/app is read, but only in part (#546)")
    ap.add_argument("--cut", choices=["calc"], help="with --two-repos: team/app is not read, and summary-calc.json is "
                    "the page cut to team/calc (#546)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        home = make_home(Path(tmp), empty=args.empty)
        local = collect.collect(home=home, days=args.days)
        for back in range(1, args.spread):
            # #608: older days a little cheaper than the last week, so the two averages differ.
            share = 0.5 if back >= 7 else 0.9
            local["attempts"] += [{**a, "id": f"{a['id']}:d{back}", "ts": a["ts"] - back * 86400,
                                   "end": a["end"] - back * 86400, "credits": None if a["credits"] is None else a["credits"] * share}
                                  for a in local["attempts"] if ":d" not in str(a["id"])]
        gl = None if args.empty else make_gitlab(error=args.gitlab_error)
        if gl:
            gl["read_at"] = time.time() - 90  # #569: the gateway's last read ended 90 s ago
        if gl and args.counted:
            _counted(gl)
        if gl and args.review_full:
            day = lambda d: time.strftime("%Y-%m-%d", time.gmtime(START - d * 86400))  # noqa: E731
            gl["review"] = {"runs": 40, "jobs": 40, "no_cost": 0, "credits": 96.0, "short": 6, "not_started": 2,
                            "days": {day(1): [20, 20], day(0): [20, 20]}}
        if gl and args.review_gaps:
            # #607: 9 of 40 review runs have no record (older ones), and MR !103's notes stopped.
            day = lambda d: time.strftime("%Y-%m-%d", time.gmtime(START - d * 86400))  # noqa: E731
            gl["review"] = {"runs": 40, "jobs": 31, "no_cost": 9, "credits": 74.4, "short": 6, "not_started": 2,
                            "days": {day(2): [12, 4], day(1): [14, 13], day(0): [14, 14]}}
            first = next(iter(gl["mrs"]))
            gl["mrs"][first]["incomplete"] = True
        if args.forge_unread:
            gl = common.unread({"sign_in": "HTTP 302 from GitLab", "token": "HTTP 401 from GitLab",
                                "not_found": "HTTP 404 from GitLab", "timeout": f"no answer within {int(common.DEADLINE_S)} s"
                                }[args.forge_unread], args.forge_unread)
        if args.first_read:
            # #569: the background read has not ended its first round yet.
            gl = common.unread("first read of team/app", "first_read",
                               first_read=[{"repo": "team/app", "mrs": 140, "mrs_total": 312, "ci": 0, "ci_total": 0}])
        repos = [{"binding": "app", "project": "team/app", "kind": "gitlab", "unread": False, "error": ""}]
        if args.two_repos and gl:
            gl, local = _two_repos(gl, local)
            repos.append({"binding": "calc", "project": "team/calc", "kind": "gitlab", "unread": False, "error": ""})
        kw = {"budget_usd": args.budget} if "budget_usd" in metrics.build.__code__.co_varnames else {}
        if args.day:
            kw["day"] = (time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400))
                         if args.day == "yesterday" else args.day)
        summary = metrics.build(local, gl, usd_per_credit=0.02, window_days=args.days, **kw)
        if args.two_repos and gl and args.cut:
            # #546: team/app's sign-in has expired; the page of team/calc alone must not say so.
            why = "GitLab request timed out after 60 s; showing partial data" if args.partial else "HTTP 302 from GitLab"
            repos[0].update(unread=not args.partial, error=why)
            gl = {**gl, "error": f"team/app: {why}", "unread_repos": [] if args.partial else ["app"]}
            summary = metrics.build(local, gl, usd_per_credit=0.02, window_days=args.days, **kw)
            mine = {"issues": {k.split(":", 1)[1]: {f: v for f, v in x.items() if f != "repo"}
                               for k, x in gl["issues"].items() if x["repo"] == args.cut},
                    "mrs": {k.split(":", 1)[1]: {f: v for f, v in x.items() if f != "repo"}
                            for k, x in gl["mrs"].items() if x["repo"] == args.cut},
                    "attempts": [{f: v for f, v in x.items() if f != "repo"} for x in gl["attempts"] if x["repo"] == args.cut],
                    "error": "", "calls": gl.get("calls", 0), "forge": "gitlab"}
            own = {part: [{f: v for f, v in r.items() if f != "repo"} for r in local.get(part, []) if r.get("repo") == args.cut]
                   for part in ("attempts", "radar", "human_messages")}
            one = metrics.build({**local, **own}, mine, usd_per_credit=0.02, window_days=args.days, **kw)
            one["coverage"].update(repos=repos, repos_reason="", repo=args.cut)
            (args.out / f"summary-{args.cut}.json").write_text(json.dumps(one, indent=1, default=list))
        summary["coverage"].update(repos=repos if gl else [], repos_reason="" if gl else "the radar serves no repository on this gateway yet",
                                   repo="")
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1, default=list))
    (args.out / "settings.json").write_text(json.dumps({
        "usd_per_credit": 0.02, "budget_usd": args.budget, "old_connection": False}, indent=1))
    k = summary["kpis"]
    print(f"{k['attempts']} attempts, {k['credits']} credits, ${k['usd']}")


if __name__ == "__main__":
    main()

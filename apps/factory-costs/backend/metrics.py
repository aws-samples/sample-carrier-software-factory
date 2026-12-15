"""Fold attempt rows (collect.py + the forge adapter, gitlab.py or github.py) into dashboard panels.

Every panel is computed from the same attempt list, so the numbers on one screen
always describe one population. Money is credits x usd_per_credit; the rate is a
setting because a plan's included credits and overage are priced differently.

Days and "today" follow the viewer's time zone (``tz``, an IANA name the UI sends),
because a working day is local; the default is UTC. Money is returned unrounded
(the UI formats it), so per-row amounts always add up to the totals.
"""

from __future__ import annotations

import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any

from . import common
from .collect import IDLE_NO_ITEM, PATROL, RADAR_STAGE, TERMINAL_PHASES, WAITING_PHASES, WASTED_OUTCOMES

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python < 3.9
    ZoneInfo = None  # type: ignore[assignment]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]

UNATTRIBUTED = "(no issue)"
_FORGE_LABEL = {"gitlab": "GitLab", "github": "GitHub", "mixed": "Code hosts"}
PATROL_ROW = "(crew patrol)"
TOP_N = 8  # ranked breakdowns: the rest folds into "Other"
REVIEW_FIX_STAGE = "Review fixes"  # collect.KIND_OVERRIDE / TURN_PHASE_STAGE: a review finding or a conflict


def zone(name: str | None) -> tzinfo:
    """An IANA zone, or UTC when the name is empty or unknown."""
    if name and ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            pass
    return timezone.utc


def window_start(days: int, now: float, tz: str | None) -> float:
    """Start of the window: local midnight `days - 1` days ago, so a 7-day window is exactly 7
    calendar days including today, and one day is today since local midnight (#647: not the
    last 24 hours, so the window's number and "today" are one number). The page's "Yesterday"
    is the window of two days cut to its first day (``bounds`` with *day*)."""
    today = datetime.fromtimestamp(now, tz=zone(tz)).replace(hour=0, minute=0, second=0, microsecond=0)
    return (today - timedelta(days=days - 1)).timestamp()

def _day(ts: float, tz: tzinfo) -> str:
    return datetime.fromtimestamp(ts, tz=tz).strftime("%Y-%m-%d")


def key_of(issue: Any, repo: Any = None) -> str:
    """The key of an issue or a merge request: its number, and with several repositories on
    one page (#319) the repository's binding before it (``<binding>:<number>``)."""
    return f"{repo}:{issue}" if repo else str(issue)


def _idle_rows(patrol: list[dict[str, Any]], usd) -> list[dict[str, Any]]:
    """#606: the idle (patrol) spend as sub-rows by what the crew was waiting on -- "Waiting for
    CI", "Waiting for approval", "Waiting for the reporter", "No item" -- credits-first."""
    rows: dict[str, dict[str, Any]] = {}
    for a in patrol:
        label = a.get("idle_wait") or IDLE_NO_ITEM
        r = rows.setdefault(label, {"wait": label, "credits": 0.0, "turns": 0})
        r["credits"] += a["credits"]
        r["turns"] += 1
    return sorted(({"wait": r["wait"], "turns": r["turns"], "credits": round(r["credits"], 4),
                    "usd": usd(r["credits"])} for r in rows.values()), key=lambda r: -r["credits"])


def _radar_intervals(radar: list[dict[str, Any]], now: float,
                     end_caps: dict[str, float] | None = None) -> dict[str, list[tuple[str, float, float]]]:
    """Per issue: (phase, start, end) wall-clock intervals from the crew's own record.

    Repeated rows of one phase extend it: a run of equal phases becomes one span from
    the first row to the next different phase.

    #606: when the radar never recorded a terminal phase (it dropped a merged or closed item
    without one), the last span would run to *now* -- 111 h against a 16 h lead time on #471.
    *end_caps* gives, per issue, the time the item was actually done (its close or merge), and
    no span runs past it; a span that would start after it is dropped.
    """
    end_caps = end_caps or {}
    by_issue: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for r in radar:
        by_issue[key_of(r["issue"], r.get("repo"))].append((r["phase"], r["ts"]))
    out: dict[str, list[tuple[str, float, float]]] = {}
    for issue, evs in by_issue.items():
        cap = min(now, end_caps.get(issue, now))
        evs.sort(key=lambda e: e[1])
        runs: list[tuple[str, float]] = []
        for phase, ts in evs:
            if not runs or runs[-1][0] != phase:
                runs.append((phase, ts))
        spans = []
        for i, (phase, start) in enumerate(runs):
            if phase in TERMINAL_PHASES:
                continue
            end = min(runs[i + 1][1] if i + 1 < len(runs) else now, cap)
            if end <= start:
                continue
            spans.append((phase, start, end))
        out[issue] = spans
    return out


def _agent_of(a: dict[str, Any], crew_names: dict[str, str] | None = None) -> str:
    """Who spent it, at a grain a facilitator can act on. A crew by its name when the radar
    knows it (#308), else by its id; a name two crews share (in two repositories) keeps its id,
    so two crews never fold into one row."""
    src, slot = a["source"], a.get("slot") or ""
    if src == "ci":
        return f"CI {a.get('agent') or slot.removeprefix('ci:')}".strip()
    if src == "subagent":
        return f"Subagent {a.get('agent') or ''}".strip()
    if src == "background":
        return "Gateway (background)"
    if src == "cron":
        return "Cron " + slot.split(":")[-1].removeprefix("cron-")
    if slot.startswith("crew"):
        crew = _crew_id(slot)
        name = (crew_names or {}).get(crew)
        if not name:
            return "Crew " + crew
        shared = sum(1 for n in (crew_names or {}).values() if n == name) > 1
        return f"Crew {name} ({crew})" if shared else "Crew " + name
    return "Chat"


def _crew_id(slot: str) -> str:
    return slot.removeprefix("crew-").removeprefix("crew:")


def pick_attempt(a: dict[str, Any], issue: str | None = None, unmetered: bool = False,
                 outcome: str | None = None) -> bool:
    """Whether attempt *a* is one of the runs a person asked to see (#308): those of one
    *issue* ("" = no issue), those that ended before a cost was reported (*unmetered*; the
    gateway's own background turns are not counted there, as on the badge), or those of one
    *outcome*."""
    if issue == "" and a["issue"] is not None:
        return False
    # #607: a run of a merge request that closes several issues is a run of each of them.
    # #606 (review of !657): an idle poll has no `issue` but belongs to the issue it polled, so a
    # row's drill-down includes its polling runs too.
    if issue:
        keys = {key_of(n, a.get("repo")) for n in (a.get("issues") or [a["issue"]]) if n is not None}
        if a.get("polling_issue") is not None:
            keys.add(key_of(a["polling_issue"], a.get("repo")))
        if issue not in keys:
            return False
    if unmetered and (a["metered"] or a["source"] == "background"):
        return False
    return not (outcome and a["outcome"] != outcome)


def _ranked(rows: dict[str, dict[str, float]], top: int = TOP_N) -> list[dict[str, Any]]:
    items = sorted(({"key": k, **v} for k, v in rows.items()), key=lambda r: -r["credits"])
    if len(items) <= top:
        return items
    head, tail = items[: top - 1], items[top - 1:]
    other = {"key": "Other", "credits": 0.0, "attempts": 0, "ms": 0, "folded": len(tail)}
    for r in tail:
        other["credits"] += r["credits"]
        other["attempts"] += r["attempts"]
        other["ms"] += r["ms"]
    return head + [other]


def bounds(days: int, now: float, tz: str | None, day: str | None = None) -> tuple[float, float]:
    """(since, until) of a summary: the window, or one local calendar day of it (*day*). The
    summary and the runs behind its rows use the same bounds (#308)."""
    if day:
        start = datetime.fromisoformat(day).replace(tzinfo=zone(tz))
        return start.timestamp(), min((start + timedelta(days=1)).timestamp(), now)
    return window_start(days, now, tz), now


def covered_since(collected: dict[str, Any], since: float, now: float, tz: str | None,
                  day: str | None = None) -> float:
    """#608: the start of the days a summary covers: the local midnight of the first gateway
    record in the window (a turn, a crew's radar record, a person's message), or *since* when
    the gateway's records reach back to it, or one day is shown. A page cut to one repository
    carries every repository's records in ``covered_by``: its days are All's, so the pages add
    up to All (review of !665)."""
    if day:
        return since
    src = collected.get("covered_by") or collected
    first = min([a["ts"] for a in src.get("attempts", []) if since <= a["end"] <= now]
                + [r["ts"] for r in src.get("radar", []) if since <= r["ts"] <= now]
                + [h["ts"] for h in src.get("human_messages", []) if since <= h["ts"] <= now],
                default=None)
    if first is None:
        return since
    start = datetime.fromtimestamp(max(first, since), tz=zone(tz)).replace(
        hour=0, minute=0, second=0, microsecond=0).timestamp()
    return max(since, start)


def resolve_issues(attempts: list[dict[str, Any]], mrs: dict[str, Any]) -> None:
    """A turn tagged with only an MR belongs to the MR's issue (in place)."""
    for a in attempts:
        k = key_of(a.get("mr"), a.get("repo"))
        if a["issue"] is None and a.get("mr") and k in mrs:
            a["issue"] = mrs[k].get("issue")



def review_badge(review: dict[str, Any] | None, usd_per_credit: float) -> dict[str, Any] | None:
    """The review chip's numbers (#607): runs, the ones with no cost here and about what they
    cost (at the recorded runs' mean), and the first day from which 90% of runs have a record."""
    if not review:
        return None
    runs, jobs = int(review.get("runs") or 0), int(review.get("jobs") or 0)
    missing = int(review.get("no_cost") or 0)
    mean = float(review.get("credits") or 0) / jobs if jobs else 0.0
    days = sorted((d, v) for d, v in (review.get("days") or {}).items() if isinstance(v, list) and len(v) == 2)
    full_from = None
    for i, (d, _v) in enumerate(days):
        later = days[i:]
        total, got = sum(v[0] for _d, v in later), sum(v[1] for _d, v in later)
        if total and got >= 0.9 * total:
            full_from = d
            break
    return {"runs": runs, "jobs": jobs, "no_cost": missing,
            "no_cost_usd": round(missing * mean * usd_per_credit, 2) if jobs else None,
            "full_from": full_from, "short": int(review.get("short") or 0),
            "not_started": int(review.get("not_started") or 0)}


def build(
    collected: dict[str, Any],
    forge_res: dict[str, Any] | None = None,
    *,
    usd_per_credit: float = 0.02,
    window_days: int | None = None,
    budget_usd: float = 0.0,
    tz: str | None = None,
    now: float | None = None,
    day: str | None = None,
    crew_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    real_now = now or time.time()
    zinfo = zone(tz)
    window = days = window_days or collected.get("days") or 7
    # One local calendar day: everything below is cut to [midnight, next midnight), and
    # "now" becomes the end of that day (or the real now, for today).
    since, now = bounds(days, real_now, tz, day)
    if day:
        days = 1
    # #307: the code host was configured but not one answer came from it. Every number that
    # needs it is unknown (None), not zero, and no row is compared with a tier it cannot know.
    unread = bool(forge_res and forge_res.get("unread"))
    gl_issues = (forge_res or {}).get("issues", {})
    # #319: of several repositories, those the code host did not answer for: their numbers are unknown.
    unread_repos = set((forge_res or {}).get("unread_repos") or ())
    gl_mrs = (forge_res or {}).get("mrs", {})
    attempts = [dict(a) for a in collected["attempts"] if since <= a["end"] <= now]
    # #608: counts and money cover the same days. The gateway's own records start with its first
    # turn in the window; before that the page has only what the code host kept (review runs,
    # merged merge requests), so 30 days of counts were divided into 8 days of spend. Everything
    # is cut to the local day of the first gateway turn, and the tiles name those days.
    window_since = since
    since = covered_since(collected, since, now, tz, day)
    attempts = [a for a in attempts if a["end"] >= since]
    if forge_res:
        attempts += [dict(a) for a in forge_res.get("attempts", []) if since <= a["end"] <= now]
    resolve_issues(attempts, gl_mrs)

    def mr_human(m: dict[str, Any]) -> int:
        """#608: a merge request's approvals and overrides on the covered days (its times when
        the code host's read kept them; the read's own count otherwise)."""
        if "human_ts" in m:
            return sum(1 for t in m.get("human_ts") or [] if t is None or since <= t <= now)
        return int(m.get("human_events", 0) or 0)

    radar = [r for r in collected.get("radar", []) if r["ts"] >= since - 30 * 86400]
    humans = [h for h in collected.get("human_messages", []) if since <= h["ts"] <= now]
    # #606: the time each issue was actually done -- its close, or the merge of an MR that closed
    # it -- caps both its waiting span (below) and its idle polling. After the cap, a crew still
    # holding a stale record and polling it is idle on nothing, so that polling is dropped and the
    # wait is reclassified `No issue held` (review of !657, `design-one-way-door`).
    end_caps: dict[str, float] = {}

    def _cap(k: str, t: float | None) -> None:
        if t and (k not in end_caps or t < end_caps[k]):
            end_caps[k] = t

    for ikey, meta in gl_issues.items():
        _cap(ikey, meta.get("closed"))
    for mrkey, mrow in gl_mrs.items():
        # Only a merge that actually closes the issue ends its waiting. An MR linked to an issue
        # only by its `issue-N` branch name (no `Closes #N`) leaves the issue open, so its merge
        # must not cap the issue -- else later waiting and polling vanish while the issue is still
        # open (#606, review of !657, `corruption`).
        if mrow.get("merged"):
            repo = mrkey.rsplit(":", 1)[0] if ":" in mrkey else None
            for n in mrow.get("closes") or []:
                _cap(key_of(n, repo), mrow.get("merged"))
    for a in attempts:
        pi = a.get("polling_issue")
        if pi is not None:
            cap = end_caps.get(key_of(pi, a.get("repo")))
            if cap is not None and a["end"] > cap:
                a["polling_issue"], a["idle_wait"] = None, IDLE_NO_ITEM
    usd = lambda c: round(c * usd_per_credit, 6)  # noqa: E731

    total = sum(a["credits"] for a in attempts)
    unmetered = sum(1 for a in attempts if not a["metered"] and a["source"] != "background")
    wasted = [a for a in attempts if a["outcome"] in WASTED_OUTCOMES]
    attributed = sum(a["credits"] for a in attempts if a["issue"] is not None)
    patrol = [a for a in attempts if a["stage"] == PATROL]
    # #606: idle polls are Patrol (issue is None), so they never enter an issue's work cost,
    # tier median or runaway mark. The issue row shows them separately in a Polling column.
    polling_by_key: dict[str, float] = defaultdict(float)
    for a in attempts:
        if a.get("polling_issue") is not None:
            polling_by_key[key_of(a["polling_issue"], a.get("repo"))] += a["credits"]

    def stage_of(a: dict[str, Any]) -> str:
        if a["stage"]:
            return a["stage"]
        return {"subagent": "Subagent", "background": "Overhead", "cron": "Cron",
                "ci": "CI agent"}.get(a["source"], "Chat")

    # Local calendar days of the window, every day present (zero when idle).
    # #608: the charts keep every day of the window (zero before the first gateway turn); the
    # numbers cover the days from `first_day`, the first gateway turn's.
    first_day = datetime.fromtimestamp(since, tz=zinfo).date()
    chart_day = datetime.fromtimestamp(window_since, tz=zinfo).date()
    last_day = datetime.fromtimestamp(now, tz=zinfo).date()
    day_keys = [(chart_day + timedelta(days=i)).isoformat() for i in range((last_day - chart_day).days + 1)]
    midnight = datetime.fromtimestamp(now, tz=zinfo).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    # Spend by day x stage / model / source / agent.
    daily: dict[str, dict[str, dict[str, float]]] = {dim: {d: {} for d in day_keys}
                                                     for dim in ("stage", "model", "source", "agent")}
    breakdown: dict[str, dict[str, dict[str, float]]] = {dim: {} for dim in daily}
    for a in attempts:
        d = _day(a["end"], zinfo)
        for dim, key in (("stage", stage_of(a)), ("model", a["model"] or "unknown"),
                         ("source", a["source"]), ("agent", _agent_of(a, crew_names))):
            bucket = daily[dim].setdefault(d, {})
            bucket[key] = bucket.get(key, 0.0) + a["credits"]
            b = breakdown[dim].setdefault(key, {"credits": 0.0, "attempts": 0, "ms": 0})
            if dim == "agent" and (a.get("slot") or "").startswith("crew") and a["source"] not in ("ci", "subagent",
                                                                                                    "background", "cron"):
                b["id"] = _crew_id(a.get("slot") or "")
            b["credits"] += a["credits"]
            b["attempts"] += 1
            b["ms"] += a["agent_ms"]

    # Burn series: hourly for windows up to two days, daily otherwise; every bucket present.
    step = 3600 if days <= 2 else 86400
    if step == 3600:
        # #647 (review of !677): from the window's own start, local midnight, so a zone with a
        # half-hour offset starts its first bucket at its midnight and not at a UTC hour.
        edges = list(range(int(window_since), int(now) + 1, 3600))
        if day and now < real_now and len(edges) > 1 and edges[-1] >= now:
            edges.pop()  # a finished day ends at its midnight: no bucket of the next day (review of !677)
    else:
        edges = [datetime.fromisoformat(d).replace(tzinfo=zinfo).timestamp() for d in day_keys]
    burn = [0.0] * len(edges)
    for a in attempts:
        i = max(0, min(len(edges) - 1, _bucket(edges, a["end"])))
        burn[i] += a["credits"]
    # Review of !677: the last hour is the last hour, also when the window started less than an
    # hour ago (Today at 00:30); a picked past day has none.
    hour = [a for a in collected["attempts"] if now - 3600 <= a["end"] <= now]
    hour += [a for a in (forge_res or {}).get("attempts", []) if now - 3600 <= a["end"] <= now]
    last_hour = 0.0 if day else sum(a["credits"] for a in hour)
    today = sum(a["credits"] for a in attempts if a["end"] >= midnight)

    # Time by stage: running = agent turn time; waiting = radar waiting phases + CI queue.
    stages: dict[str, dict[str, float]] = defaultdict(lambda: {"running_ms": 0, "waiting_ms": 0,
                                                               "credits": 0.0, "attempts": 0})
    for a in attempts:
        s = stages[stage_of(a)]
        s["running_ms"] += a["agent_ms"]
        s["credits"] += a["credits"]
        s["attempts"] += 1
        s["waiting_ms"] += a.get("queued_ms", 0)
    # #606: `end_caps` (computed above) also ends a waiting span when the item was done -- the
    # issue's close, or the merge of an MR that closed it -- not at `now`.
    intervals = _radar_intervals(radar, now, end_caps)
    issue_wait: dict[str, float] = defaultdict(float)
    issue_approval_radar: set[str] = set()
    for issue, spans in intervals.items():
        for phase, start_ts, end_ts in spans:
            lo, hi = max(start_ts, since), min(end_ts, now)
            if hi <= lo or phase not in WAITING_PHASES:
                continue
            stages[RADAR_STAGE.get(phase, phase)]["waiting_ms"] += (hi - lo) * 1000
            issue_wait[issue] += (hi - lo) * 1000
            if phase == "awaiting-merge":
                issue_approval_radar.add(issue)

    # Outcomes (RoaM "repeat attempts"): what failed turns cost.
    outcomes: dict[str, dict[str, float]] = defaultdict(lambda: {"attempts": 0, "ms": 0, "credits": 0.0,
                                                                 "unmetered": 0})
    for a in wasted:
        o = outcomes[a["outcome"]]
        o["attempts"] += 1
        o["ms"] += a["agent_ms"]
        o["credits"] += a["credits"]
        o["unmetered"] += 0 if a["metered"] else 1

    # Per issue.
    issues: dict[str, dict[str, Any]] = {}
    for a0 in attempts:
        # #607: a run of a merge request that closes several issues: an even share on each issue's row.
        targets = a0.get("issues") or [a0["issue"]]
        part = 1 / len(targets)
        for n in targets:
            a = {**a0, "issue": n, "credits": a0["credits"] * part, "agent_ms": int(a0["agent_ms"] * part)}
            is_patrol = a["issue"] is None and a["stage"] == PATROL
            key = key_of(a["issue"], a.get("repo")) if a["issue"] is not None else (PATROL_ROW if is_patrol else UNATTRIBUTED)
            row = issues.setdefault(key, {"issue": a["issue"], "repo": a.get("repo") if a["issue"] is not None else None,
                                          "key": key, "label": "crew patrol" if is_patrol else "",
                                          "credits": 0.0, "agent_ms": 0, "attempts": 0,
                                          "wasted_credits": 0.0, "stages": {}, "sources": {}, "mrs": set(),
                                          "human": 0, "unmetered": 0, "first": a["ts"], "last": a["end"],
                                          "crew_turns": 0, "review_runs": 0, "review_timed_out": 0,
                                          "_rounds": defaultdict(int)})
            row["credits"] += a["credits"]
            # #608: whether a crew worked it here at all, and its review jobs, rounds and timeouts.
            if a["source"] != "ci":
                row["crew_turns"] += 1
            elif stage_of(a) == common.REVIEW_CI_STAGE:
                row["review_runs"] += 1
                row["_rounds"][a.get("agent") or ""] += 1
                row["review_timed_out"] += 1 if a.get("timed_out") else 0
            row["agent_ms"] += a["agent_ms"]
            row["attempts"] += 1
            row["unmetered"] += 0 if a["metered"] or a["source"] == "background" else 1
            if a["outcome"] in WASTED_OUTCOMES:
                row["wasted_credits"] += a["credits"]
            st = stage_of(a)
            row["stages"][st] = row["stages"].get(st, 0.0) + a["credits"]
            row["sources"][a["source"]] = row["sources"].get(a["source"], 0.0) + a["credits"]
            if a.get("mr"):
                row["mrs"].add(a["mr"])
            row["first"] = min(row["first"], a["ts"])
            row["last"] = max(row["last"], a["end"])
    # #606 (review of !657): a polling-only issue -- polled while it waited but not worked in the
    # window -- still gets a row, so its Polling is visible and its drill-down reachable.
    for a in attempts:
        pi = a.get("polling_issue")
        if pi is None:
            continue
        key = key_of(pi, a.get("repo"))
        if key not in issues:
            issues[key] = {"issue": pi, "repo": a.get("repo"), "key": key, "label": "",
                           "credits": 0.0, "agent_ms": 0, "attempts": 0, "wasted_credits": 0.0,
                           "stages": {}, "sources": {}, "mrs": set(), "human": 0, "unmetered": 0,
                           "first": a["ts"], "last": a["end"], "polling_only": True,
                           "crew_turns": 0, "review_runs": 0, "review_timed_out": 0, "_rounds": {}}
    for h in humans:
        key = key_of(h["issue"], h.get("repo")) if h["issue"] is not None else UNATTRIBUTED
        if key in issues:
            issues[key]["human"] += 1
    issue_rows = []
    # #607: a merge request that closes several issues is on each of their rows, with its human
    # events; the tier totals count those events once (review of !634). Per row: its own human
    # messages and the merge requests it shows.
    own_human: dict[str, int] = {}
    row_mrs: dict[str, list[str]] = {}
    for key, row in issues.items():
        meta = gl_issues.get(key, {})
        mrs = sorted(row.pop("mrs") | set(meta.get("mrs", [])))
        rounds = row.pop("_rounds")
        own_human[key] = row["human"]
        row_mrs[key] = [key_of(m, row["repo"]) for m in mrs if key_of(m, row["repo"]) in gl_mrs]
        mr_meta = [gl_mrs[key_of(m, row["repo"])] for m in mrs if key_of(m, row["repo"]) in gl_mrs]
        # Approval wait: the crew's awaiting-merge span when it recorded one, else
        # the forge's last-green-pipeline-to-merge. Never both: they measure the same wait.
        approval = 0 if key in issue_approval_radar else sum(m.get("approval_wait_ms", 0) for m in mr_meta)
        row.update(
            mrs=mrs,
            merged_mrs=[m["iid"] for m in mr_meta if m.get("merged")],
            # #607: a merge request of it whose read stopped at a bound: its cost may be more.
            incomplete=any(bool(m.get("incomplete")) for m in mr_meta),
            usd=usd(row["credits"]),
            wasted_usd=usd(row["wasted_credits"]),
            # #606: the idle spend of turns that only polled this issue, shown apart from its work.
            polling_credits=round(polling_by_key.get(key, 0.0), 4),
            polling_usd=usd(polling_by_key.get(key, 0.0)),
            title=meta.get("title", ""),
            state=meta.get("state", ""),
            tier=meta.get("tier", ""),
            url=meta.get("url", ""),
            lead_ms=meta.get("lead_ms"),
            # #307: with nothing read, the wait for approval is unknown unless the crew recorded it.
            waiting_ms=None if (unread or row["repo"] in unread_repos) and key not in issue_approval_radar
            else issue_wait.get(key, 0) + approval,
            ci_ms=None if unread or row["repo"] in unread_repos else sum(m.get("ci_ms", 0) for m in mr_meta),
            human=row["human"] + sum(mr_human(m) for m in mr_meta),
            # #608: the most review runs of one reviewer on it: how many rounds it took.
            review_rounds=max(rounds.values(), default=0),
            # #608: an issue only the code host's review runs reached here: no crew turn of it was
            # collected (worked before the window, or by a gateway this page does not read). Its
            # cost is not a task's cost, so it is listed apart and kept out of the counts and tiers.
            review_only=row["issue"] is not None and not row.get("polling_only") and row["crew_turns"] == 0,
        )
        issue_rows.append(row)
    issue_rows.sort(key=lambda r: (r["issue"] is None, r["label"] == "", -r["credits"]))

    tiers: dict[str, dict[str, Any]] = defaultdict(lambda: {"issues": 0, "credits": 0.0, "agent_ms": 0,
                                                            "lead_ms": 0, "lead_n": 0, "human": 0,
                                                            "done": 0, "costs": []})
    counted_mrs: set[str] = set()  # a merge request's human events go to one tier row, once
    for r in issue_rows:
        # #319: a task of a repository the code host did not answer for has no known tier.
        if r["issue"] is None or r.get("repo") in unread_repos or r.get("polling_only") or r["review_only"]:
            continue
        t = tiers[r["tier"] or "untiered"]
        t["issues"] += 1
        t["credits"] += r["credits"]
        t["agent_ms"] += r["agent_ms"]
        fresh = [m for m in row_mrs[r["key"]] if m not in counted_mrs]
        counted_mrs.update(fresh)
        t["human"] += own_human[r["key"]] + sum(mr_human(gl_mrs[m]) for m in fresh)
        t["costs"].append(r["credits"])
        t["done"] += 1 if r["state"] == "closed" or r["merged_mrs"] else 0
        if r["lead_ms"]:
            t["lead_ms"] += r["lead_ms"]
            t["lead_n"] += 1
    tier_rows = []
    for k, v in sorted(tiers.items()):
        costs = sorted(v.pop("costs"))
        mid = len(costs) // 2
        median = costs[mid] if len(costs) % 2 else (costs[mid - 1] + costs[mid]) / 2
        tier_rows.append({"tier": k, **v, "median_credits": median, "max_credits": costs[-1]})
    medians = {t["tier"]: t["median_credits"] for t in tier_rows}
    for r in issue_rows:
        tier_median = medians.get(r["tier"] or "untiered")
        # A runaway: well above its tier's typical cost (needs a peer to compare against).
        r["runaway"] = bool(not unread and r.get("repo") not in unread_repos and r["issue"] is not None
                            and not r.get("review_only") and not r.get("polling_only")
                            and tier_median and r["credits"] > 2.5 * tier_median
                            and tiers_size(tier_rows, r["tier"] or "untiered") >= 3)

    by_model: dict[str, dict[str, float]] = defaultdict(lambda: {"credits": 0.0, "attempts": 0, "ms": 0})
    for a in attempts:
        m = by_model[(a["model"] or "unknown") + " / " + stage_of(a)]
        m["credits"] += a["credits"]
        m["attempts"] += 1
        m["ms"] += a["agent_ms"]

    merged_mrs: int | None = sum(1 for m in gl_mrs.values() if m.get("merged") and since <= m["merged"] <= now)
    # #319: with one repository of several unread, a page-wide count from the others would look
    # whole while it covers part of the spend: unknown, as with none read.
    if unread or unread_repos:
        merged_mrs = None
    # #307: the tasks the crews finished, from their own records: what the page counts when
    # the code host cannot say which issues have a merged MR.
    resolved_by_crews = len({key_of(r["issue"], r.get("repo")) for r in radar
                             if r["issue"] is not None and r["phase"] == "resolved" and since <= r["ts"] <= now})
    # #308: the days the average divides by: from the local day of the first run in the
    # window to today, not the whole window when the factory is younger than it.
    first_run = min((a["ts"] for a in attempts), default=None)
    active_days = 0
    if first_run is not None:
        active_days = (last_day - max(first_day, datetime.fromtimestamp(first_run, tz=zinfo).date())).days + 1
    # #308: what the spend that was no task's work went to, in credits.
    unattributed = {"patrol": 0.0, "chat": 0.0, "helpers": 0.0, "other": 0.0}
    for a in attempts:
        if a["issue"] is not None:
            continue
        part = ("patrol" if a["stage"] == PATROL else "helpers" if a["source"] == "subagent"
                else "chat" if _agent_of(a) == "Chat" else "other")
        unattributed[part] += a["credits"]
    # #608: rework, the spend a first right answer would have saved: every AI review run of a
    # merge request after that reviewer's first run of it (the rounds after the first), and the
    # crew turns that fixed a review finding or a merge conflict ("Review fixes"). A review whose
    # first round ran before the window starts its count at the first round in the window.
    reviewed: set[tuple[str, str]] = set()
    rework_review = 0.0
    for a in sorted((a for a in attempts if a["source"] == "ci" and stage_of(a) == common.REVIEW_CI_STAGE),
                    key=lambda a: a["ts"]):
        k = (key_of(a.get("mr"), a.get("repo")), a.get("agent") or "")
        if k in reviewed:
            rework_review += a["credits"]
        reviewed.add(k)
    rework_crew = sum(a["credits"] for a in attempts if a["source"] != "ci" and stage_of(a) == REVIEW_FIX_STAGE)
    # #608: the last 7 days beside the window's average, so a recent change shows.
    week_day = max(first_day, last_day - timedelta(days=6))
    week_since = datetime.combine(week_day, datetime.min.time(), tzinfo=zinfo).timestamp()
    last7 = sum(a["credits"] for a in attempts if a["end"] >= week_since)
    last7_days = (last_day - week_day).days + 1
    # #547: the repository's setup and factory upkeep: the runs of its design chats and of the
    # chats that named it (routes._tag_local), apart from its crews' work.
    upkeep = sum(a["credits"] for a in attempts if a.get("via") in ("design", "setup"))
    # #547: on a page of several repositories, the spend that has no repository; it is never
    # added to one. None where every run is one repository's (one repository, or one chosen).
    no_repo = (sum(a["credits"] for a in attempts if a.get("repo") is None)
               if any("repo" in a for a in attempts) else None)
    return {
        "generated_at": real_now,
        "window_days": window,
        "day": day or "",
        "since": since,
        "until": now,
        "tz": getattr(zinfo, "key", "UTC"),
        "usd_per_credit": usd_per_credit,
        "budget_usd": budget_usd,
        "kpis": {
            "credits": round(total, 4),
            "usd": usd(total),
            "today_credits": round(today, 4),
            "today_usd": usd(today),
            "last_hour_credits": round(last_hour, 4),
            "last_hour_usd": usd(last_hour),
            "agent_ms": sum(a["agent_ms"] for a in attempts),
            "attempts": len(attempts),
            "wasted_credits": round(sum(a["credits"] for a in wasted), 4),
            "wasted_usd": usd(sum(a["credits"] for a in wasted)),
            "attributed_share": round(attributed / total, 3) if total else 0.0,
            "patrol_credits": round(sum(a["credits"] for a in patrol), 4),
            "patrol_usd": usd(sum(a["credits"] for a in patrol)),
            "patrol_turns": len(patrol),
            # #477: what started the idle turns, and how many turns the stall check started.
            "patrol_timer_turns": sum(1 for a in patrol if a.get("wake") == "timer"),
            "patrol_signal_turns": sum(1 for a in patrol if a.get("wake") in ("signal", "stalled")),
            "stalled_wakes": len({a["id"].split("/")[0] for a in attempts if a.get("wake") == "stalled"}),
            "issues": sum(1 for r in issue_rows if r["issue"] is not None and not r.get("polling_only")
                          and not r["review_only"]),
            # #608: the issues only review runs reached here, listed apart.
            "review_only_issues": sum(1 for r in issue_rows if r.get("review_only")),
            "merged_mrs": merged_mrs,
            "resolved_by_crews": resolved_by_crews,
            "usd_per_merged_mr": usd(total / merged_mrs) if merged_mrs else None,
            "human_interventions": None if unread_repos else len(humans) + sum(mr_human(m) for m in gl_mrs.values()),
            "unmetered_attempts": unmetered,
            "active_days": active_days,
            # #608: the days every number covers (from the first gateway turn in the window), and
            # the window that was asked for.
            "covered_since": since,
            "window_since": window_since,
            "last7_credits": round(last7, 4),
            "last7_usd": usd(last7),
            "last7_days": last7_days,
            "rework_credits": round(rework_review + rework_crew, 4),
            "rework_usd": usd(rework_review + rework_crew),
            "rework_review_usd": usd(rework_review),
            "rework_crew_usd": usd(rework_crew),
            "unattributed": {k: round(v, 4) for k, v in unattributed.items()},
            "upkeep_credits": round(upkeep, 4),
            "upkeep_usd": usd(upkeep),
            "no_repo_credits": None if no_repo is None else round(no_repo, 4),
            "no_repo_usd": None if no_repo is None else usd(no_repo),
        },
        "burn": {"step_s": step, "points": [{"t": e, "credits": round(c, 4)} for e, c in zip(edges, burn)]},
        "daily": {dim: [{"day": d, **v} for d, v in sorted(rows.items())] for dim, rows in daily.items()},
        "breakdown": {dim: _ranked(rows) for dim, rows in breakdown.items()},
        "stages": sorted(({"stage": k, **v} for k, v in stages.items()), key=lambda r: -r["credits"]),
        "outcomes": sorted(({"outcome": k, **v} for k, v in outcomes.items()), key=lambda r: -r["credits"]),
        # #606: the idle (patrol) spend split into sub-rows by what the crew was waiting on.
        "idle": _idle_rows(patrol, usd),
        "issues": issue_rows,
        "tiers": tier_rows,
        "models": sorted(({"key": k, **v} for k, v in by_model.items()), key=lambda r: -r["credits"]),
        "coverage": {
            "sources": sorted({a["source"] for a in attempts}),
            "forge": _FORGE_LABEL.get(str((forge_res or {}).get("forge") or "gitlab"), "") if forge_res else "",
            # #569: a first read is a notice, not an error; routes._merge already leaves first-read
            # repositories out of the error of several, so another one's error stands.
            "forge_error": "" if unread and (forge_res or {}).get("cause") == "first_read" else (forge_res or {}).get("error", ""),
            # #307: nothing was read from the code host, and why (common.CAUSES, or token_file).
            "forge_unread": unread,
            "forge_cause": str((forge_res or {}).get("cause") or "") if unread else "",
            # #517: where the radar's reason is put right (its app-account row), when it sends one.
            "forge_fix": str((forge_res or {}).get("fix") or "") if unread else "",
            # #322: when not the whole window was read, the updatedAt back to which every newer MR was.
            "forge_mrs_reach": (forge_res or {}).get("mrs_reach"),
            # #322: review jobs whose kiro-usage records were read, and from when on they are known.
            "forge_review": review_badge((forge_res or {}).get("review"), usd_per_credit),
            # #569: the repositories whose first read has not ended (repo, mrs, mrs_total, ci,
            # ci_total), and when the last read of the code host ended (the page's "Updated").
            "forge_first_read": list((forge_res or {}).get("first_read") or []),
            "forge_read_at": (forge_res or {}).get("read_at"),
            "radar_events": sum(1 for r in radar if since <= r["ts"] <= now),
            "unmetered_attempts": unmetered,
        },
    }


def tiers_size(rows: list[dict[str, Any]], tier: str) -> int:
    return next((r["issues"] for r in rows if r["tier"] == tier), 0)


def _bucket(edges: list[float], ts: float) -> int:
    """Index of the last edge <= ts (edges ascending)."""
    lo, hi = 0, len(edges) - 1
    if ts < edges[0]:
        return 0
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if edges[mid] <= ts:
            lo = mid
        else:
            hi = mid - 1
    return lo

"""Factory cost collector: Kiro Crew local records (+ optional forge data) -> attempt rows.

Pure stdlib, read-only. One "attempt" row per agent turn, RoaM-style, so every
panel is a fold over one list:

    {id, ts, end, source, slot, session, agent, model, credits, metered,
     agent_ms, outcome, issue, mr, stage, attribution, human}

Sources (all under the Kiro Crew data home, default ~/.kiro/crew):
  crew-log/sessions/<unit>/log.jsonl  per-session event log: turn/completed carries
      credits + duration; message/received gives human interventions; radar/recorded
      (Issue Radar crews) gives issue number + phase; ledger/recorded gives the
      session ledger's artifacts (our tagging convention: artifacts.issue / .stage, and
      #547 artifacts.repo: the radar binding a setup chat works on, from that record on).
  usage/tokens/YYYY-MM-DD.jsonl       per-turn usage rows; used ONLY for slots that
      have no crew log (subagents, background calls), so nothing is counted twice.
  subagents/<id>/state.json           parent_session of a subagent, to inherit the
      parent's issue/stage at spawn time.
  crons.json                          cron job names (stage label for cron turns).
CI usage records (kirocrew.ci-usage/v1) and forge timings are merged by forge.py.

Rules that keep the numbers honest (borrowed from Kiro Crew's own projection):
  * absent credits are UNKNOWN, never zero: metered=False rows are counted separately;
  * a row is attributed only by evidence, and `attribution` says which evidence.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

USD_PER_CREDIT_DEFAULT = 0.02  # Kiro Power: $200 / 10,000 credits

# Text prefixes of automation messages that arrive as "user" messages.
_AUTOMATION_PREFIXES = (
    "[auto-nudge",
    "[Subagent",
    "[subagent",
    "[Cron notification",
    "=== Restored Context",
    "[Hook context",
)
# Issue references we accept as evidence, in priority order.
_ISSUE_PATTERNS = (
    re.compile(r"/-/issues/(\d+)"),
    re.compile(r"/issues/(\d+)"),
    re.compile(r"\bissue[-_ ]?#?(\d+)\b", re.I),
    re.compile(r"(?<![\w/])#(\d+)\b"),
)
_MR_PATTERNS = (
    re.compile(r"/-/merge_requests/(\d+)"),
    re.compile(r"/pull/(\d+)\b"),  # a GitHub pull request URL
    re.compile(r"(?<![\w/])!(\d+)\b"),
    re.compile(r"\bmr[-_ ]?(\d+)\b", re.I),
)


# Issue Radar phases -> dashboard stages. Waiting phases are where the item is not
# being worked by the agent; their wall-clock is "waiting", not "running".
#: #608: the crew stage of an issue waiting for its pipeline (it was "CI", which read like the CI
#: jobs themselves; those are "AI review (CI)" and "Replay (CI)", common.ci_stage).
CI_WAIT_STAGE = "Waiting for CI"
RADAR_STAGE = {
    "selected": "Triage",
    "claimed": "Triage",
    "investigating": "Investigate",
    "implementing": "Implement",
    "awaiting-ci": CI_WAIT_STAGE,
    "addressing-review": "Review fixes",
    "awaiting-merge": "Approval",
    "awaiting-reply": "Waiting for reporter",
    "resolved": "Done",
    "skipped": "Skipped",
    "yielded": "Handed back",
    "handed-back": "Handed back",
    "preempted": "Preempted",
}
WAITING_PHASES = {"awaiting-ci", "awaiting-merge", "awaiting-reply"}
# What the agent was DOING in a turn that recorded this phase. A crew writes
# claimed -> implementing -> awaiting-ci inside one long turn, so the phase held at
# turn END ("awaiting-ci") would charge the whole implementation to CI. Terminal
# phases describe the work that led to them: a skip follows an investigation, a
# resolve follows the last CI/merge check.
TURN_PHASE_STAGE = {
    "selected": "Triage",
    "claimed": "Triage",
    "investigating": "Investigate",
    "implementing": "Implement",
    "awaiting-ci": CI_WAIT_STAGE,
    "addressing-review": "Review fixes",
    "awaiting-merge": "Approval",
    "awaiting-reply": "Triage",
    "resolved": "Approval",
    "skipped": "Investigate",
    "yielded": "Triage",
    "handed-back": "Triage",
    "preempted": "Triage",
}
# A record whose event_kind names work decides the stage whatever its phase (#648): a crew
# that takes an issue and writes the change in one turn records (claimed, claim) then
# (awaiting-ci, implement) and records no `implementing` phase, so reading the phase alone
# charged that turn to Triage/Waiting for CI instead of Implement. A kind that names no work
# (claim, ci, merge, yield, a bare progress line) keeps the stage of its phase, as before.
KIND_OVERRIDE = {"implement": "Implement", "investigate": "Investigate",
                 "review": "Review fixes", "conflict": "Review fixes"}
KIND_STAGE = {"claim": "Triage", "investigate": "Investigate", "implement": "Implement",
              "ci": CI_WAIT_STAGE, "merge": "Approval", "skip": "Investigate", "yield": "Triage"}
# #606: a turn worked an issue when it drove the issue forward (a phase change) or recorded one
# of these editing/active kinds. A turn with neither, and no phase change, is idle -- a poll --
# however many items the crew holds, and its spend is Patrol, not the held issue's.
WORKING_KINDS = {"claim", "investigate", "implement", "review", "conflict"}
# Idle turns are sub-labelled by the waiting phase the crew held at turn end.
IDLE_WAIT_LABEL = {"awaiting-ci": "Waiting for CI", "awaiting-merge": "Waiting for approval",
                   "awaiting-reply": "Waiting for the reporter"}
IDLE_NO_ITEM = "No issue held"
# When one turn touched several stages of one issue, the turn is charged to the
# most hands-on one.
STAGE_PRIORITY = ["Implement", "Review fixes", "Investigate", "Triage", CI_WAIT_STAGE, "Approval"]
# #606: when one turn recorded several issues, a record that only did the bookkeeping of a
# held issue (marking it resolved, or a CI/merge check) is not where the turn's work went.
# Such records take a small fixed share each (capped overall); the issue(s) actually worked --
# a hands-on stage -- take the rest. With no worked issue, the turn is split evenly as before.
WORKED_STAGES = {"Implement", "Review fixes", "Investigate", "Triage"}
BOOKKEEPING_SHARE = 0.03
BOOKKEEPING_CAP = 0.10
PATROL = "Patrol"  # crew turns that touched no issue: queue sweeps while idle
#: #608: the gateway's memory consolidation calls (Kiro Crew's `_consolidate` session key).
CONSOLIDATE_SLOT = "_consolidate"
MEMORY_STAGE = "Memory consolidation"
#: #308: a phase word a crew wrote that is not one of the factory's phases ("done") is
#: counted here, never shown as a stage of its own.
OTHER_STAGE = "Other stage"  # not "Other": that is the folded row of a ranked list


def stage_of_phase(phase: str, turn: bool = True) -> str:
    """The stage of a crew's recorded *phase*: what the turn did (*turn*), or what the issue
    was in (``RADAR_STAGE``). A phase that is in neither table is :data:`OTHER_STAGE`."""
    if turn and phase in TURN_PHASE_STAGE:
        return TURN_PHASE_STAGE[phase]
    return RADAR_STAGE.get(phase, OTHER_STAGE)


try:  # the crew's own definition when running inside the gateway
    from kiro_crew.crew_log.entry_types import RADAR_TERMINAL_PHASES as _HOST_TERMINAL
except Exception:  # noqa: BLE001 - tests and the manual probe run without Kiro Crew
    _HOST_TERMINAL = frozenset()
TERMINAL_PHASES = {"resolved", "skipped", "yielded", "handed-back", "preempted"} | set(_HOST_TERMINAL)
# Turn outcomes that make the spend "wasted" (RoaM: failed/died/timeout/stopped).
# #606: a turn killed by its ceiling reports stop_reason `timeout`; it produced nothing, so it is
# wasted like a failed or cancelled one.
WASTED_OUTCOMES = {"failed", "cancelled", "interrupted", "max_tokens", "refusal", "timeout"}


def data_home() -> Path:
    return Path(os.environ.get("KIROCREW_HOME") or Path.home() / ".kiro" / "crew")


@dataclass
class Attempt:
    id: str
    ts: float  # turn start, epoch seconds
    end: float
    source: str  # session | subagent | cron | background | ci
    slot: str
    session: str = ""
    agent: str = ""
    model: str = ""
    credits: float = 0.0
    metered: bool = False
    agent_ms: int = 0
    outcome: str = ""
    issue: int | None = None
    mr: int | None = None
    stage: str = ""
    attribution: str = ""  # radar | ledger | text | parent | ci | patrol | none
    human: bool = False  # the turn was started by a human message
    #: What started a crew's turn (#477): "timer" (the idle loop's `[auto-nudge cycle N]`),
    #: "signal" (a watcher wake, `[crew wake: ...]`), "stalled" (a wake whose reasons
    #: include the stall check's `#N stalled (...)`), or "" (anything else).
    wake: str = ""
    #: #547: the radar binding the chat named in its session ledger (``artifacts.repo``) before
    #: this run, or "". Only a binding the radar serves counts (``routes._tag_local``).
    bound: str = ""
    #: #606: for an idle (patrol) turn, the waiting the crew held at turn end -- "Waiting for CI",
    #: "Waiting for approval", "Waiting for the reporter" or "No item" -- so the idle tile can
    #: show sub-rows. "" for a working turn.
    idle_wait: str = ""
    #: #606: the issue the crew was polling while idle (held a waiting phase but did no work).
    #: Its credits are Patrol's, not the issue's; the issue row shows them in a Polling column.
    polling_issue: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class _Tag:
    issue: int | None = None
    mr: int | None = None
    stage: str = ""
    how: str = ""


@dataclass
class _State:
    """Evidence carried along one slot, across the logs Kiro Crew starts for it."""

    tag: _Tag = field(default_factory=_Tag)
    ledger_tag: _Tag = field(default_factory=_Tag)
    # Issue Radar items the crew holds: issue -> (phase, last time touched). A crew can
    # hold several items (one being edited, others waiting for CI or merge).
    radar_items: dict[int, tuple[str, float]] = field(default_factory=dict)
    mr_by_issue: dict[int, int] = field(default_factory=dict)
    #: #547: the binding of the newest ``artifacts.repo`` the slot's ledger recorded, or "".
    bound: str = ""


@dataclass
class SessionRead:
    unit: str
    slot: str
    agent: str
    cwd: str
    attempts: list[Attempt] = field(default_factory=list)
    # radar phase intervals: (issue, phase, start_ts)
    radar: list[tuple[int, str, float]] = field(default_factory=list)
    spawns: dict[str, _Tag] = field(default_factory=dict)  # subagent id -> tag at spawn
    spawn_bound: dict[str, str] = field(default_factory=dict)  # #547: subagent id -> bound at spawn
    # (ts, tag, bound); None where the message's turn was not a person's (#608)
    human_messages: list[tuple[float, _Tag, str] | None] = field(default_factory=list)


def _first_int(patterns: Iterable[re.Pattern[str]], *texts: str) -> int | None:
    for pat in patterns:
        for text in texts:
            if not text:
                continue
            m = pat.search(text)
            if m:
                return int(m.group(1))
    return None


def _finite(raw: Any) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    v = float(raw)
    return v if math.isfinite(v) and v >= 0 else None


def _int(raw: Any) -> int:
    v = _finite(raw)
    return int(v) if v is not None else 0


def _digits(raw: Any) -> int | None:
    s = str(raw if raw is not None else "").strip().lstrip("#!")
    return int(s) if s.isdigit() else None


def _read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    try:
        with path.open("rb") as fh:
            for raw in fh:
                try:
                    obj = json.loads(raw)
                except ValueError:
                    continue  # torn tail line of a live log
                if isinstance(obj, dict):
                    yield obj
    except OSError:
        return


#: #547: the shape of a radar binding id (as Factory Costs' ``repo`` parameter takes it).
_BINDING = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")

_STALLED = re.compile(r"#\d+ stalled \(")


def wake_of(text: str) -> str:
    """What a crew turn's message says started it (#477): ``timer``, ``signal``, ``stalled``
    or ``""``. Only the message's first line counts, where the runtime writes the wake."""
    head = text.lstrip().split("\n", 1)[0]
    if head.startswith("[auto-nudge cycle"):
        return "timer"
    if head.startswith("[crew wake:"):
        return "stalled" if _STALLED.search(head) else "signal"
    return ""


def _is_automation(text: str) -> bool:
    head = text.lstrip()[:64]
    return any(head.startswith(p) for p in _AUTOMATION_PREFIXES)


def _issue_in_text(text: str, project: str) -> int | None:
    """Issue evidence in free text. URLs count only when they point at the configured
    project, so a link to another repo's issue does not claim the turn."""
    if project:
        m = re.search(re.escape(project.strip("/")) + r"/(?:-/)?issues/(\d+)", text)  # GitLab or GitHub
        if m:
            return int(m.group(1))
        return _first_int(_ISSUE_PATTERNS[2:3], text)
    return _first_int(_ISSUE_PATTERNS[:3], text)


def _log_order(log: Path) -> tuple[str, float]:
    """(slot, first event time) from the head of a log, to chain one slot's logs."""
    slot, first = "", 0.0
    for i, e in enumerate(_read_jsonl(log)):
        if e.get("type") == "session":
            slot = str(e.get("slot") or "")
        elif e.get("time") is not None:
            first = (_finite(e.get("time")) or 0.0) / 1000.0
            break
        if i > 20:
            break
    return slot, first


def read_session(log: Path, cron_names: dict[str, str], state: _State | None = None,
                 project: str = "") -> SessionRead | None:
    """Fold one crew-log unit into attempts, carrying the evidence tag forward.

    ``state`` carries tags from the previous log of the same slot and is updated in place.
    """
    st = state or _State()
    open_turns: dict[int, dict[str, Any]] = {}
    in_turn = False
    turn_events: list[tuple[int, str]] = []  # (issue, stage) recorded inside the open turn
    turn_worked = False  # #606: a phase change or an editing kind was recorded this turn
    sess: SessionRead | None = None

    for e in _read_jsonl(log):
        typ = e.get("type")
        d = e.get("data") if isinstance(e.get("data"), dict) else {}
        t = (_finite(e.get("time")) or 0.0) / 1000.0
        if typ == "session":
            slot = str(e.get("slot") or "")
            sess = SessionRead(
                unit=log.parent.name, slot=slot, agent=str(e.get("agent") or ""),
                cwd=str(e.get("cwd") or ""),
            )
            # Worktree path or branch-like cwd is weak but real evidence.
            n = _first_int(_ISSUE_PATTERNS[:3], sess.cwd)
            if n is not None and st.tag.how in ("", "text"):
                st.tag = _Tag(issue=n, how="text")
            continue
        if sess is None:
            continue
        if typ == "radar/recorded":
            num = d.get("number")
            phase = d.get("phase")
            if not isinstance(num, int) or isinstance(num, bool):
                continue  # queue sweep: no issue
            kind = str(d.get("event_kind") or "")
            held = st.radar_items.get(num)
            if kind in KIND_OVERRIDE:
                stage = KIND_OVERRIDE[kind]     # a work-naming kind decides, whatever the phase (#648)
            elif isinstance(phase, str):
                stage = stage_of_phase(phase)
            elif held:
                stage = stage_of_phase(held[0])
            else:
                stage = KIND_STAGE.get(kind, "")
            # #606: the crew worked the issue this turn if it drove a phase change (a phase
            # differing from the one held) or recorded an editing/active kind. A repeated phase
            # or a bare status progress line is not work -- the turn is a poll.
            transition = isinstance(phase, str) and (held is None or held[0] != phase)
            if in_turn:
                turn_events.append((num, stage))
                if transition or kind in WORKING_KINDS:
                    turn_worked = True
            if isinstance(d.get("pr_number"), int):
                st.mr_by_issue[num] = d["pr_number"]
            if isinstance(phase, str):
                sess.radar.append((num, phase, t))
                if phase in TERMINAL_PHASES:
                    st.radar_items.pop(num, None)
                else:
                    st.radar_items[num] = (phase, t)
            elif held:
                st.radar_items[num] = (held[0], t)  # progress line, phase unchanged
            continue
        if typ == "ledger/recorded":
            # Kiro Crew sends only the fields a ledger call changed: merge, never replace.
            arts = d.get("artifacts") if isinstance(d.get("artifacts"), dict) else {}
            bound = arts.get("repo")
            if isinstance(bound, str) and _BINDING.match(bound):
                st.bound = bound  # #547: the repository the chat works on, from here on
            texts = [str(v) for v in arts.values()] + [str(d.get("goal") or "")]
            issue = _digits(arts.get("issue"))
            if issue is None:
                issue = _first_int(_ISSUE_PATTERNS[:3], *texts)
            mr = _digits(arts.get("mr")) or _digits(arts.get("pr"))
            if mr is None:
                mr = _first_int(_MR_PATTERNS[:2], *texts)  # GitLab MR or GitHub PR URL
            stage = str(arts.get("stage") or d.get("phase") or "")
            prev = st.ledger_tag
            if issue is not None and prev.issue is not None and issue != prev.issue:
                prev = _Tag()  # a new task: do not inherit the old MR or stage
            merged = _Tag(issue=issue if issue is not None else prev.issue,
                          mr=mr if mr is not None else prev.mr,
                          stage=stage or prev.stage, how="ledger")
            if merged.issue is not None or merged.mr is not None or merged.stage:
                st.ledger_tag = merged
            continue
        if typ == "message/received":
            text = str(d.get("text") or "")
            # Bodies over 64 KB arrive as chunks with no text; those are pasted context or
            # restored state far more often than typing, so they do not count as human.
            human = d.get("source") == "dashboard" and bool(text) and not _is_automation(text)
            turn = d.get("turn")
            if isinstance(turn, int):
                open_turns.setdefault(turn, {})["human"] = human
                open_turns[turn].setdefault("wake", wake_of(text))
            n = _issue_in_text(text[:2000], project)
            if human and n is not None and st.tag.how in ("", "text"):
                st.tag = _Tag(issue=n, how="text")
            if human:
                if isinstance(turn, int):
                    # #608: the turn this message starts says who sent it (`actor`); kept apart
                    # so a turn the radar or the assistant started is taken out again.
                    open_turns[turn]["human_at"] = len(sess.human_messages)
                sess.human_messages.append((t, _current(st), st.bound))
            continue
        if typ == "turn/started":
            turn = d.get("turn")
            if isinstance(turn, int):
                info = open_turns.setdefault(turn, {})
                info["start"] = t
                info["attempt"] = d.get("attempt") if isinstance(d.get("attempt"), int) else 1
                # #608: a message is a person's only when its turn's actor is `user`. A turn the
                # radar's wake (`crew`), a nudge, a cron or the gateway started is not, whatever
                # surface the text came through. A log with no actor keeps the text rule above.
                actor = d.get("actor")
                if isinstance(actor, str) and actor and actor != "user":
                    info["human"] = False
                    at = info.pop("human_at", None)
                    if isinstance(at, int) and 0 <= at < len(sess.human_messages):
                        sess.human_messages[at] = None
            in_turn = True
            turn_events = []
            turn_worked = False
            continue
        if typ == "subagent/spawned":
            aid = d.get("agent_id")
            if isinstance(aid, str):
                sess.spawns[aid] = _current(st)
                sess.spawn_bound[aid] = st.bound
            continue
        if typ == "turn/completed":
            turn = d.get("turn")
            info = open_turns.pop(turn, {}) if isinstance(turn, int) else {}
            dur = _int(d.get("duration_ms"))
            start = info.get("start") or (t - dur / 1000.0)
            cur = _current(st)
            credits = _finite(d.get("credits"))
            source = "cron" if sess.slot.startswith("cron") else "session"
            stage = cur.stage
            if not stage and source == "cron":
                stage = cron_names.get(sess.slot.split(":")[-1].removeprefix("cron-"), "Cron")
            attempt = info.get("attempt", 1)
            # Shares: (issue, mr, stage, how, weight). Issues the crew recorded DURING
            # this turn win over the item held at its end. A turn that worked one issue and
            # only did bookkeeping on others gives the worked one the bulk; a turn that worked
            # several splits by how many records each got. The weights sum to 1, so the total
            # is unchanged (#606).
            shares: list[tuple[int | None, int | None, str, str, float]]
            idle_wait = ""
            polling_issue: int | None = None
            held_num, held_phase = _held(st)
            # #606: an idle poll -- no phase changed and nothing was edited this turn -- while the
            # crew holds only a WAITING item (or nothing) is Patrol, not the held issue's cost.
            # Holding an active item (implementing, under review) is not idle: the crew is mid-work
            # and records it just outside the turn, so that still charges the issue.
            idle = (sess.slot.startswith("crew-") and not info.get("human") and not turn_worked
                    and (held_num is None or held_phase in WAITING_PHASES))
            if idle:
                if held_num is not None:
                    idle_wait = IDLE_WAIT_LABEL.get(held_phase, IDLE_NO_ITEM)
                    polling_issue = held_num
                else:
                    idle_wait = IDLE_NO_ITEM
                shares = [(None, None, PATROL, "patrol", 1.0)]
            elif turn_events:
                per: dict[int, list[str]] = {}
                for num, stg in turn_events:
                    per.setdefault(num, []).append(stg)
                best_of = {
                    num: min((s for s in stgs if s), default="",
                             key=lambda s: STAGE_PRIORITY.index(s) if s in STAGE_PRIORITY else 99)
                    for num, stgs in per.items()
                }
                worked = [num for num, b in best_of.items() if b in WORKED_STAGES]
                shares = []
                if worked and len(worked) < len(per):
                    book = [num for num in per if num not in worked]
                    each = min(BOOKKEEPING_SHARE, BOOKKEEPING_CAP / len(book))
                    worked_ev = sum(len(per[num]) for num in worked)
                    rest = 1.0 - each * len(book)
                    for num in per:
                        w = each if num in book else rest * (len(per[num]) / worked_ev)
                        shares.append((num, st.mr_by_issue.get(num), best_of[num], "radar", w))
                else:
                    n_ev = sum(len(v) for v in per.values())
                    for num in per:
                        shares.append((num, st.mr_by_issue.get(num), best_of[num], "radar", len(per[num]) / n_ev))
            elif sess.slot.startswith("crew-") and (
                    not cur.how or (cur.how == "text" and not info.get("human"))):
                # A crew's own record is the evidence for its work. A text mention
                # ("look at issue 9") explains only the human turn that carried it; the
                # sweeps that follow it are patrol, not that issue's cost.
                shares = [(None, None, PATROL, "patrol", 1.0)]
            else:
                shares = [(cur.issue, cur.mr, stage, cur.how or "none", 1.0)]
            base_id = f"{sess.unit}:{turn}" + (f":{attempt}" if attempt != 1 else "")
            for i, (issue, mr, stg, how, w) in enumerate(shares):
                sess.attempts.append(
                    Attempt(
                        id=base_id + (f"/{i}" if len(shares) > 1 else ""),
                        ts=start,
                        end=t,
                        source=source,
                        slot=sess.slot,
                        session=sess.unit,
                        agent=sess.agent,
                        model=str(d.get("model") or ""),
                        credits=(credits or 0.0) * w,
                        metered=credits is not None,
                        agent_ms=int(dur * w),
                        outcome=str(d.get("stop_reason") or ""),
                        issue=issue,
                        mr=mr,
                        stage=stg,
                        attribution=how,
                        human=bool(info.get("human")) and i == 0,
                        wake=str(info.get("wake") or ""),
                        bound=st.bound,
                        idle_wait=idle_wait,
                        polling_issue=polling_issue,
                    )
                )
            in_turn = False
            turn_events = []
            turn_worked = False
            continue
    return sess


_ACTIVE_FIRST = ("implementing", "addressing-review", "investigating", "claimed", "selected")


def _held(st: _State) -> tuple[int | None, str]:
    """The radar item the crew holds, as (issue, phase): the one being worked (an editing or
    active phase) beats the ones waiting for CI or merge; ties go to the most recently touched.
    (None, "") when the crew holds nothing."""
    if not st.radar_items:
        return None, ""

    def rank(item: tuple[int, tuple[str, float]]) -> tuple[int, float]:
        phase, touched = item[1]
        return (0 if phase in WAITING_PHASES else 1, touched)

    num, (phase, _t) = max(st.radar_items.items(), key=rank)
    return num, phase


def _current(st: _State) -> _Tag:
    """Strongest evidence wins: radar (crew's own record) > ledger > text."""
    num, phase = _held(st)
    if num is not None:
        return _Tag(issue=num, mr=st.mr_by_issue.get(num), stage=stage_of_phase(phase, turn=False), how="radar")
    if st.ledger_tag.how:
        return st.ledger_tag
    return st.tag


def _cron_names(home: Path) -> dict[str, str]:
    try:
        raw = json.loads((home / "crons.json").read_text())
    except (OSError, ValueError):
        return {}
    jobs = raw.get("jobs", raw) if isinstance(raw, dict) else raw
    out: dict[str, str] = {}
    if isinstance(jobs, dict):
        jobs = list(jobs.values())
    for j in jobs if isinstance(jobs, list) else []:
        if isinstance(j, dict) and j.get("id"):
            out[str(j["id"])] = str(j.get("name") or "Cron")
    return out


def _parse_iso(raw: str) -> float | None:
    from datetime import datetime

    try:
        return datetime.fromisoformat(raw).timestamp()
    except (TypeError, ValueError):
        return None


_SHARD_DAY = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")


def collect(home: Path | None = None, days: int = 30, project: str = "") -> dict[str, Any]:
    """Read every local source and return attempts plus coverage notes."""
    home = home or data_home()
    now = time.time()
    since = now - days * 86400
    cron_names = _cron_names(home)
    attempts: list[Attempt] = []
    spawn_tags: dict[str, tuple[str, _Tag, str]] = {}
    human_msgs: list[tuple[float, _Tag, str, str]] = []
    radar_events: list[tuple[int, str, float, str]] = []
    logged_slots: set[str] = set()

    # Tags carry over between the logs of one slot, so read each slot's logs in time
    # order. Old logs are still read (cheaply skipped for attempts) when a newer log of
    # the same slot is in the window, because they hold the radar/ledger state.
    sessions_dir = home / "crew-log" / "sessions"
    logs = []
    for log in sessions_dir.glob("*/log.jsonl") if sessions_dir.is_dir() else []:
        try:
            mtime = log.stat().st_mtime
        except OSError:
            continue
        if mtime < since - 30 * 86400:
            continue  # far outside the window: neither attempts nor live state
        slot, first = _log_order(log)
        logs.append((slot, first, mtime, log))
    recent_slots = {slot for slot, _f, mtime, _l in logs if mtime >= since}
    states: dict[str, _State] = {}
    for slot, _first, mtime, log in sorted(logs, key=lambda r: (r[0], r[1], str(r[3]))):
        if slot not in recent_slots:
            continue
        st = states.setdefault(slot, _State())
        s = read_session(log, cron_names, st, project=project)
        if s is None:
            continue
        logged_slots.add(s.slot)
        attempts.extend(a for a in s.attempts if a.end >= since)
        for aid, tg in s.spawns.items():
            spawn_tags[aid] = (s.slot, tg, s.spawn_bound.get(aid, ""))
        # #319: the slot goes along, so a page of several repositories can tell a crew's repository.
        human_msgs.extend((m[0], m[1], s.slot, m[2]) for m in s.human_messages if m is not None and m[0] >= since)
        radar_events.extend((*r, s.slot) for r in s.radar)

    # A usage shard may record a crew slot with its surface prefix (``web:crew-x``) while the
    # crew log records it bare (``crew-x``). Recovery matches a shard's credits to a turn by slot,
    # so both sides must use the same key -- otherwise a dead turn whose credits are in a
    # prefixed shard never recovers them (#606, review of !657, `corruption`). Strip the prefix
    # only when the bare tail is itself a crew-log slot, so unrelated slots are left untouched.
    def _turn_slot(slot: str) -> str:
        tail = slot.split(":", 1)[-1]
        return tail if tail in logged_slots else slot

    # Usage shards: only slots the crew log does not cover become attempts here. Every row with
    # credits is also indexed by (slot, end second) so a dead crew-log turn that recorded no
    # credits can recover them below (#606).
    shards = home / "usage" / "tokens"
    oldest_day = time.strftime("%Y-%m-%d", time.gmtime(since - 86400))
    recover: dict[str, list[tuple[float, float]]] = {}
    for shard in sorted(shards.glob("*.jsonl")) if shards.is_dir() else []:
        m = _SHARD_DAY.match(shard.name)
        if m and m.group(1) < oldest_day:
            continue
        for row in _read_jsonl(shard):
            if row.get("_type") != "tokens":
                continue
            slot = str(row.get("slot") or "")
            end = _parse_iso(str(row.get("ts") or ""))
            credits = _finite(row.get("credits"))
            if end is not None and credits is not None and credits > 0:
                recover.setdefault(_turn_slot(slot), []).append((end, credits))
            if slot in logged_slots or slot.split(":", 1)[-1] in logged_slots:
                continue
            if end is None or end < since:
                continue
            dur = _int(row.get("duration_ms"))
            # Shards always carry a credits float; 0.0 there means "not reported".
            metered = credits is not None and credits > 0
            if slot.startswith("subagent:"):
                aid = slot.split(":", 1)[1]
                parent_slot, tg, bound = spawn_tags.get(aid, ("", _Tag(), ""))
                if not parent_slot:
                    parent_slot = _subagent_parent(home, aid)
                attempts.append(
                    Attempt(
                        id=f"{slot}:{end}", ts=end - dur / 1000.0, end=end, source="subagent",
                        slot=slot, session=parent_slot, agent=str(row.get("agent") or ""),
                        model=str(row.get("model") or ""), credits=credits or 0.0,
                        metered=metered, agent_ms=dur, outcome=str(row.get("stop_reason") or ""),
                        issue=tg.issue, mr=tg.mr, stage=tg.stage,
                        attribution="parent" if tg.how else "none", bound=bound,
                    )
                )
            else:
                # Background model calls the gateway makes for its own UI and memory. #608: the
                # gateway's memory consolidation runs on its own session key, `_consolidate`;
                # those rows were the bulk of the "Chat" stage.
                consolidate = slot.split(":", 1)[-1] == CONSOLIDATE_SLOT
                attempts.append(
                    Attempt(
                        id=f"{slot}:{end}", ts=end - dur / 1000.0, end=end,
                        source="background" if slot == "_bg" or consolidate else (
                            "cron" if slot.startswith("cron") else "session"),
                        slot=slot, agent=str(row.get("agent") or ""),
                        model=str(row.get("model") or ""), credits=credits or 0.0,
                        metered=metered, agent_ms=dur,
                        stage=MEMORY_STAGE if consolidate else "Overhead" if slot == "_bg" else "",
                        attribution="none",
                    )
                )

    # #606: a crew-log turn that ended with no credits (a failed, cancelled or timed-out turn)
    # keeps its credits in the usage/tokens row of the same slot, written near the turn end (a
    # few seconds, or up to a minute for a timed-out turn the gateway cleans up after). Assign
    # each usage row to the NEAREST turn of its slot and fill a creditless turn from the row that
    # is genuinely closest to it; a row that belongs to a metered turn maps there instead, so no
    # credit is counted twice. The window is generous because the assignment, not the window,
    # guards against stealing a neighbour's row.
    RECOVER_WINDOW = 120.0
    # Group the attempts by their turn (the shares of one turn share a base id and an end), so a
    # split multi-issue turn recovers as a whole: the row's credit is spread across its shares by
    # their weight (agent_ms), never dumped on one share (#606, review of !657, `corruption`).
    turns: dict[tuple[str, str], list[Attempt]] = {}
    for a in attempts:
        turns.setdefault((a.slot, a.id.rsplit("/", 1)[0]), []).append(a)
    by_slot: dict[str, list[tuple[float, list[Attempt]]]] = {}
    for (slot, _base), shares in turns.items():
        by_slot.setdefault(_turn_slot(slot), []).append((shares[0].end, shares))
    for slot, usage in recover.items():
        cands = by_slot.get(slot)
        if not cands:
            continue
        for rend, rcred in usage:
            gend, shares = min(cands, key=lambda ge: abs(ge[0] - rend))
            if abs(gend - rend) > RECOVER_WINDOW:
                continue
            if any(s.metered or s.credits for s in shares):
                continue  # the row belongs to a metered turn; do not count it again
            total = sum(s.agent_ms for s in shares)
            for s in shares:
                s.credits = rcred * (s.agent_ms / total if total else 1 / len(shares))
                s.metered = True

    return {
        "generated_at": now,
        "days": days,
        "home": str(home),
        "attempts": [a.as_dict() for a in sorted(attempts, key=lambda a: a.ts)],
        "human_messages": [{"ts": t, "issue": tg.issue, "stage": tg.stage, "slot": sl, "bound": b}
                           for t, tg, sl, b in human_msgs],
        "radar": [{"issue": n, "phase": p, "ts": t, "slot": sl}
                  for n, p, t, sl in sorted(radar_events, key=lambda r: r[2])],
    }


def _subagent_parent(home: Path, aid: str) -> str:
    try:
        st = json.loads((home / "subagents" / aid / "state.json").read_text())
    except (OSError, ValueError):
        return ""
    parent = str(st.get("parent_session") or "") if isinstance(st, dict) else ""
    return parent.split(":", 1)[-1]


if __name__ == "__main__":  # pragma: no cover - manual probe
    import sys

    days = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    out = collect(days=days)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in out.items()}, indent=1))

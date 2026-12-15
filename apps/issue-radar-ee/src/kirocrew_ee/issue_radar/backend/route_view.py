"""What the page and "Needs you" show of the routes (#347; design ``docs/designs/workflow-routes.md``,
sections 4, 7 and 10; build step 6).

Everything here is read from local files: the state of the last walk (:mod:`route_state`,
``store.read_route_state``), the cached lists of issues and merge requests, and the crews' ledgers.
No forge is called, so ``GET /needs-you`` and ``GET /deps`` stay as cheap as they were. A row that
is about the forge (a free step, a refusal, a held merge request, a finished route) is the same on
every gateway that serves the repository, because the walk of each reads the same forge. Only the state
``taken`` of a step, the ``crew`` of a question and its words from the ledger depend on a gateway's own
records.

**The state of a step** (:func:`step_states`), the first that applies, in this order:

``done`` (its issue is closed), ``dropped`` (it carries ``route: dropped``), ``waits`` (it carries
``route: waiting``, or an earlier step of the route is open, or the walk has not read it yet: unknown
is not free), ``needs_you`` (it carries the needs-human label), ``pr_open`` (an open merge request
closes it, or a crew's item for it is past opening one), ``taken`` (a crew of this gateway has it in
progress), ``free``.

**A person's step and a crew's question** (:func:`rows`). Both are a step of a route in force with the
needs-human label, and the forge decides which: a *question* when a crew's claim marker
(``<!-- kirocrew-crew v=1 ``) is on the issue in a comment by one of the factory's own accounts
(:func:`route_state.trusted_logins`: never one named in ``humans``, never an unknown account, so that
nobody can put text into the operator's Answer workflow as a crew); otherwise a *person's step*. The walk
keeps ``asked`` and ``said`` in the state (:func:`route_state.asks`). The reason is this gateway's own words
when it has them, else ``said``, else a generic line; ``crew`` only when known here. A question shows
whatever the lock says; a person's step when it is free (``needs_you``). :func:`rows` also returns the
issues whose Answer row of kind ``answer`` the group replaces: those with a question or person's step row,
a person's step held on purpose until its lock goes, and a ``dropped`` row. Another kind of Answer row
(``set_tier``, a design, a part) stays with its action and the issue has no row here; a step the state
does not know yet keeps its Answer row.

**A held merge request** (``held_pr``): an open merge request of the cached list that closes an open
step with ``route: waiting`` or ``route: dropped``. What it closes is read as the merger reads it
(:func:`closing`, #522): on GitLab the issues GitLab links (``closes_issues``, which links any
``Closes #8`` of a merge request into the default branch), else the closing lines of the description. The factory's merger says it holds such a request
once, in the comment it posts (#440), and its report keeps the line ("refused !N: step #M waits by its
route") only for the run that posted it, so a row that rested on the report alone would vanish at the
next tick. The row rests on the two facts the merger reads (the closing line and the label); when the
newest report does carry the merger's own line, that line is the reason.

**Counts of walks and a day**: ``unnamed`` and ``unposted`` rows come after :data:`WALKS` walks,
``stalled`` when nothing moved for :data:`STALLED_SECS`, and only while a step is free for a crew (open,
no lock, no needs-human label, no merge request, and no ``crew: in progress`` label on the forge).
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from . import route_judge, route_locks

logger = logging.getLogger(__name__)

STATES = ("waits", "free", "taken", "pr_open", "needs_you", "dropped", "done")
#: Walks in a row before "waits, but no route names it" and "cannot post the answer" speak (section 10).
WALKS = 10
#: A route nothing moved in for this long is "stalled" (section 10).
STALLED_SECS = 86400
KINDS = ("person_step", "question", "dropped", "held_pr", "refused", "finished", "unnamed", "gone",
         "unposted", "not_kept", "stalled")
# The closing lines of a description, read as the factory's merger reads them (``fixes_issues`` in
# ``merger/factory-merger.py``, a script of its own that the app cannot import): the keyword at the
# start of a line, an optional colon, then the references (`Closes #35. Step 1 of ...`,
# `Resolves #3, #4 and #5: ...`). The keyword inside a line, a quoted line or a list item is none.
# The same reading matters here: a merge request the merger holds for its second issue must be
# the one this page calls held (review of !474).
_W = r"[ \t\xa0]"
_FIXES = re.compile(r"(?im)^" + _W + r"*(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?)(?:" + _W + r"*:)?" + _W
                    + r"+(#\d[^\r\n]*)")
_FIXES_REF = re.compile(r"(?i)" + _W + r"*(?:(?:,|&|and\b)" + _W + r"*)?#(\d{1,9})(?![\w#])")  # never a huge number
_HELD_LINE = re.compile(r"^step #(\d+) (?:waits by its route|was taken out of its route)$")


def fixes_issues(body: str) -> list[int]:
    """The issues the closing lines of *body* name, as the factory's merger reads them."""
    found: set[int] = set()
    for tail in _FIXES.findall(body or ""):
        pos, first = 0, True
        while True:
            m = _FIXES_REF.match(tail, pos)
            # The first reference follows the keyword directly, with no separator before it.
            if not m or (first and m.start(1) != 1):
                break
            found.add(int(m.group(1)))
            pos, first = m.end(), False
    return sorted(found)


def closing(pull: dict[str, Any], linked: dict[int, dict[str, Any]] | None = None) -> list[int]:
    """The issues *pull* closes, as the factory's merger reads them (#522): on GitLab the issues GitLab
    itself links (``closes_issues``, which the walk keeps in the route state as *linked*, read at the
    ``updated_at`` this row has), else the closing lines of its description."""
    entry = (linked or {}).get(pull.get("number"))
    if entry and entry.get("issues") and entry.get("at") == str(pull.get("updated_at") or ""):
        return list(entry["issues"])
    return fixes_issues(str(pull.get("body") or ""))


def closed_by(pulls: list[dict[str, Any]], linked: dict[int, dict[str, Any]] | None = None) -> dict[int, list[int]]:
    """``{issue: [open merge request numbers that close it]}`` from the cached list (:func:`closing`)."""
    out: dict[int, list[int]] = {}
    for pull in pulls:
        if not isinstance(pull.get("number"), int) or pull.get("state", "open") != "open":
            continue
        for number in closing(pull, linked):
            out.setdefault(number, []).append(pull["number"])
    return out


def step_states(route: dict[str, Any], steps: dict[int, dict[str, Any]], needs_label: str,
                pulled: set[int] | dict[int, Any], taken: set[int]) -> dict[int, str]:
    """The state of each step of *route* (module docstring). *steps* is the state file's record of
    each step; *pulled* the issues an open merge request closes; *taken* the issues a crew of this
    gateway has in progress."""
    earlier: dict[int, list[int]] = {s: [] for s in route["steps"]}
    for a, b in route["edges"]:
        earlier.setdefault(b, []).append(a)
    needs = needs_label.casefold()

    def is_open(number: int) -> bool:
        entry = steps.get(number)
        return True if entry is None else bool(entry["open"])  # unknown is not done

    out: dict[int, str] = {}
    for step in route["steps"]:
        entry = steps.get(step)
        labels = {x.casefold() for x in (entry or {}).get("labels") or []}
        if entry is not None and not entry["open"]:
            out[step] = "done"
        elif route_locks.DROPPED in labels:
            out[step] = "dropped"
        elif entry is None or route_locks.WAITING in labels or any(is_open(a) for a in earlier.get(step, [])):
            out[step] = "waits"
        elif needs and needs in labels:
            out[step] = "needs_you"
        elif step in pulled:
            out[step] = "pr_open"
        elif step in taken:
            out[step] = "taken"
        else:
            out[step] = "free"
    return out


def _ledger(work: list[tuple[dict[str, Any], dict[str, Any]]]) -> tuple[set[int], set[int]]:
    """``(issues a crew has a merge request open for, issues a crew has in progress)``."""
    from . import ee_needs_you as ee

    opened = {i["number"] for _c, i in work if isinstance(i.get("number"), int) and i.get("phase") in ee.AFTER_OPENING}
    taken = {i["number"] for _c, i in work if isinstance(i.get("number"), int) and i.get("phase") in ee.IN_PROGRESS}
    return opened, taken


def parent_states(state: dict[str, Any], needs_label: str, pulls: list[dict[str, Any]],
                  work: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[int, dict[int, str]]:
    """``{parent: {step: state}}`` of every route in force of *state*."""
    opened, taken = _ledger(work)
    pulled = set(closed_by(pulls, state.get("closes"))) | opened
    return {p: step_states(e["in_force"], e["steps"], needs_label, pulled, taken)
            for p, e in sorted((state.get("parents") or {}).items()) if e.get("in_force")}


def steps_in_force(state: dict[str, Any]) -> set[int]:
    return {s for e in (state.get("parents") or {}).values() if e.get("in_force") for s in e["in_force"]["steps"]}


# ------------------------------------------------------------------ GET /deps


def deps_overlay(body: dict[str, Any], state: dict[str, Any], needs_label: str, issues: list[dict[str, Any]],
                 pulls: list[dict[str, Any]], work: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    """*body* of ``GET /deps`` with the routes in force: top level ``routes`` (``[{parent, steps,
    edges, held}]``, left out when no route is in force), every step a node (also one with no other edge), and on the node of each step
    ``route_state`` and ``route_parent``. An open issue with ``route: dropped`` that is no step of a
    route in force gets ``route_state: "dropped"`` and a ``route_parent`` only when the walk knows the parent whose route left it out (``dropped`` of the
    state); otherwise none."""
    states = parent_states(state, needs_label, pulls, work)
    nodes = {str(k): dict(v) for k, v in (body.get("nodes") or {}).items()}
    edges = {(e["blocked"], e["blocker"]): e for e in body.get("edges") or []}
    by_number = {i.get("number"): i for i in issues if isinstance(i, dict)}
    routes = []
    for parent, view in states.items():
        entry = state["parents"][parent]
        route = entry["in_force"]
        routes.append({"parent": parent, "steps": list(route["steps"]),
                       "edges": [list(e) for e in route["edges"]], "held": entry.get("held")})
        for step, name in view.items():
            node = nodes.get(str(step))
            if node is None:
                issue = by_number.get(step) or {}
                known = (entry["steps"].get(step) or {}).get("open", True)
                node = {"kind": "issue", "state": "open" if known else "closed",
                        "title": str(issue.get("title") or f"#{step}")}
            nodes[str(step)] = {**node, "route_state": name, "route_parent": parent}
        for earlier, later in route["edges"]:
            edges[(later, earlier)] = {**edges.get((later, earlier), {}), "blocked": later, "blocker": earlier,
                                       "source": "route"}
    dropped_by = {n: p for p, e in (state.get("parents") or {}).items() for n in e.get("dropped") or []}
    for issue in issues:
        number = issue.get("number") if isinstance(issue, dict) else None
        labels = {str(x).casefold() for x in issue.get("labels") or []} if isinstance(issue, dict) else set()
        node = nodes.get(str(number))
        if node is not None and route_locks.DROPPED in labels and "route_state" not in node \
                and issue.get("state", "open") == "open":
            nodes[str(number)] = {**node, "route_state": "dropped",
                                  **({"route_parent": dropped_by[number]} if number in dropped_by else {})}
    # ``routes`` is there when a route is in force; a graph with none keeps the shape it always had.
    return {**body, "edges": list(edges.values()), "nodes": nodes, **({"routes": routes} if routes else {})}


# ------------------------------------------------------------------ GET /needs-you


def _first_free(lines: list[int]) -> str:
    return ", ".join(f"#{n}" for n in lines)


def rows(key: Any, root: Any, issues: list[dict[str, Any]], pulls: list[dict[str, Any]],
         work: list[tuple[dict[str, Any], dict[str, Any]]], crews: list[dict[str, Any]],
         logins: dict[str, dict[str, Any] | None], skips: dict[str, dict[str, Any]], needs_label: str,
         why: dict[int, str] | None = None, now: float | None = None,
         keeps: set[int] | frozenset = frozenset(),
         tiers: set[int] | frozenset = frozenset()) -> tuple[list[dict[str, Any]], set[int]]:
    """``(rows, replaced)``: the rows of the ``route`` group of ``GET /needs-you`` (the module docstring says
    when each comes) and the issues whose Answer row of kind ``answer`` this group replaces: those with a
    ``question`` or ``person_step`` row, the person's steps held on purpose (locked, needs-human, no trusted
    marker: no row until the lock goes) and those with a ``dropped`` row. A step the state does not know yet
    is none of them, and keeps its Answer row. *why* is what the merger's newest run said of each merge request it did not merge; *keeps* the
    issues whose Answer-group row is of another kind (a tier, a design, a part): they get no question and
    no person's step here. *tiers*, those of *keeps* whose row is "set the tier" (#508): a step held by its
    lock has no row at all until the lock goes, and a dropped step has its dropped row, so for these two
    the "set the tier" row goes too (it is in *replaced*)."""
    from . import ee_needs_you as ee, store
    from .crew_runtime_prompt import CLAIM_LABEL

    now = time.time() if now is None else now
    state = store.read_route_state(key.owner, key.repo, root)
    parents = state.get("parents") or {}
    needs = needs_label.casefold()
    by_number = {i.get("number"): i for i in issues if isinstance(i.get("number"), int)}
    by_issue = {item.get("number"): (crew, item) for crew, item in work}
    states = parent_states(state, needs_label, pulls, work)
    in_force = steps_in_force(state)
    out: list[dict[str, Any]] = []
    replaced: set[int] = set()

    def row(kind: str, reason: str, *, ref: tuple[str, int] | None, parent: int | None, step: int | None,
            line: int | None = None, crew: dict[str, Any] | None = None, extra: dict[str, Any] | None = None,
            action: dict[str, Any] | None = None) -> None:
        issue = by_number.get(ref[1]) if ref and ref[0] == "issue" else None
        pull = next((p for p in pulls if p.get("number") == ref[1]), None) if ref and ref[0] == "pull" else None
        shown = issue or pull or {}
        number = ref[1] if ref else None
        out.append({
            "kind": "route", "ref": {"type": ref[0], "number": ref[1]} if ref else None,
            "title": ee._text(shown.get("title") or (f"#{number}" if number else "Routes of this repository")),
            "reason": ee._text(reason), "at": shown.get("updated_at"),
            **({"crew": ee._crew_ref(crew)} if crew else {}),
            "action": action or ee._action("open", f"route_{kind}", view=ref[0] if ref else "issue", number=number),
            "route": {"kind": kind, "parent": parent, "step": step, **({"line": line} if kind == "refused" else {}),
                      **(extra or {})}})

    for parent, entry in sorted(parents.items()):
        route = entry.get("in_force")
        view = states.get(parent) or {}
        for step in route["steps"] if route else []:
            if view.get(step) in ("done", "dropped"):
                continue
            labels = {x.casefold() for x in (entry["steps"].get(step) or {}).get("labels") or []}
            if not (needs and needs in labels):
                continue
            if step in keeps:
                if step in tiers and view.get(step) == "waits" and step in entry["steps"]:
                    replaced.add(step)  # #508: held on purpose, "set the tier" too, until the lock goes
                continue  # its Answer row is of another kind (the tier, a design): that row stays, alone
            record = entry["steps"].get(step) or {}
            if record.get("asked"):
                # A crew asked: its claim marker is on the issue (the forge's, the same on every gateway).
                # The words are this gateway's own when it has them (the ledger, a crew's comment, a
                # pass), else the forge's (``said``), else a generic line; ``crew`` only when known here.
                crew, item = by_issue.get(step, (None, None))
                if item and item.get("phase") == "awaiting-reply" and ee._text(item.get("why")):
                    said = ee._text(item.get("why"))
                else:
                    said, asked = ee._question(key, root, step, logins, skips.get(str(step)), crews)
                    crew = crew or asked
                said = said or ee._text(record.get("said"))
                # The action is the Answer row's (``POST /needs-you/answer`` needs the issue number and the
                # needs-human label on the issue), so the page answers here.
                row("question", said or f"a crew asked a question on a step of the route of #{parent}",
                    ref=("issue", step), parent=parent, step=step, crew=crew,
                    action=ee._action("answer", view="issue", number=step))
                replaced.add(step)
            elif view.get(step) == "needs_you":
                row("person_step", f"Yours to do: a step of the route of #{parent}",
                    ref=("issue", step), parent=parent, step=step)
                replaced.add(step)
            elif view.get(step) == "waits" and step in entry["steps"]:
                replaced.add(step)  # held on purpose: shown when the walk takes its lock off
        refused = entry.get("refused")
        if refused:
            where = f", line {refused['line']}" if refused.get("line") is not None else ""
            row("refused", f"the route of #{parent} was refused{where}: {refused['reason']}",
                ref=("issue", parent), parent=parent, step=None, line=refused.get("line"))
        if entry.get("held") == route_judge.GONE:
            row("gone", f"the route of #{parent} is gone; post it again", ref=("issue", parent),
                parent=parent, step=None)
        if entry.get("unposted", 0) >= WALKS:
            row("unposted", f"cannot post the answer on #{parent}", ref=("issue", parent), parent=parent, step=None)
        if entry.get("finished"):
            row("finished", f"every step of the route of #{parent} is done", ref=("issue", parent),
                parent=parent, step=None)
        moved = entry.get("moved_at")
        free = [s for s, name in view.items() if name == "free"
                and CLAIM_LABEL.casefold() not in {x.casefold() for x in (entry["steps"].get(s) or {}).get("labels") or []}]
        if route and free and moved is not None and now - moved > STALLED_SECS:
            row("stalled", f"nothing moved in the route of #{parent}; free: {_first_free(free)}",
                ref=("issue", parent), parent=parent, step=None, extra={"steps": free})
    dropped_by = {n: p for p, e in parents.items() for n in e.get("dropped") or []}
    for step, walks in sorted((state.get("unnamed") or {}).items()):
        if walks >= WALKS and step not in in_force:
            row("unnamed", f"#{step} waits, but no route names it", ref=("issue", step), parent=None, step=step)
    # Open issues that carry route: dropped and are no step of a route in force.
    for issue in issues:
        number = issue.get("number")
        labels = {str(x).casefold() for x in issue.get("labels") or []}
        if isinstance(number, int) and issue.get("state", "open") == "open" and route_locks.DROPPED in labels \
                and number not in in_force:
            if number in keeps and number not in tiers:
                continue
            replaced.add(number)
            row("dropped", f"#{number} was taken out of its route: close it, put it back or take the label off",
                ref=("issue", number), parent=dropped_by.get(number), step=number)
    if not state.get("not_kept"):
        # The open steps the merger would hold a merge request for, and why (its own words, #440).
        locked: dict[int, tuple[int | None, str]] = {}
        for parent, entry in parents.items():
            for step, record in (entry.get("steps") or {}).items():
                names = {x.casefold() for x in record["labels"]}
                if record["open"] and route_locks.DROPPED in names:
                    locked[step] = (parent, "was taken out of its route")
                elif record["open"] and route_locks.WAITING in names:
                    locked[step] = (parent, "waits by its route")
        for issue in issues:
            number = issue.get("number")
            if isinstance(number, int) and issue.get("state", "open") == "open" and number not in locked \
                    and route_locks.DROPPED in {str(x).casefold() for x in issue.get("labels") or []}:
                locked[number] = (dropped_by.get(number), "was taken out of its route")
        for pull in pulls:
            number = pull.get("number")
            if not isinstance(number, int) or pull.get("state", "open") != "open":
                continue
            held = sorted(set(closing(pull, state.get("closes"))) & set(locked))
            if held:
                step = held[0]
                parent, how = locked[step]
                said = (why or {}).get(number)
                reason = said if said and _HELD_LINE.match(said) else f"step #{step} {how}"
                row("held_pr", f"not merged: {reason}", ref=("pull", number), parent=parent, step=step)
    if state.get("not_kept") and any(e.get("in_force") for e in parents.values()):
        row("not_kept", f"the routes of this repository are not kept at the merge: {state['not_kept']}",
            ref=None, parent=None, step=None,
            action=ee._action("repair", "open_settings", view="repo_settings"))
    out.sort(key=lambda r: (KINDS.index(r["route"]["kind"]), r["route"]["parent"] or 0, r["route"]["step"] or 0,
                            (r["ref"] or {}).get("number") or 0))
    return out, replaced


def route_key(route: dict[str, Any]) -> str:
    """``<kind>:<parent or 0>:<step or 0>``: what names a route row (#347). The bell's address carries it as
    ``route=`` and the page puts it in ``data-route-key``; the bell's kept key is ``route:`` + this + the
    merge request of a held one (``needs_you_notify.route_ref``)."""
    return f"{route.get('kind')}:{route.get('parent') or 0}:{route.get('step') or 0}"

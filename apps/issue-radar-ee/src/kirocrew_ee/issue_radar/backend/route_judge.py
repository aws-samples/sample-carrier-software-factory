"""Judging a route (#345; design ``docs/designs/workflow-routes.md``, section 2,
section 3 "Where routes work" and "Finding the route", decisions D3, D5, D6, D15;
build step 2).

On every walk, :func:`walk` asks the forge for the open issues that carry ``route: parent``,
reads the comments of each, judges the newest route by a person in ``humans`` and
posts its answer under it as the account the walk runs as (``automation``).

* **A route** is a comment whose first line is ``<!-- factory-route -->`` and whose
  author is in ``humans`` (case-folded). The same text by any other account is
  ignored: no answer, no change (D3).
* **The answer is the record** (D6): a comment by ``automation`` whose first line is
  ``<!-- factory-route-reply route=<id> result=accepted|refused -->``. The same line
  in anybody else's comment is ignored. A route whose newest answer says
  ``accepted`` is accepted; the newest accepted one is the *route in force*. A route
  with a ``refused`` answer is not judged again. A route with no answer is judged
  now, and the answer is posted once: an answer that names the route is looked for
  first. An accepted route that is edited later gets one more answer, ``refused``.
* **Judged by**, in this order: never edited; the reader's verdict
  (:mod:`route_reader`); not the parent alone, and no arrow out of the parent (the
  parent may be the last node of its own route, #482); every other step an issue of
  this repository, not a merge request (a step of another route in force and another
  route's parent are allowed: an issue may be in several routes); the three route labels exist; the repository is one where routes work:
  its merger step is the factory's merger, the merger file on the default branch
  carries ``KNOWS_ROUTE_LOCK = 2``, and no crew has ``auto_merge`` on. A refusal
  for something on the forge that can change ends with "Post it again when this is
  fixed."
* The arrows of every route in force go to the dependency store with the source
  ``route`` (``store_deps``). Before an accepted answer is posted, the open steps the
  route before it had and the new one leaves out are labelled ``route: dropped``
  (:func:`route_locks.drop`, #439); when that write fails the answer is not posted, so
  the route is judged again on the next walk. After the walk, :func:`run_once` keeps the
  labels of every route in force (:func:`route_locks.keep`), then the forge's "blocked by"
  links (:func:`route_mirror.mirror`, #349), unless the mirror is off for the repository, then
  writes the state the page and "Needs you" read (:mod:`route_state`, #347).

* **No cycle in the union** (#482): after the judging, :func:`_no_cycles` takes the arrows of all
  routes in force together, in the order the routes came into force, and refuses the route that
  would close a cycle, naming the issues on it and the routes their arrows come from.

No decision rests on what an earlier walk kept but one: which routes were in force on the last
walk, so that the cycle check never refuses a route already running. Everything else is read from
the forge again, so a second gateway and a restart see the same thing. (The state file is for the screens, and for
the counts of walks that "Needs you" waits on before it speaks.) A forge read that fails stops the
judging of that parent for this walk; a parent whose comments cannot be read keeps the
route in force the last walk saw, and is held. Neither ever refuses a route.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from . import route_locks, route_reader, route_state
from .route_forge import ROUTE_LABELS, ForgeReadFailed, label_lines

logger = logging.getLogger(__name__)

_ANSWER = re.compile(r"<!-- factory-route-reply route=([0-9]{1,20}) result=(accepted|refused) -->")
AGAIN = "Post it again when this is fixed."
#: The id an answer is counted under when the forge did not say the id it gave it.
_UNKNOWN_ID = 2**62
EDITED = "edited; post it as a new comment"
#: Why a task is held when the route its newest answer names is not there any more (#347: "Needs you"
#: tells it from the other reasons by this text).
GONE = "the route the newest answer names is gone; post it again"
#: An answer's second line when it refuses: ``Route refused[, line N]: <reason>.`` and the sentences
#: :func:`_answer_text` may add.
_REFUSED_TEXT = re.compile(r"Route refused(?:, line ([0-9]{1,9}))?: (.+?)\.(?: The route before it stays in force\.)?"
                           r"(?: Post it again when this is fixed\.)?", re.DOTALL)


class Forge(Protocol):
    def parents(self) -> list[int]: ...
    def labelled(self, label: str) -> list[int]: ...
    def comments(self, number: int) -> list[dict[str, Any]]: ...
    def issue(self, number: int) -> dict[str, Any] | None: ...
    def labels(self) -> set[str]: ...
    def create_label(self, name: str, colour: str, description: str) -> None: ...
    def post(self, number: int, body: str) -> int | None: ...
    def add_label(self, number: int, label: str) -> None: ...
    def remove_label(self, number: int, label: str) -> None: ...
    def blocked_by(self, number: int) -> set[int]: ...
    def link(self, number: int, blocker: int) -> None: ...
    def unlink(self, number: int, blocker: int) -> None: ...


@dataclass
class Facts:
    """What the walk knows of the repository besides its issues."""

    humans: tuple[str, ...]
    me: str  # the account the walk runs as; only its answers count
    #: Why routes do not work in this repository, or ``None`` when they do.
    not_kept: str | None = None


@dataclass
class Parent:
    number: int
    #: ``{comment, steps, edges}`` of the route in force, or ``None``.
    in_force: dict[str, Any] | None = None
    #: Why no lock may come off in this task now (section 2), or ``None``.
    held: str | None = None
    posted: list[int] = field(default_factory=list)
    #: The comments read on this walk (empty when they could not be read).
    comments: list[dict[str, Any]] = field(default_factory=list)
    #: ``{route, line, reason}`` when the newest route by a person was refused, the reason as the
    #: answer gives it (#347); ``None`` otherwise.
    refused: dict[str, Any] | None = None
    #: The answer to the newest route could not be posted on this walk (#347).
    unposted: bool = False


def first_line(body: str) -> str:
    return body.split("\n", 1)[0].rstrip("\r")


def answer_of(comment: dict[str, Any], me: str) -> tuple[int, str] | None:
    """``(route id, result)`` when *comment* is an answer by *me*."""
    if not me or comment.get("author", "").casefold() != me.casefold():
        return None
    found = _ANSWER.fullmatch(first_line(comment.get("body", "")))
    return (int(found.group(1)), found.group(2)) if found else None


def where_routes_work(merger_is_factory: bool, knows_lock: bool | None, auto_merge_crews: list[str]) -> str | None:
    """Why routes do not work in a repository (section 3), or ``None`` when they do."""
    if not merger_is_factory:
        return "the repository is not merged by the factory's merger (the built-in merger or none merges it)"
    if not knows_lock:
        return "the factory's merger file on the default branch does not keep the route lock; upgrade it"
    if auto_merge_crews:
        return f"a crew has auto-merge on: {', '.join(sorted(auto_merge_crews))}"
    return None


UNREAD = "the comments of the task could not be read; the route in force before stays"


def walk(forge: Forge, facts: Facts, last: dict[int, dict[str, Any]] | None = None,
         problems: dict[int, str] | None = None, written: dict[int, list[str]] | None = None) -> list[Parent]:
    """Judge every parent once; post what has to be posted. Returns each parent's state.

    *last* is each parent's route in force as the last walk saw it. A parent whose
    comments cannot be read this walk (the forge failed, or more comments than are
    read) keeps that route, is held, and is not judged: its steps still count against
    the other parents' routes and its arrows stay, and the other parents are judged as
    usual, so nobody can stop the judging of the whole repository by filling one task
    with comments. A label write the forge refuses is put in *problems*."""
    problems = {} if problems is None else problems
    humans = {h.casefold() for h in facts.humans}
    read: dict[int, list[dict[str, Any]]] = {}
    parents: dict[int, Parent] = {}
    for number in forge.parents() + _closed_own(forge, last or {}, facts.me):
        try:
            read[number] = forge.comments(number)
        except ForgeReadFailed as exc:
            logger.warning("issue-radar routes: the comments of #%s could not be read: %s", number, exc)
            parents[number] = Parent(number, in_force=(last or {}).get(number), held=UNREAD)
            continue
        parents[number] = _state(number, read[number], humans, facts.me)
        parents[number].comments = read[number]
    labels: set[str] | None = None
    # #482: the routes to judge on this walk are taken in the order their comments were made, so
    # that of two routes that would together close a cycle every gateway refuses the same one.
    todo = [(route, number) for number, comments in read.items()
            if (route := _to_judge(comments, humans, facts.me)) is not None]
    for route, number in sorted(todo, key=lambda t: (str(t[0].get("created_at") or ""), t[0]["id"])):
        parent = parents[number]
        comments = read[number]
        others: dict[int, list[int]] = {}
        graph: dict[int, set[int]] = {}
        sources: dict[tuple[int, int], list[int]] = {}
        for p in parents.values():
            if p.number != number and p.in_force:
                for s in p.in_force["steps"]:
                    others.setdefault(s, []).append(p.number)
                for a, b in p.in_force["edges"]:
                    graph.setdefault(a, set()).add(b)
                    sources.setdefault((a, b), []).append(p.number)
        try:
            if labels is None:
                labels = forge.labels()
            verdict = _judge(forge, number, route, facts, others, labels, graph, sources)
        except ForgeReadFailed as exc:
            logger.warning("issue-radar routes: #%s not judged this walk: %s", number, exc)
            continue
        except Exception:  # noqa: BLE001 - a forge client's own error: judged again next walk
            logger.warning("issue-radar routes: #%s not judged this walk", number, exc_info=True)
            continue
        body = _answer_text(route["id"], verdict, parent.in_force)
        if verdict.accepted and parent.in_force:
            # #482: a step another route in force still names is not dropped: it left this route only.
            gone = sorted(set(parent.in_force["steps"]) - set((verdict.read or {}).get("steps", [])) - set(others))
            try:
                if not route_locks.drop(forge, gone, problems, written):
                    continue  # a refused label write: judged again, and the write tried again
            except Exception:  # noqa: BLE001 - a step not read: judged again on the next walk
                logger.warning("issue-radar routes: the left-out steps of #%s could not be read", number,
                               exc_info=True)
                continue
        try:
            posted = forge.post(number, body)
        except Exception:  # noqa: BLE001 - not posted: judged again on the next walk
            logger.warning("issue-radar routes: the answer on #%s could not be posted", number, exc_info=True)
            parent.unposted = True
            continue
        if posted is not None:
            parent.posted.append(posted)
        comments = comments + [{"id": posted if posted is not None else _UNKNOWN_ID, "author": facts.me,
                                "body": body, "edited": False, "created_at": ""}]
        parents[number] = Parent(number, posted=parent.posted, comments=comments,
                                 **_in_force(comments, humans, facts.me))
    _no_cycles(forge, parents, humans, facts.me, last or {})
    for parent in parents.values():
        if parent.in_force and facts.not_kept and not parent.held:
            parent.held = facts.not_kept
    return sorted(parents.values(), key=lambda p: p.number)


# ------------------------------------------------- the union of the routes (#482)


def _came_in(parent: Parent, me: str) -> tuple[str, int]:
    """When the route in force of *parent* came into force: the time of its accepted answer."""
    route = parent.in_force["comment"]
    for comment in parent.comments:
        found = answer_of(comment, me)
        if found and found == (route, "accepted"):
            return (str(comment.get("created_at") or ""), int(comment.get("id") or 0))
    return ("", 0)


def _created(parent: Parent) -> tuple[str, int]:
    """The creation time of the comment of *parent*'s route in force (#482: routes coming in on the
    same walk are taken in this order, so every gateway gets the same result)."""
    route = parent.in_force["comment"]
    found = next((c for c in parent.comments if c.get("id") == route), {})
    return (str(found.get("created_at") or ""), route)


def _path(graph: dict[int, set[int]], start: int, goal: int) -> list[int] | None:
    """A path ``start → … → goal`` along *graph*, or ``None``."""
    seen, todo = {start}, [[start]]
    while todo:
        path = todo.pop(0)
        if path[-1] == goal:
            return path
        for nxt in sorted(graph.get(path[-1], ())):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(path + [nxt])
    return None


def _cycle(graph: dict[int, set[int]], edges: list[list[int]]) -> list[int] | None:
    """The cycle that *edges* would close in *graph*: ``[a, b, …, a]``, or ``None``."""
    trial = {k: set(v) for k, v in graph.items()}
    for a, b in edges:
        trial.setdefault(a, set()).add(b)
    for a, b in sorted(map(tuple, edges)):
        back = _path(trial, b, a)
        if back is not None:
            return [a, *back]
    return None


def cycle_text(cycle: list[int], sources: dict[tuple[int, int], list[int]]) -> str:
    """``#380 and #470 would wait for each other: #380 → #470 → #380 (the routes of #380 and #470)``."""
    start = cycle.index(min(cycle))
    cycle = cycle[start:-1] + cycle[:start] + [min(cycle)]  # the same cycle from its lowest number
    nodes = sorted(set(cycle))
    names = [f"#{n}" for n in nodes]
    who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    routes = sorted({p for a, b in zip(cycle, cycle[1:]) for p in sources.get((a, b), [])})
    tail = ""
    if routes:
        named = [f"#{p}" for p in routes]
        tail = f" (the route{'s' if len(named) > 1 else ''} of " + (
            named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]) + ")"
    return f"{who} would wait for each other: {' → '.join(f'#{n}' for n in cycle)}{tail}"


def _no_cycles(forge: Forge, parents: dict[int, Parent], humans: set[str], me: str,
               last: dict[int, dict[str, Any]]) -> None:
    """Keep the union of the routes in force free of cycles (#482), on every walk.

    The routes are taken in the order they came into force: first those the last walk had in force
    (by the time of their accepted answer), then the ones coming in now (a new route, a parent
    reopened, an older route back because the newer one went, ``route: parent`` put back), by the
    creation time of their comment. A route that would close a cycle gets a ``refused`` answer that
    names the cycle and does not come into force; the route before it on that parent, if any, is
    then taken in its turn. A route already running is never the one refused. A parent whose
    answer cannot be posted is held with its route out of the union for this walk."""
    graph: dict[int, set[int]] = {}
    sources: dict[tuple[int, int], list[int]] = {}

    def add(parent: Parent) -> None:
        for a, b in parent.in_force["edges"]:
            graph.setdefault(a, set()).add(b)
            sources.setdefault((a, b), []).append(parent.number)

    def kept(p: Parent) -> bool:
        return bool(last.get(p.number)) and last[p.number].get("comment") == p.in_force["comment"]

    running = [p for p in parents.values() if p.in_force and (kept(p) or p.held == UNREAD)]
    coming = [p for p in parents.values() if p.in_force and p not in running]
    for parent in sorted(running, key=lambda p: (_came_in(p, me), p.number)):
        add(parent)  # in force on the last walk: never refused here
    queue = sorted(coming, key=lambda p: (_created(p), p.number))
    while queue:
        parent = queue.pop(0)
        current = parents[parent.number]
        if not current.in_force:
            continue
        cycle = _cycle(graph, current.in_force["edges"])
        if cycle is None:
            add(current)
            continue
        route_id = current.in_force["comment"]
        body = (f"<!-- factory-route-reply route={route_id} result=refused -->\n"
                f"Route refused: {cycle_text(cycle, sources)}.")
        try:
            posted = forge.post(current.number, body)
        except Exception:  # noqa: BLE001 - not posted: the route stays out and is judged again
            logger.warning("issue-radar routes: the cycle answer on #%s could not be posted", current.number,
                           exc_info=True)
            current.unposted = True
            current.held = "a route that would close a cycle is not answered yet"
            current.in_force = None
            continue
        comments = current.comments + [{"id": posted if posted is not None else _UNKNOWN_ID, "author": me,
                                        "body": body, "edited": False, "created_at": ""}]
        again = Parent(current.number, posted=current.posted + ([posted] if posted is not None else []),
                       comments=comments, **_in_force(comments, humans, me))
        parents[current.number] = again
        if again.in_force:
            queue.insert(0, again)  # the route before it comes back now: it is taken in its turn


def _closed_own(forge: Forge, last: dict[int, dict[str, Any]], me: str) -> list[int]:
    """The parents the last walk had in force as a node of their own route that are closed now
    and not told "every step is done" yet (#482): the walk reads them once more, so that the
    task's last step being done gives the same comment and finished row as any other route."""
    out = []
    for number, route in sorted(last.items()):
        if number not in (route or {}).get("steps", []):
            continue
        try:
            found = forge.issue(number)
            if not found or found.get("state") != "closed" or "route: parent" not in (found.get("labels") or []):
                continue
            if route_locks._told_done(forge.comments(number), me, route["comment"]):
                continue
        except Exception:  # noqa: BLE001 - not read: looked at again on the next walk
            logger.warning("issue-radar routes: the closed task #%s could not be read", number, exc_info=True)
            continue
        out.append(number)
    return out


def _routes(comments: list[dict[str, Any]], humans: set[str]) -> list[dict[str, Any]]:
    return [c for c in comments if c.get("author", "").casefold() in humans
            and first_line(c.get("body", "")) == route_reader.FIRST_LINE]


def _answers(comments: list[dict[str, Any]], me: str) -> dict[int, str]:
    """Each route's newest answer by *me*."""
    out: dict[int, str] = {}
    for comment in comments:  # oldest first, so a later answer wins
        found = answer_of(comment, me)
        if found:
            out[found[0]] = found[1]
    return out


def _to_judge(comments: list[dict[str, Any]], humans: set[str], me: str) -> dict[str, Any] | None:
    routes = _routes(comments, humans)
    if not routes:
        return None
    newest = routes[-1]
    said = _answers(comments, me).get(newest["id"])
    if said is None or (said == "accepted" and newest.get("edited")):
        return newest
    return None


def _state(number: int, comments: list[dict[str, Any]], humans: set[str], me: str) -> Parent:
    return Parent(number, **_in_force(comments, humans, me))


def _in_force(comments: list[dict[str, Any]], humans: set[str], me: str) -> dict[str, Any]:
    routes = {c["id"]: c for c in _routes(comments, humans)}
    answers = _answers(comments, me)
    in_force = None
    for route_id in sorted(routes, reverse=True):
        if answers.get(route_id) == "accepted" and not routes[route_id].get("edited"):
            read = route_reader.read_route(routes[route_id].get("body", ""))
            if "steps" in read:
                in_force = {"comment": route_id, "steps": read["steps"], "edges": read["edges"]}
            break
    held = None
    newest_answer = max((c["id"] for c in comments if answer_of(c, me)), default=None)
    if newest_answer is not None:
        named = answer_of(next(c for c in comments if c["id"] == newest_answer), me)[0]
        if named not in routes:
            held = GONE
    if routes and held is None:
        newest = max(routes)
        if routes[newest].get("edited"):
            held = "the newest route was edited; post it as a new comment"
        elif answers.get(newest) == "refused":
            held = "the newest route was refused"
        elif answers.get(newest) is None:
            held = "the newest route is not judged yet"
    return {"in_force": in_force, "held": held, "refused": _refusal(comments, routes, answers, me)}


def _refusal(comments: list[dict[str, Any]], routes: dict[int, dict[str, Any]], answers: dict[int, str],
             me: str) -> dict[str, Any] | None:
    """``{route, line, reason}`` of the newest route by a person when its newest answer refused it,
    the reason as that answer says it (#347); ``None`` when it was not refused."""
    if not routes:
        return None
    newest = max(routes)
    if answers.get(newest) != "refused":
        return None
    said = next((c for c in reversed(comments) if (answer_of(c, me) or (0, ""))[0] == newest), None)
    found = _REFUSED_TEXT.fullmatch((said or {}).get("body", "").partition("\n")[2].strip())
    return {"route": newest, "line": int(found.group(1)) if found and found.group(1) else None,
            "reason": found.group(2) if found else "the route was refused"}


@dataclass
class _Verdict:
    accepted: bool
    text: str  # the reason of a refusal
    line: int | None = None
    again: bool = False
    read: dict[str, Any] | None = None
    #: The lines of an accepted answer that say what each step waits for (#482).
    waits: list[str] = field(default_factory=list)


def _waits(read: dict[str, Any], states: dict[int, str], others: dict[int, list[int]], parent: int) -> list[str]:
    """Per step that waits, what it waits for and which other routes in force hold it (#482)."""
    earlier: dict[int, list[int]] = {}
    for a, b in read["edges"]:
        earlier.setdefault(b, []).append(a)
    lines = []
    for step in read["steps"]:
        open_before = sorted(a for a in earlier.get(step, []) if states.get(a) == "open")
        held = sorted(p for p in others.get(step, []) if p != parent)
        if not open_before and not held:
            continue
        line = f"#{step}"
        if open_before:
            line += " waits for " + ", ".join(f"#{a}" for a in open_before)
        if held:
            line += (" and" if open_before else "") + " is also held by the route" + \
                    ("s" if len(held) > 1 else "") + " of " + ", ".join(f"#{p}" for p in held)
        lines.append(line + ".")
    return lines


def _judge(forge: Forge, parent: int, route: dict[str, Any], facts: Facts, others: dict[int, list[int]],
           labels: set[str], graph: dict[int, set[int]] | None = None,
           sources: dict[tuple[int, int], list[int]] | None = None) -> _Verdict:
    if route.get("edited"):
        return _Verdict(False, EDITED)
    read = route_reader.read_route(route.get("body", ""))
    if "reason" in read:
        return _Verdict(False, read["reason"], line=read["line"])
    if read["steps"] == [parent]:
        return _Verdict(False, f"the route names only the task #{parent} itself")
    if any(a == parent for a, _b in read["edges"]):
        return _Verdict(False, f"an arrow goes out of the task #{parent}; it may only be the last node of its route")
    states: dict[int, str] = {}
    for step in read["steps"]:
        if step == parent:
            states[step] = "open"  # the task itself: an open issue, or it would not be walked
            continue
        found = forge.issue(step)
        if found is None:
            return _Verdict(False, f"#{step} is not an issue of this repository", again=True)
        if found.get("is_pr"):
            return _Verdict(False, f"#{step} is a merge request, not an issue")
        states[step] = str(found.get("state") or "")
    # Routes not working comes first: the walk makes no label there (#576), so a missing one is no news.
    if facts.not_kept:
        return _Verdict(False, f"routes do not work in this repository: {facts.not_kept}", again=True)
    missing = [name for name in ROUTE_LABELS if name not in labels]
    if missing:
        # #576: the walk could not make them (route_forge.make_missing); the lines that do.
        key = getattr(forge, "key", None)
        kind = getattr(key, "provider", None)
        repo = f"{key.owner}/{key.repo}" if getattr(key, "owner", None) and getattr(key, "repo", None) else None
        return _Verdict(False, f"the labels {', '.join(missing)} do not exist in the repository, and this "
                               f"gateway could not make them; make them with {label_lines(kind, missing, repo)}",
                        again=True)
    cycle = _cycle(graph or {}, read["edges"])
    if cycle is not None:
        return _Verdict(False, cycle_text(cycle, sources or {}))
    return _Verdict(True, "", read=read, waits=_waits(read, states, others, parent))


def _answer_text(route_id: int, verdict: _Verdict, before: dict[str, Any] | None) -> str:
    result = "accepted" if verdict.accepted else "refused"
    head = f"<!-- factory-route-reply route={route_id} result={result} -->"
    if verdict.accepted:
        read = verdict.read or {}
        steps = read.get("steps", [])
        lines = [head, f"Route accepted: {len(steps)} step{'s' if len(steps) != 1 else ''}."]
        lines.append(_changes(read, before))
        lines.extend(verdict.waits)
        return "\n".join(lines)
    where = f", line {verdict.line}" if verdict.line is not None else ""
    text = f"Route refused{where}: {verdict.text}."
    if before:
        text += " The route before it stays in force."
    if verdict.again:
        text += f" {AGAIN}"
    return f"{head}\n{text}"


def _changes(read: dict[str, Any], before: dict[str, Any] | None) -> str:
    if not before:
        return "It is the first route of this task."
    now_steps, old_steps = set(read.get("steps", [])), set(before["steps"])
    now_edges = {tuple(e) for e in read.get("edges", [])}
    old_edges = {tuple(e) for e in before["edges"]}
    parts = []
    for word, items in (("added", now_steps - old_steps), ("left out", old_steps - now_steps)):
        if items:
            parts.append(f"{word} {', '.join(f'#{n}' for n in sorted(items))}")
    for word, items in (("new arrows", now_edges - old_edges), ("arrows gone", old_edges - now_edges)):
        if items:
            parts.append(f"{word} {', '.join(f'#{a} → #{b}' for a, b in sorted(items))}")
    if not parts:
        return "The same steps and arrows as the route before it."
    return "Against the route before it: " + "; ".join(parts) + "."


# ---------------------------------------------------------------- the walk's step


def repo_facts(key: Any, binding: str | None, me: str) -> Facts:
    """:class:`Facts` from this gateway's records: ``humans`` of ``factory.yml`` at the
    last step run's checkout of the default branch, the binding's merger step, the
    merger file's line, and the crews' ``auto_merge``."""
    from . import crew_store, ee_layout, ee_needs_you, ee_steps, store

    decides = ee_needs_you.decides(binding) or {}
    spec = ((ee_steps.load_steps() or {}).get(binding) or {}).get("merger") if binding else None
    by_factory = isinstance(spec, dict) and spec.get("kind") != "builtin" and ee_layout.is_merger_run(
        spec.get("run"), ee_needs_you.is_source(binding))
    scope = store.provider_root(root=None, provider=key.provider, host=key.host)
    crews = crew_store.list_crews(key.owner, key.repo, scope)
    auto = [str(c.get("name") or c.get("id")) for c in crews if c.get("auto_merge") is True]
    not_kept = where_routes_work(by_factory, ee_needs_you.knows_route_lock(binding), auto)
    if not_kept and binding:
        # #579: a copy of the factory older than the gateway's release says that this is why.
        from . import ee_copy_release

        late = ee_copy_release.behind(binding, f"{key.owner}/{key.repo}")
        if late:
            not_kept = f"{not_kept}. {late['first']}"
    return Facts(humans=tuple(decides.get("humans") or ()), me=me, not_kept=not_kept)


def routes_judged(key: Any) -> bool:
    """Whether a walk of *key* would judge its routes, from this gateway's records only (no
    forge call): the forge is GitHub or GitLab, the repository is bound, and someone is named
    in ``humans``. The claim check asks it before the first walk after a restart (#346)."""
    from . import ee_needs_you, identity, provider, redmine_tracker

    if key.provider not in (provider.GITHUB, provider.GITLAB):
        return False
    if key.host and redmine_tracker.binding_for(key.host, key.owner, key.repo) is not None:
        return False
    binding = identity.binding_for(key.host, f"{key.owner}/{key.repo}")
    return bool(binding and (ee_needs_you.decides(binding) or {}).get("humans"))


def run_once(key: Any) -> list[Parent] | None:
    """One walk's routes for repository *key*, as ``automation``, then the labels of
    every route in force (:func:`route_locks.keep`); ``None`` when the forge is not
    GitHub or GitLab, or nobody is named in ``humans`` (then no comment can be a route,
    and nothing is read).

    The wait of a lock counts only walks that kept the labels: any walk of the repository that
    returns without keeping them (or fails) starts every count of it again, so a gap between
    walks never takes a lock off early."""
    repo = f"{key.host}/{key.owner}/{key.repo}"
    try:
        parents = _run_once(key, repo)
    except BaseException:
        route_locks.forget(repo)
        raise
    if parents is None:
        route_locks.forget(repo)
    return parents


def _waiting(forge: Any) -> set[int] | None:
    """The open issues that carry ``route: waiting`` (#347), or ``None`` when the forge did not say."""
    try:
        return set(forge.labelled(route_locks.WAITING))
    except ForgeReadFailed as exc:
        logger.warning("issue-radar routes: the issues that wait could not be listed: %s", exc)
        return None


def _needs_label(key: Any, root: Any) -> str:
    """The needs-human label of the repository's crew settings (the default where it has none)."""
    from . import ee_needs_you

    return str(ee_needs_you._settings(key.owner, key.repo, root).get("needs_human_label") or "").strip()


def _read_list_if_behind(key: Any, root: Any, known: set[int]) -> bool:
    """Read the open issues into the list cache when it lacks one of *known* (open steps this walk read).
    No cached list at all: nothing to fill in, the first page load or pass reads it. ``True`` when read."""
    from . import ee_reconcile, store

    snap = store.read_issues_snapshot(key.owner, key.repo, root)
    if not snap or not known:
        return False
    listed = {i.get("number") for i in snap.get("rows") or [] if isinstance(i, dict)}
    if known <= listed:
        return False
    return ee_reconcile.read_open_issues(key, root)


def _run_once(key: Any, repo: str) -> list[Parent] | None:
    from . import identity, route_forge, route_mirror, store

    forge = route_forge.for_repo(key)
    binding = identity.binding_for(key.host, f"{key.owner}/{key.repo}")
    if forge is None or not binding:
        route_locks.mark_routed(repo, False)
        return None
    with identity.acting_as(identity.AUTOMATION, binding):
        facts = repo_facts(key, binding, "")
        # #346: where someone is named in ``humans`` the claim check reads the forge for a
        # route label; a walk that fails later on keeps it on.
        route_locks.mark_routed(repo, bool(facts.humans))
        if not facts.humans:
            # Nobody's route counts now, so no route is in force: its arrows go too, and so do
            # the label writes the last walk could not make.
            root = store.provider_root(root=None, provider=key.provider, host=key.host)
            store.write_route_edges(key.owner, key.repo, [], root=root)
            store.write_route_problems(key.owner, key.repo, {}, root=root)
            store.write_route_state(key.owner, key.repo, {}, root=root)
            return None
        facts.me = forge.login() or ""
        if not facts.me:
            return None
        if facts.not_kept is None:
            # #576: a repository set up before routes has none of their labels; the walk makes them.
            left = route_forge.make_missing(forge)
            if left:
                logger.warning("issue-radar routes: %s/%s: the labels %s could not be made", key.owner,
                               key.repo, ", ".join(left))
        root = store.provider_root(root=None, provider=key.provider, host=key.host)
        problems: dict[int, str] = {}
        last = store.read_routes_in_force(key.owner, key.repo, root)
        try:
            written: dict[int, list[str]] = {}
            parents = walk(forge, facts, last, problems, written)
        except ForgeReadFailed as exc:  # the list of parents itself: nothing is known
            logger.warning("issue-radar routes: %s/%s not walked: %s", key.owner, key.repo, exc)
            return None
        # The label sets the walk wrote on dropped steps go into the cached list at once, so that the
        # dropped row does not wait for the list to be read again (#347).
        for step, names in written.items():
            try:
                store.apply_label_change_to_caches(key.owner, key.repo, step, [{"name": n} for n in names], root=root)
            except Exception:  # noqa: BLE001 - a cache is never worth a walk
                logger.warning("issue-radar routes: the cached labels of #%s were not updated", step, exc_info=True)
        kept = route_locks.keep(forge, parents, facts.me, route_locks.counter_for(repo), unread=UNREAD)
        waiting = _waiting(forge)
        # #347: which steps with the needs-human label a crew asked on, read from the forge's claim markers.
        previous = store.read_route_state(key.owner, key.repo, root)
        asked = route_state.asks(forge, previous, parents, kept, _needs_label(key, root),
                                 route_state.trusted_logins(key.host, facts.humans))
        # #522: the issues each open merge request closes as the forge links them, which is what the
        # merger holds a merge request by on GitLab; the page reads the same, not only the description.
        pulls_snap = store.read_pulls_snapshot(key.owner, key.repo, root)
        linked = route_state.closes(forge, previous, parents,
                                    [p for p in (pulls_snap or {}).get("rows") or [] if isinstance(p, dict)])
        # The links follow the labels and decide nothing (D18); a refused write turns them off.
        if not route_mirror.is_off(binding):
            try:
                mirrored = route_mirror.mirror(forge, parents, last, route_mirror.pending(binding))
            except Exception:  # noqa: BLE001 - the mirror never stops the walk
                logger.warning("issue-radar routes: %s/%s: the links were not kept", key.owner, key.repo,
                               exc_info=True)
            else:
                if mirrored.off:
                    route_mirror.turn_off(binding, mirrored.off)
                else:
                    # A step that left a route keeps its cleanup until its links are all gone.
                    route_mirror.keep_pending(binding, mirrored.pending)
        # #508: an open step the cached list does not hold yet (filed after the list was last read) has no
        # row, and the label patch above cannot reach it: the list is read again now, not at the next pass,
        # as this binding's automation, like the rest of the walk.
        _read_list_if_behind(key, root, set(written) | {s for s, read in kept.states.items()
                                                        if isinstance(read, dict) and read.get("state") == "open"})
    # #346: the crew sweep of this walk wakes the crews for each step that just lost its lock.
    route_locks.note_freed(repo, kept.freed)
    problems.update(kept.problems)
    store.write_route_state(key.owner, key.repo, route_state.build(
        previous, parents, kept, facts.not_kept, waiting, kept.now, unread=UNREAD, asked=asked, linked=linked),
        root=root)
    store.write_route_problems(key.owner, key.repo, problems, root=root)
    edges = [{"blocked": later, "blocker": earlier}
             for p in parents if p.in_force for earlier, later in p.in_force["edges"]]
    store.write_route_edges(key.owner, key.repo, edges, root=root,
                            routes={p.number: p.in_force for p in parents if p.in_force})
    for parent in parents:
        if parent.held:
            logger.info("issue-radar routes: %s/%s#%s: %s", key.owner, key.repo, parent.number, parent.held)
    return parents

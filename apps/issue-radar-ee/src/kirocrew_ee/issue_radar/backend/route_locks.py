"""Keeping the labels of a route (#439; design ``docs/designs/workflow-routes.md``,
sections 3, 9 and 10, decisions D6 to D9, D13, D14, D20; build step 3).

On every walk, after the routes are judged (:mod:`route_judge`), :func:`keep` reads the
state and the labels of every step of every route in force from the forge, never from the
dependency cache, and makes the labels equal to the route, as ``automation``:

* **On.** A step with an earlier step that is open gets ``route: waiting`` at once, also
  while its task is held.
* **Off.** A step loses ``route: waiting`` when this gateway has seen it carry the label,
  with all its earlier steps closed, under the same route in force, on every walk for at
  least :data:`WAIT_SECS` seconds and on at least :data:`WAIT_WALKS` walks (D8). The count
  starts on the first walk that sees the label on a free step and starts again when the
  route in force changes, when the step is not seen so on a walk, and after a restart: it is
  the one thing kept in this gateway's memory (D6). No lock comes off while the task is held
  (the newest route by a person is refused, edited or not judged yet, its comment is gone,
  the comments cannot be read, or routes are not kept at the merge): an error never takes a
  lock off (D20). A step whose earlier step cannot be read is not free.
* **Named again.** A step of the route in force that carries ``route: dropped`` loses it.
* **Dropped.** :func:`drop` labels an open step that a newly accepted route leaves out; the
  judge calls it before the accepted answer is posted (section 9), so it is done once for one
  route. A closed step that is left out gets nothing.
* **Done.** When every step of a route in force is closed, one comment on the parent, "every
  step of the route is done", with the hidden first line :data:`DONE_LINE`. It is looked for
  first, by the account the walk runs as, so a restart and a second gateway post nothing more.

A step is done when its issue is closed (D9). What the walk read of each step is returned in
:attr:`Kept.states`, for the state the page and "Needs you" read (#347). A label write the forge refuses is tried again
on every walk; its answer is kept for "Needs you" (:func:`problems`), a row at once.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from .route_forge import ForgeReadFailed

logger = logging.getLogger(__name__)

WAITING = "route: waiting"
DROPPED = "route: dropped"
#: The hidden first line of the one "every step is done" comment of a route.
DONE_LINE = "<!-- factory-route-done route={route} -->"
DONE_TEXT = "Every step of the route is done."
#: The wait before a lock comes off (D8): this long and this many walks, free and locked.
WAIT_SECS = 60.0
WAIT_WALKS = 2


@dataclass
class _Seen:
    #: The route comment, or (#482) the sorted comments of every route that holds the step.
    route: Any
    since: float
    walks: int


@dataclass
class Counter:
    """The wait of each locked step that is free, in this gateway's memory (D6)."""

    seen: dict[int, _Seen] = field(default_factory=dict)

    def free_walk(self, step: int, route: Any, now: float) -> bool:
        """Count one more walk on which *step* is locked and free under *route*; True when
        the wait is over."""
        entry = self.seen.get(step)
        if entry is None or entry.route != route:
            entry = self.seen[step] = _Seen(route, now, 0)
        entry.walks += 1
        return entry.walks >= WAIT_WALKS and now - entry.since >= WAIT_SECS


_COUNTERS: dict[str, Counter] = {}


def counter_for(repo: str) -> Counter:
    return _COUNTERS.setdefault(repo, Counter())


def forget(repo: str) -> None:
    """A walk that read nothing: the count of every step of *repo* starts again."""
    _COUNTERS.pop(repo, None)


# ── handed to the crews (#346, build step 4) ───────────────────────────────
#
# Both are kept in this gateway's memory, keyed like the counters (``host/owner/repo``).
# A restart forgets them: a freed step then reaches a crew by the walk's scope-label
# wake or the crew's own sweep, and the claim check reads the forge.

#: The steps this gateway took ``route: waiting`` off, not yet handed to the crew sweep.
_FREED: dict[str, set[int]] = {}
#: The issues this gateway last saw carrying a ``route:`` label (``route_forge.ROUTE_LABELS``).
_LABELLED: dict[str, set[int]] = {}
#: Per repository, whether the last walk judged routes (someone is named in ``humans``).
#: A repository not in it has had no such walk since this gateway started.
_ROUTED: dict[str, bool] = {}


def mark_routed(repo: str, on: bool) -> None:
    _ROUTED[repo] = on


def routes_on(repo: str) -> bool | None:
    """Whether the last walk of *repo* by this gateway judged its routes; ``None`` when no
    walk has said yet (a restart): not known, so not "off"."""
    return _ROUTED.get(repo)


def note_freed(repo: str, steps: list[int]) -> None:
    if steps:
        _FREED.setdefault(repo, set()).update(steps)


def take_freed(repo: str) -> set[int]:
    """The steps freed since the last call, once: the crew sweep wakes for them (``step-freed``)."""
    return _FREED.pop(repo, set())


def note_labels(repo: str, number: int, labels: Any) -> None:
    """What this gateway saw on *number* just now: whether it carries a ``route:`` label."""
    from .route_forge import ROUTE_LABELS

    names = {str(name).casefold() for name in labels or ()}
    seen = _LABELLED.setdefault(repo, set())
    if names & set(ROUTE_LABELS):
        seen.add(number)
    else:
        seen.discard(number)


def own_steps(routes: dict[int, dict[str, Any]]) -> set[int]:
    """The parents that are a node of their own route in force (#482), from
    ``store.read_routes_in_force``: such a task is work of its own, so its ``route: parent``
    does not keep a crew off it once it does not wait."""
    return {parent for parent, route in (routes or {}).items()
            if isinstance(route, dict) and parent in (route.get("steps") or [])}


def holding(labels: Any, number: int, own: set[int]) -> set[str]:
    """The route labels of *labels* that keep a crew off *number*: all three, except that
    ``route: parent`` does not on a parent in *own* (:func:`own_steps`)."""
    from .route_forge import PARENT_LABEL, ROUTE_LABELS

    names = {str(name).casefold() for name in labels or ()} & set(ROUTE_LABELS)
    return names - {PARENT_LABEL} if number in own else names


def last_seen_labelled(repo: str, number: int) -> bool:
    """Whether the last look of this gateway at *number* saw a ``route:`` label on it."""
    return number in _LABELLED.get(repo, set())


@dataclass
class Kept:
    """What one walk did to the labels."""

    put: list[int] = field(default_factory=list)       # got route: waiting
    freed: list[int] = field(default_factory=list)     # lost route: waiting
    named: list[int] = field(default_factory=list)     # lost route: dropped
    done: list[int] = field(default_factory=list)      # parents told "every step is done"
    #: Each step whose label write the forge refused, with its answer.
    problems: dict[int, str] = field(default_factory=dict)
    #: Each step of a route in force as read on this walk, before the writes above:
    #: ``{state, labels}``, or ``None`` when it could not be read (#347, ``route_state``).
    states: dict[int, dict[str, Any] | None] = field(default_factory=dict)
    #: The time the walk counted at (one reading of the clock for the whole walk).
    now: float = 0.0


def _write(forge: Any, how: str, step: int, label: str, problems: dict[int, str]) -> bool:
    try:
        (forge.add_label if how == "add" else forge.remove_label)(step, label)
        return True
    except Exception as exc:  # noqa: BLE001 - the forge clients raise their own kinds
        text = str(exc).strip().splitlines()[-1:] or [type(exc).__name__]
        problems[step] = text[0][:300]
        logger.warning("issue-radar routes: could not %s %s on #%s: %s", how, label, step, problems[step])
        return False


def drop(forge: Any, steps: list[int], problems: dict[int, str], written: dict[int, list[str]] | None = None) -> bool:
    """Label each open step of *steps* ``route: dropped`` and take ``route: waiting`` off it
    (section 9). True when every write went through; a read the forge did not answer raises
    :class:`ForgeReadFailed`, so the route is judged again on the next walk. *written* collects the
    labels of each step whose writes all went through."""
    ok = True
    for step in sorted(set(steps)):
        found = forge.issue(step)
        if not found or found.get("state") != "open":
            continue  # a closed step that is left out gets nothing
        labels = found.get("labels") or []
        done = True
        if DROPPED not in labels:
            done = _write(forge, "add", step, DROPPED, problems) and done
        if WAITING in labels:
            done = _write(forge, "remove", step, WAITING, problems) and done
        if done and written is not None:  # the labels the step has now (#347: the cached list is patched)
            written[step] = sorted({*labels, DROPPED} - {WAITING})
        ok = ok and done
    return ok


def _read(forge: Any, steps: list[int]) -> dict[int, dict[str, Any] | None]:
    """Each step's ``{state, labels}``; ``None`` for a step that could not be read."""
    out: dict[int, dict[str, Any] | None] = {}
    for step in steps:
        try:
            found = forge.issue(step)
        except ForgeReadFailed as exc:
            logger.warning("issue-radar routes: #%s could not be read: %s", step, exc)
            found = None
        out[step] = found if isinstance(found, dict) else None
    return out


def _told_done(comments: list[dict[str, Any]], me: str, route: int) -> bool:
    line = DONE_LINE.format(route=route)
    return any(c.get("author", "").casefold() == me.casefold()
               and c.get("body", "").split("\n", 1)[0].rstrip("\r") == line for c in comments)


def keep(forge: Any, parents: list[Any], me: str, counter: Counter, now: float | None = None,
         unread: str = "") -> Kept:
    """Make the labels of every route in force equal to the routes (see the module).

    The routes are taken together (#482): a step waits while any arrow into it, from any route
    in force, comes from an open issue, and its wait is counted under the set of routes that
    hold it, so a step in two routes stays locked until both free it. No lock comes off while
    any task whose route holds the step is held.

    *parents* are :class:`route_judge.Parent`; a parent whose held reason is *unread* has no
    comments this walk, so its "every step is done" is not posted until they can be read."""
    now = time.time() if now is None else now
    kept = Kept(now=now)
    touched: set[int] = set()
    routed = [p for p in parents if p.in_force]
    earlier: dict[int, set[int]] = {}
    holders: dict[int, list[Any]] = {}
    order: list[int] = []
    for parent in routed:
        for step in parent.in_force["steps"]:
            if step not in holders:
                order.append(step)
            holders.setdefault(step, []).append(parent)
            earlier.setdefault(step, set())
        for a, b in parent.in_force["edges"]:
            earlier.setdefault(b, set()).add(a)
    states = _read(forge, order)
    kept.states.update(states)
    for step in order:
        state = states.get(step)
        if state is None:
            continue  # unknown: nothing written, and the count starts again
        labels = state.get("labels") or []
        if DROPPED in labels and _write(forge, "remove", step, DROPPED, kept.problems):
            kept.named.append(step)
        if state.get("state") != "open":
            continue
        before = sorted(earlier.get(step) or ())
        if any((states.get(a) or {}).get("state") == "open" for a in before):
            if WAITING not in labels and _write(forge, "add", step, WAITING, kept.problems):
                kept.put.append(step)
            continue
        if any(states.get(a) is None for a in before) or WAITING not in labels \
                or any(p.held for p in holders[step]):
            continue  # unknown is not free; nothing to take off; an error never frees
        touched.add(step)
        under = tuple(sorted(p.in_force["comment"] for p in holders[step]))
        if counter.free_walk(step, under, now) and _write(forge, "remove", step, WAITING, kept.problems):
            kept.freed.append(step)
            counter.seen.pop(step, None)
            touched.discard(step)
    for parent in routed:
        route = parent.in_force
        mine = [states.get(s) for s in route["steps"]]
        if mine and all(s is not None and s.get("state") == "closed" for s in mine) \
                and parent.held != unread and not _told_done(parent.comments, me, route["comment"]):
            try:
                forge.post(parent.number, f"{DONE_LINE.format(route=route['comment'])}\n{DONE_TEXT}")
                kept.done.append(parent.number)
            except Exception:  # noqa: BLE001 - not posted: looked for and tried again on the next walk
                logger.warning("issue-radar routes: 'every step is done' on #%s could not be posted",
                               parent.number, exc_info=True)
    # A step not seen locked and free on this walk starts its count again.
    for step in [s for s in counter.seen if s not in touched]:
        counter.seen.pop(step, None)
    return kept

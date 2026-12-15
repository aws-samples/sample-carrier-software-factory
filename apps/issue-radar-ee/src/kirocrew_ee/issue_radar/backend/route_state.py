"""What each walk keeps of the routes of a repository, for the page and "Needs you" (#347;
design ``docs/designs/workflow-routes.md``, sections 7 and 10; build step 6).

After the judging and the keeping of the labels (:mod:`route_judge`, :mod:`route_locks`),
:func:`build` makes the record that :func:`store.write_route_state` writes beside
``route-deps.json``. The screens read this file and no forge, so a poll of ``GET /needs-you``
and a call of ``GET /deps`` cost nothing on the forge (:mod:`route_view`). It holds, for each
parent found by ``route: parent``:

* ``in_force``: the route in force (``{comment, steps, edges}``) or ``None``, and ``held``,
  why no lock may come off in that task (the text of :class:`route_judge.Parent`);
* ``dropped``: the steps a route of this parent left out, so that a step with ``route: dropped`` is
  shown under the parent that dropped it;
* ``refused``: the newest route by a person when its newest answer refused it, with the line and
  the reason as the answer gives them;
* ``finished``: every step of the route in force was read as closed on this walk;
* ``steps``: each step of the route in force, as the forge says it after this walk's label
  writes (``{open, labels}``). A step the forge did not answer for keeps what the last walk read:
  an unread step is never taken for done or free;
  Each step may also have ``asked: true`` and ``said``: a crew's claim marker is on the step that carries
  the needs-human label, and the first line of the newest other comment by the marker's author
  (:func:`asks`; read from the forge, so every gateway has it);
* ``unposted``: the walks in a row on which the answer to the newest route could not be posted;
* ``moved_at``: when the route last moved: a new route in force, or a step whose state or labels
  changed. "Nothing moved in the route of #N" is read from it.

and for the repository: ``unnamed``, for each open issue that carries ``route: waiting`` and is
named by no route in force, the walks in a row it was seen so; and ``not_kept``, why routes are
not kept at the merge (:func:`route_judge.where_routes_work`), or ``None``.

Counts are of walks, kept in the file: a restart does not start them again, and two gateways each
count their own. A read the forge did not answer (the list of ``route: waiting`` issues) leaves
the counts as they were.
"""

from __future__ import annotations

import logging
from typing import Any

from . import route_locks

logger = logging.getLogger(__name__)

#: A crew's claim comment carries this marker (``crew_store`` / the claim protocol); any account may have
#: written the comment it is in. Crews never claim an issue that carries the needs-human label, so a
#: step with the label and a marker on it is one a crew asked a question on; a person's step has none.
CLAIM_MARKER = "<!-- kirocrew-crew v=1 "
SAID_MAX = 300


def _labels_after(labels: list[str], step: int, kept: route_locks.Kept) -> list[str]:
    """The labels a step has after this walk's writes (*kept* lists only the writes that went through)."""
    out = set(labels)
    if step in kept.put:
        out.add(route_locks.WAITING)
    if step in kept.freed:
        out.discard(route_locks.WAITING)
    if step in kept.named:
        out.discard(route_locks.DROPPED)
    return sorted(out)


def _said(comments: list[dict[str, Any]], marked: list[dict[str, Any]]) -> str:
    """The first line (at most :data:`SAID_MAX` characters, HTML comments stripped) of the newest comment
    by the author of the newest claim marker that is not itself a claim comment."""
    from . import ee_needs_you

    author = str(marked[-1].get("author") or "").casefold()
    for comment in reversed(comments):
        body = str(comment.get("body") or "")
        if CLAIM_MARKER in body or str(comment.get("author") or "").casefold() != author:
            continue
        said = ee_needs_you._first_said(body)
        line = next((x.strip() for x in said.splitlines() if x.strip()), "")
        if line:
            return "".join(ch if ch.isprintable() else " " for ch in line).strip()[:SAID_MAX]
    return ""


def trusted_logins(host: str, humans: Any) -> set[str]:
    """The case-folded logins of the factory's own accounts on *host* as this gateway knows them (the
    merger, the triager, the automation account and every crew's, as the merger runs and the access
    checks recorded them: ``ee_merger.past_logins`` and ``_ref_logins``), without anybody named in
    ``humans``. A claim marker counts only from one of these."""
    from . import ee_merger

    known = set((ee_merger.past_logins() or {}).get(host) or []) | set(ee_merger._ref_logins(host).values())
    return {x.casefold() for x in known} - {str(h).casefold() for h in humans or ()}


def asks(forge: Any, previous: dict[str, Any], parents: list[Any], kept: route_locks.Kept,
         needs: str, trusted: set[str] | frozenset = frozenset()) -> dict[int, dict[str, Any]]:
    """``{step: {asked: True, said}}`` for each open step of a route in force that carries the needs-human
    label *needs* and has a crew's claim marker on the forge, by an account in *trusted* (#347).

    A step already known as asked is not read again (it stays while the label stays and goes with it);
    any other step with the label has its comments read. A read that fails leaves the step as it was."""
    out: dict[int, dict[str, Any]] = {}
    needs = needs.casefold()
    if not needs:
        return out
    before = previous.get("parents") or {}
    for parent in parents:
        if not parent.in_force:
            continue
        old = (before.get(parent.number) or {}).get("steps") or {}
        for step in parent.in_force["steps"]:
            read = kept.states.get(step)
            if not isinstance(read, dict) or read.get("state") != "open":
                continue
            if needs not in {x.casefold() for x in _labels_after(list(read.get("labels") or []), step, kept)}:
                continue
            was = old.get(step) or {}
            if was.get("asked"):
                out[step] = {"asked": True, "said": was.get("said") or ""}
                continue
            try:
                comments = forge.comments(step)
            except Exception as exc:  # noqa: BLE001 - the step stays as it was; the next walk reads again
                logger.warning("issue-radar routes: the comments of #%s could not be read: %s", step, exc)
                continue
            # A marker is a crew's only when the comment is by one of the factory's own accounts: anybody
            # may comment, and text in the operator's Answer workflow must not come from just anybody.
            marked = [c for c in comments if CLAIM_MARKER in str(c.get("body") or "")
                      and str(c.get("author") or "").casefold() in trusted]
            if marked:
                out[step] = {"asked": True, "said": _said(comments, marked)}
    return out


def closes(forge: Any, previous: dict[str, Any], parents: list[Any],
           pulls: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """#522: ``{merge request: {at, issues}}`` for each open merge request of the cached list *pulls*,
    the issues the forge itself links as closed by it (``forge.closing``), as the factory's merger reads
    them on GitLab. Read only while a route is in force, and once per ``updated_at`` (``at``): an entry
    of the last walk at the same ``updated_at`` is kept without a call. A forge that links none of its
    own (GitHub) keeps nothing, and a read that fails leaves that merge request out (the page then reads
    its description, as before)."""
    from . import route_forge

    if not any(p.in_force for p in parents):
        return {}
    before = previous.get("closes") or {}
    out: dict[int, dict[str, Any]] = {}
    for pull in pulls:
        number = pull.get("number") if isinstance(pull, dict) else None
        if not isinstance(number, int) or pull.get("state", "open") != "open":
            continue
        at = str(pull.get("updated_at") or "")
        was = before.get(number)
        if was and was.get("at") == at:
            out[number] = was
            continue
        try:
            found = forge.closing(number)
        except route_forge.ForgeReadFailed as exc:
            logger.warning("issue-radar routes: the issues merge request %s closes could not be read: %s", number, exc)
            continue
        if found is None:
            return {}
        out[number] = {"at": at, "issues": list(found)}
    return out


def build(previous: dict[str, Any], parents: list[Any], kept: route_locks.Kept, not_kept: str | None,
          waiting: set[int] | None, now: float, unread: str = "",
          asked: dict[int, dict[str, Any]] | None = None,
          linked: dict[int, dict[str, Any]] | None = None) -> dict[str, Any]:
    """The state of this walk (:func:`store.read_route_state`'s shape).

    *previous* is the state the last walk wrote, *parents* the :class:`route_judge.Parent` of this
    walk, *kept* what :func:`route_locks.keep` read and wrote, *waiting* the open issues that carry
    ``route: waiting`` (``None``: the forge did not say), *unread* the held text of a parent whose
    comments could not be read (its record stays as the last walk left it, except its steps), *asked*
    what :func:`asks` found (a step the walk could read keeps ``asked`` and ``said`` only from it),
    *linked* what :func:`closes` read (kept as ``closes`` when there is any)."""
    before = previous.get("parents") or {}
    out: dict[int, dict[str, Any]] = {}
    named: set[int] = set()
    for parent in parents:
        old = before.get(parent.number) or {}
        route = parent.in_force
        read_ok = parent.held != unread
        entry: dict[str, Any] = {
            "in_force": route, "held": parent.held,
            "refused": parent.refused if read_ok else old.get("refused"),
            "finished": False,
            "unposted": (old.get("unposted", 0) + 1) if parent.unposted else 0,
            "moved_at": old.get("moved_at"), "steps": {}, "dropped": list(old.get("dropped") or [])}
        if route:
            named.update(route["steps"])
            old_steps = old.get("steps") or {}
            for step in route["steps"]:
                read = kept.states.get(step)
                if isinstance(read, dict):
                    labels = _labels_after(list(read.get("labels") or []), step, kept)
                    entry["steps"][step] = {"open": read.get("state") == "open", "labels": labels,
                                            **((asked or {}).get(step) or {})}
                elif step in old_steps:
                    entry["steps"][step] = old_steps[step]
            entry["finished"] = bool(route["steps"]) and all(
                step in entry["steps"] and not entry["steps"][step]["open"] for step in route["steps"]) \
                and all(isinstance(kept.states.get(step), dict) for step in route["steps"])
            # The steps a newer route of this parent left out (they carry route: dropped, #347): the
            # page names their parent. A step put back is not dropped any more.
            left = set((old.get("in_force") or {}).get("steps") or []) - set(route["steps"])
            entry["dropped"] = sorted((set(entry["dropped"]) | left) - set(route["steps"]))
            same_route = (old.get("in_force") or {}).get("comment") == route["comment"]
            if not same_route or entry["steps"] != {k: v for k, v in old_steps.items() if k in route["steps"]} \
                    or entry["moved_at"] is None:
                entry["moved_at"] = now
        out[parent.number] = entry
    counts = previous.get("unnamed") or {}
    if waiting is None:
        unnamed = {n: c for n, c in counts.items() if n not in named}
    else:
        unnamed = {n: counts.get(n, 0) + 1 for n in sorted(waiting - named)}
    return {"not_kept": not_kept, "unnamed": unnamed, "parents": out, **({"closes": linked} if linked else {})}

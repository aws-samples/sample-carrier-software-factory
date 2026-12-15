"""The mirror on the forge (#349; design ``docs/designs/workflow-routes.md``, section 3 "The
mirror on the forge", sections 7, 8 and 10, decision D18; build step 9).

On every walk, after the labels are kept (:mod:`route_locks`), :func:`mirror` makes the forge's
own "blocked by" links equal to every route in force, one way, as ``automation``:

* For every arrow ``A --> B`` of the route, B is blocked by A. A missing link is added.
* A "blocked by" link between two issues of the route that no route in force has is removed
  (#482: a link another route wants stays).
  So are the links between a step that left the route (one the route in force before had and
  this one leaves out) and the route's issues. Such a step stays in :data:`PENDING_FILE` until a
  walk has read its links and removed every one of them, so a failed read or removal is tried
  again on the next walk.
* A link that touches an issue outside the route, or of another repository, is never added or
  removed (:mod:`route_forge` never returns one of another repository).
* The links are never read back as truth: nothing here is passed to a lock, and the walk's
  locks and labels are decided before it runs. A link removed by hand comes back on the next
  walk.

When the forge refuses a write (its answer names an HTTP 4xx status: no right, no such
feature, no blocking links on the GitLab plan; never a bare number, which may be an issue's), the mirror turns itself off for that repository: it is kept
in :data:`OFF_FILE` with the forge's answer, the Setup page says so in one line
(``route_mirror_off``, :func:`off_lines`), and no link of that repository is written again.
The order is kept all the same. Any other failure (a read the forge did not answer, a network
error) leaves that step for the next walk.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .route_forge import ForgeReadFailed

logger = logging.getLogger(__name__)

#: The repositories whose mirror is off, in the app's data folder: ``{binding: {at, said}}``.
OFF_FILE = "route-mirror-off.json"
#: The steps that left a route and whose links are not all removed yet: ``{binding: {parent: [steps]}}``.
PENDING_FILE = "route-mirror-pending.json"
OFF_CODE = "route_mirror_off"
#: A write the forge refused, rather than one that did not reach it. Only a status the answer
#: names as a status counts: gh's ``(HTTP 403)`` (any 4xx but 429, a throttle), GitLab's
#: ``403 Forbidden``, ``404 Not Found``, ``400 Bad Request`` and ``422 Unprocessable``, and a
#: licence answer. A number alone never counts: the request path holds issue numbers.
_REFUSED = re.compile(r"\bHTTP 4(?:0[0-9]|1[0-9]|2[0-8])\b|\b403 Forbidden\b|\b404 Not Found\b|"
                      r"\b400 Bad Request\b|\b422 Unprocessable|not available for (?:the )?current licen[cs]e",
                      re.IGNORECASE)
#: #556: GitHub answers a primary or a secondary rate limit, and its older abuse limit, with HTTP 403:
#: a throttle, not a refusal, so it never turns the mirror off. Its own words for them.
_THROTTLED = re.compile(r"\brate limit\b|\babuse detection\b|\babuse rate limit\b", re.IGNORECASE)


@dataclass
class Mirrored:
    """What one walk did to the links."""

    added: list[tuple[int, int]] = field(default_factory=list)    # (blocked, blocker)
    removed: list[tuple[int, int]] = field(default_factory=list)  # (blocked, blocker)
    #: Each parent's steps that left its route and whose links are not all removed yet.
    pending: dict[int, list[int]] = field(default_factory=dict)
    #: The forge's answer when a write was refused and the mirror turned off on this walk.
    off: str | None = None


def _path() -> Path:
    from . import ee_steps

    return ee_steps._data_dir() / OFF_FILE


def _read(name: str = OFF_FILE) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads((_path().parent / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def is_off(binding: str) -> dict[str, str] | None:
    """``{at, said}`` when the mirror of *binding*'s repository is off, else ``None``."""
    return _read().get(binding)


def turn_off(binding: str, said: str) -> None:
    from kiro_crew.atomic_write import atomic_write

    data = _read()
    if binding in data:
        return
    data[binding] = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "said": said[:300]}
    _path().parent.mkdir(parents=True, exist_ok=True)
    atomic_write(_path(), json.dumps(data, indent=2, sort_keys=True))


def off_lines(bindings: dict[str, Any]) -> list[dict[str, str]]:
    """The Setup page's line for each repository whose mirror is off."""
    off = _read()
    return [{"code": OFF_CODE, "binding": bid,
             "detail": f"{(bindings.get(bid) or {}).get('project') or bid}: the forge refused a \"blocked by\" "
                       f"link ({off[bid].get('said') or 'no answer'}), so the routes' links are not written there "
                       f"since {off[bid].get('at')}; the order of each route is kept all the same"}
            for bid in sorted(off) if bid in bindings]


def pending(binding: str) -> dict[int, list[int]]:
    """The steps of each parent that left its route and still have links to remove."""
    out: dict[int, list[int]] = {}
    for parent, steps in (_read(PENDING_FILE).get(binding) or {}).items():
        try:
            out[int(parent)] = sorted({int(s) for s in steps})
        except (TypeError, ValueError):
            continue
    return out


def keep_pending(binding: str, left: dict[int, list[int]]) -> None:
    """Keep *left* (:attr:`Mirrored.pending`) for *binding*; written only when it changed."""
    from kiro_crew.atomic_write import atomic_write

    data = _read(PENDING_FILE)
    now = {str(p): sorted(set(s)) for p, s in sorted(left.items()) if s}
    if (data.get(binding) or {}) == now:
        return
    if now:
        data[binding] = now
    else:
        data.pop(binding, None)
    _path().parent.mkdir(parents=True, exist_ok=True)
    atomic_write(_path().parent / PENDING_FILE, json.dumps(data, indent=2, sort_keys=True))


def refused(exc: BaseException) -> bool:
    """The forge said no to the write (as opposed to not being reached, or throttling)."""
    if isinstance(exc, ForgeReadFailed):
        return False
    said = str(exc)
    return bool(_REFUSED.search(said)) and not _THROTTLED.search(said)


def _said(exc: BaseException) -> str:
    text = str(exc).strip().splitlines()[-1:] or [type(exc).__name__]
    return text[0][:300]


def mirror(forge: Any, parents: list[Any], last: dict[int, dict[str, Any]] | None = None,
           left: dict[int, list[int]] | None = None) -> Mirrored:
    """Make the "blocked by" links of every route in force equal to the route (see the module).

    *parents* are :class:`route_judge.Parent`; *last* is each parent's route in force as the
    walk before saw it, and *left* the steps that left a route on an earlier walk and still have
    links (:func:`pending`): both are steps whose links to the route are removed. The answer's
    :attr:`Mirrored.pending` holds the ones that still have some."""
    done = Mirrored()
    # #482: an issue may be in several routes. A link any route in force wants is kept, whichever
    # route's turn it is, so two routes that share issues never add and remove the same link.
    wanted: dict[int, set[int]] = {}
    for parent in parents:
        for a, b in (parent.in_force or {}).get("edges") or []:
            wanted.setdefault(int(b), set()).add(int(a))
    for parent in parents:
        route = parent.in_force
        if not route:
            continue
        steps = {int(s) for s in route["steps"]}
        before = {int(s) for s in ((last or {}).get(parent.number) or {}).get("steps") or []}
        gone = (before | set((left or {}).get(parent.number) or [])) - steps
        ours = steps | gone
        unfinished: set[int] = set()  # gone steps with a link that may still be there
        want: dict[int, set[int]] = {s: set() for s in ours}
        for a, b in route["edges"]:
            want.setdefault(int(b), set()).add(int(a))
        keep = {s: wanted.get(s, set()) & ours for s in ours}  # what another route wants stays
        for step in sorted(ours):
            try:
                have = forge.blocked_by(step) & ours
            except ForgeReadFailed as exc:
                logger.warning("issue-radar routes: the links of #%s could not be read: %s", step, exc)
                unfinished |= gone if step not in gone else {step}  # unseen links to or of a gone step
                continue
            for how, pairs in (("add", sorted(want[step] - have)), ("remove", sorted(have - want[step] - keep[step]))):
                for blocker in pairs:
                    try:
                        (forge.link if how == "add" else forge.unlink)(step, blocker)
                    except Exception as exc:  # noqa: BLE001 - the forge clients raise their own kinds
                        if refused(exc):
                            done.off = _said(exc)
                            logger.warning("issue-radar routes: the forge refused to %s \"#%s blocked by #%s\"; "
                                           "the mirror is off for this repository: %s", how, step, blocker, done.off)
                            return done
                        logger.warning("issue-radar routes: could not %s \"#%s blocked by #%s\": %s", how, step,
                                       blocker, _said(exc))
                        unfinished |= {step, blocker} & gone
                        continue
                    (done.added if how == "add" else done.removed).append((step, blocker))
        if unfinished:
            done.pending[parent.number] = sorted(unfinished)
    return done

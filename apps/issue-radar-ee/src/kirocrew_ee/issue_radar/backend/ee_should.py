"""EE (#711): what the gateway is set to do and cannot, one plain line per case.

The gateway was silent exactly where a person needs a word: set to do something, doing nothing.
Each case below is one function that says, in the person's words, what is not happening and what
is missing. The Activity log (``ee_activity``, process ``check``, event ``cannot``), "Needs you"
(``ee_needs_you``), the issue and merge request pages (through the log) and the free-hands table
(``ee_coverage``) call these functions, so they never disagree. A case is written to the log when
it appears or changes, and a ``cleared`` line when it ends (``ee_activity.condition`` and
``clear``); a repeat writes nothing.

The states and their codes (``reason`` of the line; ``docs/modules/activity.md`` lists them):

* ``merging_no_merger``, ``merging_shims_down``: "Merges here" is on and no merger step or
  built-in merger runs for the repository, with the cause. A "Needs you" row.
* ``triage_no_crew``, ``triage_crew_paused``: "Triages here" is on, no triager step runs and no
  crew with the role triager exists for the repository, or it is paused. A "Needs you" row.
* ``step_stopped``, ``step_shims_down``, ``step_off_here``: a step is due and is not run
  (``ee_steps.may_run``), with the cause.
* ``no_crew_covers``: an open issue of the factory that no live crew's scope covers.
* ``waiting``: an issue a crew's scope covers that is not taken: which crews cover it and, per
  crew, which of the three causes holds (``mid_turn``, ``acting_item``, ``at_limit``).
* ``first_sight``: a crew or a scope seen for the first time: the open issues it matches are
  marked as seen, and the next change wakes it.

Text that came from the code host (a label) is passed as text. Every function is pure but the
two ``check_*`` writers; a check that fails is a warning in the gateway's log and never fails the
pass it runs in.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

logger = logging.getLogger("kirocrew.app.issue-radar-ee.should")

PROCESS = "check"
EVENT = "cannot"

# The repository's two role states: shown in "Needs you", since only a person can fix them.
MERGING_NO_MERGER = "merging_no_merger"
MERGING_SHIMS_DOWN = "merging_shims_down"
TRIAGE_NO_CREW = "triage_no_crew"
TRIAGE_CREW_PAUSED = "triage_crew_paused"
NEEDS_YOU = (MERGING_NO_MERGER, MERGING_SHIMS_DOWN, TRIAGE_NO_CREW, TRIAGE_CREW_PAUSED)
# A step that is due and is not run.
STEP_STOPPED, STEP_SHIMS_DOWN, STEP_OFF_HERE = "step_stopped", "step_shims_down", "step_off_here"
# The issues.
NO_CREW_COVERS, WAITING, FIRST_SIGHT = "no_crew_covers", "waiting", "first_sight"
# Why a crew whose scope covers an issue does not take it (``crew_runtime._can_take``).
MID_TURN, ACTING_ITEM, AT_LIMIT = "mid_turn", "acting_item", "at_limit"
# A covering crew that is draining (``ee_gateway.drain_reason``): it finishes its items, takes no new one.
DRAINING = "draining"
#: Every code above: the fixed words the door passes on (``ee_activity.FIXED_REASONS``).
CODES = (*NEEDS_YOU, STEP_STOPPED, STEP_SHIMS_DOWN, STEP_OFF_HERE, NO_CREW_COVERS, WAITING, FIRST_SIGHT)

# ------------------------------------------------------------------ the words (one function per state)


def merging_idle(binding: str, roles: dict[str, Any] | None = None,
                 steps: dict[str, Any] | None = None) -> tuple[str, str] | None:
    """``(code, text)`` when "Merges here" is on for *binding* and nothing merges it, else ``None``.

    On (``ee_gateway.role_here``: the switch and an account of its own) and no merger step in
    ``steps.json``: on GitHub nothing merges (the old sweep is GitLab's only); on GitLab the old
    sweep merges it, so that is no case. The shims down hold every step. *steps*: ``load_steps()``."""
    from . import ee_creds, ee_gateway, ee_steps

    roles = ee_creds.load_roles() if roles is None else roles
    if not ee_gateway.role_here(binding, "merger", roles):
        return None
    if steps is None:
        try:
            steps = ee_steps.load_steps()
        except ee_steps.StepError:
            return None  # an unusable steps.json is the setup check's problem, said there
    has_step = "merger" in (steps.get(binding) or {})
    if has_step and ee_gateway._shims_down():
        return (MERGING_SHIMS_DOWN, "Merging is on here and nothing merges: the app's shims are not installed on "
                                    "this gateway (see the Setup page), so no step runs.")
    if not has_step and _provider(roles, binding) != "gitlab":
        return (MERGING_NO_MERGER, "Merging is on here and nothing merges: this repository has no merger step in "
                                   "this gateway's config.")
    return None


def triage_idle(binding: str, roles: dict[str, Any] | None = None,
                crews: Iterable[dict[str, Any]] | None = None,
                steps: dict[str, Any] | None = None) -> tuple[str, str] | None:
    """``(code, text)`` when "Triages here" is on for *binding* and nothing triages it, else ``None``:
    no triager step in ``steps.json`` (the labeller with no model) and no crew with the role
    triager (``ee_triage``, ``triage-crews.json``) for the repository, or every such crew is paused.
    *crews*: the repository's crew records (``crew_store``), read when ``None``."""
    from . import ee_creds, ee_gateway, ee_steps, ee_triage

    roles = ee_creds.load_roles() if roles is None else roles
    if not ee_gateway.role_here(binding, "triager", roles):
        return None
    if steps is None:
        try:
            steps = ee_steps.load_steps()
        except ee_steps.StepError:
            return None
    if "triager" in (steps.get(binding) or {}):
        return None  # the triager step labels the issues
    try:
        mine = {cid for cid, e in ee_triage.load().items() if e.get("binding") == binding}
    except ValueError:
        return None  # an unreadable store holds triage off already (ee_gateway.REASON_TRIAGE_UNREADABLE)
    records = list(_crews_of(roles, binding) if crews is None else crews)
    live = [c for c in records if str(c.get("id")) in mine and not c.get("retired_at")]
    if not live:
        return (TRIAGE_NO_CREW, "Triage is on here and nothing is triaged: no crew with the role triager exists "
                                "for this repository.")
    if all(c.get("enabled") is False for c in live):
        names = ", ".join(str(c.get("name") or c.get("id")) for c in live)
        return (TRIAGE_CREW_PAUSED, f"Triage is on here and nothing is triaged: its triage crew {names} is paused.")
    return None


def step_refused(binding: str, step: str) -> tuple[str, str] | None:
    """``(code, text)`` of why a due step of *binding* is not run (``ee_steps.may_run`` said no)."""
    from . import ee_gateway

    if ee_gateway.stopped():
        return (STEP_STOPPED, f"The {step} step is due and is not run: {ee_gateway.REASON_STOPPED}.")
    if ee_gateway._shims_down():
        return (STEP_SHIMS_DOWN, f"The {step} step is due and is not run: the app's shims are not installed on "
                                 "this gateway (see the Setup page).")
    if step in ee_gateway.ROLES:
        what = {"merger": "Merges here", "triager": "Triages here"}[step]
        return (STEP_OFF_HERE, f"The {step} step is due and is not run: \"{what}\" is off for this repository, or "
                               f"the {step} has no account of its own here.")
    return None


def crew_cause(crew: dict[str, Any], cause: str | None) -> str:
    """One crew's words for why it does not take an issue its scope covers: *cause* is
    :data:`MID_TURN`, :data:`ACTING_ITEM` or :data:`AT_LIMIT` (``crew_runtime.take_block``)."""
    name = str(crew.get("name") or crew.get("id") or "a crew")
    limit = crew.get("max_open")
    if cause == AT_LIMIT:
        return f"{name} is at its limit of {limit}" if isinstance(limit, int) else f"{name} is at its limit"
    if cause == MID_TURN:
        return f"{name} is in a turn"
    if cause == ACTING_ITEM:
        return f"{name} is working on another item"
    if cause == DRAINING:
        return f"{name} is finishing its work and takes no new issue"
    if crew.get("enabled") is False:
        return f"{name} is paused"
    return f"{name} can take it"


def waiting_text(causes: list[tuple[dict[str, Any], str | None]]) -> str:
    """"Waiting: Cigar is at its limit of 3, Butterfly is paused": the crews that cover an issue
    and not take it, each with its cause."""
    return "Waiting: " + ", ".join(crew_cause(c, why) for c, why in causes) + "."


def uncovered_text(labels: Iterable[str]) -> str:
    """"No crew takes this: no scope covers `factory, tier::2`"."""
    names = ", ".join(sorted(labels)) or "no label"
    return f"No crew takes this: no scope covers `{names}`."


def first_sight_text(crew: dict[str, Any], count: int) -> str:
    name = str(crew.get("name") or crew.get("id") or "the crew")
    return (f"{name}: marked {count} open issue{'' if count == 1 else 's'} as seen; "
            "the next change wakes it.")


# ------------------------------------------------------------------ the writers


def check_repo(binding: str | None) -> list[tuple[str, str]]:
    """The two role states of *binding*, written to the log on change (the watcher's pass,
    once per repository). Returns what holds now, ``(code, text)``."""
    if not binding:
        return []
    from . import ee_activity

    held: list[tuple[str, str]] = []
    try:
        _clear_gone(binding)
        for fn, what in ((merging_idle, "merging"), (triage_idle, "triage")):
            got = fn(binding)
            item = f"repo:{what}"
            # The old cause ends first, so the log reads in the order things happened.
            ee_activity.clear(PROCESS, binding=binding, item=item, keep={got[0]} if got else frozenset())
            if got:
                held.append(got)
                ee_activity.condition(PROCESS, EVENT, reason=got[0], binding=binding, item=item, text=got[1])
        # The tab's top line: when the check last ran and what it found (the GPT review of 98643f8d).
        ee_activity.ran(PROCESS, True, f"{binding}: " + (", ".join(code for code, _ in held) or "ok"))
    except Exception:  # noqa: BLE001 - a view's bookkeeping never stops the pass
        logger.warning("issue-radar-ee: the set-but-idle check of %s failed", binding, exc_info=True)
        ee_activity.ran(PROCESS, False, f"{binding}: the check failed")
    return held


def note_step(binding: str, step: str, ran: bool) -> None:
    """A due step: when it is not run, the cause once; when it runs again, ``cleared``."""
    from . import ee_activity

    item = f"step:{step}"
    try:
        got = None if ran else step_refused(binding, step)
        ee_activity.clear(PROCESS, binding=binding, item=item, keep={got[0]} if got else frozenset())
        if got:
            ee_activity.condition(PROCESS, EVENT, reason=got[0], binding=binding, item=item, text=got[1])
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: the step check of %s %s failed", binding, step, exc_info=True)


def note_issues(binding: str | None, held: dict[int, tuple[str, str]], seen: Iterable[int] | None = None,
                repo: str = "", open_numbers: Iterable[int] | None = None) -> None:
    """After a pass over one page of open issues: *held* is ``{number: (code, text)}`` of the issues
    that wait (no crew covers them, or the crews that do cannot take them). New or changed ones are
    written; an issue of *seen* (the numbers on the page) that no longer waits is ``cleared``. An
    issue the page did not show keeps its line: a page is not the whole repository. The text holds
    the causes, so a changed cause is a new line (its reason stays ``waiting``: the text is kept as
    the key's last part). *repo*: the repository, which names the keys when there is no binding, so
    two repositories without one never end each other's lines. *open_numbers*: the repository's open
    issues, when known; a held issue not among them closed, so its line ends too."""
    from . import ee_activity

    try:
        ns = "" if binding else f"{repo}#"
        keys = {number: f"{ns}issue{number}::{_digest(text)}" for number, (_reason, text) in held.items()}
        page = set(held) | set(seen if seen is not None else held)
        opened = None if open_numbers is None else set(open_numbers)
        _clear_issue_keys(binding, ns, set(keys.values()), page, opened)  # what ended first, then what is new
        for number, (reason, text) in sorted(held.items()):
            ee_activity.condition(PROCESS, EVENT, reason=reason, binding=binding, kind="issue", number=number,
                                  key=keys[number], text=text)
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: the issue check of %s failed", binding or repo, exc_info=True)


def note_first_sight(binding: str | None, crew: dict[str, Any], count: int) -> None:
    """A crew or a scope seen for the first time: one line, which ends at its next sight."""
    from . import ee_activity

    try:
        ee_activity.record(PROCESS, EVENT, binding=binding, crew_id=str(crew.get("id") or ""), reason=FIRST_SIGHT,
                           text=first_sight_text(crew, count))
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: the first-sight line of %s failed", binding, exc_info=True)


def needs_you_rows(binding: str | None, crews: list[dict[str, Any]] | None = None) -> list[tuple[str, str]]:
    """The "Needs you" rows of *binding*: the two role states that hold now, ``(code, text)``.
    *crews*: the repository's crew records, as "Needs you" read them.

    A triage crew a person paused is not a row: that pause is the person's own choice, as "Needs
    you" says of every crew (``ee_needs_you._stopped``); the log still says it. One the app paused
    is the crew's own row already ("Crew Beta is paused"), so it is not a second one."""
    if not binding:
        return []
    out = []
    for fn in (merging_idle, triage_idle):
        try:
            got = fn(binding) if fn is merging_idle else fn(binding, crews=crews)
            if got and got[0] == TRIAGE_CREW_PAUSED:
                got = None
        except Exception:  # noqa: BLE001 - a row the check cannot work out is not shown
            logger.warning("issue-radar-ee: %s of %s failed", fn.__name__, binding, exc_info=True)
            got = None
        if got:
            out.append(got)
    return out


# ------------------------------------------------------------------ helpers


def _digest(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _clear_issue_keys(binding: str | None, ns: str, keep: set[str], page: set[int],
                      opened: set[int] | None = None) -> None:
    """End every held issue line of this check for *binding* (and namespace *ns*) whose key is not in
    *keep* and whose issue is on *page*, or is not among the open issues *opened* (it closed), unless
    it is newer than all of them (the list was read before it was opened)."""
    from . import ee_activity

    prefix = ee_activity._key(PROCESS, binding, "", "").rsplit("|", 2)[0] + "|" + ns + "issue"
    with ee_activity._lock:
        entries = ee_activity._load_open()
        # An issue newer than every one the open list has came after that list was read: not closed.
        newest = max(opened) if opened else None
        done = [k for k in entries if k.startswith(prefix) and k.split("|")[2] not in keep
                and (entries[k].get("number") in page
                     or (newest is not None and isinstance(n := entries[k].get("number"), int)
                         and n <= newest and n not in opened))]
        for k in done:
            e = entries.pop(k)
            ee_activity._append(ee_activity._line(
                PROCESS, "cleared", binding=binding, kind=e.get("kind"), number=e.get("number"),
                reason=e.get("reason"), text=f"ended: {e.get('text', '')}", since=e.get("since")))
        if done:
            ee_activity._save_open(entries)


def _clear_gone(binding: str) -> None:
    """End the lines of this check whose subject is gone: a step of *binding* no longer in
    ``steps.json``, and every line of a binding no longer in the role store. A step or a binding
    removed is never seen again, so nothing else would end its line."""
    from . import ee_activity, ee_creds, ee_steps

    try:
        steps = ee_steps.load_steps()
    except ee_steps.StepError:
        steps = None  # unreadable: the setup check says so; nothing is ended on a guess
    bindings = (ee_creds.load_roles().get("bindings") or {})
    here = set((steps or {}).get(binding) or {})
    step_item = ee_activity._item(None, None, None, "step:")  # how note_step's item is keyed
    with ee_activity._lock:
        entries = ee_activity._load_open()
        done = []
        for k, e in entries.items():
            parts = k.split("|")
            if len(parts) != 4 or parts[0] != PROCESS or not parts[1]:
                continue
            if bindings and parts[1] not in bindings:
                done.append(k)  # the binding was removed
            elif parts[1] == binding and parts[2].startswith(step_item) and steps is not None \
                    and parts[2][len(step_item):] not in here:
                done.append(k)  # the step was removed
        for k in done:
            e = entries.pop(k)
            ee_activity._append(ee_activity._line(
                PROCESS, "cleared", binding=e.get("binding") or k.split("|")[1], kind=e.get("kind"),
                number=e.get("number"), reason=e.get("reason"), text=f"ended: {e.get('text', '')}",
                since=e.get("since")))
        if done:
            ee_activity._save_open(entries)


def _provider(roles: dict[str, Any], binding: str) -> str:
    b = (roles.get("bindings") or {}).get(binding) or {}
    forge = (roles.get("forges") or {}).get(b.get("forge")) if isinstance(b, dict) else None
    return str((forge or {}).get("kind") or "gitlab")


def _crews_of(roles: dict[str, Any], binding: str) -> list[dict[str, Any]]:
    """The crew records of *binding*'s repository on this gateway."""
    from . import crew_store, store

    b = (roles.get("bindings") or {}).get(binding) or {}
    forge = (roles.get("forges") or {}).get(b.get("forge")) if isinstance(b, dict) else None
    owner, _, repo = str(b.get("project") or "").rpartition("/")
    if not isinstance(forge, dict) or not owner or not repo:
        return []
    root = store.provider_root(root=None, provider=str(forge.get("kind") or "gitlab"), host=str(forge.get("host") or ""))
    return list(crew_store.list_crews(owner, repo, root))

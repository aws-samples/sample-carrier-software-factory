"""A crew scope wider than the repository's ``factory.yml`` (#573).

With ``scope.mode: own`` the factory works only issues labelled ``scope.label``. #535 named a
crew whose scope can take an issue without that label and changed nothing. Here:

* :func:`narrow_triagers`: the triager is the product's crew, its person never chose its scope,
  and narrowing a scope only takes issues away. So each time the gateway keeps a repository's
  facts (``ee_needs_you.remember_repo_facts``) and finds own mode, every crew of the
  repository with the triager's role (``ee_triage``) whose scope can take an issue without the
  label gets the scope :func:`triager_scope` gives a new triager. One audit line, and a note the
  crew's row shows until a person dismisses it (:func:`notes`, :func:`dismiss`).
* :func:`proposal` and :func:`apply`: any other crew is changed only after a person's yes, the
  "Fix scope" of its row: the label is added to each of the scope's alternatives
  (``crew_scope.with_label``).

Widening a scope when a repository goes back to full mode is not done here.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from . import crew_scope, ee_creds, ee_steps

logger = logging.getLogger("kirocrew.app.issue-radar.scope-fix")

#: The label a person sets to ask for a new triage (``ee_use_factory.RETRIAGE_LABEL``).
RETRIAGE_LABEL = "factory::for_triage"
NOTES_NAME = "scope-notes.json"
_LOCK = threading.Lock()


def notes_path() -> Path:
    return ee_steps._data_dir() / NOTES_NAME


def triager_scope(tier_labels: list[str], own: str | None) -> list[str]:
    """The scope a triager gets: "no tier label yet, or a person asked for a new triage" (#147:
    AND binds tighter than the ``"||"`` row). With ``scope.mode: own`` (#535) the label *own*
    is in each OR block, so the triager works only issues the factory works."""
    nots = [f"!{x}" for x in tier_labels]
    if own:
        return [own, *nots, crew_scope.OR, own, RETRIAGE_LABEL]
    return [*nots, crew_scope.OR, RETRIAGE_LABEL]


def tier_labels(binding: str) -> list[str]:
    """The tier labels ``factory.yml`` names (auto, then design), as the last step run kept them."""
    from . import ee_needs_you

    tiers = (ee_needs_you._facts(binding) or {}).get("tiers") or {}
    return [str(x) for x in [*(tiers.get("auto") or []), *(tiers.get("design") or [])] if str(x).strip()]


def notes() -> dict[str, dict[str, Any]]:
    """Crew id -> ``{at, was, now, label}``: the gateway narrowed that crew's scope (#573)."""
    try:
        raw = json.loads(notes_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    got = raw.get("crews") if isinstance(raw, dict) else None
    if not isinstance(got, dict):
        return {}
    return {k: v for k, v in got.items() if isinstance(v, dict) and isinstance(v.get("at"), str)
            and isinstance(v.get("was"), list) and isinstance(v.get("now"), list)}


def note_text(note: dict[str, Any]) -> str:
    """The row's sentence for *note*."""
    day = str(note.get("at") or "")[:10]
    was = crew_scope.text(note.get("was") or []) or "every open issue"
    now = crew_scope.text(note.get("now") or [])
    return (f"Scope narrowed on {day}: this repository works only issues labelled `{note.get('label')}`. "
            f"Was: {was}. Now: {now}.")


def _write(crews: dict[str, dict[str, Any]]) -> None:
    ee_creds._write_private(notes_path(), json.dumps({"version": 1, "crews": crews}, indent=2,
                                                     sort_keys=True) + "\n")


def _keep_note(cid: str, note: dict[str, Any]) -> None:
    try:
        with _LOCK:
            current = notes()
            current[cid] = note
            _write(current)
    except Exception:  # noqa: BLE001 - the note is for the page; the scope is already narrowed
        logger.warning("issue-radar-ee: the scope note of %s was not written", cid, exc_info=True)


def dismiss(cid: str) -> bool:
    """Drop *cid*'s note; whether there was one."""
    with _LOCK:
        current = notes()
        if cid not in current:
            return False
        current.pop(cid)
        _write(current)
    return True


def _audit(op: str, outcome: str, resources: str) -> None:
    try:
        from kiro_crew.sel import sel

        sel().log_api_access(caller="app:issue-radar-ee", operation=f"issue_radar_ee.crew.{op}",
                             outcome=outcome, source="gateway", error="", resources=resources[:500])
    except Exception:  # noqa: BLE001 - audit never changes the answer
        logger.debug("issue-radar-ee: scope audit failed", exc_info=True)


def _repo_of(binding: str) -> tuple[Any, Path] | None:
    """The binding's repository key and crew store root, or ``None`` when it cannot be read."""
    from . import ee_setup_routes as setup, store

    roles = setup._load()
    b = (roles.get("bindings") or {}).get(binding)
    if not isinstance(b, dict):
        return None
    forge = (roles.get("forges") or {}).get(b.get("forge"))
    if not isinstance(forge, dict):
        return None
    key = setup._repo_key(forge, str(b.get("project") or ""))
    return key, store.provider_root(root=None, provider=key.provider, host=key.host)


def narrow_triagers(binding: str) -> list[str]:
    """Narrow the scope of every triager crew of *binding* that can take an issue outside the
    repository's ``factory.yml`` (``scope.mode: own``); the ids changed. Full mode, a scope
    already inside, a crew with another role or a retired one: nothing. Never raises."""
    from . import crew_routes, crew_store, ee_needs_you, ee_triage

    try:
        label = ee_needs_you.scope_label(binding)
        if not label:
            return []
        triage = {cid for cid, e in ee_triage.load().items() if e.get("binding") == binding}
        if not triage:
            return []
        found = _repo_of(binding)
        if found is None:
            return []
        key, root = found
        tiers = tier_labels(binding)
        if not tiers:
            return []  # no tier label read: the new triager's scope would take every factory issue
        changed = []
        for crew in crew_store.list_crews(key.owner, key.repo, root):
            cid = str(crew.get("id") or "")
            if cid not in triage or crew.get("retired_at"):
                continue
            was = [str(x) for x in crew.get("labels") or []]
            if not crew_routes.scope_outside_factory(was, label):
                continue
            target = narrowed_triager_scope(was, tiers, label)
            updated = crew_store.update_crew(key.owner, key.repo, cid, {"labels": target}, root)
            changed.append(cid)
            _audit("scope_narrowed", "ok", f"binding={binding} crew={cid} was={was} now={target}")
            _keep_note(cid, {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "was": was,
                             "now": list(target), "label": label})
            _refresh_prompt(key, root, updated)
        return changed
    except Exception:  # noqa: BLE001 - keeping the facts must not fail a step run
        logger.warning("issue-radar-ee: the triager scope of %s was not narrowed", binding, exc_info=True)
        return []


def is_stock_triager_scope(scope: list[str], tiers: list[str]) -> bool:
    """Whether *scope* is one the product gave a triager without own mode: "no tier label" (by
    name, or as ``!tier::*``), with or without "or ``factory::for_triage``"."""
    candidates = [triager_scope(tiers, None), [f"!{x}" for x in tiers], ["!tier::*"],
                  ["!tier::*", crew_scope.OR, RETRIAGE_LABEL]]
    return any(crew_scope.same(scope, c) for c in candidates if c)


def narrowed_triager_scope(was: list[str], tiers: list[str], label: str) -> list[str]:
    """The scope a wide triager gets in own mode (#573): the new triager's scope when *was* is
    one the product gave it; otherwise *was* with the label added to each alternative, so a
    restriction a person added stays and the triager only loses issues."""
    if is_stock_triager_scope(was, tiers):
        return crew_scope.to_stored(triager_scope(tiers, label))
    return crew_scope.to_stored(crew_scope.with_label(was, label))


def _refresh_prompt(key: Any, root: Path, crew: dict[str, Any]) -> None:
    """The armed loop of a live crew caches its prompt: recompose it, as an edit on the Crews
    page does, so the next idle turn already carries the new scope. Best effort."""
    try:
        from . import crew_runtime, ee_door_yes

        state = ee_door_yes._state()
        if state is None or ee_door_yes._loop is None or ee_door_yes._loop.is_closed():
            return  # no gateway loop here (a test, a command): the next wake composes it
        ee_door_yes._on_loop(lambda: crew_runtime.refresh_crew_loop_message(
            state, key.owner, key.repo, crew, root, key))
    except Exception:  # noqa: BLE001 - the scope is stored; the next wake composes the prompt
        logger.warning("issue-radar-ee: the prompt of %s was not refreshed", crew.get("id"), exc_info=True)


def proposal(labels: Any, label: str | None) -> dict[str, Any] | None:
    """``{was, now}`` for a crew scope *labels* that can take an issue without *label*, else
    ``None``: *now* is *labels* with *label* added to each alternative."""
    from . import crew_routes

    was = [str(x) for x in labels or []] if isinstance(labels, list) else []
    if not label or not crew_routes.scope_outside_factory(was, label):
        return None
    return {"was": was, "now": crew_scope.to_stored(crew_scope.with_label(was, label)), "label": label}

"""The factory's merger plan: what "Merges here" asks a yes to where the factory is (#708),
and the factory line's "Switch to the factory's merger" (formerly "Use the factory's merger").

A repository set up in the dashboard has the built-in merger step. Once the
factory is in the repository (its ``factory.yml`` and ``factory/factory-merger.py``
on the default branch), the factory installer's guide ("The merger", "The
triager") changes the binding with ``ee-config apply``. This route does the same
from the dashboard, for one binding:

* ``POST /bindings/{id}/factory-merger`` ``{}``: the plan, nothing is written.
* ``POST /bindings/{id}/factory-merger`` ``{"apply": true, "expected": <digest>}``:
  the change, only when the plan is still the one that was shown.

It writes nothing of its own. It builds a version 1 config that names this one
binding as ``GET /config/export`` writes it today, with three things changed,
and hands it to ``ee_config.plan_or_apply``, the code behind ``ee-config plan``
and ``ee-config apply``: the same validators, the same order of writes, the same
access check after it. The config names no credential and no forge, and no other
binding, so reconcile cannot touch them (it never deletes, and leaves alone
what a file does not name).

What changes, and where each value comes from:

* the merger step: the guide's ``command`` step, with the binding's own forge
  kind, host and project filled in. Nothing is read from the repository for it.
  It runs with this gateway's own interpreter (:func:`core_python`, the Kiro Crew
  core's Python, which has PyYAML), not with a ``python3`` the step's fixed
  ``PATH`` finds (#463).
  Where the last access check read the merger's GitHub App and it lacks rights
  the factory's merger uses (``ee_permissions``, the merger's ``factory``
  option), the plan names them and where a person grants them: the app cannot.
* a triager crew named ``Triage``: only when the binding has none, the binding or
  its forge names the triager's account, no crew of the repository has that
  name, and ``factory/triage-prompt.md`` was on the default branch at the last
  step run. Its scope is "no tier label yet, or a person asked for a new
  triage": per tier label of ``factory.yml``, ``!<label>`` or
  ``factory::for_triage``; with ``scope.mode: own`` each of the two blocks also needs
  ``scope.label`` (#535). It runs where the gateway's triager is on and the
  repository's own triage switch is on (#496, "Merging and triage").
* ``crew_writable_labels``: the tier labels of ``factory.yml`` and
  ``factory::for_triage`` added to the ones already there. Crews no longer read
  the tier labels from this copy (#138): ``crew_runtime_prompt.writable_labels``
  takes them from the repository facts on every turn.

The tier labels are the ones the app already keeps from ``factory.yml``
(``ee_needs_you`` repository facts, written by every step run from its verified
checkout). ``factory.yml`` also names accounts (``triager``, ``crew``,
``humans``); whether ``triager`` and ``crew`` are this binding's accounts is not
checked here, and the plan says so.

What the change moves, and the plan says before it is made: the built-in merger
counts the people named on the page; the factory's merger is handed no list and
reads ``factory.yml`` on the default branch. So ``summary.decides`` carries the
``humans`` of that file and the tiers it merges with no approval
(``ee_needs_you.decides``, the same verified checkout), the people the page
named until now, and the ``humans`` that are accounts of this app
(``own_accounts``: a crew would approve itself). They are part of the digest: a
``factory.yml`` that changed between the plan and the change is ``plan_changed``.
Without them kept (no step run since this was built) the plan is refused.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import sys
from functools import partial
from typing import Any

from aiohttp import web

from . import crew_scope, ee_config, ee_creds, ee_layout, ee_merger, ee_needs_you, ee_repo_state, ee_scope_fix, identity
from . import ee_setup_routes as setup
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

OP = "binding_factory_merger"
TRIAGE_CREW = "Triage"
TOKEN_ENV = "FACTORY_MERGER_TOKEN"
#: A person's request for a new triage (the factory's triage prompt, step 8): the triage crew
#: must see an issue that carries it, a tiered one included, and may take it off.
RETRIAGE_LABEL = "factory::for_triage"


def core_python() -> str:
    """The interpreter this gateway runs on, as an absolute path: the Python of its Kiro Crew
    core (on a factory gateway ``<home>-core/bin/python``). The core depends on PyYAML, which the
    factory's merger needs; a ``python3`` on the step's fixed ``PATH`` may be an older one without
    it (#463). The path is not resolved: a venv's ``bin/python`` stays the core's. Python
    leaves it empty only when it cannot tell; then the plan is refused rather than guessed."""
    if not sys.executable or not os.path.isabs(sys.executable):
        raise SetupError(409, "core_python_unknown", "this gateway cannot tell which Python it runs on, so it "
                                                     "cannot name the merger step's interpreter")
    return sys.executable


def merger_step(forge: dict[str, Any], project: str, merger_file: str = ee_needs_you.FACTORY_MERGER_FILE) -> dict[str, Any]:
    """The factory's merger as a ``command`` step, as the installer's guide writes it;
    *merger_file* in the repository's layout (#72), run by :func:`core_python`."""
    return {"kind": "command", "every_secs": 60, "secrets": {TOKEN_ENV: f"role:{identity.MERGER}"},
            "run": [core_python(), "-I", merger_file, "--once", "--forge", str(forge.get("kind")),
                    "--url", f"https://{forge.get('host')}", "--project", project, "--token-env", TOKEN_ENV]}


def desired(bid: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(config, summary)``: the config to reconcile for *bid* and what it changes
    in plain fields. Raises ``SetupError`` when the factory is not in the
    repository as this gateway last read it, or its merger already runs."""
    setup._check_id(bid, "binding id")
    roles = setup._load()
    binding = ee_repo_state._binding(roles, bid)
    factory = ee_repo_state.factory_state(ee_repo_state._steps(), bid)
    if factory["state"] != "installed":
        raise SetupError(409, "factory_not_installed", "the factory is not in this repository as this gateway last "
                                                       "read it, so there is no merger of its own to use")
    if factory["merger_step"] == "factory" and ee_layout.merger_arg(
            (((ee_repo_state._steps() or {}).get(bid) or {}).get("merger") or {}).get("run") or [],
            ee_needs_you.is_source(bid)) == ee_needs_you.merger_file(bid):
        # A step on the other layout's path (item 3 of the move to .kcfactory/, #72) is planned again.
        raise SetupError(409, "factory_merger_in_use", "this repository's merger step already runs the factory's merger")
    doc, _values, _left_out = ee_config.export_doc()
    entry = next((b for b in doc["bindings"] if b["id"] == bid), None)
    if entry is None:
        raise SetupError(409, "config_invalid", "this binding cannot be written as a config (it names no project)")
    # The tracker is left as it is: a file without the key changes nothing there.
    entry.pop("tracker", None)
    forge = roles["forges"].get(binding.get("forge")) or {}
    step = merger_step(forge, str(entry["project"]), ee_needs_you.merger_file(bid))
    entry["steps"] = {**(entry.get("steps") or {}), "merger": step}
    # From the change on, factory.yml decides who approves and what merges with no approval, not the
    # people named on the page. Shown before the change and part of the digest, so the person
    # agrees to these names and tiers and to no others.
    who = ee_needs_you.decides(bid)
    if who is None:
        raise SetupError(409, "factory_people_unread", "this gateway has not yet kept who approves and which tiers "
                                                       "merge with no approval from the repository's factory.yml; a "
                                                       "step of this repository reads it at its next run, then read "
                                                       "the plan again")
    host = str(forge.get("host") or "")
    known, past = ee_merger._ref_logins(host), ee_merger.past_logins()
    own = {*known.values(), *((past or {}).get(host) or [])}
    # The accounts this repository works through, the person's own aside: each must have a login on record.
    refs = {r for name, r in {**(forge.get("roles") or {}), **(binding.get("roles") or {})}.items()
            if name != identity.OPERATOR and isinstance(r, str)} | {
        r for r in (binding.get("crews") or {}).values() if isinstance(r, str)}
    page = [h for h in binding.get("humans") or [] if isinstance(h, str)]
    summary: dict[str, Any] = {"merger": {"was": factory["merger_step"], "run": step["run"]}, "triager": None,
                               "labels": [], "notes": ["accounts_not_compared"],
                               "decides": {**who, "page_humans": page,
                                           # "A crew approves itself": one of the app's own accounts among them.
                                           "own_accounts": [h for h in who["humans"] if h.casefold() in own]}}
    if past is None or not refs <= set(known):
        # Not every login is on record (no access check since an account was added): a miss is said.
        summary["notes"].append("own_accounts_unchecked")
    # The rights the factory's merger would lack, as the last access check read the merger's GitHub App.
    lacks = ee_repo_state.merger_rights(bid)
    if lacks:
        summary["merger_rights"] = lacks
    tiers = (ee_needs_you._facts(bid) or {}).get("tiers") or {}
    labels = [*(tiers.get("auto") or []), *(tiers.get("design") or [])]
    have = list((entry.get("settings") or {}).get("crew_writable_labels") or [])
    writable = [*labels, RETRIAGE_LABEL] if labels else []
    added = [x for x in writable if x not in have]  # compared as the crew store keeps them
    # Only the one setting is named: the others stay as they are.
    entry["settings"] = {"crew_writable_labels": [*have, *added]}
    summary["labels"] = added
    if not labels:
        summary["notes"].append("no_tier_labels")
    existing = [c for c in entry.get("crews") or [] if c.get("role") == identity.TRIAGER]
    if existing:
        summary["notes"].append("triager_exists")
        _narrow_existing(bid, existing, labels, summary)
    else:
        crew, note = new_triager(bid, binding, forge, entry, labels)
        if note:
            summary["notes"].append(note)
        if crew is not None:
            entry["crews"] = [*(entry.get("crews") or []), crew]
            # The page reads the scope as the crew store keeps it.
            summary["triager"] = {"name": crew["name"], "prompt_file": crew["prompt_file"], "scope": list(crew["scope"])}
            if ee_config.ee_gateway.triager_switched_off(bid):
                summary["notes"].append("triage_off_repo")  # #496: the repository's own switch
    config: dict[str, Any] = {"version": ee_config.SCHEMA_VERSION, "bindings": [entry]}
    if doc.get("workspace_root"):
        config["workspace_root"] = doc["workspace_root"]  # a new crew's workspace beside the others
    return config, summary


def new_triager(bid: str, binding: dict[str, Any], forge: dict[str, Any], entry: dict[str, Any],
                labels: list[str]) -> tuple[dict[str, Any] | None, str | None]:
    """``(crew, note)``: the ``Triage`` crew a repository with no triager crew gets, as the
    config names it, or ``None`` and why not (``no_triage_prompt``, ``no_triager_account``,
    ``triage_name_taken``; no note without tier labels, where a triager's scope would be every
    issue). *entry* is the binding as ``GET /config/export`` writes it; *labels* the tier labels
    of ``factory.yml``."""
    # Every crew of the repository, also one the export leaves out: a name that is taken is never reused.
    live = {str(c.get("name")) for c in ee_config._crews_of(ee_config.setup._repo_key(forge, str(entry["project"])))}
    triager = (binding.get("roles") or {}).get(identity.TRIAGER) or (forge.get("roles") or {}).get(identity.TRIAGER)
    if not labels:
        return None, None
    if ee_needs_you.triage_prompt(bid) is not True:
        return None, "no_triage_prompt"
    if not triager:
        return None, "no_triager_account"
    if TRIAGE_CREW in live:
        return None, "triage_name_taken"
    # "No tier label yet, or a person asked for a new triage" (#147: AND binds tighter
    # than the "||" row): no tier label is on, OR the request is.
    # #535: with `scope.mode: own` the triager works only issues labelled `own`, so the
    # label is in each OR block, or the gateway's check would name this crew's scope.
    scope = ee_scope_fix.triager_scope(labels, ee_needs_you.scope_label(bid))
    return {"name": TRIAGE_CREW, "role": identity.TRIAGER, "scope": scope,
            "prompt_file": ee_needs_you.factory_path(bid, ee_layout.TRIAGE_PROMPT_NAME)}, None


def place_triage_crew(bid: str) -> dict[str, Any]:
    """#708: what "Triages here" turned on does after the switch: where the factory and its triage
    prompt are on the default branch (as this gateway last read it, ``ee_needs_you``) and no crew of
    the repository has the triager's role, make the ``Triage`` crew, with the scope a new triager
    gets (:func:`new_triager`), through ``ee_config.plan_or_apply`` as "ee-config apply" would.
    Nothing else of the binding is changed. ``{made, note}``: the crew's name, or ``None`` and why
    not (``factory_not_installed``, ``triager_exists``, ``no_tier_labels``, a note of
    :func:`new_triager`, ``not_applied``)."""
    with ee_config._APPLY_LOCK:
        if not ee_merger.factory_in(ee_needs_you.factory_files(bid)):
            return {"made": None, "note": "factory_not_installed"}
        roles = setup._load()
        binding = ee_repo_state._binding(roles, bid)
        doc, _values, _left_out = ee_config.export_doc()
        entry = next((b for b in doc["bindings"] if b["id"] == bid), None)
        if entry is None:
            return {"made": None, "note": "config_invalid"}
        if any(c.get("role") == identity.TRIAGER for c in entry.get("crews") or []):
            return {"made": None, "note": "triager_exists"}
        tiers = (ee_needs_you._facts(bid) or {}).get("tiers") or {}
        labels = [*(tiers.get("auto") or []), *(tiers.get("design") or [])]
        if not labels:
            return {"made": None, "note": "no_tier_labels"}
        forge = roles["forges"].get(binding.get("forge")) or {}
        crew, note = new_triager(bid, binding, forge, entry, labels)
        if crew is None:
            return {"made": None, "note": note}
        # Only the crews are named: the tracker, the steps and the settings stay as they are
        # (reconcile leaves alone what a file does not name), and the switches are already on.
        for key in ("tracker", "settings", "steps", "merger_off", "triager_off"):
            entry.pop(key, None)
        entry["crews"] = [*(entry.get("crews") or []), crew]
        config: dict[str, Any] = {"version": ee_config.SCHEMA_VERSION, "bindings": [entry]}
        if doc.get("workspace_root"):
            config["workspace_root"] = doc["workspace_root"]
        result, _actions = ee_config.plan_or_apply({"config": config}, write=True)
    if not result.get("applied") or any(c.get("op") == "error" for c in result.get("changes") or []):
        logger.warning("issue-radar-ee: the Triage crew of %s was not made: %s", bid, ee_config.render_text(result))
        return {"made": None, "note": "not_applied"}
    logger.warning("issue-radar-ee: made the crew %s, the triager of %s (Triages here, #708)", TRIAGE_CREW, bid)
    return {"made": TRIAGE_CREW, "note": None}


def digest(config: dict[str, Any], summary: dict[str, Any]) -> str:
    """The plan as shown: what is written and what the page says it replaces."""
    return hashlib.sha256(json.dumps([config, summary], sort_keys=True).encode()).hexdigest()


def plan_or_apply(bid: str, body: dict[str, Any]) -> tuple[dict[str, Any], list[Any]]:
    """``(answer, post actions)``. The answer is ``ee-config``'s own, with only the
    lines that change something (``changes``), the same as text (``text``), what
    changes in plain fields (``summary``) and the plan's ``digest``."""
    setup._only(body, ("apply", "expected"))
    write = body.get("apply", False)
    if not isinstance(write, bool):
        raise SetupError(400, "bad_request", "apply must be true or false")
    # Read, compare and write under the one lock of ee-config: nothing changes in between.
    with ee_config._APPLY_LOCK:
        config, summary = desired(bid)
        mark = digest(config, summary)
        if write and body.get("expected") != mark:
            # The repository, its crews, its steps or its settings changed since the plan was shown.
            raise SetupError(409, "plan_changed", "what would change is no longer what was shown; read the plan again")
        result, actions = ee_config.plan_or_apply({"config": config}, write=write)
    changes = [c for c in result["changes"] if c["op"] not in ("noop", "unmanaged")]
    counts = {op: sum(c["op"] == op for c in changes) for op in ee_config.OPS}
    # A write the access check after it refused (a paused crew) is not called done.
    applied = bool(result["applied"]) and counts["error"] == 0
    shown = {**result, "changes": changes, "counts": counts, "applied": applied}
    return {**shown, "text": ee_config.render_text(shown), "summary": summary, "digest": mark}, actions


async def handle(request: web.Request) -> web.Response:
    denied = await setup._gate(request, OP)
    if denied is not None:
        return denied
    try:
        body = await setup._body(request)
        result, actions = await asyncio.to_thread(partial(plan_or_apply, request.match_info["id"], body))
    except ee_config.ConfigInvalid as exc:
        setup._audit(OP, "denied", error=exc.code)
        return web.json_response({"error": exc.code, "message": exc.message, "problems": exc.problems}, status=400)
    except SetupError as exc:
        setup._audit(OP, "denied" if exc.status < 500 else "error", error=exc.code)
        return setup._err(exc.status, exc.code, exc.message)
    except ee_creds.CredentialError as exc:
        setup._audit(OP, "denied", error=exc.code)
        return setup._err(400, exc.code, exc.message)
    await ee_config._post_actions(request, actions)
    if body.get("apply") is True:
        setup._audit(OP, "success" if result["applied"] else "error", **({} if result["applied"] else {"error": "not_all_applied"}))
    return web.json_response(result)


def register_routes(app: web.Application) -> None:
    """``routes._require_enabled`` runs it as ``operator``, like the config routes."""
    from . import routes

    app.router.add_route("POST", f"{setup.BASE}/bindings/{{id}}/factory-merger", routes._require_enabled(handle))


def _narrow_existing(bid: str, crews: list[dict[str, Any]], labels: list[str], summary: dict[str, Any]) -> None:
    """#573: a triager crew of the repository whose scope can take an issue that ``factory.yml``
    leaves out (``scope.mode: own``) gets, in the config this plan applies, the scope a new
    triager gets; the plan names it (``triager_scope_narrowed``, ``summary.triager_scope``)."""
    from . import crew_routes

    own = ee_needs_you.scope_label(bid)
    if not own or not labels:
        return
    for crew in crews:  # every triager crew of the repository, whatever its name
        raw = crew.get("scope")
        stored = ee_config._scope_in([raw] if isinstance(raw, str) else raw) if raw is not None else []
        if stored is None or not crew_routes.scope_outside_factory(stored, own):
            continue
        target = ee_scope_fix.narrowed_triager_scope(stored, labels, own)
        crew["scope"] = ee_config._scope_out(target)
        if "triager_scope_narrowed" not in summary["notes"]:
            summary["notes"].append("triager_scope_narrowed")
        summary.setdefault("triager_scopes", []).append(
            {"name": str(crew.get("name") or ""), "was": list(stored), "now": list(target)})
        summary.setdefault("triager_scope", summary["triager_scopes"][0])  # the first, as before

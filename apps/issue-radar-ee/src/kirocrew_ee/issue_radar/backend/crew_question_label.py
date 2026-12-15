"""A crew's question to a person is always visible (#585).

A crew that needs its issue's author records ``awaiting-reply`` with the question in
``why`` and keeps its claim (``templates/additional-prompt.md``, the crew brief). From
then on the gateway, not the crew, keeps the needs-human label in step with that item,
once per crew sweep (:func:`keep`, called by ``crew_runtime.sweep_repo``):

1. An item in ``awaiting-reply`` whose issue lacks the label: the gateway puts it on, as
   the crew's own account (``identity.crew_role``). ``crew: in progress`` stays.
2. The item leaves ``awaiting-reply`` (another phase, or no open item any more): the
   gateway takes off the label it put on. A label the gateway did not put on (a person's,
   or one the crew set itself) is never taken off, nor one that now marks a pass in the
   skip index (the crew passed the issue to a person after its question), nor one a
   person may have put back after answering (an answered mark is not the gateway's any
   more). The item of a crew that is not live (paused) is left as it is.
3. A person takes the label off while the item still waits: that is the answer. The crew
   is woken with ``human-answered by @<actor>`` and the answer is recorded for its ledger's
   ``recent_answers`` (``crew_store.record_human_answer``), as for a pass a person hands
   back. Only a removal under a login that is none of the app's own counts
   (``crew_runtime.find_human_answer``). The label is not put back for that question; a
   later record of ``awaiting-reply`` (a new question) puts it back. It is put back at once
   only when the timeline shows the removal under one of the app's own logins; a timeline
   that shows neither (a read that came back empty) changes nothing until the next sweep.
4. A write the code host refuses is kept as a problem, named with the issue, and tried
   again on the next sweep; the setup check shows it on the crews line
   (``ee_repo_state``, :func:`problems`). "Needs you" lists the issue anyway
   (``ee_needs_you._issue_rows``): it reads the item, not the label.

What the gateway did is kept in ``crew-question-labels.json`` beside
``crew-signals.json`` (``{number: mark}``), so it can tell its own label from anyone
else's. The intent to put a label on (``pending``) is saved before the code host is
asked, so a restart or a failed save between the two never turns the gateway's own
label into a foreign one: a pending mark whose label is there is the gateway's. ``docs/modules/needs-human.md``, "A crew's question (#585)".
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any

from kiro_crew.atomic_write import atomic_write, read_json_or

from . import crew_store, provider, store

logger = logging.getLogger("kirocrew.app.issue-radar-ee.question-label")

SCHEMA = 1
WAITING = "awaiting-reply"
#: Label-event reads one sweep may spend on removals (the human-answer budget's size).
MAX_EVENT_READS = 10
#: The most of a code host's refusal kept for the setup check.
MAX_ERROR = 200


def path(owner: str, repo: str, root: Path | None = None) -> Path:
    return store.repo_data_dir(owner, repo, root) / "crew-question-labels.json"


def _doc(owner: str, repo: str, root: Path | None) -> dict[str, Any]:
    p = path(owner, repo, root)
    if not p.is_file():
        return {}
    doc = read_json_or(p, None, logger=logger, what="question labels")
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or not isinstance(doc.get("items"), dict):
        return {}
    return doc


def read(owner: str, repo: str, root: Path | None = None) -> dict[str, Any]:
    return {k: v for k, v in (_doc(owner, repo, root).get("items") or {}).items() if isinstance(v, dict)}


def read_probes(owner: str, repo: str, root: Path | None = None) -> dict[str, float]:
    """``{number: when it was last read on its own}``, for the issues off the forge's first page."""
    probes = _doc(owner, repo, root).get("probes")
    return {k: float(v) for k, v in (probes or {}).items() if isinstance(v, (int, float))} if isinstance(probes, dict) else {}


def write(owner: str, repo: str, items: dict[str, Any], root: Path | None = None,
          probes: dict[str, float] | None = None) -> None:
    """Replace the marks; *probes* ``None`` keeps the ones on disk."""
    kept = read_probes(owner, repo, root) if probes is None else probes
    atomic_write(path(owner, repo, root), json.dumps({"schema": SCHEMA, "items": items, "probes": kept}, indent=2))


def problems(owner: str, repo: str, root: Path | None = None) -> list[dict[str, Any]]:
    """``[{number, error}]``: the label writes the code host refused, by issue number."""
    out = []
    for k, mark in sorted(read(owner, repo, root).items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        if mark.get("error") and k.isdigit():
            out.append({"number": int(k), "error": str(mark["error"])})
    return out


def _now() -> str:
    """Wall time in the fold's UTC spelling (``crew_store.normalize_forge_time``), so it compares
    with the forge's event times and the item's progress as text; its own binding for the tests."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _clock() -> float:
    """Wall time of an off-page read; its own binding so a test moves only it."""
    return time.time()


def _write_label(key: provider.RepoKey, crew_id: str, number: int, label: str, add: bool) -> str | None:
    """Put *label* on issue *number*, or take it off, as crew *crew_id*; the refusal, or ``None``."""
    from . import identity

    binding = identity.binding_for(key.host, f"{key.owner}/{key.repo}")
    try:
        with identity.acting_as(identity.crew_role(crew_id), binding):
            client = provider.client_for(key)
            if add:
                client.add_issue_labels(key.owner, key.repo, int(number), [label], **provider.call_kwargs(key))
            else:
                client.remove_issue_label(key.owner, key.repo, int(number), label, **provider.call_kwargs(key))
    except Exception as exc:  # noqa: BLE001 - the clients raise their own kinds
        return (str(exc).strip() or type(exc).__name__)[:MAX_ERROR]
    return None


def _waiting_items(key: provider.RepoKey, live: list[dict[str, Any]], scope: Path | None) -> dict[str, dict[str, Any]]:
    """``{number: {crew_id, at}}`` of the open items in ``awaiting-reply``; *at* is the item's
    newest progress, which moves when the crew records the phase again (a new question)."""
    out: dict[str, dict[str, Any]] = {}
    for crew in sorted(live, key=lambda c: str(c.get("id"))):
        cid = str(crew.get("id"))
        for item in crew_store.list_work_items(key.owner, key.repo, cid, scope, open_only=True):
            number = item.get("number")
            if item.get("phase") == WAITING and isinstance(number, int) and str(number) not in out:
                out[str(number)] = {"crew_id": cid, "at": crew_store.normalize_forge_time(
                    item.get("last_progress_at") or item.get("claimed_at"))}
    return out


async def keep(state: Any, key: provider.RepoKey, live: list[dict[str, Any]],
               scope: Path | None) -> dict[str, list[tuple[int, str]]]:
    """One pass of the module docstring's rules; ``{crew_id: [(number, actor)]}`` to wake.
    A forge read that fails changes nothing: the next sweep reads again."""
    from . import crew_runtime

    owner, repo = key.owner, key.repo
    settings = await asyncio.to_thread(partial(crew_store.read_settings, owner, repo, scope))
    label = str(settings.get("needs_human_label") or "").strip()
    waiting = await asyncio.to_thread(partial(_waiting_items, key, live, scope))
    marks = await asyncio.to_thread(partial(read, owner, repo, scope))
    before = json.dumps(marks, sort_keys=True)
    if not label or not (waiting or marks):
        return {}
    page = await asyncio.to_thread(partial(crew_runtime._read_updated_open_issues, key))
    if page is None:
        return {}
    passed = await asyncio.to_thread(partial(crew_store.read_skips, owner, repo, scope))
    live_ids = {str(c.get("id")) for c in live}
    by_number = {str(i.get("number")): i for i in page if isinstance(i, dict)}
    wanted = set(waiting) | set(marks)
    probes = {k: v for k, v in (await asyncio.to_thread(partial(read_probes, owner, repo, scope))).items()
              if k in wanted}
    before_probes = dict(probes)
    # The first page needs no read; off it, the least recently read go first, so a fixed budget
    # reaches every issue over the sweeps (the GPT review's block on round 8 of !613).
    order = sorted((k for k in wanted if k in by_number), key=int) + sorted(
        (k for k in wanted if k not in by_number), key=lambda k: (probes.get(k, 0.0), int(k)))
    wake: dict[str, list[tuple[int, str]]] = {}
    identity: str | None = None
    reads = 0
    for k in order:
        number = int(k)
        mark, item = marks.get(k), waiting.get(k)
        issue = by_number.get(k)
        if issue is None:
            if reads >= MAX_EVENT_READS:
                continue
            reads += 1
            probes[k] = _clock()
            issue = await asyncio.to_thread(partial(crew_runtime._read_one_issue, key, number))
            if issue is None:
                continue  # unread: as it was
            if issue.get("state") != "open":
                marks.pop(k, None)  # closed: nothing to keep in step
                continue
        has = label.casefold() in crew_runtime._label_names(issue)
        if item is None:
            if mark and str(mark.get("crew_id")) not in live_ids:
                continue  # a paused crew's item is not read here: as it was
            # Rule 2: the question is over. Only the gateway's own label comes off, and not one
            # that now marks a pass the crew made after its question.
            if mark and mark.get("own") and has and k not in passed:
                error = await asyncio.to_thread(partial(_write_label, key, str(mark["crew_id"]), number, label, False))
                if error:
                    marks[k] = {**mark, "error": error}
                    continue
            marks.pop(k, None)
            continue
        cid = str(item["crew_id"])
        if mark and mark.get("answered_at") and str(item["at"]) <= str(mark["answered_at"]):
            continue  # answered; the crew has not asked again yet
        if mark and not mark.get("answered_at") and not mark.get("error") and not mark.get("pending") and not has:
            # Rule 3: the label is off while the crew still waits. A person's removal is the answer.
            if identity is None:
                identity = await asyncio.to_thread(partial(crew_runtime._forge_identity, key))
            if not identity or reads >= MAX_EVENT_READS:
                continue
            reads += 1
            try:
                events = await asyncio.to_thread(partial(crew_runtime._list_label_events, key, number))
            except Exception:  # noqa: BLE001 - read again on the next sweep
                logger.debug("issue-radar: label events for #%s failed", number, exc_info=True)
                continue
            answer = crew_runtime.find_human_answer(events, label, str(mark.get("since") or ""), identity)
            if answer is not None:
                try:
                    await asyncio.to_thread(partial(crew_store.record_human_answer, owner, repo, cid, number,
                                                    answer["actor"], answer["at"], scope))
                except Exception:  # noqa: BLE001 - not recorded: no wake, tried again next sweep
                    logger.warning("issue-radar: recording the answer on #%s failed", number, exc_info=True)
                    continue
                # Answered: the label is the person's from now on (they may put it back).
                marks[k] = {**mark, "crew_id": cid, "own": False, "answered_at": _now(),
                            "actor": answer["actor"]}
                wake.setdefault(cid, []).append((number, answer["actor"]))
                continue
            own_removal = any(crew_runtime._is_own(actor, identity) for actor, _at in
                              crew_runtime._removals_after(events, label, str(mark.get("since") or "")))
            if not own_removal:
                continue  # no removal seen (a read that lagged or came back empty): read again next sweep
            # Off under one of the app's own logins: never an answer, so it is put back below.
        if has:
            if mark and mark.get("pending") and not mark.get("answered_at"):
                # The write landed but the mark after it was not saved (a restart): it is the gateway's.
                marks[k] = {"crew_id": cid, "own": True, "since": str(mark.get("since") or _now())}
                continue
            if not mark or mark.get("answered_at") or mark.get("error"):
                # Already there: a person's or the crew's own, so it is never the gateway's to remove.
                marks[k] = {"crew_id": cid, "own": bool(mark and mark.get("own") and not mark.get("answered_at")),
                            "since": _now()}
            continue
        # Rule 1, and a retry of a refused write. The intent is saved first (module docstring).
        intent = {"crew_id": cid, "own": True, "pending": True, "since": _now()}
        try:
            await asyncio.to_thread(partial(write, owner, repo, {**marks, k: intent}, scope, probes))
        except Exception:  # noqa: BLE001 - no intent saved: no write; the wakes so far still go out
            logger.warning("issue-radar: the intent for #%s could not be saved; tried again next sweep", number,
                           exc_info=True)
            continue
        marks[k] = intent
        before = ""  # the file now holds the intent: the outcome is always saved below
        error = await asyncio.to_thread(partial(_write_label, key, cid, number, label, True))
        marks[k] = {"crew_id": cid, "own": error is None, "since": _now(), **({"error": error} if error else {})}
        if error:
            logger.warning("issue-radar: the needs-human label could not be set on #%s: %s", number, error)
    if json.dumps(marks, sort_keys=True) != before or probes != before_probes:
        await asyncio.to_thread(partial(write, owner, repo, marks, scope, probes))
    return wake

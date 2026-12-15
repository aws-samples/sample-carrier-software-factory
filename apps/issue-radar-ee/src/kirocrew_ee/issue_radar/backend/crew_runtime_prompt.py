"""What a crew turn is told.

The brief and its presence check, the labels and vocabulary a crew may use, the
snapshot, the ``Never`` block, the nudge and the assembled turn prompt. Callers
reach every name here through :mod:`kirocrew_ee.issue_radar.backend.crew_runtime`.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any

from . import crew_model, crew_store, ee_tracker, ee_triage, provider

logger = logging.getLogger("kirocrew.app.issue-radar")


# ── the brief ───────────────────────────────────────────────────────────────

#: First line of ``crew_brief.md``. The injection rule keys on this string.
BRIEF_SENTINEL = "<!-- kirocrew-crew-brief v1 -->"

#: EE: a sentence only the brief from before "auto-merge is off by default" has. A
#: session that carries that brief is sent the current one again (:func:`brief_is_present`):
#: it told every crew to arm auto-merge, whatever its switch said.
_STALE_BRIEF_MARK = "re-arm auto-merge unconditionally"

_BRIEF_PATH = Path(__file__).with_name("crew_brief.md")
_brief_cache: str | None = None


#: The brief's ledger-tools section is between these markers; on a core without
#: app agent routes it is replaced by this file (the ``ee-crew`` command, T20).
_LEDGER_TOOLS_START = "<!-- ledger-tools"
_LEDGER_TOOLS_END = "<!-- /ledger-tools -->"
_EE_CREW_SECTION_PATH = Path(__file__).with_name("crew_brief_ee_crew.md")


def _with_ee_crew_tools(brief: str) -> str:
    start, end = brief.find(_LEDGER_TOOLS_START), brief.find(_LEDGER_TOOLS_END)
    if start < 0 or end < start:
        logger.warning("crew brief has no ledger-tools markers; crews keep the app_request text")
        return brief
    section = _EE_CREW_SECTION_PATH.read_text(encoding="utf-8").rstrip("\n")
    return brief[:start] + section + brief[end + len(_LEDGER_TOOLS_END):]


def brief_text() -> str:
    """The brief, read once per process.

    Its ledger-tools section matches the core: ``app_request`` where the core has
    app agent routes, the ``ee-crew`` command where it does not (``ee_crew_inbox``).

    A missing file is returned as an empty string rather than raising: a crew with
    no brief is a bad crew, but a crash in the always-on poll loop is worse.
    """
    global _brief_cache
    if _brief_cache is None:
        from . import core_compat

        try:
            text = _BRIEF_PATH.read_text(encoding="utf-8")
            if not core_compat.has_agent_routes():
                text = _with_ee_crew_tools(text)
            _brief_cache = text
        except OSError:  # pragma: no cover - defensive
            logger.warning("crew brief unreadable at %s", _BRIEF_PATH, exc_info=True)
            _brief_cache = ""
    return _brief_cache


def brief_is_present(slot: Any) -> bool:
    """Whether this session still carries the brief.

    TWO conditions, and the second one is the whole point: a message must contain
    the sentinel AND be at least as long as the brief itself. A compaction summary
    routinely quotes a marker it saw ("the session opened with
    ``<!-- kirocrew-crew-brief v1 -->`` and a work list…"), and a sentinel-only
    check would read that as a hit and leave the crew running for the rest of the
    day on a paraphrase of its own instructions. The carrying message is always
    brief + nudge, so it is strictly longer than the brief; nothing that merely
    mentions the sentinel can be.

    One rule, four situations: session start, post-compaction, gateway restart,
    and whatever truncates a window next. No heuristic and no schedule to keep in
    sync with the truncation mechanism.

    COST, measured on this install: context runs ~0.154 credits per 1k tokens on
    claude-opus-5 and the brief is ~4.2k tokens, i.e. ~0.6 credits to inject.
    Anything appended to ``slot.messages`` ACCUMULATES — it is re-sent as context
    on every later turn — so re-sending the brief on all ~80 turns of a crew's day
    costs ~2100 credits/day/crew (80 turns × the growing prefix), against a handful
    of injections for the presence check. That is the entire reason this is a
    presence check and not "every turn" or "every N turns".
    """
    brief = brief_text()
    if not brief:
        return True  # nothing to inject; never loop on a missing file
    messages = list(getattr(slot, "messages", None) or [])
    # #150: only a brief the MODEL still has counts. The transcript keeps every row
    # through a compaction and a restart, the model's context does not.
    floor = _context_floor(messages, str(getattr(slot, "key", "") or ""))
    for msg in messages:
        content = msg.get("content") if isinstance(msg, dict) else None
        if not carries_current_brief(content):
            continue
        if floor is not None and (_row_time(msg) or floor) < floor:
            continue
        return True
    return False


def carries_current_brief(content: Any) -> bool:
    """Whether *content* holds the brief this process would send: the sentinel, the
    current ledger-tools heading (T20: a session or a cached message with the OTHER
    variant gets the current one), no mark of the pre-auto-merge brief, and the
    brief's full length (a compaction summary only quotes the sentinel)."""
    brief = brief_text()
    if not brief or not isinstance(content, str) or BRIEF_SENTINEL not in content:
        return False
    heading = next((ln for ln in brief.splitlines() if ln.startswith("## Your ledger tools")), "")
    return heading in content and _STALE_BRIEF_MARK not in content and len(content) >= len(brief)


#: When this process started (#150). A gateway restart reloads a crew's transcript
#: but not the model's memory, so a brief from before it no longer counts. One
#: resend per crew per restart; a test sets it.
PROCESS_STARTED_AT = datetime.now(timezone.utc).isoformat()

#: Transcript rows the core appends when a session's context starts over: a
#: compaction notice (done, recycled, restarted) and a session reload. Not every
#: row with the compaction tag is one: ``stuck_turn`` and ``compact_after_turn``
#: borrow it, and a failed or waiting compaction (the core's notices start with
#: ❌, ⚠ or ⏸) left the context as it was. A failed one can repeat after every
#: cooldown, so counting it would resend 48 KB each time. If the core rewords a
#: notice, the cost is a resend per notice, never a lost brief.
_RESET_KINDS = frozenset({"compaction", "session_reload"})
_NOT_A_RESET = frozenset({"stuck_turn", "compact_after_turn"})
_NO_RESET_MARKS = ("❌", "⚠", "⏸")


def _row_time(msg: Mapping[str, Any]) -> datetime | None:
    raw = msg.get("ts") if isinstance(msg, Mapping) else None
    if not isinstance(raw, str) or not raw:
        return None
    try:
        at = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _context_floor(messages: Sequence[Any], slot_key: str = "") -> datetime | None:
    """The time the model's context starts from: the later of this process's start,
    the newest reset row and the time the watchdog last found the crew off the books.
    A row without a time is read as the old rule did (it counts), so a transcript
    from a core that stamps no ``ts`` never loops."""
    floor = _row_time({"ts": PROCESS_STARTED_AT})
    flagged = _row_time({"ts": _off_books.get(slot_key, "")}) if slot_key else None
    if flagged is not None and (floor is None or flagged > floor):
        floor = flagged
    for msg in messages:
        meta = msg.get("meta") if isinstance(msg, Mapping) else None
        if not isinstance(meta, Mapping) or meta.get("kind") not in _RESET_KINDS:
            continue
        if meta.get("notice") in _NOT_A_RESET:
            continue
        if str(msg.get("content") or "").lstrip().startswith(_NO_RESET_MARKS):
            continue
        at = _row_time(msg)
        if at is not None and (floor is None or at > floor):
            floor = at
    return floor


def loop_message_stale(slot: Any, message: str) -> bool:
    """Whether an armed loop's cached message disagrees with the session (#150).

    An idle-timer turn sends that cached text, composed at launch, at a wake or on a
    record edit. It must carry the brief exactly while the session has lost it: one
    without the brief leaves a crew that lost it running blind until the next wake,
    and one with the brief sends 48 KB on every idle turn after it arrived (the 100
    resends of 2026-11-15/16). A cached message with any other brief (the other
    ledger-tools variant after a core change, the pre-auto-merge one) is stale
    either way: it would send the wrong one on every idle turn."""
    text = message or ""
    if brief_is_present(slot):
        return BRIEF_SENTINEL in text
    return not carries_current_brief(text)


# ── working off the books (#150) ────────────────────────────────────────────

#: Finished working turns in a row without a Radar ledger line that flag a crew.
OFF_BOOKS_TURNS = 3

#: slot key -> the ``ts`` of the turn prompt that made the streak reach
#: :data:`OFF_BOOKS_TURNS`. Process memory: the watchdog rebuilds it every pass
#: from the transcript and the ledger. While set it is also a floor for the brief,
#: so the brief goes out once per streak and not on every turn after it.
_off_books: dict[str, str] = {}

#: Every crew turn prompt (nudge or wake) carries the nudge, which opens with this.
_TURN_MARK = "[crew turn] "


def unrecorded_working_turns(messages: Sequence[Any], since: str, running: bool) -> list[Mapping[str, Any]]:
    """The prompt rows of the crew's finished turns that called a tool, started after
    *since* (the crew's last ledger line; empty when it has none).

    A turn is a crew turn prompt row and the rows up to the next one; it worked if
    any of them is a tool row. The last turn counts only when the session is not
    running, so a turn still at work is never held against the crew."""
    floor = _row_time({"ts": since})
    turns: list[tuple[Mapping[str, Any], bool]] = []
    for msg in messages:
        if not isinstance(msg, Mapping):
            continue
        content = msg.get("content")
        if msg.get("role") == "user" and isinstance(content, str) and _TURN_MARK in content:
            turns.append((msg, False))
        elif msg.get("role") == "tool" and turns:
            turns[-1] = (turns[-1][0], True)
    if running and turns:
        turns.pop()
    out = []
    for prompt_row, worked in turns:
        at = _row_time(prompt_row)
        if worked and at is not None and (floor is None or at > floor):
            out.append(prompt_row)
    return out


def note_ledger_upkeep(slot_key: str, turns: Sequence[Mapping[str, Any]]) -> bool:
    """Set or clear the off-the-books flag from the unrecorded turns. Returns it."""
    if len(turns) >= OFF_BOOKS_TURNS:
        _off_books[slot_key] = str(turns[OFF_BOOKS_TURNS - 1].get("ts") or "")
        return True
    _off_books.pop(slot_key, None)
    return False


def off_the_books(slot_key: str) -> bool:
    """Whether the watchdog last found this crew working without Radar ledger lines."""
    return slot_key in _off_books


#: slot key -> when this process last accepted a ``PUT /crew/work`` from the crew,
#: a folded sweep included. Process memory: after a restart the crew's first write
#: sets it again.
_last_write: dict[str, str] = {}


def note_ledger_write(slot_key: str) -> None:
    _last_write[slot_key] = datetime.now(timezone.utc).isoformat()
    # The write is what clears the condition: the page must not keep saying it
    # until the next watchdog pass.
    _off_books.pop(slot_key, None)


def ledger_upkeep_since(slot_key: str, newest_line_ts: str) -> str:
    """The time unrecorded turns are counted from: the latest of the crew's newest
    ledger line, its last accepted write and this process's start. A restart forgets
    the writes, and an idle crew's folded sweeps leave the newest line at the start
    of its idle stretch, so turns from before the restart are never counted."""
    times = [t for t in (_row_time({"ts": newest_line_ts}), _row_time({"ts": _last_write.get(slot_key, "")}),
                         _row_time({"ts": PROCESS_STARTED_AT}))
             if t is not None]
    return max(times).isoformat() if times else ""


# ── the nudge ───────────────────────────────────────────────────────────────

#: The claim label, identical in every install. It is what one crew reads to know
#: another is already working an issue, so it is deliberately NOT configurable: an
#: install that renamed it would be invisible to every crew that did not, and both
#: would work the same issue.
CLAIM_LABEL = "crew: in progress"


#: Granted on a factory repository whatever ``crew_writable_labels`` holds (``ee_use_factory``).
RETRIAGE_LABEL = "factory::for_triage"


def _factory_tiers(binding: str | None) -> list[str] | None:
    """The tier labels the last step run read from the binding's ``factory.yml``
    (``ee_needs_you._facts``), ``auto`` and ``design`` both; None where no step run
    found a ``factory.yml`` (not a factory repository, or not read yet)."""
    if not binding:
        return None
    from . import ee_needs_you  # circular: ee_needs_you reads the crew store, which this module also serves

    tiers = (ee_needs_you._facts(binding) or {}).get("tiers")
    if not isinstance(tiers, dict):
        return None
    out: list[str] = []
    for label in [*(tiers.get("auto") or []), *(tiers.get("design") or [])]:
        if isinstance(label, str) and label.strip() and label not in out:
            out.append(label.strip())
    return out


def _factory_gates(binding: str | None) -> bool:
    """Whether the last step run found ``gate_paths`` in the binding's ``factory.yml``
    (``ee_needs_you.gates``); False without a binding or a run."""
    if not binding:
        return False
    from . import ee_needs_you  # circular, as in _factory_tiers

    return ee_needs_you.gates(binding)


def writable_labels(settings: dict[str, Any] | None = None, binding: str | None = None) -> tuple[str, ...]:
    """Every label a crew in this repository may write — resolved, not a constant.

    Two of them: the claim, and the one that says a human has to look at this. The
    second is the repo's ``needs_human_label`` setting, which is the whole reason
    this is a function. Both directions of getting it wrong are load-bearing, and a
    module constant can express neither: a crew told it may NOT write the label the
    settings name has no way to hand an issue to a human, and a crew told it MAY
    write a label the settings do not name puts a label of its own invention on a
    stranger's issue — the one prohibition in the nudge with a public blast radius.

    Falls back to the store's own default, and to the claim label alone if even
    that is absent, because naming an empty label reads as permission to write one.
    """
    raw = (settings or {}).get("needs_human_label")
    needs_human = raw.strip() if isinstance(raw, str) else ""
    if not needs_human:
        fallback = crew_store.DEFAULT_SETTINGS.get("needs_human_label")
        needs_human = fallback.strip() if isinstance(fallback, str) else ""
    base = (CLAIM_LABEL, needs_human) if needs_human else (CLAIM_LABEL,)
    # EE (U4): the repository operator may grant more (``crew_writable_labels``).
    extra = [str(x) for x in (settings or {}).get("crew_writable_labels") or [] if isinstance(x, str) and x]
    # EE (#138): on a factory repository the tier labels are the ones factory.yml names
    # NOW (the step run's facts), plus the retriage label, read on every call. The copy
    # the switch-on wrote into the setting is not used: a tier added later was never
    # writable, and one removed stayed writable. Hand-added labels that are no tier stay.
    tiers = _factory_tiers(binding)
    if tiers is not None:
        stale = {t.casefold() for t in tiers}
        extra = [x for x in extra if not x.casefold().startswith("tier::") and x.casefold() not in stale
                 and x != RETRIAGE_LABEL] + [*tiers, RETRIAGE_LABEL]
    out: list[str] = list(base)
    for label in extra:
        if label not in out:
            out.append(label)
    return tuple(out)


def _binding(key: provider.RepoKey | None) -> str | None:
    """The EE binding of *key*'s repository, None without one (or without a key)."""
    if key is None or not key.host:
        return None
    try:
        from . import identity

        return identity.binding_for(key.host, key.slug)
    except Exception:  # noqa: BLE001 - no binding: the setting alone decides, as before
        return None


def vocabulary(key: provider.RepoKey | None = None) -> Mapping[str, str]:
    """The provider's display vocabulary, defaulting to GitHub's.

    One place resolves it, so every prompt path either takes a key or falls back
    identically. ``None`` means GitHub for the same reason
    ``provider.normalize_provider`` defaults there: it is what an install that
    predates multi-provider support is, and what a hand-built snapshot in a test
    should read as.
    """
    return provider.terms(key or provider.RepoKey())


def may_arm_auto_merge(crew: Mapping[str, Any], key: provider.RepoKey | None) -> bool:
    """Whether this crew may arm its forge's own auto-merge. No key never arms.

    GitLab never does, whatever the crew's toggle: ``merge_when_pipeline_succeeds``
    is a flag on the merge call that waits for no human unless the project has
    approval rules, which is also why ``gitlab_client.enable_auto_merge`` refuses.
    A live crew set it from its shell and GitLab merged the MR on a green pipeline.
    """
    return key is not None and crew.get("auto_merge") is True and key.provider != provider.GITLAB


def _merge_rule(terms: Mapping[str, str], arm_auto_merge: bool, forge: str) -> str:
    """The merge clause of the ``Never`` block, in the forge's own nouns."""
    cr = terms["change_request_short"]
    if arm_auto_merge:
        return (
            f"never merge a {cr} yourself; arm {terms['provider_name']}'s own "
            "auto-merge once it is green and mergeable. "
        )
    # GitLab's flag is named because a crew told only "never merge" set it from its
    # shell, and on GitLab setting it IS the merge call.
    flag = " (`merge_when_pipeline_succeeds` is a merge)" if forge == provider.GITLAB else ""
    return f"never merge a {cr} yourself or arm auto-merge{flag}; leave it for a person to merge. "


def never_block(
    labels: Sequence[str] = (),
    terms: Mapping[str, str] | None = None,
    *,
    arm_auto_merge: bool = False,
    forge: str = "",
    gated: bool = False,
) -> str:
    """The brief's ``Never`` list, compressed, naming this repo's writable labels.

    Repeated on EVERY turn, unlike the brief. It is cheap (~80 words) and it buys
    back authority the brief does not have: an injected brief arrives as a USER
    message, not a system prompt, so it is the weakest kind of instruction in the
    window and the furthest from the turn's actual work. Prohibitions kept adjacent
    to the instruction are the version that holds.

    The label clause names the resolved set rather than the ``crew:`` prefix,
    because a prefix rule cannot express this permission: ``needs_human_label`` is
    free text and need not carry the prefix at all, while any other
    ``crew:``-prefixed label — one left behind on an issue, or one a differently
    configured install writes — does carry it and is still not this crew's to write.

    The CI clause names NO PATH. ``.github/`` is wrong on GitLab and names a
    directory that does not exist on an Azure DevOps repo — and
    a per-provider path would be no better, because the prohibition is not about a
    location: a GitHub repo can be gated by a CircleCI or Jenkins config outside
    ``.github/``, and an Azure pipeline definition can live anywhere under any
    filename. The crew is reading the repository and can see where its gates run
    from; what it needs told is that those files are off limits. That is also why
    the location is deliberately NOT a ``provider.terms`` key: terms is display
    vocabulary, and a path is neither display nor reliably per-provider.

    The merge verb takes the provider's own noun (``PR`` / ``MR``), because this is
    the prohibition a crew is most likely to reason around, and one phrased in a
    vocabulary its forge does not use reads as being about something else. The
    same clause carries the auto-merge rule, from :func:`may_arm_auto_merge`;
    ``arm_auto_merge`` defaults to False so a caller that forgets it tells the
    crew to leave the merge to a person.

    EE: arming the code host's auto-merge is a merge by the crew (the code host
    merges as soon as it may, at once where it asks for no approval). The nudge's
    "Auto-merge: ON/OFF" line, right above this list, says the same from the same
    value (#455, D1: never on GitLab, upstream's rule).

    EE (#572): ``gated`` is true where the default branch's ``factory.yml`` names
    ``gate_paths`` (:func:`ee_needs_you.gates`). Its merger leaves a change request
    that touches one for a person's approval on every tier, so the ban that guards a
    repository with nothing else in front of its gates only stops work the issue
    asked for. There the crew may change a gate file the issue asks it to change, and
    still never one to make its own change request pass. "Asks" is a person in
    ``factory.yml``'s ``humans``: the issue when they wrote it, a comment of theirs on it, or
    the owner in the crew's own chat (review of !600). An issue or a comment by anyone else
    asks for nothing: a branch pipeline runs the changed CI before any approval. Only a change
    request into the default branch: with ``designs.step_checks`` a design's step into its feature
    branch merges with no person (review of !600, gpt round 5). Its words are counted like
    the rest of the list (under 140): a person's approval is the brief's to explain.
    """
    allowed = ", ".join(f"`{lab}`" for lab in (labels or writable_labels()))
    vocab = terms or vocabulary()
    cr = vocab["change_request_short"]
    gates = (
        "Never: modify CI or gate configuration — the workflow or pipeline "
        "definitions this repo's gates run from, wherever they live, plus any rule "
        "file those gates read. They judge you. "
    ) if not gated else (
        # Review of !600: only a person in `humans` asks (the owner: on the issue or in the
        # chat; gpt round 3: an issue an outsider wrote asks for nothing, its CI would run before
        # any approval). The brief says the rest.
        # gpt round 4: only a file gate_paths matches; another CI file keeps the ban, since the
        # merger holds only a matching path for a person.
        # gpt round 5: only into the default branch; a design step into a feature branch can
        # merge with no person under designs.step_checks.
        "Never: edit CI/gate files unless they match `gate_paths`, someone in `humans` asks, "
        f"and your {cr} targets the default branch; name them and why first in its description"
        # Review of !600 (F1): native auto-merge would merge it with no person's approval.
        + (", and never auto-merge it. " if arm_auto_merge else ". ")
        + f"Never change a gate just so your {cr} passes. "
    )
    return (
        gates
        + f"Never write any label other than {allowed}. "
        "Never push to main or whichever branch this repo defaults to, and "
        + _merge_rule(vocab, arm_auto_merge, forge)
        + "Never edit another crew's "
        "claim comment, except appending a takeover to proved-dead claims. Never hold "
        "uncommitted changes in two worktrees. Never end a "
        "turn without writing the ledger. Never put an absolute path, a host name or "
        "anything else about this machine into a progress line — progress lines go "
        "public. Never report a gate as passing when you have not seen its exit code."
    )


def _item_view(it: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "number": it.get("number"),
        "phase": it.get("phase") or "",
        "next": (it.get("next") or "").strip(),
        "pr_number": it.get("pr_number"),
    }


def ledger_view(owner: str, repo: str, crew: dict[str, Any], root: Path | None = None) -> tuple[Any, ...]:
    """EE (#172): the part of the nudge that comes from the crew's own ledger: its
    open items as the nudge lists them, and its open count. Store reads only, no
    forge read, so the watchdog can compare it on every pass and recompose the
    stored loop message (which, for a triage crew, reads the forge) only when it
    moved. BLOCKING, like :func:`build_snapshot`."""
    crew_id = str(crew.get("id") or "")
    items = crew_store.list_work_items(owner, repo, crew_id, root, open_only=True)
    return (
        crew_store.open_slot_count(owner, repo, crew_id, root),
        tuple(tuple(sorted(_item_view(it).items())) for it in items),
    )


def build_snapshot(
    owner: str,
    repo: str,
    crew: dict[str, Any],
    root: Path | None = None,
    key: provider.RepoKey | None = None,
) -> dict[str, Any]:
    """The volatile facts a crew must never guess — read from the store, no API calls.

    ``key`` carries the repo's PROVIDER into the rendered prompt. It is optional and
    defaults to GitHub, which keeps every existing caller and the legacy layout
    exactly as they were; ``sweep_repo`` — the only production path that composes a
    prompt — always has a real key and passes it.
    """
    crew_id = str(crew.get("id") or "")
    items = crew_store.list_work_items(owner, repo, crew_id, root, open_only=True)
    # The writable set belongs with everything else volatile rather than in a
    # constant: an operator can rename ``needs_human_label`` between two turns of
    # the same session, and the nudge is the only place the crew is told which
    # labels it may write.
    settings = crew_store.read_settings(owner, repo, root)
    return {
        "name": crew.get("name") or crew_id,
        "id": crew_id,
        "owner": owner,
        "repo": repo,
        # Part of the crew's identity, exactly like owner/repo, and the one field
        # that decides what the rest of the prompt CALLS things. Carried as the
        # provider name rather than a pre-rendered vocabulary so the snapshot stays
        # a set of facts and ``compose_nudge`` stays the only renderer.
        "provider": (key or provider.RepoKey()).provider,
        # Resolved here, not in the renderer: the editor can flip the crew's toggle
        # between two turns, and the forge half must come from the real key (no
        # key never arms).
        "arm_auto_merge": may_arm_auto_merge(crew, key),
        # EE (#572): the default branch's factory.yml names gate_paths, so the merger holds
        # a change to one for a person and the Never line allows the change an issue asks for.
        "factory_gates": _factory_gates(_binding(key)),
        "labels": list(crew.get("labels") or []),
        "writable_labels": list(writable_labels(settings, _binding(key))),
        "open_count": crew_store.open_slot_count(owner, repo, crew_id, root),
        "max_open": int(crew.get("max_open") or 0),
        # EE: the crew's own switch, as stored. What the nudge says is ``arm_auto_merge``
        # above (the switch, and never on GitLab); the brief's two "arm auto-merge" steps
        # apply only when the nudge says it is on.
        "auto_merge": crew.get("auto_merge") is True,
        "triage_model": crew_model.triage_model(crew) if crew_model.triage_in_effect(crew) else "",
        # The operator's Additional prompt. Volatile like the rest: the editor can
        # change it between two turns of one session, so it rides every turn.
        # EE (T17): a triage crew's comes from its file on the default branch.
        # EE (T15): where a bound crew's checkouts go, and how a Redmine-tracked
        # crew reaches its issues.
        "extra_prompt": ee_tracker.with_note(
            ee_triage.extra_prompt(owner, repo, crew, root), key.host if key else "", owner, repo, crew_id),
        "items": [_item_view(it) for it in items],
        # EE (#393): why the crew may take no new issue now, or None.
        "draining": _drain_reason(crew),
    }


def _drain_reason(crew: dict[str, Any]) -> str | None:
    from . import ee_gateway

    return ee_gateway.drain_reason(crew)


def _scope_text(labels: list[Any]) -> str:
    """EE (#47, #147): the scope as the crew reads it (``crew_scope.text``)."""
    from . import crew_scope

    return crew_scope.text([str(x) for x in labels])


def ledger_tool_line() -> str:
    """#150: the nudge names the Radar ledger tool on every turn.

    The brief is the only other text that names it, and a crew that lost the brief
    took Kiro Crew's own ``session_ledger_record`` for its ledger. The tool is the
    one the brief variant names (``core_compat.has_agent_routes``)."""
    from . import core_compat

    tool = ('`app_request` (app `issue-radar-ee`, `method: "PUT"`, `path: "/crew/work"`)'
            if core_compat.has_agent_routes() else "`ee-crew record` (a JSON object on stdin)")
    return (f"Record every step with {tool}, as the brief says. "
            "`session_ledger_record` is not your ledger: Radar does not read it.")


#: #657: the two issue-side rules of the brief, on every turn, so a crew that lost the
#: brief still answers an answer and keeps its claim comment on the phase.
ISSUE_SIDE_LINE = (
    "After a wake with an answer, first post one short comment on the issue: what you "
    "understood and what you do next (or what is still open, staying in `awaiting-reply`). "
    "Every time you record a new phase, edit your claim comment in the same turn: the phase, "
    "`updated`, the marker line and one progress line."
)


def compose_nudge(snapshot: dict[str, Any]) -> str:
    """The per-turn message: a volatile snapshot (~120 words) then the Never block.

    Everything in the first part can change between two turns of the same session —
    the crew may have been renamed, re-scoped, re-limited, or had an item picked up
    by a human — which is why it is re-sent every turn instead of living in the
    brief. The brief says "your name, your repository, your label scope and your
    limits arrive in the nudge"; this is that promise.

    Every noun and every sigil comes from ``provider.terms`` via the snapshot's
    ``provider`` field. The rendering an unwired version produced — ``(PR #12)`` on
    a GitLab project, "every open issue" on a board that only has work items — is
    not cosmetic: a crew told to work "issues" on Azure DevOps will look for a
    primitive that does not exist, and ``#12`` addresses a DIFFERENT item than
    ``!12`` on both GitLab and Azure, so a crew quoting the nudge back into a
    comment points at an unrelated item.
    """
    forge = provider.RepoKey(provider=str(snapshot.get("provider") or ""))
    vocab = vocabulary(forge)
    # An empty label list means EVERY open tracked item, not none. The editor
    # defaults a new crew to no labels and does not require any, so the opposite
    # reading would tell every default-configured crew to pick up nothing, and such
    # a crew would idle for its whole life without an error
    # anywhere. No backend code filters on this list; it is advisory text the crew
    # self-applies from the brief, so the wording here IS the contract, and the
    # brief's filter step is conditioned to match.
    scope = _scope_text(snapshot.get("labels") or []) or (
        f"(no label filter — every open {vocab['tracked_item']})"
    )
    allowed = [str(lab) for lab in (snapshot.get("writable_labels") or ()) if str(lab).strip()]
    if not allowed:
        # A snapshot assembled without a resolved set still has to be told something
        # true, and the store's defaults are what a repo with no settings file
        # resolves to anyway. Naming nothing here would leave the one prohibition
        # with a public blast radius unstated.
        allowed = list(writable_labels())
    lines = [
        f"[crew turn] {snapshot.get('name')} · {snapshot.get('owner')}/"
        f"{snapshot.get('repo')} · id {snapshot.get('id')}",
        f"Label scope: {scope}.",
        "Writable labels: " + ", ".join(f"`{lab}`" for lab in allowed) + " — no others, ever.",
        f"Open {snapshot.get('open_count')}/{snapshot.get('max_open')}",
    ]
    cr = vocab["change_request_short"]
    # #455 (D1): the line says what the Never list says, from the same value: upstream's
    # rule, so a crew on GitLab is never told to arm auto-merge, whatever its switch.
    if snapshot.get("arm_auto_merge") is True:
        lines.append(f"Auto-merge: ON for this crew. Arm the code host's auto-merge on your own {cr} once its "
                     f"checks are green; the code host merges it as soon as it may. Never on a {cr} from a "
                     "design's feature branch into the default branch, whoever opened it: a named person approves "
                     "that one."
                     # Review of !600 (F1): the merger holds a gate path for a person; native
                     # auto-merge would not.
                     + (f" Never on a {cr} that touches a gate path either: a person approves that one."
                        if snapshot.get("factory_gates") is True else ""))
    else:
        lines.append(f"Auto-merge: OFF for this crew. Do not merge a {cr} and do not arm auto-merge on one, "
                     "whatever its state: the merger or a person merges it, not you.")
    items = snapshot.get("items") or []
    if items:
        # "Work item" here is the LEDGER's own word for a crew's tracked slot (see
        # ``crew_store``), not Azure's noun for a board item, so this header stays
        # provider-independent. What varies is what each line POINTS AT.
        lines.append("Open work items:")
        for it in items:
            # The change request takes the provider's noun AND its sigil; the
            # tracked item keeps ``#``, which is correct on all three providers
            # (see ``provider._TERMS`` — only the change-request sequence diverges).
            pr = (
                f" ({vocab['change_request_short']} "
                f"{vocab['change_request_sigil']}{it['pr_number']})"
                if it.get("pr_number")
                else ""
            )
            nxt = it.get("next") or "no next step recorded — decide one and record it"
            lines.append(f"- #{it.get('number')} {it.get('phase')}{pr} — next: {nxt}")
    elif snapshot.get("draining"):
        lines.append("Open work items: none. Draining: take no new issue.")
    else:
        lines.append("Open work items: none. Pick up new work if you are under your limit.")
    if snapshot.get("draining"):
        # EE (#393): the write route refuses a new claim too (409 draining).
        lines.append(f"Draining: {snapshot['draining']}. Take no new issue; finish the ones you hold, "
                     "through replies, CI, review and the merge.")
    triage = str(snapshot.get("triage_model") or "")
    if triage:
        # Carried only while the crew really switches (``triage_in_effect``): a
        # held, withheld or same-as-work triage model leaves every turn on the
        # session's model, and a turn told to stop short there would leave the
        # work for the idle timer. While it is in effect the rule is true on every
        # turn whichever model this one is on: the open items above tell the crew
        # which kind of turn it is.
        acting = ", ".join(sorted(crew_model.ACTING_PHASES))
        lines.append(
            f"Triage model `{triage}`: a turn with no item in an acting phase "
            f"({acting}) runs on it. On such a turn only decide what needs action; "
            "if something does, record that item's move into an acting phase and "
            "end the turn. The next turn runs on your work model."
        )
    lines.append(
        "Read the ledger first, reconcile every open item against the six unblock "
        "signals, then work ONE item until it waits on CI, a review or a person, or "
        "until it is done. Write the ledger at each step and before the turn ends."
        + (" A triage turn still ends as the triage line above says." if triage else "")
    )
    lines.append(ledger_tool_line())
    lines.append(ISSUE_SIDE_LINE)
    # Only an explicit True arms: a snapshot built before the field existed, or a
    # hand-built one, leaves the merge to a person.
    arm = snapshot.get("arm_auto_merge") is True
    return (
        "\n".join(lines)
        + "\n\n"
        + never_block(allowed, vocab, arm_auto_merge=arm, forge=forge.provider,
                      gated=snapshot.get("factory_gates") is True)
    )


def compose_turn_prompt(
    slot: Any,
    owner: str,
    repo: str,
    crew: dict[str, Any],
    root: Path | None = None,
    key: provider.RepoKey | None = None,
) -> str:
    """The full prompt for the next turn: the brief when it is missing, then the nudge.

    Injection rides on the prompt rather than being appended to ``slot.messages``
    on its own, because an appended message is transcript only — the agent process
    holds its own context and sees a prompt. One consequence worth knowing: the
    message that carries the brief IS the nudge message, which is what makes the
    length guard in :func:`brief_is_present` sound.

    BLOCKING — :func:`build_snapshot` globs the crew's item dir and parses every
    open item. Async callers use :func:`compose_turn_prompt_async`.
    """
    return _assemble_turn_prompt(slot, build_snapshot(owner, repo, crew, root, key))


async def compose_turn_prompt_async(
    slot: Any,
    owner: str,
    repo: str,
    crew: dict[str, Any],
    root: Path | None = None,
    key: provider.RepoKey | None = None,
) -> str:
    """:func:`compose_turn_prompt` with the store reads off the event loop.

    Every launch and every wake composes a prompt, and the work behind it grows
    with the crew: one directory glob plus a JSON parse per open work item. A crew
    that has been running for a while would stall the gateway — and with it the
    always-on poll loop this app lives in, the one thing that must never block,
    since the sweep is what wakes a crew when CI turns red.

    Only the snapshot moves. The presence check stays on the loop because it walks
    ``slot.messages``, which a running turn appends to; that is the same split
    ``rehydrate_slot_from_history_async`` documents for slot state.
    """
    snapshot = await asyncio.to_thread(partial(build_snapshot, owner, repo, crew, root, key))
    return _assemble_turn_prompt(slot, snapshot)


def _assemble_turn_prompt(slot: Any, snapshot: dict[str, Any]) -> str:
    """Brief (only when it is gone), then the operator's extra prompt, then the nudge.

    The extra prompt goes on EVERY turn, after the brief and never in place of it
    (``crew_ledger_spec.md``). Unlike the brief it is not presence-checked: an
    operator edit must reach the next turn, not wait for a compaction. It sits
    before the nudge so the ``Never`` block stays last, where it holds best.
    Empty or whitespace-only text adds nothing.
    """
    parts = [] if brief_is_present(slot) else [brief_text()]
    extra = str(snapshot.get("extra_prompt") or "").strip()
    if extra:
        parts.append("Additional instructions from this crew's operator:\n" + extra)
    parts.append(compose_nudge(snapshot))
    return "\n\n---\n\n".join(parts)

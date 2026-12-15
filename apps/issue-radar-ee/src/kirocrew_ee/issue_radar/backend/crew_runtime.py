"""Crew runtime — the session a crew lives in, the brief it carries, the nudge that
drives every turn, and the zero-LLM change detector that wakes it.

Four things live here, in this module and the ``crew_runtime_*`` owners it serves
from:

1. **Session launch/attach** (:func:`ensure_crew_session`, :func:`launch_crew`).
   A crew is an app-owned dashboard slot keyed ``crew-<id>``, which is the only
   worker shape without a wall-clock ceiling shorter than one issue's lifecycle.
   ``auto_research``'s campaign worker is the working precedent for the session
   shape, including the parts that look redundant: the explicit title with
   ``_titled = True`` (the loop's messages never trigger the auto-titler), and
   re-deriving the crew's auto-approve grant from the watchdog every cycle because
   the grant is in-memory only and a gateway restart drops it. The grant itself
   follows the TASK RUNNER instead: a scoped, expiring, SEL-audited grant held
   through the App Kit's worker auto-approve seam (:func:`autoapprove_scope`), never
   the unbounded ``slot._trust`` flag a human clicks.

2. **Brief injection by presence check** (:func:`brief_is_present`). Not a
   schedule, not a turn counter — one rule that covers session start,
   post-compaction, gateway restart and any truncation mechanism nobody has
   written yet.

3. **Nudge composition** (:func:`compose_nudge`). A volatile snapshot the crew
   must not guess at, plus the brief's ``Never`` list compressed to ~80 words.

4. **The sweep** (:func:`sweep_repo`), driven from ``watch.py``'s poll loop — the
   only always-on loop in this app. Zero LLM, zero credits: it compares the six
   unblock signals against a stored fingerprint and wakes the owning crew when one
   moves.

Nothing here writes to the forge, and nothing here writes a work item: a change
detector that touched ``last_progress_at`` would renew the very claim TTL the
protocol measures from it. The one ledger write it makes is a human ANSWER to a
needs-human pass (:func:`detect_human_answers`), which patches no work item. Its own
state lives in ``crew-signals.json``, ``crew-answer-checks.json`` and
``crew-wake-checks.json`` (new work and mentions, :func:`detect_new_work`), beside
the crews dir rather than inside it — ``crew_store.list_crews`` globs ``*.json``
there, so a state file dropped in that directory would read back as a phantom crew.
"""

from __future__ import annotations

import asyncio
import importlib as _importlib
import json
import logging
import sys as _sys
import time
from collections.abc import Collection, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kiro_crew import _facade_mirror

# Bound here as well as in its owner: a test patches it through this module with
# create=True, which only a name the module binds itself survives.
from kiro_crew.apps.manager import is_app_enabled  # noqa: F401
from kiro_crew.atomic_write import atomic_write, read_json_or

from . import crew_answer_store as _answer_store
from . import crew_resume
from . import crew_stall as _stall
from . import crew_store
from . import crew_wake_inflight as _inflight
from . import github_client, gitlab_queries, provider, store
from .crew_mention_scan import (  # noqa: F401 -- re-exported for callers and tests
    MAX_MENTION_THREADS_PER_SWEEP,
    MAX_TIED_COMMENT_PAGES,
    REPO_COMMENTS_PAGE,
    _recent_comments,
    _second_before,
    _thread_key,
)
from .crew_runtime_session import is_live
from .crew_runtime_supervision import wake_crew, watchdog_cycle
from .mention_match import mentions

# This module is the facade of Issue Radar's crew runtime and keeps the sweep itself (the unblock
# signals and :func:`sweep_repo`), and every name is reached through it as
# ``kirocrew_ee.issue_radar.backend.crew_runtime.<name>``: a read is served by the
# owner that binds the name, and a write -- ``monkeypatch.setattr``, ``mock.patch`` -- reaches
# every owner holding it (:mod:`kiro_crew._facade_mirror`). Owners never import this module. New
# work goes to the owner of its responsibility:
#   ``crew_runtime_prompt`` -- the brief, the nudge and the turn prompt
#   ``crew_runtime_session`` -- the crew's slot, minting its grant, launch and turn dispatch
#   ``crew_runtime_supervision`` -- trust reconciliation, wake, watchdog, hooks, revocation


logger = logging.getLogger("kirocrew.app.issue-radar")


# ── unblock signals ─────────────────────────────────────────────────────────
#
# The seven signals from the brief's table, and the field each one is read from:
#
#   requester replied      issue comment count            (issue detail)
#   CI state changed       check rollup + bucket counts   (batched enrichment)
#   approved / changes req review verdict                 (PR timeline, gated)
#   merge conflict         mergeable / merge state        (batched enrichment)
#   PR merged              merged flag                    (PR detail)
#   post-merge comment     PR comment count while merged  (PR detail)
#   comment on an open MR  MR note count while open       (MR detail + MR timeline, GitLab, #446)
#   dependency unblocked   still-open blocker count       (deps cache)
#
# Missing one means an item silently stalls forever, which is why they are named
# individually here rather than collapsed into "something changed".

SIG_REPLY = "requester-replied"
SIG_CI = "ci-changed"
SIG_REVIEW = "review-verdict"
SIG_CONFLICT = "merge-conflict"
SIG_MERGED = "pr-merged"
SIG_POST_MERGE = "post-merge-comment"
# #446: a comment on an OPEN merge request by someone other than the app's own accounts (a
# reviewer, a person), on GitLab only. The AI reviews there write their verdict as a comment.
SIG_PR_COMMENT = "pr-comment"
# Fires ONCE when a work item's blocker set — the deps-cache edges pointing at
# this item — transitions from "some blocker still open" to "all blockers
# closed/merged". Read from the deps cache the sweep already loads for the repo,
# so it adds NO forge call and NO second polling loop: the item is only re-read
# on its normal phase cadence, and the blocker count rides along in its
# fingerprint.
SIG_DEP_UNBLOCKED = "dependency-unblocked"

UNBLOCK_SIGNALS = (
    SIG_REPLY,
    SIG_CI,
    SIG_REVIEW,
    SIG_CONFLICT,
    SIG_MERGED,
    SIG_POST_MERGE,
    SIG_PR_COMMENT,
    SIG_DEP_UNBLOCKED,
)

SIGNALS_SCHEMA = 1

#: How often an item in each phase is re-read. The forge is the mover for some
#: phases and the crew is the mover for others, and paying a CI-grade cadence for
#: a phase waiting on a human is pure rate limit. ``selected`` is pre-claim and
#: purely local — there is nothing public to watch yet.
RECHECK_SEC = {
    "awaiting-ci": 60,
    "addressing-review": 60,
    "awaiting-merge": 120,
    "claimed": 300,
    "investigating": 300,
    "implementing": 300,
    "awaiting-reply": 300,
}
_DEFAULT_RECHECK_SEC = 300

#: Phases where a fresh review verdict is worth one extra (paginated) timeline
#: read. Every other signal is already summarized on the issue/PR object; a review
#: is not, and a bodyless approval moves no counter at all.
_REVIEW_PHASES = frozenset({"awaiting-ci", "addressing-review", "awaiting-merge"})


def signals_path(owner: str, repo: str, root: Path | None = None) -> Path:
    """Where the fingerprints live — NOT inside ``crews/`` (see the module docstring)."""
    return store.repo_data_dir(owner, repo, root) / "crew-signals.json"


def read_signals(owner: str, repo: str, root: Path | None = None) -> dict[str, Any]:
    path = signals_path(owner, repo, root)
    if not path.is_file():
        return {}
    doc = read_json_or(path, None, logger=logger, what="issue signals")
    if not isinstance(doc, dict) or doc.get("schema") != SIGNALS_SCHEMA:
        # A schema mismatch is a cache miss here, exactly as it is for the issue
        # caches: the next sweep re-seeds and reports nothing, which loses at most
        # one cycle of latency and cannot report a stale signal.
        return {}
    items = doc.get("items")
    return items if isinstance(items, dict) else {}


def write_signals(owner: str, repo: str, items: dict[str, Any], root: Path | None = None) -> None:
    atomic_write(
        signals_path(owner, repo, root),
        json.dumps({"schema": SIGNALS_SCHEMA, "items": items}, indent=2),
    )


def _item_key(crew_id: str, number: Any) -> str:
    return f"{crew_id}:{number}"


def detect_unblocks(prev: dict[str, Any] | None, cur: dict[str, Any]) -> list[str]:
    """Which of the eight signals moved between two fingerprints.

    A FIRST observation reports nothing: it seeds the mark, the same discipline the
    new-issue watcher uses so connecting a repo does not announce its whole
    backlog. Here the equivalent mistake would wake every crew on every item the
    moment the gateway restarts.
    """
    if not prev:
        return []
    out: list[str] = []
    if _as_int(cur.get("issue_comments")) > _as_int(prev.get("issue_comments")):
        out.append(SIG_REPLY)
    if (cur.get("checks"), cur.get("check_counts")) != (
        prev.get("checks"),
        prev.get("check_counts"),
    ):
        # Only when the current reading is a real one — a failed enrichment call
        # reports None, and None-vs-known must not masquerade as "CI moved".
        if cur.get("checks") is not None:
            out.append(SIG_CI)
    verdict = cur.get("review_decision") or ""
    if verdict and verdict != (prev.get("review_decision") or ""):
        out.append(SIG_REVIEW)
    if cur.get("conflicted") and not prev.get("conflicted"):
        out.append(SIG_CONFLICT)
    if cur.get("merged") and not prev.get("merged"):
        out.append(SIG_MERGED)
    if cur.get("merged") and _as_int(cur.get("pr_comments")) > _as_int(prev.get("pr_comments")):
        out.append(SIG_POST_MERGE)
    # #446: the count grew on an open PR and one of the new comments is not the app's own
    # (the sweep reads that, :func:`_mark_own_comments`); the crew's own comment wakes nobody.
    if (
        not cur.get("merged")
        and _as_int(cur.get("pr_comments")) > _as_int(prev.get("pr_comments"))
        and cur.get("pr_comment_by_other")
    ):
        out.append(SIG_PR_COMMENT)
    # Dependency unblocked: the blocker set went from some-still-open to
    # all-closed. Both readings must be KNOWN (an integer): a None means the deps
    # cache could not be read this cycle, and None-vs-known must not read as
    # "unblocked" — the same guard the CI signal uses. An item with no blockers
    # sits at 0 in both readings, so it never fires; only a real >0 → 0 does.
    prev_open = prev.get("open_blockers")
    cur_open = cur.get("open_blockers")
    if isinstance(prev_open, int) and isinstance(cur_open, int) and prev_open > 0 and cur_open == 0:
        out.append(SIG_DEP_UNBLOCKED)
    return out


def _as_int(value: Any) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _is_conflicted(mergeable: Any, merge_state: Any) -> bool:
    """A REAL conflict, not an uncomputed one.

    GitHub answers ``mergeable: null`` / ``mergeable_state: "unknown"`` on a cold
    read and computes the merge commit in the background, so truthiness cannot be
    used here: ``not mergeable`` would report every cold read as a conflict and
    wake the crew to resolve one that does not exist.
    """
    if mergeable is False:
        return True
    return str(merge_state or "").lower() == "dirty"


def _conflicted_from(detail: dict[str, Any], mergeable: Any, merge_state: Any) -> bool:
    """The conflict signal of one change request. A client that knows a real conflict
    apart from "not ready to merge" says so in ``conflicted`` (GitLab, #149: its
    ``mergeable`` is ``False`` while CI runs or an approval is missing); ``None`` there is
    "still checking", never a conflict. Other clients: :func:`_is_conflicted`."""
    if "conflicted" in detail:
        return detail["conflicted"] is True
    return _is_conflicted(mergeable, merge_state)


#: When a GitLab sweep refresh last failed, per repo and scope (monotonic seconds).
#: A failed GitLab walk costs up to ``gitlab_queries._MAX_LINKS_CALLS`` calls and
#: writes no cache, so without this stamp every watch tick would start the whole
#: walk again against a host that is already failing.
_GITLAB_DEPS_FAILED_AT: dict[tuple[str, str, str, str], float] = {}


def _gitlab_deps_key(key: provider.RepoKey, scope) -> tuple[str, str, str, str]:
    return (str(key.host or ""), key.owner, key.repo, str(scope or ""))


def _read_or_refresh_deps(key: provider.RepoKey, scope) -> dict[str, Any] | None:
    """The sweep's deps source: cache read, refreshed in place when absent/expired.

    Runs in a worker thread (the caller wraps it in ``asyncio.to_thread``).
    GitHub and GitLab refresh, dispatching exactly as the /deps route does; any
    other provider has no dependency fetch yet, and for it this stays a plain
    cache read (normally None). A refresh failure of any kind keeps whatever the
    cache held — stale beats wrong, and an unknown reading can never fire the
    unlock (see ``detect_unblocks``). A failed GitLab refresh is not tried again
    for ``store.DEPS_CACHE_TTL_SEC`` (see ``_GITLAB_DEPS_FAILED_AT``), the same wait
    a successful one earns. A GitLab graph can be edgeless for an issue
    whose own ``/links`` were never read (fetch cap, or a failed call); the fetcher
    either marks its node ``blockers_unknown`` or leaves it out of ``nodes``, and
    ``_open_blocker_count`` reads both as unknown for GitLab, so that edgeless
    shape never fires a false 1→0 unlock either.
    """
    cached = store.read_deps_cache(key.owner, key.repo, scope)
    fresh_enough = (
        isinstance(cached, dict)
        and (time.time() - float(cached.get("fetched_at") or 0)) < store.DEPS_CACHE_TTL_SEC
    )
    if fresh_enough or key.provider not in (provider.GITHUB, provider.GITLAB):
        return cached
    failed_at = _GITLAB_DEPS_FAILED_AT.get(_gitlab_deps_key(key, scope))
    if (
        key.provider == provider.GITLAB
        and failed_at is not None
        and time.monotonic() - failed_at < store.DEPS_CACHE_TTL_SEC
    ):
        return cached

    # An ABSENT issues cache is unknown scope, not an empty repo: building the
    # graph from it would overwrite a possibly-good cached graph with a
    # wrong-empty one (the same unknown-vs-empty distinction the /deps route
    # makes). Keep whatever we have; the sweep after the issues cache warms
    # will refresh.
    # Captured BEFORE the issues snapshot is read — the snapshot is the graph's
    # SCOPE, so the rebuilt graph is as old as its oldest input, not as old as
    # the edge fetch alone (same reasoning as the /deps route). Under-claiming
    # age is the safe direction for the store's compare-and-set.
    fetch_started = time.time()
    open_issues = store.read_issues_cache(key.owner, key.repo, scope, state="open")
    if open_issues is None:
        return cached
    try:
        if key.provider == provider.GITLAB:
            edges, nodes = gitlab_queries.fetch_dependency_edges(
                key.owner, key.repo, open_issues, host=key.host
            )
        else:
            hints: dict[int, dict] = {}
            edges, nodes = github_client.fetch_dependency_edges(
                key.owner, key.repo, open_issues, hints
            )
        store.write_deps_cache(
            key.owner, key.repo, edges, nodes, root=scope, fetched_at=fetch_started
        )
        _GITLAB_DEPS_FAILED_AT.pop(_gitlab_deps_key(key, scope), None)
        return store.read_deps_cache(key.owner, key.repo, scope)
    except Exception:
        if key.provider == provider.GITLAB:
            _GITLAB_DEPS_FAILED_AT[_gitlab_deps_key(key, scope)] = time.monotonic()
        logger.debug(
            "issue-radar: sweep deps refresh failed for %s/%s; keeping cached graph",
            key.owner,
            key.repo,
            exc_info=True,
        )
        return cached


def _open_blocker_count(
    deps: dict[str, Any] | None, number: Any, *, absent_is_unknown: bool = False
) -> int | None:
    """How many of ``number``'s blockers are still open, from a deps-cache graph.

    ``deps`` is a ``store.read_deps_cache`` result (``{"edges", "nodes", ...}``) or
    None. Returns:
      * ``None`` when the graph is unknown (no deps cache) — an unknown count must
        never read as "unblocked" (see ``detect_unblocks``);
      * ``0`` when the item has no blockers at all, or all of them are
        closed/merged;
      * the count of blockers whose node state is neither ``closed`` nor
        ``merged``.
    A blocker with no node entry is treated as still-open (conservative: better to
    keep an item blocked than to fire a spurious unlock on a missing node). An
    item whose own node carries ``blockers_unknown`` (GitLab: its ``/links`` were
    never read, so its edges may be missing) is unknown too — its edge count says
    nothing about its real blockers.

    ``absent_is_unknown`` makes an item with NO node of its own read as unknown.
    The GitLab fetcher leaves an open issue out of ``nodes`` exactly when it never
    read that issue's ``/links`` (past ``_MAX_LINKS_CALLS`` or ``_MAX_DEPS_NODES``
    with no fetched issue linking to it, or a failed call no other edge touched),
    so there an absent node is an unread one, not an unblocked one. The GitHub
    fetcher seeds and walks every open issue in the snapshot, so it keeps the
    default.
    """
    if not isinstance(deps, dict):
        return None
    if not isinstance(number, int) or number <= 0:
        return None
    edges = deps.get("edges")
    raw_nodes = deps.get("nodes")
    nodes: dict[str, Any] = raw_nodes if isinstance(raw_nodes, dict) else {}
    if not isinstance(edges, list):
        return None
    own = nodes.get(str(number))
    if own is None and absent_is_unknown:
        return None
    if isinstance(own, dict) and own.get("blockers_unknown") is True:
        return None
    open_count = 0
    for edge in edges:
        if not isinstance(edge, dict) or edge.get("blocked") != number:
            continue
        blocker = edge.get("blocker")
        node = nodes.get(str(blocker)) if blocker is not None else None
        state = str((node or {}).get("state") or "open").lower()
        if state not in ("closed", "merged"):
            open_count += 1
    return open_count


def fingerprint_item(
    key: provider.RepoKey,
    item: dict[str, Any],
    enriched: dict[int, dict[str, Any]],
    prev: dict[str, Any] | None,
    deps: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read the seven signals for ONE work item. Blocking ``gh`` calls — run off-loop.

    Cost is one REST call for the issue, one more for the PR when the item has one,
    and (only when the PR's ``updated_at`` moved and the phase makes a review
    plausible) one paginated timeline read. The check rollup and merge state come
    from ``enriched``, which the caller fetched for the whole repo in two batched
    GraphQL calls. The blocker count comes from ``deps`` (the repo's deps cache,
    read ONCE by the caller), so the seventh signal costs no extra forge call.
    """
    client = provider.client_for(key)
    kwargs = provider.call_kwargs(key)
    number = item.get("number")
    fp: dict[str, Any] = {"phase": item.get("phase") or ""}
    if not isinstance(number, int) or number <= 0:
        fp["open_blockers"] = None  # no forge-readable number: nothing to count
        return fp  # a record with no issue number has nothing on the forge to read

    issue = client.get_issue_detail(key.owner, key.repo, int(number), **kwargs)
    # The blocker count is read from the deps cache regardless of whether the
    # item has a PR — an issue can be blocked too. But the graph is scoped to
    # OPEN issues: a tracked item that is itself closed has NO edges in the
    # graph, and "no edges" would read as zero open blockers — a prev>0 → 0
    # transition that falsely fires SIG_DEP_UNBLOCKED the moment someone closes
    # a nonterminal item. Out of scope must read UNKNOWN, not unblocked.
    item_state = str((issue or {}).get("state") or "").lower() if isinstance(issue, dict) else ""
    open_blockers = (
        _open_blocker_count(deps, number, absent_is_unknown=key.provider == provider.GITLAB)
        if item_state == "open"
        else None
    )
    # An unknown reading on a still-open item keeps the last known count. The
    # sweep stores this fingerprint as next cycle's ``prev``, so writing None
    # here would erase the count: a partial GitLab refresh between a blocker's
    # 1 and its 0 turns 1 → 0 into 1 → None → 0, and the unlock never fires.
    # The carried value equals ``prev``, so it cannot fire anything itself.
    if open_blockers is None and item_state == "open" and prev is not None:
        last = prev.get("open_blockers")
        if isinstance(last, int) and not isinstance(last, bool):
            open_blockers = last
    fp["open_blockers"] = open_blockers
    if isinstance(issue, dict):
        fp["issue_comments"] = _as_int(issue.get("comments"))
        fp["issue_state"] = issue.get("state")
        # EE (#477): no signal reads it; the stall check (crew_stall) compares it, so a change
        # the code has no signal for still reaches the crew.
        fp["issue_updated_at"] = issue.get("updated_at")

    pr = item.get("pr_number")
    if not isinstance(pr, int) or pr <= 0:
        return fp

    fp["pr_number"] = pr
    row = enriched.get(pr) or {}
    fp["checks"] = row.get("checks_state")
    counts = row.get("checks_counts")
    fp["check_counts"] = counts if isinstance(counts, dict) else None

    # ``resolve_mergeable=False``: the batched readiness call above already supplies
    # a COMPUTED merge state, so paying this call's retry-plus-sleep for the lazy
    # one would buy a second answer to a question already answered.
    detail = client.get_pr_detail(key.owner, key.repo, pr, resolve_mergeable=False, **kwargs)
    detail = detail if isinstance(detail, dict) else {}
    gitlab = key.provider == provider.GITLAB
    if gitlab and fp["checks"] is None:
        # #446: GitLab's batched enrichment hands its rows back unchanged, so the checks are
        # the merge request's head pipeline, which this detail already carries.
        fp["checks"] = detail.get("checks_state")
        counts = detail.get("checks_counts")
        fp["check_counts"] = counts if isinstance(counts, dict) else None
    fp["pr_comments"] = _as_int(detail.get("comments"))
    fp["pr_updated_at"] = detail.get("updated_at")
    fp["merged"] = bool(detail.get("merged") or detail.get("merged_at"))
    mergeable = (
        row.get("mergeable") if row.get("mergeable") is not None else detail.get("mergeable")
    )
    merge_state = row.get("mergeable_state") or detail.get("mergeable_state")
    fp["conflicted"] = _conflicted_from(detail, mergeable, merge_state)
    fp["merge_state"] = merge_state

    # Carry the previous verdict forward when the read is skipped, so a skipped
    # cycle reads as "unchanged" instead of as a verdict being withdrawn.
    fp["review_decision"] = (prev or {}).get("review_decision") or ""
    moved = prev is not None and detail.get("updated_at") != prev.get("pr_updated_at")
    events: list[dict] | None = None
    # #446: on GitLab an approval is not known to move the merge request's ``updated_at``,
    # so the read is not gated on it there.
    if not fp["merged"] and fp["phase"] in _REVIEW_PHASES and (prev is None or moved or gitlab):
        if gitlab:
            events = _pr_events(client, key, pr, kwargs)
            if events is not None:
                # A failed read keeps the carried verdict: "" over a stored approval would
                # read as withdrawn, and the next good read would wake the crew for nothing.
                fp["review_decision"] = _review_decision_from(events, cleared_by=("dismissed",))
        else:
            fp["review_decision"] = _latest_review_decision(client, key, pr, kwargs)
    # #446: who wrote the comments that are new since the last reading, on an open merge
    # request. GitLab only: there ``user_notes_count`` counts every note a person wrote, inline
    # (diff) ones included, which the timeline gives as ``review_comment``.
    grew = _as_int(fp["pr_comments"]) - _as_int((prev or {}).get("pr_comments"))
    if gitlab and prev is not None and not fp["merged"] and grew > 0:
        if events is None:
            events = _pr_events(client, key, pr, kwargs)
        notes = sorted((e for e in (events or []) if isinstance(e, dict) and e.get("kind") in ("comment", "review_comment")),
                       key=lambda e: str(e.get("created_at") or ""))
        actors = [str(e.get("actor") or "") for e in notes]
        # A failed read names nobody: then the comment counts as someone else's, since a
        # missed review comment stalls the item and an extra wake costs one turn.
        fp["pr_new_commenters"] = actors[-grew:] if actors else [""]
    return fp


def _pr_events(client: Any, key: provider.RepoKey, pr: int, kwargs: dict[str, str]) -> list[dict] | None:
    """The PR's own timeline (#446: on GitLab ``list_issue_timeline`` with a merge
    request's number reads the ISSUE of that number), or ``None`` when the read failed."""
    try:
        return client.list_pr_timeline(key.owner, key.repo, pr, **kwargs)
    except Exception:
        logger.debug("issue-radar: PR timeline read failed for #%s", pr, exc_info=True)
        return None


def _review_decision_from(events: list[dict], cleared_by: tuple[str, ...] = ()) -> str:
    """``approved`` / ``changes_requested`` / ``""`` from a chronological timeline: the last
    verdict wins. A state in *cleared_by* clears it: on GitLab a withdrawn approval
    (``dismissed``, from GitLab's "unapproved this merge request")."""
    latest = ""
    for ev in events or []:
        if not isinstance(ev, dict) or ev.get("kind") != "reviewed":
            continue
        state = str(ev.get("review_state") or "").lower()
        if state in ("approved", "changes_requested"):
            latest = state
        elif state in cleared_by:
            latest = ""
    return latest


def _mark_own_comments(fp: dict[str, Any], identity: str) -> None:
    """#446: ``pr_comment_by_other`` for :func:`detect_unblocks`: one of the new comments is
    not by the app's own accounts (*identity*, :func:`_forge_identity`: every crew, the
    merger, automation). An unknown author or an unread identity counts as someone else."""
    new = fp.pop("pr_new_commenters", None)
    if isinstance(new, list) and new:
        fp["pr_comment_by_other"] = any(not a or not identity or not _is_own(a, identity) for a in new)


def _latest_review_decision(
    client: Any, key: provider.RepoKey, pr: int, kwargs: dict[str, str]
) -> str:
    """``approved`` / ``changes_requested`` / ``""`` from the PR's newest review.

    The one signal REST does not summarize anywhere on the PR object: an approval
    with no body increments no counter, and ``mergeable_state`` reports both "no
    review yet" and "changes requested" as ``blocked``. So it is read from the
    timeline, and the read is gated on a cheap field having moved first. GitHub only: a
    pull request is an issue there; GitLab reads the merge request's own timeline (#446).
    """
    try:
        events = client.list_issue_timeline(key.owner, key.repo, pr, **kwargs)
    except Exception:
        logger.debug("issue-radar: review read failed for #%s", pr, exc_info=True)
        return ""
    return _review_decision_from(events or [])


# ── human answers to a needs-human pass ─────────────────────────────────────
#
# A crew that needs a human records a pass with an answerable scope
# (``crew_store.ANSWERABLE_SKIP_SCOPES``: ``needs-decision`` and
# ``needs-investigation``; scope-gate passes stay skipped) and labels the issue with
# the repo's needs-human label.
# The pass keeps every crew off the issue, so without this nothing ever hands it
# back. The hand-back is the LABEL: a human removing it on an open issue says
# "answered, take it again". A comment alone is not a hand-back -- people comment
# without deciding -- and a removal the crew made is not an answer. A removal under
# the gateway's own forge login never counts, even when a person made it: the forge
# cannot tell the two apart (:func:`find_human_answer`).
#
# Cost, per sweep: the forge's first page of open issues (``list_open_issues_first_page``,
# newest update first, labels included; when that read fails the sweep reads nothing
# and the next one retries), zero further calls for a number whose issue still
# carries the label, and ONE timeline read for a qualifying number the first time it
# is seen without the label. A read that finds no human removal is remembered in
# ``crew-answer-checks.json`` against that pass AND the issue's ``updated_at``, so a
# pass that simply lost its label is not re-read every minute, while any later
# activity on the issue re-arms the read. A timeline with no trace of the label is
# re-read after ``INCOMPLETE_READ_RETRY_SECS`` too (it may be a failed fetch). A
# candidate off the first page is read directly (``get_issue_detail``), from the
# same budget, at most once per that window, least recently read first.

SIG_HUMAN_ANSWERED = "human-answered"

ANSWER_CHECKS_SCHEMA = 1

#: Label-event reads one sweep may spend. A repo that just had a dozen questions
#: answered gets them over a few cycles instead of one burst.
MAX_ANSWER_READS_PER_SWEEP = 10

#: How long a mark from a timeline with no trace of the label holds while the issue
#: is unchanged. Such a read may be a failed fetch the provider returned as empty, so
#: it is tried again, but not every sweep: an old pass that never had the label
#: would otherwise spend the read budget every minute and starve real answers.
INCOMPLETE_READ_RETRY_SECS = 3600.0


def _read_updated_open_issues(
    key: provider.RepoKey,
) -> list[dict[str, Any]] | None:
    """The forge's first page of open issues, newest UPDATE first, kept to the fields
    the sweep reads: number, labels and ``updated_at``.

    This is the same ``list_open_issues_first_page`` the dashboard's first paint uses,
    on every provider. Removing a label moves an issue's update time, so an issue a
    person just handed back is at the top of it. A number missing from the page is
    UNKNOWN, not closed: the page may stop before an older issue. ``None`` when the
    read failed: unknown is not "no issues".
    """
    from . import ee_reach

    try:
        rows = provider.client_for(key).list_open_issues_first_page(
            key.owner, key.repo, **provider.call_kwargs(key)
        )
    except Exception as exc:
        logger.debug("issue-radar: open-issues read for human answers failed", exc_info=True)
        # EE (#611): counted, so five failed passes in a row show in "Needs you".
        ee_reach.note(key, False, exc)
        return None
    ee_reach.note(key, True)
    return [
        {
            "number": r.get("number"),
            "labels": r.get("labels") or [],
            "updated_at": str(r.get("updated_at") or "")[:40],
        }
        for r in rows or []
        if isinstance(r, dict)
    ]


def answer_checks_path(owner: str, repo: str, root: Path | None = None) -> Path:
    """Beside ``crew-signals.json`` and for the same reason: not inside ``crews/``.
    The file also holds the human answers themselves (``crew_answer_store``)."""
    return _answer_store.path(owner, repo, root)


def read_answer_checks(owner: str, repo: str, root: Path | None = None) -> dict[str, Any]:
    return dict(_answer_store.read(owner, repo, root)["items"])


def write_answer_checks(
    owner: str, repo: str, items: dict[str, Any], root: Path | None = None
) -> None:
    """Replace the check marks, keeping the answers the same file holds."""
    _answer_store.update(owner, repo, root, lambda doc: doc.__setitem__("items", items))


def _forge_identity(key: provider.RepoKey) -> str:
    """The crew's forge login, or ``""`` when it cannot be read (then nothing fires).

    Read afresh on every sweep that needs it: the operator can switch the CLI login
    while the gateway runs, and a remembered login would then attribute the crew's own
    removals to someone else.

    EE (U1): with per-role identities the answer is EVERY non-human login this app
    acts through -- automation, each crew, the merger -- joined by ``\\n``; only the
    operator's (a person's) actions can hand an issue back.
    """
    from . import identity as _identity

    accounts = _identity.own_accounts(key.host)
    if accounts:
        logins = []
        for role, scope in accounts:
            with _identity.acting_as(role, scope):
                login = _forge_identity_one(key)
            if not login:
                # One unknown login would make that account's actions look human.
                return ""
            logins.append(login)
        return "\n".join(sorted(set(logins)))
    return _forge_identity_one(key)


def _is_own(actor: str, identity: str) -> bool:
    """Whether *actor* is one of the app's own (non-human) logins in *identity*."""
    mine = {one.casefold() for one in (identity or "").split("\n") if one}
    return actor.casefold() in mine


def _forge_identity_one(key: provider.RepoKey) -> str:
    """The crew's forge login, or ``""`` when it cannot be read (then nothing fires).

    Read afresh on every sweep that needs it: the operator can switch the CLI login
    while the gateway runs, and a remembered login would then attribute the crew's own
    removals to someone else.
    """
    try:
        client = provider.client_for(key)
        # Azure caches the identity for the life of the process; its uncached read
        # sees a login switched mid-run. The other clients read afresh every call.
        uncached = getattr(client, "get_current_login_uncached", None)
        if uncached is not None:
            # The repo's own organization, not the CLI default, which a repo
            # connected by URL may not have.
            login = uncached(owner=key.owner, **provider.call_kwargs(key))
        else:
            login = client.get_current_login(**provider.call_kwargs(key))
    except Exception:
        logger.debug("issue-radar: forge identity read failed", exc_info=True)
        return ""
    return str(login or "").strip()


def _label_names(issue: Mapping[str, Any]) -> set[str]:
    out: set[str] = set()
    for label in issue.get("labels") or []:
        name = label.get("name") if isinstance(label, Mapping) else label
        if isinstance(name, str) and name:
            out.add(name.casefold())
    return out


def _list_label_events(key: provider.RepoKey, number: int) -> list[dict[str, Any]]:
    """The label additions and removals on one issue, read from its timeline."""
    client = provider.client_for(key)
    rows = client.list_issue_timeline(key.owner, key.repo, number, **provider.call_kwargs(key))
    return [
        r for r in rows or [] if isinstance(r, dict) and r.get("kind") in ("labeled", "unlabeled")
    ]


def _answer_clock() -> float:
    """Wall time for answer-check marks; its own binding so a test moves only it."""
    return time.time()


def _answer_scan_order(
    candidates: Mapping[str, Any], on_page: Mapping[str, Any], checks: Mapping[str, Any]
) -> list[tuple[str, Any]]:
    """Candidates on the forge's first page first, by number; then the ones off it,
    least recently probed first, so a fixed budget rotates through all of them."""

    def probed(k: str) -> float:
        mark = checks.get(k)
        try:
            return float(mark.get("probed_at") or 0.0) if isinstance(mark, dict) else 0.0
        except (TypeError, ValueError):
            return 0.0

    first = sorted((kv for kv in candidates.items() if kv[0] in on_page), key=lambda kv: int(kv[0]))
    rest = sorted(
        (kv for kv in candidates.items() if kv[0] not in on_page),
        key=lambda kv: (probed(kv[0]), int(kv[0])),
    )
    return [*first, *rest]


def _probe_holds(mark: Mapping[str, Any]) -> bool:
    """Whether an off-page candidate was read within the retry window (a mark from
    the future, after the clock stepped back, has lapsed)."""
    try:
        probed_at = float(mark.get("probed_at") or 0.0)
    except (TypeError, ValueError):
        return False
    if not probed_at:
        return False
    return 0.0 <= _answer_clock() - probed_at < INCOMPLETE_READ_RETRY_SECS


def _read_one_issue(key: provider.RepoKey, number: int) -> dict[str, Any] | None:
    """One issue's state, labels and ``updated_at``, read directly, for a candidate
    off the first page; ``None`` when the read fails (retried after the window)."""
    try:
        row = provider.client_for(key).get_issue_detail(
            key.owner, key.repo, number, **provider.call_kwargs(key)
        )
    except Exception:
        logger.debug("issue-radar: issue read for #%s failed", number, exc_info=True)
        return None
    if not isinstance(row, dict):
        return None
    return {
        "number": row.get("number"),
        "state": str(row.get("state") or "").lower(),
        "labels": row.get("labels") or [],
        "updated_at": str(row.get("updated_at") or "")[:40],
    }


def _mark_holds(mark: Mapping[str, Any]) -> bool:
    """Whether a "no answer" mark still stops a read of the unchanged issue: always,
    unless it came from an incomplete timeline older than the retry window."""
    if not mark.get("incomplete"):
        return True
    try:
        checked_at = float(mark.get("checked_at") or 0.0)
    except (TypeError, ValueError):
        return False
    # A mark from the future (the clock stepped back) has lapsed, not held.
    return 0.0 <= _answer_clock() - checked_at < INCOMPLETE_READ_RETRY_SECS


def _ends_with_removal(events: Sequence[Mapping[str, Any]], label: str, since: str) -> bool:
    """Whether the newest addition or removal of *label* after *since* is a removal.

    Called only for an issue the forge list shows without the label, so a timeline
    with no removal after the pass's cutoff (empty, ending in an addition, or ending
    in a removal from an earlier cycle) is behind the list, and its "no answer" must
    not be kept as final.
    """
    wanted = label.casefold()
    newest: tuple[str, str] | None = None
    for ev in events:
        kind = ev.get("kind")
        if kind not in ("labeled", "unlabeled"):
            continue
        name = (ev.get("label") or {}).get("name") if isinstance(ev.get("label"), Mapping) else None
        if not isinstance(name, str) or name.casefold() != wanted:
            continue
        at = crew_store.normalize_forge_time(ev.get("created_at"))
        if not at or at <= since:
            continue
        if newest is None or at >= newest[1]:
            newest = (str(kind), at)
    return newest is not None and newest[0] == "unlabeled"


def find_human_answer(
    events: Sequence[Mapping[str, Any]], label: str, since: str, identity: str
) -> dict[str, str] | None:
    """The newest removal of *label* after *since*, when someone other than *identity*
    made it.

    *since* is the pass's ``decided_at`` in the fold's spelling; event times are
    normalized to the same spelling before comparing. ``None`` when there is none,
    including when *identity* is unknown (fail closed: a removal nobody can attribute
    must not read as a human's).

    *identity* is the login the crew acts through, so a removal under it is never an
    answer, even when a person made it: the forge cannot tell the two apart, and
    counting it would let a crew hand an issue back to itself. An operator who shares
    that login answers from another account.
    """
    if not identity:
        return None
    # Only the removal that left the label off counts: an earlier human removal the
    # label was put back after is superseded, and must not let the crew's own later
    # removal hand the issue back.
    # The actor is checked only after the newest removal is chosen, so one with no
    # actor is not skipped in favour of an older, attributed one. Timelines arrive
    # oldest first, so on a tie in time the later row wins (``>=``). An addition
    # counts too: the label put back after the removal means the hold stands.
    wanted = label.casefold()
    latest: tuple[str, str, str] | None = None
    for ev in events:
        kind = ev.get("kind")
        if kind not in ("labeled", "unlabeled"):
            continue
        name = (ev.get("label") or {}).get("name") if isinstance(ev.get("label"), Mapping) else None
        if not isinstance(name, str) or name.casefold() != wanted:
            continue
        at = crew_store.normalize_forge_time(ev.get("created_at"))
        if not at or at <= since:
            continue
        if latest is None or at >= latest[2]:
            latest = (str(kind), str(ev.get("actor") or "").strip(), at)
    if latest is None or latest[0] != "unlabeled":
        return None
    if not latest[1] or _is_own(latest[1], identity):
        return None
    return {"actor": latest[1], "at": latest[2]}


def _removals_after(
    events: Sequence[Mapping[str, Any]], label: str, since: str
) -> list[tuple[str, str]]:
    """Every ``(actor, at)`` removal of *label* after *since* -- the one scan both
    the answer and the own-login warning read."""
    wanted = label.casefold()
    out: list[tuple[str, str]] = []
    for ev in events:
        if ev.get("kind") != "unlabeled":
            continue
        name = (ev.get("label") or {}).get("name") if isinstance(ev.get("label"), Mapping) else None
        if not isinstance(name, str) or name.casefold() != wanted:
            continue
        actor = str(ev.get("actor") or "").strip()
        at = crew_store.normalize_forge_time(ev.get("created_at"))
        if actor and at and at > since:
            out.append((actor, at))
    return out


async def detect_human_answers(
    state: Any,
    key: provider.RepoKey,
    live: list[dict[str, Any]],
    scope: Path | None,
) -> dict[str, list[tuple[int, str]]]:
    """Find needs-human passes a human handed back; record each and say whom to wake.

    Returns ``{crew_id: [(number, actor), ...]}``, *actor* being the forge user who
    removed the label. A number qualifies when its standing pass is answerable, its
    issue is OPEN, the needs-human label is absent from it (read from the forge, newest
    update first; when that read fails nothing is read and the next sweep retries),
    and the label's newest removal after the pass was made under a login other than
    the gateway's own (:func:`find_human_answer`).

    The answer is written into the app's own ``crew-answer-checks.json``
    (``crew_answer_store``), not the crew log. The crew woken is the one that recorded the pass when it is
    live, else the first live crew by id. An answer that cannot be written wakes
    nobody and is retried next sweep.
    """
    if not live:
        return {}
    owner, repo = key.owner, key.repo
    settings = await asyncio.to_thread(partial(crew_store.read_settings, owner, repo, scope))
    label = str(settings.get("needs_human_label") or "").strip()
    skips = await asyncio.to_thread(partial(crew_store.read_skips, owner, repo, scope))
    candidates = {
        k: row for k, row in skips.items() if row.get("scope") in crew_store.ANSWERABLE_SKIP_SCOPES
    }
    checks = await asyncio.to_thread(partial(read_answer_checks, owner, repo, scope))
    before = dict(checks)
    for k in [k for k in checks if k not in candidates]:
        checks.pop(k, None)
    out: dict[str, list[tuple[int, str]]] = {}
    open_issues = None
    if candidates and label:
        # Straight from the forge: the dashboard cache is refreshed only when a person
        # opens Issue Radar, and the timeline read below hits the same forge anyway. A
        # failed read leaves every mark as it was; the next sweep (a minute later)
        # tries again.
        open_issues = await asyncio.to_thread(partial(_read_updated_open_issues, key))
    if open_issues is not None:
        by_number = {str(i.get("number")): i for i in open_issues if isinstance(i, dict)}
        live_by_id = {str(c.get("id")): c for c in live}
        fallback = live_by_id[min(live_by_id)]
        reads = 0
        identity: str | None = None
        for k, row in _answer_scan_order(candidates, by_number, checks):
            issue = by_number.get(k)
            probe: dict[str, float] = {}
            if issue is None:
                # Off the first page: older, not necessarily closed. Read the issue
                # itself, from the same budget, at most once per retry window each,
                # least recently probed first, so every standing pass is seen.
                mark = checks.get(k)
                if isinstance(mark, dict) and _probe_holds(mark):
                    continue
                # Room for the issue read AND its timeline read, or a candidate whose
                # read lands on the last unit would never get its timeline read and
                # would keep losing the same race every window. Left unprobed, it
                # sorts first on the next sweep.
                if reads + 2 > MAX_ANSWER_READS_PER_SWEEP:
                    break
                reads += 1
                probe = {"probed_at": _answer_clock()}
                issue = await asyncio.to_thread(partial(_read_one_issue, key, int(k)))
                if issue is None or issue.get("state") != "open":
                    checks[k] = {**probe}
                    continue
            # Label still present: no call, and the mark is dropped so a label that
            # comes back and goes again is read afresh.
            if label.casefold() in _label_names(issue):
                if probe:
                    checks[k] = {**probe}
                else:
                    checks.pop(k, None)
                continue
            # A removal at or before the pass, or before the answer the pass was
            # recorded after, is already consumed: whatever the clocks, it never
            # wakes a crew twice.
            decided_at = max(str(row.get("decided_at") or ""), str(row.get("answered_at") or ""))
            updated_at = str(issue.get("updated_at") or "")
            mark = checks.get(k)
            # A mark holds only while the issue is untouched: any later activity (a
            # comment, a second removal) moves updated_at and re-arms the read, so a
            # timeline that lagged the list is read again.
            if (
                isinstance(mark, dict)
                and mark.get("decided_at") == decided_at
                and mark.get("updated_at") == updated_at
                and _mark_holds(mark)
            ):
                if probe:
                    checks[k] = {**mark, **probe}
                continue
            if identity is None and reads < MAX_ANSWER_READS_PER_SWEEP:
                identity = await asyncio.to_thread(partial(_forge_identity, key))
            if reads >= MAX_ANSWER_READS_PER_SWEEP or not identity:
                if probe:
                    # The direct read was spent: record it, or this candidate sorts
                    # first and is read again on every sweep.
                    checks[k] = {**(mark if isinstance(mark, dict) else {}), **probe}
                break
            reads += 1
            try:
                events = await asyncio.to_thread(partial(_list_label_events, key, int(k)))
            except Exception:
                logger.debug("issue-radar: label events for #%s failed", k, exc_info=True)
                # Retried after the window, like an empty timeline, so a read that
                # keeps failing does not spend every sweep's budget.
                checks[k] = {
                    "decided_at": decided_at,
                    "updated_at": updated_at,
                    "checked_at": _answer_clock(),
                    "incomplete": True,
                    **probe,
                }
                continue
            answer = find_human_answer(events, label, decided_at, identity)
            if answer is None:
                if any(
                    _is_own(actor, identity)
                    for actor, _at in _removals_after(events, label, decided_at)
                ):
                    # The label was removed, but under the gateway's own forge login,
                    # which never counts (see the section note). Say so once, at the
                    # read that is about to be marked, so an operator who shares the
                    # login learns why the hand-back did nothing.
                    logger.warning(
                        "issue-radar: #%s in %s/%s: the needs-human label was removed "
                        "by @%s, the gateway's own forge login, so it does not count as "
                        "an answer. Remove it from a different account (see #22527).",
                        k,
                        owner,
                        repo,
                        identity,
                    )
                # A mark stops later reads until the issue changes again. A timeline
                # with no trace of the label the pass applied may be a failed fetch,
                # so its mark lapses after INCOMPLETE_READ_RETRY_SECS (_mark_holds).
                checks[k] = {
                    "decided_at": decided_at,
                    "updated_at": updated_at,
                    "checked_at": _answer_clock(),
                    # The list says the label is off, so a timeline whose newest
                    # event for it is not a removal lags the list (or is empty).
                    "incomplete": not _ends_with_removal(events, label, decided_at),
                    **probe,
                }
                continue
            owner_crew = live_by_id.get(str(row.get("crew_id") or ""))
            woken = owner_crew or fallback
            try:
                await asyncio.to_thread(
                    partial(
                        crew_store.record_human_answer,
                        owner,
                        repo,
                        str(woken.get("id")),
                        int(k),
                        answer["actor"],
                        answer["at"],
                        scope,
                    )
                )
            except Exception:
                logger.warning(
                    "issue-radar: recording the human answer on #%s failed; retrying next sweep",
                    k,
                    exc_info=True,
                )
                continue
            landed = await asyncio.to_thread(partial(crew_store.read_answers, owner, repo, scope))
            got = landed.get(k)
            # Compared by time: another crew's older answer on the number does not
            # stand for this one.
            if not isinstance(got, dict) or str(got.get("at") or "") < str(answer["at"]):
                # The store keeps the newest ANSWERS_LIMIT answers, and this one
                # (an old removal) was evicted the moment it was written, so the pass
                # still stands. Mark it like a "no" instead of writing and waking again
                # every sweep.
                checks[k] = {
                    "decided_at": decided_at,
                    "updated_at": updated_at,
                    "checked_at": _answer_clock(),
                    **probe,
                }
                continue
            checks.pop(k, None)
            out.setdefault(str(woken.get("id")), []).append((int(k), str(answer["actor"])))
    if checks != before:
        await asyncio.to_thread(partial(write_answer_checks, owner, repo, checks, scope))
    return out


# ── new work and mentions ───────────────────────────────────────────────────
#
# Without these a crew finds new work only on its own idle clock, a model turn per
# tick, and that clock is the only knob: fast reaction meant paying for a turn every
# 30 s to hear "nothing new". The sweep already reads the forge for free, so it now
# says three more things itself:
#
#   ``#N scope-label`` an open issue carries a label in the crew's scope, is not
#                      claimed, not waiting on a human, not in the shared skip index
#                      and not one of the crew's own items -- and the crew has not
#                      been woken for it before;
#   ``#N new-issue``   the same, for a crew with an EMPTY scope, on an issue numbered
#                      above the crew's high-water mark. Both only when the repo
#                      setting ``crew_wake_on_new_work`` is on, so a crew that never
#                      opted in keeps taking turns on its idle clock alone;
#   ``#N asked <id>``  a comment by someone other than the crew's forge identity
#                      mentions that identity (``!N`` for a GitLab merge request).
#                      Only when the repo setting ``crew_answer_mentions`` is on:
#                      the identity is the gateway's login, often the operator's own.
#
# Each one seeds on first observation, like every other signal here: a crew seen for
# the first time (or whose scope changed) records what is already there and wakes for
# nothing, so connecting a repo cannot wake a crew for its whole backlog. After that,
# new work is a check of the state, not a one-time mark (#446): a crew that can take an
# issue now (:func:`_can_take`: no turn running, no item in an acting phase, under its
# open-item limit) is woken for every free issue in its scope, also one it was woken
# for before, until it claims it or records it in the skip index; a busy crew is woken
# only for an issue it has not been told about. And each is
# committed only when the wake STARTED a turn: ``wake_crew`` drops a wake on a crew
# that is mid-turn, so a signal recorded as handled then would be lost until the idle
# clock. Uncommitted, the next sweep finds it again. A mention is kept as a pending
# reason instead, because its comment cursor has already moved past it.
#
# Cost, per sweep and repo with a live crew and either setting on: one open-issues
# read (by update time, labels included); for mentions on GitHub one repository-comments read, on GitLab one
# updated-issues and one updated-MRs read plus one notes read per thread updated since
# the cursor, at most :data:`MAX_MENTION_THREADS_PER_SWEEP`. State lives in
# ``crew-wake-checks.json``.

SIG_SCOPE_LABEL = "scope-label"
SIG_NEW_ISSUE = "new-issue"
SIG_ASKED = "asked"
#: EE (#346): Issue Radar took ``route: waiting`` off a step of a route on this walk
#: (``route_locks``). Every live crew whose scope allows the step is woken for it once,
#: also a crew that has seen the issue before and a crew with no scope: neither
#: ``scope-label`` nor ``new-issue`` would wake them for an issue they already saw.
SIG_STEP_FREED = "step-freed"
#: EE (#649): an issue of the crew's that was closed is open again and back with the crew
#: (``ee_reconcile``, ``crew_forge_closed.note_reopened``). Its work item reads as the crew
#: left it; the crew is woken once for it.
SIG_REOPENED = "reopened"
#: Bound on the freed steps kept, per crew while the crew is mid-turn and for the repository
#: while a step is not on the sweep's page: a route has at most 200 steps.
_MAX_FREED = 200

WAKE_CHECKS_SCHEMA = 1

#: Bounds on what the state file remembers: issues a crew was woken for (per crew),
#: comment ids already read, and mention reasons still waiting on a free crew.
_MAX_WAKE_SEEN = 500
#: #446: at most this many issues a free crew was already told about are named again in
#: one wake (the crew picks at random among what it finds anyway); new ones are all named.
_MAX_AGAIN = 5
_MAX_COMMENT_IDS = 1000
#: While a mention scan is unfinished (its floor is held), every handled id is kept up
#: to this many: the resume finds its page by them, so evicting one would rewind the
#: scan onto comments it already handled, every sweep. A finished scan's floor covers
#: them, and the list is cut back to ``_MAX_COMMENT_IDS``.
#: shortcut: a single tie of more than 20,000 post-floor comments can still rewind;
#: upgrade to explicit tie-window progress if one is ever seen.
_MAX_WINDOW_COMMENT_IDS = 20_000
_MAX_PENDING_ASKS = 20


def wake_checks_path(owner: str, repo: str, root: Path | None = None) -> Path:
    """Beside ``crew-signals.json`` and for the same reason: not inside ``crews/``."""
    return store.repo_data_dir(owner, repo, root) / "crew-wake-checks.json"


class WakeChecksUnreadable(OSError):
    """``crew-wake-checks.json`` exists but could not be read; this sweep skips it."""


def read_wake_checks(owner: str, repo: str, root: Path | None = None) -> dict[str, Any]:
    """The state, with every section present. A missing or foreign file is empty,
    which seeds rather than wakes on the next sweep. A file that exists but cannot
    be read raises :class:`WakeChecksUnreadable`: an empty fallback would be saved
    over it and erase the pending asks it holds."""
    out: dict[str, Any] = {"scope": {}, "new_mark": {}, "mentions": {}, "freed": {}}
    path = wake_checks_path(owner, repo, root)
    if not path.is_file():
        return out
    doc = read_json_or(path, None, logger=logger, what="crew wake checks")
    if not isinstance(doc, dict):
        raise WakeChecksUnreadable(f"{path} could not be read; not written")
    if doc.get("schema") != WAKE_CHECKS_SCHEMA:
        return out
    for section in out:
        value = doc.get(section)
        if isinstance(value, dict):
            out[section] = value
    return out


def write_wake_checks(
    owner: str, repo: str, checks: dict[str, Any], root: Path | None = None
) -> None:
    atomic_write(
        wake_checks_path(owner, repo, root),
        json.dumps({"schema": WAKE_CHECKS_SCHEMA, **checks}, indent=2, sort_keys=True),
    )


def _is_bot(actor: str) -> bool:
    """A GitHub App account (``name[bot]``). A bot that @mentions the crew -- a CI or
    review bot addressing a PR's author -- is not a person asking, and waking on it
    would spend a model turn on every bot round."""
    return actor.casefold().endswith("[bot]")


def _now_stamp() -> str:
    """Now, at WHOLE seconds: GitHub stamps comments at second precision, so a floor
    seeded mid-second would drop a mention written later in that same second."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).replace(microsecond=0)
    return crew_store.normalize_forge_time(now.isoformat())


def _issue_rows(issues: Sequence[Any]) -> list[tuple[int, set[str], str]]:
    """``(number, casefolded labels, normalized updated_at)`` per well-formed row."""
    out: list[tuple[int, set[str], str]] = []
    for issue in issues:
        if not isinstance(issue, Mapping):
            continue
        number = issue.get("number")
        if isinstance(number, int) and not isinstance(number, bool):
            stamp = crew_store.normalize_forge_time(issue.get("updated_at"))
            out.append((number, _label_names(issue), stamp))
    return out


def _crew_scope(crew: Mapping[str, Any]) -> list[str]:
    # EE (#147): in order -- with OR between rows, the order is the meaning.
    labels = crew.get("labels") or []
    return [str(label).strip().casefold() for label in labels if str(label).strip()]


def _in_scope(crew_scope: list[str], labels: set[str]) -> bool:
    """Whether an issue with *labels* is in a crew's NON-EMPTY scope, by the rule its
    work writes are held to (EE U4: ``!x`` must not carry, ``x*`` a prefix), so a
    triage crew's ``!tier::*`` matches an untiered issue. Wakes and mention routing
    both ask this, so the two cannot drift from each other or from that rule."""
    from . import crew_scope as scope_rule

    return bool(crew_scope) and scope_rule.allows(crew_scope, labels)


def _read_open_issues(key: provider.RepoKey) -> list[dict[str, Any]] | None:
    """One page of open issues, newest UPDATE first: the same forge read the answer
    sweep makes (``list_open_issues_first_page``, kept to number, labels and
    ``updated_at``).

    ``None`` when the read failed: unknown is not "no issues", and a sweep that cannot
    see the list leaves every mark as it was.
    """
    return _read_updated_open_issues(key)


async def detect_new_work(
    state: Any,
    key: provider.RepoKey,
    live: list[dict[str, Any]],
    scope: Path | None,
    held_back: Collection[str] = (),
) -> tuple[dict[str, list[str]], dict[str, Any]]:
    """Scope-label, new-issue and mention wakes for *live* crews (see the section note).

    *held_back*: ids of crews this gateway does not run now (EE T22, ``ee_gateway``:
    a triage crew with the triager off). They are not woken, and their marks are
    kept, so switching the triager on wakes them for what came in meanwhile.

    Returns ``(reasons, plan)``: the wake reasons per crew id, and what
    :func:`settle_new_work` commits once the wakes have run. Nothing it detects is
    recorded as handled here; only seeding and the mention cursor are written.
    """
    owner, repo = key.owner, key.repo
    checks = await asyncio.to_thread(partial(read_wake_checks, owner, repo, scope))
    before = json.dumps(checks, sort_keys=True)
    reasons: dict[str, list[str]] = {}
    staged: dict[str, dict[str, Any]] = {}
    live_ids = [str(c.get("id")) for c in live]

    # Each crew's own threads: the issue numbers and the PR numbers of its items, and
    # the same for its OPEN items (a crew that was preempted or yielded keeps the old
    # item, but the question is for the crew that holds the work now).
    owned: dict[str, tuple[set[int], set[int]]] = {}
    held: dict[str, tuple[set[int], set[int]]] = {}
    # EE (#649): the issues whose work the crew finished (``resolved``). Reopened, such an
    # issue is new work for that crew too, not only for the others.
    finished: dict[str, set[int]] = {}
    free_crew: dict[str, bool] = {}
    # #711: why each crew cannot take an issue now (``take_block``), and the crews seen first now.
    block_of: dict[str, str | None] = {}
    first_sight: list[tuple[dict[str, Any], int]] = []
    for crew in live:
        cid = str(crew.get("id"))
        items = await asyncio.to_thread(
            partial(crew_store.list_work_items, owner, repo, cid, scope)
        )
        live_items = [it for it in items if it.get("phase") not in crew_store.TERMINAL_PHASES]
        free_crew[cid] = _can_take(state, crew, live_items)
        # #711: the cause, for the issues this crew's scope covers and it does not take.
        block_of[cid] = None if free_crew[cid] else (take_block(state, crew, live_items) or "mid_turn")
        finished[cid] = {n for it in items if it.get("phase") == "resolved" and isinstance(n := it.get("number"), int)}
        for into, group in ((owned, items), (held, live_items)):
            into[cid] = (
                {n for it in group if isinstance(n := it.get("number"), int)},
                {n for it in group if isinstance(n := it.get("pr_number"), int)},
            )

    settings = await asyncio.to_thread(partial(crew_store.read_settings, owner, repo, scope))
    # Upstream's switch (#455): EE turns it ON by default (``crew_store_records``, D2).
    new_work_on = settings.get("crew_wake_on_new_work") is True
    if not new_work_on:
        # Off: no marks kept, so turning it on later seeds from that moment instead of
        # waking for everything labelled meanwhile.
        checks["scope"], checks["new_mark"] = {}, {}
    from . import route_locks

    # EE (#346): the steps this walk freed. Until a page of issues is read they wait in
    # the file; then each goes to the crews whose scope allows it, and waits there until
    # a wake of that crew started a turn. The step-freed wake is a route's signal, not one
    # of the new-work wakes the switch turns off (#481), so a freed step still waiting has
    # the page read too.
    repo_id = f"{key.host}/{owner}/{repo}"
    freed_steps = set(_int_list(checks["freed"].get("steps"))) | route_locks.take_freed(repo_id)
    freed_crews = checks["freed"].setdefault("crews", {})
    issues = None
    if new_work_on or settings.get("crew_answer_mentions") is True or freed_steps or freed_crews:
        issues = await asyncio.to_thread(partial(_read_open_issues, key))
    rows = _issue_rows(issues) if issues is not None else []
    if issues is not None:
        for number, labels, _stamp in rows:
            route_locks.note_labels(repo_id, number, labels)
    if issues is not None:
        _not_free, skipped = await _free_test(owner, repo, settings, scope)
        labels_of = {number: labels for number, labels, _stamp in rows}
        from . import ee_gateway

        for crew in live:
            cid = str(crew.get("id"))
            if ee_gateway.drain_reason(crew):
                # EE (#393): a draining crew takes no new issue, so no new-work wake. Its
                # marks stay, so the end of the drain wakes it for what came in meanwhile.
                continue
            crew_scope = _crew_scope(crew)
            if new_work_on:
                mine = owned[cid][0] - (finished[cid] - held[cid][0])
                free = [
                    (number, labels)
                    for number, labels, _stamp in rows
                    if not _not_free(number, labels) and number not in skipped and number not in mine
                ]
                if crew_scope:
                    seeded = _scope_wakes(checks, cid, crew_scope, free, reasons, staged, free_crew[cid])
                else:
                    seeded = _new_issue_wakes(checks, cid, free, rows, reasons, staged, free_crew[cid])
                if seeded is not None:
                    first_sight.append((crew, seeded))
            in_scope = [n for n in sorted(freed_steps)
                        if n in labels_of and (not crew_scope or _in_scope(crew_scope, labels_of[n]))]
            # A step the crew yielded (refused while it waited) is free for it again: only the
            # items it still holds open count as its own here.
            free_now = {number for number, labels, _stamp in rows
                        if not _not_free(number, labels) and number not in skipped and number not in held[cid][0]}
            _freed_wakes(freed_crews, cid, in_scope, free_now, reasons, staged)
        # Handed to the crews. A step not on this page (one page, newest change first) waits
        # for a later page, unless that is not known to come: it is cut by the bound.
        freed_steps = {n for n in freed_steps if n not in labels_of}
    # #711: the issues no crew takes, on every pass, whatever the new-work switch: the page when
    # this pass read one, else the open list as the cache has it.
    await _check_issues(key, live, settings, scope, rows if issues is not None else None, held, block_of, first_sight)
    checks["freed"]["steps"] = sorted(freed_steps)[-_MAX_FREED:]

    # Crews that are not live (retired, deleted, paused) keep no scope state. Their
    # pending asks are dropped only once the crew is gone for good: a paused crew's
    # questions are already read, and it answers them when it is resumed.
    for cid in [c for c in freed_crews if c not in live_ids]:
        freed_crews.pop(cid, None)
    for section in ("scope", "new_mark"):
        for cid in [c for c in checks[section] if c not in live_ids and c not in held_back]:
            checks[section].pop(cid, None)
    pending = checks["mentions"].get("pending")
    if isinstance(pending, dict):
        kept = await asyncio.to_thread(partial(crew_store.list_crews, owner, repo, scope))
        for cid in set(pending) - {str(c.get("id")) for c in kept}:
            pending.pop(cid, None)

    # Carried asks whose turn ended before consuming them (cancel, permit timeout,
    # restart) go back on the queue: their comments are already read. They leave
    # the in-flight file only after the queue holding them is saved.
    returned: dict[str, list[str]] = {}
    for crew in live:
        cid = str(crew.get("id"))
        lost, carried = await asyncio.to_thread(partial(_inflight.review, owner, repo, scope, cid))
        returned[cid] = lost
        if settings.get("crew_answer_mentions") is True:
            _inflight.requeue(checks["mentions"], cid, lost, carried)

    # EE (#649): the crew's issues that were reopened and handed back to it.
    from . import crew_forge_closed

    for crew in live:
        cid = str(crew.get("id"))
        back = await asyncio.to_thread(partial(crew_forge_closed.reopened, owner, repo, cid, scope))
        if back:
            reasons.setdefault(cid, []).extend(f"#{n} {SIG_REOPENED}" for n in back)
            staged.setdefault(cid, {})["reopened"] = back

    if settings.get("crew_answer_mentions") is True:
        await _detect_mentions(key, live, (held, owned), checks, rows, issues is not None, reasons)
    else:
        # Off (the default): no mention read, and no cursor kept, so turning it on
        # later seeds from that moment instead of replaying what was said meanwhile.
        checks["mentions"] = {}

    if json.dumps(checks, sort_keys=True) != before:
        await asyncio.to_thread(partial(write_wake_checks, owner, repo, checks, scope))
    for cid, lost in returned.items():
        await asyncio.to_thread(partial(_inflight.settle, owner, repo, scope, cid, lost))
    # The issues on this page: a crew's seen marks for them are evicted last.
    visible = sorted({str(number) for number, _labels, _stamp in rows})
    return reasons, {"checks": checks, "staged": staged, "visible": visible}


def _can_take(state: Any, crew: dict[str, Any], live_items: list[dict[str, Any]]) -> bool:
    """#446: whether *crew* can take an issue now: no turn running on its slot, no open
    item in an acting phase (``crew_model.ACTING_PHASES``) and fewer open items than its
    ``max_open``. Such a crew is woken again for free issues it was told about before."""
    return take_block(state, crew, live_items) is None


def take_block(state: Any, crew: dict[str, Any], live_items: list[dict[str, Any]]) -> str | None:
    """#711: which of the three causes keeps *crew* from taking an issue now, or ``None``:
    ``acting_item`` (an open item in an acting phase), ``at_limit`` (``max_open`` open items) or
    ``mid_turn`` (a turn running on its slot). :func:`_can_take` is this, and the Activity log,
    the issue page and the free-hands table say the same cause (``ee_should.crew_cause``)."""
    from . import crew_model, ee_should
    from .crew_runtime_session import _slot_key as _crew_slot_key

    if any(str(it.get("phase") or "") in crew_model.ACTING_PHASES for it in live_items):
        return ee_should.ACTING_ITEM
    limit = crew.get("max_open")
    if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0 and len(live_items) >= limit:
        return ee_should.AT_LIMIT
    get_slot = getattr(state, "get_slot", None)
    slot = get_slot(_crew_slot_key(crew)) if callable(get_slot) else None
    return ee_should.MID_TURN if bool(getattr(slot, "running", False)) else None


def _again(seen: dict[str, Any], issues: list[int], can_take: bool) -> list[int]:
    """#446: the issues *seen* already names that a crew that can take one is woken for again."""
    return sorted(n for n in issues if str(n) in seen)[:_MAX_AGAIN] if can_take else []


def _scope_wakes(
    checks: dict[str, Any],
    cid: str,
    crew_scope: list[str],
    free: list[tuple[int, set[str]]],
    reasons: dict[str, list[str]],
    staged: dict[str, dict[str, Any]],
    can_take: bool = False,
) -> int | None:
    """Returns how many issues a first sight marked as seen (#711), ``None`` otherwise."""
    # shortcut: a crew stored before scope patterns matched (a triage crew, `!tier::*`,
    # seen {}) keeps its entry, so its first sweep after the upgrade wakes it once for
    # every untiered issue on the page; that is the triage it missed. Reseed per rule
    # version if a scope ever changes meaning for crews that already ran.
    matching = sorted((n, lab) for n, lab in free if _in_scope(crew_scope, lab))
    entry = checks["scope"].get(cid)
    # EE (#147): before #147 the scope was kept here sorted. With no "||" row the order
    # means nothing, so such an entry is the same scope: keep its seen marks.
    if (isinstance(entry, dict) and entry.get("labels") != crew_scope and "||" not in crew_scope
            and entry.get("labels") == sorted(set(crew_scope))):
        entry["labels"] = crew_scope
    if not isinstance(entry, dict) or entry.get("labels") != crew_scope:
        # First sight of this crew, or of this scope: seed, wake nobody. #711: how many were
        # marked is returned, so the Activity log says it.
        checks["scope"][cid] = {
            "labels": crew_scope,
            "seen": {str(n): 1 for n, _lab in matching},
        }
        return len(matching)
    # One page: an issue missing from it may be older, not closed, so no mark is
    # dropped for being absent (settle_new_work bounds them, page issues kept last).
    seen = entry.setdefault("seen", {})
    fresh = [(n, lab) for n, lab in matching if str(n) not in seen]
    again = _again(seen, [n for n, _lab in matching], can_take)
    if fresh or again:
        reasons.setdefault(cid, []).extend(f"#{n} {SIG_SCOPE_LABEL}" for n in sorted([*(n for n, _ in fresh), *again]))
    if fresh:
        staged.setdefault(cid, {})["seen"] = {str(n): 1 for n, _lab in fresh}
    return None


def _new_issue_wakes(
    checks: dict[str, Any],
    cid: str,
    free: list[tuple[int, set[str]]],
    rows: list[tuple[int, set[str], str]],
    reasons: dict[str, list[str]],
    staged: dict[str, dict[str, Any]],
    can_take: bool = False,
) -> int | None:
    """Returns how many free issues a first sight marked as seen (#711), ``None`` otherwise."""
    top = max((number for number, _labels, _stamp in rows), default=0)
    mark = checks["new_mark"].get(cid)
    if not isinstance(mark, int) or isinstance(mark, bool):
        checks["new_mark"][cid] = top  # first sight: seed, wake nobody
        return len(free)
    fresh = sorted(n for n, _ in free if n > mark)
    # #446: a crew that can take one is woken again for free issues at or below its mark.
    again = sorted(n for n, _ in free if n <= mark)[:_MAX_AGAIN] if can_take else []
    if fresh or again:
        reasons.setdefault(cid, []).extend(f"#{n} {SIG_NEW_ISSUE}" for n in sorted([*fresh, *again]))
    if fresh:
        staged.setdefault(cid, {})["mark"] = max(top, mark)
    elif top > mark:
        # Everything new is claimed, skipped or waiting on a human: nothing to say.
        checks["new_mark"][cid] = top
    return None


async def _free_test(owner: str, repo: str, settings: Mapping[str, Any], scope: Path | None) -> tuple[Any, set[int]]:
    """``(not_free, skipped)``: the test of an issue no crew may take (the claim label, the
    needs-human label, a step its route holds), and the numbers of the shared skip index."""
    # The prompt owner holds the claim label; read through the owner so the facade
    # does not rebind a name it already serves from it.
    from . import crew_runtime_prompt as _prompt
    from . import route_locks

    needs_human = str(settings.get("needs_human_label") or "").strip().casefold()
    # EE (#346): a step that waits, a step a route left out and a parent are not offered;
    # #482: a parent that is the last node of its own route is, once it does not wait.
    blocked = {_prompt.CLAIM_LABEL.casefold()} | ({needs_human} if needs_human else set())
    try:
        own = route_locks.own_steps(await asyncio.to_thread(partial(store.read_routes_in_force, owner, repo, scope)))
    except Exception:  # noqa: BLE001 - nothing known of the routes: every parent is held
        own = set()

    def not_free(number: int, labels: set[str]) -> bool:
        return bool(labels & blocked or route_locks.holding(labels, number, own))
    skips = await asyncio.to_thread(partial(crew_store.read_skips, owner, repo, scope))
    return not_free, {int(k) for k in skips if str(k).isdigit()}


async def _check_without_crews(key: provider.RepoKey, scope: Path | None) -> None:
    """#711: the issue check of a repository with no live crew, on the cache. Only a repository of
    the factory (a binding): elsewhere no crew is the plain state of an app that runs no crews."""
    from . import identity

    try:
        if not identity.binding_for(key.host, f"{key.owner}/{key.repo}"):
            return
        settings = await asyncio.to_thread(partial(crew_store.read_settings, key.owner, key.repo, scope))
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: the issue check of %s/%s failed", key.owner, key.repo, exc_info=True)
        return
    await _check_issues(key, [], settings, scope, None, {}, {}, [])


async def _check_issues(key: provider.RepoKey, live: list[dict[str, Any]], settings: Mapping[str, Any],
                        scope: Path | None, rows: list[tuple[int, set[str], str]] | None,
                        held: dict[str, tuple[set[int], set[int]]], block_of: dict[str, str | None],
                        first_sight: list[tuple[dict[str, Any], int]]) -> None:
    """#711: the issue check of one pass (:func:`_note_waiting`). *rows*: the page this pass read,
    or ``None``: then the open list of the cache, which the list reconcile keeps. The cache also
    says which waiting issues closed. A failure is a warning: it never fails the pass."""
    try:
        cached = await asyncio.to_thread(store.read_issues_cache, key.owner, key.repo, scope)
        open_numbers = None if cached is None else {n for i in cached if isinstance(n := i.get("number"), int)}
        if rows is None:
            rows = _issue_rows(cached) if cached is not None else None
        if rows is None:
            return  # nothing known of the open issues: every line stays as it was
        not_free, skipped = await _free_test(key.owner, key.repo, settings, scope)
        _note_waiting(key, live, rows, not_free, skipped, held, block_of, first_sight, open_numbers)
    except Exception:  # noqa: BLE001 - a view's bookkeeping never fails the wake pass
        logger.warning("issue-radar-ee: the issue check of %s/%s failed", key.owner, key.repo, exc_info=True)


def _note_waiting(key: provider.RepoKey, live: list[dict[str, Any]], rows: list[tuple[int, set[str], str]],
                  not_free: Any, skipped: set[int], held: dict[str, tuple[set[int], set[int]]],
                  block_of: dict[str, str | None], first_sight: list[tuple[dict[str, Any], int]],
                  open_numbers: set[int] | None = None) -> None:
    """#711: on the page just read, the open issues of the factory that wait, written to the Activity
    log on change (``ee_should.note_issues``): one that no live crew's scope covers, and one that the
    crews whose scope covers it cannot take now, each crew with its cause (:func:`take_block`). An
    issue a crew can take is not one: that crew is woken. Then the crews seen first now.
    *open_numbers*: the repository's open issues (the cache), so a waiting issue that closed ends."""
    from . import ee_gateway, ee_needs_you, ee_should, identity

    try:
        binding = identity.binding_for(key.host, f"{key.owner}/{key.repo}")
        label = ee_needs_you.scope_label(binding)  # own mode: the factory takes only issues with it
        taken = set().union(*(h[0] for h in held.values())) if held else set()
        # A draining crew still covers its scope; it is a cause of the wait, not a missing scope.
        draining = {str(c.get("id")) for c in live if ee_gateway.drain_reason(c)}
        cause = {str(c.get("id")): ee_should.DRAINING if str(c.get("id")) in draining else block_of.get(str(c.get("id")))
                 for c in live}
        waiting: dict[int, tuple[str, str]] = {}
        for number, labels, _stamp in rows:
            if not_free(number, labels) or number in skipped or number in taken:
                continue
            if label and label.casefold() not in {x.casefold() for x in labels}:
                continue  # not the factory's issue
            covering = [c for c in live if not _crew_scope(c) or _in_scope(_crew_scope(c), labels)]
            if not covering:
                waiting[number] = (ee_should.NO_CREW_COVERS, ee_should.uncovered_text(labels))
            elif all(cause.get(str(c.get("id"))) for c in covering):
                waiting[number] = (ee_should.WAITING, ee_should.waiting_text(
                    [(c, cause.get(str(c.get("id")))) for c in covering]))
        # Only what this page shows ends; the repository names the keys when there is no binding.
        ee_should.note_issues(binding, waiting, seen=[number for number, _labels, _stamp in rows],
                              repo=f"{key.host}/{key.owner}/{key.repo}", open_numbers=open_numbers)
        for crew, count in first_sight:
            ee_should.note_first_sight(binding, crew, count)
    except Exception:  # noqa: BLE001 - a view's bookkeeping never fails the wake pass
        logger.warning("issue-radar-ee: the waiting issues of %s/%s not noted", key.owner, key.repo, exc_info=True)


def _int_list(value: Any) -> list[int]:
    return [n for n in value if isinstance(n, int) and not isinstance(n, bool)] if isinstance(value, list) else []


def _freed_wakes(
    freed_crews: dict[str, Any],
    cid: str,
    in_scope: list[int],
    free: set[int],
    reasons: dict[str, list[str]],
    staged: dict[str, dict[str, Any]],
) -> None:
    """EE (#346): ``#N step-freed`` for each freed step the crew may take, once.

    *in_scope* (the steps freed on this walk that the crew's scope allows) joins the
    crew's waiting list. A waiting step that is still free wakes the crew, in place of
    its ``scope-label`` or ``new-issue`` reason; one that is no longer free (claimed,
    locked again, skipped, the crew's own) or not on the page leaves the list. The
    list is cut by :func:`settle_new_work` once the wake started a turn."""
    waiting = sorted(set(_int_list(freed_crews.get(cid))) | set(in_scope))
    waiting = [n for n in waiting if n in free][-_MAX_FREED:]
    if waiting:
        freed_crews[cid] = waiting
    else:
        freed_crews.pop(cid, None)
        return
    plain = {f"#{n} {sig}" for n in waiting for sig in (SIG_SCOPE_LABEL, SIG_NEW_ISSUE)}
    mine = [r for r in reasons.get(cid, []) if r not in plain]
    reasons[cid] = mine + [f"#{n} {SIG_STEP_FREED}" for n in waiting]
    staged.setdefault(cid, {})["freed"] = waiting


async def _detect_mentions(
    key: provider.RepoKey,
    live: list[dict[str, Any]],
    owners: Sequence[Mapping[str, tuple[set[int], set[int]]]],
    checks: dict[str, Any],
    rows: list[tuple[int, set[str], str]],
    issues_known: bool,
    reasons: dict[str, list[str]],
) -> None:
    """Fold new ``@identity`` comments into the pending asks and *reasons*, in place.

    The crew's own comments never count, and neither does anything when the forge
    identity cannot be read: a mention nobody can tell from the crew's own is skipped.
    Neither does a comment CREATED before the floor (the newest point a scan fully
    reached): that is an old comment someone edited, or one already handled.
    """
    identity = await asyncio.to_thread(partial(_forge_identity, key))
    if not identity:
        return
    state = checks["mentions"]
    cursor = state.get("cursor")
    pending = state.get("pending") if isinstance(state.get("pending"), dict) else {}
    state["pending"] = pending
    if not isinstance(cursor, str) or not cursor:
        # First observation of the repo: start from now, wake for nothing older.
        state["cursor"] = state["floor"] = _now_stamp()
        state["seen"], state["at_cursor"] = [], []
        return
    floor = state.get("floor") if isinstance(state.get("floor"), str) else cursor
    at_cursor = [str(k) for k in state.get("at_cursor") or []]
    seen_now = frozenset(str(i) for i in state.get("seen") or [])
    try:
        comments, next_cursor, at_cursor, complete = await asyncio.to_thread(
            partial(_recent_comments, key, cursor, at_cursor, identity, floor, seen_now)
        )
    except Exception:
        logger.debug("issue-radar: mention read failed", exc_info=True)
        comments, next_cursor, complete = [], cursor, False
    seen_ids = [str(i) for i in state.get("seen") or []]
    seen = set(seen_ids)
    labels_by_number = {number: labels for number, labels, _stamp in rows}
    gitlab = key.provider == provider.GITLAB
    held_back = 0
    for comment in sorted(comments, key=lambda c: str(c.get("created_at") or "")):
        note_id = str(comment.get("id") or "")
        stamp = crew_store.normalize_forge_time(comment.get("created_at"))
        if not note_id or not stamp or note_id in seen or stamp < floor:
            continue
        if held_back:
            held_back += 1
            continue
        actor = str(comment.get("actor") or "").strip()
        number = comment.get("number")
        if not actor or _is_own(actor, identity) or _is_bot(actor):
            number = None
        # The read matched the WHOLE body before cutting it; the cut body is the
        # fallback for a client that did not.
        asked = comment.get("asked") is True or mentions(str(comment.get("body") or ""), identity)
        if not isinstance(number, int) or not asked:
            seen.add(note_id)
            seen_ids.append(note_id)
            continue
        is_pr = bool(comment.get("is_pr"))
        # The page lists issues: a GitLab MR shares no number space with them.
        thread_labels = {str(lab).casefold() for lab in comment.get("labels") or []}
        labels = set() if gitlab and is_pr else thread_labels or labels_by_number.get(number, set())
        sigil = "!" if is_pr and gitlab else "#"
        reason = f"{sigil}{number} {SIG_ASKED} {note_id}"
        targets = _ask_targets(live, owners, number, is_pr, gitlab, labels)
        if any(len(pending.get(cid, [])) >= _MAX_PENDING_ASKS for cid in targets):
            # Backpressure, not eviction: a crew's queue is full, so this ask and
            # everything after it stay unread. The cursor and floor do not move, so
            # the next sweep reads them again once the crew has drained its queue.
            held_back = 1
            continue
        seen.add(note_id)
        seen_ids.append(note_id)
        for cid in targets:
            queue = pending.setdefault(cid, [])
            if reason not in queue:
                queue.append(reason)
    finished = complete and not held_back
    state["seen"] = seen_ids[-(_MAX_COMMENT_IDS if finished else _MAX_WINDOW_COMMENT_IDS) :]
    if held_back:
        logger.warning(
            "issue-radar: %s/%s: %d comment(s) held back, a crew's %d pending asks are full",
            key.owner,
            key.repo,
            held_back,
            _MAX_PENDING_ASKS,
        )
        state["held_back"] = held_back
    else:
        state.pop("held_back", None)
        state["cursor"], state["at_cursor"] = next_cursor, at_cursor
        state["floor"] = next_cursor if complete else floor
    live_ids = {str(c.get("id")) for c in live}
    for cid, queue in pending.items():
        for reason in queue if cid in live_ids else ():
            if reason not in reasons.get(cid, []):
                reasons.setdefault(cid, []).append(reason)


def _ask_targets(
    live: list[dict[str, Any]],
    owners: Sequence[Mapping[str, tuple[set[int], set[int]]]],
    number: int,
    is_pr: bool,
    gitlab: bool,
    labels: set[str],
) -> list[str]:
    """The ONE crew a mention on thread *number* goes to.

    Every crew on a repo shares the forge identity, so a mention names the account,
    not a crew. It goes to the first crew by id whose item that thread is (its issue,
    or its PR), trying each map in *owners* in turn (open items before finished
    ones); else to the first by id whose scope matches the issue's labels; else to
    the first by id, so a question nobody owns is still answered exactly once.
    """
    ids = sorted(str(c.get("id")) for c in live)
    none: tuple[set[int], set[int]] = (set(), set())
    for owned in owners:
        # GitLab numbers issues and MRs separately; on GitHub they share one sequence.
        hits = [
            cid
            for cid in ids
            if (is_pr and number in owned.get(cid, none)[1])
            or (not (gitlab and is_pr) and number in owned.get(cid, none)[0])
        ]
        if hits:
            return hits[:1]
    matched = sorted(str(c.get("id")) for c in live if _in_scope(_crew_scope(c), labels))
    return (matched or ids)[:1]


async def settle_new_work(
    key: provider.RepoKey,
    plan: dict[str, Any],
    results: Mapping[str, bool],
    scope: Path | None,
    sent: Mapping[str, Sequence[str]] | None = None,
) -> None:
    """Commit what :func:`detect_new_work` found, for the crews whose wake STARTED a turn.

    A crew that was mid-turn keeps everything: its scope issues stay unseen, its mark
    stays where it was, its asks stay pending, and the next sweep wakes it again.
    """
    from . import crew_forge_closed

    for cid, staged in (plan.get("staged") or {}).items():
        if results.get(cid) and staged.get("reopened"):
            # EE (#649): woken for these; a crew mid-turn keeps them for the next sweep.
            await asyncio.to_thread(partial(crew_forge_closed.drop_reopened, key.owner, key.repo, cid,
                                            staged["reopened"], scope))
    checks = plan.get("checks")
    if not isinstance(checks, dict):
        return
    changed = False
    for cid, staged in (plan.get("staged") or {}).items():
        if not results.get(cid):
            continue
        entry = checks["scope"].get(cid)
        if "seen" in staged and isinstance(entry, dict):
            seen = entry.setdefault("seen", {})
            seen.update(staged["seen"])
            # Evict marks for issues off the current page first: evicting one that is
            # still on it would make it fresh again, and wake the crew every sweep.
            visible = set(plan.get("visible") or [])
            order = sorted(seen, key=lambda k: (k in visible, int(k)))
            for k in order[: max(0, len(seen) - _MAX_WAKE_SEEN)]:
                seen.pop(k, None)
            changed = True
        if "mark" in staged:
            checks["new_mark"][cid] = staged["mark"]
            changed = True
        if "freed" in staged:
            # EE (#346): woken for these steps; they leave the crew's waiting list.
            freed = checks.setdefault("freed", {}).setdefault("crews", {})
            left = [n for n in _int_list(freed.get(cid)) if n not in set(staged["freed"])]
            if left:
                freed[cid] = left
            else:
                freed.pop(cid, None)
            changed = True
    pending = checks["mentions"].get("pending")
    if isinstance(pending, dict):
        for cid in [c for c in pending if results.get(c)]:
            # Only the asks that wake actually carried: one a sweep did not fold into
            # its reasons (its mention read failed) stays queued for the next wake.
            carried = set((sent or {}).get(cid) or [])
            kept = [r for r in pending[cid] if r not in carried]
            if kept != pending[cid]:
                changed = True
            if kept:
                pending[cid] = kept
            else:
                pending.pop(cid, None)
    if changed:
        await asyncio.to_thread(partial(write_wake_checks, key.owner, key.repo, checks, scope))


# ── the sweep ───────────────────────────────────────────────────────────────


def _is_due(item: dict[str, Any], stored: dict[str, Any] | None, now: float) -> bool:
    """Whether this item's phase is due for a re-read on this tick."""
    phase = str(item.get("phase") or "")
    if phase == "selected":
        return False  # pre-claim, local only — nothing public to watch
    if not stored:
        return True
    interval = RECHECK_SEC.get(phase, _DEFAULT_RECHECK_SEC)
    last = stored.get("checked_at")
    if not isinstance(last, (int, float)):
        return True
    # A mark in the FUTURE is due immediately. The mark is wall-clock, so a clock
    # correction (or a machine that resumed with a bad clock) can leave one ahead
    # of now — and an unconditional ``elapsed >= interval`` would then park that
    # item forever, which is the exact silent stall this sweep exists to prevent.
    if now < float(last):
        return True
    return (now - float(last)) >= interval


async def sweep_repo(app: Any, key: provider.RepoKey, root: Path | None = None) -> dict[str, Any]:
    """One zero-LLM pass over every crew's open work items in ``key``'s repo.

    Returns ``{crew_id: [signal, ...]}`` for the crews that were woken (the return
    value is what the tests assert on; the loop ignores it).

    Deliberately NOT gated on the per-repo ``notify_on_new_issue`` setting. That
    flag is a notification preference — whether the bell rings for a new issue —
    and a crew that stopped reconciling its own PRs because the user muted
    notifications would stall every open item with no trace. The app's enabled gate
    is the switch that stops crews, and it stays in ``watch.py``.
    """
    scope = (
        root
        if root is not None
        else store.provider_root(root=None, provider=key.provider, host=key.host)
    )
    crews = await asyncio.to_thread(partial(crew_store.list_crews, key.owner, key.repo, scope))
    if not any(is_live(c) for c in crews):
        # #711: no live crew on the repository (none at all, or all retired or paused): its
        # factory's open issues are no crew's. Before the return, so a repository with no crew
        # record is checked too.
        await _check_without_crews(key, scope)
    if not crews:
        return {}
    state = app.get("state") if hasattr(app, "get") else None
    from . import ee_gateway

    # EE (T22): crews this gateway does not run (triage crews with the triager off
    # here; every crew of a bound repository while the shims are not installed) get
    # no wake, launch or re-arm; they were revoked (a turn already running finishes).
    every = {str(c.get("id")) for c in crews}
    listed = list(crews)
    crews = await ee_gateway.on_sweep(state, key, crews)
    held_back = every - {str(c.get("id")) for c in crews}
    if not crews:
        return {}
    if state is not None:
        # Runs BEFORE the signal pass and over ALL crews, not just the ones with a
        # due item: re-establishing trust and re-arming a lost loop is exactly what
        # a crew with nothing due needs after a restart.
        await watchdog_cycle(state, key.owner, key.repo, crews, scope, key)
    live = [c for c in crews if is_live(c)]
    if not live:
        return {}

    # Human answers first, and regardless of whether any work item is due: an answered
    # pass has no work item to come due, which is exactly why it needs its own read.
    answered: dict[str, list[tuple[int, str]]] = {}
    if state is not None:
        try:
            answered = await detect_human_answers(state, key, live, scope)
        except Exception:
            logger.warning("issue-radar: human-answer detection failed", exc_info=True)
        # #585: the needs-human label follows each item in awaiting-reply, and a person's
        # removal of it wakes the crew the same way.
        from . import crew_question_label

        try:
            for crew_id, pairs in (await crew_question_label.keep(state, key, live, scope)).items():
                answered.setdefault(crew_id, []).extend(pairs)
        except Exception:
            logger.warning("issue-radar: keeping the question labels failed", exc_info=True)
    woken: dict[str, Any] = {}
    reasons: dict[str, list[str]] = {}
    for crew_id, numbers in answered.items():
        for number, actor in numbers:
            woken.setdefault(crew_id, []).append(SIG_HUMAN_ANSWERED)
            reasons.setdefault(crew_id, []).append(f"#{number} {SIG_HUMAN_ANSWERED} by @{actor}")
    crews_by_id = {str(c.get("id")): c for c in live}

    # New work and mentions: same footing as the answers, no work item needed.
    plan: dict[str, Any] = {}
    if state is not None:
        found: dict[str, list[str]] = {}
        try:
            found, plan = await detect_new_work(state, key, live, scope, held_back)
        except Exception:
            logger.warning("issue-radar: new-work detection failed", exc_info=True)
        for crew_id, why in found.items():
            woken.setdefault(crew_id, []).extend(r.split(" ")[1] for r in why)
            reasons.setdefault(crew_id, []).extend(why)

    stored = await asyncio.to_thread(partial(read_signals, key.owner, key.repo, scope))
    # WALL clock, not the loop's monotonic one: this value is persisted, and a
    # monotonic reading restarts near zero on the next gateway launch — every
    # stored mark would then sit in the future and no item would ever come due
    # again until the loop clock caught up.
    now = time.time()

    # Pass 1 — which items are due, and which PRs need the batched enrichment.
    due: list[tuple[dict[str, Any], dict[str, Any]]] = []
    open_keys: set[str] = set()
    open_items: list[tuple[str, dict[str, Any]]] = []
    for crew in live:
        items = await asyncio.to_thread(
            partial(
                crew_store.list_work_items,
                key.owner,
                key.repo,
                str(crew.get("id")),
                scope,
                open_only=True,
            )
        )
        for item in items:
            ikey = _item_key(str(crew.get("id")), item.get("number"))
            open_keys.add(ikey)
            open_items.append((str(crew.get("id")), item))
            entry = stored.get(ikey)
            if _is_due(item, entry if isinstance(entry, dict) else None, now):
                due.append((crew, item))

    # EE (#654): the marks of a crew this pass does not read (paused, held back by this
    # gateway) stay as they are, so after Resume the pass compares them with the code host
    # and wakes the crew for what changed while it was paused. Only a retired crew's marks
    # go, and a deleted crew's, which is not listed at all.
    for crew in listed:
        if str(crew.get("id")) in crews_by_id or crew.get("retired_at"):
            continue
        kept = await asyncio.to_thread(
            partial(
                crew_store.list_work_items,
                key.owner,
                key.repo,
                str(crew.get("id")),
                scope,
                open_only=True,
            )
        )
        open_keys.update(_item_key(str(crew.get("id")), it.get("number")) for it in kept)

    # A mark for an item that is not open is dead weight — a crew that works
    # for a month would otherwise carry every issue it ever finished in a file it
    # rewrites every minute. Dropping it also makes a REOPENED item re-seed, which
    # is right: its old fingerprint describes a different state of the world.
    stale = [k for k in stored if k not in open_keys]
    for k in stale:
        stored.pop(k, None)

    if not due:
        if stale:
            await asyncio.to_thread(partial(write_signals, key.owner, key.repo, stored, scope))
        stalls = await _stall_pass(state, key, crews_by_id, open_items, stored, now, scope, reasons, woken)
        results = await _settle_with_resume(state, key, crews_by_id, reasons, scope, plan)
        await _stall_commit(key, stalls, results, now, scope)
        return woken

    prs = sorted({pr for _, it in due if isinstance(pr := it.get("pr_number"), int) and pr > 0})
    enriched = await _enrich(key, prs) if prs else {}

    # The dependency graph for the whole repo, read ONCE per sweep. Without a
    # refresh here the signal only works while someone keeps visiting /deps: a
    # headless gateway would fingerprint the same stale blocker states forever
    # and a merged blocker would never wake its crew. So an absent or expired
    # cache is refreshed IN the sweep — one bounded batched fetch per repo per
    # cycle (the same fetch the /deps route uses: on GitHub a batched GraphQL
    # walk, ~1 call per 100 open issues; on GitLab one bounded ``/links`` call
    # per open issue, up to ``gitlab_queries._MAX_LINKS_CALLS``), gated on there
    # being due items at all. A failed refresh keeps the
    # stale graph (or None), which per ``detect_unblocks`` never fires the
    # unlock — fail-closed, exactly like an unknown reading.
    deps = await asyncio.to_thread(partial(_read_or_refresh_deps, key, scope))

    # Pass 2 — fingerprint each due item, compare, then wake each crew ONCE.
    held: dict[str, list[tuple[str, dict[str, Any] | None]]] = {}
    identity: str | None = None
    for crew, item in due:
        crew_id = str(crew.get("id"))
        ikey = _item_key(crew_id, item.get("number"))
        entry = stored.get(ikey) if isinstance(stored.get(ikey), dict) else None
        prev = (entry or {}).get("fp") if isinstance((entry or {}).get("fp"), dict) else None
        try:
            fp = await asyncio.to_thread(partial(fingerprint_item, key, item, enriched, prev, deps))
        except Exception:
            # A per-item failure leaves its mark UNTOUCHED, so the change is still
            # pending next cycle rather than being silently consumed by the error.
            logger.warning(
                "issue-radar crew sweep failed for %s#%s",
                key.owner,
                item.get("number"),
                exc_info=True,
            )
            continue
        if fp.get("pr_new_commenters"):
            if identity is None:
                identity = await asyncio.to_thread(partial(_forge_identity, key))
            _mark_own_comments(fp, identity)
        signals = detect_unblocks(prev, fp)
        stored[ikey] = {"fp": fp, "checked_at": now}
        if not signals:
            continue
        held.setdefault(crew_id, []).append((ikey, entry))
        woken.setdefault(crew_id, []).extend(signals)
        reasons.setdefault(crew_id, []).append(f"#{item.get('number')} {', '.join(signals)}")

    stalls = await _stall_pass(state, key, crews_by_id, open_items, stored, now, scope, reasons, woken)
    results = await _settle_with_resume(state, key, crews_by_id, reasons, scope, plan)
    await _stall_commit(key, stalls, results, now, scope)
    if state is not None:
        # #446: a signal whose wake started no turn (the crew was mid-turn, the wake failed)
        # keeps the item's previous mark, so the next sweep finds the same change again.
        for crew_id, marks in held.items():
            if not results.get(crew_id):
                for ikey, old in marks:
                    if old is None:
                        stored.pop(ikey, None)
                    else:
                        stored[ikey] = old
    await asyncio.to_thread(partial(write_signals, key.owner, key.repo, stored, scope))
    return woken


async def _stall_pass(
    state: Any,
    key: provider.RepoKey,
    crews_by_id: dict[str, dict[str, Any]],
    open_items: list[tuple[str, dict[str, Any]]],
    stored: dict[str, Any],
    now: float,
    scope: Path | None,
    reasons: dict[str, list[str]],
    woken: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, list[tuple[str, int, str]]]] | None:
    """EE (#477): the stall check (:mod:`crew_stall`), after the signals and before the
    wake, so a stalled item rides the same one wake per crew. Adds its reasons to
    ``reasons`` and ``woken``; returns what :func:`_stall_commit` needs. A crew woken by a
    signal in this sweep gets no stall reason: that wake gives it its turn anyway."""
    if state is None or not hasattr(state, "get_slot"):
        return None
    from .crew_runtime_session import _slot_key as _crew_slot_key

    running: dict[str, bool] = {}
    for cid, crew in crews_by_id.items():
        slot = state.get_slot(_crew_slot_key(crew))
        running[cid] = bool(getattr(slot, "running", False)) if slot is not None else False
    try:
        st = await asyncio.to_thread(partial(_stall.read_stall, key.owner, key.repo, scope))
        stalls = _stall.detect(st, open_items, running, stored, now)
    except Exception:
        logger.warning("issue-radar: stall check failed", exc_info=True)
        return None
    stalls = {cid: found for cid, found in stalls.items() if cid not in reasons}
    # Every crew counts: a signal's wake that starts a turn is activity too (_stall_commit).
    for cid, why in _stall.reasons(stalls).items():
        woken.setdefault(cid, []).extend(_stall.SIGNAL for _ in why)
        reasons.setdefault(cid, []).extend(why)
    return st, stalls


async def _stall_commit(
    key: provider.RepoKey,
    pending: tuple[dict[str, Any], dict[str, list[tuple[str, int, str]]]] | None,
    results: dict[str, bool],
    now: float,
    scope: Path | None,
) -> None:
    """Write the stall state: the woken marks and the count only for wakes that started a turn."""
    if pending is None:
        return
    st, stalls = pending
    _stall.commit(st, stalls, results, now)
    _stall.turn_started(st, results, now)
    try:
        await asyncio.to_thread(partial(_stall.write_stall, key.owner, key.repo, st, scope))
    except OSError:
        logger.warning("issue-radar: could not write the stall checks", exc_info=True)


async def wake_on_resume(app: Any, key: provider.RepoKey, woken: set[str], root: Path | None = None) -> None:
    """EE (#166, #653): the pass Resume asked for ends here, after :func:`sweep_repo` for
    the same repository. A live crew the sweep did not wake gets a turn only when it holds
    an item in a working phase (:data:`crew_stall.WORKING_PHASES`): work a turn cut by
    Stop, Hard stop or an upgrade left half done. Its reason says so. A crew holding no
    such item gets no turn.

    Each such crew is recorded in ``crew-resume.json`` and woken; a wake that started no
    turn keeps its mark, so the next sweep pass (:func:`_settle_with_resume`) wakes it
    again until a turn starts. ``wake_crew`` refuses a crew this gateway does not run."""
    state = app.get("state") if hasattr(app, "get") else None
    if state is None:
        return
    scope = root if root is not None else store.provider_root(root=None, provider=key.provider, host=key.host)
    crews = await asyncio.to_thread(partial(crew_store.list_crews, key.owner, key.repo, scope))
    seen = await asyncio.to_thread(partial(crew_resume.read_pending, key.owner, key.repo, scope))
    pending = dict(seen)
    crews_by_id: dict[str, dict[str, Any]] = {}
    reasons: dict[str, list[str]] = {}
    for crew in crews:
        cid = str(crew.get("id"))
        if cid in woken or not is_live(crew):
            continue
        items = await asyncio.to_thread(
            partial(crew_store.list_work_items, key.owner, key.repo, cid, scope, open_only=True)
        )
        mark = crew_resume.held_working_item(items)
        if mark is None:
            continue
        pending[cid] = mark
        crews_by_id[cid] = crew
        reasons[cid] = [crew_resume.reason(mark)]
    # #654: merged into the file as it is now, so a mark written since the read stays.
    await asyncio.to_thread(partial(crew_resume.settle, key.owner, key.repo, seen, pending, scope))
    if not reasons:
        return
    results = await _wake_for(state, key, crews_by_id, reasons, scope)
    # Keep every mark the sweep left pending; drop only those whose resume wake just
    # started a turn. ``results`` names the freshly woken crews, so a crew still pending
    # from an earlier resume (not re-woken here) is preserved.
    await _clear_resume(key, scope, pending, pending, results)


async def _resume_reasons(
    key: provider.RepoKey,
    crews_by_id: dict[str, dict[str, Any]],
    scope: Path | None,
    reasons: dict[str, list[str]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """EE (#653): fold the pending resume wakes into ``reasons`` so they ride the sweep's
    one wake per crew. A mark whose crew is gone, or no longer holds a working-phase item,
    is dropped here (the half-done work it named is finished or now waits on someone else).
    Returns what was read and the pending set still owed, for :func:`_clear_resume` to
    settle after the wake.
    """
    pending = await asyncio.to_thread(partial(crew_resume.read_pending, key.owner, key.repo, scope))
    if not pending:
        return {}, {}
    kept: dict[str, dict[str, Any]] = {}
    for crew_id in list(pending):
        if crew_id not in crews_by_id:
            continue  # not a live crew this gateway runs: drop its mark
        items = await asyncio.to_thread(
            partial(crew_store.list_work_items, key.owner, key.repo, crew_id, scope, open_only=True)
        )
        mark = crew_resume.held_working_item(items)
        if mark is None:
            continue  # no working-phase item any more: nothing to resume it for
        if pending[crew_id].get("by"):
            mark["by"] = pending[crew_id]["by"]  # #654: the crew's own Resume keeps its words
        kept[crew_id] = mark
        reasons.setdefault(crew_id, []).append(crew_resume.reason(mark))
    return pending, kept


async def _clear_resume(
    key: provider.RepoKey,
    scope: Path | None,
    seen: dict[str, dict[str, Any]],
    pending: dict[str, dict[str, Any]],
    results: dict[str, bool],
) -> None:
    """EE (#653): a resume wake that started a turn is done; one that did not is kept, so
    the next sweep pass wakes the crew again (until a turn starts). Dropped marks (crew
    gone or no working-phase item) were already left out of ``pending`` by
    :func:`_resume_reasons`, and are removed from the file too.

    #654: settled against the file as it is now (``crew_resume.settle``): only a mark
    still as ``seen`` is replaced or removed, so a Resume during the pass is not lost."""
    remaining = {cid: mark for cid, mark in pending.items() if not results.get(cid)}
    try:
        await asyncio.to_thread(
            partial(crew_resume.settle, key.owner, key.repo, seen, remaining, scope)
        )
    except OSError:
        logger.warning("issue-radar: could not write the resume wakes", exc_info=True)


async def _settle_with_resume(
    state: Any,
    key: provider.RepoKey,
    crews_by_id: dict[str, dict[str, Any]],
    reasons: dict[str, list[str]],
    scope: Path | None,
    plan: dict[str, Any],
) -> dict[str, bool]:
    """:func:`_wake_and_settle`, with the pending resume wakes (#653) folded in before the
    wake and settled after it. Used at both of ``sweep_repo``'s wake sites so a held item
    the Resume wake could not start a turn for is re-woken on every later pass."""
    has_pending = await asyncio.to_thread(crew_resume.resume_path(key.owner, key.repo, scope).is_file)
    if not has_pending:
        # The common case (no stop/resume outstanding): no extra reads, no extra write.
        return await _wake_and_settle(state, key, crews_by_id, reasons, scope, plan)
    seen, pending = await _resume_reasons(key, crews_by_id, scope, reasons)
    results = await _wake_and_settle(state, key, crews_by_id, reasons, scope, plan)
    await _clear_resume(key, scope, seen, pending, results)
    return results


async def _wake_and_settle(
    state: Any,
    key: provider.RepoKey,
    crews_by_id: dict[str, dict[str, Any]],
    reasons: dict[str, list[str]],
    scope: Path | None,
    plan: dict[str, Any],
) -> dict[str, bool]:
    """Wake each crew once, then commit the new-work signals whose wake started a turn.
    Returns whether each crew's wake started a turn (:func:`_wake_for`).

    ``crew_answer_mentions`` is read again here, after every forge read of the sweep:
    an operator who turned it off while a mention scan was in flight has the scan's
    asks dropped before any turn starts, not answered once more.
    """
    if any(r.split(" ")[1:2] == [SIG_ASKED] for why in reasons.values() for r in why):
        settings = await asyncio.to_thread(
            partial(crew_store.read_settings, key.owner, key.repo, scope)
        )
        if settings.get("crew_answer_mentions") is not True:
            reasons = {
                cid: kept
                for cid, why in reasons.items()
                if (kept := [r for r in why if r.split(" ")[1:2] != [SIG_ASKED]])
            }
            if isinstance(plan.get("checks"), dict):
                # Saved now, so turning it back on before the next sweep replays none.
                plan["checks"]["mentions"] = {}
                await asyncio.to_thread(
                    partial(write_wake_checks, key.owner, key.repo, plan["checks"], scope)
                )
    # Asks are carried BEFORE the wake: the turn can be admitted before this returns.
    from .crew_runtime_session import _slot_key as _crew_slot_key

    asks = {
        cid: [r for r in why if r.split(" ")[1:2] == [SIG_ASKED]] for cid, why in reasons.items()
    }
    for cid, mine in asks.items():
        if mine and cid in crews_by_id:
            slot_key = _crew_slot_key(crews_by_id[cid])
            try:
                took = await asyncio.to_thread(
                    partial(_inflight.carry, key.owner, key.repo, scope, cid, slot_key, mine)
                )
            except OSError:
                # Not recorded as carried, so not carried: the asks stay pending.
                logger.warning("issue-radar: could not record carried asks", exc_info=True)
                took = []
            # An ask the in-flight file had no room for stays pending, out of this wake.
            asks[cid] = took
            if not (kept := [r for r in reasons[cid] if r not in mine or r in took]):
                reasons.pop(cid)
            else:
                reasons[cid] = kept
    results = await _wake_for(state, key, crews_by_id, reasons, scope)
    for cid, mine in asks.items():
        if mine and not results.get(cid):
            try:
                await asyncio.to_thread(
                    partial(_inflight.uncarry, key.owner, key.repo, scope, cid, mine)
                )
            except OSError:
                # The rows stay; past LAPSE_SECS the sweep hands them back to the queue.
                logger.warning("issue-radar: could not forget carried asks", exc_info=True)
    if plan:
        try:
            await settle_new_work(key, plan, results, scope, reasons)
        except Exception:
            logger.warning("issue-radar: recording new-work wakes failed", exc_info=True)
    return results


async def _wake_for(
    state: Any,
    key: provider.RepoKey,
    crews_by_id: dict[str, dict[str, Any]],
    reasons: dict[str, list[str]],
    scope: Path | None,
) -> dict[str, bool]:
    """ONE wake per crew, carrying every reason. Returns whether each STARTED a turn.

    Two items signalling in the same sweep is one turn's worth of work, and the second
    call would be dropped as mid-turn anyway — so the crew would have been told about
    only the first. A crew that was mid-turn (or whose wake failed) maps to ``False``,
    which is what makes :func:`settle_new_work` keep its signals for the next sweep.
    """
    results: dict[str, bool] = {}
    if state is None:
        return results
    for crew_id, why in reasons.items():
        results[crew_id] = False
        try:
            results[crew_id] = bool(
                await wake_crew(
                    state,
                    key.owner,
                    key.repo,
                    crews_by_id[crew_id],
                    "; ".join(why),
                    scope,
                    key,
                )
            )
        except Exception:  # pragma: no cover - defensive
            logger.warning("issue-radar: waking crew %s failed", crew_id, exc_info=True)
    return results


async def _enrich(key: provider.RepoKey, prs: list[int]) -> dict[int, dict[str, Any]]:
    """Check rollup + merge state for every watched PR in the repo, batched.

    Two GraphQL calls for the whole repo, not two per PR — and it is the only way
    to see CI at all: a check-run completing does not touch the PR record, so no
    ``updated_at`` anywhere reflects it.
    """
    client = provider.client_for(key)
    kwargs = provider.call_kwargs(key)
    rows = [{"number": n} for n in prs]
    try:
        enriched = await asyncio.to_thread(
            partial(client.enrich_pulls_by_number, key.owner, key.repo, rows, **kwargs)
        )
    except Exception:
        # Best-effort, like every other enrichment caller: an unknown rollup reads
        # as None, which `detect_unblocks` refuses to interpret as a CI change.
        logger.debug("issue-radar: crew sweep enrichment failed", exc_info=True)
        return {}
    out: dict[int, dict[str, Any]] = {}
    for row in enriched or []:
        num = row.get("number") if isinstance(row, dict) else None
        if isinstance(num, int):
            out[num] = row
    return out


#: Owner modules, lowest layer first: the first holder of a name answers its reads.
_OWNERS = (
    "kirocrew_ee.issue_radar.backend.crew_runtime_prompt",
    "kirocrew_ee.issue_radar.backend.crew_runtime_session",
    "kirocrew_ee.issue_radar.backend.crew_runtime_supervision",
)
for _owner in _OWNERS:
    _importlib.import_module(_owner)
#: Name the facade serves but does not bind -> the owner that answers a read of it.
_EXPORTS: dict[str, str] = {}
_EXPORTS.update(_facade_mirror.install(_sys.modules[__name__], _OWNERS, excluded=()).served)
_sys.modules[__name__].__class__ = _facade_mirror.MirroredModule
#: What a star import binds: every public name of the unsplit module's namespace.
__all__ = sorted(n for n in set(globals()) | set(_EXPORTS) if not n.startswith("_"))

if TYPE_CHECKING:  # every owner-defined name in _EXPORTS, for type checkers and IDEs
    from kirocrew_ee.issue_radar.backend.crew_runtime_prompt import (  # noqa: F401
        _BRIEF_PATH,
        BRIEF_SENTINEL,
        CLAIM_LABEL,
        _assemble_turn_prompt,
        _brief_cache,
        _merge_rule,
        brief_is_present,
        brief_text,
        build_snapshot,
        compose_nudge,
        compose_turn_prompt,
        compose_turn_prompt_async,
        may_arm_auto_merge,
        never_block,
        vocabulary,
        writable_labels,
    )
    from kirocrew_ee.issue_radar.backend.crew_runtime_session import (  # noqa: F401
        _ADMISSION_HOOK,
        _GRANTS,
        _HAS_SECURITY,
        APP_NAME,
        DEFAULT_IDLE_SECS,
        crew_idle_secs,
        GRANT_SOURCE,
        NO_PERMIT_CARD,
        TRUST_TTL_SECS,
        _apply_turn_model,
        _autonudge_instance,
        _call_if_present,
        _capped_run_chat,
        _current_crew,
        _grant_name,
        _hold_grant,
        _record_model_hold,
        _rehydrate,
        _slot_key,
        _slot_title,
        _tell_admission,
        _turn_model_items,
        autoapprove_scope,
        dispatch_crew_turn,
        ensure_crew_session,
        launch_crew,
        release_grant,
        release_slot_grant,
        stop_sentinel_path,
        sync_trust,
    )
    from kirocrew_ee.issue_radar.backend.crew_runtime_supervision import (  # noqa: F401
        _CREW_SLOT_PREFIX,
        _STAND_DOWN_REASONS,
        DISMISSED_PAUSE_REASON,
        STOOD_DOWN_PAUSE_REASON,
        _crew_for_slot_key,
        _disabling,
        _is_crew_slot_key,
        _lookup_scopes,
        _note_revocation,
        _on_slot_close_undone,
        _on_slot_closed,
        _pause_stood_down_crew,
        _reconcile_trust,
        _retire_stood_down_loop,
        _revoke_generation,
        _stood_down,
        _trust_inputs,
        _wake_crew_body,
        install_app_disable_hook,
        install_slot_close_hook,
        on_app_disabled,
        NUDGE_CREW_FIELDS,
        NUDGE_SETTINGS_FIELDS,
        nudge_changed,
        refresh_crew_loop_message,
        refresh_repo_loop_messages,
        revoke_crew_execution,
        revoke_crew_grants,
        suspend_crews,
    )

if TYPE_CHECKING:  # names it serves from outside the owner family, from their homes
    from kiro_crew.apps import (  # noqa: F401
        teardown,
    )
    from kirocrew_ee.issue_radar.backend import (  # noqa: F401
        crew_model,
    )
    from kiro_crew.apps.teardown import (  # noqa: F401
        register_slot_close_hook,
        register_slot_close_undo_hook,
    )
    from kiro_crew.apps.worker_auto_approve import (  # noqa: F401
        WorkerAutoApprove,
    )
    from kiro_crew.autonudge_service.model import (  # noqa: F401
        CONSECUTIVE_FAILURE_REASON,
        SESSION_START_FAILURE_REASON,
    )
    from kiro_crew.dashboard.chat_persistence import (  # noqa: F401
        rehydrate_slot_from_history_async,
    )
    from kiro_crew.dashboard.chat_runner import (  # noqa: F401
        _run_chat,
    )
    from kiro_crew.dashboard.chat_utils import (  # noqa: F401
        slot_history_key,
    )
    from kiro_crew.security import (  # noqa: F401
        redact_credentials,
        redact_exfiltration_urls,
    )

"""The per-item GitHub reads behind the detail pane.

One issue's detail and a reference summary, the issue and PR timeline, the
blocked-by dependency graph, and the crew claim read back off an issue. Callers
reach every name here through :mod:`kirocrew_ee.issue_radar.backend.github_client`.
"""

from __future__ import annotations

import base64
import json
from typing import Any

from . import _ai_review, github_normalization, github_queries
from .github_client_cli import (
    GH_PAGINATE_TIMEOUT_SEC,
    GH_TIMEOUT_SEC,
    GhCliError,
    _gh_run,
    _run_gh_api,
    _stderr_tail,
)

# ── single-issue detail + timeline (powers the detail pane) ──────────────────

# Shaped so the detail pane can render everything the list view omits — body,
# state_reason, author_association, closed_at/closed_by, locked, per-label
# colour, assignees, milestone, and the full reaction breakdown — in one call.
_ISSUE_DETAIL_JQ = (
    '{number: .number, title: .title, body: (.body // ""), state: .state, '
    "state_reason: .state_reason, url: .html_url, author: (.user.login // null), "
    "author_association: (.author_association // null), created_at: .created_at, "
    "updated_at: .updated_at, closed_at: .closed_at, closed_by: (.closed_by.login // null), "
    "comments: .comments, locked: .locked, "
    'labels: [.labels[] | {name: .name, color: .color, description: (.description // "")}], '
    "assignees: [.assignees[].login], "
    "milestone: (if .milestone then {title: .milestone.title, state: .milestone.state, "
    "due_on: .milestone.due_on} else null end), "
    'reactions: (if .reactions then {total: .reactions.total_count, plus1: .reactions["+1"], '
    'minus1: .reactions["-1"], laugh: .reactions.laugh, hooray: .reactions.hooray, '
    "confused: .reactions.confused, heart: .reactions.heart, rocket: .reactions.rocket, "
    "eyes: .reactions.eyes} else null end)}"
)


def get_issue_detail(
    owner: str, repo: str, number: int, *, timeout: float = GH_TIMEOUT_SEC
) -> dict:
    """Full detail for one issue via ``gh api repos/{o}/{r}/issues/{n}``.

    Returns the richer field set the detail pane needs but the list view omits
    (see ``_ISSUE_DETAIL_JQ``). ``number`` is coerced to ``int`` before it ever
    reaches the argv, so it cannot inject path segments. Uses the same
    single-object subprocess pattern as ``verify_repo_access`` (one compact JSON
    object on stdout) rather than the JSONL ``_run_gh_api`` path.
    """
    argv = [
        "gh",
        "api",
        f"repos/{owner}/{repo}/issues/{int(number)}",
        "--jq",
        _ISSUE_DETAIL_JQ,
    ]
    proc = _gh_run(argv, timeout=timeout)

    if proc.returncode != 0:
        tail = _stderr_tail(proc)
        raise GhCliError(
            f"could not read {owner}/{repo}#{int(number)} (exit {proc.returncode}): {tail}"
        )

    try:
        detail = json.loads(proc.stdout.strip())
    except json.JSONDecodeError as exc:
        raise GhCliError(f"gh returned unexpected output for {owner}/{repo}#{int(number)}") from exc
    # #661: the pull requests GitHub says close this issue, the code host's own link
    # (GraphQL closedByPullRequestsReferences), not the mentions in "Linked".
    detail["closing_prs"] = _closed_by(owner, repo, number, timeout=timeout,
                                       closed=str(detail.get("state") or "").lower() == "closed")
    return detail


_CLOSED_BY_QUERY = (
    "query($owner:String!,$repo:String!,$n:Int!){repository(owner:$owner,name:$repo)"
    "{issue(number:$n){closedByPullRequestsReferences(first:50,includeClosedPrs:true)"
    "{nodes{number state url "
    "commits(last:1){nodes{commit{statusCheckRollup{contexts(first:100){nodes{"
    "__typename ... on CheckRun{name conclusion status "
    "checkSuite{app{slug} workflowRun{file{path}}}}"
    "}}}}}}}}}}}"
)

#: #661 (claude's security review): on GitHub a check is the factory's own only when
#: it is a GitHub Actions run of the factory's workflow file — matching the merger
#: (``factory-merger.py`` ``DEFAULT_APP`` / ``FACTORY_WORKFLOW``). A pull request can
#: add another workflow, or a commit status, with a job of a configured name, so the
#: name alone is not enough and a commit status (author-settable) is not counted.
_GH_FACTORY_APP = "github-actions"
_GH_FACTORY_WORKFLOW = ".github/workflows/factory.yml"


def _ai_review_verdict(node: dict, allowed: frozenset[str]) -> str | None:
    """#661: the factory AI review's overall verdict on a closing PR's head commit
    (Expected point 2) — ``"block"`` if a configured review check failed, ``"running"``
    if one is still going, ``"pass"`` if they all passed, ``None`` when the head carries
    no such check.

    A check counts only when it is one of the repository's configured
    ``ai-review-<model>`` jobs (*allowed*) AND it is a GitHub Actions run of the
    factory's own workflow file — the same trust the merger applies (claude's security
    review of !693): an author can add a workflow job or a commit status of a configured
    name, so the name alone is not enough, and a commit status is never counted. GitHub
    has no script-vs-infra split on a check conclusion, so a FAILURE is a BLOCK."""
    if not allowed:
        return None
    try:
        commit = (node["commits"]["nodes"] or [{}])[0].get("commit") or {}
        rollup = commit.get("statusCheckRollup") or {}
        contexts = (rollup.get("contexts") or {}).get("nodes") or []
    except (KeyError, TypeError, IndexError, AttributeError):
        return None
    verdicts: list[str] = []
    for c in contexts:
        if not isinstance(c, dict) or c.get("__typename") != "CheckRun":
            continue  # a StatusContext (commit status) is author-settable: never counted
        if str(c.get("name") or "") not in allowed:
            continue
        suite = c.get("checkSuite") or {}
        app = (suite.get("app") or {}).get("slug")
        path = ((suite.get("workflowRun") or {}).get("file") or {}).get("path")
        if app != _GH_FACTORY_APP or path != _GH_FACTORY_WORKFLOW:
            continue  # not the factory's own workflow run: an author could have added it
        if c.get("status") != "COMPLETED":
            verdicts.append("running")
        elif c.get("conclusion") == "SUCCESS":
            verdicts.append("pass")
        elif c.get("conclusion") == "FAILURE":
            verdicts.append("block")
        # Any other conclusion (neutral, cancelled, skipped) carries no verdict.
    return _ai_review.verdict_from_jobs(verdicts)


def _factory_yml_text(owner: str, repo: str, *, timeout: float = GH_TIMEOUT_SEC) -> str:
    """The repository's ``factory.yml`` on its default branch, or ``""`` when it has
    none or cannot be read. The contents API answers the default branch when no ref is
    given — the trusted ref: a pull request cannot change ``review.models`` there
    without approval."""
    argv = ["gh", "api", f"repos/{owner}/{repo}/contents/factory.yml"]
    try:
        proc = _gh_run(argv, timeout=timeout)
        if proc.returncode != 0:
            return ""
        got = json.loads((proc.stdout or "").strip() or "{}")
    except (GhCliError, json.JSONDecodeError, OSError):
        return ""
    if not isinstance(got, dict) or str(got.get("encoding") or "") != "base64":
        return ""
    try:
        return base64.b64decode(got.get("content") or "").decode("utf-8", "replace")
    except (ValueError, TypeError):
        return ""


def _configured_review_jobs(owner: str, repo: str, *, timeout: float = GH_TIMEOUT_SEC) -> frozenset[str]:
    """The ``ai-review-<model>`` job names this repository's ``factory.yml`` configures,
    cached. Empty when there is no factory config — the verdict is then omitted."""
    return _ai_review.cached_review_jobs(
        (owner, repo, ""),
        lambda: _factory_yml_text(owner, repo, timeout=timeout),
    )


_PR_FIELDS = (
    "number state url repository{nameWithOwner} "
    "commits(last:1){nodes{commit{statusCheckRollup{contexts(first:100){nodes{"
    "__typename ... on CheckRun{name conclusion status "
    "checkSuite{app{slug} workflowRun{file{path}}}}"
    "}}}}}}"
)

#: #751: GitHub links a closing reference only for a pull request into the default branch. The
#: factory's merger closes the issue of a pull request into any other branch itself
#: (``close_fixed`` in ``merger/factory-merger.py``), so closedByPullRequestsReferences is empty
#: there. The issue's timeline still holds the pull request that closed it (a ClosedEvent's
#: ``closer``), or the pull requests that name it (CrossReferencedEvent) with their body.
_CLOSED_TIMELINE_QUERY = (
    "query($owner:String!,$repo:String!,$n:Int!){repository(owner:$owner,name:$repo)"
    "{issue(number:$n){timelineItems(itemTypes:[CLOSED_EVENT,CROSS_REFERENCED_EVENT],last:100)"
    "{nodes{__typename "
    "... on ClosedEvent{closer{__typename ... on PullRequest{" + _PR_FIELDS + "}}} "
    "... on CrossReferencedEvent{source{__typename ... on PullRequest{body " + _PR_FIELDS + "}}}"
    "}}}}}"
)


def _gh_nodes(query: str, jq: str, owner: str, repo: str, number: int, *, timeout: float) -> list[dict] | None:
    """The nodes one GraphQL *query* answers at *jq*; ``None`` when the call or its answer fails."""
    argv = [
        "gh", "api", "graphql",
        "-f", f"query={query}",
        "-f", f"owner={owner}", "-f", f"repo={repo}", "-F", f"n={int(number)}",
        "--jq", jq,
    ]
    try:
        proc = _gh_run(argv, timeout=timeout)
        if proc.returncode != 0:
            return None
        nodes = json.loads((proc.stdout or "").strip() or "[]")
    except (GhCliError, json.JSONDecodeError, OSError):
        return None
    return nodes if isinstance(nodes, list) else None


def _closed_by_timeline(owner: str, repo: str, number: int, *, timeout: float) -> list[dict]:
    """#751: the pull requests of this repository that closed the issue by its timeline: the
    ClosedEvent's ``closer``, else every merged pull request whose closing line names the issue
    (``Fixes #N``, read as the merger reads it). Newest first is not promised; one per number."""
    from .route_view import fixes_issues  # lazy: route_view pulls the route modules

    events = _gh_nodes(_CLOSED_TIMELINE_QUERY, ".data.repository.issue.timelineItems.nodes",
                       owner, repo, number, timeout=timeout) or []
    own = f"{owner}/{repo}".lower()

    def ours(pr: Any) -> bool:
        return (isinstance(pr, dict) and pr.get("__typename") == "PullRequest"
                and isinstance(pr.get("number"), int) and not isinstance(pr.get("number"), bool)
                and str(((pr.get("repository") or {}).get("nameWithOwner")) or "").lower() == own)

    closers = [e.get("closer") for e in events
               if isinstance(e, dict) and e.get("__typename") == "ClosedEvent" and ours(e.get("closer"))]
    if not closers:
        closers = [e.get("source") for e in events
                   if isinstance(e, dict) and e.get("__typename") == "CrossReferencedEvent" and ours(e.get("source"))
                   and str(e["source"].get("state") or "").upper() == "MERGED"
                   and int(number) in fixes_issues(str(e["source"].get("body") or ""))]
    seen: set[int] = set()
    out = []
    for pr in closers:
        if pr["number"] not in seen:
            seen.add(pr["number"])
            out.append({k: v for k, v in pr.items() if k not in ("body", "__typename", "repository")})
    return out


def _closed_by(owner: str, repo: str, number: int, *, timeout: float = GH_TIMEOUT_SEC,
               closed: bool = False) -> list[dict]:
    """#661: ``[{"number","state","merged","ai_review"}]`` for the PRs GitHub says close this issue
    (closedByPullRequestsReferences). ``ai_review`` is the factory AI review verdict on the PR's head
    (Expected point 2), read inline from the same commit's check rollup and only from the jobs the
    repository's factory configured. Best-effort: any failure leaves the issue without the line, or a
    single ref without its ``ai_review``.

    #751: for a *closed* issue with no closing reference (a pull request into a branch other than
    the default one, whose issue the merger closed), the pull requests its timeline says closed it."""
    nodes = _gh_nodes(_CLOSED_BY_QUERY, ".data.repository.issue.closedByPullRequestsReferences.nodes",
                      owner, repo, number, timeout=timeout)
    if nodes is None:
        return []
    nodes = [r for r in nodes
             if isinstance(r, dict) and isinstance(r.get("number"), int) and not isinstance(r.get("number"), bool)]
    if not nodes and closed:
        nodes = _closed_by_timeline(owner, repo, number, timeout=timeout)
    allowed = _configured_review_jobs(owner, repo, timeout=timeout) if nodes else frozenset()
    out = []
    for r in nodes:
        st = str(r.get("state") or "").lower()
        ref = {"number": r["number"], "state": st, "merged": st == "merged", "url": r.get("url")}
        verdict = _ai_review_verdict(r, allowed)
        if verdict:
            ref["ai_review"] = {"verdict": verdict}
        out.append(ref)
    return out


# One issue/PR reduced to what a REFERENCE preview needs: the identity, who
# opened it, when, and its lifecycle. Deliberately excludes body/labels/timeline —
# this backs a hover card and a kind lookup, so it must stay a single cheap call.
# ``is_pr`` comes from the ``pull_request`` key the issues endpoint adds for a PR,
# which is also the only way to tell an issue number from a PR number: GitHub's
# ``/issues/{n}`` URL silently redirects to ``/pull/{n}``, so a plain "#123" (or an
# ``/issues/123`` link) can be either.
_REF_SUMMARY_JQ = (
    "{number: .number, title: .title, state: .state, "
    "state_reason: .state_reason, url: .html_url, author: (.user.login // null), "
    "author_association: (.author_association // null), created_at: .created_at, "
    "updated_at: .updated_at, closed_at: .closed_at, comments: .comments, "
    "is_pr: (.pull_request != null), draft: (.draft // false), "
    "merged_at: (.pull_request.merged_at // null), "
    "labels: [.labels[] | {name: .name, color: .color}]}"
)


def get_ref_summary(owner: str, repo: str, number: int, *, timeout: float = GH_TIMEOUT_SEC) -> dict:
    """Compact summary of one issue OR pull request via ``gh api
    repos/{o}/{r}/issues/{n}`` (the issues endpoint answers for both).

    Backs the reference hover card and the issue-vs-PR resolution for a bare
    ``#123``. One request, no timeline, no diff — see ``_REF_SUMMARY_JQ``.
    ``number`` is coerced to ``int`` before it reaches the argv, so it cannot
    inject path segments.
    """
    argv = [
        "gh",
        "api",
        f"repos/{owner}/{repo}/issues/{int(number)}",
        "--jq",
        _REF_SUMMARY_JQ,
    ]
    proc = _gh_run(argv, timeout=timeout)

    if proc.returncode != 0:
        tail = _stderr_tail(proc)
        raise GhCliError(
            f"could not read {owner}/{repo}#{int(number)} (exit {proc.returncode}): {tail}"
        )

    try:
        return json.loads(proc.stdout.strip())
    except json.JSONDecodeError as exc:
        raise GhCliError(f"gh returned unexpected output for {owner}/{repo}#{int(number)}") from exc


def _norm_reactions(r: dict | None) -> dict | None:
    """Normalize a GitHub reactions object; ``None`` when there are none (so the
    UI only renders a reactions strip when it carries signal)."""
    return github_normalization.norm_reactions(r)


def _actor_login(ev: dict) -> str | None:
    return github_normalization.actor_login(ev)


def _normalize_timeline_event(ev: dict) -> dict | None:
    """Map one raw GitHub timeline event to the compact uniform shape the UI
    renders, or ``None`` to drop it.

    GitHub emits ~30 event types; only the ones that matter for triage are kept
    (comments, label/assignee/milestone changes, close/reopen/rename, and
    cross-references from other issues/PRs). The rest — subscribed, mentioned,
    review_requested, head_ref_*, and similar bookkeeping — are noise here and
    are dropped.
    """
    return github_normalization.normalize_timeline_event(
        ev,
        reaction_normalizer=_norm_reactions,
        actor_reader=_actor_login,
    )


def list_issue_timeline(
    owner: str, repo: str, number: int, *, timeout: float = GH_PAGINATE_TIMEOUT_SEC
) -> list[dict]:
    """Normalized, chronological timeline for one issue.

    Loads the FULL timeline (``--paginate``): a heavily-discussed issue can have
    hundreds of events, and a triage view should see all of them (same
    "load everything for open items" principle as ``list_open_issues``). Raw
    events are normalized to a compact uniform shape, noise is dropped, and the
    result is sorted oldest->newest so the pane reads like the GitHub thread.
    """
    path = f"repos/{owner}/{repo}/issues/{int(number)}/timeline?per_page=100"
    raw = _run_gh_api(path, ".[]", timeout=timeout, paginate=True)
    events = [e for e in (_normalize_timeline_event(ev) for ev in raw) if e is not None]
    events.sort(key=lambda e: e.get("created_at") or "")
    return events


# Inline review comments live on their own endpoint: the issues TIMELINE does not
# carry them, so a PR read purely from the timeline is missing exactly the
# comments that carry the review's substance ("this retry is unbounded" attached
# to the line it is about).
_PR_REVIEW_COMMENT_JQ = (
    # The endpoint answers a top-level ARRAY, so the projection is per element —
    # without the `.[] |` gh fails with "expected an object but got: array".
    '.[] | {kind: "review_comment", id: (.id // null), actor: (.user.login // null), '
    # The reply handle: GitHub threads replies under the thread's FIRST comment, and
    # every reply carries that root's id in ``in_reply_to_id``, so the root is the
    # one id a reply can be posted against.
    "thread_id: ((.in_reply_to_id // .id // null) | if . == null then null else tostring end), "
    'created_at: .created_at, body: (.body // ""), '
    "author_association: (.author_association // null), "
    "path: (.path // null), line: (.line // .original_line // null), "
    "url: (.html_url // null)}"
)


def list_pr_review_comments(
    owner: str, repo: str, number: int, *, timeout: float = GH_PAGINATE_TIMEOUT_SEC
) -> list[dict]:
    """Normalized INLINE (code-anchored) review comments for one PR.

    Same normalized shape as the timeline events so the two can be merged and
    sorted together; ``kind`` is ``review_comment`` and the row carries the file
    path + line it is anchored to. Paginated, like the timeline.
    """
    path = f"repos/{owner}/{repo}/pulls/{int(number)}/comments?per_page=100"
    rows = _run_gh_api(path, _PR_REVIEW_COMMENT_JQ, timeout=timeout, paginate=True)
    return [r for r in rows if isinstance(r, dict)]


def _is_absent_or_forbidden(exc: GhCliError) -> bool:
    """Whether a `gh` failure means "this surface does not exist for you" (404 /
    403) as opposed to a TRANSIENT or recoverable failure (timeout, network, rate
    limit, expired credentials).

    The distinction decides whether a partial result may be treated as complete:
    a permanently unavailable endpoint can be skipped, but swallowing a timeout
    would cache a truncated conversation as if it were the whole thing.

    401 is deliberately NOT here. It means the session needs re-authenticating, so
    every other call is about to fail too — treating it as "endpoint absent" would
    quietly cache half a conversation, or a check list missing whichever surface
    the expiry happened to hit.
    """
    text = str(exc)
    return any(code in text for code in ("HTTP 404", "HTTP 403"))


def list_pr_timeline(
    owner: str, repo: str, number: int, *, timeout: float = GH_PAGINATE_TIMEOUT_SEC
) -> list[dict]:
    """The full PR conversation: issue timeline PLUS inline review comments,
    merged and sorted oldest->newest.

    A PR's review substance is split across two endpoints; reading only the
    timeline drops every code-anchored objection, which would leave both the
    detail pane and the AI summary claiming a quieter review than actually
    happened. Only a 404/403/401 on the inline endpoint is tolerated (that repo
    or token genuinely cannot serve it); a transient failure is raised, because
    the caller CACHES this list and a swallowed timeout would persist a partial
    conversation as complete.
    """
    events = list_issue_timeline(owner, repo, number, timeout=timeout)
    try:
        events.extend(list_pr_review_comments(owner, repo, number, timeout=timeout))
    except GhCliError as exc:
        if not _is_absent_or_forbidden(exc):
            raise
        # Endpoint unavailable for this repo/token; _gh_run already emitted an SEL
        # event for the failed call.
    events.sort(key=lambda e: e.get("created_at") or "")
    return events


# ── dependency edges (blocked-by / blocking graph) ───────────────────────────
#
# Two sources feed the graph, tagged by provenance:
#   • NATIVE — GitHub's issue-dependencies API. One call per open
#     issue reads its blocked_by set; a blocker of issue N is an edge
#     ``{blocked: N, blocker: B}``. The endpoint is young, so a repo/token/GHES
#     that has not enabled it answers 404/410 — handled as ZERO native edges for
#     that issue, never as a hard failure (same tolerance as the inline
#     review-comment endpoint above).
#   • INFERRED — the timeline cross-references we already normalize
#     (``_normalize_timeline_event`` → ``cross-referenced``). A same-repo item
#     that references issue N is read as a candidate blocker of N. Inferred edges
#     never write back to GitHub and lose to a native duplicate downstream (the
#     store's ``_normalize_deps`` does the native-wins dedup).
#
# ``nodes`` is populated from data the caller already has (the issues/pulls list
# caches) plus a bounded ``get_ref_summary`` fallback for any number that appears
# in an edge but is not in those caches (a closed/cross-repo-but-same-owner item
# a still-open issue references). Same-repo only — a cross-repo reference is
# dropped, per the M1 non-goal.

# The dependencies API answers a list of issue objects; only the number, state,
# title and PR-ness are needed to both draw the edge and seed the node.
_DEP_ISSUE_JQ = github_queries.DEP_ISSUE_JQ


def _dep_node_kind(is_pr: bool) -> str:
    return github_normalization.dep_node_kind(is_pr)


def _dep_node_state(state: Any, merged_at: Any = None) -> str:
    """Normalize a node's lifecycle to ``open`` / ``closed`` / ``merged``.

    A PR that GitHub reports as ``closed`` but carries a ``merged_at`` is shown as
    ``merged`` — the auto-unlock semantics turn on merged-vs-closed, and the graph
    view colours by it — while everything else collapses to open/closed."""
    return github_normalization.dep_node_state(state, merged_at)


def _is_deps_feature_absent(exc: GhCliError) -> bool:
    """Whether a dependencies-endpoint failure means the FEATURE is absent (404 on
    a host/plan without native dependencies, 410 gone) — the only case an empty
    native edge list is the truth.

    Deliberately narrower than ``_is_absent_or_forbidden``: a 403 here is a
    permission/rate signal, not absence. These reads run only for a repo whose
    open-issues list was just fetched successfully, so revoked access surfaces
    on that call first; a 403 that reaches this point must PROPAGATE — swallowing
    it would let a refresh overwrite the cached graph with a wrong-empty one and
    fire a false unlock (blocker count 1 -> 0) for every dependent item.
    """
    return github_queries.is_deps_feature_absent(exc)


def list_issue_blocked_by(
    owner: str, repo: str, number: int, *, timeout: float = GH_TIMEOUT_SEC
) -> list[dict]:
    """Native blockers of ONE issue via
    ``gh api repos/{o}/{r}/issues/{n}/dependencies/blocked_by``.

    Returns the compact ``_DEP_ISSUE_JQ`` shape for each blocker. A 404/410 (the
    dependencies feature is not available for this repo/token/host) is tolerated
    as an empty list rather than raised, so a repo that never adopted native
    dependencies still gets its inferred graph. ``number`` is coerced to ``int``
    before it reaches the path so it cannot inject segments.
    """
    return github_queries.list_issue_blocked_by(
        owner,
        repo,
        number,
        timeout=timeout,
        run_api=_run_gh_api,
        absent_classifier=_is_deps_feature_absent,
    )


def _inferred_blockers_from_timeline(
    owner: str, repo: str, number: int, *, timeout: float
) -> list[dict]:
    """Same-repo items that cross-reference issue ``number``, read as candidate
    blockers of it.

    A ``cross-referenced`` timeline event on issue N records that some other item
    mentions N; we treat that other item as a potential blocker of N. Cross-repo
    sources carry a full URL to a different repo — those are dropped (M1 is
    same-repo only). Returns the compact node shape so the caller can seed
    ``nodes`` without a second read.
    """
    return github_queries.inferred_blockers_from_timeline(
        owner,
        repo,
        number,
        timeout=timeout,
        timeline_loader=list_issue_timeline,
        absent_classifier=_is_deps_feature_absent,
        event_filter=_inferred_blockers_from_events,
    )


def _inferred_blockers_from_events(
    events: list[dict], owner: str, repo: str, number: int
) -> list[dict]:
    """The shared filter both timeline sources feed: keep same-repo
    cross-reference sources, drop self-references and anything whose URL does not
    name THIS owner/repo (an empty URL is dropped rather than assumed local, so a
    cross-repo edge can never sneak in via a missing field)."""
    return github_queries.inferred_blockers_from_events(events, owner, repo, number)


def _batch_dependency_graph(
    owner: str, repo: str, *, timeout: float = GH_TIMEOUT_SEC
) -> dict[int, dict] | None:
    """Read native and inferred dependency inputs in one bounded GraphQL walk."""
    return github_queries.batch_dependency_graph(
        owner,
        repo,
        timeout=timeout,
        gh_run=_gh_run,
    )


def fetch_dependency_edges(
    owner: str,
    repo: str,
    open_issues: list[dict],
    node_hints: dict[int, dict] | None = None,
    *,
    timeout: float = GH_TIMEOUT_SEC,
) -> tuple[list[dict], dict[str, dict]]:
    """Build normalized dependency edges and nodes for the open issue set."""
    return github_queries.fetch_dependency_edges(
        owner,
        repo,
        open_issues,
        node_hints,
        timeout=timeout,
        batch_loader=_batch_dependency_graph,
        blockers_loader=list_issue_blocked_by,
        inferred_loader=_inferred_blockers_from_timeline,
        event_filter=_inferred_blockers_from_events,
        ref_loader=get_ref_summary,
        node_kind=_dep_node_kind,
        node_state=_dep_node_state,
    )


# ── crew claim protocol (reading a claim back off the issue) ──────────────────
#
# A crew's claim on an issue lives in a COMMENT, not in a label and not only in
# Kiro Crew's own store: the comment is the authority, so the claim survives a
# gateway restart, is visible to a human reading the issue on GitHub, and is
# readable by a crew running in a different process. The `crew:` labels are a
# cheap index over it, never the source of truth.
#
# The machine-readable half is an HTML comment at the end of that body:
#
#   <!-- kirocrew-crew id=c_7f3a phase=implementing pr=2271 updated=2026-08-08T20:44:12Z -->
#
# HTML so GitHub renders nothing, and parsed instead of the prose so a crew can
# rewrite its progress notes freely without breaking the protocol.
#
# Everything below is PURE — it takes rows already normalized by
# ``_normalize_timeline_event`` and spawns no process. It lives here rather than in
# the store because the rows are this module's shape and the marker's dependency on
# a comment's ``id``/``updated_at`` is this module's contract.


def _parse_crew_marker(body: str) -> dict | None:
    """The crew payload parsed out of ONE comment body, or ``None`` if it has none.

    Returns ``{crew_id, phase, pr, updated}``. ``pr`` is an int or ``None``;
    ``updated`` is the validated ISO-8601-``Z`` string or ``None`` (see
    :data:`github_normalization.CREW_CLAIM_ISO_Z_RE` — a malformed stamp is
    unparseable, NOT fresh).

    The FIRST marker in a body wins. A body carrying two is malformed either way,
    and first-wins at least makes which one is honoured deterministic rather than
    dependent on how the prose was assembled.
    """
    return github_normalization.parse_crew_marker(body)


def find_crew_claim(timeline_rows: list[dict], crew_id: str = "") -> list[dict]:
    """Crew claims found in a normalized issue timeline, oldest comment id FIRST.

    Takes the output of :func:`list_issue_timeline` and returns one
    ``{comment_id, crew_id, phase, pr, updated, actor, created_at}`` entry per
    comment carrying a crew marker. A row with no marker is skipped, and so is any
    row that is not a ``comment``: a ``review_comment`` lives at a DIFFERENT
    endpoint (``pulls/comments/{id}``), so treating one as a claim would hand
    :func:`update_issue_comment` an id it cannot address.

    ``crew_id`` filters to one crew's own claims — the "where is MY comment so I can
    PATCH it" read. A list is returned either way, so callers never branch on the
    return type; a single-claim caller takes ``[0]``. It is a list and not a single
    entry because a duplicated post (a retried comment) is a real state a crew must
    be able to SEE rather than have silently collapsed. The default ``""`` means
    unfiltered, so it never matches the id-less markers described below.

    **Ordering is part of the protocol, not presentation.** Collisions are resolved
    by "smallest comment id wins" — the crew that got there first keeps the claim and
    the other yields — so ascending comment id makes the winner ``[0]``. An entry
    whose comment id is unknown sorts LAST: it cannot demonstrate it was first, so it
    must not be able to win a collision, while still being visible as a claim.
    """
    return github_normalization.find_crew_claim(
        timeline_rows,
        crew_id,
        marker_parser=_parse_crew_marker,
    )


#: Marker phases that record something finished. Such a marker is history, never a
#: claim, and it is usually OLDER than the live claim that replaced it.
CLAIM_HISTORY_PHASES = frozenset({"resolved", "skipped", "yielded", "handed-back", "preempted"})


def claim_race(timeline_rows: list[dict], crew_id: str) -> str:
    """Who holds the issue, read from a fresh timeline, for crew *crew_id* (#174).

    ``"free"``: no live claim at all, so the crew may claim. ``"won"``: the crew's
    own claim is the earliest live one. ``"lost"``: another crew's live claim has a
    smaller comment id (or the crew has no claim of its own while another does), so
    the crew removes its own claim and writes nothing more on the issue.

    Only markers in a phase that is not history count. An unknown or empty phase
    counts as live: reading a claim wrongly as "not a claim" puts two crews on one
    issue, reading it wrongly as live costs one candidate. A claim with no comment
    id sorts last (:func:`find_crew_claim`), so it can never win against one that
    shows it was first.
    """
    live = [c for c in find_crew_claim(timeline_rows) if c["phase"] not in CLAIM_HISTORY_PHASES]
    if not live:
        return "free"
    return "won" if crew_id and live[0]["crew_id"] == crew_id else "lost"

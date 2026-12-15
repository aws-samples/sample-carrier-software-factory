"""The per-repo dependency-edge cache: the blocked-by / blocking graph.

Callers reach every name here through :mod:`kirocrew_ee.issue_radar.backend.store`.
"""

from __future__ import annotations

import contextlib
import json
import time
from pathlib import Path
from typing import Any

from kiro_crew import platform_compat
from kiro_crew.atomic_write import atomic_write, read_bytes_with_retry

from .store_repos import logger, repo_data_dir

# ── dependency-edge cache (blocked-by / blocking graph) ──────────────────────
#
# One document per repo holding the dependency DAG for its OPEN work items: the
# GitHub-native blocked-by edges plus the ones we infer from timeline
# cross-references. Schema-versioned exactly like ISSUES_CACHE_SCHEMA — a stale
# or missing stamp reads as a MISS (returns None) so the /deps route refetches
# with the current edge shape rather than serving a graph missing a field.
#
#   v1: {schema, fetched_at, edges:[{blocked, blocker, source}], nodes:{...}}
DEPS_CACHE_SCHEMA = 1

# How long a synced dependency graph is served before it is considered stale.
#
# This constant has TWO consumers with DIFFERENT needs, which is why it stays at
# ten minutes even though the /deps route alone would be happy with hours:
#
#   * the /deps route, which does not block a request on an expired cache (it
#     serves the stale graph and revalidates behind, refreshing in the
#     background), so for the route this TTL governs how often a BACKGROUND
#     rebuild fires and a long value would be harmless;
#   * crew_runtime._read_or_refresh_deps, the sweep that feeds SIG_DEP_UNBLOCKED.
#     For the sweep this TTL IS the freshness horizon on which a crew waiting for
#     its blocker to merge gets woken, so raising it directly delays that wake.
#
# Serve-stale already removes the ~11s stall a user could hit here, so there is
# nothing left to buy by stretching it -- and the cost would land on the sweep,
# not on the route that wanted it. Decoupling the two horizons (a long refresh
# interval for the route, a short one for the sweep) is a separate change.
DEPS_CACHE_TTL_SEC = 600.0

# Edge provenance. A native edge is one GitHub itself records via the
# dependencies API; an inferred edge is backfilled from a timeline
# cross-reference so the graph is useful in repos where nobody sets native
# dependencies. A native edge WINS over an inferred duplicate (see
# _normalize_deps).
DEP_SOURCE_NATIVE = "native"
DEP_SOURCE_INFERRED = "inferred"
# EE (#345): an arrow of a route in force (``route_judge``). It wins over both other
# sources for a pair: the person set that order. Route edges live in a file of their
# own (:func:`write_route_edges`), since the graph is rebuilt from the forge, and are
# laid over the graph on every read.
DEP_SOURCE_ROUTE = "route"
_DEP_SOURCES = (DEP_SOURCE_NATIVE, DEP_SOURCE_INFERRED, DEP_SOURCE_ROUTE)
#: Which source wins for one pair: the higher rank.
_DEP_RANK = {DEP_SOURCE_INFERRED: 0, DEP_SOURCE_NATIVE: 1, DEP_SOURCE_ROUTE: 2}


def deps_cache_path(owner: str, repo: str, root: Path | None = None) -> Path:
    return repo_data_dir(owner, repo, root) / "deps-cache.json"


@contextlib.contextmanager
def _deps_cache_lock(owner: str, repo: str, root: Path | None = None):
    """Serialize writers of ONE repo's deps cache across threads AND processes.

    Two independent producers rebuild this graph — the ``/deps`` route and the
    crew sweep's ``_read_or_refresh_deps``. The sweep's write runs on a worker
    thread (``asyncio.to_thread``) and never takes the route's per-repo asyncio
    mutex, so that mutex cannot order the two. ``atomic_write`` prevents a
    torn file but not a lost update: the compare-and-set in
    :func:`write_deps_cache` must read the stored stamp and write under one lock,
    or two writers could both read the pre-existing stamp, both decide they are
    newer, and the LOSER would still land last. Same discipline as
    :func:`issues_cache_lock` / :func:`labels_cache_lock` / ``_tagging_cache_lock``.
    """
    path = deps_cache_path(owner, repo, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(".json.lock")
    lock_path.touch(mode=0o600, exist_ok=True)
    with open(lock_path, "r+") as fd:
        with platform_compat.file_lock(fd.fileno(), exclusive=True):
            yield


def _normalize_deps(edges: Any, nodes: Any) -> tuple[list[dict], dict[str, dict]]:
    """Coerce a raw deps payload to ``(edges, nodes)`` in the stored shape.

    Deliberately tolerant: a partially-written or hand-edited document should
    degrade to a smaller graph, never break the /deps route. Edges are
    deduplicated on the ``(blocked, blocker)`` pair with a NATIVE edge winning
    over an inferred duplicate (a self-edge, or one with a non-positive number,
    is dropped). ``nodes`` keeps only well-formed entries keyed by the number as
    a string, matching the on-the-wire JSON object-key type.
    """
    by_pair: dict[tuple[int, int], dict] = {}
    if isinstance(edges, list):
        for raw in edges:
            if not isinstance(raw, dict):
                continue
            raw_blocked = raw.get("blocked")
            raw_blocker = raw.get("blocker")
            if raw_blocked is None or raw_blocker is None:
                continue
            try:
                blocked = int(raw_blocked)
                blocker = int(raw_blocker)
            except (TypeError, ValueError):
                continue
            if blocked <= 0 or blocker <= 0 or blocked == blocker:
                continue
            source = raw.get("source")
            if source not in _DEP_SOURCES:
                source = DEP_SOURCE_INFERRED
            pair = (blocked, blocker)
            existing = by_pair.get(pair)
            # The higher source wins (route, then native, then inferred): only
            # overwrite an existing entry when the newcomer ranks above it, so an
            # edge is never demoted by a later duplicate.
            if existing is None or _DEP_RANK[source] > _DEP_RANK.get(existing.get("source"), 0):
                by_pair[pair] = {"blocked": blocked, "blocker": blocker, "source": source}
    out_edges = [by_pair[p] for p in sorted(by_pair)]

    out_nodes: dict[str, dict] = {}
    if isinstance(nodes, dict):
        for key, val in nodes.items():
            try:
                number = int(key)
            except (TypeError, ValueError):
                continue
            if number <= 0 or not isinstance(val, dict):
                continue
            node: dict[str, Any] = {
                "kind": str(val.get("kind") or "issue"),
                "state": str(val.get("state") or "open"),
                "title": str(val.get("title") or ""),
            }
            # Set by the GitLab fetcher on a node whose own links were never read
            # (admitted by another issue's link past the links cap, or its own
            # call failed). Dropping it here would turn such a node back into a
            # falsely-"ready" one on every cache round-trip, so it survives only
            # as a literal True and is absent otherwise.
            if val.get("blockers_unknown") is True:
                node["blockers_unknown"] = True
            out_nodes[str(number)] = node
    return out_edges, out_nodes


def read_deps_cache(owner: str, repo: str, root: Path | None = None) -> dict | None:
    """Return ``{"edges", "nodes", "fetched_at"}`` for a repo, or None when the
    graph has never been synced.

    An unreadable file, or one written under an older ``DEPS_CACHE_SCHEMA`` (or
    with no stamp at all), is treated as a MISS — same guard as every other
    cache — so the route refetches with the current edge shape.
    """
    path = deps_cache_path(owner, repo, root)
    if not path.is_file():
        return None
    try:
        data = json.loads(read_bytes_with_retry(path).decode("utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or data.get("schema") != DEPS_CACHE_SCHEMA:
        return None  # stale schema → treat as a miss so the route refetches
    edges, nodes = _normalize_deps(data.get("edges"), data.get("nodes"))
    # EE (#345): the arrows of the routes in force, between issues the graph holds.
    routed = [e for e in read_route_edges(owner, repo, root)
              if str(e["blocked"]) in nodes and str(e["blocker"]) in nodes]
    if routed:
        edges, nodes = _normalize_deps(edges + routed, nodes)
    # 0.0 (epoch) on an undeterminable stamp, so the entry reads as maximally
    # stale and the TTL refresh repairs it — see _coerce_stamp for why
    # coercion must not raise.
    stamp = _coerce_stamp(data.get("fetched_at")) or 0.0
    now = time.time()
    if stamp > now + _DEPS_STAMP_FUTURE_SLACK_SEC:
        # A stored stamp beyond the future slack can only come from a clock
        # retreat (write_deps_cache persists the RAW stamp — its compare-and-set
        # needs the stamp's epoch information, see there). Clamping it to "now"
        # here would pin the age at ~0 on EVERY read for the whole retreat
        # window, so the automatic TTL refresh would never fire until wall time
        # passed the stamp. Return 0.0 (maximally stale) instead: the refresh
        # fires immediately and its current-epoch write lands through the CAS's
        # stored-future fail-open branch, repairing the stamp — self-healing
        # rather than self-sustaining.
        stamp = 0.0
    return {
        "edges": edges,
        "nodes": nodes,
        # min(): sub-slack skew is normal clock granularity, not a retreat —
        # the clamp keeps the returned age from reading negative.
        "fetched_at": min(stamp, now),
    }


# A stored fetched_at more than this far ahead of the current wall clock cannot
# come from a healthy writer: stamps are always captured BEFORE the write they
# ride in on, so on one machine a stored stamp is at most a clock tick ahead of
# "now". Beyond this slack the only real-world cause is a backwards clock
# adjustment (NTP step, VM suspend/resume), which makes comparisons against the
# stored stamp unordered — see write_deps_cache.
_DEPS_STAMP_FUTURE_SLACK_SEC = 5.0


def _read_deps_fetched_at_raw(owner: str, repo: str, root: Path | None = None) -> float | None:
    """The stored stamp for :func:`write_deps_cache`'s compare-and-set, read from
    the RAW payload.

    Deliberately NOT :func:`read_deps_cache`: that returns None for an unreadable
    file AND for one written under an older ``DEPS_CACHE_SCHEMA``, and coerces a
    missing stamp to ``0.0`` after normalizing the whole graph. For the CAS,
    "cannot determine an existing stamp" must fail OPEN (return None, so the
    write proceeds): a schema-stale or corrupt file has to be replaceable,
    otherwise a schema bump would wedge the cache permanently — the old file's
    stamp would refuse every new-schema write while the reader keeps missing.
    """
    path = deps_cache_path(owner, repo, root)
    try:
        data = json.loads(read_bytes_with_retry(path).decode("utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or data.get("schema") != DEPS_CACHE_SCHEMA:
        return None
    return _coerce_stamp(data.get("fetched_at"))


def _coerce_stamp(value: Any) -> float | None:
    """Coerce a stored ``fetched_at`` payload value to a float stamp, or None
    when it is not a usable number.

    ``float()`` on a valid-JSON but absurd integer (hundreds of digits) raises
    ``OverflowError``; that is corrupt data, not a stamp, and it must read as
    "undeterminable" — raising would escape as a 500 out of every consumer
    (the route's read as well as the CAS) and leave the corruption in place.
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    try:
        return float(value)
    except OverflowError:
        return None


def write_deps_cache(
    owner: str,
    repo: str,
    edges: list[dict],
    nodes: dict[str, dict],
    *,
    root: Path | None = None,
    fetched_at: float,
) -> None:
    """Store the dependency graph for a repo, stamping the current schema and the
    fetch time. Edges/nodes are normalized on the way in (native-wins dedup,
    self-edges dropped) so a caller cannot persist a malformed graph.

    ``fetched_at`` is when the graph was READ from the forge — callers capture
    ``time.time()`` before the work that produces their graph and pass it here
    (the convention ``_write_labels_cache_unlocked`` uses). It is required, not
    defaulted: stamping at write time re-dates the data — a slow rebuild that
    started earlier but finishes later would land its older graph on top of a
    newer one and mark it fresh, deferring the refetch a full
    ``DEPS_CACHE_TTL_SEC`` and blinding the sweep's unblock-transition signal.

    The write is a compare-and-set under :func:`_deps_cache_lock`: it is SKIPPED
    (silently — a skipped write is a normal outcome, not an error) when the
    stored stamp is ``>=`` the incoming one. ``>=`` rather than ``>``: an equal
    stamp means the stored graph is at least as new, and two writes in the same
    clock tick must not flip the graph back and forth. Both callers re-read the
    cache after writing, so the caller that lost serves the newer stored graph
    rather than the one it just built. Stamps are wall-clock (``time.time()``),
    matching every other cache in this module — they must be comparable to
    ``time.time()`` in the TTL checks, so a monotonic clock is not a drop-in.
    A backwards clock adjustment is handled epoch-aware: raw stamps from the
    SAME epoch (both normal, or both from the pre-retreat future) stay mutually
    comparable and the CAS applies to them unchanged; only when the stored
    stamp is more than ``_DEPS_STAMP_FUTURE_SLACK_SEC`` ahead of the wall clock
    while the incoming one is current-epoch does the write fail open — the
    incoming rebuild ran after the retreat and is newer in real time, and
    honouring the raw comparison would wedge every write (including a
    user-forced ``?refresh=1``) until wall time passed the stored stamp. The
    persisted stamp is the RAW capture — it is the CAS's ordering token, and
    clamping it to "now" at persistence would erase its epoch, letting a
    slower pre-retreat rebuild compare greater than the clamped newer write
    and overwrite it. :func:`read_deps_cache` repairs the value it RETURNS
    instead: a beyond-slack stored stamp reads as 0.0 (maximally stale, so
    the TTL refresh fires and its current-epoch write self-heals the stamp
    through the fail-open branch above), and sub-slack skew is clamped to
    "now" so the age never reads negative. The mirror quadrant — an incoming
    write whose stamp is ahead of the wall clock AT ALL against a current-epoch
    stored stamp — is ambiguous: the stored write may have run after the
    retreat (newer in real time) or may be a genuinely old cache whose expiry
    triggered the incoming rebuild, and the stamps cannot distinguish the two.
    The slack is a tolerance for a STORED stamp, not for an incoming one:
    applying it to the incoming side classified a retreat SMALLER than the
    slack as current-epoch, so the raw comparison let the older pre-retreat
    graph win and read fresh for a whole TTL. The write
    is therefore PERSISTED WITH A MAXIMALLY STALE STAMP (0.0): no completed
    refresh is ever discarded, and the stale stamp makes the very next TTL
    check refetch with a current-epoch stamp, bounding the harm in either
    reading to a single freshness-check interval. Every quadrant
    of the epoch matrix is thus decided by real-time order — or, where the
    stamps cannot decide it, forced to self-heal on the next check — and the
    residual harm in any retreat race is bounded by one TTL.
    """
    norm_edges, norm_nodes = _normalize_deps(edges, nodes)
    stamp = float(fetched_at)
    with _deps_cache_lock(owner, repo, root):
        now = time.time()
        existing = _read_deps_fetched_at_raw(owner, repo, root)
        if existing is not None:
            # Epoch-aware comparison, on RAW stamps. Clamping or discarding
            # before the comparison would erase the epoch information: an older
            # pre-retreat rebuild (clamped to "now") could then overwrite a
            # newer pre-retreat one (discarded as unordered), resurrecting the
            # very defect this CAS exists to stop.
            stored_is_future = existing > now + _DEPS_STAMP_FUTURE_SLACK_SEC
            # The slack is a tolerance for the STORED stamp ONLY. Extending it to
            # the incoming side classified a stamp up to the slack ahead of the
            # clock as current-epoch, which broke BOTH branches below: it let a
            # sub-slack retreat skip the ambiguous branch, and — worse — it let
            # an OLDER pre-retreat write pass the fail-open branch against a
            # NEWER pre-retreat one (retreat beyond the slack, the two captures
            # less than the slack apart, so the older stamp lands under
            # ``now + slack`` while the newer one lands above it). ``stamp`` is
            # captured before ``now`` in this very function, so an honest write
            # always satisfies ``stamp <= now`` and needs no tolerance here.
            incoming_is_current_epoch = stamp <= now
            if stored_is_future and incoming_is_current_epoch:
                # The stored stamp predates a clock retreat; the incoming one is
                # from the current epoch, so its rebuild ran AFTER the retreat —
                # newer in real time. Honouring the raw comparison here would
                # wedge every post-retreat write (including a user-forced
                # ?refresh=1) until wall time passed the stored stamp. Fail open.
                logger.debug(
                    "issue-radar: deps-cache stamp for %s/%s is pre-retreat future (%s); "
                    "accepting the current-epoch write",
                    owner,
                    repo,
                    existing,
                )
            elif not stored_is_future and not incoming_is_current_epoch:
                # Last quadrant of the epoch matrix, and the one the stamps
                # genuinely cannot decide: the INCOMING stamp is ahead of the
                # wall clock while the stored one is current-epoch.
                # Two real-time orders produce exactly this signature. (a) The
                # stored write ran AFTER the retreat — it is newer, and landing
                # the older pre-retreat graph on top of it re-dated fresh is
                # the lost-update defect inside the retreat window. (b) The
                # stored cache is
                # genuinely OLD — its expiry is what triggered this very
                # rebuild, the rebuild started pre-retreat and finished after
                # it, and the retreat has shrunk the old cache's apparent age
                # back under the TTL; rejecting here discards a completed
                # refresh and serves the stale graph until the age re-passes
                # the TTL.
                # Neither outright accept (unbounded harm in (a)) nor reject
                # (retreat-magnitude harm in (b)) is safe, so do neither:
                # persist the incoming graph with a MAXIMALLY STALE stamp.
                # No data is ever discarded, and the 0.0 stamp makes the very
                # next TTL check refetch with a current-epoch stamp that
                # lands by the normal comparison — bounding the harm in both
                # cases to a single freshness-check interval.
                logger.debug(
                    "issue-radar: deps-cache write for %s/%s carries a stamp ahead of the wall "
                    "clock (%s) against a current-epoch stored stamp (%s) — persisting the "
                    "graph maximally stale so the next TTL check self-heals",
                    owner,
                    repo,
                    stamp,
                    existing,
                )
                stamp = 0.0
            elif existing >= stamp:
                # Same epoch — both normal, or both from the pre-retreat future —
                # so the raw stamps are mutually comparable: the stored graph is
                # at least as new. Skip on >=, not >: two writes in the same
                # clock tick must not flip the graph back and forth. A skipped
                # write is a normal outcome; both callers re-read the cache and
                # serve the newer stored graph.
                logger.debug(
                    "issue-radar: skipping deps-cache write for %s/%s — stored graph is newer "
                    "(stored fetched_at=%s >= incoming %s)",
                    owner,
                    repo,
                    existing,
                    stamp,
                )
                return
        atomic_write(
            deps_cache_path(owner, repo, root),
            json.dumps(
                {
                    "schema": DEPS_CACHE_SCHEMA,
                    "owner": owner,
                    "repo": repo,
                    # The RAW stamp, deliberately unclamped: this field is the
                    # compare-and-set's ordering token, and clamping a
                    # pre-retreat stamp to "now" at persistence would erase its
                    # epoch — a slower pre-retreat rebuild would then compare
                    # greater than the clamped newer write and overwrite it —
                    # the lost update inside the retreat window. One
                    # exception: the ambiguous quadrant above rewrites the
                    # stamp to 0.0 (maximally stale) — the opposite direction
                    # from a clamp, which no straggler can compare greater
                    # than fresh. Readers
                    # never see this stamp raw: read_deps_cache repairs the
                    # value it RETURNS (beyond-slack → 0.0 so the TTL refresh
                    # self-heals it; sub-slack clamped to "now").
                    "fetched_at": stamp,
                    "edges": norm_edges,
                    "nodes": norm_nodes,
                },
                indent=2,
            ),
        )


def route_edges_path(owner: str, repo: str, root: Path | None = None) -> Path:
    return repo_data_dir(owner, repo, root) / "route-deps.json"


def read_route_edges(owner: str, repo: str, root: Path | None = None) -> list[dict]:
    """The arrows of the routes in force as the last walk wrote them (#345), each
    ``{blocked, blocker, source: "route"}``; ``[]`` when none or unreadable."""
    path = route_edges_path(owner, repo, root)
    if not path.is_file():
        return []
    try:
        data = json.loads(read_bytes_with_retry(path).decode("utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return []
    raw = data.get("edges") if isinstance(data, dict) and data.get("schema") == DEPS_CACHE_SCHEMA else None
    edges, _ = _normalize_deps([{**e, "source": DEP_SOURCE_ROUTE} for e in raw or [] if isinstance(e, dict)], {})
    return edges


def route_problems_path(owner: str, repo: str, root: Path | None = None) -> Path:
    return repo_data_dir(owner, repo, root) / "route-problems.json"


def read_route_problems(owner: str, repo: str, root: Path | None = None) -> dict[int, str]:
    """Each issue whose route label the last walk could not write, with the forge's
    answer (#439); ``{}`` when none or unreadable."""
    path = route_problems_path(owner, repo, root)
    try:
        data = json.loads(read_bytes_with_retry(path).decode("utf-8")) if path.is_file() else {}
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    raw = data.get("problems") if isinstance(data, dict) and data.get("schema") == DEPS_CACHE_SCHEMA else None
    out: dict[int, str] = {}
    for key, value in raw.items() if isinstance(raw, dict) else ():
        try:
            number = int(key)
        except (TypeError, ValueError):
            continue
        if number > 0 and isinstance(value, str):
            out[number] = value
    return out


def write_route_problems(owner: str, repo: str, problems: dict[int, str], *, root: Path | None = None) -> None:
    """Keep the label writes the forge refused on this walk (#439), replacing the last
    walk's; ``{}`` clears them. Written only when it changed."""
    norm = {int(k): str(v) for k, v in problems.items()}
    if norm == read_route_problems(owner, repo, root):
        return
    atomic_write(route_problems_path(owner, repo, root), json.dumps(
        {"schema": DEPS_CACHE_SCHEMA, "problems": {str(k): v for k, v in sorted(norm.items())}}, indent=2))


def read_routes_in_force(owner: str, repo: str, root: Path | None = None) -> dict[int, dict]:
    """The route in force of each parent as the last walk saw it (#345),
    ``{parent: {comment, steps, edges}}``: what a walk keeps for a parent whose
    comments it cannot read this time. ``{}`` when none or unreadable."""
    path = route_edges_path(owner, repo, root)
    try:
        data = json.loads(read_bytes_with_retry(path).decode("utf-8")) if path.is_file() else {}
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    routes = data.get("routes") if isinstance(data, dict) and data.get("schema") == DEPS_CACHE_SCHEMA else None
    out: dict[int, dict] = {}
    for key, value in (routes or {}).items() if isinstance(routes, dict) else ():
        try:
            parent = int(key)
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict) and isinstance(value.get("comment"), int) \
                and isinstance(value.get("steps"), list) and isinstance(value.get("edges"), list):
            out[parent] = {"comment": value["comment"], "steps": [s for s in value["steps"] if isinstance(s, int)],
                           "edges": [list(e) for e in value["edges"]
                                     if isinstance(e, list) and len(e) == 2 and all(isinstance(n, int) for n in e)]}
    return out


def write_route_edges(owner: str, repo: str, edges: list[dict], *, root: Path | None = None,
                      routes: dict[int, dict] | None = None) -> None:
    """Keep the arrows of the routes in force (#345): ``[{blocked, blocker}]``, the
    later step blocked by the earlier, and *routes*, each parent's route in force
    (:func:`read_routes_in_force`). Replaces what the last walk wrote; an empty list
    clears it. Written only when it changed."""
    norm, _ = _normalize_deps([{**e, "source": DEP_SOURCE_ROUTE} for e in edges if isinstance(e, dict)], {})
    kept = {str(k): v for k, v in sorted((routes or {}).items())}
    if norm == read_route_edges(owner, repo, root) and \
            {int(k): v for k, v in kept.items()} == read_routes_in_force(owner, repo, root):
        return
    atomic_write(route_edges_path(owner, repo, root),
                 json.dumps({"schema": DEPS_CACHE_SCHEMA, "edges": norm, "routes": kept}, indent=2))


def route_state_path(owner: str, repo: str, root: Path | None = None) -> Path:
    return repo_data_dir(owner, repo, root) / "route-state.json"


def _count(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def empty_route_state() -> dict:
    return {"not_kept": None, "unnamed": {}, "parents": {}}


def _route_parent_state(value: Any) -> dict | None:
    """One parent's entry of the route state, or ``None`` when it is not of the shape."""
    if not isinstance(value, dict):
        return None
    route = value.get("in_force")
    if isinstance(route, dict) and isinstance(route.get("comment"), int) \
            and isinstance(route.get("steps"), list) and isinstance(route.get("edges"), list):
        route = {"comment": route["comment"], "steps": [s for s in route["steps"] if isinstance(s, int)],
                 "edges": [list(e) for e in route["edges"]
                           if isinstance(e, list) and len(e) == 2 and all(isinstance(n, int) for n in e)]}
    else:
        route = None
    refused = value.get("refused")
    if isinstance(refused, dict) and isinstance(refused.get("route"), int) and isinstance(refused.get("reason"), str):
        line = refused.get("line")
        refused = {"route": refused["route"], "reason": refused["reason"],
                   "line": line if isinstance(line, int) and not isinstance(line, bool) else None}
    else:
        refused = None
    steps: dict[int, dict] = {}
    raw = value.get("steps")
    for key, entry in raw.items() if isinstance(raw, dict) else ():
        try:
            number = int(key)
        except (TypeError, ValueError):
            continue
        if number > 0 and isinstance(entry, dict) and isinstance(entry.get("open"), bool):
            labels = entry.get("labels")
            steps[number] = {"open": entry["open"],
                             "labels": [x for x in labels if isinstance(x, str)] if isinstance(labels, list) else []}
            if entry.get("asked") is True:
                said = entry.get("said")
                steps[number].update(asked=True, said=said[:300] if isinstance(said, str) else "")
    held = value.get("held")
    dropped = value.get("dropped")
    return {"dropped": sorted({n for n in dropped if isinstance(n, int) and n > 0}) if isinstance(dropped, list) else [],
            "in_force": route, "held": held if isinstance(held, str) else None, "refused": refused,
            "finished": value.get("finished") is True, "unposted": _count(value.get("unposted")),
            "moved_at": _num(value.get("moved_at")), "steps": steps}


def read_route_state(owner: str, repo: str, root: Path | None = None) -> dict:
    """What the last walk of the routes of this repository kept for the page and "Needs you"
    (#347; ``route_state.build``): ``{not_kept, unnamed: {step: walks}, parents: {parent:
    {in_force, held, refused: {route, line, reason}, finished, unposted: walks, moved_at,
    dropped: [steps a route of this parent left out], steps: {step: {open, labels[, asked, said]}}}}[, closes:
    {merge request: {at, issues}}]}`` (``closes``, #522, only when the walk read any). The empty state when none or unreadable."""
    path = route_state_path(owner, repo, root)
    try:
        data = json.loads(read_bytes_with_retry(path).decode("utf-8")) if path.is_file() else {}
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return empty_route_state()
    if not isinstance(data, dict) or data.get("schema") != DEPS_CACHE_SCHEMA:
        return empty_route_state()
    out = empty_route_state()
    if isinstance(data.get("not_kept"), str):
        out["not_kept"] = data["not_kept"]
    raw = data.get("unnamed")
    for key, walks in raw.items() if isinstance(raw, dict) else ():
        if str(key).isdigit() and _count(walks):
            out["unnamed"][int(key)] = _count(walks)
    raw = data.get("parents")
    for key, value in raw.items() if isinstance(raw, dict) else ():
        entry = _route_parent_state(value)
        if entry is not None and str(key).isdigit():
            out["parents"][int(key)] = entry
    closes = _route_closes(data.get("closes"))
    if closes:
        out["closes"] = closes
    return out


def _route_closes(raw: Any) -> dict[int, dict]:
    """#522: ``{merge request: {at, issues}}``, the issues the forge itself links as closed by each open
    merge request, read by the walk at the merge request's ``updated_at`` (``at``); malformed entries are left out."""
    out: dict[int, dict] = {}
    for key, entry in raw.items() if isinstance(raw, dict) else ():
        if str(key).isdigit() and isinstance(entry, dict) and isinstance(entry.get("at"), str) \
                and isinstance(entry.get("issues"), list):
            out[int(key)] = {"at": entry["at"], "issues": sorted({n for n in entry["issues"]
                                                                   if isinstance(n, int) and not isinstance(n, bool) and n > 0})}
    return out


def write_route_state(owner: str, repo: str, state: dict, *, root: Path | None = None) -> None:
    """Keep the walk's route state (:func:`read_route_state`), replacing the last walk's. Atomic,
    and written only when it changed."""
    norm = {"schema": DEPS_CACHE_SCHEMA, "not_kept": state.get("not_kept"),
            "unnamed": {str(k): v for k, v in sorted((state.get("unnamed") or {}).items())},
            "parents": {str(p): {**e, "steps": {str(n): v for n, v in sorted((e.get("steps") or {}).items())}}
                        for p, e in sorted((state.get("parents") or {}).items())}}
    if state.get("closes"):
        norm["closes"] = {str(n): v for n, v in sorted(state["closes"].items())}
    path = route_state_path(owner, repo, root)
    try:
        if json.loads(read_bytes_with_retry(path).decode("utf-8")) == json.loads(json.dumps(norm)):
            return
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        pass
    atomic_write(path, json.dumps(norm, indent=2))

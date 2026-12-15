"""The week's numbers of the Overview (issue #101): review rounds, hours to merge and
the person's clicks per merge request, each the median over the merge requests merged
in the last 7 days of the gateway's local time.

The merger's tick (:func:`refresh`) reads each newly merged merge request's pipelines
and notes ONCE and keeps its three values in ``steps/<binding>.numbers-week.json``,
next to the merger's run log. ``GET /needs-you/numbers`` reads only that file
(:func:`week`), keeping the route's rule "local files only".

One merge request's values, from what its forge says (:func:`values`):

* ``rounds``: the distinct head commits on which an ``ai-review-*`` job gave a
  verdict, PASS (the job passed) or BLOCK (the job's own script failed). A job that
  failed for the runner, a timeout or a cancel gave no verdict, so a rerun on the same
  head after it is not a round.
* ``hours_to_merge``: from the merge request's creation to its merge, one decimal.
* ``person_clicks``: what a person in ``humans`` did on the merge request or on the
  issue it closes, up to the merge: an approval, a ``/factory override`` comment, an
  answer (a comment) on the issue, a label added, a retried job. An approval through
  the dashboard is the person's own approval on the forge and is counted there once;
  one the dashboard's log has and the forge's notes do not is added.
"""

from __future__ import annotations

import json
import logging
import os
import re
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

logger = logging.getLogger(__name__)

VERSION = 1
#: The window of the medians, in days of the gateway's local time.
WINDOW_DAYS = 7
#: Values are kept this long, so a window that moves still finds its merge requests.
KEPT_DAYS = 14
#: Merge requests looked at in one tick at most: a first tick on a busy repository
#: spreads over several ticks instead of one long one.
PER_TICK = 20
#: Issues a merge request closes that are read for clicks, at most: a description can name
#: any number of them, and each costs forge calls. The lowest numbers are read.
CLOSES_READ = 5
METRICS = ("rounds", "hours_to_merge", "person_clicks")
#: Kinds of a person's action that count as one click.
CLICKS = ("approval", "override", "answer", "label", "retry")
NONE_MERGED = "none merged in 7 days"
NOT_READ = "the merger has not read these numbers yet"

_REVIEW = re.compile(r"^ai-review-")
_OVERRIDE = re.compile(r"^\s*/factory\s+override\b", re.IGNORECASE)
_CLOSES = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+#(\d+)\b")


def _at(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        out = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return out if out.tzinfo else out.replace(tzinfo=timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------- one merge request


def values(mr: dict[str, Any], humans: Iterable[str]) -> dict[str, Any]:
    """The three values of one merged merge request. *mr* is forge-neutral::

        {number, created_at, merged_at,
         reviews: [{name, head, verdict: "PASS" | "BLOCK" | None}],
         actions: [{kind, actor, at}],          # kind in CLICKS
         dashboard_approvals: int}              # approvals the dashboard's log has

    Actions by anyone not in *humans* (the crews, the merger, the app's accounts) and
    actions after the merge are not clicks."""
    people = {h.casefold() for h in humans}
    merged = _at(mr.get("merged_at"))
    created = _at(mr.get("created_at"))
    heads = {r.get("head") for r in mr.get("reviews") or []
             if _REVIEW.match(str(r.get("name") or "")) and r.get("verdict") in ("PASS", "BLOCK") and r.get("head")}
    clicks = [a for a in mr.get("actions") or []
              if a.get("kind") in CLICKS and str(a.get("actor") or "").casefold() in people
              and (merged is None or (_at(a.get("at")) or merged) <= merged)]
    approvals = sum(a["kind"] == "approval" for a in clicks)
    extra = max(0, int(mr.get("dashboard_approvals") or 0) - approvals)
    hours = round((merged - created).total_seconds() / 3600, 1) if merged and created else None
    return {"merged_at": mr.get("merged_at"), "rounds": len(heads), "hours_to_merge": hours,
            "person_clicks": len(clicks) + extra}


def closes(description: Any) -> list[int]:
    """The issues a merge request's description closes (``Fixes #87``)."""
    return sorted({int(n) for n in _CLOSES.findall(description if isinstance(description, str) else "")})


def is_override(body: Any) -> bool:
    return bool(_OVERRIDE.match(body if isinstance(body, str) else ""))


# ---------------------------------------------------------------- the file


def _path(binding: str) -> Path:
    from .ee_steps import _data_dir

    return _data_dir() / "steps" / f"{binding}.numbers-week.json"


def load(binding: str | None) -> dict[str, Any] | None:
    """``{version, read_at, items: {"<number>": values}}``, or ``None`` when no tick
    has written it (or it cannot be read)."""
    if not binding:
        return None
    try:
        doc = json.loads(_path(binding).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("version") != VERSION or not isinstance(doc.get("items"), dict):
        return None
    return doc


def _save(binding: str, doc: dict[str, Any]) -> None:
    p = _path(binding)
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = p.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, p)


def refresh(binding: str, merged: list[dict[str, Any]], read_one: Callable[[dict[str, Any]], dict[str, Any]],
            humans: Iterable[str], now: datetime | None = None) -> int:
    """Keep the values of the merge requests in *merged* (``[{number, merged_at}]``,
    the forge's merged list of the last :data:`KEPT_DAYS` days) that the file does
    not have yet: *read_one* reads one of them from the forge (:func:`values`' input).
    A merge request whose read fails is tried again on the next tick. Values older
    than :data:`KEPT_DAYS` are dropped. Returns how many were read."""
    now = now or datetime.now(timezone.utc)
    cut = now - timedelta(days=KEPT_DAYS)
    doc = load(binding) or {"version": VERSION, "items": {}, "never_read": True}
    items = {k: v for k, v in doc["items"].items() if (_at(v.get("merged_at")) or now) >= cut}
    failed = 0
    people = tuple(humans)
    read = tried = 0
    for row in merged:
        key = str(row.get("number"))
        if key in items or (_at(row.get("merged_at")) or now) < cut:
            continue
        if tried >= PER_TICK:  # a failed read counts too: a forge that refuses does not make a tick longer
            break
        tried += 1
        try:
            items[key] = values(read_one(row), people)
        except Exception:  # noqa: BLE001 - one unreadable merge request waits for the next tick
            logger.warning("issue-radar numbers: merge request %s not read", key, exc_info=True)
            failed += 1
            continue
        read += 1
    # Merges were listed but none could be read yet: that is no data, not "none merged".
    unread = bool(doc.get("never_read")) and not items and failed > 0
    _save(binding, {"version": VERSION, "read_at": _iso(now), "items": items, **({"never_read": True} if unread else {})})
    return read


# ------------------------------------------------------------ the forges' readers
#
# Each reader takes the forge call as an argument (*api* for GitLab: path ->
# parsed JSON; *gh* for GitHub: (path, jq) -> list of dicts), so a test feeds it a
# recorded answer. Every list the reader needs is read in full or the read fails:
# a value from half the notes would be a wrong number, not a smaller one.

#: How often a tick looks at the forge's merged list at most.
EVERY = timedelta(minutes=10)


def _list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("the forge's answer is not a list")
    return [v for v in value if isinstance(v, dict)]


def _login(row: Any) -> str:
    return str((row or {}).get("username") or (row or {}).get("login") or "") if isinstance(row, dict) else ""


def gitlab_merged(api: Callable[..., Any], pid: str, since: datetime) -> list[dict[str, Any]]:
    rows = _list(api(f"projects/{pid}/merge_requests?state=merged&updated_after={_iso(since)}&per_page=100",
                     paginate=True))
    return [{"number": r["iid"], "merged_at": r.get("merged_at"), "created_at": r.get("created_at"),
             "description": r.get("description")} for r in rows if isinstance(r.get("iid"), int)]


def gitlab_read(api: Callable[..., Any], pid: str, row: dict[str, Any], dashboard: set[int]) -> dict[str, Any]:
    """One merged GitLab merge request as :func:`values` takes it."""
    iid = int(row["number"])
    base = f"projects/{pid}/merge_requests/{iid}"
    reviews: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    for pipeline in _list(api(f"{base}/pipelines", paginate=True)):
        jobs = _list(api(f"projects/{pid}/pipelines/{pipeline['id']}/jobs?include_retried=true", paginate=True))
        seen: set[str] = set()
        for job in sorted(jobs, key=lambda j: j.get("id") or 0):
            name = str(job.get("name") or "")
            if name in seen:  # a later job of the same name in one pipeline is a retry
                actions.append({"kind": "retry", "actor": _login(job.get("user")), "at": job.get("created_at")})
            seen.add(name)
            if _REVIEW.match(name):
                status, why = job.get("status"), job.get("failure_reason")
                verdict = "PASS" if status == "success" else "BLOCK" if status == "failed" and why == "script_failure" else None
                reviews.append({"name": name, "head": pipeline.get("sha"), "verdict": verdict})
    for note in _list(api(f"{base}/notes?per_page=100", paginate=True)):
        body, who, at = note.get("body"), _login(note.get("author")), note.get("created_at")
        if note.get("system") and str(body or "").startswith("approved this merge request"):
            actions.append({"kind": "approval", "actor": who, "at": at})
        elif not note.get("system") and is_override(body):
            actions.append({"kind": "override", "actor": who, "at": at})
    labels = [f"{base}/resource_label_events"]
    issues = {i["iid"] for i in _list(api(f"{base}/closes_issues")) if isinstance(i.get("iid"), int)}
    for n in sorted(issues | set(closes(row.get("description"))))[:CLOSES_READ]:
        labels.append(f"projects/{pid}/issues/{n}/resource_label_events")
        for note in _list(api(f"projects/{pid}/issues/{n}/notes?per_page=100", paginate=True)):
            if not note.get("system"):
                actions.append({"kind": "answer", "actor": _login(note.get("author")), "at": note.get("created_at")})
    for path in labels:
        for event in _list(api(path, paginate=True)):
            if event.get("action") == "add":
                actions.append({"kind": "label", "actor": _login(event.get("user")), "at": event.get("created_at")})
    return {"number": iid, "created_at": row.get("created_at"), "merged_at": row.get("merged_at"),
            "reviews": reviews, "actions": actions, "dashboard_approvals": int(iid in dashboard)}


#: Pages of 100 closed pull requests read at most: past them the list is older than any
#: window on all but the busiest repositories.
GITHUB_PAGES = 10


def github_merged(gh: Callable[[str, str], list[dict[str, Any]]], project: str, since: datetime) -> list[dict[str, Any]]:
    """The pull requests merged since *since*. The closed list, newest update first, is
    read page by page until a page is short or its oldest update is before *since*
    (a merge after *since* is also an update after it), at most :data:`GITHUB_PAGES`."""
    out: list[dict[str, Any]] = []
    for page in range(1, GITHUB_PAGES + 1):
        rows = _list(gh(f"repos/{project}/pulls?state=closed&sort=updated&direction=desc&per_page=100&page={page}",
                        ".[] | {number, merged_at, created_at, updated_at, description: .body}"))
        out += [r for r in rows if isinstance(r.get("number"), int) and r.get("merged_at")
                and (_at(r.get("merged_at")) or since) >= since]
        oldest = min((_at(r.get("updated_at")) for r in rows if _at(r.get("updated_at"))), default=None)
        if len(rows) < 100 or oldest is None or oldest < since:
            break
    return out


def github_read(gh: Callable[[str, str], list[dict[str, Any]]], project: str, row: dict[str, Any],
                dashboard: set[int]) -> dict[str, Any]:
    """One merged GitHub pull request as :func:`values` takes it. A rerun shows on
    GitHub only as the run's last attempt: a run on its third attempt counts as
    one retry by the person who started that attempt."""
    n = int(row["number"])
    reviews: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    for commit in _list(gh(f"repos/{project}/pulls/{n}/commits?per_page=100", ".[] | {sha}")):
        sha = str(commit.get("sha") or "")
        for run in _list(gh(f"repos/{project}/commits/{sha}/check-runs?per_page=100",
                            ".check_runs[] | {name, conclusion}")):
            c = run.get("conclusion")
            reviews.append({"name": run.get("name"), "head": sha,
                            "verdict": "PASS" if c == "success" else "BLOCK" if c == "failure" else None})
        for run in _list(gh(f"repos/{project}/actions/runs?head_sha={sha}&per_page=100",
                            ".workflow_runs[] | {run_attempt, actor: .triggering_actor.login, at: .run_started_at}")):
            if isinstance(run.get("run_attempt"), int) and run["run_attempt"] > 1:
                actions.append({"kind": "retry", "actor": run.get("actor"), "at": run.get("at")})
    for review in _list(gh(f"repos/{project}/pulls/{n}/reviews?per_page=100",
                           ".[] | {state, actor: .user.login, at: .submitted_at}")):
        if review.get("state") == "APPROVED":
            actions.append({"kind": "approval", "actor": review.get("actor"), "at": review.get("at")})
    comments = ".[] | {body, actor: .user.login, at: .created_at}"
    labeled = '.[] | select(.event == "labeled") | {actor: .actor.login, at: .created_at}'
    for c in _list(gh(f"repos/{project}/issues/{n}/comments?per_page=100", comments)):
        if is_override(c.get("body")):
            actions.append({"kind": "override", "actor": c.get("actor"), "at": c.get("at")})
    for number in [n, *[i for i in closes(row.get("description")) if i != n][:CLOSES_READ]]:
        if number != n:
            for c in _list(gh(f"repos/{project}/issues/{number}/comments?per_page=100", comments)):
                actions.append({"kind": "answer", "actor": c.get("actor"), "at": c.get("at")})
        for e in _list(gh(f"repos/{project}/issues/{number}/events?per_page=100", labeled)):
            actions.append({"kind": "label", "actor": e.get("actor"), "at": e.get("at")})
    return {"number": n, "created_at": row.get("created_at"), "merged_at": row.get("merged_at"),
            "reviews": reviews, "actions": actions, "dashboard_approvals": int(n in dashboard)}


def tick(ctx: Any, reader: str, humans: Iterable[str], dashboard: set[int],
         now: datetime | None = None) -> int | None:
    """The merger's part (``ee_merger.run_builtin``): at most every :data:`EVERY`,
    read the merge requests merged in the last :data:`KEPT_DAYS` days that the file
    does not have. ``None`` when it was not time yet."""
    now = now or datetime.now(timezone.utc)
    doc = load(ctx.binding)
    if doc and (_at(doc.get("read_at")) or now - EVERY) > now - EVERY:
        return None
    since = now - timedelta(days=KEPT_DAYS)
    from . import ee_merger

    if ctx.forge_kind == "gitlab":
        from . import gitlab_client

        owner, _, repo = ctx.project.rpartition("/")
        pid = gitlab_client.project_path(owner, repo)

        def api(path: str, paginate: bool = False) -> Any:
            return ee_merger._api(path, ctx.host, role=reader, binding=ctx.binding, paginate=paginate)

        merged = _merged_list(ctx.binding, lambda: gitlab_merged(api, pid, since), now)
        return refresh(ctx.binding, merged, lambda row: gitlab_read(api, pid, row, dashboard), humans, now)

    def gh(path: str, jq: str) -> list[dict[str, Any]]:
        # Every list in full, but the closed pull requests: github_merged pages through them itself.
        whole = "/pulls?state=closed" not in path
        return ee_merger._gh(path, jq, role=reader, binding=ctx.binding, paginate=whole)

    return refresh(ctx.binding, _merged_list(ctx.binding, lambda: github_merged(gh, ctx.project, since), now),
                   lambda row: github_read(gh, ctx.project, row, dashboard), humans, now)


def _merged_list(binding: str, read: Callable[[], list[dict[str, Any]]], now: datetime) -> list[dict[str, Any]]:
    """The forge's merged list. When it cannot be read, the attempt is kept as ``read_at``
    (the values stay), so the next try waits :data:`EVERY` too; then the error is raised."""
    try:
        return read()
    except Exception:
        # A first read that failed is no data, not "none merged": week() still says not read.
        doc = load(binding) or {"version": VERSION, "items": {}, "never_read": True}
        _save(binding, {**doc, "read_at": _iso(now)})
        raise


# ---------------------------------------------------------------- the route


def week(binding: str | None, now: datetime | None = None) -> dict[str, Any]:
    """``week`` of ``GET /needs-you/numbers``: each metric
    ``{median, count, items: [{number, value}]}`` over the merge requests merged in
    the last :data:`WINDOW_DAYS` days of the gateway's local time, or ``None`` with
    its reason in ``why``."""
    doc = load(binding)
    if doc is None or doc.get("never_read"):
        return {**dict.fromkeys(METRICS), "why": dict.fromkeys(METRICS, NOT_READ)}
    local_now = (now or datetime.now(timezone.utc)).astimezone()
    start = datetime.combine(local_now.date() - timedelta(days=WINDOW_DAYS - 1), datetime.min.time(),
                             tzinfo=local_now.tzinfo)
    rows = sorted(((int(k), v) for k, v in doc["items"].items()
                   if k.isdigit() and (at := _at(v.get("merged_at"))) and at >= start),
                  key=lambda kv: kv[1].get("merged_at") or "", reverse=True)
    out: dict[str, Any] = {}
    why: dict[str, str] = {}
    for metric in METRICS:
        got = [{"number": n, "value": v[metric]} for n, v in rows if isinstance(v.get(metric), (int, float))]
        if not got:
            out[metric] = None
            why[metric] = NONE_MERGED
            continue
        median = statistics.median(i["value"] for i in got)
        out[metric] = {"median": round(median, 1), "count": len(got), "items": got}
    return {**out, **({"why": why} if why else {})}

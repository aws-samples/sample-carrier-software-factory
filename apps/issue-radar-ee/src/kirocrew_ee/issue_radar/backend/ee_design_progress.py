"""Where a handed-over design stands: the state of each part, and of the whole
(issues plan H2; ``docs/modules/identities.md``, "The parts of a design").

Everything here is read from local files, with no forge call, so the issue page
and the needs-you list can poll it: the design record, what the merger kept
about the parts it merged (``<number>.merged.json``), the open-issue,
open-merge-request and closed-merge-request caches and the crews' work items.

It is a view, never a decision. Nothing is created, merged or closed from what
this module says: the hand-over and the merger each ask the forge themselves.
The record and the merger's file can be written by any agent session, so odd
contents are read as "nothing known" and never raise.

A part is:

``proposed``    not handed over yet (no issue)
``waiting``     its issue is open and no crew has taken it
``building``    a crew works on it and no merge request is open
``pull_open``   a merge request into the design's branch names it
``needs_you``   its issue carries the needs-human label
``merged``      a merger reported (``ee_merger_report``) that a merge request which
                closes it was merged into the design's branch; kept in ``<number>.merged.json``.
                Or the closed-list cache has a merge request into the design's branch that is
                merged and names it (``Closes #N``): a merger whose report left ``closes`` empty
                (an older one, #124) loses no part that way
``closed``      its issue is no longer open and no such merge is kept

A design is ``built`` when every part is ``merged`` and ``final_open`` when a
merge request from its branch into the default branch is open.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from . import ee_design, ee_merger_report, ee_steps, identity, provider, store

_CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d{1,9})\b", re.IGNORECASE)
#: Work-item phases with a merge request open.
_WITH_PULL = ("awaiting-ci", "addressing-review", "awaiting-merge")
#: The states of a design after its hand-over, as this view answers them.
HANDED_OVER = ("handed_over", "built", "final_open", "merged")
#: A text of a merge request is looked at this far for ``Fixes #N``.
_TEXT_MAX = 20_000


def new_request_url(ctx: dict[str, Any], branch: str, default: str) -> str:
    """The forge's "new merge request" page for *branch* into *default*."""
    if ctx["forge_kind"] == "github":
        return f"https://{ctx['host']}/{ctx['project']}/compare/{quote(default, safe='')}...{quote(branch, safe='')}?expand=1"
    return (f"https://{ctx['host']}/{ctx['project']}/-/merge_requests/new?merge_request%5Bsource_branch%5D="
            f"{quote(branch, safe='')}&merge_request%5Btarget_branch%5D={quote(default, safe='')}")


def _number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def progress(rec: dict[str, Any], *, issues: list[dict[str, Any]] | None, pulls: list[dict[str, Any]] | None,
             work: list[tuple[dict[str, Any], dict[str, Any]]], merged_parts: dict[int, int],
             needs_label: str, default_branch: str | None,
             closed_pulls: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The design as the page shows it: ``ee_design._state`` with each part's
    state, crew and merge request, the counts, the design's own state and its
    last merge request. *issues* and *pulls* are the open-list caches (``None``:
    not usable); *work* the open work items with their crews; *merged_parts*
    ``{part issue: merge request}`` as the merger kept it; *closed_pulls* the
    closed-list cache, whose merged rows into the branch count as well."""
    out = ee_design._state(rec)
    if rec.get("state") not in ee_design.HANDED_OVER_STATES:
        if out.get("state") not in ("designing", "proposed", "handing_over"):
            out["state"] = "designing"  # an odd value in the record is no state
        return out
    branch = rec.get("branch") if isinstance(rec.get("branch"), str) else None
    default = default_branch if isinstance(default_branch, str) and default_branch else None
    open_issues = {i["number"]: i for i in issues or [] if isinstance(i, dict) and _number(i.get("number"))}
    by_issue = {item.get("number"): (crew, item) for crew, item in work if isinstance(item, dict)}
    into_branch = [p for p in pulls or [] if isinstance(p, dict) and branch and p.get("base") == branch
                   and p.get("state", "open") == "open" and _number(p.get("number"))]
    merged_by: dict[int, int] = {}
    for p in closed_pulls or []:
        if isinstance(p, dict) and branch and p.get("base") == branch and p.get("merged_at") and _number(p.get("number")):
            for n in _CLOSES.findall(f"{p.get('title') or ''}\n{p.get('body') or ''}"[:_TEXT_MAX]):
                merged_by.setdefault(int(n), p["number"])
    named_by: dict[int, int] = {}
    for p in into_branch:
        text = f"{p.get('title') or ''}\n{p.get('body') or ''}"[:_TEXT_MAX]
        for n in _CLOSES.findall(text):
            named_by.setdefault(int(n), p["number"])
    for part in out["parts"]:
        n = _number(part.get("issue"))
        if n is None:
            continue
        crew, item = by_issue.get(n, (None, None))
        if isinstance(crew, dict):
            part["crew"] = {"id": str(crew.get("id") or ""), "name": str(crew.get("name") or "")}
        if n in merged_parts or n in merged_by:
            part.update(state="merged", pull=merged_parts[n] if n in merged_parts else merged_by[n])
            continue
        named = named_by.get(n)
        if named is None and item and _number(item.get("pr_number")) and item.get("phase") in _WITH_PULL \
                and any(p["number"] == item["pr_number"] for p in into_branch):
            named = item["pr_number"]
        issue = open_issues.get(n)
        labels = {str(x).casefold() for x in (issue or {}).get("labels") or [] if isinstance(x, str)}
        if issues is not None and issue is None:
            part["state"] = "closed"  # no longer open, and no merge is kept for it
        elif needs_label and needs_label in labels:
            part["state"] = "needs_you"
        elif named is not None:
            part.update(state="pull_open", pull=named)
        elif item:
            part["state"] = "building"
        else:
            part["state"] = "waiting"
    out["merged"] = sum(1 for p in out["parts"] if p.get("state") == "merged")
    # ``target``: the default branch as a merger run recorded it; ``None`` when not known (never guessed).
    final: dict[str, Any] = {"target": default}
    try:
        ctx = ee_steps._binding(rec["binding"])
    except ee_steps.StepError:
        ctx = None
    if ctx and default and branch:
        final["new_url"] = new_request_url(ctx, branch, default)
    is_open = next((p for p in pulls or [] if isinstance(p, dict) and branch and default and p.get("head") == branch
                    and p.get("base") == default and p.get("state", "open") == "open"), None)
    if is_open:
        final.update(pull=_number(is_open.get("number")), url=is_open.get("url") if isinstance(is_open.get("url"), str) else None,
                     state="open")
        out["state"] = "final_open"
        if final["pull"] == rec.get("final_pull") and isinstance(rec.get("final_opened_by"), str):
            final["opened_by"] = rec["final_opened_by"]  # the account the gateway opened it as
    elif out["total"] and out["merged"] == out["total"]:
        out["state"] = "built"
    else:
        out["state"] = "handed_over"
    out["final"] = final
    return out


def _since(stamp: Any) -> float | None:
    """Seconds since an ISO time of a record, ``None`` when it is not one."""
    try:
        at = datetime.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return time.time() - at.timestamp()


def usable(snapshot: dict[str, Any] | None, rec: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The rows of a list cache, or ``None`` when it cannot say anything about
    this design's parts: never read, or written before the hand-over (the part
    issues did not exist then, and "not in the open list" would read as closed)."""
    if snapshot is None:
        return None
    age, since = snapshot.get("age_sec"), _since(rec.get("handed_over_at"))
    if rec.get("state") in ee_design.HANDED_OVER_STATES and (
            not isinstance(age, (int, float)) or isinstance(age, bool) or since is None or age > since):
        return None
    return [r for r in snapshot.get("rows") or [] if isinstance(r, dict)]


def view(rec: dict[str, Any], issues_snap: dict[str, Any] | None, pulls_snap: dict[str, Any] | None,
         work: list[tuple[dict[str, Any], dict[str, Any]]], needs_label: str, default_branch: Any,
         closed_snap: dict[str, Any] | None = None) -> dict[str, Any]:
    """:func:`progress` from the snapshots, never raising: a record this module
    cannot make sense of is shown as it is, without part states."""
    try:
        merged = ee_design.read_merged(rec["binding"], rec["number"]) \
            if rec.get("state") in ee_design.HANDED_OVER_STATES else {}
        out = progress(rec, issues=usable(issues_snap, rec),
                        pulls=None if pulls_snap is None else [p for p in pulls_snap.get("rows") or [] if isinstance(p, dict)],
                        work=work, merged_parts=merged, needs_label=needs_label,
                        default_branch=default_branch if isinstance(default_branch, str) else None,
                        closed_pulls=[p for p in (closed_snap or {}).get("rows") or [] if isinstance(p, dict)])
        # The last merge request: the one the person's click opened, once the merger kept that it merged it.
        last = _number(rec.get("final_pull"))
        if last and out["state"] in ("handed_over", "built") \
                and ee_design.final_merged(rec["binding"], rec["number"]) == last:
            out["state"] = "merged"
            out["final"] = {**out.get("final", {}), "pull": last, "state": "merged"}
        return out
    except Exception:  # noqa: BLE001 - a view must not fail the page for one odd record
        out = ee_design._state(rec)
        out["state"] = out["state"] if out.get("state") in ("designing", "proposed", "handing_over", *HANDED_OVER) else "designing"
        return out


def needs_human_label(settings: dict[str, Any]) -> str:
    """The repository's needs-human label, case-folded, as the needs-you list reads it."""
    return str(settings.get("needs_human_label") or "").strip().casefold()


def of(key: provider.RepoKey, rec: dict[str, Any]) -> dict[str, Any]:
    """:func:`view` of one design of a connected repository, from the caches."""
    from . import ee_needs_you

    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    binding = identity.binding_for(key.host, key.slug)
    crews = ee_needs_you._crews(key.owner, key.repo, root)
    reports, report, _when = ee_merger_report.latest(binding)
    out = view(rec, store.read_issues_snapshot(key.owner, key.repo, root),
               store.read_pulls_snapshot(key.owner, key.repo, root), ee_needs_you._work(key.owner, key.repo, root, crews),
               needs_human_label(ee_needs_you._settings(key.owner, key.repo, root)),
               (ee_needs_you._facts(binding) or {}).get("default_branch") or (report or {}).get("default_branch") or None,
               ee_needs_you.closed_snapshot(key, root))
    # Whether the merger says what it merged: without it, and with no merged row in the closed
    # list cache, a part that was merged reads "closed".
    return {**out, "merger_report": reports} if out.get("state") in HANDED_OVER else out


def designs(binding: str | None) -> dict[int, dict[str, Any]]:
    """Every design record of *binding*, by the designed issue's number."""
    out: dict[int, dict[str, Any]] = {}
    for name in ee_design.record_names(binding) if binding else []:
        number = int(ee_design._RECORD_NAME_RE.match(name).group(1))
        rec = ee_design.read_record(binding, number)
        if rec:
            out[number] = rec
    return out

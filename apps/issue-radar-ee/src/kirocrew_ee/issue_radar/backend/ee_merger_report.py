"""The merger's report: what a merger run says it did, in fields (issue #79).

A merger step, whatever its kind, ends a run with a ``report``: a ``command``
step (the factory's merger, a file in the repository) as the ``report`` key of
its last output line, the built-in merger as the ``report`` key of its result.
The step runner keeps it, cleaned by :func:`clean`, in the run record. This
module is the ONE reader of it. The screens parse no sentence of a merger::

    {"version": 1, "default_branch": "main",
     "waiting": [{"number", "head", "target", "reason": "approval", "url", "title"}],
     "merged":  [{"number", "head", "target", "merge_commit", "closes": [int], "by", "at"}],
     "blocked": [{"number", "head", "target", "kind", "text", "url", "title"}]}

``waiting`` is every open change that is ready in every respect except a
person's approval; ``merged`` every change that run merged, with the branch it
went into and the issues it closed; ``blocked`` (#100, optional: an older merger has
none) every open change no crew can clear, with what a person fixes (``kind``:
``infra`` a review that failed twice for infrastructure, ``forge`` a merge the forge
refused, ``setup`` a CI variable or runner missing) and the refusal it posted.
Who reads what:

=====================================  ==========================================
the needs-you list, row "Approve"      ``waiting`` of the newest run that reports
the needs-you list, row "Fix"          ``blocked`` of the newest run that reports
the Overview's "merged" count          ``merged``, over all runs, once per
                                       ``(number, head)``
a design's parts, "built"              ``merged`` whose ``closes`` names a part and
                                       whose ``target`` is the design's branch,
                                       kept in ``designs/<binding>/<n>.merged.json``
=====================================  ==========================================

A report is what a merger SAYS. Nothing is merged, approved or closed from it:
it only decides what a screen shows. Only a run that ended well is read. A
``command`` merger's run with no report, or a report of a version this build does
not know, is "the merger does not report" (:func:`latest`), never a zero.
"""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

VERSION = 1
#: Entries kept of each list of one run. A merger looks at 100 changes a run at most.
ENTRIES_MAX = 100
#: What ``blocked[].kind`` may say; any other kind is left out.
BLOCKED_KINDS = ("infra", "forge", "setup")
#: The runs looked at for the newest report: one failed run does not empty the list.
RUNS_LOOKED_AT = 5

_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_AT = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z$")
_URL = re.compile(r"^https://[A-Za-z0-9.-]+(?::\d{1,5})?/[A-Za-z0-9._~/%#?&=+:@!,;-]*$")


def _number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 10**9 else None


def _line(value: Any, limit: int) -> str:
    """One line of forge text without control characters, cut to *limit*."""
    if not isinstance(value, str):
        return ""
    return "".join(ch if ch.isprintable() else " " for ch in value).strip()[:limit]


def _branch(value: Any) -> str:
    text = _line(value, 255)
    return text if text and text == value else ""


def clean(value: Any) -> dict[str, Any] | None:
    """*value* as a report this build keeps, or ``None`` when it is no report.

    A version this build does not know is kept as ``{"version": n}`` alone, so a
    reader can say so. An entry that is not of the contract's shape is left out;
    the lists must be there (a merger that omits one did not look)."""
    if not isinstance(value, dict):
        return None
    version = value.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        return None
    if version != VERSION:
        return {"version": version}
    waiting, merged = value.get("waiting"), value.get("merged")
    if not isinstance(waiting, list) or not isinstance(merged, list):
        return None
    out: dict[str, Any] = {"version": VERSION, "default_branch": _branch(value.get("default_branch")),
                           "waiting": [], "merged": [], "blocked": []}
    blocked = value.get("blocked")
    for row in (blocked if isinstance(blocked, list) else [])[:ENTRIES_MAX]:
        row = row if isinstance(row, dict) else {}
        number, head, target = _number(row.get("number")), row.get("head"), _branch(row.get("target"))
        kind, text = row.get("kind"), _line(row.get("text"), 300)
        if (number is None or not isinstance(head, str) or not _SHA.match(head) or not target
                or kind not in BLOCKED_KINDS or not text):
            continue
        url = row.get("url")
        out["blocked"].append({"number": number, "head": head, "target": target, "kind": kind, "text": text,
                               "url": url if isinstance(url, str) and len(url) <= 500 and _URL.match(url) else "",
                               "title": _line(row.get("title"), 300)})
    for row in waiting[:ENTRIES_MAX]:
        row = row if isinstance(row, dict) else {}
        number, head, target = _number(row.get("number")), row.get("head"), _branch(row.get("target"))
        reason = _line(row.get("reason"), 40)
        if number is None or not isinstance(head, str) or not _SHA.match(head) or not target or not reason:
            continue
        url = row.get("url")
        out["waiting"].append({"number": number, "head": head, "target": target, "reason": reason,
                               "url": url if isinstance(url, str) and len(url) <= 500 and _URL.match(url) else "",
                               "title": _line(row.get("title"), 300)})
    for row in merged[:ENTRIES_MAX]:
        row = row if isinstance(row, dict) else {}
        number, head, target = _number(row.get("number")), row.get("head"), _branch(row.get("target"))
        if number is None or not isinstance(head, str) or not _SHA.match(head) or not target:
            continue
        commit, at, closes = row.get("merge_commit"), row.get("at"), row.get("closes")
        out["merged"].append({
            "number": number, "head": head, "target": target,
            "merge_commit": commit if isinstance(commit, str) and _SHA.match(commit) else None,
            "closes": sorted({n for n in (closes if isinstance(closes, list) else [])[:50] if _number(n)}),
            "by": _line(row.get("by"), 255),
            "at": at if isinstance(at, str) and _AT.match(at) else ""})
    return out


def of(run: Any) -> dict[str, Any] | None:
    """The version-1 report of one run record, or ``None``."""
    report = clean(run.get("report")) if isinstance(run, dict) else None
    return report if report and report["version"] == VERSION else None


def _runs(binding: str, limit: int | None) -> list[dict[str, Any]]:
    from . import ee_steps

    try:
        return ee_steps.read_runs(binding, "merger", limit=limit)
    except OSError:
        return []


def latest(binding: str | None) -> tuple[str, dict[str, Any] | None, str]:
    """``(state, report, when)`` of the newest merger run that ended well, among
    the last :data:`RUNS_LOOKED_AT`. A run that failed or was refused says
    nothing, whatever it wrote. *state* is

    ``ok``               *report* is that run's report and *when* its end;
    ``unknown_version``  its report is of a version this build cannot read;
    ``none``             it is a ``command`` merger's run and has no report: "the
                         merger does not report";
    ``words``            it is a record of the app's own merger from before it
                         reported (or of the old sweep): read from its words;
    ``failed``           the merger ran and no run ended well;
    ``no_runs``          no run is recorded (or there is no binding).
    """
    runs = _runs(binding, RUNS_LOOKED_AT) if binding else []
    if not runs:
        return "no_runs", None, ""
    for run in runs:
        if run.get("outcome") != "ok":
            continue
        report = clean(run.get("report"))
        if report is None:
            return ("none" if run.get("kind") == "command" else "words"), None, ""
        if report["version"] != VERSION:
            return "unknown_version", None, ""
        return "ok", report, str(run.get("ended_at") or "")
    return "failed", None, ""


#: A line of a merger run's ``actions``: why it did not merge a change ("refused !3: T2 ...").
_REFUSED = re.compile(r"^refused (?:\S*?)[!#](\d+): (.+)$")


def refusals(binding: str | None) -> dict[int, str]:
    """``{number: why}``: what the run :func:`latest` reads said about each change it did not
    merge, in its own words (#339: the Approve row says why a person is needed). Empty when
    that run has no such lines (the built-in merger keeps its notes in ``summary``)."""
    for run in _runs(binding, RUNS_LOOKED_AT) if binding else []:
        if run.get("outcome") != "ok":
            continue
        out: dict[int, str] = {}
        for line in run.get("actions") if isinstance(run.get("actions"), list) else []:
            m = _REFUSED.match(line) if isinstance(line, str) else None
            if m:
                out.setdefault(int(m[1]), m[2])
        return out
    return {}


def merged(binding: str | None, runs: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Every merge the reports of the run log name (*runs*, newest first, when the
    caller has read it), oldest first, once per ``(number, head)``. An entry
    without a time of its own takes its run's end."""
    seen: set[tuple[int, str]] = set()
    out = []
    if runs is None:
        runs = _runs(binding, None) if binding else []
    for run in reversed(runs):
        if run.get("outcome") != "ok":
            continue
        for entry in (of(run) or {}).get("merged") or []:
            mark = (entry["number"], entry["head"])
            if mark not in seen:
                seen.add(mark)
                out.append({**entry, "at": entry["at"] or str(run.get("ended_at") or "")})
    return out


def keep(binding: str, report: Any) -> None:
    """Called by the step runner with a merger run's cleaned report: keep, for the
    designs of *binding*, which parts that run merged and whether a design's last
    merge request was merged (``designs/<binding>/<n>.merged.json``; the run log
    forgets after its last runs). Only the issue page and the needs-you list read
    that file. Never raises."""
    try:
        from . import ee_design

        report = clean(report)
        if not report or report["version"] != VERSION or not report["merged"]:
            return
        for number, branch in ee_design.handed_over(binding):
            rec = ee_design.read_record(binding, number) or {}
            proposal = rec.get("proposal") if isinstance(rec.get("proposal"), dict) else {}
            listed = proposal.get("parts") if isinstance(proposal.get("parts"), list) else []
            parts = {p.get("issue") for p in listed if isinstance(p, dict)}
            for entry in report["merged"]:
                if entry["target"] == branch:
                    ee_design.note_merged(binding, number, entry["number"], [n for n in entry["closes"] if n in parts])
        default = report["default_branch"]
        if default:
            ee_design.note_final_merged(binding, {e["number"] for e in report["merged"] if e["target"] == default})
    except Exception:  # noqa: BLE001 - a view's bookkeeping never fails a run
        logger.warning("issue-radar-ee: could not keep what the merger's report says of the designs", exc_info=True)

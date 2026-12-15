"""What the forge adapters (gitlab.py, github.py) share.

Both adapters return the same shape from ``collect_<forge>(base, token, project, days)``:

    {"issues": {iid: {title, state, tier, url, created, closed, updated, lead_ms, mrs}},
     "mrs":    {iid: {iid, issue, state, created, updated, merged, url, ci_ms, queued_ms,
                      approval_wait_ms, human_events, human_ts}},
     "attempts": [CI agent attempts from kiro-usage records], "error": str, "calls": int}

so metrics.py never needs to know which forge it came from. A merge request here is a
GitLab merge request or a GitHub pull request.

The usage records are the ``kiro-usage/<job id>-<step>.json`` files written by the
factory's review/kiro-run.sh (schema ``kirocrew.ci-usage/v1``) and kept as CI job
artifacts. Anyone who can push shapes them, so every field is coerced here.
"""

from __future__ import annotations

import http.client
import io
import json
import math
import re
import threading
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from typing import Any, Callable

USAGE_SCHEMA = "kirocrew.ci-usage/v1"
# An issue number has at most 9 digits: a longer one in a description someone outside wrote is
# no reference at all, so int() never meets thousands of digits (review of !634).
_CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d{1,9})(?!\d)", re.I)
_BRANCH_ISSUE = re.compile(r"(?:^|[/_-])issue[-_]?(\d{1,9})\b", re.I)
_TIER = re.compile(r"^(?:tier\s*[:/_ -]*\s*)?T?([1-5])$", re.I)  # T2, tier::2, tier: T2; T5 the factory's own (#87)
BOT_USERS = {"kirocrew-bot", "ghost", "alert-bot"}
# GitLab project/group access tokens and CI bots; GitHub Apps and Actions ("name[bot]").
_BOT_PATTERN = re.compile(r"^(?:project|group)_\d+_bot|\[bot\]$", re.I)
# Bounds that keep one dashboard refresh from turning into thousands of calls. The gateway's
# background read (reader.py, #569) has no deadline; a direct call keeps this one.
DEADLINE_S = 60.0
MAX_MRS = 1000  # above what a factory makes in 30 days (#322: 340 on the owner's project)
MAX_ISSUES_PER_MR = 20  # #607: the closing references of one merge request that are counted
#: #607 (review of !634, round 6): the items one list of a read takes, at most (issues, pull
#: requests, runs, a pull request's reviews or comments). Far above what a factory makes in a
#: window; a list that reaches it is cut, and the read says it is partial.
MAX_LIST = 10_000
MAX_CREDITS_PER_RECORD = 100_000.0
MAX_ARCHIVE_BYTES = 5_000_000  # a CI job's artifact archive; kiro-usage jobs keep ~50 KB
MAX_RECORD_BYTES = 64_000
# #569: what one archive may unpack to, in all, and how many records it may give. Records are
# kept on disk and read back each round, so an archive a pull request's branch can shape must
# not fill the gateway's memory or disk. A review job writes one to a few records of ~1 KB.
MAX_ARCHIVE_RECORDS = 50
MAX_ARCHIVE_UNPACKED_BYTES = 1_000_000
#: #569: the usage records one read of one repository may take, from all its archives together;
#: past it the read stops reading archives and says it is partial. Usage archives per run (GitHub).
MAX_READ_RECORDS = 20_000
MAX_USAGE_ARTIFACTS_PER_RUN = 10
#: #569: the only fields of a usage record that are read (ci_attempt and the adapters' job match);
#: nothing else of a record is kept, in memory or on disk, and a text field is cut to 200 characters.
USAGE_FIELDS = ("schema", "step", "forge", "job_id", "job_name", "pipeline_id", "mr_iid", "credits", "metered",
                "agent_ms", "started_at_ms", "finished_at_ms", "exit_code", "model", "session_id")
ARTIFACT_WORKERS = 8
MAX_USAGE_CACHE = 20_000
_STEPS = ("review", "fix", "agent", "replay")
# A replay job (factory-replay, #87) writes several records, `<job>-<name>-replay.json`.
_TAGGED = ("replay",)
# (forge, base, project, job or artifact id) -> kiro-usage records of a finished job; never stale.
_USAGE_CACHE: dict[tuple[str, ...], list[dict[str, Any]]] = {}


class Deadline(Exception):
    """The collection ran past DEADLINE_S; what was read so far is returned."""


class ReadBudget:
    """How many usage records one read of one repository has taken (#569), shared by its threads."""

    def __init__(self, limit: int | None = None) -> None:
        self.limit = MAX_READ_RECORDS if limit is None else limit
        self.used = 0
        self._lock = threading.Lock()

    def take(self, n: int) -> None:
        with self._lock:
            if self.used + n > self.limit:
                raise BudgetSpent(self.limit)
            self.used += n


class BudgetSpent(Deadline):
    """The read took MAX_READ_RECORDS usage records: it is cut short like a deadline (#569)."""

    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit


class ArchiveTooLarge(ValueError):
    """A usage archive past MAX_ARCHIVE_RECORDS or MAX_ARCHIVE_UNPACKED_BYTES (#569): none of its
    records is kept, and it is not asked for again, like an archive that expired."""


class GraphQLError(ValueError):
    """The forge answered a GraphQL query with errors (their text is not shown: it may echo input)."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects: urllib would resend the token header to the new host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, D102
        return None


OPENER = urllib.request.build_opener(NoRedirect)

ERRORS = (Deadline, urllib.error.URLError, http.client.HTTPException, OSError, ValueError, KeyError,
          TypeError, AttributeError)


def num(raw: Any, hi: float = MAX_CREDITS_PER_RECORD) -> float:
    """A finite, non-negative, bounded number from untrusted JSON, else 0."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0.0
    v = float(raw)
    return v if math.isfinite(v) and 0 <= v <= hi else 0.0


def safe_error(exc: BaseException, forge: str = "GitLab") -> str:
    """An error line for the UI that never echoes headers, bodies or file contents."""
    if isinstance(exc, BudgetSpent):
        return f"stopped after {exc.limit} usage records, showing partial data"
    if isinstance(exc, Deadline):
        return f"stopped after {int(DEADLINE_S)} s, showing partial data"
    if isinstance(exc, GraphQLError):
        return f"{forge} GraphQL query failed"
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} from {forge}"
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason if isinstance(exc.reason, str) else type(exc.reason).__name__
        return f"cannot reach {forge} ({str(reason)[:80]})"
    if isinstance(exc, OSError):
        return f"cannot reach {forge} (timeout or connection error)"
    return f"unexpected {forge} response ({type(exc).__name__})"


#: Why the code host could not be read at all (#307): the page says each in its own words.
CAUSES = ("sign_in", "token", "not_found", "timeout", "other")


def error_cause(exc: BaseException) -> str:
    """The cause of a failed first read, one of :data:`CAUSES`.

    A temporary redirect is a sign-in page in front of the API (redirects are never followed);
    401 and 403 are a refused token; 404 a project that is not found (or not visible to
    the token); the deadline or a socket timeout is no answer in time."""
    if isinstance(exc, Deadline):
        return "timeout"
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (302, 303, 307):  # a sign-in page; a permanent move (301, 308) is an address to fix
            return "sign_in"
        return {401: "token", 403: "token", 404: "not_found"}.get(exc.code, "other")
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        return "timeout" if isinstance(reason, TimeoutError) or "timed out" in str(reason) else "other"
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "other"


def unread_error(exc: BaseException, forge: str = "GitLab") -> str:
    """The error line of a first read that failed: :func:`safe_error`, but a deadline with
    nothing read shows no "partial data" (there is none)."""
    return f"no answer within {int(DEADLINE_S)} s" if isinstance(exc, Deadline) else safe_error(exc, forge)


def unread(error: str, cause: str, **extra: Any) -> dict[str, Any]:
    """The result of a collection that read nothing from the code host (#307)."""
    return {"issues": {}, "mrs": {}, "attempts": [], "error": error, "unread": True, "cause": cause,
            "calls": 0, **extra}


def join_errors(errors: list[str]) -> str:
    """The first error once and, when more requests failed, how many (#569): "(+N more)" counts
    failed requests only. A read cut short ("stopped after ...", the deadline) is said first and
    never counted: the jobs it did not reach are not errors."""
    stop = next((e for e in errors if e.startswith("stopped after")), "")
    failed = [e for e in errors if not e.startswith("stopped after")]
    if stop:
        return stop if not failed else f"{stop} (+{len(failed)} more)"
    if not failed:
        return ""
    return failed[0] if len(failed) == 1 else f"{failed[0]} (+{len(failed) - 1} more)"


def ts(raw: Any) -> float | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def is_bot(user: str, extra: frozenset[str] | set[str] = frozenset()) -> bool:
    """A bot account: the built-in names, token and App accounts, or one of the repository's
    machine accounts the radar names (*extra*, case-folded: its crews, triager, merger and
    automation, #548). Logins on GitHub and GitLab are not case-sensitive."""
    return user in BOT_USERS or user.casefold() in extra or bool(_BOT_PATTERN.search(user))


def tier_of(labels: list[Any]) -> str:
    return next(("T" + m.group(1) for lab in labels if (m := _TIER.match(str(lab)))), "")


def mr_issues(description: str | None, branch: str | None) -> list[int]:
    """Every issue a merge request closes (#607): each ``Closes #N`` of the description, in order,
    or else ``issue-N`` in the branch. A merge request that closes five issues counts for all five."""
    out = mr_closes(description)
    if not out and (m := _BRANCH_ISSUE.search(branch or "")):
        out.append(int(m.group(1)))
    return out[:MAX_ISSUES_PER_MR]


def mr_closes(description: str | None) -> list[int]:
    """The issues a merge request's description actually closes -- each ``Closes #N``, in order.
    The ``issue-N`` branch fallback is deliberately left out: a branch name links an MR to an
    issue for display but expresses no closing intent, so a merge of it must not be read as the
    issue being done (#606, review of !657, ``corruption``)."""
    out: list[int] = []
    for m in _CLOSES.finditer(description or ""):
        n = int(m.group(1))
        if n not in out:
            out.append(n)
    return out[:MAX_ISSUES_PER_MR]


def shared(attempt: dict[str, Any], issues: list[int]) -> list[dict[str, Any]]:
    """One CI attempt of a merge request that closes several issues (#607): still one run, and
    ``issues`` names them all. Only the per-issue rows split its cost (metrics.build); every
    count, breakdown and wait counts the run once."""
    if len(issues) > 1:
        attempt["issues"] = list(issues)
    return [attempt]


def size(raw: Any) -> float:
    """An artifact size; GraphQL returns BigInt as a string. Unknown counts as 0."""
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return v if math.isfinite(v) else float("inf")


def usage_from_zip(body: bytes, name_ok: Callable[[str, str], bool],
                   budget: ReadBudget | None = None) -> list[dict[str, Any]]:
    """The kiro-usage/*.json records in one artifact archive.

    ``name_ok(name, step)`` decides whether a member belongs to the job or run the
    archive was downloaded for, so one job cannot plant records under another's id.
    """
    out = []
    unpacked = 0
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        for info in z.infolist():
            name = info.filename
            if not (name.startswith("kiro-usage/") and name.endswith(".json")) or info.file_size > MAX_RECORD_BYTES:
                continue
            step = name.rsplit("-", 1)[-1].removesuffix(".json")
            if step not in _STEPS or not name_ok(name, step):
                continue
            # #569: the bounds of the whole archive, before a member is unpacked (zipfile stops a
            # member at its declared file_size, so the sum of those is what is read).
            unpacked += info.file_size
            if len(out) >= MAX_ARCHIVE_RECORDS or unpacked > MAX_ARCHIVE_UNPACKED_BYTES:
                raise ArchiveTooLarge(f"usage archive over its bound ({MAX_ARCHIVE_RECORDS} records, "
                                 f"{MAX_ARCHIVE_UNPACKED_BYTES} bytes unpacked)")
            try:
                rec = json.loads(z.read(info))
            except ValueError:
                continue
            if isinstance(rec, dict):
                tag = {"_tag": name.rsplit("/", 1)[-1].removesuffix(".json")[:200]} if step in _TAGGED else {}
                out.append({**_kept_fields(rec), "_step": step, **tag})
    if budget is not None and out:
        budget.take(len(out))
    return out


def _kept_fields(rec: dict[str, Any]) -> dict[str, Any]:
    """Only USAGE_FIELDS of a record, each a number, a bool or a text of at most 200 characters."""
    out: dict[str, Any] = {}
    for k in USAGE_FIELDS:
        v = rec.get(k)
        if isinstance(v, str):
            out[k] = v[:200]
        elif isinstance(v, (bool, int, float)) or v is None:
            if v is not None:
                out[k] = v
    return out


def cache_usage(key: tuple[str, ...], finished: bool, read: Callable[[], list[dict[str, Any]]]
                ) -> list[dict[str, Any]]:
    """Records of one job, read once when the job has finished (its artifacts never change)."""
    recs = _USAGE_CACHE.get(key)
    if recs is not None:
        return recs
    try:
        recs = read()
    except urllib.error.HTTPError as exc:
        if exc.code not in (404, 410):  # the archive expired: nothing to read now or later
            raise
        recs = []
    except ArchiveTooLarge:  # #569: past the bound: no record of it, now or later
        recs = []
    if finished:
        if len(_USAGE_CACHE) >= MAX_USAGE_CACHE:
            _USAGE_CACHE.clear()
        _USAGE_CACHE[key] = recs
    return recs


#: #608: what a CI job's agent did, by the factory's job names; the CI stage names ("test",
#: "factory") said where the job ran, not what it was.
REVIEW_CI_STAGE = "AI review (CI)"
REPLAY_CI_STAGE = "Replay (CI)"


def ci_stage(job: dict[str, Any], step: str = "agent") -> str:
    """The stage of a CI job's agent run: an AI review, a replay, or ``CI: <stage>`` for any other."""
    name = str(job.get("name") or "")
    if name.startswith(("ai-review", "review-")):
        return REVIEW_CI_STAGE
    if "replay" in name or job.get("stage") == "factory":
        return REPLAY_CI_STAGE
    return f"CI: {job.get('stage') or step}"


# Line-local whitespace only: `\s` crosses newlines, and a newline-heavy comment then makes the
# match revisit the rest of the body from every line (review of !665, round 3).
_OVERRIDE = re.compile(r"(?m)^[ \t]*/factory[ \t]+override\b")


def human_step(body: str, system: bool = False) -> bool:
    """#608: a code-host event that is a person's step: an approval (GitLab's system note
    "approved this merge request") or a `/factory override` command. Any other comment is not."""
    if system:
        return body.startswith("approved this merge request")
    return bool(_OVERRIDE.search(body))


#: #608: a review run the job's timeout cut (`timeout` exits 124; a cancelled job ends on TERM, 143).
TIMED_OUT_EXITS = (124, 143)


def ci_attempt(rec: dict[str, Any], job: dict[str, Any], issue: int | None, mr: int) -> dict[str, Any]:
    """A CI agent attempt from one kiro-usage record and the job it came from."""
    step = rec.get("_step") or "agent"
    end = num(rec.get("finished_at_ms"), 1e13) / 1000.0 or ts(job.get("finished_at")) or 0.0
    start = num(rec.get("started_at_ms"), 1e13) / 1000.0 or end
    return {
        "id": f"ci:{job.get('id')}:{step}" + (f":{rec['_tag']}" if rec.get("_tag") else ""), "ts": start, "end": end, "source": "ci",
        "slot": f"ci:{job.get('name')}", "session": str(rec.get("session_id") or "")[:120],
        "agent": str(job.get("name") or rec.get("job_name") or "")[:120],
        "model": str(rec.get("model") or "")[:120],
        "credits": num(rec.get("credits")),
        "metered": bool(rec.get("metered")) and isinstance(rec.get("credits"), (int, float)),
        "agent_ms": int(num(rec.get("agent_ms"), 86_400_000)),
        "outcome": "end_turn" if rec.get("exit_code") == 0 else "failed",
        "issue": issue, "mr": mr, "stage": ci_stage(job, step), "attribution": "ci",
        "human": False, "queued_ms": int(num(job.get("queued_duration"), 86400) * 1000),
        "timed_out": rec.get("exit_code") in TIMED_OUT_EXITS or rec.get("stop_reason") in ("cancelled", "timeout"),
    }


def window(res: dict[str, Any] | None, since: float, until: float | None = None) -> dict[str, Any] | None:
    """A collect result cut to a shorter window, so one 30-day fetch serves every window.

    Issues and MRs not updated since ``since`` drop out (what the forge's updated-since
    filter would have returned) and human events are recounted from their timestamps,
    up to ``until`` when a single past day is shown.
    Attempts stay whole: metrics.build and the attempts route filter them by end time.
    """
    if res is None:
        return None
    hi = until if until is not None else float("inf")
    mrs = {}
    for k, m in res.get("mrs", {}).items():
        if (m.get("updated") or m.get("created") or 0) < since:
            continue
        mrs[k] = {**m, "human_events": sum(1 for t in m.get("human_ts", []) if t is None or since <= t <= hi)}
    issues = {k: v for k, v in res.get("issues", {}).items() if (v.get("updated") or v.get("created") or 0) >= since}
    return {**res, "issues": issues, "mrs": mrs}


def issue_row(title: Any, state: Any, labels: list[Any], url: Any, created_raw: Any, closed_raw: Any,
              updated_raw: Any) -> dict[str, Any]:
    created, closed = ts(created_raw), ts(closed_raw)
    return {
        "title": str(title or ""), "state": str(state or ""), "tier": tier_of(labels),
        "url": str(url or ""), "created": created, "closed": closed, "updated": ts(updated_raw),
        "lead_ms": int((closed - created) * 1000) if created and closed else None,
        "mrs": [],
    }

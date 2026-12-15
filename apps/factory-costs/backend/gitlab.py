"""GitLab side: issues, MRs, CI jobs, CI agent usage artifacts, human wait.

The GitLab adapter (see common.py for the shape both adapters return).

Read-only calls with a read_api token: REST v4 for issues and artifacts; GraphQL for MRs: a
light list (iid, state, updatedAt; 100 per call, newest first), then each MR's pipelines, jobs
and notes five MRs per call, a few calls at a time (#322: 100 MRs with all that in one call
took about 30 s on a busy project). What was read is kept on disk (mrstore.py) and read back
at start: once a whole window was read, a refresh lists only what was updated since the newest
record, and asks again for that and for the open MRs. Everything here is time and
identity that Kiro Crew cannot see on its own:
  * MR -> issue (``Closes #N`` in the description, or ``issue-N`` in the branch);
  * CI job durations and queue time;
  * ``kiro-usage/<job>-<step>.json`` artifacts written by the factory's review/kiro-run.sh
    (schema ``kirocrew.ci-usage/v1``) -> CI agent attempts with exact credits;
  * human wait: from the last green pipeline to merge (the MR was ready and only a
    person could move it), and human events = approvals and `/factory override` commands by
    non-bot users in the window (#608: other comments are not a person's step).

One refresh is bounded (DEADLINE_S, MAX_MRS); an MR's notes and pipelines are read page by page
to the end (#607), and it keeps what it read
when a later call fails or the time runs out (``mrs_reach``); it never follows redirects, so the token only ever goes to the configured host. A code host behind single sign-on is
called through the local sign-in proxy (``via``) the radar names for it (via.py, #306). Error strings are
built by common.safe_error() and never echo headers, bodies or file contents.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from . import common, mrstore
from . import via as _via
from .common import (  # noqa: F401 - re-exported: tests and older callers use gitlab.<name>
    _STEPS, _USAGE_CACHE, ARTIFACT_WORKERS, BOT_USERS, DEADLINE_S, ERRORS as _ERRORS, MAX_ARCHIVE_BYTES,
    MAX_MRS, MAX_RECORD_BYTES, USAGE_SCHEMA, ArchiveTooLarge, Deadline, GraphQLError, window,
)
from .common import OPENER as _OPENER
from .common import num as _num
from .common import size as _size
from .common import ts as _ts

FORGE = "GitLab"
#: MRs per detail query, and detail queries at a time (#322: 5 MRs took 4-5 s, 100 took 32 s).
MR_PAGE = 5
MR_WORKERS = min(4, ARTIFACT_WORKERS)
#: #607: the follow-up pages of one merge request's notes and pipelines a read takes, at most
#: (100 notes or 20 pipelines a page: 2,000 notes, 400 pipelines); past it the MR is incomplete.
MAX_MORE_PAGES = 20
#: The review agents' CI jobs (ai-review-<model>): kiro-run.sh writes their usage records as
#: artifacts. Not review-comment-<model>, which posts the comment and keeps no usage file.
_REVIEW_JOB = re.compile(r"^ai-review-", re.I)
#: #569: the only jobs whose archive can hold a usage record, so the only archives downloaded:
#: the review agents and the replay's review and triage. factory-plan, factory-replay-plan and
#: factory-replay-merger keep none.
USAGE_JOB = re.compile(r"^(?:ai-review|factory-replay-review|factory-replay-triage)", re.I)
#: Pipeline states after which its jobs, durations and artifacts do not change.
_DONE = {"success", "failed", "canceled", "skipped", "manual"}


def safe_error(exc: BaseException) -> str:
    return common.safe_error(exc, FORGE)


class GitLab:
    def __init__(self, base: str, token: str, project: str, timeout: float = 10.0,
                 deadline_s: float = DEADLINE_S, via: str | None = None) -> None:
        self.base = base.rstrip("/")
        # #306: a code host behind single sign-on is called through the forge's local sign-in
        # proxy (via.py); self.base stays the code host's address for the store and the links.
        self.via = via
        self.send = via or self.base
        self.api = self.send + "/api/v4"
        self.token = token
        self.project_ref = str(project)
        self.project = urllib.parse.quote(str(project), safe="")
        self.timeout = timeout
        self.deadline = time.monotonic() + deadline_s
        self.calls = 0
        self._calls_lock = threading.Lock()
        # Set by merge_requests: what stopped it (an error line, or "") and, when it did not read
        # the whole window, the updatedAt of the oldest MR up to which every newer one was read.
        self.mr_error = ""
        self.mrs_reach: float | None = None
        self.store = mrstore.Store(self.base, self.project_ref)
        #: #569: called with (merge requests read, to read, CI records read, to read) as it goes.
        self.progress: Any = None
        #: #569: an event that ends the read at its next request (the loop was stopped).
        self.cancel: Any = None
        #: #569: the usage records this read may still take, from all its archives together.
        self.budget = common.ReadBudget()
        #: #607: the ids of the review jobs (``ai-review-*``), whose one record is read as one file.
        self.review_jobs: set[str] = set()
        #: #607: the lists this read cut at common.MAX_LIST, said as errors (the read is partial).
        self.cut: list[str] = []
        #: #607: merge requests cut at the page bound and not changed since: no follow-up pages.
        self.no_more: set[str] = set()

    def _tell(self, **counts: int) -> None:
        if self.progress is not None:
            try:
                self.progress(**counts)
            except Exception:  # noqa: BLE001 - a progress line never stops a read
                pass

    def _open(self, req: urllib.request.Request, max_bytes: int | None = None) -> tuple[bytes, str]:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Deadline()
        if self.cancel is not None and self.cancel.is_set():
            raise Deadline()
        with self._calls_lock:
            self.calls += 1
        opener = _via.OPENER if self.via else _OPENER
        with opener.open(req, timeout=min(self.timeout, left)) as resp:  # noqa: S310 - http(s) checked in routes
            body = resp.read(max_bytes + 1) if max_bytes else resp.read()
            ctype = resp.headers.get("Content-Type", "")
        if max_bytes and len(body) > max_bytes:
            raise ValueError("response too large")
        return body, ctype

    def _get(self, path: str, **params: Any) -> Any:
        q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"{self.api}/projects/{self.project}{path}" + (f"?{q}" if q else "")
        body, ctype = self._open(urllib.request.Request(url, headers={"PRIVATE-TOKEN": self.token}))
        return json.loads(body) if "json" in ctype or body[:1] in (b"{", b"[") else body

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(self.send + "/api/graphql",
                                     data=json.dumps({"query": query, "variables": variables}).encode(),
                                     headers={"PRIVATE-TOKEN": self.token, "Content-Type": "application/json"})
        body, _ = self._open(req)
        res = json.loads(body)
        if not isinstance(res, dict) or res.get("errors") or not isinstance(res.get("data"), dict):
            raise GraphQLError()
        return res["data"]

    def project_path(self) -> str:
        """GraphQL addresses a project by its full path; a numeric id is looked up once."""
        if not self.project_ref.isdigit():
            return self.project_ref
        return str(self._get("")["path_with_namespace"])

    def merge_requests(self, since_iso: str) -> list[dict[str, Any]]:
        """MRs updated since, newest first, each with its pipelines, jobs and notes, in REST names.

        Reads through self.store (load it first to start from disk). Raises when not even the
        first page of the list could be read. Any later failure (a page of the list, a detail
        query, the deadline) keeps what was read: mr_error says what stopped it, mrs_reach how
        far back the MRs read without a gap reach.
        """
        st = self.store
        path = self.project_path()
        # Once a whole window was read, only what changed since the newest record is listed.
        incremental = bool(st.complete_from and st.newest and st.complete_from <= since_iso)
        list_since = since_iso
        if incremental:
            list_since = max(since_iso, datetime.fromtimestamp((_ts(st.newest) or 0) - 1, timezone.utc)
                             .strftime("%Y-%m-%dT%H:%M:%SZ"))
        listed: list[tuple[int, str, str]] = []  # (iid, state, updatedAt), newest first
        cursor = None
        listed_all = False
        while len(listed) < MAX_MRS:
            try:
                data = self._graphql(_MR_LIST, {"p": path, "since": list_since, "after": cursor})
            except _ERRORS as exc:
                if not listed and not st.mrs:
                    raise
                self.mr_error = safe_error(exc)
                break
            conn = ((data.get("project") or {}).get("mergeRequests")) or {}
            listed += [(int(n["iid"]), str(n.get("state") or ""), str(n.get("updatedAt") or ""))
                       for n in _nodes(conn)]
            info = conn.get("pageInfo") or {}
            if not info.get("hasNextPage"):
                listed_all = True
                break
            cursor = info.get("endCursor")
        listed = listed[:MAX_MRS]

        def fresh(iid: int, state: str, updated: str) -> bool:
            """Kept as it is: merged or closed, not updated since, and every pipeline of it done."""
            kept = st.mrs.get(str(iid))
            return bool(kept and updated and kept.get("updated_at") == updated and state in ("merged", "closed")
                        and not (kept.get("incomplete") and not kept.get("capped"))  # #607: a failed page is tried again
                        and all(p.get("status") in _DONE for p in kept.get("pipelines") or []))

        need = [iid for iid, state, updated in listed if not fresh(iid, state, updated)]
        # An open MR's pipelines run on without a new updatedAt: it is asked for every time.
        listed_ids = {iid for iid, _s, _u in listed}
        # So is a merged one whose pipeline was still running when it was read.
        # Review of !634, round 6: an MR cut at the page bound and not changed since gets no
        # follow-up pages again (an open one is still read, for its newest pipelines).
        self.no_more = {str(iid) for iid, _s, updated in listed
                        if (st.mrs.get(str(iid)) or {}).get("capped") and (st.mrs.get(str(iid)) or {}).get("updated_at") == updated}
        need += [int(k) for k, m in st.mrs.items() if int(k) not in listed_ids
                 and (m.get("updated_at") or since_iso) >= since_iso
                 and (m.get("state") == "opened" or (m.get("incomplete") and not m.get("capped"))  # #607: a failed page
                      or any(p.get("status") not in _DONE for p in m.get("pipelines") or []))]

        def detail(iids: list[int]) -> list[dict[str, Any]]:
            data = self._graphql(_MR_QUERY, {"p": path, "iids": [str(i) for i in iids]})
            return [_rest_mr(self._rest_of_mr(path, n)) for n in _nodes(((data.get("project") or {}).get("mergeRequests")) or {})]

        errors: list[str] = [self.mr_error] if self.mr_error else []
        got: set[int] = set()
        pages = [need[k:k + MR_PAGE] for k in range(0, len(need), MR_PAGE)]
        total = len(listed) + len([i for i in need if i not in listed_ids])
        done = total - len(need)
        self._tell(mrs=done, mrs_total=total)
        with ThreadPoolExecutor(max_workers=MR_WORKERS) as pool:
            for page, fut in [(page, pool.submit(detail, page)) for page in pages]:
                try:
                    for mr in fut.result():
                        old = st.mrs.get(str(mr["iid"])) or {}
                        if str(mr["iid"]) in self.no_more:
                            # The first page is new; what the earlier read took past it stays.
                            seen = {p.get("id") for p in mr.get("pipelines") or []}
                            mr["pipelines"] = (mr.get("pipelines") or []) + [
                                p for p in old.get("pipelines") or [] if p.get("id") not in seen]
                            if len(old.get("notes") or []) > len(mr.get("notes") or []):
                                mr["notes"] = old["notes"]
                            mr["incomplete"], mr["capped"] = old.get("incomplete") or "capped", True
                        st.mrs[str(mr["iid"])] = mrstore.trim(mr)
                        got.add(mr["iid"])
                except _ERRORS as exc:  # a page that fails or runs out of time: the others stay
                    errors.append(safe_error(exc))
                done += len(page)
                self._tell(mrs=done, mrs_total=total)
        # Deadline first: "stopped after N s" says why the rest is missing.
        errors.sort(key=lambda e: not e.startswith("stopped after"))
        self.mr_error = common.join_errors(list(dict.fromkeys(errors)))
        known = {int(k) for k in st.mrs}
        if not self.mr_error and listed_all:
            if not incremental:
                st.complete_from = since_iso
            # The cursor comes from the list that was read whole, never from a detail record: a
            # detail can be newer than an MR the list did not show yet.
            st.newest = max([u for _i, _s, u in listed if u] + ([st.newest] if st.newest else []), default=None)
        elif not incremental:
            gap = next((k for k, (iid, _s, _u) in enumerate(listed) if iid not in known or iid in need
                        and iid not in got), len(listed))
            self.mrs_reach = _ts(listed[gap - 1][2]) if gap else None
        # Records older than this window are not kept, so the store is complete from here on only:
        # a later, wider window lists its whole range again.
        for k in [k for k, m in st.mrs.items() if (m.get("updated_at") or since_iso) < since_iso]:
            del st.mrs[k]
        if st.complete_from and st.complete_from < since_iso:
            st.complete_from = since_iso
        st.save()
        rows = [m for m in st.mrs.values() if (m.get("updated_at") or since_iso) >= since_iso]
        return sorted(rows, key=lambda m: m.get("updated_at") or "", reverse=True)

    def _rest_of_mr(self, path: str, n: dict[str, Any]) -> dict[str, Any]:
        """#607: one merge request node with every page of its notes and pipelines. A page that
        cannot be read ends the walk: the node keeps what was read and says ``incomplete``."""
        notes, pipes = n.get("notes") or {}, n.get("pipelines") or {}
        for conn in (notes, pipes):
            conn["nodes"] = list(_nodes(conn))
        if str(n.get("iid")) in self.no_more:
            return n  # cut at the bound before and not changed since (merge_requests keeps the rest)
        pages = 0
        while True:
            more_n = bool((notes.get("pageInfo") or {}).get("hasNextPage"))
            more_p = bool((pipes.get("pageInfo") or {}).get("hasNextPage"))
            if not (more_n or more_p):
                return n
            if pages >= MAX_MORE_PAGES:
                # Anyone who may comment can add notes: one merge request's pages are bounded,
                # and the rest is said, not read (review of !634).
                n["incomplete"] = f"stopped after {MAX_MORE_PAGES} more pages of notes and pipelines"
                n["capped"] = True  # read again only when the MR changes (review of !634, round 3)
                return n
            pages += 1
            try:
                data = self._graphql(_MR_MORE, {
                    "p": path, "iid": str(n.get("iid")), "notes": more_n, "pipes": more_p,
                    "na": (notes.get("pageInfo") or {}).get("endCursor"),
                    "pa": (pipes.get("pageInfo") or {}).get("endCursor")})
            except _ERRORS as exc:
                n["incomplete"] = safe_error(exc)
                return n
            got = (data.get("project") or {}).get("mergeRequest") or {}
            for key, conn, more in (("notes", notes, more_n), ("pipelines", pipes, more_p)):
                if more:
                    page = got.get(key) or {}
                    conn["nodes"] += _nodes(page)
                    conn["pageInfo"] = page.get("pageInfo") or {}

    def usage_records(self, job_id: Any) -> list[dict[str, Any]]:
        """The kiro-usage/<job>-<step>.json records of one job (one request). A review job
        (``ai-review-*``) keeps one record, ``kiro-usage/<job>-review.json``: that one file is asked
        for (#607), not the archive; it is missing (404) when the job wrote none."""
        if str(job_id) in self.review_jobs:
            path = urllib.parse.quote(f"kiro-usage/{int(job_id)}-review.json")
            try:
                body, _ = self._open(urllib.request.Request(
                    f"{self.api}/projects/{self.project}/jobs/{int(job_id)}/artifacts/{path}",
                    headers={"PRIVATE-TOKEN": self.token}), max_bytes=MAX_RECORD_BYTES)
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return []
                raise
            except ValueError:  # over MAX_RECORD_BYTES: no record, now or later (review of !634)
                return []
            try:
                rec = json.loads(body)
            except ValueError:
                return []
            if not isinstance(rec, dict):
                return []
            self.budget.take(1)
            return [{**common._kept_fields(rec), "_step": "review"}]
        body, _ = self._open(urllib.request.Request(f"{self.api}/projects/{self.project}/jobs/{int(job_id)}/artifacts",
                                                    headers={"PRIVATE-TOKEN": self.token}),
                             max_bytes=MAX_ARCHIVE_BYTES)
        # A replay record names its run between the job id and the step: still this job's.
        tagged = re.compile(rf"kiro-usage/{int(job_id)}-[a-z0-9-]+-replay\.json")
        return common.usage_from_zip(body, lambda name, step: name == f"kiro-usage/{int(job_id)}-{step}.json"
                                     or (step == "replay" and bool(tagged.fullmatch(name))), self.budget)

    def _pages(self, path: str, limit: int | None = 500, **params: Any) -> list[Any]:
        """Pages of a list endpoint; ``limit=None`` reads to common.MAX_LIST (#607), and a list cut
        there is said in ``self.cut``."""
        out: list[Any] = []
        page = 1
        bounded = limit is None
        limit = common.MAX_LIST if limit is None else limit
        while len(out) < limit:
            batch = self._get(path, per_page=100, page=page, **params)
            if not isinstance(batch, list) or not batch:
                break
            out += batch
            if len(batch) < 100:
                break
            page += 1
        if bounded and len(out) >= limit:
            self.cut.append(f"stopped after {limit} items of {path}; showing partial data")
        return out[:limit]


def _mr_issues(mr: dict[str, Any]) -> list[int]:
    return common.mr_issues(mr.get("description"), mr.get("source_branch"))


# The list: no notes, pipelines or jobs, so 100 per call stay fast (2.7 s on 341 MRs).
_MR_LIST = """
query($p: ID!, $since: Time, $after: String) { project(fullPath: $p) {
  mergeRequests(updatedAfter: $since, first: 100, after: $after, sort: UPDATED_DESC) {
    pageInfo { hasNextPage endCursor } nodes { iid state updatedAt } } } }
"""

_MR_QUERY = """
query($p: ID!, $iids: [String!]) { project(fullPath: $p) {
  mergeRequests(iids: $iids, first: 5) {
    nodes { iid state createdAt updatedAt mergedAt webUrl description sourceBranch
      notes(first: 100) { pageInfo { hasNextPage endCursor } nodes { system body createdAt author { username } } }
      pipelines(first: 20) { pageInfo { hasNextPage endCursor } nodes { __PIPELINE__ } } } } } }
"""

#: #607: the notes and pipelines of one merge request past the first page, a page at a time.
_MR_MORE = """
query($p: ID!, $iid: String!, $notes: Boolean!, $na: String, $pipes: Boolean!, $pa: String) { project(fullPath: $p) {
  mergeRequest(iid: $iid) {
    notes(first: 100, after: $na) @include(if: $notes) { pageInfo { hasNextPage endCursor }
      nodes { system body createdAt author { username } } }
    pipelines(first: 20, after: $pa) @include(if: $pipes) { pageInfo { hasNextPage endCursor } nodes { __PIPELINE__ } } } } }
"""


_PIPELINE = """id status updatedAt
        jobs(first: 100, retried: null) { nodes { id name duration queuedDuration finishedAt stage { name }
          artifacts { nodes { fileType size } } } }
        downstream(first: 5) { nodes {
          jobs(first: 100, retried: null) { nodes { id name duration queuedDuration finishedAt stage { name }
            artifacts { nodes { fileType size } } } } } }"""
_MR_QUERY = _MR_QUERY.replace("__PIPELINE__", _PIPELINE)
_MR_MORE = _MR_MORE.replace("__PIPELINE__", _PIPELINE)


def _gid(raw: Any) -> int | None:
    """gid://gitlab/Ci::Build/123 -> 123."""
    m = re.search(r"(\d+)$", str(raw or ""))
    return int(m.group(1)) if m else None


def _nodes(conn: Any) -> list[dict[str, Any]]:
    nodes = conn.get("nodes") if isinstance(conn, dict) else None
    return [n for n in nodes or [] if isinstance(n, dict)]


def _pipeline_jobs(p: dict[str, Any]) -> list[dict[str, Any]]:
    """A pipeline's jobs and those of its child pipelines: a planned pipeline (#134) runs its
    checks and the replay in children, and their time and usage are the merge request's."""
    return _nodes(p.get("jobs")) + [j for d in _nodes(p.get("downstream")) for j in _nodes(d.get("jobs"))]


def _rest_mr(n: dict[str, Any]) -> dict[str, Any]:
    """A GraphQL MR node in the REST field names the rest of this module reads."""
    return {
        "iid": int(n["iid"]), "state": n.get("state"), "created_at": n.get("createdAt"),
        "updated_at": n.get("updatedAt"), "merged_at": n.get("mergedAt"), "web_url": n.get("webUrl"),
        "description": n.get("description"), "source_branch": n.get("sourceBranch"),
        **({"incomplete": str(n["incomplete"])} if n.get("incomplete") else {}),
        **({"capped": True} if n.get("capped") else {}),
        "notes": [{"system": x.get("system"), "body": x.get("body"), "created_at": x.get("createdAt"),
                   "author": {"username": (x.get("author") or {}).get("username")}} for x in _nodes(n.get("notes"))],
        "pipelines": [{
            "id": _gid(p.get("id")), "status": str(p.get("status") or "").lower(), "updated_at": p.get("updatedAt"),
            "jobs": [{"id": _gid(j.get("id")), "name": j.get("name"), "stage": (j.get("stage") or {}).get("name"),
                      "duration": j.get("duration"), "queued_duration": j.get("queuedDuration"),
                      "finished_at": j.get("finishedAt"),
                      "artifacts": [{"file_type": str(a.get("fileType") or "").lower(), "size": a.get("size")}
                                    for a in _nodes(j.get("artifacts"))]}
                     for j in _pipeline_jobs(p)],
        } for p in _nodes(n.get("pipelines"))],
    }


def collect_gitlab(base: str, token: str, project: str, days: int = 30,
                   deadline_s: float = DEADLINE_S, bots: frozenset[str] = frozenset(),
                   progress: Any = None, cancel: Any = None) -> dict[str, Any]:
    try:
        through = _via.of_base(base)
    except _via.ViaError as exc:
        return common.unread(str(exc), "other", mrs_reach=None, review=None)
    gl = GitLab(base, token, project, deadline_s=deadline_s, via=through)
    gl.store = mrstore.Store.load(gl.base, gl.project_ref)
    gl.progress = progress
    gl.cancel = cancel
    since = time.time() - days * 86400
    since_iso = datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    issues: dict[str, dict[str, Any]] = {}
    mrs: dict[str, dict[str, Any]] = {}
    attempts: list[dict[str, Any]] = []
    errors: list[str] = []
    answered = False  # #307: the code host answered once, even with no issue in the window
    try:
        # #607: every issue updated in the window, not the newest 500.
        for it in gl._pages("/issues", limit=None, updated_after=since_iso, scope="all"):
            issues[str(it["iid"])] = common.issue_row(it.get("title"), it.get("state"), it.get("labels") or [],
                                                      it.get("web_url"), it.get("created_at"),
                                                      it.get("closed_at"), it.get("updated_at"))
        answered = True
        mr_list = gl.merge_requests(since_iso)
    except _ERRORS as exc:
        if not answered and not issues:  # #307: not one answer from the code host: nothing on the page may come from it
            return {**common.unread(common.unread_error(exc, FORGE), common.error_cause(exc), mrs_reach=None, review=None),
                    "calls": gl.calls}
        return {"issues": issues, "mrs": mrs, "attempts": attempts, "error": safe_error(exc), "calls": gl.calls,
                "mrs_reach": None, "review": None}
    if gl.mr_error:
        errors.append(gl.mr_error)
    errors += gl.cut

    seen_jobs: set[Any] = set()  # a job listed under two MRs or pipelines is counted once
    usage_jobs: list[tuple[dict[str, Any], list[int], int]] = []
    for mr in mr_list:
        try:
            usage_jobs += _read_mr(mr, issues, mrs, seen_jobs, bots)
        except _ERRORS as exc:  # one broken MR must not drop the others
            errors.append(safe_error(exc))

    # One artifact download per job that kept an archive, a few at a time. A finished job's
    # artifacts never change: its records (or that its archive expired) are kept in the store.
    st = gl.store
    recorded: set[str] = set()  # #607: the review jobs with a usage record
    unread: set[str] = set()    # ... and those whose read failed this round
    credits = 0.0               # ... and what those records cost

    def usage(item: tuple[dict[str, Any], list[int], int]) -> tuple[dict[str, Any], list[dict[str, Any]] | None]:
        job, _issues, _iid = item
        key, finished = str(job["id"]), bool(job.get("finished_at"))
        if finished and key in st.usage:
            return job, st.usage[key]
        try:
            recs: list[dict[str, Any]] | None = gl.usage_records(job["id"])
        except urllib.error.HTTPError as exc:
            if exc.code not in (404, 410):  # the archive expired: nothing to read now or later
                raise
            recs = None
        except ArchiveTooLarge:  # #569: past the bound: none of its records, now or later
            recs = None
        if finished:
            st.usage[key] = recs
        return job, recs

    gl.review_jobs = {str(j["id"]) for j, _i, _m in usage_jobs if _REVIEW_JOB.match(str(j.get("name") or ""))}
    ci_done = 0
    gl._tell(ci=0, ci_total=len(usage_jobs))
    with ThreadPoolExecutor(max_workers=ARTIFACT_WORKERS) as pool:
        futs = [(item, pool.submit(usage, item)) for item in usage_jobs]
        for (job, issue, iid), fut in futs:
            try:
                _job, recs = fut.result()
            except (*_ERRORS, zipfile.BadZipFile) as exc:
                errors.append(safe_error(exc))
                unread.add(str(job["id"]))  # not read this round: neither with nor without a record
                continue
            finally:
                ci_done += 1
                gl._tell(ci=ci_done, ci_total=len(usage_jobs))
            if recs is None:
                continue
            linked = issue or []
            got = [a for rec in recs if rec.get("schema") == USAGE_SCHEMA
                   for a in common.shared(common.ci_attempt(rec, job, linked[0] if linked else None, iid), linked)]
            if got and _REVIEW_JOB.match(str(job.get("name") or "")):
                recorded.add(str(job["id"]))
                credits += sum(a["credits"] for a in got)
            attempts += got
    review = review_runs(mr_list, recorded, credits, unread)
    # Usage records are kept for the jobs of the merge requests kept, no others.
    jobs = {str(j.get("id")) for m in mr_list if isinstance(m, dict) for p in m.get("pipelines") or []
            if isinstance(p, dict) for j in p.get("jobs") or [] if isinstance(j, dict)}
    for k in [k for k in st.usage if k not in jobs]:
        del st.usage[k]
    st.save()
    return {"issues": issues, "mrs": mrs, "attempts": attempts, "error": common.join_errors(errors),
            "calls": gl.calls, "mrs_reach": gl.mrs_reach, "review": review}


#: #607: a review job shorter than this wrote no record because it skipped itself (out of scope,
#: not required, a planned-out check) before any model ran: not a lost run.
SHORT_RUN_S = 90


def review_runs(mr_list: list[dict[str, Any]], recorded: set[str], credits: float,
                unread: set[str] | frozenset[str] = frozenset()) -> dict[str, Any]:
    """What the badge says about review spend (#607): of the review jobs that ran, how many have
    a usage record here (``jobs``) and how many have none (``no_cost``), what the recorded ones
    cost, and per day the runs and the recorded ones, so the page can name the first day from
    which 90% of runs have a record. Jobs that never started and short runs are counted apart."""
    runs = short = not_started = 0
    days: dict[str, list[int]] = {}
    seen: set[str] = set()
    for mr in mr_list:
        for p in (mr.get("pipelines") or []) if isinstance(mr, dict) else []:
            for j in (p.get("jobs") or []) if isinstance(p, dict) else []:
                if not isinstance(j, dict) or not _REVIEW_JOB.match(str(j.get("name") or "")):
                    continue
                key = str(j.get("id"))
                if key in seen or key in unread:  # a job whose read failed is no evidence either way
                    continue
                seen.add(key)
                fin, dur = _ts(j.get("finished_at")), _num(j.get("duration"), 86400)
                if not fin:
                    continue  # still running or waiting: counted once it ended
                if not dur:
                    not_started += 1  # ended without running (cancelled or skipped before it began)
                    continue
                got = key in recorded
                if not got and dur < SHORT_RUN_S:
                    short += 1
                    continue
                runs += 1
                day = datetime.fromtimestamp(fin, timezone.utc).strftime("%Y-%m-%d")
                days.setdefault(day, [0, 0])
                days[day][0] += 1
                days[day][1] += got
    jobs = sum(d[1] for d in days.values())
    return {"runs": runs, "jobs": jobs, "no_cost": runs - jobs, "credits": round(credits, 4),
            "short": short, "not_started": not_started, "days": days}


def _read_mr(mr: dict[str, Any], issues: dict[str, dict[str, Any]], mrs: dict[str, dict[str, Any]],
             seen_jobs: set[Any], bots: frozenset[str] = frozenset()) -> list[tuple[dict[str, Any], list[int], int]]:
    """Fold one MR (REST field names, from merge_requests) into mrs; returns the jobs to read usage from."""
    iid = mr["iid"]
    linked = _mr_issues(mr)
    issue = linked[0] if linked else None
    row: dict[str, Any] = {"iid": iid, "issue": issue, "issues": linked,
                           "closes": common.mr_closes(mr.get("description")), "state": mr.get("state"),
                           "created": _ts(mr.get("created_at")), "updated": _ts(mr.get("updated_at")),
                           "merged": _ts(mr.get("merged_at")),
                           "url": str(mr.get("web_url") or ""), "ci_ms": 0, "queued_ms": 0,
                           "approval_wait_ms": 0, "human_events": 0, "human_ts": []}
    if mr.get("incomplete"):
        row["incomplete"] = True  # #607: a page of its notes or pipelines could not be read
    mrs[str(iid)] = row  # registered first, so a later failure keeps what was read
    for n in linked:
        if str(n) in issues:
            issues[str(n)]["mrs"].append(iid)
    usage_jobs = []
    last_green = None
    for p in mr.get("pipelines") or []:
        for j in p.get("jobs") or []:
            if j.get("id") is None or j["id"] in seen_jobs:
                continue
            seen_jobs.add(j["id"])
            row["ci_ms"] += int(_num(j.get("duration"), 86400) * 1000)
            row["queued_ms"] += int(_num(j.get("queued_duration"), 86400) * 1000)
            arch = next((a for a in j.get("artifacts") or [] if a.get("file_type") == "archive"), None)
            # #569: only the archives that can hold a usage record are asked for. #607: a review
            # job's one record is read as one file, whatever the size of its archive.
            name = str(j.get("name") or "")
            if arch and USAGE_JOB.match(name) and (_REVIEW_JOB.match(name) or _size(arch.get("size")) <= MAX_ARCHIVE_BYTES):
                usage_jobs.append((j, linked, iid))
        fin = _ts(p.get("updated_at"))
        if p.get("status") == "success" and fin and (not row["merged"] or fin <= row["merged"]):
            last_green = max(last_green or 0, fin)
    if row["merged"] and last_green:
        row["approval_wait_ms"] = int(max(0.0, row["merged"] - last_green) * 1000)
    for n in mr.get("notes") or []:
        user = str((n.get("author") or {}).get("username") or "")
        # #608: only a person's approval and a `/factory override` count: those are the steps
        # no crew could take. A comment is often the assistant writing under the person's login
        # ("Approved at ... by the agent"), and counting it too counted each approval twice.
        # A kept note was cut to its head; its answer was read from the whole body (mrstore.trim).
        if not mrstore.is_human(n):
            continue
        if not common.is_bot(user, bots):
            row["human_ts"].append(_ts(n.get("created_at")))
    row["human_events"] = len(row["human_ts"])
    return usage_jobs

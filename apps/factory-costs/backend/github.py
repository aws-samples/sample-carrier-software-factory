"""GitHub side: issues, pull requests, Actions runs and jobs, CI agent usage artifacts, human wait.

The GitHub adapter (see common.py for the shape both adapters return). Read-only REST
calls with a token that can read the repository's contents, issues, pull requests and
Actions (a fine-grained token with those read permissions, or a GitHub App token):

  * issues: ``/issues?state=all&since=`` (pull requests are dropped from that list);
  * pull requests: ``/pulls?state=all&sort=updated``, newest first, until older than the window;
  * Actions runs of ``pull_request`` and ``pull_request_target`` events in the window (#712:
    the factory's reviews run on the second), matched to pull requests by
    the run's ``pull_requests`` list, or by head branch for runs from forks;
  * per run: its jobs (durations, queue time) and its artifacts; each artifact under
    MAX_ARCHIVE_BYTES is downloaded once and its ``kiro-usage/<run>-<attempt>-<job>-<step>.json``
    files (written by review/kiro-run.sh, schema ``kirocrew.ci-usage/v1``) become CI attempts;
  * human wait: from the last successful run to merge; human events = reviews and
    comments by accounts that are not bots.

GitHub answers an artifact download with a redirect to short-lived blob storage. The
token is never sent there: the redirect is not followed automatically, and the
Location is fetched with no credentials, over https only. Every other redirect is an
error, as in the GitLab adapter. A refresh reads every pull request and run of its window, page by
page (#607), bounded by DEADLINE_S unless the caller lifts it (the gateway's background read, reader.py, #569).

#569: what was read is kept on disk, as the GitLab adapter keeps it (mrstore.py, one file per
repository). Once a whole window was read, a refresh lists only the pull requests updated
since the newest record and the runs created since, and reads again those and the ones still
open or with a run that had not finished. Only the artifacts named ``review-*`` are downloaded:
the factory's workflow uploads ``kiro-usage/`` in those and in no other.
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
from .common import ARTIFACT_WORKERS, DEADLINE_S, ERRORS, MAX_ARCHIVE_BYTES, USAGE_SCHEMA, Deadline

FORGE = "GitHub"
#: GitHub returns at most this many results for a filtered workflow-run list (review of !634).
RUN_LIST_CAP = 1000
RUN_EVENTS = ("pull_request", "pull_request_target")
#: Pull requests per refresh: the bound GitLab has (#569; it was 100 before the store).
#: #569: the artifacts that can hold usage records (the factory's workflow names them so).
USAGE_ARTIFACT = re.compile(r"^review-", re.I)
_REDIRECTS = (301, 302, 303, 307, 308)


def safe_error(exc: BaseException) -> str:
    return common.safe_error(exc, FORGE)


def api_base(web_url: str) -> str:
    """https://github.com -> https://api.github.com; a GitHub Enterprise Server host -> <host>/api/v3."""
    url = web_url.rstrip("/")
    host = urllib.parse.urlsplit(url).hostname or ""
    if host in ("github.com", "www.github.com"):
        return "https://api.github.com"
    if host.startswith("api.") or url.endswith("/api/v3"):
        return url
    return url + "/api/v3"


class GitHub:
    def __init__(self, base: str, token: str, project: str, timeout: float = 10.0,
                 deadline_s: float = DEADLINE_S) -> None:
        self.base = base.rstrip("/")
        self.api = api_base(self.base)
        self.token = token
        self.project_ref = str(project).strip("/")
        owner, _, repo = self.project_ref.partition("/")
        if not owner or not repo or "/" in repo:
            raise ValueError("GitHub project must be owner/repo")
        self.repo = f"{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(repo, safe='')}"
        self.timeout = timeout
        self.deadline = time.monotonic() + deadline_s
        self.calls = 0
        self._calls_lock = threading.Lock()
        self.progress: Any = None
        #: #569: an event that ends the read at its next request (the loop was stopped).
        self.cancel: Any = None
        #: #569: the usage records this read may still take, from all its archives together.
        self.budget = common.ReadBudget()
        #: #607: the lists this read cut at common.MAX_LIST, said as errors (the read is partial).
        self.cut: list[str] = []
        self.longest = 0  # the longest run list of one event (RUN_LIST_CAP)

    def _tell(self, **counts: int) -> None:
        if self.progress is not None:
            try:
                self.progress(**counts)
            except Exception:  # noqa: BLE001 - a progress line never stops a read
                pass

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def _open(self, req: urllib.request.Request, max_bytes: int | None = None) -> tuple[bytes, str]:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Deadline()
        if self.cancel is not None and self.cancel.is_set():
            raise Deadline()
        with self._calls_lock:
            self.calls += 1
        with common.OPENER.open(req, timeout=min(self.timeout, left)) as resp:  # noqa: S310 - http(s) checked in routes
            body = resp.read(max_bytes + 1) if max_bytes else resp.read()
            ctype = resp.headers.get("Content-Type", "")
        if max_bytes and len(body) > max_bytes:
            raise ValueError("response too large")
        return body, ctype

    def _get(self, path: str, **params: Any) -> Any:
        q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"{self.api}/repos/{self.repo}{path}" + (f"?{q}" if q else "")
        body, _ = self._open(urllib.request.Request(url, headers=self._headers()))
        return json.loads(body)

    def _pages(self, path: str, limit: int | None = None, key: str | None = None, stop=None, **params: Any) -> list[Any]:
        """Pages of a list endpoint, to the end (#607) or to ``limit``; ``key`` names the list inside
        an object answer (``workflow_runs``, ``jobs``, ``artifacts``); ``stop(item)`` ends the walk early."""
        out: list[Any] = []
        page = 1
        limit = common.MAX_LIST if limit is None else limit
        while len(out) < limit:
            batch = self._get(path, per_page=100, page=page, **params)
            if key is not None:
                batch = batch.get(key) if isinstance(batch, dict) else None
            if not isinstance(batch, list) or not batch:
                break
            for item in batch:
                if stop is not None and stop(item):
                    return out
                out.append(item)
            if len(batch) < 100:
                break
            page += 1
        if len(out) >= limit:
            # Review of !634: a list someone outside can grow is bounded, and the cut is said.
            self.cut.append(f"stopped after {limit} items of {path}; showing partial data")
        return out[:limit]

    def issues(self, since_iso: str) -> list[dict[str, Any]]:
        return [i for i in self._pages("/issues", state="all", since=since_iso)
                if isinstance(i, dict) and "pull_request" not in i]

    def pulls(self, since: float) -> list[dict[str, Any]]:
        return self._pages("/pulls", state="all", sort="updated", direction="desc",
                           stop=lambda p: (common.ts(p.get("updated_at")) or 0) < since)

    def run(self, run_id: int) -> dict[str, Any]:
        out = self._get(f"/actions/runs/{int(run_id)}")
        return out if isinstance(out, dict) else {}

    def runs(self, since: float) -> list[dict[str, Any]]:
        """The runs of both events of a pull request, one list per event (#712: the reviews, and
        the usage they upload, run on ``pull_request_target`` after the upgrade). A run is listed
        once by its id."""
        day = datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%d")
        out: list[dict[str, Any]] = []
        seen: set[Any] = set()
        for event in RUN_EVENTS:
            rows = self._pages("/actions/runs", key="workflow_runs", event=event, created=f">={day}")
            self.longest = max(self.longest, len(rows))
            for r in rows:
                key = r.get("id") if isinstance(r, dict) else None
                if key is None or key not in seen:
                    seen.add(key)
                    out.append(r)
        return out

    def run_jobs(self, run_id: int) -> list[dict[str, Any]]:
        return self._pages(f"/actions/runs/{int(run_id)}/jobs", key="jobs", filter="all")

    def run_artifacts(self, run_id: int) -> list[dict[str, Any]]:
        return self._pages(f"/actions/runs/{int(run_id)}/artifacts", key="artifacts")

    def human_events(self, number: int, bots: frozenset[str] = frozenset()) -> list[float | None]:
        """Times of a person's steps on one pull request (#608): approving reviews and
        `/factory override` comments by accounts that are not bots. Other comments and reviews
        are not counted: they are often the assistant writing under the person's login."""
        out: list[float | None] = []
        for r in self._pages(f"/pulls/{int(number)}/reviews"):
            if isinstance(r, dict) and r.get("state") == "APPROVED" and not _bot(r.get("user"), bots):
                out.append(common.ts(r.get("submitted_at")))
        for c in self._pages(f"/issues/{int(number)}/comments"):
            if isinstance(c, dict) and not _bot(c.get("user"), bots) and common.human_step(str(c.get("body") or "")):
                out.append(common.ts(c.get("created_at")))
        return out

    def usage_records(self, artifact_id: int, run_id: int) -> list[dict[str, Any]]:
        """The kiro-usage records in one artifact of one run (two requests: API, then storage)."""
        url = f"{self.api}/repos/{self.repo}/actions/artifacts/{int(artifact_id)}/zip"
        try:
            body, _ = self._open(urllib.request.Request(url, headers=self._headers()), max_bytes=MAX_ARCHIVE_BYTES)
        except urllib.error.HTTPError as exc:
            if exc.code not in _REDIRECTS:
                raise
            loc = exc.headers.get("Location", "") if exc.headers else ""
            # Blob storage gets no token; a plain-http Location is refused unless the API itself is plain http.
            scheme = urllib.parse.urlsplit(loc).scheme
            if scheme != "https" and not (scheme == "http" and self.api.startswith("http://")):
                raise ValueError("artifact redirect is not https") from None
            body, _ = self._open(urllib.request.Request(loc), max_bytes=MAX_ARCHIVE_BYTES)
        pat = re.compile(rf"kiro-usage/{int(run_id)}-\d+-[A-Za-z0-9_.-]+-(?:review|fix|agent|replay)\.json")
        return common.usage_from_zip(body, lambda name, step: bool(pat.fullmatch(name)), self.budget)


def _bot(user: Any, bots: frozenset[str] = frozenset()) -> bool:
    if not isinstance(user, dict):
        return True  # a deleted account: not a person we can count
    return user.get("type") == "Bot" or common.is_bot(str(user.get("login") or ""), bots)


def _job_row(j: dict[str, Any]) -> dict[str, Any]:
    """A GitHub job in the field names common.ci_attempt and the fold read."""
    created, started, done = common.ts(j.get("created_at")), common.ts(j.get("started_at")), common.ts(j.get("completed_at"))
    return {"id": j.get("id"), "name": j.get("name"), "stage": j.get("workflow_name") or "",
            "run_attempt": j.get("run_attempt"),
            "duration": (done - started) if done and started else None,
            "queued_duration": (started - created) if started and created else None,
            "finished_at": j.get("completed_at")}


def _usage_job(rec: dict[str, Any], art: dict[str, Any], jobs: list[dict[str, Any]], run_id: int) -> dict[str, Any]:
    """The job a usage record came from. The record names the job by its workflow key
    (``ai-review-a``) while the jobs API shows its display name (``ai-review-<model>``),
    and the factory template names the artifact ``review-<model>``: try both."""
    attempt = str(rec.get("job_id") or "").split("-")[1:2]
    cands = [j for j in jobs if not attempt or str(j.get("run_attempt")) == attempt[0]] or jobs
    name = str(art.get("name") or "")
    for want in ("ai-" + name, str(rec.get("job_name") or ""), name):
        hit = next((j for j in cands if want and j.get("name") == want), None)
        if hit:
            return hit
    return {"id": f"{run_id}-{art.get('id')}", "name": str(rec.get("job_name") or name), "stage": "",
            "finished_at": None}


def _pull_row(p: dict[str, Any]) -> dict[str, Any]:
    """A pull request as it is kept (#569): what the fold reads, the body cut as GitLab's."""
    head = p.get("head") or {}
    return {"number": int(p["number"]), "state": p.get("state"), "created_at": p.get("created_at"),
            "updated_at": p.get("updated_at"), "merged_at": p.get("merged_at"), "html_url": p.get("html_url"),
            "body": mrstore.trim({"description": p.get("body")}).get("description"),
            "head_ref": head.get("ref") if isinstance(head, dict) else None,
            "head_repo": ((head.get("repo") or {}).get("full_name") if isinstance(head, dict)
                          and isinstance(head.get("repo"), dict) else None)}


def _run_row(r: dict[str, Any]) -> dict[str, Any]:
    return {k: r.get(k) for k in ("id", "status", "conclusion", "created_at", "updated_at", "head_branch",
                                  "run_attempt")}


def _done(run: dict[str, Any]) -> bool:
    return run.get("status") == "completed" and bool(run.get("read"))


def _kept_runs(m: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """A pull request's runs that are read and counted: every one of the window (#607), oldest first."""
    return sorted((m.get("runs") or {}).items(), key=lambda kv: str(kv[1].get("created_at") or ""))


def collect_github(base: str, token: str, project: str, days: int = 30,
                   deadline_s: float = DEADLINE_S, bots: frozenset[str] = frozenset(),
                   progress: Any = None, cancel: Any = None) -> dict[str, Any]:
    issues: dict[str, dict[str, Any]] = {}
    mrs: dict[str, dict[str, Any]] = {}
    attempts: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        gh = GitHub(base, token, project, deadline_s=deadline_s)
    except ValueError as exc:
        return common.unread(str(exc), "other")
    gh.progress = progress
    gh.cancel = cancel
    st = mrstore.Store.load(gh.base, gh.project_ref)
    since = time.time() - days * 86400
    since_iso = datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    incremental = bool(st.complete_from and st.newest and st.complete_from <= since_iso)
    list_since = max(since, (common.ts(st.newest) or 0) - 1) if incremental else since
    answered = False
    try:
        for it in gh.issues(since_iso):
            state = "opened" if it.get("state") == "open" else it.get("state")
            issues[str(it["number"])] = common.issue_row(
                it.get("title"), state, [(lab or {}).get("name") if isinstance(lab, dict) else lab
                                         for lab in it.get("labels") or []],
                it.get("html_url"), it.get("created_at"), it.get("closed_at"), it.get("updated_at"))
        answered = True  # #307: the code host answered once, even with no issue in the window
        listed = [p for p in gh.pulls(list_since) if isinstance(p, dict) and p.get("number") is not None]
        # #569: runs of the whole window, every read: a re-run keeps its run's id and created_at, so a
        # list from the newest record on would never show it again.
        runs = gh.runs(since)
    except ERRORS as exc:
        if not answered and not issues:  # #307: not one answer from the code host: nothing on the page may come from it
            return {**common.unread(common.unread_error(exc, FORGE), common.error_cause(exc)), "calls": gh.calls}
        if not st.mrs:
            return {"issues": issues, "mrs": mrs, "attempts": attempts, "error": safe_error(exc), "calls": gh.calls}
        errors.append(safe_error(exc))
        listed, runs = [], []
    # #607: the pull requests and runs of the whole window are listed, page by page to its end
    # (up to common.MAX_LIST each: a list cut there is said, and the window is not marked whole).
    errors += gh.cut
    # GitHub itself answers a filtered run list with at most RUN_LIST_CAP runs: a list that long
    # may be cut, so the read is partial and the window is never marked whole (#569).
    if gh.longest >= RUN_LIST_CAP:
        errors.append(f"stopped after {RUN_LIST_CAP} workflow runs (GitHub lists no more); showing partial data")
    listed_all = not errors

    # Every pull request of the window in the store; what is new or may change is read again.
    for p in listed:
        n = str(int(p["number"]))
        kept = st.mrs.get(n) or {}
        st.mrs[n] = {**kept, "pull": _pull_row(p), "runs": kept.get("runs") or {},
                     "human_ts": kept.get("human_ts") or [], "_was": (kept.get("pull") or {}).get("updated_at")}
    # Runs from forks list no pull requests: matched by head repository and branch, and only when
    # exactly one pull request has that pair (#569: two forks may use the same branch name).
    by_head: dict[tuple[str, str], list[str]] = {}
    for n, m in st.mrs.items():
        pull = m.get("pull") or {}
        if pull.get("head_ref"):
            by_head.setdefault((str(pull.get("head_repo") or ""), str(pull["head_ref"])), []).append(n)
    for r in runs:
        if not isinstance(r, dict) or r.get("id") is None:
            continue
        nums = [str(x.get("number")) for x in r.get("pull_requests") or [] if isinstance(x, dict)]
        if not nums:
            head_repo = (r.get("head_repository") or {}).get("full_name") if isinstance(r.get("head_repository"), dict) else None
            match = by_head.get((str(head_repo or ""), str(r.get("head_branch") or ""))) or []
            nums = match if len(match) == 1 else []
        for n in nums:
            if n in st.mrs:
                old = st.mrs[n]["runs"].get(str(r["id"])) or {}
                new = _run_row(r)
                # A run whose state did not change since it was read keeps its jobs and artifacts.
                same = (old.get("read") and old.get("status") == new["status"] and old.get("updated_at") == new["updated_at"]
                        and old.get("run_attempt") == new["run_attempt"])
                st.mrs[n]["runs"][str(r["id"])] = {**old, **new, "read": bool(same)}
    # #569: the store keeps only what a read counts: a pull request's newest runs of the window.
    for m in st.mrs.values():
        kept_runs = {rid for rid, r in _kept_runs(m) if str(r.get("created_at") or since_iso) >= since_iso}
        m["runs"] = {rid: r for rid, r in (m.get("runs") or {}).items() if rid in kept_runs}

    listed_runs = {str(x.get("id")) for x in runs if isinstance(x, dict)}

    def stale(m: dict[str, Any]) -> bool:
        pull = m.get("pull") or {}
        was = m["_was"] if "_was" in m else pull.get("updated_at")  # not listed: not updated since
        # "dirty": a read of it failed and is read again, whatever its update time says (#569);
        # only the runs read_pr reads can keep it stale.
        return (pull.get("updated_at") or since_iso) >= since_iso and (
            bool(m.get("dirty")) or was != pull.get("updated_at") or pull.get("state") == "open"
            or not all(_done(r) for _rid, r in _kept_runs(m)))

    need = [n for n, m in st.mrs.items() if stale(m)]
    total = len([1 for m in st.mrs.values() if ((m.get("pull") or {}).get("updated_at") or since_iso) >= since_iso])
    done = total - len(need)
    gh._tell(mrs=done, mrs_total=total)
    lock = threading.Lock()

    def read_pr(n: str) -> None:
        """Human events, then each run not read since it finished: jobs and the review artifacts."""
        m = st.mrs[n]
        m["dirty"] = True  # cleared only when the whole read of this pull request ended
        m["human_ts"] = gh.human_events(int(n), bots)
        for rid, r in _kept_runs(m):
            if _done(r):
                continue
            if r.get("status") != "completed" and str(rid) not in listed_runs:
                # A run of an earlier read that had not finished, older than this read's list.
                fresh = gh.run(int(rid))
                if fresh:
                    r.update(_run_row(fresh))
            r["jobs"] = [_job_row(j) for j in gh.run_jobs(int(rid)) if isinstance(j, dict)]
            r["artifacts"] = [{"id": a.get("id"), "name": a.get("name"), "size": a.get("size_in_bytes")}
                              for a in gh.run_artifacts(int(rid)) if isinstance(a, dict) and not a.get("expired")
                              and a.get("id") is not None and USAGE_ARTIFACT.match(str(a.get("name") or ""))
                              and common.size(a.get("size_in_bytes")) <= MAX_ARCHIVE_BYTES
                              ][:common.MAX_USAGE_ARTIFACTS_PER_RUN]
            r["read"] = True
        m.pop("dirty", None)

    with ThreadPoolExecutor(max_workers=ARTIFACT_WORKERS) as pool:
        for n, fut in [(n, pool.submit(read_pr, n)) for n in need]:
            try:
                fut.result()
            except (*ERRORS, zipfile.BadZipFile) as exc:  # one broken pull request must not drop the others
                errors.append(safe_error(exc))
                with lock:  # #569: every run of it is read again next round, with the pull request
                    for r in st.mrs[n]["runs"].values():
                        r["read"] = False
            done += 1
            gh._tell(mrs=done, mrs_total=total)

    # The usage records of every review artifact; a finished run's are kept for good.
    arts = [(n, rid, r, a) for n, m in st.mrs.items() for rid, r in (m.get("runs") or {}).items()
            for a in r.get("artifacts") or []]
    todo = [x for x in arts if str(x[3]["id"]) not in st.usage or x[2].get("status") != "completed"]
    ci_done = len(arts) - len(todo)
    gh._tell(ci=ci_done, ci_total=len(arts))

    def usage(item: tuple[str, str, dict[str, Any], dict[str, Any]]) -> list[dict[str, Any]] | None:
        _n, rid, r, a = item
        try:
            recs: list[dict[str, Any]] | None = gh.usage_records(int(a["id"]), int(rid))
        except urllib.error.HTTPError as exc:
            if exc.code not in (404, 410):  # the artifact expired: nothing to read now or later
                raise
            recs = None
        except common.ArchiveTooLarge:  # #569: past the bound: none of its records, now or later
            recs = None
        if r.get("status") == "completed":
            st.usage[str(a["id"])] = recs
        return recs

    got: dict[str, list[dict[str, Any]] | None] = {}
    with ThreadPoolExecutor(max_workers=ARTIFACT_WORKERS) as pool:
        for item, fut in [(x, pool.submit(usage, x)) for x in todo]:
            try:
                got[str(item[3]["id"])] = fut.result()
            except (*ERRORS, zipfile.BadZipFile) as exc:
                errors.append(safe_error(exc))
            ci_done += 1
            gh._tell(ci=ci_done, ci_total=len(arts))

    # The fold, from the store: every pull request of the window.
    if not errors and listed_all:
        if not incremental:
            st.complete_from = since_iso
        st.newest = max([str(p.get("updated_at")) for p in listed if p.get("updated_at")]
                        + ([st.newest] if st.newest else []), default=None)
    for k in [k for k, m in st.mrs.items() if ((m.get("pull") or {}).get("updated_at") or since_iso) < since_iso]:
        del st.mrs[k]
    if st.complete_from and st.complete_from < since_iso:
        st.complete_from = since_iso
    seen_runs: set[str] = set()  # a run listed under two pull requests is counted once
    for n, m in sorted(st.mrs.items()):
        m.pop("_was", None)
        pull = m.get("pull") or {}
        linked = common.mr_issues(pull.get("body"), pull.get("head_ref"))
        issue = linked[0] if linked else None
        merged = common.ts(pull.get("merged_at"))
        row = {"iid": int(n), "issue": issue, "issues": linked,
               "closes": common.mr_closes(pull.get("body")),
               "state": "merged" if merged else ("opened" if pull.get("state") == "open" else "closed"),
               "created": common.ts(pull.get("created_at")), "updated": common.ts(pull.get("updated_at")),
               "merged": merged, "url": str(pull.get("html_url") or ""), "ci_ms": 0, "queued_ms": 0,
               "approval_wait_ms": 0, "human_ts": list(m.get("human_ts") or []), "human_events": 0}
        row["human_events"] = len(row["human_ts"])
        mrs[n] = row
        for i in linked:
            if str(i) in issues:
                issues[str(i)]["mrs"].append(int(n))
        last_green = None
        for rid, r in _kept_runs(m):
            if rid in seen_runs:
                continue
            seen_runs.add(rid)
            jobs = r.get("jobs") or []
            for j in jobs:
                row["ci_ms"] += int(common.num(j.get("duration"), 86400) * 1000)
                row["queued_ms"] += int(common.num(j.get("queued_duration"), 86400) * 1000)
            fin = common.ts(r.get("updated_at"))
            if r.get("conclusion") == "success" and fin and (not merged or fin <= merged):
                last_green = max(last_green or 0, fin)
            for a in r.get("artifacts") or []:
                recs = got.get(str(a["id"]), st.usage.get(str(a["id"])))
                for rec in recs or []:
                    if isinstance(rec, dict) and rec.get("schema") == USAGE_SCHEMA:
                        attempts += common.shared(common.ci_attempt(rec, _usage_job(rec, a, jobs, int(rid)), issue, int(n)),
                                                  linked)
        if merged and last_green:
            row["approval_wait_ms"] = int(max(0.0, merged - last_green) * 1000)
    keep = {str(a["id"]) for m in st.mrs.values() for r in (m.get("runs") or {}).values() for a in r.get("artifacts") or []}
    for k in [k for k in st.usage if k not in keep]:
        del st.usage[k]
    st.save()
    errors += [c for c in gh.cut if c not in errors]
    return {"issues": issues, "mrs": mrs, "attempts": attempts, "error": common.join_errors(errors),
            "calls": gh.calls}

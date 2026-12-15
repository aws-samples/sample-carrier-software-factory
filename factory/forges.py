"""Forge adapters: GitLab (REST v4) and GitHub (REST + one GraphQL query). Standard library only.

Both implement `fcore.Forge`. HTTP goes through a `Transport`, so the tests drive the real
adapters on recorded responses. `make_forge` builds one from a web URL as people write it
(https://gitlab.example, https://github.com, https://ghe.example).
"""

from __future__ import annotations

import datetime
import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from fcore import (  # bundle: drop
    MR,  # bundle: drop
    Check,  # bundle: drop
    Forge,  # bundle: drop
    ForgeError,  # bundle: drop
    Issue,  # bundle: drop
    failed_tests,  # bundle: drop
    merge_base_for,  # bundle: drop
    PLAN_FILE,  # bundle: drop
    PLAN_JOB,  # bundle: drop
    SCREENSHOT_TIMEOUT,  # bundle: drop
    fixes_issues,  # bundle: drop
    is_image,  # bundle: drop
    PICTURE_PATH,  # bundle: drop
    PICTURES_BRANCH,  # bundle: drop
    last_anchors,  # bundle: drop
    findings_for,  # bundle: drop
    skipped_for,  # bundle: drop
    waited_for,  # bundle: drop
    prompt_for,  # bundle: drop
    capped_for,  # bundle: drop
    unedited,  # bundle: drop
    FACTORY_WORKFLOW,  # bundle: drop
    _two_runs,  # bundle: drop
    TARGET_JOB_PREFIXES,  # bundle: drop
    has_target_trigger,  # bundle: drop
)  # bundle: drop

PER_PAGE = 100



def _ts(value):
    """An ISO-8601 forge timestamp as an aware datetime, or None."""
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: urllib would resend PRIVATE-TOKEN / Authorization to wherever
    the Location points (another host, or plain http). A 3xx comes back as its status, and
    `_Http.call` turns it into a ForgeError."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)
# `--direct`: no outbound web proxy either. For a `--url` that is a program on this machine
# (plain http to the loopback, `check_url`): urllib does not skip `http_proxy` or the system's
# proxy for a loopback address, and the request carries the token in a header.
DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
MOVED_HINT = "repository moved or URL changed: fix --url/--project (or the cron message)"


class Transport:
    """One HTTP request. Returns (status, body bytes). Raises nothing for HTTP errors.
    `direct`: through no outbound web proxy (the merger's `--direct`). `timeout`: seconds."""

    def __init__(self, direct: bool = False, timeout: float = 30):
        self.direct = direct
        self.timeout = timeout

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        opener = DIRECT_OPENER if self.direct else OPENER
        try:
            with opener.open(req, timeout=self.timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, redirect_body(e) or e.read() or b""


def redirect_body(e: urllib.error.HTTPError) -> bytes | None:
    """For a 3xx, the body `_Http.call` reports: where it pointed, as scheme, host and path only
    (a Location may carry credentials or a signed query). None for any other status."""
    if not 300 <= e.code < 400:
        return None
    loc = urllib.parse.urlsplit(urllib.parse.urljoin(e.url or "", (e.headers or {}).get("Location") or ""))
    port = f":{loc.port}" if loc.port else ""
    where = f"{loc.scheme}://{loc.hostname}{port}{loc.path}" if loc.hostname else "(no Location)"
    return f"redirected to {where}".encode()


class _Http:
    def __init__(self, api: str, headers: dict, transport=None):
        self.api = api.rstrip("/")
        self.headers = headers
        self.transport = transport or Transport()

    def call(self, method: str, path: str, data=None, ok404: bool = False, raw: bool = False):
        url = path if path.startswith("http") else self.api + path
        body = json.dumps(data).encode() if data is not None else None
        headers = dict(self.headers)
        if body is not None:
            headers["Content-Type"] = "application/json"
        status, out = self.transport(method, url, headers, body)
        if status == 404 and ok404:
            return None
        if 300 <= status < 400:  # not followed (see _NoRedirect): an error, not an answer
            raise ForgeError(status, out[:300].decode("utf-8", "replace") + ": " + MOVED_HINT)
        if status >= 400:
            raise ForgeError(status, out[:300].decode("utf-8", "replace"))
        if raw:
            return out
        return json.loads(out) if out.strip() else None

    def pages(self, path: str, key: str | None = None) -> list:
        """Every page of a list. A failed page raises: a rule never decides on a partial list."""
        out, page = [], 1
        sep = "&" if "?" in path else "?"
        while True:
            rows = self.call("GET", f"{path}{sep}per_page={PER_PAGE}&page={page}")
            if key is not None:
                rows = (rows or {}).get(key) or []
            out.extend(rows or [])
            if len(rows or []) < PER_PAGE:
                return out
            page += 1


def q(s: str) -> str:
    return urllib.parse.quote(str(s), safe="")


def web_host(api: str, kind: str) -> str:
    """The forge's web host, from its API base (https://g.example/api/v4, api.github.com, ...)."""
    host = urllib.parse.urlsplit(api).netloc.lower()
    if kind == "github":
        if host == "api.github.com":
            return "github.com"
        if host.startswith("api.") and host.endswith(".ghe.com"):
            return host[len("api."):]
    return host


def open_image(client: _Http, url: str) -> bool:
    """One GET of an upload with the forge's token and SCREENSHOT_TIMEOUT (#456): True when it
    answers an image, or hands the stored file off with a redirect (an upload kept in object
    storage; the redirect is not followed, so the token stays on the forge); False when the
    upload is gone (404, 410) or is not an image. Raises ForgeError when the forge does not
    answer (a timeout, a refused connection, any other status)."""
    t = client.transport
    try:
        if isinstance(t, Transport):
            status, body = Transport(direct=t.direct, timeout=SCREENSHOT_TIMEOUT)("GET", url, dict(client.headers), None)
        else:
            status, body = t("GET", url, dict(client.headers), None)
    except (OSError, ValueError, http.client.HTTPException) as e:  # a cut answer, too
        raise ForgeError(0, f"no answer ({type(e).__name__})") from e
    if status == 200:
        return is_image(body)
    if 300 <= status < 400:
        return True
    if status in (404, 410):
        return False
    raise ForgeError(status, body[:200].decode("utf-8", "replace"))


# An upload link of GitLab: `/uploads/<32-hex secret>/<file>`, relative to the project or on the
# forge's own host (`/<group>/<project>/uploads/...`, `/-/project/<id>/uploads/...`).
GL_UPLOAD = re.compile(r"/uploads/([0-9a-f]{32})/([^/?#]{1,255})\Z")


# ---------------------------------------------------------------- GitLab

_GL_PENDING = {"created", "waiting_for_resource", "preparing", "pending", "running", "scheduled"}
# #709: GitLab names the parts of a job with `parallel: N` "<job> 1/N" to "<job> N/N".
_GL_PART = re.compile(r"^(.+) (\d+)/(\d+)$")
_GL_STATUS = {"success": "success", "failed": "failed", "canceled": "cancelled", "skipped": "skipped",
              "manual": "manual"}
_GL_CHECKING = {"checking", "unchecked", "preparing", "approvals_syncing"}


def _fold_parts(checks: list[Check]) -> list[Check]:
    """#709: the parts of one job (`parallel: N`, named "<job> k/N") as ONE check named <job>, so the
    merger and the plan read it as the check `factory.yml` names. Pending while a part is; failed
    (or cancelled) when a part is; success only when every part of the N is; a part that is missing
    is pending. Its id is the newest part's, its start the earliest and its end the latest."""
    parts: dict[str, list[tuple[int, Check]]] = {}
    out: list[Check] = []
    for c in checks:
        m = _GL_PART.match(c.name)
        if m and 1 <= int(m[2]) <= int(m[3]):
            parts.setdefault(m[1], []).append((int(m[3]), c))
        else:
            out.append(c)
    for name, got in parts.items():
        total = max(n for n, _ in got)
        runs = [c for _, c in got]
        missing = len({_GL_PART.match(c.name)[2] for c in runs}) < total
        out.append(_folded(name, runs, missing))
    return out


def _folded(name: str, runs: list[Check], missing: bool = False, app: str = "", workflow: str = "") -> Check:
    """#709: one check for the parts of a job: pending while a part is (or one is missing), failed
    or cancelled when a part is, success only when every part is. Its id is the newest part's, its
    start the earliest and its end the latest."""
    states = [c.status for c in runs]
    if missing or "pending" in states:
        status = "pending"
    elif "failed" in states:
        status = "failed"
    elif "cancelled" in states:
        status = "cancelled"
    elif all(s == "success" for s in states):
        status = "success"
    else:
        status = next(s for s in states if s != "success")
    starts = [c.started for c in runs if c.started]
    ends = [c.finished for c in runs]
    return Check(name=name, status=status, app=app, workflow=workflow,
                 allow_failure=all(c.allow_failure for c in runs), id=max(c.id for c in runs),
                 started=min(starts) if starts else "", finished=max(ends) if ends and all(ends) else "")


# #709: GitHub names the runs of a matrix job "<job> (<value>)" or "<job> (<value>, <value>, ...)".
_GH_MATRIX = re.compile(r"^(.+) \(([^()]+)\)$")


def _fold_matrix(checks: list[Check]) -> list[Check]:
    """#709: the runs of one GitHub matrix job, of one app and one workflow, as one more check named
    <job>, read as `_folded` reads GitLab's parts. The runs themselves stay in the list, so a check
    whose own name ends in brackets still matches; no folded check is added where a check of that
    name, app and workflow already exists. GitHub creates every run of the matrix when the job
    starts, so a missing run cannot be told from the names and is not looked for."""
    have = {(c.name, c.app, c.workflow) for c in checks}
    groups: dict[tuple[str, str, str], list[Check]] = {}
    for c in checks:
        m = _GH_MATRIX.match(c.name)
        if m and (m[1], c.app, c.workflow) not in have:
            groups.setdefault((m[1], c.app, c.workflow), []).append(c)
    return checks + [_folded(name, runs, app=app, workflow=wf) for (name, app, wf), runs in groups.items()]


class GitLab(Forge):
    kind = "gitlab"
    mr_ref = "!"

    def __init__(self, api: str, project: str, token: str, transport=None, token_header="PRIVATE-TOKEN",
                 host: str = ""):
        self.http = _Http(api, {token_header: token}, transport)
        # The forge's own web host, where its links point. It differs from the API's host
        # behind a local sign-in proxy (Issue Radar EE `via`, #483); otherwise it is the same.
        self.host = host.strip().lower() or web_host(api, self.kind)
        self.project = project
        self.pid = q(project)
        self.p = f"/projects/{self.pid}"
        self._target_ids: dict[int, int] = {}  # merge request -> its target project id
        self._urls: dict[int, str] = {}        # merge request -> its web address, as the forge gave it
        self._uploads: bool | None = None     # whether the API reads an upload (17.4+), once asked

    def default_branch(self) -> str:
        return self.http.call("GET", self.p)["default_branch"]

    def ci_config_path(self) -> str:
        # #650: the file GitLab runs CI from (Settings, CI/CD, "CI/CD configuration file"); empty
        # or unset is `.gitlab-ci.yml`. fcore.ci_files_ungated starts the include graph here.
        return (self.http.call("GET", self.p) or {}).get("ci_config_path") or ""

    def _own_pipelines(self, mr, every=False):
        """The merge request's pipelines that ran in the target project, newest first: the first
        page (GitLab's 20 newest), or with `every` all of them (#614).

        GitLab lists a fork's own pipelines under the merge request too; those run the fork's
        CI configuration (any job names, no gate path in the diff), so they never count.
        """
        target = self._target_ids.get(mr.number)
        if target is None:
            self.get_mr(mr.number)
            target = self._target_ids.get(mr.number)
        path = f"{self.p}/merge_requests/{mr.number}/pipelines"
        pipes = (self.http.pages(path) if every else self.http.call("GET", path)) or []
        return [p for p in pipes if target is not None and p.get("project_id") == target]

    def read_file(self, path, ref):
        out = self.http.call("GET", f"{self.p}/repository/files/{q(path)}/raw?ref={q(ref)}",
                             ok404=True, raw=True)
        return None if out is None else out.decode("utf-8")

    def blob_id(self, path, ref):
        out = self.http.call("GET", f"{self.p}/repository/files/{q(path)}?ref={q(ref)}", ok404=True)
        return None if out is None else out["blob_id"]

    def branch_exists(self, branch):
        return self.http.call("GET", f"{self.p}/repository/branches/{q(branch)}", ok404=True) is not None

    def branch_head(self, branch):
        out = self.http.call("GET", f"{self.p}/repository/branches/{q(branch)}", ok404=True)
        sha = ((out or {}).get("commit") or {}).get("id")
        return str(sha) if sha else None

    def _trace(self, check) -> str:
        out = self.http.call("GET", f"{self.p}/jobs/{check.id}/trace", ok404=True, raw=True)
        return "" if out is None else out.decode("utf-8", "replace")

    def merge_base_target(self, mr, check):
        return merge_base_for(self._trace(check), mr.head)

    def merge_failures(self, mr, check):
        return failed_tests(self._trace(check))

    def _mr(self, m: dict) -> MR:
        status = m.get("detailed_merge_status") or m.get("merge_status") or ""
        if status in _GL_CHECKING:
            mergeable = "checking"
        elif status == "conflict" or m.get("has_conflicts"):
            mergeable = "conflict"
        elif status == "need_rebase":
            mergeable = "behind"
        else:
            mergeable = "ok"
        if m.get("target_project_id") is not None:
            self._target_ids[m["iid"]] = m["target_project_id"]
        if m.get("web_url"):
            self._urls[m["iid"]] = m["web_url"]
        return MR(number=m["iid"], title=m.get("title") or "", body=m.get("description") or "",
                  source=m["source_branch"], target=m["target_branch"], head=m["sha"],
                  draft=bool(m.get("draft") or m.get("work_in_progress")),
                  labels=tuple(m.get("labels") or ()), author=(m.get("author") or {}).get("username", ""),
                  mergeable=mergeable,
                  same_repo=m.get("source_project_id", 0) == m.get("target_project_id", 0))

    def open_mrs(self):
        rows = self.http.pages(f"{self.p}/merge_requests?state=opened&order_by=created_at&sort=asc"
                               "&with_merge_status_recheck=true")
        return [self._mr(m) for m in rows]

    def get_mr(self, number):
        return self._mr(self.http.call("GET", f"{self.p}/merge_requests/{number}"))

    def checks(self, mr):
        pipes = self._own_pipelines(mr)
        if not pipes or pipes[0]["sha"] != mr.head:
            return None
        p = pipes[0]
        jobs = self.http.pages(f"{self.p}/pipelines/{p['id']}/jobs?include_retried=false")
        out = [self._check(j, p) for j in jobs]
        if p.get("status") in _GL_PENDING:
            out.append(Check(name=f"pipeline {p['id']}", status="pending"))
        # #134: a planned pipeline runs its checks in child pipelines (trigger jobs, `bridges`):
        # their jobs count as the parent's. Only with a `factory-plan` job: a pipeline without one
        # is read as before. A trigger job without its child has the trigger's own status
        # (failed: the child could not be created; manual or skipped: not run).
        bridges = (self.http.pages(f"{self.p}/pipelines/{p['id']}/bridges") or []
                   if any(j.get("name") == PLAN_JOB for j in jobs) else [])
        for b in bridges:
            child = b.get("downstream_pipeline") or {}
            if not child.get("id"):
                out.append(self._check({**b, "name": f"trigger {b.get('name')}"}, p))
                continue
            for j in self.http.pages(f"{self.p}/pipelines/{child['id']}/jobs?include_retried=false"):
                out.append(self._check(j, child))
            if child.get("status") in _GL_PENDING:
                out.append(Check(name=f"pipeline {child['id']}", status="pending"))
        out = _fold_parts(out)
        out += self._not_needed(mr, out)
        return out

    @staticmethod
    def _check(j: dict, p: dict) -> Check:
        return Check(name=j["name"], status="pending" if j["status"] in _GL_PENDING
                     else _GL_STATUS.get(j["status"], j["status"]),
                     allow_failure=bool(j.get("allow_failure")), id=int(j.get("id") or 0),
                     started=j.get("created_at") or p.get("created_at") or "",
                     finished=j.get("finished_at") or "")

    def _not_needed(self, mr, checks):
        """A check the plan of this head did not create (`plan.json` of a green `factory-plan`,
        #134): status `not_needed`. Without a plan, or with an unreadable one, nothing: the check
        is then missing, as before."""
        plans = [c for c in checks if c.name == PLAN_JOB and c.status == "success"]
        if not plans:
            return []
        plan_job = max(plans, key=lambda c: c.id)
        raw = self.http.call("GET", f"{self.p}/jobs/{plan_job.id}/artifacts/{PLAN_FILE}", ok404=True, raw=True)
        try:
            got = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            got = None
        if not isinstance(got, dict) or got.get("head") != mr.head:
            return []
        names = {c.name for c in checks}
        return [Check(name=n, status="not_needed", id=plan_job.id, started=plan_job.started)
                for n, p in sorted((got.get("checks") or {}).items())
                if isinstance(p, dict) and p.get("run") is False and n not in names]

    def blocked_review_heads(self, mr, jobs, limit=20):
        # Earlier MR pipelines, newest first (the first page is enough for `limit` heads).
        out, seen = set(), set()
        for p in self._own_pipelines(mr):
            sha = p.get("sha") or ""
            if not sha or sha == mr.head or sha in seen:
                continue
            if len(seen) >= limit:
                break
            seen.add(sha)
            for j in self.http.pages(f"{self.p}/pipelines/{p['id']}/jobs?include_retried=false"):
                if j.get("name") in jobs and j.get("status") == "failed" and not j.get("allow_failure"):
                    out.add(sha)
                    break
        return out

    def passed_review_heads(self, mr, jobs, limit=20):
        out, seen = [], set()
        for p in self._own_pipelines(mr):
            sha = p.get("sha") or ""
            if not sha or sha == mr.head or sha in seen:
                continue
            if len(seen) >= limit:
                break
            seen.add(sha)
            if any(j.get("name") in jobs and j.get("status") == "success"
                   for j in self.http.pages(f"{self.p}/pipelines/{p['id']}/jobs?include_retried=false")):
                out.append(sha)
        return out

    def changed_paths(self, mr):
        diffs = self.http.pages(f"{self.p}/merge_requests/{mr.number}/diffs")
        return sorted({d["new_path"] for d in diffs} | {d["old_path"] for d in diffs})

    def mr_file_diffs(self, mr):
        return [((d.get("new_path") or d.get("old_path") or ""), d.get("diff") or "")
                for d in self.http.pages(f"{self.p}/merge_requests/{mr.number}/diffs")]

    def open_threads(self, mr):
        ds = self.http.pages(f"{self.p}/merge_requests/{mr.number}/discussions")
        return sum(1 for d in ds if any(n.get("resolvable") and not n.get("resolved")
                                        for n in d.get("notes") or []))

    def comments(self, mr):
        notes = self.http.pages(f"{self.p}/merge_requests/{mr.number}/notes?sort=asc&order_by=created_at")
        return self._unedited_notes(notes, self._note_editors("mergeRequest", mr.number))

    def _unedited_notes(self, notes, editors):
        """#641, #650: the notes as the factory reads them, oldest first, as on GitHub. A note
        someone other than its author edited is left out (fcore.unedited). GitLab moves a note's
        `updated_at` for a reaction or thread activity too, so the editor comes from GraphQL's
        `lastEditedBy` (review of !680); when that cannot be read, a note whose `updated_at`
        moved counts as edited."""
        def edited(n):
            author = (n.get("author") or {}).get("username", "")
            if editors is None:
                return bool(n.get("updated_at")) and n.get("updated_at") != n.get("created_at")
            editor = editors.get(int(n.get("id") or 0))
            return editor is not None and editor != author

        out = [unedited((n.get("author") or {}).get("username", ""), n.get("body") or "",
                        n.get("created_at") or "", edited(n)) for n in notes if not n.get("system")]
        return sorted((c for c in out if c is not None), key=lambda c: c.created_at)

    def _note_editors(self, what, number):
        """{note id: the username that last edited it} for the edited notes of merge request or
        issue *number* (*what*: `mergeRequest` or `issue`), from GraphQL's `lastEditedBy` (null on
        a note nobody edited); None when GraphQL cannot be read."""
        api = self.http.api.rstrip("/")
        url = (api[: -len("/v4")] if api.endswith("/v4") else api) + "/graphql"
        query = ("query($p: ID!, $i: String!, $c: String) { project(fullPath: $p) { " + what + "(iid: $i) {"
                 " notes(first: 100, after: $c) { nodes { id lastEditedBy { username } }"
                 " pageInfo { hasNextPage endCursor } } } } }")
        out, cursor = {}, None
        try:
            for _ in range(100):
                doc = self.http.call("POST", url, {"query": query, "variables": {
                    "p": self.project, "i": str(number), "c": cursor}})
                notes = ((((doc or {}).get("data") or {}).get("project") or {}).get(what) or {}).get("notes")
                if not isinstance(notes, dict) or (doc or {}).get("errors"):
                    return None
                for node in notes.get("nodes") or []:
                    who = (node.get("lastEditedBy") or {}).get("username")
                    nid = str(node.get("id") or "").rsplit("/", 1)[-1]
                    if who and nid.isdigit():
                        out[int(nid)] = who
                page = notes.get("pageInfo") or {}
                if not page.get("hasNextPage"):
                    return out
                cursor = page.get("endCursor")
        except Exception:  # noqa: BLE001 - no GraphQL here: fall back to the update time
            return None
        return None

    def approvers(self, mr):
        # An approval counts for the head only when it was given after the head's LATEST push.
        # GitLab keeps approvals across pushes unless the project resets them ("Remove all
        # approvals when a commit is added", Premium), so the approval API alone could carry an
        # approval of an older head. Every push adds a merge request diff version. The newest
        # version must be the head, and its time is the head's push time: a push of A, then B,
        # then A again leaves two versions with A's sha, and the older one would let an
        # approval of B count for A. An approval's time is the latest "approved this merge
        # request" system note of that user. Newest version not the head (not read, or not
        # there yet): nobody approved it. Bot accounts (access tokens, the merger) never count.
        a = self.http.call("GET", f"{self.p}/merge_requests/{mr.number}/approvals") or {}
        current = {x["user"]["username"]: x["user"].get("id") for x in a.get("approved_by") or []}
        if not current:
            return set()
        versions = [(int(v.get("id") or 0), _ts(v.get("created_at")), v.get("head_commit_sha"))
                    for v in self.http.pages(f"{self.p}/merge_requests/{mr.number}/versions")]
        if not versions or any(v[1] is None for v in versions):
            return set()  # a version without a time could be the newest push: count nobody
        _id, since, sha = max(versions, key=lambda v: (v[0], v[1]))
        if sha != mr.head:
            return set()
        approved_at: dict = {}
        for n in self.http.pages(f"{self.p}/merge_requests/{mr.number}/notes"):
            if n.get("system") and (n.get("body") or "").strip() == "approved this merge request":
                who, t = (n.get("author") or {}).get("username", ""), _ts(n.get("created_at"))
                if t is not None and (who not in approved_at or t > approved_at[who]):
                    approved_at[who] = t
        return {u for u, uid in current.items() if u in approved_at and approved_at[u] > since
                and self._person(uid)}

    def _person(self, uid) -> bool:
        # `bot` is in /users/:id (not in the approvals or user search answers); unknown: not a person.
        if not uid:
            return False
        return (self.http.call("GET", f"/users/{int(uid)}", ok404=True) or {}).get("bot") is False

    def closing_issues(self, mr):
        # GitLab links `Fixes #N` only for MRs into the default branch; for a feature branch the
        # same lines are read from the body.
        rows = self.http.pages(f"{self.p}/merge_requests/{mr.number}/closes_issues")
        return sorted({int(i["iid"]) for i in rows}) or fixes_issues(mr.body)

    def label_events(self, issue):
        rows = self.http.pages(f"{self.p}/issues/{issue}/resource_label_events")
        return [{"created_at": e.get("created_at") or "", "action": e.get("action"),
                 "label": (e.get("label") or {}).get("name") or "",
                 "user": (e.get("user") or {}).get("username", "")} for e in rows]

    def mr_label_events(self, mr):
        rows = self.http.pages(f"{self.p}/merge_requests/{mr.number}/resource_label_events")
        return [{"created_at": e.get("created_at") or "", "action": e.get("action"),
                 "label": (e.get("label") or {}).get("name") or "",
                 "user": (e.get("user") or {}).get("username", "")} for e in rows]

    def issue_is_open(self, issue):
        return (self.http.call("GET", f"{self.p}/issues/{issue}", ok404=True) or {}).get("state") == "opened"

    def issue(self, number):
        # A `Fixes #N` line can name an issue that does not exist here (copied from upstream):
        # it is no issue, so it is not open and carries no label.
        i = self.http.call("GET", f"{self.p}/issues/{number}", ok404=True) or {}
        return Issue(number=int(number), title=i.get("title") or "", body=i.get("description") or "",
                     author=(i.get("author") or {}).get("username", ""), open=i.get("state") == "opened",
                     labels=tuple(i.get("labels") or ()))

    def issue_comments(self, issue):
        # #650: the same rule as a merge request's notes: a note edited by another account is out.
        notes = self.http.pages(f"{self.p}/issues/{issue}/notes?sort=asc&order_by=created_at")
        return self._unedited_notes(notes, self._note_editors("issue", issue))

    def merge(self, mr):
        self.http.call("PUT", f"{self.p}/merge_requests/{mr.number}/merge",
                       {"sha": mr.head, "should_remove_source_branch": mr.same_repo})

    def mr_url(self, mr):
        return self._urls.get(mr.number, "")

    def merged_info(self, mr):
        m = self.http.call("GET", f"{self.p}/merge_requests/{mr.number}")
        if m.get("state") != "merged":
            return {}
        who = m.get("merged_by") or m.get("merge_user") or {}
        return {"merge_commit": m.get("merge_commit_sha") or None, "by": who.get("username") or None,
                "at": m.get("merged_at") or None}

    def rebase(self, mr):
        self.http.call("PUT", f"{self.p}/merge_requests/{mr.number}/rebase")

    def rebase_in_progress(self, mr):
        m = self.http.call("GET", f"{self.p}/merge_requests/{mr.number}?include_rebase_in_progress=true")
        return bool((m or {}).get("rebase_in_progress"))

    def refresh(self, mr):
        m = self.http.call("GET", f"{self.p}/merge_requests/{mr.number}?include_diverged_commits_count=true")
        if mr.mergeable == "behind" or int((m or {}).get("diverged_commits_count") or 0) > 0:
            self.rebase(mr)
            return "rebased"
        self.http.call("POST", f"{self.p}/merge_requests/{mr.number}/pipelines")
        return "new pipeline"

    def retry(self, mr, check):
        self.http.call("POST", f"{self.p}/jobs/{check.id}/retry")

    def comment(self, mr, body):
        self.http.call("POST", f"{self.p}/merge_requests/{mr.number}/notes", {"body": body})

    def comment_issue(self, issue, body):
        self.http.call("POST", f"{self.p}/issues/{issue}/notes", {"body": body})

    def close_issue(self, issue):
        self.http.call("PUT", f"{self.p}/issues/{issue}", {"state_event": "close"})

    def remove_issue_label(self, issue, label):
        self.http.call("PUT", f"{self.p}/issues/{issue}", {"remove_labels": label})

    def branch_status(self, branch):
        # The latest FINISHED pipeline: while a new one runs, the last result still stands. A
        # scheduled pipeline may run only a job of its own (this repository's weekly test
        # budget, allowed to fail), so it never makes the branch green; the newest one, when it
        # is newer than every other finished pipeline and failed, makes it red, as a nightly
        # full run that fails must. A later scheduled run that passes clears that again (#112).
        rows = self.http.call("GET", f"{self.p}/pipelines?ref={q(branch)}&scope=finished"
                                     "&order_by=id&sort=desc&per_page=20") or []
        pushed = [p for p in rows if p.get("source") != "schedule"]
        newest = rows[:1]
        if newest and newest[0].get("source") == "schedule" and newest[0].get("status") == "failed":
            rows = newest
        else:
            rows = pushed[:1]
        if not rows:
            return "unknown", [], ""
        p = rows[0]
        where = p.get("web_url") or f"pipeline {p['id']}"
        if p.get("status") == "success":
            return "green", [], where
        if p.get("status") != "failed":
            return "unknown", [], where
        jobs = self.http.pages(f"{self.p}/pipelines/{p['id']}/jobs?include_retried=false&scope[]=failed")
        return "red", sorted({j["name"] for j in jobs if j.get("status") == "failed"
                              and not j.get("allow_failure")}), where

    def find_issues(self, label):
        rows = self.http.pages(f"{self.p}/issues?state=opened&labels={q(label)}")
        return sorted(int(i["iid"]) for i in rows)

    def last_closed_issue(self, label):
        rows = self.http.call("GET", f"{self.p}/issues?state=closed&labels={q(label)}"
                                     "&order_by=created_at&sort=desc&per_page=1") or []
        return int(rows[0]["iid"]) if rows else None

    def reopen_issue(self, issue):
        self.http.call("PUT", f"{self.p}/issues/{issue}", {"state_event": "reopen"})

    def create_issue(self, title, body, labels):
        out = self.http.call("POST", f"{self.p}/issues", {"title": title, "description": body,
                                                        "labels": ",".join(labels)})
        return int(out["iid"])

    def update_issue(self, issue, body):
        self.http.call("PUT", f"{self.p}/issues/{issue}", {"description": body})

    def review_anchors(self, mr, check):
        # The job log; review.sh prints the anchors line after the transcript.
        out = self.http.call("GET", f"{self.p}/jobs/{check.id}/trace", ok404=True, raw=True)
        return None if out is None else last_anchors(out.decode("utf-8", "replace"), mr.head)

    def review_findings(self, mr, check):
        # #721: the job log's `[FACTORY-FINDING]` lines after its anchors line (review.sh).
        out = self.http.call("GET", f"{self.p}/jobs/{check.id}/trace", ok404=True, raw=True)
        return None if out is None else findings_for(out.decode("utf-8", "replace"), mr.head)

    def review_waited(self, mr, check):
        # #612: the job log's `[FACTORY-WAITED] <sha> <job>` line (review.sh).
        out = self.http.call("GET", f"{self.p}/jobs/{check.id}/trace", ok404=True, raw=True)
        return None if out is None else waited_for(out.decode("utf-8", "replace"), mr.head)

    def review_capped(self, mr, check):
        # #614: the job log's `[FACTORY-CAPPED] <sha> <rounds>` line (review.sh).
        out = self.http.call("GET", f"{self.p}/jobs/{check.id}/trace", ok404=True, raw=True)
        return out is not None and capped_for(out.decode("utf-8", "replace"), mr.head)

    def review_runs(self, mr, job, limit=20, finished=False):
        # #613: the head's own earlier pipelines count too (a second pipeline on the same commit).
        # `limit=None` (#614): every pipeline of the merge request, page by page; a pipeline keeps
        # its sha after a force push, so a rewritten head is still read.
        ok = {"success", "failed"} if finished else {"success"}
        pipes = self._own_pipelines(mr, every=limit is None)
        out = []
        for p in pipes if limit is None else pipes[:limit]:
            sha = p.get("sha") or ""
            if not sha:
                continue
            for j in self.http.pages(f"{self.p}/pipelines/{p['id']}/jobs?include_retried=false"):
                if j.get("name") == job and j.get("status") in ok:
                    out.append((sha, self._check(j, p)))
        return out

    def review_prompt(self, mr, check, sha):
        # #613: the job log's `[FACTORY-PROMPT] <sha> <hash>` line (review.sh), the first one.
        out = self.http.call("GET", f"{self.p}/jobs/{check.id}/trace", ok404=True, raw=True)
        return None if out is None else prompt_for(out.decode("utf-8", "replace"), sha)

    def earlier_attempts(self, mr, check):
        # `checks` reads each pipeline with `include_retried=false`: a review job retried on this head
        # (by `retry: exit_codes` or by hand) shows only its newest attempt. The earlier ones, of the
        # head's own pipelines, for the second infra failure of #100.
        # A planned pipeline (#134) runs its checks in child pipelines: their attempts count too.
        out = []
        for p in self._own_pipelines(mr):
            if p.get("sha") != mr.head:
                continue
            pipes = [p] + [b["downstream_pipeline"] for b in self.http.pages(f"{self.p}/pipelines/{p['id']}/bridges") or []
                           if (b.get("downstream_pipeline") or {}).get("id")]
            for q in pipes:
                for j in self.http.pages(f"{self.p}/pipelines/{q['id']}/jobs?include_retried=true"):
                    if j.get("name") == check.name and int(j.get("id") or 0) != check.id:
                        out.append(self._check(j, q))
        return out

    def job_skipped(self, mr, check):
        # A green job's log; no log (expired) cannot show a skip, so the job counts as it did before.
        out = self.http.call("GET", f"{self.p}/jobs/{check.id}/trace", ok404=True, raw=True)
        return out is not None and skipped_for(out.decode("utf-8", "replace"), mr.head)

    def screenshot_opens(self, url):
        # Only an upload of this forge, read through the API (`GET /projects/:id/uploads/:secret/
        # :filename`, GitLab 17.4+) with the read token: a `/-/raw/<sha>/...` or `/-/blob/` link,
        # a link to another host or over plain http is no screenshot and is not fetched (#456).
        # The host is the forge's own (`self.host`), not the API's: behind `via` the API is a
        # loopback proxy, and the upload is still read through it (#483).
        u = _split(url)
        if u is None:
            return None
        if u.netloc and (u.scheme != "https" or u.netloc.lower() != self.host):
            return None
        if not u.netloc and (u.scheme or not u.path.startswith("/")):
            return None
        m = GL_UPLOAD.search(u.path)
        if not m:
            return None
        if not self._uploads_api():
            return True  # GitLab before 17.4 has no API to read an upload: its shape is the check
        name = urllib.parse.unquote(m.group(2))
        return open_image(self.http, f"{self.http.api}{self.p}/uploads/{m.group(1)}/{q(name)}")

    def _uploads_api(self) -> bool:
        """Whether this GitLab reads an upload through the API (17.4 and later), from `/version`,
        asked once. A refused `/version` (401, 403, 404: a token without the scope) or an
        answer that is not a version counts as older: the link's shape is then the check, as
        before 17.4. Any other failure raises and is asked again next time."""
        if self._uploads is None:
            try:
                v = (self.http.call("GET", "/version") or {}).get("version") or ""
            except ForgeError as e:
                if e.status not in (401, 403, 404):
                    raise
                v = ""
            m = re.match(r"(\d+)\.(\d+)", str(v))
            self._uploads = bool(m) and (int(m.group(1)), int(m.group(2))) >= (17, 4)
        return self._uploads


# ---------------------------------------------------------------- GitHub

_GH_DONE = {"success": "success", "failure": "failed", "timed_out": "failed", "startup_failure": "failed",
            "action_required": "failed", "cancelled": "cancelled", "skipped": "skipped", "stale": "skipped",
            "neutral": "neutral"}
_GH_STATE = {"success": "success", "failure": "failed", "error": "failed", "pending": "pending"}
STATUS_APP = "commit-status"

_THREADS = """query($o:String!,$r:String!,$n:Int!,$c:String){repository(owner:$o,name:$r){
pullRequest(number:$n){reviewThreads(first:100,after:$c){nodes{isResolved}
pageInfo{hasNextPage endCursor}}}}}"""


GH_MAX_FILES = 3000   # what `GET /pulls/{n}/files` lists at most


class GitHub(Forge):
    kind = "github"
    mr_ref = "#"

    def __init__(self, api: str, project: str, token: str, transport=None, graphql: str = "",
                 merge_method: str = "merge"):
        self.http = _Http(api, {"Authorization": f"Bearer {token}",
                                "Accept": "application/vnd.github+json",
                                "X-GitHub-Api-Version": "2022-11-28"}, transport)
        self.graphql = graphql or (api.rstrip("/").removesuffix("/v3") + "/graphql"
                                   if api.rstrip("/").endswith("/api/v3") else api.rstrip("/") + "/graphql")
        self.owner, self.repo = project.split("/", 1)
        self.r = f"/repos/{q(self.owner)}/{q(self.repo)}"
        self.merge_method = merge_method
        self._urls: dict[int, str] = {}        # pull request -> its web address, as the forge gave it

    def default_branch(self):
        return self.http.call("GET", self.r)["default_branch"]

    def read_file(self, path, ref):
        path_q = "/".join(q(p) for p in path.split("/"))
        out = self.http.call("GET", f"{self.r}/contents/{path_q}?ref={q(ref)}", ok404=True)
        if out is None:
            return None
        import base64  # noqa: PLC0415
        if not isinstance(out, dict) or out.get("type", "file") != "file":
            raise ForgeError(200, f"{path} at {ref} is not a file")
        content = out.get("content") or ""
        if not content and out.get("size"):
            # #808: over 1 MB the contents answer carries no content (encoding "none"): the blob
            # does. A file that still reads empty is an error, never an empty file.
            blob = self.http.call("GET", f"{self.r}/git/blobs/{q(out.get('sha') or '')}", ok404=True) or {}
            content = blob.get("content") or ""
            if not content:
                raise ForgeError(200, f"{path} at {ref}: GitHub returned no content for {out.get('size')} bytes")
        return base64.b64decode(content).decode("utf-8")

    def blob_id(self, path, ref):
        path_q = "/".join(q(p) for p in path.split("/"))
        out = self.http.call("GET", f"{self.r}/contents/{path_q}?ref={q(ref)}", ok404=True)
        if out is None:
            return None
        if not isinstance(out, dict) or out.get("type", "file") != "file":
            raise ForgeError(200, f"{path} at {ref} is not a file")
        return out["sha"]

    def branch_exists(self, branch):
        return self.http.call("GET", f"{self.r}/branches/{q(branch)}", ok404=True) is not None

    def target_trigger(self, mr):
        """#712: whether the workflow copy that `pull_request_target` runs has that trigger. GitHub
        runs that event from the repository's DEFAULT branch, whatever *mr* targets (a feature
        branch too), as factory-tier's `target_run` reads it. A read the forge refuses raises: no
        rule decides on it."""
        return has_target_trigger(self.read_file(FACTORY_WORKFLOW, self.default_branch()))

    def _mr(self, p: dict) -> MR:
        state = p.get("mergeable_state") or "unknown"
        if p.get("mergeable") is None or state == "unknown":
            mergeable = "checking"
        elif state == "dirty" or p.get("mergeable") is False:
            mergeable = "conflict"
        elif state == "behind":
            mergeable = "behind"
        else:
            mergeable = "ok"
        head_repo = ((p.get("head") or {}).get("repo") or {}).get("full_name")
        base_repo = ((p.get("base") or {}).get("repo") or {}).get("full_name")
        if p.get("html_url"):
            self._urls[p["number"]] = p["html_url"]
        return MR(number=p["number"], title=p.get("title") or "", body=p.get("body") or "",
                  source=p["head"]["ref"], target=p["base"]["ref"], head=p["head"]["sha"],
                  draft=bool(p.get("draft")), labels=tuple(x["name"] for x in p.get("labels") or []),
                  author=(p.get("user") or {}).get("login", ""), mergeable=mergeable,
                  same_repo=head_repo is not None and head_repo == base_repo)

    def open_mrs(self):
        rows = self.http.pages(f"{self.r}/pulls?state=open&sort=created&direction=asc")
        # The list has no mergeability: read each pull request.
        return [self.get_mr(p["number"]) for p in rows]

    def get_mr(self, number):
        return self._mr(self.http.call("GET", f"{self.r}/pulls/{number}"))

    def checks(self, mr):
        runs = self.http.pages(f"{self.r}/commits/{mr.head}/check-runs?filter=all", key="check_runs")
        wf_runs = self.http.pages(f"{self.r}/actions/runs?head_sha={mr.head}", key="workflow_runs")
        suite_path = {w.get("check_suite_id"): (w.get("path") or "").split("@", 1)[0] for w in wf_runs}
        suite_event = {w.get("check_suite_id"): w.get("event") or "" for w in wf_runs}
        out = []
        for c in runs:
            status = "pending" if c.get("status") != "completed" else _GH_DONE.get(c.get("conclusion"), "failed")
            suite = (c.get("check_suite") or {}).get("id")
            check = Check(name=c["name"], status=status, app=((c.get("app") or {}).get("slug") or ""),
                          workflow=suite_path.get(suite, ""),
                          id=int(c.get("id") or 0), started=c.get("started_at") or "",
                          finished=(c.get("completed_at") or "") if status != "pending" else "")
            out.append((check, suite_event.get(suite, "")))
        # GitHub only (#724): reviews from the pull_request_target run when the default branch's
        # workflow has that trigger.
        out = _two_runs(out, self.target_trigger(mr))
        combined = self.http.call("GET", f"{self.r}/commits/{mr.head}/status") or {}
        for s in combined.get("statuses") or []:
            out.append(Check(name=s["context"], status=_GH_STATE.get(s.get("state"), "failed"),
                             app=STATUS_APP, id=int(s.get("id") or 0), started=s.get("created_at") or ""))
        return _fold_matrix(out) or None

    def blocked_review_heads(self, mr, jobs, limit=20):
        # The pull request's commits (a head rebased away is no longer listed), newest `limit`.
        shas = [c["sha"] for c in self.http.pages(f"{self.r}/pulls/{mr.number}/commits")
                if c.get("sha") and c["sha"] != mr.head][-limit:]
        out = set()
        for sha in shas:
            runs = self.http.pages(f"{self.r}/commits/{sha}/check-runs?filter=latest", key="check_runs")
            if any(r.get("name") in jobs and (r.get("app") or {}).get("slug") == "github-actions"
                   and r.get("conclusion") in ("failure", "timed_out") for r in runs):
                out.add(sha)
        return out

    def passed_review_heads(self, mr, jobs, limit=20):
        shas = [c["sha"] for c in self.http.pages(f"{self.r}/pulls/{mr.number}/commits")
                if c.get("sha") and c["sha"] != mr.head][-limit:]
        out = []
        for sha in reversed(shas):
            runs = self.http.pages(f"{self.r}/commits/{sha}/check-runs?filter=latest", key="check_runs")
            if any(r.get("name") in jobs and (r.get("app") or {}).get("slug") == "github-actions"
                   and r.get("conclusion") == "success" for r in runs):
                out.append(sha)
        return out

    def changed_paths(self, mr):
        # GitHub lists at most 3,000 files of a pull request and says nothing about the rest.
        # A gate path among the unlisted ones would pass unseen, so a short list is no list.
        pr = self.http.call("GET", f"{self.r}/pulls/{mr.number}") or {}
        # The list and the count are the current head's; the rules judge, and the merge is pinned
        # to, `mr.head`. After a push they are another commit's: try again on the next pass.
        if ((pr.get("head") or {}).get("sha") or "") != mr.head:
            raise ForgeError(200, f"pull request {mr.number} moved on from {mr.head[:12]}: its files are "
                                  "read again on the next pass")
        total = pr.get("changed_files")
        if not isinstance(total, int) or isinstance(total, bool) or total > GH_MAX_FILES:
            raise ForgeError(200, f"pull request {mr.number} changes {total} files and GitHub lists at "
                                  f"most {GH_MAX_FILES}: the paths it touches cannot be checked")
        files = self.http.pages(f"{self.r}/pulls/{mr.number}/files")
        listed = len({f["filename"] for f in files})   # a row repeated across pages counts once
        if listed < total:
            raise ForgeError(200, f"pull request {mr.number} changes {total} files and GitHub listed "
                                  f"{listed}: the paths it touches cannot be checked")
        return sorted({f["filename"] for f in files} | {f["previous_filename"] for f in files
                                                         if f.get("previous_filename")})

    def mr_file_diffs(self, mr):
        return [((f.get("filename") or ""), f.get("patch") or "")
                for f in self.http.pages(f"{self.r}/pulls/{mr.number}/files")]

    def open_threads(self, mr):
        n, cursor = 0, None
        while True:
            out = self.http.call("POST", self.graphql, {"query": _THREADS, "variables": {
                "o": self.owner, "r": self.repo, "n": mr.number, "c": cursor}})
            if out.get("errors"):
                raise ForgeError(200, json.dumps(out["errors"])[:300])
            t = out["data"]["repository"]["pullRequest"]["reviewThreads"]
            n += sum(1 for x in t["nodes"] if not x["isResolved"])
            if not t["pageInfo"]["hasNextPage"]:
                return n
            cursor = t["pageInfo"]["endCursor"]

    def comments(self, mr):
        return self._unedited_comments(self.http.pages(f"{self.r}/issues/{mr.number}/comments"))

    @staticmethod
    def _unedited_comments(rows):
        # #641, #650: an edited comment is left out (fcore.unedited); GitHub does not say who
        # edited it, so any edit counts.
        out = [unedited((c.get("user") or {}).get("login", ""), c.get("body") or "", c.get("created_at") or "",
                        bool(c.get("updated_at")) and c.get("updated_at") != c.get("created_at")) for c in rows]
        return [c for c in out if c is not None]

    def approvers(self, mr):
        # The latest review of each person counts, and only when it approved the current head.
        # A review by an app or another bot account (`type` not "User") never counts.
        last = {}
        for r in self.http.pages(f"{self.r}/pulls/{mr.number}/reviews"):
            if r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
                last[(r.get("user") or {}).get("login", "")] = r
        return {u for u, r in last.items() if r["state"] == "APPROVED" and r.get("commit_id") == mr.head
                and (r.get("user") or {}).get("type") == "User"}

    def closing_issues(self, mr):
        return fixes_issues(mr.body)

    def label_events(self, issue):
        rows = self.http.pages(f"{self.r}/issues/{issue}/timeline")
        return [{"created_at": e.get("created_at") or "",
                 "action": "add" if e["event"] == "labeled" else "remove",
                 "label": (e.get("label") or {}).get("name") or "",
                 "user": (e.get("actor") or {}).get("login", "")}
                for e in rows if e.get("event") in ("labeled", "unlabeled")]

    def mr_label_events(self, mr):
        return self.label_events(mr.number)  # a pull request's timeline is its issue's

    def issue_is_open(self, issue):
        return (self.http.call("GET", f"{self.r}/issues/{issue}", ok404=True) or {}).get("state") == "open"

    def issue(self, number):
        # A `Fixes #N` line can name an issue that does not exist here: no issue, no label.
        i = self.http.call("GET", f"{self.r}/issues/{number}", ok404=True) or {}
        return Issue(number=int(number), title=i.get("title") or "", body=i.get("body") or "",
                     author=(i.get("user") or {}).get("login", ""), open=i.get("state") == "open",
                     labels=tuple(x["name"] if isinstance(x, dict) else str(x) for x in i.get("labels") or ()))

    def issue_comments(self, issue):
        return self._unedited_comments(self.http.pages(f"{self.r}/issues/{issue}/comments"))

    def merge(self, mr):
        self.http.call("PUT", f"{self.r}/pulls/{mr.number}/merge",
                       {"sha": mr.head, "merge_method": self.merge_method})
        if mr.same_repo:
            try:
                self.http.call("DELETE", f"{self.r}/git/refs/heads/{q(mr.source)}")
            except ForgeError:
                pass  # a protected or already deleted branch: the merge itself is done

    def mr_url(self, mr):
        return self._urls.get(mr.number, "")

    def merged_info(self, mr):
        p = self.http.call("GET", f"{self.r}/pulls/{mr.number}")
        if not p.get("merged"):
            return {}
        return {"merge_commit": p.get("merge_commit_sha") or None,
                "by": (p.get("merged_by") or {}).get("login") or None, "at": p.get("merged_at") or None}

    def rebase(self, mr):
        # GitHub's API updates a branch by merging the base into it (no rebase endpoint).
        self.http.call("PUT", f"{self.r}/pulls/{mr.number}/update-branch", {"expected_head_sha": mr.head})

    def rebase_in_progress(self, mr):
        return False  # update-branch is fire-and-forget; a new head shows when it is done

    def refresh(self, mr):
        # Behind its base: update the branch (a new head runs every workflow). Up to date: re-run
        # the head's workflow runs (the merger's token then needs `actions: write`).
        cmp = self.http.call("GET", f"{self.r}/compare/{q(mr.target)}...{mr.head}") or {}
        if mr.mergeable == "behind" or int(cmp.get("behind_by") or 0) > 0:
            self.rebase(mr)
            return "updated"
        runs = self.http.pages(f"{self.r}/actions/runs?head_sha={mr.head}", key="workflow_runs")
        for w in runs:
            self.http.call("POST", f"{self.r}/actions/runs/{w['id']}/rerun")
        return f"re-ran {len(runs)} workflow run(s)"

    def retry(self, mr, check):
        # A check run of GitHub Actions has the id of its job (the merger's token needs
        # `actions: write`, as for refresh).
        self.http.call("POST", f"{self.r}/actions/jobs/{check.id}/rerun")

    def comment(self, mr, body):
        self.http.call("POST", f"{self.r}/issues/{mr.number}/comments", {"body": body})

    def comment_issue(self, issue, body):
        self.http.call("POST", f"{self.r}/issues/{issue}/comments", {"body": body})

    def close_issue(self, issue):
        self.http.call("PATCH", f"{self.r}/issues/{issue}", {"state": "closed", "state_reason": "completed"})

    def remove_issue_label(self, issue, label):
        self.http.call("DELETE", f"{self.r}/issues/{issue}/labels/{q(label)}", ok404=True)

    def branch_status(self, branch):
        sha = self.http.call("GET", f"{self.r}/commits/{q(branch)}")["sha"]
        runs = self.http.pages(f"{self.r}/commits/{sha}/check-runs?filter=latest", key="check_runs")
        combined = self.http.call("GET", f"{self.r}/commits/{sha}/status") or {}
        states = [("pending" if c.get("status") != "completed"
                   else _GH_DONE.get(c.get("conclusion"), "failed"), c["name"]) for c in runs]
        states += [(_GH_STATE.get(s.get("state"), "failed"), s["context"])
                   for s in combined.get("statuses") or []]
        failing = sorted({n for st, n in states if st == "failed"})
        if failing:
            return "red", failing, f"commit {sha[:12]}"
        if any(st == "pending" for st, _n in states):
            return "pending", [], f"commit {sha[:12]}"
        return ("green" if states else "unknown"), [], f"commit {sha[:12]}"

    def find_issues(self, label):
        rows = self.http.pages(f"{self.r}/issues?state=open&labels={q(label)}")
        return sorted(int(i["number"]) for i in rows if "pull_request" not in i)

    def last_closed_issue(self, label):
        # #543, as #503 on GitLab: the newest closed issue with the label (newest created, as
        # GitLab's `created_at desc`). GitHub lists pull requests among issues: they are skipped,
        # so one page of them never hides the issue.
        rows = self.http.call("GET", f"{self.r}/issues?state=closed&labels={q(label)}"
                                     "&sort=created&direction=desc&per_page=100") or []
        issues = [int(i["number"]) for i in rows if "pull_request" not in i]
        return issues[0] if issues else None

    def reopen_issue(self, issue):
        self.http.call("PATCH", f"{self.r}/issues/{issue}", {"state": "open"})

    def create_issue(self, title, body, labels):
        return int(self.http.call("POST", f"{self.r}/issues",
                                  {"title": title, "body": body, "labels": labels})["number"])

    def update_issue(self, issue, body):
        self.http.call("PATCH", f"{self.r}/issues/{issue}", {"body": body})

    def branch_head(self, branch):
        out = self.http.call("GET", f"{self.r}/branches/{q(branch)}", ok404=True)
        sha = ((out or {}).get("commit") or {}).get("sha")
        return str(sha) if sha else None

    def _annotations(self, check, title):
        # A job's notices and errors, as GitHub keeps them on its check run: the job log is a
        # redirect to storage that the token must not follow (as for review_anchors).
        if check.app != "github-actions":
            return []
        rows = self.http.pages(f"{self.r}/check-runs/{check.id}/annotations")
        return [(a.get("message") or "").strip() for a in rows if a.get("title") == title]

    def merge_base_target(self, mr, check):
        # #542: the repo-wide-merge job writes `[FACTORY-MERGE-BASE] <head> <target sha>` as a
        # `factory-merge-base` notice before any of the pull request's code runs; the first one
        # for the head counts, as on GitLab.
        text = "\n".join("[FACTORY-MERGE-BASE] " + m for m in self._annotations(check, "factory-merge-base"))
        return merge_base_for(text, mr.head)

    def merge_failures(self, mr, check):
        # One `factory-merge-failed` error per failed test node id (at most ten: GitHub keeps ten
        # errors of a step).
        return list(dict.fromkeys(m for m in self._annotations(check, "factory-merge-failed") if m))

    def review_anchors(self, mr, check):
        # The job's annotations (the job log is a redirect to storage, and the token must not
        # follow it). review.sh writes the line as a `factory-anchors` notice after the
        # transcript, which it prints with workflow commands stopped.
        if check.app != "github-actions":
            return None
        rows = self.http.pages(f"{self.r}/check-runs/{check.id}/annotations")
        text = "\n".join("[FACTORY-ANCHORS] " + (a.get("message") or "").strip() for a in rows
                         if a.get("title") == "factory-anchors")
        return last_anchors(text, mr.head)

    def review_findings(self, mr, check):
        # #721: review.sh writes each `[FACTORY-FINDING]` line also as a `factory-finding` notice,
        # after the anchors notice; the transcript is printed with workflow commands stopped.
        if check.app != "github-actions":
            return None
        rows = self.http.pages(f"{self.r}/check-runs/{check.id}/annotations")
        marks = {"factory-anchors": "[FACTORY-ANCHORS] ", "factory-finding": "[FACTORY-FINDING] "}
        text = "\n".join(marks[a.get("title")] + (a.get("message") or "").strip() for a in rows
                         if a.get("title") in marks)
        return findings_for(text, mr.head)

    def review_waited(self, mr, check):
        # #612: review.sh writes `[FACTORY-WAITED] <sha> <job>` also as a `factory-waited` notice.
        if check.app != "github-actions":
            return None
        # The anchors notice too: a job that printed one ran a model, and its wait never counts.
        rows = self.http.pages(f"{self.r}/check-runs/{check.id}/annotations")
        marks = {"factory-waited": "[FACTORY-WAITED] ", "factory-anchors": "[FACTORY-ANCHORS] "}
        text = "\n".join(marks[a.get("title")] + (a.get("message") or "").strip() for a in rows
                         if a.get("title") in marks)
        return waited_for(text, mr.head)

    def review_capped(self, mr, check):
        # #614: review.sh writes `[FACTORY-CAPPED] <sha> <rounds>` also as a `factory-capped`
        # notice; with the anchors notice a job that printed one ran a model, and it never counts.
        if check.app != "github-actions":
            return False
        rows = self.http.pages(f"{self.r}/check-runs/{check.id}/annotations")
        marks = {"factory-capped": "[FACTORY-CAPPED] ", "factory-anchors": "[FACTORY-ANCHORS] "}
        text = "\n".join(marks[a.get("title")] + (a.get("message") or "").strip() for a in rows
                         if a.get("title") in marks)
        return capped_for(text, mr.head)

    def review_runs(self, mr, job, limit=20, finished=False):
        # #613: the pull request's commits, its head included, newest first; every run of the job
        # (`filter=all`), so a second run on the same commit finds the first.
        shas = [c["sha"] for c in self.http.pages(f"{self.r}/pulls/{mr.number}/commits") if c.get("sha")]
        if limit is None:
            shas = self._rewritten_heads(mr, shas) + shas
        if mr.head not in shas:
            shas.append(mr.head)
        ok = {"success": "success", "failure": "failed"} if finished else {"success": "success"}
        # #712: a keyed job counts only from its own event's run (`fcore._two_runs`).
        want = (("pull_request_target" if self.target_trigger(mr) else "pull_request")
                if job.startswith(TARGET_JOB_PREFIXES) else None)
        out = []
        for sha in reversed(shas if limit is None else shas[-limit:]):
            runs = self.http.pages(f"{self.r}/commits/{sha}/check-runs?filter=all", key="check_runs")
            mine = [r for r in runs if r.get("name") == job and (r.get("app") or {}).get("slug") == "github-actions"
                    and r.get("conclusion") in ok]
            if not mine:
                continue
            # #641: only a run of the factory's own workflow file, as `_matches` counts a check: a
            # pull request can add another workflow with a job of the same name. Both code hosts:
            # GitLab has no second source to tell apart. A GitLab pipeline runs one configuration,
            # the CI file and its includes, and `fcore.ci_files_ungated` holds every change to
            # those for a person, as `.github/workflows/**` is held here.
            suites = self._suite_paths(sha)
            # #712, GitHub only (#724): the factory's workflow runs twice per head. As `_two_runs`
            # counts a review, a keyed job's `pull_request` run is no review while the default
            # branch's workflow has the `pull_request_target` trigger. The pull request's own
            # workflow file chooses what its `pull_request` run does, so a green one there could
            # be forged.
            for r in mine:
                path, event = suites.get((r.get("check_suite") or {}).get("id"), ("", ""))
                if path != FACTORY_WORKFLOW:
                    continue
                if want and event != want:
                    continue
                out.append((sha, Check(name=job, status=ok[r["conclusion"]], app="github-actions", workflow=path,
                                       id=int(r.get("id") or 0), started=r.get("started_at") or "",
                                       finished=r.get("completed_at") or "")))
        return out

    def _suite_paths(self, sha):
        """{check suite id: (the workflow file it ran, its event)}, for the workflow runs of *sha*."""
        wf_runs = self.http.pages(f"{self.r}/actions/runs?head_sha={sha}", key="workflow_runs")
        return {w.get("check_suite_id"): ((w.get("path") or "").split("@", 1)[0], w.get("event") or "")
                for w in wf_runs}

    def _rewritten_heads(self, mr, listed):
        # #614: the heads a force push took out of `pulls/{n}/commits` (which also stops at 250
        # commits). Each head the pull request had ran the factory workflow (`pull_request`): its
        # runs on the pull request's head branch, from the head repository, since the pull request
        # was opened. Oldest first, none of `listed`. A head repository that is gone gives none.
        p = self.http.call("GET", f"{self.r}/pulls/{mr.number}") or {}
        repo = ((p.get("head") or {}).get("repo") or {}).get("full_name")
        if not repo:
            return []
        opened = p.get("created_at") or ""
        runs = self.http.pages(f"{self.r}/actions/runs?event=pull_request&branch={q(mr.source)}",
                               key="workflow_runs")
        out: list[str] = []
        for w in sorted(runs, key=lambda w: w.get("created_at") or ""):
            sha = w.get("head_sha") or ""
            if (sha and sha not in listed and sha not in out and w.get("head_branch") == mr.source
                    and (w.get("head_repository") or {}).get("full_name") == repo
                    and (w.get("created_at") or "") >= opened):
                out.append(sha)
        return out

    def review_prompt(self, mr, check, sha):
        # #613: review.sh writes `[FACTORY-PROMPT] <sha> <hash>` also as a `factory-prompt` notice,
        # before the transcript, which it prints with workflow commands stopped.
        if check.app != "github-actions":
            return None
        rows = self.http.pages(f"{self.r}/check-runs/{check.id}/annotations")
        text = "\n".join("[FACTORY-PROMPT] " + (a.get("message") or "").strip() for a in rows
                         if a.get("title") == "factory-prompt")
        return prompt_for(text, sha)

    def screenshot_opens(self, url):
        # An attachment uploaded to the pull request: `https://<forge host>/user-attachments/
        # assets/<id>`, and on github.com also its storage (`user-images.githubusercontent.com`,
        # `private-user-images.githubusercontent.com`). GitHub
        # answers either with a redirect to signed storage that the token must not follow, so the
        # link's shape is the check; every other link is no screenshot (#456).
        u = _split(url)
        if u is None:
            return None
        if u.scheme != "https" or not u.netloc:
            return None
        host, own = u.netloc.lower(), web_host(self.http.api, self.kind)
        if host == own and u.path.startswith("/user-attachments/assets/") and len(u.path) > len("/user-attachments/assets/"):
            return True
        if own == "github.com" and host in ("user-images.githubusercontent.com",
                                            "private-user-images.githubusercontent.com"):
            return True
        if host == own:
            return self._picture_opens(u)
        return None

    def _picture_opens(self, u):
        # #541: GitHub has no upload API, so `ee-crew picture` writes the picture to the
        # repository's `factory/pictures` branch and links it at that commit:
        # `https://<host>/<owner>/<repo>/blob/<commit>/pr-<n>/<file>?raw=true`. It counts when
        # the link is this repository's, the commit is on that branch, and the file there is an
        # image by its first bytes; any other link into a commit or a branch is no screenshot.
        m = PICTURE_PATH.fullmatch(u.path)
        if not m or u.query not in ("raw=true", "raw=1") or u.fragment:
            return None
        if (m["owner"].lower(), m["repo"].lower()) != (self.owner.lower(), self.repo.lower()):
            return None
        sha, path = m["sha"].lower(), m["path"]
        cmp = self.http.call("GET", f"{self.r}/compare/{sha}...{q(PICTURES_BRANCH)}", ok404=True)
        if not isinstance(cmp, dict) or cmp.get("behind_by") != 0:
            return False   # not a commit of the pictures branch (or gone): shows nothing trusted
        import base64  # noqa: PLC0415
        meta = self.http.call("GET", f"{self.r}/contents/{path}?ref={sha}", ok404=True)
        if not isinstance(meta, dict) or meta.get("type", "file") != "file":
            return False
        content = meta.get("content") or ""
        if not content and meta.get("sha"):
            # Over 1 MB the contents answer carries no content: the blob does.
            blob = self.http.call("GET", f"{self.r}/git/blobs/{q(meta['sha'])}", ok404=True) or {}
            content = blob.get("content") or ""
        try:
            data = base64.b64decode(content.replace("\n", "")[:64])
        except (ValueError, TypeError):
            return False
        return is_image(data)


def _split(url: str) -> urllib.parse.SplitResult | None:
    """A screenshot link as `urlsplit` reads it, or None when it cannot (`http://[` raises
    ValueError): such a link is no upload, and one comment must not stop the merger (#481)."""
    try:
        return urllib.parse.urlsplit(url.strip().strip("<>"))
    except ValueError:
        return None


# ---------------------------------------------------------------- construction


def github_api(url: str) -> str:
    """REST base for a GitHub web URL: github.com, GHE.com (data residency) or GitHub Enterprise Server."""
    u = urllib.parse.urlsplit(url.rstrip("/"))
    host = u.netloc.lower()
    if host in ("github.com", "www.github.com", "api.github.com"):
        return "https://api.github.com"
    if host.endswith(".ghe.com"):
        return f"https://api.{host.removeprefix('api.')}"
    return f"{u.scheme}://{u.netloc}{u.path}/api/v3"


LOOPBACK = ("127.0.0.1", "::1", "localhost")


def check_url(url: str) -> None:
    """Refuse a forge URL the token must not travel to: anything but https, except plain http
    to the loopback (a local test forge). Raises ValueError."""
    # The messages name the scheme and host only: the URL may carry `user:password@`.
    u = urllib.parse.urlsplit(url)
    if not u.hostname:
        raise ValueError("forge URL has no scheme or host: write it as https://<host>")
    if u.scheme == "https" or (u.scheme == "http" and u.hostname in LOOPBACK):
        return
    raise ValueError(f"forge URL {u.scheme}://{u.hostname} must be https:// "
                     "(plain http only to 127.0.0.1 or localhost)")


def make_forge(kind: str, url: str, project: str, token: str, transport=None, merge_method="merge",
               direct: bool = False, host: str = "") -> Forge:
    """`host`: a GitLab's own web host when `url` reaches it through a proxy (#483)."""
    check_url(url)
    transport = transport or (Transport(direct=True) if direct else None)
    if kind == "gitlab":
        return GitLab(url.rstrip("/") + "/api/v4", project, token, transport, host=host)
    if kind == "github":
        return GitHub(github_api(url), project, token, transport, merge_method=merge_method)
    raise ValueError(f"unknown forge {kind!r}: gitlab or github")

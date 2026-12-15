"""Test harness: one scenario description, rendered as recorded API responses for GitLab or GitHub.

The real adapters in factory/forges.py run against these responses through a fake transport,
so the same merge scenario checks both forges end to end (rules, adapter, merger loop).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import types
import urllib.parse
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "factory"))
sys.path.insert(0, os.path.join(ROOT, "merger"))
sys.path.insert(0, os.path.join(ROOT, "review"))


class _Skip(Exception):
    pass


class _Report(Exception):
    pass


_stub = types.ModuleType("kiro_crew.cron_script")
_stub.Skip, _stub.Report = _Skip, _Report
sys.modules.setdefault("kiro_crew", types.ModuleType("kiro_crew"))
sys.modules.setdefault("kiro_crew.cron_script", _stub)

HEAD = "a" * 40
OTHER = "b" * 40
MAIN = "e" * 40
GH_WORKFLOW = ".github/workflows/factory.yml"
GH_CI = ".github/workflows/ci.yml"

FACTORY_YML = """\
version: 1
forge: {{kind: {kind}, url: {url}, project: grp/app}}
default_branch: main
humans: [alice]
# #641: with no `crew` list nobody speaks as the crew; the crew's accounts of these tests.
crew: [crew, crew-bot]
triager: [crew]
checks:
  check: {check}
  e2e: {e2e}
tiers:
  T1: {{title: Small bug, label: "tier::1", checks: [check, ai-review], automerge: true}}
  T2: {{title: Small addition, label: "tier::2", checks: [check, e2e, ai-review], automerge: false}}
  T3: {{title: Feature, label: "tier::3", checks: [check, e2e, ai-review], automerge: false, needs_start: contracts}}
review: {{models: [m-one, m-two]}}
designs: {{dir: docs/designs, branches: "feature/*"}}
evidence: {{screenshot_when: ["web/**/*.tsx"], screenshot_except: ["**/*.test.tsx"]}}
gate_paths: [factory.yml, "factory/**", "**/migrations/**", "docs/designs/**", .gitlab-ci.yml, ".github/workflows/**"]
"""


def factory_yml(kind: str, extra: str = "") -> str:
    if kind == "gitlab":
        text = FACTORY_YML.format(kind=kind, url="https://git.example/gitlab", check="{job: check}",
                                  e2e="{job: e2e}")
    else:
        text = FACTORY_YML.format(kind=kind, url="https://github.com",
                                  check="{job: check, workflow: " + GH_CI + "}",
                                  e2e="{job: e2e, workflow: " + GH_CI + "}")
    return text + extra


@dataclass
class Scn:
    """One merge situation, forge-neutral. Check status: success | failed | pending | skipped | not-needed."""
    number: int = 7
    title: str = "Fix the counter"
    body: str = "**Goal:** the change the test is about.\n\nFixes #1\n"  # a crew MR by the template (#225)
    source: str = "crew/fix-1"
    target: str = "main"
    head: str = HEAD
    draft: bool = False
    labels: list = field(default_factory=list)
    mergeable: str = "ok"            # ok | behind | conflict | checking
    checks: list = field(default_factory=lambda: [("check", "success"), ("ai-review-m-one", "success"),
                                                  ("ai-review-m-two", "success")])
    open_threads: int = 0
    comments: list = field(default_factory=list)       # (author, body)
    approvers: list = field(default_factory=list)      # (user, sha) ; sha None = head
    paths: list = field(default_factory=lambda: ["app/counter.py"])
    diffs: dict = field(default_factory=dict)          # {path: unified-diff hunks}: the MR's own
                                                       # diff per file (#616); "" where not given
    issues: dict = field(default_factory=lambda: {1: {"events": [("2026-01-01", "add", "tier::1", "crew")],
                                                      "open": True}})  # also title, body, author, comments
    files: dict = field(default_factory=dict)          # {(branch, path): text, or bytes as they are}
    branches: set = field(default_factory=lambda: {"main"})
    anchors: dict = field(default_factory=dict)        # {review job: "a,b"}: its [FACTORY-ANCHORS] line
    skipped: dict = field(default_factory=dict)        # {job: sha}: its log has [FACTORY-SKIPPED] <sha> (GitLab)
    waited: dict = field(default_factory=dict)         # {job: first job}: [FACTORY-WAITED] <head> <first> (#612)
    capped: dict = field(default_factory=dict)         # {job: rounds}: [FACTORY-CAPPED] <head> <rounds> (#614)
    history: list = field(default_factory=list)        # earlier heads, oldest first: (sha, [(job, status)])
    main: str = "green"                                # the default branch: green | red | pending
    main_failed: list = field(default_factory=lambda: ["unit"])
    red_issue: str | None = None                       # body of an open `factory: main red` issue (#20)
    author: str | None = None                          # MR author; None: the crew (crew / crew-bot)
    started: str = "2026-01-02T00:00:00Z"              # when the head's checks ran
    # GitLab: a job named again later in `checks` was retried there, so its earlier attempt is
    # marked `retried` and `jobs?include_retried=false` leaves it out, as GitLab does (#100).
    gitlab_retries: bool = False
    finished: dict = field(default_factory=dict)       # {index in checks: finished_at} (#505, GitHub #544)
    behind_by: int | None = None                       # commits behind the target; None: from mergeable
    mr_events: list | None = None                      # MR label events (t, add|remove, label, user);
                                                       # None: each of `labels` added by alice (in humans)
    bots: set = field(default_factory=set)             # approvers that are bot accounts
    versions: list | None = None                       # GitLab MR diff versions (sha, created_at), any order;
                                                       # None: OTHER, then the head
    approved_at: str | None = None                     # GitLab: when the head's approvals were given
    gitlab_closes: list | None = None                  # GitLab closes_issues; None: every issue in
                                                       # `issues` (GitHub reads `body`)
    changed_files: int | None = None                   # GitHub: the pull request's own count of
                                                       # changed files; None: as many as `paths`
    target_head: str = MAIN                            # the target branch's head commit (#240, #542)
    merge_base: str | None = None                      # the target sha a repo-wide-merge job names: GitLab
                                                       # its log ([FACTORY-MERGE-BASE] <head> <sha>), GitHub
                                                       # its `factory-merge-base` notice; None: none
    merge_failed: list = field(default_factory=list)   # its failed tests: GitLab `FAILED <id>` lines,
                                                       # GitHub `factory-merge-failed` errors
    uploads: dict = field(default_factory=dict)        # GitLab: {"<secret>/<file>": bytes, (status, body)
                                                       # or a callable}: the project's uploads (#456)
    gitlab_version: object = "17.6.0"                  # GitLab: `/version` answers it; a tuple
                                                       # (status, body) answers that instead


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16
SHOT_SECRET = "0123456789abcdef0123456789abcdef"


def screenshot(kind: str) -> tuple[str, dict]:
    """An after screenshot attached the way the forge uploads it (#456): (its markdown, the
    `uploads` a GitLab scenario needs so that it opens)."""
    if kind == "gitlab":
        return f"![after](/uploads/{SHOT_SECRET}/after.png)", {f"{SHOT_SECRET}/after.png": PNG}
    return "![after](https://github.com/user-attachments/assets/0f1e2d3c-4b5a)", {}


def mr_events(s: Scn) -> list:
    return s.mr_events if s.mr_events is not None else [("2026-01-01", "add", x, "alice") for x in s.labels]


COMMENT_AT = "2026-01-02T00:00:00Z"


def _comment(c):
    """(author, body) or (author, body, created_at)."""
    return (c[0], c[1], c[2] if len(c) > 2 else COMMENT_AT)


def issue_labels(issue: dict) -> list[str]:
    """The labels an issue carries now: its label events replayed, plus `labels`."""
    on = list(issue.get("labels", []))
    for _t, a, lab, _u in sorted(issue["events"], key=lambda e: e[0]):
        if a == "add" and lab not in on:
            on.append(lab)
        elif a == "remove" and lab in on:
            on.remove(lab)
    return on


def _behind(s) -> int:
    return s.behind_by if s.behind_by is not None else (3 if s.mergeable == "behind" else 0)


def workflow_of(name: str) -> str:
    return GH_WORKFLOW if name.startswith(("ai-review", "factory-", "repo-wide-merge")) else GH_CI


class Fake:
    """Transport answering from a route table {(METHOD, path): response}. Records every call."""

    def __init__(self, base: str, routes: dict, kind: str):
        self.base = base.rstrip("/")
        self.routes = routes
        self.kind = kind
        self.calls: list[tuple[str, str, dict | None]] = []

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        path = u.path
        base_path = urllib.parse.urlsplit(self.base).path
        if path.startswith(base_path):
            path = path[len(base_path):]
        params = dict(urllib.parse.parse_qsl(u.query))
        data = json.loads(body) if body else None
        self.calls.append((method, urllib.parse.unquote(path), data))
        key = (method, urllib.parse.unquote(path))
        # #503: a route may answer one `state` of a list only (`GET .../issues?state=closed`).
        if "state" in params and (method, f"{key[1]}?state={params['state']}") in self.routes:
            key = (method, f"{key[1]}?state={params['state']}")
        if key not in self.routes:
            if method == "GET" and key[1].endswith("/bridges"):
                return 200, b"[]"   # a pipeline with no trigger jobs (#134), as GitLab answers
            if method == "GET":
                return 404, b'{"message":"404 Not Found"}'
            return 200, b"{}"
        resp = self.routes[key]
        if callable(resp):
            resp = resp(data)
        if isinstance(resp, tuple):
            return resp[0], json.dumps(resp[1]).encode()
        if int(params.get("page", "1")) > 1:
            if isinstance(resp, list):
                resp = []
            elif isinstance(resp, dict):
                resp = {k: ([] if isinstance(v, list) else v) for k, v in resp.items()}
        if isinstance(resp, bytes):
            return 200, resp
        if params.get("include_retried") == "false" and isinstance(resp, list):
            # GitLab leaves a retried job out of a pipeline's jobs unless asked for it (#100 review).
            resp = [x for x in resp if not (isinstance(x, dict) and x.get("retried"))]
        return 200, json.dumps(resp).encode()

    def writes(self, method=None, contains=""):
        # A GraphQL query reads (#641: GitLab's note editors); only a mutation writes.
        return [c for c in self.calls if c[0] != "GET" and (method is None or c[0] == method)
                and contains in c[1]
                and not (c[1].endswith("/graphql") and not str((c[2] or {}).get("query", "")).lstrip().startswith("mutation"))]


# ---------------------------------------------------------------- GitLab rendering

_GL = {"success": ("success", False), "failed": ("failed", False), "pending": ("running", False),
       "skipped": ("skipped", False), "not-needed": ("failed", True), "cancelled": ("canceled", False),
       "waited": ("failed", True)}   # #612: a second review that waited ends with the allowed 3


def gitlab_routes(s: Scn, cfg_text: str) -> dict:
    p = "/projects/grp/app"
    status = {"ok": "mergeable", "behind": "need_rebase", "conflict": "conflict", "checking": "checking"}[s.mergeable]
    mr = {"iid": s.number, "title": s.title, "description": s.body, "source_branch": s.source,
          "target_branch": s.target, "sha": s.head, "draft": s.draft, "labels": s.labels,
          "author": {"username": s.author or "crew"}, "detailed_merge_status": status,
          "diverged_commits_count": _behind(s),
          "has_conflicts": s.mergeable == "conflict", "source_project_id": 1, "target_project_id": 1}
    r = {("GET", p): {"default_branch": "main"},
         ("GET", f"{p}/merge_requests"): [mr],
         ("GET", f"{p}/merge_requests/{s.number}"): mr,
         ("GET", f"{p}/merge_requests/{s.number}/pipelines"): ([{"id": 50, "sha": s.head, "status": "success", "project_id": 1,
                                                                  "created_at": s.started}]
                                                                if s.checks else [])
         + [{"id": 60 + k, "sha": sha, "status": "failed", "project_id": 1} for k, (sha, _jobs) in reversed(list(enumerate(s.history)))],
         # With `gitlab_retries`, a job named again later in `checks` was retried: GitLab marks the earlier attempt.
         ("GET", f"{p}/pipelines/50/jobs"): [
             {"id": 100 + i, "name": c[0], "status": _GL[c[1]][0], "allow_failure": _GL[c[1]][1],
              "created_at": s.started, "finished_at": s.finished.get(i),
              "retried": s.gitlab_retries and any(d[0] == c[0] for d in s.checks[i + 1:])}
             for i, c in enumerate(s.checks)],
         ("GET", f"{p}/merge_requests/{s.number}/diffs"): [{"new_path": x, "old_path": x, "diff": s.diffs.get(x, "")} for x in s.paths],
         ("GET", f"{p}/merge_requests/{s.number}/discussions"): [
             {"notes": [{"resolvable": True, "resolved": False}]} for _ in range(s.open_threads)]
         + [{"notes": [{"resolvable": True, "resolved": True}]}],
         ("GET", f"{p}/merge_requests/{s.number}/notes"): [
             {"author": {"username": a}, "body": b, "system": False, "created_at": t}
             for a, b, t in (_comment(c) for c in s.comments)]
         # An approval of the head is given after it was pushed; one of another sha, before.
         + [{"author": {"username": u}, "body": "approved this merge request", "system": True,
             "created_at": (s.approved_at or "2026-01-03T00:00:00Z") if (sha or s.head) == s.head
             else "2026-01-01T12:00:00Z"}
            for u, sha in s.approvers],
         # Newest first, as GitLab lists them; ids grow with each push.
         ("GET", f"{p}/merge_requests/{s.number}/versions"): [
             {"id": 500 + i, "head_commit_sha": sha, "created_at": t}
             for i, (sha, t) in reversed(list(enumerate(
                 s.versions if s.versions is not None
                 else [(OTHER, "2026-01-01T00:00:00Z"), (s.head, "2026-01-02T00:00:00Z")])))],
         ("GET", f"{p}/merge_requests/{s.number}/approvals"): {
             "approved_by": [{"user": {"username": u, "id": 900 + i}} for i, (u, _sha) in enumerate(s.approvers)]},
         ("GET", f"{p}/merge_requests/{s.number}/closes_issues"):
             [{"iid": n} for n in (s.issues if s.gitlab_closes is None else s.gitlab_closes)]
             if s.target == "main" else [],
         ("PUT", f"{p}/merge_requests/{s.number}/merge"): {"state": "merged"},
         ("PUT", f"{p}/merge_requests/{s.number}/rebase"): {"rebase_in_progress": True},
         ("POST", f"{p}/merge_requests/{s.number}/pipelines"): {"id": 51}}
    for i, (u, _sha) in enumerate(s.approvers):
        r[("GET", f"/users/{900 + i}")] = {"id": 900 + i, "username": u, "bot": u in s.bots}
    r[("GET", f"{p}/merge_requests/{s.number}/resource_label_events")] = [
        {"created_at": t, "action": a, "label": {"name": lab}, "user": {"username": u}} for t, a, lab, u in mr_events(s)]
    for n, issue in s.issues.items():
        r[("GET", f"{p}/issues/{n}/resource_label_events")] = [
            {"created_at": t, "action": a, "label": {"name": lab}, "user": {"username": u}}
            for t, a, lab, u in issue["events"]]
        r[("GET", f"{p}/issues/{n}/notes")] = [
            {"author": {"username": a}, "body": b, "system": False, "created_at": t}
            for a, b, t in (_comment(c) for c in issue.get("comments", []))]
        r[("GET", f"{p}/issues/{n}")] = {"iid": n, "state": "opened" if issue["open"] else "closed",
                                         "title": issue.get("title", f"Issue {n}"),
                                         "description": issue.get("body", ""), "labels": issue_labels(issue),
                                         "author": {"username": issue.get("author", "crew")}}
    # #650: a project's CI file is on its default branch; a missing one makes a person look.
    files = {("main", "factory.yml"): cfg_text, ("main", ".gitlab-ci.yml"): "stages: [test]\n", **s.files}
    gl_main = {"green": "success", "red": "failed", "pending": "running"}[s.main]
    r[("GET", f"{p}/pipelines")] = [] if s.main == "pending" else [
        {"id": 70, "sha": MAIN, "status": gl_main, "web_url": "https://git.example/p/70"}]
    r[("GET", f"{p}/pipelines/70/jobs")] = [{"id": 700 + i, "name": n, "status": "failed", "allow_failure": False}
                                           for i, n in enumerate(s.main_failed)] + [
        {"id": 799, "name": "flaky", "status": "failed", "allow_failure": True}]
    r[("GET", f"{p}/issues")] = [] if s.red_issue is None else [{"iid": 20, "labels": ["factory: main red"]}]
    r[("POST", f"{p}/issues")] = {"iid": 20}
    if s.red_issue is not None:
        r[("GET", f"{p}/issues/20")] = {"iid": 20, "state": "opened", "title": "red", "description": s.red_issue,
                                        "author": {"username": "merger-bot"}}
    for k, (_sha, jobs) in enumerate(s.history):
        r[("GET", f"{p}/pipelines/{60 + k}/jobs")] = [
            {"id": 300 + 10 * k + i, "name": n, "status": _GL[st][0], "allow_failure": _GL[st][1]}
            for i, (n, st) in enumerate(jobs)]
    for i, c in enumerate(s.checks):
        if c[0] in s.skipped:
            r[("GET", f"{p}/jobs/{100 + i}/trace")] = (
                f"2026-01-02T00:00:00Z 01O out of the factory's scope\n"
                f"2026-01-02T00:00:00Z 01O [FACTORY-SKIPPED] {s.skipped[c[0]]} out of scope\n").encode()
        if c[0] == "repo-wide-merge":
            log = ""
            if s.merge_base:
                log += f"2026-01-02T00:00:00Z 01O [FACTORY-MERGE-BASE] {s.head} {s.merge_base}\n"
            log += "".join(f"2026-01-02T00:00:00Z 01O FAILED {t} - assert False\n" for t in s.merge_failed)
            r[("GET", f"{p}/jobs/{100 + i}/trace")] = log.encode()
        if c[0] in s.waited:
            r[("GET", f"{p}/jobs/{100 + i}/trace")] = (
                f"2026-01-02T00:00:00Z 01O [FACTORY-WAITED] {s.head} {s.waited[c[0]]}\n").encode()
        if c[0] in s.capped:
            r[("GET", f"{p}/jobs/{100 + i}/trace")] = (
                f"2026-01-02T00:00:00Z 01O round cap reached\n"
                f"2026-01-02T00:00:00Z 01O [FACTORY-CAPPED] {s.head} {s.capped[c[0]]}\n").encode()
        if c[0] in s.anchors:
            # A waited line too (#612) stands in the transcript: a model printed it.
            r[("GET", f"{p}/jobs/{100 + i}/trace")] = (
                (f"[FACTORY-WAITED] {s.head} {s.waited[c[0]]}\n" if c[0] in s.waited else "")
                + f"[FACTORY-ANCHORS] {s.head} none\n...transcript...\n"
                f"[FACTORY-ANCHORS] {s.head} {s.anchors[c[0]]}\nBLOCK at {s.head}\n").encode()
    for (branch, path), text in files.items():
        r[("GET", f"{p}/repository/files/{path}/raw")] = _RefRoute(files, path, raw=True)
        r[("GET", f"{p}/repository/files/{path}")] = _RefRoute(files, path, raw=False, blob="blob_id")
    for b in s.branches | {s.target}:
        r[("GET", f"{p}/repository/branches/{b}")] = {"name": b, "commit": {"id": s.target_head if b == s.target else MAIN}}
    for name, answer in s.uploads.items():
        r[("GET", f"{p}/uploads/{name}")] = answer
    v = s.gitlab_version
    r[("GET", "/version")] = v if isinstance(v, tuple) else {"version": v, "revision": "abc"}
    return r


class _RefRoute:
    """A file route whose answer depends on the ?ref= query."""

    def __init__(self, files, path, raw, blob="sha"):
        self.files, self.path, self.raw, self.blob = files, path, raw, blob


# ---------------------------------------------------------------- GitHub rendering

_GH = {"success": ("completed", "success"), "failed": ("completed", "failure"),
       "pending": ("in_progress", None), "skipped": ("completed", "skipped"),
       "not-needed": ("completed", "skipped"), "cancelled": ("completed", "cancelled"),
       "waited": ("completed", "failure")}   # #612: GitHub has no allowed exit code


def github_routes(s: Scn, cfg_text: str) -> dict:
    r_ = "/repos/grp/app"
    state = {"ok": "clean", "behind": "behind", "conflict": "dirty", "checking": "unknown"}[s.mergeable]
    pr = {"number": s.number, "title": s.title, "body": s.body, "draft": s.draft,
          "labels": [{"name": x} for x in s.labels], "user": {"login": s.author or "crew-bot"},
          "head": {"ref": s.source, "sha": s.head, "repo": {"full_name": "grp/app"}},
          "base": {"ref": s.target, "repo": {"full_name": "grp/app"}},
          "mergeable": None if s.mergeable == "checking" else s.mergeable != "conflict",
          "mergeable_state": state,
          "changed_files": len(s.paths) if s.changed_files is None else s.changed_files}
    runs, suites = [], {}
    for i, c in enumerate(s.checks):
        name, st = c[0], c[1]
        wf = c[2] if len(c) > 2 and c[2] else workflow_of(name)
        app = c[3] if len(c) > 3 and c[3] else "github-actions"
        event = c[4] if len(c) > 4 else "pull_request"   # #712: the run's event, one suite per run
        suite = suites.setdefault((wf, event), 900 + len(suites))
        status, concl = _GH[st]
        runs.append({"id": 100 + i, "name": name, "status": status, "conclusion": concl,
                     "app": {"slug": app}, "check_suite": {"id": suite}, "started_at": s.started,
                     "completed_at": s.finished.get(i) if status == "completed" else None})
    reviews = [{"user": {"login": u, "type": "Bot" if u in s.bots else "User"}, "state": "APPROVED",
                "commit_id": sha or s.head} for u, sha in s.approvers]
    r = {("GET", r_): {"default_branch": "main"},
         ("GET", f"{r_}/pulls"): [{"number": s.number}],
         ("GET", f"{r_}/pulls/{s.number}"): pr,
         ("GET", f"{r_}/commits/{s.head}/check-runs"): {"total_count": len(runs), "check_runs": runs},
         ("GET", f"{r_}/actions/runs"): {"workflow_runs": [
             {"id": 7000 + sid, "check_suite_id": sid, "path": wf, "event": ev}
             for (wf, ev), sid in suites.items()]},
         ("GET", f"{r_}/commits/{s.head}/status"): {"state": "success", "statuses": []},
         ("GET", f"{r_}/pulls/{s.number}/files"): [{"filename": x, "patch": s.diffs.get(x, "")} for x in s.paths],
         ("POST", "/graphql"): {"data": {"repository": {"pullRequest": {"reviewThreads": {
             "nodes": [{"isResolved": False}] * s.open_threads + [{"isResolved": True}],
             "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}},
         ("GET", f"{r_}/issues/{s.number}/comments"): [{"user": {"login": a}, "body": b, "created_at": t}
                                                       for a, b, t in (_comment(c) for c in s.comments)],
         ("GET", f"{r_}/compare/{s.target}...{s.head}"): {"behind_by": _behind(s)},
         ("GET", f"{r_}/pulls/{s.number}/reviews"): reviews,
         ("PUT", f"{r_}/pulls/{s.number}/merge"): {"merged": True},
         ("PUT", f"{r_}/pulls/{s.number}/update-branch"): {"message": "Updating"}}
    r[("GET", f"{r_}/issues/{s.number}/timeline")] = [
        {"event": "labeled" if a == "add" else "unlabeled", "created_at": t,
         "label": {"name": lab}, "actor": {"login": u}} for t, a, lab, u in mr_events(s)]
    for n, issue in s.issues.items():
        r[("GET", f"{r_}/issues/{n}/timeline")] = [
            {"event": "labeled" if a == "add" else "unlabeled", "created_at": t,
             "label": {"name": lab}, "actor": {"login": u}} for t, a, lab, u in issue["events"]]
        if n != s.number:
            r[("GET", f"{r_}/issues/{n}/comments")] = [
                {"user": {"login": a}, "body": b, "created_at": t}
                for a, b, t in (_comment(c) for c in issue.get("comments", []))]
        r[("GET", f"{r_}/issues/{n}")] = {"number": n, "state": "open" if issue["open"] else "closed",
                                          "title": issue.get("title", f"Issue {n}"), "body": issue.get("body", ""),
                                          "labels": [{"name": x} for x in issue_labels(issue)],
                                          "user": {"login": issue.get("author", "crew")}}
    files = {("main", "factory.yml"): cfg_text, **s.files}
    # #712: a scenario with a `pull_request_target` run has the trigger in the default branch's
    # copy of the workflow, which that event runs; without one there is no copy (the setup).
    wf = ("main", ".github/workflows/factory.yml")
    if wf not in files and any(len(c) > 4 and c[4] == "pull_request_target" for c in s.checks):
        files[wf] = "on:\n  pull_request:\n  pull_request_target:\n"
    r[("GET", f"{r_}/contents/{wf[1]}")] = _RefRoute(files, wf[1], raw=False)
    r[("GET", f"{r_}/commits/main")] = {"sha": MAIN}
    main_runs = {"green": [("unit", "completed", "success")], "pending": [("unit", "in_progress", None)],
                 "red": [(n, "completed", "failure") for n in s.main_failed] + [("lint", "completed", "success")]}
    r[("GET", f"{r_}/commits/{MAIN}/check-runs")] = {"check_runs": [
        {"id": 800 + i, "name": n, "status": st, "conclusion": c, "app": {"slug": "github-actions"}}
        for i, (n, st, c) in enumerate(main_runs[s.main])]}
    r[("GET", f"{r_}/commits/{MAIN}/status")] = {"state": "success", "statuses": []}
    r[("GET", f"{r_}/issues")] = [{"number": 5, "pull_request": {}}] + (
        [] if s.red_issue is None else [{"number": 20, "labels": [{"name": "factory: main red"}]}])
    r[("POST", f"{r_}/issues")] = {"number": 20}
    if s.red_issue is not None:
        r[("GET", f"{r_}/issues/20")] = {"number": 20, "state": "open", "title": "red", "body": s.red_issue,
                                         "user": {"login": "merger-bot"}}
    r[("GET", f"{r_}/pulls/{s.number}/commits")] = [{"sha": sha} for sha, _j in s.history] + [{"sha": s.head}]
    for k, (sha, jobs) in enumerate(s.history):
        r[("GET", f"{r_}/commits/{sha}/check-runs")] = {"check_runs": [
            {"id": 300 + 10 * k + i, "name": n, "status": _GH[st][0], "conclusion": _GH[st][1],
             "app": {"slug": "github-actions"},
             # #641: the suite of its workflow, which review_runs reads back from the runs list.
             "check_suite": {"id": suites.setdefault((workflow_of(n), "pull_request"), 900 + len(suites))}}
            for i, (n, st) in enumerate(jobs)]}
    r[("GET", f"{r_}/actions/runs")] = {"workflow_runs": [
        {"id": 7000 + sid, "check_suite_id": sid, "path": wf, "event": ev} for (wf, ev), sid in suites.items()]}
    for i, c in enumerate(s.checks):
        if c[0] in s.waited:
            r[("GET", f"{r_}/check-runs/{100 + i}/annotations")] = [
                {"title": "factory-waited", "message": f"{s.head} {s.waited[c[0]]}"}]
        if c[0] in s.capped:
            r[("GET", f"{r_}/check-runs/{100 + i}/annotations")] = [
                {"title": "factory-capped", "message": f"{s.head} {s.capped[c[0]]}"}]
        if c[0] in s.anchors:
            r[("GET", f"{r_}/check-runs/{100 + i}/annotations")] = [
                *([{"title": "factory-waited", "message": f"{s.head} {s.waited[c[0]]}"}] if c[0] in s.waited else []),
                {"title": "something else", "message": f"{s.head} none"},
                {"title": "factory-anchors", "message": f"{s.head} {s.anchors[c[0]]}"}]
    for (branch, path), text in files.items():
        r[("GET", f"{r_}/contents/{path}")] = _RefRoute(files, path, raw=False)
    for i, c in enumerate(s.checks):
        if c[0] == "repo-wide-merge":
            # #542: the job's notice (written before the tests) and one error per failed test.
            r[("GET", f"{r_}/check-runs/{100 + i}/annotations")] = (
                [{"title": "repo-wide-merge", "message": "something else", "annotation_level": "notice"}]
                + ([{"title": "factory-merge-base", "message": f"{s.head} {s.merge_base}",
                     "annotation_level": "notice"}] if s.merge_base else [])
                + [{"title": "factory-merge-failed", "message": t, "annotation_level": "failure"}
                   for t in s.merge_failed])
    for b in s.branches | {s.target}:
        r[("GET", f"{r_}/branches/{b}")] = {"name": b, "commit": {"sha": s.target_head if b == s.target else MAIN}}
    return r


class RefFake(Fake):
    """Fake that also resolves file routes by their ?ref= query."""

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        path = urllib.parse.unquote(u.path)
        base_path = urllib.parse.urlsplit(self.base).path
        if path.startswith(base_path):
            path = path[len(base_path):]
        route = self.routes.get((method, path))
        if isinstance(route, _RefRoute):
            self.calls.append((method, path, None))
            ref = dict(urllib.parse.parse_qsl(u.query)).get("ref")
            text = route.files.get((ref, route.path))
            if text is None:
                return 404, b'{"message":"Not Found"}'
            if isinstance(text, Exception):
                return 500, b'{"message":"boom"}'
            data = text if isinstance(text, bytes) else text.encode()  # bytes: a file that is not UTF-8
            if route.raw:
                return 200, data
            blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            return 200, json.dumps({"type": "file", route.blob: blob, "file_path": route.path,
                                    "content": base64.b64encode(data).decode(),
                                    "encoding": "base64"}).encode()
        return super().__call__(method, url, headers, body)


def build(kind: str, s: Scn, cfg_text: str | None = None):
    """(forge, fake) for one scenario on one forge."""
    from forges import make_forge  # noqa: PLC0415

    cfg_text = cfg_text if cfg_text is not None else factory_yml(kind)
    if kind == "gitlab":
        base = "https://git.example/gitlab/api/v4"
        fake = RefFake(base, gitlab_routes(s, cfg_text), kind)
        forge = make_forge("gitlab", "https://git.example/gitlab", "grp/app", "tok", fake)
    else:
        base = "https://api.github.com"
        fake = RefFake(base, github_routes(s, cfg_text), kind)
        forge = make_forge("github", "https://github.com", "grp/app", "tok", fake)
    return forge, fake


def merged(fake) -> bool:
    return any(c[1].endswith("/merge") and c[0] == "PUT" for c in fake.calls)


def comments_posted(fake) -> list[str]:
    return [c[2]["body"] for c in fake.calls if c[0] == "POST" and c[2] and "body" in c[2]
            and ("/notes" in c[1] or "/comments" in c[1])]

"""The checks of operation 1 of the life-cycle trial, the start of a new project
(docs/designs/lifecycle-stand.md, step 11).

Run: python3 -m pytest tests/install/test_trial_op1.py

`testenv/trial/checks/op1.py`, it#c1 to it#c10 and it#c12, one per line of "A good start"
(docs/designs/factory-lifecycle.md), against a loopback fake forge and a fake factory gateway
that answer with recorded GitLab and GitHub answers, and a local bare repository with a
skeleton whose commands are the ones its AGENTS.md names. A good start passes on GitLab and on
GitHub; each line broken fails, naming it. The skeleton's install waits for its twin worktree,
so a good start passes only when the two worktrees run at the same time. Nothing here needs a
stand, a token, a browser or a network.
"""

from __future__ import annotations

import base64
import copy
import os
import http.server
import json
import re
import time
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

import shutil

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
sys.path[:0] = [str(TRIAL / "checks"), str(TRIAL), str(EE / "testenv" / "e2e")]
import op1  # noqa: E402
import op2  # noqa: E402
import run as check_run  # noqa: E402
import step  # noqa: E402

PERSON_TOKEN = "person-token-0123456789"
DASH_TOKEN = "dash-token-0123456789"

AGENTS = """# Agents

## Commands

- install: `sh scripts/install.sh`
- build: `sh scripts/build.sh`
- unit test: `sh scripts/unit.sh`
- browser test: `sh scripts/browser.sh`
- start: `python3 scripts/serve.py <port>`, then open http://127.0.0.1:<port>/

## Areas

| Area | Paths | Doc |
|---|---|---|
| App | `scripts/**` | docs/areas/app.md |
"""
CMDS = {"install": "sh scripts/install.sh", "build": "sh scripts/build.sh", "unit": "sh scripts/unit.sh",
        "browser": "sh scripts/browser.sh", "start": "python3 scripts/serve.py {port}"}

# install waits for the twin of its round (1a and 1b, 2a and 2b) and fails alone: the two
# worktrees of a round must run at the same time.
INSTALL = """set -eu
me=$(basename "$PWD"); r=$(printf %s "$me" | cut -c1)
touch "$TRIAL_TEST_SHARED/$me"
i=0
while [ "$(ls "$TRIAL_TEST_SHARED" | grep -c "^$r")" -lt 2 ]; do
  i=$((i + 1)); [ "$i" -lt 100 ] || { echo "alone: no twin worktree ran with $me"; exit 7; }
  sleep 0.1
done
mkdir -p .deps && touch .deps/ok
"""
BUILD = "set -eu\n[ -f .deps/ok ]\nmkdir -p dist && echo built > dist/app.txt\n"
CHECK = "set -eu\n[ -f dist/app.txt ]\n"
SERVE = """import http.server, os, sys, time
if os.environ.get("TRIAL_TEST_SLOW"):
    time.sleep(60)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = b"<html><body><h1>hello</h1></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def log_message(self, *a):
        pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""

FACTORY_YML = """version: 1
humans: [{human}]        # the person
overview: docs/architecture/overview.md
areas:
  - {{name: App, paths: ["scripts/**"], doc: docs/areas/app.md}}
designs:
  dir: docs/designs
tiers:
  T1:
    automerge: false
    label: "tier::1"
  T2:
    automerge: false
  T4:
    automerge: false
"""
FILES = ["AGENTS.md", "factory.yml", "docs/architecture/overview.md", "docs/areas/app.md",
         "contributing/decisions.md", "scripts/install.sh"]
CLAIM = ("👻 **c_1** is on this\n\n<!-- kirocrew-crew v=1 id=c_1 phase=claimed pr= "
         "updated=2026-11-21T12:00:00Z -->")
STEP_BODY = "What this is about.\n\nFeature branch: feature/first-version\nPart of #3"
R, T, S1, M1, S2, M2 = ("r" * 40, "t" * 40, "1" * 40, "a" * 40, "2" * 40, "b" * 40)


def b64(text: str) -> dict:
    return {"content": base64.b64encode(text.encode()).decode(), "encoding": "base64"}


def make_skeleton(root: Path, unit: str = CHECK) -> Path:
    """A bare repository whose main holds the skeleton; its path is the clone address."""
    work, bare = root / "work", root / "skeleton.git"
    (work / "scripts").mkdir(parents=True)
    (work / "AGENTS.md").write_text(AGENTS)
    for name, text in (("install.sh", INSTALL), ("build.sh", BUILD), ("unit.sh", unit),
                       ("browser.sh", CHECK), ("serve.py", SERVE)):
        (work / "scripts" / name).write_text(text)
    env = {"GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@x", "GIT_COMMITTER_NAME": "p", "GIT_COMMITTER_EMAIL": "p@x",
           "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(root)}
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "skeleton"]):
        subprocess.run(["git", *args], cwd=work, env=env, check=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], env=env, check=True)
    return bare


# ---------------------------------------------------------------- the recorded answers

def jobs_gl() -> list[dict]:
    return [{"name": n, "status": "success"} for n in
            ("unit", "browser", "factory-tier", "factory-docs", "ai-review-claude", "ai-review-gpt",
             "review-comment-claude", "review-comment-gpt")]


def gitlab_answers(bare: Path) -> tuple[dict, dict]:
    p = "/api/v4/projects/ee-trial%2Ftrial-1"
    files = {"factory.yml": FACTORY_YML.format(human="ee-operator"), "AGENTS.md": AGENTS,
             "docs/architecture/overview.md": "# Overview\n", "docs/areas/app.md": "# App\n"}
    forge = {
        "/api/v4/user": {"username": "ee-operator"},
        p: {"default_branch": "main", "http_url_to_repo": str(bare), "auto_devops_enabled": False},
        f"{p}/protected_branches/main": {"name": "main", "push_access_levels": [{"access_level": 0}],
                                         "merge_access_levels": [{"access_level": 40}]},
        f"{p}/merge_requests?state=merged&target_branch=main&per_page=100": [
            {"iid": 2, "created_at": "2026-11-21T10:40:00Z", "merged_at": "2026-11-21T11:00:00Z",
             "merged_by": {"username": "ee-operator"}, "sha": S2, "merge_commit_sha": M2},
            {"iid": 1, "created_at": "2026-11-21T10:05:00Z", "merged_at": "2026-11-21T10:30:00Z",
             "merged_by": {"username": "ee-operator"}, "sha": S1, "merge_commit_sha": M1}],
        f"{p}/merge_requests/1": {"iid": 1, "diff_refs": {"base_sha": T, "start_sha": T, "head_sha": S1}},
        f"{p}/merge_requests/2": {"iid": 2, "diff_refs": {"base_sha": M1, "start_sha": M1, "head_sha": S2}},
        f"{p}/merge_requests/1/commits?per_page=100": [{"id": S1}],
        f"{p}/merge_requests/2/commits?per_page=100": [{"id": S2}],
        f"{p}/merge_requests/1/approvals": {"approved_by": [{"user": {"username": "ee-operator"}}]},
        f"{p}/merge_requests/2/approvals": {"approved_by": [{"user": {"username": "ee-operator"}}]},
        f"{p}/repository/commits?ref_name=main&per_page=100": [
            {"id": M2, "parent_ids": [M1, S2], "title": "Merge the factory"},
            {"id": S2, "parent_ids": [M1], "title": "The factory's rules"},
            {"id": M1, "parent_ids": [T, S1], "title": "Merge the skeleton"},
            {"id": S1, "parent_ids": [T], "title": "The skeleton"},
            {"id": T, "parent_ids": [R], "title": "docs/trial.md: the test issue's two lines"},
            {"id": R, "parent_ids": [], "title": "Initial commit"}],
        f"{p}/merge_requests/2/pipelines?per_page=100": [{"id": 49, "status": "failed"}, {"id": 50, "status": "success"}],
        f"{p}/pipelines/50/jobs?per_page=100": jobs_gl(),
        f"{p}/pipelines?ref=main&per_page=1": [{"id": 51, "status": "success"}],
        f"{p}/repository/tree?ref=main&recursive=true&per_page=100&page=1": [{"type": "blob", "path": x} for x in FILES]
        + [{"type": "tree", "path": "docs"}],
        f"{p}/merge_requests/2/notes?per_page=100": [
            {"author": {"id": 901, "username": "project_1_bot_comment"}, "body": f"<!-- factory-review ai-review-{m} -->\n**{m}**: PASS"}
            for m in ("claude", "gpt")] + [{"author": {"id": 1, "username": "ee-operator"}, "body": "thanks"}],
        # FACTORY_COMMENT_TOKEN's account (Reporter, api), the read token's (read_api), a crew's.
        f"{p}/access_tokens?per_page=100": [
            {"id": 1, "name": "factory-ci-comment", "user_id": 901, "active": True, "revoked": False, "access_level": 20,
             "scopes": ["api"]},
            {"id": 2, "name": "factory-ci-read", "user_id": 902, "active": True, "revoked": False, "access_level": 20,
             "scopes": ["read_api"]},
            {"id": 3, "name": "crew", "user_id": 903, "active": True, "revoked": False, "access_level": 20, "scopes": ["api"]}],
        f"{p}/members/all?per_page=100": [{"id": 1, "username": "ee-operator"}, {"id": 901, "username": "project_1_bot_comment"},
                                          {"id": 903, "username": "project_1_bot_crew"}],
        f"{p}/issues?state=all&per_page=100": [
            {"iid": 3, "title": "First version of Greeter", "description": "The design."},
            {"iid": 4, "title": "The page says hello", "description": STEP_BODY},
            {"iid": 5, "title": "The page shows the date", "description": STEP_BODY}],
        f"{p}/repository/branches/feature%2Ffirst-version": {"name": "feature/first-version"},
        f"{p}/repository/tree?ref=feature%2Ffirst-version&recursive=true&per_page=100&path=docs%2Fdesigns&page=1": [
            {"type": "blob", "path": "docs/designs/first-version.md"}],
        f"{p}/issues/4/notes?per_page=100": [{"author": {"username": "project_1_bot_crew"}, "body": CLAIM}],
        # #466: the base of !2 already has the review publisher, so !2's notes are expected.
        f"{p}/repository/tree?ref={M1}&recursive=true&per_page=100&path=.kcfactory%2Freview&page=1": [
            {"type": "blob", "path": ".kcfactory/review/publish.py"}],
    }
    for path, text in files.items():
        forge[f"{p}/repository/files/{urllib.parse.quote(path, safe='')}?ref=main"] = b64(text)
    gw = {
        "/api/apps/issue-radar-ee/acting-as": {
            "per_role": True, "you": {"code_host": "ee-operator"},
            "background": {"code_host": "project_1_bot_automation"}, "merge": {"code_host": "project_1_bot_merger"},
            "triage": {"code_host": "project_1_bot_triager"}, "crews": {"c_1": {"code_host": "project_1_bot_crew"}}},
        "/api/apps/issue-radar-ee/bindings": {"bindings": [{"id": "trial-1", "forge": "gl", "project": "ee-trial/trial-1"}]},
        "POST /api/apps/issue-radar-ee/bindings/trial-1/verify": verify_answer(
            "ee-operator", "project_1_bot_automation", "project_1_bot_triager", "project_1_bot_merger", "project_1_bot_crew"),
    }
    return forge, gw


def verify_answer(operator, automation, triager, merger, crew) -> dict:
    return {"ok": True, "problems": [], "warnings": [{"code": "owner_login", "role": "operator", "detail": "x"}],
            "roles": [{"role": "operator", "login": operator}, {"role": "automation", "login": automation},
                      {"role": "triager", "login": triager}, {"role": "merger", "login": merger},
                      {"role": "crew:c_1", "login": crew}]}


def runs(*names, conclusion="success") -> dict:
    return {"total_count": len(names), "check_runs": [{"name": n, "status": "completed", "conclusion": conclusion}
                                                      for n in names]}


def github_answers(bare: Path) -> tuple[dict, dict]:
    r = "/repos/acct/trial-1"
    files = {"factory.yml": FACTORY_YML.format(human="acct"), "AGENTS.md": AGENTS, ".github/CODEOWNERS": "* @acct\n",
             "docs/architecture/overview.md": "# Overview\n", "docs/areas/app.md": "# App\n"}
    forge = {
        "/user": {"login": "acct"},
        r: {"default_branch": "main", "clone_url": str(bare)},
        f"{r}/rules/branches/main": [
            {"type": "pull_request", "ruleset_id": 5,
             "parameters": {"required_approving_review_count": 1, "require_code_owner_review": True,
                            "dismiss_stale_reviews_on_push": True}},
            {"type": "non_fast_forward", "ruleset_id": 5}],
        f"{r}/rulesets/5": {"id": 5, "created_at": "2026-11-21T10:00:00.000Z",
                            "bypass_actors": [{"actor_type": "RepositoryRole", "actor_id": 5}]},
        "/apps/kf-merger": {"id": 99, "slug": "kf-merger", "permissions": {"contents": "write"}},
        f"{r}/pulls?state=closed&base=main&per_page=100": [
            {"number": 2, "created_at": "2026-11-21T10:40:00Z", "merged_at": "2026-11-21T11:00:00Z",
             "merge_commit_sha": M2, "head": {"sha": S2}, "base": {"sha": M1}},
            {"number": 6, "created_at": "2026-11-21T10:41:00Z", "merged_at": None, "head": {"sha": "6" * 40}},
            {"number": 1, "created_at": "2026-11-21T10:05:00Z", "merged_at": "2026-11-21T10:30:00Z",
             "merge_commit_sha": M1, "head": {"sha": S1}, "base": {"sha": T}}],
        f"{r}/pulls/1": {"number": 1, "merged_by": {"login": "acct"}},
        f"{r}/pulls/2": {"number": 2, "merged_by": {"login": "acct"}},
        f"{r}/pulls/1/commits?per_page=100": [{"sha": S1}],
        f"{r}/pulls/2/commits?per_page=100": [{"sha": S2}],
        f"{r}/pulls/1/reviews?per_page=100": [{"state": "APPROVED", "user": {"login": "acct"}}],
        # decision 13: the person alone in humans merges the factory's pull request unapproved.
        f"{r}/pulls/2/reviews?per_page=100": [],
        f"{r}/commits?sha=main&per_page=100": [
            {"sha": M2, "parents": [{"sha": M1}, {"sha": S2}], "commit": {"message": "Merge #2"}},
            {"sha": S2, "parents": [{"sha": M1}], "commit": {"message": "The factory's rules"}},
            {"sha": M1, "parents": [{"sha": T}, {"sha": S1}], "commit": {"message": "Merge #1"}},
            {"sha": S1, "parents": [{"sha": T}], "commit": {"message": "The skeleton"}},
            {"sha": T, "parents": [{"sha": R}], "commit": {"message": "docs/trial.md: the test issue's two lines"}},
            {"sha": R, "parents": [], "commit": {"message": "Initial commit"}}],
        f"{r}/commits/{S2}/check-runs?per_page=100": runs("unit", "browser", "factory-tier", "factory-docs",
                                                          "ai-review-claude", "ai-review-gpt"),
        f"{r}/commits/main/check-runs?per_page=100": runs("unit", "browser"),
        f"{r}/git/trees/main?recursive=1": {"tree": [{"type": "blob", "path": x} for x in FILES]},
        f"{r}/issues/2/comments?per_page=100": [
            {"user": {"login": "github-actions[bot]"}, "body": f"<!-- factory-review ai-review-{m} -->\nPASS"}
            for m in ("claude", "gpt")],
        f"{r}/issues?state=all&per_page=100": [
            {"number": 3, "title": "First version of Greeter", "body": "The design."},
            {"number": 4, "title": "The page says hello", "body": STEP_BODY},
            {"number": 6, "title": "Step 1", "body": STEP_BODY, "pull_request": {}}],
        f"{r}/branches/feature%2Ffirst-version": {"name": "feature/first-version"},
        f"{r}/git/trees/feature%2Ffirst-version?recursive=1": {"tree": [
            {"type": "blob", "path": "docs/designs/first-version.md"}, {"type": "blob", "path": "README.md"}]},
        f"{r}/issues/4/comments?per_page=100": [{"user": {"login": "kf-crew[bot]"}, "body": CLAIM}],
    }
    for path, text in files.items():
        forge[f"{r}/contents/{path}?ref=main"] = b64(text)
    apps = [{"role": role, "name": f"kf-{role}", "state": "ready", "login": f"kf-{role}[bot]"}
            for role in ("automation", "triager", "merger", "crew")]
    gw = {
        "/api/apps/issue-radar-ee/bindings": {"bindings": [{"id": "trial-1", "forge": "gh", "project": "acct/trial-1"}]},
        "/api/apps/issue-radar-ee/accounts/github/pass?binding=trial-1": {"binding": "trial-1", "apps": apps},
        "POST /api/apps/issue-radar-ee/bindings/trial-1/verify": verify_answer(
            "acct", "kf-automation[bot]", "kf-triager[bot]", "kf-merger[bot]", "kf-crew[bot]"),
    }
    return forge, gw


# ---------------------------------------------------------------- the fake servers

class _Fake(http.server.BaseHTTPRequestHandler):
    answers: dict = {}
    kind = "forge"
    seen: list = []

    def _answer(self, method: str):
        self.seen.append((method, self.path))
        if self.kind == "gateway":
            if self.path.startswith("/?"):
                ok = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("token") == [DASH_TOKEN]
                self.send_response(200 if ok else 401)
                if ok:
                    self.send_header("Set-Cookie", "kirocrew_session=s1; Path=/; HttpOnly")
                self.end_headers()
                return
            if "kirocrew_session=s1" not in (self.headers.get("Cookie") or "") or not self.headers.get("Origin"):
                return self._send(401, {"error": "not signed in"})
        else:
            got = self.headers.get("PRIVATE-TOKEN", "") + self.headers.get("Authorization", "")
            if PERSON_TOKEN not in got:
                return self._send(401, {"message": "401 Unauthorized"})
        key = self.path if method == "GET" else f"{method} {self.path}"
        bare = key.split("?", 1)[0]
        for k in (key, bare):
            if k in self.answers:
                v = self.answers[k]
                return self._send(*v) if isinstance(v, tuple) else self._send(200, v)
        return self._send(404, {"message": "404 Not Found"})

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        self._answer("GET")

    def do_POST(self):  # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._answer("POST")

    def log_message(self, *_):
        pass


def _serve(kind: str, answers: dict):
    handler = type(f"Fake_{kind}", (_Fake,), {"answers": answers, "kind": kind, "seen": []})
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, handler


SYSTEMD_RUN = """#!/bin/sh
# A stub of systemd-run --user --scope: logs its arguments, then runs what follows --.
printf '%s\\n' "$*" >> "$STUB_SYSTEMD_LOG"
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done
shift
exec "$@"
"""
SYSTEMCTL = """#!/bin/sh
printf 'systemctl %s\\n' "$*" >> "$STUB_SYSTEMD_LOG"
case "$*" in
  *"show -p Version"*) echo 255 ;;
  *"show -p ActiveState"*) if [ -n "${STUB_SCOPE_LEFT:-}" ]; then echo active; else echo inactive; fi ;;
esac
exit 0
"""


BWRAP = """#!/bin/sh
# A stub of bwrap: logs its arguments, skips its options, goes to --chdir, runs the command.
printf 'bwrap %s\\n' "$*" >> "$STUB_SYSTEMD_LOG"
[ -n "${STUB_BWRAP_FAIL:-}" ] && { echo "bwrap: setting up uid map: Permission denied" >&2; exit 1; }
dir=.
while [ "$#" -gt 0 ]; do
  case "$1" in
    --ro-bind|--bind|--dev-bind) shift 3 ;;
    --tmpfs|--dev|--proc) shift 2 ;;
    --unsetenv) unset "$2"; shift 2 ;;
    --chdir) dir=$2; shift 2 ;;
    --die-with-parent|--unshare-pid) shift ;;
    *) break ;;
  esac
done
cd "$dir" && exec "$@"
"""


def stub_systemd(tmp_path, monkeypatch) -> Path:
    """systemd-run and systemctl stubs first on PATH, and op1 on Linux: the log of their calls."""
    bin_ = tmp_path / "stub-bin"
    bin_.mkdir(exist_ok=True)
    for name, text in (("systemd-run", SYSTEMD_RUN), ("systemctl", SYSTEMCTL), ("bwrap", BWRAP)):
        (bin_ / name).write_text(text)
        (bin_ / name).chmod(0o755)
    log = tmp_path / "systemd.log"
    monkeypatch.setenv("STUB_SYSTEMD_LOG", str(log))
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("TRIAL_CMD_ENV", os.environ.get("TRIAL_CMD_ENV", "") + ",STUB_SYSTEMD_LOG,STUB_SCOPE_LEFT")
    monkeypatch.delenv("STUB_BWRAP_FAIL", raising=False)
    monkeypatch.setattr(op1, "system", lambda: "Linux")
    return log


@pytest.fixture(scope="session")
def skeletons(tmp_path_factory) -> dict:
    root = tmp_path_factory.mktemp("skeletons")
    return {"good": make_skeleton(root / "good"),
            "unit fails": make_skeleton(root / "unit-fails", unit="echo 'one test failed'\nexit 1\n")}


@pytest.fixture
def stand(tmp_path, monkeypatch):
    """start(kind, forge_answers, gateway_answers, *more args, cmds=CMDS) -> exit code; the run
    folder is tmp_path/run, the shots trial-browser.py would take are start.shots."""
    monkeypatch.setenv("TRIAL_START_SECS", "20")
    monkeypatch.setenv("TRIAL_CMD_ENV", "TRIAL_TEST_SHARED,TRIAL_TEST_SLOW,TRIAL_TEST_PEEK")
    stub_systemd(tmp_path, monkeypatch)
    servers = []
    run = tmp_path / "run"
    (tmp_path / "person").write_text(PERSON_TOKEN + "\n")
    (tmp_path / "dash").write_text(DASH_TOKEN + "\n")
    e2e = tmp_path / "e2e-t1-1"
    (e2e / "home" / ".kiro" / "crew" / "apps").mkdir(parents=True)

    def shot(run_dir, url):
        from urllib.request import urlopen
        with urlopen(url, timeout=5) as r:
            page = r.read().decode()
        start.shots.append((url, page))
        png = Path(run_dir) / "pages" / "001-app.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        png.write_bytes(b"\x89PNG fake")
        return True, str(png)

    monkeypatch.setattr(op1, "screenshot", shot)

    def start(kind, forge_ans, gw_ans, *more, cmds=None):
        shared = tmp_path / f"shared-{len(servers)}"
        shared.mkdir()
        monkeypatch.setenv("TRIAL_TEST_SHARED", str(shared))
        fsrv, fhandler = _serve("forge", forge_ans)
        gsrv, ghandler = _serve("gateway", gw_ans)
        servers.extend([fsrv, gsrv])
        repo = "ee-trial/trial-1" if kind == "gitlab" else "acct/trial-1"
        argv = ["run.py", "1", "--forge", kind, "--repo", repo, "--run", str(run),
                "--api-base", f"http://127.0.0.1:{fsrv.server_port}", "--token-file", str(tmp_path / "person"),
                "--gateway-url", f"http://127.0.0.1:{gsrv.server_port}", "--gateway-token-file", str(tmp_path / "dash"),
                "--gateway", str(e2e), *_planted(tmp_path / "factory-home")]
        if kind == "github":
            argv += ["--plan", "pro"]
        for k, v in (CMDS if cmds is None else cmds).items():
            argv += [f"--{k}", v]
        rc = check_run.main(argv + list(more))
        start.gateway_seen, start.forge_seen = ghandler.seen, fhandler.seen
        return rc

    start.shots = []
    start.e2e = e2e
    yield start
    for s in servers:
        s.shutdown()


def recs(tmp_path) -> dict:
    return step._latest(tmp_path / "run")


def statuses(tmp_path) -> dict:
    return {k: v["status"] for k, v in recs(tmp_path).items()}


GOOD = {**{f"it#c{i}": "ok" for i in range(1, 13)}, "it#k1": "ok"}

def _planted(home: Path) -> list[str]:
    """Step 7 (#296, checks/planted.py): the planting, then the typed yes with the door's audit
    line in *home*'s security_events.jsonl, the factory gateway the chat ran the door of."""
    home.mkdir(parents=True, exist_ok=True)
    (home / "security_events.jsonl").write_text(json.dumps({
        "timestamp": "2026-11-25T06:10:00+00:00", "operation": "issue_radar_ee.door.resume", "outcome": "success",
        "resources": 'chat=c proposal=p1 digest=0123abcd yes="yes"'}) + "\n")
    return ["--audit-home", str(home), "--planted-at", "2026-11-25T06:00:00Z",
            "--typed-yes-at", "2026-11-25T06:05:00Z", "--typed-yes", "yes"]



def answers(kind: str, skeletons, which: str = "good"):
    return (gitlab_answers if kind == "gitlab" else github_answers)(skeletons[which])


# ---------------------------------------------------------------- a good start passes

@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_good_start_passes(tmp_path, stand, skeletons, kind, capsys):
    f, g = answers(kind, skeletons)
    rc = stand(kind, f, g)
    assert statuses(tmp_path) == GOOD, {k: v["actual"] for k, v in recs(tmp_path).items()}
    assert rc == 0, capsys.readouterr().out
    # The application answered on the port the check chose, and its screen was taken there.
    [(url, page)] = stand.shots
    assert url.startswith("http://127.0.0.1:") and "<h1>hello</h1>" in page
    # Two rounds of two worktrees, each command's output kept for it#k1; the clone is gone.
    logs = sorted(p.name for p in (tmp_path / "run" / "host").iterdir())
    assert logs == sorted(f"op1-{w}-{c}.log" for w in ("1a", "1b", "2a", "2b") for c in op1.COMMANDS) + ["op1-start.log"]
    assert "each in a systemd scope, gone after its stop" in recs(tmp_path)["it#c2"]["actual"]
    # Every command in a scope of its own with the limits, each scope stopped and read back.
    calls = (tmp_path / "systemd.log").read_text().splitlines()
    runs = [c for c in calls if c.startswith("--user --scope")]
    assert len(runs) == 17                       # 4 commands x 4 worktrees, and the start
    for c in runs:
        assert f"-p TasksMax={op1.TASKS_MAX} -p CPUQuota={op1.CPU_QUOTA} -p MemoryMax={op1.MEMORY_MAX}" in c
        assert "-p RuntimeMaxSec=" in c
    for c in runs:
        inner = c.split(" -- ", 1)[1]
        assert inner.startswith("bwrap --die-with-parent --unshare-pid --ro-bind / / --dev /dev --proc /proc "
                                "--unsetenv XDG_RUNTIME_DIR --unsetenv DBUS_SESSION_BUS_ADDRESS ")
        assert f"--tmpfs {op1._real(tmp_path / 'run')}" in inner and f"--tmpfs {op1._real(Path.home())}" in inner
        assert re.search(r"--bind (\S+/([12][ab])) \1 --bind \S+/own-\2 \S+ --bind \S+/clone/\.git/worktrees/\2 ", inner), inner
    units = {re.search(r"--unit=(\S+)", c).group(1) for c in runs}
    assert len(units) == 17
    for u in units:
        assert f"systemctl --user stop {u}.scope" in calls and f"systemctl --user show -p ActiveState --value {u}.scope" in calls
    assert ("POST", "/api/apps/issue-radar-ee/bindings/trial-1/verify") in stand.gateway_seen


def test_the_persons_token_reaches_no_file_of_the_run(tmp_path, stand, skeletons):
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    for p in (tmp_path / "run").rglob("*"):
        if p.is_file():
            assert PERSON_TOKEN.encode() not in p.read_bytes(), p
    assert base64.b64encode(f"oauth2:{PERSON_TOKEN}".encode()) not in b"".join(
        p.read_bytes() for p in (tmp_path / "run").rglob("*") if p.is_file())


def test_git_gets_the_persons_token_from_its_environment_only(tmp_path):
    class F:
        token, kind = PERSON_TOKEN, "gitlab"
    op = type("Op", (), {"f": F, "kind": "gitlab"})()
    env = op1.git_env(op)
    assert env["GIT_CONFIG_KEY_0"] == "http.extraHeader"
    assert env["GIT_CONFIG_VALUE_0"] == "Authorization: Basic " + base64.b64encode(f"oauth2:{PERSON_TOKEN}".encode()).decode()
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert not any(k.startswith("GIT_CONFIG") for k in op1.cmd_env())


def test_the_skeletons_commands_get_a_small_environment_of_their_own(tmp_path, monkeypatch):
    monkeypatch.setenv("SOME_TOKEN", "x" * 20)
    monkeypatch.setenv("TRIAL_CMD_ENV", "KEEP_ME")
    monkeypatch.setenv("KEEP_ME", "1")
    work = tmp_path / "own-1a"
    env = op1.skel_env(work)
    assert env["HOME"] == str(work / "home") and env["TMPDIR"] == str(work / "tmp") and env["KEEP_ME"] == "1"
    assert "SOME_TOKEN" not in env and not any(k.startswith("GIT_") for k in env)
    assert set(env) <= set(op1.SAFE_ENV) | {"HOME", "TMPDIR", "KEEP_ME"}
    assert not set(op1.BUS_ENV) & set(env)


def test_the_command_inside_bwrap_gets_no_bus(tmp_path, stand, skeletons, monkeypatch):
    """systemd-run gets the bus variables to make the scope; bwrap unsets them for the command."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    seen = tmp_path / "seen-env"
    cmds = {**CMDS, "unit": f"sh scripts/unit.sh; env > {seen}"}
    f, g = answers("gitlab", skeletons)
    agents = AGENTS.replace("- unit test: `sh scripts/unit.sh`", f"- unit test: `sh scripts/unit.sh; env > {seen}`")
    f[f"{GL}/repository/files/AGENTS.md?ref=main"] = b64(agents)
    stand("gitlab", f, g, cmds=cmds)
    env = seen.read_text()
    assert recs(tmp_path)["it#c2"]["status"] == "ok"
    assert "XDG_RUNTIME_DIR" not in env and "DBUS_SESSION_BUS_ADDRESS" not in env


@pytest.mark.parametrize("name, says", [
    ("Darwin", "not run on macOS: no containment for the skeleton's commands; run check 1 on a Linux stand machine"),
    ("Windows", "not run on Windows: no containment"),
])
def test_without_containment_the_commands_do_not_run(tmp_path, stand, skeletons, monkeypatch, name, says):
    monkeypatch.setattr(op1, "system", lambda: name)
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)
    for cid in ("it#c2", "it#c3"):
        assert r[cid]["status"] == "blocked" and says in r[cid]["actual"], r[cid]
    assert not (tmp_path / "run" / "host").exists() and not (tmp_path / "systemd.log").exists()
    assert all(v["status"] == "ok" for k, v in r.items() if k not in ("it#c2", "it#c3"))


def test_without_a_user_systemd_the_commands_do_not_run(tmp_path, stand, skeletons):
    (tmp_path / "stub-bin" / "systemctl").write_text("#!/bin/sh\nexit 1\n")
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c2"]
    assert r["status"] == "blocked" and "no user systemd" in r["actual"], r


def test_a_scope_left_after_its_stop_blocks_the_check(tmp_path, stand, skeletons, monkeypatch):
    monkeypatch.setenv("STUB_SCOPE_LEFT", "1")
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)
    for cid in ("it#c2", "it#c3"):
        assert r[cid]["status"] == "blocked" and "containment not shown: scope trial-op1-" in r[cid]["actual"], r[cid]
        assert ".scope is active after its stop" in r[cid]["actual"]


def _bwrap_works() -> bool:
    if sys.platform != "linux" or not shutil.which("bwrap"):
        return False
    return subprocess.run(["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "true"],
                          capture_output=True).returncode == 0


def _user_systemd() -> bool:
    if sys.platform != "linux" or not (shutil.which("systemd-run") and shutil.which("systemctl")):
        return False
    return subprocess.run(["systemctl", "--user", "show", "-p", "Version", "--value"], capture_output=True).returncode == 0


@pytest.mark.skipif(not (_user_systemd() and _bwrap_works()),
                    reason="needs Linux with a user systemd (systemd-run --user --scope) and a working bwrap")
def test_a_setsid_child_ends_with_its_scope(tmp_path, monkeypatch):
    """The real thing: a command that leaves a setsid child behind, ended by its scope's stop."""
    import time
    op = op1.Op1.__new__(op1.Op1)
    op.work, op.left, op.tag = tmp_path, [], f"test-{os.getpid()}"
    op.ctx = type("Ctx", (), {"run": tmp_path / "run", "gateways": [], "crew_homes": [], "factory_homes": [],
                              "secrets": None, "own_home": None})
    (tmp_path / "clone" / ".git" / "worktrees" / "1a").mkdir(parents=True)
    wt = tmp_path / "1a"
    for d in ("1a", "own-1a/home", "own-1a/tmp"):
        (tmp_path / d).mkdir(parents=True)
    pidfile = tmp_path / "pid"
    with open(tmp_path / "log", "wb") as out:
        p, scope = op1.contained(op, f"setsid sleep 300 & echo $! > {pidfile}; sleep 1; exit 0", wt, "install", out)
        assert p.wait(timeout=60) == 0
    pid = int(pidfile.read_text())
    os.kill(pid, 0)                       # the child outlived its command, and left the group
    assert os.getpgid(pid) != p.pid
    op1.finish(op, p, scope)
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        raise AssertionError(f"pid {pid} still runs after its scope's stop")
    assert op.left == []


def test_without_the_persons_token_every_forge_check_is_blocked(tmp_path, stand, skeletons):
    f, g = answers("gitlab", skeletons)
    f["/api/v4/user"] = (401, {"message": "401"})
    assert stand("gitlab", f, g) != 0
    st = statuses(tmp_path)
    assert all(st[f"it#c{i}"] == "blocked" for i in range(1, 10)) and st["it#c10"] == "ok"


# ---------------------------------------------------------------- each line broken fails, naming it

GL = "/api/v4/projects/ee-trial%2Ftrial-1"
GH = "/repos/acct/trial-1"
VERIFY = "POST /api/apps/issue-radar-ee/bindings/trial-1/verify"


def _gl_unprotected(f, g):
    f.pop(f"{GL}/protected_branches/main")


def _gl_push_maintainers(f, g):
    # GitLab's protection at creation, which the owner's checklist replaces (start.md step 7).
    f[f"{GL}/protected_branches/main"]["push_access_levels"] = [{"access_level": 40}]


def _gl_auto_devops_on(f, g):
    f[GL]["auto_devops_enabled"] = True


def _gl_stray_commit(f, g):
    f[f"{GL}/repository/commits?ref_name=main&per_page=100"].insert(
        0, {"id": "c" * 40, "parent_ids": [M2], "title": "pushed past the merge requests"})


def _gl_third_mr(f, g):
    f[f"{GL}/merge_requests?state=merged&target_branch=main&per_page=100"].append(
        {"iid": 7, "created_at": "2026-11-21T11:10:00Z", "merged_at": "2026-11-21T11:20:00Z", "sha": "7" * 40})
    f[f"{GL}/merge_requests/7"] = {"iid": 7, "diff_refs": {"base_sha": M2}}


def _gl_skeleton_unapproved(f, g):
    f[f"{GL}/merge_requests/1/approvals"] = {"approved_by": [{"user": {"username": "project_1_bot_crew"}}]}


def _gl_mr_red(f, g):
    f[f"{GL}/merge_requests/2/pipelines?per_page=100"][1]["status"] = "failed"


def _gl_main_red(f, g):
    f[f"{GL}/pipelines?ref=main&per_page=1"] = [{"id": 51, "status": "failed"}]


def _gl_own_jobs_skipped(f, g):
    for j in f[f"{GL}/pipelines/50/jobs?per_page=100"]:
        if j["name"] in ("unit", "browser"):
            j["status"] = "skipped"


def _gl_only_factory_jobs(f, g):
    f[f"{GL}/pipelines/50/jobs?per_page=100"] = [j for j in jobs_gl() if j["name"] not in ("unit", "browser")]


def _gl_no_overview(f, g):
    f.pop(f"{GL}/repository/files/docs%2Farchitecture%2Foverview.md?ref=main")


def _gl_no_decisions(f, g):
    t = f[f"{GL}/repository/tree?ref=main&recursive=true&per_page=100&page=1"]
    t[:] = [x for x in t if "decisions" not in x["path"]]


def _gl_docs_red(f, g):
    for j in f[f"{GL}/pipelines/50/jobs?per_page=100"]:
        if j["name"] == "factory-docs":
            j["status"] = "failed"


def _yml(text):
    def go(f, g):
        f[f"{GL}/repository/files/factory.yml?ref=main"] = b64(text)
    return go


def _gl_problem(f, g):
    g[VERIFY].update(ok=False, problems=[{"code": "role_too_privileged", "role": "crew:c_1", "detail": "x"}])


def _gl_shared_login(f, g):
    g[VERIFY]["roles"][4]["login"] = "project_1_bot_merger"


def _gl_crew_is_the_person(f, g):
    g[VERIFY]["roles"][4]["login"] = "ee-operator"


def _gl_review_failed(f, g):
    for j in f[f"{GL}/pipelines/50/jobs?per_page=100"]:
        if j["name"] == "ai-review-gpt":
            j["status"] = "failed"


def _gl_one_review(f, g):
    f[f"{GL}/pipelines/50/jobs?per_page=100"] = [j for j in jobs_gl() if j["name"] != "ai-review-gpt"]


def _gl_note_missing(f, g):
    f[f"{GL}/merge_requests/2/notes?per_page=100"].pop(1)


def _gl_note_by_the_person(f, g):
    f[f"{GL}/merge_requests/2/notes?per_page=100"][1]["author"] = {"id": 1, "username": "ee-operator"}


def _gl_note_by_a_crew(f, g):
    # A crew copies the marker: its account is a project access token too, but a role's.
    f[f"{GL}/merge_requests/2/notes?per_page=100"][1]["author"] = {"id": 903, "username": "project_1_bot_crew"}


def _gl_comment_token_revoked(f, g):
    f[f"{GL}/access_tokens?per_page=100"][0]["active"] = False


def _gl_no_design(f, g):
    f[f"{GL}/issues?state=all&per_page=100"][0]["title"] = "Something else"


def _gl_no_steps(f, g):
    for i in f[f"{GL}/issues?state=all&per_page=100"][1:]:
        i["description"] = "no marker"


def _gl_no_branch(f, g):
    f.pop(f"{GL}/repository/branches/feature%2Ffirst-version")


def _gl_no_design_file(f, g):
    f[f"{GL}/repository/tree?ref=feature%2Ffirst-version&recursive=true&per_page=100&path=docs%2Fdesigns&page=1"] = []


def _gl_no_claim(f, g):
    f[f"{GL}/issues/4/notes?per_page=100"] = [{"author": {"username": "ee-operator"}, "body": CLAIM}]


AUTOMERGE_TRUE = FACTORY_YML.format(human="ee-operator").replace("  T2:\n    automerge: false", "  T2:\n    automerge: true")
AUTOMERGE_ELSEWHERE = FACTORY_YML.format(human="ee-operator") + "merger:\n  automerge: true\n"
AUTOMERGE_NONE = FACTORY_YML.format(human="ee-operator").replace("  T4:\n    automerge: false\n", "  T4:\n    label: t4\n")

GITLAB_BROKEN = {
    "unprotected": ("it#c1", _gl_unprotected, "not protected"),
    "push Maintainers": ("it#c1", _gl_push_maintainers, "main: push [40], merge [40]"),
    "Auto DevOps on": ("it#c12", _gl_auto_devops_on, "Auto DevOps is on (start.md step 7 switches it off)"),
    "a commit past the merge requests": ("it#c1", _gl_stray_commit, "nor in one of the two: cccccccccccc"),
    "a third merge request": ("it#c1", _gl_third_mr, "3 merge requests merged into main"),
    "skeleton approved by no person": ("it#c1", _gl_skeleton_unapproved, "!1 is approved by no one in humans"),
    "factory merge request red": ("it#c4", _gl_mr_red, "the last pipeline of !2 (the factory's) is failed"),
    "default branch red": ("it#c4", _gl_main_red, "the last pipeline of main is failed"),
    "only the factory's jobs": ("it#c4", _gl_only_factory_jobs, "none of the skeleton's own jobs"),
    "the skeleton's jobs skipped": ("it#c4", _gl_own_jobs_skipped, "none of the skeleton's own jobs to success"),
    "no overview": ("it#c5", _gl_no_overview, "the overview docs/architecture/overview.md is not on main"),
    "no decisions file": ("it#c5", _gl_no_decisions, "no decisions file"),
    "docs check red": ("it#c5", _gl_docs_red, "factory-docs on the last pipeline of !2: failed"),
    "automerge true": ("it#c6", _yml(AUTOMERGE_TRUE), "automerge not false in: T2 (true)"),
    "a tier without automerge": ("it#c6", _yml(AUTOMERGE_NONE), "automerge not false in: T4 (none)"),
    "automerge true outside the tiers": ("it#c6", _yml(AUTOMERGE_ELSEWHERE), "automerge not false: automerge: true"),
    "humans another": ("it#c6", _yml(FACTORY_YML.format(human="ee-operator, someone")),
                       "humans are ee-operator, someone, not the person (ee-operator)"),
    "verify problem": ("it#c7", _gl_problem, "role_too_privileged (crew:c_1)"),
    "two roles one login": ("it#c7", _gl_shared_login, "merger and crew:c_1 are one login"),
    "crew as the person": ("it#c7", _gl_crew_is_the_person, "crew:c_1 acts as the person's login"),
    "a review failed": ("it#c8", _gl_review_failed, "not succeeded: ai-review-gpt failed"),
    "one review": ("it#c8", _gl_one_review, "1 ai-review-* jobs"),
    "a review's note missing": ("it#c8", _gl_note_missing, "no review note of ai-review-gpt"),
    "a review's note by the person": ("it#c8", _gl_note_by_the_person, "no review note of ai-review-gpt"),
    "a review's note by a crew": ("it#c8", _gl_note_by_a_crew, "no review note of ai-review-gpt on !2 by the review's publisher (901)"),
    "no comment token": ("it#c8", _gl_comment_token_revoked, "by the review's publisher (none found)"),
    "no first design": ("it#c9", _gl_no_design, "no issue \"First version of ...\""),
    "no step issues": ("it#c9", _gl_no_steps, "#3 has no step issue"),
    "no feature branch": ("it#c9", _gl_no_branch, "no branch feature/first-version"),
    "no design file": ("it#c9", _gl_no_design_file, "no design file in docs/designs/"),
    "no crew claimed": ("it#c9", _gl_no_claim, "claimed the first step #4"),
}


@pytest.mark.parametrize("name", list(GITLAB_BROKEN))
def test_gitlab_each_line_broken_fails_naming_it(tmp_path, stand, skeletons, name, capsys):
    cid, breaks, says = GITLAB_BROKEN[name]
    f, g = answers("gitlab", skeletons)
    breaks(f, g)
    rc = stand("gitlab", f, g)
    r = recs(tmp_path)
    assert rc != 0 and r[cid]["status"] == "mismatch", r[cid]
    assert says in r[cid]["actual"], r[cid]["actual"]
    assert f"first failed check: {cid}" in capsys.readouterr().out
    others = {k: v for k, v in r.items() if k != cid and v["status"] != "ok"}
    # A third merge request is also no factory merge request to read CI from; the protection is
    # it#c1's first line and all of it#c12 (#457).
    if name in ("unprotected", "push Maintainers"):
        assert set(others) == {"it#c12"} and says in others["it#c12"]["actual"], others
    elif name != "a third merge request":
        assert not others, others


def _gh_ruleset_late(f, g):
    f[f"{GH}/rulesets/5"]["created_at"] = "2026-11-21T10:20:00Z"


def _gh_factory_unapproved_two_humans(f, g):
    f[f"{GH}/contents/factory.yml?ref=main"] = b64(FACTORY_YML.format(human="acct, other"))


def _gh_review_check_red(f, g):
    f[f"{GH}/commits/{S2}/check-runs?per_page=100"]["check_runs"][5]["conclusion"] = "failure"


def _gh_main_red(f, g):
    f[f"{GH}/commits/main/check-runs?per_page=100"] = runs("unit", conclusion="failure")


GITHUB_BROKEN = {
    "ruleset made after the skeleton": ("it#c1", _gh_ruleset_late, "ruleset 5 was made at 2026-11-21T10:20:00Z"),
    "factory unapproved with two humans": ("it#c1", _gh_factory_unapproved_two_humans, "#2 is approved by no one"),
    "a review check red": ("it#c8", _gh_review_check_red, "not succeeded: ai-review-gpt failure"),
    "default branch red": ("it#c4", _gh_main_red, "the last pipeline of main is failed"),
}


@pytest.mark.parametrize("name", list(GITHUB_BROKEN))
def test_github_each_line_broken_fails_naming_it(tmp_path, stand, skeletons, name):
    cid, breaks, says = GITHUB_BROKEN[name]
    f, g = answers("github", skeletons)
    breaks(f, g)
    assert stand("github", f, g) != 0
    r = recs(tmp_path)
    assert r[cid]["status"] == "mismatch" and says in r[cid]["actual"], r[cid]


# ---------------------------------------------------------------- the skeleton's commands

def _without(name):
    return {k: v for k, v in CMDS.items() if k != name}


@pytest.mark.parametrize("cmds, cid, says", [
    (_without("unit"), "it#c2", "not given: --unit (copy each from AGENTS.md"),
    ({**CMDS, "build": "make"}, "it#c2", "not in AGENTS.md of main: --build `make`"),
    ({**CMDS, "unit": "sh"}, "it#c2", "not in AGENTS.md of main: --unit `sh`"),
    (_without("start"), "it#c3", "not given: --start"),
    ({**CMDS, "start": "python3 scripts/serve.py 8080"}, "it#c3", "has no {port}"),
    ({**CMDS, "start": "npm start -- --port {port}"}, "it#c3", "not in AGENTS.md of main: --start"),
])
def test_a_missing_or_wrong_command_fails_naming_it(tmp_path, stand, skeletons, cmds, cid, says):
    f, g = answers("gitlab", skeletons)
    assert stand("gitlab", f, g, cmds=cmds) != 0
    r = recs(tmp_path)
    assert r[cid]["status"] == "mismatch" and says in r[cid]["actual"], r[cid]
    if cid == "it#c2":         # nothing ran, so nothing to start
        assert r["it#c3"]["status"] == "mismatch" and "it#c2" in r["it#c3"]["actual"]
    else:
        assert r["it#c2"]["status"] == "ok"


def test_a_failing_unit_test_fails_c2_naming_the_command_and_its_log(tmp_path, stand, skeletons):
    f, g = answers("gitlab", skeletons, "unit fails")
    assert stand("gitlab", f, g) != 0
    r = recs(tmp_path)
    assert r["it#c2"]["status"] == "mismatch"
    assert "round 1, worktree a: --unit `sh scripts/unit.sh` exit 1 (op1-1a-unit.log)" in r["it#c2"]["actual"]
    assert "one test failed" in (tmp_path / "run" / "host" / "op1-1a-unit.log").read_text()
    # It installed and built: the application still starts (it#c3 is its own line).
    assert r["it#c3"]["status"] == "ok"


def test_a_worktree_run_alone_fails_c2(tmp_path, stand, skeletons, monkeypatch):
    """The two worktrees of a round run at the same time: run one after the other, the
    skeleton's install finds no twin and fails."""
    class Serial:
        def __init__(self, target, args):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)

        def join(self):
            pass

    monkeypatch.setattr(op1, "Thread", Serial)
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c2"]
    assert r["status"] == "mismatch" and "round 1, worktree a: --install `sh scripts/install.sh` exit 7" in r["actual"]


def test_an_application_that_never_answers_fails_c3(tmp_path, stand, skeletons, monkeypatch):
    monkeypatch.setenv("TRIAL_TEST_SLOW", "1")
    monkeypatch.setenv("TRIAL_START_SECS", "2")
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c3"]
    assert r["status"] == "mismatch" and "no answer within 2 s (op1-start.log)" in r["actual"], r


def test_no_screenshot_fails_c3(tmp_path, stand, skeletons, monkeypatch):
    monkeypatch.setattr(op1, "screenshot", lambda run, url: (False, "trial-browser.py shot exit 1: no Chromium"))
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c3"]
    assert r["status"] == "mismatch" and "answers, but no screenshot: trial-browser.py shot exit 1" in r["actual"]


def test_the_start_is_stopped_after_the_screenshot(tmp_path, stand, skeletons):
    from urllib.request import urlopen
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    [(url, _)] = stand.shots
    with pytest.raises(OSError):
        urlopen(url, timeout=2)


# ---------------------------------------------------------------- the own gateway

def test_issue_radar_ee_in_the_own_gateway_fails_c10(tmp_path, stand, skeletons):
    (stand.e2e / "home" / ".kiro" / "crew" / "apps" / "issue-radar-ee").mkdir()
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c10"]
    assert r["status"] == "mismatch" and "Issue Radar EE is in the own gateway" in r["actual"]


def test_without_the_e2e_root_c10_is_blocked(tmp_path):
    ctx = type("Ctx", (), {"gateways": [tmp_path / "nowhere"]})
    op = op1.Op1.__new__(op1.Op1)
    op.root = ctx.gateways[0]
    assert op1.c10(op)[0] == "blocked"
    op.root = None
    assert op1.c10(op)[0] == "blocked"


# ---------------------------------------------------------------- the readers

def test_factory_yml_readers():
    yml = FACTORY_YML.format(human="ee-operator") + "areas_extra: 1\n"
    assert op1.top_value(yml, "overview") == "docs/architecture/overview.md"
    assert op1.area_docs(yml) == ["docs/areas/app.md"]
    assert op1.area_docs("areas:\n  - name: A\n    doc: 'docs/a.md'  # its doc\n  - {doc: docs/b.md, name: B}\n") == [
        "docs/a.md", "docs/b.md"]
    assert op1.designs_dir(yml) == "docs/designs" and op1.designs_dir("designs:\n  dir: contributing/designs/\n") == "contributing/designs"
    assert op1.designs_dir("version: 1\n") == "docs/designs"
    assert op1.tier_automerge(yml) == {"T1": "false", "T2": "false", "T4": "false"}
    assert op1.tier_automerge(AUTOMERGE_NONE)["T4"] is None


def test_a_command_stands_in_agents_md_as_given():
    assert op1.in_agents(AGENTS, "sh scripts/unit.sh")
    assert op1.in_agents(AGENTS, "python3   scripts/serve.py {port}")
    assert not op1.in_agents(AGENTS, "sh scripts/unit.sh --all")
    assert not op1.in_agents(AGENTS, "{port}")
    # A fragment of a command is not the command (review of a1d22a3b).
    for fragment in ("sh", "scripts/unit.sh", "sh scripts/unit", "python3 scripts/serve.py", "{port} npm start"):
        assert not op1.in_agents(AGENTS, fragment), fragment
    block = "# Agents\n\n```bash\n$ npm ci\nnpm run build\n```\nThen `PORT=3000 npm start`.\n"
    assert op1.in_agents(block, "npm ci") and op1.in_agents(block, "npm run build")
    assert op1.in_agents(block, "PORT={port} npm start") and not op1.in_agents(block, "npm")


def test_the_ids_are_operation_1s():
    checks, fn = check_run.operation_checks("1")
    assert [c[0] for c in checks] == [f"it#c{i}" for i in range(1, 13)]
    assert fn is op1.run
    _, opts = check_run.parse(["1", "--run", "/tmp/r", *[x for k, v in CMDS.items() for x in (f"--{k}", v)]])
    assert {k: opts[k] for k in CMDS} == CMDS


def test_the_scenarios_are_not_shared_between_tests(skeletons):
    f1, _ = answers("gitlab", skeletons)
    f2, _ = answers("gitlab", skeletons)
    f1[f"{GL}/merge_requests/2/notes?per_page=100"].pop()
    assert f1 != f2 and copy.deepcopy(f2) == answers("gitlab", skeletons)[0]


def test_a_step_issue_without_its_feature_branch_fails_c9(tmp_path, stand, skeletons):
    f, g = answers("gitlab", skeletons)
    f[f"{GL}/issues?state=all&per_page=100"][2]["description"] = "Part of #3"
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c9"]
    assert r["status"] == "mismatch" and 'with no "Feature branch:" line: #5' in r["actual"]


def test_the_gitlab_tree_is_read_page_by_page(tmp_path, stand, skeletons):
    f, g = answers("gitlab", skeletons)
    key = f"{GL}/repository/tree?ref=main&recursive=true&per_page=100"
    f[f"{key}&page=1"] = [{"type": "blob", "path": f"src/f{i}.py"} for i in range(100)]
    f[f"{key}&page=2"] = [{"type": "blob", "path": "contributing/decisions.md"}]
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c5"]
    assert r["status"] == "ok" and "decisions contributing/decisions.md" in r["actual"], r


def test_github_free_accepted_after_the_skeleton_fails_c1(tmp_path, stand, skeletons):
    f, g = answers("github", skeletons)
    f[f"{GH}/rules/branches/main"] = []
    (tmp_path / "report.txt").write_text('The person wrote: "I accept the limit, in writing".\n')
    stand("github", f, g, "--plan", "free", "--accepted-at", "2026-11-21T10:10:00Z", "--report", str(tmp_path / "report.txt"))
    r = recs(tmp_path)["it#c1"]
    assert r["status"] == "mismatch" and "after the skeleton merge request" in r["actual"], r


def test_a_review_note_on_github_is_the_workflow_tokens(tmp_path, stand, skeletons):
    f, g = answers("github", skeletons)
    f[f"{GH}/issues/2/comments?per_page=100"][1]["user"] = {"login": "kf-crew[bot]"}
    stand("github", f, g)
    r = recs(tmp_path)["it#c8"]
    assert r["status"] == "mismatch" and "no review note of ai-review-gpt on #2" in r["actual"]


def test_every_worktree_is_made_before_any_command_runs(tmp_path, stand, skeletons, monkeypatch):
    seen = []
    real = op1.run_cmd

    def spy(op, which, wt, tag):
        seen.append(sorted(p.name for p in wt.parent.iterdir() if p.name[:1] in "12"))
        return real(op, which, wt, tag)

    monkeypatch.setattr(op1, "run_cmd", spy)
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    assert seen and all(s == ["1a", "1b", "2a", "2b"] for s in seen), seen[:3]


def test_host_git_runs_no_hook_of_the_clone(tmp_path):
    repo = tmp_path / "r"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    hook = repo / ".git" / "hooks" / "post-checkout"
    hook.write_text(f"#!/bin/sh\ntouch {tmp_path}/hooked\n")
    hook.chmod(0o755)
    env = {**op1.cmd_env(), "GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@x", "GIT_COMMITTER_NAME": "p",
           "GIT_COMMITTER_EMAIL": "p@x"}
    op1.git(["-C", str(repo), "commit", "-q", "--allow-empty", "-m", "x"], env)
    op1.git(["-C", str(repo), "worktree", "add", "-q", "--detach", str(tmp_path / "w"), "HEAD"], env)
    assert (tmp_path / "w").is_dir() and not (tmp_path / "hooked").exists()


def test_a_command_leaves_nothing_running_behind(tmp_path):
    import time
    pidfile = tmp_path / "pid"
    p = subprocess.Popen(["bash", "-c", f"(sleep 60 & echo $! > {pidfile}); exit 0"], start_new_session=True)
    p.wait(timeout=10)
    for _ in range(50):
        if pidfile.exists() and pidfile.read_text().strip():
            break
        time.sleep(0.1)
    pid = int(pidfile.read_text())
    op1.stop(p)
    time.sleep(0.3)
    import os
    try:
        os.kill(pid, 0)
        alive = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    except ProcessLookupError:
        alive = ""
    assert alive in ("", "Z", "Z+"), alive


def test_a_feature_branch_without_the_designs_folder_fails_c9(tmp_path, stand, skeletons):
    f, g = answers("gitlab", skeletons)
    f.pop(f"{GL}/repository/tree?ref=feature%2Ffirst-version&recursive=true&per_page=100&path=docs%2Fdesigns&page=1")
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c9"]
    assert r["status"] == "mismatch" and "no design file in docs/designs/ on feature/first-version" in r["actual"], r


def test_an_application_answering_500_fails_c3_naming_it(tmp_path, stand, skeletons, monkeypatch):
    real = op1.answers
    monkeypatch.setattr(op1, "answers", lambda url: 500 if real(url) is not None else None)
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c3"]
    assert r["status"] == "mismatch" and "answered HTTP 500" in r["actual"], r
    assert not stand.shots


@pytest.mark.parametrize("script, want", [
    ("import pathlib, sys\np = pathlib.Path(sys.argv[2]) / 'pages' / '001-app.png'\np.parent.mkdir(parents=True)\n"
     "p.write_bytes(b'png')\nprint(p)\n", True),
    ("import sys\nprint('no Chromium', file=sys.stderr)\nsys.exit(1)\n", False),
])
def test_screenshot_runs_trial_browser_with_the_python_it_is_given(tmp_path, monkeypatch, script, want):
    """op1.screenshot as the check calls it: TRIAL_BROWSER_PYTHON runs trial-browser.py shot."""
    stub = tmp_path / "python"
    stub.write_text(f"#!{sys.executable}\nimport sys\nsys.argv = sys.argv[1:]\n" + script)
    stub.chmod(0o755)
    monkeypatch.setenv("TRIAL_BROWSER_PYTHON", str(stub))
    ok, what = op1.screenshot(tmp_path, "http://127.0.0.1:5999/")
    assert ok is want
    assert what.endswith("001-app.png") if want else "exit 1: no Chromium" in what
    monkeypatch.setenv("TRIAL_BROWSER_PYTHON", str(tmp_path / "missing"))
    assert op1.screenshot(tmp_path, "http://127.0.0.1:5999/")[1].startswith("trial-browser.py shot did not start")


def test_a_commit_pushed_before_the_skeleton_after_its_base_fails_c1(tmp_path, stand, skeletons):
    """Only what main held when the skeleton merge request was opened counts as the person's."""
    f, g = answers("gitlab", skeletons)
    commits = f[f"{GL}/repository/commits?ref_name=main&per_page=100"]
    x = "x" * 40
    commits.insert(4, {"id": x, "parent_ids": [T], "title": "pushed beside the skeleton"})
    commits[2]["parent_ids"] = [x, S1]          # the skeleton's merge on top of it
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c1"]
    assert r["status"] == "mismatch" and "xxxxxxxxxxxx pushed beside the skeleton" in r["actual"], r


def test_without_a_working_bwrap_the_commands_do_not_run(tmp_path, stand, skeletons, monkeypatch):
    monkeypatch.setenv("STUB_BWRAP_FAIL", "1")
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    r = recs(tmp_path)
    for cid in ("it#c2", "it#c3"):
        assert r[cid]["status"] == "blocked" and "bwrap cannot make its namespace" in r[cid]["actual"], r[cid]
        assert "Permission denied" in r[cid]["actual"]
    assert not (tmp_path / "run" / "host").exists()
    (tmp_path / "stub-bin" / "bwrap").unlink()
    monkeypatch.setenv("PATH", f"{tmp_path / 'stub-bin'}:/usr/bin:/bin")
    stand("gitlab", f, g)
    assert "a Linux stand machine needs the bubblewrap package" in recs(tmp_path)["it#c2"]["actual"]


def test_bwrap_hides_every_given_gateway_and_home(tmp_path):
    for d in ("run", "e2e-1/factory", "e2e-1/factory-core", "crew", "own", "work/1a", "work/own-1a"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "secrets.yaml").write_text("x")
    ctx = type("Ctx", (), {"run": tmp_path / "run", "gateways": [tmp_path / "e2e-1"], "crew_homes": [tmp_path / "crew"],
                           "factory_homes": [tmp_path / "e2e-1" / "factory"], "secrets": tmp_path / "secrets.yaml",
                           "own_home": tmp_path / "own"})
    op = type("Op", (), {"ctx": ctx, "work": tmp_path / "work"})()
    argv = " ".join(op1.bwrap_argv(op, tmp_path / "work" / "1a"))
    for d in ("run", "e2e-1", "e2e-1/factory", "e2e-1/factory-core", "crew", "own"):
        assert f"--tmpfs {op1._real(tmp_path / d)} " in argv, d
    assert f"--ro-bind /dev/null {op1._real(tmp_path / 'secrets.yaml')} " in argv
    assert argv.index("--tmpfs") < argv.index(f"--ro-bind {op1._real(tmp_path / 'work')}")


@pytest.mark.skipif(not _bwrap_works(), reason="needs Linux with bwrap and unprivileged user namespaces")
def test_in_bwrap_a_command_reads_no_token_and_writes_only_its_worktree(tmp_path):
    """The real thing: a planted token in the run is not readable, a sibling worktree not writable."""
    run, work = tmp_path / "run", tmp_path / "work"
    (run / "also").mkdir(parents=True)
    (run / "also" / "person-token").write_text(PERSON_TOKEN)
    for d in ("clone/.git/worktrees/1a", "1a", "2a", "own-1a/home", "own-1a/tmp"):
        (work / d).mkdir(parents=True)
    ctx = type("Ctx", (), {"run": run, "gateways": [], "crew_homes": [], "factory_homes": [], "secrets": None,
                           "own_home": None})
    op = type("Op", (), {"ctx": ctx, "work": work})()
    uid = os.getuid()
    script = (f"cat {run}/also/person-token; echo x > ../2a/planted.txt; echo x > ../clone/.git/hooks-x; "
              f"ls /run/user/{uid}/bus && echo BUS-SEEN; test -e /proc/{os.getpid()}/environ && echo HOST-PROC; "
              "systemd-run --user --scope true && echo ESCAPED; "
              "echo ok > mine.txt; echo h > \"$HOME/h\"; cat mine.txt")
    env = {**op1.skel_env(work / "own-1a"), **{k: os.environ[k] for k in op1.BUS_ENV if k in os.environ}}
    r = subprocess.run([*op1.bwrap_argv(op, work / "1a"), "bash", "-c", script], env=env,
                       capture_output=True, text=True, timeout=60)
    assert "BUS-SEEN" not in r.stdout and "ESCAPED" not in r.stdout and "HOST-PROC" not in r.stdout, r.stdout
    assert PERSON_TOKEN not in r.stdout + r.stderr
    assert not (work / "2a" / "planted.txt").exists() and not (work / "clone" / ".git" / "hooks-x").exists()
    assert (work / "1a" / "mine.txt").exists() and (work / "own-1a" / "home" / "h").exists() and "ok" in r.stdout


def test_a_command_that_writes_too_much_is_stopped_naming_it(tmp_path, stand, skeletons, monkeypatch):
    monkeypatch.setattr(op1, "WORKSPACE_MAX", 2 << 20)
    monkeypatch.setattr(op1, "SIZE_EVERY", 0.2)
    cmd = "sh scripts/build.sh; dd if=/dev/zero of=big bs=1048576 count=4 2>/dev/null; sleep 30"
    f, g = answers("gitlab", skeletons)
    f[f"{GL}/repository/files/AGENTS.md?ref=main"] = b64(AGENTS.replace("`sh scripts/build.sh`", f"`{cmd}`"))
    t0 = time.monotonic()
    stand("gitlab", f, g, cmds={**CMDS, "build": cmd})
    r = recs(tmp_path)["it#c2"]
    assert r["status"] == "mismatch" and "past 2 MiB (op1-1a-build.log)" in r["actual"], r
    assert time.monotonic() - t0 < 30


def test_each_command_has_a_file_size_limit(tmp_path, stand, skeletons):
    f, g = answers("gitlab", skeletons)
    stand("gitlab", f, g)
    runs = [c for c in (tmp_path / "systemd.log").read_text().splitlines() if c.startswith("--user --scope")]
    assert runs and all(f"bash -c ulimit -f {op1.FILE_MAX // 1024}" in c for c in runs)


# ---------------------------------------------------------------- #466: run 5 of #444

#: Run 5's factory.yml as the start wrote it: PyYAML's dumper puts list items at the key's indent.
RUN5_YML = """version: 1
humans:
- ee-operator
overview: docs/architecture/overview.md
areas:
- name: App
  paths:
  - scripts/**
  doc: docs/areas/app.md
designs:
  dir: docs/designs
tiers:
  T1:
    automerge: false
    label: tier::1
  T2:
    automerge: false
  T4:
    automerge: false
"""


@pytest.mark.parametrize("pyyaml", [True, False], ids=["pyyaml", "line-reader"])
@pytest.mark.parametrize("text", [RUN5_YML, FACTORY_YML.format(human="ee-operator")], ids=["unindented", "indented"])
def test_humans_and_area_docs_are_read_in_both_indent_styles(text, pyyaml, monkeypatch):
    """#466 point 1: humans and areas are read whether the list items are indented or not, with
    PyYAML and with the line reader the kit falls back to."""
    if not pyyaml:
        monkeypatch.setitem(sys.modules, "yaml", None)
    assert op2.yml_list(text, "humans") == ["ee-operator"]
    assert op1.area_docs(text) == ["docs/areas/app.md"]
    assert op1.tier_automerge(text) == {"T1": "false", "T2": "false", "T4": "false"}


@pytest.mark.parametrize("pyyaml", [True, False], ids=["pyyaml", "line-reader"])
def test_a_start_with_run_5s_factory_yml_passes(tmp_path, stand, skeletons, pyyaml, monkeypatch):
    """#466: run 5's factory.yml (humans and areas unindented) gives it#c1, it#c5 and it#c6 ok."""
    if not pyyaml:
        monkeypatch.setitem(sys.modules, "yaml", None)
    f, g = answers("gitlab", skeletons)
    _yml(RUN5_YML)(f, g)
    stand("gitlab", f, g)
    assert statuses(tmp_path) == GOOD, {k: v["actual"] for k, v in recs(tmp_path).items() if v["status"] != "ok"}


def _run5_triage(g, login="project_1_bot_triager"):
    """Run 5: go-live made a crew Triage that runs as the triager's account (identities.md)."""
    g[VERIFY]["roles"].append({"role": "crew:c_t", "login": login})
    g["/api/apps/issue-radar-ee/acting-as"]["crews"]["c_t"] = {"code_host": login}
    g["/api/apps/issue-radar-ee/config/export"] = {"bindings": [{"id": "trial-1", "project": "ee-trial/trial-1", "crews": [
        {"name": "Alpha", "credential": "gl-crew"}, {"name": "Triage", "role": "triager"}]}]}
    g["/api/apps/issue-radar-ee/crews"] = {"crews": [{"id": "c_1", "name": "Alpha"}, {"id": "c_t", "name": "Triage"}]}


def test_c7_takes_a_triage_crew_on_the_triagers_account(tmp_path, stand, skeletons):
    """#466 point 2, as #458 for it#b1: the Triage crew acts as the triager, by design."""
    f, g = answers("gitlab", skeletons)
    _run5_triage(g)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c7"]
    assert r["status"] == "ok", r


@pytest.mark.parametrize("login, says", [
    ("project_1_bot_crew", "the triage crew crew:c_t acts as project_1_bot_crew, not as the triager"),
    ("project_1_bot_merger", "the triage crew crew:c_t acts as project_1_bot_merger, not as the triager"),
])
def test_c7_refuses_a_triage_crew_on_another_account(tmp_path, stand, skeletons, login, says):
    f, g = answers("gitlab", skeletons)
    _run5_triage(g, login)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c7"]
    assert r["status"] == "mismatch" and says in r["actual"], r


def test_c7_without_the_triage_store_counts_the_triage_crew_as_a_crew(tmp_path, stand, skeletons):
    """A gateway that names no triage crew: the stricter reading of before (run 5's fail)."""
    f, g = answers("gitlab", skeletons)
    _run5_triage(g)
    g.pop("/api/apps/issue-radar-ee/config/export")
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c7"]
    assert r["status"] == "mismatch" and "triager and crew:c_t are one login" in r["actual"], r


def test_c8_expects_no_review_note_when_the_base_had_no_publisher(tmp_path, stand, skeletons):
    """#466 point 3, run 5: the comment jobs publish with review/publish.py of the default branch,
    which the factory's own merge request is the first to bring; both reviews succeeded and no note
    is the design, not a fault."""
    f, g = answers("gitlab", skeletons)
    f.pop(f"{GL}/repository/tree?ref={M1}&recursive=true&per_page=100&path=.kcfactory%2Freview&page=1")
    f[f"{GL}/merge_requests/2/notes?per_page=100"] = [{"author": {"id": 1, "username": "ee-operator"}, "body": "thanks"}]
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c8"]
    assert r["status"] == "ok", r
    assert "no review note expected" in r["actual"] and "has no review/publish.py" in r["actual"], r
    # A review that failed still fails it.
    f, g = answers("gitlab", skeletons)
    f.pop(f"{GL}/repository/tree?ref={M1}&recursive=true&per_page=100&path=.kcfactory%2Freview&page=1")
    _gl_review_failed(f, g)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c8"]
    assert r["status"] == "mismatch" and "not succeeded: ai-review-gpt failed" in r["actual"], r


def test_c8_keeps_the_notes_required_when_the_base_cannot_be_read(tmp_path, stand, skeletons):
    """Review of !493: a base tree the forge does not answer is the stricter reading."""
    f, g = answers("gitlab", skeletons)
    f[f"{GL}/repository/tree?ref={M1}&recursive=true&per_page=100&path=.kcfactory%2Freview&page=1"] = (500, {"message": "x"})
    _gl_note_missing(f, g)
    stand("gitlab", f, g)
    r = recs(tmp_path)["it#c8"]
    assert r["status"] == "mismatch" and "no review note of ai-review-gpt" in r["actual"], r

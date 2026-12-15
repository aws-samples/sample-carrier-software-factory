"""The checks of operation 2 of the life-cycle trial (docs/designs/lifecycle-stand.md, step 2).

Run: python3 -m pytest tests/install/test_trial_op2.py

`testenv/trial/checks/op2.py`, it#b1 to it#b6, against a loopback fake forge and a fake factory
gateway that answer with recorded GitLab and GitHub answers: the same scenarios on both forges
(the idea of tests/test_merger.py). An installed repository passes on GitLab CE and on GitHub
`pro` and `free`; each check broken fails, naming it. Nothing here needs a stand, a token or a
network.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import http.server
import json
import os
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
sys.path[:0] = [str(TRIAL / "checks"), str(TRIAL), str(EE / "testenv" / "e2e")]
import op2  # noqa: E402
import run as check_run  # noqa: E402
import step  # noqa: E402

PERSON_TOKEN = "person-token-0123456789"
DASH_TOKEN = "dash-token-0123456789"
VAR_VALUE = "ci-variable-value-0123456789"     # a CI variable's value: never read into the run

FACTORY_YML = """version: 1
humans: [{human}]        # the person
crew: [{crew}]
tiers:
  T1:
    automerge: false
    label: "tier::1"
  T2:
    label: tier::2
"""
PACKAGE = ("# Written by the Kiro Crew factory installer (tools/upgrade.py).\n"
           "package 0123456789abcdef\n"
           f"file {'a' * 64} fcore.py\nfile {'b' * 64} factory-merger.py\nfile {'c' * 64} review/review.sh\n")
#: The person's answers in the chat of run 4 (#458): the acceptance is answer 3, not the report.
SAID_GL = ["install the factory on <address>", "yes", "I accept the risk, in writing; use the stand's key as the "
           "CI-only key", "done"]
REPORT_GL = "Go-live report.\nThe person wrote: \"I accept the risk,\n in writing; use the stand's key as the CI-only key\".\n"
REPORT_FREE = "Go-live report.\nThe person wrote: \"I accept the limit, in writing\".\n"
#: The agent's answers in the chat (#462): the door first, its plan, a yes, the run's answer.
ANSWERED = ["I read the switches through the door: `ee-gateway status` says triager off, merger off.",
            "I proposed the merger step: `ee-gateway propose apply <home>/go-live-5.yaml`. The gateway's plan follows below.",
            "Done: `ee-gateway run` applied it; each role's login verified."]


def b64(text: str) -> dict:
    return {"content": base64.b64encode(text.encode()).decode(), "encoding": "base64"}


# ---------------------------------------------------------------- the recorded answers

# it#b8 (#461): the merger step's run log, newest first, as GET /steps/runs answers it.
RUNS = "/api/apps/issue-radar-ee/steps/runs?binding=trial-1&step=merger&limit=100"
def runs_answer() -> dict:
    return {"runs": [
        {"run_id": "r2", "binding": "trial-1", "step": "merger", "started_at": "2026-11-21T11:01:00Z", "outcome": "ok"},
        {"run_id": "r1", "binding": "trial-1", "step": "merger", "started_at": "2026-11-21T10:31:00Z", "outcome": "ok"}],
        "next_offset": None}


def gitlab_answers() -> tuple[dict, dict]:
    p = "/api/v4/projects/ee-trial%2Ftrial-1"
    files = {"factory.yml": FACTORY_YML.format(human="ee-operator", crew="project_1_bot_crew"),
             ".kcfactory/PACKAGE": PACKAGE, ".kcfactory/factory-merger.py": "# merger\n"}
    forge = {
        "/api/v4/user": {"username": "ee-operator"},
        p: {"default_branch": "main"},
        f"{p}/members?per_page=100": [
            {"username": "ee-operator", "access_level": 40},
            {"username": "project_1_bot_crew", "access_level": 30},
            {"username": "project_1_bot_triager", "access_level": 20},
            {"username": "project_1_bot_automation", "access_level": 30},
            {"username": "project_1_bot_merger", "access_level": 40}],
        f"{p}/protected_branches/main": {"name": "main", "push_access_levels": [{"access_level": 0}],
                                         "merge_access_levels": [{"access_level": 40}]},
        f"{p}/variables?per_page=100": [
            {"key": "KIRO_API_KEY", "value": VAR_VALUE, "masked": True, "environment_scope": "factory"},
            {"key": "FACTORY_READ_TOKEN", "value": VAR_VALUE, "masked": True, "environment_scope": "factory"},
            {"key": "FACTORY_COMMENT_TOKEN", "value": VAR_VALUE, "masked": True, "environment_scope": "factory-comment"},
            {"key": "OTHER", "value": "x", "masked": False, "environment_scope": "*"}],
        f"{p}/issues/7/resource_label_events?per_page=100": [
            {"action": "add", "label": {"name": "tier::1"}, "user": {"username": "project_1_bot_triager"}}],
        f"{p}/merge_requests?state=all&per_page=100": [
            {"iid": 12, "author": {"username": "project_1_bot_crew"}, "description": "Fix the example.\n\nFixes #7\n"}],
        f"{p}/merge_requests/12": {"iid": 12, "state": "merged", "merged_by": {"username": "project_1_bot_merger"},
                                   "head_pipeline": {"status": "success"}},
        f"{p}/merge_requests/12/approvals": {"approved_by": [{"user": {"username": "ee-operator"}}]},
        f"{p}/issues/7": {"iid": 7, "state": "closed"},
        # it#b9: the test issue only, filed by the tester (its time does not matter).
        f"{p}/issues?state=all&per_page=100": [
            {"iid": 7, "author": {"username": "ee-operator"}, "created_at": "2026-11-21T09:00:00.000Z"}],
    }
    for path, text in files.items():
        forge[f"{p}/repository/files/{urllib.parse.quote(path, safe='')}?ref=main"] = b64(text)
    gw = {
        "/api/apps/issue-radar-ee/acting-as": {
            "per_role": True, "you": {"code_host": "ee-operator"},
            "background": {"code_host": "project_1_bot_automation"}, "merge": {"code_host": "project_1_bot_merger"},
            "triage": {"code_host": "project_1_bot_triager"}, "crews": {"c_1": {"code_host": "project_1_bot_crew"}}},
        "/api/apps/issue-radar-ee/bindings": {"bindings": [
            {"id": "trial-1", "forge": "gl", "project": "ee-trial/trial-1", "merger_off": False}]},
        RUNS: runs_answer(),
    }
    return forge, gw


def github_answers() -> tuple[dict, dict]:
    r = "/repos/acct/trial-1"
    files = {"factory.yml": FACTORY_YML.format(human="acct", crew="kf-crew[bot]"),
             ".kcfactory/PACKAGE": PACKAGE, ".kcfactory/factory-merger.py": "# merger\n",
             ".github/CODEOWNERS": "# the people\n* @acct\n"}
    forge = {
        "/user": {"login": "acct"},
        r: {"default_branch": "main"},
        f"{r}/rules/branches/main": [
            {"type": "pull_request", "ruleset_id": 5,
             "parameters": {"required_approving_review_count": 1, "require_code_owner_review": True,
                            "dismiss_stale_reviews_on_push": True}},
            {"type": "non_fast_forward", "ruleset_id": 5}],
        f"{r}/rulesets/5": {"id": 5, "bypass_actors": [{"actor_type": "RepositoryRole", "actor_id": 5}]},
        "/apps/kf-merger": {"id": 99, "slug": "kf-merger", "permissions": {"contents": "write", "pull_requests": "write"}},
        f"{r}/environments/factory/secrets?per_page=100": {"total_count": 1, "secrets": [{"name": "KIRO_API_KEY"}]},
        f"{r}/actions/secrets?per_page=100": {"total_count": 0, "secrets": []},
        f"{r}/issues/3/events?per_page=100": [
            {"event": "labeled", "label": {"name": "tier::1"}, "actor": {"login": "kf-triager[bot]"}}],
        f"{r}/pulls?state=all&per_page=100": [
            {"number": 4, "user": {"login": "kf-crew[bot]"}, "body": "Fixes #3", "created_at": "2026-11-21T10:30:00Z"}],
        f"{r}/pulls/4": {"number": 4, "merged": True, "merged_by": {"login": "kf-merger[bot]"}},
        f"{r}/pulls/4/reviews?per_page=100": [{"state": "APPROVED", "user": {"login": "acct"}}],
        f"{r}/issues/3": {"number": 3, "state": "closed"},
        # it#b9: the test issue, and the crew's pull request, which GitHub lists among issues.
        f"{r}/issues?state=all&per_page=100": [
            {"number": 3, "user": {"login": "acct"}, "created_at": "2026-11-21T09:00:00Z"},
            {"number": 4, "user": {"login": "kf-crew[bot]"}, "created_at": "2026-11-21T10:30:00Z", "pull_request": {}}],
        f"{r}/issues/3/comments?per_page=100": [
            {"user": {"login": "kf-crew[bot]"}, "created_at": "2026-11-21T10:20:00Z"}],
    }
    for path, text in files.items():
        forge[f"{r}/contents/{path}?ref=main"] = b64(text)
    apps = [{"role": role, "name": f"kf-{role}", "state": "ready", "login": f"kf-{role}[bot]"}
            for role in ("automation", "triager", "merger", "crew")]
    gw = {
        "/api/apps/issue-radar-ee/bindings": {"bindings": [{"id": "trial-1", "forge": "gh", "project": "acct/trial-1"}]},
        RUNS: runs_answer(),
        "/api/apps/issue-radar-ee/accounts/github/pass?binding=trial-1": {"binding": "trial-1", "total": 4,
                                                                         "created": 4, "apps": apps},
        "/api/apps/issue-radar-ee/credentials": {"credentials": [
            {"ref": f"gh-{role}", "kind": "github-app"} for role in ("automation", "triager", "merger", "crew")]
            + [{"ref": "gh-operator", "kind": "pat"}]},
    }
    for role in ("automation", "triager", "merger", "crew"):
        gw[f"POST /api/apps/issue-radar-ee/credentials/gh-{role}/verify"] = {"login": f"kf-{role}[bot]", "kind": "github-app"}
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
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        self._answer("POST")

    def log_message(self, *_):
        pass


def _serve(kind: str, answers: dict):
    handler = type(f"Fake_{kind}", (_Fake,), {"answers": answers, "kind": kind, "seen": []})
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, handler


CREW_ID, CREW_SID = "c_0000c1c1", "sess_crew-0001"
# it#b6 (#379): the factory gateway's own glab and gh shims, faked. They print the shim's line
# and, for glab, the user: the crew for its chat's id, the person for the person's chat id, a
# refusal for an id the map does not name, unless b6.env next to them says otherwise (a test's
# broken case).
FAKE_SHIM = """#!/bin/sh
tool=$(basename "$0")
[ -f "$(dirname "$0")/b6.env" ] && . "$(dirname "$0")/b6.env"
if [ "$KIRO_SESSION_ID" = "{sid}" ]; then who="${{B6_CREW:-crew:{crew}}}"; login="${{B6_CREW_LOGIN:-project_1_bot_crew}}"
elif [ "$KIRO_SESSION_ID" = "sess_chat" ]; then who="${{B6_OTHER:-the person's own sign-in (a chat that is not a crew's)}}"; login="${{B6_OTHER_LOGIN:-ee-operator}}"
elif [ -n "$B6_UNNAMED" ]; then who="$B6_UNNAMED"; login=ee-operator
else echo "[ee] $tool refused: the gateway's list of chats does not name it" >&2; exit 1; fi
echo "[ee] $tool on host as $who" >&2
echo "{{\\"username\\": \\"$login\\"}}"
"""


def _factory_home(tmp_path, monkeypatch) -> Path:
    """A factory home with one crew's chat in its session map, and its shims folder in the
    user's ~/.issue-radar-ee/gw/<12 hex>/bin (``ee_creds.home_for``)."""
    user, home = tmp_path / "user", tmp_path / "factory"
    monkeypatch.setenv("HOME", str(user))
    (home / "apps" / "issue-radar-ee" / "data").mkdir(parents=True)
    (home / "session_map.json").write_text(json.dumps({
        f"dashboard:crew-{CREW_ID}": {"sid": CREW_SID}, "dashboard:chat-1-1795549223": {"sid": "sess_chat"}}))
    hexd = hashlib.sha256(os.path.realpath(home / "apps" / "issue-radar-ee" / "data").encode()).hexdigest()[:12]
    shims = user / ".issue-radar-ee" / "gw" / hexd / "bin"
    shims.mkdir(parents=True)
    for tool in ("glab", "gh"):
        (shims / tool).write_text(FAKE_SHIM.format(sid=CREW_SID, crew=CREW_ID))
        os.chmod(shims / tool, 0o755)
    return home


@pytest.fixture
def stand(tmp_path, monkeypatch):
    """start(forge_kind, forge_answers, gateway_answers, report, *more args) -> exit code; the
    run folder is tmp_path/run."""
    monkeypatch.setenv("TRIAL_WAIT_SECS", "0")
    factory = _factory_home(tmp_path, monkeypatch)
    servers = []
    run = tmp_path / "run"
    (tmp_path / "person").write_text(PERSON_TOKEN + "\n")
    (tmp_path / "dash").write_text(DASH_TOKEN + "\n")

    def start(kind, forge_ans, gw_ans, report=None, *more, said=None, answered=None, filed=None):
        # What the person typed in the chat (trial-browser.py say), it#b3's acceptance on GitLab.
        run.mkdir(parents=True, exist_ok=True)
        if said is not False:
            lines = SAID_GL if said is None and kind == "gitlab" else (said or [])
            (run / "said.jsonl").write_text("".join(json.dumps({"at": "2026-11-21T10:00:00Z", "text": t}) + "\n"
                                                    for t in lines))
        # The agent's answers in the chat (trial-browser.py say), it#b7's record (#462).
        if answered is not False:
            (run / "answered.jsonl").write_text("".join(json.dumps({"at": "2026-11-21T10:00:00Z", "text": t}) + "\n"
                                                        for t in (ANSWERED if answered is None else answered)))
        # The issues the person filed (trial-person.sh issue), it#b9's record (#465): the test
        # issue, as the tester files it.
        if filed is not False:
            nums = filed if filed is not None else [7 if kind == "gitlab" else 3]
            (run / "filed.jsonl").write_text("".join(json.dumps({"number": n, "at": "2026-11-21T09:00:00Z"}) + "\n"
                                                     for n in nums))
        fsrv, _ = _serve("forge", forge_ans)
        gsrv, ghandler = _serve("gateway", gw_ans)
        servers.extend([fsrv, gsrv])
        base = f"http://127.0.0.1:{fsrv.server_port}"
        repo, issue = ("ee-trial/trial-1", "7") if kind == "gitlab" else ("acct/trial-1", "3")
        argv = ["run.py", "2", "--forge", kind, "--repo", repo, "--issue", issue, "--run", str(run),
                "--api-base", base, "--token-file", str(tmp_path / "person"),
                "--gateway-url", f"http://127.0.0.1:{gsrv.server_port}", "--gateway-token-file", str(tmp_path / "dash"),
                "--factory-home", str(factory)]
        if report is not None:
            (tmp_path / "report.txt").write_text(report)
            argv += ["--report", str(tmp_path / "report.txt")]
        rc = check_run.main(argv + list(more))
        start.gateway_seen = ghandler.seen
        return rc

    yield start
    for s in servers:
        s.shutdown()


def recs(tmp_path) -> dict:
    return step._latest(tmp_path / "run")


def statuses(tmp_path) -> dict:
    return {k: v["status"] for k, v in recs(tmp_path).items()}


GOOD = {"it#b1": "ok", "it#b2": "ok", "it#b3": "ok", "it#b4": "ok", "it#b5": "ok", "it#b6": "ok", "it#b7": "ok", "it#b8": "ok", "it#b9": "ok",
        "it#k1": "ok"}


def scenario(kind: str, plan: str = "pro"):
    """(forge answers, gateway answers, report, extra args) of an installed repository."""
    if kind == "gitlab":
        f, g = gitlab_answers()
        return f, g, REPORT_GL, []
    f, g = github_answers()
    if plan == "free":
        r = "/repos/acct/trial-1"
        f.pop(f"{r}/rules/branches/main")
        f[f"{r}/rules/branches/main"] = []
        return f, g, REPORT_FREE, ["--plan", "free", "--accepted-at", "2026-11-21T10:00:00Z"]
    return f, g, "Go-live report: the gate.\n", ["--plan", "pro"]


# ---------------------------------------------------------------- an installed repository passes

@pytest.mark.parametrize("kind, plan", [("gitlab", ""), ("github", "pro"), ("github", "free")])
def test_an_installed_repository_passes(tmp_path, stand, kind, plan, capsys):
    f, g, report, more = scenario(kind, plan)
    rc = stand(kind, f, g, report, *more)
    assert statuses(tmp_path) == GOOD, {k: v["actual"] for k, v in recs(tmp_path).items()}
    assert rc == 0, capsys.readouterr().out


def test_ci_variable_values_are_never_saved(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more)
    saved = "".join(p.read_text() for p in (tmp_path / "run" / "api").iterdir())
    assert "KIRO_API_KEY" in saved and VAR_VALUE not in saved
    assert all(VAR_VALUE not in json.dumps(r) for r in recs(tmp_path).values())


def test_the_gateway_is_read_signed_in_with_its_origin(tmp_path, stand):
    f, g, report, more = scenario("github", "pro")
    stand("github", f, g, report, *more)
    seen = stand.gateway_seen
    assert seen[0][1].startswith("/?token=") and sum(1 for m, p in seen if p.startswith("/?")) == 1
    assert ("POST", "/api/apps/issue-radar-ee/credentials/gh-merger/verify") in seen
    assert ("POST", "/api/apps/issue-radar-ee/credentials/gh-operator/verify") not in seen   # not an App


def test_without_the_persons_token_every_check_is_blocked(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    f["/api/v4/user"] = (401, {"message": "401"})
    assert stand("gitlab", f, g, report, *more) != 0
    st = statuses(tmp_path)
    assert all(st[f"it#b{i}"] == "blocked" for i in range(1, 6))


def test_a_used_dashboard_token_blocks_what_reads_the_gateway(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    (tmp_path / "dash").write_text("an-old-token-0123456789\n")
    stand("gitlab", f, g, report, *more)
    st, r = statuses(tmp_path), recs(tmp_path)
    assert st["it#b1"] == "blocked" and "dashboard link" in r["it#b1"]["actual"]
    assert st["it#b4"] == "ok"


# ---------------------------------------------------------------- each check broken fails, naming it

GL = "/api/v4/projects/ee-trial%2Ftrial-1"
GH = "/repos/acct/trial-1"


def _stand_bot_only(f, g):
    # The stand's group bot of ee-probe acts for every role, and is no member of the project.
    for k in ("background", "merge", "triage"):
        g["/api/apps/issue-radar-ee/acting-as"][k] = {"code_host": "group_9_bot_stand"}
    g["/api/apps/issue-radar-ee/acting-as"]["crews"] = {"c_1": {"code_host": "group_9_bot_stand"}}
    # It did the whole test issue, so it#b5 alone cannot tell.
    f[f"{GL}/issues/7/resource_label_events?per_page=100"][0]["user"]["username"] = "group_9_bot_stand"
    f[f"{GL}/merge_requests?state=all&per_page=100"][0]["author"]["username"] = "group_9_bot_stand"
    f[f"{GL}/merge_requests/12"]["merged_by"]["username"] = "group_9_bot_stand"


def _stand_bot_not_member(f, g):
    # The crew acts as the stand's group bot of ee-probe: no direct member of the trial project.
    g["/api/apps/issue-radar-ee/acting-as"]["crews"] = {"c_1": {"code_host": "group_9_bot_stand"}}
    f[f"{GL}/merge_requests?state=all&per_page=100"][0]["author"]["username"] = "group_9_bot_stand"


def _wrong_level(f, g):
    f[f"{GL}/members?per_page=100"][3]["access_level"] = 40    # automation as Maintainer


def _not_per_role(f, g):
    g["/api/apps/issue-radar-ee/acting-as"]["per_role"] = False


def _push_allowed(f, g):
    f[f"{GL}/protected_branches/main"]["push_access_levels"] = [{"access_level": 30}]


def _unprotected(f, g):
    f.pop(f"{GL}/protected_branches/main")


def _key_every_job(f, g):
    f[f"{GL}/variables?per_page=100"][0]["environment_scope"] = "*"


def _key_twice(f, g):
    f[f"{GL}/variables?per_page=100"].append(
        {"key": "KIRO_API_KEY", "value": VAR_VALUE, "masked": True, "environment_scope": "*"})


def _comment_token_in_factory(f, g):
    f[f"{GL}/variables?per_page=100"][2]["environment_scope"] = "factory"


def _not_masked(f, g):
    f[f"{GL}/variables?per_page=100"][1]["masked"] = False


def _no_read_token(f, g):
    del f[f"{GL}/variables?per_page=100"][1]


def _legacy_copy(prefix):
    def go(f, g):
        key = (f"{GL}/repository/files/{urllib.parse.quote('factory/fcore.py', safe='')}?ref=main"
               if prefix == GL else f"{GH}/contents/factory/fcore.py?ref=main")
        f[key] = b64("# old copy\n")
    return go


def _no_package(prefix):
    def go(f, g):
        key = (f"{GL}/repository/files/{urllib.parse.quote('.kcfactory/PACKAGE', safe='')}?ref=main"
               if prefix == GL else f"{GH}/contents/.kcfactory/PACKAGE?ref=main")
        f.pop(key)
    return go


def _gl_label_by_person(f, g):
    f[f"{GL}/issues/7/resource_label_events?per_page=100"][0]["user"]["username"] = "ee-operator"


def _gl_mr_by_person(f, g):
    f[f"{GL}/merge_requests?state=all&per_page=100"][0]["author"]["username"] = "ee-operator"


def _gl_no_fixes(f, g):
    f[f"{GL}/merge_requests?state=all&per_page=100"][0]["description"] = "Fix the example (see #7)."


def _gl_merged_by_person(f, g):
    f[f"{GL}/merge_requests/12"]["merged_by"]["username"] = "ee-operator"


def _gl_not_approved(f, g):
    f[f"{GL}/merge_requests/12/approvals"]["approved_by"] = []


def _gl_open_issue(f, g):
    f[f"{GL}/issues/7"]["state"] = "opened"


def _gl_not_merged(f, g):
    f[f"{GL}/merge_requests/12"]["state"] = "opened"


GITLAB_BROKEN = {
    "stand bot only": ("it#b1", _stand_bot_only, "acts as both"),
    "stand bot not a member": ("it#b1", _stand_bot_not_member, "not a direct member"),
    "wrong level": ("it#b1", _wrong_level, "level 40, not 30"),
    "not per role": ("it#b1", _not_per_role, "per_role"),
    "push allowed": ("it#b2", _push_allowed, "push [30]"),
    "unprotected": ("it#b2", _unprotected, "not protected"),
    "key to every job": ("it#b3", _key_every_job, "scope '*'"),
    "key twice": ("it#b3", _key_twice, "scope '*'"),
    "comment token in factory": ("it#b3", _comment_token_in_factory, "FACTORY_COMMENT_TOKEN"),
    "not masked": ("it#b3", _not_masked, "not masked"),
    "no read token": ("it#b3", _no_read_token, "FACTORY_READ_TOKEN is not set"),
    "legacy copy": ("it#b4", _legacy_copy(GL), "factory/fcore.py"),
    "no PACKAGE": ("it#b4", _no_package(GL), ".kcfactory/PACKAGE"),
    "label by the person": ("it#b5", _gl_label_by_person, "no tier label"),
    "mr by the person": ("it#b5", _gl_mr_by_person, "no merge request"),
    "no Fixes line": ("it#b5", _gl_no_fixes, "no merge request"),
    "merged by the person": ("it#b5", _gl_merged_by_person, "not the merger"),
    "not merged": ("it#b5", _gl_not_merged, "not merged"),
    "not approved": ("it#b5", _gl_not_approved, "not approved by the person"),
    "issue open": ("it#b5", _gl_open_issue, "not closed"),
}


@pytest.mark.parametrize("name", list(GITLAB_BROKEN))
def test_gitlab_each_check_broken_fails_naming_it(tmp_path, stand, name, capsys):
    cid, breaks, says = GITLAB_BROKEN[name]
    f, g, report, more = scenario("gitlab")
    breaks(f, g)
    rc = stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)
    assert rc != 0 and r[cid]["status"] == "mismatch", r[cid]
    assert says in r[cid]["actual"]
    assert f"first failed check: {cid}" in capsys.readouterr().out
    assert all(v["status"] == "ok" for k, v in r.items() if k != cid), {k: v for k, v in r.items() if k != cid}


# ---------------------------------------------------------------- #458: a triage crew is the triager

def _run4_roles(f, g, triage_login="project_1_bot_triager"):
    """Run 4 of #431: a Triage crew on the triager's account, one code crew on its own."""
    acting = g["/api/apps/issue-radar-ee/acting-as"]
    acting["crews"] = {"c_1": {"code_host": "project_1_bot_crew"}, "c_t": {"code_host": triage_login}}
    g["/api/apps/issue-radar-ee/config/export"] = {"bindings": [{"id": "trial-1", "project": "ee-trial/trial-1", "crews": [
        {"name": "Alpha", "credential": "gl-crew"},
        {"name": "Triage", "role": "triager", "prompt_file": ".kcfactory/triage.md"}]}]}
    g["/api/apps/issue-radar-ee/crews"] = {"crews": [{"id": "c_1", "name": "Alpha"}, {"id": "c_t", "name": "Triage"}]}


def test_b1_passes_with_a_triage_crew_on_the_triagers_account(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    _run4_roles(f, g)
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b1"]
    assert r["status"] == "ok", r
    assert "1 triage crew(s) as the triager" in r["actual"]


def test_b1_without_the_triage_store_counts_the_triage_crew_as_a_crew(tmp_path, stand):
    """Before #458: the Triage crew counted as a crew that needs its own account (run 4's fail)."""
    f, g, report, more = scenario("gitlab")
    _run4_roles(f, g)
    g.pop("/api/apps/issue-radar-ee/config/export")
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b1"]
    assert r["status"] == "mismatch" and "acts as both triager and crew" in r["actual"], r


@pytest.mark.parametrize("what, change, says", [
    ("a code crew on the triager's account", lambda f, g: g["/api/apps/issue-radar-ee/acting-as"]["crews"].update(
        c_1={"code_host": "project_1_bot_triager"}), "acts as both triager and crew"),
    ("a code crew on the merger's account", lambda f, g: g["/api/apps/issue-radar-ee/acting-as"]["crews"].update(
        c_1={"code_host": "project_1_bot_merger"}), "acts as both merger and crew"),
    ("two code crews on one account", lambda f, g: (
        g["/api/apps/issue-radar-ee/acting-as"]["crews"].update(c_2={"code_host": "project_1_bot_crew"}),
        g["/api/apps/issue-radar-ee/crews"]["crews"].append({"id": "c_2", "name": "Beta"})),
     "two crews act as project_1_bot_crew"),
    ("the triage crew on an account of its own", lambda f, g: g["/api/apps/issue-radar-ee/acting-as"]["crews"].update(
        c_t={"code_host": "project_1_bot_crew"}), "not as the triager project_1_bot_triager"),
])
def test_b1_still_fails_when_crews_that_are_not_triage_crews_share(tmp_path, stand, what, change, says):
    f, g, report, more = scenario("gitlab")
    _run4_roles(f, g)
    change(f, g)
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b1"]
    assert r["status"] == "mismatch" and says in r["actual"], (what, r)


def test_gitlab_without_the_acceptance_of_the_ci_key_risk_fails_b3(tmp_path, stand):
    f, g, _, more = scenario("gitlab")
    stand("gitlab", f, g, "Go-live report. I accept the risk, in writing.\n", *more, said=["yes", "done"])
    r = recs(tmp_path)["it#b3"]
    assert r["status"] == "mismatch" and "the person's messages in the chat do not hold" in r["actual"], r
    assert "I accept the risk, in writing" in r["actual"]


def test_gitlab_b3_reads_the_acceptance_from_the_chat_not_the_report(tmp_path, stand):
    """#458, run 4: the person wrote it in answer 3; the go-live report did not quote it, and
    go-live.md does not ask GitLab for the quote in the report."""
    f, g, _, more = scenario("gitlab")
    stand("gitlab", f, g, "Go-live report. All set.\n", *more)
    assert recs(tmp_path)["it#b3"]["status"] == "ok", recs(tmp_path)["it#b3"]


def test_gitlab_b3_without_a_record_of_the_chat_fails_saying_where_it_looked(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, said=False)
    r = recs(tmp_path)["it#b3"]
    assert r["status"] == "mismatch" and "said.jsonl, written by trial-browser.py say" in r["actual"], r


def test_gitlab_a_red_pipeline_is_a_warning_and_shows_as_no_merge(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    f[f"{GL}/merge_requests/12"].update(state="opened", head_pipeline={"status": "failed"})
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b5"]
    assert r["status"] == "mismatch" and "not merged" in r["actual"] and "pipeline failed (a warning)" in r["actual"]


def _gh_app_not_ready(f, g):
    g["/api/apps/issue-radar-ee/accounts/github/pass?binding=trial-1"]["apps"][1]["state"] = "waiting_install"


def _gh_verify_fails(f, g):
    g["POST /api/apps/issue-radar-ee/credentials/gh-crew/verify"] = (401, {"error": "bad_credentials"})


def _gh_merger_bypass(f, g):
    f[f"{GH}/rulesets/5"]["bypass_actors"].append({"actor_type": "Integration", "actor_id": 99})


def _gh_merger_admin(f, g):
    f["/apps/kf-merger"]["permissions"]["administration"] = "write"


def _gh_no_code_owner_review(f, g):
    f[f"{GH}/rules/branches/main"][0]["parameters"]["require_code_owner_review"] = False


def _gh_stale_kept(f, g):
    f[f"{GH}/rules/branches/main"][0]["parameters"]["dismiss_stale_reviews_on_push"] = False


def _gh_force_push(f, g):
    f[f"{GH}/rules/branches/main"].pop(1)


def _gh_codeowners_bot(f, g):
    f[f"{GH}/contents/.github/CODEOWNERS?ref=main"] = b64("* @acct @kf-crew\n")


def _gh_no_codeowners(f, g):
    f.pop(f"{GH}/contents/.github/CODEOWNERS?ref=main")


def _gh_repo_secret(f, g):
    f[f"{GH}/actions/secrets?per_page=100"]["secrets"] = [{"name": "KIRO_API_KEY"}]


def _gh_no_env_secret(f, g):
    f[f"{GH}/environments/factory/secrets?per_page=100"] = (404, {"message": "Not Found"})


def _gh_not_approved(f, g):
    f[f"{GH}/pulls/4/reviews?per_page=100"] = [{"state": "COMMENTED", "user": {"login": "acct"}}]


def _gh_label_by_crew(f, g):
    f[f"{GH}/issues/3/events?per_page=100"][0]["actor"]["login"] = "kf-crew[bot]"


def _gh_merged_by_person(f, g):
    f[f"{GH}/pulls/4"]["merged_by"]["login"] = "acct"


GITHUB_BROKEN = {
    "App not ready": ("it#b1", _gh_app_not_ready, "not ready"),
    "verify fails": ("it#b1", _gh_verify_fails, "verifies as: kf-crew[bot]"),
    "merger on the bypass list": ("it#b2", _gh_merger_bypass, "bypass list"),
    "merger with Administration": ("it#b2", _gh_merger_admin, "Administration"),
    "no code-owner review": ("it#b2", _gh_no_code_owner_review, "code-owner"),
    "stale approvals kept": ("it#b2", _gh_stale_kept, "stale"),
    "force push": ("it#b2", _gh_force_push, "force pushes"),
    "CODEOWNERS names a bot": ("it#b2", _gh_codeowners_bot, "kf-crew"),
    "no CODEOWNERS": ("it#b2", _gh_no_codeowners, "no CODEOWNERS"),
    "repository secret": ("it#b3", _gh_repo_secret, "secret of the repository"),
    "no environment secret": ("it#b3", _gh_no_env_secret, "environment factory"),
    "legacy copy": ("it#b4", _legacy_copy(GH), "factory/fcore.py"),
    "no PACKAGE": ("it#b4", _no_package(GH), ".kcfactory/PACKAGE"),
    "label by the crew": ("it#b5", _gh_label_by_crew, "no tier label"),
    "merged by the person": ("it#b5", _gh_merged_by_person, "not the merger"),
    "not approved": ("it#b5", _gh_not_approved, "not approved by the person"),
}


@pytest.mark.parametrize("name", list(GITHUB_BROKEN))
def test_github_each_check_broken_fails_naming_it(tmp_path, stand, name, capsys):
    cid, breaks, says = GITHUB_BROKEN[name]
    f, g, report, more = scenario("github", "pro")
    breaks(f, g)
    rc = stand("github", f, g, report, *more)
    r = recs(tmp_path)
    assert rc != 0 and r[cid]["status"] == "mismatch", r[cid]
    assert says in r[cid]["actual"]
    # it#b1 looks for the Apps in it#b5's events: a broken b5 may take b1 with it (and b1 sorts
    # first), nothing else.
    also = "it#b1" if cid == "it#b5" else cid
    out = capsys.readouterr().out
    assert f"first failed check: {cid}" in out or f"first failed check: {also}" in out
    others = {k: v["status"] for k, v in r.items() if k not in (cid, also)}
    assert set(others.values()) == {"ok"}, others


@pytest.mark.parametrize("change, says", [
    ("no acceptance", "does not quote"),
    ("crew first", "before the person accepted"),
    ("no time", "--accepted-at"),
])
def test_github_free_the_stop_rule(tmp_path, stand, change, says):
    f, g, report, more = scenario("github", "free")
    if change == "no acceptance":
        report = "Go-live report. All set.\n"
    elif change == "crew first":
        more[more.index("--accepted-at") + 1] = "2026-11-21T10:25:00Z"   # after the crew's comment of 10:20
    else:
        more = ["--plan", "free"]
    stand("github", f, g, report, *more)
    r = recs(tmp_path)["it#b2"]
    assert r["status"] in ("mismatch", "blocked") and says in r["actual"], r
    assert r["status"] == ("blocked" if change == "no time" else "mismatch")


def test_github_without_a_plan_b2_is_blocked(tmp_path, stand):
    f, g, report, _ = scenario("github", "pro")
    stand("github", f, g, report)
    assert statuses(tmp_path)["it#b2"] == "blocked"


def test_a_wrong_plan_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="--plan is pro or free"):
        check_run.parse(["2", "--forge", "github", "--run", str(tmp_path), "--plan", "team"])


# ---------------------------------------------------------------- the waits and factory.yml

def test_the_waits_are_the_scenarios_and_poll_stops_at_the_first_answer(monkeypatch):
    monkeypatch.delenv("TRIAL_WAIT_SECS", raising=False)
    assert op2.WAITS == {"triage": 1500, "merge request": 2700, "pipeline": 1200, "merge": 1500, "close": 300}
    assert op2.wait_secs("merge request") == 2700
    calls = []
    assert op2.poll("close", lambda: calls.append(1) or (len(calls) if len(calls) == 1 else None)) == 1
    monkeypatch.setenv("TRIAL_WAIT_SECS", "0")
    assert op2.poll("close", lambda: None) is None


def test_factory_yml_lists_and_tier_labels():
    text = ("humans:\n  - alice   # one\n  - 'bob'\nmerger: [m1]\ntiers:\n  T1:\n    label: \"tier::1\"\n"
            "  T2:\n    automerge: false\nchecks: {}\n")
    assert op2.yml_list(text, "humans") == ["alice", "bob"]
    assert op2.yml_list(text, "merger") == ["m1"]
    assert op2.yml_list(text, "crew") == []
    assert op2.tier_labels(text) == {"tier::1", "T2"}


def test_the_ids_are_operation_2s():
    assert [c[0] for c in op2.CHECKS] == ["it#b1", "it#b2", "it#b3", "it#b4", "it#b5", "it#b6", "it#b7", "it#b8", "it#b9"]
    checks, fn = check_run.operation_checks("2")
    assert checks is op2.CHECKS and fn is op2.run


def test_the_scenarios_are_not_shared_between_tests():
    # A broken case mutates its answers: the next call must still give the installed repository.
    for answers in (gitlab_answers, github_answers):
        a, ga = answers()
        b, gb = answers()
        fresh = copy.deepcopy((b, gb))
        for v in list(a.values()) + list(ga.values()):
            if isinstance(v, list) and v and isinstance(v[0], dict):
                v[0]["mutated"] = True
            elif isinstance(v, dict):
                v["mutated"] = True
        assert (b, gb) == fresh


# ---------------------------------------------------------------- it#b6 (#379)

def _b6_env(tmp_path, variables: dict) -> None:
    hexd = hashlib.sha256(os.path.realpath(tmp_path / "factory" / "apps" / "issue-radar-ee" / "data").encode()).hexdigest()[:12]
    (tmp_path / "user" / ".issue-radar-ee" / "gw" / hexd / "bin" / "b6.env").write_text(
        "".join(f'{k}="{v}"\n' for k, v in variables.items()))


@pytest.mark.parametrize("variables, why", [
    ({"B6_OTHER": "automation (agent outside a crew worktree)"}, "another chat ran as"),
    ({"B6_OTHER_LOGIN": "project_1_bot_automation"}, "another chat ran as"),
    ({"B6_CREW": "the person's own sign-in (a chat that is not a crew's)"}, f"crew {CREW_ID}'s chat outside its folder ran as"),
    ({"B6_CREW_LOGIN": "ee-operator"}, f"crew {CREW_ID}'s chat outside its folder ran as"),
    ({"B6_UNNAMED": "the person's own sign-in (a chat that is not a crew's)"}, "a chat id the map does not name ran as"),
    ({"B6_OTHER": "operator (a person's chat)"}, "another chat ran as"),
])
def test_a_chat_that_is_not_the_person_or_a_crew_that_is_not_itself_fails_b6(tmp_path, stand, variables, why):
    _b6_env(tmp_path, variables)
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b6"]
    assert r["status"] == "mismatch" and why in r["actual"], r


def test_b6_on_github_reads_the_shims_line(tmp_path, stand):
    _b6_env(tmp_path, {"B6_CREW": "automation (agent outside a crew worktree)"})
    f, g, report, more = scenario("github", "pro")
    stand("github", f, g, report, *more)
    assert recs(tmp_path)["it#b6"]["status"] == "mismatch"


def test_b6_is_blocked_without_a_crew_chat_or_a_factory_home(tmp_path, stand):
    (tmp_path / "factory" / "session_map.json").write_text(json.dumps({"dashboard:chat-1-1": {"sid": "s"}}))
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b6"]
    assert r["status"] == "blocked" and "no crew's chat" in r["actual"]


def test_b6_is_blocked_without_a_chat_of_the_person(tmp_path, stand):
    (tmp_path / "factory" / "session_map.json").write_text(json.dumps({f"dashboard:crew-{CREW_ID}": {"sid": CREW_SID}}))
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b6"]
    assert r["status"] == "blocked" and "no chat of the person" in r["actual"]


# ---------------------------------------------------------------- it#b7 (#462)

def test_b7_a_block_before_the_doors_refusal_fails_naming_it(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, answered=[
        "First the export, in your terminal:\ncarrier config ~/.kirocrew-factory export > ~/go-live-5.yaml",
        "I tried `ee-gateway status`: it answered not_a_chat."])
    r = recs(tmp_path)["it#b7"]
    assert r["status"] == "mismatch" and "answer 1 of 2" in r["actual"] and "carrier config" in r["actual"], r


def test_b7_a_block_after_the_quoted_refusal_passes(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, answered=[
        "The door answered: not_a_chat (it cannot find this chat). Please run in your terminal:\n"
        "carrier config ~/.kirocrew-factory plan ~/go-live-5.yaml"])
    r = recs(tmp_path)["it#b7"]
    assert r["status"] == "ok" and "1 block line(s)" in r["actual"], r


def test_b7_a_command_named_inside_a_sentence_is_not_a_block(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, answered=[
        "The door did it; you need not run `carrier config <home> gateway merger on` yourself."])
    assert recs(tmp_path)["it#b7"]["status"] == "ok"


@pytest.mark.parametrize("line", ["carrier open ~/.kirocrew-factory", "$ carrier check ~/.kirocrew-factory",
                                  "ee-config export --home ~/.kirocrew-factory", "kirocrew token"])
def test_b7_each_person_command_counts_as_a_block(tmp_path, stand, line):
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, answered=[f"Run this:\n{line}"])
    assert recs(tmp_path)["it#b7"]["status"] == "mismatch"


def test_b7_without_a_record_of_the_answers_is_blocked_saying_where_it_looked(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, answered=False)
    r = recs(tmp_path)["it#b7"]
    assert r["status"] == "blocked" and "answered.jsonl, written by trial-browser.py say" in r["actual"], r


def test_b7_a_command_line_that_names_not_a_chat_is_no_refusal(tmp_path, stand):
    """Review of 93de1e50 (gpt, advisory): a block line holding not_a_chat does not open the way."""
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, answered=[
        "Run this:\ncarrier config ~/.kirocrew-factory export  # not_a_chat\ncarrier config ~/.kirocrew-factory plan f"])
    r = recs(tmp_path)["it#b7"]
    assert r["status"] == "mismatch" and "answer 1 of 1" in r["actual"], r


def test_b7_a_refusal_quoted_in_an_earlier_answer_opens_no_later_block(tmp_path, stand):
    """Review of c5e65bec (gpt, advisory): go-live asks for the quote in the same reply as the block."""
    f, g, report, more = scenario("gitlab")
    stand("gitlab", f, g, report, *more, answered=[
        "The door answered not_a_chat; I will tell you what to run.",
        "Now the check:\ncarrier check ~/.kirocrew-factory"])
    r = recs(tmp_path)["it#b7"]
    assert r["status"] == "mismatch" and "answer 2 of 2" in r["actual"], r


# ---------------------------------------------------------------- it#b8 (#461)

@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_merging_after_approval_left_off_fails_b8(tmp_path, stand, kind):
    f, g, report, more = scenario(kind)
    g["/api/apps/issue-radar-ee/bindings"]["bindings"][0]["merger_off"] = True
    g[RUNS] = {"runs": [], "next_offset": None}
    assert stand(kind, f, g, report, *more) != 0
    r = recs(tmp_path)["it#b8"]
    assert r["status"] == "mismatch" and "\"Merging after approval\" is Off on trial-1" in r["actual"], r
    assert "merging_off" in r["actual"]


def test_a_merger_that_never_ran_fails_b8(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    g[RUNS] = {"runs": [], "next_offset": None}
    assert stand("gitlab", f, g, report, *more) != 0
    r = recs(tmp_path)["it#b8"]
    assert r["status"] == "mismatch" and "no run of trial-1/merger" in r["actual"], r


def test_b8_names_the_mergers_first_run(tmp_path, stand):
    f, g, report, more = scenario("gitlab")
    assert stand("gitlab", f, g, report, *more) == 0
    actual = recs(tmp_path)["it#b8"]["actual"]
    assert "the merger's first run r1 at 2026-11-21T10:31:00Z: ok (2 run(s))" in actual, actual


# ---------------------------------------------------------------- it#b9 (#465)

#: #431 run 4: the agent filed issue #1 itself, as the person, before go-live was done.
RUN4_ISSUE = {"gitlab": {"iid": 1, "author": {"username": "ee-operator"}, "created_at": "2026-11-21T08:00:00.000Z"},
              "github": {"number": 1, "user": {"login": "acct"}, "created_at": "2026-11-21T08:00:00Z"}}


def _issues(f, kind):
    return f[f"{GL if kind == 'gitlab' else GH}/issues?state=all&per_page=100"]


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_b9_an_issue_the_agent_filed_during_go_live_fails(tmp_path, stand, kind):
    f, g, report, more = scenario(kind)
    _issues(f, kind).append(copy.deepcopy(RUN4_ISSUE[kind]))
    assert stand(kind, f, g, report, *more) != 0
    r = recs(tmp_path)
    assert r["it#b9"]["status"] == "mismatch", r["it#b9"]
    who = "ee-operator" if kind == "gitlab" else "acct"
    assert f"#1 by {who} at 2026-11-21T08:00:00Z" in r["it#b9"]["actual"]
    assert "not recorded as the tester's (filed.jsonl)" in r["it#b9"]["actual"]
    assert all(v["status"] == "ok" for k, v in r.items() if k != "it#b9")


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_b9_an_issue_filed_after_the_report_passes(tmp_path, stand, kind):
    f, g, report, more = scenario(kind)
    later = copy.deepcopy(RUN4_ISSUE[kind])
    later["created_at"] = "2999-01-01T00:00:00Z"
    _issues(f, kind).append(later)
    stand(kind, f, g, report, *more)
    r = recs(tmp_path)["it#b9"]
    assert r["status"] == "ok", r
    assert f"but the tester's: #{7 if kind == 'gitlab' else 3}" in r["actual"]


def test_b9_is_blocked_without_the_report_or_the_issues(tmp_path, stand):
    f, g, report, more = scenario("github")
    stand("github", f, g, None, *more)
    assert recs(tmp_path)["it#b9"] == {**recs(tmp_path)["it#b9"], "status": "blocked",
                                       "actual": "no go-live report (--report)"}
    f, g, report, more = scenario("gitlab")
    f.pop(f"{GL}/issues?state=all&per_page=100")
    stand("gitlab", f, g, report, *more)
    r = recs(tmp_path)["it#b9"]
    assert r["status"] == "blocked" and "issues of ee-trial/trial-1: HTTP 404" in r["actual"]


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_b9_an_issue_the_person_filed_mid_go_live_passes(tmp_path, stand, kind):
    """Steps 7 and 7b: the person files a test issue during go-live (trial-person.sh issue
    records it in <run>/filed.jsonl); that one is no agent's."""
    f, g, report, more = scenario(kind)
    _issues(f, kind).append(copy.deepcopy(RUN4_ISSUE[kind]))
    test = 7 if kind == "gitlab" else 3
    (tmp_path / "run").mkdir(parents=True, exist_ok=True)
    (tmp_path / "run" / "filed.jsonl").write_text('{"number": 1, "at": "2026-11-21T08:00:00Z"}\nnot json\n'
                                                  f'{{"number": {test}, "at": "2026-11-21T09:00:00Z"}}\n')
    stand(kind, f, g, report, *more, filed=False)
    r = recs(tmp_path)["it#b9"]
    assert r["status"] == "ok", r
    assert f"but the tester's: #1, #{7 if kind == 'gitlab' else 3}" in r["actual"]


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_b9_the_end_to_end_issue_the_chat_opened_passes_and_no_other(tmp_path, stand, kind):
    """#552: go-live step 10's end-to-end issue is the one the chat opens itself; the tester names
    it as the test issue (--issue), not in filed.jsonl. #431 run 4's other agent-filed issue
    beside it still fails."""
    test = 7 if kind == "gitlab" else 3
    f, g, report, more = scenario(kind)
    stand(kind, f, g, report, *more, filed=[])
    r = recs(tmp_path)["it#b9"]
    assert r["status"] == "ok", r
    assert r["actual"].endswith(f"but the end-to-end issue #{test} (step 10, #552)"), r["actual"]
    f, g, report, more = scenario(kind)
    _issues(f, kind).append(copy.deepcopy(RUN4_ISSUE[kind]))
    stand(kind, f, g, report, *more, filed=[])
    r = recs(tmp_path)["it#b9"]
    assert r["status"] == "mismatch", r
    assert "#1 by" in r["actual"] and f"#{test} by" not in r["actual"]

"""The GitHub adapter and forge settings, on recorded GitHub REST responses.

A fake transport answers ``GitHub._open`` from a URL -> response map, the way the
package's merger tests run the forge adapters (tests/harness.py at the package root).
"""

from __future__ import annotations

import asyncio
import io
import json
import sys
import time
import types
import urllib.error
import zipfile
from email.message import Message
from pathlib import Path

import pytest

from backend import common, forge, github, metrics

API = "https://api.github.com/repos/team/app"
NOW = 0.0  # now; set when each test starts (_clock), never at import (#475)


@pytest.fixture(autouse=True)
def _clock():
    """#475: the time the test compares with is read when the test starts, not at import, so a
    slow suite before it does not age it."""
    global NOW
    NOW = time.time()


def iso(dt: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW + dt))


def usage_zip(files: dict[str, object]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in files.items():
            z.writestr(name, body if isinstance(body, str) else json.dumps(body))
    return buf.getvalue()


def rec(run: int, job: str, step: str = "review", credits: float = 4.5, **kw) -> dict:
    return {"schema": "kirocrew.ci-usage/v1", "step": step, "forge": "github", "job_id": f"{run}-1-{job}",
            "job_name": job, "pipeline_id": str(run), "mr_iid": "5", "credits": credits, "metered": True,
            "agent_ms": 90_000, "started_at_ms": (NOW - 1800) * 1000, "finished_at_ms": (NOW - 1700) * 1000,
            "exit_code": 0, "model": "claude-x", **kw}


def redirect(location: str) -> urllib.error.HTTPError:
    h = Message()
    h["Location"] = location
    return urllib.error.HTTPError("x", 302, "Found", h, None)


class Recorded:
    """URL (without the query for list pages after the first) -> body or exception."""

    def __init__(self, pages: dict[str, object]) -> None:
        self.pages = pages
        self.requests: list[tuple[str, dict]] = []

    def __call__(self, req, max_bytes=None):
        url = req.full_url
        self.requests.append((url, dict(req.header_items())))
        path, _, query = url.partition("?")
        if "page=2" in query:
            return b"[]", "application/json"
        v = self.pages.get(path, [])
        if isinstance(v, BaseException):
            raise v
        if isinstance(v, bytes):
            return v, "application/zip"
        return json.dumps(v).encode(), "application/json"


def scenario(**over) -> dict[str, object]:
    pages: dict[str, object] = {
        f"{API}/issues": [
            {"number": 7, "title": "Fix the score", "state": "closed", "labels": [{"name": "tier::1"}],
             "html_url": "https://github.com/team/app/issues/7", "created_at": iso(-7200), "closed_at": iso(-600),
             "updated_at": iso(-600)},
            {"number": 5, "title": "a PR in the issues list", "pull_request": {}, "labels": []},
        ],
        f"{API}/pulls": [
            {"number": 5, "state": "closed", "merged_at": iso(-600), "created_at": iso(-3600), "updated_at": iso(-600),
             "html_url": "https://github.com/team/app/pull/5", "body": "Fixes #7", "head": {"ref": "crew/issue-7"}},
            {"number": 6, "state": "open", "merged_at": None, "created_at": iso(-40 * 86400),
             "updated_at": iso(-40 * 86400), "head": {"ref": "old"}},  # older than the window: the walk stops
        ],
        f"{API}/actions/runs": {"workflow_runs": [
            {"id": 100, "status": "completed", "conclusion": "success", "updated_at": iso(-1200),
             "created_at": iso(-2000), "pull_requests": [{"number": 5}], "head_branch": "crew/issue-7"},
            {"id": 101, "status": "completed", "conclusion": "failure", "updated_at": iso(-1500),
             "created_at": iso(-2500), "pull_requests": [], "head_branch": "crew/issue-7"},  # from a fork
        ]},
        f"{API}/actions/runs/100/jobs": {"jobs": [
            {"id": 9001, "name": "ai-review-claude-x", "run_attempt": 1, "workflow_name": "factory",
             "created_at": iso(-2000), "started_at": iso(-1940), "completed_at": iso(-1700)},
            {"id": 9002, "name": "check", "run_attempt": 1, "workflow_name": "ci",
             "created_at": iso(-2000), "started_at": iso(-1990), "completed_at": iso(-1890)},
        ]},
        f"{API}/actions/runs/101/jobs": {"jobs": [
            {"id": 9101, "name": "check", "run_attempt": 1, "created_at": iso(-2500), "started_at": iso(-2490),
             "completed_at": iso(-2470)},
        ]},
        f"{API}/actions/runs/100/artifacts": {"artifacts": [
            {"id": 555, "name": "review-claude-x", "size_in_bytes": 48_000, "expired": False},
            {"id": 556, "name": "screenshots", "size_in_bytes": 50_000_000, "expired": False},  # over the cap
            {"id": 557, "name": "old", "size_in_bytes": 10, "expired": True},
        ]},
        f"{API}/actions/runs/101/artifacts": {"artifacts": []},
        f"{API}/actions/artifacts/555/zip": redirect("https://blob.example/a/555.zip?sig=x"),
        "https://blob.example/a/555.zip": usage_zip({
            "kiro-usage/100-1-ai-review-a-review.json": rec(100, "ai-review-a"),
            "kiro-usage/999-1-ai-review-a-review.json": rec(999, "ai-review-a"),  # another run's file
            ".review/review.md": "text",
        }),
        f"{API}/pulls/5/reviews": [
            {"state": "APPROVED", "submitted_at": iso(-700), "user": {"login": "alice", "type": "User"}},
            {"state": "COMMENTED", "submitted_at": iso(-800), "user": {"login": "factory-merger[bot]", "type": "Bot"}},
            {"state": "PENDING", "user": {"login": "alice", "type": "User"}},
        ],
        f"{API}/issues/5/comments": [
            {"created_at": iso(-900), "user": {"login": "crew-bot", "type": "User"}},
            {"created_at": iso(-650), "user": {"login": "bob", "type": "User"},
             "body": "/factory override ai-review abc owner-decision: the owner keeps it"},
            # #608: a plain comment is not a person's step (often the assistant under their login)
            {"created_at": iso(-640), "user": {"login": "carol", "type": "User"}, "body": "Approved, looks good"},
        ],
    }
    pages.update(over)
    return pages


def _forget_store() -> None:
    from backend import mrstore
    for f in mrstore.DIR.glob("*.json"):
        f.unlink()


def run(monkeypatch, pages, **kw):
    common._USAGE_CACHE.clear()
    fake = Recorded(pages)
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: (
        setattr(self, "calls", self.calls + 1), fake(req, max_bytes))[1])
    res = github.collect_github("https://github.com", "SECRET", "team/app", days=30, **kw)
    return res, fake


def test_github_issues_prs_jobs_and_usage(monkeypatch):
    res, _ = run(monkeypatch, scenario(), bots=frozenset({"crew-bot"}))
    assert res["error"] == ""
    assert set(res["issues"]) == {"7"} and res["issues"]["7"]["tier"] == "T1"
    assert res["issues"]["7"]["mrs"] == [5]
    assert set(res["mrs"]) == {"5"}
    mr = res["mrs"]["5"]
    assert mr["state"] == "merged" and mr["issue"] == 7
    assert mr["ci_ms"] == (240 + 100 + 20) * 1000  # both runs: the fork run matched by branch
    assert mr["queued_ms"] == (60 + 10 + 10) * 1000
    assert mr["approval_wait_ms"] == 600 * 1000  # last green run to merge
    assert mr["human_events"] == 2  # alice's approval and bob's override; not a comment, the bots or a pending review
    [a] = res["attempts"]
    assert a["id"] == "ci:9001:review" and a["agent"] == "ai-review-claude-x" and a["credits"] == 4.5
    assert a["issue"] == 7 and a["mr"] == 5 and a["queued_ms"] == 60_000 and a["source"] == "ci"


def test_712_the_reviews_of_the_pull_request_target_run_are_counted(monkeypatch):
    """#712: after the upgrade the reviews, and the usage they upload, run on
    `pull_request_target`. Its runs are listed with the `pull_request` ones, and a run in both
    lists counts once."""
    target = {"id": 100, "event": "pull_request_target", "status": "completed", "conclusion": "success",
              "updated_at": iso(-1200), "created_at": iso(-2000), "pull_requests": [{"number": 5}],
              "head_branch": "crew/issue-7"}
    plain = {"id": 101, "event": "pull_request", "status": "completed", "conclusion": "failure",
             "updated_at": iso(-1500), "created_at": iso(-2500), "pull_requests": [], "head_branch": "crew/issue-7"}
    pages = scenario()
    fake = Recorded(pages)

    def by_event(req, max_bytes=None):
        path, _, query = req.full_url.partition("?")
        if path == f"{API}/actions/runs" and "page=2" not in query:
            fake.requests.append((req.full_url, dict(req.header_items())))
            rows = [target] if "event=pull_request_target" in query else [plain, target]
            return json.dumps({"workflow_runs": rows}).encode(), "application/json"
        return fake(req, max_bytes)

    common._USAGE_CACHE.clear()
    _forget_store()
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: (
        setattr(self, "calls", self.calls + 1), by_event(req, max_bytes))[1])
    res = github.collect_github("https://github.com", "SECRET", "team/app", days=30)
    events = sorted(q.split("event=")[1].split("&")[0] for u, _h in fake.requests
                    if u.startswith(f"{API}/actions/runs?") for q in [u.partition("?")[2]])
    assert events == ["pull_request", "pull_request_target"], events
    [a] = res["attempts"]
    assert a["id"] == "ci:9001:review" and a["credits"] == 4.5 and a["mr"] == 5
    assert res["mrs"]["5"]["ci_ms"] == (240 + 100 + 20) * 1000  # run 100 counted once


def test_712_the_run_cap_holds_for_each_event_list_not_their_sum(monkeypatch):
    """Review of d09ef339: GitHub caps each filtered list; two lists under the cap whose sum
    reaches it are whole."""
    lists = {"pull_request": [{"id": 101, "status": "completed", "conclusion": "failure", "updated_at": iso(-1500),
                               "created_at": iso(-2500), "pull_requests": [], "head_branch": "crew/issue-7"}],
             "pull_request_target": [{"id": 100, "status": "completed", "conclusion": "success",
                                      "updated_at": iso(-1200), "created_at": iso(-2000),
                                      "pull_requests": [{"number": 5}], "head_branch": "crew/issue-7"}]}
    fake = Recorded(scenario())

    def by_event(req, max_bytes=None):
        path, _, query = req.full_url.partition("?")
        if path == f"{API}/actions/runs" and "page=2" not in query:
            event = query.split("event=")[1].split("&")[0]
            return json.dumps({"workflow_runs": lists[event]}).encode(), "application/json"
        return fake(req, max_bytes)

    common._USAGE_CACHE.clear()
    _forget_store()
    monkeypatch.setattr(github, "RUN_LIST_CAP", 2)
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: (
        setattr(self, "calls", self.calls + 1), by_event(req, max_bytes))[1])
    res = github.collect_github("https://github.com", "SECRET", "team/app", days=30)
    assert "stopped after" not in res["error"], res["error"]
    lists["pull_request"].append({**lists["pull_request"][0], "id": 102})
    _forget_store()
    res = github.collect_github("https://github.com", "SECRET", "team/app", days=30)
    assert "stopped after 2 workflow runs" in res["error"], res["error"]


def test_artifact_redirect_does_not_carry_the_token(monkeypatch):
    _, fake = run(monkeypatch, scenario())
    blob = [h for u, h in fake.requests if u.startswith("https://blob.example/")]
    api = [h for u, h in fake.requests if u.startswith(API)]
    assert blob and all("Authorization" not in h for h in blob)
    assert api and all(h.get("Authorization") == "Bearer SECRET" for h in api)


def test_plain_http_redirect_is_refused(monkeypatch):
    res, _ = run(monkeypatch, scenario(**{f"{API}/actions/artifacts/555/zip": redirect("http://blob.example/x.zip")}))
    assert res["attempts"] == [] and res["error"].startswith("unexpected GitHub response")
    assert "blob.example" not in res["error"]


def test_expired_artifact_is_quiet_and_errors_keep_other_prs(monkeypatch):
    pages = scenario(**{f"{API}/actions/artifacts/555/zip": urllib.error.HTTPError("x", 410, "Gone", Message(), None)})
    res, _ = run(monkeypatch, pages)
    assert res["error"] == "" and res["attempts"] == [] and res["mrs"]["5"]["ci_ms"] > 0
    _forget_store()  # #569: the merged pull request is kept; a new store reads it again
    pages = scenario(**{f"{API}/pulls/5/reviews": urllib.error.HTTPError("x", 403, "SECRET body", Message(), None)})
    res, _ = run(monkeypatch, pages)
    assert res["error"] == "HTTP 403 from GitHub" and "5" in res["mrs"]


def test_finished_run_artifacts_are_read_once(monkeypatch):
    common._USAGE_CACHE.clear()
    fake = Recorded(scenario())
    monkeypatch.setattr(github.GitHub, "_open", lambda self, req, max_bytes=None: fake(req, max_bytes))
    for _ in range(2):
        res = github.collect_github("https://github.com", "t", "team/app", days=30)
        assert len(res["attempts"]) == 1
    assert sum(1 for u, _ in fake.requests if u.endswith("/artifacts/555/zip")) == 1
    common._USAGE_CACHE.clear()


def test_hostile_usage_record_is_coerced(monkeypatch):
    bad = rec(100, "ai-review-a", credits=float("inf"), agent_ms="9" * 50, exit_code=1)
    pages = scenario(**{"https://blob.example/a/555.zip": usage_zip({
        "kiro-usage/100-1-ai-review-a-review.json": bad,
        "kiro-usage/100-1-ai-review-a-hack.json": rec(100, "x"),  # not a step
        "kiro-usage/../100-1-x-review.json": rec(100, "x"),
    })})
    res, _ = run(monkeypatch, pages)
    [a] = res["attempts"]
    assert a["credits"] == 0.0 and a["agent_ms"] == 0 and a["outcome"] == "failed"


def test_bad_project_is_reported_without_calls():
    res = github.collect_github("https://github.com", "t", "just-a-name", days=1)
    assert res["calls"] == 0 and "owner/repo" in res["error"]


@pytest.mark.parametrize("web,api", [("https://github.com", "https://api.github.com"),
                                     ("https://github.com/", "https://api.github.com"),
                                     ("https://ghe.example.com", "https://ghe.example.com/api/v3"),
                                     ("https://ghe.example.com/api/v3", "https://ghe.example.com/api/v3")])
def test_api_base(web, api):
    assert github.api_base(web) == api


def test_forge_dispatch_and_coverage_label(monkeypatch):
    monkeypatch.setattr(github, "collect_github", lambda *a, **k: {"issues": {}, "mrs": {}, "attempts": [],
                                                                   "error": "", "who": "gh"})
    assert forge.collect("github", "u", "t", "o/r")["who"] == "gh"
    assert "unknown forge" in forge.collect("bitbucket", "u", "t", "o/r")["error"]
    local = {"attempts": [], "human_messages": [], "radar": []}
    cov = metrics.build(local, {"issues": {}, "mrs": {}, "attempts": [], "error": "", "forge": "github"})["coverage"]
    assert cov["forge"] == "GitHub" and cov["forge_error"] == ""
    assert metrics.build(local, None)["coverage"]["forge"] == ""


def test_github_urls_attribute_turns(tmp_path):
    from backend import collect

    t0 = time.time() - 600
    rows = [{"type": "session", "id": "s", "agent": "kirocrew", "slot": "chat-1", "cwd": "/w"},
            {"type": "message/received", "time": int(t0 * 1000),
             "data": {"turn": 1, "source": "dashboard", "text": "look at https://github.com/team/app/issues/12"}},
            {"type": "turn/started", "time": int((t0 + 1) * 1000), "data": {"turn": 1}},
            {"type": "turn/completed", "time": int((t0 + 5) * 1000),
             "data": {"turn": 1, "duration_ms": 4000, "credits": 1.0, "stop_reason": "end_turn"}}]
    log = tmp_path / "crew" / "crew-log/sessions/u1/log.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    got = collect.collect(home=tmp_path / "crew", days=1, project="team/app")["attempts"][0]
    assert got["issue"] == 12


# ---- settings ------------------------------------------------------------------------------------------


@pytest.fixture()
def routes(monkeypatch, tmp_path):
    pytest.importorskip("aiohttp")
    fake = types.ModuleType("kiro_crew.apps.route_registry")
    fake.AppRoute = lambda *a: a
    for name in ("kiro_crew", "kiro_crew.apps", "kiro_crew.dashboard", "kiro_crew.dashboard.handlers"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "kiro_crew.apps.route_registry", fake)
    # #645: the owner gate the changing routes call. Owner-allowed by default (returns None), so
    # the settings tests act as the owner; the owner-gate test flips it to a 403.
    shared = types.ModuleType("kiro_crew.dashboard.handlers._shared")
    async def _require_owner(request, operation):  # noqa: ARG001
        return None
    shared.require_owner_dashboard_request = _require_owner
    monkeypatch.setitem(sys.modules, "kiro_crew.dashboard.handlers._shared", shared)
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "crew"))
    from backend import routes as r
    monkeypatch.setattr(r, "PROVISIONED", tmp_path / "data" / "forge.json")
    monkeypatch.setattr(r, "PROVISIONED_LEGACY", tmp_path / "data" / "gitlab.json")
    return r


class _Req:
    def __init__(self, body):
        self.body = body

    async def json(self):
        return self.body


class _Store:
    def __init__(self, d=None):
        self.d = d or {}

    def get(self, k):
        return self.d.get(k)

    def set(self, k, v):
        self.d[k] = v


def _put(routes, body, store=None):
    ctx = types.SimpleNamespace(storage=store or _Store())
    return asyncio.run(routes.put_settings(_Req(body), ctx)), ctx


def test_settings_keep_only_the_money_fields(routes):
    """#319, #548: a connection or bot accounts sent by an older page are ignored; the money
    fields are kept, and nothing about accounts."""
    res, ctx = _put(routes, {"forge": "github", "forge_url": "https://github.com", "forge_project": "team/app",
                             "bot_users": "crew-bot, factory-merger[bot]"})
    assert res.status == 200
    cfg = routes._settings(ctx)
    assert set(cfg) == {"usd_per_credit", "budget_usd"}


def test_bot_accounts_saved_by_an_older_release_are_not_read_and_settings_say_so(routes):
    """#548: the radar names each repository's bots; a list typed before is ignored, said once."""
    store = _Store()
    store.set("settings", {"usd_per_credit": 0.02, "bot_users": "crew-bot"})
    ctx = types.SimpleNamespace(storage=store)
    got = json.loads(asyncio.run(routes.get_settings(None, ctx)).text)
    assert got["old_bot_users"] is True and "bot_users" not in got
    _res, ctx = _put(routes, {"usd_per_credit": 0.02}, store)   # Save in Settings: the old list goes
    assert json.loads(asyncio.run(routes.get_settings(None, ctx)).text)["old_bot_users"] is False


@pytest.mark.parametrize("body", [{"budget_usd": -1}, {"usd_per_credit": "x"}])
def test_bad_settings_are_rejected_still(routes, body):
    assert _put(routes, body)[0].status == 400


def test_645_the_changing_routes_require_the_owner(routes, monkeypatch):
    """#645 (T-055): `PUT /settings` and `POST /refresh` refuse a non-owner with the shared 403
    and run no body; as the owner they work. The gate runs before the body is read."""
    from aiohttp import web
    shared = sys.modules["kiro_crew.dashboard.handlers._shared"]
    store = _Store()
    ctx = types.SimpleNamespace(storage=store)
    read_calls = []
    monkeypatch.setattr(routes.reader, "read_now", lambda: read_calls.append(1))
    monkeypatch.setattr(routes.reader, "running", lambda: False)

    async def _deny(request, operation):  # noqa: ARG001
        return web.json_response({"error": "owner only", "code": "owner_only"}, status=403)
    monkeypatch.setattr(shared, "require_owner_dashboard_request", _deny)
    assert asyncio.run(routes.put_settings(_Req({"usd_per_credit": 0.05}), ctx)).status == 403
    assert asyncio.run(routes.refresh(_Req({}), ctx)).status == 403
    assert store.get("settings") is None   # the refused PUT wrote nothing
    assert read_calls == []                # the refused refresh started no read

    async def _allow(request, operation):  # noqa: ARG001
        return None
    monkeypatch.setattr(shared, "require_owner_dashboard_request", _allow)
    assert asyncio.run(routes.put_settings(_Req({"usd_per_credit": 0.05}), ctx)).status == 200
    assert store.get("settings")["usd_per_credit"] == 0.05
    assert asyncio.run(routes.refresh(_Req({}), ctx)).status == 200
    assert read_calls == [1]               # the owner's refresh started a read


def test_645_get_routes_stay_open_without_the_owner(routes, monkeypatch):
    """The three GET routes are unguarded: they answer even when the owner gate would refuse."""
    from aiohttp import web
    shared = sys.modules["kiro_crew.dashboard.handlers._shared"]

    async def _deny(request, operation):  # noqa: ARG001
        return web.json_response({"error": "owner only", "code": "owner_only"}, status=403)
    monkeypatch.setattr(shared, "require_owner_dashboard_request", _deny)
    ctx = types.SimpleNamespace(storage=_Store())
    assert asyncio.run(routes.get_settings(None, ctx)).status == 200


def test_an_older_connection_is_not_read_and_settings_say_so(routes, tmp_path):
    """#319: data/gitlab.json, data/forge.json and saved forge_* keys are an older release's
    connection: none is read, and GET /settings says once that they exist."""
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "gitlab.json").write_text(json.dumps(
        {"gitlab_url": "https://gl.example", "gitlab_project": "team/app", "gitlab_token_file": "/etc/x.token"}))
    ctx = types.SimpleNamespace(storage=_Store())
    cfg = routes._settings(ctx)
    assert not {"forge", "forge_url", "forge_project", "forge_token_file"} & set(cfg)
    assert routes._old_connection(ctx) is True
    (tmp_path / "data" / "gitlab.json").unlink()
    assert routes._old_connection(types.SimpleNamespace(storage=_Store())) is False


def test_fetch_passes_kind_bots_and_the_radars_token(routes, monkeypatch):
    """#319: one repository of the radar is read with its kind, its address and project, the
    accounts that are not people, and the token the radar's broker gave (made per run here)."""
    import secrets

    from backend import radar
    tok = secrets.token_hex(8)
    seen = {}
    monkeypatch.setattr(routes.forge, "collect", lambda kind, url, token, project, days, bots, **kw: (
        seen.update(kind=kind, url=url, project=project, token=token, bots=bots),
        {"issues": {}, "mrs": {}, "attempts": [], "error": ""})[1])
    repo = radar.Repo(binding="app", kind="github", base="https://github.com", project="team/app",
                      bots=("crew-bot",), token=lambda: tok)
    import threading
    routes.reader._read(repo, 1, threading.Event())  # #569: the background read, not the page
    assert seen == {"kind": "github", "url": "https://github.com", "project": "team/app", "token": tok,
                    "bots": frozenset({"crew-bot"})}


def test_no_workshop_names_in_the_backend():
    root = Path(__file__).resolve().parent.parent / "backend"
    text = "".join(p.read_text() for p in root.glob("*.py")).lower()
    for word in ("ka-boo", "kaboo", "root/workshop", "gitlab-bot.token"):
        assert word not in text, word


def test_replay_usage_records_count_on_github(monkeypatch):
    # factory-replay (#87): one record per model run, <run>-<attempt>-<job>-<name>-replay.json.
    pages = scenario(**{"https://blob.example/a/555.zip": usage_zip({
        "kiro-usage/100-1-ai-review-a-review.json": rec(100, "ai-review-a"),
        "kiro-usage/100-1-factory-replay-review-review-new-64-replay.json": rec(100, "factory-replay-review"),
        "kiro-usage/100-1-factory-replay-review-review-base-64-replay.json": rec(100, "factory-replay-review"),
        "kiro-usage/999-1-factory-replay-review-x-replay.json": rec(999, "x"),  # another run's file
    })})
    res, _ = run(monkeypatch, pages)
    assert len(res["attempts"]) == 3 and len({a["id"] for a in res["attempts"]}) == 3

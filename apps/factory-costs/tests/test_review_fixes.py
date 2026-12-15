"""Regression tests for the review findings (attribution, waiting time, GitLab, settings)."""

from __future__ import annotations

import http.server
import json
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from backend import collect, gitlab, metrics

T0 = 0.0  # one hour ago; set when each test starts (_clock), never at import (#475)


@pytest.fixture(autouse=True)
def _clock():
    """#475: the time the test compares with is read when the test starts, not at import, so a
    slow suite before it does not age it."""
    global T0
    T0 = time.time() - 3600


def _w(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def _ev(typ: str, dt: float, **data) -> dict:
    return {"type": typ, "time": int((T0 + dt) * 1000), "data": data}


def _header(slot: str = "crew-c1") -> dict:
    return {"type": "session", "id": "s", "agent": "kirocrew", "slot": slot, "cwd": "/w"}


def _turn(n: int, dt: float, credits: float = 1.0, **kw) -> list[dict]:
    return [_ev("turn/started", dt, turn=n), _ev("turn/completed", dt + 10, turn=n, duration_ms=10000,
                                                   credits=credits, stop_reason="end_turn", **kw)]


def _radar(dt: float, number: int, phase: str, **kw) -> dict:
    return _ev("radar/recorded", dt, number=number, phase=phase, **kw)


def _collect(tmp_path: Path, logs: dict[str, list[dict]], **kw) -> dict:
    home = tmp_path / "crew"
    for unit, rows in logs.items():
        _w(home / "crew-log/sessions" / unit / "log.jsonl", rows)
    return collect.collect(home=home, days=1, **kw)


def test_crew_holding_two_items_attributes_to_the_active_one(tmp_path):
    rows = [_header(), _radar(0, 7, "awaiting-ci", pr_number=3), _radar(5, 9, "implementing"),
            _radar(20, 7, "resolved"), *_turn(1, 30)]
    got = _collect(tmp_path, {"u1": rows})["attempts"]
    assert got[0]["issue"] == 9 and got[0]["stage"] == "Implement"


def test_waiting_item_does_not_steal_turns_from_the_worked_one(tmp_path):
    rows = [_header(), _radar(0, 9, "implementing"), _radar(5, 7, "awaiting-ci"), *_turn(1, 30)]
    assert _collect(tmp_path, {"u1": rows})["attempts"][0]["issue"] == 9


def test_preempted_is_terminal(tmp_path):
    rows = [_header(), _radar(0, 7, "implementing"), _radar(5, 7, "preempted"), *_turn(1, 30)]
    got = _collect(tmp_path, {"u1": rows})["attempts"][0]
    # A crew holding nothing after the preemption is idle: the turn is patrol, not #7's.
    assert got["issue"] is None and got["attribution"] == "patrol" and got["stage"] == "Patrol"


def test_tags_carry_over_to_the_next_log_of_the_slot(tmp_path):
    first = [_header(), _radar(0, 7, "implementing"), *_turn(1, 10)]
    second = [_header(), *_turn(1, 100)]
    got = _collect(tmp_path, {"zz-old": first, "aa-new": second})["attempts"]
    assert [a["issue"] for a in got] == [7, 7]


def test_ledger_updates_merge_and_read_pr(tmp_path):
    rows = [{**_header("chat-1")},
            _ev("ledger/recorded", 0, artifacts={"issue": "11", "stage": "Design"}),
            _ev("ledger/recorded", 5, artifacts={"pr": "5"}), *_turn(1, 10)]
    got = _collect(tmp_path, {"u1": rows})["attempts"][0]
    assert (got["issue"], got["mr"], got["stage"]) == (11, 5, "Design")


def test_foreign_issue_urls_do_not_claim_a_chat(tmp_path):
    rows = [_header("chat-1"),
            _ev("message/received", 0, turn=1, source="dashboard",
                text="see https://github.com/other/repo/issues/4242"), *_turn(1, 1)]
    got = _collect(tmp_path, {"u1": rows}, project="team/app")["attempts"][0]
    assert got["issue"] is None


def test_nan_credits_are_unmetered_not_nan(tmp_path):
    rows = [_header("chat-1"), _ev("turn/completed", 10, turn=1, duration_ms="x", credits=float("nan"))]
    got = _collect(tmp_path, {"u1": rows})["attempts"][0]
    assert got["metered"] is False and got["credits"] == 0.0 and got["agent_ms"] == 0


def test_rerun_turns_get_distinct_ids(tmp_path):
    rows = [_header("chat-1"), *_turn(1, 0), _ev("turn/started", 20, turn=1, attempt=2),
            _ev("turn/completed", 30, turn=1, duration_ms=1, credits=1.0)]
    ids = [a["id"] for a in _collect(tmp_path, {"u1": rows})["attempts"]]
    assert len(set(ids)) == 2


def _radar_rows(*evs):
    return [{"issue": n, "phase": p, "ts": T0 + dt} for n, p, dt in evs]


def test_same_phase_rows_extend_the_span():
    spans = metrics._radar_intervals(_radar_rows((7, "awaiting-ci", 0), (7, "awaiting-ci", 600),
                                                 (7, "resolved", 1200)), now=T0 + 3000)
    assert spans["7"] == [("awaiting-ci", T0, T0 + 1200)]  # #319: keyed as metrics.key_of


def test_approval_wait_is_not_counted_twice():
    collected = {"attempts": [{"id": "a", "ts": T0, "end": T0 + 10, "source": "session", "slot": "crew-c1",
                               "agent": "", "model": "m", "credits": 1.0, "metered": True, "agent_ms": 10,
                               "outcome": "end_turn", "issue": 7, "mr": 3, "stage": "", "attribution": "radar",
                               "human": False}],
                 "radar": _radar_rows((7, "awaiting-merge", 0), (7, "resolved", 1200)), "human_messages": []}
    gl = {"issues": {"7": {"mrs": [3], "tier": "T1", "state": "closed"}},
          "mrs": {"3": {"iid": 3, "issue": 7, "merged": T0 + 1200, "approval_wait_ms": 1_200_000}},
          "attempts": []}
    row = next(r for r in metrics.build(collected, gl, window_days=1)["issues"] if r["issue"] == 7)
    assert abs(row["waiting_ms"] - 1_200_000) < 1000


def test_mr_only_turns_land_on_the_mr_issue():
    a = {"id": "a", "ts": T0, "end": T0 + 10, "source": "session", "slot": "chat-1", "agent": "", "model": "m",
         "credits": 2.0, "metered": True, "agent_ms": 10, "outcome": "end_turn", "issue": None, "mr": 3,
         "stage": "", "attribution": "ledger", "human": False}
    gl = {"issues": {}, "mrs": {"3": {"iid": 3, "issue": 7}}, "attempts": []}
    rows = metrics.build({"attempts": [a]}, gl, window_days=1)["issues"]
    assert rows[0]["issue"] == 7


def test_local_days_today_and_filled_buckets():
    # A fixed instant, 05:00 UTC (19:00 in Kiritimati): with the clock, the attempt a minute
    # earlier fell on yesterday in Kiritimati whenever the test ran in the minute after 10:00 UTC.
    now = 1792990800.0
    a = {"id": "a", "ts": now - 60, "end": now - 50, "source": "session", "slot": "chat-1", "agent": "",
         "model": "m", "credits": 5.0, "metered": True, "agent_ms": 10, "outcome": "end_turn", "issue": None,
         "mr": None, "stage": "", "attribution": "none", "human": False}
    m = metrics.build({"attempts": [a]}, window_days=7, tz="Pacific/Kiritimati", budget_usd=3, now=now)
    assert len(m["daily"]["stage"]) in (7, 8) and m["kpis"]["today_credits"] == 5.0
    assert m["burn"]["step_s"] == 86400 and sum(p["credits"] for p in m["burn"]["points"]) == 5.0
    assert m["budget_usd"] == 3 and m["tz"] == "Pacific/Kiritimati"
    hourly = metrics.build({"attempts": [a]}, window_days=1, now=now)["burn"]
    # #647: one hour a bucket from local midnight (UTC here) to now, every bucket present.
    midnight = now // 86400 * 86400
    assert hourly["step_s"] == 3600 and [p["t"] for p in hourly["points"]] == \
        list(range(int(midnight), int(now) + 1, 3600))


# ---- GitLab ---------------------------------------------------------------------------------------------


class _FakeGL(gitlab.GitLab):
    """REST-shaped pages; merge_requests and usage_records assemble what GraphQL and
    the artifact archive would return from the old per-path keys."""

    def __init__(self, pages: dict[str, object]) -> None:
        super().__init__("http://gl", "t", "p")
        self.pages = pages

    def _get(self, path, **params):
        self.calls += 1
        v = self.pages.get(path, [])
        if isinstance(v, BaseException):
            raise v
        return v if params.get("page", 1) == 1 else []

    def merge_requests(self, since_iso):
        out = []
        for mr in self._get("/merge_requests"):
            iid = mr["iid"]
            pipes = self.pages.get(f"/merge_requests/{iid}/pipelines", [])
            out.append({**mr, "notes": self.pages.get(f"/merge_requests/{iid}/notes", []),
                        "pipelines": pipes if not isinstance(pipes, list) else
                        [{**p, "jobs": self.pages.get(f"/pipelines/{p['id']}/jobs", [])} for p in pipes]})
        return out

    def usage_records(self, job_id):
        out = []
        for step in gitlab._STEPS:
            v = self.pages.get(f"/jobs/{job_id}/artifacts/kiro-usage/{job_id}-{step}.json")
            if isinstance(v, BaseException):
                raise v
            if isinstance(v, dict):
                out.append({**v, "_step": step})
        return out


def _run_fake(monkeypatch, pages):
    monkeypatch.setattr(gitlab, "GitLab", lambda *a, **k: _FakeGL(pages))
    return gitlab.collect_gitlab("http://gl", "t", "p", days=1)


def test_system_notes_and_duplicate_jobs(monkeypatch):
    job = {"id": 55, "duration": 60, "artifacts": []}
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    pages = {
        "/merge_requests": [{"iid": 1, "source_branch": "crew/c/issue-7"}, {"iid": 2, "description": "Closes #7"}],
        "/merge_requests/1/pipelines": [{"id": 10}], "/merge_requests/2/pipelines": [{"id": 10}],
        "/pipelines/10/jobs": [job],
        "/merge_requests/1/notes": [{"system": True, "author": {"username": "alice"}},
                                    # #608: a person's approval counts; their plain comment does not
                                    {"system": True, "author": {"username": "alice"}, "created_at": now_iso,
                                     "body": "approved this merge request"},
                                    {"author": {"username": "alice"}, "created_at": now_iso, "body": "LGTM"},
                                    {"author": {"username": "project_12_bot_ab"}, "created_at": now_iso}],
    }
    res = _run_fake(monkeypatch, pages)
    assert res["mrs"]["1"]["human_events"] == 1
    assert res["mrs"]["1"]["ci_ms"] + res["mrs"]["2"]["ci_ms"] == 60_000


def test_one_failing_mr_keeps_the_others(monkeypatch):
    pages = {"/merge_requests": [{"iid": 1}, {"iid": 2}], "/merge_requests/1/pipelines": [{"id": 9}],
             "/pipelines/9/jobs": [None]}  # a malformed job node
    res = _run_fake(monkeypatch, pages)
    assert set(res["mrs"]) == {"1", "2"} and res["error"].startswith("unexpected GitLab response")


def test_one_failing_artifact_keeps_the_others(monkeypatch):
    rec = {"schema": "kirocrew.ci-usage/v1", "credits": 2.0, "metered": True, "finished_at_ms": time.time() * 1000}
    jobs = [{"id": i, "name": "ai-review", "artifacts": [{"file_type": "archive", "size": "48000"}]} for i in (1, 2, 3)]
    pages = {"/merge_requests": [{"iid": 1}], "/merge_requests/1/pipelines": [{"id": 9}], "/pipelines/9/jobs": jobs,
             "/jobs/1/artifacts/kiro-usage/1-review.json": rec,
             "/jobs/2/artifacts/kiro-usage/2-review.json": TimeoutError("timed out"),
             "/jobs/3/artifacts/kiro-usage/3-fix.json": rec}
    res = _run_fake(monkeypatch, pages)
    assert sorted(a["id"] for a in res["attempts"]) == ["ci:1:review", "ci:3:fix"]
    assert res["error"].startswith("cannot reach GitLab")


def test_finished_job_artifacts_are_read_once(monkeypatch):
    gitlab._USAGE_CACHE.clear()
    rec = {"schema": "kirocrew.ci-usage/v1", "credits": 2.0, "metered": True, "finished_at_ms": time.time() * 1000}
    job = {"id": 77, "name": "ai-review", "finished_at": "2026-10-20T10:00:00Z",
           "artifacts": [{"file_type": "archive", "size": "48000"}]}
    pages = {"/merge_requests": [{"iid": 1}], "/merge_requests/1/pipelines": [{"id": 9}], "/pipelines/9/jobs": [job],
             "/jobs/77/artifacts/kiro-usage/77-review.json": rec}
    reads = []
    orig = _FakeGL.usage_records
    monkeypatch.setattr(_FakeGL, "usage_records", lambda self, j: (reads.append(j), orig(self, j))[1])
    first, second = _run_fake(monkeypatch, pages), _run_fake(monkeypatch, pages)
    assert reads == [77] and len(first["attempts"]) == len(second["attempts"]) == 1
    gitlab._USAGE_CACHE.clear()


def test_usage_records_read_one_archive(monkeypatch):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("kiro-usage/42-review.json", json.dumps({"schema": "kirocrew.ci-usage/v1", "credits": 3}))
        z.writestr("kiro-usage/42-fix.json", "not json")
        z.writestr("kiro-usage/99-agent.json", json.dumps({"schema": "x"}))  # another job's file
        z.writestr("review.md", "text")
    calls = []
    gl = gitlab.GitLab("http://gl", "t", "p")
    monkeypatch.setattr(gl, "_open", lambda req, max_bytes=None: (calls.append(req.full_url), (buf.getvalue(), ""))[1])
    recs = gl.usage_records(42)
    assert calls == ["http://gl/api/v4/projects/p/jobs/42/artifacts"]
    assert recs == [{"schema": "kirocrew.ci-usage/v1", "credits": 3, "_step": "review"}]


def test_graphql_mr_is_read_in_rest_names(monkeypatch):
    node = {"iid": "4", "state": "merged", "mergedAt": "2026-10-20T10:00:00Z", "sourceBranch": "crew/issue-7",
            "notes": {"nodes": [{"system": False, "createdAt": "2026-10-20T09:00:00Z", "author": {"username": "root"},
                                 "body": "/factory override ai-review abc infra-failure: job 1 never ran"}]},
            "pipelines": {"nodes": [{"id": "gid://gitlab/Ci::Pipeline/9", "status": "SUCCESS",
                                     "updatedAt": "2026-10-20T09:30:00Z",
                                     "jobs": {"nodes": [{"id": "gid://gitlab/Ci::Build/55", "name": "ai-review-m", "duration": 60,
                                                         "queuedDuration": 1.5, "stage": {"name": "check"},
                                                         "artifacts": {"nodes": [{"fileType": "ARCHIVE",
                                                                                  "size": "48000"}]}}]}}]}}
    gl = gitlab.GitLab("http://gl", "t", "team/app")
    monkeypatch.setattr(gl, "_graphql", lambda q, v: {"project": {"mergeRequests": {"nodes": [node]}}})
    mrs, issues = {}, {}
    usage = gitlab._read_mr(gl.merge_requests("x")[0], issues, mrs, set())
    m = mrs["4"]
    assert m["issue"] == 7 and m["ci_ms"] == 60_000 and m["queued_ms"] == 1500 and m["human_events"] == 1
    assert m["approval_wait_ms"] == 30 * 60_000
    assert [j["id"] for j, _i, _m in usage] == [55]


def test_a_child_pipeline_s_jobs_are_the_merge_request_s(monkeypatch):
    # #134: a planned pipeline runs its checks and the replay in child pipelines.
    job = lambda i, d: {"id": f"gid://gitlab/Ci::Build/{i}", "name": "ai-review-m", "duration": d,  # noqa: E731
                        "stage": {"name": "test"},
                        "artifacts": {"nodes": [{"fileType": "ARCHIVE", "size": "10"}]}}
    node = {"iid": "5", "state": "opened", "sourceBranch": "crew/issue-8", "notes": {"nodes": []},
            "pipelines": {"nodes": [{"id": "gid://gitlab/Ci::Pipeline/9", "status": "SUCCESS",
                                     "jobs": {"nodes": [job(55, 10)]},
                                     "downstream": {"nodes": [{"jobs": {"nodes": [job(56, 20), job(57, 30)]}}]}}]}}
    gl = gitlab.GitLab("http://gl", "t", "team/app")
    monkeypatch.setattr(gl, "_graphql", lambda q, v: {"project": {"mergeRequests": {"nodes": [node]}}})
    mrs = {}
    usage = gitlab._read_mr(gl.merge_requests("x")[0], {}, mrs, set())
    assert mrs["5"]["ci_ms"] == 60_000 and sorted(j["id"] for j, _i, _m in usage) == [55, 56, 57]


def test_graphql_errors_are_not_echoed(monkeypatch):
    gl = gitlab.GitLab("http://gl", "t", "team/app")
    monkeypatch.setattr(gl, "_open", lambda req, max_bytes=None: (b'{"errors": [{"message": "SECRET"}]}', ""))
    with pytest.raises(gitlab.GraphQLError) as exc:
        gl.merge_requests("x")
    assert "SECRET" not in gitlab.safe_error(exc.value)


def test_window_cuts_one_fetch():
    now = time.time()
    res = {"issues": {"1": {"updated": now - 3600}, "2": {"updated": now - 10 * 86400}},
           "mrs": {"1": {"updated": now - 3600, "human_ts": [now - 3600, now - 5 * 86400, None]},
                   "2": {"updated": now - 10 * 86400, "human_ts": [now - 10 * 86400]}},
           "attempts": [], "error": ""}
    day = gitlab.window(res, now - 86400)
    assert set(day["issues"]) == {"1"} and set(day["mrs"]) == {"1"} and day["mrs"]["1"]["human_events"] == 2
    month = gitlab.window(res, now - 30 * 86400)
    assert set(month["mrs"]) == {"1", "2"} and month["mrs"]["1"]["human_events"] == 3
    assert res["mrs"]["1"].get("human_events") is None  # the cached result is not modified


def test_hostile_ci_artifact_is_coerced(monkeypatch):
    job = {"id": 5, "name": "ai-review-m", "artifacts": [{"file_type": "archive"}]}
    rec = {"schema": "kirocrew.ci-usage/v1", "credits": 1e999, "started_at_ms": "x", "finished_at_ms": 1e12,
           "agent_ms": [1], "metered": True}
    pages = {"/merge_requests": [{"iid": 1}], "/merge_requests/1/pipelines": [{"id": 9}],
             "/pipelines/9/jobs": [job], "/jobs/5/artifacts/kiro-usage/5-review.json": rec}
    a = _run_fake(monkeypatch, pages)["attempts"][0]
    assert a["credits"] == 0.0 and a["agent_ms"] == 0 and a["ts"] == a["end"] == 1e9
    json.dumps(a, allow_nan=False)


def test_errors_never_echo_contents():
    msg = gitlab.safe_error(ValueError("Invalid header value b'-----BEGIN KEY-----\\nabc'"))
    assert "BEGIN" not in msg


def test_redirects_are_not_followed():
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append((self.server.server_port, self.headers.get("PRIVATE-TOKEN")))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{other.server_port}/x")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    other = http.server.HTTPServer(("127.0.0.1", 0), H)
    for s in (srv, other):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        res = gitlab.collect_gitlab(f"http://127.0.0.1:{srv.server_port}", "SECRET", "p", days=1)
    finally:
        srv.shutdown()
        other.shutdown()
    assert all(port == srv.server_port for port, _ in seen)
    assert res["error"] == "HTTP 302 from GitLab"


# ---- routes (settings and token file policy) -------------------------------------------------------------


@pytest.fixture()
def routes(monkeypatch, tmp_path):
    pytest.importorskip("aiohttp")
    fake = types.ModuleType("kiro_crew.apps.route_registry")
    fake.AppRoute = lambda *a: a
    for name in ("kiro_crew", "kiro_crew.apps", "kiro_crew.dashboard", "kiro_crew.dashboard.handlers"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "kiro_crew.apps.route_registry", fake)
    # #645: the owner gate the changing routes call; owner-allowed by default here.
    shared = types.ModuleType("kiro_crew.dashboard.handlers._shared")
    async def _require_owner(request, operation):  # noqa: ARG001
        return None
    shared.require_owner_dashboard_request = _require_owner
    monkeypatch.setitem(sys.modules, "kiro_crew.dashboard.handlers._shared", shared)
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "crew"))
    from backend import routes as r
    return r


def test_no_token_file_is_read_any_more(routes):
    """#319: the token comes from the radar's credential broker; the app reads no token file."""
    assert not hasattr(routes, "_read_token") and not hasattr(routes, "token_path_allowed")


class _Req:
    def __init__(self, body):
        self.body = body

    async def json(self):
        return self.body


class _Store:
    def __init__(self):
        self.d = {}

    def get(self, k):
        return self.d.get(k)

    def set(self, k, v):
        self.d[k] = v


@pytest.mark.parametrize("body", [{"usd_per_credit": 10 ** 400}, {"usd_per_credit": "nan"},
                                  {"budget_usd": -1}])
def test_bad_settings_are_rejected(routes, body):
    import asyncio

    ctx = types.SimpleNamespace(storage=_Store())
    res = asyncio.run(routes.put_settings(_Req(body), ctx))
    assert res.status == 400


def test_budget_setting_round_trips(routes):
    import asyncio

    ctx = types.SimpleNamespace(storage=_Store())
    res = asyncio.run(routes.put_settings(_Req({"budget_usd": "12.5", "gitlab_project": "team/app"}), ctx))
    assert res.status == 200 and routes._settings(ctx)["budget_usd"] == 12.5


def test_approval_counts_as_human_and_tier_labels(monkeypatch):
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    pages = {
        "/issues": [{"iid": 7, "labels": ["tier::2"], "created_at": now_iso},
                    {"iid": 8, "labels": ["crew: needs human", "T3"], "created_at": now_iso},
                    {"iid": 9, "labels": ["deploy-failed"], "created_at": now_iso}],
        "/merge_requests": [{"iid": 1, "description": "Closes #7"}],
        "/merge_requests/1/notes": [
            {"system": True, "body": "approved this merge request", "author": {"username": "root"},
             "created_at": now_iso},
            {"system": True, "body": "added 1 commit", "author": {"username": "root"}, "created_at": now_iso},
            {"system": True, "body": "approved this merge request", "author": {"username": "kirocrew-bot"},
             "created_at": now_iso},
        ],
    }
    res = _run_fake(monkeypatch, pages)
    assert res["mrs"]["1"]["human_events"] == 1  # the person's approval, not the bot's or "added a commit"
    assert {k: v["tier"] for k, v in res["issues"].items()} == {"7": "T2", "8": "T3", "9": ""}


def test_radar_count_follows_the_window():
    now = time.time()
    radar = [{"issue": 1, "phase": "implement", "ts": now - 3600},
             {"issue": 1, "phase": "awaiting-ci", "ts": now - 3 * 86400}]  # read for spans, outside a 24 h window
    m = metrics.build({"attempts": [], "radar": radar}, window_days=1, now=now)
    assert m["coverage"]["radar_events"] == 1
    assert metrics.build({"attempts": [], "radar": radar}, window_days=7, now=now)["coverage"]["radar_events"] == 2


def test_week_window_is_seven_calendar_days():
    from datetime import datetime, timezone
    now = datetime(2026, 10, 20, 15, 0, tzinfo=timezone.utc).timestamp()
    start = metrics.window_start(7, now, "UTC")
    assert start == datetime(2026, 10, 14, tzinfo=timezone.utc).timestamp()
    # #647: one day is today since local midnight, not the last 24 hours.
    assert metrics.window_start(1, now, "UTC") == datetime(2026, 10, 20, tzinfo=timezone.utc).timestamp()
    m = metrics.build({"attempts": [], "radar": []}, window_days=7, tz="UTC", now=now)
    assert len(m["burn"]["points"]) == 7


def test_day_cuts_every_panel_to_one_calendar_day():
    from datetime import datetime, timezone
    now = datetime(2026, 10, 20, 15, 0, tzinfo=timezone.utc).timestamp()
    at = lambda d, h: datetime(2026, 10, d, h, tzinfo=timezone.utc).timestamp()  # noqa: E731
    row = lambda d, c: {"ts": at(d, 10) - 60, "end": at(d, 10), "credits": c, "metered": True,  # noqa: E731
                        "source": "chat", "stage": "", "model": "m", "issue": None, "outcome": "ok",
                        "agent_ms": 1000, "slot": ""}
    collected = {"attempts": [row(18, 100.0), row(19, 5.0), row(20, 3.0)], "radar": [],
                 "human_messages": [{"ts": at(18, 11), "issue": None}, {"ts": at(20, 11), "issue": None}]}
    m = metrics.build(collected, window_days=7, tz="UTC", now=now, day="2026-10-18")
    assert m["kpis"]["credits"] == 100.0
    assert m["kpis"]["human_interventions"] == 1
    assert m["day"] == "2026-10-18" and m["window_days"] == 7
    assert m["until"] == datetime(2026, 10, 19, tzinfo=timezone.utc).timestamp()
    assert metrics.build(collected, window_days=7, tz="UTC", now=now)["kpis"]["credits"] == 108.0


def test_replay_records_count_each_run_and_stay_bound_to_their_job(monkeypatch):
    # factory-replay (#87) writes one record per model run: <job>-<name>-replay.json.
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("kiro-usage/42-review-base-64-replay.json", json.dumps({"credits": 2}))
        z.writestr("kiro-usage/42-review-new-64-try2-replay.json", json.dumps({"credits": 5}))
        z.writestr("kiro-usage/99-triage-1-replay.json", json.dumps({"credits": 7}))  # another job's
        z.writestr("kiro-usage/42-x-review.json", json.dumps({"credits": 9}))  # only replay names a run
    gl = gitlab.GitLab("http://gl", "t", "p")
    monkeypatch.setattr(gl, "_open", lambda req, max_bytes=None: (buf.getvalue(), ""))
    recs = gl.usage_records(42)
    assert sorted(r["credits"] for r in recs) == [2, 5] and {r["_step"] for r in recs} == {"replay"}
    from backend import common
    ids = {common.ci_attempt(r, {"id": 42, "name": "factory-replay-review"}, None, 1)["id"] for r in recs}
    assert len(ids) == 2


def test_tier_5_is_a_tier():
    from backend import common
    assert common.tier_of(["factory", "tier::5"]) == "T5" and common.tier_of(["tier::6"]) == ""

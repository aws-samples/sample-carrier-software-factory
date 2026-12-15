"""#307: when the code host cannot be read, the page says nothing that is not known.

The collector that read nothing returns ``unread`` and the ``cause``; the summary then shows
every number that needs the code host as unknown (None), counts the finished tasks from the
crews' own records, and marks no row a runaway. When the code host is read, nothing changes.
"""

from __future__ import annotations

import io
import sys
import types
import urllib.error

import pytest

from backend import common, github, gitlab, metrics

NOW = 1792990800.0
DAY = 86400


def _att(i: int, credits: float, **kw):
    a = {"id": f"a{i}-{credits}", "ts": NOW - 600, "end": NOW - 500, "source": "session", "slot": "crew-c_11111111",
         "agent": "", "model": "m", "credits": credits, "metered": True, "agent_ms": 10, "outcome": "end_turn",
         "issue": i, "mr": None, "stage": "", "attribution": "issue", "human": False}
    a.update(kw)
    return a


def _http(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("http://gl/api/v4/x", code, "x", {}, io.BytesIO(b""))  # type: ignore[arg-type]


# --- the cause, from what the first read raised --------------------------------------------------

@pytest.mark.parametrize("exc, cause", [
    (_http(302), "sign_in"), (_http(303), "sign_in"), (_http(307), "sign_in"), (_http(301), "other"),
    (_http(308), "other"), (_http(401), "token"), (_http(403), "token"),
    (_http(404), "not_found"), (_http(500), "other"), (common.Deadline(), "timeout"),
    (TimeoutError("timed out"), "timeout"), (urllib.error.URLError(TimeoutError("timed out")), "timeout"),
    (urllib.error.URLError("Name or service not known"), "other"), (ValueError("x"), "other"),
])
def test_the_cause_of_a_failed_first_read(exc, cause):
    assert common.error_cause(exc) == cause


@pytest.mark.parametrize("code, cause", [(302, "sign_in"), (401, "token"), (404, "not_found")])
def test_gitlab_that_answers_nothing_is_unread_with_its_cause(monkeypatch, code, cause):
    def refuse(self, req, max_bytes=None):
        raise _http(code)
    monkeypatch.setattr(gitlab.GitLab, "_open", refuse)
    res = gitlab.collect_gitlab("http://gl", "t", "team/app", days=30)
    assert res["unread"] is True and res["cause"] == cause
    assert res["issues"] == {} and res["mrs"] == {} and res["attempts"] == []
    assert res["error"] == f"HTTP {code} from GitLab"


def test_a_deadline_with_nothing_read_does_not_say_partial(monkeypatch):
    def slow(self, req, max_bytes=None):
        raise common.Deadline()
    monkeypatch.setattr(gitlab.GitLab, "_open", slow)
    res = gitlab.collect_gitlab("http://gl", "t", "team/app", days=30)
    assert res["unread"] is True and res["cause"] == "timeout"
    assert res["error"] == f"no answer within {int(common.DEADLINE_S)} s" and "partial" not in res["error"]


def test_an_empty_issue_list_then_a_failure_is_partial_not_unread(monkeypatch):
    """The code host answered (no issue in the window), then failed: that is a partial read."""
    calls = []

    def first_empty(self, req, max_bytes=None):
        calls.append(req.full_url)
        if len(calls) == 1:
            return b"[]", ""
        raise _http(500)
    monkeypatch.setattr(gitlab.GitLab, "_open", first_empty)
    monkeypatch.setattr(gitlab.GitLab, "merge_requests", lambda self, since: (_ for _ in ()).throw(_http(500)))
    res = gitlab.collect_gitlab("http://gl", "t", "team/app", days=30)
    assert not res.get("unread") and res["error"] == "HTTP 500 from GitLab"


def test_github_that_answers_nothing_is_unread_with_its_cause(monkeypatch):
    def refuse(self, req, max_bytes=None):
        raise _http(401)
    monkeypatch.setattr(github.GitHub, "_open", refuse)
    res = github.collect_github("https://api.github.com", "t", "team/app", days=30)
    assert res["unread"] is True and res["cause"] == "token"


def test_a_token_the_radar_cannot_give_is_unread_with_its_own_cause(tmp_path, monkeypatch):
    pytest.importorskip("aiohttp")
    fake = types.ModuleType("kiro_crew.apps.route_registry")
    fake.AppRoute = lambda *a, **k: None  # type: ignore[attr-defined]
    for name in ("kiro_crew", "kiro_crew.apps"):
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "kiro_crew.apps.route_registry", fake)
    from backend import radar, routes

    def refuse():
        raise RuntimeError("credential_unreadable: not readable")

    repo = radar.Repo(binding="b1", kind="gitlab", base="http://gl", project="team/app", token=refuse)
    import threading
    res = routes.reader._read(repo, 30, threading.Event())  # #569: the background read
    assert res["unread"] is True and res["cause"] == "radar"   # #319: the radar's reason
    assert res["error"].startswith("the radar cannot give its read account's token")


# --- the summary of an unread code host ----------------------------------------------------------

def _rows(n: int = 6):
    """Six issues worked, one of them far above the rest: a runaway when the tiers are known."""
    return [_att(i, 50.0 if i == 1 else 2.0) for i in range(1, n + 1)]


def _radar():
    return [{"issue": 1, "phase": "implementing", "ts": NOW - 2 * DAY},
            {"issue": 1, "phase": "resolved", "ts": NOW - DAY},
            {"issue": 2, "phase": "resolved", "ts": NOW - DAY},
            {"issue": 2, "phase": "resolved", "ts": NOW - 3600},      # one issue, counted once
            {"issue": 3, "phase": "skipped", "ts": NOW - DAY},        # passed on, not finished
            {"issue": 4, "phase": "resolved", "ts": NOW - 40 * DAY}]  # before the window


def test_an_unread_code_host_leaves_every_number_it_would_give_unknown():
    unread = common.unread("HTTP 302 from GitLab", "sign_in")
    s = metrics.build({"attempts": _rows(), "radar": _radar()}, {**unread, "forge": "gitlab"},
                      window_days=30, now=NOW)
    k, cov = s["kpis"], s["coverage"]
    assert cov["forge_unread"] is True and cov["forge_cause"] == "sign_in" and cov["forge"] == "GitLab"
    assert k["merged_mrs"] is None and k["usd_per_merged_mr"] is None
    assert k["resolved_by_crews"] == 2
    assert k["issues"] == 6
    assert not any(r["runaway"] for r in s["issues"])
    assert all(r["ci_ms"] is None and r["lead_ms"] is None and r["tier"] == "" and r["state"] == ""
               for r in s["issues"] if r["issue"] is not None)
    assert all(r["waiting_ms"] is None for r in s["issues"] if r["issue"] is not None)


def test_an_unread_code_host_keeps_the_wait_the_crew_recorded():
    """The crew's own awaiting-merge span is the approval wait; it needs no code host."""
    radar = [{"issue": 1, "phase": "awaiting-merge", "ts": NOW - 4000}, {"issue": 1, "phase": "resolved", "ts": NOW - 400}]
    s = metrics.build({"attempts": _rows(), "radar": radar}, {**common.unread("HTTP 302 from GitLab", "sign_in"),
                      "forge": "gitlab"}, window_days=30, now=NOW)
    waits = {r["issue"]: r["waiting_ms"] for r in s["issues"] if r["issue"] is not None}
    assert waits[1] == 3600 * 1000 and waits[2] is None


def test_a_read_code_host_changes_nothing():
    read = {"issues": {}, "mrs": {}, "attempts": [], "error": "", "forge": "gitlab"}
    s = metrics.build({"attempts": _rows(), "radar": _radar()}, read, window_days=30, now=NOW)
    k, cov = s["kpis"], s["coverage"]
    assert cov["forge_unread"] is False and cov["forge_cause"] == ""
    assert k["merged_mrs"] == 0 and k["usd_per_merged_mr"] is None
    assert [r["issue"] for r in s["issues"] if r["runaway"]] == [1]
    assert all(r["ci_ms"] == 0 for r in s["issues"] if r["issue"] is not None)


def test_a_partial_read_is_not_unread():
    """Some of it was read (the merge requests stopped part way): the numbers it gave stand."""
    partial = {"issues": {"1": common.issue_row("a", "opened", ["tier::2"], "http://gl/i/1", None, None, None)},
               "mrs": {}, "attempts": [], "error": "stopped after 60 s, showing partial data", "forge": "gitlab"}
    s = metrics.build({"attempts": _rows(), "radar": _radar()}, partial, window_days=30, now=NOW)
    assert s["coverage"]["forge_unread"] is False and s["kpis"]["merged_mrs"] == 0

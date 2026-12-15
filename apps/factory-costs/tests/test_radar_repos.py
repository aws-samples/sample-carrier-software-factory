"""#319: Factory Costs has no connection of its own; it reads the repositories the radar serves.

The radar's module (``kirocrew_ee.issue_radar.backend.ee_costs_read``) is stood in for by a fake
that serves two repositories on two code host entries. No token is written in this file: the
fake makes one per run.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import time
import types

import pytest

from test_github import _Req, _Store, routes  # noqa: F401 - the fixture

from backend import radar

T0 = 0.0  # one hour ago; set when each test starts (_clock), never at import (#475)


@pytest.fixture(autouse=True)
def _clock():
    """#475: the time the test compares with is read when the test starts, not at import, so a
    slow suite before it does not age it."""
    global T0
    T0 = time.time() - 3600


class _Radar:
    """The radar's ee_costs_read, as this gateway's radar would answer."""

    def __init__(self, repos, broken=""):
        self.repos, self.broken = repos, broken
        self.tokens = {r["binding"]: secrets.token_hex(8) for r in repos}
        self.asked = []

    def problem(self):
        return self.broken

    def repositories(self):
        return [dict(r) for r in self.repos]

    def read_token(self, binding):
        self.asked.append(binding)
        return self.tokens[binding]


TWO = [
    {"binding": "calc", "kind": "gitlab", "host": "gitlab.corp.example", "base": "https://gitlab.corp.example",
     "project": "team/calc", "via": "http://127.0.0.1:9000", "crews": ["c1"], "reason": ""},
    {"binding": "app", "kind": "github", "host": "github.com", "base": "https://github.com",
     "project": "org/app", "via": "", "crews": ["c2"], "reason": ""},
]


def _attempt(slot, issue, credits=1.0):
    return {"id": f"{slot}-{issue}", "ts": T0, "end": T0 + 10, "source": "session", "slot": slot, "agent": "",
            "model": "m", "credits": credits, "metered": True, "agent_ms": 10, "outcome": "end_turn",
            "issue": issue, "mr": None, "stage": "", "attribution": "radar", "human": False}


def _local():
    """The local collection, built when a test asks for it, after _clock has set T0 (#475)."""
    return {"attempts": [_attempt("crew-c1", 7, 2.0), _attempt("crew-c2", 7, 3.0), _attempt("chat-1", None, 1.0)],
            "radar": [{"issue": 7, "phase": "awaiting-ci", "ts": T0, "slot": "crew-c1"}],
            "human_messages": []}


@pytest.fixture()
def wired(routes, monkeypatch):  # noqa: F811
    """routes with the fake radar, the local collection above and a fake code host read."""
    calls = []

    def fake_collect(kind, base, token, project, days=30, bots=frozenset(), **kw):
        calls.append({"kind": kind, "base": base, "project": project, "token": token})
        return {"issues": {"7": {"title": f"task of {project}", "state": "opened", "tier": "T1",
                                 "url": f"{base}/{project}/issues/7", "mrs": [], "updated": T0 + 100}},
                "mrs": {}, "attempts": [], "error": "", "calls": 1}

    monkeypatch.setattr(routes.forge, "collect", fake_collect)
    monkeypatch.setattr(routes.collect, "collect", lambda days=30, project="": _local())
    return routes, calls


def _use(monkeypatch, fake):
    monkeypatch.setattr(radar, "_module", lambda: fake)


def _summary(routes, query=None, store=None, read=True):  # noqa: F811
    if read:
        # #569: the gateway's background read runs one round before the page asks.
        import threading
        routes.reader._round(threading.Event())
    req = types.SimpleNamespace(query={"days": "7", **(query or {})})
    ctx = types.SimpleNamespace(storage=store or _Store())
    res = asyncio.run(routes.summary(req, ctx))
    return json.loads(res.text)


def test_two_repositories_each_read_through_its_own_entry(wired, monkeypatch):
    routes, calls = wired
    fake = _Radar(TWO)
    _use(monkeypatch, fake)
    out = _summary(routes)
    assert sorted((c["kind"], c["base"], c["project"]) for c in calls) == [
        ("github", "https://github.com", "org/app"), ("gitlab", "https://gitlab.corp.example", "team/calc")]
    assert {c["project"]: c["token"] for c in calls} == {"team/calc": fake.tokens["calc"], "org/app": fake.tokens["app"]}
    rows = {(r["repo"], r["issue"]): r for r in out["issues"] if r["issue"] is not None}
    assert rows[("calc", 7)]["title"] == "task of team/calc" and rows[("calc", 7)]["credits"] == 2.0
    assert rows[("app", 7)]["title"] == "task of org/app" and rows[("app", 7)]["credits"] == 3.0
    assert out["kpis"]["credits"] == 6.0   # the totals cover both, and the chat's turn
    assert sorted(r["binding"] for r in out["coverage"]["repos"]) == ["app", "calc"]


def test_a_repository_the_radar_cannot_read_carries_its_reason_and_the_other_is_whole(wired, monkeypatch):
    routes, calls = wired
    repos = [dict(TWO[0]), {**TWO[1], "reason": "the radar has no read account for this repository"}]
    _use(monkeypatch, _Radar(repos))
    out = _summary(routes)
    assert [c["project"] for c in calls] == ["team/calc"]
    by = {r["binding"]: r for r in out["coverage"]["repos"]}
    assert by["app"]["unread"] and by["app"]["error"] == "the radar has no read account for this repository"
    assert not by["calc"]["unread"] and by["calc"]["error"] == ""
    rows = {(r["repo"], r["issue"]): r for r in out["issues"] if r["issue"] is not None}
    assert rows[("calc", 7)]["title"] == "task of team/calc"
    assert rows[("app", 7)]["title"] == "" and rows[("app", 7)]["ci_ms"] is None   # #307: unknown, not zero


def test_a_repository_without_the_radars_app_account_links_its_row(wired, monkeypatch):
    """#517: the radar's sentence and the address of the repository's app-account row reach
    the page; an address that is not one of the radar's own pages is dropped."""
    routes, _calls = wired
    link = "/apps/issue-radar-ee?setup=app-account&repo=org/app"
    reason = "This gateway has no app account for org/app: Factory Costs and the app's background reads do not work"
    _use(monkeypatch, _Radar([dict(TWO[0]), {**TWO[1], "reason": reason, "fix": link}]))
    by = {r["binding"]: r for r in _summary(routes)["coverage"]["repos"]}
    assert (by["app"]["error"], by["app"]["fix"]) == (reason, link) and by["calc"]["fix"] == ""
    _use(monkeypatch, _Radar([dict(TWO[0]), {**TWO[1], "reason": reason, "fix": "https://evil.example/x"}]))
    by = {r["binding"]: r for r in _summary(routes)["coverage"]["repos"]}
    assert by["app"]["fix"] == ""


def test_one_repository_without_the_radars_app_account_gives_the_page_its_link(wired, monkeypatch):
    """#517: one repository, unread for this reason: the page's own banner gets the link."""
    routes, _calls = wired
    link = "/apps/issue-radar-ee?setup=app-account&repo=team/calc"
    _use(monkeypatch, _Radar([{**TWO[0], "reason": "no app account", "fix": link}]))
    cov = _summary(routes)["coverage"]
    assert cov["forge_unread"] and cov["forge_cause"] == "radar" and cov["forge_fix"] == link


def test_every_repository_without_the_radars_app_account_keeps_each_link(wired, monkeypatch):
    """#517, review of !548: with several repositories all unread for this reason, each keeps
    its own link, and a page cut to one repository keeps the others' links in the picker."""
    routes, _calls = wired
    links = {r["binding"]: f"/apps/issue-radar-ee?setup=app-account&repo={r['project']}" for r in TWO}
    _use(monkeypatch, _Radar([{**r, "reason": "no app account", "fix": links[r["binding"]]} for r in TWO]))
    out = _summary(routes)
    assert {r["binding"]: r["fix"] for r in out["coverage"]["repos"]} == links
    assert out["coverage"]["forge_unread"] and out["coverage"]["forge_fix"] == ""  # two places: no single one
    _use(monkeypatch, _Radar([{**TWO[0], "reason": "no app account", "fix": links["calc"]}, dict(TWO[1])]))
    cut = _summary(routes, {"repo": "app"})
    assert {r["binding"]: r["fix"] for r in cut["coverage"]["repos"]}["calc"] == links["calc"]


def test_a_token_the_radar_cannot_give_is_that_repositorys_reason(wired, monkeypatch):
    routes, calls = wired
    fake = _Radar(TWO)

    def refuse(binding):
        if binding == "app":
            raise RuntimeError("credential_unreadable: the token file is not the gateway user's")
        return fake.tokens[binding]

    fake.read_token = refuse
    _use(monkeypatch, fake)
    out = _summary(routes)
    by = {r["binding"]: r for r in out["coverage"]["repos"]}
    assert by["app"]["unread"] and "the token file is not the gateway user's" in by["app"]["error"]
    assert [c["project"] for c in calls] == ["team/calc"]


def test_the_page_can_be_cut_to_one_repository(wired, monkeypatch):
    routes, _calls = wired
    _use(monkeypatch, _Radar(TWO))
    out = _summary(routes, {"repo": "calc"})
    rows = [r for r in out["issues"] if r["issue"] is not None]
    assert [(r["issue"], r["title"]) for r in rows] == [(7, "task of team/calc")]
    assert out["kpis"]["credits"] == 2.0   # that repository's crews' runs only
    assert out["coverage"]["repo"] == "calc"


def test_with_one_repository_the_page_is_as_before(wired, monkeypatch):
    routes, calls = wired
    _use(monkeypatch, _Radar([TWO[0]]))
    out = _summary(routes)
    rows = [r for r in out["issues"] if r["issue"] is not None]
    assert [(r["issue"], r["repo"], r["title"]) for r in rows] == [(7, None, "task of team/calc")]
    assert [c["project"] for c in calls] == ["team/calc"]
    assert out["coverage"]["forge"] == "GitLab" and not out["coverage"]["forge_unread"]


def test_no_radar_reads_nothing_and_says_why(wired, monkeypatch):
    routes, calls = wired
    _use(monkeypatch, None)
    out = _summary(routes)
    assert calls == []
    assert out["coverage"]["repos"] == [] and out["coverage"]["repos_reason"] == radar.NO_RADAR


def test_old_connection_settings_are_ignored_and_the_page_says_so(wired, monkeypatch, tmp_path):
    routes, calls = wired
    _use(monkeypatch, _Radar([TWO[0]]))
    old = tmp_path / "old.token"
    old.write_text("x" * 20 + "\n")
    store = _Store({"settings": {"forge": "github", "forge_url": "https://elsewhere.example",
                                 "forge_project": "other/repo", "forge_token_file": str(old), "budget_usd": 50}})
    out = _summary(routes, store=store)
    assert [(c["base"], c["project"]) for c in calls] == [("https://gitlab.corp.example", "team/calc")]
    got = json.loads(asyncio.run(routes.get_settings(None, types.SimpleNamespace(storage=store))).text)
    assert got["budget_usd"] == 50 and got["old_connection"] is True
    assert not {"forge", "forge_url", "forge_project", "forge_token_file"} & set(got)
    res = asyncio.run(routes.put_settings(_Req({"forge_url": "https://x.example", "budget_usd": 10}),
                                          types.SimpleNamespace(storage=store)))
    assert res.status == 200 and "forge_url" not in json.loads(res.text)
    assert out["kpis"]["credits"] == 6.0   # one repository: every run counts, as before


def _with_mrs(routes, monkeypatch, calls):  # noqa: F811
    """Both repositories have merge request !3 for their issue 7, with different CI times."""
    def fake_collect(kind, base, token, project, days=30, bots=frozenset(), **kw):
        calls.append(project)
        ci = 60000 if project == "team/calc" else 120000
        return {"issues": {"7": {"title": f"task of {project}", "state": "opened", "tier": "T1", "url": "",
                                 "mrs": [3], "updated": T0 + 100}},
                "mrs": {"3": {"iid": 3, "issue": 7, "state": "merged", "created": T0, "updated": T0 + 100,
                              "merged": T0 + 50, "ci_ms": ci, "human_events": 0, "human_ts": []}},
                "attempts": [], "error": "", "calls": 1}

    monkeypatch.setattr(routes.forge, "collect", fake_collect)


def test_overlapping_merge_request_numbers_keep_their_repositorys_data(wired, monkeypatch):
    """Review of 3f3f8dd1: !3 of team/calc and !3 of org/app are two merge requests."""
    routes, calls = wired
    _with_mrs(routes, monkeypatch, calls)
    _use(monkeypatch, _Radar(TWO))
    out = _summary(routes)
    rows = {(r["repo"], r["issue"]): r for r in out["issues"] if r["issue"] is not None}
    assert rows[("calc", 7)]["ci_ms"] == 60000 and rows[("app", 7)]["ci_ms"] == 120000
    assert out["kpis"]["merged_mrs"] == 2


def test_a_subagents_run_belongs_to_its_crews_repository(wired, monkeypatch):
    """Review of 3f3f8dd1: a helper the crew started counts for the crew's repository, on the
    page of all and on the page cut to that repository."""
    routes, _calls = wired
    sub = {**_attempt("subagent:x1", 7, 4.0), "source": "subagent", "session": "crew-c1"}
    local = {**_local(), "attempts": [*_local()["attempts"], sub]}
    monkeypatch.setattr(routes.collect, "collect", lambda days=30, project="": json.loads(json.dumps(local)))
    _use(monkeypatch, _Radar(TWO))
    out = _summary(routes)
    rows = {(r["repo"], r["issue"]): r for r in out["issues"] if r["issue"] is not None}
    assert rows[("calc", 7)]["credits"] == 6.0
    assert _summary(routes, {"repo": "calc"})["kpis"]["credits"] == 6.0


def test_a_run_of_no_crew_is_no_issues_with_several_repositories(wired, monkeypatch):
    """Review of 3f3f8dd1: with two repositories, an issue number in a chat could be either's;
    the run counts as no issue's, and asking for one repository's issue never returns it."""
    routes, _calls = wired
    chat = _attempt("chat-2", 7, 5.0)
    local = {**_local(), "attempts": [*_local()["attempts"], chat]}
    monkeypatch.setattr(routes.collect, "collect", lambda days=30, project="": json.loads(json.dumps(local)))
    _use(monkeypatch, _Radar(TWO))
    out = _summary(routes)
    rows = {(r["repo"], r["issue"]): r for r in out["issues"] if r["issue"] is not None}
    assert rows[("calc", 7)]["credits"] == 2.0 and rows[("app", 7)]["credits"] == 3.0
    req = types.SimpleNamespace(query={"days": "7", "issue": "7"})
    resp = asyncio.run(routes.attempts(req, types.SimpleNamespace(storage=_Store())))
    got = json.loads(resp.text)
    # #608: a bare number in both repositories names no task; the answer says to add `repo`.
    assert resp.status == 400 and got["code"] == "repo_needed" and got["repos"] == ["app", "calc"]
    assert "&repo=" in got["error"]


def test_one_unread_repository_leaves_the_page_wide_code_host_figures_unknown(wired, monkeypatch):
    """Review of 3f3f8dd1: merged MRs and interventions from the repositories that answered would
    look whole; with one unread they are unknown."""
    routes, calls = wired
    _with_mrs(routes, monkeypatch, calls)
    _use(monkeypatch, _Radar([dict(TWO[0]), {**TWO[1], "reason": "no read account"}]))
    out = _summary(routes)
    assert out["kpis"]["merged_mrs"] is None and out["kpis"]["usd_per_merged_mr"] is None
    assert out["kpis"]["human_interventions"] is None


def test_the_runs_of_one_repositorys_task_by_its_key(wired, monkeypatch):
    """Review of 840f69cb: /attempts?issue=calc:7 lists the calc crew's runs of issue 7 only."""
    routes, _calls = wired
    _use(monkeypatch, _Radar(TWO))
    req = types.SimpleNamespace(query={"days": "7", "issue": "calc:7"})
    got = json.loads(asyncio.run(routes.attempts(req, types.SimpleNamespace(storage=_Store()))).text)
    assert [a["id"] for a in got["attempts"]] == ["crew-c1-7"]


def test_the_picker_lists_every_repository_on_a_page_cut_to_one(wired, monkeypatch):
    routes, _calls = wired
    _use(monkeypatch, _Radar(TWO))
    out = _summary(routes, {"repo": "calc"})
    assert sorted(r["binding"] for r in out["coverage"]["repos"]) == ["app", "calc"]


def test_a_page_cut_to_one_repository_carries_no_warning_of_another(wired, monkeypatch):
    """#546: with ?repo=<binding> the page's code host warnings are that repository's alone; the
    other one is only a name in the picker (its own reason stays on its picker row, #517)."""
    routes, _calls = wired
    shown = {"calc": "the radar has no read account for this repository", "app": "HTTP 302 from GitHub"}

    def collect_app_partial(kind, base, token, project, days=30, bots=frozenset(), **kw):
        return {"issues": {}, "mrs": {}, "attempts": [], "error": shown["app"], "calls": 1}

    monkeypatch.setattr(routes.forge, "collect", collect_app_partial)
    _use(monkeypatch, _Radar([{**TWO[0], "reason": shown["calc"]}, dict(TWO[1])]))
    whole = _summary(routes)
    assert shown["app"] in whole["coverage"]["forge_error"]   # the fixture does make both warnings
    for want, other in (("app", "calc"), ("calc", "app")):
        cov = _summary(routes, {"repo": want})["coverage"]
        page = {k: v for k, v in cov.items() if k != "repos"}
        assert shown[other] not in json.dumps(page) and TWO[0 if other == "calc" else 1]["project"] not in json.dumps(page)
        assert cov["repo"] == want and sorted(r["binding"] for r in cov["repos"]) == ["app", "calc"]


def test_a_task_of_an_unread_repository_is_never_runaway_nor_in_a_tier(wired, monkeypatch):
    """Review of 840f69cb: its tier is unknown, so it is compared with no tier."""
    routes, _calls = wired
    big = [_attempt("crew-c2", n, 1.0) for n in (1, 2, 3)] + [_attempt("crew-c2", 9, 90.0)]
    local = {**_local(), "attempts": [*_local()["attempts"], *big]}
    monkeypatch.setattr(routes.collect, "collect", lambda days=30, project="": json.loads(json.dumps(local)))
    _use(monkeypatch, _Radar([dict(TWO[0]), {**TWO[1], "reason": "no read account"}]))
    out = _summary(routes)
    app_rows = [r for r in out["issues"] if r.get("repo") == "app"]
    assert app_rows and not any(r["runaway"] for r in app_rows)
    assert sum(t["issues"] for t in out["tiers"]) == 1   # calc's issue 7 only


def test_merged_repositories_keep_how_far_back_and_the_review_jobs(routes):  # noqa: F811
    """Review of 840f69cb: the oldest reach and the summed review coverage go through the merge."""
    from backend import radar as r

    a = r.Repo(binding="a", kind="gitlab", base="https://g", project="x/a")
    b = r.Repo(binding="b", kind="gitlab", base="https://g", project="x/b")
    res_a = {"issues": {}, "mrs": {}, "attempts": [], "error": "", "mrs_reach": 200.0,
             "review": {"runs": 4, "jobs": 3, "no_cost": 1, "credits": 6.0, "short": 2, "not_started": 0,
                        "days": {"2026-12-01": [4, 3]}}}
    res_b = {"issues": {}, "mrs": {}, "attempts": [], "error": "", "mrs_reach": 100.0,
             "review": {"runs": 2, "jobs": 2, "no_cost": 0, "credits": 4.0, "short": 0, "not_started": 1,
                        "days": {"2026-12-01": [1, 1], "2026-12-02": [1, 1]}}}
    out = routes._merge([(a, res_a), (b, res_b)])
    assert out["mrs_reach"] == 200.0 and out["review"] == {
        "runs": 6, "jobs": 5, "no_cost": 1, "credits": 10.0, "short": 2, "not_started": 1,
        "days": {"2026-12-01": [5, 4], "2026-12-02": [1, 1]}}


@pytest.mark.parametrize("case, reason", [
    ("old", radar.OLD_RADAR), ("broken", "the radar cannot read its own setup: not JSON"),
    ("empty", "the radar serves no repository on this gateway yet")])
def test_why_there_is_no_repository_to_read(wired, monkeypatch, case, reason):
    routes, calls = wired
    if case == "old":
        def old():
            raise LookupError(radar.OLD_RADAR)
        monkeypatch.setattr(radar, "_module", old)
    else:
        _use(monkeypatch, _Radar([] if case == "empty" else TWO, broken="not JSON" if case == "broken" else ""))
    out = _summary(routes)
    assert calls == [] and out["coverage"]["repos"] == [] and out["coverage"]["repos_reason"] == reason


def test_a_radar_that_cannot_list_keeps_every_stored_repository(wired, monkeypatch, tmp_path):
    """Review of e7feba27: the stored review records are pruned only against a real list."""
    routes, _calls = wired
    from backend import mrstore
    monkeypatch.setattr(mrstore, "DIR", tmp_path / "store")
    mrstore.Store("https://gitlab.corp.example", "team/calc").save()
    mrstore.Store("https://gitlab.corp.example", "team/gone").save()
    _use(monkeypatch, _Radar(TWO, broken="not JSON"))
    _summary(routes)
    assert len(list(mrstore.DIR.glob("*.json"))) == 2
    _use(monkeypatch, _Radar(TWO))
    _summary(routes)
    assert len(list(mrstore.DIR.glob("*.json"))) == 1   # team/gone: no longer served


def _chats(monkeypatch, routes, extra):
    """#547: the local collection of _local with *extra* runs of chats that are no crew's."""
    def fresh(days=30, project=""):
        rows = _local()   # a new one per page, as collect gives it
        rows["attempts"] += [dict(a) for a in extra]
        return rows

    monkeypatch.setattr(routes.collect, "collect", fresh)


def test_547_a_design_chats_runs_count_for_its_repository_and_not_another(wired, monkeypatch):
    """#547: a design chat's runs (and its helpers', by the chat that started them) are its
    repository's by the radar's design record; the chat writes nothing for it."""
    routes, _calls = wired
    _use(monkeypatch, _Radar([{**TWO[0], "sessions": ["chat-9"]}, dict(TWO[1])]))
    helper = {**_attempt("subagent:a1", None, 0.5), "source": "subagent", "session": "chat-9"}
    _chats(monkeypatch, routes, [_attempt("chat-9", 12, 4.0), helper])
    calc, app = _summary(routes, {"repo": "calc"}), _summary(routes, {"repo": "app"})
    assert calc["kpis"]["credits"] == 6.5 and app["kpis"]["credits"] == 3.0
    assert calc["kpis"]["upkeep_credits"] == 4.5 and app["kpis"]["upkeep_credits"] == 0.0
    assert ("calc", 12) not in {(r.get("repo"), r["issue"]) for r in app["issues"]}
    assert 12 in {r["issue"] for r in calc["issues"]}   # the design's issue stays its own


def test_547_a_setup_chat_counts_for_the_repository_it_named(wired, monkeypatch):
    """#547: a chat that recorded ``artifacts.repo`` is that repository's from then on; a name
    the radar does not serve is no repository's, never a guess."""
    routes, _calls = wired
    _use(monkeypatch, _Radar(TWO))
    _chats(monkeypatch, routes, [{**_attempt("chat-2", None, 5.0), "bound": "app"},
                                 {**_attempt("chat-3", None, 0.25), "bound": "nope"}])
    app = _summary(routes, {"repo": "app"})
    assert app["kpis"]["credits"] == 8.0 and app["kpis"]["upkeep_credits"] == 5.0
    assert app["kpis"]["no_repo_credits"] is None     # a page of one repository: every run is its own
    assert _summary(routes, {"repo": "calc"})["kpis"]["credits"] == 2.0


def test_547_the_pages_of_two_repositories_and_no_repository_add_up_to_all(wired, monkeypatch):
    """#547, Done when: the two pages plus "no repository" are the total of All repositories."""
    routes, _calls = wired
    _use(monkeypatch, _Radar([{**TWO[0], "sessions": ["chat-9"]}, dict(TWO[1])]))
    _chats(monkeypatch, routes, [_attempt("chat-9", 12, 4.0), {**_attempt("chat-2", None, 5.0), "bound": "app"}])
    every = _summary(routes)["kpis"]
    pages = [_summary(routes, {"repo": b})["kpis"]["credits"] for b in ("calc", "app")]
    assert every["no_repo_credits"] == 1.0     # the chat of _local that named nothing
    assert sum(pages) + every["no_repo_credits"] == every["credits"] == 15.0


def test_608_the_pages_add_up_to_all_when_one_repositorys_records_start_later(wired, monkeypatch):
    """#608 (review of !665): every number starts on the first day of the gateway's records. That
    day is the page's, from every repository's records: team/calc's own runs start today, org/app's
    three days ago, and team/calc's AI review two days ago counts on its own page as on All."""
    routes, _calls = wired
    _use(monkeypatch, _Radar(TWO))
    old_app = {**_attempt("crew-c2", 7, 3.0), "id": "old-app", "ts": T0 - 3 * 86400, "end": T0 - 3 * 86400 + 10}
    _chats(monkeypatch, routes, [old_app])
    review = {**_attempt("ci:ai-review-gpt", 7, 6.0), "id": "ci:1:review", "source": "ci", "attribution": "ci",
              "ts": T0 - 2 * 86400, "end": T0 - 2 * 86400 + 10}

    def fake_collect(kind, base, token, project, days=30, bots=frozenset(), **kw):
        return {"issues": {"7": {"title": f"task of {project}", "state": "opened", "tier": "T1",
                                 "url": f"{base}/{project}/issues/7", "mrs": [], "updated": T0 + 100}},
                "mrs": {}, "attempts": [dict(review)] if project == "team/calc" else [], "error": "", "calls": 1}

    monkeypatch.setattr(routes.forge, "collect", fake_collect)
    every = _summary(routes)["kpis"]
    pages = {b: _summary(routes, {"repo": b})["kpis"] for b in ("calc", "app")}
    assert every["credits"] == 15.0 and pages["calc"]["credits"] == 8.0 and pages["app"]["credits"] == 6.0
    assert sum(p["credits"] for p in pages.values()) + every["no_repo_credits"] == every["credits"]
    assert pages["calc"]["covered_since"] == pages["app"]["covered_since"] == every["covered_since"]


def test_547_with_one_repository_every_run_is_its_own_and_upkeep_is_marked(wired, monkeypatch):
    routes, _calls = wired
    _use(monkeypatch, _Radar([{**TWO[0], "sessions": ["chat-9"]}]))
    _chats(monkeypatch, routes, [_attempt("chat-9", 12, 4.0)])
    k = _summary(routes)["kpis"]
    assert k["credits"] == 10.0 and k["upkeep_credits"] == 4.0 and k["no_repo_credits"] is None


def test_a_repositorys_triager_is_no_person_with_nothing_typed_anywhere(wired, monkeypatch):
    """#548: the radar names each repository's machine accounts; their comments are no human
    intervention, though Settings hold no bot account at all."""
    routes, _calls = wired
    seen = {}

    def collect_with_bots(kind, base, token, project, days=30, bots=frozenset(), **kw):
        seen[project] = bots
        return {"issues": {}, "mrs": {}, "attempts": [], "error": "", "calls": 1}

    monkeypatch.setattr(routes.forge, "collect", collect_with_bots)
    _use(monkeypatch, _Radar([{**TWO[0], "bots": ["Calc-Triager", "calc-crew"]}, {**TWO[1], "bots": ["app-merger[bot]"]}]))
    _summary(routes)
    assert seen == {"team/calc": frozenset({"calc-triager", "calc-crew"}), "org/app": frozenset({"app-merger[bot]"})}
    from backend import common
    assert common.is_bot("Calc-Triager", seen["team/calc"]) and not common.is_bot("maria", seen["team/calc"])


def test_606_an_unmapped_idle_poll_drops_its_held_issue_so_no_bare_number_row(routes):
    """#606 (review of !657): with several repositories a crew the page cannot map to one of
    them polls an item. Its issue number alone could be any repository's, so the tagging that
    already clears a worked issue and merge request must clear the polled issue too -- else two
    unmapped polls of the same number in two repositories fold into one ambiguous polling-only
    row with a bare number."""
    repos = [
        radar.Repo(binding="calc", kind="gitlab", base="", project="team/calc", crews=("c_calc",)),
        radar.Repo(binding="app", kind="github", base="", project="org/app", crews=("c_app",)),
    ]
    local = {"attempts": [
        {"slot": "crew-c_zzz", "session": "crew-c_zzz", "issue": None, "mr": None,
         "polling_issue": 95, "bound": ""},
    ]}
    a = routes._tag_local(local, repos, cut=True)["attempts"][0]
    assert a["repo"] is None
    assert a["polling_issue"] is None


def test_606_a_mapped_idle_poll_keeps_its_held_issue_scoped_to_its_repository(routes):
    """The clear is only for the unmappable case: a crew the page does map to a repository keeps
    its polled issue, and the issue row stays scoped to that repository."""
    repos = [radar.Repo(binding="calc", kind="gitlab", base="", project="team/calc", crews=("c_calc",))]
    local = {"attempts": [
        {"slot": "crew-c_calc", "session": "crew-c_calc", "issue": None, "mr": None,
         "polling_issue": 95, "bound": ""},
    ]}
    a = routes._tag_local(local, repos, cut=True)["attempts"][0]
    assert a["repo"] == "calc"
    assert a["polling_issue"] == 95

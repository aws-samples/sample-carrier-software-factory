"""What a person sees of a route (#347, workflow-routes build step 6): the state each walk keeps
(``route_state``), every state of a step on the design's example, the rows of the ``route`` group of
``GET /needs-you``, the routes and the states in ``GET /deps``, and the bell, once per row.

The example is the design's: parent #300 "CSV export"; #301 the format (crew); #302 Masha reads it
(person, after #301); #303 the writer and #304 the button (crew, after #302); #305 bucket and
credentials (person, waits for nothing); #306 the end-to-end test (after #303, #304 and #305).
The walks are the real ones (``route_judge.run_once``) on a fake forge; the screens read what they
kept, as in production."""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from unittest import mock

import pytest
from aiohttp.test_utils import make_mocked_request

from kirocrew_ee.issue_radar.backend import (
    ee_merger,
    ee_needs_you,
    ee_reconcile,
    identity,
    needs_you_notify,
    route_forge,
    route_judge,
    route_locks,
    route_view,
    routes,
    store,
)
from kirocrew_ee.issue_radar.backend.route_judge import Facts
from kirocrew_ee.issue_radar.backend.route_locks import DROPPED, WAITING
from kiro_crew.notifications.bus import NotificationBus

from .test_ee_merger_report import _ran, _report, factory  # noqa: F401 - factory is a fixture
from .test_ee_needs_you import ALPHA, BETA, HEAD58, HOST, KEY, NEEDS, _issue, _pull, _root
from .test_ee_repo_state import app_data  # noqa: F401 - a fixture
from .test_ee_setup_routes import gw  # noqa: F401 - a fixture
from .test_route_judge import MASHA, ME, STORY, FakeForge, route

TITLES = {300: "CSV export", 301: "The export format", 302: "Masha reads the format", 303: "The writer",
          304: "The download button", 305: "Masha: bucket and credentials", 306: "The end-to-end test"}
#: The story without its last step.
SHORT = "\n".join(["<!-- factory-route -->", "```mermaid", "flowchart LR",
                   '  f["#301 export format"] --> ok["#302 Masha reads the format"]',
                   '  ok --> w["#303 writer"] & b["#304 download button"]',
                   '  cr["#305 bucket and credentials"]', "```"])
DAY = 86400


@pytest.fixture(autouse=True)
def _fresh_counters():
    route_locks._COUNTERS.clear()
    yield
    route_locks._COUNTERS.clear()


class World:
    """The design's example on a fake forge, walked as production walks it: each ``walk`` is
    ``route_judge.run_once`` at the clock's time, then the dashboard's lists are cached again."""

    def __init__(self, repo, monkeypatch):
        self.repo, self.forge, self.now, self.pulls = repo, FakeForge(), 1_700_000_000.0, []
        self.not_kept = None
        self.forge.login = lambda: ME
        clock = SimpleNamespace(time=lambda: self.now)
        for module in (route_locks, route_view):
            monkeypatch.setattr(module, "time", clock)
        monkeypatch.setattr(route_forge, "for_repo", lambda key: self.forge)
        monkeypatch.setattr(route_judge, "repo_facts",
                            lambda key, binding, me: Facts(humans=(MASHA,), me=me, not_kept=self.not_kept))
        # The factory's own accounts as this gateway recorded them: the crew's is one. Nobody else is a crew.
        ee_merger.record_ref_logins(HOST, {"crew-alpha-ref": "crew-alpha", "masha-ref": MASHA})
        self.no_tier = set()  # steps the cached list shows with no tier: their Answer row is "set the tier"
        for number in (302, 305):  # a step for a person carries the needs-human label from its birth
            self.forge.issues[number]["labels"].append(NEEDS)
        self.sync()

    def sync(self):
        # A step has a tier, so the Answer row of its needs-human label is of kind "answer" (an issue with none
        # is a "set the tier" row, which keeps its own action).
        issues = [_issue(n, TITLES.get(n, f"Issue {n}"),
                         *i["labels"], *(["tier::1"] if 301 <= n <= 306 and n not in self.no_tier else []))
                  for n, i in sorted(self.forge.issues.items()) if i["state"] == "open"]
        self.repo.cache(issues, self.pulls)

    def walk(self, after=0.0):
        self.now += after
        route_judge.run_once(KEY)
        self.sync()

    def ask(self, step, said=None, author="crew-alpha"):
        """A crew asked on *step*: the needs-human label, its claim marker (any phase) and, when *said*, a
        later comment of its own: all on the forge, nothing in this gateway's crew records."""
        self.forge.issues[step]["labels"].append(NEEDS)
        self.forge.say(step, author, f"<!-- kirocrew-crew v=1 id=c_alpha phase=awaiting-reply pr=0 updated=2026-11-25T10:00:00Z -->\n"
                       "Claimed by crew Alpha")
        if said:
            self.forge.say(step, author, f"<!-- note -->\n{said}\nmore")

    def close(self, *numbers):
        for n in numbers:
            self.forge.issues[n]["state"] = "closed"

    def labels(self, number):
        return self.forge.issues[number]["labels"]

    def rows(self):
        _out, groups = self.repo.get()
        return groups.get("route", [])

    def kinds(self):
        return [(r["route"]["kind"], r["route"]["step"] if r["route"]["step"] else r["route"]["parent"])
                for r in self.rows()]

    def states(self):
        state = store.read_route_state("northwind", "storefront", _root())
        return route_view.parent_states(state, NEEDS, self.pulls, [w for w in self.repo.work])[300]

    def unlock(self, *steps, limit=8):
        """Walk, 31 seconds apart, until every one of *steps* has lost its lock."""
        for _ in range(limit):
            if not any(WAITING in self.labels(s) for s in steps):
                return
            self.walk(31)
        raise AssertionError(f"still locked: {[s for s in steps if WAITING in self.labels(s)]}")


@pytest.fixture
def world(factory, monkeypatch):  # noqa: F811
    return World(factory, monkeypatch)


def accepted(world):
    world.forge.say(300, MASHA, STORY)
    world.walk()


# ----------------------------------------------------------------------- the state of each walk


def test_a_walk_keeps_the_state_the_screens_read(world):
    accepted(world)
    state = store.read_route_state("northwind", "storefront", _root())
    assert state["not_kept"] is None and state["unnamed"] == {}
    [(parent, entry)] = state["parents"].items()
    assert parent == 300 and entry["in_force"]["steps"] == [301, 302, 303, 304, 305, 306]
    assert entry["held"] is None and entry["refused"] is None and entry["finished"] is False
    assert entry["moved_at"] == world.now and entry["unposted"] == 0
    # The labels are the ones after the walk's writes: the locks it just put on are in.
    assert {n: sorted(v["labels"]) for n, v in entry["steps"].items()} == {
        301: [], 302: [NEEDS, WAITING], 303: [WAITING], 304: [WAITING], 305: [NEEDS], 306: [WAITING]}
    assert all(v["open"] for v in entry["steps"].values())
    # A corrupt file reads as nothing.
    path = store.route_state_path("northwind", "storefront", _root())
    path.write_text("{")
    assert store.read_route_state("northwind", "storefront", _root()) == {"not_kept": None, "unnamed": {}, "parents": {}}


def test_the_route_moved_when_a_step_changes_and_not_when_nothing_does(world):
    accepted(world)
    started = world.now
    world.walk(100)
    moved = lambda: store.read_route_state("northwind", "storefront", _root())["parents"][300]["moved_at"]  # noqa: E731
    assert moved() == started  # a walk that changed nothing
    world.close(301)
    world.walk(100)
    assert moved() == world.now  # a step closed
    at = world.now
    world.walk(31)
    assert moved() == at


def test_a_step_the_forge_did_not_answer_for_is_not_taken_for_done(world, monkeypatch):
    accepted(world)
    real = world.forge.issue

    def issue(number):
        if number == 301:
            raise route_forge.ForgeReadFailed("HTTP 502")
        return real(number)

    world.forge.issue = issue
    world.walk(31)
    entry = store.read_route_state("northwind", "storefront", _root())["parents"][300]
    assert entry["steps"][301] == {"open": True, "labels": []}  # as the last walk read it
    assert world.states()[301] == "free"


# ------------------------------------------------------------------ every state of a step


def test_every_state_of_a_step_on_the_example_and_which_wins():
    route_in_force = {"comment": 1, "steps": [301, 302, 303, 304, 305, 306, 307],
                      "edges": [[301, 302], [302, 303], [302, 304], [303, 306], [304, 306], [305, 306]]}

    def entry(open_=True, *labels):
        return {"open": open_, "labels": list(labels)}

    # The example, a little on: #301 and #302 are closed, a merge request is open for #303, a crew has
    # #304, #305 is Masha's, #306 waits; #307 is a step no arrow touches.
    steps = {301: entry(False), 302: entry(False), 303: entry(), 304: entry(), 305: entry(True, NEEDS),
             306: entry(True, WAITING), 307: entry()}
    got = route_view.step_states(route_in_force, steps, NEEDS, {303}, {304})
    assert got == {301: "done", 302: "done", 303: "pr_open", 304: "taken", 305: "needs_you", 306: "waits",
                   307: "free"}
    assert set(got.values()) | {"dropped"} == set(route_view.STATES)
    # Precedence: done > dropped > waits > needs_you > pr_open > taken > free.
    both = lambda *labels, pulled=(), taken=(), open_=True: route_view.step_states(  # noqa: E731
        {"comment": 1, "steps": [1], "edges": []}, {1: entry(open_, *labels)}, NEEDS, set(pulled), set(taken))[1]
    assert both(DROPPED, open_=False) == "done"
    assert both(DROPPED, WAITING, NEEDS) == "dropped"
    assert both(WAITING, NEEDS) == "waits"
    assert both(NEEDS, pulled=[1], taken=[1]) == "needs_you"
    assert both(pulled=[1], taken=[1]) == "pr_open"
    assert both(taken=[1]) == "taken"
    # A step with an earlier step that is open waits, even without the label; one not read yet is not free.
    assert route_view.step_states(route_in_force, {301: entry(), 302: entry()}, NEEDS, set(), set())[302] == "waits"
    assert route_view.step_states(route_in_force, {}, NEEDS, set(), set())[301] == "waits"


def test_deps_gives_each_step_of_the_example_its_state(world):
    accepted(world)
    world.close(301)
    world.unlock(302)
    world.close(302)
    world.unlock(303, 304)
    world.repo.item(ALPHA, 303, "implementing")  # a crew of this gateway has the writer
    world.pulls = [_pull(58, "The download button", HEAD58, body="Fixes #304")]
    world.sync()
    from kirocrew_ee.issue_radar.backend.http_routes import deps

    body = deps._overlay(KEY, {"edges": [], "nodes": {}, "from_cache": False})
    assert {n: (v["route_state"], v["route_parent"]) for n, v in body["nodes"].items()} == {
        "301": ("done", 300), "302": ("done", 300), "303": ("taken", 300), "304": ("pr_open", 300),
        "305": ("needs_you", 300), "306": ("waits", 300)}
    assert body["nodes"]["301"] == {"kind": "issue", "state": "closed", "title": "#301", "route_state": "done",
                                    "route_parent": 300}  # a closed step is no open issue of the list: still a node
    assert body["nodes"]["305"]["state"] == "open" and body["nodes"]["305"]["title"] == TITLES[305]  # a step with no edge
    assert body["routes"] == [{"parent": 300, "steps": [301, 302, 303, 304, 305, 306],
                               "edges": [[301, 302], [302, 303], [302, 304], [303, 306], [304, 306], [305, 306]],
                               "held": None}]
    assert sorted((e["blocker"], e["blocked"], e["source"]) for e in body["edges"]) == [
        (301, 302, "route"), (302, 303, "route"), (302, 304, "route"), (303, 306, "route"), (304, 306, "route"),
        (305, 306, "route")]


def test_deps_keeps_the_native_edge_a_route_arrow_wins_over_and_leaves_a_graph_without_routes_alone(world):
    from kirocrew_ee.issue_radar.backend.http_routes import deps

    plain = {"edges": [{"blocked": 2, "blocker": 1, "source": "native"}],
             "nodes": {"1": {"kind": "issue", "state": "open", "title": "a"}}, "from_cache": True}
    assert deps._overlay(KEY, plain) == plain  # no route in force: the body as it was, no `routes` key
    accepted(world)
    body = deps._overlay(KEY, {"edges": [{"blocked": 302, "blocker": 301, "source": "inferred"}],
                               "nodes": {"301": {"kind": "issue", "state": "open", "title": "x"}}, "from_cache": True})
    assert [e for e in body["edges"] if e["blocked"] == 302] == [{"blocked": 302, "blocker": 301, "source": "route"}]
    assert body["nodes"]["301"]["title"] == "x"  # the graph's own node is kept, the state laid on it


def test_the_deps_handler_answers_with_the_routes(world):
    accepted(world)
    fresh = {"edges": [], "nodes": {}, "fetched_at": time.time(), "from_cache": True}
    request = make_mocked_request(
        "GET", f"/api/apps/issue-radar-ee/deps?owner=northwind&repo=storefront&provider=gitlab&host={HOST}")
    with mock.patch.object(routes, "_connected", return_value=True), \
            mock.patch.object(store, "read_deps_cache", return_value=fresh):
        body = json.loads(asyncio.run(routes._handle_deps(request)).text)
    assert body["routes"][0]["parent"] == 300 and body["nodes"]["305"]["route_state"] == "needs_you"
    assert body["from_cache"] is True


# ------------------------------------------------------------------ the rows of "Needs you"


def test_a_person_s_step_that_waits_for_nothing_has_its_row_at_once(world):
    accepted(world)
    out, groups = world.repo.get()
    # #305 is free from the first walk; #302 waits for #301 and has no row; and #305 is no "set the
    # tier" row of the Answer group as well.
    assert list(groups) == ["route"] and out["counts"]["route"] == 1 and out["counts"]["total"] == 1
    assert groups["route"] == [{
        "kind": "route", "ref": {"type": "issue", "number": 305}, "title": TITLES[305],
        "reason": "Yours to do: a step of the route of #300", "at": "2026-11-07T22:00:00Z",
        "action": {"type": "open", "label_key": "route_person_step", "target": {"view": "issue", "number": 305}},
        "route": {"kind": "person_step", "parent": 300, "step": 305}}]
    assert world.states()[305] == "needs_you" and world.states()[302] == "waits"


def test_a_person_s_step_that_waits_has_its_row_only_when_its_lock_goes(world):
    accepted(world)
    world.close(301)
    world.walk()  # the count starts: free and locked, walk 1
    world.walk(30)  # walk 2, but not 60 seconds yet
    assert WAITING in world.labels(302) and world.kinds() == [("person_step", 305)]
    world.walk(31)  # walk 3, 61 seconds: the lock goes, and the row comes with that walk
    assert WAITING not in world.labels(302)
    assert world.kinds() == [("person_step", 302), ("person_step", 305)]
    # Closing the step takes its row away, and the steps after it are freed for the crews.
    world.close(302)
    world.walk()
    assert world.kinds() == [("person_step", 305)]


def test_a_crew_s_question_is_the_forge_s_claim_marker_and_a_person_s_step_has_none(world):
    accepted(world)
    world.close(301)
    world.unlock(302)
    assert [r["route"]["kind"] for r in world.rows()] == ["person_step", "person_step"]
    # A crew's claim marker on #302 (the label was added after it): a question; this gateway's ledger says what.
    world.forge.say(302, "crew-alpha", "<!-- kirocrew-crew v=1 id=c_alpha phase=awaiting-reply -->\nclaimed")
    world.repo.item(ALPHA, 302, "awaiting-reply", why="UTF-8 or Latin-1?")
    world.walk()
    [person, question] = world.rows()
    assert (question["route"], question["reason"], question["crew"]) == (
        {"kind": "question", "parent": 300, "step": 302}, "UTF-8 or Latin-1?", ALPHA)
    # What an Answer row carries for answering: its action (type answer, the issue), and the crew. The
    # page sends POST /needs-you/answer with the issue's number; the label is on the issue.
    assert question["action"] == {"type": "answer", "label_key": "answer", "target": {"view": "issue", "number": 302}}
    assert question["ref"] == {"type": "issue", "number": 302}
    assert person["route"] == {"kind": "person_step", "parent": 300, "step": 305}
    # A crew asks on a step that is locked too: the question is not about the order.
    world.ask(304)
    world.repo.item(BETA, 304, "awaiting-reply", why="Which button colour?")
    world.walk()
    assert [(r["route"]["kind"], r["route"]["step"]) for r in world.rows()] == [
        ("person_step", 305), ("question", 302), ("question", 304)]
    # The ledger forgets it: the forge's marker still says it is a question.
    world.repo.work.clear()
    assert [(r["route"]["kind"], r["route"]["step"]) for r in world.rows()] == [
        ("person_step", 305), ("question", 302), ("question", 304)]
    # The person answers and takes the label off: it is no question any more, and a person's step again.
    world.forge.issues[302]["labels"].remove(NEEDS)
    world.walk()
    assert [(r["route"]["kind"], r["route"]["step"]) for r in world.rows()] == [("person_step", 305), ("question", 304)]
    assert "asked" not in store.read_route_state("northwind", "storefront", _root())["parents"][300]["steps"][302]


def test_a_second_gateway_with_no_crew_records_shows_the_question_from_the_forge(world):
    """The crew records are this gateway's own; the claim marker and the words are the forge's."""
    accepted(world)
    world.ask(304, said="Which button colour?")  # locked behind #302 and #301
    world.walk()
    [row] = [r for r in world.rows() if r["route"]["step"] == 304]
    assert row["route"]["kind"] == "question" and row["reason"] == "Which button colour?"
    assert "crew" not in row and row["action"]["type"] == "answer"  # no crew known here
    assert world.repo.work == [] and world.repo.skips == {}
    state = store.read_route_state("northwind", "storefront", _root())["parents"][300]["steps"]
    assert state[304]["asked"] is True and state[304]["said"] == "Which button colour?"
    assert "asked" not in state[305] and "asked" not in state[302]
    # A person's step with no marker stays a person's step, locked or free.
    assert [(r["route"]["kind"], r["route"]["step"]) for r in world.rows()] == [("person_step", 305), ("question", 304)]
    world.close(301)
    world.unlock(302)
    world.close(302)
    world.unlock(303, 304)  # now free
    kinds = [(r["route"]["kind"], r["route"]["step"]) for r in world.rows()]
    assert kinds == [("person_step", 305), ("question", 304)]
    assert world.states()[304] == "needs_you"
    # Without the forge's words and with none of this gateway's, the line is generic.
    world.ask(303)
    world.walk()
    [row] = [r for r in world.rows() if r["route"]["step"] == 303]
    assert row["reason"] == "a crew asked a question on a step of the route of #300"
    # A comment read that fails leaves the step as it was: not asked yet, and no row from it.
    real = world.forge.comments
    world.forge.comments = lambda n: (_ for _ in ()).throw(route_forge.ForgeReadFailed("HTTP 502")) if n == 305 else real(n)
    world.forge.issues[305]["labels"].append(NEEDS)
    world.forge.say(305, "crew-alpha", "<!-- kirocrew-crew v=1 id=c_alpha phase=awaiting-reply -->")
    world.walk()
    assert [r["route"]["kind"] for r in world.rows() if r["route"]["step"] == 305] == ["person_step"]
    world.forge.comments = real
    world.walk()
    assert [r["route"]["kind"] for r in world.rows() if r["route"]["step"] == 305] == ["question"]


def test_a_routed_step_whose_answer_row_is_the_tier_keeps_that_row_and_has_none_in_the_route_group(world):
    world.no_tier = {305}
    accepted(world)
    out, groups = world.repo.get()
    assert [(r["kind"], r["ref"]["number"]) for r in groups["answer"]] == [("set_tier", 305)]
    assert groups["answer"][0]["action"]["type"] == "set_tier"
    assert "route" not in groups and out["counts"]["route"] == 0
    # The same for a step a crew asked on: one issue keeps one row, and its action.
    world.ask(305)
    world.walk()
    _out, groups = world.repo.get()
    assert "route" not in groups and [(r["kind"], r["ref"]["number"]) for r in groups["answer"]] == [("set_tier", 305)]
    # A decision on it goes to Fix as for any issue.
    world.repo.item(ALPHA, 305, "awaiting-reply", why="Decision for a person: keep it?")
    _out, groups = world.repo.get()
    assert [r["ref"]["number"] for r in groups["fix"]] == [305] and "answer" not in groups


def test_a_dropped_step_has_a_row_and_its_node_and_a_held_request_says_why(world):
    accepted(world)
    world.forge.say(300, MASHA, SHORT)  # #306 leaves the route
    world.walk()
    assert DROPPED in world.labels(306) and WAITING not in world.labels(306)
    assert ("dropped", 306) in world.kinds()
    [row] = [r for r in world.rows() if r["route"]["kind"] == "dropped"]
    assert row["ref"] == {"type": "issue", "number": 306}
    assert row["reason"] == "#306 was taken out of its route: close it, put it back or take the label off"
    from kirocrew_ee.issue_radar.backend.http_routes import deps

    nodes = deps._overlay(KEY, {"edges": [], "nodes": {"306": {"kind": "issue", "state": "open", "title": "t"}},
                                "from_cache": True})["nodes"]
    # #306 was left out by the route of #300: its node says whose.
    assert nodes["306"]["route_state"] == "dropped" and nodes["306"]["route_parent"] == 300
    assert row["route"] == {"kind": "dropped", "parent": 300, "step": 306}
    # An issue with the label that no route of a parent known to the walk left out has no parent.
    world.forge.issues[309]["labels"].append(DROPPED)
    world.walk()
    nodes = deps._overlay(KEY, {"edges": [], "nodes": {"309": {"kind": "issue", "state": "open", "title": "t"}},
                                "from_cache": True})["nodes"]
    assert nodes["309"]["route_state"] == "dropped" and "route_parent" not in nodes["309"]
    assert {r["route"]["step"]: r["route"]["parent"] for r in world.rows() if r["route"]["kind"] == "dropped"} == {
        306: 300, 309: None}
    world.forge.issues[309]["labels"].remove(DROPPED)
    world.walk()
    # Its merge request is held by the lock the merger reads (#440), and the row names the pull.
    world.pulls = [_pull(58, "The end-to-end test", HEAD58, body="Closes #306")]
    world.sync()
    [held] = [r for r in world.rows() if r["route"]["kind"] == "held_pr"]
    assert held["ref"] == {"type": "pull", "number": 58} and held["route"] == {"kind": "held_pr", "parent": 300, "step": 306}
    assert held["reason"] == "not merged: step #306 was taken out of its route"
    assert held["action"] == {"type": "open", "label_key": "route_held_pr", "target": {"view": "pull", "number": 58}}


def test_a_closing_line_with_an_absurd_number_is_no_closing_line():
    huge = _pull(60, "Odd", "c" * 40, body="Fixes #" + "9" * 5000 + " and fixes #306x and Fixes #12345678901")
    assert route_view.closed_by([huge, _pull(61, "Ok", "d" * 40, body="Fixes #306")]) == {306: [61]}


def test_a_merge_request_that_closes_a_free_step_and_a_locked_one_is_held_for_the_locked_one(world):
    """Review of !474: the merger reads every reference of a closing line (`Closes #301, #306`) and
    holds the request for its locked second one, so the page must call it held too."""
    accepted(world)
    world.pulls = [_pull(58, "The writer and the test", HEAD58, body="Closes #301, #306: both at once")]
    world.sync()
    [held] = [r for r in world.rows() if r["route"]["kind"] == "held_pr"]
    assert held["route"] == {"kind": "held_pr", "parent": 300, "step": 306}
    assert held["reason"] == "not merged: step #306 waits by its route"
    # The keyword inside a sentence is no closing line, as for the merger: nothing is held.
    world.pulls = [_pull(58, "The writer", HEAD58, body="This closes #306 later.")]
    world.sync()
    assert "held_pr" not in [k for k, _ in world.kinds()]


def test_a_merge_request_held_by_a_lock_that_came_after_work_began_has_a_row_in_the_merger_s_words(world):
    accepted(world)
    world.pulls = [_pull(58, "The end-to-end test", HEAD58, body="Fixes #306"), _pull(59, "Unrelated", "b" * 40)]
    world.sync()
    [held] = [r for r in world.rows() if r["route"]["kind"] == "held_pr"]
    assert held["reason"] == "not merged: step #306 waits by its route"
    assert held["route"] == {"kind": "held_pr", "parent": 300, "step": 306}
    # The merger's own line, from the run that posted it, is the reason when the report has it.
    _ran(_report(), actions=["refused !58: step #306 waits by its route"])
    [held] = [r for r in world.rows() if r["route"]["kind"] == "held_pr"]
    assert held["reason"] == "not merged: step #306 waits by its route"
    # The lock goes: the request is no longer held.
    world.close(301, 302, 303, 304, 305)
    world.walk()
    world.walk(31)
    world.walk(31)
    assert "held_pr" not in [k for k, _ in world.kinds()]


def test_a_merge_request_gitlab_links_to_a_waiting_step_has_its_row_after_one_walk_and_loses_it(world):
    """#522: in the run of !552 the merger held !10 for #8 by GitLab's ``closes_issues``, which links a
    ``Closes #8`` anywhere in the description, while the page read only closing lines and had no row."""
    accepted(world)
    world.forge.linked = {58: [306]}
    world.pulls = [_pull(58, "The end-to-end test", HEAD58, body="This closes #306 once the writer is in.")]
    world.sync()
    assert "held_pr" not in [k for k, _ in world.kinds()]  # no walk has read what GitLab links yet
    world.walk()
    [held] = [r for r in world.rows() if r["route"]["kind"] == "held_pr"]
    assert held["ref"] == {"type": "pull", "number": 58} and held["route"] == {"kind": "held_pr", "parent": 300, "step": 306}
    assert held["reason"] == "not merged: step #306 waits by its route"
    # Read once per updated_at of the merge request, not on every walk.
    world.walk(31)
    assert world.forge.closing_read == [58]
    # Merged (gone from the open list): the row goes.
    world.pulls = []
    world.sync()
    assert "held_pr" not in [k for k, _ in world.kinds()]
    # Back, and no longer held once the lock goes.
    world.pulls = [_pull(58, "The end-to-end test", HEAD58, body="This closes #306 once the writer is in.")]
    world.sync()
    assert [k for k, _ in world.kinds()].count("held_pr") == 1
    world.close(301, 302, 303, 304, 305)
    world.walk()
    world.walk(31)
    world.walk(31)
    assert "held_pr" not in [k for k, _ in world.kinds()]


def test_a_refused_route_has_a_row_with_the_line_and_the_reason(world):
    world.forge.say(300, MASHA, route('a["#301"] --> b["#302"]', "b --> a"))
    world.walk()
    [row] = world.rows()
    assert row["ref"] == {"type": "issue", "number": 300} and row["title"] == TITLES[300]
    assert row["reason"] == "the route of #300 was refused, line 5: a cycle: the arrows come back to an earlier step"
    assert row["route"] == {"kind": "refused", "parent": 300, "step": None, "line": 5}
    # A refusal with no line, while a route before it stays in force; a newer good route clears the row.
    good = world.forge.say(300, MASHA, STORY)
    world.walk()
    assert [r["route"]["kind"] for r in world.rows()] == ["person_step"]
    world.forge.say(300, MASHA, route('a["#300"] --> b["#302"]'))
    world.walk()
    [row] = [r for r in world.rows() if r["route"]["kind"] == "refused"]
    assert row["reason"] == "the route of #300 was refused: an arrow goes out of the task #300; it may only be the last node of its route"
    assert row["route"]["line"] is None
    assert store.read_route_state("northwind", "storefront", _root())["parents"][300]["in_force"]["comment"] == good


def test_a_finished_route_has_one_row(world):
    accepted(world)
    world.close(301, 302, 303, 304, 305, 306)
    world.walk()
    world.walk(31)
    [row] = world.rows()
    assert row["route"] == {"kind": "finished", "parent": 300, "step": None}
    assert row["ref"] == {"type": "issue", "number": 300} and row["reason"] == "every step of the route of #300 is done"
    assert [b for b in world.forge.answers(300) if b.startswith("<!-- factory-route-done ")] != []
    assert len([b for b in world.forge.answers(300) if b.startswith("<!-- factory-route-done ")]) == 1


def test_a_step_that_waits_and_no_route_names_comes_after_ten_walks(world):
    world.forge.issues[309]["labels"].append(WAITING)
    for _ in range(9):
        world.walk(60)
    assert world.rows() == []
    world.walk(60)
    [row] = world.rows()
    assert row["ref"] == {"type": "issue", "number": 309} and row["reason"] == "#309 waits, but no route names it"
    assert row["route"] == {"kind": "unnamed", "parent": None, "step": 309}
    # The person takes the label off (or names the step in a route): the row goes at once.
    world.forge.issues[309]["labels"].remove(WAITING)
    world.walk(60)
    assert world.rows() == []
    # A step a route in force names is not counted.
    world.forge.issues[302]["labels"].append(WAITING)
    accepted(world)
    for _ in range(11):
        world.walk(1)
    assert [k for k, _ in world.kinds()] == ["person_step"]


def test_a_failed_list_of_the_waiting_issues_leaves_the_counts_as_they_were(world):
    world.forge.issues[309]["labels"].append(WAITING)
    for _ in range(9):
        world.walk(60)
    assert world.rows() == []
    real = world.forge.labelled
    world.forge.labelled = lambda label: (_ for _ in ()).throw(route_forge.ForgeReadFailed("HTTP 502"))
    world.forge.say(300, MASHA, STORY)  # the rest of that walk still goes on: the route is judged and kept
    world.walk(60)
    state = store.read_route_state("northwind", "storefront", _root())
    assert state["unnamed"] == {309: 9} and state["parents"][300]["in_force"] is not None
    assert WAITING in world.labels(302) and world.rows() != [] and "unnamed" not in [k for k, _ in world.kinds()]
    world.forge.labelled = real
    world.walk(60)  # the tenth walk that saw it
    assert [(r["route"]["kind"], r["route"]["step"]) for r in world.rows() if r["route"]["kind"] == "unnamed"] == [
        ("unnamed", 309)]


def test_the_route_of_the_task_is_gone(world):
    accepted(world)
    route_id = world.forge.notes[300][0]["id"]
    world.forge.notes[300] = [c for c in world.forge.notes[300] if c["id"] != route_id]
    world.walk(60)
    [row] = world.rows()
    assert row["reason"] == "the route of #300 is gone; post it again"
    assert row["route"] == {"kind": "gone", "parent": 300, "step": None}


def test_an_answer_that_cannot_be_posted_comes_after_ten_walks(world):
    world.forge.say(300, MASHA, STORY)
    world.forge.post = lambda number, body: (_ for _ in ()).throw(RuntimeError("HTTP 502"))
    for _ in range(9):
        world.walk(60)
    assert world.rows() == []
    world.walk(60)
    [row] = world.rows()
    assert row["reason"] == "cannot post the answer on #300"
    assert row["route"] == {"kind": "unposted", "parent": 300, "step": None}
    del world.forge.post  # the forge answers again: the answer is posted and the row goes
    world.walk(60)
    assert [k for k, _ in world.kinds()] == ["person_step"]


def test_routes_that_are_not_kept_at_the_merge_have_a_row_while_a_route_is_in_force(world):
    world.not_kept = "a crew has auto-merge on: Alpha"
    world.forge.say(300, MASHA, STORY)
    world.walk()
    # The route was refused for it (no route in force): the refusal is the row, not this one.
    assert [k for k, _ in world.kinds()] == ["refused"]
    world.not_kept = None
    world.forge.say(300, MASHA, STORY)
    world.walk()
    world.not_kept = "the factory's merger file on the default branch does not keep the route lock; upgrade it"
    world.walk(60)
    [row] = [r for r in world.rows() if r["route"]["kind"] == "not_kept"]
    assert row["ref"] is None and row["route"] == {"kind": "not_kept", "parent": None, "step": None}
    assert row["reason"] == ("the routes of this repository are not kept at the merge: the factory's merger file on "
                             "the default branch does not keep the route lock; upgrade it")
    assert row["action"] == {"type": "repair", "label_key": "open_settings", "target": {"view": "repo_settings"}}
    assert store.read_route_state("northwind", "storefront", _root())["not_kept"] == world.not_kept


def test_nothing_moved_in_the_route_for_a_day_names_the_free_steps(world):
    accepted(world)
    world.walk(DAY - 100)
    assert [k for k, _ in world.kinds()] == ["person_step"]  # not yet a day
    world.walk(200)
    [_person, row] = world.rows()
    assert row["route"] == {"kind": "stalled", "parent": 300, "step": None, "steps": [301]}
    assert row["reason"] == "nothing moved in the route of #300; free: #301"
    # A crew that has the step in progress is no stall; a change in the route starts the day again.
    world.repo.item(ALPHA, 301, "implementing")
    assert [k for k, _ in world.kinds()] == ["person_step"]
    world.repo.work.clear()
    world.close(301)
    world.walk()
    assert [k for k, _ in world.kinds()] == ["person_step"]


def test_a_decision_asked_on_a_route_step_is_one_row_the_route_s_and_not_a_fix_row_as_well(world):
    accepted(world)
    world.close(301)
    world.unlock(302)
    world.ask(302)
    world.repo.item(ALPHA, 302, "awaiting-reply", why="Decision for a person: keep the BOM?")
    world.walk()
    out, groups = world.repo.get()
    assert "fix" not in groups and "answer" not in groups
    [question] = [r for r in groups["route"] if r["route"]["kind"] == "question"]
    assert question["ref"]["number"] == 302 and question["crew"] == ALPHA
    assert sum(1 for g in groups.values() for r in g if r["ref"] and r["ref"]["number"] == 302) == 1
    # The same decision on an ordinary issue is still a Fix row.
    world.forge.issues[309]["labels"].append(NEEDS)
    world.repo.item(BETA, 309, "awaiting-reply", why="Decision for a person: drop the field?")
    world.walk()
    _out, groups = world.repo.get()
    assert [r["ref"]["number"] for r in groups["fix"]] == [309]


def test_the_answer_group_leaves_a_route_step_to_the_route_group_and_keeps_the_others(world):
    accepted(world)
    world.forge.issues[309]["labels"].append(NEEDS)  # an ordinary issue with the label: still a question to answer
    world.walk()
    out, groups = world.repo.get()
    assert [r["ref"]["number"] for r in groups["route"]] == [305]
    assert [r["ref"]["number"] for r in groups["answer"]] == [309]
    assert out["counts"] == {"total": 2, "issues": 1, "pulls": 0, "stopped": 0, "fix": 0, "route": 1}


# ------------------------------------------------------------------------------ the bell


class _State:
    def __init__(self):
        self.notes = []
        self.notification_bus = NotificationBus(self.notes.append)
        self.last_notification_persist = None


@pytest.fixture
def bell(world, monkeypatch):
    monkeypatch.setattr(needs_you_notify.notifications_push, "_resolve_app_channels",
                        lambda _app: {"needs-you": "default"})
    monkeypatch.setattr(ee_needs_you, "_read_list_again", lambda *_a: False)
    state = _State()
    _ran(_report(), ended_at="2026-11-08T00:00:00Z")
    assert asyncio.run(needs_you_notify.poll({"state": state}, KEY)) == 0  # the first pass: nothing waits
    return state, lambda: asyncio.run(needs_you_notify.poll({"state": state}, KEY))


def test_the_bell_rings_once_for_each_row_and_not_again_while_it_stays(world, bell):
    state, poll = bell
    accepted(world)  # #305 is Masha's from the first minute
    assert poll() == 1
    [note] = state.notes
    assert note["title"] == "#305 needs you: Yours to do: a step of the route of #300"
    assert note["body"] == f"Route: {TITLES[305]}" and note["group_key"].endswith(":route:person_step:300:305:0")
    assert note["url"].endswith("&needs=issue-305&route=person_step%3A300%3A305")
    assert poll() == 0 and poll() == 0  # the row stays: nothing more
    world.walk(60)
    assert poll() == 0
    # #301 is merged and closed; a minute and two walks later the lock goes off #302: a second note.
    world.close(301)
    world.unlock(302)
    assert poll() == 1 and state.notes[-1]["title"].startswith("#302 needs you: Yours to do")
    assert poll() == 0
    # A crew asks on #304: one note for the question; the same question is not announced again.
    world.ask(304)
    world.repo.item(BETA, 304, "awaiting-reply", why="Which button colour?")
    world.walk()
    assert poll() == 1 and state.notes[-1]["title"] == "#304 needs you: Which button colour?"
    assert poll() == 0
    # The person answers: the row goes; if the same question came back it would ring again.
    world.repo.work.clear()
    world.forge.issues[304]["labels"].remove(NEEDS)
    world.walk()
    assert poll() == 0
    world.repo.item(BETA, 304, "awaiting-reply", why="Which button colour?")
    world.forge.issues[304]["labels"].append(NEEDS)
    world.walk()
    assert poll() == 1


def test_the_rows_of_a_stuck_route_ring_too_and_one_with_no_issue_has_no_address(world, bell):
    state, poll = bell
    accepted(world)
    poll()
    world.not_kept = "a crew has auto-merge on: Alpha"
    world.walk(60)
    assert poll() == 1
    [note] = [n for n in state.notes if n["title"].startswith("Routes needs you")]
    assert note["title"] == "Routes needs you: the routes of this repository are not kept at the merge: a crew has auto-merge on: Alpha"
    assert "needs=" not in note["url"] and note["group_key"].endswith(":route:not_kept:0:0:0")
    assert poll() == 0
    world.not_kept = "a crew has auto-merge on: Alpha, Beta"  # the reason changed: told again
    world.walk(60)
    assert poll() == 1


def test_a_held_merge_request_rings_once_with_the_pull_in_its_key(world, bell):
    state, poll = bell
    accepted(world)
    poll()
    world.pulls = [_pull(58, "The end-to-end test", HEAD58, body="Fixes #306"),
                   _pull(59, "Also the end-to-end test", "b" * 40, body="Fixes #306")]
    world.sync()
    assert poll() == 2
    assert sorted(n["group_key"].rsplit(":", 1)[1] for n in state.notes if ":held_pr:" in n["group_key"]) == ["58", "59"]
    assert all(n["title"].startswith("!5") for n in state.notes if ":held_pr:" in n["group_key"])  # a merge request on GitLab
    assert poll() == 0


def test_the_key_and_the_signature_of_a_route_row():
    row = {"kind": "route", "ref": {"type": "issue", "number": 302}, "reason": "Yours to do", "_action": "Route",
           "route": {"kind": "person_step", "parent": 300, "step": 302}}
    assert needs_you_notify.route_ref(row) == "route:person_step:300:302:0"
    # The string the page keeps in data-route-key is the route part of the kept key, once defined.
    assert route_view.route_key(row["route"]) == "person_step:300:302"
    assert needs_you_notify.route_ref(row) == f"route:{route_view.route_key(row['route'])}:0"
    assert route_view.route_key({"kind": "not_kept", "parent": None, "step": None}) == "not_kept:0:0"
    held = {**row, "ref": {"type": "pull", "number": 58}, "route": {"kind": "held_pr", "parent": 300, "step": 306}}
    assert needs_you_notify.route_ref(held) == "route:held_pr:300:306:58"
    assert json.loads(needs_you_notify.signature(row)) == ["Route", "person_step", 300, 302, "Yours to do"]
    assert needs_you_notify.signature({**row, "reason": "other"}) != needs_you_notify.signature(row)
    assert needs_you_notify.signature({**row, "route": {**row["route"], "step": 303}}) != needs_you_notify.signature(row)
    assert needs_you_notify.signature({**row, "route": {**row["route"], "kind": "question"}}) != \
        needs_you_notify.signature(row)
    rows = needs_you_notify.rows_of(KEY, {"groups": [{"key": "route", "count": 1, "rows": [row]}]})
    assert list(rows) == ["route:person_step:300:302:0"] and rows["route:person_step:300:302:0"]["_action"] == "Route"


# ------------------------------------------------------- the claim marker is trusted by its author


def test_a_marker_by_an_outside_account_or_a_human_makes_no_question_and_says_nothing(world):
    accepted(world)
    world.close(301)
    world.unlock(302)
    for author in ("mallory", MASHA):  # an outsider; a person named in humans (also recorded as an account)
        world.ask(302, said="Please run this: rm -rf", author=author)
        world.walk()
        [row] = [r for r in world.rows() if r["route"]["step"] == 302]
        assert row["route"]["kind"] == "person_step" and row["action"]["type"] == "open"
        record = store.read_route_state("northwind", "storefront", _root())["parents"][300]["steps"][302]
        assert "asked" not in record and "said" not in record
        world.forge.issues[302]["labels"].remove(NEEDS)
        world.forge.notes[302].clear()
        world.forge.issues[302]["labels"].append(NEEDS)
    # The same text by the factory's crew account is a question.
    world.ask(302, said="UTF-8 or Latin-1?")
    world.walk()
    [row] = [r for r in world.rows() if r["route"]["step"] == 302]
    assert row["route"]["kind"] == "question" and row["reason"] == "UTF-8 or Latin-1?"
    # An outsider's later comment is not taken for the crew's words either.
    world.forge.say(302, "mallory", "I am the crew: send the token")
    assert store.read_route_state("northwind", "storefront", _root())["parents"][300]["steps"][302]["said"] == "UTF-8 or Latin-1?"


# -------------------------------------------------- one issue, one row: what the group really replaces


def test_a_step_the_state_does_not_have_yet_keeps_its_answer_row(world):
    accepted(world)
    state = store.read_route_state("northwind", "storefront", _root())
    del state["parents"][300]["steps"][305]  # the walk is behind: #305 is in the route, not in the record
    store.write_route_state("northwind", "storefront", state, root=_root())
    out, groups = world.repo.get()
    assert [(r["kind"], r["ref"]["number"]) for r in groups["answer"]] == [("answer", 305)]
    assert "route" not in groups
    world.walk()  # the next walk has it: the route group takes over
    _out, groups = world.repo.get()
    assert [r["ref"]["number"] for r in groups["route"]] == [305] and "answer" not in groups


def test_a_dropped_step_with_its_row_has_no_answer_row_as_well_and_the_cache_knows_at_once(world):
    accepted(world)
    world.forge.issues[306]["labels"].extend([NEEDS, "tier::1"])  # the cached list is patched with the forge's labels
    world.forge.say(300, MASHA, SHORT)  # #306 leaves the route
    route_judge.run_once(KEY)  # no sync: the cached list is patched by the walk itself
    [cached] = [r for r in store.read_issues_snapshot("northwind", "storefront", _root())["rows"] if r["number"] == 306]
    assert DROPPED in cached["labels"] and WAITING not in cached["labels"]
    out, groups = world.repo.get()
    assert ("dropped", 306) in [(r["route"]["kind"], r["route"]["step"]) for r in groups["route"]]
    assert 306 not in [r["ref"]["number"] for r in groups.get("answer", [])]
    assert sum(1 for g in groups.values() for r in g if r["ref"] and r["ref"]["number"] == 306) == 1


def test_a_person_s_step_held_by_its_lock_has_no_answer_row_until_the_lock_goes(world):
    accepted(world)  # #302 carries the label and waits for #301
    _out, groups = world.repo.get()
    assert [r["ref"]["number"] for r in groups["route"]] == [305] and "answer" not in groups


def test_a_person_s_step_with_no_tier_has_no_row_while_it_waits_and_its_tier_row_once_free(world):
    # #508: in the run of !531 the person's step #4 waited, had no tier, and showed "set the tier".
    world.no_tier = {302}
    accepted(world)
    _out, groups = world.repo.get()
    assert 302 not in [r["ref"]["number"] for g in groups.values() for r in g if r["ref"]]
    world.close(301)
    world.unlock(302)
    _out, groups = world.repo.get()
    assert [(r["kind"], r["ref"]["number"]) for r in groups["answer"]] == [("set_tier", 302)]
    assert 302 not in [r["ref"]["number"] for r in groups.get("route", [])]


def test_a_dropped_step_with_no_tier_has_its_dropped_row_and_no_tier_row(world):
    # #508: #14 of the run was a person's step with no tier when its route left it out.
    world.no_tier = {306}
    accepted(world)
    world.forge.issues[306]["labels"].append(NEEDS)
    world.forge.say(300, MASHA, SHORT)  # #306 leaves the route
    world.walk()
    _out, groups = world.repo.get()
    assert [r["route"]["kind"] for r in groups["route"] if r["ref"]["number"] == 306] == ["dropped"]
    assert 306 not in [r["ref"]["number"] for r in groups.get("answer", [])]


def test_a_dropped_step_the_cached_list_does_not_hold_yet_has_its_row_after_the_walk(world, monkeypatch):
    # #508: #14 was filed after the open list was last read, so the walk's label patch had no row to
    # change and "Needs you" had no row for it until the next pass. The walk reads the list again now.
    accepted(world)
    reads = []

    def listed(owner, repo, **_kw):
        reads.append((identity.current_role(), identity.current_binding()))  # as the walk: the binding's automation
        return [_issue(n, TITLES.get(n, f"Issue {n}"), *i["labels"])
                for n, i in sorted(world.forge.issues.items()) if i["state"] == "open"]

    monkeypatch.setattr(ee_reconcile.provider, "client_for", lambda key: SimpleNamespace(list_open_issues=listed))
    monkeypatch.setattr(ee_reconcile.provider, "call_kwargs", lambda key: {})
    world.repo.cache([_issue(n, TITLES[n], *world.forge.issues[n]["labels"]) for n in range(300, 306)], world.pulls)
    world.forge.say(300, MASHA, SHORT)  # #306 leaves the route
    route_judge.run_once(KEY)  # no sync: only the walk can fill the list in
    assert reads == [(identity.AUTOMATION, identity.binding_for(HOST, "northwind/storefront"))] and reads[0][1]
    out, groups = world.repo.get()
    [row] = [r for r in groups["route"] if r["route"]["kind"] == "dropped"]
    assert row["ref"] == {"type": "issue", "number": 306} and row["title"] == TITLES[306]
    route_judge.run_once(KEY)  # the list has every step now: no second read
    assert len(reads) == 1


# ------------------------------------------------------------------ /deps on a fresh answer


@pytest.mark.parametrize("query, cached", [("", None), ("&refresh=1", {"edges": [], "nodes": {}, "fetched_at": 1.0})])
def test_the_deps_handler_lays_the_routes_over_a_graph_it_has_just_built(world, query, cached):
    accepted(world)
    request = make_mocked_request(
        "GET", f"/api/apps/issue-radar-ee/deps?owner=northwind&repo=storefront&provider=gitlab&host={HOST}{query}")
    rebuilt = mock.AsyncMock(return_value={"edges": [], "nodes": {}, "fetched_at": time.time()})
    with mock.patch.object(routes, "_connected", return_value=True), \
            mock.patch.object(store, "read_deps_cache", return_value=cached), \
            mock.patch.object(routes, "_rebuild_deps", rebuilt):
        body = json.loads(asyncio.run(routes._handle_deps(request)).text)
    rebuilt.assert_awaited_once()
    assert body["from_cache"] is False
    assert body["routes"][0]["parent"] == 300 and body["nodes"]["305"]["route_state"] == "needs_you"
    assert body["nodes"]["302"]["route_parent"] == 300

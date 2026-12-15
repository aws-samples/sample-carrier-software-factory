"""Judging a route (#345, workflow-routes build step 2): who is believed, the answer
posted once as the record, every refusal with its reason, where routes work, the
route in force and its arrows in the dependency store."""

import json

import pytest

from kirocrew_ee.issue_radar.backend import ee_needs_you, route_forge, route_judge, store
from kirocrew_ee.issue_radar.backend.route_judge import Facts

from .test_ee_repo_state import app_data  # noqa: F401 - a fixture

ME = "automation-bot"
MASHA = "masha"
STORY = "\n".join([
    "<!-- factory-route -->",
    "The order of the CSV export.",
    "```mermaid",
    "flowchart LR",
    '  f["#301 export format"] --> ok["#302 Masha reads the format"]',
    '  ok --> w["#303 writer"] & b["#304 download button"]',
    '  cr["#305 bucket and credentials"]',
    '  w & b & cr --> t["#306 end-to-end test"]',
    "```",
])
STORY_EDGES = [[301, 302], [302, 303], [302, 304], [303, 306], [304, 306], [305, 306]]


def route(*lines):
    return "\n".join(["<!-- factory-route -->", "```mermaid", "flowchart LR", *lines, "```"])


class FakeForge:
    """One repository's issues and comments, as the forge would answer."""

    def __init__(self, labels=route_forge.ROUTE_LABELS):
        self.issues = {n: {"state": "open", "labels": [], "is_pr": False} for n in range(301, 310)}
        self.issues[300] = {"state": "open", "labels": ["route: parent"], "is_pr": False}
        self.notes = {n: [] for n in self.issues}
        self.repo_labels = set(labels)
        self.next_id = 1000
        self.read = []
        #: Label writes the forge refuses: ``{(number, label): answer}``.
        self.refuse = {}
        #: The forge's "blocked by" links, ``(blocked, blocker)`` (#349, route_mirror).
        self.blocks = set()
        #: #522: ``{merge request: [issues]}`` the forge links as closed by each, as GitLab's
        #: ``closes_issues``; ``None``: a forge that links none (GitHub). ``closing_read`` counts the reads.
        self.linked = None
        self.closing_read = []

    def closing(self, number):
        self.closing_read.append(number)
        return None if self.linked is None else sorted(self.linked.get(number, []))

    def say(self, number, author, body, edited=False):
        self.next_id += 1
        self.notes[number].append({"id": self.next_id, "author": author, "body": body, "edited": edited,
                                   "created_at": "2026-11-25T10:00:00Z"})
        return self.next_id

    def parents(self):
        return sorted(n for n, i in self.issues.items() if i["state"] == "open" and "route: parent" in i["labels"])

    def labelled(self, label):
        return sorted(n for n, i in self.issues.items() if i["state"] == "open" and label in i["labels"])

    def comments(self, number):
        self.read.append(number)
        return [dict(c) for c in self.notes[number]]

    def issue(self, number):
        found = self.issues.get(number)
        return None if found is None else {**found, "labels": list(found["labels"])}

    def labels(self):
        return set(self.repo_labels)

    def create_label(self, name, colour, description):
        """#576: the label made, ``made`` keeps what it was made with; ``refuse_labels`` refuses."""
        if getattr(self, "refuse_labels", False):
            raise RuntimeError("403 Forbidden")
        self.repo_labels.add(name)
        self.__dict__.setdefault("made", {})[name] = (colour, description)

    def post(self, number, body):
        return self.say(number, ME, body)

    def answers(self, number):
        return [c["body"] for c in self.notes[number] if c["author"] == ME]

    def add_label(self, number, label):
        if (number, label) in self.refuse:
            raise RuntimeError(self.refuse[(number, label)])
        if label not in self.issues[number]["labels"]:
            self.issues[number]["labels"].append(label)

    def remove_label(self, number, label):
        if (number, label) in self.refuse:
            raise RuntimeError(self.refuse[(number, label)])
        if label in self.issues[number]["labels"]:
            self.issues[number]["labels"].remove(label)

    def blocked_by(self, number):
        return {a for b, a in self.blocks if b == number}

    def link(self, number, blocker):
        self.blocks.add((number, blocker))

    def unlink(self, number, blocker):
        self.blocks.discard((number, blocker))


def facts(**kw):
    return Facts(humans=(MASHA, "Ada"), me=ME, **kw)


def test_a_route_by_a_person_is_accepted_and_answered_once():
    forge = FakeForge()
    route_id = forge.say(300, "Masha", STORY)  # the case of a login does not matter
    [parent] = route_judge.walk(forge, facts())
    assert forge.answers(300) == [
        f"<!-- factory-route-reply route={route_id} result=accepted -->\n"
        "Route accepted: 6 steps.\nIt is the first route of this task.\n"
        "#302 waits for #301.\n#303 waits for #302.\n#304 waits for #302.\n#306 waits for #303, #304, #305."]
    assert parent.in_force == {"comment": route_id, "steps": [301, 302, 303, 304, 305, 306], "edges": STORY_EDGES}
    assert parent.held is None
    # A second walk, a second gateway or a walk after a restart reads the answer and posts nothing.
    for _ in range(2):
        [again] = route_judge.walk(forge, facts())
        assert len(forge.answers(300)) == 1
        assert again.in_force == parent.in_force


def test_a_route_on_an_issue_without_the_parent_label_is_not_read():
    forge = FakeForge()
    forge.say(301, MASHA, STORY)
    assert route_judge.walk(forge, facts()) == [route_judge.Parent(300)]
    assert forge.read == [300] and forge.answers(301) == []


@pytest.mark.parametrize("author", ["crew-fireworks", ME])
def test_a_route_by_an_account_outside_humans_gets_no_answer(author):
    forge = FakeForge()
    forge.say(300, author, STORY)
    [parent] = route_judge.walk(forge, facts())
    assert len(forge.answers(300)) == (1 if author == ME else 0)  # only the route itself, never an answer
    assert parent.in_force is None and parent.held is None


def test_an_edited_route_is_refused():
    forge = FakeForge()
    route_id = forge.say(300, MASHA, STORY, edited=True)
    [parent] = route_judge.walk(forge, facts())
    assert forge.answers(300) == [f"<!-- factory-route-reply route={route_id} result=refused -->\n"
                                  "Route refused: edited; post it as a new comment."]
    assert parent.in_force is None


def test_an_accepted_route_edited_later_is_refused_once_and_the_one_before_stays_in_force():
    forge = FakeForge()
    first = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    route_judge.walk(forge, facts())
    second = forge.say(300, MASHA, STORY)
    route_judge.walk(forge, facts())
    forge.notes[300][[c["id"] for c in forge.notes[300]].index(second)]["edited"] = True
    [parent] = route_judge.walk(forge, facts())
    route_judge.walk(forge, facts())
    assert forge.answers(300)[-1] == (f"<!-- factory-route-reply route={second} result=refused -->\n"
                                      "Route refused: edited; post it as a new comment. "
                                      "The route before it stays in force.")
    assert len(forge.answers(300)) == 3
    assert parent.in_force["comment"] == first
    assert parent.held == "the newest route was edited; post it as a new comment"


def test_the_reader_s_refusal_names_the_line():
    forge = FakeForge()
    route_id = forge.say(300, MASHA, route('a["#301"] --> b["#302"]', "b --> a"))
    [parent] = route_judge.walk(forge, facts())
    assert forge.answers(300) == [f"<!-- factory-route-reply route={route_id} result=refused -->\n"
                                  "Route refused, line 5: a cycle: the arrows come back to an earlier step."]
    assert parent.held == "the newest route was refused"


@pytest.mark.parametrize("change, reason, again", [
    (lambda f: f.issues.pop(302), "#302 is not an issue of this repository", True),
    (lambda f: f.issues[302].update(is_pr=True), "#302 is a merge request, not an issue", False),
    (lambda f: f.repo_labels.discard("route: dropped"),
     "the labels route: dropped do not exist in the repository, and this gateway could not make them; make "
     'them with `gh label create "route: dropped" --color D4C5F9 --description "A new route left this step out"`',
     True),
])
def test_each_forge_check_refuses_with_its_reason(change, reason, again):
    forge = FakeForge()
    change(forge)
    route_id = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    route_judge.walk(forge, facts())
    tail = " Post it again when this is fixed." if again else ""
    assert forge.answers(300) == [f"<!-- factory-route-reply route={route_id} result=refused -->\n"
                                  f"Route refused: {reason}.{tail}"]


def test_the_parent_may_be_the_last_node_of_its_route_only():
    """#482: the task may be a node of its own route with no arrow out of it."""
    forge = FakeForge()
    sink = forge.say(300, MASHA, route('a["#301"] --> p["#300"]', 'b["#302"] --> p'))
    [parent] = route_judge.walk(forge, facts())
    assert parent.in_force == {"comment": sink, "steps": [300, 301, 302], "edges": [[301, 300], [302, 300]]}
    assert forge.answers(300)[-1].endswith("#300 waits for #301, #302.")
    forge.say(300, MASHA, route('p["#300"] --> b["#301"]'))
    route_judge.walk(forge, facts())
    assert forge.answers(300)[-1].endswith(
        "Route refused: an arrow goes out of the task #300; it may only be the last node of its route. "
        "The route before it stays in force.")
    forge.say(300, MASHA, route('p["#300"]'))
    [parent] = route_judge.walk(forge, facts())
    assert "Route refused: the route names only the task #300 itself." in forge.answers(300)[-1]
    assert parent.in_force["comment"] == sink


def test_a_step_of_another_route_and_another_route_s_parent_may_be_named():
    """#482: an issue may be in several routes, and a route may wait for another route's parent."""
    forge = FakeForge()
    first = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    route_judge.walk(forge, facts())
    forge.issues[309]["labels"] = ["route: parent"]
    other = forge.say(309, MASHA, route('a["#302"] --> b["#303"]', 'c["#300"] --> b'))
    parents = {p.number: p for p in route_judge.walk(forge, facts())}
    assert parents[300].in_force["comment"] == first
    assert parents[309].in_force == {"comment": other, "steps": [300, 302, 303],
                                     "edges": [[300, 303], [302, 303]]}
    assert forge.answers(309) == [f"<!-- factory-route-reply route={other} result=accepted -->\n"
                                  "Route accepted: 3 steps.\nIt is the first route of this task.\n"
                                  "#302 is also held by the route of #300.\n#303 waits for #300, #302."]


def test_a_route_that_closes_a_cycle_of_two_routes_is_refused_and_names_it():
    """The story of #482: #470's route waits for #380, and a route on #380 would wait for #470."""
    forge = FakeForge()
    forge.issues[309]["labels"] = ["route: parent"]
    forge.say(300, MASHA, route('a["#309"] --> p["#300"]'))
    route_judge.walk(forge, facts())
    late = forge.say(309, MASHA, route('a["#300"] --> p["#309"]'))
    parents = {p.number: p for p in route_judge.walk(forge, facts())}
    assert forge.answers(309) == [f"<!-- factory-route-reply route={late} result=refused -->\n"
                                  "Route refused: #300 and #309 would wait for each other: "
                                  "#300 → #309 → #300 (the route of #300)."]
    assert parents[309].in_force is None and parents[300].in_force["edges"] == [[309, 300]]


def test_two_routes_posted_in_one_walk_that_close_a_cycle_refuse_the_later_comment():
    forge = FakeForge()
    forge.issues[309]["labels"] = ["route: parent"]
    later = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))  # comment ids: made first ...
    earlier = forge.say(309, MASHA, route('a["#302"] --> b["#301"]'))  # ... and second
    forge.notes[300][0]["created_at"] = "2026-11-25T10:05:00Z"  # but #300's route was made later
    parents = {p.number: p for p in route_judge.walk(forge, facts())}
    assert parents[309].in_force["comment"] == earlier and parents[300].in_force is None
    assert forge.answers(300) == [f"<!-- factory-route-reply route={later} result=refused -->\n"
                                  "Route refused: #301 and #302 would wait for each other: "
                                  "#301 → #302 → #301 (the route of #309)."]


def test_a_reopened_parent_whose_route_would_close_a_cycle_is_refused_and_the_running_route_stays():
    forge = FakeForge()
    forge.issues[309]["labels"] = ["route: parent"]
    back = forge.say(309, MASHA, route('a["#302"] --> b["#301"]'))
    last = {p.number: p.in_force for p in route_judge.walk(forge, facts()) if p.in_force}
    forge.issues[309]["state"] = "closed"
    running = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    last = {p.number: p.in_force for p in route_judge.walk(forge, facts(), last) if p.in_force}
    assert last == {300: {"comment": running, "steps": [301, 302], "edges": [[301, 302]]}}
    forge.issues[309]["state"] = "open"  # reopened: its accepted route comes back without a new comment
    parents = {p.number: p for p in route_judge.walk(forge, facts(), last)}
    assert parents[300].in_force["comment"] == running and parents[309].in_force is None
    assert forge.answers(309)[-1] == (f"<!-- factory-route-reply route={back} result=refused -->\n"
                                      "Route refused: #301 and #302 would wait for each other: "
                                      "#301 → #302 → #301 (the route of #300).")


def test_a_route_refused_for_a_cycle_leaves_the_one_before_it_on_the_same_parent_in_force():
    forge = FakeForge()
    forge.issues[309]["labels"] = ["route: parent"]
    before = forge.say(309, MASHA, route('a["#303"] --> b["#304"]'))
    route_judge.walk(forge, facts())
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    last = {p.number: p.in_force for p in route_judge.walk(forge, facts()) if p.in_force}
    forge.say(309, MASHA, route('a["#302"] --> b["#301"]'))  # would close a cycle with #300's
    parents = {p.number: p for p in route_judge.walk(forge, facts(), last)}
    assert parents[309].in_force["comment"] == before and parents[309].held == "the newest route was refused"
    assert "would wait for each other" in forge.answers(309)[-1]


def test_a_cycle_answer_that_cannot_be_posted_keeps_the_route_out_and_is_tried_again():
    forge = FakeForge()
    forge.issues[309]["labels"] = ["route: parent"]
    back = forge.say(309, MASHA, route('a["#302"] --> b["#301"]'))
    route_judge.walk(forge, facts())
    forge.issues[309]["state"] = "closed"
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    last = {p.number: p.in_force for p in route_judge.walk(forge, facts(), {}) if p.in_force}
    forge.issues[309]["state"] = "open"
    real = forge.post
    forge.post = lambda number, body: (_ for _ in ()).throw(RuntimeError("HTTP 502")) if number == 309 else real(number, body)
    parents = {p.number: p for p in route_judge.walk(forge, facts(), last)}
    assert parents[309].in_force is None and parents[309].unposted
    assert parents[300].in_force is not None
    forge.post = real
    parents = {p.number: p for p in route_judge.walk(forge, facts(), last)}
    assert parents[309].in_force is None
    assert forge.answers(309)[-1].startswith(f"<!-- factory-route-reply route={back} result=refused -->")


def test_deleting_the_newest_route_refuses_the_one_that_returns_and_closes_a_cycle():
    forge = FakeForge()
    forge.issues[309]["labels"] = ["route: parent"]
    old = forge.say(309, MASHA, route('a["#302"] --> b["#301"]'))
    route_judge.walk(forge, facts())
    newest = forge.say(309, MASHA, route('a["#303"] --> b["#304"]'))
    last = {p.number: p.in_force for p in route_judge.walk(forge, facts()) if p.in_force}
    running = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    last = {p.number: p.in_force for p in route_judge.walk(forge, facts(), last) if p.in_force}
    assert set(last) == {300, 309} and last[309]["comment"] == newest
    forge.notes[309] = [c for c in forge.notes[309] if c["id"] != newest]
    parents = {p.number: p for p in route_judge.walk(forge, facts(), last)}
    assert parents[300].in_force["comment"] == running and parents[309].in_force is None
    assert forge.answers(309)[-1].startswith(f"<!-- factory-route-reply route={old} result=refused -->\n"
                                             "Route refused: #301 and #302 would wait for each other")


@pytest.mark.parametrize("merger, knows, crews, why", [
    (False, True, [], "the repository is not merged by the factory's merger"),
    (True, False, [], "the factory's merger file on the default branch does not keep the route lock"),
    (True, None, [], "the factory's merger file on the default branch does not keep the route lock"),
    (True, True, ["Bode"], "a crew has auto-merge on: Bode"),
])
def test_a_repository_where_routes_do_not_work_refuses(merger, knows, crews, why):
    not_kept = route_judge.where_routes_work(merger, knows, crews)
    assert not_kept.startswith(why)
    forge = FakeForge()
    forge.say(300, MASHA, STORY)
    [parent] = route_judge.walk(forge, facts(not_kept=not_kept))
    assert forge.answers(300)[0].endswith(
        f"Route refused: routes do not work in this repository: {not_kept}. Post it again when this is fixed.")
    assert parent.in_force is None
    assert route_judge.where_routes_work(True, True, []) is None


def test_routes_stop_working_while_one_is_in_force():
    forge = FakeForge()
    forge.say(300, MASHA, STORY)
    route_judge.walk(forge, facts())
    [parent] = route_judge.walk(forge, facts(not_kept="a crew has auto-merge on: Bode"))
    assert parent.in_force is not None and parent.held == "a crew has auto-merge on: Bode"


def test_the_hidden_answer_line_by_anybody_else_is_ignored():
    forge = FakeForge()
    route_id = forge.say(300, MASHA, STORY)
    forge.say(300, "crew-fireworks", f"<!-- factory-route-reply route={route_id} result=accepted -->\nok")
    forge.say(300, MASHA, f"<!-- factory-route-reply route={route_id} result=refused -->")
    [parent] = route_judge.walk(forge, facts())
    assert len(forge.answers(300)) == 1 and parent.in_force["comment"] == route_id


def test_the_newest_accepted_route_is_in_force_and_its_answer_says_what_changed():
    forge = FakeForge()
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]', 'c["#303"]'))
    route_judge.walk(forge, facts())
    newer = forge.say(300, MASHA, route('a["#301"] --> b["#302"] --> d["#304"]'))
    [parent] = route_judge.walk(forge, facts())
    assert parent.in_force == {"comment": newer, "steps": [301, 302, 304], "edges": [[301, 302], [302, 304]]}
    assert forge.answers(300)[-1].split("\n")[1:] == [
        "Route accepted: 3 steps.", "Against the route before it: added #304; left out #303; new arrows #302 → #304.",
        "#302 waits for #301.", "#304 waits for #302."]
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]', "b --> a"))
    [parent] = route_judge.walk(forge, facts())
    assert parent.in_force["comment"] == newer and parent.held == "the newest route was refused"
    assert forge.answers(300)[-1].endswith("The route before it stays in force.")


def test_a_deleted_route_in_force_holds_the_task():
    forge = FakeForge()
    route_id = forge.say(300, MASHA, STORY)
    route_judge.walk(forge, facts())
    forge.notes[300] = [c for c in forge.notes[300] if c["id"] != route_id]
    [parent] = route_judge.walk(forge, facts())
    assert parent.in_force is None
    assert parent.held == "the route the newest answer names is gone; post it again"
    assert len(forge.answers(300)) == 1


def test_a_failed_post_is_judged_again_on_the_next_walk():
    forge = FakeForge()
    forge.say(300, MASHA, STORY)
    real = forge.post
    forge.post = lambda number, body: (_ for _ in ()).throw(RuntimeError("HTTP 502"))
    [parent] = route_judge.walk(forge, facts())
    assert forge.answers(300) == [] and parent.in_force is None
    forge.post = real
    [parent] = route_judge.walk(forge, facts())
    assert len(forge.answers(300)) == 1 and parent.in_force is not None


def test_a_failed_read_judges_nothing():
    forge = FakeForge()
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    forge.issue = lambda n: (_ for _ in ()).throw(route_forge.ForgeReadFailed("HTTP 500"))
    [parent] = route_judge.walk(forge, facts())
    assert forge.answers(300) == [] and parent.in_force is None


def test_a_parent_whose_comments_cannot_be_read_keeps_its_route_and_the_others_are_judged(monkeypatch, tmp_path):
    forge = FakeForge()
    for parent in (308, 309):
        forge.issues[parent]["labels"] = ["route: parent"]
    first = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    forge.login = lambda: ME
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=(MASHA,), me=me))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    route_judge.run_once(key)
    # Somebody fills #300 with comments (or the forge fails on it): it cannot be read now.
    forge.say(309, MASHA, route('a["#302"] --> b["#303"]'))
    other = forge.say(308, MASHA, route('a["#304"] --> b["#305"]'))
    real = forge.comments
    forge.comments = lambda n: (_ for _ in ()).throw(route_forge.ForgeReadFailed("too many")) if n == 300 else real(n)
    parents = {p.number: p for p in route_judge.run_once(key)}
    assert parents[300].in_force == {"comment": first, "steps": [301, 302], "edges": [[301, 302]]}
    assert parents[300].held == route_judge.UNREAD
    # #302 is a step of #300's route, which still counts; #309 may name it too (#482), and #308,
    # which names nothing of #300, is judged as usual.
    assert "\n#302 is also held by the route of #300.\n" in forge.answers(309)[0]
    assert forge.answers(308)[0].startswith(f"<!-- factory-route-reply route={other} result=accepted -->")
    assert [[e["blocker"], e["blocked"]] for e in store.read_route_edges("o", "r", tmp_path)] == [
        [301, 302], [302, 303], [304, 305]]
    assert set(store.read_routes_in_force("o", "r", tmp_path)) == {300, 308, 309}


def test_the_watcher_judges_routes_before_the_crews_and_a_failure_does_not_stop_them(monkeypatch):
    import asyncio

    from kirocrew_ee.issue_radar.backend import crew_runtime, watch

    monkeypatch.setattr(watch, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(store, "list_connected_repos", lambda: [{"owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(store, "read_repo_settings", lambda *a, **k: {})
    seen = []

    async def sweep(app, key):
        seen.append("sweep")
        return {}

    async def nothing(*a, **k):
        return None

    def routes(key):
        seen.append("routes")
        raise RuntimeError("the forge is down")

    monkeypatch.setattr(crew_runtime, "sweep_repo", sweep)
    monkeypatch.setattr(route_judge, "run_once", routes)
    monkeypatch.setattr(watch.needs_you_notify, "poll", nothing)
    monkeypatch.setattr(watch.ee_reconcile, "is_due", lambda key: False)
    monkeypatch.setattr(watch.ci_watch, "opted_in", lambda settings, key: False)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.ee_gateway.drain_pass", nothing)
    asyncio.run(watch._poll_once({"state": None}))
    assert seen == ["routes", "sweep"]


# -- the dependency store ------------------------------------------------------


def test_the_arrows_of_the_route_in_force_are_in_the_store_as_route(tmp_path, monkeypatch):
    nodes = {str(n): {"kind": "issue", "state": "open", "title": ""} for n in (301, 302, 303)}
    store.write_deps_cache("o", "r", [{"blocked": 302, "blocker": 301, "source": "inferred"},
                                      {"blocked": 303, "blocker": 301, "source": "native"}],
                           nodes, root=tmp_path, fetched_at=1.0)
    store.write_route_edges("o", "r", [{"blocked": 302, "blocker": 301}, {"blocked": 303, "blocker": 301},
                                       {"blocked": 309, "blocker": 302}], root=tmp_path)
    graph = store.read_deps_cache("o", "r", tmp_path)
    assert graph["edges"] == [{"blocked": 302, "blocker": 301, "source": "route"},
                              {"blocked": 303, "blocker": 301, "source": "route"}]
    # The graph the forge gave is kept as it was; the route is laid over it on reading.
    raw = json.loads(store.deps_cache_path("o", "r", tmp_path).read_text())
    assert [e["source"] for e in raw["edges"]] == ["inferred", "native"]
    store.write_route_edges("o", "r", [], root=tmp_path)
    assert [e["source"] for e in store.read_deps_cache("o", "r", tmp_path)["edges"]] == ["inferred", "native"]


def test_run_once_writes_the_route_s_arrows(monkeypatch, tmp_path):
    forge = FakeForge()
    forge.say(300, MASHA, STORY)
    forge.login = lambda: ME
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=(MASHA,), me=me))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    [parent] = route_judge.run_once(key)
    assert parent.in_force is not None
    assert [[e["blocker"], e["blocked"]] for e in store.read_route_edges("o", "r", tmp_path)] == STORY_EDGES
    # Nobody named in humans any more: no route counts, and its arrows are gone from the store.
    forge.read.clear()
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=(), me=me))
    assert route_judge.run_once(key) is None and forge.read == []
    assert store.read_route_edges("o", "r", tmp_path) == []


@pytest.mark.parametrize("merger, knows", [
    ("KNOWS_ROUTE_LOCK = 2\nprint('merger')\n", True),
    ("KNOWS_ROUTE_LOCK = True\nprint('a merger that held by the old label names')\n", False),
    ("print('an old merger')\n", False),
    ("# KNOWS_ROUTE_LOCK = 2\n", False),
    (None, False),
])
def test_the_facts_say_whether_the_merger_file_keeps_the_lock(app_data, tmp_path, merger, knows):  # noqa: F811
    wt = tmp_path / "wt"
    (wt / "factory").mkdir(parents=True)
    (wt / "factory.yml").write_text("humans: [masha]\n")
    if merger is not None:
        (wt / "factory" / "factory-merger.py").write_text(merger)
    assert ee_needs_you.knows_route_lock("storefront") is None
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.knows_route_lock("storefront") is knows


@pytest.mark.parametrize("step, crews, why", [
    ({"kind": "command", "run": ["python3", "factory/factory-merger.py"]}, [], None),
    ({"kind": "builtin", "rules_file": ".issue-radar/merge-rule.yml"}, [], "the repository is not merged"),
    (None, [], "the repository is not merged"),
    ({"kind": "command", "run": ["python3", "factory/factory-merger.py"]},
     [{"name": "Bode", "auto_merge": True}, {"name": "Fireworks", "auto_merge": False}], "a crew has auto-merge on: Bode"),
])
def test_repo_facts_read_the_merger_step_the_merger_file_and_the_crews(monkeypatch, step, crews, why):
    from kirocrew_ee.issue_radar.backend import crew_store, ee_steps

    monkeypatch.setattr(ee_needs_you, "decides", lambda binding: {"humans": ["masha"]})
    monkeypatch.setattr(ee_needs_you, "knows_route_lock", lambda binding: True)
    monkeypatch.setattr(ee_steps, "load_steps", lambda: {"b1": {"merger": step} if step else {}})
    monkeypatch.setattr(crew_store, "list_crews", lambda owner, repo, scope: crews)
    monkeypatch.setattr(store, "provider_root", lambda **kw: None)
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    got = route_judge.repo_facts(key, "b1", ME)
    assert got.humans == ("masha",) and got.me == ME
    assert (got.not_kept or "").startswith(why or "") and (got.not_kept is None) == (why is None)


@pytest.mark.parametrize("source, why", [(True, None), (False, "the repository is not merged")])
def test_a_step_running_the_merger_s_source_merges_only_the_factory_s_own_repository(monkeypatch, source, why):
    """#576: a step that runs merger/factory-merger.py is the factory's merger where the last step run
    found the T5 path merger/** in factory.yml, and another merger where it did not."""
    from kirocrew_ee.issue_radar.backend import crew_store, ee_steps

    step = {"kind": "command", "run": ["python3", "-I", "merger/factory-merger.py", "--once"]}
    monkeypatch.setattr(ee_needs_you, "decides", lambda binding: {"humans": ["masha"]})
    monkeypatch.setattr(ee_needs_you, "knows_route_lock", lambda binding: True)
    monkeypatch.setattr(ee_needs_you, "is_source", lambda binding: source)
    monkeypatch.setattr(ee_steps, "load_steps", lambda: {"b1": {"merger": step}})
    monkeypatch.setattr(crew_store, "list_crews", lambda owner, repo, scope: [])
    monkeypatch.setattr(store, "provider_root", lambda **kw: None)
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    got = route_judge.repo_facts(key, "b1", ME)
    assert (got.not_kept or "").startswith(why or "") and (got.not_kept is None) == (why is None)


def _run_once_on(monkeypatch, tmp_path, forge, not_kept=None):
    forge.login = lambda: ME
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts",
                        lambda key, binding, me: Facts(humans=(MASHA,), me=me, not_kept=not_kept))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    return route_judge.run_once(key)


def test_a_walk_makes_the_missing_route_labels(monkeypatch, tmp_path):
    """#576: a repository set up before routes has no route label; the walk makes the three, with
    go-live's colours and descriptions, and the route is then accepted."""
    forge = FakeForge(labels=())
    forge.say(300, MASHA, STORY)
    [parent] = _run_once_on(monkeypatch, tmp_path, forge)
    assert forge.made == route_forge.ROUTE_LABEL_SPECS
    assert parent.in_force is not None
    assert forge.answers(300)[0].splitlines()[1].startswith("Route accepted")


def test_a_walk_makes_no_label_where_routes_do_not_work(monkeypatch, tmp_path):
    forge = FakeForge(labels=())
    _run_once_on(monkeypatch, tmp_path, forge, not_kept="the repository is not merged by the factory's merger")
    assert forge.repo_labels == set() and not hasattr(forge, "made")


def test_labels_the_walk_may_not_make_are_named_with_the_lines_that_make_them(monkeypatch, tmp_path):
    """#576: the forge refuses the writes; the answer names each missing label and the glab line."""
    forge = FakeForge(labels=("route: parent",))
    forge.refuse_labels = True
    forge.key = type("Key", (), {"provider": route_forge.provider.GITLAB, "owner": "o", "repo": "r"})()
    route_id = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    _run_once_on(monkeypatch, tmp_path, forge)
    assert forge.answers(300) == [
        f"<!-- factory-route-reply route={route_id} result=refused -->\n"
        "Route refused: the labels route: waiting, route: dropped do not exist in the repository, and this "
        'gateway could not make them; make them with `glab label create --name "route: waiting" --color "#FBCA04" '
        '--description "An earlier step of the route is open" -R o/r`; `glab label create --name "route: dropped" '
        '--color "#D4C5F9" --description "A new route left this step out" -R o/r`. Post it again when this is '
        'fixed.']


def test_the_github_lines_name_the_repository():
    """#576: the lines work from any folder (the GPT review's advisory on round 1 of !605)."""
    assert route_forge.label_lines("github", ["route: parent"], "o/r") == \
        '`gh label create "route: parent" --color 0052CC --description "The task of a route" --repo o/r`'



def test_the_route_labels_are_the_ones_go_live_makes():
    """#576: the walk makes the labels with the names, colours and descriptions of go-live.md."""
    from pathlib import Path

    import kirocrew_ee

    go_live = Path(kirocrew_ee.__file__).resolve().parents[4] / "skills" / "kirocrew-factory" / "go-live.md"
    if not go_live.is_file():
        pytest.skip("EE installed outside the installer's checkout")
    text = go_live.read_text()
    for name, (colour, description) in route_forge.ROUTE_LABEL_SPECS.items():
        assert f'gh label create "{name}" --color {colour} --description "{description}"' in text
    assert tuple(route_forge.ROUTE_LABEL_SPECS) == route_forge.ROUTE_LABELS


def test_the_forges_make_a_label_with_its_colour(monkeypatch):
    """#576: GitLab takes the colour with its #, GitHub without."""
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    monkeypatch.setattr(route_forge.provider, "client_for", lambda key: None)
    monkeypatch.setattr(route_forge.provider, "call_kwargs", lambda key: {"host": "gitlab.example"})
    calls = []
    gl = route_forge.GitLabRoutes(key)
    monkeypatch.setattr(gl, "_api", lambda path, **kw: calls.append((path, kw)))
    monkeypatch.setattr(gl, "_project", lambda: "o%2Fr")
    gl.create_label("route: parent", "0052CC", "The task of a route")
    gh = route_forge.GitHubRoutes(key)
    monkeypatch.setattr(gh, "_write", lambda method, path, payload: calls.append((method, path, payload)))
    gh.create_label("route: parent", "0052CC", "The task of a route")
    assert calls == [
        ("projects/o%2Fr/labels", {"method": "POST", "body": {"name": "route: parent", "color": "#0052CC",
                                                              "description": "The task of a route"}}),
        ("POST", "repos/o/r/labels", {"name": "route: parent", "color": "0052CC",
                                      "description": "The task of a route"})]


def test_where_routes_do_not_work_that_is_the_reason_not_the_labels():
    """#576: the walk makes no label where routes do not work, so the refusal names that, not the labels
    (the GPT review's advisory on round 2 of !605)."""
    forge = FakeForge(labels=("route: parent",))
    route_id = forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    route_judge.walk(forge, facts(not_kept="a crew has auto-merge on: Bode"))
    assert forge.answers(300) == [f"<!-- factory-route-reply route={route_id} result=refused -->\n"
                                  "Route refused: routes do not work in this repository: a crew has auto-merge on: "
                                  "Bode. Post it again when this is fixed."]

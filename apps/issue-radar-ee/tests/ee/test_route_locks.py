"""Keeping the labels of a route (#439, workflow-routes build step 3): the lock on at
once and off only after the wait, never off while the task is held, read from the forge,
``route: dropped`` once, "every step is done" once, a refused write tried again and shown
in "Needs you", and two gateways writing the same labels."""

import pytest

from kirocrew_ee.issue_radar.backend import ee_needs_you, route_forge, route_judge, route_locks, store
from kirocrew_ee.issue_radar.backend.route_judge import Facts
from kirocrew_ee.issue_radar.backend.route_locks import DROPPED, WAITING, Counter

from .test_route_judge import MASHA, ME, FakeForge, facts, route

CHAIN = route('a["#301"] --> b["#302"]', 'b --> c["#303"]')  # 301 -> 302 -> 303


@pytest.fixture(autouse=True)
def _fresh_counters():
    route_locks._COUNTERS.clear()
    yield
    route_locks._COUNTERS.clear()


def walk(forge, counter, now):
    parents = route_judge.walk(forge, facts())
    return route_locks.keep(forge, parents, ME, counter, now=now, unread=route_judge.UNREAD)


def labels(forge, number):
    return forge.issues[number]["labels"]


def close(forge, *numbers):
    for n in numbers:
        forge.issues[n]["state"] = "closed"


def done_notes(forge):
    return [b for b in forge.answers(300) if b.startswith("<!-- factory-route-done ")]


def test_a_lock_goes_on_at_once():
    forge = FakeForge()
    forge.say(300, MASHA, CHAIN)
    kept = walk(forge, Counter(), 0.0)
    assert kept.put == [302, 303]
    assert labels(forge, 301) == [] and labels(forge, 302) == [WAITING] and labels(forge, 303) == [WAITING]
    # Nothing more to write on the next walk.
    assert walk(forge, Counter(), 1.0).put == []


def test_a_lock_goes_on_also_while_the_task_is_held():
    forge = FakeForge()
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    walk(forge, Counter(), 0.0)
    forge.say(300, MASHA, route('a["#300"] --> b["#302"]'))  # refused: an arrow out of the parent
    forge.issues[302]["labels"] = []
    kept = walk(forge, Counter(), 1.0)
    assert kept.put == [302] and labels(forge, 302) == [WAITING]


def test_a_lock_comes_off_only_after_the_wait_counted_from_the_first_walk_that_saw_it():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    close(forge, 301)
    walk(forge, counter, 100.0)  # the first walk that sees #302 locked and free
    walk(forge, counter, 159.0)  # two walks, 59 s: not yet
    assert WAITING in labels(forge, 302)
    kept = walk(forge, counter, 160.0)
    assert kept.freed == [302] and labels(forge, 302) == []
    assert labels(forge, 303) == [WAITING]  # #302 is still open


def test_one_walk_is_not_enough_however_long_it_waits():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    close(forge, 301)
    walk(forge, counter, 10.0)
    assert WAITING in labels(forge, 302)
    walk(forge, counter, 10_000.0)
    assert WAITING not in labels(forge, 302)


def test_the_count_starts_again_when_the_step_is_not_free_on_a_walk_and_after_a_restart():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    close(forge, 301)
    walk(forge, counter, 10.0)
    forge.issues[301]["state"] = "open"  # opened again
    walk(forge, counter, 40.0)
    close(forge, 301)
    walk(forge, counter, 50.0)
    walk(forge, counter, 80.0)  # 30 s since the count started again
    assert WAITING in labels(forge, 302)
    # A restart: a new counter, and the count starts again.
    walk(forge, Counter(), 200.0)
    assert WAITING in labels(forge, 302)


def test_a_lock_on_a_free_step_just_before_a_new_route_is_still_there_when_it_is_judged():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    close(forge, 301)
    walk(forge, counter, 10.0)
    walk(forge, counter, 50.0)
    # A new route with the same steps, posted now; the forge cannot answer for it on this walk.
    forge.say(300, MASHA, CHAIN.replace("```mermaid", "Again.\n```mermaid"))
    real = forge.issue
    forge.issue = lambda n: (_ for _ in ()).throw(route_forge.ForgeReadFailed("HTTP 502"))
    parents = route_judge.walk(forge, facts())
    forge.issue = real
    assert parents[0].held == "the newest route is not judged yet"
    route_locks.keep(forge, parents, ME, counter, now=80.0)
    assert WAITING in labels(forge, 302)
    # Judged and accepted: the count starts again under the new route.
    walk(forge, counter, 90.0)
    assert WAITING in labels(forge, 302)
    walk(forge, counter, 120.0)
    assert WAITING in labels(forge, 302)
    walk(forge, counter, 150.0)
    assert WAITING not in labels(forge, 302)


def test_never_off_while_the_newest_route_is_refused():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    close(forge, 301)
    forge.say(300, MASHA, route('a["#300"] --> b["#302"]'))
    for now in (10.0, 100.0, 1000.0, 10_000.0):
        walk(forge, counter, now)
    assert WAITING in labels(forge, 302)
    assert "Route refused: an arrow goes out of the task #300; it may only be the last node of its route. The route before it stays in force." in forge.answers(300)[-1]


def test_a_step_whose_earlier_step_cannot_be_read_is_not_free():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    close(forge, 301)
    real = forge.issue
    forge.issue = lambda n: (_ for _ in ()).throw(route_forge.ForgeReadFailed("HTTP 500")) if n == 301 else real(n)
    for now in (10.0, 100.0, 1000.0):
        walk(forge, counter, now)
    assert WAITING in labels(forge, 302)


def test_the_states_are_read_from_the_forge_with_the_dependency_cache_stale(monkeypatch, tmp_path):
    forge = FakeForge()
    forge.say(300, MASHA, CHAIN)
    forge.login = lambda: ME
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=(MASHA,), me=me))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    # The dependency cache says #301 is open, and is old; it must not be read.
    nodes = {str(n): {"kind": "issue", "state": "open", "title": ""} for n in (301, 302, 303)}
    store.write_deps_cache("o", "r", [], nodes, root=tmp_path, fetched_at=1.0)
    monkeypatch.setattr(store, "read_deps_cache", lambda *a, **k: pytest.fail("the dependency cache was read"))
    clock = iter([0.0, 10.0, 70.0])
    monkeypatch.setattr(route_locks.time, "time", lambda: next(clock))
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    route_judge.run_once(key)
    assert labels(forge, 302) == [WAITING]
    close(forge, 301)
    route_judge.run_once(key)
    route_judge.run_once(key)
    assert labels(forge, 302) == [] and labels(forge, 303) == [WAITING]


def test_the_walk_tells_the_crews_that_routes_are_judged_and_which_steps_it_freed(monkeypatch, tmp_path):
    """#346: ``run_once`` hands the crews what the claim check and the sweep read."""
    forge = FakeForge()
    forge.say(300, MASHA, CHAIN)
    forge.login = lambda: ME
    humans = [(MASHA,)]
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=humans[0], me=me))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    monkeypatch.setattr(route_locks, "_ROUTED", {})
    monkeypatch.setattr(route_locks, "_FREED", {})
    clock = iter([0.0, 10.0, 70.0])
    monkeypatch.setattr(route_locks.time, "time", lambda: next(clock))
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    repo = "gitlab.example/o/r"
    assert route_locks.routes_on(repo) is None  # no walk yet
    route_judge.run_once(key)
    assert route_locks.routes_on(repo) is True and route_locks.take_freed(repo) == set()
    close(forge, 301)
    route_judge.run_once(key)
    route_judge.run_once(key)  # 70 s, two walks: #302 is freed
    assert route_locks.take_freed(repo) == {302}
    assert route_locks.take_freed(repo) == set()
    humans[0] = ()
    assert route_judge.run_once(key) is None
    assert route_locks.routes_on(repo) is False


def test_a_dropped_step_is_labelled_once_and_not_again_after_a_person_takes_the_label_off():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    assert labels(forge, 303) == [WAITING]
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    walk(forge, counter, 10.0)
    assert labels(forge, 303) == [DROPPED]
    assert "left out #303" in forge.answers(300)[-1]
    forge.issues[303]["labels"] = []  # a person takes it off
    for now in (20.0, 100.0, 200.0):
        walk(forge, counter, now)
    assert labels(forge, 303) == []


def test_a_dropped_step_named_again_loses_the_label():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    walk(forge, counter, 10.0)
    forge.say(300, MASHA, CHAIN.replace("```mermaid", "Back.\n```mermaid"))
    kept = walk(forge, counter, 20.0)
    assert kept.named == [303] and labels(forge, 303) == [WAITING]


def test_a_closed_step_that_is_left_out_gets_nothing():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]', 'c["#303"]'))
    walk(forge, counter, 0.0)
    close(forge, 303)
    forge.issues[303]["labels"] = ["bug"]
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    walk(forge, counter, 10.0)
    assert labels(forge, 303) == ["bug"]


def test_a_refused_dropped_label_holds_the_answer_and_is_tried_again():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, CHAIN)
    walk(forge, counter, 0.0)
    forge.say(300, MASHA, route('a["#301"] --> b["#302"]'))
    forge.refuse[(303, DROPPED)] = "HTTP 403: forbidden"
    answers = len(forge.answers(300))
    problems = {}
    route_judge.walk(forge, facts(), problems=problems)
    assert problems == {303: "HTTP 403: forbidden"} and len(forge.answers(300)) == answers
    forge.refuse.clear()
    walk(forge, counter, 10.0)
    assert labels(forge, 303) == [DROPPED] and len(forge.answers(300)) == answers + 1


def test_every_step_is_done_is_posted_once_also_after_a_restart_and_with_two_gateways():
    forge = FakeForge()
    route_id = forge.say(300, MASHA, CHAIN)
    walk(forge, Counter(), 0.0)
    close(forge, 301, 302, 303)
    one, two = Counter(), Counter()
    kept = walk(forge, one, 10.0)
    assert kept.done == [300]
    walk(forge, two, 11.0)       # a second gateway
    walk(forge, Counter(), 12.0)  # a restart
    walk(forge, one, 13.0)
    assert done_notes(forge) == [f"<!-- factory-route-done route={route_id} -->\nEvery step of the route is done."]


def test_every_step_is_done_waits_while_the_comments_cannot_be_read():
    forge = FakeForge()
    forge.say(300, MASHA, CHAIN)
    parents = route_judge.walk(forge, facts())
    close(forge, 301, 302, 303)
    held = [route_judge.Parent(300, in_force=parents[0].in_force, held=route_judge.UNREAD)]
    assert route_locks.keep(forge, held, ME, Counter(), now=1.0, unread=route_judge.UNREAD).done == []
    assert done_notes(forge) == []


def test_a_refused_label_write_is_tried_again_and_gives_a_row(monkeypatch, tmp_path):
    forge = FakeForge()
    forge.say(300, MASHA, CHAIN)
    forge.login = lambda: ME
    forge.refuse[(302, WAITING)] = "HTTP 403: 403 Forbidden"
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=(MASHA,), me=me))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    route_judge.run_once(key)
    assert labels(forge, 302) == [] and labels(forge, 303) == [WAITING]
    assert store.read_route_problems("o", "r", tmp_path) == {302: "HTTP 403: 403 Forbidden"}
    [row] = ee_needs_you._route_label_rows("o", "r", tmp_path, [{"number": 302, "title": "Masha reads the format"}])
    assert row["kind"] == "fix" and row["ref"] == {"type": "issue", "number": 302}
    assert row["title"] == "Masha reads the format" and row["fix"] == {"kind": "route_labels"}
    assert row["reason"] == "cannot write the route's labels: HTTP 403: 403 Forbidden"
    assert row["action"]["type"] == "fix" and row["at"]
    # The next walk tries again; the forge takes it, and the row is gone.
    forge.refuse.clear()
    route_judge.run_once(key)
    assert labels(forge, 302) == [WAITING]
    assert store.read_route_problems("o", "r", tmp_path) == {}
    assert ee_needs_you._route_label_rows("o", "r", tmp_path, []) == []


def test_two_gateways_write_the_same_labels():
    def run(gateways):
        forge = FakeForge()
        forge.say(300, MASHA, CHAIN)
        counters = [Counter() for _ in range(gateways)]
        seen = []
        for i, now in enumerate((0.0, 10.0, 40.0, 75.0, 80.0, 200.0, 260.0, 330.0)):
            if now == 10.0:
                close(forge, 301)
            if now == 200.0:
                close(forge, 302)
            for counter in counters:
                walk(forge, counter, now + 0.5 * counters.index(counter))
            seen.append({n: sorted(labels(forge, n)) for n in (301, 302, 303)})
        return seen, forge

    one, _ = run(1)
    two, forge = run(2)
    assert one == two
    assert two[-1] == {301: [], 302: [], 303: []}
    assert len(forge.answers(300)) == 1  # one answer, no "done": #303 is open


def test_a_walk_that_keeps_no_labels_starts_the_count_again(monkeypatch, tmp_path):
    """Review of !468, F1: a step seen free once, a walk with nobody in humans, then humans
    again after the wait: the first walk after it does not take the lock off."""
    forge = FakeForge()
    forge.say(300, MASHA, CHAIN)
    forge.login = lambda: ME
    humans = [(MASHA,)]
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=humans[0], me=me))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    clock = iter([0.0, 10.0, 100.0, 110.0, 200.0])
    monkeypatch.setattr(route_locks.time, "time", lambda: next(clock))
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    route_judge.run_once(key)
    close(forge, 301)
    route_judge.run_once(key)  # #302 seen locked and free once
    store.write_route_problems("o", "r", {303: "HTTP 403"}, root=tmp_path)
    humans[0] = ()
    assert route_judge.run_once(key) is None
    assert store.read_route_problems("o", "r", tmp_path) == {}
    humans[0] = (MASHA,)
    route_judge.run_once(key)  # 100 s after the first free walk, but the count started again
    assert labels(forge, 302) == [WAITING]
    route_judge.run_once(key)  # two walks, 10 s
    assert labels(forge, 302) == [WAITING]
    route_judge.run_once(key)
    assert labels(forge, 302) == []


def test_a_failed_walk_starts_the_count_again(monkeypatch, tmp_path):
    forge = FakeForge()
    forge.say(300, MASHA, CHAIN)
    forge.login = lambda: ME
    monkeypatch.setattr(route_forge, "for_repo", lambda key: forge)
    monkeypatch.setattr("kirocrew_ee.issue_radar.backend.identity.binding_for", lambda host, project: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, binding, me: Facts(humans=(MASHA,), me=me))
    monkeypatch.setattr(store, "provider_root", lambda **kw: tmp_path)
    clock = iter([0.0, 10.0, 100.0, 110.0])
    monkeypatch.setattr(route_locks.time, "time", lambda: next(clock))
    key = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()
    route_judge.run_once(key)
    close(forge, 301)
    route_judge.run_once(key)
    real = forge.parents
    forge.parents = lambda: (_ for _ in ()).throw(route_forge.ForgeReadFailed("HTTP 502"))
    assert route_judge.run_once(key) is None
    forge.parents = real
    route_judge.run_once(key)
    assert labels(forge, 302) == [WAITING]


# ── routes that share steps (#482) ─────────────────────────────────────────


def _second_parent(forge, number=309):
    forge.issues[number]["labels"] = ["route: parent"]
    return number


def test_the_parent_as_the_last_node_waits_and_is_freed():
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, route('a["#301"] --> p["#300"]'))
    walk(forge, counter, 0.0)
    assert WAITING in labels(forge, 300) and "route: parent" in labels(forge, 300)
    close(forge, 301)
    walk(forge, counter, 100.0)
    kept = walk(forge, counter, 200.0)
    assert kept.freed == [300] and WAITING not in labels(forge, 300) and "route: parent" in labels(forge, 300)


def test_a_step_in_two_routes_stays_locked_until_both_free_it():
    forge, counter = FakeForge(), Counter()
    other = _second_parent(forge)
    forge.say(300, MASHA, route('a["#301"] --> s["#303"]'))
    forge.say(other, MASHA, route('a["#302"] --> s["#303"]'))
    walk(forge, counter, 0.0)
    assert labels(forge, 303) == [WAITING]
    close(forge, 301)  # #300's route frees it; #309's still holds it
    for now in (100.0, 200.0, 300.0):
        assert 303 not in walk(forge, counter, now).freed
    assert labels(forge, 303) == [WAITING]
    close(forge, 302)
    walk(forge, counter, 400.0)
    assert walk(forge, counter, 500.0).freed == [303] and labels(forge, 303) == []


def test_a_step_dropped_from_one_of_two_routes_gets_no_dropped_label():
    forge, counter = FakeForge(), Counter()
    other = _second_parent(forge)
    forge.say(300, MASHA, route('a["#301"] --> s["#303"]'))
    forge.say(other, MASHA, route('a["#302"] --> s["#303"]'))
    walk(forge, counter, 0.0)
    forge.say(300, MASHA, route('a["#301"] --> b["#304"]'))  # #303 leaves #300's route only
    walk(forge, counter, 1.0)
    assert DROPPED not in labels(forge, 303) and labels(forge, 303) == [WAITING]
    forge.say(other, MASHA, route('a["#302"] --> b["#305"]'))  # and now its last route
    walk(forge, counter, 2.0)
    assert DROPPED in labels(forge, 303) and WAITING not in labels(forge, 303)


def test_a_route_that_waits_for_another_route_s_parent_is_freed_when_that_parent_closes():
    forge, counter = FakeForge(), Counter()
    other = _second_parent(forge)
    forge.say(other, MASHA, route('a["#301"] --> b["#302"]'))
    forge.say(300, MASHA, route(f'o["#{other}"] --> s["#304"]'))
    walk(forge, counter, 0.0)
    assert labels(forge, 304) == [WAITING]
    close(forge, other)  # closed: no longer walked as a parent, and #304 is free
    walk(forge, counter, 100.0)
    assert walk(forge, counter, 200.0).freed == [304] and labels(forge, 304) == []


def test_a_closed_parent_that_was_its_own_last_node_gets_every_step_is_done():
    """#482: closing the task, the last step of its own route, takes it out of the parents the
    forge lists; the walk still reads it once more and posts "every step is done" once."""
    forge, counter = FakeForge(), Counter()
    forge.say(300, MASHA, route('a["#301"] --> p["#300"]'))
    parents = route_judge.walk(forge, facts())
    route_locks.keep(forge, parents, ME, counter, now=0.0, unread=route_judge.UNREAD)
    last = {p.number: p.in_force for p in parents if p.in_force}
    close(forge, 301, 300)
    for now in (100.0, 200.0):
        parents = route_judge.walk(forge, facts(), last)
        route_locks.keep(forge, parents, ME, counter, now=now, unread=route_judge.UNREAD)
        last = {p.number: p.in_force for p in parents if p.in_force} or last
    assert len(done_notes(forge)) == 1
    assert route_judge.walk(forge, facts(), last) == []  # told: not read again

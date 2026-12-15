"""#346 (routes, build step 4): a crew is not given a step that has to wait, is refused if
it tries to take one, and is woken when the step becomes free.

Design ``docs/designs/workflow-routes.md``, section 3 "The lock keeps a crew from taking the
step" and "Freeing a step", section 9 "Work in flight", decisions D7, D11, D12.
"""

from __future__ import annotations

from unittest import mock

import pytest
from test.eefork.ee_issue_radar_crew_routes_helpers import OWNER, REPO, _CrewRouteCase, _payload
from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    _app,
    _crew,
    _FakeState,
    _item,
    _isolated_crew_log,
    _private_sel_root_per_test,
)
from test.eefork.test_issue_radar_crew_runtime_wake import _KEY, _WakeClient

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_runtime_prompt, provider, route_judge, route_locks, store

WAITING, DROPPED, PARENT = "route: waiting", "route: dropped", "route: parent"
REPO_ID = f"{_KEY.host}/{_KEY.owner}/{_KEY.repo}"  # the sweep's repository
ROUTES_REPO_ID = f"github.com/{OWNER}/{REPO}"  # the claim route's


@pytest.fixture(autouse=True)
def _fresh_route_memory():
    for kept in (route_locks._FREED, route_locks._LABELLED, route_locks._ROUTED):
        kept.clear()
    yield
    for kept in (route_locks._FREED, route_locks._LABELLED, route_locks._ROUTED):
        kept.clear()


@pytest.fixture(autouse=True)
def _a_crew_that_cannot_take_one():
    """EE #446: a crew that can take an issue is woken again for free issues it was told
    about; these tests are about the first wake (test_crew_wake_gitlab.py has the rest)."""
    with mock.patch.object(cr, "_can_take", return_value=False):
        yield


# ── not offered, and woken when freed ───────────────────────────────────────


async def _sweep(tmp_path, client, started=True):
    wake = mock.AsyncMock(return_value=started)
    with (
        mock.patch.object(provider, "client_for", return_value=client),
        mock.patch.object(cr.provider, "client_for", return_value=client),
        mock.patch.object(cr, "wake_crew", new=wake),
    ):
        await cr.sweep_repo(_app(_FakeState()), _KEY, tmp_path)
    return sorted(c.args[4] for c in wake.await_args_list)


@pytest.mark.asyncio
async def test_a_locked_step_a_left_out_step_and_a_parent_are_not_offered(tmp_path):
    _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(1, ["factory"])  # backlog at first look: seeded, nobody woken
    assert await _sweep(tmp_path, client) == []
    client.add_issue(2, ["factory", WAITING])
    client.add_issue(3, ["factory", PARENT])
    client.add_issue(4, ["factory", DROPPED])
    client.add_issue(5, ["factory"])
    assert await _sweep(tmp_path, client) == ["#5 scope-label"]


@pytest.mark.asyncio
async def test_a_parent_that_is_the_last_node_of_its_own_route_is_offered_once_freed(tmp_path):
    """#482: #3 waits as the last node of its own route; once freed, its ``route: parent`` does
    not keep the crews off it. #4, a parent that is no node of its route, stays held."""
    _crew(tmp_path, labels=["factory"])
    store.write_route_edges(_KEY.owner, _KEY.repo, [{"blocked": 3, "blocker": 2}], root=tmp_path,
                            routes={3: {"comment": 1, "steps": [2, 3], "edges": [[2, 3]]},
                                    4: {"comment": 2, "steps": [5], "edges": []}})
    client = _WakeClient()
    client.add_issue(1, ["factory"])
    client.add_issue(3, ["factory", PARENT, WAITING])
    client.add_issue(4, ["factory", PARENT])
    assert await _sweep(tmp_path, client) == []
    client.add_issue(3, ["factory", PARENT])
    route_locks.note_freed(REPO_ID, [3])
    assert await _sweep(tmp_path, client) == ["#3 step-freed"]


@pytest.mark.asyncio
async def test_a_crew_with_no_scope_is_not_offered_a_locked_step(tmp_path):
    _crew(tmp_path, labels=[])
    client = _WakeClient()
    client.add_issue(1)
    assert await _sweep(tmp_path, client) == []
    client.add_issue(2, [WAITING])
    client.add_issue(3, [PARENT])
    client.add_issue(4)
    assert await _sweep(tmp_path, client) == ["#4 new-issue"]


@pytest.mark.asyncio
async def test_a_freed_step_wakes_a_crew_that_had_seen_it_once(tmp_path):
    _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(6, ["factory"])  # seen at the first look
    client.add_issue(7, ["tier::5"])  # out of the crew's scope
    assert await _sweep(tmp_path, client) == []
    client.add_issue(6, ["factory", WAITING])
    assert await _sweep(tmp_path, client) == []
    # The walk takes the lock off #6 (and off #7, which is not for this crew).
    client.add_issue(6, ["factory"])
    client.add_issue(7, ["tier::5"])
    route_locks.note_freed(REPO_ID, [6, 7])
    assert await _sweep(tmp_path, client) == ["#6 step-freed"]
    assert await _sweep(tmp_path, client) == []  # once


@pytest.mark.asyncio
async def test_a_freed_step_is_one_reason_not_also_a_scope_label(tmp_path):
    _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(1, ["factory"])
    client.add_issue(2, ["factory", WAITING])  # never offered, so never seen
    assert await _sweep(tmp_path, client) == []
    client.add_issue(2, ["factory"])
    route_locks.note_freed(REPO_ID, [2])
    assert await _sweep(tmp_path, client) == ["#2 step-freed"]
    assert await _sweep(tmp_path, client) == []


@pytest.mark.asyncio
async def test_a_crew_that_can_take_one_gets_the_freed_step_once_beside_its_repeat_wakes(tmp_path):
    """#481: beta's #446 repeat wake and the step-freed wake together. The freed step is named
    once, as step-freed and not also as scope-label; the issue the crew was told about before is
    named again; on the next sweep both are free issues it was told about."""
    _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(1, ["factory"])
    client.add_issue(2, ["factory", WAITING])
    with mock.patch.object(cr, "_can_take", return_value=True):
        assert await _sweep(tmp_path, client) == []  # first look: seeded, nobody woken
        client.add_issue(2, ["factory"])
        route_locks.note_freed(REPO_ID, [2])
        assert await _sweep(tmp_path, client) == ["#1 scope-label; #2 step-freed"]
        assert await _sweep(tmp_path, client) == ["#1 scope-label; #2 scope-label"]


@pytest.mark.asyncio
async def test_a_freed_step_wakes_the_crew_with_the_new_work_switch_off(tmp_path):
    """#481: beta's switch ``crew_wake_on_new_work`` (#455) turns off the ``scope-label`` and
    ``new-issue`` wakes; a route's ``step-freed`` wake is not one of them."""
    from kirocrew_ee.issue_radar.backend import crew_store

    _crew(tmp_path, labels=["factory"])
    crew_store.write_settings(_KEY.owner, _KEY.repo, {"crew_wake_on_new_work": False}, tmp_path)
    client = _WakeClient()
    client.add_issue(6, ["factory"])
    assert await _sweep(tmp_path, client) == []
    client.add_issue(7, ["factory"])  # new work: no wake while the switch is off
    assert await _sweep(tmp_path, client) == []
    route_locks.note_freed(REPO_ID, [6])
    assert await _sweep(tmp_path, client) == ["#6 step-freed"]
    assert await _sweep(tmp_path, client) == []


@pytest.mark.asyncio
async def test_a_freed_step_wakes_a_crew_with_no_scope_below_its_mark(tmp_path):
    _crew(tmp_path, labels=[])
    client = _WakeClient()
    client.add_issue(3, [WAITING])
    client.add_issue(9)
    assert await _sweep(tmp_path, client) == []  # the mark is #9 now
    client.add_issue(3)
    route_locks.note_freed(REPO_ID, [3])
    assert await _sweep(tmp_path, client) == ["#3 step-freed"]
    assert await _sweep(tmp_path, client) == []


@pytest.mark.asyncio
async def test_a_crew_mid_turn_is_woken_for_the_freed_step_on_the_next_sweep(tmp_path):
    _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(6, ["factory"])
    assert await _sweep(tmp_path, client) == []
    route_locks.note_freed(REPO_ID, [6])
    assert await _sweep(tmp_path, client, started=False) == ["#6 step-freed"]
    assert await _sweep(tmp_path, client) == ["#6 step-freed"]
    assert await _sweep(tmp_path, client) == []


@pytest.mark.asyncio
async def test_a_freed_step_that_was_claimed_meanwhile_wakes_nobody(tmp_path):
    _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(6, ["factory"])
    assert await _sweep(tmp_path, client) == []
    client.add_issue(6, ["factory", cr.CLAIM_LABEL])
    route_locks.note_freed(REPO_ID, [6])
    assert await _sweep(tmp_path, client) == []


@pytest.mark.asyncio
async def test_two_crews_are_woken_for_two_freed_steps_in_the_same_sweep(tmp_path):
    _crew(tmp_path, "Andromeda", labels=["factory"])
    _crew(tmp_path, "Bode", labels=["factory"])
    client = _WakeClient()
    client.add_issue(3, ["factory", WAITING])
    client.add_issue(4, ["factory", WAITING])
    assert await _sweep(tmp_path, client) == []
    client.add_issue(3, ["factory"])
    client.add_issue(4, ["factory"])
    route_locks.note_freed(REPO_ID, [3, 4])
    woken = await _sweep(tmp_path, client)
    assert len(woken) == 2 and all("#3 step-freed" in w and "#4 step-freed" in w for w in woken), woken


@pytest.mark.asyncio
async def test_a_freed_step_off_the_page_wakes_the_crew_when_it_is_on_it(tmp_path):
    _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(6, ["factory"])
    assert await _sweep(tmp_path, client) == []
    client.open = [i for i in client.open if i["number"] != 6]  # not on the first page now
    route_locks.note_freed(REPO_ID, [6])
    assert await _sweep(tmp_path, client) == []
    client.add_issue(6, ["factory"])
    assert await _sweep(tmp_path, client) == ["#6 step-freed"]
    assert await _sweep(tmp_path, client) == []


@pytest.mark.asyncio
async def test_a_crew_that_yielded_a_waiting_step_is_woken_when_it_is_freed(tmp_path):
    crew = _crew(tmp_path, labels=["factory"])
    client = _WakeClient()
    client.add_issue(6, ["factory"])
    assert await _sweep(tmp_path, client) == []
    _item(tmp_path, crew["id"], 6, phase="yielded")  # its claim was refused: not_free
    route_locks.note_freed(REPO_ID, [6])
    assert await _sweep(tmp_path, client) == ["#6 step-freed"]


def test_whether_routes_are_judged_comes_from_the_records():
    from kirocrew_ee.issue_radar.backend import ee_needs_you, identity

    key = provider.key_from_parts(OWNER, REPO)
    with (
        mock.patch.object(identity, "binding_for", return_value="b1"),
        mock.patch.object(ee_needs_you, "decides", return_value={"humans": ["masha"]}),
    ):
        assert route_judge.routes_judged(key) is True
    with (
        mock.patch.object(identity, "binding_for", return_value="b1"),
        mock.patch.object(ee_needs_you, "decides", return_value={"humans": []}),
    ):
        assert route_judge.routes_judged(key) is False
    with mock.patch.object(identity, "binding_for", return_value=None):
        assert route_judge.routes_judged(key) is False


def test_the_walk_hands_the_steps_it_freed_to_the_sweep_once():
    route_locks.note_freed(REPO_ID, [4])
    route_locks.note_freed(REPO_ID, [5, 4])
    assert route_locks.take_freed(REPO_ID) == {4, 5}
    assert route_locks.take_freed(REPO_ID) == set()


# ── refused at the claim ────────────────────────────────────────────────────


class _Client:
    def __init__(self, labels):
        self.labels = labels  # number -> label names; a missing number cannot be read

    def get_issue_detail(self, owner, repo, number, **_kwargs):
        if number not in self.labels:
            raise RuntimeError("the forge did not answer")
        return {"issue": {"number": number, "labels": [{"name": n} for n in self.labels[number]]}}


class TestTheClaimOfAStepThatWaits(_CrewRouteCase):
    def setUp(self) -> None:
        super().setUp()
        self.forge = _Client({7: ["factory"], 8: ["factory", WAITING], 9: ["factory", PARENT],
                              10: ["factory", DROPPED]})
        patcher = mock.patch.object(provider, "client_for", return_value=self.forge)
        patcher.start()
        self.addCleanup(patcher.stop)
        route_locks.mark_routed(ROUTES_REPO_ID, True)
        self.addCleanup(route_locks._ROUTED.clear)
        self.addCleanup(route_locks._LABELLED.clear)

    async def record(self, crew_id, number, phase="claimed", kind="claim"):
        body = {"owner": OWNER, "repo": REPO, "crew_id": crew_id, "number": number,
                "event": "took it", "event_kind": kind}
        if phase is not None:
            body["phase"] = phase
        return await self.call("PUT", "/crew/work", body=body)

    def assert_not_free(self, res, crew_id):
        self.assertEqual(res.status, 409)
        body = _payload(res)
        self.assertEqual(body["code"], "not_free")
        self.assertIn("record phase yielded", body["error"])
        self.assertEqual(self.ledger(crew_id), [])

    async def test_a_claim_of_a_locked_step_is_refused_for_a_crew_with_a_scope(self):
        crew_id = self.crew("Superman", labels=["factory"])["id"]
        for number in (8, 9, 10):
            self.assert_not_free(await self.record(crew_id, number), crew_id)

    async def test_a_claim_of_a_locked_step_is_refused_for_a_crew_with_no_scope(self):
        crew_id = self.crew("Homer")["id"]
        self.assert_not_free(await self.record(crew_id, 8), crew_id)
        res = await self.record(crew_id, 7)
        self.assertEqual(res.status, 200)
        self.assertEqual(_payload(res)["item"]["phase"], "claimed")

    async def test_a_numbered_record_that_opens_work_is_refused_too(self):
        crew_id = self.crew("Homer")["id"]
        self.assert_not_free(await self.record(crew_id, 8, "investigating", "investigate"), crew_id)
        self.assert_not_free(await self.record(crew_id, 8, None, "investigate"), crew_id)

    async def test_a_crew_at_work_on_a_step_that_got_a_lock_is_not_stopped(self):
        crew_id = self.crew("Homer")["id"]
        self.assertEqual((await self.record(crew_id, 7)).status, 200)
        self.forge.labels[7] = ["factory", WAITING]  # the plan changed under the crew
        res = await self.record(crew_id, 7, "implementing", "implement")
        self.assertEqual(res.status, 200)
        self.assertEqual(_payload(res)["item"]["phase"], "implementing")
        self.assertEqual((await self.record(crew_id, 7, None, "ci")).status, 200)
        self.assertEqual((await self.record(crew_id, 7, "awaiting-ci", "ci")).status, 200)

    async def test_the_yield_after_a_refusal_goes_through(self):
        crew_id = self.crew("Homer")["id"]
        self.assert_not_free(await self.record(crew_id, 8), crew_id)
        res = await self.record(crew_id, 8, "yielded", "yield")
        self.assertEqual(res.status, 200)
        self.assertEqual(_payload(res)["item"]["phase"], "yielded")

    async def test_an_unreadable_step_of_a_route_in_force_is_refused(self):
        crew_id = self.crew("Homer")["id"]
        store.write_route_edges(OWNER, REPO, [{"blocked": 22, "blocker": 21}], root=self.root,
                                routes={20: {"comment": 1, "steps": [21, 22], "edges": [[21, 22]]}})
        self.assert_not_free(await self.record(crew_id, 22), crew_id)
        self.assert_not_free(await self.record(crew_id, 20), crew_id)  # the parent

    async def test_a_parent_that_is_the_last_node_of_its_own_route_may_be_claimed_once_free(self):
        """#482: #9 carries only ``route: parent`` and is a node of its own route in force."""
        crew_id = self.crew("Homer")["id"]
        self.assert_not_free(await self.record(crew_id, 9), crew_id)  # no route names it yet
        store.write_route_edges(OWNER, REPO, [{"blocked": 9, "blocker": 7}], root=self.root,
                                routes={9: {"comment": 1, "steps": [7, 9], "edges": [[7, 9]]}})
        self.forge.labels[9] = ["factory", PARENT, WAITING]
        self.assert_not_free(await self.record(crew_id, 9), crew_id)  # it still waits
        self.forge.labels[9] = ["factory", PARENT]
        res = await self.record(crew_id, 9)
        self.assertEqual(res.status, 200)
        self.assertEqual(_payload(res)["item"]["phase"], "claimed")

    async def test_an_unreadable_issue_last_seen_with_a_route_label_is_refused(self):
        crew_id = self.crew("Homer")["id"]
        route_locks.note_labels(ROUTES_REPO_ID, 30, ["factory", WAITING])
        self.assert_not_free(await self.record(crew_id, 30), crew_id)

    async def test_before_the_first_walk_a_left_out_step_is_refused(self):
        """After a restart no walk has said whether routes are judged: the forge is read,
        so a step the route left out (not kept in ``route-deps.json``) is still refused."""
        route_locks._ROUTED.clear()
        crew_id = self.crew("Homer")["id"]
        with mock.patch.object(route_judge, "routes_judged", return_value=True):
            self.assert_not_free(await self.record(crew_id, 10), crew_id)
            self.assertEqual((await self.record(crew_id, 7)).status, 200)

    async def test_before_the_first_walk_a_repository_without_humans_is_not_read(self):
        route_locks._ROUTED.clear()
        crew_id = self.crew("Homer")["id"]
        with (
            mock.patch.object(route_judge, "routes_judged", return_value=False),
            mock.patch.object(self.forge, "get_issue_detail", side_effect=AssertionError("read")),
        ):
            self.assertEqual((await self.record(crew_id, 8)).status, 200)

    async def test_an_unreadable_issue_that_is_no_step_is_taken(self):
        crew_id = self.crew("Homer")["id"]
        res = await self.record(crew_id, 31)
        self.assertEqual(res.status, 200)

    async def test_a_lock_seen_at_the_claim_counts_when_the_next_read_fails(self):
        crew_id = self.crew("Homer")["id"]
        self.assert_not_free(await self.record(crew_id, 8), crew_id)
        del self.forge.labels[8]
        self.assert_not_free(await self.record(crew_id, 8), crew_id)

    async def test_where_routes_are_not_judged_the_forge_is_not_read(self):
        route_locks.mark_routed(ROUTES_REPO_ID, False)  # a walk found nobody in humans
        crew_id = self.crew("Homer")["id"]
        with mock.patch.object(self.forge, "get_issue_detail", side_effect=AssertionError("read")):
            res = await self.record(crew_id, 8)
        self.assertEqual(res.status, 200)


# ── the brief ───────────────────────────────────────────────────────────────


def _brief() -> str:
    return " ".join(crew_runtime_prompt.brief_text().split())


def test_the_brief_drops_an_issue_with_a_route_label_when_it_picks_work():
    assert "Drop anything carrying a `route:` label too" in _brief()
    # #482: a task that is the last node of its own route is work once it is freed.
    assert ("One exception: an issue that carries `route: parent` and no other `route:` label may be the last "
            "step of its own route, and then it is free: claim it as usual. If the claim answers 409 `not_free`, "
            "it is not; yield it as that answer says.") in _brief()


def test_the_brief_treats_not_free_like_draining():
    brief = _brief()
    assert "If it answers 409 `not_free`, the issue is a step that has to wait: do the same three things" in brief
    assert "then pick another issue" in brief


def test_the_brief_never_removes_a_route_label_nor_closes_a_step():
    brief = _brief()
    assert "Never remove a `route:` label, and never close a step of a route yourself" in brief
    assert 'also after a "don\'t do it" decision: say so on the issue and set the needs-human label' in brief


def test_the_brief_says_a_dont_do_it_decision_does_not_close_a_step():
    brief = _brief()
    start = brief.index("**Don't do it**")
    assert "A step of a route (an issue that carries, or carried, a `route:` label) you never close" \
        in brief[start:start + 400]


def test_the_brief_says_a_step_already_at_work_is_finished():
    assert ("If a `route:` label appears on a step you already work, finish it and open the PR; "
            "it will wait") in _brief()


def test_the_brief_says_what_a_step_freed_wake_means():
    brief = _brief()
    assert "`[crew wake: #N step-freed]` is the same, for a step of a large task that no longer has to wait" in brief

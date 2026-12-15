"""Scope-label wakes follow the crew's enforced scope (EE U4), patterns included.

Found by the T15 e2e run: the triage crew's scope ``!tier::*`` was compared as a
literal label, so no untiered issue ever woke it and triage waited on its idle loop.
"""

from unittest import mock

import pytest
from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    _app,
    _crew,
    _FakeState,
    _isolated_crew_log,
    _private_sel_root_per_test,
)
from test.eefork.test_issue_radar_crew_runtime_wake import _KEY, _WakeClient

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import provider


@pytest.fixture(autouse=True)
def _a_crew_that_cannot_take_one():
    """EE #446: a crew that can take an issue is woken again for free issues it was told
    about; these tests are about the first wake (test_crew_wake_gitlab.py has the rest)."""
    with mock.patch.object(cr, "_can_take", return_value=False):
        yield


def _wake(scope, free, checks=None):
    checks = checks or {"scope": {}}
    reasons: dict = {}
    staged: dict = {}
    cr._scope_wakes(checks, "c1", scope, free, reasons, staged)
    return checks, reasons


def test_negated_prefix_scope_wakes_for_an_untiered_issue_only():
    scope = ["!tier::*"]
    checks, reasons = _wake(scope, [(1, set())])  # first look seeds #1, wakes nobody
    assert reasons == {} and checks["scope"]["c1"]["seen"] == {"1": 1}
    _, reasons = _wake(scope, [(1, set()), (2, {"bug"}), (3, {"tier::1"})], checks)
    assert reasons == {"c1": ["#2 scope-label"]}


def test_plain_label_scope_still_wakes_on_that_label():
    checks, _ = _wake(["bug"], [])
    _, reasons = _wake(["bug"], [(4, {"bug", "ui"}), (5, {"docs"})], checks)
    assert reasons == {"c1": ["#4 scope-label"]}


def test_a_checkpoint_kept_sorted_before_147_keeps_its_seen_marks():
    """#147: the scope is kept in its stored order now; a checkpoint of the same scope
    kept sorted (before #147) is the same scope, so the next sweep still wakes."""
    scope = ["tier::1", "!crew: in progress"]
    checks = {"scope": {"c1": {"labels": sorted(scope), "seen": {"1": 1}}}}
    _, reasons = _wake(scope, [(1, {"tier::1"}), (2, {"tier::1"})], checks)
    assert reasons == {"c1": ["#2 scope-label"]} and checks["scope"]["c1"]["labels"] == scope
    # with OR between rows the order is the meaning: a different scope, seeded anew
    scope = ["tier::1", "||", "bug"]
    checks = {"scope": {"c1": {"labels": sorted(scope), "seen": {}}}}
    _, reasons = _wake(scope, [(3, {"bug"})], checks)
    assert reasons == {} and checks["scope"]["c1"]["seen"] == {"3": 1}


def test_a_mention_on_an_untiered_issue_goes_to_the_triage_crew():
    live = [{"id": "c1", "labels": ["tier::1"]}, {"id": "c2", "labels": ["!tier::*"]}]
    route = lambda labels: cr._ask_targets(live, [{}], 7, False, True, labels)  # noqa: E731
    assert route(set()) == ["c2"]  # untiered: the negated scope matches, not the first id
    assert route({"tier::1"}) == ["c1"]
    # A crew with no scope is no match, so nobody's scope -> the first by id, as before.
    assert cr._ask_targets([{"id": "c1"}, {"id": "c2"}], [{}], 7, False, True, {"bug"}) == ["c1"]



@pytest.mark.parametrize("labels,issue,hit", [
    (["tier::*"], {"tier::2"}, True),              # positive prefix
    (["tier::*"], {"bug"}, False),
    (["bug", "ui"], {"bug"}, False),               # all of the plain labels, as enforced
    (["bug", "ui"], {"bug", "ui", "x"}, True),
    (["bug", "!tier::*"], {"bug"}, True),          # mixed
    (["bug", "!tier::*"], {"bug", "tier::1"}, False),
    (["!Tier::*"], {"tier::1"}, False),            # capitals, through _crew_scope
    (["!Tier::*"], set(), True),
    (["tier:T1 || tier:T2"], {"tier:t1"}, True),   # #47: any of, through _crew_scope
    (["tier:T1 || tier:T2"], {"tier:t2"}, True),
    (["tier:T1 || tier:T2"], {"tier:t3"}, False),
    (["tier:T1 || tier:T2", "!blocked"], {"tier:t2", "blocked"}, False),
])
def test_wake_and_mention_use_the_enforced_rule(labels, issue, hit):
    scope = cr._crew_scope({"labels": labels})
    assert cr._in_scope(scope, issue) is hit
    checks, _ = _wake(scope, [])
    _, reasons = _wake(scope, [(9, issue)], checks)
    assert bool(reasons) is hit


@pytest.mark.asyncio
async def test_a_triage_crew_is_woken_once_per_untiered_issue_through_two_sweeps(tmp_path):
    _crew(tmp_path, labels=["!tier::*"])
    client = _WakeClient()
    client.add_issue(1)  # backlog at first look: seeded, nobody woken

    async def sweep():
        wake = mock.AsyncMock(return_value=True)
        with (
            mock.patch.object(provider, "client_for", return_value=client),
            mock.patch.object(cr.provider, "client_for", return_value=client),
            mock.patch.object(cr, "wake_crew", new=wake),
        ):
            await cr.sweep_repo(_app(_FakeState()), _KEY, tmp_path)
        return [c.args[4] for c in wake.await_args_list]

    assert await sweep() == []
    client.add_issue(2)                              # untiered: wake
    client.add_issue(3, ["tier::1"])                 # tiered: no wake
    client.add_issue(4, [cr.CLAIM_LABEL])            # claimed: no wake
    client.add_issue(5, ["crew: needs human"])       # waiting on a person: no wake
    assert await sweep() == ["#2 scope-label"]
    assert await sweep() == []                       # once


def test_a_mention_goes_to_the_crew_whose_any_of_scope_matches():
    live = [{"id": "c1", "labels": ["tier:T3"]}, {"id": "c2", "labels": ["tier:T1 || tier:T2"]}]
    route = lambda labels: cr._ask_targets(live, [{}], 7, False, True, labels)  # noqa: E731
    assert route({"tier:t2"}) == ["c2"] and route({"tier:t1"}) == ["c2"] and route({"tier:t3"}) == ["c1"]


@pytest.mark.asyncio
async def test_one_crew_is_woken_for_either_of_two_tier_labels(tmp_path):
    """#47: the beta tester's crew had scope [tier:T1, tier:T2] (both required), which
    no issue carries, so it never woke. As one any-of entry it wakes for either."""
    _crew(tmp_path, labels=["tier:T1 || tier:T2"])
    client = _WakeClient()
    client.add_issue(1, ["tier:T1"])  # backlog at first look: seeded, nobody woken

    async def sweep():
        wake = mock.AsyncMock(return_value=True)
        with (
            mock.patch.object(provider, "client_for", return_value=client),
            mock.patch.object(cr.provider, "client_for", return_value=client),
            mock.patch.object(cr, "wake_crew", new=wake),
        ):
            await cr.sweep_repo(_app(_FakeState()), _KEY, tmp_path)
        return sorted(c.args[4] for c in wake.await_args_list)

    assert await sweep() == []
    client.add_issue(2, ["tier:T1"])
    client.add_issue(3, ["tier:T2", "bug"])
    client.add_issue(4, ["tier:T3"])                  # another tier: no wake
    client.add_issue(5)                               # untiered: no wake
    client.add_issue(6, ["tier:T2", cr.CLAIM_LABEL])  # claimed: no wake
    woken = await sweep()
    assert len(woken) == 1 and "#2 scope-label" in woken[0] and "#3 scope-label" in woken[0], woken
    assert await sweep() == []                        # once

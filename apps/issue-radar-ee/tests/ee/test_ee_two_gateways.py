"""Two gateways on one binding (T22): both run their crews, and the crews share the
issues through the claim protocol of the crew brief; only the gateway that triages the
repository (#568: its triager row has an account there and "Triages here" is on) wakes
its triage crew.

Each gateway is its own crew store (a root) over ONE shared forge. Crew ids are
minted per gateway, as after ``ee-config apply`` of a bundle, so the two Alphas
claim under different ids. Driven like ``test_issue_radar_crew_runtime_wake.py``:
a fake forge, a fake gateway state, the real crew store and sweep.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _app,
    _crew,
    _FakeState,
    _isolated_crew_log,
    _private_sel_root_per_test,
)
from test.eefork.test_issue_radar_crew_runtime_wake import _WakeClient

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import ee_gateway, ee_triage, github_normalization, identity, provider

_KEY = provider.key_from_parts(OWNER, REPO)


def _claim(comment_id: int, crew_id: str, phase: str = "claimed") -> dict:
    """A claim comment as the brief writes it (marker only; the parser reads nothing else)."""
    return {"kind": "comment", "id": comment_id, "actor": "ee-crew-alpha", "created_at": "2099-01-01T00:00:00Z",
            "body": f"<!-- kirocrew-crew v=1 id={crew_id} phase={phase} updated=2099-01-01T00:00:00Z -->"}


class TestTwoGatewaysOneBinding(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.gw = {name: base / name for name in ("A", "B")}
        for root in self.gw.values():
            root.mkdir()
        self.forge = _WakeClient()  # the one repository both gateways bind
        # Whether each gateway triages and merges the repository (its rows there, #568), and
        # the triage store, are each gateway's own app data.
        self.switches = {"A": {"triager": True, "merger": True}, "B": {"triager": False, "merger": False}}
        self.triage: dict[str, dict] = {"A": {}, "B": {}}
        self.on = "A"

    def _state(self):
        return {"problem": None}

    def _here(self, _bid, role, _roles=None):
        return self.switches[self.on][role]

    async def _sweep(self, name):
        self.on = name
        wake = mock.AsyncMock(return_value=True)
        with (
            mock.patch.object(provider, "client_for", return_value=self.forge),
            mock.patch.object(cr.provider, "client_for", return_value=self.forge),
            mock.patch.object(cr, "wake_crew", new=wake),
            mock.patch.object(ee_gateway, "state", side_effect=self._state),
            mock.patch.object(ee_gateway, "role_here", side_effect=self._here),
            mock.patch.object(ee_gateway, "triager_switched_off", return_value=False),
            mock.patch.object(identity, "binding_for", return_value="stand-calc"),
            mock.patch.object(ee_triage, "load", side_effect=lambda: self.triage[self.on]),
        ):
            woken = await cr.sweep_repo(_app(_FakeState()), _KEY, self.gw[name])
        return woken, [(call.args[3]["id"], call.args[4]) for call in wake.await_args_list]

    async def test_an_issue_one_gateway_claimed_wakes_no_crew_on_the_other(self):
        alpha = {g: _crew(root, name="Alpha", labels=["tier::1"]) for g, root in self.gw.items()}
        assert alpha["A"]["id"] != alpha["B"]["id"]
        for g in ("A", "B"):
            await self._sweep(g)  # first look: seeds, wakes nobody

        self.forge.add_issue(6, ["tier::1"])
        _, woken_a = await self._sweep("A")
        self.assertEqual(woken_a, [(alpha["A"]["id"], "#6 scope-label")])
        # A's Alpha claims #6 (claim comment, marker, `crew: in progress`) before B looks.
        self.forge.add_issue(6, ["tier::1", cr.CLAIM_LABEL])
        _, woken_b = await self._sweep("B")
        self.assertEqual(woken_b, [])

        # The other way round: B sees #7 first and claims it; A's crew is not woken for it.
        self.forge.add_issue(7, ["tier::1"])
        _, woken_b = await self._sweep("B")
        self.assertEqual(woken_b, [(alpha["B"]["id"], "#7 scope-label")])
        self.forge.add_issue(7, ["tier::1", cr.CLAIM_LABEL])
        _, woken_a = await self._sweep("A")
        self.assertEqual(woken_a, [])

    async def test_both_woken_at_once_the_lowest_claim_wins_on_both_gateways(self):
        alpha = {g: _crew(root, name="Alpha", labels=["tier::1"]) for g, root in self.gw.items()}
        for g in ("A", "B"):
            await self._sweep(g)
        self.forge.add_issue(8, ["tier::1"])
        _, woken_a = await self._sweep("A")
        _, woken_b = await self._sweep("B")  # same poll: neither claim is there yet
        self.assertEqual([w[1] for w in woken_a + woken_b], ["#8 scope-label", "#8 scope-label"])
        # Both post a claim; each crew re-reads the thread and finds the same order.
        timeline = [_claim(502, alpha["B"]["id"]), _claim(501, alpha["A"]["id"])]
        claims = github_normalization.find_crew_claim(timeline)
        self.assertEqual([c["crew_id"] for c in claims], [alpha["A"]["id"], alpha["B"]["id"]])
        self.assertEqual(github_normalization.find_crew_claim(timeline, alpha["B"]["id"])[0]["comment_id"], 502)
        # B's crew yields (brief: lowest comment id wins) and takes its label off; the
        # issue then carries A's claim label only, and nobody is woken for it again.
        self.forge.add_issue(8, ["tier::1", cr.CLAIM_LABEL])
        for g in ("A", "B"):
            self.assertEqual((await self._sweep(g))[1], [])

    async def test_only_the_gateway_with_the_triager_on_wakes_its_triage_crew(self):
        triage = {g: _crew(root, name="Triage", labels=["!tier::*"]) for g, root in self.gw.items()}
        for g in ("A", "B"):
            self.triage[g] = {triage[g]["id"]: {"binding": "stand-calc", "prompt_file": "factory/triage-prompt.md"}}
            await self._sweep(g)
        self.forge.add_issue(9, [])
        _, woken_b = await self._sweep("B")
        _, woken_a = await self._sweep("A")
        self.assertEqual(woken_b, [])
        self.assertEqual(woken_a, [(triage["A"]["id"], "#9 scope-label")])
        # A's triage crew labels it; with a tier label no triage crew is woken anywhere,
        # even on B once it triages the repository too.
        self.switches["B"]["triager"] = True
        self.forge.add_issue(9, ["tier::1"])
        for g in ("A", "B"):
            self.assertEqual((await self._sweep(g))[1], [])

    async def test_a_gateway_set_up_from_a_second_gateway_bundle_triages_nothing_and_its_crews_work(self):
        """#194, #568: B's repository arrived with no triager account and triage off, so only A
        triages; B's other crews work as before."""
        triage = {g: _crew(root, name="Triage", labels=["!tier::*"]) for g, root in self.gw.items()}
        alpha_b = _crew(self.gw["B"], name="Alpha", labels=["tier::1"])
        for g in ("A", "B"):
            self.triage[g] = {triage[g]["id"]: {"binding": "stand-calc", "prompt_file": "factory/triage-prompt.md"}}
            await self._sweep(g)
        self.forge.add_issue(11, [])
        _, woken_b = await self._sweep("B")
        _, woken_a = await self._sweep("A")
        self.assertEqual(woken_b, [])
        self.assertEqual(woken_a, [(triage["A"]["id"], "#11 scope-label")])
        self.forge.add_issue(12, ["tier::1"])
        _, woken_b = await self._sweep("B")
        self.assertEqual(woken_b, [(alpha_b["id"], "#12 scope-label")])

    async def test_switching_the_triager_on_triages_what_came_in_while_it_was_off(self):
        triage = _crew(self.gw["B"], name="Triage", labels=["!tier::*"])
        _crew(self.gw["B"], name="Alpha", labels=["tier::1"])  # the sweep prunes marks only with a live crew
        self.triage["B"] = {triage["id"]: {"binding": "stand-calc", "prompt_file": "factory/triage-prompt.md"}}
        self.switches["B"]["triager"] = True
        await self._sweep("B")  # first look: seeds
        self.switches["B"]["triager"] = False
        self.forge.add_issue(10, [])
        self.assertEqual((await self._sweep("B"))[1], [])  # held back, its marks kept
        self.switches["B"]["triager"] = True
        self.assertEqual((await self._sweep("B"))[1], [(triage["id"], "#10 scope-label")])


from off_loop_helpers import off_loop  # noqa: E402
from test.eefork.ee_issue_radar_crew_routes_helpers import OWNER as CR_OWNER  # noqa: E402
from test.eefork.ee_issue_radar_crew_routes_helpers import REPO as CR_REPO  # noqa: E402
from test.eefork.ee_issue_radar_crew_routes_helpers import _CrewRouteCase, _payload  # noqa: E402


class TestATriageCrewWithTheTriagerOff(_CrewRouteCase):
    """Ported from T19's standby tests: a triage crew of a repository whose triage is off on
    this gateway reads itself paused, and Wake now is refused; other crews are untouched."""

    def _off(self, crew):
        return (mock.patch.object(identity, "binding_for", return_value="b"),
                mock.patch.object(ee_gateway, "triager_switched_off", return_value=True),
                mock.patch.object(ee_triage, "load", return_value={crew["id"]: {"binding": "b", "prompt_file": "p.md"}}))

    async def test_the_crew_leg_says_paused_and_the_record_stays(self):
        from kirocrew_ee.issue_radar.backend import crew_store

        crew = self.crew("Triage")
        a, b, c = self._off(crew)
        with a, b, c:
            mine = _payload(await self.call("GET", "/crew", internal_auth=True, session=f"dashboard:{crew['slot_key']}"))
            page = _payload(await self.call("GET", "/crew", query={"owner": CR_OWNER, "repo": CR_REPO, "id": crew["id"]}))
        assert mine["crew"]["paused_reason"] == ee_gateway.REASON_TRIAGE_REPO_OFF
        assert not page["crew"].get("paused_reason")  # the person's page shows the record
        record = off_loop(crew_store.read_crew, CR_OWNER, CR_REPO, crew["id"], self.root)
        assert not record.get("paused_reason")

    async def test_wake_now_is_refused_for_the_triage_crew_only(self):
        crew, other = self.crew("Triage"), self.crew("Alpha")
        a, b, c = self._off(crew)
        with a, b, c:
            res = await self.call("POST", "/crew/wake", body={"owner": CR_OWNER, "repo": CR_REPO, "id": crew["id"]})
            ok = await self.call("POST", "/crew/wake", body={"owner": CR_OWNER, "repo": CR_REPO, "id": other["id"]})
        assert res.status == 409 and _payload(res)["error"] == "triage_off"
        assert ok.status == 200


class TestStoppedGateway(_CrewRouteCase):
    """#166, design test 1: while the factory is stopped on this gateway, Wake now
    answers 409 ``gateway_stopped`` and a crew reads itself paused without its
    record being written."""

    def _stopped(self):
        return mock.patch.object(ee_gateway, "state", return_value={
            "problem": None, "stopped": True,
            "stopped_by": "owner via dashboard", "stopped_at": "2026-11-20T15:00:00Z"})

    async def test_wake_now_is_refused_for_every_crew(self):
        crew = self.crew("Alpha")
        with self._stopped():
            res = await self.call("POST", "/crew/wake", body={"owner": CR_OWNER, "repo": CR_REPO, "id": crew["id"]})
        assert res.status == 409 and _payload(res)["error"] == "gateway_stopped"

    async def test_the_crew_reads_itself_paused_and_the_record_stays(self):
        from kirocrew_ee.issue_radar.backend import crew_store

        crew = self.crew("Alpha")
        with self._stopped():
            mine = _payload(await self.call("GET", "/crew", internal_auth=True, session=f"dashboard:{crew['slot_key']}"))
        assert mine["crew"]["paused_reason"] == ee_gateway.REASON_STOPPED
        record = off_loop(crew_store.read_crew, CR_OWNER, CR_REPO, crew["id"], self.root)
        assert not record.get("paused_reason")

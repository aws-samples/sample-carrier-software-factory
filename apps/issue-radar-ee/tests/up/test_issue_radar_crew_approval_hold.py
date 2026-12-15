"""#51: a crew the core parked for an unanswered approval is shown as that, and the
crew page's Resume lets it go on.

The core holds the loop (``loop.approval_stalled``) and fires no cycle until a person
answers. The crew then holds nothing in an acting phase, so the list called it idle.
"""

from unittest import mock

from test.eefork.ee_issue_radar_crew_routes_helpers import (
    OWNER,
    REPO,
    _CrewRouteCase,
    _payload,
)

from kirocrew_ee.issue_radar.backend import crew_runtime, crew_store


class _Loop:
    def __init__(self, slot_key: str, *, stalled: bool, active: bool = True) -> None:
        self.id = "nl_0"
        self.slot_key = slot_key
        self.active = active
        self.approval_stalled = stalled


class _Nudge:
    """AutoNudgeService stubbed at the read and the release the routes make."""

    def __init__(self, slot_key: str, *, stalled: bool = True, active: bool = True) -> None:
        self.loop = _Loop(slot_key, stalled=stalled, active=active)
        self.released: list[tuple[str, str]] = []

    def get_by_slot(self, slot_key: str) -> _Loop | None:
        return self.loop if slot_key == self.loop.slot_key else None

    async def release_approval_hold(self, slot_key: str, *, why: str) -> bool:
        if slot_key != self.loop.slot_key or not self.loop.approval_stalled:
            return False
        self.loop.approval_stalled = False
        self.released.append((slot_key, why))
        return True


class TestACrewParkedForApproval(_CrewRouteCase):
    def _svc(self, crew: dict, **kw) -> _Nudge:
        svc = _Nudge(crew["slot_key"], **kw)
        patcher = mock.patch.object(crew_runtime, "_autonudge_instance", lambda: svc)
        patcher.start()
        self.addCleanup(patcher.stop)
        return svc

    async def _status(self, crew_id: str) -> str:
        page = _payload(await self.call("GET", "/crews", query={"owner": OWNER, "repo": REPO}))
        return next(c["status"] for c in page["crews"] if c["id"] == crew_id)

    async def test_the_crew_list_says_awaiting_approval_not_idle(self):
        crew = self.crew("Andromeda")
        self.assertEqual(await self._status(crew["id"]), "idle")
        self._svc(crew)
        self.assertEqual(await self._status(crew["id"]), "awaiting_approval")

    async def test_a_loop_with_no_hold_or_switched_off_keeps_the_old_status(self):
        crew = self.crew("Andromeda")
        svc = self._svc(crew, stalled=False)
        self.assertEqual(await self._status(crew["id"]), "idle")
        svc.loop.approval_stalled, svc.loop.active = True, False
        self.assertEqual(await self._status(crew["id"]), "idle")

    async def test_a_paused_crew_stays_paused(self):
        crew = self.crew("Andromeda")
        self._svc(crew)
        crew_store.set_crew_paused(OWNER, REPO, crew["id"], True, "hold", self.root)
        self.assertEqual(await self._status(crew["id"]), "paused")

    async def test_the_crew_page_carries_the_hold(self):
        crew = self.crew("Andromeda")
        query = {"owner": OWNER, "repo": REPO, "id": crew["id"]}
        self.assertIs(_payload(await self.call("GET", "/crew", query=query))["approval_stalled"], False)
        self._svc(crew)
        self.assertIs(_payload(await self.call("GET", "/crew", query=query))["approval_stalled"], True)

    async def test_resume_ends_the_hold_once(self):
        crew = self.crew("Andromeda")
        svc = self._svc(crew)
        body = {"owner": OWNER, "repo": REPO, "id": crew["id"]}
        res = await self.call("POST", "/crew/approval/release", body=body)
        self.assertEqual(res.status, 200)
        self.assertIs(_payload(res)["released"], True)
        self.assertEqual([k for k, _ in svc.released], [crew["slot_key"]])
        self.assertEqual(await self._status(crew["id"]), "idle")
        again = await self.call("POST", "/crew/approval/release", body=body)
        self.assertIs(_payload(again)["released"], False)
        self.assertEqual(len(svc.released), 1)

    async def test_a_paused_crew_is_not_released(self):
        crew = self.crew("Andromeda")
        svc = self._svc(crew)
        crew_store.set_crew_paused(OWNER, REPO, crew["id"], True, "hold", self.root)
        res = await self.call("POST", "/crew/approval/release", body={"owner": OWNER, "repo": REPO, "id": crew["id"]})
        self.assertIs(_payload(res)["released"], False)
        self.assertEqual(svc.released, [])

    async def test_an_unknown_crew_is_404(self):
        res = await self.call("POST", "/crew/approval/release", body={"owner": OWNER, "repo": REPO, "id": "c_00000000"})
        self.assertEqual(res.status, 404)

    async def test_a_crew_cannot_release_itself(self):
        crew = self.crew("Andromeda")
        svc = self._svc(crew)
        res = await self.call("POST", "/crew/approval/release", body={"owner": OWNER, "repo": REPO, "id": crew["id"]},
                              internal_auth=True, session=f"dashboard:{crew['slot_key']}")
        self.assertEqual(res.status, 403)
        self.assertEqual(svc.released, [])

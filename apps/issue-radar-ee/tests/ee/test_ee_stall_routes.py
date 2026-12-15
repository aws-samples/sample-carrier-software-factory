"""EE (#477): ``GET /crews`` gives each crew its stalled wakes of the last 24 hours."""

import time

from test.eefork.ee_issue_radar_crew_routes_helpers import (
    OWNER,
    REPO,
    _CrewRouteCase,
    _payload,
)

from kirocrew_ee.issue_radar.backend import crew_stall


class TestStalledWakesOnTheCrewsPage(_CrewRouteCase):
    async def _crews(self) -> dict:
        page = _payload(await self.call("GET", "/crews", query={"owner": OWNER, "repo": REPO}))
        return {c["id"]: c for c in page["crews"]}

    async def test_each_crew_carries_its_count_and_its_last_wake(self):
        one, two = self.crew("Andromeda"), self.crew("Bode")
        now = time.time()
        crew_stall.write_stall(OWNER, REPO, {"crews": {}, "items": {}, "wakes": [
            {"at": now - 90000, "crew_id": one["id"], "number": 1, "cause": "old"},
            {"at": now - 600, "crew_id": one["id"], "number": 7, "cause": "implementing, no turn for 16 min"},
            {"at": now - 60, "crew_id": one["id"], "number": 8, "cause": "awaiting-ci, the forge changed"},
        ]}, self.root)
        crews = await self._crews()
        self.assertEqual(crews[one["id"]]["stalled_wakes"]["count"], 2)
        self.assertEqual(crews[one["id"]]["stalled_wakes"]["last"]["number"], 8)
        self.assertEqual(crews[two["id"]]["stalled_wakes"], {"count": 0, "last": None})

    async def test_no_file_is_a_count_of_zero(self):
        crew = self.crew("Andromeda")
        self.assertEqual((await self._crews())[crew["id"]]["stalled_wakes"], {"count": 0, "last": None})

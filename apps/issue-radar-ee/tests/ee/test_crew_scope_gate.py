"""#305: the scope gate of ``PUT /crew/work`` on a GitLab project.

A GitLab project's crews live under the provider's data root
(``data/@providers/gitlab/<host>/repos/...``). The gate read the crew without that
root, found no crew, and let every claim through. Here the crew exists only under
the root ``routes._scope`` gives (the base case patches it), the same layout as on a
gateway, and the store's default root holds nothing.
"""

from unittest import mock

from test.eefork.ee_issue_radar_crew_routes_helpers import OWNER, REPO, _CrewRouteCase, _payload

from kirocrew_ee.issue_radar.backend import crew_routes, crew_store, provider

HOST = "gitlab.example"
LABELS = {7: ["factory", "factory::urgent", "tier::2"], 8: ["factory", "tier::5"]}


class _Client:
    def get_issue_detail(self, owner, repo, number, **_kwargs):
        return {"issue": {"number": number, "labels": [{"name": n} for n in LABELS[number]]}}


class TestTheGateReadsTheProjectsOwnCrew(_CrewRouteCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.object(provider, "client_for", return_value=_Client())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.crew_id = self.crew("Superman", labels=["factory::urgent", "tier::2"])["id"]
        # Not vacuous: the crew is not where a read without the project's root looks.
        self.assertIsNone(crew_store.read_crew(OWNER, REPO, self.crew_id))

    async def claim(self, number: int):
        return await self.call(
            "PUT",
            "/crew/work",
            body={"owner": OWNER, "repo": REPO, "provider": "gitlab", "host": HOST,
                  "crew_id": self.crew_id, "number": number, "phase": "claimed",
                  "event": "took it", "event_kind": "claim"},
        )

    async def test_a_claim_outside_the_scope_is_refused(self):
        res = await self.claim(8)
        self.assertEqual(res.status, 409)
        body = _payload(res)
        self.assertEqual(body["code"], "out_of_scope")
        self.assertIn("all of factory::urgent, tier::2", body["error"])
        self.assertEqual(self.ledger(self.crew_id), [])

    async def test_a_claim_inside_the_scope_is_recorded(self):
        res = await self.claim(7)
        self.assertEqual(res.status, 200)
        self.assertEqual(_payload(res)["item"]["phase"], "claimed")

    async def test_the_gate_reads_through_the_projects_root(self):
        """The gate itself, apart from the route: with a GitLab key it finds the crew."""
        key = provider.key_from_parts(OWNER, REPO, "gitlab", HOST)
        refused = await crew_routes._ee_scope_refusal(key, self.crew_id, 8)
        self.assertIsNotNone(refused)
        self.assertEqual(refused.status, 409)

"""#535: a crew scope that can take an issue the repository's ``factory.yml`` leaves out.

With ``scope.mode: own`` the factory works only issues labelled ``scope.label``; a crew whose
scope can match an issue without that label takes work the reviews and the merger skip (#512).
The gateway refuses to save such a scope and says which label is missing; a crew that already
has one keeps it, and the Crews page and Verify show the problem.
"""

from unittest import mock

from test.eefork.ee_issue_radar_crew_routes_helpers import OWNER, REPO, _CrewRouteCase, _payload

from kirocrew_ee.issue_radar.backend import crew_routes, crew_scope, crew_store, ee_needs_you, ee_setup_routes, provider


class TestOutsideLabel:
    def test_a_block_without_the_label_takes_an_issue_outside(self):
        assert crew_scope.outside_label(["tier::2"], "factory") == "`tier::2` takes an issue without `factory`"

    def test_every_block_with_the_label_is_inside(self):
        assert crew_scope.outside_label(["factory", "tier::1"], "factory") is None
        assert crew_scope.outside_label(["factory", "tier::1", "||", "factory", "tier::2"], "factory") is None
        assert crew_scope.outside_label(["factory", "(", "tier::1", "||", "tier::2", ")"], "factory") is None

    def test_one_block_of_an_or_without_the_label_is_enough(self):
        why = crew_scope.outside_label(["factory", "||", "tier::2"], "factory")
        assert why == "`tier::2` takes an issue without `factory`"

    def test_the_label_is_compared_without_case(self):
        assert crew_scope.outside_label(["Factory", "tier::1"], "factory") is None

    def test_a_prefix_or_an_excluded_label_does_not_require_it(self):
        assert crew_scope.outside_label(["fact*", "tier::1"], "factory") is not None
        assert crew_scope.outside_label(["!factory", "tier::1"], "factory") is not None

    def test_an_empty_scope_takes_every_issue(self):
        assert "every open issue" in crew_scope.outside_label([], "factory")

    def test_a_block_that_can_never_match_is_not_counted(self):
        # tier::1 and tier::2 together match no issue, so only the factory block counts.
        assert crew_scope.outside_label(["tier::1", "tier::2", "||", "factory"], "factory") is None

    def test_no_label_means_no_check(self):
        assert crew_scope.outside_label(["tier::2"], "") is None


class TestTheGatewayRefusesAScopeOutsideFactoryYml(_CrewRouteCase):
    def setUp(self) -> None:
        super().setUp()
        self.label = "factory"
        patcher = mock.patch.object(crew_routes, "factory_scope_label", side_effect=lambda *_a: self.label)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def create(self, labels):
        return await self.call("POST", "/crews", body={"owner": OWNER, "repo": REPO, "name": "Lyra", "labels": labels})

    async def test_saving_tier_2_alone_is_refused_with_the_missing_label(self):
        res = await self.create(["tier::2"])
        assert res.status == 409
        body = _payload(res)
        assert body["code"] == "scope_outside_factory" and body["label"] == "factory"
        # #573: plain words, and no "OR block".
        assert body["error"] == ("This repository works only issues labelled `factory`, and this crew can take one "
                                 "without it: `tier::2` takes an issue without `factory`. Reviews and the merger skip "
                                 "the merge request of such an issue.")
        assert "OR block" not in body["error"]
        assert crew_store.list_crews(OWNER, REPO, self.root) == []

    async def test_factory_with_a_tier_is_saved(self):
        res = await self.create(["factory", "tier::1", "||", "factory", "tier::2"])
        assert res.status == 200
        assert _payload(res)["crew"]["labels"]

    async def test_a_new_crew_with_no_scope_is_refused_it_takes_every_issue(self):
        res = await self.call("POST", "/crews", body={"owner": OWNER, "repo": REPO, "name": "Lyra"})
        assert res.status == 409 and "every open issue" in _payload(res)["error"]

    async def test_labels_that_are_no_list_are_read_as_the_store_reads_them(self):
        for labels in (None, "tier::2", {"a": 1}, 5):
            res = await self.create(labels)  # the store gives a new crew an empty scope
            assert res.status == 409, labels
        res = await self.create(["factory", 5, "", "tier::1"])  # non-strings dropped, as stored
        assert res.status == 200
        crew = self.crew("Vega", labels=["factory", "tier::1"])
        res = await self.call("PUT", "/crew", body={"owner": OWNER, "repo": REPO, "id": crew["id"], "labels": None})
        assert res.status == 200  # the store leaves the scope as it is
        assert crew_store.read_crew(OWNER, REPO, crew["id"], self.root)["labels"] == ["factory", "tier::1"]
        res = await self.call("PUT", "/crew", body={"owner": OWNER, "repo": REPO, "id": crew["id"], "labels": [5, "tier::2"]})
        assert res.status == 409

    async def test_full_mode_or_an_unread_factory_yml_checks_nothing(self):
        self.label = None
        res = await self.create(["tier::2"])
        assert res.status == 200

    async def test_an_update_to_such_a_scope_is_refused_and_one_without_labels_is_not(self):
        crew = self.crew("Vega", labels=["tier::2"])  # an existing crew, written past the route
        res = await self.call("PUT", "/crew", body={"owner": OWNER, "repo": REPO, "id": crew["id"],
                                                   "labels": ["tier::3"]})
        assert res.status == 409 and _payload(res)["code"] == "scope_outside_factory"
        assert crew_store.read_crew(OWNER, REPO, crew["id"], self.root)["labels"] == ["tier::2"]
        res = await self.call("PUT", "/crew", body={"owner": OWNER, "repo": REPO, "id": crew["id"],
                                                   "max_open": 2})
        assert res.status == 200

    async def test_the_crews_page_shows_the_problem_and_changes_nothing(self):
        bad = self.crew("Vega", labels=["tier::2"])
        good = self.crew("Deneb", labels=["factory", "tier::1"])
        res = await self.call("GET", "/crews", query={"owner": OWNER, "repo": REPO})
        assert res.status == 200
        crews = {c["id"]: c for c in _payload(res)["crews"]}
        assert "`tier::2` takes an issue without `factory`" in crews[bad["id"]]["scope_problem"]
        assert crews[good["id"]]["scope_problem"] is None
        assert crew_store.read_crew(OWNER, REPO, bad["id"], self.root)["labels"] == ["tier::2"]


    async def test_the_crew_page_shows_the_problem_too(self):
        bad = self.crew("Vega", labels=["tier::2"])
        res = await self.call("GET", "/crew", query={"owner": OWNER, "repo": REPO, "id": bad["id"]})
        assert res.status == 200
        assert "`tier::2` takes an issue without `factory`" in _payload(res)["crew"]["scope_problem"]


class TestVerifyNamesTheCrew(_CrewRouteCase):
    def test_verify_has_a_problem_for_each_crew_outside(self):
        bad = self.crew("Vega", labels=["tier::2"])
        self.crew("Deneb", labels=["factory", "tier::1"])
        key = provider.key_from_parts(OWNER, REPO, "github", "github.com")
        with mock.patch.object(ee_needs_you, "scope_label", return_value="factory"), \
                mock.patch.object(ee_setup_routes.store, "provider_root", return_value=self.root):
            problems = ee_setup_routes._crew_scope_problems(key, "b1")
        assert [p["code"] for p in problems] == ["crew_scope_outside_factory"]
        assert problems[0]["role"] == f"crew:{bad['id']}"
        assert "crew Vega:" in problems[0]["detail"] and "`tier::2` takes an issue without `factory`" in problems[0]["detail"]

    def test_full_mode_gives_none(self):
        self.crew("Vega", labels=["tier::2"])
        key = provider.key_from_parts(OWNER, REPO, "github", "github.com")
        with mock.patch.object(ee_needs_you, "scope_label", return_value=None):
            assert ee_setup_routes._crew_scope_problems(key, "b1") == []


class TestEeConfigRefusesItToo:
    """#535, round 4: `ee-config plan` and `apply` write crews through the store, past the
    routes; the same check runs there before anything is written."""

    def _desired(self, labels, name="Lyra"):
        from kirocrew_ee.issue_radar.backend import ee_config

        key = provider.key_from_parts(OWNER, REPO, "gitlab", "gitlab.example")
        b = ee_config.Binding(id="b1", forge="f", project=f"{OWNER}/{REPO}", key=key, roles={}, tracker=None,
                              tracker_managed=False, settings=None, crews=[ee_config.Crew(name=name, labels=labels)], steps={})
        return ee_config, ee_config.Desired(bindings=[b])

    def test_a_new_crew_outside_is_an_error_and_apply_stops_before_writing(self):
        ee_config, d = self._desired(["tier::2"])
        with mock.patch.object(ee_needs_you, "scope_label", return_value="factory"), \
                mock.patch.object(ee_config, "_crews_of", return_value=[]):
            plan = ee_config.Run(write=False)
            ee_config._scopes_outside_factory(d, plan)
            assert [(c["op"], c["id"], c["error"]) for c in plan.changes] == [("error", "b1/Lyra", "scope_outside_factory")]
            assert "`tier::2` takes an issue without `factory`" in plan.changes[0]["detail"]
            with mock.patch.object(crew_store, "create_crew") as create:
                try:
                    ee_config._scopes_outside_factory(d, ee_config.Run(write=True))
                except ee_config._Stop:
                    pass
                else:
                    raise AssertionError("apply went on")
                create.assert_not_called()

    def test_a_crew_inside_or_one_left_as_stored_passes(self):
        ee_config, d = self._desired(["factory", "tier::2"])
        with mock.patch.object(ee_needs_you, "scope_label", return_value="factory"), \
                mock.patch.object(ee_config, "_crews_of", return_value=[]):
            run = ee_config.Run(write=True)
            ee_config._scopes_outside_factory(d, run)
            assert run.changes == []
        ee_config, d = self._desired(["tier::2"], name="Vega")
        with mock.patch.object(ee_needs_you, "scope_label", return_value="factory"), \
                mock.patch.object(ee_config, "_crews_of", return_value=[{"name": "Vega", "labels": ["tier::2"]}]):
            run = ee_config.Run(write=True)
            ee_config._scopes_outside_factory(d, run)  # nothing is changed for it: Verify names it
            assert run.changes == []

    def test_a_new_crew_with_no_scope_is_an_error_an_existing_one_is_left(self):
        ee_config, d = self._desired(None)
        with mock.patch.object(ee_needs_you, "scope_label", return_value="factory"), \
                mock.patch.object(ee_config, "_crews_of", return_value=[]):
            run = ee_config.Run(write=False)
            ee_config._scopes_outside_factory(d, run)
            assert [c["error"] for c in run.changes] == ["scope_outside_factory"]
        with mock.patch.object(ee_needs_you, "scope_label", return_value="factory"), \
                mock.patch.object(ee_config, "_crews_of", return_value=[{"name": "Lyra", "labels": ["tier::2"]}]):
            run = ee_config.Run(write=False)
            ee_config._scopes_outside_factory(d, run)
            assert run.changes == []

    def test_full_mode_checks_nothing(self):
        ee_config, d = self._desired(["tier::2"])
        with mock.patch.object(ee_needs_you, "scope_label", return_value=None):
            run = ee_config.Run(write=True)
            ee_config._scopes_outside_factory(d, run)
            assert run.changes == []


def test_535_reconcile_runs_the_check_before_any_write():
    """The wiring: reconcile calls the check first, so an apply stops before it writes a crew."""
    from kirocrew_ee.issue_radar.backend import ee_config

    key = provider.key_from_parts(OWNER, REPO, "gitlab", "gitlab.example")
    b = ee_config.Binding(id="b1", forge="f", project=f"{OWNER}/{REPO}", key=key, roles={}, tracker=None,
                          tracker_managed=False, settings=None, crews=[ee_config.Crew(name="Lyra", labels=["tier::2"])], steps={})
    order = []
    with mock.patch.object(ee_needs_you, "scope_label", return_value="factory"), \
            mock.patch.object(ee_config, "_crews_of", return_value=[]), \
            mock.patch.object(ee_config.setup, "_load", side_effect=lambda: order.append("load") or {}), \
            mock.patch.object(ee_config, "_load_state", return_value={}), \
            mock.patch.object(ee_config, "_own_logins", side_effect=lambda *_a: order.append("write")):
        try:
            ee_config.reconcile(ee_config.Desired(bindings=[b]), ee_config.Run(write=True))
        except ee_config._Stop:
            order.append("stop")
    assert order == ["load", "stop"]

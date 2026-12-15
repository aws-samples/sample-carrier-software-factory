"""#573: in own mode the gateway narrows the triager's scope itself, and every other crew
gets "Fix scope", applied after a person's yes.

The repository's ``factory.yml`` with ``scope.mode: own`` works only issues labelled
``factory``. A triager made before #535, or before the repository went to own mode, keeps a
scope that takes every new issue of the tracker; the gateway rewrites it when it keeps the
repository's facts. A crew a person set up is changed only after "Apply".
"""

from __future__ import annotations

from unittest import mock

from kirocrew_ee.issue_radar.backend import (
    crew_routes,
    crew_scope,
    crew_store,
    ee_config,
    ee_gateway,
    ee_scope_fix,
    ee_steps,
    ee_triage,
    ee_use_factory,
)

from test.eefork.ee_issue_radar_crew_routes_helpers import OWNER, REPO, _CrewRouteCase, _payload

from .test_ee_config import CONFIG, _key, _write, cfg  # noqa: F401 - cfg is a fixture
from .test_ee_setup_routes import gw  # noqa: F401 - gw is a fixture
from .test_ee_use_factory import BID, FACTORY_YML, ROUTE, TRIAGE_BLOCK, run

OWN_YML = FACTORY_YML + "scope: {mode: own, label: factory}\n"
#: The scope a new triager gets in own mode (ee_use_factory, #535).
NARROW = ["factory", "!tier::1", "!tier::2", "!tier::3", "||", "factory", "factory::for_triage"]


def _binding_with_triager(cfg, monkeypatch, *, scope='"!tier::*"'):  # noqa: F811
    """The binding of ``test_ee_config``'s CONFIG with its triager crew Triage (scope *scope*)
    and the built-in merger step, applied."""
    assert TRIAGE_BLOCK in CONFIG
    block = TRIAGE_BLOCK.replace('scope: "!tier::*"', f"scope: {scope}")
    text = CONFIG.replace("WSROOT", str(cfg.ws)).replace(TRIAGE_BLOCK, block).split("    steps:\n")[0] + (
        "    steps:\n      merger: {kind: builtin, rules_file: .issue-radar-ee/merge.yml, every_secs: 60}\n")
    path = _write(cfg.dir / "dashboard.yaml", text, 0o644)

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(path)})

    assert run(flow)["applied"] is True
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: True)


def _read_facts(tmp_path, yml):
    """What every step run does with its checkout of the default branch."""
    wt = tmp_path / "checkout"
    for name in ("factory.yml", "factory/factory-merger.py", "factory/triage-prompt.md"):
        (wt / name).parent.mkdir(parents=True, exist_ok=True)
        (wt / name).write_text(yml if name == "factory.yml" else "x\n")
    ee_steps._keep_repo_facts(BID, "main", wt)


def _crews():
    return {c["name"]: c for c in crew_store.list_crews("ee-probe", "calc", ee_config._scope(_key()))}


def test_573_in_own_mode_the_gateway_narrows_a_wide_triager_writes_one_audit_line_and_a_note(  # noqa: F811
        gw, cfg, monkeypatch, tmp_path):
    _binding_with_triager(cfg, monkeypatch)
    triage = _crews()["Triage"]
    assert triage["id"] in ee_triage.load()
    assert crew_routes.scope_outside_factory(triage["labels"], "factory")  # it takes every untiered issue
    with mock.patch.object(ee_scope_fix, "_audit") as audit, \
            mock.patch.object(ee_scope_fix, "_refresh_prompt") as refresh:
        _read_facts(tmp_path, OWN_YML)
    now = _crews()["Triage"]["labels"]
    assert crew_scope.same(now, NARROW), now
    assert refresh.call_count == 1 and refresh.call_args.args[2]["labels"] == now  # the live crew's prompt too
    assert crew_routes.scope_outside_factory(now, "factory") is None
    assert audit.call_count == 1 and audit.call_args.args[:2] == ("scope_narrowed", "ok")
    note = ee_scope_fix.notes()[triage["id"]]
    assert note["was"] == triage["labels"] and crew_scope.same(note["now"], NARROW) and note["label"] == "factory"
    text = ee_scope_fix.note_text(note)
    assert text.startswith(f"Scope narrowed on {note['at'][:10]}: this repository works only issues labelled `factory`.")
    assert "Was: " in text and "Now: " in text
    # A second read of the same facts changes nothing more.
    with mock.patch.object(ee_scope_fix, "_audit") as audit:
        _read_facts(tmp_path, OWN_YML + "# a later commit\n")
    assert audit.call_count == 0


def test_573_in_full_mode_nothing_changes(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _binding_with_triager(cfg, monkeypatch)
    before = _crews()["Triage"]["labels"]
    with mock.patch.object(ee_scope_fix, "_audit") as audit:
        _read_facts(tmp_path, FACTORY_YML)
    assert _crews()["Triage"]["labels"] == before
    assert audit.call_count == 0 and ee_scope_fix.notes() == {}


def test_573_a_triager_already_inside_is_not_rewritten_and_gets_no_note(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _binding_with_triager(cfg, monkeypatch, scope='["factory", "!tier::*"]')
    before = _crews()["Triage"]["labels"]
    with mock.patch.object(ee_scope_fix, "_audit") as audit, \
            mock.patch.object(crew_store, "update_crew", wraps=crew_store.update_crew) as update:
        _read_facts(tmp_path, OWN_YML)
    assert _crews()["Triage"]["labels"] == before
    assert audit.call_count == 0 and update.call_count == 0 and ee_scope_fix.notes() == {}


def test_573_another_crew_with_a_wide_scope_is_left_to_its_person(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _binding_with_triager(cfg, monkeypatch)
    others = {n: c["labels"] for n, c in _crews().items() if n != "Triage"}
    assert others  # the config's own crew
    _read_facts(tmp_path, OWN_YML)
    assert {n: c["labels"] for n, c in _crews().items() if n != "Triage"} == others


def test_573_the_plan_of_use_the_factorys_merger_narrows_an_existing_wide_triager(  # noqa: F811
        gw, cfg, monkeypatch, tmp_path):
    _binding_with_triager(cfg, monkeypatch)
    # As on a gateway where the triager was not narrowed yet (the facts were kept before #573).
    monkeypatch.setattr(ee_scope_fix, "narrow_triagers", lambda _bid: [])
    _read_facts(tmp_path, OWN_YML)

    async def flow(call):
        return await call("POST", ROUTE)

    summary = run(flow)["summary"]
    assert "triager_scope_narrowed" in summary["notes"] and "triager_exists" in summary["notes"]
    assert summary["triager_scope"]["name"] == "Triage"
    assert crew_scope.same(summary["triager_scope"]["now"], NARROW)
    assert crew_routes.scope_outside_factory(summary["triager_scope"]["was"], "factory")
    config, _summary = ee_use_factory.desired(BID)
    crew = next(c for c in config["bindings"][0]["crews"] if c["name"] == "Triage")
    assert crew_scope.same(ee_config._scope_in(crew["scope"]), NARROW)


def test_573_a_triager_restricted_by_a_person_keeps_its_restriction(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """Review of !604: a triager scope the product did not give it is narrowed by adding the label,
    so the crew only loses issues; the stock "no tier label" scope gets the new triager's scope."""
    _binding_with_triager(cfg, monkeypatch, scope='["area::ui", "!tier::*"]')
    with mock.patch.object(ee_scope_fix, "_audit"):
        _read_facts(tmp_path, OWN_YML)
    now = _crews()["Triage"]["labels"]
    assert crew_scope.same(now, ["factory", "area::ui", "!tier::*"]), now
    assert crew_routes.scope_outside_factory(now, "factory") is None


def test_573_without_tier_labels_the_triager_is_not_narrowed(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _binding_with_triager(cfg, monkeypatch)
    before = _crews()["Triage"]["labels"]
    with mock.patch.object(ee_scope_fix, "_audit") as audit:
        _read_facts(tmp_path, "scope: {mode: own, label: factory}\n")
    assert _crews()["Triage"]["labels"] == before and audit.call_count == 0


def test_573_the_plan_narrows_every_wide_triager(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_needs_you

    monkeypatch.setattr(ee_needs_you, "scope_label", lambda _bid: "factory")
    crews = [{"name": "Triage", "role": "triager", "scope": "!tier::*"},
             {"name": "Triage 2", "role": "triager", "scope": ["area::ui", "!tier::*"]},
             {"name": "Inside", "role": "triager", "scope": ["factory", "!tier::*"]}]
    summary = {"notes": []}
    ee_use_factory._narrow_existing("b1", crews, ["tier::1", "tier::2", "tier::3"], summary)
    assert summary["notes"] == ["triager_scope_narrowed"]
    assert [s["name"] for s in summary["triager_scopes"]] == ["Triage", "Triage 2"]
    assert summary["triager_scope"] == summary["triager_scopes"][0]
    assert crew_scope.same(ee_config._scope_in(crews[0]["scope"]), NARROW)
    assert crew_scope.same(ee_config._scope_in(crews[1]["scope"]), ["factory", "area::ui", "!tier::*"])
    assert crews[2]["scope"] == ["factory", "!tier::*"]


def test_573_with_label_adds_the_label_to_each_alternative():
    assert crew_scope.with_label(["tier::2"], "factory") == ["factory", "tier::2"]
    assert crew_scope.same(crew_scope.with_label(["tier::1", "||", "tier::2"], "factory"),
                           ["factory", "tier::1", "||", "factory", "tier::2"])
    assert crew_scope.with_label([], "factory") == ["factory"]
    for scope in (["tier::2"], ["tier::1", "||", "tier::2"], [], ["!tier::*", "||", "factory::for_triage"]):
        assert crew_scope.outside_label(crew_scope.with_label(scope, "factory"), "factory") is None


class TestFixScope(_CrewRouteCase):
    """A crew a person set up, with a scope that can take an issue without the label."""

    def setUp(self) -> None:
        super().setUp()
        self.label = "factory"
        patcher = mock.patch.object(crew_routes, "factory_scope_label", side_effect=lambda *_a: self.label)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def fix(self, crew_id, **extra):
        return await self.call("POST", "/crew/scope-fix", body={"owner": OWNER, "repo": REPO, "id": crew_id, **extra})

    async def test_fix_scope_shows_the_old_and_the_new_scope_and_changes_nothing(self):
        crew = self.crew("Vega", labels=["tier::1", "||", "tier::2"])
        res = await self.fix(crew["id"])
        assert res.status == 200
        body = _payload(res)
        assert body["was"] == ["tier::1", "||", "tier::2"] and body["label"] == "factory"
        assert crew_scope.same(body["now"], ["factory", "tier::1", "||", "factory", "tier::2"])
        assert crew_store.read_crew(OWNER, REPO, crew["id"], self.root)["labels"] == ["tier::1", "||", "tier::2"]

    async def test_apply_stores_the_new_scope_as_an_ordinary_edit(self):
        crew = self.crew("Vega", labels=["tier::2"])
        now = _payload(await self.fix(crew["id"]))["now"]
        res = await self.fix(crew["id"], apply=True, now=now)
        assert res.status == 200
        stored = crew_store.read_crew(OWNER, REPO, crew["id"], self.root)["labels"]
        assert stored == now and crew_routes.scope_outside_factory(stored, "factory") is None
        page = _payload(await self.call("GET", "/crews", query={"owner": OWNER, "repo": REPO}))
        assert next(c for c in page["crews"] if c["id"] == crew["id"])["scope_problem"] is None

    async def test_apply_refreshes_the_live_crews_cached_prompt_as_an_edit_does(self):
        from kirocrew_ee.issue_radar.backend import crew_runtime

        refreshed = []

        async def refresh(state, owner, repo, crew, root, key):
            refreshed.append(crew["labels"])

        crew = self.crew("Vega", labels=["tier::2"])
        now = _payload(await self.fix(crew["id"]))["now"]
        with mock.patch.object(crew_runtime, "refresh_crew_loop_message", refresh):
            res = await self.fix(crew["id"], apply=True, now=now)
        assert res.status == 200 and refreshed == [now]

    async def test_apply_with_a_scope_other_than_shown_is_refused(self):
        crew = self.crew("Vega", labels=["tier::2"])
        res = await self.fix(crew["id"], apply=True, now=["tier::2"])
        assert res.status == 409 and _payload(res)["code"] == "scope_changed"
        assert crew_store.read_crew(OWNER, REPO, crew["id"], self.root)["labels"] == ["tier::2"]

    async def test_a_scope_inside_or_full_mode_has_nothing_to_fix(self):
        crew = self.crew("Deneb", labels=["factory", "tier::1"])
        assert (await self.fix(crew["id"])).status == 409
        self.label = None
        other = self.crew("Vega", labels=["tier::2"])
        res = await self.fix(other["id"])
        assert res.status == 409 and _payload(res)["code"] == "scope_inside"

    async def test_the_crews_page_shows_the_note_until_it_is_dismissed(self):
        crew = self.crew("Vega", labels=["factory", "tier::1"])
        note = {"at": "2026-11-30T12:00:00Z", "was": ["tier::1"], "now": ["factory", "tier::1"], "label": "factory"}
        with mock.patch.object(ee_steps, "_data_dir", return_value=self.root):
            ee_scope_fix._keep_note(crew["id"], note)
            page = _payload(await self.call("GET", "/crews", query={"owner": OWNER, "repo": REPO}))
            row = next(c for c in page["crews"] if c["id"] == crew["id"])
            assert row["scope_note"] == ee_scope_fix.note_text(note)
            assert row["scope_note"].startswith("Scope narrowed on 2026-11-30: this repository works only issues "
                                                "labelled `factory`. Was: ")
            res = await self.call("POST", "/crew/scope-note/dismiss", body={"owner": OWNER, "repo": REPO, "id": crew["id"]})
            assert res.status == 200 and _payload(res) == {"dismissed": True}
            page = _payload(await self.call("GET", "/crews", query={"owner": OWNER, "repo": REPO}))
            assert next(c for c in page["crews"] if c["id"] == crew["id"])["scope_note"] is None

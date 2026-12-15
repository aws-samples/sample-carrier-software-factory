"""The free-hands panel's route (#512): ``GET /crews/coverage``.

The fixture ``MOCKUP`` is the gateway the issue's mockup was read from (2026-11-28): its
crews, their scopes and slots, and the open issues by their labels.
"""

from __future__ import annotations

import asyncio
import json

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import crew_scope, crew_store, ee_coverage, ee_gateway, ee_needs_you, provider, store

from .test_ee_repo_state import app_data  # noqa: F401 - a fixture
from .test_ee_setup_routes import BASE, HOST, OWNER, _auth, gw  # noqa: F401 - gw is a fixture

CLAIM = "crew: in progress"
KEY = provider.key_from_parts("northwind", "storefront", "gitlab", HOST)


def _scope(*blocks):
    out = []
    for i, b in enumerate(blocks):
        out += ([crew_scope.OR] if i else []) + list(b)
    return out


def _crew(name, scope, *, running=True, max_open=3, used=0):
    return {"id": f"c_{name.lower()}", "name": name, "scope": scope, "running": running,
            "max_open": max_open, "open": used}


def _issues(*groups):
    out = []
    for count, labels, claimed in groups:
        out += [{"number": len(out) + n + 1, "labels": [*labels, *([CLAIM] if claimed else [])]} for n in range(count)]
    return out


MOCKUP_CREWS = [
    *(_crew(n, ["e2e"], used=u) for n, u in (("Medusa", 1), ("E2eeg", 0), ("Fornax", 0), ("Leo", 0))),
    _crew("Draco", ["factory", "tier::5"]), _crew("Cocoon", ["factory", "tier::5"]),
    _crew("Carina", ["factory", "factory::urgent", "!tier::3"]),
    _crew("Fireworks", ["factory", "tier::2"], used=1), _crew("Grus", ["factory", "tier::2"]),
    _crew("Cigar", ["factory::urgent || tier::2", "factory || tier::2"]),  # stored in the form before #147
    _crew("Butterfly", _scope(["factory::urgent", "factory", "!tier::3"], ["tier::2"]), running=False),
]
MOCKUP_ISSUES = _issues(
    (38, [], 0), (1, ["e2e"], 1), (1, ["e2e"], 0), (1, ["factory", "tier::2"], 1), (9, ["factory", "tier::3"], 0),
    (2, ["factory", "tier::4"], 0), (1, ["factory::for_triage"], 0), (1, ["factory::urgent", "tier::2"], 0),
    (6, ["tier::3"], 0), (1, ["tier::4"], 0))


def _cut(out, family):
    return next(c["rows"] for c in out["cuts"] if c["family"] == family)


def _line(row):
    """A row as the panel reads it: who, numbers, what else, the main answer and its notes."""
    name = {"label": lambda: row["label"], "none": lambda: f"no {row['family']}"}.get(
        row["kind"], lambda: " ".join(row["labels"] + [f"!{x}" for x in row["excludes"]]) or "any")()
    notes = [f"{n['kind']} {'+'.join(n['labels'])}: {','.join(n['crews'])}" for n in row["notes"]]
    needs = None if row["also_needs"] is None else "+".join(row["also_needs"])
    return (name, row["waiting"], row["in_progress"], row["no_crew"], needs, ",".join(row["crews"]),
            notes, f"{row['slots']['free']}/{row['slots']['total']}", row["verdict"])


def test_the_mockup_gateway_gives_the_mockups_rows_for_both_cuts():
    out = ee_coverage.build(MOCKUP_CREWS, MOCKUP_ISSUES, CLAIM)
    assert (out["crews_running"], out["crews_total"], out["slots"]) == (10, 11, {"free": 28, "total": 30})
    assert out["default_family"] == "tier::" and [c["family"] for c in out["cuts"]] == ["tier::", "factory::"]
    assert [_line(r) for r in _cut(out, "tier::")] == [
        ("tier::2", 1, 1, 0, "factory", "Fireworks,Grus,Cigar",
         ["without factory: Cigar", "with factory::urgent: Carina"], "8/9", "hands_free"),
        ("tier::3", 0, 0, 15, "factory+factory::urgent", "Cigar", [], "3/3", "only_extra"),
        ("tier::4", 0, 0, 3, "factory+factory::urgent", "Carina,Cigar", [], "6/6", "only_extra"),
        ("tier::5", 0, 0, 0, "factory", "Draco,Cocoon", ["with factory::urgent: Carina,Cigar"], "6/6", "hands_free"),
        ("no tier::", 0, 0, 39, "factory+factory::urgent", "Carina,Cigar", [], "6/6", "only_extra"),
        ("e2e", 1, 1, 0, "", "Medusa,E2eeg,Fornax,Leo", [], "11/12", "hands_free"),
    ]
    # The mockup counts the claimed factory + tier::2 issue in both kinds that take it; an
    # issue is counted in one row, the first kind of its own that takes it.
    assert [_line(r) for r in _cut(out, "factory::")] == [
        ("factory::for_triage", 0, 0, 1, None, "", [], "0/0", "nobody"),
        ("factory::urgent", 0, 0, 0, "factory", "Carina,Cigar", [], "6/6", "hands_free"),
        ("no factory::", 0, 0, 56, None, "", [], "0/0", "nobody"),
        ("e2e", 1, 1, 0, "", "Medusa,E2eeg,Fornax,Leo", [], "11/12", "hands_free"),
        ("factory tier::5", 0, 0, 0, "", "Draco,Cocoon", [], "6/6", "hands_free"),
        ("factory tier::2", 0, 1, 0, "", "Fireworks,Grus", [], "5/6", "hands_free"),
        ("tier::2", 1, 0, 0, "", "Cigar", [], "3/3", "hands_free"),
    ]
    rows = {tuple(r["crews"]): r for r in out["crews"]}
    assert rows[("Medusa", "E2eeg", "Fornax", "Leo")]["slots"] == {"free": 11, "total": 12}
    assert rows[("Butterfly",)]["state"] == "paused" and rows[("Draco", "Cocoon")]["scope"] == "all of factory, tier::5"


def test_the_default_cut_is_the_family_most_crews_name_and_a_tie_goes_by_name():
    crews = [_crew("A", ["prio::high", "area::ui"]), _crew("B", ["area::api"]), _crew("C", ["prio::low"])]
    assert ee_coverage.families([{**c, "blocks": [c["scope"]]} for c in crews]) == ["area::", "prio::"]
    assert ee_coverage.build(crews, [], CLAIM)["default_family"] == "area::"
    crews.append(_crew("D", ["!prio::low"]))
    assert ee_coverage.build(crews, [], CLAIM)["default_family"] == "prio::"


def test_another_vocabulary_works_with_no_code_change():
    crews = [_crew("Ann", ["area::ui", "prio::high"]), _crew("Bob", ["area::api"], used=3)]
    out = ee_coverage.build(crews, _issues((2, ["area::api"], 0), (1, ["area::ui"], 1), (1, ["bug"], 0)), CLAIM)
    assert [_line(r) for r in _cut(out, "area::")] == [
        ("area::api", 2, 0, 0, "", "Bob", [], "0/3", "hands_busy"),
        ("area::ui", 0, 1, 0, "prio::high", "Ann", [], "3/3", "hands_free"),
        ("no area::", 0, 0, 1, None, "", [], "0/0", "nobody"),
    ]
    assert [_line(r)[0] for r in _cut(out, "prio::")] == ["prio::high", "no prio::", "area::api"]


def test_a_scope_with_nested_groups_is_read_as_its_blocks():
    scope = ["area::ui", "(", "prio::high", "||", "(", "bug", "prio::low", ")", ")"]
    out = ee_coverage.build([_crew("Ann", scope)], _issues((1, ["area::ui", "bug", "prio::low"], 0)), CLAIM)
    (ui, none) = _cut(out, "area::")
    assert _line(ui)[:6] == ("area::ui", 1, 0, 0, "prio::high", "Ann")
    assert ui["notes"] == []  # the other block adds no crew, so it is no exception
    assert none["verdict"] == "nobody"
    assert [_line(r)[:5] for r in _cut(out, "prio::")] == [
        ("prio::high", 0, 0, 0, "area::ui"), ("prio::low", 1, 0, 0, "area::ui+bug"), ("no prio::", 0, 0, 0, None)]


def test_a_scope_too_long_to_flatten_gives_no_row_and_says_so():
    long = [f"a{i}::x || a{i}::y" for i in range(7)]  # 2**7 blocks, past MAX_BLOCKS
    assert not crew_scope.is_rows(crew_scope.to_rows(long))
    out = ee_coverage.build([_crew("Long", long), _crew("Bob", ["area::api"])],
                            _issues((1, ["a0::x", "a1::x", "a2::x", "a3::x", "a4::x", "a5::x", "a6::x"], 0)), CLAIM)
    assert [c["family"] for c in out["cuts"]] == ["area::"]
    assert [_line(r)[:4] for r in _cut(out, "area::")] == [("area::api", 0, 0, 0), ("no area::", 1, 0, 0)]
    assert [(r["crews"], r["too_long"]) for r in out["crews"]] == [(["Long"], True), (["Bob"], False)]


def test_a_crew_with_an_empty_scope_is_a_kind_of_its_own():
    out = ee_coverage.build([_crew("All", []), _crew("Bob", ["area::api"])], _issues((3, ["bug"], 0)), CLAIM)
    rows = _cut(out, "area::")
    assert [_line(r) for r in rows][-1] == ("any", 3, 0, 0, "", "All", [], "3/3", "hands_free")
    assert _line(rows[1])[:4] == ("no area::", 0, 0, 0)
    assert out["crews"][0]["scope"] == ""


def test_a_negated_condition_rules_its_row_out():
    out = ee_coverage.build([_crew("Ann", ["bug", "!prio::low"])], _issues((1, ["bug", "prio::low"], 0)), CLAIM)
    low, none = _cut(out, "prio::")
    assert _line(low) == ("prio::low", 0, 0, 1, None, "", [], "0/0", "nobody")
    assert _line(none)[4:] == ("bug", "Ann", [], "3/3", "only_extra")


def test_a_remark_block_belongs_to_the_rows_and_another_block_is_a_kind_of_its_own():
    crews = [_crew("Ann", ["team", "prio::high"]), _crew("Rem", ["team"]), _crew("Own", ["docs"])]
    out = ee_coverage.build(crews, _issues((1, ["team"], 0), (1, ["docs", "team"], 0)), CLAIM)
    high, none, docs = _cut(out, "prio::")
    assert _line(high)[4:] == ("team", "Ann,Rem", [], "6/6", "hands_free")
    assert _line(none)[1:] == (1, 0, 0, "team", "Rem", [], "3/3", "only_extra")
    assert _line(docs)[:6] == ("docs", 1, 0, 0, "", "Own")


def test_paused_draining_and_retired_crews_give_no_hands_and_no_crew_counts(gw, app_data, monkeypatch):  # noqa: F811
    root = store.provider_root(root=None, provider=KEY.provider, host=KEY.host)
    crews = [{"id": "c_on", "name": "On", "labels": ["area::api"], "max_open": 2},
             {"id": "c_off", "name": "Off", "labels": ["area::ui"], "max_open": 2, "enabled": False},
             {"id": "c_dr", "name": "Dr", "labels": ["area::ui"], "max_open": 2, "draining_since": "2026-11-28T10:00:00Z"},
             {"id": "c_held", "name": "Held", "labels": ["area::db"], "max_open": 2},
             {"id": "c_gone", "name": "Gone", "labels": ["area::ui"], "max_open": 2, "retired_at": "2026-11-01T00:00:00Z"}]
    monkeypatch.setattr(ee_needs_you, "_crews", lambda *_a: [dict(c) for c in crews])
    def used(_o, _r, cid, _root=None, open_only=False):
        if cid == "c_dr":
            raise OSError("an unreadable ledger")
        # #711: coverage reads the open items themselves, for each crew's cause (take_block).
        return [{"number": n, "phase": "awaiting-ci"} for n in range({"c_on": 1}.get(cid, 0))]

    monkeypatch.setattr(crew_store, "list_work_items", used)
    monkeypatch.setattr(ee_gateway, "crew_off_reason",
                        lambda _h, _o, _r, crew: "held" if crew["id"] == "c_held" else None)
    store.write_issues_cache("northwind", "storefront", [
        {"number": 1, "title": "a", "labels": [{"name": "area::ui"}], "state": "open"},
        {"number": 2, "title": "b", "labels": ["area::api", CLAIM], "state": "open"}], root=root)

    @web.middleware
    async def agent(request, handler):
        if request.headers.get("X-Test-Caller") == "agent":
            request["kirocrew_agent_session"] = "s1"
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[_auth, agent])
        app["state"] = type("S", (), {"owner_id": OWNER})()
        ee_coverage.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            async def call(caller="owner"):
                q = f"{BASE}/crews/coverage?owner=northwind&repo=storefront&provider=gitlab&host={HOST}"
                resp = await client.get(q, headers={"X-Test-Caller": caller})
                return resp.status, json.loads(await resp.text())

            assert (await call("agent"))[0] == 403
            assert (await call())[1]["error"] == "repo_not_connected"
            gw.connected.add((HOST, "northwind", "storefront"))
            return await call()

    status, out = asyncio.run(main())
    assert status == 200
    assert "triager" not in out["gateway"] and "merger" not in out["gateway"]  # #568: no gateway-wide switch
    assert (out["crews_running"], out["crews_total"], out["slots"]) == (1, 4, {"free": 1, "total": 2})
    assert [(r["crews"], r["state"]) for r in out["crews"]] == [
        (["On"], "running"), (["Off"], "paused"), (["Dr"], "draining"), (["Held"], "held")]
    assert out["crews"][2]["slots"] == {"free": 0, "total": 2}  # an unreadable ledger claims no free hands
    assert [_line(r) for r in _cut(out, "area::")] == [
        ("area::api", 0, 1, 0, "", "On", [], "1/2", "hands_free"),
        ("area::db", 0, 0, 0, None, "", [], "0/0", "nobody"),
        ("area::ui", 0, 0, 1, None, "", [], "0/0", "nobody"),
        ("no area::", 0, 0, 0, None, "", [], "0/0", "nobody"),
    ]


def test_scopes_that_name_no_family_give_only_kinds_of_their_own():
    out = ee_coverage.build([_crew("Ann", ["bug"]), _crew("Bob", ["docs", "!wontfix"], running=False)],
                            _issues((2, ["bug"], 0), (1, ["docs"], 0), (1, [], 0)), CLAIM)
    assert out["default_family"] is None and [c["family"] for c in out["cuts"]] == [None]
    assert [_line(r) for r in out["cuts"][0]["rows"]] == [
        ("bug", 2, 0, 0, "", "Ann", [], "3/3", "hands_free"),
        ("docs !wontfix", 0, 0, 1, None, "", [], "0/0", "nobody"),
    ]

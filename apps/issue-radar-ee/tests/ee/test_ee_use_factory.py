"""The set-up block's "Use the factory's merger" (``POST /bindings/{id}/factory-merger``).

A binding as the dashboard makes it (the built-in merger step, no triager crew)
on a repository that has the factory: the route plans, and then makes, what the
factory installer's guide does with ``ee-config apply``. The gateway, its fake
forge and the config helpers are the ones of ``test_ee_config``.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import (
    crew_store,
    ee_config,
    ee_creds,
    ee_gateway,
    ee_merger,
    ee_needs_you,
    ee_repo_state,
    ee_setup_routes,
    ee_steps,
    ee_triage,
    ee_use_factory,
)

from .test_ee_config import CONFIG, _key, _write, cfg  # noqa: F401 - cfg is a fixture
from .test_ee_setup_routes import BASE, HOST, OWNER, SECRETS, _auth, gw  # noqa: F401 - gw is a fixture

BID = "stand-calc"
ROUTE = f"/bindings/{BID}/factory-merger"
TRIAGE_BLOCK = """\
      - name: Triage
        role: triager
        prompt_file: factory/triage-prompt.md
        scope: "!tier::*"
"""
#: The guide's step, run by this gateway's own interpreter (the core's Python), not a python3 of PATH (#463).
GUIDE_RUN = [sys.executable, "-I", "factory/factory-merger.py", "--once", "--forge", "gitlab", "--url", f"https://{HOST}",
             "--project", "ee-probe/calc", "--token-env", "FACTORY_MERGER_TOKEN"]
FACTORY_YML = "tiers:\n  t1: {label: 'tier::1'}\n  t2: {label: 'tier::2'}\n  t3: {label: 'tier::3', needs_start: true}\n"


def _app() -> web.Application:
    app = web.Application(middlewares=[_auth])
    app["state"] = SimpleNamespace(owner_id=OWNER)
    ee_setup_routes.register_routes(app)
    ee_config.register_routes(app)
    ee_use_factory.register_routes(app)
    return app


def run(fn, caller="owner"):
    async def main():
        async with TestClient(TestServer(_app())) as client:
            async def call(method, path, body=None, *, status=200):
                resp = await client.request(method, BASE + path, data=json.dumps(body if body is not None else {}),
                                            headers={"X-Test-Caller": caller, "Content-Type": "application/json"})
                text = await resp.text()
                assert not [s for s in SECRETS if s in text], (method, path, "answer contains a secret")
                assert resp.status == status, (method, path, resp.status, text)
                return json.loads(text)

            return await fn(call)

    return asyncio.run(main())


def _dashboard_binding(cfg, monkeypatch, tmp_path, *, files=("factory.yml", "factory/factory-merger.py",  # noqa: F811
                                                            "factory/triage-prompt.md"), yml=FACTORY_YML):
    """The binding as the dashboard leaves it: the built-in merger step and one crew, no triager crew. Then a
    step run's checkout of the default branch with *files* in it."""
    assert TRIAGE_BLOCK in CONFIG
    text = CONFIG.replace("WSROOT", str(cfg.ws)).replace(TRIAGE_BLOCK, "").split("    steps:\n")[0] + (
        "    steps:\n      merger: {kind: builtin, rules_file: .issue-radar-ee/merge.yml, every_secs: 60}\n")
    path = _write(cfg.dir / "dashboard.yaml", text, 0o644)

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(path)})

    assert run(flow)["applied"] is True
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: True)
    wt = tmp_path / "checkout"
    for name in files:
        (wt / name).parent.mkdir(parents=True, exist_ok=True)
        (wt / name).write_text(yml if name == "factory.yml" else "x\n")
    wt.mkdir(exist_ok=True)
    ee_steps._keep_repo_facts(BID, "main", wt)  # what every step run does with its checkout


def _roles_file(gw):  # noqa: F811
    doc = json.loads(gw.roles_file.read_text())
    return doc["credentials"], doc["forges"]


def _crews():
    return {c["name"]: c for c in crew_store.list_crews("ee-probe", "calc", ee_config._scope(_key()))}


def _factory_line():
    """The repository's reading and its set-up line, as ``GET /repos/state`` builds them."""
    found = ee_repo_state.factory_state(ee_repo_state._steps(), BID)
    return found, ee_repo_state._factory_item(found, reports=ee_repo_state._merger_reports(found, BID))


def test_the_plan_names_the_three_changes_and_writes_nothing(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    found, line = _factory_line()
    # a line to do: the repository is not called set up while another merger runs for it
    assert (line["state"], line["code"], found["merger_step"]) == ("todo", "factory_merger_not_used", "builtin")
    before = (ee_steps.load_steps(), _roles_file(gw), sorted(_crews()))

    async def flow(call):
        return await call("POST", ROUTE)

    plan = run(flow)
    assert plan["applied"] is False
    assert [(c["op"], c["kind"], c["id"]) for c in plan["changes"]] == [
        ("update", "settings", BID), ("create", "crew", f"{BID}/Triage"), ("update", "step", f"{BID}/merger")]
    # only this binding's own things: no credential, no forge, no other binding, nothing left alone is listed
    assert not [c for c in plan["changes"] if c["kind"] in ("credential", "forge", "binding", "repo", "tracker")]
    assert plan["counts"] == {"create": 1, "update": 2, "noop": 0, "unmanaged": 0, "unsupported": 0, "error": 0}
    # the same table `ee-config plan` prints for that config
    assert plan["text"].splitlines()[0].split() == ["OP", "KIND", "ID", "DETAIL"]
    assert "create      crew        stand-calc/Triage" in plan["text"] and plan["text"].endswith("applied=false unverified=0\n")
    assert plan["summary"] == {
        "merger": {"was": "builtin", "run": GUIDE_RUN},
        "triager": {"name": "Triage", "scope": [*(f"!tier::{n}" for n in (1, 2, 3)), "||", "factory::for_triage"],
                    "prompt_file": "factory/triage-prompt.md"},
        "labels": ["tier::2", "tier::3", "factory::for_triage"],  # tier::1 is writable already
        "notes": plan["summary"]["notes"],
        # this factory.yml names nobody and merges nothing by itself; the page's people are shown beside it
        "decides": {"humans": [], "automerge": [], "triager": [], "feature_branches": "feature/*", "own_accounts": [],
                    "page_humans": list(ee_creds.load_roles()["bindings"][BID].get("humans") or [])}}
    assert (ee_steps.load_steps(), _roles_file(gw), sorted(_crews())) == before


def test_the_change_is_made_by_the_config_path_and_the_line_is_done(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    creds_and_forges = _roles_file(gw)

    async def flow(call):
        plan = await call("POST", ROUTE)
        stale = await call("POST", ROUTE, {"apply": True, "expected": "0" * 64}, status=409)
        unsaid = await call("POST", ROUTE, {"apply": True}, status=409)
        done = await call("POST", ROUTE, {"apply": True, "expected": plan["digest"]})
        again = await call("POST", ROUTE, status=409)
        exported = await call("GET", "/config/export")
        return plan, stale, unsaid, done, again, await call("POST", "/config/plan", {"config": exported})

    plan, stale, unsaid, done, again, replan = run(flow)
    assert stale["error"] == unsaid["error"] == "plan_changed"  # never applied without the plan that was shown
    assert done["applied"] is True and not [c for c in done["changes"] if c["op"] == "error"], done
    step = ee_steps.load_steps()[BID]["merger"]
    assert (step["kind"], step["run"], step["secrets"]) == ("command", GUIDE_RUN, {"FACTORY_MERGER_TOKEN": "role:merger"})
    crews = _crews()
    assert sorted(crews) == ["Alpha", "Triage"]
    assert ee_triage.load()[crews["Triage"]["id"]] == {"binding": BID, "prompt_file": "factory/triage-prompt.md"}
    # #154: stored as a release before #147 reads it, the same answer
    assert crews["Triage"]["labels"] == [f"!tier::{n} || factory::for_triage" for n in (1, 2, 3)]
    # #88: the crew sees an untiered issue and a tiered one a person asked to triage again, nothing else.
    from kirocrew_ee.issue_radar.backend.crew_routes import scope_allows
    scope = crews["Triage"]["labels"]
    assert scope_allows(scope, {"bug"}) and scope_allows(scope, {"tier::3", "factory::for_triage"})
    assert not scope_allows(scope, {"tier::3"})
    settings = crew_store.read_settings("ee-probe", "calc", ee_config._scope(_key()))
    assert settings["crew_writable_labels"] == ["tier::1", "tier::2", "tier::3", "factory::for_triage"]
    # no credential and no forge was touched
    assert _roles_file(gw) == creds_and_forges
    # the line reads done, the route has nothing more to offer, and the config path agrees
    found, line = _factory_line()
    assert line == {"key": "factory", "state": "done", "detail": "Installed, as a step last read the default branch."}
    assert found["merger_step"] == "factory"
    assert again["error"] == "factory_merger_in_use"
    assert not [c for c in replan["changes"] if c["op"] in ("create", "update", "error")], replan["changes"]


def test_the_plan_names_the_rights_the_mergers_app_lacks(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """The App the dashboard made for the built-in merger cannot do what the factory's merger does:
    the preview says which rights, from the last access check. Nothing is asked of the code host."""
    _dashboard_binding(cfg, monkeypatch, tmp_path)

    async def flow(call):
        return await call("POST", ROUTE)

    assert "merger_rights" not in run(flow)["summary"]  # never checked: nothing is said
    app = {"metadata": "read", "contents": "write", "pull_requests": "read", "checks": "read", "statuses": "read",
           "workflows": "write"}  # #570: the dashboard makes the merger's App with Workflows
    stored = {"binding": BID, "ok": True, "problems": [], "warnings": [],
              "roles": [{"role": "merger", "login": "acme-merger[bot]", "app_permissions": app}]}
    ee_repo_state.save_verify(ee_creds.load_roles(), stored)
    plan = run(flow)
    assert plan["summary"]["merger_rights"] == {
        "login": "acme-merger[bot]", "missing": "Pull requests: Read and write · Issues: Read and write · Actions: Read-only"}
    # it is part of what was shown: a plan read before the check is no longer this one
    stored["roles"][0]["app_permissions"] = {**app, "pull_requests": "write", "issues": "write", "actions": "read"}
    ee_repo_state.save_verify(ee_creds.load_roles(), stored)
    granted = run(flow)
    assert "merger_rights" not in granted["summary"] and granted["digest"] != plan["digest"]


def test_without_the_prompt_or_the_tier_labels_no_triager_crew_is_made(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path, files=("factory.yml", "factory/factory-merger.py"))

    async def flow(call):
        return await call("POST", ROUTE)

    plan = run(flow)
    assert plan["summary"]["triager"] is None and plan["summary"]["notes"] == ["accounts_not_compared", "no_triage_prompt"]
    assert [(c["kind"], c["op"]) for c in plan["changes"]] == [("settings", "update"), ("step", "update")]
    # a factory.yml that names no tier: the merger step only
    wt = tmp_path / "checkout"
    (wt / "factory.yml").write_text("humans: [maria]\n")
    (wt / "factory").joinpath("triage-prompt.md").write_text("x\n")
    ee_steps._keep_repo_facts(BID, "main", wt)
    plan = run(flow)
    assert plan["summary"]["labels"] == [] and plan["summary"]["triager"] is None
    assert plan["summary"]["notes"] == ["accounts_not_compared", "no_tier_labels"]
    assert [(c["kind"], c["op"]) for c in plan["changes"]] == [("step", "update")]


def test_it_is_refused_without_the_factory_for_a_stranger_and_for_an_unknown_binding(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path, files=("README.md",))
    steps = ee_steps.load_steps()

    async def flow(call):
        return (await call("POST", ROUTE, status=409), await call("POST", ROUTE, {"apply": True}, status=409),
                await call("POST", "/bindings/nobody/factory-merger", status=404),
                await call("POST", ROUTE, {"apply": "yes"}, status=400))

    refused = run(flow)
    assert [r["error"] for r in refused] == ["factory_not_installed", "factory_not_installed", "binding_not_found",
                                             "bad_request"]

    async def crew(call):
        return await call("POST", ROUTE, {"apply": True}, status=403)

    run(crew, caller="crew")  # owner only, like the config routes
    assert ee_steps.load_steps() == steps
    # a reading from before this was kept says nothing about the prompt
    ee_needs_you._keep_facts(BID, {"version": 1, "default_branch": "main", "tiers": None,
                                   "factory": {"config": "ok", "merger": "ok"}})
    assert ee_needs_you.triage_prompt(BID) is None and ee_needs_you.triage_prompt(None) is None
    # ... and nothing about who approves: no plan is shown without the people and tiers factory.yml holds
    assert ee_needs_you.decides(BID) is None

    async def unread(call):
        return await call("POST", ROUTE, status=409)

    assert run(unread)["error"] == "factory_people_unread" and ee_steps.load_steps() == steps


def test_the_plan_says_who_decides_from_now_on_and_holds_the_person_to_it(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """Security review B1: the click moves "who may approve and what merges with no approval" from the
    page to factory.yml. The plan carries the file's people and self-merging tiers, they are in the
    digest, and a person who is one of the app's own accounts is named."""
    yml = ("humans: [maria.keller, Stand-Crew-Bot]\ntriager: stand-triager\ndesigns: {branches: 'feat/*'}\n"
           "tiers:\n  t1: {label: 'tier::1', automerge: true}\n  t2: {label: 'tier::2'}\n")
    _dashboard_binding(cfg, monkeypatch, tmp_path, yml=yml)
    page = list(ee_creds.load_roles()["bindings"][BID].get("humans") or [])

    async def flow(call):
        return await call("POST", ROUTE)

    plan = run(flow)
    assert plan["summary"]["decides"] == {"humans": ["maria.keller", "Stand-Crew-Bot"], "automerge": ["tier::1"],
                                          "triager": ["stand-triager"], "feature_branches": "feat/*",
                                          "page_humans": page, "own_accounts": []}
    # an account of this repository whose user name is not on record: a miss among them is said, not silent
    roles = ee_creds.load_roles()
    refs = [*roles["forges"][roles["bindings"][BID]["forge"]]["roles"].items(), *roles["bindings"][BID].get("roles", {}).items()]
    ee_merger.record_ref_logins(HOST, {r: f"ee-{r}" for name, r in refs if name != "operator"}
                                | {r: f"ee-{r}" for r in roles["bindings"][BID].get("crews", {}).values()})
    assert "own_accounts_unchecked" not in run(flow)["summary"]["notes"]
    ee_merger.forget_ref_login(next(r for name, r in refs if name != "operator"))
    assert "own_accounts_unchecked" in run(flow)["summary"]["notes"]
    # one of them is an account this app signs in as (any case): "a crew approves itself" is named, not blocked
    ee_merger.record_ref_logins(HOST, {"some-crew-ref": "stand-crew-bot"})
    warned = run(flow)
    assert warned["summary"]["decides"]["own_accounts"] == ["Stand-Crew-Bot"] and warned["digest"] != plan["digest"]
    # factory.yml changes between the plan and the change (a person more, a tier that merges by itself): refused
    wt = tmp_path / "checkout"
    for changed in (yml.replace("maria.keller", "maria.keller, tom.reyes"), yml.replace("{label: 'tier::2'}", "{label: 'tier::2', automerge: true}")):
        (wt / "factory.yml").write_text(changed)
        ee_steps._keep_repo_facts(BID, "main", wt)

        async def stale(call):
            return await call("POST", ROUTE, {"apply": True, "expected": warned["digest"]}, status=409)

        assert run(stale)["error"] == "plan_changed"
    assert ee_repo_state.factory_state(ee_repo_state._steps(), BID)["merger_step"] == "builtin"  # nothing was written
    # the merger file as a symbolic link is not the factory's merger: refused
    (wt / "factory" / "factory-merger.py").unlink()
    (wt / "factory" / "factory-merger.py").symlink_to(wt / "factory.yml")
    ee_steps._keep_repo_facts(BID, "main", wt)

    async def link(call):
        return await call("POST", ROUTE, status=409)

    assert run(link)["error"] == "factory_not_installed"


def test_with_the_installers_factory_yml_the_plan_takes_the_tier_keys_as_the_labels(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """The installer's file names no label: its tiers T1..T4 are the labels. They were not read, so the
    plan made no label writable and added no triager crew."""
    yml = ("humans: [maria.keller]\ntiers:\n  T1: {title: Fix}\n  T2: {title: Addition}\n"
           "  T3: {title: Behaviour change, needs_start: contracts}\n  T4: {title: New concept}\n")
    _dashboard_binding(cfg, monkeypatch, tmp_path, yml=yml)

    async def flow(call):
        return await call("POST", ROUTE)

    summary = run(flow)["summary"]
    assert summary["labels"] == ["T1", "T2", "T3", "T4", "factory::for_triage"] and "no_tier_labels" not in summary["notes"]
    assert summary["triager"]["scope"] == [*(f"!T{n}" for n in (1, 2, 3, 4)), "||", "factory::for_triage"]


def test_factory_decides_reads_the_file_as_the_factorys_merger_does():
    """As widely as merger/factory-merger.py's Config: a preview that reads less would hide a person
    or a tier that merges by itself."""
    read = ee_needs_you.factory_decides
    rest = {"triager": [], "feature_branches": "feature/*"}
    # one name for a list; any truthy automerge; a tier without a label is its key; every entry counts as text
    assert read("humans: alice\ntiers:\n  a: {label: 'tier::1', automerge: true}\n  b: {label: 'tier::2', automerge: 'no'}\n"
                "  c: {automerge: 1}\n  d: {label: 5, automerge: true}\n  e:\n  f: {label: 'tier::6', automerge: false}\n") == {
        "humans": ["alice"], "automerge": ["tier::1", "tier::2", "c", "5"], **rest}
    assert read("humans: [alice, 7, 1.5]\ntriager: [bot-a, bot-b]\ndesigns: {branches: 'work/*'}\n") == {
        "humans": ["alice", "7", "1.5"], "automerge": [], "triager": ["bot-a", "bot-b"], "feature_branches": "work/*"}
    assert read("tiers: {}\n") == {"humans": [], "automerge": [], **rest}  # a mapping that names nobody
    # what the merger refuses, and what cannot be shown whole, is not shown in part
    for bad in ("- a\n", ": :", "humans: {a: 1}\n", "tiers: [a]\n", "tiers: {a: 5}\n", "designs: [x]\n",
                "humans: [" + ", ".join(f"p{i}" for i in range(101)) + "]\n",
                "tiers:\n" + "".join(f"  t{i}: {{automerge: true}}\n" for i in range(51))):
        assert read(bad) is None, bad


def test_the_step_is_the_guides_for_github_too():
    step = ee_use_factory.merger_step({"kind": "github", "host": "github.com"}, "northwind/web")
    assert step == {"kind": "command", "every_secs": 60, "secrets": {"FACTORY_MERGER_TOKEN": "role:merger"},
                    "run": [sys.executable, "-I", "factory/factory-merger.py", "--once", "--forge", "github", "--url",
                            "https://github.com", "--project", "northwind/web", "--token-env", "FACTORY_MERGER_TOKEN"]}
    assert ee_creds  # the secret is named by role only: no token value is in the step


def test_the_plan_runs_the_merger_with_the_cores_python_where_path_has_no_pyyaml(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """#463: on a home whose step PATH finds only a python3 without PyYAML, the plan's step runs the
    gateway's own interpreter by its absolute path, and that interpreter has PyYAML."""
    shims = tmp_path / "shims"
    shims.mkdir()
    old = shims / "python3"
    old.write_text("#!/bin/sh\necho \"No module named 'yaml'\" >&2\nexit 1\n")
    old.chmod(0o755)
    monkeypatch.setenv("PATH", f"{shims}{os.pathsep}{os.environ.get('PATH', '')}")  # its python3 comes first
    _dashboard_binding(cfg, monkeypatch, tmp_path)

    async def flow(call):
        return await call("POST", ROUTE)

    run_ = run(flow)["summary"]["merger"]["run"]
    assert run_[0] == sys.executable and os.path.isabs(run_[0]) and run_[0] != "python3", run_
    assert run_[1:3] == ["-I", "factory/factory-merger.py"]
    # the interpreter the step names imports yaml with -I and the step's fixed PATH, as the runner starts it
    env = {"PATH": os.pathsep.join(ee_steps.STEP_PATH), "HOME": str(tmp_path)}
    done = subprocess.run([run_[0], "-I", "-c", "import yaml"], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_a_gateway_that_cannot_tell_its_python_refuses_the_plan(monkeypatch):
    monkeypatch.setattr(ee_use_factory.sys, "executable", "")
    with pytest.raises(ee_setup_routes.SetupError) as exc:
        ee_use_factory.merger_step({"kind": "gitlab", "host": HOST}, "ee-probe/calc")
    assert exc.value.code == "core_python_unknown"


def test_a_second_binding_and_its_crews_are_not_touched(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    other = ee_creds.load_roles()
    other["bindings"]["stand-other"] = {**other["bindings"][BID], "project": "ee-probe/other", "crews": {}}
    ee_creds.save_roles(other)
    ee_steps.put_step("stand-other", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    before = json.loads(gw.roles_file.read_text())["bindings"]["stand-other"]

    async def flow(call):
        plan = await call("POST", ROUTE)
        return plan, await call("POST", ROUTE, {"apply": True, "expected": plan["digest"]})

    plan, done = run(flow)
    assert {c["id"].split("/")[0] for c in plan["changes"]} == {BID} and done["applied"] is True
    assert json.loads(gw.roles_file.read_text())["bindings"]["stand-other"] == before
    assert ee_steps.load_steps()["stand-other"]["merger"]["kind"] == "builtin"


def test_without_a_triager_account_or_with_the_name_taken_the_merger_is_still_switched(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    roles = ee_creds.load_roles()
    roles["bindings"][BID]["roles"].pop("triager", None)
    for forge in roles["forges"].values():
        (forge.get("roles") or {}).pop("triager", None)
    ee_creds.save_roles(roles)

    async def flow(call):
        plan = await call("POST", ROUTE)
        return plan, await call("POST", ROUTE, {"apply": True, "expected": plan["digest"]})

    plan, done = run(flow)
    assert plan["summary"]["triager"] is None and "no_triager_account" in plan["summary"]["notes"]
    assert done["applied"] is True and ee_steps.load_steps()[BID]["merger"]["kind"] == "command"
    assert "Triage" not in _crews()


def test_a_crew_already_named_triage_is_never_reused(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    monkeypatch.setattr(ee_config, "_crews_of", lambda _key: [*list(_crews().values()), {"id": "c_x", "name": "Triage"}])

    async def flow(call):
        return await call("POST", ROUTE)

    plan = run(flow)
    assert plan["summary"]["triager"] is None and "triage_name_taken" in plan["summary"]["notes"]
    assert not [c for c in plan["changes"] if c["kind"] == "crew"]


def test_a_change_after_the_plan_was_shown_is_refused_even_if_only_the_wording_changes(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)

    async def first(call):
        return await call("POST", ROUTE)

    plan = run(first)
    # another merger command replaces the built-in one: the config written would be the same, the page's words not
    ee_steps.put_step(BID, "merger", {"kind": "command", "run": ["python3", "other.py"]})

    async def late(call):
        return await call("POST", ROUTE, {"apply": True, "expected": plan["digest"]}, status=409)

    assert run(late)["error"] == "plan_changed"
    assert ee_steps.load_steps()[BID]["merger"]["run"] == ["python3", "other.py"]


def test_a_check_that_finds_a_problem_after_the_write_is_not_called_done(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)

    def problem(_b, run, _state):
        run.rec("error", "verify", BID, error="role_too_privileged", detail="the triager can merge")

    monkeypatch.setattr(ee_config, "_verify", problem)

    async def flow(call):
        plan = await call("POST", ROUTE)
        return await call("POST", ROUTE, {"apply": True, "expected": plan["digest"]})

    done = run(flow)
    assert done["applied"] is False and done["counts"]["error"] == 1


@pytest.mark.parametrize("caller", ["crew", "app", "someone-else"])
def test_only_the_owner_reaches_it(gw, cfg, monkeypatch, tmp_path, caller):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)

    async def flow(call):
        return await call("POST", ROUTE, {"apply": True}, status=403)

    run(flow, caller=caller)
    assert ee_steps.load_steps()[BID]["merger"]["kind"] == "builtin"


# ---- #72: the layout of the installed copy

KC_FILES = ("factory.yml", ".kcfactory/fcore.py", ".kcfactory/factory-merger.py", ".kcfactory/triage-prompt.md")
KC_YML = FACTORY_YML + "gate_paths: [factory.yml, '.kcfactory/**']\n"


def test_a_moved_repository_plans_the_kcfactory_merger_and_prompt(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path, files=KC_FILES, yml=KC_YML)
    found, _line = _factory_line()
    assert found["state"] == "installed"

    async def flow(call):
        return await call("POST", ROUTE)

    plan = run(flow)
    run_ = plan["summary"]["merger"]["run"]
    assert run_[2] == ".kcfactory/factory-merger.py" and run_[3:] == GUIDE_RUN[3:]
    assert plan["summary"]["triager"]["prompt_file"] == ".kcfactory/triage-prompt.md"


def test_an_ungated_kcfactory_is_not_the_factory(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path, files=KC_FILES)
    found, _line = _factory_line()
    assert found["state"] == "unreadable"

    async def flow(call):
        return await call("POST", ROUTE, status=409)

    assert run(flow)["error"] == "factory_not_installed"


def test_a_step_still_on_the_old_path_is_the_factorys_merger_and_is_planned_again(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """Item 3 of the move: the step runs factory/factory-merger.py, the repository is moved."""
    _dashboard_binding(cfg, monkeypatch, tmp_path, files=(*KC_FILES, "factory/factory-merger.py"), yml=KC_YML)
    steps = ee_steps.load_steps()
    steps[BID]["merger"] = {"kind": "command", "every_secs": 60, "run": GUIDE_RUN,
                            "secrets": {"FACTORY_MERGER_TOKEN": "role:merger"}}
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: steps)
    assert ee_repo_state.factory_state(steps, BID)["merger_step"] == "factory"
    _config, summary = ee_use_factory.desired(BID)
    assert summary["merger"]["run"][2] == ".kcfactory/factory-merger.py"
    steps[BID]["merger"]["run"] = [*GUIDE_RUN[:2], ".kcfactory/factory-merger.py", *GUIDE_RUN[3:]]
    with pytest.raises(ee_setup_routes.SetupError) as exc:
        ee_use_factory.desired(BID)
    assert exc.value.code == "factory_merger_in_use"


def test_535_in_own_mode_the_triage_crew_names_the_scope_label_in_each_block(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """#535: with `scope.mode: own` the triager works only issues labelled `scope.label`, so the
    Triage crew's scope names it in each OR block, and the gateway's check finds nothing in it."""
    from kirocrew_ee.issue_radar.backend import crew_routes

    _dashboard_binding(cfg, monkeypatch, tmp_path, yml=FACTORY_YML + "scope: {mode: own, label: factory}\n")

    async def flow(call):
        return await call("POST", ROUTE)

    scope = run(flow)["summary"]["triager"]["scope"]
    assert scope == ["factory", *(f"!tier::{n}" for n in (1, 2, 3)), "||", "factory", "factory::for_triage"]
    assert crew_routes.scope_outside_factory(scope, "factory") is None
    assert crew_routes.scope_allows(scope, {"factory"}) and not crew_routes.scope_allows(scope, {"bug"})
    assert crew_routes.scope_allows(scope, {"factory", "tier::2", "factory::for_triage"})


#: #576: the factory's own repository: T5 gates merger/**, and the merger runs from its source.
SOURCE_YML = FACTORY_YML + "  T5: {label: 'tier::5', paths: [factory.yml, 'factory/**', 'merger/**']}\n"
SOURCE_FILES = ("factory.yml", "factory/fcore.py", "merger/factory-merger.py", "factory/triage-prompt.md")


def test_the_merger_s_source_step_of_the_factory_s_own_repository_is_in_use(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """#576: a step that runs merger/factory-merger.py in the factory's own repository is the factory's
    merger already: Use factory refuses, and never plans it over with factory/factory-merger.py."""
    _dashboard_binding(cfg, monkeypatch, tmp_path, files=SOURCE_FILES, yml=SOURCE_YML)
    steps = ee_steps.load_steps()
    steps[BID]["merger"] = {"kind": "command", "every_secs": 60,
                            "run": [*GUIDE_RUN[:2], "merger/factory-merger.py", *GUIDE_RUN[3:]],
                            "secrets": {"FACTORY_MERGER_TOKEN": "role:merger"}}
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: steps)
    found = ee_repo_state.factory_state(steps, BID)
    assert (found["state"], found["merger_step"]) == ("installed", "factory")
    with pytest.raises(ee_setup_routes.SetupError) as exc:
        ee_use_factory.desired(BID)
    assert exc.value.code == "factory_merger_in_use"


# ------------------------------------------------- #708: the two switches alone decide


def _now_holds(tmp_path, *files):
    """The next reading of the default branch: a fresh checkout with *files*."""
    wt = tmp_path / f"checkout-{len(list(tmp_path.glob('checkout-*')))}"
    for name in files:
        (wt / name).parent.mkdir(parents=True, exist_ok=True)
        (wt / name).write_text(FACTORY_YML if name == "factory.yml" else "x\n")
    wt.mkdir(exist_ok=True)
    ee_steps._keep_repo_facts(BID, "main", wt)


def _reads(monkeypatch):
    """The read of the default branch a switch makes, faked: the facts _dashboard_binding kept stand."""
    calls = []
    monkeypatch.setattr(ee_steps, "read_default_branch_facts",
                        lambda bid, role, **kw: calls.append((bid, role)) or True)
    return calls


def test_merges_here_where_the_factory_is_waits_for_a_yes_to_its_plan(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    calls = _reads(monkeypatch)
    before = (ee_steps.load_steps(), _roles_file(gw))
    # Turned on: the default branch is read as the merger, and nothing is switched before the yes.
    assert ee_repo_state.merges_here(BID, {"enabled": True}) == {"id": BID, "enabled": False,
                                                                 "needs_yes": "factory_merger"}
    assert calls == [(BID, "merger")]
    assert (ee_steps.load_steps(), _roles_file(gw)) == before

    async def flow(call):
        plan = await call("POST", ROUTE)
        done = await call("POST", ROUTE, {"apply": True, "expected": plan["digest"]})
        return plan, done

    plan, done = run(flow)
    # The plan the page shows: who decides from factory.yml, and the factory's merger as the step.
    assert plan["summary"]["merger"] == {"was": "builtin", "run": GUIDE_RUN} and "decides" in plan["summary"]
    assert done["applied"] is True and ee_steps.load_steps()[BID]["merger"]["run"] == GUIDE_RUN
    # After the yes its merger is in place: the switch is the plain one again, and reads nothing.
    calls.clear()
    assert ee_repo_state._factory_needs_yes(BID) is False and calls == []
    # Off is never held: it keeps the step and stops running it.
    assert ee_repo_state.merges_here(BID, {"enabled": False}) == {"id": BID, "enabled": False}
    assert ee_steps.load_steps()[BID]["merger"]["run"] == GUIDE_RUN and ee_gateway.merger_switched_off(BID)


def test_merges_here_already_on_stays_on_and_says_so(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    """Review round 3: turning on what is on is answered as before, also once the factory arrived
    (the factory line offers the switch); no read and no question."""
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    calls = _reads(monkeypatch)
    monkeypatch.setattr(ee_repo_state, "merging_on", lambda roles, steps, bid: True)
    assert ee_repo_state.merges_here(BID, {"enabled": True}) == {"id": BID, "enabled": True}
    assert calls == []


def test_merges_here_without_the_factory_turns_the_built_in_merger_on_as_before(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path, files=("README.md",))
    calls = _reads(monkeypatch)
    assert ee_repo_state._factory_needs_yes(BID) is False and calls == [(BID, "merger")]
    # A read that fails keeps the last reading: here no factory, so no yes is asked either.
    monkeypatch.setattr(ee_steps, "read_default_branch_facts",
                        lambda bid, role, **kw: (_ for _ in ()).throw(ee_steps.StepError(502, "forge_error", "down")))
    assert ee_repo_state._factory_needs_yes(BID) is False


def test_the_built_in_merger_step_merges_nothing_where_the_factory_is(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    ctx = SimpleNamespace(binding=BID, worktree=tmp_path / "checkout", spec={"rules_file": ".issue-radar-ee/merge.yml"},
                          forge_kind="gitlab", host=HOST, project="ee-probe/calc", default_branch="main")
    out = ee_merger.run_builtin(ctx)
    assert (out["outcome"], out["error"], out["summary"]) == ("refused", "factory_waits", ee_merger.FACTORY_WAITS)
    # without the factory the rule file decides, as before (here: there is none)
    _now_holds(tmp_path, "README.md")
    assert ee_merger.run_builtin(ctx)["error"] == "rules_missing"


def test_the_old_sweep_reads_the_default_branch_and_holds_where_the_factory_is(
        gw, cfg, monkeypatch, tmp_path, real_factory_waits):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(ee_steps, "read_default_branch_facts",
                        lambda bid, role, **kw: calls.append((bid, role, kw)) or True)
    assert ee_merger.factory_waits(BID) == ee_merger.FACTORY_WAITS
    # as the merger, never waiting for a busy step directory, at most every FACTS_READ_SECS
    assert calls == [(BID, "merger", {"busy_wait": 0, "max_age": ee_steps.FACTS_READ_SECS})]
    _now_holds(tmp_path, "README.md")
    assert ee_merger.factory_waits(BID) is None
    # nothing kept and nothing read: whether the factory is there is not known, and nothing merges
    real_files = ee_needs_you.factory_files
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _bid: None)
    monkeypatch.setattr(ee_steps, "read_default_branch_facts",
                        lambda bid, role, **kw: (_ for _ in ()).throw(ee_steps.StepError(409, "head_mismatch", "x")))
    said = ee_merger.factory_waits(BID)
    assert said.startswith("nothing merged: the default branch could not be read (head_mismatch)")
    # a reading kept from before ("no factory") does not stand for today when the read fails: the
    # factory may have arrived since, so nothing merges by the built-in rule (review round 3)
    monkeypatch.setattr(ee_needs_you, "factory_files", real_files)
    monkeypatch.setattr(ee_steps, "read_default_branch_facts",
                        lambda bid, role, **kw: (_ for _ in ()).throw(ee_steps.StepError(502, "forge_error", "down")))
    assert ee_needs_you.factory_files(BID) == {"config": "absent", "merger": "absent"}
    assert ee_merger.factory_waits(BID).startswith("nothing merged: the default branch could not be read (forge_error)")


def test_the_old_sweep_merges_nothing_while_the_factory_waits(monkeypatch):
    from kirocrew_ee.issue_radar.backend import identity, store

    monkeypatch.setattr(ee_merger, "binding_humans", lambda b: ("ee-operator",))
    monkeypatch.setattr(store, "list_connected_repos",
                        lambda: [{"provider": "gitlab", "host": HOST, "owner": "ee-probe", "repo": "calc"}])
    monkeypatch.setattr(identity, "binding_for", lambda host, project: "b1")
    monkeypatch.setattr(identity, "credential_for", lambda host, role, binding: {"merger": "mrg"}.get(role, "auto"))
    swept = []
    monkeypatch.setattr(ee_merger, "_sweep_repo", lambda entry: swept.append(entry) or [])
    monkeypatch.setattr(ee_merger, "factory_waits", lambda _bid: ee_merger.FACTORY_WAITS)
    assert ee_merger.sweep_once() == [] and swept == []
    monkeypatch.setattr(ee_merger, "factory_waits", lambda _bid: None)
    ee_merger.sweep_once()
    assert len(swept) == 1


def test_read_default_branch_facts_keeps_what_the_checkout_holds_and_waits_its_age(monkeypatch, tmp_path):
    wt = tmp_path / "wt"
    (wt / "factory").mkdir(parents=True)
    (wt / "factory.yml").write_text(FACTORY_YML)
    (wt / "factory" / "factory-merger.py").write_text("x\n")
    monkeypatch.setattr(ee_steps, "_binding", lambda bid: {"forge_kind": "gitlab", "host": HOST, "project": "a/b"})
    monkeypatch.setattr(ee_steps, "_role_token", lambda host, role, bid, valid: SimpleNamespace(value="tok"))
    seen = []

    def checkout(ctx, token, values):
        seen.append((ctx["step"], token))
        ctx.update(default_branch="main", sha="0" * 40)
        return wt

    monkeypatch.setattr(ee_steps, "_prepare_retrying", checkout)
    monkeypatch.setattr(ee_steps, "_facts_read_at", {})
    assert ee_steps.read_default_branch_facts("b9", "merger", max_age=300) is True
    assert seen == [("merger", "tok")] and ee_needs_you.factory_files("b9") == {"config": "ok", "merger": "ok"}
    # read again only once max_age has gone by
    assert ee_steps.read_default_branch_facts("b9", "merger", max_age=300) is False and len(seen) == 1
    assert ee_steps.read_default_branch_facts("b9", "merger") is True and len(seen) == 2
    # one user of the step directory at a time
    assert ee_steps.claim("b9", "merger")
    with pytest.raises(ee_steps.StepError) as exc:
        ee_steps.read_default_branch_facts("b9", "merger", busy_wait=0)
    assert exc.value.code == "busy"


def test_triages_here_makes_the_triage_crew_where_the_factory_is(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_role_rows

    _dashboard_binding(cfg, monkeypatch, tmp_path)
    calls = _reads(monkeypatch)
    assert "Triage" not in _crews()
    out = ee_role_rows.triages_here(BID, {"enabled": True})
    assert out == {"id": BID, "enabled": True, "triage_crew": {"made": "Triage", "note": None}}
    assert calls == [(BID, "triager")]
    crew = _crews()["Triage"]
    assert ee_triage.load()[crew["id"]] == {"binding": BID, "prompt_file": "factory/triage-prompt.md"}
    assert crew["labels"] == [f"!tier::{n} || factory::for_triage" for n in (1, 2, 3)]
    # the merger step and the switches are as they were
    assert ee_steps.load_steps()[BID]["merger"]["kind"] == "builtin"
    # turned on again: there is a triager crew already, nothing is made
    assert ee_role_rows.triages_here(BID, {"enabled": True})["triage_crew"] == {"made": None, "note": "triager_exists"}
    # off keeps the crew; it stops working here
    assert ee_role_rows.triages_here(BID, {"enabled": False}) == {"id": BID, "enabled": False}
    assert "Triage" in _crews() and ee_gateway.triager_switched_off(BID)


def test_triages_here_without_the_factory_or_its_prompt_makes_no_crew(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_role_rows

    _dashboard_binding(cfg, monkeypatch, tmp_path, files=("README.md",))
    _reads(monkeypatch)
    assert ee_role_rows.triages_here(BID, {"enabled": True})["triage_crew"] == {"made": None,
                                                                                "note": "factory_not_installed"}
    _now_holds(tmp_path, "factory.yml", "factory/factory-merger.py")
    assert ee_role_rows.triages_here(BID, {"enabled": True})["triage_crew"] == {"made": None, "note": "no_triage_prompt"}
    assert "Triage" not in _crews()


def test_the_setup_check_names_a_switch_that_is_on_and_lacks_its_step_or_crew(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    _dashboard_binding(cfg, monkeypatch, tmp_path)
    found = ee_repo_state.factory_state(ee_repo_state._steps(), BID)
    gaps = ee_repo_state.role_gaps(found, BID, "ee-probe/calc")
    assert [g["code"] for g in gaps] == ["merger_step_missing", "triage_crew_missing"]
    assert gaps[0]["detail"] == ("ee-probe/calc: Merges here is on and the factory is in the repository, but the "
                                 "factory's merger is not its merger step, so nothing is merged")
    assert gaps[1]["detail"] == ("ee-probe/calc: Triages here is on and the factory's triage prompt is in the "
                                 "repository, but no crew of it triages, so new issues get no tier")
    # with the factory's merger as the step and the Triage crew made (its plan makes both), nothing is said

    async def flow(call):
        plan = await call("POST", ROUTE)
        return await call("POST", ROUTE, {"apply": True, "expected": plan["digest"]})

    assert run(flow)["applied"] is True
    found = ee_repo_state.factory_state(ee_repo_state._steps(), BID)
    assert ee_repo_state.role_gaps(found, BID, "ee-probe/calc") == []
    # switches off on this gateway: nothing it should do here, nothing said
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: False)
    ee_steps.delete_step(BID, "merger")
    found = ee_repo_state.factory_state(ee_repo_state._steps(), BID)
    assert ee_repo_state.role_gaps(found, BID, "ee-probe/calc") == []


def test_a_read_whose_facts_were_not_kept_is_not_fresh(monkeypatch, tmp_path):
    """Review round 4: the checkout was read but its facts could not be written: the read raises,
    is not marked fresh, and the old sweep holds (it sees a failed read)."""
    monkeypatch.setattr(ee_steps, "_binding", lambda bid: {"forge_kind": "gitlab", "host": HOST, "project": "a/b"})
    monkeypatch.setattr(ee_steps, "_role_token", lambda host, role, bid, valid: SimpleNamespace(value="tok"))
    monkeypatch.setattr(ee_steps, "_prepare_retrying",
                        lambda ctx, token, values: ctx.update(default_branch="main", sha="0" * 40) or tmp_path)
    monkeypatch.setattr(ee_steps, "_facts_read_at", {})
    monkeypatch.setattr(ee_needs_you, "remember_repo_facts", lambda bid, branch, wt: False)
    with pytest.raises(ee_steps.StepError) as exc:
        ee_steps.read_default_branch_facts("b8", "merger", max_age=300)
    assert exc.value.code == "facts_unwritten" and "b8" not in ee_steps._facts_read_at
    # the real write: a facts file that cannot be written answers False
    monkeypatch.undo()
    monkeypatch.setattr(ee_needs_you, "_keep_facts", lambda bid, facts: (_ for _ in ()).throw(OSError("disk full")))
    assert ee_needs_you.remember_repo_facts("b8", "main", tmp_path) is False


def test_triages_here_says_when_the_default_branch_could_not_be_read(gw, cfg, monkeypatch, tmp_path):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_role_rows

    _dashboard_binding(cfg, monkeypatch, tmp_path, files=("README.md",))
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _bid: None)  # nothing kept
    monkeypatch.setattr(ee_steps, "read_default_branch_facts",
                        lambda bid, role, **kw: (_ for _ in ()).throw(ee_steps.StepError(502, "forge_error", "down")))
    out = ee_role_rows.triages_here(BID, {"enabled": True})
    assert out["enabled"] is True and out["triage_crew"] == {"made": None, "note": "default_branch_unread"}

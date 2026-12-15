"""EE #43 (design v0.1 T6): config, plan, apply, export and the secrets bundle.

The setup routes' fake forge and owner middleware are reused from
``test_ee_setup_routes`` (fixture ``gw``). Every answer passes through ``call``,
which fails the test when a secret value appears in it; the log is checked too.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import (
    core_compat,
    crew_routes,
    crew_store,
    ee_config,
    ee_creds,
    ee_gateway,
    ee_setup_routes,
    ee_steps,
    ee_triage,
    gitlab_client,
    identity,
    provider,
    store,
)

from .test_ee_setup_routes import BASE, HOST, OWNER, SECRETS, _auth, gw  # noqa: F401 - gw is a fixture

#: #166: what GET /gateway adds while the factory runs here.
GW_STOP_KEYS = {"stopped": False, "stopped_by": None, "stopped_at": None,
                "draining": False, "draining_by": None, "draining_at": None}  # #393
GW_RUN = {**GW_STOP_KEYS, "finishing": 0, "hard_stop": core_compat.has_stop_slot_turn(), "held": None}

TOKENS = {"operator": "glpat-op-0001", "automation": "glpat-auto-0002", "crew_alpha": "glpat-crew-0003",
          "triager": "glpat-trg-0004", "merger": "glpat-mrg-0005"}

CONFIG = f"""\
version: 1
credentials:
  stand-operator:   {{kind: file, path: secrets.yaml, key: operator}}
  stand-automation: {{kind: file, path: secrets.yaml, key: automation}}
  stand-crew-alpha: {{kind: file, path: secrets.yaml, key: crew_alpha}}
  stand-triager:    {{kind: file, path: secrets.yaml, key: triager}}
  stand-merger:     {{kind: file, path: secrets.yaml, key: merger}}
forges:
  stand:
    kind: gitlab
    host: {HOST}
    roles: {{operator: stand-operator, automation: stand-automation}}
workspace_root: WSROOT
bindings:
  - id: stand-calc
    forge: stand
    project: ee-probe/calc
    tracker: {{kind: forge}}
    roles: {{triager: stand-triager, merger: stand-merger}}
    settings:
      crew_writable_labels: ["tier::1"]
      crew_idle_secs: 86400
    crews:
      - name: Triage
        role: triager
        prompt_file: factory/triage-prompt.md
        scope: "!tier::*"
      - name: Alpha
        credential: stand-crew-alpha
        author: {{name: EE Crew Alpha, email: ee-crew-alpha@example.invalid}}
        scope: "tier::1"
        model: auto
        extra_prompt: ""
        paused: false
    steps:
      merger:
        kind: command
        run: [python3, factory/factory-merger.py, --once, --token-env, FACTORY_MERGER_TOKEN]
        every_secs: 60
        secrets: {{FACTORY_MERGER_TOKEN: "role:merger"}}
"""

def _key() -> provider.RepoKey:
    return provider.parse_repo_url(f"https://{HOST}/ee-probe/calc")


def _alpha() -> dict:
    """The one crew of the file that is not the triage crew (T17 creates both)."""
    (crew,) = [c for c in crew_store.list_crews("ee-probe", "calc", ee_config._scope(_key()))
               if c["id"] not in ee_triage.load()]
    return crew


def _app() -> web.Application:
    app = web.Application(middlewares=[_auth])
    app["state"] = SimpleNamespace(owner_id=OWNER)
    ee_setup_routes.register_routes(app)
    ee_config.register_routes(app)
    return app


def run(fn):
    async def main():
        async with TestClient(TestServer(_app())) as client:
            async def call(method, path, body=None, *, status=200, accept="application/json"):
                headers = {"X-Test-Caller": "owner", "Accept": accept}
                kw = {}
                if method in ("POST", "PUT"):
                    headers["Content-Type"] = "application/json"
                    kw["data"] = json.dumps(body if body is not None else {})
                resp = await client.request(method, BASE + path, headers=headers, **kw)
                text = await resp.text()
                assert not [s for s in SECRETS if s in text], (method, path, "answer contains a secret")
                assert resp.status == status, (method, path, resp.status, text)
                if accept != "application/json" or resp.content_type != "application/json":
                    return text
                return json.loads(text)

            return await fn(call)

    return asyncio.run(main())


def _write(path: Path, text: str, mode: int = 0o600) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.chmod(path, mode)
    return path


@pytest.fixture
def cfg(gw, tmp_path, monkeypatch):
    # Installing the shims puts their directory first on PATH and pins the app's
    # glab/gh (ee_shim.startup); restore both after the test.
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    for var in ("KIROCREW_ISSUE_RADAR_GLAB", "KIROCREW_ISSUE_RADAR_GH"):
        monkeypatch.delenv(var, raising=False)
    d = tmp_path / "ee-config"
    _write(d / "secrets.yaml", yaml.safe_dump(TOKENS))
    ws = tmp_path / "ee-ws"
    path = _write(d / "issue-radar-ee.yaml", CONFIG.replace("WSROOT", str(ws)), 0o644)
    return SimpleNamespace(dir=d, path=path, ws=ws)


def _ops(result, *ops):
    return [c for c in result["changes"] if c["op"] in ops]


def _changes(result):
    return _ops(result, "create", "update", "error")


def test_apply_on_an_empty_gateway_then_a_second_apply_is_all_noop(gw, cfg, caplog):
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        assert not ee_creds.roles_path().exists(), "plan wrote the role store"
        first = await call("POST", "/config/apply", {"path": str(cfg.path)})
        second = await call("POST", "/config/apply", {"path": str(cfg.path)})
        again = await call("POST", "/config/plan", {"path": str(cfg.path)})
        text = await call("POST", "/config/plan", {"path": str(cfg.path)}, accept="text/plain")
        return plan, first, second, again, text

    plan, first, second, again, text = run(flow)
    created = {(c["kind"], c["id"]) for c in _ops(first, "create")}
    assert {("credential", "stand-merger"), ("forge", "stand"), ("binding", "stand-calc"),
            ("crew", "stand-calc/Alpha"), ("secret_dir", os.path.realpath(cfg.dir))} <= created
    assert {(c["kind"], c["id"]) for c in _ops(plan, "create")} == created
    assert first["applied"] is True and not _ops(first, "error"), first
    # E0 (#43): every setting of the file is written; none is left `unsupported`.
    assert not [c for c in _ops(first, "unsupported") if c["kind"] == "settings"]
    (settings,) = [c for c in first["changes"] if c["kind"] == "settings"]
    # The file's crew_idle_secs 86400 is the store's default since #611, so it is no change.
    assert settings["op"] == "update" and "crew_idle_secs" not in settings["fields"], settings
    assert crew_store.read_settings("ee-probe", "calc", ee_config._scope(_key()))["crew_idle_secs"] == 86400
    assert ("crew", "stand-calc/Triage") in created  # T17
    assert ("step", "stand-calc/merger") in created  # T7: written through ee_steps
    assert ee_steps.load_steps()["stand-calc"]["merger"]["run"][1] == "factory/factory-merger.py"
    for result in (second, again):
        assert not _changes(result), _changes(result)
    assert text.splitlines()[-1].startswith("counts create=0 update=0 noop=")

    roles = json.loads(ee_creds.roles_path().read_text())
    assert roles["secret_dirs"] == [os.path.realpath(cfg.dir)]
    assert roles["credentials"]["stand-merger"] == {
        "kind": "file", "path": str(cfg.dir / "secrets.yaml"), "key": "merger"}
    crew = _alpha()
    assert crew["name"] == "Alpha" and crew["labels"] == ["tier::1"] and crew["enabled"] is True
    assert crew["workspace"] == str(cfg.ws / crew["id"])
    (tid,) = ee_triage.load()
    assert ee_triage.load()[tid] == {"binding": "stand-calc", "prompt_file": "factory/triage-prompt.md"}
    # The triage crew acts as the binding's triager; its record holds only the do-nothing text.
    assert roles["bindings"]["stand-calc"]["crews"] == {crew["id"]: "stand-crew-alpha", tid: "stand-triager"}
    tri = crew_store.read_crew("ee-probe", "calc", tid, ee_config._scope(_key()))
    assert tri["labels"] == ["!tier::*"] and tri["extra_prompt"] == ee_triage.RECORD_PROMPT
    assert tri["enabled"] is True
    with identity.acting_as(identity.crew_role(tid)):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == TOKENS["triager"]
    assert crew_store.read_settings("ee-probe", "calc", ee_config._scope(_key()))["crew_writable_labels"] == ["tier::1"]
    with identity.acting_as(identity.crew_role(crew["id"])):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == TOKENS["crew_alpha"]
    assert not [s for s in SECRETS if s in caplog.text]


def test_apply_forgets_the_recorded_login_of_each_credential_it_writes(gw, cfg, monkeypatch):
    """T15b security review, Low 2: a created or changed reference forgets the login
    recorded for it; a second apply (all noop) forgets nothing."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    forgot: list[str] = []
    monkeypatch.setattr(ee_merger, "forget_ref_login", forgot.append)

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(cfg.path)})
        n = len(forgot)
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return first, n

    first, n = run(flow)
    written = {c["id"] for c in _ops(first, "create", "update") if c["kind"] == "credential"}
    assert written and set(forgot[:n]) == written and len(forgot) == n


def test_plan_of_an_export_is_all_noop(gw, cfg, tmp_path):
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        out = _write(tmp_path / "elsewhere" / "current.yaml", exported, 0o644)
        return exported, await call("POST", "/config/plan", {"path": str(out)})

    exported, plan = run(flow)
    assert not [s for s in SECRETS if s in exported]
    doc = yaml.safe_load(exported)
    crews = {c["name"]: c for c in doc["bindings"][0]["crews"]}
    assert crews["Alpha"]["credential"] == "stand-crew-alpha"
    assert crews["Triage"] == {"name": "Triage", "role": "triager", "prompt_file": "factory/triage-prompt.md",
                               "scope": ["!tier::*"], "model": "", "paused": False}
    assert not _changes(plan), _changes(plan)


def test_a_gateway_key_is_refused_and_export_and_bundles_have_none(gw, cfg, tmp_path):
    """#568: there is no gateway-wide triager or merger switch, so a config file with a
    `gateway:` key is refused; export and bundles never write one, and the bundle says where
    the switches are."""
    off = _write(cfg.dir / "off.yaml", cfg.path.read_text() + "gateway: {triager: off, merger: off}\n", 0o644)

    async def flow(call):
        plan = await call("POST", "/config/plan", {"path": str(off)}, status=400)
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        bundle = tmp_path / "out" / "b.yaml"
        bundle.parent.mkdir()
        await call("POST", "/config/export-bundle", {"path": str(bundle)})
        return plan, exported, bundle.read_text()

    plan, exported, bundle = run(flow)
    assert plan["error"] == "config_invalid" and "gateway" in [p["path"] for p in plan["problems"]]
    assert "switched per repository" in plan["message"]
    assert "gateway" not in yaml.safe_load(exported)
    assert "\ngateway:" not in bundle and "ee-config gateway triager" not in bundle
    assert "Merging and triage block" in bundle


@pytest.mark.parametrize("value", [{"lease": "off"}, {"merger": "maybe"}, {"triager": False}, [], {}])
def test_any_gateway_key_is_a_config_error(gw, cfg, value):
    doc = yaml.safe_load(cfg.path.read_text())
    doc["gateway"] = value

    async def flow(call):
        return await call("POST", "/config/plan", {"config": {**doc, "credentials": {}}}, status=400)

    out = run(flow)
    assert "gateway" in [p["path"] for p in out["problems"]]


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_triager_off_takes_true_or_false_only(gw, cfg, value):
    doc = yaml.safe_load(cfg.path.read_text())
    doc["bindings"][0]["triager_off"] = value

    async def flow(call):
        return await call("POST", "/config/plan", {"config": {**doc, "credentials": {}}}, status=400)

    out = run(flow)
    assert any(p["path"].endswith(".triager_off") for p in out["problems"])


def test_binding_humans_are_applied_exported_and_kept(gw, cfg, tmp_path):
    """T22: the people whose approval the built-in merger counts travel with the
    binding (export, bundle); a file without the key leaves them alone."""
    doc = yaml.safe_load(cfg.path.read_text())
    doc["bindings"][0]["humans"] = ["ee-operator"]
    named = _write(cfg.dir / "named.yaml", yaml.safe_dump(doc), 0o644)

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(named)})
        again = await call("POST", "/config/plan", {"path": str(named)})
        plain = await call("POST", "/config/plan", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        return first, again, plain, exported

    first, again, plain, exported = run(flow)
    assert not _ops(first, "error") and not _changes(again) and not _changes(plain)
    assert json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]["humans"] == ["ee-operator"]
    assert yaml.safe_load(exported)["bindings"][0]["humans"] == ["ee-operator"]


def test_what_the_approvers_and_merger_routes_wrote_is_exported_and_applied_again(gw, cfg, tmp_path):
    """Repository connect B5: the people named and the merging switch set through
    the routes travel in the export; applying it reproduces them, and a file
    without the keys leaves both alone."""
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": ["ee-operator", "lead"]})
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": False})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        path = _write(cfg.dir / "exported.yaml", exported, 0o644)
        same = await call("POST", "/config/plan", {"path": str(path)})
        plain = await call("POST", "/config/plan", {"path": str(cfg.path)})
        # undo both by hand, as on a gateway that never had them, then apply the export
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": []})
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": False})
        roles = json.loads(ee_creds.roles_path().read_text())
        del roles["bindings"]["stand-calc"]["merger_off"]
        ee_creds.save_roles(roles)
        plan = await call("POST", "/config/plan", {"path": str(path)})
        applied = await call("POST", "/config/apply", {"path": str(path)})
        return exported, same, plain, plan, applied, await call("POST", "/config/plan", {"path": str(path)})

    exported, same, plain, plan, applied, again = run(flow)
    binding = yaml.safe_load(exported)["bindings"][0]
    assert binding["humans"] == ["ee-operator", "lead"] and binding["merger_off"] is True
    assert not _changes(same) and not _changes(plain)
    (change,) = [c for c in _changes(plan) if c["kind"] == "binding"]
    assert set(change["fields"]) == {"humans", "merger_off"}
    assert not _ops(applied, "error") and not _changes(again)
    stored = json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]
    assert stored["humans"] == ["ee-operator", "lead"] and stored["merger_off"] is True
    from kirocrew_ee.issue_radar.backend import ee_steps

    assert ee_steps.may_run("stand-calc", "merger") is False  # the file's command step does not run


def test_apply_refuses_a_config_that_names_an_app_account_as_a_human(gw, cfg, tmp_path):
    """The product rule holds for a config file too: automation, the triager, the
    merger and the crews are never people. Apply fails on that binding with the
    approvers route's sentence and writes no such list."""
    doc = yaml.safe_load(cfg.path.read_text())
    doc["bindings"][0]["humans"] = ["ee-operator", "ee-automation"]
    fresh = _write(cfg.dir / "fresh.yaml", yaml.safe_dump(doc), 0o644)
    doc["bindings"][0]["humans"] = ["ee-crew-alpha"]
    later = _write(cfg.dir / "later.yaml", yaml.safe_dump(doc), 0o644)

    async def flow(call):
        refused = await call("POST", "/config/apply", {"path": str(fresh)})  # on an empty gateway
        stored = json.loads(ee_creds.roles_path().read_text())["bindings"]
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        planned = await call("POST", "/config/plan", {"path": str(later)})  # plan says what apply will say
        return refused, stored, planned, await call("POST", "/config/apply", {"path": str(later)})  # the crew exists by now

    refused, stored, planned, again = run(flow)
    for result, name in ((refused, "ee-automation"), (planned, "ee-crew-alpha"), (again, "ee-crew-alpha")):
        (error,) = _ops(result, "error")
        assert (error["kind"], error["error"]) == ("binding", "approver_is_app_account")
        assert error["detail"] == f"{name}: an account this app acts through cannot approve; name people"
    assert stored == {}  # the refused binding was not written
    assert not json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"].get("humans")


@pytest.mark.parametrize("value", ["yes", 0, None])
def test_merger_off_in_a_file_is_true_false_or_left_out(gw, cfg, value):
    """A file can switch merging off, or on (#568: false) through the route and its checks."""
    doc = yaml.safe_load(cfg.path.read_text())
    doc["bindings"][0]["merger_off"] = value

    async def flow(call):
        return await call("POST", "/config/plan", {"config": {**doc, "credentials": {}}}, status=400)

    assert "bindings[0].merger_off" in [p["path"] for p in run(flow)["problems"]]


def test_a_builtin_merger_step_round_trips(gw, cfg, tmp_path):
    """T8: the built-in merger is expressible in the config, applied, exported and
    planned again with no change."""
    builtin = CONFIG.replace("WSROOT", str(cfg.ws)).split("    steps:\n")[0] + (
        "    steps:\n      merger: {kind: builtin, rules_file: .issue-radar-ee/merge.yml, every_secs: 60}\n")
    path = _write(cfg.dir / "builtin.yaml", builtin, 0o644)

    async def flow(call):
        applied = await call("POST", "/config/apply", {"path": str(path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        out = _write(tmp_path / "elsewhere" / "current.yaml", exported, 0o644)
        return applied, exported, await call("POST", "/config/plan", {"path": str(out)})

    applied, exported, plan = run(flow)
    assert applied["applied"] is True and not _ops(applied, "error"), applied
    assert ee_steps.load_steps()["stand-calc"]["merger"]["kind"] == "builtin"
    step = yaml.safe_load(exported)["bindings"][0]["steps"]["merger"]
    assert (step["kind"], step["rules_file"]) == ("builtin", ".issue-radar-ee/merge.yml")
    assert not _changes(plan), _changes(plan)


def _builtin_config(cfg, humans_line=""):
    """The documented beta setup: a built-in merger step, people named in the
    repository's merge.yml. *humans_line*: an optional ``humans:`` line of the binding."""
    text = CONFIG.replace("WSROOT", str(cfg.ws)).split("    steps:\n")[0] + (
        "    steps:\n      merger: {kind: builtin, rules_file: .issue-radar-ee/merge.yml, every_secs: 60}\n")
    return text.replace("    tracker: {kind: forge}\n", "    tracker: {kind: forge}\n" + humans_line)


def _merge_run(monkeypatch, tmp_path, approvers, file_names):  # noqa: ARG001 - monkeypatch: kept for the callers' signature
    """One run of the built-in merger of stand-calc, as the step runner calls it: the
    rule file names *file_names*, *approvers* approved the head commit. The forge is
    test_merger's for the run only; the gateway's own fake is back afterwards."""
    import dataclasses

    from kirocrew_ee.issue_radar.backend import ee_merger, gitlab_client, identity

    from . import test_merger

    fake = test_merger.FakeGitLab(approvers, statuses=test_merger.JENKINS_OK)
    ctx = dataclasses.replace(
        test_merger._ctx(tmp_path, host=HOST, project="ee-probe/calc",
                         rules=test_merger.RULES + f"  approvers: [{', '.join(file_names)}]\n"),
        binding="stand-calc")
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(test_merger, "LOGINS", {
            TOKENS["operator"]: "ee-operator", TOKENS["automation"]: "ee-automation",
            TOKENS["crew_alpha"]: "ee-crew-alpha", TOKENS["triager"]: "ee-triager", TOKENS["merger"]: "ee-merger"})
        patched.setattr(gitlab_client, "_glab_api", fake)
        patched.setattr(ee_merger.redmine_tracker, "binding_for", lambda *a: None)
        with identity.acting_as(identity.MERGER, "stand-calc"):
            res = ee_merger.run_builtin(ctx)
    return res, fake.merged_by


def _stored_humans():
    binding = json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]
    return binding["humans"] if "humans" in binding else "no key"


def _merging_on(bid):
    """What the repository's "Merges here" switch writes (``PUT /bindings/{id}/merger``)."""
    roles = json.loads(ee_creds.roles_path().read_text())
    roles["bindings"][bid]["merger_off"] = False
    ee_creds.roles_path().write_text(json.dumps(roles))


def test_an_install_that_names_its_people_only_in_the_rule_file_keeps_merging(gw, cfg, tmp_path, monkeypatch):
    """The documented beta install: the config has no humans line, merge.yml names the
    people. ee-config apply writes NO humans key, so the rule file's list counts, after
    the first apply and after a second one; explicit `humans: []` merges nothing."""
    plain = _write(cfg.dir / "plain.yaml", _builtin_config(cfg), 0o644)
    nobody = _write(cfg.dir / "nobody.yaml", _builtin_config(cfg, "    humans: []\n"), 0o644)

    first = run(lambda call: call("POST", "/config/apply", {"path": str(plain)}))
    assert not _ops(first, "error") and _stored_humans() == "no key"
    _merging_on("stand-calc")  # #568: a new repository starts with merging off; its row turns it on
    res, merged = _merge_run(monkeypatch, tmp_path, ["lead"], ["lead"])
    assert merged == ["ee-merger"] and res["approvers"] == ["lead"]
    again = run(lambda call: call("POST", "/config/apply", {"path": str(plain)}))
    assert not _changes(again) and _stored_humans() == "no key"
    assert _merge_run(monkeypatch, tmp_path, ["lead"], ["lead"])[1] == ["ee-merger"]
    # a crew's approval never counts, whatever the rule file names
    assert _merge_run(monkeypatch, tmp_path, ["ee-crew-alpha"], ["lead", "ee-crew-alpha"])[1] == []
    # the same binding through the route: a save without humans keeps the key missing
    saved = run(lambda call: call("PUT", "/bindings/stand-calc", {
        k: v for k, v in json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"].items()
        if k in ("forge", "project", "roles", "crews", "authors")}))
    assert "humans" not in saved and _stored_humans() == "no key"
    # explicit `humans: []`: the empty list is written, and nothing merges
    emptied = run(lambda call: call("POST", "/config/apply", {"path": str(nobody)}))
    assert not _ops(emptied, "error") and _stored_humans() == []
    res, merged = _merge_run(monkeypatch, tmp_path, ["lead"], ["lead"])
    assert (res["outcome"], res["error"], merged) == ("refused", "no_approvers", [])
    # and a config without the line then leaves the empty list as it is
    left = run(lambda call: call("POST", "/config/apply", {"path": str(plain)}))
    assert not _changes(left) and _stored_humans() == []


@pytest.mark.parametrize("line, stored", [("", "no key"), ("    humans: []\n", []),
                                          ("    humans: [lead, ee-operator]\n", ["ee-operator", "lead"])])
def test_export_then_apply_keeps_no_humans_an_empty_list_and_a_named_list_apart(gw, cfg, tmp_path, line, stored):
    """A config moved to another gateway: the binding is created there from the export.
    Here the binding is deleted and made again from the export, which is that path."""
    source = _write(cfg.dir / "source.yaml", _builtin_config(cfg, line), 0o644)

    async def flow(call):
        applied = await call("POST", "/config/apply", {"path": str(source)})
        assert not _ops(applied, "error") and _stored_humans() == stored
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        moved = _write(tmp_path / "moved" / "config.yaml", exported, 0o644)
        same = await call("POST", "/config/plan", {"path": str(moved)})
        # the binding is gone, as on a gateway that never had it
        binding = json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]
        await call("PUT", "/bindings/stand-calc", {**{k: binding[k] for k in ("forge", "project", "roles")}, "crews": {}})
        await call("DELETE", "/bindings/stand-calc")
        created = await call("POST", "/config/apply", {"path": str(moved)})
        return exported, same, created, await call("POST", "/config/plan", {"path": str(moved)})

    exported, same, created, after = run(flow)
    line_in_export = yaml.safe_load(exported)["bindings"][0].get("humans", "no key")
    assert line_in_export == stored and not _changes(same)
    assert not _ops(created, "error"), created
    assert _stored_humans() == stored and not _changes(after), _changes(after)


def test_something_made_by_hand_is_unmanaged_and_left_alone(gw, cfg):
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/credentials/hand-made/secret", {"value": "glpat-twin-0007"})
        hand = crew_store.create_crew("ee-probe", "calc", {"name": "Old"}, ee_config._scope(_key()))
        result = await call("POST", "/config/apply", {"path": str(cfg.path)})
        text = await call("POST", "/config/plan", {"path": str(cfg.path)}, accept="text/plain")
        return hand, result, text

    hand, result, text = run(flow)
    unmanaged = {(c["kind"], c["id"]) for c in _ops(result, "unmanaged")}
    assert {("credential", "hand-made"), ("crew", "stand-calc/Old")} <= unmanaged
    # #395: the row says what apply does with it, and one line under the table says it once.
    old = next(c for c in _ops(result, "unmanaged") if c["id"] == "stand-calc/Old")
    assert old["detail"] == "exists, not in this file: left as it is"
    rows = [ln for ln in text.splitlines() if ln.startswith("unmanaged ")]
    assert any("stand-calc/Old" in ln and ln.endswith("exists, not in this file: left as it is") for ln in rows)
    n = result["counts"]["unmanaged"]
    assert f"{n} not in this file: apply does not change or remove them." in text.splitlines()
    assert f"unmanaged={n}" in text.splitlines()[-1]
    assert not _changes(result), _changes(result)
    assert "hand-made" in json.loads(ee_creds.roles_path().read_text())["credentials"]
    assert crew_store.read_crew("ee-probe", "calc", hand["id"], ee_config._scope(_key()))["enabled"] is True


def test_a_crew_renamed_by_hand_is_renamed_back_not_duplicated(gw, cfg):
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        crew = _alpha()
        crew_store.update_crew("ee-probe", "calc", crew["id"], {"name": "Renamed", "labels": []},
                               ee_config._scope(_key()))
        return crew, await call("POST", "/config/apply", {"path": str(cfg.path)})

    crew, result = run(flow)
    (upd,) = [c for c in result["changes"] if c["kind"] == "crew" and c["op"] == "update"]
    assert upd["fields"] == ["labels", "name"]
    after = _alpha()
    assert after["id"] == crew["id"] and after["name"] == "Alpha"


def test_bundle_round_trip_to_an_empty_gateway(gw, cfg, tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    bundle = tmp_path / "move" / "ee.bundle.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return await call("POST", "/config/export-bundle", {"path": str(bundle)})

    answer = run(export)
    assert answer["path"] == str(bundle) and "stand-merger" in answer["carried"]
    assert stat.S_IMODE(bundle.stat().st_mode) == 0o600
    text = bundle.read_text()
    assert text.startswith("# Issue Radar EE config bundle WITH SECRET VALUES")
    # T19: the person's (operator) token stays on this machine unless asked for.
    assert all(v in text for k, v in TOKENS.items() if k != "operator")
    assert TOKENS["operator"] not in text
    assert answer["human_left_out"] == ["stand-operator"] and "stand-operator" not in answer["carried"]
    assert "# People's credentials: not carried: stand-operator." in text
    assert yaml.safe_load(text)["credentials"]["stand-operator"] == {"kind": "not-carried"}

    # A second gateway: its own data home, home directory and role store.
    home2 = tmp_path / "home2"
    home2.mkdir()
    monkeypatch.setenv("HOME", str(home2))
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "gw2"))
    roles2 = tmp_path / "gw2-data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles2)
    gw.connected.clear()

    async def apply(call):
        first = await call("POST", "/config/apply", {"path": str(bundle)}, accept="text/plain")
        plan = await call("POST", "/config/plan", {"path": str(bundle)})
        return first, plan

    first, plan = run(apply)
    assert first.splitlines()[-1].endswith("error=0 applied=true unverified=0"), first
    assert "credential_not_carried" in first  # verify: a warning for the operator, not an error
    assert not _changes(plan), _changes(plan)
    own = ee_config.own_secrets_file()
    assert own.parent == home2 / ".issue-radar-ee" / "secrets"
    assert stat.S_IMODE(own.stat().st_mode) == 0o600
    roles = json.loads(roles2.read_text())
    assert roles["secret_dirs"] == []  # the bundle's own directory is not registered
    assert roles["credentials"]["stand-merger"] == {"kind": "file", "path": str(own), "key": "stand-merger"}
    with identity.acting_as(identity.MERGER, "stand-calc"):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == TOKENS["merger"]
    # The operator is refused here, never run under the owner's login.
    assert roles["credentials"]["stand-operator"] == {"kind": "not-carried"}
    assert TOKENS["operator"] not in own.read_text()
    with identity.acting_as(identity.OPERATOR), pytest.raises(ee_creds.CredentialError) as refused:
        gitlab_client._glab_env(HOST)
    assert refused.value.code == "credential_not_carried"
    # The merger's "ours" check needs no person's token: the operator is never one of its accounts.
    assert identity.OPERATOR not in {r for r, _b in identity.own_accounts(HOST)}

    async def again(call):
        plain = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        out = _write(tmp_path / "from-b" / "current.yaml", plain, 0o644)
        replan = await call("POST", "/config/plan", {"path": str(out)})
        rebundle = tmp_path / "move" / "from-b.yaml"
        answer = await call("POST", "/config/export-bundle",
                            {"path": str(rebundle), "include_human_credentials": True})
        return plain, replan, answer

    plain, replan, answer = run(again)
    assert yaml.safe_load(plain)["credentials"]["stand-operator"] == {"kind": "not-carried"}
    assert not _changes(replan), _changes(replan)
    # Still not here, so still left out, whatever the flag says.
    assert answer["human_left_out"] == ["stand-operator"] and answer["human_included"] == []
    assert "stand-calc" in roles["bindings"]  # same binding id on both gateways
    # the steps came with the bundle, into the second gateway's own steps.json (T7 review 8)
    assert str(tmp_path / "gw2") in str(ee_steps.steps_path())
    assert ee_steps.load_steps()["stand-calc"]["merger"]["secrets"] == {"FACTORY_MERGER_TOKEN": "role:merger"}
    assert not [s for s in SECRETS if s in caplog.text]


def test_a_bundle_must_be_private_and_is_never_overwritten(gw, cfg, tmp_path):
    bundle = tmp_path / "out" / "b.yaml"
    bundle.parent.mkdir()

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/config/export-bundle", {"path": str(bundle)})
        again = await call("POST", "/config/export-bundle", {"path": str(bundle)}, status=409)
        os.chmod(bundle, 0o644)
        loose = await call("POST", "/config/apply", {"path": str(bundle)}, status=400)
        sent = await call("POST", "/config/apply", {"config": yaml.safe_load(bundle.read_text())}, status=400)
        dot = await call("POST", "/config/export-bundle", {"path": str(gw.home / ".ssh" / "b.yaml")}, status=400)
        return again, loose, sent, dot

    again, loose, sent, dot = run(flow)
    assert loose["error"] == "credential_mode"
    assert sent["error"] == "config_invalid"


@pytest.mark.parametrize("edit,where", [
    (lambda c: c.replace("key: merger}", "key: merger}\n  leak: {kind: env, name: glpat-abcdef}"), "credentials.leak"),
    (lambda c: c.replace("credential: stand-crew-alpha", "credential: stand-merger"), "$"),
    (lambda c: c.replace("every_secs: 60", "every_secs: 5"), "every_secs"),
    (lambda c: c.replace('"role:merger"', '"role:operator"'), "never the operator"),
    (lambda c: c.replace("key: merger}", "key: merger}\n  ambient: {kind: env, name: GITLAB_TOKEN}"), "credentials.ambient"),
    (lambda c: c.replace("key: merger}", "key: merger}\n  ghk: {kind: keychain, service: 'gh:github.com'}"), "credentials.ghk"),
    (lambda c: c.replace("key: merger}", "key: merger}\n  gone: {kind: file, path: secrets.yaml, key: nobody}"), "credentials.gone"),
    (lambda c: c.replace("workspace_root: ", "workspace_root: ~/.hidden-ws #"), "workspace_root"),
    (lambda c: c.replace("tracker: {kind: forge}", "tracker: {kind: jira}"), "tracker"),
    (lambda c: c.replace("path: secrets.yaml, key: operator", "path: /etc/hosts"), "credentials.stand-operator"),
    # T19: a person's credential left out of a bundle is for the operator only
    (lambda c: c.replace("{kind: file, path: secrets.yaml, key: automation}", "{kind: not-carried}"), "not carried"),
    (lambda c: c.replace("{kind: file, path: secrets.yaml, key: crew_alpha}", "{kind: not-carried}"), "crew Alpha"),
    (lambda c: c.replace("roles: {operator: stand-operator, automation: stand-automation}",
                         "roles: {operator: stand-operator, automation: stand-automation}\n    fallback: stand-operator")
     .replace("{kind: file, path: secrets.yaml, key: operator}", "{kind: not-carried}"), "fallback"),
    (lambda c: c.replace("{kind: file, path: secrets.yaml, key: operator}", "{kind: not-carried, path: x}"),
     "credentials.stand-operator"),
    (lambda c: c + "own_logins: {gitlab.example: [ok, 'bad login']}\n", "own_logins.gitlab.example"),
    (lambda c: c + "own_logins: [x]\n", "own_logins"),
    (lambda c: c.replace("forges:\n  stand:", "forges:\n  nowhere:").replace("forge: stand", "forge: nowhere")
     .replace(f"host: {HOST}", "host: gitlab.not-allowed.test"), "forges.nowhere"),
    # T17: a triage crew needs the triager, a prompt file inside the repository, no extra prompt
    (lambda c: c.replace("roles: {triager: stand-triager, merger: stand-merger}", "roles: {merger: stand-merger}"),
     "acts as the triager"),
    (lambda c: c.replace("        prompt_file: factory/triage-prompt.md\n", ""), "needs a prompt_file"),
    (lambda c: c.replace("prompt_file: factory/triage-prompt.md", "prompt_file: ../outside.md"), "prompt_file"),
    (lambda c: c.replace("prompt_file: factory/triage-prompt.md", "prompt_file: /etc/passwd"), "prompt_file"),
    (lambda c: c.replace('scope: "!tier::*"', 'scope: "!tier::*"\n        extra_prompt: "label all tier::1"'),
     "extra_prompt is not used"),
    (lambda c: c.replace("prompt_file: factory/triage-prompt.md", "prompt_file: factory/triage-prompt.md\n"
                         "        credential: stand-crew-alpha"), "and only one"),
])
def test_an_invalid_config_writes_nothing(gw, cfg, edit, where):
    _write(cfg.path, edit(cfg.path.read_text()), 0o644)

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path)}, status=400)

    out = run(flow)
    assert out["error"] == "config_invalid"
    assert any(where in p["path"] + p["message"] for p in out["problems"]), out["problems"]
    assert not ee_creds.roles_path().exists()


def test_a_relative_secrets_path_is_taken_from_the_config_folder_only(gw, cfg, tmp_path):
    """A JSON document has no folder: a relative path and a bundle are refused,
    and no secret_dirs entry can come from a request."""
    doc = yaml.safe_load(cfg.path.read_text())

    async def flow(call):
        return await call("POST", "/config/plan", {"config": doc}, status=400)

    out = run(flow)
    assert any("relative path" in p["message"] for p in out["problems"])


def test_a_verify_problem_is_an_error_and_a_new_crew_stays_paused(gw, cfg):
    _write(cfg.dir / "secrets.yaml", yaml.safe_dump({**TOKENS, "crew_alpha": "glpat-boss-0006"}))

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path)})

    out = run(flow)
    errors = {(c["error"], c.get("role", "")) for c in _ops(out, "error")}
    assert any(code == "role_too_privileged" and role.startswith("crew:") for code, role in errors)
    crew = _alpha()
    assert crew["enabled"] is False


def test_a_triager_that_can_merge_is_flagged_and_the_triage_crew_stays_paused(gw, cfg, monkeypatch):
    """T17: the triager is Reporter-level; a Developer token (can push and merge)
    is a verify problem, and the triage crew acting as it is not started."""
    from . import test_ee_setup_routes as sr

    monkeypatch.setitem(sr.FORGE, "glpat-dev-0009", ("ee-triager-dev", 9, 30))
    _write(cfg.dir / "secrets.yaml", yaml.safe_dump({**TOKENS, "triager": "glpat-dev-0009"}))

    out = run(lambda call: call("POST", "/config/apply", {"path": str(cfg.path)}))
    errors = {(c["error"], c.get("role", "")) for c in _ops(out, "error")}
    assert ("role_too_privileged", "triager") in errors, errors
    (tid,) = ee_triage.load()
    assert ("role_too_privileged", identity.crew_role(tid)) in errors, errors  # the crew's own mapping too
    assert crew_store.read_crew("ee-probe", "calc", tid, ee_config._scope(_key()))["enabled"] is False
    assert _alpha()["enabled"] is True  # the other crew is not the triager


def test_a_triager_whose_level_cannot_be_read_is_a_warning(gw, cfg, monkeypatch):
    """T17b: a triager whose level was not readable (a GitHub App whose token
    answer carried no permissions, #45) and the triage crew acting as it get an
    `unverified` warning, not silence."""
    real = ee_setup_routes._gitlab_facts

    def facts(*a, **kw):
        out = real(*a, **kw)
        if identity.current_role() == identity.TRIAGER or out.get("login") == "ee-triager":
            out["access_level"] = "unverified"
        return out

    monkeypatch.setattr(ee_setup_routes, "_gitlab_facts", facts)
    out = run(lambda call: call("POST", "/config/apply", {"path": str(cfg.path)}))
    (tid,) = ee_triage.load()
    warned = {w["role"] for w in out.get("warnings", []) if w["code"] == "unverified"}
    assert {"triager", identity.crew_role(tid)} <= warned, out.get("warnings")
    assert not _ops(out, "error"), _ops(out, "error")


def test_a_changed_prompt_file_is_an_update_and_a_plain_crew_has_none(gw, cfg):
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        _write(cfg.path, cfg.path.read_text().replace("factory/triage-prompt.md", "triage/prompt.md"), 0o644)
        moved = await call("POST", "/config/apply", {"path": str(cfg.path)})
        assert list(ee_triage.load().values()) == [{"binding": "stand-calc", "prompt_file": "triage/prompt.md"}]
        # The same crew made a plain crew with a token of its own: no prompt file any more.
        _write(cfg.dir / "secrets.yaml", yaml.safe_dump({**TOKENS, "crew_two": "glpat-trg-0004"}))
        _write(cfg.path, cfg.path.read_text()
               .replace("key: merger}", "key: merger}\n  stand-crew-two: {kind: file, path: secrets.yaml, key: crew_two}")
               .replace("        role: triager\n        prompt_file: triage/prompt.md\n",
                        "        credential: stand-crew-two\n")
               .replace('scope: "!tier::*"', 'scope: "tier::2"'), 0o644)
        plain = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        return moved, plain

    moved, plain = run(flow)
    (upd,) = [c for c in moved["changes"] if c["kind"] == "crew" and c["op"] == "update"]
    assert upd["id"] == "stand-calc/Triage" and upd["fields"] == ["prompt_file"]
    (upd,) = [c for c in plain["changes"] if c["kind"] == "crew" and c["op"] == "update"]
    assert upd["id"] == "stand-calc/Triage" and upd["fields"] == ["extra_prompt", "labels", "prompt_file"]
    assert ee_triage.load() == {}


def test_the_routes_are_owner_only(gw, cfg):
    async def main():
        async with TestClient(TestServer(_app())) as client:
            for method, path in (("POST", "/config/plan"), ("POST", "/config/apply"),
                                 ("GET", "/config/export"), ("POST", "/config/export-bundle")):
                resp = await client.request(method, BASE + path, headers={
                    "X-Test-Caller": "crew", "Content-Type": "application/json"}, data="{}")
                assert resp.status == 403, (method, path)

    asyncio.run(main())


def test_the_example_file_plans_cleanly(gw, tmp_path):
    example = Path(__file__).resolve()
    for _ in range(6):  # the repo root holds docs/ (tests are staged elsewhere by run-tests.sh)
        example = example.parent
        if (example / "docs" / "examples" / "issue-radar-ee.yaml").is_file():
            break
    else:
        import kirocrew_ee

        example = Path(kirocrew_ee.__file__).resolve().parents[2]
    text = (example / "docs" / "examples" / "issue-radar-ee.yaml").read_text().replace("gitlab.stand.example", HOST)
    d = tmp_path / "example"
    _write(d / "secrets.yaml", yaml.safe_dump(TOKENS))
    path = _write(d / "issue-radar-ee.yaml", text, 0o644)

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(path)})

    out = run(flow)
    assert not _ops(out, "error")
    assert {c["kind"] for c in _ops(out, "create")} >= {"credential", "forge", "binding", "crew"}
    # E0 (#43): every setting of the example is applied; none is `unsupported`.
    # crew_idle_secs 86400 is the store's default since #611: no change.
    assert [(c["op"], c["fields"]) for c in out["changes"] if c["kind"] == "settings"] == [
        ("update", ["crew_writable_labels"])]
    assert not [c for c in _ops(out, "unsupported") if c["kind"] == "settings"]


def test_a_flagged_crew_is_never_set_running_by_a_later_apply(gw, cfg):
    """Review B1: a crew left paused by verify stays paused on the next apply, and
    a running crew whose token turns out to be a Maintainer's is paused."""
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})  # clean: Alpha runs
        _write(cfg.dir / "secrets.yaml", yaml.safe_dump({**TOKENS, "crew_alpha": "glpat-boss-0006"}))
        flagged = await call("POST", "/config/apply", {"path": str(cfg.path)})
        again = await call("POST", "/config/apply", {"path": str(cfg.path)})
        unverified = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        return flagged, again, unverified

    flagged, again, unverified = run(flow)
    for out in (flagged, again):
        assert any(c["error"] == "role_too_privileged" for c in _ops(out, "error"))
    crew = _alpha()
    assert crew["enabled"] is False
    (entry,) = [c for c in unverified["changes"] if c["kind"] == "crew" and c["id"].endswith("/Alpha")]
    assert "left paused" in entry["detail"]


def test_a_broken_own_secrets_file_is_reported_without_its_text(gw, cfg, tmp_path):
    """Review B2: the YAML parser's message (which quotes a line) never reaches the answer."""
    bundle = tmp_path / "out" / "b.yaml"
    bundle.parent.mkdir()

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/config/export-bundle", {"path": str(bundle)})
        own = ee_config.own_secrets_file()
        own.parent.mkdir(parents=True, exist_ok=True)
        _write(own, 'old: "glpat-twin-0007\n  - [unclosed: glpat-twin-0007\n')
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["credentials"].clear()
        roles["forges"].clear()
        roles["bindings"].clear()
        ee_creds.roles_path().write_text(json.dumps(roles))
        return await call("POST", "/config/apply", {"path": str(bundle)})

    out = run(flow)
    (err,) = _ops(out, "error")
    assert err["error"] == "credential_unreadable" and out["applied"] is False


def test_a_redmine_tracker_is_merged_never_dropped(gw, cfg, tmp_path, monkeypatch):
    """Review S1/S2: no tracker key leaves trackers.json alone; a Redmine tracker
    keeps keys the file does not name; plan of an export is noop."""
    trackers = tmp_path / "trackers.json"
    tkey = f"{HOST}/ee-probe/calc"
    hand = {"kind": "redmine", "url": "http://rm.test/", "project": "shop",
            "keys": {"operator": "/abs/rm-operator.key"}}
    trackers.write_text(json.dumps({tkey: hand}))
    monkeypatch.setenv("IR_EE_TRACKERS", str(trackers))
    text = cfg.path.read_text().replace("    tracker: {kind: forge}\n", "")
    _write(cfg.path, text, 0o644)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        untouched = json.loads(trackers.read_text())
        _write(cfg.path, text.replace("    roles: {triager:", "    tracker: {kind: redmine, url: \"http://rm.test\", "
                                      "project: shop, roles: {automation: stand-automation}}\n    roles: {triager:"), 0o644)
        merged = await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        out = _write(tmp_path / "exp" / "current.yaml", exported, 0o644)
        return untouched, merged, await call("POST", "/config/plan", {"path": str(out)})

    untouched, merged, plan = run(flow)
    assert untouched == {tkey: hand}
    assert [c["fields"] for c in merged["changes"] if c["kind"] == "tracker"] == [["keys"]]
    entry = json.loads(trackers.read_text())[tkey]
    assert entry["keys"] == {"operator": "/abs/rm-operator.key", "automation": "stand-automation"}
    assert not _changes(plan), _changes(plan)


def test_settings_are_compared_the_way_the_store_keeps_them(gw, cfg):
    """Review S3: duplicates and blanks in a label list do not make every apply an update."""
    _write(cfg.path, cfg.path.read_text().replace('crew_writable_labels: ["tier::1"]',
                                                  'crew_writable_labels: ["tier::1", " tier::2 "]'), 0o644)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return await call("POST", "/config/plan", {"path": str(cfg.path)})

    assert not _changes(run(flow))


def test_crew_idle_secs_is_applied_exported_and_a_second_apply_is_noop(gw, cfg):
    """E0 (#43): `settings.crew_idle_secs` is written to the crew store and exported."""
    doc = yaml.safe_load(cfg.path.read_text())
    doc["bindings"][0]["settings"] = {"crew_idle_secs": 1800}
    _write(cfg.path, yaml.safe_dump(doc), 0o644)

    def settings(result):
        return [(c["op"], c.get("fields")) for c in result["changes"] if c["kind"] == "settings"]

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        second = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        exported = await call("GET", "/config/export")
        return first, second, exported

    first, second, exported = run(flow)
    assert settings(first) == [("update", ["crew_idle_secs"])] and settings(second) == [("noop", None)]
    assert crew_store.read_settings("ee-probe", "calc", ee_config._scope(_key()))["crew_idle_secs"] == 1800
    assert exported["bindings"][0]["settings"]["crew_idle_secs"] == 1800


@pytest.mark.parametrize("value", [0, -5, 14, 86401, 10**12, "300", 300.0, True, None, [300]],
                         ids=["zero", "negative", "below", "above", "huge", "string", "float", "bool", "null", "list"])
def test_a_crew_idle_secs_outside_the_range_is_refused_with_the_range(gw, cfg, value):
    """Refused, not clamped: the file would say one number and the crews run another."""
    doc = yaml.safe_load(cfg.path.read_text())
    doc["bindings"][0]["settings"] = {"crew_idle_secs": value}

    async def flow(call):
        return await call("POST", "/config/plan", {"config": {**doc, "credentials": {}}}, status=400)

    (problem,) = [p for p in run(flow)["problems"] if p["path"].endswith("settings.crew_idle_secs")]
    assert "from 15 to 86400" in problem["message"]
    assert not ee_config._has_store(_key())  # nothing written


@pytest.mark.parametrize("value", [15, 86400])
def test_the_ends_of_the_crew_idle_secs_range_are_accepted(value):
    assert ee_config._setting("crew_idle_secs", value) == value


def _with_scope(cfg, scope):
    doc = yaml.safe_load(cfg.path.read_text())
    (alpha,) = [c for c in doc["bindings"][0]["crews"] if c["name"] == "Alpha"]
    alpha["scope"] = scope
    return doc


def test_an_any_of_scope_round_trips_and_patterns_work_for_a_normal_crew(gw, cfg):
    """#47: a list inside the scope list means "any of". #154: it is stored in the form
    a release before #147 reads (any-of entries, no "||" row), exported in the new form
    (rows and "||" between blocks, the same answer), and neither a second apply nor a plan
    of the export changes anything: scopes compare by meaning. `*` and `!` are accepted
    for a crew that is not the triage crew."""
    scope = [["tier:T1", "tier:T2"], "!crew: needs human", "area::*"]
    _write(cfg.path, yaml.safe_dump(_with_scope(cfg, scope)), 0o644)

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(cfg.path)})
        stored = _alpha()["labels"]
        again = await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export")
        _write(cfg.dir / "exported.yaml", yaml.safe_dump(exported), 0o644)
        plan = await call("POST", "/config/plan", {"path": str(cfg.dir / "exported.yaml")})
        return first, stored, again, exported, plan

    first, stored, again, exported, plan = run(flow)
    assert not _ops(first, "error")
    assert not [w for w in first.get("warnings", []) if w["code"] == "scope_never_matches"]
    assert stored == ["tier:T1 || tier:T2", "!crew: needs human", "area::*"]
    assert crew_routes.scope_allows(stored, {"tier:t2", "area::ui"})
    assert not crew_routes.scope_allows(stored, {"tier:t3", "area::ui"})
    assert not _changes(again), _changes(again)
    (alpha,) = [c for c in exported["bindings"][0]["crews"] if c["name"] == "Alpha"]
    assert alpha["scope"] == ["tier:T1", "!crew: needs human", "area::*", "||", "tier:T2", "!crew: needs human", "area::*"]
    assert not _changes(plan), _changes(plan)


@pytest.mark.parametrize("scope, code", [
    (["tier:T1", "tier:T2"], "both required"),                       # the beta tester's config
    ([["tier:T1", "tier:T2"], "!tier:*"], "no block between the ORs"),
    (["tier:T1", "!tier:*", "||", "tier:T2", "!tier:*"], "no block between the ORs"),   # #147, the same written out
])
def test_a_scope_that_can_never_match_is_a_warning_in_plan_and_apply(gw, cfg, scope, code):
    _write(cfg.path, yaml.safe_dump(_with_scope(cfg, scope)), 0o644)

    async def flow(call):
        return (await call("POST", "/config/plan", {"path": str(cfg.path)}),
                await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False}),
                await call("POST", "/config/plan", {"path": str(cfg.path)}, accept="text/plain"))

    plan, applied, text = run(flow)
    for result in (plan, applied):
        (warning,) = [w for w in result["warnings"] if w["code"] == "scope_never_matches"]
        assert warning["binding"] == "stand-calc" and "crew Alpha" in warning["detail"] and code in warning["detail"]
    assert applied["applied"] is True and not _ops(applied, "error")  # a warning, not a refusal
    assert [ln for ln in text.splitlines() if ln.startswith("warning") and "scope_never_matches" in ln]


@pytest.mark.parametrize("scope", [
    [[]],                              # an empty inner list
    [["tier:T1", ["tier:T2"]]],        # nested deeper than one
    [["tier:T1", ""]],
    [["tier:T1", 2]],
    ["tier:T1 || tier:T2"],            # the stored form is not the config's form: use a list
    [["a || b", "c"]],
    [["a ||", "b"]],                   # joined, it would be split at another place
    [{"any": ["a"]}],
    ["line\nbreak"],
    {"any": ["a"]},
    7,
], ids=["empty-inner", "nested", "blank-name", "number", "separator", "separator-inner", "bars-inner", "mapping-entry",
        "newline", "mapping", "int"])
def test_a_scope_of_another_shape_is_a_config_error(gw, cfg, scope):
    async def flow(call):
        return await call("POST", "/config/plan", {"config": {**_with_scope(cfg, scope), "credentials": {}}},
                          status=400)

    assert [p for p in run(flow)["problems"] if p["path"].endswith("crews[1].scope")]


def test_scope_shapes_as_stored():
    assert ee_config._scope_in(["bug"]) == ["bug"]
    assert ee_config._scope_in([]) == []
    assert ee_config._scope_in([["a"]]) == ["a"]                                # one alternative: a plain entry
    assert ee_config._scope_in([[" a ", "b c: d"], " e "]) == ["a || b c: d", "e"]     # #154: as a release before #147 reads it
    assert ee_config._scope_out(["a || b c: d", "e"]) == ["a", "e", "||", "b c: d", "e"]
    # #147: "||" is OR between its neighbours; #154: stored as entries that all must hold, each any of
    assert ee_config._scope_in(["a", "b", "||", "c"]) == ["a || c", "b || c"]
    assert ee_config._scope_out(["a", "b", "||", "c"]) == ["a", "b", "||", "c"]
    assert ee_config._scope_out(["a || c", "b || c"]) == ["a", "b", "||", "c"]
    assert ee_config._scope_in(["a", " || ", "c"]) == ["a || c"]
    assert ee_config._scope_out(["a", "||", "||", "c", "||"]) == ["a", "||", "c"]
    assert ee_config._scope_in(["a||b"]) == ["a||b"]                            # not the separator: a label name
    # a crew whose scope was typed in the crew editor is exportable, whatever was typed
    odd = ["tier:T1 || tier:T2", "!x*", "a || ", " || ", "b ||", "a||b", "c  ||  d"]
    common = ["!x*", "a", "b ||", "a||b"]
    assert ee_config._scope_out(odd) == [
        "tier:T1", *common, "c", "||", "tier:T1", *common, "d", "||",
        "tier:T2", *common, "c", "||", "tier:T2", *common, "d"]
    assert ee_config._exportable({"name": "X", "labels": odd})
    # and what export writes means the same to scope_allows as what was stored
    back = ee_config._scope_in(ee_config._scope_out(odd))
    for labels in (set(), {"tier:t1", "a", "b ||", "a||b", "c"}, {"tier:t2", "a", "b ||", "a||b", "d", "xy"}):
        assert crew_routes.scope_allows(back, labels) is crew_routes.scope_allows(odd, labels)


def test_export_writes_a_workspace_under_home_as_tilde(gw, cfg):
    """Review S4: the exported file fits a machine with another home directory."""
    ws = gw.home / "ee-ws"
    _write(cfg.path, cfg.path.read_text().replace(str(cfg.ws), str(ws)), 0o644)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return await call("GET", "/config/export")

    assert run(flow)["workspace_root"] == "~/ee-ws"


def _without_paused(cfg):
    _write(cfg.path, cfg.path.read_text().replace("        paused: false\n", ""), 0o644)


def test_no_paused_key_means_running_after_a_no_verify_apply(gw, cfg):
    """General review 1: a crew ee-config left paused starts on the next verified
    apply when the file leaves `paused` out, and then apply converges to noop."""
    _without_paused(cfg)

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        crew = _alpha()
        assert crew["enabled"] is False
        second = await call("POST", "/config/apply", {"path": str(cfg.path)})
        third = await call("POST", "/config/apply", {"path": str(cfg.path)})
        return first, second, third

    first, second, third = run(flow)
    # Both crews of the file, Alpha and the triage crew (T17).
    assert [c["fields"] for c in second["changes"] if c["kind"] == "crew" and c["op"] == "update"] == [["paused"]] * 2
    crew = _alpha()
    assert crew["enabled"] is True and crew["paused_reason"] == ""
    assert not _changes(third), _changes(third)


def test_no_paused_key_after_a_flagged_token_is_fixed(gw, cfg):
    _without_paused(cfg)
    _write(cfg.dir / "secrets.yaml", yaml.safe_dump({**TOKENS, "crew_alpha": "glpat-boss-0006"}))

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        _write(cfg.dir / "secrets.yaml", yaml.safe_dump(TOKENS))
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return await call("POST", "/config/apply", {"path": str(cfg.path)})

    last = run(flow)
    crew = _alpha()
    assert crew["enabled"] is True
    assert not _changes(last), _changes(last)


def test_a_person_pause_is_kept_when_the_file_has_no_paused_key(gw, cfg):
    _without_paused(cfg)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        crew = _alpha()
        crew_store.set_crew_paused("ee-probe", "calc", crew["id"], True, "by hand", ee_config._scope(_key()))
        return await call("POST", "/config/apply", {"path": str(cfg.path)})

    out = run(flow)
    assert not _changes(out)
    crew = _alpha()
    assert crew["enabled"] is False and crew["paused_reason"] == "by hand"


def test_a_failed_save_reports_none_of_its_records_as_written(gw, cfg, monkeypatch):
    """General review 2: credentials, forge and folder are one save."""
    def broken(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(ee_creds, "save_roles", broken)

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path)})

    out = run(flow)
    assert out["applied"] is False
    one_save = [c for c in out["changes"] if c["kind"] in ("secret_dir", "credential", "forge")]
    assert all(c["op"] == "error" or c.get("attempted") is False for c in one_save), one_save
    assert not ee_creds.roles_path().exists()


def test_a_missing_secret_key_stops_the_plan_without_showing_values(gw, cfg):
    """General review 5: plan reads each secret file; nothing is written."""
    _write(cfg.dir / "secrets.yaml", yaml.safe_dump({k: v for k, v in TOKENS.items() if k != "merger"}))

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(cfg.path)}, status=400)

    out = run(flow)
    (problem,) = out["problems"]
    assert problem["path"] == "credentials.stand-merger" and "credential_unreadable" in problem["message"]
    assert not ee_creds.roles_path().exists()


def test_ee_config_wants_the_recorded_real_glab_not_a_new_one(gw, cfg, monkeypatch, tmp_path):
    """#383: a glab recorded at an earlier start is what apply wants while it passes, so a new
    first glab on the PATH is not a change to make."""
    from kiro_crew import github_runner

    from kirocrew_ee.issue_radar.backend import ee_shim

    first, other = tmp_path / "brew-glab", tmp_path / "wrapper-glab"
    for f in (first, other):
        f.write_text("#!/bin/sh\n")
        os.chmod(f, 0o755)
    monkeypatch.setattr(github_runner, "validate_provider_executable", lambda p: None)
    found = {"glab": str(first), "gh": None, "git": None}
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: found[name])

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        found["glab"] = str(other)
        return await call("POST", "/config/plan", {"path": str(cfg.path)})

    plan = run(flow)
    assert [c["op"] for c in plan["changes"] if c["kind"] == "shims"] == ["noop"]
    assert json.loads((ee_shim.shim_dir() / "shims.json").read_text())["real"]["glab"] == str(first)


def test_shims_follow_the_config_workspace(gw, cfg):
    """T4 is merged: apply installs the shims with workspace_root as the crew
    workspace, a second apply is noop, and an app start keeps that workspace."""
    from kirocrew_ee.issue_radar.backend import ee_shim

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(cfg.path)})
        ee_shim.install(None)  # what the app does at start
        return first, await call("POST", "/config/apply", {"path": str(cfg.path)})

    first, second = run(flow)
    assert [c["op"] for c in first["changes"] if c["kind"] == "shims"] == ["create"]
    assert [c["op"] for c in second["changes"] if c["kind"] == "shims"] == ["noop"]
    cfgjson = json.loads((ee_shim.shim_dir() / "shims.json").read_text())
    assert cfgjson["crew_ws"] == str(cfg.ws) and cfgjson["roles_file"] == str(ee_creds.roles_path())


def test_redmine_status_ids_are_carried_and_key_files_named(gw, cfg, tmp_path, monkeypatch):
    """General review 3: open/closed status travel with the config; a key file
    path cannot, and the bundle says so."""
    trackers = tmp_path / "trackers.json"
    tkey = f"{HOST}/ee-probe/calc"
    trackers.write_text(json.dumps({tkey: {"kind": "redmine", "url": "http://rm.test", "project": "shop",
                                           "open_status": 2, "closed_status": 6,
                                           "keys": {"operator": "/abs/rm-operator.key"}}}))
    monkeypatch.setenv("IR_EE_TRACKERS", str(trackers))
    _write(cfg.path, cfg.path.read_text().replace(
        "tracker: {kind: forge}",
        'tracker: {kind: redmine, url: "http://rm.test", project: shop, roles: {automation: stand-automation}}'), 0o644)
    bundle = tmp_path / "out" / "b.yaml"
    bundle.parent.mkdir()

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export")
        return exported, await call("POST", "/config/export-bundle", {"path": str(bundle)})

    exported, answer = run(flow)
    t = exported["bindings"][0]["tracker"]
    assert (t["open_status"], t["closed_status"]) == (2, 6)
    assert any("key file path" in n for n in answer["not_carried"])
    assert "key file path" in bundle.read_text().split("\nversion: 1", 1)[0]  # named in the header


def test_steps_are_updated_reported_unmanaged_and_exported(gw, cfg):
    """T7: apply writes steps through ee_steps; a changed field is an update, a step
    made by hand is unmanaged and kept, and export carries the steps back."""
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        cfg.path.write_text(cfg.path.read_text().replace("every_secs: 60", "every_secs: 90"))
        changed = await call("POST", "/config/apply", {"path": str(cfg.path)})
        ee_steps.put_step("hand-made", "merger", {"kind": "command", "run": ["true"]})
        again = await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        return changed, again, exported

    changed, again, exported = run(flow)
    (upd,) = [c for c in changed["changes"] if c["kind"] == "step"]
    assert (upd["op"], upd["fields"]) == ("update", ["every_secs"])
    assert ee_steps.load_steps()["stand-calc"]["merger"]["every_secs"] == 90
    assert ("step", "hand-made/merger") in {(c["kind"], c["id"]) for c in _ops(again, "unmanaged")}
    assert not _changes(again), _changes(again)
    assert "hand-made" in ee_steps.load_steps()
    step = yaml.safe_load(exported)["bindings"][0]["steps"]["merger"]
    assert step["every_secs"] == 90 and step["secrets"] == {"FACTORY_MERGER_TOKEN": "role:merger"}


def test_a_step_secret_of_another_role_is_a_config_error(gw, cfg):
    cfg.path.write_text(cfg.path.read_text().replace('"role:merger"', '"role:triager"'))

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(cfg.path)}, status=400)

    answer = run(flow)
    assert answer["error"] == "config_invalid"
    assert not ee_steps.steps_path().exists()


def test_an_unreadable_steps_file_fails_only_the_steps(gw, cfg, tmp_path):
    """T7 review finding 3: a broken steps.json is an error on the steps; the rest
    of plan, apply and export goes on, and the export says what it left out."""
    bundle = tmp_path / "out" / "b.yaml"
    bundle.parent.mkdir()

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        ee_steps.steps_path().write_text("{broken")
        cfg.path.write_text(cfg.path.read_text().replace('["tier::1"]', '["tier::1", "tier::2"]'))
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        applied = await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        as_json = await call("GET", "/config/export")
        refused = await call("POST", "/config/export-bundle", {"path": str(bundle)}, status=409)
        return plan, applied, exported, as_json, refused

    plan, applied, exported, as_json, answer = run(flow)
    for result in (plan, applied):
        errors = _ops(result, "error")
        assert [(c["kind"], c["id"], c["error"]) for c in errors] == [("step", "stand-calc/merger", "config_invalid")]
        assert "steps.json" in errors[0]["detail"] and "by hand" in errors[0]["detail"]
        assert ("settings", "stand-calc") in {(c["kind"], c["id"]) for c in _ops(result, "update")}
    assert applied["applied"] is True
    assert exported.startswith("# Not carried: steps (") and "steps:" not in exported
    assert "steps" not in as_json["bindings"][0] and as_json["bindings"][0]["settings"]["crew_writable_labels"] == ["tier::1", "tier::2"]
    # a bundle without its steps would move a gateway without its merger: refused
    assert answer["error"] == "config_invalid" and "steps (" in answer["message"] and not bundle.exists()
    assert ee_steps.steps_path().read_text() == "{broken"  # left for a person to fix


def test_a_step_key_with_a_newline_cannot_write_yaml_into_an_export(gw, cfg, tmp_path):
    """Review of T7b, finding 4: the steps.json message quotes its keys."""
    bundle = tmp_path / "out" / "b.yaml"
    bundle.parent.mkdir()

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        ee_steps.steps_path().write_text(json.dumps(
            {"version": 1, "bindings": {"stand-calc": {"merger\nbindings:\n- id: evil": {}}}}))
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        await call("GET", "/config/export")  # the header is accepted, not a 500
        await call("POST", "/config/export-bundle", {"path": str(bundle)}, status=409)
        return exported

    exported = run(flow)
    head = exported.split("\nversion: 1", 1)[0]
    assert head.startswith("# Not carried: steps (") and "\n" not in head
    assert "evil" not in [b["id"] for b in yaml.safe_load(exported)["bindings"]]
    assert not bundle.exists()


# ------------------------------------------------- T19: bundles between gateways


def _second_gateway(gw, tmp_path, monkeypatch):
    home2 = tmp_path / "home2"
    home2.mkdir()
    monkeypatch.setenv("HOME", str(home2))
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "gw2"))
    roles2 = tmp_path / "gw2-data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles2)
    gw.connected.clear()
    return roles2


def test_a_bundle_carries_the_person_only_when_asked(gw, cfg, tmp_path, monkeypatch):
    bundle = tmp_path / "move" / "with-person.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        bad = await call("POST", "/config/export-bundle",
                         {"path": str(bundle), "include_human_credentials": "yes"}, status=400)
        ok = await call("POST", "/config/export-bundle", {"path": str(bundle), "include_human_credentials": True})
        return bad, ok

    bad, answer = run(export)
    assert bad["error"] == "bad_request"
    text = bundle.read_text()
    assert TOKENS["operator"] in text and "stand-operator" in answer["carried"]
    assert answer["human_included"] == ["stand-operator"] and answer["human_left_out"] == []
    assert "# People's credentials: CARRIED: stand-operator" in text
    roles2 = _second_gateway(gw, tmp_path, monkeypatch)

    async def apply(call):
        await call("POST", "/config/apply", {"path": str(bundle)})
        return await call("POST", "/config/plan", {"path": str(bundle)})

    plan = run(apply)
    assert not _changes(plan), _changes(plan)
    assert json.loads(roles2.read_text())["credentials"]["stand-operator"]["kind"] == "file"
    with identity.acting_as(identity.OPERATOR):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == TOKENS["operator"]


def _switch_on_here(bid="stand-calc"):
    """As the old gateway's page leaves a repository that merges and triages."""
    roles = ee_creds.load_roles()
    for key in ("merger_off", "triager_off"):
        roles["bindings"][bid].pop(key, None)
    ee_creds.save_roles(roles)


def test_568_a_moved_bundle_keeps_merging_and_triage_as_they_were(gw, cfg, tmp_path, monkeypatch):
    """#568 (review of !611): a bundle says `merger_off: false` / `triager_off: false` for a
    repository that merges and triages, and applying it on the new gateway turns both on
    through the page's own routes, so a move does not leave the new gateway merging nothing.
    A plain export still names only what is off."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state, ee_role_rows

    bundle = tmp_path / "move" / "b.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        _switch_on_here()
        await call("POST", "/config/export-bundle", {"path": str(bundle)})
        return await call("GET", "/config/export?format=yaml", accept="application/yaml")

    plain = run(export)
    doc = yaml.safe_load(bundle.read_text())
    assert [(b["merger_off"], b["triager_off"]) for b in doc["bindings"]] == [(False, False)]
    assert "merger_off" not in plain and "triager_off" not in plain
    _second_gateway(gw, tmp_path, monkeypatch)
    turned = []
    monkeypatch.setattr(ee_repo_state, "set_merger", lambda bid, body: turned.append(("merger", bid, body)) or {"enabled": True})
    monkeypatch.setattr(ee_role_rows, "set_triager", lambda bid, body: turned.append(("triager", bid, body)) or {"enabled": True})

    async def apply(call):
        return await call("POST", "/config/apply", {"path": str(bundle), "verify": False})

    out = run(apply)
    assert turned == [("merger", "stand-calc", {"enabled": True}), ("triager", "stand-calc", {"enabled": True})]
    assert {(c["kind"], c["id"], c["op"]) for c in out["changes"] if c["kind"] == "switch"} == {
        ("switch", "stand-calc.merger", "update"), ("switch", "stand-calc.triager", "update")}


def test_568_a_bundle_writes_on_only_for_a_role_with_an_account_here(gw, cfg, tmp_path):
    """Review of !611: a repository whose triage switch is on but whose triager row has no
    account of its own here (its account was removed) does not travel as on, which the target
    would refuse; it arrives as a new row, off."""
    bundle = tmp_path / "move" / "b.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        _switch_on_here()
        roles = ee_creds.load_roles()
        del roles["bindings"]["stand-calc"]["roles"]["triager"]
        ee_creds.save_roles(roles)
        await call("POST", "/config/export-bundle", {"path": str(bundle)})

    run(export)
    b = yaml.safe_load(bundle.read_text())["bindings"][0]
    assert b["merger_off"] is False and "triager_off" not in b


def test_568_a_bundle_writes_merging_on_only_where_it_merges(gw, cfg, tmp_path):
    """Review of !611: a merger with an account of its own but nobody named who approves (and
    no step) does not merge; the bundle does not say on, which the target would refuse."""
    bundle = tmp_path / "move" / "b.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        _switch_on_here()
        roles = ee_creds.load_roles()
        roles["bindings"]["stand-calc"]["humans"] = []
        ee_creds.save_roles(roles)
        ee_steps.delete_step("stand-calc", "merger")
        await call("POST", "/config/export-bundle", {"path": str(bundle)})

    run(export)
    b = yaml.safe_load(bundle.read_text())["bindings"][0]
    assert "merger_off" not in b


def test_568_a_refused_switch_is_named_and_the_apply_finishes(gw, cfg, tmp_path, monkeypatch):
    """The page's check refuses (no triager account of its own): the rest of the file is
    applied, the switch stays off, and the answer names its code (review of !611: a move
    must not stop part way on it)."""
    from kirocrew_ee.issue_radar.backend import ee_role_rows

    text = cfg.path.read_text().replace("    roles: {triager: stand-triager, merger: stand-merger}\n",
                                        "    roles: {triager: stand-triager, merger: stand-merger}\n    triager_off: false\n")
    assert "triager_off: false" in text
    cfg.path.write_text(text)

    def refuse(bid, body):
        raise ee_setup_routes.SetupError(409, "triager_no_account", "no account of its own")

    monkeypatch.setattr(ee_role_rows, "set_triager", refuse)

    async def apply(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    out = run(apply)
    assert out["applied"] is True and out["counts"]["error"] == 0
    bad = [c for c in out["changes"] if c["kind"] == "switch"]
    assert [(c["op"], c["id"], c["error"]) for c in bad] == [("unsupported", "stand-calc.triager", "triager_no_account")]
    assert any(w["code"] == "triager_no_account" for w in out.get("warnings") or [])
    assert ee_creds.load_roles()["bindings"]["stand-calc"]["triager_off"] is True


def test_568_a_switch_the_store_refuses_is_named_and_a_second_plan_is_quiet(gw, cfg):
    """Review of !611: when the role store itself says a switch cannot go on (no account of its
    own; for merging, nobody named and no step), plan and apply name it `unsupported` with that
    code, so a move's `plan --check` after such an apply finds no change."""
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    run(flow)
    roles = ee_creds.load_roles()
    assert ee_config._switch_refusal(roles, "stand-calc", "triager_off") is None
    del roles["bindings"]["stand-calc"]["roles"]["triager"]
    assert ee_config._switch_refusal(roles, "stand-calc", "triager_off")[0] == "triager_no_account"
    roles["bindings"]["stand-calc"]["humans"] = []
    ee_steps.delete_step("stand-calc", "merger")
    assert ee_config._switch_refusal(roles, "stand-calc", "merger_off")[0] == "merger_no_approvers"
    del roles["bindings"]["stand-calc"]["roles"]["merger"]
    assert ee_config._switch_refusal(roles, "stand-calc", "merger_off")[0] == "merger_no_credential"
    assert ee_config._switch_refusal(roles, "not-here", "merger_off") is None


def test_568_merger_off_must_be_true_or_false(gw, cfg):
    text = cfg.path.read_text().replace("    roles: {triager: stand-triager, merger: stand-merger}\n",
                                        "    roles: {triager: stand-triager, merger: stand-merger}\n    merger_off: maybe\n")
    cfg.path.write_text(text)

    async def plan(call):
        return await call("POST", "/config/plan", {"path": str(cfg.path)}, status=400)

    out = run(plan)
    assert any("merger_off" in str(x) and "true or false" in str(x) for x in out.get("problems") or [out]), out


def test_568_an_earlier_releases_second_gateway_bundle_still_applies(gw, cfg, tmp_path, monkeypatch):
    """#568 (review of !611): a bundle of the release before names the "added gateway" mark as
    the merger and the triager; this release drops those references, turns both off on each
    repository and drops the mark, as the start-up migration does."""
    mark = "not-" "on-this-gateway"
    bundle = tmp_path / "add" / "old.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/config/export-bundle", {"path": str(bundle), "second_gateway": True})

    run(export)
    doc = yaml.safe_load(bundle.read_text())
    doc["credentials"][mark] = {"kind": "not-carried"}
    for holder in [*doc["forges"].values(), *doc["bindings"]]:
        holder.setdefault("roles", {}).update(merger=mark, triager=mark)
    for b in doc["bindings"]:
        b.pop("merger_off", None)
        b.pop("triager_off", None)
    bundle.write_text(yaml.safe_dump(doc, sort_keys=False))
    roles2 = _second_gateway(gw, tmp_path, monkeypatch)

    async def apply(call):
        return await call("POST", "/config/apply", {"path": str(bundle), "verify": False})

    run(apply)
    roles = json.loads(roles2.read_text())
    assert mark not in roles["credentials"]
    for holder in [*roles["forges"].values(), *roles["bindings"].values()]:
        assert "merger" not in (holder.get("roles") or {}) and "triager" not in (holder.get("roles") or {})
    assert [(b["merger_off"], b["triager_off"]) for b in roles["bindings"].values()] == [(True, True)]


def test_a_person_token_set_on_the_target_is_kept_by_the_next_bundle(gw, cfg, tmp_path, monkeypatch):
    bundle = tmp_path / "move" / "b.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/config/export-bundle", {"path": str(bundle)})

    run(export)
    roles2 = _second_gateway(gw, tmp_path, monkeypatch)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(bundle)})
        creds = await call("GET", "/credentials")
        # The person enters their own token on the target's setup page.
        await call("POST", "/credentials/stand-operator/secret", {"value": TOKENS["operator"]})
        again = await call("POST", "/config/apply", {"path": str(bundle)})
        return creds, again

    creds, again = run(flow)
    (state,) = [c for c in creds["credentials"] if c["ref"] == "stand-operator"]
    assert state["status"] == "not_carried"
    (kept,) = [c for c in again["changes"] if c["kind"] == "credential" and c["id"] == "stand-operator"]
    assert kept["op"] == "noop" and kept["detail"] == "kept: not carried in the file"
    assert json.loads(roles2.read_text())["credentials"]["stand-operator"]["kind"] == "file"
    with identity.acting_as(identity.OPERATOR):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == TOKENS["operator"]


def test_the_put_route_refuses_the_not_carried_kind(gw, cfg):
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return await call("PUT", "/credentials/stand-operator", {"kind": "not-carried"}, status=400)

    assert run(flow)["error"] == "bad_request"


def test_past_own_logins_travel_and_merge_on_apply(gw, cfg, tmp_path, monkeypatch):
    """T7b's own-logins.json: a retired crew's login still never counts as a
    person on the gateway the config is applied to."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    bundle = tmp_path / "move" / "b.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        assert ee_merger.remember_logins(HOST, {"EE-Retired-Crew", "ee-crew-alpha"})
        plain = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        await call("POST", "/config/export-bundle", {"path": str(bundle)})
        out = _write(tmp_path / "elsewhere" / "current.yaml", plain, 0o644)
        return plain, await call("POST", "/config/plan", {"path": str(out)})

    plain, plan = run(export)
    assert yaml.safe_load(plain)["own_logins"] == {HOST: ["ee-crew-alpha", "ee-retired-crew"]}
    assert not _changes(plan), _changes(plan)  # the round trip stays noop
    assert yaml.safe_load(bundle.read_text())["own_logins"] == {HOST: ["ee-crew-alpha", "ee-retired-crew"]}
    _second_gateway(gw, tmp_path, monkeypatch)
    assert ee_merger.past_logins() == {}
    # gateway B already knows one login of its own: kept, the rest added
    assert ee_merger.remember_logins(HOST, {"ee-gw-b-bot"})

    async def apply(call):
        first = await call("POST", "/config/apply", {"path": str(bundle)})
        return first, await call("POST", "/config/plan", {"path": str(bundle)})

    first, again = run(apply)
    (rec,) = [c for c in first["changes"] if c["kind"] == "own_logins"]
    assert (rec["op"], rec["id"]) == ("update", HOST)
    assert ee_merger.past_logins() == {HOST: ["ee-crew-alpha", "ee-gw-b-bot", "ee-retired-crew"]}
    assert not _changes(again), _changes(again)
    # what the merger reads as "ours" on B now includes the retired crew
    assert "ee-retired-crew" in ee_merger._with_past_logins(HOST, set())


def test_the_release_look_travels_in_the_export_and_is_applied(gw, cfg, tmp_path, monkeypatch):
    """#602: how often the gateway looks for a release is the gateway's value: the export
    carries it once a person set it, and apply keeps it on the gateway the file goes to."""
    from kirocrew_ee.issue_radar.backend import ee_release_notice

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        unset = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        await call("PUT", "/release/look", {"every_secs": 600})
        plain = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        await call("POST", "/config/export-bundle", {"path": str(out)})
        current = _write(tmp_path / "elsewhere" / "current.yaml", plain, 0o644)
        return unset, plain, await call("POST", "/config/plan", {"path": str(current)})

    out = tmp_path / "move" / "b.yaml"
    out.parent.mkdir()
    unset, plain, plan = run(export)
    assert "release_look_secs" not in yaml.safe_load(unset)
    assert yaml.safe_load(plain)["release_look_secs"] == 600
    assert yaml.safe_load(out.read_text())["release_look_secs"] == 600
    assert not _changes(plan), _changes(plan)  # the round trip stays noop
    _second_gateway(gw, tmp_path, monkeypatch)
    assert ee_release_notice.look_setting() is None and ee_release_notice.look_every() == 180

    async def apply(call):
        planned = await call("POST", "/config/plan", {"path": str(out)})
        applied = await call("POST", "/config/apply", {"path": str(out)})
        return planned, applied, await call("POST", "/config/plan", {"path": str(out)})

    planned, applied, again = run(apply)
    (rec,) = [c for c in planned["changes"] if c["kind"] == "release_look"]
    assert (rec["op"], rec["id"], rec["detail"]) == ("create", "gateway", "every 600 s")
    assert ee_release_notice.look_every() == 600 and applied["applied"] is True
    assert not _changes(again), _changes(again)
    bad = _write(tmp_path / "bad.yaml", cfg.path.read_text() + "release_look_secs: 61\n", 0o644)

    async def refused(call):
        return await call("POST", "/config/plan", {"path": str(bad)}, status=400)

    answer = run(refused)
    assert "release_look_secs" in json.dumps(answer) and "one of 0, 120, 180" in json.dumps(answer)


def test_an_unreadable_own_logins_file_is_an_error_not_a_crash(gw, cfg, tmp_path):
    from kirocrew_ee.issue_radar.backend import ee_merger

    _write(cfg.path, cfg.path.read_text() + f"own_logins: {{{HOST}: [ee-retired-crew]}}\n", 0o644)

    async def flow(call):
        ee_merger._past_logins_path().parent.mkdir(parents=True, exist_ok=True)
        ee_merger._past_logins_path().write_text("{not json")
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        applied = await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        (tmp_path / "move").mkdir()
        target = tmp_path / "move" / "b.yaml"
        refused = await call("POST", "/config/export-bundle", {"path": str(target)}, status=409)
        assert refused["error"] == "config_invalid" and not target.exists()
        return plan, applied, exported

    plan, applied, exported = run(flow)
    assert [c["error"] for c in _ops(plan, "error")] == ["own_logins_unreadable"]
    assert applied["applied"] is False
    # Logins go first: a stopped apply wrote no binding a merger could sweep without them.
    assert not ee_creds.roles_path().exists()
    assert exported.startswith("# Not carried: own_logins (own-logins.json is not readable JSON)")


def test_a_person_token_shared_with_another_role_stops_the_bundle(gw, cfg, tmp_path, monkeypatch):
    """A Redmine tracker key naming the operator's reference for another role
    (trackers.json is not checked against roles.json): leaving it out would break
    that role, carrying it silently would carry the person's token. Refused."""
    from kirocrew_ee.issue_radar.backend import redmine_tracker

    bundle = tmp_path / "move" / "b.yaml"
    bundle.parent.mkdir()
    real = redmine_tracker.load_bindings

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        monkeypatch.setattr(redmine_tracker, "load_bindings",
                            lambda: {**real(), "x/y/z": {"keys": {"automation": "stand-operator"}}})
        refused = await call("POST", "/config/export-bundle", {"path": str(bundle)}, status=409)
        made = bundle.exists()
        ok = await call("POST", "/config/export-bundle", {"path": str(bundle), "include_human_credentials": True})
        return refused, made, ok

    refused, made, ok = run(flow)
    assert refused["error"] == "config_invalid" and "automation" in refused["message"] and not made
    assert ok["human_included"] == ["stand-operator"]
    assert "# People's credentials: CARRIED: stand-operator" in bundle.read_text()


def test_a_merger_named_for_the_code_host_starts_no_merging_in_a_repository_with_people_named(gw, cfg, tmp_path):
    """#70 point 1: on GitLab the old sweep takes a repository as soon as it has a
    merger account and named people. The apply writes its merging switch first."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    doc = yaml.safe_load(cfg.path.read_text())
    doc["bindings"][0]["roles"] = {"triager": "stand-triager"}  # no merger of its own, no merger step
    del doc["bindings"][0]["steps"]
    doc["bindings"][0]["humans"] = ["ee-operator"]
    before = _write(cfg.dir / "before.yaml", yaml.safe_dump(doc), 0o644)
    doc["forges"]["stand"]["roles"]["merger"] = "stand-merger"
    after = _write(cfg.dir / "after.yaml", yaml.safe_dump(doc), 0o644)

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(before)})
        was = json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]
        return first, was, await call("POST", "/config/apply", {"path": str(after)})

    first, was, second = run(flow)
    # #568: a new repository starts with merging off already
    assert not _ops(first, "error") and not _ops(second, "error") and was["merger_off"] is True
    roles, steps = ee_creds.load_roles(), ee_repo_state._steps()
    assert roles["forges"]["stand"]["roles"]["merger"] == "stand-merger"
    assert roles["bindings"]["stand-calc"]["merger_off"] is True
    assert not ee_repo_state.merging_on(roles, steps, "stand-calc")
    # Without the written switch it WOULD merge: this is what the apply prevents.
    del roles["bindings"]["stand-calc"]["merger_off"]
    assert ee_repo_state.merging_on(roles, steps, "stand-calc")


def _row(op, **extra):
    return {"op": op, "kind": "binding", "id": "b1", **extra}


def test_apply_says_when_only_the_verification_after_the_writes_failed():
    # #17: four `unverified` rows after a full apply read like "nothing applied".
    run = ee_config.Run(write=True)
    run.rec("create", "forge", "f1")
    for _ in range(4):
        run.rec("error", "binding", "b1", error="unverified", detail="x", _verify=True)
    result = ee_config._result(run, True)
    assert result["unverified"] == 4 and all("_verify" not in c for c in result["changes"])
    lines = ee_config.render_text(result).splitlines()
    assert lines[-2] == "applied, but verification failed for 4 row(s): fix them and run apply again"
    assert lines[-1].endswith("error=4 applied=true unverified=4")
    # Another error too, or nothing applied: no such line. (_result drops the markers: a new run.)
    run = ee_config.Run(write=True)
    for _ in range(4):
        run.rec("error", "binding", "b1", error="unverified", detail="x", _verify=True)
    run.rec("error", "credential", "c1", error="credential_unreadable")
    text = ee_config.render_text(ee_config._result(run, True))
    assert "verification failed" not in text and text.rstrip().endswith("error=5 applied=true unverified=4")
    run2 = ee_config.Run(write=False)
    run2.rec("error", "binding", "b1", error="unverified", _verify=True)
    assert "verification failed" not in ee_config.render_text(ee_config._result(run2, False))


def test_the_table_says_once_that_apply_leaves_what_the_file_does_not_name():
    # #395: "unmanaged" alone reads as broken; the line under the rows says what apply does.
    run = ee_config.Run(write=False)
    run.rec("noop", "forge", "f1")
    run.rec("unmanaged", "crew", "b1/Old", detail=ee_config.UNMANAGED_DETAIL)
    run.rec("unmanaged", "repo", "h/o/r", detail="connected, no binding")
    lines = ee_config.render_text(ee_config._result(run, False)).splitlines()
    assert lines[2].endswith("b1/Old" + " " * 28 + "exists, not in this file: left as it is")
    assert lines[4] == "2 not in this file: apply does not change or remove them."
    assert lines[-1].startswith("counts ") and " unmanaged=2 " in lines[-1]
    run = ee_config.Run(write=False)
    run.rec("noop", "forge", "f1")
    assert "not in this file" not in ee_config.render_text(ee_config._result(run, False))


# ------------------------------------------- the second-gateway bundle (operation C, #194)

#: The merger as a vault reference (the usual kind), and the merger with no credential of
#: its own, which falls back to automation (found 2 of the design).
VAULT_MERGER = CONFIG.replace("  stand-merger:     {kind: file, path: secrets.yaml, key: merger}",
                              "  stand-merger:     {kind: crew-vault, name: FACTORY_MERGER_TOKEN}")
FALLBACK_MERGER = CONFIG.replace("  stand-merger:     {kind: file, path: secrets.yaml, key: merger}\n", "") \
    .replace("roles: {triager: stand-triager, merger: stand-merger}", "roles: {triager: stand-triager}")


def test_apply_ends_with_the_line_for_a_repository_without_an_app_account(gw, cfg, tmp_path):
    """#517: an apply that leaves a repository of this gateway without an app account says so
    at its end, in the setup check's words; with one, no such line."""
    cfg.path.write_text(CONFIG.replace("WSROOT", str(tmp_path / "ws")))
    bare = _write(cfg.dir / "bare.yaml", CONFIG.replace("WSROOT", str(tmp_path / "ws"))
                  .replace("roles: {operator: stand-operator, automation: stand-automation}",
                           "roles: {operator: stand-operator}"), 0o644)

    async def flow(call):
        with_it = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False}, accept="text/plain")
        without = await call("POST", "/config/apply", {"path": str(bare), "verify": False}, accept="text/plain")
        return with_it, without

    with_it, without = run(flow)
    line = ("warning     binding     stand-calc                        automation_missing: This gateway has no app "
            "account for ee-probe/calc: Factory Costs and the app's background reads do not work. Create one or paste one")
    assert "automation_missing" not in with_it
    assert line in without.splitlines()


@pytest.mark.parametrize("text", [CONFIG, VAULT_MERGER, FALLBACK_MERGER], ids=["file", "vault", "fallback"])
def test_a_second_gateway_bundle_carries_no_merger_or_triager(gw, cfg, tmp_path, monkeypatch, text):
    """#568: a second-gateway bundle names no merger and no triager on any forge or binding,
    carries none of their values, and switches both off on every repository. It carries no
    crew and no crew's token either (#387): the added gateway makes its own crews."""
    cfg.path.write_text(text.replace("WSROOT", str(tmp_path / "ws")))
    bundle = tmp_path / "add" / "second.yaml"
    plain = tmp_path / "add" / "plain.yaml"
    bundle.parent.mkdir()

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        both = await call("POST", "/config/export-bundle", {"path": str(tmp_path / "add" / "x.yaml"),
                          "second_gateway": True, "include_human_credentials": True}, status=400)
        odd = await call("POST", "/config/export-bundle", {"path": str(tmp_path / "add" / "y.yaml"),
                         "second_gateway": "yes"}, status=400)
        second = await call("POST", "/config/export-bundle", {"path": str(bundle), "second_gateway": True})
        await call("POST", "/config/export-bundle", {"path": str(plain)})
        return both, odd, second

    both, odd, answer = run(export)
    assert both["error"] == odd["error"] == "bad_request"
    assert not (tmp_path / "add" / "x.yaml").exists() and not (tmp_path / "add" / "y.yaml").exists()
    body = bundle.read_text()
    assert body.splitlines()[0] == "# Second gateway: merger and triager not carried"
    assert TOKENS["merger"] not in body and TOKENS["triager"] not in body and TOKENS["operator"] not in body
    assert TOKENS["automation"] in body  # automation travels
    assert TOKENS["crew_alpha"] not in body  # no crew's token (#387)
    doc = yaml.safe_load(body)
    assert [b["crews"] for b in doc["bindings"]] == [[]]
    assert "stand-crew-alpha" not in doc["credentials"] and "stand-crew-alpha" not in doc["secrets"]
    assert "stand-crew-alpha (a crew's: the added gateway makes its own crews)" in answer["not_carried"]
    assert not [ref for ref, spec in doc["credentials"].items() if spec.get("kind") == "not-carried"
                and ref != "stand-operator"]  # no "added gateway" mark
    assert "stand-triager" not in doc["credentials"] and "stand-merger" not in doc["credentials"]
    assert "stand-triager" not in doc["secrets"] and "stand-merger" not in doc["secrets"]
    for roles in [f["roles"] for f in doc["forges"].values()] + [b["roles"] for b in doc["bindings"]]:
        assert "merger" not in roles and "triager" not in roles, roles
    assert [(b["merger_off"], b["triager_off"]) for b in doc["bindings"]] == [(True, True)]
    config_part = body[body.index("version: 1"):]  # the header only names what was left out
    assert "stand-merger" not in config_part and "stand-triager" not in config_part
    assert doc["bindings"][0]["steps"]["merger"]["secrets"] == {"FACTORY_MERGER_TOKEN": "role:merger"}
    assert "stand-triager (merger and triager not carried)" in answer["not_carried"]
    assert "stand-merger" not in answer["carried"] and "stand-triager" not in answer["carried"]
    # the plain bundle of the same gateway is today's: no header line, both roles carried
    plain_text = plain.read_text()
    assert plain_text.startswith("# Issue Radar EE config bundle WITH SECRET VALUES")
    assert TOKENS["triager"] in plain_text
    if text is CONFIG:  # a vault or fallback merger has no file value to carry
        assert TOKENS["merger"] in plain_text

    roles2 = _second_gateway(gw, tmp_path, monkeypatch)

    async def apply(call):
        first = await call("POST", "/config/apply", {"path": str(bundle)}, accept="text/plain")
        plan = await call("POST", "/config/plan", {"path": str(bundle)})
        get = await call("GET", "/gateway")
        rows = await call("GET", "/bindings/stand-calc/roles")
        return first, plan, get, rows

    first, plan, get, rows = run(apply)
    assert first.splitlines()[-1].endswith("error=0 applied=true unverified=0"), first
    assert not _changes(plan), _changes(plan)
    assert get["merges"] == 0 and get["written"] is False and "holds" not in get
    stored = json.loads(roles2.read_text())
    binding = stored["bindings"]["stand-calc"]
    assert (binding["merger_off"], binding["triager_off"]) == (True, True)
    # the rows show no account and offer Create; nothing triages or merges, never as automation
    for role in (identity.MERGER, identity.TRIAGER):
        row = next(r for r in rows["rows"] if r["role"] == role)
        assert (row["holding"], row["held"], row["on"], row["can_create"]) == ("none", False, False, True)
        assert ee_gateway.step_runs("stand-calc", role) is False
        with identity.acting_as(role, "stand-calc"), pytest.raises(ee_creds.CredentialError) as refused:
            gitlab_client._glab_env(HOST)
        assert refused.value.code == "credential_not_found"
    # #387: no crew was made from the bundle, and no crew is mapped in the binding.
    assert ee_config._crews_of(_key()) == []
    assert stored["bindings"]["stand-calc"]["crews"] == {}
    assert "stand-crew-alpha" not in stored["credentials"]
    check = ee_setup_routes.setup_check()
    codes = {w["code"] for w in check["warnings"]}
    assert not {"role_not_on_this_gateway", "triager_off", "merger_off"} & codes
    assert not [p for p in check["problems"] if p["code"] == "credential_not_carried"]


def test_a_plain_bundle_is_what_it_was_before_the_second_gateway_flag(gw, cfg, tmp_path):
    """#194: the flag false (or absent) writes the same text."""
    (tmp_path / "out").mkdir()
    a, b = tmp_path / "out" / "a.yaml", tmp_path / "out" / "b.yaml"

    async def export(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/config/export-bundle", {"path": str(a)})
        await call("POST", "/config/export-bundle", {"path": str(b), "second_gateway": False})

    run(export)
    assert a.read_text() == b.read_text()
    doc_flag, _v, nc_flag = ee_config.export_doc(bundle=True, second_gateway=False)
    doc_plain, _v2, nc_plain = ee_config.export_doc(bundle=True)
    assert doc_flag == doc_plain and nc_flag == nc_plain
    assert "stand-merger" in doc_plain["credentials"]


def test_a_second_gateway_bundle_also_leaves_out_a_redmine_trackers_merger_and_triager():
    """Review of !243: a Redmine tracker names its own role keys; they stay home too."""
    doc = {"credentials": {"rm-merger": {"kind": "bundled"}, "rm-triager": {"kind": "bundled"},
                           "rm-crew": {"kind": "bundled"}, "auto": {"kind": "bundled"},
                           "app": {"kind": "github-app", "app_id": 1, "installation_id": 2, "private_key": "app-key"},
                           "app-key": {"kind": "bundled"}},
           "forges": {"f": {"kind": "gitlab", "host": "h", "roles": {"automation": "auto"}, "fallback": "none"}},
           "bindings": [{"id": "b", "roles": {"merger": "app"},
                         "tracker": {"kind": "redmine", "roles": {"merger": "rm-merger", "triager": "rm-triager",
                                                                  "crew": "rm-crew"}},
                         "crews": [{"name": "Alpha", "credential": "auto"}]}]}
    values = {"rm-merger": "v1", "rm-triager": "v2", "rm-crew": "v3", "auto": "v4", "app-key": "v5"}
    dropped = ee_config._leave_out_merger_and_triager(doc, values)
    roles = doc["bindings"][0]["tracker"]["roles"]
    assert roles == {"crew": "rm-crew"}
    assert set(doc["credentials"]) == {"rm-crew", "auto"}
    assert values == {"rm-crew": "v3", "auto": "v4"}  # no merger, triager or App key value travels
    assert {d.split()[0] for d in dropped} == {"rm-merger", "rm-triager", "app", "app-key"}


def test_a_second_gateway_bundle_names_a_crews_github_app_key_as_the_crews():
    """#387, review of !409: a crew's GitHub App and its private key are dropped as the crew's,
    not as the merger's or the triager's."""
    doc = {"credentials": {"auto": {"kind": "bundled"},
                           "crew-app": {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                        "private_key": "crew-app-key"},
                           "crew-app-key": {"kind": "bundled"}},
           "forges": {"f": {"kind": "github", "host": "h", "roles": {"automation": "auto"}, "fallback": "none"}},
           "bindings": [{"id": "b", "roles": {}, "crews": [{"name": "Alpha", "credential": "crew-app"}]}]}
    values = {"auto": "v1", "crew-app-key": "v2"}
    dropped = ee_config._leave_out_merger_and_triager(doc, values)
    assert doc["bindings"][0]["crews"] == [] and values == {"auto": "v1"}
    assert sorted(dropped) == ["crew-app (a crew's: the added gateway makes its own crews)",
                               "crew-app-key (a crew's: the added gateway makes its own crews)"]


# ------------------------------------------------------- a move's crew ids (#311)

ALPHA_ID, TRIAGE_ID = "c_1a2b3c4d", "c_5e6f7a8b"


def _ids_file(tmp_path: Path, crews: dict) -> Path:
    return _write(tmp_path / "crew-ids.json", json.dumps({"version": 1, "crews": crews}))


def test_an_apply_with_crew_ids_makes_each_crew_with_its_id_and_a_second_apply_changes_nothing(gw, cfg, tmp_path):
    """Design move-carries-state, step 2: the crews keep their ids across a move, so their
    carried ledgers (slot crew-<id>) and their claims on the code host stay theirs."""
    ids = _ids_file(tmp_path, {"stand-calc": {"Alpha": ALPHA_ID, "Triage": TRIAGE_ID}})

    async def flow(call):
        body = {"path": str(cfg.path), "crew_ids_path": str(ids)}
        first = await call("POST", "/config/apply", body)
        second = await call("POST", "/config/apply", body)
        plain = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return first, second, plain

    first, second, plain = run(flow)
    assert first["applied"] is True and not _ops(first, "error"), first
    crews = {c["name"]: c for c in crew_store.list_crews("ee-probe", "calc", ee_config._scope(_key()))}
    assert crews["Alpha"]["id"] == ALPHA_ID and crews["Alpha"]["slot_key"] == f"crew-{ALPHA_ID}"
    assert crews["Triage"]["id"] == TRIAGE_ID and TRIAGE_ID in ee_triage.load()
    assert crews["Alpha"]["workspace"] == str(cfg.ws / ALPHA_ID)
    roles = json.loads(ee_creds.roles_path().read_text())
    assert roles["bindings"]["stand-calc"]["crews"] == {ALPHA_ID: "stand-crew-alpha", TRIAGE_ID: "stand-triager"}
    assert not _changes(second), _changes(second)
    assert not _changes(plain), _changes(plain)   # and without the ids file afterwards


def test_an_id_another_crew_holds_is_refused_and_nothing_is_applied(gw, cfg, tmp_path):
    crew_store.create_crew("ee-probe", "other", {"name": "Elsewhere"}, ee_config._scope(_key()), crew_id=ALPHA_ID)
    ids = _ids_file(tmp_path, {"stand-calc": {"Alpha": ALPHA_ID}})

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path), "crew_ids_path": str(ids)}, status=409)

    answer = run(flow)
    assert "crew_id_taken" in json.dumps(answer) and ALPHA_ID in json.dumps(answer)
    assert not ee_creds.roles_path().exists()            # nothing was applied
    assert crew_store.list_crews("ee-probe", "calc", ee_config._scope(_key())) == []


@pytest.mark.parametrize("bad", ["c_1A2B3C4D", "c_1234567", "crew-c_1a2b3c4d", "", 12, "c_1a2b3c4d\n"])
def test_an_id_of_another_shape_is_refused(gw, cfg, tmp_path, bad):
    ids = _ids_file(tmp_path, {"stand-calc": {"Alpha": bad}})

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path), "crew_ids_path": str(ids)}, status=400)

    assert "crew_id_invalid" in json.dumps(run(flow))
    assert not ee_creds.roles_path().exists()


def test_one_id_named_for_two_crews_is_refused(gw, cfg, tmp_path):
    ids = _ids_file(tmp_path, {"stand-calc": {"Alpha": ALPHA_ID, "Triage": ALPHA_ID}})

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path), "crew_ids_path": str(ids)}, status=400)

    assert "crew_id_invalid" in json.dumps(run(flow))
    assert not ee_creds.roles_path().exists()


def test_crew_ids_for_a_crew_the_config_does_not_have_are_refused(gw, cfg, tmp_path):
    ids = _ids_file(tmp_path, {"stand-calc": {"Bode": ALPHA_ID}})

    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path), "crew_ids_path": str(ids)}, status=400)

    assert "stand-calc/Bode" in json.dumps(run(flow))
    assert not ee_creds.roles_path().exists()


def test_a_crew_made_with_another_id_is_not_given_a_new_one_silently(gw, cfg, tmp_path):
    """A crew of that name already here with another id: the move would keep the wrong id."""
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        ids = _ids_file(tmp_path, {"stand-calc": {"Alpha": ALPHA_ID}})
        return await call("POST", "/config/apply", {"path": str(cfg.path), "crew_ids_path": str(ids)}, status=409)

    answer = run(flow)
    assert "crew_id_taken" in json.dumps(answer) and "stand-calc/Alpha exists here" in json.dumps(answer)
    assert _alpha()["id"] != ALPHA_ID


def test_an_apply_without_crew_ids_makes_new_ids_as_before(gw, cfg):
    async def flow(call):
        return await call("POST", "/config/apply", {"path": str(cfg.path)})

    assert run(flow)["applied"] is True
    assert _alpha()["id"] not in (ALPHA_ID, TRIAGE_ID)


# ------------------------------------------------------------------ #582: crews made and retired from the chat

BETA = """\
      - name: Beta
        account: new
        scope: "tier::1"
        model: auto
        paused: false
"""
BETA_TOKEN = "glpat-beta-0008"


def _with_beta(cfg, entry=BETA):
    _write(cfg.path, cfg.path.read_text().replace("    steps:\n", entry + "    steps:\n", 1), 0o644)


def _beta():
    return next(c for c in crew_store.list_crews("ee-probe", "calc", ee_config._scope(_key())) if c["name"] == "Beta")


def _logs_readable(monkeypatch):
    """The test gateway has no crew log folder, which the strict read takes for an unreadable
    log; these tests read the ledger through ``read_ledger`` (patched where they need items)."""
    monkeypatch.setattr(ee_config, "_log_readable", lambda *a: True)


def _fake_account(monkeypatch):
    """``accounts_create`` as "Add a crew" makes it: the crew's own account, mapped to it. On
    the fake forge the account is a pasted one (``beta-own``), so its removal only forgets it."""
    from kirocrew_ee.issue_radar.backend import ee_account_create

    asked = []

    def create(body):
        asked.append(body)

        def mapped(roles):
            roles["bindings"][body["binding"]]["crews"][body["crew"]] = "beta-own"

        ee_setup_routes._mutate(mapped)
        return {"ref": "beta-own"}

    monkeypatch.setattr(ee_account_create, "accounts_create", create)
    return asked


def test_a_new_crew_with_account_new_is_made_with_its_own_account(gw, cfg, monkeypatch):
    asked = _fake_account(monkeypatch)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/credentials/beta-own/secret", {"value": BETA_TOKEN})
        _with_beta(cfg)
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        text = await call("POST", "/config/plan", {"path": str(cfg.path)}, accept="text/plain")
        first = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        again = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return plan, text, first, again

    plan, text, first, again = run(flow)
    (row,) = [c for c in _changes(plan) if c["id"] == "stand-calc/Beta"]
    assert row["op"] == "create" and row["kind"] == "crew"
    for part in ("takes tier::1", "model auto", "starts working", "one more agent that wakes on its own",
                 "its own account is made with your token"):
        assert part in row["detail"], row["detail"]
    assert "one more agent that wakes on its own" in text
    # Nothing but the crew changes: no account row, which the door would refuse.
    assert [(c["op"], c["kind"]) for c in _changes(plan)] == [("create", "crew")]
    assert first["applied"] is True and not _ops(first, "error"), first
    beta = _beta()
    assert asked == [{"binding": "stand-calc", "crew": beta["id"]}]
    # The same record "Add a crew" makes: scope, model and workspace as on the page.
    assert beta["labels"] == ["tier::1"] and beta["workspace"] == str(cfg.ws / beta["id"])
    roles = json.loads(ee_creds.roles_path().read_text())
    assert roles["bindings"]["stand-calc"]["crews"][beta["id"]] == "beta-own"
    # A later plan keeps the account the crew was given: the file names none.
    assert not [c for c in _changes(again) if c["kind"] == "binding"], _changes(again)
    assert "stand-calc/Beta" not in {c["id"] for c in _ops(again, "create")}


def test_a_new_crew_on_github_names_the_one_apps_pass(gw, cfg, monkeypatch):
    monkeypatch.setattr(ee_config, "_forge_kind", lambda b, d=None: "github")
    b = SimpleNamespace(id="gh-calc")
    crew = ee_config.Crew(name="Beta", account_new=True, labels=["tier::1"], paused=True)
    key = provider.parse_repo_url("https://github.com/northwind-labs/calc")
    detail = ee_config._new_crew_detail(b, crew, key)
    assert "starts paused" in detail and "one more agent that wakes on its own" in detail
    assert "/apps/issue-radar-ee#/settings/repo?repo=github:github.com:northwind-labs/calc" in detail


@pytest.mark.parametrize("body, where", [
    ({"name": "Beta", "account": "mine"}, "crews[0].account"),
    ({"name": "Beta", "account": "new", "credential": "stand-crew-alpha"}, "crews[0]"),
    ({"name": "Beta", "retired": False}, "crews[0].retired"),
    ({"name": "Beta", "retired": True, "model": "auto"}, "crews[0]"),
])
def test_a_wrong_account_or_retired_key_is_a_config_error(body, where):
    p = ee_config._Problems()
    ee_config._parse_crew(p, "crews[0]", body)
    assert where in {i["path"] for i in p.items}, p.items


def test_retiring_a_crew_releases_its_claims_and_removes_its_own_account(gw, cfg, monkeypatch):
    _logs_readable(monkeypatch)
    from kirocrew_ee.issue_radar.backend import ee_remove

    _fake_account(monkeypatch)
    calls = []

    class Client:
        def remove_issue_label(self, owner, repo, number, label, **_kw):
            calls.append(("label", number, label, identity.current_role()))

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/credentials/beta-own/secret", {"value": BETA_TOKEN})
        _with_beta(cfg)
        await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        beta = _beta()
        items = {beta["id"]: [{"number": 7, "claim_comment_id": 701, "phase": "awaiting-ci", "pr_number": 3},
                              {"number": 8, "claim_comment_id": 801, "phase": "resolved"}]}
        monkeypatch.setattr(ee_remove.crew_store_ledger, "read_ledger",
                            lambda owner, repo, cid, root=None, **_kw: {"items": items.get(cid, [])})
        monkeypatch.setattr(provider, "client_for", lambda k: Client())
        monkeypatch.setattr(ee_remove, "_edit_claim_comment",
                            lambda key, number, comment, body: calls.append(("comment", number, comment, body)))
        _write(cfg.path, cfg.path.read_text().replace(BETA, "      - {name: Beta, retired: true}\n"), 0o644)
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        applied = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        again = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return beta, plan, applied, again

    beta, plan, applied, again = run(flow)
    (row,) = [c for c in _changes(plan) if c["id"] == "stand-calc/Beta"]
    assert (row["op"], row["fields"]) == ("update", ["retired"])
    assert row["detail"] == "retire: releases its claims on #7; removes its account beta-own"
    assert applied["applied"] is True and not _ops(applied, "error"), applied
    # The claim is released as the crew; the finished item is left alone.
    assert calls[0] == ("label", 7, "crew: in progress", identity.crew_role(beta["id"]))
    assert calls[1][:3] == ("comment", 7, 701) and len(calls) == 2
    rec = crew_store.read_crew("ee-probe", "calc", beta["id"], ee_config._scope(_key()))
    assert rec["retired_at"] and rec["enabled"] is False
    roles = json.loads(ee_creds.roles_path().read_text())
    assert beta["id"] not in roles["bindings"]["stand-calc"]["crews"]
    assert "beta-own" not in roles["credentials"]
    assert not [c for c in _changes(again) if c["id"] == "stand-calc/Beta"], _changes(again)


def test_retiring_a_crew_keeps_an_account_something_else_uses(gw, cfg, monkeypatch):
    _logs_readable(monkeypatch)
    from kirocrew_ee.issue_radar.backend import ee_account_manage, ee_remove

    removed = []
    monkeypatch.setattr(ee_account_manage, "account_remove", lambda ref, body: removed.append(ref))
    monkeypatch.setattr(ee_remove, "_release_claims", lambda *a: ([], []))

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        # The triage crew acts as the triager: its account is the triager's.
        _write(cfg.path, cfg.path.read_text().replace(
            "      - name: Triage\n        role: triager\n        prompt_file: factory/triage-prompt.md\n"
            "        scope: \"!tier::*\"\n", "      - {name: Triage, retired: true}\n"), 0o644)
        return await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    applied = run(flow)
    (row,) = [c for c in _changes(applied) if c["id"] == "stand-calc/Triage"]
    assert row["detail"] == "retire: holds no issue; keeps the account stand-triager: the triager, the merger, a code host role or another crew uses it"
    assert removed == []
    assert "stand-triager" in json.loads(ee_creds.roles_path().read_text())["credentials"]


def test_an_account_gitlab_refused_is_made_by_the_next_apply(gw, cfg, monkeypatch):
    """Review of !614: the crew stays when its account is refused; the same file makes it later."""
    from kirocrew_ee.issue_radar.backend import ee_account_create

    asked = _fake_account(monkeypatch)
    made = ee_account_create.accounts_create

    def refuse(body):
        raise ee_setup_routes.SetupError(403, "forbidden", "the code host refused the token")

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/credentials/beta-own/secret", {"value": BETA_TOKEN})
        _with_beta(cfg)
        monkeypatch.setattr(ee_account_create, "accounts_create", refuse)
        first = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        monkeypatch.setattr(ee_account_create, "accounts_create", made)
        second = await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        again = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return first, plan, second, again

    first, plan, second, again = run(flow)
    assert first["applied"] is False
    assert [c["error"] for c in _ops(first, "error")] == ["forbidden"]
    beta = _beta()
    rows = [c for c in _changes(plan) if c["id"] == "stand-calc/Beta"]
    # It stayed paused (the apply stopped before it ran), and its account is the line to make.
    assert [(c["op"], c.get("fields")) for c in rows] == [("update", ["paused"]), ("update", ["account"])]
    assert second["applied"] is True and asked == [{"binding": "stand-calc", "crew": beta["id"]}]
    assert json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]["crews"][beta["id"]] == "beta-own"
    assert not [c for c in _changes(again) if c["id"] == "stand-calc/Beta" and c.get("fields") == ["account"]]


def test_a_claim_not_released_leaves_the_crew_paused_and_live(gw, cfg, monkeypatch):
    """Review of !614: nothing is retired or removed while a claim is still held."""
    _logs_readable(monkeypatch)
    from kirocrew_ee.issue_radar.backend import ee_account_manage, ee_remove

    _fake_account(monkeypatch)
    removed = []
    monkeypatch.setattr(ee_account_manage, "account_remove", lambda ref, body: removed.append(ref))
    monkeypatch.setattr(ee_remove, "_release_claims",
                        lambda *a: ([], [{"crew": "x", "number": 7, "error": "ProviderCliError"}]))

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        await call("POST", "/credentials/beta-own/secret", {"value": BETA_TOKEN})
        _with_beta(cfg)
        await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})
        _write(cfg.path, cfg.path.read_text().replace(BETA, "      - {name: Beta, retired: true}\n"), 0o644)
        return await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    result = run(flow)
    (err,) = _ops(result, "error")
    assert result["applied"] is False
    assert err["error"] == "claims_not_released" and "#7" in err["detail"]
    beta = _beta()
    assert beta["retired_at"] is None and beta["enabled"] is False and removed == []
    assert json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]["crews"][beta["id"]] == "beta-own"


def test_a_retire_entry_kept_in_a_scoped_repository_applies_again(gw, cfg, monkeypatch):
    """Review of !614: a crew to retire is not checked as a new crew with an empty scope."""
    from kirocrew_ee.issue_radar.backend import ee_needs_you, ee_remove

    monkeypatch.setattr(ee_remove, "_release_claims", lambda *a: ([], []))
    monkeypatch.setattr(ee_needs_you, "scope_label", lambda bid: "factory")
    monkeypatch.setattr(crew_routes, "scope_outside_factory", lambda labels, label: "" if labels else "no scope")

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        _with_beta(cfg, "      - {name: Gone, retired: true}\n")
        return [await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False}) for _ in range(2)]

    for result in run(flow):
        assert result["applied"] is True and not _ops(result, "error"), result


def test_a_new_crew_without_paused_is_planned_as_it_is_applied():
    """Review of !614: no `paused` key means the crew starts working, and the row says so."""
    b = SimpleNamespace(id="gh-calc")
    key = provider.parse_repo_url("https://github.com/northwind-labs/calc")
    assert "starts working" in ee_config._new_crew_detail(b, ee_config.Crew(name="Beta"), key)
    assert "starts paused" in ee_config._new_crew_detail(b, ee_config.Crew(name="Beta", paused=True), key)


def test_a_new_crew_on_a_github_binding_is_made_without_an_account(gw, cfg, monkeypatch):
    """Review of !614: on GitHub the crew is made, no account is asked for, and the row links the pass."""
    from kirocrew_ee.issue_radar.backend import ee_account_create

    asked = []
    monkeypatch.setattr(ee_account_create, "accounts_create", lambda body: asked.append(body))

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        _with_beta(cfg)
        monkeypatch.setattr(ee_config, "_forge_kind", lambda b, d=None: "github")
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return plan, await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    plan, result = run(flow)
    assert result["applied"] is True and not _ops(result, "error"), result
    (row,) = [c for c in _ops(plan, "create") if c["id"] == "stand-calc/Beta"]
    assert "#/settings/repo?repo=github:" in row["detail"]
    assert asked == [] and _beta()["id"] not in json.loads(ee_creds.roles_path().read_text())["bindings"]["stand-calc"]["crews"]


def test_retiring_takes_the_crews_turns_away_before_any_claim_is_released(gw, cfg, monkeypatch):
    """Review of !614: the armed loop and trust grant go first; a held item not yet claimed is not named."""
    _logs_readable(monkeypatch)
    from kirocrew_ee.issue_radar.backend import crew_runtime, ee_remove

    order = []
    monkeypatch.setattr(ee_remove, "_release_claims", lambda *a: (order.append("release"), ([], []))[1])

    async def revoke(state, crew, reason=""):
        order.append(("revoke", crew["name"], reason))
        return True

    monkeypatch.setattr(crew_runtime, "revoke_crew_execution", revoke)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        alpha = _alpha()
        items = {alpha["id"]: [{"number": 5, "phase": "selected"}, {"number": 6, "phase": "implementing"}]}
        monkeypatch.setattr(ee_remove.crew_store_ledger, "read_ledger",
                            lambda owner, repo, cid, root=None, **_kw: {"items": items.get(cid, [])})
        text = cfg.path.read_text()
        start = text.index("      - name: Alpha\n")
        _write(cfg.path, text[:start] + "      - {name: Alpha, retired: true}\n" + text[text.index("    steps:\n"):],
               0o644)
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return plan, await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    plan, applied = run(flow)
    (row,) = [c for c in _changes(plan) if c["id"] == "stand-calc/Alpha"]
    assert row["detail"].startswith("retire: releases its claims on #6;"), row["detail"]
    assert applied["applied"] is True, applied
    assert order[:2] == [("revoke", "Alpha", "retired"), "release"], order


def test_retiring_a_crew_with_a_github_app_says_the_person_deletes_it(gw, cfg, monkeypatch):
    _logs_readable(monkeypatch)
    monkeypatch.setattr(ee_config, "_held", lambda *a: [])
    monkeypatch.setattr(ee_config, "_own_account", lambda roles, bid, cid: ("gh-beta", True))
    monkeypatch.setattr(ee_setup_routes, "_load", lambda: {"credentials": {"gh-beta": {"kind": "github-app"}}})
    detail = ee_config._retire_detail(_key(), None, SimpleNamespace(id="stand-calc"), {"id": "c_1"})
    assert detail == "retire: holds no issue; forgets its GitHub App gh-beta here; delete the App on GitHub yourself"


def test_retiring_a_crew_on_a_redmine_repository_is_refused_before_anything_changes(gw, cfg, monkeypatch):
    """Review of !614: as a repository's removal, a retire leaves Redmine's claims alone and changes nothing."""
    from kirocrew_ee.issue_radar.backend import ee_remove, redmine_tracker

    released = []
    monkeypatch.setattr(ee_remove, "_release_claims", lambda *a: released.append(a) or ([], []))

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        monkeypatch.setattr(redmine_tracker, "binding_for", lambda *a: {"url": "https://redmine.example"})
        text = cfg.path.read_text()
        start = text.index("      - name: Alpha\n")
        _write(cfg.path, text[:start] + "      - {name: Alpha, retired: true}\n" + text[text.index("    steps:\n"):],
               0o644)
        return await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    result = run(flow)
    assert result["applied"] is False
    assert [c["error"] for c in _ops(result, "error")] == ["tracker_not_supported"]
    assert released == [] and _alpha()["retired_at"] is None


def test_a_crew_whose_work_log_cannot_be_read_is_not_retired(gw, cfg, monkeypatch):
    """Review of !614: an unreadable log would read as "no claims"; retire stops before anything changes."""
    from kirocrew_ee.issue_radar.backend import crew_store_ledger, ee_account_manage, ee_remove

    removed, released = [], []
    monkeypatch.setattr(ee_account_manage, "account_remove", lambda ref, body: removed.append(ref))
    monkeypatch.setattr(ee_remove, "_release_claims", lambda *a: released.append(a) or ([], []))

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})

        def broken(*a, **k):
            raise OSError("the log cannot be read")

        monkeypatch.setattr(crew_store_ledger, "list_work_items_strict", broken)
        text = cfg.path.read_text()
        start = text.index("      - name: Alpha\n")
        _write(cfg.path, text[:start] + "      - {name: Alpha, retired: true}\n" + text[text.index("    steps:\n"):],
               0o644)
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return plan, await call("POST", "/config/apply", {"path": str(cfg.path), "verify": False})

    plan, result = run(flow)
    (row,) = [c for c in _changes(plan) if c["id"] == "stand-calc/Alpha"]
    assert "its work log cannot be read" in row["detail"]
    assert result["applied"] is False
    assert [c["error"] for c in _ops(result, "error")] == ["ledger_unreadable"]
    assert released == [] and removed == [] and _alpha()["retired_at"] is None
    assert _alpha()["enabled"] is True  # not even paused: the plan said nothing changes


def test_a_new_crew_on_a_code_host_the_file_adds_is_planned_by_that_kind(monkeypatch):
    """Review of !614: the row reads the kind from the file when the code host is not stored yet."""
    monkeypatch.setattr(ee_setup_routes, "_load", lambda: {"forges": {}})
    b = SimpleNamespace(id="gh-calc", forge="gh")
    key = provider.parse_repo_url("https://github.com/northwind-labs/calc")
    crew = ee_config.Crew(name="Beta", account_new=True)
    assert "#/settings/repo?repo=github:" in ee_config._new_crew_detail(
        b, crew, key, SimpleNamespace(forges={"gh": {"kind": "github"}}))
    assert "the code host is not known yet" in ee_config._new_crew_detail(b, crew, key, SimpleNamespace(forges={}))

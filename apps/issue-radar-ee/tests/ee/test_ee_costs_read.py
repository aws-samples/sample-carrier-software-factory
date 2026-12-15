"""#319: what the radar tells Factory Costs about the repositories it serves (ee_costs_read).

No token is written here: the read account is an ``env`` credential whose value each test
makes for itself.
"""

from __future__ import annotations

import secrets

import pytest

from kirocrew_ee.issue_radar.backend import ee_costs_read, ee_creds


def _store(tmp_path, *, automation=True):
    doc = ee_creds.empty_roles()
    doc["credentials"]["calc-auto"] = {"kind": "env", "name": "IR_EE_TEST_CALC_READ"}
    doc["forges"]["corp"] = {"kind": "gitlab", "host": "gitlab.corp.example", "via": "http://127.0.0.1:9000",
                             "roles": {}}
    doc["forges"]["gh"] = {"kind": "github", "host": "github.com", "roles": {}}
    doc["bindings"]["calc"] = {"forge": "corp", "project": "team/calc",
                               "roles": {"automation": "calc-auto"} if automation else {},
                               "crews": {"c_00000001": "calc-crew"}}
    doc["bindings"]["app"] = {"forge": "gh", "project": "org/app", "roles": {}, "crews": {}}
    path = tmp_path / "roles.json"
    ee_creds.save_roles(doc, path)
    return path


def test_each_repository_with_its_code_host_proxy_and_crews(tmp_path):
    path = _store(tmp_path)
    repos = {r["binding"]: r for r in ee_costs_read.repositories(path)}
    assert repos["calc"] == {"binding": "calc", "kind": "gitlab", "host": "gitlab.corp.example",
                             "base": "https://gitlab.corp.example", "project": "team/calc",
                             "via": "http://127.0.0.1:9000", "crews": ["c_00000001"], "sessions": [],
                             "bots": [], "reason": ""}
    assert repos["app"]["kind"] == "github" and repos["app"]["base"] == "https://github.com"
    # No read account of the radar for it: the radar's reason, never another repository's token.
    assert repos["app"]["reason"].startswith("This gateway has no app account for org/app: Factory Costs")
    assert repos["app"]["fix"] == "/apps/issue-radar-ee?setup=app-account&repo=org/app"
    assert ee_costs_read.problem(path) == ""


def test_the_token_is_the_radars_read_account_held_to_its_host(tmp_path, monkeypatch):
    path = _store(tmp_path)
    value = secrets.token_hex(8)
    monkeypatch.setenv("IR_EE_TEST_CALC_READ", value)
    assert ee_costs_read.read_token("calc", path) == value
    with pytest.raises(ee_creds.CredentialError) as exc:
        ee_costs_read.read_token("app", path)
    assert value not in exc.value.message
    with pytest.raises(ee_creds.CredentialError):
        ee_costs_read.read_token("nope", path)


def test_a_store_that_cannot_be_read_lists_nothing_and_says_why(tmp_path):
    path = tmp_path / "roles.json"
    path.write_text("{not json")
    assert ee_costs_read.repositories(path) == []
    assert ee_costs_read.problem(path)


def test_547_each_repository_names_its_design_chats(tmp_path, monkeypatch):
    """#547: the design record's chat and the chats it replaced are the binding's design chats;
    Factory Costs counts their runs for that repository. A record of another binding, a file
    that is no record and a session key of the wrong shape add nothing."""
    import json

    from kirocrew_ee.issue_radar.backend import ee_design, ee_steps

    monkeypatch.setattr(ee_steps, "_data_dir", lambda: tmp_path / "data")
    path = _store(tmp_path)
    ee_design._write_record({"id": "d1", "binding": "calc", "number": 12, "session": "chat-7",
                             "replaced": ["chat-3", "bad key!"]})
    ee_design._write_record({"id": "d2", "binding": "calc", "number": 13, "session": None})
    ee_design._write_record({"id": "d3", "binding": "app", "number": 2, "session": "chat-9"})
    (tmp_path / "data" / "designs" / "calc" / "notes.json").write_text(json.dumps({"session": "chat-x"}))
    (tmp_path / "data" / "designs" / "calc" / "14.json").write_text("{not json")
    repos = {r["binding"]: r for r in ee_costs_read.repositories(path)}
    assert repos["calc"]["sessions"] == ["chat-3", "chat-7"]
    assert repos["app"]["sessions"] == ["chat-9"]
    assert ee_costs_read.design_sessions("none") == []


def test_each_repository_names_its_machine_accounts_as_verify_read_them(tmp_path, monkeypatch):
    """#548: the logins verify recorded for the binding's automation, triager, merger and crews;
    never the operator's, and nothing for a role whose login was never read."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    path = _store(tmp_path)
    doc = ee_creds.load_roles(path)
    for ref in ("calc-tri", "calc-merge", "calc-op"):
        doc["credentials"][ref] = {"kind": "env", "name": "IR_EE_TEST_UNUSED"}
    doc["bindings"]["calc"]["roles"].update(triager="calc-tri", merger="calc-merge", operator="calc-op")
    doc["credentials"]["calc-crew"] = {"kind": "env", "name": "IR_EE_TEST_UNUSED"}
    ee_creds.save_roles(doc, path)
    monkeypatch.setattr(ee_merger, "_ref_logins", lambda host: {
        "calc-auto": "acme-automation", "calc-tri": "Acme-Triager", "calc-merge": "acme-merger",
        "calc-crew": "acme-crew-andromeda", "calc-op": "maria.keller"} if host == "gitlab.corp.example" else {})
    # A crew retired since: the merger read its login before (own-logins.json, hosts).
    monkeypatch.setattr(ee_merger, "past_logins", lambda: {"gitlab.corp.example": ["acme-crew-retired"]})
    repos = {r["binding"]: r for r in ee_costs_read.repositories(path)}
    assert repos["calc"]["bots"] == sorted(["acme-automation", "Acme-Triager", "acme-merger", "acme-crew-andromeda",
                                            "acme-crew-retired"])
    assert repos["app"]["bots"] == []

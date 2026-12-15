"""Accounts, task A1: ``accounts.json``, what is known about each account besides
its credential (who made it, the code host's token ID, the last check).

The forge is the fake of ``test_ee_setup_routes`` (``gitlab.stand.test``), with
``scopes`` in the answer of ``GET /personal_access_tokens/self`` and the bot's
membership added here.
"""

from __future__ import annotations

import json
import logging
import stat
import sys
import urllib.error

import pytest

from kirocrew_ee.issue_radar.backend import ee_account_record, ee_setup_routes

from . import test_ee_setup_routes as base
from .test_ee_setup_routes import BOTS, EXPIRES, FORGE, HOST, PATHS, SECRETS, _setup_stand, gw, run  # noqa: F401

BOT = "glpat-gbot-0009"


@pytest.fixture
def forge(gw, monkeypatch):  # noqa: F811 - gw is a fixture
    """The fake forge plus what A1 reads: the token's scopes and a bot's role."""
    monkeypatch.setitem(FORGE, BOT, ("group_7_bot_ab12", 9, 30))
    monkeypatch.setitem(BOTS, BOT, ("group_7_bot_ab12", "ee-crew-alpha"))
    monkeypatch.setitem(PATHS, "groups/7", "northwind")
    monkeypatch.setattr(base, "SECRETS", (*SECRETS, BOT))
    real = ee_setup_routes._http_get
    state = {"down": False, "revoked": set(), "urls": []}

    def http_get(url, headers):
        token = headers.get("PRIVATE-TOKEN", "")
        state["urls"].append(url)
        if state["down"]:
            raise urllib.error.URLError("unreachable")
        if token in state["revoked"]:
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        if url.endswith("/personal_access_tokens/self") and token in FORGE:
            scopes = ["api", "write_repository"] if token in BOTS else ["api"]
            return 200, {}, json.dumps({"id": 77, "expires_at": EXPIRES.get(token, "2027-01-01"),
                                        "scopes": scopes}).encode()
        if url.endswith("/groups/7/members/9") and token == BOT:
            return 200, {}, json.dumps({"id": 9, "access_level": 30}).encode()
        return real(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    return state


def _file() -> str:
    return ee_account_record.path().read_text(encoding="utf-8")


def test_a_successful_check_is_stored_with_what_was_read(forge, caplog):
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        await _setup_stand(call, crew_token=BOT)
        return (await call("POST", "/credentials/stand-crew-alpha/verify", {"forge": "stand"}),
                await call("POST", "/credentials/stand-operator/verify", {"forge": "stand"}))

    bot, person = run(flow)
    # verify's own answer keeps its shape
    assert set(bot) == {"ref", "forge", "login", "name", "kind", "expires_at"}
    entry = ee_account_record.get("stand-crew-alpha")
    check = entry["check"]
    assert check.pop("at")
    assert check == {"ok": True, "host": HOST, "login": "group_7_bot_ab12", "name": "ee-crew-alpha",
                     "kind": "group-token", "scope": "group", "scoped_to": "northwind",
                     "expires_at": "2027-01-01", "scopes": ["api", "write_repository"], "access": "Developer"}
    assert entry["created_by"] == "person" and entry["created_at"]  # typed on the page
    own = ee_account_record.get("stand-operator")["check"]
    assert (own["ok"], own["login"], own["kind"], own["scope"], own["scopes"]) == (True, "ee-operator", "pat", "user", ["api"])
    assert "access" not in own and "scoped_to" not in own  # a person's role differs by project
    # 0600, next to roles.json, and no token in it, in the logs or anywhere in its bytes
    path = ee_account_record.path()
    assert path.parent == forge_dir() and stat.S_IMODE(path.stat().st_mode) == 0o600
    raw = path.read_bytes()
    assert not [s for s in base.SECRETS if s.encode() in raw]
    assert not [s for s in base.SECRETS if s in caplog.text]


def forge_dir():
    from kirocrew_ee.issue_radar.backend import ee_creds

    return ee_creds.roles_path().parent


def test_a_failed_check_is_stored_and_keeps_which_account_it_was(forge, caplog):
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        await _setup_stand(call, crew_token=BOT)
        await call("POST", "/credentials/stand-crew-alpha/verify", {"forge": "stand"})
        forge["revoked"].add(BOT)
        refused = await call("POST", "/credentials/stand-crew-alpha/verify", {"forge": "stand"}, status=400)
        first = ee_account_record.get("stand-crew-alpha")["check"]
        forge["revoked"].clear()
        forge["down"] = True
        down = await call("POST", "/credentials/stand-crew-alpha/verify", {"forge": "stand"}, status=502)
        second = ee_account_record.get("stand-crew-alpha")["check"]
        # an account that was never checked successfully: the failure is all there is
        await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"}, status=502)
        return refused, first, down, second

    refused, first, down, second = run(flow)
    assert refused["error"] == "credential_rejected" and down["error"] == "forge_error"
    assert (first["ok"], first["code"]) == (False, "credential_rejected")
    assert (first["login"], first["name"], first["kind"], first["scoped_to"], first["expires_at"], first["access"]) == (
        "group_7_bot_ab12", "ee-crew-alpha", "group-token", "northwind", "2027-01-01", "Developer")
    assert (second["ok"], second["code"], second["name"]) == (False, "forge_error", "ee-crew-alpha")
    merger = ee_account_record.get("stand-merger")["check"]
    assert merger.pop("at") and merger == {"ok": False, "host": HOST, "code": "forge_error"}
    assert not [s for s in base.SECRETS if s in _file() or s in caplog.text]


def test_a_check_against_the_wrong_address_says_nothing_about_the_account(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import gitlab_client

    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, "other.test"}))

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": "other.test"})
        await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})
        before = ee_account_record.get("stand-merger")
        await call("POST", "/credentials/stand-merger/verify", {"forge": "other"}, status=400)
        return before

    before = run(flow)
    assert ee_account_record.get("stand-merger") == before and before["check"]["ok"] is True


def test_a_secret_change_a_source_change_and_a_delete_clear_the_record(forge):
    async def flow(call):
        await _setup_stand(call)
        seen = []
        for ref in ("stand-merger", "stand-triager"):
            await call("POST", f"/credentials/{ref}/verify", {"forge": "stand"})
        ee_account_record.record_created("stand-merger", token_id=4711)
        seen.append(dict(ee_account_record.get("stand-merger")))
        # another secret under the same reference: the old check and token ID are gone
        await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-twin-0007"})
        seen.append(dict(ee_account_record.get("stand-merger")))
        # another source for the reference
        await call("PUT", "/credentials/stand-triager", {"kind": "env", "name": "EE_TRIAGER_TOKEN"})
        seen.append(dict(ee_account_record.get("stand-triager")))
        # a credential nothing uses, checked, then deleted
        await call("POST", "/credentials/spare/secret", {"value": "glpat-boss-0006", "forge": "stand"})
        await call("POST", "/credentials/spare/verify", {"forge": "stand"})
        seen.append(dict(ee_account_record.get("spare")))
        await call("DELETE", "/credentials/spare")
        seen.append(dict(ee_account_record.get("spare")))
        return seen

    made, retyped, moved, spare, deleted = run(flow)
    assert (made["created_by"], made["token_id"], made["check"]["ok"]) == ("app", 4711, True)
    # who made it and the check go with the old secret; what the account is used as is not about the secret
    assert set(retyped) == {"created_by", "created_at", "use"} and retyped["created_by"] == "person"
    assert retyped["use"]["role"] == "merger"
    assert set(moved) == {"use"} and moved["use"]["role"] == "triager"
    assert spare["check"]["login"] == "ee-crew-boss"
    assert deleted == {}


def test_record_created_keeps_the_check_and_refuses_what_is_not_an_id(forge):
    ee_account_record.record_check("r", host=HOST, ok=True, facts={"login": "ee-merger", "secret": "glpat-mrg-0005"})
    ee_account_record.record_created("r", token_id=12, created_at="2026-11-11T13:02:00+00:00")
    entry = ee_account_record.get("r")
    assert entry["check"]["login"] == "ee-merger" and "secret" not in entry["check"]  # known facts only
    assert (entry["created_by"], entry["token_id"], entry["created_at"]) == ("app", 12, "2026-11-11T13:02:00+00:00")
    ee_account_record.record_created("r", created_by="person")  # replaced by hand: no token ID any more
    assert "token_id" not in ee_account_record.get("r")
    for bad in ({"created_by": "crew"}, {"token_id": "glpat-mrg-0005"}, {"token_id": True}):
        with pytest.raises(ValueError):
            ee_account_record.record_created("r", **bad)
    assert "glpat-mrg-0005" not in _file()


def test_a_damaged_file_is_moved_aside_and_never_fails_verify(forge, monkeypatch, caplog):
    async def flow(call):
        await _setup_stand(call)
        ee_account_record.path().write_text("{not json")
        assert ee_account_record.read() == {}
        ok = await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})
        assert ee_account_record.get("stand-merger")["check"]["ok"] is True
        # what was there is kept for the person to look at, not written over
        aside = ee_account_record.path().with_name("accounts.json.damaged")
        assert aside.read_text() == "{not json" and stat.S_IMODE(aside.stat().st_mode) == 0o600
        # the record cannot be written: verify still answers, and says so in the log without a secret
        monkeypatch.setattr(ee_account_record, "_write", lambda refs: (_ for _ in ()).throw(OSError("disk full")))
        return ok, await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})

    first, second = run(flow)
    assert first == second
    assert "could not record the check of stand-merger" in caplog.text
    assert not [s for s in base.SECRETS if s in caplog.text]


def test_a_check_that_was_running_while_the_secret_changed_is_not_kept(forge, monkeypatch):
    real = ee_setup_routes._read_account
    during: list = []

    def read_account(ref, *args):
        out = real(ref, *args)
        for change in during:
            change()
        return out

    monkeypatch.setattr(ee_setup_routes, "_read_account", read_account)

    async def flow(call):
        await _setup_stand(call)
        # the merger's secret is replaced while its check is on its way back
        during.append(lambda: ee_setup_routes.store_secret("stand-merger", {"value": "glpat-twin-0007"}))
        await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})
        replaced = dict(ee_account_record.get("stand-merger"))
        # a credential deleted during its check leaves no entry behind
        await call("POST", "/credentials/spare/secret", {"value": "glpat-boss-0006", "forge": "stand"})
        during[:] = [lambda: ee_setup_routes.delete_credential("spare")]
        await call("POST", "/credentials/spare/verify", {"forge": "stand"})
        during.clear()
        await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})
        return replaced

    replaced = run(flow)
    assert "check" not in replaced and replaced["created_by"] == "person"
    assert ee_account_record.get("spare") == {}
    assert ee_account_record.get("stand-merger")["check"]["ok"] is True  # the next check is kept as usual


def test_a_code_host_that_sends_the_token_back_does_not_get_it_stored_or_answered(forge, monkeypatch):
    real = ee_setup_routes._http_get
    token = "glpat-mrg-0005"

    def http_get(url, headers):
        status, resp_headers, body = real(url, headers)
        data = json.loads(body)
        if url.endswith("/api/v4/user"):
            data.update(name=f"hello {token}", username={"not": "text"})
        if url.endswith("/personal_access_tokens/self"):
            data.update(scopes=["api", token, 7, "x" * 300], expires_at=["2027-01-01"])
        return status, resp_headers, json.dumps(data).encode()

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call)
        return await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})  # call() fails on a secret

    who = run(flow)
    assert who["name"] is None
    check = ee_account_record.get("stand-merger")["check"]
    assert check.pop("at") and check == {"ok": True, "host": HOST, "kind": "pat", "scope": "user"}
    assert token not in _file()


def test_a_classic_github_token_is_recorded_with_its_scopes(gw, monkeypatch):  # noqa: F811
    pat = "ghp_person_0001"
    monkeypatch.setattr(base, "SECRETS", (*SECRETS, pat))

    def http_get(url, headers):
        assert url == "https://api.github.com/user" and headers["Authorization"] == f"Bearer {pat}"
        return 200, {"x-oauth-scopes": "repo, read:org", "github-authentication-token-expiration": "2027-08-01 00:00:00 UTC"}, \
            json.dumps({"login": "maria-keller", "name": "Maria Keller"}).encode()

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("POST", "/credentials/gh-you/secret", {"value": pat, "forge": "gh"})
        return await call("POST", "/credentials/gh-you/verify", {"forge": "gh"})

    run(flow)
    check = ee_account_record.get("gh-you")["check"]
    assert (check["login"], check["kind"], check["scope"], check["scopes"], check["expires_at"]) == (
        "maria-keller", "pat", "user", ["repo", "read:org"], "2027-08-01 00:00:00 UTC")
    assert pat not in _file()


def test_export_and_the_bundle_do_not_carry_the_record(forge, tmp_path):
    from .test_ee_config import run as run_cfg

    async def flow(call):
        before = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})
        ee_account_record.record_created("stand-merger", token_id=4711)
        assert ee_account_record.get("stand-merger")["check"]["ok"] is True
        after = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        bundle = tmp_path / "out" / "bundle.yaml"
        bundle.parent.mkdir()
        await call("POST", "/config/export-bundle", {"path": str(bundle)})
        return before, after, bundle.read_text()

    run(lambda call: _setup_stand(call))
    before, after, bundle = run_cfg(flow)
    assert before == after
    assert "4711" not in bundle and "created_by" not in bundle and "accounts.json" not in bundle


def test_a_github_app_is_recorded_with_its_owner_and_a_refusal_with_its_cause(gw, monkeypatch):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_creds

    from .test_ee_setup_routes import _rsa_pem

    answer = [(201, json.dumps({"token": "ghs_installation_0001", "expires_at": "2026-11-11T15:00:00Z",
                                "permissions": {"issues": "write"}, "repository_selection": "selected"}).encode())]
    monkeypatch.setattr(ee_creds, "_http_post", lambda url, headers: answer[0])
    monkeypatch.setattr(ee_creds, "_MEM_CACHE", {})

    def http_get(url, headers):
        assert url == "https://api.github.com/app" and "ghs_" not in json.dumps(headers)  # the App's own JWT
        return 200, {}, json.dumps({"slug": "northwind-ee-merger", "name": "Northwind EE merger",
                                    "owner": {"login": "northwind-labs"}}).encode()

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await call("PUT", "/forges/gh", {"kind": "github"})
        await call("POST", "/credentials/gh-merger-key/secret", {"value": _rsa_pem()})
        await call("PUT", "/credentials/gh-merger", {"kind": "github-app", "app_id": 12, "installation_id": 34,
                                                     "private_key": "gh-merger-key"})
        await call("POST", "/credentials/gh-merger/verify", {"forge": "gh"})
        good = ee_account_record.get("gh-merger")["check"]
        answer[0] = (404, b'{"message": "no"}')
        monkeypatch.setattr(ee_creds, "_MEM_CACHE", {})
        (ee_creds._cache_dir() / "gh-merger.json").unlink(missing_ok=True)
        await call("POST", "/credentials/gh-merger/verify", {"forge": "gh"}, status=400)
        return good, ee_account_record.get("gh-merger")["check"]

    good, bad = run(flow)
    assert (good["ok"], good["login"], good["kind"], good["scope"], good["scoped_to"]) == (
        True, "northwind-ee-merger[bot]", "github-app", "app", "northwind-labs")
    assert (bad["ok"], bad["code"], bad["login"], bad["scoped_to"]) == (
        False, "app_not_installed", "northwind-ee-merger[bot]", "northwind-labs")
    assert "ghs_installation_0001" not in _file() and "PRIVATE KEY" not in _file()


def test_a_token_sent_back_in_a_path_or_a_date_is_kept_nowhere(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_connect

    real = ee_setup_routes._http_get

    def http_get(url, headers):
        status, resp_headers, body = real(url, headers)
        data = json.loads(body)
        if url.endswith("/groups/7"):
            data["full_path"] = f"northwind/{BOT}"
        if url.endswith("/personal_access_tokens/self"):
            data["expires_at"] = f"2027-01-01 {BOT}"
        return status, resp_headers, json.dumps(data).encode()

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call, crew_token=BOT)
        return await call("POST", "/credentials/stand-crew-alpha/verify", {"forge": "stand"})  # call() fails on a secret

    who = run(flow)
    assert who["expires_at"] is None and who["login"] == "group_7_bot_ab12"
    check = ee_account_record.get("stand-crew-alpha")["check"]
    assert "scoped_to" not in check and "expires_at" not in check and check["scope"] == "group"
    assert BOT not in _file() and BOT not in ee_connect._scopes_path().read_text()
    assert "scoped_to" not in ee_connect._read_scopes()["stand-crew-alpha"]


def test_a_crew_name_is_kept_short_like_every_other_text(forge):
    ee_account_record.record_use("r", {"role": "crew", "crew": {"id": "c_1", "name": "x" * 5000}, "host": HOST})
    ee_account_record.record_use("q", {"role": "crew", "crew": {"id": "c_2", "name": "Alpha"}, "host": HOST})
    assert ee_account_record.get("r")["use"]["crew"] == {"id": "c_1", "name": "c_1"}
    assert ee_account_record.get("q")["use"]["crew"] == {"id": "c_2", "name": "Alpha"}
    assert len(_file()) < 2000


def test_the_record_is_dropped_even_when_another_forget_fails(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_connect

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/stand-merger/verify", {"forge": "stand"})
        monkeypatch.setattr(ee_connect, "forget_scope", lambda ref: (_ for _ in ()).throw(OSError("disk")))
        await call("POST", "/credentials/stand-merger/secret", {"value": "glpat-twin-0007"})

    run(flow)
    assert "check" not in ee_account_record.get("stand-merger")

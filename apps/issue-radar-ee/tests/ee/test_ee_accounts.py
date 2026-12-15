"""Accounts, task A2: ``GET /accounts`` and ``POST /accounts/check``.

The list fixtures reproduce the approved mockup views D1 ("all fine": eleven
accounts on two code hosts) and D2 ("needs attention": the merger's token
rejected, crew Alpha's expiring in nine days, the account of the deleted crew
Beta unused). The check tests run against the fake forge of
``test_ee_account_record``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import (
    ee_account_record,
    ee_accounts,
    ee_creds,
    ee_repo_state,
    ee_setup_routes,
    gitlab_client,
)

from . import test_ee_setup_routes as base
from .test_ee_account_record import BOT, forge  # noqa: F401 - forge is a fixture
from .test_ee_setup_routes import HOST, _setup_stand, gw, run  # noqa: F401 - gw is a fixture

GL, GH = "gitlab.example.com", "github.com"
SF, MA, WC = "northwind/storefront", "northwind/mobile-api", "northwind-labs/web-checkout"
TODAY = datetime(2026, 11, 11, tzinfo=timezone.utc).timestamp()  # the mockup's "today"
CHECKED = "2026-11-11T13:02:00+00:00"


class Northwind:
    """The mockup's gateway, written straight to ``roles.json`` and ``accounts.json``."""

    def __init__(self, tmp_path, monkeypatch):
        self.dir = tmp_path / "s"
        self.dir.mkdir()
        self.crews = {SF: [{"id": "c_alpha", "name": "Alpha"}], MA: [{"id": "c_gamma", "name": "Gamma"}],
                      WC: [{"id": "c_epsilon", "name": "Epsilon"}]}
        monkeypatch.setattr(ee_repo_state, "_crews",
                            lambda entry: self.crews.get(f"{entry['owner']}/{entry['repo']}", []))
        monkeypatch.setattr(ee_setup_routes, "_now", lambda: TODAY)
        # The checks are recorded on the mockup's day too (#297): with the real clock, a cache stamp
        # of the mockup's day is older than every check from 2026-11-22 on, and the list ignores it.
        monkeypatch.setattr(ee_account_record, "_now", lambda: CHECKED)
        monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, GL}))
        creds: dict[str, dict] = {}
        for ref in ("gl-you", "gl-automation", "gl-triager", "gl-crew-alpha", "gl-crew-gamma", "gh-you",
                    "gh-automation-key", "gh-triager-key", "gh-crew-epsilon-key"):
            creds[ref] = self.file(ref)
        creds["gl-merger"] = {"kind": "crew-vault", "name": "IR_EE_GL_MERGER"}
        creds["gh-merger-key"] = {"kind": "crew-vault", "name": "IR_EE_GH_MERGER_KEY"}
        for n, who in enumerate(("automation", "triager", "merger", "crew-epsilon"), 1):
            creds[f"gh-{who}"] = {"kind": "github-app", "app_id": 100 + n, "installation_id": 200 + n,
                                  "private_key": f"gh-{who}-key"}
        self.roles = {
            "version": 1, "secret_dirs": [str(self.dir)], "credentials": creds,
            "forges": {
                "gl": {"kind": "gitlab", "host": GL, "fallback": "none",
                       "roles": {"operator": "gl-you", "automation": "gl-automation", "triager": "gl-triager",
                                 "merger": "gl-merger"}},
                "gh": {"kind": "github", "host": GH, "fallback": "none",
                       "roles": {"operator": "gh-you", "automation": "gh-automation", "triager": "gh-triager",
                                 "merger": "gh-merger"}}},
            "bindings": {
                # storefront was connected first: it is listed first, as in the mockup
                "storefront": {"forge": "gl", "project": SF, "roles": {}, "crews": {"c_alpha": "gl-crew-alpha"},
                               "created_at": "2026-11-03T09:00:00+00:00"},
                "mobile-api": {"forge": "gl", "project": MA, "roles": {}, "crews": {"c_gamma": "gl-crew-gamma"},
                               "created_at": "2026-11-05T16:30:00+00:00"},
                "web-checkout": {"forge": "gh", "project": WC, "roles": {}, "crews": {"c_epsilon": "gh-crew-epsilon"}}},
        }
        self.save()
        self.checked("gl-you", GL, login="maria.keller", name="Maria Keller", kind="pat", scope="user",
                     expires_at="2027-02-03", scopes=["api"])
        for who in ("automation", "triager", "merger"):
            self.checked(f"gl-{who}", GL, login=f"group_7_bot_{who}", name=f"ee-{who}", kind="group-token",
                         scope="group", scoped_to="northwind", expires_at="2027-11-11", access="Developer",
                         scopes=["api"], by="app")
        for who, pid, path in (("alpha", 11, SF), ("gamma", 12, MA)):
            self.checked(f"gl-crew-{who}", GL, login=f"project_{pid}_bot_{who}", name=f"ee-crew-{who}",
                         kind="project-token", scope="project", scoped_to=path, expires_at="2027-11-11",
                         access="Developer", scopes=["api", "write_repository"], by="app")
        self.checked("gh-you", GH, login="maria-keller", kind="pat", scope="user",
                     expires_at="2027-08-01 00:00:00 UTC", scopes=["repo"])
        for who in ("automation", "triager", "merger", "crew-epsilon"):
            self.checked(f"gh-{who}", GH, login=f"northwind-ee-{who}[bot]", name=f"northwind-ee-{who}",
                         kind="github-app", scope="app", scoped_to="northwind-labs", by="app")

    def file(self, ref):
        (self.dir / ref).write_text(f"glpat-secret-of-{ref}")
        os.chmod(self.dir / ref, 0o600)
        return {"kind": "file", "path": str(self.dir / ref)}

    def save(self):
        ee_creds.save_roles(self.roles)

    def checked(self, ref, host, *, by="person", **facts):
        ee_account_record.record_check(ref, host=host, ok=True, facts=facts)
        ee_account_record.record_created(ref, created_by=by, created_at="2026-11-11T13:00:00+00:00")


@pytest.fixture
def northwind(gw, tmp_path, monkeypatch):  # noqa: F811
    return Northwind(tmp_path, monkeypatch)


def _shown(row):
    """A row as the page shows it: account, signs in as, kind and where, used by, expires, state, vault."""
    who = "You" if row["role"] == "operator" else f"Crew {row['crew']['name']}" if row["role"] == "crew" else row["role"]
    name = row["name"] if row["kind"] in ("group-token", "project-token") else row["login"]
    return (row["host"], who, name, row["kind"], row.get("scoped_to"), [u["project"] for u in row["used_by"]],
            "renews" if row["renews"] else row["expires_at"], row["state"], row["storage"] == "vault")


BOTH = [SF, MA]
D1 = [
    (GH, "You", "maria-keller", "pat", None, [WC], "2027-08-01 00:00:00 UTC", "working", False),
    (GH, "automation", "northwind-ee-automation[bot]", "github-app", "northwind-labs", [WC], "renews", "working", False),
    (GH, "triager", "northwind-ee-triager[bot]", "github-app", "northwind-labs", [WC], "renews", "working", False),
    (GH, "merger", "northwind-ee-merger[bot]", "github-app", "northwind-labs", [WC], "renews", "working", True),
    (GH, "Crew Epsilon", "northwind-ee-crew-epsilon[bot]", "github-app", "northwind-labs", [WC], "renews", "working", False),
    (GL, "You", "maria.keller", "pat", None, BOTH, "2027-02-03", "working", False),
    (GL, "automation", "ee-automation", "group-token", "northwind", BOTH, "2027-11-11", "working", False),
    (GL, "triager", "ee-triager", "group-token", "northwind", BOTH, "2027-11-11", "working", False),
    (GL, "merger", "ee-merger", "group-token", "northwind", BOTH, "2027-11-11", "working", True),
    (GL, "Crew Alpha", "ee-crew-alpha", "project-token", SF, [SF], "2027-11-11", "working", False),
    (GL, "Crew Gamma", "ee-crew-gamma", "project-token", MA, [MA], "2027-11-11", "working", False),
]


def _no_forge(monkeypatch):
    """GET /accounts asks no code host and reads no secret."""
    def never(*_a, **_kw):
        raise AssertionError("GET /accounts must not call a code host or read a secret")

    for mod, name in ((ee_setup_routes, "_http_get"), (gitlab_client, "_glab_api"), (ee_creds, "open_no_redirect"),
                      (ee_creds, "token")):
        monkeypatch.setattr(mod, name, never)


def test_view_d1_eleven_accounts_all_working(northwind, monkeypatch):
    _no_forge(monkeypatch)
    out = run(lambda call: call("GET", "/accounts"))
    rows = out["accounts"]
    assert [_shown(r) for r in rows] == D1
    assert out["counts"] == {"total": 11, "working": 11, "expiring": 0, "expired": 0, "rejected": 0, "unused": 0}
    by = {r["ref"]: r for r in rows}
    # one row in full: every field of the contract
    assert by["gl-crew-alpha"] == {
        "ref": "gl-crew-alpha", "role": "crew", "crew": {"id": "c_alpha", "name": "Alpha"}, "forge": "gl", "host": GL,
        "kind": "project-token", "scoped_to": SF, "login": "project_11_bot_alpha", "name": "ee-crew-alpha",
        "used_by": [{"binding": "storefront", "project": SF, "as": "crew Alpha"}],
        "expires_at": "2027-11-11", "renews": False, "days_left": 365, "state": "working", "storage": "file",
        "created_by": "app", "created_at": "2026-11-11T13:00:00+00:00", "access": "Developer",
        "scopes": ["api", "write_repository"], "last_check": by["gl-crew-alpha"]["last_check"],
        "actions": ["check", "renew", "replace", "remove"]}
    assert set(by["gl-crew-alpha"]["last_check"]) == {"at", "ok"} and by["gl-crew-alpha"]["last_check"]["ok"] is True
    assert by["gl-merger"]["used_by"] == [{"binding": "storefront", "project": SF, "as": "merger"},
                                          {"binding": "mobile-api", "project": MA, "as": "merger"}]
    # actions by kind: the person's token, a GitLab bot token, a GitHub App
    assert by["gl-you"]["actions"] == by["gh-you"]["actions"] == ["check", "replace"]
    assert by["gl-merger"]["actions"] == ["check", "renew", "replace", "remove"]
    assert by["gh-merger"]["actions"] == by["gh-crew-epsilon"]["actions"] == ["check", "replace", "remove"]
    assert (by["gl-you"]["created_by"], by["gh-merger"]["storage"], by["gh-automation"]["storage"]) == ("person", "vault", "file")
    assert "days_left" not in by["gh-merger"] and by["gh-merger"]["expires_at"] is None
    # an App's private key is not an account of its own, and no row carries a secret
    assert not [r for r in by if r.endswith("-key")]
    assert "glpat-secret-of" not in json.dumps(out)


def test_view_d2_rejected_expiring_and_unused(northwind, monkeypatch):
    nw = northwind
    # crew Beta had an account on storefront ...
    nw.crews[SF].append({"id": "c_beta", "name": "Beta"})
    nw.roles["credentials"]["gl-crew-beta"] = nw.file("gl-crew-beta")
    nw.roles["bindings"]["storefront"]["crews"]["c_beta"] = "gl-crew-beta"
    nw.save()
    nw.checked("gl-crew-beta", GL, login="project_11_bot_beta", name="ee-crew-beta", kind="project-token",
               scope="project", scoped_to=SF, expires_at="2027-11-11", by="app")
    ee_setup_routes._mutate(lambda roles: None)  # any save of the role store notes what the accounts are used as
    _no_forge(monkeypatch)
    first = run(lambda call: call("GET", "/accounts"))
    assert first["counts"]["total"] == 12 and first["counts"]["working"] == 12
    # ... then the crew was deleted, the merger's token was revoked on GitLab, and Alpha's token is nine days from its end
    nw.crews[SF].pop()
    del nw.roles["bindings"]["storefront"]["crews"]["c_beta"]
    nw.save()
    ee_account_record.record_check("gl-merger", host=GL, ok=False, code="credential_rejected")
    facts = {k: v for k, v in ee_account_record.get("gl-crew-alpha")["check"].items() if k in ee_account_record.FACTS}
    ee_account_record.record_check("gl-crew-alpha", host=GL, ok=True, facts={**facts, "expires_at": "2026-11-20"})
    out = run(lambda call: call("GET", "/accounts"))
    rows = {r["ref"]: r for r in out["accounts"]}
    assert len(rows) == 12
    assert out["counts"] == {"total": 12, "working": 9, "expiring": 1, "expired": 0, "rejected": 1, "unused": 1}
    merger = rows["gl-merger"]
    assert _shown(merger) == (GL, "merger", "ee-merger", "group-token", "northwind", BOTH, "2027-11-11", "rejected", True)
    assert (merger["last_check"]["ok"], merger["last_check"]["code"]) == (False, "credential_rejected")
    alpha = rows["gl-crew-alpha"]
    assert (alpha["state"], alpha["expires_at"], alpha["days_left"]) == ("expiring", "2026-11-20", 9)
    assert "renew" in alpha["actions"]
    beta = rows["gl-crew-beta"]
    assert _shown(beta) == (GL, "Crew Beta", "ee-crew-beta", "project-token", SF, [], "2027-11-11", "unused", False)
    assert beta["crew"] == {"id": "c_beta", "name": "Beta"} and "remove" in beta["actions"]
    # everything else is as in D1
    assert [_shown(r) for r in out["accounts"] if r["state"] == "working"] == [
        r for r in D1 if r[1] not in ("merger", "Crew Alpha") or r[0] == GH]


@pytest.fixture(params=[0, 366 * 86400], ids=["today", "a-year-ahead"])
def clock(request, monkeypatch):
    """The machine's clock as it is, and a year ahead (#297): ``time.time`` and ``datetime.now`` of
    the modules the list reads move together, and the mockup's states must not change."""
    ahead = request.param
    if ahead:
        real = time.time
        monkeypatch.setattr(time, "time", lambda: real() + ahead)

        class Ahead(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromtimestamp(real() + ahead, tz)

        for mod in (ee_account_record, ee_accounts, ee_repo_state, ee_setup_routes):
            monkeypatch.setattr(mod, "datetime", Ahead)
    return ahead


def test_states_that_are_not_drawn(northwind, monkeypatch, clock):
    nw = northwind
    nw.roles["credentials"]["spare"] = nw.file("spare")  # never used, never checked
    nw.roles["credentials"]["gl-left"] = {"kind": ee_creds.NOT_CARRIED}
    nw.roles["bindings"]["storefront"]["roles"] = {"operator": "gl-left", "triager": "gl-automation"}
    nw.save()
    ee_account_record.record_check("gl-triager", host=GL, ok=True, facts={"login": "t", "kind": "pat", "expires_at": "2026-11-01"})
    ee_account_record.record_check("gl-crew-gamma", host=GL, ok=False, code="forge_error")
    ee_account_record.record_check("gh-triager", host=GH, ok=False, code="app_not_installed")
    # GET /setup/check read after the last check that GitLab refuses the automation token
    # Read after the fixture's checks, which carry the clock's time: TODAY + 10**6 alone was
    # older than them from 2026-11-22 13:46 UTC on, and the account read "working".
    read_at = max(TODAY, datetime.now(timezone.utc).timestamp()) + 10**6
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("gl-automation", "gl"), (b"", read_at, ("rejected", None)))
    rows = {r["ref"]: r for r in run(lambda call: call("GET", "/accounts"))["accounts"]}
    assert (rows["spare"]["state"], rows["spare"]["role"], rows["spare"]["forge"], rows["spare"]["login"]) == (
        "unused", "unknown", None, None)
    assert "last_check" not in rows["spare"] and rows["spare"]["created_by"] == "unknown"
    assert (rows["gl-left"]["state"], rows["gl-left"]["storage"], rows["gl-left"]["role"]) == ("unknown", "other", "operator")
    assert rows["gl-left"]["used_by"] == [{"binding": "storefront", "project": SF, "as": "operator"}]
    assert (rows["gl-triager"]["state"], rows["gl-triager"]["days_left"] < 0) == ("expired", True)
    assert [u["project"] for u in rows["gl-triager"]["used_by"]] == [MA]  # storefront names its own triager
    assert {u["as"] for u in rows["gl-automation"]["used_by"]} == {"automation", "triager"}
    assert rows["gl-automation"]["state"] == "rejected"
    assert rows["gl-crew-gamma"]["state"] == "unknown"  # the code host did not answer: not "rejected"
    assert rows["gh-triager"]["state"] == "rejected"
    assert rows["gl-you"]["used_by"] == [{"binding": "mobile-api", "project": MA, "as": "operator"}]


def test_only_the_owner_reads_and_checks_accounts(northwind, monkeypatch):
    _no_forge(monkeypatch)

    async def flow(call):
        out = []
        for caller in ("crew", "app", "someone-else"):
            out.append(await call("GET", "/accounts", caller=caller, status=403))
            out.append(await call("POST", "/accounts/check", {}, caller=caller, status=403))
        await call("POST", "/accounts/check", {}, content_type="text/plain", status=415)
        await call("POST", "/accounts/check", {"ref": "gl-you", "forge": "gh"}, status=400)
        await call("POST", "/accounts/check", {"ref": "gh-merger-key"}, status=404)  # a key, not an account
        return out

    refused = run(flow)
    assert all("accounts" not in (r or {}) for r in refused)


def test_an_agent_session_is_refused_even_as_the_owner(northwind, monkeypatch):
    _no_forge(monkeypatch)

    @web.middleware
    async def agent(request, handler):
        request["user"], request["app"] = base.OWNER, ""
        request["kirocrew_agent_session"] = "session-1"
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[agent])
        app["state"] = SimpleNamespace(owner_id=base.OWNER)
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            got = await client.get(base.BASE + "/accounts")
            posted = await client.post(base.BASE + "/accounts/check", json={})
            return got.status, await got.json(), posted.status, await posted.json()

    assert asyncio.run(main()) == (403, {"error": "owner_only", "message": "the setup routes are for the gateway owner only"},
                                   403, {"error": "owner_only", "message": "the setup routes are for the gateway owner only"})


def test_the_account_routes_are_not_agent_routes():
    import kirocrew_ee

    pkg = Path(kirocrew_ee.__file__).resolve()
    manifests = [m for m in (pkg.parents[2] / "app" / "issue-radar-ee" / "app.json", pkg.parent / "issue_radar" / "app.json")
                 if m.is_file()]
    assert manifests
    assert [path for _m, path, *_ in ee_accounts.ROUTES] == ["/accounts", "/accounts/check"]
    for manifest in manifests:
        assert not [r for r in json.loads(manifest.read_text()).get("agentRoutes") or [] if "/accounts" in r]


# ------------------------------------------------------- POST /accounts/check


def test_check_all_reads_every_account_afresh_and_a_failure_is_a_row(forge, caplog):  # noqa: F811
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        await _setup_stand(call, crew_token=BOT)
        # stored for the forge, named by nothing: checked too
        await call("POST", "/credentials/spare/secret", {"value": "glpat-boss-0006", "forge": "stand"})
        before = await call("GET", "/accounts")
        del forge["urls"][:]
        forge["revoked"].add("glpat-mrg-0005")
        after = await call("POST", "/accounts/check", {})
        sent = len(forge["urls"])
        forge["revoked"].clear()
        del forge["urls"][:]
        one = await call("POST", "/accounts/check", {"ref": "stand-merger"})
        return before, after, sent, one

    before, after, sent, one = run(flow)
    assert {r["state"] for r in before["accounts"]} == {"unknown", "unused"}  # nothing checked yet
    assert all(r["created_by"] == "person" for r in before["accounts"])
    rows = {r["ref"]: r for r in after["accounts"]}
    assert set(rows) == {"stand-operator", "stand-automation", "stand-triager", "stand-merger", "stand-crew-alpha", "spare"}
    assert sent >= 6
    assert (rows["stand-merger"]["state"], rows["stand-merger"]["last_check"]["code"]) == ("rejected", "credential_rejected")
    crew = rows["stand-crew-alpha"]
    assert (crew["state"], crew["kind"], crew["scoped_to"], crew["name"], crew["access"], crew["scopes"]) == (
        "working", "group-token", "northwind", "ee-crew-alpha", "Developer", ["api", "write_repository"])
    assert crew["crew"]["id"] == "c_16218cc3" and crew["used_by"][0]["project"] == "ee-probe/calc"
    assert (rows["spare"]["state"], rows["spare"]["login"], rows["spare"]["last_check"]["ok"]) == ("unused", "ee-crew-boss", True)
    assert {r["ref"]: r["forge"] for r in before["accounts"]}["spare"] is None and rows["spare"]["forge"] == "stand"
    assert after["counts"] == {"total": 6, "working": 4, "expiring": 0, "expired": 0, "rejected": 1, "unused": 1}
    # one account: only that one is asked (who it is, its expiry and scopes), and it works again
    assert forge["urls"] == [f"https://{HOST}/api/v4/user", f"https://{HOST}/api/v4/personal_access_tokens/self"]
    merger = {r["ref"]: r for r in one["accounts"]}["stand-merger"]
    assert (merger["state"], merger["login"], merger["last_check"]["ok"]) == ("working", "ee-merger", True)
    assert not [s for s in base.SECRETS if s in caplog.text or s in ee_account_record.path().read_text()]


def test_a_check_that_cannot_start_is_kept_too(forge, monkeypatch):  # noqa: F811
    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/accounts/check", {"ref": "stand-triager"})
        monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset())  # the address is no longer allowed
        del forge["urls"][:]
        return await call("POST", "/accounts/check", {"ref": "stand-triager"})

    out = run(flow)
    row = {r["ref"]: r for r in out["accounts"]}["stand-triager"]
    assert forge["urls"] == []  # nothing was sent to a host that is not allowed
    assert (row["state"], row["last_check"]["ok"], row["last_check"]["code"]) == ("unknown", False, "forge_unsupported")
    assert row["login"] == "ee-triager"  # still named by what the last good check read


def test_an_unused_token_entered_for_no_forge_is_never_sent_on_a_guess(forge):  # noqa: F811
    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/stray/secret", {"value": "glpat-boss-0006"})  # for no forge
        del forge["urls"][:]
        refused = await call("POST", "/accounts/check", {"ref": "stray"}, status=409)  # asked by name: a plain reason
        return refused, await call("POST", "/accounts/check", {})  # "check all" leaves the row as it is

    refused, out = run(flow)
    row = {r["ref"]: r for r in out["accounts"]}["stray"]
    assert refused["error"] == "account_host_unknown" and "stray is not used by anything" in refused["message"]
    assert ee_creds.held("glpat-boss-0006") is None  # a token is held to the first host it is sent to: none
    assert (row["state"], row["forge"], row["host"], row["role"]) == ("unused", None, None, "unknown")
    assert "last_check" not in row


def test_check_all_sends_each_token_to_its_own_host_only(forge, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, "other.test"}))
    real = ee_setup_routes._http_get
    sent: set[tuple[str, str]] = set()

    def http_get(url, headers):
        sent.add((url.split("/")[2], headers.get("PRIVATE-TOKEN", "")))
        return real(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": "other.test"})
        await call("POST", "/credentials/other-automation/secret", {"value": "glpat-boss-0006", "forge": "other"})
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": "other.test", "roles": {"automation": "other-automation"}})
        # entered for the other host and named by nothing: checked there, not on the first forge
        await call("POST", "/credentials/other-spare/secret", {"value": "glpat-twin-0007", "forge": "other"})
        sent.clear()
        return await call("POST", "/accounts/check", {})

    rows = {r["ref"]: r for r in run(flow)["accounts"]}
    theirs = {"glpat-boss-0006", "glpat-twin-0007"}
    assert {host for host, token in sent if token in theirs} == {"other.test"}
    assert {host for host, token in sent if token not in theirs} == {HOST}
    assert {token for _host, token in sent} == {"glpat-op-0001", "glpat-auto-0002", "glpat-crew-0003", "glpat-trg-0004",
                                                "glpat-mrg-0005", *theirs}
    assert (rows["other-automation"]["host"], rows["other-spare"]["host"], rows["stand-merger"]["host"]) == (
        "other.test", "other.test", HOST)
    assert rows["other-spare"]["state"] == "unused" and rows["other-spare"]["last_check"]["ok"] is True


def test_an_unused_account_follows_its_host_not_a_forge_id_that_moved(forge, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, "other.test"}))

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/forges/b", {"kind": "gitlab", "host": "b.test"}, status=400)  # not an allowed host
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": HOST.replace("stand", "x")}, status=400)
        # an account of a second forge, seen in use, then unassigned; the forge is pointed at another host
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": "other.test"})
        await call("POST", "/credentials/moved/secret", {"value": "glpat-boss-0006"})  # held to no host
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": "other.test", "roles": {"automation": "moved"}})
        used = {r["ref"]: r for r in (await call("GET", "/accounts"))["accounts"]}["moved"]
        await call("PUT", "/forges/other", {"kind": "gitlab", "host": "other.test"})
        ee_setup_routes._mutate(lambda roles: roles["forges"]["other"].update(host="elsewhere.test"))
        del forge["urls"][:]
        await call("POST", "/accounts/check", {"ref": "moved"}, status=409)
        return used, await call("POST", "/accounts/check", {})

    used, out = run(flow)
    row = {r["ref"]: r for r in out["accounts"]}["moved"]
    assert (used["forge"], used["host"], used["role"]) == ("other", "other.test", "automation")
    assert ee_creds.held("glpat-boss-0006") is None  # the token went nowhere: it would be held to that host
    assert not [u for u in forge["urls"] if "elsewhere.test" in u or "other.test" in u]
    assert (row["state"], row["role"], row["forge"], row["host"]) == ("unused", "automation", None, "other.test")


def test_an_expired_token_reads_expired_not_rejected(forge, monkeypatch):  # noqa: F811
    monkeypatch.setitem(base.EXPIRES, "glpat-trg-0004", "2026-11-20")

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/accounts/check", {"ref": "stand-triager"})
        # the day after: the code host refuses the token, as it refuses a revoked one
        monkeypatch.setattr(ee_setup_routes, "_now", lambda: datetime(2026, 11, 21, tzinfo=timezone.utc).timestamp())
        forge["revoked"].add("glpat-trg-0004")
        return await call("POST", "/accounts/check", {"ref": "stand-triager"})

    out = run(flow)
    row = {r["ref"]: r for r in out["accounts"]}["stand-triager"]
    assert (row["state"], row["expires_at"], row["last_check"]["code"]) == ("expired", "2026-11-20", "credential_rejected")
    assert out["counts"]["expired"] == 1 and out["counts"]["rejected"] == 0


def test_a_crew_of_a_project_in_a_subgroup_is_named(gw, tmp_path, monkeypatch):  # noqa: F811
    nw = Northwind(tmp_path, monkeypatch)
    nw.crews["northwind/apps/web/shop"] = [{"id": "c_delta", "name": "Delta"}]
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: nw.crews.get(f"{entry['owner']}/{entry['repo']}", []))
    nw.roles["credentials"]["gl-crew-delta"] = nw.file("gl-crew-delta")
    nw.roles["bindings"]["shop"] = {"forge": "gl", "project": "northwind/apps/web/shop", "roles": {},
                                    "crews": {"c_delta": "gl-crew-delta"}}
    nw.save()
    row = {r["ref"]: r for r in run(lambda call: call("GET", "/accounts"))["accounts"]}["gl-crew-delta"]
    assert row["crew"] == {"id": "c_delta", "name": "Delta"}
    assert row["used_by"] == [{"binding": "shop", "project": "northwind/apps/web/shop", "as": "crew Delta"}]


def test_an_odd_failure_of_one_check_is_a_row_and_its_text_is_not_logged(forge, monkeypatch, caplog):  # noqa: F811
    real = ee_setup_routes._http_get

    def http_get(url, headers):
        if headers.get("PRIVATE-TOKEN") == "glpat-trg-0004":
            raise ValueError(f"Invalid header value b'{headers['PRIVATE-TOKEN']}\\n'")  # as http.client words it
        return real(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call)
        return await call("POST", "/accounts/check", {})

    rows = {r["ref"]: r for r in run(flow)["accounts"]}
    assert (rows["stand-triager"]["state"], rows["stand-triager"]["last_check"]["code"]) == ("unknown", "internal")
    assert rows["stand-merger"]["state"] == "working"
    assert "check of stand-triager failed (ValueError)" in caplog.text
    assert not [s for s in base.SECRETS if s in caplog.text]


def test_used_by_lists_repositories_in_the_order_they_were_connected(northwind, monkeypatch):
    nw = northwind
    _no_forge(monkeypatch)
    # two more repositories: one connected between the two, one from before connection times were recorded
    nw.roles["bindings"]["a-docs"] = {"forge": "gl", "project": "northwind/docs-site", "roles": {}, "crews": {},
                                      "created_at": "2026-11-04T08:00:00+00:00"}
    nw.roles["bindings"]["a-old"] = {"forge": "gl", "project": "northwind/legacy", "roles": {"triager": "gl-automation"},
                                     "crews": {}}
    nw.save()
    rows = {r["ref"]: r for r in run(lambda call: call("GET", "/accounts"))["accounts"]}
    order = [SF, "northwind/docs-site", MA, "northwind/legacy"]  # oldest first; the undated one last, not by id
    for ref in ("gl-you", "gl-merger"):
        assert [u["project"] for u in rows[ref]["used_by"]] == order
    assert [u["project"] for u in rows["gl-triager"]["used_by"]] == order[:3]  # legacy names its own triager
    # one account in two roles of one repository: the role order within it
    assert [(u["project"], u["as"]) for u in rows["gl-automation"]["used_by"]] == [
        (SF, "automation"), ("northwind/docs-site", "automation"), (MA, "automation"),
        ("northwind/legacy", "automation"), ("northwind/legacy", "triager")]


def test_get_accounts_writes_nothing(northwind, monkeypatch):
    ee_setup_routes._mutate(lambda roles: None)
    path = ee_account_record.path()
    before = path.read_bytes()
    monkeypatch.setattr(ee_account_record, "_write", lambda refs: (_ for _ in ()).throw(AssertionError("GET wrote")))
    monkeypatch.setattr(ee_creds, "_write_private", lambda *a, **k: (_ for _ in ()).throw(AssertionError("GET wrote")))
    _no_forge(monkeypatch)
    # a use the file does not have yet: still nothing is written by reading the list
    northwind.roles["bindings"]["storefront"]["roles"] = {"triager": "gl-automation"}
    json_text = json.dumps(northwind.roles)
    ee_creds.roles_path().write_text(json_text)
    out = run(lambda call: call("GET", "/accounts"))
    assert out["counts"]["total"] == 11 and path.read_bytes() == before


def test_a_crew_created_and_deleted_without_the_page_being_opened_is_still_named(forge, monkeypatch):  # noqa: F811
    crews = [{"id": "c_16218cc3", "name": "Alpha"}]
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: list(crews))

    async def flow(call):
        await _setup_stand(call)  # the binding is saved with the crew's account: its use is noted there
        crews.clear()  # the crew is deleted ...
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": "ee-probe/calc",
                                                   "roles": {"triager": "stand-triager", "merger": "stand-merger"}})
        return await call("GET", "/accounts")  # ... and only now is the list read for the first time

    row = {r["ref"]: r for r in run(flow)["accounts"]}["stand-crew-alpha"]
    assert (row["state"], row["role"], row["crew"], row["host"]) == (
        "unused", "crew", {"id": "c_16218cc3", "name": "Alpha"}, HOST)


def test_a_fallback_account_is_in_use_and_says_so(northwind, monkeypatch):
    nw = northwind
    nw.roles["credentials"]["gl-fallback"] = nw.file("gl-fallback")
    nw.roles["credentials"]["never"] = nw.file("never")
    nw.roles["forges"]["gl"]["fallback"] = "gl-fallback"
    nw.save()
    ee_account_record.record_check("gl-fallback", host=GL, ok=False, code="credential_rejected")
    _no_forge(monkeypatch)
    rows = {r["ref"]: r for r in run(lambda call: call("GET", "/accounts"))["accounts"]}
    fb = rows["gl-fallback"]
    assert (fb["role"], fb["state"], fb["forge"], fb["host"], fb["used_by"]) == ("fallback", "rejected", "gl", GL, [])
    assert (rows["never"]["role"], rows["never"]["state"]) == ("unknown", "unused")  # "unknown" is "never used" only


def test_check_never_makes_the_first_send_of_an_unused_token(forge):  # noqa: F811
    seen: list[str] = []
    real = ee_setup_routes._http_get

    async def flow(call):
        await _setup_stand(call)
        # entered for the forge, checked there (so held to its host), named by nothing
        await call("POST", "/credentials/spare/secret", {"value": "glpat-boss-0006", "forge": "stand"})
        checked = await call("POST", "/accounts/check", {"ref": "spare"})
        # the secret behind the reference is swapped outside the app for a token this gateway never sent
        (ee_creds.secrets_dir() / "spare").write_text("glpat-twin-0007")
        ee_setup_routes._http_get = lambda url, headers: seen.append(headers.get("PRIVATE-TOKEN", "")) or real(url, headers)
        try:
            everything = await call("POST", "/accounts/check", {})
            by_name = await call("POST", "/accounts/check", {"ref": "spare"}, status=409)
        finally:
            ee_setup_routes._http_get = real
        return checked, everything, by_name

    checked, everything, by_name = run(flow)
    assert {r["ref"]: r for r in checked["accounts"]}["spare"]["last_check"]["ok"] is True
    assert "glpat-twin-0007" not in seen and "glpat-mrg-0005" in seen
    assert ee_creds.held("glpat-twin-0007") is None
    assert by_name["error"] == "account_host_unknown"
    row = {r["ref"]: r for r in everything["accounts"]}["spare"]
    assert (row["state"], row["login"]) == ("unused", "ee-crew-boss")  # as it was; nothing new is claimed


def test_a_new_secret_does_not_lose_what_the_account_is_used_as(forge, monkeypatch):  # noqa: F811
    crews = [{"id": "c_16218cc3", "name": "Alpha"}]
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: list(crews))

    async def flow(call):
        await _setup_stand(call)
        await call("POST", "/credentials/stand-crew-alpha/secret", {"value": "glpat-boss-0006"})  # its token is replaced
        kept = dict(ee_account_record.get("stand-crew-alpha"))
        crews.clear()
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": "ee-probe/calc",
                                                   "roles": {"triager": "stand-triager", "merger": "stand-merger"}})
        row = {r["ref"]: r for r in (await call("GET", "/accounts"))["accounts"]}["stand-crew-alpha"]
        await call("DELETE", "/credentials/stand-crew-alpha")  # the credential itself goes: so does the note
        return kept, row

    kept, row = run(flow)
    assert kept["use"]["crew"] == {"id": "c_16218cc3", "name": "Alpha"} and "check" not in kept
    assert (row["state"], row["role"], row["crew"]) == ("unused", "crew", {"id": "c_16218cc3", "name": "Alpha"})
    assert ee_account_record.get("stand-crew-alpha") == {}


def test_the_expiry_read_of_the_setup_check_drops_a_token_sent_back_as_a_date(forge, monkeypatch):  # noqa: F811
    real = ee_setup_routes._http_get

    def http_get(url, headers):
        status, resp_headers, body = real(url, headers)
        if url.endswith("/personal_access_tokens/self") and headers.get("PRIVATE-TOKEN") == "glpat-trg-0004":
            body = json.dumps({"expires_at": "glpat-trg-0004"}).encode()
        return status, resp_headers, body

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call)
        return await call("GET", "/setup/check?fresh=1"), await call("GET", "/accounts")  # call() fails on a secret

    check, accounts = run(flow)
    assert {r["ref"]: r for r in check["roles"]["tokens"]}["stand-triager"]["expires_at"] is None
    assert {r["ref"]: r for r in accounts["accounts"]}["stand-triager"]["expires_at"] is None

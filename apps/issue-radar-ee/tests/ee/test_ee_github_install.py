"""Accounts plan G3: finding and checking the installation of a created GitHub App.

``ee_github_install.look``, driven by ``GET /accounts/github/pass``. Every GitHub
answer is hand-written in the shape its REST documentation gives
(``GET /app/installations``, ``GET /app/installation-requests``,
``POST /app/installations/{id}/access_tokens``, ``GET /installation/repositories``,
``GET /app``); nothing here was checked against github.com.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_account_record,
    ee_creds,
    ee_github_install,
    ee_github_pass,
    ee_repo_state,
    ee_setup_routes,
)

from .test_ee_connect import _leaks, _vault, cgw  # noqa: F401 - cgw is a fixture
from .test_ee_github_pass import BID, CREW, gh, run  # noqa: F401 - gh is a fixture
from .test_ee_github_return import PEM, _back, _started, conversion, ghr  # noqa: F401 - ghr is a fixture
from .test_ee_setup_routes import gw  # noqa: F401 - gw is a fixture

TOKEN = "ghs_m45installationTOKEN0001"
POLL = ("GET", "/accounts/github/pass")


def installation(iid=9001, *, login="acme", selection="selected", role="automation"):
    """An installation as GitHub lists it to the App: with what the App may do."""
    return {"id": iid, "account": {"login": login, "type": "Organization"}, "repository_selection": selection,
            "app_id": 4711, "app_slug": f"acme-ee-{role}", "permissions": ee_github_pass.permissions(role)}


@pytest.fixture
def ghi(ghr, monkeypatch):  # noqa: F811
    """``ghr`` plus what GitHub answers the App itself: its installations, the
    requests waiting for an owner, and the repositories of an installation."""
    ghr.update(installations=[], requests=[], repositories=["acme/factorycrew"], jwt_status=200, calls=[], minted=[])
    monkeypatch.setattr(ee_creds, "_app_jwt", lambda ref, spec, roles, secs: f"jwt-of-app-{spec['app_id']}")
    monkeypatch.setattr(ee_creds, "_MEM_CACHE", {})
    monkeypatch.setattr(ee_github_install, "_LAST", {})

    def http_get(url, headers):
        auth = headers.get("Authorization", "")
        path = url.removeprefix("https://api.github.com")
        ghr["calls"].append(path.split("?")[0])
        if path == "/users/acme":
            assert not auth
            return 200, {}, json.dumps({"login": "acme", "type": "Organization"}).encode()
        if path.startswith("/installation/repositories"):
            assert auth == f"Bearer {TOKEN}"
            names = ghr["repositories"]
            if names is None:
                raise urllib.error.HTTPError(url, 500, "no", {}, None)
            body = {"total_count": ghr.get("total", len(names)), "repositories": [{"full_name": n} for n in names]}
            return 200, {}, json.dumps(body).encode()
        assert auth.startswith("Bearer jwt-of-app-"), (path, "a call as the App carries its JWT")
        if ghr["jwt_status"] != 200:
            raise urllib.error.HTTPError(url, ghr["jwt_status"], "no", {}, None)
        if path.startswith("/app/installations"):
            return 200, {}, json.dumps(ghr["installations"]).encode()
        if path.startswith("/app/installation-requests"):
            return 200, {}, json.dumps(ghr["requests"]).encode()
        if path == "/app":
            return 200, {}, json.dumps({"slug": "acme-ee-automation", "name": "acme-ee-automation",
                                        "owner": {"login": "acme"}}).encode()
        raise AssertionError(path)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    def http_post(url, headers):
        assert headers["Authorization"].startswith("Bearer jwt-of-app-")
        ghr["minted"].append(url.removeprefix("https://api.github.com"))
        expires = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600))
        return 201, json.dumps({"token": TOKEN, "expires_at": expires, "repository_selection": "selected",
                                "permissions": {"issues": "write"}}).encode()

    monkeypatch.setattr(ee_creds, "_http_post", http_post)
    return ghr


async def _created(g):
    """The automation App is created and its key stored; nothing installed yet."""
    await _back(g, await _started(g))


async def _poll(g, *, again=True):
    if again:
        ee_github_install._LAST.clear()  # as if the few seconds between two polls had passed
    return await g.call(*POLL, query={"binding": BID})


def _auto(out):
    return out["apps"][0]


def _roles():
    return ee_creds.load_roles()


# ------------------------------------------------------------------ installed


def test_an_installation_on_this_repository_alone_becomes_the_roles_account(ghi, caplog):
    caplog.set_level(logging.DEBUG)
    ghi["installations"] = [installation()]

    async def flow(g):
        await _created(g)
        return await _poll(g), await g.call("GET", "/accounts")

    out, accounts = run(flow)
    auto = _auto(out)
    assert (auto["state"], auto["login"], out["created"]) == ("ready", "acme-ee-automation[bot]", 1)
    assert "install_url" not in auto
    roles = _roles()
    ref = f"{BID}-automation"
    assert roles["credentials"][ref] == {"kind": "github-app", "app_id": 4711, "installation_id": 9001,
                                         "private_key": f"{BID}-automation-key"}
    assert roles["bindings"][BID]["roles"] == {"automation": ref}  # on the repository itself, not on the code host
    assert "roles" not in roles["forges"]["gh"] or "automation" not in roles["forges"]["gh"]["roles"]
    record = ee_account_record.get(ref)
    assert record["created_by"] == "app" and record["check"]["login"] == "acme-ee-automation[bot]"
    # One row on the Accounts page: the App, never its key.
    (row,) = accounts["accounts"]
    assert (row["ref"], row["role"], row["kind"], row["created_by"]) == (ref, "automation", "github-app", "app")
    # The installation token was made for one read and is nowhere afterwards.
    for text in (json.dumps(out), json.dumps(accounts), ee_github_pass.path().read_text(), ghi_files()):
        assert TOKEN not in text and "jwt-of-app" not in text and PEM not in text
    assert not _leaks(caplog, (TOKEN, "jwt-of-app-4711", PEM))


def ghi_files() -> str:
    """Everything the app keeps next to roles.json, as one text."""
    d = ee_creds.roles_path().parent
    return "".join(p.read_text(errors="replace") for p in sorted(d.rglob("*")) if p.is_file() and "secrets" not in p.parts)


def test_the_installation_id_is_githubs_never_the_browsers(ghi):
    """An ``installation_id`` in the address of the poll (or of the return) is
    not read: the ID written is the one GitHub answered the App."""
    ghi["installations"] = [installation(iid=9001)]

    async def flow(g):
        state = await _started(g)
        await _back(g, state, installation_id="666", setup_action="install")
        ee_github_install._LAST.clear()
        return await g.call(*POLL, query={"binding": BID, "installation_id": "666"})

    run(flow)
    assert _roles()["credentials"][f"{BID}-automation"]["installation_id"] == 9001


def test_a_crews_app_is_assigned_to_the_crew(ghi, monkeypatch):
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: [CREW])
    ghi["answer"] = conversion("crew", slug="acme-ee-crew-epsilon")
    ghi["installations"] = [installation(role="crew")]

    async def flow(g):
        await g.bind()
        await g.start()

        def roles_done(doc):
            for role in ("automation", "triager", "merger"):
                ee_github_pass.app_record(doc, BID, role).update(problem="store_failed")  # not this test's subject

        ee_github_pass.change(roles_done)
        await _back(g, (await g.start())["next"]["state"])
        return await _poll(g)

    out = run(flow)
    assert out["apps"][-1]["state"] == "ready"
    roles = _roles()
    assert roles["bindings"][BID]["crews"] == {CREW["id"]: f"{BID}-crew-epsilon"}
    assert roles["credentials"][f"{BID}-crew-epsilon"]["private_key"] == f"{BID}-crew-epsilon-key"


def test_the_mergers_app_signs_from_the_vault(ghi):
    ghi["answer"] = conversion("merger")
    ghi["installations"] = [installation(role="merger")]

    async def flow(g):
        await g.bind()
        await g.start()

        def others(doc):
            for role in ("automation", "triager"):
                ee_github_pass.app_record(doc, BID, role).update(problem="store_failed")

        ee_github_pass.change(others)
        await _back(g, (await g.start())["next"]["state"])
        return await _poll(g)

    assert run(flow)["apps"][2]["state"] == "ready"
    roles = _roles()
    key = roles["credentials"][roles["credentials"][f"{BID}-merger"]["private_key"]]
    assert key["kind"] == "crew-vault" and _vault(ghi["vault"]) == {key["name"]: PEM}
    d = ee_creds.secrets_dir()
    assert not d.exists() or not list(d.iterdir())  # still no key file


# ------------------------------------------------------------- not (yet) installed


def test_not_visible_yet_keeps_waiting_and_writes_nothing(ghi):
    async def flow(g):
        await _created(g)
        before = ee_github_pass.path().read_text()
        out = await _poll(g)
        return out, before == ee_github_pass.path().read_text()

    out, untouched = run(flow)
    assert _auto(out)["state"] == "waiting_install" and untouched
    assert list(_roles()["credentials"]) == [f"{BID}-automation-key"] and _roles()["bindings"][BID].get("roles") in (None, {})
    assert ghi["minted"] == []


def test_a_request_waiting_for_an_owner(ghi):
    ghi["requests"] = [{"id": 1, "account": {"login": "acme"}, "requester": {"login": "maria"}}]

    async def flow(g):
        await _created(g)
        waiting = await _poll(g)
        ghi["requests"], ghi["installations"] = [], [installation()]  # the owner approved
        return waiting, await _poll(g)

    waiting, done = run(flow)
    assert _auto(waiting)["state"] == "waiting_owner" and _auto(done)["state"] == "ready"


@pytest.mark.parametrize("installs, repositories, state, others", [
    ([installation(selection="all")], ["acme/factorycrew"], "refused_all_repos", None),
    ([installation()], ["acme/other"], "refused_other_repo", ["acme/other"]),
    ([installation()], ["acme/factorycrew", "acme/other", "acme/third"], "refused_other_repo", ["acme/other", "acme/third"]),
    ([installation()], [], "refused_other_repo", []),
    ([installation(login="somebody-else")], ["acme/factorycrew"], "refused_other_repo", ["somebody-else"]),
    ([installation(), installation(9002, login="somebody-else")], ["acme/factorycrew"], "refused_other_repo", ["somebody-else"]),
])
def test_an_installation_that_is_not_on_this_repository_alone_is_refused(ghi, installs, repositories, state, others):
    ghi["installations"], ghi["repositories"] = installs, repositories

    async def flow(g):
        await _created(g)
        return await _poll(g)

    auto = _auto(run(flow))
    assert auto["state"] == state and auto.get("other_repos") == others
    assert auto["install_url"].endswith("/apps/acme-ee-automation/installations/new")
    # Nothing was written to the role store for a refused App.
    roles = _roles()
    assert list(roles["credentials"]) == [f"{BID}-automation-key"] and not roles["bindings"][BID].get("roles")
    assert "installation_id" not in json.loads(ee_github_pass.path().read_text())["bindings"][BID]["apps"]["automation"]


def test_a_refusal_goes_away_when_the_person_changes_it_on_github(ghi):
    ghi["installations"] = [installation(selection="all")]

    async def flow(g):
        await _created(g)
        refused = await _poll(g)
        ghi["installations"] = [installation()]
        return refused, await _poll(g)

    refused, done = run(flow)
    assert _auto(refused)["state"] == "refused_all_repos" and _auto(done)["state"] == "ready"
    assert "other_repos" not in _auto(done)


@pytest.mark.parametrize("change", [
    {"repositories": None},          # the repositories could not be read
    {"total": 2},                    # GitHub says there are more than it listed
    {"jwt_status": 500}, {"jwt_status": 403}, {"jwt_status": 404},
    {"installations": [{**installation(), "permissions": None}]},  # what it may do is not said: not accepted
    {"installations": {"message": "not a list"}},
    {"installations": [installation(iid="9001")]},  # an ID that is no number is no installation of ours
])
def test_what_cannot_be_read_changes_nothing(ghi, change):
    ghi["installations"] = [installation()]
    ghi.update(change)

    async def flow(g):
        await _created(g)
        return await _poll(g)

    auto = _auto(run(flow))
    assert auto["state"] in ("waiting_install", "refused_other_repo", "key_lost")
    assert list(_roles()["credentials"]) == [f"{BID}-automation-key"]


def test_an_app_github_no_longer_knows_is_said_and_can_be_forgotten(ghi):
    """Deleted on GitHub, or the key is not this App's: its own signature is refused."""
    ghi["jwt_status"] = 401

    async def flow(g):
        await _created(g)
        lost = await _poll(g)
        again = await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "role": "automation"})
        return lost, again

    lost, again = run(flow)
    assert (_auto(lost)["state"], _auto(lost)["problem"]) == ("key_lost", "app_refused")
    assert _auto(again)["state"] == "todo" and _roles()["credentials"] == {}


def test_a_refused_signature_is_asked_about_again(ghi):
    """One 401 (a clock that was off, an App GitHub did not know yet) does not
    end the App: the next poll asks again, and the key was never thrown away."""
    ghi["jwt_status"] = 401

    async def flow(g):
        await _created(g)
        lost = await _poll(g)
        ghi["jwt_status"], ghi["installations"] = 200, [installation()]
        return lost, await _poll(g)

    lost, done = run(flow)
    assert (_auto(lost)["state"], _auto(lost)["problem"]) == ("key_lost", "app_refused")
    assert _auto(done)["state"] == "ready" and "problem" not in _auto(done)


def test_a_key_removed_by_hand_is_said_not_waited_for(ghi):
    async def flow(g):
        await _created(g)
        await g.call("DELETE", f"/credentials/{BID}-automation-key")
        return await _poll(g)

    auto = _auto(run(flow))
    assert (auto["state"], auto["problem"]) == ("key_lost", "key_missing")
    assert ghi["calls"].count("/app/installations") == 0  # nothing to sign with: GitHub is not asked


def test_permissions_raised_on_github_before_the_install_are_refused(ghi):
    """The App was created as asked, then given more on GitHub: it does not
    become the role's account; lowered again, it does."""
    ghi["installations"] = [{**installation(), "permissions": {"issues": "write", "contents": "write"}}]

    async def flow(g):
        await _created(g)
        refused = await _poll(g)
        roles = _roles()
        ghi["installations"] = [installation()]
        return refused, roles, await _poll(g)

    refused, roles, done = run(flow)
    assert (_auto(refused)["state"], _auto(refused)["problem"]) == ("key_lost", "permissions_differ")
    assert list(roles["credentials"]) == [f"{BID}-automation-key"] and not roles["bindings"][BID].get("roles")
    assert ghi["minted"] == ["/app/installations/9001/access_tokens"] * 2  # one for the repositories, one for the first check
    assert _auto(done)["state"] == "ready"


def test_an_account_removed_later_is_found_again(ghi):
    ghi["installations"] = [installation()]

    async def flow(g):
        await _created(g)
        await _poll(g)
        await g.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "acme/factorycrew"})
        await g.call("DELETE", f"/credentials/{BID}-automation")
        gone = await _poll(g, again=False)  # within the few seconds: nothing asked yet
        return gone, await _poll(g)

    gone, back = run(flow)
    assert _auto(gone)["state"] == "waiting_install" and _auto(back)["state"] == "ready"
    assert _roles()["bindings"][BID]["roles"] == {"automation": f"{BID}-automation"}


def test_the_mergers_app_is_never_written_with_a_key_in_a_file(ghi):
    """Whatever the pass file is made to say: a merger whose key is a file a crew
    can read is not written."""
    ghi["installations"] = [installation()]

    async def flow(g):
        await _created(g)  # the automation App: its key is a file

        def swap(doc):  # the pass file edited by another process of this user
            apps = doc["bindings"][BID]["apps"]
            apps["merger"] = dict(apps.pop("automation"))

        ee_github_pass.change(swap)
        return await _poll(g)

    out = run(flow)
    assert out["apps"][2]["state"] != "ready"
    roles = _roles()
    assert not roles["bindings"][BID].get("roles") and list(roles["credentials"]) == [f"{BID}-automation-key"]


def test_a_poll_does_not_wait_for_another_one(ghi):
    ghi["installations"] = [installation()]

    async def flow(g):
        await _created(g)
        ghi["calls"].clear()
        lock = ee_github_install._lock_of(BID)
        lock.acquire()
        try:
            busy = await _poll(g)
        finally:
            lock.release()
        return busy, list(ghi["calls"]), await _poll(g)

    busy, calls, after = run(flow)
    assert _auto(busy)["state"] == "waiting_install" and calls == [] and _auto(after)["state"] == "ready"


def test_github_is_asked_at_most_every_few_seconds_per_app(ghi):
    async def flow(g):
        await _created(g)
        ghi["calls"].clear()
        for _ in range(5):
            await _poll(g, again=False)
        first = ghi["calls"].count("/app/installations")
        await _poll(g)
        return first, ghi["calls"].count("/app/installations")

    assert run(flow) == (1, 2)


def test_a_role_that_got_an_account_meanwhile_keeps_it(ghi):
    ghi["installations"] = [installation()]

    async def flow(g):
        await _created(g)
        await g.call("POST", "/credentials/pasted-key/secret", {"value": "-----BEGIN KEY-----\nx\n-----END KEY-----\n"})
        await g.call("PUT", "/credentials/pasted", {"kind": "github-app", "app_id": 5, "installation_id": 6, "private_key": "pasted-key"})
        await g.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "acme/factorycrew", "roles": {"automation": "pasted"}})
        return await _poll(g)

    assert _auto(run(flow))["state"] == "ready"
    roles = _roles()
    assert roles["bindings"][BID]["roles"] == {"automation": "pasted"} and f"{BID}-automation" not in roles["credentials"]


def test_only_the_owner_makes_the_gateway_ask_github(ghi):
    ghi["installations"] = [installation()]

    async def flow(g):
        await _created(g)
        ghi["calls"].clear()
        for caller in ("crew", "app", "somebody"):
            ee_github_install._LAST.clear()
            await g.call(*POLL, query={"binding": BID}, caller=caller, status=403)
        return list(ghi["calls"])

    assert run(flow) == [] and list(_roles()["credentials"]) == [f"{BID}-automation-key"]


def test_the_whole_pass_three_apps(ghi):
    """Create, install, create, install, create, install: three accounts, the
    count moves, and no form is handed out when all are ready."""
    seen = []

    async def flow(g):
        await g.bind()
        for i, role in enumerate(("automation", "triager", "merger")):
            ghi["answer"] = conversion(role, id=100 + i)
            ghi["installations"] = []
            out = await g.start()
            assert json.loads(out["next"]["manifest"])["name"] == f"acme-ee-factorycrew-{role}"
            await _back(g, out["next"]["state"])
            seen.append((await _poll(g))["apps"][i]["state"])
            ghi["installations"] = [installation(iid=900 + i, role=role)]
            seen.append((await _poll(g))["apps"][i]["state"])
        return await g.start()

    out = run(flow)
    assert seen == ["waiting_install", "ready"] * 3
    assert (out["created"], out["total"]) == (3, 3) and "next" not in out
    roles = _roles()
    assert roles["bindings"][BID]["roles"] == {r: f"{BID}-{r}" for r in ("automation", "triager", "merger")}
    assert [roles["credentials"][f"{BID}-{r}"]["installation_id"] for r in ("automation", "triager", "merger")] == [900, 901, 902]
    assert set(_vault(ghi["vault"])) == {"IR_EE_ACME_FACTORYCREW_MERGER_KEY"}

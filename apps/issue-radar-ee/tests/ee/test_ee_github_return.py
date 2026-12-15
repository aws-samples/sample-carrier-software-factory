"""Accounts plan G2: the return from GitHub after "Create GitHub App".

``GET /accounts/github/return`` and ``POST /accounts/github/pass/forget``
(``ee_github_return``). GitHub's answer to the code is hand-written in the shape
its REST documentation gives for ``POST /app-manifests/{code}/conversions`` and
served at ``ee_forge_write._send``; nothing here was checked against github.com.
"""

from __future__ import annotations

import json
import logging
import stat

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_creds,
    ee_forge_write,
    ee_github_pass,
    ee_github_return,
    ee_permissions,
    ee_repo_state,
    ee_setup_routes,
)

from .test_ee_connect import _leaks, _vault, cgw  # noqa: F401 - cgw is a fixture
from .test_ee_github_pass import BID, CREW, Gateway, gh, run  # noqa: F401 - gh is a fixture
from .test_ee_setup_routes import BASE, OWNER, gw  # noqa: F401 - gw is a fixture

PEM = "-----BEGIN RSA PRIVATE KEY-----\nMIIEm45keyBODYthatMUSTneverLEAK\n-----END RSA PRIVATE KEY-----\n"
CODE = "a1b2c3code-ONETIME"
RETURN = "/accounts/github/return"
PAGE = "/apps/issue-radar-ee"
#: Back on the app's page after a state of this gateway was used: the address names the repository.
FAILED = f"{PAGE}?apps=failed&binding={BID}"
IGNORED_HERE = f"{PAGE}?apps=ignored&binding={BID}"


def conversion(role="automation", **over):
    """GitHub's answer to a code: the App it made."""
    name = f"acme-ee-{role}"
    return {"id": 4711, "slug": name, "name": name, "node_id": "A_x", "client_id": "Iv1.x", "client_secret": "cs-SECRET-1",
            "webhook_secret": "wh-SECRET-2", "pem": PEM, "owner": {"login": "acme", "type": "Organization"},
            "html_url": f"https://github.com/apps/{name}",
            "permissions": {"metadata": "read", **ee_permissions.github(role)}, "events": [], **over}


@pytest.fixture
def ghr(gh, cgw, monkeypatch):  # noqa: F811
    """``gh`` plus the vault and api.github.com's answer to the code."""
    gh.update(answer=conversion(), sent=[], vault=cgw, slept=[])
    monkeypatch.setattr(ee_github_return, "_sleep", gh["slept"].append)  # no test waits for a pause

    def send(req):
        gh["sent"].append((req.get_method(), req.full_url, dict(req.header_items()), req.data))
        answer = gh["answer"]
        if isinstance(answer, list):  # one answer per try, in order
            answer = answer.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return answer, b'{"message": "Not Found"}'
        if isinstance(answer, bytes):
            return 201, answer
        return 201, json.dumps(answer).encode()

    monkeypatch.setattr(ee_forge_write, "_send", send)
    return gh


async def _back(g, state, *, code=CODE, caller="owner", status=302, **query):
    """The browser coming back from GitHub: the Location it is sent on to."""
    params = {k: v for k, v in {"code": code, "state": state, **query}.items() if v is not None}
    resp = await g.client.get(BASE + RETURN, params=params, headers={"X-Test-Caller": caller}, allow_redirects=False)
    text = await resp.text()
    assert resp.status == status, (resp.status, text)
    for secret in (PEM, CODE, "cs-SECRET-1", "wh-SECRET-2", str(state or "no state")):
        assert secret not in text and secret not in str(resp.headers), "the answer carries a secret"
    assert resp.headers.get("Cache-Control") == "no-store" and resp.headers.get("Referrer-Policy") == "no-referrer"
    return resp.headers["Location"]


async def _started(g):
    await g.bind()
    return (await g.start())["next"]["state"]


def _app_leaks(caplog, secrets):
    """Log records of the app (and anything but the web server's own access log)
    that carry a secret. The access log is the server's: it writes the address of
    every request, and GitHub puts the one-time code and the state into this
    one's. Both are used up by then; the key is in no log at all."""
    assert not _leaks(caplog, (PEM, PEM.split("\n")[1], "cs-SECRET-1", "wh-SECRET-2"))
    return [name for name in _leaks(caplog, secrets) if name != "aiohttp.access"]


def _pass_file():
    return json.loads(ee_github_pass.path().read_text())


def _stored_nothing(state) -> bool:
    roles = ee_creds.load_roles()
    return not roles["credentials"] and not _vault(state["vault"]) and PEM not in ee_github_pass.path().read_text()


# ------------------------------------------------------------------ the good path


def test_the_return_stores_the_key_and_sends_the_browser_on_to_install(ghr, caplog):
    caplog.set_level(logging.DEBUG)

    async def flow(g):
        state = await _started(g)
        where = await _back(g, state)
        return where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    where, out = run(flow)
    assert where == "https://github.com/apps/acme-ee-automation/installations/new"
    # The exchange: one POST, no credential, the code in the path only.
    ((method, url, headers, data),) = ghr["sent"]
    assert (method, url, data) == ("POST", f"https://api.github.com/app-manifests/{CODE}/conversions", None)
    assert not {"Authorization", "Private-token", "Cookie"} & set(headers)
    # The key is a 0600 file behind a new reference; the pass names the reference, not the key.
    record = _pass_file()["bindings"][BID]["apps"]["automation"]
    assert record["app_id"] == 4711 and record["slug"] == "acme-ee-automation" and record["key_ref"] == f"{BID}-automation-key"
    spec = ee_creds.load_roles()["credentials"][record["key_ref"]]
    assert spec["kind"] == "file"
    key_file = ee_creds.secrets_dir() / record["key_ref"]
    assert key_file.read_text() == PEM and stat.S_IMODE(key_file.stat().st_mode) == 0o600
    assert _vault(ghr["vault"]) == {}
    # The page: created, waiting for the install; a login, no key.
    auto = out["apps"][0]
    assert (out["created"], auto["state"], auto["login"]) == (1, "waiting_install", "acme-ee-automation[bot]")
    assert PEM not in json.dumps(out) and PEM not in ee_github_pass.path().read_text()
    # Nothing secret in any log line.
    assert not _app_leaks(caplog, (CODE,))


def test_the_pass_shows_the_name_github_answers_not_the_proposed_one(ghr):
    """#530: the person edited the proposed name on GitHub's page (a taken name):
    the pass stores and shows the App's real name and slug."""
    ghr["answer"] = conversion(name="Acme EE dogwalk automation", slug="acme-ee-dogwalk-automation")

    async def flow(g):
        state = await _started(g)
        proposed = (await g.call("GET", "/accounts/github/pass", query={"binding": BID}))["apps"][0]["name"]
        where = await _back(g, state)
        return proposed, where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    proposed, where, out = run(flow)
    assert proposed == "acme-ee-factorycrew-automation"
    assert where == "https://github.com/apps/acme-ee-dogwalk-automation/installations/new"
    record = _pass_file()["bindings"][BID]["apps"]["automation"]
    assert (record["name"], record["slug"]) == ("Acme EE dogwalk automation", "acme-ee-dogwalk-automation")
    auto = out["apps"][0]
    assert (auto["name"], auto["login"]) == ("Acme EE dogwalk automation", "acme-ee-dogwalk-automation[bot]")


def test_an_answer_without_a_usable_name_shows_the_slug(ghr):
    ghr["answer"] = conversion(name="two\nlines", slug="acme-ee-calc-automation")

    async def flow(g):
        await _back(g, await _started(g))
        return await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    out = run(flow)
    assert _pass_file()["bindings"][BID]["apps"]["automation"]["name"] == "acme-ee-calc-automation"
    assert out["apps"][0]["name"] == "acme-ee-calc-automation"


def test_the_mergers_key_goes_into_the_vault_and_into_no_file(ghr):
    ghr["answer"] = conversion("merger")

    async def flow(g):
        await g.bind()
        await g.start()

        def others_done(doc):
            ee_github_pass.app_record(doc, BID, "automation").update(app_id=1, slug="a")
            ee_github_pass.app_record(doc, BID, "triager").update(app_id=2, slug="t")

        ee_github_pass.change(others_done)
        state = (await g.start())["next"]["state"]
        return await _back(g, state)

    assert run(flow) == "https://github.com/apps/acme-ee-merger/installations/new"
    record = _pass_file()["bindings"][BID]["apps"]["merger"]
    spec = ee_creds.load_roles()["credentials"][record["key_ref"]]
    assert spec == {"kind": "crew-vault", "name": "IR_EE_ACME_FACTORYCREW_MERGER_KEY"}
    assert _vault(ghr["vault"]) == {"IR_EE_ACME_FACTORYCREW_MERGER_KEY": PEM}
    d = ee_creds.secrets_dir()
    assert not d.exists() or not list(d.iterdir())  # no key file at all


def test_a_crews_key_is_a_file_its_shim_can_read(ghr, monkeypatch):
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: [CREW])
    ghr["answer"] = conversion("crew", slug="acme-ee-crew-epsilon")

    async def flow(g):
        await g.bind()
        await g.start()

        def roles_done(doc):
            for i, role in enumerate(("automation", "triager", "merger")):
                ee_github_pass.app_record(doc, BID, role).update(app_id=i + 1, slug=role)

        ee_github_pass.change(roles_done)
        out = await g.start()
        assert json.loads(out["next"]["manifest"])["name"] == "acme-ee-factorycrew-crew-epsilon"
        return await _back(g, out["next"]["state"])

    assert run(flow).endswith("/apps/acme-ee-crew-epsilon/installations/new")
    record = _pass_file()["bindings"][BID]["apps"][f"crew:{CREW['id']}"]
    assert record["key_ref"] == f"{BID}-crew-epsilon-key"
    assert ee_creds.load_roles()["credentials"][record["key_ref"]]["kind"] == "file"


def test_a_pending_apps_key_is_no_row_of_the_accounts_list(ghr):
    async def flow(g):
        await _back(g, await _started(g))
        return await g.call("GET", "/accounts")

    assert run(flow)["accounts"] == []


# ------------------------------------------------------------------ what is ignored


@pytest.mark.parametrize("caller", ["crew", "app", "somebody"])
def test_without_the_owners_session_nothing_happens(ghr, caller):
    async def flow(g):
        state = await _started(g)
        where = await _back(g, state, caller=caller)
        # The state was not used up by a caller who is not the owner: the owner's own return still works.
        return where, await _back(g, state)

    where, owners = run(flow)
    assert where == f"{PAGE}?apps=ignored"
    assert owners.startswith("https://github.com/apps/") and len(ghr["sent"]) == 1


@pytest.mark.parametrize("state", ["wrong-state-never-issued-by-this-gateway", "", None, "x" * 300])
def test_a_wrong_state_stores_nothing(ghr, state):
    async def flow(g):
        await _started(g)
        return await _back(g, state)

    assert run(flow) == f"{PAGE}?apps=ignored"
    assert ghr["sent"] == [] and _stored_nothing(ghr)


def test_a_state_works_once(ghr):
    async def flow(g):
        state = await _started(g)
        return await _back(g, state), await _back(g, state, code="another-code")

    first, second = run(flow)
    assert first.startswith("https://github.com/apps/") and second == f"{PAGE}?apps=ignored"
    assert len(ghr["sent"]) == 1  # the second code was never sent anywhere


@pytest.mark.parametrize("code", [None, "", "has space", "a/b", "x" * 201, "../conversions"])
def test_a_missing_or_odd_code_is_not_sent_and_keeps_the_state(ghr, code):
    async def flow(g):
        state = await _started(g)
        where = await _back(g, state, code=code)
        return where, ee_github_pass.claim_state(state, OWNER, g.session())

    where, claim = run(flow)
    assert where == f"{PAGE}?apps=ignored" and ghr["sent"] == [] and _stored_nothing(ghr)
    assert claim is not None  # the person can still come back with the real one


def test_an_expired_state_stores_nothing(ghr):
    async def flow(g):
        state = await _started(g)
        ghr["now"] += 3601
        return await _back(g, state)

    assert run(flow) == f"{PAGE}?apps=ignored"
    assert ghr["sent"] == [] and _stored_nothing(ghr)


def test_an_app_is_never_given_a_second_key(ghr):
    async def flow(g):
        await _back(g, await _started(g))
        # A second form for the same App cannot even be had: the pass moves on to the triager.
        nxt = (await g.start())["next"]
        assert json.loads(nxt["manifest"])["name"] == "acme-ee-factorycrew-triager"

        def stale(doc):  # a state for the created App, as if one were still around
            return ee_github_pass._issue_state(doc, BID, "automation", OWNER, g.origin, g.session())

        return await _back(g, ee_github_pass.change(stale))

    assert run(flow) == IGNORED_HERE
    assert len(ghr["sent"]) == 1 and len(ee_creds.load_roles()["credentials"]) == 1


def test_a_role_that_got_its_account_meanwhile_is_left_alone(ghr):
    async def flow(g):
        state = await _started(g)
        await g.call("POST", "/credentials/gh-automation-key/secret", {"value": "-----BEGIN KEY-----\nx\n-----END KEY-----\n"})
        await g.call("PUT", "/credentials/gh-automation", {"kind": "github-app", "app_id": 5, "installation_id": 6,
                                                           "private_key": "gh-automation-key"})
        await g.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "acme/factorycrew",
                                                 "roles": {"automation": "gh-automation"}})
        return await _back(g, state)

    assert run(flow) == IGNORED_HERE and ghr["sent"] == []


# ------------------------------------------------------------------ what fails


@pytest.mark.parametrize("answer, problem, known", [
    (404, "exchange_refused", False),
    (422, "exchange_refused", False),
    (b"<html>not json</html>", "answer_unreadable", False),  # GitHub made the exchange; the key is lost
    (b"[1, 2]", "answer_unreadable", False),
    ({"message": "not an app"}, "answer_unreadable", False),
    (conversion(pem=""), "answer_unreadable", True),
    (conversion(pem=["x"]), "answer_unreadable", True),
    (conversion(id="4711"), "answer_unreadable", False),
    (conversion(slug="../../x"), "answer_unreadable", False),
    (conversion(owner={"login": "somebody-else"}), "owner_differs", True),
    (conversion(owner=None), "owner_differs", True),
    # More than was asked: a permission of another row, write where read was asked, anything unknown.
    (conversion(permissions={**conversion()["permissions"], "contents": "write"}), "permissions_differ", True),
    (conversion(permissions={**conversion()["permissions"], "administration": "read"}), "permissions_differ", True),
    (conversion(permissions={**conversion()["permissions"], "issues": "admin"}), "permissions_differ", True),
    (conversion(permissions=None), "permissions_differ", True),
])
def test_an_app_that_is_not_the_one_asked_for_stores_no_key(ghr, caplog, answer, problem, known):
    caplog.set_level(logging.DEBUG)
    ghr["answer"] = answer

    async def flow(g):
        where = await _back(g, await _started(g))
        return where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    where, out = run(flow)
    assert where == FAILED
    auto = out["apps"][0]
    assert (auto["state"], auto["problem"]) == ("key_lost", problem)
    assert ("settings_url" in auto) is known  # the person is sent to the App to delete it, when it is known
    assert _stored_nothing(ghr)
    assert not _app_leaks(caplog, (CODE,))


NO_ANSWER = ee_forge_write.ForgeWriteError("unreachable", "api.github.com", "no answer")


@pytest.mark.parametrize("answers", [
    [NO_ANSWER, NO_ANSWER, conversion()],
    [503, conversion()],
    [429, 502, conversion()],
])
def test_an_exchange_github_does_not_answer_is_tried_again(ghr, answers):
    """A code that was not exchanged stays good on GitHub for an hour: the gateway
    tries again, and the exchange that succeeds uses it up."""
    ghr["answer"] = list(answers)
    tries = len(answers)

    async def flow(g):
        return await _back(g, await _started(g))

    assert run(flow) == "https://github.com/apps/acme-ee-automation/installations/new"
    assert len(ghr["sent"]) == tries and ghr["slept"] == [1.0, 2.0][:tries - 1]
    assert {url for _m, url, _h, _d in ghr["sent"]} == {f"https://api.github.com/app-manifests/{CODE}/conversions"}


@pytest.mark.parametrize("answer", [NO_ANSWER, 500, 429])
def test_an_exchange_that_never_gets_an_answer_tells_the_person_to_delete_the_app(ghr, answer):
    """Three tries, then: the App exists, its code is still good, nothing is known
    of it here. The page gets a problem of its own and the owner's list of Apps."""
    ghr["answer"] = answer

    async def flow(g):
        where = await _back(g, await _started(g))
        return where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    where, out = run(flow)
    auto = out["apps"][0]
    assert where == FAILED and len(ghr["sent"]) == 3 and ghr["slept"] == [1.0, 2.0]
    assert (auto["state"], auto["problem"]) == ("key_lost", "exchange_failed")
    assert auto["apps_url"] == "https://github.com/organizations/acme/settings/apps" and "settings_url" not in auto
    assert _stored_nothing(ghr)


def test_a_refused_code_is_not_tried_again(ghr):
    """GitHub said no: the code is used up or was never good. One request."""
    ghr["answer"] = 404

    async def flow(g):
        where = await _back(g, await _started(g))
        return where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    where, out = run(flow)
    assert where == FAILED and len(ghr["sent"]) == 1 and ghr["slept"] == []
    assert out["apps"][0]["problem"] == "exchange_refused"


@pytest.mark.parametrize("status", [403, 401, 408, 425, 400])
def test_a_refusal_that_says_nothing_about_the_code_is_not_called_dead(ghr, status):
    """A rate or abuse limit (403) and the like: the code may still be good for
    its hour, so the page must say "delete the App", not "the code is used up".
    Such an answer is not hammered at either: one request."""
    ghr["answer"] = status

    async def flow(g):
        await _back(g, await _started(g))
        return await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    assert run(flow)["apps"][0]["problem"] == "exchange_failed"
    assert len(ghr["sent"]) == 1 and ghr["slept"] == []


def test_a_personal_accounts_apps_list(ghr):
    ghr["owner_type"], ghr["answer"] = "User", 404

    async def flow(g):
        await _back(g, await _started(g))
        return await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    assert run(flow)["apps"][0]["apps_url"] == "https://github.com/settings/apps"


def test_back_on_the_apps_page_the_address_names_the_repository(ghr):
    """`?apps=failed` and `?apps=ignored` carry the binding's id, so the page
    shows the outcome on the right repository's block. Without a state of this
    gateway the repository is not known, and none is named."""
    ghr["answer"] = 404

    async def flow(g):
        state = await _started(g)
        failed = await _back(g, state)
        again = (await g.start())["next"]["state"]  # the triager's form ...
        await g.call("POST", "/credentials/gh-triager-key/secret", {"value": "-----BEGIN KEY-----\nx\n-----END KEY-----\n"})
        await g.call("PUT", "/credentials/gh-triager", {"kind": "github-app", "app_id": 5, "installation_id": 6,
                                                        "private_key": "gh-triager-key"})
        await g.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "acme/factorycrew", "roles": {"triager": "gh-triager"}})
        ignored = await _back(g, again)             # ... whose role got an account meanwhile
        return failed, ignored, await _back(g, "a-state-this-gateway-never-issued-0000"), await _back(g, state, caller="crew")

    failed, ignored, unknown, not_owner = run(flow)
    assert failed == f"{PAGE}?apps=failed&binding={BID}"
    assert ignored == f"{PAGE}?apps=ignored&binding={BID}"
    assert unknown == f"{PAGE}?apps=ignored" and not_owner == f"{PAGE}?apps=ignored"


def test_the_binding_in_the_address_is_only_ever_an_id(ghr):
    ghr["answer"] = 404

    async def flow(g):
        state = await _started(g)

        def odd(doc):  # a pass file made to hold something that is no id
            (held,) = doc["states"].values()
            held["binding"] = "x&apps=done#/../?"

        ee_github_pass.change(odd)
        return await _back(g, state)

    where = run(flow)
    assert where == f"{PAGE}?apps=ignored&binding=x%26apps%3Ddone%23%2F..%2F%3F"  # quoted: it cannot add or end a parameter


def test_fewer_permissions_than_asked_are_accepted(ghr):
    """The person cannot edit them on GitHub's page; if GitHub ever grants less,
    the access check says what is missing. Less is never refused here."""
    perms = dict(conversion()["permissions"])
    perms.pop("actions")
    ghr["answer"] = conversion(permissions=perms)
    assert run(lambda g: _started_and_back(g)).startswith("https://github.com/apps/")


async def _started_and_back(g):
    return await _back(g, await _started(g))


def test_a_key_that_cannot_be_stored_is_said_and_never_kept(ghr, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)

    def broken(ref, body, **kw):
        raise OSError(f"disk full while writing {body['value']}")  # an error that quotes the key

    monkeypatch.setattr(ee_setup_routes, "store_secret", broken)

    async def flow(g):
        where = await _back(g, await _started(g))
        return where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    where, out = run(flow)
    auto = out["apps"][0]
    assert where == FAILED and (auto["state"], auto["problem"]) == ("key_lost", "store_failed")
    assert auto["settings_url"] == "https://github.com/organizations/acme/settings/apps/acme-ee-automation"
    assert _stored_nothing(ghr) and not _app_leaks(caplog, (CODE,))


def test_a_store_that_fails_after_it_saved_leaves_no_key_behind(ghr, monkeypatch):
    """The key was written and the step after it failed: the credential and the
    file go again, so no key stays that the pass does not know."""
    def no_record(ref, **kw):
        raise OSError("accounts.json cannot be written")

    monkeypatch.setattr(ee_github_return.ee_account_record, "record_created", no_record)

    async def flow(g):
        where = await _back(g, await _started(g))
        return where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    where, out = run(flow)
    assert where == FAILED and out["apps"][0]["problem"] == "store_failed"
    assert _stored_nothing(ghr) and not list(ee_creds.secrets_dir().iterdir())


def test_a_failure_before_the_store_is_still_on_record(ghr, monkeypatch):
    """The state is used up and the App exists on GitHub: whatever goes wrong
    after the exchange, the pass says so (it never reads "not created")."""
    def boom(*a, **kw):
        raise RuntimeError("the vault cannot be listed")

    monkeypatch.setattr(ee_github_return.ee_connect, "fresh_ref", boom)

    async def flow(g):
        where = await _back(g, await _started(g))
        return where, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    where, out = run(flow)
    auto = out["apps"][0]
    assert where == FAILED and (auto["state"], auto["problem"]) == ("key_lost", "store_failed")
    assert auto["settings_url"].endswith("/settings/apps/acme-ee-automation") and _stored_nothing(ghr)


def test_the_return_is_refused_in_another_browser_and_on_another_address(ghr):
    async def flow(g):
        state = await _started(g)
        mine = g.session()
        g.client.session.cookie_jar.clear()  # a browser that never started this pass
        other = await _back(g, state)
        # ... and that used the state up, so the right browser gets nothing either.
        g.client.session.cookie_jar.update_cookies({ee_github_pass.COOKIE: mine}, g.client.make_url("/"))
        return other, await _back(g, state)

    assert run(flow) == (f"{PAGE}?apps=ignored", f"{PAGE}?apps=ignored") and ghr["sent"] == []


def test_the_return_must_come_to_the_address_the_pass_was_started_on(ghr):
    async def flow(g):
        state = await _started(g)
        resp = await g.client.get(BASE + RETURN, params={"code": CODE, "state": state}, allow_redirects=False,
                                  headers={"X-Test-Caller": "owner", "Host": "evil.example"})
        return resp.headers["Location"]

    assert run(flow) == f"{PAGE}?apps=ignored" and ghr["sent"] == [] and _stored_nothing(ghr)


def test_the_merger_without_a_vault_is_ignored(ghr, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_connect

    async def flow(g):
        await g.bind()
        await g.start()

        def to_merger(doc):
            ee_github_pass.app_record(doc, BID, "automation").update(app_id=1, slug="a")
            ee_github_pass.app_record(doc, BID, "triager").update(app_id=2, slug="t")

        ee_github_pass.change(to_merger)
        state = (await g.start())["next"]["state"]
        monkeypatch.setattr(ee_connect, "_has_vault", lambda: False)
        return await _back(g, state)

    assert run(flow) == IGNORED_HERE and ghr["sent"] == []


def test_only_get_and_never_json(ghr):
    async def flow(g):
        state = await _started(g)
        resp = await g.client.post(BASE + RETURN, params={"code": CODE, "state": state},
                                   headers={"X-Test-Caller": "owner", "Content-Type": "application/json"}, data="{}")
        return resp.status

    assert run(flow) == 405 and ghr["sent"] == []


# ------------------------------------------------------------------ forget


def test_forget_drops_the_app_and_its_stored_key(ghr):
    async def flow(g):
        await _back(g, await _started(g))
        out = await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "role": "automation"})
        return out, await g.start()

    out, again = run(flow)
    # #531: the return handed out the triager's form for the page after Install, so that one reads not_finished.
    assert [a["state"] for a in out["apps"]] == ["todo", "not_finished", "todo"] and out["created"] == 0
    assert ee_creds.load_roles()["credentials"] == {} and not list(ee_creds.secrets_dir().iterdir())
    assert json.loads(again["next"]["manifest"])["name"] == "acme-ee-factorycrew-automation"  # created again


def test_forget_drops_the_mergers_vault_entry(ghr):
    ghr["answer"] = conversion("merger")

    async def flow(g):
        await g.bind()
        await g.start()

        def others_done(doc):
            ee_github_pass.app_record(doc, BID, "automation").update(app_id=1, slug="a")
            ee_github_pass.app_record(doc, BID, "triager").update(app_id=2, slug="t")

        ee_github_pass.change(others_done)
        await _back(g, (await g.start())["next"]["state"])
        assert _vault(ghr["vault"])
        return await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "role": "merger"})

    assert run(flow)["apps"][2]["state"] == "todo"
    assert _vault(ghr["vault"]) == {} and ee_creds.load_roles()["credentials"] == {}


def test_a_deleted_binding_takes_its_pass_and_pending_keys_with_it(ghr):
    """The repository's binding is deleted in the middle of a pass: the records,
    the form that is out and the stored key go; a binding made again under the
    same id starts a new pass and inherits nothing."""
    async def flow(g):
        await _back(g, await _started(g))            # automation: created, its key stored
        stale = (await g.start())["next"]["state"]   # a form is out for the triager
        await g.call("DELETE", f"/bindings/{BID}")
        doc = _pass_file()
        roles = ee_creds.load_roles()
        await g.bind()
        again = await g.start()
        return doc, roles, again, await _back(g, stale)

    doc, roles, again, where = run(flow)
    assert doc["bindings"] == {} and doc["states"] == {}
    assert roles["credentials"] == {} and not list(ee_creds.secrets_dir().iterdir())
    assert [a["state"] for a in again["apps"]] == ["not_finished", "todo", "todo"] and again["created"] == 0
    assert json.loads(again["next"]["manifest"])["name"] == "acme-ee-factorycrew-automation"
    assert where == f"{PAGE}?apps=ignored"  # the form of the deleted binding is dead


def test_a_secret_somebody_put_under_the_keys_name_is_not_removed(ghr):
    """The pass's key was removed by hand and a secret of the person's own now has
    its name: forgetting the App, or deleting the binding, leaves that one alone."""
    async def flow(g):
        await _back(g, await _started(g))
        key_ref = _pass_file()["bindings"][BID]["apps"]["automation"]["key_ref"]
        await g.call("DELETE", f"/credentials/{key_ref}")
        await g.call("POST", f"/credentials/{key_ref}/secret", {"value": "my-own-secret-0001"})
        await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "role": "automation"})
        after_forget = set(ee_creds.load_roles()["credentials"])
        await _back(g, (await g.start())["next"]["state"])  # the App again, under a new reference
        await g.call("DELETE", f"/bindings/{BID}")
        return key_ref, after_forget

    key_ref, after_forget = run(flow)
    assert after_forget == {key_ref}
    assert set(ee_creds.load_roles()["credentials"]) == {key_ref}  # the pass's own second key went with the binding
    assert (ee_creds.secrets_dir() / key_ref).read_text() == "my-own-secret-0001"


def test_a_deleted_binding_keeps_the_key_of_an_app_that_is_an_account(ghr):
    async def flow(g):
        await _back(g, await _started(g))
        key_ref = _pass_file()["bindings"][BID]["apps"]["automation"]["key_ref"]
        # The App became somebody's account (as the installation step writes it).
        await g.call("PUT", "/credentials/acme-app", {"kind": "github-app", "app_id": 4711, "installation_id": 9,
                                                      "private_key": key_ref})
        await g.call("DELETE", f"/bindings/{BID}")
        return key_ref

    key_ref = run(flow)
    creds = ee_creds.load_roles()["credentials"]
    assert set(creds) == {"acme-app", key_ref} and (ee_creds.secrets_dir() / key_ref).exists()
    assert _pass_file()["bindings"] == {}


def test_forget_refusals(ghr):
    async def flow(g):
        await g.bind()
        out = [await g.call("POST", "/accounts/github/pass/forget", {"binding": BID}, status=400),
               await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "role": "operator"}, status=404),
               await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "crew": "c_nope"}, status=404),
               await g.call("POST", "/accounts/github/pass/forget", {"binding": "nope", "role": "merger"}, status=404),
               await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "role": "merger"}, caller="crew", status=403)]
        await g.call("POST", "/credentials/gh-triager-key/secret", {"value": "-----BEGIN KEY-----\nx\n-----END KEY-----\n"})
        await g.call("PUT", "/credentials/gh-triager", {"kind": "github-app", "app_id": 5, "installation_id": 6,
                                                        "private_key": "gh-triager-key"})
        await g.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "acme/factorycrew", "roles": {"triager": "gh-triager"}})
        out.append(await g.call("POST", "/accounts/github/pass/forget", {"binding": BID, "role": "triager"}, status=409))
        return out

    out = run(flow)
    assert [o["error"] for o in out[:4]] == ["bad_request", "app_not_found", "app_not_found", "binding_not_found"]
    assert out[5]["error"] == "app_in_use"
    assert "gh-triager" in ee_creds.load_roles()["credentials"]  # an account in use is never touched


def test_more_than_asked():
    asked = ee_github_pass.permissions("triager")
    assert not ee_github_return._more_than_asked(asked, "triager")
    assert not ee_github_return._more_than_asked({"metadata": "read"}, "triager")
    assert ee_github_return._more_than_asked({**asked, "contents": "write"}, "triager")
    assert ee_github_return._more_than_asked({**asked, "pull_requests": "read"}, "triager")
    assert ee_github_return._more_than_asked([], "triager") and ee_github_return._more_than_asked("write", "merger")

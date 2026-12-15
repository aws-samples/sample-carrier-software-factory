"""Accounts plan G1: the pass that creates a repository's GitHub Apps, and its start.

``POST`` and ``GET /accounts/github/pass`` (``ee_github_pass``). GitHub is never
called here: the one read the module makes (is the owner an organization?, with the
person's stored token when there is one, #800) is faked at ``ee_setup_routes._http_get``. What GitHub accepts in a manifest is from
its documentation; nothing in this file was checked against github.com.
"""

from __future__ import annotations

import asyncio
import json
import re
import stat
import urllib.error

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import (
    ee_connect,
    ee_github_pass,
    ee_permissions,
    ee_repo_state,
    ee_setup_routes,
    github_client,
)

from .test_ee_setup_routes import BASE, HOST, NOW, OWNER, _app, gw  # noqa: F401 - gw is a fixture

BID = "acme-factorycrew"
CREW = {"id": "c_16218cc3", "name": "Epsilon"}


def _no_github(*_a, **_kw):
    raise AssertionError("a test of the pass must not call github.com")


class Gateway:
    """One test gateway and the browser talking to it: every call comes from the
    dashboard's own page (its ``Origin``), unless a test says otherwise."""

    def __init__(self, client):
        self.client = client
        self.origin = f"http://127.0.0.1:{client.port}"

    async def call(self, method, path, body=None, *, caller="owner", status=200, origin="page", query=None):
        headers = {"X-Test-Caller": caller}
        if origin is not None:
            headers["Origin"] = self.origin if origin == "page" else origin
        kw = {"params": query} if query else {}
        if method in ("POST", "PUT"):
            headers["Content-Type"] = "application/json"
            kw["data"] = json.dumps(body if body is not None else {})
        resp = await self.client.request(method, BASE + path, headers=headers, allow_redirects=False, **kw)
        text = await resp.text()
        assert resp.status == status, (method, path, resp.status, text)
        return json.loads(text) if text else None

    async def start(self, **kw):
        return await self.call("POST", "/accounts/github/pass", {"binding": BID, "origin": self.origin}, **kw)

    def session(self):
        """The pass cookie this browser holds (set by the first start)."""
        return next((c.value for c in self.client.session.cookie_jar if c.key == ee_github_pass.COOKIE), None)

    async def bind(self):
        await self.call("PUT", "/forges/gh", {"kind": "github"})
        await self.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "acme/factorycrew"})


def run(fn):
    async def main():
        # unsafe: keep cookies of an IP address, as a browser on 127.0.0.1 does.
        async with TestClient(TestServer(_app()), cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            return await fn(Gateway(client))

    return asyncio.run(main())


@pytest.fixture
def gh(gw, monkeypatch):  # noqa: F811 - the fixture of test_ee_setup_routes
    """github.com, as far as this module asks it: who owns the repository."""
    state = {"owner_type": "Organization", "reads": [], "now": NOW, "token": None, "answers": []}
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: state["now"])
    monkeypatch.setattr(ee_setup_routes, "_can_sign_app_jwt", lambda: True)
    monkeypatch.setattr(ee_connect, "_has_vault", lambda: True)
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: [])
    # Connecting a repository reads it with `gh`: answered here, so no test reaches github.com.
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    for name in ("_run_gh_api", "_run_gh_write", "verify_repo_access", "get_current_login"):
        monkeypatch.setattr(github_client, name, _no_github)

    def http_get(url, headers):
        state["reads"].append((url, dict(headers)))
        # #800: the person's stored token when there is one (a test sets state["token"]), else none.
        assert "PRIVATE-TOKEN" not in headers
        assert headers.get("Authorization") in (None, f"Bearer {state['token']}"), headers
        if state["answers"]:
            answer = state["answers"].pop(0)
            if isinstance(answer, Exception):
                raise answer
        if isinstance(state["owner_type"], int):
            raise urllib.error.HTTPError(url, state["owner_type"], "no", {}, None)
        assert url == "https://api.github.com/users/acme", url
        return 200, {}, json.dumps({"login": "acme", "type": state["owner_type"]}).encode()

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    return state


# ---------------------------------------------------------------- #800: the owner read


def _spent(code: int = 403, reset: int = 1765712033, remaining: str = "0") -> urllib.error.HTTPError:
    """GitHub's answer when the hourly allowance is used up (status, the two headers, its body)."""
    import io

    return urllib.error.HTTPError(
        "https://api.github.com/users/acme", code, "rate limit exceeded",
        {"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": remaining, "X-RateLimit-Reset": str(reset)},
        io.BytesIO(b'{"message":"API rate limit exceeded for 203.0.113.7. (But here\'s the good news: ...)"}'))


def _stored_token(monkeypatch, state, value="ghp_person_token"):
    """The binding's operator account, as "Connect a repository" stores it."""
    from types import SimpleNamespace

    from kirocrew_ee.issue_radar.backend import ee_creds, identity

    def credential_for(host, role=None, binding_id=None):
        assert (host, role, binding_id) == ("github.com", identity.OPERATOR, BID), (host, role, binding_id)
        return "gh-operator"

    monkeypatch.setattr(identity, "credential_for", credential_for)
    monkeypatch.setattr(ee_creds, "token", lambda ref, for_host=None, **kw: (
        SimpleNamespace(value=value) if (ref, for_host) == ("gh-operator", "github.com") else None))
    state["token"] = value


def test_800_a_used_up_allowance_is_its_own_code_with_the_reset_time(gh):
    import time as _time

    gh["answers"] = [_spent()]

    async def flow(g):
        await g.bind()
        return await g.start(status=429)

    out = run(flow)
    at = _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime(1765712033))
    assert out["error"] == "github_rate_limited" and out["resets_at"] == at and out["limit"] == "address"
    assert out["message"] == f"GitHub's hourly limit of calls of this machine's address is used up; it resets at {at[11:16]} UTC"


def test_800_a_429_counts_too_and_a_403_with_calls_left_is_still_a_forge_error(gh):
    gh["answers"] = [_spent(429)]

    async def flow(g):
        await g.bind()
        first = await g.start(status=429)
        gh["answers"] = [_spent(403, remaining="12")]
        return first, await g.start(status=502)

    limited, other = run(flow)
    assert limited["error"] == "github_rate_limited"
    assert other["error"] == "forge_error" and "HTTP 403" in other["message"]


def test_800_the_read_carries_the_stored_token_of_the_binding(gh, monkeypatch):
    _stored_token(monkeypatch, gh)
    gh["answers"] = [_spent()]

    async def flow(g):
        await g.bind()
        limited = await g.start(status=429)
        return limited, await g.start()

    limited, out = run(flow)
    assert [h.get("Authorization") for _u, h in gh["reads"]] == ["Bearer ghp_person_token"] * 2
    assert limited["limit"] == "token" and "of your token" in limited["message"]
    assert out["next"]["action"].startswith("https://github.com/organizations/acme/settings/apps/new")


def test_800_a_token_github_refuses_is_dropped_and_the_read_asked_without_one(gh, monkeypatch):
    _stored_token(monkeypatch, gh)
    gh["answers"] = [urllib.error.HTTPError("https://api.github.com/users/acme", 401, "Bad credentials", {}, None)]

    async def flow(g):
        await g.bind()
        return await g.start()

    out = run(flow)
    assert [h.get("Authorization") for _u, h in gh["reads"]] == ["Bearer ghp_person_token", None]
    assert out["next"]["action"].startswith("https://github.com/organizations/acme/")


def test_800_no_stored_token_reads_without_one(gh):
    async def flow(g):
        await g.bind()
        return await g.start()

    run(flow)
    assert [h.get("Authorization") for _u, h in gh["reads"]] == [None]


# ---------------------------------------------------------------- the manifest


def test_the_manifest_has_exactly_these_fields_and_the_roles_permissions(gh):
    async def flow(g):
        await g.bind()
        return g.origin, await g.start()

    origin, out = run(flow)
    assert (out["created"], out["total"]) == (0, 3)
    assert [(a["role"], a["state"]) for a in out["apps"]] == [
        ("automation", "not_finished"), ("triager", "todo"), ("merger", "todo")]
    nxt = out["next"]
    assert set(nxt) == {"action", "manifest", "state"}
    assert nxt["action"] == f"https://github.com/organizations/acme/settings/apps/new?state={nxt['state']}"
    manifest = json.loads(nxt["manifest"])
    assert manifest == {
        "name": "acme-ee-factorycrew-automation",
        "url": "https://github.com/acme/factorycrew",
        "hook_attributes": {"url": "https://example.invalid/no-webhook", "active": False},
        "redirect_url": f"{origin}/api/apps/issue-radar-ee/accounts/github/return",
        # #531: after Install GitHub sends the person to the form page, which shows the next App's form.
        "setup_url": f"{origin}/api/apps/issue-radar-ee/accounts/github/form?binding={BID}",
        "public": False,
        "default_permissions": {"metadata": "read", **ee_permissions.github("automation")},
        "default_events": [],
    }
    # One short permission line per App, the setup page's own words.
    assert out["apps"][0]["permissions"] == ee_permissions.github_line(ee_permissions.github("automation"))


@pytest.mark.parametrize("role", ["automation", "triager", "merger", "crew"])
def test_each_roles_permissions_are_the_one_tables(role):
    perms = ee_github_pass.permissions(role)
    row = ee_permissions.TABLE[role]
    # The merger is the repository's own factory merger: its App is made with the row's `factory` option,
    # from the same table. Every other role gets its row and no option.
    factory = next((o["github"] for o in row["options"] if o["id"] == "factory"), {})
    assert bool(factory) is (role == "merger")
    assert perms == {"metadata": "read", **row["github"], **factory}
    if role == "merger":
        assert (perms["pull_requests"], perms["issues"], perms["actions"]) == ("write", "write", "read")
    # #570: a crew's and the merger's App ask for Workflows: Read and write from the start;
    # the others never. Never another "add only when" right, never Administration.
    assert (perms.get("workflows") == "write") is (role in ("merger", "crew"))
    assert "administration" not in perms and perms.get("actions") != "write"
    m = ee_github_pass.manifest("acme", "factorycrew", "x", role, "http://127.0.0.1:5476")
    assert m["default_permissions"] == perms and m["public"] is False and m["default_events"] == []


def test_a_personal_account_gets_the_personal_address(gh):
    gh["owner_type"] = "User"

    async def flow(g):
        await g.bind()
        return await g.start()

    nxt = run(flow)["next"]
    assert nxt["action"] == f"https://github.com/settings/apps/new?state={nxt['state']}"


def test_who_owns_the_repository_is_read_once_and_without_a_credential(gh):
    async def flow(g):
        await g.bind()
        await g.start()
        await g.start()
        return await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    out = run(flow)
    assert len(gh["reads"]) == 1 and "next" not in out


def test_an_unreadable_owner_starts_nothing(gh):
    gh["owner_type"] = 503

    async def flow(g):
        await g.bind()
        out = await g.start(status=502)
        return out, await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    out, after = run(flow)
    assert out["error"] == "forge_error"
    assert [a["state"] for a in after["apps"]] == ["todo", "todo", "todo"]
    assert json.loads(ee_github_pass.path().read_text())["states"] == {} if ee_github_pass.path().exists() else True


def test_app_names_fit_githubs_limit_and_keep_the_role():
    assert ee_github_pass.app_name("northwind-labs", "tools", "triager") == "northwind-labs-ee-tools-triager"
    assert ee_github_pass.app_name("Acme_Inc", "Calc.Py", "merger") == "acme-inc-ee-calc-py-merger"
    # The owner's part is cut first, then the repository's; the role's is kept whole.
    long = ee_github_pass.app_name("a-very-long-organization-name-indeed", "dogwalk", "automation")
    assert len(long) <= 34 and long.endswith("-ee-dogwalk-automation") and long.startswith("a-very")
    both = ee_github_pass.app_name("a-very-long-organization-name-indeed", "an-even-longer-repository-name", "automation")
    assert len(both) <= 34 and both.endswith("-automation") and both.startswith("a-ee-an-even")
    # #689: a crew's App has the roles' owner and repository parts; its name is cut to what is left.
    crew = ee_github_pass.app_name("northwind-labs", "tools", "crew", {"id": "c_1", "name": "Epsilon Prime Crew Of Many Words"})
    assert len(crew) <= 34 and crew.startswith("northwind-labs-ee-tools-crew") and crew.count("-") >= 5
    # A cut crew name ends in four hex characters of the crew's id: two crews whose names start
    # alike keep two names, which GitHub needs (names are unique on all of GitHub).
    other = ee_github_pass.app_name("northwind-labs", "tools", "crew", {"id": "c_2", "name": "Epsilon Prime Crew Of Few Words"})
    assert other != crew and len(other) <= 34 and other.startswith("northwind-labs-ee-tools-crew")
    assert crew == ee_github_pass.app_name("northwind-labs", "tools", "crew", {"id": "c_1", "name": "Epsilon Prime Crew Of Many Words"})
    assert re.fullmatch(r".*-[0-9a-f]{4}", crew) and re.fullmatch(r".*-[0-9a-f]{4}", other)
    for role in ("automation", "triager", "merger"):
        name = ee_github_pass.app_name("x" * 39, "y" * 100, role)
        assert len(name) <= 34 and name.endswith(f"-{role}")


def test_every_app_of_one_repository_has_the_same_owner_and_repository_part():
    """#689: the cold run's three Apps were cut at three points (`...-col-automation`,
    `...-coldte-triager`, `...-coldtes-merger`) and looked unrelated on a pull request. The
    owner's and the repository's parts are cut to fit the longest role, so all roles, and a
    crew's App, share one `<owner>-ee-<repo>-`."""
    def prefix(name, tail):
        assert name.endswith("-" + tail) and len(name) <= ee_github_pass.MAX_NAME, name
        return name[:-len(tail)]

    for owner, repo in (("migh002", "slidev-factory-coldtest"), ("x" * 39, "y" * 100),
                        ("a-very-long-organization-name-indeed", "dogwalk"), ("northwind-labs", "tools")):
        roles = {role: ee_github_pass.app_name(owner, repo, role) for role in ("automation", "triager", "merger")}
        prefixes = {prefix(name, role) for role, name in roles.items()}
        assert len(prefixes) == 1, roles
        crew = ee_github_pass.app_name(owner, repo, "crew", {"id": "c_1", "name": "Epsilon"})
        assert crew.startswith(prefixes.pop() + "crew-"), crew
    # The run's repository: one repository part, as long as the longest role leaves room for,
    # with the #753 mark of a cut one.
    assert ee_github_pass.app_name("migh002", "slidev-factory-coldtest", "automation") == "m-ee-slidev-factor-5a64-automation"
    assert ee_github_pass.app_name("migh002", "slidev-factory-coldtest", "triager") == "m-ee-slidev-factor-5a64-triager"
    assert ee_github_pass.app_name("migh002", "slidev-factory-coldtest", "merger") == "m-ee-slidev-factor-5a64-merger"


def test_two_repositories_of_one_owner_get_different_names():
    """#530: App names are unique on all of GitHub, so the second repository's Apps
    must not be proposed under the first one's names."""
    for role in ("automation", "triager", "merger"):
        first, second = (ee_github_pass.app_name("migh000", repo, role) for repo in ("calc", "DOGWALK"))
        assert first != second and second == f"migh000-ee-dogwalk-{role}"
    crew = {"id": "c_1", "name": "Alpha"}
    assert ee_github_pass.app_name("migh000", "calc", "crew", crew) != ee_github_pass.app_name("migh000", "dogwalk", "crew", crew)


def test_two_repositories_whose_names_start_alike_get_different_names():
    """#753: cold run 2 made `trial-20261213-cold704new` and then `trial-20261213-cold704rw4`
    of one owner. Both repository parts were cut to the same first characters, and GitHub
    refused the second repository's Apps ("Name is already taken"). A cut repository part
    ends in four hex characters of the owner and the whole repository name."""
    owner, repos = "migh000", ("trial-20261213-cold704new", "trial-20261213-cold704rw4")
    crew = {"id": "c_1", "name": "Alpha"}
    names = {repo: [ee_github_pass.app_name(owner, repo, role) for role in ("automation", "triager", "merger")]
             + [ee_github_pass.app_name(owner, repo, "crew", crew)] for repo in repos}
    first, second = names.values()
    assert not set(first) & set(second), names
    for repo, got in names.items():
        assert all(len(n) <= ee_github_pass.MAX_NAME for n in got), got
        # #689 still holds: one `<owner>-ee-<repo>-` for every App of the repository, the mark in it.
        prefix = got[0].removesuffix("automation")
        assert re.fullmatch(r"m-ee-trial-2026121-[0-9a-f]{4}-", prefix), prefix
        assert got[1:] == [prefix + "triager", prefix + "merger", prefix + "crew-alpha"]
        assert got == [ee_github_pass.app_name(owner, repo, r) for r in ("automation", "triager", "merger")] \
            + [ee_github_pass.app_name(owner, repo, "crew", crew)]  # the same every time
    # A repository part that fits is not marked.
    assert ee_github_pass.app_name(owner, "trial-cold704", "merger") == "migh00-ee-trial-cold704-merger"


def test_a_crew_gets_an_app_in_the_same_pass(gh, monkeypatch):
    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: [CREW])

    async def flow(g):
        await g.bind()
        return await g.start()

    out = run(flow)
    assert out["total"] == 4
    last = out["apps"][-1]
    assert (last["role"], last["crew"], last["name"]) == ("crew", CREW, "acme-ee-factorycrew-crew-epsilon")
    assert last["permissions"] == ee_permissions.github_line(ee_permissions.github("crew"))


# ------------------------------------------------------------ the return address


@pytest.mark.parametrize("origin", [
    "https://evil.example", "http://10.0.0.5:5476", "http://127.0.0.1:1", "http://127.0.0.1", "javascript:alert(1)",
    "http://user@127.0.0.1:5476", "", None, 7, "http://127.0.0.1:x",
])
def test_a_foreign_return_address_is_refused(gh, origin):
    async def flow(g):
        await g.bind()
        body = {"binding": BID, "origin": origin}
        return await g.call("POST", "/accounts/github/pass", body, status=400)

    assert run(flow)["error"] == "return_address_refused"
    assert not ee_github_pass.path().exists()  # nothing was started


def test_the_address_must_be_the_one_the_page_itself_is_on(gh):
    async def flow(g):
        await g.bind()
        # The body names the right address, but the browser says the request came from another page.
        out = await g.start(origin="https://evil.example", status=400)
        # A path, a query or a trailing slash is not an origin.
        for bad in (g.origin + "/", g.origin + "/x", g.origin + "?a=1", g.origin.replace("http://", "HTTP://")):
            again = await g.call("POST", "/accounts/github/pass", {"binding": BID, "origin": bad}, status=400)
            assert again["error"] == "return_address_refused"
        return out

    assert run(flow)["error"] == "return_address_refused"


@pytest.mark.parametrize("origin, host, sent, ok", [
    ("http://127.0.0.1:5476", "127.0.0.1:5476", "http://127.0.0.1:5476", True),
    ("http://localhost:5476", "localhost:5476", "", True),  # no Origin header: the Host still has to match
    ("http://[::1]:5476", "[::1]:5476", "http://[::1]:5476", True),
    ("https://crew.example.com", "crew.example.com", "https://crew.example.com", True),
    ("http://crew.example.com", "crew.example.com", "http://crew.example.com", False),  # plain http, not loopback
    ("http://10.0.0.5:5476", "10.0.0.5:5476", "http://10.0.0.5:5476", False),
    ("https://crew.example.com", "other.example.com", "https://crew.example.com", False),
    ("https://crew.example.com", "crew.example.com", "https://other.example.com", False),
    ("http://127.0.0.1:5476", "127.0.0.1:9999", "", False),
])
def test_check_origin(origin, host, sent, ok):
    caller = {"host": host, "origin": sent}
    if ok:
        assert ee_github_pass.check_origin(origin, caller) == origin
    else:
        with pytest.raises(ee_setup_routes.SetupError) as exc:
            ee_github_pass.check_origin(origin, caller)
        assert exc.value.code == "return_address_refused"


# ---------------------------------------------------------------------- state


async def _state_of(g):
    """A state as the page gets it, and the cookie of the browser it was issued to."""
    state = (await g.start())["next"]["state"]
    return state, g.session()


async def _bind_and_state(g):
    await g.bind()
    return await _state_of(g)


def test_a_state_works_once_for_its_owner_browser_binding_and_app(gh):
    state, session = run(_bind_and_state)
    assert ee_github_pass.claim_state(state, "somebody-else", session) is None  # another person
    # ... and that try used it up: a state is single-use whoever presents it.
    assert ee_github_pass.claim_state(state, OWNER, session) is None

    state, session = run(lambda g: _state_of(g))
    got = ee_github_pass.claim_state(state, OWNER, session)
    assert got["binding"] == BID and got["key"] == "automation" and got["origin"].startswith("http://127.0.0.1:")
    assert ee_github_pass.claim_state(state, OWNER, session) is None  # reused


@pytest.mark.parametrize("other", ["the-cookie-of-another-browser-0000000", "", None, 7])
def test_a_state_is_refused_in_another_browser(gh, other):
    """"Another session": the state is tied to the browser the pass was started
    in, by a cookie only that browser holds."""
    state, session = run(_bind_and_state)
    assert session and len(session) >= 40
    assert ee_github_pass.claim_state(state, OWNER, other) is None
    assert ee_github_pass.claim_state(state, OWNER, session) is None  # used up by the foreign try


def test_the_pass_cookie_is_for_this_route_only_and_not_for_scripts(gh):
    async def flow(g):
        await g.bind()
        resp = await g.client.post(BASE + "/accounts/github/pass", json={"binding": BID, "origin": g.origin},
                                   headers={"X-Test-Caller": "owner", "Origin": g.origin})
        first = resp.headers.get("Set-Cookie", "")
        again = await g.client.post(BASE + "/accounts/github/pass", json={"binding": BID, "origin": g.origin},
                                    headers={"X-Test-Caller": "owner", "Origin": g.origin})
        return first, again.headers.get("Set-Cookie")

    first, again = run(flow)
    low = first.lower()
    assert first.startswith(ee_github_pass.COOKIE + "=") and "httponly" in low and "samesite=lax" in low
    assert "path=/api/apps/issue-radar-ee/accounts/github" in low and "max-age=3600" in low and "secure" not in low
    assert again is None  # the same browser keeps its cookie


def test_a_state_expires_after_an_hour(gh):
    state, session = run(_bind_and_state)
    gh["now"] = NOW + 3601
    assert ee_github_pass.claim_state(state, OWNER, session) is None
    assert json.loads(ee_github_pass.path().read_text())["states"] == {}


def test_a_new_form_for_the_same_app_ends_the_one_before(gh):
    async def flow(g):
        await g.bind()
        return await _state_of(g), await _state_of(g)

    (first, session), (second, _same) = run(flow)
    assert first != second
    assert ee_github_pass.claim_state(first, OWNER, session) is None
    assert ee_github_pass.claim_state(second, OWNER, session)["key"] == "automation"


@pytest.mark.parametrize("state", [None, "", "short", 7, "x" * 201, ["a"], "not-a-state-this-gateway-ever-issued-000"])
def test_a_state_that_was_never_issued_is_nothing(gh, state):
    _real, session = run(_bind_and_state)
    assert ee_github_pass.claim_state(state, OWNER, session) is None
    assert len(json.loads(ee_github_pass.path().read_text())["states"]) == 1  # the real one is still there


def test_the_file_keeps_no_state_value_no_cookie_and_no_secret(gh):
    state, session = run(_bind_and_state)
    p = ee_github_pass.path()
    text = p.read_text()
    assert state not in text and session not in text and stat.S_IMODE(p.stat().st_mode) == 0o600
    doc = json.loads(text)
    (held,) = doc["states"].values()
    assert set(held) == {"binding", "key", "owner", "origin", "session", "at"}
    assert doc["bindings"][BID]["apps"]["automation"] == {"name": "acme-ee-factorycrew-automation", "owner": "acme", "organization": True}


def test_a_restart_keeps_the_pass(gh):
    """Two gateways' worth of requests over one data folder: the second sees what
    the first started, and the state issued before the restart still works."""
    state, session = run(_bind_and_state)

    async def later(g):
        return await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    out = run(later)
    assert [a["state"] for a in out["apps"]] == ["not_finished", "todo", "todo"]
    assert ee_github_pass.claim_state(state, OWNER, session)["binding"] == BID


def test_a_damaged_pass_file_is_kept_aside_not_written_over(gh):
    run(_bind_and_state)
    p = ee_github_pass.path()
    p.write_text("{ this is not json")

    async def later(g):
        return await g.start()

    out = run(later)
    assert [a["state"] for a in out["apps"]] == ["not_finished", "todo", "todo"]
    assert p.with_name(p.name + ".damaged").read_text() == "{ this is not json"
    assert json.loads(p.read_text())["version"] == 1


def test_an_app_whose_return_is_being_handled_gets_no_second_form(gh):
    """While GitHub's return for an App is being handled, a start moves on to the
    next App; it does not hand out another form for the same one."""
    async def flow(g):
        await g.bind()
        await g.start()
        ee_github_pass.change(lambda doc: ee_github_pass.app_record(doc, BID, "automation").update(exchanging_at=gh["now"]))
        during = await g.start()
        gh["now"] += ee_github_pass.EXCHANGE_SECS + 1  # the return died without a word: the App is open again
        return during, await g.start()

    during, after = run(flow)
    assert json.loads(during["next"]["manifest"])["name"] == "acme-ee-factorycrew-triager"
    assert during["apps"][0]["state"] == "not_finished"
    assert json.loads(after["next"]["manifest"])["name"] == "acme-ee-factorycrew-automation"


def test_a_crew_added_between_two_looks_does_not_mix_up_the_apps(gh, monkeypatch):
    """The App a form is for and the App its state is recorded for are read in
    one look at the crews, whatever the crew list does meanwhile."""
    seen = []

    def crews(entry):
        seen.append(1)
        return [CREW] if len(seen) % 2 == 0 else []  # the list changes on every read

    monkeypatch.setattr(ee_repo_state, "_crews", crews)

    async def flow(g):
        await g.bind()
        out = await g.start()
        return out, json.loads(ee_github_pass.path().read_text())

    out, doc = run(flow)
    (held,) = doc["states"].values()
    assert held["key"] == "automation" and json.loads(out["next"]["manifest"])["name"] == "acme-ee-factorycrew-automation"


def test_what_a_record_says_is_what_the_page_sees(gh):
    """The states the later steps write (created, installed, refused) are read
    from the App's record; this module only shows them."""
    async def flow(g):
        await g.bind()
        await g.start()

        def put(doc):
            ee_github_pass.app_record(doc, BID, "automation").update(app_id=11, slug="acme-ee-automation", at="2026-11-08T00:00:00+00:00")
            ee_github_pass.app_record(doc, BID, "triager").update(
                app_id=12, slug="acme-ee-triager", owner="acme", organization=True, install="refused_other_repo",
                other_repos=["acme/other", 7])
            ee_github_pass.app_record(doc, BID, "merger").update(app_id=13, slug="acme-ee-merger", problem="store_failed")

        ee_github_pass.change(put)
        return await g.call("GET", "/accounts/github/pass", query={"binding": BID})

    out = run(flow)
    auto, triager, merger = out["apps"]
    assert (out["created"], out["total"]) == (3, 3)
    assert auto["state"] == "waiting_install" and auto["login"] == "acme-ee-automation[bot]"
    assert auto["install_url"] == "https://github.com/apps/acme-ee-automation/installations/new"
    assert triager["state"] == "refused_other_repo" and triager["other_repos"] == ["acme/other"]
    assert triager["settings_url"] == "https://github.com/organizations/acme/settings/apps/acme-ee-triager"
    assert merger["state"] == "key_lost" and merger["problem"] == "store_failed"


def test_an_account_that_is_already_set_is_ready_and_gets_no_form(gh):
    async def flow(g):
        await g.bind()
        for role in ("automation", "triager", "merger"):
            await g.call("POST", f"/credentials/gh-{role}-key/secret", {"value": "-----BEGIN KEY-----\nx\n-----END KEY-----\n"})
            await g.call("PUT", f"/credentials/gh-{role}", {"kind": "github-app", "app_id": 5, "installation_id": 6,
                                                            "private_key": f"gh-{role}-key"})
        await g.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "acme/factorycrew",
                                                 "roles": {r: f"gh-{r}" for r in ("automation", "triager", "merger")}})
        return await g.start()

    out = run(flow)
    assert (out["created"], out["total"]) == (3, 3) and "next" not in out
    assert {a["state"] for a in out["apps"]} == {"ready"}
    assert gh["reads"] == []  # nothing left to create: GitHub is not asked anything


# ------------------------------------------------------------------ refusals


def test_only_the_owner_starts_or_reads_a_pass(gh):
    async def flow(g):
        await g.bind()
        out = []
        for caller in ("crew", "app", "somebody"):
            out.append(await g.start(caller=caller, status=403))
            out.append(await g.call("GET", "/accounts/github/pass", query={"binding": BID}, caller=caller, status=403))
        return out

    assert len(run(flow)) == 6  # each one a 403
    assert not ee_github_pass.path().exists()


def test_a_form_post_is_refused(gh):
    """A cross-site form cannot send JSON: the start is JSON only."""
    async def flow(g):
        await g.bind()
        resp = await g.client.post(BASE + "/accounts/github/pass", data={"binding": BID, "origin": g.origin},
                                   headers={"X-Test-Caller": "owner"})
        return resp.status, await resp.json()

    status, out = run(flow)
    assert (status, out["error"]) == (415, "json_required")


def test_the_refusals_of_a_start(gh, monkeypatch):
    async def flow(g):
        await g.call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await g.call("PUT", "/bindings/gl", {"forge": "stand", "project": "group/project"})
        out = [await g.call("POST", "/accounts/github/pass", {"binding": "gl", "origin": g.origin}, status=409),
               await g.call("POST", "/accounts/github/pass", {"binding": "nope", "origin": g.origin}, status=404),
               await g.call("POST", "/accounts/github/pass", {"binding": BID, "origin": g.origin, "role": "merger"}, status=400),
               await g.call("GET", "/accounts/github/pass", query={"binding": "gl"}, status=409)]
        await g.bind()
        monkeypatch.setattr(ee_setup_routes, "_can_sign_app_jwt", lambda: False)
        out.append(await g.start(status=409))
        return out

    assert [o["error"] for o in run(flow)] == [
        "forge_unsupported", "binding_not_found", "bad_request", "forge_unsupported", "github_app_unsupported"]


def test_the_merger_app_is_not_started_without_a_vault(gh, monkeypatch):
    """Its key may only go into the vault; with none, the form is never handed out."""
    monkeypatch.setattr(ee_connect, "_has_vault", lambda: False)

    async def flow(g):
        await g.bind()
        await g.start()  # automation: a file is fine

        def created(doc):
            ee_github_pass.app_record(doc, BID, "automation").update(app_id=11, slug="a")
            ee_github_pass.app_record(doc, BID, "triager").update(app_id=12, slug="t")

        ee_github_pass.change(created)
        return await g.start(status=409)

    assert run(flow)["error"] == "no_vault"

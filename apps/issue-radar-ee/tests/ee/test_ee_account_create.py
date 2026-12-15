"""Accounts the app creates on GitLab: the forge write helper, ``POST
/accounts/plan`` and ``POST /accounts/create`` (``ee_forge_write``,
``ee_account_create``).

The gateway and its auth are those of ``test_ee_setup_routes``; every answer
passes through its ``call``, which fails the test when a secret appears in it.
GitLab is a hand-written fake (:class:`Forge`): nothing here was tried on a
real GitLab.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import stat
import unittest.mock
import urllib.error
import urllib.request
import urllib.response
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote

import pytest
from aiohttp import web

from kirocrew_ee.issue_radar.backend import (
    crew_store,
    ee_account_create,
    ee_account_record,
    ee_connect,
    ee_creds,
    ee_forge_write,
    ee_permissions,
    ee_setup_routes,
    gitlab_client,
    identity,
    provider,
    store,
)

from . import test_ee_setup_routes as base
from .test_ee_connect import _leaks, _vault, cgw  # noqa: F401 - cgw is a fixture
from .test_ee_setup_routes import HOST, gw, run  # noqa: F401 - gw is a fixture

OP = "glpat-op-0001"  # the person: user id 1, login ee-operator
PROJECT = "ee-probe/calc"


MADE = tuple(f"glpat-made-{n:04d}" for n in range(1, 10))  # the tokens the fake GitLab creates, in order
ECHO = "glpat-echo-8888"  # a token-shaped string inside a refusal of the fake GitLab


class Forge:
    """GitLab as the person's token reads it and writes to it. Fields are what a test changes."""

    def __init__(self, host: str = HOST) -> None:
        self.host = host
        self.base = f"https://{host}"  # where every request must go; a test of `via` sets the proxy's address
        self.bot = False  # the stored "person's" token is an access token's bot
        self.scopes: list[str] | None = ["api"]
        self.project_level = 50  # the person's level in the project
        self.group_level: int | None = 50  # in the group that holds it; None = not a member
        self.namespace = {"id": 7, "kind": "group", "full_path": "ee-probe"}
        self.plan: dict = {}  # GET /namespaces/<root>
        self.group: dict = {}  # GET /groups/<root>
        self.gets: list[str] = []
        self.writes: list[tuple[str, str, dict | None]] = []  # (method, path, body)
        self.tokens: dict[str, dict] = {}  # value -> what was created
        self.refuse: list[tuple[int, bytes]] = []  # answers to the next creates, in order
        self.last_day: str | None = None  # the longest life this GitLab allows
        self.revoke_status = 204
        self.rotate_status = 200  # #517: what GitLab answers to a token rotating itself
        self.list_status = 200  # what GitLab answers to listing the access tokens
        self.page_size = 100  # how many tokens it lists per page, whatever was asked
        self.group_path = "ee-probe"  # the full path of group 7, as the person reads it
        self.answer: dict | None = None  # the body of a successful create, when a test replaces it
        self.meanwhile = None  # called while a create is on its way

    def _live(self, value) -> dict | None:
        made = self.tokens.get(value)
        return made if made and not made["revoked"] else None

    def http_get(self, url, headers):
        assert url.startswith(f"{self.base}/api/v4/"), url
        who = headers.get("PRIVATE-TOKEN")
        made = self._live(who)
        if who != OP and made is None:
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        path = unquote(url.split("/api/v4/", 1)[1])
        self.gets.append(path)

        def ok(doc):
            return 200, {}, json.dumps(doc).encode()

        if made is not None:  # an access token the app created, reading about itself
            if path == "user":
                return ok({"id": 1000 + made["id"], "username": made["bot"], "name": made["name"], "bot": True})
            if path == "personal_access_tokens/self":
                return ok({"id": made["id"], "expires_at": made["expires_at"], "scopes": made["scopes"]})
            if path == "groups/7":
                return ok({"full_path": "ee-probe"})
            if path == "projects/42":
                return ok({"path_with_namespace": PROJECT})
            if path.startswith(("groups/7/members/", "projects/42/members/")):
                return ok({"access_level": made["access_level"]})
            raise AssertionError(path)
        if path == "user":
            return ok({"id": 1, "username": "group_7_bot_ab12" if self.bot else "ee-operator", "bot": self.bot})
        if path == "personal_access_tokens/self":
            return ok({"id": 9001, "expires_at": "2027-01-01",
                       **({"scopes": self.scopes} if self.scopes is not None else {})})
        if path == f"projects/{PROJECT}":
            return ok({"id": 42, "path_with_namespace": PROJECT, "namespace": self.namespace,
                       "permissions": {"project_access": {"access_level": self.project_level}, "group_access": None}})
        if path == "groups/7/members/all/1":
            if self.group_level is None:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return ok({"id": 1, "access_level": self.group_level})
        one = re.fullmatch(r"(groups/7|projects/42)/access_tokens/(\d+)", path)
        if one:  # one access token of the group or project, by its ID
            if self.list_status != 200:
                raise urllib.error.HTTPError(url, self.list_status, "No", {}, None)
            for t in self.tokens.values():
                if t["where"] == one.group(1) and t["id"] == int(one.group(2)):
                    return ok({"id": t["id"], "name": t["name"], "revoked": t["revoked"], "active": not t["revoked"]})
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if path.split("?")[0] in ("groups/7/access_tokens", "projects/42/access_tokens"):
            if self.list_status != 200:
                raise urllib.error.HTTPError(url, self.list_status, "No", {}, None)
            where = path.split("/access_tokens")[0]
            page = int(parse_qs(path.split("?", 1)[1])["page"][0]) if "?" in path else 1
            every = [{"id": t["id"], "name": t["name"], "revoked": t["revoked"], "active": not t["revoked"],
                      "scopes": t["scopes"]} for t in self.tokens.values() if t["where"] == where]
            size = self.page_size
            more = {"x-next-page": str(page + 1)} if page * size < len(every) else {}
            return 200, more, json.dumps(every[(page - 1) * size:page * size]).encode()
        if path == "groups/7":
            return ok({"id": 7, "full_path": self.group_path})
        if path == "projects/42":
            return ok({"id": 42, "path_with_namespace": PROJECT})
        if re.fullmatch(r"(groups|projects)/\d+", path):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if path == "namespaces/ee-probe":
            return ok(self.plan)
        if path == "groups/ee-probe":
            return ok(self.group)
        raise AssertionError(path)

    def send(self, req):
        """``ee_forge_write._send``: create and revoke access tokens."""
        assert req.full_url.startswith(f"{self.base}/api/v4/"), req.full_url
        path = req.full_url.split("/api/v4/", 1)[1]
        body = json.loads(req.data) if req.data else None
        self.writes.append((req.get_method(), path, body))
        if path == "personal_access_tokens/self/rotate":  # #517: a token rotates itself
            made = self._live(req.get_header("Private-token"))
            if made is None:
                return 401, b'{"message": "401 Unauthorized"}'
            if self.rotate_status != 200:
                return self.rotate_status, b'{"message": "no"}'
            if self.last_day and body["expires_at"] > self.last_day:
                after = (datetime.strptime(self.last_day, "%Y-%m-%d") + timedelta(days=1)).date()
                return 400, json.dumps({"message": f"400 Bad request - expires_at {body['expires_at']} must be before "
                                                   f"{after}; {ECHO}"}).encode()
            n = len(self.tokens) + 1
            value = MADE[n - 1]
            made["revoked"] = True
            self.tokens[value] = {**made, "id": 100 + n, "revoked": False, "expires_at": body["expires_at"]}
            return 200, json.dumps({"id": 100 + n, "token": value, "expires_at": body["expires_at"],
                                    "active": True, "revoked": False}).encode()
        if req.get_header("Private-token") != OP:
            return 401, b'{"message": "401 Unauthorized"}'
        where, _, rest = path.partition("/access_tokens")
        assert where in ("groups/7", "projects/42"), path
        if req.get_method() == "DELETE":
            for made in self.tokens.values():
                if rest == f"/{made['id']}" and made["where"] == where and self.revoke_status == 204:
                    made["revoked"] = True
            return self.revoke_status, b""
        assert req.get_method() == "POST" and rest == ""
        if self.refuse:
            return self.refuse.pop(0)
        if self.last_day and body["expires_at"] > self.last_day:
            after = (datetime.strptime(self.last_day, "%Y-%m-%d") + timedelta(days=1)).date()
            # Like a refusal that quotes what was asked next to the limit.
            return 400, json.dumps({"message": f"400 Bad request - expires_at {body['expires_at']} must be before "
                                               f"{after}; {ECHO}"}).encode()
        if self.meanwhile:
            self.meanwhile()  # what somebody else does on this gateway while GitLab makes the token
        n = len(self.tokens) + 1
        value = MADE[n - 1]
        self.tokens[value] = {"id": 100 + n, "where": where, "revoked": False,
                              "bot": f"{where.replace('s/', '_')}_bot_{n:04x}", **body}
        made = {"id": 100 + n, "token": value, "user_id": 1100 + n, "name": body["name"], "scopes": body["scopes"],
                "access_level": body["access_level"], "expires_at": body["expires_at"], "active": True, "revoked": False}
        return 201, json.dumps(made if self.answer is None else self.answer).encode()

    @property
    def creates(self) -> list[tuple[str, dict]]:
        return [(path, body) for method, path, body in self.writes if method == "POST"]


#: The mark of a release before #568 (built in two parts, so the code has no such word).
MARK = "not-" "on-this-gateway"


@pytest.fixture
def forge(cgw, monkeypatch):  # noqa: F811
    f = Forge()
    f.fixture_get = ee_setup_routes._http_get  # the fixture's fake, which knows the role tokens
    f.gw = cgw
    monkeypatch.setattr(ee_setup_routes, "_http_get", f.http_get)
    monkeypatch.setattr(ee_forge_write, "_send", f.send)
    # ``call`` fails a test whose answer carries one of these.
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, *MADE, ECHO))
    f.audit = []
    monkeypatch.setattr(ee_setup_routes, "_audit", lambda op, outcome, **kw: f.audit.append((op, outcome, kw)))
    return f


async def _connected(call, *, operator=True):
    """A forge with the person's token and one connected repository, no role accounts."""
    await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
    if operator:
        await call("POST", "/credentials/stand-operator/secret", {"value": OP, "forge": "stand"})
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"}})
    await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": PROJECT})


def _plan(forge, body=None, *, operator=True, status=200):  # noqa: ARG001 - forge: the fake must be installed
    async def flow(call):
        await _connected(call, operator=operator)
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"} if body is None else body, status=status)

    return run(flow)


# ------------------------------------------------------------------ helper


def test_the_write_helper_gives_the_answer_to_its_caller_only(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    sent = []

    def send(req):
        sent.append(req)
        return 201, b'{"id": 58, "token": "glpat-made-7777"}'

    monkeypatch.setattr(ee_forge_write, "_send", send)
    answer = ee_forge_write.forge_write("POST", "gitlab.example.com", "/api/v4/groups/7/access_tokens",
                                        {"PRIVATE-TOKEN": OP}, {"name": "ee-automation"})
    assert answer.ok and answer.json()["token"] == "glpat-made-7777"
    assert "glpat-made-7777" not in repr(answer) and "glpat-made-7777" not in str(answer)
    req = sent[0]
    assert req.full_url == "https://gitlab.example.com/api/v4/groups/7/access_tokens" and req.get_method() == "POST"
    assert json.loads(req.data) == {"name": "ee-automation"} and req.get_header("Content-type") == "application/json"
    assert not _leaks(caplog, ("glpat-made-7777", OP))


def test_a_refusal_is_an_answer_and_its_body_is_in_no_exception_or_log(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    body = b'{"message": "expires_at glpat-echo-8888"}'

    def refused(req):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, _Body(body))

    monkeypatch.setattr(ee_creds, "open_no_redirect", lambda req, timeout: refused(req))
    answer = ee_forge_write.forge_write("POST", "gitlab.example.com", "/api/v4/x", {"PRIVATE-TOKEN": OP}, {})
    assert answer.status == 400 and not answer.ok and "glpat-echo-8888" in answer.text()
    assert "glpat-echo-8888" not in repr(answer)
    assert not _leaks(caplog, ("glpat-echo-8888", OP))


class _Body:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def read(self, _n=-1):
        return self.data

    def close(self):
        pass


@pytest.mark.parametrize(("exc", "kind"), [
    (urllib.error.URLError("glpat-echo-8888 https://gitlab.example.com/secret"), "unreachable"),
    (TimeoutError("glpat-echo-8888"), "unreachable"),
    (ee_creds.RedirectRefused("https://gitlab.example.com/a", 302, "https://evil.example.com/?t=glpat-echo-8888", {}, None),
     "redirect"),
])
def test_no_answer_raises_without_anything_the_forge_or_the_request_carried(monkeypatch, caplog, exc, kind):
    caplog.set_level(logging.DEBUG)

    def fail(_req):
        raise exc

    monkeypatch.setattr(ee_forge_write, "_send", fail)
    with pytest.raises(ee_forge_write.ForgeWriteError) as raised:
        ee_forge_write.forge_write("DELETE", "gitlab.example.com", "/api/v4/x", {"PRIVATE-TOKEN": OP})
    err = raised.value
    assert err.kind == kind and err.host == "gitlab.example.com"
    shown = str(err) + repr(err) + repr(err.__cause__) + repr(err.__context__ if not err.__suppress_context__ else "")
    assert "glpat" not in shown and "evil" not in shown and "secret" not in shown
    assert not _leaks(caplog, ("glpat-echo-8888", OP))


@pytest.mark.parametrize(("method", "host", "path"), [
    ("GET", "gitlab.example.com", "/api/v4/x"),
    ("PUT", "gitlab.example.com", "/api/v4/x"),
    ("POST", "gitlab.example.com/evil", "/api/v4/x"),
    ("POST", "user@gitlab.example.com", "/api/v4/x"),
    ("POST", "gitlab.example.com", "api/v4/x"),
    ("POST", "gitlab.example.com", "/api/v4/x\r\nHost: evil.example.com"),
])
def test_the_helper_sends_only_post_and_delete_to_a_plain_host(monkeypatch, method, host, path):
    monkeypatch.setattr(ee_forge_write, "_send", lambda _req: pytest.fail("sent"))
    with pytest.raises(ValueError):
        ee_forge_write.forge_write(method, host, path, {})


@pytest.mark.parametrize("headers", [
    {"PRIVATE-TOKEN": "glpat-echo-8888\nX-Evil: 1"},  # http.client would quote it in its error
    {"PRIVATE-TOKEN": "glpat-echo-8888\x00"},
    {"PRIVATE-TOKEN": "glpat-écho-8888"},
    {"X-Evil\r\nPRIVATE-TOKEN": "glpat-echo-8888"},
    {"PRIVATE-TOKEN": b"glpat-echo-8888"},
])
def test_a_header_the_http_library_would_refuse_is_refused_first_without_quoting_it(monkeypatch, headers):
    monkeypatch.setattr(ee_forge_write, "_send", lambda _req: pytest.fail("sent"))
    with pytest.raises(ValueError) as raised:
        ee_forge_write.forge_write("POST", "gitlab.example.com", "/api/v4/x", headers, {})
    assert "glpat" not in str(raised.value) and "Evil" not in str(raised.value)


@pytest.mark.parametrize("exc", [
    http.client.BadStatusLine("HTTP/1.1 200 glpat-echo-8888"),
    http.client.IncompleteRead(b'{"token": "glpat-echo-8888"', 10),
    http.client.RemoteDisconnected("glpat-echo-8888"),
])
def test_a_broken_answer_raises_without_what_the_forge_sent(monkeypatch, caplog, exc):
    caplog.set_level(logging.DEBUG)

    def fail(_req):
        raise exc

    monkeypatch.setattr(ee_forge_write, "_send", fail)
    with pytest.raises(ee_forge_write.ForgeWriteError) as raised:
        ee_forge_write.forge_write("POST", "gitlab.example.com", "/api/v4/x", {"PRIVATE-TOKEN": OP}, {})
    err = raised.value
    assert err.kind == "unreachable" and "glpat" not in str(err) + repr(err) and err.__suppress_context__
    assert not _leaks(caplog, ("glpat-echo-8888", OP))


@pytest.mark.usefixtures("real_http_seams")  # the real helper, on an opener that answers here
def test_the_helper_does_not_follow_a_redirect(monkeypatch):
    seen = []

    class Handler(urllib.request.HTTPSHandler):  # replaces the real one: nothing leaves the test
        def https_open(self, req):
            seen.append(req.full_url)
            headers = http.client.HTTPMessage()
            headers["Location"] = "https://evil.example.com/x"
            resp = urllib.response.addinfourl(_Body(b""), headers, req.full_url, 302)
            resp.msg = "Found"
            return resp

    opener = urllib.request.build_opener(Handler, ee_creds._NoRedirect)
    monkeypatch.setattr(ee_creds, "_NO_REDIRECT_OPENER", opener)
    with pytest.raises(ee_forge_write.ForgeWriteError) as raised:
        ee_forge_write.forge_write("POST", "gitlab.example.com", "/api/v4/x", {"PRIVATE-TOKEN": OP}, {})
    assert raised.value.kind == "redirect" and seen == ["https://gitlab.example.com/api/v4/x"]


# -------------------------------------------------------------------- plan


ROWS = [
    {"role": "automation", "name": "ee-automation", "access": "Developer", "scopes": ["api"], "exists": False},
    {"role": "triager", "name": "ee-triager", "access": "Reporter", "scopes": ["api"], "exists": False},
    {"role": "merger", "name": "ee-merger", "access": "Maintainer", "scopes": ["api"], "exists": False},
]


def test_the_role_table_is_what_the_setup_page_tells_a_person_to_create():
    """``GITLAB_ROLES`` in setupCopy.ts: the two must name the same accounts. The
    level and the scopes of both come from the one permission table (#48), so
    the page's file only has to carry the same names."""
    copy = Path(ee_account_create.__file__).resolve().parents[4] / "ui" / "issue-radar-ee" / "ee" / "setupCopy.ts"
    if not copy.is_file():
        pytest.skip(f"no setupCopy.ts at {copy}")
    text = copy.read_text()
    for role, (name, level, scopes) in ee_account_create.ROLE_TABLE.items():
        line = next(ln for ln in text.splitlines() if ln.strip().startswith(f"{role}:") and f"name: '{name}'" in ln
                    or (role == "merger" and ln.strip() == "merger: {"))
        block = text[text.index(line):][:400]
        assert f"name: '{name}'" in block and f"level: `${{P.{role}.gitlab.level_name}}" in block.replace("${MERGER_LEVEL}", "${P.merger.gitlab.level_name}")
        assert f"scopes: gitlabScopes('{role}')" in block
        assert (level, list(scopes)) == (ee_permissions.gitlab_level(role), ee_permissions.TABLE[role]["gitlab"]["scopes"])
    name, level, scopes = ee_account_create.CREW
    assert "crew: { name: 'ee-crew-<name>', level: P.crew.gitlab.level_name, scopes: gitlabScopes('crew')" in text
    assert (name, level, scopes) == ("ee-crew-{name}", 30, ("api", "write_repository"))
    assert (level, list(scopes)) == (ee_permissions.gitlab_level("crew"), ee_permissions.TABLE["crew"]["gitlab"]["scopes"])


def test_an_owner_of_the_group_gets_group_tokens(forge):
    out = _plan(forge)
    assert out == {"can_create": True, "as": {"login": "ee-operator", "access": "Owner"}, "scope": "group",
                   "scoped_to": "ee-probe", "expires_at": "2027-11-08", "accounts": ROWS}


@pytest.mark.parametrize(("level", "access"), [(40, "Maintainer"), (50, "Owner")])
def test_a_maintainer_or_owner_of_the_project_only_gets_project_tokens(forge, level, access):
    forge.project_level, forge.group_level = level, None
    out = _plan(forge)
    assert out == {"can_create": True, "as": {"login": "ee-operator", "access": access}, "scope": "project",
                   "scoped_to": PROJECT, "expires_at": "2027-11-08", "accounts": ROWS}


def test_a_maintainer_of_the_group_is_not_its_owner(forge):
    forge.project_level, forge.group_level = 40, 40
    assert _plan(forge)["scope"] == "project"


def test_a_project_in_a_personal_namespace_gets_project_tokens(forge):
    forge.namespace = {"id": 1, "kind": "user", "full_path": "ee-operator"}
    out = _plan(forge)
    assert out["scope"] == "project" and "groups/7/members/all/1" not in forge.gets


def _cannot(out, reason, access="absent"):
    """A refusal, exactly. *access*: the person's real role when it was read
    (``as`` is then in the answer), else ``as`` must be absent."""
    who = {} if access == "absent" else {"as": {"login": "ee-operator", "access": access}}
    assert out == {"can_create": False, "reason": reason, "accounts": ROWS, **who}


@pytest.mark.parametrize(("level", "role"), [(30, "Developer"), (20, "Reporter"), (10, "Guest"), (0, None)])
def test_a_role_below_maintainer_cannot_create_and_is_named(forge, level, role):
    """The page says "You are a Developer of …": the real role, not a guess."""
    forge.project_level, forge.group_level = level, level
    _cannot(_plan(forge), "not_maintainer", role)


def test_a_bot_token_as_the_operator_cannot_create(forge):
    forge.bot = True
    _cannot(_plan(forge), "operator_not_a_person")


def test_a_token_without_api_cannot_create(forge):
    forge.scopes = ["read_api", "read_repository"]
    _cannot(_plan(forge), "token_scope")


def test_scopes_that_cannot_be_read_do_not_refuse(forge):
    forge.scopes = None
    assert _plan(forge)["can_create"] is True


def _on_gitlab_com(monkeypatch, plan: dict, *, group_level: int | None = 50, project_level: int = 50):
    """``(plan's answer, the fake)`` for a repository on gitlab.com whose top group answers *plan*."""
    f = Forge("gitlab.com")
    f.plan, f.group_level, f.project_level = plan, group_level, project_level
    monkeypatch.setattr(ee_setup_routes, "_http_get", f.http_get)

    async def flow(call):
        await call("PUT", "/forges/gl", {"kind": "gitlab", "host": "gitlab.com"})
        await call("POST", "/credentials/gl-operator/secret", {"value": OP, "forge": "gl"})
        await call("PUT", "/forges/gl", {"kind": "gitlab", "host": "gitlab.com", "roles": {"operator": "gl-operator"}})
        await call("PUT", "/bindings/gl-calc", {"forge": "gl", "project": PROJECT})
        return await call("POST", "/accounts/plan", {"binding": "gl-calc"})

    return run(flow), f


@pytest.mark.parametrize("plan", [{"plan": "free", "trial": False}, {"plan": "ultimate", "trial": True}])
def test_gitlab_com_free_or_a_trial_cannot_create(cgw, monkeypatch, plan):  # noqa: F811
    _cannot(_on_gitlab_com(monkeypatch, plan)[0], "plan_has_no_tokens", "Owner")


def test_a_maintainer_on_gitlab_com_free_cannot_create_either(cgw, monkeypatch):  # noqa: F811
    out, _f = _on_gitlab_com(monkeypatch, {"plan": "free", "trial": False}, group_level=None, project_level=40)
    _cannot(out, "plan_has_no_tokens", "Maintainer")


def test_a_paid_gitlab_com_group_can_create(cgw, monkeypatch):  # noqa: F811
    out, f = _on_gitlab_com(monkeypatch, {"plan": "premium", "trial": False})
    assert out["can_create"] is True and out["scope"] == "group" and "namespaces/ee-probe" in f.gets


def test_a_plan_gitlab_com_does_not_show_is_not_a_refusal(cgw, monkeypatch):  # noqa: F811
    """Known limit: such a person is refused by create, not by plan."""
    out, _f = _on_gitlab_com(monkeypatch, {"id": 7}, group_level=None, project_level=40)
    assert out["can_create"] is True and out["scope"] == "project"


def test_a_self_hosted_gitlab_is_not_asked_its_plan(forge):
    assert _plan(forge)["can_create"] is True and "namespaces/ee-probe" not in forge.gets


def test_creation_switched_off_in_the_group_cannot_create(forge):
    forge.group = {"id": 7, "resource_access_token_creation_allowed": False}
    _cannot(_plan(forge), "tokens_disabled", "Owner")


def test_a_github_forge_is_unsupported_here(cgw, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ee_setup_routes, "_http_get", lambda *_a: pytest.fail("a forge was called"))
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)

    async def flow(call):
        await call("PUT", "/forges/github", {"kind": "github"})
        await call("PUT", "/bindings/gh-calc", {"forge": "github", "project": "northwind/calc"})
        return await call("POST", "/accounts/plan", {"binding": "gh-calc"})

    assert run(flow) == {"can_create": False, "reason": "forge_unsupported", "accounts": []}


def test_without_a_stored_token_of_the_person_nothing_can_be_created(forge, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    _cannot(_plan(forge, operator=False), "unknown")
    assert forge.gets == []  # and nothing is asked under another login


def test_a_refused_token_of_the_person_cannot_create(forge, monkeypatch):
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, "glpat-gone-0000"))

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await call("POST", "/credentials/stand-operator/secret", {"value": "glpat-gone-0000", "forge": "stand"})
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"}})
        monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": PROJECT})
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"})

    _cannot(run(flow), "unknown")


def test_an_unreachable_forge_is_an_error_not_a_reason(forge, monkeypatch):
    async def flow(call):
        await _connected(call)

        def down(url, _headers):
            raise urllib.error.URLError(f"no route to {url}")

        monkeypatch.setattr(ee_setup_routes, "_http_get", down)
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"}, status=502)

    out = run(flow)
    assert out["error"] == "forge_error" and "api/v4" not in out["message"]


def _plan_with(forge, monkeypatch, answer):
    """Plan's answer when *answer(url, headers)* replaces the fake's read where it returns or raises something."""
    def http_get(url, headers):
        got = answer(url, headers)
        return forge.http_get(url, headers) if got is None else got

    async def flow(call):
        await _connected(call)
        monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"}, status=502)

    return run(flow)


@pytest.mark.parametrize("path", ["/user", "/personal_access_tokens/self", "/projects/ee-probe%2Fcalc",
                                  "/groups/7/members/all/1", "/groups/ee-probe"])
@pytest.mark.parametrize("failure", [
    urllib.error.HTTPError("u", 500, "glpat-echo-8888", {}, None),
    urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None),
    ee_creds.RedirectRefused("https://gitlab.stand.test/a", 302, "https://evil.example.com/?t=glpat-echo-8888", {}, None),
    http.client.IncompleteRead(b"glpat-echo-8888"),
])
def test_a_read_that_says_nothing_is_an_error_never_a_yes_or_a_no(forge, monkeypatch, path, failure):
    """A 5xx on the group's settings must not read as "creation is allowed", nor one
    on the membership as "not the Owner"."""
    def answer(url, _headers):
        if url.endswith("/api/v4" + path):
            raise failure

    out = _plan_with(forge, monkeypatch, answer)
    assert out["error"] == "forge_error" and "can_create" not in out
    assert "glpat" not in json.dumps(out) and "evil" not in json.dumps(out)


@pytest.mark.parametrize("path", ["/user", "/projects/ee-probe%2Fcalc"])
def test_an_answer_that_is_not_a_json_object_is_an_error(forge, monkeypatch, path):
    def answer(url, _headers):
        return (200, {}, b'["glpat-echo-8888"]') if url.endswith("/api/v4" + path) else None

    out = _plan_with(forge, monkeypatch, answer)
    assert out["error"] == "forge_error" and "glpat" not in json.dumps(out)


@pytest.mark.parametrize("doc", [{"id": True, "username": "x"}, {"id": "1"}])
def test_an_id_that_is_not_a_number_is_not_used(forge, monkeypatch, doc):
    def answer(url, _headers):
        return (200, {}, json.dumps(doc).encode()) if url.endswith("/api/v4/user") else None

    assert _plan_with(forge, monkeypatch, answer)["error"] == "forge_error"


def test_a_code_host_that_is_no_longer_allowed_is_a_reason_not_an_error(forge, monkeypatch):
    async def flow(call):
        await _connected(call)
        monkeypatch.setattr(ee_account_create.gitlab_client, "allowed_hosts", lambda: frozenset())
        forge.gets.clear()
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"})

    _cannot(run(flow), "forge_unsupported")
    assert forge.gets == []


def test_a_stored_value_that_is_not_one_token_is_never_sent(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    odd = "glpat-odd-1111\nglpat-odd-2222"
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, "glpat-odd-1111", "glpat-odd-2222"))
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await call("POST", "/credentials/stand-operator/secret", {"value": odd, "forge": "stand"})
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"}})
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": PROJECT})
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"})

    _cannot(run(flow), "unknown")
    assert forge.gets == [] and not _leaks(caplog, ("glpat-odd-1111", "glpat-odd-2222"))


def test_the_persons_token_is_not_sent_to_another_host(forge, monkeypatch):
    """A forge entry moved to another address: the token stays held to its host."""
    other = "gitlab.other.test"

    async def flow(call):
        await _connected(call)
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["forges"]["stand"]["host"] = other  # as a hand edit of roles.json would
        ee_creds.roles_path().write_text(json.dumps(roles))
        monkeypatch.setattr(ee_setup_routes, "_forge_host_allowed", lambda forge: other)
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"})

    _cannot(run(flow), "unknown")
    assert forge.gets == []


def test_plan_writes_nothing_and_its_answer_and_logs_carry_no_token(forge, caplog):
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        await _connected(call)
        before = {p: p.read_bytes() for p in ee_creds.roles_path().parent.iterdir() if p.is_file()}
        secrets = sorted(p.name for p in ee_creds.secrets_dir().iterdir())
        await call("POST", "/accounts/plan", {"binding": "stand-calc"})
        after = {p: p.read_bytes() for p in ee_creds.roles_path().parent.iterdir() if p.is_file()}
        return before == after and secrets == sorted(p.name for p in ee_creds.secrets_dir().iterdir())

    assert run(flow) is True
    assert not _leaks(caplog, (OP,))


def test_an_account_that_is_set_and_reaches_the_repository_exists(forge, monkeypatch):
    monkeypatch.setitem(base.BOTS, "glpat-auto-0002", ("group_7_bot_ab12", "ee-automation"))
    monkeypatch.setitem(base.BOTS, "glpat-trg-0004", ("project_9_bot_cd34", "ee-triager"))
    monkeypatch.setitem(base.PATHS, "groups/7", "ee-probe")
    monkeypatch.setitem(base.PATHS, "projects/9", "other/thing")

    async def flow(call):
        await _connected(call)
        monkeypatch.setattr(ee_setup_routes, "_http_get", forge.fixture_get)
        for ref, value in (("stand-automation", "glpat-auto-0002"), ("stand-triager", "glpat-trg-0004")):
            await call("POST", f"/credentials/{ref}/secret", {"value": value, "forge": "stand"})
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {
            "operator": "stand-operator", "automation": "stand-automation", "triager": "stand-triager"}})
        for ref in ("stand-automation", "stand-triager"):  # records what each token is limited to
            await call("POST", f"/credentials/{ref}/verify", {"forge": "stand"})
        monkeypatch.setattr(ee_setup_routes, "_http_get", forge.http_get)
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"})

    exists = {a["role"]: a["exists"] for a in run(flow)["accounts"]}
    # automation: a group token of this group; triager: a token of another project; merger: none.
    assert exists == {"automation": True, "triager": False, "merger": False}


def _added_gateway() -> None:
    """A cloud development machine's shape (#470) as a second-gateway bundle leaves it since #568: no
    merger, no triager and no automation named, and both of the repository's switches off."""
    roles = ee_creds.load_roles()
    for holder in (roles["forges"]["stand"], roles["bindings"]["stand-calc"]):
        for role in ("triager", "merger"):
            (holder.get("roles") or {}).pop(role, None)
    roles["bindings"]["stand-calc"].update(merger_off=True, triager_off=True)
    ee_creds.save_roles(roles)


def test_an_added_gateway_plans_all_three_accounts(forge):
    """#568: every row is this gateway's own, so an added gateway plans the triager and the
    merger too (#470 planned automation only)."""
    async def flow(call):
        await _connected(call)
        _added_gateway()
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"})

    out = run(flow)
    assert sorted((a["role"], a["exists"]) for a in out["accounts"]) == [
        ("automation", False), ("merger", False), ("triager", False)]
    assert out["can_create"] is True


def test_a_placeholder_is_never_an_account_that_exists():
    roles = {"credentials": {MARK: {"kind": ee_creds.NOT_CARRIED}},
             "forges": {"stand": {"kind": "gitlab", "host": HOST, "roles": {"merger": MARK}}},
             "bindings": {"stand-calc": {"forge": "stand", "project": PROJECT, "roles": {"merger": MARK}}}}
    assert ee_account_create._row(roles, "stand-calc", identity.MERGER)["exists"] is False


@pytest.mark.parametrize("role", ["merger", "triager"])
def test_create_in_a_row_gives_only_that_repository_the_account(forge, role):
    """Review of !548, round 4: two repositories of the group, neither with the role.
    "Create" in A's row makes A's own account, switched off; B gets nothing, so B does
    not start merging or triaging without anybody turning it on. (A group token made
    by ``POST /accounts/create`` would go onto the code host, for both.)"""
    async def flow(call):
        await _connected(call)
        await _second_repository(call, "ee-probe/site", "stand-site")
        made = await call("POST", f"/bindings/stand-calc/roles/{role}/create")
        return made, await call("GET", "/bindings/stand-site/roles")

    made, other = run(flow)
    roles = _roles(forge)
    ref = made["account"]["ref"]
    assert ref == f"stand-calc-{role}" and roles["bindings"]["stand-calc"]["roles"][role] == ref
    assert role not in (roles["forges"]["stand"].get("roles") or {})
    assert role not in (roles["bindings"]["stand-site"].get("roles") or {})
    mine = next(r for r in made["rows"] if r["role"] == role)
    assert mine["switch"] is False and not mine["on"]
    theirs = next(r for r in other["rows"] if r["role"] == role)
    assert theirs["ref"] != ref  # B keeps what it had: no account of the role


@pytest.mark.parametrize("role", ["merger", "triager"])
def test_create_in_a_row_of_an_added_gateway_makes_the_repositorys_own_account_switched_off(forge, role):
    """#517: "Create" in the Merger or the Triager row of an added gateway: the repository
    gets an account of its own here, the code host gets none, and the switch starts off."""
    async def flow(call):
        await _connected(call)
        _added_gateway()
        return await call("POST", f"/bindings/stand-calc/roles/{role}/create")

    made = run(flow)
    roles = _roles(forge)
    ref = made["account"]["ref"]
    assert ref == f"stand-calc-{role}" and roles["bindings"]["stand-calc"]["roles"][role] == ref
    assert role not in roles["forges"]["stand"]["roles"]  # the other repositories get nothing
    assert len(forge.creates) == 1 and forge.creates[0][0] == "groups/7/access_tokens"
    row = next(r for r in made["rows"] if r["role"] == role)
    assert (row["holding"], row["held"], row["can_create"], row["can_rotate"]) == ("token", True, False, True)
    # Made with the switch off: nothing is merged or triaged here until a person turns it on.
    assert not row["on"] and row["switch"] is False
    assert roles["bindings"]["stand-calc"][f"{role}_off"] is True
    assert ("binding_role_create", "success", {}) in forge.audit


def test_a_second_repository_on_an_added_gateway_gets_three_accounts_and_the_first_keeps_none(forge):
    """#568, done when: on a gateway that got a second-gateway bundle with one repository
    (here ee-probe/site, as the bundle leaves it), a repository of the same host connected
    there later (ee-probe/calc) gets its three rows and three accounts; the first one's merger
    and triager rows still show no account, and the new switches start off."""
    async def flow(call):
        await _connected(call)  # the code host, as the bundle brought it, and ee-probe/calc
        await _second_repository(call, "ee-probe/site", "stand-site")  # the bundle's repository
        plan = await call("POST", "/accounts/plan", {"binding": "stand-calc"})
        made = [await call("POST", f"/bindings/stand-calc/roles/{role}/create")
                for role in ("automation", "merger", "triager")]
        return plan, made, await call("GET", "/bindings/stand-site/roles")

    plan, made, first = run(flow)
    assert sorted(a["role"] for a in plan["accounts"]) == ["automation", "merger", "triager"]
    rows = {r["role"]: r for r in made[-1]["rows"]}
    assert all(rows[r]["holding"] == "token" and rows[r]["held"] for r in ("automation", "merger", "triager"))
    assert not rows["merger"]["on"] and not rows["triager"]["on"]  # made switched off
    calc = _roles(forge)["bindings"]["stand-calc"]
    assert (calc["merger_off"], calc["triager_off"]) == (True, True)
    assert {calc["roles"][r] for r in ("merger", "triager")} == {"stand-calc-merger", "stand-calc-triager"}
    site = {r["role"]: r for r in first["rows"]}
    assert site["merger"]["holding"] == site["triager"]["holding"] == "none"


def test_the_bulk_create_of_an_added_gateway_makes_a_role_here_switched_off(forge):
    """#517: POST /accounts/create no longer refuses a role another gateway runs."""
    async def before(call):  # noqa: ARG001
        _added_gateway()

    out = _create(forge, {"binding": "stand-calc", "role": "triager"}, before=before)
    roles = _roles(forge)
    assert out["ref"].endswith("-triager") and roles["bindings"]["stand-calc"]["triager_off"] is True


def test_create_in_the_app_account_row_of_an_added_gateway_ends_the_notice(forge):
    """#517: an added gateway without automation has the problem in the setup check, with
    the link to the row, and Factory Costs has the same sentence and link; "Create" in the
    automation row makes the account, and both are gone."""
    from kirocrew_ee.issue_radar.backend import ee_costs_read

    async def flow(call):
        await _connected(call)
        _added_gateway()
        before = await call("GET", "/setup/check")
        rows = await call("GET", "/bindings/stand-calc/roles")
        made = await call("POST", "/bindings/stand-calc/roles/automation/create")
        return before, rows, made, await call("GET", "/setup/check")

    before, rows, made, after = run(flow)
    link = "/apps/issue-radar-ee?setup=app-account&repo=ee-probe/calc"
    missing = [p for p in before["problems"] if p.get("binding") == "stand-calc"]
    assert missing == [{"code": "automation_missing", "binding": "stand-calc", "project": PROJECT, "link": link,
                        "where": PROJECT, "where_kind": "repository",  # #538: what the problem is about
                        "message": f"This gateway has no app account for {PROJECT}: Factory Costs and the app's "
                                   "background reads do not work. Create one or paste one"}]
    row = next(r for r in rows["rows"] if r["role"] == "automation")
    assert (row["holding"], row["on"], row["switch"], row["can_create"]) == ("none", False, None, True)
    assert [r["role"] for r in rows["rows"]] == ["merger", "triager", "automation"]
    auto = next(r for r in made["rows"] if r["role"] == "automation")
    assert (auto["holding"], auto["on"], auto["can_rotate"]) == ("token", True, True)
    assert not [p for p in after["problems"] if p.get("binding") == "stand-calc"]
    assert [r["reason"] for r in ee_costs_read.repositories()] == [""]


def test_factory_costs_says_the_sentence_and_links_the_row_without_an_app_account(forge):
    from kirocrew_ee.issue_radar.backend import ee_costs_read

    async def flow(call):
        await _connected(call)
        _added_gateway()

    run(flow)
    (repo,) = ee_costs_read.repositories()
    assert repo["reason"].startswith(f"This gateway has no app account for {PROJECT}: Factory Costs")
    assert repo["fix"] == "/apps/issue-radar-ee?setup=app-account&repo=ee-probe/calc"


def _pasted(forge, monkeypatch, value: str, level: int) -> None:
    """A project access token somebody made on GitLab by hand, with *level* in the project."""
    forge.tokens[value] = {"id": 900 + level, "where": "projects/42", "revoked": False, "bot": f"project_42_bot_{level}",
                           "name": "by-hand", "scopes": ["api"], "access_level": level, "expires_at": "2027-06-01"}
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, value))


def test_a_token_pasted_in_the_app_account_row_works_like_a_created_one(forge, monkeypatch):
    """#517: a pasted token with the rights is stored as the repository's app account and
    ends the notice; one whose account lacks them is refused with the reason, and nothing is stored."""
    _pasted(forge, monkeypatch, "glpat-hand-0030", 30)
    _pasted(forge, monkeypatch, "glpat-hand-0020", 20)

    async def flow(call):
        await _connected(call)
        _added_gateway()
        low = await call("PUT", "/bindings/stand-calc/roles/automation/token", {"value": "glpat-hand-0020"}, status=409)
        stored_after_low = dict(_roles(forge)["credentials"])
        saved = await call("PUT", "/bindings/stand-calc/roles/automation/token", {"value": "glpat-hand-0030"})
        return low, stored_after_low, saved, await call("GET", "/setup/check")

    low, stored_after_low, saved, check = run(flow)
    assert low["error"] == "token_rights" and "Reporter" in low["message"] and "Developer" in low["message"]
    assert "automation-stand-calc" not in stored_after_low
    assert saved["ref"] == "automation-stand-calc" and ee_creds.token("automation-stand-calc").value == "glpat-hand-0030"
    row = next(r for r in saved["rows"] if r["role"] == "automation")
    assert (row["holding"], row["on"], row["readable"]) == ("token", True, True)
    assert not [p for p in check["problems"] if p.get("binding") == "stand-calc"]


@pytest.mark.parametrize("role", ["automation", "triager", "merger"])
def test_rotate_in_a_row_stores_a_new_token_for_the_same_account(forge, caplog, role):
    """#517: "Rotate" makes a new token for the same account (the token rotates itself on
    GitLab, which revokes the old one), stores it in place of the old one, and answers no token."""
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        await _connected(call)
        made = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": role})
        first = await call("GET", "/bindings/stand-calc/roles")
        rotated = await call("POST", f"/bindings/stand-calc/roles/{role}/rotate")
        return made, first, rotated

    made, first, rotated = run(flow)
    ref = made["ref"]
    assert rotated["ref"] == ref and rotated["expires_at"] == "2027-11-08"
    old, new = MADE[0], MADE[1]
    assert forge.tokens[old]["revoked"] is True and forge.tokens[new]["revoked"] is False
    assert forge.tokens[new]["bot"] == forge.tokens[old]["bot"]  # the same account on GitLab
    stored = _vault(forge.gw)["IR_EE_STAND_MERGER"] if role == "merger" else _files()[ref]
    assert stored == new and ee_creds.token(ref).value == new
    before_row = next(r for r in first["rows"] if r["role"] == role)
    after_row = next(r for r in rotated["rows"] if r["role"] == role)
    assert before_row["ref"] == after_row["ref"] == ref and after_row["holding"] == "token"
    assert ("binding_role_rotate", "success", {}) in forge.audit
    _clean(forge, caplog)


def test_rotate_uses_a_shorter_limit_named_by_the_forge(forge, caplog):
    """Review of !548, round 6: a GitLab that caps token lifetimes refuses the first
    rotation's date; Rotate asks again with the day GitLab allows, and stores that token."""
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        await _connected(call)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        forge.last_day = "2027-02-28"
        return await call("POST", "/bindings/stand-calc/roles/automation/rotate")

    out = run(flow)
    asked = [body["expires_at"] for method, path, body in forge.writes if path == "personal_access_tokens/self/rotate"]
    assert asked == ["2027-11-08", "2027-02-28"] and out["expires_at"] == "2027-02-28"
    assert forge.tokens[MADE[0]]["revoked"] is True and _files()["stand-automation"] == MADE[1]
    _clean(forge, caplog)


@pytest.mark.parametrize(("status", "answer", "code", "made"), [(403, 409, "account_create_refused", None), (502, 502, "forge_error", "unknown")])
def test_rotate_tells_a_refusal_from_a_failing_code_host(forge, status, answer, code, made):
    """Review of !548, round 4: a 403 is GitLab saying no; a 5xx may come after the
    rotation was done, so it is not reported as a refusal: whether it rotated is unknown."""
    async def flow(call):
        await _connected(call)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        forge.rotate_status = status
        return await call("POST", "/bindings/stand-calc/roles/automation/rotate", status=answer)

    out = run(flow)
    assert out["error"] == code and out.get("made") == made
    assert ("not known" in out["message"]) is (status >= 500)
    assert _files()["stand-automation"] == MADE[0]  # nothing new stored


def test_a_rotated_token_that_cannot_be_stored_says_so_and_shows_no_token(forge, monkeypatch, caplog):
    """Review of !548, round 3: GitLab revokes the old token at once, so a store that fails
    after the rotation must say the account has no working token here, and the new
    token is in no answer, log line or audit record (even when the error quotes it)."""
    caplog.set_level(logging.DEBUG)

    async def flow(call):
        await _connected(call)
        made = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})

        def boom(*_a, **_kw):
            raise OSError(28, f"No space left on device ({MADE[1]})")

        monkeypatch.setattr(ee_creds, "_write_private", _fail_for_secret(boom))
        return made, await call("POST", "/bindings/stand-calc/roles/automation/rotate", status=500)

    made, out = run(flow)
    old, new = MADE[0], MADE[1]
    assert out["error"] == "account_not_stored" and "old token no longer works" in out["message"]
    assert forge.tokens[old]["revoked"] is True and forge.tokens[new]["revoked"] is False
    assert new not in json.dumps(out) and not _leaks(caplog, (new,)) and new not in repr(forge.audit)
    assert ee_creds.held(new) is None and _files()[made["ref"]] == old  # the old token stays where it was


@pytest.mark.parametrize("spec", [{"kind": "file", "path": "SECRETS/secrets.yaml", "key": "automation"},
                                  {"kind": "env", "var": "AUTOMATION_TOKEN"}], ids=["shared-file", "env"])
def test_rotate_refuses_a_secret_the_app_does_not_keep_in_its_own_place(forge, spec):
    """Review of !548: rotation revokes the old token at once, so only a secret the app keeps
    in its own place for this role alone is rotated; the row offers no Rotate for any other."""
    async def flow(call):
        await _connected(call)
        made = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        roles = ee_creds.load_roles()
        shared = ee_creds.secrets_dir() / "secrets.yaml"
        if spec.get("path"):
            shared.write_text(f"automation: {MADE[0]}\n")
            shared.chmod(0o600)
        roles["credentials"][made["ref"]] = {k: (str(shared) if v == "SECRETS/secrets.yaml" else v) for k, v in spec.items()}
        ee_creds.save_roles(roles)
        rows = await call("GET", "/bindings/stand-calc/roles")
        refused = await call("POST", "/bindings/stand-calc/roles/automation/rotate", status=409)
        return rows, refused

    rows, refused = run(flow)
    assert next(r for r in rows["rows"] if r["role"] == "automation")["can_rotate"] is False
    assert refused["error"] == "credential_not_stored_here"
    assert not [w for w in forge.writes if w[1] == "personal_access_tokens/self/rotate"]


def test_rotate_refuses_a_token_another_role_uses_too(forge):
    async def flow(call):
        await _connected(call)
        made = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        roles = ee_creds.load_roles()
        roles["bindings"]["stand-calc"].setdefault("roles", {})["triager"] = made["ref"]
        ee_creds.save_roles(roles)
        return await call("POST", "/bindings/stand-calc/roles/automation/rotate", status=409)

    assert run(flow)["error"] == "credential_not_stored_here"
    assert not [w for w in forge.writes if w[1] == "personal_access_tokens/self/rotate"]


def test_a_pasted_merger_token_of_a_developer_is_taken(forge, monkeypatch):
    """Review of !548: a merger is a Developer on Premium and Ultimate; the edition is not
    known at Save, so a Developer's token is not refused (a Reporter's is)."""
    _pasted(forge, monkeypatch, "glpat-hand-0030", 30)
    _pasted(forge, monkeypatch, "glpat-hand-0020", 20)

    async def flow(call):
        await _connected(call)
        _added_gateway()
        low = await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": "glpat-hand-0020"}, status=409)
        return low, await call("PUT", "/bindings/stand-calc/roles/merger/token", {"value": "glpat-hand-0030"})

    low, saved = run(flow)
    assert low["error"] == "token_rights" and "Developer" in low["message"]
    assert saved["ref"] == "merger-stand-calc"


@pytest.mark.parametrize(("kind", "stored"), [("github", True), ("gitlab", False)])
def test_the_rights_check_holds_a_gitlab_token_only(monkeypatch, kind, stored):
    """Review of !548: the table's scopes and levels are GitLab's. A classic GitHub token
    (scopes ``repo``) is stored as before; the same check on GitLab refuses it."""
    from kirocrew_ee.issue_radar.backend import ee_account_record as rec
    from kirocrew_ee.issue_radar.backend import ee_role_rows

    roles = {"credentials": {}, "forges": {"f": {"kind": kind, "host": "h.example"}},
             "bindings": {"b": {"forge": "f", "project": "o/r", "roles": {}}}}
    saved = []
    monkeypatch.setattr(ee_setup_routes, "_load", lambda: roles)
    monkeypatch.setattr(ee_setup_routes, "store_secret", lambda ref, body, new_only=False: saved.append(ref))
    monkeypatch.setattr(ee_setup_routes, "delete_credential", lambda ref: None)
    monkeypatch.setattr(ee_setup_routes, "verify_credential", lambda ref, body: {"login": "bot"})
    monkeypatch.setattr(ee_setup_routes, "_mutate", lambda change: change(roles))
    monkeypatch.setattr(rec, "get", lambda ref: {"check": {"scopes": ["repo"]}})
    monkeypatch.setattr(ee_role_rows, "get_roles", lambda bid: {"rows": []})
    if stored:
        out = ee_role_rows.save_token("b", "automation", {"value": "ghp_example"})
        assert out["ref"] == "automation-b" and "automation-b" in saved
    else:
        with pytest.raises(ee_setup_routes.SetupError) as refused:
            ee_role_rows.save_token("b", "automation", {"value": "glpat-example"})
        assert refused.value.code == "token_rights" and "automation-b" not in saved


def test_rotate_refuses_a_row_without_an_account_of_its_own(forge):
    async def flow(call):
        await _connected(call)
        return await call("POST", "/bindings/stand-calc/roles/automation/rotate", status=404)

    assert run(flow)["error"] == "credential_not_found" and forge.writes == []


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
@pytest.mark.parametrize("what", ["create", "rotate", "token/read"])
def test_only_the_owner_creates_rotates_or_reads_a_rows_token(forge, caller, what):
    async def flow(call):
        await _connected(call)
        return await call("POST", f"/bindings/stand-calc/roles/automation/{what}", caller=caller, status=403)

    out = run(flow)
    assert "owner_only" in (out.get("code"), out.get("error")) and forge.writes == []


@pytest.mark.parametrize("what", ["create", "rotate"])
def test_an_agent_session_cannot_create_or_rotate_a_rows_account(forge, what):
    @web.middleware
    async def agent(request, handler):
        if request.path.endswith(f"/roles/automation/{what}"):
            request["kirocrew_agent_session"] = "sess-1"
        return await handler(request)

    real = base._app

    def app(extra=None):
        a = real(extra)
        a.middlewares.append(agent)
        return a

    async def flow(call):
        await _connected(call)
        return await call("POST", f"/bindings/stand-calc/roles/automation/{what}", status=403)

    with unittest.mock.patch.object(base, "_app", app):
        out = run(flow)
    assert out["error"] == "owner_only" and forge.writes == []


def _crew(name: str) -> str:
    key = provider.parse_repo_url(f"https://{HOST}/{PROJECT}")
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    return crew_store.create_crew("ee-probe", "calc", {"name": name}, root)["id"]


def test_a_crews_account_is_a_project_token_named_after_the_crew(forge):
    cid = _crew("Epsilon Team")
    out = _plan(forge, {"binding": "stand-calc", "crew": cid})
    assert out == {"can_create": True, "as": {"login": "ee-operator", "access": "Owner"}, "scope": "project",
                   "scoped_to": PROJECT, "expires_at": "2027-11-08",
                   "accounts": [{"role": "crew", "crew": {"id": cid, "name": "Epsilon Team"}, "name": "ee-crew-epsilon-team",
                                 "access": "Developer", "scopes": ["api", "write_repository"], "exists": False}]}


@pytest.mark.parametrize("crew", ["c_nobody", 7, "../../x"])
def test_a_crew_that_is_not_of_this_repository_is_refused(forge, crew):
    out = _plan(forge, {"binding": "stand-calc", "crew": crew}, status=404)
    assert out["error"] == "crew_not_found" and forge.gets == []


@pytest.mark.parametrize(("body", "status", "code"), [
    ({"binding": "nope"}, 404, "binding_not_found"),
    ({}, 404, "binding_not_found"),
    ({"binding": ["stand-calc"]}, 404, "binding_not_found"),
    ({"binding": "stand-calc", "name": "ee-admin"}, 400, "bad_request"),
    ({"binding": "stand-calc", "access_level": 50}, 400, "bad_request"),
])
def test_plan_knows_its_fields(forge, body, status, code):
    assert _plan(forge, body, status=status)["error"] == code


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_asks_for_a_plan(forge, caller):
    async def flow(call):
        await _connected(call)
        forge.gets.clear()
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"}, caller=caller, status=403)

    out = run(flow)
    assert "owner_only" in (out.get("code"), out.get("error")) and forge.gets == []


def test_an_agent_session_is_refused(forge):
    from aiohttp import web

    @web.middleware
    async def agent(request, handler):
        request["kirocrew_agent_session"] = "sess-1"
        return await handler(request)

    async def flow(call):
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"}, status=403)

    real = base._app

    def app(extra=None):
        a = real(extra)
        a.middlewares.append(agent)
        return a

    import unittest.mock

    with unittest.mock.patch.object(base, "_app", app):
        assert run(flow)["error"] == "owner_only"
    assert forge.gets == []


def test_plan_needs_json(forge):
    async def flow(call):
        return await call("POST", "/accounts/plan", {"binding": "stand-calc"}, content_type="text/plain", status=415)

    assert run(flow)["error"] == "json_required"


def test_the_account_routes_are_registered_and_are_not_agent_routes():
    import kirocrew_ee

    paths = {(m, p) for m, p, *_ in ee_account_create.ROUTES}
    assert ("POST", "/accounts/plan") in paths
    manifest = Path(kirocrew_ee.__file__).resolve().parents[2] / "app" / "issue-radar-ee" / "app.json"
    if manifest.is_file():
        agent = set(json.loads(manifest.read_text())["agentRoutes"])
        assert not [f"{m} {p}" for m, p in paths if f"{m} {p}" in agent]
        assert not [r for r in agent if "/accounts" in r]


# ------------------------------------------------------------------ create


def _create(forge, body, *, status=200, before=None, caller="owner"):  # noqa: ARG001 - forge: the fake must be installed
    async def flow(call):
        await _connected(call)
        if before:
            await before(call)
        return await call("POST", "/accounts/create", body, status=status, caller=caller)

    return run(flow)


def _roles(forge) -> dict:
    return json.loads(forge.gw.roles_file.read_text())


def _files() -> dict[str, str]:
    d = ee_creds.secrets_dir()
    return {p.name: p.read_text() for p in d.iterdir()} if d.exists() else {}


def _clean(forge, caplog) -> None:
    """No created token (and no echo of a refusal) in a log line, an audit record
    or a file next to ``roles.json``."""
    assert not _leaks(caplog, (*MADE, ECHO, OP))
    assert not [s for s in (*MADE, ECHO, OP) if s in repr(forge.audit)]
    for p in ee_creds.roles_path().parent.iterdir():
        if p.is_file():
            assert not [s for s in (*MADE, OP) if s in p.read_text()], p.name


@pytest.mark.parametrize(("role", "level"), [("automation", 30), ("triager", 20)])
def test_a_role_account_is_created_stored_held_assigned_and_verified(forge, caplog, role, level):
    caplog.set_level(logging.DEBUG)
    out = _create(forge, {"binding": "stand-calc", "role": role})
    ref = f"stand-{role}"
    assert out == {"ref": ref, "role": role, "login": "group_7_bot_0001", "name": f"ee-{role}", "kind": "group-token",
                   "scoped_to": "ee-probe", "expires_at": "2027-11-08"}
    # One token, with the table's values and an explicit expiry, in the group.
    assert forge.creates == [("groups/7/access_tokens", {"name": f"ee-{role}", "scopes": ["api"],
                                                         "access_level": level, "expires_at": "2027-11-08"})]
    roles = _roles(forge)
    assert roles["forges"]["stand"]["roles"][role] == ref
    assert roles["credentials"][ref] == {"kind": "file", "path": str(ee_creds.secrets_dir() / ref)}
    assert _files()[ref] == MADE[0]
    assert stat.S_IMODE((ee_creds.secrets_dir() / ref).stat().st_mode) == 0o600
    assert ee_creds.held(MADE[0]) == HOST
    assert ("accounts_create", "success", {}) in forge.audit
    _clean(forge, caplog)


def test_the_mergers_token_goes_into_the_vault_and_no_crew_can_read_it(forge, caplog):
    caplog.set_level(logging.DEBUG)
    out = _create(forge, {"binding": "stand-calc", "role": "merger"})
    assert out["ref"] == "stand-merger" and out["login"] == "group_7_bot_0001" and out["kind"] == "group-token"
    assert forge.creates[0][1]["access_level"] == 40
    roles = _roles(forge)
    assert roles["credentials"]["stand-merger"] == {"kind": "crew-vault", "name": "IR_EE_STAND_MERGER"}
    assert roles["credentials"]["stand-merger"]["kind"] in ee_creds.CREW_HIDDEN_KINDS
    assert _vault(forge.gw)["IR_EE_STAND_MERGER"] == MADE[0]
    assert MADE[0] not in "".join(_files().values())  # no file a crew could read
    assert ee_setup_routes.merger_secret_warnings(roles) == []
    assert ee_creds.held(MADE[0]) == HOST
    # The merger step signs in with it.
    with identity.acting_as(identity.MERGER, "stand-calc"):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == MADE[0]
    _clean(forge, caplog)


def test_without_a_vault_no_merger_is_created(forge, monkeypatch):
    monkeypatch.setattr(ee_connect, "_has_vault", lambda: False)
    out = _create(forge, {"binding": "stand-calc", "role": "merger"}, status=409)
    # Not "GitLab refused": nothing was asked of it. The code the vault store itself answers without a vault.
    assert out["error"] == "credential_unreadable" and "reason" not in out and "vault" in out["message"]
    assert forge.writes == []


def test_a_crews_account_is_a_project_token_assigned_to_the_crew(forge, caplog):
    caplog.set_level(logging.DEBUG)
    cid = _crew("Epsilon Team")
    out = _create(forge, {"binding": "stand-calc", "crew": cid})
    ref = "stand-calc-crew-epsilon-team"
    assert out == {"ref": ref, "role": "crew", "crew": {"id": cid, "name": "Epsilon Team"},
                   "login": "project_42_bot_0001", "name": "ee-crew-epsilon-team", "kind": "project-token",
                   "scoped_to": PROJECT, "expires_at": "2027-11-08"}
    assert forge.creates == [("projects/42/access_tokens", {
        "name": "ee-crew-epsilon-team", "scopes": ["api", "write_repository"], "access_level": 30,
        "expires_at": "2027-11-08"})]
    roles = _roles(forge)
    assert roles["bindings"]["stand-calc"]["crews"] == {cid: ref}
    assert roles["forges"]["stand"]["roles"] == {"operator": "stand-operator"}
    assert _files()[ref] == MADE[0]
    _clean(forge, caplog)


def test_a_maintainer_of_the_project_gets_project_tokens(forge):
    forge.project_level, forge.group_level = 40, None
    out = _create(forge, {"binding": "stand-calc", "role": "merger"})
    assert out["kind"] == "project-token" and out["scoped_to"] == PROJECT
    # A project token is set on its repository: no other repository of the code host is given it.
    roles = _roles(forge)
    assert out["ref"] == "stand-calc-merger" and roles["bindings"]["stand-calc"]["roles"] == {"merger": "stand-calc-merger"}
    assert roles["forges"]["stand"]["roles"] == {"operator": "stand-operator"}
    assert forge.creates[0][0] == "projects/42/access_tokens"


def test_a_second_call_creates_nothing(forge):
    async def flow(call):
        await _connected(call)
        first = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        again = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        replaced = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation", "replace": True})
        return first, again, replaced

    first, again, replaced = run(flow)
    assert first == again == replaced  # a working account is answered as it is, also with replace
    assert len(forge.creates) == 1 and sorted(_files()) == ["stand-automation", "stand-operator"]


def test_all_three_roles_one_call_each(forge):
    async def flow(call):
        await _connected(call)
        made = [await call("POST", "/accounts/create", {"binding": "stand-calc", "role": r})
                for r in ("automation", "triager", "merger")]
        return made, await call("POST", "/accounts/plan", {"binding": "stand-calc"})

    made, plan = run(flow)
    assert [m["ref"] for m in made] == ["stand-automation", "stand-triager", "stand-merger"]
    assert len({m["login"] for m in made}) == 3 and [a["exists"] for a in plan["accounts"]] == [True, True, True]
    assert ee_setup_routes.store_problems(_roles(forge)) == []


def _fail_for_secret(boom):
    real = ee_creds._write_private

    def write(path, text):
        if text in MADE:
            boom()
        return real(path, text)

    return write


def _fail_the_assign(monkeypatch, boom):
    """The assignment after the token exists fails; the check before the forge call passes."""
    real = ee_account_create._assign

    def assign(*a, dry_run=False, **kw):
        return real(*a, dry_run=True, **kw) if dry_run else boom()

    monkeypatch.setattr(ee_account_create, "_assign", assign)


@pytest.mark.parametrize("fails", ["store", "record", "assign"])
def test_a_token_that_cannot_be_stored_or_assigned_is_revoked_and_nothing_stays(forge, monkeypatch, caplog, fails):
    caplog.set_level(logging.DEBUG)

    def boom(*_a, **_kw):
        raise OSError(28, f"No space left on device ({MADE[0]})")  # even an error that quotes the token

    if fails == "store":
        monkeypatch.setattr(ee_creds, "_write_private", _fail_for_secret(boom))
    elif fails == "record":
        real = ee_account_record.record_created

        def record(ref, *, created_by="app", **kw):  # the app's own note fails; a typed secret's does not
            return boom() if created_by == "app" else real(ref, created_by=created_by, **kw)

        monkeypatch.setattr(ee_account_record, "record_created", record)
    else:
        _fail_the_assign(monkeypatch, boom)
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True and "no working token is left" in out["message"]
    assert forge.tokens[MADE[0]]["revoked"] is True
    assert ("DELETE", "groups/7/access_tokens/101", None) in forge.writes
    roles = _roles(forge)
    assert list(roles["credentials"]) == ["stand-operator"]
    assert roles["forges"]["stand"]["roles"] == {"operator": "stand-operator"}
    assert list(_files()) == ["stand-operator"] and ee_creds.held(MADE[0]) is None
    assert ee_account_record.get("stand-automation") == {}  # nothing is recorded about an account that is not there
    assert forge.audit[-1] == ("accounts_create", "error", {"error": "account_not_stored"})
    _clean(forge, caplog)


def test_a_failed_revoke_is_said_with_the_tokens_name(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    forge.revoke_status = 500

    def boom(*_a, **_kw):
        raise RuntimeError(MADE[0])

    _fail_the_assign(monkeypatch, boom)
    out = _create(forge, {"binding": "stand-calc", "role": "merger"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is False
    assert "ee-merger" in out["message"] and HOST in out["message"]
    assert _vault(forge.gw) == {} and "stand-merger" not in _roles(forge)["credentials"]
    _clean(forge, caplog)


@pytest.mark.parametrize(("answer", "revoked"), [
    ({"id": 101, "token": ""}, True),  # created, but no value came back: revoke by its ID
    ({"id": 101}, True),
    ({"token": MADE[0]}, False),  # no ID to store or revoke by
    (["unexpected"], False),
    ({"id": True, "token": MADE[0]}, False),
])
def test_an_answer_without_a_token_or_an_id_stores_nothing(forge, caplog, answer, revoked):
    caplog.set_level(logging.DEBUG)
    forge.answer = answer
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is revoked
    assert list(_roles(forge)["credentials"]) == ["stand-operator"] and list(_files()) == ["stand-operator"]
    _clean(forge, caplog)


def test_a_shorter_limit_named_by_the_forge_is_used(forge, caplog):
    caplog.set_level(logging.DEBUG)
    forge.last_day = "2027-02-28"
    out = _create(forge, {"binding": "stand-calc", "role": "automation"})
    assert [body["expires_at"] for _path, body in forge.creates] == ["2027-11-08", "2027-02-28"]
    assert out["expires_at"] == "2027-02-28" and len(forge.tokens) == 1
    _clean(forge, caplog)


def test_the_limit_as_a_live_gitlab_words_it_is_tried_once_more_with_the_day_before(forge, caplog):
    """A 19.5 answers a date past its limit with "Expiration date must be before <date>" and
    accepts that date itself; the retry asks the day before, which is allowed for certain."""
    forge.refuse = [(400, b'{"message":"400 Bad request - Expiration date must be before 2027-02-28"}')]
    out = _create(forge, {"binding": "stand-calc", "role": "automation"})
    assert [body["expires_at"] for _path, body in forge.creates] == ["2027-11-08", "2027-02-27"]
    assert out["expires_at"] == "2027-02-27" and len(forge.tokens) == 1
    _clean(forge, caplog)


@pytest.mark.parametrize(("refusal", "status", "code", "reason"), [
    ((403, b'{"error": "insufficient_scope", "scope": "api", "x": "glpat-echo-8888"}'), 409, "account_create_refused", "token_scope"),
    ((403, b'{"message": "403 Forbidden glpat-echo-8888"}'), 409, "account_create_refused", "unknown"),
    ((404, b"glpat-echo-8888"), 409, "account_create_refused", "unknown"),
    ((400, b'{"message": "name is missing glpat-echo-8888"}'), 409, "account_create_refused", "unknown"),
    ((400, b'{"message": "expires_at must be before 2020-01-01"}'), 409, "account_create_refused", "unknown"),
    ((401, b'{"message": "401 Unauthorized glpat-echo-8888"}'), 400, "credential_rejected", None),
    ((502, b"<html>glpat-echo-8888</html>"), 502, "forge_error", None),
    # Pins: a GitLab 19.5's own answers, as a test instance gave them (2026-11-11). HTTP 400, not 403.
    ((400, b'{"message":"400 Bad request - User does not have permission to create group access token"}'),
     409, "account_create_refused", "unknown"),
    ((400, b'{"error":"scopes does not have a valid value"}'), 409, "account_create_refused", "unknown"),
])
def test_a_refused_create_names_its_cause_and_never_echoes_the_forge(forge, caplog, refusal, status, code, reason):
    caplog.set_level(logging.DEBUG)
    forge.refuse = [refusal]
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=status)
    assert out["error"] == code and out.get("reason") == reason
    assert len(forge.creates) == 1 and forge.tokens == {}
    assert list(_roles(forge)["credentials"]) == ["stand-operator"]
    _clean(forge, caplog)


@pytest.mark.parametrize(("body", "detail"), [
    # A refusal this code has no name for: `unknown`, the paste fields, and the forge's own sentence for "Details".
    (b'{"message": "403 Forbidden - Access token creation is disabled in this group"}',
     "403 Forbidden - Access token creation is disabled in this group"),
    (b'{"message": {"name": ["has already   been\\ntaken", "is too long"]}}', "name has already been taken is too long"),
    (b'{"error": "invalid_request", "error_description": "not on this plan"}', "not on this plan"),
    (json.dumps({"message": "no tokens here. " * 40}).encode(), ("no tokens here. " * 40)[:300]),
    # Never shown: token-shaped text, the person's own token, a key, markup, text that is not a JSON object's field.
    (b'{"message": "refused for glpat-echo-8888"}', None),
    (json.dumps({"message": f"bad token {OP}"}).encode(), None),
    (json.dumps({"message": {"token": [f"{OP} is not allowed"]}}).encode(), None),
    (b'{"message": "-----BEGIN RSA PRIVATE KEY-----"}', None),
    (b'{"message": "refused GLPAT-abc"}', None),
    (b'{"message": "refused glcbt-abc"}', None),
    (b'{"message": "refused eyJhbGciOi.x.y"}', None),
    (b'{"message": "Authorization: Bearer abc"}', None),
    (b'{"message": "see <img src=x onerror=alert(1)>"}', None),
    (b'{"message": "value 0123456789abcdefghij is refused"}', None),  # a long unbroken run: a token without a prefix
    (b'{"message": "left\\u202eright"}', None),
    (b'{"message": "line\\u0000break"}', None),
    (b"<html>Forbidden</html>", None),
    (b'["Forbidden"]', None),
    (b'{"message": 403}', None),
    (b'{"message": ""}', None),
    (b'{"message": {}}', None),
    (b'{"error": "forbidden"}', None),  # a bare code is not a sentence
    # A GitLab 19.5's own sentences, as a test instance gave them (2026-11-11): shown as they are.
    (b'{"message":"400 Bad request - User does not have permission to create group access token"}',
     "400 Bad request - User does not have permission to create group access token"),
    (b'{"message":"400 Bad request - User does not have permission to create project access token"}',
     "400 Bad request - User does not have permission to create project access token"),
    (b'{"message":"400 Bad request - Access level of the token contains permissions not held by the creating user"}',
     "400 Bad request - Access level of the token contains permissions not held by the creating user"),
    (b'{"error":"scopes does not have a valid value"}', None),  # GitLab's answer to an unknown scope has no message
])
def test_an_unnamed_refusal_carries_the_forges_own_sentence_and_nothing_secret(forge, caplog, body, detail):
    caplog.set_level(logging.DEBUG)
    forge.refuse = [(403, body)]
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=409)
    assert (out["error"], out["reason"], out.get("detail")) == ("account_create_refused", "unknown", detail)
    assert forge.tokens == {} and list(_roles(forge)["credentials"]) == ["stand-operator"]
    if detail:  # for the owner's page only: not in a log line, not in the audit record
        assert detail not in caplog.text and detail not in repr(forge.audit)
    _clean(forge, caplog)


def test_a_refusal_nested_too_deep_to_parse_is_a_refusal_without_a_sentence(forge):
    forge.refuse = [(403, b"[" * 100_000)]  # built here, not at import: every worker would hold it
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=409)
    assert out["reason"] == "unknown" and "detail" not in out


def test_the_forges_sentence_is_for_an_unnamed_refusal_only(forge):
    forge.refuse = [(403, b'{"error": "insufficient_scope", "error_description": "The request requires higher privileges"}')]
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=409)
    assert out["reason"] == "token_scope" and "detail" not in out


@pytest.mark.parametrize("message", [
    "refused s3cr3t-tok",
    "refused s3cr 3t-tok",  # split by a blank
    "refused s3cr\n3t-tok",
    "x " * 146 + "s3cr3t-tok",  # straddles the 300th character: checked before the text is cut
    {"token": ["s3cr3t-tok is refused"]},
    {"s3cr3t-tok": ["is refused"]},
    'refused "s3cr3t-tok"',
])
def test_the_persons_token_is_never_in_the_forges_sentence_whatever_it_looks_like(message):
    """A token with no known prefix: only the comparison with the token itself finds it."""
    answer = ee_forge_write.ForgeAnswer(403, json.dumps({"message": message}).encode())
    plan = ee_account_create._Plan({}, {}, headers={"PRIVATE-TOKEN": "s3cr3t-tok"})
    assert ee_account_create._forge_sentence(answer, plan) is None
    kept = ee_forge_write.ForgeAnswer(403, b'{"message": "refused: not on this plan"}')
    assert ee_account_create._forge_sentence(kept, plan) == "refused: not on this plan"


def test_create_enforces_the_host_allowlist_itself(forge, monkeypatch):
    """The write helper sends where it is told: the caller checks the address is
    allowed, before it reads the person's token and before any read or write."""
    def no_token(*_a, **_kw):
        raise AssertionError("the person's token was read for an address that is not allowed")

    async def no_longer_allowed(_call):
        monkeypatch.setattr(ee_account_create.gitlab_client, "allowed_hosts", lambda: frozenset())
        monkeypatch.setattr(ee_creds, "token", no_token)
        forge.gets.clear()

    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=409, before=no_longer_allowed)
    assert out["reason"] == "forge_unsupported" and forge.writes == [] and forge.gets == []


def test_a_forge_that_does_not_answer_the_create_is_a_forge_error(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)

    def down(req):
        raise urllib.error.URLError(f"timed out {req.full_url} {ECHO}")

    monkeypatch.setattr(ee_forge_write, "_send", down)
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=502)
    assert out["error"] == "forge_error" and "ee-automation" in out["message"]
    assert out["made"] == "unknown"  # no answer: whether GitLab made the token is not known
    assert list(_roles(forge)["credentials"]) == ["stand-operator"]
    _clean(forge, caplog)


def test_a_forge_error_says_whether_it_is_known_that_nothing_was_made(forge, monkeypatch):
    """``made``: "unknown" when the create itself got no usable answer, "no" when
    the failure came before any write or the forge answered without making it."""
    forge.refuse = [(502, b"<html>Bad Gateway</html>")]
    assert _create(forge, {"binding": "stand-calc", "role": "automation"}, status=502)["made"] == "unknown"

    def redirect(req):
        raise ee_creds.RedirectRefused(req.full_url, 302, "https://elsewhere.example.com/", {}, None)

    monkeypatch.setattr(ee_forge_write, "_send", redirect)
    out = run(lambda call: call("POST", "/accounts/create", {"binding": "stand-calc", "role": "triager"}, status=502))
    assert (out["error"], out["made"]) == ("forge_error", "no")

    def down(url, _headers):  # the reads before the create fail: nothing was written at all
        raise urllib.error.URLError("down")

    monkeypatch.setattr(ee_setup_routes, "_http_get", down)
    out = run(lambda call: call("POST", "/accounts/create", {"binding": "stand-calc", "role": "triager"}, status=502))
    assert (out["error"], out["made"]) == ("forge_error", "no") and len(forge.creates) == 1


def _developer(f):
    f.project_level, f.group_level = 30, 30


def _a_bot(f):
    f.bot = True


def _read_only(f):
    f.scopes = ["read_api"]


def _switched_off(f):
    f.group = {"resource_access_token_creation_allowed": False}


@pytest.mark.parametrize(("change", "reason"), [
    (_developer, "not_maintainer"), (_a_bot, "operator_not_a_person"), (_read_only, "token_scope"),
    (_switched_off, "tokens_disabled"),
])
def test_what_plan_refuses_create_refuses_without_a_write(forge, change, reason):
    change(forge)
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=409)
    assert out["error"] == "account_create_refused" and out["reason"] == reason and forge.writes == []


def test_a_github_binding_is_refused(forge, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)

    async def github(call):
        await call("PUT", "/forges/github", {"kind": "github"})
        await call("PUT", "/bindings/gh-calc", {"forge": "github", "project": "northwind/calc"})

    out = _create(forge, {"binding": "gh-calc", "role": "automation"}, status=409, before=github)
    assert out["reason"] == "forge_unsupported" and forge.writes == []


@pytest.mark.parametrize(("body", "status", "code"), [
    ({"binding": "stand-calc"}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "automation", "crew": "c_1"}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "operator"}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "owner"}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": ["merger"]}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "automation", "replace": "yes"}, 400, "bad_request"),
    # What is created is fixed on the server: none of these is a field.
    ({"binding": "stand-calc", "role": "automation", "name": "ee-admin"}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "automation", "access_level": 50}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "automation", "scopes": ["api", "admin_mode"]}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "automation", "expires_at": "2099-01-01"}, 400, "bad_request"),
    ({"binding": "stand-calc", "role": "automation", "host": "gitlab.other.test"}, 400, "bad_request"),
    ({"binding": "nope", "role": "automation"}, 404, "binding_not_found"),
    ({"binding": "stand-calc", "crew": "c_nobody"}, 404, "crew_not_found"),
    ({"binding": "stand-calc", "crew": "../x"}, 404, "crew_not_found"),
])
def test_create_knows_its_fields_and_writes_nothing_for_a_bad_request(forge, body, status, code):
    assert _create(forge, body, status=status)["error"] == code
    assert forge.writes == [] and list(_roles(forge)["credentials"]) == ["stand-operator"]


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_creates_an_account(forge, caller):
    out = _create(forge, {"binding": "stand-calc", "role": "merger"}, status=403, caller=caller)
    assert "owner_only" in (out.get("code"), out.get("error"))
    assert forge.writes == [] and list(_roles(forge)["credentials"]) == ["stand-operator"]


def test_an_agent_session_cannot_create_an_account(forge):
    @web.middleware
    async def agent(request, handler):
        if request.path.endswith("/accounts/create"):
            request["kirocrew_agent_session"] = "sess-1"
        return await handler(request)

    real = base._app

    def app(extra=None):
        a = real(extra)
        a.middlewares.append(agent)
        return a

    with unittest.mock.patch.object(base, "_app", app):
        out = _create(forge, {"binding": "stand-calc", "role": "merger"}, status=403)
    assert out["error"] == "owner_only" and forge.writes == []


def test_create_needs_json(forge):
    async def flow(call):
        await _connected(call)
        return await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "merger"},
                          content_type="application/x-www-form-urlencoded", status=415)

    assert run(flow)["error"] == "json_required" and forge.writes == []


def test_nothing_is_written_to_another_host_than_the_tokens(forge, monkeypatch):
    other = "gitlab.other.test"

    async def moved(_call):
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["forges"]["stand"]["host"] = other  # as a hand edit of roles.json would
        ee_creds.roles_path().write_text(json.dumps(roles))
        monkeypatch.setattr(ee_setup_routes, "_forge_host_allowed", lambda forge: other)
        forge.gets.clear()

    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=409, before=moved)
    assert out["reason"] == "unknown" and forge.writes == [] and forge.gets == []


def test_a_created_token_works_on_a_host_allowed_from_the_setup_page(forge):
    """Such a host only gets tokens entered for it: the created one is held to it at once."""
    async def typed_only(_call):
        ee_creds.typed_only(HOST)

    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, before=typed_only)
    assert out["login"] == "group_7_bot_0001"
    assert ee_creds.token("stand-automation", for_host=HOST).value == MADE[0]


def test_a_broken_account_is_replaced_only_when_asked(forge):
    async def flow(call):
        await _connected(call)
        first = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        forge.tokens[MADE[0]]["revoked"] = True  # somebody revoked it on GitLab
        refused = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"}, status=400)
        new = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation", "replace": True})
        return first, refused, new

    first, refused, new = run(flow)
    assert refused["error"] == "credential_rejected" and len(forge.creates) == 2  # the first one and its replacement
    assert new["ref"] == "stand-automation-2" and new["login"] == "group_7_bot_0002"
    roles = _roles(forge)
    assert roles["forges"]["stand"]["roles"]["automation"] == "stand-automation-2"
    assert first["ref"] not in roles["credentials"] and "stand-automation" not in _files()  # the old one is gone here


def test_a_forge_that_is_down_replaces_nothing(forge, monkeypatch):
    async def flow(call):
        await _connected(call)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})

        def down(url, headers):
            if headers.get("PRIVATE-TOKEN") in MADE:
                raise urllib.error.URLError("down")
            return forge.http_get(url, headers)

        monkeypatch.setattr(ee_setup_routes, "_http_get", down)
        return await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation", "replace": True},
                          status=502)

    assert run(flow)["error"] == "forge_error" and len(forge.creates) == 1


def test_a_repository_whose_code_host_accounts_do_not_reach_it_gets_its_own(forge, monkeypatch):
    """The forge's automation is a token of another project: the new one is set on the repository."""
    monkeypatch.setitem(base.BOTS, "glpat-auto-0002", ("project_9_bot_cd34", "ee-automation"))
    monkeypatch.setitem(base.PATHS, "projects/9", "other/thing")

    async def other_projects_account(call):
        monkeypatch.setattr(ee_setup_routes, "_http_get", forge.fixture_get)
        await call("POST", "/credentials/stand-automation/secret", {"value": "glpat-auto-0002", "forge": "stand"})
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {
            "operator": "stand-operator", "automation": "stand-automation"}})
        await call("POST", "/credentials/stand-automation/verify", {"forge": "stand"})
        monkeypatch.setattr(ee_setup_routes, "_http_get", forge.http_get)

    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, before=other_projects_account)
    roles = _roles(forge)
    assert out["ref"] == "stand-calc-automation"
    assert roles["bindings"]["stand-calc"]["roles"] == {"automation": "stand-calc-automation"}
    assert roles["forges"]["stand"]["roles"]["automation"] == "stand-automation"  # untouched


def test_the_account_record_says_the_app_made_it(forge):
    _create(forge, {"binding": "stand-calc", "role": "automation"})
    entry = ee_account_record.get("stand-automation")
    assert entry["created_by"] == "app" and entry["token_id"] == 101 and entry["created_at"]
    # the first check is kept with it: what the Accounts page and GET /repos/state read
    assert entry["check"]["ok"] is True and entry["check"]["expires_at"] == "2027-11-08"
    assert MADE[0] not in ee_account_record.path().read_text()
    # the person's own token stays the person's
    assert ee_account_record.get("stand-operator")["created_by"] == "person"


def test_create_is_registered():
    assert ("POST", "/accounts/create") in {(m, p) for m, p, *_ in ee_account_create.ROUTES}


# ------------------------------------------------- create: the harder cases


async def _second_repository(call, project="other/thing", bid="stand-thing", **fields):
    """Another repository on the same code host, outside the group ``ee-probe``."""
    await call("PUT", f"/bindings/{bid}", {"forge": "stand", "project": project, **fields})


def test_a_group_token_is_set_on_the_code_host_only_while_every_repository_there_is_in_the_group(forge):
    """Else a repository of another group would be given an account that cannot reach it."""
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, before=_second_repository)
    roles = _roles(forge)
    assert out["kind"] == "group-token" and out["ref"] == "stand-calc-automation"
    assert roles["bindings"]["stand-calc"]["roles"] == {"automation": "stand-calc-automation"}
    assert roles["forges"]["stand"]["roles"] == {"operator": "stand-operator"}
    assert not roles["bindings"]["stand-thing"].get("roles")


@pytest.mark.parametrize("value", ["glpat-made-0001\rX-Evil: 1", "glpat-made-0001\n", " glpat-made-0001", "glpat-mäde-0001"])
def test_a_token_value_that_is_not_one_token_is_revoked_and_never_stored(forge, caplog, value):
    """The HTTP library would quote such a value in the error of its first use."""
    caplog.set_level(logging.DEBUG)
    forge.answer = {"id": 101, "token": value}
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert list(_roles(forge)["credentials"]) == ["stand-operator"] and list(_files()) == ["stand-operator"]
    _clean(forge, caplog)


@pytest.mark.parametrize("failure", [urllib.error.URLError("down"), ValueError(f"Invalid header value b'{MADE[0]}'"),
                                     RuntimeError(MADE[0])])
def test_a_first_check_that_fails_leaves_the_created_account_in_place(forge, monkeypatch, caplog, failure):
    caplog.set_level(logging.DEBUG)
    forge.answer = {"id": 101, "token": MADE[0], "expires_at": "<b>soon</b>"}  # not a date: not passed on

    def verify(ref, body):
        raise failure

    async def flow(call):
        await _connected(call)
        monkeypatch.setattr(ee_setup_routes, "verify_credential", verify)
        return await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})

    out = run(flow)
    assert out == {"ref": "stand-automation", "role": "automation", "login": None, "name": "ee-automation",
                   "kind": "group-token", "scoped_to": "ee-probe", "expires_at": "2027-11-08"}
    assert forge.tokens[MADE[0]]["revoked"] is False and _files()["stand-automation"] == MADE[0]
    assert _roles(forge)["forges"]["stand"]["roles"]["automation"] == "stand-automation"
    assert not _leaks(caplog, (*MADE, OP))


def test_a_second_call_after_a_failed_first_check_creates_nothing(forge, monkeypatch):
    real = ee_setup_routes.verify_credential
    fail = [True]

    def verify(ref, body):
        if fail[0] and ref == "stand-automation":
            raise ee_setup_routes.SetupError(502, "forge_error", "down")
        return real(ref, body)

    monkeypatch.setattr(ee_setup_routes, "verify_credential", verify)

    async def flow(call):
        await _connected(call)
        first = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        fail[0] = False
        return first, await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})

    first, again = run(flow)
    assert first["login"] is None and again["login"] == "group_7_bot_0001" and again["ref"] == first["ref"]
    assert len(forge.creates) == 1


def test_replacing_a_merger_drops_its_vault_entry_and_no_other(forge):
    from kiro_crew.secrets import SecretVault

    async def flow(call):
        await _connected(call)
        SecretVault(forge.gw.vault_home).set_sync("IR_EE_BY_HAND", "kept")  # the owner's own entry
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "merger"})
        forge.tokens[MADE[0]]["revoked"] = True
        return await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "merger", "replace": True})

    out = run(flow)
    assert out["ref"] == "stand-merger-2"
    assert _vault(forge.gw) == {"IR_EE_BY_HAND": "kept", "IR_EE_STAND_MERGER_2": MADE[1]}
    assert "stand-merger" not in _roles(forge)["credentials"] and MADE[1] not in "".join(_files().values())


def test_replacing_a_crews_account(forge):
    cid = _crew("Epsilon")

    async def flow(call):
        await _connected(call)
        first = await call("POST", "/accounts/create", {"binding": "stand-calc", "crew": cid})
        forge.tokens[MADE[0]]["revoked"] = True
        await call("POST", "/accounts/create", {"binding": "stand-calc", "crew": cid}, status=400)
        return first, await call("POST", "/accounts/create", {"binding": "stand-calc", "crew": cid, "replace": True})

    first, new = run(flow)
    roles = _roles(forge)
    assert (first["ref"], new["ref"]) == ("stand-calc-crew-epsilon", "stand-calc-crew-epsilon-2")
    assert roles["bindings"]["stand-calc"]["crews"] == {cid: new["ref"]} and first["ref"] not in roles["credentials"]
    assert sorted(_files()) == ["stand-calc-crew-epsilon-2", "stand-operator"]


def test_a_replaced_account_another_repository_still_uses_is_kept(forge, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)

    async def flow(call):
        await _connected(call)
        first = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        await _second_repository(call, "ee-probe/site", "stand-site", roles={"automation": first["ref"]})
        forge.tokens[MADE[0]]["revoked"] = True
        return first, await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation", "replace": True})

    first, new = run(flow)
    roles = _roles(forge)
    assert roles["forges"]["stand"]["roles"]["automation"] == new["ref"] != first["ref"]
    assert roles["bindings"]["stand-site"]["roles"] == {"automation": first["ref"]}
    assert first["ref"] in roles["credentials"] and first["ref"] in _files()  # still named there: not removed


def test_a_repositorys_own_account_is_never_passed_over_on_what_a_file_remembers(forge, monkeypatch):
    """Its kept scope says "another project" (stale after a rename): it is checked, found working, and kept."""
    monkeypatch.setitem(base.BOTS, "glpat-auto-0002", ("project_9_bot_cd34", "ee-automation"))
    monkeypatch.setitem(base.PATHS, "projects/9", "old/name")

    async def own_account(call):
        monkeypatch.setattr(ee_setup_routes, "_http_get", forge.fixture_get)
        await call("POST", "/credentials/pasted-automation/secret", {"value": "glpat-auto-0002", "forge": "stand"})
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": PROJECT,
                                                   "roles": {"automation": "pasted-automation"}})
        await call("POST", "/credentials/pasted-automation/verify", {"forge": "stand"})

        def both(url, headers):  # the pasted token's own reads, and the person's
            fake = forge.fixture_get if headers.get("PRIVATE-TOKEN") == "glpat-auto-0002" else forge.http_get
            return fake(url, headers)

        monkeypatch.setattr(ee_setup_routes, "_http_get", both)

    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, before=own_account)
    assert out["ref"] == "pasted-automation" and forge.writes == []
    assert _files()["pasted-automation"] == "glpat-auto-0002"


def test_a_credential_made_under_the_same_name_meanwhile_is_not_written_over(forge, caplog):
    """The setup page uses the same names: a paste during the forge call is the person's and stays."""
    caplog.set_level(logging.DEBUG)

    def paste():
        ee_setup_routes.store_secret("stand-automation", {"value": "glpat-auto-0002"})

    forge.meanwhile = paste
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    roles = _roles(forge)
    assert _files()["stand-automation"] == "glpat-auto-0002" and "stand-automation" in roles["credentials"]
    assert "automation" not in roles["forges"]["stand"]["roles"] and ee_creds.held(MADE[0]) is None
    assert not _leaks(caplog, (*MADE, OP))


def test_an_account_set_for_the_role_meanwhile_is_not_overwritten(forge):
    def set_by_the_page():
        ee_setup_routes.store_secret("pasted-automation", {"value": "glpat-auto-0002", "forge": "stand"})
        ee_setup_routes.put_forge("stand", {"kind": "gitlab", "host": HOST, "roles": {
            "operator": "stand-operator", "automation": "pasted-automation"}})

    forge.meanwhile = set_by_the_page
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    roles = _roles(forge)
    assert roles["forges"]["stand"]["roles"]["automation"] == "pasted-automation"
    assert sorted(roles["credentials"]) == ["pasted-automation", "stand-operator"]
    assert sorted(_files()) == ["pasted-automation", "stand-operator"]


def test_what_a_save_would_refuse_is_refused_before_anything_is_created(forge, monkeypatch):
    """A crew mapped in two repositories of one code host: no token is made and revoked for that."""
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    cid = _crew("Epsilon")

    async def mapped_elsewhere(call):
        await call("POST", "/credentials/pasted-crew/secret", {"value": "glpat-crew-0003", "forge": "stand"})
        await _second_repository(call, "ee-probe/site", "stand-site", crews={cid: "pasted-crew"})

    out = _create(forge, {"binding": "stand-calc", "crew": cid}, status=400, before=mapped_elsewhere)
    assert out["error"] == "config_invalid" and forge.writes == []
    assert not _roles(forge)["bindings"]["stand-calc"].get("crews")


def test_a_cleanup_step_that_fails_does_not_stop_the_others(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    real = ee_creds.hold

    def hold(value, host, roles_file=None):
        if host is None:
            raise OSError(f"cannot write ({value})")
        return real(value, host, roles_file)

    monkeypatch.setattr(ee_creds, "hold", hold)
    _fail_the_assign(monkeypatch, lambda: (_ for _ in ()).throw(RuntimeError("x")))
    out = _create(forge, {"binding": "stand-calc", "role": "merger"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert _vault(forge.gw) == {} and list(_roles(forge)["credentials"]) == ["stand-operator"]
    assert not _leaks(caplog, (*MADE, OP))


def test_a_created_token_is_not_sent_to_another_host_later(forge):
    out = _create(forge, {"binding": "stand-calc", "role": "automation"})
    with pytest.raises(ee_creds.CredentialError) as refused:
        ee_creds.token(out["ref"], for_host="gitlab.other.test")
    assert refused.value.code == "credential_not_for_forge" and MADE[0] not in str(refused.value)


def test_an_existing_account_whose_check_breaks_is_named_by_the_error_type_only(forge, monkeypatch, caplog):
    """A pasted value with a line break: the HTTP library's error quotes it."""
    caplog.set_level(logging.DEBUG)
    real = ee_setup_routes.verify_credential

    def verify(ref, body):
        if ref == "stand-automation":
            raise ValueError(f"Invalid header value b'{MADE[0]}\\nx'")
        return real(ref, body)

    async def flow(call):
        await _connected(call)
        first = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        monkeypatch.setattr(ee_setup_routes, "verify_credential", verify)
        refused = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"}, status=400)
        new = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation", "replace": True})
        return first, refused, new

    first, refused, new = run(flow)
    assert refused["error"] == "credential_unreadable" and "ValueError" in refused["message"]
    assert new["ref"] == "stand-automation-2" and len(forge.creates) == 2
    assert not _leaks(caplog, (*MADE, OP))


def test_a_token_stored_and_then_not_held_to_its_host_is_revoked_and_removed(forge, monkeypatch, caplog):
    """``store_secret`` fails AFTER it saved: the credential is this call's and goes again."""
    caplog.set_level(logging.DEBUG)
    real = ee_creds.hold

    def hold(value, host, roles_file=None):
        if value in MADE and host is not None:
            raise OSError("credential-hosts.json cannot be written")
        return real(value, host, roles_file)

    monkeypatch.setattr(ee_creds, "hold", hold)
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert list(_roles(forge)["credentials"]) == ["stand-operator"] and list(_files()) == ["stand-operator"]
    _clean(forge, caplog)


def test_a_vault_entry_made_under_the_same_name_meanwhile_is_not_written_over(forge):
    from kiro_crew.secrets import SecretVault

    def by_hand():
        SecretVault(forge.gw.vault_home).set_sync("IR_EE_STAND_MERGER", "another secret")

    forge.meanwhile = by_hand
    out = _create(forge, {"binding": "stand-calc", "role": "merger"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert _vault(forge.gw) == {"IR_EE_STAND_MERGER": "another secret"}
    assert list(_roles(forge)["credentials"]) == ["stand-operator"]


def test_a_repository_of_another_group_connected_meanwhile_does_not_get_the_group_token(forge, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)

    def connect_another():
        ee_setup_routes.put_binding("stand-thing", {"forge": "stand", "project": "other/thing"})

    forge.meanwhile = connect_another
    out = _create(forge, {"binding": "stand-calc", "role": "automation"}, status=500)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    roles = _roles(forge)
    assert roles["forges"]["stand"]["roles"] == {"operator": "stand-operator"}
    assert list(roles["credentials"]) == ["stand-operator"] and list(_files()) == ["stand-operator"]


def test_a_created_merger_is_a_merger_of_its_own(forge):
    """What merging needs from the role store: an account that is neither automation's nor the person's."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    async def flow(call):
        await _connected(call)
        for role in ("automation", "merger"):
            await call("POST", "/accounts/create", {"binding": "stand-calc", "role": role})

    run(flow)
    roles = _roles(forge)
    assert ee_repo_state._merger_problem(ee_creds.load_roles(), "stand-calc") is None
    assert len({roles["forges"]["stand"]["roles"][r] for r in ("operator", "automation", "merger")}) == 3


def test_creating_a_merger_for_the_code_host_does_not_start_merging_on_a_sibling(forge, monkeypatch):
    """A sibling set up with people and no merging switch would be taken by the old
    sweep the moment the code host has a merger account: its switch is written first."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state, ee_steps

    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: forge.gw.tmp / "data")

    async def flow(call):
        await _connected(call)
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        before = _roles(forge)["bindings"]
        made = await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "merger"})
        return before, made

    before, made = run(flow)
    # #568: a new repository starts with merging off
    assert before["stand-site"]["merger_off"] is True and before["stand-calc"]["merger_off"] is True
    roles, steps = ee_creds.load_roles(), ee_repo_state._steps()
    assert roles["forges"]["stand"]["roles"]["merger"] == made["ref"]  # set for the code host
    assert roles["bindings"]["stand-site"]["merger_off"] is True and roles["bindings"]["stand-calc"]["merger_off"] is True
    assert not ee_repo_state.merging_on(roles, steps, "stand-site")
    assert not ee_repo_state.merging_on(roles, steps, "stand-calc")
    # Without the written switch the sibling WOULD merge: this is what the fix prevents.
    del roles["bindings"]["stand-site"]["merger_off"]
    assert ee_repo_state.merging_on(roles, steps, "stand-site")


def test_pasting_a_merger_for_the_code_host_does_not_start_merging_on_a_sibling(forge, monkeypatch):
    """#70 point 1, the setup page's field: `PUT /forges/{id}` with a merger writes the switches too."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state, ee_steps

    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(ee_setup_routes, "_http_get", forge.fixture_get)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: forge.gw.tmp / "data")

    async def flow(call):
        await _connected(call)
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        await _second_repository(call, "ee-probe/own", "stand-own", humans=["maria.keller"],
                                 roles={"merger": "own-merger"})
        before = _roles(forge)["bindings"]
        await call("POST", "/credentials/pasted-merger/secret", {"value": "glpat-mrg-0005", "forge": "stand"})
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {**roles, "merger": "pasted-merger"}})
        return before

    async def own_merger(call):
        await call("POST", "/credentials/own-merger/secret", {"value": "glpat-twin-0007", "forge": "stand"})

    real = _connected

    async def connected(call):
        await real(call)
        await own_merger(call)

    monkeypatch.setitem(globals(), "_connected", connected)
    before = run(flow)
    assert all(before[b]["merger_off"] is True for b in ("stand-calc", "stand-site", "stand-own"))  # #568
    roles, steps = ee_creds.load_roles(), ee_repo_state._steps()
    assert roles["forges"]["stand"]["roles"]["merger"] == "pasted-merger"
    assert roles["bindings"]["stand-site"]["merger_off"] is True and roles["bindings"]["stand-calc"]["merger_off"] is True
    assert roles["bindings"]["stand-own"]["merger_off"] is True  # it has a merger of its own: as connected
    assert not ee_repo_state.merging_on(roles, steps, "stand-site")
    # Without the written switch the sibling WOULD merge: this is what the fix prevents.
    del roles["bindings"]["stand-site"]["merger_off"]
    assert ee_repo_state.merging_on(roles, steps, "stand-site")


def _pasted_forge_roles(forge, monkeypatch, **named):
    """Paste tokens and name them on the code host: ``merger="glpat-…"`` -> reference ``pasted-merger``."""
    from kirocrew_ee.issue_radar.backend import ee_steps

    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(ee_setup_routes, "_http_get", forge.fixture_get)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: forge.gw.tmp / "data")

    async def put(call, **roles_now):
        for role, value in roles_now.items():
            if value.startswith("glpat-"):
                await call("POST", f"/credentials/pasted-{role}/secret", {"value": value, "forge": "stand"})
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        refs = {role: (f"pasted-{role}" if v.startswith("glpat-") else v) for role, v in roles_now.items()}
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {**roles, **refs}})

    return put


def _unwrite_switches(*bids):
    roles = json.loads(ee_creds.roles_path().read_text())
    for bid in bids:
        roles["bindings"][bid].pop("merger_off", None)
    ee_creds.roles_path().write_text(json.dumps(roles))


def test_another_merger_for_the_code_host_keeps_a_repository_that_merges_merging(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    put = _pasted_forge_roles(forge, monkeypatch)

    async def flow(call):
        await _connected(call)
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        await put(call, merger="glpat-mrg-0005")
        _unwrite_switches("stand-site")  # an older install: people named, a merger, no switch: it merges
        assert ee_repo_state.merging_on(ee_creds.load_roles(), ee_repo_state._steps(), "stand-site")
        await call("POST", "/credentials/other-merger/secret", {"value": "glpat-twin-0007", "forge": "stand"})
        await put(call, merger="other-merger")

    run(flow)
    roles = ee_creds.load_roles()
    assert roles["forges"]["stand"]["roles"]["merger"] == "other-merger"
    assert roles["bindings"]["stand-site"]["merger_off"] is False  # written down as it was: on
    assert ee_repo_state.merging_on(roles, ee_repo_state._steps(), "stand-site")


def test_a_merger_that_was_also_the_automation_account_starts_nothing_when_automation_gets_its_own(forge, monkeypatch):
    """Merger = automation merges nothing. With another automation account the code host gains a working merger."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    put = _pasted_forge_roles(forge, monkeypatch)

    async def flow(call):
        await _connected(call)
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        await put(call, merger="glpat-mrg-0005")
        await put(call, automation="pasted-merger")  # one account for both
        _unwrite_switches("stand-site", "stand-calc")
        assert not ee_repo_state.merging_on(ee_creds.load_roles(), ee_repo_state._steps(), "stand-site")
        await put(call, automation="glpat-auto-0002")

    run(flow)
    roles, steps = ee_creds.load_roles(), ee_repo_state._steps()
    assert roles["forges"]["stand"]["roles"]["merger"] == "pasted-merger"
    assert roles["bindings"]["stand-site"]["merger_off"] is True and not ee_repo_state.merging_on(roles, steps, "stand-site")
    del roles["bindings"]["stand-site"]["merger_off"]
    assert ee_repo_state.merging_on(roles, steps, "stand-site")  # what the switch prevents


def test_a_first_merger_for_the_code_host_does_not_need_the_steps_file(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    put = _pasted_forge_roles(forge, monkeypatch)

    async def flow(call):
        await _connected(call)
        monkeypatch.setattr(ee_repo_state, "_steps", lambda: None)  # steps.json cannot be read
        await put(call, merger="glpat-mrg-0005")

    run(flow)
    assert _roles(forge)["bindings"]["stand-calc"]["merger_off"] is True


def test_putting_the_same_merger_again_writes_no_switch(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_steps

    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(ee_setup_routes, "_http_get", forge.fixture_get)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: forge.gw.tmp / "data")

    async def flow(call):
        await _connected(call)
        await call("POST", "/credentials/pasted-merger/secret", {"value": "glpat-mrg-0005", "forge": "stand"})
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        body = {"kind": "gitlab", "host": HOST, "roles": {**roles, "merger": "pasted-merger"}}
        await call("PUT", "/forges/stand", body)
        # a repository connected afterwards, with people: the code host gains nothing by the second PUT
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        await call("PUT", "/forges/stand", body)

    run(flow)
    bindings = _roles(forge)["bindings"]
    assert bindings["stand-calc"]["merger_off"] is True and bindings["stand-site"]["merger_off"] is True  # #568


def test_a_merging_switch_that_is_written_is_left_as_it_is(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_steps

    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: forge.gw.tmp / "data")

    async def flow(call):
        await _connected(call)
        await _second_repository(call, "ee-probe/site", "stand-site")
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["bindings"]["stand-site"]["merger_off"] = False  # somebody turned merging on there
        ee_creds.roles_path().write_text(json.dumps(roles))
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "merger"})

    run(flow)
    bindings = _roles(forge)["bindings"]
    assert bindings["stand-site"]["merger_off"] is False and bindings["stand-calc"]["merger_off"] is True


def test_a_merger_create_the_forge_refuses_writes_no_switch(forge, monkeypatch):
    """The check before the forge call works on a copy: a refused create leaves the store as it was."""
    from kirocrew_ee.issue_radar.backend import ee_steps

    monkeypatch.setattr(ee_steps, "_data_dir", lambda: forge.gw.tmp / "data")
    forge.refuse = [(403, b'{"message": "403 Forbidden"}')]
    out = _create(forge, {"binding": "stand-calc", "role": "merger"}, status=409)
    assert out["error"] and _roles(forge)["bindings"]["stand-calc"]["merger_off"] is True  # as connected


def _edit_roles(change) -> None:
    """Change ``roles.json`` as a config written before the merging switch existed would look."""
    roles = json.loads(ee_creds.roles_path().read_text())
    change(roles)
    ee_creds.roles_path().write_text(json.dumps(roles))


def _switches(forge, monkeypatch, before, body=None, *, status=200):
    """Create a merger for stand-calc after *before(call)*; ``(answer, bindings, roles, steps)``."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state, ee_steps

    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: forge.gw.tmp / "data")
    out = _create(forge, body or {"binding": "stand-calc", "role": "merger"}, status=status, before=before)
    return out, _roles(forge)["bindings"], ee_creds.load_roles(), ee_repo_state._steps()


def test_when_the_steps_cannot_be_read_no_merger_is_created_and_no_switch_written(forge, monkeypatch):
    """Whether a repository merges now cannot be told then; writing "off" would switch a working one off."""
    async def damaged(call):
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        (forge.gw.tmp / "data").mkdir(exist_ok=True)
        (forge.gw.tmp / "data" / "steps.json").write_text("{not json")

    out, bindings, _roles_now, _steps = _switches(forge, monkeypatch, damaged, status=409)
    assert out["error"] == "config_invalid" and forge.writes == []
    # #568: both as connected (off); nothing was written
    assert bindings["stand-site"]["merger_off"] is True and bindings["stand-calc"]["merger_off"] is True


def test_a_sibling_with_a_merger_step_and_no_account_does_not_start_with_the_new_account(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_repo_state, ee_steps

    async def step_only(call):
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        ee_steps.put_step("stand-site", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})

    _out, bindings, roles, steps = _switches(forge, monkeypatch, step_only)
    assert bindings["stand-site"]["merger_off"] is True and not ee_repo_state.merging_on(roles, steps, "stand-site")


def test_a_sibling_with_a_merger_of_its_own_is_not_touched(forge, monkeypatch):
    """The new account does not serve it: it keeps merging as it did, and gets no switch."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    async def own_merger(call):
        await call("POST", "/credentials/pasted-merger/secret", {"value": "glpat-mrg-0005", "forge": "stand"})
        await call("POST", "/credentials/pasted-automation/secret", {"value": "glpat-auto-0002", "forge": "stand"})
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"],
                                 roles={"merger": "pasted-merger", "automation": "pasted-automation"})
        _unwrite_switches("stand-site")  # an older install: no switch, a merger of its own: it merges

    _out, bindings, roles, steps = _switches(forge, monkeypatch, own_merger)
    assert "merger_off" not in bindings["stand-site"] and ee_repo_state.merging_on(roles, steps, "stand-site")
    assert bindings["stand-calc"]["merger_off"] is True


def test_a_project_token_for_this_repository_leaves_its_siblings_alone(forge, monkeypatch):
    forge.project_level, forge.group_level = 40, None  # a Maintainer of the project: the merger is set on the binding

    async def sibling(call):
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])

    out, bindings, _roles_now, _steps = _switches(forge, monkeypatch, sibling)
    assert out["kind"] == "project-token"
    assert bindings["stand-site"]["merger_off"] is True and bindings["stand-calc"]["merger_off"] is True  # #568


def test_a_switch_written_as_null_counts_as_never_written(forge, monkeypatch):
    async def null_switch(call):
        await _second_repository(call, "ee-probe/site", "stand-site", humans=["maria.keller"])
        _edit_roles(lambda roles: roles["bindings"]["stand-site"].update(merger_off=None))

    _out, bindings, _roles_now, _steps = _switches(forge, monkeypatch, null_switch)
    assert bindings["stand-site"]["merger_off"] is True


def test_replacing_the_merger_of_a_repository_that_merges_keeps_it_merging(forge, monkeypatch):
    """A repository from before the switch, merging by the old sweep: its switch is written as on."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    async def merging_today(call):
        for role in ("automation", "merger"):
            await call("POST", "/accounts/create", {"binding": "stand-calc", "role": role})

        def legacy(roles):
            roles["bindings"]["stand-calc"].pop("merger_off")
            roles["bindings"]["stand-calc"]["humans"] = ["maria.keller"]

        _edit_roles(legacy)
        forge.tokens[MADE[1]]["revoked"] = True  # the merger's token was revoked on GitLab

    out, bindings, roles, steps = _switches(
        forge, monkeypatch, merging_today, {"binding": "stand-calc", "role": "merger", "replace": True})
    assert out["ref"] == "stand-merger-2" and bindings["stand-calc"]["merger_off"] is False
    assert ee_repo_state.merging_on(roles, steps, "stand-calc")


@pytest.mark.parametrize(("kind", "end"), [("gitlab", "Create one or paste one"), ("github", "Add one in its row")])
def test_the_no_app_account_sentence_offers_create_only_where_the_row_has_it(kind, end):
    """Review of !548, round 6: a GitHub row has no "Create", so its sentence does not offer one."""
    from kirocrew_ee.issue_radar.backend import ee_role_rows

    said = ee_role_rows.app_account_missing("o/r", kind)
    assert said.startswith("This gateway has no app account for o/r:") and said.endswith(end)
    roles = {"forges": {"f": {"kind": kind}}}
    assert ee_role_rows.forge_kind(roles, {"forge": "f"}) == kind and ee_role_rows.forge_kind(roles, {}) is None

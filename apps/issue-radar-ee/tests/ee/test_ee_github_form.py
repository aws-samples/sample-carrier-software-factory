"""The page that carries the manifest form to github.com (``GET /accounts/github/form``).

Why it exists: the dashboard is served with ``form-action 'self'``, and an empty
tab a page opens inherits that policy, so a form sent from such a tab to
github.com is dropped by the browser. The form therefore lives on a page of the
app's own, with a policy of its own. GitHub is never called here.
"""

from __future__ import annotations

import base64
import hashlib

import json
from html.parser import HTMLParser

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from kirocrew_ee.issue_radar.backend import ee_github_pass

from .test_ee_github_pass import BID, CREW, Gateway, gh, run  # noqa: F401 - gh is a fixture
from .test_ee_setup_routes import BASE, HOST, OWNER, gw  # noqa: F401 - gw is a fixture

FORM = "/accounts/github/form"
#: #531: the one style block of the pages is allowed by its hash; nothing else loads or runs.
STYLE_HASH = "sha256-" + base64.b64encode(hashlib.sha256(ee_github_pass.STYLE.encode()).digest()).decode()
CSP = f"default-src 'none'; style-src '{STYLE_HASH}'; form-action https://github.com; base-uri 'none'; frame-ancestors 'none'"
#: Every answer of the page carries exactly these (spelled out here, not read from the module).
HEADERS = {"Content-Security-Policy": CSP, "Cache-Control": "no-store", "Referrer-Policy": "strict-origin",
           "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Cross-Origin-Opener-Policy": "same-origin",
           "Content-Type": "text/html; charset=utf-8"}


def own_headers(resp) -> None:
    for name, value in HEADERS.items():
        assert resp.headers[name] == value, name
    assert "Set-Cookie" not in resp.headers  # reading the page sets nothing in the browser


@pytest.fixture(autouse=True)
def _no_form_left_over():
    """The forms that are out live in the module's memory: none from another test."""
    ee_github_pass._FORMS.clear()
    yield
    ee_github_pass._FORMS.clear()


class Page(HTMLParser):
    """Every tag of a page with its attributes, and its text."""

    def __init__(self, text: str):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.text = ""
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text += data

    def all(self, name: str):
        return [attrs for tag, attrs in self.tags if tag == name]


async def page(g: Gateway, *, binding: str | None = BID, caller: str = "owner", status: int = 200):
    """The form page as a browser tab gets it: a plain navigation, no ``Origin``."""
    resp = await g.client.get(BASE + FORM, params={"binding": binding} if binding is not None else None,
                              headers={"X-Test-Caller": caller}, allow_redirects=False)
    text = await resp.text()
    assert resp.status == status, (resp.status, text)
    if status != 403:  # the gate's refusal is the setup routes' own answer, not this page
        own_headers(resp)
    return resp, text


def no_form(text: str) -> None:
    parsed = Page(text)
    assert not parsed.all("form") and not parsed.all("input") and not parsed.all("button")
    assert "manifest" not in text and "state=" not in text


def test_the_page_carries_the_form_of_the_last_start_and_its_own_policy(gh):
    async def flow(g):
        await g.bind()
        out = await g.start()
        resp, text = await page(g)
        return out["next"], resp, text

    nxt, resp, text = run(flow)
    # Exactly these headers: a form may go to github.com and nowhere else, nothing loads, nothing runs.
    own_headers(resp)
    assert ee_github_pass.FORM_HEADERS == {k: v for k, v in HEADERS.items() if k != "Content-Type"}
    parsed = Page(text)
    # One form, to GitHub's page of the start, with the one field GitHub reads, and one button.
    assert parsed.all("form") == [{"method": "post", "action": nxt["action"]}]
    assert parsed.all("input") == [{"type": "hidden", "name": "manifest", "value": nxt["manifest"]}]
    assert parsed.all("button") == [{"type": "submit"}]
    assert json.loads(parsed.all("input")[0]["value"])["name"] == "acme-ee-factorycrew-automation"
    assert "Continue on github.com" in parsed.text and "acme-ee-factorycrew-automation" in parsed.text
    # Nothing that runs or loads: no script, no handler, no style attribute, no link out, no image, no frame.
    # #531: one style block, the one the policy allows by its hash; "App 1 of 3" above the heading.
    assert {tag for tag, _ in parsed.tags} == {"html", "head", "meta", "title", "style", "body", "main", "h1", "p", "b",
                                               "form", "input", "button"}
    assert not [name for _tag, attrs in parsed.tags for name in attrs if name.startswith("on") or name in ("style", "src", "href")]
    block = text.split("<style>", 1)[1].split("</style>", 1)[0]
    assert "sha256-" + base64.b64encode(hashlib.sha256(block.encode()).digest()).decode() == STYLE_HASH
    assert "url(" not in block and "@import" not in block  # the style loads nothing either
    assert "prefers-color-scheme:dark" in block
    assert text.index("App 1 of 3") < text.index("<h1>")


def test_reading_the_page_changes_nothing_and_it_can_be_read_again(gh):
    async def flow(g):
        await g.bind()
        out = await g.start()
        before = ee_github_pass.path().read_text()
        first = (await page(g))[1]
        second = (await page(g))[1]
        return out, before, ee_github_pass.path().read_text(), first, second

    out, before, after, first, second = run(flow)
    assert first == second and before == after
    # The state on the page is still the one GitHub's return will be checked against.
    assert ee_github_pass._hash(out["next"]["state"]) in json.loads(after)["states"]


@pytest.mark.parametrize("caller", ["crew", "app", "somebody"])
def test_only_the_owner_gets_the_page(gh, caller):
    async def flow(g):
        await g.bind()
        await g.start()
        return (await page(g, caller=caller, status=403))[1]

    no_form(run(flow))


def test_every_value_written_into_the_page_is_escaped(gh, monkeypatch):
    hostile = 'x"><script>alert(1)</script><img src=x onerror=alert(2)>&amp;\'<b>'
    monkeypatch.setattr(ee_github_pass, "app_name", lambda owner, repo, role, crew=None: hostile)

    async def flow(g):
        await g.bind()
        out = await g.start()
        return out["next"], (await page(g))[1]

    nxt, text = run(flow)
    assert "<script" not in text and "<img" not in text and "onerror=alert(2)>" not in text
    parsed = Page(text)
    assert not parsed.all("script") and not parsed.all("img")
    # The browser reads back exactly what the start made: the name in the manifest and in the words.
    assert parsed.all("input")[0]["value"] == nxt["manifest"]
    assert json.loads(nxt["manifest"])["name"] == hostile
    assert hostile in parsed.text
    assert len(parsed.all("form")) == 1 and parsed.all("form")[0]["action"] == nxt["action"]


def test_a_binding_that_is_not_there_gets_no_form(gh):
    async def flow(g):
        await g.bind()
        await g.start()
        return [(await page(g, binding=b, status=404))[1] for b in ("nope", "", None)]

    for text in run(flow):
        no_form(text)


def test_a_repository_that_is_not_on_github_gets_no_form(gh):
    async def flow(g):
        await g.call("PUT", "/forges/lab", {"kind": "gitlab", "host": HOST})
        await g.call("PUT", "/bindings/lab-repo", {"forge": "lab", "project": "acme/tools"})
        return (await page(g, binding="lab-repo", status=409))[1]

    no_form(run(flow))


def test_a_binding_that_names_another_repository_by_now_gets_no_form(gh):
    async def flow(g):
        await g.bind()
        await g.start()
        assert Page((await page(g))[1]).all("form")
        # The same binding id is pointed at another repository within the hour.
        await g.call("PUT", f"/bindings/{BID}", {"forge": "gh", "project": "other-org/tools"})
        return (await page(g, status=409))[1], dict(ee_github_pass._FORMS)

    text, kept = run(flow)
    no_form(text)
    assert "acme" not in text
    assert BID not in kept  # and the dead form is not kept in memory either


def test_a_dead_form_is_not_kept_in_memory(gh):
    async def flow(g):
        await g.bind()
        out = await g.start()
        assert ee_github_pass.claim_state(out["next"]["state"], OWNER, g.session()) is not None
        await page(g, status=409)
        return dict(ee_github_pass._FORMS)

    assert BID not in run(flow)


def test_without_a_start_there_is_no_form(gh):
    async def flow(g):
        await g.bind()
        return (await page(g, status=409))[1]

    text = run(flow)
    no_form(text)
    assert "press the button there again" in text


def test_another_browser_gets_no_form(gh):
    async def flow(g):
        await g.bind()
        await g.start()
        g.client.session.cookie_jar.clear()  # a browser without the pass cookie of the start
        return (await page(g, status=409))[1]

    no_form(run(flow))


def test_a_form_whose_state_was_used_or_replaced_is_gone(gh):
    async def flow(g):
        await g.bind()
        first = await g.start()
        second = await g.start()
        shown = Page((await page(g))[1]).all("form")[0]["action"]
        # GitHub's return uses the state up: the page has nothing to send after that.
        assert ee_github_pass.claim_state(second["next"]["state"], OWNER, g.session()) is not None
        return first["next"], second["next"], shown, (await page(g, status=409))[1]

    first, second, shown, after = run(flow)
    assert shown == second["action"] != first["action"]
    no_form(after)


def test_a_form_older_than_an_hour_is_gone(gh):
    async def flow(g):
        await g.bind()
        await g.start()
        gh["now"] += ee_github_pass.STATE_TTL_SECS
        return (await page(g, status=409))[1]

    no_form(run(flow))


def test_no_app_left_to_create_gets_no_form(gh, monkeypatch):
    async def flow(g):
        await g.bind()
        await g.start()
        # Every App of the repository is set by now.
        real = ee_github_pass._rows
        monkeypatch.setattr(ee_github_pass, "_rows", lambda roles, bid, doc: [
            (key, {**row, "state": "ready"}) for key, row in real(roles, bid, doc)])
        first = (await page(g, status=409))[1]  # the form that was out is dead now, and goes
        return first, (await page(g))[1]

    first, then = run(flow)
    no_form(first)
    # #531: where GitHub sends the person after the last Install: nothing left, and it says so.
    no_form(then)
    assert "All 3 GitHub Apps are created" in then and "You can close this tab and go back to Issue Radar." in then


@pytest.mark.parametrize("action", [
    "https://github.com.evil.example/settings/apps/new?state=s",
    "http://github.com/settings/apps/new?state=s",
    "https://user@github.com/settings/apps/new?state=s",
    "https://github.com:8443/settings/apps/new?state=s",
    "https://evil.example/github.com/settings/apps/new",
    "//github.com/settings/apps/new",
    "https://github.com/login/oauth/authorize?state=s",
    "https://github.com/settings/apps/new/../../../logout",
    "https://github.com/organizations/a/b/settings/apps/new",
])
def test_a_form_is_never_written_for_an_address_off_github(gh, monkeypatch, action):
    monkeypatch.setattr(ee_github_pass, "form_action", lambda owner, organization, state: action)

    async def flow(g):
        await g.bind()
        await g.start()
        return (await page(g, status=500))[1]

    no_form(run(flow))
    assert not ee_github_pass._github_action(action)


def test_the_action_check_accepts_githubs_two_pages():
    assert ee_github_pass._github_action(ee_github_pass.form_action("acme", True, "s" * 43))
    assert ee_github_pass._github_action(ee_github_pass.form_action("acme", False, "s" * 43))


def test_a_crews_app_gets_its_form_too(gh, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: [CREW])
    real = ee_github_pass._rows
    # The three machine roles are set; the crew's App is the one that is next.
    monkeypatch.setattr(ee_github_pass, "_rows", lambda roles, bid, doc: [
        (key, row if key.startswith("crew:") else {**row, "state": "ready"}) for key, row in real(roles, bid, doc)])

    async def flow(g):
        await g.bind()
        out = await g.start()
        return out["next"], (await page(g))[1]

    nxt, text = run(flow)
    assert json.loads(Page(text).all("input")[0]["value"])["name"] == json.loads(nxt["manifest"])["name"] == "acme-ee-factorycrew-crew-epsilon"


def test_the_cores_headers_leave_the_pages_policy_as_it_is():
    """The core adds its dashboard policy (``form-action 'self'``) only to a response
    that has no policy. If that ever changes, this page stops working: fail here.
    These tests run inside a core checkout, so the core is always importable."""
    from kiro_crew.dashboard import server

    request = make_mocked_request("GET", BASE + FORM, app=web.Application())
    # The route's own headers, as the route sets them.
    resp = web.Response(text="x", content_type="text/html", charset="utf-8", headers=ee_github_pass.FORM_HEADERS)
    server._apply_security_headers(resp, request.app, request.path, request)
    own_headers(resp)
    # And a response without a policy does get the core's, with the rule that made this page necessary.
    plain = web.Response(text="x")
    server._apply_security_headers(plain, request.app, request.path, request)
    assert "form-action 'self'" in plain.headers["Content-Security-Policy"]

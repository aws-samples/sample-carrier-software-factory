"""#531: one press of "Create the Apps on GitHub" leads through every App.

GitHub sends the person to the manifest's ``setup_url`` after Install: the gateway's form page. The
return that stored the App before it (the one GET that changes anything, under its used-up state) has
the next App's form ready there, for the same owner and browser. After the last App the page says all
are created. GitHub's answers are hand-written, as in ``test_ee_github_return``.
"""

from __future__ import annotations

import json

import pytest

from kirocrew_ee.issue_radar.backend import ee_github_pass

from .test_ee_connect import cgw  # noqa: F401 - cgw is a fixture
from .test_ee_github_form import Page, no_form, page
from .test_ee_github_pass import BID, gh, run  # noqa: F401 - gh is a fixture
from .test_ee_github_return import _back, _started, conversion, ghr  # noqa: F401 - ghr is a fixture
from .test_ee_setup_routes import OWNER, gw  # noqa: F401 - gw is a fixture


@pytest.fixture(autouse=True)
def _no_form_left_over():
    ee_github_pass._FORMS.clear()
    yield
    ee_github_pass._FORMS.clear()


def test_after_install_the_page_github_sends_back_to_shows_the_next_apps_form(ghr):
    async def flow(g):
        state = await _started(g)
        where = await _back(g, state)  # App 1 stored; the browser goes on to its install page
        _resp, text = await page(g)    # GitHub's setup_url after Install
        out = await g.call("GET", "/accounts/github/pass", query={"binding": BID})
        return where, text, out

    where, text, out = run(flow)
    assert where == "https://github.com/apps/acme-ee-automation/installations/new"
    parsed = Page(text)
    (form,) = parsed.all("form")
    (field,) = parsed.all("input")
    manifest = json.loads(field["value"])
    names = [a["name"] for a in out["apps"]]
    # The next App's form, with its own one-time state, and the same way back after its Install.
    assert manifest["name"] == names[1] and form["action"].startswith("https://github.com/organizations/acme/settings/apps/new?state=")
    assert manifest["setup_url"].endswith(f"/api/apps/issue-radar-ee/accounts/github/form?binding={BID}")
    assert [a["state"] for a in out["apps"]][:2] == ["waiting_install", "not_finished"]
    # It says which App was just finished, and where the pass stands.
    assert "acme-ee-automation is created." in parsed.text
    assert "App 2 of 3" in parsed.text and f"Create the GitHub App {names[1]}" in parsed.text
    # The state is the one GitHub's next return is checked against, for this owner and this browser.
    state = form["action"].split("state=", 1)[1]
    assert ee_github_pass.claim_state(state, OWNER, g_session[0]) is not None


g_session: list = []


@pytest.fixture(autouse=True)
def _keep_session(monkeypatch):
    """The pass cookie of the browser the flow runs in, for the check above."""
    g_session.clear()
    real = ee_github_pass.hand_out_next

    def spy(bid, key, who, origin, session):
        g_session.append(session)
        return real(bid, key, who, origin, session)

    monkeypatch.setattr(ee_github_pass, "hand_out_next", spy)


def test_another_browser_gets_no_next_form(ghr):
    async def flow(g):
        state = await _started(g)
        await _back(g, state)
        g.client.session.cookie_jar.clear()  # not the browser the pass runs in
        return (await page(g, status=409))[1]

    no_form(run(flow))


def test_after_the_last_app_the_page_says_all_are_created(ghr):
    async def flow(g):
        state = await _started(g)
        await _back(g, state)
        for role in ("triager", "merger"):
            form = Page((await page(g))[1]).all("form")[0]
            ghr["answer"] = conversion(role)
            await _back(g, form["action"].split("state=", 1)[1])
        return (await page(g))[1]

    text = run(flow)
    no_form(text)
    assert "All 3 GitHub Apps are created" in text and "You can close this tab and go back to Issue Radar." in text

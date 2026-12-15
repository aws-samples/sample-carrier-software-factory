"""INV-012: an Investigate chat stores its findings in this app through
``ee-crew investigation`` on every core, tied to its issue by the page's ticket.

The shim runs as a real process against the gateway half on a thread (the
fixtures of ``test_ee_crew_inbox``); ``TestTheRealRoute`` runs the app's own
``PUT /investigation`` handler on a real store.
"""

from __future__ import annotations

import asyncio
import json
import stat
from unittest import mock

from aiohttp import web

from kirocrew_ee.issue_radar.backend import ee_crew_inbox, ee_investigate, provider, routes, store

from . import test_ee_crew_inbox as inbox
from .test_ee_crew_inbox import CREW, _answer, _drop, _ee_crew, _Gateway, _handlers
from .test_ee_crew_inbox import env  # noqa: F401 - the fixture

CHAT = ee_crew_inbox.CHAT
TICKET, OTHER_TICKET = "ab" * 16, "cd" * 16
ITEM = {"owner": "acme", "repo": "widget", "provider": "github", "host": "github.com", "kind": "issue", "number": 12}
FINDINGS = {"verdict": "bug", "root_cause": "an off-by-one in the pager", "suggested_labels": ["bug", "pager"],
            "next_action": "fix the bound", "summary": "The last page is empty."}


def _body(**over):
    return {**ITEM, "ticket": TICKET, "status": "resolved", **FINDINGS, **over}


# ---------------------------------------------------------------- the command


def test_a_chat_outside_any_crew_folder_stores_through_the_chat_folder(env):  # noqa: F811
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    with _Gateway(_handlers(seen)):
        out = _ee_crew(env, ["investigation"], "elsewhere", stdin=json.dumps(_body()))
    assert out.returncode == 0, out.stdout + out.stderr
    assert out.stdout.startswith("OK PUT /investigation\n") and '"stored": true' in out.stdout
    assert len(seen) == 1
    call = seen[0]
    # The app's own handler ran, as an internal caller, with the item, the status
    # and the findings: no ticket, no session link.
    assert call["route"] == ("PUT", "/investigation") and call["internal"] is True
    assert call["body"] == {**ITEM, "status": "resolved", "findings": FINDINGS}
    assert list((env / ".issue-radar-ee" / "crew-inbox" / CHAT).iterdir()) == []


def test_without_the_items_ticket_nothing_reaches_the_route_and_the_answer_says_not_stored(env):  # noqa: F811
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    with _Gateway(_handlers(seen)):
        wrong = _ee_crew(env, ["investigation", json.dumps(_body(ticket=OTHER_TICKET))], "elsewhere")
        none = _ee_crew(env, ["investigation", json.dumps({k: v for k, v in _body().items() if k != "ticket"})],
                        "elsewhere")
        other_issue = _ee_crew(env, ["investigation", json.dumps(_body(number=13))], "elsewhere")
    for out in (wrong, none, other_issue):
        assert out.returncode == 1
        assert "HTTP 403" in out.stdout and "ticket_refused" in out.stdout and "NOT stored" in out.stdout
        assert not out.stdout.startswith("OK")
    assert seen == []


def test_outside_a_crew_folder_only_the_investigation_command_works(env):  # noqa: F811
    seen: list = []
    with _Gateway(_handlers(seen)):
        read = _ee_crew(env, ["read"], "elsewhere")
        record = _ee_crew(env, ["record", "{}"], "elsewhere")
    assert read.returncode == 1 and "not a crew's" in read.stderr
    assert record.returncode == 1 and "not a crew's" in record.stderr
    assert seen == [] and not (env / ".issue-radar-ee" / "crew-inbox" / CHAT).exists()


def test_a_terminal_gets_the_chat_folder_and_an_automation_call_is_refused(env):  # noqa: F811
    import subprocess

    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    cmd = [str(env / ".issue-radar-ee" / "bin" / "ee-crew"), "investigation", json.dumps(_body())]
    base = {"HOME": str(env), "PATH": "/usr/bin:/bin"}
    with _Gateway(_handlers(seen)):
        terminal = subprocess.run(cmd, cwd=env / "elsewhere", env=base, capture_output=True, text=True, timeout=60)
        automation = subprocess.run(cmd, cwd=env / "elsewhere", capture_output=True, text=True, timeout=60,
                                    env={**base, "IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"})
    assert terminal.returncode == 0 and terminal.stdout.startswith("OK"), terminal.stderr
    assert automation.returncode == 1 and "not a crew's" in automation.stderr
    assert len(seen) == 1


def test_a_chat_opened_on_a_crews_worktree_still_goes_by_its_ticket(env):  # noqa: F811
    """With a ticket in the body the request is the chat's, whatever the folder:
    it must not reach the route as the crew, where its flat fields would be
    dropped and `OK` printed for nothing."""
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    with _Gateway(_handlers(seen)):
        good = _ee_crew(env, ["investigation", json.dumps(_body())], f"ee-ws/{CREW}/repo")
        bad = _ee_crew(env, ["investigation", json.dumps(_body(ticket=OTHER_TICKET))], f"ee-ws/{CREW}/repo")
    assert good.returncode == 0 and '"stored": true' in good.stdout
    assert bad.returncode == 1 and "ticket_refused" in bad.stdout
    assert [c["body"] for c in seen] == [{**ITEM, "status": "resolved", "findings": FINDINGS}]
    assert seen[0]["session"] == ""  # not the crew's session


def test_a_crew_still_records_an_investigation_as_before(env):  # noqa: F811
    seen: list = []
    with _Gateway(_handlers(seen)):
        out = _ee_crew(env, ["investigation", '{"number": 3}'], f"ee-ws/{CREW}/repo")
    assert out.returncode == 0, out.stderr
    assert seen[0]["session"] == inbox.SLOT and seen[0]["body"] == {"number": 3}


def test_the_chat_folder_has_no_ledger(env):  # noqa: F811
    seen: list = []
    read = _drop(env, CHAT, {"method": "GET", "path": "/crew"}, "1" * 32)
    work = _drop(env, CHAT, {"method": "PUT", "path": "/crew/work", "body": {"number": 1}}, "2" * 32)
    asyncio.run(ee_crew_inbox.process_once(web.Application(), _handlers(seen)))
    for req in (read, work):
        assert _answer(req)["status"] == 403 and _answer(req)["body"]["code"] == "not_a_crew_session"
    assert seen == []


def test_on_a_core_with_agent_routes_only_the_chat_folder_is_served(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ee_crew_inbox, "_crews", False)
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    crew = _drop(env, CREW, {"method": "GET", "path": "/crew"}, "1" * 32)
    chat = _drop(env, CHAT, {"method": "PUT", "path": "/investigation", "body": _body()}, "2" * 32)
    assert asyncio.run(ee_crew_inbox.process_once(web.Application(), _handlers(seen))) == 1
    assert crew.exists() and not crew.with_suffix(".resp").exists()  # left untouched: crews use app_request there
    assert _answer(chat)["status"] == 200 and [c["route"] for c in seen] == [("PUT", "/investigation")]


def test_start_needs_only_the_investigation_handler_when_crews_are_not_served(env):  # noqa: F811
    async def run():
        handler = _handlers([])[("PUT", "/investigation")]
        await ee_crew_inbox.start(web.Application(), {("PUT", "/investigation"): handler}, crews=False)
        try:
            assert ee_crew_inbox.running() and ee_crew_inbox._crews is False
        finally:
            await ee_crew_inbox.stop()

    asyncio.run(run())  # conftest puts _crews back


# ------------------------------------------------------------ what is accepted


def _record(body, seen=None):
    handler = _handlers(seen if seen is not None else [])[("PUT", "/investigation")]
    return asyncio.run(ee_investigate.record(web.Application(), handler, body))


def test_only_the_named_fields_are_taken(env):  # noqa: F811
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    for extra in ({"slot_key": "s"}, {"folder_id": "f"}, {"findings": FINDINGS}, {"labels": ["x"]}):
        status, answer = _record(_body(**extra), seen)
        assert status == 400 and answer["code"] == "bad_request" and "NOT stored" in answer["error"], extra
    assert seen == []


def test_texts_labels_and_status_are_bounded(env):  # noqa: F811
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    bad = (
        {"summary": "x" * (ee_investigate.TEXTS["summary"] + 1)},
        {"verdict": 7},
        {"suggested_labels": ["x"] * (ee_investigate.MAX_LABELS + 1)},
        {"suggested_labels": ["x" * (ee_investigate.MAX_LABEL + 1)]},
        {"suggested_labels": "bug"},
        {"status": "archived"},
        {"number": True},
        {"number": 12.0},
        {"number": "12"},
        {"kind": "epic"},
    )
    for over in bad:
        status, answer = _record(_body(**over), seen)
        assert status == 400 and "NOT stored" in answer["error"], over
    for nothing in ({"verdict": "  ", "suggested_labels": []}, {"suggested_labels": [" ", ""]}, {}):
        status, answer = _record({**ITEM, "ticket": TICKET, **nothing}, seen)
        assert status == 400 and "NOT stored" in answer["error"], nothing
    assert _record([1], seen)[0] == 400
    assert seen == []


def test_the_ticket_is_for_the_names_exactly_as_the_page_sent_them(env):  # noqa: F811
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)
    seen: list = []
    for over in ({"owner": "ACME"}, {"repo": "Widget"}, {"kind": "pull"},
                 {"provider": "gitlab", "host": "gitlab.example.com"}):
        status, answer = _record(_body(**over), seen)
        assert (status, answer["code"]) == (403, "ticket_refused"), over
    assert seen == []


def test_a_new_ticket_ends_the_earlier_one_and_only_its_hash_is_kept(env):  # noqa: F811
    item = ee_investigate.item_id(ITEM)
    ee_investigate.remember(item, TICKET)
    ee_investigate.remember(item, OTHER_TICKET)  # "Start over"
    assert not ee_investigate.holds(item, TICKET) and ee_investigate.holds(item, OTHER_TICKET)
    assert _record(_body())[0] == 403
    path = env / ".issue-radar-ee" / "investigation-tickets.json"
    text = path.read_text()
    assert TICKET not in text and OTHER_TICKET not in text
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    for i in range(ee_investigate.KEPT + 5):
        ee_investigate.remember(f"github|github.com|acme|widget|issue|{i + 100}", TICKET)
    assert len(json.loads(path.read_text())["tickets"]) == ee_investigate.KEPT
    assert not ee_investigate.holds(item, OTHER_TICKET)  # the oldest went first
    newest = f"github|github.com|acme|widget|issue|{ee_investigate.KEPT + 104}"
    assert ee_investigate.holds(newest, TICKET)
    path.write_text("{ not json")
    assert not ee_investigate.holds(newest, TICKET)  # an unreadable file holds no ticket


def test_a_failed_store_is_never_reported_as_stored(env):  # noqa: F811
    ee_investigate.remember(ee_investigate.item_id(ITEM), TICKET)

    async def refuses(request):
        return web.json_response({"error": "acme/widget is not connected — call /connect first"}, status=404)

    status, answer = asyncio.run(ee_investigate.record(web.Application(), refuses, _body()))
    assert status == 404 and answer["code"] == "not_stored" and "NOT stored" in answer["error"]
    assert "stored" not in answer


# ------------------------------------------------------------- the real route

# The crew routes' own test case (tests/up), staged next to this file by run-tests.sh.
from test.eefork.ee_issue_radar_crew_routes_helpers import (  # noqa: E402
    OWNER,
    REPO,
    _CrewRouteCase,
    _request,
)

import os  # noqa: E402
import tempfile  # noqa: E402

from kirocrew_ee.issue_radar.backend import ee_creds  # noqa: E402

REAL = {"owner": OWNER, "repo": REPO, "provider": "github", "host": "github.com", "kind": "issue", "number": 7}


class TestTheRealRoute(_CrewRouteCase):
    def setUp(self) -> None:
        super().setUp()
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        p = mock.patch.dict(os.environ, {ee_creds.HOME_ENV: home.name})
        p.start()
        self.addCleanup(p.stop)
        # The chain the app registers (routes.register_routes).
        self.put = routes._require_enabled(ee_investigate.noting_ticket(routes._handle_put_investigation))
        self.item = ee_investigate.item_id(REAL)

    def stored(self, number: int = 7):
        key = provider.key_from_parts(OWNER, REPO, "github", "github.com")
        return store.read_investigation(OWNER, REPO, number, self.root, kind=provider.investigation_kind(key, "issue"))

    async def page_links(self, ticket: str | None = TICKET, number: int = 7, **request):
        body = {**REAL, "number": number, "slot_key": "chat-1", "folder_id": "f1", "status": "investigating"}
        if ticket is not None:
            body["ticket"] = ticket
        return await self.put(_request("PUT", "/investigation", body=body, app=self.app, **request))

    async def chat_sends(self, **over):
        body = {**REAL, "ticket": TICKET, "status": "resolved", **FINDINGS, **over}
        return await ee_investigate.record(self.app, self.put, body)

    async def test_the_owners_request_sets_the_ticket_and_the_chat_then_stores_its_findings(self):
        self.assertEqual((await self.page_links()).status, 200)
        self.assertTrue(ee_investigate.holds(self.item, TICKET))
        status, answer = await self.chat_sends()
        self.assertEqual(status, 200, answer)
        self.assertEqual(answer["stored"], True)
        rec = self.stored()
        self.assertEqual(rec["findings"], FINDINGS)
        self.assertEqual(rec["status"], "resolved")
        # The session link is the page's and stays as it was.
        self.assertEqual((rec["slot_key"], rec["folder_id"]), ("chat-1", "f1"))
        # The answer to the chat carries the findings, not the session link.
        self.assertNotIn("slot_key", json.dumps(answer))

    async def test_a_chat_cannot_store_findings_for_another_issue(self):
        await self.page_links()            # issue 7, this chat's ticket
        await self.page_links(OTHER_TICKET, number=8)  # issue 8, another chat's
        status, answer = await self.chat_sends(number=8)
        self.assertEqual((status, answer["code"]), (403, "ticket_refused"))
        self.assertIsNone(self.stored(8)["findings"])
        status, answer = await self.chat_sends(number=9)  # never investigated from the page
        self.assertEqual(status, 403)
        self.assertIsNone(self.stored(9))

    async def test_only_the_owners_own_request_sets_a_ticket(self):
        # An agent's or a crew's request (the internal caller) carrying a ticket sets none.
        self.assertEqual((await self.page_links(internal_auth=True)).status, 200)
        self.assertFalse(ee_investigate.holds(self.item, TICKET))
        # A request the owner check refuses sets none.
        denied = mock.AsyncMock(return_value=web.json_response({"error": "owner only"}, status=403))
        with mock.patch("kiro_crew.dashboard.handlers._shared.require_owner_dashboard_request", denied):
            self.assertEqual((await self.page_links()).status, 403)
        self.assertFalse(ee_investigate.holds(self.item, TICKET))
        # A ticket of another shape is not kept; a request without one keeps the old.
        await self.page_links("not-a-ticket")
        self.assertFalse(ee_investigate.holds(self.item, "not-a-ticket"))
        await self.page_links()
        await self.page_links(None)  # resume: the page sends no ticket
        self.assertTrue(ee_investigate.holds(self.item, TICKET))

    async def test_a_repository_that_is_not_connected_takes_nothing(self):
        await self.page_links()
        with mock.patch.object(store, "is_repo_connected", return_value=False):
            status, answer = await self.chat_sends()
        self.assertEqual(status, 404, answer)
        self.assertIn("NOT stored", answer["error"])
        self.assertIsNone(self.stored()["findings"])

    async def test_a_disabled_app_takes_nothing(self):
        await self.page_links()
        with mock.patch.object(routes, "is_app_enabled", return_value=False):
            status, answer = await self.chat_sends()
        self.assertEqual(status, 403, answer)
        self.assertIn("NOT stored", answer["error"])
        self.assertIsNone(self.stored()["findings"])

    def test_the_app_registers_the_route_with_the_ticket_wrapper(self):
        import inspect

        self.assertIn("_require_enabled(ee_investigate.noting_ticket(_handle_put_investigation))",
                      inspect.getsource(routes))

    async def test_start_over_ends_what_the_earlier_chat_may_store(self):
        await self.page_links()
        await self.page_links(OTHER_TICKET)
        status, _ = await self.chat_sends()
        self.assertEqual(status, 403)
        status, _ = await self.chat_sends(ticket=OTHER_TICKET)
        self.assertEqual(status, 200)

    async def test_through_the_inbox_the_request_is_scrubbed_and_stored(self):
        await self.page_links()
        # #455: a token in the real format (v0.13's rule table checks the checksum), as upstream e1e69247d1.
        from kiro_crew.testing.synthetic_credentials import github_classic

        secret = github_classic()
        d = ee_crew_inbox.inbox_root() / CHAT
        d.mkdir(parents=True, exist_ok=True)
        req = d / ("a" * 32 + ".req")
        req.write_text(json.dumps({"method": "PUT", "path": "/investigation", "body": {
            **REAL, "ticket": TICKET, **FINDINGS, "summary": f"token {secret} seen"}}))
        handlers = {r: self.put for r in ee_crew_inbox.ROUTES}
        self.assertEqual(await ee_crew_inbox.process_once(self.app, handlers), 1)
        ans = json.loads(req.with_suffix(".resp").read_text())
        self.assertEqual(ans["status"], 200, ans)
        self.assertNotIn(secret, json.dumps(self.stored()))
        self.assertNotIn(secret, json.dumps(ans))

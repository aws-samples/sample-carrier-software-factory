"""SESSION-LIVE: "one chat per design" asks the GATEWAY which chats are open.

The app ships as a third-party app: the core loads `backend/routes.py`, which
registers the fork's routes on a throwaway application, and then calls
`backend/hooks.py` with the gateway's own application. Only that one knows the
open chats. These tests load both files from the app's folder as one package
(the core's own loader refuses an app nobody trusted, so it is not used), call
the real `register_routes` and the real `on_startup`, and serve the registered
routes from a probe gateway application that carries a state. Nothing here sets `ee_design._app` or stubs
`session_open`: the hook has to do it.

The gateway's state is a stand-in with the three names the app reads; one test
checks that the core under test really has them. Not tried on a running gateway.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import (
    ee_creds,
    ee_crew_inbox,
    ee_design,
    ee_design_cmd,
    ee_repo_state,
    ee_shim,
    ee_steps,
    identity,
)

from .test_ee_design import BASE, OWNER, REPO, SECRETS, _auth, dg  # noqa: F401 - dg is a fixture
from .test_ee_design_push import BRANCH, DESIGN, _commit, _forge_ref, _push, dp  # noqa: F401 - dp is a fixture
from .test_ee_steps import GIT, gw  # noqa: F401 - gw is a fixture

pytestmark = pytest.mark.skipif(not GIT, reason="no git")

LINKED = "dashboard_chat-12-abc"  # the chat the `dp` fixture linked to design 7
APP_DIR = Path(ee_shim.__file__).resolve().parents[4] / "app" / "issue-radar-ee"


class State:
    """What the app reads of the gateway's state: `has_slot`, `get_slot`, `restoring_open_slots`."""

    restoring_open_slots = False

    def __init__(self, **slots):
        self.owner_id = OWNER
        self._slots = {key: SimpleNamespace(title=title) for key, title in slots.items()}

    def has_slot(self, name):
        return name in self._slots

    def get_slot(self, name):
        return self._slots.get(name)


@pytest.fixture
def live(dp, monkeypatch):  # noqa: F811
    """The app loaded as the gateway loads it, on a probe gateway application with two open chats."""
    if not (APP_DIR / "backend" / "hooks.py").exists():
        pytest.skip("app wrapper not next to src/ (installed wheel)")
    async def nothing(*_a, **_k):
        return None

    # What the start-up also does and this test is not about: shims on PATH, migrations, background loops.
    monkeypatch.setattr(ee_shim, "startup", lambda app_dir, logger: None)
    monkeypatch.setattr(identity, "migrate_identities", lambda: False)
    monkeypatch.setattr(ee_repo_state, "migrate_empty_humans", lambda: None)
    for mod in (ee_steps, ee_crew_inbox, ee_design_cmd):
        monkeypatch.setattr(mod, "start", nothing)
        monkeypatch.setattr(mod, "stop", nothing)
    monkeypatch.setenv(ee_creds.HOME_ENV, str(ee_creds.ee_home()))  # on_startup pins the EE home: keep the fixture's

    # The app's `backend/` as one package, its files run as they are.
    name = "ee_app_backend_live"
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(APP_DIR / "backend")]
    monkeypatch.setitem(sys.modules, name, pkg)
    loaded = {}
    for part in ("_vendor", "routes", "hooks"):
        spec = importlib.util.spec_from_file_location(f"{name}.{part}", APP_DIR / "backend" / f"{part}.py")
        loaded[part] = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, f"{name}.{part}", loaded[part])
        spec.loader.exec_module(loaded[part])
    shim, on_startup, on_shutdown = loaded["routes"], loaded["hooks"].on_startup, loaded["hooks"].on_shutdown
    assert loaded["hooks"].routes is shim
    log = logging.getLogger("ee-live-test")
    try:
        routes = shim.register_routes(SimpleNamespace(logger=log, http_app=None))  # the real registration, on the throwaway
        monkeypatch.setattr(shim, "_STARTUP", [])  # the watcher and the step loop: not started in a test
        monkeypatch.setattr(shim, "_CLEANUP", [])
        state = State(**{LINKED: "  Design 7:\nOffline\u202e cart ", "chat-2": "Second tab"})
        gateway = web.Application(middlewares=[_auth])
        gateway["state"] = state
        ctx = SimpleNamespace(logger=log, http_app=gateway)
        for r in routes:
            gateway.router.add_route(r.method, BASE + r.path, lambda request, h=r.handler: h(request, ctx))
        yield SimpleNamespace(dp=dp, state=state, gateway=gateway, ctx=ctx, routes=routes,
                              on_startup=on_startup, on_shutdown=on_shutdown)
    finally:
        ee_design.attach(None)  # clean-up only: the next test starts without a gateway, as a fresh process does


def _serve(live, fn):
    """Run the start-up hook, then *fn(call)* against the registered routes."""
    async def main():
        await live.on_startup(live.ctx)
        async with TestClient(TestServer(live.gateway)) as client:
            async def call(method, path, body, status):
                resp = await client.request(method, BASE + path, headers={"Content-Type": "application/json"},
                                            data=json.dumps(body))
                text = await resp.text()
                assert not [s for s in SECRETS if s in text]
                assert resp.status == status, (method, path, resp.status, text)
                return json.loads(text)

            return await fn(call)

    return asyncio.run(main())


def _link(call, session, status=200):
    return call("PUT", "/design/session", {**REPO, "number": 7, "session": session}, status)


def test_before_the_hook_runs_the_app_cannot_say_and_afterwards_it_asks_the_gateway(live):
    """Registration alone gives the app no gateway: the throwaway application it registered
    on has no state. The start-up hook hands over the real one, and it is kept through a
    shutdown (the core serves the routes a little longer than it runs the hooks)."""
    assert ee_design.session_open(LINKED) is None and ee_design.session_open("chat-nowhere") is None
    asyncio.run(live.on_startup(live.ctx))
    assert ee_design.session_open(LINKED) is True and ee_design.session_open("chat-2") is True
    assert ee_design.session_open("chat-nowhere") is False
    # right after a start the gateway fills its list in steps: a chat that is not there yet is not "closed"
    for flag in ("restoring_open_slots", "slot_list_rebuilding"):
        setattr(live.state, flag, True)
        assert ee_design.session_open("chat-nowhere") is True
        assert ee_design.session_open("chat-nowhere", strict=True) is False
        setattr(live.state, flag, False)
    asyncio.run(live.on_shutdown(live.ctx))
    assert ee_design.session_open(LINKED) is True and ee_design.session_open("chat-nowhere") is False


def test_a_start_up_that_fails_half_way_has_already_handed_the_gateway_over(live, monkeypatch):
    """The core keeps serving the routes of an app whose start-up hook failed. The hand-over
    is the hook's first statement, so the two refusals are in force all the same."""
    def boom(app_dir, logger):
        raise OSError("no room for the shims")

    monkeypatch.setattr(ee_shim, "startup", boom)
    with pytest.raises(OSError):
        asyncio.run(live.on_startup(live.ctx))
    assert ee_design.session_open(LINKED) is True and ee_design.session_open("chat-nowhere") is False


def test_an_application_that_is_none_is_cannot_say_and_never_a_crash():
    """Another test's hook run may hand over an object that is no application at all."""
    try:
        for odd in (object(), {"state": None}, {"state": object()}, None):
            ee_design.attach(odd)
            assert ee_design.session_open("chat-1") is None and ee_design._chat_name("chat-1") == "chat-1"
    finally:
        ee_design.attach(None)


def test_two_tabs_the_second_chat_is_not_linked_while_the_first_is_open(live):
    """Finding 19 of the stand run: this answered 200 and replaced the link."""
    async def flow(call):
        out = await _link(call, "chat-2", 409)
        assert out["error"] == "session_live" and '"Design 7: Offline cart"' in out["message"]  # the open chat, by its title
        rec = ee_design.read_record("b1", 7)
        assert rec["session"] == LINKED and rec["refused"] == ["chat-2"]
        del live.state._slots[LINKED]  # the first tab's chat is closed: now the second one is linked
        assert (await _link(call, "chat-2"))["design"]["session"] == "chat-2"
        assert ee_design.read_record("b1", 7)["replaced"] == [LINKED]

    _serve(live, flow)


def test_a_key_that_names_no_chat_is_not_linked(live):
    """The stand run linked `chat-second-tab-check`, which was no chat at all."""
    async def flow(call):
        out = await _link(call, "chat-second-tab-check", 409)
        assert out["error"] == "session_not_open" and "was not linked" in out["message"]
        rec = ee_design.read_record("b1", 7)
        assert rec["session"] == LINKED and "refused" not in rec and "replaced" not in rec
        del live.state._slots[LINKED]  # also when the design's own chat is closed
        assert (await _link(call, "chat-second-tab-check", 409))["error"] == "session_not_open"
        assert (await _link(call, LINKED))["design"]["session"] == LINKED  # the same key again changes nothing
        # While the gateway restores its chats after a start, no key is called "not open";
        # the linked chat counts as open then too, so the answer is the other refusal.
        live.state.restoring_open_slots = True
        assert (await _link(call, "chat-restoring", 409))["error"] == "session_live"

    _serve(live, flow)


def _propose_code() -> str:
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design.command("b1", 7, {"command": "propose", "body": {"design_path": DESIGN, "parts": [
            {"title": "One", "summary": "The first step", "after": []}]}})
    return exc.value.code


def test_ee_design_publishes_nothing_while_another_chat_of_the_design_is_open(live):
    """`ee-design push` and `propose` come through the inbox, not a request: they ask the
    same gateway. The refusal names the chat to close by its title."""
    _commit(live.dp.repo)
    asyncio.run(live.on_startup(live.ctx))
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "refused": ["chat-2"]})  # the second tab's chat, as a refused link leaves it
    with pytest.raises(ee_design.DesignError) as exc:
        _push(live.dp)
    assert exc.value.code == "session_replaced" and '"Second tab"' in exc.value.message
    assert "clear the list" in exc.value.message and _forge_ref(live.dp.bare, BRANCH) is None
    assert _propose_code() == "session_replaced"
    del live.state._slots["chat-2"]  # the person closed it
    assert _push(live.dp)["pushed"] is True
    del live.state._slots[LINKED]  # the design's own chat is closed: whoever asks now is another chat
    _commit(live.dp.repo, text="more\n")
    with pytest.raises(ee_design.DesignError) as exc:
        _push(live.dp)
    assert exc.value.code == "session_replaced" and "open the design's chat from the issue's page" in exc.value.message
    assert _propose_code() == "session_replaced"


def test_without_the_hook_the_same_calls_cannot_say(live):
    """What the old code did on every install: nothing is refused, because nothing is known."""
    _commit(live.dp.repo)
    ee_design._write_record({**ee_design.read_record("b1", 7), "refused": ["chat-2"]})
    assert _push(live.dp)["pushed"] is True  # the start-up hook has not run


def test_the_core_under_test_has_the_three_names_the_app_asks_for():
    """`has_slot` and `get_slot` on the gateway's state, and the restore flag. A core
    without them is the only one where the app may answer "cannot say"."""
    from kiro_crew.dashboard.state_parts.dashboard_state import DashboardState

    assert callable(getattr(DashboardState, "has_slot", None)) and callable(getattr(DashboardState, "get_slot", None))
    assert hasattr(DashboardState, "restoring_open_slots") and hasattr(DashboardState, "slot_list_rebuilding")

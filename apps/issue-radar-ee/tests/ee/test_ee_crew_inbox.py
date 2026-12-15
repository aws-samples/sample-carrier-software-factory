"""T20: crews reach their ledger through ``ee-crew`` on a core without app agent routes.

The shim is installed into a temporary home and run as a real process; the
gateway half (:func:`ee_crew_inbox.process_once`) runs in this process on a
thread, with stand-in route handlers that echo what reached them.
``TestRealHandlers`` runs the crew routes' own handlers on a real crew store.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest
from aiohttp import web

from kirocrew_ee.issue_radar.backend import ee_creds, ee_crew_inbox, ee_shim, identity

CREW = "c_0000beef"
OTHER = "c_0000cafe"
SLOT = f"crew-{CREW}"


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv(ee_creds.HOME_ENV, str(home / ".issue-radar-ee"))
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "data" / "roles.json")
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: "/bin/echo")
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "kc-home"))  # never the running gateway's map
    ee_shim.install(crew_ws=home / "ee-ws")
    ee_creds.save_roles({"credentials": {}, "forges": {}, "bindings": {}})
    for d in (f"ee-ws/{CREW}/repo", f"kirocrew-workspace/dashboard_crew-{CREW}", "elsewhere"):
        (home / d).mkdir(parents=True)
    crews = {CREW: {"id": CREW, "slot_key": SLOT}}
    monkeypatch.setattr(ee_crew_inbox, "_crew_by_id", lambda crew_id: crews.get(crew_id))
    return home


def _handlers(seen: list):
    def make(route):
        async def handler(request: web.Request) -> web.Response:
            body = None if request.method == "GET" else await request.json()
            seen.append({
                "route": route, "session": request.headers.get("X-Session-Key"),
                "internal": request.get("internal_auth"), "role": identity.current_role(),
                "agent_session": request.get("kirocrew_agent_session"), "body": body,
            })
            if body and body.get("fail"):
                return web.json_response({"error": "no", "code": "crew_conflict"}, status=409)
            return web.json_response({"ok": True, "route": list(route), "echo": body})
        return handler

    return {route: make(route) for route in ee_crew_inbox.ROUTES}


class _Gateway:
    """The gateway's inbox loop on a thread, for as long as the test needs it."""

    def __init__(self, handlers):
        self.handlers, self.stop, self.served = handlers, threading.Event(), 0

    def __enter__(self):
        def run():
            loop = asyncio.new_event_loop()
            try:
                while not self.stop.is_set():
                    self.served += loop.run_until_complete(ee_crew_inbox.process_once(web.Application(), self.handlers))
                    time.sleep(0.02)
            finally:
                loop.close()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(10)


def _ee_crew(home: Path, args: list[str], cwd: str, stdin: str = ""):
    return subprocess.run(
        [str(home / ".issue-radar-ee" / "bin" / "ee-crew"), *args], cwd=home / cwd,
        # KIROCREW_HOME: the gateway's home, which Kiro Crew gives every agent (#379,
        # `ee_shim.chat_crew` tells a chat of this gateway by it).
        env={"HOME": str(home), "PATH": "/usr/bin:/bin", "KIRO_SESSION_ID": "s1",
             **({"KIROCREW_HOME": os.environ["KIROCREW_HOME"]} if os.environ.get("KIROCREW_HOME") else {})},
        capture_output=True, text=True, input=stdin, timeout=60,
    )


def test_the_commands_are_the_manifest_agent_routes():
    import kirocrew_ee

    manifest = Path(kirocrew_ee.__file__).resolve().parents[2] / "app" / "issue-radar-ee" / "app.json"
    if not manifest.is_file():
        pytest.skip(f"no app.json at {manifest}")
    declared = {tuple(r.split(" ", 1)) for r in json.loads(manifest.read_text())["agentRoutes"]}
    assert declared == set(ee_crew_inbox.ROUTES)


def test_read_from_the_crew_folder_runs_the_route_as_that_crew(env):
    seen: list = []
    with _Gateway(_handlers(seen)):
        out = _ee_crew(env, ["read"], f"kirocrew-workspace/dashboard_crew-{CREW}")
    assert out.returncode == 0, out.stderr
    assert out.stdout.startswith("OK GET /crew\n")
    assert seen == [{"route": ("GET", "/crew"), "session": SLOT, "internal": True,
                     "role": identity.AUTOMATION, "agent_session": SLOT, "body": None}]
    inbox = env / ".issue-radar-ee" / "crew-inbox"
    assert oct(inbox.stat().st_mode & 0o777) == "0o700" and list((inbox / CREW).iterdir()) == []


def test_record_from_a_worktree_takes_stdin_or_an_argument_and_scrubs_it(env):
    seen: list = []
    # #455: a token in the real format (v0.13's rule table checks the checksum), as upstream e1e69247d1.
    from kiro_crew.testing.synthetic_credentials import github_classic

    secret = github_classic()
    body = {"owner": "o", "repo": "r", "crew_id": CREW, "number": 3, "event": f"pushed with {secret}"}
    with _Gateway(_handlers(seen)):
        a = _ee_crew(env, ["record"], f"ee-ws/{CREW}/repo", stdin=json.dumps(body))
        b = _ee_crew(env, ["investigation", json.dumps({"number": 3})], f"ee-ws/{CREW}/repo")
        c = _ee_crew(env, ["record", json.dumps({"fail": True})], f"ee-ws/{CREW}/repo")
    assert a.returncode == 0 and b.returncode == 0, (a.stderr, b.stderr)
    assert seen[0]["route"] == ("PUT", "/crew/work") and seen[0]["body"]["number"] == 3
    assert secret not in json.dumps(seen) and secret not in a.stdout
    assert seen[1]["route"] == ("PUT", "/investigation")
    assert c.returncode == 1 and c.stdout.startswith("Error: issue-radar-ee answered PUT /crew/work with HTTP 409")


def test_outside_a_crew_folder_is_refused_before_anything_is_written(env):
    seen: list = []
    with _Gateway(_handlers(seen)):
        out = _ee_crew(env, ["read"], "elsewhere")
        usage = _ee_crew(env, ["merge"], f"ee-ws/{CREW}/repo")
        bad = _ee_crew(env, ["record", "[1]"], f"ee-ws/{CREW}/repo")
    assert out.returncode == 1 and "not a crew's" in out.stderr
    assert usage.returncode == 2 and "usage: ee-crew" in usage.stderr
    assert bad.returncode == 1 and "JSON object" in bad.stderr
    assert seen == [] and not (env / ".issue-radar-ee" / "crew-inbox" / "elsewhere").exists()


def test_an_unknown_crew_folder_is_answered_not_a_crew(env):
    (env / "ee-ws" / OTHER).mkdir()
    seen: list = []
    with _Gateway(_handlers(seen)):
        out = _ee_crew(env, ["read"], f"ee-ws/{OTHER}")
    assert out.returncode == 1 and "not_a_crew_session" in out.stdout and seen == []


def _drop(env: Path, crew: str, doc, name: str = "a" * 32) -> Path:
    d = env / ".issue-radar-ee" / "crew-inbox" / crew
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.req"
    p.write_text(doc if isinstance(doc, str) else json.dumps(doc))
    return p


def _answer(req: Path) -> dict:
    return json.loads(req.with_suffix(".resp").read_text())


def test_the_gateway_refuses_what_is_not_a_crew_route(env):
    seen: list = []
    handlers = _handlers(seen)
    other_route = _drop(env, CREW, {"method": "POST", "path": "/crew/pause", "body": {}}, "1" * 32)
    not_json = _drop(env, CREW, "{", "2" * 32)
    big = _drop(env, CREW, {"method": "PUT", "path": "/crew/work", "body": {"x": "y" * ee_crew_inbox.MAX_REQUEST}},
                "3" * 32)
    list_body = _drop(env, CREW, {"method": "PUT", "path": "/crew/work", "body": [1]}, "4" * 32)
    stale = _drop(env, CREW, {"method": "GET", "path": "/crew"}, "5" * 32)
    os.utime(stale, (time.time() - ee_crew_inbox.STALE_SECS - 5,) * 2)
    asyncio.run(ee_crew_inbox.process_once(web.Application(), handlers))
    assert _answer(other_route)["status"] == 403
    assert _answer(not_json)["status"] == 400 and _answer(big)["status"] == 400
    assert _answer(list_body)["body"]["code"] == "invalid_json"
    assert not stale.exists() and not stale.with_suffix(".resp").exists()
    assert seen == []


def test_links_and_odd_names_in_the_inbox_are_ignored(env, tmp_path):
    seen: list = []
    root = env / ".issue-radar-ee" / "crew-inbox"
    elsewhere = tmp_path / "planted"
    elsewhere.mkdir()
    (elsewhere / ("6" * 32 + ".req")).write_text(json.dumps({"method": "GET", "path": "/crew"}))
    root.mkdir(parents=True, exist_ok=True)
    os.symlink(elsewhere, root / OTHER)  # a link named like a crew
    target = tmp_path / "t.json"
    target.write_text(json.dumps({"method": "GET", "path": "/crew"}))
    d = root / CREW
    d.mkdir()
    os.symlink(target, d / ("7" * 32 + ".req"))  # a request that is a link
    (d / "x.req").write_text(json.dumps({"method": "GET", "path": "/crew"}))  # not a request id
    n = asyncio.run(ee_crew_inbox.process_once(web.Application(), _handlers(seen)))
    assert seen == []
    assert n == 1 and _answer(d / ("7" * 32 + ".req"))["status"] == 400  # refused, not followed
    assert (d / "x.req").exists() and (elsewhere / ("6" * 32 + ".req")).exists()


def test_start_needs_every_route_handler(env):
    with pytest.raises(ValueError):
        asyncio.run(ee_crew_inbox.start(web.Application(), {}))
    assert not ee_crew_inbox.running()


def test_brief_names_ee_crew_without_agent_routes(monkeypatch):
    from kirocrew_ee.issue_radar.backend import core_compat, crew_runtime_prompt as prompt

    for has, want, gone in ((True, "`app_request` tool", "ee-crew read"), (False, "ee-crew read", "`app_request` tool")):
        monkeypatch.setattr(core_compat, "has_agent_routes", lambda has=has: has)
        monkeypatch.setattr(prompt, "_brief_cache", None)
        text = prompt.brief_text()
        assert text.startswith(prompt.BRIEF_SENTINEL) and want in text and gone not in text
        assert "<!-- ledger-tools" not in text or has
        assert "## The ledger is your memory, not your report" in text
    monkeypatch.setattr(prompt, "_brief_cache", None)


def test_brief_is_injected_again_when_the_channel_changes(monkeypatch):
    """A session that got the app_request brief gets the ee-crew one once the core
    has no agent routes (and back): the presence check keys on the ledger heading."""
    from kirocrew_ee.issue_radar.backend import core_compat, crew_runtime_prompt as prompt

    class Slot:
        messages: list = []

    monkeypatch.setattr(core_compat, "has_agent_routes", lambda: True)
    monkeypatch.setattr(prompt, "_brief_cache", None)
    old = prompt.brief_text()
    Slot.messages = [{"role": "user", "content": old + "\n\n---\n\nnudge"}]
    assert prompt.brief_is_present(Slot)
    monkeypatch.setattr(core_compat, "has_agent_routes", lambda: False)
    monkeypatch.setattr(prompt, "_brief_cache", None)
    assert not prompt.brief_is_present(Slot)
    Slot.messages.append({"role": "user", "content": prompt.brief_text() + "\n\n---\n\nnudge"})
    assert prompt.brief_is_present(Slot)
    monkeypatch.setattr(prompt, "_brief_cache", None)


def test_a_request_the_client_took_back_is_not_run(env):
    seen: list = []
    req = _drop(env, CREW, {"method": "GET", "path": "/crew"})
    req.unlink()  # the client gave up first
    assert asyncio.run(ee_crew_inbox.process_once(web.Application(), _handlers(seen))) == 0
    assert seen == []


def test_the_client_says_whether_the_gateway_took_the_request(env, monkeypatch):
    """No gateway: the request is taken back, safe to retry. A gateway that took it
    (renamed it) and did not answer: outcome unknown."""
    with pytest.raises(TimeoutError, match="safe to try again"):
        ee_crew_inbox.client_call(CREW, "GET", "/crew", timeout=0.3)
    d = env / ".issue-radar-ee" / "crew-inbox" / CREW
    assert [p.name for p in d.iterdir()] == []

    real_replace = os.replace

    def take_at_once(src, dst):
        real_replace(src, dst)
        if str(dst).endswith(".req"):
            os.rename(dst, str(dst)[:-4] + ".taken")  # the gateway takes it, never answers

    monkeypatch.setattr(ee_crew_inbox.os, "replace", take_at_once)
    with pytest.raises(TimeoutError, match="outcome is\\s+unknown"):
        ee_crew_inbox.client_call(CREW, "PUT", "/crew/work", {"number": 1}, timeout=0.3)


def test_one_slow_request_does_not_hold_the_others(env, monkeypatch):
    monkeypatch.setattr(ee_crew_inbox, "REQUEST_TIMEOUT_SECS", 0.5)
    seen: list = []
    handlers = _handlers(seen)

    async def slow(request):
        await asyncio.sleep(5)

    handlers[("PUT", "/investigation")] = slow
    a = _drop(env, CREW, {"method": "PUT", "path": "/investigation", "body": {}}, "a" * 32)
    b = _drop(env, CREW, {"method": "GET", "path": "/crew"}, "b" * 32)
    t0 = time.monotonic()
    asyncio.run(ee_crew_inbox.process_once(web.Application(), handlers))
    assert time.monotonic() - t0 < 3
    assert _answer(a)["status"] == 504 and "unknown" in _answer(a)["body"]["error"]
    assert _answer(b)["status"] == 200


def test_old_answers_and_leftovers_are_swept(env):
    d = env / ".issue-radar-ee" / "crew-inbox" / CREW
    d.mkdir(parents=True)
    old, new = d / ("c" * 32 + ".resp"), d / ("d" * 32 + ".resp")
    for p in (old, new):
        p.write_text("{}")
    os.utime(old, (time.time() - ee_crew_inbox.STALE_SECS - 5,) * 2)
    ee_crew_inbox._sweep()
    assert not old.exists() and new.exists()


def test_an_unscrubbable_answer_is_never_sent(env, monkeypatch):
    def boom(_value):
        raise RuntimeError("no redactor")

    monkeypatch.setattr(ee_crew_inbox, "_redact", boom)
    req = _drop(env, CREW, {"method": "GET", "path": "/crew"})
    asyncio.run(ee_crew_inbox.process_once(web.Application(), _handlers([])))
    assert _answer(req)["status"] == 500 and _answer(req)["body"]["code"] == "internal"


# The crew routes' own test case (tests/up), staged next to this file by run-tests.sh.
from test.eefork.ee_issue_radar_crew_routes_helpers import _CrewRouteCase, _registered  # noqa: E402

import tempfile  # noqa: E402
from unittest import mock  # noqa: E402


class TestRealHandlers(_CrewRouteCase):
    """The inbox runs the crew routes' own handlers: the folder's crew is the one
    the handler sees, and a body naming another crew is refused by the handler."""

    def setUp(self) -> None:
        super().setUp()
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        p = mock.patch.dict(os.environ, {ee_creds.HOME_ENV: home.name})
        p.start()
        self.addCleanup(p.stop)
        reg = _registered()
        self.handlers = {r: reg[r] for r in (("GET", "/crew"), ("PUT", "/crew/work"))}
        self.handlers[("PUT", "/investigation")] = reg[("GET", "/crew")]  # not used here

    def drop(self, crew_id: str, doc: dict) -> Path:
        d = ee_crew_inbox.inbox_root() / crew_id
        d.mkdir(parents=True, exist_ok=True)
        p = d / (secrets_hex() + ".req")
        p.write_text(json.dumps(doc))
        return p

    async def test_read_is_the_folders_crew(self):
        crew, other = self.crew("Andromeda"), self.crew("Bootes")
        req = self.drop(crew["id"], {"method": "GET", "path": "/crew"})
        await ee_crew_inbox.process_once(self.app, self.handlers)
        ans = _answer(req)
        self.assertEqual(ans["status"], 200, ans)
        self.assertEqual(ans["body"]["crew"]["id"], crew["id"])
        self.assertNotEqual(ans["body"]["crew"]["id"], other["id"])

    async def test_a_body_naming_another_crew_is_refused(self):
        crew, other = self.crew("Andromeda"), self.crew("Bootes")
        req = self.drop(crew["id"], {"method": "PUT", "path": "/crew/work",
                                     "body": {"crew_id": other["id"], "number": 5, "phase": "claimed"}})
        await ee_crew_inbox.process_once(self.app, self.handlers)
        ans = _answer(req)
        self.assertEqual(ans["status"], 403, ans)
        self.assertEqual(ans["body"]["code"], "crew_identity_mismatch")


def secrets_hex() -> str:
    import secrets

    return secrets.token_hex(16)

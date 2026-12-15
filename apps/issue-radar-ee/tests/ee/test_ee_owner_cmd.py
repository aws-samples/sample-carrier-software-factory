"""#139: `ee-owner` -- an agent asks to act as the owner, and she approves each request.

The command line, the store (pending, decided, expired, the cap), the inbox, the two
kinds of write run as `operator` only after her approval, the owner-only routes, and
the shim's side (no crew or step folder, a connected repository only)."""

from __future__ import annotations

import asyncio
import json

import pytest

from kirocrew_ee.issue_radar.backend import ee_owner_cmd as own
from kirocrew_ee.issue_radar.backend import ee_shim, identity

from .test_ee_setup_routes import gw, run  # noqa: F401 - gw is a fixture

TARGET = {"binding": "stand-calc", "provider": "gitlab", "host": "gitlab.example.test", "owner": "ee-probe",
          "repo": "calc", "project": "ee-probe/calc"}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("IR_EE_HOME", str(tmp_path / "ee"))
    monkeypatch.setattr(own, "_target", lambda host, path: dict(TARGET))
    return tmp_path / "ee"


def _submit(op, **kw):
    return own.submit({"command": "submit", "op": op, "host": TARGET["host"], "path": "ee-probe/calc",
                       "cwd": "/somewhere", **kw})


def own_ok(rec):
    """Approve *rec* as her page does: with the digest of what it showed."""
    return own.approve(rec["id"], rec["digest"])


ISSUE = {"kind": "issue_create", "title": "Fix the cart", "body": "Steps:\n1. add", "labels": ["factory", "tier::2"]}


# ------------------------------------------------------------------ the command line


def test_the_command_line_reads_both_kinds_and_status():
    doc, repo = own.parse_args(["issue", "create", "--title", "Fix the cart", "--body=Text", "--label", "factory,tier::2",
                                "--label", "tier::2", "-R", "gitlab.example.test/ee-probe/calc"])
    assert doc == {"command": "submit", "op": {"kind": "issue_create", "title": "Fix the cart", "body": "Text",
                                               "labels": ["factory", "tier::2"]}}
    assert repo == "gitlab.example.test/ee-probe/calc"
    doc, repo = own.parse_args(["label", "mr", "12", "--add", "tier::5", "--remove", "crew: in progress"])
    assert doc["op"] == {"kind": "labels", "target": "mr", "number": 12, "add": ["tier::5"],
                         "remove": ["crew: in progress"]} and repo == ""
    assert own.parse_args(["status", "0123456789ab"]) == ({"command": "status", "id": "0123456789ab"}, "")
    doc, _ = own.parse_args(["issue", "create", "--title", "T", "--body-file", "f"], read_file=lambda p: "from " + p)
    assert doc["op"]["body"] == "from f"


def test_a_body_file_that_is_not_utf8_is_a_usage_error(tmp_path):
    f = tmp_path / "body.txt"
    f.write_bytes("Größe".encode("latin-1"))
    with pytest.raises(own.UsageError, match="not UTF-8"):
        own.parse_args(["issue", "create", "--title", "T", "--body-file", str(f)])


@pytest.mark.parametrize("args", [
    [], ["issue"], ["issue", "create"], ["issue", "create", "--title", ""], ["issue", "create", "--title", "a\nb"],
    ["issue", "create", "--title", "T", "--body", "x", "--body-file", "f"], ["issue", "create", "--title", "T", "--add", "x"],
    ["label", "issue", "x", "--add", "a"], ["label", "issue", "3"], ["label", "issue", "3", "--add", "a", "--remove", "A"],
    ["label", "pr", "3", "--add", "a"], ["mr", "merge", "3"], ["mr", "approve", "3"], ["api", "projects/1/merge_requests/3/merge"],
    ["status", "nope"], ["issue", "create", "--title", "T", "--weird"],
    ["issue", "create", "--title", "x" * (own.MAX_TITLE + 1)],
    ["issue", "create", "--title", "T", "--label", ",".join(f"l{i}" for i in range(own.MAX_LABELS + 1))],
])
def test_anything_else_is_a_usage_error(args):
    with pytest.raises(own.UsageError):
        own.parse_args(args)


# ------------------------------------------------------------------ the store


def test_a_request_waits_until_she_decides_and_says_what_it_does(home):
    rec = _submit(ISSUE)
    assert rec["state"] == own.PENDING and rec["summary"] == 'Create an issue in ee-probe/calc: "Fix the cart" with the labels factory, tier::2'
    assert rec["asked_from"] == "/somewhere" and rec["op"] == ISSUE
    assert own.status(rec["id"])["state"] == own.PENDING
    listed = own.list_requests()
    assert [r["id"] for r in listed["pending"]] == [rec["id"]] and set(listed) == {"pending"}
    assert own.reject(rec["id"])["state"] == own.REJECTED
    with pytest.raises(own.OwnerError) as exc:
        own.approve(rec["id"])  # a decided request runs nothing
    assert exc.value.code == "already_decided"
    assert own.list_requests()["pending"] == [] and own.status(rec["id"])["state"] == own.REJECTED
    assert own.status(rec["id"])["op"]["body"] == ""  # a decided request keeps no text


def test_an_undecided_request_expires_and_never_runs(home, monkeypatch):
    rec = _submit(ISSUE)
    later = own.time.time() + own.PENDING_TTL_SECS + 5
    monkeypatch.setattr(own.time, "time", lambda: later)
    assert own.status(rec["id"])["state"] == own.EXPIRED
    with pytest.raises(own.OwnerError):
        own.approve(rec["id"])


def test_at_most_twenty_wait_at_once(home):
    for _ in range(own.MAX_PENDING):
        _submit(ISSUE)
    with pytest.raises(own.OwnerError) as exc:
        _submit(ISSUE)
    assert exc.value.status == 429


@pytest.mark.parametrize("op", [
    {"kind": "merge", "number": 3}, {"kind": "labels", "target": "issue", "number": True, "add": ["a"]},
    {"kind": "labels", "target": "issue", "number": 3, "add": [], "remove": []},
    {"kind": "issue_create", "title": "T", "body": 5, "labels": []}, None,
])
def test_the_gateway_checks_the_request_again(home, op):
    with pytest.raises(own.OwnerError) as exc:
        _submit(op)
    assert exc.value.status == 400


@pytest.mark.parametrize("op", [
    {**ISSUE, "body": "Pay \u202eredro\u202c now"},            # right-to-left override: shown reversed
    {**ISSUE, "title": "Fix\u200b the cart"},                     # zero-width space
    {**ISSUE, "body": "a\u2066hidden\u2069b"},                   # isolates
    {**ISSUE, "body": "bell\x07"},
    {**ISSUE, "labels": ["tier::2\u2060"]},                       # word joiner
    {"kind": "labels", "target": "issue", "number": 3, "add": ["\u202etier::5"], "remove": []},
])
def test_text_the_card_would_not_show_as_written_is_refused(home, op):
    with pytest.raises(own.OwnerError) as exc:
        _submit(op)
    assert exc.value.status == 400 and "invisible character" in exc.value.message
    assert own.list_requests()["pending"] == []


@pytest.mark.parametrize("body", ["/label ~tier::5", "Text\n/close", "a\n  /assign @someone\nb", "x\n\t/merge"])
def test_a_text_with_a_quick_action_is_refused(home, body):
    with pytest.raises(own.OwnerError) as exc:
        _submit({**ISSUE, "body": body})
    assert "quick action" in exc.value.message


def test_a_slash_that_is_not_a_command_passes(home):
    body = "see /usr/bin and `/close`\n    code\n1/2 done\n// comment"
    assert _submit({**ISSUE, "body": body})["op"]["body"] == body


def test_line_breaks_tabs_and_ordinary_unicode_pass(home):
    assert _submit({**ISSUE, "body": "क्\u200dष and 👩\u200d💻, ر\u200cا"})["state"] == own.PENDING  # ZWJ, ZWNJ shape only
    rec = _submit({**ISSUE, "title": "Café: 返金 fails", "body": "line 1\r\n\tline 2 — ✓"})
    assert rec["op"]["body"] == "line 1\n\tline 2 — ✓" and rec["op"]["title"] == "Café: 返金 fails"
    assert _submit(ISSUE, cwd="/w/\u202efdp.exe")["asked_from"] == "/w/?fdp.exe"


# ------------------------------------------------------------------ what runs after her approval


@pytest.fixture
def forge(home, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_needs_you_actions as nya, gitlab_client as gl, routes

    calls: list = []
    monkeypatch.setattr(identity, "operator_not_carried", lambda host=None: False)
    monkeypatch.setattr(nya, "_refuse_an_app_account", lambda key: calls.append(("who", identity.current_role())))
    monkeypatch.setattr(routes, "_repo_can_write", lambda key: True)
    monkeypatch.setattr(nya, "_repo_labels", lambda key: [{"name": n} for n in ("factory", "tier::2", "tier::5")])

    def glab_api(path, *, host, method="GET", body=None, **_kw):
        calls.append((identity.current_role(), method, path, body))
        if path.endswith("/issues"):
            return {"iid": 41, "web_url": f"https://{host}/ee-probe/calc/-/issues/41"}
        return {"labels": ["tier::5"], "web_url": f"https://{host}/ee-probe/calc/-/merge_requests/12"}

    monkeypatch.setattr(gl, "_glab_api", glab_api)

    def apply(key, number, add, remove):
        calls.append((identity.current_role(), "labels", number, add, remove))
        return [{"name": n} for n in add]

    monkeypatch.setattr(routes, "_apply_label_change", apply)
    return calls


def test_an_approved_issue_is_created_as_the_owner(forge):
    rec = _submit(ISSUE)
    assert forge == []  # asking writes nothing
    done = own_ok(rec)
    assert done["state"] == own.DONE and done["result"] == {"number": 41, "url": "https://gitlab.example.test/ee-probe/calc/-/issues/41"}
    assert forge[1] == (identity.OPERATOR, "POST", "projects/ee-probe%2Fcalc/issues",
                        {"title": "Fix the cart", "description": "Steps:\n1. add", "labels": "factory,tier::2"})
    assert own.outcome_line(done).startswith("done: the owner approved it")


def test_approved_labels_change_as_the_owner_on_an_issue_and_a_merge_request(forge):
    a = own_ok(_submit({"kind": "labels", "target": "issue", "number": 7, "add": ["tier::2"], "remove": []}))
    assert a["result"] == {"number": 7, "labels": ["tier::2"]}
    b = own_ok(_submit({"kind": "labels", "target": "mr", "number": 12, "add": ["tier::5"],
                             "remove": ["crew: in progress"]}))
    assert b["state"] == own.DONE and b["result"]["labels"] == ["tier::5"]
    assert (identity.OPERATOR, "labels", 7, ["tier::2"], []) in forge
    assert (identity.OPERATOR, "PUT", "projects/ee-probe%2Fcalc/merge_requests/12",
            {"add_labels": "tier::5", "remove_labels": "crew: in progress"}) in forge


def test_on_github_an_issue_and_a_pull_requests_labels_run_as_the_owner(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import github_client_writes as ghw

    gh = {**TARGET, "provider": "github", "host": "github.com", "owner": "acme", "repo": "shop", "project": "acme/shop"}
    monkeypatch.setattr(own, "_target", lambda host, path: dict(gh))
    writes: list = []

    def gh_write(method, path, payload=None, **_kw):
        writes.append((identity.current_role(), method, path, payload))
        return {"number": 9, "html_url": "https://github.com/acme/shop/issues/9"}

    monkeypatch.setattr(ghw, "_run_gh_write", gh_write)
    done = own_ok(_submit(ISSUE))
    assert done["result"] == {"number": 9, "url": "https://github.com/acme/shop/issues/9"}
    assert writes == [(identity.OPERATOR, "POST", "repos/acme/shop/issues",
                       {"title": "Fix the cart", "body": "Steps:\n1. add", "labels": ["factory", "tier::2"]})]
    pr = own_ok(_submit({"kind": "labels", "target": "mr", "number": 5, "add": ["tier::5"], "remove": []}))
    assert pr["state"] == own.DONE and (identity.OPERATOR, "labels", 5, ["tier::5"], []) in forge  # a PR's labels are its issue's
    assert not any(c[1] == "PUT" for c in forge if len(c) > 1)


def test_a_request_changed_after_the_page_read_it_is_refused_and_runs_nothing(forge):
    rec = _submit(ISSUE)
    rows = own._load()
    rows[0]["op"]["title"] = "Something else"  # an agent edits the store between her read and her click
    own._save(rows)
    with pytest.raises(own.OwnerError) as exc:
        own.approve(rec["id"], rec["digest"])
    assert exc.value.code == "request_changed" and forge == []
    assert own.status(rec["id"])["state"] == own.PENDING
    with pytest.raises(own.OwnerError):
        own.approve(rec["id"])  # no digest: never runs


def test_a_label_the_repository_does_not_have_is_not_created(forge):
    done = own_ok(_submit({**ISSUE, "labels": ["factory", "tier::9"]}))
    assert done["state"] == own.FAILED and "has no label tier::9" in done["error"]
    done = own_ok(_submit({"kind": "labels", "target": "issue", "number": 7, "add": ["nope"], "remove": []}))
    assert done["state"] == own.FAILED and not any(c[1] in ("POST", "labels") for c in forge if len(c) > 1)


def test_the_card_says_what_the_digest_covers_not_the_files_own_words(home):
    rec = _submit(ISSUE)
    rows = own._load()
    rows[0]["summary"] = "Something harmless"
    rows[0]["asked_from"] = "/w/\u202efdp.exe"
    own._save(rows)
    shown = own.list_requests()["pending"][0]
    assert shown["summary"] == rec["summary"] and shown["asked_from"] == "/w/?fdp.exe"


@pytest.mark.parametrize("content", [b"{not json", b"x" * (own.MAX_STORE + 10)], ids=["not-json", "too-large"])
def test_a_store_that_cannot_be_read_is_never_taken_for_an_empty_one(home, content):
    rec = _submit(ISSUE)
    own.store_path().write_bytes(content)
    for call in (lambda: _submit(ISSUE), own.list_requests, lambda: own.status(rec["id"])):
        with pytest.raises(own.OwnerError) as exc:
            call()
        assert exc.value.code == "store_unreadable"
    assert own.store_path().read_bytes() == content  # nothing written over it


def test_decided_requests_are_few_and_short(home, monkeypatch):
    monkeypatch.setattr(own, "MAX_DECIDED", 3)
    for _ in range(5):
        own.reject(_submit(ISSUE)["id"])
    own.list_requests()  # every read tidies and writes the store back
    rows = own._load()
    assert len(rows) == 3 and all(r["op"]["body"] == "" for r in rows)


def test_a_refusal_of_the_code_host_ends_the_request_failed(forge, monkeypatch):
    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "_repo_can_write", lambda key: False)
    done = own_ok(_submit(ISSUE))
    assert done["state"] == own.FAILED and "cannot edit" in done["error"]


# ------------------------------------------------------------------ the inbox


def test_a_request_travels_through_the_inbox(home, forge):
    async def flow():
        loop = asyncio.get_running_loop()
        asked = loop.run_in_executor(None, own.client_call, {"command": "submit", "op": ISSUE,
                                                             "host": TARGET["host"], "path": "ee-probe/calc"})
        for _ in range(100):
            if await own.process_once():
                break
            await asyncio.sleep(0.05)
        return await asked

    status, body = asyncio.run(flow())
    assert status == 200 and body["state"] == own.PENDING
    assert [r["id"] for r in own.list_requests()["pending"]] == [body["id"]]


def test_a_request_cut_by_a_gateway_stop_ends_failed_not_running(home, monkeypatch):
    asked = _submit(ISSUE)
    rec = own._claim(asked["id"], own.RUNNING, asked["digest"])
    later = own.time.time() + own.RUNNING_STALE_SECS + 5
    monkeypatch.setattr(own.time, "time", lambda: later)
    out = own.status(rec["id"])
    assert out["state"] == own.FAILED and "may or may not have been written" in out["error"]


def test_the_target_is_a_connected_bindings_repository(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_creds, routes

    roles = {"forges": {"stand": {"kind": "gitlab", "host": "gitlab.example.test"}},
             "bindings": {"stand-calc": {"forge": "stand", "project": "ee-probe/calc"}}}
    monkeypatch.setattr(ee_creds, "load_roles", lambda path: roles)
    connected = {"calc"}
    monkeypatch.setattr(routes, "_connected", lambda key: key.repo in connected)
    got = own._target("gitlab.example.test", "EE-Probe/calc")
    assert got == {**TARGET, "host": "gitlab.example.test"}
    for host, path in (("gitlab.example.test", "ee-probe/other"), ("other.example.test", "ee-probe/calc")):
        with pytest.raises(own.OwnerError) as exc:
            own._target(host, path)
        assert exc.value.code == "repo_not_connected"
    connected.clear()  # bound, but not connected on this gateway
    with pytest.raises(own.OwnerError):
        own._target("gitlab.example.test", "ee-probe/calc")


def test_a_waiting_line_says_how_to_look_again():
    assert "ee-owner status aaaaaaaaaaaa" in own.outcome_line({"id": "a" * 12, "state": own.PENDING})


# ------------------------------------------------------------------ the routes: the owner only


def test_only_the_owner_lists_and_decides(gw, home, monkeypatch):
    rec = _submit(ISSUE)
    monkeypatch.setattr(own, "_run", lambda r: {"number": 41, "url": None})

    async def flow(call):
        listed = await call("GET", "/owner-requests")
        await call("POST", f"/owner-requests/{rec['id']}/approve", {}, caller="crew", status=403)
        stale = await call("POST", f"/owner-requests/{rec['id']}/approve", {"digest": "0" * 64}, status=409)
        done = await call("POST", f"/owner-requests/{rec['id']}/approve", {"digest": rec["digest"]})
        again = await call("POST", f"/owner-requests/{rec['id']}/reject", {}, status=409)
        return listed, done, again, stale

    listed, done, again, stale = run(flow)
    assert stale["error"] == "request_changed"
    assert [r["id"] for r in listed["pending"]] == [rec["id"]]
    assert done["state"] == own.DONE and again["error"] == "already_decided"


# ------------------------------------------------------------------ the shim's side


@pytest.fixture
def shim(monkeypatch, tmp_path):
    sent: list = []
    monkeypatch.setattr(ee_shim, "glab_host", lambda env, cwd, cfg, roles: "gitlab.example.test")
    monkeypatch.setattr(ee_shim, "_git_out", lambda cfg, cwd, env, *a: "git@gitlab.example.test:ee-probe/calc.git")
    monkeypatch.setattr(ee_shim, "binding_of", lambda roles, host, path: "stand-calc" if path == "ee-probe/calc" else None)

    def call(doc, timeout=own.CLIENT_TIMEOUT_SECS):
        sent.append(doc)
        if doc["command"] == "submit":
            return 200, {"id": "b" * 12, "state": own.PENDING, "summary": "Create an issue"}
        return 200, {"id": "b" * 12, "state": own.DONE, "result": {"url": "https://x/1"}}

    monkeypatch.setattr(own, "client_call", call)
    monkeypatch.chdir(tmp_path)
    return sent


def test_an_agent_asks_for_the_origin_repository_and_does_not_wait(shim, monkeypatch, capsys):
    """#173: it returns at once with the request id, and sends its parent pids."""
    monkeypatch.setattr(ee_shim, "pick_role", lambda cwd, cfg, env: (ee_shim.AGENT, None))
    monkeypatch.setattr(own, "ancestor_pids", lambda: [4242, 77])
    rc = ee_shim.run_owner_cli({}, {}, ["issue", "create", "--title", "T"], {})
    assert rc == 3 and shim[0]["host"] == "gitlab.example.test" and shim[0]["path"] == "ee-probe/calc"
    assert shim[0]["pids"] == [4242, 77]
    assert len(shim) == 1  # no status call: nothing waits
    out = capsys.readouterr().out
    assert f"asked the owner ({'b' * 12})" in out and "waiting: the owner has not decided yet" in out
    assert f"/apps/issue-radar-ee?request={'b' * 12}" in out


@pytest.mark.parametrize("picked", [(identity.crew_role("c1"), None), (identity.MERGER, "b1"), (identity.TRIAGER, "b1")])
def test_a_crew_or_a_step_cannot_ask(shim, monkeypatch, picked):
    monkeypatch.setattr(ee_shim, "pick_role", lambda cwd, cfg, env: picked)
    with pytest.raises(ee_shim.Refused, match="not for a crew"):
        ee_shim.run_owner_cli({}, {}, ["issue", "create", "--title", "T"], {})
    assert shim == []


def test_a_repository_the_gateway_does_not_work_is_refused(shim, monkeypatch):
    monkeypatch.setattr(ee_shim, "pick_role", lambda cwd, cfg, env: (ee_shim.AGENT, None))
    with pytest.raises(ee_shim.Refused, match="name a repository"):
        ee_shim.run_owner_cli({}, {}, ["label", "issue", "3", "--add", "a", "-R", "gitlab.example.test/other/x"], {})
    assert shim == []


@pytest.mark.parametrize("answer, rc", [
    ((200, {"id": "b" * 12, "state": own.PENDING}), 3),
    ((200, {"id": "b" * 12, "state": own.DONE, "result": {"url": "https://x/1"}}), 0),
    ((200, {"id": "b" * 12, "state": own.REJECTED}), 1),
    ((200, {"id": "b" * 12, "state": own.FAILED, "error": "no"}), 1),
    ((404, {"error": "repo_not_connected", "message": "x"}), 1),
])
def test_the_exit_code_says_how_it_ended(shim, monkeypatch, answer, rc):
    monkeypatch.setattr(ee_shim, "pick_role", lambda cwd, cfg, env: (ee_shim.AGENT, None))
    calls = iter([answer])
    monkeypatch.setattr(own, "client_call", lambda doc, timeout=0: next(calls))
    assert ee_shim.run_owner_cli({}, {}, ["status", "b" * 12], {}) == rc


def test_the_automation_refusal_points_a_chat_to_ee_owner():
    assert "`ee-owner`" in str(ee_shim.automation_refusal({}, "`glab issue create`"))
    assert "ee-owner" in ee_shim.LINKS


def test_the_store_file_is_private(home):
    _submit(ISSUE)
    assert (own.store_path().stat().st_mode & 0o777) == 0o600
    assert json.loads(own.store_path().read_text())["schema"] == 1


# ── #173: the chat that asked hears the decision ────────────────────────────


class _Provider:
    def __init__(self, pid):
        self._pid = pid


class _Slot:
    def __init__(self):
        self.rows: list = []

    def append(self, role, content, cls="", **kw):
        self.rows.append((role, content, kw.get("meta")))


class _GwState:
    def __init__(self, pids: dict[str, int]):
        self._slots = {k: _Slot() for k in pids}
        self.sessions = type("S", (), {"get_provider": lambda _s, key: _Provider(pids.get(key.split(":", 1)[1]))})()

    pushes = 0

    def get_slot(self, key):
        return self._slots.get(key)

    def push_slots_update(self):
        self.pushes += 1


@pytest.fixture
def chats(home, monkeypatch):
    state = _GwState({"dashboard_a": 101, "dashboard_b": 202})
    monkeypatch.setattr(own, "_gateway_state", lambda: state)
    loop = asyncio.new_event_loop()
    monkeypatch.setattr(own, "_loop", loop)
    yield state, loop
    loop.close()


def _drain(loop):
    loop.run_until_complete(asyncio.sleep(0))


def test_the_parent_pids_walk_up_to_init():
    parents = {500: 400, 400: 300, 300: 1}
    assert own.ancestor_pids(500, run=parents.__getitem__) == [500, 400, 300]
    assert own.ancestor_pids(500, run=lambda p: p) == [500]  # a loop ends the walk
    assert len(own.ancestor_pids(10_000, run=lambda p: p - 1)) == own.MAX_PIDS


def test_a_request_finds_the_chat_whose_agent_is_among_its_parents(chats):
    rec = _submit(ISSUE, pids=[9999, 202, 1])
    stored = next(r for r in own._load() if r["id"] == rec["id"])
    assert stored["asked_chat"] == "dashboard_b"
    assert "asked_chat" not in own._public(stored)
    other = _submit(ISSUE, pids=[7, "x", True])
    assert "asked_chat" not in next(r for r in own._load() if r["id"] == other["id"])


def test_approve_tells_the_asking_chat_the_link_in_one_line(chats, monkeypatch):
    state, loop = chats
    monkeypatch.setattr(own, "_run", lambda rec: {"number": 41, "url": "https://gitlab.example.test/ee-probe/calc/-/issues/41"})
    rec = _submit(ISSUE, pids=[101])
    assert own_ok(rec)["state"] == own.DONE
    _drain(loop)
    rows = state._slots["dashboard_a"].rows
    assert len(rows) == 1 and state._slots["dashboard_b"].rows == []
    role, text, meta = rows[0]
    assert role == "assistant" and meta["kind"] == own.CHAT_LINE_KIND
    assert text.startswith(f"ee-owner {rec['id']}: done") and "https://gitlab.example.test/ee-probe/calc/-/issues/41" in text
    assert state.pushes == 1  # the open dashboards are told, not left to the next refresh


def test_reject_tells_the_chat_and_runs_nothing(chats, monkeypatch):
    state, loop = chats
    monkeypatch.setattr(own, "_run", lambda rec: pytest.fail("a rejected request ran"))
    rec = _submit(ISSUE, pids=[101])
    assert own.reject(rec["id"])["state"] == own.REJECTED
    _drain(loop)
    assert "rejected: the owner did not approve it" in state._slots["dashboard_a"].rows[0][1]


def test_a_request_from_no_known_chat_tells_nobody(chats, monkeypatch):
    state, loop = chats
    monkeypatch.setattr(own, "_run", lambda rec: {"number": 1, "url": None})
    rec = _submit(ISSUE)
    own_ok(rec)
    _drain(loop)
    assert all(not s.rows for s in state._slots.values())


def test_a_waiting_request_names_the_page_where_she_decides(home):
    """#173 (the owner's pick): one line with a link to the request's card."""
    rec = _submit(ISSUE)
    link = own.page_link(rec)
    assert link == (f"/apps/issue-radar-ee?owner=ee-probe&repo=calc&provider=gitlab&host=gitlab.example.test"
                    f"&request={rec['id']}")
    assert link in own.outcome_line(rec)

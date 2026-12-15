"""EE (#271, step 3 of ``docs/designs/release-and-update.md``, section 6): the notice.

The look reads a web server on this machine, as the reading side's tests do
(``test_ee_release.py``); the bell is a fake of ``needs_you_notify.push``.
"""
from __future__ import annotations

import asyncio
import json
import time

import pytest

from kirocrew_ee.issue_radar.backend import ee_release, ee_release_notice, needs_you_notify

from .test_ee_release import (  # noqa: F401 - channel and gateway are fixtures
    CHANNEL,
    COMMIT,
    INDEX_PATH,
    HOST,
    PATH,
    PROJECT,
    SHA,
    TOKEN,
    _index,
    channel,
    gateway,
)
from .test_ee_setup_routes import gw  # noqa: F401 - gw is a fixture

NOTE = """# Upgrade note: v0.3.0

Previous release: v0.2.0

The note for the agent.

## What changed

- The notice on the factory dashboard.
- A line with a \x1b[31mcontrol\x1b[0m character.

## After the upgrade

- Nothing to do.
"""


@pytest.fixture
def bell(monkeypatch):
    """The notes pushed, and what the next push answers."""
    rung: list = []
    answer = {"result": needs_you_notify.DELIVERED}

    async def push(state, note, *, channel=needs_you_notify.CHANNEL):
        rung.append((channel, note))
        return answer["result"]

    monkeypatch.setattr(needs_you_notify, "push", push)
    ee_release_notice._reset()
    yield type("Bell", (), {"rung": rung, "answer": answer})
    ee_release_notice._reset()


def _look():
    return asyncio.run(ee_release_notice.look({"state": object()}))


#: The project whose package the channel is (#651): the notice links to its issues and release.
PROJECT_PATH = "/api/v4/projects/7"


def _project(web_url=f"https://{HOST}/{PROJECT}", path=PROJECT):
    return {"id": 7, "web_url": web_url, "path_with_namespace": path}


def _serve(channel, version="v0.3.0", core="0.12.1", note=NOTE.encode(), project=None):
    channel.put(INDEX_PATH, _index(version, core))
    channel.put(PROJECT_PATH, _project() if project is None else project)
    if note is not None:
        channel.put(f"{PATH}/{version}/UPGRADE-NOTE.md", note)


# ---------------------------------------------------------------- section 6, items 3 to 7


def test_a_newer_version_for_this_core_is_offered_with_its_note_and_rings_once(gateway, channel, bell):
    _serve(channel)
    out = _look()
    assert out["state"] == "offered"
    assert (out["installed"], out["version"], out["sha256"], out["kirocrew"], out["core"]) == (
        "v0.2.0", "v0.3.0", SHA, "0.12.1", "0.12.1")
    assert out["bundle_url"] == f"{CHANNEL}/v0.3.0/kirocrew-factory-{COMMIT[:12]}.zip"
    assert out["changed"] == ["- The notice on the factory dashboard.", "- A line with a [31mcontrol[0m character."]
    assert out["note_error"] is None and out["error"] is None
    assert out["phrase"] == "upgrade my factory gateway to <zip>"
    assert out["checked_at"].endswith("Z")
    # #651: the release and the project the note's #123 links to.
    assert out["changed_cut"] is False
    assert out["release_url"] == f"https://{HOST}/{PROJECT}/-/releases/v0.3.0"
    assert out["repository"] == {"provider": "gitlab", "host": HOST, "owner": "ee", "repo": "factory"}
    # The note and the project are read with the same login as the index, and only those three are read.
    assert [p for p, _h in channel.seen] == [INDEX_PATH, f"{PATH}/v0.3.0/UPGRADE-NOTE.md", PROJECT_PATH]
    assert channel.tokens() == [TOKEN, TOKEN, TOKEN]
    assert TOKEN not in json.dumps(out)
    (ch, note), = bell.rung
    assert ch == "release" and note.channel == "issue-radar-ee.release"
    assert note.title == "Version v0.3.0 is out" and note.group_key == "release:v0.3.0"
    # #651: the bell opens the app's own address, whose frame draws the notice on every page
    # (ui/tests-ee/ReleaseNotice.test.tsx, "the app's address").
    from kirocrew_ee.issue_radar.backend.app_page import PAGE

    assert note.url == PAGE == "/apps/issue-radar-ee"
    # The next look finds the same version: no second bell.
    assert _look()["state"] == "offered"
    assert len(bell.rung) == 1


def test_a_newer_version_for_another_core_says_so_and_rings_once(gateway, channel, bell):
    _serve(channel, core="0.13.0")
    out = _look()
    assert out["state"] == "other_core"
    assert (out["version"], out["kirocrew"], out["core"]) == ("v0.3.0", "0.13.0", "0.12.1")
    (_ch, note), = bell.rung
    assert note.title == "Version v0.3.0 is out, for another Kiro Crew"
    assert "It needs Kiro Crew 0.13.0; this gateway runs 0.12.1. Nothing will change here." == note.body


def test_nothing_newer_is_the_grey_line_and_no_bell(gateway, channel, bell):
    _serve(channel, version="v0.2.0", note=None)
    out = _look()
    assert (out["state"], out["version"], out["changed"]) == ("current", "v0.2.0", None)
    assert bell.rung == []
    # The note of a version that is not newer is not read.
    assert [p for p, _h in channel.seen] == [INDEX_PATH]


def test_a_rehearsal_on_the_bundles_channel_is_never_offered(gateway, channel, bell):
    # Section 6, item 2 (#271, decision A): an installed factory reads CHANNEL and is never offered one.
    _serve(channel, version="v0.3.0-test.1")
    out = _look()
    assert (out["state"], out["from"], out["rehearsal"]) == ("current", "CHANNEL", True)
    assert bell.rung == []
    assert ee_release.check()["newer"] is False


def test_a_rehearsal_on_the_settings_channel_is_offered_and_says_so(gateway, channel, bell):
    from kirocrew_ee.issue_radar.backend import crew_store, store

    from .test_ee_release import HOST

    rehearsal = CHANNEL + "-rehearsal"
    crew_store.write_settings("ee", "factory", {"release_channel": rehearsal},
                              store.provider_root(root=None, provider="gitlab", host=HOST))
    channel.put(f"{PATH}-rehearsal/latest/latest.json", _index("v0.3.0-test.1"))
    channel.put(f"{PATH}-rehearsal/v0.3.0-test.1/UPGRADE-NOTE.md", NOTE.encode())
    out = _look()
    assert (out["state"], out["version"], out["from"], out["rehearsal"]) == (
        "offered", "v0.3.0-test.1", "release_channel", True)
    assert out["bundle_url"] == f"{rehearsal}/v0.3.0-test.1/kirocrew-factory-{COMMIT[:12]}.zip"
    (_ch, note), = bell.rung
    assert note.title == "Rehearsal version v0.3.0-test.1 is out"
    assert "It is a rehearsal" in note.body
    # The same numbers as the installed version are not newer, rehearsal or not.
    channel.put(f"{PATH}-rehearsal/latest/latest.json", _index("v0.2.0-test.3"))
    assert _look()["state"] == "current"


def test_an_unreadable_channel_is_one_grey_line_with_the_reason_and_no_bell(gateway, channel, bell):
    channel.put(INDEX_PATH, {"message": "403 Forbidden"}, status=403)
    out = _look()
    assert out["state"] == "unreadable"
    assert out["channel"] == CHANNEL and out["error"] == "the channel answered HTTP 403: the account may not read it"
    assert bell.rung == []


def test_no_channel_says_so_and_how_to_upgrade(gateway, channel, bell):
    """#692: a gateway with no channel shows one line that says so and how to upgrade; it reads
    nothing and rings no bell."""
    (gateway / "CHANNEL").unlink()
    out = _look()
    assert (out["state"], out["channel"]) == ("no_channel", None)
    assert out["error"] == ee_release.NO_CHANNEL
    assert channel.seen == [] and bell.rung == []


def test_a_channel_file_that_is_not_an_address_is_the_unreadable_line(gateway, channel, bell):
    # The claude-opus-5.5 review of 5e22aef1: it said nothing at all before.
    (gateway / "CHANNEL").write_text("ftp://somewhere\n")
    out = _look()
    assert (out["state"], out["channel"]) == ("unreadable", None)
    assert out["error"].startswith("CHANNEL: a channel address starts with https://")
    assert channel.seen == [] and bell.rung == []


def test_the_bell_goes_through_the_real_push_on_the_release_channel(gateway, channel, monkeypatch):
    # Both reviews of 5e22aef1: the real push with channel="release", not the fake.
    from kiro_crew.notifications.bus import NotificationBus

    notes: list = []
    monkeypatch.setattr(needs_you_notify.notifications_push, "_resolve_app_channels",
                        lambda _app: {"needs-you": "default", "release": "default"})
    state = type("S", (), {"notification_bus": NotificationBus(notes.append), "last_notification_persist": None})()
    ee_release_notice._reset()
    _serve(channel)
    asyncio.run(ee_release_notice.look({"state": state}))
    asyncio.run(ee_release_notice.look({"state": state}))
    [note] = notes
    assert note["channel"] == "issue-radar-ee.release" and note["title"] == "Version v0.3.0 is out"
    assert state.notification_bus.is_registered("issue-radar-ee.release")
    # Without the channel in the manifest the note is dropped, and not tried again.
    ee_release_notice._reset()
    monkeypatch.setattr(needs_you_notify.notifications_push, "_resolve_app_channels",
                        lambda _app: {"needs-you": "default"})
    _serve(channel, version="v0.4.0")
    asyncio.run(ee_release_notice.look({"state": state}))
    assert len(notes) == 1
    ee_release_notice._reset()


def test_a_note_that_cannot_be_read_still_offers_the_version(gateway, channel, bell):
    _serve(channel, note=b"# Upgrade note: v0.3.0\n\nno sections\n")
    out = _look()
    assert out["state"] == "offered" and out["changed"] is None
    assert out["note_error"] == 'the note has no "What changed" section'
    channel.answers.pop(f"{PATH}/v0.3.0/UPGRADE-NOTE.md")
    assert _look()["note_error"] == "the note answered HTTP 404"


def test_before_the_first_look_nothing_is_shown(bell):
    assert ee_release_notice.notice()["state"] == "none"


# ---------------------------------------------------------------- Later and the bell's memory


def test_later_hides_the_version_until_a_newer_one(gateway, channel, bell):
    _serve(channel)
    _look()
    assert ee_release_notice.later()["state"] == "later"
    assert _look()["state"] == "later"  # the same version, looked at again
    _serve(channel, version="v0.4.0")
    assert _look()["state"] == "offered"
    assert [n.title for _c, n in bell.rung] == ["Version v0.3.0 is out", "Version v0.4.0 is out"]


def test_a_failed_look_keeps_later(gateway, channel, bell):
    # The gpt-5.6-sol review of 799a9d0c: a look that cannot read the index names no version.
    _serve(channel)
    _look()
    ee_release_notice.later()
    channel.put(INDEX_PATH, {"message": "502"}, status=502)
    assert _look()["state"] == "unreadable"
    _serve(channel)
    assert _look()["state"] == "later"
    assert len(bell.rung) == 1


def test_later_lasts_until_the_next_start(gateway, channel, bell):
    _serve(channel)
    _look()
    ee_release_notice.later()
    ee_release_notice._reset()  # a start: the memory of Later is gone, the bell's file is not
    assert _look()["state"] == "offered"
    assert len(bell.rung) == 1


def test_later_on_a_current_gateway_changes_nothing(gateway, channel, bell):
    _serve(channel, version="v0.2.0", note=None)
    _look()
    assert ee_release_notice.later()["state"] == "current"


def test_a_deferred_bell_is_tried_at_the_next_look(gateway, channel, bell):
    _serve(channel)
    bell.answer["result"] = needs_you_notify.DEFERRED
    _look()
    bell.answer["result"] = needs_you_notify.DELIVERED
    _look()
    _look()
    assert len(bell.rung) == 2
    kept = json.loads((ee_release_notice._path()).read_text())
    assert kept == {"version": 1, "rung": ["v0.3.0"]}


def test_a_look_that_raises_is_an_unreadable_line(gateway, channel, bell, monkeypatch):
    def boom(*_a, **_kw):
        raise RuntimeError("no")

    monkeypatch.setattr(ee_release, "check", boom)
    out = _look()
    assert out["state"] == "unreadable" and out["error"] == "the look failed (RuntimeError)"


def test_a_note_of_120_lines_is_returned_whole(gateway, channel, bell):
    # #651: no cut at 40 lines or 4,000 characters; the section ends at the next "## ".
    section = [f"- line {i}, a sentence of the note that goes on for a while" for i in range(120)]
    _serve(channel, note=("## What changed\n\n" + "\n".join(section) + "\n\n## After\n- x\n").encode())
    out = _look()
    assert out["changed"] == section and out["changed_cut"] is False
    with pytest.raises(ValueError, match="not UTF-8"):
        ee_release.changed_of(b"## What changed\n\xff\n")


def test_a_section_over_the_notes_limit_is_cut_and_says_so():
    # #651: only MAX_INDEX_BYTES are read; a section still open there is cut at a whole line.
    line = "- a line of the section, wrapped at about a hundred characters as the note is written"
    many = (ee_release.MAX_INDEX_BYTES // len(line)) + 50
    body = ("## What changed\n" + "\n".join(f"{line} {i}" for i in range(many)) + "\n## After\n").encode()
    lines, cut = ee_release.changed_of(body)
    assert cut is True and lines[0] == f"{line} 0"
    assert all(x == f"{line} {i}" for i, x in enumerate(lines))
    assert sum(len(x) + 1 for x in lines) <= ee_release.MAX_INDEX_BYTES
    # A cut that splits a character of the last line is no reason to refuse the note.
    wide = "- " + "é" * 49  # 101 bytes with its newline; the limit falls inside an "é"
    split = ("## What changed\n\n" + "\n".join([wide] * 700)).encode()
    assert split[:ee_release.MAX_INDEX_BYTES].decode("utf-8", "replace").endswith("\ufffd")
    assert ee_release.changed_of(split) == ([wide] * 648, True)
    # A section that ends before the limit is whole, however long the rest of the note is.
    long_tail = ("## What changed\n- short\n## After\n" + "x" * ee_release.MAX_INDEX_BYTES).encode()
    assert ee_release.changed_of(long_tail) == (["- short"], False)


@pytest.mark.parametrize("project", [
    _project(web_url="https://elsewhere.example.test/ee/factory"),
    _project(web_url=f"http://{HOST}/ee/factory"),
    _project(web_url=f"https://{HOST}/ee/other"),
    _project(path="factory"),
    _project(web_url=f"https://user@{HOST}/ee/factory"),
    ["not", "a", "project"],
])
def test_a_project_answer_that_is_not_this_channels_project_gives_no_links(gateway, channel, bell, project):
    _serve(channel, project=project)
    out = _look()
    assert out["state"] == "offered" and out["changed"]
    assert out["release_url"] is None and out["repository"] is None


def test_a_project_that_cannot_be_read_gives_no_links(gateway, channel, bell):
    _serve(channel)
    channel.answers.pop(PROJECT_PATH)
    out = _look()
    assert out["state"] == "offered" and out["changed"]
    assert out["release_url"] is None and out["repository"] is None


def test_get_release_keeps_its_answer(gateway, channel):
    # The notice's keys are only in the look's answer, not in GET /release (step 2).
    _serve(channel)
    assert set(ee_release.check()) == {"installed", "newest", "newer", "rehearsal", "sha256", "kirocrew", "core",
                                       "core_fits", "channel", "from", "login", "error"}
    assert [p for p, _h in channel.seen] == [INDEX_PATH]


# ---------------------------------------------------------------- the look at start and every 6 hours


def test_the_app_starts_and_stops_the_look():
    # Both reviews of 2fb9b50a: the hooks are registered with the app.
    from aiohttp import web

    from kirocrew_ee.issue_radar.backend import routes

    probe = web.Application()
    routes.register_routes(probe)
    assert ee_release_notice.start in probe.on_startup and ee_release_notice.stop in probe.on_cleanup


class _Clock:
    """A clock the loop reads (``_now``) and a wait (``_wait``) that moves it instead of waiting.
    After *rounds* waits, a wait blocks for real, so the loop stops there until ``stop``."""

    def __init__(self, monkeypatch, rounds, on_wait=None):
        self.now, self.waits, self.rounds, self.on_wait = 1_000_000.0, [], rounds, on_wait
        monkeypatch.setattr(ee_release_notice, "_now", lambda: self.now)
        monkeypatch.setattr(ee_release_notice, "_wait", self.wait)

    async def wait(self, due):
        self.waits.append(due)
        if len(self.waits) > self.rounds:
            await asyncio.Event().wait()
        if self.on_wait:
            self.on_wait(len(self.waits))
        self.now += due


def _run_loop(app, until, spins=400):
    """Start the loop, let it run until *until()* or *spins* turns, stop it; the task."""
    async def main():
        await ee_release_notice.start(app)
        task = ee_release_notice._task
        await ee_release_notice.start(app)  # a second start does not start a second loop
        assert ee_release_notice._task is task
        for _ in range(spins):
            if until():
                break
            await asyncio.sleep(0.01)
        await ee_release_notice.stop(app)
        await asyncio.sleep(0)
        return task

    return asyncio.run(main())


def test_the_loop_looks_at_start_then_every_3_minutes_and_stop_ends_it(monkeypatch):
    looks = []

    async def look(app):
        looks.append(clock.now)
        ee_release_notice._checked_at = clock.now
        return {}

    monkeypatch.setattr(ee_release_notice, "look", look)
    monkeypatch.setattr(ee_release_notice, "look_setting", lambda: None)
    clock = _Clock(monkeypatch, rounds=2)
    task = _run_loop({"state": None}, lambda: len(clock.waits) > 2)
    assert ee_release_notice.LOOK_SECS == 180 and ee_release_notice.look_every() == 180
    assert [b - a for a, b in zip(looks, looks[1:])] == [180, 180]
    assert clock.waits == [180, 180, 180]
    assert task.done() and ee_release_notice._task is None
    ee_release_notice._reset()


def test_with_the_default_a_new_release_is_offered_within_one_look_with_no_check_now(
        gateway, channel, bell, monkeypatch):
    # #602, "Done when" 1: the gateway is current; a release comes out while it waits; the next
    # look, one interval later, offers it and rings once. Nobody pressed Check now.
    # #631: the look keeps its answer, so the notice says "offered", before the bell has rung:
    # wait for the bell itself. A slow read of what was rung (a loaded CI runner) shows the race.
    _serve(channel, version="v0.2.0")
    clock = _Clock(monkeypatch, rounds=1, on_wait=lambda n: _serve(channel) if n == 1 else None)
    rung = ee_release_notice._rung

    def slow_rung():
        time.sleep(0.05)
        return rung()

    monkeypatch.setattr(ee_release_notice, "_rung", slow_rung)
    _run_loop({"state": object()}, lambda: bool(bell.rung))
    assert clock.waits[0] == pytest.approx(180)
    assert ee_release_notice.notice()["state"] == "offered"
    assert [n.title for _c, n in bell.rung] == ["Version v0.3.0 is out"]


def test_an_unreadable_channel_is_asked_less_often_and_check_now_still_looks(gateway, channel, bell, monkeypatch):
    # #602, "Done when" 3: the channel refuses the look.
    channel.put(INDEX_PATH, {"message": "403 Forbidden"}, status=403)
    clock = _Clock(monkeypatch, rounds=0)
    _run_loop({"state": object()}, lambda: len(clock.waits) >= 1)
    assert ee_release_notice.notice()["state"] == "unreadable"
    assert clock.waits == [pytest.approx(ee_release_notice.BACKOFF_SECS)] and ee_release_notice.BACKOFF_SECS == 1800
    assert ee_release_notice.wait_secs(180, "current") == 180
    assert ee_release_notice.wait_secs(3600, "unreadable") == 3600  # a longer value is kept
    assert ee_release_notice.wait_secs(0, "unreadable") is None
    _serve(channel)
    assert _look()["state"] == "offered"  # Check now looks at once, whatever the back-off


def test_one_bell_per_version_however_many_looks_see_it(gateway, channel, bell):
    _serve(channel)
    for _ in range(5):
        assert _look()["state"] == "offered"
    assert len(bell.rung) == 1


def test_a_new_value_is_read_without_a_restart_and_kept_across_one(gateway, channel, bell, monkeypatch):
    # #602, "Done when" 2. The first look is at the clock's start; the loop waits 180 s. The
    # person picks "only at start" (no look), then 2 minutes after 150 s: the loop looks at once.
    _serve(channel, version="v0.2.0")
    now = {"t": 1_000_000.0}
    monkeypatch.setattr(ee_release_notice, "_now", lambda: now["t"])
    looks = []
    real_look = ee_release_notice.look

    async def look(app):
        looks.append(now["t"])
        return await real_look(app)

    monkeypatch.setattr(ee_release_notice, "look", look)

    async def main():
        await ee_release_notice.start({"state": object()})
        for _ in range(200):
            if looks:
                break
            await asyncio.sleep(0.01)
        await asyncio.to_thread(ee_release_notice.set_look_every, 0)
        await asyncio.sleep(0.05)
        now["t"] += 150
        await asyncio.to_thread(ee_release_notice.set_look_every, 120)
        for _ in range(200):
            if len(looks) >= 2:
                break
            await asyncio.sleep(0.01)
        await ee_release_notice.stop()

    asyncio.run(main())
    assert len(looks) == 2 and looks[1] - looks[0] == 150
    ee_release_notice._reset()  # a restart forgets what is in memory; the value is in the app's data
    assert ee_release_notice.look_every() == 120 and ee_release_notice.look_setting() == 120
    with pytest.raises(ValueError):
        ee_release_notice.set_look_every(7)
    with pytest.raises(ValueError):
        ee_release_notice.set_look_every(True)
    assert ee_release_notice.look_every() == 120


# ---------------------------------------------------------------- the routes


def test_the_notice_routes_answer_the_owner(tmp_path, monkeypatch, gw, bell):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_factory_start

    from .test_ee_config import run

    monkeypatch.setattr(ee_factory_start, "tools_dir", lambda: tmp_path / "no-package")

    async def flow(call):
        before = await call("GET", "/release/notice")
        checked = await call("POST", "/release/check")
        hidden = await call("POST", "/release/later")
        return before, checked, hidden

    before, checked, hidden = run(flow)
    assert before["state"] == "none" and before["checked_at"] is None
    assert checked["state"] == "no_channel" and checked["checked_at"] is not None  # #692
    assert hidden["state"] == "no_channel"


def test_the_notice_routes_are_not_for_an_agent(gw, bell):  # noqa: F811
    from aiohttp.test_utils import TestClient, TestServer

    from .test_ee_setup_routes import _app

    async def main():
        async with TestClient(TestServer(_app())) as client:
            out = []
            for method, path in (("GET", "notice"), ("POST", "check"), ("POST", "later"), ("GET", "look"),
                                 ("PUT", "look")):
                resp = await client.request(method, f"/api/apps/issue-radar-ee/release/{path}",
                                            headers={"X-Test-Caller": "crew", "Content-Type": "application/json"},
                                            data="{}")
                out.append(resp.status)
            return out

    assert asyncio.run(main()) == [403] * 5


def test_the_look_route_reads_and_sets_the_gateways_value(tmp_path, monkeypatch, gw, bell):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import store

    from .test_ee_config import run

    monkeypatch.setattr(store, "app_data_dir", lambda name: tmp_path / "apps" / name / "data")

    async def flow(call):
        before = await call("GET", "/release/look")
        put = await call("PUT", "/release/look", {"every_secs": 600})
        after = await call("GET", "/release/look")
        bad = await call("PUT", "/release/look", {"every_secs": 61}, status=400)
        off = await call("PUT", "/release/look", {"every_secs": 0})
        return before, put, after, bad, off

    before, put, after, bad, off = run(flow)
    assert before == {"every_secs": 180, "set": False, "default": 180, "backoff_secs": 1800,
                      "choices": [0, 120, 180, 300, 600, 1800, 3600, 21600]}
    assert put["every_secs"] == 600 and put["set"] is True and after == put
    assert bad["error"] == "bad_request" and "one of 0, 120, 180" in bad["message"]
    assert off["every_secs"] == 0
    doc = json.loads((tmp_path / "apps" / "issue-radar-ee" / "data" / "ee-release-look.json").read_text())
    assert doc == {"version": 1, "every_secs": 0}

"""The bell note when something starts to need the person (#100, backend/needs_you_notify.py).

The rows come from ``GET /needs-you`` on a factory install (the fixtures of
test_ee_merger_report), the bus is the core's real one with a sink that keeps
the notes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from kirocrew_ee.issue_radar.backend import ee_needs_you, needs_you_notify
from kiro_crew.notifications.bus import NotificationBus

from .test_ee_merger_report import BLOCKED, _ran, _report, _waiting, factory  # noqa: F401 - factory is a fixture
from .test_ee_needs_you import HEAD58, HEAD61, KEY, _pull
from .test_ee_repo_state import app_data  # noqa: F401 - a fixture
from .test_ee_setup_routes import gw  # noqa: F401 - a fixture


class _State:
    def __init__(self) -> None:
        self.notes: list[dict[str, Any]] = []
        self.notification_bus = NotificationBus(self.notes.append)
        self.last_notification_persist = None


class _Limiter:
    def __init__(self, allow: bool) -> None:
        self.ok = allow

    def allow(self, _app: str) -> bool:
        return self.ok


@pytest.fixture
def bell(factory, monkeypatch):  # noqa: F811
    monkeypatch.setattr(needs_you_notify.notifications_push, "_resolve_app_channels",
                        lambda _app: {"needs-you": "default"})
    monkeypatch.setattr(ee_needs_you, "_read_list_again", lambda *_a: False)
    state = _State()

    def poll() -> int:
        return asyncio.run(needs_you_notify.poll({"state": state}, KEY))

    factory.cache([], [_pull(58, "Show the app version in the footer", HEAD58),
                       _pull(61, "Bump the parser", HEAD61)])
    return state, poll


def test_the_first_pass_only_remembers_what_already_waits(bell):
    state, poll = bell
    _ran(_report(waiting=[_waiting(58, HEAD58)]))
    assert poll() == 0 and state.notes == []
    assert poll() == 0 and state.notes == []  # still the same state


def test_a_row_that_appears_pushes_one_note_and_a_new_reason_pushes_again(bell):
    state, poll = bell
    _ran(_report(), ended_at="2026-11-08T00:00:00Z")
    poll()  # the first pass: nothing waits
    _ran(_report(blocked=[{**BLOCKED, "number": 61, "head": HEAD61}]), ended_at="2026-11-08T00:01:00Z")
    assert poll() == 1
    [note] = state.notes
    assert note["title"].startswith("!61 needs you: check not green: ai-review-m-one=review infra failure")
    assert note["body"] == "Fix: Bump the parser"
    assert note["group_key"] == "needs-you:northwind/storefront!61"
    assert note["url"] == ("/apps/issue-radar-ee?owner=northwind&repo=storefront&provider=gitlab"
                           f"&host={KEY.host}&needs=pull-61")
    assert poll() == 0 and len(state.notes) == 1  # a second tick with the same state pushes nothing
    _ran(_report(blocked=[{**BLOCKED, "number": 61, "head": HEAD61, "kind": "forge",
                           "text": "merge refused by the forge: 405 Method Not Allowed"}]),
         ended_at="2026-11-08T00:02:00Z")
    assert poll() == 1 and state.notes[-1]["title"] == "!61 needs you: merge refused by the forge: 405 Method Not Allowed"


def test_an_approval_wait_pushes_a_note_with_approve(bell):
    state, poll = bell
    _ran(_report(), ended_at="2026-11-08T00:00:00Z")
    poll()
    _ran(_report(waiting=[_waiting(58, HEAD58)]), ended_at="2026-11-08T00:01:00Z")
    assert poll() == 1 and state.notes[0]["body"] == "Approve: Show the app version in the footer"
    assert state.notes[0]["title"].startswith("!58 needs you: ")


def test_a_deferred_note_is_tried_again_on_the_next_tick(bell):
    state, poll = bell
    _ran(_report(), ended_at="2026-11-08T00:00:00Z")
    poll()
    _ran(_report(blocked=[{**BLOCKED, "number": 61, "head": HEAD61}]), ended_at="2026-11-08T00:01:00Z")
    state.notification_rate_limiter = _Limiter(False)
    assert poll() == 0 and state.notes == []
    state.notification_rate_limiter = _Limiter(True)
    assert poll() == 1 and len(state.notes) == 1


def test_a_row_that_went_away_and_came_back_pushes_again(bell):
    state, poll = bell
    _ran(_report(), ended_at="2026-11-08T00:00:00Z")
    poll()
    _ran(_report(blocked=[{**BLOCKED, "number": 61, "head": HEAD61}]), ended_at="2026-11-08T00:01:00Z")
    assert poll() == 1
    _ran(_report(), ended_at="2026-11-08T00:02:00Z")
    assert poll() == 0
    _ran(_report(blocked=[{**BLOCKED, "number": 61, "head": HEAD61}]), ended_at="2026-11-08T00:03:00Z")
    assert poll() == 1 and len(state.notes) == 2


def test_a_code_host_the_radar_cannot_read_rings_once_and_goes_with_a_good_read(bell):
    """#611, "Done when" 2: five failed passes in a row give one Stopped row and one note,
    whatever the reason of each later failure; the next good read takes the row away."""
    from kirocrew_ee.issue_radar.backend import ee_reach

    state, poll = bell
    ee_reach._reset()
    _ran(_report(), ended_at="2026-11-08T00:00:00Z")
    poll()  # the first pass: nothing waits

    def failed_pass(exc):
        ee_reach.note(KEY, False, exc)
        ee_reach.end_pass(KEY)

    for _ in range(4):
        failed_pass(TimeoutError())
        assert poll() == 0
    failed_pass(TimeoutError())
    assert poll() == 1
    [note] = state.notes
    assert note["title"] == f"northwind/storefront needs you: The radar cannot read {KEY.host}: the read timed out"
    assert note["body"] == "Fix: Automation"
    failed_pass(ConnectionRefusedError())  # another reason: still the same row, no second note
    assert poll() == 0 and len(state.notes) == 1
    (row,) = [r for r in ee_needs_you.needs_you(KEY)["groups"] if r["key"] == "stopped"][0]["rows"]
    assert row["reason"] == f"The radar cannot read {KEY.host}: the network failed (ConnectionRefusedError)"
    assert row["stopped"]["consequence"] == "Crews are not woken until it answers"
    ee_reach.note(KEY, True)
    ee_reach.end_pass(KEY)
    assert poll() == 0
    assert not [r for r in ee_needs_you.needs_you(KEY)["groups"] if r["key"] == "stopped" and r["rows"]]
    ee_reach._reset()


def test_the_manifests_declare_the_channel():
    here = Path(needs_you_notify.__file__).resolve()
    for path in (here.parents[1] / "app.json", here.parents[4] / "app" / "issue-radar-ee" / "app.json"):
        channels = json.loads(path.read_text(encoding="utf-8"))["notifications"]["channels"]
        assert needs_you_notify.CHANNEL in [c["id"] for c in channels], path


def test_a_stale_first_answer_seeds_nothing_so_what_already_waits_is_not_announced(bell, monkeypatch):
    # The review of !143: a repository connected a minute ago has no cache and no report yet; the
    # first pass must not seed an empty state that the next pass would then announce against.
    state, poll = bell
    real = ee_needs_you.needs_you
    monkeypatch.setattr(needs_you_notify.ee_needs_you, "needs_you", lambda key: {**real(key), "groups": [], "stale": True})
    assert poll() == 0 and not needs_you_notify._path(KEY).exists()
    monkeypatch.setattr(needs_you_notify.ee_needs_you, "needs_you", real)
    _ran(_report(waiting=[_waiting(58, HEAD58)]))
    assert poll() == 0 and state.notes == []  # the first complete answer seeds; nothing is announced

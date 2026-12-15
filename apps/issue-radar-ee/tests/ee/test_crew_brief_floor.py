"""#150: a crew that lost its brief is sent it again, once, and every nudge names its ledger tool.

Crew Superman lost its brief to a compaction on 2026-11-16 and then to a gateway
restart; the brief stayed in the gateway's transcript, so ``brief_is_present`` kept
saying yes, and the crew recorded its work in Kiro Crew's session ledger instead of
the Radar ledger for days.
"""

from __future__ import annotations

from typing import Any

import pytest

from kirocrew_ee.issue_radar.backend import core_compat, crew_runtime_prompt as prompt

OLD = "2026-11-16T06:34:00.000000+00:00"
MID = "2026-11-17T10:45:00.000000+00:00"
NEW = "2026-11-19T22:12:00.000000+00:00"


class Slot:
    def __init__(self, rows: list[dict[str, Any]]):
        self.messages = rows


def _brief_row(ts: str) -> dict[str, Any]:
    return {"role": "user", "content": prompt.brief_text() + "\n\n---\n\n[crew turn] nudge", "ts": ts}


def _notice(ts: str, notice: str = "") -> dict[str, Any]:
    meta: dict[str, Any] = {"kind": "compaction"}
    if notice:
        meta["notice"] = notice
    return {"role": "assistant", "content": "🔄 Auto-compacted at 80%.", "ts": ts, "meta": meta}


@pytest.fixture(autouse=True)
def _process_started_long_ago(monkeypatch):
    monkeypatch.setattr(prompt, "_brief_cache", None)
    monkeypatch.setattr(prompt, "PROCESS_STARTED_AT", "2026-11-01T00:00:00+00:00")
    yield
    monkeypatch.setattr(prompt, "_brief_cache", None)


def test_a_brief_before_the_last_compaction_is_gone():
    assert prompt.brief_is_present(Slot([_brief_row(OLD)]))
    assert not prompt.brief_is_present(Slot([_brief_row(OLD), _notice(MID)]))


def test_a_brief_after_the_last_compaction_is_there():
    assert prompt.brief_is_present(Slot([_brief_row(OLD), _notice(MID), _brief_row(NEW)]))


def test_a_recycle_or_a_session_reload_is_a_reset_too():
    assert not prompt.brief_is_present(Slot([_brief_row(OLD), _notice(MID, "session_recycled")]))
    reload = {"role": "assistant", "content": "Session reloaded.", "ts": MID, "meta": {"kind": "session_reload"}}
    assert not prompt.brief_is_present(Slot([_brief_row(OLD), reload]))


def test_a_stuck_turn_notice_is_not_a_reset():
    """It borrows the compaction tag but the model's context is untouched."""
    assert prompt.brief_is_present(Slot([_brief_row(OLD), _notice(MID, "stuck_turn")]))


def test_a_failed_or_waiting_compaction_is_not_a_reset():
    """A failed one repeats after every cooldown: counting it would resend 48 KB each time."""
    for text in ("❌ Compaction failed: unknown error", "⚠ Auto-compact failed at 91% — will retry after cooldown.",
                 "⏸ Context reached 90%. The session is waiting for its sub-agents to finish before it restarts."):
        row = {**_notice(MID), "content": text}
        assert prompt.brief_is_present(Slot([_brief_row(OLD), row])), text


def test_a_brief_from_before_this_process_started_is_gone(monkeypatch):
    """A gateway restart: the transcript is reloaded, the model's memory is not."""
    monkeypatch.setattr(prompt, "PROCESS_STARTED_AT", MID)
    assert not prompt.brief_is_present(Slot([_brief_row(OLD)]))
    assert prompt.brief_is_present(Slot([_brief_row(OLD), _brief_row(NEW)]))


def test_a_resent_brief_counts_on_the_next_nudge_so_it_is_sent_once():
    slot = Slot([_brief_row(OLD), _notice(MID)])
    assert not prompt.brief_is_present(slot)
    slot.messages.append(_brief_row(NEW))
    assert prompt.brief_is_present(slot)
    assert prompt.brief_is_present(slot)


@pytest.mark.parametrize("routes, tool, other", [(True, '`app_request` (app `issue-radar-ee`, `method: "PUT"`, `path: "/crew/work"`)', "ee-crew"),
                                                 (False, "`ee-crew record`", "app_request")])
def test_every_nudge_names_the_radar_ledger_tool(monkeypatch, routes, tool, other):
    monkeypatch.setattr(core_compat, "has_agent_routes", lambda: routes)
    text = prompt.compose_nudge({"name": "Superman", "owner": "o", "repo": "r", "id": "c_1",
                                 "labels": [], "max_open": 3, "open_count": 0, "items": []})
    assert "Record every step with " + tool in text and other not in text
    assert "`session_ledger_record` is not your ledger" in text


def test_a_cached_loop_message_that_disagrees_with_the_transcript_needs_a_refresh():
    """An idle-timer turn sends the loop's cached message: it must carry the brief
    exactly while the session has lost it."""
    nudge_only = "[crew turn] nudge"
    with_brief = prompt.brief_text() + "\n\n---\n\n" + nudge_only
    lost = Slot([_brief_row(OLD), _notice(MID)])
    held = Slot([_brief_row(OLD), _notice(MID), _brief_row(NEW)])
    assert prompt.loop_message_stale(lost, nudge_only)
    assert not prompt.loop_message_stale(lost, with_brief)
    assert prompt.loop_message_stale(held, with_brief)
    assert not prompt.loop_message_stale(held, nudge_only)


# ── the watchdog: working off the books ─────────────────────────────────────


def _turn(ts: str, tools: int = 1) -> list[dict[str, Any]]:
    rows = [{"role": "user", "content": "[crew turn] Superman · o/r · id c_1", "ts": ts}]
    rows += [{"role": "tool", "content": "session_ledger_record", "ts": ts}] * tools
    rows.append({"role": "assistant", "content": "done", "ts": ts})
    return rows


T1, T2, T3, T4 = ("2026-11-19T22:00:00+00:00", "2026-11-19T22:10:00+00:00",
                  "2026-11-19T22:20:00+00:00", "2026-11-19T22:30:00+00:00")


@pytest.fixture
def books(monkeypatch):
    monkeypatch.setattr(prompt, "_off_books", {})
    return prompt


def test_three_working_turns_without_a_ledger_line_flag_the_crew(books):
    rows = _turn(T1) + _turn(T2) + _turn(T3)
    turns = books.unrecorded_working_turns(rows, since="", running=False)
    assert [t["ts"] for t in turns] == [T1, T2, T3]
    assert books.note_ledger_upkeep("crew-c_1", turns) and books.off_the_books("crew-c_1")


def test_a_ledger_line_clears_the_flag(books):
    rows = _turn(T1) + _turn(T2) + _turn(T3)
    books.note_ledger_upkeep("crew-c_1", books.unrecorded_working_turns(rows, since="", running=False))
    turns = books.unrecorded_working_turns(rows, since=T2, running=False)
    assert [t["ts"] for t in turns] == [T3]
    assert not books.note_ledger_upkeep("crew-c_1", turns) and not books.off_the_books("crew-c_1")


def test_a_turn_without_a_tool_call_or_still_running_does_not_count(books):
    rows = _turn(T1) + _turn(T2, tools=0) + _turn(T3) + _turn(T4)
    assert [t["ts"] for t in books.unrecorded_working_turns(rows, since="", running=True)] == [T1, T3]


def test_the_flag_sends_the_brief_once_per_streak(books):
    """The brief a crew got before it went off the books no longer counts; the one
    resent on the next turn does, and more unrecorded turns do not send it again."""
    slot = Slot([_brief_row(OLD)] + _turn(T1) + _turn(T2) + _turn(T3))
    slot.key = "crew-c_1"
    assert books.brief_is_present(slot)
    books.note_ledger_upkeep("crew-c_1", books.unrecorded_working_turns(slot.messages, "", False))
    assert not books.brief_is_present(slot)
    slot.messages += [_brief_row(T4)] + _turn(T4)
    books.note_ledger_upkeep("crew-c_1", books.unrecorded_working_turns(slot.messages, "", False))
    assert books.brief_is_present(slot)


def test_an_idle_crew_whose_sweeps_fold_into_one_line_is_not_flagged(books, monkeypatch):
    """#150 review: repeated sweeps fold into the first line, so the newest line's time
    stays at the start of the idle stretch; the crew's last accepted write moves on."""
    monkeypatch.setattr(books, "_last_write", {})
    rows = _turn(T1) + _turn(T2) + _turn(T3) + _turn(T4)
    assert len(books.unrecorded_working_turns(rows, since=T1, running=False)) == 3
    books._last_write["crew-c_1"] = "2026-11-19T22:31:00+00:00"  # the sweep of the T4 turn
    since = books.ledger_upkeep_since("crew-c_1", T1)
    assert books.unrecorded_working_turns(rows, since=since, running=False) == []


def test_turns_from_before_a_restart_are_never_counted(books, monkeypatch):
    """#150 review: a restart forgets the accepted writes; an idle crew's reloaded
    transcript must not flag it on the first pass."""
    monkeypatch.setattr(books, "_last_write", {})
    monkeypatch.setattr(books, "PROCESS_STARTED_AT", "2026-11-19T22:25:00+00:00")
    rows = _turn(T1) + _turn(T2) + _turn(T3) + _turn(T4)
    since = books.ledger_upkeep_since("crew-c_1", T1)
    assert [t["ts"] for t in books.unrecorded_working_turns(rows, since=since, running=False)] == [T4]


def test_a_cached_message_with_the_other_brief_variant_is_stale(monkeypatch):
    """#150 review: after a core change the cached message may hold the brief naming
    the other ledger tool; it must be recomposed, not sent on every idle turn."""
    monkeypatch.setattr(core_compat, "has_agent_routes", lambda: True)
    monkeypatch.setattr(prompt, "_brief_cache", None)
    old = prompt.brief_text() + "\n\n---\n\n[crew turn] nudge"
    monkeypatch.setattr(core_compat, "has_agent_routes", lambda: False)
    monkeypatch.setattr(prompt, "_brief_cache", None)
    current = prompt.brief_text() + "\n\n---\n\n[crew turn] nudge"
    lost = Slot([_brief_row(OLD), _notice(MID)])
    held = Slot([{"role": "user", "content": current, "ts": NEW}])
    assert prompt.loop_message_stale(lost, old)
    assert not prompt.loop_message_stale(lost, current)
    assert prompt.loop_message_stale(held, old)
    assert not prompt.carries_current_brief(old) and prompt.carries_current_brief(current)

"""The core_compat helpers do the real work on both supported cores.

Upstream main has ``revoke_slot_trust`` and the crew no-permit notice; stock
v0.12.0 (``CORE``) has neither. Each test forces one side so both paths run on
whichever core the suite runs against.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from kiro_crew.dashboard import chat_utils_slots, gateway_notice
from kirocrew_ee.issue_radar.backend import core_compat


class _Sessions:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[str, str]] = []
        self.fail = fail

    def set_approval_policy(self, key: str, policy: str) -> None:
        if self.fail:
            raise RuntimeError("store down")
        self.calls.append((key, policy))


def _slot(key: str, linked: str = "") -> SimpleNamespace:
    return SimpleNamespace(key=key, linked_session_key=linked, _trust=True)


def _state(*slots: SimpleNamespace, sessions: _Sessions) -> SimpleNamespace:
    return SimpleNamespace(_slots={s.key: s for s in slots}, sessions=sessions)


@pytest.fixture
def no_core_revoke(monkeypatch):
    monkeypatch.delattr(chat_utils_slots, "revoke_slot_trust", raising=False)


def test_without_the_core_helper_the_fallback_clears_flag_siblings_and_policy(no_core_revoke):
    crew = _slot("crew-c_1")
    sibling = _slot("other", linked=chat_utils_slots.effective_session_key(crew))
    stranger = _slot("unrelated")
    sessions = _Sessions()
    state = _state(crew, sibling, stranger, sessions=sessions)

    core_compat.revoke_slot_trust(state, crew)

    assert crew._trust is False
    assert sibling._trust is False, "a slot on the same session would write 'auto' back"
    assert stranger._trust is True
    assert sessions.calls == [(chat_utils_slots.effective_session_key(crew), "")]


def test_a_failed_policy_clear_still_drops_the_flag_and_logs_an_error(no_core_revoke, caplog):
    crew = _slot("crew-c_1")
    state = _state(crew, sessions=_Sessions(fail=True))

    with caplog.at_level(logging.ERROR, logger=core_compat.logger.name):
        core_compat.revoke_slot_trust(state, crew)

    assert crew._trust is False
    assert any("may still auto-approve" in r.getMessage() for r in caplog.records)


def test_the_core_helper_is_used_when_the_core_has_it(monkeypatch):
    seen = []
    monkeypatch.setattr(
        chat_utils_slots,
        "revoke_slot_trust",
        lambda state, slot: seen.append((state, slot)),
        raising=False,
    )
    crew = _slot("crew-c_1")
    state = _state(crew, sessions=_Sessions())

    core_compat.revoke_slot_trust(state, crew)

    assert seen == [(state, crew)]


def test_no_permit_meta_is_none_on_a_core_without_the_notice(monkeypatch):
    monkeypatch.delattr(gateway_notice, "GATEWAY_NOTICE_CREW_TURN_NO_PERMIT", raising=False)
    assert core_compat.crew_turn_no_permit_meta() is None


def test_no_permit_meta_names_the_notice_when_the_core_has_it(monkeypatch):
    monkeypatch.setattr(
        gateway_notice, "GATEWAY_NOTICE_CREW_TURN_NO_PERMIT", "crew_turn_no_permit", raising=False
    )
    meta = core_compat.crew_turn_no_permit_meta()
    assert meta == {gateway_notice.GATEWAY_NOTICE_META_KEY: "crew_turn_no_permit"}

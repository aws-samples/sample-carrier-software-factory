"""EE (#536): a crew created with the editor's Works switch off is paused from its first
moment, and no turn of it starts; one created with it on (the default) works."""

from __future__ import annotations

from kirocrew_ee.issue_radar.backend import crew_store
from kirocrew_ee.issue_radar.backend.crew_runtime_session import is_live


def test_a_crew_created_with_works_off_is_paused_and_never_live(tmp_path):
    off = crew_store.create_crew("o", "r", {"name": "Andromeda", "enabled": False}, tmp_path)
    stored = crew_store.read_crew("o", "r", off["id"], tmp_path)
    assert stored["enabled"] is False and stored["paused_reason"] == ""
    assert not is_live(stored)  # the runtime starts no session and arms no nudge for it
    on = crew_store.create_crew("o", "r", {"name": "Bellatrix", "enabled": True}, tmp_path)
    assert is_live(crew_store.read_crew("o", "r", on["id"], tmp_path))
    plain = crew_store.create_crew("o", "r", {"name": "Cassiopeia"}, tmp_path)
    assert is_live(crew_store.read_crew("o", "r", plain["id"], tmp_path))

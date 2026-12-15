"""#314: the strict reader of a crew's open work items, which `install.sh factory state pack`
uses. A crew log that cannot be folded reads as the empty record for every other reader; for
the pack it must raise, or the crew's unpushed work would be left behind without a word."""

from __future__ import annotations

import pytest

from kirocrew_ee.issue_radar.backend import crew_store, crew_store_ledger


def test_a_fold_that_fails_raises_for_the_pack_and_reads_empty_elsewhere(monkeypatch):
    monkeypatch.setattr(crew_store_ledger, "crew_log_units", lambda *a, **k: ("u1",))

    def broken(*_a, **_k):
        raise ValueError("an entry type this build cannot read")

    monkeypatch.setattr(crew_store_ledger, "_fold_checkpoint", broken)
    assert crew_store.list_work_items("ee-probe", "calc", "c_1a2b3c4d", open_only=True) == []
    with pytest.raises(ValueError):
        crew_store.list_work_items_strict("ee-probe", "calc", "c_1a2b3c4d", open_only=True)


def test_a_listing_that_fails_raises_for_the_pack(monkeypatch):
    seen = {}

    def units(*_a, strict=False, **_k):
        seen["strict"] = strict
        raise OSError("the crew log folder cannot be read")

    monkeypatch.setattr(crew_store_ledger, "crew_log_units", units)
    with pytest.raises(OSError):
        crew_store.list_work_items_strict("ee-probe", "calc", "c_1a2b3c4d")
    assert seen == {"strict": True}


def test_the_strict_reader_answers_what_the_reader_answers(monkeypatch):
    items = [{"number": 15, "phase": "implementing"}, {"number": 7, "phase": "resolved"}]
    monkeypatch.setattr(crew_store_ledger, "crew_log_units", lambda *a, **k: ())
    monkeypatch.setattr(crew_store_ledger, "_fold_checkpoint", lambda *a, **k: object())
    monkeypatch.setattr(crew_store_ledger, "_legacy_preview", lambda *a, **k: {"items": items})
    monkeypatch.setattr(crew_store_ledger, "_closed_on_the_forge", lambda o, r, c, root, v: v)
    assert crew_store.list_work_items_strict("ee-probe", "calc", "c_1a2b3c4d") == items
    assert crew_store.list_work_items_strict("ee-probe", "calc", "c_1a2b3c4d", open_only=True) == items[:1]


def test_the_pack_calls_the_radar_and_core_with_shapes_they_take():
    """Review of !375: install.sh's pack runs inside the home's core and calls these; a
    renamed function or parameter must fail here, not on a person's move."""
    import inspect
    from pathlib import Path

    from kiro_crew.secrets.vault import SecretVault

    from kirocrew_ee.issue_radar.backend import ee_creds

    from kirocrew_ee.issue_radar.backend import store

    inspect.signature(crew_store.list_work_items_strict).bind("o", "r", "c_1a2b3c4d", Path("/r"), open_only=True)
    inspect.signature(store.provider_root).bind(root=None, provider="gitlab", host="gitlab.example.test")
    inspect.signature(ee_creds.home_for).bind(Path("/x/apps/issue-radar-ee/data"))
    inspect.signature(SecretVault).bind("/x")
    assert callable(SecretVault.list_names)

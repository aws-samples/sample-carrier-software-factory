"""EE (#455, D2): the watcher wakes a crew on new work by default.

Upstream ships `crew_wake_on_new_work` off. EE's crews take few idle turns, so off
a new issue in scope would wait up to a day for the next idle tick.
"""

from __future__ import annotations

from kirocrew_ee.issue_radar.backend import crew_store


def test_an_empty_store_reads_the_wake_on_new_work_switch_as_on(tmp_path):
    assert crew_store.read_settings("o", "r", tmp_path)["crew_wake_on_new_work"] is True


def test_a_saved_off_stays_off(tmp_path):
    crew_store.write_settings("o", "r", {"crew_wake_on_new_work": False}, tmp_path)
    assert crew_store.read_settings("o", "r", tmp_path)["crew_wake_on_new_work"] is False

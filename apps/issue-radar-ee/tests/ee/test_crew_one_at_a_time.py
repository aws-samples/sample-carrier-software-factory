"""#629: a new crew works one issue at a time by default.

`max_open` defaults to 1 in the store (`crew_store_records._DEFAULT_CREW`). A crew record
without the key reads as 1; a crew stored with a value keeps it, so an upgrade changes no
existing crew. Every open item counts toward the cap, also one that waits for CI, an
approval or a reply, so a crew with one such item is not woken for a free issue.
"""

from __future__ import annotations

import pytest
from test.eefork.ee_issue_radar_crew_store_helpers import (  # noqa: F401 -- the autouse fixture registers by import
    OWNER,
    REPO,
    _crew,
    _isolated_crew_log,
)

from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_store as cs
from kirocrew_ee.issue_radar.backend import crew_store_records as records


def test_a_new_crew_holds_one_issue(tmp_path):
    assert _crew(tmp_path)["max_open"] == 1


def test_a_record_without_the_key_reads_1_and_a_stored_3_stays_3(tmp_path):
    crew = _crew(tmp_path)
    old = {k: v for k, v in crew.items() if k != "max_open"}
    assert records._coerce_crew(old)["max_open"] == 1
    kept = cs.update_crew(OWNER, REPO, crew["id"], {"max_open": 3}, tmp_path)
    assert kept["max_open"] == 3
    assert records._coerce_crew(dict(kept))["max_open"] == 3  # read again, as after an upgrade


@pytest.mark.parametrize("phase", ["awaiting-ci", "awaiting-merge", "awaiting-reply"])
def test_a_crew_with_one_waiting_issue_is_not_woken_for_a_free_one(tmp_path, phase):
    crew = _crew(tmp_path)
    assert cr._can_take(object(), crew, []) is True
    assert cr._can_take(object(), crew, [{"number": 7, "phase": phase}]) is False
    roomy = {**crew, "max_open": 3}  # a crew stored with 3 takes a second issue as before
    assert cr._can_take(object(), roomy, [{"number": 7, "phase": phase}]) is True

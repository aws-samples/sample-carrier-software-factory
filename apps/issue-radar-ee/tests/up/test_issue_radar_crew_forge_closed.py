"""An open work item whose issue was closed on the code host reads as resolved and frees
its slot after one list reconcile, even when its crew has stopped (#137). A merged merge
request alone closes nothing, and a reopened issue goes back to its crew only while the
crew is working and has a free slot (#649)."""
from __future__ import annotations

import pytest
from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _app_is_on,
    _crew,
    _isolated_crew_log,
    _item,
    _private_sel_root_per_test,
)

from kirocrew_ee.issue_radar.backend import crew_forge_closed, ee_reconcile, provider
from kirocrew_ee.issue_radar.backend import crew_store as cs
from kirocrew_ee.issue_radar.backend import store as store_mod

KEY = provider.key_from_parts(OWNER, REPO, "gitlab", "gitlab.example")


class _Forge:
    """Open issues 7 and 10, open merge requests 70 and 90. Issue 8 closed; issue 9
    closed though its MR 90 is open; issue 10 open but its MR 100 merged."""

    def __init__(self):
        self.open_issues = [7, 10]
        self.read: list[str] = []

    def list_open_issues(self, owner, repo, **_):
        return [{"number": n} for n in self.open_issues]

    def list_open_pulls(self, owner, repo, **_):
        return [{"number": 70}, {"number": 90}]

    def enrich_pulls(self, owner, repo, pulls, state, **_):
        return pulls

    def enrichment_complete(self, pulls):
        return True

    def get_issue_detail(self, owner, repo, number, **_):
        self.read.append(f"#{number}")
        return {"number": number, "state": "open" if number in self.open_issues else "closed"}

    def get_pr_detail(self, owner, repo, number, **_):
        self.read.append(f"!{number}")
        return {"number": number, "state": "merged"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    scope = store_mod.provider_root(root=tmp_path, provider=KEY.provider, host=KEY.host)
    monkeypatch.setattr(store_mod, "provider_root", lambda root=None, provider=None, host=None: scope)
    monkeypatch.setattr(ee_reconcile, "_STATE", {})
    monkeypatch.setattr(provider, "call_kwargs", lambda key: {})
    return scope


def test_a_closed_issue_frees_its_slot_and_a_merged_merge_request_alone_does_not(root, monkeypatch):
    crew = _crew(root, max_open=4)
    cid = crew["id"]
    # One editing phase per crew: the others wait.
    _item(root, cid, 7, phase="awaiting-ci", pr_number=70)
    _item(root, cid, 8, phase="awaiting-reply")
    _item(root, cid, 9, phase="awaiting-ci", pr_number=90)
    _item(root, cid, 10, phase="awaiting-merge", pr_number=100)
    assert cs.open_slot_count(OWNER, REPO, cid, root) == 4
    forge = _Forge()
    monkeypatch.setattr(provider, "client_for", lambda key: forge)

    out = ee_reconcile.reconcile(KEY, root)

    assert out["error"] == "" and sorted(n for _, n in out["closed_items"]) == [8, 9]
    assert sorted(forge.read) == ["#8", "#9"]   # only candidates are read on their own
    assert cs.open_slot_count(OWNER, REPO, cid, root) == 2
    assert cs.read_work_item(OWNER, REPO, cid, 8, root)["why"] == crew_forge_closed.WHY
    # #649: issue 10 is open, so its merged merge request does not make it done.
    assert cs.read_work_item(OWNER, REPO, cid, 10, root)["phase"] == "awaiting-merge"
    assert cs.read_work_item(OWNER, REPO, cid, 7, root)["phase"] == "awaiting-ci"

    # Issue 8 reopened, its crew working with a free slot: the item comes back, one wake.
    forge.open_issues.append(8)
    ee_reconcile.reconcile(KEY, root)
    assert cs.read_work_item(OWNER, REPO, cid, 8, root)["phase"] == "awaiting-reply"
    assert crew_forge_closed.reopened(OWNER, REPO, cid, root) == [8]
    ee_reconcile.reconcile(KEY, root)
    assert crew_forge_closed.reopened(OWNER, REPO, cid, root) == [8]   # once: woken by the sweep


def _closed_then_reopened(root, monkeypatch, cid, number=8):
    forge = _Forge()
    monkeypatch.setattr(provider, "client_for", lambda key: forge)
    ee_reconcile.reconcile(KEY, root)
    assert cs.read_work_item(OWNER, REPO, cid, number, root)["phase"] == "resolved"
    forge.open_issues.append(number)
    return forge


@pytest.mark.parametrize("how", ["paused", "retired"])
def test_a_reopened_issue_stays_closed_for_a_crew_that_is_not_working(root, monkeypatch, how):
    """#649: the old item stays resolved and holds no slot, also once the crew works again:
    the issue is new work, and another crew may hold it by then."""
    cid = _crew(root)["id"]
    _item(root, cid, 8, phase="awaiting-reply")
    _closed_then_reopened(root, monkeypatch, cid)
    if how == "paused":
        cs.set_crew_paused(OWNER, REPO, cid, True, "operator paused", root)
    else:
        cs.retire_crew(OWNER, REPO, cid, root)
    ee_reconcile.reconcile(KEY, root)
    assert cs.read_work_item(OWNER, REPO, cid, 8, root)["phase"] == "resolved"
    assert cs.open_slot_count(OWNER, REPO, cid, root) == 0
    assert crew_forge_closed.reopened(OWNER, REPO, cid, root) == []
    if how == "paused":
        cs.set_crew_paused(OWNER, REPO, cid, False, "", root)
        ee_reconcile.reconcile(KEY, root)
        assert cs.read_work_item(OWNER, REPO, cid, 8, root)["phase"] == "resolved"
        assert crew_forge_closed.reopened(OWNER, REPO, cid, root) == []


def test_a_reopened_issue_stays_closed_for_a_crew_with_no_free_slot(root, monkeypatch):
    cid = _crew(root, max_open=1)["id"]
    _item(root, cid, 8, phase="awaiting-reply")
    _closed_then_reopened(root, monkeypatch, cid)
    _item(root, cid, 7, phase="awaiting-ci", pr_number=70)   # the crew took other work meanwhile
    ee_reconcile.reconcile(KEY, root)
    assert cs.read_work_item(OWNER, REPO, cid, 8, root)["phase"] == "resolved"
    assert crew_forge_closed.reopened(OWNER, REPO, cid, root) == []


def test_a_merge_request_mark_from_before_649_on_an_open_issue_is_dropped(root, monkeypatch):
    """The mark that held #22 for good: made for a merged merge request while the issue was open."""
    cid = _crew(root)["id"]
    _item(root, cid, 10, phase="awaiting-reply", pr_number=100)
    crew_forge_closed.mark(OWNER, REPO, cid, 10, root, pr=100, why="merge request !100 merged on the forge")
    assert cs.read_work_item(OWNER, REPO, cid, 10, root)["phase"] == "resolved"
    monkeypatch.setattr(provider, "client_for", lambda key: _Forge())
    ee_reconcile.reconcile(KEY, root)
    assert cs.read_work_item(OWNER, REPO, cid, 10, root)["phase"] == "awaiting-reply"
    assert crew_forge_closed.reopened(OWNER, REPO, cid, root) == [10]


def test_one_failed_read_skips_only_that_item(root, monkeypatch):
    crew = _crew(root)
    cid = crew["id"]
    _item(root, cid, 8, phase="awaiting-reply")
    _item(root, cid, 11, phase="awaiting-reply")
    forge = _Forge()

    def detail(owner, repo, number, **_):
        if number == 8:
            raise OSError("gone")
        return {"state": "closed"}

    forge.get_issue_detail = detail
    monkeypatch.setattr(provider, "client_for", lambda key: forge)
    assert ee_reconcile.reconcile(KEY, root)["closed_items"] == [(cid, 11)]


def test_a_crew_writing_after_the_mark_is_read_as_it_wrote(root):
    crew = _crew(root)
    cid = crew["id"]
    _item(root, cid, 8, phase="implementing")
    crew_forge_closed.mark(OWNER, REPO, cid, 8, root)
    assert cs.read_work_item(OWNER, REPO, cid, 8, root)["phase"] == "resolved"
    _item(root, cid, 8, phase="investigating")    # the issue was reopened and the crew is back on it
    assert cs.read_work_item(OWNER, REPO, cid, 8, root)["phase"] == "investigating"

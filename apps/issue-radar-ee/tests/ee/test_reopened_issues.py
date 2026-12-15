"""#649: a reopened issue goes back to the crew that had it, or is new work for any crew.

The list reconcile (``ee_reconcile``) marks a work item done when its issue is closed, and
looks at the issue again on every pass. These tests run that reconcile and the crew sweep
together, as the watcher does.
"""

from __future__ import annotations

from unittest import mock

import pytest
from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _app,
    _crew,
    _FakeState,
    _item,
    _isolated_crew_log,
    _private_sel_root_per_test,
)
from test.eefork.test_issue_radar_crew_runtime_wake import _KEY, _WakeClient

from kirocrew_ee.issue_radar.backend import crew_forge_closed, ee_reconcile, provider
from kirocrew_ee.issue_radar.backend import crew_runtime as cr
from kirocrew_ee.issue_radar.backend import crew_store as cs

LABELS = ["factory"]


class _Forge(_WakeClient):
    """The code host as both the reconcile and the sweep read it. ``closed`` issues are
    not in the open list; merge request 26 is merged."""

    def __init__(self):
        super().__init__()
        self.closed: dict[int, list[str]] = {}

    def close(self, number):
        self.closed[number] = next((i["labels"] for i in self.open if i["number"] == number), LABELS)
        self.open = [i for i in self.open if i["number"] != number]

    def reopen(self, number, labels=None):
        self.add_issue(number, labels if labels is not None else self.closed.pop(number, LABELS))
        self.closed.pop(number, None)

    def list_open_issues(self, owner, repo, **_):
        return [dict(i) for i in self.open]

    def list_open_pulls(self, owner, repo, **_):
        return []

    def enrich_pulls(self, owner, repo, pulls, state, **_):
        return pulls

    def enrichment_complete(self, pulls):
        return True

    def get_issue_detail(self, owner, repo, number, **_):
        return {"number": number, "state": "closed" if number in self.closed else "open", "comments": 0}

    def get_pr_detail(self, owner, repo, number, **_):
        return {"number": number, "state": "merged"}

    def add_issue_labels(self, *a, **_):   # the needs-human label of an awaiting-reply item
        return None

    def remove_issue_label(self, *a, **_):
        return None


@pytest.fixture
def forge(monkeypatch):
    f = _Forge()
    monkeypatch.setattr(provider, "client_for", lambda key: f)
    monkeypatch.setattr(cr.provider, "client_for", lambda key: f)
    monkeypatch.setattr(provider, "call_kwargs", lambda key: {})
    monkeypatch.setattr(ee_reconcile, "_STATE", {})
    monkeypatch.setattr(cr, "_read_or_refresh_deps", lambda key, scope: None)   # no dependency graph
    return f


def _reconcile(root):
    assert ee_reconcile.reconcile(_KEY, root)["error"] == ""


async def _sweep(root) -> dict[str, str]:
    """One crew sweep: ``{crew id: the wake's reasons}`` for each crew it woke."""
    wake = mock.AsyncMock(return_value=True)
    with mock.patch.object(cr, "wake_crew", new=wake):
        await cr.sweep_repo(_app(_FakeState()), _KEY, root)
    return {str(c.args[3]["id"]): c.args[4] for c in wake.await_args_list}


def _closed_by_the_merger(root, forge, cid, number=22):
    """The merger merged the step's merge request and closed the issue; then the crew asked
    its question there (``awaiting-reply``) and the reconcile marked the item done."""
    forge.add_issue(number, LABELS)
    forge.close(number)
    _item(root, cid, number, phase="awaiting-reply", pr_number=26)
    _reconcile(root)
    assert cs.read_work_item(OWNER, REPO, cid, number, root)["phase"] == "resolved"


@pytest.mark.asyncio
async def test_a_reopened_and_answered_issue_wakes_the_crew_that_asked(tmp_path, forge):
    cid = _crew(tmp_path, labels=LABELS)["id"]
    await _sweep(tmp_path)   # first look: seeds
    _closed_by_the_merger(tmp_path, forge, cid)
    forge.reopen(22)
    forge.note(22, 1, "alice", "Yes, the default branch.")
    _reconcile(tmp_path)
    assert cs.read_work_item(OWNER, REPO, cid, 22, tmp_path)["phase"] == "awaiting-reply"
    woken = await _sweep(tmp_path)
    assert "#22 reopened" in woken.get(cid, ""), woken
    # Once: the merged merge request does not take the item away again.
    _reconcile(tmp_path)
    assert cs.read_work_item(OWNER, REPO, cid, 22, tmp_path)["phase"] == "awaiting-reply"
    assert "#22 reopened" not in (await _sweep(tmp_path)).get(cid, "")


@pytest.mark.asyncio
async def test_a_reopened_issue_waits_for_a_crew_that_is_mid_turn(tmp_path, forge):
    cid = _crew(tmp_path, labels=LABELS)["id"]
    await _sweep(tmp_path)
    _closed_by_the_merger(tmp_path, forge, cid)
    forge.reopen(22)
    _reconcile(tmp_path)
    wake = mock.AsyncMock(return_value=False)   # the crew's turn is still running
    with mock.patch.object(cr, "wake_crew", new=wake):
        await cr.sweep_repo(_app(_FakeState()), _KEY, tmp_path)
    assert crew_forge_closed.reopened(OWNER, REPO, cid, tmp_path) == [22]
    assert "#22 reopened" in (await _sweep(tmp_path)).get(cid, "")
    assert crew_forge_closed.reopened(OWNER, REPO, cid, tmp_path) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["retired", "paused"])
async def test_a_reopened_issue_of_a_crew_that_is_gone_is_new_work_for_another(tmp_path, forge, how):
    gone = _crew(tmp_path, name="Beowolf", labels=LABELS)["id"]
    other = _crew(tmp_path, name="Cigar", labels=LABELS)["id"]
    await _sweep(tmp_path)
    _closed_by_the_merger(tmp_path, forge, gone)
    if how == "retired":
        cs.retire_crew(OWNER, REPO, gone, tmp_path)
    else:
        cs.set_crew_paused(OWNER, REPO, gone, True, "operator paused", tmp_path)
    forge.reopen(22)
    _reconcile(tmp_path)
    woken = await _sweep(tmp_path)
    assert "#22 scope-label" in woken.get(other, ""), woken
    assert gone not in woken
    assert cs.read_work_item(OWNER, REPO, gone, 22, tmp_path)["phase"] == "resolved"


@pytest.mark.asyncio
async def test_a_finished_issue_reopened_is_offered_to_the_only_crew_in_scope(tmp_path, forge):
    """The crew recorded its own work done; reopened with the scope labels, the issue is new
    work, and that crew is the only one that can take it."""
    cid = _crew(tmp_path, labels=LABELS)["id"]
    await _sweep(tmp_path)
    _item(tmp_path, cid, 22, phase="resolved", outcome="merged", pr_number=26)
    forge.reopen(22, LABELS)
    _reconcile(tmp_path)
    woken = await _sweep(tmp_path)
    assert "#22 scope-label" in woken.get(cid, ""), woken
    assert "#22 reopened" not in woken.get(cid, "")


# ------------------------------------------------------------------ #772: a locked crew log


import contextlib  # noqa: E402
import time  # noqa: E402


def _refusal() -> OSError:
    """The core's own refusal of a file lock taken on the event-loop thread
    (``platform_lock_compat``), as the failed job of #772 logged it."""
    try:
        from kiro_crew.platform_lock_compat import _lock_timeout_message

        text = _lock_timeout_message(0.0, on_loop=True)
    except Exception:  # noqa: BLE001 - a core without the helper: the words it logged
        text = ("could not acquire exclusive file lock: still held after waiting 0.00s (one attempt: an acquire "
                "on the event-loop thread never waits; take it from a worker thread to wait); refusing to "
                "proceed unserialized")
    return OSError(text)


@contextlib.contextmanager
def _held(cid, monkeypatch, release_after=None):
    """The crew log of *cid* locked by another holder: every fold of it the core is asked for
    meets the core's refusal (one attempt, as on the event-loop thread), until *release_after*
    seconds have passed, or for good. Done at the fold, not with a real lock file, so it does
    not depend on which file a given core's read locks (the job ee-backend-core runs another
    core than ee-backend)."""
    from kirocrew_ee.issue_radar.backend import crew_store_ledger

    real = crew_store_ledger._fold_checkpoint
    until = time.monotonic() + release_after if release_after is not None else float("inf")
    seen: list[int] = []

    def fold(crew_id, units):
        if crew_id == cid and time.monotonic() < until:
            seen.append(1)
            raise _refusal()
        return real(crew_id, units)

    monkeypatch.setattr(crew_store_ledger, "_fold_checkpoint", fold)
    try:
        yield seen
    finally:
        monkeypatch.setattr(crew_store_ledger, "_fold_checkpoint", real)


def _closed_item(root, forge, cid, number=22):
    forge.add_issue(number, LABELS)
    forge.close(number)
    _item(root, cid, number, phase="awaiting-reply", pr_number=26)
    # Read once, so the append has landed in the log before the lock is held.
    assert cs.read_work_item(OWNER, REPO, cid, number, root)["phase"] == "awaiting-reply"


@pytest.mark.asyncio
async def test_772_a_crew_log_locked_for_a_moment_is_waited_for_on_the_event_loop(tmp_path, forge, monkeypatch):
    """The flake of #772: the reconcile on the event-loop thread met the crew log's lock held and
    read the log as empty. Now it waits for the lock from a worker thread and reads the real log."""
    cid = _crew(tmp_path, labels=LABELS)["id"]
    await _sweep(tmp_path)
    _closed_item(tmp_path, forge, cid)
    with _held(cid, monkeypatch, release_after=0.3) as seen:
        out = ee_reconcile.reconcile(_KEY, tmp_path)
    assert len(seen) > 1, seen   # refused first, then waited for
    assert out["error"] == "" and out.get("closed_items") == [(cid, 22)], out
    assert cs.read_work_item(OWNER, REPO, cid, 22, tmp_path)["phase"] == "resolved"


@pytest.mark.asyncio
async def test_772_a_crew_log_that_stays_locked_is_never_read_as_empty(tmp_path, forge, monkeypatch):
    """Never released: the crew is not read in this pass, its item keeps its phase, and the
    pass names the crew. The read itself raises CrewLogLocked, never the empty record."""
    from kirocrew_ee.issue_radar.backend import crew_store_ledger

    monkeypatch.setattr(crew_store_ledger, "LOOP_LOCK_WAIT_SECS", 0.5)
    cid = _crew(tmp_path, labels=LABELS)["id"]
    await _sweep(tmp_path)
    _closed_item(tmp_path, forge, cid)
    with _held(cid, monkeypatch):
        out = ee_reconcile.reconcile(_KEY, tmp_path)
        assert out.get("locked_crews") == [cid], out
        assert "locked crew logs: " + cid in out["error"] and not out.get("closed_items"), out
        with pytest.raises(cs.CrewLogLocked):   # never the empty record
            cs.read_ledger(OWNER, REPO, cid, tmp_path)
    assert cs.read_work_item(OWNER, REPO, cid, 22, tmp_path)["phase"] == "awaiting-reply"

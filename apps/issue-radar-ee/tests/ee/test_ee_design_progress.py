"""Issues plan H2: the state of a handed-over design's parts, and its rows in the
needs-you list (mockup views 9 and 10). Everything is read from local files:
the design record, the two list caches, the crews' work items and the merger's
run log. Fixtures only."""

from __future__ import annotations

import pytest

from kirocrew_ee.issue_radar.backend import ee_design, ee_design_progress

from .test_ee_needs_you import ALPHA, BETA, HOST, NEEDS, _issue, _pull, repo  # noqa: F401 - repo is a fixture
from .test_ee_repo_state import app_data  # noqa: F401
from .test_ee_setup_routes import gw  # noqa: F401

from kirocrew_ee.issue_radar.backend import ee_needs_you as _ny  # noqa: E402

_REAL_READ_CLOSED_AGAIN = _ny._read_closed_again


@pytest.fixture(autouse=True)
def closed_reads(monkeypatch):
    """The background read of the closed list (#124), recorded instead of run."""
    from kirocrew_ee.issue_radar.backend import ee_needs_you

    calls: list[str] = []
    monkeypatch.setattr(ee_needs_you, "_read_closed_again", lambda key, root, snap: calls.append(key.slug) or True)
    return calls


BRANCH = "feature/offline-cart"
TITLES = ["Keep the cart in local storage", "Sync when the network returns", "Show the offline state", "Tests for the sync"]


def _design(state="handed_over", issues=(143, 144, 145, 146), **over):
    parts = [{"n": n, "title": t, "summary": "s", **({"issue": issues[n - 1], "tier": "tier::2"} if issues else {})}
             for n, t in enumerate(TITLES, 1)]
    from kirocrew_ee.issue_radar.backend import ee_needs_you

    ee_needs_you.remember_default_branch("storefront", "main")  # as a merger run records it
    rec = {"version": 1, "binding": "storefront", "number": 142, "id": "a" * 32, "state": state, "branch": BRANCH,
           "session": "s1", "by": "ee-operator", "pushed_head": "c" * 40, "title": "Offline mode for the cart",
           "handed_over_at": "2026-01-01T00:00:00Z",
           "proposal": {"head": "c" * 40, "design_path": "docs/designs/offline-cart.md", "parts": parts}, **over}
    ee_design._write_record(rec)
    return rec


def _merged(repo, pull, *parts):  # noqa: F811
    """As the merger does after it merged a part into the design's branch."""
    ee_design.note_merged("storefront", 142, pull, list(parts))


def _view_9(repo):  # noqa: F811
    """One of four merged; a merge request open for the second; the third being built; the fourth waits."""
    _design()
    repo.cache(
        [_issue(142, "Offline mode for the cart", "tier::3"), _issue(144, TITLES[1], "tier::2"),
         _issue(145, TITLES[2], "tier::2"), _issue(146, TITLES[3], "tier::2")],
        [_pull(71, TITLES[1], "d" * 40, base=BRANCH, body="Fixes #144")])
    _merged(repo, 70, 143)
    repo.item(ALPHA, 144, "awaiting-ci", pr_number=71)
    repo.item(BETA, 145, "implementing")


def _get(repo):  # noqa: F811
    from .test_ee_needs_you import KEY

    return ee_design_progress.of(KEY, ee_design.read_record("storefront", 142))


def test_view_9_one_of_four_with_the_four_states(repo):  # noqa: F811
    _view_9(repo)
    design = _get(repo)
    assert (design["state"], design["merged"], design["total"]) == ("handed_over", 1, 4)
    assert [(p["n"], p["issue"], p["state"], p.get("pull"), (p.get("crew") or {}).get("name")) for p in design["parts"]] == [
        (1, 143, "merged", 70, None), (2, 144, "pull_open", 71, "Alpha"), (3, 145, "building", None, "Beta"),
        (4, 146, "waiting", None, None)]
    assert design["final"]["new_url"] == (
        f"https://{HOST}/northwind/storefront/-/merge_requests/new?merge_request%5Bsource_branch%5D=feature%2Foffline-cart"
        "&merge_request%5Btarget_branch%5D=main")
    out, groups = repo.get()
    # the designed issue is with the crews: no Design row, nothing to do for the person
    assert "design" not in groups and out["counts"]["issues"] == 0
    assert out["designs"] == {"142": {"state": "handed_over", "merged": 1, "total": 4}}
    assert out["parts"] == {"143": 142, "144": 142, "145": 142, "146": 142}


def test_view_10_four_of_four_and_the_row_to_open_the_last_merge_request(repo):  # noqa: F811
    _design()
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    for pull, part in ((70, 143), (71, 144), (72, 145), (73, 146)):
        _merged(repo, pull, part)
    design = _get(repo)
    assert (design["state"], design["merged"], design["total"]) == ("built", 4, 4)
    assert all(p["state"] == "merged" for p in design["parts"]) and "pull" not in design["final"]
    out, groups = repo.get()
    assert [(r["kind"], r["ref"], r["reason"], r["action"]["type"]) for r in groups["approve"]] == [
        ("final_merge", {"type": "issue", "number": 142}, "All 4 steps are built", "open_final")]
    assert out["counts"] == {"total": 1, "issues": 1, "pulls": 0, "stopped": 0, "fix": 0, "route": 0}
    assert out["designs"]["142"] == {"state": "built", "merged": 4, "total": 4}
    # the last merge request is open: nothing more to open; it is an ordinary merge request to approve
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")],
               [{**_pull(80, "Offline cart", "e" * 40), "head": BRANCH, "base": "main"}])
    design = _get(repo)
    assert design["state"] == "final_open" and design["final"]["pull"] == 80
    assert "final_merge" not in {r["kind"] for g in repo.get()[0]["groups"] for r in g["rows"]}


def test_a_part_closed_without_a_merge_is_closed_and_the_design_is_not_built(repo):  # noqa: F811
    _design()
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    for pull, part in ((70, 143), (71, 144), (72, 145)):
        _merged(repo, pull, part)
    design = _get(repo)  # #146 is not open any more and no merge names it
    assert [p["state"] for p in design["parts"]] == ["merged", "merged", "merged", "closed"]
    assert design["state"] == "handed_over" and design["merged"] == 3
    assert "approve" not in repo.get()[1]


def test_a_merged_part_the_merger_did_not_report_counts_from_the_closed_list(repo, closed_reads):  # noqa: F811
    # Seen on the stand (#124): an older merger read no `Closes #35. Step 1 ...` line, so its
    # report named no part; the design then said "0 of 2 merged" for two merged steps.
    from kirocrew_ee.issue_radar.backend import store

    from .test_ee_needs_you import _root

    _design()
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    _merged(repo, 70, 143)
    store.write_pulls_cache("northwind", "storefront", [
        _pull(71, TITLES[1], "d" * 40, base=BRANCH, state="closed", merged_at="2026-01-02T00:00:00Z",
              body="Closes #144. Step 2 of docs/designs/offline-cart.md"),
        _pull(72, TITLES[2], "e" * 40, base=BRANCH, state="closed", merged_at=None, body="Closes #145"),
        _pull(73, TITLES[3], "f" * 40, base="main", state="closed", merged_at="2026-01-02T00:00:00Z", body="Fixes #146"),
    ], root=_root(), state="closed")
    design = _get(repo)
    repo.get()
    assert closed_reads  # a step reads "closed": the closed list is read again, in the background
    assert [(p["state"], p.get("pull")) for p in design["parts"]] == [
        ("merged", 70), ("merged", 71), ("closed", None), ("closed", None)]  # closed unmerged; merged into main
    assert design["merged"] == 2 and design["state"] == "handed_over"
    store.write_pulls_cache("northwind", "storefront", [
        _pull(n, t, "d" * 40, base=BRANCH, state="closed", merged_at="2026-01-02T00:00:00Z", body=f"Closes #{i}")
        for n, t, i in ((71, TITLES[1], 144), (72, TITLES[2], 145), (74, TITLES[3], 146))], root=_root(), state="closed")
    assert _get(repo)["state"] == "built"
    closed_reads.clear()
    assert [r["kind"] for r in repo.get()[1]["approve"]] == ["final_merge"]  # and the person is asked again
    assert closed_reads == []  # every step is merged: nothing to read
    # A step whose issue an older merger left open waits, and still asks for the closed list.
    store.write_pulls_cache("northwind", "storefront", [], root=_root(), state="closed")
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3"), _issue(146, TITLES[3], "tier::2")], [])
    repo.get()
    assert closed_reads == ["northwind/storefront"]


def test_the_closed_list_is_read_again_at_most_every_15_minutes(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_needs_you

    from .test_ee_needs_you import KEY as key

    import time

    monkeypatch.setattr(ee_needs_you, "_read_closed_again", _REAL_READ_CLOSED_AGAIN)  # not the recorder
    started: list[str] = []
    monkeypatch.setattr(ee_needs_you, "_CLOSED_READS", {})
    monkeypatch.setattr(ee_needs_you, "_in_background", lambda fn, key, root: started.append(key.slug))
    assert ee_needs_you._read_closed_again(key, None, {"age_sec": 60}) is False  # the cache is fresh
    assert ee_needs_you._read_closed_again(key, None, None) is True
    assert ee_needs_you._read_closed_again(key, None, {"age_sec": 5000}) is False  # one was started just now
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + ee_needs_you.CLOSED_READ_SECS + 1)
    assert ee_needs_you._read_closed_again(key, None, None) is True
    assert started == ["northwind/storefront"] * 2


def test_one_merge_request_that_closes_two_parts_and_a_part_that_needed_a_person(repo):  # noqa: F811
    _design()
    repo.cache([_issue(142, "x", "tier::3"), _issue(145, TITLES[2], "tier::2"), _issue(146, TITLES[3], "tier::2")], [])
    _merged(repo, 70, 143, 144)
    design = _get(repo)
    assert [(p["state"], p.get("pull")) for p in design["parts"]][:2] == [("merged", 70), ("merged", 70)]
    # what the merger kept for another design counts for nothing here, and the run log is not read
    ee_design.note_merged("storefront", 9, 90, [145])
    repo.ran("", actions=["merged northwind/storefront!91 (into feature/offline-cart, a step of #142; green checks, "
                          "no approval; closes #146)"])
    assert _get(repo)["merged"] == 2


def test_a_part_that_waits_for_the_person_is_an_answer_row_of_its_design(repo):  # noqa: F811
    _view_9(repo)
    repo.cache(
        [_issue(142, "Offline mode for the cart", "tier::3"), _issue(144, TITLES[1], "tier::2"),
         _issue(145, TITLES[2], "tier::2", NEEDS), _issue(146, TITLES[3], "tier::2")], [])
    repo.work.clear()
    repo.item(BETA, 145, "awaiting-reply", why="Which banner text?")
    assert [p["state"] for p in _get(repo)["parts"]] == ["merged", "waiting", "needs_you", "waiting"]
    out, groups = repo.get()
    assert [(r["kind"], r["ref"], r["closes"], r["reason"]) for r in groups["answer"]] == [
        ("answer", {"type": "part", "number": 145}, 142, "Which banner text?")]
    assert out["counts"]["issues"] == 1


@pytest.mark.parametrize("state,issues,kind,reason,label", [
    ("proposed", (), "handover", "Design ready: 4 steps", "handover"),
    ("handing_over", (143, 144, None, None), "handover", "Hand-over not finished: 2 of 4 steps created", "continue"),
])
def test_a_proposed_design_is_a_row_with_the_hand_over_as_its_action(repo, state, issues, kind, reason, label):  # noqa: F811
    rec = _design(state=state, issues=())
    for part, issue in zip(rec["proposal"]["parts"], issues):
        if issue:
            part["issue"] = issue
    ee_design._write_record(rec)
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3", NEEDS)], [])
    out, groups = repo.get()
    assert [(r["kind"], r["reason"], r["action"]["type"], r["action"]["label_key"]) for r in groups["design"]] == [
        (kind, reason, "handover", label)]
    assert out["designs"]["142"]["state"] == state and out["counts"]["issues"] == 1


def test_a_design_that_is_only_started_stays_a_design_row(repo):  # noqa: F811
    _design(state="designing", issues=(), proposal=None)
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    out, groups = repo.get()
    assert [r["kind"] for r in groups["design"]] == ["design"] and out["designs"]["142"]["total"] == 0


def test_right_after_the_hand_over_the_parts_wait_they_are_not_closed(repo):  # noqa: F811
    """The issue cache was written before the part issues existed: "not in the open
    list" must not read as closed."""
    import time

    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 60))  # the hand-over is newer than the cache
    _design(handed_over_at=now)
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    design = _get(repo)
    assert [p["state"] for p in design["parts"]] == ["waiting"] * 4 and design["state"] == "handed_over"
    assert repo.get()[0]["designs"]["142"] == {"state": "handed_over", "merged": 0, "total": 4}


@pytest.mark.parametrize("labels", [("tier::2",), (), (NEEDS,), ("tier::2", NEEDS)])
def test_a_built_design_keeps_its_row_whatever_labels_the_issue_has_now(repo, labels):  # noqa: F811
    _design()
    repo.cache([_issue(142, "Offline mode for the cart", *labels)], [])
    for pull, part in ((70, 143), (71, 144), (72, 145), (73, 146)):
        _merged(repo, pull, part)
    _out, groups = repo.get()
    assert [r["kind"] for r in groups["approve"]] == ["final_merge"] and "answer" not in groups and "design" not in groups


@pytest.mark.parametrize("state", [None, "x", ["handed_over"], 5])
def test_an_odd_state_in_the_record_is_an_ordinary_design(repo, state):  # noqa: F811
    _design(state=state)
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    out, groups = repo.get()
    assert [r["kind"] for r in groups["design"]] == ["design"] and out["designs"]["142"]["state"] == "designing"


def test_text_a_crew_writes_into_a_merge_request_never_breaks_the_page(repo):  # noqa: F811
    """`Fixes #` and thousands of digits in a merge request into the design's branch."""
    _design()
    huge = "9" * 6000
    repo.cache([_issue(142, "x", "tier::3"), _issue(143, TITLES[0], "tier::2"), _issue(144, TITLES[1], "tier::2")],
               [_pull(71, "t", "d" * 40, base=BRANCH, body=f"Fixes #{huge}. Fixes #144")])
    design = _get(repo)
    assert [p["state"] for p in design["parts"]][:2] == ["waiting", "pull_open"]
    ee_design._merged_path("storefront", 142).write_text('{"parts": {"' + huge + '": 5, "143": 70}}')
    assert _get(repo)["merged"] == 1 and repo.get()[0]["designs"]["142"]["merged"] == 1


def test_a_default_branch_that_is_not_text_never_breaks_the_page(repo, monkeypatch):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_needs_you

    _design()
    repo.cache([_issue(142, "x", "tier::3")], [])
    monkeypatch.setattr(ee_needs_you, "_facts", lambda binding: {"default_branch": ["main"]})
    assert "new_url" not in _get(repo)["final"]


def test_caches_that_were_never_filled_say_waiting_not_closed(repo, monkeypatch):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import store

    _design()
    monkeypatch.setattr(store, "read_issues_snapshot", lambda *a, **kw: None)
    monkeypatch.setattr(store, "read_pulls_snapshot", lambda *a, **kw: None)
    design = _get(repo)
    assert [p["state"] for p in design["parts"]] == ["waiting"] * 4 and design["state"] == "handed_over"


def test_a_record_with_odd_fields_never_breaks_the_list(repo):  # noqa: F811
    rec = _design()
    rec["proposal"]["parts"] = [{"n": 1, "title": "t", "summary": "s", "issue": True}, "x", {"issue": 144}]
    ee_design._write_record(rec)
    repo.cache([_issue(142, "x", "tier::3")], [])
    design = _get(repo)
    assert [p["state"] for p in design["parts"]] == ["proposed", "closed"]
    out, _groups = repo.get()
    assert out["parts"] == {"144": 142}


def test_merged_parts_outlive_the_run_log(repo, tmp_path):  # noqa: F811
    """The merger keeps which steps it merged; the run log keeps only its last runs."""
    _design()
    repo.cache([_issue(142, "x", "tier::3")], [])
    for pull, part in ((70, 143), (71, 144), (72, 145), (73, 146)):
        ee_design.note_merged("storefront", 142, pull, [part])
    ee_design.note_merged("storefront", 142, 99, [143])  # named again later: the first merge stays
    ee_design.note_merged("storefront", 142, 98, [])
    repo.ran("")  # no run log line is needed: the merger's own file is the source
    assert ee_design.read_merged("storefront", 142) == {143: 70, 144: 71, 145: 72, 146: 73}
    assert _get(repo)["state"] == "built" and [p["pull"] for p in _get(repo)["parts"]] == [70, 71, 72, 73]
    assert repo.get()[0]["designs"]["142"] == {"state": "built", "merged": 4, "total": 4}
    # the file is not a design record, and odd contents are nothing
    assert ee_design.handed_over("storefront") == [(142, BRANCH)]
    ee_design._merged_path("storefront", 142).write_text('{"parts": {"x": 1, "143": true, "144": "7"}}')
    assert ee_design.read_merged("storefront", 142) == {}


def test_a_closed_list_without_its_checks_is_held_for_the_designs(repo, monkeypatch):  # noqa: F811
    # GitHub without the right to read checks: no list is complete, so none is written (as the list
    # route does); the designs still see its rows (#124).
    from kirocrew_ee.issue_radar.backend import ee_needs_you, provider

    from .test_ee_needs_you import KEY, _root

    class Client:
        list_closed_pulls = staticmethod(lambda owner, repo, **kw: [{"number": 71, "base": BRANCH, "merged_at": "x",
                                                                      "body": "Closes #144"}])
        enrich_pulls = staticmethod(lambda owner, repo, pulls, state, **kw: pulls)
        enrichment_complete = staticmethod(lambda pulls: False)

    monkeypatch.setattr(ee_needs_you, "_CLOSED_HELD", {})
    monkeypatch.setattr(provider, "client_for", lambda key: Client)
    monkeypatch.setattr(provider, "call_kwargs", lambda key: {})
    from kirocrew_ee.issue_radar.backend import store

    store.write_pulls_cache("northwind", "storefront", [], root=_root(), state="closed")  # an older complete list
    ee_needs_you._read_closed(KEY, _root())
    assert ee_needs_you.closed_snapshot(KEY, _root())["rows"][0]["number"] == 71  # the file was dropped
    monkeypatch.setattr(Client, "enrichment_complete", staticmethod(lambda pulls: True))
    ee_needs_you._read_closed(KEY, _root())
    assert [p["number"] for p in store.read_pulls_snapshot("northwind", "storefront", _root(), state="closed")["rows"]] == [71]
    _design()
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    assert [p["state"] for p in _get(repo)["parts"]][:2] == ["closed", "merged"]

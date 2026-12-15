"""The needs-you list (issues plan, task N1): ``GET /needs-you``.

The fixtures reproduce the approved mockup views 1 (six rows in three groups),
12 (nothing needs you) and 13 (something is wrong) of ``northwind/storefront``.
The forge is never called: one test fails if anything tries.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import time

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import (
    crew_runtime_supervision,
    crew_store,
    ee_creds,
    ee_gateway,
    ee_needs_you,
    ee_repo_state,
    ee_setup_routes,
    ee_steps,
    ee_triage,
    gitlab_client,
    provider,
    store,
)

from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_repo_state import FACTORY_STATE, Stand, _storefront, app_data, factory_read  # noqa: F401 - app_data is a fixture
from .test_ee_setup_routes import BASE, HOST, OWNER, SECRETS, _auth, gw  # noqa: F401 - gw is a fixture

KEY = provider.key_from_parts("northwind", "storefront", "gitlab", HOST)
#: The real reader of a merge request's diff counts; the ``repo`` fixture stands in for it.
READ_COUNTS = ee_needs_you._read_counts
READ_EVIDENCE = ee_needs_you._read_evidence
HEAD58, HEAD61 = "a" * 40, "b" * 40
NEEDS = "crew: needs human"
WAITS = "no human approval on the head commit"
ALPHA, BETA = {"id": "c_alpha", "name": "Alpha"}, {"id": "c_beta", "name": "Beta"}


def _root():
    return store.provider_root(root=None, provider=KEY.provider, host=KEY.host)


def _pull(number, title, head, *, checks="success", **more):
    counts = {"failure": 0, "running": 0, "success": 0, "other": 0, checks: 1}
    return {"number": number, "title": title, "url": f"https://{HOST}/northwind/storefront/-/merge_requests/{number}",
            "state": "open", "draft": False, "labels": [], "base": "main", "head": f"crew/{number}", "head_sha": head,
            "updated_at": "2026-11-07T23:40:00Z", "body": "", "additions": None, "deletions": None,
            "changed_files": None, "checks_state": checks, "checks_counts": counts, **more}


def _issue(number, title, *labels):
    return {"number": number, "title": title, "labels": list(labels), "state": "open",
            "updated_at": "2026-11-07T22:00:00Z", "body": ""}


class Repo:
    """northwind/storefront with its accounts, a built-in merger step, the two
    list caches and what the crews recorded."""

    def __init__(self, stand, monkeypatch, *, step="builtin"):
        self.stand, self.work, self.skips = stand, [], {}
        _storefront(stand)
        stand.crew("northwind/storefront", "c_beta", "Beta", "crew-beta")
        # #711: Beta is the repository's triage crew, so "Triages here" has a crew that triages.
        ee_triage.put("c_beta", "storefront", "factory/triage-prompt.md")
        stand.checked("storefront")
        if step:
            spec = {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"} if step == "builtin" else {
                "kind": "command", "run": ["factory-merger"]}
            ee_steps.put_step("storefront", "merger", spec)
            factory_read("storefront")  # the step runs here, and its run found the factory
        monkeypatch.setattr(ee_needs_you, "_crews", lambda *_a: stand.crews[("northwind", "storefront")])
        monkeypatch.setattr(ee_needs_you, "_work", lambda *_a: list(self.work))
        monkeypatch.setattr(ee_needs_you, "_skips", lambda *_a: dict(self.skips))
        # The one forge read (a merge request's diff counts): answered from self.diffs, else "the forge is down".
        self.diffs, self.diff_reads = {}, []
        monkeypatch.setattr(ee_needs_you, "_read_counts", self._diff)
        # ...and its review checks and screenshots: from self.evidence, else "none of either"
        self.evidence, self.evidence_reads = {}, []
        monkeypatch.setattr(ee_needs_you, "_read_evidence", self._evidence)
        self.cache([], [])

    def _diff(self, _key, binding, number):
        self.diff_reads.append(number)
        assert binding == "storefront"
        if number not in self.diffs:
            raise ProviderCliError("glab api failed: 502 with a token-like text glpat-op-0001")
        if isinstance(self.diffs[number], Exception):
            raise self.diffs[number]
        return dict(self.diffs[number])

    def _evidence(self, _key, binding, number, head):
        self.evidence_reads.append((number, head))
        assert binding == "storefront"
        found = self.evidence.get(number, {"reviews": [], "shot_count": 0, "shots": []})
        if isinstance(found, Exception):
            raise found
        return json.loads(json.dumps(found))

    def cache(self, issues, pulls):
        store.write_issues_cache("northwind", "storefront", issues, root=_root())
        store.write_pulls_cache("northwind", "storefront", pulls, root=_root())

    def ran(self, summary="", **more):
        ee_steps._append_run({"run_id": ee_steps.new_run_id(), "binding": "storefront", "step": "merger",
                              "kind": "builtin", "outcome": "ok", "ended_at": "2026-11-07T23:59:00Z",
                              "summary": summary, **more})

    def item(self, crew, number, phase, **more):
        self.work.append((crew, {"number": number, "phase": phase, "why": "", "pr_number": None, **more}))

    def get(self):
        out = ee_needs_you.needs_you(KEY)
        assert sum(out["counts"][k] for k in ("issues", "pulls", "stopped", "fix", "route")) == out["counts"]["total"]
        assert [g["key"] for g in out["groups"]] == [k for k in ("stopped", "approve", "fix", "route", "answer", "design")
                                                     if k in {g["key"] for g in out["groups"]}]
        assert all(g["rows"] and g["count"] == len(g["rows"]) for g in out["groups"])  # no empty group
        return out, {g["key"]: g["rows"] for g in out["groups"]}


@pytest.fixture
def repo(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    return Repo(Stand(tmp_path, monkeypatch), monkeypatch)


def _view_1(repo):
    repo.cache(
        [_issue(129, "Show the app version in the footer", "tier::1"),
         _issue(126, "Retry failed webhook deliveries", "tier::2"),
         _issue(131, "CSV export drops names with accents", "tier::2", NEEDS),
         _issue(139, "Checkout is slow sometimes", NEEDS),
         _issue(142, "Offline mode for the cart", "tier::3", NEEDS),  # a design tier wins over the label
         _issue(137, "Move sessions from cookies to tokens", "tier::4"),
         _issue(150, "Typo on the pricing page", "tier::1")],
        [_pull(58, "Show the app version in the footer", HEAD58),
         _pull(61, "Retry failed webhook deliveries", HEAD61, body="Closes #126", additions=182, deletions=23,
               changed_files=5),
         _pull(62, "Red check", "c" * 40, checks="failure"),
         _pull(63, "A draft", "d" * 40, draft=True),
         _pull(64, "Into another branch", "e" * 40, base="feature/x")])
    # The merger asks about approvals before checks: an unapproved merge request with a red
    # check gets the same note as one that only waits for an approval (ee_merger.gitlab_ready).
    repo.ran(f"!58: {WAITS}; !61: 1 of 2 human approvals on the head commit; !62: {WAITS}; !63: draft; "
             "!64: targets feature/x, not main")
    repo.item(ALPHA, 129, "awaiting-merge", pr_number=58)
    repo.item(BETA, 131, "awaiting-reply", why="UTF-8 with a byte order mark, or without?")
    _opened_58(HEAD58)


SUMMARY = "Adds the version from package.json to the footer, and one test for it."


def _opened_58(head):
    """The page of !58 was opened at *head*: its detail and its AI summary are cached."""
    from kirocrew_ee.issue_radar.backend.http_routes import ai

    detail = {"number": 58, "head_sha": head, "changed_files": 2, "additions": 14, "deletions": 0}
    checks = [{"name": f"job-{i}", "bucket": "success"} for i in range(6)]
    store.write_pr_detail_cache("northwind", "storefront", 58, detail, [], checks, root=_root())
    store.write_pr_ai_cache("northwind", "storefront", 58, {
        "summary": SUMMARY, "fingerprint": ai._pr_ai_fingerprint(detail, [], checks)}, root=_root())
    store.write_issue_detail_cache("northwind", "storefront", 139, {}, [
        {"kind": "comment", "actor": "someone", "body": "me too"},
        {"kind": "comment", "actor": "EE-trg", "body": "\nthe report has no steps to reproduce\nPlease add them."}],
        root=_root())
    store.write_issue_detail_cache("northwind", "storefront", 137, {}, [
        {"kind": "comment", "actor": "ee-trg", "body": "changes how sign-in works, a person decides"}], root=_root())


def test_view_1_six_rows_in_three_groups(repo):
    _view_1(repo)
    out, groups = repo.get()
    assert out["counts"] == {"total": 6, "issues": 4, "pulls": 2, "stopped": 0, "fix": 0, "route": 0}
    assert "headline" not in out and out["stale"] is False and out["as_of"].endswith("Z")
    assert list(groups) == ["approve", "answer", "design"]
    assert out["with_crews"] == [129]  # #131 waits for the person's answer: it needs you, it is not with the crews

    first, second = groups["approve"]
    assert first == {
        "kind": "approve", "ref": {"type": "pull", "number": 58}, "title": "Show the app version in the footer",
        "reason": "", "at": "2026-11-07T23:40:00Z", "crew": ALPHA, "closes": 129,
        "action": {"type": "approve", "label_key": "approve"},
        "approve": {"summary": "Adds the version from package.json to the footer, and one test for it.",
                    "tier": "tier::1", "changed_files": 2, "additions": 14, "deletions": 0,
                    "reviews": [], "screenshots": 0, "screenshot_urls": [],
                    "checks": {"passed": 6, "total": 6, "state": "success"}, "head_sha": HEAD58,
                    "url": f"https://{HOST}/northwind/storefront/-/merge_requests/58"}}
    # !61: "n of m human approvals" waits for an approval too; no summary is cached, and none is made here
    assert (second["ref"]["number"], second["closes"], "crew" in second) == (61, 126, False)
    assert second["approve"] == {"tier": "tier::2", "changed_files": 5, "additions": 182, "deletions": 23,
                                 "reviews": [], "screenshots": 0, "screenshot_urls": [],
                                 "checks": {"passed": 1, "total": 1, "state": "success"}, "head_sha": HEAD61,
                                 "url": f"https://{HOST}/northwind/storefront/-/merge_requests/61"}

    answer, set_tier = groups["answer"]
    assert answer == {"kind": "answer", "ref": {"type": "issue", "number": 131},
                      "title": "CSV export drops names with accents",
                      "reason": "UTF-8 with a byte order mark, or without?", "at": "2026-11-07T22:00:00Z",
                      "tier": "tier::2", "crew": BETA,
                      "action": {"type": "answer", "label_key": "answer", "target": {"view": "issue", "number": 131}}}
    assert (set_tier["kind"], set_tier["ref"]["number"], set_tier["reason"], set_tier["action"]["type"]) == (
        "set_tier", 139, "the report has no steps to reproduce", "set_tier")
    assert "tier" not in set_tier and "crew" not in set_tier  # the triager's comment, not a crew's
    assert [(r["kind"], r["ref"]["number"], r["tier"], r["action"]["label_key"]) for r in groups["design"]] == [
        ("design", 142, "tier::3", "design"), ("design", 137, "tier::4", "design")]
    assert out["tiers"]["design"] == ["tier::3", "tier::4", "tier:T3", "tier:T4"]


def test_rows_come_oldest_first_and_route_keeps_its_order(repo, monkeypatch):
    """#618: the page shows three rows of a group, so Answer and Design (and Approve, Fix) come by
    ``at``, the oldest first; a row with no time goes last. Route keeps the order the person set."""
    def issue(number, labels, at):
        return {**_issue(number, f"Issue {number}", *labels), "updated_at": at}
    repo.cache([issue(1, [NEEDS], "2026-11-07T22:00:00Z"), issue(2, [NEEDS], "2026-11-01T08:00:00Z"),
                issue(3, [NEEDS], None), issue(4, ["tier::3"], "2026-11-09T10:00:00Z"),
                issue(5, ["tier::4"], "2026-11-02T10:00:00Z")], [])
    for n in (1, 2, 3):
        repo.item(BETA, n, "awaiting-reply", why=f"question {n}")
    steps = [{"kind": "person_step", "ref": {"type": "issue", "number": n}, "title": f"Step {n}", "reason": "",
              "at": at, "route": {"kind": "person_step", "parent": 9, "step": n},
              "action": {"type": "open", "label_key": "open", "target": {"view": "issue", "number": n}}}
             for n, at in ((30, "2026-11-09T00:00:00Z"), (31, "2026-11-01T00:00:00Z"))]
    monkeypatch.setattr(ee_needs_you.route_view, "rows", lambda *a, **k: (steps, set()))
    groups = repo.get()[1]
    assert [r["ref"]["number"] for r in groups["answer"]] == [2, 1, 3]
    assert [r["ref"]["number"] for r in groups["design"]] == [5, 4]
    assert [r["ref"]["number"] for r in groups["route"]] == [30, 31]


def test_with_crews_is_the_issues_a_crew_is_working_on_now(repo):
    """The "With the crews" count of the rail: the same phases as the In progress tile."""
    for number, phase in enumerate(("selected", "claimed", "investigating", "implementing", "awaiting-ci",
                                    "addressing-review", "awaiting-merge", "awaiting-reply"), start=201):
        repo.item(ALPHA, number, phase)
    repo.item(BETA, 203, "implementing")  # two crews on one issue: the issue is listed once
    repo.work.append((BETA, {"number": "x", "phase": "claimed"}))  # a damaged row is left out
    out = repo.get()[0]
    assert out["with_crews"] == [202, 203, 204, 205, 206, 207]  # not the picked one, not the one that asks
    # Work with the crews is not part of what needs the person; the one that asks is (#752: its
    # issue is not in the cached list, and its row comes from the crew's item).
    assert out["counts"]["total"] == 1
    assert [r["ref"]["number"] for g in out["groups"] for r in g["rows"]] == [208]
    repo.work.clear()
    assert repo.get()[0]["with_crews"] == []


def test_working_says_whether_the_repository_is_being_worked_at_all(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    """With no crew that runs, no accounts, setup lines left or merging off, the tile must not
    say "Everything is with the crews": the route says which of these holds, from local files."""
    stand = Stand(tmp_path, monkeypatch)
    stand.forge_roles("operator")
    stand.repo("northwind/storefront", binding=False)  # connected a minute ago
    stand.save()
    monkeypatch.setattr(ee_needs_you, "_crews", lambda *_a: stand.crews.get(("northwind", "storefront"), []))
    out = ee_needs_you.needs_you(KEY)
    assert out["counts"]["total"] == 0 and out["groups"] == []
    # five open lines of the six, and the factory's: nothing reads a repository without a binding
    assert out["working"] == {"crews": 0, "binding": False, "setup_left": 6, "setup_done": False, "merging": False}

    (tmp_path / "set").mkdir()
    repo = Repo(Stand(tmp_path / "set", monkeypatch), monkeypatch)  # all set: two crews, merging on
    out = repo.get()[0]
    assert out["working"] == {"crews": 2, "binding": True, "setup_left": 0, "setup_done": True, "merging": True}
    crews = repo.stand.crews[("northwind", "storefront")]
    crews[0]["enabled"] = False  # switched off by the person: no Stopped row, and it takes no issues
    crews[1]["paused_reason"] = "session closed"
    assert repo.get()[0]["working"]["crews"] == 0 and repo.get()[1] == {}
    crews[0]["enabled"], crews[1]["paused_reason"] = True, ""
    repo.stand.roles["bindings"]["storefront"]["merger_off"] = True
    repo.stand.save()
    out = repo.get()[0]
    assert (out["working"]["merging"], out["working"]["setup_done"], out["working"]["crews"]) == (False, False, 2)


def test_a_blocked_row_carries_the_checks_it_was_built_without(repo, monkeypatch):
    _view_13(repo, monkeypatch)
    for state in ("running", "failure", None):
        repo.cache([], [_pull(58, "Show the app version in the footer", HEAD58, checks=state or "other",
                              checks_state=state)])
        (row,) = repo.get()[1]["approve"]
        assert (row["kind"], row["checks_state"]) == ("approved_blocked", state) and "approve" not in row


def test_view_12_nothing_needs_you(repo):
    repo.cache([_issue(150, "Typo on the pricing page", "tier::1")], [_pull(70, "Being built", "f" * 40, draft=True)])
    repo.ran("!70: draft")
    out, groups = repo.get()
    assert out["counts"] == {"total": 0, "issues": 0, "pulls": 0, "stopped": 0, "fix": 0, "route": 0}
    assert groups == {} and out["groups"] == [] and out["stale"] is False


def _view_13(repo, monkeypatch):
    # the merger's token expired; a triage crew paused itself; !58 was approved through the dashboard
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("mrg", "nw"), (b"", 0.0, ("expires", "2026-11-09")))
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: 1794096000.0 + 2 * 86400)  # 2026-11-10
    ee_needs_you.remember_repo_facts("storefront", "main", repo.stand.dir / "no-checkout")  # a step ran on main
    repo.stand.crews[("northwind", "storefront")][1]["paused_reason"] = (
        ee_triage.PAUSE_PREFIX + "file_missing: factory/triage-prompt.md is not on the default branch at 1a2b3c4d5e6f")
    repo.cache([_issue(129, "Show the app version in the footer", "tier::1")],
               [_pull(58, "Show the app version in the footer", HEAD58)])
    repo.item(ALPHA, 129, "awaiting-merge", pr_number=58)
    ee_needs_you.remember_approval("northwind", "storefront", 58, HEAD58, _root())
    ee_steps._append_run({"run_id": "r_9", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "refused", "error": "credential_rejected", "summary": "the token was refused"})


def test_view_13_a_broken_part_comes_first(repo, monkeypatch):
    _view_13(repo, monkeypatch)
    out, groups = repo.get()
    assert out["counts"] == {"total": 3, "issues": 0, "pulls": 1, "stopped": 2, "fix": 0, "route": 0}
    assert out["headline"] == "merging_stopped" and list(groups) == ["stopped", "approve"]
    merger, crew = groups["stopped"]
    assert merger == {
        "kind": "account_broken", "ref": None, "title": "Merger",
        "reason": "The merger's access token expired on Nov 9",
        "action": {"type": "repair", "label_key": "replace_token", "target": {"view": "repo_settings"}},
        "stopped": {"who": "merger", "code": "token_expired",
                    "consequence": "Approved merge requests are not merged until it is replaced"}}
    assert crew == {
        "kind": "crew_paused", "ref": None, "title": "Crew Beta", "reason": "Crew Beta is paused", "crew": BETA,
        "action": {"type": "repair", "label_key": "open_crew", "target": {"view": "crew", "crew": "c_beta"}},
        "stopped": {"who": {"crew": BETA}, "code": "crew_paused",
                    "consequence": "It could not read its instructions from the main branch: "
                                   "factory/triage-prompt.md is missing"}}
    (blocked,) = groups["approve"]  # one cause, one Stopped row: no second "merger failed" row for the same token
    assert blocked == {"kind": "approved_blocked", "ref": {"type": "pull", "number": 58},
                       "title": "Show the app version in the footer", "reason": "", "at": "2026-11-07T23:40:00Z",
                       "crew": ALPHA, "closes": 129, "checks_state": "success",
                       "action": {"type": "open", "label_key": "open", "target": {"view": "pull", "number": 58}}}
    assert out["working"] == {"crews": 1, "binding": True, "setup_left": 2, "setup_done": False, "merging": True}


def test_the_tile_is_not_told_all_is_set_up_by_a_gateway_that_has_not_read_the_factory(repo, monkeypatch):
    """Seen live: no step of the repository ran here, "Everything is with the crews" from `setup_done`."""
    monkeypatch.setattr(ee_repo_state, "factory_state", FACTORY_STATE)  # the app's own reading
    ee_steps.put_step("storefront", "merger", {"kind": "command", "run": ["python3", "-I", "factory/factory-merger.py"]})
    factory_read("storefront")
    assert repo.get()[0]["working"]["setup_done"] is True  # the factory's merger runs here and found the factory
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: False)
    monkeypatch.setattr(ee_gateway, "_shims_down", lambda: False)
    working = repo.get()[0]["working"]
    assert (working["setup_done"], working["setup_left"]) == (False, 1)


def test_the_sentences_of_views_1_and_13_are_the_mockups_word_for_word(repo, monkeypatch):
    """The Design rows' reason lines and the Stopped rows' sentences come from this
    route and are shown as sent: one assertion per sentence of the approved mockup
    (``01-needs-you``, ``13-something-wrong``)."""
    _view_1(repo)
    tier_3, tier_4 = repo.get()[1]["design"]
    assert tier_3["reason"] == "Tier 3: too large to build without a design"
    assert tier_4["reason"] == "Tier 4: changes how sign-in works, a person decides"

    _view_13(repo, monkeypatch)
    merger, crew = repo.get()[1]["stopped"]
    assert merger["title"] == "Merger"
    assert merger["reason"] == "The merger's access token expired on Nov 9"
    assert merger["stopped"]["consequence"] == "Approved merge requests are not merged until it is replaced"
    assert merger["action"]["label_key"] == "replace_token"  # "Replace the token"
    assert crew["title"] == "Crew Beta"
    assert crew["reason"] == "Crew Beta is paused"
    assert crew["stopped"]["consequence"] == (
        "It could not read its instructions from the main branch: factory/triage-prompt.md is missing")
    assert crew["action"]["label_key"] == "open_crew"  # "Open the crew"


def test_the_same_sentences_for_what_the_mockup_does_not_draw(repo, monkeypatch):
    # the factory's tier names; a triager's line that names the tier itself; a label that is no "tier N"
    crew_store.crews_dir("northwind", "storefront", _root())
    crew_store.write_settings("northwind", "storefront", {"tiers": {"design": ["tier:T3", "tier::4", "size: large"]}},
                              _root())
    repo.cache([_issue(1, "A", "tier:T3"), _issue(2, "B", "tier::4"), _issue(3, "C", "Size: Large")], [])
    store.write_issue_detail_cache("northwind", "storefront", 2, {}, [
        {"kind": "comment", "actor": "ee-trg", "body": "tier 4: a new area"}], root=_root())
    assert [r["reason"] for r in repo.get()[1]["design"]] == [
        "Tier 3: too large to build without a design", "tier 4: a new area",
        "Size: Large: too large to build without a design"]
    # a pause for another reason than a missing file, on a repository whose branch name is not known yet
    beta = repo.stand.crews[("northwind", "storefront")][1]
    beta["paused_reason"] = ee_triage.PAUSE_PREFIX + "file_too_large: factory/triage-prompt.md at 1a2b3c has 90000 bytes"
    (row,) = repo.get()[1]["stopped"]
    assert row["stopped"]["consequence"] == ("It could not read its instructions from the default branch: "
                                             "factory/triage-prompt.md at 1a2b3c has 90000 bytes")
    beta["paused_reason"] = ""
    # an account that is not a token to replace keeps "repaired"; a crew's own token names the crew
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("crew-alpha", "nw"), (b"", 0.0, ("rejected", None)))
    (row,) = repo.get()[1]["stopped"]
    assert (row["title"], row["stopped"]["consequence"]) == ("Crew Alpha", "It takes no issues until it runs again")
    ee_steps._append_run({"run_id": "r_1", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "refused", "error": "rules_missing", "summary": "nothing merged: no rule file"})
    assert repo.get()[1]["stopped"][1]["stopped"]["consequence"] == (
        "Approved merge requests are not merged until it is repaired")


def test_the_account_lines_it_reads_are_state_code_and_detail(repo, monkeypatch):
    """Pins what this module reads of ``repos_state()``: a line's ``key``, ``state``,
    ``code`` and the first words of ``detail`` (who it is about)."""
    for ref in ("op", "trg", "crew-alpha"):
        monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, (ref, "nw"), (b"", 0.0, ("rejected", None)))
    lines = {i["key"]: i for i in ee_repo_state.repos_state()["repos"][0]["items"]}
    assert {k: (lines[k]["state"], lines[k]["code"]) for k in ("account", "role_accounts", "crews")} == {
        "account": ("bad", "credential_rejected"), "role_accounts": ("bad", "credential_rejected"),
        "crews": ("bad", "credential_rejected")}
    assert lines["role_accounts"]["detail"] == f"The triager's access token was refused by {HOST}."
    assert lines["crews"]["detail"] == f"Crew Alpha's access token was refused by {HOST}."
    out, groups = repo.get()
    assert [(r["stopped"]["who"], r["title"], r["action"]["label_key"]) for r in groups["stopped"]] == [
        ("you", "Your account", "replace_token"), ("triager", "Triager", "replace_token"),
        ({"crew": ALPHA}, "Crew Alpha", "replace_token")]
    assert out["headline"] == "triage_stopped"
    assert groups["stopped"][1]["reason"] == f"The triager's access token was refused by {HOST}"


def test_a_run_that_merges_nothing_is_a_stopped_row_and_a_persons_own_pause_is_not(repo):
    crews = repo.stand.crews[("northwind", "storefront")]
    crews[0]["paused_reason"] = "session closed"  # the person closed its tab
    crews[1]["paused_reason"] = "taking a break"  # the person's own words
    ee_steps._append_run({"run_id": "r_1", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "refused", "error": "rules_missing", "summary": "nothing merged: no rule file"})
    out, groups = repo.get()
    (row,) = groups["stopped"]
    assert (row["kind"], row["reason"], row["stopped"]["code"], row["action"]["label_key"]) == (
        "merger_failed", "nothing merged: no rule file", "rules_missing", "open_settings")
    assert out["headline"] == "merging_stopped"
    crews[1]["paused_reason"] = crew_runtime_supervision.STOOD_DOWN_PAUSE_REASON  # the app stopped it
    assert [r["kind"] for r in repo.get()[1]["stopped"]] == ["crew_paused", "merger_failed"]
    # a run that failed for a moment (the branch moved) is not something to repair
    ee_steps._append_run({"run_id": "r_2", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "refused", "error": "head_mismatch", "summary": "moved"})
    assert [r["kind"] for r in repo.get()[1]["stopped"]] == ["crew_paused"]
    ee_steps._append_run({"run_id": "r_f", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "failed", "error": "credential_not_found", "summary": "no merger account"})
    assert [r["stopped"]["code"] for r in repo.get()[1]["stopped"]] == ["crew_paused", "credential_not_found"]
    # merging switched off: its last run says nothing about now, and nothing waits for an approval
    ee_steps._append_run({"run_id": "r_3", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "refused", "error": "no_approvers", "summary": "nobody named"})
    repo.cache([], [_pull(58, "x", HEAD58)])
    repo.stand.roles["bindings"]["storefront"]["merger_off"] = True
    repo.stand.save()
    assert [g["key"] for g in repo.get()[0]["groups"]] == ["stopped"] and len(repo.get()[1]["stopped"]) == 1


def test_an_app_accounts_approval_does_not_remove_the_row_and_the_persons_does(repo):
    repo.cache([], [_pull(58, "Footer", HEAD58)])
    # a crew approved it on the forge: the merger does not count it, its note stays, the row stays
    repo.ran(f"!58: {WAITS}")
    assert [r["kind"] for r in repo.get()[1]["approve"]] == ["approve"]
    # the person approved this head through the dashboard: gone at once, before the merger's next run
    ee_needs_you.remember_approval("northwind", "storefront", 58, HEAD58, _root())
    assert repo.get()[1] == {}
    # the head moved after that: the approval was for another commit
    repo.cache([], [_pull(58, "Footer", "9" * 40)])
    assert [r["approve"]["head_sha"] for r in repo.get()[1]["approve"]] == ["9" * 40]
    # a merge request the merger has not looked at yet is not a row
    repo.cache([], [_pull(77, "New", "7" * 40)])
    assert repo.get()[1] == {}
    # an approval through the dashboard that the merger has seen since and still does not count
    # (the person is not named for the repository, or took it back) hides nothing
    repo.cache([], [_pull(58, "Footer", HEAD58)])
    assert repo.get()[1] == {}
    repo.ran(f"!58: {WAITS}", ended_at="2099-01-01T00:00:00Z")
    assert [r["kind"] for r in repo.get()[1]["approve"]] == ["approve"]
    # one run that failed for a moment does not throw the merger's notes away
    ee_steps._append_run({"run_id": "r_m", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "refused", "error": "head_mismatch", "summary": "moved"})
    repo.cache([], [_pull(58, "Footer", HEAD58), _pull(77, "Not looked at", "7" * 40)])
    assert [r["ref"]["number"] for r in repo.get()[1]["approve"]] == [58]


def test_a_red_or_running_check_is_not_a_row_whatever_the_mergers_note_says(repo):
    """The merger's own words for an unapproved merge request whose pipeline failed."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    rule = ee_merger.parse_rule("version: 1\nmerge:\n  approvers: [maria.keller]\n  pipeline: success\n", "gitlab")
    mr = {"iid": 62, "state": "opened", "target_branch": "main", "sha": "c" * 40,
          "head_pipeline": {"id": 1, "sha": "c" * 40, "status": "failed"}, "detailed_merge_status": "ci_must_pass"}
    ok, why = ee_merger.gitlab_ready(mr, {"approved_by": []}, [{"id": 1, "head_commit_sha": "c" * 40, "created_at": "2026-11-07T10:00:00Z"}],
                                     [], [], set(), rule, "main")
    assert (ok, why) == (False, WAITS)  # approvals are asked about first
    repo.cache([], [_pull(62, "Red", "c" * 40, checks="failure"), _pull(65, "Running", "f" * 40, checks="running"),
                    _pull(66, "No pipeline", "1" * 40, checks=None, checks_counts={})])
    repo.ran(f"!62: {why}; !65: {why}; !66: {why}")
    assert [r["ref"]["number"] for r in repo.get()[1]["approve"]] == [66]


def test_what_the_page_cached_for_an_older_head_is_left_out(repo):
    repo.cache([], [_pull(58, "Footer", HEAD58)])
    repo.ran(f"!58: {WAITS}")
    _opened_58(HEAD58)
    (row,) = repo.get()[1]["approve"]
    assert (row["approve"]["summary"], row["approve"]["checks"]["total"], row["approve"]["changed_files"]) == (SUMMARY, 6, 2)
    assert repo.diff_reads == []  # the page had all three numbers for this head
    # a push: the row is for the new head, and says nothing that was written about the old one;
    # its size is read for the new head
    repo.diffs[58] = {"changed_files": 3, "additions": 20, "deletions": 4}
    repo.cache([], [_pull(58, "Footer", "9" * 40)])
    (row,) = repo.get()[1]["approve"]
    assert row["approve"] == {"changed_files": 3, "additions": 20, "deletions": 4,
                              "reviews": [], "screenshots": 0, "screenshot_urls": [],
                              "checks": {"passed": 1, "total": 1, "state": "success"}, "head_sha": "9" * 40,
                              "url": f"https://{HOST}/northwind/storefront/-/merge_requests/58"}
    # the same head, but a comment arrived since the summary was written: the summary is a miss
    repo.cache([], [_pull(58, "Footer", HEAD58)])
    store.write_pr_detail_cache("northwind", "storefront", 58, {"number": 58, "head_sha": HEAD58, "changed_files": 2},
                                [{"kind": "comment", "actor": "tom", "created_at": "t", "body": "wait"}], [], root=_root())
    (row,) = repo.get()[1]["approve"]
    assert "summary" not in row["approve"] and row["approve"]["changed_files"] == 3  # read again for this head


def test_the_diff_counts_of_an_approve_row_are_read_once_per_head_and_kept(repo, monkeypatch):
    """GitLab's list of merge requests has no diff counts. An Approve row gets them
    from one read of the merge request's diffs, kept per head: a poll reads nothing."""
    repo.cache([], [_pull(58, "Footer", HEAD58), _pull(61, "Webhooks", HEAD61)])
    repo.ran(f"!58: {WAITS}; !61: {WAITS}")
    repo.diffs[58] = {"changed_files": 2, "additions": 14, "deletions": 0}

    def sizes():
        return {r["ref"]["number"]: {k: v for k, v in r["approve"].items()
                                     if k in ("changed_files", "additions", "deletions", "counts_error")}
                for r in repo.get()[1]["approve"]}

    ok = {"changed_files": 2, "additions": 14, "deletions": 0}  # "2 files +14 −0"
    down = {"changed_files": None, "additions": None, "deletions": None, "counts_error": "forge_error"}
    assert sizes() == {58: ok, 61: down} and repo.diff_reads == [58, 61]
    for _poll in range(3):
        assert sizes() == {58: ok, 61: down}
    assert repo.diff_reads == [58, 61]  # kept: the polls asked nothing, the failed read included
    path = ee_needs_you._counts_path("northwind", "storefront", _root())
    assert oct(path.stat().st_mode & 0o777) == "0o600" and "glpat" not in path.read_text()  # numbers and a code

    # the failed one is tried again after five minutes, and then kept
    repo.diffs[61] = {"changed_files": 5, "additions": 182, "deletions": 23}
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + ee_needs_you.COUNTS_RETRY_SECS + 1)
    assert sizes()[61] == {"changed_files": 5, "additions": 182, "deletions": 23} and repo.diff_reads == [58, 61, 61]
    monkeypatch.setattr(time, "time", real)
    # a new head is another change: read again; a merge request that is no row any more is forgotten
    repo.diffs[58] = {"changed_files": 9, "additions": 1, "deletions": 1}
    repo.cache([], [_pull(58, "Footer", "9" * 40)])
    assert sizes() == {58: {"changed_files": 9, "additions": 1, "deletions": 1}} and repo.diff_reads[-1] == 58
    assert list(json.loads(path.read_text())["counts"]) == ["58"]
    # a file GitLab left out of the diff: the files are known, the lines are not, and it is not asked again
    repo.diffs[70] = {"changed_files": 40, "additions": None, "deletions": None, "error": "diff_too_large"}
    repo.diffs[71] = ee_creds.CredentialError("credential_not_found", "no account")
    repo.cache([], [_pull(70, "Big", "7" * 40), _pull(71, "No reader", "8" * 40)])
    repo.ran(f"!70: {WAITS}; !71: {WAITS}")
    want = {70: {"changed_files": 40, "additions": None, "deletions": None, "counts_error": "diff_too_large"},
            71: {"changed_files": None, "additions": None, "deletions": None, "counts_error": "credential_not_found"}}
    before = len(repo.diff_reads)
    assert sizes() == want and sizes() == want and len(repo.diff_reads) == before + 2
    # at most five new reads in one call; the next poll reads the rest
    many = list(range(101, 108))
    repo.cache([], [_pull(n, f"MR {n}", f"{n:040x}") for n in many])
    repo.ran("; ".join(f"!{n}: {WAITS}" for n in many))
    for n in many:
        repo.diffs[n] = {"changed_files": 1, "additions": n, "deletions": 0}
    # (a row's review checks and screenshots are a read of their own, so five reads are two rows and a half)
    made = len(repo.diff_reads) + len(repo.evidence_reads)
    first = sizes()
    assert [n for n in many if first[n].get("counts_error") == "not_read_yet"] == [104, 105, 106, 107]
    assert len(repo.diff_reads) + len(repo.evidence_reads) - made == ee_needs_you.COUNTS_PER_CALL  # exactly the cap
    for _poll in range(3):
        sizes()
    assert all("counts_error" not in v for v in sizes().values())
    assert all("evidence_error" not in r["approve"] for r in repo.get()[1]["approve"])


def test_a_read_that_keeps_failing_is_tried_less_and_less_often(repo, monkeypatch):
    repo.cache([], [_pull(61, "Webhooks", HEAD61)])
    repo.ran(f"!61: {WAITS}")
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])

    def after(seconds):
        clock[0] += seconds
        repo.get()
        return len(repo.diff_reads)

    assert after(0) == 1  # the first read fails
    # then after 5, 10, 20, 40 minutes, and an hour at most; never in between
    assert [after(299), after(2)] == [1, 2]
    assert [after(599), after(2)] == [2, 3]
    assert [after(1199), after(2)] == [3, 4]
    assert [after(2399), after(2)] == [4, 5]
    assert [after(3599), after(2)] == [5, 6]
    assert [after(3599), after(2)] == [6, 7]
    kept = json.loads(ee_needs_you._counts_path("northwind", "storefront", _root()).read_text())["counts"]["61"]
    assert (kept["tries"], kept["error"]) == (7, "forge_error")
    # a new head starts over; a read that works is kept for good
    repo.cache([], [_pull(61, "Webhooks", "9" * 40)])
    assert [after(0), after(299), after(2)] == [8, 8, 9]
    repo.diffs[61] = {"changed_files": 1, "additions": 2, "deletions": 3}
    assert [after(600), after(100000)] == [10, 10]
    assert [ee_needs_you._retry_after(n) for n in (1, 2, 3, 4, 5, 6, 60)] == [300, 600, 1200, 2400, 3600, 3600, 3600]


def test_two_pages_that_poll_at_once_make_one_read(repo, monkeypatch):
    repo.cache([], [_pull(58, "Footer", HEAD58)])
    repo.ran(f"!58: {WAITS}")
    seen: list[dict] = []

    def slow(_key, _binding, number):
        repo.diff_reads.append(number)
        if len(repo.diff_reads) == 1:  # while this read is on its way, another page polls
            seen.append(repo.get()[1]["approve"][0]["approve"])
        return {"changed_files": 2, "additions": 14, "deletions": 0}

    monkeypatch.setattr(ee_needs_you, "_read_counts", slow)
    (row,) = repo.get()[1]["approve"]
    assert repo.diff_reads == [58] and seen[0]["counts_error"] == "not_read_yet"  # the other page waited
    assert row["approve"]["additions"] == 14 and ee_needs_you._COUNTS_READING == set()
    assert repo.get()[1]["approve"][0]["approve"]["additions"] == 14 and repo.diff_reads == [58]
    # a read that raises something unexpected still lets go of its claim
    repo.cache([], [_pull(58, "Footer", "9" * 40)])
    monkeypatch.setattr(ee_needs_you, "_read_counts", lambda *_a: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        repo.get()
    assert ee_needs_you._COUNTS_READING == set()


@pytest.mark.parametrize("entry", [
    {"head": HEAD58, "at": "yesterday", "changed_files": 1, "additions": 1, "deletions": 1},
    {"head": HEAD58, "at": None, "error": "forge_error"},
    {"head": HEAD58, "at": True, "error": "forge_error"},
    {"head": HEAD58, "at": 1.0, "error": "forge_error", "tries": "many"},
    {"head": 58, "at": 1.0},
    {"head": HEAD58, "at": 1.0},  # neither numbers nor an error: nothing to show, so nothing kept
    {"head": HEAD58, "at": 10**400, "error": "forge_error"},
    {"head": HEAD58, "at": float("inf"), "error": "forge_error"},
    {"head": HEAD58, "at": 1.0, "error": "forge_error", "tries": float("inf")},
    {"head": HEAD58, "at": 1.0, "error": "forge_error", "tries": 2.5},
    {"head": HEAD58, "at": 1.0, "error": ["x"]},
    {"head": HEAD58, "at": 1.0, "changed_files": 1, "additions": "many", "deletions": 1},
    ["not", "an", "entry"],
    "text",
])
def test_a_kept_entry_that_is_not_ours_is_read_again_and_never_fails_the_route(repo, entry):
    repo.cache([], [_pull(58, "Footer", HEAD58)])
    repo.ran(f"!58: {WAITS}")
    repo.diffs[58] = {"changed_files": 2, "additions": 14, "deletions": 0}
    path = ee_needs_you._counts_path("northwind", "storefront", _root())
    path.write_text(json.dumps({"version": 1, "counts": {"58": entry, "99": entry}}))
    (row,) = repo.get()[1]["approve"]
    assert (row["approve"]["changed_files"], row["approve"]["additions"]) == (2, 14) and repo.diff_reads == [58]
    assert list(json.loads(path.read_text())["counts"]) == ["58"]
    for junk in ("", "{", "[]", '{"counts": []}', '{"counts": {"58": {"head": "' + HEAD58 + '", "at": NaN}}}',
                 "[" * 100000):
        path.write_text(junk)
        assert repo.get()[1]["approve"][0]["approve"]["additions"] == 14


def test_a_failed_read_kept_with_a_time_in_the_future_is_tried_again_and_the_log_names_no_forge_text(repo, caplog):
    repo.cache([], [_pull(61, "Webhooks", HEAD61)])
    repo.ran(f"!61: {WAITS}")
    path = ee_needs_you._counts_path("northwind", "storefront", _root())
    path.write_text(json.dumps({"version": 1, "counts": {"61": {
        "head": HEAD61, "at": time.time() + 86400, "error": "forge_error", "tries": 3}}}))  # the clock was set back
    with caplog.at_level("WARNING"):
        repo.get()
    assert repo.diff_reads == [61]  # not "fresh" until the head changes
    assert json.loads(path.read_text())["counts"]["61"]["tries"] == 4
    assert "ProviderCliError" in caplog.text and "glpat" not in caplog.text and "502" not in caplog.text


def test_a_repository_without_a_binding_is_never_default_branch_unknown(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    """The old sweep skips a repository that has no binding (nobody is named for
    it, ``ee_merger.binding_humans(None) == ()``), so nothing merges there and no
    sweep will ever record its default branch. The list must not wait for one."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    stand = Stand(tmp_path, monkeypatch)
    stand.forge_roles("operator", "automation", "triager", "merger")
    stand.repo("northwind/storefront", binding=False)
    stand.save()
    assert ee_merger.binding_humans(None) == ()
    store.write_issues_cache("northwind", "storefront", [], root=_root())
    store.write_pulls_cache("northwind", "storefront", [_pull(58, "Green", HEAD58)], root=_root())
    out = ee_needs_you.needs_you(KEY)
    assert out["groups"] == [] and out["stale"] is False and "stale_reason" not in out


def test_the_counts_are_counted_from_the_merge_requests_diffs_as_the_apps_read_account(repo, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_merger, identity

    asked: list[tuple] = []
    diff = "@@ -1,3 +1,4 @@\n context\n-old line\n+new line\n+another\n--- not a header here\n+++ nor this\n"
    files = [{"new_path": "a.py", "diff": diff}, {"new_path": "b.py", "diff": "@@ -0,0 +1 @@\n+x\n"}, "junk"]

    def api(path, host, *, role, binding, paginate=False, **_kw):
        asked.append((path, host, role, binding, paginate))
        return files

    monkeypatch.setattr(ee_merger, "_api", api)
    out = READ_COUNTS(KEY, "storefront", 58)
    # GitLab's diff text has no file headers: a line that starts with "+++" or "---" is an added or removed
    # line whose own text starts with "++" or "--" (an SQL comment, a "---" rule), and it counts
    assert out == {"changed_files": 2, "additions": 4, "deletions": 2}
    files[0] = {"new_path": "schema.sql", "diff": "@@ -1,2 +1,3 @@\n--- old comment\n-- another\n++i;\n+++ rule\n\\ No newline at end of file\n"}
    assert READ_COUNTS(KEY, "storefront", 58) == {"changed_files": 2, "additions": 3, "deletions": 2}
    files[0] = {"new_path": "a.py", "diff": diff}
    assert set(asked) == {("projects/northwind%2Fstorefront/merge_requests/58/diffs?per_page=100", HOST,
                           identity.AUTOMATION, "storefront", True)}  # automation's account, never the person's token
    files[1] = {"new_path": "big.bin", "diff": "", "too_large": True}
    assert READ_COUNTS(KEY, "storefront", 58) == {"changed_files": 2, "additions": None, "deletions": None,
                                                  "error": "diff_too_large"}
    # GitHub: the pull request itself carries the three numbers
    monkeypatch.setattr(ee_merger, "_gh", lambda path, jq, *, role, binding, **_kw: asked.append((path, role)) or [
        {"changed_files": 4, "additions": 7, "deletions": 1}])
    hub = provider.key_from_parts("octo", "site", "github", None)
    assert READ_COUNTS(hub, "storefront", 5) == {"changed_files": 4, "additions": 7, "deletions": 1}
    # no automation account on that host in this stand: the merger's, still never the person's
    assert asked[-1] == ("repos/octo/site/pulls/5", identity.MERGER)


def test_a_command_merger_falls_back_to_the_cached_merge_request(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    repo = Repo(Stand(tmp_path, monkeypatch), monkeypatch, step="command")
    pulls = [_pull(58, "Green", HEAD58), _pull(62, "Red", "c" * 40, checks="failure"),
             _pull(63, "Draft", "d" * 40, draft=True), _pull(64, "Other branch", "e" * 40, base="feature/x"),
             _pull(65, "Still running", "f" * 40, checks="running")]
    repo.cache([], pulls)
    ee_steps._append_run({"run_id": "r_1", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "ok", "summary": "!62: no human approval on the head commit"})  # its own words
    # the default branch is not known yet (no step ran since the upgrade): no row on a guess, and the list says so
    out, groups = repo.get()
    assert groups == {} and (out["stale"], out["stale_reason"]) == (True, "default_branch_unknown")
    wt = tmp_path / "wt"
    wt.mkdir()
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    out, groups = repo.get()
    assert [r["ref"]["number"] for r in groups["approve"]] == [58] and out["stale"] is False
    ee_needs_you.remember_approval("northwind", "storefront", 58, HEAD58, _root())
    assert repo.get()[1] == {}
    # on GitLab a row with no pipeline in it (no state, a tally of zeros) gives NO row: GitLab's
    # list may simply not say, also for a merge request whose pipeline runs or failed
    zeros = {"failure": 0, "running": 0, "success": 0, "other": 0}
    repo.cache([], [_pull(66, "No pipeline in the list row", "1" * 40, checks=None, checks_counts=zeros)])
    assert repo.get()[1] == {}


def test_without_notes_a_github_pull_request_with_no_checks_at_all_waits_for_the_person(gw, app_data):  # noqa: F811
    """GitHub's list row carries the head commit's check rollup (seen live): no state and
    a tally of zeros is "this repository has no checks"; no tally is "not read yet"."""
    key = provider.key_from_parts("octo", "shop", "github", "github.com")
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    zeros = {"failure": 0, "running": 0, "success": 0, "other": 0}

    def rows(pulls, **kw):
        found = ee_needs_you._approve_rows(key, root, pulls, {}, [], set(), None, "", kw.get("branch", "main"),
                                           False, "", None)
        return [r["ref"]["number"] for r in found]

    pulls = [_pull(66, "No checks at all", "1" * 40, checks=None, checks_counts=zeros),
             _pull(67, "Not read yet", "2" * 40, checks=None, checks_counts=None),
             _pull(68, "Empty tally", "3" * 40, checks=None, checks_counts={}),
             _pull(69, "Running", "4" * 40, checks="running"), _pull(70, "Red", "5" * 40, checks="failure"),
             _pull(71, "Green", "6" * 40), _pull(72, "Other branch", "7" * 40, checks=None, checks_counts=zeros, base="dev")]
    assert rows(pulls) == [66, 71]
    assert rows(pulls, branch=None) == []  # the default branch is not known: no row on a guess
    gitlab = provider.key_from_parts("northwind", "storefront", "gitlab", HOST)
    assert [r["ref"]["number"] for r in ee_needs_you._approve_rows(
        gitlab, _root(), pulls, {}, [], set(), None, "", "main", False, "", None)] == [71]


def test_the_old_sweep_shows_no_row_on_a_guess_and_records_the_default_branch(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    """A GitLab repository whose merging was turned on from the repository page has
    no merger step: the old sweep merges, and it leaves no notes. A merge request
    into ANOTHER branch must not be an Approve row there (an approval would land on
    the code host and never merge)."""
    repo = Repo(Stand(tmp_path, monkeypatch), monkeypatch, step=None)
    assert ee_steps.load_steps() == {} and ee_repo_state.merging_on(ee_creds.load_roles(), {}, "storefront")
    repo.cache([], [_pull(58, "Into main", HEAD58), _pull(64, "Into another branch", "e" * 40, base="feature/x")])
    out, groups = repo.get()
    assert groups == {} and out["counts"]["total"] == 0  # the sweep has not said which branch it merges into
    assert (out["stale"], out["stale_reason"]) == (True, "default_branch_unknown")  # never "nothing needs you"
    ee_needs_you.remember_default_branch("storefront", "main")  # what a sweep does (below)
    out, groups = repo.get()
    assert [r["ref"]["number"] for r in groups["approve"]] == [58] and out["stale"] is False and "stale_reason" not in out
    # what a step run found in factory.yml stays when the sweep writes the branch again
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "factory.yml").write_text(FACTORY)
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    ee_needs_you.remember_default_branch("storefront", "trunk")
    facts = ee_needs_you._facts("storefront")
    assert facts["default_branch"] == "trunk" and facts["tiers"]["design"] == ["tier:T3", "tier:T4"]
    assert repo.get()[1] == {}  # !58 goes into main, the default branch is trunk now


def test_a_real_old_sweep_keeps_the_default_branch(app_data, monkeypatch, tmp_path):  # noqa: F811
    from .test_ee_repo_state import Forge, _sweep
    from .test_merger import FakeGitLab
    from .test_merger import _roles as merger_roles

    merger_roles(monkeypatch, tmp_path, humans=False)
    monkeypatch.setattr(gitlab_client, "_glab_api", Forge([]))
    ee_repo_state.set_approvers("calc", {"humans": ["ee-operator"]})
    ee_repo_state.set_merger("calc", {"enabled": True})
    assert ee_needs_you._facts("calc") is None
    assert _sweep(monkeypatch, FakeGitLab([])) == []  # nothing approved, nothing merged
    assert ee_needs_you._facts("calc") == {"version": 1, "default_branch": "main", "tiers": None}

    def broken(*_a):
        raise RuntimeError("disk full")

    monkeypatch.setattr(ee_needs_you, "remember_default_branch", broken)
    assert _sweep(monkeypatch, FakeGitLab(["ee-operator"])) == ["merged ee/calc!1 (approved by ee-operator)"]  # still merges


def test_a_stale_or_missing_cache_says_so(repo, monkeypatch):
    repo.ran("")
    out = repo.get()[0]
    assert out["stale"] is False and "stale_reason" not in out
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + ee_needs_you.STALE_SECS + 5)
    out = repo.get()[0]
    assert out["stale"] is True and out["as_of"]  # "as of <time>" with a refresh, never the empty state
    assert out["stale_reason"] == "cache_old"
    monkeypatch.setattr(time, "time", real)
    store.issues_cache_path("northwind", "storefront", _root()).unlink()
    out = repo.get()[0]
    assert out["stale"] is True and out["as_of"] is None and out["stale_reason"] == "no_cache"


def test_text_from_the_forge_comes_back_as_plain_text(repo):
    markup = '<img src=x onerror=alert(1)> **bold** [a](javascript:x) `code`'
    repo.cache([_issue(131, "<b>Title</b>", "tier::2", NEEDS), _issue(132, "Long", "tier::1", NEEDS),
                _issue(133, "Passed over", "tier::1", NEEDS)], [])
    repo.item(BETA, 131, "awaiting-reply", why=markup + "\nsecond line")
    repo.item(BETA, 132, "awaiting-reply", why="x" * 500 + "\x00\x1b[31m")
    repo.skips["133"] = {"crew_id": "c_alpha", "reason": "Which\ttime zone?\r\nmore", "scope": "needs-decision"}
    a, b, c = repo.get()[1]["answer"]
    assert (a["title"], a["reason"]) == ("<b>Title</b>", markup)  # as text, unchanged; the client never renders it
    assert b["reason"] == "x" * (ee_needs_you.REASON_MAX - 1) + "…"  # no space to cut at
    assert (c["reason"], c["crew"]) == ("Which time zone?", ALPHA)  # the pass a crew recorded; no forge call


def test_a_crew_comment_s_header_and_status_line_are_not_the_question(repo):
    # Seen on the stand (#128): every row read 'Crew Andromeda asks: "👻 **Andromeda** · Kiro Crew Issue Radar"'.
    head = "👻 **Andromeda** · Kiro Crew Issue Radar"
    claim = (f"{head}\nawaiting-ci · !6 · updated 01:45 UTC\n\n<details><summary>progress</summary>\n\n"
             "- `01:02` claimed — read the issue\n- `01:40` opened MR !6\n\n</details>\n\n"
             "<!-- kirocrew-crew v=1 id=c_a phase=awaiting-ci pr=6 updated=2026-11-19T01:45:00Z -->")
    bodies = {
        141: claim.replace("<!--", "FACTORY_READ_TOKEN is not set: add that CI variable, then retry `factory-tier`.\n\n<!--"),
        142: claim,  # only its frame: the newest progress line
        143: head,   # nothing else said: the header stays
        144: f"Claim taken over by {head}\nLast updated 2026-11-17T09:00Z, no activity on the issue since.",
    }
    for n, body in bodies.items():
        store.write_issue_detail_cache("northwind", "storefront", n, {}, [{"kind": "comment", "actor": "ee-trg", "body": body}],
                                       root=_root())
    repo.cache([_issue(n, f"Issue {n}", NEEDS) for n in bodies], [])
    rows = {r["ref"]["number"]: r["reason"] for r in repo.get()[1]["answer"]}
    assert rows == {141: "FACTORY_READ_TOKEN is not set: add that CI variable, then retry `factory-tier`.",
                    142: "opened MR !6", 143: head,
                    144: "Last updated 2026-11-17T09:00Z, no activity on the issue since."}


def test_a_decision_for_a_person_is_a_fix_row_not_a_question(repo):
    # #48 item 3: "FACTORY_READ_TOKEN is not set ... Decision for a person: add that variable" was
    # listed as "asked you a question" with "Answer". There is nothing to answer.
    body = ("👻 **Andromeda** · Kiro Crew Issue Radar\nFACTORY_READ_TOKEN is not set, so `factory-tier` fails.\n\n"
            "Decision for a person: add the CI variable FACTORY_READ_TOKEN\n\n<!-- kirocrew-crew v=1 -->")
    store.write_issue_detail_cache("northwind", "storefront", 145, {}, [{"kind": "comment", "actor": "ee-trg", "body": body}],
                                   root=_root())
    repo.item(BETA, 146, "awaiting-reply", why="Decision for a person: give the runner the tag size:large")
    repo.cache([_issue(145, "Tier job red", NEEDS), _issue(146, "No runner", NEEDS), _issue(147, "A question", NEEDS)], [])
    repo.item(BETA, 147, "awaiting-reply", why="UTF-8 with a byte order mark, or without?")
    out, groups = repo.get()
    fix = {r["ref"]["number"]: (r["kind"], r["reason"], r["fix"], r["action"]["type"]) for r in groups["fix"]}
    assert fix == {145: ("fix", "add the CI variable FACTORY_READ_TOKEN", {"kind": "decision"}, "fix"),
                   146: ("fix", "give the runner the tag size:large", {"kind": "decision"}, "fix")}
    assert [r["ref"]["number"] for r in groups["answer"]] == [147]
    assert out["counts"]["fix"] == 2 and out["counts"]["issues"] == 1


def test_a_route_label_the_forge_refused_is_a_fix_row_at_once(repo):
    # #439: the walk keeps the forge's answer in route-problems.json; the row comes with it.
    repo.cache([_issue(148, "Writer", NEEDS)], [])
    store.write_route_problems("northwind", "storefront", {148: "HTTP 403: 403 Forbidden"}, root=_root())
    out, groups = repo.get()
    [row] = [r for r in groups["fix"] if r["fix"]["kind"] == "route_labels"]
    assert row["ref"] == {"type": "issue", "number": 148} and row["title"] == "Writer"
    assert row["reason"] == "cannot write the route's labels: HTTP 403: 403 Forbidden"
    assert row["action"]["type"] == "fix" and out["counts"]["fix"] >= 1
    store.write_route_problems("northwind", "storefront", {}, root=_root())
    assert not [r for r in repo.get()[1].get("fix", []) if r["fix"]["kind"] == "route_labels"]


def test_a_long_reason_is_cut_at_a_space_and_says_so(repo):
    # Seen on the stand (#123): "... (config.py:45, mcp/server.py:35); only RE", and the card then
    # added ", so the triager left it for a person."
    line = ("Docs clarification request. README already documents MCP on the admin app port "
            "(README.md:11-13, :52) and code matches (config.py:45, mcp/server.py:35); only README "
            "wording is unclear.")
    repo.cache([_issue(140, "Which port", NEEDS)], [])
    repo.skips["140"] = {"crew_id": "c_alpha", "reason": line, "scope": "needs-decision"}
    [row] = repo.get()[1]["answer"]
    assert len(row["reason"]) <= ee_needs_you.REASON_MAX
    assert row["reason"].endswith("; only…") and line.startswith(row["reason"][:-1])


def test_the_summary_the_tiers_and_the_address_are_cleaned_like_the_other_texts(repo):
    from kirocrew_ee.issue_radar.backend.http_routes import ai

    crew_store.crews_dir("northwind", "storefront", _root())
    odd = "tier::1\x1b[31m\nsecond line"
    crew_store.write_settings("northwind", "storefront", {"tiers": {"auto": [odd, "t" * 300], "design": ["big"]}}, _root())
    repo.cache([_issue(129, "Footer", odd), _issue(7, "Large", "big")],
               [_pull(58, "Footer", HEAD58, body="Closes #129", changed_files=1, additions=1, deletions=0),
                _pull(59, "Elsewhere", HEAD61, url="https://evil.example/x", changed_files=1, additions=1, deletions=0),
                _pull(60, "Script", "c" * 40, url="javascript:alert(1)", changed_files=1, additions=1, deletions=0),
                _pull(66, "Plain http", "d" * 40, url=f"http://{HOST}/northwind/storefront/-/merge_requests/66",
                      changed_files=1, additions=1, deletions=0)])
    repo.ran("; ".join(f"!{n}: {WAITS}" for n in (58, 59, 60, 66)))
    detail = {"number": 58, "head_sha": HEAD58}
    store.write_pr_detail_cache("northwind", "storefront", 58, detail, [], [], root=_root())
    store.write_pr_ai_cache("northwind", "storefront", 58, {
        "summary": "Adds a footer.\n\n<script>x</script>\x00\x07 " + "y" * 900,
        "fingerprint": ai._pr_ai_fingerprint(detail, [], [])}, root=_root())
    out, groups = repo.get()
    a, b, c, d = groups["approve"]
    assert a["approve"]["summary"].startswith("Adds a footer. <script>x</script> yyy")  # text, on one line, cut
    assert len(a["approve"]["summary"]) == ee_needs_you.SUMMARY_MAX and "\x00" not in a["approve"]["summary"]
    assert a["approve"]["tier"] == "tier::1 [31m" and out["tiers"]["auto"] == ["tier::1 [31m"]  # the long one is no label
    assert a["approve"]["url"] == f"https://{HOST}/northwind/storefront/-/merge_requests/58"
    assert [r["approve"]["url"] for r in (b, c, d)] == ["", "", ""]  # only https on the repository's own host
    assert groups["design"][0]["tier"] == "big"


def test_a_github_repository_reads_pull_requests_in_a_stopped_row(monkeypatch):
    hub = provider.key_from_parts("octo", "site", "github", None)
    line = {"key": "merging", "state": "bad", "code": "merger_no_credential", "detail": "On, but the merger has no account."}
    monkeypatch.setattr(ee_repo_state, "repos_state", lambda: {"repos": [
        {"host": hub.host, "owner": "octo", "repo": "site", "items": [line]}]})
    (row,) = ee_needs_you._stopped(hub, [], None, False, None, None, ee_needs_you._repo_state(hub))
    assert row["stopped"]["consequence"] == "Approved pull requests are not merged until it is repaired"


def test_the_route_is_for_the_owner_only_and_for_a_connected_repository(repo, gw):  # noqa: F811
    @web.middleware
    async def agent(request, handler):
        if request.headers.get("X-Test-Caller") == "agent":
            request["kirocrew_agent_session"] = "s1"
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[_auth, agent])
        app["state"] = type("S", (), {"owner_id": OWNER})()
        ee_needs_you.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            async def call(query, caller="owner"):
                resp = await client.get(f"{BASE}/needs-you{query}", headers={"X-Test-Caller": caller})
                text = await resp.text()
                assert not [s for s in ("tok-", *SECRETS) if s in text]
                return resp.status, json.loads(text)

            q = f"?owner=northwind&repo=storefront&provider=gitlab&host={HOST}"
            for caller in ("crew", "agent", "someone-else", "app"):
                assert (await call(q, caller))[0] == 403
            assert await call("") == (400, {"error": "bad_request", "message": "owner and repo are required"})
            assert (await call(q))[1]["error"] == "repo_not_connected"  # 404: not connected on this gateway
            gw.connected.add((HOST, "northwind", "storefront"))
            assert (await call(q.replace("storefront", "other")))[0] == 404
            return await call(q)

    status, out = asyncio.run(main())
    assert status == 200 and out["counts"]["total"] == 0 and out["groups"] == []
    assert (ee_needs_you.ROUTES[0][:3]) == ("GET", "/needs-you", "needs_you")


def test_it_reads_local_files_only(repo, monkeypatch):
    _view_1(repo)
    _view_13(repo, monkeypatch)

    def no(*_a, **_kw):
        raise AssertionError("GET /needs-you must not call a forge, read a secret or start a program")

    for target, name in ((socket.socket, "connect"), (socket, "create_connection"), (subprocess, "Popen"),
                         (subprocess, "run"), (ee_setup_routes, "_http_get"), (gitlab_client, "_glab_api"),
                         (ee_creds, "token"), (ee_needs_you, "_read_counts")):
        monkeypatch.setattr(target, name, no)
    # views 1 and 13 as they are once the rows' reviews and screenshots were read (kept): nothing more is asked
    ee_needs_you.needs_you(KEY)
    monkeypatch.setattr(ee_needs_you, "_read_evidence", no)
    out = ee_needs_you.needs_you(KEY)
    assert out["counts"]["total"] and not [s for s in ("tok-", *SECRETS) if s in json.dumps(out)]


def test_reading_makes_no_crew_directory_and_reads_the_real_crew_store(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    stand = Stand(tmp_path, monkeypatch)
    _storefront(stand)
    # a triager step labels the issues, so triage being on is no "Needs you" row here (#711)
    ee_steps.put_step("storefront", "triager", {"kind": "command", "run": ["/bin/sh", "step.sh"],
                                                "every_secs": 60, "timeout_secs": 30})
    path = crew_store._crews_path("northwind", "storefront", _root())
    assert ee_needs_you.needs_you(KEY)["groups"] == [] and not path.exists()
    beta = crew_store.create_crew("northwind", "storefront", {"name": "Beta"}, _root())["id"]
    gone = crew_store.create_crew("northwind", "storefront", {"name": "Gone"}, _root())["id"]
    crew_store.retire_crew("northwind", "storefront", gone, _root())
    crew_store.set_crew_paused("northwind", "storefront", beta, True, ee_triage.PAUSE_PREFIX + "file_missing: gone", _root())
    crew_store.write_settings("northwind", "storefront", {"needs_human_label": "needs: maintainer"}, _root())
    store.write_issues_cache("northwind", "storefront", [_issue(5, "Which one?", "tier::1", "Needs: Maintainer"),
                                                           _issue(6, "Old label", "tier::1", NEEDS)], root=_root())
    out = ee_needs_you.needs_you(KEY)
    assert [(g["key"], [r["ref"] and r["ref"]["number"] for r in g["rows"]]) for g in out["groups"]] == [
        ("stopped", [None]), ("answer", [5])]  # the repository's own label, whatever its case
    assert out["groups"][0]["rows"][0]["crew"] == {"id": beta, "name": "Beta"} and out["headline"] == "crews_stopped"
    crew_store.retire_crew("northwind", "storefront", beta, _root())  # no crew left: the label setting still holds
    assert [g["key"] for g in ee_needs_you.needs_you(KEY)["groups"]] == ["answer"]


# ---------------------------------------------------------------- #711: set to merge or triage, and nothing does

ROLE_IDLE_FIXTURE = (__import__("pathlib").Path(ee_needs_you.__file__).resolve().parents[4]
                     / "ui" / "tests-ee" / "roleIdleFixtures.ts")


def role_idle_answer(tmp_path, monkeypatch) -> dict:
    """The answer of ``GET /needs-you`` for northwind/storefront with "Merges here" and "Triages
    here" on, a merger step and the shims down, and no triage crew: the UI test of the two rows and
    their screenshot read this, as ``NEEDS_YOU_ROLE_IDLE`` of ``ui/tests-ee/roleIdleFixtures.ts``."""
    stand = Stand(tmp_path, monkeypatch)
    _storefront(stand)
    ee_steps.put_step("storefront", "merger", {"kind": "builtin", "rules_file": "factory.yml",
                                               "every_secs": 60, "timeout_secs": 30})
    monkeypatch.setattr(ee_gateway, "_shims_down", lambda: True)
    store.write_issues_cache("northwind", "storefront", [], root=_root())
    ee_needs_you.remember_default_branch("storefront", "main")  # what a sweep does
    out = ee_needs_you.needs_you(KEY)
    return {**out, "as_of": "2026-12-11T21:50:00Z"}  # the cache's own time: written now, so fixed here


def test_merging_and_triage_on_and_idle_are_two_rows_and_the_fixture_is_the_answer(gw, app_data, tmp_path,  # noqa: F811
                                                                                     monkeypatch):
    out = json.loads(json.dumps(role_idle_answer(tmp_path, monkeypatch)))
    (stopped,) = out["groups"]
    assert [(r["kind"], r["stopped"]["code"]) for r in stopped["rows"]] == [
        ("role_idle", "merging_shims_down"), ("role_idle", "triage_no_crew")]
    assert out["headline"] == "merging_stopped" and not out["stale"]
    written = ROLE_IDLE_FIXTURE.read_text().split("export const NEEDS_YOU_ROLE_IDLE = ", 1)[1]
    assert out == json.loads(written), "run role_idle_answer() again and write its answer into " + str(ROLE_IDLE_FIXTURE)


# ---------------------------------------------------------------- the tiers


FACTORY = """
tiers:
  T1: {title: Fix, label: "tier:T1", automerge: true}
  T2: {title: Addition, label: "tier:T2", automerge: false}
  T3: {title: Behaviour change, label: "tier:T3", automerge: false, needs_start: contracts}
  T4: {title: New concept, label: "tier:T4", needs_start: contracts}
"""


def test_the_tiers_come_from_factory_yml_then_the_setting_then_the_built_in_names(repo, tmp_path):
    assert ee_needs_you.tiers_for(KEY) == {**ee_needs_you.DEFAULT_TIERS, "part": None}
    store.write_labels_cache("northwind", "storefront", [{"name": "tier::1"}, {"name": "bug"}], root=_root())
    assert ee_needs_you.tiers_for(KEY)["part"] == "tier::1"  # the highest auto label the repository has
    crew_store.crews_dir("northwind", "storefront", _root())
    saved = crew_store.write_settings("northwind", "storefront", {"tiers": {
        "auto": ["size: small", 7, "size: small"], "design": ["size: large"], "part": "size: small", "x": 1}}, _root())
    assert saved["tiers"] == {"auto": ["size: small"], "design": ["size: large"], "part": "size: small"}
    assert crew_store.write_settings("northwind", "storefront", {"tiers": "no"}, _root())["tiers"] == saved["tiers"]
    assert ee_needs_you.tiers_for(KEY) == saved["tiers"]
    repo.cache([_issue(1, "Large", "Size: Large"), _issue(2, "Small", "size: small", NEEDS), _issue(3, "Old", "tier::3")], [])
    assert [(k, [r["ref"]["number"] for r in rows]) for k, rows in repo.get()[1].items()] == [
        ("answer", [2]), ("design", [1])]

    # factory.yml at the head of the default branch, as a step run sees it, wins
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "factory.yml").write_text(FACTORY)
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    facts = ee_needs_you._facts_path("storefront")
    assert oct(facts.stat().st_mode & 0o777) == "0o600"
    assert ee_needs_you.tiers_for(KEY) == {"auto": ["tier:T1", "tier:T2"], "design": ["tier:T3", "tier:T4"],
                                           "part": "tier:T2"}  # never a tier merged without a person
    stamp = facts.stat().st_mtime_ns
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert facts.stat().st_mtime_ns == stamp  # a run a minute writes nothing while nothing changed
    # a file that is not a mapping of tiers, or a symlink out of the checkout, names no tiers
    (wt / "factory.yml").write_text("tiers: [a, b]\n")
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.tiers_for(KEY) == saved["tiers"]
    (wt / "factory.yml").unlink()
    (tmp_path / "outside.yml").write_text(FACTORY)
    os.symlink(tmp_path / "outside.yml", wt / "factory.yml")
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.tiers_for(KEY) == saved["tiers"]
    ee_needs_you.remember_repo_facts("storefront", "main", tmp_path / "missing")  # never raises
    assert ee_needs_you.factory_tiers("tiers: {T1: {label: 'a', automerge: true}}") == {
        "auto": ["a"], "design": [], "part": "a"}  # #165: a tier that merges alone may build a step
    assert ee_needs_you.factory_tiers(": : :") is None and ee_needs_you.factory_tiers("tiers: {}") is None


#: The tiers of the factory.yml the factory installer writes (seen on a GitHub repository): no
#: ``label:``, so the keys are the labels (T1..T4); every tier waits for an approval; T3 is the
#: first tier that starts from a design, and T4 above it does too without saying ``needs_start``.
INSTALLER_FACTORY = """\
version: 1
forge: {kind: github, project: octo/shop}
humans: [octo-owner]
scope: {mode: full, label: factory}
tiers:
  T1: {title: Fix, checks: [check, e2e], automerge: false}
  T2: {title: Addition, checks: [check, e2e], automerge: false}
  T3: {title: Behaviour change, checks: [check, e2e], automerge: false, needs_start: contracts, design: short}
  T4: {title: New concept, checks: [check, e2e], automerge: false, design: full}
"""


def test_a_factory_yml_without_labels_names_its_tiers_by_their_keys_as_the_factory_reads_it(repo, tmp_path):
    """Seen live on GitHub: an issue labelled T3 had no "Design in chat" and no Design row, because
    only tiers with a ``label:`` were read and the built-in names (tier::3, tier:T3) stood in."""
    from kirocrew_ee.issue_radar.backend import ee_design

    want = {"auto": ["T1", "T2"], "design": ["T3", "T4"], "part": "T2"}
    assert ee_needs_you.factory_tiers(INSTALLER_FACTORY) == want
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "factory.yml").write_text(INSTALLER_FACTORY)
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.tiers_for(KEY) == want  # what "Set the tier" offers
    assert ee_design.design_tiers(KEY) == ("T3", "T4")  # where "Design in chat" is offered
    repo.cache([_issue(8, "A small option", "T2"), _issue(9, "Sort by speed", "T3"), _issue(10, "A new concept", "t4"),
                _issue(11, "The old name", "tier::3")], [])
    out, groups = repo.get()
    assert [(r["ref"]["number"], r["tier"]) for r in groups["design"]] == [(9, "T3"), (10, "t4")]
    assert out["tiers"] == want
    # the factory's rule, case by case: a label wins over the key; an empty tier is its key; every tier
    # from the first needs_start up starts from a design; the part is the highest tier below the design tiers, merged alone or not (#165)
    read = ee_needs_you.factory_tiers
    assert read("tiers:\n  low: {label: 'size: s', automerge: yes}\n  mid:\n  high: {needs_start: x}\n  top: {label: big}\n") == {
        "auto": ["size: s", "mid"], "design": ["high", "big"], "part": "mid"}
    assert read("tiers: {1: {}, 2: {automerge: 1}}") == {"auto": ["1", "2"], "design": [], "part": "2"}
    assert read("tiers: {T1: [], T2: ''}") == {"auto": ["T1", "T2"], "design": [], "part": "T2"}  # empty tiers
    # a file the factory refuses names no tiers: a tier that is no mapping, two tiers with one label,
    # a label that is not one plain value
    for bad in ("tiers: {T1: 5, T2: {}}", "tiers: {T1: {label: x}, T2: {label: x, needs_start: s}}",
                "tiers: {T1: {}, T2: {label: T1}}", "tiers: {T1: {label: [a, b]}}"):
        assert read(bad) is None, bad
    assert read("scope: {label: factory}\ntiers: {T1: {}}")["auto"] == ["T1"]  # the scope's label is no tier


def test_the_step_runner_keeps_the_repository_facts():
    """One call in ``ee_steps.run_step``, right after the checkout is verified."""
    import inspect

    source = inspect.getsource(ee_steps.run_step)
    assert '_keep_repo_facts(binding, ctx["default_branch"], wt)' in source
    assert source.index("wt = _prepare(ctx, fetch_token)") < source.index("_keep_repo_facts(")


def test_the_scope_label_of_factory_yml_is_kept_and_survives_a_sweep(app_data, tmp_path):  # noqa: F811
    """#167: the "Design ready" card names the label a design's steps also get."""
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "factory.yml").write_text("tiers:\n  T1: {label: 'tier::1'}\n  T3: {label: 'tier::3', needs_start: true}\n"
                                    "scope:\n  mode: own\n  label: factory\n", encoding="utf-8")
    ee_steps._keep_repo_facts("storefront", "main", wt)
    assert ee_needs_you.scope_label("storefront") == "factory"
    ee_needs_you.remember_default_branch("storefront", "main")  # the old sweep keeps it
    assert ee_needs_you.scope_label("storefront") == "factory"
    (wt / "factory.yml").write_text("scope:\n  mode: full\n  label: factory\n", encoding="utf-8")
    ee_steps._keep_repo_facts("storefront", "main", wt)
    assert ee_needs_you.scope_label("storefront") is None and ee_needs_you.scope_label(None) is None


def test_keeping_the_facts_never_fails_a_run(app_data, tmp_path, monkeypatch):  # noqa: F811
    wt = tmp_path / "wt"
    wt.mkdir()
    ee_steps._keep_repo_facts("storefront", "main", wt)
    assert ee_needs_you._facts("storefront") == {"version": 1, "default_branch": "main", "tiers": None, "decides": None,
                                                 "scope": None, "gates": False,
                                                 "factory": {"config": "absent", "merger": "absent", "layout": None,
                                                             "layout_why": "", "source": False,
                                                             "knows_route_lock": False, "triage_prompt": False,
                                                             # #579: no copy here, so no record of one
                                                             "copy": {"record": "absent", "tag": None}}}

    def broken(*_a):
        raise RuntimeError("disk full")

    monkeypatch.setattr(ee_needs_you, "remember_repo_facts", broken)
    ee_steps._keep_repo_facts("storefront", "develop", wt)  # logged, not raised


def test_a_step_run_keeps_whether_the_factory_is_on_the_default_branch(app_data, tmp_path):  # noqa: F811
    assert ee_needs_you.factory_files("storefront") is None and ee_needs_you.factory_files(None) is None  # no run yet
    wt = tmp_path / "wt"
    (wt / "factory").mkdir(parents=True)
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.factory_files("storefront") == {"config": "absent", "merger": "absent"}
    (wt / "factory.yml").write_text("tiers:\n  one: {label: 'tier::1'}\n")
    (wt / "factory" / "factory-merger.py").write_text("print('merger')\n")
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.factory_files("storefront") == {"config": "ok", "merger": "ok"}
    # the old sweep keeps the branch's name and leaves what a run found
    ee_needs_you.remember_default_branch("storefront", "develop")
    assert ee_needs_you._facts("storefront")["default_branch"] == "develop"
    assert ee_needs_you.factory_files("storefront") == {"config": "ok", "merger": "ok"}
    # there, but not usable: not a mapping, not UTF-8, too large, a link. Never "absent".
    (wt / "factory" / "factory-merger.py").unlink()
    (wt / "factory" / "factory-merger.py").symlink_to(wt / "factory.yml")
    for odd in (b"- just\n- a list\n", b"tiers: [\n", b"\xff\xfe\x00", b"a: 1\n#" + b"x" * ee_needs_you.FACTORY_MAX_BYTES):
        (wt / "factory.yml").write_bytes(odd)
        ee_needs_you.remember_repo_facts("storefront", "main", wt)
        assert ee_needs_you.factory_files("storefront") == {"config": "unreadable", "merger": "unreadable"}, odd[:12]
    # a record from before this was kept, or of another shape, says nothing
    for old in ({}, {"factory": {"config": True, "merger": True}}, {"factory": "yes"}):
        ee_needs_you._keep_facts("storefront", {"version": 1, "default_branch": "main", "tiers": None, **old})
        assert ee_needs_you.factory_files("storefront") is None


# ------------------------------------------------- the person's own approval


def test_only_the_persons_own_approval_is_noted(gw, app_data):  # noqa: F811
    seen: list[dict] = []

    async def review(request):
        body = await request.json()
        seen.append(body)
        return web.json_response({"ok": True}, status=409 if body.get("number") == 9 else 200)

    async def main():
        app = web.Application(middlewares=[_auth])
        app.router.add_post("/review", ee_needs_you.noting_approval(review))
        async with TestClient(TestServer(app)) as client:
            async def post(caller="owner", **body):
                doc = {"owner": "northwind", "repo": "storefront", "provider": "gitlab", "host": HOST,
                       "event": "approve", "head_sha": HEAD58, **body}
                resp = await client.post("/review", json=doc, headers={"X-Test-Caller": caller})
                return resp.status, await resp.json()

            assert await post(number=1) == (200, {"ok": True})  # the handler's answer, unchanged
            assert (await post("crew", number=2))[0] == 200  # a crew's approval is not the person's
            assert (await post(number=3, event="comment"))[0] == 200
            assert (await post(number=9))[0] == 409  # refused (a moved head): nothing to note
            assert (await post(number=4, head_sha="not-a-sha"))[0] == 200
            assert (await post(number=True))[0] == 200
            assert (await post(number=5, event="APPROVE", head_sha=HEAD61))[0] == 200

    asyncio.run(main())
    assert len(seen) == 7
    noted = ee_needs_you._approved("northwind", "storefront", _root())
    assert {k: v["head"] for k, v in noted.items()} == {"1": HEAD58, "5": HEAD61}
    assert all(v["at"].endswith("Z") for v in noted.values())
    path = ee_needs_you._approved_path("northwind", "storefront", _root())
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    for n in range(10, 10 + ee_needs_you.APPROVED_KEPT + 5):
        ee_needs_you.remember_approval("northwind", "storefront", n, HEAD58, _root())
    kept = ee_needs_you._approved("northwind", "storefront", _root())
    assert len(kept) == ee_needs_you.APPROVED_KEPT and "1" not in kept  # bounded: the oldest go first


def test_the_review_route_is_registered_with_the_note():
    import inspect

    from kirocrew_ee.issue_radar.backend import routes

    source = inspect.getsource(routes.register_routes)
    assert "ee_needs_you.noting_approval(_handle_pull_review)" in source
    assert "ee_needs_you.register_routes(app)" in source

# ---------------- review checks and screenshots on an Approve row (task N4)

MR58 = f"https://{HOST}/northwind/storefront/-/merge_requests/58"
JOB = f"https://{HOST}/northwind/storefront/-/jobs"
GENERAL = {"by": "ai-review-sonnet", "state": "success", "url": f"{JOB}/901", "note": ""}
SECURITY = {"by": "ai-review-security-sonnet", "state": "success", "url": f"{JOB}/902", "note": ""}


def _cards(repo):
    return {r["ref"]["number"]: {k: v for k, v in r["approve"].items()
                                 if k in ("reviews", "screenshots", "screenshot_urls", "evidence_error")}
            for r in repo.get()[1]["approve"]}


def test_view_1_with_review_verdicts_and_screenshots(repo):
    """The V1 fixture "the same two cards with review verdicts and screenshots":
    "General review: approve · Security review: approve · Screenshots (2)"."""
    _view_1(repo)
    shots = [f"https://{HOST}/northwind/storefront/uploads/aa/before.png", f"https://{HOST}/northwind/storefront/uploads/bb/after.png"]
    repo.evidence[58] = {"reviews": [GENERAL, SECURITY], "shot_count": 2, "shots": shots}
    repo.evidence[61] = {"reviews": [GENERAL, {**SECURITY, "state": "failed", "note": "blocked by 1 finding"}],
                         "shot_count": 0, "shots": []}
    cards = _cards(repo)
    assert cards[58] == {
        "reviews": [{"name": "general", "by": "ai-review-sonnet", "verdict": "approve", "note": "", "url": f"{JOB}/901"},
                    {"name": "security", "by": "ai-review-security-sonnet", "verdict": "approve", "note": "",
                     "url": f"{JOB}/902"}],
        "screenshots": 2, "screenshot_urls": shots}
    assert [(r["name"], r["verdict"], r["note"]) for r in cards[61]["reviews"]] == [
        ("general", "approve", ""), ("security", "reject", "blocked by 1 finding")]
    assert (cards[61]["screenshots"], cards[61]["screenshot_urls"]) == (0, [])
    assert repo.evidence_reads == [(58, HEAD58), (61, HEAD61)]
    for _poll in range(3):  # kept: a poll asks the forge nothing
        assert _cards(repo) == cards
    assert repo.evidence_reads == [(58, HEAD58), (61, HEAD61)]


def test_what_is_not_known_is_null_with_a_code_never_a_guess(repo, monkeypatch):
    repo.cache([], [_pull(58, "Footer", HEAD58, changed_files=1, additions=1, deletions=0),
                    _pull(61, "Webhooks", HEAD61, changed_files=1, additions=1, deletions=0),
                    _pull(62, "Moved", "c" * 40, changed_files=1, additions=1, deletions=0)])
    repo.ran(f"!58: {WAITS}; !61: {WAITS}; !62: {WAITS}")
    repo.evidence[58] = ProviderCliError("glab api failed: 502 glpat-op-0001")
    repo.evidence[61] = ee_creds.CredentialError("credential_not_found", "no account")
    repo.evidence[62] = ee_needs_you._NotKnown("head_moved")
    unknown = {"reviews": None, "screenshots": None, "screenshot_urls": None}
    assert _cards(repo) == {58: {**unknown, "evidence_error": "forge_error"},
                            61: {**unknown, "evidence_error": "credential_not_found"},
                            62: {**unknown, "evidence_error": "head_moved"}}
    assert _cards(repo)[58]["evidence_error"] == "forge_error" and len(repo.evidence_reads) == 3  # the failure is kept
    path = ee_needs_you._counts_path("northwind", "storefront", _root())
    assert "glpat" not in path.read_text() and repo.diff_reads == []  # the list row had the numbers: no counts read
    # a repository with no check named "...review..." and no image has none: a fact, not a failure
    repo.evidence[58] = {"reviews": [], "shot_count": 0, "shots": []}
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + ee_needs_you.COUNTS_RETRY_SECS + 1)
    assert _cards(repo)[58] == {"reviews": [], "screenshots": 0, "screenshot_urls": []}
    monkeypatch.setattr(time, "time", real)
    # a new head is read again
    repo.cache([], [_pull(58, "Footer", "9" * 40, changed_files=1, additions=1, deletions=0)])
    repo.evidence[58] = {"reviews": [GENERAL], "shot_count": 1, "shots": [f"https://{HOST}/x.png"]}
    assert _cards(repo)[58]["screenshots"] == 1 and repo.evidence_reads[-1] == (58, "9" * 40)
    assert set(json.loads(path.read_text())) == {"version", "counts", "evidence"}
    assert list(json.loads(path.read_text())["evidence"]) == ["58"]  # !61 and !62 are no rows any more


def test_a_kept_review_or_address_is_cleaned_again_when_it_is_shown(repo):
    repo.cache([], [_pull(58, "Footer", HEAD58, changed_files=1, additions=1, deletions=0)])
    repo.ran(f"!58: {WAITS}")
    path = ee_needs_you._counts_path("northwind", "storefront", _root())
    _cards(repo)  # read once; what is kept is then replaced by what a damaged or older file could hold
    entry = json.loads(path.read_text())["evidence"]["58"]
    path.write_text(json.dumps({"version": 1, "evidence": {"58": {**entry, "shot_count": 4, "reviews": [
        {"by": "ai-review\x1b[31m\nsecond", "state": "success", "url": "javascript:alert(1)", "note": "<b>ok</b>\nmore"},
        {"by": "Security-Review", "state": "pending", "url": f"http://{HOST}/j/1", "note": 7},
        {"by": "docs-review", "state": "neutral", "url": "https://ci.example.com/run/3"},
        {"by": "", "state": "success"}, {"by": "x-review", "state": "passed"}, {"state": "success"}],
        "shots": ["https://a.example/1.png", "http://a.example/2.png", "javascript:x", "https://a b/3.png", "data:image/png;base64,AA"]}}}))
    card = _cards(repo)[58]
    assert card["reviews"] == [
        {"name": "general", "by": "ai-review [31m", "verdict": "approve", "note": "<b>ok</b>", "url": ""},
        {"name": "security", "by": "Security-Review", "verdict": None, "code": "running", "note": "7", "url": ""},
        {"name": "general", "by": "docs-review", "verdict": None, "code": "not_run", "note": "",
         "url": "https://ci.example.com/run/3"}]
    assert (card["screenshots"], card["screenshot_urls"]) == (4, ["https://a.example/1.png"])  # only plain https links
    assert len(repo.evidence_reads) == 1
    for bad in ({"head": HEAD58, "at": 1.0, "reviews": "x", "shots": [], "shot_count": 0},
                {"head": HEAD58, "at": 1.0, "reviews": [], "shots": [1], "shot_count": 1},
                {"head": HEAD58, "at": 1.0, "reviews": [[]], "shots": [], "shot_count": 0},
                {"head": HEAD58, "at": 1.0, "reviews": [], "shots": []},
                {"head": HEAD58, "at": 1.0, "reviews": [], "shots": [], "shot_count": "two"}, "text"):
        path.write_text(json.dumps({"version": 1, "evidence": {"58": bad}}))  # not ours: read again, never an error
        assert _cards(repo)[58] == {"reviews": [], "screenshots": 0, "screenshot_urls": []}


def test_reviews_are_the_head_commits_review_checks_and_screenshots_the_images_gitlab(repo, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_merger, identity

    ee_merger.record_ref_logins(HOST, {"crew-alpha": "ee-crew-alpha"})
    asked: list[tuple] = []
    answers = {
        "merge_requests/58": {"sha": HEAD58, "head_pipeline": {"id": 77, "sha": HEAD58}, "description":
                              "Closes #129\n\n![before](/uploads/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/before.png)\n<img alt='x' src=\"https://cdn.example/after.png\">"},
        "pipelines/77/jobs?per_page=100": [
            {"id": 1, "name": "ai-review-sonnet", "status": "failed", "web_url": f"{JOB}/1"},
            {"id": 9, "name": "ai-review-sonnet", "status": "success", "web_url": f"{JOB}/9"},  # the retry: the latest counts
            {"id": 2, "name": "review-comment-sonnet", "status": "success", "web_url": f"{JOB}/2"},  # only posts a comment
            {"id": 3, "name": "check", "status": "success", "web_url": f"{JOB}/3"},
            {"id": 4, "name": "AI-Review-Security-opus", "status": "failed", "allow_failure": True, "web_url": f"{JOB}/4"},
            {"id": 5, "name": "design-review", "status": "manual", "web_url": f"{JOB}/5"},
            {"id": 6, "name": "review", "status": "success"}, {"id": 7, "name": "stop_review", "status": "manual"},
            {"id": 8, "name": "deploy-preview", "status": "success"}, {"id": 10, "name": "review:deploy", "status": "success"},
            {"id": "x", "name": "odd-review", "status": "canceled"}, "junk"],
        f"commits/{HEAD58}/statuses?per_page=100": [
            {"id": 20, "name": "ai-review-sonnet", "status": "failed", "author": {"username": "someone"}},  # the job stands
            {"id": 21, "name": "security-review", "status": "success", "author": {"username": "EE-Crew-Alpha"},
             "target_url": "https://evil.example/ok"},  # posted by a crew's own account: not a review
            {"id": 22, "name": "ci/sonar-review", "status": "running", "author": {"username": "sonar"},
             "target_url": "https://sonar.example/p/1", "description": "Quality gate\nrunning"}],
        "merge_requests/58/notes?per_page=100&sort=desc&order_by=created_at": [
            {"body": "after the fix: ![after](https://gitlab.stand.test/northwind/storefront/uploads/cccccccccccccccccccccccccccccccc/after2.png)"},
            {"body": "![x](http://plain.example/x.png) and ![y](javascript:alert(1)) ![t](/uploads/../../admin/x.png)"
                     " ![u](https://user:pw@evil.example/a.png) ![q](https://ok.example/a\"b.png)"},
            {"body": "added 1 commit ![z](/uploads/zz/z.png)", "system": True}, "junk"]}

    def api(path, host, *, role, binding, paginate=False, **_kw):
        asked.append((role, binding, host, paginate))
        return next(v for k, v in answers.items() if path.endswith(k))

    monkeypatch.setattr(ee_merger, "_api", api)
    out = READ_EVIDENCE(KEY, "storefront", 58, HEAD58)
    # the ones that did not pass first: a failed review is a failed review also when the job may fail
    assert out["reviews"] == [
        {"by": "AI-Review-Security-opus", "state": "failed", "url": f"{JOB}/4", "note": ""},
        {"by": "ci/sonar-review", "state": "pending", "url": "https://sonar.example/p/1", "note": "Quality gate"},
        {"by": "design-review", "state": "neutral", "url": f"{JOB}/5", "note": ""},
        {"by": "odd-review", "state": "neutral", "url": "", "note": ""},
        {"by": "ai-review-sonnet", "state": "success", "url": f"{JOB}/9", "note": ""}]
    assert out["shot_count"] == 8 and out["shots"] == [  # five unusable addresses are counted, not linked
        f"https://{HOST}/northwind/storefront/uploads/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/before.png", "https://cdn.example/after.png",
        "https://gitlab.stand.test/northwind/storefront/uploads/cccccccccccccccccccccccccccccccc/after2.png"]
    # the merge request, its jobs (all pages), its statuses (all pages), its newest hundred comments
    assert asked == [(identity.AUTOMATION, "storefront", HOST, False), (identity.AUTOMATION, "storefront", HOST, True),
                     (identity.AUTOMATION, "storefront", HOST, True), (identity.AUTOMATION, "storefront", HOST, False)]
    # as the row shows them
    assert [(r["name"], r["by"], r["verdict"], r.get("code")) for r in map(ee_needs_you._review, out["reviews"])] == [
        ("security", "AI-Review-Security-opus", "reject", None), ("general", "ci/sonar-review", None, "running"),
        ("general", "design-review", None, "not_run"), ("general", "odd-review", None, "not_run"),
        ("general", "ai-review-sonnet", "approve", None)]
    # the head on the forge is not the row's: nothing is kept for the wrong commit
    with pytest.raises(ee_needs_you._NotKnown) as moved:
        READ_EVIDENCE(KEY, "storefront", 58, "9" * 40)
    assert moved.value.code == "head_moved"
    # the pipeline the forge shows is still the one of the commit before: its jobs say nothing about this head
    answers["merge_requests/58"]["head_pipeline"] = {"id": 76, "sha": "8" * 40}
    with pytest.raises(ee_needs_you._NotKnown) as early:
        READ_EVIDENCE(KEY, "storefront", 58, HEAD58)
    assert early.value.code == "no_pipeline_yet"
    # no pipeline at all (a repository without CI): the statuses alone, which is a fact
    answers["merge_requests/58"]["head_pipeline"] = None
    assert [r["by"] for r in READ_EVIDENCE(KEY, "storefront", 58, HEAD58)["reviews"]] == [
        "ai-review-sonnet", "ci/sonar-review"]
    # a malformed answer is this row's failure, not a guess
    answers["merge_requests/58"] = ["not", "a", "merge request"]
    with pytest.raises(ee_needs_you._NotKnown):
        READ_EVIDENCE(KEY, "storefront", 58, HEAD58)
    # ten reviews at most, and the cut never hides one that failed
    answers["merge_requests/58"] = {"sha": HEAD58, "head_pipeline": {"id": 77, "sha": HEAD58}, "description": ""}
    answers["pipelines/77/jobs?per_page=100"] = [{"id": n, "name": f"a-review-{n:02d}", "status": "success"}
                                                 for n in range(1, 13)] + [
        {"id": 99, "name": "zz-security-review", "status": "failed"}]
    shown = READ_EVIDENCE(KEY, "storefront", 58, HEAD58)["reviews"]
    assert len(shown) == ee_needs_you.REVIEWS_MAX
    assert [(r["by"], r["state"]) for r in shown[:4]] == [  # failed, then running, then the ones that passed
        ("ai-review-sonnet", "failed"), ("zz-security-review", "failed"), ("ci/sonar-review", "pending"),
        ("a-review-01", "success")]


def test_a_crews_status_is_never_a_review_also_when_its_login_is_not_recorded(repo, monkeypatch):
    """The own accounts' logins are a local record. Where it is unreadable, or an
    account of the app has no login in it yet, a crew's status could not be told
    from a review: the read says nothing rather than "approve"."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    monkeypatch.setattr(ee_merger, "_api", lambda *_a, **_kw: pytest.fail("no forge call without knowing the accounts"))
    assert "ee-crew-alpha" in ee_needs_you._own_logins(HOST)  # recorded by the access check
    repo.stand.crew("northwind/storefront", "c_new", "New", "crew-new")  # a crew added since, no login recorded
    repo.stand.save()
    with pytest.raises(ee_needs_you._NotKnown) as exc:
        READ_EVIDENCE(KEY, "storefront", 58, HEAD58)
    assert exc.value.code == "own_logins_unreadable"
    ee_merger.record_ref_logins(HOST, {"crew-new": "ee-crew-new"})
    assert "ee-crew-new" in ee_needs_you._own_logins(HOST)
    ee_merger._past_logins_path().write_text("{not json")
    with pytest.raises(ee_needs_you._NotKnown):
        ee_needs_you._own_logins(HOST)


def test_reviews_and_comments_change_while_the_head_stays(repo):
    """A check finishes, a job is retried, a screenshot is posted in a comment: the
    cached row changes (its update time, its check tally), and the kept entry is
    read again. A poll with an unchanged row reads nothing."""
    running = {**GENERAL, "state": "pending"}
    pull = dict(changed_files=1, additions=1, deletions=0)
    repo.cache([], [_pull(58, "Footer", HEAD58, **pull)])
    repo.ran(f"!58: {WAITS}")
    repo.evidence[58] = {"reviews": [running], "shot_count": 0, "shots": []}
    assert _cards(repo)[58]["reviews"][0]["code"] == "running" and _cards(repo)[58]["screenshots"] == 0
    assert len(repo.evidence_reads) == 1
    repo.evidence[58] = {"reviews": [{**GENERAL, "state": "failed"}], "shot_count": 1, "shots": [f"https://{HOST}/a.png"]}
    assert _cards(repo)[58]["reviews"][0]["code"] == "running" and len(repo.evidence_reads) == 1  # the row did not change
    repo.cache([], [_pull(58, "Footer", HEAD58, updated_at="2026-11-08T00:05:00Z", **pull)])  # a comment arrived
    card = _cards(repo)[58]
    assert (card["reviews"][0]["verdict"], card["screenshots"]) == ("reject", 1) and len(repo.evidence_reads) == 2
    repo.evidence[58] = {"reviews": [GENERAL], "shot_count": 1, "shots": []}
    counts = {"failure": 0, "running": 0, "success": 2, "other": 0}  # the retried job passed: the tally changed
    repo.cache([], [_pull(58, "Footer", HEAD58, updated_at="2026-11-08T00:05:00Z", checks_counts=counts, **pull)])
    assert _cards(repo)[58]["reviews"][0]["verdict"] == "approve" and len(repo.evidence_reads) == 3
    assert _cards(repo)[58]["reviews"][0]["verdict"] == "approve" and len(repo.evidence_reads) == 3
    # the counts and the evidence of one merge request live side by side in the file
    repo.cache([], [_pull(58, "Footer", HEAD58, updated_at="2026-11-08T00:05:00Z", checks_counts=counts)])
    repo.diffs[58] = {"changed_files": 2, "additions": 14, "deletions": 0}
    (row,) = repo.get()[1]["approve"]
    assert (row["approve"]["additions"], row["approve"]["reviews"][0]["verdict"]) == (14, "approve")
    kept = json.loads(ee_needs_you._counts_path("northwind", "storefront", _root()).read_text())
    assert kept["counts"]["58"]["additions"] == 14 and kept["evidence"]["58"]["reviews"] == [GENERAL]
    assert len(repo.evidence_reads) == 3 and repo.diff_reads == [58]
    # a row whose head is not a commit id is not asked about
    repo.cache([], [_pull(58, "Footer", "not-a-sha", **pull)])
    repo.ran(f"!58: {WAITS}")
    assert _cards(repo)[58]["evidence_error"] == "no_head" and len(repo.evidence_reads) == 3


def test_reviews_and_screenshots_on_github(monkeypatch, gw, app_data):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_merger

    hub = provider.key_from_parts("octo", "site", "github", None)
    monkeypatch.setattr(ee_merger, "_reader", lambda _h, _b: "merger")
    monkeypatch.setattr(ee_needs_you, "_own_logins", lambda _h: {"ee-crew[bot]", "ee-crew-alpha"})
    answers = {
        "pulls/5": [{"sha": HEAD58, "body": "![shot](https://github.com/user-attachments/assets/1)"}],
        "check-runs?per_page=100": [
            {"id": 1, "name": "ai-review-sonnet", "status": "completed", "conclusion": "success", "app": "github-actions",
             "url": "https://github.com/octo/site/actions/runs/1/job/1"},
            {"id": 2, "name": "security-review", "status": "completed", "conclusion": "success", "app": "ee-crew",
             "url": "https://github.com/x"},  # a run of one of the app's own Apps: not a review
            {"id": 3, "name": "ai-review-security", "status": "in_progress", "conclusion": None, "app": "github-actions",
             "url": "https://github.com/octo/site/actions/runs/1/job/3"},
            {"id": 4, "name": "build", "status": "completed", "conclusion": "failure", "app": "github-actions"}],
        "statuses?per_page=100": [
            {"id": 7, "context": "legal/review", "state": "failure", "creator": "legal-bot",
             "url": "https://legal.example/r/7", "description": "1 file without a licence"},
            {"id": 8, "context": "crew/review", "state": "success", "creator": "EE-Crew-Alpha", "url": "https://x"}],
        "comments?per_page=100": [{"body": "<img src='https://github.com/user-attachments/assets/2' width=400>"}]}
    asked: list[tuple] = []

    def gh(path, jq, *, role, binding, paginate=False):
        asked.append((path.split("?")[0].rsplit("/", 1)[-1], role, binding, paginate))
        return next(v for k, v in answers.items() if path.split("?")[0].endswith(k.split("?")[0]))

    monkeypatch.setattr(ee_merger, "_gh", gh)
    out = ee_needs_you._read_evidence(hub, "site", 5, HEAD58)
    assert [(r["by"], r["state"], r["note"]) for r in out["reviews"]] == [
        ("legal/review", "failed", "1 file without a licence"), ("ai-review-security", "pending", ""),
        ("ai-review-sonnet", "success", "")]
    assert asked == [("5", "merger", "site", False), ("check-runs", "merger", "site", True),
                     ("statuses", "merger", "site", True), ("comments", "merger", "site", False)]
    # a name reported as a check run and as a status: the worse one, as the merger reads it
    answers["statuses?per_page=100"].append({"id": 9, "context": "ai-review-sonnet", "state": "failure", "creator": "ci"})
    assert ("ai-review-sonnet", "failed") in [(r["by"], r["state"]) for r in
                                              ee_needs_you._read_evidence(hub, "site", 5, HEAD58)["reviews"]]
    assert (out["shot_count"], out["shots"]) == (2, ["https://github.com/user-attachments/assets/1",
                                                      "https://github.com/user-attachments/assets/2"])
    answers["pulls/5"] = [{"sha": "9" * 40, "body": ""}]
    with pytest.raises(ee_needs_you._NotKnown):
        ee_needs_you._read_evidence(hub, "site", 5, HEAD58)


# ------------------------------------------- GET /needs-you/numbers (task N2)


def _at(days_ago=0, hour=12, minute=0):
    """A time on the gateway's local day *days_ago* days back, written as the ledger
    and the run log write it: UTC with ``Z``."""
    from datetime import datetime, timedelta, timezone

    local = datetime.now().astimezone().replace(hour=hour, minute=minute, second=0, microsecond=0) - timedelta(days=days_ago)
    return local.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _today():
    from datetime import datetime

    return datetime.now().astimezone().date().isoformat()


class Ledgers:
    """What the crews recorded, in the shape ``crew_store.read_ledger`` answers."""

    def __init__(self, monkeypatch):
        self.crews = [dict(ALPHA), dict(BETA), {"id": "c_gone", "name": "Gone", "retired_at": _at(1)}]
        self.items = {c["id"]: [] for c in self.crews}
        self.lines = {c["id"]: {} for c in self.crews}
        crew_store.crews_dir("northwind", "storefront", _root())
        monkeypatch.setattr(crew_store, "list_crews", lambda *_a, include_retired=False: [
            c for c in self.crews if include_retired or not c.get("retired_at")])
        monkeypatch.setattr(crew_store, "read_ledger", lambda _o, _r, cid, _root=None: {
            "items": list(self.items[cid]), "phase_lines": dict(self.lines[cid])})

    def item(self, crew, number, phase, *, claimed=0, pull=None, opened=None, lines=None):
        self.items[crew].append({"number": number, "phase": phase, "pr_number": pull, "claimed_at": _at(claimed, 9)})
        rows = [{"phase": "claimed", "at": _at(claimed, 9)}, {"phase": "implementing", "at": _at(claimed, 10)}]
        if opened is not None:
            rows += [{"phase": "awaiting-ci", "at": _at(opened, 11)}, {"phase": "awaiting-merge", "at": _at(0, 13)}]
        self.lines[crew][str(number)] = rows if lines is None else [{"phase": p, "at": at} for p, at in lines]


def _merged(*refs, days_ago=0, kind="builtin", hour=12):
    ee_steps._append_run({"run_id": ee_steps.new_run_id(), "binding": "storefront", "step": "merger", "kind": kind,
                          "outcome": "ok", "ended_at": _at(days_ago, hour), "summary": "",
                          "actions": [f"merged northwind/storefront!{n} (approved by maria.keller)" for n in refs]})


def test_numbers_of_view_1(repo, monkeypatch):
    led = Ledgers(monkeypatch)
    led.item("c_alpha", 129, "awaiting-merge", pull=58, opened=0)
    led.item("c_beta", 126, "awaiting-merge", pull=61, opened=0)
    led.item("c_alpha", 140, "implementing")
    led.item("c_beta", 141, "investigating", claimed=1)
    led.item("c_beta", 143, "awaiting-ci", pull=66, opened=0)
    led.item("c_beta", 131, "awaiting-reply", claimed=1)  # waits for the person: not "in progress"
    led.item("c_gone", 120, "resolved", claimed=1, pull=50, opened=1)  # yesterday's work of a retired crew
    repo.cache([_issue(129, "Show the app version in the footer"), _issue(140, "<b>Bold</b> title")],
               [_pull(58, "Show the app version in the footer", HEAD58), _pull(61, "Retry failed deliveries", HEAD61)])
    _merged(40, days_ago=1)
    _merged(50)  # by a step run
    _merged(50, 51, kind="sweep", hour=13)  # the old sweep's record names !50 again: counted once
    repo.ran(f"!58: {WAITS}; !61: {WAITS}", ended_at=_at(0, 14))
    out = ee_needs_you.numbers(KEY)
    own = out["on_its_own"]
    assert (own["taken"], own["opened"], own["merged"]) == (4, 3, 2)  # "4 issues taken, 3 opened, 2 merged"
    assert own["since"] == _today()
    assert out["in_progress"] == {"total": 5, "coding": 2, "in_review": 1, "waiting_approval": 2,
                                  "approved_not_merged": 0}  # "5 · 2 coding · 1 in review · 2 wait for approval"
    # #101: no tick has read the week yet: each metric null, with the reason.
    assert out["week"]["rounds"] is None and out["week"]["why"]["rounds"] == "the merger has not read these numbers yet"
    assert [(i["type"], i["number"]) for i in own["items"]][:3] == [("merged", 51), ("merged", 50), ("opened", 58)]
    assert len(own["items"]) == 9  # newest first: 13:00, 12:00, then the three opened at 11:00
    by = {(i["type"], i["number"]): i for i in own["items"]}
    assert sorted(by) == [("merged", 50), ("merged", 51), ("opened", 58), ("opened", 61), ("opened", 66),
                          ("taken", 126), ("taken", 129), ("taken", 140), ("taken", 143)]
    assert by["taken", 129] == {"type": "taken", "number": 129, "title": "Show the app version in the footer",
                                "crew": ALPHA, "at": _at(0, 9)}
    assert by["opened", 58] == {"type": "opened", "number": 58, "title": "Show the app version in the footer",
                                "crew": ALPHA, "at": _at(0, 11)}
    assert by["merged", 50] == {"type": "merged", "number": 50, "title": "", "at": _at(0, 12)}  # its first merge
    assert by["taken", 140]["title"] == "<b>Bold</b> title"  # as text


def test_the_week_is_said_only_with_the_built_in_merger(repo, monkeypatch):
    """#101: only the built-in merger's tick reads the week's numbers; with the factory's
    `command` merger nothing ever would, so the route leaves `week` out."""
    ee_steps.put_step("storefront", "merger", {"kind": "command", "run": ["factory-merger"]})
    assert "week" not in ee_needs_you.numbers(KEY)
    ee_steps.put_step("storefront", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    assert "week" in ee_needs_you.numbers(KEY)


def test_the_tile_and_with_crews_count_the_same_work(repo, monkeypatch):
    """One fixture, both routes: the In progress tile's total is the length of
    ``with_crews``; they differ only by an issue two crews hold at once."""
    led = Ledgers(monkeypatch)
    phases = ("selected", "claimed", "investigating", "implementing", "awaiting-ci", "addressing-review",
              "awaiting-merge", "awaiting-reply", "resolved", "skipped")
    for number, phase in enumerate(phases, start=201):
        led.item("c_alpha", number, phase, claimed=1)
    led.item("c_gone", 230, "implementing", claimed=1)  # a retired crew holds nothing, in either
    crews = {c["id"]: c for c in led.crews}

    def same_store():
        repo.work[:] = [(crews[cid], i) for cid in ("c_alpha", "c_beta") for i in led.items[cid]
                        if i["phase"] not in crew_store.TERMINAL_PHASES]
        return ee_needs_you.needs_you(KEY)["with_crews"], ee_needs_you.numbers(KEY)["in_progress"]["total"]

    assert same_store() == ([202, 203, 204, 205, 206, 207], 6)
    led.item("c_beta", 203, "claimed")  # Beta took #203 while Alpha still holds it
    assert same_store() == ([202, 203, 204, 205, 206, 207], 7)  # one issue, two work items


def test_numbers_of_view_12_and_13(repo, monkeypatch):
    led = Ledgers(monkeypatch)
    for n in (201, 202, 203):
        led.item("c_alpha", n, ("claimed", "investigating", "implementing")[n - 201], claimed=1)
    led.item("c_beta", 204, "awaiting-ci", claimed=1, pull=70, opened=1)
    led.item("c_beta", 205, "addressing-review", claimed=1, pull=71, opened=1)
    out = ee_needs_you.numbers(KEY)
    assert out["in_progress"] == {"total": 5, "coding": 3, "in_review": 2, "waiting_approval": 0,
                                  "approved_not_merged": 0}  # "3 coding · 2 in review"
    assert out["on_its_own"] == {"since": _today(), "taken": 0, "opened": 0, "merged": 0, "items": []}

    # view 13: the merger is stopped; !58 was approved through the dashboard and is not merged
    led.items, led.lines = {c["id"]: [] for c in led.crews}, {c["id"]: {} for c in led.crews}
    led.item("c_alpha", 129, "awaiting-merge", pull=58, opened=0)
    led.item("c_beta", 140, "implementing", claimed=1)
    repo.cache([], [_pull(58, "Show the app version in the footer", HEAD58)])
    ee_needs_you.remember_approval("northwind", "storefront", 58, HEAD58, _root())
    ee_steps._append_run({"run_id": "r_9", "binding": "storefront", "step": "merger", "kind": "builtin",
                          "outcome": "refused", "error": "credential_rejected", "summary": "the token was refused"})
    out = ee_needs_you.numbers(KEY)
    assert out["in_progress"] == {"total": 2, "coding": 1, "in_review": 0, "waiting_approval": 0,
                                  "approved_not_merged": 1}  # "1 coding · 1 approved, not merged"
    assert [(k, out["on_its_own"][k]) for k in ("taken", "opened", "merged")] == [("taken", 1), ("opened", 1),
                                                                                  ("merged", 0)]


def test_approved_is_what_the_merger_or_the_dashboard_says(repo, monkeypatch):
    led = Ledgers(monkeypatch)
    led.item("c_alpha", 129, "awaiting-merge", pull=58, opened=1, claimed=1)
    repo.cache([], [_pull(58, "Footer", HEAD58)])

    def split():
        tile = ee_needs_you.numbers(KEY)["in_progress"]
        return tile["waiting_approval"], tile["approved_not_merged"]

    assert split() == (1, 0)  # nothing known: it waits
    repo.ran(f"!58: {WAITS}")
    assert split() == (1, 0)
    repo.ran("!58: waiting for the pipeline (running)")  # the merger got past the approvals
    assert split() == (0, 1)
    repo.ran("!58: draft")  # it did not ask about approvals at all
    assert split() == (1, 0)
    ee_needs_you.remember_approval("northwind", "storefront", 58, HEAD58, _root())
    assert split() == (0, 1)  # approved through the dashboard a moment ago
    repo.ran(f"!58: {WAITS}", ended_at="2099-01-01T00:00:00Z")  # the merger saw it and does not count it
    assert split() == (1, 0)
    repo.cache([], [_pull(58, "Footer", "9" * 40)])  # and an approval of an older head is none
    repo.ran("")
    assert split() == (1, 0)
    # GitHub's merger says this before it asks about approvals; "merge state blocked" comes after them
    repo.ran("#58: merge state unreadable")
    assert split() == (1, 0)
    repo.ran("#58: merge state blocked")
    assert split() == (0, 1)


def test_one_issue_is_taken_once_a_pass_is_not_taken_and_a_round_is_counted_on_its_own_day(repo, monkeypatch):
    led = Ledgers(monkeypatch)
    # Alpha claimed #140 and yielded; Beta claimed it later: one issue taken, at the first claim
    led.item("c_alpha", 140, "yielded", lines=[("claimed", _at(0, 9)), ("yielded", _at(0, 10))])
    led.item("c_beta", 140, "implementing", lines=[("claimed", _at(0, 11)), ("implementing", _at(0, 11, 30))])
    # a pass: looked at and skipped, never claimed (the ledger stamps claimed_at all the same)
    led.item("c_beta", 141, "skipped", lines=[("selected", _at(0, 8)), ("skipped", _at(0, 8, 5))])
    # #129 was built and merged last week; it came back today and has a new merge request
    led.item("c_alpha", 129, "awaiting-ci", pull=70, lines=[
        ("claimed", _at(7, 9)), ("awaiting-ci", _at(7, 11)), ("resolved", _at(7, 15)),
        ("claimed", _at(0, 9, 30)), ("implementing", _at(0, 10)), ("awaiting-ci", _at(0, 12))])
    # still in its first round, opened yesterday: nothing of today
    led.item("c_beta", 150, "awaiting-merge", pull=71, lines=[("claimed", _at(1, 9)), ("awaiting-ci", _at(1, 11))])
    # stamps nothing can place: no zone, not a time, a year no calendar here holds
    led.item("c_beta", 160, "claimed", lines=[("claimed", "2026-11-11T09:00:00"), ("implementing", None)])
    led.item("c_beta", 161, "claimed", lines=[("claimed", "9999-12-31T23:59:59Z")])
    led.item("c_beta", 162, "claimed", claimed=1)
    led.lines["c_beta"]["162"] = "not a list"
    led.items["c_beta"] += ["not an item", {"number": "x"}, {"number": True, "phase": "claimed"}]
    own = ee_needs_you.numbers(KEY)["on_its_own"]
    assert [(i["type"], i["number"], i["crew"]["name"], i["at"]) for i in own["items"]] == [
        ("opened", 70, "Alpha", _at(0, 12)), ("taken", 129, "Alpha", _at(0, 9, 30)), ("taken", 140, "Alpha", _at(0, 9))]
    assert (own["taken"], own["opened"]) == (2, 1)


def test_an_issue_whose_first_line_is_past_claimed_is_taken_that_day(repo, monkeypatch):
    """#54: a crew that claims, builds and opens the merge request in one turn writes
    its first line straight into a phase after the claim. It took the issue all the same."""
    led = Ledgers(monkeypatch)
    led.item("c_alpha", 180, "awaiting-ci", pull=80, lines=[("awaiting-ci", _at(0, 9))])
    led.item("c_alpha", 181, "awaiting-merge", pull=81, lines=[("awaiting-merge", _at(0, 10))])
    led.item("c_beta", 182, "awaiting-reply", lines=[("awaiting-reply", _at(0, 11))])
    led.item("c_beta", 183, "addressing-review", pull=83, lines=[("awaiting-ci", _at(1, 9)), ("addressing-review", _at(0, 12))])
    own = ee_needs_you.numbers(KEY)["on_its_own"]
    assert sorted(i["number"] for i in own["items"] if i["type"] == "taken") == [180, 181, 182]  # 183: taken yesterday
    assert (own["taken"], own["opened"]) == (3, 2)


def test_a_retired_crew_holds_nothing_and_one_retired_before_today_is_not_read(repo, monkeypatch):
    led = Ledgers(monkeypatch)
    led.crews[2]["retired_at"] = _at(0, 8)  # retired this morning, after it took #170
    led.item("c_gone", 170, "implementing", claimed=0)
    assert ee_needs_you.numbers(KEY)["in_progress"]["total"] == 0  # what it left open is not in progress
    assert ee_needs_you.numbers(KEY)["on_its_own"]["taken"] == 1
    led.crews[2]["retired_at"] = _at(3)
    read: list[str] = []
    real = crew_store.read_ledger
    monkeypatch.setattr(crew_store, "read_ledger", lambda o, r, cid, root=None: read.append(cid) or real(o, r, cid, root))
    assert ee_needs_you.numbers(KEY)["on_its_own"]["taken"] == 0 and read == ["c_alpha", "c_beta"]


def test_a_merged_item_carries_its_title_where_a_local_cache_has_it(repo, monkeypatch):
    Ledgers(monkeypatch)
    _merged(50, 51, 52)
    store.write_pulls_cache("northwind", "storefront", [{"number": 50, "title": "From the closed list"}],
                            root=_root(), state="closed")
    store.write_pr_detail_cache("northwind", "storefront", 51, {"number": 51, "title": "<b>From its page</b>\nmore"},
                                [], [], root=_root())
    items = {i["number"]: i["title"] for i in ee_needs_you.numbers(KEY)["on_its_own"]["items"]}
    assert items == {50: "From the closed list", 51: "<b>From its page</b>", 52: ""}  # as text; unknown stays empty


def test_a_merged_item_names_the_crew_and_the_issue_of_its_work_item(repo, monkeypatch):
    """The merger's log has only the number. The crew that built the merge request, the issue it
    was for and, where no cache has the merge request, that issue's title come from the work
    item that carries the number: the crew store, no forge call."""
    led = Ledgers(monkeypatch)
    led.item("c_alpha", 129, "resolved", claimed=1, pull=58, opened=1)   # built yesterday, merged today
    led.item("c_beta", 126, "awaiting-merge", claimed=1, pull=61, opened=1)
    led.item("c_beta", 140, "resolved", claimed=1, pull=62, opened=1)
    _merged(58, 61, 62, 63)
    repo.cache([_issue(126, "Retry failed webhook deliveries")], [_pull(61, "Retry failed deliveries (the merge request)", HEAD61)])
    store.write_issues_cache("northwind", "storefront", [_issue(129, "Show the app version in the footer")],
                             root=_root(), state="closed")
    merged = {i["number"]: i for i in ee_needs_you.numbers(KEY)["on_its_own"]["items"] if i["type"] == "merged"}
    assert merged[58] == {"type": "merged", "number": 58, "at": _at(0, 12), "crew": ALPHA, "closes": 129,
                          "title": "Show the app version in the footer"}  # the issue's title, from the closed list
    assert (merged[61]["title"], merged[61]["crew"], merged[61]["closes"]) == (
        "Retry failed deliveries (the merge request)", BETA, 126)  # the merge request's own title wins
    assert (merged[62]["title"], merged[62]["crew"], merged[62]["closes"]) == ("", BETA, 140)  # no cache has #140
    assert merged[63] == {"type": "merged", "number": 63, "at": _at(0, 12), "title": ""}  # no crew recorded it


def test_a_merge_named_on_two_days_is_merged_on_the_first(repo, monkeypatch):
    Ledgers(monkeypatch)
    _merged(50, days_ago=1, hour=23)
    _merged(50, 52, kind="sweep", hour=0)
    store.write_pulls_cache("northwind", "storefront", [{"number": 52, "title": "Fix the\ttooltip\nsecond line"}],
                            root=_root(), state="closed")
    own = ee_needs_you.numbers(KEY)["on_its_own"]
    assert [(i["number"], i["title"]) for i in own["items"]] == [(52, "Fix the tooltip")] and own["merged"] == 1


def test_the_numbers_route_is_owner_only_and_reads_local_files_only(repo, gw, monkeypatch):  # noqa: F811
    Ledgers(monkeypatch).item("c_alpha", 129, "implementing")
    _merged(50)

    def no(*_a, **_kw):
        raise AssertionError("GET /needs-you/numbers must not call a forge, read a secret or start a program")

    for target, name in ((subprocess, "Popen"), (subprocess, "run"), (ee_setup_routes, "_http_get"),
                         (gitlab_client, "_glab_api"), (ee_creds, "token")):
        monkeypatch.setattr(target, name, no)

    async def main():
        app = web.Application(middlewares=[_auth])
        app["state"] = type("S", (), {"owner_id": OWNER})()
        ee_needs_you.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            q = f"{BASE}/needs-you/numbers?owner=northwind&repo=storefront&provider=gitlab&host={HOST}"
            for caller in ("crew", "someone-else", "app"):
                assert (await client.get(q, headers={"X-Test-Caller": caller})).status == 403
            assert (await client.get(q)).status == 404  # not connected on this gateway
            gw.connected.add((HOST, "northwind", "storefront"))
            resp = await client.get(q)
            return resp.status, await resp.json()

    status, out = asyncio.run(main())
    assert status == 200 and (out["on_its_own"]["taken"], out["on_its_own"]["merged"]) == (1, 1)
    assert out["in_progress"]["coding"] == 1
    assert [r[1] for r in ee_needs_you.ROUTES] == ["/needs-you", "/needs-you/numbers"]


def test_numbers_of_a_repository_without_crews_makes_no_directory(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    _storefront(Stand(tmp_path, monkeypatch))
    out = ee_needs_you.numbers(KEY)
    assert out["in_progress"]["total"] == 0 and out["on_its_own"]["items"] == []
    assert not crew_store._crews_path("northwind", "storefront", _root()).exists()


# ------------------------------------------------------------------ #752: a crew's question the list lacks

def test_752_a_crews_question_counts_when_the_cached_list_lacks_its_issue(repo):
    """Walk 3: a crew waited on the person's "A or B" while the tile said "0 Need you" and the
    cached open list held no issue. The rows came from that list only; the crew's item now
    makes its row, which opens the issue."""
    repo.cache([], [])
    repo.item(BETA, 4, "awaiting-reply", why="A or B?", last_progress_at="2026-12-13T10:00:00Z")
    out, groups = repo.get()
    assert out["counts"]["issues"] == 1 and out["counts"]["total"] == 1
    [row] = groups["answer"]
    assert row["ref"] == {"type": "issue", "number": 4} and row["title"] == "#4"
    assert row["reason"] == "A or B?" and row["crew"]["id"] == BETA["id"]
    assert row["action"] == {"type": "open", "label_key": "open", "target": {"view": "issue", "number": 4}}


def test_752_the_unlisted_row_takes_the_title_the_issue_page_cached(repo):
    repo.cache([], [])
    store.write_issue_detail_cache("northwind", "storefront", 4, {"number": 4, "title": "Pick A or B"}, [],
                                   root=_root())
    repo.item(BETA, 4, "awaiting-reply", why="A or B?", last_progress_at="2026-12-13T10:00:00Z")
    _out, groups = repo.get()
    assert [r["title"] for r in groups["answer"]] == ["Pick A or B"]


def test_752_an_answered_question_and_a_listed_issue_make_no_second_row(repo):
    from kirocrew_ee.issue_radar.backend import crew_question_label

    repo.cache([_issue(5, "Listed", "tier::2")], [])
    repo.item(BETA, 4, "awaiting-reply", why="answered", last_progress_at="2026-12-13T10:00:00Z")
    repo.item(BETA, 5, "awaiting-reply", why="listed", last_progress_at="2026-12-13T10:00:00Z")
    repo.item(BETA, 6, "awaiting-ci", why="", last_progress_at="2026-12-13T10:00:00Z")
    crew_question_label.write("northwind", "storefront", {"4": {"crew_id": BETA["id"], "own": False,
                                                                "answered_at": "2026-12-13T10:05:00Z"}}, _root())
    out, groups = repo.get()
    assert [r["ref"]["number"] for r in groups["answer"]] == [5]
    assert out["counts"]["issues"] == 1


def test_752_two_crews_asking_on_one_unlisted_issue_make_one_row(repo):
    """Review of !779: the rows are made per crew item, so two crews on one issue made two."""
    repo.cache([], [])
    repo.item(ALPHA, 4, "awaiting-reply", why="first", last_progress_at="2026-12-13T10:00:00Z")
    repo.item(BETA, 4, "awaiting-reply", why="second", last_progress_at="2026-12-13T10:01:00Z")
    out, groups = repo.get()
    assert [r["ref"]["number"] for r in groups["answer"]] == [4] and out["counts"]["issues"] == 1


def test_752_an_unlisted_issue_known_to_be_closed_asks_nothing(repo):
    """Review of !779: an issue the closed list or its own cached page says is closed has no row."""
    repo.cache([], [])
    store.write_issues_cache("northwind", "storefront", [dict(_issue(4, "Closed in the list"), state="closed")],
                             root=_root(), state="closed")
    store.write_issue_detail_cache("northwind", "storefront", 5, {"number": 5, "title": "Closed page", "state": "closed"},
                                   [], root=_root())
    store.write_issue_detail_cache("northwind", "storefront", 6, {"number": 6, "title": "Open page", "state": "opened"},
                                   [], root=_root())
    for n in (4, 5, 6):
        repo.item(BETA, n, "awaiting-reply", why=f"q{n}", last_progress_at="2026-12-13T10:00:00Z")
    _out, groups = repo.get()
    assert [(r["ref"]["number"], r["title"]) for r in groups["answer"]] == [(6, "Open page")]

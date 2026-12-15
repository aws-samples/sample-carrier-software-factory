"""T15: ``ee-tracker``, a Redmine-tracked crew's way to its issues, and the note
every turn of such a crew gets (found missing by the e2e: the release had none)."""

from __future__ import annotations

import json

import pytest

from kirocrew_ee.issue_radar.backend import ee_tracker, identity, redmine_tracker as rt

HOST = "gitlab.stand.test"
RM = {"kind": "redmine", "url": "http://redmine.test", "project": "ee-multi", "primary": True}
TRACKERS = {f"{HOST}/ee-probe/calc": RM, f"{HOST}/ee-probe/calc2": {**RM, "primary": False}}
ALLOWED = {"ee-probe/calc": f"{HOST}/ee-probe/calc", "ee-probe/calc2": f"{HOST}/ee-probe/calc2"}


@pytest.fixture
def redmine(monkeypatch):
    issues = {3: {"number": 3, "title": "percent", "repos": ["ee-probe/calc", "ee-probe/calc2"], "labels": ["tier::1"],
                  "project_id": 1},
              4: {"number": 4, "title": "elsewhere", "repos": ["other/repo"], "labels": [], "project_id": 1},
              5: {"number": 5, "title": "no repos", "repos": [], "labels": [], "project_id": 1},
              # Another Redmine project the admin key can read: empty Repos, and one naming calc.
              6: {"number": 6, "title": "foreign", "repos": [], "labels": [], "project_id": 9},
              7: {"number": 7, "title": "foreign", "repos": ["ee-probe/calc"], "labels": [], "project_id": 9}}
    calls = []
    monkeypatch.setattr(rt, "project_id", lambda b: 1)
    monkeypatch.setattr(rt, "list_open_issues", lambda b, o, r: [i for i in issues.values() if f"{o}/{r}" in i["repos"]])
    monkeypatch.setattr(rt, "get_issue_detail", lambda b, o, r, n: dict(issues[n]))
    monkeypatch.setattr(rt, "list_issue_timeline", lambda b, o, r, n: [{"kind": "comment", "body": "hi"}])

    def comment(b, o, r, n, body):
        calls.append(("comment", identity.current_role(), f"{o}/{r}", n, body))
        return {}

    def add(b, o, r, n, labels):
        calls.append(("add", f"{o}/{r}", n, labels))
        return [{"name": x} for x in ["tier::1", *labels]]

    monkeypatch.setattr(rt, "add_issue_comment", comment)
    monkeypatch.setattr(rt, "add_issue_labels", add)
    monkeypatch.setattr(rt, "remove_issue_label", lambda b, o, r, n, label: [])
    return calls


def _run(*argv):
    return ee_tracker.run(list(argv), allowed=ALLOWED, trackers=TRACKERS)


def test_a_crew_lists_shows_comments_and_labels_its_own_issues(redmine):
    assert [i["number"] for i in json.loads(_run("list", "ee-probe/calc2"))] == [3]
    shown = json.loads(_run("show", "ee-probe/calc", "3"))
    assert shown["timeline"] == [{"kind": "comment", "body": "hi"}]
    with identity.acting_as("crew:c_affffc34"):
        assert _run("comment", "ee-probe/calc", "3", "claimed", "by", "Alpha") == "ok"
    assert json.loads(_run("label", "ee-probe/calc", "3", "add", "crew: needs human")) == ["tier::1", "crew: needs human"]
    assert redmine == [("comment", "crew:c_affffc34", "ee-probe/calc", 3, "claimed by Alpha"),
                       ("add", "ee-probe/calc", 3, ["crew: needs human"])]


@pytest.mark.parametrize("op", ["add", "remove"])
@pytest.mark.parametrize("label", ["tier::1", "Tier::2", " tier::1 ", "crew: done", "crew:c_other", "crew:", "*"])
def test_a_work_crew_may_not_write_a_decision_label_the_triage_crew_may(redmine, op, label):
    """T21 parity (T15 security recheck, Low 1): a work crew writes under automation's
    Redmine key, so it cannot freeze or unfreeze an issue's tier or another crew's state."""
    with pytest.raises(ee_tracker.TrackerRefused, match="only the triage crew"):
        _run("label", "ee-probe/calc", "3", op, label)
    assert redmine == []
    ee_tracker.run(["label", "ee-probe/calc", "3", op, label], allowed=ALLOWED, trackers=TRACKERS, triage=True)
    assert len(redmine) == (1 if op == "add" else 0)  # remove is stubbed without a call record


@pytest.mark.parametrize("label", ["crew: in progress", "Crew: Needs Human", "bug"])
def test_a_work_crew_still_writes_its_claim_needs_human_and_plain_labels(redmine, label):
    for op in ("add", "remove"):
        _run("label", "ee-probe/calc", "3", op, label)
    assert redmine == [("add", "ee-probe/calc", 3, [label])]


def test_the_crew_writable_labels_are_the_briefs_defaults():
    from kirocrew_ee.issue_radar.backend import crew_runtime_prompt as prompt, crew_store

    assert ee_tracker.CREW_WRITABLE == tuple(x.casefold() for x in (
        prompt.CLAIM_LABEL, crew_store.DEFAULT_SETTINGS["needs_human_label"]))


def test_an_issue_with_no_repos_belongs_to_the_primary_binding_only(redmine):
    assert json.loads(_run("show", "ee-probe/calc", "5"))["number"] == 5
    with pytest.raises(ee_tracker.TrackerRefused, match="not an issue of ee-probe/calc2"):
        _run("show", "ee-probe/calc2", "5")


@pytest.mark.parametrize("argv, why", [
    (("list", "other/repo"), "not a repository of this crew's binding"),
    (("show", "ee-probe/calc", "4"), "not an issue of ee-probe/calc"),       # Redmine ids are global
    (("show", "ee-probe/calc", "6"), "not an issue of ee-probe/calc"),       # another project, empty Repos
    (("label", "ee-probe/calc", "7", "add", "x"), "not an issue of ee-probe/calc"),  # another project naming calc
    (("show", "ee-probe/calc", "²"), "not an issue number"),
    (("comment", "ee-probe/calc", "4", "x"), "not an issue of ee-probe/calc"),
    (("state", "ee-probe/calc", "3", "closed"), "usage"),                    # only the merger closes
    (("repos", "ee-probe/calc", "3", "x/y"), "usage"),                       # the scope is not the crew's
    (("show", "ee-probe/calc", "3x"), "not an issue number"),
    (("label", "ee-probe/calc", "3", "set", "x"), "usage"),
    (("comment", "ee-probe/calc", "3"), "comment needs text"),
])
def test_refusals(redmine, argv, why):
    with pytest.raises(ee_tracker.TrackerRefused, match=why):
        _run(*argv)
    assert redmine == []


def test_a_forge_tracked_binding_is_sent_to_glab(redmine):
    with pytest.raises(ee_tracker.TrackerRefused, match="keeps its issues on the code host"):
        ee_tracker.run(["list", "ee-probe/calc"], allowed=ALLOWED, trackers={})


def test_allowed_repos_are_the_bindings_that_map_the_crew():
    roles = {"forges": {"stand": {"host": HOST}},
             "bindings": {"a": {"forge": "stand", "project": "ee-probe/calc", "crews": {"c1": "x"}},
                          "b": {"forge": "stand", "project": "ee-probe/calc2", "crews": {"c2": "x"}}}}
    assert ee_tracker.allowed_repos(roles, "c1") == {"ee-probe/calc": f"{HOST}/ee-probe/calc"}
    assert ee_tracker.allowed_repos(roles, "c3") == {}


def test_shim_main_refuses_anyone_but_a_crew(capsys):
    assert ee_tracker.shim_main({"roles_file": "/x/roles.json"}, {}, None, ["list", "a/b"]) == 1
    assert ee_tracker.shim_main({"roles_file": "/x/roles.json"}, {}, ("merger", "b1"), ["list", "a/b"]) == 1
    assert capsys.readouterr().err.count("ee-tracker is for crews") == 2


def test_a_bound_crew_is_told_its_worktree_root(monkeypatch, tmp_path):
    """T15: crews cloned into $KIROCREW_SCRATCH, where the shim acted as automation. Since #379
    the crew's chat is the crew in any folder and a subagent of it is refused outside the root."""
    from kirocrew_ee.issue_radar.backend import ee_creds, ee_shim

    monkeypatch.setattr(ee_creds, "load_roles", lambda *a, **k: {"bindings": {"b": {"crews": {"c_1": "x"}}}})
    monkeypatch.setattr(ee_shim, "_read_config", lambda d: {"crew_ws": str(tmp_path / "ee-ws")})
    monkeypatch.setattr(rt, "load_bindings", lambda: {})
    note = ee_tracker.with_note("own", HOST, "ee-probe", "calc", "c_1")
    assert note.startswith("own\n\nYour <worktree-root> is `" + str(tmp_path / "ee-ws" / "c_1") + "`")
    assert "$KIROCREW_SCRATCH" in note and "in any folder (#379)" in note and "refused" in note
    assert "automation" not in note
    assert ee_tracker.with_note("own", HOST, "ee-probe", "calc", "c_other") == "own"  # not bound: upstream text


def test_the_crew_note_names_the_tool_only_on_a_redmine_binding(monkeypatch):
    monkeypatch.setattr(rt, "load_bindings", lambda: TRACKERS)
    note = ee_tracker.crew_note(HOST, "ee-probe", "calc")
    assert "ee-tracker list ee-probe/calc" in note and "Redmine #<n>" in note and "Never close" in note
    # T15 e2e: calc3's crew yielded a two-repo issue to calc2's claim; the note says the claim is per repo.
    assert "no reason to yield; claim and do the ee-probe/calc part" in note
    assert ee_tracker.crew_note(HOST, "ee-probe", "ka-boo") == ""
    assert ee_tracker.with_note("own", HOST, "ee-probe", "ka-boo") == "own"
    assert ee_tracker.with_note("own", HOST, "ee-probe", "calc").startswith("own\n\nIssues of ee-probe/calc")


def test_the_triage_crew_sets_repos_to_repositories_of_the_same_project(redmine, monkeypatch):
    set_calls = []
    monkeypatch.setattr(rt, "set_issue_repos", lambda b, n, repos: set_calls.append((n, repos)))
    trackers = {**TRACKERS, f"{HOST}/other/repo": {**RM, "project": "elsewhere"}}
    run = lambda *a: ee_tracker.run(list(a), allowed=ALLOWED, trackers=trackers, triage=True)  # noqa: E731
    assert run("repos", "ee-probe/calc", "5", "ee-probe/calc", "ee-probe/calc2", "ee-probe/calc") == "ok"
    assert set_calls == [(5, ["ee-probe/calc", "ee-probe/calc2"])]
    with pytest.raises(ee_tracker.TrackerRefused, match="bound to this Redmine project"):
        run("repos", "ee-probe/calc", "5", "other/repo")        # another Redmine project's repository
    with pytest.raises(ee_tracker.TrackerRefused, match="not an issue of the project"):
        run("repos", "ee-probe/calc", "6", "ee-probe/calc")     # an issue of another project
    with pytest.raises(ee_tracker.TrackerRefused, match="usage"):
        _run("repos", "ee-probe/calc", "5", "ee-probe/calc")    # a work crew may not
    assert len(set_calls) == 1


def test_the_triage_crew_is_the_one_reconcile_recorded_and_acts_as_triager(monkeypatch, tmp_path):
    """Not a credential match: a work crew on the triager's reference (e2e d2) stays
    a work crew; a triage crew is the triager only on its own binding's repository,
    and only with the binding's own triager tracker key (review of T15)."""
    roles = {"forges": {"stand": {"host": HOST}},
             "bindings": {"a": {"forge": "stand", "project": "ee-probe/calc", "roles": {"triager": "stand-triager"},
                                "crews": {"c_tri": "stand-triager", "c_gamma": "stand-triager", "c_alpha": "x"}},
                          "b": {"forge": "stand", "project": "ee-probe/calc2", "roles": {},
                                "crews": {"c_tri": "y"}}}}
    (tmp_path / "triage-crews.json").write_text(json.dumps(
        {"crews": {"c_tri": {"binding": "a", "prompt_file": "factory/triage-prompt.md"}}}))
    reg = ee_tracker._read_registry(tmp_path)
    assert ee_tracker.triage_project(reg, roles, "c_tri") == "ee-probe/calc"
    assert ee_tracker.triage_project(reg, roles, "c_gamma") == ""
    seen = []

    def fake_run(argv, *, allowed, trackers, triage=False):
        seen.append((identity.current_role(), argv[1], triage))
        return "[]"

    monkeypatch.setattr(ee_tracker, "run", fake_run)
    monkeypatch.setattr(rt, "ROLES_FILE", None)
    monkeypatch.setattr(rt, "TRACKERS_FILE", None)
    keyed = {k: {**v, "keys": {"triager": "rm-triager"}} for k, v in TRACKERS.items()}
    monkeypatch.setattr(rt, "load_bindings", lambda: keyed)
    cfg = {"roles_file": str(tmp_path / "roles.json")}
    for crew, slug in (("c_tri", "ee-probe/calc"), ("c_tri", "ee-probe/calc2"), ("c_gamma", "ee-probe/calc")):
        assert ee_tracker.shim_main(cfg, roles, (f"crew:{crew}", None), ["list", slug]) == 0
    assert seen == [(identity.TRIAGER, "ee-probe/calc", True), ("crew:c_tri", "ee-probe/calc2", False),
                    ("crew:c_gamma", "ee-probe/calc", False)]
    # Without the binding's own triager key it would act with automation's: refused.
    monkeypatch.setattr(rt, "load_bindings", lambda: TRACKERS)
    assert ee_tracker.shim_main(cfg, roles, ("crew:c_tri", None), ["list", "ee-probe/calc"]) == 1
    # An unreadable registry refuses rather than guessing.
    (tmp_path / "triage-crews.json").write_text("{")
    assert ee_tracker.shim_main(cfg, roles, ("crew:c_alpha", None), ["list", "ee-probe/calc"]) == 1
    assert len(seen) == 3


def test_repos_is_refused_once_an_issue_is_tiered_or_closed(redmine, monkeypatch):
    monkeypatch.setattr(rt, "set_issue_repos", lambda *a: pytest.fail("Repos written"))
    run = lambda *a: ee_tracker.run(list(a), allowed=ALLOWED, trackers=TRACKERS, triage=True)  # noqa: E731
    with pytest.raises(ee_tracker.TrackerRefused, match="already triaged or closed"):
        run("repos", "ee-probe/calc", "3", "ee-probe/calc")      # #3 carries tier::1


def test_the_triage_crews_note_names_repos(monkeypatch):
    monkeypatch.setattr(rt, "load_bindings", lambda: TRACKERS)
    note = ee_tracker.crew_note(HOST, "ee-probe", "calc", triage=True)
    assert "ee-tracker repos ee-probe/calc" in note and "as the triager" in note
    assert "ee-tracker repos" not in ee_tracker.crew_note(HOST, "ee-probe", "calc")

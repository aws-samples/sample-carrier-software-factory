"""Issues plan H1: the person hands a proposed design over with one click.

The forge is stubbed (the step runner's local bare repository for the branch, a
recorded list for created issues and notes). Nothing here was tried on a live
GitLab or GitHub.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_creds,
    ee_design,
    ee_needs_you,
    ee_needs_you_actions,
    identity,
    provider,
)
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_design import REPO, SECRETS, _g, _run, dg  # noqa: F401 - fixtures and the route harness
from .test_ee_design_cmd import PARTS
from .test_ee_design_push import BRANCH, DESIGN, _commit, _forge_ref, _push, dp, order_text  # noqa: F401
from .test_ee_steps import GIT, HOST, gw  # noqa: F401

pytestmark = pytest.mark.skipif(not GIT, reason="no git")

FOUR = [*PARTS, {"title": "Show the offline state", "summary": "A banner while the network is down.", "after": []},
        {"title": "Tests for the sync", "summary": "Cover the conflict cases.", "after": [2, 3]}]


@pytest.fixture
def ho(dp, monkeypatch):  # noqa: F811
    """A proposed design of four parts, and a forge that records what is created."""
    dp.gw.roles["bindings"]["b1"]["humans"] = ["ee-operator"]
    ee_creds.save_roles(dp.gw.roles, dp.gw.data / "roles.json")
    sha = _commit(dp.repo, text=order_text([p["after"] for p in FOUR]))  # #580: the file gives the order
    _push(dp)
    ee_design.command("b1", 7, {"command": "propose", "body": {"design_path": DESIGN, "parts": FOUR}})
    forge = SimpleNamespace(issues=[], notes=[], removed=[], fail_at=None, added=[],
                            labels=["tier::1", "tier::2", "tier::3", "bug"],
                            tiers={"auto": ["tier::1", "tier::2"], "design": ["tier::3", "tier::4"], "part": "tier::2"})

    def create(ctx, title, body, labels):
        if forge.fail_at is not None and len(forge.issues) >= forge.fail_at:
            raise ProviderCliError("glab api failed: 500 with glpat-op-0001-SECRETVALUE in it")
        forge.issues.append(SimpleNamespace(number=100 + len(forge.issues), title=title, body=body, label=labels[0], labels=list(labels),
                                            role=identity.current_role()))
        return {"number": forge.issues[-1].number, "url": f"https://{HOST}/ee-probe/calc/-/issues/{forge.issues[-1].number}"}

    monkeypatch.setattr(ee_design, "_create_issue", create)
    monkeypatch.setattr(ee_needs_you, "tiers_for", lambda key: dict(forge.tiers))
    forge.factory, forge.finds = None, []
    monkeypatch.setattr(ee_design, "_factory_yml", lambda bid: forge.factory)

    def find(ctx, login, tier, title, tail):  # the person's open issues on the forge
        forge.finds.append(title)
        hit = next((i for i in forge.issues if i.title == title and i.body.endswith(tail)), None)
        return {"number": hit.number, "url": None} if hit else None

    monkeypatch.setattr(ee_design, "_find_part", find)
    monkeypatch.setattr(ee_needs_you_actions, "_needs_human_label", lambda key: ("crew: needs human", {}))
    monkeypatch.setattr(ee_needs_you_actions, "_remove_label",
                        lambda key, number, on_issue: forge.removed.append((number, on_issue, identity.current_role())) or [])
    client = provider.client_for(None)

    forge.routes = []

    def comment(owner, repo, number, body, **_kw):
        # #348: the route the hand-over posts is kept apart from the hand-over note.
        into = forge.routes if body.startswith("<!-- factory-route -->\n") else forge.notes
        into.append(SimpleNamespace(number=number, body=body, role=identity.current_role()))
        return {"id": (800 if into is forge.routes else 900) + len(into), "url": None}  # GitLab gives a note no address

    parent_detail, parent_timeline = client.get_issue_detail, client.list_issue_timeline

    def detail(owner, repo, number, **kw):  # the parent, or an issue the hand-over created
        hit = next((i for i in forge.issues if i.number == number), None)
        if hit is None:
            return parent_detail(owner, repo, number, **kw)
        return {"number": number, "title": hit.title, "body": hit.body, "author": getattr(hit, "author", "ee-operator"),
                "state": "open", "labels": [{"name": n} for n in hit.labels]}

    client.get_issue_detail = detail
    client.list_issue_timeline = lambda owner, repo, number, **kw: [
        *parent_timeline(owner, repo, number, **kw),
        *({"kind": "comment", "actor": getattr(n, "author", "ee-operator"), "body": n.body}
          for n in [*forge.routes, *forge.notes])]
    client.add_issue_comment = comment
    forge.route_labels = True  # the three route labels are in the repository, whatever forge.labels says
    client.list_repo_labels = lambda owner, repo, **kw: [{"name": n} for n in [
        *forge.labels, *(["route: parent", "route: waiting", "route: dropped"] if forge.route_labels else [])]]

    def add_labels(owner, repo, number, labels, **_kw):  # the parent's route: parent, a resumed step's lock
        forge.added.append((number, list(labels), identity.current_role()))
        hit = next((i for i in forge.issues if i.number == number), None)
        if hit is not None:
            hit.labels += [n for n in labels if n not in hit.labels]
        return [{"name": n} for n in labels]

    client.add_issue_labels = add_labels
    dp.dg.forge.issue["labels"] = [{"name": "tier::3"}, {"name": "crew: needs human"}]
    return SimpleNamespace(dp=dp, forge=forge, sha=sha)


def _digest() -> str:
    """What the page holds after it showed the design."""
    return ee_design._state(ee_design.read_record("b1", 7))["digest"]


def _handover(head: str, number: int = 7, **over):
    with identity.acting_as(identity.OPERATOR):
        return ee_design.handover({**REPO, "number": number, "head": head, "digest": _digest(), **over})


def _code(ho, head=None) -> str:
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(head or ho.sha)
    assert not [s for s in SECRETS if s in exc.value.message]
    return exc.value.code


def test_four_parts_are_created_in_order_as_the_person_then_the_note(ho):
    out = _handover(ho.sha)["design"]
    assert out["state"] == "handed_over" and out["by"] == "ee-operator" and out["handed_over_at"]
    assert [i.title for i in ho.forge.issues] == [p["title"] for p in FOUR]
    for n, issue in enumerate(ho.forge.issues):
        assert issue.role == "operator" and issue.label == "tier::2"
        lines = issue.body.split("\n")
        assert lines[0] == FOUR[n]["summary"] and lines[-2:] == [f"Feature branch: {BRANCH}", "Part of #7"]
        assert f"Design: https://{HOST}/ee-probe/calc/-/blob/{ho.sha}/{DESIGN}" in lines
    assert [(p["n"], p["issue"], p["tier"], p["state"]) for p in out["parts"]] == [
        (1, 100, "tier::2", "waiting"), (2, 101, "tier::2", "waiting"), (3, 102, "tier::2", "waiting"),
        (4, 103, "tier::2", "waiting")]
    assert out["total"] == 4 and out["merged"] == 0
    # one note on the parent, as the person, that names the branch: what the merger will look for
    assert len(ho.forge.notes) == 1 and ho.forge.notes[0].number == 7 and ho.forge.notes[0].role == "operator"
    body = ho.forge.notes[0].body
    assert ee_design.note_branch(body) == BRANCH and "1. #100 Keep the cart in local storage" in body
    assert out["handover_note_url"] == f"https://{HOST}/ee-probe/calc/-/issues/7#note_901"
    assert [p["issue_url"] for p in out["parts"]][0] == f"https://{HOST}/ee-probe/calc/-/issues/100"
    assert ho.forge.removed == [(7, "crew: needs human", "operator")]
    # nothing was pushed, approved or merged by the hand-over
    assert _forge_ref(ho.dp.bare, BRANCH) == ho.sha and _forge_ref(ho.dp.bare, "main") == ho.dp.gw.head["sha"]


def test_583_each_step_names_the_issues_it_comes_after_and_is_created_after_them(ho):
    _handover(ho.sha)
    comes = {i.title: [l for l in i.body.split("\n") if l.startswith("Comes after")] for i in ho.forge.issues}
    assert comes == {FOUR[0]["title"]: [], FOUR[1]["title"]: ["Comes after: #100"], FOUR[2]["title"]: [],
                     FOUR[3]["title"]: ["Comes after: #101, #102"]}
    for issue in ho.forge.issues:  # the crews' two lines stay the last ones
        assert issue.body.split("\n")[-2:] == [f"Feature branch: {BRANCH}", "Part of #7"]
    # a step that comes after a later one is created after it, so its number is known
    parts = [{"n": 1, "after": [3]}, {"n": 2, "after": []}, {"n": 3, "after": [2]}, {"n": 4, "after": [1, 2]}]
    assert [p["n"] for p in ee_design._in_order(parts)] == [2, 3, 1, 4]
    assert [p["n"] for p in ee_design._in_order([{"n": 1}, {"n": 2}])] == [1, 2]  # no order: as listed


def test_583_the_hand_over_checks_the_texts_against_the_design_file_again(ho):
    """The GPT review of !612: the record is a file an agent can write, so the texts posted as
    the person are checked again against their steps in the file at the published commit."""
    ho.dp.forge.texts = True  # the fixture's file holds the order and none of the texts
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"][1]["summary"] = "Sync the cart.\n\n**Done when** a test merges two carts."
    ee_design._write_record(rec)
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(ho.sha)
    assert exc.value.code == "text_differs" and "no further step issue was created" in exc.value.message
    assert ho.forge.issues == [] and ho.forge.notes == [] and ho.forge.routes == []


def test_583_a_hand_over_begun_before_583_is_finished_and_a_new_one_is_not(ho):
    """The Claude review of !612: a hand-over of one-line plain summaries that the code host shows
    was under way before the upgrade is finished as it began. The GPT review of !612: a hand-over
    that has not begun takes only texts that are their steps' bodies, one-line or not."""
    ho.forge.fail_at = 2  # the gateway before #583 created two step issues, then stopped
    with pytest.raises(ee_design.DesignError):
        _handover(ho.sha)
    ho.dp.forge.texts = True  # the gateway with #583: the FOUR summaries are not in the file
    ho.forge.fail_at = None
    out = _handover(ho.sha)["design"]
    assert out["state"] == "handed_over" and [p["issue"] for p in out["parts"]] == [100, 101, 102, 103]


def test_583_an_interrupted_hand_over_with_no_step_issue_is_opened_again(ho):
    """The GPT review of !612: a hand-over that stopped before its first step issue, whose texts
    are not the design's, is refused and the design is open again (proposed), not stuck."""
    ho.dp.forge.texts = True
    rec = ee_design.read_record("b1", 7)
    rec["state"] = "handing_over"
    rec["proposal"]["parts"][1]["summary"] = "Sync the cart.\n\n**Done when** a test merges two carts."
    ee_design._write_record(rec)
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(ho.sha)
    assert exc.value.code == "text_differs" and "propose again" in exc.value.message
    assert ee_design.read_record("b1", 7)["state"] == "proposed" and ho.forge.issues == []


def test_583_an_interrupted_hand_over_whose_issue_the_forge_has_is_not_opened_again(ho):
    """The GPT review of !612, round 7: the record missed a step issue the forge has (it stopped
    between creating it and writing it down); the forge is asked first, and nothing is reset."""
    ho.dp.forge.texts = True
    rec = ee_design.read_record("b1", 7)
    rec["state"] = "handing_over"
    rec["proposal"]["parts"][1]["summary"] = "Sync the cart.\n\n**Done when** a test merges two carts."
    ee_design._write_record(rec)
    ho.forge.issues.append(SimpleNamespace(number=100, title=FOUR[0]["title"], label="tier::2", labels=["tier::2"],
                                           body=f"{FOUR[0]['summary']}\n\nFeature branch: {BRANCH}\nPart of #7",
                                           role="operator"))
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(ho.sha)
    assert exc.value.code == "text_differs" and "open again" not in exc.value.message
    assert ee_design.read_record("b1", 7)["state"] == "handing_over" and len(ho.forge.issues) == 1


def test_583_an_order_the_proposal_would_refuse_is_not_passed_to_the_page(ho):
    """The GPT review of !612, round 7: a circle written into the record draws no order."""
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"][0]["after"] = [4]  # 1 after 4, 4 after 2 and 3, 2 after 1: a circle
    ee_design._write_record(rec)
    shown = ee_design._state(ee_design.read_record("b1", 7))
    assert [p["after"] for p in shown["parts"]] == [None, None, None, None]
    rec["proposal"]["parts"][0]["after"] = []
    rec["proposal"]["parts"][2]["summary"] = {"not": "text"}  # round 8: what is no text is passed as none
    rec["proposal"]["parts"][3]["title"] = ["x"]
    ee_design._write_record(rec)
    shown = ee_design._state(ee_design.read_record("b1", 7))["parts"]
    assert shown[2]["summary"] is None and shown[3]["title"] is None
    assert [p["after"] for p in ee_design._state(ee_design.read_record("b1", 7))["parts"]] == [[], [1], [], [2, 3]]


def test_583_a_new_hand_over_of_one_line_texts_not_in_the_file_is_refused(ho):
    ho.dp.forge.texts = True
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(ho.sha)
    assert exc.value.code == "text_differs" and ho.forge.issues == []


def test_a_second_click_changes_nothing(ho):
    first = _handover(ho.sha)["design"]
    again = _handover(ho.sha)["design"]
    assert again == first and len(ho.forge.issues) == 4 and len(ho.forge.notes) == 1
    assert _handover("0" * 40, digest="x")["design"] == first  # also with a stale page: it is done


def test_a_failure_after_the_second_part_continues_with_the_missing_two(ho):
    ho.forge.fail_at = 2
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(ho.sha)
    assert exc.value.code == "handover_incomplete" and "steps 3, 4 of 4" in exc.value.message
    assert not [s for s in SECRETS if s in exc.value.message]
    rec = ee_design.read_record("b1", 7)
    assert rec["state"] == "handing_over" and [p.get("issue") for p in rec["proposal"]["parts"]] == [100, 101, None, None]
    assert ho.forge.notes == []  # the note comes last: the merger sees no hand-over yet
    ho.forge.fail_at = None
    out = _handover(ho.sha)["design"]
    assert out["state"] == "handed_over" and [p["issue"] for p in out["parts"]] == [100, 101, 102, 103]
    assert len(ho.forge.issues) == 4 and len(ho.forge.notes) == 1  # only two more, one note
    # while it is incomplete the chat can neither publish nor propose again
    with pytest.raises(ee_design.DesignError) as exc:
        _push(ho.dp)
    assert exc.value.code == "handed_over"


def test_a_note_that_fails_is_written_by_the_next_click_without_new_issues(ho, monkeypatch):
    client = provider.client_for(None)
    real = client.add_issue_comment
    client.add_issue_comment = lambda *a, **kw: (_ for _ in ()).throw(ProviderCliError("glab api failed: 502"))
    assert _code(ho) == "handover_incomplete"
    assert len(ho.forge.issues) == 4 and ee_design.read_record("b1", 7)["state"] == "handing_over"
    client.add_issue_comment = real
    assert _handover(ho.sha)["design"]["state"] == "handed_over"
    assert len(ho.forge.issues) == 4 and len(ho.forge.notes) == 1


def test_a_changed_proposal_is_refused(ho):
    assert _code(ho, "1" * 40) == "proposal_changed"  # the page showed another commit
    assert ho.forge.issues == []


def test_only_a_full_commit_id_is_handed_over_and_the_note_carries_it(ho):
    """The merger compares the note's commit with the forge by full ids: a record
    with a shortened one is not handed over, and the note writes the whole id."""
    rec = ee_design.read_record("b1", 7)
    short = ho.sha[:12]
    ee_design._write_record({**rec, "pushed_head": short, "proposal": {**rec["proposal"], "head": short}})
    assert _code(ho, short) == "proposal_changed" and ho.forge.issues == [] and ho.forge.notes == []
    ee_design._write_record(rec)
    _handover(ho.sha)
    assert f"(commit {ho.sha})" in ho.forge.notes[0].body and len(ho.sha) == 40


def test_a_proposal_for_an_earlier_commit_says_to_propose_again(ho):
    """A push drops the proposal; a record that still carries one for another
    commit is refused with what mends it, not with "read it again" for ever."""
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "pushed_head": "2" * 40})
    with identity.acting_as(identity.OPERATOR):
        with pytest.raises(ee_design.DesignError) as exc:
            ee_design.handover({**REPO, "number": 7, "head": "2" * 40, "digest": ee_design.proposal_digest(
                ee_design.read_record("b1", 7))})
    assert exc.value.code == "proposal_changed" and "propose again" in exc.value.message and ho.forge.issues == []


@pytest.mark.parametrize("what", ["title", "summary", "extra-part", "path", "no-digest"])
def test_a_record_edited_after_the_page_was_loaded_is_refused(ho, what):
    """The record is a file an agent can write. The page sends back a digest of
    what it showed (branch, commit, design file, every step); a record that no
    longer matches it creates nothing, although the commit is the same."""
    shown = _digest()
    rec = ee_design.read_record("b1", 7)
    if what == "title":
        rec["proposal"]["parts"][0]["title"] = "Delete the audit log"
    elif what == "summary":
        rec["proposal"]["parts"][3]["summary"] = "Also drop the tests."
    elif what == "extra-part":
        rec["proposal"]["parts"].append({"n": 5, "title": "One more", "summary": "Unseen."})
    elif what == "path":
        _commit(ho.dp.repo, "docs/designs/other.md", "x\n")  # exists nowhere on the forge at this head anyway
        rec["proposal"]["design_path"] = "docs/designs/other.md"
    if what != "no-digest":
        ee_design._write_record(rec)
    with identity.acting_as(identity.OPERATOR), pytest.raises(ee_design.DesignError) as exc:
        ee_design.handover({**REPO, "number": 7, "head": ho.sha, **({} if what == "no-digest" else {"digest": shown})})
    assert exc.value.code == "proposal_changed" and ho.forge.issues == [] and ho.forge.notes == []


def test_another_branch_at_the_same_commit_is_not_the_one_the_page_showed(ho):
    shown = _digest()
    _g(ho.dp.bare, "update-ref", "refs/heads/feature/evil", ho.sha)
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "branch": "feature/evil"})
    with identity.acting_as(identity.OPERATOR), pytest.raises(ee_design.DesignError) as exc:
        ee_design.handover({**REPO, "number": 7, "head": ho.sha, "digest": shown})
    assert exc.value.code == "proposal_changed" and ho.forge.notes == []


@pytest.mark.parametrize("planted", ["issues", "true", "note", "url"])
def test_what_the_record_says_was_already_created_is_asked_of_the_forge(ho, planted):
    """Planted issue numbers, a planted note and a planted link are not believed:
    the parts are created, the note is written, the links are built here."""
    rec = ee_design.read_record("b1", 7)
    if planted == "issues":  # foreign issue numbers, so that no part is created and the note lists them
        for p in rec["proposal"]["parts"]:
            p.update(issue=7, issue_url="https://evil.example.invalid/x", tier="tier::1")
        rec["state"] = "handing_over"
    elif planted == "true":
        rec["proposal"]["parts"][0]["issue"] = True
        rec["state"] = "handing_over"
    elif planted == "note":
        rec["handover_note"] = {"id": 1, "url": "https://evil.example.invalid/n"}
        rec["state"] = "handing_over"
    else:
        rec["proposal"]["parts"][0]["issue_url"] = "https://evil.example.invalid/x"
        rec["handover_note"] = "not a mapping"
    ee_design._write_record(rec)
    assert "evil.example.invalid" not in json.dumps(ee_design._state(ee_design.read_record("b1", 7)))
    out = _handover(ho.sha)["design"]
    assert [p["issue"] for p in out["parts"]] == [100, 101, 102, 103] and len(ho.forge.issues) == 4
    assert len(ho.forge.notes) == 1 and "#7 " not in ho.forge.notes[0].body
    assert "evil.example.invalid" not in json.dumps(out)


def test_continue_takes_up_an_issue_the_forge_has_and_the_record_lost(ho, monkeypatch):
    """The gateway stopped after the forge created a part and before the record was
    written: Continue finds the person's issue instead of creating it again."""
    ho.forge.fail_at = 2
    assert _code(ho) == "handover_incomplete"
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"][1].pop("issue")  # the record lost the second part's number
    ee_design._write_record(rec)
    ho.forge.fail_at = None
    out = _handover(ho.sha)["design"]
    assert [p["issue"] for p in out["parts"]] == [100, 101, 102, 103] and len(ho.forge.issues) == 4
    # an issue with the same number that is not the person's part is not taken up
    assert ee_design._own_part(provider.key_from_parts("ee-probe", "calc", "gitlab", HOST), 100, "somebody-else",
                               FOUR[0]["title"], f"Feature branch: {BRANCH}\nPart of #7") is False


def test_continue_works_after_a_crew_pushed_to_the_branch(ho):
    """A hand-over cut short must not be wedged by the branch moving on."""
    ho.forge.fail_at = 2
    assert _code(ho) == "handover_incomplete"
    ho.forge.fail_at = None
    _g(ho.dp.gw.work, "fetch", "-q", str(ho.dp.bare), BRANCH)
    _g(ho.dp.gw.work, "switch", "-q", "--detach", "FETCH_HEAD")
    (ho.dp.gw.work / "part.txt").write_text("a part\n")
    _g(ho.dp.gw.work, "add", "part.txt")
    _g(ho.dp.gw.work, "commit", "-q", "-m", "part")
    _g(ho.dp.gw.work, "push", "-q", str(ho.dp.bare), f"HEAD:refs/heads/{BRANCH}")
    assert _handover(ho.sha)["design"]["state"] == "handed_over" and len(ho.forge.issues) == 4


def test_the_forge_is_asked_not_the_record(ho):
    """A crew (or anyone) moved the branch after the proposal, or the record names
    a branch and a commit the forge does not have: nothing is created."""
    _g(ho.dp.gw.work, "push", "-q", "--force", str(ho.dp.bare), f"main:refs/heads/{BRANCH}")
    assert _code(ho) == "proposal_changed" and ho.forge.issues == []
    _g(ho.dp.bare, "update-ref", f"refs/heads/{BRANCH}", ho.sha)
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "proposal": {**rec["proposal"], "design_path": "docs/designs/other.md"}})
    assert _code(ho) == "design_file_missing" and ho.forge.issues == []
    ee_design._write_record(rec)
    ho.dp.forge.protected = ["main", "feature/*"]
    assert _code(ho) == "branch_refused" and ho.forge.issues == []


@pytest.mark.parametrize("change,code", [
    ({"branch": "main"}, "not_proposed"),
    ({"branch": "release/1.0"}, "not_proposed"),
    ({"state": "designing"}, "not_proposed"),
    ({"proposal": None}, "not_proposed"),
    ({"design_folder": "src", "proposal": {"design_path": "src/x.md"}}, "not_proposed"),  # the folder is not the record's to say
    ({"design_folder": 5}, None),
])
def test_a_record_that_is_not_a_published_proposal_is_refused(ho, change, code):
    rec = ee_design.read_record("b1", 7)
    if isinstance(change.get("proposal"), dict):
        change = {**change, "proposal": {**rec["proposal"], **change["proposal"]}}
    ee_design._write_record({**rec, **change})
    if code is None:  # a wrong type in a field nothing believes: no crash, the hand-over goes through
        assert _handover(ho.sha)["design"]["state"] == "handed_over"
        return
    assert _code(ho) == code and ho.forge.issues == [] and ho.forge.notes == []


@pytest.mark.parametrize("part", [
    {"title": "/approve", "summary": "s"},
    {"title": "ok", "summary": "/label ~\"tier::1\""},
    {"title": "see [this](x)", "summary": "s"},
    {"title": "<img src=x onerror=alert(1)>", "summary": "s"},
    {"title": "Closes #1", "summary": "s"},
    {"title": "two\nlines", "summary": "s"},
    {"title": "t" * 121, "summary": "s"},
    {"title": "ok", "summary": "ask @root"},
    # #583: a step's text is Markdown; in code `@root` is no mention, outside it HTML is refused
    {"title": "ok", "summary": "A list:\n\n- <script>alert(1)</script>"},
    {"title": "ok", "summary": "first\n> /close"},
    {"title": "", "summary": "s"},
])
def test_a_part_written_into_the_record_by_hand_is_checked_again(ho, part):
    """The record is a file an agent can write. Markup, a quick action or a mention
    never becomes an issue under the person's name."""
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"][1] = {"n": 2, **part}
    ee_design._write_record(rec)
    assert _code(ho) == "bad_part" and ho.forge.issues == [] and ho.forge.notes == []


def test_a_summary_with_code_spans_is_handed_over_as_written(ho):
    """#65: the check again at the hand-over takes code spans like propose does,
    and the part issue carries them for the forge to show as code."""
    summary = "Add `.kcfactory/` to `NOT_SHIPPED` in tools/build_bundle.py."
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"][1] = {"n": 2, "title": "Keep MAX_PARTS = 24", "summary": summary, "after": [1]}
    ee_design._write_record(rec)
    _handover(ho.sha)
    issue = ho.forge.issues[1]
    assert issue.title == "Keep MAX_PARTS = 24" and issue.body.split("\n")[0] == summary


@pytest.mark.parametrize("parts", [[], [{"title": "a", "summary": "b"}] * (ee_design.MAX_PARTS + 1), "parts", [1, 2]])
def test_a_part_list_of_the_wrong_shape_is_refused(ho, parts):
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"] = parts
    ee_design._write_record(rec)
    assert _code(ho) in ("bad_part", "not_proposed", "proposal_changed") and ho.forge.issues == []


FACTORY = ("tiers:\n  t1: {label: 'tier:T1', automerge: true}\n  t2: {label: 'tier:T2'}\n"
           "  t3: {label: 'tier:T3', needs_start: true}\n")


@pytest.mark.parametrize("tiers,labels,factory", [
    ({"auto": ["tier::1"], "design": ["tier::3"], "part": None}, ["tier::1"], None),          # no part tier
    ({"auto": ["tier::1"], "design": ["tier::3"], "part": "tier::9"}, ["tier::1"], None),      # not a label of the repository
    ({"auto": ["tier::1"], "design": ["tier::3"], "part": "tier::3"}, ["tier::3"], None),      # a design tier
    ({"auto": [], "design": [], "part": "tier::4"}, ["tier::4"], None),                        # a design tier, settings emptied
    ({"auto": [], "design": [], "part": "tier::2,security"}, ["tier::2,security", "tier::2"], None),  # two labels in one name
    # a factory.yml on the default branch decides, whatever the local files were made to say
    ({"auto": [], "design": [], "part": "tier:T1"}, ["tier:T1", "tier:T3"], FACTORY),          # T2 is not a label here
])
def test_without_a_usable_part_tier_nothing_is_created(ho, tiers, labels, factory):
    ho.forge.tiers, ho.forge.labels, ho.forge.factory = tiers, labels, factory
    assert _code(ho) == "no_part_tier" and ho.forge.issues == []


def test_with_a_factory_yml_the_part_tier_is_the_one_it_names(ho):
    """The local files say `tier:T1`; the default branch's factory.yml says `tier:T2`."""
    ho.forge.tiers = {"auto": [], "design": [], "part": "tier:T1"}
    ho.forge.labels, ho.forge.factory = ["tier:T1", "tier:T2", "tier:T3"], FACTORY
    _handover(ho.sha)
    assert {i.label for i in ho.forge.issues} == {"tier:T2"}


def test_only_a_crew_label_is_removed_from_the_parent(ho, monkeypatch):
    monkeypatch.setattr(ee_needs_you_actions, "_needs_human_label", lambda key: ("tier::3", {}))  # a settings file made to say so
    _handover(ho.sha)
    assert ho.forge.removed == []


#: This repository's tiers since #99: T1 and T2 merge alone, T3 starts from a design.
EVERY_LOW_TIER_MERGES_ALONE = (
    "tiers:\n  T1: {label: 'tier::1', automerge: true}\n  T2: {label: 'tier::2', automerge: true}\n"
    "  T3: {label: 'tier::3', needs_start: true}\n")


def test_the_part_tier_is_the_highest_tier_below_the_design_tiers_even_one_that_merges_alone():
    """#165: a step merges into the feature branch; a person approves the feature's last merge request."""
    assert ee_needs_you.factory_tiers(EVERY_LOW_TIER_MERGES_ALONE)["part"] == "tier::2"
    assert ee_needs_you.factory_tiers(
        "tiers:\n  t1: {label: 'tier:T1', automerge: true}\n  t2: {label: 'tier:T2'}\n"
        "  t3: {label: 'tier:T3', needs_start: true}\n")["part"] == "tier:T2"
    assert ee_needs_you.factory_tiers("tiers:\n  t3: {label: 'tier:T3', needs_start: true}\n")["part"] is None


def test_a_design_is_handed_over_when_every_tier_below_it_merges_alone(ho):
    """#165: #97 could not be handed over in this repository; its steps get `tier::2`."""
    ho.forge.tiers = {"auto": [], "design": [], "part": None}
    ho.forge.labels, ho.forge.factory = ["tier::1", "tier::2", "tier::3"], EVERY_LOW_TIER_MERGES_ALONE
    _handover(ho.sha)
    assert ho.forge.issues and {i.label for i in ho.forge.issues} == {"tier::2"}


#: This repository's factory.yml (#167): the factory works only issues labelled `factory`.
OWN_SCOPE = EVERY_LOW_TIER_MERGES_ALONE + "scope:\n  mode: own\n  label: factory\n"


def test_with_scope_mode_own_every_step_also_gets_the_scope_label(ho):
    """#167: #166 was created with `tier::2` only, so no crew and no triager took it."""
    ho.forge.labels, ho.forge.factory = ["tier::1", "tier::2", "tier::3", "Factory"], OWN_SCOPE
    _handover(ho.sha)
    assert len(ho.forge.issues) == 4 and all(i.labels[:2] == ["tier::2", "Factory"] for i in ho.forge.issues)


@pytest.mark.parametrize("factory", [
    EVERY_LOW_TIER_MERGES_ALONE + "scope:\n  mode: full\n  label: factory\n",
    EVERY_LOW_TIER_MERGES_ALONE,  # no scope: the factory's default is full
])
def test_with_scope_mode_full_a_step_gets_the_tier_label_only(ho, factory):
    ho.forge.labels, ho.forge.factory = ["tier::1", "tier::2", "tier::3", "factory"], factory
    _handover(ho.sha)
    assert [i.labels for i in ho.forge.issues] == [  # and the lock on each step that comes after another
        ["tier::2"], ["tier::2", "route: waiting"], ["tier::2"], ["tier::2", "route: waiting"]]


def test_without_a_factory_yml_a_step_gets_the_tier_label_only(ho):
    _handover(ho.sha)
    assert [i.labels for i in ho.forge.issues] == [  # and the lock on each step that comes after another
        ["tier::2"], ["tier::2", "route: waiting"], ["tier::2"], ["tier::2", "route: waiting"]]


@pytest.mark.parametrize("label", ["factory", "factory,tier::1"])
def test_a_scope_label_the_repository_does_not_have_is_refused_before_anything_is_created(ho, label):
    factory = EVERY_LOW_TIER_MERGES_ALONE + f"scope:\n  mode: own\n  label: '{label}'\n"
    ho.forge.labels, ho.forge.factory = ["tier::1", "tier::2", "tier::3", "factory,tier::1"], factory
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(ho.sha)
    assert exc.value.code == "no_scope_label" and f"`{label}`" in exc.value.message
    assert ho.forge.issues == [] and ho.forge.notes == []


def test_a_resumed_hand_over_still_finds_a_step_made_with_the_tier_label_only(ho):
    """A step created before #167 carries `tier::2` only; Continue must not make it again."""
    ho.forge.fail_at = 2
    with pytest.raises(ee_design.DesignError):
        _handover(ho.sha)
    assert [i.labels for i in ho.forge.issues] == [["tier::2"], ["tier::2", "route: waiting"]]
    ho.forge.fail_at = None
    ho.forge.labels, ho.forge.factory = ["tier::1", "tier::2", "tier::3", "factory"], OWN_SCOPE
    out = _handover(ho.sha)["design"]
    assert [p["issue"] for p in out["parts"]] == [100, 101, 102, 103] and len(ho.forge.issues) == 4
    assert [i.labels for i in ho.forge.issues[2:]] == [["tier::2", "factory"], ["tier::2", "factory", "route: waiting"]]


def test_the_scope_of_factory_yml_is_read_as_the_factory_reads_it():
    scope = ee_needs_you.factory_scope
    assert scope("scope:\n  mode: own\n  label: factory\n") == "factory"
    assert scope("scope:\n  mode: own\n") == "factory"  # the factory's default label
    assert scope("scope:\n  mode: own\n  label: ' size: own '\n") == "size: own"
    for text in ("scope:\n  mode: full\n  label: factory\n", "tiers: {}\n", "scope: [own]\n",
                 "scope:\n  mode: mine\n", "scope:\n  mode: own\n  label: [a, b]\n", ": not yaml: [", ""):
        assert scope(text) is None, text


def test_with_no_tier_below_the_design_tiers_the_hand_over_says_so(ho):
    ho.forge.labels, ho.forge.factory = ["tier::3"], "tiers:\n  T3: {label: 'tier::3', needs_start: true}\n"
    assert _code(ho) == "no_part_tier" and ho.forge.issues == []


def test_a_person_who_is_not_named_for_the_repository_cannot_hand_over(ho):
    """The merger would not count the hand-over note of someone the owner did not name."""
    ho.dp.gw.roles["bindings"]["b1"]["humans"] = ["somebody-else"]
    ee_creds.save_roles(ho.dp.gw.roles, ho.dp.gw.data / "roles.json")
    assert _code(ho) == "not_a_named_person" and ho.forge.issues == []


def test_a_closed_issue_and_a_design_never_started_are_refused(ho):
    ho.dp.dg.forge.issue["state"] = "closed"
    assert _code(ho) == "not_a_design_issue" and ho.forge.issues == []
    with identity.acting_as(identity.OPERATOR), pytest.raises(ee_design.DesignError) as exc:
        ee_design.handover({**REPO, "number": 8, "head": ho.sha})
    assert exc.value.code == "design_not_started"
    for body in ({"owner": "ee-probe", "repo": "other", "provider": "gitlab", "host": HOST, "number": 7, "head": ho.sha},
                 {**REPO, "host": "gitlab.other.test", "number": 7, "head": ho.sha}):
        with identity.acting_as(identity.OPERATOR), pytest.raises(ee_design.DesignError) as exc:
            ee_design.handover(body)
        assert exc.value.code == "repo_not_bound"  # nothing for a repository without a binding
    assert ho.forge.issues == []


def test_a_hand_made_record_without_the_gateways_marker_is_refused(ho):
    (ee_design.design_dir("b1", 7) / ee_design.DESIGN_MARKER).unlink()
    assert _code(ho) == "design_not_started" and ho.forge.issues == []


def test_the_hand_over_note_is_recognised_only_in_its_own_shape():
    note = ee_design.handover_note(BRANCH, "https://x/y", "a" * 40, [{"n": 1, "issue": 5, "title": "T"}])
    assert ee_design.note_branch(note) == BRANCH
    for body in (None, "", "Feature branch: `feature/x`", "  " + note, note.replace("`", ""),
                 note + "\nFeature branch: `feature/other`", "I think it was " + note,
                 note.replace(BRANCH, "main"), note.replace(BRANCH, "feature/Bad")):
        assert ee_design.note_branch(body) is None


# ------------------------------------------------------------------ the route


def test_only_the_owner_hands_over(ho):
    """A crew session, an agent session, another app and another user are refused,
    and nothing is created for them."""
    async def flow(call):
        for caller in ("crew", "agent", "app", "someone-else"):
            out = await call("POST", "/design/handover", {**REPO, "number": 7, "head": ho.sha}, caller=caller, status=403)
            assert "design" not in out
        out = await call("POST", "/design/handover", {**REPO, "number": 7, "head": ho.sha}, content_type="text/plain", status=415)
        assert out["error"] == "json_required"
        assert ho.forge.issues == [] and ho.forge.notes == []
        done = await call("POST", "/design/handover", {**REPO, "number": 7, "head": ho.sha, "digest": _digest()})
        assert done["design"]["state"] == "handed_over"
        shown = await call("GET", f"/design?owner=ee-probe&repo=calc&provider=gitlab&host={HOST}&number=7")
        assert shown["design"] == done["design"]
        late = await call("POST", "/design/handover", {**REPO, "number": 7, "head": "1" * 40})
        assert late["design"] == done["design"]

    _run(flow)
    assert len(ho.forge.issues) == 4


def test_the_hand_over_is_not_an_agent_route_and_ee_design_has_no_such_command(ho):
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox, ee_design_cmd

    assert ("POST", "/design/handover") in ee_design.ROUTES
    assert "/design/handover" not in {path for _m, path in ee_crew_inbox.ROUTES}
    assert "handover" not in ee_design_cmd.COMMANDS
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design.command("b1", 7, {"command": "handover", "head": ho.sha})
    assert exc.value.code == "bad_request" and ho.forge.issues == []


def test_the_real_issue_call_reads_the_forges_answer(monkeypatch):
    from kirocrew_ee.issue_radar.backend import github_client_writes, gitlab_client

    sent = []
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: sent.append((path, kw)) or {"iid": 12, "web_url": "u"})
    ctx = {"forge_kind": "gitlab", "host": HOST, "project": "ee-probe/calc"}
    assert ee_design._create_issue(ctx, "T", "B", ["tier::2", "factory"]) == {"number": 12, "url": "u"}
    assert sent[0][0] == "projects/ee-probe%2Fcalc/issues" and sent[0][1]["method"] == "POST"
    assert sent[0][1]["body"] == {"title": "T", "description": "B", "labels": "tier::2,factory"}
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: {"message": "x"})
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design._create_issue(ctx, "T", "B", ["tier::2"])
    assert exc.value.code == "forge_error"
    calls = []
    monkeypatch.setattr(github_client_writes, "_run_gh_write",
                        lambda method, path, payload=None, **kw: calls.append((method, path, payload)) or {"number": 3, "html_url": "h"})
    gh = {"forge_kind": "github", "host": "github.com", "project": "o/r"}
    assert ee_design._create_issue(gh, "T", "B", ["tier:T2", "factory"]) == {"number": 3, "url": "h"}
    assert calls == [("POST", "repos/o/r/issues", {"title": "T", "body": "B", "labels": ["tier:T2", "factory"]})]
    assert json.dumps(calls)  # plain data only
    assert asyncio.iscoroutinefunction(ee_design._route("x", ee_design.handover, body=True))


def test_the_hand_over_takes_the_design_chats_grant_back(ho, monkeypatch):
    """#178: once the design is handed over, the chat asks again for its own command."""
    slot = SimpleNamespace(_trusted_patterns=set())
    monkeypatch.setattr(ee_design, "_granted", {})
    monkeypatch.setattr(ee_design, "_app", {"state": SimpleNamespace(get_slot={"chat-1": slot}.get)})
    ee_design._write_record({**ee_design.read_record("b1", 7), "session": "chat-1"})
    assert ee_design.grant_design_chat("chat-1") and slot._trusted_patterns == set(ee_design.DESIGN_CHAT_PATTERNS)
    assert _handover(ho.sha)["design"]["state"] == "handed_over"
    assert slot._trusted_patterns == set()


# -- #348: the order of the parts and the route the hand-over posts -------------------------


def test_the_hand_over_posts_the_route_the_reader_accepts_and_after_decides_the_arrows(ho):
    from kirocrew_ee.issue_radar.backend import route_reader

    seen_at_parent_label = []
    client = provider.client_for(None)
    real = client.add_issue_labels
    client.add_issue_labels = lambda owner, repo, number, labels, **kw: (
        seen_at_parent_label.append(len(ho.forge.issues)), real(owner, repo, number, labels, **kw))[1]
    out = _handover(ho.sha)["design"]
    # the parent carries route: parent before any step is filed, as the person
    assert ho.forge.added[0] == (7, ["route: parent"], "operator") and seen_at_parent_label[0] == 0
    [route] = ho.forge.routes
    assert route.number == 7 and route.role == "operator"
    read = route_reader.read_route(route.body)
    assert read["steps"] == [100, 101, 102, 103]
    assert read["edges"] == [[100, 101], [101, 103], [102, 103]]  # FOUR: 2 after 1; 4 after 2 and 3
    assert read["labels"][100] == "#100 Keep the cart in local storage"
    # the route comes before the hand-over note; the note is as before
    assert len(ho.forge.notes) == 1 and ee_design.note_branch(ho.forge.notes[0].body) == BRANCH
    assert ee_design.read_record("b1", 7)["route_comment"] == {"id": 801}
    assert [p["after"] for p in out["parts"]] == [[], [1], [], [2, 3]]


def test_580_the_route_posted_at_the_hand_over_has_the_arrows_of_the_files_flowchart(ho):
    from kirocrew_ee.issue_radar.backend import ee_design_route, route_reader

    _handover(ho.sha)
    [route] = ho.forge.routes
    read = route_reader.read_route(route.body)
    issue = {n: num for n, num in enumerate(read["steps"], 1)}  # step n of the design is issue read["steps"][n-1]
    drawn = ee_design_route.file_order(order_text([p["after"] for p in FOUR])).arrows
    assert sorted([issue[a], issue[b]] for a, b in drawn) == read["edges"]


def test_a_title_with_double_quotes_is_still_a_route_the_reader_accepts():
    from kirocrew_ee.issue_radar.backend import ee_design_route, route_reader

    parts = [{"n": 1, "issue": 5, "title": 'Say "offline" on the banner', "after": []},
             {"n": 2, "issue": 6, "title": "Tests (sync: conflicts)", "after": [1]}]
    read = route_reader.read_route(ee_design_route.route_text("feature/cart", parts))
    assert read["edges"] == [[5, 6]] and read["labels"][5] == "#5 Say 'offline' on the banner"


@pytest.mark.parametrize("after, says", [
    ([[], None], "step 2 has no after"),
    ([[], "1"], "step 2 has no after"),
    ([[2], [1]], "the steps 1 → 2 → 1 come after each other in a circle"),
    ([[], [3]], "step 2 comes after 3, which is not a step of this proposal (1 to 2)"),
    ([[], [0]], "step 2 comes after 0"),
    ([[], [True]], "step 2 comes after True"),
    ([[1], []], "step 1 comes after itself"),
])
def test_a_proposal_without_after_with_a_circle_or_naming_a_missing_step_is_refused(dp, after, says):  # noqa: F811
    _commit(dp.repo)
    _push(dp)
    parts = [{"title": f"Step {n}", "summary": f"Do part {n}.", **({} if a is None else {"after": a})}
             for n, a in enumerate(after, 1)]
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design.command("b1", 7, {"command": "propose", "body": {"design_path": DESIGN, "parts": parts}})
    assert exc.value.code == "bad_after" and exc.value.message.startswith(says)
    assert ee_design.read_record("b1", 7)["state"] != "proposed"


def test_an_order_changed_in_the_record_after_the_page_was_loaded_is_refused(ho):
    digest = _digest()
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"][3]["after"] = []
    ee_design._write_record(rec)
    with identity.acting_as(identity.OPERATOR):
        with pytest.raises(ee_design.DesignError) as exc:
            ee_design.handover({**REPO, "number": 7, "head": ho.sha, "digest": digest})
    assert exc.value.code == "proposal_changed" and ho.forge.issues == []


def test_an_interrupted_hand_over_leaves_one_route_one_issue_per_part_and_every_lock(ho):
    from kirocrew_ee.issue_radar.backend import route_reader

    ho.forge.fail_at = 1  # step 2 (which waits) is not filed
    assert _code(ho) == "handover_incomplete"
    ho.forge.fail_at = None
    client = provider.client_for(None)
    real = client.add_issue_comment
    client.add_issue_comment = lambda *a, **kw: (_ for _ in ()).throw(ProviderCliError("glab api failed: 502"))
    assert _code(ho) == "handover_incomplete"  # every step filed, the route not posted
    assert len(ho.forge.issues) == 4 and ho.forge.routes == []
    client.add_issue_comment = real
    route_once = client.add_issue_comment

    def note_fails(owner, repo, number, body, **kw):  # the route goes through, the note does not
        if body.startswith("<!-- factory-route -->"):
            return route_once(owner, repo, number, body, **kw)
        raise ProviderCliError("glab api failed: 502")

    client.add_issue_comment = note_fails
    assert _code(ho) == "handover_incomplete"
    client.add_issue_comment = real
    assert _handover(ho.sha)["design"]["state"] == "handed_over"
    assert len(ho.forge.issues) == 4 and len(ho.forge.routes) == 1 and len(ho.forge.notes) == 1
    assert [("route: waiting" in i.labels) for i in ho.forge.issues] == [False, True, False, True]
    assert route_reader.read_route(ho.forge.routes[0].body)["steps"] == [100, 101, 102, 103]


def test_without_the_route_labels_nothing_is_created(ho):
    ho.forge.route_labels = False
    assert _code(ho) == "route_labels_missing"
    assert ho.forge.issues == [] and ho.forge.routes == [] and ho.forge.notes == [] and ho.forge.added == []


def test_a_proposal_recorded_before_the_order_is_handed_over_without_a_route(ho):
    rec = ee_design.read_record("b1", 7)
    for part in rec["proposal"]["parts"]:
        part.pop("after")
    ee_design._write_record(rec)
    ho.forge.route_labels = False  # not needed without a route
    out = _handover(ho.sha)["design"]
    assert out["state"] == "handed_over" and len(ho.forge.issues) == 4
    assert ho.forge.routes == [] and ho.forge.added == [] and all(i.labels == ["tier::2"] for i in ho.forge.issues)
    assert [p["after"] for p in out["parts"]] == [None] * 4


def test_a_resumed_hand_over_puts_back_the_lock_a_waiting_step_lost(ho):
    ho.forge.fail_at = 2
    assert _code(ho) == "handover_incomplete"
    ho.forge.issues[1].labels.remove("route: waiting")  # somebody took it off in between
    ho.forge.fail_at = None
    _handover(ho.sha)
    assert "route: waiting" in ho.forge.issues[1].labels and (101, ["route: waiting"], "operator") in ho.forge.added
    assert [("route: waiting" in i.labels) for i in ho.forge.issues] == [False, True, False, True]


def test_a_refused_label_write_is_an_incomplete_hand_over_that_continue_finishes(ho):
    client = provider.client_for(None)
    real = client.add_issue_labels
    client.add_issue_labels = lambda *a, **kw: (_ for _ in ()).throw(ProviderCliError("glab api failed: 502"))
    with pytest.raises(ee_design.DesignError) as exc:
        _handover(ho.sha)
    assert exc.value.code == "handover_incomplete" and "route: parent is not on #7 yet" in exc.value.message
    assert ee_design.read_record("b1", 7)["state"] == "handing_over" and ho.forge.issues == []
    client.add_issue_labels = real
    assert _handover(ho.sha)["design"]["state"] == "handed_over" and len(ho.forge.routes) == 1


# ------------------------------------------------------------------ #769: the hand-over from the chat

from kirocrew_ee.issue_radar.backend import ee_door_yes as yes_mod  # noqa: E402
from kirocrew_ee.issue_radar.backend import ee_owner_cmd  # noqa: E402

DESIGN_CHAT = "design-chat-7"


class _ChatSlot:
    """The design chat as the core keeps it: its record, the owner mark, no turn running."""

    def __init__(self):
        self.messages, self._n, self.running, self.queue_depth = [], 0, False, 0
        self._turn_owner_sent = False

    def append(self, role, content, cls="", *, meta=None, **_kw):
        self._n += 1
        row = {"role": role, "content": content, "cls": cls, "meta": {**(meta or {}), "mid": f"m{self._n}"}}
        self.messages.append(row)
        return row

    def says(self, role, text, *, owner):
        row = self.append(role, text)
        self._turn_owner_sent = owner
        return row


@pytest.fixture
def chat(ho, monkeypatch):
    """The design of #7 linked to the chat DESIGN_CHAT, and the door's yes with no loop kept."""
    ee_design._write_record({**ee_design.read_record("b1", 7), "session": DESIGN_CHAT})
    slots = {DESIGN_CHAT: _ChatSlot(), "other-chat": _ChatSlot()}
    monkeypatch.setattr(ee_owner_cmd, "_gateway_state", lambda: SimpleNamespace(get_slot=slots.get))
    monkeypatch.setattr(yes_mod, "_loop", None)
    yes_mod.forget_all()
    yield SimpleNamespace(ho=ho, slots=slots, slot=slots[DESIGN_CHAT])
    yes_mod.forget_all()


def _door_propose(key=DESIGN_CHAT):
    with identity.acting_as(identity.AUTOMATION):
        return yes_mod.propose(key, yes_mod.parse_propose(["handover"], "."))


def _door_run(key=DESIGN_CHAT):
    with identity.acting_as(identity.OPERATOR):
        return yes_mod.run(key)


def _yes_code(fn, *args) -> str:
    with pytest.raises((yes_mod.YesError, ee_design.DesignError)) as exc:
        fn(*args)
    return exc.value.code


def _setup_code(fn, *args) -> str:
    from kirocrew_ee.issue_radar.backend.ee_setup_routes import SetupError

    with pytest.raises((yes_mod.YesError, SetupError)) as exc:
        fn(*args)
    return exc.value.code


def test_769_propose_handover_takes_no_number():
    assert yes_mod.parse_propose(["handover"], ".") == {"verb": "propose", "op": "handover"}
    with pytest.raises(ValueError):
        yes_mod.parse_propose(["handover", "7"], ".")


def test_769_the_plan_is_what_the_page_shows_before_the_button(chat):
    body = _door_propose()
    plan = "\n".join(body["plan"])
    assert "Hand over the design of #7" in plan and f"design file: {DESIGN}" in plan
    assert f"feature branch: {BRANCH}" in plan and f"commit: {chat.ho.sha}" in plan
    assert "each becomes an issue with the tier tier::2" in plan
    for n, part in enumerate(FOUR, 1):
        assert f"{n}. {part['title']}" in plan
    assert "4. Tests for the sync; after 2, 3" in plan and "the hand-over note on #7" in plan
    # The plan is in the chat, and nothing was created.
    (row,) = [r for r in chat.slot.messages if r["meta"].get("kind") == yes_mod.PLAN_KIND]
    assert row["content"].splitlines()[-1] == yes_mod.SAY_YES
    assert chat.ho.forge.issues == [] and ee_design.read_record("b1", 7)["state"] == "proposed"


def test_769_run_after_the_persons_yes_does_what_the_button_does(chat):
    _door_propose()
    chat.slot.says("user", "yes, hand it over", owner=True)
    fields, body = _door_run()
    assert fields["op"] == "handover" and fields["yes"] == "yes, hand it over"
    assert body["design"]["state"] == "handed_over"
    assert [i.title for i in chat.ho.forge.issues] == [p["title"] for p in FOUR]
    assert all(i.role == "operator" and i.label == "tier::2" for i in chat.ho.forge.issues)
    assert len(chat.ho.forge.notes) == 1 and chat.ho.forge.notes[0].number == 7
    assert len(chat.ho.forge.routes) == 1  # the order, as the button posts it
    # A second run changes nothing: the proposal is used.
    assert _yes_code(_door_run) == "no_proposal" and len(chat.ho.forge.issues) == 4
    # And a new proposal says the design is handed over already.
    assert _yes_code(_door_propose) == "already_handed_over"


def test_769_another_chat_proposes_nothing(chat):
    assert _yes_code(_door_propose, "other-chat") == "not_design_chat"
    assert chat.ho.forge.issues == []


def test_769_a_design_with_no_proposal_is_refused(chat):
    ee_design._write_record({**ee_design.read_record("b1", 7), "state": "designing", "proposal": None})
    assert _yes_code(_door_propose) == "not_proposed"


@pytest.mark.parametrize("role, owner", [("user", False), ("nudge", False), ("assistant", True)])
def test_769_no_yes_of_the_person_after_the_plan_creates_nothing(chat, role, owner):
    """A pasted "hand it over", a loop's wake or the agent itself after the plan: nothing runs."""
    _door_propose()
    chat.slot.says(role, "hand it over", owner=owner)
    assert _yes_code(_door_run) in ("not_the_person", "yes_not_next")
    assert chat.ho.forge.issues == [] and ee_design.read_record("b1", 7)["state"] == "proposed"


def test_769_a_design_proposed_again_after_the_plan_is_plan_changed(chat):
    _door_propose()
    rec = ee_design.read_record("b1", 7)
    parts = [dict(p) for p in rec["proposal"]["parts"]]
    parts[0]["title"] = "Another title"
    ee_design._write_record({**rec, "proposal": {**rec["proposal"], "parts": parts}})
    chat.slot.says("user", "yes", owner=True)
    assert _yes_code(_door_run) == "plan_changed"
    assert chat.ho.forge.issues == []


def test_769_a_hand_over_that_stopped_half_way_is_continued(chat):
    chat.ho.forge.fail_at = 2
    with pytest.raises(ee_design.DesignError):
        _handover(chat.ho.sha)
    assert ee_design.read_record("b1", 7)["state"] == "handing_over" and len(chat.ho.forge.issues) == 2
    chat.ho.forge.fail_at = None
    plan = "\n".join(_door_propose()["plan"])
    assert "continuing the hand-over that stopped part way" in plan and "still missing: steps 3, 4" in plan
    assert "1. Keep the cart in local storage" in plan and "its issue is already there" in plan
    chat.slot.says("user", "yes", owner=True)
    _fields, body = _door_run()
    assert body["design"]["state"] == "handed_over" and len(chat.ho.forge.issues) == 4


def test_769_a_hand_over_run_is_audited_as_its_own_operation(monkeypatch):
    """Review of bca85f9a: the run's audit line is `issue_radar_ee.door.handover`, as for the other
    operations, and the trial's planted-audit check counts it as a run operation too."""
    import kiro_crew.sel as sel_module

    from kirocrew_ee.issue_radar.backend import ee_door

    rows: list[dict] = []
    monkeypatch.setattr(sel_module, "sel", lambda: type("S", (), {"log_api_access": lambda self, **kw: rows.append(kw)})())
    ee_door.audit("run", "success", chat=DESIGN_CHAT, run={"op": "handover", "proposal": "p1", "digest": "d" * 64,
                                                           "yes": "yes", "yes_message": "m3"})
    assert [r["operation"] for r in rows] == ["issue_radar_ee.door.handover"]
    assert "handover" in ee_door.RUN_OPS
    import pathlib

    planted = pathlib.Path(ee_door.__file__).resolve().parents[4] / "testenv" / "trial" / "checks" / "planted.py"
    if planted.is_file():
        assert '"remove", "handover")' in planted.read_text()

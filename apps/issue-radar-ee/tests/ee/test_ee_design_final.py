"""Issues plan H4: the person's click opens the last merge request, from the
design's branch into the default branch, as the automation account. Opening it
merges nothing. The forge is stubbed; nothing was tried on a live forge."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_design, ee_merger, identity
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError, ProviderPermissionError

from .test_ee_design import REPO, SECRETS, _g, _run, dg  # noqa: F401 - fixtures and the route harness
from .test_ee_design_handover import _handover, ho  # noqa: F401
from .test_ee_design_push import BRANCH, _forge_ref, dp  # noqa: F401
from .test_ee_steps import GIT, HOST, gw  # noqa: F401

pytestmark = pytest.mark.skipif(not GIT, reason="no git")


@pytest.fixture
def fin(ho, monkeypatch):  # noqa: F811
    """A handed-over design, and a forge that records the merge requests opened."""
    _handover(ho.sha)
    forge = SimpleNamespace(opened=[], existing=None, comments=None, fail=None)

    def comments(kind, host, project, number, reader, binding):
        assert (reader, binding) == ("automation", "b1")
        rows = forge.comments if forge.comments is not None else [("ee-operator", n.body, False) for n in ho.forge.notes]
        return list(rows)

    def create(ctx, branch, default, title, body):
        if forge.fail:
            raise forge.fail
        forge.opened.append(SimpleNamespace(branch=branch, default=default, title=title, body=body,
                                            role=identity.current_role()))
        return {"number": 80, "url": f"https://{HOST}/ee-probe/calc/-/merge_requests/80"}

    monkeypatch.setattr(ee_merger, "_issue_comments", comments)
    monkeypatch.setattr(ee_merger, "_own_logins", lambda host, kind="gitlab", notes=None: forge.own)
    monkeypatch.setattr(ee_merger, "_login", lambda host, role, scope, kind: "ee-automation" if role == "automation" else "")
    forge.own = {"ee-automation", "ee-crew-alpha", "ee-merger"}

    def existing(ctx, branch, default, login):
        assert login == "ee-automation"
        if isinstance(forge.existing, Exception):
            raise forge.existing
        return forge.existing

    monkeypatch.setattr(ee_design, "_open_request", existing)
    monkeypatch.setattr(ee_design, "_create_request", create)
    return SimpleNamespace(ho=ho, forge=forge)


def _final(number: int = 7, **over):
    with identity.acting_as(identity.OPERATOR):
        return ee_design.open_final({**REPO, "number": number, **over})


def _code(**kw) -> str:
    with pytest.raises(ee_design.DesignError) as exc:
        _final(**kw)
    assert not [s for s in SECRETS if s in exc.value.message]
    return exc.value.code


def test_the_click_opens_one_merge_request_as_automation_from_the_designs_branch(fin):
    out = _final()
    assert out["opened"] is True and out["design"]["state"] == "final_open"
    assert out["design"]["final"]["pull"] == 80 and out["design"]["final"]["url"].endswith("/merge_requests/80")
    [mr] = fin.forge.opened
    # the source and the target are the server's: the design's branch into the default branch
    assert (mr.branch, mr.default, mr.role, mr.title) == (BRANCH, "main", "automation", "Offline cart")
    assert mr.body.startswith("Closes #7\n") and "#100, #101, #102, #103" in mr.body and "ee-operator" in mr.body
    assert ee_design.read_record("b1", 7)["final_pull"] == 80
    # nothing was merged or pushed by it
    assert _forge_ref(fin.ho.dp.bare, "main") == fin.ho.dp.gw.head["sha"] and _forge_ref(fin.ho.dp.bare, BRANCH) == fin.ho.sha
    # a second click finds the open one and opens nothing more
    fin.forge.existing = {"number": 80, "url": "u"}
    again = _final()
    assert again["opened"] is False and again["design"]["final"]["pull"] == 80 and len(fin.forge.opened) == 1


def test_the_text_of_the_merge_request_is_built_from_numbers_and_a_cleaned_title(fin):
    """Anybody can retitle the issue, and the record is a file: neither can put a
    closing word, a mention or a quick action under the automation account's name."""
    fin.ho.dp.dg.forge.issue["title"] = "Offline\ncart  /approve\u202e <b> Closes #55 @group !9"
    rec = ee_design.read_record("b1", 7)
    rec["proposal"]["parts"][0]["issue"] = "100; /merge"
    rec["proposal"]["parts"].append("x")
    rec["proposal"]["parts"] += [{"issue": 10**12}] + [{"issue": n} for n in range(500, 540)]
    rec["pushed_head"] = "0\n\n/target_branch feature/x\n/assign @victim\nCloses #55\n"
    ee_design._write_record(rec)
    _final()
    [mr] = fin.forge.opened
    assert mr.title == "Offline cart approve b Closes 55 group 9"
    for bad in ("/target_branch", "/assign", "@victim", "Closes #55", "/merge", "Design:"):
        assert bad not in mr.body
    # the steps are the ones the person's note on the forge lists, not the record's
    assert mr.body.startswith("Closes #7\n") and "#100, #101, #102, #103." in mr.body and "#530" not in mr.body
    assert all(not line.startswith("/") for line in mr.body.splitlines())


@pytest.mark.parametrize("comments", [
    [],                                                        # the record says handed over; the forge shows no note
    [("ee-crew-alpha", "NOTE", False)],
    [("ee-operator", "NOTE", True)],                           # edited since
    [("somebody-else", "NOTE", False)],
    [("ee-operator", "OTHER", False)],                         # a note for another branch
])
def test_without_the_persons_hand_over_note_on_the_forge_nothing_is_opened(fin, comments):
    note = fin.ho.forge.notes[0].body
    fin.forge.comments = [(who, note if text == "NOTE" else note.replace(BRANCH, "feature/other"), edited)
                          for who, text, edited in comments]
    assert _code() == "not_handed_over" and fin.forge.opened == []


@pytest.mark.parametrize("change,code", [
    ({"state": "proposed"}, "not_handed_over"),
    ({"state": "handing_over"}, "not_handed_over"),
    ({"branch": "main"}, "not_handed_over"),
    ({"branch": "release/1.0"}, "not_handed_over"),
    ({"branch": "feature/gone"}, "branch_refused"),            # no such branch on the forge
])
def test_a_record_that_is_not_a_handed_over_design_opens_nothing(fin, change, code):
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, **change})
    assert _code() == code and fin.forge.opened == []


def test_a_branch_that_no_longer_contains_the_handed_over_commit_opens_nothing(fin, monkeypatch):
    """The same condition as the merger's (#75 S3): the last merge request is
    opened only for a branch that still contains the commit the note names."""
    note = fin.ho.forge.notes[0].body
    assert f"(commit {fin.ho.sha})" in note
    assert _final()["opened"] is True  # the branch is at the handed-over commit: no second read is needed
    fin.forge.opened.clear()
    rec = ee_design.read_record("b1", 7)
    rec.pop("final_pull", None)
    ee_design._write_record(rec)
    # the branch was made again: its head is another commit, and the forge says the two share another one
    asked = []
    monkeypatch.setattr(ee_design, "_branch_head", lambda ctx, branch: "d" * 40)
    monkeypatch.setattr(ee_merger, "_api", lambda path, host, **kw: asked.append((path, kw["role"])) or {"id": "b" * 40})
    assert _code() == "branch_refused" and fin.forge.opened == [] and "final_pull" not in ee_design.read_record("b1", 7)
    assert asked[0][0].endswith(f"/repository/merge_base?refs[]={fin.ho.sha}&refs[]={'d' * 40}")
    assert asked[0][1] == "automation"
    # it grew from the handed-over commit: opened
    monkeypatch.setattr(ee_merger, "_api", lambda path, host, **kw: {"id": fin.ho.sha})
    assert _final()["opened"] is True
    # a note with a shortened commit id does not count
    fin.forge.opened.clear()
    fin.forge.comments = [("ee-operator", note.replace(fin.ho.sha, fin.ho.sha[:12]), False)]
    assert _code() == "branch_refused" and fin.forge.opened == []


def test_a_merge_request_somebody_else_opened_from_the_branch_is_not_the_designs(fin):
    """A crew's own merge request from the branch (or a fork's branch of the same
    name) is not returned as the design's last one: the person is told."""
    fin.forge.existing = ee_design.DesignError(409, "request_open", "already open and was not opened by this app")
    assert _code() == "request_open" and fin.forge.opened == [] and "final_pull" not in ee_design.read_record("b1", 7)


def test_a_named_person_who_is_an_app_account_does_not_vouch(fin):
    roles = fin.ho.dp.gw.roles
    roles["bindings"]["b1"]["humans"] = ["ee-operator", "ee-crew-alpha"]
    ee_creds.save_roles(roles, fin.ho.dp.gw.data / "roles.json")
    fin.forge.comments = [("ee-crew-alpha", fin.ho.forge.notes[0].body, False)]
    assert _code() == "not_handed_over"
    fin.forge.comments = None
    fin.forge.own = None  # the app's own logins cannot be read: nothing is opened
    assert _code() == "forge_error" and fin.forge.opened == []


def test_a_design_never_started_and_a_hand_made_record_open_nothing(fin):
    assert _code(number=8) == "design_not_started"
    (ee_design.design_dir("b1", 7) / ee_design.DESIGN_MARKER).unlink()
    assert _code() == "design_not_started" and fin.forge.opened == []


def test_without_an_automation_account_or_the_persons_token_nothing_is_opened(fin):
    roles = fin.ho.dp.gw.roles
    del roles["forges"]["stand"]["roles"]["automation"]
    ee_creds.save_roles(roles, fin.ho.dp.gw.data / "roles.json")
    assert _code() == "automation_missing"
    roles["forges"]["stand"]["roles"]["automation"] = "auto"
    del roles["forges"]["stand"]["roles"]["operator"]
    ee_creds.save_roles(roles, fin.ho.dp.gw.data / "roles.json")
    assert _code() == "operator_missing" and fin.forge.opened == []


def test_an_account_that_may_not_open_merge_requests_says_what_to_do(fin):
    fin.forge.fail = ProviderPermissionError("gh api failed: HTTP 403 with glpat-op-0001-SECRETVALUE")
    with pytest.raises(ee_design.DesignError) as exc:
        _final()
    assert exc.value.code == "automation_cannot_open" and "Open it yourself" in exc.value.message
    # no right is named: the permission table gives automation none to add
    assert "permission" not in exc.value.message.lower() and "write" not in exc.value.message.lower()
    assert "another named person approves" in exc.value.message
    assert not [s for s in SECRETS if s in exc.value.message]
    fin.forge.fail = ProviderCliError("glab api failed: 500 glpat-op-0001-SECRETVALUE")
    assert _code() == "forge_error" and "final_pull" not in ee_design.read_record("b1", 7)


def _on_github(fin, monkeypatch, merged=("stand-crew-alpha[bot]",) * 3, crews=None):
    """The same design on a GitHub repository with one crew, ``c1``, whose App is
    ``Stand-Crew-Alpha[bot]``; *merged*: who opened each pull request merged into
    the design's branch. Returns what the route asked as, call by call."""
    from kirocrew_ee.issue_radar.backend import github_client

    roles = ee_creds.load_roles()
    roles["bindings"]["b1"]["crews"] = {"c1": "crew-alpha", "c2": "crew-beta"} if crews is None else crews
    ee_creds.save_roles(roles, ee_creds.roles_path())
    seen = SimpleNamespace(ctx=None, asked=[], older=[])
    real = ee_design._target

    def target(args):
        key, bid, ctx, number = real(args)
        seen.ctx = ctx
        return key, bid, ctx, number

    def login(host, role, scope, kind):
        if role == "automation":
            seen.ctx["forge_kind"] = "github"  # the stubbed reads above this point are the GitLab fixture's
            return "ee-automation[bot]"
        if role == "crew:c2":
            raise ee_creds.CredentialError("credential_not_found", "no account")
        return {"crew:c1": "Stand-Crew-Alpha[bot]"}.get(role, "")

    def gh_api(path, jq, **_kw):
        seen.asked.append((identity.current_role(), path))
        return [{"author": a, "at": "2099-01-01T00:00:00Z"} for a in merged] + list(seen.older)

    def existing(ctx, branch, default, who):
        seen.asked.append((identity.current_role(), f"open by {who}"))
        return fin.forge.existing

    from kirocrew_ee.issue_radar.backend import crew_store

    # the crew's own record: its auto-merge switch, off as a new crew has it
    seen.records = {"c1": {"id": "c1", "name": "Alpha", "auto_merge": False}}
    monkeypatch.setattr(crew_store, "read_crew", lambda owner, repo, cid, root=None: seen.records.get(cid))
    monkeypatch.setattr(ee_design, "_target", target)
    monkeypatch.setattr(ee_merger, "_login", login)
    monkeypatch.setattr(github_client, "_run_gh_api", gh_api)
    monkeypatch.setattr(ee_design, "_open_request", existing)
    return seen


@pytest.mark.parametrize("record", [{"id": "c1", "name": "Alpha", "auto_merge": True}, None,
                                    {"id": "c1", "name": "Alpha"}, {"id": "c1", "name": "Alpha", "auto_merge": "no"}])
def test_on_github_a_crew_with_auto_merge_on_does_not_become_the_author_of_the_last_pull_request(fin, monkeypatch, record):
    """Security review B1: a crew whose auto-merge a person switched on is told every turn to arm the
    code host's auto-merge on its own pull request. As the author of the design's last one it would
    arm it there, and where the default branch asks for no review the whole design would merge with
    no person and no merger asked. A switch that cannot be read as off is refused the same way."""
    seen = _on_github(fin, monkeypatch)
    seen.records = {"c1": record} if record else {}
    fin.forge.existing = {"number": 80, "url": "u"}  # not even one the crew opened earlier is taken
    with pytest.raises(ee_design.DesignError) as exc:
        _final()
    assert (exc.value.status, exc.value.code) == (409, "crew_auto_merge_on")
    text = exc.value.message
    assert text.startswith(f"auto-merge is on for crew {'Alpha' if record else 'c1'}, which would open this pull request")
    assert "always needs a named person's approval" in text
    assert "Switch that crew's auto-merge off and press again" in text and "have another named person approve it" in text
    assert fin.forge.opened == [] and "final_pull" not in ee_design.read_record("b1", 7)
    assert not [a for a in seen.asked if a[1].startswith("open by")]
    # switched off: the same press opens it
    seen.records = {"c1": {"id": "c1", "name": "Alpha", "auto_merge": False}}
    fin.forge.existing = None
    assert _final()["opened"] is True


def test_the_last_request_says_in_its_text_that_auto_merge_is_never_armed_on_it(fin):
    _final()
    assert "It is merged after a named person's approval; auto-merge is never armed on it." in fin.forge.opened[0].body


def test_on_github_the_crew_that_built_the_steps_opens_the_last_pull_request(fin, monkeypatch):
    """Seen live: three steps merged, "this version does not open the last pull request for you", and
    with one named person the design could never reach the default branch (an author cannot approve
    their own pull request). The automation App may not write pull requests; a crew's App may."""
    seen = _on_github(fin, monkeypatch)
    out = _final()
    (made,) = fin.forge.opened
    # opened as the one crew whose App opened every merged step, and only that call ran as the crew
    assert made.role == "crew:c1" and (made.branch, made.default) == (BRANCH, "main")
    assert made.body.splitlines()[0] == "Closes #7"  # the closing line the factory's merger reads
    assert seen.asked == [("automation", "repos/ee-probe/calc/pulls?state=closed&sort=updated&direction=desc&per_page=100"
                                         f"&base={BRANCH.replace('/', '%2F')}"),
                          ("automation", "open by Stand-Crew-Alpha[bot]")]
    assert identity.current_role() != "crew:c1"
    assert out["opened"] is True and out["design"]["state"] == "final_open"
    assert (out["design"]["final"]["pull"], out["design"]["final"]["opened_by"]) == (80, "Stand-Crew-Alpha[bot]")
    rec = ee_design.read_record("b1", 7)
    assert (rec["final_pull"], rec["final_opened_by"]) == (80, "Stand-Crew-Alpha[bot]")
    assert not [s for s in SECRETS if s in str(out)]
    # pressed again: the crew's own open pull request is returned, nothing new is opened
    fin.forge.existing = {"number": 80, "url": "u"}
    assert _final()["opened"] is False and len(fin.forge.opened) == 1
    # a branch name used before: what another account merged into it before this hand-over is not counted
    seen.older.append({"author": "last-years-crew[bot]", "at": "2020-01-01T00:00:00Z"})
    assert _final()["opened"] is False


@pytest.mark.parametrize("merged,crews,said", [
    ((), None, "were opened by nobody"),                                        # no step was merged into the branch
    (("stand-crew-alpha[bot]", "octo-owner"), None, "octo-owner, stand-crew-alpha[bot]"),  # two authors
    (("octo-owner",) * 3, None, "were opened by octo-owner"),                   # a person built the steps
    (("ee-automation[bot]",) * 3, None, "were opened by ee-automation[bot]"),   # never automation in a crew's place
    (("stand-crew-alpha[bot]",) * 3, {}, "were opened by stand-crew-alpha[bot]"),  # the repository has no crew
    (("stand-crew-alpha[bot]",) * 3, {"c2": "crew-beta"}, "the account of crew c2 cannot be read"),
])
def test_on_github_nothing_is_opened_without_one_crew_that_built_every_step(fin, monkeypatch, merged, crews, said):
    seen = _on_github(fin, monkeypatch, merged=merged, crews=crews)
    with pytest.raises(ee_design.DesignError) as exc:
        _final()
    assert (exc.value.status, exc.value.code) == (409, "no_step_crew")
    text = exc.value.message
    assert said in text and "Open it yourself" in text and "another named person approves" in text
    assert "permission" not in text.lower() and not [s for s in SECRETS if s in text]
    # nothing was opened, as nobody: not as automation, not with the person's token
    assert fin.forge.opened == [] and "final_pull" not in ee_design.read_record("b1", 7)
    assert not [a for a in seen.asked if a[1].startswith("open by")]


def test_on_github_a_crew_that_may_not_open_it_and_a_list_that_cannot_be_read_say_so(fin, monkeypatch):
    from kirocrew_ee.issue_radar.backend import github_client

    _on_github(fin, monkeypatch)
    fin.forge.fail = ProviderPermissionError("403 Resource not accessible by integration ghs_SECRETVALUE")
    with pytest.raises(ee_design.DesignError) as exc:
        _final()
    assert exc.value.code == "automation_cannot_open"
    assert exc.value.message.startswith("the crew's account Stand-Crew-Alpha[bot] may not open the last one")
    assert "ghs_" not in exc.value.message
    monkeypatch.setattr(github_client, "_run_gh_api", lambda path, jq, **_kw: None)
    with pytest.raises(ee_design.DesignError) as exc:
        _final()
    assert (exc.value.status, exc.value.code) == (502, "forge_error")


def test_the_page_is_told_who_opened_it_only_for_the_request_the_gateway_opened(fin, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_design_progress

    _on_github(fin, monkeypatch)
    _final()
    rec = ee_design.read_record("b1", 7)
    row = {"number": 80, "head": BRANCH, "base": "main", "state": "open", "url": "u"}
    of = lambda pulls: ee_design_progress.view(rec, {"rows": []}, {"rows": pulls}, [], "", "main")["final"]  # noqa: E731
    assert of([row])["opened_by"] == "Stand-Crew-Alpha[bot]"
    assert "opened_by" not in of([{**row, "number": 81}])  # another one, opened by hand


def test_the_steps_in_the_text_are_the_notes_on_the_forge(fin):
    note = fin.ho.forge.notes[0].body
    fin.forge.comments = [("ee-operator", note.replace("#100 ", "#900 ").replace("\n", "\r\n"), False)]
    _final()
    assert "#900, #101, #102, #103." in fin.forge.opened[0].body and "#100" not in fin.forge.opened[0].body


def test_only_the_owner_opens_it(fin):
    async def flow(call):
        for caller in ("crew", "agent", "app", "someone-else"):
            await call("POST", "/design/final", {**REPO, "number": 7}, caller=caller, status=403)
        await call("POST", "/design/final", {**REPO, "number": 7}, content_type="text/plain", status=415)
        assert fin.forge.opened == []
        out = await call("POST", "/design/final", {**REPO, "number": 7})
        assert out["opened"] is True and out["design"]["final"]["pull"] == 80

    _run(flow)
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox, ee_design_cmd

    assert "/design/final" not in {path for _m, path in ee_crew_inbox.ROUTES} and "final" not in ee_design_cmd.COMMANDS


def test_the_merger_keeps_that_the_last_merge_request_was_merged(fin):
    _final()
    ee_design.note_final_merged("b1", {5, 81})  # other merge requests: nothing
    assert ee_design.final_merged("b1", 7) is None
    ee_design.note_merged("b1", 7, 70, [100])
    ee_design.note_final_merged("b1", {80})
    assert ee_design.final_merged("b1", 7) == 80 and ee_design.read_merged("b1", 7) == {100: 70}
    ee_design.note_merged("b1", 7, 71, [101])  # a later part note keeps it
    assert ee_design.final_merged("b1", 7) == 80
    ee_design.note_final_merged("b1", set())
    # the issue page: the design is merged; the row to open the last merge request does not come back
    from kirocrew_ee.issue_radar.backend import ee_design_progress, provider

    view = ee_design_progress.of(provider.key_from_parts("ee-probe", "calc", "gitlab", HOST), ee_design.read_record("b1", 7))
    assert view["state"] == "merged" and view["final"]["pull"] == 80


def test_the_real_calls_read_the_forges_answers(monkeypatch):
    from kirocrew_ee.issue_radar.backend import github_client, github_client_writes, gitlab_client

    sent = []
    ctx = {"forge_kind": "gitlab", "host": HOST, "project": "ee-probe/calc"}
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: sent.append((path, kw)) or (
        {"iid": 80, "web_url": "u"} if kw.get("method") == "POST" else [{"iid": 79, "web_url": "w"}]))
    assert ee_design._create_request(ctx, BRANCH, "main", "T", "B") == {"number": 80, "url": "u"}
    assert sent[0][1]["body"] == {"source_branch": BRANCH, "target_branch": "main", "title": "T", "description": "B"}
    # no project: not this repository's branch, not looked at
    assert ee_design._open_request(ctx, BRANCH, "main", "ee-automation") is None
    assert "source_branch=feature%2Foffline-cart&target_branch=main" in sent[1][0]
    row = {"iid": 79, "web_url": "w", "author": {"username": "EE-Automation"}, "source_project_id": 4, "target_project_id": 4}
    for change, mine in (({}, True), ({"author": {"username": "ee-crew-alpha"}}, False), ({"source_project_id": 9}, None),
                         ({"source_project_id": None, "target_project_id": None}, None)):
        monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, _r={**row, **change}, **kw: [_r])
        if mine:
            assert ee_design._open_request(ctx, BRANCH, "main", "ee-automation") == {"number": 79, "url": "w"}
        elif mine is None:  # a fork's branch of the same name does not make the button refuse
            assert ee_design._open_request(ctx, BRANCH, "main", "ee-automation") is None
        else:
            with pytest.raises(ee_design.DesignError) as exc:
                ee_design._open_request(ctx, BRANCH, "main", "ee-automation")
            assert exc.value.code == "request_open"
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: {"message": "x"})
    for fn in (lambda: ee_design._create_request(ctx, BRANCH, "main", "T", "B"),
               lambda: ee_design._open_request(ctx, BRANCH, "main", "ee-automation")):
        with pytest.raises(ee_design.DesignError) as exc:
            fn()
        assert exc.value.code == "forge_error"
    gh = {"forge_kind": "github", "host": "github.com", "project": "o/r"}
    calls = []
    monkeypatch.setattr(github_client_writes, "create_pull_request",
                        lambda owner, repo, head, base, title, body="", **kw: calls.append((owner, repo, head, base, title))
                        or {"number": 3, "url": "h"})
    assert ee_design._create_request(gh, BRANCH, "main", "T", "B") == {"number": 3, "url": "h"}
    assert calls == [("o", "r", BRANCH, "main", "T")]
    monkeypatch.setattr(github_client, "_run_gh_api", lambda path, jq, **kw: calls.append((path, jq)) or [])
    assert ee_design._open_request(gh, BRANCH, "main", "auto[bot]") is None
    assert "head=o%3Afeature%2Foffline-cart" in calls[-1][0] and calls[-1][1].startswith(".[] | ")
    assert ".head.repo.full_name == .base.repo.full_name" in calls[-1][1]

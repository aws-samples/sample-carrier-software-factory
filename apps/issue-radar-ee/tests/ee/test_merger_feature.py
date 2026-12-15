"""Issues plan H3: the built-in merger on the branch of a handed-over design.

Parts merge into ``feature/<slug>`` on green checks with no approval, and only
when the forge itself shows the hand-over. Everything that reaches the default
branch still needs a named person's approval on its head. The forge is the
merger tests' fake; nothing here was tried on a live GitLab or GitHub.
"""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_design, ee_merger, ee_steps
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_merger import (
    GH_GREEN,
    GH_JENKINS,
    GREEN_JOBS,
    HEAD,
    JENKINS_OK,
    JQ,
    LOGINS,
    MR,
    RULES,
    VERSIONS,
    FakeGitHub,
    FakeGitLab,
    _ctx,
    _gh_review,
    _github,
    _gitlab,
    _roles,
    _run,
    needs_jq,
    needs_jq_fixture,  # noqa: F401 - the fixture behind needs_jq
)

BRANCH = "feature/offline-cart"
TIP = "d" * 40  # the feature branch's head: the crews built on the handed-over commit
NOTE = ee_design.handover_note(BRANCH, "https://x/y", HEAD, [{"n": 1, "issue": 101, "title": "Keep the cart"}])
PART_MR = {"iid": 5, "target_branch": BRANCH, "title": "Keep the cart", "description": "Fixes #101\n\nAlso fixes #102."}
AT = "2026-11-11T10:00:00Z"
MAINTAINERS = [{"name": "main", "merge_access_levels": [{"access_level": 40}]}]


def _record(tmp_path, monkeypatch, number=7, **over):
    """A design record on disk: only where the merger looks, never what it believes."""
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: tmp_path / "data")
    rec = {"version": 1, "binding": "calc", "number": number, "id": "a" * 32, "state": "handed_over", "branch": BRANCH,
           "session": "s", "by": "ee-operator", **over}
    ee_design._write_record(rec)
    return rec


class Forge(FakeGitLab):
    """The merger tests' GitLab with a feature branch: merge requests per target,
    the issue's notes, branch protections, changed paths, part issues."""

    def __init__(self, approvers=(), *, notes=None, protected=MAINTAINERS, paths=("src/cart.py",), part=None,
                 branch_paths=("docs/designs/offline-cart.md",), level=30, parent="opened", base=HEAD,
                 branch_head=TIP, **kw):
        kw.setdefault("statuses", JENKINS_OK)
        super().__init__(list(approvers), **kw)
        self.notes = [("ee-operator", NOTE, AT, AT)] if notes is None else notes
        self.protected, self.paths, self.branch_paths, self.level, self.parent = protected, paths, branch_paths, level, parent
        self.details = {5: {**MR, **PART_MR, **(part or {})}}
        self.by_target = {BRANCH: [{"iid": 5}], "main": []}
        self.closed: list[tuple[str, int]] = []
        self.retarget = None  # a new target the author sets between the merger's read and its merge call
        self.base = base  # what the branch's head and the handed-over commit have in common
        self.branch_head = branch_head
        self.asked_base: list[str] = []
        self.note_reads: list = []
        self.notes_page, self.notes_answer = 100, None

    def __call__(self, path, *, host, method="GET", body=None, **kw):
        from kirocrew_ee.issue_radar.backend import gitlab_client

        if path == "user":
            return super().__call__(path, host=host, method=method, body=body, **kw)
        login = LOGINS[gitlab_client._glab_env(host)["GITLAB_TOKEN"]]
        if "/protected_branches" in path:
            if isinstance(self.protected, Exception):
                raise self.protected
            return list(self.protected)
        if path == "projects/ee%2Fcalc":
            return {"default_branch": "main",
                    "permissions": {"project_access": None, "group_access": {"access_level": self.level}}}
        if path == "graphql":
            # The issue's notes, as a GitLab 19.5 answers them (the hand-over note is read over GraphQL:
            # only there a real edit can be told from a reaction). A fake note is "edited" when its two
            # times differ; without times the field is missing altogether.
            assert method == "POST" and body["query"] == ee_merger._GITLAB_NOTES_QUERY
            assert body["variables"]["path"] == "ee/calc"
            self.note_reads.append(body["variables"]["after"])
            if isinstance(self.notes, Exception):
                raise self.notes
            if self.notes_answer is not None:
                return self.notes_answer
            nodes = [] if body["variables"]["iid"] != "7" else [{"author": {"username": who}, "body": text, "system": False,
                      **({} if made is None else {"lastEditedBy": None if made == edited else {"username": "somebody"}})}
                     for who, text, made, edited in self.notes] + [
                {"author": {"username": "ee-operator"}, "body": NOTE, "system": True, "lastEditedBy": None}]
            start = 0 if body["variables"]["after"] is None else int(body["variables"]["after"])
            end = start + self.notes_page
            return {"data": {"project": {"issue": {"notes": {
                "pageInfo": {"hasNextPage": end < len(nodes), "endCursor": str(end)}, "nodes": nodes[start:end]}}}}}
        assert not ("/issues/" in path and "/notes" in path), "the hand-over note is not read over REST"
        if "/merge_requests?state=opened" in path:
            self.listed.append(path)
            target = next((t for t in self.by_target if f"target_branch={t.replace('/', '%2F')}" in path), "main")
            return self.by_target[target]
        if "/versions/" in path:
            if isinstance(self.paths, Exception):
                raise self.paths
            return {"id": 504, "head_commit_sha": HEAD, "diffs": [{"old_path": p, "new_path": p} for p in self.paths]}
        if path.endswith("/repository/branches/feature%2Foffline-cart"):
            if isinstance(self.branch_head, Exception):
                raise self.branch_head
            return {"name": BRANCH, "commit": {"id": self.branch_head}}
        if "/repository/merge_base" in path:
            self.asked_base.append(path)
            if isinstance(self.base, Exception):
                raise self.base
            return self.base if isinstance(self.base, (dict, list)) else {"id": self.base}
        if "/repository/compare" in path:
            if isinstance(self.branch_paths, Exception):
                raise self.branch_paths
            return {"diffs": [{"old_path": p, "new_path": p} for p in self.branch_paths]}
        if path.endswith("/issues/7"):
            return {"state": self.parent}
        if "/issues/" in path and method == "PUT":
            self.closed.append((login, int(path.rsplit("/", 1)[1])))
            return {}
        for iid, detail in self.details.items():
            if path.endswith(f"/merge_requests/{iid}"):
                return detail
            if path.endswith(f"/merge_requests/{iid}/merge"):
                if self.retarget and login != "ee-merger":
                    # GitLab: a Developer account cannot merge into a branch protected for Maintainers
                    raise ProviderCliError("glab api failed: 403 Forbidden")
                self.merged.append((login, body))
                return {"state": "merged", "target_branch": self.retarget or detail["target_branch"]}
        return super().__call__(path, host=host, method=method, body=body, **kw)


def _go(monkeypatch, tmp_path, forge, rules=RULES, record=True, **rec):
    _roles(monkeypatch, tmp_path)
    if record:
        _record(tmp_path, monkeypatch, **rec)
    else:
        monkeypatch.setattr(ee_steps, "_data_dir", lambda: tmp_path / "data")
    _gitlab(monkeypatch, forge)
    return _run(_ctx(tmp_path, rules=rules))


def _swept(forge) -> bool:
    return any("feature" in p for p in forge.listed)


# ------------------------------------------------------------------ a part merges without an approval


@pytest.mark.parametrize("base", [
    "b" * 40,                                   # the branch was deleted and made again from another commit
    None,                                       # no commit in common
    HEAD[:12],                                  # not a full commit id
    HEAD.upper(),
    HEAD + "0",
    {"message": "404 Not found"},
    [],
    ProviderCliError("glab api failed: 500"),
])
def test_a_branch_that_no_longer_contains_the_handed_over_commit_merges_nothing(monkeypatch, tmp_path, base):
    """Security issue #75 S3: the person handed over one commit; a branch of the
    same name that does not grow from it is not what they handed over."""
    forge = Forge(base=base)
    out = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and forge.closed == [] and not _swept(forge)
    assert "does not contain the commit that was handed over" in json.dumps(out)
    # two full ids: never a short one, and never the branch by name (a tag of that name could answer)
    assert forge.asked_base[0].endswith(f"/repository/merge_base?refs[]={HEAD}&refs[]={TIP}")
    assert "feature" not in forge.asked_base[0].split("?")[1]


@pytest.mark.parametrize("head", [None, "d" * 12, "", ProviderCliError("glab api failed: 404 Not Found"),
                                  ProviderCliError("glab api failed: 500")])
def test_a_branch_whose_head_cannot_be_read_merges_nothing(monkeypatch, tmp_path, head):
    forge = Forge(branch_head=head)
    out = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and forge.asked_base == [] and "does not contain the commit" in json.dumps(out)


def test_a_branch_still_at_the_handed_over_commit_counts_without_a_second_read(monkeypatch, tmp_path):
    forge = Forge(branch_head=HEAD, base=ProviderCliError("not asked"))
    _go(monkeypatch, tmp_path, forge)
    assert forge.asked_base == [] and [who for who, _body in forge.merged] == ["ee-automation"]


def test_a_note_with_a_long_commit_id_is_read(monkeypatch):
    long = "e" * 64  # a repository with SHA-256 ids
    note = ee_design.handover_note(BRANCH, "https://x/y", long, [{"n": 1, "issue": 101, "title": "Keep the cart"}])
    ctx = SimpleNamespace(forge_kind="gitlab", host="h", project="ee/calc", binding="b1")
    monkeypatch.setattr(ee_design, "_branch_head", lambda facts, branch: long)
    assert ee_merger._contains(ctx, BRANCH, note.replace("\n", "\r\n"), "automation") is True


def test_a_note_that_names_no_commit_or_two_does_not_vouch(monkeypatch, tmp_path):
    assert f"(commit {HEAD})" in NOTE  # the hand-over writes the full id
    for text in (NOTE.replace(f" (commit {HEAD})", ""), NOTE + f"\nDesign: x (commit {'c' * 40})",
                 NOTE.replace(HEAD, HEAD[:12]), NOTE.replace(HEAD, HEAD[:39]), NOTE.replace(HEAD, HEAD + "a"),
                 NOTE.replace(HEAD, HEAD.upper())):
        assert ee_design.note_branch(text) == BRANCH
        forge = Forge(notes=[("ee-operator", text, AT, AT)])
        _go(monkeypatch, tmp_path, forge)
        assert forge.merged == [] and forge.asked_base == []


def test_github_the_branch_must_contain_the_handed_over_commit(monkeypatch):
    calls = []
    ctx = SimpleNamespace(forge_kind="github", host="github.com", project="o/r", binding="b1")
    answer = [{"base": HEAD}]
    monkeypatch.setattr(ee_merger, "_gh", lambda path, jq, **kw: calls.append((path, jq, kw)) or answer)
    heads = []
    monkeypatch.setattr(ee_design, "_branch_head", lambda facts, branch: heads.append((facts, branch)) or TIP)
    assert ee_merger._contains(ctx, BRANCH, NOTE, "automation") is True
    assert heads == [({"forge_kind": "github", "host": "github.com", "project": "o/r"}, BRANCH)]
    assert calls[0][0] == f"repos/o/r/compare/{HEAD}...{TIP}?per_page=1"  # two full ids
    assert "merge_base_commit.sha" in calls[0][1] and calls[0][2]["role"] == "automation"
    for answer in ([{"base": "b" * 40}], [{"base": HEAD[:12]}], [{"base": None}], [], [5]):
        assert ee_merger._contains(ctx, BRANCH, NOTE, "automation") is False

    def fail(path, jq, **kw):
        raise ProviderCliError("gh api failed: 404")

    monkeypatch.setattr(ee_merger, "_gh", fail)
    assert ee_merger._contains(ctx, BRANCH, NOTE, "automation") is False


def test_a_part_merges_into_the_feature_branch_on_green_checks_with_no_approval(monkeypatch, tmp_path):
    forge = Forge()
    res = _go(monkeypatch, tmp_path, forge)
    assert res["outcome"] == "ok"
    assert res["actions"] == [f"merged ee/calc!5 (into {BRANCH}, a step of #7; green checks, no approval; closes #101)"]
    # merged by the account the forge keeps out of the default branch, never by the merger
    assert forge.merged == [("ee-automation", {"sha": HEAD, "should_remove_source_branch": True, "squash": True})]
    # only the step the person's note lists is closed; #102 is named by the crew's text, not by the note
    assert forge.closed == [("ee-automation", 101)]
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    assert ee_repo_state._MERGED.match(res["actions"][0]).group(1) == "!5"  # still counted as a merge
    assert ee_design.read_merged("calc", 7) == {101: 5}  # kept for the issue page


@pytest.mark.parametrize("kw,why", [
    ({"part": {"head_pipeline": {**MR["head_pipeline"], "status": "failed"}}}, "pipeline failed"),
    ({"part": {"head_pipeline": {**MR["head_pipeline"], "status": "running"}}}, "waiting for the pipeline (running)"),
    ({"part": {"head_pipeline": None}}, "waiting for a pipeline"),
    ({"statuses": []}, "waiting for ci/jenkins/pr-merge"),
    ({"jobs": [{**GREEN_JOBS[0], "status": "failed"}]}, "check unit failed"),
    ({"part": {"draft": True}}, "draft"),
    ({"part": {"detailed_merge_status": "conflict"}}, "merge status conflict"),
])
def test_a_part_with_a_red_or_missing_check_is_not_merged(monkeypatch, tmp_path, kw, why):
    forge = Forge(**kw)
    res = _go(monkeypatch, tmp_path, forge)
    assert res["actions"] == [] and forge.merged == [] and f"!5: {why}" in res["summary"]


def test_a_pipeline_that_merely_did_not_fail_is_not_green_enough(monkeypatch, tmp_path):
    """The repository's own rule may say `not_failed`; without an approval a part needs a pipeline that passed."""
    rules = RULES.replace("pipeline: success", "pipeline: not_failed")
    forge = Forge(part={"head_pipeline": None})
    res = _go(monkeypatch, tmp_path, forge, rules=rules)
    assert forge.merged == [] and "!5: waiting for a pipeline" in res["summary"]


def test_the_feature_checks_of_the_rule_file_are_required_too(monkeypatch, tmp_path):
    rules = RULES + "  feature_checks: [review/general, review/security, unit]\n"
    assert ee_merger.parse_rule(rules, "gitlab").feature_checks == ("review/general", "review/security", "unit")
    forge = Forge()
    res = _go(monkeypatch, tmp_path, forge, rules=rules)
    assert forge.merged == [] and "!5: waiting for review/general" in res["summary"]
    with pytest.raises(ee_merger.RulesMissing):
        ee_merger.parse_rule(RULES + "  feature_checks: review\n", "gitlab")


# ------------------------------------------------------------------ nothing of this reaches the default branch


def test_a_part_retargeted_to_the_default_branch_during_the_run_is_not_merged(monkeypatch, tmp_path):
    """The author changes the merge request's target after the merger read it. The
    merge call names no target, so the part is merged by an account GitLab itself
    refuses on the default branch: the merge fails instead of landing there."""
    forge = Forge()
    forge.retarget = "main"
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and res["actions"] == [] and "!5: not merged (ProviderCliError)" in res["summary"]
    assert "ee-merger" not in {who for who, _ in forge.merged}


@pytest.mark.parametrize("kw,why", [
    ({"protected": []}, "main is not protected"),
    ({"protected": [{"name": "release/*", "merge_access_levels": [{"access_level": 40}]}]}, "main is not protected"),
    ({"protected": [{"name": "main", "merge_access_levels": [{"access_level": 30}]}]}, "below Maintainer"),
    ({"protected": [{"name": "main", "merge_access_levels": [{"access_level": 40}, {"access_level": 30}]}]}, "below Maintainer"),
    ({"protected": [{"name": "main", "merge_access_levels": [{"access_level": 40}]},
                    {"name": "ma*", "merge_access_levels": [{"access_level": 30}]}]}, "below Maintainer"),
    ({"protected": [{"name": "main", "merge_access_levels": [{"access_level": 40, "user_id": 12}]}]}, "named one by one"),
    ({"protected": [{"name": "main", "merge_access_levels": []}]}, "cannot be read"),
    ({"protected": [{"name": "main"}]}, "cannot be read"),
    ({"protected": ProviderCliError("glab api failed: 403")}, "cannot be read"),
    ({"protected": [{"name": f"b{i}", "merge_access_levels": [{"access_level": 40}]} for i in range(100)]}, "not protected"),
    ({"level": 40}, "automation account is a Maintainer"),
    ({"level": 50}, "automation account is a Maintainer"),
    ({"level": None}, "automation account is a Maintainer"),
])
def test_parts_merge_only_where_the_forge_keeps_their_merger_out_of_the_default_branch(monkeypatch, tmp_path, kw, why):
    forge = Forge(**kw)
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and not _swept(forge)
    assert "steps of handed-over designs are not merged" in res["summary"] and why in res["summary"]


def test_no_one_may_merge_is_a_protection_too(monkeypatch, tmp_path):
    forge = Forge(protected=[{"name": "main", "merge_access_levels": [{"access_level": 0}]}])
    assert _go(monkeypatch, tmp_path, forge)["actions"]


def test_without_an_automation_account_no_part_is_merged(monkeypatch, tmp_path):
    forge = Forge()
    _roles(monkeypatch, tmp_path)
    roles = ee_creds.load_roles()
    roles["forges"]["stand"]["roles"] = {}
    ee_creds.save_roles(roles)
    _record(tmp_path, monkeypatch)
    _gitlab(monkeypatch, forge)
    res = _run(_ctx(tmp_path))
    assert forge.merged == [] and "this repository has none" in res["summary"]


@pytest.mark.parametrize("approvers,merged", [
    ([], False),                      # nobody approved
    (["ee-crew-alpha"], False),       # an app account approved
    (["ee-automation"], False),
    (["somebody-not-named"], False),  # a person the owner did not name
    (["ee-operator"], True),          # a named person, on the head
])
def test_the_final_merge_request_into_the_default_branch_needs_a_named_persons_approval(
        monkeypatch, tmp_path, approvers, merged):
    """The feature branch itself goes into the default branch like any merge
    request: the hand-over, the record and the parts' rule change nothing here."""
    forge = Forge(approvers)
    forge.by_target = {"main": [{"iid": 9}], BRANCH: []}
    forge.details = {9: dict(MR, iid=9, target_branch="main", source_branch=BRANCH, title="Offline cart")}
    res = _go(monkeypatch, tmp_path, forge)
    assert bool(forge.merged) is merged
    if merged:
        assert res["actions"] == ["merged ee/calc!9 (approved by ee-operator)"]
        assert forge.merged[0][0] == "ee-merger"
    else:
        assert "!9: no human approval on the head commit" in res["summary"]


def test_a_default_branch_named_like_a_feature_branch_is_never_a_target(monkeypatch, tmp_path):
    forge = Forge()
    _roles(monkeypatch, tmp_path)
    _record(tmp_path, monkeypatch)
    _gitlab(monkeypatch, forge)
    import dataclasses

    ctx = dataclasses.replace(_ctx(tmp_path), default_branch=BRANCH)
    forge.protected = [{"name": BRANCH, "merge_access_levels": [{"access_level": 40}]}]
    res = _run(ctx)
    assert "is not a feature branch" in res["summary"]
    assert forge.merged == []  # the part into it has no approval, and the default sweep wants one


# ------------------------------------------------------------------ a record alone changes nothing


def test_a_merge_request_into_a_feature_branch_without_a_design_is_not_looked_at(monkeypatch, tmp_path):
    forge = Forge()
    res = _go(monkeypatch, tmp_path, forge, record=False)
    assert forge.merged == [] and res["summary"] == "no open merge requests" and not _swept(forge)


@pytest.mark.parametrize("notes", [
    [],                                                                # the record says handed over; the forge shows nothing
    [("ee-crew-alpha", NOTE, AT, AT)],                                 # written by a crew account
    [("ee-automation", NOTE, AT, AT)],                                 # by the app's own account
    [("ee-merger", NOTE, AT, AT)],
    [("somebody-not-named", NOTE, AT, AT)],                            # by a person the owner did not name
    [("ee-operator", NOTE.replace(BRANCH, "feature/other"), AT, AT)],  # for another branch
    [("ee-operator", "I think: " + NOTE, AT, AT)],                     # not the note's shape
    [("ee-operator", NOTE + "\nFeature branch: `feature/x`", AT, AT)],  # two branches named
    [("ee-operator", "Handed over to the factory.", AT, AT)],
    [("ee-operator", NOTE, AT, "2026-11-11T11:00:00Z")],               # a person's comment, edited since (by anyone)
    [("ee-operator", NOTE, None, None)],
])
def test_without_the_persons_hand_over_note_on_the_forge_nothing_merges_there(monkeypatch, tmp_path, notes):
    forge = Forge(notes=notes)
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and forge.closed == [] and not _swept(forge)
    assert "design #7: no hand-over note by a named person" in res["summary"]


def test_a_note_with_other_line_ends_is_still_the_note(monkeypatch, tmp_path):
    forge = Forge(notes=[("EE-Operator", NOTE.replace("\n", "\r\n"), AT, AT)])
    assert _go(monkeypatch, tmp_path, forge)["actions"]


def test_a_named_person_who_is_also_an_app_account_does_not_count(monkeypatch, tmp_path):
    """`humans` must never list an app account; if it does, its note is still not a person's."""
    forge = Forge(notes=[("ee-crew-alpha", NOTE, AT, AT)])
    _roles(monkeypatch, tmp_path)
    roles = ee_creds.load_roles()
    roles["bindings"]["calc"]["humans"] = ["ee-operator", "ee-crew-alpha"]
    ee_creds.save_roles(roles)
    _record(tmp_path, monkeypatch)
    _gitlab(monkeypatch, forge)
    res = _run(_ctx(tmp_path))
    assert forge.merged == [] and "no hand-over note by a named person" in res["summary"]


@pytest.mark.parametrize("branch", ["main", "release/1.0", "feature/Offline", "feature/a/b", "refs/heads/main",
                                    "feature/x\n", ""])
def test_a_record_cannot_name_the_default_or_any_other_branch(monkeypatch, tmp_path, branch):
    note = ee_design.handover_note(BRANCH, None, HEAD, []).replace(BRANCH, branch)
    forge = Forge(notes=[("ee-operator", note, AT, AT)])
    forge.by_target[branch] = [{"iid": 5}]
    forge.details[5] = dict(forge.details[5], target_branch=branch)
    res = _go(monkeypatch, tmp_path, forge, branch=branch)
    assert forge.merged == [] and "is not a feature branch" in res["summary"]


@pytest.mark.parametrize("protected", [
    [*MAINTAINERS, {"name": BRANCH}], [*MAINTAINERS, {"name": "feature/*"}],
    [{"name": "*", "merge_access_levels": [{"access_level": 40}]}], [*MAINTAINERS, {"name": ""}],
])
def test_a_protected_feature_branch_is_left_to_the_approval_rule(monkeypatch, tmp_path, protected):
    forge = Forge(protected=protected)
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and "design #7" in res["summary"] and not _swept(forge)


def test_the_note_is_found_on_a_later_page_of_the_issues_notes(monkeypatch, tmp_path):
    forge = Forge(notes=[("ee-reporter", "a question", AT, AT), ("ee-reporter", "another", AT, AT), ("ee-operator", NOTE, AT, AT)])
    forge.notes_page = 1
    res = _go(monkeypatch, tmp_path, forge)
    assert [who for who, _body in forge.merged] == ["ee-automation"] and "not looked at" not in res["summary"]
    assert forge.note_reads[:4] == [None, "1", "2", "3"]  # three notes and the system note, one a page


@pytest.mark.parametrize("answer", [
    {"errors": [{"message": "complexity"}], "data": None},
    {"errors": [{"message": "a field could not be read"}],  # errors next to data that looks complete
     "data": {"project": {"issue": {"notes": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [
         {"author": {"username": "ee-operator"}, "body": NOTE, "system": False, "lastEditedBy": None}]}}}}},
    {"data": {"project": None}},
    {"data": {"project": {"issue": None}}},
    {"data": {"project": {"issue": {"notes": {"nodes": [], "pageInfo": None}}}}},
    {"data": {"project": {"issue": {"notes": {"nodes": ["x"], "pageInfo": {"hasNextPage": False}}}}}},
    {"data": {"project": {"issue": {"notes": {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": None}}}}}},
    {"data": {"project": {"issue": {"notes": {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": "1"}}}}}},  # never ends
    [],
])
def test_notes_gitlab_answers_in_another_shape_merge_nothing(monkeypatch, tmp_path, answer):
    forge = Forge()
    forge.notes_answer = answer
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and f"design #7: {BRANCH} not looked at (ValueError)" in res["summary"]
    assert len(forge.note_reads) <= ee_merger._GITLAB_NOTE_PAGES


def test_a_reaction_or_a_reply_on_the_note_is_not_an_edit():
    """Seen on a GitLab 19.5: a reaction, a reply in the thread and resolving a thread move a
    note's `updated_at`, and only a real edit sets `lastEditedBy`. So the two times are not asked for."""
    assert "lastEditedBy{username}" in ee_merger._GITLAB_NOTES_QUERY
    assert "updatedAt" not in ee_merger._GITLAB_NOTES_QUERY and "createdAt" not in ee_merger._GITLAB_NOTES_QUERY


def test_notes_that_cannot_be_read_merge_nothing(monkeypatch, tmp_path):
    forge = Forge(notes=RuntimeError("timeout"))
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and f"design #7: {BRANCH} not looked at (RuntimeError)" in res["summary"]


@pytest.mark.parametrize("state", ["designing", "proposed", "handing_over"])
def test_a_design_that_is_not_handed_over_is_not_a_target(monkeypatch, tmp_path, state):
    forge = Forge()
    _go(monkeypatch, tmp_path, forge, state=state)
    assert forge.merged == [] and not _swept(forge)


def test_a_hand_over_ends_when_the_designed_issue_is_closed(monkeypatch, tmp_path):
    """After the design reached the default branch the issue is closed. A branch of
    the same name made again later gets no merges without an approval."""
    forge = Forge(parent="closed")
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and "design #7: the issue is closed" in res["summary"] and not _swept(forge)


# ------------------------------------------------------------------ what still needs a person


@pytest.mark.parametrize("paths", [(".gitlab-ci.yml",), ("src/x.py", ".issue-radar-ee/merge.yml"), ("factory.yml",),
                                   ("factory/triage-prompt.md",), (".github/workflows/ci.yml",), (".GitLab-CI.yml",),
                                   ("./factory.yml",), RuntimeError("timeout"), tuple(f"f{i}.py" for i in range(100))])
def test_a_part_that_changes_a_gate_path_needs_a_persons_approval(monkeypatch, tmp_path, paths):
    forge = Forge(paths=paths)
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and "!5: no human approval on the head commit" in res["summary"]
    approved = Forge(["ee-operator"], paths=paths)
    res = _go(monkeypatch, tmp_path, approved)
    assert res["actions"] == [f"merged ee/calc!5 (into {BRANCH}, a step of #7; approved by ee-operator; closes #101)"]
    crew = Forge(["ee-crew-alpha"], paths=paths)
    _go(monkeypatch, tmp_path, crew)
    assert crew.merged == []


def test_the_paths_are_those_of_the_head_that_is_merged(monkeypatch, tmp_path):
    """Read from the merge request's version with the pinned head; no such version: a gate change."""
    forge = Forge()
    real = forge.__call__
    asked = []

    def call(path, *, host, **kw):
        asked.append(path)
        if path.endswith("/versions"):
            return [*VERSIONS, {"id": 100, "head_commit_sha": "f" * 40, "created_at": "2026-11-08T03:00:00.000Z"}]
        return real(path, host=host, **kw)

    _roles(monkeypatch, tmp_path)
    _record(tmp_path, monkeypatch)
    _gitlab(monkeypatch, call)
    res = _run(_ctx(tmp_path))
    assert res["actions"], res["summary"]
    assert any(p.endswith("/merge_requests/5/versions/504") for p in asked)  # the version whose head is HEAD
    assert not any(p.endswith("/versions/100") for p in asked)


def test_a_file_that_only_looks_like_a_gate_path_is_not_one(monkeypatch, tmp_path):
    forge = Forge(paths=("docs/factory.yml", "src/.gitlab-ci.yml.md", "factoryx/a.py"))
    assert _go(monkeypatch, tmp_path, forge)["actions"]


@pytest.mark.parametrize("branch_paths", [(".gitlab-ci.yml",), ("docs/designs/x.md", ".issue-radar-ee/merge.yml"),
                                          RuntimeError("timeout"), tuple(f"f{i}.py" for i in range(100))])
def test_a_feature_branch_that_itself_changes_a_gate_path_gets_no_free_merges(monkeypatch, tmp_path, branch_paths):
    """A crew can push its own CI file straight to the unprotected feature branch; a
    part's own diff then shows nothing. The branch is compared with the default branch."""
    forge = Forge(branch_paths=branch_paths)
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.merged == [] and "!5: no human approval on the head commit" in res["summary"]
    assert "changes a gate path against main" in res["summary"]
    approved = Forge(["ee-operator"], branch_paths=branch_paths)
    assert len(_go(monkeypatch, tmp_path, approved)["actions"]) == 1


def test_an_old_approval_does_not_carry_a_gate_change(monkeypatch, tmp_path):
    forge = Forge(["ee-operator"], at="2026-11-08T04:30:00.000Z", paths=(".gitlab-ci.yml",))  # approved before the last push
    _go(monkeypatch, tmp_path, forge)
    assert forge.merged == []


# ------------------------------------------------------------------ after the merge


def test_only_the_steps_the_persons_note_lists_are_closed(monkeypatch, tmp_path):
    """The crew's text names other issues too (its own, with the marker lines, or
    anyone's): the merger closes none of them."""
    huge = "9" * 5000  # a number no int() should ever be asked to read
    forge = Forge(part={"description": f"Fixes #101, fixes #102, closes #7, resolves #5, fixes #9999, fixes #{huge}"})
    res = _go(monkeypatch, tmp_path, forge)
    assert forge.closed == [("ee-automation", 101)] and res["actions"][0].endswith("closes #101)")


def test_a_part_does_not_touch_the_tracker(monkeypatch, tmp_path):
    """`Redmine #N` in a part's text closes nothing: the tracker is told when the
    design reaches the default branch."""
    forge = Forge(part={"description": "Fixes #101. Redmine #55"})
    called = []
    monkeypatch.setattr(ee_merger, "_after_merge", lambda *a, **kw: called.append(a))
    assert _go(monkeypatch, tmp_path, forge)["actions"] and called == []


def test_a_part_issue_that_cannot_be_closed_does_not_undo_the_merge(monkeypatch, tmp_path):
    forge = Forge()
    real = forge.__call__

    def call(path, *, host, method="GET", body=None, **kw):
        if method == "PUT" and path.endswith("/issues/101"):
            raise ProviderCliError("glab api failed: 403")
        return real(path, host=host, method=method, body=body, **kw)

    _roles(monkeypatch, tmp_path)
    _record(tmp_path, monkeypatch)
    _gitlab(monkeypatch, call)
    res = _run(_ctx(tmp_path))
    assert len(forge.merged) == 1 and "!5: step #101 not closed (ProviderCliError)" in res["summary"]


# ------------------------------------------------------------------ the records, and a run that survives them


def test_records_are_listed_from_well_named_real_files_only(monkeypatch, tmp_path):
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: tmp_path / "data")
    for n in range(1, 4):
        ee_design._write_record({"version": 1, "binding": "calc", "number": n, "id": "a" * 32,
                                 "state": "handed_over" if n != 2 else "proposed", "branch": f"feature/d{n}"})
    d = tmp_path / "data" / "designs" / "calc"
    (d / "notes.txt").write_text("x")
    (d / "9.json").write_text("not json")
    for odd in ("²", "007", "٣", "0", "1e3", "-1"):  # digits that are not a plain number
        (d / f"{odd}.json").write_text(json.dumps({"binding": "calc", "number": 1, "id": "x", "state": "handed_over",
                                                   "branch": "feature/odd"}))
    (d / "8.json").write_text(json.dumps({"binding": "other", "number": 8, "id": "x", "state": "handed_over", "branch": "feature/z"}))
    assert ee_design.handed_over("calc") == [(1, "feature/d1"), (3, "feature/d3")]
    assert ee_design.handed_over("nobody") == []


def test_many_bogus_records_do_not_hide_a_real_design(monkeypatch, tmp_path):
    forge = Forge()
    _roles(monkeypatch, tmp_path)
    _record(tmp_path, monkeypatch, number=7)
    for n in range(1, 7):  # records nobody handed over: no note on their issues
        ee_design._write_record({"version": 1, "binding": "calc", "number": n, "id": "b" * 32, "state": "handed_over",
                                 "branch": f"feature/bogus-{n}"})
    _gitlab(monkeypatch, forge)  # the fake has notes on issue 7 only
    res = _run(_ctx(tmp_path))
    assert len(res["actions"]) == 1 and "not looked at" not in res["summary"]


def test_a_failure_among_the_designs_keeps_what_the_default_branch_merged(monkeypatch, tmp_path):
    forge = Forge(["ee-operator"])
    forge.by_target = {"main": [{"iid": 9}], BRANCH: []}
    forge.details = {9: dict(MR, iid=9, target_branch="main")}
    monkeypatch.setattr(ee_design, "handed_over", lambda binding: (_ for _ in ()).throw(ValueError("boom")))
    res = _go(monkeypatch, tmp_path, forge)
    assert res["outcome"] == "ok" and res["actions"] == ["merged ee/calc!9 (approved by ee-operator)"]
    assert "steps of handed-over designs not looked at (ValueError)" in res["summary"]


def test_a_repository_without_designs_costs_no_extra_forge_call(monkeypatch, tmp_path):
    forge = Forge(["ee-operator"])
    forge.by_target = {"main": [], BRANCH: []}
    asked = []
    real = forge.__call__
    _roles(monkeypatch, tmp_path)
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: tmp_path / "data")
    _gitlab(monkeypatch, lambda path, *, host, **kw: asked.append(path) or real(path, host=host, **kw))
    _run(_ctx(tmp_path))
    assert not [p for p in asked if "protected_branches" in p or "/notes" in p or "compare" in p or p == "graphql"]


# ------------------------------------------------------------------ GitHub


UNSET = object()


class Hub(FakeGitHub):
    def __init__(self, reviews=(), *, notes=None, paths=("src/cart.py",), branch_paths=("docs/designs/x.md",), base=BRANCH,
                 protected=("main",), rules=(), parent="open", grows_from=HEAD, **kw):
        super().__init__(list(reviews), **kw)
        self.grows_from = grows_from  # what the branch and the handed-over commit have in common
        self.notes = [("octo-person", NOTE, AT, AT)] if notes is None else notes
        self.paths, self.branch_paths, self.base = paths, branch_paths, base
        self.protected, self.rules, self.parent = protected, rules, parent
        self.closed: list[int] = []
        self.writes: list[tuple[str, str, dict]] = []
        self.comment_reads: list[tuple[str, object]] = []  # (who read, the page asked for)
        self.comments_page, self.comments_answer = 100, UNSET

    def graphql(self, query, variables, *, role, binding):
        """The issue's comments as GitHub's GraphQL answers them. A fake note is
        "edited" when its two times differ; ``self.notes`` may also hold whole nodes."""
        from kirocrew_ee.issue_radar.backend import identity

        assert query == ee_merger._GITHUB_COMMENTS_QUERY
        assert {k: variables[k] for k in ("owner", "repo", "number")} == {"owner": "ee", "repo": "calc", "number": 7}
        with identity.acting_as(role, binding):
            self.comment_reads.append((self._who(), variables["after"]))
        if isinstance(self.notes, Exception):
            raise self.notes
        if self.comments_answer is not UNSET:
            return self.comments_answer
        nodes = [n if isinstance(n, dict) else _gh_comment(*n) for n in self.notes]
        start = 0 if variables["after"] is None else int(variables["after"])
        end = start + self.comments_page
        return {"data": {"repository": {"issue": {"comments": {
            "pageInfo": {"hasNextPage": end < len(nodes), "endCursor": str(end) if nodes[start:end] else None},
            "nodes": nodes[start:end]}}}}}

    def api(self, path, jq, **kw):
        raw = None
        if path.startswith("repos/ee/calc/pulls?"):
            raw = [{"number": 7}] if f"base={self.base.replace('/', '%2F')}" in path else []
        elif "/rules/branches/" in path:
            raw = [{"type": t} for t in self.rules]
        elif path.startswith("repos/ee/calc/branches?protected=true"):
            raw = [{"name": n} for n in self.protected]
        elif "/issues/7/comments" in path:
            raise AssertionError("the hand-over note is not read over REST")
        elif "/compare/main..." in path:
            raw = {"files": [{"filename": p} for p in self.branch_paths]}
        elif path == f"repos/ee/calc/branches/{BRANCH.replace('/', '%2F')}":
            raw = {"commit": {"sha": TIP}}
        elif f"/compare/{HEAD}...{TIP}" in path:
            raw = {"merge_base_commit": {"sha": self.grows_from}}
        elif "/compare/" in path:
            raw = {"files": [{"filename": p, "previous_filename": "old/" + p} for p in self.paths]}
        elif path == "repos/ee/calc/issues/7":
            raw = {"state": self.parent}
        elif path == "repos/ee/calc/pulls/7":
            raw = dict(self.pr, base={"ref": self.base}, title="Keep the cart", body="Fixes #101, fixes #102")
        if raw is None:
            return super().api(path, jq, **kw)
        self._who()
        out = subprocess.run([JQ, "-c", jq], input=json.dumps(raw), capture_output=True, text=True, check=True)
        return [json.loads(line) for line in out.stdout.splitlines() if line.strip()]

    def write(self, method, path, payload=None, **kw):
        self.writes.append((self._who(), f"{method} {path}", payload))
        if method == "PATCH":
            self.closed.append(int(path.rsplit("/", 1)[1]))
            return {}
        if path.endswith("/merges"):
            self.merged.append((self._who(), f"{method} {path}", payload))
            return {"sha": "m" * 40}
        return super().write(method, path, payload, **kw)


def _gh_comment(who, text, made=AT, edited=AT, **fields):
    """A comment node. Unedited (the two times equal): the four edit fields as
    GitHub answers them for a comment nobody edited; edited: as for a real edit."""
    changed = made != edited
    return {"author": {"__typename": "User", "login": who} if who else None, "body": text,
            "lastEditedAt": edited if changed else None,
            "editor": {"login": "somebody"} if changed else None, "includesCreatedEdit": changed,
            "userContentEdits": {"totalCount": 2 if changed else 0}, **fields}


def _hub(monkeypatch, tmp_path, hub, rules=RULES):
    _roles(monkeypatch, tmp_path, host="github.com", kind="github")
    _record(tmp_path, monkeypatch)
    _github(monkeypatch, hub)
    monkeypatch.setattr(ee_merger, "_gh_graphql", hub.graphql)
    return _run(_ctx(tmp_path, kind="github", host="github.com", rules=rules))


@needs_jq
def test_github_a_part_merges_by_the_call_that_names_the_branch(monkeypatch, tmp_path):
    """`POST /merges` with `base`: a pull request whose base was changed after the
    merger read it still lands on the feature branch, never on the default one."""
    hub = Hub(runs=GH_GREEN, statuses=GH_JENKINS)
    res = _hub(monkeypatch, tmp_path, hub)
    assert res["actions"] == [f"merged ee/calc#7 (into {BRANCH}, a step of #7; green checks, no approval; closes #101)"]
    who, what, payload = hub.merged[0]
    assert who == "ee-merger" and what == "POST repos/ee/calc/merges" and payload["base"] == BRANCH and payload["head"] == hub.pr["head"]["sha"]
    assert not [w for w in hub.writes if "/pulls/" in w[1]]  # never the pull request's own merge call
    assert hub.closed == [101]


@needs_jq
@pytest.mark.parametrize("kw,why", [
    ({"runs": [], "statuses": GH_JENKINS}, "waiting for unit"),
    ({"notes": [("ee-crew-alpha", NOTE, AT, AT)]}, "no hand-over note by a named person"),
    ({"notes": [("octo-person", NOTE, AT, "2026-11-11T12:00:00Z")]}, "no hand-over note by a named person"),  # edited
    ({"paths": (".github/workflows/ci.yml",)}, "no human approval on the head commit"),
    ({"paths": tuple(f"f{i}.py" for i in range(100))}, "no human approval on the head commit"),
    ({"branch_paths": (".github/workflows/ci.yml",)}, "no human approval on the head commit"),
    ({"protected": ("main", BRANCH)}, "is protected"),
    ({"rules": ("pull_request",)}, "is protected"),
    ({"parent": "closed"}, "the issue is closed"),
    ({"grows_from": "b" * 40}, "does not contain the commit that was handed over"),
    ({"grows_from": None}, "does not contain the commit that was handed over"),
])
def test_github_a_part_is_not_merged(monkeypatch, tmp_path, kw, why):
    hub = Hub(**{"runs": GH_GREEN, "statuses": GH_JENKINS, **kw})
    res = _hub(monkeypatch, tmp_path, hub)
    assert hub.merged == [] and why in res["summary"]


def _without(node, key):
    return {k: v for k, v in node.items() if k != key}


@needs_jq
@pytest.mark.parametrize("node", [
    # Rewritten in the second it was made: GitHub records the edit although the two REST times stay equal.
    _gh_comment("octo-person", NOTE, lastEditedAt=AT, editor={"login": "ee-crew-alpha"}, includesCreatedEdit=True,
                userContentEdits={"totalCount": 2}),
    # Any ONE of the four fields saying "edited" is enough.
    _gh_comment("octo-person", NOTE, lastEditedAt=AT),
    _gh_comment("octo-person", NOTE, editor={"login": "ee-crew-alpha"}),
    _gh_comment("octo-person", NOTE, includesCreatedEdit=True),
    _gh_comment("octo-person", NOTE, userContentEdits={"totalCount": 1}),
    # Edited by an account that no longer exists: the editor is null, the time is not.
    _gh_comment("octo-person", NOTE, lastEditedAt="2026-11-11T12:00:00Z", includesCreatedEdit=True,
                userContentEdits={"totalCount": 2}),
    # A field that is missing, null where it must not be, or of another type says nothing: edited.
    _without(_gh_comment("octo-person", NOTE), "lastEditedAt"),
    _without(_gh_comment("octo-person", NOTE), "editor"),
    _without(_gh_comment("octo-person", NOTE), "includesCreatedEdit"),
    _without(_gh_comment("octo-person", NOTE), "userContentEdits"),
    _gh_comment("octo-person", NOTE, includesCreatedEdit=None),
    _gh_comment("octo-person", NOTE, includesCreatedEdit=0),
    _gh_comment("octo-person", NOTE, userContentEdits=None),
    _gh_comment("octo-person", NOTE, userContentEdits={}),
    _gh_comment("octo-person", NOTE, userContentEdits={"totalCount": None}),
    _gh_comment("octo-person", NOTE, userContentEdits={"totalCount": False}),
    _gh_comment("octo-person", NOTE, userContentEdits={"totalCount": "0"}),
    _gh_comment("octo-person", NOTE, userContentEdits={"totalCount": 0.0}),
    # GraphQL gives a bot's login without "[bot]": an App named like the person is not the person.
    _gh_comment("octo-person", NOTE, author={"__typename": "Bot", "login": "octo-person"}),
    _gh_comment("octo-person", NOTE, author={"__typename": "Mannequin", "login": "octo-person"}),
    _gh_comment("octo-person", NOTE, author={"__typename": "Organization", "login": "octo-person"}),
    _gh_comment("octo-person", NOTE, author={"login": "octo-person"}),  # the kind is not said
    _gh_comment("octo-person", NOTE, author={"__typename": "User", "login": None}),
    # The author is gone: nobody named wrote it.
    _gh_comment(None, NOTE),
])
def test_github_a_comment_github_records_as_edited_is_no_hand_over(monkeypatch, tmp_path, node):
    hub = Hub(runs=GH_GREEN, statuses=GH_JENKINS, notes=[node])
    res = _hub(monkeypatch, tmp_path, hub)
    assert not hub.merged and "design #7: no hand-over note by a named person" in res["summary"]


@needs_jq
def test_github_the_comments_are_read_by_the_read_account_and_through_every_page(monkeypatch, tmp_path):
    hub = Hub(runs=GH_GREEN, statuses=GH_JENKINS,
              notes=[("somebody-else", "a question"), ("somebody-else", "more"), ("octo-person", NOTE)])
    hub.comments_page = 1
    res = _hub(monkeypatch, tmp_path, hub)
    assert len(hub.merged) == 1 and "not looked at" not in res["summary"]
    assert [after for _who, after in hub.comment_reads] == [None, "1", "2"]
    assert {who for who, _after in hub.comment_reads} == {"ee-automation"}  # the app's read account, never a crew


PAGE = {"hasNextPage": False, "endCursor": None}


@needs_jq
@pytest.mark.parametrize("answer", [
    None, [], "x",
    {"errors": [{"type": "NOT_FOUND", "message": "Could not resolve to an Issue"}], "data": {"repository": {"issue": None}}},
    {"errors": [{"message": "a field could not be read"}],  # errors next to data that looks complete
     "data": {"repository": {"issue": {"comments": {"pageInfo": PAGE, "nodes": [_gh_comment("octo-person", NOTE)]}}}}},
    {"data": None}, {"data": {"repository": None}}, {"data": {"repository": {"issue": None}}},  # also: #7 is a pull request
    {"data": {"repository": {"issue": {"comments": None}}}},
    {"data": {"repository": {"issue": {"comments": {"nodes": [_gh_comment("octo-person", NOTE)]}}}}},  # no pageInfo
    {"data": {"repository": {"issue": {"comments": {"pageInfo": PAGE, "nodes": None}}}}},
    {"data": {"repository": {"issue": {"comments": {"pageInfo": PAGE, "nodes": [None]}}}}},  # a node GitHub could not give
    {"data": {"repository": {"issue": {"comments": {"pageInfo": PAGE, "nodes": [_gh_comment("octo-person", None)]}}}}},
    {"data": {"repository": {"issue": {"comments": {"pageInfo": PAGE, "nodes": [{**_gh_comment("octo-person", NOTE), "author": "octo-person"}]}}}}},
    {"data": {"repository": {"issue": {"comments": {"pageInfo": {"hasNextPage": True, "endCursor": None}, "nodes": []}}}}},
    {"data": {"repository": {"issue": {"comments": {"pageInfo": {"hasNextPage": True, "endCursor": "1"}, "nodes": []}}}}},  # never ends
])
def test_github_comments_answered_in_another_shape_merge_nothing(monkeypatch, tmp_path, answer):
    hub = Hub(runs=GH_GREEN, statuses=GH_JENKINS)
    hub.comments_answer = answer
    res = _hub(monkeypatch, tmp_path, hub)
    assert not hub.merged and f"design #7: {BRANCH} not looked at (ValueError)" in res["summary"]
    assert len(hub.comment_reads) <= ee_merger._GITHUB_COMMENT_PAGES


def test_github_the_query_asks_githubs_edit_fields_and_no_times():
    q = ee_merger._GITHUB_COMMENTS_QUERY
    assert all(f in q for f in ("lastEditedAt", "editor{login}", "includesCreatedEdit", "userContentEdits(first:1){totalCount}",
                                "author{__typename login}", "body", "comments(first:100,after:$after)"))
    assert "createdAt" not in q and "updatedAt" not in q


class _Proc:
    def __init__(self, returncode=0, stdout=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, ""


def test_the_graphql_read_through_gh(monkeypatch):
    from kirocrew_ee.issue_radar.backend import github_client_cli, identity

    seen = []

    def run(argv, *, timeout, **_kw):
        seen.append((identity.current_role(), argv))
        return _Proc(0, '{"data": {"x": 1}}')

    monkeypatch.setattr(github_client_cli, "_gh_run", run)
    got = ee_merger._gh_graphql("query{x}", {"owner": "ee", "repo": "calc", "number": 7, "after": None}, role="automation", binding="calc")
    assert got == {"data": {"x": 1}}
    # Text as -f, the number as -F (typed), a null variable left out; read as the role asked for.
    assert seen == [("automation", ["gh", "api", "graphql", "-f", "query=query{x}", "-f", "owner=ee", "-f", "repo=calc", "-F", "number=7"])]
    ee_merger._gh_graphql("query{x}", {"after": "abc"}, role="automation", binding=None)
    assert seen[-1][1][-2:] == ["-f", "after=abc"]
    for proc in (_Proc(1, '{"data": {"x": 1}, "errors": [{"message": "no"}]}'), _Proc(0, "not json"), _Proc(0, '{"data": 1} trailing')):
        monkeypatch.setattr(github_client_cli, "_gh_run", lambda argv, *, timeout, proc=proc, **_kw: proc)
        with pytest.raises(ValueError):
            ee_merger._gh_graphql("query{x}", {}, role="automation", binding=None)


@needs_jq
def test_github_a_renamed_gate_file_is_seen(monkeypatch, tmp_path):
    hub = Hub(runs=GH_GREEN, statuses=GH_JENKINS, paths=("ci.yml",))
    hub.api_real = hub.api
    res = _hub(monkeypatch, tmp_path, hub)
    assert res["actions"]  # old/ci.yml -> ci.yml: neither is a gate path
    hub = Hub(runs=GH_GREEN, statuses=GH_JENKINS, paths=("workflows/ci.yml",))
    hub.paths = ("x.yml",)
    real = hub.api

    def api(path, jq, **kw):
        if "/compare/feature" in path:
            raw = {"files": [{"filename": "ci/x.yml", "previous_filename": ".github/workflows/x.yml"}]}
            out = subprocess.run([JQ, "-c", jq], input=json.dumps(raw), capture_output=True, text=True, check=True)
            return [json.loads(line) for line in out.stdout.splitlines() if line.strip()]
        return real(path, jq, **kw)

    hub.api = api
    res = _hub(monkeypatch, tmp_path, hub)
    assert hub.merged == [] and "no human approval on the head commit" in res["summary"]


@needs_jq
def test_github_without_an_approval_nothing_failed_is_not_enough(monkeypatch, tmp_path):
    """A repository whose rule names no check: a part still needs a check that passed."""
    hub = Hub(runs=[], statuses=[])
    res = _hub(monkeypatch, tmp_path, hub, rules=RULES.replace("  checks: [unit, ci/jenkins/pr-merge]\n", ""))
    assert hub.merged == [] and "#7: no check succeeded on the head commit" in res["summary"]


@needs_jq
@pytest.mark.parametrize("reviews,merged", [
    ([], False), ([_gh_review(1, "ee-crew-alpha")], False), ([_gh_review(1, "octo-person")], True),
])
def test_github_the_final_pull_request_needs_a_named_persons_approval(monkeypatch, tmp_path, reviews, merged):
    hub = Hub(reviews, runs=GH_GREEN, statuses=GH_JENKINS, base="main")
    res = _hub(monkeypatch, tmp_path, hub)
    assert bool(hub.merged) is merged
    if merged:
        assert res["actions"] == ["merged ee/calc#7 (approved by octo-person)"]
        assert "PUT repos/ee/calc/pulls/7/merge" in hub.merged[0][1]
    else:
        assert "#7: no human approval on the head commit" in res["summary"]

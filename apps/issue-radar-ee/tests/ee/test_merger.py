"""EE merger: only a person's approval of the head commit lands a change, and only
the merger merges (#27, design v0.1 T8).

The forge answers below are recorded shapes: GitLab 19.5 CE on the workshop stand
(``approved_by[].approved_at``, ``versions``, pipeline ``jobs``, commit
``statuses``) and GitHub REST answers (pulls, reviews, check-runs, statuses), cut
down to the fields the merger reads. The GitHub fake runs the merger's own
``--jq`` projections over them with ``jq``, as ``gh api --jq`` does."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_merger, ee_steps, identity

OWN = {"ee-automation", "ee-crew-alpha", "ee-merger"}
HEAD = "4b1e" + "0" * 36
OLD = "9f00" + "0" * 36
PUSHED = "2026-11-08T05:00:00.000Z"
VERSIONS = [{"id": 504, "head_commit_sha": HEAD, "created_at": PUSHED},
            {"id": 503, "head_commit_sha": OLD, "created_at": "2026-11-08T04:00:00.000Z"}]
MR = {"iid": 1, "state": "opened", "sha": HEAD, "target_branch": "main", "draft": False, "detailed_merge_status": "mergeable",
      "head_pipeline": {"id": 35, "sha": HEAD, "status": "success", "source": "merge_request_event",
                        "user": {"username": "ee-crew-alpha"}}, "title": "t", "description": ""}
JOBS = [{"id": 97, "name": "unit", "status": "success", "allow_failure": False}]
#: The people of these tests: the binding's humans (T22: only named people count).
PEOPLE = ("ee-operator", "octo-person", "drive-by")
LEGACY = ee_merger.Rule(pipeline="not_failed", approvers=PEOPLE)
RULE = ee_merger.Rule(approvers=PEOPLE)


@pytest.fixture(autouse=True)
def _past_logins(tmp_path, monkeypatch):
    ee_merger._warned.clear()
    path = tmp_path / "own-logins.json"
    monkeypatch.setattr(ee_merger, "_past_logins_path", lambda: path)
    return path


def _appr(*logins, at="2026-11-08T05:10:00.000Z"):
    return {"approved_by": [{"user": {"username": u}, "approved_at": at} for u in logins]}


def _status(i, name, status, author="jenkins-person", **kw):
    return {"id": i, "name": name, "status": status, "allow_failure": False, "pipeline_id": 36,
            "author": {"username": author}, **kw}


def _gl(mr=MR, approvals=None, versions=VERSIONS, jobs=JOBS, statuses=(), rule=LEGACY, target=None):
    return ee_merger.gitlab_ready(mr, approvals if approvals is not None else _appr("ee-operator"), list(versions),
                                  list(jobs), list(statuses), OWN, rule, target)


# ── GitLab readiness ─────────────────────────────────────────────────────────


def test_a_crew_approving_its_own_work_does_not_count():
    assert _gl(approvals=_appr("ee-crew-alpha")) == (False, "no human approval on the head commit")
    # GitLab project/group access-token users are bots, not people
    assert _gl(approvals=_appr("project_12_bot_3f1c"))[0] is False


def test_a_person_approving_makes_it_mergeable():
    assert _gl(approvals=_appr("ee-crew-alpha", "ee-operator")) == (True, "ok")


def test_gitlab_an_approval_before_the_last_push_does_not_count():
    # GitLab CE keeps approvals across a push; the newest version is the push.
    stale = _appr("ee-operator", at="2026-11-08T04:30:00.000Z")
    assert _gl(approvals=stale) == (False, "no human approval on the head commit")
    no_time = {"approved_by": [{"user": {"username": "ee-operator"}}]}
    assert _gl(approvals=no_time)[0] is False


def test_gitlab_waits_until_the_head_is_a_recorded_version():
    assert _gl(versions=VERSIONS[1:]) == (False, "waiting for GitLab to record the head commit")


def test_a_failed_or_running_pipeline_blocks():
    for status in ("failed", "running"):
        mr = {**MR, "head_pipeline": {**MR["head_pipeline"], "status": status}}
        assert _gl(mr=mr)[0] is False
    # a pipeline of an older commit is not the head's
    assert _gl(mr={**MR, "head_pipeline": {**MR["head_pipeline"], "id": 34, "sha": OLD}})[0] is False
    # rule pipeline: success needs one; not_failed (the old sweep) does not
    assert _gl(mr={**MR, "head_pipeline": None}, jobs=[], rule=RULE) == (False, "waiting for a pipeline")
    assert _gl(mr={**MR, "head_pipeline": None}, jobs=[]) == (True, "ok")


def test_a_draft_or_conflict_blocks():
    assert _gl(mr={**MR, "draft": True}) == (False, "draft")
    assert _gl(mr={**MR, "detailed_merge_status": "conflict"})[0] is False


def test_gitlab_a_missing_required_check_is_waited_for():
    rule = ee_merger.Rule(checks=("unit", "ci/jenkins/pr-merge"), approvers=PEOPLE)
    assert _gl(rule=rule) == (False, "waiting for ci/jenkins/pr-merge")
    assert _gl(rule=rule, statuses=[_status(99, "ci/jenkins/pr-merge", "success")]) == (True, "ok")
    # a required job allowed to fail did not succeed
    assert _gl(rule=rule, jobs=[{**JOBS[0], "status": "failed", "allow_failure": True}],
               statuses=[_status(99, "ci/jenkins/pr-merge", "success")]) == (False, "check unit did not succeed")


def test_gitlab_a_failed_outside_status_blocks():
    statuses = [_status(99, "ci/jenkins/pr-merge", "failed")]
    assert _gl(statuses=statuses) == (False, "check ci/jenkins/pr-merge failed")
    assert _gl(statuses=[_status(99, "ci/jenkins/pr-merge", "failed", allow_failure=True)]) == (True, "ok")
    # the latest status of a name wins
    assert _gl(statuses=[*statuses, _status(120, "ci/jenkins/pr-merge", "success")]) == (True, "ok")


def test_gitlab_a_crew_cannot_fake_a_green_check():
    rule = ee_merger.Rule(checks=("unit", "ci/jenkins/pr-merge"), approvers=PEOPLE)
    faked = [_status(150, "ci/jenkins/pr-merge", "success", author="ee-crew-alpha"),
             _status(151, "unit", "success", author="ee-operator")]
    failed_job = [{**JOBS[0], "status": "failed"}]
    # a crew's own status does not count; a status never overrides a pipeline job
    assert _gl(rule=rule, statuses=faked) == (False, "waiting for ci/jenkins/pr-merge")
    assert _gl(jobs=failed_job, statuses=faked) == (False, "check unit failed")


# Recorded on the stand GitLab (19.5 CE, ee-probe/calc, 2026-11-08, T7b), cut down.
# ee-crew-alpha pushed "[skip ci]" (GitLab made skipped pipelines with no job),
# opened !4, posted a success status; ee-operator approved. The status joined the
# skipped merge-request pipeline and turned it success.
SKIP_SHA = "98967665b62afa8577a765a7a506290b0f4a920e"
SKIP_MR = {"iid": 4, "state": "opened", "sha": SKIP_SHA, "target_branch": "main", "draft": False,
           "detailed_merge_status": "mergeable", "title": "T7b probe", "description": "",
           "head_pipeline": {"id": 271, "sha": SKIP_SHA, "status": "success", "source": "merge_request_event",
                             "user": {"username": "ee-crew-alpha"}}}
SKIP_VERSIONS = [{"id": 526, "head_commit_sha": SKIP_SHA, "created_at": "2026-11-08T07:22:23.069Z"}]
SKIP_APPROVALS = {"approved_by": [{"user": {"username": "ee-operator"}, "approved_at": "2026-11-08T07:22:42.371Z"}]}
SKIP_STATUSES = [{"id": 1103, "name": "t7b-fake-ci", "status": "success", "allow_failure": False,
                  "pipeline_id": 271, "author": {"username": "ee-crew-alpha"}}]
# !6: the branch deletes .gitlab-ci.yml, so no pipeline; the crew's status made an
# "external" one.
EXTERNAL_PIPELINE = {"id": 274, "sha": SKIP_SHA, "status": "success", "source": "external",
                     "user": {"username": "ee-crew-alpha"}}


def _skip(mr=SKIP_MR, jobs=(), rule=RULE):
    return ee_merger.gitlab_ready(mr, SKIP_APPROVALS, SKIP_VERSIONS, list(jobs), SKIP_STATUSES, OWN, rule, "main")


@pytest.mark.parametrize("rule", [RULE, LEGACY], ids=["success", "not_failed"])
def test_gitlab_skip_ci_and_a_crew_status_is_not_a_green_pipeline(rule):
    """T8 review finding 1: before T7b this answered (True, "ok")."""
    assert _skip(rule=rule) == (False, "no CI job ran on the head commit (CI skipped)")
    # the same with the pipeline still skipped (no status posted yet)
    skipped = {**SKIP_MR, "head_pipeline": {**SKIP_MR["head_pipeline"], "status": "skipped"}}
    assert _skip(mr=skipped, rule=rule)[0] is False


@pytest.mark.parametrize("rule", [RULE, LEGACY], ids=["success", "not_failed"])
def test_gitlab_an_external_pipeline_a_crew_made_does_not_count(rule):
    mr = {**SKIP_MR, "head_pipeline": EXTERNAL_PIPELINE}
    assert _skip(mr=mr, rule=rule) == (False, "waiting for a pipeline that a push or a person started")


def test_gitlab_outside_ci_without_a_ci_file_still_merges():
    """Review of T7b, finding 2: a project whose only CI is an outside one (Jenkins
    posting statuses, so its pipeline is ``external``, made by Jenkins's account)."""
    hp = {**EXTERNAL_PIPELINE, "user": {"username": "jenkins-person"}}
    jenkins = [{"id": 1200, "name": "ci/jenkins/pr-merge", "status": "success", "allow_failure": False,
                "pipeline_id": 274, "author": {"username": "jenkins-person"}}]
    ready = ee_merger.gitlab_ready({**SKIP_MR, "head_pipeline": hp}, SKIP_APPROVALS, SKIP_VERSIONS, [],
                                   [*jenkins, *SKIP_STATUSES], OWN, RULE, "main")
    assert ready == (True, "ok")
    # only a crew's status in it: no CI work
    only_crew = ee_merger.gitlab_ready({**SKIP_MR, "head_pipeline": hp}, SKIP_APPROVALS, SKIP_VERSIONS, [],
                                       SKIP_STATUSES, OWN, RULE, "main")
    assert only_crew == (False, "no CI job ran on the head commit (CI skipped)")


def test_gitlab_a_bridge_only_pipeline_counts():
    """Review of T7b, finding 1: trigger jobs come from pipelines/:id/bridges."""
    bridge = [{"id": 1300, "name": "deploy-child", "status": "success", "allow_failure": False}]
    assert _skip(jobs=bridge) == (True, "ok")


@pytest.mark.parametrize("hp", [
    {"id": 9, "sha": HEAD, "status": "success", "user": {"username": "ee-operator"}},  # no source
    {"id": 9, "sha": HEAD, "status": "success", "source": "api"},  # no user
    {"id": 9, "sha": HEAD, "status": "success", "source": "api", "user": {"username": ""}},
])
def test_a_head_pipeline_answer_missing_fields_does_not_count(hp):
    """Review of T7b, finding 3: fail closed when GitLab leaves a field out."""
    assert _gl(mr={**MR, "head_pipeline": hp}, rule=RULE)[0] is False
    assert _gl(mr={**MR, "head_pipeline": hp}, rule=LEGACY)[0] is False


def test_not_failed_does_not_pass_a_crew_pipeline_hiding_a_failed_one():
    """Review of T7b, finding 7: under not_failed a newer api pipeline a crew
    started is not "no pipeline"."""
    hp = {"id": 40, "sha": HEAD, "status": "success", "source": "api", "user": {"username": "ee-crew-alpha"}}
    assert _gl(mr={**MR, "head_pipeline": hp}) == (False, "waiting for a pipeline that a push or a person started")


def test_gitlab_a_real_ci_job_on_the_head_still_counts():
    # !5 on the stand: "git push -o ci.skip" skipped only the push pipeline; the
    # merge-request pipeline ran job "check" (its user is the crew that pushed).
    jobs = [{"id": 1104, "name": "check", "status": "success", "allow_failure": False}]
    assert _skip(jobs=jobs) == (True, "ok")
    only_manual = [{"id": 1105, "name": "deploy", "status": "manual", "allow_failure": True}]
    assert _skip(jobs=only_manual) == (False, "no CI job succeeded on the head commit")


@pytest.mark.parametrize("source, by, counts", [
    ("api", "ee-crew-alpha", False),  # a crew started it by hand, with its own variables
    ("web", "ee-automation", False),
    ("trigger", "ee-operator", True),  # a person did
    ("push", "ee-crew-alpha", True),  # the repository's CI for the crew's push
    ("merge_request_event", "ee-crew-alpha", True),
    ("external", "jenkins-person", False),
])
def test_who_started_the_head_pipeline(source, by, counts):
    hp = {"id": 9, "sha": HEAD, "status": "success", "source": source, "user": {"username": by}}
    ok, why = _gl(mr={**MR, "head_pipeline": hp}, rule=RULE)
    assert ok is counts, why


def test_the_step_merges_only_into_the_default_branch():
    assert _gl(mr={**MR, "target_branch": "release"}, target="main")[0] is False


def test_approvers_and_count_from_the_rule():
    two = ee_merger.Rule(approvals=2, pipeline="not_failed", approvers=(*PEOPLE, "lead"))
    assert _gl(rule=two) == (False, "1 of 2 human approvals on the head commit")
    assert _gl(rule=two, approvals=_appr("ee-operator", "lead"))[0] is True
    only_lead = ee_merger.Rule(approvers=("Lead",), pipeline="not_failed")
    assert _gl(rule=only_lead)[0] is False
    assert _gl(rule=only_lead, approvals=_appr("lead"))[0] is True


def test_redmine_references_are_found():
    assert ee_merger._REF.findall("Implements Redmine #12 and redmine#3") == ["12", "3"]


# ── GitHub readiness ─────────────────────────────────────────────────────────

PR = {"number": 5, "state": "open", "merged": False, "draft": False, "mergeable": True, "mergeable_state": "clean", "sha": HEAD, "base": "main"}


def _review(i, login, state="APPROVED", commit=HEAD, association="MEMBER"):
    return {"id": i, "state": state, "commit_id": commit, "login": login, "association": association}


def _ghr(pr=PR, reviews=None, runs=(), statuses=(), rule=RULE):
    reviews = [_review(1, "octo-person")] if reviews is None else reviews
    return ee_merger.github_ready(pr, reviews, list(runs), list(statuses), OWN, rule, "main")


def test_github_no_human_approval():
    assert _ghr(reviews=[_review(1, "ee-crew-alpha")]) == (False, "no human approval on the head commit")
    assert _ghr(reviews=[_review(1, "octo-person", "COMMENTED")])[0] is False
    # anyone may review a public repository: an outsider or an app does not count
    assert _ghr(reviews=[_review(1, "drive-by", association="CONTRIBUTOR")])[0] is False
    assert _ghr(reviews=[_review(1, "helper[bot]", association="NONE")])[0] is False


def test_github_an_approval_of_an_older_commit_does_not_count():
    assert _ghr(reviews=[_review(1, "octo-person", commit=OLD)]) == (False, "no human approval on the head commit")
    # a later request for changes replaces an approval
    later = [_review(1, "octo-person"), _review(2, "octo-person", "CHANGES_REQUESTED")]
    assert _ghr(reviews=later)[0] is False
    assert _ghr()[0] is True


def test_github_a_missing_required_check_is_waited_for():
    rule = ee_merger.Rule(checks=("unit",), approvers=PEOPLE)
    assert _ghr(rule=rule) == (False, "waiting for unit")
    running = [{"id": 3, "name": "unit", "status": "in_progress", "conclusion": None, "app": "github-actions"}]
    assert _ghr(rule=rule, runs=running) == (False, "waiting for unit")
    done = [{"id": 4, "name": "unit", "status": "completed", "conclusion": "success", "app": "github-actions"}]
    assert _ghr(rule=rule, runs=done) == (True, "ok")


def test_github_a_failed_outside_status_blocks():
    def st(state, i=1, creator="jenkins-person"):
        return {"id": i, "context": "ci/jenkins/pr-merge", "state": state, "creator": creator}

    assert _ghr(statuses=[st("failure")]) == (False, "check ci/jenkins/pr-merge failed")
    assert _ghr(statuses=[st("pending")])[0] is False
    assert _ghr(statuses=[st("success")]) == (True, "ok")
    # a crew's later "success" neither hides the failure nor counts
    assert _ghr(statuses=[st("failure"), st("success", 2, "ee-crew-alpha")])[0] is False
    rule = ee_merger.Rule(checks=("ci/jenkins/pr-merge",), approvers=PEOPLE)
    assert _ghr(rule=rule, statuses=[st("success", 2, "ee-crew-alpha")]) == (False, "waiting for ci/jenkins/pr-merge")


def test_github_a_draft_or_blocked_state():
    assert _ghr(pr={**PR, "draft": True}) == (False, "draft")
    assert _ghr(pr={**PR, "mergeable_state": "dirty"})[0] is False
    assert _ghr(pr={**PR, "base": "dev"})[0] is False
    assert _ghr(pr={}) == (False, "unreadable")


# ── the rule file ────────────────────────────────────────────────────────────

RULES = """\
version: 1
merge:
  approvals: 1
  checks: [unit, ci/jenkins/pr-merge]
  pipeline: success
  method: squash
  delete_branch: true
"""


def test_the_rule_file_is_parsed():
    rule = ee_merger.parse_rule(RULES, "gitlab")
    assert rule == ee_merger.Rule(checks=("unit", "ci/jenkins/pr-merge"), method="squash")


@pytest.mark.parametrize("text", [
    "", "version: 2\nmerge: {}\n", "version: 1\nmerge: {approvals: 0}\n", "version: 1\nmerge: {colour: red}\n",
    "version: 1\nmerge: {method: rebase}\n", "version: 1\nmerge: {checks: unit}\n", "[: not yaml",
    "version: 1\nmerge: {pipeline: always}\n", "version: 1\nmerge: {approvals: true}\n", "version: true\nmerge: {}\n",
])
def test_an_invalid_rule_file_is_refused(text):
    with pytest.raises(ee_merger.RulesMissing):
        ee_merger.parse_rule(text, "gitlab")  # rebase is GitHub only


def test_a_rule_file_that_links_out_of_the_checkout_is_refused(tmp_path):
    wt = tmp_path / "wt"
    (wt / ".issue-radar-ee").mkdir(parents=True)
    (tmp_path / "outside.yml").write_text(RULES)
    (wt / ".issue-radar-ee" / "merge.yml").symlink_to(tmp_path / "outside.yml")
    with pytest.raises(ee_merger.RulesMissing):
        ee_merger.load_rule(wt, ".issue-radar-ee/merge.yml", "gitlab")


# ── the step and the old sweep, under the broker's roles ─────────────────────

HOST = "gitlab.example.test"
GH = "github.com"


def _roles(monkeypatch, tmp_path, *, merger=True, host=HOST, kind="gitlab", project="ee/calc", humans=True):
    monkeypatch.setenv("IR_EE_IDENTITIES", str(tmp_path / "identities.json"))
    (tmp_path / "home").mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "data" / "roles.json")
    s = tmp_path / "s"
    s.mkdir(exist_ok=True)
    refs = ["auto", "alpha"] + (["calc-merger"] if merger else [])
    for ref in refs:
        (s / ref).write_text(f"tok-{ref}")
        os.chmod(s / ref, 0o600)
    ee_creds.save_roles({
        "secret_dirs": [str(s)],
        "credentials": {r: {"kind": "file", "path": str(s / r)} for r in refs},
        "forges": {"stand": {"kind": kind, "host": host, "roles": {"automation": "auto"}}},
        "bindings": {"calc": {"forge": "stand", "project": project,
                              "roles": {"merger": "calc-merger"} if merger else {},
                              "crews": {"c_1": "alpha"}, **({"humans": list(PEOPLE)} if humans else {})}},
    })


LOGINS = {"tok-auto": "ee-automation", "tok-alpha": "ee-crew-alpha", "tok-calc-merger": "ee-merger"}


class FakeGitLab:
    def __init__(self, approvers, unreadable=(), mr=None, jobs=JOBS, statuses=(), at="2026-11-08T05:10:00.000Z",
                 broken_iid=None):
        self.approvers = approvers
        self.unreadable = set(unreadable)
        self.mr = dict(MR, **(mr or {}))
        self.jobs, self.statuses, self.at = list(jobs), list(statuses), at
        self.broken_iid = broken_iid
        self.mrs = [{"iid": 1}] if broken_iid is None else [{"iid": broken_iid}, {"iid": 1}]
        self.merged: list[tuple[str, dict]] = []
        self.reads: set[str] = set()
        self.listed: list[str] = []

    def __call__(self, path, *, host, method="GET", body=None, **_kw):
        from kirocrew_ee.issue_radar.backend import gitlab_client

        login = LOGINS[gitlab_client._glab_env(host)["GITLAB_TOKEN"]]
        if path == "user":
            if login in self.unreadable:
                raise RuntimeError("glab down")
            return {"username": login}
        if method == "GET":
            self.reads.add(login)
        if self.broken_iid is not None and f"/merge_requests/{self.broken_iid}/" in path + "/":
            raise RuntimeError("timeout")
        if "/merge_requests?state=opened" in path:
            self.listed.append(path)
            return self.mrs
        if path == "projects/ee%2Fcalc":
            return {"default_branch": "main"}
        if path.endswith("/approvals"):
            return _appr(*self.approvers, at=self.at)
        if path.endswith("/versions"):
            return VERSIONS
        if path.endswith("/jobs"):
            return self.jobs
        if path.endswith("/bridges"):
            return []
        if path.endswith("/statuses"):
            return self.statuses
        if path.endswith("/merge"):
            self.merged.append((login, body))
            return {"state": "merged"}
        return self.mr

    @property
    def merged_by(self):
        return [who for who, _ in self.merged]


def _sweep(monkeypatch, fake):
    from kirocrew_ee.issue_radar.backend import gitlab_client

    monkeypatch.setattr(gitlab_client, "_glab_api", fake)
    monkeypatch.setattr(
        ee_merger.store,
        "list_connected_repos",
        lambda: [{"provider": "gitlab", "host": HOST, "owner": "ee", "repo": "calc"}],
    )
    monkeypatch.setattr(ee_merger.redmine_tracker, "binding_for", lambda *a: None)
    return ee_merger.sweep_once()


def test_a_person_approved_mr_is_merged_by_the_bindings_merger(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, fake) == ["merged ee/calc!1 (approved by ee-operator)"]
    assert fake.merged == [("ee-merger", {"sha": HEAD, "should_remove_source_branch": True, "squash": False})]
    assert fake.reads == {"ee-automation"}


@pytest.mark.parametrize("state", ["merged", "closed", "locked", None])
def test_an_mr_merged_or_closed_since_the_list_is_left_alone(monkeypatch, tmp_path, state):
    """T22: the list says opened, the fresh read does not: never merged (again)."""
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"], mr={"state": state})
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged == []
    assert ee_merger.gitlab_ready(fake.mr, _appr("ee-operator"), VERSIONS, JOBS, [], OWN, LEGACY) == (
        False, f"already {state or 'not open'}")


def test_two_gateways_merge_one_mr_once(monkeypatch, tmp_path):
    """T22: the merger switch was left on on the second gateway too. Both sweep the
    same approved MR; the first merges it, the second finds it merged and leaves it."""
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"])
    real_call = fake.__call__

    class Forge:
        def __call__(self, path, **kw):
            out = real_call(path, **kw)
            if path.endswith("/merge"):
                fake.mr["state"] = "merged"  # what GitLab answers to every later read
            return out

    first = _sweep(monkeypatch, Forge())
    second = _sweep(monkeypatch, Forge())
    assert first == ["merged ee/calc!1 (approved by ee-operator)"] and second == []
    assert fake.merged == [("ee-merger", {"sha": HEAD, "should_remove_source_branch": True, "squash": False})]


def test_the_old_sweep_merges_only_into_the_default_branch(monkeypatch, tmp_path):
    """T8 security review 1: an approved MR into another branch is not the old
    sweep's to merge."""
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"], mr={"target_branch": "release"})
    assert _sweep(monkeypatch, fake) == [] and fake.merged == []
    assert fake.listed and all("&target_branch=main" in p for p in fake.listed)


def test_the_old_sweep_says_once_why_it_skips_a_repository(monkeypatch, tmp_path, caplog):
    _roles(monkeypatch, tmp_path, merger=False)  # no merger account of its own (#568: never automation)
    fake = FakeGitLab(["ee-operator"])
    with caplog.at_level("WARNING", logger="kirocrew.app.issue-radar.merger"):
        for _ in range(3):
            assert _sweep(monkeypatch, fake) == []
    said = [r for r in caplog.records if "has no account of its own" in r.getMessage()]
    assert len(said) == 1 and fake.merged == []


def test_a_crew_approval_merges_nothing(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-crew-alpha"])
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged_by == []


def test_the_old_sweep_ignores_an_approval_before_the_last_push(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"], at="2026-11-08T04:30:00.000Z")
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged_by == []


def test_an_unreadable_own_login_merges_nothing(monkeypatch, tmp_path):
    # The crew's login is unknown, so its approval would look like a person's.
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-crew-alpha"], unreadable={"ee-crew-alpha"})
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged_by == []


def test_a_crew_removed_from_the_role_store_is_still_not_a_person(monkeypatch, tmp_path, _past_logins):
    """T8 review finding 3: a login the app's accounts had in an earlier run stays
    one of ours after its crew is retired from roles.json."""
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-crew-alpha"])
    assert _sweep(monkeypatch, fake) == []
    assert "ee-crew-alpha" in json.loads(_past_logins.read_text())["hosts"][HOST]
    assert oct(_past_logins.stat().st_mode & 0o777) == "0o600"
    roles = ee_creds.load_roles()
    roles["bindings"]["calc"]["crews"] = {}
    ee_creds.save_roles(roles)
    assert ("crew:c_1", "calc") not in identity.own_accounts(HOST)
    assert _sweep(monkeypatch, fake) == [] and fake.merged_by == []
    # a person's approval still merges
    assert _sweep(monkeypatch, FakeGitLab(["ee-operator"])) == ["merged ee/calc!1 (approved by ee-operator)"]


def test_a_crew_whose_token_was_revoked_does_not_stop_the_merger(monkeypatch, tmp_path, _past_logins):
    """T15b: a retired crew still mapped to a revoked token. Its login was read in
    an earlier run and recorded for its credential reference; the merger uses that
    and goes on, and the crew's approval still does not count as a person's."""
    _roles(monkeypatch, tmp_path)
    assert _sweep(monkeypatch, FakeGitLab(["ee-crew-alpha"])) == []
    assert json.loads(_past_logins.read_text())["refs"][HOST]["alpha"] == "ee-crew-alpha"
    revoked = {"ee-crew-alpha"}  # its token now answers 401
    fake = Rejecting(["ee-crew-alpha"], unreadable=revoked)
    assert _sweep(monkeypatch, fake) == [] and fake.merged_by == []
    assert _sweep(monkeypatch, Rejecting(["ee-operator"], unreadable=revoked)) == [
        "merged ee/calc!1 (approved by ee-operator)"]
    # Any other failure (a timeout, a 5xx) may hide a re-pointed reference: nothing merged.
    down = FakeGitLab(["ee-operator"], unreadable=revoked)
    assert _sweep(monkeypatch, down) == [] and down.merged_by == []
    # A new secret for the reference: its recorded login is forgotten.
    ee_merger.forget_ref_login("alpha")
    assert "alpha" not in json.loads(_past_logins.read_text())["refs"][HOST]
    fresh = Rejecting(["ee-operator"], unreadable=revoked)
    assert _sweep(monkeypatch, fresh) == [] and fresh.merged_by == []


class Rejecting(FakeGitLab):
    """The forge rejects the unreadable accounts' tokens (401), as for a revoked token."""

    def __call__(self, path, *, host, **kw):
        from kirocrew_ee.issue_radar.backend import gitlab_client
        from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

        if path == "user" and LOGINS[gitlab_client._glab_env(host)["GITLAB_TOKEN"]] in self.unreadable:
            raise ProviderCliError("glab api user failed: 401 Unauthorized")
        return super().__call__(path, host=host, **kw)


def test_a_revoked_token_with_no_recorded_login_still_merges_nothing(monkeypatch, tmp_path, _past_logins):
    _roles(monkeypatch, tmp_path)
    _past_logins.write_text(json.dumps({"version": 1, "hosts": {HOST: ["ee-crew-alpha"]}}))
    # A login in hosts is not tied to a reference: which account it was is unknown.
    fake = Rejecting(["ee-operator"], unreadable={"ee-crew-alpha"})
    assert _sweep(monkeypatch, fake) == [] and fake.merged_by == []


def test_an_unreadable_past_logins_file_merges_nothing(monkeypatch, tmp_path, _past_logins):
    _roles(monkeypatch, tmp_path)
    _past_logins.write_text("{broken")
    fake = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, fake) == [] and fake.merged_by == []


def test_without_roles_json_the_merger_does_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "missing.json")
    fake = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged_by == []


def test_a_broken_roles_json_stops_the_merger(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    ee_creds.roles_path().write_text('{"version": 2}')
    fake = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged_by == []


def _ctx(tmp_path, *, kind="gitlab", host=HOST, project="ee/calc", rules=RULES) -> ee_steps.StepContext:
    wt = tmp_path / "wt"
    wt.mkdir(exist_ok=True)
    if rules is not None:
        (wt / ".issue-radar-ee").mkdir(exist_ok=True)
        (wt / ".issue-radar-ee" / "merge.yml").write_text(rules)
    return ee_steps.StepContext(
        run_id="r_1", binding="calc", step="merger", role="merger", forge_kind=kind, host=host, project=project,
        default_branch="main", sha=HEAD, worktree=Path(wt),
        spec={"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"},
    )


def _run(ctx):
    with identity.acting_as(identity.MERGER, ctx.binding):  # as ee_steps._run_builtin does
        return ee_merger.run_builtin(ctx)


GREEN_JOBS = [{"id": 97, "name": "unit", "status": "success", "allow_failure": False}]
JENKINS_OK = [_status(99, "ci/jenkins/pr-merge", "success")]


def _gitlab(monkeypatch, fake):
    from kirocrew_ee.issue_radar.backend import gitlab_client

    monkeypatch.setattr(gitlab_client, "_glab_api", fake)
    monkeypatch.setattr(ee_merger.redmine_tracker, "binding_for", lambda *a: None)


def test_gitlab_step_merges_a_ready_mr_with_the_rules_method(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"], statuses=JENKINS_OK)
    _gitlab(monkeypatch, fake)
    res = _run(_ctx(tmp_path))
    assert res["outcome"] == "ok" and res["actions"] == ["merged ee/calc!1 (approved by ee-operator)"]
    assert fake.merged == [("ee-merger", {"sha": HEAD, "should_remove_source_branch": True, "squash": True})]


def test_the_weeks_numbers_are_read_in_the_run_and_never_fail_it(monkeypatch, tmp_path):
    """#101: the run calls the week's numbers' tick after its sweep; a tick that raises
    leaves the run's outcome and actions as they were."""
    from kirocrew_ee.issue_radar.backend import ee_numbers_week

    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"], statuses=JENKINS_OK)
    _gitlab(monkeypatch, fake)
    called = []

    def broken(ctx, reader, humans, dashboard, now=None):
        called.append((ctx.binding, tuple(humans)))
        raise RuntimeError("forge down")

    monkeypatch.setattr(ee_numbers_week, "tick", broken)
    res = _run(_ctx(tmp_path))
    assert called and called[0][0] == "calc"
    assert res["outcome"] == "ok" and res["actions"] == ["merged ee/calc!1 (approved by ee-operator)"]


@pytest.mark.parametrize("fake_kw, why", [
    ({"approvers": ["ee-crew-alpha"]}, "no human approval on the head commit"),
    ({"approvers": ["ee-operator"], "at": "2026-11-08T04:30:00.000Z"}, "no human approval on the head commit"),
    ({"approvers": ["ee-operator"], "statuses": []}, "waiting for ci/jenkins/pr-merge"),
    # a head pipeline whose jobs do not include the required one (T7b: a pipeline
    # with no job at all is "CI skipped", see test_gitlab_skip_ci_*)
    ({"approvers": ["ee-operator"], "jobs": [{**GREEN_JOBS[0], "name": "lint"}], "statuses": JENKINS_OK},
     "waiting for unit"),
    ({"approvers": ["ee-operator"], "statuses": [_status(99, "ci/jenkins/pr-merge", "failed")]},
     "check ci/jenkins/pr-merge failed"),
    ({"approvers": ["ee-operator"], "statuses": JENKINS_OK, "mr": {"draft": True}}, "draft"),
])
def test_gitlab_step_merges_nothing_when_not_ready(monkeypatch, tmp_path, fake_kw, why):
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(**fake_kw)
    _gitlab(monkeypatch, fake)
    res = _run(_ctx(tmp_path))
    assert (res["outcome"], res["actions"], res["summary"]) == ("ok", [], f"!1: {why}")
    assert fake.merged == []


def test_one_unreadable_mr_does_not_stop_the_next(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"], statuses=JENKINS_OK, broken_iid=7)
    _gitlab(monkeypatch, fake)
    res = _run(_ctx(tmp_path))
    assert res["actions"] == ["merged ee/calc!1 (approved by ee-operator)"]
    assert "!7: not readable (RuntimeError)" in res["summary"]


@pytest.mark.parametrize("rules", [None, "version: 1\nmerge: {approvals: 0}\n"])
@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_missing_or_invalid_rule_file_merges_nothing(monkeypatch, tmp_path, rules, kind):
    host = HOST if kind == "gitlab" else GH
    _roles(monkeypatch, tmp_path, host=host, kind=kind)

    def boom(*a, **k):
        raise AssertionError("no forge call without a rule")

    from kirocrew_ee.issue_radar.backend import github_client, gitlab_client

    monkeypatch.setattr(gitlab_client, "_glab_api", boom)
    monkeypatch.setattr(github_client, "_run_gh_api", boom)
    monkeypatch.setattr(github_client, "_run_gh_write", boom)
    res = _run(_ctx(tmp_path, kind=kind, host=host, rules=rules))
    assert (res["outcome"], res["error"]) == ("refused", "rules_missing")


def test_a_merger_without_an_account_of_its_own_is_refused(monkeypatch, tmp_path):
    # No merger: the role store falls back to automation; the step refuses that,
    # and with no automation either it is refused too. Never the owner.
    _roles(monkeypatch, tmp_path, merger=False)
    fake = FakeGitLab(["ee-operator"], statuses=JENKINS_OK)
    _gitlab(monkeypatch, fake)
    with pytest.raises(ee_creds.CredentialError):
        _run(_ctx(tmp_path))
    roles = ee_creds.load_roles()
    roles["forges"]["stand"]["roles"] = {}
    ee_creds.save_roles(roles)
    with pytest.raises(ee_creds.CredentialError):
        _run(_ctx(tmp_path))
    assert fake.merged == []


@pytest.mark.parametrize("store_text", [None, '{"version": 1, "credentials": {}, "forges": {}, "bindings": {}}'])
def test_single_login_mode_has_no_builtin_merger(monkeypatch, tmp_path, store_text):
    # T10b: the setup page's Skip (one login for everything: no roles.json, or an
    # empty one). Crew approvals cannot be told from the owner's there, so neither
    # the builtin step nor the old sweep merges, and no forge call is made.
    path = tmp_path / "roles.json"
    if store_text is not None:
        path.write_text(store_text)
    monkeypatch.setattr(ee_creds, "roles_path", lambda: path)
    fake = FakeGitLab(["ee-operator"], statuses=JENKINS_OK)
    _gitlab(monkeypatch, fake)
    with pytest.raises(ee_creds.CredentialError) as err:
        _run(_ctx(tmp_path))
    assert err.value.code == "credential_not_found"
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged == [] and fake.reads == set()


# GitHub REST answers (cut down), as the API returns them before --jq.
GH_PULLS = [{"number": 5, "title": "Fix", "head": {"sha": HEAD}, "base": {"ref": "main"}}]
GH_PULL = {"number": 5, "state": "open", "merged": False, "draft": False, "mergeable": True, "mergeable_state": "clean", "user": {"login": "ee-crew-a"},
           "head": {"sha": HEAD, "ref": "fix"}, "base": {"ref": "main"}}


def _gh_review(i, login, state="APPROVED", commit=HEAD, association="MEMBER"):
    return {"id": i, "user": {"login": login, "type": "User"}, "state": state, "commit_id": commit,
            "author_association": association}


def _gh_run(i, name, conclusion="success", status="completed", app="github-actions"):
    return {"id": i, "name": name, "status": status, "conclusion": conclusion, "head_sha": HEAD,
            "app": {"slug": app}}


def _gh_status(i, context, state, creator="jenkins-person"):
    return {"id": i, "context": context, "state": state, "creator": {"login": creator}}


JQ = shutil.which("jq")


class FakeGitHub:
    """``_run_gh_api`` / ``_run_gh_write`` / ``get_current_login`` answering per the
    acting role's real broker token (``ee_gh.role_token``). Reads apply the
    merger's ``--jq`` filter to the raw answer with ``jq``."""

    def __init__(self, reviews, runs=(), statuses=(), pr=None):
        self.reviews, self.runs, self.statuses = list(reviews), list(runs), list(statuses)
        self.pr = dict(GH_PULL, **(pr or {}))
        self.merged: list[tuple[str, str, dict]] = []

    def _who(self):
        from kirocrew_ee.issue_radar.backend import ee_gh

        return LOGINS[ee_gh.role_token(GH).value]

    def login(self, **_kw):
        return self._who()

    def api(self, path, jq, **_kw):
        self._who()  # every read runs under a role of its own
        if path.startswith("repos/ee/calc/pulls?"):
            raw = GH_PULLS
        elif path.endswith("/reviews?per_page=100"):
            raw = self.reviews
        elif "/check-runs" in path:
            raw = {"total_count": len(self.runs), "check_runs": self.runs}
        elif "/statuses?" in path:
            raw = self.statuses
        else:
            raw = self.pr
        out = subprocess.run([JQ, "-c", jq], input=json.dumps(raw), capture_output=True, text=True, check=True)
        return [json.loads(line) for line in out.stdout.splitlines() if line.strip()]

    def write(self, method, path, payload=None, **_kw):
        self.merged.append((self._who(), f"{method} {path}", payload))
        return {"merged": True, "sha": "m" * 40}


def _github(monkeypatch, fake):
    from kirocrew_ee.issue_radar.backend import github_client

    monkeypatch.setattr(github_client, "_run_gh_api", fake.api)
    monkeypatch.setattr(github_client, "_run_gh_write", fake.write)
    monkeypatch.setattr(github_client, "get_current_login", fake.login)


GH_GREEN = [_gh_run(1, "unit")]
GH_JENKINS = [_gh_status(2, "ci/jenkins/pr-merge", "success")]


@pytest.fixture
def needs_jq_fixture():
    """T8 review finding 5: without jq these tests fail, never skip, so the GitHub
    half of the merger is never left untested in silence (``docs/dev-and-test.md``)."""
    if not JQ:
        pytest.fail("jq is needed to run the GitHub merger tests (they apply the merger's --jq projections); "
                    "install jq (macOS: preinstalled at /usr/bin/jq; Linux: the jq package)")


needs_jq = pytest.mark.usefixtures("needs_jq_fixture")


@needs_jq
def test_github_step_merges_a_ready_pr_with_the_rules_method(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path, host=GH, kind="github")
    fake = FakeGitHub([_gh_review(1, "octo-person")], GH_GREEN, GH_JENKINS)
    _github(monkeypatch, fake)
    res = _run(_ctx(tmp_path, kind="github", host=GH, rules=RULES.replace("squash", "rebase")))
    assert res["actions"] == ["merged ee/calc#5 (approved by octo-person)"], res
    assert fake.merged == [("ee-merger", "PUT repos/ee/calc/pulls/5/merge", {"sha": HEAD, "merge_method": "rebase"})]


@needs_jq
@pytest.mark.parametrize("fake_kw, why", [
    ({"reviews": [_gh_review(1, "ee-crew-alpha")]}, "no human approval on the head commit"),
    ({"reviews": [_gh_review(1, "octo-person", commit=OLD)]}, "no human approval on the head commit"),
    ({"reviews": [_gh_review(1, "drive-by", association="NONE")]}, "no human approval on the head commit"),
    ({"reviews": [_gh_review(1, "octo-person")], "runs": []}, "waiting for unit"),
    ({"reviews": [_gh_review(1, "octo-person")], "statuses": [_gh_status(3, "ci/jenkins/pr-merge", "error")]},
     "check ci/jenkins/pr-merge failed"),
    ({"reviews": [_gh_review(1, "octo-person")],
      "statuses": [_gh_status(3, "ci/jenkins/pr-merge", "success", creator="ee-crew-alpha")]},
     "waiting for ci/jenkins/pr-merge"),
    ({"reviews": [_gh_review(1, "octo-person")], "pr": {"draft": True}}, "draft"),
    # T22: merged or closed since the list was read (another gateway's merger, a person)
    ({"reviews": [_gh_review(1, "octo-person")], "pr": {"merged": True, "state": "closed"}}, "already merged"),
    ({"reviews": [_gh_review(1, "octo-person")], "pr": {"state": "closed"}}, "already closed"),
    ({"reviews": [_gh_review(1, "octo-person")], "pr": {"merged": None}}, "merge state unreadable"),
])
def test_github_step_merges_nothing_when_not_ready(monkeypatch, tmp_path, fake_kw, why):
    _roles(monkeypatch, tmp_path, host=GH, kind="github")
    fake_kw.setdefault("runs", GH_GREEN)
    fake_kw.setdefault("statuses", GH_JENKINS)
    fake = FakeGitHub(**fake_kw)
    _github(monkeypatch, fake)
    res = _run(_ctx(tmp_path, kind="github", host=GH, rules=RULES.replace("squash", "merge")))
    assert (res["outcome"], res["actions"], res["summary"]) == ("ok", [], f"#5: {why}")
    assert fake.merged == []


@needs_jq
def test_github_a_moved_head_is_not_merged(monkeypatch, tmp_path):
    # GitHub answers 409 when the pinned sha is no longer the head.
    from kirocrew_ee.issue_radar.backend import github_client

    _roles(monkeypatch, tmp_path, host=GH, kind="github")
    fake = FakeGitHub([_gh_review(1, "octo-person")], GH_GREEN, GH_JENKINS)
    _github(monkeypatch, fake)

    def moved(*a, **k):
        raise github_client.GhCliError("gh api PUT ... failed (exit 1): HTTP 409")

    monkeypatch.setattr(github_client, "_run_gh_write", moved)
    res = _run(_ctx(tmp_path, kind="github", host=GH, rules=RULES.replace("squash", "merge")))
    assert res["actions"] == [] and res["summary"] == "#5: not merged (ProviderCliError)"


# ------------------------------------------- T22: only named people count


def test_an_unnamed_non_bot_approver_is_not_a_person():
    """A crew account another gateway made (not in own_logins, not a forge bot)
    approves: it counts only when it is named."""
    named = ee_merger.Rule(approvers=("ee-operator",))
    assert ee_merger._counted(["crew-on-gateway-b", "ee-operator"], set(), named) == ["ee-operator"]
    assert ee_merger._counted(["crew-on-gateway-b"], set(), named) == []
    assert ee_merger._counted(["crew-on-gateway-b", "ee-operator"], set(), ee_merger.Rule()) == []
    # own_logins stays an extra layer, even for a named login
    assert ee_merger._counted(["ee-operator"], {"ee-operator"}, named) == []


def test_the_binding_humans_are_the_list_when_the_rule_names_nobody(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    assert ee_merger.with_people(ee_merger.Rule(), "calc").approvers == PEOPLE
    # the binding's humans are a ceiling (repository connect, security review M1): a
    # rule can narrow them, never add a person the owner did not name
    assert ee_merger.with_people(ee_merger.Rule(approvers=("lead",)), "calc").approvers == ()
    assert ee_merger.with_people(ee_merger.Rule(approvers=("Octo-Person", "lead")), "calc").approvers == ("Octo-Person",)
    # with no humans on the binding, a rule that names its approvers keeps them
    _roles(monkeypatch, tmp_path, humans=False)
    assert ee_merger.with_people(ee_merger.Rule(approvers=("lead",)), "calc").approvers == ("lead",)


def test_an_approval_by_an_unnamed_account_is_not_merged(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["crew-on-gateway-b"])
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged == []
    named = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, named) == ["merged ee/calc!1 (approved by ee-operator)"]


def test_with_nobody_named_the_old_sweep_merges_nothing_and_says_so(monkeypatch, tmp_path, caplog):
    _roles(monkeypatch, tmp_path, humans=False)
    fake = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, fake) == []
    assert fake.merged == [] and fake.reads == set()
    assert "no person is named" in caplog.text


@needs_jq
def test_with_nobody_named_the_builtin_step_refuses(monkeypatch, tmp_path):
    _roles(monkeypatch, tmp_path, host=GH, kind="github", humans=False)
    fake = FakeGitHub([_gh_review(1, "octo-person")], GH_GREEN, GH_JENKINS)
    _github(monkeypatch, fake)
    res = _run(_ctx(tmp_path, kind="github", host=GH, rules=RULES.replace("squash", "merge")))
    assert (res["outcome"], res["error"]) == ("refused", "no_approvers") and fake.merged == []
    assert "humans:" in res["summary"]


def test_setup_check_and_verify_name_a_merger_that_counts_nobody(monkeypatch, tmp_path):
    from kirocrew_ee.issue_radar.backend import ee_gateway, ee_setup_routes, ee_steps

    monkeypatch.setattr(ee_gateway, "step_runs", lambda b, s: True)
    roles = {"forges": {"stand": {"kind": "gitlab", "host": HOST, "roles": {"merger": "m"}}},
             "bindings": {"legacy": {"forge": "stand", "project": "ee/a"},
                          "named": {"forge": "stand", "project": "ee/b", "humans": ["ee-operator"]},
                          "builtin": {"forge": "stand", "project": "ee/c"},
                          "command": {"forge": "stand", "project": "ee/d"}}}
    monkeypatch.setattr(ee_steps, "load_steps", lambda: {
        "builtin": {"merger": {"kind": "builtin", "rules_file": "m.yml"}},
        "command": {"merger": {"kind": "command", "run": ["true"]}}})
    errors = {"builtin": "no_approvers"}
    found = ee_setup_routes.merger_people_problems(roles, lambda b: errors.get(b))
    assert [(p["code"], p["binding"]) for p in found] == [("merger_no_humans", "builtin"), ("merger_no_humans", "legacy")]
    assert "humans: [<login>, ...]" in found[0]["detail"]
    # a builtin step whose rule named approvers (its last run was not refused for it) is fine
    errors["builtin"] = None
    assert [p["binding"] for p in ee_setup_routes.merger_people_problems(roles, lambda b: errors.get(b))] == ["legacy"]
    # a gateway whose merger is off reports nothing
    monkeypatch.setattr(ee_gateway, "step_runs", lambda b, s: False)
    assert ee_setup_routes.merger_people_problems(roles, lambda b: None) == []


def test_put_binding_keeps_and_checks_humans():
    from kirocrew_ee.issue_radar.backend import ee_setup_routes as setup

    body = {"forge": "stand", "project": "ee/calc", "humans": ["ee-operator", "Lead", "ee-operator"]}
    assert setup._binding_from_body(body)["humans"] == ["ee-operator", "Lead"]
    assert "humans" not in setup._binding_from_body({"forge": "stand", "project": "ee/calc"})
    for bad in (["group_12_bot_abc"], ["project_3_bot"], ["x[bot]"], "ee-operator", [""]):
        with pytest.raises(setup.SetupError):
            setup._binding_from_body({**body, "humans": bad})

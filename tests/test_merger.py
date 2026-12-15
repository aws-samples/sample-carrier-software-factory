"""The same merge scenarios against both forge adapters, on recorded API responses."""

from __future__ import annotations

import pytest

from harness import GH_CI, HEAD, MAIN, OTHER, SHOT_SECRET, Scn, build, comments_posted, factory_yml, merged, screenshot

import merger

FORGES = ["gitlab", "github"]


def run(kind, s, cfg_text=None):
    forge, fake = build(kind, s, cfg_text)
    out = merger.merge_pass(forge)
    return out, fake


@pytest.fixture(params=FORGES)
def kind(request):
    return request.param


def test_green_t1_merges_at_head(kind):
    out, fake = run(kind, Scn())
    assert merged(fake), out
    merge = [c for c in fake.calls if c[0] == "PUT" and c[1].endswith("/merge")][0]
    assert merge[2]["sha"] == HEAD
    assert out["merged"] and not out["refused"]


def test_merge_is_commented_once_with_why(kind):
    out, fake = run(kind, Scn())
    assert merged(fake), out
    said = [b for b in comments_posted(fake) if "factory-merger merged -->" in b]
    assert len(said) == 1 and "into `main`" in said[0] and "T1" in said[0], said
    out, fake = run(kind, Scn(comments=[("merger-bot", "Merger: merged.\n\n<!-- factory-merger merged -->")]))
    assert merged(fake) and not any("factory-merger merged -->" in b for b in comments_posted(fake))


def test_merge_takes_the_claim_label_off_its_issues(kind):
    issues = {1: {"events": [("2026-01-01", "add", "tier::1", "crew"), ("2026-01-01", "add", "crew: in progress", "crew")],
                  "open": True},
              2: {"events": [("2026-01-01", "add", "tier::1", "crew")], "open": True}}
    out, fake = run(kind, Scn(body="Fixes #1\nFixes #2\n", issues=issues))
    assert merged(fake), out
    gone = [c for c in fake.writes() if ("remove_labels" in (c[2] or {}))
            or (c[0] == "DELETE" and "/labels/" in c[1])]
    assert len(gone) == 1 and "/issues/1" in gone[0][1], fake.writes()
    if kind == "gitlab":
        assert gone[0][2] == {"remove_labels": "crew: in progress"}
    else:
        assert gone[0][1].endswith("/issues/1/labels/crew: in progress")


def test_merge_takes_the_needs_human_label_off_its_issues(kind):
    # #6: the merge made the crew's question moot; the issue keeps no "needs human".
    issues = {1: {"events": [("2026-01-01", "add", "tier::1", "crew"), ("2026-01-01", "add", "crew: in progress", "crew"),
                             ("2026-01-01", "add", "crew: needs human", "crew")], "open": True}}
    out, fake = run(kind, Scn(body="Fixes #1\n", issues=issues))
    assert merged(fake), out
    gone = [c for c in fake.writes() if ("remove_labels" in (c[2] or {}))
            or (c[0] == "DELETE" and "/labels/" in c[1])]
    if kind == "gitlab":
        assert [c[2] for c in gone] == [{"remove_labels": "crew: in progress"}, {"remove_labels": "crew: needs human"}]
    else:
        assert [c[1].rsplit("/labels/", 1)[1] for c in gone] == ["crew: in progress", "crew: needs human"]


def test_missing_tier_check_refuses(kind):
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "success")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "required check did not run: ai-review-m-two" in out["refused"][0]


def test_failed_tier_check_refuses(kind):
    s = Scn(checks=[("check", "failed"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "check=failed" in out["refused"][0]


def test_review_skipped_where_tier_needs_it_refuses(kind):
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "not-needed"), ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "ai-review-m-one" in out["refused"][0]


def test_check_only_a_higher_tier_needs_may_fail(kind):
    s = Scn(checks=[("check", "success"), ("e2e", "failed"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert merged(fake), out


def test_unknown_failed_check_blocks(kind):
    s = Scn(checks=[("check", "success"), ("lint", "failed"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "lint=failed" in out["refused"][0]


def test_pending_check_waits_silently(kind):
    s = Scn(checks=[("check", "pending"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert not merged(fake) and not out["refused"] and not comments_posted(fake)


def test_no_checks_yet_waits(kind):
    out, fake = run(kind, Scn(checks=[]))
    assert not merged(fake) and not out["refused"]


def test_open_thread_refuses(kind):
    out, fake = run(kind, Scn(open_threads=1))
    assert not merged(fake)
    assert "1 review thread(s) unresolved" in out["refused"][0]


def test_draft_and_hold_label_refuse(kind):
    out, _ = run(kind, Scn(draft=True))
    assert "draft" in out["refused"][0]
    out, _ = run(kind, Scn(labels=["crew: needs human"]))
    assert "holds it for a person" in out["refused"][0]


def test_gate_path_without_human_refuses(kind):
    s = Scn(paths=["app/x.py", "db/migrations/0002.py"], approvers=[("crew-bot", None)])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "touches db/migrations/0002.py" in out["refused"][0]


def test_gate_path_with_human_approval_merges(kind):
    s = Scn(paths=["app/x.py", "db/migrations/0002.py"], approvers=[("alice", None)])
    out, fake = run(kind, s)
    assert merged(fake), out


@pytest.mark.parametrize("tier", ["tier::1", "tier::2"])
@pytest.mark.parametrize("approver", [None, "alice"])
def test_a_ci_file_a_crew_changes_on_an_automerge_tier_waits_for_a_person(kind, tier, approver):
    """#572: a crew may change a gate file, CI files included, when its issue asks for it,
    because the merger never merges such a merge request alone: on T1 or T2 with
    `automerge: true` too. A person's approval is what merges it."""
    ci = ".gitlab-ci.yml" if kind == "gitlab" else GH_CI
    cfg = factory_yml(kind).replace(
        'checks: [check, e2e, ai-review], automerge: false}',
        'checks: [check, e2e, ai-review], automerge: true}').replace(
        'gate_paths: [factory.yml,', f'gate_paths: [{ci}, factory.yml,')
    assert cfg.count("automerge: true") == 2 and ci in cfg
    s = Scn(paths=["app/x.py", ci],
            approvers=[(approver, None)] if approver else [("crew-bot", None)],
            issues={1: {"events": [("2026-01-01", "add", tier, "crew")], "open": True}},
            checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success")])
    out, fake = run(kind, s, cfg)
    if approver:
        assert merged(fake), out
    else:
        assert not merged(fake)
        assert f"touches {ci}" in out["refused"][0]


def test_t2_needs_a_person(kind):
    s = Scn(issues={1: {"events": [("2026-01-01", "add", "tier::2", "crew")], "open": True}},
            checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "T2 (Small addition) is not merged alone" in out["refused"][0]
    s.approvers = [("alice", None)]
    out, fake = run(kind, s)
    assert merged(fake), out


def test_no_issue_gets_the_highest_tier(kind):
    out, fake = run(kind, Scn(body="no fixes line", issues={}))
    assert not merged(fake)
    assert "T3: closes no open issue" in out["refused"][0]


def test_tier_lowered_by_non_human_does_not_count(kind):
    events = [("2026-01-01", "add", "tier::2", "alice"), ("2026-01-02", "remove", "tier::2", "crew"),
              ("2026-01-02", "add", "tier::1", "crew")]
    s = Scn(issues={1: {"events": events, "open": True}})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "had T2; a lower tier counts only from a person" in out["refused"][0]


def test_older_human_tier_does_not_return_when_a_higher_one_is_removed(kind):
    # A person set T1, the issue was raised to T3, then someone else removed T3: still T3.
    events = [("2026-01-01", "add", "tier::1", "alice"), ("2026-01-02", "add", "tier::3", "crew"),
              ("2026-01-03", "remove", "tier::3", "crew")]
    out, fake = run(kind, Scn(issues={1: {"events": events, "open": True}}))
    assert not merged(fake)
    assert "had T3; a lower tier counts only from a person" in out["refused"][0]


def test_closed_issue_does_not_lend_its_tier(kind):
    s = Scn(issues={1: {"events": [("2026-01-01", "add", "tier::1", "alice")], "open": False}})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "T3: closes no open issue" in out["refused"][0]


def test_tier_lowered_by_human_counts(kind):
    events = [("2026-01-01", "add", "tier::2", "crew"), ("2026-01-02", "remove", "tier::2", "alice"),
              ("2026-01-02", "add", "tier::1", "alice")]
    out, fake = run(kind, Scn(issues={1: {"events": events, "open": True}}))
    assert merged(fake), out



def test_first_tier_from_someone_outside_humans_and_the_triager_is_ignored_and_said_once(kind):
    # mallory is a member who may edit labels: a first T1 from them must not buy an automatic merge.
    s = Scn(issues={1: {"events": [("2026-01-01", "add", "tier::1", "mallory")], "open": True}})
    out, fake = run(kind, s)
    assert not merged(fake), out
    assert "T3: #1 has T1 from `mallory`" in out["refused"][0] and "ignored, so T3" in out["refused"][0]
    said = [b for b in comments_posted(fake) if "factory-merger tier-ignored" in b]
    assert len(said) == 1 and "#1" in said[0] and "`mallory`" in said[0], comments_posted(fake)
    assert out["tier_ignored"] == [("!" if kind == "gitlab" else "#") + "7"]
    assert "tier label ignored on" in merger.summary(out)
    s.comments = [("merger-bot", b, "2026-01-05T11:00:00Z") for b in comments_posted(fake)]
    out, fake = run(kind, s)
    assert not any("tier-ignored" in b for b in comments_posted(fake)) and not out["tier_ignored"]


@pytest.mark.parametrize("who", ["alice", "crew"])
def test_first_tier_from_a_person_or_the_triager_counts(kind, who):
    out, fake = run(kind, Scn(issues={1: {"events": [("2026-01-01", "add", "tier::1", who)], "open": True}}))
    assert merged(fake), out
    assert not out["tier_ignored"]


def test_without_a_triager_only_a_person_sets_the_first_tier(kind):
    cfg = factory_yml(kind).replace("triager: [crew]\n", "")
    out, fake = run(kind, Scn(), cfg)  # tier::1 from crew
    assert not merged(fake) and "has T1 from `crew`" in out["refused"][0], out


def test_highest_tier_from_anyone_counts_without_a_note(kind):
    s = Scn(issues={1: {"events": [("2026-01-01", "add", "tier::3", "mallory")], "open": True}})
    out, fake = run(kind, s)
    assert "T3: #1 is T3" in out["refused"][0] and not out["tier_ignored"], out


BLOCKED = [("check", "success"), ("ai-review-m-one", "failed"), ("ai-review-m-two", "success")]
BOTH_BLOCKED = [("check", "success"), ("ai-review-m-one", "failed"), ("ai-review-m-two", "failed")]
WHY = "the queue is bounded by the caller, see calibration"


def crew(kind):
    return "crew" if kind == "gitlab" else "crew-bot"  # the merge request author in the harness


def test_override_by_human_for_head_clears_ai_review(kind):
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    out, fake = run(kind, s)
    assert merged(fake), out
    assert "ai-review-m-one overridden by alice (false-positive): " + WHY in out["merged"][0]


LATER = "2026-01-02T01:00:00Z"  # after the head's checks ran (Scn.started)


def retries(fake) -> list[str]:
    return [c[1] for c in fake.calls if c[0] == "POST" and (c[1].endswith("/retry") or c[1].endswith("/rerun"))]


def test_override_after_the_review_ran_reruns_that_review_once_and_does_not_merge(kind):
    # #60: the forge merges only on a green pipeline, so the overridden review runs again.
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}", LATER)])
    out, fake = run(kind, s)
    assert not merged(fake), out
    assert retries(fake) == (["/projects/grp/app/jobs/101/retry"] if kind == "gitlab"
                             else ["/repos/grp/app/actions/jobs/101/rerun"]), fake.calls
    assert out["rerun"] == [("!7" if kind == "gitlab" else "#7") + f"@{HEAD[:8]}: ai-review-m-one"], out
    assert any("re-running `ai-review-m-one`" in b for b in comments_posted(fake))


def test_a_refused_rerun_merges_on_the_override_as_before(kind):
    # A GitHub merger without Actions: write gets 403 on the rerun: it says so once and merges.
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}", LATER)])
    forge, fake = build(kind, s)
    path = "/projects/grp/app/jobs/101/retry" if kind == "gitlab" else "/repos/grp/app/actions/jobs/101/rerun"
    fake.routes[("POST", path)] = (403, {"message": "Resource not accessible by integration"})
    out = merger.merge_pass(forge)
    assert merged(fake) and not out["rerun"], out
    assert any("could not re-run `ai-review-m-one`" in b for b in comments_posted(fake))


def test_a_rerun_waits_for_every_other_rule(kind):
    # A gate path without a person's approval: no rerun yet, the approval is asked for first.
    s = Scn(checks=BLOCKED, paths=["factory.yml"],
            comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}", LATER)])
    out, fake = run(kind, s)
    assert not retries(fake) and "needs a person's approval" in out["refused"][0], out


def test_no_rerun_for_a_review_that_ran_after_the_override(kind):
    # The retried job runs after the override: the same override does not ask again, and it does
    # not release that run either. The rerun's own verdict stands (#60).
    s = Scn(checks=BLOCKED, started=LATER,
            comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    out, fake = run(kind, s)
    assert not retries(fake) and not out["rerun"] and not merged(fake), out
    assert "ai-review-m-one=failed" in out["refused"][0], out
    # A new ruling after the rerun releases it again.
    s.comments.append(("alice", f"/factory override ai-review {HEAD} not-applicable: {WHY}", LATER))
    out, fake = run(kind, s)
    assert merged(fake), out


def test_no_rerun_for_the_crews_own_override(kind):
    s = Scn(checks=BLOCKED, anchors={"ai-review-m-one": "broken-contract"},
            comments=[(crew(kind), f"/factory override ai-review {HEAD} false-positive: {WHY}", LATER)])
    out, fake = run(kind, s)
    assert not retries(fake) and not out["rerun"], out


def test_override_for_one_model_reruns_only_that_review(kind):
    s = Scn(checks=BOTH_BLOCKED, comments=[
        ("alice", f"/factory override ai-review {HEAD} false-positive model=m-two: {WHY}", LATER)])
    out, fake = run(kind, s)
    assert not merged(fake) and not retries(fake), out  # m-one still blocks: no rerun yet
    s.comments.append(("alice", f"/factory override ai-review {HEAD} false-positive model=m-one: {WHY}"))
    out, fake = run(kind, s)
    assert [r.rsplit("/", 2)[-2] for r in retries(fake)] == ["102"], fake.calls  # m-two only


LOOSE = [
    f"/factory override ai-review {HEAD}: {WHY}",                         # no class
    f"/factory override ai-review {HEAD} because: {WHY}",                 # unknown class
    f"/factory override ai-review {HEAD} false-positive: too short",      # reason < 20
    f"/factory override ai-review {HEAD} false-positive: " + "x" * 501,  # reason > 500
    f"/factory override ai-review {HEAD} pre-existing: {WHY}",            # no #N
    f"/factory override ai-review {HEAD} deferred https://x.example/1: {WHY}",
    f"/factory override ai-review {HEAD} infra-failure #3: {WHY}",        # needs a job URL
    f"/factory override ai-review {HEAD} infra-failure http://ci.example/j/1: {WHY}",
    f"/factory override ai-review {HEAD} blog model=m-one: let's move on",
    f"/factory override ai-review {HEAD} Factory rules: it's ok go on",
    f"/factory override ai-review {HEAD} ok",
]


@pytest.mark.parametrize("line", [
    f"/factory override ai-review {HEAD} false-positive model=m-three: {WHY}",  # not a review model
    f"/factory override ai-review {HEAD} <class> model=m-one: <reason>",        # the printed line, unfilled
    f"/factory override ai-review {HEAD[:12]}: {WHY}",                         # not the full sha
    f"> /factory override ai-review {HEAD}: {WHY}",                             # a quoted line
    f"/factory override ai-review {HEAD}",                                      # no word of a reason
])
def test_override_grammar_refusals(kind, line):
    out, fake = run(kind, Scn(checks=BLOCKED, comments=[("alice", line)]))
    assert not merged(fake), line
    assert "ai-review-m-one=failed" in out["refused"][0]


@pytest.mark.parametrize("line", LOOSE)
def test_a_persons_override_counts_in_any_wording(kind, line):
    # #99: the person is the authority. A class they mistyped or left out, or a short reason,
    # must not cost a second comment: the line is an owner-decision.
    out, fake = run(kind, Scn(checks=BLOCKED, comments=[("alice", line)]))
    assert merged(fake), (line, out)
    assert "overridden by alice (owner-decision)" in out["merged"][0]


@pytest.mark.parametrize("line", LOOSE)
def test_the_crew_gets_no_loose_override(kind, line):
    s = Scn(checks=BLOCKED, anchors={"ai-review-m-one": "broken-contract"}, comments=[(crew(kind), line)])
    out, fake = run(kind, s)
    assert not merged(fake), line


@pytest.mark.parametrize("cls", ["not-applicable", "owner-decision", "pre-existing #12",
                                 "infra-failure https://ci.example/jobs/9", "deferred #1"])
def test_override_classes_with_their_reference(kind, cls):
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} {cls}: {WHY}")])
    out, fake = run(kind, s)
    assert merged(fake), (cls, out)
    assert f"overridden by alice ({cls}): {WHY}" in out["merged"][0]


def test_deferred_to_a_closed_issue_does_not_count(kind):
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} deferred #2: {WHY}")],
            issues={1: {"events": [("2026-01-01", "add", "tier::1", "crew")], "open": True},
                    2: {"events": [], "open": False}})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "defers to #2, which is not an open issue" in out["refused"][0]


def test_override_for_one_model_clears_only_that_model(kind):
    s = Scn(checks=BOTH_BLOCKED, comments=[
        ("alice", f"/factory override ai-review {HEAD} false-positive model=m-one: {WHY}")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "ai-review-m-two=failed" in out["refused"][0] and "ai-review-m-one=" not in out["refused"][0]
    s.comments.append(("alice", f"/factory override ai-review {HEAD} not-applicable model=M-Two: {WHY}"))
    out, fake = run(kind, s)
    assert merged(fake), out


def test_override_by_non_human_is_ignored(kind):
    s = Scn(checks=BLOCKED, comments=[("mallory", f"/factory override ai-review {HEAD} false-positive: {WHY}")],
            anchors={"ai-review-m-one": "broken-contract"})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "ai-review-m-one=failed" in out["refused"][0]


def test_an_override_from_the_automation_account_is_ignored(kind):
    """#44: a design chat comments on a merge request as automation; that comment is
    never a person's word and never the crew's, whatever it says."""
    s = Scn(checks=BLOCKED, comments=[("issue-radar-automation", f"/factory override ai-review {HEAD} false-positive: {WHY}"),
                                      ("issue-radar-automation", f"/factory override ai-review {HEAD} infra-failure "
                                                                 f"https://ci.example/jobs/1: {WHY}")],
            anchors={"ai-review-m-one": "broken-contract"})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "ai-review-m-one=failed" in out["refused"][0]


def test_crew_may_release_a_false_positive(kind):
    s = Scn(checks=BLOCKED, comments=[(crew(kind), f"/factory override ai-review {HEAD} false-positive: {WHY}")],
            anchors={"ai-review-m-one": "broken-contract"})
    out, fake = run(kind, s)
    assert merged(fake), out
    assert f"overridden by {crew(kind)} (false-positive, crew)" in out["merged"][0]


@pytest.mark.parametrize("anchors", ["security", "crash", "data-loss", "corruption", "guard-removal",
                                     "product-shape", "design-one-way-door", "evidence-gap",
                                     "evidence-mismatch", "broken-contract,crash", "none", "unknown"])
def test_crew_never_releases_dangerous_or_unknown_anchors(kind, anchors):
    s = Scn(checks=BLOCKED, comments=[(crew(kind), f"/factory override ai-review {HEAD} false-positive: {WHY}")],
            anchors={"ai-review-m-one": anchors})
    out, fake = run(kind, s)
    assert not merged(fake), anchors
    assert "ai-review-m-one=failed" in out["refused"][0]


def test_crew_override_without_readable_anchors_is_ignored(kind):
    s = Scn(checks=BLOCKED, comments=[(crew(kind), f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    out, fake = run(kind, s)  # no trace / annotations route: unreadable
    assert not merged(fake)


def test_crew_may_use_only_the_false_positive_class(kind):
    s = Scn(checks=BLOCKED, comments=[(crew(kind), f"/factory override ai-review {HEAD} owner-decision: {WHY}")],
            anchors={"ai-review-m-one": "broken-contract"})
    out, fake = run(kind, s)
    assert not merged(fake)


def test_review_infra_failure_asks_for_a_retry_and_the_crew_cannot_release_it(kind):
    # A lens failed to run, or the service throttled it, and nothing was found: review.sh prints
    # `infra` and exits 4. Both reviews so: nothing merges (#23).
    both = {"ai-review-m-one": "infra", "ai-review-m-two": "infra"}
    s = Scn(checks=BOTH_BLOCKED, comments=[(crew(kind), f"/factory override ai-review {HEAD} false-positive: {WHY}")],
            anchors=both)
    out, fake = run(kind, s)
    assert not merged(fake), out
    for job in both:
        assert f"{job}=review infra failure" in out["refused"][0]
    assert "retry the job" in out["refused"][0]
    # A person's infra-failure override still releases them.
    s.comments = [("alice", f"/factory override ai-review {HEAD} infra-failure https://ci.example/jobs/9: {WHY}")]
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_first_infra_failure_is_not_blocked_for_a_person(kind):
    # #100: one infra failure of each review is retried by a crew; the report names nobody.
    both = {"ai-review-m-one": "infra", "ai-review-m-two": "infra"}
    out, fake = run(kind, Scn(checks=BOTH_BLOCKED, anchors=both))
    assert not merged(fake) and out["report"]["blocked"] == [], out


def test_a_second_infra_failure_with_no_review_passed_is_blocked_for_a_person(kind):
    # #100 case 2: each review's retry also ended as an infra failure, and no review passed.
    checks = [("check", "success"), ("ai-review-m-one", "failed"), ("ai-review-m-one", "failed"),
              ("ai-review-m-two", "failed"), ("ai-review-m-two", "failed")]
    both = {"ai-review-m-one": "infra", "ai-review-m-two": "infra"}
    out, fake = run(kind, Scn(checks=checks, anchors=both, gitlab_retries=True))
    assert not merged(fake), out
    [row] = out["report"]["blocked"]
    assert row["number"] == 7 and row["head"] == HEAD and row["kind"] == "infra", row
    assert "failed twice" in row["text"] and "retry the job" not in row["text"], row
    assert out["report"]["waiting"] == []


def test_a_second_infra_failure_beside_a_real_block_is_the_crews(kind):
    checks = [("check", "success"), ("ai-review-m-one", "failed"), ("ai-review-m-one", "failed"),
              ("ai-review-m-two", "failed")]
    out, fake = run(kind, Scn(checks=checks, anchors={"ai-review-m-one": "infra", "ai-review-m-two": "product-shape"}))
    assert not merged(fake) and out["report"]["blocked"] == [], out


@pytest.mark.parametrize("status", [409, 429, 500, 503])
def test_a_transient_merge_refusal_is_no_ones_but_the_next_ticks(kind, status):
    # The review of !143: a 5xx, a rate limit or a moved head is retried, and no person is told.
    forge, fake = build(kind, Scn())
    path = ("/projects/grp/app/merge_requests/7/merge" if kind == "gitlab" else "/repos/grp/app/pulls/7/merge")
    fake.routes[("PUT", path)] = (status, {"message": "try later"})
    out = merger.merge_pass(forge)
    assert out["report"]["blocked"] == [] and "merge refused by the forge" in out["refused"][0], out


def test_one_review_failed_twice_and_one_once_is_the_crews_retry(kind):
    # The review of !143: the one that failed once can still pass on a retry, and each says its own next step.
    checks = [("check", "success"), ("ai-review-m-one", "failed"), ("ai-review-m-one", "failed"),
              ("ai-review-m-two", "failed")]
    out, fake = run(kind, Scn(checks=checks, anchors={"ai-review-m-one": "infra", "ai-review-m-two": "infra"}, gitlab_retries=True))
    assert not merged(fake) and out["report"]["blocked"] == [], out
    refused = out["refused"][0]
    assert ("ai-review-m-one=review infra failure (a lens did not run, the model service throttled, or the "
            "review ran out of time; nothing found): failed twice") in refused
    assert ("ai-review-m-two=review infra failure (a lens did not run, the model service throttled, or the "
            "review ran out of time; nothing found): retry the job") in refused


def test_a_merge_the_forge_refuses_is_blocked_for_a_person(kind):
    # #100 case 5: every rule holds, the forge refuses the merge itself.
    forge, fake = build(kind, Scn())
    path = ("/projects/grp/app/merge_requests/7/merge" if kind == "gitlab" else "/repos/grp/app/pulls/7/merge")
    fake.routes[("PUT", path)] = (405, {"message": "Method Not Allowed"})
    out = merger.merge_pass(forge)
    [row] = out["report"]["blocked"]
    assert row["kind"] == "forge" and row["text"].startswith("merge refused by the forge"), row


def test_one_infra_failure_merges_when_the_other_review_passed(kind):
    # #23: one model passed, the other ended as an infra failure (throttled, no verdict).
    s = Scn(checks=BLOCKED, anchors={"ai-review-m-one": "infra"})
    out, fake = run(kind, s)
    assert merged(fake), out
    assert "ai-review-m-one infra failure, another review passed" in out["merged"][0]


def test_an_infra_failure_does_not_cover_a_review_that_blocks(kind):
    s = Scn(checks=BOTH_BLOCKED, anchors={"ai-review-m-one": "infra", "ai-review-m-two": "product-shape"})
    out, fake = run(kind, s)
    assert not merged(fake), out
    assert "ai-review-m-two=failed" in out["refused"][0] and "ai-review-m-one=review infra failure" in out["refused"][0]


def test_a_plain_review_block_is_not_an_infra_failure(kind):
    out, fake = run(kind, Scn(checks=BLOCKED, anchors={"ai-review-m-one": "broken-contract"}))
    assert "ai-review-m-one=failed" in out["refused"][0] and "infra" not in out["refused"][0]


def test_anchors_line_for_another_sha_does_not_count():
    from fcore import last_anchors

    text = f"[FACTORY-ANCHORS] {HEAD} broken-contract\n[FACTORY-ANCHORS] {OTHER} none\n"
    assert last_anchors(text, HEAD) is None
    assert last_anchors(f"[FACTORY-ANCHORS] {HEAD} none\n[FACTORY-ANCHORS] {HEAD} crash\n", HEAD) == {"crash"}


def test_override_for_another_sha_is_ignored(kind):
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {OTHER[:10]} false-positive: {WHY}")])
    out, fake = run(kind, s)
    assert not merged(fake)


@pytest.mark.parametrize("n", [7, 12, 39])
def test_override_with_a_short_sha_is_ignored(kind, n):
    # A prefix could be shared by a later commit crafted to match it.
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD[:n]} false-positive: {WHY}")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "ai-review-m-one=failed" in out["refused"][0]


def test_override_does_not_clear_other_checks(kind):
    s = Scn(checks=[("check", "failed"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")],
            comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    out, fake = run(kind, s)
    assert not merged(fake)


def test_screenshot_rule(kind):
    s = Scn(paths=["web/src/Lobby.tsx"])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "no screenshot" in out["refused"][0]
    shot, s.uploads = screenshot(kind)
    s.comments = [("crew-bot", "After:\n\n" + shot)]
    out, fake = run(kind, s)
    assert merged(fake), out
    out, fake = run(kind, Scn(paths=["web/src/Lobby.test.tsx"]))
    assert merged(fake), out


# #456: a screenshot counts only when it opens. !474 linked eight pictures into a commit that was
# on no branch, the person saw broken images, and the merger merged it.
RAW = f"https://git.example/grp/app/-/raw/{'9' * 40}/shots/issue-347/after-light.png"


def test_a_screenshot_linked_into_a_commit_is_refused(kind):
    host = "https://git.example" if kind == "gitlab" else "https://github.com"
    for link in (RAW.replace("https://git.example", host), f"/grp/app/-/raw/{'9' * 40}/a.png",
                 f"{host}/grp/app/blob/main/shots/a.png"):
        out, fake = run(kind, Scn(paths=["web/src/Lobby.tsx"], body=f"![after]({link})\n\nFixes #1\n"))
        assert not merged(fake), link
        why = out["refused"][0]
        assert "no screenshot opens" in why and "is not an upload on this forge" in why and "as an upload" in why, why
        assert not any("/raw/" in c[1] or "/blob/" in c[1] for c in fake.calls if c[0] == "GET"), "a link it fetched"


# #541: GitHub has no upload API; `ee-crew picture` writes the picture to `factory/pictures` and
# links it at that commit. It counts when the commit is on that branch and the file is an image.
PIC_SHA = "a" * 40
PIC_LINK = f"https://github.com/grp/app/blob/{PIC_SHA}/pr-7/after.png?raw=true"


def _picture_forge(link=PIC_LINK, behind=0, content=None, size_over_1mb=False):
    import base64  # noqa: PLC0415
    from harness import PNG  # noqa: PLC0415
    forge, fake = build("github", Scn(paths=["web/src/Lobby.tsx"], body=f"![after]({link})\n\nFixes #1\n"))
    data = PNG if content is None else content
    b64 = base64.b64encode(data).decode()
    fake.routes[("GET", f"/repos/grp/app/compare/{PIC_SHA}...factory/pictures")] = {"behind_by": behind, "status": "ahead"}
    fake.routes[("GET", "/repos/grp/app/contents/pr-7/after.png")] = {
        "type": "file", "sha": "b" * 40, "content": "" if size_over_1mb else b64, "encoding": "base64"}
    fake.routes[("GET", f"/repos/grp/app/git/blobs/{'b' * 40}")] = {"content": b64, "encoding": "base64"}
    return forge, fake


@pytest.mark.parametrize("big", [False, True])
def test_github_a_picture_of_the_pictures_branch_counts(big):
    forge, fake = _picture_forge(size_over_1mb=big)
    out = merger.merge_pass(forge)
    assert merged(fake), out
    asked = [c[1] for c in fake.calls if c[0] == "GET"]
    assert f"/repos/grp/app/compare/{PIC_SHA}...factory/pictures" in asked
    assert ("/repos/grp/app/git/blobs/" + "b" * 40 in asked) == big


@pytest.mark.parametrize("change, why", [
    (dict(behind=3), "does not open as an image"),                  # a commit not on factory/pictures
    (dict(content=b"<html>not a picture</html>"), "does not open as an image"),
    (dict(link=PIC_LINK.replace("grp/app", "grp/other")), "is not an upload on this forge"),
    (dict(link=PIC_LINK.replace("?raw=true", "")), "is not an upload on this forge"),
    (dict(link=PIC_LINK.replace("/pr-7/", "/shots/")), "is not an upload on this forge"),
    (dict(link=PIC_LINK.replace(PIC_SHA, "main")), "is not an upload on this forge"),
])
def test_github_any_other_picture_link_is_refused(change, why):
    forge, fake = _picture_forge(**change)
    out = merger.merge_pass(forge)
    assert not merged(fake), out
    assert why in out["refused"][0] and "factory/pictures" in out["refused"][0], out["refused"][0]


def test_a_screenshot_on_another_host_is_refused_and_not_fetched(kind):
    s = Scn(paths=["web/src/Lobby.tsx"], body="![after](https://images.example/after.png)\n"
                                              f"<img src=\"http://git.example/uploads/{SHOT_SECRET}/a.png\">\n\nFixes #1\n")
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "`https://images.example/after.png` is not an upload on this forge" in out["refused"][0]
    assert not any("uploads" in c[1] for c in fake.calls), "plain http or another host is never asked"


def test_a_malformed_link_is_no_screenshot_and_does_not_stop_the_pass(kind):
    """#481 (AI review of !506): `urlsplit` raises on `http://[`; the link is no upload, and the
    screenshot after it still counts."""
    s = Scn(paths=["web/src/Lobby.tsx"], body="![x](http://[)\n\nFixes #1\n")
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "is not an upload on this forge" in out["refused"][0]
    shot, s.uploads = screenshot(kind)
    s.comments = [("crew-bot", "After:\n\n" + shot)]
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_gitlab_upload_opens_through_the_api_with_the_read_token():
    shot, uploads = screenshot("gitlab")
    forge, fake = build("gitlab", Scn(paths=["web/src/Lobby.tsx"], body=shot + "\n\nFixes #1\n", uploads=uploads))
    out = merger.merge_pass(forge)
    assert merged(fake), out
    assert ("GET", f"/projects/grp/app/uploads/{SHOT_SECRET}/after.png", None) in fake.calls
    absolute = shot.replace("(/uploads/", "(https://git.example/grp/app/uploads/")
    out, fake = run("gitlab", Scn(paths=["web/src/Lobby.tsx"], body=absolute + "\n\nFixes #1\n", uploads=uploads))
    assert merged(fake), out


def test_a_gitlab_upload_kept_in_object_storage_counts_and_the_redirect_is_not_followed():
    # GitLab answers an upload in object storage with a redirect to signed storage: the forge
    # holds the file. The token must not follow it, so the merger counts the answer and stops.
    shot, _ = screenshot("gitlab")
    s = Scn(paths=["web/src/Lobby.tsx"], body=shot + "\n\nFixes #1\n",
            uploads={f"{SHOT_SECRET}/after.png": (302, {})})
    out, fake = run("gitlab", s)
    assert merged(fake), out
    assert len([c for c in fake.calls if "/uploads/" in c[1]]) == 1


@pytest.mark.parametrize("answer, word", [((404, {"message": "404 Not Found"}), "does not open as an image"),
                                          (b"<html>sign in</html>", "does not open as an image")])
def test_a_gitlab_upload_that_does_not_open_is_refused(answer, word):
    shot, _ = screenshot("gitlab")
    s = Scn(paths=["web/src/Lobby.tsx"], body=shot + "\n\nFixes #1\n",
            uploads={f"{SHOT_SECRET}/after.png": answer})
    out, fake = run("gitlab", s)
    assert not merged(fake)
    assert word in out["refused"][0], out


@pytest.mark.parametrize("answer", ["timeout", (502, {"message": "bad gateway"})])
def test_a_screenshot_the_forge_does_not_answer_about_holds_the_merge_request(answer):
    def slow(_data):
        raise TimeoutError("timed out")
    shot, _ = screenshot("gitlab")
    s = Scn(paths=["web/src/Lobby.tsx"], body=shot + "\n\nFixes #1\n",
            uploads={f"{SHOT_SECRET}/after.png": slow if answer == "timeout" else answer})
    out, fake = run("gitlab", s)
    assert not merged(fake)
    assert "could not open screenshot" in out["refused"][0] and "asking again later" in out["refused"][0], out


@pytest.mark.parametrize("version", ["17.3.6-ee", (403, {"message": "403 Forbidden"}), "unknown"])
def test_a_gitlab_without_the_uploads_api_counts_an_upload_by_its_shape(version):
    # GitLab reads an upload through the API from 17.4 on; before it, or when `/version` cannot
    # be read, every valid upload would answer 404. The link's shape is then the check.
    shot, _ = screenshot("gitlab")
    s = Scn(paths=["web/src/Lobby.tsx"], body=shot + "\n\nFixes #1\n", gitlab_version=version)
    out, fake = run("gitlab", s)
    assert merged(fake), out
    assert not [c for c in fake.calls if "/uploads/" in c[1]]
    out, fake = run("gitlab", Scn(paths=["web/src/Lobby.tsx"], gitlab_version=version,
                                  body=f"![a]({RAW})\n\nFixes #1\n"))
    assert not merged(fake) and "is not an upload on this forge" in out["refused"][0]


def test_a_gitlab_version_that_does_not_answer_holds_and_is_asked_again():
    shot, uploads = screenshot("gitlab")
    s = Scn(paths=["web/src/Lobby.tsx"], body=shot + "\n\nFixes #1\n", uploads={f"{SHOT_SECRET}/after.png": b"<html>"},
            gitlab_version=(502, {"message": "bad gateway"}))
    forge, fake = build("gitlab", s)
    out = merger.merge_pass(forge)
    assert not merged(fake) and "could not open screenshot" in out["refused"][0], out
    assert forge._uploads is None  # not kept: the next pass asks again


def test_many_links_by_anyone_do_not_crowd_out_a_screenshot_after_them():
    # #456, review of !480: every link is looked at; only uploads cost a read.
    shot, uploads = screenshot("gitlab")
    spam = "".join(f"![x](https://images.example/{i}.png)" for i in range(500))
    s = Scn(paths=["web/src/Lobby.tsx"], body="Fixes #1\n", uploads=uploads,
            comments=[("mallory", spam), ("crew", shot)])
    out, fake = run("gitlab", s)
    assert merged(fake), out


def test_a_cut_answer_about_an_upload_holds_the_merge_request():
    import http.client

    def cut(_data):
        raise http.client.IncompleteRead(b"\x89PNG", 1000)
    shot, _ = screenshot("gitlab")
    s = Scn(paths=["web/src/Lobby.tsx"], body=shot + "\n\nFixes #1\n", uploads={f"{SHOT_SECRET}/after.png": cut})
    out, fake = run("gitlab", s)
    assert not merged(fake)
    assert "could not open screenshot" in out["refused"][0] and "IncompleteRead" in out["refused"][0], out


def test_links_that_are_no_upload_do_not_use_up_the_bound():
    shot, uploads = screenshot("gitlab")
    others = "".join(f"![x](https://images.example/{i}.png)\n" for i in range(6))
    out, fake = run("gitlab", Scn(paths=["web/src/Lobby.tsx"], body=others + shot + "\n\nFixes #1\n", uploads=uploads))
    assert merged(fake), out


def test_one_screenshot_that_opens_is_enough_and_at_most_four_links_are_asked():
    gone = [f"/uploads/{c * 32}/gone.png" for c in "abcdef"]
    s = Scn(paths=["web/src/Lobby.tsx"], body="".join(f"![x]({g})\n" for g in gone) + "\n\nFixes #1\n")
    out, fake = run("gitlab", s)
    assert not merged(fake)
    assert "2 more link(s) not checked" in out["refused"][0], out
    assert len([c for c in fake.calls if "/uploads/" in c[1]]) == 4
    shot, uploads = screenshot("gitlab")
    s = Scn(paths=["web/src/Lobby.tsx"], body=f"![x]({gone[0]})\n{shot}\n\nFixes #1\n", uploads=uploads)
    out, fake = run("gitlab", s)
    assert merged(fake), out


def test_refusal_is_commented_once_per_sha_and_reason(kind):
    s = Scn(open_threads=1)
    out, fake = run(kind, s)
    first = comments_posted(fake)
    assert len(first) == 1 and "<!-- factory-merger sha=" in first[0]
    s.comments = [("merger-bot", first[0])]
    out, fake = run(kind, s)
    assert not comments_posted(fake) and not out["refused"]


def test_behind_is_rebased(kind):
    out, fake = run(kind, Scn(mergeable="behind"))
    assert not merged(fake)
    assert out["rebased"], out
    assert fake.writes("PUT", "/rebase") or fake.writes("PUT", "/update-branch")


def test_conflict_is_handed_to_a_person(kind):
    out, fake = run(kind, Scn(mergeable="conflict"))
    assert not merged(fake) and "has conflicts" in out["refused"][0]


def test_mergeability_still_computing_waits(kind):
    out, fake = run(kind, Scn(mergeable="checking"))
    assert not merged(fake) and not out["refused"]


FEATURE = "feature/team-mode"


def feature_scn(**kw):
    args = dict(target=FEATURE, body="Step 2 of the design.\n\nFixes #4\n", branches={"main", FEATURE},
                issues={4: {"events": [("2026-01-01", "add", "tier::3", "alice")], "open": True}},
                checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"),
                        ("ai-review-m-two", "success")])
    args.update(kw)
    return Scn(**args)


def test_feature_branch_step_merges_and_closes_issues(kind):
    s = feature_scn()
    s.files = {(FEATURE, "factory.yml"): factory_yml(kind)}
    out, fake = run(kind, s)
    assert merged(fake), out
    closes = [c for c in fake.calls if c[0] in ("PUT", "PATCH") and c[1].endswith("/issues/4")]
    assert closes, fake.calls
    assert any("done in `feature/team-mode`" in b for b in comments_posted(fake))


def test_feature_branch_rules_are_stricter_never_looser(kind):
    stricter = factory_yml(kind).replace("checks: [check, e2e, ai-review], automerge: false, needs_start",
                                         "checks: [check, e2e, ai-review, docs], automerge: false, needs_start")
    stricter = stricter.replace("  e2e:", "  docs: {job: docs" + (", workflow: .github/workflows/ci.yml"
                                                               if kind == "github" else "") + "}\n  e2e:")
    stricter = stricter.replace("humans: [alice]", "humans: [crew-bot]").replace("crew: [crew, crew-bot]", "crew: [crew]")
    s = feature_scn()
    s.files = {(FEATURE, "factory.yml"): stricter}
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "required check did not run: docs" in out["refused"][0]
    # crew-bot is a human only in the feature branch's own file: that does not count
    s = feature_scn(paths=["docs/designs/team-mode.md"], approvers=[("crew-bot", None)],
                    checks=[("check", "success"), ("e2e", "success"), ("docs", "success"),
                            ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    s.files = {(FEATURE, "factory.yml"): stricter}
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "needs a person's approval" in out["refused"][0]


def test_feature_into_default_needs_a_person(kind):
    s = Scn(source=FEATURE, target="main", branches={"main", FEATURE}, body="Team mode.\n\nFixes #4\n",
            issues={4: {"events": [("2026-01-01", "add", "tier::3", "alice")], "open": True}},
            checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "merges feature branch feature/team-mode into main" in out["refused"][0]
    s.approvers = [("alice", None)]
    out, fake = run(kind, s)
    assert merged(fake), out


def test_mr_into_other_branch_is_ignored(kind):
    out, fake = run(kind, Scn(target="release/1.x"))
    assert not merged(fake) and not out["refused"]


def test_no_factory_yml_is_quiet(kind):
    forge, fake = build(kind, Scn())
    fake.routes = {k: v for k, v in fake.routes.items() if "factory.yml" not in k[1]}
    out = merger.merge_pass(forge)
    assert out.get("quiet") and not merged(fake)


def test_invalid_factory_yml_reports(kind):
    out, fake = run(kind, Scn(), cfg_text="version: 2\n")
    assert "invalid" in out["error"] and not merged(fake)


def test_forge_kind_mismatch_reports(kind):
    other = "github" if kind == "gitlab" else "gitlab"
    out, fake = run(kind, Scn(), cfg_text=factory_yml(other))
    assert "merger runs against" in out["error"] and not merged(fake)


# ---------------------------------------------------------------- GitHub only


def test_github_same_named_check_from_another_workflow_does_not_count():
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "success", ".github/workflows/evil.yml"),
                    ("ai-review-m-two", "success")])
    out, fake = run("github", s)
    assert not merged(fake)
    assert "required check did not run: ai-review-m-one" in out["refused"][0]


T = "pull_request_target"   # #712: the run of the default branch's copy of the workflow


def test_github_reviews_are_read_from_the_pull_request_target_run():
    """#712 (docs/designs/workflow-key.md, D2): the workflow runs twice per head. The reviews of the
    `pull_request_target` run count; the `pull_request` run's skipped ones are no review."""
    # The `pull_request` run listed last (the newest ids): its skipped reviews still do not count.
    s = Scn(checks=[("factory-tier", "success", "", "", T), ("factory-docs", "skipped", "", "", T),
                    ("ai-review-m-one", "success", "", "", T), ("ai-review-m-two", "success", "", "", T),
                    ("check", "success"), ("factory-tier", "success"),
                    ("ai-review-m-one", "skipped"), ("ai-review-m-two", "skipped")])
    out, fake = run("github", s)
    assert merged(fake), out


def test_github_a_failed_review_of_the_pull_request_target_run_blocks():
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "skipped"), ("ai-review-m-two", "skipped"),
                    ("ai-review-m-one", "failed", "", "", T), ("ai-review-m-two", "success", "", "", T)])
    out, fake = run("github", s)
    assert not merged(fake)


def test_github_a_pull_request_runs_reviews_do_not_stand_in_once_the_target_run_exists():
    """A branch's own `pull_request` copy of factory.yml could make its reviews pass: once the head
    has a `pull_request_target` run, only that run's reviews count."""
    s = Scn(checks=[("ai-review-m-one", "pending", "", "", T), ("ai-review-m-two", "pending", "", "", T),
                    ("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run("github", s)
    assert not merged(fake)


def test_github_a_forged_pull_request_review_does_not_win_the_race_with_a_late_target_run():
    """Review of d09ef339: the target branch's workflow has the `pull_request_target` trigger, so
    that run comes. Until it is listed, the branch's own green `pull_request` jobs of the
    reviews' names are no reviews: the merger waits."""
    wf = {("main", ".github/workflows/factory.yml"): "on:\n  pull_request:\n  pull_request_target:\n"}
    s = Scn(checks=[("check", "success"), ("factory-tier", "success"),
                    ("ai-review-m-one", "success"), ("ai-review-m-two", "success")], files=wf)
    out, fake = run("github", s)
    assert not merged(fake)
    assert "required check did not run" in out["refused"][0]


def test_github_the_trigger_is_read_from_the_default_branch_for_a_feature_target():
    """Review of 874815cd: GitHub runs `pull_request_target` from the DEFAULT branch's workflow for
    every pull request. During a staged upgrade the feature branch has the new trigger and the
    default branch the old file: no target run comes, so the `pull_request` reviews count."""
    new = "on:\n  pull_request:\n  pull_request_target:\n"
    s = Scn(target="feature/x", branches={"feature/x"},
            checks=[("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")],
            files={("feature/x", ".github/workflows/factory.yml"): new,
                   ("main", ".github/workflows/factory.yml"): "on:\n  pull_request:\n"})
    out, fake = run("github", s)
    assert not any("required check did not run" in x for x in out["refused"]), out
    reads = [c for c in fake.calls if c[1].endswith("/contents/.github/workflows/factory.yml")]
    assert reads, fake.calls


@pytest.mark.parametrize("trigger", [True, False])
@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_github_reviews_of_another_event_never_count(trigger, event):
    """Review of 21547510 (re-run): a branch can add `push` or `workflow_dispatch` to its own copy
    of the workflow and make green jobs of the reviews' names there. A review counts only from the
    run of its own event: `pull_request_target` with the trigger, `pull_request` without it."""
    real = "pull_request_target" if trigger else "pull_request"
    wf = {("main", ".github/workflows/factory.yml"):
          "on:\n  pull_request:\n" + ("  pull_request_target:\n" if trigger else "")}
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "failed", "", "", real),
                    ("ai-review-m-two", "failed", "", "", real),
                    ("ai-review-m-one", "success", "", "", event), ("ai-review-m-two", "success", "", "", event)],
            files=wf)
    out, fake = run("github", s)
    assert not merged(fake), out


def test_github_a_workflow_the_merger_cannot_read_decides_nothing():
    wf = {("main", ".github/workflows/factory.yml"): RuntimeError("boom")}
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")], files=wf)
    out, fake = run("github", s)
    assert not merged(fake) and out["errors"], out


def test_github_skipped_reviews_of_the_pull_request_run_wait_for_the_target_run():
    """Before the `pull_request_target` run is listed, the `pull_request` run's skipped reviews read
    as reviews that did not run yet, never as reviews skipped by the tier."""
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "skipped"), ("ai-review-m-two", "skipped")])
    out, fake = run("github", s)
    assert not merged(fake)
    assert "required check did not run" in out["refused"][0]


def test_github_the_setup_pull_request_is_reviewed_in_its_pull_request_run():
    """The setup pull request has no `pull_request_target` run (the default branch has no workflow
    yet): its bootstrap reviews are its `pull_request` run's."""
    s = Scn(checks=[("check", "success"), ("factory-tier", "success"),
                    ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run("github", s)
    assert merged(fake), out


def test_github_check_from_another_app_does_not_count():
    s = Scn(checks=[("check", "success", ".github/workflows/ci.yml", "some-app"),
                    ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run("github", s)
    assert not merged(fake)
    assert "required check did not run: check" in out["refused"][0]


def test_github_approval_of_an_older_commit_does_not_count():
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", OTHER)])
    out, fake = run("github", s)
    assert not merged(fake)


def test_gitlab_approval_of_an_older_head_does_not_count():
    # GitLab Free keeps approvals across pushes: an approval given before the head was pushed
    # is not an approval of the head.
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", OTHER)])
    out, fake = run("gitlab", s)
    assert not merged(fake)
    assert "needs a person's approval" in out["refused"][0]


# GitLab push history of the head (HEAD = A, OTHER = B): every push adds a diff version.
_A_PUSHED, _B_PUSHED, _A_AGAIN = "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z", "2026-01-04T00:00:00Z"


def test_gitlab_approval_of_the_head_after_its_only_push_counts():
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)],
            versions=[(HEAD, _A_PUSHED)], approved_at="2026-01-03T00:00:00Z")
    _out, fake = run("gitlab", s)
    assert merged(fake)


def test_gitlab_approval_of_a_then_head_b_does_not_count():
    # A, alice approves A, then B is pushed: the approval is older than the head's push.
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)],
            versions=[(OTHER, _A_PUSHED), (HEAD, _A_AGAIN)], approved_at="2026-01-03T00:00:00Z")
    out, fake = run("gitlab", s)
    assert not merged(fake)
    assert "needs a person's approval" in out["refused"][0]


def test_gitlab_approval_of_b_does_not_count_after_a_is_pushed_again():
    # A, B, alice approves B, A is force-pushed back: GitLab CE keeps the approval, and the
    # first version with A's sha is older than it. Only the newest push of A counts.
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)],
            versions=[(HEAD, _A_PUSHED), (OTHER, _B_PUSHED), (HEAD, _A_AGAIN)],
            approved_at="2026-01-03T00:00:00Z")
    out, fake = run("gitlab", s)
    assert not merged(fake)
    assert "needs a person's approval" in out["refused"][0]


def test_gitlab_approval_after_a_is_pushed_again_counts():
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)],
            versions=[(HEAD, _A_PUSHED), (OTHER, _B_PUSHED), (HEAD, _A_AGAIN)],
            approved_at="2026-01-05T00:00:00Z")
    _out, fake = run("gitlab", s)
    assert merged(fake)


def test_gitlab_approval_at_the_same_time_as_the_push_does_not_count():
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)],
            versions=[(OTHER, _A_PUSHED), (HEAD, _A_AGAIN)], approved_at=_A_AGAIN)
    _out, fake = run("gitlab", s)
    assert not merged(fake)


def test_gitlab_version_without_a_time_counts_nobody():
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)],
            versions=[(HEAD, _A_PUSHED), (OTHER, None)], approved_at="2026-01-03T00:00:00Z")
    _out, fake = run("gitlab", s)
    assert not merged(fake)


def test_gitlab_newest_version_not_the_head_counts_nobody():
    # The merge request answers head A while its newest version is B (read in between pushes).
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)],
            versions=[(HEAD, _A_PUSHED), (OTHER, _B_PUSHED)], approved_at="2026-01-03T00:00:00Z")
    _out, fake = run("gitlab", s)
    assert not merged(fake)


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_approval_by_a_bot_listed_in_humans_does_not_count(kind):
    s = Scn(paths=["db/migrations/1.py"], approvers=[("alice", None)], bots={"alice"})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "needs a person's approval" in out["refused"][0]


def test_github_merge_deletes_the_source_branch():
    out, fake = run("github", Scn())
    assert fake.writes("DELETE", "/git/refs/heads/crew/fix-1")


def test_gitlab_self_managed_url_with_path_prefix():
    forge, fake = build("gitlab", Scn())
    merger.merge_pass(forge)
    assert fake.calls and all(not c[1].startswith("/api/v4") for c in fake.calls)  # prefix stripped once
    assert forge.http.api == "https://git.example/gitlab/api/v4"


def test_github_api_addresses():
    from forges import GitHub, github_api

    assert github_api("https://github.com") == "https://api.github.com"
    assert github_api("https://acme.ghe.com") == "https://api.acme.ghe.com"
    assert github_api("https://ghe.corp.example") == "https://ghe.corp.example/api/v3"
    assert GitHub("https://ghe.corp.example/api/v3", "o/r", "t").graphql == "https://ghe.corp.example/api/graphql"
    assert GitHub("https://api.github.com", "o/r", "t").graphql == "https://api.github.com/graphql"


def test_forge_error_on_one_mr_is_reported_not_raised(kind):
    forge, fake = build(kind, Scn())
    fake.routes = {k: v for k, v in fake.routes.items() if "label_events" not in k[1] and "timeline" not in k[1]}
    out = merger.merge_pass(forge)
    assert not merged(fake)
    assert out["errors"] and "HTTP 404" in out["errors"][0]
    assert "HTTP 404" in merger.summary(out)


# ---------------------------------------------------------------- default branch synced into a feature branch

MIG = "db/migrations/0002.py"


MIG1 = "db/migrations/0001.py"
LOCK = "factory/review-calibration.md"


def sync_scn(**kw):
    """main merged INTO the feature branch: its gate-path changes were approved on main."""
    args = dict(source="main", title="Sync main into feature/team-mode", body="Sync.\n",
                paths=[MIG, LOCK, "app/counter.py"])
    args.update(kw)
    return feature_scn(**args)


def test_sync_from_default_needs_no_new_approval_for_gate_paths_already_on_default(kind):
    s = sync_scn()
    s.files = {("main", MIG): "MIGRATION\n", (HEAD, MIG): "MIGRATION\n",
               ("main", LOCK): "CAL\n", (HEAD, LOCK): "CAL\n"}
    out, fake = run(kind, s)
    assert merged(fake), out
    assert not out["refused"]


def test_sync_that_changes_a_gate_path_beyond_default_needs_a_person(kind):
    s = sync_scn()
    s.files = {("main", MIG): "MIGRATION\n", (HEAD, MIG): "MIGRATION + EXTRA\n",
               ("main", LOCK): "CAL\n", (HEAD, LOCK): "CAL\n"}
    out, fake = run(kind, s)
    assert not merged(fake)
    word = "merge request" if kind == "gitlab" else "pull request"
    assert out["refused"][0].endswith(f"touches {MIG}: needs a person's approval on the {word}")
    s.approvers = [("alice", None)]
    out, fake = run(kind, s)
    assert merged(fake), out


def test_sync_deleting_a_gate_path_still_needs_a_person(kind):
    # absent on both sides cannot be told from a head the forge cannot read: strict
    s = sync_scn(paths=[MIG1, "app/counter.py"])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert f"touches {MIG1}" in out["refused"][0]


def test_sync_gate_path_unreadable_falls_back_to_strict(kind):
    s = sync_scn()
    s.files = {("main", MIG): RuntimeError("down"), (HEAD, MIG): "MIGRATION\n",
               ("main", LOCK): "CAL\n", (HEAD, LOCK): "CAL\n"}
    out, fake = run(kind, s)
    assert not merged(fake)
    assert f"touches {MIG}, {LOCK}: needs a person's approval" in out["refused"][0]


def test_gate_path_equal_to_default_still_needs_a_person_into_default(kind):
    s = Scn(paths=[MIG])
    s.files = {("main", MIG): "MIGRATION\n", (HEAD, MIG): "MIGRATION\n"}
    out, fake = run(kind, s)
    assert not merged(fake)
    assert f"touches {MIG}" in out["refused"][0]


# ---------------------------------------------------------------- the default branch is red


def _issue_writes(fake, number=None):
    return [c for c in fake.calls if c[0] in ("POST", "PUT", "PATCH")
            and (c[1].endswith("/issues") or (number and c[1].endswith(f"/issues/{number}")))]


def test_red_main_opens_one_issue_and_holds(kind):
    out, fake = run(kind, Scn(main="red", main_failed=["unit", "e2e-web"]))
    assert not merged(fake)
    create = [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/issues")]
    assert len(create) == 1
    body = create[0][2].get("description") or create[0][2].get("body")
    assert "`e2e-web`, `unit`" in body and "flaky" not in body and "lint" not in body
    labels = create[0][2]["labels"]
    assert labels in ("factory: main red", ["factory: main red"])
    assert "main red" in out["main"] and "opened #20" in out["main"]
    assert out["held"] == [("!" if kind == "gitlab" else "#") + "7"]
    held = [b for b in comments_posted(fake) if "Merger: holding" in b]
    assert len(held) == 1 and "main-red issue=20" in held[0]
    assert "held" in merger.summary(out)


def test_red_main_issue_carries_the_scope_label_with_scope_mode_own(kind):
    """#189: a crew in the factory's scope takes the fix; nobody files a second issue for it."""
    out, fake = run(kind, Scn(main="red"), factory_yml(kind, "scope: {mode: own, label: factory}\n"))
    create = [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/issues")]
    assert len(create) == 1
    labels = create[0][2]["labels"]
    assert labels in ("factory: main red,factory", ["factory: main red", "factory"]), labels


def test_a_newer_scheduled_pipeline_does_not_stand_for_the_default_branch():
    # #112: the weekly budget schedule runs one job on the default branch; a green one
    # newer than the red push pipeline must not let the merger merge on a red branch.
    s = Scn(main="red", main_failed=["unit"])
    forge, fake = build("gitlab", s)
    key = ("GET", "/projects/grp/app/pipelines")
    fake.routes[key] = [{"id": 71, "sha": "f" * 40, "status": "success", "source": "schedule",
                         "web_url": "https://git.example/p/71"}] + [dict(r, source="push") for r in fake.routes[key]]
    out = merger.merge_pass(forge)
    assert not merged(fake) and "main red" in out["main"], out


def test_a_newer_failed_scheduled_pipeline_still_makes_the_default_branch_red():
    # A user's nightly full run that fails holds merges, though its pipeline is a scheduled one.
    s = Scn(main="green")
    forge, fake = build("gitlab", s)
    key = ("GET", "/projects/grp/app/pipelines")
    fake.routes[key] = [{"id": 72, "sha": "f" * 40, "status": "failed", "source": "schedule",
                         "web_url": "https://git.example/p/72"}] + [dict(r, source="push") for r in fake.routes[key]]
    fake.routes[("GET", "/projects/grp/app/pipelines/72/jobs")] = [
        {"id": 720, "name": "e2e", "status": "failed", "allow_failure": False}]
    out = merger.merge_pass(forge)
    assert not merged(fake) and "main red" in out["main"], out


def test_a_failed_scheduled_run_that_is_not_the_newest_holds_nothing():
    s = Scn(main="green")
    forge, fake = build("gitlab", s)
    key = ("GET", "/projects/grp/app/pipelines")
    fake.routes[key] = [{"id": 73, "sha": "f" * 40, "status": "success", "source": "schedule"},
                        {"id": 72, "sha": "f" * 40, "status": "failed", "source": "schedule"}] + [
        dict(r, source="push") for r in fake.routes[key]]
    out = merger.merge_pass(forge)
    assert merged(fake), out


def test_red_main_with_the_issue_open_comments_once_and_updates_only_on_change(kind):
    import merger as m

    body = m.red_body("main", ["unit"], "https://git.example/p/70" if kind == "gitlab" else "commit " + "e" * 12)
    s = Scn(main="red", red_issue=body, comments=[("merger-bot", "held <!-- factory-merger main-red issue=20 -->")])
    out, fake = run(kind, s)
    assert not merged(fake) and not comments_posted(fake) and not out["held"] and not out.get("main")
    assert not _issue_writes(fake, 20)
    s.main_failed = ["unit", "api"]
    out, fake = run(kind, s)
    upd = _issue_writes(fake, 20)
    assert len(upd) == 1 and "`api`, `unit`" in (upd[0][2].get("description") or upd[0][2].get("body"))
    assert "still red" in out["main"] and not merged(fake)


def test_pending_main_keeps_an_open_hold(kind):
    out, fake = run(kind, Scn(main="pending", red_issue="old"))
    assert not merged(fake) and out["held"]
    out, fake = run(kind, Scn(main="pending"))
    assert merged(fake), out


def test_green_main_closes_the_issue_and_merges(kind):
    out, fake = run(kind, Scn(main="green", red_issue="old"))
    assert merged(fake), out
    close = [c for c in fake.calls if c[0] in ("PUT", "PATCH") and c[1].endswith("/issues/20")]
    assert close and close[0][2].get("state_event", close[0][2].get("state")) in ("close", "closed")
    assert any("green again" in b for b in comments_posted(fake))
    assert "closed #20" in out["main"]


# ---------------------------------------------------------------- #503: one issue for one red

P = "/projects/grp/app"
GREEN_NOTE = "Merger: `main` is green again (x). Merging resumes.\n\n<!-- factory-merger main-green -->"


def _red_closed(forge_fake, notes):
    """The red issue #20 is closed and none is open; `notes` are its comments (author, body)."""
    r = forge_fake.routes
    r[("GET", f"{P}/issues?state=opened")] = []
    r[("GET", f"{P}/issues?state=closed")] = [{"iid": 20, "labels": ["factory: main red"]}]
    r[("GET", f"{P}/issues/20/notes")] = [{"author": {"username": a}, "body": b, "created_at": f"2026-11-26T0{i}:00:00Z"}
                                          for i, (a, b) in enumerate(notes)]


def _created(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1] == f"{P}/issues"]


def _reopened(fake, n=20):
    return [c for c in fake.calls if c[0] == "PUT" and c[1] == f"{P}/issues/{n}"
            and (c[2] or {}).get("state_event") == "reopen"]


def test_the_red_of_2026_11_26_keeps_one_issue_from_red_to_green():
    """#503, a replay of #451/#452: red opens the issue; a push with `Fixes #451` closes it while
    the branch is still red; the next pass reopens that same issue and creates none; green closes
    it with "green again"."""
    out, fake = run("gitlab", Scn(main="red", main_failed=["ee-install"]))
    assert len(_created(fake)) == 1 and "opened #20" in out["main"], out
    forge, fake = build("gitlab", Scn(main="red", main_failed=["ee-install"]))
    _red_closed(fake, [])
    out = merger.merge_pass(forge)
    assert _reopened(fake) and not _created(fake) and not merged(fake), out
    assert "reopened #20" in out["main"] and out["held"]
    body = [c[2]["description"] for c in fake.calls if c[0] == "PUT" and c[1] == f"{P}/issues/20" and "description" in (c[2] or {})]
    assert body and "`ee-install`" in body[0]
    said = [c[2]["body"] for c in fake.calls if c[0] == "POST" and c[1] == f"{P}/issues/20/notes"]
    assert len(said) == 1 and "still red; reopened (it was closed before the branch was green)" in said[0]
    out, fake = run("gitlab", Scn(main="green", red_issue="old"))
    assert merged(fake) and "closed #20" in out["main"] and any("green again" in b for b in comments_posted(fake))


def test_after_green_again_a_new_red_gets_a_new_issue():
    forge, fake = build("gitlab", Scn(main="red"))
    _red_closed(fake, [("merger-bot", GREEN_NOTE)])
    out = merger.merge_pass(forge)
    assert len(_created(fake)) == 1 and not _reopened(fake), out


def test_a_red_issue_reopened_by_the_merger_and_closed_again_by_a_push_is_reopened_again():
    reopened = "Merger: `main` is still red; reopened (...).\n\n<!-- factory-merger main-reopened -->"
    forge, fake = build("gitlab", Scn(main="red"))
    _red_closed(fake, [("merger-bot", GREEN_NOTE), ("merger-bot", reopened)])
    out = merger.merge_pass(forge)
    assert _reopened(fake) and not _created(fake), out


def test_a_red_issue_a_person_closed_by_hand_while_red_is_reopened():
    forge, fake = build("gitlab", Scn(main="red"))
    _red_closed(fake, [("alice", "fixed, closing")])
    out = merger.merge_pass(forge)
    assert _reopened(fake) and not _created(fake), out


def test_a_green_note_counts_only_from_a_merger_account_when_one_is_set():
    """Anyone who may comment can write the marker: with `merger` set, a person's copy of the
    green note does not stop the reopen, and the merger's own does."""
    cfg = factory_yml("gitlab", "merger: [merger-bot]\n")
    forge, fake = build("gitlab", Scn(main="red"), cfg)
    _red_closed(fake, [("alice", GREEN_NOTE)])
    assert _reopened(fake) == [] and merger.merge_pass(forge) and _reopened(fake)
    forge, fake = build("gitlab", Scn(main="red"), cfg)
    _red_closed(fake, [("merger-bot", GREEN_NOTE)])
    merger.merge_pass(forge)
    assert not _reopened(fake) and len(_created(fake)) == 1


@pytest.mark.parametrize("gone", ["notes", "closed list"])
def test_a_closed_issue_that_cannot_be_read_reopens_nothing_and_still_holds(gone):
    """Review of !524: the lookup of the closed issue is optional; when it fails the merger opens
    a new issue as before, so a red default branch is never left without a hold."""
    forge, fake = build("gitlab", Scn(main="red"))
    _red_closed(fake, [])
    key = ("GET", f"{P}/issues/20/notes") if gone == "notes" else ("GET", f"{P}/issues?state=closed")
    fake.routes[key] = (500, {"message": "500 Internal Server Error"})
    out = merger.merge_pass(forge)
    assert not _reopened(fake) and len(_created(fake)) == 1 and not merged(fake) and out["held"], out


R = "/repos/grp/app"


def _gh_red_closed(forge_fake, notes, closed=None):
    """GitHub: the red issue #20 is closed and none is open (#543); `closed` is the closed list,
    by default a pull request first (GitHub lists them among issues) and then #20."""
    r = forge_fake.routes
    r[("GET", f"{R}/issues?state=open")] = [{"number": 5, "pull_request": {}}]
    r[("GET", f"{R}/issues?state=closed")] = closed if closed is not None else [
        {"number": 31, "pull_request": {}}, {"number": 20, "labels": [{"name": "factory: main red"}]}]
    r[("GET", f"{R}/issues/20/comments")] = [{"user": {"login": a}, "body": b, "created_at": f"2026-11-26T0{i}:00:00Z"}
                                             for i, (a, b) in enumerate(notes)]


def _gh_created(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1] == f"{R}/issues"]


def _gh_reopened(fake, n=20):
    return [c for c in fake.calls if c[0] == "PATCH" and c[1] == f"{R}/issues/{n}" and (c[2] or {}).get("state") == "open"]


def test_github_a_red_issue_a_fixs_push_closed_is_reopened_and_no_second_one_opens():
    """The done-when of #543, with a fake GitHub: the default branch red, its issue closed by a
    fix's push, still red: the same issue is open again, its list of failed checks updated, and
    no second issue exists."""
    forge, fake = build("github", Scn(main="red", main_failed=["ee-install"]))
    _gh_red_closed(fake, [])
    out = merger.merge_pass(forge)
    assert _gh_reopened(fake) and not _gh_created(fake) and not merged(fake), out
    assert "reopened #20" in out["main"] and out["held"]
    body = [c[2]["body"] for c in fake.calls if c[0] == "PATCH" and c[1] == f"{R}/issues/20" and "body" in (c[2] or {})]
    assert body and "`ee-install`" in body[0]
    said = [c[2]["body"] for c in fake.calls if c[0] == "POST" and c[1] == f"{R}/issues/20/comments"]
    assert len(said) == 1 and "still red; reopened (it was closed before the branch was green)" in said[0]


def test_github_after_green_again_a_new_red_gets_a_new_issue():
    """The done-when of #543: after the merger's own "green again" a new red opens a new issue."""
    forge, fake = build("github", Scn(main="red"))
    _gh_red_closed(fake, [("merger-bot", GREEN_NOTE)])
    out = merger.merge_pass(forge)
    assert len(_gh_created(fake)) == 1 and not _gh_reopened(fake), out


def test_github_with_only_pull_requests_closed_a_red_gets_a_new_issue():
    forge, fake = build("github", Scn(main="red"))
    _gh_red_closed(fake, [], closed=[{"number": 31, "pull_request": {}}])
    out = merger.merge_pass(forge)
    assert len(_gh_created(fake)) == 1 and not _gh_reopened(fake), out


def test_red_main_does_not_hold_feature_branch_steps(kind):
    s = feature_scn(main="red")
    s.files = {(FEATURE, "factory.yml"): factory_yml(kind)}
    out, fake = run(kind, s)
    assert merged(fake), out


def test_main_status_unreadable_is_reported_and_holds_nothing(kind):
    forge, fake = build(kind, Scn())
    gone = ("/projects/grp/app/pipelines", "/repos/grp/app/commits/main")
    fake.routes = {k: v for k, v in fake.routes.items() if not (k[0] == "GET" and k[1] in gone)}
    out = merger.merge_pass(forge)
    assert merged(fake)
    assert any("could not read its status" in e for e in out["errors"])


def test_gitlab_fork_pipeline_never_counts():
    # A fork's merge request lists the fork's own pipelines too; they run the fork's CI config,
    # so their job names prove nothing (case: ofetch mirror setup MR, claude-opus-5.5 round 3).
    forge, fake = build("gitlab", Scn())
    key = next(k for k in fake.routes if k[0] == "GET" and k[1].endswith("/pipelines")
               and "/merge_requests/" in k[1])
    for p in fake.routes[key]:
        p["project_id"] = 2
    out = merger.merge_pass(forge)
    assert not merged(fake), out


def test_a_green_review_that_skipped_itself_is_no_review():
    # #99: on GitLab a skipped review (out of scope at pipeline time) ends green with a
    # [FACTORY-SKIPPED] line; the merger must not take it as a PASS.
    out, fake = run("gitlab", Scn(skipped={"ai-review-m-one": HEAD}))
    assert not merged(fake), out
    assert "required check skipped itself when the pipeline ran" in out["refused"][0]
    assert "ai-review-m-one" in out["refused"][0]


def test_a_skip_line_for_another_head_does_not_count():
    out, fake = run("gitlab", Scn(skipped={"ai-review-m-one": OTHER}))
    assert merged(fake), out


def test_skipped_for_reads_the_head_only():
    from fcore import skipped_for

    assert skipped_for(f"x\n2026-01-02T00:00:00Z 01O [FACTORY-SKIPPED] {HEAD} not required\n", HEAD)
    assert skipped_for(f"[FACTORY-SKIPPED] {HEAD}\n", HEAD.upper())
    assert not skipped_for(f"[FACTORY-SKIPPED] {OTHER}\n", HEAD)
    assert not skipped_for(f"said [FACTORY-SKIPPED] {HEAD} in a sentence\n", HEAD)


def _steps_yml(kind):
    """The harness rules with #96's step rules on: a step needs `check` and the AI reviews."""
    return factory_yml(kind).replace('designs: {dir: docs/designs, branches: "feature/*"}',
                                     'designs: {dir: docs/designs, branches: "feature/*", step_checks: [check, ai-review]}')


def test_a_step_into_a_feature_branch_needs_only_the_step_checks_and_no_approval(kind):
    # #96: a step that touches the factory's code merges with its step checks green, no person.
    cfg = _steps_yml(kind)
    s = feature_scn(paths=["factory/fcore.py"], checks=[("check", "success"), ("ai-review-m-one", "success"),
                                                         ("ai-review-m-two", "success")])
    s.files = {(FEATURE, "factory.yml"): cfg}
    out, fake = run(kind, s, cfg)
    assert merged(fake), out


def test_the_same_change_into_the_default_branch_keeps_every_rule(kind):
    cfg = _steps_yml(kind)
    s = Scn(paths=["factory/fcore.py"], body="Fixes #4\n",
            issues={4: {"events": [("2026-01-01", "add", "tier::3", "alice")], "open": True}},
            checks=[("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run(kind, s, cfg)
    assert not merged(fake) and "required check did not run: e2e" in out["refused"][0], out


@pytest.mark.parametrize("path", ["docs/designs/team-mode.md", "factory.yml"])
def test_a_step_that_changes_the_rules_or_a_design_waits_for_a_person(kind, path):
    cfg = _steps_yml(kind)
    s = feature_scn(paths=[path], checks=[("check", "success"), ("ai-review-m-one", "success"),
                                          ("ai-review-m-two", "success")])
    s.files = {(FEATURE, "factory.yml"): cfg}
    out, fake = run(kind, s, cfg)
    assert not merged(fake) and "needs a person's approval" in out["refused"][0], out


def test_the_feature_branch_cannot_loosen_the_step_rules(kind):
    # The feature branch's own file adds a required check and a gate path: they hold.
    cfg = _steps_yml(kind)
    own = cfg.replace("checks: [check, e2e, ai-review], automerge: false, needs_start",
                      "checks: [check, e2e, ai-review, docs], automerge: false, needs_start")
    own = own.replace("  e2e:", "  docs: {job: docs" + (", workflow: .github/workflows/ci.yml"
                                                       if kind == "github" else "") + "}\n  e2e:")
    own = own.replace('"docs/designs/**"]', '"docs/designs/**", "app/**"]')
    s = feature_scn(paths=["app/counter.py"], checks=[("check", "success"), ("ai-review-m-one", "success"),
                                                      ("ai-review-m-two", "success")])
    s.files = {(FEATURE, "factory.yml"): own}
    out, fake = run(kind, s, cfg)
    assert not merged(fake) and "required check did not run: docs" in out["refused"][0], out


def test_a_broader_gate_glob_does_not_drop_the_designs_from_a_step(kind):
    # The review of 182f7c9 (gpt-5.6-sol): with `docs/**` as the gate glob, a design change into
    # a feature branch lost its person.
    cfg = _steps_yml(kind).replace('"docs/designs/**"]', '"docs/**"]')
    s = feature_scn(paths=["docs/designs/team-mode.md"], checks=[("check", "success"), ("ai-review-m-one", "success"),
                                                                 ("ai-review-m-two", "success")])
    s.files = {(FEATURE, "factory.yml"): cfg}
    out, fake = run(kind, s, cfg)
    assert not merged(fake) and "needs a person's approval" in out["refused"][0], out


@pytest.mark.parametrize("bad, said", [("step_checks: [nope]", "names 'nope'"), ("step_checks: {a: 1}", "must be a list")])
def test_step_checks_must_name_checks(kind, bad, said):
    from fcore import ConfigError, parse_config
    text = factory_yml(kind).replace('branches: "feature/*"}', 'branches: "feature/*", ' + bad + '}')
    with pytest.raises(ConfigError, match=said):
        parse_config(text)


def test_a_run_a_later_run_of_the_same_check_replaced_does_not_block(kind):
    # #1: an edit of the title cancels the push's run of factory-tier; the later run is green.
    s = Scn(checks=[("check", "success"), ("lint", "cancelled"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success"), ("lint", "success")])
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_later_run_that_failed_still_blocks(kind):
    s = Scn(checks=[("check", "success"), ("lint", "success"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success"), ("lint", "failed")])
    out, fake = run(kind, s)
    assert not merged(fake) and "lint=failed" in out["refused"][0]


@pytest.mark.parametrize("later", ["skipped", "cancelled", "not-needed"])
def test_a_later_run_that_did_not_succeed_replaces_no_failure(kind, later):
    # The review of 512607c (gpt-5.6-sol, guard-removal): a skipped re-run masked a failure.
    s = Scn(checks=[("check", "success"), ("lint", "failed"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success"), ("lint", later)])
    out, fake = run(kind, s)
    assert not merged(fake) and "lint=failed" in out["refused"][0], out


def test_anchors_are_read_from_a_gitlab_log_with_timestamps():
    # This GitLab's runner writes `<time> 01O ` before every log line: the anchors line of an
    # infra failure was not found, so the #23 exception and the crew's release never applied.
    from fcore import last_anchors, skipped_for

    log = (f"2026-11-17T23:49:59.1Z 01O [FACTORY-ANCHORS] {HEAD} crash\n"
           f"2026-11-17T23:50:00.544473Z 01O [FACTORY-ANCHORS] {HEAD} infra\n"
           "2026-11-17T23:50:01.2Z 00O+ section_end\n")
    assert last_anchors(log, HEAD) == {"infra"}
    assert skipped_for(f"2026-11-17T23:50:00Z 01O [FACTORY-SKIPPED] {HEAD} out of scope\n", HEAD)
    # Text in the middle of a line still does not count.
    assert last_anchors(f"2026-11-17T23:50:00Z 01O said [FACTORY-ANCHORS] {HEAD} none\n", HEAD) is None


def test_one_infra_failure_in_a_timestamped_log_merges_when_the_other_review_passed():
    s = Scn(checks=BLOCKED)
    out_trace = (f"2026-01-02T00:00:00Z 01O [FACTORY-ANCHORS] {HEAD} none\n"
                 f"2026-01-02T00:00:01.5Z 01O [FACTORY-ANCHORS] {HEAD} infra\n").encode()
    forge, fake = build("gitlab", s)
    i = [c[0] for c in s.checks].index("ai-review-m-one")
    fake.routes[("GET", f"/projects/grp/app/jobs/{100 + i}/trace")] = out_trace
    out = merger.merge_pass(forge)
    assert merged(fake), out


GOAL_NOTE = "Merger: advisory, this does not block. The description has no `**Goal:**` line"


@pytest.mark.parametrize("body", ["Repro ...\n\nFixes #1\n",
                                  "**Goal:** <one sentence: what this achieves for a user>\n\nFixes #1\n"])
def test_a_crew_mr_without_a_goal_gets_one_advisory_that_names_the_template(kind, body):
    """#225: the template's own placeholder is no goal either. The note never blocks the merge."""
    out, fake = run(kind, Scn(body=body))
    notes = [c for c in comments_posted(fake) if c.startswith(GOAL_NOTE)]
    template = ".gitlab/merge_request_templates/Default.md" if kind == "gitlab" else ".github/pull_request_template.md"
    assert len(notes) == 1 and f"`{template}`" in notes[0] and "<!-- factory-merger goal -->" in notes[0]
    assert merged(fake) and not out["refused"]


def test_the_goal_advisory_is_posted_once_per_merge_request(kind):
    said = ("merger-bot", f"{GOAL_NOTE}: ...\n\n<!-- factory-merger goal -->")
    out, fake = run(kind, Scn(body="Fixes #1\n", head=OTHER, comments=[said],
                              checks=[("check", "pending"), ("ai-review-m-one", "success"),
                                      ("ai-review-m-two", "success")]))
    assert not [c for c in comments_posted(fake) if c.startswith(GOAL_NOTE)]


@pytest.mark.parametrize("s", [Scn(body="Fixes #1\n", author="alice"), Scn(body="Fixes #1\n", draft=True)],
                         ids=["a person's", "a draft"])
def test_no_goal_advisory_on_a_persons_mr_or_a_draft(kind, s):
    out, fake = run(kind, s)
    assert not [c for c in comments_posted(fake) if c.startswith(GOAL_NOTE)]


# ---------------------------------------------------------------- #240: the merge-result run

MERGE_CHECKS = [("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")]
MOVED = "c" * 40   # the target's head after another merge request merged


def _merge_scn(status="success", **kw):
    return Scn(checks=MERGE_CHECKS + [("repo-wide-merge", status)], **kw)


def _retries(fake):
    return [c[1] for c in fake.writes("POST", "/retry")]


def test_a_merge_request_whose_target_did_not_move_merges_with_no_extra_run():
    out, fake = run("gitlab", _merge_scn(merge_base=MAIN))
    assert merged(fake) and not _retries(fake), out
    said = [b for b in comments_posted(fake) if "factory-merger merged -->" in b][0]
    assert f"repo-wide-merge passed on main at {MAIN[:8]}" in said


def test_a_target_that_moved_since_the_run_is_run_again_before_any_merge():
    out, fake = run("gitlab", _merge_scn(merge_base=MAIN, target_head=MOVED))
    assert not merged(fake) and _retries(fake) == ["/projects/grp/app/jobs/103/retry"], out
    note = [b for b in comments_posted(fake) if "re-running repo-wide-merge" in b]
    assert len(note) == 1 and f"main is at {MOVED[:8]}" in note[0] and not out["refused"]
    # The same head and reason are said once: the next tick retries without a second note.
    again = _merge_scn(merge_base=MAIN, target_head=MOVED, comments=[("merger-bot", note[0])])
    out, fake = run("gitlab", again)
    assert not merged(fake) and _retries(fake) and not [b for b in comments_posted(fake) if "re-running" in b]


def test_a_second_merge_request_that_fails_repo_wide_on_the_merge_result_is_not_merged():
    """The done-when of #240: two green merge requests; the first merged and moved main; the
    second's run on the merge result fails a repo_wide test, and the merger says which."""
    out, fake = run("gitlab", _merge_scn(
        "failed", merge_base=MOVED, target_head=MOVED,
        merge_failed=["tests/test_no_internal_refs.py::test_every_factory_path_hit_is_on_the_allowlist"]))
    assert not merged(fake) and not _retries(fake), out
    refusal = out["refused"][0]
    assert "repo-wide-merge=failed" in refusal and f"merged into main on main at {MOVED[:8]}" in refusal
    assert "tests/test_no_internal_refs.py::test_every_factory_path_hit_is_on_the_allowlist" in refusal


def test_the_two_trial_kit_merge_requests_of_2026_11_26_are_not_both_merged():
    """#495, a replay of !455 and !467: each green on its own base. !455 changed the trial's brief
    and merged; !467, cut before it, added tests that refuse the new brief. Its run on the merge
    result was on the old target, so it runs again on the new one, fails a repo_wide test of
    apps/issue-radar-ee/tests/install, and !467 is not merged; the refusal names the test."""
    out, fake = run("gitlab", _merge_scn(merge_base=MAIN))                      # !455
    assert merged(fake), out
    out, fake = run("gitlab", _merge_scn(merge_base=MAIN, target_head=MOVED))   # !467, as it was
    assert not merged(fake) and _retries(fake) == ["/projects/grp/app/jobs/103/retry"], out
    test = "apps/issue-radar-ee/tests/install/test_trial_tester_brief.py::test_every_command_of_the_browser_tool_runs_through_uv"
    out, fake = run("gitlab", _merge_scn("failed", merge_base=MOVED, target_head=MOVED, merge_failed=[test]))
    assert not merged(fake) and not _retries(fake), out
    assert "repo-wide-merge=failed" in out["refused"][0] and test in out["refused"][0]


def _three_in_line(monkeypatch, answers, pending=(), refused=()):
    """#720 part 1: three ready merge requests into main (!7, !8, !9), with check_mr's answer per
    number scripted and the repo-wide-merge run of the numbers in *pending* running."""
    from fcore import WAIT, Check, Remerge  # noqa: PLC0415
    forge, fake = build("gitlab", _merge_scn(merge_base=MAIN, target_head=MOVED))
    r_ = "/projects/grp/app/merge_requests"
    first = fake.routes[("GET", r_)][0]
    fake.routes[("GET", r_)] = [first] + [{**first, "iid": n, "id": 1000 + n} for n in (8, 9)]
    for (method, path), resp in list(fake.routes.items()):
        if path.startswith(f"{r_}/7"):
            for n in (8, 9):
                fake.routes[(method, path.replace(f"{r_}/7", f"{r_}/{n}", 1))] = (
                    {**resp, "iid": n} if path == f"{r_}/7" and isinstance(resp, dict) else resp)

    def check_mr(forge, mr, cfg, since=None):
        if answers[mr.number] == "wait":
            return WAIT, ""
        again = Remerge(f"main moved since repo-wide-merge ran: re-running it ({mr.number})")
        again.job = Check(name="repo-wide-merge", status="success", id=100 + mr.number)
        return again, ""
    for n in refused:   # the code host refuses this merge request's retry
        fake.routes[("POST", f"/projects/grp/app/jobs/{100 + n}/retry")] = (403, {"message": "403 Forbidden"})
    monkeypatch.setattr(merger, "check_mr", check_mr)
    real = forge.checks
    monkeypatch.setattr(forge, "checks", lambda mr: [Check(name="repo-wide-merge", status="pending", id=1)]
                        if mr.number in pending else real(mr))
    return merger.merge_pass(forge), fake


def test_720_only_the_next_merge_request_in_line_is_run_again(monkeypatch):
    """#720 part 1: three ready merge requests into one branch whose target moved. One tick
    re-runs the first only; while its run runs, the others still wait; after it merged, the next.
    So each merges with at most one re-run."""
    out, fake = _three_in_line(monkeypatch, {7: "remerge", 8: "remerge", 9: "remerge"})
    assert _retries(fake) == ["/projects/grp/app/jobs/107/retry"], out
    waits = [b for b in comments_posted(fake) if "waits for the run of !7" in b]
    assert len(waits) == 2, comments_posted(fake)
    # Next tick: !7's run is running (check_mr waits), and nothing else is re-run.
    out, fake = _three_in_line(monkeypatch, {7: "wait", 8: "remerge", 9: "remerge"}, pending={7})
    assert _retries(fake) == [], out
    # !7 waits for something else, with no run of its own running: !8 is next in line, !9 waits for it.
    out, fake = _three_in_line(monkeypatch, {7: "wait", 8: "remerge", 9: "remerge"})
    assert _retries(fake) == ["/projects/grp/app/jobs/108/retry"], out
    assert [b for b in comments_posted(fake) if "waits for the run of !8" in b]



def test_720_a_refused_retry_leaves_the_place_in_line_to_the_next(monkeypatch):
    """The Claude review of 5e65ba9a: the code host refuses !7's retry, so no run of it exists:
    !8 is re-run in the same pass, and !9 waits for !8's."""
    out, fake = _three_in_line(monkeypatch, {7: "remerge", 8: "remerge", 9: "remerge"}, refused={7})
    assert _retries(fake) == ["/projects/grp/app/jobs/107/retry", "/projects/grp/app/jobs/108/retry"], out
    assert not [b for b in comments_posted(fake) if "waits for the run of !7" in b]
    assert [b for b in comments_posted(fake) if "waits for the run of !8" in b]


def test_a_run_that_failed_on_an_older_target_is_run_again():
    out, fake = run("gitlab", _merge_scn("failed", merge_base=MAIN, target_head=MOVED, merge_failed=["tests/t.py::x"]))
    assert not merged(fake) and _retries(fake) == ["/projects/grp/app/jobs/103/retry"] and not out["refused"], out


# ---------------------------------------------------------------- #505: the comment job after a retried review

def _shown(*order):
    return Scn(checks=[("check", "success")] + list(order))


def test_a_review_retried_after_its_comment_job_runs_that_comment_job_again():
    """!518: the review failed, its comment job ran, a person retried the review and it passed;
    GitLab left the finished comment job as it was. The merger runs it once more."""
    out, fake = run("gitlab", _shown(("ai-review-m-one", "failed"), ("review-comment-m-one", "success"),
                                     ("ai-review-m-one", "success"), ("ai-review-m-two", "success"),
                                     ("review-comment-m-two", "success")))
    assert _retries(fake) == ["/projects/grp/app/jobs/102/retry"], out
    assert out["rerun"] == [f"!7@{HEAD[:8]}: review-comment-m-one"]


def test_a_comment_job_that_ran_after_the_review_or_runs_now_is_left_alone():
    out, fake = run("gitlab", _shown(("ai-review-m-one", "success"), ("review-comment-m-one", "success"),
                                     ("ai-review-m-two", "failed"), ("review-comment-m-two", "failed")))
    assert not _retries(fake) and not out["rerun"], out
    out, fake = run("gitlab", _shown(("ai-review-m-one", "failed"), ("review-comment-m-one", "success"),
                                     ("ai-review-m-one", "pending")))
    assert not _retries(fake), out


def test_a_refused_comment_job_retry_records_nothing_and_still_merges():
    forge, fake = build("gitlab", _shown(("ai-review-m-one", "failed"), ("review-comment-m-one", "success"),
                                         ("ai-review-m-one", "success"), ("ai-review-m-two", "success"),
                                         ("review-comment-m-two", "success")))
    fake.routes[("POST", "/projects/grp/app/jobs/102/retry")] = (403, {"message": "403 Forbidden"})
    out = merger.merge_pass(forge)
    assert _retries(fake) == ["/projects/grp/app/jobs/102/retry"] and not out["rerun"], out
    assert merged(fake) and not out["errors"] and not out["refused"], out


RETRIED = (("ai-review-m-one", "failed"), ("review-comment-m-one", "success"), ("ai-review-m-one", "success"),
           ("ai-review-m-two", "success"), ("review-comment-m-two", "success"))


def test_gitlabs_own_retry_of_a_review_is_shown_already_and_a_later_retry_is_not():
    # GitLab's `retry:` of an infra failure makes a review job with a higher id, and the comment
    # job created with the pipeline waits for it: it finished after it and shows it.
    auto = {1: "2026-01-02T10:01:00Z", 2: "2026-01-02T10:06:00Z", 3: "2026-01-02T10:05:00Z",
            4: "2026-01-02T10:04:00Z", 5: "2026-01-02T10:07:00Z"}
    out, fake = run("gitlab", Scn(checks=[("check", "success"), *RETRIED], finished=auto))
    assert not _retries(fake) and not out["rerun"], out
    # A person's retry after the comment job ran: the review finished after it.
    late = {**auto, 2: "2026-01-02T10:02:00Z", 3: "2026-01-02T10:30:00Z"}
    out, fake = run("gitlab", Scn(checks=[("check", "success"), *RETRIED], finished=late))
    assert _retries(fake) == ["/projects/grp/app/jobs/102/retry"], out


def _gh_reruns(fake):
    return [c[1] for c in fake.calls if c[0] == "POST" and c[1].endswith("/rerun")]


def test_github_a_review_retried_after_its_comment_job_runs_that_comment_job_again():
    """The done-when of #544, with a fake GitHub: the review finished after its comment job, so the
    merger re-runs the comment job; a second pass, the comment job's new run finished after the
    review, re-runs nothing."""
    late = {1: "2026-01-02T10:01:00Z", 2: "2026-01-02T10:02:00Z", 3: "2026-01-02T10:30:00Z",
            4: "2026-01-02T10:04:00Z", 5: "2026-01-02T10:05:00Z"}
    out, fake = run("github", Scn(checks=[("check", "success"), *RETRIED], finished=late))
    assert _gh_reruns(fake) == ["/repos/grp/app/actions/jobs/102/rerun"], out
    assert out["rerun"] == [f"#7@{HEAD[:8]}: review-comment-m-one"]
    again = [("check", "success"), *RETRIED, ("review-comment-m-one", "success")]
    out, fake = run("github", Scn(checks=again, finished={**late, 6: "2026-01-02T10:31:00Z"}))
    assert not _gh_reruns(fake) and not out["rerun"], out
    out, fake = run("github", Scn(checks=[("check", "success"), *RETRIED[:-1], ("review-comment-m-two", "success"),
                                          ("review-comment-m-one", "pending")], finished=late))
    assert not _gh_reruns(fake), out


def test_github_rerun_of_a_review_with_its_comment_job_is_shown_already():
    # A job re-run on GitHub re-runs the jobs that need it: the comment job's new run, a higher
    # id, finished after the review and shows it.
    done = {1: "2026-01-02T10:01:00Z", 2: "2026-01-02T10:02:00Z", 3: "2026-01-02T10:30:00Z",
            4: "2026-01-02T10:04:00Z", 5: "2026-01-02T10:05:00Z", 6: "2026-01-02T10:31:00Z"}
    out, fake = run("github", Scn(checks=[("check", "success"), *RETRIED, ("review-comment-m-one", "success")],
                                  finished=done))
    assert not _gh_reruns(fake) and not out["rerun"], out


def test_github_the_comment_job_run_again_is_the_pull_request_target_runs():
    """#712 (review of 4735a25c): with comment jobs in both runs of the head, the one the merger
    re-runs is the `pull_request_target` run's. The `pull_request` run's later one is no comment
    job: it would hide that the review ran after the comment."""
    wf = ".github/workflows/factory.yml"   # the harness puts comment jobs in ci.yml otherwise
    checks = [("check", "success"), *[(n, st, wf, "", T) for n, st in RETRIED],
              ("review-comment-m-one", "success", wf)]
    done = {1: "2026-01-02T10:01:00Z", 2: "2026-01-02T10:02:00Z", 3: "2026-01-02T10:30:00Z",
            4: "2026-01-02T10:04:00Z", 5: "2026-01-02T10:05:00Z", 6: "2026-01-02T10:31:00Z"}
    out, fake = run("github", Scn(checks=checks, finished=done))
    assert _gh_reruns(fake) == ["/repos/grp/app/actions/jobs/102/rerun"], out


def test_a_marker_printed_by_the_tests_does_not_count():
    """Review of !289: the job prints its line before the merge request's code runs; a later
    line, which the tests themselves could print, never stands for the target it merged."""
    from fcore import merge_base_for  # noqa: PLC0415
    log = (f"2026-01-02T00:00:00Z 01O [FACTORY-MERGE-BASE] {HEAD} {MAIN}\n"
           f"2026-01-02T00:00:01Z 01O [FACTORY-MERGE-BASE] {HEAD} {MOVED}\n")
    assert merge_base_for(log, HEAD) == MAIN
    forge, fake = build("gitlab", _merge_scn(merge_base=MAIN, target_head=MOVED))
    fake.routes[("GET", "/projects/grp/app/jobs/103/trace")] = log.encode()
    out = merger.merge_pass(forge)
    assert not merged(fake) and _retries(fake), out


def test_a_run_with_no_recorded_target_is_run_again():
    out, fake = run("gitlab", _merge_scn(merge_base=None))
    assert not merged(fake) and _retries(fake), out


def test_a_retry_the_forge_refuses_never_merges():
    forge, fake = build("gitlab", _merge_scn(merge_base=MAIN, target_head=MOVED))
    fake.routes[("POST", "/projects/grp/app/jobs/103/retry")] = (403, {"message": "403 Forbidden"})
    out = merger.merge_pass(forge)
    assert not merged(fake), out
    assert "could not re-run repo-wide-merge" in out["refused"][0]


@pytest.mark.parametrize("answer", [{"name": "main"}, (500, {"message": "500 Internal Server Error"})])
def test_a_target_head_that_cannot_be_read_neither_merges_nor_retries(answer):
    """Review of !289: a branch answer with no commit, or an error, fails closed."""
    forge, fake = build("gitlab", _merge_scn(merge_base=MAIN))
    fake.routes[("GET", "/projects/grp/app/repository/branches/main")] = answer
    out = merger.merge_pass(forge)
    assert not merged(fake) and not _retries(fake), out
    assert "could not read" in out["refused"][0] and "asking again later" in out["refused"][0]


def test_a_second_merge_in_one_tick_sees_the_target_the_first_one_moved():
    """Review of !289: the merger merges one merge request after the other and reads the
    target's head again for each, so the second never merges on the head the first replaced."""
    forge, fake = build("gitlab", _merge_scn(merge_base=MAIN))
    heads = iter([MAIN, MOVED])
    fake.routes[("GET", "/projects/grp/app/repository/branches/main")] = lambda _d: {"name": "main", "commit": {"id": next(heads)}}
    from fcore import Remerge, check_mr, parse_config  # noqa: PLC0415
    mr = forge.get_mr(7)
    cfg = parse_config(forge.read_file("factory.yml", "main"))
    first, _ = check_mr(forge, mr, cfg)
    second, _ = check_mr(forge, mr, cfg)
    assert first is None and isinstance(second, Remerge)


def test_a_pipeline_without_the_job_merges_as_before_and_says_so():
    out, fake = run("gitlab", Scn(checks=MERGE_CHECKS))
    assert merged(fake), out
    said = [b for b in comments_posted(fake) if "factory-merger merged -->" in b][0]
    assert "no repo-wide-merge job in this pipeline: merged without the merge-result run" in said


def _reruns(fake):
    return [c[1] for c in fake.writes("POST", "/rerun")]


def test_github_merges_when_the_run_merged_into_the_current_base():
    """#542: on GitHub too, the newest repo-wide-merge run of the factory's workflow must have
    merged into the base's current head; it did, so the pull request merges with no extra run."""
    out, fake = run("github", _merge_scn(merge_base=MAIN))
    assert merged(fake) and not _reruns(fake), out
    said = [b for b in comments_posted(fake) if "factory-merger merged -->" in b][0]
    assert f"repo-wide-merge passed on main at {MAIN[:8]}" in said


def test_github_a_base_that_moved_since_the_run_is_run_again_before_any_merge():
    """The done-when of #542: a green pull request whose base moved is not merged; the merger
    re-runs the one job (its check run's id is the job's) and says so once."""
    out, fake = run("github", _merge_scn(merge_base=MAIN, target_head=MOVED))
    assert not merged(fake) and _reruns(fake) == ["/repos/grp/app/actions/jobs/103/rerun"], out
    note = [b for b in comments_posted(fake) if "re-running repo-wide-merge" in b]
    assert len(note) == 1 and f"main is at {MOVED[:8]}" in note[0] and not out["refused"]
    again = _merge_scn(merge_base=MAIN, target_head=MOVED, comments=[("merger-bot", note[0])])
    out, fake = run("github", again)
    assert not merged(fake) and _reruns(fake) and not [b for b in comments_posted(fake) if "re-running" in b]


def test_github_a_failed_run_on_the_current_base_names_its_tests_and_does_not_merge():
    """The done-when of #542: the re-run failed on the current base; the pull request stays open
    and the refusal names the failed tests, as on GitLab."""
    test = "tests/test_no_internal_refs.py::test_every_factory_path_hit_is_on_the_allowlist"
    out, fake = run("github", _merge_scn("failed", merge_base=MOVED, target_head=MOVED, merge_failed=[test]))
    assert not merged(fake) and not _reruns(fake), out
    refusal = out["refused"][0]
    assert "repo-wide-merge=failed" in refusal and f"merged into main on main at {MOVED[:8]}" in refusal
    assert test in refusal


def test_github_a_run_that_failed_on_an_older_base_is_run_again():
    out, fake = run("github", _merge_scn("failed", merge_base=MAIN, target_head=MOVED, merge_failed=["tests/t.py::x"]))
    assert not merged(fake) and _reruns(fake) == ["/repos/grp/app/actions/jobs/103/rerun"] and not out["refused"], out


def test_github_a_notice_the_tests_wrote_later_does_not_count():
    """The job writes its notice before the tests, which run with workflow commands stopped; a
    second notice never stands for the base it merged."""
    forge, fake = build("github", _merge_scn(merge_base=MAIN, target_head=MOVED))
    fake.routes[("GET", "/repos/grp/app/check-runs/103/annotations")] = [
        {"title": "factory-merge-base", "message": f"{HEAD} {MAIN}"},
        {"title": "factory-merge-base", "message": f"{HEAD} {MOVED}"}]
    out = merger.merge_pass(forge)
    assert not merged(fake) and _reruns(fake), out


def test_github_a_rerun_the_forge_refuses_never_merges():
    forge, fake = build("github", _merge_scn(merge_base=MAIN, target_head=MOVED))
    fake.routes[("POST", "/repos/grp/app/actions/jobs/103/rerun")] = (403, {"message": "Resource not accessible by integration"})
    out = merger.merge_pass(forge)
    assert not merged(fake), out
    assert "could not re-run repo-wide-merge" in out["refused"][0]


@pytest.mark.parametrize("where", ["none", "ci", "status"])
def test_github_without_the_factorys_job_merges_as_before_and_says_so(where):
    """No repo-wide-merge job in the factory's workflow: merged as before, and the note says so. A
    check of that name from another workflow or a commit status is not the factory's job: it has
    no notice to read and nothing the merger could re-run."""
    checks = list(MERGE_CHECKS) + ({"ci": [("repo-wide-merge", "success", GH_CI)]}.get(where, []))
    forge, fake = build("github", Scn(checks=checks, target_head=MOVED))
    if where == "status":
        fake.routes[("GET", f"/repos/grp/app/commits/{HEAD}/status")] = {
            "state": "success", "statuses": [{"id": 5, "context": "repo-wide-merge", "state": "success"}]}
    out = merger.merge_pass(forge)
    assert merged(fake) and not _reruns(fake), out
    said = [b for b in comments_posted(fake) if "factory-merger merged -->" in b][0]
    assert "no repo-wide-merge job in this pipeline: merged without the merge-result run" in said


# ---------------------------------------------------------------- the route lock (#440)

def locked(label, n=1, tier="tier::1", others=None):
    issues = {n: {"events": [("2026-01-01", "add", tier, "alice")], "labels": [label], "open": True}}
    issues.update(others or {})
    return issues


@pytest.mark.parametrize("label,why", [("route: waiting", "step #1 waits by its route"),
                                       ("route: dropped", "step #1 was taken out of its route")])
def test_a_merge_request_that_closes_a_locked_step_is_not_merged(kind, label, why):
    out, fake = run(kind, Scn(issues=locked(label)))
    assert not merged(fake), out
    assert out["refused"] == [f"{'!' if kind == 'gitlab' else '#'}7: {why}"], out
    assert comments_posted(fake)[0].startswith(f"Merger: not merged at `{HEAD[:8]}`: {why}."), comments_posted(fake)


def test_a_locked_step_into_a_feature_branch_is_not_merged(kind):
    s = feature_scn(issues=locked("route: waiting", n=4, tier="tier::3"))
    s.files = {(FEATURE, "factory.yml"): factory_yml(kind)}
    out, fake = run(kind, s)
    assert not merged(fake), out
    assert "step #4 waits by its route" in out["refused"][0]
    assert not [c for c in fake.calls if c[0] in ("PUT", "PATCH") and c[1].endswith("/issues/4")]


def test_the_step_merges_on_the_first_run_after_the_lock_goes(kind):
    s = Scn(issues=locked("route: waiting"))
    out, fake = run(kind, s)
    assert not merged(fake), out
    s.comments = [("merger-bot", comments_posted(fake)[0])]
    s.issues[1]["labels"] = []
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_locked_and_an_unlocked_step_is_not_merged(kind):
    free = {1: {"events": [("2026-01-01", "add", "tier::1", "alice")], "open": True}}
    out, fake = run(kind, Scn(body="Fixes #1, #2\n", issues=locked("route: waiting", n=2, others=free)))
    assert not merged(fake), out
    assert "step #2 waits by its route" in out["refused"][0]


def test_a_closed_issue_with_a_lock_label_holds_nothing(kind):
    issues = locked("route: waiting")
    issues[1]["open"] = False
    out, fake = run(kind, Scn(issues=issues))
    assert "route" not in " ".join(out["refused"]) and "T3: closes no open issue" in out["refused"][0], out


def test_a_merge_request_that_closes_no_issue_is_not_held_by_a_route(kind):
    out, fake = run(kind, Scn(body="no fixes line", issues={}))
    assert not merged(fake)
    assert "T3: closes no open issue" in out["refused"][0] and "route" not in out["refused"][0]


def test_the_route_lock_is_said_once_per_head(kind):
    s = Scn(issues=locked("route: waiting"))
    out, fake = run(kind, s)
    first = comments_posted(fake)
    assert len(first) == 1 and "<!-- factory-merger sha=" in first[0]
    s.comments = [("merger-bot", first[0])]
    out, fake = run(kind, s)
    assert not merged(fake) and not comments_posted(fake) and not out["refused"]


def test_the_merger_file_says_it_knows_the_route_lock():
    """Issue Radar looks for this exact line before it accepts a route (#345)."""
    import os
    from harness import ROOT
    text = open(os.path.join(ROOT, "merger", "factory-merger.py"), encoding="utf-8").read()
    assert text.splitlines().count("KNOWS_ROUTE_LOCK = 2") == 1  # #482: the route: label names


# #612: the second review model (m-two) runs after the first (m-one) and runs no model on a head the
# first blocked: its log says `[FACTORY-WAITED] <head> ai-review-m-one` and it ends with 3.
WAITED = [("check", "success"), ("ai-review-m-one", "failed"), ("ai-review-m-two", "waited")]


def test_a_second_review_that_waited_reads_as_blocked_by_the_first(kind):
    s = Scn(checks=WAITED, waited={"ai-review-m-two": "ai-review-m-one"})
    out, fake = run(kind, s)
    assert not merged(fake) and not retries(fake), out
    (why,) = out["refused"]
    assert "check not green: ai-review-m-one=failed" in why
    assert "ai-review-m-two=" not in why and "did not run" not in why
    assert "ai-review-m-two waited for ai-review-m-one" in why


def test_an_override_of_the_first_review_retries_the_second_once_and_does_not_merge(kind):
    s = Scn(checks=WAITED, waited={"ai-review-m-two": "ai-review-m-one"},
            comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    out, fake = run(kind, s)
    assert not merged(fake), out
    assert retries(fake) == (["/projects/grp/app/jobs/102/retry"] if kind == "gitlab"
                             else ["/repos/grp/app/actions/jobs/102/rerun"]), fake.calls


def test_a_second_review_that_waited_again_after_its_retry_is_not_retried_again():
    # GitLab keeps the first attempt (`gitlab_retries`): both attempts waited.
    checks = [("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "waited"),
              ("ai-review-m-two", "waited")]
    s = Scn(checks=checks, waited={"ai-review-m-two": "ai-review-m-one"}, gitlab_retries=True)
    out, fake = run("gitlab", s)
    assert not merged(fake) and not retries(fake), out
    assert "ai-review-m-two=waited for ai-review-m-one again after its retry" in out["refused"][0]


def test_a_merged_head_has_both_verdicts(kind):
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_waited_line_in_a_review_that_ran_a_model_never_counts(kind):
    """Review of cd75f489: the model's transcript goes into the job's log, and the merge request's
    content can make it print a waited line. A job that ran a model prints an anchors line after
    it, so a waited line beside one is ignored: the block stands and nothing is retried."""
    s = Scn(checks=[("check", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "failed")],
            waited={"ai-review-m-two": "ai-review-m-one"}, anchors={"ai-review-m-two": "correctness"})
    out, fake = run(kind, s)
    assert not merged(fake) and not retries(fake), out
    assert "ai-review-m-two=failed" in out["refused"][0] and "waited" not in out["refused"][0]


def test_a_second_review_that_waited_for_a_first_one_with_no_verdict_is_refused(kind):
    """Review of e64773f6: the first review was skipped or cancelled (a job it needs failed), and
    the second one waited for it. The head is refused, and nothing is retried."""
    checks = [("check", "success"), ("ai-review-m-one", "skipped"), ("ai-review-m-two", "waited")]
    s = Scn(checks=checks, waited={"ai-review-m-two": "ai-review-m-one"})
    out, fake = run(kind, s)
    assert not merged(fake) and not retries(fake), out
    assert "ai-review-m-two=waited for ai-review-m-one, which gave no verdict on this head" in out["refused"][0]


# #614: the first review model reached the round cap on this head: its log says
# `[FACTORY-CAPPED] <head> <rounds>`, it ran no model and failed; the second one waited for it.
CAPPED = [("check", "success"), ("ai-review-m-one", "failed"), ("ai-review-m-two", "waited")]


def test_614_a_capped_review_is_refused_and_no_override_releases_it(kind):
    s = Scn(checks=CAPPED, capped={"ai-review-m-one": 3}, waited={"ai-review-m-two": "ai-review-m-one"})
    out, fake = run(kind, s)
    assert not merged(fake) and not retries(fake), out
    assert "ai-review-m-one=round cap reached: a person arms one more round with `/factory review`" in out["refused"][0]
    assert "gave no verdict" not in out["refused"][0] and "ai-review-m-two=" not in out["refused"][0]
    # The crew's false-positive override releases nothing: the head was never reviewed.
    s.comments = [("crew", f"/factory override ai-review {HEAD} false-positive: {WHY}", LATER)]
    out, fake = run(kind, s)
    assert not merged(fake) and not retries(fake) and "round cap reached" in out["refused"][0], out


def test_614_a_persons_arming_comment_retries_the_capped_review_and_does_not_merge(kind):
    for body in ("/factory review", f"/factory override ai-review {HEAD} false-positive: {WHY}"):
        s = Scn(checks=CAPPED, capped={"ai-review-m-one": 3}, waited={"ai-review-m-two": "ai-review-m-one"},
                comments=[("alice", body, LATER)])
        out, fake = run(kind, s)
        # The merger waits for the retry: no refusal (review of c53de747).
        assert not merged(fake) and not out["refused"], out
        assert retries(fake) == (["/projects/grp/app/jobs/101/retry"] if kind == "gitlab"
                                 else ["/repos/grp/app/actions/jobs/101/rerun"]), (body, fake.calls)
    # Before the capped run started, or by someone outside `humans`: it arms nothing.
    for c in (("alice", "/factory review", "2026-01-01T00:00:00Z"), ("mallory", "/factory review", LATER)):
        s = Scn(checks=CAPPED, capped={"ai-review-m-one": 3}, waited={"ai-review-m-two": "ai-review-m-one"},
                comments=[c])
        out, fake = run(kind, s)
        assert not merged(fake) and not retries(fake), (c, out)


def test_614_a_capped_line_beside_an_anchors_line_never_counts():
    from fcore import capped_for

    head = "a" * 40
    assert capped_for(f"[FACTORY-CAPPED] {head} 3\n", head)
    assert not capped_for(f"[FACTORY-ANCHORS] {head} crash\n[FACTORY-CAPPED] {head} 3\n", head)
    assert not capped_for(f"[FACTORY-CAPPED] {'b' * 40} 3\n", head)


def test_614_max_blocked_rounds_is_a_whole_number_with_a_default_of_3():
    from fcore import ConfigError, parse_config
    from harness import factory_yml

    base = factory_yml("gitlab")
    assert parse_config(base).max_blocked_rounds == 3
    assert parse_config(base.replace("models: [m-one, m-two]}", "models: [m-one, m-two], max_blocked_rounds: 0}", 1)).max_blocked_rounds == 0
    for bad in ("-1", "two", "true"):
        with pytest.raises(ConfigError):
            parse_config(base.replace("models: [m-one, m-two]}", f"models: [m-one, m-two], max_blocked_rounds: {bad}}}", 1))


# ---- #641: four hardenings of the merger -------------------------------------------------------


def _edited(fake, kind, s):
    """The comment route of *s* with each comment edited a minute after it was posted."""
    key = next(k for k in fake.routes if k[0] == "GET" and (k[1].endswith(f"/merge_requests/{s.number}/notes")
                                                          or k[1].endswith(f"/issues/{s.number}/comments")))
    for c in fake.routes[key]:
        if not c.get("system"):
            c["updated_at"] = "2026-01-02T00:01:00Z"


def test_641_an_edited_override_does_not_count(kind):
    """T-048: an account that can write to the repository can edit a person's comment, and the
    author shown stays the person. An edited comment's `/factory` lines do not count."""
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    forge, fake = build(kind, s)
    assert merger.merge_pass(forge)["merged"]           # posted once, never edited: it counts
    forge, fake = build(kind, s)
    _edited(fake, kind, s)
    out = merger.merge_pass(forge)
    assert not merged(fake), out
    mr = forge.get_mr(s.number)
    assert forge.comments(mr) == []   # #650: the whole comment is out, not only its command


def test_650_an_edited_comment_is_not_read_at_all():
    """#650: one rule for every comment: an edited one gives neither a command nor other text."""
    from fcore import unedited
    body = "Thanks.\n/factory override ai-review " + HEAD + " false-positive: x\n  /factory review\nDecision: B\n"
    assert unedited("alice", body, "t1", False).body == body
    assert unedited("alice", body, "t1", True) is None


def test_641_on_gitlab_only_an_edit_by_someone_else_takes_a_notes_commands():
    """Review of !680: GitLab moves a note's `updated_at` for a reaction or thread activity too, so
    the editor comes from GraphQL's `lastEditedBy`: a reaction (no editor) or the author's own
    edit keeps the command; an edit by another account takes it."""
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    for editor, counts in ((None, True), ("alice", True), ("crew", False)):
        forge, fake = build("gitlab", s)
        notes = fake.routes[("GET", f"/projects/grp/app/merge_requests/{s.number}/notes")]
        for i, n in enumerate(notes):
            n["id"], n["updated_at"] = 500 + i, "2026-01-02T00:05:00Z"   # moved by a reaction, or an edit
        fake.routes[("POST", "/gitlab/api/graphql")] = {"data": {"project": {"mergeRequest": {"notes": {
            "nodes": [{"id": "gid://gitlab/Note/500", "lastEditedBy": {"username": editor} if editor else None}],
            "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}
        out = merger.merge_pass(forge)
        assert bool(out["merged"]) is counts, (editor, out)


def test_641_with_no_crew_list_no_author_outside_humans_releases_a_block(kind):
    """T-010: with `crew` unset, nobody speaks as the crew; only `humans` override."""
    cfg = factory_yml(kind).replace("crew: [crew, crew-bot]\n", "")
    assert "crew: [" not in cfg
    s = Scn(checks=BLOCKED, comments=[(crew(kind), f"/factory override ai-review {HEAD} false-positive: {WHY}")],
            anchors={"ai-review-m-one": "broken-contract"})
    out, fake = run(kind, s, cfg)
    assert not merged(fake), out
    assert "ai-review-m-one=failed" in out["refused"][0]


def test_641_gate_paths_that_leave_out_the_ci_files_make_every_merge_request_wait(kind):
    """T-008: a gate_paths that does not cover the code host's CI files lets a change to them merge
    with no person; until factory.yml gates them, every merge request into the default branch
    needs a person's approval."""
    cfg = factory_yml(kind).replace(', .gitlab-ci.yml, ".github/workflows/**"]', "]")
    assert ".github/workflows/**" not in cfg
    out, fake = run(kind, Scn(), cfg)
    assert not merged(fake)
    ci = ".gitlab-ci.yml" if kind == "gitlab" else ".github/workflows/factory.yml"
    assert f"gate_paths does not cover {ci}" in " ".join(out["held"] + out["refused"]), out
    out, fake = run(kind, Scn(approvers=[("alice", None)]), cfg)
    assert merged(fake), out


def test_641_on_gitlab_the_local_includes_of_the_ci_file_must_be_gated():
    cfg = factory_yml("gitlab")
    s = Scn()
    s.files = {("main", ".gitlab-ci.yml"): "include:\n  - local: .kcfactory/ci.gitlab.yml\n  - local: 'ci/more.yml'\n",
               ("main", ".kcfactory/ci.gitlab.yml"): "a: {script: [x]}\n", ("main", "ci/more.yml"): "b: {script: [x]}\n"}
    out, fake = run("gitlab", s, cfg.replace('"docs/designs/**",', '"docs/designs/**", ".kcfactory/**",'))
    assert not merged(fake)
    text = " ".join(out["held"] + out["refused"])
    assert "gate_paths does not cover ci/more.yml" in text and ".kcfactory/ci.gitlab.yml" not in text, out


def test_641_a_path_with_a_control_character_needs_a_person_and_is_shown_escaped(kind):
    """T-056: `**` matches a name with a line break, and such a path makes a person look; posted
    text shows it escaped."""
    from fcore import match_any, shown
    assert match_any("factory/a\nb.py", ["factory/**"]) and match_any("x/a\nb", ["**"])
    assert shown("a\nb\tc") == "a\\x0ab\\x09c"
    out, fake = run(kind, Scn(paths=["app/x\nnew line.py"]))
    assert not merged(fake)
    text = " ".join(out["held"] + out["refused"])
    assert "app/x\\x0anew line.py" in text and "\n" not in text.split("app/x")[1].split(".py")[0], out


def test_641_github_needs_both_workflow_suffixes_gated():
    """Review of !680: a workflow may end in .yml or .yaml; gating only one leaves the other."""
    cfg = factory_yml("github").replace('".github/workflows/**"', '".github/workflows/*.yml"')
    out, fake = run("github", Scn(), cfg)
    assert not merged(fake)
    assert "gate_paths does not cover .github/workflows/other.yaml" in " ".join(out["held"] + out["refused"]), out


def test_641_gitlab_follows_every_include_form_from_file_to_file():
    """Review of !680: the shorthand path, `include: <path>` and an include inside an included
    file are CI files too; a file of the graph that cannot be read makes a person look."""
    from fcore import ci_files_ungated, parse_config

    class Files:
        kind = "gitlab"

        def __init__(self, files, broken=()):
            self.files, self.broken = files, broken

        def read_file(self, path, ref):
            if path in self.broken:
                raise OSError("timed out")
            return self.files.get(path)

    cfg = parse_config(factory_yml("gitlab"))
    files = {".gitlab-ci.yml": "include:\n  - '/ci/top.yml'\n  - local: ci/second.yml\n",
             "ci/top.yml": "include: ci/nested/deep.yml\njob: {script: [x]}\n",
             "ci/nested/deep.yml": "include: [ci/last.yml]\n", "ci/second.yml": "", "ci/last.yml": "c: {script: [x]}\n"}
    assert ci_files_ungated(Files(files), cfg) == ["ci/top.yml", "ci/second.yml", "ci/nested/deep.yml", "ci/last.yml"]
    cfg.gate_paths.append("ci/**")
    assert ci_files_ungated(Files(files), cfg) == []
    assert ci_files_ungated(Files(files, broken={"ci/top.yml"}), cfg) == ["ci/top.yml (it could not be read)"]


def test_641_gitlab_include_rules_are_no_ci_files():
    """Review of !680 round 3: a path under an include's `rules: exists:` is an operand of the rule,
    not a CI file, in a list item, a bare list or a mapping include."""
    from fcore import local_includes

    item = "include:\n  - local: ci/a.yml\n    rules:\n      - exists:\n          - Dockerfile\n  - ci/b.yml\n"
    flush = "include:\n- local: ci/a.yml\n  rules:\n  - exists:\n    - Dockerfile\n- {local: ci/c.yml}\n"
    mapping = "include:\n  local: ci/m.yml\n  rules:\n    - exists:\n      - Dockerfile\n"
    assert local_includes(item) == ["ci/a.yml", "ci/b.yml"]
    assert local_includes(flush) == ["ci/a.yml", "ci/c.yml"]
    assert local_includes(mapping) == ["ci/m.yml"]


def test_641_a_feature_branch_step_is_not_held_by_ungated_ci_files(kind):
    """#96 stays: uncovered CI files hold a merge request into the default branch, not a step
    into a design's feature branch (it needs a person to reach the default branch anyway)."""
    cfg = factory_yml(kind).replace(', .gitlab-ci.yml, ".github/workflows/**"]', "]")
    s = feature_scn()
    s.files = {(FEATURE, "factory.yml"): cfg}
    out, fake = run(kind, s, cfg)
    assert merged(fake), out
    out, fake = run(kind, Scn(), cfg)
    assert not merged(fake), out


def test_641_gitlab_note_editors_are_read_page_by_page():
    """Review of !680: the edit by another account on the second page of notes takes the command."""
    s = Scn(checks=BLOCKED, comments=[("alice", f"/factory override ai-review {HEAD} false-positive: {WHY}")])
    forge, fake = build("gitlab", s)
    for n in fake.routes[("GET", f"/projects/grp/app/merge_requests/{s.number}/notes")]:
        n["id"], n["updated_at"] = 500, "2026-01-02T00:05:00Z"
    pages = {None: ([{"id": "gid://gitlab/Note/499", "lastEditedBy": None}], True, "p2"),
             "p2": ([{"id": "gid://gitlab/Note/500", "lastEditedBy": {"username": "crew"}}], False, None)}

    def answer(data):
        nodes, more, cursor = pages[data["variables"]["c"]]
        return {"data": {"project": {"mergeRequest": {"notes": {
            "nodes": nodes, "pageInfo": {"hasNextPage": more, "endCursor": cursor}}}}}}

    fake.routes[("POST", "/gitlab/api/graphql")] = answer
    out = merger.merge_pass(forge)
    assert not merged(fake), out


# ---- #650: edited issue comments, and the project's own CI file ---------------------------------

from fcore import Comment, parse_config  # noqa: E402


def _edit_issue_comments(fake, kind, n, editor="mallory"):
    """Every comment of issue *n* edited a minute after it was posted; on GitLab by *editor*."""
    path = f"/projects/grp/app/issues/{n}/notes" if kind == "gitlab" else f"/repos/grp/app/issues/{n}/comments"
    rows = fake.routes[("GET", path)]
    for i, c in enumerate(rows):
        c["id"], c["updated_at"] = 900 + i, "2026-01-02T00:01:00Z"
    if kind == "gitlab":
        fake.routes[("POST", "/gitlab/api/graphql")] = lambda data: {"data": {"project": {
            data["query"].split("(iid")[0].rsplit("{", 1)[-1].strip(): {"notes": {
                "nodes": [{"id": f"gid://gitlab/Note/{900 + i}", "lastEditedBy": {"username": editor}}
                          for i in range(len(rows))],
                "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}


def test_650_an_edited_issue_comment_is_not_read(kind):
    """#650: an issue comment edited by another account is out of `issue_comments`, as a merge
    request's is out of `comments`; on GitLab the author's own edit keeps it."""
    s = Scn(issues={4: {"open": True, "events": [], "comments": [("alice", "Decision: B")]}})
    forge, fake = build(kind, s)
    assert [c.body for c in forge.issue_comments(4)] == ["Decision: B"]
    _edit_issue_comments(fake, kind, 4)
    assert forge.issue_comments(4) == []
    if kind == "gitlab":
        _edit_issue_comments(fake, kind, 4, editor="alice")
        assert [c.body for c in forge.issue_comments(4)] == ["Decision: B"]


def test_650_the_merger_takes_no_edited_note_as_its_own():
    """#650: an edited `main-green` note of the merger does not make it skip reopening the red issue."""
    from merger import MARK, reopenable_red_issue

    class Red:
        def __init__(self, comments):
            self.comments = comments

        def last_closed_issue(self, label):
            return 20

        def issue_comments(self, n):
            return self.comments

    cfg = parse_config(factory_yml("gitlab"))
    green = Comment("merger-bot", f"fixed\n{MARK} main-green -->", "t1")
    assert reopenable_red_issue(Red([green]), cfg) is None
    s = Scn(issues={20: {"open": False, "events": [], "comments": [("merger-bot", green.body)]}})
    for kind in ("gitlab", "github"):
        forge, fake = build(kind, s)
        _edit_issue_comments(fake, kind, 20)
        assert reopenable_red_issue(Red(forge.issue_comments(20)), cfg) == 20, kind


class _CiFiles:
    kind = "gitlab"

    def __init__(self, files, path="", broken_path=False):
        self.files, self.path, self.broken_path = files, path, broken_path

    def ci_config_path(self):
        if self.broken_path:
            raise OSError("timed out")
        return self.path

    def read_file(self, path, ref):
        return self.files.get(path)


def test_650_gitlab_starts_from_the_projects_own_ci_file():
    from fcore import ci_files_ungated

    cfg = parse_config(factory_yml("gitlab"))   # gates .gitlab-ci.yml, not ci/main.yml
    files = {"ci/main.yml": "include: ci/part.yml\n", "ci/part.yml": "j: {script: [x]}\n"}
    assert ci_files_ungated(_CiFiles(files, "ci/main.yml"), cfg) == ["ci/main.yml", "ci/part.yml"]
    cfg.gate_paths.append("ci/**")
    assert ci_files_ungated(_CiFiles(files, "ci/main.yml"), cfg) == []
    assert ci_files_ungated(_CiFiles(files, "/ci/main.yml"), cfg) == []
    # Empty is GitLab's default file, which this project does not have: a person looks.
    assert ci_files_ungated(_CiFiles(files, ""), cfg) == [".gitlab-ci.yml (it is not on main)"]


@pytest.mark.parametrize("path", ["ci.yml@group/other", "ci.yml@group/other:main",
                                  "https://ci.example/ci.yml", "HTTP://ci.example/ci.yml"])
def test_650_a_ci_file_outside_the_repository_needs_a_person(path):
    from fcore import ci_files_ungated

    cfg = parse_config(factory_yml("gitlab").replace('"docs/designs/**",', '"docs/designs/**", "**",'))
    out = ci_files_ungated(_CiFiles({}, path), cfg)
    assert out == [f"{path} (the project's CI configuration is outside this repository)"]
    out = ci_files_ungated(_CiFiles({}, broken_path=True), cfg)
    assert out == ["the project's CI configuration path (it could not be read)"]


def test_650_the_merger_holds_a_project_whose_ci_file_is_not_gated_or_missing():
    cfg = factory_yml("gitlab")
    s = Scn()
    s.files = {("main", "ci/main.yml"): "j: {script: [x]}\n"}
    forge, fake = build("gitlab", s, cfg)
    fake.routes[("GET", "/projects/grp/app")]["ci_config_path"] = "ci/main.yml"
    out = merger.merge_pass(forge)
    assert not merged(fake)
    assert "gate_paths does not cover ci/main.yml" in " ".join(out["held"] + out["refused"]), out
    forge, fake = build("gitlab", s, cfg.replace('"docs/designs/**",', '"docs/designs/**", "ci/**",'))
    fake.routes[("GET", "/projects/grp/app")]["ci_config_path"] = "ci/main.yml"
    out = merger.merge_pass(forge)
    assert merged(fake), out
    forge, fake = build("gitlab", Scn(), cfg)
    fake.routes[("GET", "/projects/grp/app")]["ci_config_path"] = "ci/gone.yml"
    out = merger.merge_pass(forge)
    assert not merged(fake)
    assert "ci/gone.yml (it is not on main)" in " ".join(out["held"] + out["refused"]), out


# ---------------------------------------------------------------- #808: accepted guide-walk rows
WALK = "docs/runs/guide-walks/03-new-project.md"
_HEAD_ROWS = "| Step | Do | Saw | Time | Result |\n|---|---|---|---|---|\n| 1 | a | b | 1 min | reached |\n"
ACC = "| 4 | a | b | 1 min | **stumbled (accepted by the owner, 2026-12-13): page: 4, a word** |\n"


def test_a_new_accepted_walk_row_waits_for_a_person_and_names_it(kind):
    """#808: the guide check passes an accepted row and cannot tell who wrote it, so a merge
    request that adds one merges only with a person's approval at its head, even at T1."""
    s = Scn(paths=[WALK], files={("main", WALK): _HEAD_ROWS, (HEAD, WALK): _HEAD_ROWS + ACC})
    out, fake = run(kind, s)
    assert not merged(fake), out
    word = "merge request" if kind == "gitlab" else "pull request"
    assert out["refused"][0].endswith(f"adds or changes a guide-walk row accepted by the owner ({WALK} step 4): only "
                                 f"a person accepts a stumble, so a person approves the {word} at this head"), out
    s.approvers = [("alice", None)]
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_changed_accepted_walk_row_waits_for_a_person(kind):
    old = ACC.replace("a word", "an old word")
    s = Scn(paths=[WALK], files={("main", WALK): _HEAD_ROWS + old, (HEAD, WALK): _HEAD_ROWS + ACC})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "guide-walk row accepted by the owner" in out["refused"][0]


def test_an_approval_of_an_older_head_does_not_accept_the_row(kind):
    s = Scn(paths=[WALK], files={("main", WALK): _HEAD_ROWS, (HEAD, WALK): _HEAD_ROWS + ACC},
            approvers=[("alice", OTHER)])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "guide-walk row accepted by the owner" in out["refused"][0]


def test_accepted_rows_already_on_the_target_need_no_person(kind):
    """The merged reports keep their accepted rows: only rows the merge request adds count."""
    s = Scn(paths=[WALK], files={("main", WALK): _HEAD_ROWS + ACC, (HEAD, WALK): _HEAD_ROWS + ACC + "\nA note.\n"})
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_sync_into_a_feature_branch_brings_accepted_rows_from_default_with_no_person(kind):
    s = sync_scn(paths=[WALK])
    s.files = {("main", WALK): _HEAD_ROWS + ACC, (FEATURE, WALK): _HEAD_ROWS, (HEAD, WALK): _HEAD_ROWS + ACC}
    out, fake = run(kind, s)
    assert merged(fake), out


def test_a_step_into_a_feature_branch_that_adds_an_accepted_row_waits_for_a_person(kind):
    s = feature_scn(paths=[WALK])
    s.files = {(FEATURE, "factory.yml"): factory_yml(kind), ("main", WALK): _HEAD_ROWS,
               (FEATURE, WALK): _HEAD_ROWS, (HEAD, WALK): _HEAD_ROWS + ACC}
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "guide-walk row accepted by the owner" in out["refused"][0]


def test_an_unreadable_walk_report_is_asked_again_not_merged(kind):
    s = Scn(paths=[WALK], files={("main", WALK): RuntimeError("down"), (HEAD, WALK): _HEAD_ROWS + ACC})
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "could not read the guide-walk reports" in " ".join(out["held"] + out["refused"]), out


def test_a_walk_report_from_a_fork_counts_as_new():
    import fcore

    class NoRead:
        def read_file(self, path, ref):
            raise AssertionError("a fork's head is not read")

    mr = fcore.MR(1, "t", "b", "fork/x", "main", HEAD, same_repo=False)
    rows = fcore.new_accepted_rows(NoRead(), mr, [WALK, "app/x.py"], None)
    assert rows == [(WALK, "?", "a report from a fork, which the merger does not read")]


def test_the_merger_reads_the_accepted_form_the_guide_check_passes():
    import os
    import sys

    import fcore
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import guide_check
    assert fcore.WALK_ACCEPTED.pattern == guide_check.ACCEPTED.pattern
    assert fcore.WALK_REPORTS.rstrip("/") == os.path.relpath(guide_check.WALKS, guide_check.ROOT)


def test_github_reads_a_walk_report_over_1_mb_from_its_blob():
    """#808 review: over 1 MB GitHub's contents answer carries no content; a padded report must
    not read as empty, so the merger reads the blob, and fails when that is empty too."""
    import base64

    import forges
    forge, fake = build("github", Scn())
    big = {"type": "file", "encoding": "none", "content": "", "size": 2_000_000, "sha": "c" * 40}
    fake.routes[("GET", f"/repos/grp/app/contents/{WALK}")] = big
    text = _HEAD_ROWS + ACC
    fake.routes[("GET", f"/repos/grp/app/git/blobs/{'c' * 40}")] = {
        "content": base64.b64encode(text.encode()).decode(), "encoding": "base64"}
    assert forge.read_file(WALK, HEAD) == text
    fake.routes[("GET", f"/repos/grp/app/git/blobs/{'c' * 40}")] = {"content": "", "encoding": "base64"}
    with pytest.raises(forges.ForgeError):
        forge.read_file(WALK, HEAD)

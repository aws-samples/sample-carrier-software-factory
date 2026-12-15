"""scope.mode: own on both forges: the factory's own stream, and adopting a person's old merge request."""

from __future__ import annotations

import datetime

import pytest

from fcore import Comment, ConfigError, parse_config
from harness import HEAD, Scn, build, comments_posted, factory_yml, merged

import merger

FORGES = ["gitlab", "github"]
OWN = "scope: {mode: own, label: factory, adopt_wait_hours: 24, adopt_per_day: 2}\n"
NOW = datetime.datetime(2026, 1, 5, 12, 0, tzinfo=datetime.timezone.utc)
ADOPT = "Merger: ... <!-- factory-merger adopt -->"
REFRESH = "Merger: ... <!-- factory-merger adopt-refresh -->"


@pytest.fixture(params=FORGES)
def kind(request):
    return request.param


def run(kind, s, extra=OWN, now=NOW):
    forge, fake = build(kind, s, factory_yml(kind, extra))
    return merger.merge_pass(forge, now=now), fake


def labelled_issue(tier="tier::1"):
    return {1: {"events": [("2026-01-01", "add", tier, "crew"), ("2026-01-01", "add", "factory", "alice")],
                "open": True}}


def person_mr(**kw):
    """bob's old merge request, labelled `factory` by a person, closing an issue without the label."""
    base = dict(author="bob", labels=["factory"], source="bob/fix")
    base.update(kw)
    return Scn(**base)


# ---------------------------------------------------------------- config


def test_scope_defaults_to_full(kind):
    cfg = parse_config(factory_yml(kind))
    assert (cfg.scope_mode, cfg.scope_label, cfg.adopt_wait_hours, cfg.adopt_per_day) == ("full", "factory", 24, 5)


@pytest.mark.parametrize("bad, msg", [
    ("scope: [own]\n", "scope must be a mapping"),
    ("scope: {mode: mine}\n", "scope.mode"),
    ("scope: {mode: own, label: '  '}\n", "scope.label"),
    ("scope: {adopt_wait_hours: -1}\n", "adopt_wait_hours"),
    ("scope: {adopt_wait_hours: soon}\n", "adopt_wait_hours"),
    ("scope: {adopt_per_day: 1.5}\n", "adopt_per_day"),
    ("scope: {adopt_per_day: true}\n", "adopt_per_day"),
])
def test_scope_refusals(kind, bad, msg):
    with pytest.raises(ConfigError, match=msg):
        parse_config(factory_yml(kind, bad))


# ---------------------------------------------------------------- own stream


def test_out_of_scope_mr_is_ignored_silently(kind):
    # Green T1 from the crew, but neither it nor its issue carries the label.
    out, fake = run(kind, Scn(mergeable="behind"))
    assert not merged(fake) and not comments_posted(fake) and not fake.writes()
    assert not out["refused"] and not out["rebased"] and not out["errors"]
    assert merger.summary(out) == "merger: merged none"


DRAFT_NOTE = ("merger-bot", "Merger: not merged at `bbbbbbbb`: draft.\n\n"
              "<!-- factory-merger sha=" + "b" * 40 + " reason=draft -->", "2026-01-04T10:00:00Z")
# `Refs` closes nothing: GitHub reads the body, GitLab answers `closes_issues` empty.
REFS = "**Goal:** the change the test is about.\n\nRefs #1\n"


MERGER = OWN + "merger: [merger-bot]\n"


def test_mr_that_left_the_scope_after_a_merger_note_is_told_once_per_head(kind):
    # #336 (owner's ruling, way 1): `Fixes` changed to `Refs` after the merger wrote on it.
    s = Scn(body=REFS, issues=labelled_issue(), gitlab_closes=[], comments=[DRAFT_NOTE])
    out, fake = run(kind, s, extra=MERGER)
    assert not merged(fake) and not out["rebased"]
    posted = comments_posted(fake)
    assert len(posted) == 1, posted
    assert posted[0].startswith(f"Merger: not merged at `{HEAD[:8]}`: this merge request closes no issue "
                                "labelled `factory` and carries no `factory` label")
    assert "write `Fixes #<n>` in the description, or a person in `humans` adds the `factory` label" in posted[0]
    assert out["refused"] and "out of the factory's scope" in out["refused"][0]
    # The next tick sees its note and says nothing more at that head.
    s.comments = [DRAFT_NOTE, ("merger-bot", posted[0], "2026-01-05T11:00:00Z")]
    out, fake = run(kind, s, extra=MERGER)
    assert not comments_posted(fake) and not out["refused"] and not merged(fake)
    # A new head gets the note again.
    s.head = "c" * 40
    out, fake = run(kind, s, extra=MERGER)
    assert len(comments_posted(fake)) == 1


@pytest.mark.parametrize("comments,extra", [
    # Anyone who may comment can write the marker: only the merger's own account counts.
    ([("mallory", DRAFT_NOTE[1], "2026-01-04T10:00:00Z")], MERGER),
    # No `merger` account set: no note can prove an earlier pass.
    ([DRAFT_NOTE], OWN),
])
def test_left_scope_note_needs_a_note_by_the_merger_account(kind, comments, extra):
    out, fake = run(kind, Scn(body=REFS, issues=labelled_issue(), gitlab_closes=[], comments=comments),
                    extra=extra)
    assert not comments_posted(fake) and not out["refused"] and not merged(fake)


def test_adopted_mr_without_its_label_gets_no_left_scope_note(kind):
    # A person taking the label off an adopted merge request is how the adoption stops.
    s = person_mr(labels=[], comments=[("merger-bot", ADOPT, "2026-01-05T11:00:00Z")],
                  mr_events=[("2026-01-01", "add", "factory", "alice"), ("2026-01-06", "remove", "factory", "alice")])
    out, fake = run(kind, s, extra=MERGER)
    assert not comments_posted(fake) and not out["refused"] and not merged(fake)


def test_mr_never_in_scope_gets_no_note_with_refs(kind):
    out, fake = run(kind, Scn(body=REFS, issues=labelled_issue(), gitlab_closes=[],
                              comments=[("bob", "please look", "2026-01-04T10:00:00Z")]))
    assert not merged(fake) and not comments_posted(fake) and not out["refused"]


def test_mr_with_only_a_scope_ignored_note_gets_no_left_scope_note(kind):
    # The ignored-label note is written on a merge request that never entered the scope.
    s = person_mr(mr_events=[("2026-01-01", "add", "factory", "mallory")])
    _out, fake = run(kind, s)
    ignored = comments_posted(fake)
    assert len(ignored) == 1 and "scope-ignored" in ignored[0]
    s.comments = [("merger-bot", ignored[0], "2026-01-05T11:00:00Z")]
    s.labels = []
    s.mr_events = [("2026-01-01", "add", "factory", "mallory"), ("2026-01-06", "remove", "factory", "mallory")]
    out, fake = run(kind, s, extra=MERGER)
    assert not comments_posted(fake) and not out["refused"] and not merged(fake)


def test_fixes_back_is_taken_on_the_next_pass(kind):
    s = Scn(body=REFS, issues=labelled_issue(), gitlab_closes=[], comments=[DRAFT_NOTE])
    _out, fake = run(kind, s, extra=MERGER)
    s.comments = [DRAFT_NOTE, ("merger-bot", comments_posted(fake)[0], "2026-01-05T11:00:00Z")]
    s.body = "**Goal:** the change the test is about.\n\nFixes #1\n"
    s.gitlab_closes = None
    out, fake = run(kind, s, extra=MERGER)
    assert merged(fake), out


def test_out_of_scope_failing_mr_gets_no_comment(kind):
    s = Scn(checks=[("check", "failed"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")])
    out, fake = run(kind, s)
    assert not comments_posted(fake) and not out["refused"]


def test_full_mode_takes_the_unlabelled_mr(kind):
    out, fake = run(kind, Scn(), extra="scope: {mode: full}\n")
    assert merged(fake), out


def test_labelled_mr_merges(kind):
    # The crew labels its own merge request: in scope through its label, and it closes a
    # labelled issue too, so it is not adopted.
    out, fake = run(kind, Scn(labels=["factory"], issues=labelled_issue()))
    assert merged(fake), out


def test_mr_closing_a_labelled_issue_merges(kind):
    out, fake = run(kind, Scn(issues=labelled_issue()))
    assert merged(fake), out
    assert not out["adopted"]


def test_mr_label_from_someone_outside_humans_is_ignored_and_said_once(kind):
    s = person_mr(mr_events=[("2026-01-01", "add", "factory", "mallory")])
    out, fake = run(kind, s)
    assert not merged(fake) and not out["adopted"] and not out["rebased"]
    posted = comments_posted(fake)
    assert len(posted) == 1 and "by `mallory`" in posted[0] and "<!-- factory-merger scope-ignored" in posted[0]
    assert out["ignored"] == [("!" if kind == "gitlab" else "#") + "7"]
    assert "scope label ignored on" in merger.summary(out)
    # The next tick sees its comment and says nothing more.
    s.comments = [("merger-bot", posted[0], "2026-01-05T11:00:00Z")]
    out, fake = run(kind, s)
    assert not comments_posted(fake) and not out["ignored"] and not merged(fake)


def test_issue_label_from_someone_outside_humans_does_not_bring_the_mr_in(kind):
    issues = {1: {"events": [("2026-01-01", "add", "tier::1", "crew"), ("2026-01-01", "add", "factory", "mallory")],
                  "open": True}}
    out, fake = run(kind, Scn(issues=issues))
    assert not merged(fake), out
    posted = comments_posted(fake)
    assert len(posted) == 1 and "on #1 by `mallory`" in posted[0]


@pytest.mark.parametrize("events,counts", [
    ([("1", "add", "factory", "mallory"), ("2", "remove", "factory", "mallory"), ("3", "add", "factory", "alice")], True),
    ([("1", "add", "factory", "alice"), ("2", "remove", "factory", "mallory"), ("3", "add", "factory", "mallory")], False),
])
def test_the_latest_add_of_the_scope_label_decides(kind, events, counts):
    issues = {1: {"events": [("0", "add", "tier::1", "crew")] + events, "open": True}}
    out, fake = run(kind, Scn(issues=issues))
    assert bool(merged(fake)) == counts, out


def test_issue_label_removed_takes_the_mr_out(kind):
    events = labelled_issue()[1]["events"] + [("2026-01-02", "remove", "factory", "alice")]
    out, fake = run(kind, Scn(issues={1: {"events": events, "open": True}}))
    assert not merged(fake) and not comments_posted(fake)


def test_feature_branch_mr_is_always_in_scope(kind):
    s = Scn(target="feature/team-mode", branches={"main", "feature/team-mode"})
    out, fake = run(kind, s)
    assert merged(fake), out


def test_red_main_watch_still_runs_in_own_mode(kind):
    out, fake = run(kind, Scn(main="red"))
    assert "opened #20" in out["main"]
    assert not out["held"] and not comments_posted(fake)  # the unlabelled MR is not told


# ---------------------------------------------------------------- adoption


def test_adoption_comment_once(kind):
    out, fake = run(kind, person_mr())
    assert out["adopted"] == [("!" if kind == "gitlab" else "#") + "7"]
    posted = comments_posted(fake)
    assert len(posted) == 1 and "@bob" in posted[0] and "not yet" in posted[0]
    assert "<!-- factory-merger adopt -->" in posted[0]
    assert not merged(fake) and not out["rebased"]
    # The next tick sees the comment and posts nothing.
    out, fake = run(kind, person_mr(comments=[("merger-bot", ADOPT, "2026-01-05T11:00:00Z")]))
    assert not comments_posted(fake) and not out["adopted"] and not merged(fake)


@pytest.mark.parametrize("wait,says", [(1, "In 1 hour,"), (24, "In 24 hours,"), (0.5, "In 0.5 hours,")])
def test_adoption_comment_counts_the_hours(kind, wait, says):
    out, fake = run(kind, person_mr(), extra=OWN.replace("adopt_wait_hours: 24", f"adopt_wait_hours: {wait}"))
    assert says in comments_posted(fake)[0]


def test_adoption_waits(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-05T00:00:00Z")], mergeable="behind")
    out, fake = run(kind, s)  # 12 hours of 24
    assert not fake.writes() and not out["rebased"] and not merged(fake)


def test_adoption_wait_over_refreshes_once(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-04T00:00:00Z")], behind_by=2)
    out, fake = run(kind, s)
    assert out["rebased"] and "adopted" in out["rebased"][0]
    assert any("adopt-refresh" in b for b in comments_posted(fake))
    assert fake.writes("PUT", "/rebase" if kind == "gitlab" else "/update-branch")
    assert not merged(fake)


def test_refresh_up_to_date_branch_starts_a_new_pipeline(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-04T00:00:00Z")])
    out, fake = run(kind, s)
    assert "adopted" in out["rebased"][0]
    if kind == "gitlab":
        assert fake.writes("POST", "/merge_requests/7/pipelines")
    else:
        assert fake.writes("POST", "/rerun")
    assert not fake.writes("PUT")


def test_author_reply_ends_the_wait(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-05T00:00:00Z"),
                            ("bob", "go ahead", "2026-01-05T01:00:00Z")])
    out, fake = run(kind, s)
    assert out["rebased"], out


@pytest.mark.parametrize("reply", ["Not yet, please", "NOT YET"])
def test_not_yet_stops_it(kind, reply):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"),
                            ("bob", reply, "2026-01-03T01:00:00Z"), ("merger-bot", REFRESH, "2026-01-04T00:00:00Z")],
                  started="2026-01-04T01:00:00Z")
    out, fake = run(kind, s)
    assert not merged(fake) and not fake.writes() and not out["refused"]


def test_a_later_reply_resumes_after_not_yet(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"), ("bob", "not yet", "2026-01-03T01:00:00Z"),
                            ("bob", "ok now", "2026-01-04T00:00:00Z"), ("merger-bot", REFRESH, "2026-01-04T00:10:00Z")],
                  started="2026-01-04T01:00:00Z")
    out, fake = run(kind, s)
    assert merged(fake), out


def test_not_yet_from_someone_else_does_not_stop_it(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"), ("carol", "not yet", "2026-01-03T01:00:00Z"),
                            ("merger-bot", REFRESH, "2026-01-04T00:00:00Z")], started="2026-01-04T01:00:00Z")
    out, fake = run(kind, s)
    assert merged(fake), out


def test_label_removal_stops_it(kind):
    s = person_mr(labels=[], comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"),
                                       ("merger-bot", REFRESH, "2026-01-04T00:00:00Z")], started="2026-01-04T01:00:00Z")
    out, fake = run(kind, s)
    assert not merged(fake) and not fake.writes() and not out["refused"]


def test_old_green_pipeline_is_not_accepted(kind):
    # Refreshed, but the green pipeline on the head ran before the adoption comment.
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"),
                            ("merger-bot", REFRESH, "2026-01-05T11:00:00Z")], started="2026-01-02T00:00:00Z")
    out, fake = run(kind, s)
    assert not merged(fake) and not fake.writes() and not out["refused"]


def test_old_pipeline_long_after_refresh_is_said_once(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"),
                            ("merger-bot", REFRESH, "2026-01-04T00:00:00Z")], started="2026-01-02T00:00:00Z")
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "no pipeline ran after the adoption comment" in out["refused"][0]


def test_new_green_pipeline_merges_by_tier(kind):
    s = person_mr(comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"),
                            ("merger-bot", REFRESH, "2026-01-04T00:00:00Z")], started="2026-01-04T00:30:00Z")
    out, fake = run(kind, s)
    assert merged(fake), out
    merge = [c for c in fake.calls if c[0] == "PUT" and c[1].endswith("/merge")][0]
    assert merge[2]["sha"] == HEAD


def test_adopted_mr_still_follows_its_tier(kind):
    s = person_mr(issues={1: {"events": [("2026-01-01", "add", "tier::2", "crew")], "open": True}},
                  checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"),
                          ("ai-review-m-two", "success")],
                  comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"), ("merger-bot", REFRESH, "2026-01-04T00:00:00Z")],
                  started="2026-01-04T00:30:00Z")
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "T2 (Small addition) is not merged alone" in out["refused"][0]


def test_per_day_cap(kind):
    # Two adoption comments already today (the cap is 2) on other open merge requests.
    forge, fake = build(kind, person_mr(), factory_yml(kind, OWN))
    today = [("merger-bot", ADOPT, "2026-01-05T08:00:00Z")]
    real_open, real_comments = forge.open_mrs, forge.comments

    def open_mrs():
        mrs = real_open()
        return [mrs[0]._replace(number=8), mrs[0]._replace(number=9)] + mrs

    def comments(mr):
        return [Comment(*c) for c in today] if mr.number in (8, 9) else real_comments(mr)

    real_closing = forge.closing_issues
    forge.open_mrs, forge.comments = open_mrs, comments
    forge.closing_issues = lambda mr: real_closing(mr._replace(number=7))
    real_events = forge.mr_label_events
    forge.mr_label_events = lambda mr: real_events(mr._replace(number=7))
    out = merger.merge_pass(forge, now=NOW)
    assert not out["adopted"] and not comments_posted(fake)
    # Yesterday's adoptions do not count.
    today[0] = ("merger-bot", ADOPT, "2026-01-04T08:00:00Z")
    out = merger.merge_pass(forge, now=NOW)
    assert out["adopted"] == [("!" if kind == "gitlab" else "#") + "7"]
    assert sum("factory-merger adopt -->" in b for b in comments_posted(fake)) == 1


def test_no_adoption_while_main_is_red_or_draft(kind):
    out, fake = run(kind, person_mr(main="red"))
    assert not out["adopted"] and not comments_posted(fake)
    out, fake = run(kind, person_mr(draft=True))
    assert not out["adopted"] and not comments_posted(fake)


def test_adoption_marker_posted_by_the_author_does_not_count(kind):
    s = person_mr(comments=[("bob", ADOPT, "2026-01-01T00:00:00Z")])
    out, fake = run(kind, s)
    assert out["adopted"]  # the merger posts its own comment and starts waiting


def test_full_mode_never_adopts(kind):
    out, fake = run(kind, person_mr(), extra="")
    assert not out["adopted"]
    assert merged(fake), out  # as before: full mode judges every merge request


def test_skip_from_an_out_of_scope_pipeline_does_not_pass_an_in_scope_mr(kind):
    # The pipeline ran before the issue was labelled: both reviews skipped as out of scope
    # (GitLab: exit 3, allowed to fail; GitHub: skipped). Now in scope, that is no pass.
    s = Scn(issues=labelled_issue(), checks=[("check", "success"), ("ai-review-m-one", "not-needed"),
                                             ("ai-review-m-two", "not-needed")])
    out, fake = run(kind, s)
    assert not merged(fake)
    assert "ai-review-m-one" in out["refused"][0] and "ai-review-m-two" in out["refused"][0]


def test_fixes_line_naming_a_missing_issue_is_out_of_scope(kind):
    # A team merge request whose body keeps `Fixes #3769` from upstream: issue 3769 does not
    # exist on this forge. factory-tier must report it out of scope, not crash on the 404.
    from fcore import in_scope
    forge, _ = build(kind, Scn(author="bob", labels=[]), factory_yml(kind, OWN))
    mr = forge.open_mrs()[0]
    forge.closing_issues = lambda _mr: [3769]
    ok, why = in_scope(forge, mr, parse_config(factory_yml(kind, OWN)))
    assert not ok, why
    assert forge.issue(3769).labels == () and not forge.issue(3769).open
    assert forge.issue_is_open(3769) is False


def test_adopted_author_cannot_override_a_review_block(kind):
    # bob's adopted T1: one review blocks; bob posts a crew-style false-positive override.
    why = "the queue is bounded by the caller, see calibration"
    s = person_mr(checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "failed"),
                          ("ai-review-m-two", "success")],
                  comments=[("merger-bot", ADOPT, "2026-01-03T00:00:00Z"), ("merger-bot", REFRESH, "2026-01-04T00:00:00Z"),
                            ("bob", f"/factory override ai-review {HEAD} false-positive: {why}", "2026-01-04T01:00:00Z")],
                  started="2026-01-04T00:30:00Z", anchors={"ai-review-m-one": "broken-contract"})
    out, fake = run(kind, s)
    assert not merged(fake), out
    # The same comment from a person in `humans` releases it: the block itself is releasable. It
    # came after the review ran, so the merger re-runs that review first (#60).
    s.comments[-1] = ("alice", s.comments[-1][1], s.comments[-1][2])
    out, fake = run(kind, s)
    assert out["rerun"] and not merged(fake), out


def test_crew_list_limits_who_speaks_as_the_crew(kind):
    # `crew` set: an author outside it (here a person who references a labelled issue, so the
    # merge request is not adopted) cannot release a block with false-positive.
    why = "the queue is bounded by the caller, see calibration"
    s = Scn(author="bob", issues=labelled_issue(),
            checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "failed"),
                    ("ai-review-m-two", "success")],
            comments=[("bob", f"/factory override ai-review {HEAD} false-positive: {why}")],
            anchors={"ai-review-m-one": "broken-contract"})
    out, fake = run(kind, s, extra=OWN + "crew: [crew, crew-bot]\n")
    assert not merged(fake), out
    out, fake = run(kind, s, extra=OWN + "crew: [crew, bob]\n")
    assert merged(fake), out                     # bob in `crew`: he speaks as the crew


def test_crew_and_humans_must_not_overlap(kind):
    with pytest.raises(ConfigError, match="crew and humans"):
        parse_config(factory_yml(kind, "crew: [alice]\n"))

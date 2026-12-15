"""factory/tier.py: the CI tier job, on both forges."""

from __future__ import annotations

import json

import pytest

from harness import PNG, SHOT_SECRET, Fake, RefFake, Scn, factory_yml, github_routes, gitlab_routes, screenshot

import tier


def _env(kind, tmp_path, s):
    if kind == "gitlab":
        return {"GITLAB_CI": "true", "CI_API_V4_URL": "https://git.example/gitlab/api/v4",
                "CI_PROJECT_ID": "grp/app", "CI_MERGE_REQUEST_IID": str(s.number), "FACTORY_READ_TOKEN": "t"}
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": s.number}}))
    return {"GITHUB_ACTIONS": "true", "GITHUB_API_URL": "https://api.github.com", "GITHUB_REPOSITORY": "grp/app",
            "GITHUB_EVENT_PATH": str(event), "GITHUB_TOKEN": "t", "GITHUB_OUTPUT": str(tmp_path / "out")}


def _run(kind, tmp_path, s, extra_args=(), cfg=None):
    cfg = cfg or factory_yml(kind)
    path = tmp_path / "factory.yml"
    path.write_text(cfg)
    if kind == "gitlab":
        fake = RefFake("https://git.example/gitlab/api/v4", gitlab_routes(s, cfg), kind)
    else:
        fake = RefFake("https://api.github.com", github_routes(s, cfg), kind)
    out = tmp_path / "dotenv"
    with open(out, "w") as fh:
        rc = tier.main(["tier.py", str(path), *extra_args], env=_env(kind, tmp_path, s), transport=fake, out=fh)
    return rc, dict(line.split("=", 1) for line in out.read_text().splitlines())


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_t1_lists_its_checks(kind, tmp_path):
    rc, env = _run(kind, tmp_path, Scn())
    assert rc == 0
    assert env == {"FACTORY_IN_SCOPE": "1", "FACTORY_TIER": "T1", "FACTORY_CHECKS": "check,ai-review-m-one,ai-review-m-two"}
    if kind == "github":
        assert (tmp_path / "out").read_text() == ("in_scope=1\ntier=T1\n"
                                                  "checks=,check,ai-review-m-one,ai-review-m-two,\n")


OWN = "scope: {mode: own, label: factory}\n"
LABELLED = {1: {"events": [("1", "add", "tier::1", "crew"), ("2", "add", "factory", "alice")], "open": True}}


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_own_mode_out_of_scope_lists_nothing(kind, tmp_path):
    rc, env = _run(kind, tmp_path, Scn(), cfg=factory_yml(kind, OWN))
    assert rc == 0
    assert env == {"FACTORY_IN_SCOPE": "0", "FACTORY_TIER": "", "FACTORY_CHECKS": ""}
    if kind == "github":
        # `contains(checks, ',ai-review-<slug>,')` is false and in_scope is '0': every job skips.
        assert (tmp_path / "out").read_text() == "in_scope=0\ntier=\nchecks=,,\n"


@pytest.mark.parametrize("kind", ["gitlab", "github"])
@pytest.mark.parametrize("how", ["mr label", "issue label", "feature branch"])
def test_own_mode_in_scope_gets_its_tier(kind, tmp_path, how):
    extra = []
    if how == "mr label":
        s = Scn(labels=["factory"])
    elif how == "issue label":
        s = Scn(issues=LABELLED)
    else:
        s = Scn(target="feature/x")
        default = tmp_path / "default.yml"
        default.write_text(factory_yml(kind, OWN))
        extra = [str(default)]
    rc, env = _run(kind, tmp_path, s, extra, cfg=factory_yml(kind, OWN))
    assert env["FACTORY_IN_SCOPE"] == "1" and env["FACTORY_TIER"] == "T1", (how, env)


@pytest.mark.parametrize("kind", ["gitlab", "github"])
@pytest.mark.parametrize("how", ["mr label", "issue label"])
def test_own_mode_scope_label_from_someone_outside_humans_does_not_count(kind, tmp_path, how):
    if how == "mr label":
        s = Scn(labels=["factory"], mr_events=[("1", "add", "factory", "mallory")])
    else:
        s = Scn(issues={1: {"events": [("1", "add", "tier::1", "crew"), ("2", "add", "factory", "mallory")],
                            "open": True}})
    rc, env = _run(kind, tmp_path, s, cfg=factory_yml(kind, OWN))
    assert rc == 0 and env["FACTORY_IN_SCOPE"] == "0" and env["FACTORY_TIER"] == "", (how, env)


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_scope_comes_from_the_default_branch(kind, tmp_path):
    # A feature branch's file cannot turn own mode off for its merge requests, nor on.
    default = tmp_path / "default.yml"
    default.write_text(factory_yml(kind, OWN))
    rc, env = _run(kind, tmp_path, Scn(target="release/1"), [str(default)], cfg=factory_yml(kind))
    assert env["FACTORY_IN_SCOPE"] == "0"


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_untiered_gets_the_highest(kind, tmp_path):
    rc, env = _run(kind, tmp_path, Scn(body="nothing", issues={}))
    assert env["FACTORY_TIER"] == "T3"
    assert env["FACTORY_CHECKS"] == "check,e2e,ai-review-m-one,ai-review-m-two"


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_highest_issue_wins_and_lowering_needs_a_person(kind, tmp_path):
    s = Scn(body="Fixes #1\nFixes #2\n", issues={
        1: {"events": [("1", "add", "tier::1", "crew")], "open": True},
        2: {"events": [("1", "add", "tier::2", "alice"), ("2", "remove", "tier::2", "crew"),
                       ("3", "add", "tier::1", "crew")], "open": True}})
    rc, env = _run(kind, tmp_path, s)
    assert env["FACTORY_TIER"] == "T2"


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_feature_branch_file_adds_checks(kind, tmp_path):
    target = factory_yml(kind).replace("T1: {title: Small bug, label: \"tier::1\", checks: [check, ai-review]",
                                       "T1: {title: Small bug, label: \"tier::1\", checks: [check, e2e, ai-review]")
    default = tmp_path / "default.yml"
    default.write_text(factory_yml(kind))
    rc, env = _run(kind, tmp_path, Scn(target="feature/x", body="Fixes #1\n"), [str(default)], cfg=target)
    assert env["FACTORY_CHECKS"] == "check,ai-review-m-one,ai-review-m-two,e2e"


def test_invalid_config_fails(tmp_path, capsys):
    path = tmp_path / "factory.yml"
    path.write_text("version: 1\nforge: {kind: svn}\n")
    rc = tier.main(["tier.py", str(path)], env={"CI_API_V4_URL": "x", "CI_PROJECT_ID": "1",
                                                "CI_MERGE_REQUEST_IID": "1", "FACTORY_READ_TOKEN": "t"})
    assert rc == 1
    assert "forge.kind" in capsys.readouterr().err


def test_glob_braces_are_alternatives():
    from fcore import glob_re, match_any
    assert glob_re("pkg/node/{cli,options}.ts").match("pkg/node/cli.ts")
    assert glob_re("pkg/node/{cli,options}.ts").match("pkg/node/options.ts")
    assert not glob_re("pkg/node/{cli,options}.ts").match("pkg/node/other.ts")
    assert match_any("pkg/client/logic/nav.ts", ["pkg/client/{logic,state}/**"])
    assert not match_any("pkg/client/pages/x.vue", ["pkg/client/{logic,state}/**"])


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_unreadable_forge_is_out_of_scope_in_own_mode_only(kind, tmp_path):
    def denied(method, url, headers, body):
        return 401, b'{"message":"401 Unauthorized"}'
    for cfg in (factory_yml(kind, OWN), factory_yml(kind)):
        path = tmp_path / "factory.yml"
        path.write_text(cfg)
        out = tmp_path / "dotenv"
        with open(out, "w") as fh:
            if cfg.endswith(OWN):
                assert tier.main(["tier.py", str(path)], env=_env(kind, tmp_path, Scn()), transport=denied,
                                 out=fh) == 0
            else:
                with pytest.raises(tier.ForgeError):
                    tier.main(["tier.py", str(path)], env=_env(kind, tmp_path, Scn()), transport=denied, out=fh)
                continue
        assert dict(x.split("=", 1) for x in out.read_text().splitlines())["FACTORY_IN_SCOPE"] == "0"


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_unreachable_forge_is_out_of_scope_in_own_mode_only(kind, tmp_path):
    # A transport failure (DNS, refused, timeout) is an OSError, not a ForgeError (case: ofetch
    # mirror setup MR, gpt-5.6-sol round 2).
    def unreachable(method, url, headers, body):
        raise TimeoutError("timed out")
    for cfg in (factory_yml(kind, OWN), factory_yml(kind)):
        path = tmp_path / "factory.yml"
        path.write_text(cfg)
        out = tmp_path / "dotenv"
        with open(out, "w") as fh:
            if cfg.endswith(OWN):
                assert tier.main(["tier.py", str(path)], env=_env(kind, tmp_path, Scn()), transport=unreachable,
                                 out=fh) == 0
            else:
                with pytest.raises(OSError):
                    tier.main(["tier.py", str(path)], env=_env(kind, tmp_path, Scn()), transport=unreachable, out=fh)
                continue
        assert dict(x.split("=", 1) for x in out.read_text().splitlines())["FACTORY_IN_SCOPE"] == "0"


def test_a_screenshot_the_forge_does_not_answer_about_is_a_forge_read_that_failed(tmp_path):
    # #456, review of !480: like every other read of the tier job, out of scope in own mode
    # (the merger then holds the merge request on its own) and an error otherwise; never green.
    def slow(_data):
        raise TimeoutError("timed out")
    shot, _ = screenshot("gitlab")
    s = Scn(paths=["web/src/App.tsx"], body=shot, labels=["factory"], uploads={f"{SHOT_SECRET}/after.png": slow})
    rc, env = _run("gitlab", tmp_path, s, cfg=factory_yml("gitlab", OWN))
    assert rc == 0 and env["FACTORY_IN_SCOPE"] == "0", env
    with pytest.raises(tier.ForgeError):
        _run("gitlab", tmp_path, s)


def test_gitlab_without_read_token_is_out_of_scope_in_own_mode_only(tmp_path):
    # A fork's pipeline has no FACTORY_READ_TOKEN (case: ofetch mirror setup MR, gpt-5.6-sol round 4).
    env = _env("gitlab", tmp_path, Scn())
    del env["FACTORY_READ_TOKEN"]
    path = tmp_path / "factory.yml"
    out = tmp_path / "dotenv"
    path.write_text(factory_yml("gitlab", OWN))
    with open(out, "w") as fh:
        assert tier.main(["tier.py", str(path)], env=env, out=fh) == 0
    assert "FACTORY_IN_SCOPE=0" in out.read_text()
    path.write_text(factory_yml("gitlab"))
    with open(out, "w") as fh, pytest.raises(tier.ForgeError):
        tier.main(["tier.py", str(path)], env=env, out=fh)


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_first_tier_from_someone_outside_humans_and_the_triager_is_the_highest(kind, tmp_path):
    s = Scn(issues={1: {"events": [("1", "add", "tier::1", "mallory")], "open": True}})
    rc, env = _run(kind, tmp_path, s)
    assert rc == 0 and env["FACTORY_TIER"] == "T3", env


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_step_into_a_feature_branch_lists_only_its_step_checks(kind, tmp_path):
    # #96: tier.py passes the target, so FACTORY_CHECKS of a step has no other check (no replay).
    steps = factory_yml(kind).replace('designs: {dir: docs/designs, branches: "feature/*"}',
                                      'designs: {dir: docs/designs, branches: "feature/*", step_checks: [ai-review]}')
    default = tmp_path / "default.yml"
    default.write_text(steps)
    rc, env = _run(kind, tmp_path, Scn(target="feature/x", body="Fixes #1\n"), [str(default)], cfg=steps)
    assert env["FACTORY_CHECKS"] == "ai-review-m-one,ai-review-m-two"
    rc, env = _run(kind, tmp_path, Scn(body="Fixes #1\n"), [str(default)], cfg=steps)
    assert env["FACTORY_CHECKS"] == "check,ai-review-m-one,ai-review-m-two"   # into the default branch: all


# ---- #5: a required screenshot that is missing fails the tier job, first and red


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_missing_screenshot_fails_the_tier_job(kind, tmp_path, capsys):
    rc, env = _run(kind, tmp_path, Scn(paths=["web/src/App.tsx"]))
    assert rc == 1  # red: the jobs that need factory-tier (the reviews, docs, the test plan) do not run
    assert "no screenshot is attached" in capsys.readouterr().err
    assert env["FACTORY_TIER"] == "T1"  # the dotenv is still written, for a person reading the job


@pytest.mark.parametrize("kind", ["gitlab", "github"])
@pytest.mark.parametrize("where", ["body", "comment"])
def test_with_the_screenshot_the_tier_job_passes(kind, tmp_path, where):
    shot, uploads = screenshot(kind)
    image = "after: " + shot
    s = Scn(paths=["web/src/App.tsx"], body=image, uploads=uploads) if where == "body" else \
        Scn(paths=["web/src/App.tsx"], comments=[("alice", image)], uploads=uploads)
    rc, _env = _run(kind, tmp_path, s)
    assert rc == 0


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_screenshot_linked_into_a_commit_fails_the_tier_job(kind, tmp_path, capsys):
    # #456: !474 linked its pictures into a commit on no branch; nobody could see them.
    host = "https://git.example" if kind == "gitlab" else "https://github.com"
    s = Scn(paths=["web/src/App.tsx"], body=f"![after]({host}/grp/app/-/raw/{'9' * 40}/shots/after.png)")
    rc, _env = _run(kind, tmp_path, s)
    assert rc == 1
    assert "no screenshot opens" in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_change_outside_the_rule_needs_no_screenshot(kind, tmp_path):
    assert _run(kind, tmp_path, Scn(paths=["web/src/App.test.tsx", "api/x.py"]))[0] == 0


def test_the_merger_and_the_tier_job_read_one_rule():
    import fcore
    from forges import GitLab
    from harness import factory_yml as yml

    cfg = fcore.parse_config(yml("gitlab"))
    forge = GitLab("https://git.example/gitlab/api/v4", "grp/app", "t",
                   Fake("https://git.example/gitlab/api/v4", {("GET", f"/projects/grp/app/uploads/{SHOT_SECRET}/x.png"): PNG}, "gitlab"))
    assert fcore.missing_screenshot(cfg, ["web/a.tsx"], ["no image"], forge).startswith("changes what users see")
    assert fcore.missing_screenshot(cfg, ["web/a.tsx"], [f'<img src="/uploads/{SHOT_SECRET}/x.png">'], forge) is None
    assert "no screenshot opens" in fcore.missing_screenshot(cfg, ["web/a.tsx"], ['<img src="x.png">'], forge)
    assert fcore.missing_screenshot(cfg, ["web/a.test.tsx"], [""], forge) is None


# ---- #616: a stale "after" picture, marked with an older UI diff id, fails the check


#: The id `ui_diff_id` gives a fixed diff. `test_ee_crew_picture.py` locks `ee_shim_upload`'s
#: own copy to the same value, so the writer's mark and this reader's id cannot drift apart.
UI_ID_SAMPLE = [("apps/issue-radar-ee/ui/issue-radar-ee/Foo.tsx",
                 "@@ -1,2 +1,2 @@\n ctx\n-old line\n+new line\n ctx2\n"),
                ("apps/factory-costs/ui/src/App.tsx", "@@ -5 +5 @@\n-x\n+y\n")]
UI_ID_GOLDEN = "31e3d4d5ae05"


def test_ui_diff_id_is_stable_and_over_added_and_removed_lines_only():
    """#616: the id is a fixed value, and it ignores context lines and the hunk header, so a
    rebase that changes only the context around the hunks keeps it."""
    import fcore

    assert fcore.ui_diff_id(UI_ID_SAMPLE) == UI_ID_GOLDEN
    # the same added/removed lines with a different hunk header and different context: same id
    rebased = [("apps/issue-radar-ee/ui/issue-radar-ee/Foo.tsx",
                "@@ -40,2 +41,2 @@ def f():\n moved\n-old line\n+new line\n other\n"),
               ("apps/factory-costs/ui/src/App.tsx", "@@ -99 +99 @@\n-x\n+y\n")]
    assert fcore.ui_diff_id(rebased) == UI_ID_GOLDEN


def test_picture_marks_reads_the_line_ee_crew_picture_writes():
    """#616 (review of !649): the gate parser reads exactly the line format the writer appends
    (`<!-- ui <12 hex> -->`); `tests/ee/test_ee_crew_picture.py` locks the writer to that format,
    so the two cannot drift apart. An unmarked line, and a `before` mark, are read correctly."""
    import fcore

    mark = "abc123def456"
    line = f"- **after**, the footer, fixture data: ![x](/uploads/{SHOT_SECRET}/x.png) <!-- ui {mark} -->"
    assert fcore.picture_marks([line]) == [("after", mark)]
    assert fcore.picture_marks([f"- **before**, old: ![x](/u) <!-- ui {mark} -->"]) == [("before", mark)]
    assert fcore.picture_marks(["- **after**, no mark here: ![x](/u)"]) == []
    assert fcore.picture_marks(["- a plain bullet, not a picture line"]) == []


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_stale_after_picture_fails_the_tier_job(kind, tmp_path, capsys):
    """#616: an `after` picture marked with the id of an older UI diff fails `factory-tier` with
    the stale message; a picture marked with the head's id passes (the rebase/no-change case);
    a picture with no mark passes as it did before #616."""
    import fcore

    shot, uploads = screenshot(kind)
    diff_now = "@@ -1,3 +1,3 @@\n a\n-old\n+new\n b\n"
    head_id = fcore.ui_diff_id([("web/src/App.tsx", diff_now)])
    old_id = fcore.ui_diff_id([("web/src/App.tsx", "@@ -1,3 +1,3 @@\n a\n-old\n+older\n b\n")])
    assert head_id != old_id

    def run(mark):
        suffix = f" <!-- ui {mark} -->" if mark else ""
        body = f"The screen after the fix.\n\n- **after**, the screen: {shot}{suffix}\n"
        s = Scn(paths=["web/src/App.tsx"], diffs={"web/src/App.tsx": diff_now}, uploads=uploads, body=body)
        return _run(kind, tmp_path, s)

    rc, _env = run(old_id)
    assert rc == 1
    assert "older version of the screen (web/src/App.tsx changed since)" in capsys.readouterr().err
    assert run(head_id)[0] == 0        # a fresh picture, or a rebase that kept the UI diff
    assert run(None)[0] == 0           # an unmarked picture counts as today


# #229: the merger's red-default-branch issue carries the scope label the merger put on it (#189).
MERGER_OWN = OWN + "merger: [merger-bot]\n"


def _red_issue_labels(kind):
    """The labels `watch_main` opens the red issue with, in own mode."""
    import merger
    from harness import build

    forge, fake = build(kind, Scn(main="red"), factory_yml(kind, MERGER_OWN))
    merger.merge_pass(forge)
    create = [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/issues")]
    assert len(create) == 1
    labels = create[0][2]["labels"]
    return labels.split(",") if isinstance(labels, str) else list(labels)


def _red_repair(labels, red_by, scope_by):
    """The crew's merge request that fixes the red issue #1; who added each of its labels."""
    events = [("1", "add", lab, red_by if lab == "factory: main red" else scope_by) for lab in labels]
    return Scn(issues={1: {"events": events, "open": True}})


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_the_repair_of_the_merger_red_issue_is_in_scope_with_both_reviews(kind, tmp_path):
    labels = _red_issue_labels(kind)
    assert labels == ["factory: main red", "factory"]
    rc, env = _run(kind, tmp_path, _red_repair(labels, "merger-bot", "merger-bot"), cfg=factory_yml(kind, MERGER_OWN))
    assert rc == 0 and env["FACTORY_IN_SCOPE"] == "1", env
    # An issue without a tier is the highest tier: every check runs, both AI reviews included.
    assert {"ai-review-m-one", "ai-review-m-two"} <= set(env["FACTORY_CHECKS"].split(",")), env


@pytest.mark.parametrize("kind", ["gitlab", "github"])
@pytest.mark.parametrize("red", [True, False], ids=["red issue", "plain issue"])
def test_a_scope_label_from_another_bot_still_does_not_count(kind, tmp_path, red):
    labels = ["factory: main red", "factory"] if red else ["factory"]
    rc, env = _run(kind, tmp_path, _red_repair(labels, "other-bot", "other-bot"), cfg=factory_yml(kind, MERGER_OWN))
    assert rc == 0 and env["FACTORY_IN_SCOPE"] == "0", env


@pytest.mark.parametrize("kind", ["gitlab", "github"])
@pytest.mark.parametrize("cfg_extra, red_by", [(MERGER_OWN, "other-bot"), (OWN, "merger-bot")],
                         ids=["red label by another account", "merger not listed"])
def test_the_exception_needs_the_merger_to_add_both_labels(kind, tmp_path, cfg_extra, red_by):
    s = _red_repair(["factory: main red", "factory"], red_by, "merger-bot")
    rc, env = _run(kind, tmp_path, s, cfg=factory_yml(kind, cfg_extra))
    assert rc == 0 and env["FACTORY_IN_SCOPE"] == "0", env


def test_this_repository_asks_a_screenshot_for_its_ui_sources():
    """#476: this repository's own factory.yml turns the screenshot rule on for the UI sources of
    Issue Radar EE and Factory Costs, not for their tests or the factory's code, and keeps the
    review's default lenses (public_api, not the ux that `evidence` would bring)."""
    from pathlib import Path

    from fcore import match_any, parse_config

    cfg = parse_config((Path(__file__).resolve().parents[1] / "factory.yml").read_text(encoding="utf-8"))

    def needs(path):
        return match_any(path, cfg.screenshot_when) and not match_any(path, cfg.screenshot_except)

    assert needs("apps/issue-radar-ee/ui/issue-radar-ee/components/CrewEditor.tsx")
    assert needs("apps/factory-costs/ui/src/App.tsx")
    assert not needs("apps/issue-radar-ee/ui/issue-radar-ee/components/CrewEditor.test.tsx")
    assert not needs("factory/fcore.py")
    assert not needs("apps/issue-radar-ee/app/issue-radar-ee/ui/dist/index.html")
    assert cfg.review_lenses == ["correctness", "security", "first_principles", "tests_spec", "public_api"]

"""Every check the merger requires is a job a merge request pipeline runs (#99)."""
import importlib.util
import os
import re

import yaml

from harness import ROOT

_spec = importlib.util.spec_from_file_location("plan", os.path.join(ROOT, ".gitlab", "test-select", "plan.py"))
plan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plan)


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_constructor("!reference", lambda loader, node: loader.construct_sequence(node))


def _load(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_Loader)


def _on_merge_requests(job):
    return any('CI_PIPELINE_SOURCE == "merge_request_event"' in (r.get("if") or "") for r in job.get("rules") or [])


def test_every_required_check_runs_on_a_merge_request():
    # A check reaches a merge request from .gitlab-ci.yml with a merge-request rule, or from
    # .gitlab/checks.yml through factory-plan and the `checks` child pipeline (#134).
    ci, checks, rules = _load(".gitlab-ci.yml"), _load(".gitlab/checks.yml"), _load("factory.yml")
    jobs = {c.get("job", name) for name, c in (rules.get("checks") or {}).items() if isinstance(c, dict)}
    assert "ee-backend" in jobs
    factory_ci = {**_load(".factory/ci.gitlab.yml"), **_load(".gitlab/replay.yml")}
    for name in sorted(jobs - {"ai-review"}):
        if name in ci:
            assert _on_merge_requests(ci[name]), name
        else:  # defined where a merge request reaches it: a child pipeline (checks, replay) or the factory's jobs
            assert name in checks or name in factory_ci, name
    assert "ee-backend" not in ci and "needs" not in checks["ee-backend"]
    assert _on_merge_requests(ci["checks"])


def test_the_core_release_runs_after_merge_and_on_a_merge_request():
    # #189: the core-coupled tests run on a merge request that changes what they read, on the
    # CORE release; the default branch runs them too. Both run one script. Until #455 the
    # default branch also ran v0.12.0 with and without its core patch; EE pins v0.13.1, where
    # that patch does not apply, so the CORE release is the one core left.
    ci, checks, rules = _load(".gitlab-ci.yml"), _load(".gitlab/checks.yml"), _load("factory.yml")
    job = ci["ee-backend-cores"]
    assert not _on_merge_requests(job) and job["extends"] == ".ee-backend-cores"
    assert [r["if"] for r in job["rules"]] == ['$FACTORY_SCHEDULE == "test-budget"',
                                             "$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"]
    # #644: no core patch is left, so no row says whether it is applied.
    assert job["parallel"]["matrix"] == [{"EE_STOCK_REV": "core"}]
    one = checks["ee-backend-core"]
    assert one["extends"] == ".ee-backend-cores" and one["rules"] == [{"when": "never"}]
    assert one["variables"]["EE_STOCK_REV"] == "core" and "EE_PATCH" not in one["variables"]
    assert checks[".ee-backend-cores"]["variables"]["EE_CACHE_POLICY"] == "pull"
    zone = re.compile(one["variables"]["EE_ZONE"])
    for path in ("apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/routes.py",
                 "apps/issue-radar-ee/tests/core-coupled/test_x.py", "apps/issue-radar-ee/CORE",
                 "apps/issue-radar-ee/core-patches/kc9.9.9/manifest.json", "test/eefork/test_x.py"):
        assert zone.search(path), path
    for path in ("apps/issue-radar-ee/ui/issue-radar-ee/ee/x.ts", "docs/areas/merger.md", "tests/test_x.py"):
        assert not zone.search(path), path
    assert rules["checks"]["ee-backend-core"] == {"job": "ee-backend-core"}
    for tier in rules["tiers"].values():
        assert "ee-backend-core" in tier["checks"]


def test_the_built_ui_check_is_planned_for_its_paths_and_required_by_every_tier(tmp_path):
    # #417: ee-ui-dist rebuilds the UI and compares it with the committed one. The plan creates
    # it for a change of a UI source, of the built UI and of what the job runs, and for no other
    # change; the default branch runs it on every pipeline; every tier requires it.
    checks, rules = _load(".gitlab/checks.yml"), _load("factory.yml")
    jobs, ee = plan.jobs_of(checks), "apps/issue-radar-ee/"

    def planned(path):
        got = plan.decide(jobs, [path], select=lambda job, out: ("none", "SELECT none"), out_dir=str(tmp_path))
        return got["ee-ui-dist"]

    for path in (ee + "ui/issue-radar-ee/ConnectPanel.tsx", ee + "ui/issue-radar-ee/ee/forkEnglish.json",
                 ee + "ui/vite.ee.config.ts", ee + "CORE",
                 ee + "app/issue-radar-ee/ui/dist/index.mjs", ee + "app/issue-radar-ee/ui/dist/chunks/a-1b2c.mjs",
                 ee + "core-patches/core-versions", ee + "tools/build-ui.sh", ee + "tools/compare_ui.py",
                 ".gitlab/ee-ui/kc-checkout.sh"):
        assert planned(path) == {"run": True, "why": f"changes {path}", "selected": "all"}, path
    for path in (ee + "ui/port-tests.sh", ee + "ui/tests-ee/x.test.tsx", ee + "ui/vitest.ee.config.ts",
                 ee + "UPSTREAM", ee + "app/issue-radar-ee/app.json", ee + "app/issue-radar-ee/backend/x.py",
                 ee + "core-patches/kc9.9.9/manifest.json", ee + "tools/build-release.sh",
                 ee + "src/kirocrew_ee/issue_radar/backend/routes.py", "docs/areas/merger.md", "tests/test_x.py"):
        assert planned(path) == {"run": False, "why": "changes nothing in ee-ui-dist's area", "selected": "none"}, path
    assert checks["ee-ui-dist"]["rules"][-1] == {"if": "$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"}
    assert rules["checks"]["ee-ui-dist"] == {"job": "ee-ui-dist"}
    for tier in rules["tiers"].values():
        assert "ee-ui-dist" in tier["checks"]


#: Jobs that run on the default branch and on no merge request, and why each may (#189).
DEFAULT_BRANCH_ONLY = {
    "test-map": "writes the test map from the merged code; allowed to fail, so it cannot turn the branch red",
    "test-budget": "the weekly budget run of a schedule; allowed to fail, so it cannot turn the branch red",
    "ee-bundle": "builds the bundle of the merged commit against ee.lock's pin (#177); allowed to fail, so a stale pin shows without holding every merge",
    "release": "the release button (#257): manual and allowed to fail, so it runs only when pressed and cannot turn the branch red",
    "release-rehearsal": "the release button's rehearsal (#257): manual and allowed to fail, like `release`",
}
_RESERVED = {"include", "workflow", "default", "stages", "variables"}


def _resolved(jobs, name):
    """The job with what it extends folded in (only `rules` and `extends` are read here)."""
    job, seen = dict(jobs[name]), {name}
    parent = job.get("extends")
    while isinstance(parent, str) and parent in jobs and parent not in seen:
        seen.add(parent)
        job = {**jobs[parent], **job, "extends": jobs[parent].get("extends")}
        parent = job["extends"]
    ref = job.get("rules")
    if isinstance(ref, list) and len(ref) == 2 and all(isinstance(x, str) for x in ref):
        job["rules"] = (jobs.get(ref[0]) or {}).get(ref[1]) or []   # `!reference [job, rules]`
    return job


def _on_default_branch(job):
    return any("$CI_DEFAULT_BRANCH" in (r.get("if") or "") and r.get("when") != "never"
               for r in job.get("rules") or [])


def _default_only_jobs(ci_files, checks_file):
    """Jobs that can run on the default branch and on no merge request. A job of the checks file
    reaches a merge request through factory-plan; a job of the main files does with a
    merge-request rule, or when a job of the checks file runs the same template (`extends`)."""
    jobs = {}
    for f in ci_files:
        jobs.update({k: v for k, v in f.items() if isinstance(v, dict) and k not in _RESERVED})
    planned = {k for k, v in checks_file.items() if isinstance(v, dict) and not k.startswith(".")}
    shared = {checks_file[k].get("extends") for k in planned} - {None}
    out = []
    for name in sorted(jobs):
        if name.startswith(".") or name in planned:
            continue
        job = _resolved(jobs, name)
        if not _on_default_branch(job) or _on_merge_requests(job) or jobs[name].get("extends") in shared:
            continue
        out.append(name)
    return out


def test_no_check_can_go_red_on_the_default_branch_only():
    # #189: a job that runs on the default branch and on no merge request can turn the branch
    # red from a merge request that was green. Each such job is named in DEFAULT_BRANCH_ONLY.
    checks = _load(".gitlab/checks.yml")
    files = [_load(".gitlab-ci.yml"), _load(".factory/ci.gitlab.yml"), checks]
    assert _default_only_jobs(files, checks) == sorted(DEFAULT_BRANCH_ONLY)
    # A new default-branch-only job without an allow-list line is found.
    added = {"nightly-e2e": {"script": ["true"], "rules": [{"if": "$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"}]}}
    assert "nightly-e2e" in _default_only_jobs([*files, added], checks)
    # So is the three-core job once the merge-request job no longer runs its script.
    alone = {k: v for k, v in checks.items() if k != "ee-backend-core"}
    assert "ee-backend-cores" in _default_only_jobs([files[0], files[1], alone], alone)


def test_the_bundle_is_built_on_every_default_branch_pipeline():
    """#177: the EE zip of ee.lock's commit must match the pin, and the bundle of the commit must
    build; allowed to fail, so a stale pin shows without holding every merge."""
    job = _load(".gitlab-ci.yml")["ee-bundle"]
    assert not _on_merge_requests(job)
    assert [r["if"] for r in job["rules"]] == ['$FACTORY_SCHEDULE == "test-budget"',
                                             "$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"]
    assert job["allow_failure"] is True
    assert job["variables"]["GIT_DEPTH"] == "0"
    script = "\n".join(job["script"])
    for step in ('build-release.sh /tmp/kc --ref "$PIN"', "tools/ee_pin.py zip", "tools/build_bundle.py"):
        assert step in script, step
    # #74: a bundle comes from a tag only, so HEAD gets a local stand tag first, and it is never pushed.
    tag = 'git tag -f "stand-ci-${CI_COMMIT_SHORT_SHA}" HEAD'
    assert tag in script and script.index(tag) < script.index("tools/build_bundle.py") and "git push" not in script
    # #262: the EE zip of this commit is built first, for the release button, so neither a pin
    # that does not build nor one that is behind takes it away; a bundle refused still fails the job.
    head = "build-release.sh /tmp/kc --ref HEAD --out dist/ee-head"
    assert head in script and script.index(head) < script.index('build-release.sh /tmp/kc --ref "$PIN"')
    refused = script[script.index("if ! uv run"):script.index("fi", script.index("if ! uv run"))]
    assert "exit 1" in refused
    assert "dist/" in job["artifacts"]["paths"] and job["artifacts"]["when"] == "always"

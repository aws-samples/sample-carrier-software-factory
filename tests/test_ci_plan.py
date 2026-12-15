"""A merge request's checks are planned before any starts (#134): .gitlab/test-select/plan.py
writes child pipelines with only the needed jobs and plan.json; the merger reads both."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess

import pytest
import yaml

from harness import HEAD, ROOT, Scn, build, merged

import merger

_spec = importlib.util.spec_from_file_location("plan", os.path.join(ROOT, ".gitlab", "test-select", "plan.py"))
pl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pl)


def load(path: str) -> dict:
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return yaml.safe_load(fh)   # plain YAML: plan.py reads these files so


CHECKS = pl.jobs_of(load(".gitlab/checks.yml"))
REPLAY = load(".gitlab/replay.yml")
UI = "apps/issue-radar-ee/ui/issue-radar-ee/ConnectPanel.tsx"


def none_selected(job, out):
    return "none", "SELECT none"


def some_selected(job, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write("tests/test_x.py::test_a\n")
    return out, "SELECT 1"


def runs(plan):
    return sorted(n for n, p in plan.items() if p["run"])


def test_the_checks_file_holds_the_factory_s_checks_for_the_default_branch_only():
    assert sorted(CHECKS) == ["ee-backend", "ee-backend-core", "ee-install", "ee-ui", "ee-ui-dist", "test"]
    templates = pl.templates_of(load(".gitlab/checks.yml"))
    for name, job in CHECKS.items():
        rules = job["rules"]
        if name == "ee-backend-core":
            # #189: only the plan creates it; ee-backend-cores runs its script on the default branch.
            assert rules == [{"when": "never"}]
        else:
            assert rules[-1] == {"if": "$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"}, name
        assert "merge_request_event" not in json.dumps(rules), name
        # No job skips itself any more: the plan leaves it out.
        # GitLab takes only strings in a script: `- echo "a: b"` is a mapping and no pipeline is made.
        assert all(isinstance(s, str) for s in job.get("script") or []), name
        text = json.dumps(job.get("script") or templates[job["extends"]]["script"])
        assert "FACTORY-SKIPPED" not in text and "changes nothing in" not in text, name
        assert "no test of this job reads" not in text and "no backend test reads" not in text, name
    # The ids file is relative to the project folder; ee-backend's run-tests.sh reads it elsewhere.
    for name in ("test", "ee-backend"):
        assert 'SELECTED="$CI_PROJECT_DIR/$SELECTED"' in "\n".join(CHECKS[name]["script"]), name
    # ee-ui's own selection reads the diff from the base, which a shallow checkout lacks.
    ui = "\n".join(CHECKS["ee-ui"]["script"])
    assert -1 < ui.find('git fetch -q --depth=1 origin "${CI_MERGE_REQUEST_DIFF_BASE_SHA:-}"') < ui.find("ui_select.py select")
    ci = load_ci()
    for name in ("factory-plan", "checks"):
        assert ci[name]["rules"][-1] == {"if": '$CI_PIPELINE_SOURCE == "merge_request_event"'}, name
    assert ci["checks"]["trigger"] == {"include": [{"artifact": "plan/child.yml", "job": "factory-plan"}],
                                       "strategy": "depend"}
    assert {"local": ".gitlab/checks.yml"} in ci["include"]
    assert ci["checks"]["interruptible"] and ci["replay"]["interruptible"]
    assert ci["replay"]["trigger"]["include"] == [{"artifact": "plan-replay/replay.yml", "job": "factory-replay-plan"}]
    assert ci["factory-replay-plan"]["needs"] == ["factory-tier"]
    assert not set(CHECKS) & set(ci)


def load_ci() -> dict:
    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!reference", lambda loader, node: loader.construct_sequence(node))
    with open(os.path.join(ROOT, ".gitlab-ci.yml"), encoding="utf-8") as fh:
        return yaml.load(fh, Loader=Loader)  # noqa: S506 -- a SafeLoader subclass


def test_a_docs_change_needs_no_check_and_the_child_says_so(tmp_path):
    plan = pl.decide(CHECKS, ["docs/guide.md"], select=none_selected, out_dir=str(tmp_path))
    assert runs(plan) == []
    assert plan["ee-ui"]["why"] == "changes nothing in ee-ui's area"
    assert plan["test"]["why"] == "no test of test reads what the merge request changes"
    child = pl.child(CHECKS, plan, {"CI_MERGE_REQUEST_IID": "9"})
    assert set(child) == {"variables", "default", pl.EMPTY_JOB}
    assert child[pl.EMPTY_JOB]["rules"] == [{"when": "on_success"}]
    assert any("ee-ui: not needed" in line for line in child[pl.EMPTY_JOB]["script"])


def test_a_ui_change_runs_ee_ui_and_the_selected_tests_only(tmp_path):
    plan = pl.decide(CHECKS, [UI], select=some_selected, out_dir=str(tmp_path))
    assert runs(plan) == ["ee-ui", "ee-ui-dist", "test"]   # ee-backend: the UI is outside its area
    env = {"CI_PIPELINE_ID": "4242", "CI_MERGE_REQUEST_IID": "9", "CI_MERGE_REQUEST_LABELS": "a,$b",
           "CI_MERGE_REQUEST_DIFF_BASE_SHA": "f" * 40}
    child = pl.child(CHECKS, plan, env)
    assert sorted(k for k in child if k not in ("variables", "default")) == ["ee-ui", "ee-ui-dist", "test"]
    # Every job runs in the child (one without rules is not created there) and reads the merge
    # request as on its own pipeline; nothing is expanded.
    assert all(child[n]["rules"] == [{"when": "on_success"}] for n in ("ee-ui", "test"))
    v = child["variables"]
    assert child["default"] == {"interruptible": True}   # a new push cancels the child's jobs too
    assert v["CI_PIPELINE_SOURCE"] == {"value": "merge_request_event", "expand": False}
    assert v["CI_MERGE_REQUEST_LABELS"] == {"value": "a,$b", "expand": False}
    assert v["PLAN_RUNS"]["value"] == "test,ee-ui,ee-ui-dist"
    # The selected ids come from factory-plan's artifact in the parent pipeline.
    assert child["test"]["variables"]["PLAN_SELECTED"] == str(tmp_path / "selected-test.txt")
    assert child["test"]["needs"] == [{"pipeline": "4242", "job": "factory-plan", "artifacts": True}]
    assert child["ee-ui"]["variables"]["PLAN_SELECTED"] == "all" and "needs" not in child["ee-ui"]


@pytest.mark.parametrize("paths", [None, [".gitlab-ci.yml"], [".gitlab/checks.yml"], [".gitlab/replay.yml"],
                                   [".gitlab/test-select/plan.py"], [".gitlab/ee-ui/trusted.py"],
                                   ["factory/requirements-ci.txt"]])
def test_unread_paths_or_a_ci_change_run_every_check_in_full(paths, tmp_path):
    plan = pl.decide(CHECKS, paths, select=none_selected, out_dir=str(tmp_path))
    assert runs(plan) == sorted(CHECKS) and {p["selected"] for p in plan.values()} == {"all"}


def test_the_backend_runs_for_a_path_outside_its_exclusions(tmp_path):
    plan = pl.decide(CHECKS, ["apps/issue-radar-ee/src/x.py"], select=some_selected, out_dir=str(tmp_path))
    # #775: the radar's code is read by the installer tests, not run: no test file reads this one.
    assert plan["ee-backend"]["run"] and not plan["ee-install"]["run"] and not plan["ee-ui"]["run"]
    assert plan["ee-install"]["files"] == {"apps/issue-radar-ee/src/x.py": "no test file names it or a folder it is in"}


T5 = {"FACTORY_CHECKS": "test,factory-replay", "FACTORY_IN_SCOPE": "1", "FACTORY_TIER": "T5"}


def test_the_replay_runs_triage_and_review_only_with_something_to_replay():
    jobs = pl.jobs_of(REPLAY)
    assert sorted(jobs) == ["factory-replay", "factory-replay-merger", "factory-replay-review", "factory-replay-triage"]
    files = {"HEAD": {pl.TRIAGE_PROMPT: "p", "factory.yml": "tiers: {T1: {label: a, triage: x}}\nchecks: {}\n"},
             "B": {pl.TRIAGE_PROMPT: "p", "factory.yml": "tiers: {T1: {label: a, triage: x}}\n"}}
    read = lambda ref, path: files[ref].get(path)  # noqa: E731
    plan = first = pl.replay_plan(jobs, "B", read=read, same_tree=lambda p: True, env=T5)
    # Another key of factory.yml is no triage text: as tools/factory_replay.py finds at run time.
    assert runs(plan) == ["factory-replay", "factory-replay-merger"]
    files["HEAD"]["factory.yml"] = "tiers: {T1: {label: a, triage: y}}\n"
    plan = pl.replay_plan(jobs, "B", read=read, same_tree=lambda p: p != pl.REVIEW_PROMPTS, env=T5)
    assert runs(plan) == sorted(jobs)
    assert runs(pl.replay_plan(jobs, None, read=read, env=T5)) == sorted(jobs)
    # A change to the CI runs every part, so a broken replay job does not merge unexercised.
    files["HEAD"]["factory.yml"] = files["B"]["factory.yml"]
    assert runs(pl.replay_plan(jobs, "B", read=read, same_tree=lambda p: True, paths=[".gitlab/replay.yml"],
                               env=T5)) == sorted(jobs)
    child = pl.child(jobs, first, {}, pl.templates_of(REPLAY))
    # The hidden jobs come along for `extends`; the script anchor's text block is no job.
    assert ".replay-base" in child and ".factory-replay-model" in child and ".factory-replay-src" not in child
    assert "factory-replay-triage" not in child and child["variables"]["PLAN_RUNS"]["value"] == \
        "factory-replay-merger,factory-replay"


@pytest.mark.parametrize("env, why", [({"FACTORY_CHECKS": "test,ai-review", "FACTORY_TIER": "T2"},
                                       "factory-replay is not a check of T2"),
                                      ({"FACTORY_IN_SCOPE": "0"}, "out of the factory's scope")])
def test_no_replay_part_runs_where_the_tier_does_not_need_it(env, why):
    jobs = pl.jobs_of(REPLAY)
    plan = pl.replay_plan(jobs, "B", read=lambda r, p: "x", same_tree=lambda p: False, paths=[".gitlab-ci.yml"], env=env)
    assert runs(plan) == [] and {p["why"] for p in plan.values()} == {why}
    child = pl.child(jobs, plan, {}, pl.templates_of(REPLAY))
    assert [k for k in child if not k.startswith(".")] == ["variables", "default", pl.EMPTY_JOB]


def test_main_writes_the_child_and_a_relative_ids_file_the_job_resolves(tmp_path, monkeypatch):
    import shutil
    import subprocess

    shutil.copytree(os.path.join(ROOT, ".gitlab"), tmp_path / ".gitlab")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pl, "changed_paths", lambda env: ["factory/core.py"])
    monkeypatch.setattr(pl, "run_selection", some_selected)
    env = {"CI_COMMIT_SHA": HEAD, "CI_PIPELINE_ID": "7"}
    assert pl.main(["checks", "--out", "plan"], env=env) == 0
    child = json.loads((tmp_path / "plan" / "child.yml").read_text())
    got = json.loads((tmp_path / "plan" / "plan.json").read_text())
    assert got["head"] == HEAD and got["checks"]["test"]["run"] and not got["checks"]["ee-ui"]["run"]
    assert child["test"]["variables"]["PLAN_SELECTED"] == "plan/selected-test.txt"
    # The job's own lines turn it into a path under the project folder; `all` stays `all`.
    snippet = next(line for line in CHECKS["ee-backend"]["script"] if "PLAN_SELECTED" in line)
    for given, want in (("plan/a.txt", "/x/plan/a.txt"), ("all", "all"), ("/abs/a.txt", "/abs/a.txt")):
        r = subprocess.run(["bash", "-c", snippet], capture_output=True, text=True,
                           env={"PATH": os.environ["PATH"], "CI_PROJECT_DIR": "/x", "PLAN_SELECTED": given})
        assert r.stdout.strip() == f"selected: {want}", (given, r.stdout, r.stderr)


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_the_plan_reads_triage_texts_as_the_replay_tool_does():
    spec = importlib.util.spec_from_file_location("fr", os.path.join(ROOT, "tools", "factory_replay.py"))
    fr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fr)
    prompt = open(os.path.join(ROOT, pl.TRIAGE_PROMPT), encoding="utf-8").read()
    rules = open(os.path.join(ROOT, "factory.yml"), encoding="utf-8").read()
    assert pl.triage_texts(prompt, rules) == fr.triage_texts(prompt, rules)


# ---------------------------------------------------------------- the merger


def planned(s: Scn, child_jobs, plan, plan_head=HEAD, bridge_child=True):
    """The scenario's pipeline 50 with factory-plan, and a `checks` child pipeline 80."""
    forge, fake = build("gitlab", s)
    p = "/projects/grp/app"
    fake.routes[("GET", f"{p}/pipelines/50/jobs")].append(
        {"id": 140, "name": "factory-plan", "status": "success", "allow_failure": False, "created_at": s.started})
    fake.routes[("GET", f"{p}/pipelines/50/bridges")] = [
        {"id": 141, "name": "checks", "status": "success" if bridge_child else "failed", "created_at": s.started,
         "downstream_pipeline": {"id": 80, "status": "success"} if bridge_child else None}]
    fake.routes[("GET", f"{p}/pipelines/80/jobs")] = [
        {"id": 150 + i, "name": n, "status": st, "allow_failure": False, "created_at": s.started}
        for i, (n, st) in enumerate(child_jobs)]
    fake.routes[("GET", f"{p}/jobs/140/artifacts/plan/plan.json")] = json.dumps(
        {"head": plan_head, "checks": plan}).encode()
    return forge, fake


T2 = Scn(checks=[("ai-review-m-one", "success"), ("ai-review-m-two", "success")],
         issues={1: {"events": [("2026-01-01", "add", "tier::2", "crew")], "open": True}},
         approvers=[("alice", None)])


def test_a_check_the_plan_left_out_passes_and_a_planned_one_must_be_green():
    plan = {"check": {"run": True}, "e2e": {"run": False, "why": "not in its area"}}
    forge, fake = planned(T2, [("check", "success")], plan)
    out = merger.merge_pass(forge)
    assert merged(fake), out
    forge, fake = planned(T2, [("check", "failed")], plan)
    out = merger.merge_pass(forge)
    assert not merged(fake) and "check=failed" in json.dumps(out)


def test_without_a_plan_trigger_jobs_are_not_read():
    # A repository that does not plan keeps the old reading: a manual trigger job without a child
    # pipeline, or a failed one, is not a check (gpt review of !139).
    forge, fake = build("gitlab", Scn())
    fake.routes[("GET", "/projects/grp/app/pipelines/50/bridges")] = [
        {"id": 141, "name": "deploy", "status": "manual", "downstream_pipeline": None},
        {"id": 142, "name": "docs", "status": "failed", "downstream_pipeline": None}]
    out = merger.merge_pass(forge)
    assert merged(fake), out
    assert not any(c[1].endswith("/bridges") for c in fake.calls)


def test_with_a_plan_a_manual_trigger_job_is_not_a_failure():
    plan = {"check": {"run": True}, "e2e": {"run": False}}
    forge, fake = planned(T2, [("check", "success")], plan)
    fake.routes[("GET", "/projects/grp/app/pipelines/50/bridges")].append(
        {"id": 143, "name": "deploy", "status": "manual", "downstream_pipeline": None})
    out = merger.merge_pass(forge)
    assert merged(fake), out


def test_the_plan_cannot_leave_out_a_factory_check():
    s = Scn(checks=[("ai-review-m-one", "success"), ("check", "success")])
    forge, fake = planned(s, [], {"ai-review-m-two": {"run": False}})
    out = merger.merge_pass(forge)
    assert not merged(fake) and "the plan cannot leave out a factory check" in json.dumps(out)


def reason(out) -> str:
    return json.dumps(out)


@pytest.mark.parametrize("case, expect", [
    ("plan for another head", "required check did not run: e2e"),
    ("plan not listing e2e", "required check did not run: e2e"),
    ("malformed plan", "required check did not run: e2e"),
    ("no child pipeline", "trigger checks=failed"),
    ("trigger skipped", "required check did not run: check"),
])
def test_each_way_a_left_out_check_is_not_taken(case, expect):
    plan = {"check": {"run": True}, "e2e": {"run": False}}
    forge, fake = planned(T2, [("check", "success")], plan,
                          plan_head="0" * 40 if case == "plan for another head" else HEAD,
                          bridge_child=case not in ("no child pipeline", "trigger skipped"))
    p = "/projects/grp/app"
    if case == "trigger skipped":
        fake.routes[("GET", f"{p}/pipelines/50/bridges")][0]["status"] = "skipped"
    if case == "plan not listing e2e":
        fake.routes[("GET", f"{p}/jobs/140/artifacts/plan/plan.json")] = json.dumps(
            {"head": HEAD, "checks": {"check": {"run": True}}}).encode()
    if case == "malformed plan":
        fake.routes[("GET", f"{p}/jobs/140/artifacts/plan/plan.json")] = b"not json"
    out = merger.merge_pass(forge)
    assert not merged(fake) and expect in reason(out), (case, out)


def test_a_failed_plan_job_blocks_and_a_running_child_waits():
    plan = {"check": {"run": True}, "e2e": {"run": False}}
    forge, fake = planned(T2, [("check", "success")], plan)
    p = "/projects/grp/app"
    fake.routes[("GET", f"{p}/pipelines/50/jobs")][-1]["status"] = "failed"
    out = merger.merge_pass(forge)
    assert not merged(fake) and "factory-plan=failed" in reason(out)
    forge, fake = planned(T2, [("check", "running")], plan)
    fake.routes[("GET", f"{p}/pipelines/50/bridges")][0]["downstream_pipeline"]["status"] = "running"
    out = merger.merge_pass(forge)
    assert not merged(fake) and not out["refused"], out   # waits, refuses nothing


def test_a_review_jobs_earlier_attempt_in_a_child_pipeline_is_read():
    # The review of !143 (#100): a planned pipeline runs a review in its child pipeline; a retry
    # there leaves the first attempt out of `include_retried=false`, and the second infra
    # failure is found only among the child's earlier attempts.
    forge, fake = planned(T2, [("ai-review-m-one", "failed")], {"check": {"run": True}})
    p = "/projects/grp/app"
    fake.routes[("GET", f"{p}/pipelines/80/jobs")] = [
        {"id": 150, "name": "ai-review-m-one", "status": "failed", "allow_failure": False,
         "created_at": T2.started, "retried": True},
        {"id": 151, "name": "ai-review-m-one", "status": "failed", "allow_failure": False,
         "created_at": T2.started}]
    mr = forge.get_mr(T2.number)
    newest = next(c for c in forge.checks(mr) if c.id == 151)  # the child's newest attempt; 150 is left out
    assert 150 not in {c.id for c in forge.checks(mr)}
    # The other runs of the same name come too (here the parent's green one); check_mr counts the failed ones.
    assert [c.id for c in forge.earlier_attempts(mr, newest) if c.status == "failed"] == [150]


class _Tagged(yaml.SafeLoader):
    pass


_Tagged.add_multi_constructor("!", lambda loader, suffix, node: None)


def _ci(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_Tagged)


def _needs(job):
    return [n if isinstance(n, str) else n.get("job") for n in job.get("needs") or []]


def test_a_failed_tier_job_holds_back_the_checks_the_reviews_and_the_docs_gate():
    """#5: factory-tier fails when a required screenshot is missing; nothing that costs runs then."""
    assert "factory-tier" in _needs(_ci(".gitlab-ci.yml")["factory-plan"])  # and `checks` needs factory-plan
    for path in (".factory/ci.gitlab.yml", "templates/ci.gitlab.yml"):
        ci = _ci(path)
        held = [name for name, job in ci.items() if isinstance(job, dict) and not name.startswith(".")
                and name != "factory-tier" and ("factory-tier" in _needs(job) or job.get("extends") == ".factory-ai-review")]
        assert {"factory-docs"} <= set(held), path
        assert "factory-tier" in _needs(ci[".factory-ai-review"]), path


# #221: a merge request's selection comes from the default branch's test map; a branch behind
# it can lack a selected test, and pytest then collects nothing (exit 4, or 5 with pytest 9 and
# the core's plugins, where one missing id empties the whole selection). The job says so in one
# line and runs its suite in full, instead of a red job with no failing test.
_STUB = """#!/bin/sh
echo "$*" >> "$STUB_LOG"
for a in "$@"; do case "$a" in {full}) exit 0 ;; esac; done
exit {code}
"""


def _stub(path, full, code):
    path.write_text(_STUB.format(full=full, code=code))
    path.chmod(0o755)


@pytest.mark.parametrize("code", [4, 5])
def test_ee_backend_runs_in_full_when_the_selected_tests_are_not_on_the_head(tmp_path, code):
    core = tmp_path / "core"
    (core / ".venv" / "bin").mkdir(parents=True)
    _stub(core / ".venv" / "bin" / "python", "test/eefork", code)
    ids = tmp_path / "ids.txt"
    ids.write_text("test/eefork/test_only_on_the_default_branch.py::test_new\n")
    log = tmp_path / "calls.log"
    env = {**os.environ, "EE_TEST_IDS": str(ids), "EE_SKIP_INSTALL_TESTS": "1", "STUB_LOG": str(log),
           "KIROCREW_SCRATCH": str(tmp_path / "scratch")}
    r = subprocess.run(["bash", os.path.join(ROOT, "apps/issue-radar-ee/run-tests.sh"), str(core)],
                       capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "the selected tests are not all on this head" in r.stdout and "behind the default branch" in r.stdout
    calls = log.read_text().splitlines()
    assert len(calls) == 2 and "test_only_on_the_default_branch.py::test_new" in calls[0]
    assert calls[1].split()[-1] == "test/eefork"


@pytest.mark.parametrize("code", [4, 5])
def test_the_test_job_runs_in_full_when_the_selected_tests_are_not_on_the_head(tmp_path, code):
    script = load(".gitlab/checks.yml")["test"]["script"]
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _stub(bindir / "python3", "tests", code)
    ids = tmp_path / "selected-test.txt"
    ids.write_text("tests/test_only_on_the_default_branch.py::test_new\n")
    log = tmp_path / "calls.log"
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "PLAN_SELECTED": str(ids),
           "STUB_LOG": str(log), "CI_PROJECT_DIR": str(tmp_path)}
    # Without the installs (#622: the hashed list, then requirements-dev.txt): python3 is a stub.
    run = [s for s in script if not s.startswith("python3 -I -m pip install")]
    assert len(run) == len(script) - 2
    r = subprocess.run(["bash", "-eo", "pipefail", "-c", "\n".join(run)], capture_output=True,
                       text=True, env=env, cwd=tmp_path, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "the selected tests are not all on this head" in r.stdout
    calls = log.read_text().splitlines()
    assert "test_only_on_the_default_branch.py::test_new" in calls[0] and calls[1].endswith("tests apps/factory-costs/tests")


# #416: the [Darwin] half of ee-install on a merge request.
INSTALL = "apps/issue-radar-ee/install.sh"
SH = """#!/usr/bin/env bash
fy_plain() {
  echo one
  echo two
}

fy_service_on() {
  case "$(fy_system)" in
    launchd) launchctl print x ;;
    systemd) echo on ;;
  esac
}
"""


def _reach(text, old=(), new=()):
    """An os_reach that reads *text* on both sides and the given changed lines."""
    return lambda spec, paths: pl.os_reach(spec, paths, "B", read=lambda ref, p: text,
                                           diff=lambda base, p: (list(old), list(new)))


def test_ee_install_runs_linux_only_when_no_changed_line_is_near_an_os_branch(tmp_path):
    plan = pl.decide(CHECKS, [INSTALL], select=none_selected, out_dir=str(tmp_path), reach=_reach(SH, new=[3]))
    p = plan["ee-install"]
    assert p["run"] and p["systems"] == "Linux"
    assert p["why"] == f"changes {INSTALL}: every test; [Darwin] variants: not needed, no changed line of code is near an OS branch"
    child = pl.child(CHECKS, plan, {})
    assert child["ee-install"]["variables"]["IR_EE_TEST_SYSTEMS"] == "Linux"
    # Nothing in the job sets it (the fixture's side: tests/install/test_factory.py,
    # test_the_systems_come_from_ir_ee_test_systems).
    assert not any("IR_EE_TEST_SYSTEMS=" in line for line in CHECKS["ee-install"]["script"])


@pytest.mark.parametrize("old,new,want", [((), [9], f"{INSTALL}:9 (head) is near `fy_system`"),
                                          ([10], (), f"{INSTALL}:10 (base) is near `fy_system`")])
def test_ee_install_keeps_darwin_for_a_change_in_a_function_that_branches_on_the_os(tmp_path, old, new, want):
    plan = pl.decide(CHECKS, [INSTALL], select=none_selected, out_dir=str(tmp_path), reach=_reach(SH, old, new))
    p = plan["ee-install"]
    assert p["systems"] == "Darwin,Linux" and p["why"].endswith(f"[Darwin] variants: run, {want}")
    assert "IR_EE_TEST_SYSTEMS" not in pl.child(CHECKS, plan, {})["ee-install"]["variables"]


@pytest.mark.parametrize("paths,systems", [
    (["apps/issue-radar-ee/tests/install/test_factory.py"], "Darwin,Linux"),   # the tests themselves
    (["apps/issue-radar-ee/docs/modules/packaging.md"], "Linux"),               # no code: no OS branch
    (["apps/issue-radar-ee/CORE"], "Linux"),
    ([".gitlab-ci.yml"], "Darwin,Linux"),                                       # the CI: every test
    (None, "Darwin,Linux"),
])
def test_ee_install_darwin_by_what_changes(tmp_path, paths, systems):
    plan = pl.decide(CHECKS, paths, select=none_selected, out_dir=str(tmp_path), reach=_reach("launchctl\n", new=[1]))
    assert plan["ee-install"]["systems"] == systems
    # Only ee-install has OS_MARKERS.
    assert all("systems" not in plan[n] for n in CHECKS if n != "ee-install")


def test_without_the_base_every_variant_runs(tmp_path):
    keep, why = pl.os_reach(CHECKS["ee-install"], [INSTALL], None)
    assert keep and why == "the merge request's base cannot be read"
    keep, why = pl.os_reach(CHECKS["ee-install"], [INSTALL], "B", diff=lambda b, p: None)
    assert keep and why == f"the diff of {INSTALL} cannot be read"


def test_around_reads_the_function_or_the_lines_near_a_top_level_line():
    sh = SH.split("\n")
    assert pl.around(sh, 3, "x.sh").startswith("fy_plain() {") and "launchctl" not in pl.around(sh, 3, "x.sh")
    assert "launchctl" in pl.around(sh, 8, "x.sh")
    top = ["x=1"] * 50 + ["uname -s"] + ["y=2"] * 50
    assert "uname" in pl.around(top, 40, "x.sh") and "uname" not in pl.around(top, 20, "x.sh")
    py = ["import os", "", "def a():", "    return 1", "", "", "def b():", "    return sys.platform"]
    assert "sys.platform" not in pl.around(py, 4, "x.py") and "sys.platform" in pl.around(py, 8, "x.py")
    # A top-level line right after a def is read with its neighbours, not as that def.
    after = ["def a():", "    return 1", "X = 1"] + ["y = 2"] * 5 + ["Z = sys.platform"]
    assert "sys.platform" in pl.around(after, 3, "x.py")


def test_changed_lines_reads_both_sides_of_the_diff(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                                    capture_output=True)
    git("init", "-q")
    (tmp_path / "f.sh").write_text("a\nb\nc\nd\n")
    git("add", ".")
    git("commit", "-qm", "base")
    base = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (tmp_path / "f.sh").write_text("a\nB\nc\nd\ne\n")
    git("commit", "-qam", "head")
    assert pl.changed_lines(base, "f.sh") == ([2], [2, 5])
    assert pl.changed_lines("no-such-ref", "f.sh") is None


# #709: ee-install selects its test files by the changed files, and runs the whole set in parts.
_pspec = importlib.util.spec_from_file_location("parts", os.path.join(ROOT, ".gitlab", "test-select", "parts.py"))
parts = importlib.util.module_from_spec(_pspec)
_pspec.loader.exec_module(parts)
EE = "apps/issue-radar-ee"


def test_a_change_of_one_shipped_document_runs_the_two_test_files_that_read_its_folder(tmp_path):
    doc = f"{EE}/docs/modules/identities.md"
    plan = pl.decide(CHECKS, [doc], select=none_selected, out_dir=str(tmp_path), reach=lambda spec, ps: (False, "x"))
    p = plan["ee-install"]
    want = ["tests/install/test_no_internal_refs.py", "tests/install/test_rules_probe.py"]
    assert p["run"] and p["selected"] == str(tmp_path / "selected-ee-install.txt")
    assert open(p["selected"]).read().split() == want
    assert p["files"] == {doc: "named by test_no_internal_refs.py, test_rules_probe.py"}
    assert p["why"].startswith(f"changes {doc}: 2 test files (" + ", ".join(want) + ")")
    child = pl.child(CHECKS, plan, {"CI_PIPELINE_ID": "7"})
    # A part of the set runs as one job, with factory-plan's file.
    assert "parallel" not in child["ee-install"] and CHECKS["ee-install"]["parallel"] > 1
    assert child["ee-install"]["needs"] == [{"pipeline": "7", "job": "factory-plan", "artifacts": True}]


@pytest.mark.parametrize("path,why", [
    (f"{EE}/install.sh", "code the tests run as a process: every test"),
    (f"{EE}/app/issue-radar-ee/app.json", "code the tests run as a process: every test"),   # #775: still
    (f"{EE}/tools/build-ui.sh", "code the tests run as a process: every test"),
    ("ee.lock", "code the tests run as a process: every test"),
    (f"{EE}/tests/install/conftest.py", "a file of the tests that is not a test file: every test"),
])
def test_a_change_of_code_in_the_zone_or_of_a_test_helper_runs_every_test_in_parts(tmp_path, path, why):
    plan = pl.decide(CHECKS, [path], select=some_selected, out_dir=str(tmp_path), reach=lambda spec, ps: (False, "x"))
    p = plan["ee-install"]
    assert p["run"] and p["selected"] == "all" and p["files"] == {path: why}
    child = pl.child(CHECKS, plan, {})
    assert child["ee-install"]["parallel"] == CHECKS["ee-install"]["parallel"]
    # Small runners: no size:large tag on the parts.
    assert "size:large" not in json.dumps(child["ee-install"].get("tags") or [])


def test_a_changed_test_file_runs_itself_and_an_unnamed_document_needs_no_job(tmp_path):
    test = f"{EE}/tests/install/test_app.py"
    plan = pl.decide(CHECKS, [test], select=none_selected, out_dir=str(tmp_path), reach=lambda spec, ps: (True, "x"))
    assert open(plan["ee-install"]["selected"]).read().split() == ["tests/install/test_app.py"]
    assert plan["ee-install"]["files"] == {test: "a test file: runs itself"}
    lone = f"{EE}/docs/modules/no-test-names-this-709.md"
    sel, files = pl.install_select(CHECKS["ee-install"], [lone], ROOT)
    assert sel == ["tests/install/test_no_internal_refs.py", "tests/install/test_rules_probe.py"]   # its folder
    nobody = f"{EE}/testenv/no-such-folder-709/notes-709.txt"
    plan = pl.decide(CHECKS, [nobody], select=none_selected, out_dir=str(tmp_path), reach=lambda spec, ps: (False, "x"))
    assert not plan["ee-install"]["run"] and plan["ee-install"]["files"] == {nobody: "no test file names it or a folder it is in"}
    assert plan["ee-install"]["why"] == "no test of ee-install names what the merge request changes"
    assert pl._names('ROOT / "testenv" / "trial" / "x.py"', "testenv/trial/check.sh")
    assert not pl._names('ROOT / "docs"', "docs/modules/a.md")   # a top folder alone names half the app
    assert pl._names("see INSTALL.md", "INSTALL.md")



# #775: the radar's code and the built UI are read by a few tests of tests/install, not run by them.
BACKEND = f"{EE}/src/kirocrew_ee/issue_radar/backend"
DIST = f"{EE}/app/issue-radar-ee/ui/dist"


@pytest.mark.parametrize("path,want,why", [
    (f"{BACKEND}/crew_store.py", ["test_no_internal_refs.py"],
     "read, not run, by its tests; reads src/kirocrew_ee: test_no_internal_refs.py"),
    (f"{BACKEND}/ee_release.py", ["test_no_internal_refs.py", "test_trial_U.py"],
     "read, not run, by its tests; names it: test_trial_U.py; reads src/kirocrew_ee: test_no_internal_refs.py"),
    (f"{BACKEND}/ee_shim.py", ["test_factory_shims.py", "test_no_internal_refs.py"],
     "read, not run, by its tests; names it: test_factory_shims.py; reads src/kirocrew_ee: test_no_internal_refs.py"),
    (f"{DIST}/index.mjs", ["test_build_ui.py", "test_no_internal_refs.py"],
     "read, not run, by its tests; reads app/issue-radar-ee/ui/dist: test_build_ui.py, test_no_internal_refs.py"),
])
def test_775_the_radars_code_and_the_built_ui_run_only_the_test_files_that_read_them(tmp_path, path, want, why):
    plan = pl.decide(CHECKS, [path], select=none_selected, out_dir=str(tmp_path), reach=lambda spec, ps: (False, "x"))
    p = plan["ee-install"]
    assert p["run"] and open(p["selected"]).read().split() == [f"tests/install/{f}" for f in want]
    assert p["files"] == {path: why}
    assert "test_factory.py" not in json.dumps(p)
    child = pl.child(CHECKS, plan, {"CI_PIPELINE_ID": "7"})
    assert "parallel" not in child["ee-install"]   # one job, no parts


def test_775_the_installer_and_the_rest_of_the_app_folder_still_run_every_test_in_parts(tmp_path):
    for path in (f"{EE}/install.sh", f"{EE}/app/issue-radar-ee/app.json", f"{EE}/app/issue-radar-ee/backend/main.py"):
        plan = pl.decide(CHECKS, [path], select=none_selected, out_dir=str(tmp_path), reach=lambda spec, ps: (False, "x"))
        assert plan["ee-install"]["selected"] == "all", path
        assert pl.child(CHECKS, plan, {})["ee-install"]["parallel"] == CHECKS["ee-install"]["parallel"]
    # A test file that names another file of the folder, or only a folder above it, is not run for it.
    assert not pl._names_file('EE / "src" / "kirocrew_ee" / "issue_radar" / "backend" / "ee_shim.py"',
                              "src/kirocrew_ee/issue_radar/backend/crew_store.py")
    assert not pl._names_tree('EE / "src" / "kirocrew_ee" / "issue_radar" / "backend" / "ee_shim.py"', "src/kirocrew_ee")
    assert pl._names_tree('REPO / "src" / "kirocrew_ee"', "src/kirocrew_ee")


#: Each test file of tests/install whose source builds a path into the real radar code or the real
#: built UI, with a changed file that picks it (#775). A new one must be added here.
READERS = {
    "test_no_internal_refs.py": f"{BACKEND}/crew_store.py",
    "test_trial_U.py": f"{BACKEND}/ee_release.py",
    "test_factory_shims.py": f"{BACKEND}/ee_shim.py",
    "test_build_ui.py": f"{DIST}/index.mjs",
}
#: Files that name such a path in a stand-in tree they build themselves, never the real one.
STAND_INS = {
    "test_build_release.py": "writes app/issue-radar-ee/ui/dist/<file> into the release build's input it makes",
}


def test_775_every_test_file_that_reads_the_real_trees_is_listed_with_the_file_that_picks_it():
    tests = os.path.join(ROOT, EE, "tests", "install")
    trees = CHECKS["ee-install"]["variables"]["INSTALL_READ"].split()
    found = set()
    for name in sorted(os.listdir(tests)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(tests, name), encoding="utf-8") as fh:
            src = pl._JOIN.sub("/", fh.read())
        if any(re.search(r"(?<![\w.-])" + re.escape(t) + r"(?![\w.-])", src) for t in trees):
            found.add(name)
    assert found == set(READERS) | set(STAND_INS), sorted(found ^ (set(READERS) | set(STAND_INS)))
    for name, changed in READERS.items():
        sel, files = pl.install_select(CHECKS["ee-install"], [changed], ROOT)
        assert f"tests/install/{name}" in sel, (name, files)
        assert "tests/install/test_factory.py" not in sel

def test_the_label_tests_full_runs_every_test(tmp_path):
    plan = pl.decide(CHECKS, [f"{EE}/docs/modules/identities.md"], select=none_selected, out_dir=str(tmp_path),
                     reach=lambda spec, ps: (False, "x"), labels="factory,tests::full")
    assert plan["ee-install"]["selected"] == "all" and plan["ee-install"]["why"].startswith("the label tests::full: every test")


def test_the_parts_together_run_exactly_the_tests_one_pytest_collects():
    r = subprocess.run([os.sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests/install"],
                       cwd=os.path.join(ROOT, EE), capture_output=True, text=True, timeout=600)
    ids = parts.collected(r.stdout)
    assert r.returncode == 0 and len(ids) > 100, r.stdout[-2000:] + r.stderr[-2000:]
    total = CHECKS["ee-install"]["parallel"]
    got = [parts.part(ids, k, total) for k in range(1, total + 1)]
    assert sorted(i for g in got for i in g) == sorted(ids)              # each id in exactly one part
    assert max(map(len, got)) - min(map(len, got)) <= 1                   # equal shares
    assert got == [parts.part(list(reversed(ids)), k, total) for k in range(1, total + 1)]   # the same every run
    # The installing tests of one file are spread over the parts.
    factory = [i for i in ids if i.startswith("tests/install/test_factory.py::")]
    assert all(any(i in g for i in factory) for g in got)
    with pytest.raises(ValueError):
        parts.part(ids, 0, total)


def test_the_merger_reads_the_parts_as_one_check_that_is_green_only_when_every_part_is():
    """The scenario's factory.yml names the check `check`; its job runs in four parts."""
    plan = {"check": {"run": True}, "e2e": {"run": False, "why": "not in its area"}}
    four = [f"check {k}/4" for k in range(1, 5)]
    forge, fake = planned(T2, [(n, "success") for n in four], plan)
    out = merger.merge_pass(forge)
    assert merged(fake), out
    forge, fake = planned(T2, [(n, "failed" if n == "check 3/4" else "success") for n in four], plan)
    out = merger.merge_pass(forge)
    assert not merged(fake) and "check=failed" in json.dumps(out)
    forge, fake = planned(T2, [(n, "running" if n == "check 2/4" else "success") for n in four], plan)
    out = merger.merge_pass(forge)
    assert not merged(fake), out
    # A part that is not there yet keeps the check pending.
    forge, fake = planned(T2, [(n, "success") for n in four[:3]], plan)
    out = merger.merge_pass(forge)
    assert not merged(fake), out


def _gh(runs):
    """A GitHub pull request of tier 2 whose check `check` runs as the matrix runs *runs*."""
    s = Scn(checks=[*runs, ("e2e", "success"), ("ai-review-m-one", "success"), ("ai-review-m-two", "success")],
            issues={1: {"events": [("2026-01-01", "add", "tier::2", "crew")], "open": True}},
            approvers=[("alice", None)])
    return build("github", s)


@pytest.mark.parametrize("names", [["check (1)", "check (2)", "check (3)"],
                                   ["check (1, linux)", "check (2, linux)", "check (1, macos)"]])
def test_the_merger_reads_a_github_matrix_job_as_one_check(names):
    """#709, the owner's B: GitHub names a matrix job's runs `<job> (<k>)` or `<job> (<k>, ...)`. Covered by
    these tests only: no repository of ours runs such a job yet."""
    forge, fake = _gh([(n, "success") for n in names])
    out = merger.merge_pass(forge)
    assert merged(fake), out
    forge, fake = _gh([(n, "failed" if n == names[1] else "success") for n in names])
    out = merger.merge_pass(forge)
    assert not merged(fake) and "check=failed" in json.dumps(out)
    forge, fake = _gh([(n, "pending" if n == names[2] else "success") for n in names])
    out = merger.merge_pass(forge)
    assert not merged(fake), out


def test_a_github_check_whose_own_name_ends_in_brackets_still_matches():
    """The runs stay in the list beside the folded check, and no fold is added over a real check of that name."""
    import forges as fg
    plain = fg.Check(name="check (push)", status="success", app="github-actions", workflow="ci.yml", id=1)
    real = fg.Check(name="lint", status="failed", app="github-actions", workflow="ci.yml", id=2)
    part = fg.Check(name="lint (1)", status="success", app="github-actions", workflow="ci.yml", id=3)
    out = fg._fold_matrix([plain, real, part])
    assert plain in out and part in out
    assert [c.status for c in out if c.name == "lint"] == ["failed"]   # the real one, not a fold
    assert [c.status for c in out if c.name == "check"] == ["success"]

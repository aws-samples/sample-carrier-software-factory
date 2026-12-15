# CI and test selection

The GitLab pipeline: which jobs run on a merge request, the default branch and the weekly
schedule, how a merge request's checks are planned before they start, and how a merge request
runs only the tests its change reaches. The factory-replay jobs and the merger's reading of checks are other areas
([merger.md](merger.md)).

## Main files

- `.gitlab-ci.yml`: `factory-plan`, `factory-replay-plan` and the trigger jobs `checks` and `replay` (#134),
  `test-map`, `test-budget`, `ee-backend-cores` (the `CORE` release, default branch), `ee-bundle` (#177),
  the manual `release` and `release-rehearsal` (#257, `.release`; the area doc is
  [bundle-and-pins.md](bundle-and-pins.md)),
  the replay's `.factory-replay-rules`, and the `include:` of the
  factory's jobs and of `.gitlab/checks.yml` (`.gitlab-ci.yml`, `include`).
- `.gitlab/checks.yml`: the repository's checks `test`, `ee-install`, `ee-backend`,
  `ee-backend-core`, `ee-ui`, `ee-ui-dist`, the template `.ee-backend-cores` that `ee-backend-cores` shares, their zones (`EE_ZONE`, `EE_NOT_ZONE`) and suites (`SELECT_JOB`); run from there on the
  default branch (`.gitlab/checks.yml`, its header comment). `test` first runs
  `tools/app_versions.py check`, the apps' numbers and `CHANGELOG.md` (#469,
  `docs/areas/bundle-and-pins.md`); it fetches the highest release tag and the merge request's
  base with `--depth=1` when the clone lacks them.
- `.gitlab/replay.yml`: the factory-replay jobs, run only in the `replay` child pipeline
  (`.gitlab/replay.yml`, its header comment).
- `.gitlab/test-select/plan.py`: which checks and replay parts a merge request runs, decided
  before any starts: `checks` writes `plan/child.yml` and `plan/plan.json`, `replay` writes
  `plan-replay/replay.yml` and `plan-replay/replay-plan.json`, which nothing reads but people
  (`.gitlab/test-select/plan.py`, its docstring).
- `.factory/ci.gitlab.yml`: this repository's filled copy of `templates/ci.gitlab.yml`
  (`factory-tier`, `factory-docs`, `ai-review-*`, `review-comment-*`, and `repo-wide-merge`, the
  `repo_wide` tests on the merge result, #240, [merger.md](merger.md)), running `review/` and
  `.factory/` from this repository's sources (`.factory/ci.gitlab.yml`).
- `.gitlab/test-select/selection.py`: `all`, `none` or node ids for the `test` or `backend`
  suite; its docstring states rules 1 to 5 (`.gitlab/test-select/selection.py`, its docstring).
- `apps/issue-radar-ee/tools/ui_select.py`: `all`, `none` or staged paths for `ee-ui`, and the
  staged tests that read files (`apps/issue-radar-ee/tools/ui_select.py`), and
  `apps/issue-radar-ee/ui/vitest-run.sh`, which runs that selection; tested in
  `tests/test_ui_select.py`.
- `.gitlab/test-select/coverage_map.py`: builds `map.json.gz` from coverage data
  (`.gitlab/test-select/coverage_map.py`); `.gitlab/test-select/record.sh` and
  `.gitlab/test-select/covctx.py` record a context per test, subprocesses included.
- `.gitlab/test-select/update.sh` and `.gitlab/test-select/map_update.py`: the `test-map` job;
  they update the map after a merge (`.gitlab/test-select/map_update.py`, its docstring).
- `.gitlab/ee-ui/kc-checkout.sh`: the Kiro Crew checkout `ee-ui` and `ee-ui-dist` work in, from the
  package registry or from GitHub (`.gitlab/ee-ui/kc-checkout.sh`, its header comment).
- `.gitlab/ee-ui/trusted.py`: what `ee-ui` keeps in the package registry for merge requests, the
  Kiro Crew checkout and the typecheck state, read only from a pipeline of the default branch
  (`.gitlab/ee-ui/trusted.py`, its docstring; #133); the test map is uploaded and read through it
  too (`newest`, `put`; #136).
- `tools/test_budget.py`: the weekly test lines against product lines (`tools/test_budget.py`).
  A gate path (`factory.yml`, `gate_paths`, #153): the `test-budget` job runs it with
  `FACTORY_ISSUE_TOKEN`, a token that may write issues, so a person approves every change to it.
- `tools/selected-tests.sh` (#151): the same selections on a crew's or a person's machine before a
  push. `tools/selected_tests_map.py` takes, through `glab`, the newest map of the target's
  `test-map` package that CI would trust (`trusted.candidates`, with `humans` and `merger` of
  `origin/<target>`'s `factory.yml`, a commit of `origin/<target>`, the recorded sha256, the map's
  `commit` that commit); the script runs `selection.py --map` for `test` and `backend` and
  `ui_select.py` for `ee-ui` against the merge base, writes the ids and logs to `.selected/`
  (git-ignored) and prints each suite's command or "not needed". It skips the map-age rule, so it
  can select fewer tests than CI does: CI stays the check. `ee-install` is not map-selected (it
  selects by file names, #709, below) and is not named. Tested in `tests/test_selected_tests.py`.
- `factory/requirements-ci.txt` (#622): every package a CI job installs (PyYAML, pytest,
  pytest-xdist, pytest-cov, coverage, uv and their dependencies) at an exact version with its
  hashes. Every job installs it with `pip install --require-hashes -r factory/requirements-ci.txt`
  and names no package itself. `uv pip compile` writes it from `tools/requirements-ci.in`, by
  the command in its first lines; never by hand. `factory/` is copied into a repository's
  `.kcfactory/`, so the templates install the same file (`docs/areas/templates.md`); the
  GitHub template installs the default branch's copy into a virtual environment each job makes
  under `$RUNNER_TEMP` (#666).
  `requirements-dev.txt` stays as it is, without hashes: `test` and `test-map` install it
  after this file, so it adds only aiohttp and its dependencies. A change to the file is a CI
  change: the plan runs every check, and `test` and `backend` run in full
  (`tests/test_ci_plan.py::test_unread_paths_or_a_ci_change_run_every_check_in_full`,
  `tests/test_test_select.py::test_the_hashed_ci_list_runs_both_jobs_in_full`).

## Talks to

- Uses: Factory rules and AI review, through `factory/tier.py`, `factory/docs_gate.py` and
  `review/review.sh` from the default branch (`.factory/ci.gitlab.yml`, `factory-tier`); Issue Radar EE,
  through `apps/issue-radar-ee/run-tests.sh` (`.gitlab/checks.yml`, `ee-backend`).
- Used by: Merger, which needs the `factory.yml` `checks` green or left out by the plan
  (`factory.yml`, `checks`; `factory/forges.py`, `GitLab.checks`) and refuses a green job whose
  log has `[FACTORY-SKIPPED] <head>` (`factory/fcore.py`, `check_mr`).
- Uses: the package registry, generic package `test-map`: `test-map` uploads
  `map-<pipeline id>.json.gz` (`.gitlab/test-select/update.sh`, the upload at its end, through
  `.gitlab/ee-ui/trusted.py put`), merge request jobs and `test-map` itself read it with the job
  token, and take a map only as `.gitlab/ee-ui/trusted.py` takes `ee-ui`'s files
  (`.gitlab/test-select/selection.py`, `fetch_map`; `.gitlab/test-select/map_update.py`,
  `fetch_trusted`; #136): a merge request's job token can upload there too.

## Which jobs run where

| Pipeline | Jobs |
|---|---|
| Merge request | `factory-plan`, then the needed ones of `test`, `ee-install`, `ee-backend`, `ee-backend-core`, `ee-ui`, `ee-ui-dist` in the `checks` child pipeline (`.gitlab-ci.yml`, `factory-plan`, `checks`); the factory jobs (`.factory/ci.gitlab.yml`, `.factory-mr-only`); the `replay` child pipeline only for a possible T5 (`.gitlab-ci.yml`, `.factory-replay-rules`, `replay`) |
| Default branch | the four suites in full and `ee-ui-dist` from `.gitlab/checks.yml`, plus `test-map`, allowed to fail (`.gitlab-ci.yml`, `test-map`); and `ee-backend-cores`, Issue Radar EE's backend tests with the core-coupled ones on the release in `apps/issue-radar-ee/CORE` (until #455 also on `v0.12.0` with and without its core patch). Only it writes the built-core cache, keyed by the core. Its script is `.ee-backend-cores` in `.gitlab/checks.yml`; on a merge request that changes what it reads (in `apps/issue-radar-ee/`: `src/`, `test*/`, `CORE`, `core-patches/`, `run-tests.sh`, `apps/issue-radar-ee/tools/stock-core.sh`; `test/eefork/`; or the CI), `ee-backend-core` runs the same script on the CORE release only and reads the cache; it is a check of every tier (#189; `.gitlab-ci.yml`, `ee-backend-cores`; `.gitlab/checks.yml`, `ee-backend-core`; `factory.yml`, `checks`; `tests/test_ci_checks.py::test_the_core_release_runs_after_merge_and_on_a_merge_request`); and `ee-bundle` (#177), allowed to fail: the EE zip of `ee.lock`'s commit must match the pin, and the installer bundle of the commit must build (from a local tag `stand-ci-<short sha>` the job gives the commit and never pushes, since a bundle comes from a tag only, #74), so a pin behind `apps/issue-radar-ee/` shows red; the zips and the bundle are its artifacts (`tests/test_ci_checks.py::test_the_bundle_is_built_on_every_default_branch_pipeline`); and the release button, `release` and `release-rehearsal` with patch, minor and major, manual, allowed to fail, after the checks and `ee-bundle` (`tests/test_release.py::test_the_button_is_two_manual_jobs_of_the_default_branch_after_its_checks`) |
| Schedule, `FACTORY_SCHEDULE=test-budget` | `test-budget` alone, allowed to fail so the pipeline never reads as the branch failing (a token that cannot write the issue then shows only as a warning); the others have `when: never` (`.gitlab-ci.yml`, `test-budget`; `.gitlab/checks.yml`, `test`) |
| Push to another branch | nothing: no rule matches (`.gitlab/checks.yml`, `test`; `.gitlab-ci.yml`, `factory-plan`) |

A new commit cancels the older pipeline of the same ref, default branch included (`.gitlab-ci.yml`, `workflow`).

No check may be able to go red on the default branch that could not have gone red on the merge
request that caused it (#189). A job that runs on the default branch reaches a merge request
through `factory-plan` (a job of `.gitlab/checks.yml`), through a merge-request rule, or through
a job of `.gitlab/checks.yml` that runs the same template (`extends`), as `ee-backend-core` does
for `ee-backend-cores`. The only exceptions are `test-map`, `test-budget`, `ee-bundle`, `release` and
`release-rehearsal`: all five are allowed to fail, so none of them turns the branch red (the two
release jobs are also manual). A new default-branch-only job needs a line with its reason
in `DEFAULT_BRANCH_ONLY` (`tests/test_ci_checks.py::test_no_check_can_go_red_on_the_default_branch_only`).

## How a merge request's checks are planned (#134)

GitLab has no status a running job can end in that says "skipped": a job that starts and exits
0 shows green, and one allowed to fail shows yellow, on the merge request and in the list of
merge requests ([gitlab#357819](https://gitlab.com/gitlab-org/gitlab/-/issues/357819) is open).
So a check that is not needed is not created:

1. `factory-plan` runs `.gitlab/test-select/plan.py` before any check. For each job of
   `.gitlab/checks.yml` it decides from the changed paths: a job with a zone runs when a changed
   path matches `EE_ZONE` or a changed path does not match `EE_NOT_ZONE`, and a job with a suite
   (`SELECT_JOB`) runs when its selection picks a test; every check with every test when the
   paths cannot be read or the merge request changes `.gitlab-ci.yml`, `.gitlab/checks.yml`,
   `.gitlab/replay.yml`, `.gitlab/test-select/` or `.gitlab/ee-ui/trusted.py`
   (`.gitlab/test-select/plan.py`, `decide`).
2. It writes `plan/child.yml` with only the needed jobs, each with `rules: [{when: on_success}]`
   (a child job without rules is not created in a merge request's pipeline) and the merge
   request's `CI_MERGE_REQUEST_*` variables and `CI_PIPELINE_SOURCE`, which a child pipeline does
   not get (`.gitlab/test-select/plan.py`, `child`). With none needed the child has one job,
   `no-check-needed`, which prints why. The selected node ids are its artifact, and
   `PLAN_SELECTED` names them (`.gitlab/checks.yml`, `test`).
3. The `checks` trigger job runs that child with `strategy: depend`, so the merge request's
   pipeline has the child's status (`.gitlab-ci.yml`, `checks`).
4. `plan/plan.json` says for every check whether it runs and why; the merger reads it with the
   child's jobs (`factory/forges.py`, `GitLab.checks`).
5. `ee-install` (#416): every test of the `factory` fixture of `apps/issue-radar-ee/tests/install/` runs as
   `[Darwin]` and as `[Linux]`. On a merge request the plan keeps `[Darwin]` only when the change
   can reach code that branches on the OS: a change of those tests (`OS_ALWAYS`), or a
   changed line of code, on either side of the diff, whose shell function or top-level Python
   `def`/`class`, or whose 20 lines around it outside one, names one of `OS_MARKERS` (`uname`,
   `launchctl`, `fy_system`, the macOS paths and more). Files that hold no code (`*.md`, `*.json`,
   `CORE`, `UPSTREAM`, ...) never do. Otherwise the child sets `IR_EE_TEST_SYSTEMS=Linux` for the
   job, which the fixture reads; `plan.json` has `systems` and the why ends with
   `[Darwin] variants: run|not needed, <reason>`, also in `factory-plan`'s log. A CI change, an
   unread diff or an unread base keeps both; the default branch always runs both
   (`.gitlab/test-select/plan.py`, `os_reach`; `.gitlab/checks.yml`, `ee-install`).
6. `ee-install` (#709) selects its test files by the changed files (`plan.py`, `install_select`;
   the job's `INSTALL_TESTS`, `INSTALL_READ` and `INSTALL_CODE`). Only paths in its zone (`EE_ZONE`)
   are read, and `plan.json`'s `files` says why for each:
   - a changed file of the radar's code or of the built UI (#775; `INSTALL_READ`, folders of the app:
     `src/kirocrew_ee` and `app/issue-radar-ee/ui/dist`, read before `INSTALL_CODE`) runs the test
     files whose source names that very file, as its path from the app (joins of quoted parts too:
     `_names_file`), and those that name the folder itself and so read the whole tree
     (`_names_tree`): today `test_no_internal_refs.py` for both, `test_build_ui.py` for the built UI,
     `test_trial_U.py` for `ee_release.py`, `test_factory_shims.py` for `ee_shim.py`. A test file
     that names another file of the folder, or only a folder above it, is not run for it; a helper
     of the tests that names it or the folder runs every test. `files` names each test file and
     whether it names the file or reads the tree. These tests install onto a stand-in gateway and
     do not run this code, so a full run caught nothing more (below);
   - a changed file of code (`INSTALL_CODE`: `install.sh`, `run-tests.sh`, `pyproject.toml`, `CORE`,
     `UPSTREAM`, `tools/`, `deploy/`, `bin/`, `core-patches/`, the rest of `app/` such as `app.json`,
     the app's hooks and its icons, `ee.lock`, `ee-permissions.json`, `.gitlab-ci.yml`) runs every
     test: the tests start it as a process, so a line map does not see what they run;
   - a changed `tests/install/test_*.py` runs that file; another file there (`conftest.py`, a
     helper) runs every test;
   - any other file (a document, an example, a file of `testenv/`) runs the test files whose
     source names it, or a folder it is in, as a path relative to the app: for
     `apps/issue-radar-ee/docs/modules/identities.md` a test that names docs/modules, also written as
     a join of quoted parts such as "testenv" / "trial". A folder at the app's top alone (docs, testenv) does not
     count: it would name half the app. A helper of the tests that names it runs every test. When
     no test file names it, the job is not needed;
   - the label `tests::full`, an unread diff and a CI change run every test.
   With some test files the child runs them as one job (`parallel` removed, `PLAN_SELECTED` the
   file); with every test it runs the job's `parallel` parts. Part k of N runs every N-th id of the
   sorted `pytest --collect-only` list, from the k-th on (`.gitlab/test-select/parts.py`): every
   run gives the same parts, they differ in size by one at most, and the tests that bring a
   factory up are spread over all of them. The default branch runs the parts too. The forge reads
   `ee-install 1/N` ... `N/N` as the one check `ee-install` (`factory/forges.py`, `_fold_parts`):
   pending while a part runs or is missing, failed when one failed, green only when every part is.
   On GitHub the forge reads a matrix job the same way (`_fold_matrix`): the runs
   `<job> (<k>)` or `<job> (<k>, ...)` of one app and one workflow give one more check `<job>`, and
   the runs stay in the list beside it, so a check whose own name ends in brackets still matches.
   GitHub creates every run of a matrix when the job starts, so a missing run is not looked for. No
   repository of ours runs such a job yet: the GitHub names are covered by tests only
   (`tests/test_ci_plan.py::test_the_merger_reads_a_github_matrix_job_as_one_check`).
7. Why the radar's code is read and not run (#775). On 13 December `ee-install` was 408 of the
   project's last 800 CI jobs and 120 of the 146 that waited for a machine. Of 28 merge request
   plans that day (13:17 to 15:21 CET), 14 ran every test; 11 of those changed only the radar's
   code or the built UI. The whole `apps/issue-radar-ee/tests/install` at `45cfe2b3`, run with every file of
   `src/kirocrew_ee` logging the test that loads it (1595 tests, macOS, Python 3.12), loaded the
   real code in two tests only (`test_trial_U.py`, `ee_release.py` by its path; the shims test,
   `ee_shim.py`); `test_no_internal_refs.py` and `test_build_ui.py` read the trees as text. Of 38
   failed `ee-install` jobs from 20 November, one on a merge request that changed neither the
   installer nor its tests was real (!688, `ee_release.py`, `test_trial_U`). The shims test left
   `test_factory.py` for `test_factory_shims.py`, so a change of `ee_shim.py` does not run that
   file's 192 tests (7784 of the set's 12311 seconds).
   **A new reader is seen:** `tests/test_ci_plan.py::test_775_every_test_file_that_reads_the_real_trees_is_listed_with_the_file_that_picks_it`
   lists every test file of `apps/issue-radar-ee/tests/install` whose source names a path into those trees, with a
   changed file that picks it (`READERS`), and the ones that only build a stand-in of them
   (`STAND_INS`: `test_build_release.py`); an unlisted one fails it.
   **To repeat the measurement:** run `apps/issue-radar-ee/tests/install` with an `importlib` hook (a `sitecustomize.py`
   on `PYTHONPATH` for the processes the tests start) that appends the running test's id
   (`PYTEST_CURRENT_TEST`) and the loaded file to a log for every module under `src/kirocrew_ee`;
   the test files in the log are the ones that load the code. To see what the rule picks for a
   merge request, run `install_select` on its changed paths, as
   `tests/test_ci_plan.py::test_775_the_radars_code_and_the_built_ui_run_only_the_test_files_that_read_them` does.
   With the rule of #775 the heads of !767, !768, !770, !772, !776, !779 and !780 of 13 December
   each plan `ee-install` as one job with no parts, and none names `test_factory.py` (24 parts
   each before).

The replay (`.gitlab/replay.yml`) is planned by `factory-replay-plan`, after `factory-tier`:
nothing when the tier's checks lack `factory-replay` or the merge request is out of scope (the
child has only `no-check-needed`); else the merger part and `factory-replay`, the triage part
only when the triage prompt or a tier's label or triage text differs from the default branch's,
the review part only when `review/prompt` does, and every part when the CI changes.
`factory-replay` compares the parts the plan ran (`PLAN_RUNS`) (`.gitlab/test-select/plan.py`,
`replay_plan`; `.gitlab-ci.yml`, `factory-replay-plan`, `replay`; `.gitlab/replay.yml`, `factory-replay`).

- Factory jobs: `FACTORY_SKIP_EXIT: "0"` (`.factory/ci.gitlab.yml`, `.factory-base`); `factory-docs` and the
  reviews print `[FACTORY-SKIPPED] <sha> <why>` and exit 0 when out of scope or not the tier's
  check (`review/review.sh`, `factory/docs_gate.py`, `main`). The merger's rule for that
  line is owned by [factory/schema.md](../../factory/schema.md#checks).

## How test selection picks tests

`factory-plan` runs `selection.py --job <test|backend>` and reads its last line
(`.gitlab/test-select/plan.py`, `run_selection`). In order (`.gitlab/test-select/selection.py`, `select`):

1. All: label `tests::full`, not a merge request, no map, a map more than `MAX_AGE` (30)
   commits from the base, or a path in `FULL` (requirements, pyproject, conftest and harness,
   `.gitlab-ci.yml`, `.gitlab/checks.yml`, `.gitlab/test-select/*`, `.gitlab/ee-ui/trusted.py`, the EE core pin and patches).
2. A changed or new test file runs in full; a test helper: all; a deleted test file: nothing.
3. A changed `.py`: the map's tests for the touched functions; a module-level edit, a new
   function or a parse error: every test that ran the file; a file no test ran: nothing.
4. Other files: the test files whose source names the path or file name; unnamed data under
   `PKG` (`factory/`, `review/`, `merger/`, `apps/factory-costs/backend/`, `tools/`, `templates/`,
   EE `src/`, `app/`): all.
5. Anything else: nothing.

Then, for `test` only, every test marked `repo_wide` is added, `SELECT none` included
(`with_repo_wide`, #160). Such a test checks the repository as a whole: on 2026-11-20 !171
added `tests/test_idle_stops.py` without an area, no rule chose
`test_docs_gate.py::test_every_file_under_tests_of_this_repository_has_an_area` (it executes
no line of the new file and names no changed path), and the default branch went red after the
merge. The marked tests are read from the test files at the merge request's head, not the map,
so a new one counts at once; a marked module runs as one file, and a test whose file runs in
full is not named again. The marker is registered in `tests/conftest.py`; 25 test functions
under `tests/` carry it (`git grep -n "^@pytest.mark.repo_wide" -- tests/`, leaving out the
fixture strings of `tests/test_test_select.py`); their time is not measured again.

Any exception or unreadable map gives `SELECT all` (`.gitlab/test-select/selection.py`, `main`).
A selection that does not match the merge request's head is not a pass and not a silent red
(#221). The selection comes from the default branch's test map, so a branch behind the default
branch can lack a selected test, and pytest then collects nothing: exit 4, or exit 5 (pytest 9
with the Kiro Crew core's plugins, where one missing id empties the whole selection). On either,
`test` and `ee-backend` print one line, "the selected tests are not all on this head (its branch
is behind the default branch, whose test map chose them)", and run their suite in full, so the
job is green or red on real tests (`.gitlab/checks.yml`, `test`; `apps/issue-radar-ee/run-tests.sh`;
`tests/test_ci_plan.py::test_the_test_job_runs_in_full_when_the_selected_tests_are_not_on_the_head`,
`::test_ee_backend_runs_in_full_when_the_selected_tests_are_not_on_the_head`). `ee-install` runs
no selection, and `ee-ui`'s selection names the merge request's own changed files
(`apps/issue-radar-ee/ui/vitest-run.sh`), so neither can name a test the head lacks.

## How the map is kept

`test-map` runs after every merge into the default branch, never on a merge request, so no
merge request waits for it (`.gitlab-ci.yml`, `test-map`). #720: it also runs on a push pipeline
of a feature branch (`feature/*`, factory.yml `designs: branches`), which keeps a map of its own
under its own package version, and a merge request into that branch reads it. The trust is the
default branch's, with that branch in place of the default branch: a push pipeline of the feature
branch, started by a person in `humans` or the merger of the DEFAULT branch's factory.yml, at a
commit of the feature branch (`trusted.Registry(branch=...)`). The feature branch is not
protected, so code pushed straight to it is mapped by the next such pipeline; the owner accepted
that (#720): its merge request into the default branch selects with the default branch's map,
needs a person's approval and both reviews, and the default branch runs every test after the
merge. Before the feature branch's first map exists, and while its map is more than `MAX_AGE`
commits from the base, its merge requests run the whole job; the first map is built in full.
plan.json's `map` names the map a job's selection read and its age. It updates the map, it does not rebuild
it (`.gitlab/test-select/update.sh`, its header comment):

1. Plan: read the branch's map from the package registry, only a map that passes the trusted
   check of `.gitlab/ee-ui/trusted.py` (a merge request's job token can upload there too), and
   diff its commit to the new head. For each job, `selection.py`'s rules pick the tests that diff
   affects, except that `.gitlab-ci.yml`, `.gitlab/checks.yml`, `.gitlab/test-select/*` and
   `.gitlab/ee-ui/trusted.py` are passed over: they change no test's
   coverage, and a merge request touching them runs every test anyway (rule 1), so their own
   rows are never read. A changed test file also reruns the tests of other files that executed
   it, since they import from it (`.gitlab/test-select/map_update.py`, `NEUTRAL`).
2. Run only those tests, with a coverage context per test (`record.sh`); a job with nothing to
   rerun installs and runs nothing. A node id the suite no longer has reruns that job in full:
   `record.sh` passes pytest's exit 4 on (`.gitlab/test-select/update.sh`, the `test` block;
   `tests/test_map_update.py::test_record_passes_pytest_exit_4_on_and_removes_its_startup_file`).
3. Splice: the rerun tests' rows, and those of deleted test files, go; the rerun's rows come in;
   the other tests' rows in a changed file move by the diff's hunks, and a row on a changed line
   goes; a deleted file goes. The map gets the new commit and is uploaded; when the map already
   is of the head, nothing is uploaded (`.gitlab/test-select/map_update.py`, `splice`). A job rerun
   in full drops all its old rows and keeps the other job's
   (`tests/test_map_update.py::test_splice_with_a_job_rerun_in_full_keeps_only_the_other_jobs_old_rows`).

Both suites run in full only when there is no map, when no map passes the trusted check (a
push pipeline of the default branch under its own id, started by a person in `humans` or the
merger, at a commit of the branch, not shadowed, with the recorded sha256), when the map's commit
is not in the repository, or with `TEST_MAP_FULL=1` on a pipeline of the default branch. Only a
push pipeline uploads the map, so a pipeline run by hand with `TEST_MAP_FULL=1` builds it and
uploads nothing; to rebuild after a change to how the map is recorded, delete the `test-map`
package version, and the next merge builds it in full (inferred from `trusted.py put`); a
dependency or harness change runs its job in full, as rule 1 says. Any other failure (the
registry does not answer, a fetch times out, the upload of the new map fails) fails the job,
which is allowed to fail: the older map stays, and the next merge updates from it
(`.gitlab/test-select/update.sh` calls `trusted.put` directly, so an upload error exits non-zero).

## What a docs-only merge request runs

For `docs/**` or a root `*.md`: `test` runs the test files that name the file's path or name,
and the `repo_wide` tests in any case (#160); so `test` is never left out
(`tests/test_test_select.py::test_a_repo_wide_test_runs_on_a_merge_request_that_touches_nothing_it_executes`).
Without marked tests it would be `SELECT none` and the plan would leave it out
(`tests/test_test_select.py::test_rule5_docs_and_ui_run_no_python_tests`,
`tests/test_test_select.py::test_the_cli_writes_the_ids_and_says_what_it_selected`). The EE jobs
are not needed; a pipeline with no needed check at all has only `no-check-needed`
(`tests/test_ci_plan.py::test_a_docs_change_needs_no_check_and_the_child_says_so`); the factory jobs run.
Names match by basename: `README.md` selects 12 test files, `AGENTS.md` 5
(`git grep -l -F -e README.md HEAD -- '*.py'`), and `AGENTS.md` also brings factory-replay
(`.gitlab-ci.yml`, `.factory-replay-rules`). For `ee-backend`, a file outside `apps/issue-radar-ee/` that rules 1-3 do not take falls under
rule 5, before rule 4 looks for tests that name it, since `run-tests.sh` stages only EE; a root `factory.yml` that EE tests name as a user's file
runs none of them (`tests/test_test_select.py::test_a_root_file_an_ee_test_names_runs_no_backend_test`).
#720 part 3: the built UI (`apps/issue-radar-ee/app/issue-radar-ee/ui/dist/`) is no package data of
`ee-backend` (`selection.NOT_PKG`): no backend test names it and `ee-ui-dist` checks it, so a change
to it alone runs no backend test (`tests/test_test_select.py::test_720_a_change_to_the_built_ui_alone_runs_no_backend_test`).
`apps/issue-radar-ee/docs/` runs `ee-backend`'s selection, and the docs the release ships,
`apps/issue-radar-ee/docs/modules/` (ee-docs) and `apps/issue-radar-ee/docs/examples/` (copied by
`apps/issue-radar-ee/tools/build-release.sh`), which `apps/issue-radar-ee/tests/install/test_no_internal_refs.py` scans, also run `ee-install`; the app's
other docs (a guide, a design) run only the `ee-install` test files that name them, often none
(#709, "How a merge request's checks are planned", item 6). The whole set runs as `parallel`
parts on the default runners (2 CPUs, about 1.9 GB), `EE_INSTALL_WORKERS` pytest workers in each
(measured below). Before #709 it ran on one 4-CPU runner with `-n 8` (#416). In
commit 35fb481b, when the folder had 108 tests, they took 5.5 min one at a time and 1.6 min
with `-n 4` on a 16-CPU desktop.

## What ee-ui runs on a merge request

`ee-ui` (#118) needs two commits of Kiro Crew, `CORE` and `UPSTREAM`, in a fixed `/tmp/ee-ui-kc`,
and of them only `website/` and `src/kiro_crew/` (the website imports JSON from it) plus
UPSTREAM's tests, which `port-tests.sh` reads with `git show`: a partial, sparse fetch at depth 1,
103 MB of git instead of 326 (measured on a desktop for `CORE` 8591f3d; `.gitlab/ee-ui/kc-checkout.sh`, which `ee-ui` calls with `--keep`).
#133: the default branch keeps those git objects in the package registry (`ee-ui-kc`, version: the
two commits), and a merge request restores them from there instead of fetching from GitHub (34 s
from GitHub and 9 s from the package registry in CI: job logs of !135's first pipeline and of !139);
with no such package (a new `CORE`) it fetches from GitHub. `npm ci` has no cache: on !114 and !115 npm's download cache
took 4 s to restore and 10 s to save for 4 s less `npm ci` (38 -> 34 s), and a cached
`node_modules` (900 MB) would hand the next job the tools that judge it.
On a merge request (`.gitlab/checks.yml`, `ee-ui`):

- `apps/issue-radar-ee/tools/ui_select.py select` reads the diff and answers, in order
  (`apps/issue-radar-ee/tools/ui_select.py`):
  1. All: label `tests::full`, no base, an unreadable diff, or a path every test runs under:
     `port-tests.sh`, the vitest, TypeScript and bundle configs, package files, `CORE`,
     `UPSTREAM`, `core-patches/`, the selector itself, `.gitlab-ci.yml`, the test setup file
     (`ee/forkEnglish.setup.ts`, `forkEnglish.ts`, `forkEnglish.json`), and the shared type
     modules (`*types.ts`, `*Types.ts`, `*.d.ts`).
  2. All: a staged file deleted or renamed.
  3. A file `port-tests.sh` stages: its staged path, mapped as the script copies it
     (`ui/issue-radar-ee/<p>` -> `src/apps/issue-radar-ee/<p>`, `ui/tests-ee/<n>.test.tsx` and
     `<n>Fixtures.ts` -> `src/test/eeown-<n>`, `tools/check-ui-keys.*` -> `src/test/eeown-check-ui-keys.*`).
  4. `ui/shots/` and other files of `ui/tests-ee/`: nothing; any other path under `ui/`: all.
  5. The rest of the repository: nothing.
- `port-tests.sh` stages and ports as always, runs the key check, then the typecheck with
  `--incremental` and its state from the cache
  `ee-ui-tsc-merge_request_event-<merge request number>-<branch slug>`, which only this merge
  request's earlier pipelines wrote, else the default branch's state from the package registry
  (`ee-ui-tsc`, #133), else none (a full check), and then `ui/vitest-run.sh` runs `vitest related` on
  the staged paths plus every staged test whose source reads files or starts
  programs (`ui_select.py fs-tests`: 14 at `CORE` 8591f3d, counted before #120 widened the pattern), whose input the import graph does not
  show. `SELECT none` runs no vitest; the key check and the typecheck still run. An empty or
  unreadable selection file: all, or a failure (`tests/test_ui_select.py::test_vitest_run_an_empty_selection_runs_all_and_an_unreadable_one_fails`).
- `vitest.ee.config.ts` sets `include` to the staged tests, so `vitest related` builds the
  graph of those 124 files, not of every dashboard test (2 min more).
- Before `port-tests.sh`, the job runs `apps/issue-radar-ee/tools/check-ui-classes.mjs`
  (`.gitlab/checks.yml`, `ee-ui`; #601). The EE UI bundle ships no stylesheet of its own, so every
  class it names in a `className` must be one the core's compiled stylesheet ships -- a class the
  core itself uses, or one in the core's adopted-app safelist
  (`website/src/tailwind-adopted-app-classes.css`). A class the host does not ship does nothing at
  run time (it left the design-order diagram drawn black, #601). The check compiles the core's own
  stylesheet (the staged EE fork excluded, so a class only the fork uses does not count as shipped)
  and fails, naming the file and the class, on any utility the EE UI names that the core does not
  ship. It leaves out a `${...}` fragment (its class is not known without running), the app's own
  `<style>`/`.css` classes, and a `[...]`-leading arbitrary-variant or arbitrary-property selector
  (`[&::marker]:hidden`, `[flex-shrink:9999]`): the host ships no utility for those and they cannot
  become an inline style. The fix for a flagged class is a class the host ships, an inline style,
  or a theme variable.

The default branch runs every test and the full typecheck: it reads no saved state, so its
incremental check is the full one, and after a green run it uploads the state it wrote to the
package registry (`ee-ui-tsc`, file `state-<pipeline id>.json.gz`), not to the cache (#120, #133).

The incremental typecheck is TypeScript's own: each file's saved result is keyed by a hash of
its text and of what it depends on; a saved state from another TypeScript or other options is a
full check. Checked on `CORE` 8591f3d: a property type changed in `apiTypes.ts` gave the same
44 errors incremental (16 s) as full (91 s). A merge request reads its own state,
else the default branch's from the registry, with no fallback cache key: a forged state (its tests
run the merge request's code) can hide a type error from its own later pipelines. The registry is
writable by a merge request's job token too, so `.gitlab/ee-ui/trusted.py` takes a file only as
"Must stay true" below says (a push pipeline of the default branch, started by a person in
`humans` or the `merger` account of the default branch's own `factory.yml`, at a commit of the branch, under its own id,
not shadowed, with the recorded sha256); anything else is no file, and the job runs as before (a
full check, a fetch from GitHub). The same holds for the `ee-ui-kc` checkout. The person check is
what tells a push apart from a pipeline of a tag named like the default branch, on a commit of the
branch, given pipeline variables: it records the same ref, source and commit, but pipeline
variables cannot change who started it. The default branch is changed by merges, and a merge's
pipeline is started by whoever merged, a person in `humans` or the factory merger
(`merger` in `factory.yml`, `factory/schema.md`). Protecting tags named like the default
branch (`beta/v0.2`; today only `beta-*`) and letting only Maintainers set pipeline variables (today:
Developers) would close the same case once more; they are the owner's settings. A merge request that edits `.gitlab-ci.yml` runs its own
copy before a person approves it, so it can write any cache key, another merge request's too;
being a gate path does not stop that. The default branch's full check is the backstop: it
catches such a type error after merge.

Measured on merge request !114 (#118): its description has the step times.

`ee-install` workers (#416), measured on merge request !433 with every test and both variants
(1152 passed, 60 skipped), one `size:large` runner (4 CPU) each, at the same commit:

| `-n` | pytest's time | job |
|---|---|---|
| 4 | 1547 s | 26.3 min |
| 8 | 1356 s | 23.0 min |
| 12 | 1382 s | 23.4 min |
| 16 | 1374 s | 23.3 min |

The tests spawn many processes and are CPU-bound there: with 16 workers each test took about
four times as long as with 4. Until #709 the job ran `-n 8` there. Before
#416 the job's median on merge requests was 21.9 min (2026-11-22..25), one at `-n 4` 27.7 min.

`ee-install` parts (#709), measured on merge request !718 with every test and both variants
(1558 collected), on the default runners (2 CPUs, 1944 MB), 2 workers per part. The wait is from
the moment the parts were created to the start of each; "ends" is the slowest part's end after
that moment:

| parts | tests per part | pytest's time per part | wait for a runner | slowest part ends |
|---|---|---|---|---|
| 8 | 194-195 | 869-1120 s | 1100-2165 s | 52.6 min |
| 12 | 129-130 | 585-733 s | 653-1340 s | 32.1 min |
| 16 | 97-98 | 429-596 s | 1-2 s | 10.0 min |
| 24 | 64-65 | 276-413 s | 2-4 s | 6.9 min |
| 32 | 48-49 | 213-345 s | 3-97 s | 6.8 min |

No part ran out of memory. On 2026-12-11 23:48 to 2026-12-12 00:41 UTC every default runner
was busy: the `test` job of the same child waited 860 s too. The 12 parts ran on 2026-12-12
01:03 to 01:35 UTC. At 2 CPUs a part's tests alone take about 10 minutes with 12 parts, so the
wait for a runner is what is left to win. The 16 parts ran on 2026-12-12 08:57 to 09:07 UTC,
when the default runners were free: no part waited, and the slowest still took 10.0 min. So no
count of these three reaches 8 minutes on the default runners. #722 measured 24 and 32 parts the
same way: 24 ran on 2026-12-12 10:11 to 10:18 UTC and 32 at 10:26 to 10:33 UTC, and both ended
within 8 minutes. The job runs 24 parts, the smaller of the two: 32 saved 6 seconds and needed 32
free runners at once, of which some waited 97 s.

## What ee-ui-dist checks (#417)

The built UI is committed (`apps/issue-radar-ee/app/issue-radar-ee/ui/dist/`, with
`apps/issue-radar-ee/core-patches/core-versions` beside it; `docs/designs/carrier-by-uv.md`,
section 2). `ee-ui-dist` keeps it equal to a build of its sources (`.gitlab/checks.yml`, `ee-ui-dist`):

1. It takes the Kiro Crew checkout as `ee-ui` does (`.gitlab/ee-ui/kc-checkout.sh`, without
   `--keep`: it uploads nothing) and gives the `CORE` commit its tags by name, read with
   `git ls-remote --tags` (the checkout has no tags, and `build-ui.sh` reads them).
2. `npm ci` in the checkout's `website/`, with no npm cache, as `ee-ui`.
3. `apps/issue-radar-ee/tools/build-ui.sh <checkout> --website <its website/> --out <an empty folder>`.
4. `apps/issue-radar-ee/tools/compare_ui.py <the committed dist> <the rebuilt dist>`, then `diff`
   of the committed `core-versions` with the rebuilt one. The job is red when either differs: it
   prints the files that differ, are missing from the commit or are extra in it, and the one
   command that rebuilds (`bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>`).

When it runs: on every pipeline of the default branch; on a merge request that changes a UI
source (`apps/issue-radar-ee/ui/issue-radar-ee/`, `apps/issue-radar-ee/ui/vite.ee.config.ts`,
`apps/issue-radar-ee/CORE`), the built UI, `core-versions`, `build-ui.sh`, `compare_ui.py`,
`.gitlab/ee-ui/` or the CI (its `EE_ZONE`; a change to the CI runs every check). It is a check
of every tier (`factory.yml`, `checks`), so the merger merges such a merge request only when it
is green, and takes it as not needed where the plan left it out.

What it needs: the image `node:24` (node 22.12 or newer, git, python3), the large runner, GitHub
for the tag names and, without a checkout in the package registry, for the two commits, and npm's
registry. Its time in CI is not written here: it was not measured before the job's first run.

## Must stay true

- This repository's own CI runs `python3 -m` isolated too (#640): every `pip` call in `.gitlab-ci.yml`, `.gitlab/*.yml`, `.gitlab/test-select/update.sh` and `.factory/ci.gitlab.yml` is `python3 -I -m pip`. The `python3 -m pytest` calls of `test`, `ee-install`, `ee-backend-core` and `repo-wide-merge` run the merge request's tests on purpose, in jobs with no factory credentials, each under a `No -I: this runs the code of the merge request` comment, which has no apostrophe because some scripts are single-quoted. Every script of these files is valid shell (`tests/test_templates.py::test_640_every_python_m_runs_isolated_or_says_it_runs_the_merge_requests_code`, `tests/test_templates.py::test_640_every_script_of_the_ci_files_is_valid_shell`).
- `ee-ui-dist` is planned for a change of each UI source, of the built UI, of `core-versions` and of what the job runs, and for no change elsewhere; the default branch runs it on every pipeline, and every tier requires it (`tests/test_ci_checks.py::test_the_built_ui_check_is_planned_for_its_paths_and_required_by_every_tier`).

- A selection that cannot be made runs everything (`tests/test_test_select.py::test_the_cli_writes_the_ids_and_says_what_it_selected`).
- `.gitlab/ee-ui/trusted.py` sends the job token only to an `https://` address; with another `CI_API_V4_URL` it stops before any request, so `ee-ui` and `test-map` get no trusted file (#623; `tests/test_ee_ui_trusted.py::test_623_the_job_token_is_not_sent_to_an_address_that_is_not_https`).
- A merge request's check that is not needed is not created, and a pipeline with none has only `no-check-needed` (`tests/test_ci_plan.py::test_a_docs_change_needs_no_check_and_the_child_says_so`); a needed one runs in the child as on the merge request's pipeline (`tests/test_ci_plan.py::test_a_ui_change_runs_ee_ui_and_the_selected_tests_only`); unread paths or a CI change run every check in full (`tests/test_ci_plan.py::test_unread_paths_or_a_ci_change_run_every_check_in_full`). No check of `.gitlab/checks.yml` ends green without its work (`tests/test_ci_plan.py::test_the_checks_file_holds_the_factory_s_checks_for_the_default_branch_only`).
- `ee-install` on a merge request runs only the test files a change of a document or a test file can
  break, every test for a change of code or of a test helper, and the whole set in parts that
  together are exactly what one `pytest tests/install` collects; the merger reads the parts as one
  check (`tests/test_ci_plan.py::test_a_change_of_one_shipped_document_runs_the_two_test_files_that_read_its_folder`,
  `::test_a_change_of_code_in_the_zone_or_of_a_test_helper_runs_every_test_in_parts`,
  `::test_a_changed_test_file_runs_itself_and_an_unnamed_document_needs_no_job`,
  `::test_the_label_tests_full_runs_every_test`, `::test_the_parts_together_run_exactly_the_tests_one_pytest_collects`,
  `::test_the_merger_reads_the_parts_as_one_check_that_is_green_only_when_every_part_is`).
- `ee-install` on a merge request runs `[Linux]` only when no changed line of code is near an OS branch, and keeps `[Darwin]` for one in a function that branches on the OS, for a change of the tests, a CI change and an unread diff or base (`tests/test_ci_plan.py::test_ee_install_runs_linux_only_when_no_changed_line_is_near_an_os_branch`, `tests/test_ci_plan.py::test_ee_install_keeps_darwin_for_a_change_in_a_function_that_branches_on_the_os`, `tests/test_ci_plan.py::test_ee_install_darwin_by_what_changes`, `tests/test_ci_plan.py::test_without_the_base_every_variant_runs`).
- The replay runs triage and review only with something to replay, read as `tools/factory_replay.py` reads it (`tests/test_ci_plan.py::test_the_replay_runs_triage_and_review_only_with_something_to_replay`, `tests/test_ci_plan.py::test_the_plan_reads_triage_texts_as_the_replay_tool_does`).
- The merger takes a check the plan of the head left out as passed, never a factory check, and a check neither left out nor run as missing (`tests/test_ci_plan.py::test_a_check_the_plan_left_out_passes_and_a_planned_one_must_be_green`, `tests/test_ci_plan.py::test_each_way_a_left_out_check_is_not_taken`, `tests/test_ci_plan.py::test_the_plan_cannot_leave_out_a_factory_check`); a pipeline without `factory-plan` is read as before, its trigger jobs not at all (`tests/test_ci_plan.py::test_without_a_plan_trigger_jobs_are_not_read`).
- `ee-ui` takes a file from the package registry only when a push pipeline of the default branch uploaded it, started by a person in the branch's `humans` or its `merger` account (one that is not also `crew` or `triager`), under its own id, at a commit of the branch (a tag named like it counts only if one of those pushed it, and never off the branch), with no newer file of the same name and with the recorded sha256; anything else is no file, and the job typechecks in full and fetches from GitHub (`tests/test_ee_ui_trusted.py::test_the_newest_file_a_push_pipeline_of_the_default_branch_uploaded_under_its_own_id`, `tests/test_ee_ui_trusted.py::test_a_newer_upload_of_the_same_name_shadows_the_trusted_one`, `tests/test_ee_ui_trusted.py::test_get_writes_the_trusted_bytes_and_refuses_others`, `tests/test_ee_ui_trusted.py::test_a_merge_the_merger_bot_made_counts_and_another_bot_s_does_not`, `tests/test_ee_ui_trusted.py::test_on_branch_reads_the_branch_not_a_tag_of_its_name`, which also reads `humans` and `merger` from the branch's `factory.yml`, not the tag's). Of `ee-ui-kc` only `objects/` and `shallow` are unpacked; the job writes the config and the hooks (`.gitlab/checks.yml`, `ee-ui`).
- Label, no map, no merge request, an old or unknown map age: all (`tests/test_test_select.py::test_rule1_label_no_map_no_merge_request_and_an_old_map`); so the default branch runs every suite in full (`.gitlab/checks.yml`, `test`).
- Harness, CI and selector paths run all (`tests/test_test_select.py::test_rule1_and_helpers_run_the_whole_job`, `tests/test_test_select.py::test_rule1_backend_paths_run_the_whole_backend_job`); so does unnamed package data (`tests/test_test_select.py::test_rule4_package_data_no_test_names_runs_the_whole_job`).
- Every `repo_wide` test of `test` runs on every merge request, an unmarked one only by rules 2 to 4, and a marked module or a file run in full is one id (`tests/test_test_select.py::test_a_repo_wide_test_runs_on_a_merge_request_that_touches_nothing_it_executes`, `tests/test_test_select.py::test_a_new_marked_test_counts_at_once_and_a_whole_file_is_not_named_twice`, `tests/test_test_select.py::test_a_marked_module_runs_whole_and_the_whole_job_stays_the_whole_job`).
- `ee-ui` on a merge request: what every test runs under, a shared type module, a deleted or renamed staged file, or an unknown file under `ui/` runs all (`tests/test_ui_select.py::test_rule1_what_every_test_runs_under_runs_all`, `tests/test_ui_select.py::test_rule2_a_deleted_or_renamed_staged_file_runs_all`, `tests/test_ui_select.py::test_rule4_unstaged_ui_files_run_nothing_and_unknown_ones_all`); a selection that cannot be made runs all (`tests/test_ui_select.py::test_a_selection_that_cannot_be_made_runs_all`); a staged file maps to the path `port-tests.sh` copies it to (`tests/test_ui_select.py::test_rule3_staged_files_map_as_port_tests_copies_them`); every file under `ui/` is known (`tests/test_ui_select.py::test_every_ui_file_of_the_repository_is_known`).
- A merge request takes the map only as `ee-ui` takes its files, from its target's package version (the default branch, or a feature branch's own, #720), and runs every test without one (`tests/test_test_select.py::test_the_map_is_read_only_from_a_trusted_pipeline_of_the_default_branch`, `tests/test_test_select.py::test_720_a_merge_request_into_a_feature_branch_reads_that_branchs_own_map`, `tests/test_ee_ui_trusted.py::test_720_a_feature_branch_reads_its_own_history_and_the_default_branchs_people`, #136).
- Into a feature branch, its map selects: a skills Markdown change runs no backend test and plan.json names the map and its age; a test an earlier step added is selected (`tests/test_test_select.py::test_720_into_a_feature_branch_a_skills_markdown_change_runs_no_backend_and_names_the_map`, `tests/test_test_select.py::test_720_a_test_an_earlier_step_of_the_feature_added_is_selected`, `tests/test_test_select.py::test_720_plan_json_names_the_map_the_selection_read`).
- The map is updated, not rebuilt: a rerun test's rows are replaced, a deleted test's go, rows
  below an inserted block move, a new test's come in (`tests/test_map_update.py::test_splice_replaces_rerun_rows_drops_deleted_tests_shifts_the_rest_adds_new_ones`);
  CI and selector changes rerun nothing, no map builds it in full (`tests/test_map_update.py::test_ci_and_selector_changes_rerun_nothing_and_no_map_builds_it_in_full`);
  a changed test file reruns its importers (`tests/test_map_update.py::test_a_changed_test_file_also_reruns_the_tests_that_import_from_it`).
- The update uses only a map that passes the same check, and only the file it checked; the map is uploaded as `map-<pipeline id>.json.gz`, by a push of the default branch, or of a feature branch for its own map (`tests/test_map_update.py::test_only_a_map_a_trusted_pipeline_of_the_branch_uploaded_is_used`, `tests/test_ee_ui_trusted.py::test_720_put_uploads_a_feature_branchs_map_only_from_a_push_of_that_branch`).
- A factory skip is green with `[FACTORY-SKIPPED] <head>` and posts nothing (`tests/test_publish.py::test_a_skip_on_gitlab_is_green_with_a_marker_and_still_publishes_nothing`); the merger refuses it (`tests/test_merger.py::test_a_green_review_that_skipped_itself_is_no_review`).
- Factory jobs are merge-request-only, credentials only in environment `factory` (`tests/test_templates.py::test_gitlab_template_jobs_match_the_merger`); a review retries once, on exit 4 only (`tests/test_review.py::test_gitlab_retries_an_infra_failure_once`).
- No `pip install` in this repository's CI files or in the templates names a package; the packages come from `factory/requirements-ci.txt`, installed with `--require-hashes`, and every entry there has an exact version and a hash (`tests/test_ci_pins.py::test_no_ci_file_installs_a_package_by_name`, `tests/test_ci_pins.py::test_the_requirements_file_is_installed_with_its_hashes`, `tests/test_ci_pins.py::test_every_requirement_is_pinned_with_hashes`, `tests/test_ci_pins.py::test_the_requirements_name_what_the_input_lists`).

## Easy to break

- Nothing deletes old files from the package registry: `ee-ui-tsc` gains one file (a few hundred kB) per green push to the default branch, `test-map` one `map-<pipeline id>.json.gz` per merge, and `ee-ui-kc` one archive (about 100 MB) per `CORE`/`UPSTREAM` pair. Delete old ones in the project's Packages page.
- A hand-run `TEST_MAP_FULL=1` pipeline uploads no map: only a push pipeline does. To rebuild the map, delete the `test-map` package version; the next merge builds it in full (`.gitlab/ee-ui/trusted.py`, `put`).

- Only the `EE_ZONE` of `ee-backend-core` and of `ee-ui-dist` have tests of their own (paths each must and must not
  match, `tests/test_ci_checks.py::test_the_core_release_runs_after_merge_and_on_a_merge_request`,
  `tests/test_ci_checks.py::test_the_built_ui_check_is_planned_for_its_paths_and_required_by_every_tier`);
  the other zones have none: a wrong regex leaves a needed job out of a merge request's plan and
  shows only on the default branch, which runs every check (`tests/test_ci_plan.py` tests the
  plan against the patterns, not the patterns).
- A data file outside `PKG` that a test reads without naming it gets `SELECT none`
  (inferred: rule 4 matches source text only).
- A test whose coverage changes through something the rules do not see (a data file outside
  `PKG` that it reads without naming it) keeps its old rows until it reruns for another reason
  or `TEST_MAP_FULL=1` (inferred: the update reruns only what `select` picks).
- The `[Darwin]` decision reads text, not meaning: a change whose OS branch is in another
  function than the changed line (a helper whose callers branch on `fy_system`) runs `[Linux]`
  only; the default branch's full run catches it after merge (inferred: `os_reach` reads only
  the function or the 20 lines around each changed line). A new marker belongs in `OS_MARKERS`.
- `coverage_map.py` is untested in `test`: `coverage` is not in `requirements-dev.txt`, so
  `tests/test_test_select.py::test_coverage_map_keeps_subprocess_lines_under_their_test` skips.
- `factory-plan` takes a last line other than `SELECT none` or a count as `all`, and a count
  only when the ids file exists (`.gitlab/test-select/plan.py`, `run_selection`).
- A child pipeline's jobs read the merge request through the variables `plan.py` copies into it
  (`FORWARD`); a new `CI_MERGE_REQUEST_*` variable a check reads must be added there, or it is
  empty in the child (inferred: GitLab gives a child pipeline none of them).
- Changing the merger's reading of checks changes `merger/factory-merger.py`, whose vault grant
  is pinned to its content (`merger/bundle.py`, its docstring): the owner grants it again after
  the merge.
- `.factory/ci.gitlab.yml` drifts from the template by hand, and only the retry block is compared
  (`tests/test_review.py::test_gitlab_retries_an_infra_failure_once`). What differs
  (`diff templates/ci.gitlab.yml .factory/ci.gitlab.yml`):
  - the copy has no folder probe: no `gated` check of `.kcfactory/`, no `FACTORY_FOLDER` export,
    and no folder choice in `review-comment`; it archives `factory review .factory` directly;
  - it reads the docs baseline from `.factory/docs-baseline.txt`, and names `review/` where the
    template names the `review/` folder inside `factory/`;
  - it sets `FF_USE_NEW_BASH_EVAL_STRATEGY`, `factory-docs` passes `--line-citations fail`, and
    `repo-wide-merge` sets `FACTORY_REPO_WIDE_PATHS: "tests apps/issue-radar-ee/tests/install"`
    (#240, #495): one pytest run for each path, since the two folders hold modules of one name
    (`tests/test_templates.py::test_repo_wide_merge_runs_each_path_on_its_own_and_fails_when_one_fails`).
    In `apps/issue-radar-ee/tests/install` the mark is on each test that reads a file of the
    checkout's `testenv/` or `skills/` and starts nothing
    (`apps/issue-radar-ee/tests/install/test_repo_wide_marks.py`);
  - the two review models are filled in (`claude-opus-5.5`, `gpt-5.6-sol`);
  - `.factory-review-comment` lacks the template's `before_script: []`.

- `ee-ui`'s `vitest related` misses a test that reads a fork file through a helper it imports
  (a path handed to a function that reads it): `fs-tests` looks at the test's own source only
  (inferred: no such test at `CORE` 8591f3d). The default branch's full run catches it.
- `ui_select.py`'s mapping is a second copy of `port-tests.sh`'s copies, and no test compares
  the two: change both together. A mapped path that the script does not stage selects no test
  for that file; the default branch's full run catches what that misses.

## How to check a change

- Before a push: `bash tools/selected-tests.sh --run --kirocrew <Kiro Crew checkout>` (#474) runs
  what it selects, `test`, then `ee-backend`, then `ee-ui`, stops at the first suite that fails and
  ends with one line per suite: passed, failed, not needed or not run. Exit 0 when every suite
  passed or was not needed, 1 when one failed, 3 when a needed EE suite could not run (no
  `--kirocrew`). Without `--run` it only prints each command (`--target <branch>`, `--base <sha>`
  for an older head). At !143's head before its fix (`7db784b0`, `--base ad39e4d`) it
  selected the 1259 backend tests CI selected, the one that failed there among them.

- `timeout 900 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_test_select.py tests/test_map_update.py tests/test_test_budget.py tests/test_templates.py tests/test_factory_replay.py`
  from the repository root: 146 passed in about 2 min (at a2861485); CI job `test` (`.gitlab/checks.yml`, `test`).
- A local plan against the real map: download it (`glab api projects/<id>/packages/generic/test-map/<version>/map-<pipeline id>.json.gz > map.json.gz`, the newest `map-<id>.json.gz` of the package),
  then `python3 .gitlab/test-select/map_update.py plan --out-dir /tmp/plan --map map.json.gz`.
- A change to `.gitlab-ci.yml`, `.gitlab/checks.yml`, `.gitlab/test-select/` or `.gitlab/ee-ui/trusted.py` runs every check
  in full (rule 1 and `plan.py`); check the merge request's job list and its `factory-plan` log
  (`plan: <job>: runs|not needed, <why>`) by hand. The plan's tests: `tests/test_ci_plan.py`.
- `ee-ui`'s selection: `timeout 120 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_ui_select.py`
  (30 tests, about 1 s); the job prints `ee-ui step: <name> <s> s` per step. What it takes from
  the package registry: `tests/test_ee_ui_trusted.py` (8 passed, about 3 s).

## Decisions

- Tests by change, no shadow period; the full suites after merge are the net. Decided by the repository owner, 2026-11-17 (issue #99).
- Skipped jobs are not red. Same person and date (issue #99).
- A check that does not run is not created, so it shows neither green nor yellow, on the merge
  request and in the list of merge requests. Decided by the repository owner, 2026-11-19 (issue #134).
- The map is updated after a merge, never rebuilt in a 15-minute run; a first build when no map
  exists is the only exception. Decided by the repository owner, 2026-11-18 (issue #111,
  decision 3). The other full builds in "How the map is kept" are the cases where there is no
  map to update (none, an untrusted one, or one of a commit gone from the history) or a person
  asks for one; a dependency change reruns its job, as on a merge request.
- A weekly tests-to-product measure (issue #99); the rule is owned by [AGENTS.md](../../AGENTS.md#tests-have-a-budget).
- Design notes (inferred: not confirmed): [DESIGN.md, a skipped job is not a warning](../../DESIGN.md#2026-11-17-a-skipped-job-is-not-a-warning-99).

## Terms

- **map**: `map.json.gz` from `test-map`, kept in the registry as `map-<pipeline id>.json.gz`:
  the tests that ran each line at one commit; each merge updates it to the new commit.
- **zone**: the paths whose change makes an EE job run on a merge request (`EE_ZONE`, `EE_NOT_ZONE`).

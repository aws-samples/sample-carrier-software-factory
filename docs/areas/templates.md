# Templates

The texts the factory skill copies or fills into a user's repository and onto the instance:
CI jobs, the `AGENTS.md` factory section, the agents' prompts, the review calibration and the
onboarding journal. This repository runs its own factory, so some templates also have an
installed copy here in `.factory/` or `AGENTS.md`.

## Main files

Where each template goes, and who fills it (`templates/<file>`):

| Template | Lands as (user repository or instance) | Filled by | Placeholders |
|---|---|---|---|
| `ci.gitlab.yml` | `<repo>/.kcfactory/ci.gitlab.yml` plus one `include:` line | configure step 5 (`skills/kirocrew-factory/configure.md`, "5. Open the merge request") | `{{model_a}}`, `{{model_a_slug}}`, same for `b` |
| `github-workflow-factory.yml` | `<repo>/.github/workflows/factory.yml` | configure step 5 (same lines) | as above |
| `agents-factory-section.md` | the section between the factory markers in `AGENTS.md` | configure step 5 (`skills/kirocrew-factory/configure.md`, "5. Open the merge request") | none |
| `review-calibration.md` | `<repo>/.kcfactory/review-calibration.md`, trust boundaries filled from the architecture overview | configure step 5 (`skills/kirocrew-factory/configure.md`, "5. Open the merge request") | none, three sections to fill |
| `triage-prompt.md` | `<repo>/.kcfactory/triage-prompt.md` (with Issue Radar EE) | configure step 5 or go-live step 7 (`skills/kirocrew-factory/configure.md`, "5. Open the merge request", `skills/kirocrew-factory/go-live.md`, "7. The triager") | `{{forge}}`, `{{project}}`, `{{cli}}`, `{{read_rules}}` |
| `design-prompt.md` | `<repo>/.kcfactory/design-prompt.md`, copied unfilled | go-live step 7b (`skills/kirocrew-factory/go-live.md`, "7b. Designs in chat (with EE)") | none |
| `additional-prompt.md` | the EE crew's `extra_prompt`, not a file | go-live step 9 (`skills/kirocrew-factory/go-live.md`, "9. The crew") | none |
| `merge-request.md` | the merge request template of the forge (GitLab `.gitlab/merge_request_templates/Default.md`, GitHub `.github/pull_request_template.md`), with the six headings of `factory/schema.md`, "How an issue and a merge request are written" | configure step 5 (`skills/kirocrew-factory/configure.md`, "5. Open the merge request") | none |
| `digest-prompt.md` | `~/factory-<project>/digest-prompt.md` on the instance | go-live step 11 (`skills/kirocrew-factory/go-live.md`, "11. The digest (optional)") | ten, listed there |
| `tier-test-grader.md` | the graders' prompt of the tier test, not committed | configure step 3 (`skills/kirocrew-factory/configure.md`, "The tier test") | `{{project}}`, `{{repo}}`, `{{key}}`, `{{answers}}`, `{{out}}` |
| `backlog-triage-prompt.md`, `backlog-pr-prompt.md` | the two backlog agent crons | onboard, "Backlog" (`skills/kirocrew-factory/onboard.md`, "Backlog") | `{{backlog}}`, `{{checkout}}`, `{{cli}}`, `{{forge}}`, `{{project}}`, `{{read_rules}}`; the triage one also `{{triage_prompt}}` |
| `kcfactory/README.md`, `kcfactory/step.md` | the journal `.kcfactory/journal/` on the onboarding branch | onboard (`skills/kirocrew-factory/onboard.md`, "The branch and the journal") | none |
| `kcfactory/README-start.md` | the journal's front page `.kcfactory/journal/README.md` on the journal branch of a new project | start (`skills/kirocrew-factory/start.md`, "A start that stops") | none |

Placeholder sets: `grep -o '{{[a-z_]*}}' templates/<file>`.

This repository's own copies, and the template each must match:

- `.factory/triage-prompt.md` = `templates/triage-prompt.md` filled for this GitLab project; only
  the header comment and the `{{read_rules}}` command differ (`diff` after substituting
  `{{forge}}`, `{{project}}`, `{{cli}}`). EE's triage crew and the `factory-replay-triage` job read
  it (`.factory/triage-prompt.md`, "Factory triager", `.gitlab/replay.yml`, `factory-replay-triage`).
- The factory section of `AGENTS.md` (`AGENTS.md`, "Factory rules") = `templates/agents-factory-section.md`
  plus the paragraph on `repo_wide` tests and the lines on the EE test gateway, and with this
  repository's calibration path, `.factory/review-calibration.md` (`factory.yml`,
  `review.calibration`), where the template names `.kcfactory/review-calibration.md`, and its
  schema, `factory/schema.md` (this package's source), where the template names
  `.kcfactory/schema.md`, and with a shorter how-to for a crew's screenshots: it names
  `ee-crew picture` and says a picture is never committed to a branch or linked from a commit
  (#456), without the template's steps and its failure rule (#275, #323); this repository's crews learn those from
  `apps/issue-radar-ee/docs/dev-and-test.md`, "5. Click, screenshot, console, network" (`diff`
  of the marked section against the template).
- `.factory/review-calibration.md` = `templates/review-calibration.md`'s "Trust boundaries" and
  "Do not report", filled for this repository; its "Always report" entries are rules in
  `.factory/review-rules.yaml` (#156). `factory.yml`, `review` (`review.calibration`,
  `review.rules`) points the review at both.
- `.factory/ci.gitlab.yml` is this repository's copy of `templates/ci.gitlab.yml`, changed by
  hand; the CI and test selection area owns it and lists how the two differ
  ([ci-and-test-selection.md](ci-and-test-selection.md), "Easy to break").
- No copy of `templates/design-prompt.md` here: `ls .factory/design-prompt.md` finds none, so EE
  starts a design chat with its built-in text (`skills/kirocrew-factory/go-live.md`, "7b. Designs in chat (with EE)").

## Talks to

- Used by: Factory skill, which fills and copies them (`skills/kirocrew-factory/configure.md`, "5. Open the merge request", `skills/kirocrew-factory/go-live.md`, "7. The triager").
- Used by: the bundle, which ships `templates/` but not `.factory/` (`tools/build_bundle.py`, `NOT_SHIPPED`).
- Used by: `tools/upgrade.py`, which hashes seven templates (the two CI files, the `AGENTS.md` section, the
  calibration, the two prompts and the merge request template) and names those that changed, or are
  new in the package, since
  the install, without touching the filled files (`tools/upgrade.py`, `TEMPLATES`).
- Uses: Merger, Factory rules, AI review: the CI templates unpack the installed copy from the default
  branch and run its scripts (`tests/test_templates.py::test_scripts_come_from_the_default_branch_on_both_forges`).
- Uses: the review reads the calibration file from the target ref, the merge request's copy only
  while the target has none (`review/prepare.py`, `build`, `tests/test_review.py::test_bootstrap_uses_the_checkout_copy`).

## Must stay true

- Every `python3 -m` of the CI templates runs isolated, `python3 -I -m pip ...` (#640): a bare `-m` puts the job's working folder, the merge request's checkout, first on `sys.path`, so a `pip.py` there would run inside the job. The only exception is a call that runs the merge request's tests on purpose (`python3 -m pytest` in `repo-wide-merge`, a job with no factory credentials), each under a `No -I: this runs the code of the merge request` comment; a job of the `factory` environment has none (`tests/test_templates.py::test_640_every_python_m_runs_isolated_or_says_it_runs_the_merge_requests_code`, `tests/test_templates.py::test_640_no_job_of_the_factory_environment_runs_python_m_without_isolation`, `tests/test_templates.py::test_640_the_install_step_does_not_import_a_pip_py_of_the_checkout`).
- The CI templates define exactly the jobs the merger requires (`tests/test_templates.py::test_gitlab_template_jobs_match_the_merger`, `tests/test_templates.py::test_github_template_jobs_match_the_merger`).
- Every `uses:` of the GitHub workflow is pinned to a full commit SHA with its release in a comment: the review jobs hold `KIRO_API_KEY` and run these actions (#8, `tests/test_templates.py::test_every_action_of_the_github_workflow_is_pinned_to_a_commit`).
- CI jobs take the installed copy from the default branch, one folder and never a mix: a
  `.kcfactory/` that holds `fcore.py` and that `factory.yml`'s `gate_paths` gates (`.kcfactory/**`
  or `**`, read with a YAML parser and no factory code), else `factory/`; an ungated `.kcfactory/`
  is ignored. The copy lands in `$FACTORY_DIR/factory/` whichever folder it was, and the job
  exports the chosen name as `FACTORY_FOLDER` (`.kcfactory` or `factory`) for the scripts'
  defaults; the review comment takes `publish.py` from the same folder
  (`tests/test_templates.py::test_each_template_chooses_one_folder_in_order`,
  `tests/test_templates.py::test_the_review_comment_takes_publish_py_from_the_same_folder`).
  The merge request's copy is used only when the default branch has none (`tests/test_templates.py::test_bootstrap_uses_the_merge_requests_copy_on_both_forges`); on GitHub only for an owner or member (`tests/test_templates.py::test_github_bootstrap_runs_the_pull_requests_copy_only_for_an_owner_or_member`).
- No `pip install` of the CI templates names a package (#622): the jobs install the copy's
  `requirements-ci.txt` (`factory/requirements-ci.txt` of the package, `.kcfactory/` in a
  repository, `factory/` in the legacy layout) with `--require-hashes`. Every job that holds the
  API key takes the default branch's file, from the folder its scripts come from, so a merge or
  pull request cannot choose the packages that run next to the key: on GitHub since #666, on
  GitLab since #707 (`.factory-base`). The request's own file only in the bootstrap, or while
  the default branch has none, and then only for an owner or member on GitHub, and on GitLab only
  for a merge request of the project itself, never a fork's: a branch of the project is pushed
  by one of its members, and a fork's pipeline runs in the project only when a maintainer runs it
  there (`tests/test_templates.py::test_gitlab_jobs_with_the_api_key_install_the_default_branchs_packages`,
  `tests/test_templates.py::test_gitlab_merge_requests_packages_only_from_this_project`). The same
  check holds the GitLab bootstrap of the scripts. `repo-wide-merge` has no key (it runs the merge
  request's code, outside the `factory` environment), so it keeps the merge result's own file.
  The GitHub side (`tests/test_templates.py::test_the_jobs_with_the_api_key_install_the_default_branchs_packages`,
  `tests/test_templates.py::test_the_pull_requests_packages_only_behind_the_author_check`,
  `tests/test_ci_pins.py::test_an_upgrade_of_a_factory_from_before_622_keeps_the_default_branchs_scripts`:
  that list is chosen before the gate is read, so the scripts stay the default branch's, and with
  no list and no PyYAML the run stops rather than run the pull request's copy;
  `tests/test_ci_pins.py::test_a_github_pull_request_from_before_the_upgrade_takes_the_default_branch_s_list`).
  Each GitHub job installs into a virtual environment it makes under `$RUNNER_TEMP`, as the
  runner's system Python refuses packages (#666,
  `tests/test_templates.py::test_every_github_package_install_goes_into_an_environment_the_job_made`).
  The jobs that use the shared `FACTORY_VENV_INSTALL` put its `bin` first on `$GITHUB_PATH`
  (`tests/test_templates.py::test_the_shared_install_script_makes_the_environment_and_puts_it_on_the_path`);
  the review comment jobs, which have one step, make their own only when the runner has no
  PyYAML and run `publish.py` with that environment's `python3` directly
  (`tests/test_publish.py::test_github_comment_job_without_pyyaml_runs_publish_in_its_own_environment`).
  The header says what can still reach the key: a workflow file a branch brings, and the
  Apps' Workflows: write (`tests/test_templates.py::test_the_github_header_says_what_can_still_reach_the_api_key`).
  The review comment, which has no checkout, installs from the default branch
  (`tests/test_ci_pins.py::test_no_ci_file_installs_a_package_by_name`,
  `tests/test_publish.py::test_github_comment_jobs_may_write_hold_no_key_and_run_only_the_default_branch`);
  while the default branch has no file it posts nothing, which no test runs.
  A repository's own `requirements-dev.txt` is still installed as it is.
- Every GitHub job with the API key unpacks the factory behind the author check and names a fixed runner image (`tests/test_templates.py::test_every_github_job_with_the_api_key_unpacks_the_factory_behind_the_author_check`, `tests/test_templates.py::test_every_github_job_names_its_runner_image_and_none_takes_the_moving_label`).
- Scripts and prompts fetch and check out branches by full ref, never a short name (`tests/test_templates.py::test_no_prompt_tells_an_agent_to_fetch_or_check_out_a_branch_by_its_short_name`, `tests/test_templates.py::test_no_script_names_a_remote_branch_by_its_short_name`).
- The GitHub workflow listens to `pull_request` and `pull_request_target` (#712,
  `docs/designs/workflow-key.md`, section 1): factory-tier on both, factory-docs and
  `repo-wide-merge` on `pull_request` only, the two reviews on `pull_request_target` for a pull
  request of the repository (never a fork), with no cache action and no step that runs a file
  of the checkout, and on `pull_request` only while the default branch's copy of the workflow has
  no `pull_request_target` trigger (factory-tier's `target_run`): the bootstrap, for an owner or
  member (`bootstrap`), and the first upgrade from a workflow before #712
  (`tests/test_templates.py::test_712_the_first_upgrade_to_this_template_is_reviewed_on_pull_request`). `FACTORY_FROM_TARGET` never runs the pull request's copy
  or installs its list under `pull_request_target`. One concurrency group per event
  (`tests/test_templates.py::test_712_each_job_runs_on_the_events_of_the_designs_table`,
  `tests/test_templates.py::test_712_on_pull_request_target_the_keyed_jobs_run_no_file_of_the_checkout`,
  `tests/test_templates.py::test_712_the_bootstrap_runs_on_pull_request_only_and_factory_tier_says_so`).
- The AGENTS section starts and ends with the factory markers (`tests/test_templates.py::test_agents_section_has_markers_and_no_workshop_names`).
- The triager posts its comment before its label, finishes a label that failed, and re-triages on a person's `factory::for_triage`; the last is checked on both triage copies (`tests/test_templates.py::test_triager_comments_before_it_labels`, `tests/test_templates.py::test_triage_comment_without_its_label_is_finished_not_skipped`, `tests/test_templates.py::test_a_person_asks_for_a_new_triage_with_for_triage`).
- The triager's `Spec:` sample parses with the merger's parser (`tests/test_tier_effects.py::test_triage_prompt_asks_for_the_spec_line_the_parser_reads`).
- Crew prompts move tiers only up and work only the own stream in `own` mode (`tests/test_tier_effects.py::test_crew_prompts_move_tiers_up_only`, `tests/test_templates.py::test_prompts_take_only_the_own_stream_on_both_forges`).
- Every design text defines a step the same way, with the step limit EE accepts (`tests/test_design_texts.py::test_every_design_text_says_what_a_step_is_and_the_limit_ee_design_takes`).
- Every design has one shape, the same sections in the same order: in full in `factory/schema.md`, "The shape of a design", and in the design prompt's Stage 2; the factory section, `AGENTS.md` and EE's built-in design prompt name the sections and point there (`tests/test_design_texts.py::test_one_shape_for_a_design_in_the_schema_the_prompt_and_both_factory_sections`).
- Backlog markers and labels equal the tool's (`tests/test_backlog.py::test_prompt_markers_and_labels_match_the_tool`); the digest's placeholders are the ones go-live documents (`tests/test_digest_prompt.py::test_placeholders_are_the_documented_ones`).
- The grader classifies before it reads answers (`tests/test_tier_outlook.py::test_grader_template_classifies_first_and_reports_both_errors`); a journal step has a plan, then a result (`tests/test_journal.py::test_step_template_has_a_plan_then_a_result`).
- No template names internal tools or hosts (`tests/test_templates.py::test_no_workshop_names_in_code`, `tests/test_no_internal_refs.py::test_installer_tree_names_no_internal_tools_or_hosts`).

## Easy to break

- A rule changed in `templates/triage-prompt.md` but not in `.factory/triage-prompt.md`: this
  repository's triager and its replay keep the old rule (`.gitlab/replay.yml`, `factory-replay-triage`). Only one test
  reads both copies (`tests/test_templates.py::test_a_person_asks_for_a_new_triage_with_for_triage`);
  the rest is left to the review's `factory_consistency` lens (`review/prompt/lenses/factory_consistency.md`).
- The same drift between `templates/agents-factory-section.md` and `AGENTS.md`: no test compares
  them (`grep -rn agents-factory-section tests/` finds no comparison).
- An example in the triage prompt that describes an item of the project's history gives the
  tier test its answer (`templates/triage-prompt.md`, "Factory triager").
- A change to `review-calibration.md`, `digest-prompt.md`, `tier-test-grader.md`,
  `backlog-pr-prompt.md` or `kcfactory/` is not T5 and is no gate path, so no replay runs and no
  person has to approve it (`factory.yml`, `tiers`, `review`). Whether that is intended (inferred: no note says).
- A new template that configure fills needs adding to `TEMPLATES` in `tools/upgrade.py`, or an
  upgrade never names its changes (inferred: from `tools/upgrade.py`, `TEMPLATES`). The triage and
  design prompts are in it since #74; the person still refills them by hand (`skills/kirocrew-factory/go-live.md`, "7b. Designs in chat (with EE)").
- A placeholder renamed in one template but not in the step that fills it: only the digest
  and the CI model names are checked (`tests/test_digest_prompt.py::test_placeholders_are_the_documented_ones`, `fill()` in `tests/test_templates.py`).

## How to check a change

- `timeout 900 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_templates.py tests/test_design_texts.py tests/test_digest_prompt.py tests/test_journal.py tests/test_tier_outlook.py tests/test_tier_effects.py tests/test_upgrade.py tests/test_backlog.py tests/test_publish.py`: 299 tests, about 11 s (run on this tree).
- CI job `test` (`.gitlab/checks.yml`, `test`); on a merge request it runs the tests that name the
  changed template, else the whole job (`.gitlab/test-select/selection.py`).
- By hand: the two `diff`s above for the installed copies.

## Decisions

None on record yet; design notes: `DESIGN.md`, "2026-10-29" (calibration file, vendored copies, the
`AGENTS.md` section) and `DESIGN.md`, "2026-11-08, the CI jobs' scripts from the default branch" (scripts from the default branch) (inferred: not confirmed).

## Terms

- **Installed copy**: a template filled for this repository and committed here.

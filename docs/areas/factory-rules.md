# Factory rules

The code that reads `factory.yml` and decides, without a model, a merge request's tier, its
checks, its scope and whether it may merge; plus the forge adapters, the docs freshness gate and
two onboarding tools. Every config key is in [factory/schema.md](../../factory/schema.md).

## Main files

- `factory/fcore.py`: `Config`, globs, the `Forge` interface, tiers, scope, overrides,
  `check_mr`; no network (`factory/fcore.py`).
- `factory/forges.py`: the GitLab and GitHub adapters, HTTP through a `Transport` that tests
  replay (`factory/forges.py`).
- `factory/tier.py`: the `factory-tier` job's dotenv (`factory/tier.py`).
- `factory/docs_gate.py`: the `factory-docs` job and its finding kinds (`factory/docs_gate.py`).
- `factory/backlog.py`: backlog state for the backlog crons (`factory/backlog.py`).
- `factory/mirror.py`: feeds an onboarding mirror; not shipped (`factory/mirror.py`).
- `factory/schema.md` (every key), `factory/factory.example.yml` (an example), `factory.yml`
  (this repository's rules), `.factory/docs-baseline.txt` (accepted `factory-docs` debt).

## Talks to

- Used by: Merger, through `check_mr` and `mr_tier`, built into `merger/factory-merger.py` by
  `merger/bundle.py` (`merger/bundle.py`, `PARTS`, [merger/README.md](../../merger/README.md)).
- Used by: AI review, through `feature_config`, `issue_tier`, `is_crew_author` and `review_job`
  (`review/prepare.py`, `review/publish.py`).
- Used by: the CI jobs `factory-tier` and `factory-docs`, with the scripts from the default
  branch (`.factory/ci.gitlab.yml`, `.factory-base`, `factory-tier`, `factory-docs`).
- Used by: `factory-replay` (`tools/factory_replay.py`, `replay_tree`) and `tools/upgrade.py`, which installs
  `factory/` without `mirror.py` (`tests/test_upgrade.py::test_this_package_installs_whole`).
- Used by: Factory skill, `factory/backlog.py` in the backlog crons and `factory/mirror.py` in
  onboarding step 3 (`skills/kirocrew-factory/onboard.md`, `skills/kirocrew-factory/diagnose.md`, "Report").
- Uses: the forge APIs only through `factory/forges.py`; PyYAML is the one dependency
  (`factory/fcore.py`).

## Must stay true

- `fcore.gates_kcfactory` reads a `gate_paths` entry as written, as the gate matcher does:
  only the literal `.kcfactory/**` or `**` gates `.kcfactory/`
  (`tests/test_merger_kcfactory.py::test_a_gate_entry_is_read_as_written_as_the_gate_matcher_reads_it`).
- The merger and `factory-tier` compute the same tier: both call `fcore.mr_tier`
  (`factory/fcore.py`, `factory/tier.py`).
- `merger/factory-merger.py` is exactly the build of its sources, and loads unregistered in
  `sys.modules`, hence NamedTuples, no dataclasses (`factory/fcore.py`,
  `tests/test_templates.py::test_bundle_is_up_to_date`, `tests/test_templates.py::test_bundle_runs_as_a_cron`).
- `Config` refuses what the schema forbids, such as a design tier with `automerge: true` or
  `crew` sharing an account with `humans` (`tests/test_templates.py::test_config_refusals`,
  `tests/test_tier_effects.py::test_a_design_tier_cannot_merge_alone`,
  `tests/test_scope.py::test_crew_and_humans_must_not_overlap`).
- The example and this repository's `factory.yml` load
  (`tests/test_templates.py::test_example_config_is_valid`,
  `tests/test_tier_effects.py::test_this_repositorys_t5_covers_its_gate_rules`).
- Tiers only go up; a first tier counts only from `humans` or `triager`
  ([schema.md, tiers](../../factory/schema.md#tiers);
  `tests/test_tier.py::test_highest_issue_wins_and_lowering_needs_a_person`,
  `tests/test_tier.py::test_first_tier_from_someone_outside_humans_and_the_triager_is_the_highest`).
- A change to a T5 path makes the merge request T5; an unsorted issue gets the highest tier
  without `paths` (`tests/test_tier_effects.py::test_an_unsorted_issue_is_the_highest_tier_not_picked_by_paths`,
  `tests/test_tier_effects.py::test_a_merge_request_that_changes_a_t5_path_is_t5_and_needs_its_checks`).
- A feature branch's `factory.yml` only tightens ([schema.md, designs](../../factory/schema.md#designs);
  `tests/test_merger.py::test_feature_branch_rules_are_stricter_never_looser`,
  `tests/test_merger.py::test_the_feature_branch_cannot_loosen_the_step_rules`).
- In own mode the scope label counts only from `humans`, and a failed forge read is out of
  scope; in full mode it is a red job
  (`tests/test_tier.py::test_own_mode_scope_label_from_someone_outside_humans_does_not_count`,
  `tests/test_tier.py::test_unreadable_forge_is_out_of_scope_in_own_mode_only`).
- One exception, on a closed issue only: the merger's `factory: main red` issue, when an
  account listed in `merger` added both that label and the scope label (`factory/fcore.py`,
  `red_issue_by_merger`); another bot, or the red label from another account, still does not
  count (`tests/test_tier.py::test_the_repair_of_the_merger_red_issue_is_in_scope_with_both_reviews`,
  `tests/test_tier.py::test_a_scope_label_from_another_bot_still_does_not_count`,
  `tests/test_tier.py::test_the_exception_needs_the_merger_to_add_both_labels`).
- A token never follows a redirect to another origin; URLs are https or loopback http
  (`tests/test_forge_transport.py::test_redirect_to_another_origin_does_not_carry_the_token`).
- A GitLab approval counts only after the head's latest push; a bot approver never counts
  (`tests/test_merger.py::test_gitlab_approval_of_a_then_head_b_does_not_count`,
  `tests/test_merger.py::test_approval_by_a_bot_listed_in_humans_does_not_count`).
- `AREA-MAP` is never baselined; a baselined finding that is gone is reported as fixed; brace
  globs expand within limits (`tests/test_docs_gate.py::test_area_map_differs_fails_and_is_not_baselinable`,
  `tests/test_docs_gate.py::test_baseline_holds_debt_and_reports_fixed`,
  `tests/test_docs_gate.py::test_brace_expansion_is_bounded`).
- `COPIED-CASE` (#549): a `triage.borderline` case of `factory.yml` that is one of the package's
  `factory.example.yml`, word for word (spacing and letter case aside), fails `factory-docs` and is
  never baselined; with no example file next to the script (an older install) there is nothing to
  compare (`tests/test_docs_gate.py::test_a_borderline_case_copied_from_the_example_fails_and_is_not_baselinable`).
- With `--base <sha>` a `path:N` citation into a file the merge request changes is `LINE-CITE`:
  a warning, or a failure with `--line-citations fail`, which this repository's `factory-docs`
  job passes (inferred: no test checks the job's arguments); docs cite a function, a heading or a CI job instead
  (`tests/test_docs_gate.py::test_a_line_citation_into_a_file_the_merge_request_changes_is_a_finding`).
- `factory/backlog.py` and `factory/mirror.py` never print a token, and the mirror never writes
  to the live repository (`tests/test_backlog.py::test_token_never_printed`,
  `tests/test_mirror.py::test_cli_forge_error_hides_tokens`,
  `tests/test_mirror.py::test_push_to_the_live_repository_is_refused`).
- The docs baseline only shrinks without a person: `.factory/**` is a gate path
  (`.factory/docs-baseline.txt`, `factory.yml`, `gate_paths`).
- What the merger, the review, the tier job or an `ee-crew` command does on one code host only is
  marked `GitLab only (#<issue>)` or `GitHub only (#<issue>)` with the open issue for the other,
  and the release note's section "Differs by code host" is built from those markers
  (`tools/code_host_markers.py`, `tests/test_code_host_markers.py::test_every_code_host_marker_names_its_issue`).

## Easy to break

- An edit to `factory/fcore.py` or `factory/forges.py` without `python3 merger/bundle.py` fails
  the bundle test; after the merge the gateway's merger, whose token is pinned to the file's
  content, must be registered again (`tests/test_templates.py::test_bundle_is_up_to_date`,
  [merger/README.md](../../merger/README.md)).
- A name imported from `fcore` in `factory/forges.py` without `# bundle: drop` breaks the build
  (`factory/forges.py`).
- A new file under `tests/` needs an area: a glob in `factory.yml` `areas` and the same row in
  the `AGENTS.md` table. Else a change to it alone loads no area doc in a review. The test
  (`tests/test_docs_gate.py::test_every_file_under_tests_of_this_repository_has_an_area`) is marked
  `repo_wide`, so it runs on every merge request (`.gitlab/test-select/selection.py`,
  `with_repo_wide`, #160): a new test file without an area fails it on that merge request.
- A new `Forge` method needs both adapters and `Fake` in `tests/harness.py`
  (inferred: no test lists the methods).
- A new key needs `Config`, `factory/schema.md` and the example together; nothing checks it
  (`grep -n schema.md tests/*.py` finds no key test).
- `factory/docs_gate.py` without `--baseline .factory/docs-baseline.txt` reads its default
  baseline under `factory/`, which this repository does not have, and reports all debt as new
  (`factory/docs_gate.py`).
- GitLab runners prefix log lines with a timestamp; anchor and skip parsing must allow it
  (`tests/test_merger.py::test_anchors_are_read_from_a_gitlab_log_with_timestamps`).
- In own mode a missing `FACTORY_READ_TOKEN` puts every merge request out of scope, silently
  (`tests/test_tier.py::test_gitlab_without_read_token_is_out_of_scope_in_own_mode_only`).
- T5 `paths` changed without the replay jobs' `changes:` in `.gitlab-ci.yml`
  (`tests/test_factory_replay.py::test_the_ci_jobs_take_tool_and_states_from_the_default_branch_and_credentials_only_where_confined`),
  or `areas` without the `AGENTS.md` table (`factory-docs`, `AREA-MAP`), fails.

## How to check a change

- `timeout 900 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_tier.py tests/test_tier_effects.py tests/test_tier_outlook.py tests/test_scope.py tests/test_docs_gate.py tests/test_backlog.py tests/test_mirror.py tests/test_forge_transport.py`:
  536 tests, about 8 s.
- After a change to `factory/fcore.py`, `factory/forges.py` or `factory.yml`, also
  `tests/test_merger.py`, `tests/test_templates.py`, `tests/test_factory_replay.py`.
- `python3 factory/docs_gate.py --baseline .factory/docs-baseline.txt --base origin/beta/v0.2 --line-citations fail`
  after a doc or `areas` change; without `--base` a line citation is not checked, and CI fails on it.
- CI: `test` (`.gitlab/checks.yml`, `test`) runs `tests` and `apps/factory-costs/tests` in full on
  the default branch and only the selected tests on a merge request (`AGENTS.md`, "Commands"); `factory-tier` and `factory-docs`
  run this area's scripts on every merge request (`.factory/ci.gitlab.yml`, `factory-tier`).

## Decisions

- T1 and T2 merge on green checks (`automerge: true`): the repository owner, issue #99, description.
- The triager sets the tier; the review does not dispute it: the repository owner, issue #99,
  description.
- The two code hosts drifting apart is a defect: a change made for one names the issue for the
  other: the repository owner, issue #545, description.
- Design notes, not decisions (inferred: not confirmed):
  [feature-branch rules, the area map](../../DESIGN.md#2026-10-29-found-while-building-the-code),
  [tiers by product effect](../../DESIGN.md#2026-11-01-tiers-by-product-effect).

## Terms

- **Path tier**: the tier a merge request gets from the files it changes (`fcore.path_tier`).
- **Baseline**: `factory-docs` findings accepted as debt; reported, not failing.
- **Mirror**: a copy of a live repository that onboarding feeds with real work.

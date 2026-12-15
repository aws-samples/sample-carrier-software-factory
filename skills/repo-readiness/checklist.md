# Readiness checklist: item ids and their practices

The items this skill judges live in the practices base next to this file, `kb/`. Each
former checklist item is one practice there. This file keeps the item ids (S1-S8, F1-F12,
C1-C6) that reports, plans and the other skill files use, and says which practice each one
is. The text of an item, its Checks, its statuses and its level are in `kb/` and nowhere
else.

## How to read the base

The files are plain markdown; read them as text. Nothing has to be installed for it.

- `kb/readme.qmd.md`: how a Check is answered, how a practice is judged (the five statuses,
  the evidence, what counts for a level), and the levels with their members. Read it whole
  before you judge anything.
- `kb/engineering/readiness-start.qmd.md`, `readiness-finish.qmd.md`,
  `readiness-support.qmd.md`: the 26 readiness practices, in item order.
- `kb/engineering/terms.qmd.md`, `kb/factory/terms.qmd.md`: the words the practices use as
  known (area, entry point, fast check, main clone, fresh working copy, and others).
- The other files of `kb/engineering/` and all of `kb/factory/`: the wider base
  (`assess.md`, "The wider base").

A practice starts at a heading that ends in `[[<id>: Practice]]`. Under it: the fields
`level` and `blocking` when it has them, then Statement, Why, Needed when, Checks (each a
heading of its own), Example, How to check, Propose. Judge a practice by its Checks and by
How to check; Needed when says when it is n/a; Propose is what the plan offers.

## Items

| Item | Title | Practice id | File in `kb/engineering/` | `level` | `blocking` |
|---|---|---|---|---|---|
| S1 | Entry point | `entry_point_read_first` | `readiness-start.qmd.md` | `start_map` | true |
| S2 | Areas | `areas_follow_code` | `readiness-start.qmd.md` | `start_map` | true |
| S3 | Area contracts | `area_contract_per_area` | `readiness-start.qmd.md` | `start_contracts` | true |
| S4 | Architecture overview | `architecture_overview_matches_code` | `readiness-start.qmd.md` | `start_contracts` | true |
| S5 | Decisions | `decisions_recorded_with_reason_and_person` | `readiness-start.qmd.md` | `start_contracts` | true |
| S6 | Terms | `domain_terms_defined_once` | `readiness-start.qmd.md` | `start_verified` | no |
| S7 | Docs are current | `docs_claims_match_code` | `readiness-start.qmd.md` | `start_verified` | no |
| S8 | Question test | `docs_answer_questions_from_real_changes` | `readiness-start.qmd.md` | `start_verified` | no |
| F1 | Clean install | `clean_install_unattended` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F2 | Build | `builds_from_fresh_copy` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F3 | Tests run | `tests_pass_on_default_branch` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F4 | Tests are stable | `tests_same_on_second_run` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F5 | Fast check | `one_fast_check_command` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F6 | Clean and independent worktree | `working_copy_clean_and_independent` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F7 | Worktrees do not interfere | `working_copies_do_not_interfere` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F8 | Local matches CI | `local_checks_match_pipeline` | `readiness-finish.qmd.md` | `finish_change_and_verify` | true |
| F9 | App starts isolated | `app_starts_on_chosen_port` | `readiness-finish.qmd.md` | `finish_see_it_run` | no |
| F10 | Visual check | `output_checked_by_sight` | `readiness-finish.qmd.md` | `finish_see_it_run` | no |
| F11 | Services start locally | `services_start_per_working_copy` | `readiness-finish.qmd.md` | `finish_see_it_run` | no |
| F12 | End-to-end tests | `end_to_end_tests_on_chosen_port` | `readiness-finish.qmd.md` | `finish_see_it_run` | no |
| C1 | Secrets and access | `secrets_and_access_listed` | `readiness-support.qmd.md` | `support` | no |
| C2 | Existing agent rules | `agent_rules_inventoried` | `readiness-support.qmd.md` | `support` | no |
| C3 | Dangerous paths | `costly_paths_listed` | `readiness-support.qmd.md` | `support` | no |
| C4 | Source of truth | `source_of_truth_named` | `readiness-support.qmd.md` | `support` | no |
| C5 | Designs and approval | `designs_have_place_and_decider` | `readiness-support.qmd.md` | `support` | no |
| C6 | CI size and honest statuses | `pipeline_size_and_honest_statuses_known` | `readiness-support.qmd.md` | `support` | no |

The base says "working copy" where this skill's commands say "git worktree", "pipeline"
for CI, "code host" for the forge and "proposed change" for a merge request.

## Levels

A level is computed from the practices' own fields, never from this table: collect every
practice of `kb/` whose `level` field has the value, and the level is reached when each of
them is pass or n/a (F12 only with a user interface), and every level below it is reached. `kb/readme.qmd.md`, "Levels and
blocking", is the rule; the lines below only name the same members by item id.

- Start: `none` (S1 or S2 is not pass); `map` (`start_map`: S1, S2); `contracts` (plus
  `start_contracts`: S3, S4, S5); `verified` (plus `start_verified`: S6, S7, S8).
- Finish: `Not ready` (any of F1-F8 is not pass); `Change and verify`
  (`finish_change_and_verify`: F1-F8); `See it run` (plus `finish_see_it_run`: F9-F11, and
  F12 if the project has a user interface).
- Support (`support`: C1-C6): no level, a finding each, reported every time.

The 13 practices with `blocking: true` are S1-S5 and F1-F8: the members of `contracts` and
of `Change and verify`. A software factory reads the two levels they make: Finish `Change and
verify` allows T1 and T2, Start `contracts` allows T3 and T4 (`kirocrew-factory/configure.md`,
step 1). No other practice of the base carries the field, and a practice without it
stops nothing, whatever its status.

A practice with a Check that applies and is answered unknown is unknown, never pass.

## What this skill adds to a practice

The base names no product and no tool. These lines belong to this skill and are read
together with the practice:

- S2, S3: the area doc template and the layout rules are in `docs.md`.
- F8: no forge access is needed. Without it, F8 is judged from the CI file in the tree, as
  its practice says, and the report says "pipelines and settings not read: no forge access".
  That note does not make F8 unknown. A workflow that does not gate a change (a scan, a
  benchmark or a bot on a schedule, after the merge, or one that cannot fail the change) is a
  finding under F8, not a lower grade; when neither the tree nor the code host says whether it
  can fail a change, it is a finding with "not read: needs the code host".
- F3: its Check `new_test_runs_unedited` fails a test command that lists its tests by name
  (in the command, a script it calls or a pipeline job). A software factory puts that file
  under a gate path, where a crew's edit waits for a person's approval, so a crew's new test
  can merge without ever running
  (`kirocrew-factory/configure.md`, step 2, `gate_paths`; #550). Remediate rewrites the
  command to find the tests by a rule.
- S5: records agents wrote for themselves are design notes, not decisions (`docs.md`).
- S8: the files of the test, the command that starts the fresh agent and who may start it
  are in `assess.md`, "Question test (S8)". In Remediate, S7 and S8 are run again on the
  new docs (`remediate.md`).
- C6: report the suites, their times and a monorepo as facts of the CI: they are no reason
  for a child pipeline. The remedy `large-ci.md` applies only when C6 found a job that
  skips its own work, or a job added in this merge request would have to skip. Also count
  the tests marked `repo_wide`: the tracked test files that name the mark
  (`git ls-files | grep -E '(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$' | xargs grep -l repo_wide`).
  With none, write in the report that no test is marked `repo_wide` yet, so the factory's
  job `repo-wide-merge` passes on every merge request with one line and runs nothing
  (#301). Say what marking one gives: a test that checks the repository as a whole (every
  link, every config file against its schema) then runs on each merge request merged into
  its target as the target is just before the merge, so a change that breaks only together
  with another merged one is stopped before it merges.

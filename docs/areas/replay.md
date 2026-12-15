# Factory replay (T5)

Runs a T5 merge request's changed factory rules on this repository's own history and fails
when an outcome differs from today's without a reason in the description. The T5 rule and the
`Replay:` line format are owned by [factory/schema.md](../../factory/schema.md#tiers) (the T5
bullet); this doc covers how the tool and its jobs do it.

**Off for now (owner, 2026-11-21).** `factory-replay` is not in T5's `checks` in `factory.yml`, so
the plan gives the replay child only `no-check-needed` and the merger does not ask for it. On
2026-11-21 the replay took about 80% of the model time while the model service throttled every
review for 4.5 hours, and its rows were not stable on an unchanged prompt. It comes back as
part of the detective's daily run (#89). The tool, the jobs and the records stay as they are.

## Main files

- `tools/factory_replay.py`: the tool; subcommands `merger`, `triage-prepare`, `triage-parse`,
  `triage-compare`, `review-run`, `review-compare`, `record-merger`, `record-triage`.
- `tools/replay-agent.sh`: one confined model run (triage batch or one review).
- `.factory/replay/`: 5 merge request states (`merger/`) and 6 triaged issues with their tier
  (`triage/`), one JSON each, invented (#265). `review/599.*` (#599) is a review's stream and verdict where one of seven lens calls was throttled and only that lens ran again; a test reads it, no replay job does (`tests/test_review.py::test_the_replay_case_of_a_failed_lens_next_to_six_finished_ones`). `611.json` (#600) is a merge request that makes a
  sentence of `UPGRADE-NOTE.md` stale ("the 20 numbered lines", now 19) and leaves the file, so
  its review must give that line no blocking finding (`tests/test_review.py::test_a_stale_line_of_the_release_note_is_advisory_unless_the_note_is_changed`). In the records, the people and accounts (`ada`, `crew-bot`,
  `triager-bot`, `merger-bot`, `review-bot`, `other-bot-<n>`), titles, descriptions and prose
  are made up. A merger state keeps the head, the paths, the checks and the times of a real
  merge request of this repository, because the review part checks out that head and its merge
  commit; on those facts it gives the outcome the real one gave. The merger part gives the rules
  those invented names in place of `factory.yml`'s (`tools/factory_replay.py`, `REPLAY_PEOPLE`,
  `_harness_rules`). `record-merger` and `record-triage` write what the forge holds: replace its
  people, accounts, hosts and paths before a commit, or `tests/test_no_internal_refs.py` fails.
- `.gitlab-ci.yml`: `.factory-replay-rules` and the `replay` trigger job (`.gitlab-ci.yml`,
  `.factory-replay-rules`, `replay`).
- `.gitlab/replay.yml`: `.replay-base`, `.factory-replay-src`, `.factory-replay-model` and the
  jobs `factory-replay-merger`, `factory-replay-triage`, `factory-replay-review`,
  `factory-replay`, which run in the `replay` child pipeline (#134; `.gitlab/replay.yml`, its
  header comment).

## Parts and when they run

- #720 part 4: while no tier in factory.yml lists `factory-replay` (off since 2026-11-21),
  `FACTORY_REPLAY` in `.gitlab-ci.yml` is `"off"` and neither `factory-replay-plan` nor the
  `replay` child is created (`.factory-replay-rules`, first rule): they only queued for runners
  and held the merger. To bring it back, list `factory-replay` in a tier and set the variable to
  `"on"` in the same merge request; a test holds the two together
  (`tests/test_factory_replay.py::test_720_the_replay_jobs_are_off_exactly_while_no_tier_lists_factory_replay`).
- The `replay` child pipeline exists only on a merge request with label `tier::5`, or that
  changes a T5 path or `AGENTS.md`; elsewhere GitLab does not create it (`.gitlab-ci.yml`,
  `.factory-replay-rules`, `replay`). It starts after both AI reviews. `factory-replay-plan`
  decides which parts it holds before it starts, after `factory-tier` (`.gitlab/test-select/plan.py`,
  `replay_plan`): none when the tier's checks lack `factory-replay` or the merge request is out
  of scope, and a part with nothing to replay is not created, so no replay job ends green
  having replayed nothing.
- Merger (`factory-replay-merger`, no credentials, 15 min): every state in
  `.factory/replay/merger/` runs through the default branch's merger and the merge request's,
  each with its own `factory.yml`, against the fake forge of `tests/harness.py`; it writes
  `.replay/merger-rows.json` (`.gitlab/replay.yml`, `factory-replay-merger`, `tools/factory_replay.py`, `_outcome`).
- Triage (`factory-replay-triage`, 3 batches x 3 runs, #164): only when the triage prompt or a tier's
  `label`/`triage` text changed; the plan reads that as `triage-prepare` does, which still
  exits 4 with no model run if it finds them the same (`.gitlab/test-select/plan.py`,
  `triage_texts`; `tools/factory_replay.py`, `main`, `.gitlab/replay.yml`, `factory-replay-triage`). The agent sees each issue and
  the default branch as it stood then, and answers `REPLAY #<n> -> <tier>` lines
  (`tools/factory_replay.py`, `TRIAGE_WRAP`). The default branch's prompt and tier texts run on the
  same issues in the same job (`triage-prepare --side base`, a second confined run per batch),
  and `triage-compare --base-rows` holds each row against that side, not against the tier the
  issue holds now; where both sides tier an issue differently from its recorded tier, the job
  reports it as history and does not fail
  (`tests/test_factory_replay.py::test_triage_compares_with_todays_texts_run_in_the_same_job`).
- Review (`factory-replay-review`, 2 models x 2 batches x 3 runs, 4 h, #164): only when `review/prompt/`
  differs from the default branch's (`.gitlab/test-select/plan.py`, `replay_plan`); the tool
  still writes `unchanged` rows if both are the same (`tools/factory_replay.py`, `main`). Each
  recorded merge request is reviewed at its head twice in the same job, with the default
  branch's prompts and the merge request's (`tools/factory_replay.py`, `main`).
- Check (`factory-replay`): the default branch's tool reads the row files by exact name and
  prints a table for each part the plan ran (`PLAN_RUNS`), and says which part did not run
  (`.gitlab/replay.yml`, `factory-replay`). For triage and review it folds the three runs of
  each side into one row (`--runs 3`; `tools/factory_replay.py`, `fold`): the outcome more than
  half the runs gave, or `no majority`. The cell lists the three runs' outcomes after it, so a
  person sees each side's spread. A default branch whose tool has no `--runs` compares run 1
  alone (`.gitlab/replay.yml`, `factory-replay`).

## Explaining a differing row

- A row differs when the outcome differs, or for `refused` when the reason differs after commit
  shas are masked (`tools/factory_replay.py`, `compare`, `_gist`). For triage and review the
  outcome is each side's majority over three runs, so one run that moves is no difference
  (`tests/test_factory_replay.py::test_the_majority_of_each_side_decides_and_the_table_shows_the_spread`).
- It is explained by a line of its own in the description, for that number and that part:
  `merger`, `triage`, or `review <model>` (`tools/factory_replay.py`, `EXPLAIN`,
  `explained`). A merger line does not explain a triage or review row
  (`tests/test_factory_replay.py::test_triage_rows_come_from_replay_lines_and_a_missing_one_never_matches`).
- The check reads the description from the API with `FACTORY_READ_TOKEN`, because
  `CI_MERGE_REQUEST_DESCRIPTION` is cut at about 2700 characters; after adding lines, retry
  `factory-replay` alone (`tools/factory_replay.py`, `mr_description`, `_verdict`).

## Talks to

- Uses: merger, factory core and `tests/harness.py`, through `merger.merge_pass`,
  `fcore.parse_config`, `fcore.issue_tier`, `harness.build` (`tools/factory_replay.py`, `replay_tree`,
  `record_triage`).
- Uses: review, through the default branch's `review/prepare.py`, `review/confine.py`,
  `review/kiro-run.sh` and `review/lens_reads.py`
  (`tools/factory_replay.py`, `review_row`, `tools/replay-agent.sh`, `review/prepare.py`, `main`).
- Uses: the forge, through `glab api`, only when recording (`tools/factory_replay.py`, `_glab`).
- Used by: the merger, which requires the `factory-replay` check for T5 (`factory.yml`, `checks`,
  `tiers`) and treats it as skippable (`factory/fcore.py`, `SKIPPABLE`).
- Used by: Factory Costs, through usage files `<job>-<name>-replay.json`
  (`apps/factory-costs/backend/common.py`); the test budget skips `.factory/replay/**` (`tools/test_budget.py`, `SKIP`).

## Must stay true

- `tools/replay-agent.sh` on a runner without kiro-cli installs it from the pinned release archive through `review/kiro-cli.sh` of the same default-branch snapshot (#667, as `review/review.sh`): the archive's sha256 is checked against the pin before anything from it runs, and it is unpacked once per job into `~/.local/share/factory-kiro-cli` (`KIRO_HOME`), which a later run of the job finds first on `PATH`. Kiro's installer is not run (`tests/test_review.py::test_the_jobs_with_the_key_take_the_checked_archive`, `tests/test_review.py::test_review_sh_names_no_fixed_tmp_file`).
- Jobs with credentials run only the default branch's tool, states and `review/`; from the merge
  request only its prompts and rules, as data (`tests/test_factory_replay.py::test_the_ci_jobs_take_tool_and_states_from_the_default_branch_and_credentials_only_where_confined`).
- Without the tool on the default branch the jobs fail; no job uses the merge request's copy,
  and none ends green by skipping; the check compares exactly the parts the plan ran
  (`tests/test_factory_replay.py::test_credentialed_jobs_never_run_merge_request_code`).
- The CI `changes:` list equals T5's `paths` plus `AGENTS.md` (the same test).
- A failed agent run is an `error` row and a red job, never a pass
  (`tests/test_factory_replay.py::test_a_failed_agent_is_an_error_row_and_a_red_exit`).
- Rows cover every recorded number exactly once per run, and no states is a failure
  (`tests/test_factory_replay.py::test_rows_must_cover_the_history_exactly_once`,
  `tests/test_factory_replay.py::test_no_states_is_a_failure_not_a_pass`,
  `tests/test_factory_replay.py::test_runs_must_each_cover_the_history`).
- A replayed review is held to the `[FACTORY-REVIEWED] <head>` marker and, for PASS, every lens
  having read the diff (`tests/test_factory_replay.py::test_a_replayed_review_is_held_to_what_review_sh_holds_a_review_to`);
  a blind lens runs once more, nothing else does, and the retry's inputs hold nothing of the
  first run (its files go to `<n>.try1/` next to the case's folder)
  (`tests/test_factory_replay.py::test_a_replayed_review_with_a_blind_lens_runs_once_more`,
  `tests/test_factory_replay.py::test_any_other_outcome_is_not_run_again`).

## Easy to break

- A check added to the rules after a state was recorded would refuse every old merge request:
  missing checks count as passed (`tools/factory_replay.py`, `replay_tree`,
  `tests/test_factory_replay.py::test_this_repository_replays_against_itself_with_no_difference`).
- A symlink in prompts, rules or snapshots could leak a secret (`tests/test_factory_replay.py::test_symlinked_inputs_are_refused_and_snapshots_drop_links`).
- A committed `.replay/` or `kiro-usage/`, or a glob over row files, lets a merge request plant rows
  (`tests/test_factory_replay.py::test_the_check_reads_exact_row_files_and_refuses_committed_ones`,
  `tests/test_factory_replay.py::test_replay_jobs_write_outside_the_checkout`).
- `git archive` drops export-ignore files (`factory.yml`, `AGENTS.md`); the jobs use a worktree
  and `checkout-index` (`.gitlab/replay.yml`, `.factory-replay-src`, `tools/factory_replay.py`, `snapshot`).
- A later run in one job finds the kiro-cli an earlier run installed (`$KIRO_HOME/kirocli/bin`) and installs nothing again; only a throttle is retried (`tests/test_factory_replay.py::test_replay_agent_finds_an_installed_kiro_and_retries_only_a_throttle`).
- Renaming the `-replay` step names breaks Factory Costs
  (`apps/factory-costs/tests/test_review_fixes.py::test_replay_records_count_each_run_and_stay_bound_to_their_job`).
- The review part needs merge commits: a squash- or rebase-merged head stops it
  (`tools/factory_replay.py`, `merge_point`).
- Untested: dropping the merger's own notes from replayed comments (`tools/factory_replay.py`, `_scn_fields`)
  and reading the description from the API (`grep -n "mr_description\|<!-- factory-merger" tests/test_factory_replay.py` finds nothing).

## How to check a change

- `timeout 900 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_factory_replay.py tests/test_tier_effects.py`:
  about 80 tests, about 5 s.
- Also: `apps/factory-costs/tests/test_review_fixes.py`, `apps/factory-costs/tests/test_github.py`,
  `tests/test_review.py::test_prepare_main_takes_the_replay_prompt_dir`. CI job: `test`
  (`.gitlab/checks.yml`, `test`). While the replay is off (above), a T5 change does not run the
  replay jobs on itself: the plan gives the `replay` child only `no-check-needed`.
- Refresh history by hand with forge access: `python3 tools/factory_replay.py record-merger` and
  `record-triage` (`tools/factory_replay.py`, `record`).

## Decisions

- The review part compares with the default branch's prompts, run in the same job, so a row
  differs only through the merge request: the recorded verdicts failed T5 merge requests on the
  model's own spread. !83 (note 6395269), the repository owner
- All three parts run in the T5 check, with the full samples: T5 issues are rare.
  #87 (note 6393227), the repository owner
  The unchanged-text skips above may conflict with it (inferred: not confirmed by the owner).
  Since #134 a part with nothing to replay is not created at all, and no part runs where the
  tier does not need `factory-replay`; the parts with something to replay still run in full.
- Three runs of each side, and the majority of each side decides; the report shows each side's
  three outcomes. It triples the model cost of a replay, which is accepted: the model parts run
  only when the triage or review texts change. #164 (note on 2026-11-20), the repository owner
- Design notes: [DESIGN.md](../../DESIGN.md#2026-11-17-a-skipped-job-is-not-a-warning-99) (inferred: not confirmed).

## Terms

- **State**: one recorded merge request as the forge showed it just before it merged.
- **Row**: one state's or issue's outcome on one side (default branch or merge request).
  **Bootstrap**: the merge request that adds the tool, before the default branch has it.

# Readiness skill

An agent skill that measures whether an agent can work in a repository on its own, reports a
plan, carries out the accepted plan as two merge requests, and measures again later to show what
moved. It judges by one base of practices that ships inside it. Its markdown is the product.

## Main files

- `skills/repo-readiness/SKILL.md`: the entry, the three modes (Assess, Remediate, Reassess) and
  the rules that always hold. Its files are beside it; an agent that got the skill from a search
  (which gives no folder) runs `carrier skill repo-readiness` for the folder (#502).
- `skills/repo-readiness/kb/`: the practices base, plain markdown. `readme.qmd.md` holds the
  statuses, the evidence rule and the levels; `engineering/readiness-start.qmd.md`,
  `readiness-finish.qmd.md` and `readiness-support.qmd.md` hold the 26 readiness practices (the
  former checklist items), each with `level`, and `blocking: true` on the 13 that gate; the other
  files of `engineering/` and all of `factory/` are the wider base.
- `skills/repo-readiness/checklist.md`: the item ids S1-S8, F1-F12, C1-C6 mapped to their
  practice ids, the levels by item id, and the lines the skill adds to a practice (C6's trigger
  for `large-ci.md`, the `repo_wide` count).
- `skills/repo-readiness/large-ci.md`: a plan, then a child pipeline with only the needed
  checks, built only when C6 found a job that skips its own work (or one the merge request adds
  would have to); selection, caches and what to trust; GitHub and other CI.
- `skills/repo-readiness/assess.md`: how to run things, the steps, the question test, the wider
  base, the results file, Reassess, the T1 automerge outlook and the report template.
- `skills/repo-readiness/remediate.md`: the checks request, then the docs request, their bodies.
- `skills/repo-readiness/docs.md`: docs rules, area doc template, decision entry, order of work.
- `skills/repo-readiness/scripts/docs-check.py`: checks links, anchors and backticked paths;
  `--claims` lists unsourced claims.
- `skills/repo-readiness/scripts/push-rights.py`: before Remediate's first change, reads whether
  the `gh` sign-in has the `workflow` scope for a change under `.github/workflows/`, or the
  `glab` token can push, and prints the one command when it cannot (#678).

## Talks to

- Uses: Python standard library only in the scripts (`skills/repo-readiness/scripts/docs-check.py`,
  `skills/repo-readiness/scripts/push-rights.py`, which runs `gh auth status` or
  `glab api personal_access_tokens/self`);
  `git` worktrees, a fresh agent CLI for S8 (`skills/repo-readiness/assess.md`, "Question test (S8)"), and `glab`
  or `gh` to open merge requests, or the forge's REST API with a forge token when the machine has no
  `glab` or `gh` login for that host (`skills/repo-readiness/remediate.md`, "Open merge requests").
- Uses: Factory skill, only by reference: the T1 outlook points at its tier test
  (`skills/repo-readiness/assess.md`, "T1 automerge outlook") and onboarding (`skills/repo-readiness/remediate.md`, "Both").
- Used by: Factory skill, which runs Assess first and reads the report
  (`skills/kirocrew-factory/configure.md`, "1. Read the readiness report", `skills/kirocrew-factory/diagnose.md`, "1. Readiness",
  `skills/kirocrew-factory/onboard.md`, "1. Plan").
- Used by: Factory rules, through a copy of the link and path rules in `factory/docs_gate.py`
  (`factory/docs_gate.py`, `check_doc`, `links`); the `factory-docs` CI job runs that copy,
  not this script (`.factory/ci.gitlab.yml`, `factory-docs`).
- Used by: AI review, which checks "Must stay true" and reads "Talks to"
  (`review/prompt/10-repo-context.md`, "The repository", `review/prompt/lenses/correctness.md`), and the
  triager, which quotes a doc or decision line as a T1 spec (`templates/triage-prompt.md`, "Each run").
- Used by: Bundle tools, which ship `skills/` to external users (`tools/build_bundle.py`, `NOT_SHIPPED`;
  what the bundle leaves out is in [bundle-and-pins.md](bundle-and-pins.md), "Talks to").

## Must stay true

- Remediate reads the forge sign-in's rights before its first change: over HTTPS, a change under `.github/workflows/` without the `gh` sign-in's `workflow` scope, or a `glab` token with neither `write_repository` nor `api`, stops the run before any change with the one command; a push over SSH is the SSH key's and is not judged by the token (`skills/repo-readiness/remediate.md`, "Before you start"; #678, `tests/test_docs_check.py::test_a_gh_sign_in_without_workflow_stops_before_the_first_change_with_the_command`).
- F3 fails a test command that lists its tests by name, in the command, a script it calls or a pipeline job: a new test file must run with no edit (`skills/repo-readiness/kb/engineering/readiness-finish.qmd.md`, `new_test_runs_unedited`), and Remediate rewrites the command to find the tests by a rule (`skills/repo-readiness/remediate.md`, "Finish", step 2; #550, `tests/test_setup_texts.py::test_550_a_new_test_runs_with_no_edit_and_configure_checks_it_before_gate_paths`).
- Assess only reads and runs in any chat; Remediate opens merge requests, so with the factory set up it runs in a chat of the factory gateway, and without it in the person's chat (`tests/test_setup_texts.py::test_each_part_of_operation_2_says_the_gateway_it_runs_in`).
- Assess writes the report and its results file and nothing else: into the merge request that
  commits them, or else the checkout the person names (an unattended run: the checkout it
  assesses), never only its scratch directory
  (`tests/test_setup_texts.py::test_a_readiness_report_never_stays_only_in_a_scratch_folder`).
  In that checkout Assess and Reassess follow one rule: beside a committed
  `docs/agent-readiness.md` (or `contributing/`), else at the top of the checkout, so a later
  Reassess finds results `0` (#438,
  `tests/test_setup_texts.py::test_438_1_assess_and_reassess_put_the_report_in_one_place`).
- A run of Assess leaves nothing its user cannot delete and never asks the person for
  `sudo`: an image runs as that user or on a copy with nothing mounted back (`assess.md`,
  "Containers", #471,
  `tests/test_setup_texts.py::test_assess_runs_images_as_its_own_user_and_never_asks_for_sudo`).
- Results files are numbered in order in `agent-readiness-results/` beside the report (`0` from
  the first Assess, the next number from each Reassess) and never changed or replaced after
  they are written; a run that judges only some practices writes none
  (`tests/test_setup_texts.py::test_readiness_results_files_are_numbered_and_never_rewritten`).
- `--claims` reads a bullet with its wrapped lines, counts only "Talks to", "Must stay true"
  and "Easy to break", and exits 1 on any unmarked claim
  (`tests/test_docs_check.py::test_claims_join_wrapped_bullets`).
- A test node id is checked as the file before `::`
  (`tests/test_docs_check.py::test_test_node_id_is_checked_as_its_file`).
- Brace expansion is bounded (256 paths, 64 groups, 1024 characters); over the limit the token
  is checked as written (`tests/test_docs_check.py::test_braces_are_bounded`).
- A decision is a person's, on record, and entries are append-only with `Supersedes:`; agents'
  notes are design notes (`tests/test_templates.py::test_a_decision_is_a_persons_on_record_and_append_only`).
- A decision given in the chat goes on the code host for the person (#744, the owner's choice of
  2026-12-13): Remediate posts it on the docs merge request as one comment under the person's own
  sign-in, in their words as given, ending with "Posted by Carrier Factory for @<login>, from their
  words in the chat." Only such a comment, or one the person wrote, is a decision entry's
  `Evidence:`; a comment without that line, or with words the person did not give, is no evidence;
  the agent never posts a decision the person did not give (`skills/repo-readiness/remediate.md`,
  Start step 5; `skills/repo-readiness/docs.md`; eval E5;
  `tests/test_docs_check.py::test_remediate_posts_the_persons_comment_with_the_line_and_only_their_words`).
- Remediate lands new CI jobs advisory first on both forges
  (`tests/test_templates.py::test_remediate_lands_new_checks_advisory_on_both_forges`).
- Remediate builds the plan and child pipeline only when C6 found a job that skips its own work,
  or a job added in the merge request would have to skip; otherwise it adds plain jobs, however
  many suites there are (`tests/test_setup_texts.py::test_large_ci_builds_the_plan_only_for_a_job_that_skips`).
- When the Finish recheck needs a change, Remediate commits, pushes, waits for a green pipeline
  (one of the five rounds) and rechecks from a new worktree of the new head; `finish-recheck.md`
  is about the last head only (`tests/test_setup_texts.py::test_a_recheck_that_needs_a_change_loops_from_a_new_head`).
- An optional plan item that an accepted item cannot pass without is done with it, and the merge
  request body names both (`tests/test_setup_texts.py::test_an_optional_item_an_accepted_item_needs_is_done_with_it`).
- With a forge token and no `glab` or `gh` login for that host, Remediate opens merge requests
  through the forge's REST API and never signs the machine's CLI in to another host
  (`tests/test_setup_texts.py::test_a_forge_token_without_a_cli_login_opens_through_the_rest_api`).
- F1 and F6 are judged on the install command the repository documents for an unattended run;
  an install that passes only with a variable the docs do not name is partial, and the report
  names it; the text is in the practices `clean_install_unattended` and
  `working_copy_clean_and_independent`
  (`tests/test_setup_texts.py::test_an_install_judged_on_the_documented_unattended_command`).
- What gates is read from the base: the 13 practices with `blocking: true` are S1-S5 and F1-F8,
  the members of each level are those of `level`, no other practice of either namespace carries
  a level or gates, and `checklist.md` maps every item id to its practice
  (`tests/test_setup_texts.py::test_the_gating_practices_of_the_base_are_the_checklists_s1_s5_and_f1_f8`).
- A practice with a Check answered unknown is unknown, never pass
  (`skills/repo-readiness/kb/readme.qmd.md`, "How a practice is judged"; the same test reads the sentence).
- The practices of the wider base give a report and a plan and stop nothing; the practices of
  `kb/factory/` are "not needed yet" where no factory runs, so at every install
  (`skills/repo-readiness/assess.md`, "The wider base") (inferred: no test checks it).
- A run that judges the whole base writes one row per practice (id, status, evidence, commit,
  date); a row is carried over only for a practice without `level`. Assess judges the head of the default branch; Reassess judges the commit
  that is checked out, compares with the results file of the number before its own, names both
  numbers and the commit in its first line, and reports what moved to pass, away from pass and
  to unknown, and the two levels before and after
  (`tests/test_setup_texts.py::test_reassess_names_both_numbers_and_the_commit_it_judges`).
- Reassess offers a merge request of only its report and results file, opened only when the
  person says so and only in a chat that may open merge requests
  (`tests/test_setup_texts.py::test_reassess_names_both_numbers_and_the_commit_it_judges`).
- Remediate writes no results file; its docs merge request commits the Assess report and `0` as
  they are, and it ends with a check of its docs against the tree and a clean Reassess, whose
  `1` alone says what the repository looks like after it
  (`tests/test_setup_texts.py::test_remediate_ends_with_a_clean_reassess_and_writes_no_results_file`).
- Without the code host a practice with nothing to read in the tree is unknown, "needs the code
  host"; on a shallow clone that cannot be deepened S2, S5 and S8 are unknown, "history is
  shallow"; "Agents work in the repository" and whether a factory runs are read from the tree
  (`tests/test_setup_texts.py::test_assess_says_what_it_concludes_without_the_code_host_or_history`).
- S1 by a README or CONTRIBUTING file that gives the commands is partial, mapped or not, F3 is judged on the first run, and F9-F12
  are n/a for a command-line tool with no server
  (`tests/test_setup_texts.py::test_three_gating_items_have_a_written_rule`).
- F8 is judged from the CI file when the assessor has no forge access, and the readme of the
  base neither drops an unknown Check nor asks for a tool
  (`tests/test_setup_texts.py::test_the_base_needs_no_tool_no_forge_access_and_never_drops_an_unknown_check`).
- The wider base is judged after the 26 readiness practices, theme by theme, and whole: one
  clean sub-agent per theme where the runtime has them. Only a caller's named themes or time
  limit leaves themes out; the report's first lines say which and by whose limit, and their rows
  are `unknown`, "not assessed" (#438,
  `tests/test_setup_texts.py::test_438_2_the_wider_base_is_judged_whole_unless_the_caller_limits_it`).
- The T1 outlook runs when the tree holds a factory's files or the caller says so; the question
  test skips a reverted change; a test that fails only under load makes F3 partial; a build step
  that writes refs runs in a throwaway clone; "Judged by" reads the skill folder's `VERSION`
  (written by `tools/build_bundle.py`) or its last commit in a git checkout (#438,
  `tests/test_setup_texts.py::test_438_3_the_t1_outlook_counts_a_factorys_own_repository` to
  `tests/test_setup_texts.py::test_438_8_judged_by_reads_the_version_file_or_git`).
- The base is read as markdown: the skill needs no tool for it
  (`skills/repo-readiness/checklist.md`, "How to read the base") (inferred: no test checks it).
- The question test (S8) picks only changes that added or changed a test and says how many it
  passed over. Product markdown (skills, prompts, templates) is code and stays out of the bundle;
  a user guide goes in only where it states how the code behaves (#438)
  (`tests/test_setup_texts.py::test_the_question_test_picks_tested_changes_and_keeps_user_docs_of_code`).
- Every git command that takes a branch names a full ref; the Assess worktree command is the
  only one in the skill (`tests/test_templates.py::test_no_prompt_tells_an_agent_to_fetch_or_check_out_a_branch_by_its_short_name`).
- The T1 automerge outlook and its report section keep their stated thresholds and wording
  (`tests/test_tier_outlook.py::test_assess_forecasts_the_tier_test_and_reports_it`,
  `tests/test_tier_outlook.py::test_outlook_uses_commit_intent_set_size_and_docs_history`,
  `tests/test_tier_outlook.py::test_tier_test_gives_commit_subjects_uses_two_graders_and_120_items`).
- The question test's agent (S8) runs from a folder outside every checkout, because its read tool
  is not confined to that folder; only its commands and writes are refused
  (`tests/test_templates.py::test_the_question_test_says_what_its_agent_can_reach`).
- One trigger builds the plan and child pipeline, in the same words in `SKILL.md`,
  `checklist.md` C6, `large-ci.md` and `remediate.md`: a job that skips its own work; several
  suites, a slow suite or a monorepo alone are no reason
  (`tests/test_setup_texts.py::test_one_trigger_builds_the_child_pipeline_in_every_readiness_text`).
- `remediate.md` and `checklist.md` never say "wave": onboarding is one branch and one merge
  request (`tests/test_journal.py::test_onboarding_is_one_branch_and_one_merge_request`).
- Nothing in the skill names internal tools or hosts; the rule is owned by
  [AGENTS.md](../../AGENTS.md#rules) (`tests/test_no_internal_refs.py::test_installer_tree_names_no_internal_tools_or_hosts`).
- The skill needs no Kiro Crew and no other skill to run Assess
  (`skills/repo-readiness/SKILL.md`, "Repository readiness") (inferred: no test checks it).
- Assess changes nothing in the assessed repository except the report and its results file,
  left uncommitted, and the fetch of the full history into a shallow clone (`tests/test_setup_texts.py::test_every_read_only_line_of_assess_names_its_report_and_results_file`).
- Start levels are cumulative: a level needs every item of the levels below it
  (`skills/repo-readiness/kb/readme.qmd.md`, "Levels and blocking") (inferred: no test checks it).
- Remediate gives no merge advice over a red check before it has read every file of the merge
  request's diff and separated the causes (inherited, its own change, the job's setup), and tests
  no guess with a throwaway merge request (#682; `skills/repo-readiness/remediate.md`, "Merge
  advice over a red check"; `tests/test_docs_check.py::test_no_merge_advice_over_a_red_check_before_the_whole_diff_is_read`).
- Remediate switches no workflow on, changes no repository or code-host setting and pushes to no
  branch but its two, unless the person's answer named that step (#682; `remediate.md`, "Only
  what the person chose"; `tests/test_docs_check.py::test_remediate_does_only_what_the_person_chose`).
- On GitHub the docs pull request never has the checks branch as its base: a merge that deletes
  that branch would close it. Its pull request goes into the default branch and says it holds the
  checks commits until the checks request merges (#682; `remediate.md`, "Start" step 2;
  `tests/test_docs_check.py::test_the_stacked_docs_pull_request_moves_to_the_default_branch_before_the_checks_branch_goes`).
- On both forges the docs merge request goes into the default branch, also when its branch is
  built on the checks branch, and the run reads its base back after opening it (#745;
  `remediate.md`, "Start" step 2;
  `tests/test_docs_check.py::test_the_docs_request_goes_into_the_default_branch_on_both_forges`).
- Remediate marks each of its merge requests ready once its last planned commit is pushed and
  green (for the docs request, the closing Reassess commit), and before it asks the person to
  merge it: a draft cannot be merged, and an earlier ready could merge it unfinished (#745;
  `remediate.md`, "Finish" step 6;
  `tests/test_docs_check.py::test_a_request_is_marked_ready_before_its_merge_is_asked`).
- A format or lint failure in the committed report or results file is fixed by the run, with no
  finding, level or number changed; only a name or host the repository bans is left to the
  person (#745; `remediate.md`, "The report's own files";
  `tests/test_docs_check.py::test_the_run_fixes_the_formatting_of_its_own_report_files`).

## Easy to break

- The base in `skills/repo-readiness/kb/` is a copy: it is written elsewhere and copied in
  whole. An edit made only here is lost at the next copy, and an edit to a practice's `level`
  or `blocking` field moves a threshold (the test above pins the members, not the Checks' text).
- `checklist.md` repeats the members of each level by item id; the rule is in
  `kb/readme.qmd.md`. Change them together.
- The practices of the wider base name facts in the code host's settings and the run history;
  without forge access most of them are unknown, and the report is long: 163 practices
  (`skills/repo-readiness/assess.md`, "The wider base").

- `skills/repo-readiness/large-ci.md` restates the merger's plan contract (`factory/schema.md`, "checks";
  `factory/fcore.py`, `PLAN_JOB`, `PLAN_FILE`) and the pitfalls `.gitlab/test-select/plan.py` handles;
  no test compares that contract (a test reads only its first paragraph, the trigger). Change
  them together.
- Rewrapping a pinned sentence fails a test: some asserts read the raw text, not the
  whitespace-flattened one (`tests/test_tier_outlook.py`, `test_assess_forecasts_the_tier_test_and_reports_it` looks for
  "Likely to pass when at most 1 in 20" in `skills/repo-readiness/assess.md`, "T1 automerge outlook").
- Renaming a template section ("Talks to", "Must stay true", "Easy to break") breaks
  `--claims` (`skills/repo-readiness/scripts/docs-check.py`, `SECTIONS`) and what the review prompts read
  (`review/prompt/lenses/correctness.md`); no test ties the template to either
  (`grep -rn "Must stay true" tests` finds only the script's own fixture).
- A change to the link and path rules here does not reach `factory/docs_gate.py`, which holds
  a copy; no test compares the two (`grep -n docs-check tests/test_docs_gate.py` finds nothing).
- `--claims` works only as the first argument; anywhere else it is taken as a doc path
  (`skills/repo-readiness/scripts/docs-check.py`, `main`).
- `--claims` takes any backticked token or link as a source, so a code name passes as one
  (`skills/repo-readiness/scripts/docs-check.py`, `claims`); `docs.md` step 7 asks for a check by eye.
- A backticked path whose first segment is not at the repository root is skipped silently,
  for example a path relative to the skill (`skills/repo-readiness/scripts/docs-check.py`, `main`).
- Adding a `git fetch`, `checkout` or `worktree add` to any skill file changes the list that
  `tests/test_templates.py`, `test_no_prompt_tells_an_agent_to_fetch_or_check_out_a_branch_by_its_short_name` expects, and a short branch name fails it.
- An edit to `SKILL.md` alone runs only `tests/test_setup_texts.py` (it reads the file, #341;
  `.gitlab/test-select/selection.py`, rule 4) and the `repo_wide` tests (#160) in the `test` job
  on a merge request: no other test checks what the file says.
- Most of the skill's behaviour (statuses, levels, S8 grading, the report format) has no test;
  a wrong instruction shows only in a run on a real repository (inferred: see `docs/runs/`).

## How to check a change

- `cd <worktree> && timeout 900 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_docs_check.py tests/test_templates.py tests/test_tier_outlook.py tests/test_journal.py tests/test_no_internal_refs.py tests/test_setup_texts.py`:
  174 passed and 1 skipped at a2861485 (the EE docs guard needs `EE_REPO`). The full installer
  suite is the command in [AGENTS.md](../../AGENTS.md#commands).
- CI: the `test` job (`.gitlab/checks.yml`, `test`) runs the selected tests on a merge request and all on
  the default branch; `factory-docs` (`.factory/ci.gitlab.yml`, `factory-docs`) checks the docs through the copy.
- On any doc you change: `python3 skills/repo-readiness/scripts/docs-check.py . <doc>` and
  `python3 skills/repo-readiness/scripts/docs-check.py --claims <doc>`.
- By hand, for a change to what the skill tells an agent: run the mode on a real repository
  and record it in `docs/runs/` (inferred: the existing run records are the precedent).

## Decisions

- Assess keeps running the pipeline's image on the assessing machine, as the gateway's user
  with a writable `HOME`, and removes what a run still leaves with the same image, never with
  the person's `sudo`: it keeps the evidence F3 asks for (the triage question on #471, answered 2026-11-27).

Design notes: [DESIGN.md](../../DESIGN.md). Reasons from them, all
(inferred: not confirmed):

- No CI is a readiness gap (F8 fails): [DESIGN.md](../../DESIGN.md#2026-10-29).
- T3 turns on at Start level contracts: [DESIGN.md](../../DESIGN.md#2026-10-29).
- The `AGENTS.md` area table this skill writes stays, next to `factory.yml` `areas:`:
  [DESIGN.md](../../DESIGN.md#2026-10-29-found-while-building-the-code).
- The T1 outlook samples about 20 fixes before the tier test:
  [DESIGN.md](../../DESIGN.md#2026-11-01-tiers-by-product-effect).

## Terms

- **Start / Finish**: docs before a change, checks after it, each with its own level
  (`skills/repo-readiness/kb/readme.qmd.md`, "Levels and blocking").
- **Practice**: one checkable property in the base, with its Checks; a former checklist item is
  one practice (`skills/repo-readiness/checklist.md`).
- **Blocking**: the mark on the 13 practices a factory waits for; every other practice only
  reports.
- **Question test (S8)**: a fresh agent answers from the docs alone; its commits are **held
  out** of the docs (`skills/repo-readiness/remediate.md`).
- **Design notes**: records agents wrote for themselves; reasons, never decisions.

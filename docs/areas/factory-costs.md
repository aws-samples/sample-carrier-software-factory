# Factory Costs app

A Kiro Crew app that shows what each factory task cost (credits, dollars, agent time, waiting
time) from the instance's own records plus the forge's CI usage records. Install, settings,
API and limits are in [apps/factory-costs/README.md](../../apps/factory-costs/README.md); this
page is the map for changing it.

## Main files

- `apps/factory-costs/backend/collect.py`: Kiro Crew's local records (session logs, usage
  shards, subagent and cron state) -> one attempt row per agent turn
  (`apps/factory-costs/backend/collect.py`).
- `apps/factory-costs/backend/common.py`: what both forge adapters share: the result shape,
  parsing of `kiro-usage/*.json` records, the bounds (`apps/factory-costs/backend/common.py`).
- `apps/factory-costs/backend/gitlab.py`, `apps/factory-costs/backend/github.py`: the forge
  adapters; `apps/factory-costs/backend/forge.py` picks one by the kind of each repository the
  radar serves. Its kind, address, project and read account come from the radar
  (`backend/radar.py`); the sign-in proxy is resolved for that address (`backend/via.py`).
- `apps/factory-costs/backend/via.py`: for a GitLab behind single sign-on, the local sign-in
  proxy (`via`) the radar names for each repository's code host address (#306, #319).
- `apps/factory-costs/backend/names.py`: crew names from Issue Radar EE's crew records, so the page
  shows a crew by its name (#308).
- `apps/factory-costs/backend/mrstore.py`: what each code host's adapter keeps on disk between
  reads and restarts, GitLab's (#322) and GitHub's (#569), one file per repository.
- `apps/factory-costs/backend/reader.py`: the gateway's background read of every repository's
  code host (#569), started by the app's `on_startup` hook and stopped by `on_shutdown`
  (`apps/factory-costs/app.json`).
- `apps/factory-costs/backend/hooks.py`: the `on_startup` and `on_shutdown` hooks, in a module no
  other module of the app imports (#597).
- `apps/factory-costs/backend/metrics.py`: folds local and CI attempts into the panels.
- `apps/factory-costs/backend/routes.py`: the API; the repositories come from the radar.
- `apps/factory-costs/backend/radar.py`: the repositories the radar serves and their read
  tokens, asked in the gateway process from the radar's
  `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/ee_costs_read.py` (#319).
- `apps/factory-costs/ui/src/`: the page; `apps/factory-costs/ui/dist/index.mjs` is the built
  UI the package ships; `apps/factory-costs/dev/` is not shipped (README, "Install").
- The icons (#736): `apps/factory-costs/assets/icon.png` and `icon-dark.png` (`iconPath`, `iconPathDark`) and
  `apps/factory-costs/ui/icons/nav-idle.svg` (the first page's `iconInactiveUrl`), made from the drawing
  `apps/factory-costs/assets/icon.master.svg` by `tools/app_icons.py`, which also makes Issue Radar EE's;
  `apps/factory-costs/tests/test_app_icons.py` checks both apps' icons and that the releases carry them.

## What it reads from CI

- The records are `kiro-usage/<job id>-<step>.json`, schema `kirocrew.ci-usage/v1`, written by
  `review/kiro-run.sh` even when kiro-cli fails (`review/kiro-run.sh`,
  `review/kiro-run.sh`), and kept as job artifacts by the CI templates
  (`templates/ci.gitlab.yml`, `.factory-ai-review`, `templates/github-workflow-factory.yml`, `jobs`).
- A replay run writes `<job id>-<name>-replay.json`; the step is the name's last part
  (`review/kiro-run.sh`, `apps/factory-costs/backend/common.py`, `_STEPS`).
- The app keeps a record only if its `schema` is `kirocrew.ci-usage/v1`
  (`apps/factory-costs/backend/gitlab.py`, `collect_gitlab.usage`, `apps/factory-costs/backend/github.py`, `collect_github.read_pr`), and
  reads `credits`, `metered`, `model`, `session_id`, `agent_ms`, `started_at_ms`,
  `finished_at_ms`, `exit_code` and `job_name` (`apps/factory-costs/backend/common.py`, `ci_attempt`).

## Talks to

- Uses: Review and CI, through the `kiro-usage/` files `review/kiro-run.sh` writes and the
  artifact paths in `templates/ci.gitlab.yml`, `.factory-ai-review` and `templates/github-workflow-factory.yml`, `jobs`.
- Uses: GitLab REST and GraphQL, GitHub REST, read-only with the radar's read account of each
  repository, its token given by the radar's credential broker for one collection
  (`apps/factory-costs/backend/gitlab.py`, `GitLab.usage_records`, `apps/factory-costs/backend/github.py`, `GitHub.usage_records`).
- Uses: Issue Radar EE's `roles.json` (`forges.<id>.host`, `forges.<id>.via`), read only, for
  a GitLab behind single sign-on (`apps/factory-costs/backend/via.py`, `of_base`), and the radar's
  `ee_costs_read` for the repositories it serves (`apps/factory-costs/backend/radar.py`).
- With several repositories, a local run takes the repository of its crew (a subagent: of the
  crew that started it). #547: a run of no crew takes the repository of its design chat (the
  radar's design records, `ee_costs_read`, `sessions`; the chat writes nothing for it) or the one
  its chat named in its session ledger (`artifacts.repo`, only a binding the radar serves, from
  that record on; `skills/kirocrew-factory/SKILL.md`, "Name this chat's repository")
  (`apps/factory-costs/backend/routes.py`, `_tag_local`;
  `apps/factory-costs/tests/test_radar_repos.py::test_547_a_design_chats_runs_count_for_its_repository_and_not_another`,
  `apps/factory-costs/tests/test_radar_repos.py::test_547_a_setup_chat_counts_for_the_repository_it_named`,
  `apps/factory-costs/tests/test_fold.py::test_547_a_chat_that_names_its_repository_carries_it_from_then_on`,
  `apps/issue-radar-ee/tests/ee/test_ee_costs_read.py::test_547_each_repository_names_its_design_chats`).
  A run of none of them keeps its cost in the totals but loses its issue number: the number could
  be any repository's, so it counts as no issue's
  (`apps/factory-costs/tests/test_radar_repos.py::test_a_run_of_no_crew_is_no_issues_with_several_repositories`).
  It is never added to a repository: "All repositories" shows it as "No repository" with its
  amount (`kpis.no_repo_credits`), so the pages of the repositories and it add up to the total
  (`apps/factory-costs/tests/test_radar_repos.py::test_547_the_pages_of_two_repositories_and_no_repository_add_up_to_all`).
  A page of one repository shows "Setup and factory upkeep": the spend of its design and setup
  chats, apart from its crews' work; a design chat's runs on an issue are also in the share of
  work on a task, so it is an amount, never a share of the total (`kpis.upkeep_credits`; with one repository too,
  `apps/factory-costs/tests/test_radar_repos.py::test_547_with_one_repository_every_run_is_its_own_and_upkeep_is_marked`).
  The merger's and the triager's steps need nothing here: they run without a model, so they
  spend no credits, and the triage crew's runs are its crew's.
  A task of a repository the code host did not answer for has no tier and is never runaway
  (`apps/factory-costs/tests/test_radar_repos.py::test_a_task_of_an_unread_repository_is_never_runaway_nor_in_a_tier`).
  The store keeps one file per repository the radar serves, on both code hosts; each round of the
  background read prunes the others (`apps/factory-costs/backend/mrstore.py`, `prune`;
  `apps/factory-costs/backend/reader.py`, `_round`).
  On GitLab a merge request's jobs include those of its pipelines' child pipelines (#134: the
  checks and the replay run there) (`apps/factory-costs/backend/gitlab.py`, `_pipeline_jobs`;
  `apps/factory-costs/tests/test_review_fixes.py::test_a_child_pipeline_s_jobs_are_the_merge_request_s`).
- Uses: Issue Radar EE's crew records (`repos/<owner>/<repo>/crews/<crew id>.json`, their `name`),
  read only (`apps/factory-costs/backend/names.py`, `crew_names`).
- Uses: the Kiro Crew data home (default `~/.kiro/crew`) and the app host, through the
  `routes` hook in `apps/factory-costs/app.json` and `register_routes`
  (`apps/factory-costs/backend/routes.py`, `register_routes`).
- Used by: the Factory skill, which installs it at go-live step 8 (its price and budget are set
  in Settings; nothing else is configured, #319, #548) and checks it
  at diagnose step 8 (`skills/kirocrew-factory/go-live.md`, "8. Factory Costs",
  `skills/kirocrew-factory/diagnose.md`, "8. Factory Costs").

## Must stay true

- A record whose `event_kind` names work decides the turn's stage whatever its phase (#648):
  `implement` is Implement, `investigate` is Investigate, `review` and `conflict` are Review
  fixes -- so a crew that claims and writes the change in one turn, recording `(claimed, claim)`
  then `(awaiting-ci, implement)`, counts as Implement, not Triage. A kind that names no work
  (`claim`, `ci`, `merge`, `yield`, a bare progress line) keeps the stage of its phase
  (`apps/factory-costs/tests/test_fold.py::test_648_a_one_turn_fix_is_charged_to_implement_not_triage`,
  `apps/factory-costs/tests/test_fold.py::test_648_an_investigate_and_ask_turn_is_charged_to_investigate`,
  `apps/factory-costs/tests/test_fold.py::test_648_a_claim_only_turn_stays_triage`).
- The two changing routes are owner-only (#645, T-055): `PUT /settings` and `POST /refresh`
  return the shared 403 `owner_only` to a caller that is not the dashboard owner (the same gate
  the Issue Radar EE routes use, `require_owner_dashboard_request`), the gate run before the body;
  the three GET routes (`/summary`, `/attempts`, `/settings`) stay open
  (`apps/factory-costs/tests/test_github.py::test_645_the_changing_routes_require_the_owner`,
  `apps/factory-costs/tests/test_github.py::test_645_get_routes_stay_open_without_the_owner`).
- A forge that answered nothing is `coverage.forge_unread` with its `forge_cause`, never "partial": the
  numbers that need it are null, not 0, no row is runaway, and the finished tasks are counted from the
  crews' own records (`kpis.resolved_by_crews`)
  (`apps/factory-costs/tests/test_unread.py::test_an_unread_code_host_leaves_every_number_it_would_give_unknown`,
  `apps/factory-costs/tests/test_unread.py::test_gitlab_that_answers_nothing_is_unread_with_its_cause`,
  `apps/factory-costs/tests/test_unread.py::test_a_read_code_host_changes_nothing`).
- Records are untrusted (anyone who can push shapes them): every field is coerced, a bad
  number counts as 0 or unmetered (`apps/factory-costs/tests/test_review_fixes.py::test_hostile_ci_artifact_is_coerced`,
  `apps/factory-costs/tests/test_github.py::test_hostile_usage_record_is_coerced`,
  `apps/factory-costs/tests/test_review_fixes.py::test_nan_credits_are_unmetered_not_nan`).
- One job's archive cannot plant records under another job's id, replay records included
  (`apps/factory-costs/tests/test_review_fixes.py::test_usage_records_read_one_archive`,
  `apps/factory-costs/tests/test_review_fixes.py::test_replay_records_count_each_run_and_stay_bound_to_their_job`,
  `apps/factory-costs/tests/test_github.py::test_replay_usage_records_count_on_github`).
- A finished job's artifacts are downloaded once; an expired archive (404/410) is quiet
  (`apps/factory-costs/tests/test_review_fixes.py::test_finished_job_artifacts_are_read_once`,
  `apps/factory-costs/tests/test_github.py::test_finished_run_artifacts_are_read_once`,
  `apps/factory-costs/tests/test_github.py::test_expired_artifact_is_quiet_and_errors_keep_other_prs`).
- The token never follows a redirect; GitHub's artifact redirect is fetched over https without
  it (`apps/factory-costs/tests/test_review_fixes.py::test_redirects_are_not_followed`,
  `apps/factory-costs/tests/test_github.py::test_artifact_redirect_does_not_carry_the_token`,
  `apps/factory-costs/tests/test_github.py::test_plain_http_redirect_is_refused`).
- Errors shown in the UI never echo headers, bodies or token contents, and no token file is
  read: the token is the radar's (`apps/factory-costs/tests/test_review_fixes.py::test_errors_never_echo_contents`,
  `apps/factory-costs/tests/test_review_fixes.py::test_graphql_errors_are_not_echoed`,
  `apps/factory-costs/tests/test_review_fixes.py::test_no_token_file_is_read_any_more`). Full rule: README, "Configure".
- No connection of its own (#319): every repository the radar serves is read through its own
  code host entry, sign-in proxy and read account; one the radar cannot read carries the radar's
  reason and the others stay whole; `?repo=` cuts the page to one; an older connection is
  ignored (`apps/factory-costs/tests/test_radar_repos.py::test_two_repositories_each_read_through_its_own_entry`,
  `apps/factory-costs/tests/test_radar_repos.py::test_a_repository_the_radar_cannot_read_carries_its_reason_and_the_other_is_whole`,
  `apps/factory-costs/tests/test_radar_repos.py::test_old_connection_settings_are_ignored_and_the_page_says_so`,
  `apps/issue-radar-ee/tests/ee/test_ee_costs_read.py::test_each_repository_with_its_code_host_proxy_and_crews`).
  A page cut to one repository carries no code host warning of another; the others are only
  rows of the picker (#546) (`apps/factory-costs/tests/test_radar_repos.py::test_a_page_cut_to_one_repository_carries_no_warning_of_another`).
  On the page, picking a repository counts as loading until its numbers come: the old ones are
  dimmed, and the chips and warnings of the old choice are not shown; they stay dimmed when that
  refresh fails, under an error banner that is not dimmed and names the scope shown (`apps/factory-costs/ui/src/App.tsx`, `repoStale`). A picked
  repository the radar's list no longer holds goes back to "All repositories"; a radar that
  cannot list its repositories for a while (`repos_reason`) keeps the choice (`listed`). With
  "All repositories" of several, every warning starts with its repository: one that could not
  be read, or one whose data is partial, has a banner of its own (`several`).
- The accounts that are not people come from the radar, per repository: its crews, triager,
  merger and app account as verify read them; nothing is typed in Settings, and an older
  `bot_users` list is ignored (#548) (`apps/factory-costs/tests/test_radar_repos.py::test_a_repositorys_triager_is_no_person_with_nothing_typed_anywhere`,
  `apps/issue-radar-ee/tests/ee/test_ee_costs_read.py::test_each_repository_names_its_machine_accounts_as_verify_read_them`).
- One failing merge request or artifact keeps the others
  (`apps/factory-costs/tests/test_review_fixes.py::test_one_failing_mr_keeps_the_others`,
  `apps/factory-costs/tests/test_review_fixes.py::test_one_failing_artifact_keeps_the_others`).
- A GitLab whose forge in Issue Radar EE's `roles.json` has a `via` is called at that address
  with the same token, through no outbound web proxy and following no redirect; the store and the
  links keep the code host's address. A `via` off this machine, or shared by two hosts, stops the
  read and sends nothing. The file is read at each refresh, so nothing is configured for it
  (`apps/factory-costs/tests/test_via.py::test_with_a_via_every_call_goes_to_the_proxy_with_the_token`,
  `apps/factory-costs/tests/test_via.py::test_a_redirect_through_the_proxy_is_not_followed`,
  `apps/factory-costs/tests/test_via.py::test_a_refused_via_sends_nothing`).
- What the page reads as one figure is counted one way (#308). The average per day divides by the
  local days from the first run in the window to today (`kpis.active_days`), not by the window. A
  crew is named by its radar record, and two crews of one name keep their ids, so they never fold
  into one row. A phase that is not one of the factory's (a crew's "done") is the stage
  `Other stage`, never shown raw. The runs a row or a badge lists (`/attempts`) have the summary's
  bounds and its MR-to-issue resolution, so the list matches the count it opened from
  (`apps/factory-costs/tests/test_page_faults.py::test_the_window_counts_days_from_the_first_run_not_the_whole_window`,
  `apps/factory-costs/tests/test_page_faults.py::test_two_crews_with_one_name_stay_two_rows`,
  `apps/factory-costs/tests/test_page_faults.py::test_a_phase_that_is_not_one_of_the_factorys_stages_is_other`,
  `apps/factory-costs/tests/test_page_faults.py::test_the_attempts_route_lists_the_runs_of_a_badge_or_a_row`).
- A turn is charged to what it did, not to what the crew holds (#606). An idle turn -- one that
  changed no issue's phase and recorded no editing kind (`collect.WORKING_KINDS`) -- is `Patrol`
  whatever waiting item the crew holds, never that issue's cost; its `idle_wait` says what it
  waited on (`Waiting for CI`/`approval`/`reporter`, else `No issue held`), the summary's `idle`
  list sums the patrol spend by it, and a held issue's idle polling shows on its row as
  `polling_credits`/`polling_usd`, apart from its work cost, tier median and runaway mark. A turn
  that worked one issue and only did the bookkeeping of others (a `resolved`/`merge` record)
  gives the bookkeeping ones a small fixed share (`collect.BOOKKEEPING_SHARE` 0.03, capped
  `BOOKKEEPING_CAP` 0.10) and the worked one the rest, splitting evenly only when no issue was
  worked; the weights sum to 1. A failed, cancelled or timed-out turn that ended with no credits
  recovers them from the `usage/tokens` row of the same slot, matched to the nearest turn so a
  row is never counted twice, and `timeout` is a wasted outcome. A waiting span ends at the
  issue's close or the merge of an MR that closed it, not at `now`, when the radar left no
  terminal record (`apps/factory-costs/tests/test_fold.py::test_an_idle_poll_while_holding_a_waiting_item_is_patrol_not_the_issue`,
  `apps/factory-costs/tests/test_fold.py::test_bookkeeping_records_take_a_small_share_not_an_even_split`,
  `apps/factory-costs/tests/test_fold.py::test_a_dead_turn_recovers_its_credits_from_the_usage_row`,
  `apps/factory-costs/tests/test_fold.py::test_a_timed_out_turn_is_counted_as_wasted`,
  `apps/factory-costs/tests/test_fold.py::test_a_waiting_span_ends_at_the_issue_close_not_now`).
- The page's window is Today, Yesterday, 7 days or 30 days (#647): a window of `N` days starts at
  local midnight `N - 1` days ago (`metrics.window_start`), so Today is since local midnight,
  and Yesterday is the window of two days cut to its first day (`day`). The spend tile is one
  component in every window: its large number is the window's spend, which is the sum of "Where
  the credits go", and the daily budget has its own meter and row (today's spend; yesterday's in
  Yesterday) (`apps/factory-costs/tests/test_windows.py::test_today_is_from_local_midnight_and_yesterday_is_the_whole_day_before`,
  `apps/factory-costs/tests/test_windows.py::test_the_large_number_is_the_sum_of_where_the_credits_go_in_every_window`,
  `apps/factory-costs/tests/test_windows.py::test_today_and_yesterday_are_the_last_two_days_of_the_week`).
- Counts and money cover the same days (#608): every panel and `/attempts` start at the first
  gateway turn in the window (`metrics.covered_since`, `kpis.covered_since`); the chart keeps
  every day of the window. Each tile names its days, and the spend panel gives the last 7 days'
  average beside the window's (`kpis.last7_*`). A gateway message is a person's only when its
  turn's `actor` is `user`; on the code host only approvals and `/factory override` commands
  count (`common.human_step`), on GitHub only `APPROVED` reviews. An issue row with no crew turn
  is `review_only`: listed apart (one row "Show N review-only issues · review only, crew spend not
  collected" opens them) and out of "Issues
  worked", the tier medians and the runaway rule. "Rework" is each review run of an MR by one
  reviewer after its first in the window plus the crew turns of the stage `Review fixes`
  (`kpis.rework_*`); a row shows its review jobs, rounds and timed-out jobs (exit 124/143). The
  stages are `AI review (CI)`, `Replay (CI)` (named when a run is read, `common.ci_stage`),
  `Waiting for CI`, and `Memory consolidation` for the gateway's memory consolidation calls only;
  other background work stays `Overhead`. `/attempts?issue=N` without
  `repo` answers when one repository has that number, else 400 `repo_needed`, and pages with
  `&page=` (`pages` in the answer)
  (`apps/factory-costs/tests/test_counted_days.py::test_counts_and_money_cover_the_days_from_the_first_gateway_turn`,
  `apps/factory-costs/tests/test_counted_days.py::test_one_picked_day_is_not_cut_again`,
  `apps/factory-costs/tests/test_counted_days.py::test_a_message_is_a_persons_only_when_its_turn_actor_is_user`,
  `apps/factory-costs/tests/test_counted_days.py::test_the_code_host_counts_approvals_and_overrides_only`,
  `apps/factory-costs/tests/test_counted_days.py::test_rows_with_review_runs_only_are_apart_and_out_of_counts_and_tiers`,
  `apps/factory-costs/tests/test_counted_days.py::test_rework_is_the_review_rounds_after_the_first_and_the_crews_fixes`,
  `apps/factory-costs/tests/test_counted_days.py::test_the_stages_say_what_ran`,
  `apps/factory-costs/tests/test_counted_days.py::test_memory_consolidation_rows_are_named_so`,
  `apps/factory-costs/tests/test_counted_days.py::test_a_bare_number_names_the_one_repository_that_has_it_and_the_runs_come_in_pages`).
- On GitLab no query asks for more than five merge requests with their notes, pipelines and
  jobs; what was read stays when a later call fails or the time runs out, and the page says how
  far back the merge requests reach (#322) (`apps/factory-costs/backend/gitlab.py`, `GitLab.merge_requests`;
  `apps/factory-costs/tests/test_gitlab_pages.py::test_no_call_asks_for_more_than_five_and_all_340_are_read`,
  `apps/factory-costs/tests/test_gitlab_pages.py::test_a_page_that_times_out_keeps_the_others_and_says_how_far_back`).
- What the GitLab adapter read is kept on disk, one file per project in the app's
  `data/mr-store/`, and read back at start: once a whole window was read, a refresh lists only
  what was updated since the newest record and asks for that and the open merge requests; a
  finished job's usage records, or that its archive expired, are kept the same way; the file of
  a repository the radar no longer serves goes, and none goes while the radar cannot list its
  repositories (#319) (`apps/factory-costs/backend/mrstore.py`, `prune`;
  `apps/factory-costs/tests/test_radar_repos.py::test_a_radar_that_cannot_list_keeps_every_stored_repository`;
  `apps/factory-costs/tests/test_gitlab_pages.py::test_a_second_refresh_asks_only_for_what_changed`,
  `apps/factory-costs/tests/test_gitlab_pages.py::test_what_was_read_is_on_disk_and_a_restart_asks_for_nothing_older`,
  `apps/factory-costs/tests/test_gitlab_pages.py::test_the_cursor_comes_from_the_list_not_from_a_newer_detail`).
  GitHub keeps what it read in the same layout (#569): pull requests with their runs, jobs and
  review artifacts, and the usage records; once a whole window was read, a read lists only the
  pull requests updated since the newest record, and lists the runs of the whole window (a re-run
  keeps its run's id and creation date). It reads again those pull requests, the open ones, and
  the ones with a run that had not finished or changed its state or attempt. It lists every pull
  request and run of the window (#607). Runs are listed for both events of a pull request,
  `pull_request` and `pull_request_target` (#712: the factory's reviews, and the usage they
  upload, run on the second), and a run counts once by its id
  (`apps/factory-costs/tests/test_github.py::test_712_the_reviews_of_the_pull_request_target_run_are_counted`).
  GitHub answers a filtered run list with at most 1,000 runs, so a list of one event that long is
  partial ("stopped after 1000 workflow runs", `github.RUN_LIST_CAP`) and
  never marks the window whole (`apps/factory-costs/backend/github.py`, `collect_github`;
  `apps/factory-costs/tests/test_reader.py::test_github_reads_300_pull_requests_whole_and_a_second_read_asks_only_for_what_changed`,
  `apps/factory-costs/tests/test_reader.py::test_a_rerun_of_a_finished_workflow_is_read_again`,
  `apps/factory-costs/tests/test_reader.py::test_an_unfinished_run_that_ends_outside_the_run_list_is_fetched_by_id`).
- The gateway reads, not the page (#569): one loop reads every repository the radar serves, one
  after another, with no deadline for a read as a whole (each request keeps its timeout), then
  waits 2 minutes (`reader.INTERVAL_S`) and reads again; a page that asks for more than 30 days
  widens its window, and until a read that wide has ended its numbers are partial ("the last read
  covers 30 days; a read of 90 days is on its way"). A request of the page answers from the last
  read that ended ("Updated" is when it ended; before the first one ended, when the page was
  built) and never starts or waits for one; "Refresh" (`POST /refresh`) asks the loop to read
  now, and the page says "Reading <code host>…" until a read ended after it, or names the error
  when the request was not sent. Until the first read of a repository has ended the page shows
  one notice, "First read of <repository>: merge requests N of M, CI records N of M." ("not
  counted yet" for a count the read has not reached), no "partial" and no review count, and the
  numbers that need the code host say "not read yet"; another repository's error still shows, and
  its cause is the one the page names. #607: what a read lists is read page by page to the end of
  its window: every issue (on GitLab not the newest 500), every page of a merge request's notes and
  pipelines (GitLab, `gitlab.GitLab._rest_of_mr`), every pull request and run (GitHub). Each list stops at
  `common.MAX_LIST` (10,000) items, far above a factory's window, and a list cut there is said
  ("stopped after 10000 items of <list>; showing partial data"), so the window is not marked whole.
  An open merge request cut at the page bound and not changed since gets its newest page only and
  keeps the rest it read before (`gitlab.GitLab.no_more`). A page that
  cannot be read leaves the merge request `incomplete`, and its issue's row says "cost may be
  higher: some merge request data was not read". A page that failed is read again in the next round, an incremental
  one too; a merge request cut at the page bound is read again only when it changes, so comments
  cannot make every round repeat its pages.
  The store's schema is 3 (#608: a kept note carries `_human`, whether its whole body was a
  person's step): a store of 1 or 2 keeps its usage records (an expired archive cannot give
  them again) and its merge and pull requests are read again once. A review archive that would give more than
  `common.MAX_ARCHIVE_RECORDS` records or unpack past `common.MAX_ARCHIVE_UNPACKED_BYTES` gives
  none and is not asked for again, as if it had expired: records are kept on disk. Of a record
  only the fields that are read are kept (`common.USAGE_FIELDS`, text cut to 200 characters); one
  read takes at most `common.MAX_READ_RECORDS` records from all archives together and then says
  "stopped after 20000 usage records"; GitHub keeps every run of a pull request in the window
  and at most `common.MAX_USAGE_ARTIFACTS_PER_RUN` usage artifacts of a run, and reads every run
  of a pull request again after a read of it failed.
  A pull request whose read failed is read again in the next round, and only its runs can keep it
  to be read again
  (`apps/factory-costs/tests/test_reader.py::test_the_loop_reads_both_code_hosts_with_no_page_and_the_page_answers_from_the_store`,
  `apps/factory-costs/tests/test_reader.py::test_a_page_request_while_the_first_read_runs_returns_at_once_with_the_notice`,
  `apps/factory-costs/tests/test_reader.py::test_on_shutdown_ends_the_loop_and_a_second_on_startup_starts_exactly_one`,
  `apps/factory-costs/tests/test_reader.py::test_a_stopped_loop_sends_no_request_after_the_stop`,
  `apps/factory-costs/tests/test_reader.py::test_a_review_archive_past_its_bound_gives_no_record_and_is_not_asked_for_again`,
  `apps/factory-costs/tests/test_reader.py::test_a_read_takes_no_more_usage_records_than_its_budget_and_says_it_is_partial`,
  `apps/factory-costs/tests/test_reader.py::test_the_store_keeps_every_run_of_a_pull_request_in_the_window`,
  `apps/factory-costs/tests/test_reader.py::test_a_run_whose_read_failed_is_read_again_after_it_finished`,
  `apps/factory-costs/tests/test_reader.py::test_a_fork_run_goes_to_the_pull_request_of_its_head_repository_and_never_to_a_guess`,
  `apps/factory-costs/tests/test_reader.py::test_a_wider_window_than_the_last_read_is_partial_until_a_wider_read_ends`,
  `apps/factory-costs/tests/test_reader.py::test_a_first_read_does_not_hide_another_repositorys_error`,
  `apps/factory-costs/tests/test_reader.py::test_a_first_read_and_another_repositorys_failure_name_the_failure`,
  `apps/factory-costs/tests/test_reader.py::test_the_run_list_is_read_to_the_end_of_the_window_and_marks_it_whole`,
  `apps/factory-costs/tests/test_read_whole.py::test_every_page_of_a_merge_requests_pipelines_and_notes_is_read`,
  `apps/factory-costs/tests/test_read_whole.py::test_a_page_that_cannot_be_read_marks_the_row_cost_incomplete`,
  `apps/factory-costs/tests/test_read_whole.py::test_every_issue_of_the_window_is_read_not_the_newest_500`,
  `apps/factory-costs/tests/test_read_whole.py::test_the_store_keeps_every_closing_reference_of_a_long_description`,
  `apps/factory-costs/tests/test_reader.py::test_a_pull_request_whose_read_failed_is_read_again_in_the_next_round`,
  `apps/factory-costs/tests/test_reader.py::test_a_pull_request_with_more_runs_than_are_read_becomes_fresh`).
- Only the archives that can hold usage records are downloaded (#569): on GitLab the jobs named
  `ai-review*`, `factory-replay-review*` and `factory-replay-triage*` (`gitlab.USAGE_JOB`), on
  GitHub the artifacts named `review-*` (`github.USAGE_ARTIFACT`). #607: a GitLab review job
  (`ai-review-*`) keeps one record, so that one file is asked for
  (`jobs/<id>/artifacts/kiro-usage/<id>-review.json`), whatever the size of its archive; a 404 is
  a run with no cost here (`apps/factory-costs/tests/test_read_whole.py::test_a_review_jobs_record_is_asked_for_as_one_file`).
  GitHub gives an artifact only as a whole zip, so there the bound stays
  (`apps/factory-costs/tests/test_reader.py::test_gitlab_downloads_only_the_archives_of_the_review_and_the_replays_review_and_triage`,
  `apps/factory-costs/tests/test_reader.py::test_github_downloads_only_the_review_artifacts`).
- A read that fails names the first error once and "(+N more)" counts failed requests only; a
  read cut short counts no job it did not reach (`apps/factory-costs/backend/common.py`, `join_errors`;
  `apps/factory-costs/tests/test_reader.py::test_three_failed_requests_show_the_first_error_and_two_more`,
  `apps/factory-costs/tests/test_reader.py::test_a_read_cut_short_counts_no_unread_job_as_an_error`).
- The review agents' spend comes from their CI jobs' `kiro-usage` artifacts: it reaches the
  totals, the models and the task of its merge request (#322). A merge request that closes several
  issues counts for each of them: each issue's row takes an even share of its runs' credits and
  time, while every count, breakdown and wait counts such a run once (#607, `common.mr_issues`,
  `common.shared`, `metrics.build`). One merge request's follow-up pages are bounded
  (`gitlab.MAX_MORE_PAGES`, 20); past it the merge request is incomplete and is read again only
  when it changes (a page that failed is read again next round). The chip says the amount is not counted, and its tooltip that it covers the whole read window. The review badge (GitLab, #607) reads "N of M review runs
  have no cost here, about $X not counted · 90% recorded from <day>": M is the review jobs that ran, N those
  with no usage record here, $X is N at the recorded runs' mean, and the day is the first one from
  which 90% of runs have a record (`metrics.review_badge`). A job shorter than 90 s with no
  record (`gitlab.SHORT_RUN_S`: it skipped itself before a model ran) and a job that ended without
  running are not runs, a job still running is counted once it ends, and a job whose read failed this round
  is left out (no evidence either way); a record over 64 KB is no record; the badge's tooltip counts them. With no run missing it reads "Review spend from M
  review runs"
  (`apps/factory-costs/tests/test_gitlab_pages.py::test_the_review_agents_spend_reaches_the_totals_and_says_from_which_day`,
  `apps/factory-costs/tests/test_read_whole.py::test_a_merge_request_that_closes_five_issues_shares_its_review_cost`,
  `apps/factory-costs/tests/test_read_whole.py::test_the_badge_names_the_first_day_from_which_90_percent_of_runs_have_a_record`).
- One 30-day fetch serves every window; days follow the viewer's time zone
  (`apps/factory-costs/tests/test_review_fixes.py::test_window_cuts_one_fetch`). No workshop host
  or token names in the backend (`apps/factory-costs/tests/test_github.py::test_no_workshop_names_in_the_backend`).

## Easy to break

- Naming in `app.json` a hook in a module that another module of the app imports, such as
  `backend.reader:on_startup`: Kiro Crew's loader (`kiro_crew/apps/module_loader.py`,
  `load_app_module`) makes a new copy of every module a hook names, so the loop runs in one copy
  of `reader` while the page and "Refresh" read another, and the page says "First read of
  <repository>" for ever (#597). The hooks stay in `apps/factory-costs/backend/hooks.py`, which
  imports `reader` as `routes` does
  (`apps/factory-costs/tests/test_hooks.py::test_no_hook_names_a_module_another_module_of_the_app_imports`,
  `apps/factory-costs/tests/test_hooks.py::test_the_page_refresh_and_stop_reach_the_loop_that_on_startup_started`,
  which loads every hook as the gateway does: with the core's loader when Kiro Crew is installed,
  else with a copy of what it does).

- Renaming or dropping a field in the record `review/kiro-run.sh` writes: the app silently
  shows 0 credits or drops the row. No test feeds the writer's output to the app; the app's
  tests use hand-built records (no test runs `review/kiro-run.sh` and reads its record with
  `apps/factory-costs/backend/common.py`: `grep -rln kiro-run apps/factory-costs/tests` finds nothing;
  `tests/test_review.py::test_kiro_run_ignores_a_json_py_in_the_checkout` checks only that the
  file exists).
- Adding a step to `review/kiro-run.sh` without adding it to `_STEPS` and the GitHub name
  pattern: its records are skipped (`apps/factory-costs/backend/common.py`, `_STEPS`,
  `apps/factory-costs/backend/github.py`, `GitHub.usage_records`).
- Removing `kiro-usage/` from the templates' artifact paths, or shortening their retention:
  CI rows vanish (`skills/kirocrew-factory/diagnose.md`, "8. Factory Costs"). The templates keep them
  400 days (#605, `tests/test_templates.py::test_the_review_jobs_keep_kiro_usage_for_400_days`).
- Renaming the GitHub review job or artifact (`ai-review-<model>`, `review-<model>`): records
  stop matching their job and keep the artifact as job (`apps/factory-costs/backend/github.py`, `_usage_job`,
  `apps/factory-costs/tests/test_github.py::test_github_issues_prs_jobs_and_usage`).
- A day-bucket test on the wall clock fails in some minutes in far time zones; pin the instant
  (`apps/factory-costs/tests/test_review_fixes.py::test_local_days_today_and_filled_buckets`).
- Without `aiohttp` the settings and route tests skip, not fail (53 skipped; see below).
- Changing `ui/src` without rebuilding `ui/dist/index.mjs`: the instance runs the old page
  (README, "Preview without Kiro Crew"; no check: `grep -rn "ui/dist" .gitlab-ci.yml` finds nothing).

## How to check a change

- `timeout 900 uv run --with-requirements factory/requirements-ci.txt --with aiohttp==3.14.5 python -m pytest -q -p no:cacheprovider apps/factory-costs/tests`:
  the whole area, 249 passed in about 8 s (#608). Without `--with aiohttp`, 196 pass and
  53 skip: `pytest.importorskip("aiohttp")` in the `routes` fixtures of `test_github.py` and
  `test_review_fixes.py` (which `test_reader.py` and `test_counted_days.py` borrow), in the `loaded` fixture of
  `test_hooks.py`, and in `test_page_faults.py` and `test_unread.py`.
- Files: `apps/factory-costs/tests/test_fold.py` (local attribution and totals),
  `apps/factory-costs/tests/test_review_fixes.py` (GitLab adapter, attribution, settings),
  `apps/factory-costs/tests/test_gitlab_pages.py` (GitLab merge requests in pages of five, the
  store on disk, the review agents' spend, on a stub of the code host),
  `apps/factory-costs/tests/test_github.py` (GitHub adapter on recorded responses),
  `apps/factory-costs/tests/test_page_faults.py` (single faults of the page that the backend
  answers, #308), `apps/factory-costs/tests/test_radar_repos.py` (the repositories come from the
  radar, on a fake of its module, #319), `apps/factory-costs/tests/test_unread.py` (a code host
  that cannot be read leaves its numbers unknown, #307), `apps/factory-costs/tests/test_via.py`
  (a GitLab behind single sign-on through the local sign-in proxy, #306),
  `apps/factory-costs/tests/test_reader.py` (the gateway's background read, #569),
  `apps/factory-costs/tests/test_hooks.py` (the hooks loaded as the gateway loads them, #597),
  `apps/factory-costs/tests/test_counted_days.py` (what the tiles and labels count, #608); for a changed record
  format also `tests/test_review.py` (the writer side).
- CI: job `test` runs them with `requirements-dev.txt`, which has `aiohttp`
  (`.gitlab/checks.yml`, `test`, `requirements-dev.txt`).
- UI changes: render the fixture day with `apps/factory-costs/dev/shoot.py` and look at
  `apps/factory-costs/design-system/preview/*.png` (README, "Preview without Kiro Crew").

## Decisions

- Factory Costs is to be installed and enabled by `install.sh factory`, with go-live step 8
  only configuring it: stated by the owner in the issue, which is still open (go-live step 8
  installs it today). #70
- Otherwise none on record yet; design notes: [DESIGN.md](../../DESIGN.md) (the 5 MB archive
  cap on GitHub, `DESIGN.md`, "2026-11-11, the AI review shows on the merge request") (inferred: not confirmed).

## Terms

- **Attempt**: one agent turn as a row; every panel is a fold over the list of attempts
  (`apps/factory-costs/backend/collect.py`). A usage record is one `kiro-usage/*.json` file.

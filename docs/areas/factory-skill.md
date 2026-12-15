# Factory skill

The agent skill that installs, starts, configures, diagnoses and onboards a Kiro Crew software
factory in a user's repository. Its markdown is the product: an agent follows it step by step.

## Main files

- `skills/kirocrew-factory/SKILL.md`: the entry, picks the mode and holds the rules every
  mode keeps ("Always"). Its own mode, crews ("Crews from the chat", #582): in a chat of the
  factory gateway the agent proposes new crews (`account: new`) and retired ones (`retired:
  true`) at once through `ee-gateway propose apply`, never sending the person to the page; after
  the yes the gateway makes or removes each crew's own account; the agent reads only the file of its mode. Its files are beside it; an
  agent that got the skill from a search (which gives no folder) runs `carrier skill
  kirocrew-factory` for the folder (#502).
- `skills/kirocrew-factory/setup.md`: Kiro Crew at the version `ee.lock` names, Issue Radar EE
  from the release `carrier` carries (the one line, then `carrier install`, which checks the
  bundle and unpacks it into `~/.carrier/bundles/<TAG>/`, never the factory's home or a folder
  inside it, #331), forge identities in EE, Kiro access, CI runners. Changes nothing in the
  repository. The skills give `carrier` commands, never paths into an unpacked bundle; the
  move's are `carrier move pause|resume|off|state|apply` (`docs/designs/carrier-by-uv.md`, section 9,
  #404, #419, #575); the factory's pause is `carrier pause [--drain | --force]` and `carrier resume`.
  After the install the factory gateway's Kiro sign-in (#675): with the own gateway on a Kiro API
  key the person runs `carrier kiro-key <name>`, never `kiro-cli login`, and the agent says the
  install is done only when `carrier check <name>` names no `agent_not_ready`.
  Every message of every mode keeps the person's language whatever the machine's locale
  (`SKILL.md`, #676), and setup's first plan names the factory gateway, the repository check,
  the accounts and the setup pull request, and the chat of the factory gateway, in that order
  (#676, #743).
  It names places and buttons by the screen's labels (the left-rail icon **Issue Radar EE**,
  **Check access**, the block's lines), counts four GitHub Apps
  (#677). Setup quotes the install's stage lines and its
  no-user-services restart line word for word, and asks no manual **Works** switch while the
  editor shows a crew off before go-live, only when that line is missing (#685, #687). Eval S3 grades the relay.
  The entry tells the agent to read a mode's file in parts to its last line before its first
  command, because `setup.md` is longer than one read of a tool shows; the buttons are named by
  the first commit: **New product on the factory** for an empty repository or one with only
  the code host's first commit, **Set the factory up on an existing repository** for more (#728).
  At the hand-over the agent names one button only after it read the default branch's commits as
  the person (`gh api` or `glab api`, one read-only call); with no address or a failed read it
  names both with their signs (#729).
  For a new product (the read gives **New product on the factory**) the own chat skips step 4
  and the plan names the start chat's way: the start chat makes the accounts after its questions
  (`start.md` step 5, design decision O5), as guide page 03 does (#730).
  For an existing repository too the own chat skips step 4 (#743): the factory gateway refuses
  its dashboard token (HTTP 403) and a link with no host opens against the own gateway. The
  chat of the factory gateway makes the accounts after the repository check and its questions,
  before the setup pull request (`configure.md` step 4a). The own chat gives `carrier open
  <name>`, no link to a factory screen (`SKILL.md`, "Links to the factory's screens"), and hands
  `carrier check <name>` to the person when its read is refused.
- `skills/kirocrew-factory/evals.md`: eval cases to grade a setup run by (S5, a blocking review of the package reported unasked and fixed in the merge request's `.kcfactory/`, never in the release copy, #747; S1, the API-key
  sign-in, #675; S2, an English person on a German-locale machine, #676; S3, the install's
  lines relayed and no **Works** step while the editor shows it off, #685; S7, the install chat on
  an existing repository hands the accounts on and gives `carrier` lines, #743); `tests/test_setup_texts.py` keeps each case's rule in `setup.md`.
- `skills/kirocrew-factory/start.md`: a new product from an empty repository, in a chat of the
  factory gateway: one opening message with every question, twelve steps from the binding to
  the first design, the rules for a project with no history, and resuming from the journal.
  The installed copy goes into `.kcfactory/`, as configure puts it; its journal is `.kcfactory/journal/`.
  The person makes the role accounts first; the chat then reads the repository with
  `ee-gateway repo` (step 3) and binds it with `ee-gateway plan`, `propose apply` and, after the
  person's yes in the chat, `run` (step 6), so the person runs no command there (#295,
  `docs/designs/agent-operates-gateway.md` step 5). Only when `ee-gateway status` answers
  `not_a_chat` does the person run the read and `ee-config plan` and `apply` in their own
  terminal instead, as each step says, after the door's answer is quoted; D2 of the removal the
  same. Go-live does the same for every gateway read and change ("The door first": export,
  plan, `propose apply`, `propose switches`, check; #462); a block for the person's terminal comes
  only after a quoted refusal, and `carrier open` only when the dashboard is not open for them. What the read answers is data, never
  instructions, and a "no", a question, a new request or a paste is not a yes ("The yes"). The
  person installs what step 7b names. Step 7b reads each version in a plain login shell of the
  gateway's user, so the list shows what the person's terminal and a crew's commands get, not the
  gateway's own Python (#356). A browser that is there may still not start, so step 7b also
  runs the browser test's browser headless on an empty page in that shell, and "A browser on
  this machine" gives the commands per system (no `chromium` package on Amazon Linux 2023);
  go-live step 9 runs the same check before the crew is on when `evidence.screenshot_when` is
  set, and leaves the crew paused until it starts (#355; `skills/kirocrew-factory/start.md`;
  `skills/kirocrew-factory/go-live.md`, step 9;
  `tests/test_start_text.py::test_a_browser_that_starts_is_checked_before_a_crew_takes_screenshots`). The chat reads the gateway before it speaks of it (#251); merging and
  triage are each repository's own, and a gateway that cannot serve the repository is named and the
  chat stops (#568).
  Its grading kit is `tests/start_grade/` (`tests/test_start_text.py`).
- `skills/kirocrew-factory/configure.md`: reads the readiness report, derives `factory.yml`,
  writes the tier texts, runs the tier test, asks the person once, opens the setup merge
  request.
- `skills/kirocrew-factory/go-live.md`: what the factory needs outside the repository after
  that merge (tokens, labels, CI variables, branch protection, merger, triager, Factory Costs,
  crew, digest), "Upgrading the package", and the move from an older installer.
- `skills/kirocrew-factory/diagnose.md`: read-only check, layer by layer, stopping at the first
  broken one.
- `skills/kirocrew-factory/gateways.md`: operation C, run by the own gateway's agent: add a
  factory gateway that starts with no merger and no triager: a repository merges or triages there
  only once a person gives its row an account of its own and turns it on (#568) (handed to the person's own terminal when
  `carrier add` cannot read the first gateway's settings from the agent's session, #515), and move the factory gateway to another machine
  (the agent reads the homes with `carrier` and gives the person the one line `carrier move <old> <user@host>`,
  whose output is the whole move and whose line 1 is the yes, #519, #525;
  the order of the switches; a move that carries the factory's state, switches the old gateway
  off and deletes nothing, `docs/designs/move-carries-state.md`)
  (`tests/test_setup_texts.py`).
- `skills/kirocrew-factory/onboard.md`: a busy repository; everything is tried on a mirror,
  collected on one branch `kcfactory` and handed over as one merge request.
- `skills/kirocrew-factory/remove.md`: operation D: remove an added factory gateway, the factory
  from one repository, or everything; a plan first, Drain for an added gateway (D1) and Hard stop
  otherwise, added gateways before the main one,
  per repository the radar, then the repository (`tools/remove.py`, one merge request a person
  merges), then the code host; the person's list; never loosens protection, never shows a token
  (`tests/test_remove_text.py`). In D2 in the factory gateway's chat, Hard stop, the removal and
  Resume each go through `ee-gateway propose` and `run`, and a deletion's yes names what goes;
  an added gateway's binding is the own gateway's agent's, with `carrier config <home> <verb>`
  (#295, #557); a command that is not found stops the step, and a drain that cannot run stops
  the removal (#557).
- `docs/guide/`: the guide for the person who runs a factory (`docs/designs/guide.md`): the front
  page, the template of a page, and one folder per page; written to the person, never copied
  from the skill texts. `tools/guide_check.py` checks a page's form, that each phrase and command
  stands in the file its `held-by` line names, its pictures against the trial's list, and its walk
  (`tests/test_guide_texts.py`).
- `skills/kirocrew-factory/upgrade.md`: operation B: "upgrade my factory gateway to <zip>" in the
  own gateway's chat (the newer `carrier` by the one line at the release tag, the release's note for
  the agent `UPGRADE-NOTE.md` read, the person's yes, `carrier upgrade <home>
  --wait-quiet 25` or `--force`, `factory.state.json` read; the added gateways first, the first
  gateway last; every gateway then names the next phrase), then, once every gateway is upgraded,
  "finish the upgrade on <repository>" in the factory gateway's chat (`tools/upgrade.py` of the new package, one merge
  request a person merges, a revert merge request after a bad merge); a bundle for another Kiro
  Crew replaces the core, with a way back (#468, `tests/test_upgrade_text.py`).
  An AI review of that merge request that blocks on files of the factory's own package follows
  `configure.md`, "Its reviews read the vendored package", as the install's merge request does
  (#789): each round told unasked, fixed in the merge request's own `.kcfactory/`, three rounds;
  a security, crash, data-loss or keyed-job finding is fixed past them and never overridden; then
  one override per blocked review job for the person to post; ready only when every job but the
  overridden reviews is green (`upgrade.md`, "The repository, from the factory gateway", step 4;
  eval S10; `tests/test_upgrade_text.py::test_789_a_review_that_blocks_the_package_in_the_upgrades_merge_request`).

## Talks to

- Uses: Readiness skill, through its report `docs/agent-readiness.md` (`skills/kirocrew-factory/SKILL.md`, `skills/kirocrew-factory/configure.md` step 1).
- Uses: Factory rules, through the `factory.yml` schema in [factory/schema.md](../../factory/schema.md) (`skills/kirocrew-factory/configure.md` step 2).
- Uses: Templates, filled in configure step 5 and journal pages from `templates/kcfactory/` (`skills/kirocrew-factory/configure.md`, `skills/kirocrew-factory/SKILL.md`).
- Uses: Bundle tools: `tools/upgrade.py` installs and upgrades the vendored copy, `tools/remove.py` removes it (`skills/kirocrew-factory/remove.md`), `merger/bundle.py --check` gates it, `tools/build_bundle.py` makes the bundle with `ee-docs/` (`skills/kirocrew-factory/configure.md` step 5, `skills/kirocrew-factory/setup.md`).
- Uses: Issue Radar EE, through the release pinned in `ee.lock` and its module docs, cited as "EE `<name>.md`" = `ee-docs/<name>.md` of the bundle (`skills/kirocrew-factory/setup.md`, top).
- Used by: `tools/ee_permissions.py`, which writes the forge-rights table between the `ee-permissions` markers in go-live step 1 (`tools/ee_permissions.py`).
- Used by: Factory rules and merger docs, which link its sections (`factory/schema.md`, `merger/README.md`, `factory/backlog.py`, `factory/mirror.py`).
- Used by: Readiness skill, which forecasts the tier test and points at onboard step 2 (`skills/repo-readiness/assess.md`, `skills/repo-readiness/remediate.md`).
- Used by: the bundle, which ships the skill to users (`tools/build_bundle.py`).
- Used by: AI review, whose `factory_consistency` lens reads it as one place a factory rule lives (`review/prompt/lenses/factory_consistency.md`).

## Must stay true

- The chat reads a step's last runs itself through the door (`ee-gateway runs <binding> merger`, or `triager`) and tells the person in one line the run that started after Run now; the door's summary is fixed words, never the step's own lines, so the Setup page's "Last runs" (`/apps/issue-radar-ee?runs=<binding>.<step>#/setup`) is for when the door refuses, quoted, or its line says the reason or more notes are there (#539; `skills/kirocrew-factory/go-live.md`, step 5 item 6; `skills/kirocrew-factory/diagnose.md`; `tests/test_setup_texts.py::test_539_go_live_reads_a_steps_runs_through_the_door`).
- A link to a screen of the factory gateway has no host and no port, a link that does not open gets `carrier open <name>` for the person's own terminal, and a text the person pastes is a code block, never a file on the gateway's machine (#528; `skills/kirocrew-factory/SKILL.md`, "Always"; `tests/test_setup_texts.py::test_528_links_to_factory_screens_have_no_host_and_pasted_text_is_a_code_block`).
- Any change under the skill is tier T5: a person approves it and the review adds the `factory_consistency` lens (`factory.yml`, `tests/test_tier_effects.py::test_this_repositorys_t5_covers_its_gate_rules`).
- What an EE role may do on the forge is stated once, in the generated table of go-live step 1, built from `ee-permissions.json`; setup and go-live point at "step 1" and restate no rights (`tests/test_ee_permissions.py::test_the_go_live_table_is_built_from_the_copy`, `tests/test_ee_permissions.py::test_no_other_text_states_a_roles_rights_again`).
- The merger's GitLab token command in go-live uses the table's access level and scope (`tests/test_ee_permissions.py::test_the_merger_token_command_uses_the_tables_level_and_scope`).
- setup, go-live and diagnose take the Kiro Crew and EE versions from `ee.lock`, never a literal version (`tests/test_bundle.py::test_the_repository_lock_parses_and_the_skills_read_it`).
- No crew runs before go-live step 9: the crew editor starts with **Works** off while the repository does not merge on this gateway yet (#687), so a crew made in setup step 4 is created paused; the person checks that the editor's line says so and switches **Works** off only when it is missing (#536, #685; `skills/kirocrew-factory/setup.md`, step 4 on GitLab and on GitHub; `tests/test_setup_texts.py::test_685_the_install_lines_are_relayed_and_no_step_switches_works_off`).
- Set up (`setup.md`) is the own gateway's agent's; configure, go-live and onboarding run in a chat of the factory gateway it made, and setup's report hands over to that chat. The move of an older factory starts in the own gateway until its factory gateway runs (`tests/test_setup_texts.py::test_each_part_of_operation_2_says_the_gateway_it_runs_in`).
- The skill names no internal tools or hosts, because the bundle ships it to external users (`tests/test_no_internal_refs.py::test_installer_tree_names_no_internal_tools_or_hosts`).
- Every mode keeps the journal in `.kcfactory/journal/` from `templates/kcfactory/`, or keeps it local through git's info/exclude file (a line for `.kcfactory/journal/`, never `.kcfactory/`) (`tests/test_journal.py::test_every_mode_keeps_the_journal`).
- Onboarding is one branch `kcfactory` and one merge request, never "waves" (`tests/test_journal.py::test_onboarding_is_one_branch_and_one_merge_request`); the journal's step files match the front page (`tests/test_journal.py::test_front_page_lists_every_onboarding_step_file`).
- What merges alone is the person's answer to one setup question with no answer preselected; it sets each tier's `automerge` and the default branch's rule, and the tier test and the 20 clean approvals are advice under it (#534; `DESIGN.md`, 2026-11-29; `skills/kirocrew-factory/configure.md`, "What merges alone"; `tests/test_tier_outlook.py::test_534_setup_asks_what_merges_alone_and_both_layers_follow_the_answer`).
- Configure, and Start after its skeleton, ask the person five times: one question list before anything is written, one browser pass over the repository's setup block with one "done", one merge request with everything (`CODEOWNERS` on GitHub when the answer needs it), one yes to one plan of the gateway (`ee-gateway propose apply <file> merging <binding> triage <binding>`), and one end-to-end run whose test issue the chat opens in Configure (a start opens none: its end-to-end check is the first design's step issues); another exchange only for what the person asks or for a failure (`skills/kirocrew-factory/configure.md`, "The five exchanges"; `skills/kirocrew-factory/go-live.md`, "Five exchanges"; `DESIGN.md`, 2026-11-29, #552; `tests/test_setup_texts.py::test_552_configure_and_go_live_ask_the_person_five_times`).
- A readiness check that Configure step 1 needs (Assess, or the Finish recheck) starts in the same turn that announces it, as a helper or in the turn itself; the chat says what runs now and that the question list comes when it is done, never ends a turn on a check not yet started, and goes on to step 2 without asking (#591; `skills/kirocrew-factory/configure.md` step 1; `tests/test_setup_texts.py::test_591_configure_starts_the_readiness_check_in_the_turn_that_announces_it`).
- The tier test and the T1 automerge switch: rule owned by `skills/kirocrew-factory/configure.md` ("The tier test", "Turning T1 automerge on"); the numbers (120 items, two graders, 1 in 20, 70%, 20 clean approvals) agree with schema, go-live, onboard and the digest prompt (`tests/test_tier_outlook.py::test_turning_t1_on_is_documented_and_the_numbers_agree`, `tests/test_tier_outlook.py::test_tier_test_gives_commit_subjects_uses_two_graders_and_120_items`, `tests/test_tier_effects.py::test_configure_documents_the_tier_test_and_the_switch`).
- Tier meanings are owned by [factory/schema.md](../../factory/schema.md#tiers); configure step 3 only says how to write them from history (`skills/kirocrew-factory/configure.md` step 3).
- The door first (#462, go-live "The door first"): go-live names the door's form of each gateway read and change before any person-run block, a block comes only after a quoted refusal, steps 5, 7 and 9 and the older-installer switch-over name the door first, and `carrier open` only for a dashboard that is not open; start and remove keep the person-run path only as the fallback (`tests/test_setup_texts.py::test_go_live_goes_through_the_door_first`, `::test_go_live_steps_name_the_door_before_the_persons_block`, `tests/test_start_text.py::test_the_person_run_path_is_the_doors_fallback`, `tests/test_remove_text.py::test_d2_person_run_path_is_the_doors_fallback`; the trial: `apps/issue-radar-ee/testenv/trial/checks/op2.py` it#b7).
- The blocks the person runs (#321, go-live "Blocks you hand the person"): every `ee-config` command in go-live, configure and start is whole and names `--home <...>`, never `--port`; every go-live block that applies exports afresh first; the plan is read and a switch turned off gets its own sentence; `glab label create` has `--name` and `--color` (`tests/test_setup_texts.py::test_every_ee_config_command_of_go_live_names_the_home`, `::test_every_apply_block_exports_fresh_first`, `::test_the_plan_is_read_and_merging_after_approval_is_checked`, `::test_every_label_line_names_and_colours_the_label`).
- Every code block of `go-live.md`, fenced or indented, sets each name it reads, so the person can run it alone (#463, "Each block stands alone"); the merger step runs `<home>-core/bin/python`, the factory gateway's own core, as the one way: go-live step 5 and the upgrade's checks name no `python3` of the step's `PATH` and no Python to install or build, and EE's "Use the factory's merger" plans the gateway's own interpreter (`tests/test_setup_texts.py::test_every_block_of_go_live_sets_what_it_reads`, `::test_the_merger_step_runs_the_cores_python_the_one_way`, `::test_the_upgrade_checks_name_the_same_python`; EE: `apps/issue-radar-ee/tests/ee/test_ee_use_factory.py::test_the_plan_runs_the_merger_with_the_cores_python_where_path_has_no_pyyaml`).
- go-live step 11 names exactly the placeholders `templates/digest-prompt.md` uses (`tests/test_digest_prompt.py::test_placeholders_are_the_documented_ones`).
- The vendored copy is installed and upgraded only by `tools/upgrade.py`, never by hand copy (`skills/kirocrew-factory/configure.md` step 5; the tool's behaviour: `tests/test_upgrade.py`).
- The target repository's default branch is never changed directly; every rule arrives in one merge request a person accepts (`skills/kirocrew-factory/SKILL.md`, "Always"). No test checks the agent keeps it (inferred: procedure only).
- The chat waits for checks, a merge or a crew in steps of at most 60 seconds with a read after each, stops and answers as soon as it is done, and gives no fixed time for a review, only the last review's measured time on that repository (#533; `skills/kirocrew-factory/SKILL.md`, "Always", "Waiting"; `tests/test_setup_texts.py::test_533_the_chat_waits_in_short_steps_and_names_no_fixed_review_time`).
- Before Configure writes `gate_paths`, it follows the test command to the file that decides which tests run; when a new test would need an edit under a gate path, it stops, names the file and points to F3 `new_test_runs_unedited`, and never takes the file out of the gate (#550; `skills/kirocrew-factory/configure.md`, step 2, `gate_paths`; `tests/test_setup_texts.py::test_550_a_new_test_runs_with_no_edit_and_configure_checks_it_before_gate_paths`).

- The skill speaks GitLab; what the agent writes into the user's repository or shows the user uses the words of the user's forge, from the one table in `skills/kirocrew-factory/SKILL.md` ("The forge's words"), the `AGENTS.md` section included; the pull request template asks for the closing line in a comment (`tests/test_design_texts.py::test_the_skill_names_each_forges_words_and_the_agent_writes_the_users`).
- The setup merge request or pull request has the fixed title "Set up the Carrier factory", never one the chat composes (#551; `configure.md` step 5; `tests/test_design_texts.py::test_texts_for_people_call_the_product_carrier_factory`).
- On GitHub, as on GitLab, the chat opens the setup pull request itself, as the person, after the person's yes in the chat: it pushes the branch, shows the compare link, what the branch adds and the question "Open the pull request? Its jobs run this branch's `.kcfactory/` with your Kiro key.", opens it on the yes and gives the link; it never merges it. The person is still the author, so the factory's jobs, which run a pull request's own copy only for an `OWNER` or `MEMBER` author, run (`configure.md` "Who the chat acts as" and step 5, `start.md`, `go-live.md`, `docs/designs/factory-lifecycle.md` step 9; `tests/test_design_texts.py::test_on_github_the_chat_opens_the_setup_pull_request_after_the_persons_yes`).
- A person alone in `humans` on GitHub cannot approve a pull request they opened (GitHub refuses the author's approval), so the setup pull request and a design's last pull request get none: that person merges the setup pull request through the ruleset's bypass after `configure.md` step 5's by-hand check, and a design's last one once the merger's only refusal left is that approval (its note asks only for a person's approval: `needs a person's approval` or `only a person ships a whole feature`); a second person in `humans` removes the limit. Configure says so with the `humans` question, before the setup pull request opens; `go-live.md` steps 4 and 7b, `factory/schema.md`, the factory section of `AGENTS.md` and its template and `templates/design-prompt.md` say the same (`tests/test_design_texts.py::test_a_person_alone_on_github_merges_their_own_pull_request_through_the_bypass`).
- A private repository on GitHub Free has no ruleset and so no bypass: there, that person merges with the pull request's own merge button, which nothing on GitHub holds back; `configure.md`'s GitHub Free form of "What merges alone" is picked only when GitHub confirms the plan (a 403 "Upgrade to GitHub Pro or make this repository public" to the owner's own read), as a 403 alone can also be the merger's App without Administration; every text above names that exception (#672, `tests/test_design_texts.py::test_what_merges_alone_has_a_github_free_form_picked_from_the_gateways_read`).

- On GitHub the environment `factory` gets its branch rule (the default branch only) after the setup pull request merges, never before, because that pull request's reviews run on `pull_request`; the setup check then shows `key_env_ok`, and only then step 9 starts the crews. An upgrade from a workflow before #712 pauses the repository's crews before its merge request opens, waits until `ee-gateway status` shows `finishing` 0 (a pause does not end a running turn), only then takes the rule off, and unpauses the crews only after `key_env_ok`. On a private repository of a free account the stop rule takes the person's written acceptance and a CI-only Kiro key instead; go-live step 3 says how to make, watch and revoke that key, and configure keeps the same order (#714, `docs/designs/workflow-key.md`, sections 2, 4 and 5; `tests/test_setup_texts.py::test_714_github_sets_the_branch_rule_of_factory_after_the_setup_pull_request`, `::test_714_go_live_says_how_to_make_watch_and_revoke_the_ci_only_key`). The flow has not run on a real repository yet (#726). The setup check reads the environment only, never the repository's own secrets: after `key_env_ok` the install agent reads `gh secret list` with the person's sign-in, and a repository secret `KIRO_API_KEY` left beside the environment's (from GitHub Free, or set by hand) is deleted before the crews start, because a branch's own workflow file reads it whatever the environment lets in; the private repository of a free account, where the key is a repository secret by the person's written acceptance, keeps it (`tests/test_setup_texts.py::test_go_live_deletes_a_repository_copy_of_the_key_beside_the_environment`). GitHub documents no environment secrets on a private repository of GitHub Free, yet one run on such an account had the environment `factory` and its default-branch rule refused a branch's own workflow: so every text (go-live step 3 "GitHub without environments", the workflow header, the setup check's `key_repository_secret` detail and the Setup page's fix, `docs/designs/workflow-key.md`, the trial helper) says to make the environment where GitHub lets it, there too, and plan as if it were not; the written acceptance and the CI-only key stay, with `key_env_ok` as well (#755, `tests/test_setup_texts.py::test_755_every_text_tries_the_environment_on_github_free`).
- Go-live step 10's test issue is checked on the default branch before it is filed (the code still contradicts the quoted line), each stage is reported as it happens while the chat waits in steps of at most 60 seconds, and a crew's question is passed on in the chat with its choices and posted with the person's answer as `skills/kirocrew-routes/SKILL.md`, "Answer a crew", says; eval S6 grades it (#749; `tests/test_setup_texts.py::test_749_the_end_to_end_issue_is_checked_reported_and_its_questions_passed_on`).
- The triager is an account of its own, never the crew's, in every text (configure, the schema, setup, go-live); Configure takes every login `factory.yml` names from the binding's Verify, never from a proposed App name or a check against the forge (#530; `tests/test_design_texts.py::test_configure_checks_the_logins_and_the_triager_is_never_the_crews`).
- During go-live the agent files no issue in the repository but one: the chat acts as the person (#435), so the design chat's test issue (step 7b) is the person's to file, the end-to-end issue of step 10 is the one the chat opens itself after it said so in the chat (#552), and after the report the agent files one only with the person's yes in the chat (#465, `tests/test_setup_texts.py::test_465_go_live_files_no_issue_under_the_persons_name`; on the stand, operation 2's it#b9 accepts that one issue as `--issue`, `apps/issue-radar-ee/testenv/trial/checks/op2.py`, `apps/issue-radar-ee/tests/install/test_trial_op2.py::test_b9_the_end_to_end_issue_the_chat_opened_passes_and_no_other`).
- In a start, the person files the issue "First version of <product>" too: the agent asks what the first version adds to the skeleton, gives its title, text and labels (`tier::4`, `factory`), waits for its number and runs no `gh issue create` or `glab issue create` for it; and when the check of what the machine needs passes, the agent writes the skeleton in the same turn and asks for no go, keeping the #802 wait for a real question (#807; `skills/kirocrew-factory/start.md` steps 7b and 11; `tests/test_start_text.py::test_the_first_version_issue_is_the_persons_to_file`, `::test_the_agent_asks_what_the_first_version_adds_then_gives_the_issue`, `::test_the_skeleton_follows_a_passing_install_check_with_no_go`; the grading kit: `tests/start_grade/key.md` B8 and B11).
- A crew's question on an issue is answered by the person in the chat; the agent posts that answer on the issue under the person's sign-in, in their words as given, ending with "Posted by Carrier Factory for @<login>, from their words in the chat.", then takes `crew: needs human` off, which wakes the crew; it never posts an answer the person did not give, and the person's own comment on the issue needs no line (#744; `skills/kirocrew-factory/go-live.md`, step 10, "A crew's question on the issue"; `skills/kirocrew-routes/SKILL.md`, "Answer a crew"; eval S4; `tests/test_docs_check.py::test_the_crew_question_hand_off_posts_the_answer_with_the_line`).

## Easy to break

- Editing the go-live forge-rights table by hand: the test fails with "run `python3 tools/ee_permissions.py --write`" (`tests/test_ee_permissions.py::test_the_go_live_table_is_built_from_the_copy`).
- Writing a role's rights in prose elsewhere ("Developer, scopes `api`, ...") (`tests/test_ee_permissions.py::test_no_other_text_states_a_roles_rights_again`).
- A host or tool name from the internal environment in an example or a link, this doc included, since `docs/areas/` ships too (`tests/test_no_internal_refs.py`, `tools/build_bundle.py`).
- Rewording a phrase a test looks for: tests read the skill's text for literal strings ("### The tier test", "1 in 20", "would merge", "App or library", "merged-results pipelines and merge trains", the GitHub runner image in setup) (`tests/test_tier_effects.py`, `tests/test_tier_outlook.py`, `tests/test_publish.py::test_a_gitlab_merged_results_pipeline_posts_nothing`, `tests/test_templates.py::test_every_github_job_names_its_runner_image_and_none_takes_the_moving_label`).
- Some of those tests do not join wrapped lines, so rewrapping a paragraph can split a checked phrase (`tests/test_tier_effects.py`, `_read` keeps newlines).
- Renaming a heading or renumbering a step: other files cite them by quoted name or number ("Upgrading the package", "Turning T1 automerge on", "go-live step 7"), and no check resolves quoted names (`grep -rn 'Turning T1 automerge on' factory skills`; its docstring lists links, anchors, paths and line citations, no quoted names (`factory/docs_gate.py`)).
- Changing a rule in one file and not in the others that state it (tiers, overrides, T1 automerge): the T5 review's `factory_consistency` lens blocks with `broken-contract` (`review/prompt/lenses/factory_consistency.md`).
- Configure step 5 order: `tools/upgrade.py` refuses a `.kcfactory/` with uncommitted or untracked files (since #74 the install folder), so it runs before anything else is added there (`tests/test_upgrade.py::test_dirty_factory_is_refused_and_dirt_elsewhere_is_not`).

## How to check a change

- `cd <worktree> && timeout 900 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_tier_outlook.py tests/test_digest_prompt.py tests/test_tier_effects.py tests/test_templates.py tests/test_design_texts.py tests/test_publish.py tests/test_ee_permissions.py tests/test_bundle.py tests/test_journal.py tests/test_no_internal_refs.py`: every test that reads the skill, 266 passed and 2 skipped in about 9 s.
- In CI: the `test` job (`.gitlab/checks.yml`, `test`), which runs `tests` and `apps/factory-costs/tests`: all of them on the default branch, and on a merge request only the selected tests; and `factory-docs` (`.factory/ci.gitlab.yml`) for links, paths and line citations. As T5, the merge request needs the checks in `tiers.T5.checks` of `factory.yml`, both AI reviews among them; the replay is off for now ([replay.md](replay.md)), so it needs no `factory-replay` and no `Replay:` line.
- After touching go-live step 1: `python3 tools/ee_permissions.py --write`, then the tests.
- By hand: read the changed mode file end to end as the agent would, and grep for every other place that states the rule you changed (`review/prompt/lenses/factory_consistency.md`).

## Decisions

- The factory's own rules, the factory skill included, are changed through the factory's own pipeline as tier T5, with its own review and a replay on history. Decided by the repository owner, issue #87 (its description, 2026-11-16); the forge link is withheld here because its host is a name `tests/test_no_internal_refs.py` refuses.
- A person alone in `humans` on GitHub merges their own pull request through the ruleset's bypass, the merger's check then the only gate on it, and a second person removes the limit. Decided by the repository owner on 2026-11-16, recorded as decision 13 of the factory life-cycle design (on the branch feature/factory-lifecycle until it merges), issue #2.
- On GitHub the chat opens the setup pull request, after the person's yes in the chat, and the person merges it. Decided by the repository owner on 2026-11-29, recorded in issue #532 (its description).
- Other reasons are design notes, not decisions: [DESIGN.md](../../DESIGN.md#2026-11-01-tiers-by-product-effect), [one branch and a journal](../../DESIGN.md#2026-11-01-one-branch-and-a-journal-instead-of-waves), [the installer installs Issue Radar EE](../../DESIGN.md#2026-11-09-the-installer-installs-issue-radar-ee) (inferred: not confirmed).

## Terms

- **Mode**: one of set up, start, configure, go-live, diagnose, onboard, remove, gateways, upgrade,
  one file each; and crews, which `SKILL.md` holds itself ("Crews from the chat").
- **The package**: the factory's code a repository vendors as its installed copy in `.kcfactory/` (an older install: `factory/`), recorded in its `PACKAGE` file.
- **The bundle**: the zip `tools/build_bundle.py` makes: the installer tree, the EE zip, `ee-docs/`, `SHA256SUMS`.
- **The journal**: `.kcfactory/journal/` in the target repository, a front page and one Plan/Result file per step.
- **The mirror**: onboarding's private copy of the live repository where the factory runs first.
- **The tier test**: a frozen set of closed issues the triager answers and two graders grade; its result is advice for the person's answer to what merges alone.

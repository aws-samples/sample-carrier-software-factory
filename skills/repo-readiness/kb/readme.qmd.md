# Practices for running an AI software factory [[practices_kb: __Workspace]]

- format: QMD.md
- status: draft

## What this is [[about: text]]

A base of practices. Each practice is one property of a repository or of a software factory that an assessor can check and a team can adopt. Anyone reads the files as plain markdown; no tool is needed. They can also be queried with `qmdc`.

## Namespaces [[namespaces: text]]

- `engineering`: practices for any repository, with or without agents.
- `factory`: practices that make sense only when a software factory product (agents that take issues and merge changes) runs on the repository.

## Kinds [[kinds: text]]

- `Theme`: a group of practices about one subject. Themes live in `themes.qmd.md`.
- `Practice`: one checkable property. Fields: `theme`; the relations `goes_with` (built or read together) and `differs_from` (easily taken for the other one), each a list of references to practices, written `[[#id]]` inside a namespace and `[[#namespace:id]]` across; `level` and `blocking`, which only the readiness practices carry and which Levels and blocking below describes; the texts Statement, Why, Needed when, Checks, Example, How to check and Propose, which every practice has; and three optional parts: Differs (in words, what tells the practice from those in `differs_from`), Recommended and References.
- `Recommended`: a text inside a practice. It names a stricter or stronger form than the Checks ask for, seen in a public implementation. It is advice: the practice holds without it.
- `Check`: one observable fact inside a practice. Each Check is answered yes, no, does not apply, or unknown. A practice holds when every Check that applies is answered yes and none is unknown.
- `Term`: one word the practices use as known, with a definition of one or two sentences. Each namespace has its terms in `terms.qmd.md`.
- `Reference`: a public repository where the practice, or a part of it, really works, for an agent to open and see how it is done. Only practices of `engineering` have them. Its sentence also says which Checks it does not show. Fields: `url` (the repository root, or a tagged tree when there is a tag), `stack` (language, CI), `look_at` (the files to open), and one or two sentences on what one sees there.

A Reference is never a book, a specification, an article or a documentation page. A practice has several where they exist, on different stacks, to show that the scheme does not depend on the tool. A Reference is never needed to understand the practice: the Example is complete without it. A practice with no known implementation has no References.

## How to read a practice [[reading: text]]

Start with Needed when: if the condition does not hold for the repository, the practice does not apply and is not counted against it. Then read the Checks: each is a yes or no. Read a word you do not know in `terms.qmd.md` of the namespace. Example describes in words how the scheme works when it is good, in enough detail to build it and without depending on one tool. How to check says where to look without changing anything. Propose says what to build when a check fails. Recommended, when present, says what to add once the Checks hold. References, when present, name repositories to open and the files to read there. They are for an agent; a person can skip them.

## How to answer a Check [[answering: text]]

A Check has four answers.

- Yes or no: the fact was looked at and it holds or does not.
- Does not apply: the repository has no mechanism the Check speaks of (a Check about claims where nothing is claimed). It is not counted, and the practice can still hold on its other Checks.
- Unknown: the fact lives where the assessor cannot look from where it stands. It makes the practice unknown (How a practice is judged), and the answer names the place that someone with access has to read.

A fact lives in one of five places, and How to check names the place where it is not the tree: the tree (the files of the repository at a commit), the code host's settings (branch protection, required checks, who may merge or publish), the run history (pipeline runs, merges, tracker events over time), the host (the machine an agent or a job runs on), and transcripts (the records of what agents did in their runs). An outside assessor usually sees only the tree and the public run history. A practice whose Checks are all unknown is reported as not assessed, never as held.

## How a practice is judged [[judging: text]]

Every practice gets one status and evidence: the exact command or file, its exit code or line, how long it took, and the path to the full log. Every command an assessment runs is run non-interactively and under a time limit.

- pass: it works as the practice says, with the repository's own commands or a direct call to the same tool. Every Check that applies is answered yes.
- partial: it works only with a workaround the assessor had to find, or it works for part of the practice. The answer names the workaround or the missing part.
- fail: it does not work, or it does not exist.
- n/a: the practice has nothing to check in this repository (no services to start, nothing to compile); this is the case Needed when describes. The answer says why. Something that should exist and does not is a fail, not n/a: a repository with no pipeline fails `local_checks_match_pipeline`, because nothing checks a change before it merges.
- unknown: the assessor could not check it. The answer says what stopped it. A practice with a Check that applies and is answered unknown is unknown, never pass; the answer names the Check.

For a level, only pass and n/a count. A partial, a fail and an unknown all leave the level not reached. A practice of the level `support` gets a finding instead of a status.

When one cause makes several practices fail (a build cache in the main clone fails both `working_copy_clean_and_independent` and `working_copies_do_not_interfere`), the cause is described once under the first practice and pointed to from the others. Fixing it once fixes all of them.

The repository's own description of itself (its readme, its contributing file, its docs) is a hypothesis. A practice passes only when the assessor ran it or checked it against the code.

## Levels and blocking [[levels: text]]

The readiness practices say whether an agent can work in a repository on its own. Readiness rests on two things, and each has its own level:

- Start: before a change, an agent can learn what it is about to change: where it lives, what depends on it, what must stay true, and why it is the way it is. These are the docs, the practices of `readiness-start.qmd.md`.
- Finish: after a change, an agent can prove it is right from its own working copy: install, build, tests, the app running in isolation. These are the checks, the practices of `readiness-finish.qmd.md`.

A few support practices, those of `readiness-support.qmd.md`, have no level and are reported every time.

The field `level` names the level a practice belongs to: `start_map`, `start_contracts`, `start_verified`, `finish_change_and_verify`, `finish_see_it_run`, or `support`. A practice without the field belongs to no level.

Start levels:

- none: `entry_point_read_first` or `areas_follow_code` is not pass.
- map (`start_map`): `entry_point_read_first` and `areas_follow_code` pass. An agent knows where to look.
- contracts (`start_contracts`): plus `area_contract_per_area`, `architecture_overview_matches_code` and `decisions_recorded_with_reason_and_person`. An agent knows what not to break.
- verified (`start_verified`): plus `domain_terms_defined_once`, `docs_claims_match_code` and `docs_answer_questions_from_real_changes`. The docs are shown to work.

The levels are cumulative on purpose: a level is reached only when every level below it is. An agent starts from the entry point, and docs are kept current area by area: a change to an area updates that area's doc in the same change, and review checks it. Docs that answer questions but have no entry point and no division into areas give nothing to start from and nothing to maintain. `docs_answer_questions_from_real_changes` is run whenever contributor docs exist, whatever the level. When it does better than the level suggests, the summary says so: the content is there, and the missing structure, the entry point and the areas, is the cheap part of the plan.

Finish levels:

- not ready: any of `clean_install_unattended`, `builds_from_fresh_copy`, `tests_pass_on_default_branch`, `tests_same_on_second_run`, `one_fast_check_command`, `working_copy_clean_and_independent`, `working_copies_do_not_interfere` and `local_checks_match_pipeline` is not pass.
- change and verify (`finish_change_and_verify`): those eight pass.
- see it run (`finish_see_it_run`): plus `app_starts_on_chosen_port`, `output_checked_by_sight` and `services_start_per_working_copy`, and `end_to_end_tests_on_chosen_port` if the project has a user interface (anything a user looks at in a browser or a window).

The field `blocking: true` marks the 13 practices that gate: the five of `start_map` and `start_contracts` and the eight of `finish_change_and_verify`. Blocking means that the level they belong to is not reached until each holds with pass or n/a, and a software factory reads those levels: the eight of `finish_change_and_verify` gate its first tiers, the five of Start its tiers that change behaviour (`kirocrew-factory/configure.md`, step 1). Every other practice of the base, in either namespace, gives a report and a plan and stops nothing.


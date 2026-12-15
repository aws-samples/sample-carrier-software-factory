# A long job outlives the session that started it [[long_job_outlives_its_session: Practice]]

- theme: [[#where_agents_work]]
- goes_with: [[#unattended_run_resumes_after_model_outage]], [[#started_service_survives_session]]
- differs_from: [[#started_service_survives_session]]

## Statement [[statement: text]]

A long job outlives the session that started it.

## Why [[why: text]]

An agent's session is short-lived: it is recycled for memory, its turn is cut, its temporary folder is wiped. A job that lives inside the session dies with it, and the plan, the helper scripts and the finished part of the work go with the folder. A wait with no limit hangs until a person interrupts it, a command that asks a question stalls with nobody to answer, and a silent step is taken for a stuck one.

## Needed when [[needed_when: text]]

Agents work in the repository, and they start jobs longer than one turn while the runtime cleans temporary folders or recycles idle sessions. Where every job an agent starts ends within its turn, this practice is not needed.

## Differs [[differs: text]]

`started_service_survives_session` is about a service: the system's service manager owns it, so it stays up after the agent's session. This practice is about a long job of the agent's own work: its state is kept outside the session, its waits have limits and it wakes itself.

## Checks [[checks]]

### Job survives the session [[job_survives_session: text]]

A long job keeps running when the session that started it ends or is restarted.

### State kept outside the temporary folder [[state_outside_temp: text]]

Its plan, scripts, configuration, drafts and each finished unit of work are kept outside the session's temporary folder.

### Wake-up armed first [[wake_up_armed_first: text]]

The run arms its wake-up before its first wait.

### Every wait has a limit [[every_wait_limited: text]]

Every wait has a time limit.

### No interactive input [[no_interactive_input: text]]

A long command takes no interactive input.

### Long steps print progress [[long_steps_print_progress: text]]

A step that can run longer than a minute prints progress.

## Example [[example: text]]

How it works when it is good:

1. A stable folder per run. Before it starts, the run gets a folder that belongs to the environment and not to the session. The plan, the scripts, the configuration and the log live there.
2. The job is started detached. The agent starts the job so that it does not depend on the session's process: handed to the system's job or service manager, or started in the background with its output going to the log and its process id recorded.
3. Each finished unit is saved at once. The job writes every finished unit of work and a line in a step log as it goes. A draft meant for the tracker is saved there as a draft, not kept in the session.
4. The wake-up comes before the wait. Before its first wait the agent arms what will bring it back: a scheduled wake or a hook on the job's end. Only then does it end its turn.
5. Waits are limited. Every wait and every network call has a time limit. When it is reached the agent reads the log, reports where the job stands and decides, instead of waiting on.
6. Nothing asks. Long commands run with the options that answer every question in advance; a command that would stop for input fails at once instead.
7. Progress is printed. A step that can take more than a minute prints a line at a regular pace, so a quiet log means stuck.
8. A new session picks up. A session that starts later finds the run folder, reads the step log and continues from the last finished unit.

## How to check [[how_to_check: text]]

Read the last long runs: where the plan and results were kept, whether work was lost at a session restart, and whether a wake-up was armed before the first wait. Look for waits and network calls with no timeout. In a disposable copy only: start a job, end the session, and see whether it finishes and what a new session finds.

## Propose [[propose: text]]

Launch detached with a log and a monitor. Keep run state in a stable folder per environment. Save a draft where it will be filed, as a draft, at once. Put a limit on every wait. Use a scheduled wake or an event hook for watchers.

## References [[references: [Reference]]]

### nextflow [[nextflow]]

- url: https://github.com/nextflow-io/nextflow/tree/v26.10.7
- stack: Groovy with a Bash launcher, GitHub Actions
- look_at: nextflow

The launcher has a background option that starts the run detached from the shell, writes its process id to a file in the launch folder and returns at once. Shows the first Check only: nothing about a wake-up, limits on waits or progress lines.

# An unattended run survives an outage of its model service and resumes by itself [[unattended_run_resumes_after_model_outage: Practice]]

- theme: [[#where_agents_work]]
- goes_with: [[#long_job_outlives_its_session]]
- differs_from: [[#refused_review_ends_as_infra_failure]]

## Statement [[statement: text]]

An unattended run survives an outage of its model service and resumes by itself.

## Why [[why: text]]

A run that goes overnight will meet a model error, a throttle or a cut turn. If the worker dies on it, the run stands until a person comes back and says "continue", and a night is lost. If the worker continues from what it remembers of the conversation, it repeats finished work or skips a step, because the conversation was cut or compacted.

## Needed when [[needed_when: text]]

Agents work in the repository, and their runs go overnight or over a weekend. Where a person watches every run, this practice is not needed.

## Differs [[differs: text]]

The practice about a review job in the shared pipeline that meets an outage is a different one. This practice is about an agent run with nobody there.

`refused_review_ends_as_infra_failure` is about a review job in the pipeline whose model service refuses it. This practice is about an agent run with nobody there that meets the same outage and resumes by itself.

## Checks [[checks]]

### Retry with a growing pause [[retry_growing_pause: text]]

A model error is retried with a growing pause.

### Progress per step [[progress_per_step: text]]

Progress is recorded per step.

### Dead worker restarted [[dead_worker_restarted: text]]

A dead worker is restarted without a person.

### Unfinished units reported [[unfinished_units_reported: text]]

The run reports which units did not finish.

### State from recorded progress [[state_from_record: text]]

A resumed turn rebuilds its state from the recorded progress, not from the conversation.

### Stale wake dropped [[stale_wake_dropped: text]]

A wake-up signal made for an earlier pass of the run than the last finished one is dropped when it arrives.

## Example [[example: text]]

How it works when it is good:

1. The work is cut into units. The run has a list of units, each small enough to finish in one turn, kept in a file or a ledger outside the conversation.
2. Each step leaves a record. When a unit is started and when it is finished, the worker writes that down at once, with what was produced and where. The record is written before the worker goes on, not at the end of the turn.
3. A model error is waited out. On an error or a throttle the call is repeated after a pause that grows with each attempt, up to a written number of attempts.
4. A supervisor watches the workers. Something outside the workers (a scheduler or the coordinator) sees a worker that died or went silent and starts a new one for the same unit.
5. A resumed worker reads the record first. It rebuilds what is done and what is next from the record of step 2, and does not trust what it finds in the conversation.
6. A half-done unit is safe to repeat. Units are written so that doing one again does no harm: the worker checks whether the result already exists before it acts.
7. Old wake-up signals are dropped. Each signal carries the number of the pass of the run it was made for. A signal for an earlier pass than the last finished one is discarded when it arrives.
8. The morning report. At the end the run names the units that finished and those that did not, with the last error of each.

## How to check [[how_to_check: text]]

Count the last overnight runs that ended mid-step on a model error and needed a person to say "continue".

## Propose [[propose: text]]

Retry with backoff. Record progress per step. Restart dead workers. Report which units did not finish.

## Recommended [[recommended: text]]

Read the pause the service itself asks for before the run's own pause, add a random part to each pause so that many workers do not come back in the same second, and cap the pause.

## References [[references: [Reference]]]

### anthropic-sdk-python [[anthropic_sdk_python]]

- url: https://github.com/anthropics/anthropic-sdk-python/tree/v2.12.0
- stack: Python client library, GitHub Actions
- look_at: src/anthropic/_base_client.py, src/anthropic/_constants.py

A failed call is repeated after a pause that doubles with each attempt up to a cap, with a random part, and the pause the server asks for is used first. The default number of attempts is small, and nothing here records progress or restarts a worker.

### langgraph [[langgraph]]

- url: https://github.com/langchain-ai/langgraph/tree/checkpoint==4.3.2
- stack: Python workflow engine, GitHub Actions
- look_at: libs/checkpoint/langgraph/checkpoint/base/__init__.py

The storage interface for progress per step: state is saved after a step and read back on resume, and the writes of steps that finished before a failure are kept for the resumed run. Shows the second and fifth Checks; no retry, no restart of a worker, no dropped wake.

# Each concurrent worker has its own working copy [[own_working_copy_per_worker: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#one_acting_agent_per_item]]

## Statement [[statement: text]]

Each concurrent worker has its own working copy.

## Why [[why: text]]

Two workers in one checkout write over each other: one switches the branch under the other, one's uncommitted files land in the other's commit, two edits to one file run at once and one is lost. Shared state between copies does the same more quietly: set-aside changes taken by the wrong worker, a version number picked by two.

## Needed when [[needed_when: text]]

Agents work in the repository, and more than one agent or session works on it on one machine. A single agent on a machine of its own does not need this practice.

## Differs [[differs: text]]

The practice of one acting agent per item is about the tracker. This practice is about working copies on one machine.

`one_acting_agent_per_item` is about one acting agent per item in the tracker. This practice is about working copies on one machine, one per worker.

## Checks [[checks]]

### Own working copy [[own_working_copy: text]]

During a run, no two live workers have the same working folder.

### One issue at a time [[one_issue_at_a_time: text]]

A worker takes one issue at a time.

### Shared checkout on the main branch [[shared_checkout_on_main: text]]

The shared checkout stays on the main branch.

### Output exists before it is used [[output_exists_before_use: text]]

A step that uses another step's output starts only after that output exists.

### No shared state between copies [[no_shared_state: text]]

Working copies share no state that one can take from another.

## Example [[example: text]]

How it works when it is good:

1. The rule is in the agents' rule file. The file every agent reads says: never work in the shared checkout; make a working copy of your own for each item.
2. One copy per item. When a worker takes an item it creates a working copy on a new branch, in a folder named after the item, outside every other working copy.
3. The shared checkout is read-only in practice. It stays on the main branch with a clean tree, and is used to read and to create working copies from.
4. One item per worker. A worker finishes or hands back its item before it takes the next, so one copy holds one line of work.
5. Nothing shared that can be taken. Workers do not use a store of set-aside changes, or any other store, that all copies of one repository see. Unfinished work is a commit on the worker's own branch.
6. Numbers are given, not guessed. A version, an issue number or any other value that must be unique is read from the place that issues it, after it exists.
7. Order between steps. A step that needs another step's output (a commit before its push, an issue before a reference to it) starts when that output is there, and checks for it.
8. The copy goes when the work is merged. The working copy is removed after the merge; things that pointed at it, such as a test environment, are moved or stopped first.

## How to check [[how_to_check: text]]

Look at the branch of the shared checkout during a run, for uncommitted files from another session, and for the rule in the agents' rule file.

## Propose [[propose: text]]

One working copy per worker, written into the agent rules.

## References [[references: [Reference]]]

### claude-squad [[claude_squad]]

- url: https://github.com/smtg-ai/claude-squad/tree/v1.0.20
- stack: Go, GitHub Actions
- look_at: session/git/worktree.go, README.md

Each agent session gets a working copy and a branch of its own, kept under the tool's own folder, with a recorded flag so that clean-up does not delete a branch the session did not create. Shows the first Check only.

# A test environment belongs to one run at a time [[test_environment_one_run_at_a_time: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#agent_removes_only_what_it_made]]

## Statement [[statement: text]]

A test environment belongs to one run at a time.

## Why [[why: text]]

A shared test environment that is recreated often is rarely in the state a run assumes: files older than the commit under test, a missing fix, leftovers of the last run. Results taken on it are false both ways. Two runs on one environment spoil each other, and an environment deleted under a running test costs the whole run.

## Needed when [[needed_when: text]]

Several sessions or people share one test environment that is recreated often. Where each run creates and removes an environment of its own, this practice is not needed.

## Differs [[differs: text]]

`agent_removes_only_what_it_made` is about one agent's own processes and objects. This practice is about a shared environment that another run may still use.

## Checks [[checks]]

### Preflight against a list [[preflight_against_list: text]]

Before a test run the environment is checked against a list of what must be present.

### One run has it [[one_run_has_it: text]]

One run has the environment to itself.

### No deletion under a run [[no_deletion_under_run: text]]

An environment with a run in progress is not deleted without the run owner's word.

## Example [[example: text]]

How it works when it is good:

1. A list of what must be there. The repository holds the list a test environment has to satisfy: which services answer, which build is deployed, which accounts and settings exist.
2. The preflight runs first. The first step of every test run checks the environment against that list, at the start, before the work changes anything. A failed preflight ends the run as "not run".
3. The deployed commit is marked. The script that publishes a build to the environment writes the commit into a marker there. The preflight compares the marker with the commit under test.
4. A lock per run. Before it starts, a run takes a lock on the environment that names the run and its owner. A second run sees the lock and waits or takes another environment.
5. Who uses it is visible. The lock can be read by anyone: which run, since when, whose.
6. Deletion is protected. The environment's deletion protection is on. Only the coordinator of the run tears it down, after the last step or on a person's word; a worker inside the run never does.
7. The lock is given back. At the end the run releases the lock, and a lock whose run is dead is released after a written time.

## How to check [[how_to_check: text]]

Is there a preflight, and did the last run execute it? Is deletion protection on? Is there a visible mark of who uses the environment? Read the run instructions for automatic teardown.

## Propose [[propose: text]]

A preflight step. A commit marker written by the publish script. Deletion protection. A lock per run. Teardown only after the last step or on a person's word.

## Recommended [[recommended: text]]

Make the lock a lease that the run has to renew. An environment whose lease was not renewed is cleaned before the next run gets it, so a run that died can neither hold the environment nor leave it dirty.

## References [[references: [Reference]]]

### boskos [[boskos]]

- url: https://github.com/kubernetes-sigs/boskos/tree/67d2d22e90828463123f6c4407741ff619806958
- stack: Go service, Prow
- look_at: README.md, ranch/ranch.go

A lease service for test environments: a run acquires a free one and becomes its owner, only the owner may update or release it, an owned one is not removed, and a lease with no update is taken back and cleaned. It does not show a preflight against a list of what must be present. The repository has no tags; the url is a commit.

# The command-line client talks to the intended code host from any folder [[client_reaches_intended_code_host: Practice]]

- theme: [[#where_agents_work]]

## Statement [[statement: text]]

The command-line client talks to the intended code host from any folder.

## Why [[why: text]]

A client that works out its host from the folder it stands in talks to the wrong host when the first remote is another one, and to none when started outside a repository. The answer is "not signed in" or "project not found", the agent takes it for a lost sign-in, and a person is asked to repair what is not broken. A read check can succeed over one transport while a push over the stored remote's transport is refused.

## Needed when [[needed_when: text]]

The repository has more than one remote, or tools run outside a repository. One remote, one host and tools that always run inside the checkout do not need this practice.

## Checks [[checks]]

### Outside a repository [[outside_repository: text]]

The client reaches the intended code host when started outside a repository.

### First remote is another host [[first_remote_other_host: text]]

The client reaches the intended code host when the first remote is another host.

### Stored remote uses the accepted transport [[remote_accepted_transport: text]]

The remote stored in every clone uses the transport the code host accepts.

## Example [[example: text]]

How it works when it is good:

1. The host is written once. The configuration of the agents names the code host and the project in full. Nothing is guessed from the folder.
2. The client is told. Every call of the command-line client gets the host and the project explicitly, through the client's own setting or environment, set in one wrapper that all scripts use.
3. The wrapper is the only door. Scripts and agents call the wrapper, not the bare client, so no call can fall back to "the first remote".
4. The clone's remote is checked. The set-up check reads the address of the remote that pushes go to, in every clone and working copy, and compares its transport with the one the host accepts for this account.
5. The identity call is the test. The set-up check asks the host "who am I" from a folder outside any repository and from a repository whose first remote is another host. Both must name the intended account on the intended host.
6. A real write is the proof of a push. Where the check must show that pushing works, it pushes to a scratch branch made for the check and removes it, with the same remote and credential the agent uses, not with a wrapped read. This step writes to the code host, so it runs only where a person has allowed it.
7. A wrong host is its own error. When the answer comes from another host than the one named, the wrapper says so, instead of passing on "not signed in".

## How to check [[how_to_check: text]]

Run an identity call from a folder that is not a repository and from a repository whose first remote is another host.

## Propose [[propose: text]]

Force the host explicitly in the client and in the configuration.

## References [[references: [Reference]]]

### kubernetes [[kubernetes]]

- url: https://github.com/kubernetes/kubernetes/tree/v1.37.2
- stack: Go with Bash scripts, Prow
- look_at: hack/cherry_pick_pull.sh

The script names the target repository explicitly in two of its five client calls, taken from a named remote and settable by variables, instead of letting the client pick the first remote. It names the repository, not the host, and shows nothing about running outside a repository or about the transport.

### ruff [[ruff]]

- url: https://github.com/astral-sh/ruff/tree/0.17.6
- stack: Rust, GitHub Actions
- look_at: .github/workflows/sync_typeshed.yaml

Every call of the code-host client in the job names the repository explicitly, so the result does not depend on the folder or on the remotes of the checkout. It shows no Check of this practice, only the habit of naming the target: it names the repository, not the host, and shows nothing about running outside a repository or about the transport.

# Every step that only a person can do is listed before an unattended run starts [[person_only_steps_listed_before_run: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#standing_permissions_restored_after_restart]], [[#person_only_stop_is_in_their_list]]

## Statement [[statement: text]]

Every step that only a person can do is listed before an unattended run starts.

## Why [[why: text]]

A run that is meant to go through the night stops at the first thing only a person can do: a start button, an approval prompt that times out, a locked screen, a sign-in in a browser. Nobody is there, the prompt is declined by the clock, and the run stands until morning having done little of its work.

## Needed when [[needed_when: text]]

Agents work in the repository, and a run needs a browser, an approval prompt, a start button or an unlocked screen. A run whose every step is a call the agent can make by itself does not need this practice.

## Differs [[differs: text]]

The practice that standing permissions come back after a restart is about the product that runs the agents. This practice is the general half: the list is made before the run.

`standing_permissions_restored_after_restart` is about the agents' host: agents get their standing permissions back after a restart, and an agent that waits for one is not shown as idle. This practice is about any unattended run: the steps only a person can do are listed before it starts.

`person_only_stop_is_in_their_list` is about a stop that comes up while work is under way: it is put in the person's list and the person is told at once. This practice is about a list made before an unattended run starts, so that each step only a person can do is done or replaced before the person leaves.

## Checks [[checks]]

### The list exists before the run [[list_before_run: text]]

A list of person-only steps exists before the run starts.

### Each step done or replaced [[each_step_done_or_replaced: text]]

Each listed step is done before the person leaves, or replaced by a call the agent can make.

## Example [[example: text]]

How it works when it is good:

1. The plan is walked through for people. Before the run, the agent goes through its plan step by step and marks each one that needs a person: a click, an approval, a sign-in, a secret typed in, an unlocked screen.
2. A dry run confirms it. Where possible the flow is run once in a mode that does nothing but shows every prompt it would raise. What appears is added to the list.
3. The list is shown before the person leaves. It names each step, when in the run it comes, and what happens if it is not done.
4. Each step gets one of two answers. Either the person does it now (signs in, grants the standing permission, presses start), or the step is replaced by a call the agent can make: a programmatic call instead of a button, a test account instead of the person's, a headless run instead of a screen.
5. What cannot be answered ends the run early. A step that can be neither done ahead nor replaced is placed last, or the run is cut so that it ends before that step, and says so.
6. The run starts in the mode it will stay in. It runs headless and with the standing permissions from the first minute, so the first hour shows what the night will be.
7. A stop still reaches the person. If the run meets a person-only step that was missed, it says so once in the place the person reads, and the step is added to the list for the next run.

## How to check [[how_to_check: text]]

Read the plan of the last unattended run for a list of person-only steps. Count the moments in its log where it stood on a click, an approval or a locked screen. A dry run of the flow shows the same in advance.

## Propose [[propose: text]]

Do those steps before leaving, or replace them with a programmatic call. Run headless from the start.

# A known failure of a tool is written where every run reads it first [[known_tool_failure_in_startup_rules: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#instructed_commands_run_as_written]]

## Statement [[statement: text]]

A known failure of a tool is written where every run reads it first.

## Why [[why: text]]

Each agent session starts without what the last one learned. When a tool breaks the same way for days, every run meets the failure afresh, guesses a cause (most often an expired sign-in), and asks a person for help. The person explains the same way round to each session.

## Needed when [[needed_when: text]]

Agents work in the repository, and their runs start without a person present. A tool failure seen once does not need this practice.

## Differs [[differs: text]]

`instructed_commands_run_as_written` is that the instructions themselves are right. This practice records a known failure of a tool and the way round it.

## Checks [[checks]]

### In the rules read first [[in_rules_read_first: text]]

A known failure of a tool the run depends on, and the working way around it, is in the rules every run reads before its first command.

### Tool checked before the sign-in is blamed [[tool_checked_first: text]]

An error that looks like an expired sign-in is first checked against the tool itself.

## Example [[example: text]]

How it works when it is good:

1. One place every run reads. The repository's instruction file for agents, or the standing rules of the agents' host, has a section for known failures. Every run reads it before its first command, and so do the instructions of unattended jobs.
2. One entry per failure. An entry names the tool, the symptom as it appears (the error text), since when, and the way that works instead.
3. It is written the first time it repeats. When a second run meets the same failure, the entry is added then, by the agent or the person who saw it, not after the fifth.
4. The tool is tested before the sign-in is blamed. When a call fails with something that looks like a lost sign-in, the agent first makes a call that needs no sign-in, such as asking the tool for its version. If that fails too, the tool is broken, and no person is asked to sign in again.
5. The entry names the tracking item. Each entry points at the item where the tool's fault is followed, so it is known who repairs it.
6. Entries are removed. When the tool is repaired the entry is deleted in the same change, and a dated entry older than a set time is checked again.
7. The way round is tested. The working way named in the entry is a command that was run, not a guess.

## How to check [[how_to_check: text]]

Look for the same tool error in several runs. Check the run's start-up rules for an entry naming the tool, the symptom and the working path.

## Propose [[propose: text]]

Add the failure to the standing rules and to the instructions of unattended jobs. Check that the tool works on a call that needs no sign-in before asking a person to sign in again.

## Recommended [[recommended: text]]

Next to the working way, name the ways round that an agent must not try: changing the remote, retrying again and again, another route of sign-in. An agent that is not told will improvise one of them.

## References [[references: [Reference]]]

### next.js [[next_js]]

- url: https://github.com/vercel/next.js/tree/v16.5.0-canary.60
- stack: TypeScript and Rust, GitHub Actions
- look_at: AGENTS.md

The file every agent run loads names tools, the exact error text and the way out: a signing error on fetch or push means stop and ask the person to unlock the key, and a compiler crash means delete named folders and retry. It does not tell the agent to test the tool itself before it blames the sign-in.

### deno [[deno]]

- url: https://github.com/denoland/deno/tree/v2.9.8
- stack: Rust, GitHub Actions
- look_at: CLAUDE.md

The agents' rule file has a troubleshooting section of symptom and fix for the build tool. The entries are general set-up failures more than a recorded failure of one tool, and nothing is said about sign-in errors.

# A wide fan-out of workers starts with a small pilot [[fan_out_starts_with_pilot: Practice]]

- theme: [[#where_agents_work]]

## Statement [[statement: text]]

A wide fan-out of workers starts with a small pilot.

## Why [[why: text]]

A fault in the brief is paid once per worker. When dozens start at once on a brief nobody tried, all of them stop at the same gate, miss the same tool or edit the same file, and hours and money are gone before the first result is read. Work judged done on separate branches comes back undone once the branches are combined.

## Needed when [[needed_when: text]]

Agents work in the repository, and one coordinator starts several workers at once on one brief. Two or three workers on separate, well-known tasks do not need this practice.

## Checks [[checks]]

### Pilot on one to three items [[pilot_first: text]]

The run is first done on one to three items under the same brief and checks.

### Brief fixed from the pilot [[brief_fixed_from_pilot: text]]

The brief is fixed from what the pilot found.

### Plan reviewed for shared files [[plan_reviewed: text]]

A separate agent reviews the plan for shared files and items with no owner before workers start.

### Accepted on the integrated build [[accepted_on_integrated_build: text]]

The workers' output is accepted on the integrated build.

## Example [[example: text]]

How it works when it is good:

1. The brief and the checks are written. The coordinator writes one brief for all workers and the checks each result must pass.
2. A pilot of one to three. One to three items are run under exactly that brief and those checks, to the end, including the acceptance.
3. The pilot is read. The coordinator reads where the pilot stopped, what it asked, what tool was missing, how long and how much it cost, and shows a sample of the output to the person who will read the batch.
4. The brief is corrected. What the pilot found goes into the brief. If the change is large the pilot is repeated.
5. The plan is reviewed by another agent. Before the wave, a separate agent reads the split of work and looks for files that two workers would edit and for items that nobody owns. The split is redone until there are none.
6. Then the wave. The workers start on the corrected brief, each with its own part.
7. Acceptance is on the whole. The workers' branches are combined, the build of the combined tree is checked, and each item is judged there, not on its own branch. Changed regions that match no item are listed.

## How to check [[how_to_check: text]]

Check whether the last wide run had a pilot and whether its brief changed after it.

## Propose [[propose: text]]

Make a pilot a required step before any wave; show a sample to the reader before the batch.

# A finished result is tied to the commit it judged and delivered once [[result_tied_to_commit_delivered_once: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#review_comment_shows_newest_run]]

## Statement [[statement: text]]

A finished result is tied to the commit it judged and delivered once.

## Why [[why: text]]

Results arrive late: a check finishes after its commit was replaced, a worker reports what was fixed an hour ago. If each is posted, the person reads old verdicts about code that no longer exists and answers "already fixed" again and again. A watcher that posts on every wake buries the one message that needed an answer. When nothing else is posted, a message in the channel means: read this.

## Needed when [[needed_when: text]]

Agents work in the repository, and they post results to a channel a person reads, where a result can arrive after its commit was replaced. Where results go only to a log that nobody is asked to read, this practice is not needed.

## Differs [[differs: text]]

`review_comment_shows_newest_run` is about the review comment on the change: it shows the newest run and agrees with the job state and the log. This practice is about a finished result being sent to the person: it names its commit, arrives once, and a stale one arrives not at all.

## Checks [[checks]]

### Result names its commit [[result_names_commit: text]]

Each result names the commit it judged.

### Delivered once [[delivered_once: text]]

A result is delivered once: a second send of the same result for the same commit posts nothing.

### Stale result is recorded silently [[stale_recorded_silently: text]]

A result for a replaced commit is recorded without a message to the person.

### Empty wake posts nothing [[empty_wake_silent: text]]

A wake with nothing new posts nothing.

## Example [[example: text]]

How it works when it is good:

1. A result carries a commit. Every result an agent or a job produces (a verdict, a test outcome, a report) holds the id of the commit it looked at.
2. The head is read before delivery. Right before posting, the sender reads the current head of the change. If it equals the result's commit, the result is current.
3. A current result is posted once. It goes to the person's channel in one message, and the sender records that this result for this commit was delivered. A second attempt finds the record and posts nothing.
4. One place per kind of result. Where the channel allows it, the result of a kind (the review, the test summary) lives in one message that is updated, so the reader sees the newest state and not a history.
5. A stale result goes to the record. If the head has moved, the result is written to the log with its commit and no message is sent. Work on the replaced commit is cancelled where it can be.
6. A wake with nothing new is silent. A watcher that wakes and finds no change writes at most a line in its own log.

## How to check [[how_to_check: text]]

Count messages to the person that repeated an old result or reported nothing new.

## Propose [[propose: text]]

Drop stale results by commit id; make empty wakes silent.

## References [[references: [Reference]]]

### vue-core [[vue_core]]

- url: https://github.com/vuejs/core/tree/v3.5.46
- stack: TypeScript, GitHub Actions
- look_at: .github/workflows/size-report.yml, .github/workflows/size-data.yml

The report on a change is one comment, found by a hidden marker and updated in place, and a run for a replaced commit is cancelled, so it never reports. It does not show the commit named in the result or silence on a wake with nothing new.

### sticky-pull-request-comment [[sticky_comment]]

- url: https://github.com/marocchino/sticky-pull-request-comment/tree/v3.0.5
- stack: TypeScript, GitHub Actions
- look_at: action.yml, src/main.ts

The mechanism itself: find the earlier comment by its header, update it, and write nothing when the text is unchanged. Tying the result to a commit is left to the caller.

### next.js [[next_js]]

- url: https://github.com/vercel/next.js/tree/v16.5.0-canary.60
- stack: TypeScript and Rust, GitHub Actions
- look_at: scripts/adopt-pr.js

A person's verdict names one commit, and when the change has moved since, the script stops, pushes nothing and says which commit was reviewed and which was fetched. Shows the first Check and the handling of a replaced commit; not single delivery.

# A change is accepted only on a verdict from a reviewer that did not write it [[verdict_from_reviewer_who_did_not_write: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#two_vendor_models_review_each_change]], [[#author_runs_pipeline_checks_before_first_push]]

## Statement [[statement: text]]

A change is accepted only on a verdict from a reviewer that did not write it.

## Why [[why: text]]

An author checks its work with the same understanding that produced it, and with scripts that share its mistakes. A fix marked "verified" by its own author is verified against the author's idea of the problem. A judge that is given the author's account of what was done confirms the account.

## Needed when [[needed_when: text]]

Agents work in the repository, and agents write the fixes and agents check them. Where a person reads every change before it is accepted, this practice is not needed.

## Differs [[differs: text]]

The practice that reviewers run on different models is a separate one, and so is the author's own review before the push, which does not count as this verdict. This practice keeps one thing: the author does not judge its own work.

`author_runs_pipeline_checks_before_first_push` is about what the author runs before the first push, its own review included; that review does not replace the independent one. This practice is about the verdict that accepts a change, which comes from a reviewer that did not write it; the author's own review does not count as it.

`two_vendor_models_review_each_change` is about reviewers of different models, each a separate required check. This practice is about one thing only: the author does not judge its own work.

## Checks [[checks]]

### Reviewer is not the author [[reviewer_not_author: text]]

The identity recorded for the verdict differs from the identity recorded for the change.

### Reviewer sees problem and evidence only [[sees_problem_and_evidence: text]]

The reviewer sees only the problem and the evidence.

### Reviewer's own method [[own_method: text]]

The reviewer measures with its own method, not the author's scripts.

## Example [[example: text]]

How it works when it is good:

1. Two roles. Every item has an author that makes the fix and a judge that gives the verdict. They are different agents or sessions, and the gate compares the two identities and refuses when they are equal.
2. The author's "verified" is a claim. The author may test its work and say so. The item is accepted only on the judge's verdict.
3. What the judge is given. The judge receives the statement of the problem and the evidence: the diff, the build, the output. It does not receive the author's explanation of why the fix is right.
4. Blind where it matters. When the judge must not know whose work it rates, names are removed from the text and from the file paths, and the ratings are stored apart from anything the authors can write to.
5. The judge measures its own way. It writes or chooses its own check for the problem and runs it. It does not run the author's scripts and does not reuse the author's numbers.
6. A disagreement goes back. When the judge finds defects, the item returns to the author with the judge's evidence, and the next verdict is again the judge's.

## How to check [[how_to_check: text]]

For each accepted item, compare the author with the verifier. Check that the verifier did not reuse the author's scripts and what it was given to read.

## Propose [[propose: text]]

Route every verdict to a separate judge on another model. Fail the gate if the judge model equals the author's or was substituted.

## References [[references: [Reference]]]

### prow [[prow]]

- url: https://github.com/kubernetes-sigs/prow/tree/901165669b4c1d65da9e7a3ab116d8ce96b0d716
- stack: Go, Prow
- look_at: pkg/plugins/lgtm/lgtm.go, pkg/plugins/config.go

The bot refuses the "looks good" verdict from the author of the change and says so in a comment. A second verdict of the same bot, "approve", may by a setting be assumed from an author who holds that right, so only the first is the independent one. It shows the first Check only. The repository has no tags; the url is a commit.

# Before and after evidence shows the same element in the same view [[before_after_evidence_same_view: Practice]]

- theme: [[#where_agents_work]]

## Statement [[statement: text]]

Before and after evidence shows the same element in the same view.

## Why [[why: text]]

Two pictures prove a fix only when everything except the fix is equal. Pictures cut from different parts of a page, in different themes or window sizes, or taken from a build that does not hold the fix, prove nothing, and a reviewer who does not look closely accepts them.

## Needed when [[needed_when: text]]

Fixes to user-facing output are proven with pictures. Where a fix is proven by a test alone, this practice is not needed.

## Checks [[checks]]

### Same element, same view [[same_element_same_view: text]]

Both pictures show the same element of the same page in the same view.

### Baseline and changed build [[baseline_and_changed: text]]

One picture comes from a baseline build and one from the changed build.

### Capture settings fixed [[capture_settings_fixed: text]]

Capture settings are fixed in configuration.

### Build names its commit [[build_names_commit: text]]

Each build used as evidence names the commit it was built from.

## Example [[example: text]]

How it works when it is good:

1. Captures come from a script. Pictures used as evidence are taken by a capture script kept in the repository, not by hand.
2. The settings are a file. Window size, theme, zoom, language and the wait before the shot are fixed in one configuration file that the script reads. The existing pictures of the project were taken with the same file.
3. The anchor is the element. The script is given the page and the element the issue names, finds that element and cuts the picture around it the same way each time.
4. Two builds. One build is made from the base commit and one from the commit of the change. Each is built from an explicit commit id, in a folder of its own, and shows that id.
5. The same script runs on both. The script takes the "before" on the base build and the "after" on the changed build with the same anchor and settings.
6. Each picture says what it is. The file name or a caption carries the commit, the page and the element.
7. The pair is posted together. The change shows both pictures side by side, and a reader can run the script again and get the same pair.

## How to check [[how_to_check: text]]

Open each before and after pair and check that element, crop, theme and window size match.

## Propose [[propose: text]]

Script the captures from a fixed configuration and anchor them on the element the issue names.

## Recommended [[recommended: text]]

Before the shot, wait until the element says it is no longer busy, switch animations off, and fix the time zone and the fonts as well as the window size. Each of these changes a picture without any change in the code.

## References [[references: [Reference]]]

### material-ui [[material_ui]]

- url: https://github.com/mui/material-ui/tree/v9.5.0
- stack: TypeScript, Playwright
- look_at: test/regressions/index.test.js

Each picture is of one named element per route, taken by a script with motion, time zone and window size fixed in code. It does not show the pair of baseline and changed build, or builds that name their commit.

### primer-react [[primer_react]]

- url: https://github.com/primer/react/tree/@primer/react@38.46.0
- stack: TypeScript, Playwright with GitHub Actions
- look_at: playwright.config.ts, e2e/components/Button.test.ts

Capture settings (window size, motion, caret) are fixed in one configuration file, each picture is of one named story in each theme, and the baseline pictures are kept as snapshots. It does not show the commit of each build.

# A statement about the pipeline or the code names the commit it read [[statement_names_commit_it_read: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#write_reported_after_read_back]], [[#done_after_recorded_real_run]], [[#report_numbers_from_kept_script]]

## Statement [[statement: text]]

A statement about what the pipeline or the code does names the commit it read.

## Why [[why: text]]

An agent answers from the checkout it has. A checkout that is days old describes a pipeline that has since changed: the agent reports that tests do not run which do, or builds what already exists. A summary made from top-level documents sounds as sure as one made from the code. The reader cannot tell which it is.

## Needed when [[needed_when: text]]

Agents work in the repository, and they answer questions about the pipeline or the code from a local checkout. An agent that only changes code and makes no statements a person acts on does not need this practice.

## Differs [[differs: text]]

`write_reported_after_read_back` confirms that the agent's own write landed. This practice backs a statement with the current head. Backing a claim with a real run, and backing a number with a kept script, are two other practices.

`done_after_recorded_real_run` is about backing a claim that a fix works with a recorded real run. This practice is about backing a statement about the code or the pipeline with the commit that was read.

`report_numbers_from_kept_script` is about backing a reported number with a kept script or a raw result file. This practice is about backing a statement about the code or the pipeline with the commit that was read.

## Checks [[checks]]

### Based on the current head [[based_on_current_head: text]]

The statement is based on the current head of the target branch.

### Names the commit [[names_the_commit: text]]

The statement names the commit it read.

### Says when not checked [[says_when_not_checked: text]]

A statement the agent did not check says so.

## Example [[example: text]]

How it works when it is good:

1. Fetch first. Before it answers a question about what the code or the pipeline does, the agent fetches the target branch and confirms that the fetch really brought the head.
2. Read at that head. It reads the files at the fetched head, not at whatever its working copy happens to be on.
3. The answer names the commit. The statement begins or ends with the short id of the commit it was read from, and the branch.
4. Read the thing itself. A statement about what a job runs is made from the job's definition and, where possible, from a recent run, not from a document that describes it.
5. What was not checked is said. A part of the answer that rests on memory, on a document or on a guess is marked "not checked", with what would check it.
6. A challenged or repeated statement is read again. When the person doubts it, or when it is repeated after the head has moved, the agent reads the source again at the current head before it stands by the statement.

## How to check [[how_to_check: text]]

Compare the commit the agent read with the current head of the default branch.

## Propose [[propose: text]]

Fetch before answering; name the commit.

# A new scheduled job is run once and its result is read before it is left unattended [[scheduled_job_first_run_is_read: Practice]]

- theme: [[#where_agents_work]]

## Statement [[statement: text]]

A new scheduled job is run once and its result is read before it is left unattended.

## Why [[why: text]]

A scheduled job runs when nobody watches, so its faults are found late. A job set up and never tried fails on its first night. A job whose instructions were copied from the interactive process stays as it was when that process gains a new step, and then publishes what skipped the new gate. A job that lacks an ability works around it in ways nobody would have chosen.

## Needed when [[needed_when: text]]

Scheduled jobs repeat work a person does interactively and run when nobody watches. A repository with no such scheduled jobs does not need this practice.

## Checks [[checks]]

### Run once and read [[run_once_and_read: text]]

A newly scheduled job is run once on demand and its result is read.

### Instructions follow the interactive process [[instructions_follow_process: text]]

Its instructions change whenever the interactive process it copies changes.

### Cannot publish past a gate [[cannot_publish_past_gate: text]]

It cannot publish what skipped a gate.

### Names what is missing and stops [[names_setting_and_stops: text]]

When it lacks an ability only a person can grant, it names what is missing and stops.

## Example [[example: text]]

How it works when it is good:

1. Paused when created. A new scheduled job is created paused. What a good result looks like is agreed before it runs.
2. One run on demand. The job is started once by hand, with the same identity, limits and settings the schedule will use.
3. The result is read. Somebody opens what that run produced and compares it with the agreed result. Only then is the schedule switched on.
4. One set of rules. The job does not carry a copy of the process. It reads the same rule files the interactive process reads, so a new step in the process is a new step in the job.
5. Publishing goes through the gates. What the job produces passes the same judge and checks as interactive work, and the publishing step refuses an entry that lacks their marks.
6. A missing ability stops the job. When the job needs something only a person can grant, it ends with a message that names what is missing, and does not build a way round.
7. Each run leaves a result where it is read. The job reports in one place, briefly, and a failed run is told apart from an empty one.

## How to check [[how_to_check: text]]

For each scheduled job, find its first run and whether someone read its output. Compare the job's instructions with the current interactive rules.

## Propose [[propose: text]]

Trigger once after set-up and read the result. Make the job read the same rule files as the interactive process.

## Recommended [[recommended: text]]

Have a failed unattended run open an item in the tracker by itself, so a failure is read even when nobody opens the job's log.

## References [[references: [Reference]]]

### ruff [[ruff]]

- url: https://github.com/astral-sh/ruff/tree/0.17.6
- stack: Rust, GitHub Actions
- look_at: .github/workflows/sync_typeshed.yaml

The scheduled job can also be started by hand from the same definition, it publishes only by opening a change against the default branch, which passes the usual gates, and a failed run files an issue. It does not show that the first run was read, or rule files shared with an interactive process.

### claude-code [[claude_code]]

- url: https://github.com/anthropics/claude-code/tree/v2.1.330
- stack: Shell and TypeScript, GitHub Actions
- look_at: .github/workflows/auto-close-duplicates.yml, .github/workflows/claude-dedupe-issues.yml, .claude/commands/triage-issue.md

The scheduled job and the event-driven agent job each have a trigger by hand that runs the same steps, and the agent job takes its instructions from a command file in the tree. It does not show that the first run was read, or a stop on a missing setting.

# A worker agent runs with a pinned model, strict permissions and credentials scoped to its own environment [[worker_agent_pinned_and_scoped: Practice]]

- theme: [[#where_agents_work]]

## Statement [[statement: text]]

A worker agent runs with a pinned model, strict permissions and credentials scoped to its own environment.

## Why [[why: text]]

A worker started from defaults runs on whatever model and permission mode the defaults name that day: a larger model than planned, or a mode that approves every command. A worker that holds a credential wider than its own environment can damage what it was never meant to touch. A worker that meets a failing security check and turns the check off has removed the only thing that would have stopped a real attack.

## Needed when [[needed_when: text]]

Agents work in the repository, and workers are started from templates, create test environments, or meet host-key and certificate checks. A single agent run by a person who approves each command does not need this practice.

## Checks [[checks]]

### Model pinned [[model_pinned: text]]

The worker's model is pinned explicitly, not inherited from defaults.

### Permission mode set [[permission_mode_set: text]]

Its permission mode is set explicitly.

### Credentials scoped [[credentials_scoped: text]]

Each credential it holds is scoped to its own environment.

### Security checks stay on [[security_checks_stay_on: text]]

A security check that fails stays switched on.

## Example [[example: text]]

How it works when it is good:

1. Workers come from a template. The template that starts a worker is a file in the repository or in the host's configuration, and changes to it are reviewed.
2. The model is named. The template names the model and its settings in full. Nothing is left to "the default", and the worker's first log line says which model it runs on.
3. The permission mode is named. The template says what the worker may do without asking: which tools, which commands, which folders. A mode that approves everything is not used for unattended workers.
4. Credentials per environment. Each worker gets credentials made for its own environment: a token for its one project, a role for its one test environment. A token of a group owner or one that reaches other environments is never handed to a worker.
5. Scope is read. At start the worker, or the thing that starts it, reads what each credential reaches and stops when it reaches more than the worker's environment.
6. A failing security check is a stop. When a host key, a certificate or a signature does not verify, the worker stops and reports what failed. The rules forbid the options that switch such checks off.
7. The ban is checked. The agents' commands are searched for those options, in the pipeline for scripts and in transcripts for sessions, and a hit is a finding.

## How to check [[how_to_check: text]]

Inspect a worker's model, permission mode and the scope of each credential it holds. Search agent commands for disabled security checks.

## Propose [[propose: text]]

Pin model and permissions in the worker template. Issue credentials per environment. Forbid the disabling flags in the agent rules; the agent stops and reports.

## Recommended [[recommended: text]]

Give the agent job a list of the outside hosts it may reach, each named in full with what uses it, and block the rest.

Store no key for the model service. The job's own identity is exchanged for a short-lived credential at each run.

## References [[references: [Reference]]]

### claude-code [[claude_code]]

- url: https://github.com/anthropics/claude-code/tree/v2.1.330
- stack: Shell and TypeScript, GitHub Actions
- look_at: .github/workflows/claude.yml, .github/workflows/claude-issue-triage.yml, .github/egress-firewall.yaml

Each agent job names its model and permission mode, a list of tools it may not use, and the rights of its token; the model credential is short-lived and issued for the job's identity, and outgoing connections are limited to a list of hosts. It does not show a rule that a failing security check is never turned off.

### claude-code-action [[claude_code_action]]

- url: https://github.com/anthropics/claude-code-action/tree/v1.0.286
- stack: TypeScript, GitHub Actions
- look_at: .github/workflows/claude.yml

The agent job states its model and permission mode even where they equal the defaults, a separate job with read rights only checks where the change comes from before the agent starts, and the agent is told not to work around a denied command. The job's own token has write rights on code, changes and issues.

### react [[react]]

- url: https://github.com/facebook/react/tree/v19.3.1
- stack: JavaScript, GitHub Actions
- look_at: .claude/settings.json

A permission file for agents in the tree: a list of commands allowed without asking and a list of commands refused. It sets no permission mode and names no model.

# An agent shows a person the full text and gets a yes before it files or publishes it [[full_text_shown_before_filing: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#approval_bound_to_exact_content]]

## Statement [[statement: text]]

An agent shows a person the full text and gets a yes before it files or publishes it.

## Why [[why: text]]

Text an agent files is acted on at once: an issue becomes a task that other agents take, a design becomes the plan, a published page is read. If the person sees it only afterwards, a wrong text has already started work, and undoing it means closing items and stopping agents by hand.

## Needed when [[needed_when: text]]

Agents work in the repository, and text an agent files or publishes is acted on before a person has read it. Where nothing acts on a filed text until a person has sorted it, this practice is not needed.

## Differs [[differs: text]]

`approval_bound_to_exact_content` binds an approval to exact content. This practice is that the text is shown at all.

## Checks [[checks]]

### Full text shown first [[full_text_shown_first: text]]

The full text of a design, an issue or any generated text is shown before it is filed, committed or handed over.

### The yes comes before the write [[yes_before_write: text]]

The person's yes comes before the write.

## Example [[example: text]]

How it works when it is good:

1. The rule is in the agent's instructions: show, then wait for the yes, then write.
2. The whole text is shown. The agent puts the complete text in front of the person in the conversation or as a draft: the full issue, the full design, every generated text. A summary or a title list is not the text.
3. A batch is shown as a batch. When the agent is about to file many items, all of them are shown first, with how they depend on each other.
4. The yes is the person's own. It is the person's message after the text was shown. Text that comes from a tool, a file or the code host is never a yes.
5. The write follows the yes. Only then does the agent file, commit or hand over, and it says what it wrote and where.
6. The command refuses without it. The commands that create and publish take an approval mark, and stop when it is missing.

## How to check [[how_to_check: text]]

In design and conversation transcripts, look for a commit, publish or create call with no approval by the person just before it.

## Propose [[propose: text]]

Write "show, wait for the yes" in the instructions. Have the publish and create commands refuse without an approval mark.

## Recommended [[recommended: text]]

Make the yes something the person has to type, such as a name taken from what was shown, and not a single key. Refuse a caller that is not a person at a terminal, and give such a caller a mode that only reports.

Check once more, right before the write, that what is about to be written is what was shown.

## References [[references: [Reference]]]

### next.js [[next_js]]

- url: https://github.com/vercel/next.js/tree/v16.5.0-canary.60
- stack: TypeScript and Rust, GitHub Actions
- look_at: scripts/adopt-pr.js, AGENTS.md

Before the script publishes somebody else's change it prints the author, the exact commit and every touched file, refuses to run without a person at a terminal, and goes on only after the person typed the author's name. It shows the list of files and asks the person to read the diff, not the full text itself.

### airflow [[airflow]]

- url: https://github.com/apache/airflow/tree/3.4.0
- stack: Python, GitHub Actions
- look_at: AGENTS.md, .agents/skills/airflow-publish-changes/SKILL.md

The agents' rules say that drafting a text does not authorise posting it, and the publishing procedure has the agent open the creation page with the text filled in, for the person to read and submit. It covers changes, not issues or designs.

# An agent reports a write only after it read the result back [[write_reported_after_read_back: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#statement_names_commit_it_read]]

## Statement [[statement: text]]

An agent reports a write only after it read the result back.

## Why [[why: text]]

A push can print nothing and not land, or land one commit of two. A command that sets labels can report success and set none. The agent that reports "pushed" or "labelled" from the command's exit alone sends everyone after it to work on a state that does not exist: a pipeline that never starts, an item that stays unsorted.

## Needed when [[needed_when: text]]

Agents work in the repository, and they report their own pushes or tracker writes to a person or to another agent.

## Differs [[differs: text]]

`statement_names_commit_it_read` names the commit a statement was read from. This practice confirms that the agent's own write landed.

## Checks [[checks]]

### Remote head equals the intended commit [[remote_head_equals_intended: text]]

After a push the remote head equals the intended commit before the agent reports it.

### Tracker writes read back [[tracker_writes_read_back: text]]

Each tracker write is read back before the next write that builds on it.

### Retry for that item alone [[retry_that_item_alone: text]]

A failed write is retried for that item alone.

## Example [[example: text]]

How it works when it is good:

1. The intended state is known before the write. Before a push the agent notes the commit it means to publish and the branch. Before a tracker write it notes the comment or the label it means to set.
2. The push goes through a helper. One helper pushes and then asks the code host for the head of that branch. It succeeds only when the head equals the intended commit, and fails loudly otherwise.
3. The report comes after. "Pushed" is written only when the helper succeeded, with the commit id.
4. Tracker writes one at a time. A comment is written and read back, then the label is set and read back. The agent does not set the label on an item whose comment did not land.
5. A batch is checked per item. After writing to many items the agent reads each one and lists which hold the intended state.
6. A retry is narrow. A write that did not land is repeated for that item alone, not for the whole batch, and a second failure is reported with the item's name.
7. The record shows both. The agent's record of a write holds what it intended and what it read back, so a later reader can see that it was checked.

## How to check [[how_to_check: text]]

Compare "pushed" lines in agents' records with the remote head at that time. List items where one of two writes that belong together is present and the other is not.

## Propose [[propose: text]]

Wrap push in a helper that reads the remote ref and fails otherwise. Verify the label after each write.

# Every command the agents' instructions name runs as written where the agent works [[instructed_commands_run_as_written: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#known_tool_failure_in_startup_rules]]
- goes_with: [[#agent_can_run_tests_where_it_works]]

## Statement [[statement: text]]

Every command the agents' instructions name runs as written where the agent works.

## Why [[why: text]]

An agent follows its written instructions again after every restart and every loss of context. A command in them that the tool refuses, a field value the tracker rejects, or a test command that needs a missing plugin fails each time, and each time the agent finds the way round again or carries a private note from turn to turn. The instructions stay wrong because every agent copes.

## Needed when [[needed_when: text]]

Agents work in the repository, and they follow a written brief after every restart or loss of context. A repository with no instruction file for agents does not need this practice.

## Differs [[differs: text]]

`known_tool_failure_in_startup_rules` records a known failure of a tool. This practice is that the instructions themselves are right.

## Checks [[checks]]

### Commands and values accepted [[commands_accepted: text]]

Each command and field value in the brief is accepted by the tool it calls.

### Test commands end in time [[test_commands_end_in_time: text]]

Each documented test command ends inside the agent's time limit.

### No private workaround [[no_private_workaround: text]]

The agents' notes, summaries and transcripts hold no replacement for a command or field value the brief names.

## Example [[example: text]]

How it works when it is good:

1. The commands are few and named. The instruction file for agents names the commands to build, to test a part, to test all, to check style, and the calls to the tracker with their field values. Each is written out in full.
2. They are the pipeline's commands. Where it can, the shared pipeline runs the same named commands, so a command that stops working fails the pipeline too.
3. A set-up check runs them. A check goes through the instruction file and runs each command in a fresh working copy of the kind an agent gets, with the agent's tools and limits. A refused option, a missing plugin or a rejected value fails the check.
4. Time is part of the check. Each test command is timed against the agent's limit for one tool call. A command that takes longer gets a shorter variant in the instructions, or a detached form with a way to read the result.
5. What the commands need is installed by the set-up. Every tool and plugin a named command uses is in the development requirements the agent's environment is built from.
6. A workaround is a defect of the instructions. When an agent has to replace a named command, it reports that as a fault of the instruction file, and the file or the environment is changed.
7. Transcripts are read for it. From time to time someone searches the agents' transcripts for refused values and for the same way round carried from turn to turn.

## How to check [[how_to_check: text]]

In a disposable copy only, and against a scratch project: run each command of the brief in an agent's working copy under the agent's time limit. Search transcripts for refused values and workarounds carried from turn to turn. The commands and field values are in the instruction file in the tree, the time limit is in the configuration of the host the agent runs on, and the workarounds are in transcripts of agent runs.

## Propose [[propose: text]]

Fix the brief or the environment. Add a set-up check that runs the brief's commands.

## Recommended [[recommended: text]]

Stronger than a written list: the instructions name one command that prints the commands for the change at hand, from the same logic the shared pipeline uses, and tell the agent to run what it prints.

Run the commands shown in documents as tests, with their output compared, so a documented command that stops working fails the build.

## References [[references: [Reference]]]

### clap [[clap]]

- url: https://github.com/clap-rs/clap/tree/v4.6.9
- stack: Rust, GitHub Actions
- look_at: tests/examples.rs, examples/git.md

Every command line shown in the example documents is run by the test suite and its output compared with the document. It is about documents for people, not an instruction file for agents, and has no time limit.

### claude-code-action [[claude_code_action]]

- url: https://github.com/anthropics/claude-code-action/tree/v1.0.286
- stack: TypeScript, GitHub Actions
- look_at: CLAUDE.md, .github/workflows/ci.yml

The commands the agents' rule file names for tests, types and format are the ones the pipeline runs, word for word. Nothing keeps the two in step, and there is no time limit.

### airflow [[airflow]]

- url: https://github.com/apache/airflow/tree/3.4.0
- stack: Python, GitHub Actions
- look_at: .agents/skills/airflow-publish-changes/SKILL.md

The agent is told to run one command that prints the checks for its change, from the same selection logic the pipeline uses, and to run every command it lists. The tool itself was not opened.

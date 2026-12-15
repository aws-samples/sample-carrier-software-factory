# One control stops all work on an installation [[one_control_stops_all_work: Practice]]

- theme: [[#install_upgrade]]

## Statement [[statement: text]]

One control stops all work on an installation.

## Why [[why: text]]

A person presses stop to be sure that nothing runs: no crew step, no merge. If a step can slip between "may I start" and its start, the installation says "stopped" while a merge happens. If a damaged switch reads as "running", the stop fails exactly when something is already wrong. If an upgrade resumes what a person stopped, the person's decision is overruled by a script.

## Needed when [[needed_when: text]]

The factory has parts that act without being asked each time: crews, a merger, scheduled jobs.

## Checks [[checks]]

### One control [[one_control: text]]

One control stops all work on an installation.

### Nothing starts after a stop [[nothing_starts: text]]

After a stop no step starts.

### A hard stop ends a running step [[hard_stop_ends_step: text]]

A hard stop ends a running step.

### Unreadable means stopped [[unreadable_means_stopped: text]]

An unreadable stop state counts as stopped.

### A person's stop stays [[persons_stop_stays: text]]

No automatic procedure resumes a stop a person made.

## Example [[example: text]]

How it works when it is good:

1. One switch. The installation has one stop state that every part obeys: crews, the triager, the merger and every scheduled job. A person sets it from one control and does not have to stop the parts one by one.
2. Two strengths. A stop lets a running step finish and starts no new one. A hard stop also ends the steps that are running.
3. Check and start are one act. Every step, before it starts, takes a lock, reads the stop state, registers itself as running, and releases the lock. The stop takes the same lock. So a step either started before the stop and is on the list of running steps, or it does not start.
4. A hard stop works from the list. It ends every process on the list of running steps and confirms that each is gone before it reports "stopped".
5. Doubt means stopped. When the stop state cannot be read, the file is missing, damaged or unreadable, every part treats it as "stopped" and says so.
6. The stop has an author. The state records who stopped and when: a person, or a named procedure such as an upgrade.
7. A procedure resumes only its own stop. An upgrade that stopped the installation for a quiet moment resumes it afterwards. If a person had stopped it before, the upgrade leaves it stopped.
8. Resume is robust. On resume, each independent action, waking each crew, starting each job, runs in its own error handler, so one failure does not leave the rest without a turn.

## How to check [[how_to_check: text]]

Read the stop code: are the last "may start" check and the start of a step under one lock with the stop, and what happens when the stop state cannot be read. Read the upgrade procedure for who resumes. Read the log for steps that started after a stop. In a disposable copy only: hold a step between its "may start" check and its start, then stop; press pause during a running turn; damage the switch file.

## Propose [[propose: text]]

Put the last check and the registration of the started process under one lock with the stop. Record who stopped. Run independent actions after a resume in separate error handlers.

# A second installation cannot sort or merge, by construction [[second_installation_cannot_sort_or_merge: Practice]]

- theme: [[#install_upgrade]]
- differs_from: [[#engineering:each_role_acts_under_own_account]]

## Statement [[statement: text]]

A second installation on the same repository cannot sort or merge, because it does not hold the means to.

## Why [[why: text]]

Two mergers on one repository merge against each other, and two triagers sort the same issue twice. When the only thing between one merger and two is a line in a list of steps, one skipped line is enough, and the same list leaves a file of keys on a disk when it is interrupted. A merger that is on from the first start acts on a repository before anyone has said that it is ready.

## Needed when [[needed_when: text]]

More than one installation serves a repository, settings with keys are copied by an agent following steps, or the install can start a triager or a merger before a person has configured it.

## Differs [[differs: text]]

`each_role_acts_under_own_account` is about accounts: each role has its own, and the account that writes a change cannot merge it. This practice is about a second installation of the factory on the same repository, which does not hold the means to sort or merge.

## Checks [[checks]]

### An ordered sequence is one command [[sequence_is_one_command: text]]

A sequence that must run in a fixed order is one command that refuses and cleans up.

### A second installation cannot sort or merge [[second_cannot: text]]

A second installation cannot sort or merge, by construction.

### Off until turned on [[off_until_on: text]]

The triager and the merger are off after an install or an upgrade until the person turns them on.

## Example [[example: text]]

How it works when it is good:

1. The roles need keys. Sorting and merging are done under credentials that only the installation with that role holds. Without them the code host refuses the act.
2. A copy does not carry the roles. The command that prepares settings for a second installation leaves the role keys out. The second installation can run crews and nothing more.
3. The role is refused, not merely unset. On an installation without the role keys, the switches for the triager and the merger cannot be turned on; the attempt answers with the reason.
4. One command, in order. Adding an installation or moving a role is one command that performs the steps in their fixed order and checks each before the next. There is no list of lines for an agent to follow and skip.
5. It cleans up however it ends. Any file of keys the command wrote on the way is deleted when it finishes, when it fails and when it is interrupted.
6. Off by default. A fresh install and an upgrade both leave the triager and the merger switched off. The installation says so on its status page.
7. A person turns them on. Going live is the person's act. Agents have a documented way to read the switches and to set them on the person's word, so nobody edits a settings file by hand.

## How to check [[how_to_check: text]]

Find operations whose order is given only in prose and ask what happens when one line is skipped. Read which keys the settings of a second installation carry. Read the triager and merger switches as a fresh install leaves them. In a disposable copy only: copy the settings to a second installation and start it.

## Propose [[propose: text]]

Leave the role keys out of the copy and refuse the roles there. Delete the key file however the command ends. Default the switches to off, and give agents a documented way to read and set them.

# The readiness procedure gives the same result when a fresh agent runs it [[readiness_procedure_repeatable_by_fresh_agent: Practice]]

- theme: [[#install_upgrade]]

## Statement [[statement: text]]

The procedure that judges whether a repository is ready for the factory gives the same levels, the grades it ends with, and the same result on each item when run by two fresh agents that have only its text.

## Why [[why: text]]

Readiness is judged by an agent following a text, often another team's agent on a repository the factory has never seen. If two runs of the same text disagree, the level means nothing, and the gaps one run missed surface later as failed work. An author who calibrates the text with their own run confirms only what they already know. Answers of "does not apply" that count as passes inflate the level.

## Needed when [[needed_when: text]]

A repository's readiness for the factory is judged by an agent that follows a written procedure, and that agent did not write the procedure and has not seen the repository before.

## Checks [[checks]]

### Two fresh agents agree [[two_agents_agree: text]]

Two fresh agents with only the procedure text give the same levels and per-item results.

### Readiness comes first [[readiness_first: text]]

The repository passes readiness before the factory takes work on it.

### Docs at the start, checks at the finish [[docs_and_checks: text]]

Readiness covers the documents an agent starts from and the checks a change finishes with.

## Example [[example: text]]

How it works when it is good:

1. Items are observable. The procedure is a list of items, and each says what to look at in the repository and what counts as yes and as no. No item asks for an opinion.
2. "Does not apply" has rules. Each item says when it may be answered "does not apply". Such an answer is shown apart and does not raise the level.
3. Two pillars. The items cover what an agent needs at the start, documents that say where things are, how to build and how to check a change, and what a change meets at the finish: every change gets a run of the checks, and the checks tell a good change from a bad one. A change that gets no run is a gap.
4. The text is tested with fresh agents. Two agents with no other context, and no memory of the repository, each run the procedure from its text alone.
5. The results are compared item by item. Where they differ, the text of that item is at fault. It is rewritten and the pair of runs is repeated until they agree.
6. The author's run does not count. The person or agent who wrote the procedure does not use their own run to calibrate it.
7. The gate is real. The factory takes work on a repository only after the readiness report shows a pass. Where it fails, a remediation run fixes checks and documents first and readiness is run again.

## How to check [[how_to_check: text]]

Run two clean agents on the same repository and compare levels and per-item results. Read the readiness report. Confirm that every change gets a run of the checks.

## Propose [[propose: text]]

Fix the procedure where runs disagree. Never calibrate with the author's own run. Run remediation for checks and documents first; count a missing run of the checks as a gap.

# The factory's crews run in a runtime of their own, apart from the one that hosts the person's everyday chats [[factory_runs_in_installation_of_its_own: Practice]]

- theme: [[#install_upgrade]]

## Statement [[statement: text]]

The factory's crews run in a runtime of their own (a runtime is the program that hosts agents' chats and runs them), apart from the one that hosts the person's everyday chats.

## Why [[why: text]]

An install or an upgrade restarts the runtime it touches. An agent that lives in that runtime cannot carry the operation through: it is stopped by its own command halfway, and a person has to finish by hand. When crews and the person's own chats share one runtime, a restart for the factory interrupts the person, and a fault of the factory takes the person's tools down with it.

## Needed when [[needed_when: text]]

The factory is installed and upgraded by an agent, and the factory's crews run in an agent runtime on a machine where a person also works with agents.

## Checks [[checks]]

### Crews and the person's chats are apart [[crews_and_chats_apart: text]]

Factory crews and the person's own chats do not share a runtime.

### Operated from outside [[operated_from_outside: text]]

An agent outside the factory's runtime installs, upgrades and removes the factory.

## Example [[example: text]]

How it works when it is good:

1. Two runtimes. On the machine there is the person's everyday runtime, where their own chats and agents live, and a second one that belongs to the factory.
2. The factory's has everything of its own. Its own place for settings and state, its own address, its own start and stop, and a pinned version of the runtime program.
3. Crews live only there. The factory's crews, the triager and the merger run in the factory's runtime. None of them runs in the person's.
4. The operator lives outside. The agent that installs, upgrades, stops and removes the factory runs in the person's everyday runtime, or on another machine. Stopping the factory does not stop the operator.
5. The operation is carried through. The operator starts the upgrade, watches the factory's runtime stop and start, reads the version it shows afterwards, and reports. No person has to type the second half.
6. Each can change without the other. The person's runtime can be updated or restarted without touching the crews, and the factory's pinned version changes only by a deliberate upgrade.
7. Removal is clean. Removing the factory deletes its own settings and state, its address and its start entry, and the person's runtime and its services are read back unchanged.

## How to check [[how_to_check: text]]

Read which runtime the crews and the person's chats run in, and who ran the last upgrade.

## Propose [[propose: text]]

A runtime for the factory alone, with its own place for settings and state, its own address and a pinned version of the runtime program.

# A change that needs new crew settings ships the step that applies them [[change_ships_step_that_applies_crew_settings: Practice]]

- theme: [[#install_upgrade]]
- differs_from: [[#engineering:upgrade_keeps_local_changes]]

## Statement [[statement: text]]

A change that works only once running crews have new settings carries the step that applies them, or opens a follow-up issue at merge. After the merge the running crews' settings are what the change expects.

## Why [[why: text]]

Merging a rule does not change crews that are already running. A change that adds a tier (a risk class of work), a scope or a mark and leaves the application of it to "someone" is merged and not in effect: the crew still has its old scope, cannot write the new mark, and the feature looks broken. The missing step lands on the person, who was not told.

## Needed when [[needed_when: text]]

A merged change works only after running crews get a new scope or mark.

## Differs [[differs: text]]

`upgrade_keeps_local_changes` is about files and stored formats on upgrade. This practice is about the settings of crews that already run.

## Checks [[checks]]

### The change carries the step [[change_carries_step: text]]

The change carries a step that applies the settings, or a follow-up issue is opened at merge.

### Settings match after the merge [[settings_match: text]]

After the merge the running crews' settings are what the change expects.

## Example [[example: text]]

How it works when it is good:

1. The change says what it needs. A change to scope rules, tiers or marks has a section in its description: what must be true of the running crews and of the tracker for this to work. For example: this crew's scope includes the new tier; this mark exists; this crew may set it.
2. The need is written as a step. The same change adds a small apply step, a migration, that makes those things true: creates the mark, updates the scope, grants the write.
3. The step is safe to repeat. Running it twice changes nothing the second time, and it reports what it changed.
4. The step runs with the delivery. When the merged change reaches an installation, by upgrade or by the scheduled delivery of tooling, the apply step runs as part of it. Nobody runs it by hand.
5. Where a step is not possible, an issue is. If the change cannot apply the settings itself, because a right is missing or a person's choice is needed, an issue is opened at merge automatically. It names the settings, the crews and who can apply them.
6. The result is checked. After the merge a check compares the running crews' settings with what the change declared, and reports any crew that still has the old ones.
7. Review looks for the section. A change that touches scope rules, tiers or marks and has neither an apply step nor the declared "nothing to apply" is held by its review.

## How to check [[how_to_check: text]]

After a merge that changes scope rules, compare the running crews' settings with what the change expects.

## Propose [[propose: text]]

An apply step in the change, or an automatic follow-up issue.

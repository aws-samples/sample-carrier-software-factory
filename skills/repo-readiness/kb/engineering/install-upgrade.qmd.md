# The upgrade keeps local changes and never deletes [[upgrade_keeps_local_changes: Practice]]

- theme: [[#install_upgrade]]
- differs_from: [[#factory:change_ships_step_that_applies_crew_settings]]

## Statement [[statement: text]]

An upgrade keeps the changes made locally and deletes nothing.

## Why [[why: text]]

A repository that runs an installed tool has adjusted it: a fixed prompt, a changed setting. An upgrade that copies the new package over the old one reverts those fixes without a word. An upgrade that does not know about a file added in the new release leaves the installed copy half new. Data written in a new form that the old release misreads breaks every installed copy not yet upgraded, and nothing says why.

## Needed when [[needed_when: text]]

The repository ships a tool that is installed in other repositories or on other machines, its files and stored formats change between releases, and an installed file may be edited in place where it is installed.

## Differs [[differs: text]]

`change_ships_step_that_applies_crew_settings` is about the settings of crews that already run. This practice is about files and stored formats on upgrade.

## Checks [[checks]]

### Delivers every file [[delivers_every_file: text]]

The upgrade delivers every file a fresh install writes.

### Keeps local changes [[keeps_local_changes: text]]

The upgrade keeps local changes and never deletes.

### Old release can read new data [[old_reads_new: text]]

Data written by a new release stays readable by the previous one.

## Example [[example: text]]

How it works when it is good:

1. One list of files. The files the tool installs are named in one list. The install and the upgrade both read it, and a test fails when a file in the package is on neither's list.
2. The install remembers what it wrote. For each file it records a fingerprint of the content it installed, so that later the upgrade can tell "unchanged since install" from "changed locally".
3. Unchanged files are replaced. A file whose content still equals the recorded fingerprint is replaced by the new version.
4. Changed files are merged. For a file changed locally, the upgrade merges three ways: the old shipped version, the local version and the new shipped version. A merge that applies cleanly is taken.
5. A conflict is shown, not decided. Where the three cannot be merged, the upgrade keeps the local file, puts the new version beside it and lists the file for a person or an agent to resolve.
6. Nothing is deleted. A file the new release no longer ships is left in place and listed as "no longer used". Removing it is a separate, confirmed act.
7. Data stays readable backwards. When a stored format changes, the new release writes the old form wherever the old form can say the same thing, and the previous release is run against data written by the new one as a test.

## How to check [[how_to_check: text]]

Compare the files a fresh install writes with those the upgrade tracks. Read data written by the new release with the previous release.

## Propose [[propose: text]]

One list of installed files for install and upgrade, with a test. Record the fingerprints of installed files and merge three ways. Write the old form wherever it says the same.

# The install text lists each action a person takes and who takes it [[install_text_lists_person_actions: Practice]]

- theme: [[#install_upgrade]]
- differs_from: [[#done_after_recorded_real_run]]

## Statement [[statement: text]]

The install text lists every action a person takes and who takes it. Everything else is put in place by the install itself, on every install path, so that an agent with no context can finish from the shipped bundle.

## Why [[why: text]]

The people who wrote the install know the steps they do without thinking: protect a branch, create a token, approve the first merge. Those steps are in no list, some need rights only an owner of the repository has, and a new team meets them one at a time as stops. A second way of bringing an environment up drifts from the first, and a component applied by hand is missing after the next redeploy.

## Needed when [[needed_when: text]]

The product is installed in a new repository by an agent with a person following a text, or there is more than one way to bring an environment up.

## Differs [[differs: text]]

`done_after_recorded_real_run` is about the general rule that a fix is reported done only after a recorded real run. This practice is about the install of a product: what its text lists for a person, and the walk that proves it.

## Checks [[checks]]

### Each person's action is listed [[person_actions_listed: text]]

The install text lists each action a person takes and who takes it.

### The install puts everything in place [[install_places_everything: text]]

Every component, job and permission is put in place by the install itself, on every install path.

### A fresh agent can finish [[fresh_agent_finishes: text]]

An agent with no context can finish from the shipped bundle.

### Stand-ins are counted [[stand_ins_counted: text]]

An end-to-end walk counts every time a tester stood in for the person.

## Example [[example: text]]

How it works when it is good:

1. The text has two kinds of step. Steps the agent runs, and steps a person takes. Each step of the second kind says who: the owner of the repository, a maintainer, the person at the keyboard. And why an agent cannot do it: it needs a right, a secret typed by a person, an approval.
2. The person's steps are few and collected. They are listed together near the top, so the person knows the whole of what will be asked before the install starts: protection of the default branch, tokens and variables for the checks, the first merges.
3. Everything else is the install's job. Each component, scheduled job, permission and setting the product needs is created by the install command. Nothing is applied by hand on the side, so a redeploy brings back all of it.
4. All paths give the same result. Where there is more than one way to bring an environment up, each is run on a clean environment and the results are compared: the same components, jobs and permissions.
5. The words match the code host. The text uses the names of the code host the repository lives on, for its roles, its settings pages and its kinds of token.
6. A fresh agent proves it. An agent that has only the shipped bundle and the text installs the product in a new repository. Every place where it had to guess is a defect of the text, and is fixed in the text.
7. A walk counts the stand-ins. On each end-to-end walk the tester notes every time they acted as the person. That count is compared with the list in the text; an action that is in no list is added, or moved into the install.
8. What the new repository got unasked is checked. After the install, the protection rules, members and pipelines that the new repository got without anyone asking are read and compared with what the text promises.

## How to check [[how_to_check: text]]

Read the record of the last install walk for actions taken by accounts the text does not name. In a disposable copy only: run the start from the text only and count those actions, and bring up a clean environment by each path and compare components, jobs and permissions. Read what the new repository got without anyone asking, protection rules, members and pipelines, and compare with what the text promises.

## Propose [[propose: text]]

Name the items that only an owner of the repository can do (protection, tokens and variables for the checks, the first merges). Move each hand step into the install. Fix every place where an agent with no context had to guess. Use the words of the code host the repository lives on.

# A move of an installed product to another machine says what it did not carry [[move_says_what_it_did_not_carry: Practice]]

- theme: [[#install_upgrade]]

## Statement [[statement: text]]

When an installed product is moved to another machine, everything the old installed copy held is either carried or listed as not carried.

## Why [[why: text]]

An installed copy holds more than the install wrote: tool servers someone connected later, and what the agents learned and remembered. A move that carries only what the install knows about produces a copy that works and has quietly forgotten the rest. If the old installed copy is deleted before anyone is told, the loss cannot be undone.

## Needed when [[needed_when: text]]

The installed copy holds state that the install did not write: connected tool servers, or the agents' memory.

## Checks [[checks]]

### Carried or listed [[carried_or_listed: text]]

Connected tools and agents' memory are carried, or listed as not carried.

### Seen before the delete [[seen_before_delete: text]]

The person sees that list before the old installed copy is deleted.

## Example [[example: text]]

How it works when it is good:

1. The move is designed, with an inventory. The design of the move names every kind of state an installed copy can hold: settings, secrets, the agents and what each may work on, the record of work, cost records, connected tool servers, agents' memory, caches. For each it says: travels, is rebuilt, or does not travel, and why.
2. The move reads the real installed copy. Before it copies anything, the move command inspects the old installed copy and finds what is actually there, including things added after the install.
3. Anything unknown is named. State the command does not recognise is put on the "does not travel" list with its location. It is never silently skipped.
4. Two lists are shown. The person sees "travels" and "does not travel" before the move starts, and can stop to carry something by hand.
5. The new installed copy is proved first. The move brings the new installed copy up and checks it, with the old one stopped and intact.
6. The delete is its own question. Only then does the command ask whether to delete the old installed copy. The question repeats the "does not travel" list and takes its own yes from the person.
7. A no is safe. If the person declines, the old installed copy stays, stopped, and can be read or copied from for as long as it is kept.

## How to check [[how_to_check: text]]

Read the move's "travels" and "does not travel" lists for tool servers and agents' memory.

## Propose [[propose: text]]

Decide in a design what travels; show both lists before the delete question.

# An automation's own tool calls do not trip its own integrity guard [[factory_calls_do_not_trip_integrity_guard: Practice]]

- theme: [[#install_upgrade]]

## Statement [[statement: text]]

The integrity guard on a work repository does not read the calls the automation itself makes there as tampering.

## Why [[why: text]]

A guard that watches a work repository for changes by anyone else is right to refuse when something else wrote to it. Version-control tools, though, start their own background housekeeping after ordinary commands, and that housekeeping writes files a moment later. The guard then sees "another process" that is the automation's own tool, and refuses every publish. The fault appears with a new version of the tool or once the repository is large enough, far from any change of the automation.

## Needed when [[needed_when: text]]

An automation checks that nobody else changed its work repository.

## Checks [[checks]]

### No background maintenance [[no_background_maintenance: text]]

Calls the automation makes in a guarded work repository start no background maintenance.

### Own calls are not tampering [[own_calls_not_tampering: text]]

The integrity guard does not read the automation's own calls as tampering.

## Example [[example: text]]

How it works when it is good:

1. One door. Every call the automation makes to the version-control tool goes through one wrapper. No part of the automation calls the tool directly.
2. The wrapper switches housekeeping off. For each call it sets the tool's options so that no automatic maintenance, in the foreground or the background, is started as a side effect.
3. Housekeeping is done on purpose. When a work repository needs maintenance, the automation runs it as a step of its own, at a moment it chose, and waits for it to end.
4. The guard records after the automation's last write. It takes its snapshot of the repository's state when the automation's call has finished, and compares before the next one. Nothing of the automation's runs in between.
5. A difference is still an alarm. Since the automation's own calls leave nothing running, any change between two snapshots really is someone else, and the guard refuses as designed.
6. The test uses the real tool. A test builds a repository large enough for the tool to start its housekeeping by itself, runs the automation's own write path with the newest released version of the tool, and expects no refusal. It is run again when the tool's version changes.
7. The host is not trusted to be configured. The wrapper sets the options on each call and does not rely on a setting of the machine, so a new host behaves the same.

## How to check [[how_to_check: text]]

Read the options the automation's wrapper sets on each call, and the tool's setting for automatic maintenance on the host. In a disposable copy only: run the automation's own write path, with the newest version of the version-control tool, on a work repository large enough for the tool to start its housekeeping. A small repository never starts it and shows nothing.

## Propose [[propose: text]]

Switch off automatic maintenance in the one wrapper every call goes through; test with the real tool.

# A routine command is not blocked because of words inside its text [[safety_layer_matches_program_not_text: Practice]]

- theme: [[#crews]]

## Statement [[statement: text]]

The layer that guards agents' shell commands judges the program and its arguments, so a routine command is not blocked for words inside its text.

## Why [[why: text]]

A guard that matches on text blocks a commit whose message happens to contain a dangerous-looking word, and a harmless probe that quotes one. Each false block costs a turn, and the agent then tries other spellings of the same command. That is the behaviour the guard exists to prevent, and it sometimes produces a worse command than the first.

## Needed when [[needed_when: text]]

Agents run shell commands under a filtering policy.

## Checks [[checks]]

### No block for embedded words [[no_block_for_words: text]]

A routine command is not blocked because of words inside its text.

### Blocks are counted [[blocks_counted: text]]

Safety blocks are counted, with how many were false matches.

### Accepted shapes are in the brief [[shapes_in_brief: text]]

The command shapes the safety layer accepts for commit and push are written in the agents' brief.

## Example [[example: text]]

How it works when it is good:

1. The guard reads structure. It splits a command line the way the shell would and looks at each program and its arguments. A word inside a quoted message, a file's content or a comment is data and is not matched.
2. What it must be sure of, it requires to be plain. For an act such as a push it must know the target. A command where the target comes from a variable or a substitution is refused, with the reason "the target cannot be read".
3. The accepted shapes are published. The agents' brief lists the shapes that pass for the routine acts: one act per command; the commit message read from a file; the push as its own call that names the branch.
4. Agents use those shapes from the start. Because the shapes are in the brief, an agent does not find them by trial.
5. A block explains itself. A refusal names the rule that fired and the shape that would be accepted. It never suggests switching the rule off.
6. A refused shape is not retried in disguise. The brief says that the same act in another spelling is the same refused act. After a refusal the agent uses the published shape or reports that it is blocked.
7. Blocks are counted and read. Every block is logged with the command and the rule. On a schedule someone classes them into true and false matches. The false ones become test cases for the guard, and the count of false blocks per week is a number that should fall.

## How to check [[how_to_check: text]]

Count the safety blocks in the session logs and how many of them were false matches. Read the agents' brief for the accepted command shapes.

## Propose [[propose: text]]

Match on the program and its arguments, not on embedded text. Until then: one action per command, the commit message from a file, the push as a separate call to a named branch.

# After a host restart agents have their standing permissions before their first turn [[standing_permissions_restored_after_restart: Practice]]

- theme: [[#crews]]
- differs_from: [[#person_only_steps_listed_before_run]]

## Statement [[statement: text]]

After the agents' host restarts, each agent has its standing permissions before its first turn.

## Why [[why: text]]

Agents run with nobody at the screen. A permission prompt that appears after a restart is answered by nobody, times out as a refusal, and the agent stops, while the list of agents says "idle" and everything looks fine. The easy cure, trusting the whole session, is worse: agents read text written by issue authors, and a broad grant lets that text reach commands that read secrets.

## Needed when [[needed_when: text]]

Agents' commands are subject to permission grants that a person gives, and the agents run unattended.

## Differs [[differs: text]]

`person_only_steps_listed_before_run` is about any unattended run: the steps only a person can do are listed before it starts. This practice is about the agents' host: agents get their standing permissions back after a restart, and an agent that waits for one is not shown as idle.

## Checks [[checks]]

### Permissions before the first turn [[permissions_before_first_turn: text]]

After a host restart agents have their standing permissions before their first turn.

### No hidden prompt [[no_hidden_prompt: text]]

A step the automation starts runs without a hidden permission prompt.

### Waiting is not idle [[waiting_not_idle: text]]

An agent waiting for a permission is not shown as idle.

### Exact commands only [[exact_commands_only: text]]

A grant covers exact commands only.

## Example [[example: text]]

How it works when it is good:

1. Grants are stored. The permissions a person gave an agent to work unattended are saved with the agent's settings, not held in the memory of a running session.
2. Restore comes before wake. When the host starts, it restores each agent's grants first and sends the first wake only after that. An agent whose grants could not be restored is not woken.
3. A grant is a pattern of one command. Each grant names a program and the shape of its arguments. It does not say "this session is trusted" or "read-only commands are fine".
4. The matcher refuses anything attached. A granted command followed by another command, piped into one, containing a substitution or redirected to a file is not the granted command and is asked about. This is proved by tests that run against the real matcher, one for each way of attaching.
5. The automation's own steps are covered. Every command that a scheduled or automatic step issues by design is in the standing grants from the set-up, so a routine step never prompts.
6. A prompt is visible. When an agent does need a permission, its state in the list of agents is "awaiting approval", with what it asked for and since when. It is never shown as idle.
7. Only a person resumes. The approval, and the action that resumes an agent whose request timed out, can be called by a person only. An agent cannot approve for itself or for another agent.

## How to check [[how_to_check: text]]

Read the log after the last host restart for permission prompts and for what the list of agents showed at that time. Read the grants: are they command patterns or whole-session trust, and is there a test against the real matcher. In a disposable copy only: restart the host while a scheduled run is overdue, start one automatic step by hand, and try the granted command followed by a separator, a pipe, a substitution and a redirect.

## Propose [[propose: text]]

Restore grants before the first wake. Show "awaiting approval" first, with a resume action only a person can call. Grant command patterns, never whole-session trust, and prove it with tests against the real matcher.

# A worker's final report reaches the session that coordinates it [[worker_final_report_reaches_coordinator: Practice]]

- theme: [[#crews]]

## Statement [[statement: text]]

The final report of a worker session is accepted and wakes the session that coordinates it.

## Why [[why: text]]

A coordinator that hands out work sleeps until a worker reports. If the report is refused, because the worker lacks the right to call it or because the item was closed a moment before, the result exists only in the worker's own session, the coordinator is never woken, and the finished work stands still until someone looks by chance.

## Needed when [[needed_when: text]]

A coordinator hands work to workers and waits to be woken by their reports.

## Checks [[checks]]

### The report call is not refused [[report_not_refused: text]]

The report call of a worker is not refused.

### A final report on a closed item is accepted [[final_on_closed_accepted: text]]

A final report on a closed item is accepted.

### The report wakes the coordinator [[report_wakes: text]]

The coordinator is woken by the report.

## Example [[example: text]]

How it works when it is good:

1. One channel. A worker has one way to say where it stands: a report call with a status (moving, blocked, question, done), a short summary and pointers to what it made.
2. Every worker may call it. The right to report is part of what a session gets when it is dispatched as a worker, whatever its role or its other restrictions. It needs no approval.
3. The item is found from the session. The report lands on the item the worker was dispatched for. The worker cannot name the wrong item.
4. A final report is always taken. When the item was already closed or handed on by the coordinator, the worker's last report is still recorded, with a note that it arrived after closing. It is not turned away.
5. Done, blocked and question wake. Those three statuses wake the coordinating session with the report in the message. A status of "moving" is recorded and wakes nobody.
6. There is a fallback. When the report call fails for any reason, the worker sends the same content to the coordinator as a direct message and says that the report call failed.
7. Refusals are counted. Each refused report is logged with its reason, and the list is read: a refusal is a fault of the tooling, not of the worker.

## How to check [[how_to_check: text]]

Look for refused report calls in worker sessions, and for items whose worker finished with the coordinator not woken.

## Propose [[propose: text]]

Allow the report call for every worker. Accept a final report on a closed item. Fall back to a direct message.

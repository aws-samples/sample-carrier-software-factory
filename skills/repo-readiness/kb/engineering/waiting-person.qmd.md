# A question to a person does not hold work through the person's night [[question_does_not_wait_through_night: Practice]]

- theme: [[#waiting_person]]
- differs_from: [[#person_only_stop_is_in_their_list]], [[#factory:parked_issue_resumes_on_answer]]

## Statement [[statement: text]]

A question to a person does not hold work through the person's night.

## Why [[why: text]]

A question raised while the person is away holds its item until they are back, so most of the waiting hours come from marks set outside working hours. Work that did not depend on the answer stands still with it. An item that comes back to the person again and again has a problem of its own, and nobody sees it while each question is counted alone.

## Needed when [[needed_when: text]]

Agents can mark a work item as waiting for a person.

## Differs [[differs: text]]

`person_only_stop_is_in_their_list` is about the person learning of the stop. This practice is about how long the answer takes and what the agent does meanwhile.

`parked_issue_resumes_on_answer` is about what the factory does after the answer: the parked issue is picked up again. This practice is about how long the answer takes and what the agent builds meanwhile.

## Checks [[checks]]

### Written limit [[written_limit: text]]

A written time limit exists for answering a waiting item, counted in the person's working hours.

### Answered inside it [[answered_inside_limit: text]]

Waiting items are answered inside the limit.

### Three asks are reported [[three_asks_reported: text]]

An item that asks for a person three times is reported as its own problem.

### Builds what does not depend [[builds_independent_parts: text]]

While a question waits, the agent builds the parts that do not depend on the answer.

## Example [[example: text]]

How it works when it is good:

1. A written limit. The team writes down how fast a waiting item is answered, for example within four working hours. The clock runs only in the person's working hours, so a question asked at night starts counting in the morning.
2. Every wait is measured. For each waiting mark the time from set to cleared is recorded, together with the hour it was set.
3. The agent splits the work before it asks. It names the parts that depend on the answer and the parts that do not, posts the question, and goes on with the second kind.
4. A stated default. Where the item or the rules give a default, the agent writes "I go on with this unless you say otherwise" and goes on. A later answer can change it, and the cost of that is known.
5. Night questions come as one list. Questions raised outside working hours are collected into one morning list, ordered by how much work each one holds, so the person answers the most expensive first.
6. The limit is watched. An item that nears the limit is raised to the person once more. An item past the limit shows in the report.
7. Three asks. An item marked as waiting for the third time is reported as a problem of the item: it is unclear, or a decision is missing. A person rewrites or splits it.
8. The figures. Each week: the waiting hours in total, the share that comes from marks set outside working hours, and the items that asked three times or more.

## How to check [[how_to_check: text]]

For every "waits for a person" mark, take the time from set to cleared, or to the close of the item. Sum the hours, split them by the hour the mark was set, and count the marks per item.

## Propose [[propose: text]]

Batch questions raised at night into one morning list, ordered by how much work each one holds. Let the agent continue on a stated default where one exists. Report any item marked three times or more.

## Recommended [[recommended: text]]

Skip a person who is marked as away, and tell the asker when the person asked has too many open requests, instead of only repeating the question.

## References [[references: [Reference]]]

### triage-ops [[triage_ops]]

- url: https://gitlab.com/gitlab-org/quality/triage-ops/-/tree/70fe4f8c9b599b9ddda7030eb2a9f81c9ce2f4a5
- stack: Ruby, GitLab CI schedules
- look_at: lib/mr_reviewer_response_helper.rb, policies/groups/gitlab-org/hygiene/mr-review-nudge.yml

A written limit of one working day for a reviewer's answer: the clock is stretched over the weekend, people marked as away are skipped, and reminders are capped at two, the last one copied to the author. The limit is counted in calendar hours with weekday rules, not in the person's own working hours. Nothing measures answers against it, and nothing shows the asker working on meanwhile. The repository has no tags; the url is a commit.

# A stop that only a person can clear is in that person's list with the one action that moves it [[person_only_stop_is_in_their_list: Practice]]

- theme: [[#waiting_person]]
- goes_with: [[#question_states_options_and_recommendation]]
- differs_from: [[#question_does_not_wait_through_night]], [[#factory:parked_issue_resumes_on_answer]], [[#factory:triage_names_the_decision]], [[#person_only_steps_listed_before_run]], [[#question_states_options_and_recommendation]]

## Statement [[statement: text]]

A stop that only a person can clear is in that person's list with the one action that moves it.

## Why [[why: text]]

An agent that stops for an approval, a decision or a missing setting and says so only in its own log waits for nothing: the person does not read that log. Green changes wait for hours for an approval nobody knows is wanted. A question asked in the wrong place is never answered. A mark that means "I have a question" on a change that only needs an approval sends the person looking for a question that does not exist.

## Needed when [[needed_when: text]]

Agents stop for approvals, decisions and missing settings, and the person does not watch the agents' own logs.

## Differs [[differs: text]]

`question_does_not_wait_through_night` is about how long an answer takes. This practice is about the stop reaching the person at all.

`parked_issue_resumes_on_answer` is about the issue returning to work by itself after the person answers. This practice is about the stop reaching the person, with the one action that moves it.

`triage_names_the_decision` is about what triage writes on the issue: the decision the person must make. This practice is about the person's list of every stop that only they can clear.

`person_only_steps_listed_before_run` is about a list made before an unattended run starts, so that each step only a person can do is done or replaced before the person leaves. This practice is about a stop that comes up while work is under way: it is put in the person's list and the person is told at once.

## Checks [[checks]]

### In the person's list [[in_persons_list: text]]

Everything that only a person can move is in the person's list, with the reason and the one action that moves it.

### Told at once [[told_at_once: text]]

The person is told at once on a channel they read.

### Asked through the tracker [[asked_through_tracker: text]]

Agents ask only through the tracker.

### Unmoved work alerts [[unmoved_work_alerts: text]]

Work that no worker will move raises an alert: a green, mergeable change is merged or refused with a reason within one merge cycle.

### Green to approval is measured [[green_to_approval_measured: text]]

The time from "all green" to the approval is measured per change.

### Two marks [[two_marks: text]]

"Waits for a decision" and "waits for an approval" are two distinct marks.

### Attention does not hold a merge [[attention_does_not_hold_merge: text]]

A mark that only asks a person to look at a change does not hold its merge once the required approval exists.

## Example [[example: text]]

How it works when it is good:

1. One list per person. It holds everything that only this person can move, wherever it came up. Each entry names the item, why it stopped, and one action: approve this, answer this question, set this setting.
2. Two kinds of wait, two marks. "Waits for a decision" means a question is open. "Waits for an approval" means there is nothing to answer: approve or refuse. The person sees which it is without opening the item.
3. Told at the stop. The entry is made at the moment the agent stops, and the person gets one notification on a channel they read. A new notification goes out when the blocked state changes, not on every wake of the agent.
4. One place for questions. A question is asked on the tracker item, and the agent's brief says so. A question written anywhere else does not count as asked.
5. An undelivered request is not a refusal. If the notification cannot be delivered, the agent keeps waiting and tries again. It does not read silence as "no" and does not undo its work.
6. Attention does not block. Once the required approval exists, the change merges, whatever attention mark it still carries, and the mark is removed.
7. Work nobody will move. A green, mergeable change that is neither merged nor refused with a reason within one merge cycle raises an alert. A red change whose cause only a person can fix is entered in the list as its own kind.
8. The figures. For each change the time from "all green" to the approval is recorded, and the age of the oldest entry in the list raises an alert past a set limit.

## How to check [[how_to_check: text]]

Read the last "needs a person" marks: does each state a question or an action, and how long did it wait. Compare the person's list with the green changes that wait for approval and with the red changes whose cause only a person can fix. Measure the time from the block to the person's first action.

## Propose [[propose: text]]

One notification per change of the blocked state, with the action (approve, answer, fix). Separate "waits for approval" from "has a question". State in the agents' brief that the tracker is the only channel. Report what no agent can clear as its own kind. Alert on the age of the oldest item.

## Recommended [[recommended: text]]

Pass the turn back by machine. When someone else replies, the owner of the change is put back on the list, with the reason.

Make the status marks exclusive: setting one removes the others in the same act.

Name the smallest set of people who can clear the stop, not everyone who could.

## References [[references: [Reference]]]

### gerrit [[gerrit]]

- url: https://github.com/GerritCodeReview/gerrit/tree/v3.15.0
- stack: Java, the review tool's own source
- look_at: java/com/google/gerrit/entities/AttentionSetUpdate.java, java/com/google/gerrit/server/change/AddToAttentionSetOp.java

Each change carries the set of people whose turn it is. Every entry must have a reason, and the person is mailed at the moment they are added. One mark serves decisions and approvals alike, and the action that moves it is not a field.

### prow [[prow]]

- url: https://github.com/kubernetes-sigs/prow/tree/901165669b4c1d65da9e7a3ab116d8ce96b0d716
- stack: Go, Prow
- look_at: pkg/plugins/approve/approvers/owners.go

The bot's comment on a change says that it is not approved, names the people who can approve it and gives the one command that does. It is a comment on the change, not an entry in a person's list. The repository has no tags; the url is a commit.

### rust [[rust]]

- url: https://github.com/rust-lang/rust/tree/1.100.0
- stack: Rust, a triage bot on the code host
- look_at: triagebot.toml

The bot's configuration: "waits for a review", "waits for the author" and "nominated for a team decision" are different labels, and a nomination is posted at once to the team's chat. The command that flips the status labels is in the project rust-lang/triagebot, file src/handlers/shortcut.rs. It shows neither the measure of time to approval nor an attention mark that lets a merge through.

# A waiting or in-progress mark exists only while its condition stands [[state_mark_only_while_true: Practice]]

- theme: [[#waiting_person]]
- differs_from: [[#one_acting_agent_per_item]], [[#factory_state_copy_reconciled_with_code_host]]

## Statement [[statement: text]]

A waiting or in-progress mark exists only while its condition stands.

## Why [[why: text]]

Marks are read by counts and by workers. A closed item that still says "waiting" inflates every figure of waiting. An item that says "in progress" with nobody behind it is skipped by every worker and is never done.

## Needed when [[needed_when: text]]

Work items carry state marks that agents or tools read: counts of waiting items are read from marks, or workers skip items marked as taken.

## Differs [[differs: text]]

`one_acting_agent_per_item` is about who acts on an item. This practice is about the mark on the item and how long it may stay.

`factory_state_copy_reconciled_with_code_host` is about the tooling's cached copy of the code host's state. This practice is about the mark on the item itself and how long it may stay.

## Checks [[checks]]

### Closed means unmarked [[closed_means_unmarked: text]]

A closed work item carries no waiting, paused or in-progress mark.

### None after the close [[none_after_close: text]]

No mark is set after the close.

### A dead claim clears itself [[dead_claim_clears: text]]

A claim with no live worker or open change behind it clears itself.

## Example [[example: text]]

How it works when it is good:

1. Every mark has a written condition. "Waiting" means a question is open. "In progress" means a live worker or an open change stands behind the item. "Paused" means a named hold. The same page says what clears each.
2. Closing clears. When an item closes or its change merges, every state mark is removed in the same act.
3. No mark on a closed item. An attempt to set a state mark on a closed item is refused with a message.
4. A claim has something behind it. An in-progress mark is backed by an open change or by a sign of life from the worker that is renewed while it works.
5. A dead claim expires. A job clears an in-progress mark that has had nothing behind it for a set time, leaves a note, and the item returns to the queue.
6. A hold says what ends it. The note of a hold mark names the event or the person that lifts it.
7. Counts stop at the close. Any figure of waiting time ends at the close of the item at the latest, so a leftover mark cannot add hours.
8. The sweep. A periodic query lists closed items with a state mark, marks set after a close, and in-progress items with nothing behind them. All three lists are expected to be empty.

## How to check [[how_to_check: text]]

List closed items that carry a state mark. Count marks set after the close. List open items with an in-progress or hold mark and no open change or live worker behind it. The marks and the close times are in the tracker on the code host; whether a worker is alive is seen on the machine where the workers run, or in the transcripts of their runs.

## Propose [[propose: text]]

Clear state marks on close and on merge. Refuse to set one on a closed item. Expire a claim after a timeout without a backing change. Have each hold mark say what clears it.

## Recommended [[recommended: text]]

Remove what the mark said along with the mark. A bot that set a label and wrote a comment deletes its own comment when the label goes, so nothing untrue is left on the item.

## References [[references: [Reference]]]

### gerrit [[gerrit]]

- url: https://github.com/GerritCodeReview/gerrit/tree/v3.15.0
- stack: Java, the review tool's own source
- look_at: java/com/google/gerrit/server/notedb/ChangeUpdate.java

Closing a change, merged or abandoned, removes every "your turn" mark in the same update and writes the reason. On purpose it adds the owner again when a new comment arrives on a closed change, so it does not show the second check.

### prow [[prow]]

- url: https://github.com/kubernetes-sigs/prow/tree/901165669b4c1d65da9e7a3ab116d8ce96b0d716
- stack: Go, Prow
- look_at: cmd/external-plugins/needs-rebase/plugin/plugin.go

A mark that follows its condition: the label is set while a change conflicts with its target and is removed, together with the bot's comment, when it no longer does. Changes that are not open are skipped. The repository has no tags; the url is a commit.

### stale [[stale]]

- url: https://github.com/actions/stale/tree/v11.0.0
- stack: TypeScript, GitHub Actions
- look_at: action.yml, src/classes/issues-processor.ts

The "stale" mark is removed as soon as the item is updated, and closed items are never processed, so nothing is set after a close.

### beads [[beads]]

- url: https://github.com/gastownhall/beads/tree/v1.3.4
- stack: Go, GitHub Actions
- look_at: cmd/bd/reclaim.go

Shows the third check: a claim is a lease that the worker keeps alive with a sign of life, and one command returns to the queue the items whose holder has stopped.

# A question to a person states the options, a recommendation and where to answer [[question_states_options_and_recommendation: Practice]]

- theme: [[#waiting_person]]
- differs_from: [[#person_only_stop_is_in_their_list]]

## Statement [[statement: text]]

A question to a person states the options, a recommendation and where to answer.

## Why [[why: text]]

A question in the asker's own terms and with no options makes the person do the analysis again or ask back, and every round costs hours. A report that mixes what reviewers said, what the person decided and what the agent added by itself gets things approved that nobody chose.

## Needed when [[needed_when: text]]

Agents report to a person and ask for decisions.

## Differs [[differs: text]]

`person_only_stop_is_in_their_list` is that the stop reaches the person. This practice is the form of what reaches them.

## Checks [[checks]]

### Shape of a question [[shape_of_question: text]]

A question states what was found, the options, a recommendation and where to answer.

### Sources kept apart [[sources_kept_apart: text]]

A report keeps apart what reviewers said, what the person decided and what the agent added itself.

## Example [[example: text]]

How it works when it is good:

1. A fixed shape. Every question has the same parts in the same order: found, problem, options, recommendation, where to answer.
2. Found and problem. What the agent saw and why it cannot go on, in the person's words and not in the names of the agent's own parts, with a pointer to the place.
3. Options. Two to four, each with its consequence in one line: what it costs and what it rules out.
4. Recommendation. One option, with the reason. Where a default exists, the question also says what happens if no answer comes.
5. Where to answer. The item, and the form of the answer, for example "reply A or B".
6. One decision per question. Several questions are numbered, so the person can answer "1A, 2B" in one line.
7. A report names its sources. Three parts under three headings: what the reviewers said, what the person decided, and "added by me", which lists everything the agent put in on its own.
8. The shape is tuned. Replies that ask for the question again, shorter or in other words, are counted, and when they repeat, the shape or the wording is changed.

## How to check [[how_to_check: text]]

Count replies that ask for the question again, shorter or in other words. Read reports for a line that marks the agent's own additions.

## Propose [[propose: text]]

A fixed shape: found, problem, options, recommendation, where to answer, plus an "added by me" line.

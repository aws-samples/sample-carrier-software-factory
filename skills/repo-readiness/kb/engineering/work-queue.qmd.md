# A step that depends on another waits until the step it needs is closed [[dependent_step_waits_for_its_needs: Practice]]

- theme: [[#work_queue]]
- goes_with: [[#default_branch_correct_after_each_step]]
- differs_from: [[#fix_on_side_branch_is_marked]]

## Statement [[statement: text]]

A step that depends on another step cannot be taken while the step it needs is open.

## Why [[why: text]]

When all the steps of a plan are created at once, a queue offers them all at once. An agent takes a later step before the earlier one is merged and builds on code that is not there. Or a person holds the steps back by hand, closes and reopens them, and the order lives only in that person's head.

## Needed when [[needed_when: text]]

A plan is cut into ordered step items that are created at once, and agents pick items from a queue. A repository where a person hands out each step does not need this practice.

## Checks [[checks]]

### Cannot be taken early [[cannot_be_taken_early: text]]

A step item cannot be taken by an agent while an item it depends on is open.

### Released by itself [[released_by_itself: text]]

A step becomes available by itself when the items it needs are merged.

### Closes on the default branch [[closes_on_default_branch: text]]

A step item closes when its work reaches the default branch.

## Example [[example: text]]

How it works when it is good:

1. The order is data. Each step item carries a field that lists the items it needs, by identifier, not in words inside the text. A need that has no item gets an item first.
2. Created together, not offered together. The steps of a plan are created in one go. A step with an open need is not ready, and nothing has to be closed or hidden to keep it back.
3. One definition of ready. The queue shows an agent only items that are open, unclaimed and whose needs are all closed. A claim goes through the same rule: a claim on a step that is not ready is refused, and the refusal names the open needs.
4. Release by rule. Ready is computed on every read, not stored. When the last need closes, the step is ready on the next read and nobody releases it by hand.
5. What closed means. A step item closes when its change reaches the default branch: not when it merges into a side branch, and not when someone says it is done. So "the need is closed" means "the code is there".
6. No circles. Creating the list is refused when two steps need each other, directly or through others.
7. A hand release leaves a trace. Where a person still lets a step through by hand, the note on the step names the merged change that satisfied the need.
8. The sweep. From time to time a query lists claims that were made while a need was open. The expected answer is none.

## How to check [[how_to_check: text]]

Find where the order of steps is stored and who releases, reopens or closes step items. Look in the history for a step claimed before the step it needs was merged, and for releases made by hand. In a disposable copy only: create two dependent step items and see whether an agent takes the second first.

## Propose [[propose: text]]

Each step carries a machine-read list of the items it needs. Agents and any intake step skip a step whose needs are open, and steps are released by rule. Until that exists, keep the mark by which agents pick an item off a step and add it with a note that names the merged change. File an item for every named need.

## Recommended [[recommended: text]]

Guard the finish as well as the start: an item cannot be closed, and its change cannot be merged, while an item it needs is open.

Test the need, not only its state. A change that needs another is queued behind it and tested on top of it.

## References [[references: [Reference]]]

### beads [[beads]]

- url: https://github.com/gastownhall/beads/tree/v1.3.4
- stack: Go, GitHub Actions
- look_at: cmd/bd/ready.go, internal/storage/sqlbuild/ready.go, internal/storage/issueops/close.go

An issue tracker made for agents. The query for ready work returns only open items with no open blocker, a claim is taken from that set, and closing a blocker makes its dependents ready with no further step. It does not tie the close of an item to a merge into the default branch.

### gitea [[gitea]]

- url: https://github.com/go-gitea/gitea/tree/v1.27.3
- stack: Go, GitHub Actions
- look_at: models/issues/dependency.go, services/pull/check.go, services/issue/commit.go

A code host. An issue cannot be closed and a change cannot be merged while an issue it depends on is open, and a closing word in a commit closes the issue only when the commit is on the default branch. It guards the finish, not the start: nothing stops someone from taking the item.

### zuul [[zuul]]

- url: https://opendev.org/zuul/zuul/src/tag/14.3.0
- stack: Python, Zuul CI
- look_at: zuul/manager/dependent.py

For changes, not for tracker items: a change that names another as needed is not queued for merge until the needed one is merged or queued ahead of it, and it passes by itself once that is so.

# Each item and each change has one acting agent at a time [[one_acting_agent_per_item: Practice]]

- theme: [[#work_queue]]
- differs_from: [[#state_mark_only_while_true]], [[#own_working_copy_per_worker]], [[#factory_state_copy_reconciled_with_code_host]], [[#factory:first_turn_after_long_stop_rechecks]]

## Statement [[statement: text]]

Each issue and each change has one acting agent at a time.

## Why [[why: text]]

Two agents on one item cost twice and give two answers that disagree. An approval or a report made from a stale read describes a state that no longer exists. A closed item gets built again, and a change is opened to close what is already closed.

## Needed when [[needed_when: text]]

Several agents, or several programs that hand work to agents, act on the same items, and people re-plan items while agents pick work.

## Differs [[differs: text]]

`state_mark_only_while_true` is about a mark that outlived its condition. This practice is about who acts on an item, and in what order an agent reads and writes.

`factory_state_copy_reconciled_with_code_host` is about the tooling's own copy of the code host's state and how it is kept true. This practice is about the rule for the agent: one acts on an item at a time, on a state read fresh.

`first_turn_after_long_stop_rechecks` is about the first turn after days of standing still, which reads all of a crew's open work again. This practice is about one acting agent per item and the fresh read before each action.

`own_working_copy_per_worker` is about working copies on one machine, one per worker. This practice is about one acting agent per item in the tracker.

## Checks [[checks]]

### One at a time [[one_at_a_time: text]]

Each issue and each change has one acting agent at a time.

### Claim first, read fresh [[claim_first: text]]

The claim is the agent's first action, and it is made on a state read fresh from the tracker.

### Earlier claim wins [[earlier_claim_wins: text]]

When two claims meet, the earlier one stands and the later agent withdraws.

### Closed is not built [[closed_not_built: text]]

A closed issue is not built.

### Fresh read before acting [[fresh_read_before_acting: text]]

An agent re-reads the live state right before it approves, merges or reports.

### One sorter [[one_sorter: text]]

Where a program sorts new items, only one copy of it acts on a repository at a time.

### Re-reads on each wake [[rereads_on_wake: text]]

An agent re-reads the item's text and comments on each wake.

## Example [[example: text]]

How it works when it is good:

1. The claim is a write on the item. It sits in the tracker, where every other agent reads it: the assignee or a claim mark, with who and when. A note in an agent's own memory is not a claim.
2. The order of the first moves. The agent reads the item fresh from the tracker, not from a list it was handed earlier. If the item is open and unclaimed it claims it, reads the item again, and only then reads code.
3. The earlier claim wins. The second read shows whose claim came first. The later agent removes its claim, says so in one line and takes other work. Where the tracker can "assign only if unassigned" in one call, that call is the claim and decides by itself.
4. A closed item stops the agent. If the fresh read shows the item closed, nothing is built and no change is opened for it.
5. A fresh read before every outward act. Right before it approves, merges or reports, the agent reads the live state of the item and of the change (open or closed, the head, the approvals) and acts on that. The note that says "done" is posted after the act is confirmed, not before.
6. Every wake starts with the item. People widen and change an item after the claim, so on each wake the agent reads the text and the comments again before it goes on.
7. One sorter per repository. Sorting of new items is done by one instance. A second instance started for the same repository finds the first one's lock and stops. The programs that hand work to agents keep a written split of who owns what.
8. The claim ends in the open. It is removed on merge, on close, or when the agent hands the item back with a note that says what is done and what is left.

## How to check [[how_to_check: text]]

Look for issues with two analyses, two claims or two approvals in the same minute, and for changes that close an issue that was already closed. Compare the last status reports with the state of the code host at that time. For the two re-reads, read the agents' brief for the order, and the transcripts of agent runs for a read of the item right before the act.

## Propose [[propose: text]]

Put the order in the agent's brief: fresh read, claim, re-read, then read code. Keep a written split of ownership between the programs that hand work to agents. Post the audit note only after the action is confirmed.

## Recommended [[recommended: text]]

Make the claim one conditional write: "assign to me only if nobody holds it". The store then decides which claim came first, and the second claimer is told who holds the item.

Name the reviewed head in the merge call, and let the code host refuse a merge whose head has moved. Where the host can make that parameter mandatory, switch it on. A re-read by the agent can still be skipped; a refusal by the host cannot.

## References [[references: [Reference]]]

### beads [[beads]]

- url: https://github.com/gastownhall/beads/tree/v1.3.4
- stack: Go, GitHub Actions
- look_at: internal/storage/issueops/claim.go, cmd/bd/reclaim.go

The claim is one conditional write that succeeds only when the item is open and not held. The second claimer gets an error that names the holder, and a closed item cannot be claimed. It does not show the fresh read before acting, the single sorter or the re-read on each wake.

### prow [[prow]]

- url: https://github.com/kubernetes-sigs/prow/tree/901165669b4c1d65da9e7a3ab116d8ce96b0d716
- stack: Go, Prow
- look_at: pkg/tide/github.go, pkg/tide/tide.go, cmd/prow-controller-manager/main.go

The merge bot names the head commit it tested in the merge call; the merge is refused when the change has moved, and results for another head are ignored. The job controller of the same project, not the merge bot, runs under leader election, so one instance of it acts at a time. The repository has no tags; the url is a commit.

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby, GitLab CI
- look_at: lib/api/helpers.rb, lib/api/merge_requests.rb

The merge call of the code host takes the reviewed head and answers with a conflict when the head has moved; a setting of the group makes the parameter mandatory. Shows the fresh read before a merge only.

# An issue fixed on a side branch is marked and left out of the queue [[fix_on_side_branch_is_marked: Practice]]

- theme: [[#work_queue]]
- differs_from: [[#dependent_step_waits_for_its_needs]]

## Statement [[statement: text]]

An issue whose fix merged into a branch other than the default one is marked and left out of the work queue.

## Why [[why: text]]

The tracker closes an issue only when its fix reaches the default branch. Until then an issue fixed on a long-lived branch looks like open work. The queue offers it again, an agent investigates it and finds it done, and that costs a turn every time. A person who reads the list of open issues takes it for work that nobody did.

## Needed when [[needed_when: text]]

The tracker closes an issue only on a merge into the default branch, changes also merge into long-lived branches, and agents pick open issues from a queue. A repository where every change merges straight into the default branch does not need this practice.

## Differs [[differs: text]]

`dependent_step_waits_for_its_needs` closes a step item when the work reaches the default branch. This practice covers the time before that.

## Checks [[checks]]

### Marked and linked [[marked_and_linked: text]]

An issue whose fix merged into a branch other than the default one carries a mark and a link to that change.

### Skipped by the queue [[skipped_by_queue: text]]

Agents skip marked issues.

## Example [[example: text]]

How it works when it is good:

1. One mark, one meaning. The tracker has one mark that says "fixed on a branch, not yet on the default branch". It is used for nothing else.
2. The merge sets it. When a change that names an issue merges into a branch other than the default one, the automation puts the mark on the issue and adds a note with a link to the change and the name of the branch.
3. The queue leaves it out. The definition of ready work excludes marked issues, so no agent is offered one and none is investigated again.
4. The mark is not a close. The issue stays open, and anyone who reads it sees that the fix exists and where it is.
5. The default branch ends it. When the branch reaches the default branch, the issue closes by the usual rule and the mark is removed in the same act.
6. An abandoned branch gives the issue back. If the branch is dropped, the mark is removed with a note, and the issue returns to the queue.
7. The sweep. A periodic job lists open issues whose linked change merged into another branch and that carry no mark, and marked issues whose branch no longer exists. Both lists are expected to be empty.

## How to check [[how_to_check: text]]

Find open issues whose linked change merged into a branch other than the default one. Count how often agents assessed them again.

## Propose [[propose: text]]

Mark such issues and link the change; the queue skips them.

## Recommended [[recommended: text]]

Give the mark a state for each branch: wanted there, in flight, merged, needs a person. A reader then sees where the fix is and whether someone still has to act, not only that it landed somewhere else.

## References [[references: [Reference]]]

### semantic-release github plugin [[semantic_release_github]]

- url: https://github.com/semantic-release/github/tree/v12.0.11
- stack: JavaScript, GitHub Actions
- look_at: lib/resolve-config.js, lib/success.js

When a fix is released from a branch other than the default one, the issue gets a label that names that channel and a comment with a link to the release. The mark is put at release, not at merge, and nothing here shows a queue that skips it.

### trop [[trop]]

- url: https://github.com/electron/trop/tree/450c9687627676e02eb2e280167be0e8f074ccbf
- stack: TypeScript, a bot on the code host
- look_at: src/enums.ts, src/operations/update-manual-backport.ts

For changes, and in the other direction: the original change carries one label per side branch that says whether the fix is in flight there or merged, and a comment that links the side-branch change. It marks changes, not issues, and shows no queue. The repository has no tags; the url is a commit.

# A parent item closes when all its children are closed [[parent_closes_with_children: Practice]]

- theme: [[#work_queue]]
- goes_with: [[#close_states_a_reason]]

## Statement [[statement: text]]

A parent item closes when all its children are closed.

## Why [[why: text]]

An open parent whose work is all done is noise in the list of open work. It is sorted, investigated and reported again, and each time the verdict is "already done". Or something the children did not cover hides in it and is lost on the day someone closes it.

## Needed when [[needed_when: text]]

Work is split into child items under a parent, and open items are sorted and investigated again.

## Checks [[checks]]

### No finished parent is open [[no_finished_parent_open: text]]

No parent is open whose children are all closed and whose goal is met.

### Leftover moved first [[leftover_moved_first: text]]

What is left over is moved to a new item before the parent closes.

## Example [[example: text]]

How it works when it is good:

1. Parent and child are data. The tracker holds the link between a parent and each child, so "all children closed" is a query and not a reading of the text.
2. The parent states a goal. Its text says in one or two lines what is true when the work is done, so that someone can tell whether the children together reached it.
3. The last child starts it. When a child closes, a job looks at the parent. If other children are open, nothing happens.
4. The proposal. If all are closed, the job posts on the parent a proposal to close: each child with the change that closed it, and the goal next to what was delivered.
5. The leftover. Anything in the parent's text that no child covered goes into a new item, linked from the parent, before the close. The parent is not kept open to remember it.
6. The close. If the goal can be checked by a command, the job closes the parent itself. Otherwise a person closes it from the proposal with one action. The closing note names the children and the follow-up item.
7. The sweep. A periodic query lists open parents whose children are all closed. A proposal that has waited longer than a set time is raised again.

## How to check [[how_to_check: text]]

List open parents whose children are all closed.

## Propose [[propose: text]]

A periodic sweep that proposes the close together with its evidence.

## Recommended [[recommended: text]]

Hold the rule from both sides. A parent cannot be closed while a child is open, and a closed parent opens again by itself when a child is reopened or an open child is added.

## References [[references: [Reference]]]

### beads [[beads]]

- url: https://github.com/gastownhall/beads/tree/v1.3.4
- stack: Go, GitHub Actions
- look_at: cmd/bd/epic.go, internal/storage/issueops/epic_closure.go

One command lists every open parent whose children are all closed, and another closes them, with a dry run and a written reason. It looks at the state of the children only: not at the goal, and not at work left over.

### taiga-back [[taiga_back]]

- url: https://github.com/taigaio/taiga-back/tree/6.10.2
- stack: Python, GitHub Actions
- look_at: taiga/projects/userstories/services.py, taiga/projects/tasks/signals.py

A project tracker. On every save of a child task the parent story is worked out again: closed when all its tasks are closed, open again when one is reopened. Neither the goal nor leftover work is looked at.

# Every closed item says why it closed and where the work went [[close_states_a_reason: Practice]]

- theme: [[#work_queue]]
- goes_with: [[#parent_closes_with_children]]

## Statement [[statement: text]]

Every closed tracker item says why it closed and where the work went.

## Why [[why: text]]

A silent close can mean done, dropped, folded into another item, or a mistake. Whoever builds the next step takes it for done, and learns in review that the work it stands on was never made.

## Needed when [[needed_when: text]]

The tracker holds items that later work depends on: steps of a plan, or items that other items name as something they need.

## Checks [[checks]]

### Reason on every close [[reason_on_every_close: text]]

Every closed item has a comment or a linked change that says why it closed and where the work went.

## Example [[example: text]]

How it works when it is good:

1. A short list of reasons. Done, with the change that did it. Duplicate, with the item it repeats. Folded, with the item or change that took the work over. Not planned, with one sentence of why. Cannot be reproduced.
2. Closing and saying why are one act. The way an item is closed asks for the reason. A merge that closes an item by reference counts: the linked change is the reason.
3. Where the work went. For "folded" and "duplicate" the note names the target, and the target gets a line that points back.
4. A silent close does not stand. A job reads each close event. A close with no reason and no linked change is reopened or flagged, and the one who closed it is asked.
5. The dependents are told. When the reason is anything other than "done", every item that needs the closed one gets a note, because its premise has changed.
6. A step of a plan is the strict case. A step closed in silence is always reopened: the next step would be built on it.
7. The sweep. A periodic query lists items closed with no comment and no linked change. The expected answer is none.

## How to check [[how_to_check: text]]

List items closed with no comment and no linked change. All of this is read from the tracker on the code host; nothing in the tree shows it.

## Propose [[propose: text]]

Require a reason on close. Reopen plan steps that were closed in silence.

## Recommended [[recommended: text]]

Hold the reason to a minimum of quality: not the default word, and long enough to say what was done.

## References [[references: [Reference]]]

### beads [[beads]]

- url: https://github.com/gastownhall/beads/tree/v1.3.4
- stack: Go, GitHub Actions
- look_at: cmd/bd/close.go, internal/validation/template.go

With one setting on, an item cannot be closed with an empty or default reason, and the reason is stored with the change of status. The setting is off by default, and the reason is free text, not a link to a change.

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby, GitLab CI
- look_at: app/services/issues/close_service.rb, app/services/system_notes/issuables_service.rb

When a commit or a change closes an issue, the close event records that source as "closed via". A close made by hand needs no reason.

### stale [[stale]]

- url: https://github.com/actions/stale/tree/v11.0.0
- stack: TypeScript, GitHub Actions
- look_at: action.yml, src/classes/issues-processor.ts

A bot that closes items writes why: a structured close reason, and a comment when one is configured. The comment is optional, and there is no link to a change.

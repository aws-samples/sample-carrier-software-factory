# The tiers a person had to correct are counted and stay under a written limit [[tier_corrections_measured: Practice]]

- theme: [[#tiers_triage]]
- goes_with: [[#triage_comment_before_tier_label]], [[#lowest_tier_merges_without_person]]

## Statement [[statement: text]]

The count of tiers a person had to correct after triage is measured and stays under a written limit.

## Why [[why: text]]

A wrong tier is paid for twice. Too high, and a plain bug waits for a design nobody needs. Too low, and risky work merges with nobody looking. When nobody counts the corrections, the tier rules never improve, and the person goes on sorting by hand what the triager was meant to sort.

## Needed when [[needed_when: text]]

The triager sets the tier that decides whether work starts at once or waits for a design or a person, and a person may change a tier after triage.

## Checks [[checks]]

### Corrections are counted [[corrections_counted: text]]

The count of tiers a person changed after triage is measured, and a written limit for it exists. A factory in its first days, with no corrections to count yet, does not need the limit yet.

### Plain work stays out of the design tier [[plain_work_not_design: text]]

A plain bug, or a set of independent one-line choices, does not go to a tier that requires a design.

### Exactly one tier [[exactly_one_tier: text]]

Every issue has exactly one tier before work starts.

### Triage runs again [[triage_runs_again: text]]

Triage runs again when a tier is removed or the tier rules change.

### No tier is never the merging tier [[no_tier_not_merging: text]]

An issue with no tier never counts as a tier that merges with no person.

### Corrections become examples [[corrections_become_examples: text]]

Each tier a person corrected becomes an example in the tier rules.

### Tier is copied to the change [[tier_copied: text]]

A change's tier is copied from its issue by the factory, not typed.

### Rule changes are replayed [[rule_changes_replayed: text]]

A change of tier rules is replayed on the issues a person tiered by hand before it merges.

## Example [[example: text]]

How it works when it is good:

1. The tiers are written rules. Each tier has a text that says what belongs in it, with examples of issues that do and do not. The triager reads that text and nothing else.
2. One tier per issue. The tier is a mark on the issue of which only one can be set at a time. Setting a new one removes the old one. A crew may claim an issue only after it has its tier.
3. An issue with no tier waits. In the settings, "no tier" is its own state that starts no work and merges nothing. It never falls back to a tier that merges alone.
4. A person may correct. When the person disagrees with a tier, they change the mark. The history of the mark records who changed it and when, so a correction by a person can be told from a move by the triager.
5. Corrections are counted. On a schedule, the factory counts the tiers a person changed after triage, per week, and compares the count with the written limit. Above the limit, it opens one issue: "the tier rules need work".
6. A correction becomes an example. Each corrected issue is added to the tier text as an example, with the tier the person chose and one line of why.
7. A rule change is replayed first. Before a change of the tier texts merges, the new texts are run over the issues a person tiered by hand, and the change says how many came out as the person set them. A rule that disagrees with the person on those issues is not merged.
8. Triage again on purpose. When a tier is removed from an issue, or the rules change, the triager sorts the affected open issues again. The change that a crew opens takes its tier from the issue, so the two cannot differ.

## How to check [[how_to_check: text]]

Count the tiers a person changed in the history of the tier mark, and the wait between triage and the change. Read the issues waiting for a design and count the choices one sentence would answer. After a merge of tier rules, list open issues whose tier is older than the merge. Read the settings for what an issue with no tier counts as. In a disposable copy only: remove the tier from a test issue and wait for triage.

## Propose [[propose: text]]

Rewrite the tier texts from the person's corrections and replay them on the corrected issues. A "triage again" mark that only a person can set. Independent small choices are listed as questions the crew asks on the issue. Make the tier marks exclusive. Let crews claim only triaged issues.

# Every merge by a person has a recorded reason why the merger did not make it [[person_merge_has_recorded_reason: Practice]]

- theme: [[#tiers_triage]]
- differs_from: [[#lowest_tier_merges_without_person]], [[#engineering:approval_only_for_paths_no_check_covers]]

## Statement [[statement: text]]

Every merge made by a person has a recorded reason why the merger did not make it.

## Why [[why: text]]

A merge by a person is the place where the factory did not do its work. Without a reason, nobody can tell a merge the rules reserve for a person from one the merger missed, could not see, or refused for a fault of its own. The person's share of merges then grows unseen, and the factory looks more independent than it is.

It matters most when a person makes more than one merge in five; the figure is a starting value.

## Needed when [[needed_when: text]]

The merger is on and a person can also merge.

## Differs [[differs: text]]

`lowest_tier_merges_without_person` is the rule that one tier needs no person. This practice counts the merges a person still made and asks why for each.

`approval_only_for_paths_no_check_covers` is about which paths are on the list that needs a person's approval. This practice is about counting the merges a person made and recording why for each.

## Checks [[checks]]

### Reason for each merge by a person [[reason_recorded: text]]

For each merge made by a person there is a record of why the merger did not merge it.

### Share per day [[share_per_day: text]]

The share of merges made by a person is counted per day.

## Example [[example: text]]

How it works when it is good:

1. The merger looks at every open change. On each pass it reads every change that targets the default branch, not only the ones it is about to merge.
2. It writes why it holds. For each change it sees and does not merge, the merger leaves one note with a reason from a short fixed list: checks not green, review blocking, needs a person's approval, out of scope, conflict. The note is replaced when the reason changes, so there is always exactly one.
3. A person merges. When a person merges a change, the merge event names the person's account, and the merger's last note on that change is the recorded reason.
4. A merge with no note is a finding. A change a person merged that carries no merger note means the merger never saw it. Those are listed on their own, because they point at a fault in the merger, not at a rule.
5. The share is a number. Every day the factory counts merges by the merger and merges by a person and shows the share, with the reasons grouped.
6. The wait is measured too. For "needs a person's approval", the time from the merger's request to the approval is recorded, so the cost of the approval rule is visible.
7. The list is reviewed when it bites. When more than half of the merges hit the same reason, the person reviews the rule behind it: either the rule is right and the cost is accepted, or the rule changes.

## How to check [[how_to_check: text]]

Split merges by who merged, per day. For each merge by a person, look for the merger's last note on that change and its reason. Measure the time from the merger's request for approval to the approval.

## Propose [[propose: text]]

Have the merger write its reason on every change it sees and does not merge. Review the list of paths that need approval when more than half of the merges hit it.

# A green change the merger will never take says that it is out of scope [[out_of_scope_change_gets_note: Practice]]

- theme: [[#tiers_triage]]
- differs_from: [[#factory_created_issues_carry_tier_and_scope]]

## Statement [[statement: text]]

A change that passed its checks and that the merger will never take carries a note that says it is out of scope, why, and what brings it in.

## Why [[why: text]]

A factory that works only on marked issues ignores everything else, and ignoring looks the same as being slow. A change outside the scope sits green for hours, its reviews are skipped without a word, and the crew that opened it reports it as ready. Nobody is told that nothing will ever happen.

## Needed when [[needed_when: text]]

The factory works only on changes that close an open issue carrying the scope mark. The scope is the set of issues the factory is allowed to work on, and the scope mark is the mark on an issue that puts it in.

## Differs [[differs: text]]

`factory_created_issues_carry_tier_and_scope` keeps the factory's own issues inside the scope from creation. This practice is what a change is told when it is outside.

## Checks [[checks]]

### The note says why and what to do [[note_says_why: text]]

The note says the change is out of scope, why, and what brings it in.

### A skipped review says so [[skipped_review_says_so: text]]

A review skipped for lack of scope says that it was skipped and why.

### Only a person brings work in [[only_person_brings_in: text]]

Only a person brings work into scope.

### Out of scope fails loudly [[fails_with_message: text]]

A change that is out of scope fails a check with a message; its reviews are not skipped in silence.

### A mark that does not count is named [[uncounted_mark_named: text]]

A scope mark that does not count because of who set it is named in the note.

### The merger's own repair item counts [[merger_repair_counts: text]]

The scope mark the merger sets on its own item for repairing a red default branch counts.

## Example [[example: text]]

How it works when it is good:

1. Scope is one rule. A change is the factory's when it says it closes an issue, the issue is open, and the issue carries the scope mark set by an account allowed to set it. The rule is written in one place that the merger, the reviews and the crews all read.
2. The rule is evaluated on every change. A first cheap check reads the change's description and the issue behind it and answers "in scope" or "out of scope" with the reason: no issue named, the issue is closed, the description mentions the issue but does not say that the change closes it, the mark is missing, the mark was set by an account that does not count.
3. Out of scope is red, not grey. When the answer is "out of scope", that check fails and its message holds the reason and the line to change. The reviews that depend on scope do not run, and each says "skipped: out of scope" instead of showing a pass.
4. The merger says it once. The merger leaves one note on the change with the same reason and what brings the change in: name an open marked issue, or ask a person to mark it.
5. A person decides. Only a person sets the scope mark. A crew that needs a follow-up files a small issue and waits for the mark; it does not mark its own work.
6. One exception is written down. The item the merger itself opens to repair a red default branch is in scope by rule, so the repair is reviewed and merged like other work.
7. After the scope changes, the checks run again. When the mark is added or the description is fixed, a new run of the checks starts, and the reviews that were skipped now run.

## How to check [[how_to_check: text]]

List green changes that mention an issue without saying that they close it, or that name a closed issue. For each, see whether the review jobs are green with no review posted, and whether a note explains it.

## Propose [[propose: text]]

One note from the merger, or a failing check, with the reason and the line to change. Crews file a small issue for a follow-up. After the scope changes, start the checks again.

# Issues the factory creates carry their tier and scope from creation [[factory_created_issues_carry_tier_and_scope: Practice]]

- theme: [[#tiers_triage]]
- differs_from: [[#out_of_scope_change_gets_note]]
- goes_with: [[#every_tier_has_a_crew]]

## Statement [[statement: text]]

Every issue the factory or its agents create carries its tier and the scope mark from the moment it is created.

## Why [[why: text]]

A design is a written plan that is merged before building. The hand-over turns it into one parent issue and one issue per step. When a design is handed over as a set of step issues, each step that lacks a tier or the scope mark is invisible to the crews. The design is approved, the steps exist, and nothing starts until a person notices and marks them by hand. A limit that the hand-over enforces and nobody wrote down refuses a finished design at the last moment.

## Needed when [[needed_when: text]]

The factory or its agents create issues, and crews take only issues that carry a tier and the scope mark.

## Differs [[differs: text]]

`out_of_scope_change_gets_note` is what a change outside the scope is told. This practice keeps the factory's own issues from being outside.

## Checks [[checks]]

### Tier and scope from creation [[marks_from_creation: text]]

Issues the factory or its agents create carry the tier and the scope mark from creation.

### Rule changes are tested on the hand-over [[rules_tested_on_handover: text]]

A change of tier rules is tested against the hand-over path before it merges.

### A parent is never a small task [[parent_not_small_task: text]]

A parent feature issue is never tiered or taken as a small task.

### Limits are in the instruction [[limits_in_instruction: text]]

Every hard limit the hand-over enforces is written in the instruction the design agent reads.

## Example [[example: text]]

How it works when it is good:

1. One hand-over command. A merged design becomes issues through one command of the factory. Nobody creates step issues by hand.
2. The marks come from the settings. The command reads the same settings the merger reads: which tier a design step gets, and what the scope mark is. It does not carry its own copy of those values.
3. Created complete. Each step issue is created with its tier and the scope mark in the same call that creates it. There is no moment at which the issue exists without them.
4. The parent waits for a person. The parent issue that holds the feature is created with the mark "waits for a person" and no tier, so no crew takes it as a task. It closes when its steps are merged.
5. Limits are known in advance. Every hard limit of the hand-over (the largest number of steps, characters a step title may hold) is written in the instruction the design agent reads, so a design that would be refused is not written.
6. A refusal has a reason. When the hand-over cannot create an issue a crew could take, it stops before it creates anything and names the reason, for example "no crew takes this tier".
7. Tier changes are tried on this path. A change of the tier settings is tested by handing over a small design in a disposable copy and reading the marks of the created parent and steps.

## How to check [[how_to_check: text]]

List open issues created by the factory that lack the scope mark. Read the marks of the last created parents and steps right after their creation. In a disposable copy only: hand over a small design after a change of tier settings, and create a parent and a step.

## Propose [[propose: text]]

Derive the tier and the scope mark from the settings the merger reads, and refuse the hand-over with a named reason. Create the parent with the "waits for a person" mark and each step with its tier in the same call.

# A change of the lowest tier merges with no person's approval [[lowest_tier_merges_without_person: Practice]]

- theme: [[#tiers_triage]]
- goes_with: [[#tier_corrections_measured]]
- differs_from: [[#person_merge_has_recorded_reason]], [[#engineering:approval_only_for_paths_no_check_covers]]

## Statement [[statement: text]]

A change of the lowest tier merges with no person's approval.

## Why [[why: text]]

When every tier needs a person's approval, the factory stops whenever the person is away: finished changes wait through the night for a click that adds nothing. The opposite fault is worse. Merging alone on a tier the triager gets wrong lets risky work in unseen. Which risk to take is the person's choice; the test on the repository's own history tells them how safe the first is.

## Needed when [[needed_when: text]]

The factory sorts work into tiers, and a merger merges changes.

## Differs [[differs: text]]

`person_merge_has_recorded_reason` counts the merges a person made and why. This practice is the rule that one tier needs no person at all.

`approval_only_for_paths_no_check_covers` is about which paths are on the list that needs a person's approval. This practice is about the one tier of change that merges with no person at all.

## Checks [[checks]]

### Lowest tier merges alone [[merges_alone: text]]

A change of the lowest tier merges with no person's approval.

### Switched on by the person's choice [[on_by_persons_choice: text]]

Merging alone is switched on for the tiers the person chose, at setup or later, after being told what each choice lets reach the default branch unread. A tier test on the repository's own history is offered as advice for that choice; nothing is switched on by default.

## Example [[example: text]]

How it works when it is good:

1. Each tier has a merge rule. The settings say for each tier whether a green, reviewed change merges alone or waits for a person. A new installation asks the person which tiers merge alone and preselects no answer; the advice is to start with every tier waiting for a person.
2. The lowest tier is narrow by its text. Its definition names what it may hold: small changes with no effect on the gates (the checks that decide whether a change may merge), on protected paths (paths that need a higher tier or a person) or on stored data. The triager must quote the line of the issue or the specification that puts the issue there.
3. The test set comes from history. A sample of the repository's closed issues is tiered by a person. Part of it is used to tune the tier texts, and part is held out and never shown during tuning.
4. The number that matters is the false lowest. The triager is run on the held-out part, and the count read is how many issues it put in the lowest tier that the person put higher. The pass mark is written down before the run.
5. Fail means advise off. When the test fails, the advice is to keep merging alone off, the errors are classed by cause, the texts are fixed, and the test is run on a fresh sample, not on the same one.
6. Pass means advise on for that tier only. When the person switches it on, the merger merges a lowest-tier change when its checks and reviews are green, with no approval. Higher tiers keep the person's approval; the top tier always does.
7. The switch is watched. Each lowest-tier merge that a person later reverts or re-tiers counts against the test, and the test is repeated when the tier texts change.

## How to check [[how_to_check: text]]

Read the tier settings for the merge rule of each tier. Count the changes that were green and waited only for approval, and for how long. Run the tier test on a fresh sample of closed issues, without writing the triager's answers to the issues, and read the count of false lowest-tier calls.

## Propose [[propose: text]]

Ask the person which tiers merge alone, with no answer preselected, and give the tier test's result as advice: off until the test passes. Class the errors by cause. Require a quote from the specification for the lowest tier. Keep a person's approval for every tier the person did not choose, and always for the tiers that start from a design.

# An edit dropped because of a protected path has a follow-up issue the same hour [[dropped_protected_edit_has_follow_up: Practice]]

- theme: [[#tiers_triage]]
- differs_from: [[#paths_mapped_to_approvals_before_change]]

## Statement [[statement: text]]

When a crew leaves an edit out of its change because the path is protected, an issue for that edit exists the same hour.

## Why [[why: text]]

A crew that narrows its change to stay in a lower tier does the right thing for the change and leaves the repository inconsistent: the code moved and the protected file still says the old thing. With no issue, the dropped edit lives only in a note on a merged change. It comes back later as a block on unrelated work.

## Needed when [[needed_when: text]]

Some paths need a higher tier or a person, and a crew may narrow its change to stay in a lower tier.

## Differs [[differs: text]]

`paths_mapped_to_approvals_before_change` is knowing the cost of a path before the change is opened. This practice is what happens to an edit that was left out.

## Checks [[checks]]

### Issue within the hour [[issue_within_hour: text]]

When a crew leaves out an edit to a protected file, an issue for that edit exists the same hour.

### The issue holds the text [[issue_holds_text: text]]

The issue carries the text the crew wanted to write.

## Example [[example: text]]

How it works when it is good:

1. Protected paths are a list. The settings name the paths that need a higher tier or a person: the gates, the rules of the factory, the texts a person signs off.
2. The crew sees the cost. While it builds, the crew learns that one of its edits touches a protected path and would lift the whole change into a higher tier.
3. The crew may split. It takes the protected edit out, so the rest can merge in its own tier. That is allowed, and it is said in the change's description: which file, which edit, why it was left out.
4. The issue is filed at once. Before it asks for review, the crew files an issue for the dropped edit. The issue holds the exact text or diff the crew wanted to write, names the change it came from, and gets the tier the protected path requires.
5. The change points at the issue. The description of the change links the follow-up, so a reviewer can see that the gap is known.
6. The merger checks the pair. A change whose notes say a part was dropped and that links no issue is held with that reason.
7. The follow-up takes the normal road. It waits for a person or a higher-tier crew as its tier says, and the inconsistency has an owner and an age from the first hour.

## How to check [[how_to_check: text]]

Look for merged changes whose notes say a part was dropped for a protected path. Check that each has a follow-up issue and when it was filed.

## Propose [[propose: text]]

Make the follow-up issue mandatory, with the text the crew wanted to write.

# The factory's own repository changes only through the factory [[factory_repository_changed_only_through_issues: Practice]]

- theme: [[#tiers_triage]]

## Statement [[statement: text]]

Every change to the factory's own repository starts as an issue that a crew implements, unless a person orders otherwise.

## Why [[why: text]]

A factory that develops itself is its own first test. Each fix made around it, by a person or by an agent outside the crews, is a case the factory did not handle and nobody recorded, and it skips the reviews and gates that every other change passes. The quick edit also teaches everyone that the road around the factory is open.

## Needed when [[needed_when: text]]

The factory develops itself: its own repository is one of the repositories it works on.

## Checks [[checks]]

### Every commit has an issue [[commit_has_issue: text]]

Every commit to the factory's repository is linked to an issue.

### An improvement becomes an issue [[improvement_is_issue: text]]

An improvement becomes an issue that a crew implements, not an edit by whoever noticed it.

### A hand merge is recorded [[hand_merge_recorded: text]]

A merge by hand records its reason and who ordered it.

## Example [[example: text]]

How it works when it is good:

1. One road in. The default branch of the factory's repository accepts changes only through the merger. The right to push or merge by hand exists for one named person and is used as an exception.
2. Noticing is not fixing. An agent or a person who sees a gap in the factory, in a chat, in a test run, while reading the code, writes an issue: what was seen, what is expected. They do not open the file.
3. The issue is triaged like any other. It gets a tier and the scope mark, and a crew takes it.
4. The crew's change names the issue. Every commit that reaches the default branch belongs to a change that closes an issue, so the history can be read as a list of issues.
5. An agent outside the crews is stopped by its instructions. The standing instruction of every agent that can reach the repository says: for the factory's own code, file an issue. Its account has no right to push there.
6. The exception is written down. When a person orders a merge by hand, for example to repair the merger itself, the merge carries a note: the reason, who ordered it, and why the factory could not do it.
7. The exceptions are counted. Commits linked to no issue and merges by hand are listed on a schedule. Each one is a question: what would have let a crew do this.

## How to check [[how_to_check: text]]

Find commits to the factory's repository that are linked to no issue. Read the notes on merges made by hand.

## Propose [[propose: text]]

File an issue instead of editing. Record the reason and who ordered it on every merge by hand.

# An issue that waits for a person's choice names the decision [[triage_names_the_decision: Practice]]

- theme: [[#tiers_triage]]
- goes_with: [[#triage_comment_before_tier_label]]
- differs_from: [[#engineering:person_only_stop_is_in_their_list]]

## Statement [[statement: text]]

Every issue that triage sends to a tier that waits for a person's choice says what the person must decide.

## Why [[why: text]]

"Needs a person" with no question is a wait with no end. The person opens the issue, has to work out for themselves what is being asked, and puts it off. The issue then waits for days on a choice that one sentence would have settled.

## Needed when [[needed_when: text]]

Triage sends issues to a tier that waits for a person's choice.

## Differs [[differs: text]]

`person_only_stop_is_in_their_list` is about the person's list of every stop that only they can clear. This practice is about what triage writes on the issue: the decision the person must make.

## Checks [[checks]]

### The comment names the decision [[decision_line: text]]

The triage comment of such an issue has a line that names what the person must decide.

### One list of waiting decisions [[one_list: text]]

Waiting decisions are listed in one place for the person.

## Example [[example: text]]

How it works when it is good:

1. The tier text asks for it. The definition of every tier that waits for a person says: the triage comment ends with the decision.
2. The decision is a question with options. The triager writes one line per decision: what must be chosen, the options it sees, and the one it would take and why. Several decisions are several lines, each answerable alone.
3. No decision, no such tier. When the triager cannot name what the person must decide, the issue does not belong in a tier that waits for a choice, and the triager sorts it again.
4. The mark and the line go together. The issue gets the tier and the mark "waits for a person" in the same pass as the comment, so the person never sees a waiting issue with no question.
5. One list. The factory shows all waiting decisions on one page: the issue, the decision line, how long it has waited. The person answers from the list without reading each issue in full.
6. The answer is a comment. The person answers on the issue in a sentence. The crew that takes the issue reads the answer as part of the task.
7. The wait is measured. The time from triage to the answer is recorded per issue, and the oldest waiting decisions are at the top of the list.

## How to check [[how_to_check: text]]

Sample triage comments in that tier for the decision line. Measure the time from triage to the answer.

## Propose [[propose: text]]

Require the decision line in the triager's instruction, and list the waiting decisions in one place.

# A triage comment with the reason comes before every tier [[triage_comment_before_tier_label: Practice]]

- theme: [[#tiers_triage]]
- goes_with: [[#tier_corrections_measured]], [[#triage_names_the_decision]]

## Statement [[statement: text]]

Before a tier is set on an issue, a triage comment states the reason for it.

## Why [[why: text]]

A tier with no reason cannot be checked. A person or a crew who doubts it has only the mark, and the triager's reasoning is in a session nobody else can read. Borderline calls are then made again each time and come out differently.

## Needed when [[needed_when: text]]

A triager sets tiers, and someone other than the triager acts on them or may change them.

## Checks [[checks]]

### Comment is older than the tier [[comment_first: text]]

Every tier on an issue has an older triage comment that states the tier, the reason and the neighbouring tiers it rejected.

### Borderline calls are in the definition [[borderline_in_definition: text]]

Borderline calls on protected paths are written in the tier definition, not only in the triager's session.

## Example [[example: text]]

How it works when it is good:

1. Two steps in a fixed order. For each issue the triager first writes a comment and then sets the tier. If the comment cannot be written, the tier is not set.
2. The comment has three parts. The tier chosen; the reason, in terms of the tier's definition and of what the issue says; and for the tier above and the tier below, one line on why not.
3. The comment stands alone. It quotes what it relies on, so a reader needs neither the triager's session nor its memory.
4. A person overturns in the open. Someone who disagrees changes the tier and says why in a reply. The pair of comments is the record of the correction.
5. A tier with no comment is flagged. On a schedule the factory lists issues whose tier has no older triage comment, for example a tier set by hand or by a script, and asks for the reason.
6. Hard calls go into the rules. When the triager decides a borderline case, such as whether a path counts as protected, it proposes a line for the tier definition in the same pass. The definition, not a session summary, is where the next triage finds it.
7. A new triager starts from the text. A fresh agent that reads only the tier definitions and the comments reaches the same tiers on the same issues.

## How to check [[how_to_check: text]]

For tiered issues, read whether the comment exists and is older than the tier. Compare the calls made on protected paths with the tier definition.

## Propose [[propose: text]]

Comment first, tier second. Flag a tier that has no comment.

# Every tier the triager can set is taken by some crew or waits on a named person [[every_tier_has_a_crew: Practice]]

- theme: [[#tiers_triage]]
- differs_from: [[#wake_message_built_from_current_state]]
- goes_with: [[#factory_created_issues_carry_tier_and_scope]]

## Statement [[statement: text]]

Every tier that triage can set is in the scope of an active crew, or its items are marked as waiting on a named person.

## Why [[why: text]]

Crews choose work by tier. A tier that no crew takes is a hole: issues fall in after triage, look sorted, and wait until a person notices and re-marks them by hand. It appears without warning when the tier rules or the crews' scopes change.

## Needed when [[needed_when: text]]

Crews choose their work by the tier and marks of an issue.

## Differs [[differs: text]]

`wake_message_built_from_current_state` refuses a crew scope that matches no work. This practice is the other side: work that matches no crew.

## Checks [[checks]]

### Every outcome has a taker [[outcome_has_taker: text]]

Each tier and mark combination triage can produce is in the scope of an active crew, or the item is marked as waiting on a named person.

### Unclaimed items are reported [[unclaimed_reported: text]]

Items triaged and unclaimed past a written age are reported.

## Example [[example: text]]

How it works when it is good:

1. Two lists exist as data. The outcomes of triage: every tier, with the marks that change who may take the item, such as "touches a gate path". And the scope of each crew: which tiers and marks it takes and which it skips.
2. The two are compared by code. A check joins the lists and names every outcome that no active crew takes.
3. The check runs where the lists change. It runs when a crew's scope is saved, when a crew is stopped or removed, and in the checks of any change to the tier rules. A change that opens a hole fails with the name of the outcome.
4. A hole is closed in one of two ways. A crew's scope is widened to take the outcome, or the outcome is routed to a person: the triager marks such items "waits for" that person and says so in its comment.
5. Triage does not sort into a hole. When the triager is about to set an outcome nobody takes, it sets the waiting mark and names the reason instead of leaving the item to sit.
6. Age is watched. On a schedule the factory lists items that are triaged, unclaimed and older than the written age, with their tier and marks.
7. The list reaches the person. The report goes where the person looks for stops, and the same hole appearing twice becomes an issue about the scopes.

## How to check [[how_to_check: text]]

Map the tiers to the crews' scopes. List the open triaged items with no claim, and their age.

## Propose [[propose: text]]

Add the tier to a crew's scope, or route it to a person with a comment.

# Before a change is opened, its paths are mapped to the approvals they need [[paths_mapped_to_approvals_before_change: Practice]]

- theme: [[#tiers_triage]]
- differs_from: [[#dropped_protected_edit_has_follow_up]]

## Statement [[statement: text]]

Before a change is opened, its paths are mapped to the tier and the approval they need.

## Why [[why: text]]

A crew that learns the cost of a path after its change is green has already paid for the build, the checks and the reviews. The change is then held or refused, and the crew cuts it apart and goes round again. A design step that needs an edit crews may not make stalls halfway, when someone could have been assigned to it at the start.

## Needed when [[needed_when: text]]

The merger holds or refuses a green change because of the paths it touches: gate paths, design texts, top-tier paths.

## Differs [[differs: text]]

`dropped_protected_edit_has_follow_up` is the follow-up for an edit that was left out. This practice is knowing the cost before the change is opened.

## Checks [[checks]]

### The crew knows before it opens [[known_before_open: text]]

A crew knows which tier and approval its changed paths need before it opens the change.

### Gate work is assigned before the step is built [[gate_work_assigned: text]]

A design step that needs a gate change crews may not make is assigned to someone who may make it before the step is built.

## Example [[example: text]]

How it works when it is good:

1. One table. The settings hold one table from path patterns to what they require: a tier, a person's approval, a design. The merger decides from this table.
2. The same table answers a question. The factory has a command that takes a set of changed paths and returns what the merger would require for them. It reads the same table, so the answer and the merger's later decision cannot differ.
3. The crew asks before it pushes. The crew's instruction says: run the command on your diff before you open the change. The answer goes into the change's description.
4. The crew acts on the answer. When the paths need more than the issue's tier allows, the crew splits the change, files the follow-up, or stops and asks. It does this before any check or review has run.
5. The designer asks too. Each step of a design has a field "gate impact": which protected paths the step will touch. The designer fills it by running the same command on the files the step names.
6. Gate work has an owner from the start. A step with a gate impact that crews may not make is assigned at hand-over to a person or to a crew with that right, and it is ordered before the steps that depend on it.
7. Late holds are counted. The merger counts the changes it held or refused for a path reason after they were green. Each one is a case where the question was not asked.

## How to check [[how_to_check: text]]

Count the changes held or refused for a path reason after they were green.

## Propose [[propose: text]]

A command that maps a diff to the approvals it needs, run before the push. A "gate impact" field in design steps.

# Work one crew can build in one change is one design step [[one_change_is_one_design_step: Practice]]

- theme: [[#tiers_triage]]
- goes_with: [[#step_issues_follow_design_changes]]

## Statement [[statement: text]]

Work that one crew can build in one change is one design step.

## Why [[why: text]]

Each step costs a change, a run of the checks and a round of reviews. A design cut into steps for the look of it multiplies that cost and adds waiting between steps that cannot merge alone anyway. Small work routed to the design tier pays for a design it does not need.

## Needed when [[needed_when: text]]

Designs are split into steps, and each step is built as its own change.

## Checks [[checks]]

### Every step merges alone [[step_merges_alone: text]]

A design has no step that cannot be built and merged apart from its neighbour.

### Small follow-ups skip the design tier [[small_skips_design: text]]

A small follow-up does not go to the tier that requires a design.

## Example [[example: text]]

How it works when it is good:

1. One step is the default. The designer's instruction says: a design has one step unless there is a reason to split.
2. A split has a written reason. For each boundary between steps the design says why it is there: the parts can be released apart, they need different approvals, or one is too large for a single review. "It reads better" is not a reason.
3. Each step stands alone. A step is a change that passes the checks and can merge with the later steps absent. Two steps that only work together are one step.
4. Tests travel with their code. A step holds the code and its tests. There is no step that is only the tests of another step.
5. The reviewer of the design counts. The review of a design compares the number of steps with the expected size of the work and asks about every split with no reason.
6. Small work does not get a design. The tier rules send a small follow-up or a plain fix to a tier that starts at once. The design tier is for work where a choice has to be written down before building.
7. The ratio is looked at afterwards. For the last designs, the number of steps is set against the size of the merged diffs. Many steps for a few lines is a finding for the designer's instruction.

## How to check [[how_to_check: text]]

Compare the number of steps of the last designs with the size of their diffs.

## Propose [[propose: text]]

One step by default; the designer writes why each split exists.

# When a design changes after hand-over, its step issues change in the same pass [[step_issues_follow_design_changes: Practice]]

- theme: [[#tiers_triage]]
- goes_with: [[#one_change_is_one_design_step]]

## Statement [[statement: text]]

When a design changes after hand-over, its step issues change in the same pass.

## Why [[why: text]]

Crews build from the step issue. When the design is corrected and the issues are not, a crew builds what the design no longer says, or an automation refuses a step because its text describes something that was cancelled, and every step behind it waits. A second copy of the order, kept in the instruction of a loop, goes stale the same way.

## Needed when [[needed_when: text]]

A design is handed over as step issues and can be changed after the hand-over.

## Checks [[checks]]

### Issue text equals the design [[text_equals_design: text]]

The text of each step issue equals the step in the design.

### Order is read from the design [[order_from_design: text]]

An automation that releases steps reads the order from the design.

## Example [[example: text]]

How it works when it is good:

1. The design is the source. Steps, their texts and their order live in the design document on the default branch. A step issue is a rendering of one step.
2. Each issue knows its step. The body of a step issue is generated from the design and names the design and the step it renders.
3. A design merge regenerates. When a change to the design merges, the factory renders every step again and compares it with its issue. Where they differ, it rewrites the issue body and leaves a comment that says what changed.
4. Steps can appear and disappear. A step added to the design gets a new issue with its tier and marks. A step removed from the design has its issue closed with a comment that names the design change.
5. Work in progress is told. When the step that changed is already claimed, the crew that holds it is woken with the difference, so it does not finish the old text.
6. The order has one home. The automation that releases the next step reads the order and the dependencies from the design each time it runs. Its own instruction holds no list of steps.
7. Drift is checked. On a schedule the factory compares each open step issue with the design and reports any that differ, for the case where someone edited an issue by hand.

## How to check [[how_to_check: text]]

Compare each step's text in the design with the body of its issue, and the design's order with the instruction of whatever releases the steps.

## Propose [[propose: text]]

Generate the step issue bodies again from the design on each design merge.

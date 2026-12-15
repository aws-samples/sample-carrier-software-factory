# A path needs a person's approval only while no required automatic check covers it [[approval_only_for_paths_no_check_covers: Practice]]

- theme: [[#merging]]
- goes_with: [[#every_test_suite_blocks_in_ci]]
- differs_from: [[#factory:person_merge_has_recorded_reason]], [[#factory:lowest_tier_merges_without_person]]

## Statement [[statement: text]]

A path is on the list that needs a person's approval only while no required automatic check covers it. Each listed path names the condition under which it leaves the list. The gates themselves stay on it.

## Why [[why: text]]

A list of paths that need a person grows by caution and shrinks by nobody. A directory of shipped code gets on it because its tests did not run in the pipeline; the tests are added and the path stays, so every change there still waits hours for a click on something the checks already proved. The person approves without reading, which is worse than no approval, and the changes that do need their eyes arrive in the same queue.

## Needed when [[needed_when: text]]

Every change under listed paths is held for a person, by an automatic merger or by the code host's own rule. A new repository where a person reads every change anyway does not need this practice yet.

## Differs [[differs: text]]

`lowest_tier_merges_without_person` is about the one tier of change that merges with no person at all. This practice is about which paths are on the list that needs a person's approval.

`person_merge_has_recorded_reason` is about counting the merges a person made and recording why for each. This practice is about which paths are on the list that needs a person's approval.

## Checks [[checks]]

### Listed paths have no required check [[listed_paths_uncovered: text]]

Each path on the approval list is covered by no required automatic check.

### The gates stay on the list [[gates_stay_listed: text]]

The gates themselves stay on the list.

### A tested directory of shipped code is not listed [[tested_tree_not_listed: text]]

A directory of shipped code that the pipeline tests is not on the list.

### Each path names its condition for removal [[removal_condition_named: text]]

Each listed path names the condition for its removal.

## Example [[example: text]]

How it works when it is good:

1. The list. The repository has one list of paths whose changes wait for a person's approval. It lives in a file on a path that is itself on the list.
2. Why a path is on it. Each entry has two parts next to the path: the reason (what could go wrong that no check would catch) and the condition for removal (for example "until the tests of this tree run as a required job").
3. What always stays. The gates stay on the list with no condition for removal: the pipeline definition, the merge rules, the list itself, the reviewer's rules, anything that handles credentials. A check cannot be the only guard of the thing that defines the checks.
4. What does not belong. A directory of shipped code whose tests run in the pipeline as a required job is not on the list. Its changes merge on green.
5. Adding a path. A path is added in a change that also states its condition for removal. An entry without one is refused by a check of the file.
6. Removing a path. When the condition is met (the suites were added and are required), the path is taken off in a separate change that a person approves. The change that adds the suites does not also remove the path.
7. What the person sees. A change held for approval says which path caused the hold. The person knows why they are asked, and approvals are few enough to be read.
8. The count. Each week: merges held for approval against all merges, per path, with the wait. A path that holds many changes whose checks were all green is the next candidate for a required check.

## How to check [[how_to_check: text]]

Count the merges held with "needs a person's approval" against all merges. For each, name the path that caused it and the wait. See whether all checks were already green. The list of paths is in the tree, which checks are required is in the code host's settings, and the held merges with their waits are in the run history.

## Propose [[propose: text]]

Name the condition for removal when a path is added. Add the missing suites as required checks, then take the path off the list in a separate approved change.

## Recommended [[recommended: text]]

A rule that asks for a person on a path cannot be overridden by a sub-project or a nested configuration.

The file with the list keeps a short record of what was taken off it and by which change, so that the list is seen to shrink.

## References [[references: [Reference]]]

### gerrit [[gerrit]]

- url: https://gerrit.googlesource.com/gerrit
- stack: Java, Gerrit submit requirements with its own pipeline votes
- look_at: project.config on the branch refs/meta/config

An extra approval by a person applies only to a few dependency paths, while the machine votes are separate requirements with their own file scopes. Does not show a condition for removal per path, and the configuration branch is guarded by access rights instead of being on the list.

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby and JavaScript, GitLab CI with code owner sections
- look_at: .gitlab/CODEOWNERS

Required sections stand next to optional ones, some paths are explicitly excluded from required approval, and the head of the file says that the fallback list should be reduced over time and records what was removed. It does not tie a path to the absence of a required check, and the section for the pipeline definition is optional.

# An approval or an override counts only for the head it was given on [[approval_counts_only_for_its_head: Practice]]

- theme: [[#merging]]
- goes_with: [[#one_push_per_review_round]]
- differs_from: [[#branch_stays_close_to_target]], [[#approval_bound_to_exact_content]], [[#one_push_per_review_round]]

## Statement [[statement: text]]

An approval or an override counts only for the head it was given on, and a withdrawn approval counts as none. An update that only brings the change up to date with its target does not cost the person a second approval unseen.

## Why [[why: text]]

An approval that survives new commits approves code the person never saw. An approval that dies on every update, including the one the merger itself made to bring the branch up to date, sends a change the person already approved back to the queue with no notice: it is refused, waits, and is approved again for nothing new. A withdrawn approval that still reads as approved lets through exactly what the person took back.

## Needed when [[needed_when: text]]

Some changes need a person's approval, and a change can get new commits after the approval: its branch is brought up to date with its target, by the automatic merger or by the author, or the author pushes again.

## Differs [[differs: text]]

`branch_stays_close_to_target` is about keeping a branch close to its target; it carries the lost approval as a condition of its automatic update. This practice is about which head an approval counts for, and so what an update of the change costs the person.

`approval_bound_to_exact_content` is about an approval a person gives to an agent's request for their rights: the whole action is shown and exactly that runs. This practice is about an approval of a change before merge: it counts only for the head it was given on.

## Checks [[checks]]

### Counts for its head only [[counts_for_its_head: text]]

An approval or an override counts only for the head it was given on.

### Withdrawn is none [[withdrawn_is_none: text]]

A withdrawn approval counts as none.

### An update with the target is not a silent second approval [[update_not_silent_second_approval: text]]

An update that brings a change up to date with its target and changes nothing else does not cost the person a second approval unseen.

## Example [[example: text]]

How it works when it is good:

1. What is stored. An approval is stored with the commit it was given on. So is an override that releases a block. Whoever decides the merge compares that commit with the head.
2. A new commit by the author. The approval no longer counts. The change says so in a note that names the approver, who is told that a new approval is needed and for which head.
3. A withdrawn approval. When the person takes the approval back, the merge decision reads the current state of approvals, not the history of events. A withdrawal followed by nothing is no approval.
4. An update with the target. When the only thing that happened since the approval is that the branch took in its target, there are two good ways, and the repository chooses one in writing.
5. The first way: order. The branch is brought up to date before the approval is asked, and the merge follows the approval at once, so there is no update in between.
6. The second way: sameness. The approval is kept when what the person approved is unchanged: the change's own diff against the target is identical before and after the update, or the approved files are byte for byte the same. The automation checks this itself and records that it did.
7. Never unseen. If neither holds and the approval is lost, the person is told at once with the reason. The change does not sit refused until someone notices.
8. What approvers and authors do. The approver names the commit in the approval. The author finishes every fix before asking for a ruling. Overrides per change and approvals given twice on the same content are counted; the target is none of the second kind.

## How to check [[how_to_check: text]]

Find the changes that were approved, then brought up to date, then refused for "needs a person's approval". Count the overrides per change. Read how the automatic merger reads a withdrawn approval. In a disposable copy only: approve a change, withdraw the approval and read what the automatic merger sees.

## Propose [[propose: text]]

Bring the change up to date before asking for approval, or keep an approval when the approved files are byte-identical. Authors and agents finish all fixes before asking for a ruling. Approvers name the commit.

## Recommended [[recommended: text]]

The one who made the last push cannot be the one whose approval counts for it.

A veto travels with the change: a blocking vote by a person is carried to the next head, while an approving vote is not.

An approval is also withdrawn when the target branch of the change is changed.

An update with the target keeps the approval only when it was made through the code host; a merge of the target made on someone's machine can carry other edits and costs a new approval.

## References [[references: [Reference]]]

### gerrit [[gerrit]]

- url: https://github.com/GerritCodeReview/gerrit/tree/v3.15.0
- stack: Java, Gerrit label rules
- look_at: java/com/google/gerrit/server/schema/AllProjectsInput.java

The default review vote belongs to one patch set and is copied to the next only when nothing changed or the update is a trivial rebase; the lowest vote, a veto, is always copied. Does not show a withdrawn approval.

### policy-bot [[policy_bot]]

- url: https://github.com/palantir/policy-bot/tree/v1.42.1
- stack: Go, merge policy application for GitHub
- look_at: policy/approval/approve.go

With one option, approvals given before the last push are dropped; with another, a merge of the target made through the code host is not counted as a push. A merge of the target made locally still costs a new approval, and files are not compared byte for byte.

### bors [[bors]]

- url: https://github.com/rust-lang/bors
- stack: Rust, merge bot for GitHub
- look_at: src/bors/handlers/review.rs, src/bors/handlers/pr_events.rs

The approval is stored with the commit, any push withdraws it with a warning, and a command withdraws it by hand; tests in the same file cover both. Every push costs a new approval here, including an update with the target.

# The automatic merger judges on the newest run of each check and on data it read in full [[merger_counts_only_newest_run: Practice]]

- theme: [[#merging]]
- goes_with: [[#check_without_work_never_passes]]
- differs_from: [[#review_comment_shows_newest_run]]

## Statement [[statement: text]]

The automatic merger judges on the newest run of each check and on inputs it read in full: log lines whatever their prefix, file lists the host did not cut short, long texts from the API.

## Why [[why: text]]

A merger decides from what the code host tells it: runs of checks, lines of logs, lists of files. A cancelled run that a later run replaced still reads as "not green" if all runs are counted. A marker line that the merger looks for is missed when the runner prints a prefix before it, so a rule never fires and nobody knows. A file list cut short by the host hides the one file that needed a person. Each of these is silent: the merger refuses forever, or merges what it should not.

## Needed when [[needed_when: text]]

An automatic merger decides from check runs, job logs and file lists of a code host.

## Checks [[checks]]

### Newest run per check [[newest_run_per_check: text]]

Per check only the newest run counts, and only a later success clears a failure.

### Log lines found behind any prefix [[log_lines_any_prefix: text]]

Machine-read log lines are found whatever the runner prints before them.

### A short file list is never judged as complete [[short_file_list_stops: text]]

A file list that the code host cut short is never judged as complete: the automatic merger works the list out from the repository itself, or stops the merge.

### Long inputs come from the API [[long_inputs_from_api: text]]

Long inputs are read from the API, not from a variable or a field with a length limit.

## Example [[example: text]]

How it works when it is good:

1. Runs of a check. For each required check on the head, the merger lists all runs, orders them by time and keeps the newest. A cancelled or failed run that has a newer run after it is ignored. A failure is cleared only by a later success of the same check on the same head, never by an older one.
2. Reading logs. Where the merger reads a line a job printed for it (a verdict, a class), it searches for the marker anywhere in the line and tolerates what runners add in front: timestamps, section marks, colour codes. Better still, the job writes the same fact to a file or a status the merger reads as data.
3. Fixtures from the real host. The merger's tests use recorded logs and payloads from the code host as it really sends them, prefixes included, one set per host it supports. Clean hand-written lines are not enough.
4. The file list. The merger asks the host for the files of the change and compares the number it received with the number the host reports for the change. If it received fewer, the list is short.
5. On a short list. The merger never treats the files it did see as all of them. It works the full list out from the repository itself, by comparing the head of the change with the commit where it left its target branch, and judges on that list. Where it cannot do that, it does not judge: it refuses with a note that says the file list is incomplete and what to do (split the change, or a person merges).
6. Long inputs. The description of a change, a long list of labels or commits: the merger reads them through the host's API with paging. It does not take them from a job variable, which the host may cut at a few thousand characters.
7. After an edit. An edit of the title or the text of a change can start and cancel runs. The merger's rule of the newest run means a cancelled run from such an edit does not block once the real run is green.
8. The comparison, kept as a habit. From time to time: a raw log line next to the pattern the merger uses; the count of files it read next to the count the host reports; its notes of refusal on a cancelled run that a later run replaced.

## How to check [[how_to_check: text]]

Compare a raw job log line with the pattern the automatic merger uses. Compare the count of files it read with the count the code host reports. Read its notes for refusals on a cancelled run that a later run replaced. In a disposable copy only: edit a change's title right after a push and see whether a cancelled run blocks.

## Propose [[propose: text]]

Keep a recorded log and payload of each code host as test fixtures. On a short file list, work the list out from the repository itself, or refuse to judge. Read descriptions through the API.

## Recommended [[recommended: text]]

The merger treats a list of commits in the same way as the list of files: any list the host can cut short has its limit named in the code, and when the limit is reached the merger works the list out from the repository itself or refuses with a message.

The same rule of the newest holds for reviews by people: when one person reviewed several times, only their newest review counts.

## References [[references: [Reference]]]

### policy-bot [[policy_bot]]

- url: https://github.com/palantir/policy-bot/tree/v1.42.1
- stack: Go, merge policy application for GitHub
- look_at: pull/github.go

The code names the largest number of files the host returns and ends the evaluation with an error when the change has more; for check runs it keeps the most recent result per name. Does not show reading of job logs or of long inputs.

### zuul [[zuul]]

- url: https://opendev.org/zuul/zuul/src/tag/14.3.0
- stack: Python, Zuul with the GitHub driver
- look_at: zuul/driver/github/githubconnection.py

The driver compares the number of files it got with the number the host reports for the change, logs a warning when it got fewer, and discards the short list so that the files are worked out from the repository later. It runs its own jobs, so "newest run per check" does not arise here.

# A change of required checks does not strand the changes opened before it [[required_check_change_does_not_strand_open_changes: Practice]]

- theme: [[#merging]]
- goes_with: [[#merger_counts_only_newest_run]]
- differs_from: [[#model_replay_check_runs_once_per_period]]

## Statement [[statement: text]]

A change of the required checks or of the gate rules does not strand the changes that were opened before it.

## Why [[why: text]]

When a new required check appears, every open change lacks it. A merger that refuses "a required check did not run" then holds changes that were green and approved, with no conflict and no code to fix, until someone notices and reruns or rebases each one. When the name of a required job changes and the list of required names does not, nothing can merge at all. Rule changes that are frequent and untried make this the common state.

## Needed when [[needed_when: text]]

An automatic merger refuses a change whose required check did not run, and the gate rules live in the repository they guard.

## Differs [[differs: text]]

`model_replay_check_runs_once_per_period` is about the check that tries rule changes on past cases. This practice is about the open changes at the moment the required checks change.

## Checks [[checks]]

### Tried on open and past changes first [[tried_first: text]]

A change of required checks or gate rules is tried on open and past changes first.

### Open changes get the new check [[open_changes_get_check: text]]

Open changes get the new check without someone having to notice.

### Merger before pipeline [[merger_before_pipeline: text]]

The automatic merger is updated before the shape of the pipeline changes.

### Fails closed meanwhile [[fails_closed: text]]

While the automatic merger and the pipeline are out of step, the merger fails closed: it refuses a change it cannot judge.

### Required names have jobs [[required_names_have_jobs: text]]

A test fails when a required check name has no job.

## Example [[example: text]]

How it works when it is good:

1. One place for the names. The required checks are listed in one file in the repository, by name. The pipeline definition holds the jobs. A test reads both and fails when a required name has no job that produces it, so a renamed job or a job that is run in several variants under generated names is caught on the change that does it.
2. A dry run first. A change that adds, removes or renames a required check, or edits a gate rule, comes with a report: what the new rules would have decided on the changes open now and on the last tens of merged ones. Verdicts that differ from what happened are listed and explained.
3. Order of rollout. If the merger has to understand something new (a new check name, a new status), the merger is updated and running first. Only then the change of the pipeline merges. The reverse order leaves a merger that does not know the check it is asked to require.
4. Fail closed in between. While the two are out of step, the merger refuses what it cannot judge. It does not merge on the old rules a change the new rules would hold.
5. Open changes are brought along. The change that adds the required check also starts the pipelines of the open changes again, or the merger does it when it sees a required check with no run on a head. The description of the rule change says which of the two happens.
6. No silent wait. A change held for "a required check did not run" gets a note that says which check, why it is new, and that a run was started. Nobody has to find out by asking why nothing merges.
7. Batches. Changes to gate rules and reviewer prompts are collected and made in batches, not several times a day, each batch with its dry-run report.
8. The count. After each change of required checks: the refusals "required check did not run", and how long each affected change waited. The target is no change that waited for a person to notice.

## How to check [[how_to_check: text]]

After a change of required checks, list the refusals "required check did not run" and how long each change waited. Count the changes to review prompts and gate rules per week and how long each took.

## Propose [[propose: text]]

Rerun the pipelines of open changes as part of the change that adds the check, and say so in its description. Roll out the automatic merger first, then the pipeline. Batch rule changes and require a dry-run report.

## Recommended [[recommended: text]]

The list of required checks is generated from the pipeline definition, so a required name cannot exist without the job that produces it.

A change to the merge policy must pass a check of the policy file's own validity before it can merge.

A change to the pipeline's configuration is run under its own proposed configuration before it merges, and so are the changes queued behind it.

## References [[references: [Reference]]]

### grafana [[grafana]]

- url: https://github.com/grafana/grafana/tree/v13.3.1
- stack: Go and TypeScript, GitHub Actions with a merge policy application
- look_at: .policy.yml, .policy.yml.tmpl

The policy file is generated: one rule per workflow file, "succeeded or skipped", which applies only while the change does not delete that workflow; a change to the policy must pass a check that the file is valid. Does not show open changes being run again or a replay on past changes.

### zuul [[zuul]]

- url: https://opendev.org/zuul/zuul/src/tag/14.3.0
- stack: Python, Zuul
- look_at: zuul/manager/__init__.py

When a queued change updates the job configuration, the manager builds a layout from that change and runs it, and the changes behind it, under the proposed configuration. Does not show a trial on past changes.

### prow [[prow]]

- url: https://github.com/kubernetes-sigs/prow
- stack: Go, Prow with its merge bot
- look_at: pkg/tide/tide.go

The merge bot adds every required context that did not report to the list of failed ones, so it fails closed on a required check with no run; in the repository of its job configuration (kubernetes/test-infra, `config/tests/jobs/jobs_test.go`) a test fails when a job's reported name differs from its job name. Does not show open changes getting the new check by themselves.

# A repository with one approver has a written way to merge [[single_approver_has_written_way_to_merge: Practice]]

- theme: [[#merging]]
- goes_with: [[#approval_only_for_paths_no_check_covers]]

## Statement [[statement: text]]

A repository where one person is allowed to approve has a written way to merge that person's own changes. The approval rule can be met in that case, and the written way names a signal that really appears.

## Why [[why: text]]

Where an approval is required and the code host forbids approving one's own change, a repository with one approver cannot merge anything that person authors, starting with the change that sets the rules up. The person then merges around the rule, once and then always, and the rule that was meant to guard the gates guards nothing. A written way that tells them to wait for a signal that never comes makes it worse.

## Needed when [[needed_when: text]]

A person's approval is required, and the code host forbids self-approval. A repository with two or more approvers does not need this practice.

## Checks [[checks]]

### The rule can be met by a sole approver [[rule_can_be_met: text]]

The approval rule can be met when the only person allowed to approve is also the author.

### The written way names a real signal [[guide_names_real_signal: text]]

The written way to merge names a signal that really appears on the change.

## Example [[example: text]]

How it works when it is good:

1. Written with the rule. The file that holds the approval rule also states how many people may approve here.
2. Two or more. The ordinary rule applies: the approver is someone other than the author.
3. One. The repository chooses, in writing, one rule for the sole approver's own changes. For example: the person's explicit, recorded statement on the exact head ("I approve this head", as a comment in a fixed form) counts as the approval, and the merge automation reads that statement.
4. The same rule in every copy. Wherever the approval rule is described (the repository's documents, the merger's notes on a held change, the configuration's comments) it says the same thing for the one-approver case.
5. The signal is real. The written way tells the person what they will see when the rule is met: the exact note, label or state on the change. Someone has gone through the path once on a real change and confirmed that this signal appears.
6. The first change. The change that installs the rules is itself authored by the sole approver. The written way covers it, so the set-up does not begin with a merge around the rule.
7. Still recorded. The statement is kept with the change: who, which head, when. It is counted with the other approvals, marked as a self-approval.
8. The better state. The written way recommends adding a second approver and says how; when a second one is added, the configuration changes and the ordinary rule takes over.

## How to check [[how_to_check: text]]

Count the people on the approvers' list. Ask who approves the change that sets the rules up, and how.

## Propose [[propose: text]]

Decide one rule, and write next to the approval rule how many people may approve. Write the rule in every copy of the approval rule. Recommend a second approver.

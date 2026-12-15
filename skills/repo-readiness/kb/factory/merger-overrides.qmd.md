# A person's override of a review has one documented form [[review_override_has_one_form: Practice]]

- theme: [[#merger_overrides]]
- differs_from: [[#engineering:one_rule_same_everywhere]], [[#engineering:one_verdict_per_head_per_reviewer]]

## Statement [[statement: text]]

A person releases a review block with one documented line.

## Why [[why: text]]

An override is the person's ruling against an automated review. When its form is unclear, the person types it in several ways, the wrong ones are ignored in silence, and the change waits for hours on a ruling that was already given. When a valid override still needs someone to start a job again by hand, the ruling is not the last step, and the person learns to mark jobs green instead.

It matters most when more than one override line in five is followed by a second line for the same head of the change; the head is the newest commit of a change, and the figure is a starting value.

## Needed when [[needed_when: text]]

A person can release a review block by a typed comment.

## Differs [[differs: text]]

`one_rule_same_everywhere` is about any rule that is written in several places saying the same in all of them. This practice is about the form of one line, a person's override of a review, and what happens after it is typed.

`one_verdict_per_head_per_reviewer` is about one verdict per reviewer on an unchanged head; the one rerun after a valid override is its named exception. This practice is about the form of a person's override; after a valid one the review runs once more so that it reads the ruling.

## Checks [[checks]]

### The block says what to decide [[block_says_what: text]]

A blocking finding says in plain words what the person must decide.

### The line is offered ready [[line_offered_ready: text]]

The override line is offered ready up to the reason and has one documented form.

### An invalid override is refused at once [[invalid_refused: text]]

An override that does not count is refused at once, with the accepted form.

### A valid override ends in a merge [[valid_ends_in_merge: text]]

A valid override leads to a merge with no retry by hand.

### Same classes on both sides [[same_classes: text]]

The review comment lists the same classes of finding that an override accepts.

## Example [[example: text]]

How it works when it is good:

1. A block is a question. When a review blocks a change, its comment says what it found, the class of the finding from a short fixed list, and what the person is asked to rule on.
2. The line is there to copy. Under the block the review prints the override line already filled in: the keyword, the full identifier of the commit it applies to, the class of the finding. Only the reason is left for the person to write, and the allowed length of the reason is stated.
3. One form, one list. The form of the line and the list of classes are defined in one place. The review's comment, the merger's check and the documentation are all generated from it, so they cannot name different words.
4. Typed means checked. The merger reads a new comment within its next pass and parses it. A valid override gets a short answer: accepted, for which commit, for which finding.
5. Invalid gets an answer too. A line that looks like an override and does not count, because of an unknown class, a short commit identifier, a reason too short or the wrong author, gets an answer at once that names what is wrong and shows the accepted form.
6. The ruling covers one head and one review. An override names one commit and one reviewer's block. A new commit, or the block of a second reviewer, needs its own ruling, and the answer says so.
7. The review reads the ruling. After a valid override the factory runs that review once more on the same head. The review sees the ruling, records it and passes. Nobody marks a job green or starts it again by hand.
8. The merge follows. With the block released the merger merges on its next pass, and the change's record shows the block, the override, who gave it and the reason.

## How to check [[how_to_check: text]]

Count the override lines, the heads they name and the classes they use. Read which did not count, why, and whether each got an answer. For each valid one, see whether a merge followed without a job started again by hand. In a disposable copy only: override a block on a test change and see whether it merges.

## Propose [[propose: text]]

Offer the override as a filled-in line next to the block. Print the valid class words and the length of the reason. Answer an invalid override at once. Require the full commit identifier. After a valid one, run that review once more so it reads the ruling; never mark a job green by hand.

# The merger that runs on a repository is an installed, pinned copy [[merger_runs_installed_pinned_copy: Practice]]

- theme: [[#merger_overrides]]
- differs_from: [[#one_merger_copy_after_change]], [[#tooling_fix_reaches_installations]]

## Statement [[statement: text]]

The merger that runs on a repository is an installed copy at a pinned version, not the sources under development. This also holds in the factory's own repository.

## Why [[why: text]]

A factory that develops itself merges changes to its own merger. If the merger that runs is the file those changes edit, one bad merge breaks the merger, and the broken merger is the thing that would have merged its fix. The factory stops and only a person working by hand can start it again.

## Needed when [[needed_when: text]]

The factory is used to develop itself.

## Differs [[differs: text]]

`one_merger_copy_after_change` is about exactly one copy holding its secret after the merger's code changes. This practice is about which copy runs.

`tooling_fix_reaches_installations` is about the copy that runs being the fixed one: a merged fix reaches every installation. This practice is about which copy of the merger runs: an installed, pinned one.

## Checks [[checks]]

### Runs the installed copy [[runs_installed: text]]

The merger step runs an installed, pinned copy, not the sources under development.

### Also in its own repository [[also_in_own_repository: text]]

In the factory's own repository too, the merger step runs an installed, pinned copy, not the sources under development.

## Example [[example: text]]

How it works when it is good:

1. Two places. The merger exists as source in the factory's repository and as an installed copy outside any work tree, in the directory where the install put it.
2. The scheduled step names the installed copy. What the schedule runs is the installed copy, by its full path. No step of the merger reads code from a checkout of the repository it merges into.
3. The copy is pinned. The installed copy records the version and the commit it was built from. It changes only when an upgrade is run on purpose.
4. A merge does not change the running merger. A change to the merger's source is reviewed and merged by the installed merger like any other change. After the merge the running merger is still the old one: a merge never upgrades it.
5. The upgrade is a separate, deliberate act. A person or an agent outside the crews runs the upgrade, which installs the new version, and can go back to the previous one if the new one fails its first pass.
6. The factory's own repository is no exception. There the factory is installed by its own install procedure, like in any other repository. The path of least effort, running the merger straight from the tree, is closed.
7. The check is one look. The definition of the scheduled step shows the path it runs, and that path is outside the repository.

## How to check [[how_to_check: text]]

Read which file the merger step runs.

## Propose [[propose: text]]

Install the factory in its own repository by its own install procedure, and upgrade on purpose.

# After the merger is changed or replaced, exactly one copy of it runs [[one_merger_copy_after_change: Practice]]

- theme: [[#merger_overrides]]
- differs_from: [[#merger_runs_installed_pinned_copy]], [[#tooling_fix_reaches_installations]]

## Statement [[statement: text]]

After the merger or another scheduled job of the factory is changed or replaced, exactly one copy of it exists.

## Why [[why: text]]

Some schedulers release a stored secret to a job only after a person approved that exact code. That approval is the grant, and changed code cannot use an old one. After each change of the code the grant is gone. If nothing asks for it again, the merger refuses to run and the factory stands still until someone notices. If the old job is left in place next to the new one, two mergers run. A job that logs the same refusal on every tick hides the one line that matters.

## Needed when [[needed_when: text]]

The merger or the triager runs on a short timer with a stored secret, and the scheduler releases that secret only to the exact code a person approved.

## Differs [[differs: text]]

`merger_runs_installed_pinned_copy` is about which copy runs. This practice is about one copy only, with its secret, after the code changes.

`tooling_fix_reaches_installations` is about the copy that runs being the fixed one: a merged fix reaches every installation. This practice is about exactly one copy of the merger existing after it is changed or replaced.

## Checks [[checks]]

### Exactly one copy [[exactly_one_copy: text]]

After the merger or another scheduled job is changed or replaced, exactly one copy of it exists.

### Holds its secret or asked once [[secret_or_asked_once: text]]

The job holds its secret, or has asked for it once.

### Quiet while waiting [[quiet_while_waiting: text]]

The job stays quiet while it waits for the grant.

## Example [[example: text]]

How it works when it is good:

1. A job has a name and a fingerprint. Each scheduled job of the factory is registered under a fixed name with the fingerprint of the code it runs. The grant of its secret belongs to that pair.
2. The upgrade replaces, it does not add. The step that installs new code for a job deletes the registration under that name and creates it again with the new fingerprint, in one operation. Afterwards a list of the scheduled jobs shows the name once.
3. The upgrade asks for the grant. In the same step it files one request for the secret on behalf of the new job. The person sees one request that says which job, which version, and why it is asked.
4. Waiting is a state. Until the grant is given the job's state is "awaiting approval". The factory's status page shows it as a normal, named state with its age, not as an error.
5. Waiting is quiet. A job with no grant logs that fact once, with the time, and then does nothing on each tick. It does not write a line per minute and does not ask again.
6. A refusal to run is an alert. When the merger finds that its file changed under it and stops, the factory raises one alert to the person: the merger is not running, and this is the request to approve.
7. The grant ends the wait. Once the person approves, the next tick runs normally. Nobody registers anything by hand, on any host.

## How to check [[how_to_check: text]]

List the scheduled jobs and count the copies of each. After the last change of the job's code, read whether it ran, whether a request for the grant appeared, and what it logged on each tick.

## Propose [[propose: text]]

Have the upgrade step delete the old job, create the new one and request the secret. Alert when the merger refuses to run because its file changed. Show "awaiting approval" as a normal state.

# A review that its model service refused ends as an infrastructure failure [[refused_review_ends_as_infra_failure: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#check_without_work_never_passes]]
- differs_from: [[#auto_retry_only_after_infra_failure]], [[#unattended_run_resumes_after_model_outage]]

## Statement [[statement: text]]

A review that its model service refused ends as an infrastructure failure, distinct from a block.

## Why [[why: text]]

A rate limit or an outage is not an opinion about the change. If the refused review reads as a block, authors rework code that has no fault; if it reads as a pass, an unreviewed change merges. During an outage every waiting party retries at once, each retry is billed or throttled again, and the outage lasts longer. People then release the block by hand, and the gate has taught them to release it.

## Needed when [[needed_when: text]]

An automated review by a model is a required check, and a model reviews more than 20 changes a day; the figure is a starting value. A new repository where a model review is advisory does not need this practice yet.

## Differs [[differs: text]]

`auto_retry_only_after_infra_failure` is the retry rule for any job. This practice adds what stops and what is dropped while the model service is down.

`unattended_run_resumes_after_model_outage` is about an agent run with nobody there that meets the same outage and resumes by itself. This practice is about a review job in the pipeline whose model service refuses it.

## Checks [[checks]]

### Retries inside the job [[retries_inside_job: text]]

A refused review retries with pauses inside the job.

### Ends as an infrastructure failure [[ends_as_infra_failure: text]]

After the retries it ends as an infrastructure failure, with its own exit code and word, distinct from a block.

### No new runs until a probe passes [[no_runs_until_probe: text]]

While the service refuses calls, no new model run starts until a probe run passes.

### Least needed work dropped first [[least_needed_dropped_first: text]]

The least needed model work is dropped first.

### Another reviewer's pass covers it [[other_pass_covers: text]]

Another reviewer's pass on the same commit covers an infrastructure failure.

### No verdict, no merge [[no_verdict_no_merge: text]]

When no review judged the commit, nothing merges.

### Limit on parallel model jobs [[parallel_limit: text]]

A limit on parallel model jobs per service exists.

### An outage is reported once [[outage_reported_once: text]]

A project-wide outage is reported once, not once per change.

## Example [[example: text]]

How it works when it is good:

1. Inside one review job. The job calls the model service. When the service answers "too many requests" or is unreachable, the job waits and tries again, each pause longer than the last, up to a written time limit. A short refusal costs no new job.
2. The third ending. If the service still refuses, the job ends with an exit code of its own, different from pass and from block, and the review comment says in its own word that the review did not happen. Nobody reads it as a finding, and nothing reads it as a pass.
3. The breaker. A counter watches infrastructure failures across all review jobs for one service. After a written number in a row, no new model run starts for that service. Changes that need a review are queued in order.
4. The probe. At a fixed pace, one small run asks the service a trivial question. While it fails, the queue waits. When it passes, the queued reviews start in order, within the limit on parallel jobs.
5. What is dropped first. Model work is ranked by need. When capacity is short, the least needed goes first: the check that re-runs a model over past cases, optional second passes, summaries. The review that decides a merge is the last to be dropped.
6. What still merges. If two reviewers are required and one ended as an infrastructure failure while the other passed the same commit, the pass covers it and the merge rule says so in its note. If no review judged the commit, it does not merge, and no person releases it as if it had been reviewed.
7. One actor reruns. The rerun after an outage is done by one named actor at a fixed pace, not by every author and agent who is waiting.
8. One report. A project-wide outage opens one record with the service, the start time and the count of affected changes, and closes when the probe passes. Changes get a link to it, not a new alarm each.

## How to check [[how_to_check: text]]

Per hour, count the review runs that ended with a verdict and those that ended with an infrastructure failure. Count the merges in the same hours. Sum the run time of runs with no verdict. See what happened after each: a retry inside the job, a rerun by a person, an override, a stall.

## Propose [[propose: text]]

Retry inside the job with growing pauses and a time limit. Give the failure its own exit code and its own word in the review comment. After a written number of infrastructure failures in a row, stop starting model runs and probe with one; queue the changes and review them in order when the probe passes. Let one actor only rerun, at a fixed pace. Do not override a head no review judged. Keep a second set of reviewers on another service.

## Recommended [[recommended: text]]

The health of the service is checked again when the model run really starts, after its time in the queue, not only when it was queued.

When the service says how long to wait, the retry waits that long, up to a limit, instead of its own pause.

A second account or a second model stands by: a refused call falls back to it before the job gives up.

A review whose result could not be published fails the job and marks the head, so that a lost result does not look like silence.

## References [[references: [Reference]]]

### pydantic-ai [[pydantic_ai]]

- url: https://github.com/pydantic/pydantic-ai/tree/v2.71.0
- stack: Python, GitHub Actions, several model reviewers
- look_at: .github/workflows/AGENTS.md, .github/scripts/agent_provider_health.py, .github/workflows/shared/engine-zai.md, .github/scripts/publish_pr_review_checks.py

A health gate runs before every model run and a blocked gate skips the model without posting a passing review; one incident is opened per provider account, not per change; model runs queue one at a time per workflow; the posted status tells blocking findings from "Incomplete" and "No result". Does not show an exit code of its own, dropping the least needed work first, or one reviewer's pass covering another's failure.

### pr-agent [[pr_agent]]

- url: https://github.com/The-PR-Agent/pr-agent/tree/v0.50.0
- stack: Python, reviewer implementation run from GitHub Actions and other code hosts
- look_at: pr_agent/settings/configuration.toml, pr_agent/algo/ai_handlers/litellm_ai_handler.py, pr_agent/tools/pr_reviewer.py

A rejected request is retried on the same model with the wait the provider asks for or a growing one, then on fallback models; when all fail the comment says "Failed to review PR" with the reason. Does not show the breaker, the probe, a limit on parallel jobs or the merge rule.

# One reviewer gives one verdict on one unchanged head [[one_verdict_per_head_per_reviewer: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#model_replay_check_runs_once_per_period]]
- differs_from: [[#auto_retry_only_after_infra_failure]], [[#factory:review_override_has_one_form]]

## Statement [[statement: text]]

One reviewer gives one verdict on one unchanged head. Asked again, it returns the same verdict, and a block is lifted only by a new head or by a recorded decision of a person.

## Why [[why: text]]

A model asked twice about the same code can answer differently. If a rerun can turn a block into a pass, the cheapest way past the gate is to press rerun, and the gate checks patience instead of code. Each extra run costs model time, and a defect that was seen once and not seen the second time merges.

## Needed when [[needed_when: text]]

A model's verdict decides whether a change merges, and a review can be run again on the same head. It matters most when more than one head in twenty is reviewed more than once; the figure is a starting value.

## Differs [[differs: text]]

`auto_retry_only_after_infra_failure` keeps retries after infrastructure failures, for any job. This practice holds the rule that a head with a review verdict is not reviewed again.

`review_override_has_one_form` is about the form of a person's override; after a valid one the review runs once more so that it reads the ruling. This practice is about one verdict per reviewer on an unchanged head; the one rerun after a valid override is its named exception.

## Checks [[checks]]

### Same head, same verdict [[same_head_same_verdict: text]]

The same reviewer gives the same verdict on the same head when asked again.

### What lifts a block [[what_lifts_block: text]]

A block is lifted only by a new head or by a recorded decision of a person.

### First verdict kept in code [[first_verdict_kept: text]]

The first verdict for a head is kept and returned on a repeat, in code and not only in the prompt.

### Two named exceptions [[two_exceptions: text]]

Two exceptions are named: the one rerun after a person's valid override, and the repeated runs of a model check over past cases.

## Example [[example: text]]

How it works when it is good:

1. The key. Every review verdict is stored under three things: the reviewer, the change and the commit at its head. The store is outside the model: a status on the commit, a marked comment, a small table.
2. Before a review starts. The review job first looks up the key. If a verdict is there, the job does not call the model. It reports the stored verdict again with a link to the review that gave it, and ends.
3. In code. This lookup is a step of the job, with a test. A sentence in the prompt asking the model to be consistent is not the mechanism.
4. When a rerun is real. A run that ended as an infrastructure failure stored no verdict, so the next run reviews. That is the only automatic way to a second model call on the same head.
5. A new head. A push makes a new key. The review runs on it; the old verdict stays with the old commit and is not reused or overwritten.
6. A person's decision. A person can release a block on a head by a recorded act: who, on which commit, why. The release is stored with the same key, and the one rerun that records it is allowed. It ends with the head: the next commit is reviewed afresh.
7. The other named exception. A check that re-runs a model over past cases repeats on purpose and decides by majority; it is listed by name as outside this rule.
8. The measure. Each day, for every pair of head and reviewer with more than one finished review, the pairs that hold both a pass and a block are counted. When the count grows, the prompt or the store is fixed, not the number of runs.

## How to check [[how_to_check: text]]

For every pair of head and reviewer with more than one finished review, count the pairs that hold both a pass and a block.

## Propose [[propose: text]]

Keep the first verdict for a head and return it on a repeat. Rerun on the same head only after an infrastructure failure. Enforce this in code, not only in the prompt. Measure the flip rate daily; when it grows, fix the prompt, not the run count.

## Recommended [[recommended: text]]

A person's release is checked before it counts: only an account that is a person with write access can give it, it covers only the status it replaced on that head, and every new status for the head ends it.

## References [[references: [Reference]]]

### pydantic-ai [[pydantic_ai]]

- url: https://github.com/pydantic/pydantic-ai/tree/v2.71.0
- stack: Python, GitHub Actions, several model reviewers
- look_at: .github/workflows/pydantic-ai-pr-review.md, .github/workflows/AGENTS.md, .github/scripts/publish_pr_review_checks.py

Before the model runs, a step looks for a review by this workflow on the head commit and skips with "already reviewed"; findings on a head are cleared only by a new head or by an acceptance that a user with write access records for that head. Does not name the exception for a check over past cases, and a head with a clean approval can be reviewed again.

# A change blocked again and again leaves the review loop [[repeatedly_blocked_change_leaves_review_loop: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#one_push_per_review_round]]
- differs_from: [[#blocking_finding_fixed_with_failing_first_test]], [[#finding_on_unchanged_lines_released_against_issue]], [[#one_push_per_review_round]]

## Statement [[statement: text]]

A change that is blocked again and again leaves the review loop.

## Why [[why: text]]

A reviewer that reads the whole change on every push can find something new on old lines every time. The author fixes, pushes, and is blocked on another point; the rounds do not converge, each costs a full pipeline and review, and the change stays open far longer than its size explains. A change that cannot pass after several rounds usually has a problem that another round will not solve: the plan is wrong, the reviewer is wrong, or a person has to decide.

## Needed when [[needed_when: text]]

An automated review can block a change, and every push starts a new review round. It matters most when more than one in ten reviewed changes is blocked on three or more heads; the figures are starting values.

## Differs [[differs: text]]

`blocking_finding_fixed_with_failing_first_test` is about what happens to each finding. This practice is about when the rounds end. Minor points that leave the loop here are tracked there. `finding_on_unchanged_lines_released_against_issue` is about lines the change did not write at all, while the lines meant here are the change's own lines not changed since the previous round.

## Checks [[checks]]

### Later rounds block only for severe findings on old lines [[later_rounds_severe_only: text]]

A later review round blocks on lines not changed since the previous round only for a severe finding.

### Minor points go to a follow-up [[minor_to_follow_up: text]]

Once the reviews pass, minor points go to a follow-up.

### Written limit of blocked heads [[written_limit: text]]

A written limit of blocked heads per change exists.

### At the limit the author stops [[author_stops_at_limit: text]]

At the limit the same author gets no new heads, and the change goes to a person or back to planning.

### Narrowing only while misses are measured [[narrowing_measured: text]]

Later rounds are narrowed to the delta and the open findings only while the misses of the narrowed review are measured.

### Every finding in one pass [[all_findings_one_pass: text]]

A review reports every finding it can find in one pass.

## Example [[example: text]]

How it works when it is good:

1. Round one is whole. The first review of a change reads all of it and reports everything it can find in that pass, blocking and minor, each with file, line and class. It does not hold findings back for later.
2. The record of rounds. Each round leaves one note that stays: the head, the verdict, the findings. A later round does not overwrite it, so the history of a change can be read from the code host alone. This note is the record of the round, not the reviewer's comment, which may be rewritten.
3. Round two and later. The reviewer gets the delta since the last reviewed head and the list of findings still open. On lines the author did not touch since the last round, it may block only for a severe finding: security, a crash, loss of data. Anything else on old lines is written as a minor point.
4. Only while it is measured. This narrowing is switched on only while its misses are counted: a sample of narrowed reviews is compared with a full review of the same head, and what the narrow one missed is recorded. Without that measure, every round reviews the whole change.
5. When the reviews pass. Minor points that are still open go to one follow-up item with the list. They do not start another round on the change.
6. The limit. A written number says how many heads of one change may be blocked, for example three. A counter per change is kept by the automation, not by the author's memory.
7. At the limit. The author, person or agent, gets no new head on this change. The automation posts one summary of the blocks: per round, the finding, what was done, what came back. Then either a person is asked one question with the options, or the item goes back to planning to be cut differently.
8. The numbers. Per change: heads with a blocking verdict, rounds, final state. Per week: the share of repeat-round findings that were new on old lines.

## How to check [[how_to_check: text]]

Per change, count the heads with a blocking verdict, the rounds, and the final state. Take repeat-round findings and see how many are new. Try to rebuild the round history of one change from the code host alone.

## Propose [[propose: text]]

Narrow later rounds to the delta and the open findings only while the misses of the narrowed review are measured; without that measure review the whole change. Set a limit of blocked heads per change; at the limit stop the author, post a summary of the blocks and ask the person one question. Keep one note per round with file, line and class.

## References [[references: [Reference]]]

### pydantic-ai [[pydantic_ai]]

- url: https://github.com/pydantic/pydantic-ai/tree/v2.71.0
- stack: Python, GitHub Actions, several model reviewers
- look_at: .github/workflows/AGENTS.md, .github/scripts/publish_pr_review_checks.py

Findings marked optional do not block, findings still open from earlier rounds keep the verdict without being posted again, and severity classes decide what fails the status. Does not show a limit of blocked heads, a hand-over to a person, or narrowed later rounds with measured misses.

### pr-agent [[pr_agent]]

- url: https://github.com/The-PR-Agent/pr-agent/tree/v0.50.0
- stack: Python, reviewer implementation run from GitHub Actions and other code hosts
- look_at: pr_agent/settings/configuration.toml, pr_agent/tools/pr_reviewer.py, pr_agent/git_providers/github_provider.py

An incremental mode reviews only the commits since the previous review and says so when nothing changed. There is no round limit and no measure of misses, and a cap on the number of findings works against reporting everything in one pass.

# An automated review blocks a change for a defect, not for a missing record of a decision [[review_blocks_for_defect_not_missing_record: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#repeated_finding_becomes_rule_or_test]]
- differs_from: [[#change_does_only_what_item_asks]]

## Statement [[statement: text]]

An automated review blocks a change for a defect. It does not block because it cannot find the record of a decision that a person has made, and a decision a person made is in the text the review reads.

## Why [[why: text]]

A reviewer that sees a choice in the code and no record of who chose it tends to block "until a person decides". When the person already decided, in a comment or in a conversation the reviewer does not read, the block names no fault the author can fix. The author waits for a person to release it, the person repeats what they already said, and most blocks of the gate are of this kind while real defects are a small share.

## Needed when [[needed_when: text]]

An automated review is a required check.

## Differs [[differs: text]]

`change_does_only_what_item_asks` is about behaviour in a change that nobody asked for. This practice is about a decision a person made that the review cannot find a record of.

## Checks [[checks]]

### A block names a defect [[block_names_defect: text]]

A blocking verdict names a defect, not a missing record of a decision.

### The decision is in what the review reads [[decision_in_review_input: text]]

A decision a person made is in the text the review reads.

### The decision travels with the change [[decision_with_change: text]]

The text of a person's decision is in the same change that implements the decision, or in the issue text.

## Example [[example: text]]

How it works when it is good:

1. What the reviewer is given. The review reads the diff, the description of the change and the text of the issue it implements. The list of what it reads is written down, so everyone knows where a decision has to be to count.
2. Where a decision is put. When a person decides something about the item (this behaviour, not that one), the answer is copied into the issue text, under a heading for decisions, by whoever asked. An answer left only in a comment thread or a chat is not yet recorded.
3. Or in the change itself. A decision may also be recorded in the change that implements it: a line in the design or the document the change edits. The reviewer treats that as recorded.
4. A small choice is not a decision. The name of a helper, the order of two steps, a default that the issue does not speak about: the author chooses and no record is needed. The reviewer's rules say so in these words.
5. What the reviewer may block. Its rules list the classes that block: a defect in behaviour, security, loss of data, a broken contract, a missing test for new logic. "No recorded decision" is not a class.
6. Changed behaviour without a document line. When the change alters behaviour that the documents describe and does not touch them, the reviewer blocks as "write the document line", which the author can satisfy alone.
7. A real product question. When the reviewer finds that the change needs a decision nobody made, that is not a block to grind through in rounds. It goes to a person as one question with the options, and the change waits for the answer in a state that says so.
8. The sample. Every few weeks the blocking verdicts are classed by kind of finding. A block that was "no recorded decision" for a decision a person had written down is a defect of the reviewer's input or rules, and is fixed there.

## How to check [[how_to_check: text]]

Take the blocking review runs of the last weeks and class each by kind of finding. Count the overrides whose reason cites a person's own earlier comment. See whether the review reads issue comments. Pass: no block in the sample is "no recorded decision" for a decision that a person had already written down.

## Propose [[propose: text]]

A small choice needs no record. A decision recorded in the issue text or in the change itself counts. Changed behaviour with no document line blocks as "write the document line", which the author can satisfy. Put the person's answer into the issue text. A block that is really a product decision goes to a person as one question with the options.

## Recommended [[recommended: text]]

A finding blocks only after the reviewer has verified it against the code, before it is posted: a suspicion that was not checked is posted as a note, not as a block.

## References [[references: [Reference]]]

### pydantic-ai [[pydantic_ai]]

- url: https://github.com/pydantic/pydantic-ai/tree/v2.71.0
- stack: Python, GitHub Actions, several model reviewers
- look_at: .github/workflows/AGENTS.md, .github/workflows/pydantic-ai-pr-review.md

The maintainers' guide says that a missing issue link or a separate sign-off by a person alone does not block, the issues are among the tools the reviewer reads with, and it asks for changes only for verified findings of high or critical severity. Does not show whether issue comments are read.

### pr-agent [[pr_agent]]

- url: https://github.com/The-PR-Agent/pr-agent/tree/v0.50.0
- stack: Python, reviewer implementation run from GitHub Actions and other code hosts
- look_at: pr_agent/settings/pr_reviewer_prompts.toml, pr_agent/settings/configuration.toml

The text of the linked ticket is put into the review prompt, and the issues to report are defined as bugs, security holes and serious performance problems the change introduces. Does not show a decision recorded in the change itself.

### codex [[codex]]

- url: https://github.com/openai/codex/tree/rust-v0.171.0
- stack: Rust, review rubric of a built-in reviewer
- look_at: codex-rs/prompts/templates/review/rubric.md

The rubric says which findings count (the author would fix it if told; it was introduced by the change), gives each a priority from P0 to P3 and ends with one verdict on whether the patch is correct. It reads no issue and no decision.

# Two models of different vendors review each change as separate required checks [[two_vendor_models_review_each_change: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#refused_review_ends_as_infra_failure]]
- differs_from: [[#verdict_from_reviewer_who_did_not_write]]

## Statement [[statement: text]]

Two models of different vendors review each change, each as a separate required check.

## Why [[why: text]]

Models of one family share blind spots, and a change that merges with no person reading it has only the reviewers between it and the default branch. Where one model blocks and the other passes, the defect would have merged with one reviewer. Dropping "the noisy one" by feel, without a count of what each catches, can remove the reviewer that finds the real defects.

## Needed when [[needed_when: text]]

An automated review is a required check, and changes can merge without a person reading them. A new repository where a person reads every change does not need this practice yet.

## Differs [[differs: text]]

`verdict_from_reviewer_who_did_not_write` is about one thing only: the author does not judge its own work. This practice is about reviewers of different models, each a separate required check.

## Checks [[checks]]

### Two vendors [[two_vendors: text]]

Two models of different vendors review each change.

### Separate required checks [[separate_required_checks: text]]

Each review is a separate required check.

### Catch rate measured [[catch_rate_measured: text]]

The share of real defects each model catches is measured.

### No model dropped before the measure [[not_dropped_before_measure: text]]

No model is dropped before that measure exists.

## Example [[example: text]]

How it works when it is good:

1. Two reviewers. Every change is reviewed by two models from two different vendors. They get the same input and the same rules, and neither sees the other's answer.
2. Two checks. Each review is a check of its own with its own name, and the merge rule requires both. A pass of one does not stand in for a block of the other; only an infrastructure failure of one is covered by the other's pass.
3. Findings stay readable. The findings of each reviewer on each reviewed commit are kept as they were given. The step that combines them into one comment may lower a finding's severity only with a recorded reason.
4. The labelled set. The repository keeps a set of past changes with a known answer: some with a known defect, some clean. It grows when a defect escapes or a block turns out false.
5. The table. On that set, per model: true blocks, false blocks, misses. Next to it, from live work: how often each model blocked alone, and how often a person released its block.
6. Grading a lone block. When one model blocks and the other passes, the finding is checked against the code and recorded as real or not, with the model that raised it. That is the live part of the measure.
7. Changing the set of reviewers. A proposal to drop, swap or add a model comes with the table. A model that blocks alone often is graded first: its lone blocks may be the real defects.
8. A defect both missed. When a defect that both passed is found later, by a test or in use, it is added to the labelled set, and the rules both reviewers share are looked at.

## How to check [[how_to_check: text]]

For each blocking verdict, check the finding against the code and record which model raised it and which passed the same head. For heads reviewed by both, count agreement and disagreement.

## Propose [[propose: text]]

Keep a table of true blocks, false blocks and misses per model, measured on a labelled set of known defects and clean changes. Track which reviewer blocks alone and how often a person overrides it. Keep each reviewed commit's findings readable, and let the combining step lower a finding's severity only with a recorded reason. Grade the weaker model's blocks before changing the set.

## Recommended [[recommended: text]]

Each model has a written floor on the labelled set, and a model that has no floor yet is measured and reported as "no floor", never as a pass.

# A blocking finding that holds is fixed with a test that fails on the old code [[blocking_finding_fixed_with_failing_first_test: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#finding_on_unchanged_lines_released_against_issue]]
- differs_from: [[#repeatedly_blocked_change_leaves_review_loop]]

## Statement [[statement: text]]

A blocking finding is checked against the code. When it holds, it is fixed with a test that fails on the old code, not released. Advisory findings and findings of earlier rounds are fixed, answered or tracked; none is lost.

## Why [[why: text]]

A finding that is released because the round is tiring is a known defect merged on purpose. A fix without a test that failed before it may fix nothing, and the next change brings the defect back. Advisory findings on a change that merges the minute it is green are never read again, and some of them are real defects. A rule that makes later rounds look at less can hide what earlier rounds raised, and a report that counts only false blocks will call that rule a success.

## Needed when [[needed_when: text]]

Automated reviews separate blocking from advisory findings, rounds repeat, and changes merge as soon as checks are green.

## Differs [[differs: text]]

`repeatedly_blocked_change_leaves_review_loop` ends the rounds. This practice says that no finding is lost when they end.

## Checks [[checks]]

### Checked against the code [[checked_against_code: text]]

A blocking finding is checked against the code.

### Fixed with a failing-first test [[fixed_with_failing_first_test: text]]

When it holds, it is fixed with a test that fails on the old code, not overridden.

### Other findings are not lost [[other_findings_not_lost: text]]

Advisory findings and findings from earlier rounds are fixed, answered or tracked in an issue before or right after the merge.

### Misses are reported next to false blocks [[misses_reported: text]]

A rule that narrows what a review re-checks is measured for missed defects, and reports state misses next to false blocks.

### Test doubles can fail [[doubles_can_fail: text]]

Test doubles can be told to fail, so that a test of a failure path fails on the old code.

## Example [[example: text]]

How it works when it is good:

1. First, is it true. The author, and then whoever may release blocks, opens the code at the line the finding names and decides whether the finding holds. The answer is written on the finding.
2. When it holds. The one who could release it writes that it will not be released, and why. The block stays.
3. The test first. The author writes a test for the faulty behaviour and runs it on the code before the fix. It must fail there. Then the fix; then the test passes. The answer to the finding names the commit and the test and says that the test failed on the old code.
4. Failure paths. Where the defect is in a failure path (a rollback, a retry, a clean-up), the test needs a stand-in for the other side that can be told to fail at a chosen step. A stand-in that always succeeds makes the test pass on the old code, so the stand-ins are built to fail on demand, and the cases that cannot yet be tested are listed as untested.
5. When it does not hold. The author answers with the reason and the lines that show it. If the reviewer still blocks on the same head, the block is released by a person with a recorded reason. This is the only case for a release.
6. Advisory findings. Each one gets one of three ends before or right after the merge: fixed in this change, answered with a reason, or put into a follow-up issue. After a merge with open advisories, one follow-up issue is filed with the list.
7. Earlier rounds. Open blocking findings are carried into the next round by the automation, as a list the reviewer gets. At the end, the blocking findings of every round are compared with the final diff: each is fixed, or answered.
8. Honest reports. Any rule that makes a review look at less (the delta only, some paths only) is measured for what it misses, and every report on the review gives misses next to false blocks. A report that gives only the share of true blocks, and no misses, is not accepted.

## How to check [[how_to_check: text]]

For recent blocks, see whether a fix with a new test or an override followed. Take merged changes with advisory findings and look for a fix commit, a reply or a linked issue. Compare the blocking findings of every round with the final diff.

## Propose [[propose: text]]

The approver reads the finding in the code and writes that it is not released, and names the issue that tracks it, when it holds. The author answers each finding with the commit and a failing-first test. After a merge with open advisories, file one follow-up issue. Carry open blocking findings into the next round.

## Recommended [[recommended: text]]

A required check fails while any review thread on the change is unanswered, including threads on lines that have since changed; the only way around it is a waiver with a written reason in the description of the change.

# A class of review finding that repeats becomes one written rule or a test [[repeated_finding_becomes_rule_or_test: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#review_blocks_for_defect_not_missing_record]]

## Statement [[statement: text]]

A class of review finding that repeats a written number of times becomes one written rule or a test.

## Why [[why: text]]

When findings live in comments and job logs, the same mistake is found, explained and fixed again on every change that makes it, at the price of a round each time. Review knowledge kept as free prose is read in full on every run, applies everywhere, and grows until nobody can say what it asks. If a change can edit the rules it is judged by, the gate can be opened from inside.

## Needed when [[needed_when: text]]

An automated review is a required check.

## Checks [[checks]]

### Findings recorded with file, line and class [[findings_recorded: text]]

Review findings are recorded with file, line and class.

### Written number of repeats [[written_repeat_number: text]]

A written number of repeats exists at which a class becomes a rule or a test.

### Each rule names paths, force and case [[rule_names_paths_force_case: text]]

Each rule names its paths, whether it blocks, and the case that caused it.

### Rules read from the target branch [[rules_from_target_branch: text]]

The rules file is read from the target branch, not from the change under review.

## Example [[example: text]]

How it works when it is good:

1. The record. Every finding of every review is written as a row: change, commit, file, line, class, blocking or advisory, and what became of it. The class comes from a short fixed list, with "other" for the rest.
2. The count. Once a day the blocking findings and rejections are classed and counted. A written number, for example three, says when a class is due.
3. Rule or test. When a class is due, one improvement issue is opened with the examples. Its outcome is one of two: a test or a static check that catches the class without a model, which is preferred, or a written rule for the reviewer.
4. The shape of a rule. A rule is an entry in a rules file: its text, the paths it applies to, whether it blocks or advises, and the case that caused it (the class and the examples). A rule with no case is rejected by a check of the file.
5. Scope by path. The reviewer loads only the rules whose paths match the files of the change. A rule for migrations is not read on a change to documents.
6. What a rule cannot do. An advisory rule never softens a finding of security, crash or loss of data. The check of the rules file enforces this.
7. Where the rules are read from. The review job takes the rules file from the target branch. A change that edits the rules is judged by the rules as they were, and the path of the rules file is one that needs a person's approval.
8. The measure. Each week: classes above the written number that have neither a rule nor a test. The target is none. Rules that have not matched anything for a long time are reviewed and removed.

## How to check [[how_to_check: text]]

Take a week of blocking findings, give each a class and count the repeats. See where review knowledge is kept and whether a change can edit the rules it is judged by. Pass: no class repeats above the written number without a rule or a test.

## Propose [[propose: text]]

A rules file on a protected path; a rule with no case is rejected; an advisory rule never softens a security, crash or data-loss finding. Class the day's rejections nightly; at three or four repeats open one improvement issue with the examples.

## Recommended [[recommended: text]]

A change that edits the reviewer's own instructions is reviewed only on an explicit request by a person with write access, and that request is valid for one head.

For an author without write access, the rules come from the default branch even when the change targets another branch.

## References [[references: [Reference]]]

### pydantic-ai [[pydantic_ai]]

- url: https://github.com/pydantic/pydantic-ai/tree/v2.71.0
- stack: Python, GitHub Actions, several model reviewers
- look_at: .github/scripts/pr_review_checks.py, .github/workflows/pr-review-checks.yml, .github/workflows/AGENTS.md

Each review check is an entry with the paths it applies to, and the workflow checks out the default branch and reads the head of the change as data, so a change cannot edit the checks that judge it. Does not show a written number of repeats or the case behind each check.

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby and JavaScript, GitLab CI with the code host's own model review
- look_at: .gitlab/duo/mr-review-instructions.yaml

Review instructions are named entries, each with file patterns it applies to and patterns it leaves out. Does not show which branch the file is read from, whether an entry blocks, or the case behind it.

### claude-code-action [[claude_code_action]]

- url: https://github.com/anthropics/claude-code-action/tree/v1.0.286
- stack: TypeScript, GitHub Actions, reviewer action
- look_at: docs/security.md, src/github/operations/restore-config.ts

Before the model starts on a change, the action restores a fixed list of configuration and instruction paths from the base branch, in code. Does not show rules with paths, classes or repeat counts.

# A finding on lines the change did not write is released against a tracked issue [[finding_on_unchanged_lines_released_against_issue: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#blocking_finding_fixed_with_failing_first_test]]
- differs_from: [[#repeatedly_blocked_change_leaves_review_loop]]

## Statement [[statement: text]]

A finding on lines the change did not write is released as pre-existing only after an issue is filed for it.

## Why [[why: text]]

A review that reads more than the change's own lines finds old defects in whatever the change happens to carry, for example the text of the target branch merged into a feature branch. The author is blocked for code they did not write, and every rerun finds another old defect. Releasing such a block with nothing filed loses a real defect; fixing it inside the unrelated change mixes two things under one review.

## Needed when [[needed_when: text]]

Reviews read more than the change's own lines, for example on a merge of the target branch into a feature branch.

## Differs [[differs: text]]

`repeatedly_blocked_change_leaves_review_loop` limits what a later round may block on among the change's own lines, those not changed since the previous round, while this practice is about lines the change did not write at all.

## Checks [[checks]]

### Released only after the diff is shown empty [[released_after_empty_diff: text]]

A person releases the block as pre-existing only after the diff is shown empty on those lines.

### Issue before the release [[issue_before_release: text]]

An issue is filed before the release.

### Fixed in its own change [[fixed_in_own_change: text]]

The defect is fixed in its own change.

### Blocks only on what the change adds [[blocks_only_on_added: text]]

The review blocks only on what the change adds.

## Example [[example: text]]

How it works when it is good:

1. What the reviewer may block. The reviewer's rules say: block only for what this change adds or alters. The reviewer gets the diff against the target branch as the object of review; the rest of the tree is context.
2. Enforced after the model. A step after the model compares each finding's file and line with the lines the change touches. A finding outside them is not posted as blocking; it is counted and kept in the record of the run.
3. Merges of the target branch. When a feature branch takes in its target, the lines that came with that merge are not the change's own. The diff the reviewer gets leaves them out.
4. When a block lands on old lines anyway. The author shows that the change's diff is empty on those lines: the comparison against the target branch for that file and range.
5. The issue first. Before anything is released, an issue is filed for the finding: file, line, what is wrong, the review that found it. An old defect that is real does not get lost because it was found in the wrong place.
6. The release. A person releases the block with a reason of one fixed kind, "pre-existing", and the number of that issue. A release of this kind without an issue number is refused by the gate.
7. The fix. The defect is fixed in a change of its own, linked to the issue, reviewed for itself. The change that tripped over it does not carry the fix.
8. The record. Each such finding is recorded with the change it came from and the issue it went to. Recent releases are read from time to time: each names the kind, the issue and the proof that the lines were not the change's.

## How to check [[how_to_check: text]]

Read recent overrides: each names a class, an issue number and the evidence that the line is not the change's.

## Propose [[propose: text]]

A release reason "pre-existing" that needs an issue number. Record each such finding with the change it came from.

## Recommended [[recommended: text]]

The number of findings dropped for being outside the changed lines is printed and recorded for every review, so that a reviewer drifting off the change is seen.

A blocking finding that the model placed on an unchanged line, or on a file whose diff the code host left out, makes the review incomplete; it is never dropped into a pass.

## References [[references: [Reference]]]

### pydantic-ai [[pydantic_ai]]

- url: https://github.com/pydantic/pydantic-ai/tree/v2.71.0
- stack: Python, GitHub Actions, several model reviewers
- look_at: .github/scripts/publish_pr_review_checks.py

The publishing script drops findings outside the changed lines and prints how many, and a blocking finding on an unchanged line makes the check incomplete. The way out is an acceptance by a person for that head, not an issue; filing an issue first and fixing in a separate change are not shown.

### codex [[codex]]

- url: https://github.com/openai/codex/tree/rust-v0.171.0
- stack: Rust, review rubric of a built-in reviewer
- look_at: codex-rs/prompts/templates/review/rubric.md

The rubric counts a finding only when the bug was introduced by the commit and says that pre-existing bugs are not to be flagged. This is a rule in the prompt only, with no step that enforces it and no issue.

### pr-agent [[pr_agent]]

- url: https://github.com/The-PR-Agent/pr-agent/tree/v0.50.0
- stack: Python, reviewer implementation run from GitHub Actions and other code hosts
- look_at: pr_agent/settings/pr_reviewer_prompts.toml

The review prompt limits the review to the added lines of the diff and to issues the change introduces. Prompt only; no release and no issue.

# A check that re-runs a model over past cases runs once per period [[model_replay_check_runs_once_per_period: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#one_verdict_per_head_per_reviewer]]
- differs_from: [[#required_check_change_does_not_strand_open_changes]]

## Statement [[statement: text]]

A check that re-runs a model over past cases runs once per period for all rule and prompt changes together, not on every change.

## Why [[why: text]]

Such a check is long and paid, and a model does not answer the same way twice, so two runs of unchanged texts already differ. On the path of every change it takes a large share of all machine time, fails for reasons that are not the change, and is rerun until it passes. When the check costs more than the edit is worth, the edit is not made: authors revert a needed edit to avoid it.

## Needed when [[needed_when: text]]

A check re-runs a model over past cases to test changes of rules or prompts. It matters most when the check takes more than a fifth of all job time, or when it is the stated reason of fewer than one in fifty refused merges, that is, it almost never stops a merge; the figures are starting values.

## Differs [[differs: text]]

`required_check_change_does_not_strand_open_changes` is about open changes when the required checks change. This practice is about the cost and the stability of the check that tries rule and prompt changes on past cases. It is a named exception to `one_verdict_per_head_per_reviewer`: its runs are repeated on purpose and the majority decides.

## Checks [[checks]]

### Both sides in the same job [[both_sides_same_job: text]]

The check compares both sides, the old texts and the new, in the same job.

### A difference must repeat [[difference_must_repeat: text]]

A difference counts only when it holds across repeated runs.

### Once per period, all changes together [[once_per_period: text]]

The check runs once per period for all rule and prompt changes together.

### Not a merge condition [[not_merge_condition: text]]

The check is not a condition of merging one change.

## Example [[example: text]]

How it works when it is good:

1. What the check is. A set of past cases with known outcomes (issues that were classified, changes that were reviewed) is kept in the repository. The check runs the current rules and prompts over them with the real model and compares the answers with the expected ones.
2. Off the path of a change. A change that edits a rule or a prompt merges on the ordinary checks: tests with a scripted stand-in for the model, review, a person's approval where the path asks for one. The check over past cases is not among its required checks.
3. Once per period. A scheduled job, for example nightly, takes every rule and prompt change merged since its last good run and tries them together. If nothing changed, it does not run.
4. Both sides in one job. The job runs the old texts and the new texts over the same cases, with the same model and settings, in the same run. It does not compare with a stored result from another day, because the model's answers move from day to day.
5. Repeats. Each side runs several times, for example three. A case counts as changed only when the majority of runs agree on the change. One unreadable answer fails one case, not the whole batch.
6. A second look before the alarm. When the first run shows a drop, the job measures the same commit again and decides on both runs together. Only then is it a finding.
7. What a finding is. A changed case is reported as a finding with the case, both answers and the changes that were in the batch. It becomes an issue for whoever owns the rules. It does not undo the merges.
8. The numbers. Run time of the check by day and by status, and its share of all job time; the number of rows that differ between two runs of unchanged texts, measured from time to time, which is the noise floor the majority rule has to beat.

## How to check [[how_to_check: text]]

Sum the run time of the check's jobs by status and by day. Count the merge refusals that name it. Read its logs for runs of unchanged texts and count the rows that differ. In a disposable copy only: run the unchanged texts twice and count the rows that differ.

## Propose [[propose: text]]

Take the check off the merge path. Run it daily in one batch over every rule and prompt change since the last run, and report a changed row as a finding. If it stays on a path: baseline in the same job, three runs per side, majority decides.

## Recommended [[recommended: text]]

A run that failed, for a regression or for infrastructure, is never taken as the baseline for the next comparison.

The share of cases that could not be measured has a written limit, for example one in twenty. Above it the run ends as "not measured", with its own exit code, and not as pass or fail.

The expected levels are stored together with the judging model they were set under, and the gate refuses to compare a run that was judged by another.

A new case set may block anything only after it has passed a written number of scheduled runs in a row.

## References [[references: [Reference]]]

### kodus-ai [[kodus_ai]]

- url: https://github.com/kodustech/kodus-ai/tree/web-1.2.14
- stack: TypeScript, GitHub Actions, model reviewer product with its own evaluations
- look_at: .github/workflows/code-review-evals-nightly.yml, .github/workflows/code-review-evals-pr.yml, evals/investigation/confirm-gate.js, evals/README.md

The evaluation with real models runs once a night and only when the review engine changed; the part that runs on a change uses no model keys; a first failure is measured again on the same commit and decided on both runs; a comparison checks out the base next to the change and runs both sides in one go, several times per side. A change that edits a step's production files still runs that step's regression question on the change.

### gemini-cli [[gemini_cli]]

- url: https://github.com/google-gemini/gemini-cli/tree/v0.70.0
- stack: TypeScript, GitHub Actions, model evaluations
- look_at: .github/workflows/evals-nightly.yml, evals/README.md, .github/workflows/eval-pr.yml

Evaluations that only usually pass are kept off changes and run nightly, three times per model, and scored by the share of passes. It does not compare two sides in one job, and a change that touches the prompts still gets a regression run.

# An author answers all findings of a review round in one push [[one_push_per_review_round: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#cheap_checks_before_costly]]
- differs_from: [[#approval_counts_only_for_its_head]], [[#repeatedly_blocked_change_leaves_review_loop]]

## Statement [[statement: text]]

An author answers all findings of a review round in one push.

## Why [[why: text]]

Every push starts the pipeline and every review again, and an approval or a release given on one head does not carry to the next. An author who pushes a fix for the first reviewer's finding while the second is still running pays two rounds for one. An optional fix pushed alone starts the whole round for nothing, and a push after a person approved throws their approval away.

## Needed when [[needed_when: text]]

Every push starts the pipeline and the reviews again, and approvals and overrides are tied to one head.

## Differs [[differs: text]]

`approval_counts_only_for_its_head` says that an approval counts only for its head. This practice is the author's habit that keeps heads few. `repeatedly_blocked_change_leaves_review_loop` ends the rounds; this practice keeps each round to one push.

## Checks [[checks]]

### Waits for all reviewers [[waits_for_all: text]]

The author waits for the verdicts of all reviewers before pushing.

### One push per round [[one_push: text]]

All findings of a round are answered in one push.

### Optional fixes are held [[optional_held: text]]

Optional fixes are held for the next real finding or a follow-up.

### Ruling asked after the last push [[ruling_after_last_push: text]]

An override or approval is asked only after the last code push.

## Example [[example: text]]

How it works when it is good:

1. The round. A push starts a round: the pipeline and every reviewer run on the new head. The round is over when each reviewer has given a verdict or ended as an infrastructure failure.
2. The author waits. While the round runs, the author does not push. The author may work locally on what the first verdicts say, and keeps it local.
3. All findings together. When the round is over, the author collects the findings of all reviewers and of the pipeline into one list and answers every one: a fix, or a reason why not.
4. One push. All fixes go up in one push with one message that lists what was answered. That is the next round.
5. Optional points. A fix that no reviewer requires (advice, a wording tip) does not get a push of its own. It rides along with the next real fix, or goes to a follow-up when the change passes as it is.
6. When to ask a person. The author asks for an approval or for the release of a block only when no more code pushes are planned. The request names the head it is for.
7. If a push must follow. When a real defect is found after an approval, the author pushes the fix and tells the approver that the earlier approval no longer counts and for which head a new one is needed. Nothing is left unfixed in order to keep an approval.
8. The numbers. Per change: push times against the times the reviews finished, and the approvals and releases made void by a later push. The target for both is none.

## How to check [[how_to_check: text]]

Per change, compare push times with the times the reviews finished. Count the approvals and overrides made void by a later push.

## Propose [[propose: text]]

Write "wait for all reviews, push once" in the rules that authors and agents read. Tell the approver when a new head made an approval void.

# The posted review comment shows the newest run of that review [[review_comment_shows_newest_run: Practice]]

- theme: [[#ai_review]]
- goes_with: [[#one_verdict_per_head_per_reviewer]]
- differs_from: [[#merger_counts_only_newest_run]], [[#result_tied_to_commit_delivered_once]]

## Statement [[statement: text]]

The review comment on a change shows the result of the newest run of that review. The state of the job, its log and the comment say the same.

## Why [[why: text]]

A person reads the comment, not the job. When a review failed and passed on a retry while the comment still shows the failure, the author fixes what is already fine or asks for a release nobody needs. When the comment says pass while the job failed, a person approves on a false reading. Where the comment is written by a separate job or rewritten in place, the two drift apart unnoticed.

## Needed when [[needed_when: text]]

Review jobs are retried, and the comment is written by a separate job or rewritten in place.

## Differs [[differs: text]]

`merger_counts_only_newest_run` is what the automatic merger counts. This practice is what a person reads on the change.

`result_tied_to_commit_delivered_once` is about a finished result being sent to the person: it names its commit, arrives once, and a stale one arrives not at all. This practice is about the review comment on the change: it shows the newest run and agrees with the job state and the log.

## Checks [[checks]]

### Comment shows the newest run [[comment_shows_newest: text]]

The review comment on a change shows the result of the newest run.

### Job, log and comment agree [[job_log_comment_agree: text]]

Job state, job log and comment say the same.

## Example [[example: text]]

How it works when it is good:

1. One writer. The comment for a review is written by the review job itself as its last step, or by a posting job that cannot start before the newest review run has finished and that takes its input from that run.
2. A stamp. Every review comment carries, in a fixed place, the commit it reviewed and the run that produced it. Anyone can tell an old comment from a new one at a glance, and a script can too.
3. One comment per reviewer, updated in place. A new run finds its own earlier comment by its marker and replaces the content. Two comments from the same reviewer with different verdicts do not stand side by side.
4. History is kept elsewhere. Because the comment is rewritten, each run also leaves a record that is not overwritten: a note per round, or an artifact. The comment is the present; the record is the past.
5. A retry. When a review job is retried, the retry runs the same last step. The comment then shows the retry's result with the retry's stamp. A posting job that ran for the first attempt is not left as the last word.
6. Failure to post. If the comment cannot be written, the job fails and says so. It does not end green with a stale comment on the change.
7. A check after posting. A small step reads the comment back from the code host and compares the stamp and the verdict with the job's own result. A difference fails the job.
8. The sample. From time to time, for the last ten reviews: job state, the verdict line in the log, the comment. All three agree, or the case is a defect of the posting path.

## How to check [[how_to_check: text]]

Find a review job that failed and passed on a retry, and read the comment. Compare job state, log and comment for the last ten reviews.

## Propose [[propose: text]]

Make the posting job depend on the newest review run, or update the comment from the review job itself.

## Recommended [[recommended: text]]

After posting, a separate verifier reads the code host and checks that the comment carries exactly this run's marker and this head.

The verdict is also published as one status on the head commit, the newest per check name, with a link to the review; whoever decides the merge reads that status and not the text of a comment.

## References [[references: [Reference]]]

### pr-agent [[pr_agent]]

- url: https://github.com/The-PR-Agent/pr-agent/tree/v0.50.0
- stack: Python, reviewer implementation run from GitHub Actions and other code hosts
- look_at: pr_agent/settings/configuration.toml, pr_agent/git_providers/git_provider.py, pr_agent/tools/pr_reviewer.py

One review comment per change is edited in place, and its heading says up to which commit it was updated. Does not show the comment compared with the job's state.

### claude-code-action [[claude_code_action]]

- url: https://github.com/anthropics/claude-code-action/tree/v1.0.286
- stack: TypeScript, GitHub Actions, reviewer action
- look_at: action.yml, src/github/operations/comments/create-initial.ts

With one option set, the job that runs the review looks for its own earlier comment and updates it instead of adding another. Does not show a stamp of the commit or a comparison with the job's state.

### pydantic-ai [[pydantic_ai]]

- url: https://github.com/pydantic/pydantic-ai/tree/v2.71.0
- stack: Python, GitHub Actions, several model reviewers
- look_at: .github/scripts/publish_pr_review_checks.py, .github/workflows/AGENTS.md

Each posted review ends with a marker that holds the run and the head commit, and one status per head carries the verdict with a link to the review. The status is said to carry the verdict and not a job's conclusion, so job state and comment are tied through the marker, not compared after the fact.

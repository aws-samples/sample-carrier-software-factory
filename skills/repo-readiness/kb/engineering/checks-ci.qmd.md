# Every check that can turn the default branch red also runs on the change that can break it [[default_branch_checks_run_on_changes: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#every_test_suite_blocks_in_ci]], [[#red_default_branch_stops_merges_one_record]]

## Statement [[statement: text]]

Every check that can turn the default branch red also runs on the change that can break it, before that change merges.

## Why [[why: text]]

A check that runs only after the merge finds the fault when it is already on the default branch. The branch is red, every other change waits, and the author who broke it saw only green. A change that ran a selected subset of checks, or no pipeline at all, says nothing about the checks it skipped.

## Needed when [[needed_when: text]]

Checks run on the default branch after a merge, and the pipeline of a change is not the same set: it runs a selection of the checks, or some changes start no pipeline. A new repository where every change runs every check does not need this practice yet.

## Checks [[checks]]

### Pipeline result required [[pipeline_required: text]]

A change cannot merge without a pipeline result on its head.

### Default-branch jobs have a variant on changes [[variant_on_changes: text]]

Every job that runs only on the default branch has a variant that runs on changes touching its inputs.

### Whole-tree tests run on every change [[whole_tree_tests_always: text]]

Tests that walk the whole tree run on every change, whatever the change touches.

### New default-branch-only job is caught [[guard_on_new_job: text]]

A test fails when a new default-branch-only job appears without a line in an allow list.

## Example [[example: text]]

How it works when it is good:

1. What is required. The rules of the default branch say that a change merges only with a finished, green pipeline on its newest commit. A change with no pipeline cannot merge, and nobody can switch this off for one change.
2. Two kinds of jobs. Every job in the pipeline definition is of one of two kinds: it runs on changes, or it runs only on the default branch after a merge (a full build, a publish, a long suite).
3. The variant. For each job of the second kind someone has written down its inputs: the files and settings that can make it fail. A variant of the job runs on every change that touches those inputs. The variant does the same work and publishes nothing.
4. Whole-tree tests. Some tests read the whole tree: every file has a header, every name is unique, every document link resolves. Any change can break them, so they carry a mark and the selection of tests always includes the marked ones. They are kept fast, seconds in total.
5. The allow list. A few jobs truly cannot run on a change, for example the one that publishes. They sit in a short list in the repository, one line per job with the reason.
6. The guard. A test reads the pipeline definition, lists the jobs that run only on the default branch, and fails when one of them has neither a variant on changes nor a line in the allow list. The guard itself runs on every change.
7. Proof that the guard works. When the guard is added, a throwaway change adds a default-branch-only job without the line and the guard goes red on it. The result is recorded and the throwaway change is closed.
8. What is counted. Every time the default branch goes red right after a merge, the team asks which check failed and why the change's own pipeline did not run it, and adds the missing variant or mark.

## How to check [[how_to_check: text]]

List the jobs and tests that run only on the default branch. For each, ask which change could fail it and whether that change's own pipeline runs it. Count how often the default branch went red right after a merge. Open the last ten merged changes and look for a pipeline result on each.

## Propose [[propose: text]]

Make a pipeline required for merge. Run a variant of each default-branch-only job on changes that touch its inputs, and make it required. Mark the tests that walk the whole tree and add them to every selection. Add a test that fails when a default-branch-only job appears without a line in a short allow list.

## Recommended [[recommended: text]]

Test the merge result before the default branch moves. A merge bot or a merge queue builds the candidate (the change on top of the branch and of the changes queued ahead of it), runs the whole required set on it, and moves the branch only when that run is green. A merge then cannot turn the default branch red. Where such a candidate is built, also have a tool compare each job that runs on changes with the job of the same name in the set that guards the merge and fail when they differ, and let no job in that set be marked as allowed to fail.

## References [[references: [Reference]]]

### rust [[rust]]

- url: https://github.com/rust-lang/rust/tree/1.100.0
- stack: Rust, GitHub Actions with a merge bot
- look_at: src/ci/github-actions/jobs.yml, .github/workflows/ci.yml

The job list has a short set for changes and a full set that must be green on the merge candidate before the default branch moves; jobs for changes are copied into the full set and a tool checks that the two stay equal. Does not show a variant per input path or the guard test with an allow list.

### nova [[nova]]

- url: https://opendev.org/openstack/nova/src/tag/34.0.0
- stack: Python, Zuul with Gerrit
- look_at: .zuul.yaml

The project lists its jobs under `check` and again under `gate`. What the gate pipeline does with its list is defined in another repository and is not shown in this file. The weekly and experimental jobs have no variant on changes, and there is no guard test.

### kubernetes test-infra [[kubernetes_test_infra]]

- url: https://github.com/kubernetes/test-infra
- stack: Go, Prow
- look_at: config/jobs/kubernetes/sig-testing/integration.yaml, config/jobs/kubernetes/sig-testing/verify.yaml

The periodic job on the default branch and the job that always runs on changes sit in one file as a pair, for the integration suite and for the verify suite. The pairing is by naming only; nothing fails when a periodic job has no twin.

# Every test suite of a shipped part runs as a blocking check [[every_test_suite_blocks_in_ci: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#default_branch_checks_run_on_changes]], [[#check_without_work_never_passes]]

## Statement [[statement: text]]

Every test suite of a part that ships runs in the shared pipeline as a check that blocks the merge.

## Why [[why: text]]

Tests that run nowhere guard nothing, and whoever merges on green trusts them anyway. A job that is allowed to fail and fails every time teaches everyone to ignore it, so the day it starts failing for a new reason nobody sees it. Defects merge with a green mark and are found by the next suite that is finally switched on.

## Needed when [[needed_when: text]]

Something merges on green alone: an automatic merger, or people who do not rerun the tests themselves. A repository with no tests yet does not need this practice.

## Checks [[checks]]

### Every test file is run [[every_file_run: text]]

Every test file of a shipped part is run by some pipeline job.

### Those jobs are required [[jobs_required: text]]

Each job that runs those tests is required for merge.

### No job is always red under a green pipeline [[no_always_red_job: text]]

No job fails on every pipeline while the pipeline as a whole stays green.

## Example [[example: text]]

How it works when it is good:

1. The inventory. A script lists every test file under each part that ships and, from the pipeline definition, every test file some job runs. The two lists are compared; a test file that no job runs is a finding.
2. The inventory is itself a check. The comparison runs on every change, so a new folder of tests that nobody wired into a job turns the change red.
3. Required jobs. Each job that runs a suite is in the list of checks the default branch requires. A red suite stops the merge.
4. How a new suite comes in. A suite that has never run may start as advisory: it runs, its result is shown, it does not block. An issue is opened on the same day for its failures, with the list.
5. How it becomes blocking. When the suite is green on the default branch, a separate small change makes its job required. Advisory is a stage with an end, not a state.
6. Known failures. A test that is known to fail and cannot be fixed now is marked as an expected failure in the test itself, strictly: when it starts passing, the run fails until the mark is removed. The job stays blocking.
7. The runner. The job gets a machine that fits it: enough memory and time for the suite, so that it does not die for lack of resources and get switched to "allowed to fail".
8. The review of advisory jobs. Once a week someone lists the jobs marked as allowed to fail with their last results on the default branch. A job that failed on every run is either fixed and made blocking or removed.

## How to check [[how_to_check: text]]

Count the test files of the shipped parts against those the pipeline runs. List the jobs marked as allowed to fail and their last results on the default branch. Read change descriptions for phrases like "the same failures as on the base branch". The test files and the pipeline definition are in the tree; which jobs are required for merge is in the code host's settings; the last results of the jobs and the change descriptions are in the run history and the list of changes on the code host.

## Propose [[propose: text]]

Add the missing suites as required jobs. A new job may start advisory, with an issue for its failures, and becomes blocking in a separate change. Mark expected failures strictly. Size the runner for the job.

## Recommended [[recommended: text]]

An advisory job carries its reason and the link to its issue in the pipeline definition, on the line that makes it advisory, with the words that say when it flips to blocking.

## References [[references: [Reference]]]

### aiohttp [[aiohttp]]

- url: https://github.com/aio-libs/aiohttp/tree/v3.14.5
- stack: Python, GitHub Actions
- look_at: .github/workflows/ci-cd.yml

One final job, the only one the branch rule needs, depends on every lint and test job and fails unless all of them succeeded; no job is listed as an allowed failure. Does not show a count of test files against what the pipeline runs.

### nova [[nova]]

- url: https://opendev.org/openstack/nova/src/tag/34.0.0
- stack: Python, Zuul with Gerrit
- look_at: .zuul.yaml

Advisory jobs are marked non-voting inline, one of them with a comment that names the reason and the bug; the voting jobs are listed again under the gate. Nothing stops a non-voting job from staying red.

### kubernetes test-infra [[kubernetes_test_infra]]

- url: https://github.com/kubernetes/test-infra
- stack: Go, Prow
- look_at: config/jobs/kubernetes/sig-node/sig-node-presubmit.yaml, config/jobs/kubernetes/sig-testing/integration.yaml

New jobs start optional with the comment "flip after tests are green", and a job with known failures is neither run by default nor required. Shows the advisory stage only, not that every suite is covered.

# A check that did not do its work never reads as passed [[check_without_work_never_passes: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#every_test_suite_blocks_in_ci]]
- differs_from: [[#auto_retry_only_after_infra_failure]]

## Statement [[statement: text]]

A check that did not do its work never reads as passed.

## Why [[why: text]]

Green is read as "this was checked". A check whose tool crashed, read nothing or decided it had nothing to do, and still ended green, tells the reader something false. People and automatic mergers act on it. A check that starts only to say it is not needed costs a machine and adds a green mark that means nothing.

## Needed when [[needed_when: text]]

The repository has pipeline jobs whose result decides or informs a merge.

## Differs [[differs: text]]

`auto_retry_only_after_infra_failure` is only about when a run is repeated. This practice holds the rule that a check which is not needed is not created, and that a run without work is never green.

## Checks [[checks]]

### No work, no green [[no_work_no_green: text]]

A check whose tool failed, was skipped or read nothing ends red or "not checked", never green.

### Unneeded checks are not created [[unneeded_not_created: text]]

A check that is not needed for a change is not created for it.

### Skip differs from failure [[skip_distinct: text]]

A skip has a status and a message different from those of a failure.

### Real verdicts on the head [[real_verdicts: text]]

A merge needs the required number of real verdicts on the head; a skipped or empty run is not counted as one.

## Example [[example: text]]

How it works when it is good:

1. The plan. The first job of a pipeline reads the change: which files it touches. It writes a list of the checks this change needs. Only those are created; a change to documents alone gets the document checks and nothing else.
2. The record before the start. Every planned check has a record "not checked" on the head before it starts. If the job never starts or dies without reporting, the record stays "not checked", which is not green.
3. Three ends. A check ends in one of three ways, each with its own exit code and its own word in the message: pass (it did its work and found nothing), block (it did its work and found something), infrastructure failure (it could not do its work).
4. Skip is a fourth word. Where a job still has to decide inside itself that there is nothing to do, it says "skipped" with the reason in one line, with its own status. It does not print error lines on a correct skip and it does not end green as if it had checked.
5. Nothing swallowed. A step that fails inside a job fails the job. A tool that returns no answer, an input that cannot be read, a file list that is empty when it should not be: each ends the job as an infrastructure failure, not as "no findings".
6. What the merge counts. The merge rule names the checks required for this kind of change and counts only real verdicts on the newest commit: a pass from a check that did its work. "Not checked", "skipped" and infrastructure failure are not passes.
7. The aggregate. One final job reads the results of all planned checks and is the single required one. It fails when a planned check is missing, skipped without being allowed to, or failed.
8. The test of the checks. In a disposable copy, someone makes a check's inputs unreadable and confirms that the result is red or "not checked".

## How to check [[how_to_check: text]]

Read the logs of green jobs for "skip" lines, swallowed errors and empty results. Open a skipped job and read its status and its log for error lines. Count the jobs that started only to say they were not needed. In a disposable copy only: make the inputs of one check unreadable and read the verdict.

## Propose [[propose: text]]

A plan job decides which checks a change needs and creates only those. Give every check a "not checked" record before it starts. Give skip, block and infrastructure failure distinct exit codes and messages. A merge needs the required number of real verdicts on the head.

## Recommended [[recommended: text]]

The list of skips that the final job tolerates is computed from the same plan outputs that decide which jobs are created, so the two cannot drift apart.

When the plan cannot work out what the change needs (a lookup fails, a base commit cannot be fetched), it runs everything and prints one line that says why.

A pipeline that finishes faster than a written minimum time counts as failed: a run that is green because it did nothing is caught by its duration.

## References [[references: [Reference]]]

### cpython [[cpython]]

- url: https://github.com/python/cpython/tree/v3.15.2
- stack: C and Python, GitHub Actions
- look_at: .github/workflows/build.yml, Tools/build/compute-changes.py

A first job computes which groups of jobs the change needs; the last job, the only required one, fails on any skipped job unless the plan said that job was not needed. Some jobs are listed there as allowed failures, and there is no "not checked" record before a job starts.

### airflow [[airflow]]

- url: https://github.com/apache/airflow/tree/3.4.0
- stack: Python, GitHub Actions
- look_at: .github/workflows/ci-amd.yml, dev/breeze/src/airflow_breeze/utils/selective_checks.py

A plan job emits one flag per suite and a suite is created only when its flag is set; when the plan's own lookup fails it runs everything and says so. Does not show one final verdict job or the merge rule.

### kibana [[kibana]]

- url: https://github.com/elastic/kibana/tree/v9.5.6
- stack: TypeScript, Buildkite
- look_at: .buildkite/scripts/pipelines/pull_request/pipeline.ts, .buildkite/pull_requests.json

The pipeline of a change is generated by a script that uploads only the step files the diff needs; one list names paths that skip the pipeline and another names paths that always need it. Does not show which status a skipped change gets.

# A change runs only the tests its diff can reach [[tests_selected_by_diff: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#default_branch_checks_run_on_changes]]
- differs_from: [[#feature_branch_steps_get_light_checks]]

## Statement [[statement: text]]

A change runs the tests its diff can reach, not every suite. The full suites run on the default branch after every merge, and the selection falls back to everything whenever it cannot be trusted.

## Why [[why: text]]

When every change runs every test, a small change waits tens of minutes for tests that cannot fail because of it, and the machines are busy with them. Authors batch changes to pay the wait less often, and changes grow. A selection that is wrong the other way is worse: it lets a failing test through, so the selection has to know when it does not know.

## Needed when [[needed_when: text]]

The pipeline of one change takes tens of minutes and most changes touch a small part of the code. A new repository whose whole suite runs in a few minutes does not need this practice.

## Differs [[differs: text]]

`feature_branch_steps_get_light_checks` lightens the checks by where a step merges. This practice selects tests by the diff of any change, wherever it merges.

## Checks [[checks]]

### Selected, not all [[selected_not_all: text]]

A change runs the tests its diff can reach, not all suites.

### Full suites after every merge [[full_after_merge: text]]

The full suites run on the default branch after every merge.

### Machine time is measured [[machine_time_measured: text]]

The machine time of each check is measured.

### Falls back when the ground moves [[fallback_on_shared_change: text]]

The selection falls back to the full suite when dependencies, the pipeline definition or shared test setup change.

### Falls back on every empty collection [[fallback_on_nothing_collected: text]]

The fallback to the full suite covers every "nothing collected" exit of the test runner.

### Path rules are replayed first [[path_rules_replayed: text]]

Path rules that switch whole jobs off are replayed on recent changes before they are switched on.

## Example [[example: text]]

How it works when it is good:

1. Two layers. The first layer is coarse: path rules decide whether a whole job is needed (a change to documents alone needs no interface tests). The second layer is fine: inside a job, a map from tests to code decides which tests run.
2. Where the map comes from. After every merge, the default branch runs the full suites with coverage recorded per test. From that, a map is built: for each source file, the tests that executed it. The map is published as an artifact of the default branch; building it takes minutes at most and never holds a change.
3. How a change uses it. The pipeline of a change takes the list of files in its diff, looks them up in the map, and runs the union of the tests found, plus the tests that walk the whole tree, plus every test file the change itself adds or edits.
4. When it does not trust itself. The selection runs everything when the change touches dependencies, the pipeline definition or shared test setup, when the map is missing or older than a set age, and when the diff holds a file the map has never seen in a kind it cannot reason about. It prints one line that says why.
5. Empty results. If the test runner reports that it collected nothing, or that a selected test does not exist on this branch, however the runner reports it (a distinct exit status, a message, an empty report), also when the run is split over workers, the job runs the full suite instead of ending red or green on nothing. This path has its own test.
6. Before a path rule goes live. A new path rule is replayed on the last tens of merged changes: which jobs would it have skipped, and was any of them red on that change. A rule that would have hidden a red job is narrowed first.
7. The safety net and the measure. The full suites after each merge catch what the selection missed. Each miss is recorded with the test and the reason (for example code run in a child process that coverage did not see) and the map or the fallback is fixed.
8. For the author. A local command prints the selection the pipeline will make for the current diff, so the author can run the same tests before pushing. Machine time per check is reported per day, with and without selection.

## How to check [[how_to_check: text]]

Measure the median pipeline time and the time per job. Sum machine hours per check over a day. Read the record of selection misses, if one is kept. In a disposable copy only: break one edited function in each of several past changes and see whether the selected tests fail.

## Propose [[propose: text]]

Path rules for whole jobs first, replayed on recent changes. Then a map from tests to code built from per-test coverage on the default branch and updated after each merge. Run everything when dependencies, the pipeline definition or shared test setup change, or when the map is missing or old. Fall back to the full suite, with one line that says why, when a selected test does not exist on the branch or nothing is collected. Give the author a local tool that prints the selection the pipeline will make.

## Recommended [[recommended: text]]

A written list names the patterns the map cannot see (templates, generated pages, configuration read at start), and a change that matches one runs the full suite for that area.

A label on the change forces the full set, for the author or the reviewer who does not trust the selection on this change.

## References [[references: [Reference]]]

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby and JavaScript, GitLab CI
- look_at: .gitlab/ci/setup.gitlab-ci.yml, .gitlab/ci/rules.gitlab-ci.yml, .gitlab-ci.yml

A job early in the pipeline predicts the tests of a change from a map of tests to code that scheduled pipelines on the default branch record; changes to the pipeline definition and a label switch to the full run. The job that records the map is not in these files. Does not show the fallback on an empty collection or a replay of path rules.

### pytorch [[pytorch]]

- url: https://github.com/pytorch/pytorch/tree/v2.15.0
- stack: Python and C++, GitHub Actions
- look_at: test/run_test.py, tools/testing/target_determination/heuristics/__init__.py, .github/workflows/target_determination.yml

Tests are ranked by several heuristics (edited by the change, failed with these files before, profiling) and a share of them runs; when the ranking returns no tests, selection is switched off and everything runs. Does not show path rules for whole jobs.

### kibana [[kibana]]

- url: https://github.com/elastic/kibana/tree/v9.5.6
- stack: TypeScript, Buildkite
- look_at: .buildkite/scripts/pipelines/pull_request/pipeline.ts

Suites are added to the pipeline of a change by path match or by the package graph, with the lock file and the pipeline's own scripts as triggers for what the graph cannot see. Does not show the full run after a merge or measured machine time.

# Costly checks start only after the cheap ones passed, and work on a replaced head stops [[cheap_checks_before_costly: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#tests_selected_by_diff]], [[#one_push_per_review_round]]
- differs_from: [[#rule_enforced_by_merge_gate]]

## Statement [[statement: text]]

Costly checks on a head start only after the cheap ones passed on it.

## Why [[why: text]]

A long or paid check that runs on a head the cheap checks would have refused in seconds is wasted in full. A run that continues on a head nobody will merge holds a machine that a live head is waiting for. Both costs grow with every push, and they are invisible unless cancelled and stale work is summed.

## Needed when [[needed_when: text]]

The pipeline has checks of clearly different cost: a paid review or a long suite next to checks that take seconds. It matters most when a change gets more than two heads on average, or when cancelled runs take more than a tenth of job time; the figures are starting values. A new repository with one short job does not need this practice.

## Differs [[differs: text]]

`rule_enforced_by_merge_gate` is about the merge gate holding a rule, and the agent being able to meet it. This practice is about the order of checks: the short ones pass before the long and paid ones start.

## Checks [[checks]]

### Short before long [[short_before_long: text]]

Long and paid checks on a head start only after the short ones passed on it.

### Old head stops [[old_head_stops: text]]

When a change gets a new head, every run on the old head stops.

### Post-merge runs fit the runners [[post_merge_fits_capacity: text]]

The number of full post-merge runs in flight matches runner capacity, and a newer merge replaces older full runs.

### Queue time is measured [[queue_time_measured: text]]

The queue time of each required job is measured next to its run time.

### No suite twice [[no_suite_twice: text]]

No test suite runs twice in one pipeline.

## Example [[example: text]]

How it works when it is good:

1. Stages by cost. The pipeline has an order. First the checks that take seconds: the description has what the rules ask for, the format and static checks pass, required attachments are there. Then the tests. Last the long and the paid checks: full builds, reviews by a model.
2. The early gate. One early required job checks every condition that can be known without running code. When one is missing it fails red at once with one line that says what is missing. Every later stage depends on it and does not start.
3. Dependence, not order alone. The costly jobs declare that they need the cheap ones to have passed on this same head. A cheap check that is still running or red means the costly ones are not created.
4. A new head. A push to the change starts a new pipeline and cancels the pipeline of the old head, including child pipelines and jobs waiting in the queue. Nothing reports on a head that is no longer the newest.
5. What does not restart work. Editing the title or the text of a change does not start the costly checks again; only a new head or an explicit request does.
6. After a merge. Full runs on the default branch are limited to what the runners can carry. When several merges land while a full run is still waiting, the newest full run stands for the older ones, which are cancelled or never started; the red or green of the newest covers them all.
7. One suite, one run. The pipeline definition is checked so that no suite is started by two jobs or by two pipelines for the same head (for example one for the push and one for the change).
8. The measures. For every required job the queue time is recorded next to the run time, and the longest waits are looked at, not the median. The run time of cancelled jobs is summed by kind each week; so is the time of jobs that finished on a replaced head.

## How to check [[how_to_check: text]]

Sum the run time of cancelled jobs by kind. Count the jobs that finished after a newer head of the same change already had a pipeline. Read the stage order in the pipeline definition: do the costly jobs depend on the cheap checks. Measure the longest waits for a runner, not the median.

## Propose [[propose: text]]

Order the stages so that checks under a minute gate the long ones. An early required job fails red with one line saying what is missing; reviews and tests depend on it. Cancel by head, including child pipelines.

## Recommended [[recommended: text]]

The costliest suites wait for more than the cheap checks: they start only once the change is approved, so a change that is still being reworked never pays for them.

A scheduled full run is skipped when the same commit already had a successful full run.

## References [[references: [Reference]]]

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby and JavaScript, GitLab CI
- look_at: .gitlab-ci.yml, .gitlab/ci/setup.gitlab-ci.yml, .gitlab/ci/rails.gitlab-ci.yml

Every job can be interrupted by default, so a new commit cancels the old pipeline, while pipelines on the default branch and scheduled ones are exempt. Many jobs skip the stage order, and queue time is not measured.

### airflow [[airflow]]

- url: https://github.com/apache/airflow/tree/3.4.0
- stack: Python, GitHub Actions
- look_at: .github/workflows/ci-amd.yml

A plan job comes before the image builds and every suite, and a newer push cancels the run of the older one. Does not show cheap checks gating costly ones, and queue time is not measured.

### buildkite agent [[buildkite_agent]]

- url: https://github.com/buildkite/agent/tree/v4.12.0
- stack: Go, Buildkite
- look_at: .buildkite/pipeline.yml

Steps declare what they depend on: unit tests, then the binary build, then the end-to-end tests. Cancelling runs of a replaced commit is a setting outside the repository and is not shown.

# A run is repeated on its own only after an infrastructure failure [[auto_retry_only_after_infra_failure: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#check_without_work_never_passes]], [[#factory:review_override_has_one_form]]
- differs_from: [[#one_verdict_per_head_per_reviewer]], [[#refused_review_ends_as_infra_failure]], [[#check_without_work_never_passes]]

## Statement [[statement: text]]

A run is repeated on its own only when it ended with an infrastructure failure.

## Why [[why: text]]

Repeating a run that gave a verdict asks the same question again in the hope of another answer: it costs the run, and when the answer flips, the first verdict is lost. Repeating without a limit or a pause during an outage adds load to what is already failing. Not repeating at all after a network error leaves a person restarting jobs by hand.

## Needed when [[needed_when: text]]

The pipeline repeats failed jobs automatically, or people restart jobs that failed. It matters most when more than a tenth of the runs of a check are repeats on the same head; the figure is a starting value. A repository whose jobs never run twice on one head does not need this practice.

## Differs [[differs: text]]

`one_verdict_per_head_per_reviewer` holds the rule that a head with a review verdict is not reviewed again. `refused_review_ends_as_infra_failure` is what a review does when its model service refuses. This practice is the retry rule for any job.

## Checks [[checks]]

### Only after an infrastructure failure [[only_after_infra_failure: text]]

An automatic repeat starts only when the run ended with an infrastructure failure.

### Written limit [[written_limit: text]]

A written limit on the number of automatic repeats exists and is kept.

### Growing pause [[growing_pause: text]]

The pause between repeats grows.

### A verdict is not repeated [[verdict_not_repeated: text]]

A run that ended with a verdict is not repeated on the same head, with two named exceptions, each for a repository that has the thing it names: the one rerun after a person's valid override, and the repeated runs of a model check over past cases.

## Example [[example: text]]

How it works when it is good:

1. Ends with names. Every job ends in a way the pipeline can tell apart: pass, a verdict against the change (a test failed, a finding blocks), or an infrastructure failure (the runner died, a download failed, a service refused the call, the job timed out waiting for a machine). Each has its own exit code or failure reason.
2. The retry rule. The pipeline definition says, once and for all jobs: repeat automatically only on the infrastructure reasons, at most a written number of times, for example twice.
3. The pause. The first repeat waits a short time, the next waits longer. A job that calls an outside service waits inside the job with growing pauses before it gives up, so that a short outage costs no new run.
4. A verdict stands. A failed test or a blocking finding is not retried by the automation. The way to change it is a new head.
5. The two exceptions, by name. After a person has released a block with a valid override, the check may run once more on the same head to record the release. A check that re-runs a model over past cases repeats its runs on purpose and takes the majority. No other repeat on an unchanged head is allowed.
6. What is not an infrastructure failure. A test that fails and passes on the same code is not one, and no retry rule answers it; what is done with such a test is in `tests_same_at_any_hour_and_host`.
7. Who may repeat by hand. A manual rerun is the same act as an automatic one and follows the same rule: allowed after an infrastructure failure, by one named actor at a fixed pace, not by everyone who is waiting at once.
8. The count. Each week, runs are grouped by pipeline and job name; for each group with more than one run, the reason the first run ended and the result of the last are listed. Repeats that started from a verdict are findings.

## How to check [[how_to_check: text]]

Group jobs by pipeline and job name. For each group with more than one run, take the reason the first run ended and the result of the last. Look at failed default-branch pipelines for download errors and at who restarted them.

## Propose [[propose: text]]

Give each end of a check its own exit code. Retry on the infrastructure code only, up to a written limit, with a growing pause.

## Recommended [[recommended: text]]

The rule for reruns by hand is written in the pipeline definition too: a job that passed cannot be rerun, and the message says why.

## References [[references: [Reference]]]

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby and JavaScript, GitLab CI
- look_at: .gitlab/ci/global.gitlab-ci.yml

One shared retry block gives the limit (two repeats) and the failure reasons that allow a repeat, plus exit codes of its own for kinds of ending such as low disk space. The list also holds an unknown failure and a code for a known flaky test, and there is no growing pause.

### elasticsearch [[elasticsearch]]

- url: https://github.com/elastic/elasticsearch/tree/v9.5.6
- stack: Java, Buildkite
- look_at: .buildkite/pipelines/intake.yml

Automatic repeats are listed per cause with a limit each: a lost agent, a stopped agent, one exit code of its own; manual reruns of a passed job are switched off. Does not show a growing pause.

### rust [[rust]]

- url: https://github.com/rust-lang/rust/tree/1.100.0
- stack: Rust, GitHub Actions
- look_at: src/ci/shared.sh, src/ci/docker/run.sh

A shell function repeats a command up to five times and sleeps longer before each repeat; it wraps container commands that reach the network, not tests. It repeats on any failure of the wrapped command and does not class the failure.

# A check that never fails, or never passes, is reviewed [[never_failing_check_is_reviewed: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#check_without_work_never_passes]], [[#every_test_suite_blocks_in_ci]]

## Statement [[statement: text]]

A check that never fails, or never passes, is reviewed.

## Why [[why: text]]

A check that never fails either guards something that never breaks or does not look at what it claims to look at; from the outside the two are the same green. It costs machine time on every change and gives a comfort nobody has tested. A check that never passes is noise that hides the day it would have meant something.

## Needed when [[needed_when: text]]

A check has more than 300 finished runs; the figure is a starting value. A new repository whose checks have a short history does not need this practice yet.

## Checks [[checks]]

### Failure rate counted [[failure_rate_counted: text]]

Every check has a counted failure rate.

### Written run count [[written_run_count: text]]

A written run count exists after which a check with no failure, or no pass, is reviewed.

### Reviewed means decided [[reviewed_means_decided: text]]

A reviewed check is either taken off the merge path or shown to still guard something.

## Example [[example: text]]

How it works when it is good:

1. The table. A scheduled report lists, per job name: finished runs, failures, passes, cancelled runs and total run time over the last period.
2. The threshold. A written number of runs says when a check is due: one number for runs with no failure, and a smaller one, for example twenty, for runs with no pass.
3. What is not a check. Jobs that only compute a value for later jobs (a plan, a list of changed areas) are marked as steps in the report, so that "never fails" is not counted against them. They are still expected to fail when their input is broken.
4. The review of a never-failing check. Someone plants the fault the check exists to catch, in a disposable copy or a throwaway change: a broken link for the link check, a failing sample for the build check. If the check goes red, it guards something; the planted sample is kept as a permanent test of the check.
5. If it stays green. The check is broken. It is fixed, or removed, and an issue records what went unguarded and since when.
6. If it guards something that almost never breaks. It moves off the path of every change to a scheduled run on the default branch, where a failure opens an issue.
7. The review of a never-passing check. It is fixed in a change of its own, or removed. It does not stay red under a pipeline that is otherwise green.
8. The record. The outcome of each review is one line next to the check: date, what was planted, what happened, where the check runs now.

## How to check [[how_to_check: text]]

Per job name, count finished runs, failures and run time. For the checks with no failure, ask when a fault was last planted and what the check did.

## Propose [[propose: text]]

Move a never-failing check to a scheduled run, or test it with a planted fault and keep the planted sample. Remove or fix a never-passing one.

# While the default branch is red, merges stop and one record of it is open [[red_default_branch_stops_merges_one_record: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#default_branch_checks_run_on_changes]]

## Statement [[statement: text]]

While the default branch is red, merges stop and exactly one open record of it exists.

## Why [[why: text]]

A change merged onto a red branch cannot be told from the cause of the red, and every merge makes the cause harder to find. When several people or agents see the same red signal, each opens a record or starts a fix, and the work is done two or three times. When nobody knows who may merge the fix, a ready fix waits for hours while everything else waits behind it.

## Needed when [[needed_when: text]]

A pipeline runs on the default branch after merges, and more than one person or agent merges into it. It matters most when the default branch goes red at least once a week; the figure is a starting value. A new repository with one committer does not need this practice yet.

## Checks [[checks]]

### Merges stop [[merges_stop: text]]

Merges stop while the default branch is red.

### One record [[one_record: text]]

Exactly one record of the red branch is open, and it closes only on a green run.

### One owner [[one_owner: text]]

One person or agent owns the fix.

### Waiting changes carry the reason [[waiting_carries_reason: text]]

Each waiting change carries the reason it waits.

### Who merges the fix is written [[fix_merger_written: text]]

It is written who merges the fix: a person, when the fix is on a path only a person may approve; otherwise the automatic merger.

## Example [[example: text]]

How it works when it is good:

1. What "red" is read from. The health of the default branch is read only from full pipelines on it. A scheduled pipeline with one small job, or a partial run, does not make the branch green.
2. The record. The first failed full pipeline opens one record: an issue with a fixed label, the failed run, the failed jobs and the merge that came just before. Before opening it, the automation searches for an open record with that label and adds to it instead of opening a second one.
3. The stop. While the record is open, nothing merges into the default branch except the fix. The merge automation checks for the record before every merge.
4. The owner. The record is work that may be taken at once, ahead of the queue. The first who takes it claims it before reading code, so the second sees a name and does not start a twin.
5. The note on waiting changes. Each change that is ready and held gets one note: the default branch is red, here is the record. One note per change, not one per check cycle.
6. Who merges the fix. The rule is written in advance. If the fix touches a path only a person may approve (the gates themselves, the pipeline definition), a person merges it and is told at once, by the channel that reaches them. Any other fix is merged by the automatic merger like every change, and it is the one merge allowed while red.
7. The close. The record closes only from the pipeline that turned green on the default branch, with a link to that run. Nobody closes it by hand on the belief that the fix is in.
8. The numbers. Each week: hours red, records opened per red span (the target is one), time from fix ready to fix merged, and who merged.

## How to check [[how_to_check: text]]

From the pipelines of the default branch, take each span from the first failed run to the next passed one. Count the records opened in each span, the fix changes and the changes held. Measure the time from fix ready to merged and see who merged it.

## Propose [[propose: text]]

Open one record that the first fixer claims before reading code, and make it work that may be taken at once. Close it only from the pipeline that turned green. Post one hold note per waiting change. Write the rule: a person merges a fix on a path only a person may approve, and is told at once; the automatic merger merges any other fix. Read branch health only from full pipelines. Report hours red per week.

## Recommended [[recommended: text]]

The fix has a fast lane: the change that fixes the red branch is marked so that its pipeline runs ahead of the others.

When the one record grows old, the automation escalates to a named person or rotation instead of adding another note.

## References [[references: [Reference]]]

### chromium [[chromium]]

- url: https://chromium.googlesource.com/chromium/src
- stack: C++ with Starlark configuration, LUCI
- look_at: infra/config/subprojects/chromium/ci/chromium.star, infra/config/generated/luci/luci-notify.cfg

Each builder says whether its failure closes the tree to merges, which failed steps count, and which rotation of people owns it. Does not show a note on each waiting change or who merges the fix.

### triage-ops [[triage_ops]]

- url: https://gitlab.com/gitlab-org/quality/triage-ops
- stack: Ruby, GitLab CI with webhooks
- look_at: triage/triage/pipeline_failure/config/master_branch.rb, triage/triage/pipeline_failure/incident_creator.rb, triage/triage/pipeline_failure/duplicate_incident_manager.rb

A failed pipeline on the default branch opens an incident in a project kept for that, and a second incident from the same commit is found and marked as a duplicate of the first. Merges do not stop here, and the incident is closed by a person or by the triage step, not from a green run.

### kubernetes test-infra [[kubernetes_test_infra]]

- url: https://github.com/kubernetes/test-infra
- stack: Go, Prow with a merge bot
- look_at: config/prow/config.yaml

The merge bot's configuration names the label of an issue that blocks merges. Only the setting is in this file; the record, its owner and its close are not shown.

# Tests give the same result at any hour and on any host [[tests_same_at_any_hour_and_host: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#auto_retry_only_after_infra_failure]]

## Statement [[statement: text]]

Tests give the same result at any hour and on any host. No test depends on the time of day, on the machine of the one who runs it, or on a port shared with another test.

## Why [[why: text]]

A test that fails in the minute after midnight, or on a loaded machine, or when two suites run side by side, turns a correct change red. The author retries, the retry passes, and everyone learns that red may mean nothing. With tests running around the clock on shared machines, rare conditions happen every day.

## Needed when [[needed_when: text]]

Tests run around the clock, on shared machines, or in parallel: in the pipeline and on the machines of people and agents.

## Checks [[checks]]

### No time of day [[no_time_of_day: text]]

No test depends on the time of day.

### No developer's machine [[no_developers_machine: text]]

No test depends on the machine or the personal configuration of the one who runs it.

### No shared port [[no_shared_port: text]]

No test depends on a port shared with another test.

## Example [[example: text]]

How it works when it is good:

1. The clock. A test that deals with dates or durations sets the clock itself: it runs with a fixed "now" given by a fake clock, and the code under test takes the time from a source the test can replace. No assertion compares with "today" or "yesterday" computed from the real clock.
2. The time zone. The suite runs with a fixed time zone, and at least one pipeline job runs it in a second zone far from the first, so that an assumption about the local day is caught.
3. Ports. A test that needs a server asks the system for a free port and passes it on, or uses a socket in its own temporary folder. No port number is written in a test.
4. The host. Tests do not read the personal configuration of the one who runs them: the home folder, tool settings, hooks. The suite sets its own home and configuration in a temporary folder at the start and removes it at the end.
5. Order and parallel runs. The suite runs in a random order with the seed printed, and in parallel workers, in the pipeline. A test that needs another to have run first fails there and is fixed.
6. Timeouts. A wait in a test is for a condition, with a generous limit, not a fixed sleep tuned to an idle machine.
7. A flaky test. A test that failed and passed on the same code is filed as its own issue with both runs. It is fixed or put in a named quarantine list that is reviewed; the pipeline does not paper over it with a blanket retry.
8. The proof. In a disposable copy, the suite is run with the clock set just before and just after midnight, and on a loaded host. What fails there is fixed before it fails for someone at night.

## How to check [[how_to_check: text]]

Count retries of test jobs and the tests that passed on a retry. Search the tests for the real clock and for fixed ports. In a disposable copy only: run the suite with the clock just after and just before midnight, and on a loaded host.

## Propose [[propose: text]]

Pin the clock in the test. File a flaky test as its own issue instead of retrying. Isolate ports and the host's tool configuration.

## Recommended [[recommended: text]]

The pipeline runs the suite in a random order and prints the seed.

A test that leaves the host changed (a file, a variable, a thread that is still running) fails for that alone.

## References [[references: [Reference]]]

### cpython [[cpython]]

- url: https://github.com/python/cpython/tree/v3.15.2
- stack: C and Python, GitHub Actions
- look_at: Lib/test/support/socket_helper.py, Lib/test/support/__init__.py, Lib/test/libregrtest/cmdline.py

Test helpers bind to a free port given by the system and run a test under a named time zone; the pipeline mode of the runner randomises the order and fails a test that changed the environment. The same mode reruns failed tests, so a flaky test can still pass on a repeat.

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby, GitLab CI
- look_at: spec/spec_helper.rb

A test tagged as quarantined is skipped in the pipeline and still runs locally, so a flaky test is taken out by name. This file shows nothing about the clock or ports.

### kubernetes [[kubernetes]]

- url: https://github.com/kubernetes/kubernetes/tree/v1.37.2
- stack: Go, Prow
- look_at: pkg/kubelet/kubelet_test.go, hack/make-rules/test.sh

Unit tests build the code under test with a fake clock that the test moves, and the test script switches the race detector on by default. Does not show random order or ports.

# Before the first push the author runs the checks the pipeline will run [[author_runs_pipeline_checks_before_first_push: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#tests_selected_by_diff]], [[#one_push_per_review_round]]
- differs_from: [[#verdict_from_reviewer_who_did_not_write]]

## Statement [[statement: text]]

Before the first push the author runs the checks the pipeline will run.

## Why [[why: text]]

Each push starts the whole pipeline, and where reviews are paid, each push costs money and a wait of many minutes. A fault the author could have seen locally in seconds comes back as a red round. Running "the tests nearby" chosen by hand misses the structural checks the pipeline will run. The author's own review does not replace the independent one, because the author misses what the author assumed.

## Needed when [[needed_when: text]]

Each push starts costly or paid checks, and a blocked round is slow. A new repository whose pipeline answers in a minute or two does not need this practice.

## Differs [[differs: text]]

`verdict_from_reviewer_who_did_not_write` is about the verdict that accepts a change, which comes from a reviewer that did not write it; the author's own review does not count as it. This practice is about what the author runs before the first push, its own review included; that review does not replace the independent one.

## Checks [[checks]]

### Same checks, same tools [[same_checks_same_tools: text]]

The author runs the checks the pipeline will run, with the same tools, before the first push.

### Own review by several reviewers [[own_review: text]]

The author has the diff reviewed by several reviewers, each with one concern, and fixes what they block.

### Result in the description [[result_in_description: text]]

The change description carries the result of that review, or the words "not run".

### Independent review still runs [[independent_review_still_runs: text]]

The independent review in the pipeline still runs on the change.

### Checklist per risky class [[checklist_per_risky_class: text]]

A written checklist per risky class of code exists and is run before the first push.

## Example [[example: text]]

How it works when it is good:

1. One command. The repository has one documented command, "run what the pipeline will run for my diff". It asks the same selection the pipeline uses which tests the diff reaches, adds every structural guard (format, static checks, the tests that walk the whole tree) and runs them.
2. The same tools. The command calls the same scripts the pipeline jobs call, with the tool versions pinned in the repository, not a hand-written copy of the job. A test compares the list of checks in the command with the list of jobs in the pipeline definition and fails when they drift apart.
3. Where it differs. What the local run cannot reproduce is written down: a variable only the pipeline has, a tool the pipeline image lacks. The author knows which results to expect only from the pipeline.
4. The own review. Before the first push the author has the diff reviewed by several reviewers, each with one concern: the contract with callers, correctness, the pipeline, security, tests. With agents these are separate reviewer runs with fresh context; with people it is a read-through by concern. What they block is fixed before the push.
5. Checklists. For each risky class of code (a rollback path, a migration, anything that handles a credential) a short written checklist exists. The author runs it when the diff touches that class.
6. The description. The change description has a line for the own review: how many rounds, what was found and fixed, or "not run". A missing line is a finding of the early checks.
7. The push. Only then the first push. The pipeline runs its own checks and its own independent review; nothing of the author's review is counted as a verdict.
8. The measure. The share of first pushes that were blocked by the review or red on a check that could have run locally is counted per week, and the command is extended when a class of red repeats.

## How to check [[how_to_check: text]]

Count the first pushes blocked by the pipeline's review or red on a check that could have run locally. Read change descriptions for an own-review line with rounds and findings. Compare the local pre-push script with the list of pipeline jobs.

## Propose [[propose: text]]

A pre-push rule with reviewers per concern (contract, correctness, pipeline, security, tests) and one script that runs the touched tests plus every structural guard. Require its result, or "not run", in the description. Keep the review in the pipeline.

## References [[references: [Reference]]]

### pip [[pip]]

- url: https://github.com/pypa/pip/tree/26.3
- stack: Python, GitHub Actions
- look_at: noxfile.py, .github/workflows/ci.yml, .pre-commit-config.yaml

The pipeline jobs call the same named sessions a developer runs locally, and the lint session runs one hook configuration with pinned versions; the workflow file named here does not run the lint session. Does not show a pre-push step, the author's own review or the line in the description.

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby and JavaScript, GitLab CI
- look_at: lefthook.yml, scripts/lint-doc.sh, .gitlab/ci/docs.gitlab-ci.yml

A pre-push hook runs the linters on the changed files, and the pipeline's documentation job calls the same script a person runs locally. The hook covers a part of the pipeline's jobs, not all of them.

### zuul [[zuul]]

- url: https://opendev.org/zuul/zuul/src/tag/14.3.0
- stack: Python, Zuul
- look_at: noxfile.py, .zuul.yaml

The pipeline jobs are thin wrappers that name a session defined in the repository, so the local command and the job are the same. Does not show any step before the push.

# A documentation check reports nothing for valid references [[docs_check_silent_on_valid_references: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#never_failing_check_is_reviewed]]

## Statement [[statement: text]]

The documentation check reports nothing for a reference that is valid. Old findings that were accepted sit in a baseline, so every finding the check prints is new and real.

## Why [[why: text]]

A check that prints many false findings is not read. The real finding is lost among them, and the check is switched off. A check that fails on old, accepted findings blocks every change for something its author did not do.

## Needed when [[needed_when: text]]

A documentation check runs on every change. A new repository with no such check does not need this practice.

## Checks [[checks]]

### Silent on valid references [[silent_on_valid: text]]

The documentation check reports nothing for valid references.

### Baseline for accepted findings [[baseline_for_accepted: text]]

Accepted old findings sit in a baseline file, and the check fails only on findings outside it.

## Example [[example: text]]

How it works when it is good:

1. What the check reads. The check parses the documents and collects references of known kinds: paths to files, links to other documents and their headings, names of commands or settings. Each kind has its own rule for what "valid" means.
2. What it does not guess. A string that only looks like a path (a test identifier, an example in a code block, a placeholder) is not checked as a path. The parser decides by where the string stands and what marks it carries, and the kinds it skips are listed.
3. The first run on a repository. The check runs on the whole tree and its findings are read by a person or an agent, one class at a time. A class of false findings is a defect of the parser and is fixed in the parser.
4. The baseline. Findings that are true but accepted for now are written to a baseline file in the repository, one line each. The check fails only on a finding that is not in the baseline.
5. The baseline only shrinks. When a baselined finding is fixed, the check says that the line is no longer needed and fails until it is removed, so the file does not keep stale entries. Adding a line needs a reason in the change.
6. The check on its own samples. The repository holds a few planted broken references and a few tricky valid ones as fixtures. The check's own test expects exactly the planted ones to be reported.
7. Before it blocks. Before the check becomes blocking, it is run once on the whole tree and the count of findings that are not real is taken. It goes live when that count is zero.
8. The message. Each finding names the file, the line, the reference and the rule it broke, so the author can fix it without reading the checker.

## How to check [[how_to_check: text]]

Run the check on the repository and count the findings that are not real. Look for a baseline file and see whether it holds entries that are already fixed.

## Propose [[propose: text]]

Fix the parser for the false class. Put accepted findings in a baseline and fail only on what is outside it.

## Recommended [[recommended: text]]

The baseline can only shrink: the check fails when an entry of the baseline no longer produces a finding, until the entry is removed.

Each accepted finding carries its reason and the number of its issue next to it.

Findings are shown on the lines the change touches, so the author sees only what the change brought.

## References [[references: [Reference]]]

### cpython [[cpython]]

- url: https://github.com/python/cpython/tree/v3.15.2
- stack: C and Python with Sphinx, GitHub Actions
- look_at: Doc/tools/.nitignore, Doc/tools/check-warnings.py, .github/workflows/reusable-docs.yml

A baseline file lists the documents with accepted old warnings; the check fails when a clean document gets a warning and when a listed one has none left. Does not show a count of false findings.

### rust [[rust]]

- url: https://github.com/rust-lang/rust/tree/1.100.0
- stack: Rust, GitHub Actions
- look_at: src/tools/linkchecker/main.rs

The link checker holds its accepted findings as a list per file and link inside its source, each group with a comment, some with an issue. Stale entries are not detected.

# A step merged into a feature branch gets light checks only [[feature_branch_steps_get_light_checks: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#cheap_checks_before_costly]]
- differs_from: [[#tests_selected_by_diff]]

## Statement [[statement: text]]

A step merged into a feature branch gets light checks only. The expensive checks and the person's approval come once, on the merge of the feature branch into the default branch.

## Why [[why: text]]

Work built in many steps on a feature branch does not run in production until the branch merges. If every step pays the full price, a design of many steps costs as many approvals by a person and as many runs of the longest checks, and green steps sit for hours waiting for a click on code that ships nowhere yet. The full price buys something only at the point where the code reaches the default branch.

## Needed when [[needed_when: text]]

A design is built in many steps on a feature branch, and that code does not run in production before the branch merges. A repository where every change goes straight to the default branch does not need this practice.

## Differs [[differs: text]]

`tests_selected_by_diff` selects tests by the diff of any change. This practice lightens the set of checks by where a step merges.

## Checks [[checks]]

### Steps need tests and review only [[steps_tests_and_review: text]]

A step merged into a feature branch needs the tests and the automated review only.

### Expensive checks once [[expensive_once: text]]

The expensive checks run once, on the merge into the default branch.

### Approval once [[approval_once: text]]

The person's approval is asked once, on the merge into the default branch.

### Rules and designs still wait [[rules_and_designs_wait: text]]

Changes to the rule configuration (what decides which checks a step gets) and to the folder of designs (the documents that record what was agreed) still wait for a person on the feature branch.

## Example [[example: text]]

How it works when it is good:

1. The branch. A design that takes many steps gets a feature branch. Each step is a small change that targets the feature branch, not the default branch.
2. The short list. The repository names, in its rule configuration, the checks a step needs: the tests the diff reaches, the document checks, the automated review. That is the whole list.
3. What a step does not get. The long suites, the checks that re-run a model over past cases, and the person's approval are not asked on a step. A green step merges into the feature branch by itself.
4. What still waits. Two kinds of step are held for a person even there: a change to the rule configuration that decides what is checked, and a change to the folder of designs. A step cannot lighten its own checks or rewrite what was agreed.
5. The branch stays close. The feature branch takes the default branch in regularly, and the pipeline definition of the default branch applies to it, so the last merge is not a surprise.
6. The last merge. The merge of the feature branch into the default branch is one change. On it everything runs: the full suites, every expensive check, the automated review. The person approves once, looking at the whole.
7. What the person sees. The description of the last merge lists the steps, their items and what each added, so one approval is an informed one.
8. The count. Approvals and heavy jobs per step of the last design are counted: the target is zero on steps and one of each on the last merge.

## How to check [[how_to_check: text]]

Count the approvals and the heavy jobs per step of the last design that was built on a feature branch.

## Propose [[propose: text]]

A short list of checks for step changes, written in the rule configuration. The rule configuration and the folder of designs still wait for a person there. Everything runs on the merge into the default branch.

# A change that will get more commits stays a draft [[unfinished_change_stays_draft: Practice]]

- theme: [[#checks_ci]]
- differs_from: [[#factory:one_draft_change_per_item]]

## Statement [[statement: text]]

A change that will get more commits is a draft until its last commit is green.

## Why [[why: text]]

Where anything green merges, a change that is green after its first commit merges with only that commit. The rest of the work stays on the author's machine or is pushed to a branch that no longer has a change, and the item looks done. The fix that was "about to be pushed" then needs a change of its own that nobody planned.

## Needed when [[needed_when: text]]

An automatic merger or a person merges any green change, and authors add commits after the first green run.

## Differs [[differs: text]]

`one_draft_change_per_item` is about one change per item. This practice is that nothing merges half-done and no commit is left behind after a merge.

## Checks [[checks]]

### Draft until the last commit is green [[draft_until_last_green: text]]

A change that will get more commits is a draft until its last commit is green.

### Author reads the state before a push [[reads_state_before_push: text]]

Before each push the author reads whether the change is already merged.

### Leftover fix has its own item [[leftover_has_own_item: text]]

A fix left over after a merge has its own item and its own change.

## Example [[example: text]]

How it works when it is good:

1. The mark. A change is opened as a draft and stays one while the author knows of more commits to come. The code host and the merge automation do not merge a draft.
2. When the scope grows. An author who finds, on a ready change, that more is needed marks it draft again at once, before writing the next commit, so that a green run in between cannot merge it.
3. Ready is a statement. Marking the change ready says: every commit I plan is here and the newest one is green. The author says it once, after the last push.
4. Before every push. The author's push step first reads the state of the change on the code host. If the change is merged or closed, the push is refused with a message that says so.
5. A merged branch stays gone. The remote refuses a push that would create again a branch whose change has merged, or the branch is deleted on merge and the push step checks for that.
6. What is left over. If something did not make it into the merge, the author opens a follow-up item at once, with what is left, and a new change from the current default branch for it. No commit lives only on a local copy.
7. The sweep. At the end of work on an item, the author lists the commits in the working copy that are not on the remote. The list is empty or each commit is tied to an open change.
8. The count. Merged changes that had later local commits, and ready changes whose description, task list or linked item says more is planned, are counted per week; the target is none.

## How to check [[how_to_check: text]]

List the local commits in authors' and agents' working copies that are not on the remote. List the merged changes that had later local commits. Look for ready changes whose description, task list or linked item says more is planned.

## Propose [[propose: text]]

Mark the change draft as soon as its scope grows. Refuse a push to a merged branch. Open a follow-up item at once for what is left.

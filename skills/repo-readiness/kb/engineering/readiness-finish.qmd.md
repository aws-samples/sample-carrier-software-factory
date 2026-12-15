# Dependencies install in a fresh working copy with nobody at the keyboard [[clean_install_unattended: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#builds_from_fresh_copy]], [[#local_checks_match_pipeline]], [[#secrets_and_access_listed]]
- differs_from: [[#agent_can_run_tests_where_it_works]]

## Statement [[statement: text]]

From a fresh working copy, the documented command that installs the dependencies finishes with no manual step and with nobody at the keyboard.

## Why [[why: text]]

Every task of an agent starts in a new working copy, so the install runs on every task. An install that waits for an answer hangs a run that nobody watches. One that works only with a variable nobody wrote down works for the people who know it and for no one else. One that reaches hosts nobody listed fails on the first machine behind a stricter network, and the failure looks like the agent's.

## Needed when [[needed_when: text]]

An agent is to change the repository and prove its change. A repository with no dependencies to install still has this judged: the answer is then n/a, with the reason that nothing needs installing.

## Differs [[differs: text]]

`agent_can_run_tests_where_it_works` is about the agent's host: that it can run the tests, has space, and lists what was not run. This practice is about the repository: that its own documented install command needs no person and no unwritten knowledge.

## Checks [[checks]]

### Finishes with no manual step [[no_manual_step: text]]

From a fresh working copy, the dependency install command finishes with no manual step.

### The documented unattended command is the one judged [[documented_command: text]]

The command that finishes is the install command the repository documents for a run with nobody at the keyboard.

### No variable the docs do not name [[no_unnamed_variable: text]]

The install does not need a variable the docs do not name; an install that passes only with one is partial, and the report names the variable.

### Not refused by the host [[not_refused_by_host: text]]

The documented install is not refused by the host; when it is refused and works only another way, it is partial, and the report names the way.

### A failure of this machine only is told apart [[machine_only_failure: text]]

When the install fails because of this machine's network or host and works with the ecosystem's documented alternative, it is a pass with an environment note, and the alternative is written down.

### Time and outside hosts are recorded [[time_and_hosts_recorded: text]]

The time of the install is recorded, and so is every host outside the package registry that it reaches.

### The assumed runtime is recorded next to the pipeline's [[runtime_recorded: text]]

The runtime the docs assume (language version, interpreter, environment manager) is recorded next to the one the shared pipeline uses, and a mismatch is a finding against `local_checks_match_pipeline`.

## Example [[example: text]]

How it works when it is good:

1. The docs name one install command and say how to run it with nobody at the keyboard: which flag or variable turns prompts off.
2. A new working copy is made from the default branch, and that command is run in it with no input attached and under a time limit.
3. It ends with success. Nothing was typed, no file was copied in by hand, no tool was installed on the side.
4. Every variable the install needs is named in the docs, with a safe value for a run without real access.
5. Everything it downloads comes from the package registry. Where an install script clones a repository or fetches a file from another host, the docs list that host.
6. The docs name the runtime: language version, interpreter, environment manager. It is the one the shared pipeline uses.
7. Where the usual route can be closed on some machines, such as a package proxy, the docs name the ecosystem's alternative, a direct fetch or a mirror.

## How to check [[how_to_check: text]]

Find the install command in this order: the pipeline configuration, then the repository's own docs, then the package manifests. When they disagree, the pipeline wins and the disagreement is a finding. Make a fresh working copy of the default branch, run the documented unattended install in it non-interactively and under a time limit, and keep the log. A fresh working copy still sees user-level state: keep it out of the commands by pointing each tool at an empty configuration (a registry configuration in the home folder, a global hooks path, credentials in the environment). Otherwise this practice and `working_copy_clean_and_independent` pass on what the assessor's machine has. A shared package store or a browser cache may be used, and the report names which, because a fresh machine does not have them. Record the time, and any host outside the package registry it reaches (clones, downloads in install scripts). Record the runtime the docs assume next to the one the pipeline uses; a mismatch is a finding for `local_checks_match_pipeline`. Pass: it finishes with no manual step. Partial: it passes only with a variable the docs do not name (`CI=1` is a common one), and the report names the variable; or the documented install is refused by the host (a system-wide `pip install` on a managed Python) and works only another way (a virtual environment), and the report names the way. Pass with an environment note: it fails because of this machine's network or host (a package proxy that does not resolve here) and works with the ecosystem's documented alternative (a direct fetch, a mirror); the repository is not at fault, but write the alternative down, because pipeline runners can meet it too. Fail: it does not finish. The command and the docs are in the tree; the run is on the host.

## Propose [[propose: text]]

Document one unattended install command with its flag or variable. Name every variable it needs. List the hosts it reaches outside the registry. Name the runtime and make it the pipeline's. Where a managed host refuses the documented way, document the way that works.

# The project builds from the fresh working copy [[builds_from_fresh_copy: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#clean_install_unattended]], [[#working_copy_clean_and_independent]]
- differs_from: [[#release_artifact_built_in_ci]]

## Statement [[statement: text]]

The project builds from a fresh working copy, and every generator and packaging step that the shared pipeline runs counts as part of that build.

## Why [[why: text]]

A change that compiles and then fails a generator's check mode or a packaging step in the pipeline costs a round that the author could have seen locally. An agent that cannot build cannot run anything it changed, and it reports as done what it only read.

## Needed when [[needed_when: text]]

The repository has a step that compiles, generates code or packages: anything the shared pipeline runs to produce what is tested or shipped. It does not apply only when there is no such step at all.

## Differs [[differs: text]]

`release_artifact_built_in_ci` is about the pipeline building the release artifact on every default-branch run. This practice is about the same steps working from a fresh working copy on the author's side.

## Checks [[checks]]

### It builds [[it_builds: text]]

The project builds from the fresh working copy in which the dependencies were installed.

### Generators and packaging count [[generators_count: text]]

Every generator and packaging step the shared pipeline runs (code generation, the check modes of generators, release archives) runs from that working copy and passes.

### Not applicable only with no such step [[na_only_without_step: text]]

The practice is answered "does not apply" only when the repository has no build, generator or packaging step.

## Example [[example: text]]

How it works when it is good:

1. The docs name the build command, and it is the one the pipeline runs.
2. In the working copy where the install just finished, the build command ends with success.
3. Code generators run from the same working copy; their check mode, which fails when the generated files are stale, passes.
4. The packaging step that the pipeline runs, such as building the release archive, also runs locally and passes.
5. Nothing the build needs lives outside the working copy except shared stores that the docs name.

## How to check [[how_to_check: text]]

Take the build, generator and packaging commands from the pipeline configuration first, then the docs, then the manifests. Run each from the fresh working copy, under a time limit, and keep the logs. Pass: all of them pass. Partial: the build works only with a workaround, or part of the steps pass; name the workaround or the failing step. Fail: it does not build. Does not apply: only when there is no such step; say why. The commands are in the tree; the run is on the host.

## Propose [[propose: text]]

Document the build command and the generator and packaging commands the pipeline runs, each as it is run locally. Fix what stops them in a fresh working copy.

# The tests pass on the default branch [[tests_pass_on_default_branch: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#tests_same_on_second_run]], [[#one_fast_check_command]], [[#check_without_work_never_passes]]
- differs_from: [[#agent_can_run_tests_where_it_works]], [[#known_base_failures_listed_per_machine]]

## Statement [[statement: text]]

The documented test command passes on the default branch from a fresh working copy, runs the tests it claims to run, and does not depend on what the host happens to have.

## Why [[why: text]]

When the tests are red before a change, an agent cannot tell its own breakage from one that was already there, and it either stops on a failure that is not its own or learns to ignore red. A test command that runs nothing and reports success proves nothing and looks like proof. Tests that pass only because the author's machine has a font or a tool pass on that machine and fail for everyone else.

## Needed when [[needed_when: text]]

An agent is to change the repository and prove its change. A repository with no tests fails this practice; it is not set aside.

## Differs [[differs: text]]

`agent_can_run_tests_where_it_works` is about the agent's host being able to run the tests. `known_base_failures_listed_per_machine` accepts that some tests fail on the unchanged base on one machine and asks for a list. This practice is stricter and about the repository: the test command is named, passes on the default branch, and hides no skipped work.

## Checks [[checks]]

### Passes on the default branch [[passes_on_default: text]]

The test command passes on the default branch; when it fails there, the failing tests are recorded.

### The command is named [[command_named: text]]

A doc or a configuration file names the test command; when none does and it had to be found, the practice is partial.

### No call silently runs nothing [[nothing_silent: text]]

No obvious call of the tests silently runs nothing: zero tests, an exit code that hides it, or tests that skip themselves without a variable or a service and still report success; the skips are counted and each such call is recorded.

### A new test runs with no edit [[new_test_runs_unedited: text]]

The test command finds its tests by a rule, a folder or a name pattern, so a new test file runs with no edit to the command, to a script it calls or to the pipeline configuration. A command that lists its tests one by one by name fails this check.

### Host dependencies are named [[host_dependencies_named: text]]

When tests depend on the host (fonts, paths of the operating system, a locally installed tool), each dependency is named with what fails without it.

### Started programs were searched for [[binaries_searched: text]]

The tests and the tool configurations were searched for the programs they start, and where a container runtime is at hand the fast check was run once in the pipeline's image, so that a tool the assessing machine happens to have does not hide a dependency.

## Example [[example: text]]

How it works when it is good:

1. The docs and the pipeline configuration name one command for the full tests.
2. On the default branch, in a fresh working copy, it ends with success.
3. The runner prints how many tests ran, passed and were skipped. A run that collected no tests ends with an error, not with success.
4. The command collects every file under `tests/` whose name starts with `test_`; a new test file there runs on the next call with no other edit.
5. A test that needs a variable or a service and does not find it fails, or is reported as skipped with the reason; it is never counted as passed.
6. Tests start no program that the install did not bring. Where one is needed, a font, a system tool, a browser, the docs name it and say which tests fail without it.
7. The same command passes in the image the pipeline uses.

## How to check [[how_to_check: text]]

Find the test command: pipeline configuration, then docs, then manifests. Run it on the default branch in the fresh working copy, non-interactively and under a time limit. This practice is judged on that first run. If it fails, record which tests: these are red before any change. A test that passes on the first run and fails on a second one belongs to `tests_same_on_second_run`, which names it. If no doc or configuration names the command and you had to find it, it is partial. Record any obvious call that silently runs nothing: zero tests, an exit code that hides it, tests that skip themselves without a variable or service and still report ok; count the skips with the runner's verbose flag. Read how the command finds its tests, down to the script it calls and the pipeline job that runs it: a folder or a name pattern passes `new_test_runs_unedited`; a list of test files, scenes or suites by name fails it, and so does a pipeline job that names each test file. If tests depend on the host, name the dependency and what fails without it. A tool your own machine happens to have hides this: search the tests and the tool configurations for the programs they start (`subprocess`, `which`, `shutil.which`, the name of a pager or an editor, a linter that fetches its own runtime), and when a container runtime is at hand run the fast check once in the pipeline's image. Tests that need the public internet are recorded as a host dependency. Pass: the named command passes. Partial: it passes and had to be found, or passes for part; name the missing part. Fail: it does not pass, there are no tests, or it lists its tests by name, so a new test file runs only after an edit; name the file that holds the list. The command is in the tree; the run is on the host.

## Propose [[propose: text]]

Name the test command in the docs. Fix or record what is red on the default branch, as its own change, before agents work on the repository. Make an empty run an error. Rewrite a command that lists its tests by name so it finds them by a rule, the folder or the name pattern the listed tests already share, in the same file, and check that the rewritten command runs every test the list ran. Name each host dependency in the docs, or bring it with the install.

# A second run of the tests gives the same result [[tests_same_on_second_run: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#tests_pass_on_default_branch]], [[#working_copies_do_not_interfere]]
- differs_from: [[#tests_same_at_any_hour_and_host]]

## Statement [[statement: text]]

The tests, run a second time on the same commit in the same working copy, give the same result.

## Why [[why: text]]

A test that changes its result with no change in the code makes every red ambiguous. An agent that meets it either repeats runs until green, which hides real failures, or spends its task on a failure that is not its own.

## Needed when [[needed_when: text]]

An agent is to change the repository and prove its change with the tests.

## Differs [[differs: text]]

`tests_same_at_any_hour_and_host` names the causes a test must not depend on: the hour, the machine, a shared port. This practice is the direct observation: two runs, one after the other, are compared, whatever the cause of a difference.

## Checks [[checks]]

### Same result the second time [[same_result: text]]

The tests were run a second time, and every test has the same result as in the first run.

### Changed tests are listed [[changed_listed: text]]

Every test whose result changed between the two runs is listed.

## Example [[example: text]]

How it works when it is good:

1. The test command is run on the default branch in a fresh working copy and its results are kept per test.
2. It is run again in the same working copy, with nothing changed.
3. The two lists of results are compared test by test: the same tests pass, fail and skip.
4. A test that changed is named, and its cause is found: an order dependence, a clock, a leftover file, a port.
5. Until it is fixed it is marked as unstable in the repository, with the reason, so that nobody reads its red as their own.

## How to check [[how_to_check: text]]

Run the tests a second time in the same working copy and compare the per-test results with the first run. List any test that changed. Pass: the same result. Partial: the same result only with a workaround, such as a fixed order or a cleared folder between runs; name it. Fail: a test changed. The runs are on the host.

## Propose [[propose: text]]

For each test that changed, find the cause and fix it, or mark the test as unstable with its reason until it is fixed.

# One command runs lint and unit tests in under ten minutes [[one_fast_check_command: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#tests_pass_on_default_branch]], [[#local_checks_match_pipeline]], [[#cheap_checks_before_costly]]
- differs_from: [[#author_runs_pipeline_checks_before_first_push]]

## Statement [[statement: text]]

One command that the repository already has runs lint and unit tests in under 10 minutes and passes on the default branch.

## Why [[why: text]]

An agent checks its change many times before it pushes. With one fast command it does; with a list of commands in a doc it runs some of them, and with a slow one it stops running it. Every check skipped locally is paid for later with a round in the shared pipeline.

## Needed when [[needed_when: text]]

An agent is to change the repository and prove its change. A repository with no linter at all still needs one command for its tests.

## Differs [[differs: text]]

`author_runs_pipeline_checks_before_first_push` is about what the author does before the first push. This practice is about what the repository gives the author to do it with: one command, a time limit, green on the default branch.

## Checks [[checks]]

### One command the repository already has [[one_command: text]]

There is one command, which the repository already has, that runs lint and unit tests; a list of commands in a policy file or a doc is not one command, and a runner the assessor would write is a fix for the plan, not a pass.

### One call of the task runner counts [[runner_call_counts: text]]

One call of the repository's own task runner that selects its own existing targets counts as one command, and the reason why that selection is the fast one is written down.

### Under ten minutes [[under_ten_minutes: text]]

The command takes less than 10 minutes, and the time is recorded.

### A time near the limit is measured on a quiet machine [[near_limit_remeasured: text]]

When the time is within 20% of the limit and the machine was busy, it is measured once more when the machine is idle, or the load is recorded next to the time.

### Green on the default branch [[green_on_default: text]]

The command passes on the default branch; when it is red there, what is red is recorded.

### A chain that stops is run to its end [[chain_run_to_end: text]]

When the command is a chain that stops at the first red step, the remaining steps are run separately, so that the report says whether they pass.

### It covers every lint and unit-test step of the pipeline [[covers_pipeline_steps: text]]

The command covers every lint and unit-test step the shared pipeline runs on a change, including linters the pipeline runs that no local command does.

### A missing linter is a finding, not a pass by itself [[missing_lint_is_finding: text]]

A repository with no linter at all still has one command for its tests, and the missing lint is recorded as a finding.

## Example [[example: text]]

How it works when it is good:

1. The repository's task runner has one target for the fast check. It runs every linter and the unit tests, the same ones the shared pipeline runs on a change.
2. The docs and the entry point name it as the command to run before every push.
3. On the default branch it ends with success in under 10 minutes on an ordinary machine. The time is written next to the command.
4. Slow suites, integration and end-to-end tests, are not in it; they have a command of their own.
5. When a step is red the command goes on, or it prints which steps it did not reach, so one run shows everything that is red.
6. When the pipeline gets a new linter, the same change adds it to the fast check.

## How to check [[how_to_check: text]]

Look for the one command in the pipeline configuration, then the docs, then the manifests and the task runner's targets. One call of the repository's own task runner that selects its own existing targets (`tox run -e style,typing,py3.12`, `make lint test`) counts; write down why that selection is the fast one. Run it on the default branch in the fresh working copy on a quiet machine and record the time. It fails when: there is no such command (a list of commands in a policy file or a doc is not one command; a runner you would write is a fix for the plan, not a pass); it is slower than 10 minutes; it is red on the default branch. If the time is within 20% of the limit and the machine was busy with other work, measure once more when it is idle, or record the load next to the time; if the machine never becomes quiet, record the load next to every time and treat the times as upper bounds. If it is red, record what is red, as for the tests. If it is a chain that stops at the first red step (`lint && test`), run the remaining steps separately so the report says whether they pass. A repository with no linter at all still needs one command for its tests to pass; record the missing lint as a finding. Compare what it runs with every lint and unit-test step the pipeline runs on a change. When it fails only for lack of one command, use the chain of the repository's own lint and unit-test commands as the fast check when judging `working_copies_do_not_interfere`, and say so. Partial: it works only with a workaround you had to find; name it. The command is in the tree; the run is on the host.

## Propose [[propose: text]]

Add one target to the repository's own task runner that calls its existing lint and unit-test targets, in the repository's conventions. Move slow tests out of it. Name it in the docs. Fix or record what is red on the default branch.

# The working copy stays clean and depends on nothing outside itself [[working_copy_clean_and_independent: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#working_copies_do_not_interfere]], [[#builds_from_fresh_copy]]
- differs_from: [[#own_working_copy_per_worker]]

## Statement [[statement: text]]

After install, build and tests, the working copy is clean, nothing in it depends on the main clone, and nothing writes into the main clone.

## Why [[why: text]]

A build that changes tracked files or leaves new ones puts them into the agent's diff, and the change carries files nobody meant. A working copy that reads an ignored file from the main clone works on the machine of the person who made that file and nowhere else. One that writes into the main clone hands its state to every other working copy and to the person's own work.

## Needed when [[needed_when: text]]

An agent is to change the repository and prove its change. It is judged in a working copy made from a clone whoever works on the repository today, because that is where an agent works.

## Differs [[differs: text]]

`own_working_copy_per_worker` asks that each worker has a working copy of its own and takes no state from another. This practice is about what the repository's own install, build and tests do to that working copy and to the clone it came from.

## Checks [[checks]]

### Clean after install, build and tests [[clean_after: text]]

After the documented unattended install (the one `clean_install_unattended` is judged on), build and the tests, the working copy is clean: nothing tracked changed, and nothing new exists that is not ignored.

### Nothing depends on the main clone [[no_dependence_on_main: text]]

Nothing depends on the main clone: no absolute path into it, and no ignored file, such as a local environment file, that exists only there.

### Nothing writes into the main clone [[no_writes_into_main: text]]

Nothing writes into the main clone: no build cache under it, and no hooks written into the shared version-control folder.

### A shared cache is the only exception, and it is named [[shared_cache_exception: text]]

A cache that is meant to be shared and restores correctly, shown by the one-after-another check of `working_copies_do_not_interfere` passing, is allowed, and the report says where it lives.

## Example [[example: text]]

How it works when it is good:

1. Everything the install, the build and the tests write goes into folders the ignore file lists, inside the working copy.
2. After all three, the version control status of the working copy shows nothing: no tracked file changed, no new file that is not ignored.
3. Configuration that differs per machine comes from a documented variable or from an example file that is copied by a documented step; no code reads a file from another checkout.
4. No path in configuration or generated files is absolute.
5. Hooks, where the repository uses them, are installed per working copy, or their absence changes nothing the pipeline does not also check.
6. A cache that several working copies share on purpose lives outside every checkout, in a place the docs name, and a build that starts from it gives the same result as one that starts empty.

## How to check [[how_to_check: text]]

After the documented unattended install (the one `clean_install_unattended` is judged on), after the build and after the tests, run the status command of version control in the working copy (`git status`): it must be clean, with nothing tracked changed and nothing new that is not ignored. Search configuration and generated files for absolute paths and for reads of ignored files such as `.env` that exist only in the main clone. Look at the main clone before and after: a build cache under it, or hooks written into the shared `.git` folder, are writes into it. Exception: a shared cache that is meant to be shared and restores correctly (the one-after-another check of `working_copies_do_not_interfere` passes) is fine; say where it lives. When one cause fails this practice and that one, such as a build cache in the main clone, describe it once here and point to it from there. Pass: clean and independent. Partial: only with a workaround; name it. Fail: otherwise. The run is on the host.

## Propose [[propose: text]]

Add what the build leaves to the ignore file, or stop the build from changing tracked files. Replace absolute paths and reads from the main clone with a documented variable or an example file. Move caches out of the main clone into a named shared place or into the working copy.

# Working copies do not interfere with each other [[working_copies_do_not_interfere: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#working_copy_clean_and_independent]], [[#services_start_per_working_copy]], [[#tests_same_on_second_run]]
- differs_from: [[#own_working_copy_per_worker]], [[#test_environment_one_run_at_a_time]]

## Statement [[statement: text]]

Two working copies of the repository give the same results as one alone, whether they run their checks at the same time or one after another.

## Why [[why: text]]

Several agents work on one machine, each in its own working copy, and each new task starts in a fresh one after others have built. When two runs share a port, a database, a temporary file or a build cache, one of them fails or, worse, passes on the other's output. The failure appears only under load, cannot be repeated alone, and is blamed on the change that happened to be running.

## Needed when [[needed_when: text]]

An agent is to change the repository and prove its change. It is judged with two working copies whoever works on the repository today, because a second worker or a second task is what an agent meets first.

## Differs [[differs: text]]

`own_working_copy_per_worker` is a rule for the workers: each has a working copy of its own. `test_environment_one_run_at_a_time` solves sharing by giving a shared environment to one run at a time. This practice asks more of the repository: its checks must not share anything, so that two working copies can run at once with no lock.

## Checks [[checks]]

### At the same time [[same_time: text]]

Two working copies that run the fast check together give, each of them, the result of a single working copy alone.

### One after another [[one_after_another: text]]

A fresh working copy that runs build and tests after another working copy already built gives the result of a single working copy alone.

### Integration and end-to-end tests at the same time [[integration_same_time: text]]

When integration or end-to-end tests exist, they were run in two working copies at the same time as well, with the result of a single working copy alone.

### Nothing shared is left unlooked at [[shared_things_looked_at: text]]

Ports, databases, names of service groups, temporary files and shared build caches were each looked at for a clash.

### A failure is classified [[failure_classified: text]]

When something fails, it is found out and recorded whether it is a race or shared state.

### Judged whatever the fast check shows [[independent_of_fast_check: text]]

The comparison is made against the single-working-copy result and does not need a green fast check; when the fast check stops at a red first step, build plus tests are used instead.

## Example [[example: text]]

How it works when it is good:

1. Every port a test or a started app uses is free at the moment it is taken, chosen by the run or handed in by a variable; none is fixed in the code.
2. A database, a queue or a group of containers that a run starts carries a name derived from its working copy, so two runs never address the same one.
3. Temporary files go into a folder made for the run, not to a fixed path.
4. A build cache is either inside the working copy or is one made to be shared: keyed by content, safe for two writers.
5. The proof is run both ways. Two working copies start the fast check at the same moment, and each ends as a single one does. Then a third, fresh one builds and tests after the others have built, and ends the same.
6. Integration and end-to-end tests, where ports, databases and process-id files clash most, get the same two-at-once run.
7. When a run differs, the cause is named as a race (the same thing taken at the same moment) or as shared state (something one run left for the next), because the fixes differ.

## How to check [[how_to_check: text]]

First record the result of a single working copy alone; every comparison is against it. Then check both ways, with a second working copy, whatever the fast check showed. At the same time: two working copies run the fast check together. One after another: a fresh working copy runs build and tests after another working copy already built; this is what an agent meets on every new task. Look at ports, databases, names of service groups (Docker Compose project names), temporary files, and shared build caches (turbo, nx, bazel, gradle, ccache). When integration or end-to-end tests exist, run them in two working copies at the same time as well: they are where ports, databases and pid files clash. This does not need a green fast check: it compares against the single-working-copy result; if the fast check stops at a red first step, use build plus tests. If something fails, find out whether it is a race or shared state. Before a check that needs a port, look at who listens on it; when something you did not start listens there, do not start the check and mark it "not run: the port is taken by another process". Pass: both ways give the single result. Partial: only with a workaround, or one way only; name it. Fail: a result differs. The runs are on the host.

## Propose [[propose: text]]

Take ports from a variable or let the system choose a free one. Derive the names of databases and service groups from the working copy. Use a temporary folder per run. Move a build cache into the working copy, or make it one that is safe to share and say where it lives.

# The local checks are the ones the shared pipeline runs [[local_checks_match_pipeline: Practice]]

- theme: [[#readiness_finish]]
- level: finish_change_and_verify
- blocking: true
- goes_with: [[#one_fast_check_command]], [[#default_branch_checks_run_on_changes]], [[#every_test_suite_blocks_in_ci]], [[#pipeline_size_and_honest_statuses_known]]
- differs_from: [[#author_runs_pipeline_checks_before_first_push]]

## Statement [[statement: text]]

The shared pipeline runs the checks on every change, and the commands run locally are the ones it runs, in the same runtime, or the difference is written down in the repository.

## Why [[why: text]]

With no pipeline, nothing checks a change before it merges, and "it passed for me" is all there is. With a pipeline that runs other commands or another runtime than the local ones, an agent proves its change locally and learns from a red pipeline, a round later, that it proved something else.

## Needed when [[needed_when: text]]

An agent is to change the repository and prove its change. A repository with no pipeline fails this practice; it is not set aside.

## Differs [[differs: text]]

`author_runs_pipeline_checks_before_first_push` is about the author's habit of running the pipeline's checks first. This practice is about whether that is possible and true: a pipeline exists on this code host, and the local commands and runtime are its own, or the difference is written.

## Checks [[checks]]

### The pipeline runs the checks on every change [[runs_on_every_change: text]]

A shared pipeline runs the checks on every change; no pipeline is a fail.

### This code host runs it [[this_host_runs_it: text]]

The pipeline is run by the code host that hosts this copy of the repository; pipeline files written for another code host show the intended checks and do not count.

### Local commands are the pipeline's [[same_commands: text]]

The commands run locally are the ones the pipeline runs, or each difference is written down in the repository. A check here is one that runs on every change and can fail it. A workflow that does not gate a change, such as a scan, a benchmark or a bot that runs on a schedule, after the merge, or on a change without being able to fail it, is not such a check: it is named as a finding under this practice and does not lower its grade.

### The same runtime [[same_runtime: text]]

The local runtime is the one the pipeline uses, or the difference is written down in the repository.

### The pipeline checks, it does not repair [[checks_not_repairs: text]]

Where a pipeline job repairs instead of checking, such as a job that commits lint fixes, the local command is the one an agent runs and the difference is recorded as a finding.

### How the runner runs jobs is known when services are needed [[runner_known: text]]

When the pipeline needs services, such as a database, the runner's executor and network mode are known.

## Example [[example: text]]

How it works when it is good:

1. The code host that holds the repository runs a pipeline on every proposed change, and its checks are required for a merge.
2. Each pipeline job calls a command of the repository: the same task-runner target a person or an agent calls locally. The pipeline file holds no check logic of its own.
3. The runtime, language version and tools, is pinned in one file that both the pipeline and the local set-up read.
4. Where the two must differ, such as a job that needs a secret or a larger machine, the docs say which check runs only in the pipeline and why.
5. The pipeline only checks. It does not commit fixes; a formatter runs in its check mode and fails.
6. Where jobs need a service, the docs of the pipeline say how the runner provides it: how a job reaches the service and on which network.

## How to check [[how_to_check: text]]

Read the pipeline configuration and list its checks and the commands they run. Compare them with the documented local commands, and compare the runtimes. Only a check that runs on every change and can fail it counts for `same_commands`: such a check with no local command and no written note of the difference makes the practice partial. A workflow that does not gate a change (a scan, a benchmark or a bot that runs on a schedule, after the merge, or on a change without being able to fail it) is named as a finding and does not lower the grade. Whether a workflow can fail a change is read from the pipeline files in the tree, from its trigger and from whether its job may fail without failing the pipeline; with access to the code host, also from the checks the code host requires. When the tree does not say and the code host was not read, the workflow is a finding, and the answer says "not read: needs the code host". Where commands are found in several places, the order is pipeline configuration, docs, manifests; when they disagree the pipeline wins and the disagreement is a finding. If the pipeline repairs instead of checking (an autofix job that commits lint fixes), the local command is what an agent runs, and the difference is a finding here. A runtime the docs assume that differs from the pipeline's is a finding here as well. No pipeline is a fail. A pipeline counts only if the code host hosting this copy runs it: workflows for another code host (GitHub Actions files in a GitLab project) show the intended checks, and this still fails. With access to the code host, read the project's pipelines, runners and merge settings through its interface, read only. When the pipeline needs services (a database), also find out how the runner runs jobs: its executor and network mode (a runner on the host network cannot reach a service by name, and ports may already be taken on its host); read it from the runner settings, or run a small probe job on a scratch branch and delete the branch. Without access, the practice is judged from the pipeline file in the tree: `runs_on_every_change` and `this_host_runs_it` are answered from that file (it is written for the code host that hosts this copy, and its rules start the checks on every change), and `runner_known` from what the file says of the runner and of the services it declares. The note "pipelines and settings not read: no access" is recorded with the evidence and names what someone with access has to read; it does not make a Check or the practice unknown. Pass: the pipeline runs on every change and the local commands and runtime are its own or the difference is written. Partial: for part of the checks; name the differences that are not written down. The pipeline file is in the tree; whether it runs, the runners and the merge settings are on the code host.

## Propose [[propose: text]]

Where there is no pipeline on this code host, add one that runs the repository's own install, build and fast check on every change. Make each job call the repository's command. Pin the runtime in one place. Write down every difference that must stay.

# One command starts the app on a chosen port [[app_starts_on_chosen_port: Practice]]

- theme: [[#readiness_finish]]
- level: finish_see_it_run
- goes_with: [[#services_start_per_working_copy]], [[#output_checked_by_sight]], [[#end_to_end_tests_on_chosen_port]], [[#working_copies_do_not_interfere]]
- differs_from: [[#started_service_survives_session]]

## Statement [[statement: text]]

One command starts the app from a working copy on a port the caller chooses, and a page or a health endpoint answers there.

## Why [[why: text]]

An agent that cannot start the app proves its change by tests alone and never sees what a user sees. A fixed port lets one working copy start the app and makes every other one fail or, worse, talk to the first one's app and report on code it did not change.

## Needed when [[needed_when: text]]

The repository produces an app that is started: a server, a site, a program with a window. When the repository produces files instead of an app (images, documents, archives), this does not apply and `output_checked_by_sight` checks the files. A library with no app does not need this practice. A command-line tool with no server (it runs, prints and exits) is not an app that is started: this practice is n/a for it, with that reason.

## Differs [[differs: text]]

`started_service_survives_session` is about a service staying up after the agent's session ends. This practice is about starting the app at all, from a working copy, on a port of the caller's choice.

## Checks [[checks]]

### One command starts it [[one_command_starts: text]]

One command starts the app from a working copy.

### The port is the caller's choice [[port_chosen: text]]

The port is chosen by the caller, by a flag or a variable.

### Something answers [[answers: text]]

A page or a health endpoint answers on that port.

### The documented script takes the port [[documented_script_takes_port: text]]

The documented start script itself takes the port; when only a direct call to the underlying tool takes one, the practice is partial.

### Static files served on the chosen port count [[static_counts: text]]

When the app is static files, serving its folder with a static server on the chosen port counts as a pass.

## Example [[example: text]]

How it works when it is good:

1. The docs name one start command and the flag or variable that sets the port.
2. The services the app needs are started first, each named for the working copy.
3. The command is run from the working copy with a free high port.
4. Within a stated time a health endpoint, or the first page, answers on that port.
5. A second working copy starts the same app on another port at the same time, and both answer with their own code.
6. When the app is stopped, the port is free again and no process of it is left.

## How to check [[how_to_check: text]]

Start the services the app needs first (as `services_start_per_working_copy` describes, or with a workaround you name, such as a database you started yourself), then judge this on the app's own command. Pick a free high port and look at who listens on it before you start. Start the app under a time limit with no input attached, ask the page or the health endpoint, stop it by the process you started and nothing else, and confirm the port is free. Pass: one command, your port, an answer. Partial: only a direct call to the tool takes a port and the documented script does not. If the app is static files (a gallery, a site opened from disk), serving its folder with a static server on your port is a pass. Does not apply: the repository produces files instead of an app (images, documents, archives); a library with no app. Fail: it does not start, or only on a fixed port. The command is in the tree; the run is on the host.

## Propose [[propose: text]]

Make the documented start script read the port from a flag or a variable and pass it to the tool. Add a health endpoint where there is none. Name the command and the variable in the docs.

# What the project shows is opened and looked at by a program [[output_checked_by_sight: Practice]]

- theme: [[#readiness_finish]]
- level: finish_see_it_run
- goes_with: [[#app_starts_on_chosen_port]], [[#before_after_evidence_same_view]]

## Statement [[statement: text]]

What the project produces to be looked at can be opened without a person and captured: a headless browser opens the app and takes a screen, or a sample of the produced images is rendered and checked the way the repository itself checks them.

## Why [[why: text]]

A change to something a user looks at can pass every test and still look wrong. An agent that cannot capture a screen cannot see that, cannot show a reviewer what changed, and reports a fix it never saw.

## Needed when [[needed_when: text]]

Something the project produces is looked at: a page, a window, an image, an animation, a document. It does not apply only when nothing the project produces is looked at. A command-line tool with no server (it runs, prints and exits) is not an app that is started: this practice is n/a for it, with that reason.

## Checks [[checks]]

### A headless browser captures a screen [[browser_captures: text]]

A headless browser opens the app and captures a screen.

### The repository's own browser is used [[own_browser: text]]

When the repository's own dependencies bring a browser, that browser is the one used.

### Produced images are rendered and checked the repository's way [[images_checked: text]]

When the repository produces images or animations, a sample is rendered and checked the way the repository does it: its own output checks, or a comparison of frames or pixels.

### Not applicable only when nothing is looked at [[na_only_nothing_looked_at: text]]

The practice is answered "does not apply" only when nothing the project produces is looked at.

## Example [[example: text]]

How it works when it is good:

1. The repository's development dependencies bring a browser that runs without a window, and the docs name the command that fetches it.
2. The app is started on a chosen port from a working copy.
3. A short script opens a page in that browser, waits until it is drawn, and saves a picture of the screen.
4. The picture is kept next to the logs of the run, so a reviewer sees what the agent saw.
5. Where the product is pictures or animations, a sample is rendered by the product's own command and compared the way the repository's tests do it: against a kept frame, or pixel by pixel within a stated tolerance.

## How to check [[how_to_check: text]]

Start the app as in `app_starts_on_chosen_port`. Open it with a headless browser and capture a screen; use the browser the repository's own dependencies bring if it has one. If the repository produces images or animations, render a sample and check it the way the repository does (its own output checks, a frame or pixel comparison). Pass: the capture, or the rendered and checked sample, exists. Partial: only with a workaround, such as a browser you had to bring; name it. Does not apply: only when nothing the project produces is looked at. Fail: nothing can be captured. The run is on the host.

## Propose [[propose: text]]

Add a headless browser to the development dependencies and a short script that captures the first page. For produced images, add a command that renders a sample and compares it with a kept one.

# Services start from the repository, named per working copy [[services_start_per_working_copy: Practice]]

- theme: [[#readiness_finish]]
- level: finish_see_it_run
- goes_with: [[#working_copies_do_not_interfere]], [[#app_starts_on_chosen_port]], [[#secrets_and_access_listed]]
- differs_from: [[#test_environment_one_run_at_a_time]]

## Statement [[statement: text]]

The databases, queues and other services that the app or the tests need start from the repository, and each is named for the working copy that started it.

## Why [[why: text]]

A service that someone installed by hand exists on that person's machine and on no agent's. A service with a fixed name or a fixed port can be started by one working copy; the second fails to start it, or silently uses the first one's data and reports results that belong to other code.

## Needed when [[needed_when: text]]

The app or the tests need a service that is not part of the code: a database, a queue, a cache, a search index. A repository whose app and tests need no service has nothing to start, and this does not apply. A command-line tool with no server (it runs, prints and exits) is not an app that is started: this practice is n/a for it, with that reason.

## Differs [[differs: text]]

`test_environment_one_run_at_a_time` is for an environment that several runs must share and so take in turn. This practice removes the sharing: each working copy starts services of its own, so nothing has to be taken in turn.

## Checks [[checks]]

### They start from the repository [[start_from_repository: text]]

Every service the app or the tests need starts from the repository, with a definition kept in the tree.

### Named per working copy [[named_per_copy: text]]

Each started service is named per working copy; fixed container names or fixed ports are a fail, and they are a fail from reading alone.

### A status from reading is marked as such [[reading_marked: text]]

When the repository's way needs a system service that is not running on the assessing machine, the status is given from reading, the report says it was not run, and the system service is started only after asking.

### A pass from reading leaves an item for a person [[reading_leaves_item: text]]

A pass from reading counts toward the level, is marked as a pass from reading, and comes with an item for a person to run it once.

## Example [[example: text]]

How it works when it is good:

1. A file in the tree defines every service the app and the tests need: which image or program, which version, which settings.
2. One documented command starts them and one stops them.
3. The names of the containers, the network and the data volumes are derived from the working copy's folder or from a variable, never written as fixed text.
4. The ports the services publish are free ones chosen at start, or come from a variable; the app and the tests read them from the same place.
5. Two working copies start their services at the same time, and each app talks only to its own.
6. Stopping removes the services and their data of that working copy and nothing else.
7. Tests that start a service for themselves in a throwaway container follow the same rule.

## How to check [[how_to_check: text]]

Read how the repository starts its services (a Docker Compose file, test containers started by the tests). Read the names and the ports: fixed container names or fixed ports are a fail by reading. Then start them from a working copy and see that they are named for it. If the repository's way needs a system service that is not running here (a stopped container daemon), give the status from reading, say it was not run, and ask before starting the service; ask as well before installing anything system-wide. A pass from reading counts toward the level, marked as such, with an item for a person to run it once. Pass: they start from the repository, named per working copy. Partial: only with a workaround you had to find, or for part of the services; name it. Does not apply: there are no services to start. Fail: a service must be set up by hand, or its name or port is fixed. The definition is in the tree; the run is on the host.

## Propose [[propose: text]]

Put the service definitions into the tree. Derive names from the working copy and take ports from a variable or let the system choose. Document the start and stop commands.

# End-to-end tests run against the app on a chosen port [[end_to_end_tests_on_chosen_port: Practice]]

- theme: [[#readiness_finish]]
- level: finish_see_it_run
- goes_with: [[#app_starts_on_chosen_port]], [[#output_checked_by_sight]], [[#e2e_passes_on_this_runs_evidence]]
- differs_from: [[#fakes_per_change_live_per_release]]

## Statement [[statement: text]]

End-to-end tests exist and run against an app started from the working copy on a port the caller chooses.

## Why [[why: text]]

Unit tests prove the parts. Only a test that goes through the started app proves that the parts work together as a user meets them. End-to-end tests with a hardcoded port can run in one working copy at a time and, when another app holds that port, test the wrong app and pass.

## Needed when [[needed_when: text]]

The repository produces an app that is started. A library with no app does not need this practice, and its tests against a server inside the test process belong to `tests_pass_on_default_branch`. The practice counts for the level `finish_see_it_run` only when the project has a user interface, anything a user looks at in a browser or a window; for an app without one it is still judged and reported. A command-line tool with no server (it runs, prints and exits) is not an app that is started: this practice is n/a for it, with that reason.

## Differs [[differs: text]]

`fakes_per_change_live_per_release` is about which outside services a suite talks to, fakes or live ones, and how often. This practice is about the tests going through the project's own started app, on a port that is not fixed.

## Checks [[checks]]

### They exist [[exist: text]]

End-to-end tests exist.

### They run against the app on the chosen port [[run_on_chosen_port: text]]

They run and pass against an app started on the port the caller chose; tests that start or serve the app themselves on a free port, or in memory, with no fixed port, also pass.

### No hardcoded port [[no_hardcoded_port: text]]

No test fails only because a port is hardcoded; when some do, the practice is partial and the files are named.

### A web app's tests over its protocol count [[http_tests_count: text]]

For a web app, tests that call a started server over its protocol count as end-to-end tests.

### A user interface has one browser test [[one_browser_test: text]]

When the project has a user interface, at least one test drives it in a browser, or the screen capture of `output_checked_by_sight` is scripted as a test.

### A need for the public internet is recorded [[internet_recorded: text]]

Tests that need the public internet still count, and the dependency is recorded like a host dependency of the tests.

## Example [[example: text]]

How it works when it is good:

1. The end-to-end suite has its own command, named in the docs.
2. It reads the address of the app from a variable, or it starts the app itself on a port the system gives it. No port is written in a test file.
3. For a web app, some tests call the server's endpoints and check the answers; at least one opens the interface in a browser, does what a user does, and checks what is shown.
4. The suite passes from a fresh working copy with the app on a port chosen for that run, while another working copy does the same on another port.
5. A test that needs a live address on the internet is marked, and the docs say which ones and what they need.

## How to check [[how_to_check: text]]

Find the end-to-end tests. Start the app as in `app_starts_on_chosen_port`, on the port you chose, and run them against it. Tests that start or serve the app themselves on a free port, or in memory, with no fixed port, also pass. Search the test files for port numbers: tests that fail only because a port is hardcoded make this partial; name the files. A fixed port is recorded here also when the check could not be run because another process holds that port. For a web app, HTTP tests against a started server count; the user-interface part of the level also needs one browser test (or the screen capture scripted as a test). Tests that need the public internet (live addresses) still count; record the dependency like a host dependency under `tests_pass_on_default_branch`. A library with no app: `app_starts_on_chosen_port`, `output_checked_by_sight`, `services_start_per_working_copy` and this practice do not apply, and its HTTP tests against an in-process server belong to `tests_pass_on_default_branch`. Pass: they exist and pass on your port. Fail: there are none, or they do not run. The tests are in the tree; the run is on the host.

## Propose [[propose: text]]

Read the app's address from a variable in every end-to-end test and remove hardcoded ports. Where there is a user interface and no browser test, script the screen capture as the first one.

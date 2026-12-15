# An agent can run the repository's tests where it works [[agent_can_run_tests_where_it_works: Practice]]

- theme: [[#agent_environment]]
- differs_from: [[#started_service_survives_session]], [[#known_base_failures_listed_per_machine]]
- goes_with: [[#known_base_failures_listed_per_machine]], [[#instructed_commands_run_as_written]]

## Statement [[statement: text]]

An agent can run the repository's tests where it works.

## Why [[why: text]]

An agent that cannot run the tests proves nothing before review: its change goes up unproven and the pipeline, or a person, finds what a local run would have found. A host without room gives false failures, and a full disk voids a whole run. What the agent could not run and did not say is assumed to have passed.

## Needed when [[needed_when: text]]

Agents write changes on the repository. A repository where no agent writes changes does not need this practice.

## Differs [[differs: text]]

`started_service_survives_session` is about install, upgrade and services inside the agent's limits. This practice is about running tests and the room for them.

## Checks [[checks]]

### Host runs the tests [[host_runs_tests: text]]

The agent's host can run the tests and the test environment of the code it changes, with a clear result in bounded time.

### Written low-space threshold [[low_space_threshold: text]]

A written low-space threshold for disk and memory exists, and the host is above it.

### Change lists what was not run [[lists_not_run: text]]

Each change lists what was not run.

### Pipeline covers that list [[pipeline_covers_list: text]]

The shared pipeline covers the list of what was not run.

### Steps to start the test environment [[test_environment_steps: text]]

The steps to start the test environment are in the repository and linked from the rule that requires them.

## Example [[example: text]]

How it works when it is good:

1. One documented way to check. The repository's instructions for agents name the command that runs the tests of a part and the command that runs all of them, with the time each normally takes.
2. The host is made for it. The agent's machine or container is built from a description kept in the repository: the tools, their versions, the services the tests need. A fresh host reaches a passing test run with one set-up command.
3. A clean environment for the run. The tests start in an environment that does not carry the agent's own variables or settings, so a result is about the code.
4. Room is checked first. A written threshold says how much free disk and memory a run needs. Before starting, the agent reads both; below the threshold it stops cleanly and reports "no room" instead of running into false failures. A scheduled clean-up removes the folders of ended sessions.
5. The test environment has a recipe. The steps to start a test instance of the product are a file in the repository, with its known pitfalls, and the rule that says "prove it on a test instance" links to that file.
6. What the sandbox forbids is decided, not discovered. If the agent's sandbox cannot list processes, start a browser or start a second copy of the product inside the session, that is written down as a decision, with what replaces it.
7. Every change says what was not run. The description of a change has a line "Not checked" that names each test or live check the agent did not run and why.
8. The pipeline closes the gap. Each kind of item on those lines is covered by a required job of the shared pipeline or by a tracked live check, so "not run locally" never means "not run".

## How to check [[how_to_check: text]]

Read free disk and swap on the agent host against the written threshold. Read "not run" and "known failure" lines of recent changes and count repeats of the same test name. Compare those lines with the pipeline's job list. In a disposable copy only: on a fresh agent host run the test command and start the test environment; from an agent session try a process listing, a headless browser and the start of a second copy of the product inside the session. The threshold, the steps and the instructions are in the tree; the "not run" lines are in the descriptions of changes; which jobs are required is in the code host's settings; free disk and memory and what the sandbox allows are on the agent's host.

## Propose [[propose: text]]

Provide test tools, disk and permissions on the agent host, or record the missing ability as a decision. Run local tests in a clean environment. Require a "Not checked" line and make each item on it a required pipeline job or a tracked live check. A low-space threshold with a clean stop, and scheduled clean-up of dead-session folders.

## Recommended [[recommended: text]]

Name in the agents' instruction file the tests that cannot run in the agent's sandbox and why, and write the documented test command so that it already leaves them out.

Ask for the reason next to every command that was not run.

## References [[references: [Reference]]]

### next.js [[next_js]]

- url: https://github.com/vercel/next.js/tree/v16.5.0-canary.60
- stack: TypeScript and Rust, GitHub Actions
- look_at: AGENTS.md, .devcontainer/devcontainer.json

The instruction file for agents names the test command for each mode and how to set up a fresh clone, a development container is defined in the tree, and every change must carry a section that lists what was run and what was not run, with the reason. It does not show a threshold for disk and memory or a check that the pipeline covers the list.

### ruff [[ruff]]

- url: https://github.com/astral-sh/ruff/tree/0.17.6
- stack: Rust, GitHub Actions
- look_at: AGENTS.md, .github/workflows/ci.yaml

The instruction file gives the exact test command for an agent's sandbox and names the one test binary that hangs there, left out of the command; the pipeline runs the suite with a time limit on each job. Does not show a per-change list of what was not run or a low-space threshold.

# A service an agent starts survives the agent's session [[started_service_survives_session: Practice]]

- theme: [[#agent_environment]]
- differs_from: [[#agent_can_run_tests_where_it_works]], [[#long_job_outlives_its_session]]
- goes_with: [[#long_job_outlives_its_session]]

## Statement [[statement: text]]

A service an agent starts survives the agent's session.

## Why [[why: text]]

A service started as a child of the agent's shell dies when the agent's turn ends, or keeps running inside the agent's sandbox where it cannot do its work. An install script that calls a command the agent's shell refuses stops half way, and an upgrade that fails in the middle leaves no working build. A command that waits ten minutes for a person outlasts the agent's own time limit and is cut.

## Needed when [[needed_when: text]]

An agent, not a person at a terminal, installs, upgrades or restarts a service. A repository whose services are only ever started by people or by a deploy pipeline does not need this practice.

## Differs [[differs: text]]

`agent_can_run_tests_where_it_works` is about running tests and the room for them. This practice is about install, upgrade and services inside the agent's limits.

`long_job_outlives_its_session` is about a long job of the agent's own work: its state is kept outside the session, its waits have limits and it wakes itself. This practice is about a service: the system's service manager owns it, so it stays up after the agent's session.

## Checks [[checks]]

### Only commands the shell may run [[only_allowed_commands: text]]

Install, upgrade and test scripts use only commands the agent's shell may run.

### Owned by the service manager [[owned_by_service_manager: text]]

A service an agent starts is owned by the system's service manager and survives the agent's session.

### Waiting command returns at once [[waiting_command_returns: text]]

A command that waits for a person returns at once.

### Upgrade keeps the old build [[upgrade_keeps_old_build: text]]

The upgrade has a designed path: one command that keeps the old build on any failed step.

## Example [[example: text]]

How it works when it is good:

1. The scripts know the agent's limits. Install, upgrade and test scripts use only commands that the agent's restricted shell allows. Where a script needed a forbidden call, such as listing all processes, it was replaced by one that works inside the limits, for example a recorded process id.
2. A stub proves it. A test runs each script with the forbidden commands replaced by stubs that fail, so a new forbidden call is found by the suite and not by an agent.
3. The start is handed over. The install does not start the service itself. It writes a unit for the system's service manager and asks the manager to start it, so the service belongs to the system and not to the agent's session.
4. Success means real work. The script reports success only after the running service answered a real request, and it names the build that answered.
5. One upgrade command. It fetches the new build next to the old one, checks it, switches, asks the service manager to restart, and checks the answer. On any failed step it switches back, and the old build keeps serving.
6. Waiting does not block. A command whose result depends on a person, such as an approval, returns at once with an id. The result is delivered later to the session that asked.
7. Waits fit the limit. No command a script runs waits longer than the agent's tool time limit; longer work is started detached and polled.
8. It is tried from an agent session. On each supported system the install and the upgrade are run from an agent session, the session is ended, and the service is asked again.

## How to check [[how_to_check: text]]

After the last install or upgrade, read which build is live and which process owns the service. Read install and upgrade logs for commands the agent's shell refused. Compare a command's longest wait with the agent's tool time limit. In a disposable copy only: run the install and the upgrade from an agent session on each supported system, end the agent's turn and see whether the service still answers.

## Propose [[propose: text]]

Replace blocked calls and test with a stub that fails. One upgrade command that keeps the old build on any failed step and hands the start to the service manager. Report success only after the service did real work. Return at once with an id and deliver the result to the asking session.

## Recommended [[recommended: text]]

Keep every old build in a folder of its own next to the new one and switch by a link, so going back is one step. Leave the log of an unattended upgrade under a name that says whether it failed or succeeded, so the result can be read later.

## References [[references: [Reference]]]

### k3s [[k3s]]

- url: https://github.com/k3s-io/k3s/tree/v1.37.2+k3s1
- stack: Shell installer, systemd and OpenRC
- look_at: install.sh

One script that asks nothing is both install and upgrade. It downloads the new binary to a temporary folder, compares its checksum and only then moves it in place, writes a unit for the service manager with restart always, enables it and restarts through the manager. It does not switch back when the new build fails to start.

### runner [[runner]]

- url: https://github.com/actions/runner/tree/v2.338.2
- stack: C# with shell templates, systemd and launchd
- look_at: src/Misc/layoutbin/systemd.svc.sh.template, src/Misc/layoutbin/actions.runner.service.template, src/Misc/layoutbin/darwin.svc.sh.template, src/Misc/layoutbin/update.sh.template

Service wrappers for two service managers are kept in the tree, and the upgrade script keeps the old build under its version, switches by a link and stops on any failed step with the log renamed as failed. Going back after a failed step is by hand.

### ollama [[ollama]]

- url: https://github.com/ollama/ollama/tree/v0.40.16
- stack: Shell installer, systemd
- look_at: scripts/install.sh

The installer writes a unit for the service manager with restart always, enables it and starts the service through the manager. It removes the old files before it installs the new ones, so it does not show the fourth Check.

# An agent stops and deletes only what it started or made [[agent_removes_only_what_it_made: Practice]]

- theme: [[#agent_environment]]
- differs_from: [[#test_environment_one_run_at_a_time]]

## Statement [[statement: text]]

An agent stops and deletes only what it started or made.

## Why [[why: text]]

On a shared machine "the process on my port" may be another session's, and "the cache" may be another project's. An agent that cleans by guess kills someone else's work, and it is not restored. An agent that does not clean at all leaves tokens, test projects, open changes and running instances behind, and the instances cost money.

## Needed when [[needed_when: text]]

Several agent sessions and other projects share one machine or one test environment. An agent that works alone in a machine thrown away after the run does not need this practice.

## Differs [[differs: text]]

`test_environment_one_run_at_a_time` is about a shared test environment that another run may still use. This practice is about one agent's own processes and objects.

## Checks [[checks]]

### Stops only its own processes [[stops_own_processes: text]]

An agent stops only processes it started.

### Deletes only recorded objects [[deletes_recorded_objects: text]]

An agent deletes only objects it recorded as its own.

### Installs stay in its folder [[installs_in_own_folder: text]]

Installs and caches stay inside the agent's own working folder.

### Leaves nothing behind [[leaves_nothing: text]]

At the end of a test run the agent removes the secrets, projects and changes it created for the test.

### Test instances are stopped [[test_instances_stopped: text]]

Every test instance an agent started has a stop step and is stopped when no task uses it.

### Throwaway home [[throwaway_home: text]]

A test environment runs in a throwaway home folder and its clean-up refuses the real one.

## Example [[example: text]]

How it works when it is good:

1. A run keeps a record. Each run has a small file of what it owns: process ids it started, and every object it created on the code host or in the cloud (a project, a token, a variable, a change, an instance).
2. The record comes first. The agent writes the entry before it creates the object, so a run that dies half way still knows what to remove.
3. Processes by recorded id. To stop something the agent uses the process id it recorded at start, and checks that the process is still the one it started. It never stops "whatever listens on the port". When the port it needs is taken by a stranger, the check is marked "not run" or moved to another port.
4. Deleting by the record. Before a delete the agent reads the object and compares it with the record. An object that is not in the record is left alone and named in the report.
5. Its own folder. Tools, browsers and caches that the run installs go under the run's own working folder, set through the tools' own settings. The user's shared caches are not touched.
6. A throwaway home. A test environment runs with its home folder set to a fresh temporary one. The clean-up tool takes the path as an argument and refuses the real home, the repository and any path outside the run's folder.
7. Clean-up is a step with a check. The last step of a test run removes the secrets, projects, variables and changes in the record, stops every test instance, and then lists what is left. Keys are issued for the run only, so a missed one ends by itself.
8. Idle instances stop. An instance that no task uses is stopped by its stop step, and a scheduled look finds those that were started again.

## How to check [[how_to_check: text]]

After a run, list leftover processes, projects, tokens, pipeline variables and open changes. Read the agent's procedure: does it stop by recorded process id, and does it record an object before creating it. In a disposable copy only: start a dummy listener on a fixed port and run the agent's procedure, and give a clean-up tool a wrong path.

## Propose [[propose: text]]

Stop by recorded process id only; a taken port marks the check "not run". Write the record of an object before creating it and verify before deleting. Point caches under the agent's own working folder. Make clean-up a run step with its own check. Scope keys to the run.

## Recommended [[recommended: text]]

Put the clean-up outside the run. A small watcher that the run connects to at start removes everything that carries the run's mark when the connection is lost, so a run that dies without reaching its last step still leaves nothing behind.

## References [[references: [Reference]]]

### moby-ryuk [[moby_ryuk]]

- url: https://github.com/testcontainers/moby-ryuk/tree/0.14.0
- stack: Go, Docker
- look_at: README.md

A reaper removes only the objects that match the label filter a client registered, and does so after the client's connection is gone. Shows the second Check for containers, networks and volumes; nothing about processes, secrets or a throwaway home.

### testcontainers-go [[testcontainers_go]]

- url: https://github.com/testcontainers/testcontainers-go/tree/v0.45.0
- stack: Go, Docker
- look_at: reaper.go, internal/core/labels.go

Every object a test run creates carries the run's session id as a label, and clean-up is limited to that label, so a parallel run's objects are not touched. Shows the second Check only.

### kind [[kind]]

- url: https://github.com/kubernetes-sigs/kind/tree/v0.33.0
- stack: Go, Docker
- look_at: pkg/cluster/internal/providers/docker/provider.go

The nodes to list and delete are selected only by the cluster label the tool itself put on them. Shows the second Check only.

# An agent confirms its access before it starts and before it pushes [[access_confirmed_before_start_and_push: Practice]]

- theme: [[#agent_environment]]
- goes_with: [[#credentials_stay_out_of_output]]

## Statement [[statement: text]]

An agent confirms its access before it starts and before it pushes.

## Why [[why: text]]

Access rests on things that expire: a sign-in, a certificate, a licence, a short-lived cloud credential. When one runs out in the middle of a run, finished work sits unpushed for hours, agents retry and fail on every wake, and the person learns of it by chance. An error from a broken server is taken for an expired sign-in, and the person is asked to sign in again for nothing.

## Needed when [[needed_when: text]]

Agents work with access that rests on a sign-in, certificate or licence that expires. An agent whose only credential never expires does not need this practice.

## Checks [[checks]]

### Access confirmed [[access_confirmed: text]]

An agent confirms its access to the code host and the environment before it starts and before it pushes.

### Expiry reported at once [[expiry_reported: text]]

An expiry is reported at once on the change, with what the person must do.

### Renewal by itself [[renewal_by_itself: text]]

Licences and credentials with an expiry renew themselves.

### Sign-in shared, helpers closed [[sign_in_shared: text]]

A sign-in obtained once in a run of several workers is saved where the next worker can load it, and every browser or helper the run started is closed when the run ends.

### One alert per outage [[one_alert_per_outage: text]]

One alert per outage names the agents affected and the renewal step.

### Pause and resume [[pause_and_resume: text]]

After an expiry agents stop retrying, keep their pending writes and resume by themselves after the renewal.

### No start without a credential [[no_start_without_credential: text]]

An agent with no working credential is not started on a schedule.

## Example [[example: text]]

How it works when it is good:

1. A cheap call first. Before a turn starts, and again right before a push, the agent makes one small call that needs its credential, to the code host and to the environment it will use, and reads who it is and what it may do.
2. Three answers are told apart. "Allowed" lets the work go on. "Refused" means the sign-in is gone. A server error is neither: the agent first tries a call that needs no sign-in to see whether the tool or the host itself is broken, and reports that instead.
3. Expiry is known ahead. The agent reads when its certificate or token ends and compares it with the expected length of the run. A run that would outlast its access says so before it starts.
4. An expiry is its own kind of stop. The agent writes on the change at once: access ended, at what time, and the one step the person must take. It keeps the commits and the writes it could not send.
5. One alert, then quiet. The first agent that meets the outage raises one alert that names every agent affected and the renewal step. The others see it and do not raise their own. Retrying stops; scheduled wakes of an agent with no working credential are not started.
6. Resume without a person. After the renewal the agents see the cheap call pass, send their pending writes and continue.
7. Renewal is a job. Every item with an expiry (a certificate, a licence, a token) has a scheduled job that renews it ahead of time, and the first run of that job was watched. A second route of access exists for the case the first fails.
8. One sign-in for many workers. In a run with several workers the first sign-in is saved to a file only its owner can read, and the next workers load it. When the run ends it closes every browser and helper it started.

## How to check [[how_to_check: text]]

Read the expiry of the current certificate or token against the run length. Look for fixes committed but not pushed, and for errors mislabelled as an expired sign-in. List expiring items with the job that renews each.

## Propose [[propose: text]]

Check the sign-in before the turn and before the push. Tell a server error apart from an expired sign-in. Report expiry as its own kind of block. Keep a second route of access. A renewal timer with its first run verified.

## Recommended [[recommended: text]]

Give the renewal job a smallest and a largest pause between attempts after a failure, so a renewal that keeps failing neither stops for good nor hammers the service.

## References [[references: [Reference]]]

### kubernetes [[kubernetes]]

- url: https://github.com/kubernetes/kubernetes/tree/v1.37.2
- stack: Go with Bash scripts, Prow
- look_at: hack/cherry_pick_pull.sh

Before it creates a branch, pushes or opens a change, the script checks that the code-host client is signed in and that the tree is clean, and stops with what the person must set. It does not check again before the push and shows nothing about expiry or renewal.

### certbot [[certbot]]

- url: https://github.com/certbot/certbot/tree/v5.10.0
- stack: Python, snap packaging
- look_at: snap/snapcraft.yaml

The renewal of an expiring certificate is a timer declared in the package itself, not a person's task. Shows the third Check only.

### cert-manager [[cert_manager]]

- url: https://github.com/cert-manager/cert-manager/tree/v1.21.3
- stack: Go, Kubernetes controller
- look_at: pkg/controller/certificates/trigger/trigger_controller.go

Renewal is scheduled from the recorded renewal time, and after a failed attempt the next one waits a bounded, growing pause. Shows the third Check only.

# Tests that fail on the unchanged base on a machine are listed for that machine [[known_base_failures_listed_per_machine: Practice]]

- theme: [[#agent_environment]]
- differs_from: [[#agent_can_run_tests_where_it_works]]

## Statement [[statement: text]]

Tests that fail on the unchanged base on an agent's machine are listed for that machine.

## Why [[why: text]]

An agent's machine is not the shared pipeline: another system, other variables, a slower disk. Some tests fail there before the agent has changed anything. Without a list every agent meets those failures on every change, suspects its own work, runs the base again to compare, and writes "the same failures as on the base". The same hours are spent again the next day, and a real new failure hides among the known ones.

## Needed when [[needed_when: text]]

Agents run tests on another system or environment than the shared pipeline, and some tests fail there on the unchanged base. Where the agent's environment is the pipeline's own image and the base is green there, this practice is not needed.

## Differs [[differs: text]]

`agent_can_run_tests_where_it_works` is that the agent can run the tests at all. This practice is that known local failures are not investigated again on every change.

## Checks [[checks]]

### A list per machine [[list_per_machine: text]]

Each agent machine has a list of tests that fail or hang on the unchanged base, with the reason.

### Refreshed with the base [[refreshed_with_base: text]]

The list is refreshed when the base changes.

### Platform tests marked [[platform_tests_marked: text]]

Tests that depend on the platform are marked to run only in the shared pipeline.

## Example [[example: text]]

How it works when it is good:

1. The list is a file. For each kind of agent machine the repository, or the machine's own set-up folder, holds a file of tests that fail or hang there on the unchanged base. Each line has the test's name, the reason as far as known, and the item that tracks it.
2. How it is made. On a clean checkout of the base, in a clean environment, the full suite is run once on that machine. What fails goes into the list with the commit of the base it was made on.
3. The test tool subtracts it. The command the agents use reads the list and reports three groups: passed, known on this machine, and new. Only "new" is the agent's concern, and only "new" makes the command fail.
4. A known test that passes is reported too, so the list shrinks when the cause is gone.
5. The list follows the base. When the base moves past the commit named in the list by a set amount, or on a schedule, the run of step 2 is repeated by one job and the list is updated. Agents do not run the base again for themselves.
6. Platform tests are marked in the code. A test that can only pass on the pipeline's system carries a mark that says so. The local command skips it and the pipeline runs it.
7. The gap is worked off. Every line points at a tracked item, and the number of lines is read over time: the aim is that the agent's machine and the pipeline agree.

## How to check [[how_to_check: text]]

Look for the list for each kind of agent machine, the commit it names, and the marks on platform tests. In a disposable copy, run the documented test command on the unchanged base and compare what fails with the list. In transcripts of agent runs, count how often an agent ran the base again to compare.

## Propose [[propose: text]]

A known-failures file per machine, tied to an issue, that the test tool subtracts. Fix the difference from the shared pipeline over time.

## Recommended [[recommended: text]]

Tell "known to fail here, skip" apart from "unstable here, run and tolerate", and also key each entry by system and processor type, not only by machine name.

Write into the list the exact commit of the test suite it was made on, so a base that moved without a refresh of the list shows in the diff.

## References [[references: [Reference]]]

### node [[node]]

- url: https://github.com/nodejs/node/tree/v26.0.0
- stack: JavaScript and C++, Jenkins and GitHub Actions
- look_at: test/parallel/parallel.status, test/sequential/sequential.status

One status file per test suite has a section per system and processor type; each entry names the test, its state (skip, or pass but unstable) and the issue that is the reason. It does not show a rule to refresh the list when the base changes.

### webkit [[webkit]]

- url: https://github.com/WebKit/WebKit/tree/wpewebkit-2.54.3
- stack: C++, its own test runner and build bots
- look_at: LayoutTests/platform/mac-wk2/TestExpectations

One expectations file per platform folder; each line is a bug link, a test and the expected result (failure, timeout, crash or skip). Refreshing is by hand, bug by bug.

### boa [[boa]]

- url: https://github.com/boa-dev/boa/tree/v0.22
- stack: Rust, GitHub Actions
- look_at: test262_config.toml

The list of ignored tests of an outside conformance suite is tied to one exact commit of that suite, with the reason as a comment per group. It is one list for all machines, so it shows the list with reasons and its tie to a base, not the per-machine part.

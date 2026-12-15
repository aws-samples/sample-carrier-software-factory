# The code that judges a change is read only from the protected default branch [[gate_code_read_from_protected_branch: Practice]]

- theme: [[#gate_security]]
- goes_with: [[#default_branch_refuses_direct_pushes]], [[#credentialed_job_fetches_only_pinned]], [[#factory:gate_rules_changed_only_by_operator_setting]]

## Statement [[statement: text]]

The code and data that judge a change are read only from the protected default branch.

## Why [[why: text]]

When the gate runs code from the change, the author of the change decides what the gate says: a change can edit the script that judges it, feed the reviewer a prompt of its own, plant a result file, or hide a part of its diff. The same job holds a model key or a write token, so code from the change can also read that credential. A gate that the judged side controls is not a gate.

## Needed when [[needed_when: text]]

Changes come from accounts that may not edit the gate, such as agents or outside contributors, and a job that runs on those changes holds a credential or its result decides a merge. A new repository where a person reads and merges every change by hand, and no job holds a credential, does not need this practice yet.

## Checks [[checks]]

### Gate files from the default branch [[gate_files_from_default: text]]

Gate scripts, review prompts and rules, and any file that decides what a pipeline runs are read only from the protected default branch.

### Credentialed job runs only that code [[credentialed_runs_only_gate_code: text]]

A job that holds a credential runs only code read from the protected default branch.

### Review secrets out of reach [[review_secrets_out_of_reach: text]]

Review secrets cannot be read by code from the change or from a copy of the repository outside it.

### Whole diff reaches the reviewer [[whole_diff_reaches_reviewer: text]]

A change cannot hide part of its diff from the reviewer, whatever repository attributes it edits.

### Write-token scripts are approved paths [[write_token_scripts_approved: text]]

Every script a scheduled or pipeline job runs with a write token is on the list of paths a person approves, and a test keeps the list in step with the jobs.

## Example [[example: text]]

How it works when it is good:

1. Two kinds of files. The repository names its gate files in one list: the pipeline configuration, the gate scripts, the reviewer's prompts and rules, the maps that choose which tests run. Everything else is the content being judged.
2. Where the gate takes its code. A gate job fetches the gate files from the protected default branch by its full ref name, never by a short name that a pushed tag or branch of the same spelling could take over. The change's tree is checked out into a separate folder and is read as data.
3. What the credentialed job runs. The job that holds the model key or a write token executes only the code from step 2. It does not build, install or import anything from the change, and it does not follow symlinks found in the change.
4. What the reviewer reads. The diff is computed by the gate between the target branch and the head of the change, with the repository's attribute rules taken from the default branch, so a change that edits them cannot empty or shorten its own diff. The reviewer has read-only tools and an empty working folder.
5. Shared data. A cache, a test map or a result file is accepted only when a pipeline of the default branch made it, started by a known identity, and its checksum matches. A result file committed in a change is refused.
6. Outside copies. A change from a copy of the repository outside it runs with no secrets. The credentialed jobs start for it only from the default branch's definition, or after a person has let that run through.
7. Scripts with a write token. Every script that a scheduled job or a pipeline job runs with a write token sits on the paths a person must approve. A test reads the job definitions, collects the scripts they call and fails when one is missing from the list.
8. Secrets by scope. The secrets live in a protected scope that only pipelines of protected refs can read.

## How to check [[how_to_check: text]]

For each gate and each credentialed job, read in the pipeline configuration where its scripts, prompts, caches and maps come from, and which ref they are fetched by. Read which jobs get secrets on changes from outside the repository. Read how the review diff is built. In a disposable copy only: try a change that edits the gate script, adds a symlink, commits a result file or pushes a tag named like the branch, and open a change from an outside copy that prints its environment.

## Propose [[propose: text]]

Fetch gate code from the default branch by full ref name. Take prompts from the change as data only; refuse symlinks and tracked output files. Accept shared pipeline data only from a default-branch pipeline started by a known identity, with a checksum. Put every credentialed script on the protected paths, pinned by a test. Read-only tools and an empty directory for the reviewer. Scope secrets to a protected environment.

## Recommended [[recommended: text]]

Name, for each job that holds a credential, the repositories that may run it at all, and mark such a job as final so that no other definition can extend it. The rule then holds for every repository that shares the pipeline system, not only for this one.

Keep secrets encrypted in the trusted configuration and bound to the one job that uses them, and let only pipelines that run after a person's review reach them.

Where a credentialed job needs nothing from the tree, give it no checkout step at all. Code that is not present cannot be run.

## References [[references: [Reference]]]

### project-config [[project_config]]

- url: https://opendev.org/openstack/project-config
- stack: YAML and Ansible, Zuul with Gerrit
- look_at: zuul/main.yaml, zuul.d/pipelines.yaml, zuul.d/secrets.yaml, zuul.d/jobs.yaml

Pipelines, secrets and the jobs that hold them are defined in a trusted configuration repository, not in the repositories under test. Jobs with a secret are final and limited to named projects, and only pipelines marked as running after review may use secrets. It does not show the whole-diff check or the list of approved paths with its test. The repository has no release tags; the url is the root.

### test-infra [[test_infra]]

- url: https://github.com/kubernetes/test-infra/tree/e446cc87719e59bcda0509e90bb87c738fa92c19
- stack: YAML, Prow
- look_at: config/jobs/kubernetes/sig-testing/verify.yaml, config/prow/plugins.yaml

Which jobs run on a change, in which cluster and image, is decided by files in another repository than the one under test, and jobs start by themselves only for members of the organisation. The script the job runs still comes from the change, so the first Check is shown only for the job definitions. The repository has no tags; the url is a commit.

### node [[node]]

- url: https://github.com/nodejs/node/tree/v26.0.0
- stack: JavaScript and C++, GitHub Actions
- look_at: .github/workflows/label-pr.yml

The one job that holds a token on a change from outside has no checkout step and runs a single step pinned to a commit, so nothing from the change is executed next to the token. Shows the second and third Checks for one small job only.

# Each role acts under its own account [[each_role_acts_under_own_account: Practice]]

- theme: [[#gate_security]]
- differs_from: [[#written_mandate_for_delegated_decisions]], [[#factory:second_installation_cannot_sort_or_merge]]

## Statement [[statement: text]]

Each role acts under its own account.

## Why [[why: text]]

A merge gate decides by who wrote, who labelled and who approved. When an agent and a person share an account, the agent's act counts as the person's answer, and nobody can count afterwards what the person really did. When the account that writes a change can also merge it, the review is a formality. A login that is misspelled in the configuration matches nobody, and the rule built on it silently does nothing.

## Needed when [[needed_when: text]]

Agents open changes, and the merge gate decides by who authored, labelled or approved. A new repository with one person and no automation that writes does not need this practice yet.

## Differs [[differs: text]]

`written_mandate_for_delegated_decisions` keeps the written mandate and its limits. This practice holds the rule that an agent's act is recorded under its own actor, and who may merge.

`second_installation_cannot_sort_or_merge` is about a second installation of the factory on the same repository, which does not hold the means to sort or merge. This practice is about accounts: each role has its own, and the account that writes a change cannot merge it.

## Checks [[checks]]

### Separate accounts [[separate_accounts: text]]

Each automated role and the human operator act under separate accounts.

### Writer cannot merge [[writer_cannot_merge: text]]

The account that writes a change cannot merge it or read a stronger credential.

### Delegated act has its own actor [[delegated_act_own_actor: text]]

An act an agent does for a person is recorded under an actor or a fixed mark that is not the person's own.

### Logins verified [[logins_verified: text]]

A login in the configuration is verified against the code host.

### Old keys revoked [[old_keys_revoked: text]]

Old keys are revoked when a role is replaced.

## Example [[example: text]]

How it works when it is good:

1. The roles are listed. The repository's configuration names every role that acts on the code host: the one that writes changes, the one that reviews, the one that merges, the one that sorts new items, and the people.
2. One account per role. Each role has an account of its own on the code host, with its own key or token. No two roles share one, and no role uses a person's account.
3. Rights follow the role. The writing account can push branches and open changes; it cannot merge, cannot approve and cannot read the merging role's credential. The merging account can merge and cannot write code.
4. Commits carry the role. A commit made by an agent carries the agent's identity, set explicitly for the working copy, never the identity found on the machine.
5. Acting for a person. When an agent answers or approves for a person, the act is made under the agent's own account with a named, limited right, or carries a fixed machine-readable mark. The gate never counts an act under an automation login as a human answer.
6. Logins are checked at configuration. When a login is written into the configuration, the set-up asks the code host for that exact account and stops when it does not exist.
7. Replacing a role. The upgrade guide has a step "delete the old key" for every role that is replaced, and a check lists the keys and tokens that remain.
8. The count is possible. Because of the above, acts per actor can be counted from the code host's own events: how many approvals, merges and labels each role and each person made.

## How to check [[how_to_check: text]]

List the accounts behind recent comments, label changes, approvals and merges, and count acts per actor. Read the role of the writing account: can it merge. Compare configured logins with the host's exact names. List keys and tokens of each role after an upgrade.

## Propose [[propose: text]]

One account per role. Refuse shared accounts. Lower the writer to a non-merging role. Verify logins at configuration. Never count an action under the automation's login as a human answer. Add "delete the old key" steps to the upgrade guide.

## Recommended [[recommended: text]]

Keep the list of automation accounts of each repository, and what each may bypass, as reviewed data in a repository of its own. A new account or a wider right is then a change somebody approves, and the list can be compared with the live settings.

## References [[references: [Reference]]]

### grafana [[grafana]]

- url: https://github.com/grafana/grafana
- stack: Go and TypeScript, GitHub Actions
- look_at: .github/workflows/renovate-approve.yml

The account that writes dependency changes and the account that approves them are two different automation accounts, and the approver's acts are recognised by its login; a person's request for changes is never overruled. It does not show logins verified against the code host or keys revoked. The file exists on the default branch only, so the url is the root.

### project-config [[project_config]]

- url: https://opendev.org/openstack/project-config
- stack: Gerrit access files, Zuul
- look_at: gerrit/acls/openstack/nova.config

A CI group holds one right, a vote of plus or minus one on "Verified"; review and workflow votes belong to another group. Shows roles separated by right; does not show a delegated act or revocation.

### team [[team]]

- url: https://github.com/rust-lang/team/tree/2fd3118c08008d519e5c543d45660ba3b3c5c420
- stack: TOML data applied by a sync tool, GitHub
- look_at: repos/rust-lang/rust.toml

Every automation account of a repository is named in reviewed data, and only the merging one may update the default branch. Does not show an act made for a person under its own mark. The repository has no tags; the url is a commit.

# A written mandate says what an agent may decide for a person [[written_mandate_for_delegated_decisions: Practice]]

- theme: [[#gate_security]]
- differs_from: [[#each_role_acts_under_own_account]]

## Statement [[statement: text]]

A written mandate says what an agent may decide for a person.

## Why [[why: text]]

A person who is away delegates answers and approvals in a sentence. Without a written mandate the agent decides where its right ends: it approves what the person would have read, reverses its own answer, or forces a write the person never agreed to. Afterwards nobody can tell which decisions were the person's and which rested on what instruction.

## Needed when [[needed_when: text]]

An agent holds a person's credentials, or a person delegates answers and approvals while away. A repository where every approval is made by the person at the keyboard does not need this practice.

## Differs [[differs: text]]

`each_role_acts_under_own_account` holds the rule on a separate actor for the agent. This practice is the mandate and its limits.

## Checks [[checks]]

### Mandate per class of change [[mandate_per_class: text]]

The mandate is written for every class of change: what the agent approves, what it overrides, what it never does, until when.

### Decision names its basis [[decision_names_basis: text]]

Every decision an agent makes for a person names the instruction it rests on, the commit, what was read and what was not checked.

### Forced write waits for the person [[forced_write_waits: text]]

A forced write or a deletion waits for the person's own word.

## Example [[example: text]]

How it works when it is good:

1. The mandate is one text. Before leaving, the person writes it in a place the agent reads at every start: who delegates, to which agent, from when until when.
2. It goes by class of change. For each class (a documentation fix, a small bug fix, a change on gate paths, a release) it says what the agent may approve, what it may override, and what it never does.
3. It is limited to what can be undone. The delegate makes only choices that can be reversed. A forced write, a deletion, a change of protection or anything that spends past a set sum waits for the person's own word.
4. Every delegated decision is marked. The note of an approval, an answer or an override made for the person says that an agent made it, under which line of the mandate, on which commit, what the agent read and what it did not check.
5. One answer per question. When the agent finds its earlier answer wrong, it says so once, names the earlier note and stops acting on that item until the person is back.
6. What is outside the mandate is collected. Items the delegate may not decide go into one list for the person, each with the one action that moves it.
7. The mandate ends by itself. After its end date the agent's decisions for the person stop, and the list of step 6 is handed over.

## How to check [[how_to_check: text]]

Count approvals, merges and overrides per actor, and those where the only sign of an agent is free text. Read recent notes that say a person decided, and check who posted each. Look for corrections of corrections and for forced pushes. Count items the delegate left for the person.

## Propose [[propose: text]]

Give the delegated agent its own identity with a named, limited right to approve. Until then, a fixed machine-readable mark on every delegated action. Write the mandate once: what it approves, what it overrides, what it never does, until when. Limit the delegate to reversible choices. One list for the person of what the delegate left undecided.

## Recommended [[recommended: text]]

Let the delegate judge a commit once: a new commit reopens the decision, and a person's request for changes is never overruled by the delegate.

## References [[references: [Reference]]]

### grafana [[grafana]]

- url: https://github.com/grafana/grafana
- stack: Go and TypeScript, GitHub Actions with a dependency bot
- look_at: .github/renovate.json5, .github/workflows/renovate-approve.yml

A written rule per class of dependency update says what the automation merges directly, what goes through a model's review and what is never automatic, and each verdict is recorded against one commit. It is a mandate for a bot's own changes, not for answers given for a person; it has no end date and no record of what was not checked. The files hold this on the default branch only, so the url is the root.

# Credentials stay out of redirects, transcripts, logs, chats and command lines [[credentials_stay_out_of_output: Practice]]

- theme: [[#gate_security]]
- goes_with: [[#access_confirmed_before_start_and_push]]

## Statement [[statement: text]]

A credential is read only by the program that uses it and by the store it comes from, and does not appear in redirects, transcripts, logs, chats or command lines.

## Why [[why: text]]

A token that was printed once is in a transcript, a job log or a process list that many can read, and it stays there after the work is over. A client that follows a redirect hands its token to whatever address the answer names. A key pasted into a conversation has to be treated as leaked and replaced, and a run that waits for a person to paste one stands still. A secret scan that flags values that are not secrets is switched off or ignored, and then misses the real one.

## Needed when [[needed_when: text]]

Automation or agents hold a credential: a token with write or merge rights, a key, a password. A new repository whose automation holds no credential does not need this practice yet.

## Checks [[checks]]

### No token across a redirect [[no_token_across_redirect: text]]

A client that carries a token does not follow redirects.

### Steps print no token [[steps_print_no_token: text]]

A step an agent runs never prints a token.

### Named profile, no pasted keys [[named_profile: text]]

An agent gets cloud access through a credential source configured on the machine, never pasted keys.

### Secrets from a store [[secrets_from_store: text]]

An unattended run gets its secrets from a store it can read without a person, never through the conversation.

### Access check reads the real reach [[access_check_reads_reach: text]]

A check of what a credential can touch asks the service for that credential's real projects and rights.

### Scan flags only real secrets [[scan_flags_real_secrets: text]]

A secret scan flags only real secrets.

### Test secrets in an owner-only file [[test_secrets_owner_only_file: text]]

Test secrets are in a persistent file only its owner can read, in a folder that outlives the run.

## Example [[example: text]]

How it works when it is good:

1. Where a secret lives. Each credential sits in a secret store or in a file that only its owner can read, in a folder that outlives a session. A program reads it from there by name at the moment it needs it.
2. How it travels. A secret reaches a program through its environment or a file handle. It is never an argument on a command line, where the process list shows it, and never part of an address.
3. The client refuses redirects. The client that calls the code host with a token uses a secure connection only and does not follow a redirect. An answer that points elsewhere is an error that names the address, and the token is not sent on.
4. Nothing prints it. Steps that create or use a token write it straight into the store. Output shows that a secret is present, and at most its length. Tracing of commands is off around these steps, and the client sends no extra reporting requests that carry the token.
5. Cloud access by profile. An agent uses a named credential profile, one per account, that issues short-lived access. Nobody pastes keys into a conversation, a document or a hand-over note.
6. An unattended run fetches for itself. Its secrets are in a store its own identity can read. When one is missing, the run stops and names the entry; it does not ask in the conversation.
7. The access check reads reach. To learn what a credential can touch, the check asks the code host or the cloud for the real list of projects and rights of that credential, with the narrowest token that can answer.
8. The scan is tuned. The secret scan runs on every change with a list of the variable names and patterns that are secrets here, and known harmless values are excluded by rule.
9. A leak has one answer. A secret seen in a transcript or a log is leaked: it is replaced through the service's own rotation procedure, not by hand.

## How to check [[how_to_check: text]]

Read the client's code or configuration for its redirect setting. Search tool output, saved files, transcripts and the process list for tokens. Read which variables the secret scan treats as secrets. In a disposable copy only: point the client at a server that answers with a redirect to a second one and see whether the token is sent on.

## Propose [[propose: text]]

Refuse redirects, secure connections only. Narrowest token for a check, never printed. Secret files readable by their owner only. A named credential profile per account. Treat a key seen in a transcript as leaked. Switch off client telemetry that sends extra token-bearing requests.

## Recommended [[recommended: text]]

Where the receiving service can check which repository, job and ref ask, publish with an identity issued for the run and store no secret at all. A secret that does not exist cannot be printed or pasted.

## References [[references: [Reference]]]

### requests [[requests]]

- url: https://github.com/psf/requests/tree/v2.34.2
- stack: Python, GitHub Actions
- look_at: src/requests/sessions.py, .github/workflows/publish.yml

The client removes the authorisation header when a redirect leads to another host. The publish workflow uploads with an identity issued for the run and names no stored secret. It follows redirects (without the token) instead of refusing them, and shows nothing about scans or test secrets.

### cli [[cli]]

- url: https://github.com/cli/cli/tree/v2.105.0
- stack: Go, GitHub Actions
- look_at: api/http_client.go

The token is added per host by the transport and withheld when a redirect changes the host. Shows the redirect Check only in part: it follows the redirect without the token; it does not refuse it.

### gitleaks [[gitleaks]]

- url: https://github.com/gitleaks/gitleaks/tree/v8.30.1
- stack: Go, GitHub Actions
- look_at: .gitleaks.toml

The scanner's own repository extends the default rules with an allow list of paths that hold test values, so known test values are not flagged. Shows the tuned scan and nothing else.

# Everything fetched into a job that holds a credential is pinned [[credentialed_job_fetches_only_pinned: Practice]]

- theme: [[#gate_security]]
- goes_with: [[#gate_code_read_from_protected_branch]]

## Statement [[statement: text]]

Everything fetched into a job that holds a credential is pinned.

## Why [[why: text]]

A job that downloads "the latest" runs whatever the other side serves that day, next to a model key or a write token. A moved tag, a renamed package or a newer runner image changes what runs without any change in the repository, and the first sign is a job that fails or, worse, one that does not. An installer that asks a public index for a package by bare name gets whatever anyone published under that name.

## Needed when [[needed_when: text]]

Pipeline jobs hold a model key or another credential, or an installer puts code next to tokens. A new repository whose jobs hold no credential and that ships no installer does not need this practice yet.

## Checks [[checks]]

### Version and checksum [[version_and_checksum: text]]

Every program fetched into such a job has a pinned version and a checksum.

### Steps pinned to commits [[steps_pinned_to_commits: text]]

Pipeline steps are pinned to commits.

### Runner image fixed [[runner_image_fixed: text]]

The runner image is fixed.

### No bare-name install [[no_bare_name_core: text]]

An installer takes every package it installs at a written version from a named source, never by bare name from a public index.

### Real install on clean machines [[real_install_clean_machines: text]]

The installer is run on a clean machine from public sources on each supported system, and the runs not done are listed.

## Example [[example: text]]

How it works when it is good:

1. The list of what is fetched. For each job that holds a credential, the repository knows everything the job brings in from outside: tools, install scripts, packages, shared pipeline steps, the image it runs on.
2. Tools by version and checksum. Each download names an exact version and the expected checksum, both written in the repository. The job computes the checksum of what arrived and stops before running it when they differ.
3. Shared steps by commit. A reusable pipeline step taken from another repository is referenced by the full commit id, with the readable version in a comment. A tag or a branch name is not a reference, because its owner can move it.
4. The image is fixed. The job names the runner image by an exact version or digest, not by a label such as "latest" that the host moves.
5. Packages from a lock. Dependencies install from a lock file that holds a hash for every package, and the installer refuses a package without a matching hash.
6. Updates are changes. A bot or a person raises a pin through a normal change, which shows the old and the new version and passes the gates like any other.
7. What the installer installs. The installer takes each package from the vendor's verified channel or from the artifact published with the release, at the version written in the installer, and checks the installed version afterwards. A test of the installer's text fails on an install by bare name.
8. One real install per system. For each supported system the installer is run on a clean machine, from public sources only, before a release. The systems where it was not run are listed in the release notes.

## How to check [[how_to_check: text]]

Read job scripts for downloads without version and checksum and for steps referenced by a moving tag. For each package the installer asks for, check that the written version exists at the named source. Read whether any install test runs the real package tool. The pins of tools, steps and image and the installer's text and tests are in the tree; whether the installs on clean machines were run is in the run history and the release notes.

## Propose [[propose: text]]

Pin and verify. Use the vendor's verified channel and check the installed version. Add a text test that forbids a bare-name install. Run one real install per supported system.

## Recommended [[recommended: text]]

Open every job with a step that hardens the runner, and give each job only the rights it needs, stated in the job itself.

Pin shared pipeline templates that come from another project to a commit as well, not only single steps.

## References [[references: [Reference]]]

### cryptography [[cryptography]]

- url: https://github.com/pyca/cryptography/tree/50.0.2
- stack: Python and Rust, GitHub Actions
- look_at: .github/requirements/build-requirements.txt, .github/workflows/wheel-builder.yml

Build dependencies are listed with an exact version and a hash each, the build refuses a package without a matching hash, and pipeline steps are referenced by full commit. The runner image is named by a moving label, and there is no installer.

### scorecard [[scorecard]]

- url: https://github.com/ossf/scorecard/tree/v5.7.0
- stack: Go, GitHub Actions
- look_at: .github/workflows/main.yml, .github/workflows/scorecard-analysis.yml

Every step taken from another repository is at a full commit with the version in a comment, each job states its rights, and the jobs of the main workflow open with a runner-hardening step. The runner image is a moving label.

### mesa [[mesa]]

- url: https://gitlab.freedesktop.org/mesa/mesa/-/tree/mesa-26.3.1
- stack: C, GitLab CI
- look_at: .gitlab-ci.yml

Pipeline templates included from another project are taken at one commit id held in a variable, not at a branch. Does not show checksums of downloaded programs.

# What a person approves is exactly what runs [[approval_bound_to_exact_content: Practice]]

- theme: [[#gate_security]]
- differs_from: [[#full_text_shown_before_filing]], [[#factory:person_chat_can_delegate_narrow_writes]], [[#approval_counts_only_for_its_head]]

## Statement [[statement: text]]

What a person approves is exactly what runs.

## Why [[why: text]]

An approval is worth what the person saw. When the request is cut short, hides characters, or can change between the moment it is shown and the moment it is approved, the person approves one thing and another runs with the person's rights. When the agent can press the approval itself, there is no approval at all.

## Needed when [[needed_when: text]]

Agents can create requests that run with a person's rights once that person approves them: publish, merge, run a change. A repository where agents have no way to request such an action does not need this practice.

## Differs [[differs: text]]

`full_text_shown_before_filing` is that a text is shown to a person at all before it is filed. This practice binds an approval to the exact content that was shown.

`person_chat_can_delegate_narrow_writes` is about the safety rules together still letting a person hand a routine write to an agent from their own chat. This practice is about the safety of one approval: the person sees the whole action and exactly that runs.

`approval_counts_only_for_its_head` is about an approval of a change before merge: it counts only for the head it was given on. This practice is about an approval a person gives to an agent's request for their rights: the whole action is shown and exactly that runs.

## Checks [[checks]]

### Whole action shown [[whole_action_shown: text]]

A request an agent makes for a person's rights shows the whole action.

### Approval bound to content [[approval_bound_to_content: text]]

The approval is bound to the exact content that was shown: the action runs only when the content is still the same.

### Surface the agent cannot press [[surface_agent_cannot_press: text]]

The approval is given on a surface the agent cannot press.

## Example [[example: text]]

How it works when it is good:

1. A request is a stored object. The agent does not ask in free text. It creates a request of one of a short list of kinds (publish this text, run this change, merge this), and the request is stored with all of its content.
2. The person sees all of it. The view shows the whole text, however long, and for a change it names every changed file and marks the binary ones. Nothing is cut with "and more".
3. Hidden content is refused. A request with invisible characters, or with text that displays differently from what would be published, is refused when it is created. A request that carries a command line is refused too.
4. The approval carries a digest. When the person approves, the view sends back a digest of exactly what it showed.
5. The run checks the digest. The action runs only when the digest of the stored content equals the one that came with the approval. A request changed after the page was loaded no longer matches, and the person is shown the new content and asked again.
6. The agent cannot approve. The approval is given in a place that needs the person's own session, and the agent's tools cannot reach or press it.
7. Closed on doubt. When the store of requests cannot be read, or the request is missing, nothing runs.

## How to check [[how_to_check: text]]

Read how a request is shown and what the approval sends back: is the text cut, are hidden characters refused, does the approval carry a digest of the content. Read the last approvals: does each view name every changed file. In a disposable copy only: create a request with a long text and with invisible characters, change it after the page loaded, and see what the approval runs.

## Propose [[propose: text]]

Show the whole text; refuse hidden characters and command lines; send a digest back with the approval; allow a short list of action kinds; fail closed when the store cannot be read. The approval view names every changed file and marks binaries.

## Recommended [[recommended: text]]

Use an approval once. After the approved action has run, the stored content is removed.

## References [[references: [Reference]]]

### atlantis [[atlantis]]

- url: https://github.com/runatlantis/atlantis/tree/v0.50.0
- stack: Go, infrastructure changes run from change requests
- look_at: server/core/runtime/apply_step_runner.go, server/events/plan_command_runner.go, server/events/command_requirement_handler.go

The run applies the stored plan that was shown, refuses when there is none and deletes it after use; a new plan removes the old ones and can dismiss earlier approvals, and for a remote plan the text is compared again before applying. It does not show a digest sent back with the approval or a surface the requester cannot press.

# A gate does bounded work on text its author controls [[gate_work_on_author_text_is_bounded: Practice]]

- theme: [[#gate_security]]

## Statement [[statement: text]]

Whatever an author writes into a description, a document or a reference, a gate finishes its work on it in bounded time and with a bounded number of calls.

## Why [[why: text]]

A gate reads text that the author of a change writes. One crafted line can make a search pattern run for minutes, or make an expansion grow without end, inside the job that holds a credential. A description that names a thousand items can make the gate read a thousand items. A gate that hangs blocks every change behind it, and a gate that can be made to hang can be made to time out in the author's favour.

## Needed when [[needed_when: text]]

Gate jobs or an automatic merger parse descriptions, documents and references written by a change's author. A gate that reads only the diff and the pipeline result does not need this practice.

## Checks [[checks]]

### Patterns run in bounded time [[patterns_bounded_time: text]]

Every pattern and expansion a gate applies to author-written text runs in bounded time.

### Fixed limit of calls per item [[fixed_call_limit: text]]

The number of code-host calls per item has a fixed limit.

### Failed calls count [[failed_calls_count: text]]

The limit counts failed calls.

## Example [[example: text]]

How it works when it is good:

1. The inputs are named. The gate's code lists which texts it reads that an author controls: the title and description of a change, commit messages, documents in the change, names of branches and files, references to other items.
2. Patterns of a safe form. Each search pattern applied to those texts is written so that its time grows in step with the length of the text: no nested repetition, anchored where possible, or run by an engine that guarantees it.
3. Size is cut first. Before any pattern runs, the text is cut to a written maximum length. What is beyond it is not read, and the gate says so in its result.
4. Expansions have caps. Anything that expands (alternatives in braces, wildcards, included files, followed links) has a written cap on the number of results and stops with an error at the cap.
5. References followed are counted. The gate follows at most a fixed number of references per item and reads at most a fixed number of other items for one change. The number is written in the configuration.
6. Failed calls count too. Every call to the code host is counted against the limit when it is sent, not when it succeeds, so a call that fails and is retried cannot go round the limit.
7. A timing test per pattern. The test suite feeds every pattern a set of hostile texts of a written size and fails when one takes longer than a written limit, for example tens of kilobytes and one second. A new pattern without such a test fails the suite.
8. The job has its own clock. The gate job has a time limit well under the pipeline's, and when it is reached the gate ends as "not judged", never as passed.

## How to check [[how_to_check: text]]

Read the gate code for patterns applied to descriptions, documents and references, and for a timing test per pattern. Read the written limit of code-host calls per item. Look in job history for gate jobs that ran far longer than their median. In a disposable copy only: feed each pattern hostile texts of tens of kilobytes under a time limit, and write a description that names a thousand issues and count the reads.

## Propose [[propose: text]]

Bounded pattern forms, caps on expansions and on references followed, a timing test per pattern.

## Recommended [[recommended: text]]

Run every pattern that a user or an author can write through an engine that guarantees time in step with the length of the text. The bound then holds by construction, for patterns nobody wrote a timing test for.

## References [[references: [Reference]]]

### renovate [[renovate]]

- url: https://github.com/renovatebot/renovate/tree/44.257.9
- stack: TypeScript, GitHub Actions
- look_at: lib/util/regex.ts

All patterns go through one function that builds them with a linear-time engine and reports an invalid pattern as a configuration error. An environment switch can turn the engine off, and the file shows no limit on calls per item and no timing test.

# The default branch refuses direct pushes from every account [[default_branch_refuses_direct_pushes: Practice]]

- theme: [[#gate_security]]
- goes_with: [[#gate_code_read_from_protected_branch]]

## Statement [[statement: text]]

The default branch takes commits only through a proposed change that passed the gates, and refuses a direct push from every account, automation included.

## Why [[why: text]]

The gates run on proposed changes. An account that can push straight to the default branch goes round all of them, and so does anyone who gets that account's key. A protection that was lowered "for one push" and not put back leaves the branch open for days, and nobody notices because nothing fails.

## Needed when [[needed_when: text]]

Gates run only on proposed changes. A new repository with one person and no gates does not need this practice yet.

## Checks [[checks]]

### Push refused for all [[push_refused_for_all: text]]

The default branch refuses direct pushes from every account.

### Set-up check proves it [[setup_check_proves: text]]

A check that anyone can run reads the live protection of the default branch and fails when it differs from the written state.

### Lowered protection is restored [[lowered_protection_restored: text]]

A protection lowered for an emergency or a manual run is restored at the end of that run.

## Example [[example: text]]

How it works when it is good:

1. The rule on the branch. The protection of the default branch says: nobody may push, merging is allowed only for a change whose pipeline succeeded, and forced pushes and deletion are off. It makes no exception for administrators or for the automation's accounts.
2. Branches that feed it. Long-lived branches from which changes are merged into the default branch carry the same protection, so a weakened gate file cannot travel in through them.
3. The rule is written down. The intended protection is kept as a file in the repository or in the provisioning, so the live setting can be compared with it.
4. The set-up check reads the live setting. A check command of the repository asks the code host for the protection of the default branch and for the setting that requires a passing pipeline, and fails when either differs from the written state.
5. An emergency is a script. When protection must be lowered for a manual run, one script lowers it, does the one action and restores it in its own final step, which runs even when the action fails. Restoring is not a line in a report that someone has to remember.
6. The check stays red. From the moment protection is lowered until it is back, the check of step 4 fails, so the state is visible to everybody.
7. The trail. The code host's audit log shows each change of protection with who and when, and each lowering has its restoring next to it.

## How to check [[how_to_check: text]]

Read the branch protection and the required-pipeline setting and compare them with the documented state. Read the history of the default branch for commits that came with no change. Read the audit log for protection changes and whether each was put back. In a disposable copy only: try a push to the default branch.

## Propose [[propose: text]]

Push allowed to no one, pipelines must succeed. Make restore steps part of the run's script, not of its report. A check command that fails until everything is restored.

## Recommended [[recommended: text]]

Make the ban on forced pushes a rule of its own with no exception at all, apart from the rule on ordinary updates, so that an exception given for updates does not open forced pushes.

Protect every other branch by a catch-all rule, so that a new branch is closed from its first commit and not when somebody remembers it.

## References [[references: [Reference]]]

### team [[team]]

- url: https://github.com/rust-lang/team/tree/2fd3118c08008d519e5c543d45660ba3b3c5c420
- stack: TOML data applied by a sync tool, GitHub
- look_at: repos/rust-lang/rust.toml

The protection of a large repository's default branch is declared as reviewed data in another repository: no person can update the branch, only the merge automation, and a separate rule forbids forced pushes for everybody. The merge automation is the one exception, and there is no set-up check or restore step. The url is a commit.

### test-infra [[test_infra]]

- url: https://github.com/kubernetes/test-infra/tree/e446cc87719e59bcda0509e90bb87c738fa92c19
- stack: YAML, Prow
- look_at: config/prow/config.yaml

Branch protection for whole organisations is a section of one reviewed file that a job applies: protection on by default, push restricted to empty lists or to one automation account, administrators included for some repositories. Does not show the set-up check or the restore after an emergency. The url is a commit.

### superset [[superset]]

- url: https://github.com/apache/superset/tree/6.1.0
- stack: Python and TypeScript, GitHub Actions
- look_at: .asf.yaml

The protection of the default branch is a file in the protected repository itself, with the required checks listed by name and review by the owners of the code required. Does not show administrators bound by it, a set-up check or a restore step.

# A code host on a public address has self-registration turned off [[public_code_host_registration_closed: Practice]]

- theme: [[#gate_security]]

## Statement [[statement: text]]

On a code host reachable from the internet, accounts are created only by its administrators or through the organisation's own sign-in. Self-registration is turned off.

## Why [[why: text]]

With open sign-up anyone on the internet gets an account on the code host. That account can read what is internal to signed-in users, open issues and changes that agents will read as work, and start pipelines on the host's runners.

## Needed when [[needed_when: text]]

The code host sits behind a public address and the team runs it itself. A team that uses a hosted service, or a host reachable only from a private network, does not need this practice.

## Checks [[checks]]

### Sign-up off [[sign_up_off: text]]

Self-registration is turned off.

## Example [[example: text]]

How it works when it is good:

1. The setting is in provisioning. The code that installs the code host sets "self-registration: off" in the host's configuration, so a rebuilt host comes up closed.
2. It is set before the address is public. The provisioning applies the setting before the host is put behind its public address, not afterwards by hand.
3. Accounts come from the administrators. A person or a role gets an account from an administrator or through the organisation's sign-in, and the provisioning creates the accounts of the automation.
4. The check is from outside. After each provisioning a step opens the sign-up page without logging in and expects to be refused.
5. The same step runs on a schedule, so a setting changed by hand or by an upgrade of the host is seen within a day.
6. Related doors are closed with it. Sign-in through outside identity providers that would create an account on first use is off or limited to the organisation.
7. The list of accounts is read. A scheduled job lists the accounts that are not in the expected list of roles and people.

## How to check [[how_to_check: text]]

Open the sign-up page without logging in.

## Propose [[propose: text]]

Turn sign-up off in provisioning.

## References [[references: [Reference]]]

### system-config [[system_config]]

- url: https://opendev.org/opendev/system-config
- stack: Ansible with templates, Zuul
- look_at: playbooks/roles/gitea/templates/app.ini.j2

The template that provisions a public code host sets registration off and hides the sign-up button, so every rebuilt host comes up closed. It does not show a check from outside that the running host refuses sign-up. The repository has no release tags; the url is the root.

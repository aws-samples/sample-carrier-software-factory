# The version of a release is its tag, and a release commits nothing [[version_from_tag: Practice]]

- theme: [[#release]]
- goes_with: [[#release_only_from_ci]], [[#prerelease_channel]]

## Statement [[statement: text]]

The version of a release is its tag. One manual job of the shared automation on the default branch takes the next number from the release tags, builds the commit it runs on with that number, and creates the tag on that commit; it commits nothing and pushes no branch. A build that is not a release names the commit it was built from.

## Why [[why: text]]

Without it, two builds carry the same version and differ, or one build is known under two versions. A consumer who reports a fault cannot say which code they run, and the team cannot rebuild it. A version raised by hand is forgotten, raised twice, or raised in one of several files. A release that needs a commit on the default branch needs either a direct push, which a protected default branch forbids, or a pull request and a person for every release.

## Needed when [[needed_when: text]]

The build of the repository has a consumer: someone installs it, updates to it or deploys it, and has to say which build they run. A new repository whose build nobody consumes yet does not need this practice.

## Checks [[checks]]

### No number in the tree [[no_number_in_tree: text]]

The tree holds no release number that a release has to change: a file that has to carry the number is written from the tag by the build, in the job's own checkout, and is never committed.

### One press [[one_press: text]]

One manual job of the shared automation on the default branch makes a release. Its only input is the choice of patch, minor or major; the next number is the highest release tag with that part raised. The job commits nothing and pushes no branch.

### Built from the tag [[built_from_tag: text]]

Every published build names its tag and the commit it was built from, and the tag is on that commit.

### A build outside a release names its commit [[build_names_commit: text]]

A build that is not a release, in the shared automation or on a person's machine, shows the short hash of the last commit as its version, and that hash with a `+` after it when the working tree differs from that commit. No build shows a placeholder or the number of an earlier release.

### A tag is never made twice [[tag_not_made_twice: text]]

A second press on a commit that already has a release tag publishes that version again and makes no new number, and a tag that a person creates starts the same job, which uses that tag as the number.

## Example [[example: text]]

How it works when it is good:

1. Where the version lives. The version of a release is its tag, `vX.Y.Z`, with three parts (major, minor, patch). The tree holds no release number. Every package and artifact gets the number from the job at build time; a file that has to carry it in its own format (a manifest, an installer's metadata) is written in the job's own checkout and never committed.
2. Who decides. A person decides that there will be a release and how large the step is: patch, minor or major. That choice is the only input, given to one manual job of the shared automation on the default branch. The person does not type the new number and does not open a pull request.
3. Which number. The job reads the release tags and takes the highest one with the chosen part raised (from `v1.4.2`, minor gives `v1.5.0`). When the commit it runs on already has a release tag, it uses that tag and makes no new number, so a second press publishes the same version again.
4. What is built. The job builds the commit it runs on, from a clean tree, with the number passed in. The published build names its version and the commit.
5. What is refused. The release stops when the tree is not clean, when the number it worked out already names a tag on another commit, and, for a run a person started by hand, when it does not run on the default branch. A run that a tag started runs on that tag and stops when the tagged commit is not on the default branch. It stops before anything is published.
6. The order of publishing. The job builds, publishes the builds, creates the tag on the commit it built, and makes the release visible last. The tag comes last but one, so a tag the job makes never names a release that failed to publish, and a consumer sees the release only when its builds and its tag are there. The job commits nothing and pushes no branch, so it needs no right to push to the default branch.
7. A tag made by hand. A person may also create a tag `vX.Y.Z` on a commit of the default branch. That starts the same job on the tag, which uses that tag as the number and builds the tagged commit; the tag exists before the build, so here a failed publish leaves a tag with no release, and pressing again on that commit publishes it.
8. A build that is not a release. A build of the default branch in CI and a build on a person's machine both take their version from the repository: the short hash of the last commit (`3f2a9c1`), and `3f2a9c1+` when the working tree differs from that commit. No build shows a placeholder or the number of an earlier release.

## How to check [[how_to_check: text]]

Search the tree for the current release number and count the files that hold it; none should. Read the release job: what starts it, what its input is, which commit it builds, and whether it commits or pushes a branch. Build the default branch without a release and read the version the build shows; build again with one file edited and see the `+`. For the last few release tags, read the published build's version and the commit it names. The release job and the build are in the tree; the release tags and the published builds are on the code host.

## Propose [[propose: text]]

One manual release job on the default branch with one input (patch, minor or major) that takes the next number from the release tags, builds the commit it runs on with that number, publishes, creates the tag, and makes the release visible last, committing nothing. The same job starts when a person creates a tag and uses that tag as the number. Files that need the version get it at build time from the job, or, outside a release, from the commit's short hash with `+` for a changed tree.

## References [[references: [Reference]]]

### attrs [[attrs]]

- url: https://github.com/python-attrs/attrs/tree/26.1.0
- stack: Python, GitHub Actions
- look_at: pyproject.toml, .github/workflows/pypi-package.yml

The version comes from the git tag at build time (`[tool.hatch.version] source = "vcs"`), and the tree holds no release number. A person creates the release and its tag, and the workflow builds and publishes from that tag; there is no one-press job that works out the number, and a build outside a release shows a development number, not the commit's hash with `+`.

### factorycrew [[factorycrew]]

- url: https://github.com/umaxfun/factorycrew/tree/v0.5.0
- stack: Python and Bash, GitHub Actions
- look_at: scripts/release.sh, .github/workflows/release.yml, app/app.json, scripts/build-app.sh, README.md

The case of a repository whose default branch takes a direct push: the version is one line of a manifest that the build script reads, and one release script with the argument patch, minor or major raises it, commits and tags; when a tag is pushed by hand the same script stops if the tag differs from the manifest. It shows one input and a tag that equals the build; it keeps the number in the tree and commits on the default branch.

### ripgrep [[ripgrep]]

- url: https://github.com/BurntSushi/ripgrep/tree/15.2.0
- stack: Rust, GitHub Actions
- look_at: .github/workflows/release.yml, Cargo.toml, RELEASE-CHECKLIST.md

The case of a repository whose default branch takes a direct push: the release workflow starts only on a version-shaped tag, and its first job stops with "version does not match Cargo.toml" when the tag and the manifest differ. The version is raised by a hand edit committed to the default branch, so it shows only that a release is built from its tag.

### graphviz [[graphviz]]

- url: https://gitlab.com/graphviz/graphviz/-/tree/16.1.2
- stack: C with CMake and Python scripts, GitLab CI
- look_at: gen_version.py, ci/deploy.py, .gitlab-ci.yml, DEVELOPERS.md

The case of a repository whose default branch takes a version commit: the version is read from the top heading of the changelog by one script that the build and the pipeline both call, and the deploy job on the main branch creates the tag from that version, so nobody pushes a tag. It shows the tag made by the automation; the number lives in the tree.

# Every release is cut by the shared automation [[release_only_from_ci: Practice]]

- theme: [[#release]]
- goes_with: [[#version_from_tag]], [[#prerelease_channel]]
- differs_from: [[#release_artifact_built_in_ci]]

## Statement [[statement: text]]

A release is cut by the shared automation only. The release command refuses to run anywhere else.

## Why [[why: text]]

A release made on a person's machine is built from whatever that machine holds: uncommitted files, other tool versions, a stale checkout. Nobody else can repeat it or see how it was made, and the checks that guard the shared automation did not run on it.

## Needed when [[needed_when: text]]

The build has a consumer, and more than one person or agent is able to run the release command. A new repository whose build nobody consumes yet does not need this practice.

## Differs [[differs: text]]

`release_artifact_built_in_ci` is about building the artifact on every pipeline so that a broken build is seen early. This practice is about where the act of releasing may happen.

## Checks [[checks]]

### Refuses outside the automation [[refuses_outside: text]]

The release command stops with a message that names the right way to release when it is run outside the shared automation.

### Credentials only in the automation [[credentials_only_there: text]]

The credential that the release job publishes with exists only in the shared automation, not on a person's machine.

### Every release has a run [[release_has_run: text]]

Every published release points at the automation run that made it.

## Example [[example: text]]

How it works when it is good:

1. One way in. A release starts in the shared automation and nowhere else: a person presses one button there and picks the size of the step, or pushes a release tag. Both start the same job.
2. The job runs the checks first. The tests run in the same job, before the release command. A red test ends the job, and nothing is tagged or published.
3. The command knows where it runs. The first thing the release command does is ask whether it is inside the shared automation. Outside it, the command prints how to release properly and stops before it changes a file, a tag or a branch. The guard stops a mistake; what stops intent is the next step.
4. The release job publishes under the automation's own identity. The credential that creates the tag and publishes the build is handed to the release job and to nothing else, so the release command has nothing to publish with on a workstation even if the guard is bypassed. The maintainers may also write to the place a release is published to, as `publication_point_protected` says; a release is still cut by the job. In the strongest form no secret is stored anywhere: the registry issues a credential for one run after it has checked which repository, which job and which ref ask for it. Next comes a secret that the job reads from a secret store under its own identity. A long-lived secret that a person created is the weakest form, because the person may keep a copy.
5. One release at a time. Two release jobs never run together; the second waits for the first.
6. Every release has a record. The published release names the run that made it, so anyone can read which commit was built, which checks ran and who pressed the button. Where the tooling allows it, the build also carries a signed statement of the run that produced it.
7. For tests of the release command itself there is a dry mode that builds locally and creates and publishes nothing.

## How to check [[how_to_check: text]]

Read the first lines of the release command for a guard. Read who and what holds the right to publish. For the last few releases, find the automation run of each. In a disposable copy only: run the release command on a workstation and see that it stops before it changes anything.

## Propose [[propose: text]]

A guard at the top of the release command that stops outside the shared automation. A release job that publishes under the automation's own identity, with a credential that only that job receives. A release record that links to its run.

## Recommended [[recommended: text]]

Hold the right to publish in the automation's own identity, with no stored secret. The registry issues a credential for one run after it has checked which repository, which job and which ref ask for it. Nothing exists that a person could have copied. This is stronger than a command that refuses to run elsewhere: a guard that asks where it runs is passed by telling it what it wants to hear, and a credential that does not exist cannot be used.

Record the run by a signed statement. A statement of which repository, which run and which commit produced the build, signed by the automation and published with the build, proves to anyone that the release has a run. A link in the release notes only says so.

## References [[references: [Reference]]]

### factorycrew [[factorycrew]]

- url: https://github.com/umaxfun/factorycrew/tree/v0.5.0
- stack: Python and Bash, GitHub Actions
- look_at: scripts/release.sh, .github/workflows/release.yml, README.md

The release script begins with a guard that exits with a message naming the right way to release unless it runs inside the automation. The workflow publishes with the token issued for that run and stores no secret.

### semantic-release [[semantic_release]]

- url: https://github.com/semantic-release/semantic-release/tree/v26.0.1
- stack: JavaScript, GitHub Actions
- look_at: index.js, .github/workflows/release.yml, package.json

The release tool, which releases itself with itself, detects that it is not in a known automation and switches to a dry run with a warning. It does not stop, and an option turns the guard off. Its own package is published with a provenance statement that names the run.

### attrs [[attrs]]

- url: https://github.com/python-attrs/attrs/tree/26.1.0
- stack: Python, GitHub Actions
- look_at: .github/workflows/pypi-package.yml

There is no publish secret at all: the upload job runs in a named environment and receives a short-lived identity token that the registry checks. The build is attested, so the published package points at the run that built it.

### client-go [[client_go]]

- url: https://gitlab.com/gitlab-org/api/client-go/-/tree/v3.55.0
- stack: Go, GitLab CI
- look_at: .gitlab-ci.yml, .releaserc.json

The release job is included from a shared template, runs only on the default branch of the canonical instance, and reads its release token from a secret store with an identity token issued to that job. The template is the project gitlab-com/gl-infra/common-ci-tasks, files semantic-release.yml and internal/semantic-release/vault.yml.

# A pre-release goes through the release steps and reaches only those who chose it [[prerelease_channel: Practice]]

- theme: [[#release]]
- goes_with: [[#version_from_tag]], [[#release_only_from_ci]], [[#publication_point_protected]]

## Statement [[statement: text]]

A pre-release is a version with a suffix, such as a beta or a release candidate. It goes through the same release steps as a release and reaches only those who chose the pre-release channel. The stable channel never receives it.

## Why [[why: text]]

Without a pre-release channel, a new version is first tried by every consumer at once, and the release steps are tried only when a real release is cut. A fault is then found by everyone. When a pre-release is published by other steps than a release, what was tried is not what will be released. When it leaks into the stable channel, people who never asked for it get an unfinished version.

## Needed when [[needed_when: text]]

Consumers receive a release without a person in between (an update channel, a registry, an automatic deploy), and the team wants a version tried before all consumers get it. A new repository whose build nobody consumes yet does not need this practice.

## Checks [[checks]]

### Same steps [[same_steps: text]]

A pre-release runs the same command and the same job as a release; only the channel it is published to differs.

### Stable never receives it [[stable_never_receives: text]]

A build made from a suffixed tag never appears in the stable channel: the default install, the "latest" pointer and the stable package source do not move.

### Told apart [[told_apart: text]]

A pre-release is marked as one wherever it is published, so nobody takes it for a release.

### Only by choice [[only_by_choice: text]]

A consumer receives a pre-release only after an explicit choice of the pre-release channel or of that exact version.

## Example [[example: text]]

How it works when it is good:

1. Two channels. The stable channel is what a consumer gets by default. The pre-release channel is a place of the same kind (a package source, an update feed, a pointer) that a consumer gets only by choosing it.
2. How a pre-release starts. Someone pushes a tag that is a version with a suffix, for example `v1.4.0-beta.1` or `v1.4.0-rc.2`. A plain tag `v1.4.0` is a release. Nothing else tells them apart, and the list of allowed suffixes is short and written down.
3. What runs. The same job and the same release command as for a release: the checks, the build from the tagged commit, the publish step. The command reads the tag once, at the start, and from it picks the channel. Every later step is shared, so a pre-release tries the real path. The publish step is redirected, not skipped: a pre-release that skips it has not tried it and has reached nobody.
4. Where it lands. Every place a release writes to is on one list: the package source, the update feed, the "latest" pointer, the page of releases. For a suffixed tag each write goes to the pre-release counterpart, or the entry is marked as a pre-release. The step that moves what the stable channel follows is never reached with a suffixed tag.
5. What version it carries. The build carries the full version with the suffix and reports it, and the tag equals it as for any release. A pre-release sorts before the release of the same number, so a consumer on `1.4.0-rc.2` moves to `1.4.0` when it comes out.
6. How a consumer chooses. One documented setting, or one argument of the install command, selects the pre-release channel. Without it neither a fresh install nor an update ever offers a suffixed version. Whoever chose it can go back to the stable channel the same way.
7. How it is marked. In the channel, in the list of releases and in what the product says about itself, the build is labelled as a pre-release.
8. What is refused. A tag that is neither a plain version nor a version with an allowed suffix is refused with a message that shows both forms. A version lower than the one a channel already holds does not move that channel's pointer back.

## How to check [[how_to_check: text]]

Read the release command for the branch that handles a suffixed tag and see where it publishes. List the suffixed tags and what each produced. Compare the stable channel with the list of plain release tags: each entry has one. Install with the defaults and see which version arrives; choose the pre-release channel and look again.

## Propose [[propose: text]]

In the release command, a tag with a suffix selects the pre-release channel and nothing else. Mark pre-release builds where they are published. Document the one setting by which a consumer chooses the channel. Cut a pre-release after every change to the release steps and before a release that follows a long pause.

## Recommended [[recommended: text]]

Refuse a suffix that is not on the list. A mistyped tag then cannot fall through to the stable channel.

Keep the stable pointer from moving backwards. A fix for an older line, lower than the version the stable channel holds, goes to a channel of its own.

Order the channels. A consumer who chose beta is not given alpha builds.

Send every build of the default branch to the pre-release channel as well, under a version that sorts before any tag. The channel and its publish steps are then exercised on every merge, not only when someone cuts a pre-release.

## References [[references: [Reference]]]

### vite [[vite]]

- url: https://github.com/vitejs/vite/tree/v8.3.8
- stack: TypeScript, GitHub Actions
- look_at: .github/workflows/publish.yml, scripts/publishCI.ts

One publish job runs the same command for plain and suffixed tags and marks the forge release of a suffixed version as a pre-release. The publish script it calls is the project vitejs/release-scripts, file src/publish.ts: a version with an alpha or beta suffix goes to a registry tag of that name, so the default install does not move, and any other suffix is refused. That project is not pinned here.

### gitlab-runner [[gitlab_runner]]

- url: https://gitlab.com/gitlab-org/gitlab-runner/-/tree/v19.6.0
- stack: Go, GitLab CI
- look_at: .gitlab/ci/release.gitlab-ci.yml, .gitlab/ci/_rules.gitlab-ci.yml, Makefile, ci/version

The unstable and the stable package jobs extend one template with the same script. A tag with a release-candidate suffix matches only the rule of the unstable package repository and a plain version tag the rule of the stable one, and the "latest" image tag is worked out from tags without the suffix. A consumer gets a release candidate only by adding the unstable repository. The unstable jobs also run on every default-branch pipeline. It does not show a pre-release mark on the page of releases.

### electron-builder [[electron_builder]]

- url: https://github.com/electron-userland/electron-builder/tree/v26.0.20
- stack: TypeScript, an updater library inside installed applications
- look_at: packages/electron-updater/src/AppUpdater.ts, packages/electron-updater/src/providers/GitHubProvider.ts

The consuming side of the choice: the updater inside an installed application offers no pre-release unless the application allows it or already runs one, and a consumer on the beta channel is not given alpha builds. It shows nothing of the publishing side.

# The release artifact is built on every default-branch pipeline [[release_artifact_built_in_ci: Practice]]

- theme: [[#release]]
- differs_from: [[#release_only_from_ci]]

## Statement [[statement: text]]

The release artifact is built in CI on every default-branch pipeline.

## Why [[why: text]]

An artifact that is built only on release day breaks unseen: the build stops working, or a component pinned by commit falls far behind the tree, and nothing turns red until someone needs the release. Files that were never meant to ship get into the archive and nobody looks.

## Needed when [[needed_when: text]]

The product ships as a built artifact, such as a bundle or a package.

## Differs [[differs: text]]

`release_only_from_ci` is about where a release may be cut. This practice is about building the artifact all the time, release or not, so that a broken build is seen on the day it breaks.

## Checks [[checks]]

### Built on every pipeline [[built_every_pipeline: text]]

A job builds the shipped bundle from a plain checkout on every default-branch pipeline.

### Stale pin refused [[stale_pin_refused: text]]

The build refuses a pinned component that is older than the tree.

### Nothing internal inside [[nothing_internal: text]]

The bundle carries no internal names and no files that are not meant to ship.

## Example [[example: text]]

How it works when it is good:

1. One build script. The bundle is made by one script, and the release uses the same script. There is no second way to build it.
2. Built on every merge. Every pipeline on the default branch has a job that takes a plain checkout, with nothing left over from earlier runs, and builds the bundle with that script. The bundle is thrown away or kept for a few days; it is not published. The best form is one job for both cases, in which only the last step, the upload, depends on whether this is a release; what a non-release run leaves out (signing, upload) is written down.
3. The pin is checked first. A component inside the bundle is pinned to a commit in a lock file. Before building, the job compares the pin with the newest commit that changed the component. If the pin is older, the job fails and says by how many commits and which command moves the pin. Another form of the same check makes the pinned copy again from the tree and fails on any difference from what is committed.
4. The pin moves with the change. A change that touches the component also moves the pin, in the same merge, so the default branch never holds a stale pin.
5. The contents are checked. After the build, a test reads the list of files in the archive against a written list of what may ship, in both directions, and searches the contents for internal names. An unexpected file, a missing file or an internal name fails the job.
6. A red build is a red default branch. A failed bundle job is handled like any other failure on the default branch, on the day it appears.
7. On release day nothing is new: the release runs the build that passed on the last merge.

## How to check [[how_to_check: text]]

Search the CI configuration for the bundle build. Build the bundle from the current head. Compare the pin with the newest commit that touched the component.

## Propose [[propose: text]]

A build job on the default branch that prints the next pin. Move the pin with merges. A test over the file list and the contents of the archive.

## Recommended [[recommended: text]]

Check the pin by making it again. Make the pinned copy again from the tree, in a clean copy of the repository, and fail on any difference from what is committed. This catches a pin that differs in any way; refusing an older pin catches only one that is behind.

Check the list of shipped files in both directions: a file that is in the archive and not on the list, and a file that is on the list and not in the archive.

Use one job for a release and for every other pipeline, in which only the upload depends on whether this is a release. The same script can still be called in two ways; one job cannot.

## References [[references: [Reference]]]

### curl [[curl]]

- url: https://github.com/curl/curl/tree/curl-8_23_0
- stack: C, GitHub Actions
- look_at: .github/workflows/distcheck.yml, .github/scripts/distfiles.sh, scripts/maketgz, docs/RELEASE-PROCEDURE.md

Every push to the default branch makes the release tarball with the release script under a dummy version and then builds from it. A script compares the file list of the tarball with the tracked files and fails on a file that is unexpected in the tarball or missing from it.

### glab [[glab]]

- url: https://gitlab.com/gitlab-org/cli/-/tree/v1.131.0
- stack: Go, GitLab CI
- look_at: .gitlab-ci.yml, .goreleaser.yml

A build job on the default branch and the release job on tags extend the same template and run the same release tool; the first runs it as a snapshot that signs and publishes nothing.

### attrs [[attrs]]

- url: https://github.com/python-attrs/attrs/tree/26.1.0
- stack: Python, GitHub Actions
- look_at: .github/workflows/pypi-package.yml, pyproject.toml

One job builds and inspects the packages on every push to the default branch and on tags, and the upload job publishes the files that job made. The inspection checks the top-level contents of the built package against a list in the project file.

### kubernetes [[kubernetes]]

- url: https://github.com/kubernetes/kubernetes/tree/v1.37.2
- stack: Go, Prow
- look_at: hack/verify-vendor.sh, hack/make-rules/verify.sh

Shows the pin check only: the script regenerates the vendored copy and the lock files in a clean copy of the tree and fails when the result differs from what is committed.

# A failed deploy restores the previous version by itself and opens an issue [[failed_deploy_rolls_back: Practice]]

- theme: [[#release]]

## Statement [[statement: text]]

A failed deploy restores the previous version by itself and opens an issue.

## Why [[why: text]]

When nobody watches a deploy, a failed one leaves the service down or half-updated until a person notices, and the failure leaves no record to fix the cause from.

## Needed when [[needed_when: text]]

Merges to the main branch deploy without a person watching.

## Checks [[checks]]

### Restores by itself [[restores_itself: text]]

A failed deploy restores the previous version without a person.

### Opens an issue [[opens_issue: text]]

A failed deploy opens an issue.

## Example [[example: text]]

How it works when it is good:

1. Two slots. The place the service runs from has two slots: current, which serves, and previous, which holds the version that served before. A deploy never overwrites the running version. On the very first deploy the previous slot is empty: a failure then leaves nothing serving, and the issue says so.
2. The deploy. A merge to the main branch starts it. The new version is put next to the old one, and the service is switched to it. The old one becomes previous and stays ready to run.
3. The check after the switch. A smoke test asks the running service the few things that prove it works: it answers, it reports the new version, one real request goes through. The test has a time limit. A stricter form runs the same test on the new version before the switch; a failure then means the switch never happens.
4. On success nothing more happens; previous is kept until the next deploy.
5. On failure the deploy switches the service back to previous by itself, runs the same smoke test on it, and ends red.
6. The record. The failed deploy opens an issue that says which version failed, which check failed and with what answer, which version is serving now, and where the log of the run is. One failure opens one issue: the deploy looks for an open issue with the same fixed title first, and a repeat adds a note to it.
7. What is refused. A new deploy does not start while the issue of the last failed one for the same version is open, so the same broken version is not retried in a loop.
8. The drill. From time to time, in a copy of the setup, a deploy is made to fail on purpose to see that the previous version comes back and the issue appears.

## How to check [[how_to_check: text]]

Read the deploy configuration for a current and a previous slot, a check after deploy and a rollback step. Read the deploy history: what was left running after each failed deploy, and what was filed. In a disposable copy only: force a failing check after deploy and see what is left running and what was filed.

## Propose [[propose: text]]

A current and a previous slot, a smoke test after deploy, and on failure a rollback and an issue.

## Recommended [[recommended: text]]

Check the new version before the switch. Start the new version beside the old one, run the smoke test against it, and switch only when it passes. A failure then means that the switch never happened and no consumer saw the broken version. This is stronger than switching and rolling back. The rollback stays, for a fault that shows only after the switch.

## References [[references: [Reference]]]

### argo-rollouts [[argo_rollouts]]

- url: https://github.com/argoproj/argo-rollouts/tree/v1.10.2
- stack: Go, GitHub Actions
- look_at: rollout/service.go, rollout/bluegreen.go, test/e2e/analysis_test.go

A deploy controller with two slots: after the switch a timed check runs, and when it fails the controller points the service back at the previous version and ends in a failed state. The end-to-end test named for a failed check after promotion shows the whole path. It files no issue.

### auto-deploy-image [[auto_deploy_image]]

- url: https://gitlab.com/gitlab-org/cluster-integration/auto-deploy-image/-/tree/v2.152.0
- stack: Bash, GitLab CI
- look_at: src/bin/auto-deploy, .gitlab/ci/test.gitlab-ci.yml

The deploy script upgrades in a mode that waits for the new version to become healthy and undoes the upgrade by itself when it does not; the mode is on by default. A pipeline job makes a deploy fail on purpose and checks what is left. It files no issue.

### kamal [[kamal]]

- url: https://github.com/basecamp/kamal/tree/v2.12.0
- stack: Ruby, GitHub Actions
- look_at: lib/kamal/cli/app/boot.rb, lib/kamal/cli/healthcheck/barrier.rb, test/integration/broken_deploy_test.rb

A deploy tool that stops the old version only after the new one has passed its health check; on failure it stops the new one and the old one keeps serving. The integration test deploys a broken version and asserts that the first version is still up. It files no issue.

### data.gov [[data_gov]]

- url: https://github.com/GSA/data.gov
- stack: Bash and YAML, GitHub Actions
- look_at: .github/workflows/deploy-template.yml, .github/deploy_failure.md

Shows the issue only: the deploy workflow runs a smoke test, and when a deploy from the main branch fails it opens an issue from a template with the commit and a link to the run, or updates the one that is already open. Nothing switches back.

# Fakes on every change, live trials once per release [[fakes_per_change_live_per_release: Practice]]

- theme: [[#release]]
- differs_from: [[#e2e_passes_on_this_runs_evidence]]

## Statement [[statement: text]]

Each change runs a suite with outside services replaced by fakes, and live trials run once per release.

## Why [[why: text]]

Live end-to-end runs on every change cost money and hours, so they get skipped or the queue stalls. With no fakes at all, a change is tested only when a live trial is run, which is late and rare.

## Needed when [[needed_when: text]]

A live end-to-end run costs money or takes too long to run on every change.

## Differs [[differs: text]]

`e2e_passes_on_this_runs_evidence` says what makes one end-to-end check pass. This practice says which checks run when.

## Checks [[checks]]

### Fakes on every change [[fakes_every_change: text]]

A suite with the paid service and every other outside service replaced by fakes runs on every change.

### Live before a release [[live_before_release: text]]

Live trials run before a release, not on every change.

## Example [[example: text]]

How it works when it is good:

1. Two suites over the same path. Both drive the product end to end. One talks to stand-ins for the outside services, the other to the real ones.
2. The stand-ins. Each outside service that costs money or time has a fake inside the repository: a small program that answers like the service, or replies recorded from the real one and played back. The fakes need no network and no account.
3. On every change. The suite with fakes runs on each change before merge. It takes minutes and costs nothing, so it is never skipped, and a red run blocks the merge.
4. Before a release. The live suite runs once, on the commit that is about to be released, and the release waits for it. It is not run on ordinary changes by default; a person can ask for a live run on one change. Between releases it can also run on a timer, so that a break in the outside service is seen before release day.
5. A written list. One page says for each suite when it runs, how long it takes and what it costs, so nobody has to guess why a check did not run on their change.
6. Keeping the fakes honest. When a live trial fails on something the fakes let through, the fake or the recording is corrected in the same change as the fix, and the case is added to the fake suite.
7. Recordings have an age. Recorded replies are made again at a set interval, or when the outside service changes its interface: a timed job records against the real service and proposes the difference as a change for a person to read. Playback fails when a test asks for a reply that was never recorded, so a stale recording is seen on the change that made it stale.

## How to check [[how_to_check: text]]

List which checks run on each change and which run only live, with the cost of each.

## Propose [[propose: text]]

A fake backend for the paid service and recorded replies of every other outside service, used in CI.

## Recommended [[recommended: text]]

Run the live suite on a timer between releases as well, for example daily. A change in an outside service is then found on the day it happens, not on release day.

Make playback strict: a test that asks for a reply that was never recorded fails. A stale recording is then found by the change that made it stale, without waiting for the next recording.

## References [[references: [Reference]]]

### langchain [[langchain]]

- url: https://github.com/langchain-ai/langchain/tree/langchain-core%3D%3D1.8.4
- stack: Python, GitHub Actions
- look_at: .github/workflows/check_diffs.yml, .github/workflows/_test_vcr.yml, .github/workflows/_release.yml, .github/workflows/integration_tests.yml, libs/partners/openai/Makefile

Every change runs unit tests with the network blocked and plays back recorded replies with no keys. The release workflow runs the live tests with real keys in a job that the publish job waits for, and the same live tests also run daily.

### azure-sdk-for-go [[azure_sdk_for_go]]

- url: https://github.com/Azure/azure-sdk-for-go/tree/sdk/storage/azblob/v1.8.3
- stack: Go, Azure Pipelines
- look_at: eng/pipelines/templates/jobs/archetype-sdk-client.yml, eng/pipelines/templates/jobs/ci.tests.yml, eng/pipelines/templates/jobs/live.tests.yml, sdk/internal/recording/recording.go, sdk/storage/azblob/assets.json

The tests of a change run in playback mode against recordings pinned by a tag in a separate repository. Live tests run only in the internal pipeline, and the release stages are conditioned on that pipeline.

### octokit-fixtures [[octokit_fixtures]]

- url: https://github.com/octokit/fixtures/tree/v23.1.2
- stack: JavaScript, GitHub Actions
- look_at: .github/workflows/update.yml, .github/workflows/test.yml, bin/record.js, scenarios/api.github.com/get-repository/normalized-fixture.json

Shows how recordings are kept fresh: a daily job records the replies of the real service again and opens a change with the difference for a person to read. Tests of every change run on the recorded replies; there is no live run tied to a release.

# A publication point is write-protected before anything reads it [[publication_point_protected: Practice]]

- theme: [[#release]]
- goes_with: [[#release_only_from_ci]], [[#prerelease_channel]], [[#integrity_value_apart]]

## Statement [[statement: text]]

Every place a release is published to (the release tag pattern, the package, the channel branch, the index that installed copies read) is write-protected in the same change that creates it, or earlier. Only the maintainers and the release automation may write to it, and the protection is in place before the first consumer reads from it.

## Why [[why: text]]

Without the protection, any ordinary contributor account, or a job in the pipeline of any change, can replace the artifact or the index. An installed copy then offers what the index names, and a person's "yes, update" installs it. Protection that is added later leaves a time when anyone could write, and nobody can say afterwards what was written in it.

## Needed when [[needed_when: text]]

The repository publishes an artifact or an index that some installed thing will read and act on. A repository that publishes nothing yet needs the practice at the moment its first publication point is created.

## Checks [[checks]]

### Protected from the start [[protected_from_start: text]]

Every publication point has a write rule, and the rule is at least as old as the first thing published there.

### Named writers [[named_writers: text]]

The rule lets only the maintainers and the release automation write; an ordinary contributor account and a job of an ordinary change's pipeline are refused.

### Pre-release channel under the same rules [[prerelease_same_rules: text]]

The places of the pre-release channel carry the same rules as the stable ones, and a pre-release has passed with the rules on.

## Example [[example: text]]

How it works when it is good:

1. The points are listed. The design of the release names every place it publishes to: the pattern of release tags, the package or registry entry, the branch or channel consumers follow, and the index that installed copies read to learn that a version is out. The places of the pre-release channel are on the list too.
2. The rule arrives with the point. The change that adds a publication point also adds its write rule. Where the code host keeps such rules as files, the rule is a file in that change, or in a separate repository of rules that has its own review and that a change to the product cannot edit. Where it keeps them as settings, the change says which settings are needed and a maintainer sets them before the change is merged.
3. Who may write a tag. Only the maintainers and the release automation may create a tag of the release pattern; where the code host can ask for it, the tag must be signed. A release tag, once made, is neither moved nor deleted. The rule forbids both to everyone but the maintainers, who repair a bad tag. There is no separate repair role.
4. Building and publishing are two jobs. The release workflow starts with no rights at all, and each job asks for what it needs. The job that builds has read-only rights and no credential. The job that publishes runs nothing from the repository except the upload, and only it receives the right to publish.
5. How the publish job gets the right. It runs in a named environment that can have its own approvers. The credential is handed only to a job that runs for a protected tag or a protected branch, or it is issued for that one run after the registry has checked which repository, which job and which ref ask for it. The pipeline of an ordinary change can build and test, and it never receives the credential.
6. The order inside the release. Before it publishes, the job confirms that it was started for a release tag and that the tag points at the commit it checked out. It uploads the artifact with its checksum and notes, and writes the index last. A run that fails halfway has announced nothing.
7. The pre-release channel is protected the same way. Its package and its tag pattern have the same rules, so a pre-release proves that the maintainers' job still works under them. After the rules are set, one is cut and runs green. In a disposable copy, an ordinary account tries to create a release tag and to upload to the package, and both are refused.
8. The reader comes last. The code that reads the index and offers an update is merged only after the rules are in place.

## How to check [[how_to_check: text]]

List the publication points from the release job. For each, read the write rule and who it names, and compare its date with the date of the first tag, package version or index entry. Read which jobs can receive the publish credential and on which refs. In a disposable copy only: try to create a release tag and to publish from an ordinary account.

## Propose [[propose: text]]

A write rule for every publication point, the pre-release channel included, added in the change that creates the point. A publish credential that only a job on a protected ref can receive. A pre-release cut after the rules are set.

## Recommended [[recommended: text]]

Keep the write rules as files under review, in the repository or, better, in a separate repository that a change to the product cannot edit. A rule that exists only as a setting of the code host cannot be read by an assessor, and nobody can say since when it holds.

Ask for a signed tag from the maintainers or the automation, not only for the right to create one.

Forbid moving and deleting a release tag to everyone but the maintainers.

Split building from publishing. The job that builds has read-only rights and no credential. A separate publish job, in a named environment, receives a credential that is issued for that one run and stored nowhere.

## References [[references: [Reference]]]

### airflow [[airflow]]

- url: https://github.com/apache/airflow
- stack: Python, GitHub Actions with repository settings kept as a file
- look_at: .asf.yaml, .github/workflows/ts-sdk-release.yml

The settings file declares a rule for release tag patterns that forbids moving or deleting such a tag, and the foundation's tooling applies it to the forge. Committers can bypass the rule to repair a bad tag, and it covers the tags of the SDKs only. The package publish job runs in a named environment, checks that it was started for the release tag, and receives a short-lived identity token.

### zuul [[zuul]]

- url: https://opendev.org/openstack/project-config
- stack: Python, Gerrit with Zuul CI
- look_at: gerrit/acls/zuul/zuul.config

The access rules of the code host are files in a separate, reviewed repository: only a named release group may push a signed tag. The pipeline that publishes starts only on a version-shaped tag; see zuul.d/pipelines.yaml in the project zuul/project-config on the same host.

### pip [[pip]]

- url: https://github.com/pypa/pip/tree/26.3
- stack: Python, GitHub Actions
- look_at: .github/workflows/release.yml

The right to publish the package is bound to one job: it runs on a tag, in a named environment, with no stored secret, and the registry issues the credential to that job only. Who may push the tag and who approves the environment are forge settings that the file does not show.

# What proves a download is genuine comes by another path than the download [[integrity_value_apart: Practice]]

- theme: [[#release]]
- goes_with: [[#publication_point_protected]]

## Statement [[statement: text]]

A checksum published next to an artifact is used only to detect damage on the way. What a consumer trusts as proof that the artifact is genuine comes by a path that whoever can replace the artifact cannot also write: a signature made with a key held elsewhere, or a digest pinned in a different, protected place.

## Why [[why: text]]

An integrity value that travels with the thing it protects is a check against damage, not against forgery. Whoever can replace the artifact replaces the checksum in the same stroke, and the check passes on the forged copy. The words "checksum verified" then make people and installed copies trust a download that nothing has vouched for.

## Needed when [[needed_when: text]]

Something downloads an artifact and acts on it (installs it, updates to it, runs it). A build that a person fetches and inspects by hand does not need this practice.

## Differs [[differs: text]]

`publication_point_protected` is about who may write to the place a release is published to. This practice is about what the consuming side may conclude from a value it reads there. Either can hold without the other: a protected place can still serve a checksum that an updater takes for proof, and a signed artifact can sit in a place anyone can write to.

## Checks [[checks]]

### Named for what it is [[named_for_what_it_is: text]]

The checksum that sits next to the artifact is described, in the documentation and in the messages of the installing program, as a check against damage only.

### Kept apart [[kept_apart: text]]

The value that decides whether the artifact is genuine (a public key, or a pinned digest) is kept where the identities that can write the artifact cannot write.

### Refused before use [[refused_before_use: text]]

The consumer checks before it unpacks or runs anything and stops when the check fails; skipping the check takes an explicit, visible choice.

## Example [[example: text]]

How it works when it is good:

1. Two questions. A download raises two: did it arrive whole, and is it what the publisher made? They are answered by different values.
2. The first value. The publisher puts a checksum next to the artifact. The consumer compares it after the download and takes a match to mean "not damaged", nothing more.
3. The second value, by signature. The release job signs the artifact, or the list of what is published, with a key that is not stored at the place of publication. The consumer carries the public half, or its fingerprint: it came inside the installed copy, among the copy's own files. The consumer verifies the signature before it trusts anything the list says and before anything is unpacked. A list signed by another key, or by more than one signer, is refused, so a mirror that can replace the list still cannot make it pass.
4. The second value, by a pinned digest. Where there is no signature, the consuming side writes down, in its own repository, the address of the exact artifact it accepted and its digest, side by side, in a change that someone reviewed. Every later download must match that record, wherever it comes from, and a new version is a reviewed change of both lines. The install runs in the mode that refuses anything with no recorded digest, so a download that nobody pinned fails.
5. The second value, by provenance. The release job publishes a signed statement of which repository, which run and which commit built the artifact, recorded in a log the publisher cannot rewrite. The consumer checks the statement against the repository it expects.
6. Failure stops everything. On a mismatch the consumer keeps what it had, shows the expected and the received value, and installs nothing.
7. Changing the trusted value is a reviewed change. A new signing key, or a new pinned digest, enters through review, never through the channel it guards. A source the consumer meets for the first time has no such value yet: the first key seen is recorded and every later download must match it, and the documentation says that this first meeting is taken on trust.

## How to check [[how_to_check: text]]

Read the code or script that downloads and installs: which value it compares, where that value comes from, and whether the same identity can write both the value and the artifact. Read what the documentation and the messages of the installing program claim after a checksum match. In a disposable copy only: replace an artifact and its neighbouring checksum together and see whether the consumer installs it.

## Propose [[propose: text]]

Sign the artifact or its checksum list in the release job with a key kept away from the place of publication, and ship the public half inside the consumer. Or pin the digest on the consuming side in a reviewed change. Say in the documentation what the neighbouring checksum proves and what it does not. Until a signature or a pinned digest exists, the only thing that vouches for the artifact is the write protection of the place it is published to: say so in the documentation in plain words. The practice does not hold then.

## Recommended [[recommended: text]]

Refuse whatever has no recorded digest. In that mode a download that nobody pinned fails. A check that runs only where a digest exists lets a forgotten pin through.

Pin what the release job itself downloads: its build tools by digest in a lock file, and the steps it borrows from others by commit. Otherwise the thing that signs is itself unverified.

## References [[references: [Reference]]]

### homebrew-core [[homebrew_core]]

- url: https://github.com/Homebrew/homebrew-core
- stack: Ruby, GitHub Actions
- look_at: Formula/j/jq.rb

The pinned digest lives in the consuming side's own repository and changes only through a reviewed change, while the artifact is served from the publisher's host. The client refuses a mismatch; see Library/Homebrew/extend/pathname.rb and Library/Homebrew/downloadable.rb in the repository Homebrew/brew.

### fdroidclient [[fdroidclient]]

- url: https://gitlab.com/fdroid/fdroidclient/-/tree/2.0.3
- stack: Kotlin, GitLab CI
- look_at: app/src/main/assets/default_repos.json, libs/index/src/androidMain/kotlin/org/fdroid/index/JarIndexVerifier.kt, libs/index/src/androidMain/kotlin/org/fdroid/index/v2/EntryVerifier.kt

The expected signing certificate of the index ships inside the installed client, and the client throws when the downloaded index is signed by another one. A mirror that can replace the index cannot write the certificate.

### pip [[pip]]

- url: https://github.com/pypa/pip/tree/26.3
- stack: Python, GitHub Actions
- look_at: build-project/build-project.py, build-project/pylock.toml, .github/workflows/release.yml

The tools that build the release are downloaded from a registry, and their digests are pinned in a lock file in the repository; the install runs in the mode that refuses anything without a matching digest. The workflow pins the actions it uses by commit. It shows the Recommended point on pinning what the release job downloads, and none of the three Checks.

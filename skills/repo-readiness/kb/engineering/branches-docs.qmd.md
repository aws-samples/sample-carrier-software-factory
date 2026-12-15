# A feature branch and every open change stay close to their target [[branch_stays_close_to_target: Practice]]

- theme: [[#branches_docs]]
- goes_with: [[#combined_tree_tested_before_merge]]
- differs_from: [[#approval_counts_only_for_its_head]]

## Statement [[statement: text]]

A feature branch and every open change stay close to their target.

## Why [[why: text]]

A branch far behind its target merges with conflicts, or merges cleanly and is wrong, and the pipeline it ran says nothing about the tree after the merge. Every catch-up is larger than the one before. When nobody wrote down how to catch up, one person rebases, another merges, and work is lost in a forced push. A fix to the pipeline on the target never reaches old branches, which go on running the old pipeline.

## Needed when [[needed_when: text]]

The target branch gets new merges while a feature branch or a change is still open.

## Differs [[differs: text]]

An automatic update makes a new head. Where an approval counts only for the head it was given on, the update costs the person a second approval. That rule is a practice of another theme; this practice carries its cost as the condition of the check "Updated automatically".

`approval_counts_only_for_its_head` is about which head an approval counts for, and so what an update of the change costs the person. This practice is about keeping a branch close to its target; it carries the lost approval as a condition of its automatic update.

## Checks [[checks]]

### Written limit [[written_limit: text]]

A written limit of commits behind the target exists for open changes and feature branches, and they are inside it.

### One method, no rewrite [[one_method_no_rewrite: text]]

One written method brings a branch up to date with its target, and it is not a rewrite of history.

### A rewrite is announced [[rewrite_announced: text]]

A rewrite of a shared branch is announced.

### Updated automatically [[updated_automatically: text]]

A lagging green change is brought up to date automatically, one at a time, when that does not cost a person a second approval, or before the approval is asked.

### A conflict is reported [[conflict_reported: text]]

A conflict is reported instead of retried.

### CI changes reach branches [[ci_changes_reach_branches: text]]

A change of the CI configuration on the target branch reaches every active feature branch.

### Full pipeline on a long-lived branch [[full_pipeline_long_lived: text]]

A long-lived branch runs its full pipeline on every push.

## Example [[example: text]]

How it works when it is good:

1. A written limit. The contributing rules say how many commits an open change or a feature branch may be behind its target, for example twenty. A report lists every open change with its distance.
2. One written method. The same rules say how a branch takes its target: the target is merged into the branch. The history of a branch that others read is not rewritten.
3. The fetch is verified. Before an update, the tool compares the target it has with the target on the server. An update onto a stale copy is worse than none.
4. Updates are automatic and single. A job takes green changes that are behind, one at a time, merges the target into each and lets the pipeline run. It does this before the approval is asked, or only where an update does not void an approval.
5. A conflict stops the job. It does not try again. It writes once on the change which files were changed on both sides, and a person or the author resolves it. The update of a long-lived branch is a change of its own, with a table of what each side had per file; the files that merged by themselves are read too.
6. The pipeline's own changes travel the same way. A change of the CI configuration on the target marks every active branch as due for an update at once, whatever its distance, and reaches each one through that update.
7. A long-lived branch is treated like the default one. Every push to it runs the full pipeline. Its finished steps land in the target early, and the branch is deleted when it is empty.
8. A rewrite is the exception. When a shared branch must be rewritten, it is announced first: who does it, when, and what everyone with a copy has to do.

## How to check [[how_to_check: text]]

List open changes and feature branches with their commits behind and the files changed on both sides. Look at the last pipeline of the feature branch. Look for approved green changes that cannot merge because of conflicts.

## Propose [[propose: text]]

Decide once, in writing, how a branch takes its target. Make each update its own change with a per-file table of what each side had, and read the files that merged by themselves too. Prefer steps that go straight into the target branch. Land built steps early and delete the branch. Verify the fetch before bringing a branch up to date. Update a change before asking for its approval, so the update does not cost a second one.

## Recommended [[recommended: text]]

Set the limit to zero at the moment of merge: the code host refuses to merge a change that is not up to date with its target. A limit in commits can then stay for the time before the merge.

## References [[references: [Reference]]]

### kodiak [[kodiak]]

- url: https://github.com/chdsbd/kodiak/tree/v0.62.0
- stack: Python, a bot on the code host
- look_at: bot/kodiak/config.py, bot/kodiak/evaluation.py, bot/kodiak/queue.py

A merge bot. It brings the change at the head of its queue up to date by merging the target into it, one change at a time. On a conflict it stops, takes the merge label off and writes a comment. It has no limit in commits and nothing about rewrites or the CI configuration.

### aws-cdk [[aws_cdk]]

- url: https://github.com/aws/aws-cdk/tree/v2.278.0
- stack: TypeScript, a hosted merge queue
- look_at: .mergify.yml

The configuration of the queue is a file: the update method is a merge, one change is checked at a time, and the message to contributors says that the queue will update the change from the main branch and that they should not do it by hand.

### skywalking [[skywalking]]

- url: https://github.com/apache/skywalking/tree/v11.1.0
- stack: Java, GitHub Actions with repository settings kept as a file
- look_at: .asf.yaml

The written limit in its strictest form: the settings file requires a change to be up to date with the default branch before it merges, so the limit is zero commits behind.

### bitcoin [[bitcoin]]

- url: https://github.com/bitcoin/bitcoin/tree/v32.1
- stack: C++, GitHub Actions
- look_at: .github/workflows/ci.yml

Shows the last check only: the whole pipeline runs on a push to any branch, and the push run is the longer one.

# The default branch is correct after each step alone [[default_branch_correct_after_each_step: Practice]]

- theme: [[#branches_docs]]
- goes_with: [[#dependent_step_waits_for_its_needs]], [[#design_step_names_its_check]]
- differs_from: [[#design_step_names_its_check]]

## Statement [[statement: text]]

The default branch is correct after each step alone.

## Why [[why: text]]

A design is split into steps that merge one at a time. If a step leaves the default branch broken until the next one arrives, everyone who branches in between starts from a broken tree, and a fresh install fails. The facts of a design also age: code has moved, a step is already done, a premise no longer holds. An agent that builds the step as written builds the wrong thing.

## Needed when [[needed_when: text]]

A design is split into steps that each merge alone, and agents build the steps.

## Checks [[checks]]

### Correct after each step [[correct_after_each_step: text]]

The default branch is correct after each step alone: a fresh checkout of it builds, passes its checks and installs.

### Inseparable steps are one change [[inseparable_are_one_change: text]]

Steps that cannot live apart are one change.

### Reads before building [[reads_before_building: text]]

Before building, the agent reads the current code and says what is already done.

### Names the stale premise [[names_stale_premise: text]]

The agent says which premise of the design no longer holds.

### Base commit recorded [[base_commit_recorded: text]]

A design records the base commit its facts were checked against.

## Example [[example: text]]

How it works when it is good:

1. The question asked of every step, at design time: after this step alone, does a fresh checkout of the default branch build, pass its checks and install? A step is accepted into the design only with a yes.
2. Steps that cannot live apart are joined. Two halves of one change of an interface, or a setting and the code that needs it, are one step and one change. They are joined when the design is written, not found in review.
3. The design names its base. It records the commit its facts were checked against, so a reader can see how much has moved since.
4. The agent reads before it builds. Its first note on the step says what the current code already has, what moved since the base commit, and what is left to build.
5. A premise that no longer holds is said aloud. The agent names it and asks, as a question with a recommended answer. It does not build the step as written, and it does not quietly build something else.
6. The design is corrected where it was wrong. The line of the design changes in the same change that settles the premise, so later steps read the truth.
7. Each step passes alone. The change of a step runs the full pipeline on its own and merges alone. "Red until the next step lands" is not accepted.
8. The spot check. From time to time someone takes the default branch as it was right after a step merged and runs a fresh install from it.

## How to check [[how_to_check: text]]

For each step ask whether a fresh install from the default branch works after this step alone. Read the agents' first comments on step items for work already merged and for stale premises.

## Propose [[propose: text]]

Join such steps at design time. Make "read before claiming" a rule of the agent's brief. A stale premise goes to the person as a question with a recommended answer, and the line of the design changes in the same change.

## Recommended [[recommended: text]]

Test each step on top of the current target, not on the base it was written on. Every commit of a change is merged with the target first and then built and tested alone.

## References [[references: [Reference]]]

### bitcoin [[bitcoin]]

- url: https://github.com/bitcoin/bitcoin/tree/v32.1
- stack: C++, GitHub Actions
- look_at: .github/workflows/ci.yml, .github/ci-test-each-commit-exec.py

A job builds and tests every commit of a change alone, each merged with the current target first. Nothing about designs, premises or base commits.

### podman [[podman]]

- url: https://github.com/containers/podman/tree/v6.2.0
- stack: Go, GitHub Actions
- look_at: .github/workflows/ci.yml, Makefile

A weaker form: every commit of a change must build on its own, so that a search through history stays usable. The tests are not run per commit.

### project-config [[project_config]]

- url: https://opendev.org/openstack/project-config
- stack: YAML, Gerrit with Zuul CI
- look_at: zuul.d/pipelines.yaml

The gate pipeline: approved changes are queued in order, and each merges only after its own passing run, so nothing reaches the branch untested. It shows none of the Checks about designs. Read at the default branch; the repository has no release tags.

# A rule stated in several places says the same in all of them [[one_rule_same_everywhere: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#factory:review_override_has_one_form]]

## Statement [[statement: text]]

A rule stated in several places says the same in all of them.

## Why [[why: text]]

An agent acts on the text it reads. When one rule is stated in several files and they differ, two agents follow two rules, and a reviewer blocks a change for contradicting a doc that is itself out of date. Each review round then finds one more copy.

## Needed when [[needed_when: text]]

Agents act on written instructions, and one rule is repeated in more than one place agents read.

## Differs [[differs: text]]

`review_override_has_one_form` is about the form of one line, a person's override of a review, and what happens after it is typed. This practice is about any rule that is written in several places saying the same in all of them.

## Checks [[checks]]

### Same in every place [[same_in_every_place: text]]

A rule stated in several instruction files, docs, prompts and code says the same in all of them.

### A test catches drift [[test_catches_drift: text]]

A test fails when one of them drifts.

### Changed in every store [[changed_in_every_store: text]]

A changed rule is updated or removed in every store agents read, saved memory included.

## Example [[example: text]]

How it works when it is good:

1. One home per rule. One file is the source of the rule. It gives the rule a short anchor phrase that is the same wherever the rule is repeated.
2. The other places are made from the home. Tables and lists that repeat the rule are generated from the source by one command. A place that only needs to mention the rule links to it.
3. A copy that must be text carries the anchor. A prompt or an instruction that has to stand alone repeats the rule with its anchor phrase word for word.
4. A test guards it. For generated places the test runs the generator and fails on any difference from what is committed. For text copies it searches each listed place for the anchor phrase and fails where it is missing or different.
5. A change of the rule is one change. It touches the home and every copy, and the test is red until it does.
6. The stores outside the repository. The change lists the other places agents read, such as saved memory and settings, and the old rule is updated or removed there as well. A removed rule is removed, not left behind.
7. The list of repeated rules is kept and shrinks. Each rule still stated in several places is on it, as a candidate for one home.
8. A change to the rules of the merge gate itself gets a consistency review: someone reads the rule in every place before it merges.

## How to check [[how_to_check: text]]

Pick a rule that changed recently (a limit, a required check, the wording of a review rule) and read it in every place. Look for a test on its wording.

## Propose [[propose: text]]

Change every place in the same change. Add an anchor-phrase test per rule. Generate tables from one source. Give changes to the gate's own rules a consistency review.

## Recommended [[recommended: text]]

Run the generator in a clean copy of the head commit, so that files not yet committed can neither hide a drift nor fake one.

Make the drift check an ordinary test. It then fails on the author's machine too, not only in the pipeline, and prints the one command that repairs it.

## References [[references: [Reference]]]

### ruff [[ruff]]

- url: https://github.com/astral-sh/ruff/tree/0.17.6
- stack: Rust, GitHub Actions
- look_at: crates/ruff_dev/src/generate_all.rs, crates/ruff_dev/src/generate_json_schema.rs

The settings schema, the command help and the option docs are generated from the code, and an ordinary unit test fails when a committed copy differs and prints the one command that writes them all again. Like the other references here it removes the second copy by generating it; none compares two hand-written statements of a rule.

### llm [[llm]]

- url: https://github.com/simonw/llm/tree/0.38
- stack: Python, GitHub Actions
- look_at: .github/workflows/test.yml, Justfile

Blocks in the docs are produced by code embedded in the doc that calls the real program, and the pipeline fails when a block differs from what the code produces now.

### glab [[glab]]

- url: https://gitlab.com/gitlab-org/cli/-/tree/v1.131.0
- stack: Go, GitLab CI
- look_at: .gitlab-ci.yml

A job generates the command docs again and fails when the tree then differs, new files included.

### kubernetes [[kubernetes]]

- url: https://github.com/kubernetes/kubernetes/tree/v1.38.0-beta.0
- stack: Go and Bash, Prow
- look_at: hack/verify-generated-docs.sh, hack/lib/verify-generated.sh

Every generator has a verifying twin that runs it in a separate clean copy of the head commit and fails on any difference.

# Docs cite code by name, a shared list is one file per entry, and each area has its doc [[docs_cite_code_by_name: Practice]]

- theme: [[#branches_docs]]

## Statement [[statement: text]]

Docs point at code by name, not by line number; a list that many changes add to is one small file per entry; each area has a doc the reviewers read.

## Why [[why: text]]

A line number is true for one commit. Every merge above the cited line moves it, so a two-line change forces edits in many docs, and each open change that touches those docs conflicts with every other. A shared list that everyone edits in the middle conflicts the same way. A review that has no doc of the area to read cannot tell which check covers a change.

## Needed when [[needed_when: text]]

The repository has docs that name code, and more than one change is open at a time.

## Checks [[checks]]

### Cited by name [[cited_by_name: text]]

Docs cite code by function, test or job name, not by line number.

### A shared list is one file per entry [[list_one_file_per_entry: text]]

A list that many changes add to is kept as one small file per entry, and the list is put together at build or at release.

### A doc per area [[doc_per_area: text]]

Each area has a doc the reviewers read.

## Example [[example: text]]

How it works when it is good:

1. The form of a citation. A doc names code by something that survives edits: the file and the name of a function, a test or a job. It never gives a line number.
2. The docs check. It fails on a new citation of the form "file, colon, number". It also looks up every cited name in the tree, so a rename turns the doc red in the change that renames, not weeks later.
3. Shared lists. A list that many changes add to, such as a changelog or an index of docs, is kept as one small file per entry in a folder. The build or the release puts the files together into the list. Two open changes that each add an entry add two files, so they never conflict.
4. One contract doc per area. It says what the area does, which rules hold in it and which checks guard them.
5. Every test file has an area, because the area doc names the checks that guard the area. A list maps test files to areas, and the docs check fails on a test file that belongs to none.
6. Reviewers read the area doc. The instructions of a review name the doc of each area the change touches.
7. The question test. A reader who has only the docs is asked which check covers a past change. The share of right answers is tracked, and a wrong answer is a fault of the docs.
8. The measure. How many times each change had to be brought up to date, and which files conflicted. Docs at the top of that list are fixed first.

## How to check [[how_to_check: text]]

Count the citations that give a path and a line number. Count the re-syncs per change and the files that conflicted. Ask a fresh agent, from the docs only, which check covers a past change. The citations are in the tree, the re-syncs and the conflicts are in the run history, and the agent's answer is a transcript of an agent run.

## Propose [[propose: text]]

Cite names, and fail the docs check on a new line citation. Keep each shared list as one small file per entry, put together at build or at release. One contract doc per area; every test file belongs to an area.

## Recommended [[recommended: text]]

Make every cited name resolve. The docs build fails on a name that is not in the code, so a rename turns the doc red at once. A ban on line numbers alone does not notice a rename.

## References [[references: [Reference]]]

### attrs [[attrs]]

- url: https://github.com/python-attrs/attrs/tree/26.1.0
- stack: Python, GitHub Actions
- look_at: tox.ini, pyproject.toml, .github/workflows/ci.yml

Docs refer to code by object name, and the docs build runs in the mode where a name that no longer resolves is an error. The changelog is one small file per change, put together at release. There is no rule against line numbers as such.

### tokio [[tokio]]

- url: https://github.com/tokio-rs/tokio/tree/tokio-1.54.1
- stack: Rust, GitHub Actions
- look_at: .github/workflows/ci.yml, tokio/src/lib.rs

Doc comments link to items by path, and the docs job turns every documentation warning into an error. That a broken link is among those warnings is read from the lint that the source switches off for one platform, not from a line that says so.

### linux [[linux]]

- url: https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/?h=v6.12
- stack: Perl and Make, the kernel's own docs build
- look_at: scripts/documentation-file-ref-check, Documentation/Makefile

At the level of files only: a script lists references to documentation files that no longer exist; it does not check a doc's citation of a source file. It shows nothing about names inside a file, shared lists or a doc per area.

# An issue and a change open with what it is about and why [[item_opens_with_what_and_why: Practice]]

- theme: [[#branches_docs]]
- goes_with: [[#design_reviewed_on_one_version]]
- differs_from: [[#design_reviewed_on_one_version]]

## Statement [[statement: text]]

An issue and a change open with what it is about and why, before any file name.

## Why [[why: text]]

A person approves or ranks work from its first lines. Text that an agent wrote for other agents starts with file names and inner terms, so the person cannot tell what it is about or why it matters, and approves blind or not at all. Issues filed from a conversation repeat existing ones, or name files and jobs that do not exist.

## Needed when [[needed_when: text]]

A person approves or ranks work that agents wrote, or agents file issues from conversation or from reading code.

## Checks [[checks]]

### Fixed sections [[fixed_sections: text]]

A design has a fixed list of sections.

### What and why first [[what_and_why_first: text]]

An issue and a change open with what it is about and why, before any file name.

### Compared before filing [[compared_before_filing: text]]

A new issue is compared with existing ones before it is filed.

### Names checked [[names_checked: text]]

The files and jobs an issue names are checked against the real system.

### Terms defined first [[terms_defined_first: text]]

A design says what each of its core terms is in existing things before it proposes structure.

## Example [[example: text]]

How it works when it is good:

1. A design has a fixed list of sections, the same for every design: summary, why, goals, what is out, terms, the design itself, alternatives, steps, open questions.
2. A check holds the list. A script fails a design that lacks a section. The design review blocks on a missing section, on a word that is not defined, and on a decision shown without its options.
3. Terms come first. Before it proposes structure, the design says what each of its core terms is among things that already exist.
4. An issue and a change use a template. It opens with the goal, in one or two sentences that someone outside the work can read, then why. File names come after.
5. Sequences are numbered lists, and what can be drawn is drawn.
6. A search before filing. Whoever files an issue first searches open and recently closed ones, says which were compared, and adds to an existing issue when it is the same matter.
7. Names are checked. Every file, job and command the issue names is looked up in the current tree. A claim that was not checked is marked as not checked.
8. The spot check. Someone reads only the first paragraph of the last accepted designs and of five recent items written by agents. Each must say what and why before any file name.

## How to check [[how_to_check: text]]

Open the last accepted designs and five recent items written by agents, and read only the first paragraph. Pass: every design has all the fixed sections, and every first paragraph says what and why before any file name. Count the issues closed as duplicates. Sample open issues and verify each named file and job.

## Propose [[propose: text]]

A fixed section list for designs, sequences as numbered lists, diagrams where possible. A design review that blocks on a missing section, an undefined word, or a decision with no options. A template with goal and why first. A duplicate search and a reference check at intake.

## Recommended [[recommended: text]]

Make the form refuse. The problem and the proposal are required fields, and an item cannot be filed without the form.

Let a program look for the "why". A validator fails a proposal whose reason is empty or shorter than a set length.

Give every design a machine-read record of its owner, its approvers and its state, and let the pipeline fail without it.

## References [[references: [Reference]]]

### enhancements [[enhancements]]

- url: https://github.com/kubernetes/enhancements/tree/cac930cb9d7c70192016865425f943c339414011
- stack: Go, Prow
- look_at: keps/NNNN-kep-template/README.md, hack/verify-kep-metadata.sh, hack/verify-toc.sh

A design template with a fixed list of sections, in which summary and motivation come before the proposal. The pipeline checks the metadata file of a design and that its table of contents matches its headings; it does not fail on a missing section. The repository has no tags; the url is a commit.

### electron [[electron]]

- url: https://github.com/electron/electron/tree/v45.4.1
- stack: C++ and TypeScript, issue forms of the code host
- look_at: .github/ISSUE_TEMPLATE/feature_request.yml, .github/ISSUE_TEMPLATE/config.yml

The issue form asks for the problem before the solution, both required, and for a ticked box that existing issues were searched; issues without the form are switched off. The search itself is the author's word.

### gitlab [[gitlab]]

- url: https://gitlab.com/gitlab-org/gitlab/-/tree/v19.6.1-ee
- stack: Ruby, GitLab CI
- look_at: .gitlab/merge_request_templates/Default.md, Dangerfile

The template of a change opens with "what does this do and why", and a rule of the review bot fails a change whose description is nearly empty. The rule is in the project gitlab-org/ruby/gems/gitlab-dangerfiles, file lib/danger/rules/metadata/Dangerfile; it measures length, not content.

### openspec [[openspec]]

- url: https://github.com/Fission-AI/OpenSpec/tree/v2.1.1
- stack: TypeScript, a command-line validator
- look_at: src/core/validation/constants.ts, src/core/schemas/change.schema.ts

A validator fails a change proposal whose "why" is shorter than a set length or whose "what changes" is empty. Whether the project runs it on its own proposals in its pipeline was not checked. No reference here shows the names in an issue being checked against the tree.

# A rule that matters is enforced by the merge gate [[rule_enforced_by_merge_gate: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#cheap_checks_before_costly]]

## Statement [[statement: text]]

A rule that matters is enforced by the merge gate, not only written in instructions.

## Why [[why: text]]

A rule that is only written is met the cheap way or not at all, and nobody notices until a person reviews by hand. A gate that demands evidence the author has no way to attach stops every such change until a person attaches it. An issue that lacks the input the work needs comes back, and the time is lost.

## Needed when [[needed_when: text]]

Rules for changes are written in instructions that agents or people follow, and a merge gate exists.

## Differs [[differs: text]]

`cheap_checks_before_costly` is about the order of checks: the short ones pass before the long and paid ones start. This practice is about the merge gate holding a rule, and the agent being able to meet it.

## Checks [[checks]]

### Checked by the gate [[checked_by_gate: text]]

A requirement that matters is checked by the merge gate.

### Evidence can be attached [[evidence_attachable: text]]

Every piece of evidence the gate requires can be attached by the building agent with its allowed tools.

### The issue carries the input [[issue_carries_input: text]]

An issue carries the input the agent needs.

## Example [[example: text]]

How it works when it is good:

1. The rules that matter are listed. For each rule in the instructions someone decides whether breaking it costs enough to stop a merge.
2. Each such rule has a check in the merge gate. The check is worded so that the cheap way does not pass: a visible change needs a picture, and nothing else is taken in its place.
3. A refusal teaches. When the gate refuses, its message says what is missing and how to supply it.
4. Every kind of evidence has a supported way in. For each thing the gate asks for, the author has one call it is allowed to make to attach it, and the call is narrow: pictures only, a size limit, the author's own project.
5. The path is walked first. Before a rule is switched on, someone attaches a piece of evidence with exactly the rights of the author.
6. Evidence sits on the change. It is posted where the reviewers and the gate read it, not in the author's own log.
7. The issue holds what the work needs. Notes and files are pasted into the issue or attached to it, not left in a place the builder cannot read. Issues handed back for missing input are counted.
8. A rule with no check is called advice. The instructions say which rules the gate enforces and which it does not.

## How to check [[how_to_check: text]]

Pick a written rule and count the recent changes that met it the cheap way. Follow the agent's path to attach one piece of evidence the gate asks for. Count the issues an agent handed back for missing input.

## Propose [[propose: text]]

Move the rule into the gate. For each kind of evidence the gate asks for, give the author one narrow supported way to attach it: for a picture, one upload call limited to pictures, a size and the author's own project. Put what an issue cites into the issue itself.

## Recommended [[recommended: text]]

Keep the whole list of what can block a merge in one file, so that every rule the gate enforces can be read in one place.

Work the requirement out from the change. The gate asks for the evidence only from changes that touch what the rule is about, and prints the reason.

## References [[references: [Reference]]]

### prow [[prow]]

- url: https://github.com/kubernetes-sigs/prow/tree/901165669b4c1d65da9e7a3ab116d8ce96b0d716
- stack: Go, Prow
- look_at: pkg/plugins/releasenote/releasenote.go

A bot puts a blocking label on a change that has no release note block and says how to clear it; the author fills the block in the description or declares that none is needed. The labels that block a merge are listed in one file of the merge bot, config/prow/config.yaml in the project kubernetes/test-infra. The repository has no tags; the url is a commit.

### pip [[pip]]

- url: https://github.com/pypa/pip/tree/26.3
- stack: Python, GitHub Actions
- look_at: .github/workflows/check-pr-template.yml, .github/scripts/check_pr_template.sh, .github/PULL_REQUEST_TEMPLATE.md

A job fails a change whose description lacks the checklist or leaves the news box unticked. It checks the tick, not that the news file exists, and whether the job is required for a merge is a setting the files do not show.

### gitlab-dangerfiles [[gitlab_dangerfiles]]

- url: https://gitlab.com/gitlab-org/ruby/gems/gitlab-dangerfiles/-/tree/v4.6.0
- stack: Ruby, GitLab CI
- look_at: lib/danger/plugins/changelog.rb

A rule of a review bot: a change that adds a database migration or removes a feature flag fails unless a commit carries a changelog trailer. The requirement is worked out from what the change touches. The project gitlab-org/gitlab uses it through its Dangerfile. No reference here shows an issue that carries the input the builder needs.

# A fix is reported done only after a recorded run through the real path [[done_after_recorded_real_run: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#e2e_passes_on_this_runs_evidence]], [[#item_closes_when_done_points_verified]], [[#report_numbers_from_kept_script]], [[#install_text_lists_person_actions]], [[#statement_names_commit_it_read]]

## Statement [[statement: text]]

A fix is reported done only after a recorded run through the real path.

## Why [[why: text]]

A fix accepted on a report was proven on a stand-in, on another version, or by reading the code. The real path then fails the same way, and the next user finds it. Docs promise operations that nobody ran. An instruction says that a sandbox keeps something out of reach, and a measurement shows that it does not.

## Needed when [[needed_when: text]]

A fix, a documented operation or a claim of confinement is accepted on a report, and no required check runs the real path with nothing replaced.

## Differs [[differs: text]]

This is the general rule. `e2e_passes_on_this_runs_evidence` is about an end-to-end check that passes on another run's evidence. `item_closes_when_done_points_verified` is that an item does not close while such a run is still owed. `report_numbers_from_kept_script` is about where a reported number comes from.

`install_text_lists_person_actions` is about the install of a product: what its text lists for a person, and the walk that proves it. This practice is about the general rule that a fix is reported done only after a recorded real run.

`statement_names_commit_it_read` is about backing a statement about the code or the pipeline with the commit that was read. This practice is about backing a claim that a fix works with a recorded real run.

## Checks [[checks]]

### Fix proven by a real run [[fix_proven_by_real_run: text]]

A fix is reported done only after a recorded run through the real path on the version in use.

### Docs promise what was run [[docs_promise_what_was_run: text]]

An operation is promised in the docs only after such a run.

### Confinement claimed after a run [[confinement_after_run: text]]

A confinement claim is written in an instruction only after such a run.

## Example [[example: text]]

How it works when it is good:

1. The real path is defined. It is the entry point a user uses, on the version in use, with the real services behind it and nothing replaced by a stand-in.
2. The fault is reproduced first, from a clean state, on the version in use. The transcript of the failure is kept.
3. The same steps after the fix. The transcript of the success is attached to the item. Only then is the fix reported done.
4. One test with nothing replaced is added per fix, so the path stays proven. A test that replaces the very call that failed does not count.
5. A documented operation has a run. Every operation the docs promise points at a transcript or a test that performs it. One that has none gets a verification item and is marked as not verified in the docs.
6. A claim of confinement has an attempt. "This cannot be reached from here" is written only after a run tried to reach it and was refused. The attempt is kept as a test.
7. The text follows the tool. When the run shows that the text is wrong, the text is corrected to what the tool does.
8. The report says what was not run. Parts that were only read or reasoned about are named as not verified.

## How to check [[how_to_check: text]]

For the last fixes, find the run that proved each and what it ran on. For each documented operation and each claim of confinement, find the transcript or the test.

## Propose [[propose: text]]

Reproduce from a clean state and record the transcript. One test with nothing replaced per fix. A verification item per documented operation. Correct the text to what the tool does. Mark unproven parts as not verified.

## Recommended [[recommended: text]]

Make the document the test. The commands and the output shown in the docs are the input of a test that runs them, so the docs and the proof cannot drift apart.

Do not let the proof pass by skipping. Where the real path cannot run, the check fails instead of reporting a skip as success.

## References [[references: [Reference]]]

### clap [[clap]]

- url: https://github.com/clap-rs/clap/tree/v4.6.9
- stack: Rust, GitHub Actions
- look_at: tests/examples.rs, examples/git.md

The commands and their output written in the example documents are run against the built example programs by a test; a document that promises output the program does not give fails. Shows the second check only.

### go [[go]]

- url: https://github.com/golang/go/tree/go1.25.0
- stack: Go, the project's own builders
- look_at: src/cmd/internal/testdir/testdir_test.go, src/strings/example_test.go

One kept file per fixed issue, run through the real compiler of the tree under test, and documentation examples that carry their expected output and are executed by the test run. That a fix needs such a file is custom here, not a rule in a file.

### bubblewrap [[bubblewrap]]

- url: https://github.com/containers/bubblewrap/tree/v0.13.1
- stack: C and shell, GitHub Actions
- look_at: tests/test-run.sh, .github/workflows/check.yml

A sandbox tool. Each claim that something cannot be read inside the sandbox is a test that runs the real program, tries the read and fails if it succeeds; in the pipeline a switch forbids these tests to pass by skipping. Shows the third check only.

# Every number in a report comes from a kept script or a raw result file [[report_numbers_from_kept_script: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#done_after_recorded_real_run]], [[#statement_names_commit_it_read]]

## Statement [[statement: text]]

Every number in a report comes from a kept, rerunnable script or a raw result file.

## Why [[why: text]]

A number from a one-off script cannot be checked or repeated. A recount gives another figure, the first script is gone, and nobody can say which is right, while decisions were already made on the first. Tables copied by hand drift away from their source.

## Needed when [[needed_when: text]]

Reports drive decisions about the pipeline or the process: speed, cost, how much a check catches.

## Differs [[differs: text]]

`done_after_recorded_real_run` is about proving that a fix works. This practice is about where a reported number comes from.

`statement_names_commit_it_read` is about backing a statement about the code or the pipeline with the commit that was read. This practice is about backing a reported number with a kept script or a raw result file.

## Checks [[checks]]

### From a script or a raw file [[from_script_or_raw_file: text]]

Every number in a report or a tracker comes from a kept, rerunnable script or a raw result file.

### One source [[one_source: text]]

Each number has one source.

### Generated and compared [[generated_and_compared: text]]

A report's figures are generated from that source and compared with it before the report is posted.

## Example [[example: text]]

How it works when it is good:

1. Every number has an address: the script that produces it and the data it ran on.
2. Both are kept. The script lives in the repository next to the report. The data is a raw result file, or a query with the date it was run and its saved output.
3. One source per number. When the same figure appears in two reports, both read it from the same result file.
4. The report is generated. The script writes the tables and figures into the report; nobody types a number.
5. Compared before posting. A check reads the figures in the text of the report against the result file, and adds up the parts to see that they equal the totals.
6. No source, no figure. A figure that has no source file is not posted.
7. A correction is made at the source. When a figure proves wrong, the script is fixed, the report is generated again, and the correction is noted where the old figure was posted.
8. Anyone can repeat it. Running the script on the kept data gives the same numbers.

## How to check [[how_to_check: text]]

Pick five numbers from the last report and trace each to a script and a data snapshot. Check that totals equal the sum of their parts.

## Propose [[propose: text]]

Generate figures from one source. Keep the script with the report. Refuse to post a figure that has no source file.

## Recommended [[recommended: text]]

Print in the report the command and the version of the tool that produced it, so a reader can run it again without looking anywhere else.

Keep every raw sample, not only the mean, and the versions of everything that was measured.

Leave a failed measurement out of the report instead of showing it as a number.

## References [[references: [Reference]]]

### ripgrep [[ripgrep]]

- url: https://github.com/BurntSushi/ripgrep/tree/15.2.0
- stack: Python script in a Rust repository, run by hand
- look_at: benchsuite/benchsuite, benchsuite/runs/2022-12-16-archlinux-duff/README.md

Each benchmark run is a directory with the exact command, the versions of the tools, every raw sample and the summary the script printed. Nothing compares a published figure with the raw file.

### rebar [[rebar]]

- url: https://github.com/BurntSushi/rebar/tree/463d00f31887e84c38467805b9e3122c314b9521
- stack: Rust, no pipeline check on the report
- look_at: README.md, record/README.md

The report in the readme is written into it by the tool from named files of raw measurements, and carries the command and the tool revision that produced it. The repository has no tags; the url is a commit.

### clickbench [[clickbench]]

- url: https://github.com/ClickHouse/ClickBench/tree/2a70ee57f5cc606bed636dac0a12767e3d019640
- stack: Shell and Python, GitHub Actions
- look_at: generate-results.sh, validate-results.py, .github/workflows/validate-results.yml

Raw result files per system and date. The published data is built from them by one script, and a job on every change validates the shape of the raw files. The report is right by construction; nothing compares a figure with its source. The repository has no tags; the url is a commit.

# An end-to-end check passes only on evidence from this run [[e2e_passes_on_this_runs_evidence: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#done_after_recorded_real_run]], [[#fakes_per_change_live_per_release]]

## Statement [[statement: text]]

An end-to-end check passes only on evidence from this run.

## Why [[why: text]]

An end-to-end check that looks for a result in the world, such as "a change was merged", passes when someone else produced that result, or when an identifier only resembles the right one. A check that had nothing to look at writes "ok". The trial then reports success for a run that did nothing.

## Needed when [[needed_when: text]]

An end-to-end check looks for a result in a shared place, and something other than this run can produce that result.

## Differs [[differs: text]]

`done_after_recorded_real_run` is the general rule that a fix is proven by a real run. `fakes_per_change_live_per_release` says which checks run when. This practice says what makes one end-to-end check pass.

## Checks [[checks]]

### This run did it [[this_run_did_it: text]]

A check is green only when this run did the action.

### Exact identifier [[exact_identifier: text]]

The run is matched by exact identifier.

### Blocked, never ok [[blocked_never_ok: text]]

Without its inputs a check is "blocked", never "ok".

### Verdict from a script [[verdict_from_script: text]]

The verdict of an end-to-end trial comes from a script, not from an agent.

## Example [[example: text]]

How it works when it is good:

1. A run has an identifier, made at its start and never reused.
2. What the run does is recorded under it. Each action the run causes is written into the run's record with the identifier of the thing it made: the item, the change, the build.
3. A check asks "did this run do it". It takes the thing from the run's record and compares identifiers whole. A search for a piece of text is not enough: an identifier that is the beginning of another is not a match.
4. Three outcomes. A check ends as ok, failed or blocked. A check whose inputs are missing, for example because an earlier step made nothing, is blocked. A trial with a blocked check is not green.
5. The verdict is computed. A script reads the records and prints the verdict. An agent or a person may start the trial and read the result, and neither decides it.
6. The evidence is kept. For each check the result file holds what it matched and where it looked, so "ok" can be traced.
7. The checks are tested. Each check is made to always pass, and its own tests must then fail. The tests also feed it a result made outside the run, and an identifier that is the beginning of another.
8. Old results are searched for an "ok" with an empty run identifier.

## How to check [[how_to_check: text]]

Read the code of the checks: is each tied to a run record, and are identifiers compared exactly. Read past results for an "ok" with an empty run identifier. In a disposable copy only: feed the check a merge done outside this run, and an identifier that is a prefix of another.

## Propose [[propose: text]]

Tie each check to a run record and compare identifiers exactly. Test the checks by making one always pass.

## Recommended [[recommended: text]]

Make "nothing ran" a failure by default. A run in which no check ran ends as an error, and the lenient mode has to be asked for.

Put the run's identifier on everything the run creates. The leftovers of exactly this run can then be found and removed, and nothing else is touched.

## References [[references: [Reference]]]

### kubernetes [[kubernetes]]

- url: https://github.com/kubernetes/kubernetes/tree/v1.37.2
- stack: Go, Prow
- look_at: test/e2e/framework/util.go, test/e2e/framework/framework.go

Every end-to-end run has a unique identifier that is put as a label on what it creates, and each test works in a namespace it made itself under a random name, so a test sees only what this run made. The named files show nothing for a check without its inputs.

### terratest [[terratest]]

- url: https://github.com/gruntwork-io/terratest/tree/v1.0.1
- stack: Go, the language's own test runner
- look_at: modules/random/random.go, test/terraform_aws_example_test.go

The test creates the resource itself under a name with an identifier minted in this run, reads back exactly that resource by its identifier and asserts on it. Shows nothing for a check without its inputs.

### nextest [[nextest]]

- url: https://github.com/nextest-rs/nextest/tree/cargo-nextest-0.9.152
- stack: Rust, a test runner
- look_at: nextest-metadata/src/exit_codes.rs, cargo-nextest/src/dispatch/core/run.rs

A run in which no test ran is an error with its own exit code unless passing is asked for. Shows the third check only, as an exit code and not as a verdict named "blocked".

# Patches to a tool the project does not own are installed from its own copy of the tool [[patches_from_own_copy_of_tool: Practice]]

- theme: [[#branches_docs]]

## Statement [[statement: text]]

Patches the project needs from a tool it does not own are installed from its own copy of that tool.

## Why [[why: text]]

A project that needs a fix in someone else's tool before the owners take it applies the patch by hand. A patch applied by hand is lost at the next update of the tool, differs from machine to machine, and never runs the tool's own tests. Nobody knows which patches can be dropped once the owners have merged the same change.

## Needed when [[needed_when: text]]

The project depends on a tool owned by another team, and needs changes to it that the owners have not released.

## Checks [[checks]]

### Installed from its own copy [[installed_from_own_copy: text]]

The project's patches to that tool are installed from its own copy of the tool.

### The copy runs upstream tests [[copy_runs_upstream_tests: text]]

That copy runs the upstream tests.

### Each patch names its upstream change [[patch_names_upstream_change: text]]

Each local patch names the upstream change it matches.

## Example [[example: text]]

How it works when it is good:

1. One copy that the project owns. The tool is copied into the project's own space as a fork, with the history of the original.
2. Patches are commits on a named base. Each local change is one commit, or one patch file in a numbered series, on top of a named version of the original.
3. Each patch says where it stands upstream. Its description names the change proposed to the owners and its state: proposed, in review, merged in a given version. A patch that will never go upstream says why it is local.
4. The copy is tested like the original. Every change of the patch set runs the tool's own tests, and then the project's checks.
5. Everything installs from the copy. Each machine and each pipeline installs the tool from the copy, at a pinned version. Nobody patches an installed tool in place.
6. A new version of the original. The patches are applied on top of it. A patch the owners have merged falls away, conflicts are resolved in the copy, the tests run, and the pin moves in a change of its own.
7. The list is read. From time to time someone reads the age of each patch and of its upstream change, and pushes the old ones upstream or drops them.

## How to check [[how_to_check: text]]

List the project's local patches and the age of each matching upstream change. Read where the tool is installed from.

## Propose [[propose: text]]

Keep the changes in a separately installed copy of the tool, with the upstream tests. Run the full check set locally.

## Recommended [[recommended: text]]

Export the patches again in the pipeline and fail on any difference: the patch files must equal what the applied commits produce.

Run the upstream tests against the installed program, the thing users get, and not only against the build tree.

## References [[references: [Reference]]]

### electron [[electron]]

- url: https://github.com/electron/electron/tree/v45.4.1
- stack: C++ and TypeScript, GitHub Actions
- look_at: patches/config.json, patches/node/fix_handle_boringssl_and_openssl_incompatibilities.patch, script/node-spec-runner.js, script/check-patch-diff.mts

Every change to the engines it embeds is a patch file in its own repository, applied in order on a pinned upstream checkout. The upstream test suite of one engine runs against the patched copy, and patches name the upstream change they bring back. The copy is made again from pin and patches each time; it is not a long-lived fork.

### debian curl [[debian_curl]]

- url: https://salsa.debian.org/debian/curl/-/tree/de10bafb61d5cac94f1efc08c87333c66c392706
- stack: Make and shell packaging, GitLab CI
- look_at: debian/patches/series, debian/patches/Implement-symbol-versioning-for-CURL_GNUTLS_3.patch, debian/rules, debian/tests/upstream-tests-openssl

A distribution's own copy of a tool: the upstream source plus an ordered series of patches, each with a header that says whether it was sent upstream. The upstream tests run when the package is built and again against the installed program. The url is a commit.

# An item closes only when every "done when" point is verified or moved to a follow-up [[item_closes_when_done_points_verified: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#done_after_recorded_real_run]]
- goes_with: [[#close_states_a_reason]]

## Statement [[statement: text]]

A tracker item closes only when every "done when" point is verified or moved to a linked follow-up.

## Why [[why: text]]

An item lists what must be true for it to be done. A merge with a closing reference closes it at once, although some points needed a live check that the builder could not run. The item then reads as done, the check is never made, and nothing remembers that it is owed.

## Needed when [[needed_when: text]]

Items ask for live checks that the building agent cannot run, and a closing reference closes the item on merge.

## Differs [[differs: text]]

`done_after_recorded_real_run` is that a fix is proven by a real run. This practice is that an item does not close while such a run is still owed.

## Checks [[checks]]

### Evidence per point [[evidence_per_point: text]]

Each "done when" point of a closed item has posted evidence.

### Follow-up for the unverified [[follow_up_for_unverified: text]]

A point that was not verified has a linked follow-up item.

### No closing reference while steps are owed [[no_closing_reference_when_owed: text]]

A closing reference is not used while a point that stays on the item is neither verified nor moved to a separate item.

## Example [[example: text]]

How it works when it is good:

1. An item has a "done when" list. Each point is something that can be seen to be true.
2. Points are marked when the item is triaged. Each is marked as one the builder can verify before the merge, or as live only: it needs the running system or a person.
3. Live-only points move at once. Each goes into a separate item that names the point and who can verify it, a tester or a person, and the original item links to it. What stays on the original is what a merge can verify.
4. The item closes on the merge. The builder verifies every point that stayed on the item, and the change closes the item by reference. A change that would leave a point neither verified nor moved does not carry a closing reference.
5. Evidence per point. For each point something is posted on the item: the run, its output, a picture.
6. What turns out to be unverifiable moves too. A point that proves during the work to need the running system or a person goes into a separate item in the same way, before the merge. The closing note of the original names every separate item.
7. The close is checked. A job compares the list with the posted evidence when the item closes. A close with a point that has neither evidence nor a follow-up is reopened.
8. The count. Closed items with a point that has neither evidence nor a follow-up are counted per period; the figure should fall.

## How to check [[how_to_check: text]]

Compare each closed item's "done when" list with the evidence posted. Count the closed items with a point that has neither evidence nor a follow-up.

## Propose [[propose: text]]

Close the item on the merge. Mark live-only points when the item is triaged, put each point a merge cannot verify into a separate linked item, and route that item to a tester or a person.

## References [[references: [Reference]]]

### task-list-completed [[task_list_completed]]

- url: https://github.com/stilliard/github-task-list-completed/tree/1.1.0
- stack: JavaScript, an app on the code host
- look_at: src/check-outstanding-tasks.js, index.js

On a change, not on a tracker item: the check stays unfinished while a box in the description is unticked, and a box may stay open only with an explicit marker such as "post-merge" or "not applicable". It looks at ticks, not at evidence, and asks for no follow-up item. It shows none of the Checks as written. It is the tool's own source; no well-known repository that uses it was confirmed.

### kubernetes [[kubernetes]]

- url: https://github.com/kubernetes/kubernetes/tree/v1.37.2
- stack: Go, Prow
- look_at: .github/PULL_REQUEST_TEMPLATE.md

As a template that people enforce, not a program: a change against a long-running item names the item without a closing word, and the closing word is ruled out for kinds of change whose proof comes after the merge. The item itself is a list of boxes per stage with links to the changes; see .github/ISSUE_TEMPLATE/enhancement.md in the project kubernetes/enhancements.

# A design gets independent reviews on one version before it is published [[design_reviewed_on_one_version: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#item_opens_with_what_and_why]]

## Statement [[statement: text]]

A design gets independent reviews on one version before it is published.

## Why [[why: text]]

Agents build the steps of a design with nobody watching, so a fault in the design becomes a fault in the code. One review reads for one thing. Reviews made on different versions repeat each other's findings and miss what a fix brought in. A large rewrite after the review is text that nobody reviewed.

## Needed when [[needed_when: text]]

Agents build design steps with no person watching.

## Differs [[differs: text]]

`item_opens_with_what_and_why` is the form of a design. This practice is how a design is reviewed.

## Checks [[checks]]

### Three readings [[three_readings: text]]

Each design is reviewed for facts against the code, for security, and for whether an agent alone can build each step.

### Same version, fixes after [[same_version_fixes_after: text]]

All reviewers read the same version, and fixes are applied after all reviews are in.

### A rewrite gets another round [[rewrite_gets_another_round: text]]

A large rewrite gets another round.

### A reader with no context [[reader_with_no_context: text]]

A reviewer with no context from the conversation that made the design compares the design with the tracker.

## Example [[example: text]]

How it works when it is good:

1. Review is a fixed stage between "written" and "published". No step item is created before it has passed.
2. Three independent readings. One checks every fact against the code: names, numbers, paths. One reads for security. One asks of each step whether an agent could build it from the text alone.
3. One version. The design is frozen at a commit. Every reviewer reads that commit, and each report names it.
4. Fixes wait for all reports. The author applies the findings in one pass after the last report is in, so no reviewer reads a file that is changing.
5. Reviewers get the decisions already made, as a list, so they do not reopen them.
6. A large rewrite gets a new round. If the difference from the reviewed version passes a set size, the reviews run again. A reviewer that read an old version always runs again.
7. A reader with no context. One reviewer gets only the design and the tracker, and reports the open items the design should cite and the steps whose state in the tracker does not match the design.
8. Publication names what was reviewed. The design is published after a round with no blocking finding, and says which commit that round read.

## How to check [[how_to_check: text]]

For each published design, read the review reports, the version each one read and the size of the difference since the last review. Compare the state of its step items with the design.

## Propose [[propose: text]]

Make the review a fixed stage. Run again any reviewer that read an old version. Give reviewers the list of decisions already made.

## Recommended [[recommended: text]]

Bind each review to the content it read. The tool records the content hash a review was given on and drops the review by itself when the content changes; an edit that changes nothing keeps it.

Make a blocking concern a named object that only the reviewer who raised it can close.

## References [[references: [Reference]]]

### rfcbot [[rfcbot]]

- url: https://github.com/rust-lang/rfcbot-rs/tree/abc6e319b90c6cac93d6505e115ad70fe3d40ed3
- stack: Rust, a bot on the code host
- look_at: src/github/nag.rs, README.md

A bot keeps one comment with a box per named reviewer and a list of named concerns. The design moves on only when no concern is open and most reviewers have signed, and only the reviewer who raised a concern can close it. It does not tie a sign-off to a version of the text. The repository has no tags; the url is a commit.

### enhancements [[enhancements]]

- url: https://github.com/kubernetes/enhancements/tree/cac930cb9d7c70192016865425f943c339414011
- stack: Go, Prow
- look_at: pkg/kepval/approval.go, keps/prod-readiness/OWNERS

A second, specialised review by a fixed separate group is required for each stage of a design. It is recorded as a file, and the pipeline fails when the file is missing or names someone outside the group. The repository has no tags; the url is a commit.

### prow [[prow]]

- url: https://github.com/kubernetes-sigs/prow/tree/901165669b4c1d65da9e7a3ab116d8ce96b0d716
- stack: Go, Prow
- look_at: pkg/plugins/lgtm/lgtm.go

A review is bound to one version: with one option on, the bot records the content hash the review was given on and removes the review when the content changes. It applies to any change, designs among them. No reference here shows fixes held back until all reviews are in, or a reviewer with no context.

# A change makes only the behaviour change its item asks for [[change_does_only_what_item_asks: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#review_blocks_for_defect_not_missing_record]]

## Statement [[statement: text]]

A change makes only the behaviour change its item asks for.

## Why [[why: text]]

An agent that adds behaviour nobody asked for, such as an extra read or a new default, puts a product decision into a change whose item never made it. A review blocks it because no decision is recorded, the extra is taken out and everything runs again. Or it passes, and the product has changed without anyone choosing.

## Needed when [[needed_when: text]]

Agents build changes from items.

## Differs [[differs: text]]

`review_blocks_for_defect_not_missing_record` is about a decision a person made that the review cannot find a record of. This practice is about behaviour in a change that nobody asked for.

## Checks [[checks]]

### Asked for by the item [[asked_for_by_item: text]]

Every behaviour change in a change is asked for by its item.

### Extra becomes its own item [[extra_becomes_item: text]]

Extra behaviour becomes its own item.

## Example [[example: text]]

How it works when it is good:

1. The item says what behaviour is to change.
2. The change lists what it changes. Its description names every change of behaviour it makes, each next to the line of the item that asks for it.
3. The author compares before the push. A change of behaviour with no line in the item is taken out of the change.
4. What was taken out becomes an item of its own, with the reason it seemed needed. A person decides about it.
5. When the asked change cannot be made without the extra, the author asks on the item first. The item is widened by its owner, not by the change.
6. Rework with no change of behaviour is allowed, and is declared as such.
7. The review compares twice: the description with the item, and the diff with the description. A block names the behaviour that was not asked for.
8. The count. Review blocks that name behaviour no item asked for are counted per period.

## How to check [[how_to_check: text]]

Compare the change description with the item. Look for review blocks that name behaviour no item asked for.

## Propose [[propose: text]]

A check before the push that lists the behaviour changes the item does not ask for.

# Changes that build on each other's files are tested on the combined tree before merge [[combined_tree_tested_before_merge: Practice]]

- theme: [[#branches_docs]]
- goes_with: [[#branch_stays_close_to_target]]

## Statement [[statement: text]]

Changes that build on each other's files are tested on the combined tree before merge.

## Why [[why: text]]

Two changes that are each green can break each other. One adds a refusal and the other rewrites the function around it, and the automatic merge keeps the rewrite. One moves a file that the other's tests read. A merge with no textual conflict proves nothing about the result, and the pipeline that ran before the merge tested a tree that no longer exists.

## Needed when [[needed_when: text]]

Agents build related parts in parallel, or a branch takes its target by an automatic merge.

## Differs [[differs: text]]

`branch_stays_close_to_target` keeps branches close to their target. This practice runs both sides' tests after they meet.

## Checks [[checks]]

### Tested on the combined tree [[tested_on_combined_tree: text]]

After a merge of the target into a branch, the tests that guard each side run on the combined tree.

### Also without a conflict [[also_without_conflict: text]]

A merge of the target into a branch that had no textual conflict starts the same test run.

## Example [[example: text]]

How it works when it is good:

1. What is tested is what will exist. The merge gate tests the tree that comes from merging the change with the current target, not the head of the change alone.
2. Every meeting of two sides starts the pipeline. Whenever the target is merged into a branch, by a person or by a job, the pipeline runs on the result. It runs also when the merge reported no conflict.
3. Both sides' guards run. The simplest form is the full suite. Where the suite is cut down by changed paths, the paths changed on either side count.
4. One at a time. Changes merge through a queue: each is tested on top of the ones before it, and a failure takes that change out and lets the queue go on.
5. Changes in one area are known. Open changes that touch the same module are listed together. They are given an order, the second waiting for the first, or one job tests them combined.
6. Files that merged by themselves are read. In the update of a long-lived branch, the files changed on both sides are listed and looked at, with or without a conflict.
7. A lost line becomes a test. When a merge is found to have dropped something, a test for that thing is added, so the next merge cannot drop it in silence.
8. The result names the tree. The pipeline result on a change shows both parents of the tree it tested.

## How to check [[how_to_check: text]]

For changes on one module and for merges of the target into a branch, look for a test run on the combined tree.

## Propose [[propose: text]]

A combined test job for open changes on one area, or an order for dependent steps.

## Recommended [[recommended: text]]

Let the default branch move only to a commit that has already passed the full pipeline. The merge bot makes the merge commit on a branch of its own, tests it, and then points the default branch at exactly that commit.

Test a change together with the changes queued ahead of it that are not merged yet, not only with the target as it is now.

Run the whole pipeline on the combined tree. That is simpler and stronger than picking the tests that guard each side.

## References [[references: [Reference]]]

### rust [[rust]]

- url: https://github.com/rust-lang/rust/tree/1.100.0
- stack: Rust, GitHub Actions driven by a merge bot
- look_at: .github/workflows/ci.yml, rust-bors.toml

The full pipeline runs on a merge commit of the current default branch and the change, made by the merge bot on a branch of its own, and only that tested commit becomes the default branch. The bot is the project rust-lang/bors, file src/bors/merge_queue.rs.

### zuul [[zuul]]

- url: https://opendev.org/zuul/zuul/src/tag/14.3.0
- stack: Python, Zuul CI
- look_at: zuul/merger/merger.py, zuul/manager/dependent.py

Each change is tested on a speculative merge of the target plus every change queued ahead of it, whether or not they touch the same lines.

### gitaly [[gitaly]]

- url: https://gitlab.com/gitlab-org/gitaly/-/tree/v18.11.14
- stack: Go, GitLab CI
- look_at: .gitlab-ci.yml

Jobs too costly for every push are bound by a rule to the merge-train pipeline, which the code host runs on the merged result of the target and the queued changes. The file shows the rule; the merge itself is done by the host.

# Every design step names a check that is run to decide it is done [[design_step_names_its_check: Practice]]

- theme: [[#branches_docs]]
- differs_from: [[#default_branch_correct_after_each_step]]

## Statement [[statement: text]]

Every design step names a check that is run to decide it is done.

## Why [[why: text]]

An agent that builds a step from its text decides for itself when the step is done, unless the step says how that is decided. A step whose "done" is someone reading output, or a step that is itself a small design or a trial, cannot be finished by an agent: it stalls, or it is called done when it is not.

## Needed when [[needed_when: text]]

Agents build steps from the issue text alone.

## Differs [[differs: text]]

`default_branch_correct_after_each_step` is that the default branch is correct after each step. This practice is that "done" can be run.

## Checks [[checks]]

### One change, needs named [[one_change_needs_named: text]]

Each step is one change and names everything it needs.

### Done is decided by a run [[done_decided_by_run: text]]

Each step's "done" is decided by running something.

### Judged work is not a step [[judged_work_not_a_step: text]]

A sub-design or a trial that a person must judge is not a step.

## Example [[example: text]]

How it works when it is good:

1. A step is one change.
2. A step names what it needs: the steps before it, settings, access, inputs. Nothing it needs is left to be found out while building.
3. "Done when" names a check that can be run: a test, or a command with the result it must give.
4. The check exists or is part of the step. Where it does not exist yet, writing it belongs to the step, and it is written before the code it judges.
5. What is not a step. A smaller design inside the design, and a trial whose result a person has to judge, are follow-up items of their own kind with a person as owner.
6. The design review holds the rule. It rejects or splits a step with no check that can be run, and it looks for circles among the needs.
7. The proof at the end. The agent runs the named check and posts its output on the step. That output, not the agent's word, says the step is done.

## How to check [[how_to_check: text]]

For each step read whether "done when" names a check that can be run and whether its needs are listed.

## Propose [[propose: text]]

Reject or split steps with no automatic check. Move sub-designs and trials to follow-up items.

## References [[references: [Reference]]]

### openspec [[openspec]]

- url: https://github.com/Fission-AI/OpenSpec/tree/v2.1.1
- stack: TypeScript, a command-line validator
- look_at: schemas/spec-driven/schema.yaml, src/core/validation/constants.ts

The schema that the tool hands to the author says that each task must state how its completion is verified, and that open questions are settled with a person before the task list is written. The validator enforces a neighbouring rule, that every requirement has at least one scenario; it does not check the tasks.

### spec-kit [[spec_kit]]

- url: https://github.com/github/spec-kit/tree/v1.4.3
- stack: Markdown templates, put in place by a Python tool
- look_at: templates/tasks-template.md, templates/commands/tasks.md

A task template in which each task names the file it touches and is meant to be done from the documents alone. The check is named per group of tasks, not per task, and the rule is an instruction to the author, not a program.

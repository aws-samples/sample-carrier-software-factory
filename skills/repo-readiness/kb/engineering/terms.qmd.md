# Code host [[term_code_host: Term]]

- word: code host

## Definition [[definition: text]]

The service that holds the repository, its issues and its proposed changes, and that enforces the merge rules. It is the source of truth for what is open, merged or closed.

# Change [[term_change: Term]]

- word: change

## Definition [[definition: text]]

A set of commits on a branch, proposed for merging into a target branch through the code host. Other names for the same thing are pull request and merge request.

# Head [[term_head: Term]]

- word: head

## Definition [[definition: text]]

The newest commit of a change. A result, a review verdict or an approval is given on one head; a new commit makes a new head.

# Default branch [[term_default_branch: Term]]

- word: default branch

## Definition [[definition: text]]

The branch that releases are cut from and that new work starts from. Most changes have it as their target branch.

# Target branch [[term_target_branch: Term]]

- word: target branch

## Definition [[definition: text]]

The branch a change asks to be merged into. It is the default branch, or a feature branch that collects the steps of one larger piece of work.

# Item [[term_item: Term]]

- word: item

## Definition [[definition: text]]

One entry in the tracker: an issue, a task or a step. It says what is asked and why, and it is open or closed.

# Gate [[term_gate: Term]]

- word: gate, the gates

## Definition [[definition: text]]

Anything that decides whether a change may merge: the pipeline's required checks, an automated review, the approval rules and the automatic merger. "The gates" also names the files that define them.

# Gate paths [[term_gate_paths: Term]]

- word: gate paths

## Definition [[definition: text]]

The paths of the files that define the gates: the pipeline definition, the merge rules, the reviewer's rules, the list of paths that need a person, and anything that handles credentials.

# Shared pipeline [[term_shared_pipeline: Term]]

- word: pipeline, shared pipeline

## Definition [[definition: text]]

The automation that the code host starts on a change or on a branch and whose jobs run the checks. "Shared" sets it apart from what an author runs on their own machine.

# Required check [[term_required_check: Term]]

- word: required check

## Definition [[definition: text]]

A check whose passing result on the head the code host or the automatic merger asks for before a change can merge.

# Automatic merger [[term_automatic_merger: Term]]

- word: automatic merger, merger

## Definition [[definition: text]]

A program that merges a change by itself once the written conditions hold, with no person pressing the button.

# Merge cycle [[term_merge_cycle: Term]]

- word: merge cycle

## Definition [[definition: text]]

One pass of the automatic merger over the open changes. Its length is the interval between two passes.

# Fails closed [[term_fails_closed: Term]]

- word: fails closed

## Definition [[definition: text]]

A gate fails closed when it refuses in every case it cannot judge: a missing result, an input it cannot read or an error of its own counts as "no", not as "yes".

# Infrastructure failure [[term_infrastructure_failure: Term]]

- word: infrastructure failure

## Definition [[definition: text]]

A job that ended without judging the change: the runner died, a service did not answer, a quota ran out. It says nothing about the code, unlike a failure that names a fault in the change.

# Override [[term_override: Term]]

- word: override

## Definition [[definition: text]]

A person's written ruling that releases a block set by an automated check or review, for one head of one change.

# Agent [[term_agent: Term]]

- word: agent

## Definition [[definition: text]]

A program driven by a language model that reads the repository and the tracker, runs commands and writes changes. A run is one session of an agent from its start to its end.

# Brief [[term_brief: Term]]

- word: brief, the brief

## Definition [[definition: text]]

The standing written instructions an agent reads before it works on a repository: which commands to run, which rules bind it, what it may not do.

# Design [[term_design: Term]]

- word: design, step

## Definition [[definition: text]]

A document that says how a larger piece of work will be built. Its steps are the parts that are built, checked and merged one after another, each as a change of its own.

# Draft change [[term_draft_change: Term]]

- word: draft

## Definition [[definition: text]]

A change marked on the code host as not ready: reviewers are not asked and it cannot merge until the mark is taken off.

# Mark [[term_mark: Term]]

- word: mark

## Definition [[definition: text]]

A short machine-readable sign on an item or a change, such as a label or a status field, that tools read to decide what to do.

# Working copy [[term_working_copy: Term]]

- word: working copy

## Definition [[definition: text]]

A folder with a checkout of the repository in which one person or one agent edits and runs commands.

# Disposable copy [[term_disposable_copy: Term]]

- word: disposable copy

## Definition [[definition: text]]

A copy of the repository, or of the whole set-up, made only for a trial and deleted afterwards. A check that has to write or break something is run there and never on the real one.

# Wake [[term_wake: Term]]

- word: wake

## Definition [[definition: text]]

One start of an agent by the tooling around it, on an event or on a timer.

# Turn [[term_turn: Term]]

- word: turn

## Definition [[definition: text]]

One stretch of an agent's work, from a wake until the agent stops to wait.

# Area [[term_area: Term]]

- word: area

## Definition [[definition: text]]

A group of files that change together and have one job that can be named in one line. Tests, the pipeline configuration and docs are not areas of their own: each test belongs to the area it checks.

# Entry point [[term_entry_point: Term]]

- word: entry point

## Definition [[definition: text]]

The one file at the root of the repository that whoever changes the code reads first. It says what the system is, gives the commands and maps paths to the area docs. An entry point of the code (a command, a server, a public module) is always called that in full.

# Fast check [[term_fast_check: Term]]

- word: fast check

## Definition [[definition: text]]

The one command the repository already has that runs lint and the unit tests in under 10 minutes and passes on the default branch.

# Main clone [[term_main_clone: Term]]

- word: main clone

## Definition [[definition: text]]

The clone of the repository that working copies are made from: the one whoever works on the repository uses today. It holds the shared version-control folder.

# Fresh working copy [[term_fresh_working_copy: Term]]

- word: fresh working copy

## Definition [[definition: text]]

A working copy newly made from the default branch, outside the main clone's folder, in which nothing has been installed, built or run yet.

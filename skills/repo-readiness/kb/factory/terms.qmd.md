# Factory [[term_factory: Term]]

- word: factory

## Definition [[definition: text]]

A product whose agents take issues, open changes and merge them on a repository, with a person deciding only what is theirs to decide.

# Installation [[term_installation: Term]]

- word: installation

## Definition [[definition: text]]

One running copy of the factory on a machine, with its settings, its credentials and its crews.

# Runtime [[term_runtime: Term]]

- word: runtime

## Definition [[definition: text]]

The program that hosts agents' chats and runs them. The factory's crews run in one; the person's everyday chats with an agent may run in the same one or in another.

# Crew [[term_crew: Term]]

- word: crew

## Definition [[definition: text]]

A team of agents that builds changes for the issues in its scope. It runs in a long loop: it is woken, does a turn of work, and waits for the next wake.

# Merger [[term_merger: Term]]

- word: merger

## Definition [[definition: text]]

The part of the factory that merges a change once the written conditions hold. It is the factory's automatic merger.

# Triager [[term_triager: Term]]

- word: triager, triage, sorting

## Definition [[definition: text]]

The part of the factory that sorts each new issue: it sets the tier and the scope and says why.

# Tier [[term_tier: Term]]

- word: tier

## Definition [[definition: text]]

A risk class of work. It decides whether work starts at once, waits for a design, or waits for a person, and which approval its change needs.

# Scope [[term_scope: Term]]

- word: scope

## Definition [[definition: text]]

The set of issues a crew may take, written as the tiers and marks an issue must carry. An issue outside every crew's scope is taken by nobody.

# Mark [[term_mark: Term]]

- word: mark

## Definition [[definition: text]]

A short machine-readable sign on an issue or a change, such as a label, that the factory reads: the tier, the scope, "waits for a person".

# Wake [[term_wake: Term]]

- word: wake, wake message

## Definition [[definition: text]]

One start of a crew by the factory, on an event or on a timer. The wake message is what the crew is told at that moment: why it was woken and what its work list is.

# Turn [[term_turn: Term]]

- word: turn

## Definition [[definition: text]]

One stretch of a crew's work, from a wake until the crew stops to wait. Each turn costs model time.

# Cycle [[term_cycle: Term]]

- word: cycle

## Definition [[definition: text]]

One pass of a repeating part of the factory: of a crew over its work list, of the merger over the open changes, of the triager over the new issues.

# Brief [[term_brief: Term]]

- word: brief

## Definition [[definition: text]]

The standing written instructions a crew reads before it works: its role, its scope, the commands to use, and when a turn may end.

# Slot [[term_slot: Term]]

- word: slot

## Definition [[definition: text]]

One place in a crew's limit of items in work at the same time. An item that is taken holds a slot until it is closed or handed back.

# Design [[term_design: Term]]

- word: design, step

## Definition [[definition: text]]

A document that says how a larger issue will be built. Its steps are the parts that crews build and merge one after another, each as a change of its own.

# Hand-over [[term_hand_over: Term]]

- word: hand-over

## Definition [[definition: text]]

The moment an accepted design is turned into work: its step issues are created and the crews may start on them.

# Step issue [[term_step_issue: Term]]

- word: step issue

## Definition [[definition: text]]

The issue created at hand-over for one step of a design. A crew builds the step from it.

# Gate paths [[term_gate_paths: Term]]

- word: gate, gate paths

## Definition [[definition: text]]

The gates are what decides whether a change may merge: the checks, the reviews, the approval rules and the merger. Gate paths are the paths of the files that define them.

# Readiness level [[term_level: Term]]

- word: level, readiness level

## Definition [[definition: text]]

The result of the readiness procedure: a grade that says how far a repository is prepared for the factory to work on it.

# Code host [[term_code_host: Term]]

- word: code host

## Definition [[definition: text]]

The service that holds the repository, its issues and its changes. It is the source of truth; what the factory keeps of its state is a copy.

# Board [[term_board: Term]]

- word: board

## Definition [[definition: text]]

The factory's page that shows the person what the crews are working on.

# The person [[term_person: Term]]

- word: the person

## Definition [[definition: text]]

The human who runs the factory on the repository: they answer the crews' questions, give the approvals that are theirs, and can stop everything.

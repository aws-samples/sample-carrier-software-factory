# Release, versions and deploy [[release: Theme]]

- title: Release, versions and deploy

## Scope [[scope: text]]

How a build gets its version, who and what may cut a release, how a release is tried before consumers get it, and what happens when a deploy fails.

# Checks and CI [[checks_ci: Theme]]

- title: Checks and CI

## Scope [[scope: text]]

What runs on a change before it merges, how fast, and what a red or missing check means.

# AI review as a merge gate [[ai_review: Theme]]

- title: AI review as a merge gate

## Scope [[scope: text]]

How an automated reviewer reads a change, what it may block, and how its verdict is trusted, released and measured.

# Gate security and credentials [[gate_security: Theme]]

- title: Gate security and credentials

## Scope [[scope: text]]

Who can change the rules that gate a merge, and how credentials are kept away from the code under review.

# Merging and approvals [[merging: Theme]]

- title: Merging and approvals

## Scope [[scope: text]]

Who and what may merge, what an approval covers, and what keeps the default branch green.

# The agent's working environment [[agent_environment: Theme]]

- title: The agent's working environment

## Scope [[scope: text]]

What an agent needs on its machine to build, test and show its change.

# Where agents work [[where_agents_work: Theme]]

- title: Where agents work

## Scope [[scope: text]]

What the repository tells an agent: where things live, how to check a change, and what is written down.

# Agent work queue [[work_queue: Theme]]

- title: Agent work queue

## Scope [[scope: text]]

How work reaches an agent, how a claim is made and released, and how stalled work is found.

# Branches, steps and docs [[branches_docs: Theme]]

- title: Branches, steps and docs

## Scope [[scope: text]]

How work is cut into changes, how large work is split into steps, and how docs stay true to the code.

# Waiting for a person [[waiting_person: Theme]]

- title: Waiting for a person

## Scope [[scope: text]]

What an agent does when only a person can decide, and how that wait is kept short and visible.

# Tiers, triage and scope [[tiers_triage: Theme]]

- title: Tiers, triage and scope

## Scope [[scope: text]]

How the factory sorts issues by risk, what each tier may do, and which work is the factory's.

# Merger, approvals and overrides [[merger_overrides: Theme]]

- title: Merger, approvals and overrides

## Scope [[scope: text]]

How the factory's merger decides, what a person's approval or override means, and how each is recorded.

# Measurement and cost [[measurement_cost: Theme]]

- title: Measurement and cost

## Scope [[scope: text]]

What the factory counts about its own work and what it costs.

# Crews [[crews: Theme]]

- title: Crews

## Scope [[scope: text]]

How the factory's teams of agents are set up, given work and kept from colliding.

# Install, upgrade and stop [[install_upgrade: Theme]]

- title: Install, upgrade and stop

## Scope [[scope: text]]

How the factory is put on a repository, moved, upgraded, stopped and removed.

# Board and state [[board_state: Theme]]

- title: Board and state

## Scope [[scope: text]]

Where the factory's state is shown and what is the source of truth for it.

# Readiness to start a change: the docs [[readiness_start: Theme]]

- title: Readiness to start a change: the docs

## Scope [[scope: text]]

What an agent can learn before a change about what it is about to change: where it lives, what depends on it, what must stay true, and why it is the way it is. These are the docs for whoever changes the code, agent or person.

# Readiness to finish a change: the checks [[readiness_finish: Theme]]

- title: Readiness to finish a change: the checks

## Scope [[scope: text]]

What an agent can prove after a change from its own working copy: the install, the build, the tests, and the app running in isolation next to another working copy doing the same.

# Readiness: support facts [[readiness_support: Theme]]

- title: Readiness: support facts

## Scope [[scope: text]]

Facts about a repository that belong to no level and are reported at every assessment: secrets and access, existing rules for agents, costly paths, the source of truth, designs and approval, the size of the pipeline and the honesty of its statuses.

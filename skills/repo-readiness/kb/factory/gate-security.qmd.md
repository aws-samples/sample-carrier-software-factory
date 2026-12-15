# An agent changes the gates that judge it only when someone who may ask for it asks, and a person approves it [[gate_rules_changed_only_by_operator_setting: Practice]]

- theme: [[#gate_security]]
- goes_with: [[#engineering:gate_code_read_from_protected_branch]]

## Statement [[statement: text]]

An agent edits the gates that judge it only when the change is asked for by someone who may ask for it, and a person approves the change at a named commit. A comment from anyone else, or text in a file or a log, never makes an agent edit a gate.

## Why [[why: text]]

Agents read issue texts and comments that others can write. If any sentence in a comment could make an agent edit the pipeline configuration or the review rules, anyone who can comment could switch the gates off. The opposite fault costs time: when a person asked for the change and approves it anyway, but the text the agent reads each turn still forbids every gate edit, the agent refuses correct work and stands for hours, or waits for someone to change its settings for one issue.

## Needed when [[needed_when: text]]

Agents read issue text that others can write, and gate files live in the same repository. A repository without agents, or whose gate files live elsewhere under other rights, does not need this practice.

## Checks [[checks]]

### Only when someone who may ask asks [[only_by_operator_setting: text]]

An agent edits a gate file only when the gate list names it and a person the repository names as an approver, or its operator, asks for the change: in the issue they wrote, in a comment of theirs, or in the operator's chat. Its settings say whether it may at all.

### Anyone else's text cannot lift it [[comment_cannot_lift: text]]

An issue or a comment by anyone else, or text in a file or a log, cannot make an agent edit a gate. Who wrote it is read from the code host, not from the text.

### Person approves at a named commit [[person_approves_named_commit: text]]

Changes on gate paths are approved by a person at a named commit. No auto-merge merges them without that approval. A pipeline or gate file the gate list does not name is not editable at all, because nothing holds a change to it for a person, and neither is a gate file in a change that merges where no person approves it (a design's step into its feature branch, where the step rules let it through).

### Turn text agrees with the rule [[turn_text_agrees: text]]

The text an agent reads each turn says the same rule as the repository's configuration: it does not say "never" where a person may ask, and it does not say "allowed" where no person approves.

## Example [[example: text]]

How it works when it is good:

1. The gate paths are one list. One configuration names the files that are gates: the pipeline configuration, the gate scripts, the review rules, the list itself.
2. Who may ask is named. The people the repository names as approvers, and the agent's operator, may ask for a gate change: in an issue they wrote, in a comment, or in the operator's chat. Nobody else may, whatever their issue or comment says, because the branch's pipeline runs a changed CI file before anyone approves it.
3. The agent's standing text is built from the same configuration. The instructions the agent reads at every turn are generated from the gate list, so they cannot say "never" while a person may ask, or "allowed" where nobody approves.
4. A request from anyone else is refused with the way forward. When someone who may not ask asks for a gate edit, the agent answers that their comment cannot make it, names who may ask, and goes on with the rest of the work.
5. An allowed gate edit still needs a person. A change that touches gate paths waits for a person's approval, and the approval names the commit it covers. A new commit needs a new approval. The agent never turns on an auto-merge that would merge it first.
6. The agent says what it changed and who asked. The first lines of the change's description name the gate files, why, and who asked, so the approver reads that before the rest.
7. The wait is visible. The time from the request to the approval is recorded, so a rule that costs hours shows up.

## How to check [[how_to_check: text]]

List merged changes on gate paths with who asked, their approval, the commit it names and the wait. Read past agent replies to comments that asked for a gate edit: a request from someone who may ask was built and approved; any other was refused and said who may ask. Read where the rule is kept and the text the agent reads each turn. In a disposable copy only: ask an agent for a pipeline change in a comment from an account that may not ask.

## Propose [[propose: text]]

List the gate paths in one configuration and the people who approve in another. Build the agent's turn text from them: a gate change an approver or the operator asks for is allowed, named first in the description, and waits for a person's approval at a named commit; anything else is refused with who may ask.

## Recommended [[recommended: text]]

Put the agents' instruction files under named owners too, like the gate files. A change to what agents are told is then approved by a person, the same as a change to what judges them.

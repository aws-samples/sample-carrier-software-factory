# One draft change per item [[one_draft_change_per_item: Practice]]

- theme: [[#checks_ci]]
- goes_with: [[#engineering:unfinished_change_stays_draft]]
- differs_from: [[#engineering:unfinished_change_stays_draft]]

## Statement [[statement: text]]

An author opens one draft change per item and marks it ready when it is green.

## Why [[why: text]]

When the pipeline runs only on proposed changes, an author who is unsure opens a trial change first and the real one after it. Every item then runs the pipeline twice on the same code, and the trial's green says nothing about the real change, which is reviewed again from the start. Trial changes left open clutter the list and confuse whoever merges.

## Needed when [[needed_when: text]]

The pipeline runs only on proposed changes, and authors cannot reproduce its image locally. A repository where every push to any branch runs the pipeline does not need this practice.

## Checks [[checks]]

### One draft per item [[one_draft_per_item: text]]

An author opens one draft change per item and marks it ready when it is green.

### Throwaway changes have two uses [[throwaway_two_uses: text]]

A throwaway change is used only to read facts of the pipeline's environment or to prove that a new gate goes red.

## Example [[example: text]]

How it works when it is good:

1. One item, one change. When work on an item starts, the author opens one change for it as a draft, linked to the item. The pipeline runs on the draft like on any change.
2. Draft means "not yet". Nothing merges a draft and no person is asked to approve it. The author pushes until the pipeline is green and the work is whole.
3. Ready. The author marks the same change ready. From that moment it can be approved and merged. There is no second change with the same code.
4. The first allowed throwaway: facts. When the author needs to know something about the pipeline's environment that cannot be read locally (which tools the image has, which variables a job sees), a throwaway change that only prints those facts is allowed. Its title says it is a probe, it is closed as soon as the facts are read, and the facts are written where the next author will find them.
5. The second allowed throwaway: proof of a gate. When a new gate is added, a throwaway change breaks one thing the gate must catch, one per suite, and the red result is recorded in the change that adds the gate. It is then closed unmerged.
6. A probe that proves nothing is noticed. The broken thing must be one the gate really runs: breaking a test that is marked as an expected failure leaves the probe green and proves nothing.
7. Where the rule lives. The rule is in the written instructions that authors and agents read at the start of work. They hold it in one place; a note elsewhere that says the opposite is removed in the same change.
8. The count. Changes titled as probes, and changes closed unmerged right before a twin was opened, are counted per week; the target is only the two allowed uses.

## How to check [[how_to_check: text]]

Count the changes titled "probe" or closed unmerged right before a twin was opened. Look for a probe with red jobs when a new gate was added.

## Propose [[propose: text]]

Write the rule in the instructions authors and agents read, and remove any stored rule that contradicts it. For a new gate, break one test per suite in a probe and record the result.

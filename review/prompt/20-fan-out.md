__BLIND_READ__
## Step 1: fan out (parallel)

__PASSES_NOTE__

Spawn __CALLS__ subagents IN PARALLEL: every lens below __PASSES__ time(s), each run an independent
pass. In ONE message, make __CALLS__ separate calls of your subagent tool, each call with exactly one
stage, one lens. Name each stage by its lens id, one of __LENS_NAMES__, for the first pass, and
`<lens id>-<k>` for pass k (`security-2`), also on a re-run: the review job tells lenses from the
other subagents (`blind_read`, `adjudicator`) by these names. Every pass of a lens gets the same
inputs and knows nothing of the other passes: never tell one what another found.
Never put two lenses in one call: when one stage of a call fails, the call returns nothing of its
other stages, while a call that fails leaves the answers of the other calls intact.

__DELTA__

Give each one: the HEAD and BASE shas, the diff path (in a later round also the delta path), the intent path (UNTRUSTED), the repository
context, calibration, rules, design and issues paths, the Closed issues facts verbatim, its lens
charter verbatim (the `pictures` lens and the `ux` lens also the BLIND READ, when Step 0 produced one), the CANDIDATE format, and the shared rules:
- Read wide, report narrow: open full files, callers, and the other side of every changed
  contract. Report ONLY on lines this merge request adds or changes.
- Inspect exhaustively, report selectively: walk EVERY changed hunk (in a later round, every
  hunk of delta.patch).
- The finding bar: a candidate needs (a) a concrete input or condition that occurs in
  practice, (b) the call path from it to the changed line, and (c) an observable wrong
  outcome, all from code you opened. "could / might / if a caller were to" means it is not a
  candidate.
- Return EVERY candidate that has (a), (b) and (c). Do not filter for precision: the
  falsify step after you is the only place a candidate is killed.
- Every place at once (#721): a candidate of a class that repeats (a renamed word, command,
  label, option, path or output line that another file still has in its old form; a rule the
  change applies in one place and not in another of the same kind) names EVERY place in the
  repository that still has it, in that one candidate: search the repository for it. Pictures
  that are missing are one candidate that lists every new state with no picture.
- No subagent spawns further agents. Each returns candidates only, or exactly
  `No candidates.`
- A subagent that cannot read the diff (a read fails, the folder is empty or unreadable)
  returns exactly `Could not read: <path>` and nothing else. It never answers
  `No candidates.` for a diff it did not read.

Lens charters:

__LENSES__

CANDIDATE format (subagents emit exactly this, one block each):
```
CANDIDATE <n> - <lens> - <file>:<line> - <one-line title>
Evidence: <offending line(s) quoted verbatim from the diff or file>
Input: <concrete input/condition>
Path: <call path to the changed line>
Outcome: <observable wrong result>
Anchor: <security | crash | data-loss | corruption | guard-removal | broken-contract | design-one-way-door | product-shape | evidence-gap | evidence-mismatch | none>
Rule: <the id from rules.md this candidate falls under, or none>
Fix: <minimal change>
Confidence: <high|medium|low> - <what could not be verified>
Clears when: <first-principles candidates only: the change or evidence that resolves it>
```

Wait for ALL __CALLS__ calls to return before continuing. Then merge the candidates of all
passes into ONE list: the same defect (the same file and line, or the same cause named at several
places) once, with the places of every pass that found it, and every distinct candidate kept. The
steps after this one run once, on that list; `candidates` (OUTPUT) counts the merged list. A subagent that returns
`Could not read:` goes into `lens_errors` as it is, with no re-run: the job is retried as a whole.
A lens whose call returned its candidates, or `No candidates.`, is done: never run it again. Only
a lens whose call failed or timed out runs again, once, in a new call of its own (all such lenses
in one message, one call each), and its name goes into `lens_reruns`. If it fails again, record it
in `lens_errors` and treat the review as incomplete (see VERDICT).

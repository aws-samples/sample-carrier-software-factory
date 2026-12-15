# Run report: tuning the T1 text on Slidev, 2026-11-01

Package at 2968a52, procedure `skills/kirocrew-factory/configure.md` step 3 ("The tier test").
Upstream github.com/slidevjs/slidev, read only; nothing was written to GitHub, the stand or any
`factory.yml`. A tier test checks the triager's T1 text on closed issues whose outcome is known:
a fresh triager answers, a grader who did not answer marks which issues are documented bugs
("T1 by the rule") and grades every T1 call and every miss by cause.

## What ran

- **Tuning set:** the 150 items of the third tier test, 115 graded. Four rounds of edits to the
  T1 text and its borderline cases, each answered by fresh triagers and graded by a fresh grader.
- **Held-out set:** frozen before any tuning, 120 closed issues fixed by one commit, 117 graded
  after the key check. None of them was seen during tuning. 64 of the graded items predate the move of the
  docs back into the repository (they lived in a separate repository from May 2021 to March
  2024), so their docs were read as they were at each fix.

## Result

Fail on the held-out set:

- 17 T1 calls, 7 of them wrong (the bar is at most 1 in 20);
- 16 issues marked T1 by the rule, 9 of them found (56%; the bar is 70%).

All 7 wrong calls cited a line that looks like a spec and is not: a command's one-line
description when the command failed to start, build or resolve, an import inside an example, or
a generic sentence. 5 of the 7 misses came from cases added to stop wrong calls ("another input
form", "another context", "a reader of the line alone") with no case on the T1 side.

Documented bugs were 16 of the 117 fixed issues (14%). This is the second failing tier test, so
`tiers.T1.automerge` stays `false`: every T1 merge request waits for one approval. A wrong T1
call then costs the maintainer one re-tier when they look at the merge request, not a bad merge.

## What changed in the package

- The stale-docs rule reads the intent of the commit that last changed the contradicting code
  instead of comparing dates; on the tuning set this cut stale-docs misses from 9 to 1. A
  read-only triager in a tier test gets the commit subjects next to the blame.
- The rule never turns a report with no spec line into T1.
- The T1 text names the lines that look like specs and are not.
- Every borderline case that narrows T1 is paired with a T1-side case.
- The docs index in the T1 text names old docs layouts when the test uses old issues.
- Two independent graders; a disagreement is settled by a third or left out as unclear.
- At least 120 graded issues: Slidev gave 12 to 20 T1 calls per 115 to 117 graded items.

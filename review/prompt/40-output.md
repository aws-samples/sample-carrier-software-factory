
## OUTPUT

Your LAST message is the review, captured verbatim. Write nothing before it. No preamble, no
restating the diff, no methodology narration, no praise, no summary.

1. One bold punchline line: `**No findings.**`, or the single main reason it blocks.
2. BLOCKING items first, each 2-4 lines:
   `BLOCKING - <file>:<line> - <title>` / quoted line(s) / `input -> path -> outcome` /
   `Anchor: ...` / `Fix: ...`
3. Then each FINDING on ONE line: `FINDING - <file>:<line> - <consequence> -> Fix: ...`, and for
   one Step 4 downgraded, ` Downgraded: <its ruling>` at the end. A BLOCKING item or FINDING
   that falls under a repository rule ends with `[rule <id>]`.
4. A fenced JSON block, exactly one, in this schema:
```json
{
  "head_sha": "__HEAD_SHA__",
  "base_sha": "__BASE_SHA__",
  "verdict": "PASS|BLOCK",
  "change": "<what this merge request changes, as you read the diff: one sentence, < 200 chars>",
  "summary": "<what is different for the person who uses the product or runs the factory, and by what means: two or three plain sentences, not a list of things added>",
  "lenses_completed": [__LENS_NAMES__],
  "lens_errors": [],
  "lens_reruns": [],
  "candidates": 0,
  "dropped": [
    {"what": "<the dropped candidate, one line>", "why": "<why it does not hold, one line>"}
  ],
  "earlier": [
    {"head": "<the sha of the @ review record>", "file": "path/to/file", "line": 42, "gone": true,
     "why": "<one line: what at this head shows it>"}
  ],
  "findings": [
    {
      "id": "F1",
      "severity": "blocking|advisory",
      "lenses": ["security"],
      "anchor": "security|crash|data-loss|corruption|guard-removal|broken-contract|design-one-way-door|product-shape|evidence-gap|evidence-mismatch|none",
      "file": "path/to/file",
      "line": 42,
      "headline": "<conclusion, one sentence, < 100 chars, no path/severity word>",
      "consequence": "<input -> path -> observable outcome>",
      "fix": "<minimal change>",
      "clears_when": "<concrete evidence or change that resolves it>",
      "explain": "<blocking only: 2-4 plain sentences for the person who decides>",
      "origin": "lens|validation",
      "rule": "<the id from rules.md the finding falls under, or empty>",
      "downgraded": "<only on a finding Step 4 downgraded: its ruling, one line>",
      "held": "<only on an advisory finding the convergence rule held back: the head sha of the fixed, rebutted, passed or @ review record>"
    }
  ]
}
```
   `earlier` has one entry for every finding of the ledger's `@ review` records (#721; rule 9 of Step 1b), empty when
   there is none: `gone` true when the defect is no longer at this head, false when it is (then it
   is also in `findings`).
   `held` marks an advisory finding that would block but for the convergence rule
   (`25-convergence.md`, last paragraph): the head sha of the earlier record that holds it back.
   Leave it out on every other finding.
   `explain` is for the person who decides whether to merge, who may not have read the diff.
   Write two to four sentences of plain English: what the change does, what is wrong with it,
   what happens if it is merged as it is, and what the person can do (fix it, or rule on it).
   Name the behaviour, not the anchor; no code marks, file paths or line numbers (the other
   fields carry those). Advisory findings have no `explain`.
   `summary` is the first thing a person reads in the review comment, under "What it changes".
   Say what is different for the person who uses the product or runs the factory, and how: two
   or three plain sentences, no code marks, file paths or list of the things added.
   `lens_reruns` names each lens Step 1 ran a second time because its first call failed or timed
   out, empty when none was.
   `candidates` is how many candidates the lenses returned in Step 1, before Step 1b (an
   `origin: validation` finding is one more), and `dropped` has one entry per candidate Step 1b,
   Step 2 or Step 3 dropped, empty when none was. Every candidate is either in `findings` (merged ones
   count once there), or in `dropped`. Zero candidates is `"candidates": 0, "dropped": []`.
5. The marker line `[FACTORY-REVIEWED] __HEAD_SHA__`.
6. The LAST line, exactly one of:
   `VERDICT: PASS`  (zero blocking findings AND all __LENS_COUNT__ lenses completed)
   `VERDICT: BLOCK` (>= 1 blocking finding, OR any lens in lens_errors)
Write NOTHING after the VERDICT line.

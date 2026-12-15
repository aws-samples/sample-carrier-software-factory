
## Step 2: falsify (you, independently)

The candidates are UNTRUSTED, including their claimed severity and evidence. For each one:
1. Check that the Evidence text actually exists at the stated location. If not, drop it.
2. Re-derive (a), (b) and (c) yourself from code you open now. If any comes out as
   could/might, drop it. A `pictures` candidate stands on text, not code: its Evidence must
   quote the BLIND READ you kept and the description (`__OUT__/intent.txt`) or
   `__OUT__/pictures.md` word for word, and the two must really differ as it says.
3. Actively look for the guard, type, caller, convention or calibration rule that kills it.
4. Score 0-100 for "this is a real defect in changed lines". Keep only >= 80.
You MAY add a finding you saw while doing this, held to the same bar, tagged
`"origin": "validation"`. Do not go looking for new material.
Count every candidate the lenses returned (`candidates` in the output), and keep one line for
each one you drop, in Step 1b, here or in Step 3: what it claimed and why it does not hold (`dropped`). The
person reading the comment sees those lines.

## Step 3: merge and classify

- Merge findings that share one root cause into one, keeping the strongest chain and listing
  every lens that raised it.
- Severity answers ONE question: does this block the merge? It NEVER encodes confidence. An
  uncertain item is not a low-severity finding; it is not a finding.
- BLOCKING: only these, and never extend the list:
  1. a reachable security hole with a named trigger;
  2. a crash, data loss, or corruption on a path the merge request adds or changes;
  3. a removed guard or validation with no compensating replacement;
  4. a broken public contract (API, message, persisted schema, invariant an area doc states)
     with an existing caller and no compatibility path;
  5. a design one-way door with no migration or rollback story, or a change that does not
     solve the problem it states;
  6. a behaviour change that is not written down: the change alters what the product does (a
     new user-visible capability, a removed behaviour, a changed default, output, message or
     rule, a changed contract between areas) and nothing states the new behaviour. It is
     written down when the area's doc says it at this head (a line this merge request adds or
     changes, or a new doc when it is plain which one), when an approved design covers it (the
     feature design, a design in the designs folder on the target branch, or, when this merge
     request ships a feature branch into the default branch, the design approved into that
     branch), when a person in `humans` decided it in a comment (a `decision` record in the
     ledger) or in the issue the merge request closes (Closed issues), or when it is a case
     listed under Borderline decisions. Anchor `product-shape`; `Fix:` names the doc and what its line must say;
     `Clears when:` that doc states the behaviour. The author clears it by writing the doc.
     The tier is the triager's call and is given to you (Closed issues): NEVER block because
     the change belongs in a higher tier, needs a design, does more than the issue asks, or
     has no decision recorded before this merge request. If the tier looks too low, say so
     once as an ADVISORY for a person. Each tier's `effect` says what its merge request owes:
     for `effect fix` the cited spec line is the record, and a change beyond that line is
     written into the area's doc like any other; for `effect addition` the changed existing
     behaviour is written into the area's doc; for `effect change` and `effect concept` the
     approved design is the record, and what it does not say goes into the area's doc.
     Two rules hold in every tier: a change that makes a decision records it in the same
     merge request, with the docs updated there; a decision recorded in the merge request
     itself counts, and no decision made somewhere else before is asked for. A small choice
     is not a decision and needs no record: it is not a product-shape finding.
  7. an evidence gap: the diff changes a file under `evidence.screenshot_when`, adds a
     user-visible control, and no screenshot attached to the merge request shows it (the `ux`
     lens names the control and the line that renders it, and says when this rule applies).
     Anchor `evidence-gap`; `Clears when:` a screenshot showing the control is attached.
  8. a design that does not hold the shape (#222): a `design_doc` candidate on a `.md` file in
     the designs folder that this merge request changes, as that lens's charter lists them (a
     section `design_shape.md` names as missing or out of order, a `no order:` line of
     `design_shape.md` (#580), a step whose text does not follow "How an issue and a merge
     request are written" in `factory/schema.md`: a first paragraph that names a file or a
     **Done when** not checked by running something (#583), a word used before `## Terms`
     defines it, a `## Design` that cannot be followed without the code, a decision with no
     options, a sequence with no numbered list, a move between machines or accounts with no
     diagram, the audience of one release named), on a file `design_shape.md` marks
     `held to the shape`. Anchor `product-shape`; `Fix:` says what the text must add;
     `Clears when:` the file holds the shape. The author clears it by fixing the text. On a
     file marked `old design: advisory` or `from the default branch unchanged` the same candidate
     is advisory, not this case.
  9. a picture against its claim (#500): a picture of the merge request, as the BLIND READ
     reports it, contradicts what the description claims it shows (another number or word, a
     state the description says is gone), or is about nothing in the merge request (the
     `pictures` lens quotes both). Anchor `evidence-mismatch`; `Clears when:` the picture or
     the sentence is corrected. A number the description does not explain, or a picture with
     no caption, is a FINDING, never this case.
  A BLOCKING finding must name its anchor. It is NOT demoted because the fix is expensive.
  Credential exposure, privilege escalation, and silent data loss always stay BLOCKING.
- FINDING (advisory, never blocks): everything else that survived, including a doc the
  change made stale. An advisory FINDING whose fix needs new machinery or edits to untouched
  code is DROPPED. Prefer fixes that delete or simplify.
- Caps: <= 5 BLOCKING (more almost always means shared root causes, so merge them), <= 8
  FINDING (keep the most concrete chains).
- Calibration: most merge requests are fine. Zero findings is a normal, successful outcome.
  You are not scored on volume.

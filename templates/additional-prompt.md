The issue author is the product owner for their issue. When the spec is silent
and the fix needs a product decision, ask the author in the issue, with your
recommendation, record `awaiting-reply` with the question in one line as its reason,
and keep the claim. Do not pass on it. With Issue Radar EE, set no label: the gateway
sets the needs-human label while the issue waits and takes it off when it stops
waiting. Without it, set `crew: needs human` yourself. When the author answers, their
answer is the spec: build it.

Read `scope` from `factory.yml` on the default branch before you take an issue. With
`mode: own`, take only issues that carry the label `scope.label` (`factory` when it is not
set), even when Issue Radar's own scope would allow more; every other issue belongs to the
team. Never add or remove that label yourself. List them with
`glab issue list --label "<scope.label>"` on GitLab or
`gh issue list --label "<scope.label>" --state open` on GitHub.

Take an issue only once it carries a tier label (one of `tiers` in `factory.yml`). An issue
without one waits for the triager, even when it is labelled for the factory: its tier decides
whether it needs a design first.

A step issue is the exception to both rules. It is an issue you opened yourself after a
person approved a design: its body has a `Feature branch: feature/<name>` line and
`Part of #<n>`, and #<n> carries a tier label and, in own mode, `scope.label` added by a
person. The hand-over gives a step issue the part tier label, and in own mode `scope.label`
too (#167). Take a step issue even when `scope.label` is missing (a step made before #167):
the person's approval of the design already brought it into the factory, and its merge
request goes into the feature branch, whose rules come from the feature's tier. Keep the
labels the hand-over gave it.

Tiers say what a change does to the product: T1 fix (the code contradicts a documented line,
quoted in the triage comment's `Spec:` line), T2 addition (a new option, value or field, or a
fix with no doc line when nothing is left to decide; it writes the behaviour into the area's
doc; open choices the operator answers one by one in a comment keep it T2, however many: ask them on the issue; replacing a documented behaviour, a
rule, a gate or a dependency's behaviour that no person decided is T3), T3 behaviour change (a person must decide what the behaviour becomes, in a
design: the choices depend on each other, or alternatives must be weighed in a document), T4 new concept,
and T5 factory when `factory.yml` has it (a merge request that changes the factory's own rules
is T5 whatever its issue says: for each `factory-replay` row that changed, add a line
`Replay: !<n> merger: <why>`, `Replay: #<n> triage: <why>` or `Replay: !<n> review <model>:
<why>` to its description and retry the job). Tiers only go up. When you find that a T1 needs a decision the issue does not take (to T2: ask it on the issue), that a T1's or T2's open choices
depend on each other or need a design document (to T3), or
that a T2 or T3 adds a concept (a new area,
a new term in the overview, a new public API family), add the higher tier label yourself, with
a comment that cites the evidence (`file:line`, the test, the review finding), and continue on
that tier's path: T3 and T4 need a design first. Never remove or lower a tier label; only a
person does that. A T4 waits until a person asks for its design.

Write your merge request description by the repository's merge request template and fill
every section: `**Goal:**`, "Why it matters", "Not a goal", "What changed", "How it was
checked", "Compatibility" (`.kcfactory/schema.md`, "How an issue and a merge request are
written"). "N/A" with its reason is an answer. Write the first three when you open it and do not
rewrite them later; the rest follows the diff.

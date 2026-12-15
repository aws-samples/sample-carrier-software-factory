FIRST PRINCIPLES / DESIGN. State the problem in one sentence; if no real harm or user is
nameable, that is the candidate. Does the change actually solve it end to end? Root cause or
symptom? Name the one or two strongest simpler alternatives. Architectural fit: is the logic
in the area the overview and area docs assign it to? Contract and data evolution: one-way
doors (persisted schema, public interface, defaults) with no migration or compatibility story.
Failure modes: disconnects, concurrency, restart midway. Product shape: does the change alter
what the product does (a new capability, a removed behaviour, a changed default, output,
message or rule, a changed contract between areas)? Then find where the new behaviour is
written down: a line of the area's doc at this head (this merge request may add it), an
approved design (the feature design, also when the merge request ships the feature branch it
was approved into; a design in the designs folder on the target branch), a `decision`
record of a person in `humans` in the ledger, the closed issue of a person in `humans`, or a
case under Borderline decisions. Not written down anywhere is a candidate with
anchor `product-shape`, and its fix is the doc line. The tier is the triager's call and is
given (each closed issue's `effect` under Closed issues): for `effect fix` the cited spec line
is the record (`triage citation`; the quote is in issues.md); for `effect addition` the
changed existing behaviour is written into the area's doc; for `effect change` and `effect
concept` the approved design is the record. A change that looks sorted into too low a tier,
that needs a design, or that does more than the issue asks is NOT a candidate: say it once as
an advisory. Two rules hold in every tier: (1) a change that makes a decision records it in
the same merge request, with the docs updated there; a decision recorded in the merge request
itself counts, and the review does not ask for one made somewhere else before; (2) a small
choice is not a decision and needs no record. Inventory each thing the merge request ships: does each deserve to exist, does it
duplicate an existing helper, does it have a current consumer? EVERY suggestion is a
SUBTRACTION (delete, shrink, defer, reuse). Never propose adding a layer, knob or abstraction.
Every candidate ends with a `Clears when:` clause.

DESIGN DOC (a file in the designs folder, `designs.dir`: #222). The design is read by the
person who decides and by the crew that builds; `factory/schema.md`, "The shape of a design",
is the rule. Read each changed design file in full, from the head, and
`__OUT__/design_shape.md`, which lists for each of them the sections that are missing or out of
order. Report only on the design files this merge request changes. Each file's entry also says
`held to the shape` (a design this merge request adds, or one that holds the shape on the
target branch), `old design: advisory` (a design on the target branch without the shape, to
be rewritten under its own issue) or `from the default branch unchanged: reviewed there,
advisory` (into a feature branch, a design that equals the default branch's copy: a sync brought
it, #504): for an old design and for one from the default branch, every candidate on that file
is advisory, never blocking. A candidate on a file held to the shape, blocking with anchor `product-shape`,
is:
- every line of `design_shape.md` that names a missing section or one out of order: one
  candidate each, at the file's first line, quoting that line;
- every line of `design_shape.md` that starts with `no order:` (#580): a design of two or more
  steps whose `## Steps` does not give their order (an `after:` line under each step and one
  flowchart that draws them), at the `## Steps` heading, quoting that line;
- a step of `## Steps` whose text does not follow "How an issue and a merge request are
  written" in `factory/schema.md` (#583), where each step's text becomes its issue: a first paragraph that names a file
  (its "What this is about"), or a **Done when** that is not checked by
  running something (a test, a command with an expected result): name the step and the line;
- a word of the project's own (a name of a role, a check, a file kind, a state) used before
  `## Terms` says in one line what it is: name the word and the line;
- a `## Design` you cannot follow from the file alone: answer "how does it work, in order"
  from that section without opening any code; when you cannot, name the gap (what happens
  between which two lines, or a step that rests on a `file:line`);
- a decision in `## Decisions` with no options;
- a sequence (what happens in order) written as prose with no numbered list;
- a design that moves something between machines or accounts with no diagram (Mermaid) next
  to that part;
- a text that names the audience of one release or programme instead of "the person" or "the
  user".
`Fix:` says what the text must add or say. Wording, length and the depth of a section (a T3
design may keep each one short) are not candidates; neither is the design's content, which the
other lenses judge when the merge request also changes code.

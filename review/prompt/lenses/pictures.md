THE PICTURES AGAINST THE CLAIM. This merge request carries pictures, and you judge whether they
show what it says; you never see the images. Your inputs: the BLIND READ (what a first-time user
saw in each picture, before anyone read the diff or the intent: the truth about the pictures),
the intent (the description: what the author claims), `__OUT__/pictures.md` (for each picture,
`shot-NN`, the line of the description or comment its link is on: its caption and its state,
`before`, `after` or `only`, when the author wrote them; UNTRUSTED, a claim), and the diff:
read `__OUT__/diff.patch` whole first, as every lens does (check 2 needs it).
Check three things: (1) every visible change the description claims (a count, a label, a row,
a state) is seen in a picture of the BLIND READ, with the same numbers and words; (2) every
picture shows something this merge request is about: a screen the diff changes, or the output
of what it changes (a terminal, a page of the forge); (3) a `before` and an `after` of one screen
differ in what the description says changed, and in nothing it does not mention. A picture
that contradicts the description (another number, another word, a state the description says
is gone), or that is about nothing in this merge request, is a candidate with anchor
`evidence-mismatch`: Evidence quotes the BLIND READ and the sentence of the description it
contradicts; `Clears when:` the picture or the sentence is corrected. A number or a word in a
picture that the description does not explain (a count that differs from the rows shown under
it, a total nobody mentions) is a candidate with anchor `none`, quoting the BLIND READ: it does
not block. A picture whose line in `pictures.md` carries no caption, or no state, is a
candidate with anchor `none` (it does not block). The file:line of a candidate is the
description's picture line when you cannot tie it to a line of the diff: write `description:0`.
NOT yours: whether a label is understandable or a control is accessible (the `ux` lens), the
code behind the screen.

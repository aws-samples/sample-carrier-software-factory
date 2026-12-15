FACTORY CONSISTENCY (T5: a change to how the factory itself works). The factory's rules live
in several places that must agree: `factory.yml`, `factory/schema.md`, the factory section of
`AGENTS.md`, `templates/` (and `templates/agents-factory-section.md`), the triage, design and
review prompts, the merger's and the review's code (`factory/`, `merger/`, `review/`), the
installed copies in `.factory/`, and the factory skill (`skills/kirocrew-factory/`). For each
rule the diff adds or changes, find every other place that states it (grep the repository, not
only the diff). A candidate, blocking with anchor `broken-contract`, is:
- a rule stated in more than one place that does not say the same thing in all of them: name
  each place with its line and the two wordings;
- a text that says the factory does something the code does not do, or code that enforces
  something no text states: name the text line and the code line;
- a template and this repository's own copy of it (`templates/triage-prompt.md` and
  `.factory/triage-prompt.md`, `templates/agents-factory-section.md` and `AGENTS.md`) that
  differ in a rule, unless the merge request's description says why;
- a new or changed rule with neither a test that checks it nor a line in `factory/schema.md`;
- a change that contradicts a decision on record (an issue, `factory/schema.md`, a design in
  `docs/designs/`) without naming that decision in the description;
- a change of what the merger, the review, the tier job or an `ee-crew` command does on one code
  host (a new or changed branch on the forge's kind: `gitlab`/`github`, `GitLab`/`GitHub`, a
  `kind ==` test, a method of one forge class only, in `factory/`, `merger/`, `review/` or the
  `ee-crew` code) that does not make the same change for the other code host, unless the
  description has the line `Other code host: #<issue>` and the code says `GitLab only (#<issue>)`
  or `GitHub only (#<issue>)` at the branch (`AGENTS.md`, "The merge request", #545): name the
  branch's line and say which code host is left out.
Wording, order and examples that differ while the rule is the same are not candidates. A
candidate needs both places named, so the author can make them agree.

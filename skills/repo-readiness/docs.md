# Docs for agents

How to write the Start side: the area docs, the overview, the decisions and
the entry point. Remediate follows this; Assess uses the template to check
docs that exist.

## Rules

- **Docs follow the repository's layout.** First check whether `docs/` is
  published (a docs site built from it, a deploy workflow, a mirror to
  another repository): contributor docs placed there go public.
  - `docs/` exists for contributors and is not published: add to it and to
    its index; do not start a second tree.
  - No `docs/`: use `docs/architecture/` for the overview and `docs/areas/`
    for area docs.
  - `docs/` is published: put contributor docs in `contributing/` at the
    root, and say so in the merge request.
  - Under `contributing/` (or any base other than `docs/`) keep the same
    shape: `<base>/architecture.md`, `<base>/areas/<area>.md`,
    `<base>/decisions.md`. The entry point (`AGENTS.md`) stays at the root.
- **One doc per area, one overview, one entry point.** The entry point does
  not hold content; it links. An area doc does not repeat another area's
  contract; it links to it.
- **Every claim says how you know it.** A claim you checked carries its source
  in parentheses: a path, a path with a name in it (a function or class, a
  heading, a CI job: `src/app.py`, `load_config`), a test, or a command. Not a
  line number: every edit above the line moves it, and the citation goes wrong
  without anything failing (the factory's `factory-docs` reports a line
  citation into a file a merge request changes). A claim
  you could not check carries exactly `(inferred)`, optionally followed by a
  short reason after a colon: `(inferred: no test covers it)`. A person reads
  only the inferred claims and the decisions; when they confirm or correct
  one, the marker goes. An absence ("no test covers X") checked by a stated
  search is sourced: cite the search (`grep -rn <pattern> <dir>` finds
  nothing).
- **Settle what you can.** An `(inferred)` you could settle with a search, a
  read or a command must be settled and sourced, not marked.
- **A decision is a person's, on record.** An agent never decides, and a
  decision is never written from the code alone. Write one only when it names
  the person who made it and links where they said it on the forge: an issue,
  a merge request comment, a commit. An answer given outside the forge (a chat,
  a call, an answers file) is not evidence yet: the agent posts it on the docs
  merge request under the person's sign-in, in the person's words, with the
  line "Posted by Carrier Factory for @<login>, from their words in the chat.",
  and the entry links that comment (`remediate.md`, Start step 5, #744). A
  comment without that line, or with words the person did not give, is no
  evidence. The person's "yes" in answer to a comment that lists the decisions
  counts as giving them. Name the person as the answers give them
  ("the repository owner"); never link a scratch path.
- **Notes agents wrote are not decisions.** A design log, plan or "decisions"
  file that agents wrote for themselves explains why the code is as it is;
  it is design notes, whatever its title. Keep it, say so at its top, and
  link its entries as reasons, marked `(inferred: not confirmed)`. An entry
  becomes a decision only when a person restates it as above.
- **Decision entries are append-only.** One entry per decision in the form
  below, new entries at the end. Never edit or delete one: a change of mind
  is a new entry with a `Supersedes:` line, written or quoted by a person.
  Appending keeps the line numbers stable that the factory's triager and
  review quote (`decisions.md:line`). An entry outranks a report: a review
  finding, a failing test or an issue that collides with it is a request to
  change the decision, for a person; code that does not match it is a bug,
  and the entry is its spec.
- **Present tense, current behaviour.** No history ("we used to", "now"), no
  commit hashes or PR numbers in the prose; a source is a path, a test or a
  command. Links in a decision entry are fine.
- **Short.** An area doc stays under about 120 lines after the repository's
  formatter has run. If it does not, the area is two areas.
- **Do not cite the readiness report** from area docs or the overview: keep
  the fact in the doc itself. Only the entry point may link the report.

## Area doc template

```markdown
# <Area name>

<One or two lines: what this area does for the system.>

## Main files

- `<path>`: <what it holds>

## Talks to

- Uses: <area>, through <function, event, endpoint, file> (<source>)
- Used by: <area>, through <...> (<source>)

## Must stay true

- <invariant> (<source: the test or check that enforces it, or "inferred">)

## Easy to break

- <what goes wrong, and how it shows> (<source>)

## How to check a change

- `<command>`: <what it covers, time>
- <the test files that cover this area>
- <what to look at by hand, if anything: a page, a screenshot>

## Decisions

- <decision, one line>: <why>. <link>

## Terms

- **<term>**: <meaning>
```

Shared domain terms (used by every area) go once in the overview's Terms
section; an area doc defines only terms local to it.

## Decision entry

```markdown
## <The decision in one sentence>

Decided by: <name or role, as the person gives it>
Date: <YYYY-MM-DD, the day it was decided>
Supersedes: <heading of the entry it replaces; only when it replaces one>

- Why: <only what was true and said at the time>
- Evidence: <link to the issue, merge request comment or commit>
```

Leave out a section only when it is truly empty for this area, and say so in
one line rather than deleting the heading.

## Order of work

1. **Confirm the areas.** Use the list from the report, with the user's
   corrections. Do not start writing before this.
2. **Map what already exists onto the areas.** For every existing doc, ADR,
   reference, plan and CONTRIBUTING section, note which area each part
   describes and which template section it answers. Good existing content is
   the starting material, not something to rewrite: an area doc then mostly
   gathers, links and fills the gaps.
   - Keep content where the repository's own tools expect it (a reference a
     docs-sync check or the product reads, a published page). Link to it from
     the area doc instead of moving it.
   - Move or split content only when it has no such owner, and leave a link
     at the old place so existing links keep working.
   - Never drop a claim while restructuring: a claim that is wrong goes to S7
     findings and is fixed, not silently left out.
   - The map is a deliverable: existing doc -> area -> template section, and
     whether it was linked or moved. It goes into the merge request body.
3. **Write the area docs**, one per step, starting from step 2's map. For
   each: read its main files and tests, find what calls into it and what it
   calls (search for imports and uses), read the last changes to it in
   `git log` for what tends to break, skipping the commits held out for the
   question test (`git log --format='%h %s' -- <paths> | grep -v -f
   held-out.txt`, with the held-out short hashes one per line), and run its tests to fill "How to check a change" (one
   command per area). Mark every claim, including the ones you carried over.
   Note the finished area in `progress.md`.
4. **Write the overview** from the area docs: the areas, how they connect (from
   the "Talks to" sections and the real imports), where data lives, how the
   system is built and shipped. Draw the connections as a Mermaid diagram if
   the repository's docs render it.
5. **Write the decisions** a person made, as entries in the form above: in
   the repository's own decision record if it has one, else in
   `<base>/decisions.md` next to the overview. Cross-cutting ones (CI gating,
   source of truth, who approves) go there too; area docs link to the
   entries' anchors. For an answer given outside the forge, write
   `Evidence: restated on this merge request` until the comment posted for the
   person (`remediate.md`, Start step 5) exists, then its link. Notes agents wrote get one line at their top that
   says they are design notes and where the decisions are; copy no entry
   from them.
6. **Write or update the entry point last.** What the system is in a few
   lines, the commands from the Finish side (install, fast check, full tests,
   start app), the rule "a change that alters an area's behaviour updates that
   area's doc in the same change", and a table mapping paths to area docs. If
   the repository already has an entry point, add to it; do not replace it.
7. **Check the docs.**
   - **Unmarked claims.** List every bullet under "Talks to", "Must stay
     true" and "Easy to break" that has neither a source nor `(inferred)`, and
     resolve each one: source it, or mark it. `python3 scripts/docs-check.py
     --claims <doc files>` (no repository root: `--claims` comes first) lists them, and every `(inferred)` with file:line
     for the merge request body. It reads a bullet with its wrapped lines and
     takes any backtick or link as a source, so check by eye that each one is
     a path, test or command, not a code name.
   - **Links and paths.** Run `scripts/docs-check.py <repo> <doc files>` from
     this skill: every relative link, anchor and backticked path must resolve.
     Build outputs that exist only after a build may be listed as exceptions.
   - **The repository's own lint and format** on the new files (Prettier,
     markdownlint, a docs-sync check). Commit only when it passes.
   - **S7 again** on the new docs, at least ten claims.
   - The question test runs after this, in `remediate.md`, not here.
8. **List what the user must read**: every `(inferred)` claim with its file
   and line, and the decisions. Put the list in the merge request.

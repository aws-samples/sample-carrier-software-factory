---
name: repo-readiness
description: Assess whether an agent can work in the current repository on its own, at the start of a change (docs that say what it is changing) and at the finish (checks that prove the change from an isolated git worktree), by one base of practices; bring the repository there by an agreed plan; and assess it again later to show what moved.
---

# Repository readiness

An agent can work in a repository on its own when two things hold:

- **Start**: before a change, the docs tell it where the code it is changing
  lives, what depends on it, what must stay true and why.
- **Finish**: after the change, it can prove from a fresh git worktree that the
  change is right: install, build, run the tests, start the app, next to
  another worktree doing the same.

This skill measures both, each with its own level, and closes the gaps.

The files this skill names (`assess.md`, `remediate.md`, `docs.md`, `kb/` and
the others) are in this skill's folder, beside this file. When you do not know
that folder (a skill search gives these instructions with no path), run
`carrier skill repo-readiness` and read them from the folder it prints.

What it judges is one base of practices, `kb/`, next to this file: plain
markdown, one practice per heading, each with its Checks. 26 of them are the
readiness practices that make the two levels; 13 of those carry
`blocking: true` and are the only ones that stop anything. The rest of the base
is judged too and gives a report and a plan.

It needs nothing else: no Kiro Crew, no forge access for the assessment, any
agent, no tool to read the base. `scripts/docs-check.py` (Python standard
library) checks that links and paths in docs resolve, and `scripts/push-rights.py` checks,
before Remediate changes anything, that the `gh` or `glab` sign-in can push the plan.

## Modes

- **Assess** (default). Changes nothing in the repository, except the report and its results
  file, and the fetch of the full history into a shallow clone; the two files stay uncommitted (`assess.md`, "Report"): the results file is the next
  numbered file in `agent-readiness-results/` beside the report (`0.md` the first time). Goes through the
  practices of `kb/`, verifies every one by running it, asks the user only what
  running cannot answer, and produces a report with a plan and a results file
  with one line per practice. Read `assess.md`, and `docs.md` for the area doc
  template.
- **Remediate**. Takes a plan the user accepted and carries out the agent's
  part as two merge requests: the checks, then the docs. It ends with a clean run of Reassess,
  whose results file says what the repository looks like after it. Read `remediate.md`
  and `docs.md`. Without an accepted plan, run Assess first.
- **Reassess**. The same assessment again, of the commit that is checked out, on a
  repository that has a results file from an earlier run: it writes the next numbered results
  file, never changes an earlier one, and reports against the one before it which practices
  moved to pass, which moved away from it, which became unknown, and the two levels before and
  after. Meant to run once a month. Read `assess.md`, "Reassess". Without an
  earlier results file, it says so and runs Assess.

Read only the files for the mode you are in, plus `checklist.md` (the item ids
S1-C6 and the practice each one is) and the files of `kb/` it names. Also read
`large-ci.md` when C6 found a job that skips its own work, or a job added in
this merge request would have to skip.

## Always

- The repository's own description of itself (README, CONTRIBUTING, docs) is a
  hypothesis. A practice passes only when you ran it or checked it against the
  code.
- Statuses, evidence and levels are those of `kb/readme.qmd.md`, and the
  results file has two statuses this skill adds, `finding` and
  `not needed yet`, and one fixed evidence, "not assessed" (`assess.md`,
  "Results file"). A practice
  with a Check that applies and is answered unknown is unknown, never pass.
- Only the practices marked `blocking: true` gate, through the two levels they
  make. A practice without the mark never stops an install or a change,
  whatever its status.
- Work in a fresh worktree under your scratch directory, never in the user's
  working copy. The one exception is Assess's report and its results file, written where
  `assess.md`, "Report", says.
- Never read or print secret values. Check only whether a variable is set and
  where it is expected to come from.
- Ask before installing anything system-wide (Docker, a language runtime, a
  package manager). Project dependencies are fine.

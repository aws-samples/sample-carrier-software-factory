---
name: self-review
description: Review your own change before every push, with parallel reviewers chosen by the areas the diff touches. Always run it before `git push`; fix every blocker first.
inclusion: always
---

# Self-review before every push

Run this before **every** push of a merge request branch, in your own worktree. It is not the
CI review: it is cheaper, it knows this repository's areas, and it saves a whole round
(push, CI review, block, fix, new pipeline). Fix every blocker it finds, then push.

## 1. The diff and the areas

1. Write the diff of the merge request:
   `mkdir -p "$KIROCREW_SCRATCH/self-review" && git diff <target>...HEAD > "$KIROCREW_SCRATCH/self-review/diff.patch"`
   (`<target>` is `origin/<default_branch>` from `factory.yml`, or the feature branch the merge
   request targets).
2. Find the touched areas: every `factory.yml` `areas` entry whose `paths` match a changed file.
   Read each touched area's doc (`docs/areas/<area>.md`), above all **Must stay true**,
   **Easy to break** and **Talks to**, and the issue the merge request closes.
3. Note what the change claims: the issue's points and your planned description.

## 2. Reviewers, in parallel

Spawn one subagent per reviewer that applies (skip the others). Give each: the diff path, the
touched area docs' paths, the issue text, its charter verbatim, and the output format below.
Each reads the changed files whole and the other side of every changed contract.

**Contract and consistency** (always). For every rule, name, flag, config key, CI rule, file
format or message the diff adds or changes: grep the repository for every other place that
states or uses it (docs, `factory/schema.md`, `AGENTS.md` and `templates/agents-factory-section.md`,
skills, prompts, `DESIGN.md`, `.factory/` copies, comments, tests). Each place that now says or
does something else is an issue: name both places with `file:line`. Check every "Talks to"
partner of the touched areas.

**Correctness and guards** (when code changes). For each changed function: inputs that occur in
practice, error paths, empty and missing values, ordering and repeated events (a re-run, a
cancel, a retry), and every check, filter or guard the diff removes, narrows or makes
skippable. Check each touched area's **Must stay true** items against the new code.

**CI and checks** (when `.gitlab-ci.yml`, `.factory/ci.gitlab.yml`, `templates/ci*`,
`.gitlab/**`, `factory.yml` checks or tiers change). Which jobs now start or stop on a merge
request, on the default branch, on a schedule; which checks the merger requires per tier; what a
skipped job reports. A job that starts where it should not, or a required check that no longer
runs, is an issue.

**Security** (when `review/**`, `merger/**`, the EE shim or credential handling, tokens, CI
variables, or anything that runs merge-request content changes). Credentials in logs, output or
other processes' reach; untrusted text (diff, issue, comment) reaching a command, a markdown
render or a forge write; a confinement or allow-list that gets wider.

**Tests and claims** (always). Every point of the issue has code; every non-trivial hunk is in
the issue or the description; a changed decision has a test that runs it (missing test: high,
never blocker); a new test can fail (it runs the product, not the source text).

## 3. Output and fixing

Each reviewer returns:

```
Verdict: clean | issues_found
1. [blocker|high|medium|low] <file>:<line> - <what is wrong> - input -> path -> outcome - Fix: <change>
```

A **blocker** has a concrete input, a path to the changed line and an observable wrong outcome,
from code the reviewer opened ("could / might" is not one). Merge duplicates (found by two
reviewers = more confidence). Fix every blocker and every high you agree with, then run the
selected tests (the commands `bash tools/selected-tests.sh` prints, never a hand-picked list) and
`factory/docs_gate.py` again. With more than 3 items left, write them to
`$KIROCREW_SCRATCH/self-review/<branch>.md` with the questions for a person on top, and name it in the
merge request description. Then push.

Do not report style, naming or "consider" items, and nothing on lines the diff does not touch,
except a text the change left stale.

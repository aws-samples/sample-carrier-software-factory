# CI for a large repository

Build what this describes only when C6 found a job that skips its own work, or a
job added in this merge request would have to skip (C6 is the practice `pipeline_size_and_honest_statuses_known` in `kb/`; `checklist.md` has this trigger). Several
test suites, a slow suite or a monorepo alone are no reason: add plain jobs,
however many suites there are (`remediate.md`, "Large CI"). The one rule that
holds everywhere: **a job never skips its own work** (see "The rule").

It describes a path that was built and measured on one repository, the Carrier
factory installer on GitLab: a monorepo with the factory itself (Python)
and an app with three suites of its own (an installer suite, a Python backend,
and a TypeScript UI tested inside another project's checkout, Kiro Crew). Its
numbers are in "What it bought". GitLab is the worked example; "GitHub and other CI" says what
changes elsewhere.

## The rule

A check that does not run must not look like a check that passed.

- A job that starts, decides it has nothing to do and exits 0 shows **green**:
  on the merge request, and in the list of merge requests, where nobody opens
  the job to read "skip". A job that skips by an allowed failure exit code shows
  **yellow**. Both say "checked" for work that was not done.
- GitLab has no status a running job can end in that means "skipped"
  ([gitlab#357819](https://gitlab.com/gitlab-org/gitlab/-/issues/357819) is
  open). So a job that is not needed must not be **created**.
- The first time someone wants a job to skip, do not add `exit 0` to it. Add the
  plan below. That is how a repository grows into this shape without designing
  it up front.

An advisory job (allowed to fail while a new check settles in, `remediate.md`,
"Busy repository") is a different thing: it ran, and yellow means it failed.

## The shape: plan, then run

Three parts, from the first skip on:

1. **A plan job**, first and fast (15-23 s on the example). It reads the
   changed paths and decides, for every check, *run* or *not needed*, with the
   reason. It writes the child pipeline with only the needed jobs, and a plan
   file that lists every check and why.
2. **A trigger job** runs that child pipeline with `strategy: depend`, so the
   merge request's pipeline has the child's status.
3. **The default branch runs everything**, in the parent pipeline, from the same
   job definitions. That is the backstop: a plan that wrongly leaves a check out
   turns the default branch red, and the change since the last green run is
   the suspect.

Keep the job definitions in one plain YAML file (no `!reference`, so a script
can read it with a YAML parser), included by the parent for the default branch
and copied by the plan into the child for merge requests:

```yaml
# .gitlab-ci.yml
include:
  - local: .gitlab/checks.yml        # the checks; their rules: default branch only

factory-plan:                        # the name and plan/plan.json are what the factory merger reads
  image: python:3.12                 # has git
  script:
    - |                                    # the hashed list, as the templates install it (#622);
      R=.kcfactory/requirements-ci.txt; [ -f "$R" ] || R=factory/requirements-ci.txt
      if [ -f "$R" ]; then python3 -m pip install -q --require-hashes -r "$R"
      else python3 -m pip install -q pyyaml==6.0.4; fi   # no Factory layout yet: a pinned PyYAML
    - python3 .gitlab/plan.py --out plan   # writes plan/child.yml and plan/plan.json
  artifacts: {paths: [plan/]}
  rules: [{if: '$CI_PIPELINE_SOURCE == "merge_request_event"'}]

checks:
  needs: [factory-plan]
  interruptible: true
  trigger:
    include: [{artifact: plan/child.yml, job: factory-plan}]
    strategy: depend
  rules: [{if: '$CI_PIPELINE_SOURCE == "merge_request_event"'}]
```

The cost is one small job and a child pipeline start: on the example, the plan
job took 23 s and a child with one `no-check-needed` job 7 s, on a merge
request that changed only docs.

## Deciding what a merge request needs

In this order; every rule says *all* when it cannot decide:

1. **The CI itself changed** (`.gitlab-ci.yml`, the checks file, the plan and
   the selectors): every check, every test.
2. **The changed paths cannot be read** (no diff base, a fetch failed): every
   check.
3. **Zones.** Each job names the paths whose change makes it run: a regex of
   paths it reads, and for a job that reads almost everything, a regex of the
   paths it never reads (it runs when any changed path is outside them). Keep
   the zone in the job's own variables, next to the job, where a reviewer of
   the job sees it.
4. **Test selection by coverage**, for suites where a zone is too coarse.
   - A map of which test ran which line, built on the default branch.
   - The map is updated after each merge, not rebuilt: rerun only the tests the
     merge affects, with coverage, and splice their rows in.
   - A merge request runs the tests that ran the lines it changed.
   - A changed test file runs in full.
   - Rules for helpers, fixtures and package data say *all*.
   - So do a missing map, or a map too many commits from the base.
   - A label such as `tests::full` forces all.
5. **The plan writes why**, per check, into the plan file and its log. "Not
   needed: changes nothing in ee-ui's area" is what a person reads when they
   wonder why a job is missing.

## GitLab pitfalls that cost a run each

- A child job **without `rules` is not created** in a merge request's child
  pipeline: the child fails with `downstream_pipeline_creation_failed`. Give
  every copied job `rules: [{when: on_success}]`.
- A child pipeline **must have one job**. When nothing is needed, add one that
  prints the plan (`no-check-needed`).
- A child pipeline's jobs **read no `CI_MERGE_REQUEST_*` variables** (as seen
  on the example), and its `CI_PIPELINE_SOURCE` is `parent_pipeline`. Scripts that read them (diff base,
  labels, merge request id in a cache key) see nothing. Copy them into the
  child's top-level `variables:` with `expand: false` (a YAML variable
  overrides a predefined one), and set `CI_PIPELINE_SOURCE` to
  `merge_request_event` there.
- The parent's `default:` does **not reach the child**. Without
  `default: {interruptible: true}` in the child, a new push no longer cancels
  the running checks.
- A file the plan wrote (selected test ids) reaches a child job through
  `needs: [{pipeline: <parent pipeline id>, job: factory-plan, artifacts: true}]`. Pass
  paths relative to the project folder and resolve them in the job, which may
  `cd` elsewhere before it reads the file.
- A shallow checkout lacks the diff base: fetch
  `$CI_MERGE_REQUEST_DIFF_BASE_SHA` (depth 1) before any script diffs against
  it, or the selection silently runs everything.
- A planned part that depends on facts known only at run time (the merge
  request's tier, its scope) gets its own plan job that `needs` the job that
  knows them (dotenv), and its own trigger. `rules` cannot read those facts.

## The merger, when there is one

A merger that requires every check by job name sees none of the child's jobs
and refuses everything. The Carrier factory's merger reads a planned
pipeline (`factory/schema.md`, "checks"):

- the jobs of the head pipeline's child pipelines count as its own;
- a check the plan file of the head (`plan/plan.json` of a green job named
  `factory-plan`, with `"head"` the head commit) marks `"run": false` counts as
  passed;
- a plan cannot leave out `factory-docs`, an AI review or `factory-replay`;
- without a plan job nothing changes.

So **update the merger before the CI**: the new merger reads an old pipeline as
before; an old merger stops on a planned one ("required check did not run").
Name the plan job `factory-plan` and its file `plan/plan.json`.

## Caches and what to trust

Speed comes from not doing the same work twice, but a cache a merge request can
write is a way to hand the next job a forged result.

- Take a saved state (a big checkout, a typecheck's incremental state, the
  coverage map) only from what a **push pipeline of the default branch**
  uploaded, and check all of these:
  - the file name carries the uploading pipeline's id;
  - that pipeline's source is a push, and its ref is the default branch;
  - its commit is on `refs/heads/<branch>` (not on a tag of that name);
  - it was started by a person the default branch's own config lists, or by
    the merger's account when that account does not also act on issue or merge
    request text (a crew or triager token);
  - no newer file has the same name;
  - the checksum matches.

  The check on who started the pipeline is the one that matters most. A
  pipeline of a tag named like the branch, run with pipeline variables, records
  the same ref, source and commit as a push; only who started it tells the two
  apart. Read the list of people from the default branch, never from the merge
  request's checkout. On the example, the UI suite's saved states pass all of
  these checks (`.gitlab/ee-ui/trusted.py` there); its coverage map does not
  yet, and a forged map can make merge requests run fewer tests until the next
  default-branch run.
- A merge request may keep a state of its own between its own pipelines (a
  cache key with its id), never a key another merge request or the default
  branch reads.
- Never cache tools (`node_modules`, a virtualenv): they judge the next job.
- When a saved state is missing or refused, do the work in full. Slow, never
  wrong.

## Speed knobs that need no design

- A bigger runner for a heavy suite (on the example: 4 CPUs).
- Parallel test workers on that runner (`pytest -n 4`).
- A partial, sparse clone of a big dependency: only the folders the tests read,
  and blobs on demand. On the example that took 103 MB instead of 326
  (measured on a desktop).
- Fetch many blobs in one request, not one per file.

## What it bought

Measured on the example repository (the factory installer's own GitLab project, November 2026):

| Check | Before | After | By | Source |
|---|---|---|---|---|
| backend suite (needs a Kiro Crew checkout) | 20 min | 0.4 min | coverage selection | median per merge request, issue #99, note 6494129 |
| coverage map job | 14.8 min | 0.6 min | update after merge, not rebuild | the same note |
| installer suite (job) | 6.0 min | 2.4 min | 4 CPUs, `-n 4` | note 6494129 (median), merge request !134 (job 34546330) |
| UI suite, fetch of the other project | 34 s | 9 s | default-branch state from the package registry | job logs of !135 (first pipeline) and !139 |
| a docs-only merge request's checks | every check green after "skip" | the plan (23 s) and one `no-check-needed` job (7 s) | the plan | draft merge request !140 |

Over the 39 merge request pipelines before the plan, short green runs that did
no work were 28 and 21 for the two replay checks, 20 for the factory's `test`
suite, and 17, 10 and 5 for the app's backend, UI and installer suites (counted
from the job lists, merge request !139). The installer suite also got a
narrower zone, which changes how often it runs, not how long.

## GitHub and other CI

The shape is the same; only the mechanism differs.

- **GitHub Actions**: a `plan` job with `outputs`, and `if:` on every check job
  (`if: needs.plan.outputs.ui == 'true'`). A job skipped by `if:` shows as
  skipped (grey) and counts as success for a required check, so GitHub needs no
  child pipeline. Do **not** filter a whole workflow with `on: pull_request:
  paths:`: a required check from a workflow that never started stays pending
  forever and the pull request cannot merge. Make `plan` itself a required
  check: when it fails, every job that `needs` it is skipped, and a skipped job
  also passes. Not where the Carrier factory is set up or about to be: there no
  check is required, and the factory's merger reads `plan` itself
  (`remediate.md`, "Required checks, only without the factory").
- **Buildkite**: the plan step runs `buildkite-agent pipeline upload` with the
  needed steps.
- **Jenkins**: the plan stage decides, and later stages use `when { expression
  { ... } }`; a skipped stage shows as skipped.
- **Elsewhere**: whatever lets one step create or skip the next steps before
  they start. If nothing does, a job that skips must at least fail the "it ran"
  test a person reads (a distinct status or name), never plain success.

## When you set this up

- Measure first: the last pipelines of the default branch and of merge
  requests, per job, and which green runs did no work (their logs say why).
- Start with the plan and zones; add coverage selection for the slowest suite
  only.
- Write the zones, the selection rules and the trust checks into the
  repository's CI area doc (`docs.md`), with "Must stay true" lines and the
  tests that hold them: the plan is a gate, and a wrong regex leaves a check out
  without a sound.

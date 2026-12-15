# factory.yml

The factory's rules for one repository. It sits at the repository root and is read from the
default branch by everything that enforces a rule: the merger, the CI jobs `factory-tier`,
`factory-docs` and `ai-review-*`, and the crew. A merge request cannot change the rules that
judge it: the file is a gate path, so changing it needs a person's approval, and the new rules
apply from the merge on. `factory/factory.example.yml` is a filled-in example; `factory/fcore.py`
(`Config`) is the code that reads and validates it.

The **installed copy** is what `tools/upgrade.py` puts into the repository: this package's
`factory/` files, `review/` and the merger's one-file build, in `.kcfactory/`, next to the files
configure fills (`ci.gitlab.yml`, `review-calibration.md`, `docs-baseline.txt`, the two prompts)
and the team's journal in `.kcfactory/journal/`. A repository installed earlier has it in
`factory/` (the **legacy layout**) until its next upgrade moves it. The defaults below that name
a file of the installed copy follow whichever folder the CI probe chose.

Globs anywhere in the file are root-relative. `**` spans any number of directories, also none
(`**/migrations/**` matches `migrations/0001.py`); `*` and `?` stay inside one path segment. A
pattern without `**` matches only at the root: `AGENTS.md` is the root file, `**/AGENTS.md` is
any.

## version

`1`. Any other value is refused.

## forge

- `kind`: `gitlab` or `github`.
- `url`: the forge's web address as people open it: `https://gitlab.com`, a self-managed
  GitLab (a path prefix such as `https://host/gitlab` is fine), `https://github.com`, a GHE.com
  tenant or a GitHub Enterprise Server host. The API address is derived from it.
- `project`: GitLab project path with its namespace (`group/sub/repo`), or GitHub `owner/name`.
- `merge_method` (GitHub, optional): `merge` (default), `squash` or `rebase`. GitLab uses the
  project's own merge method setting.

The merger's cron message repeats `kind`, `url` and `project` because it needs them to find
this file; the merger refuses to run when the two disagree.

## default_branch

The branch the product ships from. The merger checks it against the forge's default branch.

## humans

Forge usernames (GitLab) or logins (GitHub) of the people who decide. Only an account in this
list can:

- approve a merge request that touches a gate path;
- approve a merge request whose tier has `automerge: false`;
- approve a feature branch going into the default branch;
- set a lower tier on an issue (a lower tier from anyone else, the crew and the triager
  included, does not count; anyone may set a higher one), or its first tier (see `triager`);
- ask the triager for a new triage of an issue with the label `factory::for_triage`, with or
  without a tier on it. From anyone else the label counts for nothing;
- clear an AI review block with `/factory override ai-review <full 40-character head sha> <class>
  [model=<model>]: <reason>`, any class (`false-positive`, `not-applicable`, `pre-existing #N`,
  `infra-failure <https job URL>`, `deferred #N` with N an open issue of this project (a defect tracked elsewhere is
  `owner-decision` with its link in the reason), `owner-decision`), a
  reason of 20-500 characters that is more than one `<placeholder>`. A person's line in any other wording counts too, as `owner-decision`: the full head sha and some words are enough (`/factory override ai-review <sha>: go on`), so a mistyped class costs no second comment. A line with a `<placeholder>` left in, with only a class and no words after it, or with a `model=` that is not a review model, does not count. The review's comment ends with such lines ready up to the reason for the three classes that need no argument (`owner-decision`, `false-positive`, `not-applicable`), the forms of the three that need one (`pre-existing #<issue>`, `deferred #<issue>`, `infra-failure <job URL>`) with when each fits, and one line without `model=` when both reviews block the head (#86); each blocking finding there starts with two to four plain sentences for the person who decides. The merge request's author, when it is the crew (an account in
  `crew`; #641: without `crew`, no author: only `humans` override), may post only
  `false-positive`, and the merger ignores it when a blocking finding of that review is a
  security, crash, data-loss, corruption or guard-removal one, or a product-shape,
  design-one-way-door, evidence-gap or evidence-mismatch one (a person owns those gates).
  A person's override that is newer than the failed review job makes the merger re-run that
  job once instead of merging (a forge may merge only on a green pipeline). The rerun reads the
  ruling and the files of the overridden findings, and agrees or blocks on its own; the merger
  never turns the job green itself. The crew's own override gets no rerun.
- #641, #650: a comment counts only as it was first posted, on a merge request and on an issue
  alike. An account that can write to the repository can edit another's comment while the
  author shown stays the same (GitHub: write access or an App with `issues: write`; GitLab: the
  Maintainer role), so the merger and the review do not read an edited comment at all: no
  override, `/factory review` or other command, no `Spec:` line of a triage comment, no person's
  words on a closed issue, no merger note. Edited means: on GitHub, `updated_at` is not
  `created_at`; on GitLab, GraphQL's `lastEditedBy` names another account than the author
  (GitLab moves `updated_at` for a reaction too; without GraphQL, a moved `updated_at` counts as
  edited). To change what a comment says, a person posts a new comment.

Bots, including the crew and the merger, must not be in it. For a feature branch the list is
always the default branch's.

## crew

Optional. The crew's forge accounts (the Kiro Crew instance's forge login). With it, only a
merge request one of these accounts opened is the crew's: its author may post the
`false-positive` override, and the review reads its disposition comments as the crew's. A person
outside `humans` who opens a merge request, or references a factory-labelled issue in one, gets
no say over a review block. #641: without `crew`, no merge request is the crew's and only
`humans` override; set it to the crew's accounts (setup writes them). Must not share an
account with `humans`. Like `humans`, it is always the default branch's.

## triager

The triager's forge accounts (the login it posts with): an account of its own, never the
crew's (`skills/kirocrew-factory/setup.md`, the roles table; EE refuses a triager that
can push). Besides a
person in `humans`, only these accounts may set an issue's first tier label. A tier below the
highest from anyone else, a member who may edit labels included, does not count: the issue stays
at the highest tier, and the merger says so once on the merge request (marker `tier-ignored`).
Without it, every first tier comes from a person. Must not share an account with `humans` (the
merger refuses that). The merger does not check it against `crew`: its rule is kept as it is, so
an older install with one login for both still runs (#11); a new install sets them apart. Always
the default branch's.

## merger

Optional. The forge accounts the factory merger merges with (the bot of its access token). With
`scope.mode: own` list it: the scope label it puts on its `factory: main red` issue counts only
for these accounts (`scope`, `label`; #229). Besides, read by this repository's own `ee-ui` job. In
`.gitlab/ee-ui/trusted.py` a file in the package registry counts only when a push pipeline of the
default branch uploaded it that a person in `humans` or one of these accounts started, since a
merge's pipeline is started by whoever merged (`docs/areas/ci-and-test-selection.md`). Without
it, only the pipelines of a person's merges count. Must not share an account with `crew` or
`triager`: a login listed there too does not count, and none counts when `crew` or `triager` is
not a single one-line list. Always the default branch's.

## checks

The repository's own CI checks, by name. Tiers refer to these names.

```yaml
checks:
  check: {job: check}                                     # GitLab CI job, or GitHub check-run name
  test:  {job: test, workflow: .github/workflows/ci.yml}  # GitHub Actions
  jenkins: {job: continuous-integration/jenkins/pr-merge, app: commit-status}
```

- `job`: the job name exactly as the forge shows it (GitLab job name; GitHub check-run name,
  which for a matrix job is `test (3.12)` and for a reusable workflow `caller / job`; a commit
  status context).
  A job that runs in parts is named by its base name (#709), green only when every part is
  (`factory/forges.py`, `_fold_parts`, `_fold_matrix`). GitLab's `parallel: N` parts `<job> 1/N` ...
  `<job> N/N` are read only as `<job>`: name `job: ee-install`, never `ee-install 1/16`. GitHub's
  matrix runs `<job> (<k>)` or `<job> (<k>, ...)` are read as `<job>` too, and each run keeps its own
  name, so `test (3.12)` above still names that one run.
- `workflow` (GitHub): the workflow file the check-run must come from. Required for GitHub
  Actions checks: a merge request can add a workflow with a job of the same name, and that job
  does not count.
- `app` (GitHub, optional): the app slug of the check-run, `github-actions` by default. Use
  `commit-status` for a CI that reports commit statuses (Jenkins, Buildkite) rather than
  check-runs; a check from any other app does not count.

Two names are built in and need no entry:

- `ai-review`: one job per model in `review.models`, named `ai-review-<model slug>`
  (`claude-opus-5.5` gives `ai-review-claude-opus-5-5`). On GitHub they come from
  `.github/workflows/factory.yml`. They run in the list's order (#612): the second model's job
  starts after the first one's and runs no model on a head the first one blocked; the merger
  reads it as blocked by the first, and retries it once that block is released. List first the
  model that blocks more often.
- `factory-docs`: the docs freshness job (`factory/docs_gate.py`). On a merge request it also
  reports a `path:N` citation into a file the merge request changes (`LINE-CITE`, a warning
  unless the job passes `--line-citations fail`).

The `repo_wide` tests also run on the merge result (#240; on GitHub #542): when every other rule
holds, the merger merges only when the newest `repo-wide-merge` job (`templates/ci.gitlab.yml`;
on GitHub the job of `.github/workflows/factory.yml`, `templates/github-workflow-factory.yml`)
passed on the head merged into the target's current head, and it retries that one job when the
target moved since; a pipeline or workflow without the job merges as before, and the merge note
says so.

A check the tier needs must have run on the merge request's current head commit and
succeeded; skipped, manual, cancelled or missing is a refusal. Any other check that failed
also blocks, unless the forge marks it allowed to fail or it is a check named here that only
another tier needs. A failed or cancelled run that a later, successful run of the same check at the head
replaced (an edit of the title cancelled it, or a re-run) blocks nothing (#1); a later run
that was skipped, cancelled or failed replaces nothing. One exception: a review job that ended as an infra failure (exit 4,
anchors `infra`: a lens did not run or read nothing, the model service throttled the
request, or the review ran out of time (kiro-cli exit 124), and nothing was found) does not hold the merge while another review model's job
passed on the same head; the merge note names it. A review that blocks still blocks, and when
no review passed, nothing merges (#23, `DESIGN.md`). A green `factory-docs`, AI review or
`factory-replay` job whose log says `[FACTORY-SKIPPED] <head>` skipped itself when the pipeline
ran (out of scope, or not that tier's check then): it is a refusal, never the check (#99).
On GitLab a pipeline may plan its checks (#134): a green job named `factory-plan` whose
`plan/plan.json` is for the head says which checks it did not create (`"run": false`). Such a
check counts as passed; a check the plan does not leave out must have run, in the pipeline or in
one of its child pipelines. A trigger job without its child pipeline has its own status: failed
or canceled blocks, manual or skipped did not run. The plan cannot leave out `factory-docs`, an
AI review or `factory-replay`. Without `factory-plan` nothing changes, and trigger jobs are not
read.

## tiers

Tiers from low to high, keyed by a short name (`T1` .. `T5`). The order matters: the highest
tier without `paths` is what an unsorted issue gets. A tier says what the change does to the
PRODUCT, not how big it is; T5 is the one exception, picked by what a change does to the
factory itself:

| Tier | `effect` | The change | Path |
|---|---|---|---|
| T1 | `fix` | the code contradicts DOCUMENTED behaviour and the fix brings it back | automatic merge when `automerge: true` |
| T2 | `addition` | a small new option, value or field in an existing area; or a fix with no doc line when nothing is left to decide | a person approves the merge request |
| T3 | `change` | needs a design: the issue leaves open what existing behaviour becomes, and its open choices depend on each other or need alternatives weighed in a document | a short design in a feature branch, approved by a person |
| T4 | `concept` | something the product did not have: a new area, a new term in the overview, a new public API family | a full design, drafted only when a person asks |
| T5 | `change` | the factory's own rules: `factory.yml`, the merger, the review, the triage and design prompts, the CI templates, the factory section of `AGENTS.md`, the factory skill (its `paths`) | a short design; the `factory-replay` check and the `factory_consistency` lens; a person approves |

- Documented means a line in an area doc, the user docs, a test, or the repository's decision
  file (`contributing/decisions.md` or its own). The triager quotes that line in its comment,
  as `` Spec: `<file>:<line>` "<quote>" ``; no line to quote, no T1. The review job checks
  that the quote is on that line of the target branch.
- A fix with no doc line is T2 when nothing is left to decide: a text the product shows that
  is untrue, unclear or shown at the wrong time, or a bug whose expected result the issue
  states. Its merge request writes the behaviour into the area's doc, so the next defect there
  is T1. When a person must choose the behaviour in a design (the choices depend on each
  other, or alternatives are weighed in a document), it is T3. The number of open choices does
  not decide the tier: choices the operator answers one by one in a comment keep it T2, and the
  triage comment lists them as `Questions:` with a `Crew:` line (#144).
  Replacing a documented behaviour, a rule, a gate or a dependency's behaviour that no person decided is T3. How to build what the
  issue states is the crew's choice, not a decision.
- Rule of thumb for T4: the change needs a new row in the `AGENTS.md` area map or a new term
  in the architecture overview. Then it is T4, even if it is small.
- T5 is optional, for a repository whose factory rules live in the repository itself (this
  one, #87). A merge request that changes one of its `paths` is T5 whatever its issue says; an
  issue labelled T5 is T5 too. It needs the `factory-replay` check: the changed rules run on
  the repository's own history (`tools/factory_replay.py`), and a result that differs from the
  recorded one without a reason in the merge request fails the job. Three parts, each a table:
  the merger (recorded merge requests through the default branch's merger and the merge
  request's), the triage (the merge request's triage prompt and tier texts on the recorded
  triaged issues, against the default branch's prompt and tier texts run on the same issues in
  the same job (#109); where both sides differ from an issue's recorded tier, that is reported,
  not failed) and the review (the merge request's review
  prompts, both models, on the recorded merge requests, against the default branch's prompts
  run the same way in the same pipeline; nothing runs when no review prompt changes; a replayed
  review with a lens that answered without reading the diff runs once more, #107). The triage
  and review parts run three times on each side, and a row's outcome on a side is the one more
  than half its runs gave, or `no majority`; the table shows each side's three outcomes (#164).
  A row that differs needs a line `Replay: !<n> merger: <why>`, `Replay: #<n> triage: <why>` or
  `Replay: !<n> review <model>: <why>` in the description. The model parts run confined, with
  the default branch's scripts; from the merge request only its prompts and rules, as data.
  So the merge request that adds the replay runs only its merger part (in a job without
  credentials); the model parts run from the next T5 merge request on.
  What it does not cover: the merger part replays each merge request as it stood when it
  merged, and a check its rules name that did not exist then counts as passed (that a tier
  needs a new check is in the diff); the review part replays the prompts with the default
  branch's `review/*.py`, so a change to that code is judged by its tests and the reviews, and
  it reads each merge request's issues and comments as the forge holds them now. A path cannot
  name a section, so `AGENTS.md` is not in this repository's T5 `paths`: an issue about its
  factory section is T5 by the triager's `tier::5`. The triage part runs only when the triage prompt or a
  tier's `triage` text changes, the review part only when a review prompt changes.
  `record-merger` and `record-triage` refresh the recorded history in `.factory/replay/`; its
  records name invented people and accounts only (#265).
- **Tiers only go up.** The crew, a review or anyone may move an issue up (a higher tier is
  only ever stricter): when a T1 turns out to need a decision the issue does not take (to T2,
  with its questions on the issue), when a T1 or T2 turns out to need a design document of its
  own because its choices depend on each other (to T3), or when it adds a concept (T2, T3), the
  crew adds the higher label with a comment citing the evidence and continues on
  that tier's path. Only a person in `humans` lowers a tier; from anyone else, the crew and the
  triager included, a lower tier does not count. One exception: a person in `humans` who puts
  `factory::for_triage` on an issue asks for a new triage, and the next tier the triager sets
  counts, a lower one included (the triager then removes the other tier labels and
  `factory::for_triage`).

Keys of each tier:

- `title`: a few words, shown in merger comments and to the triager.
- `label` (optional): the issue label for this tier; the key itself by default. EE reads the
  same key, so an omitted `label` works there too.
- `checks`: names from `checks` (or the built-ins) that must be green.
- `automerge`: `true` lets the merger merge into the default branch alone once every rule
  holds. `false` makes it wait for a person's approval; the merger's refusal then says that
  every other rule holds, so it would merge on that approval. Into a feature branch the steps
  of a T3 or T4 merge under the usual rules; only gate paths need a person there (with
  `designs.step_checks`, only `factory.yml`, the designs folder and the gate paths the feature
  branch's own `factory.yml` adds). T1 and T2 are `true`
  when the person answered so to setup's question of what the factory merges by itself
  (`skills/kirocrew-factory/configure.md`, step 4, "What merges alone"); the advice under it
  is to start T1 at `false` until the tier test passes, or until 20 T1 merge requests in a
  row were approved without a person changing the tier or the code ("Turning T1 automerge
  on"). A tier with a design (T3 and up) stays `false`: the config is refused otherwise.
- `effect` (optional): `fix`, `addition`, `change` or `concept`. By position when absent: the
  first tier `fix`, the second `addition`, the third `change`, the fourth and higher
  `concept`. The review reads it (`first_principles`, `product-shape`).
- `triage`: the text the triager decides by. Written from the repository's own issues by the
  rule above. For a library, read "option, value or field" as a public name, parameter or
  accepted value: T2 adds one; T3 changes how names or values resolve, deprecates, changes a
  default or an error, or drops a dependency; T4 adds a new public API family.
- `examples`: three real issues (and their merge requests) of this tier, from the repository.
  A T1 example names the documented line it restored. A young repository may have fewer, or
  none (`examples: []`): never open issues or test items (`skills/kirocrew-factory/configure.md`,
  step 3, "A young repository"). A new project, with no history at all, has `examples: []` on
  every tier (`skills/kirocrew-factory/configure.md`, "A project with no history").
- `needs_start` (T3, T4): the Start level the readiness report must reach before the tier is
  turned on (`contracts`). Nothing reads the report at run time: a tier is off when it is not
  in `tiers`, so add it only once the report reaches the level. The first tier that has it is
  the first tier that needs a design: the AI review takes an issue below it, written by a
  person in `humans`, as the recorded decision for exactly what the issue asks, narrowed by
  its `effect`.
- `paths` (optional): globs, as in `areas`. A merge request that changes a matching path is at
  least this tier, whatever its issues say (`fcore.path_tier`). A tier with `paths` is never
  the tier an unsorted issue or a merge request that fixes no issue gets: that is the highest
  tier without `paths` (`Config.top_tier`). A first label of such a tier on an issue counts
  only from a person in `humans` or the `triager`.
- `lenses` (optional): the review lenses of this tier (names from `review.lenses`, plus
  `factory_consistency`), instead of `review.lenses`. The review still adds `ux` and
  `pictures` to it when the merge request calls for them (`review`, `lenses`, #500).
- `design` (optional, from the first `needs_start` tier up): `short` (a behaviour change:
  every section of "The shape of a design", each one short) or `full` (a new concept: the same
  sections in full, with the new area and its doc). Default `full` for a `concept` tier, else `short`. A
  tier that starts from a design must have `automerge: false`: the merger treats T4 like T3.

A file with three tiers still loads: its tiers are `fix`, `addition` and `change`, and its T3
covers what T4 would.

The tier of a merge request is the highest tier among the issues it fixes (`Fixes #N` lines;
on GitLab also the issues the forge links) and the tier its changed paths pick (`paths`). The tier of an issue (`fcore.issue_tier`, label
events on GitLab, the timeline on GitHub):

- its first tier counts when a person in `humans` or the `triager` added it, or when it is the
  highest; from anyone else the issue stays at the highest tier (marker `tier-ignored`);
- after that, a higher tier counts from anyone, a lower one only from a person in `humans`;
- after a person in `humans` added `factory::for_triage`, the next tier the `triager` adds
  counts like a first tier, a lower one included; the label from anyone else changes nothing;
- removing a label never lowers the tier; with no tier label left the issue is the highest.

A merge request that fixes no tiered issue gets the highest tier without `paths`, or the tier
its changed paths pick when that is higher.

## triage

Rules for the triager, besides the tier texts.

- `when_unsure`: `higher` (pick the higher of two tiers that fit) or `ask` (ask the issue
  author and wait).
- `borderline`: the cases the person decided at configure time, each `{case, tier, why}`, written
  from this repository's issues or docs, or none (`[]`); Configure writes at most six (the loader
  sets no limit). A case that is word for word one of `factory.example.yml` fails `factory-docs`
  (`COPIED-CASE`, #549).

## overview, areas

The area map: which paths belong to which area doc. `overview` is the architecture overview.

```yaml
overview: docs/architecture/overview.md
areas:
  - {name: Game engine, paths: ["backend/app/game/**"], doc: docs/areas/game-engine.md}
```

The AI review reads the overview and the docs of every area the diff touches, from the target
branch. `AGENTS.md` keeps the same map as a table for agents and people; `factory-docs` fails
when the two differ.

## docs_allow

Paths the docs cite that exist only after a build or a test run (a test report folder,
generated code), so `factory-docs` does not report them as missing:

```yaml
docs_allow: ["e2e/browser/test-results/", "web/dist/"]
```

A doc path equal to an entry or under it is not a PATH finding. Plain repository paths only:
no globs, not the root. Use it for build outputs instead of the docs baseline, which is for
real debt. `factory-docs` reads it from the merge request's `factory.yml`, a gate path, so an
entry a merge request adds is approved by a person.

## designs

Where T3 and T4 designs live and which branches are feature branches.

- `dir`: the design folder, `docs/designs` by default; `contributing/designs` when `docs/` is
  a published site. Make it a gate path.
- `branches`: the feature branch pattern, `feature/*` by default.
- `step_checks` (optional, #96): the checks (names under `checks`, and `ai-review`) a step's
  merge request into a feature branch needs. When set, such a merge request needs only those of
  its tier's checks (no `factory-replay`, no EE suites), merges without a person whatever its
  tier, and of the gate paths only `factory.yml`, `dir` and the gate paths the feature branch's own
  `factory.yml` adds hold it. A step's code does not run
  on the gateway (steps and prompts are read from the default branch), so the checks that
  protect the factory run once, on the feature's merge request into the default branch, which
  keeps every rule. Unset: a step has every check and gate path of the default branch.
  Setup writes it with a design tier (#581): every check under `checks`, `factory-docs` and
  `ai-review`. Removing the line gives the steps every check and every gate path of the default
  branch again: a step that changes a gate path then waits for a person, and any other step still
  merges into the feature branch on green checks. A step's own CI runs
  when its branch is pushed, before it merges, on GitHub as on GitLab; the workflows that run with
  the default branch's files (`pull_request_target`, `workflow_run`, `schedule`) are not taken
  from a feature branch, so merging a step into one starts nothing new.

A merge request into a feature branch is judged by the default branch's rules (with
`step_checks`, the step rules above), made stricter
by the feature branch's own `factory.yml`: it may add required checks per tier, gate paths
and screenshot globs, and turn `automerge` off, but never relax a rule. `humans`, `forge`,
`designs` and the tier list are always the default branch's, because a feature branch can be
created by the crew without review. After merging into a feature branch the merger closes the
fixed issues itself; a feature branch reaches the default branch only with a person's approval.
On GitHub with one person in `humans`, who opens that merge request, it gets no approval: GitHub does
not let the author approve. That person merges it through the ruleset's bypass once the merger's only refusal
left is that approval (its note asks only for a person's approval: `needs a person's approval`, as a
design's last merge request carries the design file, or `only a person ships a whole feature`;
`skills/kirocrew-factory/go-live.md` step 4, #2). A private repository on GitHub Free has no
ruleset and so no bypass: there, that person merges it with the pull request's own merge button.

The AI review of a merge request into a feature branch reads the design from that branch. The
review of the feature branch going into the default branch reads it from the source branch as
the forge holds it (`origin/<source>`, not the merge request's head): the design was approved
there and reaches the default branch with that merge request.

## The shape of a design

Every design in the designs folder (`designs.dir`) has the same sections, as `## ` headings,
in this order (the order Kiro Crew uses for its own RFCs, #222):

1. `## Summary`: a few sentences a person who never saw the code can repeat. What the person
   asks for, what happens, and what they end up with, written as a short numbered list.
2. `## Motivation`: what is there today and what goes wrong with it, for the person. The
   problem comes before the solution.
3. `## Goals` and 4. `## Non-goals`.
5. `## Terms`: each of the project's own words in one line, saying what the thing is, before
   the text uses it.
6. `## Design`: how it works, in text that can be followed without the code. Every sequence
   (what happens in order) is a numbered list, one action per line. The text is for the reason
   behind a step and for trade-offs. Whatever can be drawn is drawn, in Mermaid (both forges
   render it), next to its list: a sequence between actors (the person, the agent, each
   gateway, the code host), a before and after of what sits on which machine or account, a
   state that changes. Each step gives its reason before its command. One running example goes
   through the section.
7. `## Decisions`: each one is the question in plain words, the options, what each option
   costs the person, the choice and why.
8. `## Steps`: one merge request each, isolated, with a "Done when" that is checked by running
   something (the "Designs" rules in the factory section of `AGENTS.md`). The order is part of
   it (#580): each step has, on a line of its own, `after: 2, 3` (the steps that must be done
   before it starts) or `after: nothing`, and under the list ONE Mermaid flowchart draws it, a
   box `sN` per step and an arrow `sA --> sB` for each "after", and no other arrow.
   `ee-design propose` takes the order from these lines and refuses one that differs; the
   hand-over posts the same flowchart with the step issues' numbers.
9. `## Backward compatibility`, 10. `## Security considerations`, 11. `## Alternatives
   considered`, 12. `## Open questions`: each one is present; "None" is an answer.
13. `## Code references`: the `file:line` facts, numbered, at the end, with the commit they
   were read at. The text above refers to them by number.

A T3 design (`design: short`) may keep each section short, but has every section. A T4 design
(`design: full`) has the same shape, in full.

**Two readers.** The design is written for the person who decides and for the crew that
builds. A reader with no code open can stop after `## Design` and say how it works. A crew can
build each step from the design and that step alone. Exact names, numbers and limits stay in
the text.

**The reader is "the person" or "the user".** A design never names the audience of one
release or programme (not "a graduate of the training", for example). The text must stay true
when the audience changes.

**The review holds it.** A merge request that changes a `.md` file in the designs folder gets
the `design_doc` lens on that file (`review/prompt/lenses/design_doc.md`). `review/design_shape.py`
lists the sections that are missing or out of order. The lens blocks with the anchor
`product-shape` on: a missing section; a design of two or more steps whose `## Steps` gives no
order (a step without its `after:` line, or no flowchart, or a flowchart whose arrows are not
the `after:` lines; `review/design_shape.py` lists it); a step whose text does not follow "How
an issue and a merge request are written" (a first paragraph that names a file, or a **Done
when** that is not checked by running something; #583); a project word used before `## Terms` defines it; a
`## Design` it cannot follow without the code (it answers "how does it work" from the file
alone); a decision with no options; a sequence written as prose with no numbered list; a
design that moves things between machines or accounts with no diagram; a text that names the
audience of one release. Fixing the text clears it. A merge request that changes only such
`.md` files gets the `design_doc` lens and no code lens. One that changes code and a design gets
both; a file renamed into the designs folder counts on both sides, so moving code there keeps
the code lenses.

**An old design is advisory.** The lens blocks on a design file the merge request adds, and on
one that passes the shape check on the target branch, so a rewritten design cannot lose its
shape. A design file that is on the target branch and does not pass the check there is an old
design: every candidate of the lens on it is advisory. `review/prepare.py` reads both sides and
marks each changed file in `design_shape.md` as `held to the shape` or `old design: advisory`.
On a merge request into a feature branch, a design file whose content equals the default
branch's copy is marked `from the default branch unchanged` and gets no blocking candidate: it
was reviewed on the default branch (#504).
The reason: the review's prompt comes from the target branch, so without this, the first
one-line change to an old design would block on the whole old file until its rewrite, which
has an issue of its own.

The design to follow is `docs/designs/operation-c-add-and-move.md`: it holds the shape.

## review

- `models`: two models from different families. A tier that needs `ai-review` without two
  different models is refused.
- `lenses` (optional): the review lenses, from `correctness`, `security`, `first_principles`,
  `tests_spec`, `ux`, `public_api`. Default: the first four plus `ux` when
  `evidence.screenshot_when` is set, else `public_api`. Whatever this list or a tier's
  `lenses` names, the review adds two lenses itself (#500): `ux` when the diff changes a file
  under `evidence.screenshot_when` (not under `screenshot_except`), and `pictures` (the
  pictures against the claim, not a name this list takes) when the merge request has a picture
  the review could save. A picture that contradicts what the merge request says, or shows
  nothing it is about, blocks with `evidence-mismatch`; the crew cannot release that block with
  its own override.
- The tier is the triager's call: the review never blocks to move a change to a higher tier
  or to ask for a design. `product-shape` blocks two things: a changed behaviour that no doc,
  design or person's comment states, which the author clears by writing the line into the
  area's doc; and a changed design that does not hold "The shape of a design", which the
  author clears by fixing the design. What a person in `humans` wrote in a comment on the merge request or on an
  issue it closes reaches the review as a `decision` record in the ledger.
- Recorded decisions (`first_principles`, `product-shape`), in every tier: a change that makes
  a decision records it in the same merge request, with the docs updated there. A decision
  recorded in the merge request itself counts; the review does not ask for one made somewhere
  else before. A small choice is not a decision and needs no record. (#87.)
- `calibration`: the review calibration file; a gate path, read from the target branch. By
  default `review-calibration.md` in the installed copy's folder: `.kcfactory/` when the CI
  probe chose a gated `.kcfactory/` and says so in `FACTORY_FOLDER`, else
  `factory/review-calibration.md`. The docs gate's default `--baseline` follows the same folder.
- `rules`: the review rules file; a gate path, read from the target branch. By default
  `review-rules.yaml` in the same folder as the calibration (`factory/review-rules.yaml` in
  the legacy layout). One entry per rule, each from a real case, scoped by path and blocking or
  advisory (keys in `review/repo_rules.py`, #156); an advisory rule never softens a finding with
  an anchor the crew may not release (`CREW_NEVER`). A missing file means no rules; a file that is not
  valid stops the review (fail closed).
- `skip` (optional, #603): files the review does not read because a check verifies them, such
  as a committed build of sources the diff also changes. Each entry is
  `{paths: [globs], check: <name>}`: `paths` are repository globs, and `check` is a name under
  `checks` that is in the `checks` list of every tier, and one of the repository's own: not `ai-review`
  (the review itself) or `factory-docs` (it checks the docs, not built files). A file that does not hold this does not
  load, so the review stops with a message that names the entry. The entries are read from the
  target branch, never from the merge request (one that adds an entry is reviewed with its
  files), and on a merge request into a feature branch only an entry the default branch also
  has counts, and only when that request's tier still needs the check. The review leaves a matching
  file out of `diff.patch` only when the check runs on the head: on GitLab, when the head's
  `factory-plan` plans it (the merger takes a check the plan leaves out as passed); the review
  waits for that plan up to `REVIEW_PLAN_WAIT` seconds (600). Otherwise it reads the file.
  `changed-files.txt` lists every changed file, a left-out one with
  `not read: verified by <check>`, and the comment says once per entry
  `Not read: <n> files under <globs>, verified by <check>`.
- `max_rounds`: when one lens blocks the same place this many rounds in a row, the crew stops
  fixing and labels the issue `crew: needs human`. `2`.
- `max_blocked_rounds` (#614): after this many blocked review rounds of a merge request, the
  review job runs no model on a new head: it fails with "round cap reached", prints the open
  findings of the last round and records 0 credits. A blocked round is an earlier head on which a
  review job ran a model and blocked it (its anchors line names findings; an infra failure,
  a review that failed closed, a wait for the first review or a capped job is none). A person in
  `humans` arms one more round with a comment that has a `/factory review` line, or a
  `/factory override ai-review <sha>` line, after the round that reached the cap; each such comment
  allows one more. No override releases a capped job: the merger retries it once a person armed a
  round, and the retry runs the review. A whole number, `0` for no cap. `3`.

## evidence

- `screenshot_when`: globs of files whose change shows on screen. A merge request that changes
  one ships with a screenshot in its description or a comment, or the merger refuses it. The CI
  job `factory-tier` checks the same rule first and fails when it applies and no screenshot is
  there (#5): the AI reviews and the docs gate need that job, so they do not run and spend
  nothing. To hold your own test jobs back too, give them `needs: [factory-tier]`. Attach the
  image, then run a new pipeline.

  A screenshot counts only when it is an upload of this forge (#456):
  - GitLab: the project's `/uploads/<secret>/<file>`. From GitLab 17.4 it is read through the
    API with the read token and must open as a PNG, JPEG, GIF or WebP; one GitLab answers with
    a redirect (an upload kept in object storage) counts unread, as the redirect is not
    followed. Before 17.4, or when `/version` is refused (401, 403, 404), there is no API to
    read it, and the link's shape is the check; any other failure of `/version` holds.
  - GitHub: a `user-attachments` link (on github.com also its storage,
    `user-images.githubusercontent.com` and `private-user-images.githubusercontent.com`),
    checked by its shape only: GitHub answers it with a signed redirect the token
    must not follow. And, since GitHub has no upload API (#541), a picture `ee-crew picture`
    wrote to the repository's `factory/pictures` branch: this repository's
    `/<owner>/<repo>/blob/<commit>/pr-<n>/<file>?raw=true`, counted when that commit is on
    the branch (`compare`, nothing behind) and the file there opens as an image.

  Any other link into a commit or a branch (`/-/raw/`, `/-/blob/`, `/blob/`), to another host
  or over plain http does not count and is not fetched. The host is the forge's own, also when the merger reaches
  the forge through a local sign-in proxy (#483). Every image link is looked at, and at most 4 uploads are
  read (the description's first), 10 seconds each; a forge that
  does not answer, or answers cut short, holds the merge request until the next pass.

  `ee-crew picture` marks each line it writes with `<!-- ui <12 hex> -->`, the id of the merge
  request's own diff (base...head) over the files `screenshot_when` matches and `screenshot_except`
  does not, read from the forge (#616). `factory-tier` and the merger recompute that id for the
  head: when the merge request has an `after` or `only` picture with a mark and none of them
  carries the head's id, the picture shows code older than the change under review, and they
  refuse it with "the after screenshot shows an older version of the screen (&lt;file&gt; changed
  since): take it again with `ee-crew picture`", before the reviews and tests run, exactly as for
  a missing screenshot. A picture with no mark (a person's, or an older `ee-crew`) counts as it
  does today. The id is over the diff's added and removed lines only, so a rebase that changes only
  the context around the hunks keeps it, and the writer and the gate read it from the same forge
  diff so a patch the forge omits or collapses is the same on both sides.
- `screenshot_except` (optional): globs excluded from that rule, such as tests.
- `max_pictures` (optional, default 40): how many of the pictures attached to a merge request
  the AI review downloads and reads for its blind read (#656). Every image link is looked at;
  when more than this are attached, the rest are not read. The review then knows two numbers,
  pictures attached and pictures read, and when they differ it raises no evidence-gap or
  evidence-mismatch finding that rests on a picture it did not read, and its comment carries one
  line, "Pictures: read N of M", with the reason (over the ceiling, not downloaded, not hosted
  on the forge). A whole number, 1 or more.

## gate_paths

Globs. A merge request that changes any of them needs a person's approval, whatever its tier
(a step into a feature branch with `designs.step_checks`: only `factory.yml`, the designs
folder and the gate paths the feature branch's own `factory.yml` adds hold it, #96):
`factory.yml`, the installed copy (`.kcfactory/**`; an older install: `factory/**`), the CI entry files, `AGENTS.md`, `.kiro/**`, the designs folder,
migrations, dependency manifests and lock files, test configuration.

#641: the files the code host runs CI from must be among them: on GitHub `.github/workflows/**`
(a pull request can add a workflow, `.yml` or `.yaml`), on GitLab the project's CI
configuration file (#650: its CI/CD configuration path, `.gitlab-ci.yml` when that is empty) and
every local file its includes reach (`include: <path>`, a list of paths, `local: <path>`),
followed from file to file on the default branch; a file of that graph that cannot be read, or
is not on the default branch, counts as uncovered, and so does a configuration path outside the
repository (`file.yml@group/project`, a URL). Includes of another project, a remote address, a
template or a component are not this repository's files, and a merge request here cannot
change them. While one is not covered, every merge request into the
default branch needs a person's approval, and the merger says which file is missing. A changed
path with a control character in its name (a line break, a tab) needs a person's approval too,
and the merger's notes show such a name escaped (`\x0a`). Patterns match any character of a
name, a line break included.

Into a feature branch, a gate path counts only when its content at the merge request's head
differs from the default branch's. A merge request that brings the default branch into a
feature branch (a sync) then needs no new approval for what a person already approved on the
default branch. A file missing on either side, or one the forge cannot read, still counts.

## scope

Which work the factory takes. Optional; without it, `full`.

```yaml
scope:
  mode: own              # own | full
  label: factory         # the label that puts an issue or merge request in the factory's stream
  adopt_wait_hours: 24   # an adopted merge request: how long its author has to answer first
  adopt_per_day: 5       # adopted merge requests started per UTC day
```

- `mode`: `full` (default): every issue and merge request, as before. `own`: only the
  factory's own stream, for a repository the team also works in by hand
  (onboarding, in the factory package's `kirocrew-factory` skill):
  - the triager sorts and the crew takes only issues that carry `label`;
  - a merge request into the default branch is in scope when it carries `label` or closes
    (`Fixes #N`) an issue that carries it; one into a feature branch always is. The label
    counts only when its latest add (GitLab label events, GitHub timeline) was by an account
    in `humans`: anyone who may edit labels could otherwise put a T1 into an automatic merge;
  - out of scope, the merger does not merge, rebase, comment on or report it (once, it says
    that a `label` added by someone outside `humans` was ignored). One exception (#336): a
    merge request the merger already wrote on (a note by an account in `merger`; none listed,
    no exception), not adopted and not only told that a `label` was ignored, that has since
    left the scope gets one note per head (reason `left-scope`) and is reported as refused. And
    `factory-tier` reports `FACTORY_IN_SCOPE=0`: `factory-docs` and the AI reviews then skip
    (GitLab: a green job that prints `[FACTORY-SKIPPED] <sha>`, no warning; GitHub: the jobs
    are skipped). The
    red-main watch still runs.
- `label`: `factory` by default. A person in `humans` puts it on; from anyone else, including
  the crew, a tool or an import, it does not count until a person removes it and puts it on
  again. One exception: on the merger's own `factory: main red` issue it counts when an account
  listed in `merger` added both labels, so the crew's repair of the default branch is the
  factory's (#229).
- `adopt_wait_hours`, `adopt_per_day`: for **adopted** merge requests, those in scope only
  through their own label (a person's merge request a person labelled; the crew's merge
  requests always close their labelled issue and are never adopted). The merger comments once
  to the author, at most `adopt_per_day` such comments per UTC day; waits `adopt_wait_hours`
  or until the author replies; then brings the branch up to date once (rebase or update when
  behind, else a new pipeline on the head, which on GitHub needs `actions: write` on the
  merger's token); and merges by the tier's rules only on checks that ran after its comment,
  so a green pipeline from before never counts. The author's latest reply containing "not
  yet" stops it; removing the label takes it out of scope.

A change of scope applies at the next tick of the merger and the next pipeline; one line takes
a repository back to `full` or to `own`.

## How an issue and a merge request are written

Not a key of `factory.yml`: the one rule for the two texts a person reads to decide, an issue
and a merge request description. A person who must approve reads them before the diff, so each
leads with the problem in plain words and only then gives the builder's part. The factory
section of `AGENTS.md` points here; the merge request template the factory installs carries
the headings (`.gitlab/merge_request_templates/Default.md` or `.github/pull_request_template.md`,
from the package's `templates/merge-request.md`).

**An issue**

1. **Title:** the outcome or the defect as a fact, in words a user of the product would use.
   Not a step number or a file name alone; "Step 11" may stand after it in brackets.
2. **First paragraph, "What this is about":** two to four sentences with no file name and no
   word of the project that is not explained: who meets this, what they cannot do or what goes
   wrong today, and what is different when it is done.
3. **Why now:** one line: what waits for it (an operation, another issue).
4. Then the builder's part: what happens or what to build, **Expected** as one solution,
   **Done when** checked by running something, **Needs**, references to the design and the code.
5. A word of the project used in the builder's part links to where it is defined, the first
   time it is used.

A design's step becomes an issue from its title and its text, and the text is written by this
rule in full: What this is about, Why now, then Expected, Done when and Needs, where Needs names
the steps it comes after by their titles (#583, the design prompt, Stage 2). The same text
stands under the step in the design's `## Steps`. The gateway posts it as written and adds only
what it knows: the link to the design, the feature branch, `Part of #<n>` and the issues the
step comes after by number; it has no field for these parts, so a change here needs no change
of the gateway.

**A merge request description**

- `**Goal:**` one sentence: what this achieves for a user, the outcome and not the mechanism.
- `## Why it matters`: who is hit and how, when this is left undone.
- `## Not a goal`: what it does not do on purpose.
- `## What changed`: for a fix, the symptom, the cause and the change that removes the cause;
  for a feature, the goal, the way chosen and why, and what was built.
- `## How it was checked`: the commands run and their results; what was not checked.
- `## Compatibility`: one line: nothing that works today stops working, or what does and why.
- The closing line (`Fixes #<n>` on its own line) as the tier needs it.

`**Goal:**`, "Why it matters" and "Not a goal" are written when the merge request opens and an
agent does not rewrite them afterwards; the rest follows the diff. A crew fills every section;
"N/A" with its reason is an answer. A crew's merge request whose description has no `**Goal:**`
line gets one advisory note from the merger that names the template; it does not block.

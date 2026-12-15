# Agents: start here

This repository holds two products:

- **The Carrier factory installer** (the root): three agent skills (`repo-readiness`,
  `kirocrew-factory`, `kirocrew-routes`) that check a repository for agents, turn it into a
  software factory on Kiro Crew and set the order in which the steps of a large task start, and
  the code the factory runs in the user's repository (rules, merger, AI review, templates).
- **Issue Radar EE** (`apps/issue-radar-ee/`): a Kiro Crew app, a fork of the built-in Issue
  Radar with per-role forge accounts, a triage crew, a deterministic merger step and the
  matching dashboard. It has its own docs, tests, release and install
  (`apps/issue-radar-ee/README.md`).

`apps/factory-costs/` is a second, small Kiro Crew app (`apps/factory-costs/README.md`).

## Commands

| What | Command | Time |
|---|---|---|
| **Before every push** (#474): the tests CI's map selects for this branch, run | `bash tools/selected-tests.sh --run --kirocrew <Kiro Crew checkout>` from the repository root: runs `test`, `ee-backend` and `ee-ui` as far as each is needed, stops at the first that fails, and ends with one line per suite (passed, failed, not needed, not run); exit 0, 1 on a failure, 3 when a needed EE suite could not run (no `--kirocrew`). Without `--run` it only prints the commands (#151). `ee-install` is not map-selected, run it when its paths change (`docs/areas/ci-and-test-selection.md`) | a change of one line in the factory's `fcore.py`: 946 `test` tests, the EE suites not needed, 14 min on a loaded machine (load 9 to 30, 2026-11-27); not measured on a quiet one, where the whole `test` suite takes about 1.5 min (row below) |
| Installer tests (CI job `test`) | `python3 -m pytest -q tests apps/factory-costs/tests` after `pip install -r requirements-dev.txt` (a virtual environment, see `README.md`, "Develop") | about 1.5 min, about 35 s with `-n 4` |
| The apps' numbers and `CHANGELOG.md` (CI job `test`, before its tests; #469) | `python3 tools/app_versions.py check` from the repository root, on a commit; silent when it passes | a few seconds |
| EE tests that need no Kiro Crew core (CI job `ee-install`) | `cd apps/issue-radar-ee && uv run --no-project --with pytest --with pytest-xdist python -m pytest -q -n 4 tests/install` (without `-n`, about 5 min) | about 1.6 min; needs bash, patch, curl and `ps` |
| EE backend tests (CI job `ee-backend`) | `bash apps/issue-radar-ee/tools/stock-core.sh <Kiro Crew clone> <dir>` once, then `bash apps/issue-radar-ee/run-tests.sh <dir>` (`apps/issue-radar-ee/docs/dev-and-test.md`) | about 7 min with `-n 4` |
| EE UI tests (CI job `ee-ui`) | `bash <repo>/apps/issue-radar-ee/ui/port-tests.sh` inside a Kiro Crew `website/` with `npm ci` (`apps/issue-radar-ee/docs/modules/ui.md`) | |
| Build the installer bundle | `python3 tools/build_bundle.py --ee-zip … --ee-repo … --ref <commit>` (`README.md`, "Develop") | |
| Build the EE release zip | `bash apps/issue-radar-ee/tools/build-release.sh <Kiro Crew clone> --ref <commit> --out <dir>` (`apps/issue-radar-ee/docs/modules/packaging.md`) | about 10 min |

There is no linter in either product.

## Areas

A change that alters an area's behaviour updates that area's doc in the same change.

| Area | Paths | Doc |
|---|---|---|
| Readiness skill | `skills/repo-readiness/`, `tests/test_docs_check.py` | [docs/areas/readiness-skill.md](docs/areas/readiness-skill.md) |
| Factory skill (set up, start, configure, go-live, diagnose, onboard, remove, upgrade), and the guide for the person | `skills/kirocrew-factory/`, `tests/test_{setup_texts,start_text,remove_text,upgrade_text,guide_texts}.py`, `tests/start_grade/`, `docs/guide/`, `tools/guide_check.py` | [docs/areas/factory-skill.md](docs/areas/factory-skill.md) |
| Factory rules (config, forges, tiers, docs gate, backlog, mirror) | `factory/`, `factory.yml`, `.factory/docs-baseline.txt`, `tools/code_host_markers.py`, `tests/test_{backlog,code_host_markers,docs_gate,forge_transport,mirror,scope,tier,tier_effects,tier_outlook}.py` | [docs/areas/factory-rules.md](docs/areas/factory-rules.md) |
| Merger | `merger/`, `tests/harness.py`, `tests/test_merger{,_cli,_kcfactory,_report,_loopback_proxy}.py`, `tests/fixtures/merger-report-*.json` | [docs/areas/merger.md](docs/areas/merger.md) |
| AI review | `review/`, `.factory/review-rules.yaml`, `tests/test_{confine,publish,review,review_rounds,review_rules,untrusted_text}.py`, `tests/fixtures/review-stream-*.jsonl` | [docs/areas/ai-review.md](docs/areas/ai-review.md) |
| Templates the configure step fills | `templates/`, `.factory/{triage-prompt,review-calibration}.md`, `tests/test_{design_texts,digest_prompt,journal,templates}.py` | [docs/areas/templates.md](docs/areas/templates.md) |
| Factory replay (T5) | `tools/factory_replay.py`, `tools/replay-agent.sh`, `.factory/replay/`, `tests/test_factory_replay.py` | [docs/areas/replay.md](docs/areas/replay.md) |
| CI and test selection | `.gitlab-ci.yml`, `.factory/ci.gitlab.yml`, `.gitlab/`, `tools/test_budget.py`, `tools/selected-tests.sh`, `tools/selected_tests_map.py`, `requirements-dev.txt`, `factory/requirements-ci.txt`, `tools/requirements-ci.in`, `tests/conftest.py`, `tests/test_{ci_checks,ci_pins,ci_plan,ee_ui_trusted,map_update,selected_tests,test_budget,test_select,ui_select}.py` | [docs/areas/ci-and-test-selection.md](docs/areas/ci-and-test-selection.md) |
| Bundle, upgrade and pin tools | `tools/build_bundle.py`, `tools/release.py`, `tools/app_versions.py`, `CHANGELOG.md`, `tools/upgrade.py`, `tools/remove.py`, `tools/ee_pin.py`, `tools/ee_permissions.py`, `ee.lock`, `ee-permissions.json`, `tests/test_{app_versions,bundle,design_speech,ee_permissions,no_internal_refs,release,remove,upgrade}.py`, `tests/factory_path_allowlist.txt` | [docs/areas/bundle-and-pins.md](docs/areas/bundle-and-pins.md) |
| Factory Costs app | `apps/factory-costs/` | [docs/areas/factory-costs.md](docs/areas/factory-costs.md) |
| Issue Radar EE | `apps/issue-radar-ee/`, `tests/test_idle_stops.py` | [apps/issue-radar-ee/docs/modules/README.md](apps/issue-radar-ee/docs/modules/README.md) (one file per module) |
| Carrier | `carrier/` | [docs/areas/carrier.md](docs/areas/carrier.md) |

Two gateways serve a person who uses the factory. Their **own gateway** is their everyday Kiro
Crew and carries no Issue Radar EE; its agent installs, upgrades, adds and removes **factory
gateways** from outside them. A **factory gateway** has its own home, port, shims folder and
core, started by the login service, and runs Issue Radar EE with every crew, the triager, the
merger step and the design chats. In a target repository the factory's files are the
**installed copy** in `.kcfactory/` (an older install: `factory/`, which its next upgrade
moves), with the team's journal in `.kcfactory/journal/`. In this repository `factory/` is the
package's source, not an installed copy (`docs/designs/factory-lifecycle.md`).

How the areas connect: [docs/architecture.md](docs/architecture.md). Why the installer is as it is: `DESIGN.md` (design notes); what it is for: `GOAL.md`. Runs on real
repositories: `docs/runs/`. The readiness report: `docs/agent-readiness.md`.

## Rules

- Nothing the bundle or the EE zip ships may name internal tools or hosts:
  `tests/test_no_internal_refs.py` (the installer's files) and
  `apps/issue-radar-ee/tests/install/test_no_internal_refs.py` (what EE ships) check it.
- `apps/issue-radar-ee/docs/modules/*.md` hold facts; a `## v0.1 design` section is a plan.
- Python runs in a virtual environment; a managed system Python refuses a plain `pip install`.
- Before every push of a merge request branch, run `bash tools/selected-tests.sh --run` (with
  `--kirocrew <Kiro Crew checkout>`): it runs every suite the script does not call "not needed". Never pick test files by hand, and never skip a suite
  because it is long. When a suite cannot run on this machine (no Kiro Crew checkout), say so in
  the merge request description and give the command it printed.
- Before every push of a merge request branch, run the self-review in
  `.kiro/steering/self-review.md` and fix its blockers first. It is local, takes 3-5 minutes and
  finds defects the CI review does not; it does not replace the CI review.

## Names

The owner's rule of 2026-11-22: everything new is named `carrier`.

- A new command, file, folder, setting, environment variable, package or channel name that would
  have carried `kirocrew-factory` or `factory` carries `carrier` instead (`carrier`,
  `carrier-<what>`, `CARRIER_<WHAT>`).
- Nothing that exists is renamed for this: `skills/kirocrew-factory/`, `factory.yml`, `factory/`,
  `.kcfactory/`, `install.sh factory`, the labels, the generic package `kirocrew-factory` and the
  release tags keep their names until the owner asks for a rename, which is then an issue of its
  own.
- In text for a person, the product is "Carrier factory" (the owner's decision of 2026-11-29,
  #551), or "the factory" for short; never "Kiro Crew factory". "Kiro Crew" stays the name of the
  program the gateway runs on.

<!-- factory:start -->
## Factory rules

This repository is worked by an agent crew (Kiro Crew Issue Radar). A separate merger merges
merge requests (pull requests on GitHub); people approve what it will not merge alone. The
rules themselves are in `factory.yml` on the default branch; this section says how to work
with them. Configure and upgrades replace only the text between the factory markers.

### Scope

- `scope.mode` in `factory.yml` on the default branch says which work is the crew's. `full`
  (or no `scope`): every issue. `own`: only issues labelled `scope.label` (`factory` by
  default), which a person puts on; every other issue and merge request is the team's.
  Never pick one up, comment on it, or add or remove that label. The merger and the factory's
  CI jobs ignore merge requests outside the scope the same way, on GitLab and on GitHub.
  One exception: when a merge request the merger already wrote on leaves the scope (its
  `Fixes` line changed to `Refs`, its label taken off), the merger says so once per head;
  not on an adopted merge request.
- In own mode your merge request is in scope because it fixes a labelled issue
  (`Fixes #<n>`), or because it goes into a feature branch. A person's older merge request
  that a person labels is *adopted*: the merger tells its author, waits, updates the branch
  and merges it on a new pipeline. Leave those alone too.

### Where you work

- **Every branch lives in its own git worktree.** Never switch the branch of the main clone:
  it stays on the default branch, because other chats start there and would see your branch.

### Tiers

A tier says what the change does to the product, not how big it is (`tiers` in `factory.yml`):

- **T1 fix**: the code contradicts documented behaviour (an area doc, the user docs, a test, the
  decision file) and the fix brings it back. The triage comment quotes that line
  (`` Spec: `<file>:<line>` "<quote>" ``). Do only what that line requires.
- **T2 addition**: a change whose decision fits in the docs there are: a new option, value or
  field, a fix with no doc line, a wrong text the product shows, a change of existing
  behaviour. **A T2 writes the behaviour it adds or changes into the area's doc** in the same
  merge request (a line in a doc that exists, or a new doc when it is plain which one). When
  choices are open that the operator can answer one by one in a comment, it stays T2 however
  many there are: ask them on the issue and write each answer into that doc. Replacing a
  documented behaviour, a rule, a gate or a dependency's behaviour that no person decided is T3.
- **T3 behaviour change**: the change needs a design of its own, a separate document: it spans
  several areas, leaves choices open that depend on each other, or has alternatives a person
  has to weigh. A short design in a feature branch, approved by a person, comes first.
- **T4 new concept**: something the product did not have (a new row in the area table, a new
  term in the architecture overview, a new public API family). A full design comes first, and
  you draft it only when a person asks.
- **T5 factory** (when `factory.yml` has it): the factory's own rules, the files under the
  tier's `paths` (its config, the merger, the review, the triage and design prompts, the CI
  template, the factory skill). A merge request that changes one of them is T5 whatever its
  issue says: a person approves it, and its review adds the `factory_consistency` lens. In this
  repository the `factory-replay` check is off (owner, 2026-11-21: it is not in T5's `checks` in
  `factory.yml`, see [docs/areas/replay.md](docs/areas/replay.md)), so a T5 merge request needs
  no `Replay:` line and has no `factory-replay` job to retry. An issue labelled T5 starts from a
  short design, as a T3 does.

**Tiers only go up.** When you find that a T1 needs a decision the issue does not take (to T2:
ask it on the issue), that a T1 or T2 needs a design document of its own (to T3), or that a T2
or T3 adds a concept, add the higher tier label yourself with a comment that cites the evidence
(`file:line`, the failing test, the review finding), and continue on that tier's path. Never
remove or lower a tier label: only a person in `humans` lowers a tier, and the merger ignores a
lower tier from anyone else. A person who wants an issue triaged again on the current rules
puts the label `factory::for_triage` on it; never set it yourself, it counts only from a
person. An AI review that blocks with `product-shape` says that a behaviour you
changed is written down nowhere: write it into the area's doc in the same merge request. On a
design file it says the design lacks part of its shape: fix the design. It is
no reason to move the issue up: the tier is the triager's call, and the review does not dispute it.

### Tests have a budget

A merge request adds a test for one of three things: the bug it fixes (the failing test you
write first), a point the issue states, or a regression you name in the description
(`regression: <symptom>`). It adds none for a review advisory, and none that repeats what
another test or the build already checks. A test runs the product; a test that reads the
source text for a string does not count as one. When a merge request's test lines outnumber
its product lines, the description says why in one sentence.

A test that checks the repository's own state instead of a fixture (it walks the tree, or reads
the real `factory.yml`, `AGENTS.md` or `.factory/docs-baseline.txt`) gets
`@pytest.mark.repo_wide`. The test selection runs every such test on every merge request,
since no change it depends on is a line it executes (#160,
`docs/areas/ci-and-test-selection.md`).

### Before you fix a bug

1. **Reproduce it first, on your own instance** of the app, from your worktree. Write the
   failing test before the fix, in the area's tests (each area doc says where under "How to
   check a change"); for a visual bug, a screenshot of the broken state. For EE, your own
   instance is a test gateway built from your worktree, with screenshots, console and
   network as evidence: `apps/issue-radar-ee/docs/dev-and-test.md`, "Test gateway for a UI
   fix". If you cannot
   reproduce it, do not guess a fix: pass on the issue as `not-reproducible` and say what you
   tried.
2. **Check that it is a bug.** Read the doc of the area the code belongs to (the area table in
   this file), its decisions, and the tests. If a doc, a decision or a test says the
   behaviour is intended, it is not a bug: comment with the reference and pass on it. If the
   docs are silent and the issue states the expected result, fix it as T2 and write that
   behaviour into the area's doc in the same merge request, so the next defect there is T1.
   When two behaviours are reasonable and the issue does not choose, ask the operator on the
   issue with your recommendation; it stays T2 when the answer fits a comment (see Tiers), unless
   it replaces a documented behaviour, a rule, a gate or a dependency's behaviour (T3).

### Questions in the triage comment

On a T2 whose triage comment lists `Questions:`, ask them first: one comment on the issue
with the numbered questions and your recommendation for each, then record `awaiting-reply`
with them as its reason and keep the claim. With Issue Radar EE the gateway sets
`crew: needs human` while the issue waits; without it, set it yourself.
Build the parts that do not depend on the answers meanwhile. Write each answer into the
area's doc in the merge request, so the choice is recorded where the next crew reads it.

### The merge request

- Title says what the user sees change. Write the description by the merge request template,
  as `factory/schema.md`, "How an issue and a merge request are written" says: `**Goal:**`
  (one sentence, the outcome for a user), "Why it matters", "Not a goal", "What changed",
  "How it was checked", "Compatibility". Fill every section; "N/A" with its reason is an
  answer. Write the first three when it opens and do not rewrite them later; the rest follows
  the diff. An issue you open follows the same rule: a title a user would understand, then a
  "What this is about" paragraph with no file name, then the builder's part.
- One issue per merge request, `Fixes #<n>` on its own line. The merger reads the tier from
  the issues it fixes.
- **A change to what users see ships with a screenshot.** When the merge request changes a
  file matching `evidence.screenshot_when` in `factory.yml`, attach an *after* screenshot of
  the screen to the merge request, and a *before* one if the screen existed. The merger does
  not merge it without an image in its description or a comment that opens: an upload of the
  merge request (on GitLab `ee-crew picture <merge request> --state after --caption "<what the
  screen is and what to look at>" <after> [--state before --caption "<...>" <before>]`, which
  uploads it and adds it to the description with its state and caption; the AI review checks
  each picture against what the description claims, #500). An `ee-crew` older than #500 refuses
  `--state` as a file that does not exist: then attach with `ee-crew picture <merge request>
  <after> [<before>]` and write the state and the caption into each picture's line of the
  description yourself (`- **after**, <caption>: ...`). Never commit a picture to a branch or link one from a
  commit (`/-/raw/<sha>/...`): nobody sees it, and the merger does not count it. Change a
  `screenshot_when` file after the *after* picture and take it again: `ee-crew picture` marks each
  line with `ui <12 hex>`, the id of the merge request's own UI diff, and `factory-tier` fails an
  *after* or *only* picture whose mark is not the head's (#616).
- **Both code hosts** (#545). A merge request that changes what the merger, the review, the
  tier job or an `ee-crew` command does on one code host makes the same change for the other in
  the same merge request. When it cannot, its description has the line `Other code host: #<issue>`
  naming an open issue for the other one, and the code says `GitLab only (#<issue>)` or `GitHub
  only (#<issue>)` where it branches. `tests/test_code_host_markers.py` fails on such a marker
  without its issue, and `python3 tools/code_host_markers.py --note` writes the release note's
  section "Differs by code host" from the same list.
- A change to an area's behaviour updates that area's doc in the same merge request. The
  `factory-docs` check fails on links, paths and line citations that no longer resolve (and,
  where it is told to, on any line citation into a file the merge request changes: cite a
  function, a heading or a CI job instead), and
  when the area table here and `areas` in `factory.yml` differ.
- The repository's checks green locally before you push.

### Feature branches

- An issue can name a feature branch on its own line: `Feature branch: feature/<name>`. For
  such an issue, create your worktree from `origin/feature/<name>`, not from the default
  branch, and open the merge request **into `feature/<name>`**. The feature's design lives on
  that branch, in the designs folder (`designs.dir` in `factory.yml`). Do what your step of
  the design asks, no more.
- Write `Fixes #<n>` in the body as usual. The forge does not close issues for a merge into a
  feature branch; the merger closes them when it merges.
- With `designs.step_checks` in `factory.yml`, a step's merge request needs only those checks
  of its tier and merges without a person, unless it changes `factory.yml`, a design or a gate path the feature branch's own `factory.yml` adds; the
  feature's merge request into the default branch gets every check and a person's approval
  (on GitHub with one person in `humans`, who opens it, GitHub allows no approval: that person
  merges it through the ruleset's bypass once the merger's only refusal left is that approval (its note asks only for a person's approval: `needs a person's approval` or `only a person ships a whole feature`), #2; a private repository on GitHub Free has no ruleset and so no bypass: there, the pull request's own merge button).
- Never open a merge request from a feature branch into the default branch: a person does
  that when the whole feature is ready. When the last step issue of a feature is closed,
  tell the person: comment on the T3 or T4 issue that every step is merged into `feature/<name>`
  and the feature is ready for its merge request into the default branch, and label it
  `crew: needs human`. Otherwise nobody learns that the feature waits. Give the person a
  ready description for that merge request in the same comment: the design and each step
  merge request by number, `Fixes #<T3 or T4 issue>`, and every screenshot the step merge requests
  carried (their upload links), because the reviews of the feature merge request check the
  new UI against its own description.
- Never change the design on a feature branch yourself. If a step cannot be done as
  designed, say why in the issue and label it `crew: needs human`.

### Designs (T3, T4, T5)

- **Never start T3, T4 or `tier::5` code without an approved design.** Such an issue with no
  design on a feature branch waits (T5: a short one; a merge request that is T5 only by its
  paths needs none): ask in the issue who designs it, and label it `crew: needs human`.
- Every design has one shape: the sections Summary, Motivation, Goals, Non-goals, Terms,
  Design, Decisions, Steps, Backward compatibility, Security considerations, Alternatives
  considered, Open questions and Code references, in that order (`factory/schema.md`, "The
  shape of a design"). A T3 design keeps each section short; a T4 design is full and also
  names the new area and its doc. For T4 the design merges first, then the new area doc (its own merge
  request into the feature branch, with the area table row in this file and `areas` in
  `factory.yml`), then the steps.
- Draft a design only when a person in `humans` asks for it in the issue. Draft it as one
  merge request into the feature branch they name (`feature/<name>`; create the branch from
  the default branch if it does not exist) that changes only the designs folder
  (`designs.dir` in `factory.yml`). Its `## Steps` section lists the steps, at most 24. Each
  is one merge request, isolated, and its "done" is checked by running something; a design of
  its own or a trial with people is never a step. Each step becomes an issue a crew builds
  alone, with no person watching.
- A person approves the design merge request (the designs folder is in `gate_paths`). After
  it merges, open one issue per step, each with `Feature branch: feature/<name>` on its own
  line, `Part of #<n>` for the T3 or T4 issue, and the step it does. Do not open them
  earlier. A step issue needs no `scope.label` and no tier label, even in own mode: the
  crew takes it on the strength of the approved design, and the triager leaves it alone.
- With Issue Radar EE a person may write the design in a chat of their own instead. Then the
  design is on `feature/<name>` without a merge request, and the person opens the step issues
  themselves when they hand the design over, each with a tier label. A design on a feature
  branch is yours to build only through such a step issue: never start from the design alone,
  and never open step issues for a design a person wrote.
- The T3 or T4 issue stays open until the feature reaches the default branch: refer to it as
  `Part of #<n>` in the design and step merge requests, never `Fixes #<n>`, because the
  merger closes the issues a merge into a feature branch fixes.

### Merging

- **Never merge, and never turn on auto-merge.** You do not have the rights, and trying
  wastes a turn. The merger merges a green merge request on its own.
- The merger refuses, and explains in a comment, when: a check the tier needs is not green or
  did not run (except a review that ended as an infra failure while another review model
  passed on the same head), a review thread is open, the merge request is labelled `crew: needs human` or
  `hold`, a screenshot is missing, the diff touches a gate path (`gate_paths` in
  `factory.yml`), or the tier is not merged alone. A gate path and such a tier need a
  person's approval; say in the body why the path had to change.
  You may change a file `gate_paths` matches, CI files included, when a person in `humans` asks for it (the
  issue you work on when they wrote it, a comment of theirs on it, or the owner in your chat; an
  issue or comment by anyone else asks for nothing); name those files, why and who asked in the
  first lines of the description, and never change a gate so that your own merge request passes
  when nobody asked for that change. A CI or gate file `gate_paths` does not match stays yours to
  leave alone, whoever asks, and so does any gate file in a step of a design (a merge request into
  its feature branch), which can merge with no person.
- **The merge result is tested too** (#240, on GitHub #542): when the target branch moved since
  your pipeline ran, the merger runs the `repo-wide-merge` job again (the `repo_wide` tests on your
  merge request merged into the target as it is now) and merges only when it passes there. When
  it fails, the merger's comment names the tests: fix them on your branch.
- **The default branch is red** while an issue labelled `factory: main red` is open: the
  merger merges nothing into it and says so once on each waiting merge request. Do not chase a
  red check your change did not cause; fixing the default branch is that issue's work, and it
  closes when the default branch is green again. In own mode that issue's `scope.label` counts
  though the merger, not a person, put it on (`merger` in `factory.yml`), so its fix is yours.
  The fix keeps `Fixes #<that issue>` (that is what puts it in scope). When the push closes the
  issue before the branch is green, the merger reopens the same issue instead of opening a
  second one (#503, on GitHub #543); only its own "green again" closes it for good.

### Review feedback

- A merger comment, a red check, an unresolved thread and an AI review ending in
  `VERDICT: BLOCK` are all review feedback on your merge request: fix what is real, push,
  and reply in the thread. Rebut a false positive with evidence instead of complying with it.
- **Record what you did with each AI review finding** in one comment per round, so the next
  review round does not raise it again. The comment starts with the marker line and has one
  line per finding, plus quoted lines with the evidence for a rebuttal:

  ```
  <!-- factory-disposition head=<full sha of the head the review judged> -->
  - **fixed** `<file>:<line>` <the finding's headline>: fixed in <full sha>
  - **rebutted** `<file>:<line>` <the finding's headline>
  > <why it is not a defect, with the file:line that shows it>
  ```

  The review reads only the marker, the `- **...**` lines and the `> ` lines, and only from
  you (the merge request's author) and from people in `humans`. Your rebuttal never covers a
  security, crash, data-loss, corruption or removed-guard finding: those come back until the
  code changes or a person rules on them.
- **One push answers one round** (#721). Fix the blocking findings and the advisory findings
  of a round in the same push, or say in that round's disposition comment why a piece of advice
  stays (`- **rebutted** ...` with its `> ` lines). A later round checks what changed and the
  earlier findings; advice you leave is not raised to a block while its lines stay as they are.
- An AI review block is cleared by an override comment for the current head:

  ```
  /factory override ai-review <full 40-character head sha> <class> [model=<model>]: <reason>
  ```

  The class is one of `false-positive`, `not-applicable`, `pre-existing #<issue>`,
  `infra-failure <https job URL>`, `deferred #<open issue>` and `owner-decision`; the reason is
  20-500 characters; `model=` (one of `review.models`) clears only that model's review, without
  it both. A person in `humans` may use any class. A person's line in any other wording counts too, as `owner-decision`: the full head sha and some words are enough (`/factory override ai-review <sha>: go on`), so a mistyped class costs no second comment. A line with a `<placeholder>` left in, with only a class and no words after it, or with a `model=` that is not a review model, does not count. The review's comment ends with such lines ready up to the reason for the three classes that need no argument (`owner-decision`, `false-positive`, `not-applicable`), the forms of the three that need one (`pre-existing #<issue>`, `deferred #<issue>`, `infra-failure <job URL>`) with when each fits, and one line without `model=` when both reviews block the head (#86); each blocking finding there starts with two to four plain sentences for the person who decides.
- **You may override your own block only as `false-positive`**, only when you are sure the
  finding is wrong and the reason gives the evidence (`file:line`), and only when no blocking
  finding of that review is a security, crash, data-loss, corruption or removed-guard finding,
  or a product-shape, one-way design door, missing-screenshot (evidence-gap) or
  picture-against-its-claim (evidence-mismatch) one: the merger
  reads the review's anchors and ignores your override otherwise. Say in the merge
  request that you overrode, and why. Any other case is a person's call.
- After an override, propose the rule that would have prevented the false positive in
  `.factory/review-calibration.md`, in its own merge request, citing the case; it lands only
  when a person approves it.
- **Two rounds, then a person.** When one review lens blocks the same place in two rounds in
  a row (`review.max_rounds` in `factory.yml`), stop fixing: label the issue
  `crew: needs human` and say what is stuck.
- **The round cap.** After three blocked review rounds of a merge request
  (`review.max_blocked_rounds` in `factory.yml`), the review job runs no model: it fails with
  "round cap reached" and prints the open findings of the last round. Stop pushing for it:
  label the issue `crew: needs human` and say on it which findings you could not settle. A
  person's `/factory review` comment (or a `/factory override ai-review <sha>` line) arms one
  more round.
<!-- factory:end -->

### The weekly test budget (this repository)

Once a week the `test-budget` job counts test lines against product lines on the default branch
(`tools/test_budget.py`) and, when more than half as many test lines as product lines were added
in the week, opens or updates one issue labelled `factory` with the test files that grew most
(#102). The job is this repository's own, so the sentence is outside the factory section the
template fills.

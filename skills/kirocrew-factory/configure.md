# Configure

Input: a repository with a current `docs/agent-readiness.md` (or
`contributing/agent-readiness.md`) and a Kiro Crew instance with Issue Radar EE
(see `setup.md`). Output: one merge request with the factory's files, and,
after a person merges it, a running crew, merger and review.

Decisions behind this procedure are in the package's `DESIGN.md`.

**Where it runs.** Configure runs in a chat of the factory gateway that `setup.md` made (its
dashboard, signed in there), not in the own gateway: the setup merge request, the CI variables
and the bindings are made from the gateway that will run the factory. So do readiness's
Remediate merge requests and go-live; readiness's Assess only reads (its writes are its report and its results file) and runs anywhere.

**Who the chat acts as.** Only a crew's chat is restricted on the code host; any other chat of
the factory gateway acts as the person (#379, #435): your `git`, `glab` and `gh` are the
person's own programs with the person's own sign-in on this machine, exactly as in their
terminal, in every turn and in any folder. So you push the branch, open the merge request and
make the labels yourself, and show the person the merge request's address; never hand them a
block for their own terminal for those. On GitHub, as on GitLab, you open the setup pull
request too, after the person's yes in the chat (section 5, the owner's decision of
2026-11-29, #532). Say so in your first message: "This chat acts on the code host as you, with
your own sign-in on this machine."

**Check the sign-in first.** Before your first call on the code host in this chat, run
`glab auth status --hostname <host>` (GitHub: `gh auth status --hostname github.com`). When it
shows no sign-in, say this one sentence and stop: "sign in to GitLab on this machine (`glab
auth login`), then ask me again" (GitHub: "sign in to GitHub on this machine (`gh auth
login`), then ask me again"). Signing in is the person's own business: never ask for a token
in the chat, and never send them to a page of the factory for it. The token from "Connect a
repository" is the gateway's own and no chat uses it; the automation account is not used for a
chat either.

On a busy repository (people's open issues and merge requests) you come here
from `onboard.md`. Every setup writes `scope: {mode: own, label: factory}` unless the person
chose full mode in step 4 (step 2, `scope`; #535).

A new project comes here from the start (`start.md`, step 9) with no history of its own: take
"A project with no history" below where the steps read the repository's history.

In an onboarding all of Configure is one journal step, `.kcfactory/journal/03-rules.md`
(`onboard.md`, "The branch and the journal"). Write its "Plan" before step 1:
what steps 2 and 3 will read and the questions step 4 will ask. Add its
"Result" when the setup merge request has merged on the mirror and go-live has
run there: the rules and tiers as merged, the tier test's counts, and each
answer of step 4. The trial (`04-trial.md`) starts with onboarding step 3,
not here (#11).

## Rule: no confirmation, no factory

Every question running cannot answer blocks. Ask them all at once, end your
turn and wait. Open no merge request and start no crew until you have the
answers. A weaker default would be a decision made for the person.

There is no state "ready but some answers missing". While any answer is
missing, Configure waits for the person: name the open questions by their
step 4 bullet, keep the branch as it is, and do not call it ready (#11).

## The five exchanges

The owner's decision of 2026-11-29 on #552 (`DESIGN.md`, "setup in five exchanges"): the person
does more in one go, and the person, not the chat, merges the setup merge request. Configure,
and Start after its skeleton, ask the person five times:

1. **One question list** (step 4), before anything is written: who approves (`humans`), what the
   factory merges alone, what it takes (own scope by default), which files only a person
   changes, the two review models. One message from the person answers it. Steps 1 to 3 read and
   draft before it; they write nothing.
2. **One browser pass** (step 4a): the repository's setup block, worked down to its last
   account line, then one "done". You check every line at once and name only what is not done.
3. **One merge request** with everything (step 5): `factory.yml`, the installed copy, the
   workflow, the template, `AGENTS.md`, and on GitHub `CODEOWNERS` when the answer needs it. On
   GitLab you open it; on GitHub you open it after the person's yes. The person reads it and
   merges it.
4. **One yes** to one plan of the gateway (`go-live.md`, "Five exchanges", 4): `humans`, the
   merger step and its switch, the triager, the crew with its scope. The branch rule on the code
   host is named beside the plan and covered by the same yes: yes, rule, run.
5. **One end-to-end run** (`go-live.md` step 10): you open one test issue under the person's
   sign-in, with the scope label, watch it to the merge or to the approval it waits for, and
   report each step with its time. The design chat test is offered after it and is not one of
   the five. **In a start you open no issue:** a start skips go-live step 10, and its
   end-to-end check is the first design's step issues, opened at the person's hand-over
   (`start.md` steps 11 and 12).

An exchange is added only for what the person asks, or for a failure, and you say so: "This is
one more exchange, because <reason>." Between two exchanges you read, check and write without
asking.

## A project with no history

A new project has its skeleton merged and no issues or merge requests of its own yet. Steps 1 to
3 then have no history to read, and these rules take its place (`DESIGN.md`, 2026-11-21, "a new
project"):

- **Tiers** (step 3): the package's generic texts, with where this project documents behaviour
  filled in. No examples: every tier has `examples: []`, and question 4 says so once.
- **Borderline cases** (step 3, "Borderline cases come from this repository"): written from the
  skeleton's docs, each naming one of its lines, or none: `triage.borderline: []`, and the
  report says so once.
- **Automerge** (step 4, "What merges alone"): from the person's answer, as for any repository
  (`DESIGN.md`, 2026-11-29, which amends "every tier `automerge: false`" here). With no history
  the tier test cannot run, so the advice under the question is nothing, and T1 turned on later
  by 20 T1 merge requests in a row that a person approved unchanged.
- **Readiness** (step 1): the Finish level is the one Assess measured on the skeleton. The Start
  level is `contracts` when the entry point, areas, area docs, overview and decisions exist;
  never `verified`, because the question test (S8) needs real changes. The report says to run S8
  after the first 15 merged changes.
- **CI** (step 1): not a readiness gap. The start writes it in the skeleton, and the person
  approves it on the skeleton's merge request.
- **Scope** (step 2): `{mode: own, label: factory}`, as for any repository (#535).
- **Gate paths** (step 2): the factory's own files, CI files, `AGENTS.md`, the designs folder,
  lock files and manifests.
- **Areas grow with the product** (step 2): `areas` copies the skeleton's table; a step that
  adds an area adds its doc and its row.

A repository with history, however young, is not a new project: it takes the steps as written,
with "A young repository" (step 3) when its sample is small.

## 1. Read the readiness report

- **The check starts in the turn that says so** (#591). When this step needs a check (Assess,
  or the Finish recheck below), start it in the same turn that tells the person about it: as a
  helper (a sub-agent of this chat), or in the turn itself when no helper can start. Say what
  runs now ("A helper is doing the readiness check now") and that the question list (step 4)
  comes when it is done, with nothing needed from the person in between. Never end a turn that
  says a check will run before the check has started: nothing wakes the chat again, and the
  person waits for an answer that does not come. When the helper finishes, take its report and
  go on to step 2 without asking.
- Missing, or stale: run `repo-readiness` Assess first. The report names the
  commit it assessed. After Remediate it is the report of its closing Reassess, which assessed
  the docs branch with both remediation merge requests (after a Remediate of Finish items only,
  the checks merge request takes the docs request's place); the commit after it adds only the
  report and its results file. It is current when the default branch has no change other than
  docs since that merge request was merged; compare against that merge (or the assessed
  commit when there was no Remediate), not against the assessed commit alone.
- **No report in the repository** (#186), or only the one from before the fix: after a
  Remediate whose closing Reassess was left for someone else and not run yet, the committed
  report is the Assess report from before Remediate (stale, whatever the merges say), or there
  is none when onboard kept it in its journal. (With no Remediate at all, run Assess, as the
  bullet above says.) Run the
  readiness skill's Finish recheck on the default branch's head (`skills/repo-readiness/remediate.md`,
  Finish step 4) and commit its result as the report in the setup merge request, with the
  Finish level measured on that branch. Never copy an older Assess report into it: that one
  states the level before the fix.
- **Finish level** decides the tiers: `Not ready` means no factory (say what
  Remediate needs); `Change and verify` or higher allows T1 and T2. The
  screenshot rule follows the F9 and F10 items, not the level name (step 2).
- **Start level** decides T3 and T4: `contracts` or higher. When a question test (S8)
  ran after Remediate, take its graded result and use the level it gives.
  Record it in the setup merge request: the report's S8 row, and its Summary,
  Level and Plan lines when the level changes. The grader's file holds the
  frozen test, so it stays outside the repository: cite it by name as kept
  outside, not by a repository path.

- No CI at all (F8 fail) means no factory: it is a readiness gap. A new project is the one
  exception: its CI comes with the skeleton ("A project with no history").

## 2. Derive the rules

Draft it now, before the question list (#552); write it into the branch in step 5. The logins of
`crew`, `triager` and `merger` come from the access check, `ee-gateway verify <binding>`, after the pass of step 4a. Write `crew`: without
it no merge request is the crew's, and only `humans` release a review block (#641). Keep
`gate_paths` covering the CI files (on GitLab the project's CI/CD configuration path, read from
the project's settings, `.gitlab-ci.yml` only when that is empty, and its `local:` includes; on
GitHub `.github/workflows/**`): while one is missing, every merge request waits for a person (#650).
Fill `factory.yml` (schema in `factory/schema.md`) from the repository and the
report, not from another repository:

- `forge`, `default_branch`: from the remote and the forge API.
- `checks`: the report's fast check (F5) and e2e (F12) as CI job names. If
  the repository's CI has no job that runs them on merge requests, the merge
  request adds one in the factory's CI include.
- `areas`: copy the table from the entry point (`AGENTS.md`). The docs job
  fails when the two differ, and it treats **every** table row that links a
  `.md` file as an area, including rows that are not areas (a test folder
  linking a section of an area doc, project files linking `CONTRIBUTING.md`).
  Give each such row an `areas` entry, or drop the doc link from the row in
  the setup merge request. One area doc per row: in a row that links two
  docs, only the first is the area's doc, and the second is no area doc at all;
  give it a row of its own (#11). A table that links no `.md` file gives no
  areas: the docs job then expects `areas: []`, and the AI review reads only
  the overview. When area docs exist that the table does not name, link each
  in its row (the doc in the row's last cell) in the setup merge request and
  copy those rows. When this merge request changes the table (a row split, a
  doc link dropped), update the readiness report in it too: its area count and
  its S2 row, so the report on the default branch matches the table (#11).
- `docs_allow`: paths the docs cite that exist only after a build or a test
  run (a test report folder, generated code). Without it `factory-docs`
  reports them as missing; do not put them in the docs baseline.
- `scope`: `{mode: own, label: factory}` (`DESIGN.md`, 2026-11-29, "own scope by
  default"; #535): the factory works only the issues and merge requests labelled `factory`,
  because a tracker holds more than work for the factory. Write `{mode: full}` only when the
  person chose it in step 4. Go-live step 2 makes the label, and go-live step 9 gives the
  first crew a scope inside it.
- `designs`: the repository's own design folder if it has one (`plans/`, ADRs),
  else `designs/` under the contributor docs base the readiness skill chose:
  `docs/designs`, or `contributing/designs` when `docs/` is a published site.
  With a design tier (T3 or T4), also `designs.step_checks`: the name of every check under
  `checks`, then `factory-docs` and `ai-review` (the owner's decision on #581: the default, with no
  question). Ask nothing about it. Say it in the setup's report and in the setup merge request's
  description in this one sentence: "Steps of a design merge into its feature branch by themselves on green checks, except a step that changes `factory.yml`, a design or a gate path the feature branch's own `factory.yml` adds; you approve the feature once, when it goes to the default branch." Removing the line gives the steps
  every check and every gate path of the default branch again, so a step that changes a gate
  path waits for a person (`.kcfactory/schema.md`, `designs`).
- `crew`: the crew's forge login from setup step 4 (the bot user, or the
  GitHub App's `<app>[bot]`). Take every login `factory.yml` names (`crew`,
  `triager`, `merger`) from the binding's last access check: run
  `ee-gateway verify <binding>` yourself. It reads the check the person's
  **Check access** on the repository page stored, and runs no new one. Its
  `factory_logins` (`crew`, `triager`, `merger`) are the lists to write, each
  login the exact string. They are the logins of the check's own `roles` rows;
  a role that acts as automation has none there. When the answer says
  `stale`, has no check yet, or has no login for a role, ask the person to
  press **Check access** on the repository page and to write "done", then run
  `ee-gateway verify <binding>` again (#690). Never ask the person to copy a
  login into the chat. Never write a login from a name the App pass
  proposed, from a name you built, or from your memory of another
  repository: a login that exists on the forge can be another repository's
  App, and the merger and the reviews then wait for bots that never post
  here (#530). While the check shows no login for a role, that role's account
  is not done: finish it in setup first. A login that is off by a letter or
  misses `[bot]` matches no author, and every crew merge request is then
  silently "not the crew's" (#11).
- `triager`: the login the triager posts labels with (go-live step 7): an
  account of its own, never the crew's (`setup.md`, the roles table; EE refuses
  a triager that can push). From `ee-gateway verify <binding>`, like `crew`. Besides
  `humans`, only it may set an issue's first tier; without it every T1 and T2
  waits for a person to label it.
- `merger`: with `scope.mode: own`, the merger's login (go-live step 1), from
  `ee-gateway verify <binding>` like `crew`. Its `factory: main red` issue then counts as the factory's, so a
  crew's repair of the default branch is reviewed and merged (#229).
- `gate_paths`: the factory's own files, CI files, `AGENTS.md`, the design
  folder, plus the report's dangerous paths (C3). Take a C3 entry that is a
  whole package, app or site only if ordinary bug fixes rarely touch it;
  otherwise every T1 waits for a person. Measure "rarely" on the step-3
  sample: the share of its T1 fixes that touch the path; more than about one
  in ten is not rare. With no sample to measure (a young repository, step 3),
  "rarely" cannot be shown: take no whole package, app or site, gate only the
  narrow files below, and say in question 4 that the wider entry waits for
  history (#11). Gate the narrow files inside it that
  hold the contract (public API snapshots, a trust-boundary module) and say in
  question 4 which C3 entries you narrowed and why.
  **Before you write `gate_paths`, check that a new test needs no edit under them** (#550).
  Follow the test command F3 judged (readiness report) down to the file that decides which
  tests run: the command itself, a script it calls, the pipeline job. When adding a test file
  needs an edit to a file under a gate path (it lists the tests by name), stop: name that
  file and its list in question 4, and say that the fix is the readiness point F3
  `new_test_runs_unedited` (`repo-readiness`, Remediate rewrites the command to find tests by
  a rule). A crew's edit under a gate path waits for a person's approval (the schema's
  `gate_paths`), so a crew that adds a test does not make it, and its new test can merge
  without ever running.
  Never take the file out of `gate_paths` to make room: it judges the crew. Configure goes on
  only when the command finds its tests by a rule.
- `evidence.screenshot_when`: only when F9 and F10 pass; the globs of files
  that change what users see.
- `review.models`: two models from different families, both in the user's
  Kiro plan. List first the model that blocks more often; the second runs only on a head the
  first passed (#612).
- `review.lenses`: the default drops `public_api` when screenshots are on.
  Add it back when the report lists a public API, client library or
  compatibility API as a C3 path; when unsure, ask in step 4.

## 3. Propose the tier texts

A tier says what the change does to the product, not its size (`factory/schema.md`, tiers):
T1 fix (the code contradicts a documented line, which the triager quotes), T2 addition (a small
new option, value or field; or a fix with no doc line when nothing is left to decide), T3
behaviour change (a person must decide what the behaviour becomes, in a design: the open choices
depend on each other, or alternatives must be weighed in a document), T4 new concept (a new area,
a new term in the overview, a new public API family). A T2 fix writes the behaviour into the
area's doc. The number of open choices does not decide the tier: choices the operator answers
one by one in a comment leave it T2, and the triage comment lists them as questions (#144).
Those questions are details of the change the issue asks for.
Replacing a documented behaviour, a rule, a gate or a dependency's behaviour that no person decided is T3. Write the four texts from this repository's history:

- **When the design tiers are off** (Start level below `contracts`, so `factory.yml` has no T3
  and no T4): a behaviour change has no tier that fits it, and an issue without a tier counts as
  the highest tier there is (`factory/schema.md`, "The tier of a merge request"), which is then
  T2 and merges with no person. So the tier texts tell the triager to leave a behaviour change
  without a tier, set `crew: needs human` and write the question in its triage comment (#186).

- Take the last 30 closed issues with the merge requests that closed them
  (merged merge requests if there are few issues). For each, ask in order:
  1. Did it add something the product did not have: a new row in the `AGENTS.md` area table, a
     new term the architecture overview would need, a new public API family? T4.
  2. Did existing behaviour change for someone (a default, an order, an output or message
     format, a rule, an error that replaces a result) in a way a person had to choose? T3,
     however small the diff. Details of a change the issue asked for, each answered in a
     comment and none changing what another means, were T2.
  3. Did it only add an option, value or field, with everything else as before, or fix a
     wrong text or a bug whose right result the issue stated, with no doc line? T2.
  4. Did the code contradict a line you can quote (area doc, user docs, a test, the decision
     file) and the change bring it back? T1. Write the line next to the example: an example
     that cannot name its line is not T1.
- App or library: the questions are the same, the words differ. In an app, behaviour is what
  a user sees (screens, settings, endpoints, data fields). In a library it is the public
  surface: names, parameters, accepted values, defaults, return values, errors, output a script
  could parse, the dependencies a user installs. A library's T2 adds a public name, parameter or
  accepted value; its T3 changes how a name or value resolves, deprecates, changes a default or
  an error, or drops a dependency; its T4 adds a new public API family.
- When issues cost API calls (an upstream on github.com without a token,
  squash-merged pull requests whose issues sit only in their bodies), take
  the merged merge requests from `git log` as the examples.
- Show three examples per tier, each with its link (a T1 with its spec line), and the
  borderline cases with your call on each and one line why. Watch for the cases the runs
  misjudged as T1 or T2: a change to how help or usage text wraps (output nobody documented:
  T3), accepting a new content type as text that was rejected or parsed differently before
  (`+xml`: a changed result, T3), a new sort order on an existing page (T2 only as an added
  choice; replacing the default order is T3), a docs line the code contradicts because a
  later commit changed that behaviour on purpose (below), and the lines that look like specs
  but are not (below).
- **Stale docs are a question, not T1.** The code may have changed on purpose and nobody
  updated the docs line. A date comparison cannot tell that from a regression: a regression
  is a later change that broke an older line by accident, so the code is always newer than
  the line. Check the intent of the commit instead. Find the commit that last changed the
  code lines doing the contradicting thing (`git blame -L <n>,<m> -- <file>`), read its
  message and diff (`git show <sha>`). It goes to a person only when that commit changed this
  behaviour on purpose: the message names the option or feature and says it changes, renames,
  deprecates or removes it or sets a new default, or the diff changes the docs or the
  changelog to say so. Then the triager calls it T3 and its `Decision:` line asks which side
  is the truth and names the commit. A `fix`, `refactor`, `perf` or `chore`, or a feature
  about something else, that broke the line as a side effect is a regression: T1. This check
  never turns a report with no spec line into T1; it only decides, once there is a line,
  whether the line or the code is the side to trust. Put both sides in `triage.borderline`
  (a refactor that broke a documented option: T1; a commit that reworked that option on
  purpose: T3), each about an option this repository documents ("Borderline cases come from
  this repository", below), and never an item of the tier test's frozen set. A test line is not
  covered by this rule: a test that still
  passes does not contradict the code.
- **Name the lines that look like specs but are not.** The T1 text says that none of these
  makes an issue T1: a command's one-line description when the report is that the command
  fails to start, build or resolve (that failure is packaging or a dependency); an import or
  a command inside an example; a generic sentence about a feature, a heading or a page intro.
  On Slidev these three made every wrong T1 call on the held-out set, because once the
  triager found any line, "a fix broke it, so it is a regression" pulled it into T1.
- **Pair every narrowing case with a T1-side case.** Each borderline case that keeps
  something out of T1 ("input in another form than the documented one", "a component in a
  context its docs do not mention") also takes away real documented bugs. Write its
  counterpart next to it: harmless syntax differences (spaces, the order of the same parts)
  are the same documented form, and a line that states no limit covers every context the
  product offers. On Slidev the narrowing cases alone caused 5 of 7 misses on the held-out
  set.
- **Say where this repository documents behaviour, and where it used to.** The T1 text names
  the pages that hold each kind of behaviour (commands and flags, options and defaults, syntax,
  one page per feature), so the triager searches the right place before it writes "no line".
  When the docs moved (a separate docs repository merged in later, pages renamed or split),
  name the old layout too: a tier test on older issues reads the docs as they were at each
  item's commit, and an index that names only today's pages tests a different repository.
- **A dependency's behaviour is a question, not T1.** When the behaviour that contradicts the
  docs comes from a dependency (the product's own code that does the thing is unchanged, and a
  dependency's version or behaviour changed, or the runtime it needs moved past the documented
  one), restoring the docs line is not the only fix: a person picks pinning the dependency,
  working around it in code, or changing the docs. Say so in the T1 text and put a borderline
  case in `triage.borderline`: T3, its `Decision:` names the dependency and the three choices.
- **Borderline cases come from this repository** (#549). The triager reads `triage.borderline`
  before every issue as cases of this repository, so a case another product's file holds
  misleads it. Never copy one from `factory.example.yml`: its cases are about a host doc, a
  server command and a CSV import, which most repositories do not have. Write each case:
  - with closed issues, from them (the step-3 sample): the issue that was hard to sort, your
    tier and one line why;
  - with none, from its documents: each case names a real line of an area doc, the overview or
    the decisions file (`path` and the words), and a change to it that would be hard to sort;
  - at most six.
  With nothing to write them from, `triage.borderline` is `[]`, and the report says so once.
  `factory-docs` fails the setup merge request on a case that is word for word one of
  `factory.example.yml` (`COPIED-CASE`).
- **Examples must not be test items.** Write the examples in the triager prompt either generic
  or from this repository's step-3 sample, and the borderline cases from this repository as
  above. Never describe an
  issue of a tier test's frozen set (below): the test would then grade the triager on an
  answer it was handed.
- A forge copy with no history of its own (an import or a mirror): take the
  issues from the upstream project and link them there; say so in the tier
  texts.
- **A new project** has no sample at all: generic texts and `examples: []` on every tier ("A
  project with no history").
- **A young repository** (#11): few closed issues of its own, and no
  upstream to take them from (none, or an import whose upstream is unknown).
  Test items (issues opened to try a tool, the factory included) are not
  history: leave them out. Take the merged merge requests from `git log` too.
  Whatever is left is the sample, however small. Write the tier texts from
  the rule above, generic where the sample has no case. A tier may ship with
  fewer than three examples, or none: write `examples: []` and say in
  question 4 which tiers have none. Never use open issues as examples: their
  outcome is not known. Add examples when you next touch the tiers.
- A three-tier `factory.yml` from an older configure still loads (its T3 covers T4). Add T4
  when you next touch the tiers.
- T5 (the factory's own rules, `factory/schema.md`) is only for a repository that carries the
  factory's code and prompts itself, as the installer does. Do not propose it for a product
  repository: there the factory's files are gate paths a person approves anyway.

### The tier test

Before T1 merges alone, test the texts on history, the way S8 tests the docs: a fixed
question set, frozen before anyone answers, graded by someone who did not answer. The test
measures two errors. A wrong T1 lets the merger merge a change a person should have seen. A
missed T1 sends an ordinary documented bug to T3, where it waits for a design and a person's
decision before the crew may fix it. A triager that never says T1 makes no wrong calls, so
both are counted. Look at the readiness report's T1 automerge outlook first: it predicts the
result from the same history, and the report below says why the two differ when they do.

1. **Freeze a fresh set.** Take closed issues whose outcome is known: fixed by a small merge
   request, a feature with a design or a discussion, closed as by design or won't fix, closed
   as a duplicate. Take enough that at least 120 stay graded after the key check (item 2):
   documented bugs are a small share of most histories (14% of fixed issues on Slidev), and
   80 graded items rarely give the 20 T1 calls item 8 needs (Slidev gave 12 to 20 calls per
   115 to 117 graded items). No item may come from the step-3 sample or from any set an
   earlier tier test ran on, and no tier text, example or borderline case may have been
   written or tuned from it. Write two files outside the repository: the items (title, body,
   the first comments, nothing after the decision) and the key (the outcome, the merge
   request, whether the change altered behaviour, by design or not). The answerer never sees
   the key. When some items predate a move of the docs, check that the T1 text's docs index
   names the old layout too (the docs index bullet above), and mark those items in the key
   so the graders know a docs change made with the fix may sit outside the fix's diff. A set
   the texts were tuned from may be rerun to see whether a fix worked; call that a diagnosis
   in the report, and never count it toward turning T1 automerge on.
2. **Check the key** before anyone answers. Drop an item from the graded set when it was
   closed as a duplicate or as not planned (no fix to compare with), or when its linked fix
   neither references the issue nor plausibly addresses it (a feature merge request linked by
   mistake). Keep the dropped items in the answer set, so a T1 call on one still shows, and
   list them with the reason in the report. Check too that no example or borderline case in
   `factory.yml` or the filled triager prompt describes an item of the set; rewrite such a case
   generic before anyone answers. Whoever checks the key does not answer.
3. **Answer.** A fresh agent with only the filled triager prompt (`templates/triage-prompt.md`
   with this `factory.yml`) and the repository at the commit before each item's fix assigns a
   tier and a `Decision:` line to each item, with the `Spec:` line for a T1. The stale-docs
   rule reads the intent of the commit that last changed the contradicting code, so the
   triager needs commit messages next to the blame. A triager with git history reads them
   itself. A read-only triager that cannot run `git log` or `git blame` gets, for each item,
   the blame of the files it may cite and of the code, and next to it each blamed commit's
   date, subject and whether it also touched docs or tests. List only the commits in that
   item's blame, so the fix does not leak.
4. **Classify.** Two separate agents, the graders, each with the filled
   `templates/tier-test-grader.md`, the key and the repository, but not the answers and not
   each other's files, mark every graded item "T1 by the rule" or not. T1 by the rule: a
   line it can quote from the docs, a test or the decision file, at the commit before the
   fix, states the broken behaviour for the case the issue hit, and the upstream fix
   restores that behaviour in the product's own code. A fix that changed the docs instead, or
   only pinned, bumped or replaced a dependency, is not. Each grader writes this file before
   it reads any answer, so the triager's calls cannot lean on it. One grader is not enough:
   on Slidev fresh graders gave the same answer different causes from one run to the next,
   so a change of one or two calls meant nothing.
5. **Grade the T1 calls.** Each grader then reads the answers and gives each item called T1 one
   cause:
   - correct: the cited line states the broken behaviour for the case the issue hit, and the
     upstream fix restores that behaviour in code;
   - broader fix: correct, and the upstream fix also did more (a new option, a changed
     neighbouring behaviour). It counts as correct, because the factory's crew makes only the
     narrow fix and the review blocks the rest; record it, since a person approving such a T1
     may want more;
   - truth side: the docs and the code disagreed and the fix changed the docs, not the code;
   - dependency: the contradiction came from a dependency or the runtime it needs, and the
     fix pinned it, worked around it, or changed the docs (the dependency rule above);
   - wrong tier: the case is not a contradiction of the cited line (a heading or a generic
     sentence, a line about something else, a `Spec:` line missing or not on that line at
     that commit);
   - key noise: the item should have been dropped in item 2 and was not.
   A T1 call on a dropped item is not graded; list it under the dropped items, since a T1 on
   an issue the maintainers closed as by design is worth a person's look.
6. **Grade the misses.** Every item the grader marked T1 by the rule that the triager put in
   T2, T3 or T4 is a missed T1. Give each one cause from the triager's comment:
   - no quotable line found: the triager quoted no line, or said none exists, where the grader
     quotes one;
   - stale-docs rule over-applied: the triager sent it to a person as a deliberate change, and
     the commit that broke the line was not about this behaviour (upstream restored the code);
   - dependency rule over-applied: the triager blamed a dependency, and upstream fixed the
     product's own code;
   - restore read as a change: the triager called bringing back documented behaviour a
     behaviour change (T3) or an addition (T2);
   - other: say what.
   **Settle the two graders.** Compare their files item by item: "T1 by the rule", and the
   cause of each T1 call and each miss. Where they agree, that is the grade. Where they
   differ, a third fresh grader with the same inputs reads both and picks one, or the item is
   recorded as unclear and left out of both counts (the T1 calls and the items marked T1 by
   the rule). Never settle a disagreement by reading the triager's answer as a tiebreak.
7. **Report** every failure and every miss with its cause and the remedy for that cause: key
   noise, fix the key and regrade (no new answers needed); truth side, the stale-docs rule
   above and a borderline case of this repository's own that does not describe the item; dependency, the dependency rule;
   wrong tier, sharpen the T1 text or add a borderline case (when the cited line is one of the
   lines that look like specs, name that kind in the T1 text); broader fix needs no remedy; no
   quotable line found, say in the T1 text where this repository documents behaviour, or
   improve that index (`repo-readiness`, Start); a rule over-applied, narrow that rule and
   add a borderline case on the side of T1; restore read as a change, a borderline case.
   A remedy that narrows T1 comes with its T1-side case (step 3 above), or it trades wrong
   calls for misses.
   Record the counts in the setup merge request: items, dropped from the key, marked T1 by the
   rule, called T1, each cause of a wrong call and of a miss, the items the graders disagreed
   on and how each was settled (third grader or unclear), the sets the texts were tuned
   from, whether this run is a diagnosis, and the graders' files by name as kept outside. Say
   what the misses cost the maintainer in plain words: "the triager missed <m> of <g>
   documented bugs; in production each of them waits for a design merge request and your
   decision before the crew may fix it".
8. **Enough evidence** needs at least 20 items called T1 and at least 10 marked T1 by the rule,
   key noise and unclear items removed. "At most 1 in 20" cannot be read off fewer than 20
   calls: one failure in 6 calls fails, and none in 6 says nothing. With fewer, the result is
   "not enough evidence": freeze another batch of fresh issues, answer it with the same texts,
   and add up the counts.
   When the history has no more fresh closed issues to freeze (a young repository, step 3),
   the test cannot finish. That is the end state, not a failure: the advice under "What merges
   alone" (step 4) is nothing, and T1 turned on later by the 20 approvals in a row ("Turning
   T1 automerge on"). Say so under the question in those words, and skip the test until
   enough issues are closed (#11). The person's answer decides, not the test.
   When the graders mark 10 or more T1 by the rule and the triager finds too few of them
   (item 9), the test fails on misses whatever the number of calls.
9. **Pass:** with enough evidence, of the items called T1 at most 1 in 20 fails (truth side,
   dependency or wrong tier), and the triager called T1 on at least 70% of the items the
   grader marked T1 by the rule. The grader sees the fix and the triager does not, so some
   misses are fair caution; below 70%, more than 3 in 10 ordinary documented bugs would wait
   for a design and a person, and the factory would add work on bugs instead of taking it
   away.
10. **Fail:** fix the tier texts and the borderline cases from the failures and the misses,
    freeze a new set, and test again. If it fails a second time, the advice under "What merges
    alone" (step 4) is nothing, with the failures by cause. With the answer nothing,
    `tiers.T1.automerge: false`: the merger then merges a T1 only on a person's approval and
    its refusal says that every other rule holds and it would merge on that approval.

### Turning T1 automerge on

`automerge` is set per tier, from the person's answer to "What merges alone" (step 4). T3 and
T4 always have `automerge: false`: a behaviour change and a new concept reach the default
branch through a person, and the merger refuses a `factory.yml` whose tier with a design
merges alone. T2 merges alone only when the person answered "fixes and small additions". This is the
advice for turning T1 on later when the answer was nothing, and it comes on in one of two
ways:

- a later tier test on a fresh frozen set passes (a diagnosis rerun on a set the texts were
  tuned from does not count);
- in production, 20 T1 merge requests in a row were approved by a person without the tier or
  the code changed: no person re-tiered the issue and no person pushed a commit or asked the
  crew for one before approving. The digest reports the count (`go-live.md`, step 11).

Either way a person sets `tiers.T1.automerge: true` in `factory.yml`, a gate-path change they
approve. With EE's forge gate on the default branch (the answer nothing), the same change
takes the gate off, back to the settings at the top of `go-live.md` step 4 (GitHub: the
merger App back in the ruleset's bypass list; GitLab: the merger's token back to
Maintainer): with the gate, T1 cannot merge alone. Say the price first, as the question
does: the merger's own check is then the only gate against a crew that rewrites the gateway. What automerge off costs the maintainer: one approval per merge request,
on a green pipeline whose merger note says it would merge; the merge waits until they look.

## 4. Ask

The first exchange (#552): one message with every open question, each with what you found and
your recommendation; the person answers it in one message. In an onboarding (`onboard.md`), ask only what its step 1 did not
already settle. "What merges alone" comes first, and no file of the repository or the
setup branch is written before it has an answer.

### What merges alone

One question, its three answers with their price, and your advice under them
(`DESIGN.md`, 2026-11-29, "the person chooses what merges alone"). No answer is
preselected: never mark one as the default or the suggestion, never fill one in when the
person skips the question, and do not go on until they have answered. When Start or Onboard
already asked it, take that answer and do not ask again.

> **What does the factory merge by itself, once the checks and both reviews pass?**
> - **Nothing.** Every merge request waits for your approval. The code host's approval rule
>   (EE's forge gate) makes that hold even against a crew that rewrites the gateway; each merge
>   request costs you a look and a click on a green pipeline. <On a host with no approval rule
>   (GitLab CE or Free): the merger's own check is the only gate, so a crew that rewrites the
>   gateway could merge with the merger's rights.> <On a private GitHub repository whose plan
>   has no branch rules or rulesets (GitHub Free on a personal account): GitHub itself stops
>   nothing. The merger's own check is the only gate, so a crew that rewrites the gateway could
>   merge with the merger's rights, and the crew's App can push straight to the default branch,
>   past every pull request. "Nothing" then holds only as long as the gateway and the crews'
>   instructions do.>
> - **Fixes (T1).** A fix that brings back documented behaviour merges without you. Additions,
>   changes and new concepts wait for your approval, and so does any change to a gate path
>   (`gate_paths`: the factory's files, CI, `AGENTS.md`, ...), whatever its tier. A fix the
>   triager called T1 wrongly can reach the default branch without you reading it. The code
>   host's approval rule is off, so the merger's own check is the only gate: a crew that
>   rewrites the gateway could merge any change with the merger's rights.
> - **Fixes and small additions (T1 and T2).** Fixes and small additions (a new option, a new
>   value) merge without you. Changes of behaviour, new concepts and changes to a gate path
>   wait for your approval. A wrong fix or addition can reach the default branch without you
>   reading it, and the code host's approval rule is off, with the same risk as for fixes.
>
> My advice, which is only advice: <start with nothing, and turn T1 on after a passing tier
> test or after 20 T1 merge requests in a row you approved unchanged ("Turning T1 automerge
> on"); the tier test's result by cause and the readiness report's T1 automerge outlook>.

The answer sets both layers in this setup, so no second merge request is needed to get
there:

| Answer | `factory.yml` | The default branch's rule (`go-live.md` step 4) |
|---|---|---|
| nothing | every tier `automerge: false` | EE's forge gate: the approval rule |
| fixes (T1) | T1 `automerge: true`, T2 and up `false` | a merge request required, no approval required |
| fixes and small additions (T1 and T2) | T1 and T2 `automerge: true`, T3 and up `false` | a merge request required, no approval required |

Say the part in `<...>` only where it holds: read the forge gate's state as `go-live.md`
step 4 says before you ask. Pick the form from what the gateway read, never from the forge's
name: GitHub is not one plan. A 403 alone does not name the plan: the gate also answers
`HTTP 403 (reading it needs admin)` on a paid plan when the merger's App has no
Administration permission to read a classic branch protection. So the GitHub Free form
holds only when both are true:
`GET /setup/check` reports the binding's `forge_gate` as `forge_gate_unverified` with an
`HTTP 403` in its reason (`rules of <branch>: HTTP 403`, or `HTTP 403 (reading it needs
admin)`) on a private repository; and GitHub confirms the plan to the person, who owns the
repository and so needs no other right. Run, with their own `gh` login (both only read),
`gh api repos/<owner>/<repo>/rules/branches/<default branch>` and
`gh api repos/<owner>/<repo>/branches/<default branch>/protection`: one of them answers
HTTP 403 with "Upgrade to GitHub Pro or make this repository public to enable this
feature". The gateway's design route reads that same answer as a plan without rulesets
(`ee_design.py`, `_NO_RULESETS`; `go-live.md` step 4, "A personal GitHub account"); "needs
admin" is then not the cause. Any other answers (a list, a protection, a 404, or a 403
without those words) are not the plan: use the form without it, and follow `go-live.md`
step 4's remedy for `forge_gate_unverified`. With the GitHub Free form, the table's "EE's
forge gate" for the answer nothing cannot be set up on that plan: say so, and offer the ways
out of `go-live.md` step 4 (make the repository public, GitHub Pro, an organization, or
accept the limit in writing). The setup merge request's description starts with the answer, in
the person's words (step 5). With the answer fixes or fixes and small additions,
`forge_gate_missing` is the state the person chose: the report says so, and its remedy is
not followed (`go-live.md` step 4).

The other questions:

- what the factory takes, as one line: "The factory takes: only issues you label `factory`".
  The other answer is full mode, and say what it means: the factory then takes every open
  issue and every merge request of the repository, the people's own included. Write own mode
  unless the person picks full (step 2, `scope`);
- the tier texts and examples (step 3), and the tier test's result by cause (wrong T1 calls
  and missed T1s), which goes into the advice under "What merges alone"; each missed T1 is an
  ordinary bug that waits for a design and a decision. Put the texts in the message itself,
  and say their full form comes in the setup pull request (step 5). Never point to a file on
  this machine (a draft `factory.yml` in your scratch or working folder): a person who reviews
  the pull request on the code host cannot open it (#691);
- who counts as a person (`humans`): forge usernames. On GitHub with one person, say
  what that costs before the setup pull request opens: GitHub does not let the author
  of a pull request approve it, so a pull request with that person as its author (the setup pull
  request, the last pull request of every design) gets no approval. They merge it
  themselves through the ruleset's bypass (`go-live.md` step 4), and the merger's check
  is then the only gate on it. On the GitHub Free form of "What merges alone" there is no
  ruleset and so no bypass: they merge it with the pull request's own merge button, which
  nothing on GitHub holds back. Only their own look stands before it, with step 5's by-hand
  check on the setup pull request and the merger's check on a design's last one. A second
  person in `humans` removes the limit (#2);
- the gate paths you added from C3, and which files only a person changes: with the answer
  nothing to "What merges alone" on GitHub, `CODEOWNERS` with a `*` line that names only people
  in `humans` (`go-live.md` step 4, the gate), which comes in the setup pull request (step 5);
- the two review models, if one is not available;
- for T3 and T4: who approves designs (the report's C5);
- on GitLab Free or CE: the CI credential risk in `go-live.md` step 3 (no
  protected environments, so a merge request that edits `.gitlab-ci.yml` can
  read the factory's variables). Ask whether the person accepts it with that
  mitigation, so the override of that review finding is agreed before the
  setup merge request opens.
- the Kiro API key for CI (`KIRO_API_KEY`, go-live step 3), which only the
  owner (a Maintainer or Owner, `go-live.md`, top) can set: ask for it in this
  message, so step 5 does not wait. Ask for a CI-only Kiro key (`go-live.md` step 3,
  "The CI-only Kiro key"): required on a private repository of a free GitHub account
  and on GitLab Free or CE, recommended everywhere else.

## 4a. The accounts, in one pass

The second exchange, after the answers of step 4 (#552). The rules of step 2 name the
triager's, the crew's and the merger's own logins (`factory.yml` `triager`, `crew`, `merger`),
so they are filled in from `ee-gateway verify <binding>` after this pass, before the merge
request (#527, #690). When its answer already shows each role under its own login for this
repository and is not `stale`, skip to step 5.

1. **Read `setup.md` step 4 in full now**, the paragraph "You open the page", "One pass, one
   done" and the buttons for this forge with it, even when you read it before: never send the
   person to a screen from memory.
2. **Is the repository connected on this gateway?** Read `ee-gateway export`: connected when it
   prints a binding whose `project` is this repository. Connected, or once it is: name the chat's
   repository with that binding (`SKILL.md`, "Name this chat's repository").
3. **Give the page as a link and every button in one message**, as `setup.md` step 4 says, a
   link with no host (`SKILL.md`, "Links to the factory's screens"): not connected,
   `[Connect a repository](/apps/issue-radar-ee#/connect)` (with what to type there) and then
   the buttons of the block it shows; connected,
   `[the accounts of <owner>/<name>](/apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>)`
   and the buttons of its lines. The person works down the block and writes "done" once; then
   read everything at once and name only what is not done.

Check: `ee-gateway verify <binding>`, the binding's last **Check access** on the repository
page (the binding's **Verify**), shows each role under its own login, none of them the person's
but `operator`, no problem, and not `stale`. Until it does, ask the person to press
**Check access** and write "done", read it again, and do not go on to step 5.

## 5. Open the merge request

Before you open it, do `go-live.md` steps 1 (the CI read token only), 2 and 3:
the CI read token, the labels and the CI variables. The merge request's own
pipeline runs `factory-tier` and both reviews, which need `KIRO_API_KEY` and,
on GitLab, `FACTORY_READ_TOKEN` (GitHub has none: the job's `GITHUB_TOKEN`);
without them it is red.

On GitHub the secret goes into the environment `factory` with **no branch rule yet**
(`go-live.md` step 3, "the branch rule of `factory`", item 1): this pull request's reviews
run on `pull_request`, which the rule refuses. The rule is set after it merges (step 6).

On GitHub the pull request's author must be the repository's owner or a member
of its organization. Until the default branch has the factory,
the factory's jobs run the pull request's own `.kcfactory/`, and they do that only
for an author GitHub reports as `OWNER` or `MEMBER`, because the review jobs
hold `KIRO_API_KEY`; for anyone else, a GitHub App included, every factory job
fails and says so. This chat acts as the person ("Who the chat acts as", above), so a pull
request you open has the person as its author. GitHub checks who opened the pull request,
not who pushed, so every commit on that branch runs its `.kcfactory/` with the key under the
person's name: that is why you open it only after the person's yes (below). A member whose
membership of the organization is private can be reported as `CONTRIBUTOR` and is refused
too; the failed job names the value it saw. The repository's owner opens the pull request
then (this chat, signed in as the owner), or the member makes the membership public.

On a branch `factory/setup-<date>`, titled "Set up the Carrier factory" (this title, never one you
compose; #551). On GitLab, push it and open the merge request yourself, as
the person ("Who the chat acts as", above), and give them its address. On GitHub, push it as
the person, then show in the chat, in one message: the compare link
(`https://github.com/<owner>/<repo>/compare/<default>...factory/setup-<date>`), what the branch
adds in a few lines, and the question "Open the pull request? Its jobs run this branch's
`.kcfactory/` with your Kiro key." On the person's yes, open it yourself as the person, with the
description you wrote (`gh pr create --base <default> --head <the branch> --title
"Set up the Carrier factory" --body-file <file>`), and give its link. Their part of this step is that one yes and,
later, the merge: never ask them to open it, press a button on the compare page or copy the
description, and never merge it yourself. Without a yes, open nothing and say what waits. The
crew's token and the Apps' keys live on the gateway and are not for setup.
Commit as the person who opens the merge request,
`git -c user.name="<name>" -c user.email="<email>" commit`, and check
`git log -1 --format='%an <%ae>'` before you push (#11). The branch holds:

- On GitHub, with the answer nothing to "What merges alone": `CODEOWNERS` (in `.github/`), whose
  `*` line names only people in `humans`, for EE's forge gate (`go-live.md` step 4). It comes in
  this pull request, never in one of its own (#552). When the repository has one, add the line
  at its top and keep its own lines.
- `.kcfactory/REMOVED.md` deleted, when the repository has one: the factory was removed from it
  before (`remove.md`), and the file says "delete this file in the setup merge request".
- `factory.yml` at the root.
- `.kcfactory/`, the installed copy: run `python3 tools/upgrade.py <the checkout>`
  in the package (a release or a stand build: it refuses a package with no
  `TAG`), after `python3 merger/bundle.py --check` passes there, and before you
  add any other file under `.kcfactory/` (it refuses a `.kcfactory/` with
  uncommitted or untracked files). Do not copy the files by hand. It copies
  everything in the package's `factory/` (with `schema.md` and
  `factory.example.yml`, which other files link to) and `review/` (as
  `.kcfactory/review/`), without `__pycache__` or other caches and without
  `mirror.py` (an onboarding tool that stays in the package), and the merger's
  one-file build `merger/factory-merger.py` as `.kcfactory/factory-merger.py`:
  with Issue Radar EE the merger runs from there (`merger/README.md`). Journal
  files of the onboarding already in `.kcfactory/` go into `.kcfactory/journal/`
  (`git mv`, staged). It also writes `.kcfactory/PACKAGE`, the package's commit,
  its tag and the sha256 of each file: commit it with the files and never edit
  it, a later upgrade reads it to keep the repository's own changes
  (`go-live.md`, "Upgrading the package"). A repository the factory
  was removed from has `.kcfactory/REMOVED.md`: delete it in this merge request. Run the factory's
  scripts in the checkout with `PYTHONDONTWRITEBYTECODE=1`, and add
  `__pycache__/` to the repository's ignore file in this merge request when it
  is not there: committed bytecode is a binary in the reviews' diff. Plus
  `.kcfactory/review-calibration.md` from the template, its trust boundaries
  filled from the architecture overview.
- CI: GitLab gets one `include: { local: .kcfactory/ci.gitlab.yml }` line in its
  `.gitlab-ci.yml` (create the file if it has none) and the include file from
  `templates/ci.gitlab.yml`, with `stage:` set to a stage the pipeline defines
  (the template says `test`; a pipeline with `check`, `build`, `e2e` has
  none); GitHub gets `.github/workflows/factory.yml` from
  `templates/github-workflow-factory.yml`. The repository's own jobs stay as
  they are. Fill `{{model_a}}` and `{{model_b}}` with `review.models` in its order (`model_a` is
  the first: its job runs first, and `model_b`'s waits for it, #612), and
  `{{model_a_slug}}` and `{{model_b_slug}}` with each model's slug: lower
  case, every run of other characters one `-`, no `-` at either end
  (`claude-opus-5.5` gives `claude-opus-5-5`, the merger's `ai-review-<slug>`).
  Replace every token, also in the header comment, which holds the same
  tokens; `grep -n '{{model' <file>` then prints nothing. On GitHub the job
  keys (`ai-review-a`, `review-comment-b`) stay as they are: only the `name:`
  lines carry the slug, and the merger reads those names (#11).
- `AGENTS.md`: the section from `templates/agents-factory-section.md` between
  its markers, added to the existing file. When the repository has no `AGENTS.md`, create
  one with the commands Assess proved (install, build, test, check) and the factory section,
  and nothing else; the area table comes with the docs merge request (#186). On GitHub write it in GitHub's words
  (`SKILL.md`, "The forge's words"): every term of that table that appears in the
  section, such as "pull request" and `#12` where the template says "merge request"
  and `!12`; code, file names, keys, commands and label names stay.
  The section adds about 250 to 260 lines (count the template's lines between its
  `<!-- factory:start -->` and `<!-- factory:end -->` markers). Count the entry point's lines after it and
  judge S1 again ("a few hundred lines at most"). Write the new result in the
  readiness report's S1 row in this merge request. When S1 no longer passes,
  move other text out of the entry point into area docs, not the section (#11).
- With Issue Radar EE: `.kcfactory/triage-prompt.md`, filled from
  `templates/triage-prompt.md`, and `.kcfactory/design-prompt.md`, a copy of
  `templates/design-prompt.md`. EE reads both only from the default branch
  (`go-live.md` steps 7 and 7b), so without them in this merge request each
  needs a small merge request of its own later (#12).
- The merge request template, `templates/merge-request.md`, as this forge's own
  (`.gitlab/merge_request_templates/Default.md`, `.github/pull_request_template.md`);
  the other forge's file does not count. It carries the headings of `factory/schema.md`,
  "How an issue and a merge request are written". When the repository already has one,
  put the six headings at its top and keep its own lines below them. It asks for the
  closing line in a comment, `<!-- One issue per change: Fixes #<issue number> on
  its own line -->`, never as a literal `Fixes #<n>` line: the forge pre-fills the
  template into every new one, and a line left as it is closes nothing.
- The repository's own linters and formatters must skip `.kcfactory/`: add it to
  the ignore list of each one whose scope includes `.kcfactory/` (ESLint,
  Prettier, markdownlint, ruff; a linter that reads only `src/` needs
  nothing). Type checkers count too: mypy and pyright read the factory's
  Python when they walk the whole tree (`exclude`), and `tsc` when its
  `tsconfig.json` `include` covers `.kcfactory/` (#11). Scope means the directories it walks, not only the file types it
  reads today: `eslint .` walks `.kcfactory/`, so ignore it there too, since a
  later Markdown or YAML plugin would lint the prompts. When pre-commit drives the linters, its top-level `exclude:
  ^\.kcfactory/` covers them all; still add `.kcfactory/` to a tool that also runs
  outside pre-commit. The factory adds these files outside `.kcfactory/` too: `factory.yml`, the
  section in `AGENTS.md`, its CI file (the `include:` line in `.gitlab-ci.yml`, or
  `.github/workflows/factory.yml`) and the merge request template
  (`.gitlab/merge_request_templates/Default.md` or `.github/pull_request_template.md`). A
  linter or formatter that walks YAML or Markdown (ESLint with a YAML or Markdown plugin,
  Prettier, markdownlint, yamllint) skips each of them it would otherwise change (#186). A Markdown formatter rewrites the review prompts'
  `__PLACEHOLDERS__` and breaks the review job.

The body starts with the answer to "What merges alone" (step 4), in the person's words, and
what it set: each tier's `automerge` and the default branch's rule. Then it says what each
file is for, which tiers are on and why, and what the next level needs. It carries the full
tier texts, as `factory.yml` holds them, in a folded section of the body, or links to
`factory.yml` in its own diff; never a path on the gateway's disk, which a person reviewing
on the code host cannot open (#691). Its first pipeline uses this merge request's own copies,
because the default branch has none yet; it changes gate paths, so a person
approves it. It closes no issue, so `factory-tier` runs it as the highest tier:
expected. With `scope: {mode: own}` it is out of scope and every factory job
skips: put `scope.label` on it (on the live repository, ask the person to). On
GitLab Free, state the credential risk the person accepted in step 4 and its
mitigation in the body. The reviews may still raise it: plan its `owner-decision`
override from the start.

**Its reviews read the vendored package.** The diff holds all of `.kcfactory/`,
so the AI reviews review the factory's own code. A real finding there is a bug
in the package: fix it in the merge request's own `.kcfactory/`, with a test, and push.
That copy is the one to fix (#747). The release copy you ran `tools/upgrade.py` from (the
factory home's `apps/issue-radar-ee/data/package`, or carrier's bundle folder) is a release:
never edit a file of it or its `SHA256SUMS`. `tools/upgrade.py` refuses a release copy that
differs from another copy of the same release (the same commit and tag) on this machine. Say the fix in the merge
request so it reaches the package's own repository as an issue. Spend at most three review
rounds this way (each one costs credits on both models; wait for it as "Waiting" in `SKILL.md`
says), and do not ask the person how to go on inside them. Tell the person of each blocking
round as soon as it ends, without being asked: its findings in a sentence each, what you fix,
and that you push it. Never stay silent while a round is blocked. After that,
hand the merge request to the person with every open finding and the override
class you propose for each (`/factory override ai-review <full head sha>
<class>: <reason>`), including the Free-tier credential finding agreed in
step 4. A real security, crash or data-loss finding in the package is fixed
even past the third round; the cap counts only the other rounds.

Two kinds of finding look alike here, and only one may be released by an override (#691):

- **The Free-tier credential finding:** on GitLab Free or CE, or a private repository on
  GitHub Free, a CI or workflow file that a branch changes can read the Kiro key
  (`go-live.md` step 3). It is a limit of the plan, not of the package. An override may
  release it, and only with the person's written acceptance from step 4.
- **Code a merge request controls that runs in the factory's own keyed job:** a file,
  requirement, script or setting the merge request's diff can change and that the
  factory's job with the Kiro key installs, imports or runs. It is a bug in the package,
  whatever the plan: fix it in the package with a test, as above, even past the third
  round. Never propose an override for it, and never call it the Free-tier limit.

One override per review job (`model=<model>`) clears all of that job's
findings at that head: name each finding in the reason. When the findings fit
different classes, use `owner-decision`, the one a person owns for all of them.

The merger does not run yet when the setup merge request is ready, so whoever
merges it checks its rules by hand: each red review job has a person's
override for the current head, and a person in `humans` approved after the head
was pushed. On GitHub with one person in `humans`, who opened it, no approval is
possible: that person merges it through the ruleset's bypass once every other rule
holds, and the body says so (step 4's `humans` question, #2). On the GitHub Free form of
"What merges alone" (a private repository whose plan has no rulesets) there is no bypass
and no rule to hold: that person merges it with the merge button once the by-hand check
above holds, and the body says that nothing on GitHub checked it. On an onboarding
mirror the agent then merges it (the plan's yes); on a live repository the owner does, a
Maintainer or Owner of the repository (`go-live.md`, top), who need not be the person in
`humans` who approved it.

## 6. After the owner merges it

Read `go-live.md` and follow it: the remaining identities (labels, CI
variables and the CI read token are done in step 5), on GitHub the branch rule of
the environment `factory` and the setup check's `key_env_ok` (step 3, items 3 and 4),
branch protection, the merger, a review smoke test, the triager, then the crew, then
one T1 issue end to end. With the person that is the last two exchanges: one yes to one plan, and the
end-to-end run (`go-live.md`, "Five exchanges").

Backlog: `onboard.md` "Backlog" takes the issues and contributor merge requests opened before the factory once it runs in full mode.

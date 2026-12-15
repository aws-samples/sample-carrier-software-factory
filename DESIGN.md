# Design decisions

Decisions about the factory, each with its reason. Newest last. A decision
changes only by a new entry that says which one it replaces.

## 2026-10-29

- **Our own merger, as a Kiro Crew script cron.** Not the forge's native
  auto-merge. We control every rule: required checks per tier, gate-path
  approvals, rebase one branch at a time, an explanation comment per refusal,
  closing issues on merges into feature branches. The forge's branch
  protection is still turned on as a backstop, so that only the merger's token
  and people can merge into the default branch.
- **The merger reads its rules from `factory.yml` on the default branch.** The
  cron message holds only the forge address, the project and the secret name.
  One source of truth, and a rule changes only through a merge request.
- **GitLab and GitHub are both supported, as equals.** Covered: GitLab.com,
  GitLab self-managed, GitHub.com, GitHub Enterprise Server and Cloud. The
  merger's rules are shared; each forge has an adapter behind one small
  interface (read a merge request and its checks, read issue events, merge at
  a SHA, rebase, comment). Another forge later is another adapter. The same
  scenarios run against both adapters on recorded API responses.
- **Our CI jobs live in the forge's CI** (GitLab CI, GitHub Actions). A
  repository's other CI (Jenkins, CircleCI, Buildkite) is not touched; the
  merger reads its statuses through the forge API like any other check.
- **The AI review runs on two models from different families.** If the
  customer's Kiro plan lacks one, configure says so and asks; it does not
  quietly drop to one.
- **No CI is a readiness gap.** The factory does not start (F8 fails).
  Remediate may propose a minimal CI as an agent item; the person decides,
  because the runner and the secrets are theirs.
- **Tier texts come from the repository.** The agent proposes three examples
  per tier from recently closed issues and their merge requests (merged
  merge requests when there are few issues), plus the borderline cases with
  its call on each. The person confirms or corrects; the examples go into
  `factory.yml`.
- **No confirmation, no factory.** Any configure question that running cannot
  answer (tier texts, who counts as a person, gate paths, the review models)
  blocks: the agent asks, ends its turn and waits. It opens no merge request
  and starts no crew until it has the answers. A weaker default would be a
  decision made for the person without telling them.
- **A behaviour change that is written down nowhere blocks the merge.**
  The review blocks a change to what the product does (`product-shape`) until
  the area's doc, an approved design or a person's comment states the new
  behaviour; the author clears it by writing the doc line in the same merge
  request. The tier is the triager's call: the review does not block to move a
  change to a higher tier or to ask for a design. Before, it did, and of 267
  blocking review runs on this repository 197 carried this anchor, most of
  them cleared only by a person's override.
- **Doc freshness is a deterministic required check**, not an AI judgement:
  links, unreachable docs, phantom specs, stale line citations, phantom code,
  with a baseline for debt found at assessment. The AI review only advises on
  a stale doc.
- **A person can clear an AI review block** with a SHA-scoped override
  comment; the merger accepts it from `humans` only, and the reason goes into
  the repository's review calibration file through a merge request.
- **T3 turns on at Start level contracts.** Below it there are no area
  contracts for a design to rest on or for the review to check a step against.
- **T3 runs on feature branches**, as in the workshop. The design and its step
  list are one merge request into `feature/<name>` that a person approves
  (`docs/designs/**`, or the repository's own design folder, is a gate path).
  Step merge requests go into the feature branch under the usual rules, and
  the review reads the design from that branch. The feature reaches the
  default branch only through a person. The merger keeps the feature branch
  rebased on the default branch one at a time and hands a conflict to a
  person instead of resolving it.
- **GitHub Actions jobs follow the same rules as GitLab CI.** Workflow files
  are gate paths and the jobs read their scripts and prompt from the target
  branch; no `pull_request_target`. The tier job passes the required checks
  through job outputs and a review the tier does not need is skipped by `if:`.
  The merger checks a required check by its workflow file and app, not by name
  alone, because a merge request can add a job with the same name. The crew
  and the merger are GitHub Apps, so each has its own identity and only the
  merger's app bypasses the default branch ruleset.
- **One review calibration file per repository**, `factory/review-calibration.md`,
  a gate path read from the base branch: the system's real trust boundaries,
  and "do not report" rules, each with its reason and the case it came from.
  A person's override clears one block; the crew then proposes a rule, and it
  lands only when a person approves that merge request. Diagnose flags rules
  whose code is gone.
- **Two rounds, then a person.** If one review lens blocks the same place two
  rounds in a row, the crew stops fixing and labels the issue `crew: needs human`.
- **Configure vendors the factory into the repository.** `factory.yml`,
  `factory/` (scripts, docs-check with its baseline, the review prompt modules,
  the calibration file) and the CI entry are copies in the repository, read
  from the base branch. An upgrade is a merge request that diagnose proposes
  when the copy is behind the package. `AGENTS.md` gets a factory section
  between markers; upgrades replace only that section.
- **The area map lives in two places, checked against each other.** The
  `AGENTS.md` table written by repo-readiness stays; `factory.yml` `areas:` is
  the machine copy; the factory's docs job fails when they differ.

## 2026-10-29, found while building the code

- **Feature-branch rules can only tighten.** `humans`, `forge`, `designs` and
  the tier list always come from the default branch; a feature branch's own
  `factory.yml` may add checks, gate paths and screenshot globs, or turn
  automerge off. Otherwise a crew-pushed feature branch could add itself to
  `humans`. Replaces the workshop's "rules from the target branch".
- **The merger takes a ready token.** A GitHub App installation token needs
  RS256 signing (not in the standard library) and expires in an hour, so the
  App is minted outside the merger, or a fine-grained token that may bypass
  the ruleset is used. Amends "the crew and the merger are GitHub Apps".
- **No rebase on GitHub.** `update-branch` merges the base into the branch,
  and GitHub reports `behind` only when the ruleset requires up-to-date
  branches. The merger keeps a feature branch current only while its
  feature-to-default merge request is open; rebasing a feature branch under
  open step merge requests would rewrite their history. Amends "keeps the
  feature branch rebased".
- **GitLab approvals carry no SHA.** Configure turns on "remove approvals when
  a commit is added" where the edition allows; otherwise an approval survives
  a later push.

## 2026-10-30, found in the linkding run

- **A feature branch going into the default branch is reviewed with its own design.** Both
  AI reviews blocked `feature/statistics` into the default branch as "a new page with no
  design on the target branch": the design was merged into the feature branch through a merge
  request a person approved, and reaches the default branch only with this one. The review now
  reads the designs folder from the source branch as the forge holds it (`origin/<source>`,
  never the head commit; `inputs.txt` and the prompt say when the head is not the branch tip)
  and presents it, as untrusted data, as the feature design approved into that branch. Rule 6
  and the first-principles lens count it as the recorded decision for what it covers;
  anything beyond it is still a finding. Fork merge requests get no source design. Amends "the
  review reads the design from that branch".
- **A sync from the default branch into a feature branch needs no new gate-path approval.**
  The merger refused a merge request of the default branch into a feature branch as touching
  gate paths, although each of those changes was already approved on the default branch. Into
  a feature branch the merger now counts a gate path only when its content at the head differs
  from the default branch's (blob ids through the forge API, `Forge.blob_id`). A file missing
  on either side, an unreadable file and a fork merge request keep the strict rule: a
  deletion and a head the forge cannot read look the same.

## 2026-10-31, adopted from the Kiro Crew review lanes

- **A review round converges on the rulings already made.** `review/prepare.py` reads the merge
  request's comments and writes `ledger.md`: `/factory override ai-review` lines and the crew's
  disposition comments (`<!-- factory-disposition head=<sha> -->` with `- **fixed**` /
  `- **rebutted**` lines and `> ` rationale), only from people in `humans` and the merge
  request's author, newest first, 12 lines per record and 6000 bytes in all, fenced as
  untrusted. The prompt module `25-convergence.md` (Kiro Crew's ROUND CONVERGENCE) drops a
  candidate a ruling covers. Two limits Kiro Crew does not need, because there the dispositions
  come from repository writers: a ruling by the crew never covers a security, crash, data-loss,
  corruption or guard-removal candidate, and a `fixed` record covers only a defect that is gone
  at the head. A deferral never covers a security, data-loss or corruption defect. Comments
  that cannot be read leave the ledger empty and the review runs: it then re-raises more,
  never less, so it does not fail closed as Kiro Crew's lane does.
- **The UX lens reads the screenshots blind first.** `review/shots.py` (run by prepare.py
  outside the confinement, with the read token) saves the images linked in the description and
  in comments by people in `humans` or the author, only from the forge itself (GitLab upload
  links through the uploads API; GitHub `user-attachments` on the forge host and, on
  github.com, `*.githubusercontent.com`), 5 MB each and, by default, 40 images at most
  (`evidence.max_pictures` in `factory.yml` sets a repository's own ceiling, #656), checked by their first
  bytes and renamed `shot-NN.<ext>` into the inputs the confined agent reads. Redirects are
  followed by hand and never carry the token. A first subagent sees only the images (Step 0 in
  `20-fan-out.md`); the `ux` lens then reconciles its report with the diff. A new user-visible
  control that no screenshot shows is BLOCK item 7, anchor `evidence-gap`, when the diff
  touches `evidence.screenshot_when`; when fewer pictures were read than attached (over the
  ceiling, a failed download, or a link not on the forge) the gap stays advisory, never
  blocking, and the comment says `Pictures: read N of M` (#656), and a diff outside
  `screenshot_when` gets no evidence rule at all. Unlike Kiro
  Crew, committed images are not taken: the checkout copy is readable anyway, and a control the
  blind reader misread stays an advisory FINDING (the closed BLOCK list gains only the missing
  control). Since #500 the pictures are read whenever a merge request has some, not only for
  the `ux` lens (on !515 neither review looked at one, because this repository runs without
  it): the `pictures` lens holds the blind read against the description, and a picture that
  contradicts it, or shows nothing the merge request is about, is BLOCK item 9, anchor
  `evidence-mismatch`, a gate a person owns like `evidence-gap`. The `ux` lens comes with a
  diff under `evidence.screenshot_when` whatever `review.lenses` lists.
- **An override names its class, and may name one model.** `/factory override ai-review <sha>
  <class>[ #N | <url>][ model=<model>]: <reason>`: `false-positive`, `not-applicable`,
  `owner-decision`, `pre-existing #N`, `deferred #N` (the issue must be open), `infra-failure
  <https job URL>`; a reason of 20-500 characters; the full head sha as before. With `model=`
  it clears only that model's job, so one override no longer clears a second model's real
  finding. The class goes into the merge report and the ledger. Replaces the classless grammar:
  an old-style override is now ignored. The crew may override its own block as
  `false-positive` only, and the merger accepts that only when it can read the review's
  blocking anchors and none is security, crash, data-loss, corruption, guard-removal, product-shape, design-one-way-door, evidence-gap or evidence-mismatch (and
  there is at least one): review.sh prints `[FACTORY-ANCHORS] <sha> <anchors>` after the
  transcript, which the merger reads as the last such line of the GitLab job log, or as a
  `factory-anchors` annotation on GitHub (the log is a storage redirect the token must not
  follow; the transcript is printed with workflow commands stopped, so the agent cannot forge
  the annotation). Kiro Crew requires `deferred` to point at a dated, labelled issue; here it
  must only be open, until deferred findings get their own audit.
- **Discovery has no precision gate.** The lens subagents no longer try to kill their own
  candidates; they return every candidate with an input, a path and an outcome, and Step 2
  (falsify) is the only place one is dropped. As in Kiro Crew: a prompt asked to discover and
  to police its own precision stops discovering. Expect a longer falsify step.
- **A blocking finding is weighed for proportion before it fails the job.** `35-adjudicate.md`
  (from Kiro Crew's block adjudication) runs only when the falsify step left a BLOCKING item: a
  fresh subagent, given only the blocking items and the checkout, rules UPHOLD or DOWNGRADE
  per item by harm prevented against the cost of the real fix, in a footer the reviewer checks
  (counts, ids, reason codes); a bad footer keeps every block. It cannot add or raise
  anything. Fenced, never sent to it: `security`, `data-loss`, `corruption` (unbounded harm, as
  in Kiro Crew) and also `product-shape`, `evidence-gap` and `evidence-mismatch`, which are gates a person owns, not
  defects whose fix can cost too much. Kiro Crew runs it on the other model family; here it is
  a subagent of the same model, so the two review jobs stay independent.
- **From the second blocked round, a block lists every site of its root cause.** prepare.py
  counts the earlier heads of the merge request on which an `ai-review-*` job failed (GitLab:
  the merge request's pipelines; GitHub: the pull request's commits and their check-runs, so a
  head rebased away is not counted), at most 20, never the current head. With one or more, it
  adds `38-push-budget.md` (Kiro Crew's push budget): each BLOCKING item gets `Sites:`, and
  `Remedy: narrow or remove the mechanism` when the same root cause was fixed twice. Kiro Crew
  starts at three blocked pushes; here from the second blocked round, so the crew's "two
  rounds, then a person" gets every site before its second and last round. A count that cannot
  be read leaves the section out. The GitHub review jobs gain `checks: read`.
- **A red default branch holds the merger.** Each tick, before any merge, the merger reads the
  default branch's latest result (GitLab: the latest finished pipeline on it that a schedule did not start, unless the
  newest finished one is a failed scheduled run, and its failed jobs that may not fail (#112); GitHub: the check-runs and statuses of its head commit). Red: it opens one
  issue labelled `factory: main red` with the failing jobs (or updates its body when they
  change), merges nothing into the default branch, and comments once per waiting merge
  request and issue. Green: it comments on the issue, closes it and resumes. Pending or
  unknown keeps an open hold. Merge requests into feature branches are not held. A failed read
  is reported and holds nothing, as before this watch. Kiro Crew's Main Red Watch only warns;
  here it also holds, because merging onto red makes every crew merge request inherit the
  red. The fix of the default branch is merged by a person, since the merger holds it too.

## 2026-10-31, onboarding an active repository

- **A busy repository is onboarded through a mirror and waves** (`skills/kirocrew-factory/onboard.md`).
  The plain configure path assumes an empty queue: on a repository with people's open work
  the triager labels the backlog, the merger merges a person's green T1, and new required jobs
  land on every open merge request at its next rebase. So readiness, configure and go-live
  run to the end on a mirror (default: a new private project next to the live one on the
  customer's forge, so nothing leaves it), real work is copied in, and the live repository
  gets the result in reviewed waves, each with a live check and a one-step way back.
- **Real work is copied, one item first.** `factory/mirror.py` copies issues and merge request
  heads (`refs/pull/<n>/head`, `refs/merge-requests/<n>/head`) into the mirror, cleaned so that
  nothing can notify a live person (`@mentions` and live references become text). A
  **replay** reverts a closed issue's human fix on the mirror and files the issue again, so
  the crew's fix can be compared with the person's. Rejected: importing the whole backlog with
  the forge's importer. It needs a token for the live forge, notifies nobody only by luck,
  and gives no control over what goes in first.
- **New checks go in advisory first, blocking later, in two waves.** A new required check on a
  busy repository blocks people's merge requests the moment they rebase; advisory shows the
  failures before anyone is blocked.
- **`scope.mode: own` limits the factory to its own stream.** Triager, crew, merger and the
  factory's CI jobs act only on issues and merge requests labelled `scope.label`, plus merge
  requests into feature branches. `full` is the earlier behaviour and the default, so
  existing factories do not change.
- **An old merge request is adopted only through the new pipeline.** A person labels it, the
  merger tells the author once and waits `scope.adopt_wait_hours` or for a reply, the branch
  is updated, and it merges by its tier's rules on that new pipeline. An old green pipeline
  never counts: it ran on an older base and without the reviews.
- **Implemented, with these choices** (`fcore.in_scope`, `fcore.is_adopted`, `merger.adoption`).
  - *Who is adopted.* A merge request into the default branch that is in scope only through
    its own `scope.label`, i.e. it closes no issue that carries the label. The crew's merge
    requests always close the labelled issue they came from, so they are never adopted; this
    needs no crew account in `factory.yml`. Rejected: "author is not the crew" (the merger
    does not know the crew's account) and "opened before the label was added" (one more label
    history read per merge request per tick, with the same answer in practice).
  - *Who may put the label on.* Only an account in `humans` (`fcore.scope_labels`: the
    latest add of `scope.label` in the merge request's or issue's label events). Anyone who
    may edit labels could otherwise put a T1 into an automatic merge. It costs one label
    history read for each labelled merge request or closed issue per tick. A label from
    anyone else is ignored and the merger says so once (marker `scope-ignored`); the crew's
    own merge requests into feature branches need no label.
  - *Steps.* One comment to the author with the marker `adopt` (not counted when the author
    posted it), at most `adopt_per_day` per UTC day, counted from those comments on open merge
    requests (an adopted merge request closed the same day stops counting; the cap is a pace);
    none while the default branch is red or the merge request is a draft or held. Then the
    wait: `adopt_wait_hours`, ended early by any reply of the author. The author's **latest**
    reply after the comment containing "not yet" (any case) stops it at any step, and a later
    reply without it resumes it. Then one refresh (marker `adopt-refresh`), in the rebase slot
    (one per tick, only while nothing runs). Then the tier's rules, where every required check
    must have started after the adoption comment; an older run is neither a pass nor a
    refusal (`STALE`), and two hours after the refresh without a newer run the merger says so
    once.
  - *Forge differences, same behaviour.* Refresh of a branch that is behind: GitLab rebase,
    GitHub update-branch (as for any merge request). Of a branch that is up to date, which
    makes no new commit: GitLab starts a new merge request pipeline on the head
    (`POST merge_requests/:iid/pipelines`); GitHub has no such call for `pull_request`
    workflows, so the merger re-runs the head's workflow runs (`POST actions/runs/:id/rerun`),
    which needs `actions: write` on its token. "Behind" is GitLab's
    `diverged_commits_count`, GitHub's compare `behind_by`. A check's start time is the GitLab
    job's `created_at`, a GitHub check-run's `started_at` or status's `created_at`. The CI
    skip: GitLab `factory-docs` and the reviews read `FACTORY_IN_SCOPE=0` from the tier
    job's dotenv and end green with a `[FACTORY-SKIPPED] <sha>` line (#99; exit 3, allowed to
    fail, a warning, before it); GitHub skips the same jobs with
    `if:` on `factory-tier`'s outputs (`in_scope`, and an empty `checks`). Either way the
    merger never takes a skip as a pass for a merge request in scope: a skipped or
    allowed-to-fail required check, and a green one whose log has that line, is a refusal on
    both forges, except a review's infra failure (exit 4, allowed to fail on GitLab since #99)
    while another review model passed (#23).
  - GitLab notes are now read oldest first (`sort=asc`): the API's default is newest first,
    which also reversed the review ledger's "newest first" order on GitLab.

## 2026-11-01, tiers by product effect

- **A tier says what a change does to the product, not how big it is** (adopted from Kiro
  Crew's own T1-T4). T1 fix: the code contradicts documented behaviour (an area doc, the user
  docs, a test, the decision file) and the fix brings it back. T2 addition: a small new
  option, value or field; no existing behaviour changes. T3 behaviour change, however small:
  a short design approved by a person. T4 new concept (a new area, a new term in the overview,
  a new public API family): a full design, drafted only when a person asks. Replaces the size
  reading of the tier texts ("small bug", "small addition", "feature" in `schema.md` and
  configure step 3). Reason: size was the wrong
  question in three runs. On click, a change to how usage text wraps was sorted as a small bug,
  but the wrapping was documented nowhere and the change altered help output people see. On
  ofetch, treating `+xml` content types as text was a small diff that changed what callers get
  back; the gpt review blocked it as a behaviour change and a person had to release it. On
  linkding, sorting the tags page by date was sorted as T2 and the review blocked it twice for
  a missing product decision. Each was small and each changed behaviour.
- **The triager quotes the line a T1 restores** (`` Spec: `file:line` "quote" `` in its comment).
  No line, no T1: undocumented behaviour is presumed intended. The review job reads the
  citation from the triage comment (only the triager's or a person's), checks that the quote is
  on that line of the target, and the `first_principles` lens and the `product-shape` rule
  block a T1 that changes more than the line requires, a T2 that changes existing behaviour,
  and a T3 or T4 beyond its approved design. Rejected: letting the review judge the tier from
  the diff alone, which is what failed above; a quote can be checked, an impression cannot.
- **Tiers only go up.** A higher tier counts from anyone, because it is only ever stricter:
  the crew moves an issue up with the evidence and continues on that tier's path. A lower one
  counts only from a person in `humans`; the triager's and the crew's are ignored
  (`fcore.issue_tier`, extending 362eba6). Before, an up-tier by an account outside `humans`
  and the triager made the issue the highest tier, so the crew's honest T1 -> T2 became T3.
  A person may ask for a new triage with `factory::for_triage` (#88); the triager's next tier
  then counts, a lower one included. Before, a tier a person took off stayed off for good: the
  triager never puts a tier back, so a change of the tier texts could not reach old issues.
  Rejected: letting the triager re-triage an issue whose tier was removed, which a crew could
  also trigger; the label counts only from a person in `humans`.
- **T4 merges like T3.** Every tier from the first `needs_start` one has a `design` (`short`
  or `full`) and must have `automerge: false`; the merger needs nothing new. A three-tier
  `factory.yml` still loads, its T3 covering both.
- **T1 merges alone only after a tier test.** At least 120 graded closed issues with a known outcome, frozen
  with the outcome hidden, a fresh triager, two separate graders; pass when at most 1 in 20 of
  the items called T1 fails (below), key noise removed. Until then T1 has `automerge:
  false`, and the merger's refusal says it would merge on a person's approval. Rejected: a
  new `automerge_requires: tier-test` key, which would make the merger read a test result it
  cannot verify; the existing switch says the same and a person flips it.
- **The tier test reports by cause, and the outlook predicts it.** On Slidev the test failed
  twice (5 of 14, then 3 of 9 T1 calls) and nobody expected it. Of the 8 failures, 2 were the
  key's fault (a mislinked fix, a duplicate), 4 were upstream fixes that did more than the
  cited contradiction while the T1 call itself was right, and only 2 were real: docs and code
  disagreed and upstream changed the docs. So the key is checked before grading, a broader
  fix counts as correct (the crew makes the narrow fix, the review blocks the rest), and only
  "truth side" and "wrong tier" fail. A docs line older than the code that contradicts it is
  a person's decision, not T1. The readiness assessment samples about 20 fixes to forecast the
  result, and production can turn T1 on after 20 approvals in a row with no tier or code
  change, counted by the digest. Rejected: grading every extra line of an upstream fix as a
  T1 failure, which measured upstream's habits, not the triager.
- **The tier test counts missed T1s, on a fresh set.** The third Slidev run, on both earlier
  sets together, failed 1 of 6 T1 calls, but called 118 of 150 items T3: of the 15 items the
  earlier runs had called T1 correctly, 3 stayed T1, and 11 of the 12 graded items the stale-docs
  rule sent to a person were regressions upstream fixed in code. A test that counts only wrong T1
  calls passes a triager that never says T1, while every ordinary bug waits for a design. So
  the grader marks every graded item "T1 by the rule" before it reads the answers, a miss is
  graded by cause, and the test passes only when the triager finds at least 70% of those
  items; the grader sees the fix and the triager does not, so 100% would punish fair caution.
  The 1-in-20 ratio needs at least 20 T1 calls to mean anything, so fewer is "not enough
  evidence" and the set grows. The one failure came from a dependency that needed a newer
  runtime than the docs promised; the product's code was unchanged and upstream raised the
  floor, so a contradiction from a dependency is a person's choice (pin, work around, change
  the docs), not T1. Both sets had been used to tune the texts, and the package's own
  stale-docs example described an item of one of them: a set that tuned the texts now counts
  only as a diagnosis, and examples are generic. Rejected: replacing the precision rule with a
  single accuracy number, which would let many correct T3 calls hide wrong T1s.
- **Stale docs are judged by the commit's intent, not by dates.** The fourth Slidev run tuned
  the T1 text on the third run's set and then failed a fresh held-out set of 117 graded issues
  (`docs/runs/2026-11-01-slidev-tier-test.md`). The date comparison had sent 9 of 10 missed
  T1s to a person, because every regression is newer than the line it broke; reading the
  subject of the commit that last changed the code cut that to 1. The wrong calls left were all
  lines that look like specs and are not (a command's description for a failure to start, an
  import in an example, a generic sentence), so the T1 text names them; and the misses came
  from narrowing cases without a T1-side counterpart, so each narrowing case now has one. A
  second grader, because fresh graders gave the same answer different causes between runs, and
  at least 120 graded items, because documented bugs were 14% of fixes and 117 items gave 17
  calls. Rejected: keeping dates as a first filter, which reproduced the over-caution it was
  meant to catch.

## 2026-11-01, one branch and a journal instead of waves

- **An active repository gets one merge request, not waves** (`skills/kirocrew-factory/onboard.md`).
  Waves pushed intermediate results of a repository-wide change into the live default branch,
  one merge request at a time, and no team merges half of such a change. Now every change is
  made on one branch, `kcfactory`, cut from the live default branch; the mirror gets each one
  as a merge request and runs it for real; when the trial passes, `kcfactory` is pushed to the
  live repository and opened as one merge request. Mirror-only changes (replay reverts, test
  values) live in `mirror-only:` commits on the mirror and never on the branch. What waves
  protected is kept: the checks arrive advisory and the factory in own mode, and turning the
  checks blocking and full mode on are later one-line merge requests. Rejected: waves, and a
  separate branch for the journal alone.
- **A journal for the whole team** in `.kcfactory/`: a front page with where the setup stands
  and one file per step, each with a plan written before the step and a result added after it,
  in the language of the repository's docs. A person reading the package's skills got lost;
  the team needs to see what is being done to its repository without reading them. It is
  committed by default; a person trying the factory alone may keep it local.

## 2026-11-08, the CI jobs' scripts from the default branch

- **The factory's CI jobs take `factory/` from the default branch, never from the target
  branch.** For a merge request into `feature/<name>` the target is a branch the crew pushes to
  without review, so scripts and prompt modules unpacked from it were code the crew controls
  judging the crew's own work. Both templates now unpack `factory/` from the default branch;
  `factory.yml` still comes from the target too, and `tier.py` and the review apply it only as a
  tightening of the default branch's, as "Feature-branch rules can only tighten" says. Only the
  merge request that adds the factory, before the default branch has it, uses its own copy.
  Amends "GitHub Actions jobs follow the same rules as GitLab CI" (scripts and prompt from the
  target branch) and "Configure vendors the factory into the repository" (read from the base
  branch) for the scripts.

## 2026-11-09, the installer installs Issue Radar EE

- **One pinned EE release.** `ee.lock` names the EE zip, its sha256, its source commit and the
  Kiro Crew version it is built for; setup, go-live, diagnose and `tools/build_bundle.py` read
  it. The zip ships inside the installer bundle; setup installs nothing that does not match it.
- **Sandbox first on a new machine, same gateway for an existing factory.** A new factory tries
  EE in EE's sandbox gateway and moves to the person's own gateway in EE's documented order
  before go-live; an existing factory upgrades in the gateway that runs it, and the open Issue
  Radar app is disabled only after EE merged one test issue.
- **EE mints GitHub App tokens.** Its `github-app` credential signs the JWT and gets a fresh
  installation token at the moment of use, for crews, the triager and the merger step. Amends
  "The merger takes a ready token" for installs with EE; the cron without EE keeps it.
- **EE's switches go off before anything is bound.** A new EE install has both the triager
  and the merger on, and EE's old GitLab sweep merges under a fixed rule as soon as a binding
  has a merger and `humans`. So `ee-config gateway triager off merger off` is the first command
  after every install, and they come on only at go-live, after any old merger cron is gone.
- **The bundle's sha256 comes on a second channel.** Everything inside the bundle, `ee.lock`
  included, can be swapped with it, so setup compares the bundle's own sha256 with a value
  from the person or the merge request before unpacking. EE's module docs travel in the
  bundle (`ee-docs/`) so the skills work offline.
- **The forge gate and T1 automerge exclude each other.** EE's backstop is a forge rule the
  merger can neither satisfy nor bypass, so with it every merge waits for a person. The person
  chooses; a personal GitHub account's private repository without Pro has no rule at all.

## 2026-11-11, security fixes from the first GitHub beta

- **The patterns the merger and the CI jobs run over a description or a comment are linear.**
  `SPEC_LINE`, `FIXES` and `OVERRIDE` take a space, a tab or a non-breaking space between the
  parts of a line, never `\s`; `IMAGE` and the review's `shots.LINK` are bounded (500 characters
  of alt text or of tag before `src`); `backlog.STEP_BRANCH` follows. A description of 65,536
  blank lines kept the merger and `factory-tier` busy for 39 s per pattern. Stricter than
  before: an override, a `Fixes` line and a citation are each one line, and an image link does
  not continue on the next line; a line may still end in CRLF. `backlog.MARK` had a nested
  repeat that did not finish on 120 characters; its pairs now need a blank between them. Not
  changed: the onboarding mirror's `_URLISH`, slow on crafted text, in a tool a person runs.
- **A short file list is no list.** GitHub lists at most 3,000 files of a pull request.
  `GitHub.changed_paths` compares the list with the pull request's own `changed_files` and
  raises `ForgeError` when the list is shorter or the count is missing, so the merger leaves the
  pull request for the next pass and never decides gate paths on a part of the change. A pull
  request over 3,000 files therefore never merges alone: the merger reports it as unreadable on
  every pass, and the backlog page lists it under "Look at it" (`diagnose.md` says what to do).
  The list also has to be the list of the head the rules judge: after a push between the two
  reads it raises, and the next pass reads again.
- **The review agent has no `code` tool.** Its tools are `read`, `grep`, `glob`, `subagent`.
  `code` can also edit files, so a diff could talk the agent into rewriting its own profile.
- **On GitHub the bootstrap copy runs only for the owner or a member.** While the default
  branch has no factory, the jobs run the pull request's own `factory/`, and the review jobs
  hold `KIRO_API_KEY`. They now do so only when `author_association` is `OWNER` or `MEMBER`;
  from anyone else every factory job fails with a message that says so. Amends "Only the merge
  request that adds the factory ... uses its own copy" for GitHub. The check is in the workflow
  file, which a pull request from a branch of the repository can itself change: the environment
  `factory` with limited deployment branches stays the boundary for the key. It also checks who
  opened the pull request, not who pushed each commit: whoever can push to that branch (the
  agent, in `configure.md` step 5) has their `factory/` run under the person's pull request,
  and `MEMBER` includes members who can only read the repository. Accepted for the one pull
  request that adds the factory, which a person approves; required reviewers on the environment
  close it.
- **The CI jobs name `refs/remotes/origin/<branch>` in full.** `origin/main` also names a tag
  `origin/main`, and git prefers the tag, so a pushed tag could stand in for the default branch
  the scripts are read from, in jobs that hold `KIRO_API_KEY` and past the bootstrap check; a
  tag `origin/<target>` could make the review diff only the last commit. Both templates and
  `review.sh` use the full ref names. The onboarding mirror clones with `--no-tags`.

## 2026-11-11, the AI review shows on the merge request

- **One comment per review model, edited in place.** `review/publish.py` posts the verdict, the
  findings by severity and, for a blocked review, the `/factory override` line; a later run
  edits the comment it finds by its first line (`<!-- factory-review <job> -->`) and its own
  author. On GitHub the whole review also goes to the job summary. These jobs decide nothing,
  so the merger does not count a failed or cancelled `review-comment-<model>` job of a
  configured review model, by its exact name (`fcore.comment_job`), like the factory's other
  jobs outside the tier. It has to: the GitHub workflow also runs when a title or description
  is edited and cancels the run in progress, and GitHub keeps that cancelled check on the head
  until the next commit. While such a job is still running the merger waits, as for any check.
  On GitHub the job's steps continue on error and on GitLab the job is allowed to fail, so a
  comment that could not be posted leaves no red check either.
- **The job that writes holds no model key and runs nothing of the merge request.** GitHub:
  `review-comment-<model>` has `pull-requests: write`, no `environment` (so no `KIRO_API_KEY`),
  and checks out only the default branch's `factory/`. GitLab: the job has its own environment
  `factory-comment` for `FACTORY_COMMENT_TOKEN` (Reporter, `api`), `GIT_STRATEGY: none`, and
  fetches `factory/` from the default branch. Before the default branch has `publish.py` they
  post nothing; the bootstrap copy is never used here.
- **The review is data.** It quotes the diff, so an author can shape it. The verdict in the
  comment is the review job's exit code, which `review.sh` records with the commit in
  `.review/<model>/result`, on its skips too, after it removed any `.review/` the merge request
  committed. No result, one for another commit or a skip publishes nothing, and PASS is said
  only when the forge itself reports the review job as succeeded, so a planted folder cannot
  say it. A run whose commit is no longer the head publishes nothing. Every string from
  the review is one inline code span on a line the script starts, so it cannot be a heading, a
  link, a mention, an image (the screenshot rule reads comments), a GitLab quick action or an
  override. The one exception (#86, 2026-11-18) is a blocking finding's `explain`, two to four
  plain sentences for the person who decides: it is one paragraph after `> `, with `<`, `>` and
  backticks replaced by look-alikes, Markdown characters escaped, and mentions and addresses
  broken by a code mark (`publish.plain`), so it cannot become any of these either. The
  override lines are ready to paste, one per class, and end in `: ` with no reason; a reason
  needs 20 characters, so the comment is never an override itself, whoever its author is. When
  the other model's comment blocks the same head, the comment also gives one line without
  `model=` that releases both.
- **Branches are fetched by their full refspec** (`+refs/heads/X:refs/remotes/origin/X`), in
  both templates' unpack script, in `review.sh`, and in the comment jobs (`refs/heads/X` for the
  GitLab fetch and the GitHub checkout). Asked for `main`, git fetches a tag `main` when one
  exists and leaves the branch ref as it was; in a shallow checkout the ref is then absent,
  which reads as "no factory yet" and takes the bootstrap path, on GitLab without any author
  check. From the security review of the #52 change, fixed here because these are the same
  templates. The backlog triage prompt does the same for its checkout (`fetch --no-tags` of the
  full refspec, `checkout --detach refs/remotes/origin/<default branch>`): it runs
  `factory/backlog.py` from that checkout with the triager's token, and a tag
  `origin/<default branch>` was taken in the branch's place. The pull-request backlog prompt
  runs the same script from the same checkout and had no checkout step of its own; it has the
  same one now.
- **A placeholder is no reason.** An override whose reason is one `<...>` and nothing else
  (the hint's `<reason>` left as it was, at any length) is ignored by the merger.
- **The artifact holds `.review/` on GitHub too.** `upload-artifact` leaves hidden folders out
  unless `include-hidden-files: true`. The artifact is larger now; Factory Costs skips an
  archive over 5 MB, as it already does on GitLab.
- **What it does not stop.** A merge request from a branch of the repository runs the CI file
  it carries, so it can take the comment job's token (GitHub: give itself `pull-requests:
  write`; GitLab Free: declare `factory-comment`) and write a comment that looks like the
  review's. The comment informs; the checks decide, and the merger reads only the checks.
- shortcut: when a review fails before it writes anything, the comment of an earlier commit
  stays as it is (it names its commit). Upgrade when people read a stale comment as current.

## 2026-11-17, the factory gateway

From the life-cycle design (`docs/designs/factory-lifecycle.md`, decision 7 and operation A),
the owner's decision of 2026-11-15.

- **The factory always runs in a gateway of its own.** The own gateway's agent makes it with
  `install.sh factory` (its own home, port and core venv at the version in `ee.lock`, the
  installer's tools of the same bundle, Factory Costs, a login service, the triager and merger
  off before the first start), signs the person in with `install.sh factory signin`, which opens
  the link and prints nothing (`--print`, on a server, only in the person's own terminal), and the
  person goes on there. One factory gateway serves every repository; several can run on one
  machine, each with its own home and port. Keys are typed by the person on pages the agent opens
  with the operating system, never through a chat or Kiro Crew's `browser` tool, and are checked
  by effect. Replaces 2026-11-09, "Sandbox first on a new machine, same gateway for an existing
  factory": the sandbox stays a trial, nothing moves into the own gateway any more, and a factory
  an older installer put there moves into a factory gateway (`skills/kirocrew-factory/setup.md`,
  step 3).
- **A move carries the merger's and the triager's `file` credentials.** The owner's decision
  of 2026-11-17 on !91: starting a factory gateway from a known gateway (operation A) is a move,
  done with `ee-config export --with-secrets` as it is, so every `file` credential goes along;
  only `--include-human-credentials` is never used. The agent first asks whether the known
  gateway keeps serving the same bindings and stops before any export if it does: that is a
  second gateway (operation C), which gets neither token, and the switch that leaves them out
  belongs to C's design (#93). Replaces the second limit of operation A in
  `docs/designs/factory-lifecycle.md` ("a merger or triager credential of kind `file` is left
  out of the bundle").

## 2026-11-17, a throttled review (#23, the owner's decision)

- **A throttled review runs again in its job, then ends as an infra failure.** When kiro-cli
  fails and the last line of its stream or stderr says the service throttled the request,
  `review.sh` runs the agent again after 60 s and 180 s (while the first try started less than
  10 minutes ago), redacting every try and keeping all their credits in one usage record.
  Still throttled: exit 4, anchors `infra`, so GitLab's one automatic retry applies. The two
  models ran at the same time until #612 (2026-12-02), which runs them in the order of
  `review.models`: the second after the first, and no model on a head the first blocked. Since 2026-11-20 "The model you've selected is
  temporarily unavailable" counts the same: gpt-5.6-sol was down for about 45 minutes, every
  gpt review ended as a plain failure, and nothing merged although claude passed.
- **One passing review covers an infra failure of the other.** The merger merges when a review
  job ended as an infra failure (a lens did not run, a lens read nothing, the service
  throttled it, or the review ran out of time with no parsed finding, and nothing was found)
  while another review model's job passed on the same
  head; the merge note names it. A review that blocks still blocks. When no review passed,
  nothing merges. The model service's throttling is outside the factory, and the work must not
  stop on it. #615 (2026-12-02) extends this to a review that runs out of time (kiro-cli exit
  124): a time-out with a parsed, empty finding list is the same infra failure, while a time-out
  whose transcript did not parse fails closed, since it may hide a finding the kill cut off.

## 2026-11-17, a skipped job is not a warning (#99)

- **A factory job that skips itself ends green on GitLab.** `factory-docs`, the AI reviews and
  the replay jobs print `[FACTORY-SKIPPED] <head> <why>` and exit `FACTORY_SKIP_EXIT` (0 in this
  repository's CI and the template; 3 elsewhere). A review's result file still says `3`, so no
  comment is posted. The merger reads a green factory job's log when everything else would
  merge, and a skip line for the head is a refusal ("run a new pipeline"), never the check.
- **The replay jobs exist only where a merge request can be T5:** a change to T5's paths or
  AGENTS.md, or the label `tier::5` on the merge request. Elsewhere they are not created at all.
  A T5 by an issue label alone gets no replay: the merger refuses it as "required check did not
  run", and the label on the merge request brings the jobs.
- shortcut: GitLab cannot show a job grey ("skipped") from inside the job; only `rules` can
  leave a job out, and scope and tier are known only after `factory-tier` runs. Upgrade to a
  child pipeline from `factory-tier` when the green skips confuse people.

## 2026-11-19, a check that does not run is not created (#134, the owner's decision)

- **The shortcut above is paid off on GitLab, for this repository's own pipeline.** A green job
  that did nothing looked like a pass, on the merge request and in the list of merge requests.
  `factory-plan` now decides before any check starts which of `.gitlab/checks.yml` a merge
  request needs (zones, test selections), and the `checks` trigger job runs a child pipeline
  with only those. `factory-replay-plan` does the same for `.gitlab/replay.yml` after
  `factory-tier`, so the replay parts lose their tier skip; a part with nothing to replay (no
  triage text, no review prompt changed) is not created.
- **The merger reads the plan.** On GitLab the jobs of the head pipeline's child pipelines count
  as its own, and a check that `plan/plan.json` of the head says was not needed counts as passed;
  never `factory-docs`, a review or `factory-replay`, which must run. Without `factory-plan` the
  merger reads checks as before, so an installed factory is unchanged.
- **Trust:** the plan is the merge request's CI code, as the old in-job skips were; the merger's
  own code and the reviews come from the default branch, and the default branch's push runs
  every check.
- shortcut: the factory's own jobs (`factory-docs`, the reviews) still skip green with
  `[FACTORY-SKIPPED]` outside the factory's scope, and the template (`templates/ci.gitlab.yml`)
  has no plan. A trigger job whose child holds nothing shows one `no-check-needed` job, because
  `rules` cannot read a tier.


## 2026-11-21, the installed copy in `.kcfactory/`

From the life-cycle design (`docs/designs/factory-lifecycle.md`, operation 3 and steps 9 and 10),
the owner's decisions of 2026-11-14, 2026-11-15 and 2026-11-21 (#74).

- **The installed copy lives in `.kcfactory/`, gated.** `factory/` collides with this package's
  sources and with any target's own folder of that name. Configure installs into `.kcfactory/`
  with `tools/upgrade.py`, and `gate_paths` lists `.kcfactory/**`. A copy still in `factory/`
  moves with the next upgrade: one merge request, then "Use the factory's merger", then one small
  merge request that drops `factory/factory-merger.py` and `factory/**`
  (`skills/kirocrew-factory/go-live.md`, "The move from `factory/`"). Amends 2026-10-29,
  "Configure vendors the factory into the repository": into `.kcfactory/`.
- **The CI jobs take the installed copy from the default branch: a gated `.kcfactory/` first,
  then `factory/`.** `.kcfactory/` counts only where the default branch's `gate_paths` holds
  `.kcfactory/**` or `**`, read with a YAML parser and no factory code. One folder per run, never
  a mix. Amends 2026-11-08, "The factory's CI jobs take `factory/` from the default branch".
- **The calibration file moves with the copy**: `.kcfactory/review-calibration.md` by default.
  Amends 2026-10-29, "One review calibration file per repository".
- **The journal is `.kcfactory/journal/`.** A person trying the factory alone may keep it local
  through `.git/info/exclude`; with the installed copy in `.kcfactory/` that line must name only
  the journal, or it hides the gate scripts. Amends 2026-11-01, the journal in `.kcfactory/`.
- **One upgrade command for every layout.** `tools/upgrade.py` decides what the repository has
  and whether the move may run now (the radar reads both layouts, every other factory gateway was
  checked, the default branch is green), and builds only from a tagged release or a stand build
  (`TAG`, `PACKAGE` with a `tag` line).
- **Steps 9 and 10 land as one change.** The tool that installs into `.kcfactory/` and the texts
  that say where the copy is cannot be on `beta/v0.2` one without the other (the owner, 2026-11-21,
  on #74).

## 2026-11-21, a new project

From the life-cycle design (`docs/designs/factory-lifecycle.md`, operation 1, "Rules for a project
with no history", and step 13; #78). A new project comes to configure from the start with its
skeleton and no history (`skills/kirocrew-factory/configure.md`, "A project with no history").

- **A new project's tier texts have no examples.** The package's generic texts, with where the
  project documents behaviour filled in, and `examples: []` on every tier: there are no closed
  issues to take them from. Amends 2026-10-29, "Tier texts come from the repository", for new
  projects.
- **A new project's CI comes with its skeleton.** The start writes it, and the person approves it
  on the skeleton's merge request. Amends 2026-10-29, "No CI is a readiness gap", for new
  projects: the person still decides, on that merge request.

## 2026-11-24, one kind of factory home (#382, the owner's decision)

- **The sandbox install is gone; a sandbox home is converted once.** `install.sh factory` is the
  one way to install a factory gateway, each with a core of its own. A home the sandbox install
  made is converted once by `install.sh factory convert --home <home>`, which keeps its data, its
  port, its profile, its `PATH` and its start at login. When the factory install cannot finish, it
  puts the home's files back as they were, its apps included, and starts nothing; the home stays stopped, with its
  login job as it was (the owner's steer on !396, 2026-11-25). Only the start at login of a home not converted yet still
  runs (`install.sh sandbox run`) (`apps/issue-radar-ee/INSTALL.md`, "A home installed as a
  sandbox"). Replaces 2026-11-17, "The factory always runs in a gateway of its own", in the words
  "the sandbox stays a trial".
- **During a conversion the home's files are trusted, because the person converts their own home,
  once.** A crew that still runs in a sandbox home before the person converts it is not an
  attacker that `factory convert` and `check --home` defend against: its `sandbox.port`, its
  `sandbox.pid` and the files checked for links before the stop are read as they are (decided
  2026-11-25 on !396: it is a one-time operation).

## 2026-11-28, a comment per review round (#505)

- **Every round is a new comment; the earlier ones are folded, word for word.** This replaces
  "one comment per review model, edited in place" (2026-11-11). A person reads what each round
  said; the newest is open and first. `review/publish.py` folds the model's earlier comments
  under their marker and heading, and posts nothing when the newest comment already gives this
  head and verdict. The comment opens with the verdict, what the change does and the findings;
  how the review ran and the override lines are folded. The rest of the 2026-11-11 entry holds.
- **The review's `summary` is the second plain-text field.** Besides a blocking finding's
  `explain` (#86), the line `**What it changes:** ` carries the review's `summary` as one
  paragraph through `publish.plain`, with the same escapes; an older review without it shows its
  `change` as an inline code span. Everything else from the review stays in code spans.
- **On GitLab the merger reruns a comment job a retried review left behind.** GitLab does not
  rerun a finished `review-comment-<model>` job when a person retries its review job (!518), so
  the merger retries it once when the review job is newer. It decides nothing.

## 2026-11-29, the person chooses what merges alone (#534, the owner's decision)

Decided 2026-11-29: a careful start is advice; it is the person's choice, never a
default reached by pressing 'next'. Found on a walk of Configure on a GitHub repository: the
factory merged nothing by itself, and neither layer that decided it had been put to the person
as a question.

- **Setup asks one question, and nothing is preselected.** Configure (step 4, "What merges
  alone"), Start (its opening message) and Onboard (step 1) ask, before any file is written:
  "What does the factory merge by itself, once the checks and both reviews pass?" The answers
  are nothing, fixes (T1), and fixes and small additions (T1 and T2). Each says its price: what
  waits for the person's approval, and what can reach the default branch without the person
  reading it. The setup does not go on without an answer.
- **The tier test and the 20 clean approvals stay as advice.** The chat's advice, written under
  the question and never as a chosen answer: start with nothing, and turn T1 on after a passing
  tier test or after 20 T1 merge requests in a row a person approved unchanged. The tier test
  still runs and the digest still counts. Amends 2026-11-01, "T1 merges alone only after a tier
  test": T1 merges alone when the person answered so, tier test or not.
- **A new project takes the answer too.** Amends 2026-11-21, "a new project", in its rule
  "every tier `automerge: false`" (`skills/kirocrew-factory/configure.md`, "A project with no
  history"): `automerge` comes from the answer. With no history the tier test cannot run, so the
  advice is nothing.
- **Both layers come from the one answer, in the same setup.** `automerge` of each tier in
  `factory.yml`, and the default branch's rule on the code host: with nothing, EE's forge gate
  (the approval rule); otherwise a merge request required and no approval required, and the
  merger's own check is then the only gate against a crew that rewrites the gateway. Amends 2026-11-09,
  "The forge gate and T1 automerge exclude each other", where go-live recommended the gate while
  every tier is off: the gate still excludes merging alone, and the answer chooses between them.
- **T3 and up stay off.** A tier with a design has `automerge: false`, as `factory/schema.md`
  already requires; the question offers no answer above T2.
- **The setup merge request starts with the answer**, in the person's words.

Rejected: "nothing" as the answer a setup reaches when the person says nothing, which is the
default the owner rules out.

## 2026-11-29, own scope by default (#535, the owner's decision)

- **Setup writes own scope, and the first crew stays inside it.** Decided 2026-11-29: the
  default is own scope, because a tracker holds more than work for the factory; the full mode
  stays in the product for the person who chooses it; the first crew takes `factory` with T1
  or T2. Configure and Start write `scope: {mode: own, label: factory}` and make the label;
  the question list says "The factory takes: only issues you label `factory`", with full mode
  as the other answer. Go-live gives the first crew `factory` with `tier::1`, or `factory`
  with `tier::2`; T3 and T4 are added by the person. Amends 2026-11-21, "a new project", in
  configure's rule "**Scope** (step 2): `full`".
- **The gateway keeps a crew's scope inside `factory.yml`'s.** A crew scope that can take an
  issue `factory.yml` leaves out is refused when it is saved, with the missing label named;
  one that already exists is not changed, and the Crews page and Verify show the problem. A
  crew whose scope was "`factory` or `tier::2`" had taken an issue with only `tier::2`, and
  the reviews and the merger skipped its merge request (#512).

## 2026-11-29, setup in five exchanges (#552, the owner's decision)

Decided 2026-11-29: shorten the path so the person does more in one go; the person, not the
chat, merges the setup pull request. Found on a walk of Configure on a GitHub repository: from
the merged readiness pull requests to the first pull request the factory merged took 4 hours,
39 messages from the person and five pull requests merged by hand.

- **Five exchanges.** Configure, and Start after its skeleton, ask the person five times: one
  question list before anything is written (who approves, what merges alone, what the factory
  takes, which files only a person changes, the two review models); one browser pass over the
  repository's setup block with one "done"; one merge request with everything, `CODEOWNERS`
  included on GitHub when the answer needs it, which the person merges; one yes to one plan of
  the gateway; one end-to-end run (in a start, the first design's step issues: a start's chat
  opens no issue). An exchange is added only for what the person asks or for a
  failure, and the chat says so (`skills/kirocrew-factory/configure.md`, "The five exchanges").
- **One yes for go-live.** The door's `propose apply <file> merging <binding>` applies one file
  that carries `humans`, the merger step, the Triage crew, the first crew with its scope and
  the gateway's switches, then turns the repository's "Merging after approval" on, from one yes
  (`apps/issue-radar-ee/docs/modules/agent-operations.md`, "The yes"). The branch rule, the
  person's own, is covered by the same yes: the chat names it beside the plan, and after the yes
  sets it as the person, reads it back, and only then runs, because the run unpauses the crew
  (the owner's review of !594: yes, rule, run). Amends #461's plan of
  the switches as go-live's own exchange: that plan stays for a switch changed later.
- **The chat opens the end-to-end issue.** It opens it under the person's sign-in, after it
  said in the chat what it is for, and reports each step with its time; it is the triager's test
  too, so the triager step files no test issue of its own. Amends #465, "No issue under the
  person's name", for this one issue; the design chat's test issue stays the person's.

Rejected: one exchange per switch and per button, which is what the walk took.

## 2026-11-30

- **Merging and triage are decided per repository** (#568, the owner's acceptance on the issue).
  A repository is merged or triaged on a gateway only when its row there has an account of its
  own and its "Merges here" or "Triages here" is on; the merger and the triager never fall back
  to automation's account. There is no gateway-wide triager or merger switch and no "runs on
  another gateway" mark. A repository starts with both off, so a fresh install needs no first
  command; go-live turns them on, after any old merger cron is gone. An added gateway's bundle
  carries no merger and no triager and brings every repository with both off; a move's bundle
  carries each repository's switches as they were. The upgrade moves the old switches onto each
  repository once, keeping what each gateway did. Replaces 2026-11-09, "EE's switches go off
  before anything is bound", and amends "One yes for go-live": the one plan turns the
  repository's merging and triage on (`merging <binding> triage <binding>`), not the gateway's
  switches.

Rejected: keeping a gateway-wide switch beside the repository's own, because the two could
disagree and each surface read a different one.

## 2026-12-12, the review jobs run on pull_request_target (#712, the owner's issue)

- **The keyed jobs run from the trusted copy of the workflow.** On GitHub the two review jobs
  and their comment jobs, which hold the Kiro key, run on `pull_request_target`, from the default
  branch's copy of `.github/workflows/factory.yml` (GitHub runs that event from it for every pull
  request), and run no file of the pull request
  (`docs/designs/workflow-key.md`). The other jobs run on `pull_request`. The merger and review
  reuse read the reviews from the `pull_request_target` run while that copy has the trigger;
  without it (the setup pull request, the first upgrade) from the `pull_request` run. Replaces
  the "no `pull_request_target`" part of 2026-10-29, "GitHub Actions jobs follow the same rules
  as GitLab CI". GitLab is unchanged (#724).

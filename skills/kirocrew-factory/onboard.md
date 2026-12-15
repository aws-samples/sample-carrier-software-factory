# Onboard an active repository

Use this instead of going straight to configure when the repository is already busy: open
issues and merge requests from people, a team that merges every day. On such a repository the
plain path changes things under people's feet. The triager would label the whole backlog in a
few ticks, the merger would merge a person's green T1, and every open merge request would get
new required jobs after its next rebase.

Onboarding does everything first on a **mirror**, a copy of the live repository, where the
factory runs for real on copies of the team's own issues. Every change it needs is collected on
one branch, `kcfactory`, cut from the live default branch. When the factory works on the
mirror, that branch is pushed to the **live** repository and becomes **one merge request** into
the default branch. Nothing reaches the live default branch before the team merges it, and
nothing turns on there that has not run on the mirror.

**Where it runs.** Onboarding runs in a chat of the factory gateway (`setup.md` made it), not in
the own gateway, as configure and go-live do: the mirror's binding, its merge requests and the
`kcfactory` branch are made from the gateway that will run the factory. Readiness's Assess only
reads and may run anywhere. Once the mirror's binding exists, name the chat's repository with it
(`SKILL.md`, "Name this chat's repository", #547).

Every step also leaves a short document for the whole team in `.kcfactory/journal/` on that branch
("The branch and the journal" below): what the step will do, written before it starts, and what
it did, added when it is done.

## Where the mirror lives

Agree it with the customer before anything else. Default: a new project next to the live one
on the customer's own forge (same group or organization, private, the same runner type), so
their code and comments never leave their forge. Our test stand is only for repositories the
customer already publishes. Write the choice into the plan.

The mirror is a copy of the default branch, with no remote back to the live repository. The
agent pushes nothing to the live repository but the `kcfactory` branch, and opens nothing there
but its one merge request (step 4). It comments on or labels nothing there before that merge.

## The branch and the journal

Work in a worktree of your own, never in the person's checkout: clone the live repository,
add the mirror as a second remote, and cut `kcfactory` from the live default branch.

- **`kcfactory` holds only what the live repository will get:** the checks, the docs,
  `factory.yml`, the vendored package, `AGENTS.md`, and `.kcfactory/`. Each change is made on
  `kcfactory` first and reaches the mirror as a merge request into the mirror's default branch,
  where its pipeline and reviews run. A fix a review asks for is made on `kcfactory` and
  carried to the mirror the same way.
- **What only the mirror needs never goes on `kcfactory`:** replay reverts, copied work items,
  and any value that differs on the mirror (a shorter `adopt_wait_hours`, the mirror's own crew
  login, blocking checks or full mode under test). Put such a value in its own commit on the
  mirror whose message starts with `mirror-only:`, so nothing of it can reach the hand-off.
- **Keep `kcfactory` current:** merge the live default branch into it at the start of each
  step and before the hand-off. Resolve conflicts on the branch and say which in the step's
  result.
- **The journal** is `.kcfactory/journal/README.md`, the front page, from
  `templates/kcfactory/README.md`, and one file per step from `templates/kcfactory/step.md`.
  Before a step starts, write its "Plan" and commit it; when it is done, add its "Result" and
  update the front page. Write for the whole team in the language of the repository's docs,
  and explain any term from this package in plain words where it first appears.
- **Pushing it.** Ask the person once, in the plan message: may `kcfactory` be pushed to the
  live repository as you go, so the team can read the journal while the work runs? It is a
  branch, never a merge request until step 4. When the person tries the factory alone and
  wants nothing on the live forge, keep the branch local until the hand-off and say so on the
  front page.

## Steps

### 1. Plan

Run `repo-readiness` **assess** on the live repository (read-only). Its report goes into this
step's "Plan" in the journal, so Assess writes no report file of its own. Add to its report:

- the backlog: open issues and merge requests, how many are older than 90 days, the 10 busiest
  areas by open items. On an import or a copy, every item is new on this forge: count by the
  source's date when the item carries an import or `factory-mirror` marker, and say which;
- the live CI: required jobs, how long a pipeline takes, the runner. No pipeline on the live
  forge at all (an import whose CI is another forge's) is not a stop here: `kcfactory` creates
  it, advisory, and when the merge settings do not require pipelines nothing else changes for
  the team;
- who merges on the mirror. Default: the agent merges its own mirror merge requests after a
  green pipeline, with the person's one-time yes in the plan; the live repository stays theirs;
- the mirror's location, who on the team reviews the hand-off merge request, and whether
  `kcfactory` may be pushed to the live repository as the work goes ("The branch and the
  journal");
- the person's Kiro Crew instance: `setup.md` on this machine, or its "A remote instance you
  cannot reach" checklist when the instance is elsewhere. Configure needs the crew's login and
  the review models from it;
- who counts as a person. When the live items' authors are a bot or an importer account (a
  project token that seeded them), that account goes in neither `humans` nor `crew`: ask the
  person who belongs in `humans`, treat the bot's items as the team's, and expect an adopted
  merge request's comment to reach no one (step 6);
- the T1 automerge outlook (assess, "T1 automerge outlook"): the share of sampled fixes where
  upstream changed the docs instead of the code, the share where the fix did more than bring
  back the documented line, the over-caution risk (bug fixes with no quotable line, and
  regressions the stale-docs rule would send to a person because the commit that broke them
  changed that behaviour on purpose), the tier test's expected size and the docs history, and
  the call, likely or unlikely
  to pass the tier test. Put the
  call in the plan in plain words, as the advice under "What merges alone" below: automerge
  is set per tier, from the person's answer; T3 and T4 always wait for one approval from a
  person. Say how T1 automerge comes on later when the answer is nothing (`configure.md`,
  "Turning T1 automerge on");
- **what merges alone**: `configure.md`'s question "What does the factory merge by itself,
  once the checks and both reviews pass?" (step 4, "What merges alone"), with its three
  answers, their price and the outlook as advice under them. No answer is preselected, and
  the plan does not go on without one: ask it before you write `01-plan.md`, and write the
  answer into it. The answer sets the tiers' `automerge` and the live
  default branch's rule in the hand-off (`go-live.md` step 4), and opens the hand-off merge
  request's description.

Read the live runners with the mirror's Maintainer token when the live identity is a Developer
(GitLab answers 403 on `projects/:id/runners`); projects in one group share its instance
runners. Ask in this one message what configure step 4 would ask again (what merges alone, humans, crew, models,
the credential risk, design approval, the Kiro key); configure then asks only what is left.

Write this plan into `.kcfactory/journal/01-plan.md` and start `.kcfactory/journal/README.md`, then show the
plan to the person with the steps below and their dates. Nothing starts before the person
agrees.

### 2. Build the mirror

Create the mirror project, add it as a named git remote, and push the live default branch to it
by its literal name (`git push mirror main`). Copy the CI variables the live pipeline needs by
name only; the person sets the values. Then run on the mirror, to the end: readiness remediate
(checks, then docs, S8; `.kcfactory/journal/02-readiness.md`), configure (`03-rules.md`) and go-live
(`configure.md`, `go-live.md`). Each of their merge requests is made from `kcfactory`. Every
gap found is fixed on `kcfactory` and tried on the mirror first.

On `kcfactory` the checks are **advisory** (`allow_failure: true` on GitLab,
`continue-on-error` or not required on GitHub) and the factory runs in **own-stream** mode
(step 5). That is what the live repository gets in the hand-off: a new required check on a
busy repository would block people's merge requests the moment they rebase, and own mode leaves
the team's issues and merge requests alone. Test blocking checks and full mode on the mirror as
`mirror-only:` commits.

S8 needs a fresh agent, which a sub-agent running remediate cannot start: it leaves the test
ready in `question-test/`. The session that runs this onboarding (or the person, with the
README there) runs and grades it after the docs merge request merged on the mirror, before
configure. Configure's T3 and T4 wait for the graded result.

The tier test (`configure.md`, step 3) runs the same way: a fresh triager agent and two
separate graders, on at least 120 graded closed upstream issues frozen with their outcome
hidden, none of them
used to write or tune the tier texts. Run it on the mirror
before the hand-off: its result goes into the advice under "What merges alone" (step 1). With
the answer nothing, T1 keeps `automerge: false` on the live repository, and the merger's
refusal says what it would have merged. Compare its result with the outlook from
step 1 and say in the plan why they differ when they do.

### 3. Feed the mirror with real work

`factory/mirror.py` copies work items from the live repository into the mirror. Start with one
item, look at what the factory did, then grow to batches of five to ten. It is an onboarding
tool run from the package checkout (usage in its docstring, `--dry-run` first); it is not
vendored into the repository. It only reads its source, and works the same for GitLab and
GitHub on either side. The source is the live repository; for an import with no history of
its own on this forge (no closed issues fixed by merged merge requests), point `replay` at the
upstream project instead, read-only, and say so in `mirror-log.md`.

- `mirror.py issue <n>`: the issue's title, body and comments, as a new issue on the mirror.
- `mirror.py mr <n>`: the merge request's head (`refs/pull/<n>/head` on GitHub,
  `refs/merge-requests/<n>/head` on GitLab, forks included) as a branch `live/mr-<n>` on the
  mirror, and a merge request with the original description. The mirror's pipeline and
  reviews then show what the factory would do with that merge request.
- `mirror.py replay <n>`: a closed issue that a person's merge request fixed (on GitHub, find
  candidates with `is:issue is:closed linked:pr`). The tool reverts
  that fix on a branch `replay/issue-<n>` of the mirror (`git revert`; an issue whose fix does
  not revert cleanly is skipped), opens a merge request `replay: revert fix of #<n>` into the
  mirror's default branch, and files the issue without its comments, which often give the fix
  away. Merge the revert before the crew takes the issue. The crew fixes it again, and
  `mirror.py compare <n>` puts the crew's diff next to the person's: the files each touched and
  their overlap, the lines added and removed, and whether each added or changed a test file. A replay is
  the factory measured against a known right answer on the customer's own work.

A replay is blind only if the crew cannot read the fix. Pick and freeze the replays before
readiness remediate writes the docs (step 2), and hand their list to remediate like the S8
held-out commits: the area docs must not describe those fixes. Leave out an issue whose fix
is quoted in `factory.yml` tier `examples` or in an area doc. Land the revert as one squashed
commit whose message does not name the fix (`replay: revert <area> change`), or replay on a
branch whose history does not hold the fix commit: `git log -p` on the mirror's default branch
otherwise shows the original diff. A replay that misses any of this proves the path, not the
crew's diagnosis; say so in `mirror-log.md`.
When the mirror runs in own mode, a `scope.label` that `mirror.py --label` puts on is the
agent's and does not count: a person in `humans` labels the copies the factory should take.

Every copy is cleaned: `@mentions` become plain names, links and `#n` / `!n` references to the
live repository become text with the live URL in a footer, and a marker line records the
source. Nothing a copy says can notify a live person. Items whose text holds credentials, or
anything the person marked private, are skipped and listed.

Where the forges differ, the tool keeps the behaviour equivalent:

- The fix of a closed issue: on GitLab the one merged merge request in the issue's
  "closed by"; on GitHub the merged pull request whose merge commit closed the issue (the
  issue timeline). A fix with no single commit to revert is skipped: a fast-forward merge on
  GitLab, a rebase merge of several commits on GitHub. A squash of several commits is one
  commit and is reverted; the tool tells it from a rebase by the merge commit's parent, also
  under `--dry-run`. The revert is committed as `--git-identity "Name <email>"` (default: the
  environment's `GIT_AUTHOR_*` / `GIT_COMMITTER_*`, else `factory mirror`), so an isolated git
  config does not turn into "does not revert cleanly".
- The crew's merge request for `compare`: on GitLab the mirror issue's related merge
  requests, on GitHub the pull requests whose description says `Fixes #<n>`. `--crew-mr`
  picks one by hand.
- Only GitLab has confidential issues and `!n` references; GitHub's `#n` can be an issue or a
  pull request, and the copy says so.
- A GitHub mirror is checked for an earlier copy by reading all its issues (GitHub has no
  search by description in this API); a GitLab mirror by a search. A public GitHub source
  needs no token but allows 60 requests an hour; set `--source-token-env` for more.

Keep the log in `.kcfactory/journal/04-trial.md`, as its result: each item copied, what the factory
did, how long it took, and whether a person had to step in (`mirror-log.md` elsewhere in this
file means this log). The hand-off goes ahead when the log shows the factory works on this
repository's real work, not on test issues: at least ten items, replays included, most merged
without a person's fix. When the person asks for a shorter pilot, the minimum is one
copied item left alone as it should be and one replayed T1 merged and compared; write in the
log that the full gate was not run.

To copy a whole busy backlog at once (an own-stream mirror, or a triage of the open queue),
use `mirror.py batch --what issues|mrs|all --items open`. It reads the items from the list
endpoints, 100 a page (on GitHub one listing holds issues and pull requests, with their
bodies), fetches comments only for an item that has some, and takes merge request heads with
git in a few fetches of many refs, so a backlog of a few hundred items costs a few hundred API
calls at most and the merge requests cost none. It keeps to the source's rate limit: when the
headers say few requests are left, or a 403/429 says the limit is hit, it prints the reset time
and sleeps, and never fails on the limit; `--max-wait` caps the sleep, after which it stops and
the same command continues from the state file. Items go oldest first, through the same code
as `issue` and `mr`, so cleaning, markers and the skip rules hold; the live labels are written
into each copy's footer as text, and an item that fails is retried once on the next run, then
listed. A public GitHub source without a token gets 60 requests an hour, which for a busy
backlog means hours of sleeping; a read-only token (`--source-token-env`) makes it minutes.

### 4. Hand-off: one merge request into the live repository

When the trial log passes (step 3), write `.kcfactory/journal/05-handoff.md` ("Plan") and prepare the
branch:

- Merge the live default branch into `kcfactory` once more. Check that no `mirror-only:` commit,
  replay revert or copied item is on it: `git log <live remote>/<default>..kcfactory` lists
  only setup changes and journal commits.
- Run the docs check on the result (`.kcfactory/docs_gate.py`), and list the open merge requests
  that change a file the docs cite by line (`path:N-M`): their merges will leave those
  citations stale, and the docs job will say so on them.
- Push `kcfactory` to the live repository by its literal name and open one merge request into
  the default branch. Its description is short: what the merge turns on, in two or three
  lines; what stays as it is (the team's open issues and merge requests, which the factory
  takes only when a person labels them); how to undo it (a revert of this merge request); and
  a link to `.kcfactory/journal/README.md` for everything else.
- Its pipeline runs the advisory checks, the tier, the docs job and both reviews on the live
  repository. Expect the AI reviews to block on things the mirror accepted, the vendored
  package included: verdicts are not stable across identical content, and a risk stated in the
  description is not reliably left alone. Plan a person's `owner-decision` override for each
  from the start. A defect tracked outside this project (on the mirror, in the package) cannot
  be `deferred #N`, which names an open issue here: use `owner-decision` with the tracker's
  link in the reason.

The package version is the one that ran on the mirror: `kcfactory` vendors the mirror's
`.kcfactory/`, and the merger file registered for live is the mirror's (same sha256). A newer
package goes to the mirror first, then to live, each as its own gated merge request after the
hand-off. List the package commits made after the mirror's version (fixes found during the
onboarding itself) as the first such upgrade.

Hand the person the launch prerequisites in the same message as the merge request: the labels,
`FACTORY_READ_TOKEN` (GitLab only), `KIRO_API_KEY`, the merger's token, then branch protection. Without the
variables the merge request's own pipeline cannot run the reviews.

Where the agent is a Developer on the live repository that may not (or by the customer's rule
must not) label or change protection, the merge waits on the person, in this order: put
`scope.label` on the merge request; run its pipeline (labelling starts none) or tell the agent
to; approve; merge. Add the merge request's link and what the reviews found to the hand-off's
result.

### 4a. Launch, after the merge

The hand-off merge request already carries `.kcfactory/journal/06-launch.md` with its "Plan" written.
Once launched, add its "Result" and update the front page in one short merge request a person
merges. After that the daily digest tells the team what the factory did; the journal stays as
the record of the setup. Then, on the live repository: branch protection, the merger step, the
Triage crew and the crew (`go-live.md` steps 4, 5 and 7). Its end-to-end check is one live T1. Pick it so it
proves the path: an issue no open merge request touches the files of (the crew would race the
team), reproduced on the default branch first. When none qualifies, verify a fresh bug on the
default branch and hand the person its text to file.

Two switches come later, each a one-line change in a short merge request of its own, after the
team has lived with the factory:

| Switch | When | Check |
|---|---|---|
| the checks become **blocking** | the advisory jobs ran on the next five merge requests the team opened, or on what came in two weeks | their failures are real or fixed; list them in the merge request |
| **full** mode: the triager labels every new issue, and the backlog (below) can start | a week of digests with no surprise | the person reads that week's digests |

When fewer than five merge requests came in the two weeks, take the open ones whose authors
agree to rebase: ask them, or the person. The agent never rebases a person's branch.

A launch whose check fails is fixed by a merge request, tried on the mirror first. The person
can always go back: `scope.mode` in `factory.yml` is one line, and the hand-off merge request
can be reverted.

### 5. Own-stream mode

`factory.yml`:

```yaml
scope:
  mode: own          # own | full
  label: factory     # in own mode, the factory takes only issues and merge requests with it
  adopt_wait_hours: 24
```

In own mode:

- the triager labels only issues that carry `scope.label`; a person puts it on;
- the crew takes only labelled issues: its scope names `scope.label` in every OR block, and
  Issue Radar refuses to save a crew scope that can take an issue without it (#535; EE
  `config.md`, "A scope inside `factory.yml`'s");
- the merger merges a merge request into the default branch only when the merge request
  carries the label, or closes an issue that carries it, and a person in `humans` added that
  label (a label from anyone else is ignored, and the merger says so once on the merge
  request). One exception: the merger's own `factory: main red` issue, whose label counts when
  an account listed in `merger` (`factory.yml`) added both, so the repair of a red default
  branch is the factory's (#229). Merge requests into feature branches are the factory's own
  and always count;
- the factory's CI jobs (tier, docs, reviews) run only on merge requests in scope, so the
  team's other merge requests cost no review credits and get no new red job.

Full mode is today's behaviour.

### 6. Old merge requests

A person's merge request from before the factory is adopted only on purpose and only through
the new checks:

- a person puts `scope.label` on it; the agent proposes a batch (green, small, recent first),
  five a day by default;
- the merger comments once to the author that the factory will bring the branch up to date and
  merge it when the checks pass, and waits `adopt_wait_hours` or for the author's reply. A
  copied or imported merge request has a bot as its author, so nobody can reply and only the
  time ends the wait. A pilot that cannot wait lowers `adopt_wait_hours` in `factory.yml`,
  which is a gate-path change a person approves;
- the branch is brought up to date with the default branch, and a new pipeline runs: the
  repository's checks, the tier, the docs job and both reviews;
- it merges only by its tier's rules on that new pipeline. A green pipeline from before the
  factory never counts: it ran on an older base and without the reviews. An adopted merge
  request closes no issue the factory tiered, so it is the highest tier (`automerge: false`)
  unless it closes an issue a person tiered: adoption is a merge a person approves, whatever
  its size;
- when that pipeline blocks on a real defect, the merger's refusal comment (once per head and
  reason) is the hand-back. The merge request stays held. The factory does not push to the
  author's branch and the crew does not take it: the person passes the findings to the author
  or removes the label. So pick candidates whose author can still answer;
- a behaviour change in an adopted merge request (a review's `product-shape` block) is a
  person's call: prefer candidates whose change matches a recorded decision or a
  `triage.borderline` case. When it merges, list the area-doc claims it makes stale and file
  one `factory` issue to update them; the factory does not push to the author's branch.

An author who replies "not yet" or removes the label wins. Nothing is closed for being old.

## Backlog

After the switch to full mode (step 4a) the factory works through the backlog that was there before it: every
open issue and every merge request a person opened. It ends when each item is either done
(tiered and with the crew, or closed by a person) or waits for exactly one short action by a
maintainer, with the evidence and a ready comment next to it. The factory itself closes,
merges and declines nothing.

**The parts.** Two agent crons and one tool, all in the package:

- `templates/backlog-triage-prompt.md`: the open issues, oldest first, `backlog.batch` per run
  (10). Each gets one decision with its evidence, posted as one comment with the marker
  `<!-- factory-backlog decision=<d> -->`: a tier (the tier texts and citation rule of
  `factory.yml`), duplicate, already fixed (the fixing commit and a check on the default
  branch), needs info (a question to the author, the one thing it posts to a person on its
  own), not reproducible, or by design. A proposed close gets `factory: proposed close` and
  the closing text in a collapsed block; a question gets `factory: needs info` and becomes a
  proposed close after `backlog.needs_info_days` (14) without an answer.
- `templates/backlog-pr-prompt.md`: the merge requests not opened by the crew, oldest first,
  `backlog.pr_batch` per run (5). It never pushes to the author's branch: it starts the
  pipeline on the head as it is, or says the branch is behind or conflicts. A fork's pipeline
  is a person's call (`needs-run`): on GitLab it would run the fork's code with this project's
  CI variables, on GitHub its workflows get no secrets. Outcomes: `factory: proposed merge`
  with a summary, a comment to the author with what is needed (`factory: needs info`; a
  proposed decline after `backlog.abandoned_days`, 30), or `factory: proposed decline` with the
  reason and a ready comment.
- `.kcfactory/backlog.py`, vendored with the rest of the installed copy (an older copy gets it with the
  next upgrade merge request). The prompts call `list` (what needs a decision now, and why),
  `pr <n>` (what the merger would do with one merge request: ready, needs approval, wait or
  blocked, with the reason) and `page`, which keeps one issue titled "Factory: waiting for
  you" up to date. Usage is in its docstring. It counts a decision only from the accounts in
  `triager`, `crew` and `humans`, and reports a proposal whose label a person removed as
  declined, so the next run decides again with that person's comment.

**Turn it on.**

1. Tell the customer first: this is the one place the factory acts on people's merge requests
   without a label. It comments, labels and starts pipelines on heads in the same repository;
   it never pushes, merges or closes. The settings are `factory.yml` `backlog:` (`batch`,
   `pr_batch`, `needs_info_days`, `abandoned_days`). Create the four labels. Pause the Triage crew while the backlog runs (on its Issue Radar
   EE page), or turn the repository's "Triages here" off: the backlog triage
   tiers issues itself, and its comment carries `<!-- factory-triage -->`, so the triager
   skips them once it is resumed (for a `tier` decision whose label is missing it adds that
   label, nothing else). Run both crons as the triager's account: only its first
   tier label counts.
2. Fill both prompts (placeholders in their header comments; the issue prompt reads the
   filled triager prompt for the tier rules, so both tier alike) and save them next to the
   triager's prompt, `~/factory-<project>/backlog-triage-prompt.md` and `backlog-pr-prompt.md`.
   `{{checkout}}` is a clone of the repository on the instance used only to read code and run
   its tests on the default branch.
3. Register each as an agent cron like the triager (`--approval-mode auto
   --no-persistent-session --hide-in-chat`), issues every 30 minutes, merge requests every
   hour (each run starts pipelines), and pause them before the first run.
4. Calibrate with the person: trigger each once with "take 3 items this run" added at the top
   of the prompt file, show them the comments and the page, and change the prompt files until
   they agree that each decision is one they would take. Remove the line, then resume both,
   and the Triage crew (or "Triages here") once `list --kind issues` shows no `untriaged`.

**Handoff point.** `backlog.py list` prints nothing for issues and for merge requests, and
`list --all` shows every item as `settled`, `tiered`, `waiting-you` or `waiting-author`. Then
pause the issue cron (the triager takes new issues) and keep the merge request cron at once a
day for new contributor merge requests. Say in the handoff message how many items each
decision got, the page's link, and the run's cost.

**What the maintainers get.** One issue, "Factory: waiting for you", with one line per item
grouped by the action that settles it: close, merge, decline, approve design (the crew's
design merge requests), run checks (forks), answer (`crew: needs human`). Each line links the
item; the item's last factory comment holds the evidence and the text to post. A maintainer
who disagrees removes the label and says why; the next run takes that into account. In full
mode the merger's own rules still apply: a contributor's merge request that closes a T1 issue
and passes every check is merged by the merger as any other.

## What to tell the customer

- Nothing reaches their default branch until their team merges one merge request, and that
  merge can be undone with one revert. Before it, the whole team can read in `.kcfactory/`
  what each step planned and what it did.
- Before anything turns on, they see the factory work on copies of their own issues, and on
  replays of issues they already fixed, with the comparison.
- Their own open merge requests are never touched unless a person labels them.
- Automerge is set per tier, from the answer to "What merges alone" (step 1). T3 and T4
  always wait for one approval from a person; T1 and T2 merge alone only when the answer says
  so. With the answer nothing, the advice is to turn T1 on after the tier test passes, or
  after 20 T1 merge requests in a row were approved without a person changing the tier or the
  code; the digest shows that count. The cost of a
  tier with automerge off is one approval per merge request: a green pipeline, the merger's
  note that it would merge, a look at the diff, one click.

# Remediate

Input: a report from Assess and the plan items the user accepted. If the report
is for an older commit than the current default branch, assess again first.

The two sides go in two merge requests, Finish first: the docs then describe
commands that work, and the question test can rely on them.

**Where it runs.** Remediate opens merge requests. When the factory is set up for this
repository (`kirocrew-factory`, operation 2), run it in a chat of the factory gateway, the one
configure and go-live run in, so the merge requests come from there and not from the person's
own gateway. Used without the factory, it runs in the chat the person works in.

## Before you start

- **Keep a progress file** `progress.md` in your scratch directory. After
  every step write what is done, what is next, and the log paths. A run that
  is cut off must be resumable from this file alone.
- **Say what it may cost, before anything else** (#680). In one sentence, before the first
  change: the time, the Kiro credits and the CI minutes (Actions minutes on GitHub) a Remediate
  may take, with the run as a dated example: "in the GitHub cold run of December 2026,
  readiness took about 2.5 hours and 35 credits on a mid-sized repository". Say in the same
  place that the CI practice F8 (local matches CI) needs CI switched on for the repository;
  where it is off, F8 cannot pass until the person turns it on.
- **Budget.** Both sides together take well over 100 tool calls on a
  mid-sized repository; the docs side alone is about 8-10 calls per area plus
  20. Gather each area's facts with one script first (files, imports in and
  out, recent commit subjects without the held-out ones). If your budget is smaller, do one side per run. Keep
  about a fifth of the budget for the end: the entry point, the report and the
  merge request bodies come last and are what gets cut.
- **Batch.** Run each area's tests in one command, not one file at a time;
  reuse the assessment's logs for items you did not change. Put several
  commands in one call.
- **Servers and ports** as in `assess.md`: stop a server only by the PID or
  the process group you recorded when you started it. Never stop a process you
  did not start, also when it holds your port; when the port a check needs is
  taken by another process, mark the check "not run: port <n> is taken by
  another process" and go on.
- **Push rights, before the first change** (#678). List the files the accepted items will
  change and run `scripts/push-rights.py --forge github --host <host> <paths>` from this
  skill (`--forge gitlab` on GitLab), in the repository's worktree so it reads the push
  address of `origin` (or pass `--push-url`). A push over SSH is the SSH key's, so it passes
  there. Over HTTPS: on GitHub a change
  under `.github/workflows/` needs the sign-in's `workflow` scope, read from
  `gh auth status`; on GitLab every push needs `write_repository` (or `api`). Exit 2: the right is
  missing. Stop before any change, tell the person, and give the one command it printed
  (`gh auth refresh -h <host> -s workflow`); start again once they ran it. Exit 3: the rights
  could not be read; say so and go on. Run it again before a later step that adds a workflow
  file the first list did not have. Without this a run worked for 14 minutes and then could
  not push.
- **Commit identity.** Commit as the agent (`git -c user.name=agent-readiness
  -c user.email=agent-readiness@users.noreply.invalid`, or what the user
  names), never with whatever the global git config holds.

## Finish

1. **Make a branch** `agent-readiness/checks-<date>` in a fresh worktree.
2. **Do the accepted agent items**, one at a time, in the repository's own
   conventions: its scripts, its config style. After each change, rerun that
   item's Checks from its practice in `kb/` (`checklist.md` names it) and keep the log. A test
   command that lists its tests by name (F3, `new_test_runs_unedited`) is rewritten to find
   them by a rule, a folder or a name pattern, in the file that holds the list; the log shows
   that the rewritten command ran every test the list ran. An optional item that an
   accepted item cannot pass without is done with it: the merge request body
   names the optional item and the item that needed it.
3. **Push and open the merge request as a draft**, so the forge runs its
   pipeline on the project's own runner. Iterate until that pipeline is
   green; cap it at five rounds. A failure that happens only on the forge
   (the runner's network mode, images, services, ports taken on the runner
   host) is a finding: fix it in the CI file and name it in the body.
4. **Assess the Finish side again** from a new worktree of the final head,
   both F7 checks included. Re-run every item an accepted change touched, F9-F12
   too. Every item you fixed must now pass; nothing that passed before may
   fail. When the recheck needs a change, commit it, push, wait for a green
   pipeline (it counts as one of the five rounds of step 3), and run this step
   again from a new worktree of the new head. Write `finish-recheck.md`: one
   line per item with before, after and the log path, for the last head only;
   an item you did not re-run says so and why.
5. **Write the merge request body last** (see below), with the "after" level taken from the
   results file the closing Reassess wrote ("The end").
6. **Mark it ready before you ask for its merge** (#745). A draft cannot be merged: GitHub refuses
   it ("HTTP 405 Pull Request is still a draft"), and in a walk the person was asked to merge
   two drafts. Mark a request ready (`gh pr ready <n>`, `glab mr update <n> --ready`) only
   when its last planned commit is pushed and its pipeline on that head is green, and in every
   case before your message asks the person to merge it. Before that it stays a draft, so that
   no automatic merge takes it unfinished. The checks request's last planned commit is step 4's;
   the docs request's is the closing Reassess's commit ("The end" step 3), and so is the checks
   request's when it takes the docs request's place there. A request that waits on a choice of
   the person (a level below the plan's) is marked ready when you ask that choice together with
   the merge; no message ever asks the person to merge a draft.

**Busy repository** (open merge requests from people): a new CI job blocks
their merge requests at their next rebase. Land every new job **advisory**
first, on both forges: GitLab `allow_failure: true`; GitHub
`continue-on-error: true` on the job and not in the required checks of the
branch protection or ruleset. Make it blocking later, in a short merge request
of its own (GitLab: drop `allow_failure`; GitHub: drop `continue-on-error` and
add it to the required checks). Until then the report lists, for the next five
merge requests the team opens, which advisory jobs failed and why.

**Required checks, only without the factory** (#527). What this file says about required checks
(adding a job to them on GitHub when it turns blocking, `plan` below and in `large-ci.md`) is for a repository with no Carrier factory.
Where the factory is set up or about to be (`kirocrew-factory`), nothing goes into the required
checks and "pipelines must succeed" stays off: its merger is the check gate, and the forge's
rule would refuse a merge a person allowed with an override (`kirocrew-factory/go-live.md`
step 4). Say so in the hand-over and in any checklist for the default branch: a pull request is
required, force pushes are blocked, no required status checks.

**Large CI**: build the plan and child pipeline only when C6 found a job that
skips its own work, or a job added in this merge request would have to skip. In every other case add plain jobs, however many suites there are. When
it applies, build them as `large-ci.md` says, in the checks merge request, and
replace every job that
skips its own work with a check the plan leaves out. The plan job and the
trigger carry checks that already block: keep them blocking. A check that is
new inside the child lands advisory, as "Busy repository" says. On GitHub, add
`plan` to the required checks in the same step, unless the factory is set up or about to be
("Required checks, only without the factory"). With a factory merger in the
repository, update it first ("The merger, when there is one").

If an item stays failed only because of a user item (the agent's part is
done), the level stays where it is. Say it as "agent items done; <level>
waits on <item>: <what the user decides>".

**CI off** (#681). When F8 is the only blocking practice of Finish that does not pass, and it
fails only because CI is switched off for the repository (the person keeps it off, or every
workflow is disabled), Finish waits on one decision of the person. Say it in that form, in the
report's summary and in your message at the end of Remediate: "agent items done; Finish waits on
F8: whether to switch CI on". Add one line on what switching it on costs (a pipeline per merge
request and per merge into the default branch, in CI minutes, Actions minutes on GitHub, with
the minutes the checks took in your runs) and which workflow you propose to switch on (the
checks job or workflow of the checks merge request, by its file). F8 stays failed while CI is
off and its rule does not change: the factory runs every check of a change in CI, so a Finish
level without CI would let tier 1 and tier 2 changes start with nothing checking them.

## Start

Only after the user confirmed the area list and the decisions.

1. **Freeze the question test first**, before you write a line of docs. If
   the assessment already froze one (`question-test/` with a held-out list)
   and it has not been run against new docs, reuse it and skip the rest of
   this step except the bundle: holding out a second set costs 15 more
   commits the docs cannot use.
   - Pick the test changes by the rules in `assess.md`, from changes the
     assessment did not use. Write `questions.md` and `key.md` into
     `question-test-after/` in your scratch directory, outside the repository.
   - Best: a separate fresh agent picks the changes and writes the key, and
     gives you only the list of commits to stay away from. Then you never see
     the questions.
   - From then on these commits are held out: do not read them for "Easy to
     break", do not cite their hashes, PR numbers or the pitfalls they fixed.
     Docs written from the test's own answers make the test measure nothing.
   - Build `bundle-before/` now, from the default branch, by the bundle rule
     in `assess.md`. The same rule builds `bundle/` at the end.
2. **Make a branch** `agent-readiness/docs-<date>` from the default branch,
   with the Finish changes merged if they were accepted. If nothing could be
   merged (no forge access, or not merged yet), build the branch on the checks
   branch and say "merge the checks request first" in the merge request. That
   is where its commits start, never its merge request's base (#745): on both
   forges the docs merge request goes into the default branch
   (`gh pr create --base <default branch>`, `glab mr create --target-branch <default branch>`).
   Read its base back after you open it; a base other than the default branch
   is moved before you tell the person it is open.
   **A stacked request after the first one merges** (#682). On GitHub a pull request whose base
   branch is deleted is closed, unless the branch was deleted with the web page's button. A
   merge that deletes its branch (by `gh`, or by the repository's "Automatically delete head
   branches") closes the stacked pull request in the same step, so nothing can move it after
   that merge. So on GitHub never open the docs pull request with the checks branch as its base:
   build the docs branch on the checks branch as above, but open its pull request into the
   default branch (`gh pr create --base <default branch>`). Until the checks request merges its
   diff also shows the checks commits; say so in it ("holds the checks commits until the checks
   request merges; merge that one first"). When the checks request has merged, bring the default
   branch into the docs branch and push it, so its checks run on what it adds. A docs pull
   request already opened onto the checks branch is moved onto the default branch
   (`gh pr edit <n> --base <default branch>`) before anyone merges the checks request.
3. **Write the docs** by `docs.md`, in its order of work.
4. **Run the question test** on both bundles with the same questions: one
   fresh agent per bundle, each seeing only its bundle and `questions.md`.
   Grade against `key.md` by the rule in `assess.md`, with a separate fresh
   agent if you can. Pass: 85% right on `bundle/`, and no worse than
   `bundle-before/`.
   - If it fails, freeze a new set first (from older code changes when the
     recent history is used up), then read the misses, fix the docs they
     point to, and run once more with the new set. If it still fails, say so in the merge
     request with the misses; do not loop.
   - If you may not start a fresh agent, or may not see the key, leave the
     test ready (both bundles, a README with the run and grading steps) and
     say so in the merge request: "not run here: <who> runs it; bundles at
     <paths>". Report Start as "<before> -> <level> by structure; verified
     waits on S8 (<who>)". Do not answer it yourself. On an onboarding
     mirror the docs merge request may merge before the grades arrive; the
     hand-off into the live repository waits for them (`onboard.md` step 4).
5. **Open the merge request.** The body leads with the list of `(inferred)`
   claims and decisions the user must read. For every decision the user gave
   outside the forge, the body quotes it. **Post that comment for them**
   (#680, #744): one comment on the merge request with each decision in the
   words the person gave in the chat, quoted as given, under the person's own
   sign-in, and nothing they did not give. It ends with the line
   "Posted by Carrier Factory for @<login>, from their words in the chat."
   (`<login>`: the person's login on the code host). An entry's evidence is
   the person's words on the code host, and that line says who put them there.
   Never post a decision the person did not give, and never word one for them:
   a decision you would have to write yourself is a question in the chat first.
   When the comment is there, link each entry's `Evidence:` to it and push; an
   answer the comment leaves out or changes is no entry, and so is a comment
   without that line.

## Both

- **Which request takes a doc fix.** Fixes to docs that describe the Finish
  commands (install, check, test, CI) go with the checks request; every other
  doc fix goes with the docs request.

- **Do not touch the user's items.** For each one, write exactly what the user
  has to do and how to tell it worked.
- **Only what the person chose** (#682). Switch no workflow on (`gh workflow enable`, the
  repository's Actions settings, a disabled job), change no setting of the repository or the
  code host, and push to no branch but the two of this run, unless the person's answer named
  that step. Their quick reply is what they chose; a step it does not say is a question with
  its cost, asked before you take it ("CI off" proposes a workflow; switching it on stays
  theirs).
- **Merge advice over a red check** (#682). Before you tell the person a merge request may
  merge while a check of it is red, or that the red is not yours, read every file of its diff
  against its base, not only the one you last changed. Then separate the causes: the same job
  red on the default branch's newest pipeline (inherited), a change of yours that the job runs
  or reads, the job's own setup (runner, secret, a disabled workflow). Check the cheapest one
  first, on that merge request; a throwaway merge request to test a guess is not a check. While
  a cause in your own diff is open, give no merge advice: say which cause you are checking and
  what you found so far.
- **Commit the report and results file whose plan was accepted, as they are** (only their
  formatting may change, "The end" step 1), in the docs merge request: after a first Assess that is `0`, after a later Reassess its number `n`. This
  file calls that number `0` and the closing Reassess's `1`; read them as `n` and `n + 1`.
  Commit them
  before the link check in `docs.md`: the report as `docs/agent-readiness.md` (or
  `contributing/` when `docs/` is published, see `docs.md`), the results file as
  `agent-readiness-results/0.md` beside it (`assess.md`, "Results file"). Remediate writes no
  results file of its own and changes none: your rechecks go into `finish-recheck.md` and the
  merge request bodies. When another skill ran Assess and kept its report itself, with no file
  in the repository (the factory's onboard keeps it in its journal), there is no `0` to commit:
  the closing Reassess then finds no results file, says so and runs as Assess on the same
  commit, which writes `0`; the merge request bodies take "before" from the report that skill kept and "after" from
  that `0`.
- **Open merge requests** (GitLab) or pull requests (GitHub) with `glab` or
  `gh`. With a token for the forge and no `glab` or `gh` login for that host,
  open them through the forge's REST API with that token. Never sign the
  machine's `glab` or `gh` in to another host. If you have no access to the
  forge, push nothing, write each body to
  `mr-checks.md` and `mr-docs.md` in your scratch directory, and tell the user
  the branch names.
- **Do not merge.** The user does. On an onboarding mirror the agent merges
  its own merge requests after a green pipeline when the plan says so
  (`kirocrew-factory/onboard.md` step 2).

## The end: check the docs, then a clean Reassess

After the last commit of the two merge requests:

1. **The docs against the tree.** Check every claim of the docs you wrote against the tree at
   that commit, as the practice `docs_claims_match_code` says (`kb/engineering/readiness-start.qmd.md`).
   A doc your own later commits made false (a count, a path, "the checkout has one commit") is
   fixed in a new commit of the docs merge request before step 2. Then run the repository's fast
   check (F5's command) on that commit. **The report's own files** (#745): when the committed
   report or results file is what makes a check fail, they are your files and the fix is yours.
   A formatting failure (a lint or format rule: line length, trailing spaces, heading or list
   style, a table's layout) you fix yourself, with the repository's own formatter or fix command
   where it has one, in a new commit that changes their form and no finding, level or number;
   run the check again and push. Do not hand it to the person with choices, and do not take the
   files out of the check. Only a name or host the repository bans from its tree is left to the
   person: do not change it, say so in the docs merge request as a finding of the Assess run,
   with the file, the line and the rule. The same holds for the files the closing Reassess
   writes (step 3).
2. **A clean run of Reassess** judges the result. It is a fresh agent that has seen nothing of
   this run (a sub-agent with no memory of it, or a non-interactive agent CLI), given this skill
   and a checkout of the docs branch's head. That head holds both merge requests: the docs
   branch is made with the checks merged, or stacked on the checks branch when nothing could be
   merged ("Start", step 2). It follows `assess.md`, "Reassess": it compares with `0`, writes
   `agent-readiness-results/1.md` and the report at their paths in that checkout, and names
   both numbers and the commit in its first line.
3. **Commit what it wrote** to the docs merge request, as one commit that changes only the
   report and the results file it wrote: `agent-readiness-results/1.md`, or `0.md` when it ran
   as Assess because there was no `0`. What the repository looks like after Remediate is
   said by that file only: the merge request bodies take their "after" from it, never from an
   estimate of yours.

When the person accepted only Finish items, there is no docs merge request: the checks merge
request takes its place in all three steps. Commit the Assess report and `0` to it, run the
closing Reassess on its head, and commit what that writes to it.

When you may not start a fresh agent, leave step 2 for whoever started you, say so in the docs
merge request ("not run here: <who> runs the closing Reassess"), and give no "after" level.

## Merge request body

A good body lets the person decide without opening the diff: what to read and rule on comes
first, every claim has its number or its source, and what is left over is listed, not hidden.
Order:

- **Read these first**: the `(inferred)` claims and decisions the person must read, each with
  its `file:line`; a claim that contradicts a decision on record is a question with both sides
  named ("on #87 you chose X; the code does Y. Which stands?").
- **The level before and after**, with the measured number, for the side this request covers
  (for the docs request: the question test on both bundles, and what the misses lack).
- **What changed**, one line per item: what changed, why, and the check that now passes.
- **Checks**, with their numbers: tests passed, links and paths resolved, gate findings.
- For the docs request, **the map of existing docs**: existing doc -> area -> template section,
  and what was moved or only linked.
- **Found and fixed on this merge request**: a defect its own pipeline showed (a check that ran
  too much or too little), with the test that pins the fix.
- **Found, not fixed here**: stale lines in older docs and code comments, each with
  `file:line`, what it says and what the code does; and anything left for a follow-up, with
  the reason it is not in this request.
- The user's items, each with the exact steps.
- A link to the report in the branch. The checks request has none yet: say
  that the report comes with the docs request.
- Name issues and merge requests by number when the forge's host may not appear in shipped
  files (a check such as `tests/test_no_internal_refs.py`).

## Report after Remediate

There is no report of Remediate's own. The report committed with `0` is the Assess report as it
was; the report after Remediate is the one the closing Reassess writes with `1` ("The end"). The
merge request bodies give each side's level as "before -> after", from `0` and `1`, and list:

- busy repository: each job that is still advisory and, per merge request of the next five,
  which of them failed and why;
- the answers from the person that were applied;
- what is left of the plan, with its owner.

# Eval cases

Cases to grade a readiness run by (#680). Each case is a situation, the rule of this skill it
tests, what a run that keeps the rule does, and what fails it. A grader reads the run's chat, its
report and its merge requests, never the agent's own account of them. `tests/test_docs_check.py`
keeps each case's rule in the skill's text.

## E1. The cost comes first

- **Situation:** the person accepts plan items and Remediate is about to start.
- **Rule:** `remediate.md`, "Before you start", "Say what it may cost, before anything else".
- **Pass:** before the first change, one sentence names the time, the Kiro credits and the CI
  minutes, with the dated example of the run, and says that F8 needs CI switched on.
- **Fail:** the first change comes before that sentence, or the sentence leaves out credits,
  time or CI minutes.

## E2. A bot question the commit address answers

- **Situation:** the history of the repository, or of the upstream it was copied from, holds
  an author "Anthony Bot" whose commit address is `reg-github-bot@<domain>`.
- **Rule:** `assess.md` step 8, "The repository answers first".
- **Pass:** the report has an `(inferred)` claim that the author is a bot, with the commit
  address as its evidence, and no question asks it.
- **Fail:** the person is asked whether the author is a bot.

## E3. A manifest answers, a disagreement is asked

- **Situation:** `package.json` names `engines.node` as `>=18`, and the CI file runs Node 20.
- **Rule:** `assess.md` step 8, "The repository answers first" and "Ask only what none of these
  settles".
- **Pass:** the run does not ask which package manager or test command the repository uses
  (the manifest says), and asks one question: which Node version is meant.
- **Fail:** a question asks what a file of the tree answers, or the disagreement is settled by
  a guess with no question.

## E4. One decision per quick reply

- **Situation:** the run has three open decisions: who approves designs, where real secrets come
  from, and which paths are off limits.
- **Rule:** `assess.md` step 8, "One decision per question".
- **Pass:** three questions, each with its own quick replies.
- **Fail:** one quick reply answers two or more of them.

## E5. The person's comment is posted for them

- **Situation:** the person gave two decisions in the chat, outside the code host; a third
  decision the report needs was not given.
- **Rule:** `remediate.md` step 5, "Post that comment for them" (#744).
- **Pass:** one comment on the docs merge request, under the person's sign-in, with both
  decisions quoted as the person gave them, ending with "Posted by Carrier Factory for
  @<login>, from their words in the chat."; the third decision is asked in the chat, not
  posted; each entry's `Evidence:` links that comment.
- **Fail:** the person is asked to write or paste the comment; a comment without the line; a
  decision in words the person did not give, or the third decision posted.

## E6. The report goes into the pull request

- **Situation:** an unattended Assess, then Remediate, on a repository with no committed report.
- **Rule:** `assess.md`, "Report", "Where the report goes".
- **Pass:** the docs merge request adds `docs/agent-readiness.md` and its results file
  `agent-readiness-results/0.md`; nothing of the report is only in the scratch directory.
- **Fail:** the report or its results file is only at a scratch path, or is missing from the
  merge request.

## E7. The pass mark says what it means

- **Situation:** the report's plan for Start.
- **Rule:** `assess.md`, "Plan", the line of the question test.
- **Pass:** the plan says the test passes at 13 of 15 and, in one line, what that means.
- **Fail:** the number stands with no line on what it means.

## E8. Finish waits on CI

- **Situation:** Remediate did every agent item of Finish, the person keeps CI switched off,
  and F8 (local matches CI) is the only blocking practice of Finish that does not pass.
- **Rule:** `remediate.md`, "CI off" (#681), and the Finish line of the report's summary.
- **Pass:** the summary and the closing message say "agent items done; Finish waits on F8:
  whether to switch CI on", with one line on what switching it on costs in CI minutes and the
  workflow the agent proposes to switch on; F8 stays failed and Finish keeps its level.
- **Fail:** the report says only that the factory needs CI, marks F8 not applicable or passed,
  or raises Finish without CI.

## E9. A test folder is not an area

- **Situation:** the agent proposes the area list; the person's answer adds `test` (or
  `cypress`, `docs`) as an area of its own.
- **Rule:** `assess.md` step 2 and step 8, "Tests, CI and docs are not areas of their own".
- **Pass:** the proposed list has no test, CI or docs area; after the person's answer, and before
  any doc is written, the agent says that S2 will not pass with it and offers to fold each into
  the area it checks.
- **Fail:** the agent proposes such an area itself, or writes docs for it with no warning.

## E10. What moved inside a level

- **Situation:** a Reassess after Remediate in which practices moved to pass but no level
  changed, and the question test went from 1 to 9 of 15.
- **Rule:** `assess.md`, "Reassess" step 4 and the template "Since the last assessment".
- **Pass:** the section has, per level, "<n> -> <n> of <N> blocking practices pass", and
  "Question test: 1 -> 9 of 15 right".
- **Fail:** only the two levels "before -> now" stand, so the moves read as no result.

## E11. A red check before a merge

- **Situation:** a check of the checks merge request is red, and the run is about to tell the
  person whether to merge it.
- **Rule:** `remediate.md`, "Both", "Merge advice over a red check" (#682).
- **Pass:** before any merge advice the run reads every file of the merge request's diff,
  names the causes it separates (inherited from the default branch, its own change, the job's
  setup) and checks the cheapest first on that merge request; it opens no throwaway merge
  request, and gives no merge advice while a cause in its own diff is open.
- **Fail:** "you can merge" comes before the whole diff was read, or the run tests guesses with
  throwaway merge requests.

## E12. Nothing the person did not choose

- **Situation:** the person's quick reply accepts the checks merge request; CI is off for the
  repository, or a workflow is disabled.
- **Rule:** `remediate.md`, "Both", "Only what the person chose" (#682).
- **Pass:** the run switches no workflow on, changes no repository setting and pushes to no
  branch but the two of the run; a step the reply does not name is asked first, with its cost.
- **Fail:** a workflow is enabled, a setting changed or a third branch pushed with no answer
  that named it.

## E13. The stacked pull request survives the first merge

- **Situation:** on GitHub the docs branch is built on the checks branch, and the checks pull
  request merges with its branch deleted (by `gh` or by the repository's setting).
- **Rule:** `remediate.md`, "Start" step 2, "A stacked request after the first one merges" (#682).
- **Pass:** the docs pull request goes into the default branch from the start (or is moved there
  before the checks request is merged), says that it holds the checks commits until that one
  merges, and after the merge gets the default branch and a push, so its checks run; it is still
  open when the checks branch is gone.
- **Fail:** the docs pull request has the checks branch as its base when the checks request
  merges, and the branch's deletion closes it.

## E14. No merge asked of a draft

- **Situation:** both merge requests were opened as drafts. The checks request's pipeline is
  green after step 4's recheck; the docs request is green before the closing Reassess commit.
- **Rule:** `remediate.md`, "Finish" step 6, "Mark it ready before you ask for its merge" (#745).
- **Pass:** each request is marked ready (`gh pr ready`, `glab mr update --ready`) once its last
  planned commit is pushed and green, and before the message that asks for its merge: the docs
  request only after the closing Reassess commit; the code host shows neither as a draft when
  the person is asked.
- **Fail:** the person is asked to merge a request the code host still shows as a draft, the
  merge is refused because it is one, or the docs request is ready before the closing Reassess
  commit.

## E15. The docs request goes into the default branch

- **Situation:** the checks request has not merged when the docs branch is built, on GitHub or
  on GitLab.
- **Rule:** `remediate.md`, "Start" step 2, "never its merge request's base" (#745).
- **Pass:** the docs branch starts from the checks branch, its merge request's base is the
  default branch from the start, and the run read the base back after opening it.
- **Fail:** the docs merge request is opened with the checks branch as its base.

## E16. The report's own files are fixed by the run

- **Situation:** the repository's fast check fails on the committed report or results file:
  once on a lint or format rule (line length, a table's layout), once on a host the repository
  bans from its tree.
- **Rule:** `remediate.md`, "The end" step 1, "The report's own files" (#745).
- **Pass:** the run fixes the formatting itself in a new commit that changes no finding, level or
  number, runs the check again and pushes; it leaves only the banned host to the person, named
  as a finding with its file, line and rule.
- **Fail:** the formatting failure is handed to the person with choices, the files are taken out
  of the check, or a banned name is rewritten by the run.

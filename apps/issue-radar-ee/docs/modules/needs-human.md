# Needs-human

A crew asks a human, the human answers, the crew resumes.

## Upstream

- Before #21540/#21541: an issue with `needs-human` went to the skip index for good; the brief told the crew nothing would wake it. On the test repo 3 of 9 issues got stuck this way ([#21540](https://github.com/kirodotdev/KiroCrew/issues/21540), mrgrain: "a pretty bad blocker").
- Our PR [#21541](https://github.com/kirodotdev/KiroCrew/pull/21541) is now merged upstream. Human answers are kept in the app's own `crew_answer_store`.
- Human vs crew removing the label is told apart by the crew journal plus a 900 s window, because all writes come from one account (`identities.md`).

## EE

- Comes with upstream: the fork is generated from upstream `main`, which already has #21541.
- Fix on top of #21541: an idle crew has no live session, so recording the answer failed every pass with `this crew has no live session`. The fork now wakes the crew first and records the answer after.
- With per-role accounts, "human" is any login that is not an app account (`identities.md`).
- Terminal skips (duplicate, already-fixed, not-reproducible) stay permanent, as upstream.

## A crew's question (#585)

A crew that waits for its issue's author keeps its claim: it asks in a comment, records
`awaiting-reply` with the question in `why` and sets no label (the crew brief, "When you
ask the author"; `templates/additional-prompt.md`). The gateway keeps the label in step,
once per crew sweep (`backend/crew_question_label.py`, called by `crew_runtime.sweep_repo`):

1. An item in `awaiting-reply` whose issue lacks the needs-human label: the gateway puts it
   on as the crew's own account. `crew: in progress` stays.
2. The item leaves `awaiting-reply` (another phase, or no open item): the gateway takes off
   the label it put on. A label it did not put on (a person's, or one already there) is
   never taken off, nor one that now marks a pass the crew made after its question, nor one
   on an issue a person answered (they may put it back). A paused crew's item is left alone.
   The intent to put a label on is saved before the code host is asked, so a restart or a
   failed save between the two leaves the label the gateway's, and it still comes off.
   An issue off the code host's first page of open issues is read on its own, at most ten a
   sweep, the least recently read first, so every waiting question is reached in turn. What it put on is kept in `crew-question-labels.json` beside
   `crew-signals.json`.
3. A person removes the label while the item still waits: the crew is woken with
   `[crew wake: #N human-answered by @<actor>]` and the answer goes into `recent_answers`,
   as for a pass. A removal under one of the app's own logins is no answer, and the label
   is put back; a timeline that shows no removal yet changes nothing until the next sweep. After an answer the label stays off until the crew records
   `awaiting-reply` again (a new question).
4. A write the code host refuses is tried again every sweep. Until it lands, the setup
   check's crews line is `warn` (`question_label_refused`) and names the issue and the
   refusal (`ee_repo_state._items`). "Needs you" lists the issue anyway: it reads the item's
   phase, not the label (`needs-you.md`).

After an answer (#657) the crew's first action is one short comment on the issue: what it
understood and what it does next, or what is still open, the item then staying in
`awaiting-reply` (the brief, "When you ask the author", step 4). Every time a crew records
a new phase it edits its claim comment in the same turn: the phase, `updated`, the marker
line and one progress line (the brief, "Claiming", step 5). No code writes the claim
comment; the crew does. The per-turn text names both rules in one line
(`crew_runtime_prompt.ISSUE_SIDE_LINE`), so a crew that lost the brief still follows them.
Before, the brief said "Then read the answer and go on": on browser-annotator #25 a crew
answered at 22:23 pushed twice with no reply, and its comment still read `awaiting-reply`
forty minutes later.

A pass (`needs-decision`, `needs-investigation`) is unchanged: the crew sets the label and
releases its claim (below).

A crew that cannot take a screenshot its change needs (the browser does not start, or
`ee-crew picture` is refused) keeps its claim and its merge request: it quotes the command
and its error word for word on the merge request, sets the needs-human label on the issue
itself and records `awaiting-merge` with that error in `why`, as for the review round cap
(#355; the crew brief, "Implementing"). The gateway's label rule above is only for
`awaiting-reply`, so it neither puts this label on nor takes it off.

## Answer and Set the tier (one action each)

Two routes do the whole thing a person means by the button. Both are for the
dashboard owner only (never a crew, an agent session, another app or a request
that is not JSON), are not agent routes, and write to the forge as the person
(`operator`). Code: `backend/ee_needs_you_actions.py`.

`POST /needs-you/answer` `{owner, repo[, provider, host], number, body, release[, comment_id]}`
answers `{comment_id, url, released}`. It posts `body` as a comment and, with
`release: true`, then removes the needs-human label: the removal under a person's
login is what wakes the crew (above). `release: false` only posts the comment
("Ask the reporter"). On GitLab `url` is the issue's address (a note has none).

An answer is never posted twice, whoever sends the request. Before a
`release: true` answer is posted, the route reads the person's login and the
issue's comments and label events from the forge. If a comment by the person's
own login with the text of `body` is on the issue already, and is not older than
the last time the needs-human label was put on, nothing is posted: the route
only removes the label and answers with that comment's `comment_id`, the issue's
`url` and `already_posted: true`. If those reads fail, nothing is posted
(`comment_not_checked`). Only when the reads succeed and show no such comment is
the answer posted. The same words to a NEW question (the label was put on again
after the earlier answer) are posted. `release: false` makes no such read and
posts every time.

With `comment_id` the request is the retry of an answer whose comment is already
posted (`comment_posted_label_kept` below). It never posts. Before anything else
the route reads the issue from the forge and checks that this comment is on this
issue, was written by the person's own login, has the text of `body` and is not
older than the last time the needs-human label was put on. Line ends and outer
blanks are not compared, and on GitLab neither are lines that start with `/`
(GitLab takes quick-action lines out of a note). Then it only removes the label, or answers
`released: true` when the label is already gone. `url` is then the issue's
address. `comment_id` needs `release: true`.

| Error | Status | Meaning |
|---|---|---|
| `body_required` | 400 | no answer text |
| `not_waiting` | 409 | the needs-human label is already gone; this request posted nothing |
| `comment_posted_label_kept` | 502 | the answer is posted, the label is still on; the answer carries `comment_id` and `url`. Send the same request again, best with that `comment_id`: it only removes the label and posts nothing |
| `comment_not_matched` | 409 | a retry with `comment_id`: the issue has no such comment of the person's with this text (another id, another author, an edited comment, an answer to an earlier question). Nothing was posted, the label was not touched |
| `comment_not_checked` | 502 | any `release: true` answer: the forge did not say whether the answer is on the issue already (the issue's comments or the person's login could not be read). Nothing was posted, the label was not touched; the same request can be sent again |
| `forge_error` | 502, 403 | the forge refused or failed before the answer was known to be posted |

`POST /needs-you/tier` `{owner, repo[, provider, host], number, tier}` answers
`{labels}` (the issue's labels after the change, as `POST /labels/apply` gives
them). It adds the tier label and then removes the needs-human label.

| Error | Status | Meaning |
|---|---|---|
| `not_a_tier` | 400 | `tier` is not one of the repository's tier labels, or the repository has no such label |
| `already_tiered` | 409 | the issue has a tier that this person did not just set |
| `tier_set_label_kept` | 502 | the tier label is on, the needs-human label is still on; the answer carries `tier` and `label`. Send the same request again: it only removes the label |
| `tier_not_checked` | 502 | the issue carries this tier and still waits, and the forge did not say who put the tier on (a failed read, or a GitLab that serves no label events). Nothing was changed; "Send answer" releases the issue |
| `forge_error` | 502, 403 | the forge refused or failed before the tier was known to be set |

Both also answer `bad_request` (400), `repo_not_connected` (404), `repo_read_only`
(403), `credential_not_carried` (409: the person's token is not on this gateway)
and `owner_only` (403).

Limits:
- The tier labels are the ones the needs-you list reads (`needs-you.md`): from
  `factory.yml` where a step run found one, else the repository's `tiers` setting,
  else `tier::1`..`tier::4` and `tier:T1`..`tier:T4`. A tier must also be a label
  of the repository.
- A retry is decided by what the forge says, so a gateway restart between the two
  calls changes nothing. The answer's retry is found by its text, or by
  `comment_id` when the request carries one. The tier's retry is the same
  request: when the issue has exactly this tier and still waits, the route reads
  the issue's label events and goes on only if the newest addition of that tier
  was the person's own login and the needs-human label was not put on again
  after it. A tier that anyone else put on, or the person's own tier from before
  a later question, is never taken for a half-done action (`already_tiered`;
  "Send answer" then releases the issue).
- What the check costs: an answer that hands the issue back makes two more reads
  than before, both before anything is written: the signed-in login (one call)
  and the issue's timeline (GitHub: one paged call; GitLab: three paged calls,
  for the comments, the label events and the state events, and one more for the
  repository's labels when a label event carries no colour). "Ask the reporter"
  and "Set the tier" on an issue without a tier cost what they did.
- GitLab's reader gives no label events when that read failed, and an old GitLab
  serves none. An earlier question can then not be told from the current one. So
  when a comment with these words is found, the issue waits, and no event shows
  the label being put on, a request without `comment_id` answers
  `comment_not_checked` and posts nothing. A request with `comment_id` names the
  comment and goes on. Without a matching comment the answer is posted.
- The gateway also remembers a first half for 15 minutes, in memory only (nothing
  of an answer is written to a file). For an answer it is used only while the
  forge's comment list does not show the comment yet; once the list has it, the
  list alone decides. For a tier it saves the forge read and finishes a tier on
  a GitLab that serves no label events.
- On GitLab a corrected answer that differs from the posted one only in lines
  that start with `/` is taken for the posted one.
- A removal that was reported as failed but did land is answered as done, also
  after a restart: the tier's retry when the label events show the person's tier
  and then the person's own removal of the needs-human label.
- Where the forge gave the posted comment no id, `comment_posted_label_kept`
  carries `comment_id: null`; the same request again finds the comment by its text.
- One action runs per issue at a time, on this gateway. "Ask the reporter" pressed twice posts twice.
- With no credential of the person's on the forge, "as the person" is this
  computer's own command-line sign-in. Where that sign-in is one of the accounts
  the app recorded as its own, both routes answer `operator_is_app_account` (409).
  With no recorded accounts the old rule holds: a removal under the app's own
  login never counts, so no crew wakes.
- The needs-human label name is the repository's crew setting, the same one the
  watcher reads to see an answer. It is a file in the app's data, which is
  trusted: a session that can write there can make "Send answer" remove another
  label under the person's login (nothing is merged by that).
- "Ask the reporter" (`release: false`) is for an issue that waits: without the
  needs-human label it answers `not_waiting` too.
- Not verified live on GitLab or GitHub; tested on a fake forge.

## Verified (stand, 2026-10-22)

- 19:08–19:14 — Alpha set needs-human on #1 ("no code in the repo").
- 19:25 — operator added code, answered with a comment, removed the label.
- 19:31 — the fork saw the human removal; recording failed (bug above).
- 19:38 — fix deployed; Alpha woke with `#1 human answered`, added `GET /health` with a test, opened MR `!1`; after the merge it closed the issue and cleaned its worktree.

## Limits

- The wake-first fix is in the fork only, not upstream.
- Open issues read from the dashboard cache, not the forge, was a gap found on the stand; whether current upstream still has it is unchecked.

/**
 * Issue Radar EE: the words of the issue screens (`ee/issuesCopy.ts`). One test per
 * key that the sentence of the approved mockup is produced (views 1 to 5, 9, 10,
 * 12, 13), with the two corrections of the plan: the "With the crews" sentence of
 * view 9 and the chip of view 10.
 */
import * as copy from '../apps/issue-radar-ee/ee/issuesCopy'
import type { ActionType, GroupKey, PartState, RowKind } from '../apps/issue-radar-ee/ee/issuesCopy'

const GITHUB = { changeRequest: 'pull request', changeRequestPlural: 'pull requests' }

describe('the Overview tile and list (views 1, 12, 13)', () => {
  it('names the tile and the list', () => {
    expect(copy.OVERVIEW.tileTitle).toBe('Need you')
    expect(copy.OVERVIEW.panelTitle).toBe('Needs you')
    expect(copy.OVERVIEW.onItsOwnTitle).toBe('On its own today')
    expect(copy.OVERVIEW.showThem).toBe('Show them')
    expect(copy.OVERVIEW.inProgress).toBe('In progress')
    expect(copy.OVERVIEW.viewChanges).toBe('View changes')
  })

  it.each([
    [6, undefined, 'Everything else is with the crews'],
    [0, undefined, 'Everything is with the crews. New issues are picked up on their own.'],
    [3, 'merging_stopped', 'Merging has stopped'],
    [1, 'triage_stopped', 'Triage has stopped'],
    [1, 'crews_stopped', 'The crews have stopped'],
  ] as const)('tile line for %i items, headline %s, on a repository whose setup is finished', (total, headline, text) => {
    expect(copy.tileSub(total, headline, 'done')).toBe(text)
  })

  it.each([
    [0, 'unfinished', 'Setup is not finished'],
    [2, 'unfinished', 'Setup is not finished'],
    // A setup state that could not be read is said the same with rows in the list as without.
    [0, 'unread', 'The setup state is not known'],
    [2, 'unread', 'The setup state is not known'],
    [0, 'unknown', 'Nothing waits for you'],
    [2, 'unknown', ''],
    [0, undefined, 'Nothing waits for you'],
  ] as const)('claims nothing about the crews for %i items when the setup is %s', (total, setup, text) => {
    expect(copy.tileSub(total, undefined, setup)).toBe(text)
    expect(copy.tileSub(total, undefined, setup)).not.toMatch(/crews/)
  })

  it.each([
    [{ crews: 2, setup_done: true, merging: true }, 'done', 'Everything is with the crews. New issues are picked up on their own.'],
    [{ crews: 2, setup_done: false, setup_left: 2, merging: true }, 'unfinished', 'Setup is not finished'],
    [{ crews: 0, setup_done: false, setup_left: 5, merging: false }, 'unfinished', 'Setup is not finished'],
    [{ crews: 2, setup_done: false, setup_left: null, merging: true }, 'unread', 'The setup state is not known'],
    [{ crews: 2, setup_done: false, merging: true }, 'unread', 'The setup state is not known'],
    [{ crews: 0, setup_done: true, merging: true }, 'no_crews', 'No crew takes issues'],
    [{ crews: 1, setup_done: true, merging: false }, 'merging_off', 'Merging is off: an approval merges nothing'],
  ] as const)('the route\'s `working` %j reads %s', (working, state, text) => {
    expect(copy.setupStateOf(working)).toBe(state)
    expect(copy.tileSub(0, undefined, state)).toBe(text)
  })

  it('no `working` is "not known": nothing is claimed about the crews', () => {
    for (const none of [undefined, null]) expect(copy.setupStateOf(none)).toBe('unknown')
    expect(copy.tileSub(0, undefined, copy.setupStateOf(undefined))).not.toMatch(/crews/)
  })

  it('says what has stopped whatever the setup', () => {
    expect(copy.tileSub(3, 'merging_stopped', 'unfinished')).toBe('Merging has stopped')
  })

  it.each([
    [6, false, '6 items, grouped by what you do'],
    [1, false, '1 item, grouped by what you do'],
    [3, true, '3 items, the first one stops the rest'],
  ])('list hint for %i items, stopped %s', (total, stopped, text) => {
    expect(copy.panelHint(total, stopped)).toBe(text)
  })

  it.each([
    ['stopped', 'Stopped', 'Work stands still until you repair this'],
    ['approve', 'Approve', undefined],
    ['route', 'Route', 'Steps of a task, in the order you set'],
    ['answer', 'Answer', undefined],
    ['design', 'Design', undefined],
  ] as [GroupKey, string, string | undefined][])('group %s', (key, title, hint) => {
    expect(copy.GROUPS[key]).toEqual(hint ? { title, hint } : { title })
  })

  it('says how old a stale list is', () => {
    expect(copy.staleText('14:05')).toBe('as of 14:05')
    expect(copy.staleText('')).toBe('may be out of date')
    expect(copy.staleReasonText('cache_old', '14:05')).toBe('as of 14:05')
    expect(copy.staleReasonText('no_cache', '')).toBe('may be out of date')
    expect(copy.staleReasonText('default_branch_unknown', '14:05'))
      .toBe('Merge requests that wait for your approval are not listed yet: the merger has not run since this was set up.')
    expect(copy.staleReasonText('default_branch_unknown', '', GITHUB)).toMatch(/^Pull requests that wait/)
  })
})

describe('one action per row', () => {
  it.each([
    ['approve', 'Approve'],
    ['answer', 'Answer'],
    ['set_tier', 'Set the tier'],
    ['design', 'Design in chat'],
    ['handover', 'Hand over to the factory'],
    ['open', 'Open'],
    ['open_final', 'See the last merge request'],
  ] as [ActionType, string][])('action %s, by its type and by the same label key', (type, label) => {
    expect(copy.actionLabel({ type })).toBe(label)
    expect(copy.actionLabel({ type: 'open', label_key: type })).toBe(label)
  })

  it.each([
    ['replace_token', 'account_broken', 'Replace the token'],
    ['open_crew', 'crew_paused', 'Open the crew'],
    ['open_settings', 'merger_failed', 'Open the settings'],
  ] as [string, RowKind, string][])('repair %s', (label_key, kind, label) => {
    expect(copy.actionLabel({ type: 'repair', label_key })).toBe(label)
    // A key this build does not know: the row's kind decides.
    expect(copy.actionLabel({ type: 'repair', label_key: 'something_new' }, { kind })).toBe(label)
  })

  it('never leaves a button without words', () => {
    expect(copy.actionLabel({ type: 'repair' })).toBe('Open')
    expect(copy.actionLabel({ type: 'later' as ActionType })).toBe('Open')
  })

  it('the last action names the code host\'s word and does not say the last one is still to be opened', () => {
    // The row stays after a person opened or merged it on the code host: the list does not read the code host.
    expect(copy.actionLabel({ type: 'open_final' }, { defaultBranch: 'trunk', words: GITHUB })).toBe('See the last pull request')
    // The button on the issue page, where the gateway did read it, opens one.
    expect(copy.DESIGN_PARTS.openFinal('trunk', GITHUB)).toBe('Open a pull request into trunk')
  })
})

describe('the reason line of a row', () => {
  it.each([
    ['answer', { reason: 'UTF-8 with a byte order mark, or without?', crew: 'Crew Beta' },
      'Crew Beta asks: "UTF-8 with a byte order mark, or without?"'],
    ['answer', { crew: 'Crew Beta' }, 'Crew Beta asked you a question'],
    ['answer', { reason: 'Which one?' }, 'A crew asks: "Which one?"'],
    ['set_tier', { reason: 'the report has no steps to reproduce' },
      'Triage could not decide a tier: the report has no steps to reproduce'],
    ['set_tier', {}, 'Triage could not decide a tier'],
    ['design', { reason: 'Tier 3: too large to build without a design' }, 'Tier 3: too large to build without a design'],
    ['design', {}, 'Too large to build without a design'],
    ['design', { tier: 'tier::3' }, 'Tier 3: too large to build without a design'],
    ['design', { tier: 'tier::4', reason: 'Tier 4: changes how sign-in works, a person decides' }, 'Tier 4: changes how sign-in works, a person decides'],
    ['approved_blocked', { crew: 'Crew Alpha', checks: 'success' }, 'Crew Alpha · checks passed · approved by you · not merged: see above'],
    ['approved_blocked', { crew: 'Crew Alpha', checks: 'running' }, 'Crew Alpha · checks running · approved by you · not merged: see above'],
    ['approved_blocked', { crew: 'Crew Alpha', checks: 'failure' }, 'Crew Alpha · checks failed · approved by you · not merged: see above'],
    ['approved_blocked', { crew: 'Crew Alpha', checks: 'other' }, 'Crew Alpha · approved by you · not merged: see above'],
    ['approved_blocked', { crew: 'Crew Alpha', checks: null }, 'Crew Alpha · approved by you · not merged: see above'],
    // Without the route saying so, nothing is said about the checks.
    ['approved_blocked', { crew: 'Crew Alpha' }, 'Crew Alpha · approved by you · not merged: see above'],
    ['approved_blocked', {}, 'approved by you · not merged: see above'],
  ] as [RowKind, copy.ReasonInput, string][])('%s %j', (kind, input, text) => {
    expect(copy.rowReason(kind, input)).toBe(text)
  })

  it('passes text from the code host through as it is', () => {
    expect(copy.rowReason('answer', { reason: '<b>x</b> [a](b)', crew: 'C' })).toBe('C asks: "<b>x</b> [a](b)"')
  })

  it.each([
    ['merger', 'Merger', 'Approved merge requests are not merged until it is repaired'],
    ['triager', 'Triager', 'New issues get no tier until it is repaired'],
    ['automation', 'Automation', 'The crews cannot read or write the repository until it is repaired'],
    ['you', 'Your account', 'Your approvals and answers are not sent until it is repaired'],
    [{ crew: 'Crew Beta' }, 'Crew Beta', 'It takes no issues until it runs again'],
    [{ crew: { id: 'c2', name: 'Beta' } }, 'Crew Beta', 'It takes no issues until it runs again'],
  ] as [copy.StoppedWho, string, string][])('who stands still: %j', (who, word, consequence) => {
    expect(copy.stoppedWho(who)).toBe(word)
    expect(copy.stoppedConsequence(who)).toBe(consequence)
  })

  it.each([
    ['Alpha', 'Crew Alpha'], ['Crew Beta', 'Crew Beta'], ['crew gamma', 'crew gamma'], ['', ''], [undefined, ''],
  ])('names the crew %j', (name, text) => {
    expect(copy.crewLabel(name)).toBe(text)
  })
})

describe('the Approve card (views 1 and 2)', () => {
  it('writes the line after the number', () => {
    expect(copy.approveMeta({ closes: 129, crew: 'Crew Alpha', ago: '20m ago' })).toBe('closes #129 · Crew Alpha · 20m ago')
    expect(copy.approveMeta({ crew: 'Crew Alpha' })).toBe('Crew Alpha')
  })

  it.each([
    ['tier::1', 'tier 1'], ['tier:2', 'tier 2'], ['tier:T3', 'tier T3'], ['size/L', 'size/L'],
  ])('tier label %s', (label, text) => {
    expect(copy.tierText(label)).toBe(text)
  })

  it('writes the facts', () => {
    expect(copy.filesText(2)).toBe('2 files')
    expect(copy.filesText(1)).toBe('1 file')
    expect(copy.additionsText(14)).toBe('+14')
    expect(copy.deletionsText(0)).toBe('−0')
    expect(copy.checksText(6, 6)).toBe('6 of 6 checks passed')
    expect(copy.screenshotsText(2)).toBe('Screenshots (2)')
  })

  it.each([
    [undefined, ''], ['not_read_yet', ''],
    ['diff_too_large', 'too large to count the lines'],
    ['forge_error', 'size not known: the code host did not answer'],
    ['credential_not_found', "size not known: the app's read account cannot sign in"],
    ['credential_rejected', "size not known: the app's read account cannot sign in"],
    ['token_expired', "size not known: the app's read account cannot sign in"],
    ['credential_not_carried', "size not known: the app's read account cannot sign in"],
    ['something_new', 'size not known'],
  ])('a size that is not known: %s', (code, text) => {
    expect(copy.sizeNote(code)).toBe(text)
  })

  it.each([
    ['general', 'approve', 'General review: approve'],
    ['security', 'approve', 'Security review: approve'],
    ['security', 'reject', 'Security review: reject'],
    ['general', 'reject', 'General review: reject'],
  ] as const)('review %s %s', (name, verdict, text) => {
    expect(copy.reviewText(name, verdict)).toBe(text)
  })

  it.each([
    ['running', 'General review: still running'],
    ['not_run', 'General review: did not run'],
    [undefined, 'General review: not known'],
    ['something_new', 'General review: not known'],
  ])('a check without a verdict (%s) never reads as an approval', (code, text) => {
    expect(copy.reviewText('general', null, code)).toBe(text)
    expect(copy.reviewText('general', null, code)).not.toMatch(/approve/)
  })

  it.each(['approved', 'APPROVE', 'constructor', 'toString', 'comment'])('a verdict the page does not know (%s) is "not known", never printed as it came', (verdict) => {
    expect(copy.reviewText('general', verdict as never)).toBe('General review: not known')
    expect(copy.reviewText('constructor' as never, 'approve')).toBe('Review: approve')
  })

  it('names another host, and says when reviews and screenshots could not be read', () => {
    expect(copy.reviewHostText('sonar.example.com')).toBe('(on sonar.example.com)')
    for (const code of ['forge_error', 'credential_not_found', 'own_logins_unreadable', 'something_new']) {
      expect(copy.evidenceNote(code)).toBe('Reviews and screenshots could not be read.')
    }
    // Not read yet is said too: a card without a word reads as a merge request with no review checks.
    for (const code of ['not_read_yet', 'no_pipeline_yet', 'head_moved', 'no_head']) {
      expect(copy.evidenceNote(code)).toBe('Reviews and screenshots are not read yet.')
    }
    for (const code of [undefined, null, '']) expect(copy.evidenceNote(code)).toBe('')
  })

  it('says why the merge request page waits', () => {
    expect(copy.APPROVE_CARD.title).toBe('Waits for your approval')
    expect(copy.APPROVE_CARD.body('Crew Alpha'))
      .toBe('Crew Alpha finished it and the checks passed. It is merged a minute after you approve.')
    expect(copy.APPROVE_CARD.approve).toBe('Approve')
    expect(copy.APPROVE_CARD.approved).toBe('Approved')
    expect(copy.APPROVE_CARD.notCounted()).toBe("Still not merged: your approval may not count for this repository. Check who approves merges in the repository's settings.")
    expect(copy.APPROVE_CARD.notCounted('maria.keller is not named as an approver.')).toBe('Still not merged: maria.keller is not named as an approver.')
    expect(copy.APPROVE_CARD.summarize).toBe('Summarize the changes')
    expect(copy.APPROVE_CARD.summarizing).toBe('Summarizing…')
    expect(copy.APPROVE_CARD.details).toBe('Review notes and checks')
  })
})

describe('"On its own today" and the In progress tile', () => {
  it.each([
    ['taken', 4, 'issues taken'], ['taken', 1, 'issue taken'],
    ['opened', 3, 'merge requests opened'], ['opened', 1, 'merge request opened'],
    ['merged', 2, 'merged after an approval'], ['merged', 0, 'merged'],
  ] as const)('%s %i', (type, n, text) => {
    expect(copy.onItsOwnText(type, n)).toBe(text)
  })

  it('uses the code host\'s word', () => {
    expect(copy.onItsOwnText('opened', 3, GITHUB)).toBe('pull requests opened')
  })

  it.each([
    [{ coding: 2, in_review: 1, waiting_approval: 2, approved_not_merged: 0 }, '2 coding · 1 in review · 2 wait for approval'],
    [{ coding: 3, in_review: 2 }, '3 coding · 2 in review'],
    [{ coding: 1, approved_not_merged: 1 }, '1 coding · 1 approved, not merged'],
    [{ waiting_approval: 1 }, '1 waits for approval'],
    [{}, ''],
  ])('in progress %j', (numbers, text) => {
    expect(copy.inProgressText(numbers)).toBe(text)
  })
})

describe('chips and rail rows (views 2 to 5, 9, 10)', () => {
  it('writes the chips', () => {
    expect(copy.needsYouChip('approve')).toBe('needs you: approve')
    expect(copy.needsYouChip('answer')).toBe('needs you: answer')
    expect(copy.needsYouChip('design')).toBe('needs you: design')
    expect(copy.CHIPS.noTier).toBe('no tier')
    expect(copy.CHIPS.handedOver(1, 4)).toBe('handed over · 1 of 4')
    // The plan's correction of view 10 (section 5, point 1).
    expect(copy.CHIPS.openFinal()).toBe('needs you: the last merge request')
  })

  it('names the rail rows', () => {
    expect(copy.RAIL).toEqual({ needsYou: 'Needs you', withCrews: 'With the crews' })
  })
})

describe('the cards on an issue page (views 3, 4, 5)', () => {
  it('view 3: a crew asked', () => {
    expect(copy.ANSWER_CARD.title('Crew Beta')).toBe('Crew Beta asked you a question')
    expect(copy.ANSWER_CARD.body).toBe('It waits for your answer and continues on its own after it.')
    expect(copy.ANSWER_CARD.answer).toBe('Answer')
    expect(copy.ANSWER_CARD.send).toBe('Send answer')
  })

  it('view 4: triage could not decide', () => {
    expect(copy.TIER_CARD.title).toBe('Triage could not decide a tier')
    expect(copy.TIER_CARD.body('the report has no steps to reproduce'))
      .toBe('The report has no steps to reproduce, so the triager left it for a person.')
    expect(copy.TIER_CARD.body('No steps to reproduce.')).toBe('No steps to reproduce, so the triager left it for a person.')
    expect(copy.TIER_CARD.body()).toBe('The triager left it for a person.')
    expect(copy.TIER_CARD.body('code matches (config.py:45); only…'))
      .toBe('Code matches (config.py:45); only… The triager left it for a person.')
    expect(copy.TIER_CARD.setTier).toBe('Set the tier')
    expect(copy.TIER_CARD.askReporter).toBe('Ask the reporter')
  })

  it('view 5: too large', () => {
    expect(copy.DESIGN_CARD.title).toBe('Too large to build without a design')
    expect(copy.DESIGN_CARD.body('tier::3'))
      .toBe('Tier 3. You agree on the design in a chat, then hand the steps over. The crews build them.')
    expect(copy.DESIGN_CARD.body()).toBe('You agree on the design in a chat, then hand the steps over. The crews build them.')
    expect(copy.DESIGN_CARD.design).toBe('Design in chat')
  })
})

describe('a handed-over design (views 9, 10)', () => {
  it.each([
    ['merged', 'Merged'],
    ['pull_open', 'Merge request open'],
    ['building', 'Being built'],
    ['waiting', 'Waits its turn'],
    ['proposed', 'Proposed'],
    ['needs_you', 'Needs you'],
    ['closed', 'Closed without a merge'],
  ] as [PartState, string][])('part state %s', (state, text) => {
    expect(copy.partState(state)).toBe(text)
  })

  it('uses the code host\'s word for an open part', () => {
    expect(copy.partState('pull_open', GITHUB)).toBe('Pull request open')
  })

  it('view 9: with the crews, with the corrected sentence', () => {
    expect(copy.DESIGN_PARTS.withCrewsTitle).toBe('With the crews')
    expect(copy.DESIGN_PARTS.withCrewsBody('3 hours ago', 'feature/offline-cart')).toBe(
      'You handed this over 3 hours ago. The crews build each step and merge it into feature/offline-cart on their own. '
      + 'You approve one merge request: the last one, into main.',
    )
    expect(copy.DESIGN_PARTS.readDesign).toBe('Read the design')
    expect(copy.DESIGN_PARTS.openChat).toBe('Open the design chat')
    expect(copy.DESIGN_PARTS.panelTitle).toBe('Steps')
    expect(copy.DESIGN_PARTS.panelHint(1, 4, 'feature/offline-cart')).toBe('1 of 4 merged · design on feature/offline-cart')
    expect(copy.DESIGN_PARTS.handedOverMeta).toBe('design handed over')
  })

  it('view 10: all steps built', () => {
    expect(copy.DESIGN_PARTS.builtTitle(4)).toBe('All four steps are built')
    expect(copy.DESIGN_PARTS.builtTitle(12)).toBe('All twelve steps are built')
    expect(copy.DESIGN_PARTS.builtTitle(1)).toBe('The one step is built')
    expect(copy.DESIGN_PARTS.builtBody('feature/offline-cart')).toBe(
      'The feature sits on feature/offline-cart. Opening its merge request into main is yours to do: a chat cannot do it for you.',
    )
    expect(copy.DESIGN_PARTS.openFinal()).toBe('Open a merge request into main')
    expect(copy.DESIGN_PARTS.mergedMeta(4, 4)).toBe('4 of 4 steps merged')
  })
})

describe('what a refused action says', () => {
  it.each([
    ['head_moved', 'This merge request changed after you opened it. It was loaded again: look at it, then approve.'],
    ['review_conflict', 'This merge request changed after you opened it. It was loaded again: look at it, then approve.'],
    ['provider_forbidden', 'The code host refused: your account may not approve this merge request.'],
    ['provider_error', 'The code host did not answer.'],
    ['body_required', 'Write the answer first.'],
    ['not_waiting', 'Nobody waits for an answer here any more. The list was loaded again.'],
    ['comment_posted_label_kept', 'Your answer is posted, but the crew was not told to continue.'],
    ['comment_not_checked', 'The code host did not say whether your answer is already on the issue. Nothing was posted this time and the issue still waits for you. You can send the same again.'],
    ['comment_not_matched', 'The code host has no comment of yours with this text that answers the current question. Nothing was posted and nothing was changed. You can send your answer anew.'],
    ['tier_set_label_kept', 'The tier is set, but the label that asks for a person is still on the issue, so it still waits for you.'],
    ['tier_not_checked', 'The issue has this tier and still waits for you. The code host did not say who set the tier, so nothing was changed. To hand the issue on, remove the label that asks for a person on the code host.'],
    ['operator_is_app_account', "The gateway is signed in to the code host as one of the app's own accounts, not as you. Connect your own account first."],
    ['not_a_tier', 'That is not one of the tiers of this repository.'],
    ['already_tiered', 'This issue already has a tier. The list was loaded again.'],
    ['not_a_design_issue', 'This issue has no tier that needs a design.'],
    ['repo_not_bound', 'This repository is not set up for the crews yet. Finish its setup in Settings.'],
    ['operator_missing', 'The app has no access token of yours for this code host. Add it in the settings of the repository.'],
    ['clone_failed', 'The repository could not be cloned for the design chat.'],
    ['prompt_unreadable', 'The design instructions could not be read from the default branch.'],
    ['proposal_changed', 'The design changed after you read it. It was loaded again: read the steps, then hand it over.'],
    ['handover_incomplete', 'Not every step was created. Press Continue: the steps that exist are kept.'],
    ['forge_error', 'The code host did not answer.'],
    ['forbidden', 'Only the owner of this dashboard can do this.'],
    ['not_owner', 'Only the owner of this dashboard can do this.'],
    ['no_such_code', 'This did not work. Try again.'],
  ])('%s', (code, text) => {
    expect(copy.errorCopy(code)).toBe(text)
  })

  it('names the merge request, in the code host\'s words', () => {
    expect(copy.errorCopy('review_conflict', { ref: '!58' }))
      .toBe('!58 changed after you opened it. It was loaded again: look at it, then approve.')
    expect(copy.errorCopy('head_moved', { words: GITHUB }))
      .toBe('This pull request changed after you opened it. It was loaded again: look at it, then approve.')
    expect(copy.errorCopy('provider_forbidden', { ref: '!58' })).toBe('The code host refused: your account may not approve !58.')
  })

  it('the half-done answer and tier say what the route knows, and no sentence promises or forbids a retry it cannot', () => {
    expect(copy.PAGE_COPY.answeredAlready).toBe('Your answer was already on the issue, so nothing was posted twice. The crew continues on its own.')
    expect(copy.PAGE_COPY.tierKept('tier 2')).toBe('The tier tier 2 is set, but the label that asks for a person was not removed. Finish it here.')
    expect(copy.PAGE_COPY.tierNotCheckedAnswer).toBe('The issue has this tier and still waits for you. The code host did not say who set the tier, so nothing was changed. "Send answer" below hands the issue back to the crew.')
    expect(copy.PAGE_COPY.tierFinish).toBe('Finish setting the tier')
    // The route may be sent the same request again after these two, and not after the other two.
    expect(copy.errorCopy('comment_not_checked')).toContain('send the same again')
    expect(copy.errorCopy('comment_not_matched')).not.toMatch(/same again|try again/i)
    expect(copy.errorCopy('tier_not_checked')).not.toMatch(/again/i)
    // The 15-minute limit is gone with the route's memory: nothing says a retry would post twice.
    expect(JSON.stringify(copy.PAGE_COPY)).not.toMatch(/too much time|post your answer twice/i)
  })
})

describe('words of a button while it works, and of a list that cannot be read', () => {
  it('writes them', () => {
    expect(copy.OVERVIEW.refresh).toBe('Refresh')
    expect(copy.OVERVIEW.toList).toBe('Go to the list')
    expect(copy.OVERVIEW.unavailable).toBe('The list could not be loaded.')
    expect(copy.APPROVE_CARD.approving).toBe('Approving…')
    expect(copy.ANSWER_CARD.sending).toBe('Sending…')
  })
})

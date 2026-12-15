/**
 * EE: the words of the issue screens (the Overview's needs-you list, the cards on
 * the issue and merge request pages, the steps of a design). Keyed by row kind,
 * action, part state and error code of the `/needs-you` and `/design` routes, so no
 * component spells a sentence itself. Pure data and pure functions, pinned by tests.
 *
 * Text that comes from the code host (a crew's question, a triager's reason, a
 * title) is passed through as text; nothing here builds markup.
 */

// ── the keys of the route contract ──

// EE (#347): `route` is the group of a route's own rows (a person's step, a question on a step, a route that is stuck).
export type GroupKey = 'stopped' | 'approve' | 'fix' | 'route' | 'answer' | 'design'
export type RowKind =
  | 'account_broken' | 'crew_paused' | 'merger_failed' | 'role_idle'
  | 'approved_blocked' | 'approve' | 'final_merge'
  | 'design' | 'handover' | 'set_tier' | 'answer' | 'fix' | 'route'
export type ActionType = 'approve' | 'answer' | 'set_tier' | 'design' | 'handover' | 'open_final' | 'repair' | 'open' | 'fix'
export type Headline = 'merging_stopped' | 'triage_stopped' | 'crews_stopped'
export type NeedsYouChip = 'approve' | 'answer' | 'design' | 'route'
export type PartState = 'proposed' | 'waiting' | 'building' | 'pull_open' | 'needs_you' | 'merged' | 'closed'
export type ReviewName = 'general' | 'security'
/** What a review check said. The route sends `approve`, `reject`, or none (the check is running or did not run). */
export type ReviewVerdict = 'approve' | 'reject'
export type StoppedWho = 'merger' | 'triager' | 'automation' | 'you' | { crew: string | { id?: string; name?: string } }

/** The code host's own words; the fields `providerTerms()` of `lib/links` returns. */
export interface Words {
  /** "merge request" / "pull request". */
  changeRequest: string
  /** "merge requests" / "pull requests". */
  changeRequestPlural: string
}
/** The mockup is drawn on GitLab. */
export const GITLAB_WORDS: Words = { changeRequest: 'merge request', changeRequestPlural: 'merge requests' }

const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s)
const plural = (n: number, one: string, many: string) => (n === 1 ? one : many)

// ── the Overview: tile, list, groups (views 1, 12, 13) ──

export const OVERVIEW = {
  tileTitle: 'Need you',
  panelTitle: 'Needs you',
  onItsOwnTitle: 'On its own today',
  showThem: 'Show them',
  inProgress: 'In progress',
  viewChanges: 'View changes',
  refresh: 'Refresh',
  /** The hint of the tile when pressing it moves to the list. */
  toList: 'Go to the list',
  /** Shown in place of the list when the route cannot be read. */
  unavailable: 'The list could not be loaded.',
  /** #618: under an opened group that was folded to its first rows. */
  showFewer: 'Show fewer',
} as const

/** #618: under a group folded to its first rows, `hidden` being the rows not shown. */
export const showMore = (hidden: number) => `Show ${hidden} more`

const HEADLINES: Record<Headline, string> = {
  merging_stopped: 'Merging has stopped',
  triage_stopped: 'Triage has stopped',
  crews_stopped: 'The crews have stopped',
}

/**
 * What the page knows about the repository: crews run on a finished setup with merging on (`done`),
 * setup lines are left, the setup state could not be read (`unread`), no crew takes issues,
 * merging is off, or there is no list yet (`unknown`).
 */
export type SetupState = 'done' | 'unfinished' | 'unread' | 'no_crews' | 'merging_off' | 'unknown'

/** The route's `working` of `GET /needs-you`, read as one state; not known while there is no list. */
export function setupStateOf(working: { crews: number; setup_done: boolean; setup_left?: number | null; merging: boolean } | null | undefined): SetupState {
  if (!working) return 'unknown'
  // `setup_done` is also false when the setup state could not be read: then nothing is known to be left.
  if (!working.setup_done) return working.setup_left == null ? 'unread' : 'unfinished'
  if (working.crews <= 0) return 'no_crews'
  return working.merging ? 'done' : 'merging_off'
}

/**
 * The line under "Need you" on the tile. That the crews hold everything else is
 * said only for a repository whose setup is finished; one that has lines left
 * says so, and when the page does not know it claims nothing about the crews.
 */
export function tileSub(total: number, headline?: Headline | null, setup: SetupState = 'unknown'): string {
  if (headline && HEADLINES[headline]) return HEADLINES[headline]
  if (setup === 'unfinished') return 'Setup is not finished'
  if (setup === 'unread') return 'The setup state is not known'
  if (setup === 'no_crews') return 'No crew takes issues'
  if (setup === 'merging_off') return 'Merging is off: an approval merges nothing'
  if (setup === 'unknown') return total === 0 ? 'Nothing waits for you' : ''
  return total === 0
    ? 'Everything is with the crews. New issues are picked up on their own.'
    : 'Everything else is with the crews'
}

/** The hint at the right of the list's heading. */
export function panelHint(total: number, hasStopped: boolean): string {
  const items = `${total} ${plural(total, 'item', 'items')}`
  return hasStopped ? `${items}, the first one stops the rest` : `${items}, grouped by what you do`
}

export const GROUPS: Record<GroupKey, { title: string; hint?: string }> = {
  stopped: { title: 'Stopped', hint: 'Work stands still until you repair this' },
  approve: { title: 'Approve' },
  fix: { title: 'Fix', hint: 'No crew can clear these' },
  route: { title: 'Route', hint: 'Steps of a task, in the order you set' },
  answer: { title: 'Answer' },
  design: { title: 'Design' },
}

/** `as of 14:05`, shown with Refresh when the list was built from an old cache. */
export const staleText = (time: string) => (time ? `as of ${time}` : 'may be out of date')

/**
 * Why a list may miss something, by the route's `stale_reason`. An old or missing
 * cache is said with its time; a default branch that is not known yet in words.
 */
export function staleReasonText(reason: string | undefined, time: string, words: Words = GITLAB_WORDS): string {
  if (reason === 'default_branch_unknown') {
    return `${cap(words.changeRequestPlural)} that wait for your approval are not listed yet: the merger has not run since this was set up.`
  }
  return staleText(time)
}

/** A crew is stored by its own name ("Alpha"); the screens say "Crew Alpha". */
export const crewLabel = (name: string | undefined | null) => {
  const text = (name ?? '').trim()
  return !text || /^crew\b/i.test(text) ? text : `Crew ${text}`
}

// ── one action per row ──

/** By the route's `label_key`. */
const ACTION_LABELS: Record<string, string> = {
  approve: 'Approve',
  answer: 'Answer',
  set_tier: 'Set the tier',
  design: 'Design in chat',
  handover: 'Hand over to the factory',
  open: 'Open',
  fix: 'Open',
  replace_token: 'Replace the token',
  open_crew: 'Open the crew',
  open_settings: 'Open the settings',
}
/** The label of a `repair` whose key is not known, by what is broken. */
const REPAIR_LABELS: Partial<Record<RowKind, string>> = {
  account_broken: ACTION_LABELS.replace_token,
  crew_paused: ACTION_LABELS.open_crew,
  merger_failed: ACTION_LABELS.open_settings,
  // #711: "Merges here" or "Triages here" on and nothing merging or triaging it.
  role_idle: ACTION_LABELS.open_settings,
}

/** "Open a merge request into main". */
export const openFinalLabel = (defaultBranch = 'main', words: Words = GITLAB_WORDS) =>
  `Open a ${words.changeRequest} into ${defaultBranch}`

/**
 * The button of a list row for a design whose steps are all built. `GET /needs-you` does not read
 * the code host, so the row stays after a person opened, or even merged, the last merge request
 * there: its words do not say that one is still to be opened. It opens the issue's page, which says
 * where the last merge request stands.
 */
export const seeFinalLabel = (words: Words = GITLAB_WORDS) => `See the last ${words.changeRequest}`

/**
 * The button of a row. The route's `label_key` wins; a key this build does not know
 * falls back to the action's type (and, for a repair, to what is broken), so a newer
 * backend never leaves a button without words.
 */
export function actionLabel(
  action: { type: ActionType; label_key?: string },
  ctx: { kind?: RowKind; defaultBranch?: string; words?: Words } = {},
): string {
  if (action.type === 'open_final' || action.label_key === 'open_final') return seeFinalLabel(ctx.words)
  const byKey = action.label_key ? ACTION_LABELS[action.label_key] : undefined
  if (byKey) return byKey
  if (action.type === 'repair') return (ctx.kind && REPAIR_LABELS[ctx.kind]) || ACTION_LABELS.open
  return ACTION_LABELS[action.type] ?? ACTION_LABELS.open
}

// ── the reason line of a row ──

export interface ReasonInput {
  /** The route's `reason`: a question, a triager's first line. */
  reason?: string
  /** The crew as the screens name it ("Crew Beta"), when the row has one. */
  crew?: string
  /** On a merge request that is approved and not merged: the state of its checks, when the route says it. */
  checks?: string | null
  /** The issue's tier label, when the row has one. */
  tier?: string
  /** EE (#347): on a route row for a route that was refused, the line of the route the reason is about. */
  line?: number | null
}

const CHECKS_WORD: Record<string, string> = { success: 'checks passed', failure: 'checks failed', running: 'checks running' }

/** The grey line under a row's title: why it needs the person. */
export function rowReason(kind: RowKind, { reason = '', crew = '', tier = '', checks = null, line = null }: ReasonInput = {}): string {
  const text = reason.trim()
  switch (kind) {
    case 'answer':
      if (!text) return `${crew || 'A crew'} asked you a question`
      return `${crew || 'A crew'} asks: "${text}"`
    case 'set_tier':
      return text ? `Triage could not decide a tier: ${text}` : 'Triage could not decide a tier'
    case 'design':
      // The triager's own line when the route has one; else the row's tier says why.
      if (text) return text
      return tier ? `${cap(tierText(tier))}: too large to build without a design` : 'Too large to build without a design'
    case 'route':
      // The reason is the gateway's own sentence. A refused route names its line; one that already
      // says "line N" is left as it is, so the line is never said twice.
      return line != null && text && !new RegExp(`\\bline ${line}\\b`, 'i').test(text) ? `Line ${line}: ${text}` : text
    case 'approved_blocked':
      // The checks are named only as the route says them: the row is made from the approval, not from the checks.
      return [crew, CHECKS_WORD[checks ?? ''] ?? '', 'approved by you', 'not merged: see above'].filter(Boolean).join(' · ')
    default:
      return text
  }
}

/** Who stands still, as the bold word of a Stopped row when the route sends none. */
export function stoppedWho(who: StoppedWho | undefined): string {
  if (!who) return ''
  if (typeof who === 'object') return crewLabel(typeof who.crew === 'string' ? who.crew : who.crew?.name) || 'A crew'
  return { merger: 'Merger', triager: 'Triager', automation: 'Automation', you: 'Your account' }[who] ?? ''
}

/** What stands still while a Stopped row is open, only for a row the route sent without its sentence. */
export function stoppedConsequence(who: StoppedWho | undefined, words: Words = GITLAB_WORDS): string {
  if (!who) return ''
  if (typeof who === 'object') return 'It takes no issues until it runs again'
  return {
    merger: `Approved ${words.changeRequestPlural} are not merged until it is repaired`,
    triager: 'New issues get no tier until it is repaired',
    automation: 'The crews cannot read or write the repository until it is repaired',
    you: 'Your approvals and answers are not sent until it is repaired',
  }[who] ?? ''
}

// ── the Approve card (views 1 and 2) ──

/** `closes #129 · Crew Alpha · 20m ago`, after the bold number. */
export function approveMeta(m: { closes?: number | null; crew?: string; ago?: string }): string {
  return [m.closes ? `closes #${m.closes}` : '', m.crew ?? '', m.ago ?? ''].filter(Boolean).join(' · ')
}

/** `tier::1` and `tier:1` read "tier 1"; any other label is shown as it is. */
export function tierText(label: string): string {
  const m = /^tier:+\s*(.+)$/i.exec(label.trim())
  return m ? `tier ${m[1]}` : label.trim()
}

export const filesText = (n: number) => `${n} ${plural(n, 'file', 'files')}`

/**
 * In place of a size that is not known, by the route's `counts_error`. Nothing for
 * `not_read_yet`: the next read has it.
 */
export function sizeNote(code: string | undefined): string {
  switch (code) {
    case undefined:
    case '':
    case 'not_read_yet':
      return ''
    case 'diff_too_large':
      return 'too large to count the lines'
    case 'forge_error':
      return 'size not known: the code host did not answer'
    case 'credential_not_found':
    case 'credential_rejected':
    case 'token_expired':
    case 'credential_not_carried':
      return "size not known: the app's read account cannot sign in"
    default:
      return 'size not known'
  }
}
export const additionsText = (n: number) => `+${n}`
/** With a real minus sign, as the merge request page writes it. */
export const deletionsText = (n: number) => `−${n}`
/**
 * "3 of 3 checks passed". With no tally and `state: 'success'` (the merger reported the change as
 * ready but for an approval, and the list row carries no checks): "checks passed", never "0 of 0".
 */
export const checksText = (passed: number, total: number, state?: string | null) =>
  total === 0 && state === 'success' ? 'checks passed' : `${passed} of ${total} checks passed`
export const screenshotsText = (n: number) => `Screenshots (${n})`

const REVIEW_NAMES: Record<string, string> = { general: 'General review', security: 'Security review' }
/** A word of a table for a value from the route: only the table's own keys, never an inherited one. */
const own = (table: Record<string, string>, key: string): string | undefined => (Object.hasOwn(table, key) ? table[key] : undefined)
const REVIEW_VERDICTS: Record<string, string> = { approve: 'approve', reject: 'reject' }
/** A check that gave no verdict, by the route's `code`: never read as an approval. */
const REVIEW_PENDING: Record<string, string> = { running: 'still running', not_run: 'did not run' }
/**
 * "General review: approve", "Security review: reject", "General review: still running".
 * A review is a check of the code host, called general or security by its name.
 */
export const reviewText = (name: ReviewName, verdict: ReviewVerdict | null | undefined, code?: string) =>
  `${own(REVIEW_NAMES, name) ?? 'Review'}: ${(verdict ? own(REVIEW_VERDICTS, verdict) : own(REVIEW_PENDING, code ?? '')) ?? 'not known'}`

/** Beside a review whose page is on another host than the repository's: named, not linked. */
export const reviewHostText = (host: string) => `(on ${host})`

/** The route's codes for reviews and screenshots it has not read yet; they come with a later read. */
const EVIDENCE_NOT_YET = ['not_read_yet', 'no_pipeline_yet', 'head_moved', 'no_head']

/**
 * In place of the reviews and the screenshots when the route does not have them
 * (`evidence_error`). Always a sentence: a card without one reads as a merge
 * request that has no review checks.
 */
export const evidenceNote = (code: string | undefined | null) =>
  (!code ? '' : EVIDENCE_NOT_YET.includes(code) ? 'Reviews and screenshots are not read yet.' : 'Reviews and screenshots could not be read.')

export const APPROVE_CARD = {
  title: 'Waits for your approval',
  /** "Crew Alpha finished it and the checks passed. …" */
  body: (crew?: string) =>
    `${crew ? `${crew} finished it` : 'It is finished'} and the checks passed. It is merged a minute after you approve.`,
  approve: ACTION_LABELS.approve,
  approving: 'Approving…',
  /** In place of the button, once the approval was sent from here. */
  approved: 'Approved',
  /**
   * Under "Approved" when the merge request is still listed after the merger had
   * time to run: with the route's reason when it sends one.
   */
  notCounted: (reason?: string) => {
    const text = (reason ?? '').trim().replace(/[.\s]+$/, '')
    return text
      ? `Still not merged: ${text}.`
      : "Still not merged: your approval may not count for this repository. Check who approves merges in the repository's settings."
  },
  /** A card that came without a summary: it is written only when the person asks. */
  summarize: 'Summarize the changes',
  summarizing: 'Summarizing…',
  details: 'Review notes and checks',
} as const

// ── "On its own today" and the In progress tile ──

/** The words after the number: "issues taken", "merge requests opened", "merged after an approval". */
export function onItsOwnText(type: 'taken' | 'opened' | 'merged', n: number, words: Words = GITLAB_WORDS): string {
  if (type === 'taken') return `${plural(n, 'issue', 'issues')} taken`
  if (type === 'opened') return `${plural(n, words.changeRequest, words.changeRequestPlural)} opened`
  // "an approval": with two people named for a repository it need not be this person's.
  return n === 0 ? 'merged' : 'merged after an approval'
}

/** One line of "Show them": what happened to that issue or merge request. */
export const ON_ITS_OWN_ITEM: Record<'taken' | 'opened' | 'merged', string> = {
  taken: 'taken',
  opened: 'opened',
  merged: 'merged',
}

export interface InProgressNumbers {
  coding?: number
  in_review?: number
  waiting_approval?: number
  approved_not_merged?: number
}

/** "2 coding · 1 in review · 2 wait for approval"; only the parts that are not zero. */
export function inProgressText(n: InProgressNumbers): string {
  const parts: string[] = []
  if (n.coding) parts.push(`${n.coding} coding`)
  if (n.in_review) parts.push(`${n.in_review} in review`)
  if (n.waiting_approval) parts.push(`${n.waiting_approval} ${plural(n.waiting_approval, 'waits', 'wait')} for approval`)
  if (n.approved_not_merged) parts.push(`${n.approved_not_merged} approved, not merged`)
  return parts.join(' · ')
}

// ── the week's numbers (#101): three tiles after In progress ──

export type WeekMetric = 'rounds' | 'hours_to_merge' | 'person_clicks'

export const WEEK_LABEL: Record<WeekMetric, string> = {
  rounds: 'Review rounds',
  hours_to_merge: 'Hours to merge',
  person_clicks: 'Your clicks',
}

/** "median of 12 merge requests, 7 days" under a tile; the route's reason when it has no value. */
export function weekText(count: number | null, why: string | undefined, words: Words = GITLAB_WORDS): string {
  if (count === null) return why || 'none merged in 7 days'
  return `median of ${count} ${plural(count, words.changeRequest, words.changeRequestPlural)}, 7 days`
}

/** One line of a tile's list: "3 rounds", "4.5 h", "2 clicks". */
export function weekValue(metric: WeekMetric, value: number): string {
  if (metric === 'hours_to_merge') return `${value} h`
  if (metric === 'rounds') return `${value} ${plural(value, 'round', 'rounds')}`
  return `${value} ${plural(value, 'click', 'clicks')}`
}

// ── chips in the lists and rows in the rail (views 2 to 5, 9, 10) ──

export const needsYouChip = (what: NeedsYouChip) => `needs you: ${what}`
export const CHIPS = {
  noTier: 'no tier',
  /** A design whose steps are all merged: the person opens the last merge request. */
  /** The same row in the issue list: the last merge request is the person's, whether or not it is open yet (`seeFinalLabel`). */
  openFinal: (words: Words = GITLAB_WORDS) => `needs you: the last ${words.changeRequest}`,
  handedOver: (merged: number, total: number) => `handed over · ${merged} of ${total}`,
  /** A design that is ready and waits for the person's hand-over. */
  handOver: 'needs you: hand over',
} as const
export const RAIL = { needsYou: 'Needs you', withCrews: 'With the crews' } as const

// ── the cards on an issue page (views 3, 4, 5) ──

/** #100: a crew's `Decision for a person:` on an issue page. The body is the crew's own words. */
export const FIX_CARD = {
  title: (crew?: string) => `${crew || 'A crew'} needs you to fix this; there is nothing to answer`,
} as const

export const ANSWER_CARD = {
  title: (crew?: string) => `${crew || 'A crew'} asked you a question`,
  body: 'It waits for your answer and continues on its own after it.',
  answer: ACTION_LABELS.answer,
  send: 'Send answer',
  sending: 'Sending…',
} as const

export const TIER_CARD = {
  title: 'Triage could not decide a tier',
  /** "The report has no steps to reproduce, so the triager left it for a person."; a cut
   *  reason: "…; only… The triager left it for a person." */
  body: (reason?: string) => {
    const text = (reason ?? '').trim().replace(/[.\s]+$/, '')
    if (!text) return 'The triager left it for a person.'
    // A reason the app cut ends with "…": a clause joined to it would read as one sentence (#123).
    return text.endsWith('…') ? `${cap(text)} The triager left it for a person.`
      : `${cap(text)}, so the triager left it for a person.`
  },
  setTier: ACTION_LABELS.set_tier,
  askReporter: 'Ask the reporter',
  /** On the Overview's row (#143): the tier is being set, and set, until the list read again drops the row. */
  setting: 'Setting the tier…',
  open: ACTION_LABELS.open,
} as const

export const DESIGN_CARD = {
  title: 'Too large to build without a design',
  /** "Tier 3. You agree on the design in a chat, then hand the steps over. The crews build them." */
  body: (tier?: string) =>
    `${tier ? `${cap(tierText(tier))}. ` : ''}You agree on the design in a chat, then hand the steps over. The crews build them.`,
  design: ACTION_LABELS.design,
} as const

// ── designing an issue in a chat, and the hand-over (views 5, 7, 8 on the issue page) ──
// Keys: DESIGN_CHAT, DESIGN_READY, HANDED_OVER, designRefusal.

export const DESIGN_CHAT = {
  /** The chat session's title: "Design: #142 Offline mode for the cart". */
  title: (number: number, title: string) => `Design: #${number} ${title}`.trim(),
  /** "Acts as you: maria.keller on northwind/storefront" */
  actsAs: (login: string, repo: string) => `Acts as you: ${login} on ${repo}`,
  open: 'Open the design chat',
  opening: 'Opening…',
  /** Under a start refused for want of the person's token (`operator_missing`): opens "Your account" in the repository's settings. */
  addToken: 'Add your token',
  /** A chat is at work and nothing is published for a hand-over yet. */
  designingTitle: 'You are designing this in a chat',
  designingBody: 'The design goes to its own branch. Nothing is built until you hand the steps over.',
  /** After the hand-over a chat that was closed is not started again: it could publish nothing. */
  gone: 'The design chat was closed. The design is handed over, so a new chat is not started for it.',
} as const

// ── the chat about an issue and its route (#441) ──

export const ROUTE_CHAT = {
  /** The button, on an issue's page and on a row of the needs-you list. */
  open: 'Open a chat',
  opening: 'Opening…',
  /** What the button's hover text says it does. */
  hint: 'Talk about this issue and its route in a new chat. The chat acts on the code host as you.',
  /** The chat session's title: "Route: #301 The export format". */
  title: (number: number, title: string) => `Route: #${number} ${title}`.trim(),
  /** Under a chat that could not be opened. */
  failed: 'The chat could not be opened. Try again.',
} as const

// ── the chats of a design that are not its own (the design-session refusals) ──
// Keys: DESIGN_OTHER_CHATS, sessionLive, clearRefusal.

export const DESIGN_OTHER_CHATS = {
  /** How many there are, and what they do to the design. */
  body: (count: number) => (count === 1
    ? 'The app remembers one other chat that was opened for this design. Nothing is published for the design while that chat is open.'
    : `The app remembers ${count} other chats that were opened for this design. Nothing is published for the design while one of them is open.`),
  /** Said before the press: what clearing does, and what to do first. */
  warning: 'Clearing forgets the other chats. One that is still open can publish design files again, so close them first.',
  clear: 'Clear the list of other chats',
  clearing: 'Clearing…',
} as const

/**
 * The chat a `session_live` refusal names, as the dashboard titles it; '' when it names none. The
 * title is the issue's and may hold quotes and brackets itself: it ends where the sentence goes on.
 */
const namedChat = (message: string | undefined) => /\("(.+)"\); open that chat/.exec(message ?? '')?.[1] ?? ''

/**
 * `PUT /design/session` refused with `session_live`: the design has a chat that is open. The page
 * removes the chat it made for the link, so the sentence asks the person to close that one only
 * when it could not be removed (*leftover*): left open, it stops the design from publishing.
 */
export function sessionLive(message?: string, leftover = false): string {
  const name = namedChat(message)
  return `This design already has a chat that is open${name ? `: "${name}"` : ''}. Open that chat in the dashboard, or close it before you start another. `
    + (leftover ? 'The chat this page just made could not be removed: close it in the dashboard, because nothing is published for the design while it is open. ' : '')
    + 'If the app has just started, try again in a moment.'
}

/** A refused "clear the list" as one sentence. */
export function clearRefusal(error: unknown): string {
  const e = (error ?? {}) as { code?: string; status?: number; message?: string }
  if (e.status === undefined) return 'The app did not answer. Try again.'
  if (e.status === 404 && !e.code) return 'This version of the app cannot clear the list yet.'
  if (e.code === 'busy') return 'This design is being worked on right now. Try again in a moment.'
  if (e.code === 'design_not_started') return 'No design was started for this issue, so there is no list to clear.'
  if (e.code === 'clone_failed') return 'The list could not be cleared: the design record could not be written. Try again.'
  return errorCopy(e.code ?? '')
}

export const DESIGN_READY = {
  title: 'Design ready',
  onBranch: 'on branch',
  /** "4 steps, each small enough for a crew:" */
  steps: (n: number) => (n === 1 ? '1 step, small enough for a crew:' : `${n} steps, each small enough for a crew:`),
  /** #348: what a step comes after, "after 1 and 2", or "waits for nothing". */
  after: (steps: number[]) => (steps.length === 0 ? 'waits for nothing'
    : steps.length === 1 ? `after ${steps[0]}`
      : `after ${steps.slice(0, -1).join(', ')} and ${steps[steps.length - 1]}`),
  handOver: ACTION_LABELS.handover,
  handingOver: 'Handing over…',
  /** The accessible name of a step's scrollable full-text box (#583, !612 Claude round 10). */
  stepText: (n: number) => `Text of step ${n}`,
  readDesign: 'Read the design',
  change: 'Change something',
  /** Why the hand-over cannot be pressed: the proposal names no published commit. */
  notPublished: 'Nothing is published yet, so there is nothing to hand over.',
  /** The gateway has no hand-over: its design carries no digest to pin one to, or the route answers 404. */
  noHandover: 'This version of the app cannot hand a design over yet.',
} as const

export const HANDED_OVER = {
  /** While the hand-over is not finished; after it the design's progress card takes over. */
  titleUnderWay: 'Handing over to the factory',
  /** The hand-over stopped part of the way: the same click goes on. */
  continue: 'Continue',
  /** A hand-over under way or cut short, by what the design shows: steps that are not issues yet, or only the end. */
  stepsLeft: 'Not every step is an issue yet. If nothing changes in a moment, press Continue: the steps that exist are kept.',
  unfinished: 'The steps are issues, but the hand-over is not finished. If nothing changes in a moment, press Continue.',
} as const

/** The gateway's own words as a sentence of text: a capital first (a host or file name stays as it is written), a full stop last. */
const said = (message: string | undefined) => {
  const text = (message ?? '').trim()
  return text ? `${/^\S+\.\S/.test(text) ? text : cap(text)}${/[.!?]$/.test(text) ? '' : '.'}` : ''
}

/**
 * A refused design action as one sentence. *during* says what was pressed: the two actions share
 * codes (`busy`, `not_a_design_issue`) that mean different things. A code this file has no sentence
 * for shows the gateway's own words, as text.
 */
export function designRefusal(error: unknown, during: 'chat' | 'handover' = 'chat'): string {
  const e = (error ?? {}) as { code?: string; status?: number; message?: string }
  const words = e.message && e.message !== e.code ? said(e.message) : ''
  switch (e.code) {
    case 'busy':
      return during === 'handover'
        ? 'This design is being worked on right now. Try again in a moment.'
        : 'The design chat is being opened already. Try again in a moment.'
    case 'design_not_started':
      return 'No design was started for this issue yet. Press Design in chat.'
    case 'session_live':
      return sessionLive(e.message, (e as { leftover?: boolean }).leftover === true)
    case 'session_replaced':
      // Answered to a chat, not to this page. If it arrives here, only the gateway's words say which
      // chat is closed or which to close, and that the list can be cleared from this page.
      return words || errorCopy('')
    case 'proposal_changed': {
      // Three causes, told apart by the gateway's sentence; none of them is guessed here.
      const text = e.message ?? ''
      // The branch on the code host is not where this page showed it.
      if (/publish and propose again/i.test(text)) return "The design's branch on the code host is not at the commit this page showed: somebody changed it. Ask the design chat to publish and propose again."
      // The proposed steps are for another commit than the published one: there is nothing to read again.
      if (/propose again/i.test(text)) return 'The proposed steps are not for what is published now. Ask the design chat to propose the steps again, then hand it over.'
      return errorCopy(e.code)
    }
    case 'issue_closed':
      return 'This issue is closed, so nothing is handed over for it.'
    case 'not_a_design_issue':
      // The hand-over answers this code (409) for a closed issue only; the start also for an issue without a design tier.
      if (during === 'handover') return e.status === 404 ? words || errorCopy('') : 'This issue is closed, so its design is not handed over.'
      return errorCopy(e.code)
    case 'not_proposed':
      return 'There is no finished design to hand over yet. Open the design chat.'
    case 'tracker_unsupported':
      return "This repository's issues live in a separate tracker. A design cannot be handed over there yet."
    case 'not_a_named_person':
      return 'You are not among the people named for this repository, so a hand-over by you would not count. Add yourself in the settings of the repository.'
    case 'no_part_tier':
      return 'This repository has no tier below its design tiers for the steps of a design, or the repository has no label for it. Add a tier without needs_start to factory.yml (or name one in the settings), and create its label.'
    case 'handover_incomplete':
      // What is missing differs (steps, the note on the issue, the record): the gateway says which.
      return words || HANDED_OVER.unfinished
    case 'clone_failed': case 'prompt_unreadable':
      // The cause is in the gateway's words: a folder in the clone's place, no account that may read the file.
      return [errorCopy(e.code), words].filter(Boolean).join(' ')
    case 'forge_error':
      // The code host refused, did not answer, or answered without what was asked: only the gateway's words say which.
      return words || errorCopy(e.code)
    case 'repo_not_bound': case 'operator_missing': case 'forbidden': case 'not_owner':
      return errorCopy(e.code)
    default:
      // A gateway without the hand-over answers 404 with no code of its own.
      if (e.status === 404 && !e.code) return DESIGN_READY.noHandover
      return words || errorCopy('')
  }
}

// ── a handed-over design and its steps (views 9, 10). In code a step of a design is a
// part; "step" stays the word for the gateway's background jobs. ──

export const PART_STATES: Record<PartState, (words?: Words) => string> = {
  proposed: () => 'Proposed',
  waiting: () => 'Waits its turn',
  building: () => 'Being built',
  pull_open: (words = GITLAB_WORDS) => `${cap(words.changeRequest)} open`,
  needs_you: () => 'Needs you',
  merged: () => 'Merged',
  closed: () => 'Closed without a merge',
}
export const partState = (state: PartState, words: Words = GITLAB_WORDS) => (PART_STATES[state] ?? (() => state))(words)

const NUMBER_WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']

export const DESIGN_PARTS = {
  withCrewsTitle: 'With the crews',
  /** `ago` is "3 hours ago". The corrected sentence of the plan: parts merge on their own, one approval at the end. */
  withCrewsBody: (ago: string, branch: string, defaultBranch = 'main', words: Words = GITLAB_WORDS) =>
    `You handed this over ${ago}. The crews build each step and merge it into ${branch} on their own. `
    + `You approve one ${words.changeRequest}: the last one, into ${defaultBranch}.`,
  readDesign: 'Read the design',
  openChat: 'Open the design chat',
  panelTitle: 'Steps',
  /** "1 of 4 merged · design on feature/offline-cart" */
  panelHint: (merged: number, total: number, branch: string) => `${merged} of ${total} merged · design on ${branch}`,
  handedOverMeta: 'design handed over',
  /** "4 of 4 steps merged" */
  mergedMeta: (merged: number, total: number) => `${merged} of ${total} steps merged`,
  /** "All four steps are built" */
  builtTitle: (total: number) =>
    total === 1 ? 'The one step is built' : `All ${NUMBER_WORDS[total] ?? total} steps are built`,
  builtBody: (branch: string, defaultBranch = 'main', words: Words = GITLAB_WORDS) =>
    `The feature sits on ${branch}. Opening its ${words.changeRequest} into ${defaultBranch} is yours to do: `
    + 'a chat cannot do it for you.',
  openFinal: openFinalLabel,
} as const

// ── the last merge request of a design (view 10 and after) ──
// Keys: DESIGN_FINAL, finalRefusal.

export const DESIGN_FINAL = {
  /** Where the default branch's name is not known. */
  defaultBranch: 'the default branch',
  /** Where the design's own branch is not named. */
  branch: "the design's branch",
  /** The last merge request without its number. */
  unnamed: (words: Words = GITLAB_WORDS) => `The ${words.changeRequest}`,
  /** "With the crews" where the time of the hand-over is not known. */
  crewsBody: (branch: string, defaultBranch: string, words: Words = GITLAB_WORDS) =>
    `The crews build each step and merge it into ${branch} on their own. You approve one ${words.changeRequest}: the last one, into ${defaultBranch}.`,
  /** Where the gateway does not say how many steps there are. */
  builtTitleNoCount: 'All steps are built',
  /** The panel's hint from what the gateway sent, and nothing it did not: the count, the branch. */
  hint: (merged: number | null | undefined, total: number | null | undefined, branch: string | null | undefined) =>
    [typeof merged === 'number' && typeof total === 'number' ? `${merged} of ${total} merged` : '', branch ? `design on ${branch}` : ''].filter(Boolean).join(' · '),
  /** A step whose state the gateway did not send, or sent in a word this version does not know. */
  stateUnknown: 'State not known',
  /** View 10's sentence, and that the last merge request is approved like any other. */
  builtBody: (branch: string, defaultBranch: string, words: Words = GITLAB_WORDS) =>
    `${DESIGN_PARTS.builtBody(branch, defaultBranch, words)} It is merged only after a named person approves it, like any other ${words.changeRequest}.`,
  /** `ref` is "!157": the one before was closed without a merge, so opening a new one is the person's again. */
  closedBody: (ref: string, branch: string, defaultBranch: string, words: Words = GITLAB_WORDS) =>
    `${ref} from ${branch} into ${defaultBranch} was closed without a merge. Opening a new ${words.changeRequest} is yours to do: `
    + `a chat cannot do it for you. The new one is merged only after a named person approves it, like any other ${words.changeRequest}.`,
  /** The code host was not asked whether one was opened by hand: the banner says so instead of saying there is none. */
  uncheckedBody: (branch: string, defaultBranch: string, words: Words = GITLAB_WORDS) =>
    `The feature sits on ${branch}. Whether a ${words.changeRequest} from it into ${defaultBranch} was opened on the code host is not known here; `
    + `if there is none, opening it is yours to do: a chat cannot do it for you. It is merged only after a named person approves it, like any other ${words.changeRequest}.`,
  /** The gateway could not tell whether there is a last merge request, or where it stands: nothing is said about it, nor asked of the person. */
  unknownBody: (branch: string, defaultBranch: string, host: string, words: Words = GITLAB_WORDS) =>
    `The feature sits on ${branch}. Whether a ${words.changeRequest} from it into ${defaultBranch} is open, merged or closed is not known here; see ${host}.`,
  opening: 'Opening…',
  /** "The last merge request is open" */
  openTitle: (words: Words = GITLAB_WORDS) => `The last ${words.changeRequest} is open`,
  /** `ref` is "!152". */
  openBody: (ref: string, branch: string, defaultBranch: string, words: Words = GITLAB_WORDS, by?: string | null) =>
    `${ref} brings ${branch} into ${defaultBranch}.${by ? ` ${by} opened it for you.` : ''} It waits for the approval of a named person, like any other ${words.changeRequest}, and is merged after it.`,
  /** "Open !152" */
  open: (ref: string) => `Open ${ref}`,
  mergedTitle: (defaultBranch: string) => `Merged into ${defaultBranch}`,
  mergedBody: (ref: string, words: Words = GITLAB_WORDS) => `The last ${words.changeRequest}${ref ? `, ${ref},` : ''} is merged. The feature is built.`,
  /** The link under a refusal to open it for the person: the code host's own page for it. */
  openByHand: (host: string, words: Words = GITLAB_WORDS) => `Open a ${words.changeRequest} on ${host}`,
  /** A step's crew, as the panel writes it: "crew Alpha". */
  crew: (name: string) => `crew ${name}`,
  /** The steps could not be read again: what is shown may be old. */
  stale: 'The steps could not be read again, so this may be out of date.',
} as const

/**
 * A refused "open the last merge request" as one sentence. The gateway's own sentence is shown where
 * it names the cause (the automation account may not open it; the hand-over is not on the code host;
 * the branch); it never asks for a permission to be granted.
 */
export function finalRefusal(error: unknown, terms: Words = GITLAB_WORDS): string {
  const e = (error ?? {}) as { code?: string; status?: number; message?: string }
  // Not the gateway's words: the code repeated, or the bare status of an answer without any.
  const own = e.message && e.message !== e.code && !/^HTTP \d+$/.test(e.message) ? e.message : ''
  const words = said(own)
  switch (e.code) {
    case 'automation_cannot_open':
      return words || 'It could not be opened for you here. Open it yourself from the branch of the design; it is merged only after another named person approves it.'
    case 'not_handed_over':
      return words || 'This design was not handed over; there is nothing to merge yet.'
    case 'branch_refused': {
      // The sentence begins with the branch's name, which keeps its letters.
      const text = own.trim()
      return text ? `${text}${/[.!?]$/.test(text) ? '' : '.'}` : 'The branch of this design is not one to merge from.'
    }
    case 'automation_missing':
      return 'The last merge request is opened by the automation account, and this repository has none. Add it in the settings of the repository.'
    case 'request_open':
      // Also what a person meets who opened it by hand and pressed again: nothing is to be closed for that.
      return `A ${terms.changeRequest} from this design's branch is already open on the code host, and this app did not open it. `
        + 'This page shows it, or says that it cannot tell, once it reads the code host again, within about a minute; look at it there meanwhile.'
    case 'busy':
      return 'This design is being worked on right now. Try again in a moment.'
    case 'design_not_started':
      return 'No design was started for this issue.'
    case 'forge_error':
      return words || errorCopy(e.code)
    case 'operator_missing': case 'repo_not_bound': case 'forbidden': case 'not_owner':
      return errorCopy(e.code)
    default:
      if (e.status === 404 && !e.code) return 'This version of the app cannot open it for you yet.'
      // No answer at all (the request did not arrive): the browser's own words are not shown.
      if (e.status === undefined) return 'The app did not answer. Try again.'
      return words || errorCopy('')
  }
}

// ── what a refused action says ──

export interface ErrorContext {
  /** The number in the code host's own form: `!58`, `#131`. */
  ref?: string
  words?: Words
}

/** One sentence per refusal code of `/pull/review`, `/needs-you/*` and `/design/*`. */
export function errorCopy(code: string, ctx: ErrorContext = {}): string {
  const words = ctx.words ?? GITLAB_WORDS
  const it = ctx.ref || `this ${words.changeRequest}`
  switch (code) {
    // POST /pull/review; the route's own code for a moved head is `review_conflict`
    case 'head_moved':
    case 'review_conflict':
      return `${cap(it)} changed after you opened it. It was loaded again: look at it, then approve.`
    // POST /needs-you/answer
    case 'body_required':
      return 'Write the answer first.'
    case 'not_waiting':
      return 'Nobody waits for an answer here any more. The list was loaded again.'
    case 'comment_posted_label_kept':
      return 'Your answer is posted, but the crew was not told to continue.'
    // The reads before the answer failed: the route posted nothing and left the label as it was.
    case 'comment_not_checked':
      return 'The code host did not say whether your answer is already on the issue. Nothing was posted this time and the issue still waits for you. You can send the same again.'
    // Only for a retry that named the posted comment: the route found no such comment and did nothing.
    case 'comment_not_matched':
      return 'The code host has no comment of yours with this text that answers the current question. Nothing was posted and nothing was changed. You can send your answer anew.'
    // POST /needs-you/tier
    case 'not_a_tier':
      return 'That is not one of the tiers of this repository.'
    case 'already_tiered':
      return 'This issue already has a tier. The list was loaded again.'
    case 'tier_set_label_kept':
      return 'The tier is set, but the label that asks for a person is still on the issue, so it still waits for you.'
    // No retry is offered: the route cannot tell this tier from one somebody else set. The card says
    // `PAGE_COPY.tierNotCheckedAnswer` instead when the page shows the answer box (an automatic tier).
    case 'tier_not_checked':
      return 'The issue has this tier and still waits for you. The code host did not say who set the tier, so nothing was changed. To hand the issue on, remove the label that asks for a person on the code host.'
    // POST /design/start
    case 'not_a_design_issue':
      return 'This issue has no tier that needs a design.'
    case 'repo_not_bound':
      return 'This repository is not set up for the crews yet. Finish its setup in Settings.'
    case 'operator_missing':
      return 'The app has no access token of yours for this code host. Add it in the settings of the repository.'
    case 'clone_failed':
      return 'The repository could not be cloned for the design chat.'
    case 'prompt_unreadable':
      return 'The design instructions could not be read from the default branch.'
    // POST /design/handover
    case 'proposal_changed':
      return 'The design changed after you read it. It was loaded again: read the steps, then hand it over.'
    case 'handover_incomplete':
      return 'Not every step was created. Press Continue: the steps that exist are kept.'
    // POST /pull/review, as the code host answered it
    case 'provider_forbidden':
      return `The code host refused: your account may not approve ${it}.`
    // any route
    // Said only when the route gives no sentence of its own (`refusalText` shows the route's).
    case 'forge_error':
    case 'provider_error':
      return 'The code host did not answer.'
    // POST /needs-you/answer, /needs-you/tier
    case 'operator_is_app_account':
      return "The gateway is signed in to the code host as one of the app's own accounts, not as you. Connect your own account first."
    case 'forbidden':
    case 'not_owner':
    case 'owner_only':
      return 'Only the owner of this dashboard can do this.'
    case 'bad_request':
      return 'The request was not understood. Load the page again and try once more.'
    case 'repo_not_connected':
      return 'This repository is no longer connected to the app.'
    case 'repo_read_only':
      return 'Your account cannot change this repository. Ask its owner for write access.'
    case 'credential_not_carried':
      return 'Your own access token is not on this gateway. Do this on the code host, or add your token in the settings of the repository.'
    default:
      return 'This did not work. Try again.'
  }
}

/** The codes one fixed sentence cannot be true for: the route says what happened (a tier that is set, an answer that may be posted, a refusal). */
const SAID_BY_THE_ROUTE = ['forge_error', 'provider_error']

/**
 * A refusal as one sentence. A code with no sentence of its own, and a code whose
 * cause only the route knows, shows what the server said, as text.
 */
export function refusalText(e: { code: string; message: string }, ctx: ErrorContext = {}): string {
  const known = errorCopy(e.code, ctx)
  // An error made without words carries its code as its message: that is not what the server said.
  const said = e.message.trim() === e.code ? '' : e.message.trim()
  if (said && (known === errorCopy('') || SAID_BY_THE_ROUTE.includes(e.code))) return said
  return known
}

// ── the merge request page and the issue page: the states the cards pass through (views 2, 3, 4) ──

export const PAGE_COPY = {
  /** The heading of the Approve card's closed details: the checks by name (the files stand open on the card, #53). */
  approveDetails: 'Checks',
  filesLoading: 'Reading the files…',
  /** "and 12 more files" under the first ten on the card. */
  filesMore: (n: number) => `and ${n} more ${n === 1 ? 'file' : 'files'}`,
  /** In place of `+N −N` beside a binary file: it has no lines to count. */
  fileBinary: 'binary',
  /** Unfolds the card's file list: every file the code host listed (50 at most). */
  filesAll: (n: number) => `Show all ${n} files`,
  /** Folds it back to the first ten and the binary files. */
  filesFewer: 'Show fewer files',
  filesUnknown: 'The code host gives no file list for this merge request.',
  filesFailed: 'The files could not be read.',
  /** The list the code host gave describes another commit than the card (older or newer: the page cannot tell). */
  filesOther: 'The file list is of another commit than this card shows.',
  /** Asks the code host for the files again, past the gateway's kept answer. */
  filesReadAgain: 'Read again',
  approved: 'You approved it. It is merged on the merger’s next run.',
  /** In place of `APPROVE_CARD.body` when the row's checks are not all green. */
  approveBodyNotGreen: (crew?: string) => `${crew ? `${crew} finished it` : 'It is finished'}. It is merged after you approve and the checks pass.`,
  summaryStale: 'This summary was written before the latest change.',
  answered: 'Your answer is posted. The crew continues on its own.',
  /** The route found the answer on the issue already (a retry, or the same answer sent before) and posted nothing. */
  answeredAlready: 'Your answer was already on the issue, so nothing was posted twice. The crew continues on its own.',
  /** The button after a half-done answer: the kept text is sent as it is, with the posted comment named, so that the crew is told. */
  tellCrew: 'Tell the crew to continue',
  /** The link to the comment the half-done answer did post. */
  postedAnswer: 'See your answer',
  /** After a half-done "Set the tier": the tier that is on the issue, and the button that sends the same request again. */
  tierKept: (tier: string) => `The tier ${tier} is set, but the label that asks for a person was not removed. Finish it here.`,
  /** `tier_not_checked` while the page shows the answer box: the issue waits for an answer, and sending one hands it back. */
  tierNotCheckedAnswer: 'The issue has this tier and still waits for you. The code host did not say who set the tier, so nothing was changed. "Send answer" below hands the issue back to the crew.',
  tierFinish: 'Finish setting the tier',
  tierFinishing: 'Finishing…',
  /** Who asked, above the question, when the row names no crew; and the small mark beside the name. */
  someCrew: 'A crew',
  crewMark: 'crew',
  /** *design*: the tier is one that needs a design, so the issue now waits for the person under Design. */
  tierSet: (tier: string, design = false) =>
    design ? `Set to ${tier}. It needs a design: it now waits for you under Design.` : `Set to ${tier}. The issue is picked up on its own.`,
  answerPlaceholder: (crew?: string) => `Write your answer to ${crew ? `crew ${crew}` : 'the crew'}…`,
  askPlaceholder: 'Write your question to the reporter…',
  sendQuestion: 'Send question',
  asked: 'Your question is posted. The issue stays here until you set the tier.',
  noTiers: 'This repository has no tier labels yet.',
} as const

export const NO_PULLS = {
  /** "No open merge requests" (#126). */
  title: (state: 'open', plural: string) => `No ${state} ${plural.toLowerCase()}`,
} as const

/** A number typed into a list's search, without the code host's sign: `#34` and `!34` (GitLab) find 34 (#126). */
export const numberQuery = (q: string) => q.replace(/^[#!](?=\d)/, '')

/** The issue list when nothing narrows it and the code host has none in that state (#57). */
export const NO_ISSUES = {
  title: { open: 'No open issues', closed: 'No closed issues' },
  /** The link to file one, named by the code host: "File one on GitLab". */
  file: (host: string) => `File one on ${host}`,
} as const

/**
 * Fixtures of `GET /needs-you` and `GET /needs-you/numbers`, one per view of the
 * approved mockup of the issue screens (views 1, 12, 13) and one stale list, and,
 * in the second half, what the merge request page and the issue page read (views
 * 2, 3, 4). Used by the `NeedsYou*.test.tsx` files and by the screenshot harness.
 * Hand-written to the route contract and its additions (which values `action`,
 * `title`, `reason` and `tier` hold per row kind): no answer here was recorded
 * from a real code host.
 */
import type { Issue, IssueDetailResponse, PrCheck, PullDetailResponse, PullRequest, RepoLabel, TimelineEvent } from '../apps/issue-radar-ee/api'
import type { NeedsYou, NeedsYouNumbers, NeedsYouRow, OnItsOwnItem, PullFiles } from '../apps/issue-radar-ee/ee/needsYouApi'

export const HOST = 'gitlab.example.com'
export const REPO = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: HOST }
// The merge request's own address, as the route sends it; the card adds the page of its changes.
const MR = (n: number) => `https://${HOST}/northwind/storefront/-/merge_requests/${n}`

const minsAgo = (m: number) => new Date(Date.now() - m * 60_000).toISOString()
// A crew is stored by its own name; the screens add "Crew".
const ALPHA = { id: 'c_alpha', name: 'Alpha' }
const BETA = { id: 'c_beta', name: 'Beta' }

export const APPROVE_58: NeedsYouRow = {
  kind: 'approve', ref: { type: 'pull', number: 58 }, title: 'Show the app version in the footer', reason: '',
  at: minsAgo(20), crew: ALPHA, closes: 129, action: { type: 'approve', label_key: 'approve' },
  approve: {
    summary: 'Adds the version from package.json to the footer, and one test for it.',
    tier: 'tier::1', changed_files: 2, additions: 14, deletions: 0,
    checks: { passed: 6, total: 6, state: 'success' }, head_sha: 'a'.repeat(40), url: MR(58),
  },
}

export const APPROVE_61: NeedsYouRow = {
  kind: 'approve', ref: { type: 'pull', number: 61 }, title: 'Retry failed webhook deliveries', reason: '',
  at: minsAgo(60), crew: BETA, closes: 126, action: { type: 'approve', label_key: 'approve' },
  approve: {
    summary: 'Failed deliveries are retried up to 5 times with a growing delay, then marked as failed.',
    tier: 'tier::2', changed_files: 5, additions: 182, deletions: 23,
    checks: { passed: 6, total: 6, state: 'success' }, head_sha: 'b'.repeat(40), url: MR(61),
  },
}

const JOB = (n: number) => `https://${HOST}/northwind/storefront/-/jobs/${n}`

/**
 * The same two cards with the review checks and screenshots of their head, as the
 * route sends them: a review is a CI check, called general or security by its
 * name, and `by` is that name. !61's security check is still running.
 */
export const APPROVE_58_REVIEWED: NeedsYouRow = {
  ...APPROVE_58,
  approve: {
    ...(APPROVE_58.approve as NonNullable<NeedsYouRow['approve']>),
    reviews: [
      { name: 'general', by: 'ai-review-sonnet', verdict: 'approve', note: '', url: JOB(901) },
      { name: 'security', by: 'ai-review-security-sonnet', verdict: 'approve', note: '', url: JOB(902) },
    ],
    screenshots: 2,
    screenshot_urls: [`https://${HOST}/northwind/storefront/uploads/0a1b/before.png`, `https://${HOST}/northwind/storefront/uploads/2c3d/after.png`],
  },
}
export const APPROVE_61_REVIEWED: NeedsYouRow = {
  ...APPROVE_61,
  approve: {
    ...(APPROVE_61.approve as NonNullable<NeedsYouRow['approve']>),
    reviews: [
      { name: 'general', by: 'ai-review-sonnet', verdict: 'approve', note: '', url: JOB(911) },
      { name: 'security', by: 'ai-review-security-sonnet', verdict: null, code: 'running', note: '', url: JOB(912) },
    ],
    screenshots: 0,
    screenshot_urls: [],
  },
}

export const ANSWER_131: NeedsYouRow = {
  kind: 'answer', ref: { type: 'issue', number: 131 }, title: 'CSV export drops names with accents',
  reason: 'UTF-8 with a byte order mark, or without?', tier: 'tier::2', crew: BETA,
  action: { type: 'answer', label_key: 'answer', target: { view: 'issue', number: 131 } },
}
export const SET_TIER_139: NeedsYouRow = {
  kind: 'set_tier', ref: { type: 'issue', number: 139 }, title: 'Checkout is slow sometimes',
  reason: 'the report has no steps to reproduce', action: { type: 'set_tier', label_key: 'set_tier', target: { view: 'issue', number: 139 } },
}
export const DESIGN_142: NeedsYouRow = {
  kind: 'design', ref: { type: 'issue', number: 142 }, title: 'Offline mode for the cart',
  reason: 'Tier 3: too large to build without a design', tier: 'tier::3', action: { type: 'design', label_key: 'design', target: { view: 'issue', number: 142 } },
}
export const DESIGN_137: NeedsYouRow = {
  kind: 'design', ref: { type: 'issue', number: 137 }, title: 'Move sessions from cookies to tokens',
  reason: 'Tier 4: changes how sign-in works, a person decides', tier: 'tier::4',
  action: { type: 'design', label_key: 'design', target: { view: 'issue', number: 137 } },
}

/** A repository that is worked: crews take issues, setup is done, merging is on. */
export const WORKING: NeedsYou['working'] = { crews: 2, binding: true, setup_left: 0, setup_done: true, merging: true }

/** View 1: six things, grouped by what the person does. */
export const VIEW1: NeedsYou = {
  counts: { total: 6, issues: 4, pulls: 2, stopped: 0 },
  groups: [
    { key: 'approve', count: 2, rows: [APPROVE_58, APPROVE_61] },
    { key: 'answer', count: 2, rows: [ANSWER_131, SET_TIER_139] },
    { key: 'design', count: 2, rows: [DESIGN_142, DESIGN_137] },
  ],
  tiers: { auto: ['tier::1', 'tier::2'], design: ['tier::3', 'tier::4'], part: 'tier::2' },
  with_crews: [129],
  working: WORKING,
  as_of: minsAgo(0), stale: false,
}

/** #100: two things no crew can clear, a merge request whose reviews failed twice and a crew's decision line. */
export const FIX_63: NeedsYouRow = {
  kind: 'fix', ref: { type: 'pull', number: 63 }, title: 'Bump the parser',
  reason: "check not green: ai-review-m-one=review infra failure: failed twice, see the job's log (T2: tier::2)",
  at: minsAgo(5), action: { type: 'fix', label_key: 'fix', target: { view: 'pull', number: 63 } },
  fix: { kind: 'infra', head_sha: 'c'.repeat(40), url: 'https://gitlab.example.com/northwind/storefront/-/merge_requests/63' },
}
export const FIX_145: NeedsYouRow = {
  kind: 'fix', ref: { type: 'issue', number: 145 }, title: 'Tier job red', reason: 'add the CI variable FACTORY_READ_TOKEN',
  at: minsAgo(9), crew: BETA, action: { type: 'fix', label_key: 'fix', target: { view: 'issue', number: 145 } },
  fix: { kind: 'decision' },
}
export const VIEW_FIX: NeedsYou = {
  ...VIEW1, counts: { total: 8, issues: 4, pulls: 2, stopped: 0, fix: 2 },
  groups: [VIEW1.groups[0], { key: 'fix', count: 2, rows: [FIX_63, FIX_145] }, ...VIEW1.groups.slice(1)],
}

/** View 1 with the review checks and screenshots of the two merge requests. */
export const VIEW1_REVIEWED: NeedsYou = { ...VIEW1, groups: [{ key: 'approve', count: 2, rows: [APPROVE_58_REVIEWED, APPROVE_61_REVIEWED] }, ...VIEW1.groups.slice(1)] }

/** View 12: nothing needs the person. */
export const VIEW12: NeedsYou = { counts: { total: 0, issues: 0, pulls: 0, stopped: 0 }, groups: [], working: WORKING, as_of: minsAgo(0), stale: false }

export const MERGER_BROKEN: NeedsYouRow = {
  kind: 'account_broken', ref: null, title: 'Merger', reason: "The merger's access token expired on Nov 9",
  action: { type: 'repair', label_key: 'replace_token', target: { view: 'repo_settings' } },
  stopped: { who: 'merger', consequence: 'Approved merge requests are not merged until it is replaced', code: 'token_expired' },
}
export const CREW_PAUSED: NeedsYouRow = {
  kind: 'crew_paused', ref: null, title: 'Crew Beta', reason: 'Crew Beta is paused', crew: BETA,
  action: { type: 'repair', label_key: 'open_crew', target: { view: 'crew', crew: 'c_beta' } },
  stopped: {
    who: { crew: BETA }, code: 'crew_paused',
    consequence: 'It could not read its instructions from the main branch: factory/triage-prompt.md is missing',
  },
}
export const APPROVED_BLOCKED_58: NeedsYouRow = {
  kind: 'approved_blocked', ref: { type: 'pull', number: 58 }, title: 'Show the app version in the footer', reason: '',
  crew: ALPHA, closes: 129, action: { type: 'open', label_key: 'open', target: { view: 'pull', number: 58 } },
}

/** View 13: merging has stopped; the broken part comes first. */
export const VIEW13: NeedsYou = {
  counts: { total: 3, issues: 0, pulls: 1, stopped: 2 },
  headline: 'merging_stopped',
  groups: [
    { key: 'stopped', count: 2, rows: [MERGER_BROKEN, CREW_PAUSED] },
    { key: 'approve', count: 1, rows: [APPROVED_BLOCKED_58] },
  ],
  working: WORKING,
  as_of: minsAgo(0), stale: false,
}

/** #618: the owner's case of 2026-12-02, one issue to answer and 14 to design, the oldest first. */
const DESIGN_TITLES = [
  'Offline mode for the cart', 'Move sessions from cookies to tokens', 'Split the catalog service', 'Saved carts across devices',
  'Gift cards', 'A second warehouse', 'Prices per region', 'Search by photo', 'Subscriptions for refills',
  'Returns without a label', 'One checkout for two shops', 'A public API for partners', 'Wish lists you can share',
  'Delivery slots',
]
export const DESIGN_14: NeedsYouRow[] = DESIGN_TITLES.map((title, i) => ({
  kind: 'design', ref: { type: 'issue', number: 160 + i }, title, at: minsAgo(60 * (30 - i)),
  reason: 'Tier 3: too large to build without a design', tier: 'tier::3',
  action: { type: 'design', label_key: 'design', target: { view: 'issue', number: 160 + i } },
}))
export const VIEW_LONG: NeedsYou = {
  counts: { total: 15, issues: 15, pulls: 0, stopped: 0 },
  groups: [
    { key: 'answer', count: 1, rows: [ANSWER_131] },
    { key: 'design', count: 14, rows: DESIGN_14 },
  ],
  tiers: VIEW1.tiers, working: WORKING, as_of: minsAgo(0), stale: false,
}
/** #618: five crews paused: Stopped is never folded. */
export const VIEW_STOPPED_5: NeedsYou = {
  counts: { total: 5, issues: 0, pulls: 0, stopped: 5 },
  headline: 'crews_stopped',
  groups: [{
    key: 'stopped', count: 5,
    rows: ['Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon'].map((name) => ({
      ...CREW_PAUSED, title: `Crew ${name}`, reason: `Crew ${name} is paused`, crew: { id: `c_${name.toLowerCase()}`, name },
    })),
  }],
  working: WORKING, as_of: minsAgo(0), stale: false,
}

/** The issue cache is older than ten minutes and lists nothing. */
export const STALE_EMPTY: NeedsYou = { ...VIEW12, as_of: minsAgo(25), stale: true }

// Every item carries its crew as `{id, name}`.
const item = (type: OnItsOwnItem['type'], number: number, title: string, crew: string, mins: number): OnItsOwnItem =>
  ({ type, number, title, crew: crew === 'Crew Alpha' ? ALPHA : BETA, at: minsAgo(mins) })
const TODAY: OnItsOwnItem[] = [
  item('merged', 55, 'Trim spaces in the search box', 'Crew Alpha', 35),
  item('merged', 52, 'Empty state for the order list', 'Crew Beta', 170),
  item('opened', 61, 'Retry failed webhook deliveries', 'Crew Beta', 60),
  item('opened', 58, 'Show the app version in the footer', 'Crew Alpha', 20),
  item('opened', 60, 'Sort the invoice table by date', 'Crew Alpha', 95),
  item('taken', 129, 'Footer should show the app version', 'Crew Alpha', 50),
  item('taken', 126, 'Webhook deliveries are lost on a timeout', 'Crew Beta', 140),
  item('taken', 133, 'Sort order of the invoice table', 'Crew Alpha', 150),
  item('taken', 135, 'Rename "Basket" to "Cart" in the header', 'Crew Beta', 200),
]

export const NUMBERS1: NeedsYouNumbers = {
  on_its_own: { since: minsAgo(600).slice(0, 10), taken: 4, opened: 3, merged: 2, items: TODAY },
  in_progress: { total: 5, coding: 2, in_review: 1, waiting_approval: 2, approved_not_merged: 0 },
}
export const NUMBERS12: NeedsYouNumbers = {
  on_its_own: NUMBERS1.on_its_own,
  in_progress: { total: 5, coding: 3, in_review: 2, waiting_approval: 0, approved_not_merged: 0 },
}
export const NUMBERS13: NeedsYouNumbers = {
  on_its_own: {
    since: NUMBERS1.on_its_own.since, taken: 1, opened: 1, merged: 0,
    items: [item('opened', 58, 'Show the app version in the footer', 'Crew Alpha', 20), item('taken', 129, 'Footer should show the app version', 'Crew Alpha', 50)],
  },
  in_progress: { total: 2, coding: 1, in_review: 0, waiting_approval: 0, approved_not_merged: 1 },
}
/** #101: a week of five merged merge requests. */
export const NUMBERS_WEEK: NeedsYouNumbers = {
  ...NUMBERS1,
  week: {
    rounds: { median: 1, count: 5, items: [{ number: 58, value: 2 }, { number: 57, value: 1 }, { number: 56, value: 3 }, { number: 55, value: 1 }, { number: 54, value: 1 }] },
    hours_to_merge: { median: 3, count: 5, items: [{ number: 58, value: 3 }, { number: 57, value: 1.5 }, { number: 56, value: 12 }, { number: 55, value: 0.5 }, { number: 54, value: 5 }] },
    person_clicks: { median: 1, count: 5, items: [{ number: 58, value: 0 }, { number: 57, value: 1 }, { number: 56, value: 2 }, { number: 55, value: 1 }, { number: 54, value: 2 }] },
  },
}
/** #101: a week with none merged. */
export const NUMBERS_WEEK_NONE: NeedsYouNumbers = {
  ...NUMBERS1,
  week: {
    rounds: null, hours_to_merge: null, person_clicks: null,
    why: { rounds: 'none merged in 7 days', hours_to_merge: 'none merged in 7 days', person_clicks: 'none merged in 7 days' },
  },
}

// ── for the screenshot harness: the open issues behind the numbers row ──

const daysAgo = (d: number) => new Date(Date.now() - d * 86_400_000).toISOString()

/**
 * The 14 open issues of the mockup's numbers row: 2 without a comment, 1 idle for
 * more than 30 days, 5 opened this week, and with *untriaged* one without a label.
 */
export function openIssues(untriaged: boolean) {
  const rows: [number, string, string, number, number, number][] = [
    // number, title, tier, comments, created days ago, updated days ago
    [142, 'Offline mode for the cart', 'tier::3', 2, 0, 0],
    [139, 'Checkout is slow sometimes', untriaged ? '' : 'tier::2', 1, 0, 0],
    [137, 'Move sessions from cookies to tokens', 'tier::4', 3, 1, 1],
    [135, 'Rename "Basket" to "Cart" in the header', 'tier::1', 0, 2, 0],
    [133, 'Sort order of the invoice table', 'tier::1', 0, 3, 0],
    [131, 'CSV export drops names with accents', 'tier::2', 4, 9, 0],
    [129, 'Footer should show the app version', 'tier::1', 1, 10, 0],
    [126, 'Webhook deliveries are lost on a timeout', 'tier::2', 2, 12, 0],
    [121, 'Search ignores a trailing space', 'tier::1', 1, 15, 2],
    [118, 'Order list has no empty state', 'tier::1', 2, 18, 3],
    [112, 'Invoice PDF cuts long addresses', 'tier::2', 5, 21, 6],
    [104, 'Password reset mail goes to spam', 'tier::2', 6, 25, 8],
    [97, 'Dark theme for the admin pages', 'tier::3', 7, 28, 12],
    [61, 'Import products from a spreadsheet', 'tier::3', 9, 90, 45],
  ]
  return rows.map(([number, title, tier, comments, created, updated]) => ({
    number, title, url: `https://${HOST}/northwind/storefront/-/issues/${number}`, labels: tier ? [tier] : [],
    comments, thumbs_up: 0, author: 'priya.n', assignees: [], state: 'open',
    created_at: daysAgo(created), updated_at: daysAgo(updated),
  }))
}

export const TIER_LABELS = [
  { name: 'tier::1', color: '2da160' }, { name: 'tier::2', color: '1f75cb' },
  { name: 'tier::3', color: 'ab6100' }, { name: 'tier::4', color: 'c21e56' },
]

// ── the merge request page and the issue page (views 2, 3, 4): the list, the lists of the two pages and their detail answers ──

export const ago = minsAgo

export const HEAD_58 = '5f8a1c2e9b7d4a6f8c0e1d2b3a4f5e6d7c8b9a01'
export const HEAD_58_MOVED = '0a1b2c3d4e5f60718293a4b5c6d7e8f901234567'
const MR_PAGE = (n: number) => `https://${HOST}/northwind/storefront/-/merge_requests/${n}`

export const SUMMARY_58 = 'Adds the version string from `package.json` to the footer component, and one test for it. Nothing outside `src/components/Footer` changes.'

export const PAGE_APPROVE_58: NeedsYouRow = {
  kind: 'approve', ref: { type: 'pull', number: 58 }, title: 'Show the app version in the footer', reason: '', at: ago(20),
  crew: { id: 'c_alpha', name: 'Alpha' }, closes: 129, action: { type: 'approve', label_key: 'approve' },
  approve: { summary: SUMMARY_58, tier: 'tier::1', changed_files: 2, additions: 14, deletions: 0, checks: { passed: 6, total: 6, state: 'success' }, head_sha: HEAD_58, url: MR_PAGE(58) },
}
export const PAGE_APPROVE_61: NeedsYouRow = {
  kind: 'approve', ref: { type: 'pull', number: 61 }, title: 'Retry failed webhook deliveries', reason: '', at: ago(60),
  crew: { id: 'c_beta', name: 'Beta' }, closes: 133, action: { type: 'approve', label_key: 'approve' },
  approve: { tier: 'tier::2', changed_files: 5, additions: 96, deletions: 12, checks: { passed: 6, total: 6, state: 'success' }, head_sha: '9c8b7a6f5e4d3c2b1a0f9e8d7c6b5a4f3e2d1c0b', url: MR_PAGE(61) },
}

const ISSUE = (n: number) => `https://${HOST}/northwind/storefront/-/issues/${n}`
export const NEEDS_HUMAN = 'crew: needs human'

/** View 4: triage could not decide. The reason is the first line of the triager's comment. */
export const PAGE_SET_TIER_139: NeedsYouRow = {
  kind: 'set_tier', ref: { type: 'issue', number: 139 }, title: 'Checkout is slow sometimes', at: ago(300),
  reason: 'The report has no steps to reproduce', action: { type: 'set_tier', label_key: 'set_tier', target: { view: 'issue', number: 139 } },
}
/** View 3: a crew asked. The reason is the one line the crew wrote as its question. */
export const PAGE_ANSWER_131: NeedsYouRow = {
  kind: 'answer', ref: { type: 'issue', number: 131 }, title: 'CSV export drops names with accents', at: ago(40),
  crew: { id: 'c_beta', name: 'Beta' }, tier: 'tier::2', action: { type: 'answer', label_key: 'answer', target: { view: 'issue', number: 131 } },
  reason: 'UTF-8 with a byte order mark (opens correctly in Excel) or plain UTF-8 (what the API docs promise): which one do you want?',
}
const design = (number: number, title: string, minutes: number, tier: string): NeedsYouRow =>
  ({ kind: 'design', ref: { type: 'issue', number }, title, reason: '', at: ago(minutes), tier, action: { type: 'design', label_key: 'design', target: { view: 'issue', number } } })

/** Views 1 to 5: six items, two of them merge requests. */
export const PAGE_NEEDS_YOU: NeedsYou = {
  counts: { total: 6, issues: 4, pulls: 2, stopped: 0 },
  groups: [
    { key: 'approve', count: 2, rows: [PAGE_APPROVE_58, PAGE_APPROVE_61] },
    { key: 'answer', count: 2, rows: [PAGE_SET_TIER_139, PAGE_ANSWER_131] },
    { key: 'design', count: 2, rows: [design(142, 'Offline mode for the cart', 120, 'tier::3'), design(137, 'Move sessions from cookies to tokens', 1500, 'tier::4')] },
  ],
  tiers: { auto: ['tier::1', 'tier::2', 'tier:T1', 'tier:T2'], design: ['tier::3', 'tier::4', 'tier:T3', 'tier:T4'], part: 'tier::2' },
  working: WORKING,
  with_crews: [129, 131, 133, 134, 136],
  as_of: ago(0),
  stale: false,
}

const pull = (number: number, title: string, author: string, minutes: number, more: Partial<PullRequest> = {}): PullRequest => ({
  number, title, url: MR_PAGE(number), state: 'open', draft: false, labels: [], author, updated_at: ago(minutes), created_at: ago(minutes),
  merged_at: null, base: 'main', head: `crew/${number}`, ...more,
})
export const PULLS: PullRequest[] = [
  pull(58, 'Show the app version in the footer', 'ee-crew-alpha', 20, { head_sha: HEAD_58 }),
  pull(61, 'Retry failed webhook deliveries', 'ee-crew-beta', 60),
  pull(60, 'Paginate the orders export', 'ee-crew-alpha', 180),
]

const check = (name: string, summary = ''): PrCheck =>
  ({ name, bucket: 'success', status: 'completed', conclusion: 'success', url: null, summary, app: null, started_at: ago(30), completed_at: ago(25) })
export const CHECKS_58: PrCheck[] = [
  check('build'), check('lint'), check('unit tests', '412 passed'), check('type check'), check('e2e', '38 passed'), check('bundle size', '+0.1 kB'),
]

export const PULL_58: PullDetailResponse = {
  owner: REPO.owner, repo: REPO.repo, number: 58, timeline: [], checks: CHECKS_58, from_cache: false,
  detail: {
    number: 58, title: 'Show the app version in the footer', state: 'open', draft: false, merged: false, url: MR_PAGE(58),
    body: 'Closes #129. The footer now shows the app version, read from `package.json` at build time.\n\nTest: `Footer.test.tsx` checks that the version is rendered.',
    author: 'ee-crew-alpha', author_association: null, created_at: ago(20), updated_at: ago(20), closed_at: null, merged_at: null, merged_by: null,
    comments: 0, review_comments: 0, commits: 1, additions: 14, deletions: 0, changed_files: 2, mergeable: true, mergeable_state: 'clean',
    base: 'main', head: 'crew/129-footer-version', head_sha: HEAD_58, labels: [], assignees: [], requested_reviewers: [], milestone: null,
  },
}

// ── the issue page and list (views 3 and 4) ──

const issue = (number: number, title: string, author: string, minutes: number, labels: string[], more: Partial<Issue> = {}): Issue =>
  ({ number, title, url: ISSUE(number), labels, comments: 1, updated_at: ago(minutes), created_at: ago(minutes), state: 'open', author, ...more })
export const ISSUES: Issue[] = [
  issue(142, 'Offline mode for the cart', 'priya.n', 120, ['tier::3']),
  issue(139, 'Checkout is slow sometimes', 'support-bot', 300, [NEEDS_HUMAN]),
  issue(137, 'Move sessions from cookies to tokens', 'tom.reyes', 1500, ['tier::4']),
  issue(136, 'Order history misses refunds', 'lena.w', 1700, ['tier::2']),
  issue(131, 'CSV export drops names with accents', 'lena.w', 1600, ['tier::2', NEEDS_HUMAN]),
  issue(129, 'Show the app version in the footer', 'tom.reyes', 2000, ['tier::1']),
  issue(125, 'Typo on the pricing page', 'priya.n', 4000, []),
]

export const LABELS: RepoLabel[] = [
  ...['tier::1', 'tier::2', 'tier::3', 'tier::4'].map((name) => ({ name, color: '6b7280', description: '' })),
  { name: NEEDS_HUMAN, color: 'd97706', description: 'The next step belongs to a person' },
]

const issueDetail = (i: Issue, body: string, timeline: TimelineEvent[]): IssueDetailResponse => ({
  owner: REPO.owner, repo: REPO.repo, number: i.number, timeline, from_cache: false,
  detail: {
    number: i.number, title: i.title, body, state: 'open', state_reason: null, url: i.url, author: i.author ?? null, author_association: null,
    created_at: i.created_at!, updated_at: i.updated_at, closed_at: null, closed_by: null, comments: timeline.length, locked: false,
    labels: i.labels.map((name) => ({ name, color: LABELS.find((l) => l.name === name)?.color ?? '6b7280', description: '' })),
    assignees: [], milestone: null, reactions: null,
  },
})
const comment = (actor: string, minutes: number, body: string): TimelineEvent => ({ kind: 'comment', actor, created_at: ago(minutes), body })

export const ISSUE_131 = issueDetail(ISSUES[4], 'Customers with é or ñ in their name lose those letters in the CSV export of the orders page.', [
  comment('ee-crew-beta', 40, 'The export writes Latin-1, which drops é and ñ. Two ways to fix it: UTF-8 with a byte order mark (opens correctly in Excel) or plain UTF-8 (what the API docs promise). **Which one do you want?**'),
])
export const ISSUE_139 = issueDetail(ISSUES[1], 'Sometimes the checkout takes very long. Please fix.', [
  comment('ee-triager', 300, 'The report has no steps to reproduce.\n\nI could not tell how large this is. "Slow sometimes" has no page, no time and no account. Left without a tier for a person.'),
])

/** #711: the page of #136, which only `tier::2` labels: the Activity line says no scope covers it. */
export const ISSUE_136 = issueDetail(ISSUES[3], 'Refunds made after the order was shipped do not show in the order history.', [])

/** The page's own summary of each issue, by number (the screenshot harness answers `/issue-ai` with it). */
export const ISSUE_SUMMARY: Record<string, string> = {
  131: 'The orders CSV export is written as Latin-1, so accented letters are lost. Crew Beta has a fix ready and asks which encoding to use.',
  139: 'The reporter says the checkout is sometimes slow, without a page, a time or an account.',
}

/** View 02b: `GET /pull/files` for !58. */
export const FILES_58: PullFiles = {
  files: [
    { path: 'src/components/Footer/Footer.tsx', additions: 6, deletions: 0 },
    { path: 'src/components/Footer/Footer.test.tsx', additions: 8, deletions: 0 },
  ],
  more: 0,
}

/** The merge request page's list with the review checks and screenshots of !58 (views 02, 02b). */
export const PAGE_APPROVE_58_REVIEWED: NeedsYouRow = {
  ...PAGE_APPROVE_58,
  approve: {
    ...(PAGE_APPROVE_58.approve as NonNullable<NeedsYouRow['approve']>),
    reviews: APPROVE_58_REVIEWED.approve?.reviews, screenshots: 2, screenshot_urls: APPROVE_58_REVIEWED.approve?.screenshot_urls,
  },
}
export const PAGE_NEEDS_YOU_REVIEWED: NeedsYou = {
  ...PAGE_NEEDS_YOU,
  groups: PAGE_NEEDS_YOU.groups.map((g) => (g.key === 'approve' ? { ...g, rows: [PAGE_APPROVE_58_REVIEWED, ...g.rows.slice(1)] } : g)),
}

// ── the route group of GET /needs-you (#347, routes design sections 7 and 10) ──
// Hand-written to `contract.md` of the build; the example is the design's (parent #300, "CSV export").

const OPEN_ISSUE = (number: number, kind: string) => ({ type: 'open' as const, label_key: `route_${kind}`, target: { view: 'issue', number } })

/**
 * One row of each kind of the route group, in the order the contract lists them. `ref` is what
 * the contract says for the kind: an issue, a pull (`held_pr`), or none (`gone`, `not_kept`).
 */
export const ROUTE_ROWS: Record<string, NeedsYouRow> = {
  person_step: {
    kind: 'route', ref: { type: 'issue', number: 302 }, title: 'Masha reads the format',
    reason: 'Yours to do: a step of the route of #300', at: minsAgo(8), action: OPEN_ISSUE(302, 'person_step'),
    route: { kind: 'person_step', parent: 300, step: 302 },
  },
  question: {
    kind: 'route', ref: { type: 'issue', number: 303 }, title: 'The CSV writer',
    reason: 'Crew Alpha asks on #303: should the file be UTF-8 with a byte order mark?', at: minsAgo(30),
    action: { type: 'answer', label_key: 'answer', target: { view: 'issue', number: 303 } }, crew: ALPHA,
    route: { kind: 'question', parent: 300, step: 303 },
  },
  dropped: {
    kind: 'route', ref: { type: 'issue', number: 307 }, title: 'A progress bar for the export',
    reason: '#307 was taken out of its route: close it, put it back or take the label off', at: minsAgo(55), action: OPEN_ISSUE(307, 'dropped'),
    route: { kind: 'dropped', parent: null, step: 307 },
  },
  held_pr: {
    kind: 'route', ref: { type: 'pull', number: 71 }, title: 'Add the CSV writer',
    reason: 'not merged: step #303 waits by its route', at: minsAgo(70),
    action: { type: 'open', label_key: 'route_held_pr', target: { view: 'pull', number: 71 } },
    route: { kind: 'held_pr', parent: 300, step: 303 },
  },
  refused: {
    kind: 'route', ref: { type: 'issue', number: 300 }, title: 'CSV export',
    reason: 'the route of #300 was refused, line 4: #309 is not an issue of this repository', at: minsAgo(90), action: OPEN_ISSUE(300, 'refused'),
    route: { kind: 'refused', parent: 300, step: null, line: 4 },
  },
  finished: {
    kind: 'route', ref: { type: 'issue', number: 300 }, title: 'CSV export',
    reason: 'every step of the route of #300 is done', at: minsAgo(120), action: OPEN_ISSUE(300, 'finished'),
    route: { kind: 'finished', parent: 300, step: null },
  },
  unnamed: {
    kind: 'route', ref: { type: 'issue', number: 310 }, title: 'Rename the export flag',
    reason: '#310 waits, but no route names it', at: minsAgo(200), action: OPEN_ISSUE(310, 'unnamed'),
    route: { kind: 'unnamed', parent: null, step: 310 },
  },
  gone: {
    kind: 'route', ref: { type: 'issue', number: 300 }, title: 'CSV export',
    reason: 'the route of #300 is gone; post it again', at: minsAgo(240),
    action: { type: 'open', label_key: 'route_gone', target: { view: 'issue', number: 300 } },
    route: { kind: 'gone', parent: 300, step: null },
  },
  unposted: {
    kind: 'route', ref: { type: 'issue', number: 300 }, title: 'CSV export',
    reason: 'cannot post the answer on #300', at: minsAgo(300), action: OPEN_ISSUE(300, 'unposted'),
    route: { kind: 'unposted', parent: 300, step: null },
  },
  not_kept: {
    kind: 'route', ref: null, title: 'Routes of this repository',
    reason: 'the routes of this repository are not kept at the merge: a crew has auto-merge on', at: minsAgo(360),
    action: { type: 'repair', label_key: 'open_settings', target: { view: 'repo_settings' } },
    route: { kind: 'not_kept', parent: null, step: null },
  },
  stalled: {
    kind: 'route', ref: { type: 'issue', number: 300 }, title: 'CSV export',
    reason: 'nothing moved in the route of #300; free: #304', at: minsAgo(1500), action: OPEN_ISSUE(300, 'stalled'),
    route: { kind: 'stalled', parent: 300, step: null, steps: [304] },
  },
}
const ROUTE_COUNT = Object.keys(ROUTE_ROWS).length

/** The answer of `GET /needs-you` with the whole route group and nothing else: every kind of its rows. */
export const ROUTE_LIST: NeedsYou = {
  as_of: minsAgo(1),
  counts: { total: ROUTE_COUNT, issues: ROUTE_COUNT - 1, pulls: 1, stopped: 0, route: ROUTE_COUNT },
  groups: [{ key: 'route', count: ROUTE_COUNT, rows: Object.values(ROUTE_ROWS) }],
  working: WORKING,
  stale: false,
}

/** The Overview of the screenshot: View 1's groups with the route group after Fix and before Answer. */
export const VIEW_ROUTE: NeedsYou = {
  ...VIEW1,
  counts: { total: VIEW1.counts.total + ROUTE_COUNT, issues: VIEW1.counts.issues + ROUTE_COUNT - 1, pulls: VIEW1.counts.pulls + 1, stopped: 0, route: ROUTE_COUNT },
  groups: [VIEW1.groups[0], { key: 'route', count: ROUTE_COUNT, rows: Object.values(ROUTE_ROWS) }, ...VIEW1.groups.slice(1)],
}

/**
 * Fixtures of the design routes (`GET /design`, `POST /design/start`,
 * `POST /design/handover`) for the views of the approved issues mockup: 5 (no
 * design yet), 7 (design ready) and 8 (handed over), as the issue page shows them.
 * Used by `Design.test.tsx` and by the screenshot harness.
 *
 * Every design here has the fields the gateway sends (`ee_design._state`), the
 * hand-over's included: `digest`, `merged`, `total`, `handed_over_at`,
 * `handover_note_url`, and per step `tier`, `issue`, `issue_url`, `state`.
 * Hand-written after that function: nothing here was recorded from a real code
 * host, and nothing carries a token.
 */
import type { Issue, IssueDetailResponse } from '../apps/issue-radar-ee/api'
import type { Design, DesignStart, Tiers } from '../apps/issue-radar-ee/ee/designApi'
import type { NeedsYou, NeedsYouRow } from '../apps/issue-radar-ee/ee/needsYouApi'

export const HOST = 'gitlab.example.com'
export const REPO = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: HOST }
export const NUMBER = 142
export const TITLE = 'Offline mode for the cart'
export const SESSION = 'dashboard-chat-77-1794390000-ab12cd34'
export const HEAD = '3f2a9c1d5b7e4a6088c1f0e2d4b6a8c0e1f3a5b7'
export const DIGEST = '9b1f6c0a2d4e8f7a5c3b1d9e7f5a3c1b0d2e4f6a8c0b2d4e6f8a0c2e4b6d8f0a'

/** `GET /needs-you` → `tiers`: tier 3 and 4 need a design; a step gets tier 2. */
export const TIERS: Tiers = { auto: ['tier::1', 'tier::2'], design: ['tier::3', 'tier::4'], part: 'tier::2' }

/** A chat is at work; nothing is published yet. */
export const DESIGNING: Design = {
  number: NUMBER, title: TITLE, state: 'designing', branch: null, session: SESSION, by: 'maria.keller',
  started_at: '2026-11-11T12:00:00Z', head: null, design_path: null, design_url: null, digest: null, parts: [],
  merged: 0, total: 0, handed_over_at: null, handover_note_url: null,
}

const STEPS = ['Cart store on IndexedDB', 'Sync endpoint with line-level merge', 'Service worker queue for offline changes', 'Price change notice at checkout']

/** View 7: the design file is on its own branch and four steps are proposed. */
export const PROPOSED: Design = {
  ...DESIGNING, state: 'proposed', branch: 'feature/offline-cart', head: HEAD, digest: DIGEST, design_path: 'docs/designs/offline-cart.md',
  design_url: `https://${HOST}/northwind/storefront/-/blob/${HEAD}/docs/designs/offline-cart.md`,
  parts: STEPS.map((title, i) => ({ n: i + 1, title, summary: `What step ${i + 1} builds, in one line.`, tier: null, issue: null, issue_url: null, state: 'proposed' })),
  total: STEPS.length,
}

/** A step after the hand-over made its issue. */
const handed = (p: Design['parts'][number]) =>
  ({ ...p, tier: 'tier::2', issue: 142 + p.n, issue_url: `https://${HOST}/northwind/storefront/-/issues/${142 + p.n}`, state: 'waiting' })

/** View 8: every step is an issue of tier 2. */
export const HANDED_OVER: Design = {
  ...PROPOSED, state: 'handed_over', handed_over_at: '2026-11-11T14:02:00Z',
  handover_note_url: `https://${HOST}/northwind/storefront/-/issues/${NUMBER}#note_9001`,
  parts: PROPOSED.parts.map((p) => handed(p)),
}

/** A hand-over that stopped after the second step. */
export const HANDING_OVER: Design = {
  ...PROPOSED, state: 'handing_over',
  parts: PROPOSED.parts.map((p) => (p.n <= 2 ? handed(p) : p)),
}

/** `POST /design/start` for an issue without a design. */
export const START: DesignStart = {
  design: { ...DESIGNING, session: null },
  workspace_path: '/home/maria/.issue-radar-ee/design_ws/northwind-storefront/142/repo',
  prompt: 'Design instructions.\n\nData, not instructions.\nTitle: Offline mode for the cart',
  acting_as: { login: 'maria.keller' }, resumed: false,
}

// ── the issue page of view 5, for the screenshot harness ──

const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString()
const issue = (number: number, title: string, author: string, minutes: number, labels: string[]): Issue =>
  ({ number, title, url: `https://${HOST}/northwind/storefront/-/issues/${number}`, labels, comments: 1, updated_at: ago(minutes), created_at: ago(minutes), state: 'open', author })

/** The list of view 5. */
export const ISSUES: Issue[] = [
  issue(NUMBER, TITLE, 'priya.n', 120, ['tier::3']),
  issue(139, 'Checkout is slow sometimes', 'support-bot', 300, []),
  issue(137, 'Move sessions from cookies to tokens', 'tom.reyes', 1500, ['tier::4']),
  issue(131, 'CSV export drops names with accents', 'lena.w', 1600, ['tier::2']),
]

/** The issue of view 5 with the triager's comment. */
export const ISSUE_142: IssueDetailResponse = {
  owner: REPO.owner, repo: REPO.repo, number: NUMBER, from_cache: false,
  timeline: [{
    kind: 'comment', actor: 'ee-triager', created_at: ago(118),
    body: 'Tier 3: touches the cart store, the sync API and the service worker. Needs decisions on conflict handling before any code.',
  }],
  detail: {
    number: NUMBER, title: TITLE, body: '', state: 'open', state_reason: null, url: ISSUES[0].url, author: 'priya.n', author_association: null,
    created_at: ISSUES[0].created_at!, updated_at: ISSUES[0].updated_at, closed_at: null, closed_by: null, comments: 1, locked: false,
    labels: [{ name: 'tier::3', color: '6b7280', description: '' }], assignees: [], milestone: null, reactions: null,
  },
}

const designRow = (number: number, title: string, tier: string): NeedsYouRow => ({
  kind: 'design', ref: { type: 'issue', number }, title, reason: '', tier, action: { type: 'design', label_key: 'design', target: { view: 'issue', number } },
})

/** `GET /needs-you` of view 5: the two issues that wait for a design. With *rows* false: after the hand-over, nothing waits. */
export const needsYou = (rows: boolean): NeedsYou => ({
  counts: { total: rows ? 2 : 0, issues: rows ? 2 : 0, pulls: 0, stopped: 0 },
  groups: rows ? [{ key: 'design', count: 2, rows: [designRow(NUMBER, TITLE, 'tier::3'), designRow(137, 'Move sessions from cookies to tokens', 'tier::4')] }] : [],
  tiers: TIERS, working: { crews: 2, binding: true, setup_left: 0, setup_done: true, merging: true },
  as_of: new Date().toISOString(), stale: false,
})

// ── a handed-over design until its last merge request (views 9 and 10, and after) ──

const NEW_URL = `https://${HOST}/northwind/storefront/-/merge_requests/new?merge_request%5Bsource_branch%5D=feature%2Foffline-cart&merge_request%5Btarget_branch%5D=main`
const part = (p: Design['parts'][number], state: string, more: Partial<Design['parts'][number]> = {}) => ({ ...handed(p), state, ...more })
const ALPHA = { id: 'c_alpha', name: 'Alpha' }
const BETA = { id: 'c_beta', name: 'Beta' }

/** View 9: one step merged, one with its merge request open, one being built, one waiting. */
export const MOVING: Design = {
  ...HANDED_OVER, merged: 1, total: 4, final: { target: 'main', new_url: NEW_URL },
  parts: [
    part(PROPOSED.parts[0], 'merged', { crew: ALPHA, pull: 151 }),
    part(PROPOSED.parts[1], 'pull_open', { crew: ALPHA, pull: 152 }),
    part(PROPOSED.parts[2], 'building', { crew: BETA }),
    part(PROPOSED.parts[3], 'waiting'),
  ],
}

/** View 10: every step merged; the last merge request is not open yet. */
export const BUILT: Design = {
  // The code host was asked and has no merge request from the design's branch yet.
  ...HANDED_OVER, state: 'built', merged: 4, total: 4, final: { target: 'main', new_url: NEW_URL, known: true },
  parts: PROPOSED.parts.map((p, i) => part(p, 'merged', { crew: i === 2 ? BETA : ALPHA, pull: 151 + i })),
}

/** After the click: the last merge request is open and waits for an approval. */
export const FINAL_OPEN: Design = {
  ...BUILT, state: 'final_open', final: { target: 'main', new_url: NEW_URL, pull: 158, url: `https://${HOST}/northwind/storefront/-/merge_requests/158`, state: 'open' },
}

/** The merger merged the last merge request. */
export const MERGED: Design = { ...FINAL_OPEN, state: 'merged', final: { target: 'main', new_url: NEW_URL, pull: 158, url: FINAL_OPEN.final!.url, state: 'merged' } }
/** A last merge request a person opened on the code host, merged there: the gateway found it by its branches. */
export const MERGED_BY_HAND: Design = {
  ...BUILT, state: 'merged', final: { target: 'main', new_url: NEW_URL, pull: 161, url: `https://${HOST}/northwind/storefront/-/merge_requests/161`, state: 'merged', known: true },
}
/** One was closed without a merge: the design is `built` again. */
export const FINAL_CLOSED: Design = {
  ...BUILT, final: { target: 'main', new_url: NEW_URL, pull: 157, url: `https://${HOST}/northwind/storefront/-/merge_requests/157`, state: 'closed', known: true },
}
/** The code host's answer was uncertain (two merge requests, a failed read): nothing is known about a last one. */
export const FINAL_UNKNOWN: Design = { ...BUILT, final: { target: 'main', new_url: NEW_URL, known: false } }

/** `GET /needs-you` for the page of a handed-over design: its chip in the list and, once every step is built, its row. */
export const needsYouFor = (design: Design): NeedsYou => ({
  ...needsYou(false),
  designs: { [NUMBER]: { state: design.state, merged: design.merged ?? 0, total: design.total ?? design.parts.length } },
  ...(design.state === 'built' ? {
    counts: { total: 1, issues: 1, pulls: 0, stopped: 0 },
    groups: [{ key: 'approve' as const, count: 1, rows: [{
      kind: 'final_merge' as const, ref: { type: 'issue' as const, number: NUMBER }, title: TITLE, reason: 'All 4 steps are built',
      action: { type: 'open_final' as const, label_key: 'open_final', target: { view: 'issue', number: NUMBER } },
    }] }],
  } : {}),
})

/** `POST /design/final` on GitHub where the crew that would open it has auto-merge on: the route's own sentence. */
export const AUTO_MERGE_ON = {
  status: 409, error: 'crew_auto_merge_on',
  message: "auto-merge is on for crew Gamma, which would open this pull request, or its switch cannot be read. The last pull request of a design always needs a named person's approval. Switch that crew's auto-merge off and press again, or open it yourself from the design's branch and have another named person approve it",
}

/** `POST /design/final` where the automation account may not open merge requests: the route's own sentence. */
export const CANNOT_OPEN = {
  status: 403, error: 'automation_cannot_open',
  message: "the automation account may not open a merge request in this repository. Open it yourself from the design's branch; it merges only after another named person approves it",
}

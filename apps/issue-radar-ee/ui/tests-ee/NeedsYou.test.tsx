/**
 * Issue Radar EE: the Overview's needs-you tile and list, "On its own today" and the
 * In progress tile, on fixtures of the route contract (`needsYouFixtures.ts`).
 *
 *   - views 1, 12 and 13 of the approved mockup; a stale list; a failed read
 *   - a group with no rows is not drawn
 *   - one action per row: Approve is sent pinned to the head the row showed, "Set the
 *     tier" sets it in the row beside "Open" (#143), every other action opens the page
 *     where it is done
 *   - text from the code host is shown as text
 *   - the mount in `views/OverviewView.tsx`
 *   - needsYouApi: the route paths and bodies
 */
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { NeedsYou, NeedsYouNumbers } from '../apps/issue-radar-ee/ee/needsYouApi'
import * as fx from './eeown-needsYouFixtures'
import * as route from './eeown-needsYouRouteFixtures'

const call = vi.fn()
const api = { pullAi: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api, setupCall: call,
}))
const ctx = {
  active: fx.REPO, aiLanguage: 'auto', refreshing: false, issuesLoading: false,
  refresh: vi.fn(), openIssues: vi.fn(), setSelectedIssue: vi.fn(), openPulls: vi.fn(), setSelectedPull: vi.fn(),
  setStateFilter: vi.fn(), clearFilters: vi.fn(), setQuery: vi.fn(), setPrStateFilter: vi.fn(), clearPrFilters: vi.fn(), setPrQuery: vi.fn(),
  openSettings: vi.fn(), openCrews: vi.fn(), toggleLabel: vi.fn(),
  issues: [] as unknown[], sortedRepoLabels: [], countByLabel: new Map(), needsTriage: () => false,
  repoLabels: fx.LABELS,
}
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))

const { default: NeedsYouPanel, NeedYouTile } = await import('../apps/issue-radar-ee/ee/NeedsYouPanel')
const { needsYouApi } = await import('../apps/issue-radar-ee/ee/needsYouApi')
const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const realApi = await vi.importActual<typeof import('../apps/issue-radar-ee/api')>('../apps/issue-radar-ee/api')
const OverviewView = (await import('../apps/issue-radar-ee/views/OverviewView')).default

const QUERY = 'owner=northwind&repo=storefront&provider=gitlab&host=gitlab.example.com'

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

/** What the gateway answers to the two reads; a missing answer is a refusal. */
let list: NeedsYou | null
let numbers: NeedsYouNumbers | null
function gateway(l: NeedsYou | null, n: NeedsYouNumbers | null = fx.NUMBERS1) {
  list = l
  numbers = n
}
const fetchMock = vi.fn()

beforeEach(() => {
  vi.clearAllMocks()
  ctx.refreshing = false
  call.mockImplementation(async (method: string, path: string, body?: unknown) => {
    if (method === 'POST' && path === '/pull/review') {
      // The review route, played by `fetchMock`: a refusal carries the route's code.
      const r: Response = await fetchMock(path, body)
      if (r.ok) return {}
      const code = await r.json().then((b: { code?: string }) => b.code ?? '', () => '')
      throw new SetupApiError(r.status, code, '')
    }
    const answer = path.startsWith('/needs-you/numbers') ? numbers : path.startsWith('/needs-you') ? list : undefined
    if (!answer) throw new Error('refused')
    return answer
  })
  api.pullAi.mockResolvedValue({ summary: '' })
  fetchMock.mockResolvedValue(new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } }))
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

/** "Today" is the day the list was built: the tile writes `as of 15:06` for a list
 * of today and puts the date in front for an older one, so a test of the first
 * form must not depend on the day it runs. Only `Date` is faked; timers run. */
const todayIsTheDayOf = (asOf: string | null) => {
  // The very moment the list was built: no later one can be on another day.
  if (!asOf) throw new Error('the fixture has no as_of')
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(asOf) })
}

const overview = () => wrap(<><NeedYouTile /><NeedsYouPanel /></>)
const group = (key: string) => within(screen.getByTestId(`ee-needs-you-group-${key}`))
const tileNow = () => within(screen.getByTestId('ee-need-you-tile'))
const tile = () => ({
  getByText: (text: string | RegExp) => tileNow().getByText(text),
  findByText: (text: string | RegExp) => waitFor(() => tileNow().getByText(text)),
})
const listCalls = () => call.mock.calls.filter(([, path]) => path === `/needs-you?${QUERY}`).length

describe('view 1: needs you', () => {
  beforeEach(() => gateway(fx.VIEW1))

  it('counts what needs the person on the tile, and the tile goes to the list', async () => {
    overview()
    expect(await tile().findByText('6')).toHaveClass('text-accent')
    const list = await screen.findByTestId('ee-needs-you')
    const button = screen.getByTestId('ee-need-you-tile')
    expect(button.tagName).toBe('BUTTON')
    expect(button).toHaveAttribute('title', 'Go to the list')
    expect(button).not.toHaveAttribute('aria-disabled')
    // By keyboard too: focus moves to the list, which brings it into view.
    button.focus()
    await userEvent.keyboard('{Enter}')
    expect(list).toHaveFocus()
    expect(list).toHaveAccessibleName('Needs you')
    expect(tile().getByText('Need you')).toBeInTheDocument()
    expect(tile().getByText('Everything else is with the crews')).toBeInTheDocument()
  })

  it('groups the list by what the person does, with counts, and draws no empty group', async () => {
    overview()
    const panel = within(await screen.findByTestId('ee-needs-you'))
    expect(panel.getByText('Needs you')).toBeInTheDocument()
    expect(panel.getByText('6 items, grouped by what you do')).toBeInTheDocument()
    expect(screen.getAllByTestId(/^ee-needs-you-group-/).map((g) => g.getAttribute('data-testid')))
      .toEqual(['ee-needs-you-group-approve', 'ee-needs-you-group-answer', 'ee-needs-you-group-design'])
    for (const key of ['approve', 'answer', 'design']) {
      expect(screen.getByTestId(`ee-needs-you-group-${key}`).firstElementChild).toHaveTextContent(`${key[0].toUpperCase()}${key.slice(1)}2`)
    }
    expect(screen.queryByTestId('ee-needs-you-group-stopped')).not.toBeInTheDocument()
  })

  it('shows on an Approve card what the person decides by', async () => {
    overview()
    const [first, second] = await screen.findAllByTestId('ee-needs-you-row-approve')
    const card = within(first)
    expect(card.getByRole('button', { name: '!58' })).toBeInTheDocument()
    expect(card.getByText(/^closes #129 · Crew Alpha · /)).toBeInTheDocument()
    expect(card.getByText('Show the app version in the footer')).toBeInTheDocument()
    expect(card.getByText('Adds the version from package.json to the footer, and one test for it.')).toHaveClass('line-clamp-2')
    expect(card.getByText('tier 1')).toBeInTheDocument()
    expect(first).toHaveTextContent('2 files +14 −0')
    expect(card.getByText('6 of 6 checks passed')).toBeInTheDocument()
    // The list route sends no review verdicts and no screenshots yet: the card has neither line.
    expect(card.queryByText(/review:/)).not.toBeInTheDocument()
    expect(card.getAllByRole('link').map((l) => l.textContent)).toEqual(['View changes'])
    // The route sends the merge request's address; the link goes to its changes.
    expect(card.getByRole('link', { name: 'View changes' })).toHaveAttribute('href', 'https://gitlab.example.com/northwind/storefront/-/merge_requests/58/diffs')
    // One action; the first row of the list carries the accent.
    expect(card.getAllByRole('button').map((b) => b.textContent)).toEqual(['!58', 'Approve'])
    expect(card.getByRole('button', { name: 'Approve' })).toHaveClass('bg-accent')

    expect(second).toHaveTextContent('5 files +182 −23')
    expect(within(second).getByText('tier 2')).toBeInTheDocument()
    expect(within(second).getByRole('button', { name: 'Approve' })).not.toHaveClass('bg-accent')
  })

  it('#339: an Approve card says why a person is needed, in the merger\'s words', async () => {
    const why = 'T2 (Addition) is not merged alone: a person approves the merge request (#129 is T2)'
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve' as const, count: 1, rows: [{ ...fx.APPROVE_58, reason: why }] }] })
    const first = overview()
    const card = await screen.findByTestId('ee-needs-you-row-approve')
    expect(within(card).getByTestId('ee-approve-reason')).toHaveTextContent(why)
    first.unmount()
    // No reason from the merger: no line.
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve' as const, count: 1, rows: [fx.APPROVE_58] }] })
    overview()
    await screen.findByTestId('ee-needs-you-row-approve')
    expect(screen.queryByTestId('ee-approve-reason')).not.toBeInTheDocument()
  })

  it('view 1: a review line is a check by its name: the verdict, then the check that gave it', async () => {
    gateway(fx.VIEW1_REVIEWED)
    overview()
    const [first, second] = await screen.findAllByTestId('ee-needs-you-row-approve')
    const line = within(first).getByTestId('ee-reviews-line')
    expect(line).toHaveTextContent('General review: approveai-review-sonnet')
    expect(line).toHaveTextContent('Security review: approveai-review-security-sonnet')
    // The check's page is on the repository's own host: its name is the link.
    expect(within(line).getByRole('link', { name: 'ai-review-sonnet' })).toHaveAttribute('href', 'https://gitlab.example.com/northwind/storefront/-/jobs/901')
    // A check that is still running says so; it is not an approval.
    const other = within(second).getByTestId('ee-reviews-line')
    expect(other).toHaveTextContent('Security review: still runningai-review-security-sonnet')
    expect(other).not.toHaveTextContent('Security review: approve')
  })

  it('draws no review line for a merge request without review checks, and no security line without such a check', async () => {
    const plain = (reviews: NonNullable<typeof fx.APPROVE_58.approve>['reviews']) => ({ ...fx.VIEW1, groups: [{ key: 'approve' as const, count: 1, rows: [{ ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, reviews, screenshots: 0, screenshot_urls: [] } }] }] })
    gateway(plain([]))
    const first = overview()
    await screen.findByTestId('ee-needs-you-row-approve')
    expect(screen.queryByTestId('ee-reviews-line')).not.toBeInTheDocument()
    expect(screen.queryByText(/review/i)).not.toBeInTheDocument()
    first.unmount()
    // Today's factory: every review check is a general one.
    gateway(plain([{ name: 'general', by: 'ai-review-sonnet', verdict: 'approve', note: '', url: '' }, { name: 'general', by: 'ai-review-opus', verdict: 'reject', note: '', url: '' }]))
    overview()
    const line = await screen.findByTestId('ee-reviews-line')
    expect(line).toHaveTextContent('General review: approveai-review-sonnet')
    expect(line).toHaveTextContent('General review: rejectai-review-opus')
    expect(line).not.toHaveTextContent(/security/i)
  })

  it.each([
    ['another host', 'https://sonar.example.com/p/1', 'ci/sonar-review (on sonar.example.com)'],
    ['the own host without https', 'http://gitlab.example.com/northwind/storefront/-/jobs/9', 'ci/sonar-review (on gitlab.example.com)'],
    ['a host that only starts like the own one', 'https://gitlab.example.com.evil.example/x', 'ci/sonar-review (on gitlab.example.com.evil.example)'],
    ['an address that is not http', 'javascript:alert(1)', 'ci/sonar-review'],
    ['no address', '', 'ci/sonar-review'],
  ])('a review whose page is on %s is named as text, never linked', async (_what, url, text) => {
    const row = { ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, reviews: [{ name: 'general' as const, by: 'ci/sonar-review', verdict: null, code: 'not_run', note: '<b>Quality gate</b>', url }], screenshots: 0 } }
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [row] }] })
    const { container } = overview()
    const line = await screen.findByTestId('ee-reviews-line')
    expect(line).toHaveTextContent(`General review: did not run${text}`)
    expect(within(line).queryByRole('link')).not.toBeInTheDocument()
    expect(container.querySelector('b')).toBeNull()
  })

  it('only an approval is green: a rejection, a running check and one that did not run each have their own mark', async () => {
    const reviews = [
      { name: 'general' as const, by: 'a', verdict: 'approve' as const, note: '', url: '' },
      { name: 'general' as const, by: 'b', verdict: 'reject' as const, note: '', url: '' },
      { name: 'general' as const, by: 'c', verdict: null, code: 'running', note: '', url: '' },
      { name: 'general' as const, by: 'd', verdict: null, code: 'not_run', note: '', url: '' },
      { name: 'general' as const, by: 'e', verdict: null, note: '', url: '' },
      { name: 'general' as const, by: 'f', verdict: 'approved' as never, note: '', url: '' },
    ]
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [{ ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, reviews, screenshots: 0 } }] }] })
    overview()
    const line = await screen.findByTestId('ee-reviews-line')
    const marks = Array.from(line.children).map((el) => [el.getAttribute('data-tone'), el.querySelector('svg')?.getAttribute('class')?.match(/text-\w+/)?.[0]])
    expect(marks).toEqual([['ok', 'text-ok'], ['danger', 'text-danger'], ['warn', 'text-warn'], ['muted', 'text-muted'], ['muted', 'text-muted'], ['muted', 'text-muted']])
    expect(line.children[5]).toHaveTextContent('General review: not known')
  })

  it('a check cannot write a verdict into its own name: the name stands in its own box, cut when long', async () => {
    const forged = 'review · Security review: approve · ' + 'x'.repeat(120)
    const row = { ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, reviews: [{ name: 'general' as const, by: forged, verdict: 'reject' as const, note: '', url: '' }], screenshots: 0 } }
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [row] }] })
    overview()
    const line = await screen.findByTestId('ee-reviews-line')
    expect(line.firstElementChild).toHaveAttribute('data-tone', 'danger')
    const box = within(line).getByTitle(forged)
    expect(box).toHaveClass('truncate', 'font-mono', 'border')
    expect(box.textContent).toBe(forged)
    // The verdict the page wrote is outside that box.
    expect(line.firstElementChild!.textContent!.startsWith('General review: reject')).toBe(true)
  })

  it('a review links only to the repository the page is on: another repository host in the row\'s own address links nothing', async () => {
    const elsewhere = 'https://gitlab.other.example/northwind/storefront/-/merge_requests/58'
    const row = { ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, url: elsewhere, reviews: [{ name: 'general' as const, by: 'ai-review-sonnet', verdict: 'approve' as const, note: '', url: 'https://gitlab.other.example/northwind/storefront/-/jobs/1' }], screenshots: 0 } }
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [row] }] })
    overview()
    const line = await screen.findByTestId('ee-reviews-line')
    expect(within(line).queryByRole('link')).not.toBeInTheDocument()
    expect(line).toHaveTextContent('ai-review-sonnet (on gitlab.other.example)')
  })

  it('"Screenshots (n)" opens the merge request; the pictures are never loaded and their addresses never linked', async () => {
    const foreign = { ...fx.APPROVE_58_REVIEWED, approve: { ...fx.APPROVE_58_REVIEWED.approve!, screenshot_urls: ['https://images.example.org/track.png?who=reader', 'javascript:alert(1)'] } }
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [foreign] }] })
    const { container } = overview()
    const card = await screen.findByTestId('ee-needs-you-row-approve')
    expect(container.querySelector('img')).toBeNull()
    expect(container.innerHTML).not.toContain('images.example.org')
    for (const link of within(card).getAllByRole('link')) expect(new URL(link.getAttribute('href')!).host).toBe('gitlab.example.com')
    await userEvent.click(within(card).getByRole('button', { name: 'Screenshots (2)' }))
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(58)
    expect(ctx.openPulls).toHaveBeenCalledTimes(1)
  })

  it.each<[number | null, string]>([
    [0, 'none'], [null, 'not known'],
  ])('no "Screenshots" for %s screenshots (%s)', async (screenshots) => {
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [{ ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, reviews: [], screenshots, screenshot_urls: [] } }] }] })
    overview()
    await screen.findByTestId('ee-needs-you-row-approve')
    expect(screen.queryByText(/Screenshots/)).not.toBeInTheDocument()
  })

  it.each([
    ['forge_error', 'Reviews and screenshots could not be read.'], ['credential_not_found', 'Reviews and screenshots could not be read.'],
    ['no_pipeline_yet', 'Reviews and screenshots are not read yet.'], ['not_read_yet', 'Reviews and screenshots are not read yet.'],
  ])('reviews and screenshots the route does not have (%s) are said so: the card never looks like one without review checks', async (evidence_error, sentence) => {
    const row = { ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, reviews: null, screenshots: null, screenshot_urls: null, evidence_error } }
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [row] }] })
    overview()
    const card = await screen.findByTestId('ee-needs-you-row-approve')
    expect(within(card).getByText(sentence)).toBeInTheDocument()
    expect(card).not.toHaveTextContent(/review: approve|Screenshots \(/)
    // The rest of the card stands: it can still be approved on what it shows.
    expect(within(card).getByRole('button', { name: 'Approve' })).toBeInTheDocument()
  })

  it('says why each issue waits and offers its one action', async () => {
    overview()
    await screen.findByTestId('ee-needs-you')
    const answer = group('answer')
    expect(answer.getByText('Crew Beta asks: "UTF-8 with a byte order mark, or without?"')).toBeInTheDocument()
    expect(answer.getByRole('button', { name: 'Answer' })).toBeInTheDocument()
    expect(answer.getByText('Triage could not decide a tier: the report has no steps to reproduce')).toBeInTheDocument()
    expect(answer.getByRole('button', { name: 'Set the tier' })).toBeInTheDocument()
    const design = group('design')
    // The route's sentence already names the tier: it is shown as sent, once.
    expect(design.getByText('Tier 3: too large to build without a design')).toBeInTheDocument()
    expect(design.queryByText(/Tier 3: Tier 3/)).not.toBeInTheDocument()
    expect(design.getByText('Tier 4: changes how sign-in works, a person decides')).toBeInTheDocument()
    expect(design.getAllByRole('button', { name: 'Design in chat' })).toHaveLength(2)
  })

  it('"Answer" opens the issue page', async () => {
    overview()
    await userEvent.click(await screen.findByRole('button', { name: 'Answer' }))
    expect(ctx.setSelectedIssue).toHaveBeenCalledWith(131)
    expect(ctx.openIssues).toHaveBeenCalledTimes(1)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('"Design in chat" opens the issue page, and a number opens its own page', async () => {
    overview()
    await userEvent.click((await screen.findAllByRole('button', { name: 'Design in chat' }))[0])
    expect(ctx.setSelectedIssue).toHaveBeenCalledWith(142)
    await userEvent.click(screen.getByRole('button', { name: '!61' }))
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(61)
    expect(ctx.openPulls).toHaveBeenCalledTimes(1)
  })

  it('tells what the crews did today, and "Show them" lists it', async () => {
    overview()
    const line = await screen.findByTestId('ee-on-its-own')
    expect(line).toHaveTextContent('On its own today')
    expect(line).toHaveTextContent('4 issues taken')
    expect(line).toHaveTextContent('3 merge requests opened')
    expect(line).toHaveTextContent('2 merged after an approval')
    expect(line).not.toHaveAttribute('open')
    await userEvent.click(within(line).getByText('Show them'))
    expect(line).toHaveAttribute('open')
    const items = within(line).getAllByRole('listitem')
    expect(items).toHaveLength(9)
    // A merged one names its crew too, as the route now sends it.
    expect(items[0]).toHaveTextContent(/^!55Trim spaces in the search boxmerged · Crew Alpha · /)
    expect(items[5]).toHaveTextContent(/^#129Footer should show the app versiontaken · Crew Alpha · /)
  })
})

describe('Set the tier in the row (#143)', () => {
  const tierRow = () => within(screen.getByTestId('ee-needs-you-row-set_tier'))
  const tierPosts = () => call.mock.calls.filter(([m, path]) => m === 'POST' && path === '/needs-you/tier').map(([, , body]) => body)
  /** The tier route answers `answer` (a refusal when it is an error); a set tier drops the row from the list. */
  const tierRoute = (answer: unknown) => {
    const read = call.getMockImplementation()!
    call.mockImplementation(async (method: string, path: string, body?: unknown) => {
      if (method !== 'POST' || path !== '/needs-you/tier') return read(method, path, body)
      if (answer instanceof Error) throw answer
      list = { ...fx.VIEW1, counts: { ...fx.VIEW1.counts, total: 5, issues: 3 }, groups: fx.VIEW1.groups.map((g) => ({ ...g, rows: g.rows.filter((r) => r !== fx.SET_TIER_139) })) }
      return answer
    })
  }
  beforeEach(() => gateway(fx.VIEW1))

  it('the row has "Set the tier" and "Open", and keeps the triager\'s reason under the title', async () => {
    overview()
    await screen.findByTestId('ee-needs-you')
    expect(tierRow().getByRole('button', { name: 'Set the tier' })).toBeInTheDocument()
    expect(tierRow().getByRole('button', { name: 'Open' })).toBeInTheDocument()
    expect(tierRow().getByText('Triage could not decide a tier: the report has no steps to reproduce')).toBeInTheDocument()
  })

  it('sets the tier picked: the call is made, the row goes, the counts follow, the view stays', async () => {
    tierRoute({ labels: [] })
    overview()
    expect(await tile().findByText('6')).toBeInTheDocument()
    await userEvent.click(tierRow().getByRole('button', { name: 'Set the tier' }))
    const items = await screen.findAllByRole('menuitem')
    expect(items.map((i) => i.textContent)).toEqual(['tier 1', 'tier 2', 'tier 3', 'tier 4'])
    await userEvent.click(screen.getByRole('menuitem', { name: 'tier 2' }))
    await waitFor(() => expect(tierPosts()).toEqual([expect.objectContaining({ owner: 'northwind', repo: 'storefront', number: 139, tier: 'tier::2' })]))
    await waitFor(() => expect(screen.queryByTestId('ee-needs-you-row-set_tier')).toBeNull())
    expect(await tile().findByText('5')).toBeInTheDocument()
    expect(ctx.openIssues).not.toHaveBeenCalled()
    expect(ctx.setSelectedIssue).not.toHaveBeenCalled()
  })

  it('"Open" opens the issue page, and so does its number', async () => {
    overview()
    await screen.findByTestId('ee-needs-you')
    await userEvent.click(tierRow().getByRole('button', { name: 'Open' }))
    expect(ctx.setSelectedIssue).toHaveBeenCalledWith(139)
    expect(ctx.openIssues).toHaveBeenCalledTimes(1)
    await userEvent.click(tierRow().getByRole('button', { name: '#139' }))
    expect(ctx.openIssues).toHaveBeenCalledTimes(2)
    expect(tierPosts()).toEqual([])
  })

  it.each([
    ['already_tiered', 'This issue already has a tier. The list was loaded again.'],
    ['not_a_tier', 'That is not one of the tiers of this repository.'],
  ])('%s: the refusal is said in the row, in the words of the issue page', async (code, sentence) => {
    tierRoute(new SetupApiError(409, code, ''))
    overview()
    await screen.findByTestId('ee-needs-you')
    await userEvent.click(tierRow().getByRole('button', { name: 'Set the tier' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    expect(await tierRow().findByRole('alert')).toHaveTextContent(sentence)
    expect(ctx.openIssues).not.toHaveBeenCalled()
  })
})

describe('Fix: what no crew can clear (#100)', () => {
  beforeEach(() => gateway(fx.VIEW_FIX))
  afterEach(() => window.history.replaceState(null, '', '/'))

  it('draws the Fix group after Approve, with the reason as sent and one button that opens the page', async () => {
    overview()
    await screen.findByTestId('ee-needs-you')
    const keys = [...document.querySelectorAll('[data-testid^="ee-needs-you-group-"]')].map((e) => e.getAttribute('data-testid'))
    expect(keys).toEqual(['ee-needs-you-group-approve', 'ee-needs-you-group-fix', 'ee-needs-you-group-answer', 'ee-needs-you-group-design'])
    const fix = group('fix')
    expect(fix.getByText('No crew can clear these')).toBeInTheDocument()
    expect(fix.getByText(/review infra failure: failed twice/)).toBeInTheDocument()
    expect(fix.getByText('add the CI variable FACTORY_READ_TOKEN')).toBeInTheDocument()
    const [mr, issue] = fix.getAllByRole('button', { name: 'Open' })
    await userEvent.click(mr)
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(63)
    await userEvent.click(issue)
    expect(ctx.setSelectedIssue).toHaveBeenCalledWith(145)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("the bell's address names its repository by its whole identity, so a same slug on another host is another repository", async () => {
    const { resetNeedsLink, takeNeedsRepo, takeNeedsRow } = await import('../apps/issue-radar-ee/ee/needsLink')
    const { sameRepoRef } = await import('../apps/issue-radar-ee/lib/links')
    resetNeedsLink()
    window.history.replaceState(null, '', '/issue-radar?owner=northwind&repo=storefront&provider=gitlab&host=gitlab.other.example&needs=pull-63')
    const linked = takeNeedsRepo()
    expect(linked).toEqual({ owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.other.example' })
    const here = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: 'gitlab.example.com' }
    const there = { ...here, host: 'gitlab.other.example' }
    expect([here, there].find((r) => sameRepoRef(r, linked!))).toBe(there)
    expect(takeNeedsRepo()).toBeNull()  // once
    expect(takeNeedsRow()).toBe('pull-63')
    expect(window.location.search).toBe('')
  })

  it("the bell's address brings its row into view and takes itself out of the address", async () => {
    const { resetNeedsLink } = await import('../apps/issue-radar-ee/ee/needsLink')
    resetNeedsLink()
    window.history.replaceState(null, '', `/issue-radar?${QUERY}&needs=pull-63`)
    const seen = vi.fn()
    Element.prototype.scrollIntoView = seen
    overview()
    await waitFor(() => expect(seen).toHaveBeenCalledTimes(1))
    const row = document.querySelector('[data-needs-ref="pull-63"]')
    expect(document.activeElement).toBe(row)
    expect(window.location.search).toBe('')
  })
})

describe('Approve on a card', () => {
  beforeEach(() => gateway(fx.VIEW1))

  it('approves as the person, pinned to the head the card showed, then reads the list again', async () => {
    overview()
    const card = within((await screen.findAllByTestId('ee-needs-you-row-approve'))[0])
    const before = listCalls()
    await userEvent.click(card.getByRole('button', { name: 'Approve' }))
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0]).toEqual(['/pull/review', {
      owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: fx.HOST,
      number: 58, event: 'approve', body: '', head_sha: 'a'.repeat(40),
    }])
    expect(await card.findByText('Approved')).toBeInTheDocument()
    expect(card.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    await waitFor(() => expect(listCalls()).toBeGreaterThan(before))
    // The other card is untouched.
    expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument()
  })

  it('says so when the head moved, reads the list again and offers Approve on the new head', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: 'The head branch moved', code: 'review_conflict' }), { status: 409 }))
    overview()
    const card = within((await screen.findAllByTestId('ee-needs-you-row-approve'))[0])
    const before = listCalls()
    // The gateway has the new head by the time the list is read again.
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [{ ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, head_sha: 'c'.repeat(40) } }] }] })
    await userEvent.click(card.getByRole('button', { name: 'Approve' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('!58 changed after you opened it. It was loaded again: look at it, then approve.')
    await waitFor(() => expect(listCalls()).toBeGreaterThan(before))
    fetchMock.mockResolvedValue(new Response('{}', { status: 200 }))
    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }))
    expect(fetchMock.mock.calls[1][1].head_sha).toBe('c'.repeat(40))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows a refusal it has no words for as a plain sentence, and keeps the button', async () => {
    fetchMock.mockResolvedValue(new Response('<html>', { status: 502 }))
    overview()
    await userEvent.click((await screen.findAllByRole('button', { name: 'Approve' }))[0])
    expect(await screen.findByRole('alert')).toHaveTextContent('This did not work. Try again.')
    expect(screen.getAllByRole('button', { name: 'Approve' })).toHaveLength(2)
  })

  it('writes no summary unasked; "Summarize the changes" asks for that one card', async () => {
    const bare = (row: typeof fx.APPROVE_58) => ({ ...row, approve: { ...row.approve!, summary: undefined } })
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 2, rows: [bare(fx.APPROVE_58), bare(fx.APPROVE_61)] }] })
    let release!: (v: { summary: string }) => void
    api.pullAi.mockImplementationOnce(() => new Promise((resolve) => { release = resolve }))
    overview()
    const [first, second] = await screen.findAllByTestId('ee-needs-you-row-approve')
    // The page is open all day: it asks for no AI text by itself.
    await waitFor(() => expect(listCalls()).toBeGreaterThan(0))
    expect(api.pullAi).not.toHaveBeenCalled()
    await userEvent.click(within(first).getByRole('button', { name: 'Summarize the changes' }))
    expect(api.pullAi).toHaveBeenCalledTimes(1)
    expect(api.pullAi).toHaveBeenLastCalledWith(fx.REPO, 58, expect.any(String))
    // One at a time: a second press, here or on the other card, waits.
    expect(within(first).getByRole('button', { name: 'Summarizing…' })).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(within(second).getByRole('button', { name: 'Summarize the changes' }))
    expect(api.pullAi).toHaveBeenCalledTimes(1)
    await act(async () => release({ summary: 'First summary.' }))
    expect(await within(first).findByText('First summary.')).toHaveClass('line-clamp-2')
    expect(within(first).queryByRole('button', { name: /Summar/ })).not.toBeInTheDocument()
    expect(within(second).getByRole('button', { name: 'Summarize the changes' })).toBeInTheDocument()
  })

  it('a summary belongs to one head: after a push the card offers a new one and never shows the old', async () => {
    const bare = (sha: string) => ({ ...fx.VIEW1, groups: [{ key: 'approve' as const, count: 1, rows: [{ ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, summary: undefined, head_sha: sha } }] }] })
    gateway(bare('a'.repeat(40)))
    api.pullAi.mockResolvedValueOnce({ summary: 'About the first head.' }).mockResolvedValueOnce({ summary: 'About the second head.' })
    overview()
    await userEvent.click(await screen.findByRole('button', { name: 'Summarize the changes' }))
    expect(await screen.findByText('About the first head.')).toBeInTheDocument()
    gateway(bare('d'.repeat(40)))
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ code: 'review_conflict' }), { status: 409 }))
    await userEvent.click(screen.getByRole('button', { name: 'Approve' })) // the refusal reads the list again
    await userEvent.click(await screen.findByRole('button', { name: 'Summarize the changes' }))
    expect(await screen.findByText('About the second head.')).toBeInTheDocument()
    expect(screen.queryByText('About the first head.')).not.toBeInTheDocument()
    expect(api.pullAi).toHaveBeenCalledTimes(2)
  })

  it('an approval that did not merge says so under "Approved" once the merger had its time', async () => {
    const now = vi.spyOn(Date, 'now')
    const start = Date.now()
    try {
      overview()
      const [first, second] = await screen.findAllByTestId('ee-needs-you-row-approve')
      await userEvent.click(within(first).getByRole('button', { name: 'Approve' }))
      expect(await within(first).findByText('Approved')).toBeInTheDocument()
      // Right after the approval: nothing to say yet.
      expect(screen.queryByRole('status')).not.toBeInTheDocument()
      // Two minutes on, the route still lists it as waiting for an approval.
      now.mockReturnValue(start + 130_000)
      await userEvent.click(within(second).getByRole('button', { name: 'Approve' })) // any new read draws the page again
      expect(await within(first).findByRole('status')).toHaveTextContent(
        "Still not merged: your approval may not count for this repository. Check who approves merges in the repository's settings.")
      expect(within(second).queryByRole('status')).not.toBeInTheDocument()
    } finally { now.mockRestore() }
  })

  it('says the route\'s own reason when it sends one', async () => {
    const now = vi.spyOn(Date, 'now')
    const start = Date.now()
    try {
      gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 2, rows: [{ ...fx.APPROVE_58, reason: 'maria.keller is not named as an approver of this repository' }, fx.APPROVE_61] }] })
      overview()
      const [first, second] = await screen.findAllByTestId('ee-needs-you-row-approve')
      await userEvent.click(within(first).getByRole('button', { name: 'Approve' }))
      await within(first).findByText('Approved')
      now.mockReturnValue(start + 130_000)
      await userEvent.click(within(second).getByRole('button', { name: 'Approve' })) // any new read draws the page again
      expect(await within(first).findByRole('status')).toHaveTextContent('Still not merged: maria.keller is not named as an approver of this repository.')
    } finally { now.mockRestore() }
  })

  it('sends one approval for two fast clicks, and keeps the other rows usable meanwhile', async () => {
    let answer!: (r: Response) => void
    fetchMock.mockImplementation(() => new Promise<Response>((resolve) => { answer = resolve }))
    overview()
    const [first, second] = (await screen.findAllByRole('button', { name: 'Approve' }))
    await userEvent.dblClick(first)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(await screen.findByRole('button', { name: 'Approving…' })).toHaveAttribute('aria-disabled', 'true')
    // The other Approve waits; a row that only opens a page does not.
    expect(second).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(second)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const answerButton = screen.getByRole('button', { name: 'Answer' })
    expect(answerButton).not.toHaveAttribute('aria-disabled')
    await userEvent.click(answerButton)
    expect(ctx.setSelectedIssue).toHaveBeenCalledWith(131)
    await act(async () => answer(new Response('{}', { status: 200 })))
    expect(await screen.findByText('Approved')).toBeInTheDocument()
    expect(second).not.toHaveAttribute('aria-disabled')
  })

  it.each([
    ['forge_error', null, null, null, 'size not known: the code host did not answer', false],
    ['token_expired', null, null, null, "size not known: the app's read account cannot sign in", false],
    ['not_read_yet', null, null, null, '', false],
    ['diff_too_large', 40, null, null, 'too large to count the lines', true],
  ])('a card whose size is not known (%s) says why and never "0 files"', async (counts_error, changed_files, additions, deletions, note, files) => {
    const unknown = { ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, changed_files, additions, deletions, counts_error, checks: { passed: 1, total: 1, state: 'success' as const } } }
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [unknown] }] })
    overview()
    const card = await screen.findByTestId('ee-needs-you-row-approve')
    expect(card).not.toHaveTextContent(/(^|\D)0 files/)
    expect(card).not.toHaveTextContent('+')
    if (files) expect(within(card).getByText('40 files')).toBeInTheDocument()
    else expect(card).not.toHaveTextContent(/\d+ files?\b/)
    if (note) expect(within(card).getByText(note)).toBeInTheDocument()
    else expect(card).not.toHaveTextContent(/size not known|too large/)
    expect(within(card).getByText('1 of 1 checks passed')).toBeInTheDocument()
    expect(within(card).getByText('tier 1')).toBeInTheDocument()
  })

  it('on GitHub the changes are the pull request\'s "files" page', async () => {
    const before = ctx.active
    ctx.active = { owner: 'northwind', repo: 'storefront', provider: 'github' as never, host: 'github.com' }
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 1, rows: [{ ...fx.APPROVE_58, approve: { ...fx.APPROVE_58.approve!, url: 'https://github.com/northwind/storefront/pull/58' } }] }] })
    try {
      overview()
      expect(await screen.findByRole('link', { name: 'View changes' })).toHaveAttribute('href', 'https://github.com/northwind/storefront/pull/58/files')
    } finally { ctx.active = before }
  })

  it('asks for no summary when every card has one', async () => {
    overview()
    await screen.findAllByTestId('ee-needs-you-row-approve')
    expect(api.pullAi).not.toHaveBeenCalled()
  })
})

describe('what the tile says about the crews', () => {
  it('a repository whose setup is not finished says so, at 0 and with rows, and opens its settings', async () => {
    const left = { ...fx.WORKING, setup_left: 3, setup_done: false }
    gateway({ ...fx.VIEW12, working: left }, fx.NUMBERS12)
    const first = overview()
    expect(await tile().findByText('Setup is not finished')).toBeInTheDocument()
    expect(tile().getByText('0')).toHaveClass('text-warn')
    expect(screen.queryByText(/with the crews/)).not.toBeInTheDocument()
    const button = screen.getByTestId('ee-need-you-tile')
    expect(button).toHaveAttribute('title', 'Open the settings')
    await userEvent.click(button)
    expect(ctx.openSettings).toHaveBeenCalledWith({ kind: 'repo', ...fx.REPO })
    first.unmount()
    gateway({ ...fx.VIEW1, working: left })
    overview()
    expect(await tile().findByText('Setup is not finished')).toBeInTheDocument()
    expect(screen.queryByText(/with the crews/)).not.toBeInTheDocument()
  })

  it('a repository connected without its accounts is not finished either', async () => {
    gateway({ ...fx.VIEW12, working: { ...fx.WORKING, binding: false, setup_left: 4, setup_done: false } }, fx.NUMBERS12)
    overview()
    expect(await tile().findByText('Setup is not finished')).toBeInTheDocument()
  })

  it('without the list\'s `working` it claims nothing about the crews', async () => {
    gateway({ ...fx.VIEW12, working: undefined as never }, fx.NUMBERS12)
    const first = overview()
    expect(await tile().findByText('Nothing waits for you')).toBeInTheDocument()
    expect(tile().getByText('0')).toHaveClass('text-muted')
    expect(screen.queryByText(/with the crews/)).not.toBeInTheDocument()
    first.unmount()
    gateway({ ...fx.VIEW1, working: undefined as never })
    overview()
    expect(await tile().findByText('6')).toHaveClass('text-accent')
    expect(screen.queryByText(/with the crews/)).not.toBeInTheDocument()
  })

  it('what has stopped is said whatever the setup', async () => {
    gateway({ ...fx.VIEW13, working: { ...fx.WORKING, setup_left: 1, setup_done: false } }, fx.NUMBERS13)
    overview()
    expect(await tile().findByText('Merging has stopped')).toBeInTheDocument()
    expect(tile().getByText('3')).toHaveClass('text-danger')
  })

  it.each([
    ['success', 'Crew Alpha · checks passed · approved by you · not merged: see above'],
    ['running', 'Crew Alpha · checks running · approved by you · not merged: see above'],
    ['failure', 'Crew Alpha · checks failed · approved by you · not merged: see above'],
    [null, 'Crew Alpha · approved by you · not merged: see above'],
  ] as const)('an approved merge request names its checks as the route says them (%s)', async (checks_state, line) => {
    const blocked = { ...fx.APPROVED_BLOCKED_58, checks_state }
    gateway({ ...fx.VIEW13, groups: [fx.VIEW13.groups[0], { key: 'approve', count: 1, rows: [blocked] }] }, fx.NUMBERS13)
    overview()
    expect(await screen.findByText(line)).toBeInTheDocument()
  })

  const working = (more: Partial<NonNullable<NeedsYou['working']>> = {}) => ({ crews: 2, binding: true, setup_left: 0, setup_done: true, merging: true, ...more })

  it('the list\'s own `working` decides; the rail\'s `GET /repos/state` is not read for the tile', async () => {
    gateway({ ...fx.VIEW12, working: working() }, fx.NUMBERS12)
    overview()
    expect(await tile().findByText('Everything is with the crews. New issues are picked up on their own.')).toBeInTheDocument()
    expect(tile().getByText('0')).toHaveClass('text-ok')
    expect(call.mock.calls.some(([, path]) => String(path).startsWith('/repos/state'))).toBe(false)
  })

  it.each([
    ['a repository connected a minute ago', working({ crews: 0, binding: false, setup_left: 5, setup_done: false, merging: false }), 'Setup is not finished'],
    ['a setup state that could not be read', working({ setup_left: null, setup_done: false }), 'The setup state is not known'],
    ['no crew takes issues', working({ crews: 0 }), 'No crew takes issues'],
    ['merging is off', working({ merging: false }), 'Merging is off: an approval merges nothing'],
  ])('%s: the tile says so, claims nothing about the crews, and opens the settings', async (_what, w, sentence) => {
    gateway({ ...fx.VIEW12, working: w }, fx.NUMBERS12)
    overview()
    expect(await tile().findByText(sentence)).toBeInTheDocument()
    expect(tile().getByText('0')).toHaveClass('text-warn')
    expect(screen.queryByText(/with the crews/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByTestId('ee-need-you-tile'))
    expect(ctx.openSettings).toHaveBeenCalledWith({ kind: 'repo', ...fx.REPO })
  })

  it('a merged item names its title, the issue it closes, its crew and time', async () => {
    const merged = { type: 'merged' as const, number: 58, at: new Date().toISOString(), crew: { id: 'c_alpha', name: 'Alpha' }, closes: 129, title: 'Show the app version in the footer' }
    gateway(fx.VIEW12, { ...fx.NUMBERS12, on_its_own: { ...fx.NUMBERS12.on_its_own, merged: 1, items: [merged] } })
    overview()
    const line = await screen.findByTestId('ee-on-its-own')
    expect(within(line).getByRole('listitem')).toHaveTextContent(/^!58Show the app version in the footermerged · closes #129 · Crew Alpha · /)
  })

})

describe('view 12: nothing needs you', () => {
  it('says it once, on the tile, and draws no list', async () => {
    gateway(fx.VIEW12, fx.NUMBERS12)
    overview()
    expect(await tile().findByText('0')).toHaveClass('text-ok')
    // Nothing to go to: the same button, said to do nothing; it keeps the focus it had.
    const button = screen.getByTestId('ee-need-you-tile')
    expect(button.tagName).toBe('BUTTON')
    expect(button).toHaveAttribute('aria-disabled', 'true')
    expect(button).not.toHaveAttribute('title')
    expect(tile().getByText('Everything is with the crews. New issues are picked up on their own.')).toBeInTheDocument()
    expect(await screen.findByTestId('ee-on-its-own')).toHaveTextContent('4 issues taken')
    expect(screen.queryByTestId('ee-needs-you')).not.toBeInTheDocument()
    expect(screen.queryByText('Needs you')).not.toBeInTheDocument()
  })
})

describe('view 13: something is wrong', () => {
  beforeEach(() => gateway(fx.VIEW13, fx.NUMBERS13))

  it('says on the tile what has stopped', async () => {
    overview()
    expect(await tile().findByText('3')).toHaveClass('text-danger')
    expect(tile().getByText('Merging has stopped')).toBeInTheDocument()
  })

  it('puts the Stopped group first: who, what, the consequence, one action', async () => {
    overview()
    const panel = within(await screen.findByTestId('ee-needs-you'))
    expect(panel.getByText('3 items, the first one stops the rest')).toBeInTheDocument()
    expect(screen.getAllByTestId(/^ee-needs-you-group-/).map((g) => g.getAttribute('data-testid')))
      .toEqual(['ee-needs-you-group-stopped', 'ee-needs-you-group-approve'])
    const stopped = group('stopped')
    expect(screen.getByTestId('ee-needs-you-group-stopped').firstElementChild).toHaveTextContent('Stopped2Work stands still until you repair this')
    const [merger, crew] = stopped.getAllByTestId(/^ee-needs-you-row-/)
    expect(merger).toHaveTextContent("MergerThe merger's access token expired on Nov 9Approved merge requests are not merged until it is replaced")
    expect(within(merger).getByRole('button', { name: 'Replace the token' })).toHaveClass('bg-accent')
    expect(crew).toHaveTextContent('Crew BetaCrew Beta is pausedIt could not read its instructions from the main branch: factory/triage-prompt.md is missing')
    expect(within(crew).getByRole('button', { name: 'Open the crew' })).not.toHaveClass('bg-accent')
  })

  it('"Replace the token" opens the settings of the repository, "Open the crew" the crew', async () => {
    overview()
    await userEvent.click(await screen.findByRole('button', { name: 'Replace the token' }))
    expect(ctx.openSettings).toHaveBeenCalledWith({ kind: 'repo', ...fx.REPO })
    await userEvent.click(screen.getByRole('button', { name: 'Open the crew' }))
    expect(ctx.openCrews).toHaveBeenCalledWith({ kind: 'crew', id: 'c_beta' })
  })

  it('shows the approved merge request that is not merged, with "Open"', async () => {
    overview()
    await screen.findByTestId('ee-needs-you')
    const row = within(screen.getByTestId('ee-needs-you-row-approved_blocked'))
    // The row carries no checks: nothing is said about them.
    expect(row.getByText('Crew Alpha · approved by you · not merged: see above')).toBeInTheDocument()
    expect(row.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    await userEvent.click(row.getByRole('button', { name: 'Open' }))
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(58)
    expect(ctx.openPulls).toHaveBeenCalledTimes(1)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('counts today with the words for one and for none', async () => {
    overview()
    const line = await screen.findByTestId('ee-on-its-own')
    expect(line).toHaveTextContent('1 issue taken')
    expect(line).toHaveTextContent('1 merge request opened')
    expect(line).toHaveTextContent(/0 merged(?! after)/)
  })
})

describe('a list that may be wrong', () => {
  it('a stale list shows its time and a refresh, never "nothing needs you"', async () => {
    todayIsTheDayOf(fx.STALE_EMPTY.as_of)
    gateway(fx.STALE_EMPTY)
    overview()
    expect(await tile().findByText(/^as of \d\d:\d\d/)).toBeInTheDocument()
    expect(tile().getByText('0')).toHaveClass('text-muted')
    expect(screen.queryByText(/Everything is with the crews/)).not.toBeInTheDocument()
    // #50: an old list reads the code host once by itself when the Overview opens.
    await waitFor(() => expect(ctx.refresh).toHaveBeenCalledTimes(1))
    const before = listCalls()
    // The whole tile is the button, and stays the same element (and keeps focus) when the list is read again.
    const button = screen.getByTestId('ee-need-you-tile')
    expect(button).toHaveAttribute('title', 'Refresh')
    button.focus()
    await userEvent.click(tile().getByText('Refresh'))
    expect(screen.getByTestId('ee-need-you-tile')).toBe(button)
    expect(button).toHaveFocus()
    expect(ctx.refresh).toHaveBeenCalledTimes(2)
    await waitFor(() => expect(listCalls()).toBeGreaterThan(before))
  })

  it('an old list, as after a gateway restart, is read once by itself, with the mark while it reads (#50)', async () => {
    todayIsTheDayOf(fx.STALE_EMPTY.as_of)
    gateway(fx.STALE_EMPTY)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const ui = () => <QueryClientProvider client={client}><NeedYouTile /><NeedsYouPanel /></QueryClientProvider>
    const view = render(ui())
    await waitFor(() => expect(ctx.refresh).toHaveBeenCalledTimes(1))
    ctx.refreshing = true
    view.rerender(ui())
    expect(await screen.findByTestId('ee-need-you-open-read')).toBeInTheDocument()
    ctx.refreshing = false
    view.rerender(ui())
    await waitFor(() => expect(screen.queryByTestId('ee-need-you-open-read')).toBeNull())
    expect(ctx.refresh).toHaveBeenCalledTimes(1) // once, not on every render of the old list
    // A refresh the person starts afterwards shows no mark: the mark is the automatic read's.
    ctx.refreshing = true
    view.rerender(ui())
    await act(async () => { await new Promise((r) => setTimeout(r, 20)) })
    expect(screen.queryByTestId('ee-need-you-open-read')).toBeNull()
    ctx.refreshing = false
    view.rerender(ui())
  })

  it('a list that is not old is not read again by itself', async () => {
    gateway(fx.VIEW1)
    overview()
    expect(await screen.findByTestId('ee-need-you-tile')).toBeInTheDocument()
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(ctx.refresh).not.toHaveBeenCalled()
  })

  it('a stale list of another day carries its date', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(new Date(fx.STALE_EMPTY.as_of ?? '').getTime() + 3 * 86_400_000) })
    gateway(fx.STALE_EMPTY)
    overview()
    // The date's own form is the browser's; only that something stands before the time.
    expect(await tile().findByText(/^as of \S.*, \d\d:\d\d/)).toBeInTheDocument()
  })

  it('a stale list still says what has stopped', async () => {
    todayIsTheDayOf(fx.VIEW13.as_of)
    gateway({ ...fx.VIEW13, stale: true }, fx.NUMBERS13)
    overview()
    expect(await tile().findByText(/^Merging has stopped · as of \d\d:\d\d/)).toBeInTheDocument()
    expect(tile().getByText('3')).toHaveClass('text-muted')
  })

  it('reads both routes again when a refresh of the issues ends, whoever started it', async () => {
    gateway(fx.VIEW1)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const page = () => <QueryClientProvider client={client}><NeedYouTile /><NeedsYouPanel /></QueryClientProvider>
    const { rerender } = render(page())
    await screen.findByTestId('ee-needs-you')
    const before = call.mock.calls.length
    ctx.refreshing = true
    rerender(page())
    expect(call.mock.calls.length).toBe(before)
    ctx.refreshing = false
    rerender(page())
    await waitFor(() => expect(call.mock.calls.slice(before).map(([, path]) => path).sort())
      .toEqual([`/needs-you/numbers?${QUERY}`, `/needs-you?${QUERY}`]))
  })

  it('a later read that fails leaves the last list, marked with its time', async () => {
    gateway(fx.VIEW1)
    overview()
    expect(await tile().findByText('Everything else is with the crews')).toBeInTheDocument()
    gateway(null, null)
    await userEvent.click((await screen.findAllByRole('button', { name: 'Approve' }))[0]) // reads the list again
    expect(await tile().findByText(/^as of /)).toBeInTheDocument()
    expect(tile().getByText('6')).toHaveClass('text-muted')
    expect(screen.getByTestId('ee-needs-you')).toBeInTheDocument()
  })

  it.each([
    ['an empty object', {}],
    ['a refusal sent as 200', { error: 'not_found' }],
    ['groups without rows', { counts: { total: 1 }, groups: [{ key: 'approve' }] }],
  ])('an answer that is not the list (%s) is a failed read, not an empty list', async (_name, answer) => {
    gateway(answer as unknown as NeedsYou, {} as unknown as NeedsYouNumbers)
    overview()
    expect(await tile().findByText('The list could not be loaded.')).toBeInTheDocument()
    expect(screen.queryByText(/Everything is with the crews/)).not.toBeInTheDocument()
    expect(screen.queryByTestId('ee-on-its-own')).not.toBeInTheDocument()
  })

  it("the last merge request of a design opens the issue's page; an address is a link only on the repository's own code host", async () => {
    const final = (target: string | { view: string; number: number }) => ({
      ...fx.VIEW12, counts: { total: 1, issues: 1, pulls: 0, stopped: 0 },
      groups: [{ key: 'approve' as const, count: 1, rows: [{
        kind: 'final_merge' as const, ref: { type: 'issue' as const, number: 142 }, title: 'Offline mode for the cart',
        reason: 'All 4 steps are merged', action: { type: 'open_final' as const, label_key: 'open_final', target },
      }] }],
    })
    gateway(final('https://gitlab.example.com/northwind/storefront/-/merge_requests/new?merge_request%5Bsource_branch%5D=feature%2Foffline-cart'))
    const first = overview()
    const link = await screen.findByRole('link', { name: 'See the last merge request' })
    expect(link).toHaveAttribute('href', expect.stringMatching(/^https:\/\/gitlab\.example\.com\//))
    expect(link).toHaveAttribute('rel', 'noreferrer')
    first.unmount()
    for (const target of ['javascript:alert(1)', 'https://evil.example.net/x', 'http://gitlab.example.com/northwind/storefront/-/merge_requests/new']) {
      gateway(final(target))
      const view = overview()
      expect(await screen.findByRole('button', { name: 'See the last merge request' })).toBeInTheDocument()
      expect(screen.queryByRole('link')).not.toBeInTheDocument()
      view.unmount()
    }
    // What the route sends: the row opens the page of the designed issue, where the one button is.
    ctx.setSelectedIssue.mockClear()
    gateway(final({ view: 'issue', number: 142 }))
    overview()
    await userEvent.click(await screen.findByRole('button', { name: 'See the last merge request' }))
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
    expect(ctx.setSelectedIssue).toHaveBeenCalledWith(142)
  })

  it('a list built without an issue cache says it may be out of date', async () => {
    gateway({ ...fx.VIEW12, as_of: null, stale: true })
    overview()
    expect(await tile().findByText(/^may be out of date/)).toBeInTheDocument()
    expect(screen.queryByText(/Everything is with the crews/)).not.toBeInTheDocument()
  })

  it('a stale list still shows its rows', async () => {
    gateway({ ...fx.VIEW1, stale: true })
    overview()
    expect(await screen.findByTestId('ee-needs-you')).toBeInTheDocument()
    expect(tile().getByText(/^as of /)).toBeInTheDocument()
    expect(screen.queryByText('Everything else is with the crews')).not.toBeInTheDocument()
  })

  it('a list that cannot be read says so and counts nothing', async () => {
    gateway(null, null)
    overview()
    expect(await tile().findByText('The list could not be loaded.')).toBeInTheDocument()
    expect(tile().getByText('–')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-needs-you')).not.toBeInTheDocument()
    expect(screen.queryByTestId('ee-on-its-own')).not.toBeInTheDocument()
  })

  it('a group that came with no rows is not drawn', async () => {
    gateway({ ...fx.VIEW1, groups: [{ key: 'approve', count: 0, rows: [] }, fx.VIEW1.groups[1]] })
    overview()
    await screen.findByTestId('ee-needs-you')
    expect(screen.queryByTestId('ee-needs-you-group-approve')).not.toBeInTheDocument()
    expect(screen.getByTestId('ee-needs-you-group-answer')).toBeInTheDocument()
  })

  it('shows text from the code host as text, and no link to an address that is not http', async () => {
    const reason = '<img src=x onerror=alert(1)> [click](javascript:alert(1))'
    gateway({
      ...fx.VIEW1,
      groups: [
        { key: 'approve', count: 1, rows: [{ ...fx.APPROVE_58, title: '<b>bold</b>', approve: { ...fx.APPROVE_58.approve!, url: 'javascript:alert(1)' } }] },
        { key: 'answer', count: 1, rows: [{ ...fx.ANSWER_131, reason }] },
      ],
    })
    const { container } = overview()
    expect(await screen.findByText(`Crew Beta asks: "${reason}"`)).toBeInTheDocument()
    expect(screen.getByText('<b>bold</b>')).toBeInTheDocument()
    expect(container.querySelector('img, b')).toBeNull()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })
})

describe('on the answers the routes themselves give', () => {
  it('view 1: six things in three groups, each with its words', async () => {
    gateway(route.LIST1, route.NUMBERS1)
    overview()
    expect(await tile().findByText('6')).toHaveClass('text-accent')
    expect(screen.getAllByTestId(/^ee-needs-you-group-/).map((g) => g.getAttribute('data-testid')))
      .toEqual(['ee-needs-you-group-approve', 'ee-needs-you-group-answer', 'ee-needs-you-group-design'])
    const [first, second] = screen.getAllByTestId('ee-needs-you-row-approve')
    expect(within(first).getByText(/^closes #129 · Crew Alpha · /)).toBeInTheDocument()
    expect(first).toHaveTextContent('2 files +14 −0')
    expect(within(first).getByText('6 of 6 checks passed')).toBeInTheDocument()
    expect(within(first).getByText('Adds the version from package.json to the footer, and one test for it.')).toBeInTheDocument()
    expect(within(first).getByRole('link', { name: 'View changes' })).toHaveAttribute('href', expect.stringMatching(/\/merge_requests\/58\/diffs$/))
    // No crew is known for !61, and no summary is cached: one is offered, and none is asked for unasked.
    expect(within(second).getByText(/^closes #126 · /)).not.toHaveTextContent('Crew')
    expect(second).toHaveTextContent('5 files +182 −23')
    expect(within(second).getByRole('button', { name: 'Summarize the changes' })).toBeInTheDocument()
    expect(api.pullAi).not.toHaveBeenCalled()
    expect(screen.getByText('Crew Beta asks: "UTF-8 with a byte order mark, or without?"')).toBeInTheDocument()
    expect(screen.getByText('Triage could not decide a tier: the report has no steps to reproduce')).toBeInTheDocument()
    expect(screen.getByText('Tier 3: too large to build without a design')).toBeInTheDocument()
    expect(screen.getByText('Tier 4: changes how sign-in works, a person decides')).toBeInTheDocument()
    const line = screen.getByTestId('ee-on-its-own')
    expect(line).toHaveTextContent('4 issues taken')
    expect(line).toHaveTextContent('3 merge requests opened')
    expect(line).toHaveTextContent('2 merged after an approval')
    // A merged one comes without a title and without a crew; an opened one with both.
    const items = within(line).getAllByRole('listitem')
    expect(items).toHaveLength(9)
    expect(items[0]).toHaveTextContent(/^!51merged · /)
    expect(items[2]).toHaveTextContent(/^!58Show the app version in the footeropened · Crew Alpha · /)
  })

  it('view 13: the broken part first, with the route\'s sentences, and each action', async () => {
    gateway(route.LIST13, route.NUMBERS13)
    overview()
    expect(await tile().findByText('Merging has stopped')).toBeInTheDocument()
    const [merger, crew] = group('stopped').getAllByTestId(/^ee-needs-you-row-/)
    expect(merger).toHaveTextContent("MergerThe merger's access token expired on Nov 9Approved merge requests are not merged until it is replaced")
    expect(crew).toHaveTextContent('Crew BetaCrew Beta is pausedIt could not read its instructions from the main branch: factory/triage-prompt.md is missing')
    await userEvent.click(within(merger).getByRole('button', { name: 'Replace the token' }))
    expect(ctx.openSettings).toHaveBeenCalledWith({ kind: 'repo', ...fx.REPO })
    await userEvent.click(within(crew).getByRole('button', { name: 'Open the crew' }))
    expect(ctx.openCrews).toHaveBeenCalledWith({ kind: 'crew', id: 'c_beta' })
    // The route says the checks of the approved merge request passed.
    expect(screen.getByText('Crew Alpha · checks passed · approved by you · not merged: see above')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Open' }))
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(58)
    expect(screen.getByTestId('ee-on-its-own')).toHaveTextContent(/1 issue taken.*1 merge request opened.*0 merged/)
  })

  it('view 12: nothing, said once', async () => {
    gateway(route.LIST12, route.NUMBERS12)
    overview()
    expect(await tile().findByText('Everything is with the crews. New issues are picked up on their own.')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-needs-you')).not.toBeInTheDocument()
    expect(await screen.findByTestId('ee-on-its-own')).toHaveTextContent('0 issues taken')
    expect(within(screen.getByTestId('ee-on-its-own')).queryByText('Show them')).not.toBeInTheDocument()
  })

  it.each([
    ['an old cache', route.STALE_CACHE_OLD, /^as of \d\d:\d\d/],
    ['no cache', route.STALE_NO_CACHE, /^may be out of date/],
    ['a default branch that is not known yet', route.DEFAULT_BRANCH_UNKNOWN,
      /^Merge requests that wait for your approval are not listed yet: the merger has not run since this was set up\./],
  ])('%s is said in words, with Refresh, never as "nothing needs you"', async (_name, answer, words) => {
    todayIsTheDayOf(route.STALE_CACHE_OLD.as_of)
    gateway(answer, route.NUMBERS12)
    overview()
    expect(await tile().findByText(words)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Refresh$/ })).toBe(screen.getByTestId('ee-need-you-tile'))
    expect(tile().getByText('0')).toHaveClass('text-muted')
    expect(screen.queryByText(/Everything is with the crews/)).not.toBeInTheDocument()
  })
})

describe('the mount in the Overview', () => {
  it('replaces "Assigned to you", "Needs attention" and "Unassigned"; In progress is the second tile', async () => {
    gateway(fx.VIEW1)
    const { container } = wrap(<OverviewView />)
    await screen.findByTestId('ee-needs-you')
    expect(screen.queryByText('Assigned to you')).not.toBeInTheDocument()
    expect(screen.queryByText('Needs attention')).not.toBeInTheDocument()
    expect(screen.queryByText('Unassigned')).not.toBeInTheDocument()
    const labels = ['Open issues', 'In progress', 'Untriaged', 'Unanswered', 'Stale', 'New this week']
    const tiles = labels.map((l) => screen.getByText(l).closest('button') as HTMLElement)
    expect(Array.from(tiles[0].parentElement!.children)).toEqual(tiles)
    expect(await within(tiles[1]).findByText('2 coding · 1 in review · 2 wait for approval')).toBeInTheDocument()
    expect(within(tiles[1]).getByText('5')).toBeInTheDocument()
    // The order of the page: tile, list, "On its own today", then the numbers.
    const order = ['ee-need-you-tile', 'ee-needs-you', 'ee-on-its-own'].map((id) => screen.getByTestId(id))
    const all = Array.from(container.querySelectorAll('*'))
    const at = [...order, tiles[0]].map((el) => all.indexOf(el))
    expect(at).toEqual([...at].sort((a, b) => a - b))
  })

  it.each([
    [fx.NUMBERS12, '3 coding · 2 in review', '5'],
    [fx.NUMBERS13, '1 coding · 1 approved, not merged', '2'],
  ])('In progress shows only the parts that are not zero', async (n, text, total) => {
    gateway(fx.VIEW12, n)
    wrap(<OverviewView />)
    const tileEl = screen.getByText('In progress').closest('button') as HTMLElement
    expect(await within(tileEl).findByText(text)).toBeInTheDocument()
    expect(within(tileEl).getByText(total)).toBeInTheDocument()
  })
})

describe('the week\'s numbers (#101)', () => {
  it('three tiles sit after In progress, each a median with its count', async () => {
    gateway(fx.VIEW12, fx.NUMBERS_WEEK)
    wrap(<OverviewView />)
    const rounds = await screen.findByTestId('ee-week-rounds')
    const tiles = Array.from(rounds.parentElement!.children)
    const inProgress = screen.getByText('In progress').closest('button') as HTMLElement
    expect(tiles.indexOf(rounds)).toBe(tiles.indexOf(inProgress) + 1)
    expect(tiles.slice(tiles.indexOf(rounds), tiles.indexOf(rounds) + 3).map((t) => t.getAttribute('data-testid')))
      .toEqual(['ee-week-rounds', 'ee-week-hours_to_merge', 'ee-week-person_clicks'])
    expect(within(rounds).getByText('Review rounds')).toBeInTheDocument()
    expect(within(screen.getByTestId('ee-week-hours_to_merge')).getByText('3')).toBeInTheDocument()
    expect(within(screen.getByTestId('ee-week-person_clicks')).getByText('Your clicks')).toBeInTheDocument()
    expect(within(rounds).getByText('median of 5 merge requests, 7 days')).toBeInTheDocument()
  })

  it('hovering a tile lists its merge requests with their values; one opens its page', async () => {
    gateway(fx.VIEW12, fx.NUMBERS_WEEK)
    wrap(<OverviewView />)
    const hours = await screen.findByTestId('ee-week-hours_to_merge')
    expect(screen.queryByTestId('ee-week-hours_to_merge-list')).not.toBeInTheDocument()
    await userEvent.hover(hours)
    const list = screen.getByTestId('ee-week-hours_to_merge-list')
    expect(within(list).getByText('12 h')).toBeInTheDocument()
    expect(within(list).getAllByRole('button')).toHaveLength(5)
    await userEvent.click(within(list).getByText('!56'))
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(56)
    expect(ctx.openPulls).toHaveBeenCalled()
    await userEvent.unhover(hours)
    expect(screen.queryByTestId('ee-week-hours_to_merge-list')).not.toBeInTheDocument()
  })

  it('a tap on a tile opens its list and keeps it open', async () => {
    gateway(fx.VIEW12, fx.NUMBERS_WEEK)
    wrap(<OverviewView />)
    const clicks = await screen.findByTestId('ee-week-person_clicks')
    await userEvent.click(within(clicks).getByRole('button'))
    expect(within(screen.getByTestId('ee-week-person_clicks-list')).getAllByText('2 clicks')).toHaveLength(2)
  })

  it('a week with none merged says so, not 0, and opens no list', async () => {
    gateway(fx.VIEW12, fx.NUMBERS_WEEK_NONE)
    wrap(<OverviewView />)
    const rounds = await screen.findByTestId('ee-week-rounds')
    expect(within(rounds).getByText('none merged in 7 days')).toBeInTheDocument()
    expect(within(rounds).queryByText('0')).not.toBeInTheDocument()
    await userEvent.click(within(rounds).getByRole('button'))
    expect(screen.queryByTestId('ee-week-rounds-list')).not.toBeInTheDocument()
  })

  it('an older backend without week draws no tile', async () => {
    gateway(fx.VIEW12, fx.NUMBERS12)
    wrap(<OverviewView />)
    const inProgress = screen.getByText('In progress').closest('button') as HTMLElement
    expect(await within(inProgress).findByText('3 coding · 2 in review')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-week-rounds')).not.toBeInTheDocument()
  })
})

describe('needsYouApi', () => {
  it('reads both routes for the repository, with its code host', async () => {
    gateway(fx.VIEW1)
    await needsYouApi.list(fx.REPO)
    await needsYouApi.numbers(fx.REPO)
    expect(call.mock.calls).toEqual([['GET', `/needs-you?${QUERY}`], ['GET', `/needs-you/numbers?${QUERY}`]])
  })

  it('approves through the app\'s own call, and reads the code of a refusal', async () => {
    call.mockImplementation(realApi.setupCall)
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: 'The head branch moved', code: 'review_conflict' }), { status: 409 }))
    await expect(needsYouApi.approve(fx.REPO, 58, 'abc')).rejects.toMatchObject({ status: 409, code: 'review_conflict' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/apps/issue-radar-ee/pull/review')
    expect(init.method).toBe('POST')
    expect(init.headers).toEqual({ 'Content-Type': 'application/json' })
    expect(JSON.parse(init.body)).toEqual({ ...fx.REPO, number: 58, event: 'approve', body: '', head_sha: 'abc' })
  })

  it('an EE route\'s refusal keeps its code in `error`', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: 'not_waiting', message: 'gone' }), { status: 409 }))
    await expect(realApi.setupCall('POST', '/needs-you/answer', {})).rejects.toMatchObject({ code: 'not_waiting', message: 'gone' })
  })
})

describe('a factory install, on the routes own answers (issue #79)', () => {
  it('the Approve cards and the merged count are the ones the merger reported', async () => {
    gateway(route.FACTORY_LIST, route.FACTORY_NUMBERS)
    overview()
    const cards = await screen.findAllByTestId('ee-needs-you-row-approve')
    expect(cards.map((c) => within(c).getByText(/^!\d+$/).textContent)).toEqual(['!58', '!61'])
    expect(cards[0]).toHaveTextContent('Show the app version in the footer')
    expect(within(cards[0]).getByRole('button', { name: /Approve/ })).toBeEnabled()
    // GitLab's list row has no checks tally; the merger said they passed: no "0 of 0".
    expect(cards[0]).toHaveTextContent('checks passed')
    expect(cards[0]).not.toHaveTextContent('0 of 0')
    const line = await screen.findByTestId('ee-on-its-own')
    expect(line).toHaveTextContent('2 merged after an approval')
    expect(within(line).queryByTestId('ee-merger-no-report')).toBeNull()
  })

  it('before the merger reports, the count is words and not a zero', async () => {
    const { layForkEnglishUnderHost } = await import('../apps/issue-radar-ee/ee/forkEnglish')
    layForkEnglishUnderHost()
    gateway(route.SILENT_LIST, route.SILENT_NUMBERS)
    overview()
    const line = await screen.findByTestId('ee-on-its-own')
    expect(within(line).getByTestId('ee-merger-no-report')).toHaveTextContent('the merger does not report what it merged')
    // ...and the empty list is not "nothing waits": it says what it cannot know.
    expect(screen.getByTestId('ee-merger-no-rows')).toHaveTextContent(
      'The merger does not report which merge requests wait for your approval, so some may be missing from this list.')
  })
})

describe('a change the merger says waits, which the list has no row for yet', () => {
  it.each([
    [1, '1 merge request waits for your approval. The list of merge requests is being read; its row will be here in a moment.'],
    [3, '3 merge requests wait for your approval. The list of merge requests is being read; their rows will be here in a moment.'],
  ])('says that %i wait and that the list is being read', async (n, words) => {
    const { layForkEnglishUnderHost } = await import('../apps/issue-radar-ee/ee/forkEnglish')
    layForkEnglishUnderHost()
    gateway({ ...fx.VIEW12, merger_report: 'ok', waiting_unlisted: n }, route.FACTORY_NUMBERS)
    overview()
    expect(await screen.findByTestId('ee-waiting-unlisted')).toHaveTextContent(words)
  })

  it('says nothing when every waiting change has its row', async () => {
    gateway(route.FACTORY_LIST, route.FACTORY_NUMBERS)
    overview()
    await screen.findAllByTestId('ee-needs-you-row-approve')
    expect(screen.queryByTestId('ee-waiting-unlisted')).toBeNull()
  })
})

describe('a merger that does not report (issue #79)', () => {
  const zero = { ...fx.NUMBERS12.on_its_own, merged: 0, items: [] }

  it.each(['none', 'unknown_version'] as const)('says so instead of "0 merged": %s', async (state) => {
    const { layForkEnglishUnderHost } = await import('../apps/issue-radar-ee/ee/forkEnglish')
    layForkEnglishUnderHost()
    gateway(fx.VIEW12, { ...fx.NUMBERS12, on_its_own: zero, merger_report: state })
    overview()
    const line = await screen.findByTestId('ee-on-its-own')
    expect(within(line).getByTestId('ee-merger-no-report')).toHaveTextContent('the merger does not report what it merged')
    expect(line).not.toHaveTextContent('0 merged')
    expect(line).toHaveTextContent('4 issues taken')
  })

  it.each(['ok', 'words', 'failed', 'no_runs', undefined] as const)('a zero the merger did report, the app\'s own older merger, a failed or no run stays a zero: %s', async (state) => {
    gateway({ ...fx.VIEW12, ...(state ? { merger_report: state } : {}) }, { ...fx.NUMBERS12, on_its_own: zero, ...(state ? { merger_report: state } : {}) })
    overview()
    const line = await screen.findByTestId('ee-on-its-own')
    expect(line).toHaveTextContent('0 merged')
    expect(within(line).queryByTestId('ee-merger-no-report')).toBeNull()
    expect(screen.queryByTestId('ee-merger-no-rows')).toBeNull()
  })

  it('a count read from an older record is shown as a count', async () => {
    gateway(fx.VIEW12, { ...fx.NUMBERS12, merger_report: 'none' })
    overview()
    const line = await screen.findByTestId('ee-on-its-own')
    expect(line).toHaveTextContent('2 merged after an approval')
    expect(within(line).queryByTestId('ee-merger-no-report')).toBeNull()
  })
})

describe('a long group shows three rows and "Show N more" (#618)', () => {
  beforeEach(() => {
    window.localStorage.clear()
    gateway(fx.VIEW_LONG)
  })
  afterEach(() => {
    window.localStorage.clear()
    window.history.replaceState(null, '', '/')
  })
  const rows = (key: string) => group(key).getAllByTestId(/^ee-needs-you-row-/)

  it('folds 14 rows to three, opens all 14 on a click, and folds again on a second click', async () => {
    overview()
    await screen.findByTestId('ee-needs-you')
    expect(rows('design')).toHaveLength(3)
    expect(rows('design').map((r) => r.getAttribute('data-needs-ref'))).toEqual(['issue-160', 'issue-161', 'issue-162'])
    const more = group('design').getByRole('button', { name: 'Show 11 more' })
    expect(more).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(more)
    expect(rows('design')).toHaveLength(14)
    const fewer = group('design').getByRole('button', { name: 'Show fewer' })
    expect(fewer).toHaveAttribute('aria-expanded', 'true')
    await userEvent.click(fewer)
    expect(rows('design')).toHaveLength(3)
    expect(group('design').getByRole('button', { name: 'Show 11 more' })).toBeInTheDocument()
  })

  it('a group of three rows or fewer has no button, and Stopped with five rows shows all five', async () => {
    gateway({ ...fx.VIEW_LONG, groups: [{ key: 'design', count: 3, rows: fx.DESIGN_14.slice(0, 3) }] })
    const first = overview()
    await screen.findByTestId('ee-needs-you')
    expect(rows('design')).toHaveLength(3)
    expect(screen.queryByTestId('ee-needs-you-more-design')).toBeNull()
    first.unmount()
    gateway(fx.VIEW_STOPPED_5)
    overview()
    await screen.findByTestId('ee-needs-you')
    expect(rows('stopped')).toHaveLength(5)
    expect(screen.queryByTestId('ee-needs-you-more-stopped')).toBeNull()
  })

  it('an opened group is still open after a reload', async () => {
    const first = overview()
    await screen.findByTestId('ee-needs-you')
    await userEvent.click(group('design').getByRole('button', { name: 'Show 11 more' }))
    first.unmount()
    overview()
    await screen.findByTestId('ee-needs-you')
    expect(rows('design')).toHaveLength(14)
    expect(group('design').getByRole('button', { name: 'Show fewer' })).toBeInTheDocument()
    expect(rows('answer')).toHaveLength(1)  // the other group as it was
  })

  it('a link to the tenth row of a folded group opens the group and focuses that row', async () => {
    const { resetNeedsLink } = await import('../apps/issue-radar-ee/ee/needsLink')
    resetNeedsLink()
    window.history.replaceState(null, '', `/issue-radar?${QUERY}&needs=issue-169`)
    const seen = vi.fn()
    Element.prototype.scrollIntoView = seen
    overview()
    await waitFor(() => expect(seen).toHaveBeenCalledTimes(1))
    expect(rows('design')).toHaveLength(14)
    expect(document.activeElement).toBe(document.querySelector('[data-needs-ref="issue-169"]'))
    expect(window.localStorage.getItem('issue-radar-ee:needs-you-open')).toBeNull()  // the person's own choice is not changed
  })

  it('a group a link opened stays out of what is kept when the person opens another one', async () => {
    const answers = [131, 132, 133, 134].map((number) => ({ ...fx.ANSWER_131, ref: { type: 'issue' as const, number } }))
    gateway({ ...fx.VIEW_LONG, groups: [{ key: 'answer', count: 4, rows: answers }, fx.VIEW_LONG.groups[1]] })
    const { resetNeedsLink } = await import('../apps/issue-radar-ee/ee/needsLink')
    resetNeedsLink()
    window.history.replaceState(null, '', `/issue-radar?${QUERY}&needs=issue-169`)
    Element.prototype.scrollIntoView = vi.fn()
    overview()
    await waitFor(() => expect(rows('design')).toHaveLength(14))
    await userEvent.click(group('answer').getByRole('button', { name: 'Show 1 more' }))
    expect(JSON.parse(window.localStorage.getItem('issue-radar-ee:needs-you-open') ?? '[]')).toEqual(['answer'])
    expect(rows('design')).toHaveLength(14)  // still open on this page
  })

  it('the counts are the same folded and open', async () => {
    overview()
    await screen.findByTestId('ee-needs-you')
    const counts = () => [tileNow().getByText('15'), group('design').getByText('14'), screen.getByText('15 items, grouped by what you do')]
    expect(counts()).toHaveLength(3)
    await userEvent.click(group('design').getByRole('button', { name: 'Show 11 more' }))
    expect(counts()).toHaveLength(3)
  })
})

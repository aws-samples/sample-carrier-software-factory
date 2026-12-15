/**
 * Issue Radar EE: a handed-over design on its issue's page until its last merge
 * request, on fixtures of `GET /design` and `POST /design/final`
 * (`designFixtures.ts`).
 *
 *   - DesignPartsPanel   — mockup views 9 and 10: the steps, their states, their links.
 *   - DesignProgressCard — "With the crews", "All N steps are built" with its one
 *                          button, the last merge request open, merged; every refusal.
 *   - NeedsYouChips      — the list's chips for a design's rows.
 *   - designApi          — the route, the default branch's name, links on the repository's host only.
 */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { Design } from '../apps/issue-radar-ee/ee/designApi'
import * as fx from './eeown-designFixtures'

const call = vi.fn()
const ctx = { active: fx.REPO as typeof fx.REPO | { owner: string; repo: string; provider: 'github'; host: string }, setSelectedPull: vi.fn(), setPrStateFilter: vi.fn(), openPulls: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()), setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const DesignPartsPanel = (await import('../apps/issue-radar-ee/ee/DesignPartsPanel')).default
const { DesignProgressCard } = await import('../apps/issue-radar-ee/ee/DesignPartsPanel')
const { NeedsYouChips } = await import('../apps/issue-radar-ee/ee/needsYouFilter')
const { designApi, designPollMs, onRepoHost, useDesign } = await import('../apps/issue-radar-ee/ee/designApi')
const copy = await import('../apps/issue-radar-ee/ee/issuesCopy')

const GITHUB = { owner: 'northwind-labs', repo: 'web-checkout', provider: 'github' as const, host: 'github.com' }
const TARGET = { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: fx.HOST, number: 142 }
const DESIGN_KEY = ['issue-radar-ee', 'design', `gitlab/${fx.HOST}/northwind/storefront`, 142]
const needsYou = (more: Record<string, unknown> = {}) => ({ counts: { total: 0, issues: 0, pulls: 0, stopped: 0 }, groups: [], tiers: fx.TIERS, as_of: null, stale: false, ...more })

let client: QueryClient
function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

/** What the gateway answers; `routes` keeps the latest answer per `METHOD path` (a GET's query string cut off). */
let routes: Record<string, unknown>
function gateway(design: Design | null, more: Record<string, unknown> = {}) {
  routes = { 'GET /design': { design }, 'GET /needs-you': needsYou(), ...more }
  call.mockImplementation(async (method: string, path: string) => {
    const hit = routes[`${method} ${path.split('?')[0]}`]
    if (hit instanceof Error) throw hit
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
}
const calls = (method: string, route: string) => call.mock.calls.filter((c) => c[0] === method && String(c[1]).split('?')[0] === route)

/** The card as the design card mounts it: fed by the same query as the panel. */
function Progress({ repoRef = fx.REPO }: { repoRef?: typeof fx.REPO | typeof GITHUB }) {
  const design = useDesign(repoRef, fx.NUMBER, false).data?.design
  return design ? <DesignProgressCard repoRef={repoRef} number={fx.NUMBER} design={design} chat={<button type="button">Open the design chat</button>} /> : null
}
const page = (repoRef: typeof fx.REPO | typeof GITHUB = fx.REPO) =>
  wrap(<><Progress repoRef={repoRef} /><DesignPartsPanel repoRef={repoRef} number={fx.NUMBER} /></>)
const card = () => screen.findByTestId('ee-design-progress')
const rows = () => screen.getAllByTestId(/^ee-design-part-\d+$/)
const hoursAgo = (h: number) => new Date(Date.now() - h * 3_600_000).toISOString().replace(/\.\d+Z$/, 'Z')
/** No control of the page approves or merges anything. */
const noApproveOrMerge = () => {
  for (const b of [...screen.queryAllByRole('button'), ...screen.queryAllByRole('link')]) {
    expect(b.textContent).not.toMatch(/\bapprove\b|\bmerge it\b|^merge\b/i)
  }
}

beforeEach(() => {
  for (const f of [call, ctx.setSelectedPull, ctx.setPrStateFilter, ctx.openPulls]) f.mockClear()
  ctx.active = fx.REPO
})

describe('view 9: the steps of a handed-over design', () => {
  it('lists the steps in the order given, each with its issue, crew, state and merge request', async () => {
    gateway(fx.MOVING)
    page()
    const panel = await screen.findByTestId('ee-design-parts')
    expect(within(panel).getByRole('heading', { level: 2 })).toHaveTextContent('Steps')
    expect(screen.getByTestId('ee-design-parts-hint')).toHaveTextContent('1 of 4 merged · design on feature/offline-cart')
    expect(rows().map((r) => r.textContent)).toEqual([
      '#143Cart store on IndexedDBcrew AlphaMerged !151',
      '#144Sync endpoint with line-level mergecrew AlphaMerge request open !152',
      '#145Service worker queue for offline changescrew BetaBeing built',
      '#146Price change notice at checkoutWaits its turn',
    ])
    expect(rows().map((r) => r.getAttribute('data-state'))).toEqual(['merged', 'pull_open', 'building', 'waiting'])
    expect(within(panel).getByRole('list')).toBeInTheDocument()
    // Each step links to its issue and its merge request, on the repository's own code host.
    const issue = within(rows()[0]).getByRole('link', { name: '#143' })
    expect(issue).toHaveAttribute('href', `https://${fx.HOST}/northwind/storefront/-/issues/143`)
    expect(issue).toHaveAttribute('rel', 'noreferrer noopener')
    expect(within(rows()[0]).getByRole('link', { name: '!151' })).toHaveAttribute('href', `https://${fx.HOST}/northwind/storefront/-/merge_requests/151`)
    expect(within(rows()[1]).getByRole('link', { name: '!152' })).toHaveAttribute('href', `https://${fx.HOST}/northwind/storefront/-/merge_requests/152`)
    expect(within(rows()[3]).queryByRole('link', { name: /^!/ })).toBeNull()
    noApproveOrMerge()
  })

  it('keeps the order of the answer and words every state', async () => {
    const [a, b, c, d] = fx.MOVING.parts
    gateway({ ...fx.MOVING, parts: [d, { ...c, state: 'needs_you' }, { ...b, state: 'closed', pull: null }, a] })
    page()
    await screen.findByTestId('ee-design-parts')
    expect(rows().map((r) => r.textContent)).toEqual([
      '#146Price change notice at checkoutWaits its turn',
      '#145Service worker queue for offline changescrew BetaNeeds you',
      '#144Sync endpoint with line-level mergecrew AlphaClosed without a merge',
      '#143Cart store on IndexedDBcrew AlphaMerged !151',
    ])
  })

  it("says how many are merged as the gateway counts them, never by its own count", async () => {
    // The answer's count is behind its rows for a moment: the page repeats the count it was given.
    gateway({ ...fx.BUILT, state: 'handed_over', merged: 3 })
    page()
    await screen.findByTestId('ee-design-parts')
    expect(screen.getByTestId('ee-design-parts-hint')).toHaveTextContent('3 of 4 merged')
    // Four rows read "Merged", and still nothing says that all steps are built.
    expect(await card()).toHaveAttribute('data-state', 'handed_over')
    expect(screen.queryByText(/steps are built/)).toBeNull()
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
  })

  it('gives no meaning to what the gateway did not send: a state, the counts, the branch', async () => {
    const [a, b, c, d] = fx.MOVING.parts
    gateway({ ...fx.MOVING, merged: undefined, total: undefined, branch: null, parts: [a, { ...b, state: undefined }, { ...c, state: 'paused' }, d] })
    page()
    await screen.findByTestId('ee-design-parts')
    expect(rows()[1]).toHaveTextContent('State not known')
    expect(rows()[2]).toHaveTextContent('State not known')
    expect(rows()[2]).not.toHaveTextContent('paused')
    expect(screen.getByTestId('ee-design-parts-hint').textContent).toBe('')
    expect(await card()).toHaveTextContent("merge it into the design's branch on their own")
    // Built, with no number of steps: none is counted here.
    routes['GET /design'] = { design: { ...fx.BUILT, total: undefined } }
    await client.invalidateQueries({ queryKey: DESIGN_KEY })
    await waitFor(async () => expect(await card()).toHaveTextContent('All steps are built'))
  })

  it.each([
    ['no design', null],
    ['a design still written', fx.DESIGNING],
    ['a design that waits for its hand-over', fx.PROPOSED],
    ['a hand-over under way', fx.HANDING_OVER],
  ])('shows nothing for %s', async (_name, design) => {
    gateway(design)
    const { container } = wrap(<DesignPartsPanel repoRef={fx.REPO} number={fx.NUMBER} />)
    await waitFor(() => expect(client.getQueryState(DESIGN_KEY)?.status).toBe('success'))
    expect(container).toBeEmptyDOMElement()
  })

  it('shows a step title as text, and an address as a link only on the repository\'s own code host', async () => {
    const [a, b, c, d] = fx.MOVING.parts
    gateway({ ...fx.MOVING, parts: [
      { ...a, title: '<img src=x onerror=alert(1)> Step' },
      { ...b, issue_url: 'https://evil.example.net/northwind/storefront/-/issues/144' },
      { ...c, issue_url: 'javascript:alert(1)' },
      { ...d, issue_url: `http://${fx.HOST}/northwind/storefront/-/issues/146` },
    ] })
    page()
    const panel = await screen.findByTestId('ee-design-parts')
    expect(rows()[0]).toHaveTextContent('<img src=x onerror=alert(1)> Step')
    expect(panel.querySelector('img')).toBeNull()
    for (const n of [144, 145, 146]) {
      expect(panel).toHaveTextContent(`#${n}`)
      expect(within(panel).queryByRole('link', { name: `#${n}` })).toBeNull()
    }
  })

  it('on GitHub says pull request and links to it there', async () => {
    ctx.active = GITHUB
    gateway({ ...fx.MOVING, parts: fx.MOVING.parts.map((p) => ({ ...p, issue_url: `https://github.com/northwind-labs/web-checkout/issues/${p.issue}` })) })
    page(GITHUB)
    await screen.findByTestId('ee-design-parts')
    expect(rows()[1]).toHaveTextContent('Pull request open #152')
    expect(within(rows()[1]).getByRole('link', { name: '#152' })).toHaveAttribute('href', 'https://github.com/northwind-labs/web-checkout/pull/152')
    expect(within(rows()[1]).getByRole('link', { name: '#144' })).toHaveAttribute('href', 'https://github.com/northwind-labs/web-checkout/issues/144')
  })

  it('keeps the steps and says they may be old when they cannot be read again', async () => {
    gateway(fx.MOVING)
    page()
    await screen.findByTestId('ee-design-parts')
    routes['GET /design'] = new SetupApiError(500, 'internal', 'boom')
    await client.refetchQueries({ queryKey: DESIGN_KEY })
    expect(await screen.findByTestId('ee-design-parts-stale')).toHaveTextContent('The steps could not be read again, so this may be out of date.')
    expect(rows()).toHaveLength(4)
  })
})

describe('with the crews', () => {
  it('says when it was handed over, that the steps merge on their own, and that one approval is the person\'s', async () => {
    gateway({ ...fx.MOVING, handed_over_at: hoursAgo(3) })
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'handed_over')
    expect(box).toHaveTextContent('With the crews')
    expect(box).toHaveTextContent('You handed this over 3 hours ago. The crews build each step and merge it into feature/offline-cart on their own. You approve one merge request: the last one, into main.')
    expect(within(box).getByRole('link', { name: 'Read the design' })).toHaveAttribute('href', fx.PROPOSED.design_url)
    expect(within(box).getByRole('button', { name: 'Open the design chat' })).toBeInTheDocument()
    noApproveOrMerge()
  })

  it('leaves out what it was not told: the time of the hand-over, the default branch\'s name', async () => {
    gateway({ ...fx.MOVING, handed_over_at: null, final: {} })
    page()
    const box = await card()
    expect(box).toHaveTextContent('The crews build each step and merge it into feature/offline-cart on their own. You approve one merge request: the last one, into the default branch.')
    expect(box).not.toHaveTextContent('You handed this over')
    expect(box).not.toHaveTextContent('main')
  })

  it('does not link the design on another host', async () => {
    gateway({ ...fx.MOVING, design_url: 'https://evil.example.net/x.md' })
    page()
    expect(within(await card()).queryByRole('link', { name: 'Read the design' })).toBeNull()
  })
})

describe('view 10: all steps are built', () => {
  it('shows the banner with ONE button, and says the last merge request needs an approval like any other', async () => {
    gateway(fx.BUILT)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'built')
    expect(box).toHaveTextContent('All four steps are built')
    expect(box).toHaveTextContent('The feature sits on feature/offline-cart. Opening its merge request into main is yours to do: a chat cannot do it for you. '
      + 'It is merged only after a named person approves it, like any other merge request.')
    expect(within(box).getAllByRole('button').map((b) => b.textContent)).toEqual(['Open a merge request into main', 'Open the design chat'])
    expect(screen.getByTestId('ee-design-parts-hint')).toHaveTextContent('4 of 4 merged · design on feature/offline-cart')
    expect(rows().every((r) => r.getAttribute('data-state') === 'merged')).toBe(true)
    noApproveOrMerge()
  })

  it('the button asks the gateway to open it, naming only the issue, and then shows the open merge request', async () => {
    gateway(fx.BUILT, { 'POST /design/final': { design: fx.FINAL_OPEN, opened: true } })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open a merge request into main' }))
    await waitFor(async () => expect(await card()).toHaveAttribute('data-state', 'final_open'))
    expect(calls('POST', '/design/final')).toEqual([['POST', '/design/final', TARGET]])
    const box = await card()
    expect(box).toHaveTextContent('The last merge request is open')
    expect(box).toHaveTextContent('!158 brings feature/offline-cart into main. It waits for the approval of a named person, like any other merge request, and is merged after it.')
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
    // It is opened on its own page; nothing is approved or merged here.
    await userEvent.click(within(box).getByRole('button', { name: 'Open !158' }))
    expect(ctx.setPrStateFilter).toHaveBeenCalledWith('open')
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(158)
    expect(ctx.openPulls).toHaveBeenCalledTimes(1)
    noApproveOrMerge()
  })

  it('keeps the open merge request the gateway answered with while its reading still says "built"', async () => {
    // `GET /design` learns of the new merge request from a list it reads later.
    gateway(fx.BUILT, { 'POST /design/final': { design: fx.FINAL_OPEN, opened: true } })
    page()
    await userEvent.click(within(await card()).getByTestId('ee-design-final'))
    await waitFor(async () => expect(await card()).toHaveAttribute('data-state', 'final_open'))
    const before = calls('GET', '/design').length
    await client.invalidateQueries({ queryKey: DESIGN_KEY })
    await waitFor(() => expect(calls('GET', '/design').length).toBeGreaterThan(before))
    await waitFor(() => expect(client.isFetching()).toBe(0))
    expect(await card()).toHaveAttribute('data-state', 'final_open')
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
    // Once the reading says more, the reading is shown.
    routes['GET /design'] = { design: fx.MERGED }
    await client.invalidateQueries({ queryKey: DESIGN_KEY })
    await waitFor(async () => expect(await card()).toHaveAttribute('data-state', 'merged'))
  })

  it.each([
    ['request_open', new SetupApiError(409, 'request_open', 'a merge request from feature/offline-cart into main is already open and was not opened by this app; look at it on the code host, and close it to open the design\'s own'),
      "A merge request from this design's branch is already open on the code host, and this app did not open it. This page shows it, or says that it cannot tell, once it reads the code host again, within about a minute; look at it there meanwhile."],
    ['no answer at all', new TypeError('Failed to fetch'), 'The app did not answer. Try again.'],
    ['an answer without words', new SetupApiError(500, '', ''), 'This did not work. Try again.'],
    ['a gateway without the route', new SetupApiError(404, '', ''), 'This version of the app cannot open it for you yet.'],
  ])('%s: says what is true, and nothing to close or grant', async (_name, error, sentence) => {
    gateway(fx.BUILT, { 'POST /design/final': error })
    page()
    await userEvent.click(within(await card()).getByTestId('ee-design-final'))
    const alert = await screen.findByTestId('ee-design-final-error')
    expect(alert.textContent).toBe(sentence)
    expect(alert).not.toHaveTextContent(/close it|grant|permission|Failed to fetch|HTTP 500/)
  })

  it('cannot be pressed twice', async () => {
    let release: (v: unknown) => void = () => {}
    gateway(fx.BUILT)
    call.mockImplementation(async (method: string, path: string) => {
      if (method === 'POST' && path === '/design/final') return new Promise((resolve) => { release = resolve })
      return routes[`${method} ${path.split('?')[0]}`]
    })
    page()
    const button = within(await card()).getByRole('button', { name: 'Open a merge request into main' })
    await userEvent.click(button)
    await waitFor(() => expect(button).toHaveTextContent('Opening…'))
    expect(button).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(button)
    expect(calls('POST', '/design/final')).toHaveLength(1)
    release({ design: fx.FINAL_OPEN, opened: true })
    await waitFor(async () => expect(await card()).toHaveAttribute('data-state', 'final_open'))
  })

  it("where the gateway may not open it: the route's sentence and the code host's page to open it by hand, nothing about a permission", async () => {
    gateway(fx.BUILT, { 'POST /design/final': new SetupApiError(403, 'automation_cannot_open',
      "the automation account may not open a merge request in this repository. Open it yourself from the design's branch; it merges only after another named person approves it") })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open a merge request into main' }))
    const alert = await screen.findByTestId('ee-design-final-error')
    expect(alert).toHaveAttribute('role', 'alert')
    expect(alert).toHaveTextContent("The automation account may not open a merge request in this repository. Open it yourself from the design's branch; it merges only after another named person approves it.")
    const link = within(alert).getByRole('link', { name: `Open a merge request on ${fx.HOST}` })
    expect(link).toHaveAttribute('href', fx.BUILT.final!.new_url)
    expect(link).toHaveAttribute('rel', 'noreferrer noopener')
    expect((await card()).textContent).not.toMatch(/permission|grant|scope|allow/i)
    // The button is there for another try.
    expect(within(await card()).getByRole('button', { name: 'Open a merge request into main' })).not.toHaveAttribute('aria-disabled')
    expect((await card())).toHaveAttribute('data-state', 'built')
  })

  it('on GitHub the crew that built the steps opens it, and the page names that account', async () => {
    ctx.active = GITHUB
    const built = { ...fx.BUILT, final: { target: 'trunk', known: true, new_url: 'https://github.com/northwind-labs/web-checkout/compare/trunk...feature%2Foffline-cart?expand=1' } }
    gateway(built, { 'POST /design/final': { opened: true, design: { ...built, state: 'final_open',
      final: { ...built.final, pull: 23, url: 'https://github.com/northwind-labs/web-checkout/pull/23', state: 'open', opened_by: 'northwind-crew-gamma[bot]' } } } })
    page(GITHUB)
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open a pull request into trunk' }))
    await waitFor(async () => expect(await card()).toHaveAttribute('data-state', 'final_open'))
    const text = (await card()).textContent ?? ''
    expect(text).toContain('#23 brings feature/offline-cart into trunk. northwind-crew-gamma[bot] opened it for you. '
      + 'It waits for the approval of a named person, like any other pull request, and is merged after it.')
    expect(text).not.toMatch(/does not open the last pull request/)
    noApproveOrMerge()
  })

  it('on GitHub, without one crew that built every step, the gateway says what is missing and links the page to open it by hand', async () => {
    ctx.active = GITHUB
    const said = "the last pull request is opened by the crew that built this design's steps, and that is not one crew of this repository: "
      + 'the pull requests merged into feature/offline-cart were opened by northwind-crew-gamma[bot], octo-owner. '
      + "Open it yourself from the design's branch; it merges only after another named person approves it"
    gateway({ ...fx.BUILT, final: { target: 'trunk', known: true, new_url: 'https://github.com/northwind-labs/web-checkout/compare/trunk...feature%2Foffline-cart?expand=1' } }, {
      'POST /design/final': new SetupApiError(409, 'no_step_crew', said),
    })
    page(GITHUB)
    const box = await card()
    expect(box).toHaveTextContent('Opening its pull request into trunk is yours to do')
    await userEvent.click(within(box).getByRole('button', { name: 'Open a pull request into trunk' }))
    const alert = await screen.findByTestId('ee-design-final-error')
    expect(alert).toHaveTextContent("The last pull request is opened by the crew that built this design's steps, and that is not one crew of this repository")
    expect(alert).toHaveTextContent('were opened by northwind-crew-gamma[bot], octo-owner')
    expect(within(alert).getByRole('link', { name: 'Open a pull request on github.com' }))
      .toHaveAttribute('href', 'https://github.com/northwind-labs/web-checkout/compare/trunk...feature%2Foffline-cart?expand=1')
  })

  it("on GitHub a crew with auto-merge on does not open it: the page says what is on and the two ways on", async () => {
    ctx.active = GITHUB
    gateway({ ...fx.BUILT, final: { target: 'trunk', known: true, new_url: 'https://github.com/northwind-labs/web-checkout/compare/trunk...feature%2Foffline-cart?expand=1' } }, {
      'POST /design/final': new SetupApiError(409, fx.AUTO_MERGE_ON.error, fx.AUTO_MERGE_ON.message),
    })
    page(GITHUB)
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open a pull request into trunk' }))
    const alert = await screen.findByTestId('ee-design-final-error')
    expect(alert).toHaveTextContent('Auto-merge is on for crew Gamma, which would open this pull request, or its switch cannot be read.')
    expect(alert).toHaveTextContent("The last pull request of a design always needs a named person's approval.")
    expect(alert).toHaveTextContent("Switch that crew's auto-merge off and press again, or open it yourself from the design's branch and have another named person approve it")
    expect(within(alert).getByRole('link', { name: 'Open a pull request on github.com' })).toBeInTheDocument()
    expect((await card())).toHaveAttribute('data-state', 'built')  // nothing was opened; the button is there for another press
  })

  it('does not link a page to open it by hand that is on another host', async () => {
    gateway({ ...fx.BUILT, final: { target: 'main', known: true, new_url: 'https://evil.example.net/northwind/storefront/-/merge_requests/new' } },
      { 'POST /design/final': new SetupApiError(403, 'automation_cannot_open', 'the automation account may not open a merge request in this repository') })
    page()
    await userEvent.click(within(await card()).getByTestId('ee-design-final'))
    const alert = await screen.findByTestId('ee-design-final-error')
    expect(within(alert).queryByRole('link')).toBeNull()
  })

  it.each([
    ['not_handed_over', 409, 'issue #142 carries no hand-over note by a named person for feature/offline-cart', 'Issue #142 carries no hand-over note by a named person for feature/offline-cart.'],
    ['automation_missing', 409, 'the last merge request is opened by the automation account, and this repository has none', 'The last merge request is opened by the automation account, and this repository has none. Add it in the settings of the repository.'],
    ['operator_missing', 409, 'this gateway has no token of yours', 'The app has no access token of yours for this code host. Add it in the settings of the repository.'],
    ['branch_refused', 409, 'feature/offline-cart is not a branch of this repository to merge from', 'feature/offline-cart is not a branch of this repository to merge from.'],
    ['forge_error', 502, 'the code host refused or did not answer; nothing was opened', 'The code host refused or did not answer; nothing was opened.'],
    ['busy', 409, 'the design of #142 is being started; try again in a moment', 'This design is being worked on right now. Try again in a moment.'],
  ])('a refusal with %s says so, links nothing and keeps the button', async (code, status, message, sentence) => {
    gateway(fx.BUILT, { 'POST /design/final': new SetupApiError(status, code, message) })
    page()
    await userEvent.click(within(await card()).getByTestId('ee-design-final'))
    const alert = await screen.findByTestId('ee-design-final-error')
    expect(alert).toHaveTextContent(sentence)
    expect(within(alert).queryByRole('link')).toBeNull()
    expect(screen.getByTestId('ee-design-final')).toBeInTheDocument()
    // What stands is read again after a refusal.
    await waitFor(() => expect(calls('GET', '/design').length).toBeGreaterThan(1))
  })
})

describe('the last merge request, open and merged', () => {
  it('opened and merged by hand on the code host: merged, as the gateway found it, with nothing left to press', async () => {
    gateway(fx.MERGED_BY_HAND)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'merged')
    expect(box).toHaveTextContent('Merged into main')
    expect(box).toHaveTextContent('The last merge request, !161, is merged. The feature is built.')
    expect(box).not.toHaveTextContent('yours to do')
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
    noApproveOrMerge()
  })

  it('opened by hand and still open: the open merge request, not the banner', async () => {
    gateway({ ...fx.FINAL_OPEN, final: { ...fx.FINAL_OPEN.final, pull: 161, known: true } })
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'final_open')
    expect(box).toHaveTextContent('!161 brings feature/offline-cart into main. It waits for the approval of a named person')
    expect(box).not.toHaveTextContent('yours to do')
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
  })

  it('closed without a merge: says so by its number, and opening a new one is the person\'s again', async () => {
    gateway(fx.FINAL_CLOSED)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'built')
    expect(box).toHaveAttribute('data-final', 'closed')
    expect(box).toHaveTextContent('!157 from feature/offline-cart into main was closed without a merge. Opening a new merge request is yours to do: a chat cannot do it for you. The new one is merged only after a named person approves it, like any other merge request.')
    // "The new one is merged only after a named person approves it" is a rule, not a state: nothing says it was merged.
    expect(box).not.toHaveTextContent(/, is merged|Merged into|The feature is built/)
    expect(within(box).getByTestId('ee-design-final')).toHaveTextContent('Open a merge request into main')
  })

  it('not known: says so and points to the code host; nothing is called merged and nothing is asked of the person', async () => {
    gateway(fx.FINAL_UNKNOWN)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'built')
    expect(box).toHaveAttribute('data-final', 'unknown')
    expect(box).toHaveTextContent('All four steps are built')
    expect(box).toHaveTextContent('The feature sits on feature/offline-cart. Whether a merge request from it into main is open, merged or closed is not known here; see gitlab.example.com.')
    expect(box).not.toHaveTextContent(/yours to do|, is merged|Merged into|The feature is built|last merge request is open/)
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
    expect(within(box).getAllByRole('button').map((b) => b.textContent)).toEqual(['Open the design chat'])
  })

  it('not known, even when a number came with it: the number is not given a state', async () => {
    gateway({ ...fx.FINAL_UNKNOWN, final: { ...fx.FINAL_UNKNOWN.final, pull: 157, state: 'closed' } })
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-final', 'unknown')
    expect(box).not.toHaveTextContent('closed without a merge')
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
  })

  /** Open a new one from the closed !157 banner; the gateway answers with !158, open. */
  const reopen = async () => {
    gateway(fx.FINAL_CLOSED, { 'POST /design/final': { design: fx.FINAL_OPEN, opened: true } })
    page()
    await userEvent.click(within(await card()).getByTestId('ee-design-final'))
    await waitFor(async () => expect(await card()).toHaveAttribute('data-state', 'final_open'))
  }
  const readAgain = async (design: Design) => {
    const before = calls('GET', '/design').length
    routes['GET /design'] = { design }
    await client.invalidateQueries({ queryKey: DESIGN_KEY })
    await waitFor(() => expect(calls('GET', '/design').length).toBeGreaterThan(before))
    await waitFor(() => expect(client.isFetching()).toBe(0))
  }

  it('after opening a new one, a reading still about the older closed one, about none, or not known does not bring the button back', async () => {
    await reopen()
    // The gateway's memory of the code host is up to a minute old.
    for (const design of [fx.FINAL_CLOSED, fx.BUILT, fx.FINAL_UNKNOWN]) {
      await readAgain(design)
      const box = await card()
      expect(box).toHaveAttribute('data-state', 'final_open')
      expect(box).toHaveTextContent('!158 brings feature/offline-cart into main.')
      expect(box).not.toHaveTextContent('yours to do')
      expect(screen.queryByTestId('ee-design-final')).toBeNull()
    }
  })

  it('after opening a new one, a reading about it (closed, merged) or a newer one replaces the answer', async () => {
    await reopen()
    await readAgain({ ...fx.FINAL_CLOSED, final: { ...fx.FINAL_CLOSED.final, pull: 158 } })
    expect(await card()).toHaveTextContent('!158 from feature/offline-cart into main was closed without a merge.')
    await readAgain({ ...fx.MERGED_BY_HAND, final: { ...fx.MERGED_BY_HAND.final, pull: 158 } })
    expect(await card()).toHaveAttribute('data-state', 'merged')
  })

  it('the answer stands for two minutes only: after that, the reading is shown', async () => {
    const now = vi.spyOn(Date, 'now')
    await reopen()
    now.mockReturnValue(Date.now() + 121_000)
    await readAgain(fx.FINAL_UNKNOWN)
    expect(await card()).toHaveAttribute('data-final', 'unknown')
    now.mockRestore()
  })

  it('"Open !N" reads the list of merge requests again: one opened by hand may not be in it yet', async () => {
    gateway({ ...fx.FINAL_OPEN, final: { ...fx.FINAL_OPEN.final, pull: 161, known: true } })
    page()
    const box = await card()
    const spy = vi.spyOn(client, 'invalidateQueries')
    await userEvent.click(within(box).getByRole('button', { name: 'Open !161' }))
    expect(spy).toHaveBeenCalledWith({ queryKey: ['issue-radar-ee', 'pulls'] })
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(161)
  })

  it('in GitHub words: closed, and not known', async () => {
    ctx.active = GITHUB
    gateway({ ...fx.FINAL_CLOSED, final: { ...fx.FINAL_CLOSED.final, target: 'trunk' } })
    const first = page(GITHUB)
    expect(await card()).toHaveTextContent('#157 from feature/offline-cart into trunk was closed without a merge. Opening a new pull request is yours to do')
    first.unmount()
    gateway({ ...fx.FINAL_UNKNOWN, final: { ...fx.FINAL_UNKNOWN.final, target: 'trunk' } })
    page(GITHUB)
    expect(await card()).toHaveTextContent('Whether a pull request from it into trunk is open, merged or closed is not known here; see github.com.')
  })

  it('open: says it waits for a named person, and offers only to open it', async () => {
    gateway(fx.FINAL_OPEN)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'final_open')
    expect(within(box).getAllByRole('button').map((b) => b.textContent)).toEqual(['Open !158', 'Open the design chat'])
    expect(box).not.toHaveTextContent('Merged')
    noApproveOrMerge()
  })

  it('open without its number: no button that leads nowhere', async () => {
    gateway({ ...fx.FINAL_OPEN, final: {} })
    page()
    const box = await card()
    expect(box).toHaveTextContent('The merge request brings feature/offline-cart into the default branch.')
    expect(screen.queryByTestId('ee-design-final-show')).toBeNull()
  })

  it('merged: said only for a design the gateway calls merged', async () => {
    gateway(fx.MERGED)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'merged')
    expect(box).toHaveTextContent('Merged into main')
    expect(box).toHaveTextContent('The last merge request, !158, is merged. The feature is built.')
    expect(screen.queryByTestId('ee-design-final')).toBeNull()
  })
})

describe("the list's chips for a design's rows", () => {
  const row = (kind: string) => ({ kind, ref: { type: 'issue', number: 142 }, title: fx.TITLE, reason: '', action: { type: kind === 'final_merge' ? 'open_final' : 'handover' } })
  const chips = async (more: Record<string, unknown>) => {
    gateway(null, { 'GET /needs-you': needsYou(more) })
    const view = wrap(<NeedsYouChips list="issues" number={142} />)
    await waitFor(() => expect(calls('GET', '/needs-you')).toHaveLength(1))
    await waitFor(() => expect(client.isFetching()).toBe(0))
    return view
  }

  it('a handed-over design shows how far its steps are, as the gateway counts them', async () => {
    await chips({ designs: { 142: { state: 'handed_over', merged: 1, total: 4 } } })
    expect(screen.getByTestId('ee-design-chip')).toHaveTextContent('handed over · 1 of 4')
    expect(screen.queryByTestId('ee-needs-you-chip')).toBeNull()
  })

  it('a design whose steps are all built asks for the last merge request', async () => {
    await chips({ designs: { 142: { state: 'built', merged: 4, total: 4 } }, groups: [{ key: 'approve', count: 1, rows: [row('final_merge')] }] })
    expect(screen.getByTestId('ee-needs-you-chip')).toHaveTextContent('needs you: the last merge request')
    expect(screen.queryByTestId('ee-design-chip')).toBeNull()
  })

  it('a design that waits for its hand-over is still the person\'s to design', async () => {
    await chips({ groups: [{ key: 'design', count: 1, rows: [row('handover')] }] })
    expect(screen.getByTestId('ee-needs-you-chip')).toHaveTextContent('needs you: hand over')
  })

  it('nothing for a design whose last merge request is open or merged, nor for another issue', async () => {
    const view = await chips({ designs: { 142: { state: 'final_open', merged: 4, total: 4 }, 150: { state: 'handed_over', merged: 0, total: 2 } } })
    expect(view.container).toBeEmptyDOMElement()
  })
})

describe('designApi and the copy', () => {
  it('names the route and sends the issue only', async () => {
    gateway(fx.BUILT, { 'POST /design/final': { design: fx.FINAL_OPEN, opened: false } })
    await designApi.final(fx.REPO, 142)
    expect(call.mock.calls).toEqual([['POST', '/design/final', TARGET]])
  })

  it("names the default branch only as the gateway sends it, never out of an address", async () => {
    // `final.target` is null while the gateway does not know it; the address of the code host's page still names a branch.
    // As the gateway sends it while no merger run recorded the default branch: no name, no address, not asked.
    gateway({ ...fx.BUILT, final: { target: null } }, {
      'POST /design/final': new SetupApiError(403, 'automation_cannot_open', 'the automation account may not open a merge request in this repository'),
    })
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-final', 'unchecked')
    expect(box).toHaveTextContent('Whether a merge request from it into the default branch was opened on the code host is not known here; if there is none, opening it is yours to do')
    expect(box).not.toHaveTextContent('main')
    expect(within(box).getByTestId('ee-design-final')).toHaveTextContent('Open a merge request into the default branch')
    // Refused, with no page of the code host to open it by hand: the sentence alone.
    await userEvent.click(within(box).getByTestId('ee-design-final'))
    const alert = await screen.findByTestId('ee-design-final-error')
    expect(within(alert).queryByRole('link')).toBeNull()
  })

  it('merged, with no default branch recorded: merged into the default branch, not into main', async () => {
    gateway({ ...fx.MERGED, final: { target: null, pull: 158, state: 'merged' } })
    page()
    expect(await card()).toHaveTextContent('Merged into the default branch')
  })

  it('keeps asking while every step is built, and stops only once it is merged', () => {
    expect(designPollMs(fx.MOVING, null, false)).toBe(15_000)
    // The last merge request may be opened, merged or closed by hand on the code host.
    for (const design of [fx.BUILT, fx.FINAL_CLOSED, fx.FINAL_UNKNOWN]) expect(designPollMs(design, null, false)).toBe(15_000)
    expect(designPollMs(fx.FINAL_OPEN, null, false)).toBe(15_000)
    expect(designPollMs(fx.MERGED, null, false)).toBe(false)
    expect(designPollMs(fx.MERGED_BY_HAND, null, false)).toBe(false)
    // After a failed read it is asked again; not where designing is not on offer.
    expect(designPollMs(fx.BUILT, new SetupApiError(502, 'forge_error', 'x'), false)).toBe(15_000)
    expect(designPollMs(fx.BUILT, new SetupApiError(404, 'repo_not_bound', 'x'), false)).toBe(false)
    expect(designPollMs(null, null, false)).toBe(false)
    expect(designPollMs(null, null, true)).toBe(15_000)
  })

  it("takes an address as a link only on the repository's own host, over https", () => {
    const ok = `https://${fx.HOST}/northwind/storefront/-/issues/143`
    expect(onRepoHost(ok, fx.REPO)).toBe(ok)
    expect(onRepoHost(ok.replace('https', 'http'), fx.REPO)).toBeNull()
    expect(onRepoHost(`https://${fx.HOST}.evil.example.net/x`, fx.REPO)).toBeNull()
    expect(onRepoHost(`https://evil.example.net/?u=https://${fx.HOST}/x`, fx.REPO)).toBeNull()
    expect(onRepoHost('javascript:alert(1)', fx.REPO)).toBeNull()
    expect(onRepoHost(null, fx.REPO)).toBeNull()
    expect(onRepoHost(`https://someone:secret@${fx.HOST}/x`, fx.REPO)).toBeNull()
    expect(onRepoHost(`https://${fx.HOST}@evil.example.net/x`, fx.REPO)).toBeNull()
    expect(onRepoHost(`https://${fx.HOST}:8443/x`, fx.REPO)).toBeNull()
    expect(onRepoHost(`https://${fx.HOST.toUpperCase()}/x`, fx.REPO)).toBe(`https://${fx.HOST}/x`)
    // A repository without a host of its own is on the code host's public one.
    expect(onRepoHost('https://github.com/o/r/issues/1', { owner: 'o', repo: 'r', provider: 'github' })).toBe('https://github.com/o/r/issues/1')
    expect(onRepoHost('https://gitlab.com/o/r/-/issues/1', { owner: 'o', repo: 'r', provider: 'github' })).toBeNull()
  })

  it('has a sentence for every refusal of the last merge request', () => {
    const say = (code: string, message = '', status = 409) => copy.finalRefusal(new SetupApiError(status, code, message))
    expect(say('automation_cannot_open')).toBe('It could not be opened for you here. Open it yourself from the branch of the design; it is merged only after another named person approves it.')
    expect(say('not_handed_over')).toBe('This design was not handed over; there is nothing to merge yet.')
    expect(say('branch_refused')).toBe('The branch of this design is not one to merge from.')
    expect(say('design_not_started')).toBe('No design was started for this issue.')
    expect(say('', '', 404)).toBe('This version of the app cannot open it for you yet.')
    expect(say('something_new', 'the gateway says why')).toBe('The gateway says why.')
    expect(say('forge_error')).toBe('The code host did not answer.')
    for (const code of ['automation_cannot_open', 'not_handed_over', 'automation_missing', 'operator_missing', 'branch_refused', 'forge_error']) {
      expect(say(code)).not.toMatch(/permission|grant/i)
      expect(say(code).length).toBeGreaterThan(20)
    }
  })
})

describe('a merger that does not report (issue #79)', () => {
  const [a, b, c, d] = fx.MOVING.parts
  const closed = [a, { ...b, state: 'closed' as const, pull: null }, c, d]

  it.each(['none', 'unknown_version'])('a closed step is said to be possibly merged: %s', async (state) => {
    const { layForkEnglishUnderHost } = await import('../apps/issue-radar-ee/ee/forkEnglish')
    layForkEnglishUnderHost()
    gateway({ ...fx.MOVING, parts: closed, merger_report: state })
    wrap(<DesignPartsPanel repoRef={fx.REPO} number={fx.NUMBER} />)
    expect(await screen.findByTestId('ee-design-parts-no-report')).toHaveTextContent(
      'The merger does not report what it merged, so a step shown as closed may have been merged.')
  })

  it('nothing is said when the merger reports, or when no step is closed', async () => {
    gateway({ ...fx.MOVING, parts: closed, merger_report: 'ok' })
    const first = wrap(<DesignPartsPanel repoRef={fx.REPO} number={fx.NUMBER} />)
    await screen.findByTestId('ee-design-parts')
    expect(screen.queryByTestId('ee-design-parts-no-report')).toBeNull()
    first.unmount()
    gateway({ ...fx.MOVING, merger_report: 'none' })
    wrap(<DesignPartsPanel repoRef={fx.REPO} number={fx.NUMBER} />)
    await screen.findByTestId('ee-design-parts')
    expect(screen.queryByTestId('ee-design-parts-no-report')).toBeNull()
  })
})

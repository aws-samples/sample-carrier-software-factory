/**
 * Issue Radar EE (#347, routes design sections 4, 7 and 10, build step 6): what the person sees of a
 * route in force, on the design's example (parent #300 "CSV export", steps #301 to #306).
 *
 *   - the dependency section of the parent's page and of a step's page draw the whole route, each
 *     step with its state in words and a mark; the arrows are solid and none is hidden, a done step's
 *     too; "taken" is said once to be known to one gateway only
 *   - the Graph view draws a route arrow as a full line, also when the earlier step is done
 *   - the Needs you list draws the route group: its heading and, for each kind of row, the reason,
 *     the link and the action; a row without an issue of its own opens the step or the parent
 *   - a Route row never stands in for the Answer or Approve row that the cards of the pages read
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'

import type { DepsResponse, RouteState } from '../apps/issue-radar-ee/api'
import type { NeedsYou } from '../apps/issue-radar-ee/ee/needsYouApi'
import * as fx from './eeown-needsYouFixtures'
import * as rx from './eeown-routeFixtures'

const depsFn = vi.hoisted(() => vi.fn())
const call = vi.hoisted(() => vi.fn())
const openRef = vi.hoisted(() => vi.fn())
const ctx = vi.hoisted(() => ({
  active: { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.example.com' },
  issues: [] as unknown[],
  pulls: [] as unknown[],
  openRef: null as unknown,
  refreshPrefs: { staleTimeMs: 60000, listPollMs: 0, pollInBackground: false },
  stateFilter: 'open', prStateFilter: 'open', aiLanguage: 'auto', refreshing: false, issuesLoading: false, refresh: vi.fn(),
  openIssues: vi.fn(), setSelectedIssue: vi.fn(), openPulls: vi.fn(), setSelectedPull: vi.fn(),
  setStateFilter: vi.fn(), clearFilters: vi.fn(), setQuery: vi.fn(), setPrStateFilter: vi.fn(), clearPrFilters: vi.fn(), setPrQuery: vi.fn(),
  openSettings: vi.fn(), openCrews: vi.fn(), toggleLabel: vi.fn(), repoLabels: [] as unknown[],
  sortedRepoLabels: [], countByLabel: new Map(), needsTriage: () => false,
}))
ctx.openRef = openRef
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const mod = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...mod, issueRadarApi: { ...mod.issueRadarApi, deps: depsFn }, setupCall: call }
})

const { default: DepsSection } = await import('../apps/issue-radar-ee/components/DepsSection')
const { default: GraphView } = await import('../apps/issue-radar-ee/views/GraphView')
const { default: NeedsYouPanel } = await import('../apps/issue-radar-ee/ee/NeedsYouPanel')
const { default: IssueNeedsYouCard, IssueQuestion } = await import('../apps/issue-radar-ee/ee/IssueNeedsYouCard')
const { rowOf } = await import('../apps/issue-radar-ee/ee/needsYouApi')
const { layoutRoute, routeToDraw, stepsBefore } = await import('../apps/issue-radar-ee/lib/routes')
const { routeStateWord } = await import('../apps/issue-radar-ee/lib/routeWords')
const { rowReason } = await import('../apps/issue-radar-ee/ee/issuesCopy')
const store = await import('../apps/issue-radar-ee/ee/placeStore')
const { NeedsYouChips, NeedsYouFilterRow, showNeedsYouRow, pickOf } = await import('../apps/issue-radar-ee/ee/needsYouFilter')
const { repoScopeKey } = await import('../apps/issue-radar-ee/lib/links')
const { resetNeedsLink } = await import('../apps/issue-radar-ee/ee/needsLink')

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

/** The words of each state, as the page says them (the host's change request is a "merge request"). */
const WORDS: Record<RouteState, string> = {
  waits: 'waits', free: 'free', taken: 'taken', pr_open: 'merge request open', needs_you: 'needs you', dropped: 'dropped', done: 'done',
}

function show(deps: DepsResponse) {
  depsFn.mockResolvedValue(deps)
  ctx.issues = rx.issuesFor(deps)
}

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} disconnect() {} unobserve() {} } as never
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1200, height: 800 } as DOMRect)
})
beforeEach(() => {
  depsFn.mockReset()
  openRef.mockReset()
  call.mockReset()
  ctx.pulls = []
  for (const f of [ctx.openIssues, ctx.setSelectedIssue, ctx.openPulls, ctx.setSelectedPull, ctx.openSettings, ctx.openCrews]) f.mockReset()
})

describe('the order of the example as laid out', () => {
  it('puts a step after the longest chain before it, and keeps every arrow', () => {
    const layout = layoutRoute(rx.ROUTE)
    const col = (n: number) => layout.boxes.find((b) => b.step === n)!.col
    expect([301, 302, 303, 304, 305, 306].map(col)).toEqual([0, 1, 2, 2, 0, 3])
    expect(layout.lines.map((l) => `${l.from}>${l.to}`)).toEqual(['301>302', '302>303', '302>304', '303>306', '304>306', '305>306'])
    expect(stepsBefore(rx.ROUTE, 306)).toEqual([303, 304, 305])
  })

  it('draws a step an arrow names even when the route lists it nowhere', () => {
    const layout = layoutRoute({ parent: 1, steps: [2], edges: [[2, 3]], held: null })
    expect(layout.boxes.map((b) => b.step)).toEqual([2, 3])
    expect(layout.lines).toHaveLength(1)
  })

  it('gives a dropped step the route it left, or its parent alone when no route is in force', () => {
    const withRoute = routeToDraw(rx.MID_RUN, 307)!
    expect(withRoute.steps).toEqual([301, 302, 303, 304, 305, 306, 307])
    expect(withRoute.edges).toHaveLength(6)
    // No route in force: only the dropped step carries a state, and it stands under its parent.
    const alone = routeToDraw({ schema: 1, edges: [], routes: [], nodes: { 307: rx.MID_RUN.nodes['307'] } }, 307)!
    expect(alone).toEqual({ parent: 300, steps: [307], edges: [], held: null })
    expect(routeToDraw(rx.MID_RUN, 999)).toBeNull()
    expect(routeToDraw({ ...rx.MID_RUN, routes: undefined }, 999)).toBeNull()
  })
})

describe.each(Object.entries(WORDS))('the state %s', (state, word) => {
  it(`is said "${word}"`, () => {
    expect(routeStateWord(state as RouteState, 'merge request')).toBe(word)
  })
})

describe("the parent's page", () => {
  it('draws the whole route with each step in words, on day one', async () => {
    show(rx.DAY_ONE)
    wrap(<DepsSection number={300} kind="issue" />)
    expect(await screen.findByTestId('route-block')).toHaveAttribute('data-route-parent', '300')
    expect(screen.getByTestId('route-parent')).toHaveTextContent('CSV export')
    const states = { 301: 'free', 302: 'waits', 303: 'waits', 304: 'waits', 305: 'needs you', 306: 'waits' }
    for (const [n, word] of Object.entries(states)) expect(screen.getByTestId(`route-state-${n}`)).toHaveTextContent(word)
    expect(screen.getByTestId('route-step-305')).toHaveAccessibleName('#305 Masha creates a bucket and credentials: needs you')
  })

  it('draws every state later in the run, with the dropped step beside the route', async () => {
    show(rx.MID_RUN)
    wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    const states = { 301: 'done', 302: 'done', 303: 'merge request open', 304: 'taken', 305: 'needs you', 306: 'waits', 307: 'dropped' }
    for (const [n, word] of Object.entries(states)) {
      expect(screen.getByTestId(`route-state-${n}`)).toHaveTextContent(new RegExp(`^${word}$`))
      expect(screen.getByTestId(`route-step-${n}`)).toHaveAttribute('data-state', Object.entries(WORDS).find(([, w]) => w === word)![0])
    }
  })

  it('draws all seven states on one page', async () => {
    show(rx.ALL_STATES)
    wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    const seen = new Set([301, 302, 303, 304, 305, 306, 307].map((n) => screen.getByTestId(`route-step-${n}`).getAttribute('data-state')))
    expect([...seen].sort()).toEqual(Object.keys(WORDS).sort())
  })

  it('draws each arrow as a solid line, also between steps that are done', async () => {
    show(rx.MID_RUN)
    wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    const edges = ['301-302', '302-303', '302-304', '303-306', '304-306', '305-306']
    for (const e of edges) {
      const line = screen.getByTestId(`route-edge-${e}`)
      expect(line).toHaveAttribute('data-source', 'route')
      expect(line).not.toHaveAttribute('stroke-dasharray')
      expect(line).toHaveAttribute('stroke', 'var(--muted-strong)')
    }
    // #301 and #302 are both done: that arrow is drawn all the same.
    expect(screen.getAllByTestId(/^route-edge-/)).toHaveLength(edges.length)
  })

  it('paints with the theme variables only', async () => {
    show(rx.ALL_STATES)
    const { container } = wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    // What the route block paints itself: its arrows, their heads, and the colour of each mark and word.
    const lines = [...container.querySelectorAll('[data-testid^="route-edge-"], marker path')]
    const words = [...container.querySelectorAll<HTMLElement>('[data-testid^="route-step-"] [style]')]
    const colours = [
      ...lines.flatMap((el) => [el.getAttribute('stroke'), el.getAttribute('fill')]),
      ...words.map((el) => el.style.color),
    ].filter((c): c is string => !!c && c !== 'none')
    expect(colours.length).toBeGreaterThan(20)
    for (const c of colours) expect(c).toMatch(/^var\(--[a-z-]+\)$/)
    // The mark of a state takes its colour from the same variables as its word: none is a fixed colour.
    expect(container.innerHTML).not.toMatch(/(stroke|fill|color)(="|:\s*)(#|rgb|hsl)/i)
  })

  it('opens a step from its box', async () => {
    show(rx.MID_RUN)
    wrap(<DepsSection number={300} kind="issue" />)
    await userEvent.click(await screen.findByTestId('route-step-304'))
    expect(openRef).toHaveBeenCalledWith({ kind: 'issue', number: 304 })
    await userEvent.click(screen.getByTestId('route-parent'))
    expect(openRef).toHaveBeenLastCalledWith({ kind: 'issue', number: 300 })
  })

  it('says why a route is held', async () => {
    show({ ...rx.DAY_ONE, routes: [{ ...rx.ROUTE, held: 'the route was edited; post it as a new comment' }] })
    wrap(<DepsSection number={300} kind="issue" />)
    expect(await screen.findByTestId('route-held')).toHaveTextContent('Held: the route was edited; post it as a new comment')
  })
})

describe("a step's page", () => {
  it('draws the whole route and marks the page it is on', async () => {
    show(rx.MID_RUN)
    wrap(<DepsSection number={304} kind="issue" />)
    await screen.findByTestId('route-block')
    for (const n of [301, 302, 303, 304, 305, 306, 307]) expect(screen.getByTestId(`route-step-${n}`)).toBeInTheDocument()
    expect(screen.getByTestId('route-step-304')).toHaveAttribute('aria-current', 'true')
    expect(screen.getByTestId('route-step-303')).not.toHaveAttribute('aria-current')
    expect(screen.getAllByTestId(/^route-edge-/)).toHaveLength(6)
  })

  it('still lists the arrows of the step in its blocked-by rows, as route arrows', async () => {
    show(rx.MID_RUN)
    wrap(<DepsSection number={306} kind="issue" />)
    await screen.findByTestId('route-block')
    const rows = screen.getAllByRole('button').filter((b) => /^(The CSV writer|The download button|Masha creates)/.test(b.textContent ?? '') && !b.hasAttribute('data-testid'))
    expect(rows).toHaveLength(3)
    for (const r of rows) expect(r).toHaveTextContent('· route')
  })

  it('draws a step that has no arrow of its own', async () => {
    show(rx.DAY_ONE)
    wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    expect(screen.getByTestId('route-step-305')).toBeInTheDocument()
    const lone = { ...rx.DAY_ONE, edges: [], routes: [{ ...rx.ROUTE, steps: [305], edges: [] }] }
    show(lone as DepsResponse)
    wrap(<DepsSection number={305} kind="issue" />)
    await waitFor(() => expect(screen.getAllByTestId('route-block').length).toBe(2))
  })

  it('draws a dropped step with the route it left', async () => {
    show(rx.MID_RUN)
    wrap(<DepsSection number={307} kind="issue" />)
    await screen.findByTestId('route-block')
    expect(screen.getByTestId('route-step-307')).toHaveAttribute('aria-current', 'true')
    expect(screen.getByTestId('route-state-307')).toHaveTextContent('dropped')
    expect(screen.getAllByTestId(/^route-edge-/)).toHaveLength(6)
  })

  it('draws nothing for an issue that is no part of a route', async () => {
    show(rx.MID_RUN)
    const { container } = wrap(<DepsSection number={999} kind="issue" />)
    await waitFor(() => expect(depsFn).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  it("draws no route on a merge request's page, even one numbered like the parent (review of !474)", async () => {
    show(rx.MID_RUN)
    // The issue's page and the merge request's page side by side, on one answer: once the issue's
    // route is drawn the answer is in, and the merge request's page has drawn none.
    wrap(<><div data-testid="pull-page"><DepsSection number={300} kind="pull" /></div><DepsSection number={300} kind="issue" /></>)
    expect(await screen.findByTestId('route-block')).toHaveAttribute('data-route-parent', '300')
    expect(screen.getAllByTestId('route-block')).toHaveLength(1)
    expect(screen.getByTestId('pull-page')).toBeEmptyDOMElement()
  })
})

describe('the note that "taken" is known to one gateway', () => {
  it('is said once, where a step is taken or free', async () => {
    show(rx.MID_RUN)
    wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    expect(screen.getAllByTestId('route-taken-note')).toHaveLength(1)
    expect(screen.getByTestId('route-taken-note')).toHaveTextContent('"Taken, no merge request yet" is known only to the gateway whose crew took the step')
  })

  it('is said where a free step may be taken elsewhere, not where nothing can be', async () => {
    show(rx.DAY_ONE)
    const first = wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    expect(screen.getByTestId('route-taken-note')).toBeInTheDocument()
    first.unmount()
    const quiet = depsWith({ 301: 'done', 302: 'done', 303: 'pr_open', 304: 'needs_you', 305: 'dropped', 306: 'waits' })
    show(quiet)
    wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    expect(screen.queryByTestId('route-taken-note')).toBeNull()
  })
})

function depsWith(states: Partial<Record<number, RouteState>>) { return rx.depsWith(states) }

describe('the Graph view', () => {
  const renderGraph = (deps: DepsResponse) => {
    show(deps)
    act(() => store.setPlaceParts({ graphFocus: 306 }))
    return wrap(<GraphView />)
  }

  it('draws each route arrow as a full line, also where its earlier step is done', async () => {
    renderGraph(rx.MID_RUN)
    await screen.findByTestId('graph-edge-301-302')
    for (const e of ['301-302', '302-303', '302-304', '303-306', '304-306', '305-306']) {
      const line = screen.getByTestId(`graph-edge-${e}`)
      expect(line).toHaveAttribute('data-source', 'route')
      expect(line).not.toHaveAttribute('stroke-dasharray')
      expect(line).toHaveAttribute('stroke-opacity', '1')
    }
  })

  it('says the state of each step in the route\'s own words on its chip', async () => {
    renderGraph(rx.MID_RUN)
    await screen.findByTestId('graph-edge-301-302')
    const chip = (n: number) => screen.getByRole('button', { name: new RegExp(`^IS-${n}, `) })
    expect(chip(303)).toHaveTextContent('MERGE REQUEST OPEN')
    expect(chip(304)).toHaveTextContent('TAKEN')
    expect(chip(305)).toHaveTextContent('NEEDS YOU')
    expect(chip(306)).toHaveTextContent('WAITS')
    expect(chip(301)).toHaveTextContent('DONE')
  })

  it('draws a route whose steps have no arrow between them', async () => {
    const lone = { ...rx.DAY_ONE, edges: [], routes: [{ ...rx.ROUTE, edges: [] as [number, number][] }] } as DepsResponse
    renderGraph(lone)
    await waitFor(() => expect(screen.getByRole('tab', { name: /FOCUS/i })).toBeInTheDocument())
  })

  it('keeps drawing a dashed inferred arrow dashed beside the route', async () => {
    const deps = rx.depsWith({ 301: 'free', 302: 'waits', 303: 'waits', 304: 'waits', 305: 'needs_you', 306: 'waits' })
    deps.edges.push({ blocker: 305, blocked: 304, source: 'inferred' })
    renderGraph(deps)
    await screen.findByTestId('graph-edge-301-302')
    expect(screen.getByTestId('graph-edge-305-304')).toHaveAttribute('stroke-dasharray', '3 6')
  })
})

describe('the route group of the Needs you list', () => {
  const KINDS = Object.keys(fx.ROUTE_ROWS)

  function mount(list: NeedsYou = fx.ROUTE_LIST) {
    call.mockImplementation(async (_method: string, path: string) => (path.includes('numbers') ? fx.NUMBERS1 : list))
    ctx.repoLabels = fx.LABELS
    // #618: a group shows three rows until it is opened; these tests read every row, so the group is open.
    window.localStorage.setItem('issue-radar-ee:needs-you-open', JSON.stringify(['route']))
    return wrap(<NeedsYouPanel />)
  }
  afterEach(() => window.localStorage.clear())

  it('is drawn with its heading and its count', async () => {
    mount()
    const group = await screen.findByTestId('ee-needs-you-group-route')
    expect(within(group).getByText('Route')).toBeInTheDocument()
    expect(within(group).getByText(String(KINDS.length))).toBeInTheDocument()
    expect(within(group).getAllByTestId('ee-needs-you-row-route')).toHaveLength(KINDS.length)
  })

  it.each(Object.entries(fx.ROUTE_ROWS))('draws a "%s" row with its reason, link and action', async (kind, row) => {
    mount()
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const el = within(group).getAllByTestId('ee-needs-you-row-route').find((r) => r.getAttribute('data-route-kind') === kind)!
    expect(el).toBeTruthy()
    // The reason, as the gateway says it (a refused route's already names its line).
    expect(el).toHaveTextContent(row.reason)
    expect(el).toHaveTextContent(row.title)
    // The link: the issue, or for a held merge request the merge request; a row without one leads to its step or its parent.
    const number = row.ref?.number ?? row.route!.step ?? row.route!.parent
    const sigil = row.ref?.type === 'pull' ? '!' : '#'
    if (number != null) expect(within(el).getByRole('button', { name: `${sigil}${number}` })).toBeInTheDocument()
    else expect(within(el).queryByRole('button', { name: /^[#!]\d+$/ })).toBeNull()
    // The action, in the words of the other groups: a question is answered, the rest open.
    const label = row.action.type === 'repair' ? 'Open the settings' : row.action.type === 'answer' ? 'Answer' : 'Open'
    expect(within(el).getByRole('button', { name: label })).toBeInTheDocument()
  })

  it('links the merge request of a held merge request, and the issue of the others', async () => {
    mount()
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const held = within(group).getAllByTestId('ee-needs-you-row-route').find((r) => r.getAttribute('data-route-kind') === 'held_pr')!
    expect(held).toHaveAttribute('data-needs-ref', 'pull-71')
    await userEvent.click(within(held).getByRole('button', { name: '!71' }))
    expect(ctx.setSelectedPull).toHaveBeenCalledWith(71)
    expect(ctx.openPulls).toHaveBeenCalled()
    await userEvent.click(within(held).getByRole('button', { name: 'Open' }))
    expect(ctx.setSelectedPull).toHaveBeenCalledTimes(2)
    const person = within(group).getAllByTestId('ee-needs-you-row-route').find((r) => r.getAttribute('data-route-kind') === 'person_step')!
    await userEvent.click(within(person).getByRole('button', { name: 'Open' }))
    expect(ctx.setSelectedIssue).toHaveBeenLastCalledWith(302)
    expect(ctx.openIssues).toHaveBeenCalled()
  })

  it('opens the step\'s page, where the answer is written, from the Answer button of a question', async () => {
    mount()
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const q = within(group).getAllByTestId('ee-needs-you-row-route').find((r) => r.getAttribute('data-route-kind') === 'question')!
    await userEvent.click(within(q).getByRole('button', { name: 'Answer' }))
    expect(ctx.setSelectedIssue).toHaveBeenLastCalledWith(303)
  })

  it('opens the step, or the parent, for a row that names no issue of its own', async () => {
    // The backend gives every route row but `not_kept` an issue; a row without one still leads to the step or the parent.
    mount({ ...fx.ROUTE_LIST, groups: [{ key: 'route', count: 2, rows: [{ ...fx.ROUTE_ROWS.gone, ref: null }, fx.ROUTE_ROWS.not_kept] }] })
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const gone = within(group).getAllByTestId('ee-needs-you-row-route').find((r) => r.getAttribute('data-route-kind') === 'gone')!
    expect(gone).not.toHaveAttribute('data-needs-ref')
    await userEvent.click(within(gone).getByRole('button', { name: 'Open' }))
    expect(ctx.setSelectedIssue).toHaveBeenLastCalledWith(300)
    const kept = within(group).getAllByTestId('ee-needs-you-row-route').find((r) => r.getAttribute('data-route-kind') === 'not_kept')!
    await userEvent.click(within(kept).getByRole('button', { name: 'Open the settings' }))
    expect(ctx.openSettings).toHaveBeenCalled()
    expect(ctx.setSelectedIssue).toHaveBeenCalledTimes(1)
  })

  it('is drawn after Fix and before Answer', async () => {
    mount({ ...fx.VIEW_ROUTE })
    await screen.findByTestId('ee-needs-you-group-route')
    const keys = screen.getAllByTestId(/^ee-needs-you-group-/).map((g) => g.getAttribute('data-testid')!.replace('ee-needs-you-group-', ''))
    expect(keys).toEqual(['approve', 'route', 'answer', 'design'])
    expect(screen.getByTestId('ee-needs-you-group-route').firstElementChild).toHaveTextContent('Route')
  })

  it('says a reason as the gateway sent it, and a line once', () => {
    expect(rowReason('route', { reason: 'Cannot post the answer on #300' })).toBe('Cannot post the answer on #300')
    expect(rowReason('route', { reason: 'unknown name', line: 7 })).toBe('Line 7: unknown name')
    expect(rowReason('route', { reason: 'line 7: unknown name', line: 7 })).toBe('line 7: unknown name')
    expect(rowReason('route', { reason: 'two things on line 70', line: 7 })).toBe('Line 7: two things on line 70')
  })
})

describe('a Route row beside the row a page reads', () => {
  const ANSWER_ON_303 = {
    ...fx.ANSWER_131, ref: { type: 'issue' as const, number: 303 }, reason: 'Should the file carry a byte order mark?',
  }
  const LIST: NeedsYou = {
    ...fx.ROUTE_LIST,
    groups: [
      { key: 'route', count: 1, rows: [fx.ROUTE_ROWS.question, fx.ROUTE_ROWS.held_pr] },
      { key: 'answer', count: 1, rows: [ANSWER_ON_303] },
      { key: 'approve', count: 1, rows: [{ ...fx.APPROVE_58, ref: { type: 'pull' as const, number: 71 } }] },
    ],
  }

  it('is not what the issue page or the merge request page finds for that number', () => {
    expect(rowOf(LIST, 'issue', 303)?.kind).toBe('answer')
    expect(rowOf(LIST, 'pull', 71)?.kind).toBe('approve')
    expect(rowOf({ ...LIST, groups: [LIST.groups[0]] }, 'issue', 303)).toBeUndefined()
  })

  it('leaves the crew\'s question on the page of the step', async () => {
    call.mockImplementation(async () => LIST)
    wrap(<IssueQuestion number={303} onChanged={() => {}} />)
    expect(await screen.findByTestId('ee-issue-question')).toHaveTextContent('Should the file carry a byte order mark?')
  })
})

describe('a crew\'s question on a step of a route in force', () => {
  // As the backend lists it: a Route row of kind `question` with the question and the crew, no tier, and no Answer row.
  const ONLY_ROUTE: NeedsYou = {
    ...fx.ROUTE_LIST,
    groups: [{ key: 'route', count: 1, rows: [fx.ROUTE_ROWS.question] }],
  }
  const BODY = { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.example.com' }
  const posts = () => call.mock.calls.filter((c) => c[0] === 'POST' && c[1] === '/needs-you/answer').map((c) => c[2])

  beforeEach(() => {
    call.mockImplementation(async (method: string) => (method === 'GET'
      ? ONLY_ROUTE : { comment_id: 9, url: 'https://gitlab.example.com/northwind/storefront/-/issues/303#note_9', released: true }))
  })

  it('gives the page of the step its question and the answer box', async () => {
    expect(rowOf(ONLY_ROUTE, 'issue', 303)).toBeUndefined()
    wrap(<IssueQuestion number={303} onChanged={() => {}} />)
    const q = await screen.findByTestId('ee-issue-question')
    expect(q).toHaveTextContent('Crew Alpha')
    expect(q).toHaveTextContent('should the file be UTF-8 with a byte order mark?')
    expect(within(q).getByPlaceholderText('Write your answer to crew Alpha…')).toBeInTheDocument()
  })

  it('"Send answer" sends what it sends for an Answer row: the answer, and the release of the crew', async () => {
    const changed = vi.fn()
    wrap(<IssueQuestion number={303} onChanged={changed} />)
    await userEvent.type(await screen.findByPlaceholderText('Write your answer to crew Alpha…'), ' UTF-8 with the mark ')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await waitFor(() => expect(posts()).toEqual([{ ...BODY, number: 303, body: 'UTF-8 with the mark', release: true }]))
    expect(await screen.findByText('Your answer is posted. The crew continues on its own.')).toBeInTheDocument()
    expect(changed).toHaveBeenCalled()
  })

  it('draws the card of the page as the Answer card, leading to the box', async () => {
    wrap(<IssueNeedsYouCard number={303} onChanged={() => {}} />)
    const card = await screen.findByTestId('ee-issue-needs-you')
    expect(card).toHaveTextContent('Crew Alpha asked you a question')
    expect(within(card).getByRole('button', { name: 'Answer' })).toBeInTheDocument()
  })

  it('draws neither for a step another row asks about, nor for an issue the route group does not name', async () => {
    call.mockImplementation(async () => ({ ...ONLY_ROUTE, groups: [{ key: 'route', count: 1, rows: [fx.ROUTE_ROWS.person_step] }] }))
    const { container } = wrap(<><IssueQuestion number={302} onChanged={() => {}} /><IssueNeedsYouCard number={302} onChanged={() => {}} /><IssueQuestion number={999} onChanged={() => {}} /></>)
    await waitFor(() => expect(call).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })
})

describe('a dropped step outside any route', () => {
  // As the backend sends it: route_state "dropped" and no route_parent; the route group row has parent null.
  const LOOSE: DepsResponse = {
    ...rx.MID_RUN,
    nodes: { ...rx.MID_RUN.nodes, 308: { kind: 'issue', state: 'open', title: 'A loose step', route_state: 'dropped' } },
  }

  it('is in no route picture, and nothing breaks for it', async () => {
    expect(routeToDraw(LOOSE, 308)).toBeNull()
    show(LOOSE)
    const { container } = wrap(<DepsSection number={308} kind="issue" />)
    await waitFor(() => expect(depsFn).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
    // The route of #300 is drawn without it.
    show(LOOSE)
    wrap(<DepsSection number={300} kind="issue" />)
    await screen.findByTestId('route-block')
    expect(screen.queryByTestId('route-step-308')).toBeNull()
  })

  it('has its row in the route group, which opens the issue', async () => {
    call.mockImplementation(async (_m: string, path: string) => (path.includes('numbers') ? fx.NUMBERS1 : fx.ROUTE_LIST))
    ctx.repoLabels = fx.LABELS
    wrap(<NeedsYouPanel />)
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const row = within(group).getAllByTestId('ee-needs-you-row-route').find((r) => r.getAttribute('data-route-kind') === 'dropped')!
    expect(fx.ROUTE_ROWS.dropped.route!.parent).toBeNull()
    await userEvent.click(within(row).getByRole('button', { name: '#307' }))
    expect(ctx.setSelectedIssue).toHaveBeenLastCalledWith(307)
  })
})

describe('#508: the two cases of the run !531, as the backend answers them now', () => {
  // A person's step with no tier: #14 dropped from its route, #4 still waiting. The backend sends the dropped
  // row of #14 (titled from the list it reads again) and no row at all for #4, "set the tier" included.
  const RUN: NeedsYou = {
    ...fx.ROUTE_LIST,
    counts: { ...fx.ROUTE_LIST.counts, total: 1, issues: 1, pulls: 0, route: 1 },
    groups: [{ key: 'route', count: 1, rows: [{
      ...fx.ROUTE_ROWS.dropped, ref: { type: 'issue', number: 14 }, title: 'Release: I ask for a second read',
      reason: '#14 was taken out of its route: close it, put it back or take the label off',
      action: { type: 'open', label_key: 'route_dropped', target: { view: 'issue', number: 14 } },
      route: { kind: 'dropped', parent: 12, step: 14 },
    }] }],
  }

  beforeEach(() => {
    call.mockImplementation(async (_m: string, path: string) => (path.includes('numbers') ? fx.NUMBERS1 : RUN))
    ctx.repoLabels = fx.LABELS
  })

  it('draws the dropped step with its title, and no tier row for it', async () => {
    wrap(<NeedsYouPanel />)
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const [row] = within(group).getAllByTestId('ee-needs-you-row-route')
    expect(row).toHaveAttribute('data-route-kind', 'dropped')
    expect(row).toHaveTextContent('Release: I ask for a second read')
    expect(row).toHaveTextContent('#14 was taken out of its route')
    expect(screen.queryByText(/Triage could not decide a tier/)).toBeNull()
  })

  it('draws nothing for the waiting step, and the list filter neither counts it nor gives it a chip', async () => {
    const { container } = wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><NeedsYouChips list="issues" number={4} /></>)
    expect(await screen.findByTestId('ee-filter-issues-needs_you')).toHaveTextContent('Needs you1')
    expect(container.querySelector('[data-testid="ee-needs-you-chip"]')).toBeNull()
  })
})

describe('#522: the merge request the merger holds for a waiting step, as the run of !552 had it', () => {
  // !10 closed #8 as GitLab links it; the backend now sends its row, and none once it is no longer held.
  const HELD: NeedsYou = {
    ...fx.ROUTE_LIST,
    counts: { ...fx.ROUTE_LIST.counts, total: 1, issues: 0, pulls: 0, route: 1 },
    groups: [{ key: 'route', count: 1, rows: [{
      ...fx.ROUTE_ROWS.held_pr, ref: { type: 'pull', number: 10 }, title: 'Add the CSV export end-to-end test doc',
      reason: 'not merged: step #8 waits by its route',
      action: { type: 'open', label_key: 'route_held_pr', target: { view: 'pull', number: 10 } },
      route: { kind: 'held_pr', parent: 2, step: 8 },
    }] }],
  }
  const FREED: NeedsYou = { ...fx.ROUTE_LIST, counts: { ...fx.ROUTE_LIST.counts, total: 0, issues: 0, pulls: 0, route: 0 }, groups: [] }

  it('draws its row on the Overview panel, and takes it away once the merge request is no longer held', async () => {
    let answer = HELD
    call.mockImplementation(async (_m: string, path: string) => (path.includes('numbers') ? fx.NUMBERS1 : answer))
    ctx.repoLabels = fx.LABELS
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={client}><NeedsYouPanel /></QueryClientProvider>)
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const [row] = within(group).getAllByTestId('ee-needs-you-row-route')
    expect(row).toHaveAttribute('data-route-kind', 'held_pr')
    expect(row).toHaveAttribute('data-needs-ref', 'pull-10')
    expect(row).toHaveTextContent('not merged: step #8 waits by its route')
    expect(within(row).getByRole('button', { name: '!10' })).toBeInTheDocument()
    answer = FREED
    await act(async () => { await client.invalidateQueries() })
    await waitFor(() => expect(screen.queryByTestId('ee-needs-you-group-route')).toBeNull())
  })
})

describe('the lists\' chips and Needs you filter, for the route rows', () => {
  beforeEach(() => {
    call.mockImplementation(async () => fx.ROUTE_LIST)
    ctx.repoLabels = fx.LABELS
  })

  it('gives the issue of a route question the answer chip, as an Answer row has', async () => {
    wrap(<NeedsYouChips list="issues" number={303} />)
    expect(await screen.findByTestId('ee-needs-you-chip')).toHaveTextContent('needs you: answer')
  })

  // #494: every other route row with an issue or a merge request has the route chip, as the Overview lists it.
  it.each([300, 302, 307, 310])('gives issue #%i of another route row the route chip', async (n) => {
    wrap(<NeedsYouChips list="issues" number={n} />)
    expect(await screen.findByTestId('ee-needs-you-chip')).toHaveTextContent('needs you: route')
  })

  it('gives the held merge request (!71) the route chip in the merge request list', async () => {
    wrap(<NeedsYouChips list="pulls" number={71} />)
    expect(await screen.findByTestId('ee-needs-you-chip')).toHaveTextContent('needs you: route')
  })

  it('gives !71 the route chip when an earlier row of it has no chip (approved, cannot merge)', async () => {
    const blocked = { ...fx.APPROVED_BLOCKED_58, ref: { type: 'pull' as const, number: 71 } }
    call.mockImplementation(async () => ({ ...fx.ROUTE_LIST, groups: [{ key: 'approve', count: 1, rows: [blocked] }, ...(fx.ROUTE_LIST.groups ?? [])] }))
    wrap(<NeedsYouChips list="pulls" number={71} />)
    expect(await screen.findByTestId('ee-needs-you-chip')).toHaveTextContent('needs you: route')
  })

  it('counts under Needs you every issue and merge request the panel\'s route rows point at', async () => {
    wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><NeedsYouFilterRow list="pulls" pick="needs_you" /></>)
    const rows = Object.values(fx.ROUTE_ROWS)
    const panel = (type: string) => new Set(rows.filter((r) => r.ref?.type === type).map((r) => r.ref!.number)).size
    // #300, #302, #303, #307, #310 (#300 has five rows: one count); !71; not_kept has no ref and counts nowhere.
    expect(panel('issue')).toBe(5)
    expect(await screen.findByTestId('ee-filter-issues-needs_you')).toHaveTextContent(`Needs you${panel('issue')}`)
    expect(screen.getByTestId('ee-filter-pulls-needs_you')).toHaveTextContent(`Needs you${panel('pull')}`)
  })

  it('opens the list on the Needs you pick from a click on a route row, the question and the others (#494)', () => {
    const key = `${repoScopeKey(ctx.active as never)}|issues`
    for (const r of [fx.ROUTE_ROWS.question, fx.ROUTE_ROWS.dropped, fx.ROUTE_ROWS.refused]) {
      showNeedsYouRow(ctx as never, { kind: 'fix', ref: { type: 'issue', number: 145 } })   // a Fix row: no pick
      expect(pickOf(key)).toBeUndefined()
      showNeedsYouRow(ctx as never, { kind: r.kind, ref: r.ref as never, route: r.route })
      expect(pickOf(key)).toBe('needs_you')
    }
  })
})

describe('a route with a step no arrow orders, in the Graph\'s Frontier', () => {
  const graph = (deps: DepsResponse) => {
    show(deps)
    act(() => store.setPlaceParts({ graphFocus: null }))
    return wrap(<GraphView />)
  }
  const STEPS = { 301: 'free', 302: 'waits', 303: 'waits', 304: 'waits', 305: 'needs_you', 306: 'waits' } as const

  it('draws every step of a route with no arrow yet, with its state, instead of an empty Frontier', async () => {
    graph({ ...rx.depsWith(STEPS), edges: [], routes: [{ ...rx.ROUTE, edges: [] }] })
    const block = await screen.findByTestId('graph-unordered-routes')
    for (const n of [301, 302, 303, 304, 305, 306]) expect(within(block).getByTestId(`route-step-${n}`)).toBeInTheDocument()
    expect(within(block).getByTestId('route-state-305')).toHaveTextContent('needs you')
    expect(within(block).queryAllByTestId(/^route-edge-/)).toHaveLength(0)
    expect(screen.queryByText(/no frontier|nothing/i)).toBeNull()
  })

  it('draws a route of one step', async () => {
    graph({ ...rx.depsWith({ 305: 'needs_you' }), edges: [], routes: [{ parent: 300, steps: [305], edges: [], held: null }] })
    const block = await screen.findByTestId('graph-unordered-routes')
    expect(within(block).getByTestId('route-step-305')).toBeInTheDocument()
  })

  it('draws a step the route lists without an arrow beside the ordered ones', async () => {
    const deps = rx.depsWith({ ...STEPS, 307: 'free' })
    graph({ ...deps, routes: [{ ...rx.ROUTE, steps: [...rx.ROUTE.steps, 307] }] })
    const block = await screen.findByTestId('graph-unordered-routes')
    expect(within(block).getByTestId('route-step-307')).toBeInTheDocument()
    expect(within(block).getAllByTestId(/^route-edge-/)).toHaveLength(6)
  })

  it('opens a step from it', async () => {
    graph({ ...rx.depsWith(STEPS), edges: [], routes: [{ ...rx.ROUTE, edges: [] }] })
    await userEvent.click(await screen.findByTestId('route-step-304'))
    expect(openRef).toHaveBeenCalledWith({ kind: 'issue', number: 304 })
  })

  it('draws nothing extra for a route every step of which an arrow orders', async () => {
    graph(rx.MID_RUN)
    await screen.findByRole('tab', { name: /FRONTIER/ })
    await waitFor(() => expect(depsFn).toHaveBeenCalled())
    expect(screen.queryByTestId('graph-unordered-routes')).toBeNull()
  })
})

describe('the route rows have a key, and the bell\'s address names one', () => {
  const rowsOf = (kinds: string[]) => kinds.map((k) => fx.ROUTE_ROWS[k])
  // Two rows that name issue #300 and one that names issue #304, as the backend lists a route's rows.
  const QUESTION_304 = { ...fx.ROUTE_ROWS.question, ref: { type: 'issue' as const, number: 304 }, route: { kind: 'question', parent: 300, step: 304 } }
  const LIST: NeedsYou = {
    ...fx.ROUTE_LIST,
    groups: [{ key: 'route', count: 4, rows: [QUESTION_304, fx.ROUTE_ROWS.refused, fx.ROUTE_ROWS.stalled, fx.ROUTE_ROWS.not_kept] }],
  }
  const QUERY = 'owner=northwind&repo=storefront&provider=gitlab&host=gitlab.example.com'
  const mountAt = (search: string, list: NeedsYou = LIST) => {
    resetNeedsLink()
    window.history.replaceState(null, '', `/issue-radar?${QUERY}&${search}`)
    call.mockImplementation(async (_m: string, path: string) => (path.includes('numbers') ? fx.NUMBERS1 : list))
    ctx.repoLabels = fx.LABELS
    return wrap(<NeedsYouPanel />)
  }
  const seen = vi.fn()
  beforeEach(() => { seen.mockReset(); Element.prototype.scrollIntoView = seen })
  afterEach(() => { window.history.replaceState(null, '', '/'); window.localStorage.clear() })

  it('puts data-route-key on each kind of row, as kind:parent:step with 0 for none', async () => {
    call.mockImplementation(async (_m: string, path: string) => (path.includes('numbers') ? fx.NUMBERS1 : fx.ROUTE_LIST))
    ctx.repoLabels = fx.LABELS
    window.localStorage.setItem('issue-radar-ee:needs-you-open', JSON.stringify(['route']))  // #618: every row is read
    wrap(<NeedsYouPanel />)
    const group = await screen.findByTestId('ee-needs-you-group-route')
    const keys = within(group).getAllByTestId('ee-needs-you-row-route').map((r) => r.getAttribute('data-route-key'))
    expect(keys).toEqual(Object.values(fx.ROUTE_ROWS).map((r) => `${r.route!.kind}:${r.route!.parent ?? 0}:${r.route!.step ?? 0}`))
    expect(keys).toContain('dropped:0:307')
    expect(keys).toContain('not_kept:0:0')
    expect(keys).toContain('refused:300:0')
    expect(rowsOf(['question'])).toHaveLength(1)
  })

  it('focuses the exact row when two route rows name one issue', async () => {
    mountAt('needs=issue-300&route=stalled:300:0')
    await waitFor(() => expect(seen).toHaveBeenCalledTimes(1))
    expect(document.activeElement).toBe(document.querySelector('[data-route-key="stalled:300:0"]'))
    expect(document.activeElement).not.toBe(document.querySelector('[data-route-key="refused:300:0"]'))
    expect(window.location.search).not.toContain('route=')
  })

  it('focuses a question by its step, and a row that names no issue by the key alone', async () => {
    const first = mountAt('needs=issue-304&route=question:300:304')
    await waitFor(() => expect(seen).toHaveBeenCalledTimes(1))
    expect(document.activeElement).toBe(document.querySelector('[data-route-key="question:300:304"]'))
    first.unmount()
    seen.mockReset()
    mountAt('route=not_kept:0:0')
    await waitFor(() => expect(seen).toHaveBeenCalledTimes(1))
    expect(document.activeElement).toBe(document.querySelector('[data-route-key="not_kept:0:0"]'))
  })

  it('does nothing when the list has no such row', async () => {
    mountAt('needs=issue-300&route=stalled:300:9')
    await screen.findByTestId('ee-needs-you-group-route')
    await new Promise((r) => setTimeout(r, 50))
    expect(seen).not.toHaveBeenCalled()
  })

  it('reads only a well-formed key', async () => {
    mountAt('route=%22%5D%2Cx')
    await screen.findByTestId('ee-needs-you-group-route')
    expect(seen).not.toHaveBeenCalled()
  })
})

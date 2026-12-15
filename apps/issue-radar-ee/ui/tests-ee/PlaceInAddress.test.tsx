/**
 * Issue Radar EE (#142): the app's place in the address after `#`, and Back and Forward
 * inside the app. `PlaceInAddress` on a stand-in of the app's context that keeps the
 * same state the real one does (view, tab, issue, merge request, crew, settings page,
 * filters), so the walk reads what the address and the history hold.
 */
import { act, render, screen, waitFor } from '@testing-library/react'
import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'

const Fake = createContext<Record<string, unknown> | null>(null)
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => useContext(Fake) }))

const { default: PlaceInAddress, applyAddress, currentPlace, useSetupInAddress } = await import('../apps/issue-radar-ee/ee/PlaceInAddress')
const hp = await import('../apps/issue-radar-ee/ee/hashPlace')
const store = await import('../apps/issue-radar-ee/ee/placeStore')

const ACTIVE = { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: 'gitlab.example.com' }
const OTHER = { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.example.com' }
/** The repositories connected: one, unless a test connects two. */
let REPOS = [ACTIVE]
const plan = vi.hoisted(() => vi.fn())
vi.mock('../apps/issue-radar-ee/ee/repoSetupApi', () => ({ repoSetupApi: { factoryMerger: plan } }))
const { default: FactoryMerger } = await import('../apps/issue-radar-ee/ee/FactoryMerger')
const ISSUES = [141, 142].map((number) => ({ number, labels: [] }))
/** #751: the closed list holds issue 5 (merged), the open list does not. */
const CLOSED = [5].map((number) => ({ number, labels: [] }))

let ctx: Record<string, any> = {}
/** #751: the list a test starts with is only its newest page; a switch of the state filter shows the previous rows first. */
let START_PARTIAL = false
let STALE_ON_SWITCH = false

function Provider({ children }: { children: ReactNode }) {
  const [active, setActive] = useState(ACTIVE)
  const [mainView, setMainView] = useState('dashboard')
  const [dashboardTab, setDashboardTab] = useState('overview')
  const [selectedIssue, setSelectedIssue] = useState<number | null>(null)
  const [selectedPull, setSelectedPull] = useState<number | null>(null)
  const [crewView, setCrewView] = useState<{ kind: string; id?: string }>({ kind: 'none' })
  const [settingsTarget, setSettingsTarget] = useState<Record<string, unknown>>({ kind: 'general', anchor: 'account' })
  const [query, setQuery] = useState('')
  const [stateFilter, setStateFilter] = useState('open')
  const [issuesPartial, setIssuesPartial] = useState(START_PARTIAL)
  const [issuesStale, setIssuesStale] = useState(false)
  const switchState = (v: string) => { setStateFilter(v); if (STALE_ON_SWITCH && v !== stateFilter) setIssuesStale(true) }
  const [prQuery, setPrQuery] = useState('')
  const [prStateFilter, setPrStateFilter] = useState('open')
  const [selectedLabels, setSelectedLabels] = useState<Set<string>>(new Set())
  const [assignedToMe, setAssignedToMe] = useState(false)
  const [prDraftOnly, setPrDraftOnly] = useState(false)
  const flip = (set: (f: (v: Set<string>) => Set<string>) => void, name: string) =>
    set((v) => { const n = new Set(v); if (n.has(name)) n.delete(name); else n.add(name); return n })
  const value = useMemo(() => ({
    repos: REPOS, active, switchRepo: (r: typeof ACTIVE) => setActive(r),
    mainView, dashboardTab, selectedIssue, selectedPull, crewView, settingsTarget,
    query, setQuery, stateFilter, setStateFilter: switchState, sortKey: 'number', sortDir: 'desc',
    prQuery, setPrQuery, prStateFilter, setPrStateFilter, prSortKey: 'number', prSortDir: 'desc',
    selectedLabels, toggleLabel: (n: string) => flip(setSelectedLabels, n),
    requestedByMe: false, toggleRequestedByMe: vi.fn(), assignedToMe, toggleAssignedToMe: () => setAssignedToMe((v) => !v),
    createdByMember: false, toggleCreatedByMember: vi.fn(),
    prSelectedLabels: new Set<string>(), togglePrLabel: vi.fn(), prAuthoredByMe: false, togglePrAuthoredByMe: vi.fn(),
    prAssignedToMe: false, togglePrAssignedToMe: vi.fn(), prReviewRequestedByMe: false, togglePrReviewRequestedByMe: vi.fn(),
    prDraftOnly, togglePrDraftOnly: () => setPrDraftOnly((v) => !v), prCreatedByMember: false, togglePrCreatedByMember: vi.fn(),
    issues: !issuesStale && stateFilter === 'closed' ? CLOSED : ISSUES, issuesLoading: false,
    issuesPartial, setIssuesPartial, issuesStale, setIssuesStale, pulls: [], pullsLoading: false,
    crews: [{ id: 'c_ab12cd34' }], crewsLoading: false,
    setSelectedIssue, setSelectedPull, setCrewView,
    openDashboard: (tab: string) => { setDashboardTab(tab); setMainView('dashboard') },
    openIssues: () => setMainView('issues'),
    openPulls: () => setMainView('pulls'),
    openCrews: (v?: { kind: string; id?: string }) => { if (v) setCrewView(v); setMainView('crews') },
    openSettings: (t?: Record<string, unknown>) => { setSettingsTarget(t ?? { kind: 'general', anchor: 'account' }); setMainView('settings') },
  }), [selectedLabels, assignedToMe, prDraftOnly, active, mainView, dashboardTab, selectedIssue, selectedPull, crewView, settingsTarget, query, stateFilter, prQuery, prStateFilter, issuesPartial, issuesStale])
  ctx = value
  return <Fake.Provider value={value}>{children}</Fake.Provider>
}

const mount = () => render(<Provider><PlaceInAddress /></Provider>)
const hash = () => window.location.hash
/** Back, as the browser does it: the entry moves, then `popstate`. */
async function back() {
  await act(async () => {
    await new Promise<void>((resolve) => {
      window.addEventListener('popstate', () => resolve(), { once: true })
      window.history.back()
    })
  })
}

describe('the place in the address (#142)', () => {
  it('Overview, an issue, another issue, Back, Back: each place is found again', async () => {
    mount()
    await waitFor(() => expect(hash()).toBe('#/overview'))
    const start = window.history.length
    act(() => { ctx.openIssues(); ctx.setSelectedIssue(141) })
    await waitFor(() => expect(hash()).toBe('#/issues/141'))
    act(() => ctx.setSelectedIssue(142))
    await waitFor(() => expect(hash()).toBe('#/issues/142'))
    expect(window.history.length).toBe(start + 2)
    await back()
    await waitFor(() => expect(ctx.selectedIssue).toBe(141))
    expect(hash()).toBe('#/issues/141')
    await back()
    await waitFor(() => expect(ctx.mainView).toBe('dashboard'))
    expect(ctx.dashboardTab).toBe('overview')
    expect(hash()).toBe('#/overview')
  })

  it('an address with an issue after # opens that issue', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/142`)
    mount()
    await waitFor(() => expect(ctx.selectedIssue).toBe(142))
    expect(ctx.mainView).toBe('issues')
    expect(hash()).toBe('#/issues/142')
  })

  it('a filter changes the address without a new history entry', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues`)
    mount()
    await waitFor(() => expect(ctx.mainView).toBe('issues'))
    const start = window.history.length
    act(() => ctx.setQuery('login'))
    await waitFor(() => expect(hash()).toBe('#/issues?q=login'))
    act(() => ctx.setStateFilter('closed'))
    await waitFor(() => expect(hash()).toBe('#/issues?q=login&state=closed'))
    expect(window.history.length).toBe(start)
  })

  it('labels, person filters and the Needs-you pick are in the address and come back from it', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues`)
    mount()
    await waitFor(() => expect(ctx.mainView).toBe('issues'))
    const start = window.history.length
    act(() => { ctx.toggleLabel('bug'); ctx.toggleLabel('area: ui'); ctx.toggleAssignedToMe() })
    await waitFor(() => expect(hash()).toBe('#/issues?labels=area%253A%2520ui%2Cbug&me=assigned'))
    expect(window.history.length).toBe(start)
    // opened elsewhere: the same filters
    window.history.replaceState(null, '', `${window.location.pathname}#/pulls?me=draft&pick=needs_you`)
    window.dispatchEvent(new PopStateEvent('popstate'))
    await waitFor(() => expect(ctx.prDraftOnly).toBe(true))
    const filter = await import('../apps/issue-radar-ee/ee/needsYouFilter')
    expect(filter.pickOf(filter.pickKey('gitlab:gitlab.example.com:northwind/mobile-api', 'pulls'))).toBe('needs_you')
    filter.putPick(filter.pickKey('gitlab:gitlab.example.com:northwind/mobile-api', 'pulls'), undefined)
  })

  it('a repository the address names that is not connected here opens the view without the item, and says so', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/141?repo=gitlab%3Agitlab.example.com%3Anorthwind%2Fgone`)
    mount()
    expect(await screen.findByTestId('ee-place-not-found')).toHaveTextContent('northwind/gone')
    expect(ctx.mainView).toBe('issues')
    expect(ctx.selectedIssue).toBeNull()
  })

  it('an address that names nothing opens the nearest place with a line that says so', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/999`)
    mount()
    expect(await screen.findByTestId('ee-place-not-found')).toHaveTextContent('#999')
    window.history.replaceState(null, '', `${window.location.pathname}#/nowhere`)
  })

  it('#751: the address of a closed issue switches to the closed list, which holds it, with no line', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/5`)
    mount()
    await waitFor(() => expect(ctx.stateFilter).toBe('closed'))
    expect(ctx.selectedIssue).toBe(5)
    expect(ctx.mainView).toBe('issues')
    await waitFor(() => expect(hash()).toBe('#/issues/5?state=closed'))
    expect(screen.queryByTestId('ee-place-not-found')).toBeNull()
  })

  it('#751: an issue neither list holds still gets the line, in the closed list', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/998`)
    mount()
    expect(await screen.findByTestId('ee-place-not-found')).toHaveTextContent('#998')
    expect(ctx.stateFilter).toBe('closed')
  })

  it('#751: an address that asks for the open list keeps it', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/5?state=open`)
    mount()
    expect(await screen.findByTestId('ee-place-not-found')).toHaveTextContent('#5')
    expect(ctx.stateFilter).toBe('open')
  })

  it('#751: a list that is only its newest page is no answer: the switch waits for the whole list', async () => {
    START_PARTIAL = true
    try {
      window.history.replaceState(null, '', `${window.location.pathname}#/issues/5`)
      mount()
      await waitFor(() => expect(ctx.selectedIssue).toBe(5))
      await new Promise((r) => setTimeout(r, 50))
      expect(ctx.stateFilter).toBe('open')
      expect(screen.queryByTestId('ee-place-not-found')).toBeNull()
      act(() => ctx.setIssuesPartial(false))
      await waitFor(() => expect(ctx.stateFilter).toBe('closed'))
      expect(screen.queryByTestId('ee-place-not-found')).toBeNull()
    } finally { START_PARTIAL = false }
  })

  it('#751: while the closed list loads behind the open rows, no line; then the closed list holds the issue', async () => {
    STALE_ON_SWITCH = true
    try {
      window.history.replaceState(null, '', `${window.location.pathname}#/issues/5`)
      mount()
      await waitFor(() => expect(ctx.stateFilter).toBe('closed'))
      expect(ctx.issuesStale).toBe(true)
      expect(ctx.issues.some((i: { number: number }) => i.number === 5)).toBe(false)
      await new Promise((r) => setTimeout(r, 50))
      expect(screen.queryByTestId('ee-place-not-found')).toBeNull()
      act(() => ctx.setIssuesStale(false))
      await waitFor(() => expect(ctx.issues.some((i: { number: number }) => i.number === 5)).toBe(true))
      await new Promise((r) => setTimeout(r, 50))
      expect(ctx.selectedIssue).toBe(5)
      expect(screen.queryByTestId('ee-place-not-found')).toBeNull()
    } finally { STALE_ON_SWITCH = false }
  })

  it('#751: an issue the open list holds opens there', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/141`)
    mount()
    await waitFor(() => expect(ctx.selectedIssue).toBe(141))
    await new Promise((r) => setTimeout(r, 50))
    expect(ctx.stateFilter).toBe('open')
    expect(screen.queryByTestId('ee-place-not-found')).toBeNull()
  })

  it('the Pipeline page off GitHub opens on Lanes, and its address says so', async () => {
    mount()
    await waitFor(() => expect(hash()).toBe('#/overview'))
    act(() => ctx.openDashboard('pipeline'))
    await waitFor(() => expect(hash()).toBe('#/pipeline/lanes'))
  })

  it('an address naming another repository opens that repository\'s settings', async () => {
    REPOS = [ACTIVE, OTHER]
    window.history.replaceState(null, '', `${window.location.pathname}#/settings/repo?repo=gitlab%3Agitlab.example.com%3Anorthwind%2Fstorefront`)
    mount()
    await waitFor(() => expect(ctx.settingsTarget).toMatchObject({ kind: 'repo', owner: 'northwind', repo: 'storefront' }))
    expect(ctx.active).toMatchObject({ repo: 'mobile-api' })  // the settings rows do not switch the active repository
    // and the address keeps naming the repository shown, not the active one
    expect(hash()).toBe('#/settings/repo?repo=gitlab%3Agitlab.example.com%3Anorthwind%2Fstorefront')
    REPOS = [ACTIVE]
  })

  it('a crew of another repository named by the address opens in that repository, not checked against this roster', async () => {
    REPOS = [ACTIVE, OTHER]
    window.history.replaceState(null, '', `${window.location.pathname}#/crews/c_storefront1?repo=gitlab%3Agitlab.example.com%3Anorthwind%2Fstorefront`)
    mount()
    await waitFor(() => expect(ctx.active).toMatchObject({ repo: 'storefront' }))
    expect(ctx.crewView).toEqual({ kind: 'crew', id: 'c_storefront1' })
    REPOS = [ACTIVE]
  })

  it('the merger preview opened by its address reads the plan once, and Back closes it', async () => {
    plan.mockReset()
    plan.mockResolvedValue({ digest: 'd', text: 'plan text', summary: { merger: { was: 'builtin' }, notes: [], labels: [],
      decides: { humans: [], automerge: [], triager: [], feature_branches: 'feature/*', own_accounts: [], page_humans: [] } } })
    const { QueryClient, QueryClientProvider } = await import('@tanstack/react-query')
    const client = new QueryClient()
    window.history.replaceState(null, '', `${window.location.pathname}#/settings/repo`)
    window.history.pushState(null, '', `${window.location.pathname}#/settings/repo/merger`)
    render(<QueryClientProvider client={client}><Provider><PlaceInAddress /><FactoryMerger binding="b1" onDone={() => undefined} onHold={() => undefined} /></Provider></QueryClientProvider>)
    expect(await screen.findByTestId('ee-factory-merger-plan')).toBeTruthy()
    expect(plan).toHaveBeenCalledTimes(1)
    await back()
    await waitFor(() => expect(screen.queryByTestId('ee-factory-merger-plan')).toBeNull())
    expect(hash()).toBe('#/settings/repo')
  })

  it('a crew the address names that is not on the roster says so', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/crews/c_gone`)
    mount()
    await waitFor(() => expect(ctx.mainView).toBe('crews'))
    // the roster's rule: a crew it does not have opens its first crew, and the line says so
    await waitFor(() => expect(ctx.crewView).toEqual({ kind: 'crew', id: 'c_ab12cd34' }))
    expect(await screen.findByTestId('ee-place-not-found')).toHaveTextContent('c_gone')
  })

  it('an edit address of a crew not on the roster leaves no edit in the address', async () => {
    window.history.replaceState(null, '', `${window.location.pathname}#/crews/c_gone/edit`)
    mount()
    await waitFor(() => expect(ctx.crewView).toEqual({ kind: 'crew', id: 'c_ab12cd34' }))
    await waitFor(() => expect(store.getPlaceParts().crewDialog).toBeNull())
    await waitFor(() => expect(hash()).toBe('#/crews/c_ab12cd34'))
  })

  it('Back to a place the state already shows still leaves the next change adding an entry', async () => {
    mount()
    await waitFor(() => expect(hash()).toBe('#/overview'))
    act(() => ctx.openIssues())
    await waitFor(() => expect(hash()).toBe('#/issues'))
    // an entry with the same place (as a person's own replaced entry would be)
    window.history.pushState(null, '', `${window.location.pathname}#/issues`)
    await back()
    await new Promise((r) => setTimeout(r, 600))
    act(() => ctx.setSelectedIssue(141))
    await waitFor(() => expect(hash()).toBe('#/issues/141'))
    // an entry was added, not the list's replaced: Back returns to the list
    await back()
    await waitFor(() => expect(hash()).toBe('#/issues'))
  })

  it('the set-up page: opened by its address, Back returns to the app, and Back and Forward still move in the app', async () => {
    function Shell() {
      const [setup, setSetup] = useState(false)
      useSetupInAddress(setup, () => setSetup(true), () => setSetup(false))
      return setup ? <div data-testid="setup-page" /> : <Provider><PlaceInAddress /></Provider>
    }
    window.history.replaceState(null, '', `${window.location.pathname}#/issues/141`)
    render(<Shell />)
    await waitFor(() => expect(ctx.selectedIssue).toBe(141))
    act(() => { window.history.pushState(null, '', `${window.location.pathname}#/setup`); window.dispatchEvent(new PopStateEvent('popstate')) })
    expect(await screen.findByTestId('setup-page')).toBeTruthy()
    await back()
    await waitFor(() => expect(screen.queryByTestId('setup-page')).toBeNull())
    await waitFor(() => expect(ctx.selectedIssue).toBe(141))
    act(() => ctx.setSelectedIssue(142))
    await waitFor(() => expect(hash()).toBe('#/issues/142'))
    await back()
    await waitFor(() => expect(ctx.selectedIssue).toBe(141))
  })

  it('every place of the list opens by its address and is written back the same', async () => {
    mount()
    for (const place of hp.EVERY_PLACE) {
      if (place.view === 'setup') continue  // the shell's, outside the app's context: the test below
      const address = hp.formatAddress({ place, query: {} })
      act(() => applyAddress(ctx as never, hp.parseAddress(address)))
      // `#/crews` with a roster opens its first crew, as the app always has (context.tsx's roster rule)
      const want = place.view === 'crews' && !place.crew && !place.dialog ? '/crews/c_ab12cd34' : hp.placePath(place)
      await waitFor(() => expect(hp.placePath(currentPlace(ctx as never, store.getPlaceParts())), address).toBe(want))
    }
  })
})

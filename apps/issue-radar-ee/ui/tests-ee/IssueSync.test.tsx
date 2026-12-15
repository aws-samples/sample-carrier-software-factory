/**
 * Issue Radar EE: the list row and the page of the open issue show the same issue (#36).
 *
 * The list and the page are two react-query caches read on two timers. Before this,
 * a label another person set showed first in whichever read first, and the other kept
 * the old labels until its own read: the row had `tier::1` while the page did not, then
 * the page had `crew: in progress` while the row did not. Now whichever reads a newer
 * `updated_at` writes it into the other at once, with no request of its own.
 *
 * The page is rendered for real (`components/IssueDetail.tsx`) with its children
 * stubbed, as upstream's `IssueRadarIssueDetailCoverage` does; the list is its cache.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act, render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Issue, IssueDetailData, IssueDetailResponse, IssuesResponse } from '../apps/issue-radar-ee/api'

const api: Record<string, ReturnType<typeof vi.fn>> = { issueDetail: vi.fn(), issueAi: vi.fn(), issues: vi.fn() }
// The real provider (the list tests) calls more routes; they stay unanswered.
const apiProxy = new Proxy(api, { get: (t, p: string) => (t[p] ??= vi.fn(() => new Promise(() => {}))) })
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<object>()),
  issueRadarApi: apiProxy,
}))
const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))
vi.mock('../apps/issue-radar-ee/components/RefMarkdown', () => ({ default: () => null }))
vi.mock('../apps/issue-radar-ee/components/InvestigateButton', () => ({ default: () => null }))
vi.mock('../apps/issue-radar-ee/components/AiSummaryCard', () => ({ default: () => null }))
vi.mock('../apps/issue-radar-ee/ee/DesignCard', () => ({ default: () => null, useIsDesignIssue: () => false }))
vi.mock('../apps/issue-radar-ee/ee/DesignPartsPanel', () => ({ default: () => null }))
vi.mock('../apps/issue-radar-ee/ee/IssueNeedsYouCard', () => ({ default: () => null, IssueQuestion: () => null }))
vi.mock('../apps/issue-radar-ee/ee/ActingAsLine', () => ({ default: () => null }))

const IssueDetail = (await import('../apps/issue-radar-ee/components/IssueDetail')).default
const sync = await import('../apps/issue-radar-ee/ee/issueSync')
const realContext = await vi.importActual<typeof import('../apps/issue-radar-ee/context')>('../apps/issue-radar-ee/context')

const REF = { provider: 'gitlab', host: 'gitlab.example.test', owner: 'team', repo: 'app' }
const T0 = '2026-11-15T00:18:00Z'
const T1 = '2026-11-15T00:24:27Z'

const row = (over: Partial<Issue> = {}): Issue => ({
  number: 35, title: 'Blocks stay', url: 'https://gitlab.example.test/team/app/-/issues/35',
  labels: ['factory'], comments: 1, state: 'open', assignees: [], updated_at: T0, ...over,
})
const detail = (over: Partial<IssueDetailData> = {}): IssueDetailData => ({
  number: 35, title: 'Blocks stay', body: '', state: 'open', state_reason: null,
  url: 'https://gitlab.example.test/team/app/-/issues/35', author: 'ada', author_association: null,
  created_at: T0, updated_at: T0, closed_at: null, closed_by: null, comments: 1, locked: false,
  labels: [{ name: 'factory', color: '0000ff', description: 'the factory works it' }],
  assignees: [], milestone: null, reactions: null, ...over,
})
const answer = (d: IssueDetailData, fromCache = false): IssueDetailResponse => ({
  owner: REF.owner, repo: REF.repo, number: d.number, detail: d, timeline: [], from_cache: fromCache,
})

let client: QueryClient
let scopeKey: string
const listKey = (state: string) => ['issue-radar-ee', 'issues', scopeKey, state]
const detailKey = () => ['issue-radar-ee', 'issue', scopeKey, 35]
const listRow = (state = 'open') =>
  client.getQueryData<IssuesResponse>(listKey(state))?.issues.find((i) => i.number === 35)
const pageLabels = () => client.getQueryData<IssueDetailResponse>(detailKey())?.detail.labels.map((l) => l.name)

function renderPage(issue: Issue) {
  const view = render(<QueryClientProvider client={client}><IssueDetail issue={issue} /></QueryClientProvider>)
  return {
    ...view,
    // The list read again: the context hands the page the new row.
    listRead: (next: Issue) => view.rerender(<QueryClientProvider client={client}><IssueDetail issue={next} /></QueryClientProvider>),
  }
}

beforeEach(async () => {
  vi.clearAllMocks()
  const { repoScopeKey } = await import('../apps/issue-radar-ee/lib/links')
  scopeKey = repoScopeKey(REF as never)
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  ctx.value = {
    active: REF,
    colorByName: new Map([['factory', '0000ff'], ['tier::1', 'ff0000'], ['crew: in progress', '00ff00']]),
    memberRoleByLogin: new Map(), repoLabels: [], countByLabel: new Map(), canWrite: false,
    stateFilter: 'open', me: null,
    refreshPrefs: { detailPollMs: 30_000, pollInBackground: false },
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    refStack: [], aiLanguage: 'auto', openRef: vi.fn(),
  }
  api.issueAi.mockResolvedValue({ owner: REF.owner, repo: REF.repo, number: 35, summary: '', suggested_labels: [], generated_at: null, from_cache: true })
})

describe('the list row and the page of one issue', () => {
  it('shows on the list what the page read, when the page read is newer', async () => {
    client.setQueryData<IssuesResponse>(listKey('open'), { owner: REF.owner, repo: REF.repo, issues: [row()], from_cache: false })
    client.setQueryData<IssuesResponse>(listKey('closed'), { owner: REF.owner, repo: REF.repo, issues: [], from_cache: false })
    const newer = detail({ updated_at: T1, labels: [
      { name: 'factory', color: '0000ff', description: '' }, { name: 'crew: in progress', color: '00ff00', description: '' },
    ], assignees: ['bode'], comments: 2 })
    api.issueDetail.mockResolvedValue(answer(newer))
    renderPage(row())
    await waitFor(() => expect(listRow()?.labels).toEqual(['factory', 'crew: in progress']))
    expect(listRow()).toMatchObject({ assignees: ['bode'], comments: 2, updated_at: T1 })
    expect(client.getQueryData<IssuesResponse>(listKey('closed'))?.issues).toEqual([]) // no row added
  })

  it('shows on the page what the list read, when the list read is newer, with no request', async () => {
    api.issueDetail.mockResolvedValue(answer(detail()))
    const page = renderPage(row())
    await waitFor(() => expect(pageLabels()).toEqual(['factory']))
    const calls = api.issueDetail.mock.calls.length
    act(() => page.listRead(row({ labels: ['factory', 'tier::1'], updated_at: T1 })))
    await waitFor(() => expect(pageLabels()).toEqual(['factory', 'tier::1']))
    const labels = client.getQueryData<IssueDetailResponse>(detailKey())!.detail.labels
    expect(labels[0]).toEqual({ name: 'factory', color: '0000ff', description: 'the factory works it' }) // kept
    expect(labels[1]).toEqual({ name: 'tier::1', color: 'ff0000', description: '' })
    expect(page.container.textContent).toContain('tier::1')
    expect(api.issueDetail.mock.calls.length).toBe(calls)
  })

  it('lets a newer row win over an older page read', async () => {
    client.setQueryData<IssuesResponse>(listKey('open'), { owner: REF.owner, repo: REF.repo, issues: [row({ labels: ['factory', 'tier::1'], updated_at: T1 })], from_cache: false })
    api.issueDetail.mockResolvedValue(answer(detail()))
    renderPage(row({ labels: ['factory', 'tier::1'], updated_at: T1 }))
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalled())
    await waitFor(() => expect(pageLabels()).toEqual(['factory', 'tier::1'])) // the row is newer: the page follows
    expect(listRow()?.labels).toEqual(['factory', 'tier::1'])
  })

  it('also patches the first page of a cold start, which the list shows until the full list arrives', async () => {
    const firstPage = ['issue-radar-ee', 'issues-first-page', scopeKey]
    client.setQueryData<IssuesResponse>(firstPage, { owner: REF.owner, repo: REF.repo, issues: [row()], from_cache: false, partial: true })
    api.issueDetail.mockResolvedValue(answer(detail({ updated_at: T1, labels: [{ name: 'tier::1', color: 'ff0000', description: '' }] })))
    renderPage(row())
    await waitFor(() => expect(client.getQueryData<IssuesResponse>(firstPage)?.issues[0].labels).toEqual(['tier::1']))
  })

  it('keeps the page state and its close details when a newer row says otherwise', async () => {
    api.issueDetail.mockResolvedValue(answer(detail({ state: 'closed', state_reason: 'completed', closed_at: T0 })))
    const page = renderPage(row({ state: 'closed' }))
    await waitFor(() => expect(pageLabels()).toEqual(['factory']))
    act(() => page.listRead(row({ state: 'open', labels: ['factory', 'tier::1'], updated_at: T1 })))
    await waitFor(() => expect(pageLabels()).toEqual(['factory', 'tier::1']))
    expect(client.getQueryData<IssueDetailResponse>(detailKey())!.detail).toMatchObject({ state: 'closed', state_reason: 'completed', closed_at: T0 })
  })

  it('a new label with no colour in the repository is grey', () => {
    const d = sync.detailFromRow(detail(), row({ labels: ['factory', 'unknown'] }), new Map())
    expect(d.labels[1]).toEqual({ name: 'unknown', color: '888888', description: '' })
  })

  it('sends no request of its own: one read per poll, as before', async () => {
    api.issueDetail.mockResolvedValue(answer(detail())) // read from the code host: no open read (#40)
    renderPage(row())
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalledTimes(1))
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(api.issueDetail).toHaveBeenCalledTimes(1)
  })
})

describe('isNewer', () => {
  it('compares the times, and a missing or unreadable time is never newer', () => {
    expect(sync.isNewer(T1, T0)).toBe(true)
    expect(sync.isNewer(T0, T1)).toBe(false)
    expect(sync.isNewer(T0, T0)).toBe(false)
    expect(sync.isNewer('', T0)).toBe(false)
    expect(sync.isNewer(T0, '')).toBe(true) // a placeholder row has no time
    expect(sync.isNewer('not a time', T0)).toBe(false)
  })
})

function deferred<T>() {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((r) => { resolve = r })
  return { promise, resolve }
}
const pageMark = (c: HTMLElement) => c.querySelector('[data-testid="ee-issue-open-read"]')

describe('the page reads the code host once when it opens (#40)', () => {
  it('after a first paint from the cache: one refresh read before the poll, with a mark until it answers', async () => {
    const fresh = deferred<IssueDetailResponse>()
    api.issueDetail.mockResolvedValueOnce(answer(detail(), true)).mockReturnValueOnce(fresh.promise)
    const page = renderPage(row())
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalledTimes(2)) // the poll is 30 s
    expect(api.issueDetail.mock.calls[0][2]).toEqual({ refresh: false }) // the fast first paint stays
    expect(api.issueDetail.mock.calls[1][2]).toEqual({ refresh: true })
    expect(pageMark(page.container)).not.toBeNull()
    await act(async () => { fresh.resolve(answer(detail({ updated_at: T1, comments: 3 }))) })
    await waitFor(() => expect(pageMark(page.container)).toBeNull())
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(api.issueDetail).toHaveBeenCalledTimes(2)
  })

  it('what the open read brings goes into the list too', async () => {
    client.setQueryData<IssuesResponse>(listKey('open'), { owner: REF.owner, repo: REF.repo, issues: [row()], from_cache: false })
    api.issueDetail.mockResolvedValueOnce(answer(detail(), true))
      .mockResolvedValueOnce(answer(detail({ updated_at: T1, labels: [{ name: 'tier::1', color: 'ff0000', description: '' }] })))
    renderPage(row())
    await waitFor(() => expect(listRow()?.labels).toEqual(['tier::1']))
  })

  it('a first read from the code host is the read: no second one, and no mark', async () => {
    api.issueDetail.mockResolvedValue(answer(detail()))
    const page = renderPage(row())
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(pageMark(page.container)).toBeNull())
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(api.issueDetail).toHaveBeenCalledTimes(1)
  })

  it('a timed poll shows no mark', async () => {
    api.issueDetail.mockResolvedValueOnce(answer(detail(), true)).mockResolvedValueOnce(answer(detail()))
    const page = renderPage(row())
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(pageMark(page.container)).toBeNull())
    const poll = deferred<IssueDetailResponse>()
    api.issueDetail.mockReturnValueOnce(poll.promise)
    // What the 30 s interval does: a refetch of the page's query.
    act(() => { void client.refetchQueries({ queryKey: detailKey() }) })
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalledTimes(3))
    expect(pageMark(page.container)).toBeNull()
    await act(async () => { poll.resolve(answer(detail())) })
  })

  it('opening another issue reads that one once too', async () => {
    api.issueDetail.mockResolvedValue(answer(detail(), true))
    const page = renderPage(row())
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalledTimes(2))
    api.issueDetail.mockResolvedValue(answer(detail({ number: 36 }), true))
    act(() => page.listRead(row({ number: 36 })))
    await waitFor(() => expect(api.issueDetail).toHaveBeenCalledTimes(4))
    expect(api.issueDetail.mock.calls.slice(2).map((c) => [c[1], c[2]])).toEqual([[36, { refresh: false }], [36, { refresh: true }]])
  })
})

describe('the Issues view reads the list once when it opens (#40)', () => {
  const listAnswer = (fromCache: boolean): IssuesResponse => ({ owner: REF.owner, repo: REF.repo, issues: [row()], from_cache: fromCache })
  const issueCalls = () => api.issues.mock.calls.map((c) => c[1])

  function View() {
    const r = realContext.useIssueRadar()
    return (
      <div>
        <span data-testid="mark">{r.issuesOpenReading ? 'on' : 'off'}</span>
        <button data-testid="to-issues" onClick={r.openIssues} />
        <button data-testid="to-settings" onClick={() => r.openSettings()} />
        <button data-testid="pick-35" onClick={() => r.setSelectedIssue(35)} />
        <button data-testid="pick-36" onClick={() => r.setSelectedIssue(36)} />
      </div>
    )
  }
  function renderView() {
    return render(
      <QueryClientProvider client={client}>
        <realContext.IssueRadarProvider repos={[REF as never]} active={REF as never} onSwitch={() => {}} onAddRepo={() => {}}>
          <View />
        </realContext.IssueRadarProvider>
      </QueryClientProvider>,
    )
  }
  const mark = (c: HTMLElement) => c.querySelector('[data-testid="mark"]')!.textContent
  const click = (c: HTMLElement, id: string) => act(() => { (c.querySelector(`[data-testid="${id}"]`) as HTMLElement).click() })

  beforeEach(() => { localStorage.clear() })

  it('opening the view sends one list read, with its mark until it answers; moving between issues sends none', async () => {
    api.issues.mockResolvedValue(listAnswer(false))
    const view = renderView() // opens on the dashboard: the list is read for it, no mark
    await waitFor(() => expect(api.issues).toHaveBeenCalledTimes(1))
    expect(issueCalls()[0]).toMatchObject({ poll: false })
    await waitFor(() => expect(mark(view.container)).toBe('off'))
    const read = deferred<IssuesResponse>()
    api.issues.mockReturnValueOnce(read.promise)
    click(view.container, 'to-issues')
    await waitFor(() => expect(api.issues).toHaveBeenCalledTimes(2))
    expect(issueCalls()[1]).toMatchObject({ poll: true })
    expect(mark(view.container)).toBe('on')
    await act(async () => { read.resolve(listAnswer(false)) })
    await waitFor(() => expect(mark(view.container)).toBe('off'))
    click(view.container, 'pick-35')
    click(view.container, 'pick-36')
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(api.issues).toHaveBeenCalledTimes(2)
    click(view.container, 'to-settings')
    click(view.container, 'to-issues') // opened again: read again
    await waitFor(() => expect(api.issues).toHaveBeenCalledTimes(3))
  })

  it('opening the app on the view: a list from the cache is read once more, a list from the code host is not', async () => {
    localStorage.setItem('kc:issue-radar:ui-state', JSON.stringify({ mainView: 'issues' }))
    api.issues.mockResolvedValueOnce(listAnswer(true)).mockResolvedValueOnce(listAnswer(false))
    const view = renderView()
    await waitFor(() => expect(api.issues).toHaveBeenCalledTimes(2))
    expect(issueCalls().map((c) => c.poll)).toEqual([false, true])
    await waitFor(() => expect(mark(view.container)).toBe('off'))
    view.unmount()
    client.clear()
    api.issues.mockReset().mockResolvedValue(listAnswer(false))
    const again = renderView()
    await waitFor(() => expect(api.issues).toHaveBeenCalledTimes(1))
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(api.issues).toHaveBeenCalledTimes(1)
    expect(mark(again.container)).toBe('off')
  })

  it('a timed list poll shows no mark', async () => {
    localStorage.setItem('kc:issue-radar:ui-state', JSON.stringify({ mainView: 'issues' }))
    api.issues.mockResolvedValue(listAnswer(false))
    const view = renderView()
    await waitFor(() => expect(api.issues).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(mark(view.container)).toBe('off'))
    const poll = deferred<IssuesResponse>()
    api.issues.mockReturnValueOnce(poll.promise)
    act(() => { void client.refetchQueries({ queryKey: ['issue-radar-ee', 'issues', scopeKey, 'open'] }) })
    await waitFor(() => expect(api.issues).toHaveBeenCalledTimes(2))
    expect(mark(view.container)).toBe('off')
    await act(async () => { poll.resolve(listAnswer(false)) })
  })
})

describe('the Merge Requests view reads the list once when it opens (#50)', () => {
  const pullsAnswer = (fromCache: boolean) => ({ owner: REF.owner, repo: REF.repo, pulls: [], from_cache: fromCache })
  const pullCalls = () => api.pulls.mock.calls.map((c) => c[1])

  function View() {
    const r = realContext.useIssueRadar()
    return (
      <div>
        <span data-testid="mark">{r.pullsOpenReading ? 'on' : 'off'}</span>
        <button data-testid="to-pulls" onClick={r.openPulls} />
        <button data-testid="to-settings" onClick={() => r.openSettings()} />
      </div>
    )
  }
  function renderView() {
    return render(
      <QueryClientProvider client={client}>
        <realContext.IssueRadarProvider repos={[REF as never]} active={REF as never} onSwitch={() => {}} onAddRepo={() => {}}>
          <View />
        </realContext.IssueRadarProvider>
      </QueryClientProvider>,
    )
  }
  const mark = (c: HTMLElement) => c.querySelector('[data-testid="mark"]')!.textContent
  const click = (c: HTMLElement, id: string) => act(() => { (c.querySelector(`[data-testid="${id}"]`) as HTMLElement).click() })

  beforeEach(() => {
    localStorage.clear()
    api.pulls = vi.fn()
    api.issues.mockResolvedValue({ owner: REF.owner, repo: REF.repo, issues: [], from_cache: false })
  })

  it('opening it with a list from the cache reads the code host once, with its mark until it answers', async () => {
    localStorage.setItem('kc:issue-radar:ui-state', JSON.stringify({ mainView: 'pulls' }))
    const read = deferred<ReturnType<typeof pullsAnswer>>()
    api.pulls.mockResolvedValueOnce(pullsAnswer(true)).mockReturnValueOnce(read.promise)
    const view = renderView()
    await waitFor(() => expect(api.pulls).toHaveBeenCalledTimes(2))
    expect(pullCalls().map((c) => c.poll)).toEqual([false, true])
    expect(mark(view.container)).toBe('on')
    await act(async () => { read.resolve(pullsAnswer(false)) })
    await waitFor(() => expect(mark(view.container)).toBe('off'))
  })

  it('opening it again reads again', async () => {
    api.pulls.mockResolvedValue(pullsAnswer(false))
    localStorage.setItem('kc:issue-radar:ui-state', JSON.stringify({ mainView: 'pulls' }))
    const view = renderView()
    await waitFor(() => expect(api.pulls).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(mark(view.container)).toBe('off'))
    click(view.container, 'to-settings')
    click(view.container, 'to-pulls')
    await waitFor(() => expect(api.pulls).toHaveBeenCalledTimes(2))
    expect(pullCalls()[1]).toMatchObject({ poll: true })
  })
})

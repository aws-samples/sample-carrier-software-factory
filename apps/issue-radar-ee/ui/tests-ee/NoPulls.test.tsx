/**
 * Issue Radar EE (#126): the merge request list on GitLab uses GitLab's words. A row
 * is `!34`, the footer counts MRs, a search for `!34` finds it, and an open list whose
 * code host has none open says so instead of "No matching Merge Requests. Try
 * clearing a filter in the sidebar.". A list that is empty only because of a search
 * or a filter, and the merged and closed tabs, keep the upstream words.
 */
import { cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import * as fx from './eeown-needsYouFixtures'

const call = vi.fn(async () => fx.PAGE_NEEDS_YOU)
const ctx: Record<string, unknown> = {}
const PR = {
  number: 34, title: 'Docs: a practice-round page', author: 'ee-crew-alpha', state: 'closed', draft: false,
  labels: [], assignees: [], requested_reviewers: [], head: 'feature/practice-round', base: 'main',
  merged_at: '2026-11-12T10:00:00Z', updated_at: '2026-11-12T10:00:00Z', url: `https://${fx.HOST}/x`,
}
const base = {
  active: fx.REPO, stateFilter: 'open', prStateFilter: 'open',
  setStateFilter: vi.fn(), setSelectedIssue: vi.fn(), openIssues: vi.fn(),
  setPrStateFilter: vi.fn(), setSelectedPull: vi.fn(), openPulls: vi.fn(),
  repoLabels: fx.LABELS, colorByName: new Map<string, string>(),
  pulls: [], filteredPulls: [], sortedPulls: [], pullsLoading: false, pullsError: null, pullsPartial: false,
  selectedPull: null, refreshPulls: vi.fn(), pullsRefreshing: false, listDetail: { openDetail: vi.fn() },
  pullsOpenReading: false, prQuery: '', setPrQuery: vi.fn(), pullsUpdatedAt: 1_700_000_000_000,
  prPersonFilterActive: false, prSearchTruncatedAt: 0, canWrite: false,
  checkedPulls: new Set<number>(), togglePullChecked: vi.fn(), clearCheckedPulls: vi.fn(),
}
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))

const PrList = (await import('../apps/issue-radar-ee/components/PrList')).default
const { showNoPulls } = await import('../apps/issue-radar-ee/ee/NoPullsYet')
const { numberQuery } = await import('../apps/issue-radar-ee/ee/issuesCopy')

function show(over: Record<string, unknown> = {}) {
  cleanup()
  for (const k of Object.keys(ctx)) delete ctx[k]
  Object.assign(ctx, base, over)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><PrList /></QueryClientProvider>)
}
const FILTER_WORDS = 'Try clearing a filter in the sidebar.'

describe('the merge request list on GitLab (#126)', () => {
  it('says there are no open merge requests, with no filter to clear', () => {
    show()
    expect(screen.getByTestId('ee-no-pulls').textContent).toContain('No open merge requests')
    expect(screen.queryByText(FILTER_WORDS)).toBeNull()
    expect(screen.getByText('0 MRs')).toBeTruthy()
  })

  it('with no open merge request at all, a search does not hide the reason', () => {
    show({ prQuery: 'docs' })  // clearing it would show nothing more
    expect(screen.getByTestId('ee-no-pulls').textContent).toContain('No open merge requests')
  })

  it('a row is !N and the footer counts MRs', () => {
    show({ prStateFilter: 'merged', pulls: [PR], filteredPulls: [PR], sortedPulls: [PR] })
    expect(screen.getByText('!34')).toBeTruthy()
    expect(screen.getByText('1 MR')).toBeTruthy()
  })

  it('a list emptied by a search keeps the upstream empty state', () => {
    show({ prStateFilter: 'open', pulls: [{ ...PR, state: 'open', merged_at: null }], prQuery: 'nothing' })
    expect(screen.queryByTestId('ee-no-pulls')).toBeNull()  // upstream's "no match your search"
  })
})

describe('showNoPulls', () => {
  const o = { loading: false, error: null, pulls: [PR], personFilter: false, updatedAt: 1 }
  it('only on the open tab: the merged and closed tabs read one page of the closed set', () => {
    for (const state of ['merged', 'closed'] as const) expect(showNoPulls({ ...o, pulls: [], state })).toBe(false)
    expect(showNoPulls({ ...o, state: 'open' })).toBe(false)
  })
  it('says nothing while loading, after an error, under a person filter or before a read', () => {
    for (const over of [{ loading: true }, { error: new Error('x') }, { personFilter: true }, { updatedAt: 0 }]) {
      expect(showNoPulls({ ...o, pulls: [], state: 'open', ...over })).toBe(false)
    }
    expect(showNoPulls({ ...o, pulls: [], state: 'open' })).toBe(true)
  })
})

describe('numberQuery', () => {
  it('drops the sign GitHub or GitLab writes before a number', () => {
    expect(['#34', '!34', '34', 'docs', '#', '!x'].map(numberQuery)).toEqual(['34', '34', '34', 'docs', '#', '!x'])
  })
})

/**
 * Issue Radar EE (#57): the issue list of a repository whose code host has no issue
 * in the chosen state says so, with a link to file one, instead of "No matching
 * Issues. Try clearing a filter in the sidebar."; a list that is empty only because
 * of a search or a filter keeps the upstream words.
 */
import { cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import * as fx from './eeown-needsYouFixtures'

const call = vi.fn(async () => fx.PAGE_NEEDS_YOU)
const ctx: Record<string, unknown> = {}
const base = {
  active: fx.REPO, stateFilter: 'open', prStateFilter: 'open',
  setStateFilter: vi.fn(), setSelectedIssue: vi.fn(), openIssues: vi.fn(),
  setPrStateFilter: vi.fn(), setSelectedPull: vi.fn(), openPulls: vi.fn(),
  repoLabels: fx.LABELS,
  filteredIssues: [], sortedIssues: [], issues: [], issuesLoading: false, issuesError: null, issuesPartial: false,
  colorByName: new Map<string, string>(), selectedIssue: null, refresh: vi.fn(), refreshing: false,
  listDetail: { openDetail: vi.fn() }, query: '', setQuery: vi.fn(), issuesUpdatedAt: 1_700_000_000_000,
}
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))

const IssueList = (await import('../apps/issue-radar-ee/components/IssueList')).default

function show(over: Record<string, unknown> = {}) {
  cleanup()
  for (const k of Object.keys(ctx)) delete ctx[k]
  Object.assign(ctx, base, over)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><IssueList /></QueryClientProvider>)
}
const FILTER_WORDS = 'Try clearing a filter in the sidebar.'

describe('an issue list with no issues (#57)', () => {
  it('says there are no open issues and links to filing one on the code host', () => {
    show()
    const box = screen.getByTestId('ee-no-issues')
    expect(box.textContent).toContain('No open issues')
    const link = screen.getByRole('link', { name: 'File one on GitLab' })
    expect(link.getAttribute('href')).toBe(`https://${fx.HOST}/northwind/storefront/-/issues/new`)
    expect(link.getAttribute('target')).toBe('_blank')
    expect(screen.queryByText(FILTER_WORDS)).toBeNull()
  })

  it('names the state the list shows', () => {
    show({ stateFilter: 'closed' })
    expect(screen.getByTestId('ee-no-issues').textContent).toContain('No closed issues')
  })

  it('on GitHub the link goes to its new-issue page', () => {
    show({ active: { owner: 'octo', repo: 'app', provider: 'github' } })
    expect(screen.getByRole('link', { name: 'File one on GitHub' }).getAttribute('href'))
      .toBe('https://github.com/octo/app/issues/new')
  })

  it('keeps the upstream words when a search or a filter empties a list that has issues', () => {
    show({ issues: fx.ISSUES, filteredIssues: [], sortedIssues: [], query: 'nothing like this' })
    expect(screen.queryByTestId('ee-no-issues')).toBeNull()
    show({ issues: fx.ISSUES, filteredIssues: [], sortedIssues: [], anyFilterActive: true })
    expect(screen.queryByTestId('ee-no-issues')).toBeNull()
    expect(screen.getByText(FILTER_WORDS)).toBeTruthy()
  })

  it('says nothing about issues while the list loads or when it could not be read', () => {
    show({ issuesLoading: true })
    expect(screen.queryByTestId('ee-no-issues')).toBeNull()
    show({ issuesError: new Error('code host answered 502') })
    expect(screen.queryByTestId('ee-no-issues')).toBeNull()
  })

  it('says nothing while the other state\'s list is shown in its place', () => {
    // switching Open -> Closed: the open list stays on screen until the closed one is read
    show({ stateFilter: 'closed', issuesUpdatedAt: 0 })
    expect(screen.queryByTestId('ee-no-issues')).toBeNull()
  })

  it('keeps the upstream words on Azure DevOps', () => {
    show({ active: { owner: 'org/proj', repo: 'app', provider: 'azure' } })
    expect(screen.queryByTestId('ee-no-issues')).toBeNull()
  })
})

/**
 * Issue Radar EE (#711): "Merges here" and "Triages here" on and nothing merging or triaging the
 * repository are two rows of the "Stopped" group of "Needs you", in the words the Activity log has.
 *
 * The answer is `NEEDS_YOU_ROLE_IDLE` of `roleIdleFixtures.ts`, which `tests/ee/test_ee_needs_you.py`
 * (`test_merging_and_triage_on_and_idle_are_two_rows_and_the_fixture_is_the_answer`) holds equal
 * to the backend's own answer of `GET /needs-you`.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { NeedsYou } from '../apps/issue-radar-ee/ee/needsYouApi'
import * as fx from './eeown-needsYouFixtures'
import { NEEDS_YOU_ROLE_IDLE } from './eeown-roleIdleFixtures'

const call = vi.fn()
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  setupCall: call,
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

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
  call.mockImplementation(async (_method: string, path: string) => {
    if (path.startsWith('/needs-you/numbers')) return fx.NUMBERS1
    if (path.startsWith('/needs-you')) return NEEDS_YOU_ROLE_IDLE as unknown as NeedsYou
    throw new Error('refused')
  })
})
afterEach(() => vi.useRealTimers())

describe('"Needs you": set to merge or triage, and nothing does (#711)', () => {
  it('the tile says merging has stopped, and the Stopped group holds both rows', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(NEEDS_YOU_ROLE_IDLE.as_of) })
    wrap(<><NeedYouTile /><NeedsYouPanel /></>)
    expect(await screen.findByText('Merging has stopped')).toBeInTheDocument()
    const group = within(await screen.findByTestId('ee-needs-you-group-stopped'))
    const [merger, triager] = group.getAllByTestId(/^ee-needs-you-row-/)
    expect(merger).toHaveTextContent('Merger')
    expect(merger).toHaveTextContent("Merging is on here and nothing merges: the app's shims are not installed on this gateway (see the Setup page), so no step runs")
    expect(merger).toHaveTextContent('Nothing merges in this repository until a merger runs for it')
    expect(triager).toHaveTextContent('Triager')
    expect(triager).toHaveTextContent('Triage is on here and nothing is triaged: no crew with the role triager exists for this repository')
    expect(triager).toHaveTextContent('No issue is triaged until a triage crew runs for it')
  })

  it('each row opens the settings of the repository', async () => {
    wrap(<NeedsYouPanel />)
    const group = within(await screen.findByTestId('ee-needs-you-group-stopped'))
    const buttons = group.getAllByRole('button', { name: 'Open the settings' })
    expect(buttons).toHaveLength(2)
    await userEvent.click(buttons[1])
    expect(ctx.openSettings).toHaveBeenCalledWith({ kind: 'repo', ...fx.REPO })
  })
})

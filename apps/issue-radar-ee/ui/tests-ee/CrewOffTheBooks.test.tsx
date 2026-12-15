/**
 * #150: a crew that works without writing to the Radar ledger is named on its page,
 * so a page that is behind what the crew did says so.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'


const api = { crew: vi.fn(), setCrewPaused: vi.fn(), resumeCrewModelSwitching: vi.fn(), retireCrew: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<object>()),
  issueRadarApi: api,
}))
vi.mock('../store', async (importOriginal) => ({ ...(await importOriginal<object>()), useAppDispatch: () => vi.fn() }))
const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))

const CrewPageView = (await import('../apps/issue-radar-ee/views/CrewPageView')).default

const crew = {
  schema: 1, id: 'crew-superman', name: 'Superman', avatar_seed: 'crew-superman', avatar_variant: 2,
  agent: 'kirocrew', model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: false, auto_merge: false,
  unattended: true, max_open: 3, worktree_root: '', slot_key: '', enabled: true, paused_reason: '',
  created_at: '2026-11-15T00:00:00Z', retired_at: null,
}

beforeEach(() => {
  vi.clearAllMocks()
  ctx.value = {
    active: { owner: 'o', repo: 'r' },
    refreshPrefs: { listPollMs: 60_000, detailPollMs: 15_000, staleTimeMs: 30_000, pollInBackground: false, prefetchPulls: false },
    setRetiredCrew: vi.fn(),
  }
})

const show = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><CrewPageView crewId="crew-superman" /></MemoryRouter>
  </QueryClientProvider>,
)

describe('A crew working off the books (#150)', () => {
  it('names it on the crew page while the watchdog has it flagged', async () => {
    api.crew.mockResolvedValue({ crew, items: [], events: [], counts: { open: 0 }, off_the_books: true })
    show()
    expect((await screen.findByTestId('crew-off-the-books')).textContent).toContain('without writing to the Radar ledger')
  })

  it('says nothing when the crew records its steps, or on an older gateway', async () => {
    api.crew.mockResolvedValue({ crew, items: [], events: [], counts: { open: 0 } })
    show()
    await screen.findByText('Superman')
    expect(screen.queryByTestId('crew-off-the-books')).toBeNull()
  })
})

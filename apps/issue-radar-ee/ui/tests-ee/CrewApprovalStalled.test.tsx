/**
 * #51: a crew the core parked for an approval nobody answered says so on its page,
 * with the Resume button that lets it go on.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'


const api = {
  crew: vi.fn(), setCrewPaused: vi.fn(), resumeCrewModelSwitching: vi.fn(), retireCrew: vi.fn(),
  releaseCrewApproval: vi.fn(),
}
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

describe('A crew parked for an approval (#51)', () => {
  it('says so, and Resume lets it go on', async () => {
    api.crew.mockResolvedValueOnce({ crew, items: [], events: [], counts: { open: 0 }, approval_stalled: true })
      .mockResolvedValue({ crew, items: [], events: [], counts: { open: 0 }, approval_stalled: false })
    api.releaseCrewApproval.mockResolvedValue({ released: true })
    show()
    expect((await screen.findByTestId('crew-approval-stalled')).textContent).toContain('nobody answered')
    fireEvent.click(screen.getByTestId('crew-approval-resume'))
    await waitFor(() => { expect(api.releaseCrewApproval).toHaveBeenCalledWith({ owner: 'o', repo: 'r' }, 'crew-superman') })
    await waitFor(() => { expect(screen.queryByTestId('crew-approval-stalled')).toBeNull() })
  })

  it('says nothing when the crew is not held, or on an older gateway', async () => {
    api.crew.mockResolvedValue({ crew, items: [], events: [], counts: { open: 0 } })
    show()
    await screen.findByText('Superman')
    expect(screen.queryByTestId('crew-approval-stalled')).toBeNull()
  })
})

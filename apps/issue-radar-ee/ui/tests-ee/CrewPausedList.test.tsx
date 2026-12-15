/**
 * #50: after Pause on a crew's page, the crew list follows at once. Its cached row
 * takes the record the action returned, and the list reads again, so the row and the
 * Paused count do not wait for the list's next poll.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import userEvent from '@testing-library/user-event'


const api = { crew: vi.fn(), setCrewPaused: vi.fn(), resumeCrewModelSwitching: vi.fn(), retireCrew: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<object>()),
  issueRadarApi: api,
}))
// The page's dispatch is the host's store; this test has none.
vi.mock('../store', async (importOriginal) => ({ ...(await importOriginal<object>()), useAppDispatch: () => vi.fn() }))
const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))

const CrewPageView = (await import('../apps/issue-radar-ee/views/CrewPageView')).default

const crew = (over: Record<string, unknown> = {}) => ({
  schema: 1, id: 'crew-andromeda', name: 'Andromeda', avatar_seed: 'crew-andromeda', avatar_variant: 2,
  agent: 'kirocrew', model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: false, auto_merge: false,
  unattended: false, max_open: 3, worktree_root: '', slot_key: '', enabled: true, paused_reason: '',
  created_at: '2026-08-01T00:00:00Z', retired_at: null, ...over,
})
const other = crew({ id: 'crew-whirlpool', name: 'Whirlpool' })
const CREWS_KEY = ['issue-radar-ee', 'crews', 'o/r']

beforeEach(() => {
  vi.clearAllMocks()
  ctx.value = {
    active: { owner: 'o', repo: 'r' },
    refreshPrefs: { listPollMs: 60_000, detailPollMs: 15_000, staleTimeMs: 30_000, pollInBackground: false, prefetchPulls: false },
    setRetiredCrew: vi.fn(),
  }
  api.crew.mockResolvedValue({ crew: crew(), items: [], events: [], counts: { open: 0 } })
  api.setCrewPaused.mockResolvedValue({ crew: crew({ enabled: false, paused_reason: 'Paused by you' }) })
})

describe('Pause on the crew page and the crew list (#50)', () => {
  it("writes the returned record into the crew list's cache and reads the list again at once", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={qc}><MemoryRouter><CrewPageView crewId="crew-andromeda" /></MemoryRouter></QueryClientProvider>)
    qc.setQueryData(CREWS_KEY, { crews: [{ ...crew(), status: 'working' }, { ...other, status: 'idle' }], counts: { paused: 0 } })
    await userEvent.click(await screen.findByTestId('crew-pause-toggle'))
    await waitFor(() => expect(api.setCrewPaused).toHaveBeenCalled())
    await waitFor(() => {
      const list = qc.getQueryData<{ crews: { id: string; enabled: boolean }[] }>(CREWS_KEY)
      expect(list?.crews.find((c) => c.id === 'crew-andromeda')?.enabled).toBe(false)
    })
    const list = qc.getQueryData<{ crews: { id: string; enabled: boolean; status: string; name: string }[]; counts: { paused: number } }>(CREWS_KEY)
    const row = list?.crews.find((c) => c.id === 'crew-andromeda')
    // The returned record has no route status: the row keeps its fields and reads as paused, not idle.
    expect(row).toMatchObject({ status: 'paused', name: 'Andromeda', enabled: false })
    expect(list?.counts.paused).toBe(1)
    expect(list?.crews.find((c) => c.id === 'crew-whirlpool')).toMatchObject({ enabled: true, status: 'idle' })
    expect(qc.getQueryState(CREWS_KEY)?.isInvalidated).toBe(true)
  })
})

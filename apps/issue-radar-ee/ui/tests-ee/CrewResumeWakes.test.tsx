/**
 * #654 (before it #337, point 4): after Resume on a crew's page, the page says when the
 * crew takes its first turn: as soon as something waits for it. Resume gives no turn of
 * its own; the watcher's pass wakes the crew for what changed while it was paused.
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

beforeEach(() => {
  vi.clearAllMocks()
  ctx.value = {
    active: { owner: 'o', repo: 'r' },
    refreshPrefs: { listPollMs: 60_000, detailPollMs: 15_000, staleTimeMs: 30_000, pollInBackground: false, prefetchPulls: false },
    setRetiredCrew: vi.fn(),
  }
  api.crew.mockResolvedValue({ crew: crew({ enabled: false, paused_reason: 'hold' }), items: [], events: [], counts: { open: 0 } })
})

// The page reads the crew again after the action; the server then has it resumed.
const resumedOnTheServer = () => {
  api.crew.mockResolvedValue({ crew: crew(), items: [], events: [], counts: { open: 0 } })
}

const page = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={qc}><MemoryRouter><CrewPageView crewId="crew-andromeda" /></MemoryRouter></QueryClientProvider>)
}

describe('Resume on the crew page (#654)', () => {
  it('says the crew takes a turn as soon as something waits for it', async () => {
    api.setCrewPaused.mockResolvedValue({ crew: crew() })
    page()
    const toggle = await screen.findByTestId('crew-pause-toggle')
    resumedOnTheServer()
    await userEvent.click(toggle)
    const note = await screen.findByTestId('crew-resume-note')
    expect(note.textContent).toBe('Resumed. The crew takes a turn as soon as something waits for it.')
    expect(note.textContent).not.toContain('idle interval')
    expect(note.textContent).not.toContain('taking a turn now')
    expect(api.setCrewPaused).toHaveBeenCalledWith({ owner: 'o', repo: 'r' }, 'crew-andromeda', false)
  })

  it('shows no note after a pause', async () => {
    api.crew.mockResolvedValue({ crew: crew(), items: [], events: [], counts: { open: 0 } })
    api.setCrewPaused.mockResolvedValue({ crew: crew({ enabled: false }) })
    page()
    await userEvent.click(await screen.findByTestId('crew-pause-toggle'))
    await waitFor(() => expect(api.setCrewPaused).toHaveBeenCalled())
    expect(screen.queryByTestId('crew-resume-note')).toBeNull()
  })
})

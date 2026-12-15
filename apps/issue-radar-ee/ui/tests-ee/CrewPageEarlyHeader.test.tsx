/**
 * #380: a click on a crew draws its header at once, from the roster's record, and the
 * stats, work items and log say they are loading until `GET /crew` answers.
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
  schema: 1, id: 'crew-homer', name: 'Homer', avatar_seed: 'crew-homer', avatar_variant: 2,
  agent: 'kirocrew', model: '', extra_prompt: '', labels: ['factory::urgent'], auto_resolve_conflicts: false,
  auto_merge: false, unattended: true, max_open: 3, worktree_root: '', slot_key: '', enabled: true,
  paused_reason: '', created_at: '2026-11-15T00:00:00Z', retired_at: null,
}

beforeEach(() => {
  vi.clearAllMocks()
  ctx.value = {
    active: { owner: 'o', repo: 'r' },
    refreshPrefs: { listPollMs: 60_000, detailPollMs: 15_000, staleTimeMs: 30_000, pollInBackground: false, prefetchPulls: false },
    setRetiredCrew: vi.fn(),
    crews: [{ ...crew, status: 'working' }],
  }
})

const show = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><CrewPageView crewId="crew-homer" /></MemoryRouter>
  </QueryClientProvider>,
)

describe('The crew page before GET /crew answers (#380)', () => {
  it('draws the header from the roster at once, and the rest after the answer', async () => {
    let answer: (v: unknown) => void = () => {}
    api.crew.mockReturnValue(new Promise((resolve) => { answer = resolve }))
    show()
    // Before the answer: name, state and scope are there; the sections say they load.
    expect(screen.getByTestId('crew-name').textContent).toBe('Homer')
    // The roster's own word for its status, as the list beside it shows it.
    expect(screen.getByTestId('crew-state').textContent).toBe('working')
    expect(screen.getByText('factory::urgent')).toBeTruthy()
    expect(screen.getByTestId('crew-page-sections-loading')).toBeTruthy()
    expect(screen.queryByTestId('crew-page-loading')).toBeNull()
    expect(screen.queryByTestId('stat-open-items')).toBeNull()

    answer({ crew, items: [], events: [], counts: { open: 0 } })
    expect(await screen.findByTestId('stat-open-items')).toBeTruthy()
    expect(screen.queryByTestId('crew-page-sections-loading')).toBeNull()
    expect(screen.getByTestId('crew-state').textContent).toBe('idle')
  })

  it('keeps the one loading line for a crew the roster does not hold yet', () => {
    ctx.value = { ...ctx.value, crews: [] }
    api.crew.mockReturnValue(new Promise(() => {}))
    show()
    expect(screen.getByTestId('crew-page-loading')).toBeTruthy()
    expect(screen.queryByTestId('crew-name')).toBeNull()
  })
})

describe('The crew page of a crew created with the default (#629)', () => {
  it('says 0 of 1 and 1 slot free, and at its limit with one open issue', async () => {
    const one = { ...crew, max_open: 1 }
    ctx.value = { ...ctx.value, crews: [{ ...one, status: 'idle' }] }
    api.crew.mockResolvedValue({ crew: one, items: [], events: [], counts: { open: 0 } })
    const first = show()
    expect((await screen.findByTestId('stat-open-items')).textContent).toMatch(/0 \/ 1/)
    expect(document.body.textContent).toMatch(/1 slot free/)
    first.unmount()
    api.crew.mockResolvedValue({ crew: one, items: [], events: [], counts: { open: 1 } })
    show()
    expect((await screen.findByTestId('stat-open-items')).textContent).toMatch(/1 \/ 1/)
    expect(document.body.textContent).not.toMatch(/slots? free/)
  })
})

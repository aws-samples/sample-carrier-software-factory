/**
 * #573: a crew whose scope can take an issue factory.yml leaves out has "Fix scope" under its row:
 * the scope as it is and as it would be, stored after "Apply". A crew whose scope the gateway
 * narrowed shows the note with "Dismiss".
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Crew } from '../apps/issue-radar-ee/api'

const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({
  useIssueRadar: () => ctx.value,
}))
const api = vi.hoisted(() => ({ crewScopeFix: vi.fn(), dismissCrewScopeNote: vi.fn() }))
vi.mock('../apps/issue-radar-ee/api', async (orig) => {
  const real = await orig<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, issueRadarApi: { ...real.issueRadarApi, ...api } }
})

const CrewList = (await import('../apps/issue-radar-ee/components/CrewList')).default

const crew = (over: Partial<Crew> & { status?: string }): Crew => ({
  schema: 1, id: 'c1', name: 'Andromeda', avatar_seed: 'Andromeda', avatar_variant: null,
  agent: 'kirocrew', model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: false,
  auto_merge: false, unattended: false, max_open: 3, worktree_root: '', slot_key: '',
  enabled: true, paused_reason: '', created_at: '2026-08-01T00:00:00Z', retired_at: null,
  ...over,
} as Crew)

const ACTIVE = { provider: 'gitlab', host: 'gitlab.example', owner: 'team', repo: 'app' }
const NOTE = 'Scope narrowed on 2026-11-30: this repository works only issues labelled `factory`. Was: x. Now: y.'

function show(crews: Crew[]) {
  ctx.value = {
    crews, crewsLoading: false, crewsError: null, active: ACTIVE,
    crewView: { kind: 'list' }, setCrewView: vi.fn(),
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    crewFilter: 'all', setCrewFilter: vi.fn(), crewSortKey: 'status', crewSortDir: 'asc',
  }
  const client = new QueryClient()
  const invalidate = vi.spyOn(client, 'invalidateQueries')
  render(<QueryClientProvider client={client}><CrewList onCreate={vi.fn()} /></QueryClientProvider>)
  return invalidate
}

describe('Fix scope and the narrowed note (#573)', () => {
  beforeEach(() => { api.crewScopeFix.mockReset(); api.dismissCrewScopeNote.mockReset() })

  it('shows the old and the new scope and stores the new one after Apply', async () => {
    api.crewScopeFix.mockResolvedValueOnce({ was: ['tier::2'], now: ['factory', 'tier::2'], label: 'factory' })
    api.crewScopeFix.mockResolvedValueOnce({ was: ['tier::2'], now: ['factory', 'tier::2'], label: 'factory' })
    const invalidate = show([crew({ id: 'c1', name: 'Vega', labels: ['tier::2'], status: 'idle', scope_problem: 'p' }),
      crew({ id: 'c2', name: 'Deneb', labels: ['factory'], status: 'idle', scope_problem: null })])
    expect(screen.queryByTestId('crew-scope-fix-c2')).toBeNull()
    fireEvent.click(screen.getByTestId('crew-scope-fix-c1'))
    const panel = await screen.findByTestId('crew-scope-fix-panel-c1')
    expect(api.crewScopeFix).toHaveBeenCalledWith(ACTIVE, 'c1')
    expect(panel.textContent).toContain('tier::2')
    expect(panel.textContent).toContain('factory')
    fireEvent.click(screen.getByTestId('crew-scope-fix-apply-c1'))
    await waitFor(() => expect(api.crewScopeFix).toHaveBeenLastCalledWith(ACTIVE, 'c1', ['factory', 'tier::2']))
    await waitFor(() => expect(screen.queryByTestId('crew-scope-fix-panel-c1')).toBeNull())
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['issue-radar-ee', 'crews'] })
  })

  it('shows the note of a narrowed crew and dismisses it', async () => {
    api.dismissCrewScopeNote.mockResolvedValueOnce({ dismissed: true })
    const invalidate = show([crew({ id: 'c1', name: 'Triage', labels: ['factory'], status: 'idle', scope_problem: null,
      scope_note: NOTE })])
    expect(screen.getByTestId('crew-row-scope-note-c1').textContent).toBe(NOTE)
    expect(screen.queryByTestId('crew-scope-fix-c1')).toBeNull()
    fireEvent.click(screen.getByTestId('crew-scope-note-dismiss-c1'))
    await waitFor(() => expect(api.dismissCrewScopeNote).toHaveBeenCalledWith(ACTIVE, 'c1'))
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ['issue-radar-ee', 'crews'] }))
  })

  it('a crew with neither has no buttons', () => {
    show([crew({ id: 'c1', name: 'Deneb', labels: ['factory'], status: 'idle', scope_problem: null, scope_note: null })])
    expect(screen.queryByTestId('crew-row-scope-actions-c1')).toBeNull()
  })
})

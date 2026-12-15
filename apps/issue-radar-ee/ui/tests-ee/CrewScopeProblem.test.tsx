/**
 * #535: a crew whose scope can take an issue the repository's factory.yml leaves out
 * (`scope.mode: own`) shows the gateway's reason in its roster row, under its summary line,
 * which stays; a crew without the problem shows its scope line alone.
 */
import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Crew } from '../apps/issue-radar-ee/api'

const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({
  useIssueRadar: () => ctx.value,
}))

const CrewList = (await import('../apps/issue-radar-ee/components/CrewList')).default

const crew = (over: Partial<Crew> & { status?: string }): Crew => ({
  schema: 1, id: 'c1', name: 'Andromeda', avatar_seed: 'Andromeda', avatar_variant: null,
  agent: 'kirocrew', model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: false,
  auto_merge: false, unattended: false, max_open: 3, worktree_root: '', slot_key: '',
  enabled: true, paused_reason: '', created_at: '2026-08-01T00:00:00Z', retired_at: null,
  ...over,
} as Crew)

const PROBLEM = "This repository works only issues labelled `factory`, and this crew can take one without it: "
  + '`tier::2` takes an issue without `factory`. Reviews and the merger skip the merge request of such an issue.'

describe('a crew scope outside factory.yml (#535)', () => {
  it('shows the reason in the row of that crew only', () => {
    ctx.value = {
      crews: [
        crew({ id: 'c1', name: 'Vega', labels: ['tier::2'], status: 'idle', scope_problem: PROBLEM }),
        crew({ id: 'c2', name: 'Deneb', labels: ['factory', 'tier::1'], status: 'idle', scope_problem: null }),
      ],
      crewsLoading: false, crewsError: null,
      crewView: { kind: 'crew', id: 'c2' }, setCrewView: vi.fn(),
      listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
      crewFilter: 'all', setCrewFilter: vi.fn(), crewSortKey: 'status', crewSortDir: 'asc',
    }
    // #573: the row of a crew with a scope problem has "Fix scope", which reloads the crews.
    render(<QueryClientProvider client={new QueryClient()}><CrewList onCreate={vi.fn()} /></QueryClientProvider>)
    const problem = screen.getByTestId('crew-row-scope-problem-c1')
    expect(problem.textContent).toBe(PROBLEM)
    expect(problem.getAttribute('title')).toBe(PROBLEM)
    expect(screen.queryByTestId('crew-row-scope-problem-c2')).toBeNull()
    expect(screen.getByTestId('crew-row-c2').textContent).toContain('tier::1')
    // The summary stays: the warning is shown under it, not in its place.
    expect(screen.getByTestId('crew-row-summary-c1').textContent).toContain('tier::2')
  })
})

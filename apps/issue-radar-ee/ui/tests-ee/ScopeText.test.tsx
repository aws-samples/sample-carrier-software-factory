/**
 * Issue Radar EE (#132, #147): a crew's scope reads "tier::1 or tier::2" and "without
 * tier::*", not the stored expression "tier::1 || tier::2", in the crew list too; with
 * OR between rows (#147), one text per block; since #381 the line prints the tree with
 * brackets, as the crew editor shows it.
 */
import { render, screen } from '@testing-library/react'
import type { Crew } from '../apps/issue-radar-ee/api'

const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))

const { scopeText, scopeBlockTexts, scopeLine } = await import('../apps/issue-radar-ee/ee/scopeText')
const CrewList = (await import('../apps/issue-radar-ee/components/CrewList')).default

function crewWith(labels: string[]): Crew {
  return {
    schema: 1, id: 'c1', name: 'Andromeda', avatar_seed: 'Andromeda', avatar_variant: null,
    agent: 'kirocrew', model: '', extra_prompt: '', labels, auto_resolve_conflicts: false,
    auto_merge: false, unattended: false, max_open: 3, worktree_root: '', slot_key: '',
    enabled: true, paused_reason: '', created_at: '2026-08-01T00:00:00Z', retired_at: null, status: 'idle',
  } as unknown as Crew
}

function list(crew: Crew) {
  ctx.value = {
    crews: [crew], crewsLoading: false, crewsError: null,
    crewView: { kind: 'crew', id: 'c1' }, setCrewView: vi.fn(),
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    crewFilter: 'all', setCrewFilter: vi.fn(), crewSortKey: 'status', crewSortDir: 'asc',
  }
  render(<CrewList onCreate={vi.fn()} />)
}

describe('a crew scope in words (#132)', () => {
  it('alternatives and negation', () => {
    expect(scopeText('tier::1 || tier::2')).toBe('tier::1 or tier::2')
    expect(scopeText('!tier::*')).toBe('without tier::*')
    expect(scopeText('!tier::1 || factory::for_triage')).toBe('without tier::1, or with factory::for_triage')
    expect(scopeText('bug')).toBe('bug')
  })

  it('blocks between the ORs (#147)', () => {
    expect(scopeBlockTexts(['!tier::1', '!tier::2', '||', 'factory::for_triage']))
      .toEqual(['without tier::1 and without tier::2', 'factory::for_triage'])
    // #381: the tree, with brackets, as the editor shows it
    expect(scopeLine(['a', 'b', '||', 'c'])).toBe('(a and b) or c')
    expect(scopeLine(['a || b', 'c'])).toBe('(a or b) and c')
    expect(scopeLine(['factory::urgent', '(', 'tier::1', '||', 'tier::2', ')'])).toBe('factory::urgent and (tier::1 or tier::2)')
    expect(scopeLine(['a', '(', 'b', '||', 'c', 'd', ')'])).toBe('a and (b or (c and d))')
    // the triage crew's scope as it is stored (#154): the tree it means, one text
    expect(scopeBlockTexts(['!tier::1 || factory::for_triage', '!tier::2 || factory::for_triage']))
      .toEqual(['(without tier::1 or with factory::for_triage) and (without tier::2 or with factory::for_triage)'])
    expect(scopeLine([])).toBe('')
  })

  it('the crew list row', () => {
    list(crewWith(['tier::1 || tier::2']))
    expect(screen.getByText(/tier::1 or tier::2/)).toBeTruthy()
    expect(screen.queryByText(/\|\|/)).toBeNull()
  })

  it('the crew list row with a nested group (#381)', () => {
    list(crewWith(['factory::urgent', '(', 'tier::1', '||', 'tier::2', ')']))
    expect(screen.getByText(/factory::urgent and \(tier::1 or tier::2\)/)).toBeTruthy()
  })

  it('the crew list row with OR between rows (#147)', () => {
    list(crewWith(['bug', '||', 'urgent']))
    expect(screen.getByText(/bug or urgent/)).toBeTruthy()
    expect(screen.queryByText(/\|\|/)).toBeNull()
  })
})

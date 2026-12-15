/**
 * #50: the crew roster does not move under the pointer. While the pointer is over
 * it, a crew whose status changes (Pause, Resume) keeps its row; the list sorts
 * again when the pointer leaves.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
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

const BEFORE = [
  crew({ id: 'c1', name: 'Andromeda', status: 'working' }),
  crew({ id: 'c2', name: 'Bravo', status: 'idle' }),
  crew({ id: 'c3', name: 'Charlie', status: 'idle' }),
]
// Bravo paused: under the status sort (working, idle, paused) it moves to the end.
const AFTER = [
  BEFORE[0],
  crew({ id: 'c2', name: 'Bravo', status: 'paused', enabled: false, paused_reason: 'Paused by you' }),
  BEFORE[2],
]

const setValue = (crews: Crew[]) => {
  ctx.value = {
    crews, crewsLoading: false, crewsError: null,
    crewView: { kind: 'crew', id: 'c2' }, setCrewView: vi.fn(),
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    crewFilter: 'all', setCrewFilter: vi.fn(), crewSortKey: 'status', crewSortDir: 'asc',
  }
}

const rowIds = () => screen.getAllByTestId(/^crew-row-c[0-9]+$/).map((r) => r.getAttribute('data-testid'))

beforeEach(() => setValue(BEFORE))

describe('CrewList under the pointer (#50)', () => {
  it('keeps the rows where they are while the pointer is over the roster, and sorts when it leaves', () => {
    const view = render(<CrewList onCreate={vi.fn()} />)
    expect(rowIds()).toEqual(['crew-row-c1', 'crew-row-c2', 'crew-row-c3'])
    fireEvent.pointerEnter(screen.getByTestId('crew-roster'))
    setValue(AFTER)
    view.rerender(<CrewList onCreate={vi.fn()} />)
    expect(rowIds()).toEqual(['crew-row-c1', 'crew-row-c2', 'crew-row-c3'])
    fireEvent.pointerLeave(screen.getByTestId('crew-roster'))
    expect(rowIds()).toEqual(['crew-row-c1', 'crew-row-c3', 'crew-row-c2'])
  })

  it('sorts at once when the pointer is elsewhere', () => {
    const view = render(<CrewList onCreate={vi.fn()} />)
    setValue(AFTER)
    view.rerender(<CrewList onCreate={vi.fn()} />)
    expect(rowIds()).toEqual(['crew-row-c1', 'crew-row-c3', 'crew-row-c2'])
  })
})

describe('A crew parked for an approval in the roster (#51)', () => {
  it('is named as that, not idle, and sorts first', () => {
    setValue([BEFORE[0], crew({ id: 'c2', name: 'Bravo', status: 'awaiting_approval' }), BEFORE[2]])
    render(<CrewList onCreate={vi.fn()} />)
    expect(rowIds()).toEqual(['crew-row-c2', 'crew-row-c1', 'crew-row-c3'])
    expect(screen.getByTestId('crew-row-c2').textContent).toContain('Awaiting approval')
  })
})

describe("a triage crew's row when its instructions were not read (#540)", () => {
  it("shows the reason in place of the scope until a later turn reads them", () => {
    const note = 'Not read: git could not update the copy. Next wake retries.'
    setValue([crew({ id: 'c1', name: 'Triage', status: 'idle', labels: ['tier::1'], triage_note: note })])
    const view = render(<CrewList onCreate={vi.fn()} />)
    const line = screen.getByTestId('crew-row-summary-c1')
    expect(line).toHaveTextContent(note)
    expect(line).toHaveAttribute('title', note)
    expect(line.className).toContain('text-warn')
    expect(line.className).toContain('line-clamp-2')  // two lines, never cut before the reason
    setValue([crew({ id: 'c1', name: 'Triage', status: 'idle', labels: ['tier::1'] })])  // read on the next wake
    view.rerender(<CrewList onCreate={vi.fn()} />)
    expect(screen.getByTestId('crew-row-summary-c1')).toHaveTextContent('tier::1')
    expect(screen.getByTestId('crew-row-summary-c1').className).not.toContain('text-warn')
  })
})

/**
 * #512: the free-hands panel on the Overview, rendered from a recorded answer of
 * `GET /crews/coverage` (the gateway of the issue's mockup).
 *
 *   - the first line: the gateway, crews running of all, free slots, the switches
 *   - the rows of the default cut with their columns and the exception lines
 *   - a switch between cuts, kept per repository in the browser
 *   - the crews table, with a scope too long to summarise
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { MOCKUP_COVERAGE } from './eeown-freeHandsFixtures'

const ctx = { active: { owner: 'northwind', repo: 'factory', provider: 'gitlab', host: 'gitlab.example.com' } }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))
const read = vi.fn()
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, setupCall: (...a: unknown[]) => read(...a) }
})

const { default: FreeHandsPanel } = await import('../apps/issue-radar-ee/ee/FreeHandsPanel')

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}><FreeHandsPanel /></QueryClientProvider>)
}

const cells = (row: HTMLElement) => within(row).getAllByRole('cell').map((c) => c.textContent?.replace(/\s+/g, ' ').trim())

beforeEach(() => {
  vi.clearAllMocks()
  window.localStorage.clear()
  read.mockResolvedValue(MOCKUP_COVERAGE)
})

describe('FreeHandsPanel', () => {
  it('says which gateway it counts and that no other is counted', async () => {
    wrap()
    const line = await screen.findByTestId('ee-free-hands-gateway')
    expect(line).toHaveTextContent('kirocrew-factory this gateway · 10 of 11 crews running · 28 of 30 free')
    expect(screen.getByTestId('ee-free-hands')).toHaveTextContent(
      "Only this gateway's crews. Another gateway working the same repository is not counted here.")
    expect(read).toHaveBeenCalledWith('GET', '/crews/coverage?owner=northwind&repo=factory&provider=gitlab&host=gitlab.example.com')
  })

  it('shows the default cut with its columns, exception lines and verdicts', async () => {
    wrap()
    await screen.findByTestId('ee-free-hands')
    expect(screen.getByRole('button', { name: 'tier::' })).toHaveAttribute('aria-pressed', 'true')
    const rows = screen.getAllByTestId('ee-free-hands-row')
    expect(rows.map((r) => cells(r)[0])).toEqual(['tier::2', 'tier::3', 'tier::4', 'tier::5', 'no tier:: label', 'e2e'])
    expect(cells(rows[0])).toEqual(['tier::2', '1', '1', '0', 'factory',
      '3 Fireworks, Grus, Cigarwithout factory: only Cigarwith factory::urgent also: Carina', '8 of 9 free', 'Hands free'])
    expect(within(rows[0]).getAllByTestId('ee-free-hands-note').map((n) => n.textContent?.replace(/\s+/g, ' ')))
      .toEqual(['without factory: only Cigar', 'with factory::urgent also: Carina'])
    expect(cells(rows[1])).toEqual(['tier::3', '0', '0', '15', 'factory+factory::urgent', '1 Cigar', '3 of 3 free', 'Only as an extra'])
    expect(cells(rows[5])[4]).toBe('nothing else')
  })

  it('switches the cut and keeps the choice for the repository', async () => {
    const user = userEvent.setup()
    const first = wrap()
    await screen.findByTestId('ee-free-hands')
    await user.click(screen.getByRole('button', { name: 'factory::' }))
    const rows = screen.getAllByTestId('ee-free-hands-row')
    expect(rows.map((r) => cells(r)[0])).toEqual(['factory::for_triage', 'factory::urgent', 'no factory:: label', 'e2e',
      'factory+tier::5', 'factory+tier::2', 'tier::2'])
    expect(cells(rows[0])).toEqual(['factory::for_triage', '0', '0', '1', '—', '—', '', 'Nobody takes it'])
    first.unmount()
    wrap()
    await screen.findByTestId('ee-free-hands')
    expect(screen.getByRole('button', { name: 'factory::' })).toHaveAttribute('aria-pressed', 'true')
    // Another repository keeps its own choice: none yet, so the route's default.
    const own = ctx.active
    ctx.active = { ...own, repo: 'other' }
    try {
      const second = wrap()
      await vi.waitFor(() => expect(within(second.container).getByRole('button', { name: 'tier::' })).toHaveAttribute('aria-pressed', 'true'))
    } finally {
      ctx.active = own
    }
  })

  it('lists the crews by scope and state, and names a scope too long to summarise', async () => {
    read.mockResolvedValue({ ...MOCKUP_COVERAGE, crews: [...MOCKUP_COVERAGE.crews,
      { crews: ['Long'], scope: 'all of (a, any of (b, c))', state: 'held', too_long: true, slots: { free: 3, total: 3 } }] })
    wrap()
    const rows = await screen.findAllByTestId('ee-free-hands-crews-row')
    expect(cells(rows[0])).toEqual(['Medusa, E2eeg, Fornax, Leo', 'e2e', 'running', '11 of 12 free'])
    expect(cells(rows[5])[2]).toBe('paused')
    expect(cells(rows[6])).toEqual(['Long', 'all of (a, any of (b, c))scope too long to summarise', 'held by this gateway', '3 of 3 free'])
  })

  it('says why a row with busy hands waits, in the words of the issue page (#711)', async () => {
    // `why` as `ee_coverage` answers it (tests/ee/test_ee_should.py, the free-hands test).
    const [tier, ...cuts] = MOCKUP_COVERAGE.cuts
    const busy = { ...tier.rows[3], verdict: 'hands_busy' as const, slots: { free: 0, total: 6 },
      why: 'Waiting: Draco is at its limit of 3, Cocoon is at its limit of 3.' }
    read.mockResolvedValue({ ...MOCKUP_COVERAGE, cuts: [{ ...tier, rows: tier.rows.map((r, i) => (i === 3 ? busy : r)) }, ...cuts] })
    wrap()
    const rows = await screen.findAllByTestId('ee-free-hands-row')
    expect(within(rows[3]).getByTestId('ee-free-hands-why'))
      .toHaveTextContent('Waiting: Draco is at its limit of 3, Cocoon is at its limit of 3.')
    expect(within(rows[0]).queryByTestId('ee-free-hands-why')).toBeNull()  // hands free: nothing to say
  })

  it('shows nothing for a repository with no crew', async () => {
    read.mockResolvedValue({ ...MOCKUP_COVERAGE, crews_total: 0, crews_running: 0, cuts: [], crews: [] })
    const { container } = wrap()
    await vi.waitFor(() => expect(read).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })
})

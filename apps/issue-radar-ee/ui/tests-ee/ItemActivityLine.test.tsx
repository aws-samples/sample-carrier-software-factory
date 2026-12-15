/**
 * Issue Radar EE (#711): the line on the issue and the merge request page (`ee/ItemActivityLine.tsx`),
 * the newest Activity line about the item with a link to the tab filtered to it.
 *
 * The answer is `ITEM_ACTIVITY` of `itemActivityFixtures.ts`, which `tests/ee/test_ee_should.py`
 * (`test_the_pages_fixture_is_the_backends_own_answer`) holds equal to the backend's own answer.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { ITEM_ACTIVITY } from './eeown-itemActivityFixtures'

const read = vi.fn()
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, setupCall: (...a: unknown[]) => read(...a) }
})

const { default: ItemActivityLine, newestFor, bindingsOf } = await import('../apps/issue-radar-ee/ee/ItemActivityLine')
type Answer = Parameters<typeof newestFor>[0]
const answer = ITEM_ACTIVITY as unknown as Answer

const REPO = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: 'gitlab.example.com' }
const OTHER = { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab' as const, host: 'gitlab.example.com' }

function wrap(kind: 'issue' | 'mr', number: number, repoRef = REPO) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}><ItemActivityLine repoRef={repoRef} kind={kind} number={number} /></QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
  read.mockResolvedValue(ITEM_ACTIVITY)
})

describe('ItemActivityLine (#711)', () => {
  it('on an issue whose crews cannot take it: each crew with its cause, and the tab filtered to it', async () => {
    wrap('issue', 131)
    const text = await screen.findByTestId('ee-item-activity-text')
    expect(text).toHaveTextContent('Waiting: Cigar is at its limit of 3, Butterfly is in a turn.')
    const link = screen.getByTestId('ee-item-activity-link')
    expect(link).toHaveTextContent('Activity')
    expect(link.getAttribute('href')).toMatch(/activity/)
    expect(link.getAttribute('href')).toContain('binding=northwind-storefront')
    expect(link.getAttribute('href')).toContain('number=131')
    expect(read).toHaveBeenCalledWith('GET', '/activity?number=131')
  })

  it('on an issue no scope covers: its labels', async () => {
    wrap('issue', 136)
    expect(await screen.findByTestId('ee-item-activity-text'))
      .toHaveTextContent('No crew takes this: no scope covers `tier::2`.')
  })

  it('on a merge request: the merger\'s line, not an issue\'s of the same number', async () => {
    wrap('mr', 58)
    expect(await screen.findByTestId('ee-item-activity-text')).toHaveTextContent('!58 not merged: no human approval on the head commit')
    expect(newestFor(answer, REPO, 'issue', 58)).toBeNull()
  })

  it('a woken issue says so', async () => {
    wrap('issue', 140)
    expect(await screen.findByTestId('ee-item-activity-text')).toHaveTextContent('woken (#140 scope-label): turn started')
  })

  it('nothing about the item, or a line of another repository: no line', async () => {
    const { container } = wrap('issue', 999)
    await vi.waitFor(() => expect(read).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
    expect(bindingsOf(OTHER, answer?.repos)).toEqual([])
    expect(newestFor(answer, OTHER, 'issue', 131)).toBeNull()
    expect(bindingsOf({ ...REPO, owner: 'Northwind' }, answer?.repos)).toEqual(['northwind-storefront'])
  })

  it('a read that failed says so, and Try again reads it again', async () => {
    read.mockRejectedValueOnce(new Error('refused'))
    wrap('issue', 131)
    expect(await screen.findByTestId('ee-item-activity-failed')).toHaveTextContent('The Activity log could not be read.')
    fireEvent.click(screen.getByTestId('ee-item-activity-retry'))
    expect(await screen.findByTestId('ee-item-activity-text')).toHaveTextContent('Waiting: Cigar is at its limit of 3')
    expect(read).toHaveBeenCalledTimes(2)
  })

  it('shows the code host\'s words as text', async () => {
    read.mockResolvedValue({ ...ITEM_ACTIVITY, rows: [{ ...ITEM_ACTIVITY.rows[0], kind: 'issue', number: 7, text: '<b>x</b>' }] })
    wrap('issue', 7)
    expect(await screen.findByTestId('ee-item-activity-text')).toHaveTextContent('<b>x</b>')
    expect(document.querySelector('[data-testid="ee-item-activity-text"] b')).toBeNull()
  })
})

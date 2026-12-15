/**
 * Issue Radar EE (#139): what an agent asked to do as the owner waits on the Overview
 * with exactly what would be written; only her Approve runs it, Reject runs nothing.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

import OwnerRequests, {
  DECIDED_SHOWN_MS, type OwnerRequest, type OwnerRequestsApi,
} from '../apps/issue-radar-ee/ee/OwnerRequests'

const NOW = new Date(2026, 10, 20, 12, 0, 0).getTime()

const ISSUE: OwnerRequest = {
  id: 'aaaaaaaaaaaa', digest: 'd1', state: 'pending', project: 'ee-probe/calc', created: NOW / 1000 - 120, asked_from: '/work/calc',
  summary: 'Create an issue in ee-probe/calc: "Fix the cart" with the labels factory, tier::2',
  op: { kind: 'issue_create', title: 'Fix the cart', body: 'Steps:\n1. add an item', labels: ['factory', 'tier::2'] },
}
const LABELS: OwnerRequest = {
  id: 'bbbbbbbbbbbb', state: 'pending', project: 'ee-probe/calc', created: NOW / 1000 - 30,
  summary: 'Labels on merge request !12 in ee-probe/calc: add tier::5; remove crew: in progress',
  op: { kind: 'labels', target: 'mr', number: 12, add: ['tier::5'], remove: ['crew: in progress'] },
}

function setup(pending: OwnerRequest[], decide?: OwnerRequestsApi['decide']) {
  const calls: Array<[string, string, string | undefined]> = []
  const api: OwnerRequestsApi = {
    list: vi.fn(async () => ({ pending })),
    decide: vi.fn(async (id: string, verb: 'approve' | 'reject', digest?: string) => {
      calls.push([id, verb, digest])
      if (decide) return decide(id, verb)
      const req = pending.find((r) => r.id === id)!
      return verb === 'approve'
        ? { ...req, state: 'done' as const, result: { number: 41, url: 'https://gitlab.example.test/ee-probe/calc/-/issues/41' } }
        : { ...req, state: 'rejected' as const }
    }),
  }
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={qc}><OwnerRequests api={api} now={NOW} /></QueryClientProvider>)
  return { api, calls }
}

describe('OwnerRequests', () => {
  it('shows nothing while no request waits', async () => {
    const { api } = setup([])
    await waitFor(() => expect(api.list).toHaveBeenCalled())
    expect(screen.queryByTestId('owner-requests')).toBeNull()
  })

  it('shows the exact issue and the label change before anything runs', async () => {
    const { api } = setup([ISSUE, LABELS])
    const section = await screen.findByTestId('owner-requests')
    expect(section).toHaveTextContent('Asked to act as you (2)')
    expect(screen.getByTestId('owner-request-title')).toHaveTextContent('Fix the cart')
    expect(screen.getByTestId('owner-request-body').textContent).toBe('Steps:\n1. add an item')
    expect(section).toHaveTextContent('tier::2')
    expect(screen.getByTestId('owner-request-labels')).toHaveTextContent('+ tier::5')
    expect(screen.getByTestId('owner-request-labels')).toHaveTextContent('− crew: in progress')
    expect(section).toHaveTextContent('Asked 2 min ago from /work/calc')
    expect(api.decide).not.toHaveBeenCalled()
  })

  it('shows the whole text of a long issue, so what she approves is what is published', async () => {
    const body = `${'a'.repeat(5000)}\nTHE END`
    setup([{ ...ISSUE, op: { ...ISSUE.op, body } }])
    expect((await screen.findByTestId('owner-request-body')).textContent).toBe(body)
  })

  it('runs a request only when she approves it, and says where it landed', async () => {
    const { calls } = setup([ISSUE])
    fireEvent.click(await screen.findByTestId('owner-request-approve'))
    expect(await screen.findByTestId('owner-request-outcome')).toHaveTextContent('Done as you. Open it')
    expect(calls).toEqual([['aaaaaaaaaaaa', 'approve', 'd1']]) // bound to what the card showed
    expect(screen.getByRole('link', { name: 'Open it' })).toHaveAttribute('href', 'https://gitlab.example.test/ee-probe/calc/-/issues/41')
  })

  it('#632: links "Open it" only for an http(s) address from the code host', async () => {
    for (const url of ['javascript:alert(1)', 'data:text/html,x', ' javascript:alert(1)']) {
      cleanup()
      setup([ISSUE], async () => ({ ...ISSUE, state: 'done' as const, result: { number: 41, url } }))
      fireEvent.click(await screen.findByTestId('owner-request-approve'))
      const outcome = await screen.findByTestId('owner-request-outcome')
      expect(outcome).toHaveTextContent('Done as you.')
      expect(outcome.querySelector('a')).toBeNull()
      expect(screen.queryByRole('link', { name: 'Open it' })).toBeNull()
    }
  })

  it('rejects without running, and shows a failure in the code host words', async () => {
    const { calls } = setup([ISSUE, LABELS], async (_id, verb) =>
      verb === 'reject' ? { ...ISSUE, state: 'rejected' } : { ...LABELS, state: 'failed', error: 'your account cannot edit ee-probe/calc' })
    const [first] = await screen.findAllByTestId('owner-request-reject')
    fireEvent.click(first)
    await waitFor(() => expect(screen.getAllByTestId('owner-request-outcome')[0]).toHaveTextContent('Rejected. Nothing was written.'))
    fireEvent.click(screen.getAllByTestId('owner-request-approve')[0])
    await waitFor(() => expect(screen.getAllByTestId('owner-request-outcome')[1]).toHaveTextContent('Failed: your account cannot edit ee-probe/calc'))
    expect(calls).toEqual([['aaaaaaaaaaaa', 'reject', 'd1'], ['bbbbbbbbbbbb', 'approve', undefined]])
  })

  it('keeps Approve and Reject after a decision that did not go through', async () => {
    setup([ISSUE], async () => { throw new Error('this request is not the one the page showed') })
    fireEvent.click(await screen.findByTestId('owner-request-approve'))
    expect(await screen.findByTestId('owner-request-error')).toHaveTextContent('not the one the page showed')
    expect(screen.getByTestId('owner-request-approve')).toBeEnabled()
    expect(screen.getByTestId('owner-request-reject')).toBeEnabled()
  })
})

describe('A decided request leaves the list (#173)', () => {
  afterEach(() => { vi.useRealTimers() })

  it('shows its outcome for a moment, then goes without a reload', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const pending = [ISSUE]
    const api: OwnerRequestsApi = {
      list: vi.fn(async () => ({ pending: [...pending] })),
      decide: vi.fn(async () => {
        pending.length = 0
        return { ...ISSUE, state: 'done' as const, result: { number: 41, url: 'https://gitlab.example.test/ee-probe/calc/-/issues/41' } }
      }),
    }
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={qc}><OwnerRequests api={api} now={NOW} /></QueryClientProvider>)
    fireEvent.click(await screen.findByTestId('owner-request-approve'))
    expect(await screen.findByTestId('owner-request-outcome')).toHaveTextContent('Done as you. Open it')
    await act(async () => { vi.advanceTimersByTime(DECIDED_SHOWN_MS + 100) })
    await waitFor(() => expect(screen.queryByTestId('owner-requests')).toBeNull())
  })
})

describe('The link ee-owner prints (#173)', () => {
  afterEach(async () => {
    const { resetNeedsLink } = await import('../apps/issue-radar-ee/ee/needsLink')
    resetNeedsLink()
    window.history.replaceState(null, '', '/')
  })

  it('brings the named request into view and marks it, then leaves the address', async () => {
    const { resetNeedsLink } = await import('../apps/issue-radar-ee/ee/needsLink')
    resetNeedsLink()
    window.history.replaceState(null, '', `/issue-radar?owner=ee-probe&repo=calc&request=${LABELS.id}`)
    const seen: string[] = []
    const spy = vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(function (this: HTMLElement) {
      seen.push(this.getAttribute('data-id') ?? '')
    })
    setup([ISSUE, LABELS])
    await waitFor(() => expect(seen).toEqual([LABELS.id]))
    const cards = screen.getAllByTestId('owner-request')
    expect(cards.find((c) => c.getAttribute('data-id') === LABELS.id)).toHaveAttribute('data-linked', 'true')
    expect(cards.find((c) => c.getAttribute('data-id') === ISSUE.id)).not.toHaveAttribute('data-linked')
    expect(window.location.search).toBe('')
    spy.mockRestore()
  })
})

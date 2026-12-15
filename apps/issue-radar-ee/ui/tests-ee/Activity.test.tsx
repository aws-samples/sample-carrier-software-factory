/**
 * Issue Radar EE (#710): the dashboards' tab "Activity" (`ee/ActivityView.tsx`).
 *
 * The answer is `ACTIVITY` of `activityFixtures.ts`, which `tests/ee/test_ee_activity.py`
 * (`test_the_tabs_fixture_is_the_backends_own_answer`) holds equal to the backend's own answer
 * of `GET /activity` for a short evening on one repository.
 */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { ACTIVITY as fixture } from './eeown-activityFixtures'

const fetchMock = vi.fn()
const view = await import('../apps/issue-radar-ee/ee/ActivityView')
const ActivityView = view.default
const { activityPath, rowLink, REFRESH_MS } = view
const { DASHBOARDS } = await import('../apps/issue-radar-ee/views/registry')

function wrap() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><ActivityView /></QueryClientProvider>)
}

beforeEach(() => {
  fetchMock.mockReset()
  fetchMock.mockImplementation(async () => new Response(JSON.stringify(fixture)))
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe('the Activity tab (#710)', () => {
  it('is listed in the dashboards, last', () => {
    expect(DASHBOARDS.map((d) => d.key).at(-1)).toBe('activity')
    expect(DASHBOARDS.at(-1)!.label).toBe('Activity')
  })

  it('shows the rows newest first, what holds now, and each process on top', async () => {
    wrap()
    const rows = await screen.findByTestId('ee-activity-rows')
    const lines = within(rows).getAllByRole('row').slice(1)
    expect(lines.map((r) => r.getAttribute('data-event'))).toEqual(fixture.rows.map((r) => r.event))
    expect(lines[0]).toHaveTextContent('!61 merged (approved by maria.keller)')
    expect(lines[1]).toHaveTextContent('northwind/storefront: the pass works again')
    expect(lines[1]).toHaveTextContent('(since ')
    const held = screen.getByTestId('ee-activity-open')
    expect(held).toHaveTextContent('!58 not merged: draft')
    expect(held).toHaveTextContent(/since .+, last seen .+/)
    expect(held).not.toHaveTextContent('merger: ok')  // a step whose last run is ok is no problem
    for (const p of ['watcher', 'wake', 'step', 'merger']) {
      expect(screen.getByTestId(`ee-activity-last-${p}`)).toHaveTextContent(/last ran .*, ok/)
    }
    expect(fetchMock.mock.calls[0][0]).toBe('/api/apps/issue-radar-ee/activity')
  })

  it('opens filtered to the item an address names, as the issue page links to it (#711)', async () => {
    const { formatAddress } = await import('../apps/issue-radar-ee/ee/hashPlace')
    window.location.hash = formatAddress({ place: { view: 'dashboard', tab: 'activity' },
      query: { binding: 'northwind-storefront', number: '131', process: 'check' } })
    try {
      wrap()
      await screen.findByTestId('ee-activity-rows')
      const asked = String(fetchMock.mock.calls[0][0])
      expect(asked).toContain('process=check')
      expect(asked).toContain('binding=northwind-storefront')
      expect(asked).toContain('number=131')
    } finally {
      window.location.hash = ''
    }
  })

  it('links a row to its merge request, issue, crew or step runs', async () => {
    wrap()
    const rows = await screen.findByTestId('ee-activity-rows')
    const links = within(rows).getAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])
    const repo = 'repo=gitlab%3Agitlab.example.com%3Anorthwind%2Fstorefront'
    expect(links).toContainEqual(['!61', `#/pulls/61?${repo}`])
    expect(links).toContainEqual(['#131', `#/issues/131?${repo}`])
    expect(links).toContainEqual(['Open merger runs', '?runs=northwind-storefront.merger#/setup'])
    expect(links).toContainEqual(['crew c_gamma', '#/crews/c_gamma'])
    expect(rowLink({ process: 'wake', crew_id: 'c_alpha', text: 'x' }, {})).toEqual({ href: '#/crews/c_alpha', label: 'crew c_alpha' })
    expect(rowLink({ process: 'watcher', text: 'x' }, {})).toBeNull()
  })

  it('filters by process, repository and number, in the request', async () => {
    wrap()
    await screen.findByTestId('ee-activity-rows')
    fireEvent.change(screen.getByLabelText('Process'), { target: { value: 'merger' } })
    fireEvent.change(screen.getByLabelText('Repository'), { target: { value: 'northwind-storefront' } })
    fireEvent.change(screen.getByLabelText(/Issue or merge request/), { target: { value: '!58' } })
    await waitFor(() => expect(fetchMock.mock.calls.map((c) => c[0])).toContain(
      '/api/apps/issue-radar-ee/activity?process=merger&binding=northwind-storefront&number=58'))
    expect(activityPath({ number: 'abc' })).toBe('/activity')
    expect(within(screen.getByLabelText('Repository')).getByRole('option', { name: 'northwind/storefront' })).toBeInTheDocument()
  })

  it('reads again every 15 seconds', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    wrap()
    await screen.findByTestId('ee-activity-rows')
    const before = fetchMock.mock.calls.length
    await act(async () => { await vi.advanceTimersByTimeAsync(REFRESH_MS + 100) })
    expect(fetchMock.mock.calls.length).toBeGreaterThan(before)
    expect(REFRESH_MS).toBe(15_000)
  })

  it('shows a text from the code host as text', async () => {
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({
      ...fixture, open: [], rows: [{ at: '2026-12-11T21:40:00Z', process: 'merger', event: 'not_merged', kind: 'mr', number: 7,
        binding: 'northwind-storefront', text: '!7 not merged: waiting for <img src=x onerror=alert(1)>' }],
    })))
    const { container } = wrap()
    await screen.findByTestId('ee-activity-rows')
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByText(/waiting for <img src=x onerror=alert\(1\)>/)).toBeInTheDocument()
  })

  it('says when nothing was written yet', async () => {
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ ...fixture, rows: [], open: [] })))
    wrap()
    expect(await screen.findByTestId('ee-activity-empty')).toHaveTextContent('a process writes a line only when something changes')
  })

  it('says when no line matches the filters, and when the number is not one', async () => {
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ ...fixture, rows: [], open: [] })))
    wrap()
    await screen.findByTestId('ee-activity-empty')
    fireEvent.change(screen.getByLabelText(/Issue or merge request/), { target: { value: 'abc' } })
    expect(screen.getByTestId('ee-activity-empty')).toHaveTextContent('No lines match these filters.')
    expect(screen.getByPlaceholderText('number')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText('a number, such as 58 or !58')).toBeInTheDocument()
  })

  it('keeps the last answer on screen when a later read fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    wrap()
    await screen.findByTestId('ee-activity-rows')
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ error: 'x', message: 'down' }), { status: 502 }))
    await act(async () => { await vi.advanceTimersByTimeAsync(REFRESH_MS + 100) })
    expect(await screen.findByTestId('ee-activity-stale')).toHaveTextContent('Press Refresh')
    expect(screen.getByTestId('ee-activity-rows')).toBeInTheDocument()
  })

  it('says when the read fails', async () => {
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ error: 'owner_only', message: 'owner only' }), { status: 403 }))
    wrap()
    expect(await screen.findByTestId('ee-activity-error')).toHaveTextContent('The activity could not be read')
  })
})

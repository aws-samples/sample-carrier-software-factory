/**
 * Issue Radar EE (#142): the Graph's focus view in the address (`#/graph/focus/<n>`),
 * on the real GraphView: a focus the address restored opens the focus view on that
 * issue; a focus on an issue this graph does not have falls back to the frontier.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor } from '@testing-library/react'

const depsFn = vi.hoisted(() => vi.fn())
vi.mock('../apps/issue-radar-ee/context', () => ({
  useIssueRadar: () => ({
    active: { owner: 'zzq', repo: 'fabric', provider: 'github', host: 'github.com' },
    issues: [
      { number: 10, title: 'dependent issue', state: 'open' },
      { number: 20, title: 'ready issue', state: 'open' },
      { number: 30, title: 'downstream issue', state: 'open' },
    ],
    pulls: [],
    openRef: vi.fn(),
    refreshPrefs: { staleTimeMs: 60000, listPollMs: 0, pollInBackground: false },
  }),
}))
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const mod = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...mod, issueRadarApi: { ...mod.issueRadarApi, deps: depsFn } }
})

const { default: GraphView } = await import('../apps/issue-radar-ee/views/GraphView')
const store = await import('../apps/issue-radar-ee/ee/placeStore')

const DEPS = {
  schema: 1,
  edges: [
    { blocked: 30, blocker: 10, source: 'native' },
    { blocked: 30, blocker: 20, source: 'inferred' },
  ],
  nodes: {
    '10': { kind: 'issue', state: 'open', title: 'dependent issue' },
    '20': { kind: 'issue', state: 'open', title: 'ready issue' },
    '30': { kind: 'issue', state: 'open', title: 'downstream issue' },
  },
}

beforeAll(() => {
  // A wide pane: the narrow branch is upstream's own test.
  globalThis.ResizeObserver ??= class { observe() {} disconnect() {} unobserve() {} } as never
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1200, height: 800 } as DOMRect)
})

beforeEach(() => {
  depsFn.mockReset()
  depsFn.mockResolvedValue(DEPS)
})

const renderView = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><GraphView /></QueryClientProvider>)

describe('the Graph focus in the address (#142)', () => {
  it('a focus the address restored opens the focus view on that issue', async () => {
    act(() => store.setPlaceParts({ graphFocus: 30 }))
    renderView()
    await waitFor(() => expect(screen.getByRole('tab', { name: /FOCUS/i })).toHaveAttribute('aria-selected', 'true'))
    expect(store.getPlaceParts().graphFocus).toBe(30)
  })

  it('a focus on an issue this graph does not have falls back to the frontier', async () => {
    act(() => store.setPlaceParts({ graphFocus: 999 }))
    renderView()
    await waitFor(() => expect(store.getPlaceParts().graphFocus).toBeNull())
    await waitFor(() => expect(screen.getByRole('tab', { name: /FRONTIER/i })).toHaveAttribute('aria-selected', 'true'))
  })
})

/**
 * Issue Radar EE (#623): a CI run's address comes from the code host, so the CI runs view
 * makes it a link only for `https://` and `http://`; any other address is plain text.
 */
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const run = (id: number, name: string, url: string | null) => ({
  id, name, url, status: 'completed', conclusion: 'success', branch: null, pull_requests: [],
  duration_sec: null, started_at: null, created_at: null,
})
const RUNS = [
  run(1, 'secure run', 'https://ci.example/runs/1'),
  run(2, 'plain run', 'http://ci.example/runs/2'),
  run(3, 'script run', 'javascript:alert(1)'),
  run(4, 'data run', 'data:text/html,x'),
  run(5, 'spaced run', ' javascript:alert(1)'),
]
vi.mock('../apps/issue-radar-ee/api', () => ({
  issueRadarApi: {
    ciRuns: async () => ({
      repos: [{ host: 'github.com', owner: 'o', repo: 'r', alerts: false, error: null, runs: RUNS }],
      truncated: false,
    }),
  },
}))

const mod = await import('../apps/issue-radar-ee/views/CiRunsView')

describe('CI run links (#623)', () => {
  it('only http and https addresses are linkable', () => {
    expect(['https://a', 'HTTP://a', 'javascript:x', 'data:x', ' https://a', '', null, undefined]
      .map((u) => mod.linkable(u))).toEqual([true, true, false, false, false, false, false, false])
  })

  it('renders a link for http(s) runs and plain text for the rest', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={client}><mod.default /></QueryClientProvider>)
    expect((await screen.findByText('secure run')).closest('a')?.getAttribute('href')).toBe('https://ci.example/runs/1')
    expect(screen.getByText('plain run').closest('a')?.getAttribute('href')).toBe('http://ci.example/runs/2')
    for (const name of ['script run', 'data run', 'spaced run']) {
      expect(screen.getByText(name).closest('a')).toBeNull()
    }
    expect(document.querySelector('a[href^="javascript"], a[href^="data"], a[href^=" "]')).toBeNull()
  })
})

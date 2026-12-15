/**
 * Issue Radar EE (#129): Settings › Account no longer says "Issue Radar keeps no
 * credentials". EE stores a token for every role it acts as, so the line points to
 * Accounts.
 */
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const ctx: Record<string, unknown> = {
  me: 'ee-owner', repos: [], onAddRepo: vi.fn(), openSettings: vi.fn(),
  active: { owner: 'ee-probe', repo: 'night-1115', provider: 'gitlab', host: 'gitlab.example.internal' },
  refreshPrefs: { listPollMs: 60_000, detailPollMs: 30_000, staleTimeMs: 30_000 }, setRefreshPrefs: vi.fn(),
  aiLanguage: 'follow', setAiLanguage: vi.fn(),
}
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))

const GeneralSettings = (await import('../apps/issue-radar-ee/views/settings/GeneralSettings')).default

describe('the account line on EE (#129)', () => {
  it('names where the stored accounts are, and claims no "no credentials"', () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={client}><GeneralSettings anchor="account" /></QueryClientProvider>)
    expect(screen.getByText(/The accounts Issue Radar EE acts as, and their stored tokens, are listed under Accounts/))
      .toBeTruthy()
    expect(screen.queryByText(/keeps no credentials/)).toBeNull()
    expect(screen.getByText(/Your GitLab account in this dashboard/)).toBeTruthy()
  })
})

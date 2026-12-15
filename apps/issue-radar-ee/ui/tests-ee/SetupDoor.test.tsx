/**
 * Issue Radar EE: the door to the setup page is the row "Setup" in Settings. There
 * is no "Setup: roles, accounts, steps" link above every screen any more.
 *
 *   - the row sits in the General group, after "Accounts"
 *   - pressing it opens the setup page; "Back to Issue Radar" returns to the workspace
 */
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const api = { repos: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  // The rail's marks read two routes; this gateway answers neither.
  issueRadarApi: api, setupCall: vi.fn().mockRejectedValue(new Error('no gateway')),
}))
const REPO = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: 'gitlab.example.com' }
const ctx = {
  repos: [REPO], mainView: 'dashboard', settingsTarget: { kind: 'general', anchor: 'account' },
  openSettings: vi.fn(), onAddRepo: vi.fn(), active: REPO,
}
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))
vi.mock('../apps/issue-radar-ee/ee/SetupPage', () => ({ default: () => <div data-testid="setup-page" /> }))
// The workspace, as far as this test needs it: the Settings rail.
vi.mock('../apps/issue-radar-ee/IssueRadarPage', async () => {
  const SettingsSection = (await import('../apps/issue-radar-ee/components/SettingsSection')).default
  return { default: () => <div data-testid="workspace"><SettingsSection /></div> }
})

const EeShell = (await import('../apps/issue-radar-ee/ee/EeShell')).default

function shell() {
  api.repos.mockResolvedValue({ repos: [REPO] })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><EeShell /></QueryClientProvider>)
}

describe('the door to the setup page', () => {
  it('is the row "Setup" in Settings, after "Accounts", and no link above the page', async () => {
    shell()
    const workspace = within(await screen.findByTestId('workspace'))
    expect(screen.queryByText(/Setup: roles, accounts, steps/)).not.toBeInTheDocument()
    const rows = workspace.getAllByRole('button').map((b) => b.textContent)
    expect(rows.slice(0, 5)).toEqual(['Account', 'Repositories', 'Accounts', 'Setup', 'GitLab groups'])
    // The workspace is the whole page: nothing is drawn above it.
    expect(screen.getByTestId('ee-shell-app').firstElementChild).toContainElement(screen.getByTestId('workspace'))
  })

  it('opens the setup page, and "Back to Issue Radar" returns to the workspace', async () => {
    shell()
    await userEvent.click(await screen.findByRole('button', { name: 'Setup' }))
    expect(await screen.findByTestId('setup-page')).toBeInTheDocument()
    expect(screen.queryByTestId('workspace')).not.toBeInTheDocument()
    expect(ctx.openSettings).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Back to Issue Radar' }))
    expect(await screen.findByTestId('workspace')).toBeInTheDocument()
  })
})

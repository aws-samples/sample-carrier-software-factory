/**
 * Issue Radar EE: the Accounts page (Settings → General → Accounts), read-only,
 * on the backend's own answers (`accountsListFixtures.ts`).
 *
 *   - AccountsPage — mockup views D1 and D2: rows, badges, order, the broken row's box.
 *   - AccountsMark — the rail's warning icon.
 *   - the mounts   — the rail's row and the settings view's switch.
 *   - accountsApi  — the route paths and bodies.
 *   - the copy     — every state, kind and role has its words.
 */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { Account, AccountsList } from '../apps/issue-radar-ee/ee/accountsApi'
import * as fx from './eeown-accountsListFixtures'

/** Every call of the page's client module goes through `setupCall`. */
const call = vi.fn()
const setup = { storeSecret: vi.fn(), putGithubApp: vi.fn(), verifyCredential: vi.fn(), credentials: vi.fn(), forges: vi.fn() }
const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  eeSetupApi: setup, setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))
vi.mock('../apps/issue-radar-ee/views/settings/GeneralSettings', () => ({ default: () => <div data-testid="general-settings" /> }))
vi.mock('../apps/issue-radar-ee/views/settings/RepoSettings', () => ({ default: () => <div data-testid="repo-settings" /> }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const AccountsPage = (await import('../apps/issue-radar-ee/ee/AccountsPage')).default
const { AccountsMark } = await import('../apps/issue-radar-ee/ee/AccountsPage')
const { accountsApi } = await import('../apps/issue-radar-ee/ee/accountsApi')
const copy = await import('../apps/issue-radar-ee/ee/setupCopy')
const SettingsSection = (await import('../apps/issue-radar-ee/components/SettingsSection')).default
const SettingsView = (await import('../apps/issue-radar-ee/views/SettingsView')).default

const TOKEN = 'glpat-SECRETVALUE1234567890'
const VAULT_TITLE = "Stored in Kiro Crew's secrets vault"

let client: QueryClient
function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

/** What the gateway answers; `routes` keeps the latest answer per `METHOD path`. */
let routes: Record<string, unknown>
function gateway(list: AccountsList, more: Record<string, unknown> = {}) {
  routes = { 'GET /accounts': list, 'POST /accounts/check': list, ...more }
  call.mockImplementation(async (method: string, path: string) => {
    const hit = routes[`${method} ${path}`]
    if (hit instanceof Error) throw hit
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
}
const calls = (method: string, path: string) => call.mock.calls.filter((c) => c[0] === method && c[1] === path)
const ROW = /^ee-account-(gl|gh)-/
const row = (ref: string) => screen.getByTestId(`ee-account-${ref}`)
const cells = (ref: string) => [...row(ref).children].map((c) => c.textContent)
const BOX = /^ee-account-broken-/
const order = (host: string) => within(screen.getByTestId(`ee-accounts-host-${host}`)).getAllByTestId(ROW)
  .map((r) => r.getAttribute('data-testid')!.slice('ee-account-'.length))
const MERGER = fx.D1.accounts.find((a) => a.ref === 'gl-merger')!
const withState = (ref: string, state: Account['state'], list = fx.D1): AccountsList =>
  ({ ...list, accounts: list.accounts.map((a) => (a.ref === ref ? { ...a, state } : a)) })

beforeEach(() => {
  for (const f of [call, ...Object.values(setup)]) f.mockReset()
  setup.forges.mockResolvedValue({ forges: {
    [fx.GL]: { kind: 'gitlab', host: fx.GL_HOST, roles: {}, fallback: 'none' }, [fx.GH]: { kind: 'github', host: 'github.com', roles: {}, fallback: 'none' },
  } })
  setup.credentials.mockResolvedValue({ credentials: [
    { ref: 'gl-merger', kind: 'crew-vault', status: 'credential_rejected', used_by: [`forge ${fx.GL}: merger`] },
    { ref: 'gl-automation', kind: 'file', status: 'ok', used_by: [`forge ${fx.GL}: automation`] },
    { ref: 'gh-merger', kind: 'github-app', status: 'ok', used_by: [`forge ${fx.GH}: merger`], private_key: 'gh-merger-key' },
    { ref: 'gh-merger-key', kind: 'crew-vault', status: 'ok', used_by: ['credential gh-merger: private_key'] },
  ] })
  localStorage.clear()
  sessionStorage.clear()
})

describe('view D1: all fine', () => {
  it('shows the eleven accounts by code host with one badge', async () => {
    gateway(fx.D1)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-you')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Accounts')
    expect(screen.getByTestId('ee-accounts-count-working')).toHaveTextContent('11 accounts, all working')
    expect(screen.queryByTestId(/^ee-accounts-count-(rejected|expiring|unused|expired|unknown)$/)).toBeNull()
    expect(screen.getAllByTestId(ROW)).toHaveLength(fx.D1.counts.total)
    const gl = screen.getByTestId(`ee-accounts-host-${fx.GL_HOST}`)
    expect(within(gl).getByRole('heading', { level: 2 })).toHaveTextContent(fx.GL_HOST)
    expect(gl).toHaveTextContent('6 accounts')
    expect(within(gl).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Account', 'Signs in as', 'Used by', 'Expires', 'State'])
    expect(screen.getByTestId('ee-accounts-host-github.com')).toHaveTextContent('5 accounts')
    expect(order(fx.GL_HOST)).toEqual(['gl-you', 'gl-automation', 'gl-triager', 'gl-merger', 'gl-crew-alpha', 'gl-crew-gamma'])
    expect(screen.getAllByTestId(/^ee-accounts-host-/).map((g) => g.getAttribute('data-testid'))).toEqual(['ee-accounts-host-github.com', `ee-accounts-host-${fx.GL_HOST}`])
  })

  it('writes each row as the mockup does', async () => {
    gateway(fx.D1)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-you')
    expect(cells('gl-you')).toEqual(['You', 'maria.kellerPersonal access token', 'northwind/mobile-apinorthwind/storefront', 'Feb 3, 2027', 'working', 'Manage'])
    // A person is shown by the login, not the display name.
    expect(row('gl-you')).not.toHaveTextContent('Maria Keller')
    // A GitLab access token is shown by its name; a group token names its group; the merger's is in the vault.
    expect(cells('gl-merger')).toEqual(['Merger', 'ee-mergerGroup access token · northwind vault', 'northwind/mobile-apinorthwind/storefront', 'Nov 11, 2027', 'working', 'Manage'])
    expect(within(row('gl-merger')).getByText('ee-merger')).toHaveAttribute('title', 'group_7_bot_merger')
    expect(within(row('gl-merger')).getByTitle(VAULT_TITLE)).toBeInTheDocument()
    expect(within(row('gl-automation')).queryByTitle(VAULT_TITLE)).toBeNull()
    expect(cells('gl-crew-alpha')).toEqual(['Crew Alpha', 'ee-crew-alphaProject access token', 'northwind/storefront', 'Nov 11, 2027', 'working', 'Manage'])
    expect(cells('gh-you')).toEqual(['You', 'maria-kellerPersonal access token', 'northwind-labs/web-checkout', 'Aug 1, 2027', 'working', 'Manage'])
    expect(cells('gh-merger')).toEqual(['Merger', 'northwind-ee-merger[bot]GitHub App · northwind-labs vault', 'northwind-labs/web-checkout', 'renews itself', 'working', 'Manage'])
    expect(cells('gh-crew-epsilon')[0]).toBe('Crew Epsilon')
  })

  it('has "Manage" in the last column of every row, no box, and asks for no plan', async () => {
    gateway(fx.D1)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-you')
    // U6: the last column opens the row. Nothing is renewed or removed by showing the page.
    expect(screen.getAllByText('Manage')).toHaveLength(fx.D1.accounts.length)
    for (const word of ['Renew', 'Remove']) expect(screen.queryByText(word)).toBeNull()
    expect(screen.queryByTestId(BOX)).toBeNull()
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
  })
})

describe('view D2: needs attention', () => {
  it('counts in the badges equal the rows and the counts of the answer', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(screen.queryByTestId('ee-accounts-count-working')).toBeNull()
    for (const [state, words] of [['rejected', '1 rejected'], ['expiring', '1 expires soon'], ['unused', '1 not used']] as const) {
      const badge = screen.getByTestId(`ee-accounts-count-${state}`)
      expect(badge).toHaveTextContent(words)
      const shown = screen.getAllByTestId(ROW).filter((r) => r.getAttribute('data-state') === state)
      expect(shown).toHaveLength(fx.D2.counts[state])
      expect(Number(badge.textContent!.split(' ')[0])).toBe(shown.length)
    }
    expect(screen.getAllByTestId(ROW)).toHaveLength(fx.D2.counts.total)
    expect(screen.getByTestId(`ee-accounts-host-${fx.GL_HOST}`)).toHaveTextContent('7 accounts')
  })

  it('puts problems first in their group and keeps the rest in order', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(order(fx.GL_HOST)).toEqual(['gl-merger', 'gl-crew-alpha', 'gl-you', 'gl-automation', 'gl-triager', 'gl-crew-beta', 'gl-crew-gamma'])
    expect(order('github.com')).toEqual(['gh-you', 'gh-automation', 'gh-triager', 'gh-merger', 'gh-crew-epsilon'])
    // The code host with a problem comes first too; without one they stay in the order the backend gives them (view D1).
    expect(screen.getAllByTestId(/^ee-accounts-host-/).map((g) => g.getAttribute('data-testid'))).toEqual([`ee-accounts-host-${fx.GL_HOST}`, 'ee-accounts-host-github.com'])
  })

  it('writes the expiring row with "Renew" and the unused row with "Remove"', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(cells('gl-crew-alpha').slice(3)).toEqual(['in 9 days', 'expires soon', 'Renew…Manage'])
    expect(cells('gl-crew-beta').slice(2)).toEqual(['nothing: crew Beta used it last', 'Nov 11, 2027', 'not used', 'RemoveManage'])
  })

  it('shows the rejected account with its box: what happened, what stops, the code behind Details', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-merger')
    expect(box).toHaveAccessibleName('Merger: This account no longer signs in')
    expect(box).toHaveTextContent("GitLab refuses the merger's token: it was revoked or has expired.")
    expect(box).toHaveTextContent('Approved merge requests in northwind/mobile-api and northwind/storefront are not merged until it is replaced.')
    expect(within(box).getByText('Details').closest('details')).toHaveTextContent('gl-merger on gitlab.example.com: credential_rejected')
    expect(screen.getAllByTestId(BOX)).toHaveLength(1)
    expect(within(box).getByRole('button', { name: 'Paste a token: Merger' })).toBeInTheDocument()
    // The row is named by its first cell, the table by its code host.
    expect(within(row('gl-merger')).getByRole('rowheader')).toHaveTextContent('Merger')
    expect(screen.getByRole('table', { name: fx.GL_HOST })).toBeInTheDocument()
  })

  it('offers "Create a new one" only when the plan allows it, and asks the server for the merger of that repository', async () => {
    gateway(fx.D2, { 'POST /accounts/plan': { can_create: true }, 'POST /accounts/create': { ref: 'gl-merger' } })
    wrap(<AccountsPage />)
    const button = await screen.findByTestId('ee-account-create-gl-merger')
    expect(button).toHaveTextContent('Create a new one')
    expect(calls('POST', '/accounts/plan')).toEqual([['POST', '/accounts/plan', { binding: 'mobile-api' }]])
    await userEvent.click(button)
    await waitFor(() => expect(calls('POST', '/accounts/create')).toEqual([['POST', '/accounts/create', { binding: 'mobile-api', role: 'merger', replace: true }]]))
    // The list is read again after it.
    await waitFor(() => expect(calls('GET', '/accounts').length).toBeGreaterThan(1))
  })

  it.each([
    ['the plan says no', { can_create: false, reason: 'not_maintainer' }],
    ['the plan cannot be read', new SetupApiError(502, 'forge_error', 'no answer')],
    ['the backend has no plan route', undefined],
  ])('keeps only "Paste a token" when %s', async (_name, plan) => {
    gateway(fx.D2, { 'POST /accounts/plan': plan })
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-merger')
    await waitFor(() => expect(calls('POST', '/accounts/plan')).toHaveLength(1))
    expect(within(box).getByText('Paste a token')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-account-create-gl-merger')).toBeNull()
  })

  it('shows why a new one could not be created', async () => {
    gateway(fx.D2, { 'POST /accounts/plan': { can_create: true }, 'POST /accounts/create': new SetupApiError(502, 'forge_error', 'gitlab.example.com did not answer') })
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId('ee-account-create-gl-merger'))
    expect(await screen.findByTestId('ee-setup-error')).toBeInTheDocument()
    expect(screen.getByTestId('ee-account-create-gl-merger')).toBeEnabled()
  })

  it('"Create a new one" cannot be pressed twice', async () => {
    gateway(fx.D2, { 'POST /accounts/plan': { can_create: true }, 'POST /accounts/create': { ref: 'gl-merger' } })
    wrap(<AccountsPage />)
    const button = await screen.findByTestId('ee-account-create-gl-merger')
    await userEvent.click(button)
    await waitFor(() => expect(calls('POST', '/accounts/create')).toHaveLength(1))
    await userEvent.click(button)
    expect(button).toBeDisabled()
    expect(calls('POST', '/accounts/create')).toHaveLength(1)
  })

  it('"Paste a token" stores it under the same reference (the vault for the merger), checks the account, and keeps the token nowhere', async () => {
    gateway(fx.D2)
    setup.storeSecret.mockResolvedValue({ ref: 'gl-merger' })
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId('ee-account-paste-toggle-gl-merger'))
    const field = await screen.findByTestId('ee-account-paste-gl-merger-token') as HTMLInputElement
    expect(field).toHaveAttribute('type', 'password')
    expect(screen.getByLabelText('New merger token')).toBe(field)
    await userEvent.type(field, TOKEN)
    await userEvent.click(screen.getByTestId('ee-account-paste-gl-merger-save'))
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalledWith('gl-merger', TOKEN, 'IR_EE_GL_MERGER'))
    expect(setup.storeSecret).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(calls('POST', '/accounts/check')).toEqual([['POST', '/accounts/check', { ref: 'gl-merger' }]]))
    await waitFor(() => expect(field.value).toBe(''))
    expect(document.body.innerHTML).not.toContain(TOKEN)
    expect(JSON.stringify(client.getQueryCache().getAll().map((q) => q.state.data))).not.toContain(TOKEN)
    expect(JSON.stringify(client.getMutationCache().getAll().map((m) => [m.state.variables, m.state.data]))).not.toContain(TOKEN)
    expect(JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }) + location.href).not.toContain(TOKEN)
    // No call of the page's own routes carried it.
    expect(JSON.stringify(call.mock.calls)).not.toContain(TOKEN)
  })

  it('clears the token after a refusal too, and does not check', async () => {
    gateway(fx.D2)
    setup.storeSecret.mockRejectedValue(new SetupApiError(400, 'credential_rejected', 'refused'))
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId('ee-account-paste-toggle-gl-merger'))
    const field = await screen.findByTestId('ee-account-paste-gl-merger-token') as HTMLInputElement
    await userEvent.type(field, TOKEN)
    await userEvent.click(screen.getByTestId('ee-account-paste-gl-merger-save'))
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalled())
    await waitFor(() => expect(field.value).toBe(''))
    expect(document.body.innerHTML).not.toContain(TOKEN)
    expect(calls('POST', '/accounts/check')).toHaveLength(0)
  })

  it('a check that fails after the token is stored is not shown as a failed save', async () => {
    gateway(fx.D2, { 'POST /accounts/check': new SetupApiError(502, 'forge_error', 'no answer') })
    setup.storeSecret.mockResolvedValue({ ref: 'gl-merger' })
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId('ee-account-paste-toggle-gl-merger'))
    const field = await screen.findByTestId('ee-account-paste-gl-merger-token') as HTMLInputElement
    await userEvent.type(field, TOKEN)
    await userEvent.click(screen.getByTestId('ee-account-paste-gl-merger-save'))
    await waitFor(() => expect(calls('POST', '/accounts/check')).toHaveLength(1))
    await waitFor(() => expect(field.value).toBe(''))
    expect(screen.queryByTestId('ee-setup-error')).toBeNull()
  })

  it.each([
    ['a merger kept in a file stays a file', 'gl-merger', { storage: 'file' as const }, undefined],
    ['another role kept in the vault stays in the vault', 'gl-automation', { storage: 'vault' as const }, 'IR_EE_GL_AUTOMATION'],
  ])('a pasted token is stored where the account is stored today: %s', async (_name, ref, more, vault) => {
    gateway({ ...fx.D1, accounts: fx.D1.accounts.map((a) => (a.ref === ref ? { ...a, ...more, state: 'rejected' as const } : a)) })
    setup.storeSecret.mockResolvedValue({ ref })
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId(`ee-account-paste-toggle-${ref}`))
    await userEvent.type(await screen.findByTestId(`ee-account-paste-${ref}-token`), TOKEN)
    await userEvent.click(screen.getByTestId(`ee-account-paste-${ref}-save`))
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalledWith(ref, TOKEN, vault))
  })

  it('an account kept neither in a file nor in the vault has no paste form here', async () => {
    gateway({ ...fx.D1, accounts: fx.D1.accounts.map((a) => (a.ref === 'gl-triager' ? { ...a, storage: 'other' as const, state: 'rejected' as const } : a)) })
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-triager')
    expect(within(box).queryByText('Paste a token')).toBeNull()
  })
})

describe('other states', () => {
  const one = (a: Partial<Account>): AccountsList =>
    ({ accounts: [{ ...MERGER, ...a }], counts: { total: 1, working: 0, expiring: 0, expired: 0, rejected: 0, unused: 0 } })

  it('an expired account has the box and says when it expired', async () => {
    gateway(one({ state: 'expired', expires_at: '2026-11-09' }))
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-merger')
    expect(box).toHaveTextContent("The merger's token expired on Nov 9, 2026.")
    expect(cells('gl-merger').slice(3, 5)).toEqual(['expired Nov 9, 2026', 'expired'])
    expect(screen.getByTestId('ee-accounts-count-expired')).toHaveTextContent('1 expired')
  })

  it('an account never checked says so', async () => {
    gateway(one({ state: 'unknown', kind: 'unknown', login: null, name: undefined, expires_at: null, last_check: undefined, scoped_to: undefined }))
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(cells('gl-merger').slice(1)).toEqual(['not checked yet vault', 'northwind/mobile-apinorthwind/storefront', 'no expiry date', 'not checked', 'Manage'])
    expect(screen.getByTestId('ee-accounts-count-unknown')).toHaveTextContent('1 not checked')
  })

  it('an account whose check could not be done keeps its last known facts and says "check failed", not "not checked"', async () => {
    gateway(one({ state: 'unknown', last_check: { at: '2026-11-11T14:02:00+00:00', ok: false, code: 'forge_error' } }))
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(cells('gl-merger').slice(1, 5)).toEqual(['ee-mergerGroup access token · northwind vault', 'northwind/mobile-apinorthwind/storefront', 'Nov 11, 2027', 'check failed'])
    expect(within(row('gl-merger')).getByText('check failed')).toHaveAttribute('title', 'forge_error')
    expect(screen.getByTestId('ee-accounts-count-check-failed')).toHaveTextContent('1 check failed')
    expect(screen.queryByTestId('ee-accounts-count-unknown')).toBeNull()
    expect(screen.queryByTestId(BOX)).toBeNull()
  })

  it('an account never used and never checked is listed after the code hosts, without a code host', async () => {
    gateway({ ...fx.D1, accounts: [fx.NEVER_USED, ...fx.D1.accounts] })
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-spare-token')
    expect(cells('spare-token')).toEqual(['Not assigned', 'not checked yet', 'nothing', 'no expiry date', 'not used', 'RemoveManage'])
    const groups = screen.getAllByTestId(/^ee-accounts-host-/).map((g) => g.getAttribute('data-testid'))
    expect(groups).toEqual(['ee-accounts-host-github.com', `ee-accounts-host-${fx.GL_HOST}`, 'ee-accounts-host-none'])
    expect(screen.getByTestId('ee-accounts-host-none')).toHaveTextContent('No code host yet1 account. Stored here, used by nothing and never checked.')
    expect(screen.getByTestId('ee-accounts-count-unused')).toHaveTextContent('1 not used')
  })

  it('a fallback account lists the repositories of its code host, and only those', async () => {
    gateway({ ...fx.D1, accounts: [...fx.D1.accounts, fx.FALLBACK] })
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-crew-beta')
    expect(cells('gl-crew-beta').slice(0, 3)).toEqual(['Fallback', 'ee-crew-betaProject access token', 'northwind/mobile-apinorthwind/storefrontfor roles without an account of their own'])
    expect(row('gl-crew-beta')).not.toHaveTextContent('web-checkout')
  })

  it('a rejected fallback account says where roles fail, and offers nothing the server refuses', async () => {
    gateway({ ...fx.D1, accounts: [...fx.D1.accounts, { ...fx.FALLBACK, state: 'rejected' }] }, { 'POST /accounts/plan': { can_create: true } })
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-crew-beta')
    expect(box).toHaveAccessibleName('Fallback: This account no longer signs in')
    expect(box).toHaveTextContent("GitLab refuses the fallback account's token: it was revoked or has expired.")
    expect(box).toHaveTextContent('Every role without an account of its own in northwind/mobile-api and northwind/storefront fails until it is replaced.')
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
    expect(screen.queryByTestId('ee-account-create-gl-crew-beta')).toBeNull()
    expect(within(box).getByRole('button', { name: 'Paste a token: Fallback' })).toBeInTheDocument()
  })

  it('a fallback account alone on its code host: "Fallback", the box, and a pasted token stored as a file', async () => {
    gateway({ ...fx.D1, accounts: [fx.FALLBACK] })
    const first = wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-crew-beta')
    expect(cells('gl-crew-beta')).toEqual(['Fallback', 'ee-crew-betaProject access token', 'roles without an account of their own', 'Nov 11, 2027', 'working', 'Manage'])
    expect(screen.getByTestId('ee-accounts-count-working')).toHaveTextContent('1 account, working')
    first.unmount()

    gateway({ ...fx.D1, accounts: [{ ...fx.FALLBACK, state: 'rejected' }] }, { 'POST /accounts/plan': { can_create: true } })
    setup.storeSecret.mockResolvedValue({ ref: 'gl-crew-beta' })
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-crew-beta')
    expect(box).toHaveTextContent("GitLab refuses the fallback account's token: it was revoked or has expired.")
    expect(box).toHaveTextContent('Every role without an account of its own on this code host fails until it is replaced.')
    // Nothing the server could create again.
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
    await userEvent.click(within(box).getByRole('button', { name: 'Paste a token: Fallback' }))
    await userEvent.type(await screen.findByLabelText('New fallback token'), TOKEN)
    await userEvent.click(screen.getByTestId('ee-account-paste-gl-crew-beta-save'))
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalledWith('gl-crew-beta', TOKEN, undefined))
  })

  it('a role\'s account named on the code host before any repository says so', async () => {
    gateway({ ...fx.D1, accounts: [{ ...MERGER, used_by: [] }] })
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(cells('gl-merger')[2]).toBe('no repository takes it from here')
  })

  it('an unused account with a host but no code host entry is grouped under that host', async () => {
    gateway({ ...fx.D1, accounts: [...fx.D1.accounts, fx.HOST_ONLY, fx.NEVER_USED] })
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-old-token')
    const group = screen.getByTestId('ee-accounts-host-other.example.com')
    expect(within(group).getByRole('heading', { level: 2 })).toHaveTextContent('other.example.com')
    expect(cells('old-token')).toEqual(['Automation', 'ee-oldGroup access token', 'nothing: the automation used it last', 'Jan 1, 2027', 'not used', 'RemoveManage'])
    expect(screen.getAllByTestId(/^ee-accounts-host-/).map((g) => g.getAttribute('data-testid')).slice(2)).toEqual(['ee-accounts-host-other.example.com', 'ee-accounts-host-none'])
  })

  it('an unused account says what used it last', async () => {
    gateway({ ...fx.D1, accounts: [{ ...MERGER, used_by: [], state: 'unused' }] })
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(cells('gl-merger')[2]).toBe('nothing: the merger used it last')
  })

  it('a rejected GitHub App offers its form and never asks for a plan', async () => {
    gateway(withState('gh-merger', 'rejected'))
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gh-merger')
    expect(box).toHaveTextContent("GitHub refuses the merger's App")
    expect(box).toHaveTextContent('Approved pull requests in northwind-labs/web-checkout are not merged until it is replaced.')
    await userEvent.click(within(box).getByText('Enter the App again'))
    expect(await screen.findByTestId('ee-account-paste-gh-merger-app-id')).toBeInTheDocument()
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
  })

  it('an App whose key is kept under another name is not replaced from here', async () => {
    gateway(withState('gh-merger', 'rejected'))
    setup.credentials.mockResolvedValue({ credentials: [{ ref: 'gh-merger', kind: 'github-app', status: 'ok', used_by: [], private_key: 'shared-key' }] })
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gh-merger')
    await userEvent.click(within(box).getByText('Enter the App again'))
    await waitFor(() => expect(within(box).queryByText(/Enter the App again|Close/)).toBeNull())
    expect(screen.queryByTestId('ee-account-paste-gh-merger-app-id')).toBeNull()
  })

  it('the code host kind comes from the setup, not from the host name', async () => {
    setup.forges.mockResolvedValue({ forges: { ghe: { kind: 'github', host: 'code.example.com', roles: {}, fallback: 'none' } } })
    gateway({ ...fx.D1, accounts: [{ ...MERGER, forge: 'ghe', host: 'code.example.com', state: 'rejected' as const }] }, { 'POST /accounts/plan': { can_create: true } })
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-merger')
    await waitFor(() => expect(box).toHaveTextContent("GitHub refuses the merger's token"))
    expect(box).toHaveTextContent('Approved pull requests in')
  })

  it('a state this page does not know is not counted as working', async () => {
    gateway(one({ state: 'paused' as Account['state'] }))
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    expect(screen.queryByTestId(/^ee-accounts-count-/)).toBeNull()
    expect(cells('gl-merger')[4]).toBe('paused')
  })

  it("the person's own rejected token can only be pasted", async () => {
    gateway(withState('gl-you', 'rejected'), { 'POST /accounts/plan': { can_create: true } })
    wrap(<AccountsPage />)
    const box = await screen.findByTestId('ee-account-broken-gl-you')
    expect(box).toHaveTextContent('GitLab refuses your token')
    expect(box).toHaveTextContent('Your own actions in northwind/mobile-api and northwind/storefront fail until it is replaced.')
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
    expect(screen.queryByTestId('ee-account-create-gl-you')).toBeNull()
  })

  it("a crew's broken account asks the plan for that crew and creates for it", async () => {
    gateway(withState('gl-crew-alpha', 'rejected'), { 'POST /accounts/plan': { can_create: true }, 'POST /accounts/create': { ref: 'gl-crew-alpha' } })
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId('ee-account-create-gl-crew-alpha'))
    expect(screen.getByTestId('ee-account-broken-gl-crew-alpha')).toHaveTextContent('Crew Alpha cannot work in northwind/storefront until it is replaced.')
    expect(calls('POST', '/accounts/plan')[0][2]).toEqual({ binding: 'storefront', crew: 'c_alpha' })
    await waitFor(() => expect(calls('POST', '/accounts/create')[0][2]).toEqual({ binding: 'storefront', crew: 'c_alpha', replace: true }))
  })

  it('"Check all" asks for every account, then reads the list again', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    routes['GET /accounts'] = fx.D1
    await userEvent.click(screen.getByTestId('ee-accounts-check'))
    await waitFor(() => expect(screen.getByTestId('ee-accounts-count-working')).toHaveTextContent('11 accounts, all working'))
    expect(calls('POST', '/accounts/check')).toEqual([['POST', '/accounts/check', {}]])
    expect(screen.queryByTestId(BOX)).toBeNull()
  })

  it('a failed "Check all" says why and keeps the list', async () => {
    gateway(fx.D1, { 'POST /accounts/check': new SetupApiError(502, 'forge_error', 'gitlab.example.com did not answer') })
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    await userEvent.click(screen.getByTestId('ee-accounts-check'))
    expect(await screen.findByTestId('ee-setup-error')).toBeInTheDocument()
    expect(screen.getAllByTestId(ROW)).toHaveLength(11)
  })

  it('no account yet', async () => {
    gateway({ accounts: [], counts: { total: 0, working: 0, expiring: 0, expired: 0, rejected: 0, unused: 0 } })
    wrap(<AccountsPage />)
    expect(await screen.findByTestId('ee-accounts-empty')).toHaveTextContent('No accounts yet.')
    expect(screen.queryByTestId(/^ee-accounts-count-/)).toBeNull()
  })

  it('a list that cannot be read offers "Try again"', async () => {
    gateway(fx.D1, { 'GET /accounts': new SetupApiError(500, 'internal', 'boom') })
    wrap(<AccountsPage />)
    expect(await screen.findByTestId('ee-accounts-error')).toHaveTextContent('The accounts could not be read')
    expect(screen.getByTestId('ee-accounts-check')).toBeDisabled()
    routes['GET /accounts'] = fx.D1
    await userEvent.click(screen.getByText('Try again'))
    expect(await screen.findByTestId('ee-account-gl-merger')).toBeInTheDocument()
  })

  it('a refresh that fails keeps the rows and says they may be out of date', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    await screen.findByTestId('ee-account-gl-merger')
    routes['GET /accounts'] = new SetupApiError(500, 'internal', 'boom')
    await client.refetchQueries({ queryKey: ['issue-radar-ee', 'setup', 'accounts'] })
    expect(await screen.findByTestId('ee-accounts-stale')).toBeInTheDocument()
    expect(screen.getAllByTestId(ROW)).toHaveLength(12)
  })
})

describe('AccountsMark', () => {
  it('shows the warning icon while an account is rejected or expired', async () => {
    gateway(fx.D2)
    const rejected = wrap(<AccountsMark />)
    expect(await screen.findByTestId('ee-accounts-mark')).toHaveTextContent('An account is rejected or has expired')
    rejected.unmount()
    gateway(withState('gl-triager', 'expired'))
    wrap(<AccountsMark />)
    expect(await screen.findByTestId('ee-accounts-mark')).toBeInTheDocument()
  })

  it.each([
    ['every account works', fx.D1],
    ['one only expires soon and one is unused', { ...fx.D2, accounts: fx.D2.accounts.filter((a) => a.state !== 'rejected') }],
  ])('shows nothing when %s', async (_name, list) => {
    gateway(list)
    const { container } = wrap(<AccountsMark />)
    await waitFor(() => expect(client.getQueryState(['issue-radar-ee', 'setup', 'accounts'])?.status).toBe('success'))
    expect(container).toBeEmptyDOMElement()
  })

  it('renders nothing without a query client or without the route', async () => {
    expect(render(<AccountsMark />).container).toBeEmptyDOMElement()
    gateway(fx.D2, { 'GET /accounts': undefined })
    const { container } = wrap(<AccountsMark />)
    await waitFor(() => expect(client.getQueryState(['issue-radar-ee', 'setup', 'accounts'])?.status).toBe('error'))
    expect(container).toBeEmptyDOMElement()
  })

  it('shares one request with the page', async () => {
    gateway(fx.D2)
    wrap(<><AccountsMark /><AccountsPage /></>)
    await screen.findByTestId('ee-accounts-mark')
    await screen.findByTestId('ee-account-gl-merger')
    expect(calls('GET', '/accounts')).toHaveLength(1)
  })
})

describe('the mounts', () => {
  const base = { repos: [], mainView: 'settings', onAddRepo: vi.fn() }
  const rowOf = (label: string) => screen.getByText(label).closest('button') as HTMLButtonElement

  it('the rail has the row "Accounts" after "Repositories"; it opens the page and is the current one when open', async () => {
    const openSettings = vi.fn()
    const onNavigate = vi.fn()
    ctx.value = { ...base, settingsTarget: { kind: 'general', anchor: 'account' }, openSettings }
    const first = render(<SettingsSection onNavigate={onNavigate} />)
    // #688: no "GitLab groups" row while no GitLab repository is connected (tests-ee/SetupFollowsRepo.test.tsx).
    expect(screen.getAllByRole('button').map((b) => b.textContent).slice(0, 4)).toEqual(['Account', 'Repositories', 'Accounts', 'Setup'])
    expect(screen.queryByText('GitLab groups')).toBeNull()
    expect(rowOf('Accounts')).not.toHaveAttribute('aria-current')
    await userEvent.click(rowOf('Accounts'))
    expect(openSettings).toHaveBeenCalledWith({ kind: 'accounts' })
    expect(onNavigate).toHaveBeenCalledTimes(1)
    first.unmount()

    ctx.value = { ...base, settingsTarget: { kind: 'accounts' }, openSettings }
    render(<SettingsSection />)
    expect(rowOf('Accounts')).toHaveAttribute('aria-current', 'page')
    expect(rowOf('Account')).not.toHaveAttribute('aria-current')
  })

  it('the rail row carries the warning mark while an account is broken', async () => {
    gateway(fx.D2)
    ctx.value = { ...base, settingsTarget: { kind: 'general', anchor: 'account' }, openSettings: vi.fn() }
    wrap(<SettingsSection />)
    expect(rowOf('Accounts')).toContainElement(await screen.findByTestId('ee-accounts-mark'))
  })

  it('the settings view shows the page for the new target and the other pages for theirs', async () => {
    gateway(fx.D1)
    ctx.value = { settingsTarget: { kind: 'accounts' } }
    const accounts = wrap(<SettingsView />)
    expect(await screen.findByTestId('ee-accounts')).toBeInTheDocument()
    expect(screen.queryByTestId('general-settings')).toBeNull()
    accounts.unmount()
    ctx.value = { settingsTarget: { kind: 'general', anchor: 'repos' } }
    const general = wrap(<SettingsView />)
    expect(screen.getByTestId('general-settings')).toBeInTheDocument()
    general.unmount()
    ctx.value = { settingsTarget: { kind: 'repo', owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: fx.GL_HOST } }
    wrap(<SettingsView />)
    expect(screen.getByTestId('repo-settings')).toBeInTheDocument()
  })
})

describe('accountsApi and the copy', () => {
  it('names the routes and sends no more than the contract', async () => {
    gateway(fx.D1, { 'POST /accounts/plan': { can_create: false }, 'POST /accounts/create': { ref: 'x' } })
    await accountsApi.list()
    await accountsApi.check()
    await accountsApi.check('gl-merger')
    await accountsApi.plan('northwind-storefront')
    await accountsApi.plan('northwind-storefront', 'c_alpha')
    await accountsApi.createAgain('northwind-storefront', { role: 'triager' })
    expect(call.mock.calls).toEqual([
      ['GET', '/accounts'],
      ['POST', '/accounts/check', {}],
      ['POST', '/accounts/check', { ref: 'gl-merger' }],
      ['POST', '/accounts/plan', { binding: 'northwind-storefront' }],
      ['POST', '/accounts/plan', { binding: 'northwind-storefront', crew: 'c_alpha' }],
      ['POST', '/accounts/create', { binding: 'northwind-storefront', role: 'triager', replace: true }],
    ])
  })

  it('has words for every state, kind and role', () => {
    for (const s of ['working', 'expiring', 'expired', 'rejected', 'unused', 'unknown'] as const) expect(copy.ACCOUNT_STATE[s].word).toBeTruthy()
    expect(copy.accountKindText('group-token', 'northwind')).toBe('Group access token · northwind')
    expect(copy.accountKindText('project-token', 'northwind/storefront')).toBe('Project access token')
    expect(copy.accountKindText('github-app', 'northwind-labs')).toBe('GitHub App · northwind-labs')
    expect(copy.accountKindText('pat')).toBe('Personal access token')
    expect(copy.accountKindText('unknown')).toBe('Not checked yet')
    expect((['operator', 'automation', 'triager', 'merger'] as const).map((r) => copy.accountRoleName(r))).toEqual(['You', 'Automation', 'Triager', 'Merger'])
    expect(copy.accountRoleName('crew', { name: 'Alpha' })).toBe('Crew Alpha')
    expect(copy.accountsCountText(1)).toBe('1 account')
    expect(copy.accountsAllWorking(1)).toBe('1 account, working')
    expect(copy.accountUsedByNothing('unknown')).toBe('nothing')
    expect(copy.accountUsedByNothing('operator')).toBe('nothing: you used it last')
    expect(copy.accountRoleName('unknown')).toBe('Not assigned')
    expect(copy.accountRoleName('fallback')).toBe('Fallback')
    expect(copy.accountExpiresText({ state: 'expiring', expires_at: '2026-11-12', renews: false, days_left: 1 })).toBe('in 1 day')
    expect(copy.accountExpiresText({ state: 'expiring', expires_at: '2026-11-11', renews: false, days_left: 0 })).toBe('today')
    expect(copy.accountExpiresText({ state: 'expired', expires_at: null, renews: false })).toBe('expired')
    expect(copy.accountNewLabel('operator', undefined, false)).toBe('Your new access token')
    expect(copy.accountNewLabel('crew', { name: 'Alpha' }, true)).toBe('New App for crew Alpha')
    const broken = (role: 'automation' | 'triager' | 'crew', projects: string[]) =>
      copy.accountBrokenCopy({ role, crew: { name: 'Alpha' }, kind: 'group-token', state: 'rejected', expires_at: null, projects }, 'gitlab')
    expect(broken('automation', ['a/b']).fix).toBe('Automatic steps in a/b do not run until it is replaced.')
    expect(broken('triager', ['a/b', 'c/d', 'e/f']).fix).toBe('New issues in a/b, c/d and e/f are not triaged until it is replaced.')
    expect(broken('crew', ['a/b']).title).toBe("GitLab refuses crew Alpha's token: it was revoked or has expired.")
    expect(broken('crew', []).fix).toBe('No repository takes it from here yet.')
    expect(copy.accountCheckLine('gl-merger', 'gitlab.example.com', 'credential_rejected')).toBe('gl-merger on gitlab.example.com: credential_rejected')
  })
})

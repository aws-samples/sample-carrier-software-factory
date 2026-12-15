/**
 * Issue Radar EE: the connect dialog ("+ Connect repo") and its error texts.
 *
 *   - connectErrorCopy / ConnectError — each connect error code as a sentence, a
 *     fix, at most one button and "Details".
 *   - EeConnectDialog — first repository; second on the same code host; second on
 *     a new address; accounts tied to another project; connecting; failed.
 *   - the access token — sent once in the request body, cleared whatever the
 *     answer, never in a URL, browser storage, a query cache or a log.
 *   - eeConnectApi — same-origin JSON POSTs.
 *
 * The gateway's answers here are hand-written fixtures of the route contract
 * (`POST /repos/connect/preview`, `POST /repos/connect`, `POST /forges/allow-host`).
 * GitHub answers are fixtures too: nothing here was run against github.com.
 */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { ConnectPreview } from '../apps/issue-radar-ee/ee/connectApi'

const connectApi = { preview: vi.fn(), connect: vi.fn(), allowHost: vi.fn() }
vi.mock('../apps/issue-radar-ee/ee/connectApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/ee/connectApi')>()),
  eeConnectApi: connectApi,
}))
const api = { repos: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api,
}))
vi.mock('../api/dashboardConfigQuery', () => ({ fetchDashboardConfig: vi.fn(async () => ({ gitlab_hosts: [] })) }))
vi.mock('../apps/issue-radar-ee/IssueRadarPage', () => ({ default: () => <div data-testid="upstream-page" /> }))
vi.mock('../apps/issue-radar-ee/ee/SetupPage', () => ({ default: () => <div data-testid="ee-setup-page" /> }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const DialogModule = await import('../apps/issue-radar-ee/ee/EeConnectDialog')
const EeConnectDialog = DialogModule.default
const { connectTarget, roleNote, unreachedText, reusedText } = DialogModule
const ConnectError = (await import('../apps/issue-radar-ee/ee/ConnectError')).default
const { connectErrorCopy, knownProblemCodes } = await import('../apps/issue-radar-ee/ee/setupCopy')
const EeShell = (await import('../apps/issue-radar-ee/ee/EeShell')).default
const { openSetup } = await import('../apps/issue-radar-ee/ee/openSetup')
const { UI_STATE_KEY } = await import('../apps/issue-radar-ee/lib/format')
const real = await vi.importActual<typeof import('../apps/issue-radar-ee/ee/connectApi')>('../apps/issue-radar-ee/ee/connectApi')

const TOKEN = 'glpat-SECRETVALUE1234567890'
const GITLAB = { kind: 'gitlab' as const, host: 'gitlab.com', project: 'northwind/mobile-api', login: 'maria.keller' }

let client: QueryClient
function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}><div className="relative">{node}</div></QueryClientProvider>)
}

function preview(over: Partial<ConnectPreview> = {}): ConnectPreview {
  return {
    host: 'gitlab.com', project: 'northwind/mobile-api', forge: 'gitlab-com', host_allowed: true,
    operator: { login: 'maria.keller', reaches: true },
    roles: [
      { role: 'automation', login: 'ee-automation', reaches: true, scope: 'group', scoped_to: 'northwind' },
      { role: 'triager', login: 'ee-triager', reaches: true, scope: 'group', scoped_to: 'northwind' },
      { role: 'merger', login: 'ee-merger', reaches: true, scope: 'group', scoped_to: 'northwind' },
    ],
    already_connected: false,
    ...over,
  }
}
const NO_ACCOUNTS = { forge: null, operator: null, roles: [] }

const handlers = () => ({ onConnected: vi.fn(), onOpenRepo: vi.fn(), onClose: vi.fn() })
const urlField = () => screen.getByLabelText('Repository address') as HTMLInputElement
const tokenField = () => screen.queryByLabelText(/^Your access token/) as HTMLInputElement | null
const connectButton = () => within(screen.getByRole('dialog')).getByRole('button', { name: /^(Connect|Connecting…|Try again)$/ })
/** Type an address and wait until the dialog has read its preview. */
async function typeAddress(text: string) {
  fireEvent.change(urlField(), { target: { value: text } })
  await waitFor(() => expect(connectApi.preview).toHaveBeenCalled())
  await waitFor(() => expect(client.isFetching()).toBe(0))
}

beforeEach(() => {
  for (const f of [...Object.values(connectApi), ...Object.values(api)]) f.mockReset()
  localStorage.clear()
  sessionStorage.clear()
})

describe('connect error texts (view 7)', () => {
  it('words every connect error code as in the approved mockup', () => {
    expect(connectErrorCopy('repo_not_visible', GITLAB)).toEqual({
      title: 'Your account cannot see northwind/mobile-api.',
      fix: 'Ask an owner of the project to add maria.keller with the Developer role, then connect again.',
    })
    expect(connectErrorCopy('credential_rejected', GITLAB)).toEqual({
      title: 'GitLab refused your access token.',
      fix: 'It has most likely expired or was revoked. Create a new one and paste it here.',
      action: { kind: 'replace-token', label: 'Replace the token' },
    })
    expect(connectErrorCopy('forge_unsupported', { ...GITLAB, host: 'gitlab.acme-labs.example' })).toEqual({
      title: 'gitlab.acme-labs.example is not an allowed address yet.',
      fix: 'Issue Radar EE only talks to addresses you allow.',
      action: { kind: 'allow-host', label: 'Allow this address' },
    })
    expect(connectErrorCopy('forge_error', GITLAB)).toEqual({
      title: 'gitlab.com did not answer.',
      fix: 'Check your network connection, then try again.',
      action: { kind: 'retry', label: 'Try again' },
    })
    expect(connectErrorCopy('repo_not_found', { ...GITLAB, project: 'northwind/mobil-api' })).toEqual({
      title: 'There is no repository at this address.',
      fix: 'Check the spelling: northwind/mobil-api.',
    })
    expect(connectErrorCopy('already_connected', GITLAB)).toEqual({
      title: 'This repository is already connected.',
      action: { kind: 'open-repo', label: 'Open northwind/mobile-api' },
    })
  })

  it('words them for GitHub, without a login, and for a code it does not know', () => {
    const gh = { kind: 'github' as const, host: 'github.com', project: 'northwind/mobile-api' }
    expect(connectErrorCopy('credential_rejected', gh).title).toBe('GitHub refused your access token.')
    expect(connectErrorCopy('repo_not_visible', gh).fix).toBe('Check the spelling, or ask an owner of the repository to add your account as a collaborator, then connect again.')
    // A token held to another address (the allow route marks a new address "typed tokens only").
    expect(connectErrorCopy('credential_not_for_forge', { ...GITLAB, host: 'gitlab.acme-labs.example' })).toEqual({
      title: 'This token cannot be used on gitlab.acme-labs.example.',
      fix: 'It belongs to another address, or was not entered here for gitlab.acme-labs.example. Paste an access token created on gitlab.acme-labs.example.',
      action: { kind: 'replace-token', label: 'Replace the token' },
    })
    // #25: GitLab accepts the role's token directly, the glab on the gateway does not pass it on.
    expect(connectErrorCopy('glab_token_dropped', GITLAB)).toEqual({
      title: "The glab on this computer does not pass the role's token to gitlab.com.",
      fix: "GitLab accepts the token when asked directly, so a wrapper script named glab may be removing GITLAB_TOKEN. Put the real glab first on the gateway's PATH, restart the gateway, then try again.",
      action: { kind: 'retry', label: 'Try again' },
    })
    // The connect route's two other refusals.
    expect(connectErrorCopy('bad_request', GITLAB)).toEqual({ title: 'This is not a repository address.', fix: 'Type the https address of the repository page, for example https://gitlab.com/group/project.' })
    expect(connectErrorCopy('bad_request', { ...GITLAB, message: 'operator_token must be one access token' }).title).toBe('This does not look like one access token.')
    expect(connectErrorCopy('config_invalid', { ...GITLAB, status: 400, message: "ee-bot is a project-token, not a person's access token: the operator is you; give your own personal access token" })).toEqual({
      title: "This is not a person's access token.",
      fix: 'Paste your own personal access token for GitLab, not a project, group or bot token.',
      action: { kind: 'replace-token', label: 'Replace the token' },
    })
    expect(connectErrorCopy('config_invalid', { ...GITLAB, status: 400, message: 'ee-automation is the account of the automation role: the operator needs a person\'s own account' }).title).toBe("This is not a person's access token.")
    expect(connectErrorCopy('config_invalid', { ...gh, status: 409, message: 'forge gitlab-x is set up for github.com as gitlab, not github' }).title).toBe('github.com is already set up as another kind of code host.')
    // The same code from a broken setup file is not blamed on the token or the host.
    for (const status of [400, 409]) {
      expect(connectErrorCopy('config_invalid', { ...GITLAB, status, message: 'roles.json: forges must be an object' })).toEqual({
        title: "Issue Radar EE's setup data is not valid.", fix: 'Open the Setup page and press Check again; Details say what is wrong.',
      })
    }
    // GitHub has one address, so there is nothing to allow.
    expect(connectErrorCopy('forge_unsupported', gh).action).toBeUndefined()
    expect(connectErrorCopy('owner_only', gh).title.length).toBeGreaterThan(10)
    expect(connectErrorCopy('no_such_code', gh).title).toBe('Problem: no_such_code.')
    expect(knownProblemCodes()).toEqual(expect.arrayContaining(['repo_not_found', 'already_connected']))
  })

  it('shows the sentence, the fix, one button and the raw reason under Details', async () => {
    const onAction = vi.fn()
    render(<ConnectError code="credential_rejected" message="401 Unauthorized" context={GITLAB} onAction={onAction} />)
    const box = screen.getByRole('alert')
    expect(box).toHaveTextContent('GitLab refused your access token.')
    expect(box).toHaveTextContent('It has most likely expired or was revoked.')
    expect(within(box).getByText('Details').closest('details')).toHaveTextContent('401 Unauthorized (credential_rejected)')
    expect(within(box).getAllByRole('button')).toHaveLength(1)
    await userEvent.click(within(box).getByRole('button', { name: 'Replace the token' }))
    expect(onAction).toHaveBeenCalledWith('replace-token')
  })

  it('has no button and no Details when there is nothing behind them', () => {
    render(<ConnectError code="already_connected" context={GITLAB} />)
    const box = screen.getByRole('alert')
    expect(box).toHaveTextContent('This repository is already connected.')
    expect(within(box).queryByRole('button')).toBeNull()
    expect(within(box).queryByText('Details')).toBeNull()
  })
})

describe('connectTarget and the account sentences', () => {
  it('reads the address forms people paste', () => {
    const want = { host: 'gitlab.com', project: 'northwind/mobile-api', url: 'https://gitlab.com/northwind/mobile-api' }
    for (const text of [
      'https://gitlab.com/northwind/mobile-api', 'https://gitlab.com/northwind/mobile-api/', 'https://gitlab.com/northwind/mobile-api.git',
      'https://gitlab.com/northwind/mobile-api.git/', 'gitlab.com/northwind/mobile-api', 'northwind/mobile-api', '  northwind/mobile-api  ',
      'https://gitlab.com/northwind/mobile-api/-/issues/4',
    ]) expect(connectTarget(text, 'gitlab', 'gitlab.com')).toMatchObject(want)
    // A host in the address wins over the selected one; nested groups stay whole.
    expect(connectTarget('https://gitlab.example.com/a/b/c/d.git', 'gitlab', 'gitlab.com')).toMatchObject({
      host: 'gitlab.example.com', project: 'a/b/c/d', repo: { owner: 'a/b/c', repo: 'd', provider: 'gitlab', host: 'gitlab.example.com' },
    })
    expect(connectTarget('https://github.com/Northwind/Mobile-API.git', 'github', '')).toMatchObject({
      host: 'github.com', project: 'Northwind/Mobile-API', url: 'https://github.com/Northwind/Mobile-API',
    })
    const long = `${'group-with-a-long-name/'.repeat(12)}project`
    expect(connectTarget(`https://gitlab.com/${long}`, 'gitlab', 'gitlab.com')?.project).toBe(long)
    for (const text of ['', 'northwind', 'https://gitlab.com/', 'not a url at all']) expect(connectTarget(text, 'gitlab', 'gitlab.com')).toBeNull()
    // A GitLab address is not a GitHub repository.
    expect(connectTarget('https://gitlab.com/northwind/mobile-api', 'github', '')).toBeNull()
  })

  it('says how far each account reaches', () => {
    expect(roleNote({ role: 'merger', login: 'm', reaches: true, scope: 'group' })).toBe('group token')
    expect(roleNote({ role: 'merger', login: 'm', reaches: true, scope: 'app' })).toBe('GitHub App')
    expect(roleNote({ role: 'merger', login: 'm', reaches: false, scope: 'project', scoped_to: 'northwind/storefront' })).toBe('northwind/storefront only')
    expect(roleNote({ role: 'merger', login: 'm', reaches: false, scope: 'app' })).toBe('not installed here')
    expect(roleNote({ role: 'merger', login: 'm', reaches: true, scope: 'unknown' })).toBe('could not be checked')
    const tied = preview().roles.map((r) => ({ ...r, reaches: false, scope: 'project' as const, scoped_to: 'northwind/storefront' }))
    expect(unreachedText(tied)).toBe('Three accounts are project tokens of northwind/storefront and do not reach this repository. You add tokens for it after connecting.')
    expect(unreachedText(tied.slice(0, 1))).toBe('One account is a project token of northwind/storefront and does not reach this repository. You add tokens for it after connecting.')
    expect(unreachedText(tied.map((r) => ({ ...r, scope: 'app' as const, scoped_to: undefined }))))
      .toBe('Three accounts are GitHub Apps that are not installed on this repository. You install them on it after connecting.')
    expect(unreachedText(preview().roles)).toBe('')
    expect(reusedText(preview().roles)).toBe('These accounts belong to the group northwind, so they reach this repository too.')
    expect(reusedText(preview().roles.map((r) => ({ ...r, scope: 'app' as const, scoped_to: undefined })))).toBe('These GitHub Apps are installed on this repository too.')
  })
})

describe('EeConnectDialog: the six states', () => {
  it('first repository: GitHub and GitLab only, the address and your own token (view 1)', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    connectApi.connect.mockResolvedValue({ binding: 'storefront', repo: { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.com' } })
    wrap(<EeConnectDialog first {...h} />)
    const dialog = screen.getByRole('dialog', { name: 'Connect a repository' })
    const providers = within(dialog).getAllByRole('button', { pressed: undefined }).filter((b) => b.hasAttribute('aria-pressed'))
    expect(providers.map((b) => b.textContent)).toEqual(['GitHub', 'GitLab'])
    expect(dialog).not.toHaveTextContent('Azure')
    // #679: a gateway that lists no GitLab address of its own opens on GitHub; the
    // typed address picks its own code host.
    await waitFor(() => expect(within(dialog).getByRole('button', { name: 'GitHub' })).toHaveAttribute('aria-pressed', 'true'))
    expect(within(dialog).getByText('Issues and pull requests of this repository go through Issue Radar EE.')).toBeInTheDocument()
    fireEvent.change(urlField(), { target: { value: 'https://gitlab.com/' } })
    expect(within(dialog).getByRole('button', { name: 'GitLab' })).toHaveAttribute('aria-pressed', 'true')
    expect(within(dialog).getByText('Issues and merge requests of this repository go through Issue Radar EE.')).toBeInTheDocument()
    // The token is asked for at once: with no repository there is no account yet.
    expect(tokenField()).toHaveAttribute('type', 'password')
    expect(dialog).toHaveTextContent('From GitLab: Preferences → Access tokens, scope api. Stored on this computer only. Never shown again.')
    expect(dialog).toHaveTextContent('After connecting you add the accounts crews and the merger work under.')
    expect(connectButton()).toBeDisabled()
    await typeAddress('https://gitlab.com/northwind/storefront')
    expect(connectButton()).toBeDisabled()
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    expect(connectButton()).toBeEnabled()
    await userEvent.click(connectButton())
    await waitFor(() => expect(h.onConnected).toHaveBeenCalledWith({ owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.com' }))
    expect(connectApi.connect).toHaveBeenCalledWith('https://gitlab.com/northwind/storefront', TOKEN)
  })

  it('second repository on the same code host: one field, the accounts shown as reused (view 3)', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview())
    connectApi.connect.mockResolvedValue({ binding: 'mobile-api', repo: { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: 'gitlab.com' } })
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    expect(tokenField()).toBeNull()
    await typeAddress('https://gitlab.com/northwind/mobile-api.git/')
    expect(connectApi.preview).toHaveBeenLastCalledWith('https://gitlab.com/northwind/mobile-api')
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getAllByRole('textbox')).toHaveLength(1)
    expect(tokenField()).toBeNull()
    const list = within(dialog).getByRole('list', { name: 'Already set up for gitlab.com, reused' })
    const rows = within(list).getAllByRole('listitem')
    expect(rows.map((r) => r.textContent)).toEqual([
      'Youmaria.keller', 'Automationee-automationgroup token', 'Triageree-triagergroup token', 'Mergeree-mergergroup token',
    ])
    for (const r of rows) expect(within(r).getByRole('img', { name: 'reaches this repository' })).toBeInTheDocument()
    expect(dialog).toHaveTextContent('These accounts belong to the group northwind, so they reach this repository too.')
    await userEvent.click(connectButton())
    await waitFor(() => expect(h.onConnected).toHaveBeenCalled())
    // No token was typed, so none is sent.
    expect(connectApi.connect).toHaveBeenCalledWith('https://gitlab.com/northwind/mobile-api', undefined)
  })

  it('second repository on a new address: Connect stays off until the address is allowed (view 4)', async () => {
    const h = handlers()
    const fresh = { host: 'gitlab.acme-labs.example', project: 'platform/billing', ...NO_ACCOUNTS }
    connectApi.preview.mockResolvedValue(preview({ ...fresh, host_allowed: false }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    await typeAddress('https://gitlab.acme-labs.example/platform/billing')
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('combobox', { name: 'GitLab address' })).toHaveTextContent('gitlab.acme-labs.example')
    expect(screen.getByTestId('ee-connect-allow')).toHaveTextContent('This address is new. Issue Radar EE only talks to addresses you allow.')
    expect(screen.getByLabelText('Your access token on this address')).toBeInTheDocument()
    expect(dialog).toHaveTextContent('Tokens from gitlab.com do not work here. Stored on this computer only. Never shown again.')
    expect(dialog).toHaveTextContent('Automation, triager and merger accounts for this address are added after connecting.')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    expect(connectButton()).toBeDisabled()
    fireEvent.keyDown(urlField(), { key: 'Enter' })
    expect(connectApi.connect).not.toHaveBeenCalled()

    connectApi.allowHost.mockResolvedValue({ host: 'gitlab.acme-labs.example' })
    connectApi.preview.mockResolvedValue(preview({ ...fresh, host_allowed: true }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Allow this address' }))
    expect(connectApi.allowHost).toHaveBeenCalledWith('gitlab.acme-labs.example')
    await waitFor(() => expect(screen.queryByTestId('ee-connect-allow')).toBeNull())
    // The token typed before allowing is still in the field.
    expect(tokenField()!.value).toBe(TOKEN)
    expect(connectButton()).toBeEnabled()
  })

  it('says to restart when the address is allowed only after a restart', async () => {
    connectApi.preview.mockResolvedValue(preview({ host: 'gitlab.acme-labs.example', project: 'platform/billing', ...NO_ACCOUNTS, host_allowed: false }))
    connectApi.allowHost.mockResolvedValue({ host: 'gitlab.acme-labs.example', restart_required: true })
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.acme-labs.example/platform/billing')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(screen.getByRole('button', { name: 'Allow this address' }))
    await waitFor(() => expect(screen.getByTestId('ee-connect-allow')).toHaveTextContent('Restart Kiro Crew to finish'))
    expect(screen.queryByRole('button', { name: 'Allow this address' })).toBeNull()
    expect(connectButton()).toBeDisabled()
  })

  it('accounts tied to another project are shown with a warning before connecting (view 5)', async () => {
    connectApi.preview.mockResolvedValue(preview({
      project: 'harbor-tools/invoices',
      roles: preview().roles.map((r) => ({ ...r, reaches: false, scope: 'project' as const, scoped_to: 'northwind/storefront' })),
    }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.com/harbor-tools/invoices')
    const dialog = screen.getByRole('dialog')
    const rows = within(within(dialog).getByRole('list', { name: 'Already set up for gitlab.com' })).getAllByRole('listitem')
    expect(within(rows[0]).getByRole('img', { name: 'reaches this repository' })).toBeInTheDocument()
    for (const r of rows.slice(1)) {
      expect(within(r).getByRole('img', { name: 'warning' })).toBeInTheDocument()
      expect(r).toHaveTextContent('northwind/storefront only')
    }
    expect(dialog).toHaveTextContent('Three accounts are project tokens of northwind/storefront and do not reach this repository. You add tokens for it after connecting.')
    // A warning, not a stop: the tokens are added on the repository page afterwards.
    expect(connectButton()).toBeEnabled()
  })

  it('GitHub: the role accounts are GitHub Apps, reused or not installed (fixtures only)', async () => {
    const apps = preview().roles.map((r) => ({ role: r.role, login: `${r.login}[bot]`, reaches: true, scope: 'app' as const }))
    connectApi.preview.mockResolvedValue(preview({ host: 'github.com', project: 'northwind/mobile-api', forge: 'github', roles: apps }))
    wrap(<EeConnectDialog knownHosts={['github.com']} {...handlers()} />)
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'GitHub' })).toHaveAttribute('aria-pressed', 'true')
    // GitHub has one address: no address select.
    expect(within(dialog).queryByRole('combobox')).toBeNull()
    await typeAddress('northwind/mobile-api')
    expect(connectApi.preview).toHaveBeenLastCalledWith('https://github.com/northwind/mobile-api')
    let rows = within(within(dialog).getByRole('list', { name: 'Already set up for github.com, reused' })).getAllByRole('listitem')
    expect(rows[1]).toHaveTextContent('Automationee-automation[bot]GitHub App')
    expect(dialog).toHaveTextContent('These GitHub Apps are installed on this repository too.')

    connectApi.preview.mockResolvedValue(preview({ host: 'github.com', project: 'northwind/other', forge: 'github', roles: apps.map((r) => ({ ...r, reaches: false })) }))
    await typeAddress('northwind/other')
    await waitFor(() => expect(within(dialog).getByRole('list', { name: 'Already set up for github.com' })).toBeInTheDocument())
    rows = within(within(dialog).getByRole('list')).getAllByRole('listitem')
    expect(within(rows[1]).getByRole('img', { name: 'warning' })).toBeInTheDocument()
    expect(rows[1]).toHaveTextContent('not installed here')
    expect(dialog).toHaveTextContent('Three accounts are GitHub Apps that are not installed on this repository. You install them on it after connecting.')
    expect(connectButton()).toBeEnabled()
  })
})

describe('EeConnectDialog: connecting and failing', () => {
  /** A connect that stays open until the test settles it. */
  function heldConnect() {
    let settle!: { resolve: (v: unknown) => void; reject: (e: unknown) => void }
    connectApi.connect.mockImplementation(() => new Promise((resolve, reject) => { settle = { resolve, reject } }))
    return () => settle
  }

  it('connecting: fields kept, a status line, the button busy; no second request, no closing (view 6)', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview())
    const settle = heldConnect()
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    // A double click and Enter while it runs: still one request.
    await userEvent.dblClick(connectButton())
    fireEvent.keyDown(urlField(), { key: 'Enter' })
    expect(connectApi.connect).toHaveBeenCalledTimes(1)
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('status')).toHaveTextContent('Reading northwind/mobile-api as maria.keller…')
    expect(connectButton()).toHaveTextContent('Connecting…')
    expect(connectButton()).toBeDisabled()
    expect(urlField()).toHaveValue('https://gitlab.com/northwind/mobile-api')
    expect(urlField()).toHaveAttribute('readonly')
    expect(within(dialog).getByRole('list', { name: /reused/ })).toBeInTheDocument()
    // Closing would not stop the connect, so it is refused while it runs.
    expect(within(dialog).getByRole('button', { name: 'Close' })).toBeDisabled()
    fireEvent.keyDown(document, { key: 'Escape' })
    await userEvent.click(screen.getByRole('button', { name: 'Close the connect dialog' }))
    expect(h.onClose).not.toHaveBeenCalled()
    await act(async () => { settle().resolve({ binding: 'b', repo: { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: 'gitlab.com' } }) })
    expect(h.onConnected).toHaveBeenCalledTimes(1)
  })

  it('failed: the cause, the fix and Details in the dialog, the button says Try again (view 7)', async () => {
    connectApi.preview.mockResolvedValue(preview())
    connectApi.connect.mockRejectedValue(new SetupApiError(404, 'repo_not_visible', 'GET projects/northwind%2Fmobile-api as maria.keller: 404 Project Not Found'))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    await userEvent.click(connectButton())
    const box = await screen.findByRole('alert')
    expect(box).toHaveTextContent('Your account cannot see northwind/mobile-api.')
    expect(box).toHaveTextContent('Ask an owner of the project to add maria.keller with the Developer role, then connect again.')
    expect(within(box).getByText('Details').closest('details')).toHaveTextContent('GET projects/northwind%2Fmobile-api as maria.keller: 404 Project Not Found (repo_not_visible)')
    expect(connectButton()).toHaveTextContent('Try again')
    expect(connectButton()).toBeEnabled()
    // As in the mockup: the error takes the place of the accounts list.
    expect(screen.queryByRole('list')).toBeNull()
    await userEvent.click(connectButton())
    await waitFor(() => expect(connectApi.connect).toHaveBeenCalledTimes(2))
    // Editing the address takes the old error away.
    await screen.findByRole('alert')
    fireEvent.change(urlField(), { target: { value: 'https://gitlab.com/northwind/mobile' } })
    expect(screen.queryByRole('alert')).toBeNull()
    expect(connectButton()).toHaveTextContent('Connect')
  })

  it.each([
    ['credential_rejected', '401 Unauthorized', 'GitLab refused your access token.', 'It has most likely expired or was revoked. Create a new one and paste it here.', 'Replace the token'],
    ['forge_unsupported', '', 'gitlab.com is not an allowed address yet.', 'Issue Radar EE only talks to addresses you allow.', 'Allow this address'],
    ['forge_error', 'connect timeout after 20 s', 'gitlab.com did not answer.', 'Check your network connection, then try again.', 'Try again'],
    ['repo_not_found', '404 Project Not Found', 'There is no repository at this address.', 'Check the spelling: northwind/mobile-api.', null],
    ['already_connected', '', 'This repository is already connected.', null, 'Open northwind/mobile-api'],
  ])('failed with %s: the text of view 7', async (code, message, title, fix, action) => {
    connectApi.preview.mockResolvedValue(preview())
    connectApi.connect.mockRejectedValue(new SetupApiError(400, code, message))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    await userEvent.click(connectButton())
    const box = await screen.findByRole('alert')
    expect(within(box).getByText(title)).toBeInTheDocument()
    if (fix) expect(within(box).getByText(fix)).toBeInTheDocument()
    if (action) expect(within(box).getByRole('button', { name: action })).toBeInTheDocument()
    else expect(within(box).queryByRole('button')).toBeNull()
  })

  it('the one button of an error does its thing: replace the token, allow, try again, open', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview())
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')

    connectApi.connect.mockRejectedValueOnce(new SetupApiError(401, 'credential_rejected', '401 Unauthorized'))
    await userEvent.click(connectButton())
    await userEvent.click(await screen.findByRole('button', { name: 'Replace the token' }))
    await waitFor(() => expect(tokenField()).toHaveFocus())
    // A new token is needed before another try.
    expect(connectButton()).toBeDisabled()
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    connectApi.connect.mockRejectedValueOnce(new SetupApiError(502, 'forge_error', 'connect timeout after 20 s'))
    await userEvent.click(connectButton())
    expect(connectApi.connect).toHaveBeenLastCalledWith('https://gitlab.com/northwind/mobile-api', TOKEN)

    connectApi.connect.mockRejectedValueOnce(new SetupApiError(400, 'forge_unsupported', ''))
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(within(await screen.findByRole('alert')).getByRole('button', { name: 'Try again' }))
    connectApi.allowHost.mockResolvedValue({ host: 'gitlab.com' })
    await userEvent.click(await screen.findByRole('button', { name: 'Allow this address' }))
    expect(connectApi.allowHost).toHaveBeenCalledWith('gitlab.com')
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())

    connectApi.connect.mockRejectedValueOnce(new SetupApiError(409, 'already_connected', ''))
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(connectButton())
    await userEvent.click(await screen.findByRole('button', { name: 'Open northwind/mobile-api' }))
    expect(h.onOpenRepo).toHaveBeenCalledWith({ owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: 'gitlab.com' })
  })

  it('a repository the preview already knows is connected: one sentence and Open, Connect off', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview({ already_connected: true }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    expect(await screen.findByRole('alert')).toHaveTextContent('This repository is already connected.')
    expect(connectButton()).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Open northwind/mobile-api' }))
    expect(h.onOpenRepo).toHaveBeenCalled()
    expect(connectApi.connect).not.toHaveBeenCalled()
  })

  it('still connects when the preview cannot be read', async () => {
    connectApi.preview.mockRejectedValue(new SetupApiError(404, '', ''))
    connectApi.connect.mockResolvedValue({ binding: 'b', repo: {} })
    const h = handlers()
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    expect(screen.getByRole('dialog')).toHaveTextContent('The accounts for this address could not be read. You can still connect.')
    await userEvent.click(connectButton())
    // An answer without the repository still opens the one that was typed.
    await waitFor(() => expect(h.onConnected).toHaveBeenCalledWith({ owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: 'gitlab.com' }))
  })
})

describe('EeConnectDialog: the access token', () => {
  /** Everything a token could have leaked into, as one string. */
  function traces(logs: ReturnType<typeof vi.spyOn>[]) {
    return JSON.stringify({
      local: { ...localStorage }, session: { ...sessionStorage }, url: window.location.href,
      queries: client.getQueryCache().getAll().map((q) => [q.queryKey, q.state.data]),
      mutations: client.getMutationCache().getAll().map((m) => [m.state.variables, m.state.data]),
      logs: logs.flatMap((l) => l.mock.calls),
      html: document.body.innerHTML,
    })
  }

  it.each([
    ['a success', () => connectApi.connect.mockResolvedValue({ binding: 'b', repo: { owner: 'northwind', repo: 'storefront' } })],
    ['a refusal', () => connectApi.connect.mockRejectedValue(new SetupApiError(401, 'credential_rejected', '401 Unauthorized'))],
    ['a network failure', () => connectApi.connect.mockRejectedValue(new TypeError('Failed to fetch'))],
  ])('is sent once and gone from the page after %s', async (_name, answer) => {
    const logs = (['log', 'info', 'warn', 'error', 'debug'] as const).map((m) => vi.spyOn(console, m).mockImplementation(() => undefined))
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    answer()
    const h = handlers()
    wrap(<EeConnectDialog first {...h} />)
    await typeAddress('https://gitlab.com/northwind/storefront')
    const field = tokenField()!
    fireEvent.change(field, { target: { value: `  ${TOKEN}\n` } })
    // React does not hold the value: the field is not a controlled input.
    expect(field.getAttribute('value')).toBeNull()
    await userEvent.click(connectButton())
    await waitFor(() => expect(connectButton()).not.toHaveTextContent('Connecting…'))
    expect(connectApi.connect).toHaveBeenCalledTimes(1)
    expect(connectApi.connect).toHaveBeenCalledWith('https://gitlab.com/northwind/storefront', TOKEN)
    expect(tokenField()!.value).toBe('')
    expect(traces(logs)).not.toContain(TOKEN)
    // Another try needs the token typed again.
    if (!h.onConnected.mock.calls.length) expect(connectButton()).toBeDisabled()
    for (const l of logs) l.mockRestore()
  })

  it('is dropped when the code host is switched', async () => {
    wrap(<EeConnectDialog first knownHosts={[]} {...handlers()} />)
    await userEvent.click(screen.getByRole('button', { name: 'GitLab' }))
    fireEvent.change(urlField(), { target: { value: 'northwind/storefront' } })
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(screen.getByRole('button', { name: 'GitHub' }))
    expect(tokenField()!.value).toBe('')
    expect(screen.getByRole('dialog')).toHaveTextContent('From GitHub: a fine-grained token (Settings → Developer settings → Personal access tokens → Fine-grained tokens)')
    // A bare group/name reads the same on both and is kept; an address with a host is not.
    expect(urlField()).toHaveValue('northwind/storefront')
    fireEvent.change(urlField(), { target: { value: 'https://github.com/northwind/storefront' } })
    await userEvent.click(screen.getByRole('button', { name: 'GitLab' }))
    expect(urlField()).toHaveValue('')
    // A pasted address picks its own code host.
    fireEvent.change(urlField(), { target: { value: 'https://github.com/northwind/storefront' } })
    expect(screen.getByRole('button', { name: 'GitHub' })).toHaveAttribute('aria-pressed', 'true')
  })
})

describe('EeConnectDialog: keyboard and screen reader', () => {
  it('takes the focus, closes on Escape, names every button, announces the error', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview({ host_allowed: false }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    const dialog = screen.getByRole('dialog', { name: 'Connect a repository' })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    await waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true))
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    for (const b of within(dialog).getAllByRole('button')) expect(b).toHaveAccessibleName()
    expect(within(dialog).getByRole('combobox')).toHaveAccessibleName('GitLab address')
    expect(urlField()).toHaveAccessibleName('Repository address')
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(h.onClose).toHaveBeenCalledTimes(1))
  })

  it('Enter in the address field connects', async () => {
    connectApi.preview.mockResolvedValue(preview())
    connectApi.connect.mockResolvedValue({ binding: 'b', repo: {} })
    const h = handlers()
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...h} />)
    await typeAddress('northwind/mobile-api')
    fireEvent.keyDown(urlField(), { key: 'Enter' })
    await waitFor(() => expect(h.onConnected).toHaveBeenCalled())
  })
})

describe('EeShell with the connect dialog', () => {
  it('shows the dialog on a gateway with no repository, opens the new repository on its settings page', async () => {
    api.repos.mockResolvedValue({ repos: [] })
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    connectApi.connect.mockResolvedValue({ binding: 'storefront', repo: { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.com' } })
    wrap(<EeShell />)
    expect(await screen.findByTestId('ee-shell-connect')).toBeInTheDocument()
    expect(screen.getByRole('dialog', { name: 'Connect a repository' })).toBeInTheDocument()
    // No Setup link above the page any more: its door is the row in Settings.
    expect(screen.queryByText(/Setup: roles, accounts, steps/)).not.toBeInTheDocument()
    await typeAddress('https://gitlab.com/northwind/storefront')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    api.repos.mockResolvedValue({ repos: [{ owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.com' }] })
    await userEvent.click(connectButton())
    expect(await screen.findByTestId('upstream-page')).toBeInTheDocument()
    const stored = JSON.parse(localStorage.getItem(UI_STATE_KEY) ?? '{}')
    expect(stored.mainView).toBe('settings')
    expect(stored.settingsTarget).toEqual({ kind: 'repo', owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: 'gitlab.com' })
    expect(JSON.stringify({ ...localStorage })).not.toContain(TOKEN)
  })

  it('closing the first dialog opens the setup page, and Back returns to the dialog', async () => {
    api.repos.mockResolvedValue({ repos: [] })
    wrap(<EeShell />)
    await screen.findByTestId('ee-shell-connect')
    await userEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(await screen.findByTestId('ee-setup-page')).toBeInTheDocument()
    await userEvent.click(screen.getByTestId('ee-shell-back'))
    expect(await screen.findByRole('dialog', { name: 'Connect a repository' })).toBeInTheDocument()
  })
})

describe('eeConnectApi', () => {
  const fetchMock = vi.fn()
  beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock) })
  afterEach(() => { vi.unstubAllGlobals() })

  it('sends the token in a same-origin JSON body only, and only when there is one', async () => {
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ binding: 'b', repo: {} })))
    await real.eeConnectApi.connect('https://gitlab.com/northwind/storefront', TOKEN)
    await real.eeConnectApi.connect('https://gitlab.com/northwind/storefront')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/apps/issue-radar-ee/repos/connect')
    expect(init).toMatchObject({ method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' } })
    expect(JSON.parse(init.body)).toEqual({ url: 'https://gitlab.com/northwind/storefront', operator_token: TOKEN })
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ url: 'https://gitlab.com/northwind/storefront' })
  })

  it('calls the preview and allow-host routes, and keeps an error code apart from its message', async () => {
    fetchMock.mockImplementation(async () => new Response(JSON.stringify(preview())))
    await expect(real.eeConnectApi.preview('https://gitlab.com/a/b')).resolves.toMatchObject({ host: 'gitlab.com' })
    await real.eeConnectApi.allowHost('gitlab.example.com')
    expect(fetchMock.mock.calls.map((c) => [c[0], JSON.parse(c[1].body)])).toEqual([
      ['/api/apps/issue-radar-ee/repos/connect/preview', { url: 'https://gitlab.com/a/b' }],
      ['/api/apps/issue-radar-ee/forges/allow-host', { host: 'gitlab.example.com' }],
    ])
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ error: 'repo_not_found', message: '404 Project Not Found' }), { status: 404 }))
    await expect(real.eeConnectApi.connect('https://gitlab.com/a/b', TOKEN)).rejects.toMatchObject({ status: 404, code: 'repo_not_found', message: '404 Project Not Found' })
    fetchMock.mockImplementation(async () => new Response('<!doctype html>', { status: 200 }))
    await expect(real.eeConnectApi.preview('https://gitlab.com/a/b')).rejects.toMatchObject({ code: 'not_json' })
  })
})

describe('EeConnectDialog: after review', () => {
  const NEW_HOST = { host: 'gitlab.acme-labs.example', project: 'platform/billing', ...NO_ACCOUNTS }

  it('a try that needs the token again goes to the token field, not to a silent no-op', async () => {
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    connectApi.connect.mockRejectedValue(new SetupApiError(502, 'forge_error', 'connect timeout after 20 s'))
    wrap(<EeConnectDialog first {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/storefront')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(connectButton())
    await userEvent.click(within(await screen.findByRole('alert')).getByRole('button', { name: 'Try again' }))
    expect(tokenField()).toHaveFocus()
    expect(tokenField()).toHaveAttribute('placeholder', 'Paste the token again')
    expect(connectApi.connect).toHaveBeenCalledTimes(1)
  })

  it('keeps the typed token while the address is corrected on the same code host, drops it on another', async () => {
    connectApi.preview.mockImplementation(async (url: string) => preview({ ...NEW_HOST, host: new URL(url).host }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.acme-labs.example/platform/biling')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    fireEvent.change(urlField(), { target: { value: 'https://gitlab.acme-labs.example/platform/billing' } })
    // Still there while the next preview is read, and after it.
    expect(tokenField()!.value).toBe(TOKEN)
    await waitFor(() => expect(connectApi.preview).toHaveBeenLastCalledWith('https://gitlab.acme-labs.example/platform/billing'))
    await waitFor(() => expect(client.isFetching()).toBe(0))
    expect(tokenField()!.value).toBe(TOKEN)
    fireEvent.change(urlField(), { target: { value: 'https://gitlab.other.example/platform/billing' } })
    await waitFor(() => expect(connectApi.preview).toHaveBeenLastCalledWith('https://gitlab.other.example/platform/billing'))
    await waitFor(() => expect(client.isFetching()).toBe(0))
    expect(tokenField()!.value).toBe('')
    expect(connectButton()).toBeDisabled()
  })

  it('cuts the token out of a reason that repeats it', async () => {
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    connectApi.connect.mockRejectedValue(new SetupApiError(401, 'credential_rejected', `401 for PRIVATE-TOKEN ${TOKEN}`))
    wrap(<EeConnectDialog first {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/storefront')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(connectButton())
    expect(await screen.findByRole('alert')).toHaveTextContent('401 for PRIVATE-TOKEN ••• (credential_rejected)')
    expect(document.body.innerHTML).not.toContain(TOKEN)
  })

  it('Enter in the token field connects once and leaves the field empty', async () => {
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    connectApi.connect.mockResolvedValue({ binding: 'b', repo: {} })
    const h = handlers()
    wrap(<EeConnectDialog first {...h} />)
    await typeAddress('https://gitlab.com/northwind/storefront')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    fireEvent.keyDown(tokenField()!, { key: 'Enter' })
    await waitFor(() => expect(h.onConnected).toHaveBeenCalled())
    expect(connectApi.connect).toHaveBeenCalledWith('https://gitlab.com/northwind/storefront', TOKEN)
    expect(tokenField()!.value).toBe('')
  })

  it('takes a credential out of a pasted address and refuses an address that is not https', async () => {
    connectApi.preview.mockResolvedValue(preview())
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    fireEvent.change(urlField(), { target: { value: `https://oauth2:${TOKEN}@gitlab.com/northwind/mobile-api.git` } })
    expect(urlField()).toHaveValue('https://gitlab.com/northwind/mobile-api.git')
    expect(document.body.innerHTML).not.toContain(TOKEN)
    for (const text of ['ssh://git@gitlab.com/northwind/mobile-api.git', 'http://gitlab.com/northwind/mobile-api', 'git@gitlab.com:northwind/mobile-api.git']) {
      fireEvent.change(urlField(), { target: { value: text } })
      expect(connectTarget(text, 'gitlab', 'gitlab.com')).toBeNull()
      expect(urlField()).toHaveAccessibleDescription(/Type the repository's web address, for example https:\/\//)
      expect(connectButton()).toBeDisabled()
    }
    expect(connectTarget('https://GitLab.com./northwind/mobile-api', 'gitlab', 'gitlab.com')?.url).toBe('https://gitlab.com/northwind/mobile-api')
    expect(connectTarget('https://gitlab.example.com:8443/a/b', 'gitlab', 'gitlab.com')?.host).toBe('gitlab.example.com:8443')
  })

  it('starts in the address field and says so when Kiro Crew does not answer', async () => {
    connectApi.preview.mockResolvedValue(preview())
    connectApi.connect.mockRejectedValue(new TypeError('Failed to fetch'))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await waitFor(() => expect(urlField()).toHaveFocus())
    await typeAddress('northwind/mobile-api')
    await userEvent.click(connectButton())
    const box = await screen.findByRole('alert')
    expect(box).toHaveTextContent('Kiro Crew did not answer the connect request.')
    expect(box).toHaveTextContent('Check that Kiro Crew is running and up to date, then try again.')
    expect(connectErrorCopy('not_json', GITLAB).title).toBe('Kiro Crew did not answer the connect request.')
  })

  it('a long repository name does not push the text out of the error or the row', () => {
    const long = `${'group-with-a-long-name/'.repeat(12)}project`
    render(<ConnectError code="already_connected" context={{ ...GITLAB, project: long }} onAction={() => undefined} />)
    const button = screen.getByRole('button', { name: `Open ${long}` })
    expect(button.parentElement).toHaveClass('max-w-[200px]')
    expect(button.firstElementChild).toHaveClass('truncate')
    expect(button).toHaveAttribute('title', `Open ${long}`)
  })

  it('EeShell stays on the dialog while the first connect is under way, and shows how it ends', async () => {
    api.repos.mockResolvedValue({ repos: [] })
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    let fail!: (e: unknown) => void
    connectApi.connect.mockImplementation(() => new Promise((_resolve, reject) => { fail = reject }))
    wrap(<EeShell />)
    await screen.findByTestId('ee-shell-connect')
    await typeAddress('https://gitlab.com/northwind/storefront')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(connectButton())
    // Closing is the way to the setup page; while the connect runs the dialog stays, so its end is seen.
    await waitFor(() => expect(connectApi.connect).toHaveBeenCalled())
    fireEvent.keyDown(document, { key: 'Escape' })
    await userEvent.click(screen.getByLabelText('Close the connect dialog'))
    act(() => openSetup()) // and nothing else may open the setup page meanwhile
    expect(screen.getByTestId('ee-shell-connect')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-shell-setup')).not.toBeInTheDocument()
    await act(async () => { fail(new SetupApiError(404, 'repo_not_found', '404 Project Not Found')) })
    expect(await screen.findByRole('alert')).toHaveTextContent('There is no repository at this address.')
    expect(screen.queryByTestId('ee-shell-setup')).not.toBeInTheDocument()
  })
})

describe('EeConnectDialog: a refused "Allow this address"', () => {
  it.each([
    ['host_invalid', 'gitlab.acme-labs.example is not an address that can be allowed.'],
    ['host_not_public', 'gitlab.acme-labs.example is on a local or private network, so it cannot be allowed from this page.'],
    ['host_unresolved', 'gitlab.acme-labs.example was not found from this computer.'],
    ['host_in_use', 'gitlab.acme-labs.example is already listed in Kiro Crew as another kind of host.'],
    ['host_not_applied', 'The address was saved, but a local settings file overrides the list.'],
    ['too_many_hosts', 'The list of allowed addresses is full.'],
    ['config_unwritable', "Kiro Crew's settings file could not be written. Nothing was changed."],
  ])('%s is said in words, and Connect stays off', async (code, title) => {
    connectApi.preview.mockResolvedValue(preview({ host: 'gitlab.acme-labs.example', project: 'platform/billing', ...NO_ACCOUNTS, host_allowed: false }))
    connectApi.allowHost.mockRejectedValue(new SetupApiError(400, code, 'the gateway said why'))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://GitLab.Acme-Labs.example:443/platform/billing')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(screen.getByRole('button', { name: 'Allow this address' }))
    // The host goes out as the allow route wants it: lowercase, no default port.
    expect(connectApi.allowHost).toHaveBeenCalledWith('gitlab.acme-labs.example')
    const box = await screen.findByRole('alert')
    expect(within(box).getByText(title)).toBeInTheDocument()
    expect(box).toHaveTextContent(`the gateway said why (${code})`)
    // The way to try again is the "Allow this address" button, still in its row.
    expect(within(box).queryByRole('button')).toBeNull()
    expect(screen.getByRole('button', { name: 'Allow this address' })).toBeEnabled()
    expect(connectButton()).toBeDisabled()
    // The typed token is still there for after the address is allowed.
    expect(tokenField()!.value).toBe(TOKEN)
  })

  it('says how to allow an address on a private network, without a command that would replace the list', () => {
    const fix = connectErrorCopy('host_not_public', { ...GITLAB, host: 'gitlab.internal.example' }).fix
    expect(fix).toContain('add "gitlab.internal.example" to the dashboard.gitlab_hosts setting')
    expect(fix).toContain('keep the hosts already listed')
    expect(fix).not.toContain("'[")
  })
})

describe('EeConnectDialog on the merged connect routes', () => {
  it('a gateway without the allow route: the terminal command in the row, and Check again', async () => {
    const fresh = { host: 'gitlab.acme-labs.example', project: 'platform/billing', ...NO_ACCOUNTS }
    connectApi.preview.mockResolvedValue(preview({ ...fresh, host_allowed: false }))
    // The dashboard's catch-all answer for a route this build does not have.
    connectApi.allowHost.mockRejectedValue(new SetupApiError(404, 'not found', ''))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.acme-labs.example/platform/billing')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(screen.getByRole('button', { name: 'Allow this address' }))
    await waitFor(() => expect(screen.getByTestId('ee-connect-allow')).toHaveTextContent('This address is new. Allow it in a terminal, then check again:'))
    expect(screen.getByTestId('ee-connect-allow-command')).toHaveTextContent(
      `kirocrew config set dashboard.gitlab_hosts '["gitlab.acme-labs.example"]' && kirocrew restart`)
    // No error box for this: the row itself says what to do.
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Allow this address' })).toBeNull()
    expect(connectButton()).toBeDisabled()
    // Still not allowed: the row stays.
    const calls = connectApi.preview.mock.calls.length
    await userEvent.click(screen.getByRole('button', { name: 'Check again' }))
    await waitFor(() => expect(connectApi.preview.mock.calls.length).toBeGreaterThan(calls))
    await waitFor(() => expect(screen.getByTestId('ee-connect-allow')).toHaveTextContent('Not allowed yet.'))
    expect(screen.getByTestId('ee-connect-allow-command')).toBeInTheDocument()
    // Kiro Crew is restarting: said in the row, with no "you can still connect".
    connectApi.preview.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await userEvent.click(screen.getByRole('button', { name: 'Check again' }))
    await waitFor(() => expect(screen.getByTestId('ee-connect-allow')).toHaveTextContent('Kiro Crew is not answering yet. Try again in a moment.'))
    expect(screen.getByRole('dialog')).not.toHaveTextContent('You can still connect')
    expect(connectButton()).toBeDisabled()
    // Allowed in the terminal meanwhile: the row goes, the token is kept, Connect is on.
    connectApi.preview.mockResolvedValue(preview({ ...fresh, host_allowed: true }))
    await userEvent.click(screen.getByRole('button', { name: 'Check again' }))
    await waitFor(() => expect(screen.queryByTestId('ee-connect-allow')).toBeNull())
    expect(urlField()).toHaveFocus()
    expect(tokenField()!.value).toBe(TOKEN)
    expect(connectButton()).toBeEnabled()
    expect(connectApi.allowHost).toHaveBeenCalledTimes(1)
  })

  const NEW_ADDRESS = preview({ host: 'gitlab.acme-labs.example', project: 'platform/billing', ...NO_ACCOUNTS, host_allowed: false })
  /** Open the dialog on a new address and press "Allow this address" on a gateway that has no allow route. */
  async function allowWithoutRoute(address = 'https://gitlab.acme-labs.example/platform/billing', status = 404) {
    connectApi.allowHost.mockRejectedValue(new SetupApiError(status, status === 404 ? 'not found' : '', ''))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress(address)
    await userEvent.click(screen.getByRole('button', { name: 'Allow this address' }))
    await screen.findByRole('button', { name: 'Check again' })
  }

  it('the command keeps every address the settings hold, and a 405 counts as no route too', async () => {
    const { allowHostCommand } = await import('../apps/issue-radar-ee/ee/setupCopy')
    expect(allowHostCommand('gitlab.b.example', ['gitlab.a.example', 'gitlab.b.example']))
      .toBe(`kirocrew config set dashboard.gitlab_hosts '["gitlab.a.example","gitlab.b.example"]' && kirocrew restart`)
    const config = vi.mocked((await import('../api/dashboardConfigQuery')).fetchDashboardConfig)
    config.mockImplementation(async () => ({ gitlab_hosts: ['gitlab.a.example', 'GitLab.Old.example:8443'] }) as never)
    try {
      connectApi.preview.mockResolvedValue(NEW_ADDRESS)
      await allowWithoutRoute(undefined, 405)
      // As the settings hold them, in their order, the new one last.
      await waitFor(() => expect(screen.getByTestId('ee-connect-allow-command')).toHaveTextContent(
        `kirocrew config set dashboard.gitlab_hosts '["gitlab.a.example","GitLab.Old.example:8443","gitlab.acme-labs.example"]' && kirocrew restart`))
      expect(screen.getByTestId('ee-connect-allow-command')).toHaveAccessibleName('Command that allows this address')
    } finally {
      config.mockImplementation(async () => ({ gitlab_hosts: [] }) as never)
    }
  })

  it('gives no command when the current list cannot be read: one would wipe the other addresses', async () => {
    const config = vi.mocked((await import('../api/dashboardConfigQuery')).fetchDashboardConfig)
    config.mockImplementation(async () => { throw new Error('config unavailable') })
    try {
      connectApi.preview.mockResolvedValue(NEW_ADDRESS)
      await allowWithoutRoute()
      expect(screen.getByTestId('ee-connect-allow')).toHaveTextContent(
        'Allow it in a terminal: add "gitlab.acme-labs.example" to the dashboard.gitlab_hosts setting (see the list with `kirocrew config get dashboard.gitlab_hosts`), restart Kiro Crew, then check again.')
      expect(screen.queryByTestId('ee-connect-allow-command')).toBeNull()
    } finally {
      config.mockImplementation(async () => ({ gitlab_hosts: [] }) as never)
    }
  })

  it('never puts a host with shell characters into the command', async () => {
    const { allowHostCommand, allowByHandWithoutCommand } = await import('../apps/issue-radar-ee/ee/setupCopy')
    for (const host of ["a';id;'.example", 'a$(id).example', 'a`id`.example', 'a b.example', 'a&b.example', '-a.example', 'a.example:port', '']) {
      expect(allowHostCommand(host, [])).toBeNull()
      expect(allowHostCommand('gitlab.ok.example', [host])).toBeNull()
      expect(allowByHandWithoutCommand(host)).toBe('This is not an address that can be allowed. Check the repository address.')
    }
    expect(allowHostCommand('gitlab.ok.example:8443', [])).toContain('["gitlab.ok.example:8443"]')
    // In the dialog: the address parses, the gateway says "not allowed", and the row has no command.
    connectApi.preview.mockResolvedValue(preview({ ...NEW_ADDRESS, host: "a';id;'.example" }))
    await allowWithoutRoute("https://a';id;'.example/platform/billing")
    expect(screen.queryByTestId('ee-connect-allow-command')).toBeNull()
    expect(screen.getByTestId('ee-connect-allow')).toHaveTextContent('This is not an address that can be allowed.')
    expect(document.body.innerHTML).not.toContain('kirocrew config set')
  })

  it('a 404 that carries a refusal of the route is shown as that refusal, not as a missing route', async () => {
    connectApi.preview.mockResolvedValue(NEW_ADDRESS)
    connectApi.allowHost.mockRejectedValue(new SetupApiError(404, 'forge_not_found', 'no such forge'))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.acme-labs.example/platform/billing')
    await userEvent.click(screen.getByRole('button', { name: 'Allow this address' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('no such forge (forge_not_found)')
    expect(screen.queryByTestId('ee-connect-allow-command')).toBeNull()
    expect(screen.getByRole('button', { name: 'Allow this address' })).toBeInTheDocument()
  })

  it('Allow pressed in an error box, with no preview to go by, still ends in the terminal row', async () => {
    connectApi.preview.mockRejectedValue(new SetupApiError(500, '', ''))
    connectApi.connect.mockRejectedValue(new SetupApiError(400, 'forge_unsupported', 'gitlab.acme-labs.example is not in the allowlist'))
    connectApi.allowHost.mockRejectedValue(new SetupApiError(404, 'not found', ''))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.acme-labs.example/platform/billing')
    await userEvent.click(connectButton())
    await userEvent.click(within(await screen.findByRole('alert')).getByRole('button', { name: 'Allow this address' }))
    expect(await screen.findByTestId('ee-connect-allow-command')).toHaveTextContent('"gitlab.acme-labs.example"')
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('an account whose reach was not checked is a warning row, not a count in the footer', async () => {
    connectApi.preview.mockResolvedValue(preview({ roles: preview().roles.map((r, i) => (i ? r : { role: r.role, login: r.login, reaches: false, scope: 'unknown' as const })) }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    const rows = within(screen.getByRole('list', { name: 'Already set up for gitlab.com' })).getAllByRole('listitem')
    expect(within(rows[1]).getByRole('img', { name: 'warning' })).toBeInTheDocument()
    expect(rows[1]).toHaveTextContent('could not be checked')
    expect(screen.getByRole('dialog')).not.toHaveTextContent('not reach this repository')
    // A login the gateway has not read yet is a dash, not an empty cell.
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/other', roles: [{ role: 'merger', login: null, reaches: false, scope: 'unknown' }] }))
    await typeAddress('https://gitlab.com/northwind/other')
    await waitFor(() => expect(screen.getByTestId('ee-connect-account-merger')).toHaveTextContent('Merger—could not be checked'))
    expect(connectButton()).toBeEnabled()
  })

  it("a token that is not a person's: said in words, with Replace the token", async () => {
    connectApi.preview.mockResolvedValue(preview({ project: 'northwind/storefront', ...NO_ACCOUNTS }))
    connectApi.connect.mockRejectedValue(new SetupApiError(400, 'config_invalid', "ee-automation is a project-token, not a person's access token: the operator is you; give your own personal access token"))
    wrap(<EeConnectDialog first {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/storefront')
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(connectButton())
    const box = await screen.findByRole('alert')
    expect(box).toHaveTextContent("This is not a person's access token.")
    await userEvent.click(within(box).getByRole('button', { name: 'Replace the token' }))
    await waitFor(() => expect(tokenField()).toHaveFocus())
  })
})

describe('EeConnectDialog: a GitLab behind single sign-on (#389)', () => {
  const ACME = 'gitlab.acme-labs.example'
  const proxyField = () => screen.queryByLabelText('Local sign-in proxy') as HTMLInputElement | null

  it('words the sign-in answers and the proxy refusals', () => {
    const ctx = { ...GITLAB, host: ACME }
    expect(connectErrorCopy('sign_in_page', ctx)).toEqual({
      title: `${ACME} asks for a sign-in before it takes a token.`,
      fix: `Run your local sign-in proxy for ${ACME} on this computer and sign in through it. Then type its address in Local sign-in proxy and connect again.`,
    })
    expect(connectErrorCopy('sign_in_required', ctx).action).toEqual({ kind: 'retry', label: 'Try again' })
    expect(connectErrorCopy('via_unreachable', ctx).title).toBe('Nothing answers at this proxy address.')
    expect(connectErrorCopy('via_not_gitlab', ctx).fix).toBe(`Check that it is the local sign-in proxy for ${ACME}, then connect again.`)
    expect(connectErrorCopy('config_invalid', { ...ctx, status: 400, message: 'via must be on this machine: 127.0.0.1, [::1] or localhost' }).title)
      .toBe('This proxy address cannot be used.')
    expect(connectErrorCopy('config_invalid', { ...ctx, status: 400, message: 'via is already the local sign-in proxy of gitlab.other.example' }).title)
      .toBe('This proxy address is already used for another code host.')
  })

  it('after a sign-in answer it asks for the proxy and connects through it', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview({ host: ACME, project: 'northwind/mobile-api', ...NO_ACCOUNTS }))
    connectApi.connect
      .mockRejectedValueOnce(new SetupApiError(502, 'sign_in_page', `${ACME} asks for a sign-in before it takes a token`))
      .mockResolvedValueOnce({ binding: 'b', repo: { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: ACME } })
    wrap(<EeConnectDialog first knownHosts={[]} {...h} />)
    await typeAddress(`https://${ACME}/northwind/mobile-api`)
    expect(proxyField()).toBeNull()  // no proxy field before the code host asked for a sign-in
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(connectButton())
    const box = await screen.findByRole('alert')
    expect(box).toHaveTextContent(`${ACME} asks for a sign-in before it takes a token.`)
    expect(connectApi.connect).toHaveBeenNthCalledWith(1, `https://${ACME}/northwind/mobile-api`, TOKEN)
    // The field is there and has the focus; Connect waits for an address and the token again.
    await waitFor(() => expect(proxyField()).toHaveFocus())
    expect(connectButton()).toBeDisabled()
    fireEvent.change(proxyField()!, { target: { value: ' http://127.0.0.1:9000 ' } })
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    expect(connectButton()).toBeEnabled()
    await userEvent.click(connectButton())
    await waitFor(() => expect(h.onConnected).toHaveBeenCalledTimes(1))
    expect(connectApi.connect).toHaveBeenNthCalledWith(2, `https://${ACME}/northwind/mobile-api`, TOKEN, 'http://127.0.0.1:9000')
  })

  it('drops the proxy address when the address moves to another code host', async () => {
    connectApi.preview.mockResolvedValue(preview({ host: ACME, ...NO_ACCOUNTS }))
    connectApi.connect.mockRejectedValueOnce(new SetupApiError(502, 'sign_in_page', ''))
    wrap(<EeConnectDialog first knownHosts={[]} {...handlers()} />)
    await typeAddress(`https://${ACME}/northwind/mobile-api`)
    fireEvent.change(tokenField()!, { target: { value: TOKEN } })
    await userEvent.click(connectButton())
    await waitFor(() => expect(proxyField()).not.toBeNull())
    fireEvent.change(urlField(), { target: { value: 'https://gitlab.com/northwind/mobile-api' } })
    await waitFor(() => expect(proxyField()).toBeNull())
  })
})

describe('eeConnectApi with a proxy (#389)', () => {
  const fetchMock = vi.fn()
  beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock) })
  afterEach(() => { vi.unstubAllGlobals() })

  it('sends via in the body only when there is one', async () => {
    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ binding: 'b', repo: {} })))
    await real.eeConnectApi.connect('https://gitlab.acme-labs.example/g/p', TOKEN, 'http://127.0.0.1:9000')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual(
      { url: 'https://gitlab.acme-labs.example/g/p', operator_token: TOKEN, via: 'http://127.0.0.1:9000' })
  })
})

describe('EeConnectDialog on GitHub and a token that does not reach (#679)', () => {
  const { openingKind, operatorNote } = DialogModule
  const GH = 'github_pat_SECRETVALUE1234567890'

  it('opens on the code host of the repositories, else of the gateway\'s own GitLab address', () => {
    expect(openingKind(['github.com', 'github.com'], [])).toBe('github')
    expect(openingKind(['gitlab.com'], [])).toBe('gitlab')
    expect(openingKind(['github.com', 'gitlab.acme.example'], [])).toBe('gitlab')
    expect(openingKind([], [])).toBe('github')
    expect(openingKind([], ['gitlab.com'])).toBe('github')
    expect(openingKind([], ['gitlab.acme.example'])).toBe('gitlab')
    expect([operatorNote(true), operatorNote(false), operatorNote(null), operatorNote(undefined)])
      .toEqual([undefined, 'does not reach this repository', 'could not be checked; Connect checks it again', 'could not be checked; Connect checks it again'])
    expect(operatorNote(undefined, true)).toBe('left off this gateway')
  })

  it('a first GitHub address: pull requests, a fine-grained token and its rights from the permission table', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview({ host: 'github.com', project: 'octo/app', forge: null, operator: null, roles: [] }))
    connectApi.connect.mockResolvedValue({ binding: 'app', repo: { owner: 'octo', repo: 'app', provider: 'github', host: 'github.com' } })
    wrap(<EeConnectDialog first {...h} />)
    const dialog = screen.getByRole('dialog')
    await typeAddress('https://github.com/octo/app')
    expect(screen.getByRole('button', { name: 'GitHub' })).toHaveAttribute('aria-pressed', 'true')
    expect(dialog).toHaveTextContent('Issues and pull requests of this repository go through Issue Radar EE.')
    expect(dialog).not.toHaveTextContent('merge requests')
    // The operator row of go-live.md (ee-permissions.json), not written out in the dialog.
    expect(dialog).toHaveTextContent('From GitHub: a fine-grained token (Settings → Developer settings → Personal access tokens → Fine-grained tokens) with Repository access to every repository you connect on GitHub, '
      + 'Repository permissions: Issues: Read and write · Pull requests: Read and write · Contents: Read-only · Commit statuses: Read-only · Actions: Read-only.')
    expect(dialog).toHaveTextContent('To design a large issue in chat (the design is pushed to a feature/ branch as you): add Contents: Read and write. Otherwise leave it off.')
    fireEvent.change(tokenField()!, { target: { value: GH } })
    await userEvent.click(connectButton())
    await waitFor(() => expect(connectApi.connect).toHaveBeenCalledWith('https://github.com/octo/app', GH))
  })

  it('a second address the stored token cannot see: no reach mark, said so, and a token field for it', async () => {
    const h = handlers()
    connectApi.preview.mockResolvedValue(preview({
      host: 'github.com', project: 'migh/coldtest', forge: 'github-com',
      operator: { login: 'octo-operator', reaches: false }, roles: [],
    }))
    connectApi.connect.mockResolvedValue({ binding: 'coldtest', repo: { owner: 'migh', repo: 'coldtest', provider: 'github', host: 'github.com' } })
    wrap(<EeConnectDialog knownHosts={['github.com']} connected={[{ host: 'github.com', project: 'octo/first' }]} {...h} />)
    await typeAddress('https://github.com/migh/coldtest')
    const you = screen.getByTestId('ee-connect-account-you')
    expect(within(you).queryByRole('img', { name: 'reaches this repository' })).toBeNull()
    expect(within(you).getByRole('img', { name: 'warning' })).toBeInTheDocument()
    expect(you).toHaveTextContent('does not reach this repository')
    expect(screen.getByTestId('ee-connect-not-reached')).toHaveTextContent(
      'Your token for github.com (octo-operator) does not reach migh/coldtest. Give a token that does. It replaces the stored one on github.com, so let it reach octo/first too.')
    expect(screen.getByRole('dialog')).not.toHaveTextContent(', reused')
    expect(connectButton()).toBeDisabled()
    fireEvent.change(tokenField()!, { target: { value: GH } })
    expect(connectButton()).toBeEnabled()
    await userEvent.click(connectButton())
    await waitFor(() => expect(connectApi.connect).toHaveBeenCalledWith('https://github.com/migh/coldtest', GH))
  })

  it('an already connected repository whose token does not reach it asks for no token', async () => {
    connectApi.preview.mockResolvedValue(preview({ operator: { login: 'maria.keller', reaches: false }, already_connected: true }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    expect(screen.queryByTestId('ee-connect-not-reached')).toBeNull()
    expect(tokenField()).toBeNull()
  })

  it('a token left off this gateway on purpose: said on the row, no token field, not "reused"', async () => {
    connectApi.preview.mockResolvedValue(preview({ operator: { login: null, not_carried: true }, roles: [] }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    const you = screen.getByTestId('ee-connect-account-you')
    expect(you).toHaveTextContent('left off this gateway')
    expect(within(you).getByRole('img', { name: 'warning' })).toBeInTheDocument()
    expect(tokenField()).toBeNull()
    expect(screen.queryByTestId('ee-connect-not-reached')).toBeNull()
    expect(screen.getByRole('dialog')).not.toHaveTextContent(', reused')
  })

  it('a reach that could not be read is a warning, and no token is asked for', async () => {
    connectApi.preview.mockResolvedValue(preview({ operator: { login: 'maria.keller', reaches: null } }))
    wrap(<EeConnectDialog knownHosts={['gitlab.com']} {...handlers()} />)
    await typeAddress('https://gitlab.com/northwind/mobile-api')
    const you = screen.getByTestId('ee-connect-account-you')
    expect(within(you).getByRole('img', { name: 'warning' })).toBeInTheDocument()
    expect(you).toHaveTextContent('could not be checked')
    expect(screen.getByRole('dialog')).not.toHaveTextContent(', reused')
    expect(tokenField()).toBeNull()
    expect(screen.queryByTestId('ee-connect-not-reached')).toBeNull()
  })
})

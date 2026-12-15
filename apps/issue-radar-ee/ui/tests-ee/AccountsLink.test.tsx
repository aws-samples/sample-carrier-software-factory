/**
 * Issue Radar EE (#79): the link to one repository's accounts,
 * `/apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>[&host=…]` (`ee/setupLink.ts`).
 *
 *   - the shell opens the settings of the repository the link names, and only that
 *     repository's setup block takes the link;
 *   - on GitLab that block shows "Create the accounts for me" for that repository,
 *     on GitHub the pass that creates its GitHub Apps, with its start button;
 *   - the words are taken out of the address once; a link that names no single
 *     connected repository is said by the shell, and opens nothing.
 */
import { render, renderHook, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { RepoState } from '../apps/issue-radar-ee/ee/repoSetupApi'
import * as ax from './eeown-accountsFixtures'
import * as gx from './eeown-githubPassFixtures'
import * as fx from './eeown-repoSetupFixtures'

const call = vi.fn()
const setup = {
  check: vi.fn(), forges: vi.fn(), putForge: vi.fn(), credentials: vi.fn(), storeSecret: vi.fn(), putGithubApp: vi.fn(),
  verifyCredential: vi.fn(), bindings: vi.fn(), putBinding: vi.fn(), verifyBinding: vi.fn(),
}
const api = { crews: vi.fn() }
const ctx = { active: {} as unknown, switchRepo: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api, eeSetupApi: setup, setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))
vi.mock('../apps/issue-radar-ee/components/CrewEditor', () => ({ default: () => <div data-testid="crew-editor" /> }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const RepoSetupBlock = (await import('../apps/issue-radar-ee/ee/RepoSetupBlock')).default
const { readAccountsLink, reposOf, resetAccountsLink, useAccountsLink } = await import('../apps/issue-radar-ee/ee/setupLink')
const { ACCOUNTS_LINK } = await import('../apps/issue-radar-ee/ee/setupCopy')

const STOREFRONT = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: fx.HOST }
const MOBILE = { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab' as const, host: fx.HOST }
type Ref = { owner: string; repo: string; provider: 'gitlab' | 'github'; host: string }

let routes: Record<string, unknown>
function gateway(states: RepoState[], o: { forge: unknown; bindings: unknown[]; extra?: Record<string, unknown>; crews?: { id: string; name: string }[] }) {
  routes = { 'GET /repos/state': { repos: states }, ...(o.extra ?? {}) }
  call.mockImplementation(async (method: string, path: string) => {
    const hit = routes[`${method} ${path}`]
    if (hit instanceof Error) throw hit
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
  setup.forges.mockResolvedValue({ forges: { [fx.FORGE_ID]: o.forge } })
  setup.credentials.mockResolvedValue({ credentials: [fx.CREDENTIALS[0]] })
  setup.bindings.mockResolvedValue({ bindings: o.bindings })
  setup.check.mockResolvedValue({ roles: { tokens: [] }, problems: [], ok: true })
  api.crews.mockResolvedValue({ crews: o.crews ?? [] })
}
const gitlab = () => gateway([fx.VIEW2, { ...fx.VIEW2, repo: 'mobile-api', binding: 'northwind-mobile-api' }], {
  forge: fx.FORGE_OPERATOR_ONLY,
  bindings: [fx.binding('northwind-storefront', 'northwind/storefront'), fx.binding('northwind-mobile-api', 'northwind/mobile-api')],
  extra: { 'POST /accounts/plan': ax.planGroup() },
})
const github = () => gateway([gx.STATE_OPEN], {
  forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON],
  extra: { [`GET /accounts/github/pass?binding=${gx.BINDING}`]: gx.PASS_C1 },
})

function shell(repos: Ref[] | null | undefined) {
  const c = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return renderHook((r: typeof repos) => useAccountsLink(r), { initialProps: repos, wrapper: ({ children }: { children: ReactNode }) => <QueryClientProvider client={c}>{children}</QueryClientProvider> })
}
function block(ref: Ref) {
  ctx.active = { ...ref }
  const c = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={c}><RepoSetupBlock repoRef={ref} /></QueryClientProvider>)
}
const stored = () => Array.from({ length: localStorage.length }, (_, i) => localStorage.getItem(localStorage.key(i) ?? '')).join(' ')
const scrolled = vi.fn()

beforeEach(() => {
  for (const f of [call, ctx.switchRepo, api.crews, scrolled, ...Object.values(setup)]) f.mockReset()
  window.history.replaceState(null, '', '/apps/issue-radar-ee')
  resetAccountsLink()
  localStorage.clear()
  Element.prototype.scrollIntoView = function (this: Element) { scrolled(this.getAttribute('data-testid')) }
})

describe('GitLab: the link opens "Create the accounts for me" of one repository', () => {
  it('opens that repository\'s settings, and its block brings the accounts line into view', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?setup=accounts&repo=northwind/storefront&x=1')
    gitlab()
    const h = shell(undefined)
    // The workspace waits while the repositories are read.
    expect(h.result.current.pending).toBe(true)
    h.rerender([MOBILE, STOREFRONT])
    await waitFor(() => expect(h.result.current.pending).toBe(false))
    expect(h.result.current.said).toBeNull()
    // Taken out of the address; what else it held stays.
    expect(window.location.search).toBe('?x=1')
    expect(stored()).toContain('"mainView":"settings"')
    expect(stored()).toContain('"repo":"storefront"')
    // Another repository's block does not take it.
    const other = block(MOBILE)
    expect(await screen.findByTestId('ee-repo-line-role_accounts')).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-setup')).not.toHaveAttribute('data-linked')
    other.unmount()
    block(STOREFRONT)
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    expect(screen.getByTestId('ee-repo-setup')).toHaveAttribute('data-linked', 'accounts')
    expect(await within(line).findByRole('button', { name: 'Create the accounts for me' })).toBeInTheDocument()
    expect(scrolled).toHaveBeenCalledWith('ee-repo-line-role_accounts')
    expect(scrolled).toHaveBeenCalledTimes(1)
  })

  it('a block mounted again in the same page load is not sent there a second time', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?setup=accounts&repo=northwind/storefront')
    gitlab()
    const h = shell([STOREFRONT])
    await waitFor(() => expect(h.result.current.pending).toBe(false))
    block(STOREFRONT).unmount()
    block(STOREFRONT)
    await screen.findByTestId('ee-repo-line-role_accounts')
    expect(screen.getByTestId('ee-repo-setup')).not.toHaveAttribute('data-linked')
    localStorage.clear()
    const again = shell([STOREFRONT])
    expect(again.result.current).toMatchObject({ pending: false, said: null })
    expect(localStorage.length).toBe(0)
  })
})

describe('#517: the link to a repository\'s app account', () => {
  it('opens that repository\'s settings, and brings its "App account (automation)" row into view once', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?setup=app-account&repo=northwind/storefront')
    gitlab()
    const r = (role: 'merger' | 'triager' | 'automation') => ({
      role, ref: null, holding: 'none', automation: false, held: role === 'automation', account: undefined, shared_with: [],
      readable: false, switch: role === 'automation' ? null : false, on: false, why_off: null, can_create: true })
    routes['GET /bindings/northwind-storefront/roles'] = { id: 'northwind-storefront', project: 'northwind/storefront',
      rows: [r('merger'), r('triager'), r('automation')] }
    const h = shell([MOBILE, STOREFRONT])
    await waitFor(() => expect(h.result.current.pending).toBe(false))
    expect(h.result.current.said).toBeNull()
    expect(window.location.search).toBe('')
    expect(stored()).toContain('"repo":"storefront"')
    block(STOREFRONT)
    expect(await screen.findByTestId('ee-merge-triage-automation-row')).toBeInTheDocument()
    await waitFor(() => expect(scrolled).toHaveBeenCalledWith('ee-merge-triage-automation-row'))
    expect(scrolled).not.toHaveBeenCalledWith('ee-repo-line-role_accounts') // the accounts line is not the target
    expect(scrolled).toHaveBeenCalledTimes(1)
  })
})

describe('GitHub: the link opens the pass that creates the repository\'s GitHub Apps', () => {
  it('opens that repository\'s settings, with the pass and its one button; nothing is started by the link', async () => {
    window.history.replaceState(null, '', `/apps/issue-radar-ee?setup=accounts&repo=${gx.PROJECT}&host=github.com`)
    github()
    const open = vi.fn()
    vi.stubGlobal('open', open)
    const h = shell([gx.REF])
    await waitFor(() => expect(h.result.current.pending).toBe(false))
    expect(h.result.current.said).toBeNull()
    expect(window.location.search).toBe('')
    expect(stored()).toContain(`"repo":"${gx.REPO}"`)
    block(gx.REF)
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    expect(screen.getByTestId('ee-repo-setup')).toHaveAttribute('data-linked', 'accounts')
    expect(await within(line).findByTestId('ee-gh-start')).toBeInTheDocument()
    expect(within(line).getByTestId('ee-gh-what')).toBeInTheDocument()
    expect(scrolled).toHaveBeenCalledWith('ee-repo-line-role_accounts')
    // The start opens a tab for github.com, which a browser allows only in a click: the link does not press it.
    expect(open).not.toHaveBeenCalled()
    expect(call.mock.calls.filter((c) => c[0] === 'POST' && c[1] === '/accounts/github/pass')).toHaveLength(0)
    vi.unstubAllGlobals()
  })
})

describe('a link that opens nothing', () => {
  it.each([
    ['a repository not connected here', '?setup=accounts&repo=northwind/payments', [STOREFRONT], 'gone', 'northwind/payments is not connected here.'],
    ['two connected repositories on different hosts with that path', '?setup=accounts&repo=northwind/storefront', [STOREFRONT, { ...STOREFRONT, host: 'gitlab.other.example' }], 'many', 'Add host=<code host> to the link'],
    ['a list that could not be read', '?setup=accounts&repo=northwind/storefront', null, 'unread', 'could not be read'],
    ['no repository in the link', '?setup=accounts&repo=..%2F<b>', [STOREFRONT], 'gone', 'The link needs repo=<owner>/<name>.'],
  ] as const)('%s: the shell says so, and stores no view', async (_, search, repos, where, fix) => {
    window.history.replaceState(null, '', `/apps/issue-radar-ee${search}`)
    const h = shell(repos as Ref[] | null)
    await waitFor(() => expect(h.result.current.pending).toBe(false))
    expect(h.result.current.said?.where).toBe(where)
    const copy = ACCOUNTS_LINK.notOpened(h.result.current.said!.repo, where)
    expect(copy.fix).toContain(fix)
    expect(window.location.search).toBe('')
    expect(localStorage.length).toBe(0)
  })

  it('a page without the link waits for nothing and says nothing', () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?apps=failed')
    const h = shell(undefined)
    expect(h.result.current).toMatchObject({ pending: false, said: null })
    expect(window.location.search).toBe('?apps=failed')
  })
})

describe('reading the link', () => {
  it('takes a path with groups, matches it case-blind, and by host only when the link gives one', () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?setup=accounts&repo=/Platform/Team/Billing/&host=GitLab.Example.com')
    const link = readAccountsLink()!
    expect(link).toEqual({ repo: 'Platform/Team/Billing', host: 'gitlab.example.com', to: 'accounts' })
    const billing = { owner: 'platform/team', repo: 'billing', provider: 'gitlab' as const, host: fx.HOST }
    expect(reposOf(link, [billing, STOREFRONT])).toEqual([billing])
    expect(reposOf({ ...link, host: 'gitlab.com' }, [billing])).toEqual([])
    expect(reposOf({ repo: gx.PROJECT, host: 'github.com' }, [{ owner: gx.OWNER, repo: gx.REPO, provider: 'github' }])).toHaveLength(1)
  })

  it('#517: reads the link to a repository\'s app account, and takes it out of the address', () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?setup=app-account&repo=northwind/storefront')
    expect(readAccountsLink()).toEqual({ repo: 'northwind/storefront', host: null, to: 'app-account' })
    expect(window.location.search).toBe('')
  })
})

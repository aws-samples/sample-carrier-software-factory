/**
 * Issue Radar EE: the per-repository "what is left" block and the state marks in
 * the left rail, on fixtures of the route contract (`repoSetupFixtures.ts`).
 *
 *   - RepoStateMark  — dot / "N left" / warning icon; one request for every row.
 *   - RepoSetupBlock — titles and badges of mockup views 2, 8, 9, 10, 11, 12; every
 *                      line state; each line's one action; secrets cleared.
 *   - repoSetupApi   — the route paths and bodies.
 *   - Create for me  — accounts mockup views 01 to 05, 13, 14 on `accountsFixtures.ts`:
 *                      the plan, one create per row, each row's state, one failed
 *                      account, the paste fields behind their link, a crew's account.
 */
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { FactoryMergerPlan, RepoState } from '../apps/issue-radar-ee/ee/repoSetupApi'
import type { Forge } from '../apps/issue-radar-ee/ee/setupTypes'
import * as ax from './eeown-accountsFixtures'
import * as fx from './eeown-repoSetupFixtures'

/** Every call of the block's client module goes through `setupCall`. */
const call = vi.fn()
const setup = {
  check: vi.fn(), forges: vi.fn(), putForge: vi.fn(), credentials: vi.fn(), storeSecret: vi.fn(), putGithubApp: vi.fn(),
  verifyCredential: vi.fn(), bindings: vi.fn(), putBinding: vi.fn(), verifyBinding: vi.fn(),
}
const api = { crews: vi.fn() }
const ctx = { active: { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: fx.HOST }, switchRepo: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api, eeSetupApi: setup, setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))
/** #579: the chat the "Finish the upgrade" button opens, as the release notice's tests see it. */
const opened = vi.fn()
vi.mock('../apps/issue-radar-ee/ee/factoryStart', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/ee/factoryStart')>()
  return { ...real, openFactoryChat: async (_d: unknown, _n: unknown, title: string, message: () => Promise<string>) => { opened(title, await message()) } }
})
vi.mock('../apps/issue-radar-ee/ee/store', () => ({ useAppDispatch: () => vi.fn() }))
vi.mock('../apps/issue-radar-ee/ee/router', () => ({ useNavigate: () => vi.fn() }))
/** The crew editor as the block sees it: closed without a save, or closed by a save of crew Gamma. */
vi.mock('../apps/issue-radar-ee/components/CrewEditor', () => ({
  default: ({ onClose, onSaved, crew }: { onClose: () => void; onSaved?: (crew: { id: string; name: string }) => void; crew?: { id: string } | null }) => (
    <>
      <button data-testid="crew-editor" data-crew={crew?.id ?? ''} onClick={onClose}>editor</button>
      <button data-testid="crew-editor-save" onClick={() => { onSaved?.({ id: 'c_gamma', name: 'Gamma' }); onClose() }}>save</button>
    </>
  ),
}))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const RepoSetupBlock = (await import('../apps/issue-radar-ee/ee/RepoSetupBlock')).default
const { agoText, fixFor, parseApprovers, shownLines, whenText } = await import('../apps/issue-radar-ee/ee/RepoSetupBlock')
const { accountHint, connectErrorCopy, problemCopy } = await import('../apps/issue-radar-ee/ee/setupCopy')
const RepoStateMark = (await import('../apps/issue-radar-ee/ee/RepoStateMark')).default
const { REPOS_STATE_KEY, stateOf } = await import('../apps/issue-radar-ee/ee/repoSetupApi')
const { accountsApi } = await import('../apps/issue-radar-ee/ee/accountsApi')

const TOKEN = 'glpat-SECRETVALUE1234567890'
const MOBILE = { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab' as const, host: fx.HOST }
const refOf = (s: RepoState) => ({ owner: s.owner, repo: s.repo, provider: 'gitlab' as const, host: s.host })

let client: QueryClient
function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

/** What the gateway answers; `routes` keeps the latest answer per `METHOD path`. */
let routes: Record<string, unknown>
function gateway(repos: RepoState[], opts: {
  forge?: Forge; bindings?: unknown[]; crews?: { id: string; name: string }[]; credentials?: unknown[]
} = {}) {
  routes = { 'GET /repos/state': { repos } }
  call.mockImplementation(async (method: string, path: string, body?: unknown) => {
    let hit = routes[`${method} ${path}`]
    // An answer that depends on the request body (the accounts routes).
    if (typeof hit === 'function') hit = await (hit as (b: unknown) => unknown)(body)
    if (hit instanceof Error) throw hit
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
  setup.forges.mockResolvedValue({ forges: { [fx.FORGE_ID]: opts.forge ?? fx.FORGE } })
  setup.credentials.mockResolvedValue({ credentials: opts.credentials ?? fx.CREDENTIALS })
  setup.bindings.mockResolvedValue({
    bindings: opts.bindings ?? [
      fx.binding('northwind-storefront', 'northwind/storefront', { humans: ['maria.keller', 'tom.reyes'], crews: { c_alpha: 'gl-crew-alpha' } }),
      fx.binding('northwind-mobile-api', 'northwind/mobile-api'),
    ],
  })
  setup.check.mockResolvedValue({ roles: { tokens: [] }, problems: [], ok: true })
  api.crews.mockResolvedValue({ crews: opts.crews ?? [] })
}
const calls = (method: string, path: string) => call.mock.calls.filter((c) => c[0] === method && c[1] === path)
const lineOf = (key: string) => screen.getByTestId(`ee-repo-line-${key}`)

beforeEach(() => {
  for (const f of [call, ctx.switchRepo, api.crews, opened, ...Object.values(setup)]) f.mockReset()
  ctx.active = { ...MOBILE }
})

describe('RepoStateMark (left rail)', () => {
  it('shows a green dot, "N left" and a warning icon, from one request for every row', async () => {
    gateway([fx.STOREFRONT_WORKING, fx.VIEW9, fx.VIEW11])
    wrap(<>{[fx.STOREFRONT_WORKING, fx.VIEW9, fx.VIEW11].map((s) => <div key={s.repo} data-testid={s.repo}><RepoStateMark repoRef={refOf(s)} /></div>)}</>)
    const mark = async (name: string) => within(await screen.findByTestId(name)).findByTestId('ee-repo-mark')
    expect(await mark('storefront')).toHaveAttribute('data-status', 'working')
    expect(await mark('storefront')).toHaveAttribute('title', 'Working')
    expect(await mark('mobile-api')).toHaveTextContent('3 left')
    expect(await mark('mobile-api')).toHaveAttribute('title', 'Setup not finished')
    expect(await mark('billing')).toHaveAttribute('data-status', 'problem')
    expect(await mark('billing')).toHaveTextContent('Something is wrong')
    expect(calls('GET', '/repos/state')).toHaveLength(1)
  })

  it('reads the state again after a setup write and about every 30 seconds', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      gateway([fx.VIEW9])
      wrap(<RepoStateMark repoRef={MOBILE} />)
      await screen.findByTestId('ee-repo-mark')
      expect(calls('GET', '/repos/state')).toHaveLength(1)
      // What every setup write does (RoleAccount, the block's own mutations).
      await act(() => client.invalidateQueries({ queryKey: ['issue-radar-ee', 'setup'] }))
      await waitFor(() => expect(calls('GET', '/repos/state')).toHaveLength(2))
      await act(() => vi.advanceTimersByTimeAsync(29_000))
      expect(calls('GET', '/repos/state')).toHaveLength(2)
      await act(() => vi.advanceTimersByTimeAsync(2_000))
      await waitFor(() => expect(calls('GET', '/repos/state')).toHaveLength(3))
      expect(REPOS_STATE_KEY.slice(0, 2)).toEqual(['issue-radar-ee', 'setup'])
    } finally {
      vi.useRealTimers()
    }
  })

  it('keeps two repositories with one name on different hosts apart, and shows nothing for an unknown one', async () => {
    const other = { ...fx.VIEW11, owner: 'northwind', repo: 'mobile-api', host: 'gitlab.other.example' }
    gateway([fx.VIEW9, other])
    wrap(<><div data-testid="a"><RepoStateMark repoRef={MOBILE} /></div><div data-testid="b"><RepoStateMark repoRef={{ ...MOBILE, host: 'gitlab.other.example' }} /></div>
      <div data-testid="c"><RepoStateMark repoRef={{ ...MOBILE, repo: 'gone' }} /></div></>)
    expect(await within(screen.getByTestId('a')).findByTestId('ee-repo-mark')).toHaveAttribute('data-status', 'unfinished')
    expect(within(screen.getByTestId('b')).getByTestId('ee-repo-mark')).toHaveAttribute('data-status', 'problem')
    expect(within(screen.getByTestId('c')).queryByTestId('ee-repo-mark')).toBeNull()
    expect(stateOf([{ ...fx.VIEW9, host: '' }], { owner: 'northwind', repo: 'mobile-api' })).toBeTruthy()
  })

  it('shows no mark while the request is slow or after it failed', async () => {
    gateway([])
    routes['GET /repos/state'] = new SetupApiError(500, 'internal', 'boom')
    const failed = wrap(<RepoStateMark repoRef={MOBILE} />)
    await waitFor(() => expect(calls('GET', '/repos/state')).toHaveLength(1))
    expect(screen.queryByTestId('ee-repo-mark')).toBeNull()
    failed.unmount()
    call.mockImplementation(() => new Promise(() => undefined))
    wrap(<RepoStateMark repoRef={MOBILE} />)
    expect(screen.queryByTestId('ee-repo-mark')).toBeNull()
    // gitlab.com without a host, and names in another case, are the same repository.
    expect(stateOf([{ ...fx.VIEW9, host: 'gitlab.com', owner: 'Northwind' }], { owner: 'northwind', repo: 'Mobile-API', provider: 'gitlab' })).toBeTruthy()
    expect(stateOf([{ ...fx.VIEW9, host: 'gitlab.com' }], { owner: 'northwind', repo: 'mobile-api', provider: 'github' })).toBeUndefined()
  })
})

/** #586: the Crews and Accounts lines say "checking" until the crews and the bindings answered. */
const settle = () => waitFor(() => {
  expect(document.querySelector('[data-testid^="ee-repo-line-"]')).not.toBeNull()
  expect(document.querySelector('[data-state="checking"]')).toBeNull()
})

describe('RepoSetupBlock: the views of the mockup', () => {
  const ALL = ['account', 'role_accounts', 'crews', 'access_check', 'approvers', 'merging']
  const VIEWS: [string, RepoState, string, string, string, string[]][] = [
    ['2 first repository', fx.VIEW2, 'Finish setting up this repository', '1 of 6 done',
      'Issues are not picked up and nothing is merged until every line is done.', ALL],
    ['8 second repository', fx.VIEW8, 'Finish setting up this repository', '1 of 5 done',
      'Issues are not picked up and nothing is merged until every line is done.', ALL.slice(1)],
    ['9 partly done', fx.VIEW9, 'Finish setting up this repository', '2 of 5 done',
      'Issues are not picked up and nothing is merged until every line is done.', ALL.slice(1)],
    ['10 all set', fx.VIEW10, 'Set up and working', '5 of 5 done',
      'Crews pick up new issues. Merge requests are merged after a person approves.', ALL.slice(1)],
    ['11 something is wrong', fx.VIEW11, 'Something is wrong', '1 problem',
      'One line needs you. The rest keeps working.', ['role_accounts', 'account', 'crews', 'access_check', 'approvers', 'merging']],
    ['12 connected the old way', fx.VIEW12, 'This repository was connected without its accounts', '0 of 5 done',
      'Its issues and merge requests show up here, but no crew works on it and nothing is merged.', ALL.slice(1)],
  ]
  it.each(VIEWS)('view %s: title, badge, sentence and lines', async (_n, state, title, badge, text, keys) => {
    gateway([state], { bindings: [fx.binding(state.binding ?? 'x', `${state.owner}/${state.repo}`)] })
    wrap(<RepoSetupBlock repoRef={refOf(state)} />)
    await settle()
    expect(await screen.findByRole('heading', { name: title })).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent(badge)
    expect(screen.getByText(text)).toBeInTheDocument()
    expect(screen.getAllByTestId(/^ee-repo-line-/).map((li) => li.getAttribute('data-testid')!.replace('ee-repo-line-', ''))).toEqual(keys)
  })

  it('folds shared accounts into one line that counts as one, and keeps two lines for the first repository', async () => {
    gateway([fx.VIEW8])
    const second = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    expect(within(line).getByText('Accounts')).toBeInTheDocument()
    // On GitLab a new repository that reuses its accounts says there is nothing to create (accounts mockup, view 13).
    expect(await within(line).findByText('Reused from northwind/storefront: you, automation, triager, merger. Nothing to create.')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-repo-line-account')).toBeNull()
    await userEvent.click(within(line).getByRole('button', { name: 'Show' }))
    for (const r of ['operator', 'automation', 'triager', 'merger']) expect(await within(line).findByTestId(`ee-repo-card-${r}`)).toBeInTheDocument()
    second.unmount()
    // Not shared: the backend's two lines stay two.
    const alone = { ...fx.VIEW8, items: fx.VIEW8.items.map((i) => ({ ...i, shared_with: null })) }
    expect(shownLines(alone).map((i) => i.key).slice(0, 2)).toEqual(['account', 'role_accounts'])
    expect(shownLines(fx.VIEW12)[0]).toMatchObject({ key: 'role_accounts', state: 'todo', detail: 'Can be reused from northwind/storefront: you, automation, triager, merger.' })
    // Bound, shared, but a role account is missing: nothing is folded.
    const missing = { ...fx.VIEW8, items: fx.VIEW8.items.map((i) => (i.key === 'role_accounts' ? { ...i, state: 'todo' as const } : i)) }
    expect(shownLines(missing)).toHaveLength(6)
    // Your account comes from one repository, the role accounts from another (or none): two lines.
    const mixed = { ...fx.VIEW8, items: fx.VIEW8.items.map((i) => (i.key === 'role_accounts' ? { ...i, shared_with: null } : i)) }
    expect(shownLines(mixed)).toHaveLength(6)
    expect(shownLines({ ...mixed, items: mixed.items.map((i) => (i.key === 'role_accounts' ? { ...i, shared_with: 'platform/billing' } : i)) })).toHaveLength(6)
    // The first repository of a host shares with nobody earlier.
    expect(shownLines(fx.STOREFRONT_WORKING)).toHaveLength(6)
  })

  it('says "Connected a moment ago." only for the first minutes after the connect', async () => {
    const TEXT = 'Issues are not picked up and nothing is merged until every line is done.'
    gateway([{ ...fx.VIEW8, connected_at: new Date(Date.now() - 60_000).toISOString() }])
    const fresh = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByText(`Connected a moment ago. ${TEXT}`)).toBeInTheDocument()
    fresh.unmount()
    gateway([{ ...fx.VIEW8, connected_at: new Date(Date.now() - 6 * 60_000).toISOString() }])
    const later = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByText(TEXT)).toBeInTheDocument()
    later.unmount()
    gateway([{ ...fx.VIEW10, connected_at: new Date().toISOString() }])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await screen.findByText('Set up and working')
    expect(screen.queryByText(/Connected a moment ago/)).toBeNull()
  })

  it('names the last merge while merging is on, and says plain "On." without one', async () => {
    gateway([fx.VIEW10])
    const first = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByTestId('ee-repo-detail-merging')).toHaveTextContent(/^On\. Last merge: !12, 2 hours ago\.$/)
    first.unmount()
    gateway([{ ...fx.VIEW10, items: fx.VIEW10.items.map((i) => (i.key === 'merging' ? { ...i, last_merge: null } : i)) }])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByTestId('ee-repo-detail-merging')).toHaveTextContent(/^On\.$/)
    const now = new Date('2026-11-10T12:00:00Z')
    expect(agoText('2026-11-10T11:59:30Z', now)).toBe('a moment ago')
    expect(agoText('2026-11-10T11:15:00Z', now)).toBe('45 minutes ago')
    expect(agoText('2026-11-10T10:59:00Z', now)).toBe('1 hour ago')
    expect(agoText('2026-11-08T11:00:00Z', now)).toBe('2 days ago')
    expect(agoText('nonsense', now)).toBe('at an unknown time')
  })

  it('marks every line state: done, to do, waiting, warning, problem', async () => {
    gateway([{ ...fx.VIEW2, status: 'problem', items: [
      { key: 'account', state: 'done', detail: 'You act as maria.keller.' },
      { key: 'crews', state: 'todo', detail: 'None yet.' },
      { key: 'access_check', state: 'wait', detail: 'Runs when the accounts above are saved.' },
      { key: 'merging', state: 'warn', detail: 'Merging is on here but the merger is switched off on this gateway.' },
      { key: 'approvers', state: 'bad', detail: 'tom.reyes left the project' },
    ] }], { bindings: [fx.binding('northwind-storefront', 'northwind/storefront')] })
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW2)} />)
    await settle()
    await screen.findByTestId('ee-repo-setup')
    const lines = screen.getAllByTestId(/^ee-repo-line-/)
    // The problem comes first, the rest keeps its order.
    expect(lines.map((li) => [li.getAttribute('data-testid'), li.getAttribute('data-state')])).toEqual([
      ['ee-repo-line-approvers', 'bad'], ['ee-repo-line-account', 'done'], ['ee-repo-line-crews', 'todo'],
      ['ee-repo-line-access_check', 'wait'], ['ee-repo-line-merging', 'warn'],
    ])
    expect(lines.map((li) => li.querySelector('.sr-only')!.textContent)).toEqual(['Problem:', 'Done:', 'To do:', 'Waiting:', 'Warning:'])
    expect(within(lineOf('access_check')).getByText('waiting')).toBeInTheDocument()
    expect(within(lineOf('approvers')).getByText('tom.reyes left the project')).toBeInTheDocument()
    // A warning on merging claims neither on nor off, and offers the safe direction.
    expect(within(lineOf('merging')).getByTestId('ee-repo-merging-off')).toBeEnabled()
    expect(within(lineOf('merging')).queryByTestId('ee-repo-merging-on')).toBeNull()
  })

  it('view 11: the problem line first, with the merger token to replace and the raw reason', async () => {
    gateway([fx.VIEW11], { bindings: [fx.binding('platform-billing', 'platform/billing', { crews: { c_delta: 'gl-crew-delta' } })] })
    setup.check.mockResolvedValue({ roles: { tokens: [{ ref: 'gl-merger', forge: fx.FORGE_ID, used_by: [], state: 'expired', expires_at: '2026-11-09' }] }, problems: [], ok: false })
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW11)} />)
    await settle()
    const first = (await screen.findAllByTestId(/^ee-repo-line-/))[0]
    expect(first).toHaveAttribute('data-testid', 'ee-repo-line-role_accounts')
    expect(first).toHaveAttribute('data-state', 'bad')
    expect(within(first).getByText("The merger's access token expired on 2026-11-09.")).toBeInTheDocument()
    expect(await within(first).findByText('Approved merge requests in this repository are not merged until it is replaced.')).toBeInTheDocument()
    expect(within(first).getByLabelText('New merger token')).toHaveAttribute('type', 'password')
    expect(within(first).getByRole('button', { name: 'Replace the token' })).toBeInTheDocument()
    expect(within(first).queryByTestId('ee-repo-role-automation')).toBeNull()
    expect(within(first).getByText(/gl-merger on gitlab\.example\.com: expired on 2026-11-09 \(token_expired\)/)).toBeInTheDocument()
    // The accounts that work are one line that names them.
    const rest = screen.getByTestId('ee-repo-line-account')
    expect(within(rest).getByText('Accounts')).toBeInTheDocument()
    expect(within(rest).getByText('You, automation, triager.')).toBeInTheDocument()
    await userEvent.click(within(rest).getByRole('button', { name: 'Show' }))
    expect(await within(rest).findByTestId('ee-repo-card-triager')).toBeInTheDocument()
    expect(within(rest).queryByTestId('ee-repo-card-merger')).toBeNull()
    expect(screen.getByTestId('ee-repo-detail-merging')).toHaveTextContent('On. Last merge: !47, 2 days ago.')
  })

  it('finds the broken account from the sentence when no token expiry is known, and shows no row before that is read', async () => {
    gateway([fx.VIEW11], { bindings: [fx.binding('platform-billing', 'platform/billing')] })
    let answer: (v: unknown) => void = () => undefined
    setup.check.mockReturnValue(new Promise((r) => { answer = r }))
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW11)} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    await waitFor(() => expect(setup.check).toHaveBeenCalled())
    expect(within(line).queryByPlaceholderText('Paste the access token')).toBeNull()
    await act(async () => answer({ roles: { tokens: [] }, problems: [], ok: true }))
    expect(await within(line).findByTestId('ee-repo-role-merger')).toBeInTheDocument()
    expect(within(line).queryByTestId('ee-repo-role-triager')).toBeNull()
  })

  it('a broken crew token and a broken own token each get their replace row', async () => {
    const items = fx.VIEW10.items.map((i) => (i.key === 'crews' ? { ...i, state: 'bad' as const, detail: "Crew Gamma's access token was refused by gitlab.example.com.", code: 'credential_rejected' }
      : i.key === 'account' ? { ...i, state: 'bad' as const, detail: 'Your access token expired on 2026-11-09.', code: 'token_expired' } : i))
    gateway([{ ...fx.VIEW10, status: 'problem', left: 2, items }], {
      crews: [{ id: 'c_gamma', name: 'Gamma' }, { id: 'c_beta', name: 'Beta' }],
      bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api', { crews: { c_gamma: 'gl-crew-gamma', c_beta: 'gl-crew-beta' } })],
    })
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByText('The marked lines need you. The rest keeps working.')).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent('2 problems')
    const crews = within(lineOf('crews'))
    expect(await crews.findByLabelText('New token for crew Gamma')).toBeInTheDocument()
    expect(crews.queryByTestId('ee-repo-crew-c_beta')).toBeNull()
    expect(crews.getByText('This crew cannot work until it is replaced.')).toBeInTheDocument()
    const mine = within(lineOf('account'))
    expect(await mine.findByLabelText('Your new access token')).toBeInTheDocument()
    expect(mine.getByText('Your own actions in this repository fail until it is replaced.')).toBeInTheDocument()
  })

  it('keeps the last state, marked as possibly out of date, when a refresh fails', async () => {
    gateway([fx.VIEW10])
    wrap(<><RepoStateMark repoRef={MOBILE} /><RepoSetupBlock repoRef={MOBILE} /></>)
    await screen.findByText('Set up and working')
    expect(screen.queryByTestId('ee-repo-setup-stale')).toBeNull()
    routes['GET /repos/state'] = new SetupApiError(500, 'internal', 'boom')
    await act(() => client.invalidateQueries({ queryKey: REPOS_STATE_KEY }))
    expect(await screen.findByTestId('ee-repo-setup-stale')).toHaveTextContent('may be out of date')
    expect(screen.getByTestId('ee-repo-mark')).toHaveAttribute('title', 'Working (could not be refreshed)')
    expect(screen.getByTestId('ee-repo-mark').className).toMatch(/opacity-50/)
  })
})

describe('RepoSetupBlock: the factory in the repository', () => {
  const GITHUB = { owner: 'northwind', repo: 'mobile-api', provider: 'github' as const, host: 'github.com' }
  const CLAIMS = [/Set up and working/, /are merged after a person approves/, /a crew can never merge/]
  const show = (state: RepoState, ref: { owner: string; repo: string; provider: 'gitlab' | 'github'; host: string } = refOf(state), forge = fx.FORGE) => {
    gateway([state], { forge, bindings: [fx.binding(state.binding ?? 'x', `${state.owner}/${state.repo}`)] })
    return wrap(<RepoSetupBlock repoRef={ref} />)
  }

  it('a repository without the factory is not called set up, and says where the factory comes from', async () => {
    show(fx.NO_FACTORY)
    expect(await screen.findByRole('heading', { name: 'The factory is not installed in this repository' })).toBeInTheDocument()
    await settle()
    expect(screen.getByTestId('ee-repo-setup')).toHaveAttribute('data-status', 'unfinished')
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent('5 of 6 done')
    expect(screen.getByText('The factory is not installed in this repository on GitLab. The Carrier factory installer puts it there: '
      + 'see "Use it" in the installer\'s README.md.')).toBeInTheDocument()
    const line = lineOf('factory')
    expect(line).toHaveAttribute('data-state', 'todo')
    expect(within(line).getByText('The factory in this repository')).toBeInTheDocument()
    expect(within(line).getByText('factory.yml and factory/factory-merger.py were not on the default branch on GitLab when a step last read it.')).toBeInTheDocument()
    // The last line: the six lines a person works through keep their order.
    expect(screen.getAllByTestId(/^ee-repo-line-/).map((li) => li.getAttribute('data-testid')).at(-1)).toBe('ee-repo-line-factory')
    for (const claim of CLAIMS) expect(screen.queryByText(claim)).toBeNull()
    // No address that only opens inside one company, and no link at all.
    expect(within(screen.getByTestId('ee-repo-setup')).queryByRole('link')).toBeNull()
  })

  it('says it in the code host\'s words on GitHub, and names one missing file alone', async () => {
    const one = { ...fx.NO_FACTORY, host: 'github.com', items: fx.NO_FACTORY.items.map((i) => (i.key === 'factory' ? { ...i, missing: ['factory/factory-merger.py'] } : i)) }
    show(one, GITHUB, fx.GITHUB_FORGE)
    expect(await screen.findByText('The factory is not installed in this repository on GitHub. The Carrier factory installer puts it there: '
      + 'see "Use it" in the installer\'s README.md.')).toBeInTheDocument()
    expect(within(lineOf('factory')).getByText('factory/factory-merger.py was not on the default branch on GitHub when a step last read it.')).toBeInTheDocument()
    for (const claim of CLAIMS) expect(screen.queryByText(claim)).toBeNull()
  })

  it('does not say "a crew can never merge" where the accounts are still missing, and blocks nothing', async () => {
    gateway([fx.NO_FACTORY_FIRST], { forge: fx.FORGE_OPERATOR_ONLY, credentials: [fx.CREDENTIALS[0]], bindings: [fx.binding('northwind-storefront', 'northwind/storefront')] })
    wrap(<RepoSetupBlock repoRef={refOf(fx.NO_FACTORY_FIRST)} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    expect(within(line).getByText('Each works under its own account, so GitLab shows who did what.')).toBeInTheDocument()
    expect(screen.queryByText(/a crew can never merge/)).toBeNull()
    expect(screen.getByRole('heading', { name: 'The factory is not installed in this repository' })).toBeInTheDocument()
    // Adding a crew and the account fields stay usable.
    expect(await within(lineOf('crews')).findByTestId('ee-repo-add-crew')).toBeEnabled()
    for (const role of ['automation', 'triager', 'merger']) expect(await within(line).findByTestId(`ee-repo-role-${role}`)).toBeInTheDocument()
  })

  it('leaves the switches of a repository without the factory usable: merging can be turned off, the check run again', async () => {
    show(fx.NO_FACTORY)
    await screen.findByTestId('ee-repo-line-factory')
    expect(within(lineOf('merging')).getByTestId('ee-repo-merging-off')).toBeEnabled()
    expect(within(lineOf('access_check')).getByRole('button', { name: /Check again/ })).toBeEnabled()
  })

  it('with the factory in the repository says what it said before', async () => {
    show(fx.WITH_FACTORY)
    expect(await screen.findByRole('heading', { name: 'Set up and working' })).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent('6 of 6 done')
    expect(screen.getByText('Crews pick up new issues. Merge requests are merged after a person approves.')).toBeInTheDocument()
    expect(lineOf('factory')).toHaveAttribute('data-state', 'done')
    expect(within(lineOf('factory')).getByText('Installed, as a step last read the default branch.')).toBeInTheDocument()
  })

  it('a gateway that has not read the factory never calls the repository set up, and says why and what to do', async () => {
    // Seen live with the gateway's triager and merger both off: "Set up and working, 6 of 6 done".
    show(fx.NOT_READ_HERE)
    expect(await screen.findByRole('heading', { name: "This gateway has not read the repository's factory" })).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-setup')).toHaveAttribute('data-status', 'unfinished')
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent('5 of 6 done')
    expect(screen.getByText('No step of this repository runs on this gateway, so it is not known here whether the factory is installed on GitLab. '
      + 'The last line says what to do.')).toBeInTheDocument()
    const line = lineOf('factory')
    expect(line).toHaveAttribute('data-state', 'wait')
    // Why and what to do are the gateway's own words: it knows which row keeps the repository's steps from running.
    expect(within(line).getByText("Not read here: no step of this repository runs on this gateway, so it has not read the repository's factory. "
      + 'To read it here, give the merger an account of its own in its row (Merging and triage). If another gateway runs this repository\'s steps, look there.')).toBeInTheDocument()
    for (const claim of CLAIMS) expect(screen.queryByText(claim)).toBeNull()
    // Nothing is blocked.
    expect(within(lineOf('merging')).getByTestId('ee-repo-merging-off')).toBeEnabled()
    expect(within(lineOf('access_check')).getByRole('button', { name: /Check again/ })).toBeEnabled()
  })

  it('says so whatever the route calls the status, and does not offer a switch where the repository has no step', async () => {
    // A gateway of the build before this one sent `working` and `left: 0` with the unread line.
    const old = show({ ...fx.NOT_READ_HERE, status: 'working', left: 0 })
    expect(await screen.findByRole('heading', { name: "This gateway has not read the repository's factory" })).toBeInTheDocument()
    for (const claim of CLAIMS) expect(screen.queryByText(claim)).toBeNull()
    old.unmount()
    show(fx.NOT_READ_NO_STEPS)
    expect(await within(await screen.findByTestId('ee-repo-line-factory')).findByText(/It has no triager or merger step in this gateway's config\./)).toBeInTheDocument()
    expect(screen.queryByText(/ee-config gateway/)).toBeNull()
  })

  it('with other lines open it is "Finish setting up", and still without "a crew can never merge"', async () => {
    const first = { ...fx.VIEW2, left: 6, items: [...fx.VIEW2.items, fx.FACTORY_NOT_READ], factory: fx.NOT_READ_NO_STEPS.factory }
    gateway([first], { forge: fx.FORGE_OPERATOR_ONLY, credentials: [fx.CREDENTIALS[0]], bindings: [fx.binding('northwind-storefront', 'northwind/storefront')] })
    wrap(<RepoSetupBlock repoRef={refOf(first)} />)
    await settle()
    expect(await screen.findByRole('heading', { name: 'Finish setting up this repository' })).toBeInTheDocument()
    expect(within(await screen.findByTestId('ee-repo-line-role_accounts')).getByText('Each works under its own account, so GitLab shows who did what.')).toBeInTheDocument()
    for (const claim of CLAIMS) expect(screen.queryByText(claim)).toBeNull()
  })

  it('a file that is there and cannot be used is said in the gateway\'s words, not as "not installed"', async () => {
    const odd = { ...fx.NO_FACTORY, items: fx.NO_FACTORY.items.map((i) => (i.key === 'factory'
      ? { key: 'factory', state: 'todo' as const, code: 'factory_unreadable', unreadable: ['factory.yml'], detail: 'factory.yml on the default branch cannot be used: factory.yml must be a regular text file of at most 256 KB with a mapping at the top, the merger a regular file.' } : i)) }
    show(odd)
    expect(await within(await screen.findByTestId('ee-repo-line-factory')).findByText(/^factory\.yml on the default branch cannot be used:/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Finish setting up this repository' })).toBeInTheDocument()
    expect(screen.queryByText(/is not installed/)).toBeNull()
    expect(screen.queryByText(/Set up and working/)).toBeNull()
  })

  it('a factory merger that does not report is a warning line that says to update the factory', async () => {
    const old = { ...fx.WITH_FACTORY, status: 'unfinished' as const, left: 1,
      items: fx.WITH_FACTORY.items.map((i) => (i.key === 'factory' ? { key: 'factory', state: 'warn' as const, code: 'factory_merger_no_report', detail: 'The merger in this repository does not report; update the factory.' } : i)) }
    show(old)
    const line = await screen.findByTestId('ee-repo-line-factory')
    expect(line).toHaveAttribute('data-state', 'warn')
    expect(within(line).getByText('The merger in this repository does not report. Update the factory.')).toBeInTheDocument()
    expect(screen.queryByText(/Set up and working/)).toBeNull()
  })

  it('#579: a copy of the factory older than the gateway shows both releases and the button that finishes the upgrade', async () => {
    const copy = { copy: 'v0.2.8', gateway: 'v0.3.0', phrase: 'finish the upgrade on northwind/mobile-api',
      message: 'finish the upgrade on northwind/mobile-api' }
    const first = show({ ...fx.WITH_FACTORY, copy })
    const line = await screen.findByTestId('ee-repo-copy-behind')
    expect(within(line).getByText("This repository still has the factory's files of v0.2.8, and this gateway runs v0.3.0. "
      + 'Until they are upgraded, a design cannot keep the order of its steps and routes are refused; the button opens a chat '
      + 'that upgrades them in one merge request, apart from the set-up lines below.')).toBeInTheDocument()
    await userEvent.click(within(line).getByRole('button', { name: 'Finish the upgrade on northwind/mobile-api' }))
    await waitFor(() => expect(opened).toHaveBeenCalledWith('Finish the upgrade on northwind/mobile-api',
      'finish the upgrade on northwind/mobile-api'))
    first.unmount()
    // A copy whose record names no release, and a copy at the release: the second shows nothing.
    const second = show({ ...fx.WITH_FACTORY, copy: { ...copy, copy: null } })
    expect(await screen.findByText("This repository still has the factory's files of a release before tags were written, and "
      + 'this gateway runs v0.3.0. Until they are upgraded, a design cannot keep the order of its steps and routes are '
      + 'refused; the button opens a chat that upgrades them in one merge request, apart from the set-up lines below.')).toBeInTheDocument()
    second.unmount()
    show({ ...fx.WITH_FACTORY, copy: null })
    await screen.findByTestId('ee-repo-line-factory')
    expect(screen.queryByTestId('ee-repo-copy-behind')).toBeNull()
  })

  it('a factory that no step has read yet is a waiting line, and a problem elsewhere is still said first', async () => {
    const unread = { ...fx.WITH_FACTORY, status: 'unfinished' as const, left: 1,
      items: fx.WITH_FACTORY.items.map((i) => (i.key === 'factory' ? { key: 'factory', state: 'wait' as const, detail: 'Not read yet: no step of this repository has read its default branch on this gateway.', code: 'factory_unread' } : i)) }
    const first = show(unread)
    expect(await within(await screen.findByTestId('ee-repo-line-factory')).findByText('Not read yet. No step of this repository has read its default branch on this gateway.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: "This gateway has not read the repository's factory" })).toBeInTheDocument()
    expect(screen.getByText('A step of this repository runs on this gateway and has not read its default branch yet, so it is not known here whether '
      + 'the factory is installed on GitLab.')).toBeInTheDocument()
    for (const claim of CLAIMS) expect(screen.queryByText(claim)).toBeNull()
    first.unmount()
    show({ ...fx.VIEW11, items: [...fx.VIEW11.items, fx.FACTORY_MISSING] })
    expect(await screen.findByRole('heading', { name: 'Something is wrong' })).toBeInTheDocument()
    expect(lineOf('factory')).toHaveAttribute('data-state', 'todo')
  })
})

describe('RepoSetupBlock: "Switch to the factory\'s merger"', () => {
  const ROUTE = 'POST /bindings/northwind-mobile-api/factory-merger'
  const sent = () => calls('POST', '/bindings/northwind-mobile-api/factory-merger').map((c) => c[2])
  const show = () => {
    gateway([fx.USE_FACTORY], { bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api')] })
    return wrap(<RepoSetupBlock repoRef={refOf(fx.USE_FACTORY)} />)
  }

  it("the plan names the rights the merger's GitHub App lacks and where a person grants them", async () => {
    show()
    routes[ROUTE] = { ...fx.FACTORY_PLAN, summary: { ...fx.FACTORY_PLAN.summary, merger_rights: { login: 'acme-merger[bot]', missing: 'Pull requests: Read and write · Issues: Read and write · Actions: Read-only' } } }
    await userEvent.click(await screen.findByTestId('ee-factory-merger'))
    const plan = await screen.findByTestId('ee-factory-merger-plan')
    const said = within(plan).getByText(/The merger's GitHub App acme-merger\[bot\] had no Pull requests: Read and write · Issues: Read and write · Actions: Read-only at the last access check\./)
    expect(said.textContent).toContain('Grant them on GitHub: the App\'s settings, "Permissions & events", "Save changes"; then accept the new permissions on the App\'s installation')
    expect(said.textContent).toContain("This app cannot change an App's permissions.")
    expect(within(plan).getByTestId('ee-factory-merger-apply')).toBeEnabled()  // said, not blocked
  })

  it('the line offers the one action, and a press shows the plan and writes nothing', async () => {
    show()
    routes[ROUTE] = fx.FACTORY_PLAN
    const line = await screen.findByTestId('ee-repo-line-factory')
    expect(line).toHaveAttribute('data-state', 'todo')
    expect(screen.queryByText(/Set up and working/)).toBeNull()
    await userEvent.click(within(line).getByRole('button', { name: "Switch to the factory's merger" }))
    const plan = await within(line).findByTestId('ee-factory-merger-plan')
    expect(sent()).toEqual([{}])  // the plan only: no `apply`
    for (const sentence of [
      'This changes who decides what is merged in this repository. No account and no other repository is touched.',
      // security review B1: what the click moves, in words, with the names and tiers factory.yml holds
      'From now on factory.yml on the repository\'s default branch decides who approves and which tiers are merged with no approval. The list under "Who approves merges" on this page stops deciding. The program factory/factory-merger.py from the default branch runs on this computer with the merger\'s token.',
      'People whose approval counts, by factory.yml as a step last read it: maria.keller, tom.reyes.',
      'Merged with no approval of a person, by factory.yml: the tiers tier::1.',
      "Merged with no approval of a person at any tier, by the factory's rules: a merge request into a branch named feature/*, unless it touches a gated path. Only a person ships such a branch to the default branch.",
      "Besides those people, these accounts may set an issue's first tier, and so what falls into a tier that is merged with no approval: ee-crew-triage.",
      'Named on this page until now: maria.keller.',
      "The merger step: the built-in merger is replaced by the repository's own factory/factory-merger.py, run every minute as the merger's account.",
      'A triager crew, Triage: it takes the issues that have none of the tier labels (tier::1, tier::2, tier::3, tier::4) and reads its prompt from factory/triage-prompt.md on the default branch.',
      // #88: the crew also takes a tiered issue a person asked to triage again
      'It also takes an issue with a tier when a person put factory::for_triage on it to have it triaged again, and may take that label off.',
      'Labels crews may write: tier::1, tier::2, tier::3, tier::4, factory::for_triage added.',
      "Not compared: the accounts factory.yml names (triager, crews, people) with this repository's accounts. The factory's merger counts only the ones it names.",
    ]) expect(within(plan).getByText(sentence)).toBeInTheDocument()
    // the plan as `ee-config plan` prints it, as text
    expect(within(plan).getByTestId('ee-factory-merger-text').textContent).toBe(fx.FACTORY_PLAN.text)
    // Cancel: back to the button, nothing was sent beyond the plan
    await userEvent.click(within(plan).getByTestId('ee-factory-merger-cancel'))
    expect(within(line).getByRole('button', { name: "Switch to the factory's merger" })).toBeEnabled()
    expect(sent()).toEqual([{}])
  })

  it('"Change it" sends the digest of the plan that was shown, and the block is read again', async () => {
    show()
    routes[ROUTE] = (body: { apply?: boolean }) => {
      if (!body.apply) return fx.FACTORY_PLAN
      routes['GET /repos/state'] = { repos: [fx.WITH_FACTORY] }
      return { ...fx.FACTORY_PLAN, applied: true }
    }
    await userEvent.click(await screen.findByTestId('ee-factory-merger'))
    await userEvent.click(await screen.findByTestId('ee-factory-merger-apply'))
    await waitFor(() => expect(lineOf('factory')).toHaveAttribute('data-state', 'done'))
    expect(sent()).toEqual([{}, { apply: true, expected: fx.FACTORY_PLAN.digest }])
    expect(await screen.findByRole('heading', { name: 'Set up and working' })).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent('6 of 6 done')
    expect(screen.queryByTestId('ee-factory-merger')).toBeNull()
  })

  it('a change the check after it found a problem in stays on screen, with its plan, until it is closed', async () => {
    show()
    const partial = {
      ...fx.FACTORY_PLAN, applied: false,
      changes: [...fx.FACTORY_PLAN.changes, { op: 'error', kind: 'verify', id: 'northwind-mobile-api', error: 'role_too_privileged', detail: 'the triager can merge' }],
      text: fx.FACTORY_PLAN.text.replace('error=0 applied=false', 'error=1 applied=false'),
    }
    routes[ROUTE] = (body: { apply?: boolean }) => {
      if (!body.apply) return fx.FACTORY_PLAN
      routes['GET /repos/state'] = { repos: [fx.WITH_FACTORY] }  // the step was written
      return partial
    }
    await userEvent.click(await screen.findByTestId('ee-factory-merger'))
    await userEvent.click(await screen.findByTestId('ee-factory-merger-apply'))
    const plan = await screen.findByTestId('ee-factory-merger-plan')
    expect(within(plan).getByText('Not everything was changed, or a check after the change found a problem. The plan below says what was done and what was not.')).toBeInTheDocument()
    expect(within(plan).getByTestId('ee-factory-merger-text').textContent).toContain('error=1')
    // the block is read again (its poll), the line turns, and the result stays
    await act(() => client.invalidateQueries({ queryKey: ['issue-radar-ee', 'setup'] }))
    await waitFor(() => expect(lineOf('factory')).toHaveAttribute('data-state', 'done'))
    expect(screen.getByTestId('ee-factory-merger-plan')).toBeInTheDocument()
    await userEvent.click(within(plan).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByTestId('ee-factory-merger-plan')).toBeNull())
  })

  it('a plan that changed meanwhile is refused and can be read again; other notes are said', async () => {
    show()
    const noCrew = { ...fx.FACTORY_PLAN, summary: { ...fx.FACTORY_PLAN.summary, merger: { ...fx.FACTORY_PLAN.summary.merger, was: null }, triager: null, labels: [],
      notes: ['accounts_not_compared', 'no_triage_prompt', 'no_triager_account', 'triage_name_taken'] as FactoryMergerPlan['summary']['notes'] } }
    routes[ROUTE] = (body: { apply?: boolean }) => (body.apply
      ? new SetupApiError(409, 'plan_changed', 'what would change is no longer what was shown; read the plan again') : noCrew)
    await userEvent.click(await screen.findByTestId('ee-factory-merger'))
    const plan = await screen.findByTestId('ee-factory-merger-plan')
    expect(within(plan).getByText("The merger step: added. It runs the repository's own factory/factory-merger.py every minute as the merger's account.")).toBeInTheDocument()
    expect(within(plan).getByText('No triager crew is added: factory/triage-prompt.md was not on the default branch when a step last read it.')).toBeInTheDocument()
    expect(within(plan).getByText('Labels crews may write: unchanged, the tier labels are there already.')).toBeInTheDocument()
    expect(within(plan).getByText('No triager crew is added: this repository has no account for the triager. Add one on its Accounts line first.')).toBeInTheDocument()
    expect(within(plan).getByText('No triager crew is added: this repository already has a crew named Triage.')).toBeInTheDocument()
    await userEvent.click(within(plan).getByTestId('ee-factory-merger-apply'))
    expect(await screen.findByTestId('ee-setup-error')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-factory-merger-apply')).toBeNull()  // not sent twice with the old digest
    await userEvent.click(screen.getByRole('button', { name: 'Read the plan again' }))
    await waitFor(() => expect(sent()).toHaveLength(3))
    expect(sent()[2]).toEqual({})
  })

  it("the plan warns in red when factory.yml counts the approval of one of the app's own accounts, and says when nobody is named", async () => {
    show()
    routes[ROUTE] = { ...fx.FACTORY_PLAN, summary: { ...fx.FACTORY_PLAN.summary, notes: ['accounts_not_compared', 'own_accounts_unchecked'] as FactoryMergerPlan['summary']['notes'], decides: { humans: ['ee-crew-gamma'], automerge: [], triager: [], feature_branches: 'feature/*', page_humans: [], own_accounts: ['ee-crew-gamma'] } } }
    await userEvent.click(await screen.findByTestId('ee-factory-merger'))
    const plan = await screen.findByTestId('ee-factory-merger-plan')
    const own = within(plan).getByTestId('ee-factory-merger-own')
    expect(own).toHaveAttribute('role', 'alert')
    expect(own.className).toContain('text-danger-text')
    expect(own.textContent).toBe('factory.yml counts the approval of ee-crew-gamma, and that is an account of this app: a crew or the app itself could approve its own work. Take it out of humans in factory.yml before you change this.')
    expect(within(plan).getByText('factory.yml merges no tier without an approval.')).toBeInTheDocument()
    expect(within(plan).getByText("Nobody is named on this page, so the built-in merger merged nothing. The factory's merger merges what factory.yml allows from its first run.")).toBeInTheDocument()
    expect(within(plan).getByText('factory.yml names no triager account: only those people set a tier below the highest.')).toBeInTheDocument()
    expect(within(plan).getByText('Not every account of this repository has its user name on record here, so an account of this app among those people may not be recognised. Run the access check, then read the plan again.')).toBeInTheDocument()
    expect(within(plan).getByTestId('ee-factory-merger-apply')).toBeEnabled()  // warned, not blocked
    routes[ROUTE] = { ...fx.FACTORY_PLAN, summary: { ...fx.FACTORY_PLAN.summary, decides: { humans: [], automerge: [], triager: [], feature_branches: 'feature/*', page_humans: ['maria.keller'], own_accounts: [] } } }
    await userEvent.click(within(plan).getByTestId('ee-factory-merger-cancel'))
    await userEvent.click(await screen.findByTestId('ee-factory-merger'))
    expect(await screen.findByText('factory.yml names nobody whose approval counts, as a step last read it: what needs an approval is not merged.')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-factory-merger-own')).toBeNull()
  })

  it("after the change the approvers line says factory.yml decides, with its people, and cannot be edited", async () => {
    gateway([fx.WITH_FACTORY], { bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api')] })
    wrap(<RepoSetupBlock repoRef={refOf(fx.WITH_FACTORY)} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-approvers')
    expect(line).toHaveAttribute('data-state', 'done')
    expect(line.textContent).toContain('factory.yml on the default branch decides, not a list on this page. As a step last read it: maria.keller, tom.reyes. Merged with no approval: tier::1.')
    expect(within(line).queryByTestId('ee-repo-toggle-approvers')).toBeNull()
    expect(within(line).queryByTestId('ee-repo-approvers')).toBeNull()
  })

  it("a merger whose runs fail is not called working: the lines say why and what its App lacks", async () => {
    gateway([fx.MERGER_FAILS], { bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api')] })
    wrap(<RepoSetupBlock repoRef={refOf(fx.MERGER_FAILS)} />)
    await settle()
    const factory = await screen.findByTestId('ee-repo-line-factory')
    expect(factory).toHaveAttribute('data-state', 'warn')
    expect(factory.textContent).toContain('had no Pull requests: Read and write · Issues: Read and write · Actions: Read-only at the last access check')
    expect(factory.textContent).toContain("grant this on GitHub: the App's settings, Permissions and events, Save changes")
    const merging = screen.getByTestId('ee-repo-line-merging')
    expect(merging).toHaveAttribute('data-state', 'warn')
    expect(merging.textContent).toContain("On, but the merger's last run failed: HTTP 403 on PUT /repos/northwind/mobile-api/pulls/5/merge: Resource not accessible by integration")
    expect(screen.queryByText(/Set up and working/)).toBeNull()
    expect(screen.queryByTestId('ee-factory-merger')).toBeNull()  // the factory's merger is the step already
  })

  it('offers nothing where the factory\'s merger runs, where the factory is missing, and without a binding', async () => {
    const first = (() => { gateway([fx.WITH_FACTORY]); return wrap(<RepoSetupBlock repoRef={refOf(fx.WITH_FACTORY)} />) })()
    await screen.findByTestId('ee-repo-line-factory')
    expect(screen.queryByTestId('ee-factory-merger')).toBeNull()
    first.unmount()
    gateway([fx.NO_FACTORY])
    wrap(<RepoSetupBlock repoRef={refOf(fx.NO_FACTORY)} />)
    await settle()
    await screen.findByTestId('ee-repo-line-factory')
    expect(screen.queryByTestId('ee-factory-merger')).toBeNull()
  })
})

describe('RepoSetupBlock: accounts', () => {
  it('saves a role token through RoleAccount, then clears it and keeps it out of storage and the URL', async () => {
    gateway([fx.VIEW2], { forge: fx.FORGE_OPERATOR_ONLY, credentials: [fx.CREDENTIALS[0]], bindings: [fx.binding('northwind-storefront', 'northwind/storefront')] })
    setup.storeSecret.mockResolvedValue({ ref: 'x' })
    setup.putForge.mockResolvedValue({})
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW2)} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    expect(within(line).getByText('Accounts for automation, triager and merger')).toBeInTheDocument()
    expect(within(line).getByText('Each works under its own account, so GitLab shows who did what and a crew can never merge.')).toBeInTheDocument()
    for (const [role, level] of [['automation', 'Developer'], ['triager', 'Reporter'], ['merger', 'Maintainer']]) {
      expect(await within(line).findByTestId(`ee-repo-role-${role}`)).toHaveTextContent(`Group access token, role ${level}, scope api.`)
    }
    expect(within(line).getByText('Where do I create these tokens?')).toBeInTheDocument()
    const field = within(line).getByTestId('ee-repo-role-merger-token')
    expect(field).toHaveAttribute('type', 'password')
    await userEvent.type(field, TOKEN)
    await userEvent.click(within(line).getByTestId('ee-repo-role-merger-save'))
    // The merger's secret goes to the vault; the role is set on the code host.
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalledWith(`${fx.FORGE_ID}-merger`, TOKEN, 'IR_EE_GITLAB_EXAMPLE_COM_MERGER'))
    await waitFor(() => expect(setup.putForge).toHaveBeenCalledWith(fx.FORGE_ID, expect.objectContaining({ roles: { operator: 'gl-operator', merger: `${fx.FORGE_ID}-merger` } })))
    await waitFor(() => expect(within(line).getByTestId('ee-repo-role-merger-token')).toHaveValue(''))
    expect(document.body.innerHTML).not.toContain(TOKEN)
    expect(JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }) + window.location.href).not.toContain(TOKEN)
    expect(JSON.stringify(client.getMutationCache().getAll().map((m) => m.state))).not.toContain(TOKEN)
    expect(JSON.stringify(client.getQueryCache().getAll().map((q) => q.state.data))).not.toContain(TOKEN)
    // A setup write reads the state again.
    await waitFor(() => expect(calls('GET', '/repos/state').length).toBeGreaterThan(1))
  })

  it('clears the token when the gateway refuses it too', async () => {
    gateway([fx.VIEW2], { forge: fx.FORGE_OPERATOR_ONLY, credentials: [fx.CREDENTIALS[0]], bindings: [fx.binding('northwind-storefront', 'northwind/storefront')] })
    setup.storeSecret.mockRejectedValue(new SetupApiError(400, 'credential_rejected', 'refused'))
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW2)} />)
    await settle()
    const field = await screen.findByTestId('ee-repo-role-triager-token')
    await userEvent.type(field, TOKEN)
    await userEvent.click(screen.getByTestId('ee-repo-role-triager-save'))
    expect(await within(lineOf('role_accounts')).findByTestId('ee-setup-error')).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-role-triager-token')).toHaveValue('')
    expect(document.body.innerHTML).not.toContain(TOKEN)
  })

  it('on GitHub asks for the GitHub App (App ID, installation ID, key) on the same lines', async () => {
    const gh = { ...fx.VIEW2, host: 'github.com', owner: 'acme', repo: 'factorycrew', binding: 'acme-factorycrew' }
    gateway([gh], { forge: fx.GITHUB_FORGE, credentials: [], bindings: [fx.binding('acme-factorycrew', 'acme/factorycrew')] })
    setup.storeSecret.mockResolvedValue({})
    setup.putGithubApp.mockResolvedValue({})
    setup.putForge.mockResolvedValue({})
    wrap(<RepoSetupBlock repoRef={{ owner: 'acme', repo: 'factorycrew', provider: 'github' }} />)
    await settle()
    const row = await screen.findByTestId('ee-repo-role-automation')
    expect(within(row).queryByTestId('ee-repo-role-automation-token')).toBeNull()
    await userEvent.type(within(row).getByLabelText('Automation: App ID'), '12345')
    await userEvent.type(within(row).getByLabelText('Automation: installation ID'), '987654')
    const pem = '-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----\n'
    await userEvent.upload(within(row).getByLabelText('Automation: private key (.pem)'), new File([pem], 'app.pem'))
    expect(await within(row).findByText('app.pem read')).toBeInTheDocument()
    await userEvent.click(within(row).getByTestId('ee-repo-role-automation-save'))
    await waitFor(() => expect(setup.putGithubApp).toHaveBeenCalledWith(`${fx.FORGE_ID}-automation`, {
      kind: 'github-app', app_id: 12345, installation_id: 987654, private_key: `${fx.FORGE_ID}-automation-key`,
    }))
    expect(setup.storeSecret).toHaveBeenCalledWith(`${fx.FORGE_ID}-automation-key`, pem, undefined)
    expect(screen.getByText('Where do I create these Apps?')).toBeInTheDocument()
    await waitFor(() => expect(within(row).queryByText('app.pem read')).toBeNull())
    expect(document.body.innerHTML).not.toContain('BEGIN RSA PRIVATE KEY')
    expect(JSON.stringify(client.getMutationCache().getAll().map((m) => m.state))).not.toContain('BEGIN RSA')
    expect(accountHint('github', 'merger', 'acme/factorycrew')).toMatch(/GitHub App installed on this repository/)
  })

  it('opens the whole card when the default reference name is taken by another role', async () => {
    gateway([fx.VIEW2], {
      forge: fx.FORGE_OPERATOR_ONLY, bindings: [fx.binding('northwind-storefront', 'northwind/storefront')],
      credentials: [fx.CREDENTIALS[0], { ref: `${fx.FORGE_ID}-triager`, kind: 'file', status: 'ok', used_by: ['forge other: triager'] }],
    })
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW2)} />)
    await settle()
    await userEvent.type(await screen.findByTestId('ee-repo-role-triager-token'), TOKEN)
    await userEvent.click(screen.getByTestId('ee-repo-role-triager-save'))
    expect(await screen.findByTestId('ee-repo-role-triager-invalid')).toHaveTextContent('choose another name')
    expect(screen.getByTestId('ee-repo-role-triager-ref')).toBeInTheDocument()
    expect(setup.storeSecret).not.toHaveBeenCalled()
  })

  it('shows the accounts behind "Show" and your own behind "Change"', async () => {
    gateway([{ ...fx.VIEW8, items: fx.VIEW8.items.map((i) => ({ ...i, shared_with: null })) }])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-toggle-account'))
    expect(await within(lineOf('account')).findByTestId('ee-repo-card-operator')).toBeInTheDocument()
    await userEvent.click(screen.getByTestId('ee-repo-toggle-role_accounts'))
    const shown = within(lineOf('role_accounts'))
    expect(shown.getByTestId('ee-repo-card-merger')).toBeInTheDocument()
    expect(shown.queryByTestId('ee-repo-card-operator')).toBeNull()
  })
})

describe('RepoSetupBlock: crews', () => {
  it('#432: a crew\'s row has Verify, Change and Edit; Edit opens that crew in the editor; a role\'s row has no Edit', async () => {
    gateway([fx.VIEW10], {
      crews: [{ id: 'c_gamma', name: 'Gamma' }],
      bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api', { crews: { c_gamma: 'gl-crew-gamma' } })],
    })
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-toggle-crews'))
    const row = within(await within(lineOf('crews')).findByTestId('ee-repo-card-crew-c_gamma'))
    expect(row.getByTestId('ee-repo-card-crew-c_gamma-verify')).toHaveTextContent('Verify')
    expect(row.getByTestId('ee-repo-card-crew-c_gamma-change')).toBeInTheDocument()
    expect(row.getByTestId('ee-repo-card-crew-c_gamma-edit')).toHaveTextContent('Edit')
    await userEvent.click(screen.getByTestId('ee-repo-toggle-role_accounts'))
    const roles = within(lineOf('role_accounts'))
    expect(roles.getByTestId('ee-repo-card-merger')).toBeInTheDocument()
    expect(roles.queryByTestId('ee-repo-card-merger-edit')).toBeNull()
    expect(screen.queryByTestId('crew-editor')).toBeNull()
    await userEvent.click(row.getByTestId('ee-repo-card-crew-c_gamma-edit'))
    expect(screen.getByTestId('crew-editor')).toHaveAttribute('data-crew', 'c_gamma')
    const before = calls('GET', '/repos/state').length
    await userEvent.click(screen.getByTestId('crew-editor'))
    expect(screen.queryByTestId('crew-editor')).toBeNull()
    await waitFor(() => expect(calls('GET', '/repos/state').length).toBeGreaterThan(before))
    // "Add a crew" still opens the editor on no crew.
    await userEvent.click(screen.getByTestId('ee-repo-add-crew'))
    expect(screen.getByTestId('crew-editor')).toHaveAttribute('data-crew', '')
  })

  it('"Add a crew" opens the crew editor, in this repository, and reads the state again when it closes', async () => {
    gateway([fx.VIEW8])
    ctx.active = { ...MOBILE, repo: 'storefront' }
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-add-crew'))
    expect(ctx.switchRepo).toHaveBeenCalledWith(MOBILE)
    const before = calls('GET', '/repos/state').length
    await userEvent.click(screen.getByTestId('crew-editor'))
    expect(screen.queryByTestId('crew-editor')).toBeNull()
    await waitFor(() => expect(calls('GET', '/repos/state').length).toBeGreaterThan(before))
  })

  it('view 9: a crew without an account gets a token field and its token goes on the binding', async () => {
    gateway([fx.VIEW9], { crews: [{ id: 'c_gamma', name: 'Gamma' }] })
    routes['GET /bindings/northwind-mobile-api/verify'] = fx.VERIFY_PROBLEM
    setup.storeSecret.mockResolvedValue({})
    setup.putBinding.mockResolvedValue({})
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const row = await screen.findByTestId('ee-repo-crew-c_gamma')
    expect(row).toHaveTextContent('Crew Gamma')
    expect(row).toHaveTextContent('Project access token of northwind/mobile-api, role Developer')
    expect(screen.queryByTestId('ee-repo-add-crew')).toBeNull()
    await userEvent.type(within(row).getByTestId('ee-repo-crew-c_gamma-token'), TOKEN)
    await userEvent.click(within(row).getByTestId('ee-repo-crew-c_gamma-save'))
    await waitFor(() => expect(setup.putBinding).toHaveBeenCalledWith('northwind-mobile-api', expect.objectContaining({
      project: 'northwind/mobile-api', crews: { c_gamma: `${fx.FORGE_ID}-crew-gamma` },
    })))
    expect(setup.storeSecret).toHaveBeenCalledWith(`${fx.FORGE_ID}-crew-gamma`, TOKEN, undefined)
    await waitFor(() => expect(within(row).getByTestId('ee-repo-crew-c_gamma-token')).toHaveValue(''))
  })

  it('lists a repository with ten crews', async () => {
    const crews = Array.from({ length: 10 }, (_, i) => ({ id: `c_${i}`, name: `Crew number ${i}` }))
    gateway([fx.VIEW9], { crews })
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await waitFor(() => expect(within(lineOf('crews')).getAllByPlaceholderText('Paste the access token')).toHaveLength(10))
  })
})

describe('RepoSetupBlock: access check', () => {
  it('view 8: "Check access" runs the existing verify and reads the state again', async () => {
    gateway([fx.VIEW8])
    setup.verifyBinding.mockResolvedValue({ ok: true, problems: [], warnings: [], roles: [] })
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const button = await screen.findByTestId('ee-repo-verify')
    expect(button).toHaveTextContent('Check access')
    expect(screen.getByTestId('ee-repo-detail-access_check')).toHaveTextContent('Signs in as every account and checks what it may do in this repository.')
    expect(screen.getByTestId('ee-repo-detail-crews')).toHaveTextContent('A crew takes issues and opens merge requests. This repository has none yet.')
    expect(screen.getByTestId('ee-repo-detail-approvers')).toHaveTextContent('Nothing is merged until one of these people approves.')
    const before = calls('GET', '/repos/state').length
    await userEvent.click(button)
    expect(setup.verifyBinding).toHaveBeenCalledWith('northwind-mobile-api')
    await waitFor(() => expect(calls('GET', '/repos/state').length).toBeGreaterThan(before))
  })

  it('view 9: shows the stored problem with its fix, a link to the code host and when it was checked', async () => {
    gateway([fx.VIEW9], { crews: [{ id: 'c_gamma', name: 'Gamma' }] })
    routes['GET /bindings/northwind-mobile-api/verify'] = fx.VERIFY_PROBLEM
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const problem = await screen.findByTestId('ee-repo-verify-problem')
    expect(problem).toHaveAttribute('data-code', 'branch_unprotected')
    expect(problem).toHaveTextContent('The default branch is not protected: crews can push to it directly.')
    expect(problem).toHaveTextContent('Settings → Repository → Protected branches, merge: the merger only, push: no one.')
    expect(problem).not.toHaveTextContent('GitHub')
    expect(fixFor('GitLab: a. GitHub: b.', 'github')).toBe('b.')
    expect(fixFor('Same on both.', 'gitlab')).toBe('Same on both.')
    const link = within(problem).getByRole('link', { name: /Open branch settings on GitLab/ })
    expect(link).toHaveAttribute('href', `https://${fx.HOST}/northwind/mobile-api/-/settings/repository`)
    expect(link).toHaveAttribute('rel', 'noreferrer noopener')
    expect(screen.getByTestId('ee-repo-detail-access_check')).toHaveTextContent('Checked 4 accounts, 1 problem.')
    expect(screen.getByTestId('ee-repo-verify-when')).toHaveTextContent(`Checked ${whenText(fx.VERIFY_PROBLEM.at!)}.`)
    expect(screen.getByTestId('ee-repo-verify')).toHaveTextContent('Check again')
  })

  it('a failed check lists every problem with the role it is about; a check that never ran shows none', async () => {
    const bad = { ...fx.VIEW9, status: 'problem' as const, items: fx.VIEW9.items.map((i) => (i.key === 'access_check' ? { ...i, state: 'bad' as const, detail: 'Checked 5 accounts, 2 problems.', code: 'role_too_privileged' } : i)) }
    gateway([bad], { crews: [{ id: 'c_gamma', name: 'Gamma' }] })
    routes['GET /bindings/northwind-mobile-api/verify'] = { ...fx.VERIFY_PROBLEM, problems: [{ code: 'role_too_privileged', role: 'crew:c_gamma' }, { code: 'merger_cannot_merge', role: 'merger' }] }
    const first = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await waitFor(() => expect(screen.getAllByTestId('ee-repo-verify-problem')).toHaveLength(2))
    const [crew, merger] = screen.getAllByTestId('ee-repo-verify-problem')
    expect(crew).toHaveTextContent(/^crew Gamma: /)
    expect(within(crew).getByRole('link', { name: /Open members on GitLab/ })).toHaveAttribute('href', `https://${fx.HOST}/northwind/mobile-api/-/project_members`)
    expect(merger).toHaveTextContent(/^merger: The merger account cannot merge/)
    first.unmount()
    gateway([bad])
    routes['GET /bindings/northwind-mobile-api/verify'] = fx.VERIFY_NEVER
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await waitFor(() => expect(calls('GET', '/bindings/northwind-mobile-api/verify')).toHaveLength(1))
    expect(screen.queryByTestId('ee-repo-verify-problem')).toBeNull()
    expect(screen.queryByTestId('ee-repo-verify-when')).toBeNull()
  })

  it('view 10: says when the stored check passed', async () => {
    gateway([fx.VIEW10], { bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api', { crews: { c_gamma: 'gl-crew-gamma' }, humans: ['maria.keller'] })] })
    routes['GET /bindings/northwind-mobile-api/verify'] = fx.VERIFY_OK
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await waitFor(() => expect(screen.getByTestId('ee-repo-detail-access_check')).toHaveTextContent(`Passed ${whenText(fx.VERIFY_OK.at!)}.`))
    expect(screen.getByTestId('ee-repo-detail-access_check')).not.toHaveTextContent('T13:02')
  })

  it('reads the time from the line when no stored result came', async () => {
    gateway([fx.VIEW10])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByTestId('ee-repo-detail-access_check')).toHaveTextContent(`Passed ${whenText('2026-11-10T13:02:00+00:00')}.`)
    expect(whenText('2026-11-10T14:02:00', new Date('2026-11-10T18:00:00'))).toBe('today at 14:02')
    expect(whenText('2026-11-09T14:02:00', new Date('2026-11-10T01:00:00'))).toBe('yesterday at 14:02')
    expect(whenText('2026-11-01T14:02:00', new Date('2026-11-10T01:00:00'))).toMatch(/^on .*1.* at 14:02$/)
    expect(whenText('nonsense')).toBe('at an unknown time')
  })
})

describe('RepoSetupBlock: approvers and merging', () => {
  it('view 8: offers the other repository\'s approvers, and "Turn on" stays disabled with the reason until they exist', async () => {
    gateway([fx.VIEW8])
    routes['PUT /bindings/northwind-mobile-api/approvers'] = {}
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const on = await screen.findByTestId('ee-repo-merging-on')
    expect(on).toBeDisabled()
    expect(on).toHaveAttribute('title', 'Name who approves first.')
    expect(on).toHaveAccessibleDescription('Name who approves first.')
    expect(screen.getByTestId('ee-repo-detail-merging')).toHaveTextContent('Off. Approved merge requests stay open. Name who approves first.')
    await userEvent.click(await screen.findByRole('button', { name: 'Use the same as northwind/storefront' }))
    await waitFor(() => expect(call).toHaveBeenCalledWith('PUT', '/bindings/northwind-mobile-api/approvers', { humans: ['maria.keller', 'tom.reyes'] }))
    expect(calls('PUT', '/bindings/northwind-mobile-api/merger')).toHaveLength(0)
  })

  it('view 2: adds the reason to "Off" when the backend gave none, and offers no other repository when none has approvers', async () => {
    const bare = { ...fx.VIEW2, items: fx.VIEW2.items.map((i) => (i.key === 'merging' ? { key: 'merging', state: 'todo' as const, detail: '' } : i)) }
    gateway([bare], { bindings: [fx.binding('northwind-storefront', 'northwind/storefront')] })
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW2)} />)
    await settle()
    expect(await screen.findByTestId('ee-repo-detail-merging')).toHaveTextContent('Off. Approved merge requests stay open. Name who approves first.')
    expect(screen.queryByTestId('ee-repo-approvers-same')).toBeNull()
  })

  it('saves typed approvers and refuses what is not a user name', async () => {
    gateway([fx.VIEW8])
    routes['PUT /bindings/northwind-mobile-api/approvers'] = {}
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const field = await screen.findByTestId('ee-repo-approvers')
    await userEvent.click(screen.getByTestId('ee-repo-approvers-save'))
    expect(screen.getByTestId('ee-repo-approvers-invalid')).toHaveTextContent('Name at least one person. To stop merging, turn merging off.')
    await userEvent.type(field, 'maria.keller, <script>')
    await userEvent.click(screen.getByTestId('ee-repo-approvers-save'))
    expect(screen.getByTestId('ee-repo-approvers-invalid')).toHaveTextContent('is not a user name')
    expect(calls('PUT', '/bindings/northwind-mobile-api/approvers')).toHaveLength(0)
    await userEvent.clear(field)
    await userEvent.type(field, ' @maria.keller,tom.reyes  maria.keller')
    await userEvent.click(screen.getByTestId('ee-repo-approvers-save'))
    await waitFor(() => expect(call).toHaveBeenCalledWith('PUT', '/bindings/northwind-mobile-api/approvers', { humans: ['maria.keller', 'tom.reyes'] }))
    expect(parseApprovers('a b,c').humans).toEqual(['a', 'b', 'c'])
  })

  it('#708: "Turn on" where the factory is shows its plan, and turns merging on after the yes', async () => {
    gateway([fx.VIEW9], { bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api', { humans: ['maria.keller', 'tom.reyes'] })] })
    let step = 'builtin'
    routes['PUT /bindings/northwind-mobile-api/merger'] = () => (step === 'factory' ? { id: 'northwind-mobile-api', enabled: true }
      : { id: 'northwind-mobile-api', enabled: false, needs_yes: 'factory_merger' })
    routes['POST /bindings/northwind-mobile-api/factory-merger'] = (body: { apply?: boolean }) => {
      if (!body.apply) return fx.FACTORY_PLAN
      step = 'factory'
      return { ...fx.FACTORY_PLAN, applied: true }
    }
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-merging-on'))
    const plan = await within(lineOf('merging')).findByTestId('ee-factory-merger-plan')
    expect(screen.getByTestId('ee-repo-merging-on')).toBeDisabled()  // the yes is the one way on now
    expect(calls('PUT', '/bindings/northwind-mobile-api/merger').map((c) => c[2])).toEqual([{ enabled: true }])
    await userEvent.click(within(plan).getByTestId('ee-factory-merger-apply'))
    await waitFor(() => expect(calls('PUT', '/bindings/northwind-mobile-api/merger').map((c) => c[2])).toEqual([{ enabled: true }, { enabled: true }]))
    expect(calls('POST', '/bindings/northwind-mobile-api/factory-merger').map((c) => c[2])).toEqual([{}, { apply: true, expected: fx.FACTORY_PLAN.digest }])
  })

  it('view 9: "Turn on" works once approvers exist, and a refusal is shown with its fix', async () => {
    gateway([fx.VIEW9], { bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api', { humans: ['maria.keller', 'tom.reyes'] })] })
    routes['PUT /bindings/northwind-mobile-api/merger'] = new SetupApiError(409, 'merger_is_automation', "the merger uses automation's account, so nothing is merged")
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const on = await screen.findByTestId('ee-repo-merging-on')
    expect(on).toBeEnabled()
    expect(screen.getByTestId('ee-repo-detail-merging')).toHaveTextContent(/^Off\. Approved merge requests stay open\.$/)
    await userEvent.click(on)
    await waitFor(() => expect(call).toHaveBeenCalledWith('PUT', '/bindings/northwind-mobile-api/merger', { enabled: true }))
    expect(await within(lineOf('merging')).findByTestId('ee-setup-error')).toBeInTheDocument()
    expect(within(lineOf('merging')).getByTestId('ee-setup-error')).toHaveTextContent("The merger uses automation's account.")
    // Every refusal of the two settings has its sentence and fix.
    for (const code of ['merger_no_approvers', 'merger_no_credential', 'merger_is_automation', 'merger_is_owner', 'merger_unverified', 'merger_login_shared', 'approver_is_app_account', 'app_accounts_unreadable', 'app_extra_permissions']) {
      expect(problemCopy(code).title).not.toMatch(/^Problem: /)
    }
    // "Change" opens the approvers already saved.
    await userEvent.click(screen.getByTestId('ee-repo-toggle-approvers'))
    expect(screen.getByTestId('ee-repo-approvers')).toHaveValue('maria.keller, tom.reyes')
    // Removing the last person is not offered here: merging is stopped with its own switch.
    await userEvent.clear(screen.getByTestId('ee-repo-approvers'))
    await userEvent.click(screen.getByTestId('ee-repo-approvers-save'))
    expect(screen.getByTestId('ee-repo-approvers-invalid')).toHaveTextContent('Name at least one person. To stop merging, turn merging off.')
    expect(calls('PUT', '/bindings/northwind-mobile-api/approvers')).toHaveLength(0)
  })

  it('a rule file that excludes everyone named: the names stay editable and merging is not blocked by this page', async () => {
    const items = fx.VIEW9.items.map((i) => (i.key === 'approvers'
      ? { key: 'approvers', state: 'warn' as const, detail: "Nobody counts: the repository's merge rule file names none of maria.keller.", code: 'rule_file_excludes_all' } : i))
    gateway([{ ...fx.VIEW9, items }], { bindings: [
      fx.binding('northwind-storefront', 'northwind/storefront', { humans: ['tom.reyes'] }),
      fx.binding('northwind-mobile-api', 'northwind/mobile-api', { humans: ['maria.keller'] }),
    ] })
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByTestId('ee-repo-detail-approvers')).toHaveTextContent('Nobody counts')
    await waitFor(() => expect(screen.getByTestId('ee-repo-approvers')).toHaveValue('maria.keller'))
    expect(screen.queryByTestId('ee-repo-approvers-same')).toBeNull()
    expect(screen.getByTestId('ee-repo-merging-on')).toBeEnabled()
  })

  it('people named only in the rule file: "Change" opens an empty list to limit who counts', async () => {
    const items = fx.VIEW10.items.map((i) => (i.key === 'approvers'
      ? { key: 'approvers', state: 'done' as const, detail: "lead (named in the repository's merge rule file; name people here to limit who counts).", code: 'rule_file_approvers' } : i))
    gateway([{ ...fx.VIEW10, items }])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    expect(await screen.findByTestId('ee-repo-detail-approvers')).toHaveTextContent('lead (named in the repository')
    await userEvent.click(screen.getByTestId('ee-repo-toggle-approvers'))
    expect(screen.getByTestId('ee-repo-approvers')).toHaveValue('')
  })

  it('view 10: "Turn off" switches merging off', async () => {
    gateway([fx.VIEW10])
    routes['PUT /bindings/northwind-mobile-api/merger'] = {}
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-merging-off'))
    await waitFor(() => expect(call).toHaveBeenCalledWith('PUT', '/bindings/northwind-mobile-api/merger', { enabled: false }))
    expect(screen.queryByTestId('ee-repo-merging-on')).toBeNull()
  })

  it('says issues are not picked up only when no crew can start (#56)', async () => {
    const open = (canStart: number) => ({
      ...fx.VIEW9,
      items: fx.VIEW9.items.map((i) => (i.key === 'crews'
        ? { ...i, state: 'todo' as const, code: 'crew_no_account', detail: 'Crew Beta is added but has no account of its own, so it cannot start.', can_start: canStart }
        : i.key === 'merging' ? { ...i, state: 'done' as const, detail: 'On.' } : i)),
    })
    gateway([open(1)])
    const { unmount } = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await screen.findByText('Setup is not finished: see the open lines below.')
    expect(screen.queryByText(/Issues are not picked up/)).toBeNull()
    unmount()
    gateway([open(0)])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await screen.findByText('Issues are not picked up until every line is done.')
  })

  it('never says nothing is merged while merging is on, nor that it merges while it is off', async () => {
    const on = { ...fx.VIEW9, items: fx.VIEW9.items.map((i) => (i.key === 'merging' ? { ...i, state: 'done' as const, detail: 'On.' } : i)) }
    gateway([on])
    const { unmount } = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await screen.findByText('Issues are not picked up until every line is done.')
    expect(screen.queryByText(/nothing is merged/i)).toBeNull()
    unmount()
    const off = { ...fx.VIEW10, items: fx.VIEW10.items.map((i) => (i.key === 'merging' ? { ...i, state: 'todo' as const, detail: 'Off.' } : i)) }
    gateway([off])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await screen.findByText('Crews pick up new issues.')
    expect(screen.queryByText(/are merged after a person approves/)).toBeNull()
  })

  it('a problem or a wait on merging: no claim of on or off beyond the line, the reason on a disabled "Turn on"', async () => {
    const withMerging = (state: 'bad' | 'wait', detail: string) => ({ ...fx.VIEW10, status: 'problem' as const, items: fx.VIEW10.items.map((i) => (i.key === 'merging' ? { key: 'merging', state, detail, code: 'merger_no_credential' } : i)) })
    gateway([withMerging('bad', 'On, but nothing is merged: the merger has no account of its own on this gateway.')])
    routes['PUT /bindings/northwind-mobile-api/merger'] = {}
    const first = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-merging')
    expect(within(line).getByText('On, but nothing is merged: the merger has no account of its own on this gateway.')).toBeInTheDocument()
    expect(within(line).queryByTestId('ee-repo-merging-on')).toBeNull()
    await userEvent.click(within(line).getByTestId('ee-repo-merging-off'))
    await waitFor(() => expect(call).toHaveBeenCalledWith('PUT', '/bindings/northwind-mobile-api/merger', { enabled: false }))
    first.unmount()
    gateway([{ ...withMerging('wait', ''), status: 'unfinished' }])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const on = await screen.findByTestId('ee-repo-merging-on')
    expect(on).toBeDisabled()
    expect(on).toHaveAccessibleDescription('Finish the lines above first.')
  })

  it('wraps a very long approver list', async () => {
    const people = Array.from({ length: 60 }, (_, i) => `person.number.${i}`).join(', ')
    gateway([{ ...fx.VIEW10, items: fx.VIEW10.items.map((i) => (i.key === 'approvers' ? { ...i, detail: people } : i)) }])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const detail = await screen.findByTestId('ee-repo-detail-approvers')
    expect(detail).toHaveTextContent('person.number.59')
    expect(detail.parentElement!.className).toMatch(/min-w-0/)
    expect(detail.parentElement!.className).toMatch(/break-words/)
  })
})

describe('RepoSetupBlock: create the accounts for me (GitLab)', () => {
  const STOREFRONT = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: fx.HOST }
  const BINDINGS = [fx.binding('northwind-storefront', 'northwind/storefront')]
  type Body = { binding: string; role?: string; crew?: string }
  /** The first repository right after connect, with what the plan route answers. */
  function first(plan: unknown, state: RepoState = fx.VIEW2) {
    gateway([state], { forge: fx.FORGE_OPERATOR_ONLY, bindings: BINDINGS, credentials: [fx.CREDENTIALS[0]] })
    routes['POST /accounts/plan'] = plan
    ctx.active = { ...STOREFRONT }
    wrap(<RepoSetupBlock repoRef={STOREFRONT} />)
  }
  const bodies = (path: string) => calls('POST', path).map((c) => c[2] as Body)
  const row = (key: string) => screen.getByTestId(`ee-create-row-${key}`)
  const error = (status: number, code: string, message: string, extra = {}) => new SetupApiError(status, code, message, extra)
  const made = (b: Body, expires?: string) => ax.created(ax.ROLE_ACCOUNTS.find((a) => a.role === b.role)!, expires)

  it('view 01: lists what will be created, one sentence, one primary button; the paste fields wait behind their link', async () => {
    first(ax.planGroup())
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    const button = await within(line).findByRole('button', { name: 'Create the accounts for me' })
    expect(button.className).toContain('bg-accent')
    expect(within(line).getByText('Accounts for automation, triager and merger')).toBeInTheDocument()
    expect(row('automation')).toHaveTextContent('Automationee-automationDeveloper, scope api')
    expect(row('triager')).toHaveTextContent('Triageree-triagerReporter, scope api')
    expect(row('merger')).toHaveTextContent('Mergeree-mergerMaintainer, scope api')
    for (const r of ['automation', 'triager', 'merger']) expect(row(r)).toHaveAttribute('data-state', 'todo')
    expect(screen.getByTestId('ee-create-sentence')).toHaveTextContent("Three group access tokens in the group northwind, made with your account (maria.keller, Owner). They work for every repository of that group and expire on Nov 11, 2027. Each token goes from GitLab straight into this machine's storage and is never shown.")
    // The paste fields are still there, closed.
    const paste = screen.getByTestId('ee-create-paste')
    expect(paste).not.toHaveAttribute('open')
    expect(within(paste).getByText('I already have tokens: paste them instead')).toBeInTheDocument()
    for (const r of ['automation', 'triager', 'merger']) expect(within(paste).getByTestId(`ee-repo-role-${r}`)).toBeInTheDocument()
    expect(within(paste).getByText('Where do I create these tokens?')).toBeInTheDocument()
    // One primary action on the page, and the crew's account comes with the crew.
    expect(screen.getByTestId('ee-repo-add-crew').className).not.toContain('bg-accent')
    expect(lineOf('crews')).toHaveTextContent('This repository has none yet. Its account is created with it.')
    // The plan names the repository and nothing else; nothing is created by looking.
    expect(bodies('/accounts/plan')).toEqual([{ binding: 'northwind-storefront' }])
    expect(calls('POST', '/accounts/create')).toHaveLength(0)
  })

  it('#568: on an added gateway every role has its row and "Create" plans all three accounts', async () => {
    const LINE = 'No account yet for: automation, triager, merger.'
    const added: RepoState = {
      ...fx.VIEW2,
      items: fx.VIEW2.items.map((i) => (i.key === 'role_accounts' ? { ...i, detail: LINE } : i)),
    }
    first(ax.planGroup(), added)
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    for (const role of ['automation', 'triager', 'merger']) {
      expect(await within(line).findByTestId(`ee-create-row-${role}`)).toHaveAttribute('data-state', 'todo')
    }
    expect(line).not.toHaveTextContent('another gateway')
    expect(screen.getByRole('button', { name: 'Create the accounts for me' })).toBeEnabled()
  })

  it('under view 02: a Maintainer of the project gets project tokens for this repository only', async () => {
    first(ax.PLAN_PROJECT)
    expect(await screen.findByTestId('ee-create-sentence')).toHaveTextContent('Three project access tokens in northwind/storefront, made with your account (maria.keller, Maintainer). They work for this repository only and expire on Nov 11, 2027.')
    expect(screen.getByRole('button', { name: 'Create the accounts for me' })).toBeEnabled()
  })

  it.each([
    ['not_maintainer', ax.PLAN_DEVELOPER, 'Your account maria.keller is a Developer in northwind/storefront, and GitLab lets only a Maintainer or an Owner create access tokens. Ask one of them to create the three tokens, then paste them below.'],
    ['plan_has_no_tokens', ax.planCannot('plan_has_no_tokens'), 'The group northwind is on the GitLab.com Free plan, which has no group or project access tokens. Use a separate GitLab user for each account and paste its token below.'],
    ['tokens_disabled', ax.planCannot('tokens_disabled'), 'The group northwind does not allow new access tokens (a setting of its Owner). Ask the Owner to allow them or to create the three tokens, then paste them below.'],
    ['operator_not_a_person', ax.planCannot('operator_not_a_person'), 'You connected with an access token of a bot, not with your own account. GitLab does not let one access token create another. Replace it with your personal access token under "Your account", or paste the three tokens below.'],
    ['token_scope', ax.planCannot('token_scope'), 'Your access token may not create access tokens: it does not have the api scope. Create the three tokens on GitLab yourself, then paste them below.'],
    ['unknown', ax.planCannot('unknown'), 'Issue Radar could not find out whether your account may create access tokens in northwind/storefront. Create the three tokens on GitLab yourself, then paste them below.'],
  ])('view 02, %s: the paste fields of today under one box that says why', async (reason, plan, text) => {
    first(plan)
    const box = await screen.findByTestId('ee-create-cannot')
    expect(box).toHaveAttribute('data-reason', reason)
    expect(box).toHaveTextContent(`These accounts cannot be created for you here.${text}`)
    const line = lineOf('role_accounts')
    for (const r of ['automation', 'triager', 'merger']) expect(within(line).getByTestId(`ee-repo-role-${r}-token`)).toBeVisible()
    expect(within(line).getByText('Group access token, role Maintainer, scope api.')).toBeInTheDocument()
    expect(within(line).getByText('Where do I create these tokens?')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create the accounts for me' })).toBeNull()
    expect(screen.queryByTestId('ee-create-rows')).toBeNull()
    // The crew's account is not promised where it cannot be created.
    expect(lineOf('crews')).not.toHaveTextContent('Its account is created with it.')
  })

  it("keeps today's fields, without a box, on a gateway that has no plan route", async () => {
    first(undefined)
    expect(await screen.findByTestId('ee-repo-role-automation-token')).toBeVisible()
    expect(screen.queryByTestId('ee-create-cannot')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Create the accounts for me' })).toBeNull()
  })

  it('never plans on GitHub: the App fields stay as they are', async () => {
    gateway([fx.VIEW2], { forge: fx.GITHUB_FORGE, bindings: BINDINGS, credentials: [] })
    routes['POST /accounts/plan'] = ax.planGroup()
    wrap(<RepoSetupBlock repoRef={STOREFRONT} />)
    await settle()
    expect(await screen.findByTestId('ee-repo-role-automation-app-id')).toBeVisible()
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
    // As before this change: "Add a crew" is the primary button there.
    expect(screen.getByTestId('ee-repo-add-crew').className).toContain('bg-accent')
    expect(lineOf('crews')).not.toHaveTextContent('Its account is created with it.')
  })

  it('GitHub, accounts reused: the line reads as before', async () => {
    gateway([fx.STOREFRONT_WORKING, fx.VIEW8], { forge: fx.GITHUB_FORGE })
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    await screen.findByTestId('ee-repo-add-crew')
    expect(within(line).getByText('Reused from northwind/storefront: you, automation, triager, merger.')).toBeInTheDocument()
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
  })

  it('views 03 and 04: one create per row, each row with its state, then the line reads the state again', async () => {
    first(ax.planGroup())
    let release!: () => void
    const held = new Promise<void>((r) => { release = r })
    routes['POST /accounts/create'] = async (b: Body) => {
      if (b.role === 'triager') await held
      return made(b)
    }
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    const line = lineOf('role_accounts')
    expect(await within(line).findByText('Creating the accounts: 1 of 3')).toBeInTheDocument()
    expect(within(line).getByText('Stay on this page. This takes a few seconds.')).toBeInTheDocument()
    expect(row('automation')).toHaveAttribute('data-state', 'done')
    expect(row('automation')).toHaveTextContent('created and stored')
    expect(row('triager')).toHaveAttribute('data-state', 'creating')
    expect(row('triager')).toHaveTextContent('creating…')
    expect(row('merger')).toHaveAttribute('data-state', 'next')
    expect(row('merger')).toHaveTextContent('next')
    const busy = screen.getByTestId('ee-repo-create-accounts')
    expect(busy).toBeDisabled()
    expect(busy).toHaveTextContent('Creating…')
    // The paste link and the sentence are away while it runs.
    expect(screen.queryByTestId('ee-create-paste')).toBeNull()
    expect(screen.queryByTestId('ee-create-sentence')).toBeNull()
    const before = calls('GET', '/repos/state').length
    // The gateway now says the accounts exist.
    routes['POST /accounts/plan'] = ax.planGroup(['automation', 'triager', 'merger'])
    routes['GET /repos/state'] = { repos: [ax.viewCreated(new Date(new Date().setHours(14, 2, 0, 0)).toISOString())] }
    await act(async () => { release() })
    expect(await within(lineOf('role_accounts')).findByText('Created today at 14:02 and stored on this machine: ee-automation, ee-triager, ee-merger. They expire on Nov 11, 2027.')).toBeInTheDocument()
    // One request per account, in order; each names the repository and the role, nothing else.
    expect(bodies('/accounts/create')).toEqual([
      { binding: 'northwind-storefront', role: 'automation' }, { binding: 'northwind-storefront', role: 'triager' }, { binding: 'northwind-storefront', role: 'merger' },
    ])
    expect(calls('GET', '/repos/state').length).toBeGreaterThan(before)
    // View 04: folded like every done line, the badge moves on, and the crew is the next primary action.
    expect(lineOf('role_accounts')).toHaveAttribute('data-state', 'done')
    expect(within(lineOf('role_accounts')).getByRole('button', { name: 'Show' })).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent('2 of 6 done')
    expect(screen.queryByTestId('ee-create-rows')).toBeNull()
    await waitFor(() => expect(screen.getByTestId('ee-repo-add-crew').className).toContain('bg-accent'))
    expect(lineOf('crews')).toHaveTextContent('Its account is created with it.')
  })

  it('a second click while the accounts are created starts nothing', async () => {
    first(ax.planGroup())
    let release!: () => void
    const held = new Promise<void>((r) => { release = r })
    routes['POST /accounts/create'] = async (b: Body) => { await held; return made(b) }
    const button = await screen.findByRole('button', { name: 'Create the accounts for me' })
    // Two clicks in one tick: the button is not disabled yet for the second.
    await act(async () => { button.click(); button.click() })
    await waitFor(() => expect(screen.getByTestId('ee-repo-create-accounts')).toBeDisabled())
    expect(bodies('/accounts/create')).toHaveLength(1)
    // The run goes on with the next account, once: the writes of this page share one queue.
    await act(async () => { release() })
    await waitFor(() => expect(bodies('/accounts/create')).toHaveLength(3))
  })

  it('view 05: one account fails; the done ones stay, the failed one says why and has its own button and the paste way', async () => {
    first(ax.planGroup())
    let fail = true
    routes['POST /accounts/create'] = (b: Body) => {
      if (b.role === 'merger' && fail) {
        // By the time the run ends the gateway knows the two that exist, and has set them on the code host.
        routes['POST /accounts/plan'] = ax.planGroup(['automation', 'triager'])
        setup.forges.mockResolvedValue({ forges: { [fx.FORGE_ID]: { ...fx.FORGE_OPERATOR_ONLY, roles: { operator: 'gl-operator', automation: 'gl-automation', triager: 'gl-triager' } } } })
        return error(ax.MERGER_TIMEOUT.status, ax.MERGER_TIMEOUT.error, ax.MERGER_TIMEOUT.message, { made: ax.MERGER_TIMEOUT.made })
      }
      if (b.role === 'merger') routes['POST /accounts/plan'] = ax.planGroup(['automation', 'triager', 'merger'])
      return made(b)
    }
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    const line = lineOf('role_accounts')
    expect(await within(line).findByText('Two of three accounts are created')).toBeInTheDocument()
    expect(within(line).getByText('The merger is missing. Nothing is merged without it.')).toBeInTheDocument()
    expect(row('automation')).toHaveTextContent('created and stored')
    expect(row('triager')).toHaveTextContent('created and stored')
    expect(row('merger')).toHaveAttribute('data-state', 'failed')
    expect(row('merger')).toHaveTextContent('not created')
    const box = within(line).getByTestId('ee-create-failure')
    expect(box).toHaveAttribute('role', 'alert')
    // The gateway says it is known that nothing was made (`made: "no"`): the mockup's sentence.
    expect(box).toHaveTextContent("GitLab did not answer while the merger's account was being created.")
    expect(box).toHaveTextContent('GitLab made no merger token this time, so nothing was left half-made. Try again in a moment.')
    expect(box).toHaveTextContent('cannot reach gitlab.example.com (TimeoutError) (forge_error)')
    // The paste way, for the missing account only.
    const paste = screen.getByTestId('ee-create-paste')
    expect(within(paste).getByText('Paste a merger token instead')).toBeInTheDocument()
    expect(within(paste).getByTestId('ee-repo-role-merger')).toBeInTheDocument()
    expect(within(paste).queryByTestId('ee-repo-role-automation')).toBeNull()
    expect(screen.queryByTestId('ee-create-sentence')).toBeNull()
    // Its own button creates that account only; the rows then follow what the gateway says exists.
    fail = false
    call.mockClear()
    await userEvent.click(within(line).getByRole('button', { name: 'Create the merger account' }))
    await waitFor(() => expect(bodies('/accounts/create')).toEqual([{ binding: 'northwind-storefront', role: 'merger' }]))
    await waitFor(() => expect(screen.queryByTestId('ee-create-failure')).toBeNull())
    await waitFor(() => expect(row('merger')).toHaveAttribute('data-state', 'done'))
  })

  it('view 05: the paste way works after a failure, through the same form as before', async () => {
    first(ax.planGroup(['automation', 'triager']))
    routes['POST /accounts/create'] = error(502, 'forge_error', 'timeout')
    setup.storeSecret.mockResolvedValue({ ref: 'x' })
    setup.putForge.mockResolvedValue({})
    await userEvent.click(await screen.findByRole('button', { name: 'Create the merger account' }))
    await screen.findByTestId('ee-create-failure')
    await userEvent.click(screen.getByText('Paste a merger token instead'))
    const field = screen.getByTestId('ee-repo-role-merger-token')
    expect(field).toBeVisible()
    await userEvent.type(field, TOKEN)
    await userEvent.click(screen.getByTestId('ee-repo-role-merger-save'))
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalledWith(`${fx.FORGE_ID}-merger`, TOKEN, 'IR_EE_GITLAB_EXAMPLE_COM_MERGER'))
    await waitFor(() => expect(screen.getByTestId('ee-repo-role-merger-token')).toHaveValue(''))
    expect(document.body.innerHTML).not.toContain(TOKEN)
    // The pasted token never goes to the accounts routes.
    expect(JSON.stringify(call.mock.calls)).not.toContain(TOKEN)
  })

  it('a run that ended without the gateway knowing the accounts shows them as not created, with the paste fields', async () => {
    first(ax.planGroup())
    routes['POST /accounts/create'] = (b: Body) => made(b)
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    await waitFor(() => expect(bodies('/accounts/create')).toHaveLength(3))
    // The plan still says none exists, and the line is still open.
    await waitFor(() => expect(screen.getByRole('button', { name: 'Create the accounts for me' })).toBeEnabled())
    for (const r of ['automation', 'triager', 'merger']) expect(row(r)).toHaveAttribute('data-state', 'todo')
    expect(within(screen.getByTestId('ee-create-paste')).getByTestId('ee-repo-role-merger')).toBeInTheDocument()
  })

  it('says so when the plan itself failed, and keeps the fields', async () => {
    first(error(502, 'forge_error', 'gitlab.example.com did not answer'))
    expect(await screen.findByTestId('ee-create-cannot')).toHaveTextContent('Issue Radar could not find out whether your account may create access tokens in northwind/storefront.')
    expect(screen.getByTestId('ee-repo-role-automation-token')).toBeVisible()
  })

  it('a plan that lists only some of the roles still leaves a field for every role without an account', async () => {
    first({ ...ax.planGroup(), as: undefined, scope: undefined, scoped_to: undefined, accounts: ax.ROLE_ACCOUNTS.slice(0, 2) })
    const paste = await screen.findByTestId('ee-create-paste')
    for (const r of ['automation', 'triager', 'merger']) expect(within(paste).getByTestId(`ee-repo-role-${r}`)).toBeInTheDocument()
    expect(screen.queryByTestId('ee-create-row-merger')).toBeNull()
    // Without a scope the tokens are said to be the narrower kind; without `as` nobody is named.
    expect(screen.getByTestId('ee-create-sentence')).toHaveTextContent('Two project access tokens in northwind/storefront, made with your account. They work for this repository only')
  })

  it('the real route before it knows the person: no `as`, and no accounts for a code host that is not GitLab', async () => {
    first(ax.PLAN_UNKNOWN)
    expect(await screen.findByTestId('ee-create-cannot')).toHaveTextContent('Issue Radar could not find out whether your account may create access tokens in northwind/storefront.')
    cleanup()
    first(ax.planCannot('not_maintainer'))
    // Nothing is read out of the "You act as …" sentence: without `as` the box names no login and no role.
    expect(await screen.findByTestId('ee-create-cannot')).toHaveTextContent('Your account is not a Maintainer or an Owner in northwind/storefront, and GitLab lets only them create access tokens.')
    cleanup()
    // A person with no role at all in the project: `access` is null, and nothing reads "null".
    first(ax.planCannot('not_maintainer', { login: 'maria.keller', access: null }))
    expect(await screen.findByTestId('ee-create-cannot')).toHaveTextContent('Your account maria.keller is not a Maintainer or an Owner in northwind/storefront, and GitLab lets only them create access tokens.')
    cleanup()
    first(ax.planCannot('not_maintainer', { login: 'maria.keller', access: 'Reporter' }))
    expect(await screen.findByTestId('ee-create-cannot')).toHaveTextContent('Your account maria.keller is a Reporter in northwind/storefront, and GitLab lets only a Maintainer or an Owner create access tokens.')
    cleanup()
    // A login the plan could not read: the role is still said, and nothing reads "null".
    first(ax.planCannot('not_maintainer', { login: null, access: 'Guest' }))
    const box = await screen.findByTestId('ee-create-cannot')
    expect(box).toHaveTextContent('Your account is a Guest in northwind/storefront, and GitLab lets only a Maintainer or an Owner create access tokens.')
    expect(box).not.toHaveTextContent('null')
    cleanup()
    first(ax.PLAN_NOT_GITLAB)
    expect(await screen.findByTestId('ee-repo-role-automation-token')).toBeVisible()
    expect(screen.queryByTestId('ee-create-cannot')).toBeNull()
  })

  it('a gateway without a secrets vault says so for the merger, and not that GitLab refused', async () => {
    // Only the merger is left to create: that is the one account this answer exists for.
    first(ax.planGroup(['automation', 'triager']))
    const r = ax.CREATE_REFUSALS.no_vault
    routes['POST /accounts/create'] = error(r.status, r.error, r.message)
    await userEvent.click(await screen.findByRole('button', { name: 'Create the merger account' }))
    const box = await screen.findByTestId('ee-create-failure')
    expect(box).toHaveTextContent("The merger's account was not created.")
    expect(box).toHaveTextContent("This Kiro Crew has no secrets vault to keep the merger's token in, so it is not created here. Create the token on GitLab and paste it.")
    expect(box).not.toHaveTextContent('GitLab refused')
    expect(within(screen.getByTestId('ee-create-paste')).getByText('Paste a merger token instead')).toBeInTheDocument()
  })

  it('says that nothing was left on GitLab only when the answer says the token is known not to exist', async () => {
    first(ax.planGroup())
    routes['POST /accounts/create'] = error(502, 'forge_error', ax.MERGER_TIMEOUT.message, { made: 'no' })
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    expect(await screen.findByTestId('ee-create-failure')).toHaveTextContent('GitLab made no automation token this time, so nothing was left half-made. Try again in a moment.')
  })

  it.each([
    ['no answer', ax.MERGER_NO_ANSWER, { made: 'unknown' }],
    ['a 5xx', ax.MERGER_5XX, { made: 'unknown' }],
    ['an older gateway that sends no field', ax.MERGER_5XX, {}],
  ])('a create call with %s: the token may exist, and the page says so instead of "nothing was left"', async (_n, answer, extra) => {
    first(ax.planGroup())
    routes['POST /accounts/create'] = error(answer.status, answer.error, answer.message, extra)
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    const box = await screen.findByTestId('ee-create-failure')
    expect(box).toHaveTextContent("GitLab did not answer, or answered with an error, while automation's account was being created.")
    expect(box).toHaveTextContent('Nothing was stored here, but GitLab may have made the token. If GitLab lists an active token named ee-automation created just now (Settings → Access tokens), revoke it, then try again.')
    expect(box).not.toHaveTextContent('nothing was left half-made')
  })

  it.each([
    ['credential_rejected', "Automation's account was not created.", 'GitLab refused an access token this needs.'],
    ['credential_unreadable', "Automation's account was not created.", 'An access token stored on this machine could not be read.'],
    ['config_invalid', "Automation's account was not created.", 'The setup data of this gateway did not allow it. Details say why: if the accounts of this repository changed meanwhile, try again.'],
    ['crew_not_found', "Automation's account was not created.", 'This crew is not in this repository any more. Reload the page.'],
    ['binding_not_found', "Automation's account was not created.", 'This repository is not connected any more. Reload the page.'],
  ])('a create refused with %s says so in words, and never "GitLab refused" where GitLab was not asked', async (key, title, fix) => {
    const r = ax.CREATE_REFUSALS[key]
    first(ax.planGroup())
    routes['POST /accounts/create'] = error(r.status, r.error, r.message, r.reason ? { reason: r.reason } : {})
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    const box = await screen.findByTestId('ee-create-failure')
    expect(box).toHaveTextContent(title)
    expect(box).toHaveTextContent(fix)
    expect(box).toHaveTextContent(`${r.message} (${r.error})`)
    expect(box).not.toHaveTextContent('GitLab refused to create')
    // No sentence of the code host came with these: nothing is shown in its place.
    expect(screen.queryByTestId('ee-create-forge-said')).toBeNull()
    // A refusal with a 404 and a code is a refusal, not a missing route: the create stays on offer.
    expect(screen.getByRole('button', { name: 'Create the accounts for me' })).toBeEnabled()
  })

  it("a refusal GitLab gave no name for shows GitLab's own sentence in the open, as plain text, cut to a sane length", async () => {
    const r = ax.CREATE_REFUSALS.refused_by_gitlab
    first(ax.planGroup())
    routes['POST /accounts/create'] = error(r.status, r.error, r.message, { reason: r.reason, detail: r.detail })
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    const box = await screen.findByTestId('ee-create-failure')
    expect(box).toHaveTextContent("Automation's account could not be created.")
    expect(box).toHaveTextContent("GitLab's answer is below. You can also paste an automation token.")
    // Visible without opening anything: it is not inside the "Details" disclosure.
    const said = within(box).getByTestId('ee-create-forge-said')
    expect(said).toHaveTextContent("GitLab's answer: User does not have permission to create group access token")
    expect(said).toBeVisible()
    expect(said.closest('details')).toBeNull()
    // "Details" keeps the gateway's own line, without repeating GitLab's sentence.
    expect(within(box).getByText('gitlab.example.com refused to create ee-automation (HTTP 400) (account_create_refused)')).toBeInTheDocument()
    cleanup()
    // Markup in the sentence stays text, and a very long one is cut.
    first(ax.planGroup())
    routes['POST /accounts/create'] = error(r.status, r.error, r.message, { reason: r.reason, detail: `<img src=x onerror=alert(1)> ${'long '.repeat(200)}` })
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    const long = await screen.findByTestId('ee-create-forge-said')
    expect(long.querySelector('img')).toBeNull()
    expect(long).toHaveTextContent('<img src=x onerror=alert(1)>')
    expect(long.textContent!.length).toBeLessThanOrEqual("GitLab's answer: ".length + 301)
    expect(long.textContent!.endsWith('…')).toBe(true)
    cleanup()
    // Only a refused create's `detail` is the code host's sentence: on another answer it is not shown as such.
    first(ax.planGroup())
    routes['POST /accounts/create'] = error(409, 'config_invalid', 'the accounts of this repository changed meanwhile; try again', { detail: 'written by the gateway' })
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    await screen.findByTestId('ee-create-failure')
    expect(screen.queryByTestId('ee-create-forge-said')).toBeNull()
  })

  it('an account created without a readable login is created all the same', async () => {
    first(ax.planGroup())
    routes['POST /accounts/create'] = (b: Body) => {
      if (b.role === 'merger') {
        routes['POST /accounts/plan'] = ax.planGroup(['automation', 'triager', 'merger'])
        routes['GET /repos/state'] = { repos: [ax.viewCreated(new Date(new Date().setHours(14, 2, 0, 0)).toISOString())] }
      }
      return ax.created(ax.ROLE_ACCOUNTS.find((a) => a.role === b.role)!, ax.EXPIRES, null)
    }
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    // The done line names the tokens the app makes, not what a sentence of the state says.
    expect(await within(lineOf('role_accounts')).findByText('Created today at 14:02 and stored on this machine: ee-automation, ee-triager, ee-merger. They expire on Nov 11, 2027.')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-create-failure')).toBeNull()
    expect(document.body.textContent).not.toContain('null')
  })

  it('view 05 after a reload: the accounts that exist are done, the rest has one button', async () => {
    first(ax.planGroup(['automation']))
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    expect(await within(line).findByText('One of three accounts is created')).toBeInTheDocument()
    expect(within(line).getByText('Two accounts are missing. Issues are not picked up and nothing is merged without them.')).toBeInTheDocument()
    expect(row('automation')).toHaveAttribute('data-state', 'done')
    // What the button will make, for the two that are left.
    expect(screen.getByTestId('ee-create-sentence')).toHaveTextContent('Two group access tokens in the group northwind, made with your account (maria.keller, Owner).')
    routes['POST /accounts/create'] = (b: Body) => made(b)
    await userEvent.click(within(line).getByRole('button', { name: 'Create the missing accounts' }))
    await waitFor(() => expect(bodies('/accounts/create').map((b) => b.role)).toEqual(['triager', 'merger']))
  })

  it.each([
    ['refused', () => error(409, 'account_create_refused', 'ee-automation cannot be created with your access token (not_maintainer); create it on GitLab and paste its token', { reason: 'not_maintainer' }), "Automation's account could not be created.", 'Ask an Owner of northwind to create it, or paste an automation token.'],
    ['created, not stored, revoked again', () => error(500, 'account_not_stored', 'store failed', { revoked: true }), "Automation's token was created but could not be stored.", 'so the token was revoked on GitLab again: no working token is left there. Try again.'],
    ['created, not stored, still alive', () => error(500, 'account_not_stored', 'store failed', { revoked: false }), "Automation's token was created but could not be stored.", 'Revoke the active access token named ee-automation created just now on GitLab'],
    ['a code this page does not know', () => error(403, 'owner_only', ''), 'Only the gateway owner can change the setup.', 'Sign in to the dashboard as the owner.'],
  ])('view 05, %s: the first account stops the run and nothing after it is tried', async (_n, err, title, fix) => {
    first(ax.planGroup())
    routes['POST /accounts/create'] = err()
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    const box = await screen.findByTestId('ee-create-failure')
    expect(box).toHaveTextContent(title)
    expect(box).toHaveTextContent(fix)
    expect(bodies('/accounts/create')).toHaveLength(1)
    expect(row('automation')).toHaveAttribute('data-state', 'failed')
    expect(row('triager')).toHaveAttribute('data-state', 'todo')
    // Nothing is done yet, so the line still offers all three, and the paste way.
    expect(screen.getByRole('button', { name: 'Create the accounts for me' })).toBeEnabled()
    expect(within(screen.getByTestId('ee-create-paste')).getByTestId('ee-repo-role-automation')).toBeInTheDocument()
  })

  it('says, without calling it a failure, when the code host gives the accounts a shorter life', async () => {
    first(ax.planGroup())
    let release!: () => void
    const held = new Promise<void>((r) => { release = r })
    routes['POST /accounts/create'] = async (b: Body) => {
      if (b.role === 'merger') await held
      return made(b, '2027-02-09')
    }
    await userEvent.click(await screen.findByRole('button', { name: 'Create the accounts for me' }))
    expect(await screen.findByTestId('ee-create-shorter')).toHaveTextContent(/^This GitLab allows tokens for \d+ days at most, so the accounts expire on Feb 9, 2027\.$/)
    expect(screen.queryByTestId('ee-create-failure')).toBeNull()
    await act(async () => { release() })
  })

  it('view 13: a second repository reuses the accounts, so there is nothing to create', async () => {
    gateway([fx.STOREFRONT_WORKING, fx.VIEW8])
    routes['POST /accounts/plan'] = ax.planGroup(['automation', 'triager', 'merger'])
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-role_accounts')
    expect(await within(line).findByText('Reused from northwind/storefront: you, automation, triager, merger. Nothing to create.')).toBeInTheDocument()
    expect(await within(lineOf('crews')).findByText(/This repository has none yet\. Its account is created with it\.$/)).toBeInTheDocument()
    expect(screen.getByTestId('ee-repo-add-crew').className).toContain('bg-accent')
    expect(screen.queryByRole('button', { name: 'Create the accounts for me' })).toBeNull()
  })

  it('view 14: a crew without an account gets "Create its account" in place of the token field', async () => {
    gateway([fx.STOREFRONT_WORKING, ax.VIEW_CREW_NO_ACCOUNT], { crews: [{ id: 'c_gamma', name: 'Gamma' }] })
    routes['POST /accounts/plan'] = (b: Body) => (b.crew ? ax.PLAN_CREW_GAMMA : ax.planGroup(['automation', 'triager', 'merger']))
    let fail = true
    routes['POST /accounts/create'] = () => (fail ? error(502, 'forge_error', 'timeout') : ax.created(ax.PLAN_CREW_GAMMA.accounts[0]))
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-crews')
    const button = await within(line).findByRole('button', { name: 'Create its account' })
    expect(button.className).toContain('bg-accent')
    expect(within(line).getByText('Crew Gamma is added but has no account of its own, so it cannot start.')).toBeInTheDocument()
    expect(within(line).getByTestId('ee-create-crew-sentence-c_gamma')).toHaveTextContent('One project access token in northwind/mobile-api named ee-crew-gamma: role Developer, scopes api and write_repository, expires on Nov 11, 2027.')
    const paste = within(line).getByTestId('ee-create-crew-paste')
    expect(paste).not.toHaveAttribute('open')
    expect(within(paste).getByText('I already have a token: paste it instead')).toBeInTheDocument()
    expect(within(paste).getByTestId('ee-repo-crew-c_gamma')).toBeInTheDocument()
    // The accounts line above is the reused one of view 14: no "Nothing to create." once a crew exists.
    expect(within(lineOf('role_accounts')).getByText('Reused from northwind/storefront: you, automation, triager, merger.')).toBeInTheDocument()
    expect(bodies('/accounts/plan')).toContainEqual({ binding: 'northwind-mobile-api', crew: 'c_gamma' })
    // A failure stays on this view, with its reason.
    await userEvent.click(button)
    expect(await within(line).findByTestId('ee-create-failure')).toHaveTextContent("GitLab did not answer, or answered with an error, while crew Gamma's account was being created.")
    expect(bodies('/accounts/create')).toEqual([{ binding: 'northwind-mobile-api', crew: 'c_gamma' }])
    fail = false
    await userEvent.click(within(line).getByRole('button', { name: 'Create its account' }))
    await waitFor(() => expect(bodies('/accounts/create')).toHaveLength(2))
    await waitFor(() => expect(within(line).queryByTestId('ee-create-failure')).toBeNull())
  })

  it('view 14 where it cannot be created: the crew keeps its token field, under the reason', async () => {
    gateway([fx.STOREFRONT_WORKING, ax.VIEW_CREW_NO_ACCOUNT], { crews: [{ id: 'c_gamma', name: 'Gamma' }] })
    routes['POST /accounts/plan'] = (b: Body) => (b.crew ? ax.PLAN_CREW_CANNOT : ax.PLAN_DEVELOPER)
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-crews')
    expect(await within(line).findByTestId('ee-create-cannot')).toHaveTextContent('This account cannot be created for you here.Your account maria.keller is a Developer in northwind/mobile-api, and GitLab lets only a Maintainer or an Owner create access tokens. Ask one of them to create the token, then paste it below.')
    expect(within(line).getByTestId('ee-repo-crew-c_gamma-token')).toBeVisible()
    expect(within(line).queryByRole('button', { name: 'Create its account' })).toBeNull()
  })

  it('two crews without an account: one row each with its state, one button, and each by its own plan', async () => {
    const crews = [{ id: 'c_gamma', name: 'Gamma' }, { id: 'c_zeta', name: 'Zeta' }, { id: 'c_eta', name: 'Eta' }]
    gateway([fx.STOREFRONT_WORKING, ax.VIEW_CREW_NO_ACCOUNT], { crews })
    const zeta = { ...ax.PLAN_CREW_GAMMA.accounts[0], name: 'ee-crew-zeta', crew: { id: 'c_zeta', name: 'Zeta' } }
    routes['POST /accounts/plan'] = (b: Body) => (b.crew === 'c_gamma' ? ax.PLAN_CREW_GAMMA
      : b.crew === 'c_zeta' ? { ...ax.PLAN_CREW_GAMMA, accounts: [zeta] }
        // A refusal that lists no account at all.
        : b.crew ? { can_create: false, reason: 'tokens_disabled' } : ax.planGroup(['automation', 'triager', 'merger']))
    let release!: () => void
    const held = new Promise<void>((r) => { release = r })
    routes['POST /accounts/create'] = async (b: Body) => {
      if (b.crew === 'c_zeta') await held
      return ax.created(ax.PLAN_CREW_GAMMA.accounts[0])
    }
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    const line = await screen.findByTestId('ee-repo-line-crews')
    await userEvent.click(await within(line).findByRole('button', { name: 'Create their accounts' }))
    await waitFor(() => expect(row('crew:c_zeta')).toHaveAttribute('data-state', 'creating'))
    expect(row('crew:c_gamma')).toHaveAttribute('data-state', 'done')
    expect(row('crew:c_gamma')).toHaveTextContent('Gammaee-crew-gammaDeveloper, scopes api and write_repository')
    expect(bodies('/accounts/create')).toEqual([{ binding: 'northwind-mobile-api', crew: 'c_gamma' }, { binding: 'northwind-mobile-api', crew: 'c_zeta' }])
    // The third crew cannot get one here: its reason, in the singular, and its token field.
    expect(within(line).getByTestId('ee-create-cannot')).toHaveTextContent('This account cannot be created for you here.The group northwind does not allow new access tokens')
    expect(within(line).getByTestId('ee-repo-crew-c_eta-token')).toBeVisible()
    expect(screen.queryByTestId('ee-create-row-crew:c_eta')).toBeNull()
    await act(async () => { release() })
  })

  /** A second repository with its accounts and no crew; the crew editor saves crew Gamma.
   * *others*: crews that appear in the list meanwhile without being saved by this editor. */
  async function addCrewGamma(crewPlan: unknown, create: unknown, how: 'save' | 'cancel' = 'save', others: { id: string; name: string }[] = []) {
    gateway([fx.STOREFRONT_WORKING, fx.VIEW8])
    routes['POST /accounts/plan'] = (b: Body) => (b.crew ? crewPlan : ax.planGroup(['automation', 'triager', 'merger']))
    routes['POST /accounts/create'] = create
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-add-crew'))
    // What is there when the editor closes: the crews, and a state that says one has no account.
    api.crews.mockResolvedValue({ crews: [...(how === 'save' ? [{ id: 'c_gamma', name: 'Gamma' }] : []), ...others] })
    routes['GET /repos/state'] = { repos: [fx.STOREFRONT_WORKING, ax.VIEW_CREW_NO_ACCOUNT] }
    await userEvent.click(screen.getByTestId(how === 'save' ? 'crew-editor-save' : 'crew-editor'))
    await act(() => client.invalidateQueries({ queryKey: ['issue-radar-ee', 'crews'] }))
  }

  it('only the crew this editor saved gets an account: not one that appeared meanwhile, and none on cancel', async () => {
    const delta = { id: 'c_delta', name: 'Delta' }
    // Cancelled while someone else added Delta: nothing is created; Delta gets the button like any crew without an account.
    await addCrewGamma({ ...ax.PLAN_CREW_GAMMA, accounts: [{ ...ax.PLAN_CREW_GAMMA.accounts[0], name: 'ee-crew-delta', crew: delta }] }, () => ax.created(ax.PLAN_CREW_GAMMA.accounts[0]), 'cancel', [delta])
    expect(await within(lineOf('crews')).findByRole('button', { name: 'Create its account' })).toBeEnabled()
    expect(calls('POST', '/accounts/create')).toHaveLength(0)
    cleanup()
    // Saved Gamma while Delta appeared: one create, for Gamma.
    call.mockClear()
    await addCrewGamma(ax.PLAN_CREW_GAMMA, () => ax.created(ax.PLAN_CREW_GAMMA.accounts[0]), 'save', [delta])
    await waitFor(() => expect(bodies('/accounts/create')).toEqual([{ binding: 'northwind-mobile-api', crew: 'c_gamma' }]))
    await new Promise((r) => setTimeout(r, 30))
    expect(bodies('/accounts/create')).toHaveLength(1)
  })

  it('a crew added in the crew editor gets its account at once', async () => {
    await addCrewGamma(ax.PLAN_CREW_GAMMA, () => {
      // The gateway then knows the account: the crew is on the binding and the line is done.
      setup.bindings.mockResolvedValue({ bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api', { crews: { c_gamma: 'gl-crew-gamma' } })] })
      routes['GET /repos/state'] = { repos: [fx.STOREFRONT_WORKING, { ...ax.VIEW_CREW_NO_ACCOUNT, items: ax.VIEW_CREW_NO_ACCOUNT.items.map((i) => (i.key === 'crews' ? { key: 'crews', state: 'done' as const, detail: 'Gamma, acting as ee-crew-gamma.' } : i)) }] }
      return ax.created(ax.PLAN_CREW_GAMMA.accounts[0])
    })
    await waitFor(() => expect(bodies('/accounts/create')).toEqual([{ binding: 'northwind-mobile-api', crew: 'c_gamma' }]))
    await waitFor(() => expect(lineOf('crews')).toHaveAttribute('data-state', 'done'))
    expect(lineOf('crews')).toHaveTextContent('Gamma, acting as ee-crew-gamma.')
    expect(screen.queryByRole('button', { name: 'Create its account' })).toBeNull()
    expect(screen.queryByTestId('crew-editor')).toBeNull()
  })

  it('a crew whose account cannot be created with it ends in view 14 with the reason', async () => {
    await addCrewGamma(ax.PLAN_CREW_CANNOT, () => ax.created(ax.PLAN_CREW_GAMMA.accounts[0]))
    const line = lineOf('crews')
    expect(await within(line).findByTestId('ee-create-cannot')).toHaveTextContent('This account cannot be created for you here.Your account maria.keller is a Developer in northwind/mobile-api')
    expect(within(line).getByText('Crew Gamma is added but has no account of its own, so it cannot start.')).toBeInTheDocument()
    expect(within(line).getByTestId('ee-repo-crew-c_gamma-token')).toBeVisible()
    expect(calls('POST', '/accounts/create')).toHaveLength(0)
  })

  it('a crew whose account fails to be created ends in view 14 with what happened and "Create its account"', async () => {
    await addCrewGamma(ax.PLAN_CREW_GAMMA, error(502, 'forge_error', 'timeout'))
    const line = lineOf('crews')
    expect(await within(line).findByTestId('ee-create-failure')).toHaveTextContent("GitLab did not answer, or answered with an error, while crew Gamma's account was being created.")
    expect(within(line).getByRole('button', { name: 'Create its account' })).toBeEnabled()
    expect(within(line).getByTestId('ee-create-crew-paste')).toBeInTheDocument()
    expect(bodies('/accounts/create')).toEqual([{ binding: 'northwind-mobile-api', crew: 'c_gamma' }])
  })

  it('closing the crew editor without a new crew creates nothing, and nothing on GitHub', async () => {
    gateway([fx.STOREFRONT_WORKING, fx.VIEW8])
    routes['POST /accounts/plan'] = (b: Body) => (b.crew ? ax.PLAN_CREW_GAMMA : ax.planGroup(['automation', 'triager', 'merger']))
    const page = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-add-crew'))
    await userEvent.click(screen.getByTestId('crew-editor'))
    await waitFor(() => expect(screen.queryByTestId('crew-editor')).toBeNull())
    expect(calls('POST', '/accounts/create')).toHaveLength(0)
    expect(bodies('/accounts/plan').some((b) => b.crew)).toBe(false)
    page.unmount()
    // GitHub: a new crew, and still no call to the accounts routes.
    call.mockClear()
    gateway([fx.STOREFRONT_WORKING, fx.VIEW8], { forge: fx.GITHUB_FORGE })
    routes['POST /accounts/plan'] = ax.PLAN_CREW_GAMMA
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-add-crew'))
    api.crews.mockResolvedValue({ crews: [{ id: 'c_gamma', name: 'Gamma' }] })
    await userEvent.click(screen.getByTestId('crew-editor-save'))
    await waitFor(() => expect(screen.queryByTestId('crew-editor')).toBeNull())
    expect(calls('POST', '/accounts/plan')).toHaveLength(0)
    expect(calls('POST', '/accounts/create')).toHaveLength(0)
  })

  it('#432: saving a crew opened with its row\'s Edit creates no account for it', async () => {
    gateway([fx.STOREFRONT_WORKING, fx.VIEW10], {
      crews: [{ id: 'c_gamma', name: 'Gamma' }],
      bindings: [fx.binding('northwind-mobile-api', 'northwind/mobile-api', { crews: { c_gamma: 'gl-crew-gamma' } })],
    })
    routes['POST /accounts/plan'] = (b: Body) => (b.crew ? ax.PLAN_CREW_GAMMA : ax.planGroup(['automation', 'triager', 'merger']))
    wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-toggle-crews'))
    await userEvent.click(await within(lineOf('crews')).findByTestId('ee-repo-card-crew-c_gamma-edit'))
    expect(screen.getByTestId('crew-editor')).toHaveAttribute('data-crew', 'c_gamma')
    await userEvent.click(screen.getByTestId('crew-editor-save'))
    await waitFor(() => expect(screen.queryByTestId('crew-editor')).toBeNull())
    expect(bodies('/accounts/plan').some((b) => b.crew)).toBe(false)
    expect(calls('POST', '/accounts/create')).toHaveLength(0)
  })

  it('accountsApi: the two routes, their bodies, and what a refusal carries', async () => {
    gateway([])
    routes['POST /accounts/plan'] = ax.planGroup()
    routes['POST /accounts/create'] = ax.created(ax.ROLE_ACCOUNTS[2])
    await accountsApi.plan('northwind-storefront')
    await accountsApi.plan('northwind-storefront', 'c_gamma')
    await accountsApi.create('northwind-storefront', { role: 'merger' })
    await accountsApi.create('northwind-storefront', { crew: 'c_gamma' })
    expect(call.mock.calls).toEqual([
      ['POST', '/accounts/plan', { binding: 'northwind-storefront' }],
      ['POST', '/accounts/plan', { binding: 'northwind-storefront', crew: 'c_gamma' }],
      ['POST', '/accounts/create', { binding: 'northwind-storefront', role: 'merger' }],
      ['POST', '/accounts/create', { binding: 'northwind-storefront', crew: 'c_gamma' }],
    ])
    // `reason` and `revoked` of a refusal reach the page through the real client, and nothing else of its body does.
    const { setupCall } = await vi.importActual<typeof import('../apps/issue-radar-ee/api')>('../apps/issue-radar-ee/api')
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(
      JSON.stringify({ error: 'account_not_stored', message: 'store failed', revoked: true, reason: 'unknown', made: 'no', detail: 'said by the code host', value: TOKEN }), { status: 500, headers: { 'Content-Type': 'application/json' } }))
    try {
      const e = await setupCall('POST', '/accounts/create', { binding: 'b', role: 'merger' }).catch((x: unknown) => x) as InstanceType<typeof SetupApiError>
      expect(e).toMatchObject({ status: 500, code: 'account_not_stored' })
      // Exactly the four fields the accounts routes may add, read from the answer's body.
      expect(e.extra).toEqual({ revoked: true, reason: 'unknown', made: 'no', detail: 'said by the code host' })
      expect(JSON.stringify({ ...e, m: e.message })).not.toContain(TOKEN)
      const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
      expect(url).toBe('/api/apps/issue-radar-ee/accounts/create')
      expect(init).toMatchObject({ method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' } })
    } finally {
      fetchMock.mockRestore()
    }
  })
})

describe('RepoSetupBlock: connected the old way, and failures', () => {
  it('view 12: "Finish setup" connects the repository and its lines carry no action', async () => {
    gateway([fx.STOREFRONT_WORKING, fx.VIEW12])
    routes['POST /repos/connect'] = { binding: 'northwind-docs-site' }
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW12)} />)
    await settle()
    const block = await screen.findByTestId('ee-repo-setup')
    expect(block).toHaveAttribute('data-status', 'unbound')
    expect(within(block).getAllByRole('button')).toHaveLength(1)
    expect(within(block).queryByText('waiting')).toBeNull()
    expect(setup.bindings).not.toHaveBeenCalled()
    await userEvent.click(screen.getByTestId('ee-repo-finish'))
    await waitFor(() => expect(call).toHaveBeenCalledWith('POST', '/repos/connect', { url: `https://${fx.HOST}/northwind/docs-site` }))
  })

  it('shows why "Finish setup" failed', async () => {
    gateway([fx.VIEW12])
    routes['POST /repos/connect'] = new SetupApiError(400, 'repo_not_visible', '')
    wrap(<RepoSetupBlock repoRef={refOf(fx.VIEW12)} />)
    await settle()
    await userEvent.click(await screen.findByTestId('ee-repo-finish'))
    expect(await screen.findByTestId('ee-connect-error')).toHaveTextContent(connectErrorCopy('repo_not_visible', { kind: 'gitlab', host: fx.HOST, project: 'northwind/docs-site' }).title)
    expect(screen.getByTestId('ee-repo-finish')).toBeEnabled()
  })

  it('says the state is unknown when the request fails, and nothing on a backend without the route', async () => {
    gateway([])
    routes['GET /repos/state'] = new SetupApiError(500, 'internal', 'boom')
    const { unmount } = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    expect(await screen.findByText('The setup state of this repository could not be read')).toBeInTheDocument()
    expect(screen.getByText(/whether anything is merged, is not known/)).toBeInTheDocument()
    routes['GET /repos/state'] = { repos: [fx.VIEW10] }
    await userEvent.click(screen.getByTestId('ee-repo-setup-retry'))
    expect(await screen.findByText('Set up and working')).toBeInTheDocument()
    unmount()
    call.mockClear()
    gateway([])
    delete routes['GET /repos/state']
    const { container } = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await waitFor(() => expect(calls('GET', '/repos/state')).toHaveLength(1))
    expect(container).toBeEmptyDOMElement()
  })

  it('disappears when the repository is removed while its page is open, and shows nothing while the request is slow', async () => {
    gateway([fx.VIEW10])
    const { container } = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    await screen.findByText('Set up and working')
    routes['GET /repos/state'] = { repos: [] }
    await act(() => client.invalidateQueries({ queryKey: REPOS_STATE_KEY }))
    await waitFor(() => expect(container).toBeEmptyDOMElement())
    call.mockImplementation(() => new Promise(() => undefined))
    const slow = wrap(<RepoSetupBlock repoRef={MOBILE} />)
    expect(slow.container).toBeEmptyDOMElement()
  })
})

describe('repoSetupApi', () => {
  it('calls the contract routes and refuses a binding id that is not one', async () => {
    const { repoSetupApi } = await import('../apps/issue-radar-ee/ee/repoSetupApi')
    call.mockResolvedValue({})
    await repoSetupApi.state()
    await repoSetupApi.storedVerify('b-1')
    await repoSetupApi.setApprovers('b-1', ['a'])
    await repoSetupApi.setMerger('b-1', true)
    await repoSetupApi.connect('https://gitlab.example.com/g/p')
    expect(call.mock.calls).toEqual([
      ['GET', '/repos/state'], ['GET', '/bindings/b-1/verify'], ['PUT', '/bindings/b-1/approvers', { humans: ['a'] }],
      ['PUT', '/bindings/b-1/merger', { enabled: true }], ['POST', '/repos/connect', { url: 'https://gitlab.example.com/g/p' }],
    ])
    await expect(repoSetupApi.setMerger('../x', true)).rejects.toMatchObject({ code: 'bad_request' })
  })
})

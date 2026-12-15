/**
 * Issue Radar EE: the GitHub Apps of a repository, created in one pass (accounts
 * plan, task U5), on fixtures of the route contract (`githubPassFixtures.ts`).
 * Nothing here talks to github.com.
 *
 *   - views C1 to C4 of the accounts mockup and the cases under their frames;
 *   - the start: a tab opened in the click and sent to the gateway's own form page;
 *     this page never sends a form itself (the dashboard's policy forbids it, and an
 *     empty tab inherits that); what a refused start says;
 *   - the fields for Apps the person already has stay reachable;
 *   - a gateway without the route shows the block as before.
 */
import { act, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { GithubPass } from '../apps/issue-radar-ee/ee/githubPassApi'
import type { RepoState } from '../apps/issue-radar-ee/ee/repoSetupApi'
import * as gx from './eeown-githubPassFixtures'
import * as fx from './eeown-repoSetupFixtures'

/** Every call of the block's client modules goes through `setupCall`. */
const call = vi.fn()
const setup = {
  check: vi.fn(), forges: vi.fn(), putForge: vi.fn(), credentials: vi.fn(), storeSecret: vi.fn(), putGithubApp: vi.fn(),
  verifyCredential: vi.fn(), bindings: vi.fn(), putBinding: vi.fn(), verifyBinding: vi.fn(),
}
const api = { crews: vi.fn() }
const ctx = { active: gx.REF, switchRepo: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api, eeSetupApi: setup, setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))
vi.mock('../apps/issue-radar-ee/components/CrewEditor', () => ({ default: () => <div data-testid="crew-editor" /> }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const RepoSetupBlock = (await import('../apps/issue-radar-ee/ee/RepoSetupBlock')).default
const { githubUrl } = await import('../apps/issue-radar-ee/ee/GithubApps')
const { pollEvery, formPageUrl } = await import('../apps/issue-radar-ee/ee/githubPassApi')
const { resetGithubReturn, takeReturnFor, useGithubReturn } = await import('../apps/issue-radar-ee/ee/githubReturn')
const { GITHUB_PASS, githubPassTitle, keyLostCopy, passErrorCopy } = await import('../apps/issue-radar-ee/ee/setupCopy')

const READ = `GET /accounts/github/pass?binding=${gx.BINDING}`
let client: QueryClient
function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}
/** What the gateway answers; `routes` keeps the latest answer per `METHOD path`. */
let routes: Record<string, unknown>
function gateway(state: RepoState, pass: GithubPass | Error | undefined, opts: { crews?: { id: string; name: string }[]; binding?: unknown } = {}) {
  routes = { 'GET /repos/state': { repos: [state] }, ...(pass === undefined ? {} : { [READ]: pass }) }
  call.mockImplementation(async (method: string, path: string, body?: unknown) => {
    let hit = routes[`${method} ${path}`]
    if (typeof hit === 'function') hit = await (hit as (b: unknown) => unknown)(body)
    if (hit instanceof Error) throw hit
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
  setup.forges.mockResolvedValue({ forges: { [fx.FORGE_ID]: fx.GITHUB_FORGE } })
  setup.credentials.mockResolvedValue({ credentials: [] })
  setup.bindings.mockResolvedValue({ bindings: [opts.binding ?? gx.GITHUB_BINDING] })
  setup.check.mockResolvedValue({ roles: { tokens: [] }, problems: [], ok: true })
  api.crews.mockResolvedValue({ crews: opts.crews ?? [gx.EPSILON] })
}
const calls = (method: string, path: string) => call.mock.calls.filter((c) => c[0] === method && c[1] === path)
const block = () => wrap(<RepoSetupBlock repoRef={gx.REF} />)
const line = (key: string) => screen.getByTestId(`ee-repo-line-${key}`)
const appRow = (key: string) => screen.getByTestId(`ee-gh-app-${key}`)

/** The tab the page opens, and where it sends it: the gateway's form page of the repository. */
const tab = { opener: {} as unknown, close: vi.fn(), closed: false, document, location: { replace: vi.fn() } }
const FORM_PAGE = `/api/apps/issue-radar-ee/accounts/github/form?binding=${gx.BINDING}`
const open = vi.fn()
/** Every form anything on the page submits. It stays empty: the dashboard may send a form only to the
 * gateway (`form-action 'self'`), an empty tab inherits that, and the browser drops such a form silently. */
const sent: { action: string; method: string; fields: Record<string, string> }[] = []
beforeEach(() => {
  for (const f of [call, ctx.switchRepo, api.crews, tab.close, tab.location.replace, open, ...Object.values(setup)]) f.mockReset()
  sent.length = 0
  tab.opener = {}
  tab.closed = false
  open.mockImplementation(() => tab)
  vi.stubGlobal('open', open)
  vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(function (this: HTMLFormElement) {
    sent.push({
      action: this.action, method: this.method,
      fields: Object.fromEntries([...this.querySelectorAll('input')].map((i) => [i.name, i.value])),
    })
  })
  window.history.replaceState(null, '', '/apps/issue-radar-ee')
  resetGithubReturn()
  localStorage.clear()
})
afterEach(() => {
  try {
    // In no test does this page send a form anywhere, or write one into the tab it opened.
    expect(sent).toHaveLength(0)
    expect(document.querySelector('form[action*="github.com"]')).toBeNull()
  } finally {
    vi.unstubAllGlobals(); vi.restoreAllMocks()
  }
})

describe('view C1: before leaving for GitHub', () => {
  it('says what the person will see, lists the four Apps with what each may do, and has the one button', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    block()
    expect(await screen.findByTestId('ee-gh-count')).toHaveTextContent('0 of 4 created')
    const accounts = line('role_accounts')
    expect(accounts).toHaveTextContent('Accounts for automation, triager, merger and crew Epsilon')
    expect(accounts).toHaveTextContent('On GitHub each account is a GitHub App, so GitHub shows who did what and a crew can never merge.')
    const what = screen.getByTestId('ee-gh-what')
    expect(what).toHaveTextContent('What you will see, four times')
    expect(what).toHaveTextContent('A page of Issue Radar with one button. Press Continue on github.com.')
    expect(what).toHaveTextContent('A page "Create GitHub App for northwind-labs" with the name filled in. Press Create GitHub App.')
    expect(what).toHaveTextContent('A page "Install". Choose Only select repositories, pick web-checkout, press Install.')
    expect(what).toHaveTextContent('Each App’s key comes back to Issue Radar and is stored without being shown.')
    for (const [key, label, name] of [['automation', 'Automation', 'northwind-ee-automation'], ['triager', 'Triager', 'northwind-ee-triager'],
      ['merger', 'Merger', 'northwind-ee-merger'], ['crew:c_epsilon', 'Crew Epsilon', 'northwind-ee-crew-epsilon']]) {
      expect(appRow(key)).toHaveTextContent(`${label} ${name}`)
      expect(appRow(key)).toHaveAttribute('data-state', 'todo')
    }
    // What an App may do is the route's own line, word for word.
    expect(appRow('triager')).toHaveTextContent('Issues: Read and write')
    expect(appRow('triager')).not.toHaveTextContent('Next.')
    expect(within(accounts).getByRole('button', { name: /Create the 4 Apps on GitHub/ })).toBeInTheDocument()
    // The crews line waits for the pass above; it offers no second way in.
    expect(line('crews')).toHaveTextContent('Crew Epsilon is added. Its GitHub App is created with the others above.')
    expect(line('crews')).toHaveTextContent('waiting')
    expect(within(line('crews')).queryByRole('button')).toBeNull()
  })

  it('keeps the fields for Apps the person already has, for every role and the crew', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    block()
    const paste = await screen.findByTestId('ee-gh-paste')
    expect(within(paste).getByText('I already have Apps: enter their IDs and keys instead')).toBeInTheDocument()
    for (const id of ['ee-repo-role-automation', 'ee-repo-role-triager', 'ee-repo-role-merger', 'ee-repo-crew-c_epsilon']) expect(within(paste).getByTestId(id)).toBeInTheDocument()
    expect(within(paste).getByLabelText('Automation: App ID')).toBeInTheDocument()
  })

  it('with no crew yet the pass has three Apps, and "Add a crew" stays', async () => {
    gateway(gx.STATE_NO_CREW, gx.PASS_THREE, { crews: [] })
    block()
    expect(await screen.findByTestId('ee-gh-count')).toHaveTextContent('0 of 3 created')
    expect(line('role_accounts')).toHaveTextContent('Accounts for automation, triager and merger')
    expect(screen.getByTestId('ee-gh-what')).toHaveTextContent('What you will see, three times')
    expect(screen.getByRole('button', { name: /Create the 3 Apps on GitHub/ })).toBeInTheDocument()
    expect(await screen.findByTestId('ee-repo-add-crew')).toBeInTheDocument()
  })
})

describe('the start', () => {
  it('opens a tab in the click, asks the gateway to start, and sends the tab to the gateway\'s form page', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    // As the gateway answers: the App whose form is out reads "not_finished" from that moment.
    const out = gx.started(gx.PASS_C1)
    routes['POST /accounts/github/pass'] = () => ({ ...out, apps: out.apps.map((a, i) => (i === 0 ? { ...a, state: 'not_finished' as const } : a)) })
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    await waitFor(() => expect(tab.location.replace).toHaveBeenCalledTimes(1))
    expect(open).toHaveBeenCalledTimes(1)
    expect(open.mock.calls[0]).toEqual(['', '_blank'])
    // The page that loads in the tab gets no handle on the dashboard.
    expect(tab.opener).toBeNull()
    expect(calls('POST', '/accounts/github/pass').map((c) => c[2])).toEqual([{ binding: gx.BINDING, origin: window.location.origin }])
    // Only the binding is in that address: no state, no manifest.
    expect(tab.location.replace.mock.calls[0]).toEqual([FORM_PAGE])
    expect(tab.close).not.toHaveBeenCalled()
    // While that form is out, pressing again is said to start the App anew; nothing says a tab is on GitHub.
    expect(await screen.findByRole('button', { name: /Open the form again/ })).toBeInTheDocument()
    expect(screen.getByTestId('ee-gh-again')).toHaveTextContent('A tab with the form for the next App was opened.')
    expect(screen.getByTestId('ee-gh-again')).toHaveTextContent('the earlier tab then no longer counts, so close it.')
    expect(appRow('automation')).toHaveTextContent('The form for this App was opened in a new tab: press Continue on github.com there, then Create GitHub App on GitHub.')
    expect(line('role_accounts')).not.toHaveTextContent('tab on GitHub')
    expect(line('role_accounts')).not.toHaveTextContent('Waiting for you on GitHub')
    expect(appRow('merger')).toHaveTextContent('Next. Contents: Read and write')
    // The one-time state and the manifest of the answer are dropped: no cache of the page keeps them.
    const kept = JSON.stringify([client.getQueryCache().getAll().map((q) => q.state.data), client.getMutationCache().getAll().map((m) => [m.state.data, m.state.variables])])
    expect(kept).not.toContain('st_1')
    expect(kept).not.toContain('manifest')
    expect(kept).toContain('northwind-ee-automation')
  })

  it('never sends the form itself: the dashboard\'s policy would drop it without a word (fails on the old way)', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    routes['POST /accounts/github/pass'] = () => gx.started(gx.PASS_C1)
    const made = vi.spyOn(document, 'createElement')
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    await waitFor(() => expect(tab.location.replace).toHaveBeenCalledWith(FORM_PAGE))
    // No form is built in the opened tab's document (the test's tab shares this document), and none is submitted.
    expect(made.mock.calls.filter(([tag]) => String(tag).toLowerCase() === 'form')).toHaveLength(0)
    expect(sent).toHaveLength(0)
    // The tab is never sent anywhere but the gateway's own page.
    for (const [where] of tab.location.replace.mock.calls) expect(String(where).startsWith('/api/apps/issue-radar-ee/')).toBe(true)
  })

  it('two presses before the gateway answers open one tab and ask once', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    let answer: (p: unknown) => void = () => {}
    routes['POST /accounts/github/pass'] = () => new Promise((r) => { answer = r })
    block()
    const button = await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ })
    await userEvent.dblClick(button)
    await waitFor(() => expect(calls('POST', '/accounts/github/pass')).toHaveLength(1))
    expect(open).toHaveBeenCalledTimes(1)
    answer(gx.started(gx.PASS_C1))
    await waitFor(() => expect(tab.location.replace).toHaveBeenCalledTimes(1))
  })

  it('an answer with no form (every App exists by now) opens no form page and closes the tab', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    routes['POST /accounts/github/pass'] = () => { routes[READ] = gx.PASS_C2; return gx.PASS_C2 }
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    await waitFor(() => expect(tab.close).toHaveBeenCalled())
    expect(tab.location.replace).not.toHaveBeenCalled()
    expect(await screen.findByTestId('ee-gh-continue')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-gh-again')).toBeNull()
  })

  it('a tab the person closed before the gateway answered: it is sent nowhere, and the page says so', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    routes['POST /accounts/github/pass'] = () => { tab.closed = true; return gx.started(gx.PASS_C1) }
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    expect(await screen.findByTestId('ee-gh-error')).toHaveTextContent('The new tab was closed')
    expect(tab.location.replace).not.toHaveBeenCalled()
  })

  it('a browser that opens no tab: the gateway is not asked, and the page says what to do', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    open.mockImplementation(() => null)
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    expect(await screen.findByTestId('ee-gh-error')).toHaveTextContent('The browser did not open a new tab')
    expect(calls('POST', '/accounts/github/pass')).toHaveLength(0)
  })

  it('does not read the address in the answer: whatever it says, the tab goes to the gateway\'s page, which checks it', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    routes['POST /accounts/github/pass'] = () => ({ ...gx.PASS_C1, next: { action: 'https://github.com.example.net/settings/apps/new', manifest: '{}', state: 's' } })
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    await waitFor(() => expect(tab.location.replace).toHaveBeenCalledTimes(1))
    expect(tab.location.replace.mock.calls[0]).toEqual([FORM_PAGE])
  })

  it.each([
    ['return_address_refused', 'GitHub cannot send you back to this address', 'Open this dashboard through http://127.0.0.1:<port> or an https address'],
    ['no_vault', 'The merger’s key has nowhere safe to go', 'This Kiro Crew has no vault'],
    ['github_app_unsupported', 'This gateway cannot sign in as a GitHub App', 'Apps cannot be created or used here'],
    ['forge_error', 'GitHub did not answer, or answered with an error', 'Nothing was started. Try again.'],
  ])('%s: the start says why, closes the tab and keeps the button and the fields', async (code, title, fix) => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    routes['POST /accounts/github/pass'] = new SetupApiError(400, code, 'server words')
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    const box = await screen.findByTestId('ee-gh-error')
    expect(box).toHaveTextContent(title)
    expect(box).toHaveTextContent(fix)
    expect(tab.close).toHaveBeenCalled()
    expect(tab.location.replace).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /Create the 4 Apps on GitHub/ })).toBeInTheDocument()
    expect(screen.getByTestId('ee-gh-paste')).toBeInTheDocument()
  })

  it('#800: a used-up GitHub allowance says so, whose it was, and when it resets', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    routes['POST /accounts/github/pass'] = new SetupApiError(429, 'github_rate_limited', 'server words',
      { resets_at: '2026-12-14T11:33:53Z', limit: 'address' })
    block()
    await userEvent.click(await screen.findByRole('button', { name: /Create the 4 Apps on GitHub/ }))
    const box = await screen.findByTestId('ee-gh-error')
    expect(box).toHaveTextContent('GitHub\'s hourly limit of calls for this machine’s address is used up')
    expect(box).toHaveTextContent('Nothing was started. It resets at 11:33 UTC: press the button again after that.')
    expect(box).not.toHaveTextContent('GitHub did not answer')
    expect(passErrorCopy('github_rate_limited', 'start', { limit: 'token' }).title).toBe(
      'GitHub\'s hourly limit of calls for your token is used up')
    expect(passErrorCopy('github_rate_limited').fix).toBe('Nothing was started. Wait up to an hour, then press the button again.')
  })
})

describe('view C2: partway, also after a closed tab or a reload', () => {
  it('shows the count, each App\'s state, and "Continue on GitHub" for the App that waits for its install', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C2)
    block()
    expect(await screen.findByTestId('ee-gh-count')).toHaveTextContent('2 of 4 created')
    expect(screen.queryByTestId('ee-gh-what')).toBeNull()
    expect(appRow('automation')).toHaveTextContent('Set for this repository. Acts as northwind-ee-automation[bot].')
    expect(appRow('triager')).toHaveTextContent('Waiting for you to install northwind-ee-triager on northwind-labs/web-checkout… On GitHub choose Only select repositories, pick web-checkout, press Install. This page notices by itself.')
    expect(appRow('merger')).toHaveTextContent('Next. Contents: Read and write')
    expect(appRow('crew:c_epsilon')).toHaveTextContent('Next. Contents: Read and write')
    const go = screen.getByTestId('ee-gh-continue')
    expect(go).toHaveTextContent('Continue on GitHub')
    expect(go).toHaveAttribute('href', 'https://github.com/apps/northwind-ee-triager/installations/new')
    expect(go).toHaveAttribute('target', '_blank')
    expect(go).toHaveAttribute('rel', 'noopener noreferrer')
    // Nothing is created by showing it.
    expect(calls('POST', '/accounts/github/pass')).toHaveLength(0)
  })

  it('notices by itself: it asks again while an App waits, and reads the block\'s lines again when one became the account', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C2)
    block()
    await screen.findByTestId('ee-gh-continue')
    const states = () => calls('GET', '/repos/state').length
    const before = states()
    routes[READ] = { ...gx.PASS_C2, created: 2, apps: gx.PASS_C2.apps.map((a) => (a.role === 'triager' ? { ...a, state: 'ready' } : a)) }
    await waitFor(() => expect(appRow('triager')).toHaveAttribute('data-state', 'ready'), { timeout: 6000 })
    await waitFor(() => expect(states()).toBeGreaterThan(before))
    // The next App is not created yet: the button asks the gateway for its form.
    expect(screen.getByRole('button', { name: /Continue on GitHub/ })).toBeInTheDocument()
  }, 10_000)

  it('does not ask again where nothing can change on GitHub (nothing created yet)', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    block()
    await screen.findByTestId('ee-gh-count')
    await new Promise((r) => setTimeout(r, 3300))
    expect(calls('GET', `/accounts/github/pass?binding=${gx.BINDING}`)).toHaveLength(1)
  }, 8000)

  it('a form that is out and has not come back reads as in progress, never as "did not come back"; "Continue on GitHub" opens it anew', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_NOT_FINISHED)
    routes['POST /accounts/github/pass'] = () => gx.started(gx.PASS_NOT_FINISHED, 'st_2')
    block()
    expect(await screen.findByTestId('ee-gh-count')).toHaveTextContent('1 of 4 created')
    // A reload, or another tab of the dashboard: this page did not send the form.
    expect(appRow('triager')).toHaveTextContent('A form for this App was started in the last hour and GitHub has not sent you back yet. If its tab is still open, go on there.')
    expect(appRow('triager')).toHaveTextContent('If the tab is closed and you did press Create GitHub App on GitHub, delete that App there first')
    expect(appRow('triager')).not.toHaveTextContent('went to GitHub')
    expect(appRow('triager')).not.toHaveTextContent('did not send you back')
    await userEvent.click(screen.getByRole('button', { name: /Continue on GitHub/ }))
    await waitFor(() => expect(tab.location.replace).toHaveBeenCalledWith(FORM_PAGE))
    // From the second this page opened the form page: what is open and what to press, with the way to open it again.
    await waitFor(() => expect(appRow('triager')).toHaveTextContent('The form for this App was opened in a new tab: press Continue on github.com there, then Create GitHub App on GitHub.'))
    expect(appRow('triager')).not.toHaveTextContent('Waiting for you on GitHub')
    expect(screen.getByRole('button', { name: /Open the form again/ })).toBeInTheDocument()
  })

  it.each([
    ['store_failed', 'northwind-ee-triager exists on GitHub, but its key could not be stored on this machine.'],
    ['owner_differs', 'northwind-ee-triager was made under another account than the repository\'s owner'],
    ['answer_unreadable', 'GitHub\'s answer could not be read'],
  ])('the key did not arrive (%s): says why, links the App on GitHub, and forgets it once the person deleted it', async (problem, sentence) => {
    gateway(gx.STATE_OPEN, gx.passKeyLost(problem))
    routes['POST /accounts/github/pass/forget'] = () => gx.PASS_NOT_FINISHED
    block()
    const row = await screen.findByTestId('ee-gh-app-triager')
    expect(row).toHaveTextContent(sentence)
    expect(row).toHaveTextContent('Delete the App on GitHub, then continue: it is created again.')
    expect(within(row).getByTestId('ee-gh-open-triager')).toHaveAttribute('href', `https://github.com/organizations/${gx.OWNER}/settings/apps/northwind-ee-triager`)
    await userEvent.click(within(row).getByRole('button', { name: 'I deleted it on GitHub: northwind-ee-triager' }))
    await waitFor(() => expect(calls('POST', '/accounts/github/pass/forget').map((c) => c[2])).toEqual([{ binding: gx.BINDING, role: 'triager' }]))
    await waitFor(() => expect(appRow('triager')).toHaveAttribute('data-state', 'not_finished'))
  })

  it.each([
    ['permissions_differ', 'northwind-ee-triager has more rights on GitHub than were asked for, so it is not used.'],
    ['app_refused', 'GitHub refuses northwind-ee-triager\'s own signature'],
  ])('a lost key that comes right by itself (%s) says so, and is looked at again', async (problem, sentence) => {
    gateway(gx.STATE_OPEN, gx.passKeyLost(problem))
    block()
    const row = await screen.findByTestId('ee-gh-app-triager')
    expect(row).toHaveTextContent(sentence)
    expect(row).toHaveTextContent('This clears by itself once it is put right on GitHub. If the App is gone there, say so here and it is created again.')
    expect(row).not.toHaveTextContent('Delete the App on GitHub, then continue')
    expect(pollEvery(gx.passKeyLost(problem).apps, null)).toBe(10_000)
    expect(pollEvery(gx.passKeyLost('store_failed').apps, null)).toBe(false)
  })

  it('a forget the gateway refuses is said, and the list is read again', async () => {
    gateway(gx.STATE_OPEN, gx.passKeyLost('store_failed'))
    routes['POST /accounts/github/pass/forget'] = new SetupApiError(409, 'app_in_use', '')
    block()
    await userEvent.click(await screen.findByRole('button', { name: /I deleted it on GitHub/ }))
    expect(await screen.findByTestId('ee-gh-error')).toHaveTextContent('This App is the account in use')
    await waitFor(() => expect(calls('GET', `/accounts/github/pass?binding=${gx.BINDING}`).length).toBeGreaterThan(1))
  })

  it.each([
    // No answer: the App most likely exists and its code may still be good, so the person is told to delete it now.
    ['exchange_failed', 'The one-time code could not be handed in to GitHub: it did not answer, or its answer said nothing about the code. No key arrived here. An App was most likely made, and which one is not known here. Delete the App on GitHub now, in your GitHub Apps: its code may still be good. Then press "I deleted it on GitHub": the App is created again when you continue.'],
    // Refused: the code is dead, and the App can be created again, whether one was found or not.
    ['exchange_refused', 'GitHub did not accept the one-time code, so no key arrived here; the code is no longer good. An App may have been made, and which one is not known here: if your GitHub Apps list northwind-ee-triager, delete it there. Then press "I deleted it on GitHub" (also when there was none): the App is created again when you continue.'],
  ])('a key lost before the App was known (%s) says what is known and links the list of Apps, not an App', async (problem, sentence) => {
    gateway(gx.STATE_OPEN, gx.passKeyLost(problem, false))
    block()
    const row = await screen.findByTestId('ee-gh-app-triager')
    expect(row).toHaveTextContent(sentence)
    expect(within(row).queryByTestId('ee-gh-open-triager')).toBeNull()
    expect(within(row).getByTestId('ee-gh-list-triager')).toHaveAttribute('href', gx.APPS_URL)
    expect(within(row).getByTestId('ee-gh-list-triager')).toHaveTextContent('Open your GitHub Apps')
    // Its own sentence says what to do: the general ones, which presume a known App, are not added.
    expect(row).not.toHaveTextContent(GITHUB_PASS.keyLostHow)
    expect(row).not.toHaveTextContent(GITHUB_PASS.keyLostHeals)
    expect(within(row).getByRole('button', { name: /I deleted it on GitHub/ })).toBeInTheDocument()
  })

  it.each([
    ['ignored', 'That return from GitHub changed nothing', 'This account is set by now, its App was created already, or its crew is gone. Nothing was stored.'],
    ['failed', 'GitHub sent you back, and the App cannot be used here', 'Its row below says why and what to do.'],
  ])('a return that ended with ?apps=%s is said once and taken out of the address', async (word, title, fix) => {
    window.history.replaceState(null, '', `/apps/issue-radar-ee?apps=${word}&binding=${gx.BINDING}&x=1`)
    // A failed return leaves a lost key in the pass: the notice points at its row.
    gateway(gx.STATE_OPEN, word === 'failed' ? gx.passKeyLost('store_failed') : gx.PASS_C2)
    block()
    const box = await screen.findByTestId('ee-gh-returned')
    expect(box).toHaveTextContent(title)
    expect(box).toHaveTextContent(fix)
    expect(window.location.search).toBe('?x=1')
  })

  it('a return that names this repository is said by its block; the repository is taken out of the address too', async () => {
    window.history.replaceState(null, '', `/apps/issue-radar-ee?apps=failed&binding=${gx.BINDING}`)
    gateway(gx.STATE_OPEN, gx.passKeyLost('store_failed'))
    block()
    expect(await screen.findByTestId('ee-gh-returned')).toHaveTextContent('GitHub sent you back, and the App cannot be used here')
    expect(window.location.search).toBe('')
  })

  it('"Its row below says why" is not said on a block that has no such row', async () => {
    window.history.replaceState(null, '', `/apps/issue-radar-ee?apps=failed&binding=${gx.BINDING}`)
    gateway(gx.STATE_OPEN, gx.PASS_C2)
    block()
    await screen.findByTestId('ee-gh-count')
    expect(screen.queryByTestId('ee-gh-returned')).toBeNull()
  })

  it('a forget that fails without a code of its own is not worded as a failed start', async () => {
    gateway(gx.STATE_OPEN, gx.passKeyLost('store_failed'))
    routes['POST /accounts/github/pass/forget'] = new SetupApiError(500, 'internal', '')
    block()
    await userEvent.click(await screen.findByRole('button', { name: /I deleted it on GitHub/ }))
    const box = await screen.findByTestId('ee-gh-error')
    expect(box).toHaveTextContent('What Issue Radar keeps about the App is unchanged. Try again.')
    expect(box).not.toHaveTextContent('could not be started')
  })

  it('a return that names another repository is not said by this one', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?apps=failed&binding=some-other-repository')
    gateway(gx.STATE_OPEN, gx.PASS_C2)
    block()
    await screen.findByTestId('ee-gh-count')
    expect(screen.queryByTestId('ee-gh-returned')).toBeNull()
  })

  describe('the shell, back from github.com', () => {
    const hook = (repos: typeof gx.REF[] | null | undefined) => {
      const c = new QueryClient({ defaultOptions: { queries: { retry: false } } })
      return renderHook((r: typeof repos) => useGithubReturn(r), { initialProps: repos, wrapper: ({ children }: { children: ReactNode }) => <QueryClientProvider client={c}>{children}</QueryClientProvider> })
    }
    const stored = () => Array.from({ length: localStorage.length }, (_, i) => localStorage.getItem(localStorage.key(i) ?? '')).join(' ')

    it('opens the settings of the repository the return names, and leaves the outcome to its block', async () => {
      window.history.replaceState(null, '', `/apps/issue-radar-ee?apps=failed&binding=${gx.BINDING}`)
      gateway(gx.STATE_OPEN, gx.passKeyLost('store_failed'))
      // The workspace waits while the repositories are read, and until the repository is known.
      const h = hook(undefined)
      expect(h.result.current.pending).toBe(true)
      h.rerender([gx.REF])
      await waitFor(() => expect(h.result.current.pending).toBe(false))
      expect(h.result.current.said).toBeNull()
      expect(window.location.search).toBe('')
      expect(stored()).toContain('"mainView":"settings"')
      expect(stored()).toContain(`"repo":"${gx.REF.repo}"`)
      // A shell mounted again in the same page load does not send the person there a second time.
      localStorage.clear()
      const again = hook([gx.REF])
      expect(again.result.current).toMatchObject({ pending: false, said: null })
      expect(localStorage.length).toBe(0)
      // Its block then says it, once.
      block()
      expect(await screen.findByTestId('ee-gh-returned')).toHaveTextContent('Its row below says why and what to do.')
    })

    it('under a shell, a return for another repository waits for that repository\'s block and no other takes it', async () => {
      window.history.replaceState(null, '', `/apps/issue-radar-ee?apps=failed&binding=${gx.BINDING}`)
      gateway(gx.STATE_OPEN, gx.PASS_C2)
      const h = hook([gx.REF])
      await waitFor(() => expect(h.result.current.pending).toBe(false))
      expect(takeReturnFor('some-other-repository')).toBeNull()
      expect(takeReturnFor(gx.BINDING)).toBe('failed')
      // Once.
      expect(takeReturnFor(gx.BINDING)).toBeNull()
    })

    it('says the outcome itself when the return names no repository, and a block opened afterwards does not', async () => {
      window.history.replaceState(null, '', '/apps/issue-radar-ee?apps=ignored')
      gateway(gx.STATE_OPEN, gx.PASS_C2)
      const h = hook([gx.REF])
      expect(h.result.current).toMatchObject({ pending: false, said: { word: 'ignored', where: 'unnamed' } })
      expect(calls('GET', '/repos/state')).toHaveLength(0)
      expect(localStorage.length).toBe(0)
      block()
      await screen.findByTestId('ee-gh-count')
      expect(screen.queryByTestId('ee-gh-returned')).toBeNull()
    })

    it('says "not connected here any more" only when both lists were read and the repository is in neither', async () => {
      window.history.replaceState(null, '', '/apps/issue-radar-ee?apps=failed&binding=gone')
      gateway(gx.STATE_OPEN, gx.PASS_C2)
      const h = hook([gx.REF])
      await waitFor(() => expect(h.result.current.said).toEqual({ word: 'failed', where: 'gone' }))
      expect(h.result.current.pending).toBe(false)
      expect(localStorage.length).toBe(0)
    })

    it.each([
      ['the state of the repositories', (): typeof gx.REF[] | null => { routes['GET /repos/state'] = new SetupApiError(500, 'internal', 'boom'); return [gx.REF] }],
      ['the list of repositories', (): typeof gx.REF[] | null => null],
    ])('%s could not be read: says so, claims nothing about the repository, and does not hang', async (_what, arrange) => {
      window.history.replaceState(null, '', `/apps/issue-radar-ee?apps=failed&binding=${gx.BINDING}`)
      gateway(gx.STATE_OPEN, gx.PASS_C2)
      const h = hook(arrange())
      await waitFor(() => expect(h.result.current.said).toEqual({ word: 'failed', where: 'unread' }))
      expect(h.result.current.pending).toBe(false)
      expect(localStorage.length).toBe(0)
    })

    it('words each outcome by what is known', () => {
      const say = GITHUB_PASS.returnedHere
      expect(say('failed', 'gone').fix).toBe('Its repository is not connected here any more. Look in your GitHub Apps, and delete the App if it is there.')
      expect(say('failed', 'unread').fix).toBe('Which repository it was for could not be read here. Open the settings of the repository you were creating Apps for: its row says why.')
      expect(say('failed', 'unnamed').fix).not.toContain('not connected')
      expect(say('ignored', 'gone').fix).toBe('The repository it was for is not connected here any more. Nothing was stored.')
      expect(say('ignored', 'unread').fix).toBe('Which repository it was for could not be read here. Nothing was stored.')
      expect(say('ignored', 'unnamed').fix).toContain('you are not signed in as its owner here, it came from another browser')
      // With a repository the return itself was good: only the causes that are left.
      expect(GITHUB_PASS.returned.ignored.fix).toBe('This account is set by now, its App was created already, or its crew is gone. Nothing was stored.')
    })

    it('does nothing on a page that was not sent back from GitHub', () => {
      gateway(gx.STATE_OPEN, gx.PASS_C2)
      const h = hook([gx.REF])
      expect(h.result.current).toMatchObject({ pending: false, said: null })
      expect(call).not.toHaveBeenCalled()
    })
  })

  it('any other word in the address is not shown', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?apps=<b>x</b>')
    gateway(gx.STATE_OPEN, gx.PASS_C2)
    block()
    await screen.findByTestId('ee-gh-count')
    expect(screen.queryByTestId('ee-gh-returned')).toBeNull()
  })
})

describe('view C3: an install the gateway refused', () => {
  it('says where each App is installed and what to change, with "Change on GitHub"; nothing claims it is installed', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C3)
    block()
    expect(await screen.findByTestId('ee-gh-count')).toHaveTextContent('4 of 4 created, 2 of 4 ready')
    expect(appRow('triager')).toHaveTextContent('Installed on all repositories of northwind-labs. It must reach only this one. On GitHub choose Only select repositories, pick web-checkout, press Save.')
    expect(appRow('merger')).toHaveTextContent('Installed on another repository: northwind-labs/docs-site. On GitHub pick web-checkout in place of it, press Save.')
    const first = screen.getByTestId('ee-gh-change-triager')
    expect(first).toHaveTextContent('Change on GitHub')
    expect(first).toHaveAttribute('href', 'https://github.com/apps/northwind-ee-triager/installations/new')
    expect(first.className).toContain('bg-accent')
    expect(screen.getByTestId('ee-gh-change-merger').className).not.toContain('bg-accent')
    expect(screen.getByTestId('ee-gh-refused-note')).toHaveTextContent('Until an App is installed on exactly this repository, Issue Radar does not use it and stores no installation for it.')
    // Every App exists: there is nothing left to create, so no button that would start one.
    expect(screen.queryByTestId('ee-gh-start')).toBeNull()
    expect(screen.queryByTestId('ee-gh-continue')).toBeNull()
  })

  it('waiting for an owner of the organization', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_OWNER)
    block()
    expect(await screen.findByTestId('ee-gh-app-triager')).toHaveTextContent('Waiting for an owner of northwind-labs to approve northwind-ee-triager. You are not an owner of the organization, so GitHub sent your install as a request. This page notices when it is approved.')
  })

  it('installed on this repository and another one', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_TWO_REPOS)
    block()
    expect(await screen.findByTestId('ee-gh-app-merger')).toHaveTextContent('Installed on 2 repositories: web-checkout, docs-site. It must reach only this one. On GitHub select only web-checkout, press Save.')
  })
})

describe('view C4 and a crew added later', () => {
  // The clock is pinned and the accounts were made 4 minutes before it: the fixture's own
  // time is the import time minus 10 minutes, which is yesterday in the first 10 minutes
  // after midnight (#155). Both ends of the day.
  it.each(['00:05', '23:55'])('done at %s UTC: the folded line says when and which Apps, and that nothing expires', async (hm) => {
    const now = new Date(`2026-11-20T${hm}:00Z`)
    vi.useFakeTimers({ toFake: ['Date'], now })
    try {
      const done = { ...gx.STATE_DONE.items[1], created_at: new Date(now.getTime() - 240_000).toISOString() }
      // #586: no crew without an account, else the Crews line is open and the pass is read for it.
      gateway({ ...gx.STATE_DONE, items: gx.STATE_DONE.items.map((i) => (i.key === 'role_accounts' ? done : i)) }, gx.PASS_C4, { binding: gx.GITHUB_BINDING_DONE, crews: [] })
      block()
      const accounts = await screen.findByTestId('ee-repo-line-role_accounts')
      await waitFor(() => expect(accounts).toHaveTextContent(/Created and installed today at \d\d:\d\d: northwind-ee-automation, northwind-ee-triager, northwind-ee-merger\. GitHub Apps renew their own tokens, so nothing expires\./))
      expect(accounts).not.toHaveTextContent('expire on')
      // Every account is set: the pass is not read at all.
      expect(calls('GET', `/accounts/github/pass?binding=${gx.BINDING}`)).toHaveLength(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('a crew added after the others: the crews line creates its App alone', async () => {
    gateway(gx.STATE_CREW_LATER, gx.PASS_CREW_LATER, { binding: gx.GITHUB_BINDING_DONE })
    routes['POST /accounts/github/pass'] = () => gx.started(gx.PASS_CREW_LATER, 'st_3')
    block()
    const crews = await screen.findByTestId('ee-repo-line-crews')
    await waitFor(() => expect(within(crews).getByTestId('ee-gh-count')).toHaveTextContent('0 of 1 created'))
    expect(crews).toHaveTextContent('Crew Epsilon has no account yet. On GitHub each is a GitHub App of its own.')
    expect(within(crews).queryByTestId('ee-gh-app-automation')).toBeNull()
    expect(within(crews).getByTestId('ee-gh-what')).toHaveTextContent('What you will see')
    expect(within(crews).getByTestId('ee-gh-what')).not.toHaveTextContent('times')
    expect(within(within(crews).getByTestId('ee-gh-paste')).getByTestId('ee-repo-crew-c_epsilon')).toBeInTheDocument()
    await userEvent.click(within(crews).getByRole('button', { name: /Create its App on GitHub/ }))
    await waitFor(() => expect(tab.location.replace).toHaveBeenCalledWith(FORM_PAGE))
  })
})

describe('#586: the desktop app, and a Crews line that is never done too early', () => {
  afterEach(() => { delete (window as unknown as { kirocrew?: unknown }).kirocrew })

  it('in the desktop app the one button opens this step in the browser; no tab, no "allow a new tab"', async () => {
    (window as unknown as { kirocrew?: unknown }).kirocrew = { isElectron: true, platform: 'darwin' }
    gateway(gx.STATE_CREW_LATER, gx.PASS_CREW_LATER, { binding: gx.GITHUB_BINDING_DONE })
    block()
    const crews = await screen.findByTestId('ee-repo-line-crews')
    const link = await within(crews).findByTestId('ee-gh-in-browser')
    expect(link).toHaveTextContent('Open this step in your browser')
    expect(link).toHaveAttribute('target', '_blank')
    const url = new URL(link.getAttribute('href')!)
    expect(url.origin).toBe(window.location.origin)
    expect(url.pathname).toBe('/apps/issue-radar-ee')
    expect(Object.fromEntries(url.searchParams)).toEqual({ setup: 'accounts', repo: `${gx.REF.owner}/${gx.REF.repo}`, host: 'github.com' })
    expect(within(crews).queryByRole('button', { name: /Create its App on GitHub/ })).toBeNull()
    expect(within(crews).getByTestId('ee-gh-in-browser-note')).toHaveTextContent('made in your own browser')
    const reads = calls('GET', READ.slice(4)).length
    await userEvent.click(link)
    // Back in the app the pass is read again by itself; this page opened nothing and started nothing.
    await waitFor(() => expect(calls('GET', READ.slice(4)).length).toBeGreaterThan(reads))
    expect(open).not.toHaveBeenCalled()
    expect(calls('POST', '/accounts/github/pass')).toHaveLength(0)
    expect(screen.queryByText(/Allow this page to open a new tab/)).toBeNull()
    // The Apps made in the browser show without a reload.
    routes[READ] = gx.PASS_C4
    await act(() => client.invalidateQueries({ queryKey: ['issue-radar-ee', 'setup', 'github-pass'] }))
    await waitFor(() => expect(within(screen.getByTestId('ee-repo-line-crews')).queryByTestId('ee-gh-in-browser')).toBeNull())
  })

  it('a crews read that fails with no earlier answer is not waited for; one that fails again keeps its answer', async () => {
    gateway(gx.STATE_DONE, gx.PASS_C4, { binding: gx.GITHUB_BINDING_DONE })
    api.crews.mockRejectedValue(new Error('down'))
    block()
    // No answer at all: the lines say what the stored state says, not "checking" for ever.
    await waitFor(() => expect(line('crews')).toHaveAttribute('data-state', 'done'))
    expect(line('role_accounts')).toHaveAttribute('data-state', 'done')
    // An answer that found a crew without an account stays when the next read fails.
    api.crews.mockResolvedValue({ crews: [gx.EPSILON] })
    await act(() => client.invalidateQueries({ queryKey: ['issue-radar-ee', 'crews'] }))
    await waitFor(() => expect(line('crews')).not.toHaveAttribute('data-state', 'done'))
    api.crews.mockRejectedValue(new Error('down again'))
    await act(() => client.refetchQueries({ queryKey: ['issue-radar-ee', 'crews'] }))
    await waitFor(() => expect(client.getQueryCache().findAll({ queryKey: ['issue-radar-ee', 'crews'] })
      .some((q) => q.state.status === 'error' && q.state.data !== undefined)).toBe(true))
    expect(line('crews')).not.toHaveAttribute('data-state', 'done')
    expect(screen.queryByRole('heading', { name: 'Set up and working' })).toBeNull()
  })

  it('while the bindings have not answered, the Accounts and Crews lines are checking and the block says so', async () => {
    gateway(gx.STATE_DONE, gx.PASS_C4, { binding: gx.GITHUB_BINDING_DONE, crews: [] })
    setup.bindings.mockImplementation(() => new Promise(() => undefined))
    block()
    expect(await screen.findByRole('heading', { name: 'Checking this repository' })).toBeInTheDocument()
    for (const key of ['role_accounts', 'crews']) {
      expect(line(key)).toHaveAttribute('data-state', 'checking')
      expect(line(key)).toHaveTextContent('Checking:')
      expect(within(line(key)).queryByRole('button')).toBeNull()
    }
    expect(screen.getByTestId('ee-repo-setup-badge')).not.toHaveTextContent('3 of 3')
  })

  it('with the pass answer delayed the Crews line is checking, with no tick, and never done with a crew without an account', async () => {
    let answer: (v: unknown) => void = () => undefined
    // The stored state says the crews are done; the live list has a crew the binding has no account for.
    gateway(gx.STATE_DONE, undefined, { binding: gx.GITHUB_BINDING_DONE })
    routes[READ] = () => new Promise((resolve) => { answer = resolve })
    block()
    await screen.findByTestId('ee-repo-line-crews')
    await waitFor(() => expect(screen.getByTestId('ee-repo-line-crews')).toHaveAttribute('data-state', 'checking'))
    expect(screen.getByTestId('ee-repo-line-crews')).toHaveTextContent('Checking:')
    expect(screen.getByTestId('ee-repo-line-crews')).not.toHaveTextContent('Done:')
    // The header reads the same lines: it checks too (the GPT review of !616, round 2).
    expect(screen.getByRole('heading', { name: 'Checking this repository' })).toBeInTheDocument()
    answer(gx.PASS_CREW_LATER)
    await waitFor(() => expect(screen.getByTestId('ee-repo-line-crews')).toHaveAttribute('data-state', 'todo'))
    expect(screen.queryByRole('heading', { name: 'Set up and working' })).toBeNull()
  })
})

describe('a gateway without the route, or a repository it has no pass for', () => {
  it.each([
    ['no such route', undefined],
    ['not on github.com', new SetupApiError(409, 'forge_unsupported', '')],
  ])('%s: the block shows the fields for the Apps, as before', async (_what, answer) => {
    gateway(gx.STATE_OPEN, answer)
    block()
    expect(await screen.findByTestId('ee-repo-role-automation')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-gh-count')).toBeNull()
    expect(screen.queryByTestId('ee-gh-start')).toBeNull()
    expect(await screen.findByTestId('ee-repo-crew-c_epsilon')).toBeInTheDocument()
  })
})

describe('the fields for Apps the person already has, and other code hosts', () => {
  it.each([
    ['partway', gx.PASS_C2], ['an install refused', gx.PASS_C3], ['a key lost', gx.passKeyLost('store_failed')], ['not finished', gx.PASS_NOT_FINISHED],
  ])('stay reachable %s', async (_what, pass) => {
    gateway(gx.STATE_OPEN, pass)
    block()
    const paste = await screen.findByTestId('ee-gh-paste')
    expect(within(paste).getByTestId('ee-repo-role-triager')).toBeInTheDocument()
    expect(within(paste).getByTestId('ee-repo-crew-c_epsilon')).toBeInTheDocument()
  })

  it('a GitLab repository never asks for a pass', async () => {
    gateway({ ...fx.VIEW2 }, gx.PASS_C1)
    setup.forges.mockResolvedValue({ forges: { [fx.FORGE_ID]: fx.FORGE_OPERATOR_ONLY } })
    setup.bindings.mockResolvedValue({ bindings: [fx.binding('northwind-storefront', 'northwind/storefront')] })
    wrap(<RepoSetupBlock repoRef={{ owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: fx.HOST }} />)
    expect(await screen.findByTestId('ee-repo-role-automation')).toBeInTheDocument()
    expect(call.mock.calls.some((c) => String(c[1]).includes('/accounts/github/'))).toBe(false)
    expect(screen.queryByTestId('ee-gh-count')).toBeNull()
  })

  it('a read that failed keeps what was known, says so, and is tried again', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C2)
    block()
    await screen.findByTestId('ee-gh-continue')
    routes[READ] = new SetupApiError(502, 'forge_error', '')
    expect(await screen.findByTestId('ee-gh-stale', {}, { timeout: 6000 })).toHaveTextContent('The last look at GitHub failed; this is what was known before.')
    expect(appRow('triager')).toHaveAttribute('data-state', 'waiting_install')
    routes[READ] = gx.PASS_C2
    await waitFor(() => expect(screen.queryByTestId('ee-gh-stale')).toBeNull(), { timeout: 14_000 })
  }, 25_000)
})

describe('what may be linked and sent, and the words', () => {
  it('links only https addresses on github.com', () => {
    expect(githubUrl('https://github.com/apps/x/installations/new')).toBe('https://github.com/apps/x/installations/new')
    for (const bad of [undefined, '', 'http://github.com/apps/x', 'https://github.com.example.net/x', 'https://evil.example/github.com', 'javascript:alert(1)']) {
      expect(githubUrl(bad)).toBeUndefined()
    }
  })

  it('the form page\'s address carries the binding and nothing else', () => {
    expect(formPageUrl('acme-factorycrew')).toBe('/api/apps/issue-radar-ee/accounts/github/form?binding=acme-factorycrew')
    expect(formPageUrl('a b&c=d#e')).toBe('/api/apps/issue-radar-ee/accounts/github/form?binding=a%20b%26c%3Dd%23e')
  })

  it('asks again often only while the person is on GitHub for an App, slowly while others must act, and stops', () => {
    const t0 = 1_000_000
    // Nothing created and no form out: nothing can change on GitHub.
    expect(pollEvery(gx.PASS_C1.apps, null)).toBe(false)
    // An App waits for its install.
    expect(pollEvery(gx.PASS_C2.apps, null)).toBe(3000)
    // An owner must approve; an install must be changed: slowly, never fast.
    expect(pollEvery(gx.PASS_OWNER.apps, null)).toBe(10_000)
    expect(pollEvery(gx.PASS_C3.apps, null)).toBe(10_000)
    // A form just went out: often for two minutes, slowly until GitHub's hour is over, then not at all.
    expect(pollEvery(gx.PASS_C1.apps, t0, t0 + 60_000)).toBe(3000)
    expect(pollEvery(gx.PASS_C1.apps, t0, t0 + 10 * 60_000)).toBe(10_000)
    expect(pollEvery(gx.PASS_C1.apps, t0, t0 + 61 * 60_000)).toBe(false)
    // Every App is set: done, whatever went out before.
    expect(pollEvery(gx.PASS_C4.apps, t0, t0 + 1000)).toBe(false)
  })

  it('names the line by its Apps, counts them, and has a sentence for every code of the routes', () => {
    expect(githubPassTitle([{ role: 'automation' }, { role: 'crew', crew: { name: 'Epsilon' } }])).toBe('Accounts for automation and crew Epsilon')
    expect(GITHUB_PASS.count(2, 1, 4)).toBe('2 of 4 created')
    expect(GITHUB_PASS.count(4, 4, 4)).toBe('4 of 4 created')
    expect(GITHUB_PASS.createButton(1)).toBe('Create the App on GitHub')
    const general = passErrorCopy('something_new').title
    for (const code of ['return_address_refused', 'github_app_unsupported', 'no_vault', 'forge_error', 'github_rate_limited', 'forge_unsupported', 'binding_not_found', 'app_in_use', 'app_not_found', 'popup_blocked', 'tab_closed', 'owner_only']) {
      expect(passErrorCopy(code).title).not.toBe(general)
    }
    expect(keyLostCopy(undefined, 'x')).toBe('x exists on GitHub and cannot be used here.')
    expect(keyLostCopy('key_missing', 'x')).toBe('x exists on GitHub, but its key is no longer stored here, so it cannot sign in.')
  })
})

describe('#687: what the count counts, why the wide right is there, and which steps the counter counts', () => {
  const withWorkflows = (p: GithubPass): GithubPass => ({
    ...p,
    apps: p.apps.map((a) => (a.role === 'crew' ? { ...a, permissions: `${a.permissions} · Workflows: Read and write` } : a)),
  })

  it('says the Apps are three for the roles plus one per crew, next to the count', async () => {
    gateway(gx.STATE_NO_CREW, { ...gx.PASS_C1, apps: gx.PASS_C1.apps.filter((a) => a.role !== 'crew'), total: 3 }, { crews: [] })
    block()
    expect(await screen.findByTestId('ee-gh-count')).toHaveTextContent('0 of 3 created')
    expect(screen.getByTestId('ee-gh-count-note')).toHaveTextContent('Three Apps for the roles, plus one per crew.')
  })

  it("gives one reason line under the merger's and the crew's Workflows right, and none to the others", async () => {
    gateway(gx.STATE_OPEN, withWorkflows(gx.PASS_C1))
    block()
    await screen.findByTestId('ee-gh-count')
    expect(screen.getByTestId('ee-gh-why-workflows-merger')).toHaveTextContent(GITHUB_PASS.workflowsWhy('merger'))
    expect(GITHUB_PASS.workflowsWhy('merger')).toBe('Why Workflows: Read and write: so the merger can merge a change to .github/workflows/.')
    expect(screen.getByTestId('ee-gh-why-workflows-crew:c_epsilon')).toHaveTextContent(GITHUB_PASS.workflowsWhy('crew'))
    expect(GITHUB_PASS.workflowsWhy('crew')).toMatch(/push a change to \.github\/workflows\/\. It still cannot merge\.$/)
    expect(screen.queryByTestId('ee-gh-why-workflows-triager')).toBeNull()
    expect(screen.queryByTestId('ee-gh-why-workflows-automation')).toBeNull()
  })

  it('drops the reason once the App exists', async () => {
    gateway(gx.STATE_DONE, withWorkflows(gx.PASS_C4), { binding: gx.GITHUB_BINDING_DONE })
    block()
    await screen.findByTestId('ee-repo-steps')
    expect(screen.queryByTestId('ee-gh-why-workflows-merger')).toBeNull()
  })

  it('names every step the counter counts, the done ones marked', async () => {
    gateway(gx.STATE_OPEN, gx.PASS_C1)
    block()
    const steps = await screen.findByTestId('ee-repo-steps')
    const { shownLines } = await import('../apps/issue-radar-ee/ee/RepoSetupBlock')
    const n = shownLines(gx.STATE_OPEN).length
    expect(screen.getByTestId('ee-repo-setup-badge')).toHaveTextContent(new RegExp(`of ${n} done`))
    expect(steps.textContent).toMatch(/^Steps: /)
    expect(steps.textContent!.split(', ')).toHaveLength(n)
    expect(steps).toHaveTextContent('Your account (done)')
    for (const name of ['Accounts', 'Crews', 'Access check', 'Who approves merges', 'Merging after approval']) expect(steps).toHaveTextContent(name)
  })
})

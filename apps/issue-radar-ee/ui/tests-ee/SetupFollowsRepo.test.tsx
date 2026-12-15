/**
 * Issue Radar EE (#688): the Setup page follows the repository selected in the rail and speaks
 * the code host's words; the settings rail offers "GitLab groups" only with a GitLab repository;
 * the rail's version is the installed app's.
 *
 *   - bindingForRepo — the selected repository's binding among two, on two code hosts.
 *   - SetupPage      — two repositories: it opens on the selected one; on GitHub step 4 leads
 *                      with the repository page and keeps the cards under "I already have Apps".
 *   - problemCopy    — GitHub words, and "Expected on GitHub Free" for the approval rule.
 *   - SettingsSection — no "GitLab groups" item on a gateway with GitHub repositories only.
 *   - useAppVersion  — the number `GET /setup/app` answers.
 */
import { act, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { Binding, Forge, SetupCheck } from '../apps/issue-radar-ee/ee/setupTypes'

const setup = {
  check: vi.fn(), shims: vi.fn(), installShims: vi.fn(), forges: vi.fn(), putForge: vi.fn(),
  credentials: vi.fn(), storeSecret: vi.fn(), putGithubApp: vi.fn(), verifyCredential: vi.fn(),
  bindings: vi.fn(), putBinding: vi.fn(), verifyBinding: vi.fn(), deleteCredential: vi.fn(),
  steps: vi.fn(), runStep: vi.fn(), stepRuns: vi.fn(), gateway: vi.fn(), setGateway: vi.fn(),
  appVersion: vi.fn(),
}
const api = { crews: vi.fn(), actingAs: vi.fn(), repos: vi.fn(), wakeCrew: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api,
  eeSetupApi: setup,
}))
const context = { repos: [] as { owner: string; repo: string; provider?: 'github' | 'gitlab'; host?: string }[] }
vi.mock('../apps/issue-radar-ee/context', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/context')>()),
  useIssueRadar: () => ({
    repos: context.repos, mainView: 'settings', settingsTarget: { kind: 'general', anchor: 'account' },
    openSettings: vi.fn(), onAddRepo: vi.fn(),
  }),
}))
vi.mock('../apps/issue-radar-ee/ee/RepoStateMark', () => ({ default: () => null }))
vi.mock('../apps/issue-radar-ee/ee/AccountsPage', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/ee/AccountsPage')>()),
  AccountsMark: () => null,
}))

const SetupModule = await import('../apps/issue-radar-ee/ee/SetupPage')
const SetupPage = SetupModule.default
const { bindingForRepo } = SetupModule
const { problemCopy, inHostWords } = await import('../apps/issue-radar-ee/ee/setupCopy')
const SettingsSection = (await import('../apps/issue-radar-ee/components/SettingsSection')).default
const { useAppVersion, resetAppVersion } = await import('../apps/issue-radar-ee/ee/appVersion')
const { gitlabGroupsShown } = await import('../apps/issue-radar-ee/ee/gitlabGroupsShown')
const { saveActiveRepo } = await import('../apps/issue-radar-ee/lib/format')

function client() {
  return new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
}
function wrap(node: ReactNode) {
  return render(<QueryClientProvider client={client()}>{node}</QueryClientProvider>)
}

const CHECK: SetupCheck = {
  core: { version: '0.14.0', install: 'pipx', agent_routes: true, core_patch: 'applied' },
  app: { trusted: true, version: '0.1.5' },
  tools: { git: '/usr/bin/git', git_version: '2.39.5', glab: null, gh: '/usr/bin/gh' },
  shims: { available: true, installed: true, first_on_path: true },
  roles: { problem: null, forges: {} },
  problems: [],
  ok: true,
}
// The GitHub code host's id sorts after the GitLab one, so the first code host (the page's choice
// before #688) is the abandoned GitLab repository, not the selected one (review of !735).
const FORGES: Record<string, Forge> = {
  'gitlab-old': { kind: 'gitlab', host: 'gitlab.example.test', roles: {}, fallback: 'none' },
  'z-github': { kind: 'github', host: 'github.com', roles: {}, fallback: 'none' },
}
const BINDINGS: Binding[] = [
  { id: 'abandoned', forge: 'gitlab-old', project: 'group/abandoned', roles: {}, crews: {}, connected: true },
  { id: 'chosen', forge: 'z-github', project: 'acme/chosen', roles: {}, crews: {}, connected: true },
]

function gateway() {
  setup.check.mockResolvedValue(CHECK)
  setup.shims.mockResolvedValue(CHECK.shims)
  setup.forges.mockResolvedValue({ forges: FORGES })
  setup.credentials.mockResolvedValue({ credentials: [] })
  setup.bindings.mockResolvedValue({ bindings: BINDINGS })
  setup.steps.mockResolvedValue({ steps: [] })
  setup.gateway.mockResolvedValue({ merges: 0, problem: null })
  api.crews.mockResolvedValue({ crews: [] })
  api.actingAs.mockResolvedValue({ per_role: true, tracker: '', you: { code_host: 'ada' }, background: { code_host: 'bot' }, merge: { code_host: 'merger' }, crews: {} })
}

beforeEach(() => {
  for (const f of [...Object.values(setup), ...Object.values(api)]) f.mockReset()
  localStorage.clear()
  resetAppVersion()
})

describe('bindingForRepo', () => {
  it("finds the selected repository's binding by project, kind and host", () => {
    expect(bindingForRepo({ owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' }, FORGES, BINDINGS)?.id).toBe('chosen')
    expect(bindingForRepo({ owner: 'group', repo: 'abandoned', provider: 'gitlab', host: 'gitlab.example.test' }, FORGES, BINDINGS)?.id).toBe('abandoned')
    // The same path on another code host is another repository.
    expect(bindingForRepo({ owner: 'acme', repo: 'chosen', provider: 'gitlab', host: 'gitlab.example.test' }, FORGES, BINDINGS)).toBeUndefined()
    expect(bindingForRepo(null, FORGES, BINDINGS)).toBeUndefined()
  })
})

describe('SetupPage with two repositories', () => {
  it('opens on the repository selected in the rail, not on the first one', async () => {
    gateway()
    saveActiveRepo({ owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' })
    wrap(<SetupPage />)
    const roles = await screen.findByTestId('ee-setup-roles')
    await waitFor(() => expect(within(roles).getByText(/One login per role on github\.com/)).toBeInTheDocument())
    expect(within(roles).queryByText(/gitlab\.example\.test/)).toBeNull()
    expect((screen.getByTestId('ee-binding-pick') as HTMLSelectElement).value).toBe('chosen')
  })

  it('on GitHub leads step 4 with the repository page and keeps the cards under "I already have Apps"', async () => {
    gateway()
    saveActiveRepo({ owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' })
    wrap(<SetupPage />)
    const apps = await screen.findByTestId('ee-setup-github-apps')
    // The button comes once the selected binding is picked, after the bindings load.
    const open = await within(apps).findByTestId('ee-setup-github-apps-open')
    expect(open).toHaveTextContent("Go to acme/chosen's settings here to create its GitHub Apps")
    expect(within(apps).getByTestId('ee-setup-github-apps-back')).toHaveTextContent('Back here: Settings → Setup.')
    const have = within(apps).getByTestId('ee-setup-github-apps-have')
    expect(have.tagName).toBe('DETAILS')
    expect(have).not.toHaveAttribute('open')
    expect(within(have).getByText('I already have Apps')).toBeInTheDocument()
    expect(within(have).getByTestId('ee-role-merger')).toBeInTheDocument()
    // Your own token is no App, and step 5 needs it: its card is outside the disclosure.
    const own = within(apps).getByTestId('ee-role-operator')
    expect(have).not.toContainElement(own)
    // The button comes before the cards.
    expect(open.compareDocumentPosition(have) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('on GitLab keeps step 4 as it was', async () => {
    gateway()
    saveActiveRepo({ owner: 'group', repo: 'abandoned', provider: 'gitlab', host: 'gitlab.example.test' })
    wrap(<SetupPage />)
    const roles = await screen.findByTestId('ee-setup-roles')
    await waitFor(() => expect(within(roles).getByText(/One login per role on gitlab\.example\.test/)).toBeInTheDocument())
    expect(screen.queryByTestId('ee-setup-github-apps')).toBeNull()
  })
})

describe('SetupPage: review of !735', () => {
  it('picks the selected one of two bindings on one GitHub code host, and its warning in GitHub words', async () => {
    gateway()
    setup.bindings.mockResolvedValue({ bindings: [
      { id: 'first', forge: 'z-github', project: 'acme/first', roles: {}, crews: {}, connected: true },
      { id: 'second', forge: 'z-github', project: 'acme/second', roles: {}, crews: {}, connected: true },
    ] })
    setup.check.mockResolvedValue({ ...CHECK, warnings: [{ code: 'forge_gate_missing', role: 'merger', where: 'acme/second', where_kind: 'repository' }] })
    saveActiveRepo({ owner: 'acme', repo: 'second', provider: 'github', host: 'github.com' })
    wrap(<SetupPage />)
    await waitFor(() => expect((screen.getByTestId('ee-binding-pick') as HTMLSelectElement).value).toBe('second'))
    expect(screen.getByTestId('ee-setup-github-apps-open')).toHaveTextContent("Go to acme/second's settings here")
    const warning = await screen.findByTestId('ee-setup-check-warnings')
    expect(warning).toHaveTextContent(/Fix: Expected on GitHub Free with a private repository/)
  })

  it('the step 4 button opens the repository settings here and leaves Setup', async () => {
    gateway()
    saveActiveRepo({ owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' })
    const onDone = vi.fn()
    wrap(<SetupPage onDone={onDone} />)
    fireEvent.click(await screen.findByTestId('ee-setup-github-apps-open'))
    expect(onDone).toHaveBeenCalledTimes(1)
    const ui = JSON.parse(localStorage.getItem('kc:issue-radar:ui-state') ?? '{}')
    expect(ui.mainView).toBe('settings')
    expect(ui.settingsTarget).toEqual({ kind: 'repo', owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' })
    expect(JSON.parse(localStorage.getItem('kc:issue-radar:active-repo') ?? '{}')).toMatchObject({ owner: 'acme', repo: 'chosen' })
  })

  it('speaks of both hosts when two of them hold the warned path', async () => {
    gateway()
    setup.bindings.mockResolvedValue({ bindings: [
      { id: 'gl', forge: 'gitlab-old', project: 'acme/same', roles: {}, crews: {}, connected: true },
      { id: 'gh', forge: 'z-github', project: 'acme/same', roles: {}, crews: {}, connected: true },
    ] })
    setup.check.mockResolvedValue({ ...CHECK, warnings: [{ code: 'forge_gate_missing', role: 'merger', where: 'acme/same', where_kind: 'repository' }] })
    wrap(<SetupPage />)
    const warning = await screen.findByTestId('ee-setup-check-warnings')
    expect(warning).toHaveTextContent(problemCopy('forge_gate_missing').fix)
    expect(warning).not.toHaveTextContent(/GitHub Free/)
  })

  it('takes the first code host when the bindings cannot be read', async () => {
    gateway()
    setup.bindings.mockRejectedValue(new Error('bindings down'))
    saveActiveRepo({ owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' })
    wrap(<SetupPage />)
    const roles = await screen.findByTestId('ee-setup-roles')
    // The first code host by id (gitlab-old sorts before z-github), as before #688.
    await waitFor(() => expect(within(roles).getByText(/One login per role on gitlab\.example\.test/)).toBeInTheDocument())
    expect(within(roles).queryByText('Add the code host first.')).toBeNull()
  })
})

describe('problemCopy in the code host\'s words', () => {
  it('says the approval rule is expected missing on GitHub Free', () => {
    expect(problemCopy('forge_gate_missing', undefined, undefined, 'github').fix).toMatch(/^Expected on GitHub Free with a private repository/)
    expect(problemCopy('forge_gate_unverified', undefined, undefined, 'github').title).toMatch(/GitHub/)
    expect(problemCopy('forge_gate_missing', undefined, undefined, 'gitlab').fix).not.toMatch(/GitHub/)
  })

  it('says pull request on GitHub and keeps one half of a two-host fix', () => {
    expect(problemCopy('merger_not_on_gateway', undefined, undefined, 'github').fix).toMatch(/approved pull requests wait/)
    expect(problemCopy('merger_not_on_gateway', undefined, undefined, 'gitlab').fix).toMatch(/approved merge requests wait/)
    expect(inHostWords('GitLab: lower its role. GitHub: give it Write.', 'github')).toBe('give it Write.')
    expect(inHostWords('GitLab: lower its role. GitHub: give it Write.', 'gitlab')).toBe('lower its role.')
  })
})

describe('gitlabGroupsShown', () => {
  it('shows with a GitLab repository, a followed group, or opened at the section', () => {
    const github = [{ provider: 'github' }]
    expect(gitlabGroupsShown(github, 0, false)).toBe(false)
    expect(gitlabGroupsShown([...github, { provider: 'gitlab' }], 0, false)).toBe(true)
    expect(gitlabGroupsShown(github, 1, false)).toBe(true)   // the only place to unfollow it
    expect(gitlabGroupsShown(github, 0, true)).toBe(true)    // Review requests links straight here
  })
})

describe('SettingsSection', () => {
  it('offers no "GitLab groups" item on a gateway with GitHub repositories only', () => {
    context.repos = [{ owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' }]
    wrap(<SettingsSection />)
    expect(screen.queryByText(/GitLab groups/i)).toBeNull()
  })

  it('keeps it on a GitHub-only gateway while a group is followed', () => {
    context.repos = [{ owner: 'acme', repo: 'chosen', provider: 'github', host: 'github.com' }]
    const c = client()
    c.setQueryData(['issue-radar-ee', 'gitlab-groups'], [{ host: 'gitlab.example.test', path: 'team' }])
    render(<QueryClientProvider client={c}><SettingsSection /></QueryClientProvider>)
    expect(screen.getByText(/GitLab groups/i)).toBeInTheDocument()
  })

  it('offers it with a GitLab repository', () => {
    context.repos = [{ owner: 'acme', repo: 'chosen', provider: 'github' }, { owner: 'g', repo: 'r', provider: 'gitlab', host: 'gitlab.example.test' }]
    wrap(<SettingsSection />)
    expect(screen.getByText(/GitLab groups/i)).toBeInTheDocument()
  })
})

describe('useAppVersion', () => {
  it("is the installed app's version, not a constant", async () => {
    setup.appVersion.mockResolvedValue({ version: '0.1.5' })
    const { result } = renderHook(() => useAppVersion())   // no query client: the rail renders without one
    await waitFor(() => expect(result.current).toBe('0.1.5'))
  })

  it('shows no number when the read fails', async () => {
    setup.appVersion.mockRejectedValue(new Error('owner_only'))
    const { result } = renderHook(() => useAppVersion())
    await waitFor(() => expect(setup.appVersion).toHaveBeenCalled())
    await act(async () => { await new Promise((r) => setTimeout(r, 0)) })   // the rejection settles
    expect(result.current).toBe('')
  })
})

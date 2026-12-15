/**
 * #651: the release notice stands in the app's frame (`EeShell`), above whatever view is open,
 * once, so the bell's note, which opens the app's address, always shows it.
 *
 *   - with a version offered, the notice is on the Overview, the issue list, an issue's page,
 *     Crews and Settings, once on each; the Overview draws no notice of its own
 *   - the app's address mounts the shell (`ee/entry.tsx`), which shows the notice
 *   - Update and Later work on a page other than the Overview
 *   - no file but the shell draws the notice
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'

const setup = { releaseNotice: vi.fn(), releaseCheck: vi.fn(), releaseLater: vi.fn(), releaseUpdate: vi.fn(), gateway: vi.fn() }
const api = { repos: vi.fn(), crew: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, eeSetupApi: { ...real.eeSetupApi, ...setup }, issueRadarApi: { ...real.issueRadarApi, ...api } }
})
vi.mock('../apps/issue-radar-ee/ee/factoryStart', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/ee/factoryStart')>()
  return { ...real, factoryStartApi: { ...real.factoryStartApi, here: async () => ({ factory: false }) } }
})
vi.mock('../apps/issue-radar-ee/ee/NeedsYouPanel', () => ({
  default: () => <div data-testid="needs-you-stub" />,
  NeedYouTile: () => <div data-testid="need-you-tile-stub" />,
  useInProgressTile: () => ({ count: 0, line: '' }),
  WeekTiles: () => null,
}))
vi.mock('../apps/issue-radar-ee/ee/SetupPage', () => ({ default: () => <div data-testid="setup-page" /> }))
vi.mock('../apps/issue-radar-ee/pipeline/views/GlobalPipelineView', () => ({ default: () => <div /> }))
vi.mock('../apps/issue-radar-ee/pipeline/views/PipelineView', () => ({ default: () => <div /> }))
vi.mock('../store', async (importOriginal) => ({ ...(await importOriginal<object>()), useAppDispatch: () => vi.fn() }))
vi.mock('../apps/issue-radar-ee/ee/store', () => ({ useAppDispatch: () => vi.fn() }))
vi.mock('../apps/issue-radar-ee/ee/router', () => ({ useNavigate: () => vi.fn() }))
const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))

// The views under the frame: the real Overview (it drew the notice before #651) and the crew
// list; the issue list, an issue's page and Settings never drew it, so a stand-in names each.
const page = { view: 'overview' }
vi.mock('../apps/issue-radar-ee/IssueRadarPage', async () => {
  const OverviewView = (await import('../apps/issue-radar-ee/views/OverviewView')).default
  const CrewList = (await import('../apps/issue-radar-ee/components/CrewList')).default
  const views: Record<string, () => JSX.Element> = {
    overview: () => <OverviewView />,
    issues: () => <div data-testid="view-issues" />,
    issue: () => <div data-testid="view-issue" />,
    crews: () => <CrewList onCreate={() => {}} />,
    settings: () => <div data-testid="view-settings" />,
  }
  return { default: () => <div data-testid="workspace">{views[page.view]()}</div> }
})

const EeShell = (await import('../apps/issue-radar-ee/ee/EeShell')).default

const REPO = { owner: 'o', repo: 'r', provider: 'gitlab' as const, host: 'gitlab.example.com' }
const OFFERED = {
  state: 'offered', checked_at: '2026-12-03T06:00:00Z', installed: 'v0.4.0', version: 'v0.5.0',
  sha256: 'a'.repeat(64), kirocrew: '0.14.0', core: '0.14.0',
  channel: 'https://gitlab.example.com/api/v4/projects/7/packages/generic/kirocrew-factory',
  bundle_url: 'https://gitlab.example.com/api/v4/projects/7/packages/generic/kirocrew-factory/v0.5.0/kirocrew-factory-bbbbbbbbbbbb.zip',
  changed: ['### AI review', '', '- The review reads the rules first.'], changed_cut: false, release_url: null, repository: null,
  note_error: null, error: null, phrase: 'upgrade my factory gateway to <zip>', first_gateway: false, update: null,
}
const crew = { schema: 1, id: 'c_0000000a', name: 'Andromeda', avatar_seed: 'Andromeda', avatar_variant: 2,
  agent: 'kirocrew', model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: false, auto_merge: false,
  unattended: false, max_open: 3, worktree_root: '', slot_key: '', enabled: true, paused_reason: '',
  created_at: '2026-08-01T00:00:00Z', retired_at: null }

function shell(Root: () => JSX.Element = EeShell) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}><MemoryRouter><Root /></MemoryRouter></QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
  page.view = 'overview'
  api.repos.mockResolvedValue({ repos: [REPO] })
  api.crew.mockResolvedValue({ crew, items: [], events: [], counts: { open: 0 } })
  setup.releaseNotice.mockResolvedValue(OFFERED)
  setup.gateway.mockResolvedValue({ merges: 0, problem: null, stopped: false, finishing: 0, hard_stop: true })
  ctx.value = {
    active: REPO, repos: [REPO], refreshing: false, refresh: vi.fn(), issues: [], sortedRepoLabels: [],
    countByLabel: new Map(), needsTriage: () => false, repoLabels: [], openIssues: vi.fn(), setStateFilter: vi.fn(),
    clearFilters: vi.fn(), toggleLabel: vi.fn(), setQuery: vi.fn(),
    crews: [{ ...crew, status: 'idle' }], crewsLoading: false, crewsError: null,
    crewView: { kind: 'crew', id: 'c_0000000a' }, setCrewView: vi.fn(),
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    crewFilter: 'all', setCrewFilter: vi.fn(), crewSortKey: 'status', crewSortDir: 'asc',
    refreshPrefs: { listPollMs: 60_000, detailPollMs: 15_000, staleTimeMs: 30_000, pollInBackground: false, prefetchPulls: false },
    setRetiredCrew: vi.fn(), openSettings: vi.fn(), onAddRepo: vi.fn(),
  }
})

describe('the release notice in the frame (#651)', () => {
  it.each([
    ['the Overview', 'overview', 'ee-gateway-stop'],
    ['the issue list', 'issues', 'view-issues'],
    ["an issue's page", 'issue', 'view-issue'],
    ['Crews', 'crews', 'crew-roster'],
    ['Settings', 'settings', 'view-settings'],
  ])('stands once above %s', async (_name, view, mark) => {
    page.view = view
    shell()
    await screen.findByTestId(mark)
    expect(await screen.findAllByTestId('ee-release-offered')).toHaveLength(1)
    // Above the view, not inside it.
    expect(screen.getByTestId('workspace')).not.toContainElement(screen.getByTestId('ee-release-offered'))
    expect(screen.getByTestId('ee-release-frame').compareDocumentPosition(screen.getByTestId('workspace')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("is on the page the app's address opens, which the bell's note carries", async () => {
    // The host mounts the bundle's entry at /apps/issue-radar-ee (backend app_page.PAGE), on the
    // view the person left open, here an issue's page.
    page.view = 'issue'
    const entry = (await import('../apps/issue-radar-ee/ee/entry')).default
    expect(entry).toBe(EeShell)
    shell(entry)
    expect(await screen.findAllByTestId('ee-release-offered')).toHaveLength(1)
  })

  it('Update and Later work on a page other than the Overview', async () => {
    page.view = 'issue'
    setup.releaseUpdate.mockResolvedValue({ ...OFFERED, update: { to: 'v0.5.0', from: 'v0.4.0', result: null, lines: [], kind: 'updating', step: 'unpack' } })
    const view = shell()
    await userEvent.click(await screen.findByTestId('ee-release-update'))
    await userEvent.click(await screen.findByTestId('ee-release-mode-now'))
    expect(setup.releaseUpdate).toHaveBeenCalledWith({ mode: 'now' })
    expect(await screen.findByTestId('ee-release-update-updating')).toBeInTheDocument()
    view.unmount()
    setup.releaseLater.mockResolvedValue({ ...OFFERED, state: 'later' })
    shell()
    await userEvent.click(await screen.findByTestId('ee-release-later'))
    await waitFor(() => { expect(screen.queryByTestId('ee-release-frame')).toBeNull() })
    expect(screen.getByTestId('view-issue')).toBeInTheDocument()
  })

  it('is drawn by the shell alone', () => {
    const sources = import.meta.glob('../apps/issue-radar-ee/**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })
    expect(Object.keys(sources).length).toBeGreaterThan(100)
    const drawing = Object.entries(sources).filter(([, text]) => /<ReleaseNotice\s*\/>/.test(String(text))).map(([path]) => path)
    expect(drawing).toEqual(['../apps/issue-radar-ee/ee/EeShell.tsx'])
  })
})

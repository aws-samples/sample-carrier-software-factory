/**
 * #166 (docs/designs/gateway-stop.md, done-check test 10): Stop, Hard stop and
 * Resume for the factory on this gateway.
 *
 *   - the buttons: Stop and Hard stop while running, Resume while stopped; Hard stop
 *     asks once and is hidden when the core cannot end a turn (`hard_stop: false`)
 *   - the stopped line, with its count, on each screen of decision 8: the Overview,
 *     the crew list, a crew's page, the Pipeline board and the setup page's
 *     "This gateway" block
 *   - Wake now and Run now say the factory is stopped
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import type { ReactNode } from 'react'

const setup = { gateway: vi.fn(), setGateway: vi.fn() }
const api = { wakeCrew: vi.fn(), crew: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, eeSetupApi: { ...real.eeSetupApi, ...setup }, issueRadarApi: { ...real.issueRadarApi, ...api } }
})
// The screens around the line: only the line is under test here.
vi.mock('../apps/issue-radar-ee/ee/NeedsYouPanel', () => ({
  default: () => <div data-testid="needs-you-stub" />,
  NeedYouTile: () => <div data-testid="need-you-tile-stub" />,
  useInProgressTile: () => ({ count: 0, line: '' }),
  WeekTiles: () => null,
}))
vi.mock('../apps/issue-radar-ee/pipeline/views/GlobalPipelineView', () => ({ default: () => <div /> }))
vi.mock('../apps/issue-radar-ee/pipeline/views/PipelineView', () => ({ default: () => <div /> }))
vi.mock('../store', async (importOriginal) => ({ ...(await importOriginal<object>()), useAppDispatch: () => vi.fn() }))
const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))

const { default: GatewayStopButtons } = await import('../apps/issue-radar-ee/ee/GatewayStopButtons')
const { default: GatewayStoppedLine } = await import('../apps/issue-radar-ee/ee/GatewayStoppedLine')
const { GatewayBlock } = await import('../apps/issue-radar-ee/ee/SetupPage')
const { default: WakeNowButton } = await import('../apps/issue-radar-ee/ee/WakeNowButton')
const { outcomeBadge } = await import('../apps/issue-radar-ee/ee/StepsPanel')
const { problemCopy, knownProblemCodes } = await import('../apps/issue-radar-ee/ee/setupCopy')
const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const OverviewView = (await import('../apps/issue-radar-ee/views/OverviewView')).default
const CrewList = (await import('../apps/issue-radar-ee/components/CrewList')).default
const CrewPageView = (await import('../apps/issue-radar-ee/views/CrewPageView')).default
const PipelineDashboardView = (await import('../apps/issue-radar-ee/views/PipelineDashboardView')).default

const RUNNING = { merges: 0, problem: null, file: '/gw/gateway-switches.json', written: true,
  stopped: false, stopped_by: null, stopped_at: null, finishing: 0, hard_stop: true }
const STOPPED = { ...RUNNING, stopped: true, stopped_by: 'ada via dashboard', stopped_at: '2026-11-20T15:00:00Z', finishing: 2 }

const crew = (over: Record<string, unknown> = {}) => ({
  schema: 1, id: 'c_0000000a', name: 'Andromeda', avatar_seed: 'Andromeda', avatar_variant: 2,
  agent: 'kirocrew', model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: false, auto_merge: false,
  unattended: false, max_open: 3, worktree_root: '', slot_key: '', enabled: true, paused_reason: '',
  created_at: '2026-08-01T00:00:00Z', retired_at: null, ...over,
})

function wrap(node: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}><MemoryRouter>{node}</MemoryRouter></QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
  setup.gateway.mockResolvedValue(RUNNING)
  setup.setGateway.mockImplementation(async (body: { stopped?: boolean }) => (body.stopped ? STOPPED : RUNNING))
  api.crew.mockResolvedValue({ crew: crew(), items: [], events: [], counts: { open: 0 } })
  ctx.value = {
    active: { owner: 'o', repo: 'r', provider: 'gitlab', host: 'gitlab.example.com' },
    repos: [{ owner: 'o', repo: 'r', provider: 'gitlab', host: 'gitlab.example.com' }],
    refreshing: false, refresh: vi.fn(), issues: [], sortedRepoLabels: [], countByLabel: new Map(),
    needsTriage: () => false, repoLabels: [], openIssues: vi.fn(), setStateFilter: vi.fn(), clearFilters: vi.fn(),
    toggleLabel: vi.fn(), setQuery: vi.fn(),
    crews: [{ ...crew(), status: 'idle' }], crewsLoading: false, crewsError: null,
    crewView: { kind: 'crew', id: 'c_0000000a' }, setCrewView: vi.fn(),
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    crewFilter: 'all', setCrewFilter: vi.fn(), crewSortKey: 'status', crewSortDir: 'asc',
    refreshPrefs: { listPollMs: 60_000, detailPollMs: 15_000, staleTimeMs: 30_000, pollInBackground: false, prefetchPulls: false },
    setRetiredCrew: vi.fn(),
  }
})

describe('Stop, Hard stop and Resume (#166), shown as Pause, Force pause and Resume (#575)', () => {
  it('shows Stop and Hard stop on the Overview while running, and Resume while stopped', async () => {
    const view = wrap(<OverviewView />)
    expect(await screen.findByTestId('ee-gateway-stop')).toHaveTextContent('Pause')
    expect(screen.getByTestId('ee-gateway-hard-stop')).toHaveTextContent('Force pause')
    expect(screen.queryByTestId('ee-gateway-resume')).toBeNull()
    expect(screen.queryByTestId('ee-gateway-stopped')).toBeNull()
    view.unmount()
    setup.gateway.mockResolvedValue(STOPPED)
    wrap(<OverviewView />)
    expect(await screen.findByTestId('ee-gateway-resume')).toHaveTextContent('Resume')
    expect(screen.queryByTestId('ee-gateway-stop')).toBeNull()
    expect(screen.getAllByTestId('ee-gateway-resume')).toHaveLength(1)
  })

  it('stops with one press and resumes with one press', async () => {
    wrap(<GatewayStopButtons />)
    const stop = await screen.findByTestId('ee-gateway-stop')
    setup.gateway.mockResolvedValue(STOPPED) // what the gateway reads after the press
    await userEvent.click(stop)
    await waitFor(() => expect(setup.setGateway).toHaveBeenCalledWith({ stopped: true }))
    await userEvent.click(await screen.findByTestId('ee-gateway-resume'))
    await waitFor(() => expect(setup.setGateway).toHaveBeenLastCalledWith({ stopped: false }))
  })

  it('asks once before Hard stop, and a cancel sends nothing', async () => {
    wrap(<GatewayStopButtons />)
    await userEvent.click(await screen.findByTestId('ee-gateway-hard-stop'))
    const ask = await screen.findByRole('dialog')
    expect(ask).toHaveTextContent('End every running crew turn now? Their work in the folders stays.')
    await userEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
    expect(setup.setGateway).not.toHaveBeenCalled()
    await userEvent.click(screen.getByTestId('ee-gateway-hard-stop'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Force pause' }))
    await waitFor(() => expect(setup.setGateway).toHaveBeenCalledTimes(1))
    expect(setup.setGateway).toHaveBeenCalledWith({ stopped: true, hard: true })
  })

  it('hides Hard stop when the core cannot end a turn', async () => {
    setup.gateway.mockResolvedValue({ ...RUNNING, hard_stop: false })
    wrap(<GatewayStopButtons />)
    expect(await screen.findByTestId('ee-gateway-stop')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-gateway-hard-stop')).toBeNull()
  })

  it('shows nothing on a backend without Stop', async () => {
    setup.gateway.mockResolvedValue({ merges: 0, problem: null })
    wrap(<><GatewayStopButtons /><GatewayStoppedLine /></>)
    await waitFor(() => expect(setup.gateway).toHaveBeenCalled())
    expect(screen.queryByTestId('ee-gateway-stop-buttons')).toBeNull()
    expect(screen.queryByTestId('ee-gateway-stopped')).toBeNull()
  })

  it('says who stopped it, when, and what is still finishing', async () => {
    setup.gateway.mockResolvedValue(STOPPED)
    wrap(<GatewayStoppedLine />)
    const line = await screen.findByTestId('ee-gateway-stopped')
    expect(line).toHaveTextContent('The factory is paused on this gateway by ada on the dashboard at')
    expect(line).toHaveTextContent('2 still finishing.')
    expect(within(line).getByTestId('ee-gateway-resume')).toBeInTheDocument()
  })

  it.each([
    ['the Overview', () => <OverviewView />],
    ['the crew list', () => <CrewList onCreate={() => {}} />],
    ["a crew's page", () => <CrewPageView crewId="c_0000000a" />],
    ['the Pipeline board', () => <PipelineDashboardView />],
    ['the setup page', () => <GatewayBlock onChanged={() => {}} />],
  ])('shows the stopped line with its count on %s', async (_name, view) => {
    setup.gateway.mockResolvedValue(STOPPED)
    wrap(view())
    const line = await screen.findByTestId('ee-gateway-stopped')
    expect(line).toHaveTextContent('2 still finishing.')
  })

  it('Wake now says the factory is stopped', async () => {
    api.wakeCrew.mockRejectedValue(new SetupApiError(409, 'gateway_stopped', 'the factory is stopped on this gateway'))
    wrap(<WakeNowButton repoRef={{ owner: 'o', repo: 'r' }} crewId="c_0000000a" paused={false} />)
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    const btn = await screen.findByText('Factory paused')
    expect(btn.closest('button')).toHaveAttribute('title', problemCopy('gateway_stopped').title)
  })

  it('Run now and the run list read the stop', () => {
    expect(knownProblemCodes()).toContain('gateway_stopped')
    expect(problemCopy('gateway_stopped').fix).toContain('Resume')
    expect(outcomeBadge('stopped')).toEqual({ label: 'stopped', variant: 'warn' })
  })
})

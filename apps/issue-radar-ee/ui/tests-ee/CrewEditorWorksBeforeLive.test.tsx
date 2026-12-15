/**
 * Issue Radar EE (#687): a crew made before the factory goes live starts switched off. The
 * Works switch of a new crew follows the repository's "Merges here": off while the merger is off
 * on this gateway (a new binding has it off until go-live), on once it is on. The form says
 * which in one line under the switch, and the person can still turn it either way. The real
 * editor, with its transport mocked.
 */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import forkEnglish from '../apps/issue-radar-ee/ee/forkEnglish.json'

const api = vi.hoisted(() => ({
  createCrew: vi.fn(), updateCrew: vi.fn(), setCrewPaused: vi.fn(), suggestCrewNames: vi.fn(), labels: vi.fn(),
}))
const setup = vi.hoisted(() => ({ state: vi.fn(), roles: vi.fn() }))
const REF = { owner: 'northwind', repo: 'mobile-api', provider: 'github' as const, host: 'github.com' }
vi.mock('../apps/issue-radar-ee/api', () => ({ issueRadarApi: api }))
vi.mock('../apps/issue-radar-ee/ee/repoSetupApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/ee/repoSetupApi')>()),
  repoSetupApi: setup,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ({ active: REF }) }))
vi.mock('../hooks/useAgents', () => ({ useAgents: () => ({ agents: [{ name: 'kirocrew', source: 'kiro', description: '' }], defaultAgent: 'kirocrew' }) }))
vi.mock('../hooks/useAvailableModels', () => ({ useAvailableModels: () => [{ name: 'auto', description: '' }] }))

const CrewEditor = (await import('../apps/issue-radar-ee/components/CrewEditor')).default

const CREW = {
  schema: 1, id: 'c_gamma', name: 'Gamma', avatar_seed: 'Gamma', avatar_variant: null, agent: 'kirocrew', model: '',
  triage_model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: true, auto_merge: false, unattended: true,
  max_open: 3, worktree_root: '', slot_key: 'crew-c_gamma', enabled: true, paused_reason: '', created_at: '', retired_at: null,
}
const NOTE = forkEnglish.apps.issueRadarEe.crews.works_off_until_live

/** The repository's state and its merger row: `merges` is the "Merges here" switch; `held` whether this gateway holds the merger. */
function gateway(merges: boolean | null, held = true) {
  setup.state.mockResolvedValue({ repos: [{ host: 'github.com', owner: REF.owner, repo: REF.repo, binding: merges === null ? null : 'northwind-mobile-api', items: [] }] })
  setup.roles.mockResolvedValue({
    id: 'northwind-mobile-api', project: 'northwind/mobile-api',
    rows: [{ role: 'merger', held, switch: !!merges, on: !!merges, why_off: null, ref: 'gh-merger', holding: 'github-app', automation: false, shared_with: [], readable: false }],
  })
}
function open(crew: unknown = null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  render(<QueryClientProvider client={client}><CrewEditor open onClose={vi.fn()} crew={crew as any} /></QueryClientProvider>)
}
const works = () => within(screen.getByTestId('crew-editor-works')).getByRole('switch')
const isOn = (el: HTMLElement) => el.getAttribute('aria-checked') === 'true'

beforeEach(() => {
  for (const f of [...Object.values(api), ...Object.values(setup)]) f.mockReset()
  api.suggestCrewNames.mockResolvedValue({ suggestions: ['Gamma'] })
  api.labels.mockResolvedValue({ labels: [] })
  api.createCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
  api.updateCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
})

describe('a new crew before go-live (EE, #687)', () => {
  it('starts with Works off while Merges here is off, says why, and is created paused', async () => {
    gateway(false)
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-works-note')).toHaveTextContent(NOTE))
    expect(NOTE).toBe('Off until the factory goes live on this repository. You can still turn it on.')
    expect(isOn(works())).toBe(false)
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].enabled).toBe(false)
  })

  it('can still be switched on by the person, and is then created working', async () => {
    gateway(false)
    open()
    await waitFor(() => expect(isOn(works())).toBe(false))
    fireEvent.click(works())
    expect(isOn(works())).toBe(true)
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].enabled).not.toBe(false)
  })

  it('starts with Works on once Merges here is on, with no note', async () => {
    gateway(true)
    open()
    await waitFor(() => expect(setup.roles).toHaveBeenCalled())
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(isOn(works())).toBe(true)
    expect(screen.queryByTestId('crew-editor-works-note')).toBeNull()
  })

  it('starts on, as before, for a repository with no binding', async () => {
    gateway(null)
    open()
    await waitFor(() => expect(setup.state).toHaveBeenCalled())
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(isOn(works())).toBe(true)
    expect(setup.roles).not.toHaveBeenCalled()
  })

  it('starts on, as before, on an added gateway that holds no merger for the repository', async () => {
    gateway(false, false)
    open()
    await waitFor(() => expect(setup.roles).toHaveBeenCalled())
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(isOn(works())).toBe(true)
    expect(screen.queryByTestId('crew-editor-works-note')).toBeNull()
  })

  it('keeps the person\'s click when the answer comes after it, and drops the line once Works is on', async () => {
    gateway(false)
    let answer: (v: unknown) => void = () => {}
    setup.roles.mockImplementation(() => new Promise((r) => { answer = r }))
    open()
    await waitFor(() => expect(setup.roles).toHaveBeenCalled())
    fireEvent.click(works())            // on -> off, before the answer
    fireEvent.click(works())            // and back on: the person's choice
    await act(async () => {
      answer({ id: 'northwind-mobile-api', project: 'northwind/mobile-api',
        rows: [{ role: 'merger', held: true, switch: false, on: false, why_off: null, ref: 'gh-merger', holding: 'github-app', automation: false, shared_with: [], readable: false }] })
      await new Promise((r) => setTimeout(r, 50))
    })
    expect(isOn(works())).toBe(true)
    expect(screen.queryByTestId('crew-editor-works-note')).toBeNull()
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].enabled).not.toBe(false)
  })

  it('leaves an existing crew as it is, and asks nothing about Merges here', async () => {
    gateway(false)
    open(CREW)
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(isOn(works())).toBe(true)
    expect(screen.queryByTestId('crew-editor-works-note')).toBeNull()
    expect(setup.state).not.toHaveBeenCalled()
  })
})

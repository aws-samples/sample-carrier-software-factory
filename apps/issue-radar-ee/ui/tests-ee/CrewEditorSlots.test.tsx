/**
 * Issue Radar EE (#629): a new crew works one issue at a time. The editor opens a new crew
 * with "Open work items" at 1 and creates it with `max_open: 1` when the field is not
 * touched; the field keeps its range (1 to 20) and its hint says that every open issue
 * counts. An existing crew shows the value it is stored with. The real editor, with its
 * transport mocked.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import forkEnglish from '../apps/issue-radar-ee/ee/forkEnglish.json'

const api = vi.hoisted(() => ({
  createCrew: vi.fn(), updateCrew: vi.fn(), setCrewPaused: vi.fn(), suggestCrewNames: vi.fn(), labels: vi.fn(),
}))
vi.mock('../apps/issue-radar-ee/api', () => ({ issueRadarApi: api }))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ({ active: { owner: 'northwind', repo: 'mobile-api', provider: 'github', host: 'github.com' } }) }))
vi.mock('../hooks/useAgents', () => ({ useAgents: () => ({ agents: [{ name: 'kirocrew', source: 'kiro', description: '' }], defaultAgent: 'kirocrew' }) }))
vi.mock('../hooks/useAvailableModels', () => ({ useAvailableModels: () => [{ name: 'auto', description: '' }] }))

const CrewEditor = (await import('../apps/issue-radar-ee/components/CrewEditor')).default

const CREW = {
  schema: 1, id: 'c_gamma', name: 'Gamma', avatar_seed: 'Gamma', avatar_variant: null, agent: 'kirocrew', model: '',
  triage_model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: true, auto_merge: false, unattended: true,
  max_open: 3, worktree_root: '', slot_key: 'crew-c_gamma', enabled: true, paused_reason: '', created_at: '', retired_at: null,
}

function open(crew: unknown = null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  render(<QueryClientProvider client={client}><CrewEditor open onClose={vi.fn()} crew={crew as any} /></QueryClientProvider>)
}
const slots = () => screen.getByTestId('crew-editor-max-open')

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset()
  api.suggestCrewNames.mockResolvedValue({ suggestions: ['Gamma'] })
  api.labels.mockResolvedValue({ labels: [] })
  api.createCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
  api.updateCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
})

describe('Open work items of a crew (EE, #629)', () => {
  it('is 1 for a new crew, and the crew is created with max_open 1 when the field is not touched', async () => {
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(slots()).toHaveValue(1)
    expect(slots()).toHaveAttribute('min', '1')
    expect(slots()).toHaveAttribute('max', '20')
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].max_open).toBe(1)
  })

  it('says that every open issue counts, also one that waits', async () => {
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    const hint = forkEnglish.apps.issueRadarEe.crews.max_open_hint
    expect(hint).toMatch(/Every open issue counts, also one that waits for CI, an approval or a reply/)
    expect(screen.getByText(hint)).toBeInTheDocument()
  })

  it('shows an existing crew with the value it is stored with', async () => {
    open(CREW)
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(slots()).toHaveValue(3)
  })
})

/**
 * Issue Radar EE: "Arm auto-merge when green" is OFF in a new crew, and its hint says
 * what the switch does. Seen live on GitHub: a crew created with it on (the old
 * default) merged its own pull request at once, in a repository that asks for no
 * approval. A person may switch it on; a crew that has it on keeps it. The real
 * editor, with its transport mocked.
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import forkEnglish from '../apps/issue-radar-ee/ee/forkEnglish.json'

const api = vi.hoisted(() => ({ createCrew: vi.fn(), updateCrew: vi.fn(), suggestCrewNames: vi.fn(), labels: vi.fn() }))
vi.mock('../apps/issue-radar-ee/api', () => ({ issueRadarApi: api }))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ({ active: { owner: 'northwind', repo: 'mobile-api', provider: 'github', host: 'github.com' } }) }))
vi.mock('../hooks/useAgents', () => ({ useAgents: () => ({ agents: [{ name: 'kirocrew', source: 'kiro', description: '' }], defaultAgent: 'kirocrew' }) }))
vi.mock('../hooks/useAvailableModels', () => ({ useAvailableModels: () => [{ name: 'auto', description: '' }] }))

const CrewEditor = (await import('../apps/issue-radar-ee/components/CrewEditor')).default

const HINT = forkEnglish.apps.issueRadarEe.crews.automerge_hint
const CREW = {
  schema: 1, id: 'c_gamma', name: 'Gamma', avatar_seed: 'Gamma', avatar_variant: null, agent: 'kirocrew', model: '',
  triage_model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: true, auto_merge: true, unattended: true,
  max_open: 3, worktree_root: '', slot_key: 'crew-c_gamma', enabled: true, paused_reason: '', created_at: '', retired_at: null,
}

function open(crew: unknown = null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  render(<QueryClientProvider client={client}><CrewEditor open onClose={vi.fn()} crew={crew as any} /></QueryClientProvider>)
}
const toggle = (testId: string) => within(screen.getByTestId(testId)).getByRole('switch')
const box = () => toggle('crew-editor-auto-merge')
const isOn = (el: HTMLElement) => el.getAttribute('aria-checked') === 'true'

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset()
  api.suggestCrewNames.mockResolvedValue({ suggestions: ['Gamma'] })
  api.labels.mockResolvedValue({ labels: [] })
  api.createCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
  api.updateCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
})

describe('the auto-merge switch of a crew (EE)', () => {
  it('is off in a new crew, and the crew is created with it off', async () => {
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(isOn(box())).toBe(false)
    // the other two switches keep their defaults
    expect(isOn(toggle('crew-editor-auto-resolve'))).toBe(true)
    expect(isOn(toggle('crew-editor-unattended'))).toBe(true)
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].auto_merge).toBe(false)
  })

  it('is created on when the person switches it on', async () => {
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    fireEvent.click(box())
    expect(isOn(box())).toBe(true)
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].auto_merge).toBe(true)
  })

  it('shows what an existing crew has: one that has it on keeps it on', async () => {
    open(CREW)
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(isOn(box())).toBe(true)
  })

  it('says under the switch what it does, and no longer that a person approves first', async () => {
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(HINT).toMatch(/the code host merges it as soon as its rules allow/)
    expect(HINT).toMatch(/at once where the default branch asks for no approval/)
    expect(HINT).toMatch(/Off: the crew is told not to merge/)
    // the row of the switch shows the fork's sentence, and it is the only hint in that row
    const row = screen.getByTestId('crew-editor-auto-merge').closest('label, li, div[class]')?.parentElement ?? document.body
    expect(within(row as HTMLElement).getByText(HINT)).toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(/once a human approves/i)
  })
})

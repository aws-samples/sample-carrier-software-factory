/**
 * Issue Radar EE: the crew editor tells its opener WHICH crew it saved (`onSaved`).
 * The repository block creates an account for that crew and for no other, so the
 * callback must fire on a successful save only: never on cancel, on a discarded
 * draft or on a refused save. The real editor, with its transport mocked.
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const api = vi.hoisted(() => ({ createCrew: vi.fn(), updateCrew: vi.fn(), suggestCrewNames: vi.fn(), labels: vi.fn() }))
vi.mock('../apps/issue-radar-ee/api', () => ({ issueRadarApi: api }))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ({ active: { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: 'gitlab.example.com' } }) }))
vi.mock('../hooks/useAgents', () => ({ useAgents: () => ({ agents: [{ name: 'kirocrew', source: 'kiro', description: '' }], defaultAgent: 'kirocrew' }) }))
vi.mock('../hooks/useAvailableModels', () => ({ useAvailableModels: () => [{ name: 'auto', description: '' }] }))

const CrewEditor = (await import('../apps/issue-radar-ee/components/CrewEditor')).default

const GAMMA = { id: 'c_gamma', name: 'Gamma' }

async function open() {
  const onClose = vi.fn()
  const onSaved = vi.fn()
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  render(<QueryClientProvider client={client}><CrewEditor open onClose={onClose} onSaved={onSaved} crew={null} /></QueryClientProvider>)
  // The name pre-fills from the suggestions; until then the form cannot be sent.
  await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
  return { onClose, onSaved }
}
const cancel = () => fireEvent.click(within(screen.getByTestId('crew-editor')).getByRole('button', { name: /cancel/i }))

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset()
  api.suggestCrewNames.mockResolvedValue({ suggestions: ['Gamma'] })
  api.labels.mockResolvedValue({ labels: [] })
})

describe('CrewEditor onSaved (EE)', () => {
  it('reports the crew the save answered, once, before it closes', async () => {
    api.createCrew.mockResolvedValue({ crew: GAMMA })
    const { onClose, onSaved } = await open()
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    expect(onSaved).toHaveBeenCalledTimes(1)
    expect(onSaved).toHaveBeenCalledWith(GAMMA)
    expect(onSaved.mock.invocationCallOrder[0]).toBeLessThan(onClose.mock.invocationCallOrder[0])
  })

  it('reports nothing when the editor is cancelled', async () => {
    const { onClose, onSaved } = await open()
    cancel()
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    expect(onSaved).not.toHaveBeenCalled()
    expect(api.createCrew).not.toHaveBeenCalled()
  })

  it('reports nothing when a changed draft is discarded', async () => {
    const { onClose, onSaved } = await open()
    fireEvent.change(screen.getByTestId('crew-editor-name'), { target: { value: 'Delta' } })
    cancel()
    fireEvent.click(await screen.findByTestId('crew-editor-discard-confirm'))
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    expect(onSaved).not.toHaveBeenCalled()
  })

  it('reports nothing when the save is refused, and stays open', async () => {
    api.createCrew.mockRejectedValue(new Error('boom'))
    const { onClose, onSaved } = await open()
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    await new Promise((r) => setTimeout(r, 20))
    expect(onSaved).not.toHaveBeenCalled()
    expect(onClose).not.toHaveBeenCalled()
  })
})

/**
 * Issue Radar EE (#536): the crew editor has one switch for whether the crew works. On, it
 * works; off, it is paused. A new crew opens with it on, and is created in the state the
 * switch shows, so one saved with it off never takes a turn first. The real editor, with
 * its transport mocked.
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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
  const view = (c: unknown) => <QueryClientProvider client={client}><CrewEditor open onClose={vi.fn()} crew={c as any} /></QueryClientProvider>
  const r = render(view(crew))
  return { refresh: (c: unknown) => r.rerender(view(c)) }
}
const works = () => within(screen.getByTestId('crew-editor-works')).getByRole('switch')
const isOn = (el: HTMLElement) => el.getAttribute('aria-checked') === 'true'

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset()
  api.suggestCrewNames.mockResolvedValue({ suggestions: ['Gamma'] })
  api.labels.mockResolvedValue({ labels: [] })
  api.createCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
  api.updateCrew.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
  api.setCrewPaused.mockResolvedValue({ crew: { id: 'c_gamma', name: 'Gamma' } })
})

describe('the Works switch of a crew (EE, #536)', () => {
  it('is there and on in a new crew, says what off does, and the crew is created working', async () => {
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(screen.getByText(forkEnglish.apps.issueRadarEe.crews.works_label)).toBeInTheDocument()
    expect(forkEnglish.apps.issueRadarEe.crews.works_hint).toMatch(/Off: it is paused/)
    expect(isOn(works())).toBe(true)
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].enabled).not.toBe(false)  // the store's default: works
  })

  it('switched off, creates the crew paused in the same request', async () => {
    open()
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    fireEvent.click(works())
    expect(isOn(works())).toBe(false)
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.createCrew).toHaveBeenCalledTimes(1))
    expect(api.createCrew.mock.calls[0][1].enabled).toBe(false)
    expect(api.setCrewPaused).not.toHaveBeenCalled()
  })

  it('shows an existing crew as it is, and resumes it as Resume does when switched on', async () => {
    open({ ...CREW, enabled: false })
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    expect(isOn(works())).toBe(false)
    fireEvent.click(works())
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.setCrewPaused).toHaveBeenCalledTimes(1))
    expect(api.setCrewPaused.mock.calls[0].slice(1)).toEqual(['c_gamma', false])
  })

  it('leaves a crew alone that another surface paused while the form was open, if the person did not touch Works', async () => {
    const { refresh } = open(CREW)
    await waitFor(() => expect(screen.getByTestId('crew-editor-name')).toHaveValue('Gamma'))
    // The roster poll hands down the same crew, paused on its page meanwhile; the form is not re-seeded.
    refresh({ ...CREW, enabled: false, paused_reason: 'paused by a person' })
    fireEvent.change(screen.getByTestId('crew-editor-name'), { target: { value: 'Gamma Two' } })
    fireEvent.click(screen.getByTestId('crew-editor-submit'))
    await waitFor(() => expect(api.updateCrew).toHaveBeenCalledTimes(1))
    expect(api.updateCrew.mock.calls[0][2]).toEqual({ name: 'Gamma Two' })
    expect(api.setCrewPaused).not.toHaveBeenCalled()
  })
})

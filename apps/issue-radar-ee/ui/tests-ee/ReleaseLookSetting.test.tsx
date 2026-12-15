/**
 * #602: Settings › Refresh has a line for how often this gateway looks for a new factory
 * release. The value is the gateway's: the line reads `GET /release/look` and keeps a choice
 * with `PUT /release/look`; nothing is kept in the browser.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const setup = { releaseLook: vi.fn(), setReleaseLook: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, eeSetupApi: { ...real.eeSetupApi, ...setup } }
})
const ctx: Record<string, unknown> = {
  me: 'ee-owner', repos: [], onAddRepo: vi.fn(), openSettings: vi.fn(),
  active: { owner: 'ee-probe', repo: 'night-1115', provider: 'gitlab', host: 'gitlab.example.internal' },
  refreshPrefs: { listPollMs: 60_000, detailPollMs: 30_000, staleTimeMs: 30_000 }, setRefreshPrefs: vi.fn(),
  aiLanguage: 'follow', setAiLanguage: vi.fn(),
}
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))

const GeneralSettings = (await import('../apps/issue-radar-ee/views/settings/GeneralSettings')).default
const { default: ReleaseLookSetting, lookLabel } = await import('../apps/issue-radar-ee/ee/ReleaseLookSetting')

const LOOK = { every_secs: 180, set: false, default: 180, backoff_secs: 1800, choices: [0, 120, 180, 300, 600, 1800, 3600, 21600] }

function wrap(node: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('the release look line (#602)', () => {
  it('sits in the Refresh section and says what it is', async () => {
    setup.releaseLook.mockResolvedValue(LOOK)
    wrap(<GeneralSettings anchor="account" />)
    const row = await screen.findByTestId('release-look')
    expect(row).toHaveTextContent('Look for a new factory release')
    expect(row).toHaveTextContent('How often this gateway looks for a new release of the factory.')
    expect(row).toHaveTextContent('waits at least 30 min between looks')
    expect(row).toHaveTextContent('Kept on this gateway, not in the browser.')
    expect(screen.getByRole('combobox', { name: 'Look for a new factory release' })).toHaveTextContent('3 min')
  })

  it('keeps a choice on the gateway and shows what the gateway answered', async () => {
    setup.releaseLook.mockResolvedValue(LOOK)
    setup.setReleaseLook.mockResolvedValue({ ...LOOK, every_secs: 600, set: true })
    wrap(<ReleaseLookSetting />)
    const trigger = await screen.findByRole('combobox', { name: 'Look for a new factory release' })
    fireEvent.click(trigger)
    fireEvent.click(await screen.findByRole('option', { name: /^10\smin$/ }))
    await waitFor(() => expect(setup.setReleaseLook).toHaveBeenCalledWith(600))
    await waitFor(() => expect(trigger).toHaveTextContent('10 min'))
  })

  it('says why a choice was not kept', async () => {
    setup.releaseLook.mockResolvedValue(LOOK)
    setup.setReleaseLook.mockRejectedValue(new Error('the setting could not be written'))
    wrap(<ReleaseLookSetting />)
    fireEvent.click(await screen.findByRole('combobox', { name: 'Look for a new factory release' }))
    fireEvent.click(await screen.findByRole('option', { name: /^1\shr$/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Not saved: the setting could not be written')
  })

  it('names each choice, "only at start" for 0', () => {
    expect(LOOK.choices.map(lookLabel).map(s => s.replace(/[\u00a0\u202f]/g, ' '))).toEqual([
      'Only at start and on Check now', '2 min', '3 min', '5 min', '10 min', '30 min', '1 hr', '6 hr',
    ])
  })

  it('shows the value the gateway keeps', async () => {
    setup.releaseLook.mockResolvedValue({ ...LOOK, every_secs: 0, set: true })
    wrap(<ReleaseLookSetting />)
    expect(await screen.findByRole('combobox', { name: 'Look for a new factory release' }))
      .toHaveTextContent('Only at start and on Check now')
  })

  it('shows nothing when the gateway has no such route', async () => {
    setup.releaseLook.mockRejectedValue(new Error('404'))
    wrap(<ReleaseLookSetting />)
    await waitFor(() => expect(setup.releaseLook).toHaveBeenCalled())
    expect(screen.queryByTestId('release-look')).toBeNull()
  })
})

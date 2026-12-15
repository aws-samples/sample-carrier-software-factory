/**
 * Issue Radar EE: tests for what the fork adds to the Issue Radar UI.
 *
 *   - WakeNowButton   — "Wake now" (#18489): calls the route, reports started /
 *                       declined / failed on the button, refuses on a paused crew.
 *   - EeCrewSettings  — writable labels + idle interval: sends one merged patch,
 *                       refuses an out-of-range interval without a request.
 *   - ActingAsLine    — "recorded as …" (U1): copy for operator, crew, shared login.
 */
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { ActingAs } from '../apps/issue-radar-ee/ee/actingAsTypes'

const REPO = { owner: 'ee', repo: 'service', provider: 'gitlab', host: 'gitlab.example.test' } as const

const api = {
  wakeCrew: vi.fn(),
  putCrewSettings: vi.fn(),
  actingAs: vi.fn(),
}
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api,
}))

const WakeNowButton = (await import('../apps/issue-radar-ee/ee/WakeNowButton')).default
const EeCrewSettings = (await import('../apps/issue-radar-ee/views/settings/EeCrewSettings')).default
const ActingAsModule = await import('../apps/issue-radar-ee/ee/ActingAsLine')
const ActingAsLine = ActingAsModule.default
const { actingAsText } = ActingAsModule

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

beforeEach(() => {
  api.wakeCrew.mockReset()
  api.putCrewSettings.mockReset()
  api.actingAs.mockReset()
})

describe('WakeNowButton', () => {
  it('wakes the crew and says so', async () => {
    api.wakeCrew.mockResolvedValue({ started: true })
    wrap(<WakeNowButton repoRef={REPO} crewId="c_1" paused={false} />)
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    await waitFor(() => expect(screen.getByTestId('crew-wake-now')).toHaveAttribute('data-state', 'started'))
    expect(api.wakeCrew).toHaveBeenCalledWith(REPO, 'c_1')
    expect(screen.getByTestId('crew-wake-now')).toHaveTextContent('Woken')
  })

  it('reports a declined wake as busy, not as an error', async () => {
    api.wakeCrew.mockResolvedValue({ started: false })
    wrap(<WakeNowButton repoRef={REPO} crewId="c_1" paused={false} />)
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    await waitFor(() => expect(screen.getByTestId('crew-wake-now')).toHaveAttribute('data-state', 'declined'))
    expect(screen.getByTestId('crew-wake-now')).toHaveTextContent('Busy')
  })

  it('shows a failed wake on the button', async () => {
    api.wakeCrew.mockRejectedValue(new Error('403 forbidden'))
    wrap(<WakeNowButton repoRef={REPO} crewId="c_1" paused={false} />)
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    await waitFor(() => expect(screen.getByTestId('crew-wake-now')).toHaveAttribute('data-state', 'error'))
    expect(screen.getByTestId('crew-wake-now')).toHaveAttribute('title', '403 forbidden')
  })

  it('is disabled on a paused crew and sends nothing', async () => {
    wrap(<WakeNowButton repoRef={REPO} crewId="c_1" paused />)
    expect(screen.getByTestId('crew-wake-now')).toBeDisabled()
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    expect(api.wakeCrew).not.toHaveBeenCalled()
  })
})

describe('EeCrewSettings', () => {
  const settings = { crew_writable_labels: ['tier::1'], crew_idle_secs: 300 }

  it('shows the saved values', () => {
    wrap(<EeCrewSettings repoRef={REPO} settings={settings} />)
    expect(screen.getByTestId('ee-writable-labels')).toHaveValue('tier::1')
    expect(screen.getByTestId('ee-idle-secs')).toHaveValue(300)
  })

  it('saves the label list and the interval as one patch', async () => {
    api.putCrewSettings.mockResolvedValue({ settings: { ...settings, crew_writable_labels: ['tier::1', 'tier::2'], crew_idle_secs: 86400 } })
    wrap(<EeCrewSettings repoRef={REPO} settings={settings} />)
    const labels = screen.getByTestId('ee-writable-labels')
    await userEvent.clear(labels)
    await userEvent.type(labels, 'tier::1, tier::2,  ,')
    const idle = screen.getByTestId('ee-idle-secs')
    await userEvent.clear(idle)
    await userEvent.type(idle, '86400')
    await userEvent.click(screen.getByTestId('ee-settings-save'))
    await waitFor(() => expect(screen.getByTestId('ee-settings-status')).toHaveTextContent('Saved'))
    expect(api.putCrewSettings).toHaveBeenCalledWith(REPO, { crew_writable_labels: ['tier::1', 'tier::2'], crew_idle_secs: 86400 })
  })

  it('refuses an idle interval outside 15..86400 without sending', async () => {
    wrap(<EeCrewSettings repoRef={REPO} settings={settings} />)
    const idle = screen.getByTestId('ee-idle-secs')
    await userEvent.clear(idle)
    await userEvent.type(idle, '5')
    await userEvent.click(screen.getByTestId('ee-settings-save'))
    expect(screen.getByTestId('ee-settings-status')).toHaveTextContent('15–86400')
    expect(api.putCrewSettings).not.toHaveBeenCalled()
  })

  it('shows a failed save', async () => {
    api.putCrewSettings.mockRejectedValue(new Error('label too long'))
    wrap(<EeCrewSettings repoRef={REPO} settings={settings} />)
    await userEvent.click(screen.getByTestId('ee-settings-save'))
    await waitFor(() => expect(screen.getByTestId('ee-settings-status')).toHaveTextContent('Not saved: label too long'))
  })
})

describe('ActingAsLine', () => {
  const PER_ROLE: ActingAs = {
    owner: 'ee', repo: 'webapp', per_role: true, tracker: 'redmine',
    you: { code_host: 'ee-operator', tracker: 'operator' },
    background: { code_host: 'ee-automation', tracker: 'ee-automation' },
    merge: { code_host: 'ee-merger' },
    crews: { c_1: { code_host: 'ee-crew-beta', tracker: 'ee-automation' } },
  }

  it('names the operator on the code host and the tracker, and the merger', () => {
    expect(actingAsText(PER_ROLE, 'you')).toBe(
      'Your actions here are recorded as ee-operator (code host) · operator (Redmine). '
      + 'Merges land as ee-merger after a person approves.',
    )
  })

  it("names a crew's own login", () => {
    expect(actingAsText(PER_ROLE, { crew: 'c_1' })).toBe(
      'This crew acts as ee-crew-beta (code host) · ee-automation (Redmine).',
    )
  })

  it('says when a crew has no identity of its own', () => {
    expect(actingAsText(PER_ROLE, { crew: 'c_missing' })).toContain('no identity of its own')
  })

  it('warns when everyone shares one login', async () => {
    api.actingAs.mockResolvedValue({ ...PER_ROLE, per_role: false, tracker: '', merge: {}, background: { code_host: 'kirocrew-bot' } })
    wrap(<ActingAsLine repoRef={REPO} />)
    const line = await screen.findByTestId('ee-acting-as')
    expect(line).toHaveAttribute('data-shared', 'true')
    expect(line).toHaveTextContent("All actions here, yours and the crews', are recorded as kirocrew-bot (code host) — one shared login.")
  })

  it("says the person's actions are off when a bundle left their token out (T19)", async () => {
    expect(actingAsText({ ...PER_ROLE, you_not_carried: true }, 'you')).toBe(
      'Your actions are off on this gateway: your token was not brought here. '
      + 'Approve and comment on the code host; the merger counts it.',
    )
    expect(actingAsText({ ...PER_ROLE, you_not_carried: true }, { crew: 'c_1' })).toContain('ee-crew-beta')
    api.actingAs.mockResolvedValue({ ...PER_ROLE, you_not_carried: true })
    wrap(<ActingAsLine repoRef={REPO} />)
    const line = await screen.findByTestId('ee-acting-as')
    expect(line).toHaveClass('text-warn')
    expect(line).toHaveAttribute('data-shared', 'false')
  })

  it('shows an unreadable login as unknown', () => {
    expect(actingAsText({ ...PER_ROLE, tracker: '', you: { code_host: '' }, merge: {} }, 'you'))
      .toBe('Your actions here are recorded as unknown (code host).')
  })

  it('holds its place while it loads, so the actions below do not move (#50)', async () => {
    let answer: (v: typeof PER_ROLE) => void = () => {}
    api.actingAs.mockReturnValue(new Promise((r) => { answer = r }))
    wrap(<ActingAsLine repoRef={REPO} />)
    const held = screen.getByTestId('ee-acting-as-placeholder')
    expect(held).toHaveClass('invisible')
    expect(held).toHaveAttribute('aria-hidden', 'true')
    answer(PER_ROLE)
    expect(await screen.findByTestId('ee-acting-as')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-acting-as-placeholder')).toBeNull()
  })
})

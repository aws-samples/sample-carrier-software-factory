/**
 * #393 (docs/designs/gateway-drain.md, done-check 6): Drain for the factory on this gateway
 * and for one crew.
 *
 *   - Drain shows beside Stop while running and asks once; a cancel sends nothing
 *   - while draining: the line with who, when and how many issues are held, and Resume,
 *     Stop and Hard stop
 *   - a crew's Drain and Stop draining
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

const setup = { gateway: vi.fn(), setGateway: vi.fn() }
const api = { setCrewDraining: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, eeSetupApi: { ...real.eeSetupApi, ...setup }, issueRadarApi: { ...real.issueRadarApi, ...api } }
})

const { default: GatewayStopButtons } = await import('../apps/issue-radar-ee/ee/GatewayStopButtons')
const { default: GatewayStoppedLine } = await import('../apps/issue-radar-ee/ee/GatewayStoppedLine')
const { default: CrewDrainButton } = await import('../apps/issue-radar-ee/ee/CrewDrainButton')

const RUNNING = { merges: 0, problem: null, file: '/gw/gateway-switches.json', written: true,
  stopped: false, stopped_by: null, stopped_at: null, finishing: 0, hard_stop: true,
  draining: false, draining_by: null, draining_at: null, held: null }
const DRAINING = { ...RUNNING, draining: true, draining_by: 'ada via dashboard', draining_at: '2026-11-24T22:00:00Z', held: 2 }

function wrap(node: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
  setup.gateway.mockResolvedValue(RUNNING)
  setup.setGateway.mockImplementation(async (body: { draining?: boolean }) => (body.draining ? DRAINING : RUNNING))
})

describe('the paused line after a drain (#790)', () => {
  // A drain that ends pauses the factory with `the drain asked by <who> via <where>` (ee_gateway.py).
  for (const [by, want] of [
    ['the drain asked by ada via ee-config', 'The factory is paused on this gateway by the drain asked by a terminal on this machine (user ada) at'],
    ['the drain asked by ada via dashboard', 'The factory is paused on this gateway by the drain asked by ada on the dashboard at'],
  ] as const) {
    it(`reads "${by}" as the drain and then who asked`, async () => {
      setup.gateway.mockResolvedValue({ ...RUNNING, stopped: true, stopped_by: by, stopped_at: '2026-12-13T16:18:25Z' })
      wrap(<GatewayStoppedLine />)
      const line = await screen.findByTestId('ee-gateway-stopped')
      expect(line).toHaveTextContent(want)
      expect(line.textContent).not.toContain('(user the drain asked by')
      expect(line.textContent).not.toContain('the drain asked by ada on the dashboard on the dashboard')
    })
  }
})

describe('Drain (#393)', () => {
  it('shows Drain beside Stop while running, and asks once', async () => {
    wrap(<GatewayStopButtons />)
    await userEvent.click(await screen.findByTestId('ee-gateway-drain'))
    const ask = await screen.findByRole('dialog')
    expect(ask).toHaveTextContent("Take no new issue on this gateway, and pause it once its crews' issues are done?")
    await userEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
    expect(setup.setGateway).not.toHaveBeenCalled()
    expect(screen.getByTestId('ee-gateway-stop')).toBeInTheDocument()
    await userEvent.click(screen.getByTestId('ee-gateway-drain'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Drain' }))
    await waitFor(() => expect(setup.setGateway).toHaveBeenCalledWith({ draining: true }))
  })

  it('says who drains it, since when and how many issues are held, with Resume, Stop and Hard stop', async () => {
    setup.gateway.mockResolvedValue(DRAINING)
    wrap(<GatewayStoppedLine />)
    const line = await screen.findByTestId('ee-gateway-draining')
    expect(line).toHaveTextContent('The factory is draining on this gateway, asked by ada on the dashboard at')
    expect(line).toHaveTextContent('2 issues still held.')
    expect(within(line).getByTestId('ee-gateway-resume')).toBeInTheDocument()
    expect(within(line).getByTestId('ee-gateway-stop')).toBeInTheDocument()
    expect(within(line).getByTestId('ee-gateway-hard-stop')).toBeInTheDocument()
    expect(within(line).queryByTestId('ee-gateway-drain')).toBeNull()
    await userEvent.click(within(line).getByTestId('ee-gateway-resume'))
    await waitFor(() => expect(setup.setGateway).toHaveBeenCalledWith({ stopped: false }))
  })

  it('leaves the buttons in a running-only place to the draining line', async () => {
    setup.gateway.mockResolvedValue(DRAINING)
    wrap(<GatewayStopButtons runningOnly />)
    await waitFor(() => expect(setup.gateway).toHaveBeenCalled())
    expect(screen.queryByTestId('ee-gateway-stop-buttons')).toBeNull()
  })

  it('shows no Drain on a backend without it', async () => {
    const drainKeys = ['draining', 'draining_by', 'draining_at', 'held']
    setup.gateway.mockResolvedValue(Object.fromEntries(Object.entries(RUNNING).filter(([k]) => !drainKeys.includes(k))))
    wrap(<GatewayStopButtons />)
    expect(await screen.findByTestId('ee-gateway-stop')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-gateway-drain')).toBeNull()
  })

  it('drains one crew, stops its drain, and follows the page record after a resume', async () => {
    const ref = { owner: 'o', repo: 'r' }
    const KEY = ['crew-page', 'c_0000000a']
    const record = { draining_since: '' }
    const page = vi.fn(async () => ({ crew: { ...record } }))
    function Page() {
      const q = useQuery({ queryKey: KEY, queryFn: page })
      if (!q.data) return null
      return <CrewDrainButton repoRef={ref} crewId="c_0000000a" paused={false}
        drainingSince={q.data.crew.draining_since} invalidateKey={KEY} />
    }
    api.setCrewDraining.mockImplementation(async (_r: unknown, _id: string, on: boolean) => {
      record.draining_since = on ? '2026-11-24T22:05:00Z' : ''
      return { crew: { ...record } }
    })
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={qc}><Page /></QueryClientProvider>)
    await userEvent.click(await screen.findByTestId('crew-drain'))
    await waitFor(() => expect(api.setCrewDraining).toHaveBeenCalledWith(ref, 'c_0000000a', true))
    expect(await screen.findByTestId('crew-draining')).toHaveTextContent('Draining since')
    await userEvent.click(screen.getByTestId('crew-undrain'))
    await waitFor(() => expect(api.setCrewDraining).toHaveBeenLastCalledWith(ref, 'c_0000000a', false))
    expect(await screen.findByTestId('crew-drain')).toBeInTheDocument()
    // Drained again, then a pause and a resume clear the record on the server: Drain shows.
    await userEvent.click(screen.getByTestId('crew-drain'))
    expect(await screen.findByTestId('crew-draining')).toBeInTheDocument()
    record.draining_since = ''
    await qc.invalidateQueries({ queryKey: KEY })
    expect(await screen.findByTestId('crew-drain')).toBeInTheDocument()
  })

  it('shows nothing on a paused crew or a backend without the field', () => {
    const ref = { owner: 'o', repo: 'r' }
    const view = wrap(<CrewDrainButton repoRef={ref} crewId="c_0000000a" paused drainingSince="" />)
    expect(screen.queryByTestId('crew-drain')).toBeNull()
    view.unmount()
    wrap(<CrewDrainButton repoRef={ref} crewId="c_0000000a" paused={false} />)
    expect(screen.queryByTestId('crew-drain')).toBeNull()
  })
})

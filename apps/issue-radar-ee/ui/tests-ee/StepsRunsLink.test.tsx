/**
 * #539: `?runs=<binding>.<step>` opens that step's "Last runs" on the Setup page once, and is
 * taken out of the address; another step's row stays closed, and a malformed value opens none.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { Step } from '../apps/issue-radar-ee/ee/setupTypes'

const setup = { steps: vi.fn(), runStep: vi.fn(), stepRuns: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  eeSetupApi: setup,
}))

const StepsPanel = (await import('../apps/issue-radar-ee/ee/StepsPanel')).default
const { readRunsLink, resetRunsLink } = await import('../apps/issue-radar-ee/ee/stepsLink')

const step = (binding: string, name: string): Step => ({
  binding, step: name, kind: 'builtin', every_secs: 60, running: false, next_due_at: '',
  last_run: { run_id: 'r_00000001', binding, step: name, outcome: 'ok', login: 'shop-merger[bot]', ended_at: '2026-11-29T21:00:04Z', summary: 'merger: merged none' },
} as Step)

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
  resetRunsLink()
  setup.steps.mockResolvedValue({ steps: [step('gitlab-shop', 'merger'), step('gitlab-shop', 'triager')] })
  setup.stepRuns.mockResolvedValue({ runs: [step('gitlab-shop', 'merger').last_run], next_offset: null })
})

describe('the address that opens a step\'s runs (#539)', () => {
  it('opens the runs of the step it names, once, and leaves the address clean', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?runs=gitlab-shop.merger#/setup')
    wrap(<StepsPanel />)
    expect(await screen.findByTestId('ee-step-runs-gitlab-shop-merger')).toHaveTextContent('merger: merged none')
    expect(setup.stepRuns).toHaveBeenCalledWith('gitlab-shop', 'merger', 10)
    expect(screen.getByTestId('ee-step-history-gitlab-shop-merger')).toHaveTextContent('Hide runs')
    expect(screen.getByTestId('ee-step-history-gitlab-shop-triager')).toHaveTextContent('Last runs')
    expect(window.location.search).toBe('')
    expect(window.location.hash).toBe('#/setup')
    expect(readRunsLink()).toBeNull()
  })

  it('opens nothing for a value that is not <binding>.<step>', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?runs=gitlab-shop.deploy#/setup')
    wrap(<StepsPanel />)
    await waitFor(() => expect(screen.getByTestId('ee-step-history-gitlab-shop-merger')).toHaveTextContent('Last runs'))
    expect(setup.stepRuns).not.toHaveBeenCalled()
    expect(window.location.search).toBe('')
  })
})

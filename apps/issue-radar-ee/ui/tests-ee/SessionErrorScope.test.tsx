/**
 * Issue Radar EE: a failed Investigate (or Review) start is shown on the item it
 * happened on, not on the next one opened in the same pane.
 */
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import InvestigateButton from '../apps/issue-radar-ee/components/InvestigateButton'
import ReviewButton from '../apps/issue-radar-ee/components/ReviewButton'
import { itemKey } from '../apps/issue-radar-ee/lib/agentSession'
import type { Issue, PullRequest, RepoRef } from '../apps/issue-radar-ee/api'

const REF = { owner: 'acme', repo: 'widget', provider: 'gitlab', host: 'gitlab.example.com' } as RepoRef
const session = { error: null as Error | null, errorFor: null as string | null }
const hook = () => ({
  busy: false, error: session.error, errorFor: session.errorFor, concludedFor: null, openOlderSessions: vi.fn(),
})

vi.mock('../apps/issue-radar-ee/lib/investigate', () => ({
  useInvestigate: () => ({ investigate: vi.fn(), ...hook() }),
}))
vi.mock('../apps/issue-radar-ee/lib/review', () => ({
  useReviewPr: () => ({ reviewPr: vi.fn(), ...hook() }),
}))
vi.mock('../apps/issue-radar-ee/api', async (orig) => {
  const real = await orig<typeof import('../apps/issue-radar-ee/api')>()
  return {
    ...real,
    issueRadarApi: {
      ...real.issueRadarApi,
      getInvestigation: vi.fn(async (_ref: RepoRef, number: number) => ({
        owner: 'acme', repo: 'widget', number, investigation: null,
      })),
    },
  }
})

const issue = (number: number) => ({ number, title: `Issue ${number}`, labels: [], state: 'open' }) as unknown as Issue
const pull = (number: number) => ({ number, title: `MR ${number}`, labels: [], state: 'open' }) as unknown as PullRequest

function pane(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const wrap = (n: React.ReactNode) => <QueryClientProvider client={client}>{n}</QueryClientProvider>
  const view = render(wrap(node))
  return { open: (n: React.ReactNode) => view.rerender(wrap(n)) }
}

beforeEach(() => {
  session.error = new Error('the gateway refused the request')
})

describe('a failed start', () => {
  it('shows on the issue it happened on and not on the next issue in the same pane', async () => {
    session.errorFor = itemKey(REF, 14)
    const { open } = pane(<InvestigateButton repoRef={REF} issue={issue(14)} />)
    expect(await screen.findByText('the gateway refused the request')).toBeTruthy()

    open(<InvestigateButton repoRef={REF} issue={issue(13)} />)
    const button = await screen.findByRole('button', { name: /investigate/i })
    await vi.waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false))
    expect(screen.queryByText('the gateway refused the request')).toBeNull()
    expect(button.getAttribute('title') ?? '').not.toContain('the gateway refused')
  })

  it('does the same for a merge request review', async () => {
    session.errorFor = itemKey(REF, 58, 'pull')
    const { open } = pane(<ReviewButton repoRef={REF} pull={pull(58)} />)
    expect(await screen.findByText('the gateway refused the request')).toBeTruthy()

    open(<ReviewButton repoRef={REF} pull={pull(59)} />)
    await vi.waitFor(() => expect(screen.queryByText('the gateway refused the request')).toBeNull())
    const button = await screen.findByRole('button', { name: /review/i })
    expect(button.getAttribute('title') ?? '').not.toContain('the gateway refused')
  })
})

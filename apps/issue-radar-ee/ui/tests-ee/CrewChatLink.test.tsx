/**
 * #662: "<crew>'s chat" on the page of an issue or a merge request that a crew of this gateway
 * works on.
 *
 *   - an issue a crew of this gateway holds: the button with its name; a click switches to the
 *     crew's chat and sends nothing
 *   - an issue with no crew, a crew that finished, a crew of another gateway (not in this
 *     gateway's crew list), a retired crew: no button
 *   - a merge request a crew opened (`pr_number`): the button
 *   - a chat that no longer exists: says so
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import type { CrewFabricItem, CrewPhase } from '../apps/issue-radar-ee/pipeline/api'

const fabric = vi.fn()
const switched = vi.fn()
const navigated = vi.fn()
vi.mock('../apps/issue-radar-ee/pipeline/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/pipeline/api')>()
  return { ...real, autoTriagePipelineApi: { ...real.autoTriagePipelineApi, crewFabric: fabric } }
})
vi.mock('../apps/issue-radar-ee/ee/chatSlice', () => ({ switchSlot: (key: string) => ({ type: 'switch', key }) }))
vi.mock('../apps/issue-radar-ee/ee/store', () => ({
  useAppDispatch: () => (action: { key: string }) => ({ unwrap: () => switched(action.key) }),
}))
vi.mock('../apps/issue-radar-ee/ee/router', () => ({ useNavigate: () => navigated }))
const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))

const { default: CrewChatLink, crewOnIt } = await import('../apps/issue-radar-ee/ee/CrewChatLink')

const REPO = { owner: 'ee', repo: 'app', provider: 'gitlab' as const, host: 'gitlab.example.com' }
const crew = (id: string, name: string, over: Record<string, unknown> = {}) => ({
  schema: 1, id, name, avatar_seed: name, avatar_variant: null, agent: 'kirocrew', model: '', extra_prompt: '', labels: [],
  auto_resolve_conflicts: false, auto_merge: false, unattended: true, max_open: 3, worktree_root: '',
  slot_key: `crew-${id}`, enabled: true, paused_reason: '', created_at: '2026-12-01T00:00:00Z', retired_at: null, ...over,
})
const item = (crewId: string, number: number, phase: CrewPhase, pr: number | null = null): CrewFabricItem => (
  { number, crew_id: crewId, title: '', next: '', pr_number: pr, phase, timeline: [] })

let qc: QueryClient
function wrap(node: ReactNode) {
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>)
}
/** The work items read and drawn. */
const settled = () => waitFor(() => { expect(fabric).toHaveBeenCalled(); expect(qc.isFetching()).toBe(0) })

beforeEach(() => {
  vi.clearAllMocks()
  switched.mockResolvedValue(undefined)
  ctx.value = { crews: [crew('c_beo', 'Beowolf'), crew('c_old', 'Old', { retired_at: '2026-12-02T00:00:00Z' })] }
  fabric.mockResolvedValue({ schema: 1, owner: 'ee', repo: 'app', phases: [], items: [
    item('c_beo', 31, 'implementing'), item('c_beo', 32, 'awaiting-ci', 40), item('c_beo', 20, 'resolved', 21),
    item('c_far', 33, 'implementing'), item('c_old', 34, 'implementing')] })
})

describe("the crew's chat (#662)", () => {
  it('an issue a crew of this gateway holds: its name; a click switches to its chat and sends nothing', async () => {
    wrap(<CrewChatLink repoRef={REPO} kind="issue" number={31} />)
    const btn = await screen.findByTestId('ee-crew-chat')
    expect(btn).toHaveTextContent("Beowolf's chat")
    await userEvent.click(btn)
    await waitFor(() => { expect(navigated).toHaveBeenCalledWith('/chat') })
    expect(switched).toHaveBeenCalledWith('crew-c_beo')
    expect(switched).toHaveBeenCalledTimes(1)
  })

  it('a merge request a crew of this gateway opened: the button', async () => {
    wrap(<CrewChatLink repoRef={REPO} kind="pull" number={40} />)
    expect(await screen.findByTestId('ee-crew-chat')).toHaveTextContent("Beowolf's chat")
  })

  it.each([
    ['no crew', 'issue', 99], ['a finished item', 'issue', 20], ['a finished item\'s merge request', 'pull', 21],
    ['a crew of another gateway', 'issue', 33], ['a retired crew', 'issue', 34], ['an issue number as a merge request', 'pull', 31],
  ] as const)('no button for %s', async (_name, kind, number) => {
    const { container } = wrap(<CrewChatLink repoRef={REPO} kind={kind} number={number} />)
    await settled()
    expect(container).toBeEmptyDOMElement()
  })

  it('a chat that no longer exists says so', async () => {
    switched.mockRejectedValue(new Error('404'))
    wrap(<CrewChatLink repoRef={REPO} kind="issue" number={31} />)
    await userEvent.click(await screen.findByTestId('ee-crew-chat'))
    expect(await screen.findByTestId('ee-crew-chat-gone')).toBeInTheDocument()
    expect(navigated).not.toHaveBeenCalled()
  })

  it('crewOnIt reads live items of crews in this gateway only', () => {
    const crews = [crew('c_beo', 'Beowolf')]
    expect(crewOnIt(undefined, crews, 'issue', 31)).toBeNull()
    expect(crewOnIt([item('c_beo', 31, 'claimed')], undefined, 'issue', 31)).toBeNull()
    expect(crewOnIt([item('c_beo', 31, 'claimed')], crews, 'issue', 31)?.name).toBe('Beowolf')
    expect(crewOnIt([item('c_beo', 31, 'yielded')], crews, 'issue', 31)).toBeNull()
  })
})

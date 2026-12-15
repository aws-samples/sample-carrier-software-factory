/**
 * Issue Radar EE (#441): the issue page itself carries "Open a chat". The page is rendered as the
 * upstream tests render it (`IssueRadarIssueDetailCoverage.test.tsx`: the API and the context
 * mocked, the heavy children stubbed) and the button is found in it, then pressed.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import * as rx from './eeown-routeFixtures'

const api = vi.hoisted(() => ({
  chatFolder: vi.fn(),
  issueDetail: vi.fn(), issueAi: vi.fn(), applyLabels: vi.fn(), setIssueState: vi.fn(), setIssueAssignees: vi.fn(), deps: vi.fn(),
}))
const call = vi.hoisted(() => vi.fn())
const navigate = vi.hoisted(() => vi.fn())
const chat = vi.hoisted(() => ({
  chatSlotDetail: vi.fn(), chatFolders: vi.fn(), createChatFolder: vi.fn(),
  createChatSlot: vi.fn(), chatSlotProject: vi.fn(), deleteChatSlot: vi.fn(), chatMode: vi.fn(),
}))
const sendTurn = vi.hoisted(() => vi.fn())
const ctx = vi.hoisted(() => ({ value: {} as Record<string, unknown> }))

vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<object>()), issueRadarApi: api, setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))
vi.mock('@kirocrew/app-sdk', () => ({ useNavigate: () => navigate }))
vi.mock('../api/client', () => ({ api: chat }))
vi.mock('../chat-core/transport/sendTurn', () => ({ sendTurn }))
vi.mock('../utils/seedReceipt', () => ({ settleSeedReceipt: async () => ({ ran: true }) }))
vi.mock('../apps/issue-radar-ee/components/RefMarkdown', () => ({ default: ({ content }: { content: string }) => <div>{content}</div> }))
vi.mock('../apps/issue-radar-ee/components/InvestigateButton', () => ({ default: () => <div>investigate</div> }))
vi.mock('../apps/issue-radar-ee/components/AiSummaryCard', () => ({ default: () => <div /> }))

const IssueDetail = (await import('../apps/issue-radar-ee/components/IssueDetail')).default

const URL304 = 'https://gitlab.example.com/northwind/storefront/-/issues/304'
const ROW = {
  number: 304, title: 'The download button', url: URL304, labels: ['tier::2'], comments: 0, state: 'open',
  author: 'alice', updated_at: '2026-07-02T00:00:00Z', created_at: '2026-07-01T00:00:00Z', assignees: [], body: 'Body',
}

beforeEach(() => {
  for (const f of [...Object.values(api), call, navigate, sendTurn, ...Object.values(chat)]) f.mockReset()
  call.mockRejectedValue(new Error('no gateway'))
  api.chatFolder.mockResolvedValue({ folder_id: 'folder-1' })  // #566: the gateway's kept folder
  api.issueDetail.mockRejectedValue(new Error('no detail'))
  api.issueAi.mockRejectedValue(new Error('no ai'))
  api.deps.mockResolvedValue(rx.MID_RUN)
  chat.createChatSlot.mockResolvedValue({ key: 'new-session-1' })
  chat.chatMode.mockResolvedValue({ ok: true })
  sendTurn.mockResolvedValue({ status: 'accepted' })
  ctx.value = {
    active: rx.REPO, issues: [ROW], pulls: [], colorByName: new Map(), memberRoleByLogin: new Map(), repoLabels: [],
    countByLabel: new Map(), canWrite: true, stateFilter: 'open', me: 'alice', repoSettings: { workspace_path: '' },
    refreshPrefs: { detailPollMs: 30_000, pollInBackground: false },
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    openRef: vi.fn(),
  }
})

describe('the issue page', () => {
  it('has "Open a chat", and pressing it opens a chat about this issue and its route', async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <IssueDetail issue={ROW as never} />
      </QueryClientProvider>,
    )
    const button = await screen.findByTestId('ee-issue-route-chat')
    expect(screen.getByRole('button', { name: 'Open a chat' })).toBe(button)
    await userEvent.click(button)
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=new-session-1'))
    const message = (sendTurn.mock.calls[0][0] as { message: string }).message
    expect(message).toContain('issue #304 in northwind/storefront')
    expect(message).toContain('Parent: #300 "CSV export"')
    expect(message).toContain('  #304 "The download button": taken <- this issue')
  })
})

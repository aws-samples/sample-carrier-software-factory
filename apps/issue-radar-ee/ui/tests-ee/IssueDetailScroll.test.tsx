/**
 * Issue Radar EE (#590): the design-ready card and the needs-you card scroll with the issue page.
 *
 * The page's header (`DetailHeader`) is standing furniture above the `sm:` breakpoint: only
 * `<main>` and `<aside>` under it scroll, in the height the header leaves. When the design card
 * (or the needs-you card) was rendered inside the header's `extra`, a tall card -- a design of
 * many steps -- took its height out of those columns and left the rest of the issue (summary,
 * description, timeline) in a slit a few lines high with its own hidden scrolling.
 *
 * The fix moves both cards to the top of `<main>`, the scrolling column, above the crew's
 * question. These tests prove the structural invariant that holds the fix: both cards are inside
 * `<main>` and NOT inside the header's `<header>` landmark, so the header's height no longer grows
 * with the issue's data. The pixel-level before/after (heights, one scroller at 390px) is shown by
 * the screenshots on the merge request; jsdom does no layout.
 *
 * The page is rendered as the upstream coverage test renders it: the API and context mocked, the
 * heavy children stubbed.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'

const api = vi.hoisted(() => ({
  issueDetail: vi.fn(), issueAi: vi.fn(), applyLabels: vi.fn(), setIssueState: vi.fn(), setIssueAssignees: vi.fn(), deps: vi.fn(),
}))
const navigate = vi.hoisted(() => vi.fn())
const ctx = vi.hoisted(() => ({ value: {} as Record<string, unknown> }))

vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<object>()), issueRadarApi: api,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))
vi.mock('@kirocrew/app-sdk', () => ({ useNavigate: () => navigate }))

// The design card and the needs-you card are the subjects; stub them to a node we can locate.
vi.mock('../apps/issue-radar-ee/ee/DesignCard', () => ({
  default: () => <div data-testid="ee-design-card-stub">design card</div>,
  useIsDesignIssue: () => false,
}))
vi.mock('../apps/issue-radar-ee/ee/IssueNeedsYouCard', () => ({
  default: () => <div data-testid="ee-needs-you-stub">needs you</div>,
  IssueQuestion: () => <div data-testid="ee-question-stub">question</div>,
}))
// The remaining heavy children are not the subject; stub them so the page mounts.
vi.mock('../apps/issue-radar-ee/ee/RouteChatButton', () => ({ default: () => <div>route chat</div> }))
vi.mock('../apps/issue-radar-ee/ee/DesignPartsPanel', () => ({ default: () => <div /> }))
vi.mock('../apps/issue-radar-ee/components/RefMarkdown', () => ({ default: ({ content }: { content: string }) => <div>{content}</div> }))
vi.mock('../apps/issue-radar-ee/components/InvestigateButton', () => ({ default: () => <div>investigate</div> }))
vi.mock('../apps/issue-radar-ee/components/AiSummaryCard', () => ({ default: () => <div /> }))

const IssueDetail = (await import('../apps/issue-radar-ee/components/IssueDetail')).default

const ROW = {
  number: 304, title: 'The download button', url: 'https://gitlab.example.com/northwind/storefront/-/issues/304',
  labels: ['tier::2'], comments: 0, state: 'open', author: 'alice',
  updated_at: '2026-07-02T00:00:00Z', created_at: '2026-07-01T00:00:00Z', assignees: [], body: 'Body',
}

beforeEach(() => {
  for (const f of [...Object.values(api), navigate]) f.mockReset()
  api.issueDetail.mockRejectedValue(new Error('no detail'))
  api.issueAi.mockRejectedValue(new Error('no ai'))
  api.deps.mockResolvedValue(null)
  ctx.value = {
    active: { owner: 'northwind', repo: 'storefront', host: 'gitlab.example.com' },
    issues: [ROW], pulls: [], colorByName: new Map(), memberRoleByLogin: new Map(), repoLabels: [],
    countByLabel: new Map(), canWrite: true, stateFilter: 'open', me: 'alice', repoSettings: { workspace_path: '' },
    refreshPrefs: { detailPollMs: 30_000, pollInBackground: false },
    listDetail: { isMobile: false, showList: true, showDetail: true, openDetail: vi.fn(), closeDetail: vi.fn() },
    openRef: vi.fn(),
  }
})

function renderPage() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <IssueDetail issue={ROW as never} />
    </QueryClientProvider>,
  )
}

describe('the design and needs-you cards scroll with the issue page (#590)', () => {
  it('renders the design card inside <main>, not in the sticky header', async () => {
    renderPage()
    const card = await screen.findByTestId('ee-design-card-stub')
    const main = screen.getByRole('main')
    const header = screen.getByRole('banner')
    expect(main).toContainElement(card)
    expect(header).not.toContainElement(card)
  })

  it('renders the needs-you card inside <main>, not in the sticky header', async () => {
    renderPage()
    const card = await screen.findByTestId('ee-needs-you-stub')
    const main = screen.getByRole('main')
    const header = screen.getByRole('banner')
    expect(main).toContainElement(card)
    expect(header).not.toContainElement(card)
  })

  it('keeps both cards above the crew question in the scrolling column', async () => {
    renderPage()
    const main = screen.getByRole('main')
    await within(main).findByTestId('ee-design-card-stub')
    const order = [...main.querySelectorAll('[data-testid]')]
      .map((n) => n.getAttribute('data-testid'))
      .filter((t) => t === 'ee-design-card-stub' || t === 'ee-needs-you-stub' || t === 'ee-question-stub')
    expect(order).toEqual(['ee-design-card-stub', 'ee-needs-you-stub', 'ee-question-stub'])
  })
})

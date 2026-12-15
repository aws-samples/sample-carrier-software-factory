/**
 * Issue Radar EE: designing a large issue from its page, on fixtures of the design
 * routes (`designFixtures.ts`).
 *
 *   - DesignCard       — mockup views 5 and 7 on the issue page, the chat at work,
 *                        the hand-over and what a refusal says; where it is not shown.
 *   - useDesignChat    — the chat is linked before its first message; an existing
 *                        chat is opened again, never started twice.
 *   - useIsDesignIssue — which issues are designed and not investigated.
 *   - designApi        — the route paths and bodies.
 */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { Design } from '../apps/issue-radar-ee/ee/designApi'
import * as fx from './eeown-designFixtures'

/** What happened, in order: route calls, chat sessions made, linked, written to, opened. */
let log: string[]
const call = vi.fn()
const navigate = vi.fn()
/**
 * The host's chat REST client, the one thing under the app's stand-ins for the chat store
 * (`ee/chatSlice.ts`). The stand-ins themselves, `ee/store.ts` and `ee/router.tsx`, are NOT
 * mocked: the page runs here on what it runs on in the built bundle. Mocking
 * `react-router-dom` and the host store instead is how a file that imported them passed
 * its tests and crashed the page on a real gateway.
 */
const chat = {
  chatSlotDetail: vi.fn(), chatFolders: vi.fn(), createChatFolder: vi.fn(),
  createChatSlot: vi.fn(), chatSlotProject: vi.fn(), deleteChatSlot: vi.fn(), chatMode: vi.fn(),
}
const sendTurn = vi.fn()
const settle = vi.fn()
const openSettings = vi.fn()
/** The chat session the gateway makes: `createChatSlot(…, memory_mode, title, …, folder_id, …, skipSessionFolder, …)`. */
const created = () => chat.createChatSlot.mock.calls.map((c) => ({ memory_mode: c[4], title: c[5], folder_id: c[7], skipSessionFolder: c[9] }))

vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const mod = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  // #566: the gateway answers the repository's chat folder by its kept id.
  return { ...mod, setupCall: call, issueRadarApi: { ...mod.issueRadarApi, chatFolder: async () => ({ folder_id: 'folder-1' }) } }
})
// The card of a handed-over design opens its last merge request's page through the app's context.
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ({ active: fx.REPO, setSelectedPull: vi.fn(), setPrStateFilter: vi.fn(), openPulls: vi.fn(), openSettings }) }))
// What the host gives an app to navigate with; `ee/router.tsx` stands on it.
vi.mock('@kirocrew/app-sdk', () => ({ useNavigate: () => navigate }))
vi.mock('../api/client', () => ({ api: chat }))
vi.mock('../chat-core/transport/sendTurn', () => ({ sendTurn }))
vi.mock('../utils/seedReceipt', () => ({ settleSeedReceipt: settle }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const DesignCard = (await import('../apps/issue-radar-ee/ee/DesignCard')).default
const { useIsDesignIssue } = await import('../apps/issue-radar-ee/ee/DesignCard')
const { designApi, designTierOf } = await import('../apps/issue-radar-ee/ee/designApi')
const copy = await import('../apps/issue-radar-ee/ee/issuesCopy')

const DESIGN_Q = `/design?owner=northwind&repo=storefront&provider=gitlab&host=${fx.HOST}&number=142`
const TARGET = { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: fx.HOST, number: 142 }

let client: QueryClient
function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

/** `GET /needs-you` with nothing on the list: the page reads only its `tiers`. */
const needsYou = (tiers: unknown) => ({ counts: { total: 0, issues: 0, pulls: 0, stopped: 0 }, groups: [], tiers, as_of: null, stale: false })

/** What the gateway answers; `routes` keeps the latest answer per `METHOD path` (the query string of a GET cut to its route). */
let routes: Record<string, unknown>
function gateway(design: Design | null, more: Record<string, unknown> = {}) {
  routes = { 'GET /design': { design }, 'GET /needs-you': needsYou(fx.TIERS), 'PUT /design/session': { design: fx.DESIGNING }, ...more }
  call.mockImplementation(async (method: string, path: string) => {
    const route = `${method} ${path.split('?')[0]}`
    log.push(route)
    const hit = routes[route]
    if (hit instanceof Error) throw hit
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
}
const calls = (method: string, route: string) => call.mock.calls.filter((c) => c[0] === method && String(c[1]).split('?')[0] === route)
const card = () => screen.findByTestId('ee-design-card')
/** Past the hand-over the design's progress card stands in the same place (`DesignParts.test.tsx`). */
const progress = () => screen.findByTestId('ee-design-progress')
const page = (labels: string[] = ['bug', 'tier::3'], state = 'open') =>
  wrap(<DesignCard repoRef={fx.REPO} number={fx.NUMBER} title={fx.TITLE} labels={labels} state={state} />)
const gone = () => Object.assign(new Error('no such session'), { status: 404 })

beforeEach(() => {
  log = []
  for (const f of [call, navigate, sendTurn, settle, ...Object.values(chat)]) f.mockReset()
  chat.createChatSlot.mockImplementation(async () => { log.push('createSlot'); return { key: 'new-session-1' } })
  chat.chatSlotProject.mockImplementation(async (key: string, project: string) => { log.push(`project ${key} ${project}`) })
  chat.deleteChatSlot.mockImplementation(async (key: string) => { log.push(`deleteSlot ${key}`) })
  chat.chatSlotDetail.mockResolvedValue({})
  chat.chatMode.mockImplementation(async (mode: string, key: string) => { log.push(`mode ${key} ${mode}`); return { ok: true } })
  sendTurn.mockImplementation(async ({ slot }: { slot: string }) => { log.push(`sendTurn ${slot}`); return { status: 'accepted' } })
  settle.mockResolvedValue({ ran: true })
  navigate.mockImplementation((to: string) => { log.push(`navigate ${to}`) })
})

describe('view 5: too large to build without a design', () => {
  it('says why the issue needs the person and offers "Design in chat"', async () => {
    gateway(null)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'none')
    expect(box).toHaveTextContent('Too large to build without a design')
    expect(box).toHaveTextContent('Tier 3. You agree on the design in a chat, then hand the steps over. The crews build them.')
    expect(within(box).getByRole('button')).toHaveTextContent('Design in chat')
    expect(call).toHaveBeenCalledWith('GET', DESIGN_Q)
  })

  it.each([
    ['an issue of a tier the crews build alone', ['tier::2'], 'open'],
    ['an issue without a tier', ['bug'], 'open'],
    ['a closed issue', ['tier::3'], 'closed'],
  ])('shows nothing on %s', async (_name, labels, state) => {
    gateway(null)
    const { container } = page(labels, state)
    await waitFor(() => expect(calls('GET', '/design')).toHaveLength(1))
    await waitFor(() => expect(calls('GET', '/needs-you')).toHaveLength(1))
    expect(container).toBeEmptyDOMElement()
  })

  it("reads the repository's own design tiers, and the gateway's default when they cannot be read", async () => {
    gateway(null, { 'GET /needs-you': needsYou({ design: ['size: large'] }) })
    const own = page(['size: large'])
    expect(await card()).toHaveTextContent('Size: large. You agree on the design in a chat')
    own.unmount()
    gateway(null, { 'GET /needs-you': new SetupApiError(500, 'internal', 'boom') })
    page(['tier:T4'])
    expect(await card()).toHaveTextContent('Tier T4. You agree on the design in a chat')
  })
})

describe('"Design in chat": the chat is opened, linked, then written to', () => {
  it('starts the design, opens a chat in the design clone, links it BEFORE the first message, then shows the chat', async () => {
    gateway(null, { 'POST /design/start': fx.START })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Design in chat' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=new-session-1'))
    expect(calls('POST', '/design/start')).toEqual([['POST', '/design/start', TARGET]])
    // One chat, in the app's folder, with no folder of its own, working in the design clone.
    expect(created()).toEqual([{ folder_id: 'folder-1', title: 'Design: #142 Offline mode for the cart', memory_mode: 'persistent', skipSessionFolder: true }])
    expect(chat.chatSlotProject.mock.calls).toEqual([['new-session-1', fx.START.workspace_path]])
    expect(calls('PUT', '/design/session')).toEqual([['PUT', '/design/session', { ...TARGET, session: 'new-session-1' }]])
    // The first message is the gateway's text, unchanged.
    expect(sendTurn).toHaveBeenCalledWith({ message: fx.START.prompt, slot: 'new-session-1' })
    const order = log.filter((l) => /^(POST \/design\/start|createSlot|project|PUT \/design\/session|mode|sendTurn|navigate)/.test(l))
    // The chat page is opened on that session: the host reads it from `?sid=`. #304: the
    // person's chat is in the trusted mode before its first message.
    expect(order).toEqual(['POST /design/start', 'createSlot', `project new-session-1 ${fx.START.workspace_path}`, 'PUT /design/session', 'mode new-session-1 trust', 'sendTurn new-session-1', 'navigate /chat?sid=new-session-1'])
    expect(chat.deleteChatSlot).not.toHaveBeenCalled()
  })

  it.each([
    ['not_a_design_issue', 409, 'This issue has no tier that needs a design.'],
    ['repo_not_bound', 404, 'This repository is not set up for the crews yet. Finish its setup in Settings.'],
    ['operator_missing', 409, 'The app has no access token of yours for this code host. Add it in the settings of the repository.'],
    ['clone_failed', 502, 'The repository could not be cloned for the design chat.'],
    ['prompt_unreadable', 502, 'The design instructions could not be read from the default branch.'],
    // What the code host did (refused, did not answer, answered without the account) is in the gateway's words only.
    ['forge_error', 502, "The gateway's words for forge_error."],
    ['busy', 409, 'The design chat is being opened already. Try again in a moment.'],
  ])('a start refused with %s says so and opens nothing', async (code, status, sentence) => {
    gateway(null, { 'POST /design/start': new SetupApiError(status, code, `the gateway's words for ${code}`) })
    page()
    await userEvent.click(within(await card()).getByRole('button'))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent(sentence)
    expect(screen.getByTestId('ee-design-error')).toHaveAttribute('role', 'alert')
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(sendTurn).not.toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
    // The button is there for another try.
    expect(within(await card()).getByRole('button', { name: 'Design in chat' })).toBeInTheDocument()
  })

  it("a start refused for want of the person's token leads to the line that takes it (#32)", async () => {
    gateway(null, { 'POST /design/start': new SetupApiError(409, 'operator_missing', 'this gateway has no token of yours') })
    page()
    await userEvent.click(within(await card()).getByRole('button'))
    await userEvent.click(await screen.findByTestId('ee-design-add-token'))
    // "Your account" in this repository's settings: the same call the Overview's tile makes.
    expect(openSettings).toHaveBeenCalledWith({ kind: 'repo', ...fx.REPO })
    // No other refusal offers it.
    gateway(null, { 'POST /design/start': new SetupApiError(502, 'clone_failed', 'no') })
    await userEvent.click(within(await card()).getByRole('button', { name: 'Design in chat' }))
    await waitFor(() => expect(screen.getByTestId('ee-design-error')).toHaveTextContent('The repository could not be cloned for the design chat.'))
    expect(screen.queryByTestId('ee-design-add-token')).toBeNull()
  })

  it("a refusal with a code this page has no sentence for shows the gateway's words as text", async () => {
    gateway(null, { 'POST /design/start': new SetupApiError(400, 'bad_request', 'owner, repo and a <b>positive</b> issue number are required') })
    page()
    await userEvent.click(within(await card()).getByRole('button'))
    const alert = await screen.findByTestId('ee-design-error')
    expect(alert).toHaveTextContent('Owner, repo and a <b>positive</b> issue number are required.')
    expect(alert.querySelector('b')).toBeNull()
  })

  it('a link that fails removes the empty chat, sends no message and stays on the issue page', async () => {
    gateway(null, { 'POST /design/start': fx.START, 'PUT /design/session': new SetupApiError(404, 'design_not_started', 'no design was started for #142') })
    page()
    await userEvent.click(within(await card()).getByRole('button'))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('No design was started for this issue yet. Press Design in chat.')
    expect(chat.deleteChatSlot).toHaveBeenCalledWith('new-session-1')
    expect(sendTurn).not.toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
  })

  it('a first message that never ran removes the chat and says why', async () => {
    gateway(null, { 'POST /design/start': fx.START })
    settle.mockResolvedValue({ ran: false, reason: 'The chat did not take the first message.' })
    page()
    await userEvent.click(within(await card()).getByRole('button'))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('The chat did not take the first message.')
    expect(chat.deleteChatSlot).toHaveBeenCalledWith('new-session-1')
    expect(navigate).not.toHaveBeenCalled()
  })

  it('a second press while the chat is being opened starts nothing twice', async () => {
    let release: (v: unknown) => void = () => {}
    gateway(null, { 'POST /design/start': fx.START })
    call.mockImplementation(async (method: string, path: string) => {
      if (method === 'POST' && path === '/design/start') return new Promise((resolve) => { release = resolve })
      return routes[`${method} ${path.split('?')[0]}`]
    })
    page()
    const button = within(await card()).getByRole('button')
    await userEvent.click(button)
    await waitFor(() => expect(button).toHaveTextContent('Opening…'))
    expect(button).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(button)
    expect(calls('POST', '/design/start')).toHaveLength(1)
    release(fx.START)
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=new-session-1'))
    expect(chat.createChatSlot).toHaveBeenCalledTimes(1)
  })
})

describe('a design with a chat', () => {
  it('says whom the chat acts as and opens the linked chat again, without a second start', async () => {
    gateway(fx.DESIGNING)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'designing')
    expect(box).toHaveTextContent('You are designing this in a chat')
    expect(screen.getByTestId('ee-design-acts-as')).toHaveTextContent('Acts as you: maria.keller on northwind/storefront')
    await userEvent.click(within(box).getByRole('button', { name: 'Open the design chat' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/chat?sid=${fx.SESSION}`))
    expect(chat.chatSlotDetail).toHaveBeenCalledWith(fx.SESSION, 1)
    expect(calls('POST', '/design/start')).toHaveLength(0)
    expect(calls('PUT', '/design/session')).toHaveLength(0)
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(sendTurn).not.toHaveBeenCalled()
  })

  it('when the linked chat was deleted, starts again in the same design and links the new chat', async () => {
    gateway(fx.DESIGNING, { 'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true } })
    chat.chatSlotDetail.mockRejectedValue(gone())
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open the design chat' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=new-session-1'))
    expect(calls('POST', '/design/start')).toHaveLength(1)
    expect(calls('PUT', '/design/session')[0][2]).toEqual({ ...TARGET, session: 'new-session-1' })
  })

  it('a chat that cannot be read right now is not taken for a deleted one', async () => {
    gateway(fx.DESIGNING)
    chat.chatSlotDetail.mockRejectedValue(Object.assign(new Error('the gateway did not answer'), { status: 503 }))
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open the design chat' }))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('The gateway did not answer.')
    expect(calls('POST', '/design/start')).toHaveLength(0)
    expect(chat.createChatSlot).not.toHaveBeenCalled()
  })

  it('opens the chat another tab linked meanwhile, and makes no second one', async () => {
    gateway(null, { 'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true } })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Design in chat' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/chat?sid=${fx.SESSION}`))
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(calls('PUT', '/design/session')).toHaveLength(0)
  })

  it('stays on an open issue that lost its design tier: the design is still there', async () => {
    gateway(fx.DESIGNING)
    page(['bug'])
    expect(await card()).toHaveAttribute('data-state', 'designing')
  })

  it('is not shown on a closed issue whose design was not handed over, and is shown for one that was', async () => {
    gateway(fx.PROPOSED)
    const draft = page(['tier::3'], 'closed')
    await waitFor(() => expect(client.getQueryState(['issue-radar-ee', 'design', `gitlab/${fx.HOST}/northwind/storefront`, 142])?.status).toBe('success'))
    expect(draft.container).toBeEmptyDOMElement()
    draft.unmount()
    gateway(fx.HANDED_OVER)
    page(['tier::3'], 'closed')
    expect(await progress()).toHaveAttribute('data-state', 'handed_over')
  })

  it('after the hand-over a chat that was closed is not started again', async () => {
    gateway(fx.HANDED_OVER, { 'POST /design/start': fx.START })
    chat.chatSlotDetail.mockRejectedValue(gone())
    page()
    await userEvent.click(within(await progress()).getByRole('button', { name: 'Open the design chat' }))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('The design chat was closed. The design is handed over, so a new chat is not started for it.')
    expect(calls('POST', '/design/start')).toHaveLength(0)
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
  })
})

describe('view 7: design ready', () => {
  it('shows the file, the branch, the numbered steps with the tier they will get, and the three actions', async () => {
    gateway(fx.PROPOSED)
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'proposed')
    expect(box).toHaveTextContent('Design ready')
    expect(box).toHaveTextContent('docs/designs/offline-cart.mdon branchfeature/offline-cart')
    expect(box).toHaveTextContent('4 steps, each small enough for a crew:')
    expect(within(box).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      '1Cart store on IndexedDBtier 2What step 1 builds, in one line.', '2Sync endpoint with line-level mergetier 2What step 2 builds, in one line.',
      '3Service worker queue for offline changestier 2What step 3 builds, in one line.', '4Price change notice at checkouttier 2What step 4 builds, in one line.',
    ])
    // #583, !612 GPT round 10: the row shows the step's whole text, the text the hand-over posts.
    expect(within(box).getAllByRole('listitem')[0].querySelector('[data-testid="ee-design-step-text"]')).toHaveTextContent('What step 1 builds, in one line.')
    expect(within(box).getByRole('list')).toBeInTheDocument()
    expect(within(box).getAllByRole('button').map((b) => b.textContent)).toEqual(['Hand over to the factory', 'Change something'])
    const read = within(box).getByRole('link', { name: 'Read the design' })
    expect(read).toHaveAttribute('href', fx.PROPOSED.design_url)
    expect(read).toHaveAttribute('rel', 'noreferrer noopener')
    expect(screen.getByTestId('ee-design-acts-as')).toHaveTextContent('Acts as you: maria.keller on northwind/storefront')
  })

  it('a step summary that is no text does not break the card (#583)', async () => {
    gateway({ ...fx.PROPOSED, parts: fx.PROPOSED.parts.map((p, i) => (i === 0 ? { ...p, summary: { not: 'text' } as never } : p)) })
    page()
    const box = await card()
    expect(within(box).getAllByRole('listitem')[0].querySelector('[data-testid="ee-design-step-text"]')).toBeNull()
  })

  it("a step's text is its whole issue: the row shows the complete text the hand-over posts (#583)", async () => {
    const text = 'Shoppers lose the cart\r\nwhen the network drops.\n\n**Why now:** the sync step waits for it.\n\n**Done when** a test keeps 3 lines offline.'
    gateway({ ...fx.PROPOSED, parts: fx.PROPOSED.parts.map((p, i) => (i === 0 ? { ...p, summary: text } : p)) })
    page()
    const box = await card()
    const full = within(box).getAllByRole('listitem')[0].querySelector('[data-testid="ee-design-step-text"]')
    expect(full).toHaveTextContent('Shoppers lose the cart when the network drops.')
    expect(full).toHaveTextContent('Why now')
    expect(full).toHaveTextContent('test keeps 3 lines offline.')
  })

  it("a step's text is shown as Markdown, as its issue will show it: bold, a list, code (#768)", async () => {
    const text = '**What this is about:** the cart.\n\n- first item\n- second item\n\nThe store is `cartStore`.'
    gateway({ ...fx.PROPOSED, parts: fx.PROPOSED.parts.map((p, i) => (i === 0 ? { ...p, summary: text } : p)) })
    page()
    const box = await card()
    const full = within(box).getAllByRole('listitem')[0].querySelector('[data-testid="ee-design-step-text"]') as HTMLElement
    await waitFor(() => expect(full.querySelector('strong')).toHaveTextContent('What this is about:'))
    expect(Array.from(full.querySelectorAll('ul > li')).map((li) => li.textContent?.trim())).toEqual(['first item', 'second item'])
    expect(full.querySelector('code')).toHaveTextContent('cartStore')
    expect(full.textContent).not.toContain('**')
    expect(full.textContent).not.toContain('`')
    // The title stays plain text, beside the number.
    expect(within(box).getAllByRole('listitem')[0].querySelector('.flex-1')).toHaveTextContent('Cart store on IndexedDB')
  })

  it("a step's text runs no script and loads no picture of another host (#768)", async () => {
    const text = 'Before.\n\n<script>window.__ee768 = 1</script>\n\n![x](https://evil.example.com/pixel.png)\n\nAfter.'
    gateway({ ...fx.PROPOSED, parts: fx.PROPOSED.parts.map((p, i) => (i === 0 ? { ...p, summary: text } : p)) })
    page()
    const box = await card()
    const full = within(box).getAllByRole('listitem')[0].querySelector('[data-testid="ee-design-step-text"]') as HTMLElement
    await waitFor(() => expect(full).toHaveTextContent('After.'))
    expect(full.querySelector('script')).toBeNull()
    expect((window as unknown as { __ee768?: number }).__ee768).toBeUndefined()
    expect(Array.from(full.querySelectorAll('img')).map((img) => img.getAttribute('src'))).not.toContain('https://evil.example.com/pixel.png')
  })

  it('a step whose text is empty shows no box (#768)', async () => {
    gateway({ ...fx.PROPOSED, parts: fx.PROPOSED.parts.map((p, i) => (i === 0 ? { ...p, summary: '  \n ' } : p)) })
    page()
    const box = await card()
    expect(within(box).getAllByRole('listitem')[0].querySelector('[data-testid="ee-design-step-text"]')).toBeNull()
    expect(within(box).getAllByRole('listitem')[1].querySelector('[data-testid="ee-design-step-text"]')).not.toBeNull()
  })

  it('names the factory\'s scope label beside the tier when factory.yml works only issues that carry it (#167)', async () => {
    gateway(fx.PROPOSED, { 'GET /needs-you': { ...needsYou(fx.TIERS), scope_label: 'factory' } })
    page()
    const box = await card()
    expect(within(box).getAllByRole('listitem')[0].textContent).toBe('1Cart store on IndexedDBtier 2factoryWhat step 1 builds, in one line.')
  })

  it('says for every step what it comes after, the order the hand-over posts (#348)', async () => {
    const after = [[], [1], [], [2, 3]]
    gateway({ ...fx.PROPOSED, parts: fx.PROPOSED.parts.map((p, i) => ({ ...p, after: after[i] })) })
    page()
    const box = await card()
    expect(within(box).getAllByTestId('ee-design-after').map((e) => e.textContent)).toEqual([
      'waits for nothing', 'after 1', 'waits for nothing', 'after 2 and 3'])
    expect(copy.DESIGN_READY.after([1, 2, 5])).toBe('after 1, 2 and 5')
  })

  it('shows a step title as text, links only to an https address, and names no tier it does not know', async () => {
    gateway({ ...fx.PROPOSED, design_url: 'javascript:alert(1)', parts: [{ n: 1, title: '<img src=x onerror=alert(1)> Step' }] }, { 'GET /needs-you': needsYou({}) })
    page()
    const box = await card()
    expect(box).toHaveTextContent('1 step, small enough for a crew:')
    expect(within(box).getByRole('listitem')).toHaveTextContent('1<img src=x onerror=alert(1)> Step')
    expect(box.querySelector('img')).toBeNull()
    expect(within(box).queryByRole('link')).toBeNull()
  })

  it('"Change something" opens the design chat again', async () => {
    gateway(fx.PROPOSED)
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Change something' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/chat?sid=${fx.SESSION}`))
    expect(calls('POST', '/design/start')).toHaveLength(0)
  })
})

describe('the hand-over: one button on the page', () => {
  it('hands over the commit and the digest the card showed, then shows the design as handed over, and writes nothing into the chat', async () => {
    gateway(fx.PROPOSED, { 'POST /design/handover': { design: fx.HANDED_OVER } })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Hand over to the factory' }))
    await waitFor(async () => expect(await progress()).toHaveAttribute('data-state', 'handed_over'))
    expect(calls('POST', '/design/handover')).toEqual([['POST', '/design/handover', { ...TARGET, head: fx.HEAD, digest: fx.DIGEST }]])
    // The design card gives way to the card of a handed-over design; the hand-over button is gone.
    expect(screen.queryByTestId('ee-design-card')).toBeNull()
    expect(await progress()).toHaveTextContent('With the crews')
    expect(screen.queryByRole('button', { name: 'Hand over to the factory' })).toBeNull()
    expect(screen.queryByTestId('ee-design-error')).toBeNull()
    // The issue list and the needs-you rows are read again: the steps are issues now.
    await waitFor(() => expect(calls('GET', '/needs-you').length).toBeGreaterThan(1))
    expect(sendTurn).not.toHaveBeenCalled()
    // The person stays on the issue page.
    expect(navigate).not.toHaveBeenCalled()
  })

  it("a step's issue is a link only when its address is on the repository's own code host", async () => {
    gateway({ ...fx.HANDING_OVER, parts: fx.HANDING_OVER.parts.map((p) => (p.n === 2 ? { ...p, issue_url: 'https://evil.example.net/issues/144' } : p)) })
    page()
    const box = await card()
    expect(within(box).getByRole('link', { name: '#143' })).toHaveAttribute('href', `https://${fx.HOST}/northwind/storefront/-/issues/143`)
    expect(box).toHaveTextContent('#144')
    expect(within(box).queryByRole('link', { name: '#144' })).toBeNull()
  })

  it('a design that changed after it was read is refused, said so, and read again', async () => {
    gateway(fx.PROPOSED, { 'POST /design/handover': new SetupApiError(409, 'proposal_changed', 'the proposal is for another commit') })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Hand over to the factory' }))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('The design changed after you read it. It was loaded again: read the steps, then hand it over.')
    await waitFor(() => expect(calls('GET', '/design').length).toBeGreaterThan(1))
    expect(sendTurn).not.toHaveBeenCalled()
    expect(within(await card()).getByRole('button', { name: 'Hand over to the factory' })).not.toHaveAttribute('aria-disabled')
  })

  it('a hand-over cut short shows what exists and goes on with "Continue"', async () => {
    gateway(fx.HANDING_OVER, { 'POST /design/handover': { design: fx.HANDED_OVER } })
    page()
    const box = await card()
    expect(box).toHaveAttribute('data-state', 'handing_over')
    expect(within(box).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      '#143Cart store on IndexedDBtier 2', '#144Sync endpoint with line-level mergetier 2',
      'Service worker queue for offline changes', 'Price change notice at checkout',
    ])
    expect(screen.getByTestId('ee-design-unfinished')).toHaveTextContent('Not every step is an issue yet. If nothing changes in a moment, press Continue: the steps that exist are kept.')
    // Not said to be handed over before it is.
    expect(box).toHaveTextContent('Handing over to the factory')
    expect(box).not.toHaveTextContent('Handed over to the factory')
    expect(screen.queryByTestId('ee-design-error')).toBeNull()
    await userEvent.click(within(box).getByRole('button', { name: 'Continue' }))
    await waitFor(async () => expect(await progress()).toHaveAttribute('data-state', 'handed_over'))
    expect(calls('POST', '/design/handover')[0][2]).toEqual({ ...TARGET, head: fx.HEAD, digest: fx.DIGEST })
    expect(screen.queryByTestId('ee-design-unfinished')).toBeNull()
    expect(screen.queryByTestId('ee-design-error')).toBeNull()
  })

  it('when every step is an issue and only the end is missing, it does not say a step is missing', async () => {
    gateway({ ...fx.HANDED_OVER, state: 'handing_over' }, {
      'POST /design/handover': new SetupApiError(502, 'handover_incomplete', 'the steps are created, but the hand-over note on #142 is not written yet; press Continue'),
    })
    page()
    const box = await card()
    expect(screen.getByTestId('ee-design-unfinished')).toHaveTextContent('The steps are issues, but the hand-over is not finished. If nothing changes in a moment, press Continue.')
    expect(box).not.toHaveTextContent('Not every step')
    await userEvent.click(within(box).getByRole('button', { name: 'Continue' }))
    // What is missing is said in the gateway's own words.
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('The steps are created, but the hand-over note on #142 is not written yet; press Continue.')
    expect(screen.queryByTestId('ee-design-unfinished')).toBeNull()
  })

  it('a gateway without the hand-over route says the app cannot hand over yet', async () => {
    gateway(fx.PROPOSED)
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Hand over to the factory' }))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('This version of the app cannot hand a design over yet.')
  })

  it('a published design from a gateway that sends no digest: the button is off and the reason is the true one', async () => {
    // Today's gateway: the commit is published and the steps are listed, but there is no hand-over to pin.
    gateway({ ...fx.PROPOSED, digest: undefined })
    page()
    const box = await card()
    const button = within(box).getByRole('button', { name: 'Hand over to the factory' })
    expect(button).toHaveAttribute('aria-disabled', 'true')
    expect(button).toHaveAttribute('title', 'This version of the app cannot hand a design over yet.')
    expect(screen.getByTestId('ee-design-why-not')).toHaveTextContent('This version of the app cannot hand a design over yet.')
    expect(box).not.toHaveTextContent('Nothing is published yet')
    await userEvent.click(button)
    expect(calls('POST', '/design/handover')).toHaveLength(0)
    // The rest of the card is as for any finished design.
    expect(within(box).getByRole('link', { name: 'Read the design' })).toBeInTheDocument()
  })

  it.each([
    ['a second click while the design is written', new SetupApiError(409, 'busy', 'the design of #142 is being started; try again in a moment'), 'This design is being worked on right now. Try again in a moment.'],
    ['an issue that was closed meanwhile', new SetupApiError(409, 'not_a_design_issue', '#142 is closed'), 'This issue is closed, so its design is not handed over.'],
    ['a person who is not named for the repository', new SetupApiError(409, 'not_a_named_person', 'maria.keller is not among the people named'), 'You are not among the people named for this repository, so a hand-over by you would not count. Add yourself in the settings of the repository.'],
    ['steps the code host refused', new SetupApiError(502, 'handover_incomplete', 'steps 3, 4 of 4 are not created yet: the code host refused or did not answer; press Continue'), 'Steps 3, 4 of 4 are not created yet: the code host refused or did not answer; press Continue.'],
    ['a repository without a tier for the steps', new SetupApiError(409, 'no_part_tier', 'this repository has no tier below its design tiers for the steps of a design'), 'This repository has no tier below its design tiers for the steps of a design, or the repository has no label for it. Add a tier without needs_start to factory.yml (or name one in the settings), and create its label.'],
    ['a branch that is protected', new SetupApiError(409, 'branch_refused', 'feature/offline-cart is the default branch or protected on the code host'), 'Feature/offline-cart is the default branch or protected on the code host.'],
  ])('a hand-over refused for %s says that, and nothing about the chat or a tier', async (_name, refusal, sentence) => {
    gateway(fx.PROPOSED, { 'POST /design/handover': refusal })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Hand over to the factory' }))
    const alert = await screen.findByTestId('ee-design-error')
    expect(alert).toHaveTextContent(sentence)
    expect(alert).not.toHaveTextContent('chat is being opened')
    expect(alert).not.toHaveTextContent('no tier that needs a design')
  })

  it('cannot be pressed twice, nor without a published commit', async () => {
    let release: (v: unknown) => void = () => {}
    gateway(fx.PROPOSED)
    call.mockImplementation(async (method: string, path: string) => {
      if (method === 'POST' && path === '/design/handover') return new Promise((resolve) => { release = resolve })
      return routes[`${method} ${path.split('?')[0]}`]
    })
    const first = page()
    const button = within(await card()).getByRole('button', { name: 'Hand over to the factory' })
    await userEvent.click(button)
    await waitFor(() => expect(button).toHaveTextContent('Handing over…'))
    await userEvent.click(button)
    expect(calls('POST', '/design/handover')).toHaveLength(1)
    release({ design: fx.HANDED_OVER })
    await waitFor(async () => expect(await progress()).toHaveAttribute('data-state', 'handed_over'))
    first.unmount()

    call.mockClear()
    gateway({ ...fx.PROPOSED, head: null })
    page()
    const dead = within(await card()).getByRole('button', { name: 'Hand over to the factory' })
    expect(dead).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getByTestId('ee-design-why-not')).toHaveTextContent('Nothing is published yet, so there is nothing to hand over.')
    await userEvent.click(dead)
    expect(calls('POST', '/design/handover')).toHaveLength(0)
  })

})

describe('which issues are designed, not investigated', () => {
  function Probe({ labels, state }: { labels: string[]; state: string }) {
    return <span data-testid="probe">{String(useIsDesignIssue(fx.REPO, fx.NUMBER, labels, state))}</span>
  }
  it.each([
    ['open with a design tier', null, ['tier::3'], 'open', 'true'],
    ['open with a tier the crews build alone', null, ['tier::2'], 'open', 'false'],
    ['closed with a design tier and no design', null, ['tier::4'], 'closed', 'false'],
    ['open without a tier, with a design', fx.DESIGNING, ['bug'], 'open', 'true'],
    ['closed, with a design that was not handed over', fx.PROPOSED, ['tier::3'], 'closed', 'false'],
    ['closed, with a design that was handed over', fx.HANDED_OVER, ['bug'], 'closed', 'true'],
  ])('%s', async (_name, design, labels, state, expected) => {
    gateway(design)
    wrap(<Probe labels={labels} state={state} />)
    await waitFor(() => expect(calls('GET', '/design')).toHaveLength(1))
    await waitFor(() => expect(screen.getByTestId('probe')).toHaveTextContent(expected))
  })

  it.each([
    ['a repository that is not set up for the crews', new SetupApiError(404, 'repo_not_bound', 'not a repository this app is set up for')],
    ['a gateway without the design routes', new SetupApiError(404, '', '')],
  ])('%s keeps Investigate and shows no card', async (_name, refusal) => {
    gateway(null, { 'GET /design': refusal })
    const { container } = wrap(<><Probe labels={['tier::3']} state="open" /><DesignCard repoRef={fx.REPO} number={fx.NUMBER} title={fx.TITLE} labels={['tier::3']} state="open" /></>)
    await waitFor(() => expect(client.getQueryState(['issue-radar-ee', 'design', `gitlab/${fx.HOST}/northwind/storefront`, 142])?.status).toBe('error'))
    await waitFor(() => expect(screen.getByTestId('probe')).toHaveTextContent('false'))
    expect(container.querySelector('[data-testid="ee-design-card"]')).toBeNull()
  })

  it('a design that could not be read right now still offers the chat: the start reuses what exists', async () => {
    gateway(null, { 'GET /design': new SetupApiError(500, 'internal', 'boom'), 'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true } })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Design in chat' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/chat?sid=${fx.SESSION}`))
    expect(chat.createChatSlot).not.toHaveBeenCalled()
  })

  it('a page with the card and the probe asks each route once', async () => {
    gateway(fx.PROPOSED)
    wrap(<><Probe labels={['tier::3']} state="open" /><DesignCard repoRef={fx.REPO} number={fx.NUMBER} title={fx.TITLE} labels={['tier::3']} state="open" /></>)
    await card()
    expect(calls('GET', '/design')).toHaveLength(1)
    expect(calls('GET', '/needs-you')).toHaveLength(1)
  })
})

describe('designApi and the copy', () => {
  it('names the routes and sends no more than the contract', async () => {
    gateway(fx.PROPOSED, { 'POST /design/start': fx.START, 'POST /design/handover': { design: fx.HANDED_OVER } })
    await designApi.get(fx.REPO, 142)
    await designApi.start(fx.REPO, 142)
    await designApi.linkSession(fx.REPO, 142, fx.SESSION)
    await designApi.handover(fx.REPO, 142, { head: fx.HEAD, digest: fx.DIGEST })
    expect(call.mock.calls).toEqual([
      ['GET', DESIGN_Q],
      ['POST', '/design/start', TARGET],
      ['PUT', '/design/session', { ...TARGET, session: fx.SESSION }],
      ['POST', '/design/handover', { ...TARGET, head: fx.HEAD, digest: fx.DIGEST }],
    ])
  })

  it('finds the design tier by the repository tiers or the default ones', () => {
    expect(designTierOf(['bug', 'tier::3'], fx.TIERS)).toBe('tier::3')
    // By the exact name, as the gateway decides it at the start.
    expect(designTierOf(['Tier::3'], fx.TIERS)).toBeUndefined()
    expect(designTierOf(['tier::2'], fx.TIERS)).toBeUndefined()
    expect(designTierOf(['tier:T3'], undefined)).toBe('tier:T3')
    expect(designTierOf(['tier::3'], { design: ['size: large'] })).toBeUndefined()
    expect(designTierOf(['tier::4'], { design: [] })).toBe('tier::4')
  })

  it('has the sentences of the views', () => {
    expect(copy.DESIGN_CHAT.title(142, fx.TITLE)).toBe('Design: #142 Offline mode for the cart')
    expect(copy.DESIGN_CHAT.actsAs('maria.keller', 'northwind/storefront')).toBe('Acts as you: maria.keller on northwind/storefront')
    expect(copy.DESIGN_READY.steps(4)).toBe('4 steps, each small enough for a crew:')
    expect(copy.DESIGN_READY.handOver).toBe('Hand over to the factory')
    expect(copy.HANDED_OVER.titleUnderWay).toBe('Handing over to the factory')
    expect(copy.designRefusal(new SetupApiError(409, 'issue_closed', 'x'))).toBe('This issue is closed, so nothing is handed over for it.')
    expect(copy.designRefusal(new SetupApiError(409, 'not_proposed', 'x'))).toBe('There is no finished design to hand over yet. Open the design chat.')
    expect(copy.designRefusal(new SetupApiError(409, 'tracker_unsupported', 'x'))).toBe("This repository's issues live in a separate tracker. A design cannot be handed over there yet.")
    expect(copy.designRefusal(new Error('the chat folder could not be made'))).toBe('The chat folder could not be made.')
    expect(copy.designRefusal(new SetupApiError(500, 'internal', ''))).toBe('This did not work. Try again.')
    expect(copy.designRefusal(new SetupApiError(502, 'forge_error', 'cannot read issue #142: HTTP 403'))).toBe('Cannot read issue #142: HTTP 403.')
    expect(copy.designRefusal(new SetupApiError(502, 'forge_error', ''))).toBe('The code host did not answer.')
    // A host or a file name that opens the gateway's words keeps its spelling.
    expect(copy.designRefusal(new SetupApiError(502, 'forge_error', 'gitlab.example.com did not say who your token belongs to')))
      .toBe('gitlab.example.com did not say who your token belongs to.')
    expect(copy.designRefusal(new SetupApiError(502, 'forge_error', 'forge_error'), 'handover')).toBe('The code host did not answer.')
    // The same code, said for what was pressed.
    expect(copy.designRefusal(new SetupApiError(409, 'busy', 'x'))).toBe('The design chat is being opened already. Try again in a moment.')
    expect(copy.designRefusal(new SetupApiError(409, 'not_a_design_issue', 'x'))).toBe('This issue has no tier that needs a design.')
    expect(copy.designRefusal(new SetupApiError(404, 'not_a_design_issue', 'there is no issue #142'), 'handover')).toBe('There is no issue #142.')
    // The cause the fixed sentence does not carry follows it, in the gateway's words.
    expect(copy.designRefusal(new SetupApiError(409, 'clone_failed', '/x/repo is already there; remove it and start again')))
      .toBe('The repository could not be cloned for the design chat. /x/repo is already there; remove it and start again.')
    expect(copy.designRefusal(new SetupApiError(502, 'handover_incomplete', ''), 'handover')).toBe(copy.HANDED_OVER.unfinished)
  })
})

describe('a design has one chat: the chats that are not its own', () => {
  const LIVE = 'this design already has a chat that is open ("Design: #142 Offline mode for the cart"); open that chat and close the one just made, or close that chat before you start another. If the app has just started, try again in a moment'
  const others = () => screen.queryByTestId('ee-design-other-chats')

  it('a link refused because the design has an open chat removes the chat just made and opens the linked one', async () => {
    gateway(fx.DESIGNING, {
      'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true },
      'PUT /design/session': new SetupApiError(409, 'session_live', LIVE),
    })
    // The page did not find the linked chat at first (the app had just started); the gateway has it.
    chat.chatSlotDetail.mockRejectedValueOnce(gone())
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open the design chat' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/chat?sid=${fx.SESSION}`))
    expect(chat.deleteChatSlot).toHaveBeenCalledWith('new-session-1')
    expect(navigate).not.toHaveBeenCalledWith('/chat?sid=new-session-1')
    expect(sendTurn).not.toHaveBeenCalled()
    expect(screen.queryByTestId('ee-design-error')).toBeNull()
  })

  it('when the linked chat cannot be opened from here, says which chat is open and asks nothing about the removed one', async () => {
    gateway(fx.DESIGNING, {
      'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true },
      'PUT /design/session': new SetupApiError(409, 'session_live', LIVE),
    })
    chat.chatSlotDetail.mockRejectedValue(gone())
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open the design chat' }))
    const alert = await screen.findByTestId('ee-design-error')
    expect(alert.textContent).toBe('This design already has a chat that is open: "Design: #142 Offline mode for the cart". Open that chat in the dashboard, or close it before you start another. If the app has just started, try again in a moment.')
    expect(alert).not.toHaveTextContent('the one just made')
    expect(chat.deleteChatSlot).toHaveBeenCalledWith('new-session-1')
    expect(sendTurn).not.toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
  })

  it.each([
    ['steps proposed for another commit', 'the proposed steps are not for the commit that is published now; ask the chat to propose again (`ee-design propose`), then hand it over',
      'The proposed steps are not for what is published now. Ask the design chat to propose the steps again, then hand it over.'],
    ['a branch somebody moved on the code host', 'feature/offline-cart on the code host is not at the commit this page showed; somebody changed it. Ask the chat to publish and propose again',
      "The design's branch on the code host is not at the commit this page showed: somebody changed it. Ask the design chat to publish and propose again."],
    ['a design that changed after it was read', 'the design or its list of steps changed after this page was loaded; read it again before you hand it over',
      'The design changed after you read it. It was loaded again: read the steps, then hand it over.'],
  ])('a hand-over refused for %s says that cause and no other', async (_name, message, sentence) => {
    gateway(fx.PROPOSED, { 'POST /design/handover': new SetupApiError(409, 'proposal_changed', message) })
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Hand over to the factory' }))
    expect((await screen.findByTestId('ee-design-error')).textContent).toBe(sentence)
    await waitFor(() => expect(calls('GET', '/design').length).toBeGreaterThan(1))
  })

  it('a chat it made that cannot be removed is named as one to close, and no chat is opened', async () => {
    gateway(fx.DESIGNING, {
      'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true },
      'PUT /design/session': new SetupApiError(409, 'session_live', LIVE),
    })
    chat.chatSlotDetail.mockRejectedValueOnce(gone())
    // The gateway refuses the removal.
    chat.deleteChatSlot.mockRejectedValueOnce(new Error('the chat could not be removed'))
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open the design chat' }))
    expect((await screen.findByTestId('ee-design-error')).textContent).toBe('This design already has a chat that is open: "Design: #142 Offline mode for the cart". Open that chat in the dashboard, or close it before you start another. The chat this page just made could not be removed: close it in the dashboard, because nothing is published for the design while it is open. If the app has just started, try again in a moment.')
    expect(navigate).not.toHaveBeenCalled()
    expect(sendTurn).not.toHaveBeenCalled()
  })

  it('a chat it made that is already gone counts as removed: the linked chat is opened', async () => {
    gateway(fx.DESIGNING, {
      'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true },
      'PUT /design/session': new SetupApiError(409, 'session_live', LIVE),
    })
    chat.chatSlotDetail.mockRejectedValueOnce(gone())
    // Closed elsewhere meanwhile: the gateway answers 404 to the removal, as the host's own store expects.
    chat.deleteChatSlot.mockRejectedValueOnce(gone())
    page()
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open the design chat' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/chat?sid=${fx.SESSION}`))
    expect(screen.queryByTestId('ee-design-error')).toBeNull()
  })

  it('when the design cannot be read again after the refusal, the refusal is shown', async () => {
    gateway(fx.DESIGNING, {
      'POST /design/start': { ...fx.START, design: fx.DESIGNING, resumed: true },
      'PUT /design/session': new SetupApiError(409, 'session_live', LIVE),
    })
    chat.chatSlotDetail.mockRejectedValueOnce(gone())
    page()
    await card()
    routes['GET /design'] = new SetupApiError(502, 'forge_error', 'not now')
    await userEvent.click(within(await card()).getByRole('button', { name: 'Open the design chat' }))
    expect(await screen.findByTestId('ee-design-error')).toHaveTextContent('This design already has a chat that is open: "Design: #142 Offline mode for the cart".')
    expect(navigate).not.toHaveBeenCalled()
  })

  it('has the sentences of the two refusals', () => {
    expect(copy.sessionLive()).toBe('This design already has a chat that is open. Open that chat in the dashboard, or close it before you start another. If the app has just started, try again in a moment.')
    expect(copy.designRefusal(new SetupApiError(409, 'session_live', LIVE))).toContain('"Design: #142 Offline mode for the cart"')
    // The title is the issue's own and may hold quotes and brackets.
    const titled = (title: string) => copy.sessionLive(LIVE.replace('Design: #142 Offline mode for the cart', title))
    expect(titled('Design: #142 Fix "cart" bug')).toContain('is open: "Design: #142 Fix "cart" bug". Open that chat')
    expect(titled('Design: #142 Add ("x") support')).toContain('is open: "Design: #142 Add ("x") support". Open that chat')
    expect(copy.sessionLive('this design already has a chat that is open')).not.toContain('"')
    // To a chat, not to this page; if it arrives, the gateway's words name the chats to close and where the list is cleared.
    expect(copy.designRefusal(new SetupApiError(409, 'session_replaced', 'another chat of this design is open ("Design: #142 second try"), so nothing is published until it is closed; close it in the dashboard and continue in the design\'s chat, opened from the issue\'s page. If that chat cannot be found, clear the list of this design\'s other chats from the issue\'s page')))
      .toBe("Another chat of this design is open (\"Design: #142 second try\"), so nothing is published until it is closed; close it in the dashboard and continue in the design's chat, opened from the issue's page. If that chat cannot be found, clear the list of this design's other chats from the issue's page.")
    expect(copy.designRefusal(new SetupApiError(409, 'session_replaced', "the chat linked to this design is closed, so nothing is published from here; open the design's chat from the issue's page and continue there")))
      .toBe("The chat linked to this design is closed, so nothing is published from here; open the design's chat from the issue's page and continue there.")
    // Without the gateway's words nothing is said about which chat.
    expect(copy.designRefusal(new SetupApiError(409, 'session_replaced', ''))).toBe(copy.errorCopy(''))
  })

  it.each([
    ['a design still written', fx.DESIGNING],
    ['a design that waits for its hand-over', fx.PROPOSED],
  ])('%s with other chats: says what clearing does BEFORE the press, and one button', async (_name, design) => {
    gateway({ ...design, other_chats: 2 })
    page()
    await card()
    const box = others()!
    expect(box).toHaveTextContent('The app remembers 2 other chats that were opened for this design. Nothing is published for the design while one of them is open.')
    expect(within(box).getByTestId('ee-design-other-chats-warning').textContent).toBe('Clearing forgets the other chats. One that is still open can publish design files again, so close them first.')
    expect(within(box).getAllByRole('button').map((b) => b.textContent)).toEqual(['Clear the list of other chats'])
    expect(calls('POST', '/design/session/clear')).toHaveLength(0)
  })

  it('the button clears the list, naming only the issue, and is gone with the list', async () => {
    gateway({ ...fx.DESIGNING, other_chats: 1 }, { 'POST /design/session/clear': { design: { ...fx.DESIGNING, other_chats: 0 } } })
    page()
    await card()
    expect(others()).toHaveTextContent('The app remembers one other chat that was opened for this design. Nothing is published for the design while that chat is open.')
    await userEvent.click(screen.getByTestId('ee-design-other-chats-clear'))
    await waitFor(() => expect(others()).toBeNull())
    expect(calls('POST', '/design/session/clear')).toEqual([['POST', '/design/session/clear', TARGET]])
    // Nothing is linked, started or written to a chat by it.
    expect(calls('PUT', '/design/session')).toHaveLength(0)
    expect(calls('POST', '/design/start')).toHaveLength(0)
    expect(sendTurn).not.toHaveBeenCalled()
  })

  it.each([
    ['no list', { ...fx.DESIGNING }],
    ['an empty list', { ...fx.DESIGNING, other_chats: 0 }],
    ['a count that is not a number', { ...fx.DESIGNING, other_chats: '2' as unknown as number }],
    // Once the hand-over began no chat publishes design files any more: there is nothing to warn of.
    ['a hand-over under way', { ...fx.HANDING_OVER, other_chats: 2 }],
    ['a handed-over design', { ...fx.HANDED_OVER, other_chats: 2 }],
  ])('no button for %s', async (_name, design) => {
    gateway(design)
    page()
    // Past the hand-over the progress card stands where the design card was.
    await screen.findByTestId(/^ee-design-(card|progress)$/)
    expect(others()).toBeNull()
    expect(screen.queryByTestId('ee-design-other-chats-clear')).toBeNull()
  })

  it.each([
    ['busy', new SetupApiError(409, 'busy', 'the design of #142 is being started; try again in a moment'), 'This design is being worked on right now. Try again in a moment.'],
    ['design_not_started', new SetupApiError(404, 'design_not_started', 'no design was started for #142'), 'No design was started for this issue, so there is no list to clear.'],
    ['not the owner', new SetupApiError(403, 'not_owner', 'only the owner'), copy.errorCopy('not_owner')],
    ['repo_not_bound', new SetupApiError(404, 'repo_not_bound', 'no binding'), copy.errorCopy('repo_not_bound')],
    ['bad_request', new SetupApiError(400, 'bad_request', 'number'), copy.errorCopy('bad_request')],
    ['a record that could not be written', new SetupApiError(500, 'clone_failed', 'the design record could not be written: disk full'), 'The list could not be cleared: the design record could not be written. Try again.'],
    ['a gateway without the route', new SetupApiError(404, '', ''), 'This version of the app cannot clear the list yet.'],
    ['no answer at all', new TypeError('Failed to fetch'), 'The app did not answer. Try again.'],
  ])('a clear refused (%s) says so, keeps the list and the button, and reads the design again', async (_name, error, sentence) => {
    gateway({ ...fx.DESIGNING, other_chats: 2 }, { 'POST /design/session/clear': error })
    page()
    await card()
    await userEvent.click(screen.getByTestId('ee-design-other-chats-clear'))
    expect((await screen.findByTestId('ee-design-other-chats-error')).textContent).toBe(sentence)
    expect(screen.getByTestId('ee-design-other-chats-clear')).toBeInTheDocument()
    await waitFor(() => expect(calls('GET', '/design').length).toBeGreaterThan(1))
  })

  it('cannot be pressed twice', async () => {
    let release: (v: unknown) => void = () => {}
    gateway({ ...fx.DESIGNING, other_chats: 2 }, { 'POST /design/session/clear': new Promise((r) => { release = r }) })
    page()
    await card()
    const button = screen.getByTestId('ee-design-other-chats-clear')
    await userEvent.click(button)
    await userEvent.click(button)
    expect(calls('POST', '/design/session/clear')).toHaveLength(1)
    expect(button).toHaveAttribute('aria-disabled', 'true')
    release({ design: { ...fx.DESIGNING, other_chats: 0 } })
    await waitFor(() => expect(others()).toBeNull())
  })
})

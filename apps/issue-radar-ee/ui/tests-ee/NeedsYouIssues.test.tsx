/**
 * Issue Radar EE: the issue page and list of the issues plan (task V3), on
 * fixtures of the route contract (`needsYouFixtures.ts`).
 *
 *   - IssueNeedsYouCard, IssueQuestion — mockup view 3 (a crew asked) and view 4
 *     (triage could not decide a tier): the card, the answer box, "Set the tier"
 *     with the repository's tiers, "Ask the reporter", each refusal.
 *   - NeedsYouChips     — "needs you: answer", "no tier", "needs you: design".
 *   - NeedsYouFilterRow — "Needs you" and "With the crews" with counts.
 */
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { NeedsYou } from '../apps/issue-radar-ee/ee/needsYouApi'
import * as fx from './eeown-needsYouFixtures'

/** Every call of the needs-you routes goes through `setupCall`. */
const call = vi.fn()
const ctx = {
  active: fx.REPO, stateFilter: 'open', prStateFilter: 'open',
  setStateFilter: vi.fn(), setSelectedIssue: vi.fn(), openIssues: vi.fn(),
  setPrStateFilter: vi.fn(), setSelectedPull: vi.fn(), openPulls: vi.fn(),
  repoLabels: fx.LABELS,
  filteredIssues: fx.ISSUES, sortedIssues: fx.ISSUES, issues: fx.ISSUES, issuesLoading: false, issuesError: null, issuesPartial: false,
  colorByName: new Map<string, string>(), selectedIssue: null, refresh: vi.fn(), refreshing: false,
  listDetail: { openDetail: vi.fn() }, query: '', setQuery: vi.fn(), issuesUpdatedAt: 0,
  clearFilters: vi.fn(), clearPrFilters: vi.fn(), setPrQuery: vi.fn(),
}
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const IssueNeedsYouCard = (await import('../apps/issue-radar-ee/ee/IssueNeedsYouCard')).default
const { IssueQuestion } = await import('../apps/issue-radar-ee/ee/IssueNeedsYouCard')
const { NeedsYouFilterRow, showNeedsYouRow } = await import('../apps/issue-radar-ee/ee/needsYouFilter')
const { tierOptions } = await import('../apps/issue-radar-ee/ee/needsYouApi')
const IssueList = (await import('../apps/issue-radar-ee/components/IssueList')).default

function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}
let list: NeedsYou
/** What a write answers: a value, or an error to throw; one per call, the last one stays. */
let writes: unknown[]
const listCalls = () => call.mock.calls.filter((c) => c[0] === 'GET')
const posts = (path: string) => call.mock.calls.filter((c) => c[0] === 'POST' && c[1] === path).map((c) => c[2])
const REPO_BODY = { owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: fx.HOST }

beforeEach(() => {
  list = fx.PAGE_NEEDS_YOU
  writes = [{ comment_id: 9, url: 'https://gitlab.example.com/x', released: true }]
  call.mockReset()
  call.mockImplementation(async (method: string) => {
    if (method === 'GET') return list
    const hit = writes.length > 1 ? writes.shift() : writes[0]
    if (hit instanceof Error) throw hit
    return hit
  })
  ctx.stateFilter = 'open'
  for (const f of [ctx.setStateFilter, ctx.setSelectedIssue, ctx.openIssues]) f.mockReset()
})

const changed = vi.fn()
/** The two mounts of the issue page, keyed by number as the page does. */
const Page = ({ number }: { number: number }) => (<>
  <IssueNeedsYouCard key={number} number={number} onChanged={changed} />
  <IssueQuestion key={number} number={number} onChanged={changed} />
</>)
let client: QueryClient
const page = (number: number) => wrap(<Page number={number} />)

describe('view 3: a crew asked a question', () => {
  it('says who asked and why it waits; the question and the answer box come first', async () => {
    page(131)
    const card = await screen.findByTestId('ee-issue-needs-you')
    expect(card).toHaveTextContent('Crew Beta asked you a question')
    expect(card).toHaveTextContent('It waits for your answer and continues on its own after it.')
    expect(within(card).getByRole('button', { name: 'Answer' })).toBeInTheDocument()
    const q = screen.getByTestId('ee-issue-question')
    expect(q).toHaveTextContent('Crew Beta')
    expect(q).toHaveTextContent('which one do you want?')
    expect(within(q).getByPlaceholderText('Write your answer to crew Beta…')).toBeInTheDocument()
    expect(within(q).getByRole('button', { name: 'Send answer' })).toBeInTheDocument()
  })

  it('"Answer" puts the cursor into the answer box', async () => {
    page(131)
    await userEvent.click(await screen.findByRole('button', { name: 'Answer' }))
    expect(screen.getByPlaceholderText('Write your answer to crew Beta…')).toHaveFocus()
  })

  it('shows the question as plain text, never as markup', async () => {
    list = { ...fx.PAGE_NEEDS_YOU, groups: [{ key: 'answer', count: 1, rows: [{ ...fx.PAGE_ANSWER_131, reason: '<img src=x onerror=alert(1)> **bold** [x](javascript:alert(1))' }] }] }
    page(131)
    const q = await screen.findByTestId('ee-issue-question')
    expect(q).toHaveTextContent('<img src=x onerror=alert(1)> **bold** [x](javascript:alert(1))')
    expect(q.querySelector('img, a, strong')).toBeNull()
  })

  it('"Send answer" posts the answer, hands the issue back to the crew and clears the box', async () => {
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, '  Plain UTF-8, as the API docs promise.  ')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await waitFor(() => expect(posts('/needs-you/answer')).toEqual([{ ...REPO_BODY, number: 131, body: 'Plain UTF-8, as the API docs promise.', release: true }]))
    // The text is gone with the box: the answer is sent, and the card says so until the list drops the row.
    await waitFor(() => expect(box).not.toBeInTheDocument())
    expect(screen.getByTestId('ee-issue-question')).toHaveTextContent('Your answer is posted. The crew continues on its own.')
    await waitFor(() => expect(listCalls().length).toBe(2))
    expect(changed).toHaveBeenCalled()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('comment_posted_label_kept: says the answer is posted, locks the text, links the posted answer, and "Tell the crew to continue" sends the same request with the posted comment named', async () => {
    const posted = 'https://gitlab.example.com/northwind/storefront/-/issues/131#note_9'
    writes = [new SetupApiError(502, 'comment_posted_label_kept', 'label kept', { url: posted, comment_id: 9 }), { comment_id: 9, url: posted, released: true, already_posted: true }]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Your answer is posted, but the crew was not told to continue.')
    // No promise the page cannot keep.
    expect(alert).not.toHaveTextContent(/twice|again/i)
    expect(screen.getByRole('link', { name: 'See your answer' })).toHaveAttribute('href', posted)
    // The text cannot be changed any more: an edited retry would be posted as a second comment.
    expect(box).toHaveAttribute('readonly')
    await userEvent.type(box, ' with a typo fixed')
    expect(box).toHaveValue('Plain UTF-8')
    expect(screen.queryByRole('button', { name: 'Send answer' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Tell the crew to continue' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    // The same request, plus the comment the 502 named: with it the route posts nothing in any outcome.
    expect(posts('/needs-you/answer')).toEqual([
      { ...REPO_BODY, number: 131, body: 'Plain UTF-8', release: true },
      { ...REPO_BODY, number: 131, body: 'Plain UTF-8', release: true, comment_id: 9 },
    ])
    expect(screen.queryByRole('alert')).toBeNull()
    // The route says the answer was there already: the page says so, and no more.
    expect(screen.getByRole('status')).toHaveTextContent('Your answer was already on the issue, so nothing was posted twice. The crew continues on its own.')
  })

  it('a 502 that names no comment (`comment_id: null`): the retry is the same request without an id', async () => {
    const real = await vi.importActual<typeof import('../apps/issue-radar-ee/api')>('../apps/issue-radar-ee/api')
    const body = { error: 'comment_posted_label_kept', message: 'your answer is posted', comment_id: null, url: 'https://gitlab.example.com/northwind/storefront/-/issues/131' }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 502, headers: { 'Content-Type': 'application/json' } })))
    // What the real client makes of that answer: no id is kept, so none can be sent.
    const half = await real.setupCall('POST', '/needs-you/answer', {}).catch((e: unknown) => e) as InstanceType<typeof SetupApiError>
    vi.unstubAllGlobals()
    expect(half.extra).toEqual({ url: body.url })
    writes = [half, { comment_id: 9, url: body.url, released: true, already_posted: true }]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Tell the crew to continue' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    const sent = posts('/needs-you/answer')
    expect(sent).toEqual([{ ...REPO_BODY, number: 131, body: 'Plain UTF-8', release: true }, { ...REPO_BODY, number: 131, body: 'Plain UTF-8', release: true }])
    expect(sent[1]).not.toHaveProperty('comment_id')
  })

  it('comment_not_checked on the retry: nothing was posted, the button stays and sends the same request with the id again', async () => {
    const posted = 'https://gitlab.example.com/northwind/storefront/-/issues/131#note_9'
    writes = [
      new SetupApiError(502, 'comment_posted_label_kept', 'label kept', { url: posted, comment_id: 9 }),
      new SetupApiError(502, 'comment_not_checked', 'the code host did not answer'),
      { comment_id: 9, url: posted, released: true, already_posted: true },
    ]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Tell the crew to continue' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The code host did not say whether your answer is already on the issue. Nothing was posted this time and the issue still waits for you. You can send the same again.')
    // Still the half-done answer: the text stays locked, the posted comment stays linked and named.
    expect(box).toHaveAttribute('readonly')
    expect(screen.getByRole('link', { name: 'See your answer' })).toHaveAttribute('href', posted)
    await userEvent.click(screen.getByRole('button', { name: 'Tell the crew to continue' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    expect(posts('/needs-you/answer').map((b) => b.comment_id)).toEqual([undefined, 9, 9])
  })

  it('comment_not_checked on a first answer: the text stays the person\'s, and "Send answer" sends the same request again', async () => {
    writes = [new SetupApiError(502, 'comment_not_checked', 'the code host did not answer'), { comment_id: 9, url: '', released: true }]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Nothing was posted this time and the issue still waits for you. You can send the same again.')
    expect(box).not.toHaveAttribute('readonly')
    expect(box).toHaveValue('Plain UTF-8')
    expect(screen.queryByRole('button', { name: 'Tell the crew to continue' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    expect(posts('/needs-you/answer')).toEqual([{ ...REPO_BODY, number: 131, body: 'Plain UTF-8', release: true }, { ...REPO_BODY, number: 131, body: 'Plain UTF-8', release: true }])
    // A first answer the route did post: it is not called "already there".
    expect(screen.getByRole('status')).toHaveTextContent('Your answer is posted. The crew continues on its own.')
  })

  it('comment_not_matched: that id is never sent again; the text is the person\'s to change and send anew', async () => {
    const posted = 'https://gitlab.example.com/northwind/storefront/-/issues/131#note_9'
    writes = [
      new SetupApiError(502, 'comment_posted_label_kept', 'label kept', { url: posted, comment_id: 9 }),
      new SetupApiError(409, 'comment_not_matched', 'no such comment'),
      { comment_id: 12, url: posted, released: true },
    ]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Tell the crew to continue' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The code host has no comment of yours with this text that answers the current question. Nothing was posted and nothing was changed. You can send your answer anew.')
    // No retry with that id: the half-done state is over, with what was typed kept in an open box.
    expect(screen.queryByRole('button', { name: 'Tell the crew to continue' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'See your answer' })).toBeNull()
    expect(box).not.toHaveAttribute('readonly')
    expect(box).toHaveValue('Plain UTF-8')
    await userEvent.type(box, ', as before')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    const sent = posts('/needs-you/answer')
    expect(sent[2]).toEqual({ ...REPO_BODY, number: 131, body: 'Plain UTF-8, as before', release: true })
    expect(sent.map((b) => b.comment_id)).toEqual([undefined, 9, undefined])
  })

  it('a later 502 that names the comment where the first could not: the next retry carries the id', async () => {
    writes = [
      new SetupApiError(502, 'comment_posted_label_kept', 'label kept', { url: 'https://gitlab.example.com/northwind/storefront/-/issues/131#note_9' }),
      // A retry's 502 carries the issue's address, not the comment's.
      new SetupApiError(502, 'comment_posted_label_kept', 'label kept', { comment_id: 9, url: 'https://gitlab.example.com/northwind/storefront/-/issues/131' }),
      { comment_id: 9, url: '', released: true, already_posted: true },
    ]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Tell the crew to continue' }))
    await waitFor(() => expect(posts('/needs-you/answer')).toHaveLength(2))
    // The first 502's address, the comment's own, is kept.
    expect(await screen.findByRole('link', { name: 'See your answer' })).toHaveAttribute('href', 'https://gitlab.example.com/northwind/storefront/-/issues/131#note_9')
    await userEvent.click(screen.getByRole('button', { name: 'Tell the crew to continue' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    expect(posts('/needs-you/answer').map((b) => b.comment_id)).toEqual([undefined, undefined, 9])
  })

  it('the text is locked while it is sent: what is typed meanwhile is not what the retry carries', async () => {
    let fail: (e: unknown) => void = () => {}
    writes = [new Promise((_resolve, reject) => { fail = reject }), { comment_id: 9, url: '', released: true }]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await screen.findByRole('button', { name: 'Sending…' })
    expect(box).toHaveAttribute('readonly')
    await userEvent.type(box, ', or maybe not')
    expect(box).toHaveValue('Plain UTF-8')
    await act(async () => { fail(new SetupApiError(502, 'comment_posted_label_kept', 'label kept')) })
    await userEvent.click(await screen.findByRole('button', { name: 'Tell the crew to continue' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    expect(posts('/needs-you/answer').map((b) => b.body)).toEqual(['Plain UTF-8', 'Plain UTF-8'])
  })

  // Before ISS-N6 the gateway remembered a posted answer for 15 minutes and the page refused a later
  // retry ("sending it again would post your answer twice"). The route now finds the answer on the
  // code host at any time, so that refusal would be false: the retry is sent however late it is.
  it('however long after the half-done answer, "Tell the crew to continue" still sends the retry', async () => {
    const now = vi.spyOn(Date, 'now')
    const start = Date.now()
    try {
      const posted = 'https://gitlab.example.com/northwind/storefront/-/issues/131#note_9'
      writes = [new SetupApiError(502, 'comment_posted_label_kept', 'label kept', { url: posted, comment_id: 9 }), { comment_id: 9, url: posted, released: true, already_posted: true }]
      page(131)
      const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
      await userEvent.type(box, 'Plain UTF-8')
      await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
      const again = await screen.findByRole('button', { name: 'Tell the crew to continue' })
      now.mockReturnValue(start + 3 * 3_600_000)
      await userEvent.click(again)
      await waitFor(() => expect(box).not.toBeInTheDocument())
      expect(posts('/needs-you/answer')[1]).toEqual({ ...REPO_BODY, number: 131, body: 'Plain UTF-8', release: true, comment_id: 9 })
      expect(document.body).not.toHaveTextContent(/too much time|would post/i)
    } finally { now.mockRestore() }
  })

  it('a posted answer with an address that is not http gets no link', async () => {
    writes = [new SetupApiError(502, 'comment_posted_label_kept', 'label kept', { url: 'javascript:alert(1)' })]
    page(131)
    await userEvent.type(await screen.findByPlaceholderText('Write your answer to crew Beta…'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    await screen.findByRole('button', { name: 'Tell the crew to continue' })
    expect(screen.queryByRole('link')).toBeNull()
  })

  it.each([
    ['the answer may not have been posted: the code host answered 502'],
    ['your account may not comment on this issue'],
  ])('forge_error says what the route said ("%s"), never "Try again"', async (message) => {
    writes = [new SetupApiError(502, 'forge_error', message)]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(message)
    expect(alert).not.toHaveTextContent('Try again')
    // Whether it was posted is not known: the text stays, and stays editable.
    expect(box).not.toHaveAttribute('readonly')
    await waitFor(() => expect(listCalls().length).toBe(2))
  })

  it.each([
    ['body_required', 'Write the answer first.'],
    ['not_waiting', 'Nobody waits for an answer here any more. The list was loaded again.'],
    ['forge_error', 'The code host did not answer.'], // the route gave no words of its own
  ])('%s: the refusal is said and the list is read again', async (code, sentence) => {
    writes = [new SetupApiError(409, code, '')]
    page(131)
    await userEvent.type(await screen.findByPlaceholderText('Write your answer to crew Beta…'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(sentence)
    await waitFor(() => expect(listCalls().length).toBe(2))
  })

  it('Enter in the box sends, and a second press while it is sent posts nothing twice', async () => {
    let release: (v: unknown) => void = () => {}
    writes = [new Promise((r) => { release = r })]
    call.mockImplementation(async (method: string) => (method === 'GET' ? list : writes[0]))
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8{Enter}{Enter}')
    expect(await screen.findByRole('button', { name: 'Sending…' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Sending…' }))
    release({ comment_id: 9, url: '', released: true })
    await waitFor(() => expect(box).not.toBeInTheDocument())
    expect(posts('/needs-you/answer')).toHaveLength(1)
  })
})

describe('#100: a crew needs the person to fix something', () => {
  it('says what to fix, in the crew\'s words, with no answer box and nothing to answer', async () => {
    list = { ...fx.PAGE_NEEDS_YOU, groups: [{ key: 'fix', count: 1, rows: [fx.FIX_145] }] }
    page(145)
    const card = await screen.findByTestId('ee-issue-needs-you')
    expect(card).toHaveTextContent('Crew Beta needs you to fix this; there is nothing to answer')
    expect(card).toHaveTextContent('add the CI variable FACTORY_READ_TOKEN')
    expect(within(card).queryByRole('button', { name: 'Answer' })).toBeNull()
    expect(screen.queryByTestId('ee-issue-question')).toBeNull()
    expect(screen.queryByRole('textbox')).toBeNull()
  })
})

describe('view 4: triage could not decide a tier', () => {
  it('says why, and offers "Set the tier" and "Ask the reporter"; no answer box', async () => {
    page(139)
    const card = await screen.findByTestId('ee-issue-needs-you')
    expect(card).toHaveTextContent('Triage could not decide a tier')
    expect(card).toHaveTextContent('The report has no steps to reproduce, so the triager left it for a person.')
    expect(within(card).getByRole('button', { name: 'Set the tier' })).toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Ask the reporter' })).toBeInTheDocument()
    expect(screen.queryByTestId('ee-issue-question')).toBeNull()
    expect(screen.queryByRole('textbox')).toBeNull()
  })

  it('"Set the tier" offers the repository\'s tiers and sets the one picked', async () => {
    writes = [{ labels: [] }]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    const items = await screen.findAllByRole('menuitem')
    expect(items.map((i) => i.textContent)).toEqual(['tier 1', 'tier 2', 'tier 3', 'tier 4'])
    await userEvent.click(screen.getByRole('menuitem', { name: 'tier 2' }))
    await waitFor(() => expect(posts('/needs-you/tier')).toEqual([{ ...REPO_BODY, number: 139, tier: 'tier::2' }]))
    await waitFor(() => expect(listCalls().length).toBe(2))
    expect(changed).toHaveBeenCalled()
  })

  it.each([
    ['already_tiered', 'This issue already has a tier. The list was loaded again.'],
    ['not_a_tier', 'That is not one of the tiers of this repository.'],
  ])('%s: the refusal is said', async (code, sentence) => {
    writes = [new SetupApiError(409, code, '')]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(sentence)
  })

  it('a repository without tier labels says so instead of an empty menu', async () => {
    ctx.repoLabels = []
    try {
      page(139)
      await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
      expect(await screen.findByRole('menuitem')).toHaveTextContent('This repository has no tier labels yet.')
    } finally {
      ctx.repoLabels = fx.LABELS
    }
  })

  it('"Ask the reporter" posts the question and leaves the issue with the person', async () => {
    writes = [{ comment_id: 10, url: '', released: false }]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Ask the reporter' }))
    const box = screen.getByPlaceholderText('Write your question to the reporter…')
    await userEvent.type(box, 'Which page, and when?')
    await userEvent.click(screen.getByRole('button', { name: 'Send question' }))
    await waitFor(() => expect(posts('/needs-you/answer')).toEqual([{ ...REPO_BODY, number: 139, body: 'Which page, and when?', release: false }]))
    await waitFor(() => expect(box).toHaveValue(''))
    expect(await screen.findByRole('status')).toHaveTextContent('Your question is posted. The issue stays here until you set the tier.')
  })

  it('the reason is shown as plain text', async () => {
    list = { ...fx.PAGE_NEEDS_YOU, groups: [{ key: 'answer', count: 1, rows: [{ ...fx.PAGE_SET_TIER_139, reason: '<b>no steps</b>' }] }] }
    page(139)
    const card = await screen.findByTestId('ee-issue-needs-you')
    expect(card).toHaveTextContent('<b>no steps</b>, so the triager left it for a person.')
    expect(card.querySelector('b')).toBeNull()
  })
})

describe('an issue that does not wait for an answer', () => {
  it.each([[129, 'no row'], [142, 'a design row']])('#%i (%s) gets no card and no box', async (number) => {
    page(number)
    await waitFor(() => expect(listCalls().length).toBe(1))
    expect(screen.queryByTestId('ee-issue-needs-you')).toBeNull()
    expect(screen.queryByTestId('ee-issue-question')).toBeNull()
  })
})

describe('tierOptions', () => {
  const onRepo = ['Tier::1', 'tier::2', 'tier::3', 'bug']
  it('the tiers in force that the repository has as labels, in the label\'s own spelling', () => {
    expect(tierOptions(fx.PAGE_NEEDS_YOU.tiers, onRepo)).toEqual(['Tier::1', 'tier::2', 'tier::3'])
  })
  it('automatic tiers first, then the ones that need a design; only those on the repository', () => {
    expect(tierOptions({ auto: ['size:s'], design: ['tier::3', 'size:l'] }, [...onRepo, 'size:s'])).toEqual(['size:s', 'tier::3'])
  })
  it('none on the repository, or a gateway that names no tiers: nothing to offer', () => {
    expect(tierOptions(fx.PAGE_NEEDS_YOU.tiers, ['bug'])).toEqual([])
    expect(tierOptions(undefined, onRepo)).toEqual([])
  })
})

describe('the issue list', () => {
  const cardOf = (title: string) => screen.getByText(title).closest('button')!

  it('views 3 and 4: the chips say what the person is asked for, and "no tier" where triage could not decide', async () => {
    wrap(<IssueList />)
    await waitFor(() => expect(cardOf('Checkout is slow sometimes')).toHaveTextContent('no tier'))
    expect(cardOf('Checkout is slow sometimes')).toHaveTextContent('needs you: answer')
    expect(cardOf('CSV export drops names with accents')).toHaveTextContent('needs you: answer')
    expect(cardOf('CSV export drops names with accents')).not.toHaveTextContent('no tier')
    expect(cardOf('Offline mode for the cart')).toHaveTextContent('needs you: design')
    expect(cardOf('Order history misses refunds')).not.toHaveTextContent('needs you')
    // A card with no label at all still shows its chip, and one without either has no chip row.
    expect(cardOf('Typo on the pricing page').querySelector('.flex-wrap')).toBeNull()
  })

  const titles = () => screen.getAllByRole('button').map((b) => b.querySelector('.line-clamp-2')?.textContent).filter(Boolean)

  it('views 3 and 4: the rail rows show their counts and narrow the open list', async () => {
    wrap(<>
      <NeedsYouFilterRow list="issues" pick="needs_you" />
      <NeedsYouFilterRow list="issues" pick="with_crews" />
      <IssueList />
    </>)
    const needs = await screen.findByTestId('ee-filter-issues-needs_you')
    const crews = screen.getByTestId('ee-filter-issues-with_crews')
    expect(needs).toHaveTextContent('Needs you4')
    expect(crews).toHaveTextContent('With the crews5')
    expect(titles()).toHaveLength(7)

    await userEvent.click(needs)
    expect(ctx.setStateFilter).toHaveBeenCalledWith('open')
    expect(ctx.openIssues).toHaveBeenCalled()
    await waitFor(() => expect(titles()).toEqual([
      'Offline mode for the cart', 'Checkout is slow sometimes', 'Move sessions from cookies to tokens', 'CSV export drops names with accents',
    ]))

    // The two rows replace one another.
    await userEvent.click(crews)
    expect(needs).toHaveAttribute('aria-pressed', 'false')
    expect(crews).toHaveAttribute('aria-pressed', 'true')
    await waitFor(() => expect(titles()).toEqual([
      'Order history misses refunds', 'CSV export drops names with accents', 'Show the app version in the footer',
    ]))

    await userEvent.click(crews)
    await waitFor(() => expect(titles()).toHaveLength(7))
  })
})

describe('#140: a Needs-you row on the Overview', () => {
  const titles = () => screen.getAllByRole('button').map((b) => b.querySelector('.line-clamp-2')?.textContent).filter(Boolean)

  it('opens the list on its section, whatever filters the last visit left', async () => {
    // The last visit left a search and a label that hide the row: the list is empty.
    Object.assign(ctx, { query: 'refunds', filteredIssues: [], sortedIssues: [] })
    vi.mocked(ctx.clearFilters).mockImplementation(() => Object.assign(ctx, { filteredIssues: fx.ISSUES, sortedIssues: fx.ISSUES }))
    vi.mocked(ctx.setQuery).mockImplementation((q: string) => Object.assign(ctx, { query: q }))
    const { rerender } = wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><IssueList /></>)
    const needs = await screen.findByTestId('ee-filter-issues-needs_you')
    expect(needs).toHaveAttribute('aria-pressed', 'false')

    act(() => showNeedsYouRow(ctx as never, { kind: 'set_tier', ref: { type: 'issue', number: 139 } }))
    expect(ctx.setStateFilter).toHaveBeenCalledWith('open')
    expect(ctx.clearFilters).toHaveBeenCalled()
    expect(ctx.setQuery).toHaveBeenCalledWith('')
    expect(ctx.setSelectedIssue).toHaveBeenLastCalledWith(139)
    expect(ctx.openIssues).toHaveBeenCalled()

    rerender(<QueryClientProvider client={client}><NeedsYouFilterRow list="issues" pick="needs_you" /><IssueList /></QueryClientProvider>)
    await waitFor(() => expect(screen.getByTestId('ee-filter-issues-needs_you')).toHaveAttribute('aria-pressed', 'true'))
    await waitFor(() => expect(titles()).toContain('Checkout is slow sometimes'))
    expect(titles()).toEqual([
      'Offline mode for the cart', 'Checkout is slow sometimes', 'Move sessions from cookies to tokens', 'CSV export drops names with accents',
    ])
    act(() => showNeedsYouRow(ctx as never, { kind: 'set_tier', ref: { type: 'issue', number: 139 } }))   // a second click keeps the pick
    Object.assign(ctx, { query: '' })
  })

  it('a row the pick does not keep (Fix) opens its list without the pick, so the item is not hidden', async () => {
    Object.assign(ctx, { filteredIssues: fx.ISSUES, sortedIssues: fx.ISSUES })
    wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><IssueList /></>)
    const needs = await screen.findByTestId('ee-filter-issues-needs_you')
    act(() => showNeedsYouRow(ctx as never, { kind: 'set_tier', ref: { type: 'issue', number: 139 } }))
    await waitFor(() => expect(needs).toHaveAttribute('aria-pressed', 'true'))
    act(() => showNeedsYouRow(ctx as never, { kind: 'fix', ref: { type: 'issue', number: 145 } }))
    await waitFor(() => expect(needs).toHaveAttribute('aria-pressed', 'false'))
    expect(ctx.setSelectedIssue).toHaveBeenLastCalledWith(145)
    expect(ctx.clearFilters).toHaveBeenCalled()
  })

  it('opens the merge request list the same way', () => {
    act(() => showNeedsYouRow(ctx as never, { kind: 'approve', ref: { type: 'pull', number: 61 } }))
    expect(ctx.setPrStateFilter).toHaveBeenCalledWith('open')
    expect(ctx.clearPrFilters).toHaveBeenCalled()
    expect(ctx.setPrQuery).toHaveBeenCalledWith('')
    expect(ctx.setSelectedPull).toHaveBeenLastCalledWith(61)
    expect(ctx.openPulls).toHaveBeenCalled()
  })
})

describe('what the review of this change asked for', () => {
  const posts = (path: string) => call.mock.calls.filter((c) => c[0] === 'POST' && c[1] === path).map((c) => c[2])

  it('an empty answer is not sent: the box says to write it first', async () => {
    page(131)
    await userEvent.type(await screen.findByPlaceholderText('Write your answer to crew Beta…'), '   ')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Write the answer first.')
    expect(posts('/needs-you/answer')).toEqual([])
  })

  it('an answer typed for one issue is not in the box of the next issue the page shows', async () => {
    const other = { ...fx.PAGE_ANSWER_131, ref: { type: 'issue' as const, number: 150 }, crew: { id: 'c_alpha', name: 'Alpha' } }
    list = { ...fx.PAGE_NEEDS_YOU, groups: [{ key: 'answer', count: 2, rows: [fx.PAGE_ANSWER_131, other] }] }
    const view = page(131)
    await userEvent.type(await screen.findByPlaceholderText('Write your answer to crew Beta…'), 'Plain UTF-8')
    view.rerender(<QueryClientProvider client={client}><Page number={150} /></QueryClientProvider>)
    expect(await screen.findByPlaceholderText('Write your answer to crew Alpha…')).toHaveValue('')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    expect(posts('/needs-you/answer')).toEqual([])
  })

  it('a tier that was set while its label could not be removed says so in the route\'s words', async () => {
    const message = 'the tier tier::1 is set, but the label crew: needs human could not be removed; send again to remove it'
    writes = [new SetupApiError(502, 'forge_error', message)]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(message)
    expect(alert).not.toHaveTextContent('The code host did not answer')
  })

  it.each([
    ['an automatic tier: the issue now waits for an answer', 'answer'],
    ['a design tier: the issue is now a Design row', 'design'],
  ] as const)('the half-done tier stays said after the list no longer asks for a tier (%s)', async (_what, kind) => {
    const message = 'the tier tier::1 is set, but the label crew: needs human could not be removed; send again to remove it'
    writes = [new SetupApiError(502, 'forge_error', message)]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    // By the time the list is read again the row has changed its kind.
    list = { ...fx.PAGE_NEEDS_YOU, groups: fx.PAGE_NEEDS_YOU.groups.map((g) => ({ ...g, rows: g.rows.map((r) => (r.ref?.number === 139 ? { ...r, kind } : r)) })) }
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Set the tier' })).toBeNull())
    expect(screen.getByRole('alert')).toHaveTextContent(message)
  })

  /** The list as it is read after a half-done tier: the issue has a tier and still waits, so its row is an answer row. */
  const asAnswer = () => ({ ...fx.PAGE_NEEDS_YOU, groups: fx.PAGE_NEEDS_YOU.groups.map((g) => ({ ...g, rows: g.rows.map((r) => (r.ref?.number === 139 ? { ...r, kind: 'answer' as const } : r)) })) })
  const half = () => new SetupApiError(502, 'tier_set_label_kept', 'the tier tier::1 is set, but the label crew: needs human is still on', { tier: 'tier::1' })
  /** Pick tier 1 on issue 139; by the time the list is read again the row has turned into an answer row. */
  const pickTier1 = async () => {
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    list = asAnswer()
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    return screen.findByRole('button', { name: 'Finish setting the tier' })
  }

  /** The list once the label is off: the issue no longer waits, so it has no row. */
  const without139 = () => ({ ...fx.PAGE_NEEDS_YOU, groups: fx.PAGE_NEEDS_YOU.groups.map((g) => ({ ...g, rows: g.rows.filter((r) => r.ref?.number !== 139) })) })
  const KEPT_TEXT = 'The tier tier 1 is set, but the label that asks for a person was not removed. Finish it here.'

  it('tier_set_label_kept: the card keeps a finish button that comes from the 502, not from the row, and sends the same request again', async () => {
    writes = [half(), { labels: [{ name: 'tier::1' }] }]
    const finish = await pickTier1()
    const card = screen.getByTestId('ee-issue-needs-you')
    expect(card).toHaveTextContent(KEPT_TEXT)
    // A standing sentence, not an alarm: the alert role is for what just went wrong.
    expect(within(card).getByRole('status')).toHaveTextContent(KEPT_TEXT)
    // The row is an answer row now: the tier menu is gone, and the button is still there.
    expect(screen.queryByRole('button', { name: 'Set the tier' })).toBeNull()
    expect(screen.getByTestId('ee-issue-question')).toBeInTheDocument()
    list = without139()
    await userEvent.click(finish)
    expect(await within(card).findByRole('status')).toHaveTextContent('Set to tier 1. The issue is picked up on its own.')
    expect(posts('/needs-you/tier')).toEqual([{ ...REPO_BODY, number: 139, tier: 'tier::1' }, { ...REPO_BODY, number: 139, tier: 'tier::1' }])
    expect(screen.queryByRole('button', { name: 'Finish setting the tier' })).toBeNull()
  })

  it('the finish button sends the tier the 502 names, not the one picked, also when the row is gone from the list', async () => {
    // The route answers with the tier as it is on the issue; the page sends that one back.
    writes = [new SetupApiError(502, 'tier_set_label_kept', 'kept', { tier: 'tier::2' }), { labels: [] }]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    list = without139()
    // No row is left to draw a card from: the card stands on the 502 alone.
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    expect(await screen.findByTestId('ee-issue-needs-you')).toHaveTextContent('The tier tier 2 is set')
    await userEvent.click(await screen.findByRole('button', { name: 'Finish setting the tier' }))
    await waitFor(() => expect(posts('/needs-you/tier')).toHaveLength(2))
    expect(posts('/needs-you/tier')).toEqual([{ ...REPO_BODY, number: 139, tier: 'tier::1' }, { ...REPO_BODY, number: 139, tier: 'tier::2' }])
  })

  it('a tier set, then a crew asks a question on the same issue: the question gets its card', async () => {
    writes = [{ labels: [] }]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Set to tier 1.')
    list = asAnswer()
    await act(() => client.invalidateQueries())
    expect(await screen.findByRole('button', { name: 'Answer' })).toBeInTheDocument()
  })

  it('not_a_tier after the finish (the repository\'s tiers changed): no button is left that could never work', async () => {
    writes = [half(), new SetupApiError(400, 'not_a_tier', '')]
    await userEvent.click(await pickTier1())
    expect(await screen.findByRole('alert')).toHaveTextContent('That is not one of the tiers of this repository.')
    expect(screen.queryByRole('button', { name: 'Finish setting the tier' })).toBeNull()
  })

  it('tier_set_label_kept again: the button stays, and one press while it is sent sends nothing twice', async () => {
    let fail: (e: unknown) => void = () => {}
    writes = [half(), new Promise((_resolve, reject) => { fail = reject }), { labels: [] }]
    const finish = await pickTier1()
    await userEvent.click(finish)
    const busy = await screen.findByRole('button', { name: 'Finishing…' })
    await userEvent.click(busy)
    expect(posts('/needs-you/tier')).toHaveLength(2)
    await act(async () => { fail(half()) })
    expect(await screen.findByRole('button', { name: 'Finish setting the tier' })).toBeInTheDocument()
    expect(screen.getByTestId('ee-issue-needs-you')).toHaveTextContent(KEPT_TEXT)
  })

  it('tier_not_checked after the finish: no retry button is left, and the card says how the issue is released', async () => {
    writes = [half(), new SetupApiError(502, 'tier_not_checked', 'the code host did not say who set the tier')]
    await userEvent.click(await pickTier1())
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('The issue has this tier and still waits for you. The code host did not say who set the tier, so nothing was changed. "Send answer" below hands the issue back to the crew.')
    expect(screen.queryByRole('button', { name: 'Finish setting the tier' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Set the tier' })).toBeNull()
    // The way out the sentence names is on the page: the answer box of the row as it is now.
    expect(within(screen.getByTestId('ee-issue-question')).getByRole('button', { name: 'Send answer' })).toBeInTheDocument()
  })

  it('tier_not_checked for a tier that needs a design: no answer box, so the sentence names the code host instead', async () => {
    writes = [half(), new SetupApiError(502, 'tier_not_checked', 'the code host did not say who set the tier')]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    list = { ...fx.PAGE_NEEDS_YOU, groups: fx.PAGE_NEEDS_YOU.groups.map((g) => ({ ...g, rows: g.rows.map((r) => (r.ref?.number === 139 ? { ...r, kind: 'design' as const } : r)) })) }
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Finish setting the tier' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('so nothing was changed. To hand the issue on, remove the label that asks for a person on the code host.')
    expect(alert).not.toHaveTextContent('Send answer')
    expect(screen.queryByTestId('ee-issue-question')).toBeNull()
  })

  it('already_tiered after the finish: no retry button is left', async () => {
    writes = [half(), new SetupApiError(409, 'already_tiered', '')]
    await userEvent.click(await pickTier1())
    expect(await screen.findByRole('alert')).toHaveTextContent('This issue already has a tier. The list was loaded again.')
    expect(screen.queryByRole('button', { name: 'Finish setting the tier' })).toBeNull()
  })

  it('a finish the code host did not answer keeps the button and says what the route said', async () => {
    writes = [half(), new SetupApiError(502, 'forge_error', 'the code host answered 502 reading the issue')]
    await userEvent.click(await pickTier1())
    expect(await screen.findByText('the code host answered 502 reading the issue')).toHaveAttribute('role', 'alert')
    // What the first 502 said still holds, so it and its button stay.
    expect(screen.getByTestId('ee-issue-needs-you')).toHaveTextContent(KEPT_TEXT)
    expect(screen.getByRole('button', { name: 'Finish setting the tier' })).toBeInTheDocument()
  })

  it('after the tier is set the card says so and offers nothing more', async () => {
    writes = [{ labels: [] }]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 3' }))
    // A tier that needs a design is not picked up on its own: the issue becomes a Design row.
    expect(await screen.findByRole('status')).toHaveTextContent('Set to tier 3. It needs a design: it now waits for you under Design.')
    expect(screen.getByRole('status')).not.toHaveTextContent('picked up on its own')
    expect(screen.queryByRole('button', { name: 'Set the tier' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Ask the reporter' })).toBeNull()
  })

  it('a refusal with no sentence of its own is shown in the server\'s words, as text', async () => {
    writes = [new SetupApiError(403, 'a_newer_code', 'your account cannot edit issues of <b>northwind/storefront</b>')]
    page(131)
    await userEvent.type(await screen.findByPlaceholderText('Write your answer to crew Beta…'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('your account cannot edit issues of <b>northwind/storefront</b>')
    expect(alert.querySelector('b')).toBeNull()
  })

  it('a gateway that cannot answer the list: no rail rows, no chips, the whole list', async () => {
    list = new SetupApiError(404, '', '') as never
    call.mockImplementation(async () => { throw list })
    wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><NeedsYouFilterRow list="issues" pick="with_crews" /><IssueList /></>)
    await waitFor(() => expect(call).toHaveBeenCalled())
    expect(screen.queryByTestId('ee-filter-issues-needs_you')).toBeNull()
    expect(screen.queryByTestId('ee-filter-issues-with_crews')).toBeNull()
    expect(screen.queryByTestId('ee-needs-you-chip')).toBeNull()
    expect(screen.getByText('Typo on the pricing page')).toBeInTheDocument()
  })

  it('"With the crews" is not drawn while the gateway does not say which issues those are', async () => {
    list = { ...fx.PAGE_NEEDS_YOU, with_crews: undefined }
    wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><NeedsYouFilterRow list="issues" pick="with_crews" /></>)
    expect(await screen.findByTestId('ee-filter-issues-needs_you')).toHaveTextContent('Needs you4')
    expect(screen.queryByTestId('ee-filter-issues-with_crews')).toBeNull()
  })
})

describe('the answer and tier routes as N3 answers them', () => {
  it('the real refusal of a half-done answer (502 with `url` beside the code) carries the posted comment\'s address', async () => {
    const real = await vi.importActual<typeof import('../apps/issue-radar-ee/api')>('../apps/issue-radar-ee/api')
    const body = { error: 'comment_posted_label_kept', message: 'your answer is posted', comment_id: 9, url: 'https://gitlab.example.com/northwind/storefront/-/issues/131#note_9' }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 502, headers: { 'Content-Type': 'application/json' } })))
    try {
      await expect(real.setupCall('POST', '/needs-you/answer', {})).rejects.toMatchObject({
        status: 502, code: 'comment_posted_label_kept', message: 'your answer is posted', extra: { url: body.url, comment_id: 9 },
      })
    } finally { vi.unstubAllGlobals() }
  })

  it('the real refusal of a half-done tier (502 with `tier` and `label` beside the code) carries the tier that is set', async () => {
    const real = await vi.importActual<typeof import('../apps/issue-radar-ee/api')>('../apps/issue-radar-ee/api')
    const body = { error: 'tier_set_label_kept', message: 'the tier is set', tier: 'tier::2', label: 'crew: needs human' }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 502, headers: { 'Content-Type': 'application/json' } })))
    try {
      const e = await real.setupCall('POST', '/needs-you/tier', {}).catch((x: unknown) => x) as InstanceType<typeof SetupApiError>
      expect(e).toMatchObject({ status: 502, code: 'tier_set_label_kept' })
      expect(e.extra).toEqual({ tier: 'tier::2' })
    } finally { vi.unstubAllGlobals() }
  })

  it.each([0, -3, 1.5, '9', null])('a `comment_id` that is not a positive whole number (%j) is not kept, so it is never sent back', async (id) => {
    const real = await vi.importActual<typeof import('../apps/issue-radar-ee/api')>('../apps/issue-radar-ee/api')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: 'comment_posted_label_kept', message: 'm', comment_id: id }), { status: 502, headers: { 'Content-Type': 'application/json' } })))
    try {
      const e = await real.setupCall('POST', '/needs-you/answer', {}).catch((x: unknown) => x) as InstanceType<typeof SetupApiError>
      expect(e.extra).toEqual({})
    } finally { vi.unstubAllGlobals() }
  })

  it('a half-done answer (502 with the issue\'s address and no id) keeps the text; the same request again finishes it', async () => {
    const half = new SetupApiError(502, 'comment_posted_label_kept', 'your answer is posted, but the label could not be removed', { url: 'https://gitlab.example.com/northwind/storefront/-/issues/131' })
    writes = [half, { comment_id: 9, url: 'https://gitlab.example.com/northwind/storefront/-/issues/131', released: true }]
    page(131)
    const box = await screen.findByPlaceholderText('Write your answer to crew Beta…')
    await userEvent.type(box, 'Plain UTF-8')
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Your answer is posted, but the crew was not told to continue.')
    expect(box).toHaveValue('Plain UTF-8')
    expect(screen.getByRole('link', { name: 'See your answer' })).toHaveAttribute('href', 'https://gitlab.example.com/northwind/storefront/-/issues/131')
    await userEvent.click(screen.getByRole('button', { name: 'Tell the crew to continue' }))
    await waitFor(() => expect(box).not.toBeInTheDocument())
    const sent = call.mock.calls.filter((c) => c[0] === 'POST').map((c) => c[2])
    expect(sent).toHaveLength(2)
    expect(sent[1]).toEqual(sent[0])
  })

  it('Set the tier takes the labels as label objects', async () => {
    writes = [{ labels: [{ name: 'tier::2', color: '6b7280', description: '' }] }]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 2' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Set to tier 2. The issue is picked up on its own.')
  })

  it.each([
    ['repo_not_connected', 'This repository is no longer connected to the app.'],
    ['repo_read_only', 'Your account cannot change this repository. Ask its owner for write access.'],
    ['credential_not_carried', 'Your own access token is not on this gateway.'],
    ['owner_only', 'Only the owner of this dashboard can do this.'],
    ['bad_request', 'The request was not understood.'],
    ['operator_is_app_account', "The gateway is signed in to the code host as one of the app's own accounts, not as you. Connect your own account first."],
  ])('%s has its own sentence on both cards', async (code, sentence) => {
    writes = [new SetupApiError(403, code, 'server words')]
    page(139)
    await userEvent.click(await screen.findByRole('button', { name: 'Set the tier' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'tier 1' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(sentence)
  })
})

describe('#494: the route rows in the lists, as the Overview has them', () => {
  const rows = Object.values(fx.ROUTE_ROWS)
  const issuesOf = (type: 'issue' | 'pull') => [...new Set(rows.filter((r) => r.ref?.type === type).map((r) => r.ref!.number))]
  // One card per issue a route row points at, made from a fixture issue.
  const cards = issuesOf('issue').map((n) => ({ ...fx.ISSUES[0], number: n, title: `Route issue ${n}` }))
  beforeEach(() => { list = fx.ROUTE_LIST; Object.assign(ctx, { filteredIssues: cards, sortedIssues: cards }) })
  afterEach(() => { Object.assign(ctx, { filteredIssues: fx.ISSUES, sortedIssues: fx.ISSUES }) })

  it('keeps every issue a route row points at when the filter is picked', async () => {
    // One card more that no row points at: the pick must hide it and keep the five.
    const other = { ...fx.ISSUES[0], number: 999, title: 'No row points here' }
    Object.assign(ctx, { filteredIssues: [...cards, other], sortedIssues: [...cards, other] })
    wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><IssueList /></>)
    const needs = await screen.findByTestId('ee-filter-issues-needs_you')
    if (needs.getAttribute('aria-pressed') !== 'true') await userEvent.click(needs)
    expect(needs).toHaveAttribute('aria-pressed', 'true')
    const titles = () => screen.getAllByRole('button').map((b) => b.querySelector('.line-clamp-2')?.textContent).filter(Boolean)
    await waitFor(() => expect([...titles()].sort()).toEqual(cards.map((c) => c.title).sort()))
    await userEvent.click(needs)
  })

  it('a row with no issue or merge request (not_kept) counts nowhere', async () => {
    list = { ...fx.ROUTE_LIST, groups: [{ key: 'route', count: 1, rows: [fx.ROUTE_ROWS.not_kept] }] }
    wrap(<><NeedsYouFilterRow list="issues" pick="needs_you" /><NeedsYouFilterRow list="pulls" pick="needs_you" /></>)
    expect(await screen.findByTestId('ee-filter-issues-needs_you')).toHaveTextContent('Needs you0')
    expect(screen.getByTestId('ee-filter-pulls-needs_you')).toHaveTextContent('Needs you0')
  })
})

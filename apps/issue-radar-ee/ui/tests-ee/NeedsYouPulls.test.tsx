/**
 * Issue Radar EE: the merge request page and list of the issues plan (task V2),
 * on fixtures of the route contract (`needsYouFixtures.ts`).
 *
 *   - ApproveCard       — mockup view 2 closed and open (02b), the narrow layout
 *                         (02c), Approve pinned to the commit first shown, a moved head.
 *   - NeedsYouChips     — "needs you: approve" on the list's cards.
 *   - NeedsYouFilterRow — the rail row with its count; it narrows the list.
 *   - needsYouApi       — the route paths and bodies.
 */
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { NeedsYou, NeedsYouRow, PullFiles } from '../apps/issue-radar-ee/ee/needsYouApi'
import * as fx from './eeown-needsYouFixtures'

/** Every call goes through `setupCall`: the list, the files of a merge request, and Approve. */
const call = vi.fn()
const ctx = {
  active: fx.REPO, prStateFilter: 'open', stateFilter: 'open',
  setPrStateFilter: vi.fn(), setSelectedPull: vi.fn(), openPulls: vi.fn(),
  setStateFilter: vi.fn(), setSelectedIssue: vi.fn(), openIssues: vi.fn(),
  filteredPulls: fx.PULLS, sortedPulls: fx.PULLS, pullsLoading: false, pullsError: null, pullsPartial: false,
  colorByName: new Map<string, string>(), selectedPull: null, refreshPulls: vi.fn(), pullsRefreshing: false,
  listDetail: { openDetail: vi.fn() }, prQuery: '', setPrQuery: vi.fn(), pullsUpdatedAt: 0, prPersonFilterActive: false,
  prSearchTruncatedAt: 0, canWrite: false, checkedPulls: new Set<number>(), togglePullChecked: vi.fn(), clearCheckedPulls: vi.fn(),
}
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx }))
vi.mock('../apps/issue-radar-ee/components/PrBulkBar', () => ({ default: () => null }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const ApproveCard = (await import('../apps/issue-radar-ee/ee/ApproveCard')).default
const { UnlessWaitsForApproval } = await import('../apps/issue-radar-ee/ee/ApproveCard')
const { NeedsYouFilterRow } = await import('../apps/issue-radar-ee/ee/needsYouFilter')
const { needsYouApi, needsYouKey, rowOf } = await import('../apps/issue-radar-ee/ee/needsYouApi')
const { refusalText, tierText } = await import('../apps/issue-radar-ee/ee/issuesCopy')
const PrList = (await import('../apps/issue-radar-ee/components/PrList')).default

let client: QueryClient
function wrap(node: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}
let list: NeedsYou | Error
let files: PullFiles | Error
const fetchMock = vi.fn()
const listCalls = () => call.mock.calls.filter((c) => c[0] === 'GET' && String(c[1]).startsWith('/needs-you?'))
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const only = (row: NeedsYouRow): NeedsYou => ({ ...fx.PAGE_NEEDS_YOU, groups: [{ key: 'approve', count: 1, rows: [row] }] })
const withApprove = (more: Partial<NonNullable<NeedsYouRow['approve']>>): NeedsYou => only({ ...fx.PAGE_APPROVE_58, approve: { ...fx.PAGE_APPROVE_58.approve!, ...more } })
const filesCalls = () => call.mock.calls.filter((c) => c[0] === 'GET' && String(c[1]).startsWith('/pull/files?')).map((c) => c[1])
const sentHead = (i: number) => JSON.parse(fetchMock.mock.calls[i][1].body).head_sha

beforeEach(() => {
  list = fx.PAGE_NEEDS_YOU
  call.mockReset()
  files = fx.FILES_58
  fetchMock.mockReset()
  fetchMock.mockImplementation(async () => json(200, { ok: true }))
  // `fetchMock` stands for the review route: what it answers is turned into what `setupCall` returns or throws.
  call.mockImplementation(async (method: string, path: string, body?: unknown) => {
    if (method === 'POST') {
      const r: Response = await fetchMock(`/api/apps/issue-radar-ee${path}`, { method, body: JSON.stringify(body) })
      const said = await r.json()
      if (!r.ok) throw new SetupApiError(r.status, said.code, said.error)
      return said
    }
    if (path.startsWith('/pull/files?')) { if (files instanceof Error) throw files; return files }
    if (list instanceof Error) throw list
    return list
  })
  ctx.prStateFilter = 'open'
  ctx.checkedPulls = new Set()
  for (const f of [ctx.setPrStateFilter, ctx.setSelectedPull, ctx.openPulls, ctx.togglePullChecked]) f.mockReset()
})

const changed = vi.fn()
/** The two mounts of the merge request page, keyed by number as the page does. */
const Page = ({ number = 58, summary, stale }: { number?: number; summary?: string; stale?: boolean }) => (<>
  <ApproveCard key={number} number={number} checks={fx.CHECKS_58} summary={summary} summaryStale={stale} onChanged={changed} />
  <UnlessWaitsForApproval number={number}><div data-testid="page-summary" /></UnlessWaitsForApproval>
</>)
const card = (number = 58) => wrap(<Page number={number} />)

describe('ApproveCard', () => {
  it('view 2: says why it waits, shows what the person decides by, and offers Approve', async () => {
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(c).toHaveTextContent('Waits for your approval')
    expect(c).toHaveTextContent('Crew Alpha finished it and the checks passed. It is merged a minute after you approve.')
    expect(c).toHaveTextContent('Adds the version string from package.json to the footer component')
    expect(c).toHaveTextContent('tier 1')
    expect(c).toHaveTextContent('2 files +14 −0')
    expect(c).toHaveTextContent('6 of 6 checks passed')
    expect(within(c).getByRole('link', { name: 'View changes' })).toHaveAttribute('href', `https://${fx.HOST}/northwind/storefront/-/merge_requests/58/diffs`)
    expect(within(c).getByRole('button', { name: 'Approve' })).toBeInTheDocument()
    // The page's own summary card is not shown next to it, except on a phone, where the card keeps to its first row.
    expect(screen.getByTestId('page-summary').parentElement!.className).toBe('sm:hidden')
    expect(within(c).getByText('6 of 6 checks passed').closest('.border-t')!.className).toContain('hidden sm:block')
  })

  const JOB = 'https://gitlab.example.com/northwind/storefront/-/jobs/901'
  const reviewed = (more: Partial<NonNullable<NeedsYouRow['approve']>> = {}) => withApprove({
    reviews: [
      { name: 'general', by: 'ai-review-sonnet', verdict: 'approve', note: '', url: JOB },
      { name: 'security', by: 'ai-review-security-sonnet', verdict: 'reject', note: 'One <i>finding</i> in Footer.tsx', url: 'https://sonar.example.com/p/1' },
    ],
    screenshots: 2,
    screenshot_urls: ['https://images.example.org/a.png', 'https://gitlab.example.com/northwind/storefront/uploads/1/b.png'],
    ...more,
  })

  it('view 2: the review checks by their names, and "Screenshots (n)" leading to the merge request itself', async () => {
    list = reviewed()
    const { container } = card()
    const c = await screen.findByTestId('ee-approve-card')
    // Drawn twice: beside Approve for a narrow window, and with the facts for a wide one.
    const [narrow, line] = within(c).getAllByTestId('ee-reviews-line')
    expect(narrow.parentElement).toHaveClass('sm:hidden')
    expect(narrow).toHaveTextContent('Security review: reject')
    expect(line.closest('.border-t')!.className).toContain('hidden sm:block')
    expect(line).toHaveTextContent('General review: approveai-review-sonnet')
    expect(within(line).getByRole('link', { name: 'ai-review-sonnet' })).toHaveAttribute('href', JOB)
    // A check on another host is named, not linked.
    expect(line).toHaveTextContent('Security review: rejectai-review-security-sonnet (on sonar.example.com)')
    expect(within(line).queryByRole('link', { name: /security/ })).toBeNull()
    // The pictures are not loaded and not linked: the link is the merge request on its own host.
    const shots = within(c).getByRole('link', { name: 'Screenshots (2)' })
    expect(shots).toHaveAttribute('href', fx.PAGE_APPROVE_58.approve!.url)
    expect(container.querySelector('img')).toBeNull()
    expect(container.innerHTML).not.toContain('images.example.org')
    expect(container.innerHTML).not.toContain('/uploads/')
  })

  it('02b: the details are headed "Review notes and checks" and list each review with its own line, as text', async () => {
    list = reviewed()
    card()
    const c = await screen.findByTestId('ee-approve-card')
    // The files stand open on the card (#53): nothing to open for them.
    await within(screen.getByTestId('ee-approve-files')).findByText('src/components/Footer/Footer.tsx')
    await userEvent.click(within(c).getByText('Review notes and checks'))
    const notes = within(c).getAllByTestId('ee-review-note')
    expect(notes).toHaveLength(2)
    expect(notes[0]).toHaveTextContent('General review: approve ai-review-sonnet')
    expect(notes[1]).toHaveTextContent('Security review: reject ai-review-security-sonnet (on sonar.example.com)One <i>finding</i> in Footer.tsx')
    expect(notes[1].querySelector('i')).toBeNull()
    // The checks by name stay under them.
    expect(within(c).getByText('unit tests')).toBeInTheDocument()
  })

  it('a merge request without review checks heads its details "Checks" and draws no review line', async () => {
    list = withApprove({ reviews: [], screenshots: 0, screenshot_urls: [] })
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(within(c).getByText('Checks')).toBeInTheDocument()
    expect(c).not.toHaveTextContent(/review:/i)
    expect(c).not.toHaveTextContent(/Screenshots/)
  })

  it('no review notes and no checks by name: no details to open', async () => {
    list = withApprove({ reviews: [], screenshots: 0, screenshot_urls: [] })
    wrap(<ApproveCard number={58} checks={[]} onChanged={changed} />)
    const c = await screen.findByTestId('ee-approve-card')
    expect(c.querySelector('details')).toBeNull()
    expect(await within(c).findByText('src/components/Footer/Footer.tsx')).toBeInTheDocument()
  })

  it.each([
    ['forge_error', 'Reviews and screenshots could not be read.'], ['not_read_yet', 'Reviews and screenshots are not read yet.'],
  ])('reviews and screenshots the route does not have (%s) are said so, also in a narrow window', async (evidence_error, sentence) => {
    list = withApprove({ reviews: null, screenshots: null, screenshot_urls: null, evidence_error })
    card()
    const c = await screen.findByTestId('ee-approve-card')
    const said = within(c).getAllByText(sentence)
    expect(said).toHaveLength(2)
    expect(said[0].parentElement).toHaveClass('sm:hidden')
    expect(within(c).getByRole('button', { name: 'Approve' })).toBeInTheDocument()
  })

  it('a check that is running or did not run is said so, never as an approval', async () => {
    list = withApprove({ reviews: [
      { name: 'general', by: 'ai-review-sonnet', verdict: null, code: 'running', note: '', url: '' },
      { name: 'general', by: 'ai-review-opus', verdict: null, code: 'not_run', note: '', url: '' },
    ] })
    card()
    const line = (await screen.findAllByTestId('ee-reviews-line'))[1]
    expect(line).toHaveTextContent('General review: still runningai-review-sonnet')
    expect(Array.from(line.children).map((el) => el.getAttribute('data-tone'))).toEqual(['warn', 'muted'])
    expect(line).toHaveTextContent('General review: did not runai-review-opus')
    expect(line).not.toHaveTextContent('approve')
  })

  it('#53: the files are read when the card shows and listed open on it; the details hold the checks', async () => {
    card()
    const c = await screen.findByTestId('ee-approve-card')
    const shown = within(c).getByTestId('ee-approve-files')
    // At every width: no part of the card that a phone hides holds it.
    expect(shown.closest('.hidden')).toBeNull()
    expect(await within(shown).findByText('src/components/Footer/Footer.tsx')).toBeInTheDocument()
    expect(shown).toHaveTextContent('src/components/Footer/Footer.tsx+6 −0')
    expect(shown).toHaveTextContent('src/components/Footer/Footer.test.tsx+8 −0')
    expect(filesCalls()).toEqual([`/pull/files?owner=northwind&repo=storefront&provider=gitlab&host=${fx.HOST}&number=58`])
    const details = c.querySelector('details')!
    expect(details.open).toBe(false)
    expect(within(details).queryByText('src/components/Footer/Footer.tsx')).toBeNull()
    await userEvent.click(within(c).getByText('Checks'))
    for (const name of ['build', 'lint', 'unit tests', 'type check', 'e2e', 'bundle size']) expect(within(details).getByText(name)).toBeInTheDocument()
    expect(details).toHaveTextContent('unit tests passed 412 passed')
    expect(filesCalls()).toHaveLength(1)  // opening the details asks nothing
  })

  it('#53: a binary file says "binary" in place of its line counts', async () => {
    files = { ...fx.FILES_58, files: [...fx.FILES_58.files!, { path: '__pycache__/calc.cpython-39.pyc', additions: 0, deletions: 0, binary: true }] }
    card()
    const shown = await screen.findByTestId('ee-approve-files')
    const row = (await within(shown).findByText('__pycache__/calc.cpython-39.pyc')).parentElement!
    expect(row).toHaveTextContent('__pycache__/calc.cpython-39.pycbinary')
    expect(row).not.toHaveTextContent('+0')
    expect(shown).toHaveTextContent('src/components/Footer/Footer.tsx+6 −0')
  })

  it('#53: folded, the card names the first ten files and every binary file after them; unfolded, all of them', async () => {
    const many = Array.from({ length: 13 }, (_, i) => ({ path: `src/f${String(i).padStart(2, '0')}.ts`, additions: i, deletions: 0 }))
    const pyc = { path: 'build/late.pyc', additions: 0, deletions: 0, binary: true }
    files = { ...fx.FILES_58, files: [...many.slice(0, 11), pyc, ...many.slice(11)], more: 4 }
    card()
    const shown = await screen.findByTestId('ee-approve-files')
    await within(shown).findByText('src/f00.ts')
    expect(within(shown).getByText('src/f09.ts')).toBeInTheDocument()
    expect(within(shown).queryByText('src/f10.ts')).toBeNull()
    // The binary at position 12 is still named, and is not counted in "more".
    expect(within(shown).getByText('build/late.pyc').parentElement).toHaveTextContent('build/late.pycbinary')
    expect(shown).toHaveTextContent('and 7 more files')
    // The owner's choice on !84: a button unfolds the whole list and folds it back.
    const unfold = within(shown).getByRole('button', { name: 'Show all 14 files' })
    expect(unfold).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(unfold)
    for (const p of ['src/f10.ts', 'src/f11.ts', 'src/f12.ts']) expect(within(shown).getByText(p)).toBeInTheDocument()
    expect(shown).toHaveTextContent('and 4 more files')  // the files the code host did not list
    await userEvent.click(within(shown).getByRole('button', { name: 'Show fewer files' }))
    expect(within(shown).queryByText('src/f10.ts')).toBeNull()
    expect(filesCalls()).toHaveLength(1)  // folding reads nothing
  })

  it('#53: a list that fits folded has no button', async () => {
    card()
    const shown = await screen.findByTestId('ee-approve-files')
    await within(shown).findByText('src/components/Footer/Footer.tsx')
    expect(within(shown).queryByRole('button', { name: /Show/ })).toBeNull()
  })

  it.each([
    ['more files than are listed', { files: fx.FILES_58.files, more: 12 }, 'and 12 more files'],
    ['a merge request the code host lists no files for', { files: null, more: 0, code: 'unlistable' }, 'The code host gives no file list for this merge request.'],
  ])('02b, %s', async (_what, answer, sentence) => {
    files = answer as PullFiles
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(await within(c).findByText(sentence)).toBeInTheDocument()
  })

  it.each([
    ['a read that failed', { files: null, more: 0, code: 'forge_error' } as PullFiles, 'The files could not be read.'],
    ['a list of another commit (older or newer: the card cannot tell)', { ...fx.FILES_58, head_sha: fx.HEAD_58_MOVED } as PullFiles, 'The file list is of another commit than this card shows.'],
  ])('02b, %s: said so, and "Read again" asks the code host past the kept answer', async (_what, answer, sentence) => {
    files = answer
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(await within(c).findByText(sentence)).toBeInTheDocument()
    expect(c).not.toHaveTextContent(/older commit|Close and open/)
    expect(within(c).queryByText('src/components/Footer/Footer.tsx')).toBeNull()
    const plain = `/pull/files?owner=northwind&repo=storefront&provider=gitlab&host=${fx.HOST}&number=58`
    expect(filesCalls()).toEqual([plain])

    // The code host has the list by now.
    files = { ...fx.FILES_58, head_sha: fx.HEAD_58 }
    await userEvent.click(within(c).getByRole('button', { name: 'Read again' }))
    expect(await within(c).findByText('src/components/Footer/Footer.tsx')).toBeInTheDocument()
    expect(within(c).queryByText(sentence)).toBeNull()
    expect(filesCalls()).toEqual([plain, `${plain}&refresh=1`])
    // The card's own commit comes from the list and may be the side that lags: the list is read again too.
    expect(listCalls().length).toBeGreaterThan(1)
  })

  it('02b: only the read the person asked for goes past the kept answer; a later one does not', async () => {
    files = { ...fx.FILES_58, head_sha: fx.HEAD_58_MOVED }
    card()
    const c = await screen.findByTestId('ee-approve-card')
    await userEvent.click(await within(c).findByRole('button', { name: 'Read again' }))
    await waitFor(() => expect(filesCalls()).toHaveLength(2))
    expect(filesCalls()[1]).toMatch(/&refresh=1$/)
    // The same card reads its files once more by itself (the kept answer is thrown away): a plain read.
    await act(async () => { await client.invalidateQueries({ queryKey: ['issue-radar-ee', 'pull-files'] }) })
    await waitFor(() => expect(filesCalls()).toHaveLength(3))
    expect(filesCalls()[2]).not.toMatch(/refresh/)
  })

  it('02b: a list that names the commit the card shows, or names none, is shown', async () => {
    files = { ...fx.FILES_58, head_sha: fx.HEAD_58 }
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(await within(c).findByText('src/components/Footer/Footer.tsx')).toBeInTheDocument()
  })

  it('02c: in a narrow column the button drops under the text instead of squeezing it', async () => {
    card()
    const c = await screen.findByTestId('ee-approve-card')
    const row = within(c).getByRole('button', { name: 'Approve' }).parentElement!.parentElement!
    expect(row.className).toContain('flex-wrap')
    expect(row.firstElementChild!.className).toContain('min-w-[240px]')
    expect(within(c).getByRole('button', { name: 'Approve' }).className).toContain('whitespace-nowrap')
  })

  it('shows the page\'s own summary when it has one, and says when it is older than the latest change', async () => {
    wrap(<Page summary="The page's own summary." stale />)
    const c = await screen.findByTestId('ee-approve-card')
    expect(c).toHaveTextContent("The page's own summary.")
    expect(c).not.toHaveTextContent('Adds the version string')
    expect(c).toHaveTextContent('This summary was written before the latest change.')
  })

  it('a merge request no crew made, with green checks: "It is finished", and no crew is named', async () => {
    list = only({ ...fx.PAGE_APPROVE_58, crew: undefined })
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(c).toHaveTextContent('It is finished and the checks passed. It is merged a minute after you approve.')
    expect(c).not.toHaveTextContent(/crew/i)
  })

  it('names no crew and no tier it does not know, and does not say the checks passed when they did not', async () => {
    list = only({ ...fx.PAGE_APPROVE_58, crew: undefined, approve: { ...fx.PAGE_APPROVE_58.approve!, summary: undefined, tier: undefined, checks: { passed: 3, total: 6, state: 'running' } } })
    card()
    const c = await screen.findByTestId('ee-approve-card')
    // No crew made it (a person's own merge request): nothing is said about a crew.
    expect(c).toHaveTextContent('It is finished. It is merged after you approve and the checks pass.')
    expect(c).not.toHaveTextContent(/crew/i)
    expect(c).toHaveTextContent('3 of 6 checks passed')
    expect(c).not.toHaveTextContent('tier')
  })

  it('says nothing about a size the list has not read', async () => {
    list = withApprove({ changed_files: null, additions: null, deletions: null })
    card()
    const c = await screen.findByTestId('ee-approve-card')
    // The size is in the facts line; the file list under it (#53) is another read.
    const facts = within(c).getByText('6 of 6 checks passed').closest('div')!
    expect(facts).not.toHaveTextContent(/files|null/)
    expect(c).not.toHaveTextContent(/null/)
    expect(c).toHaveTextContent('6 of 6 checks passed')
  })

  it('a change too large to count its lines shows the files alone, and an empty address makes no link', async () => {
    list = withApprove({ changed_files: 40, additions: null, deletions: null, counts_error: 'diff_too_large', url: '' })
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(c).toHaveTextContent('40 files')
    expect(c).toHaveTextContent(/40 files\s*too large to count the lines\s*6 of 6 checks passed/)
    expect(within(c).queryByRole('link', { name: 'View changes' })).toBeNull()
  })

  it('Approve sends the commit the card showed, then says it is approved and asks the list again', async () => {
    card()
    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/apps/issue-radar-ee/pull/review')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ owner: 'northwind', repo: 'storefront', provider: 'gitlab', host: fx.HOST, number: 58, event: 'approve', body: '', head_sha: fx.HEAD_58 })
    const c = screen.getByTestId('ee-approve-card')
    await waitFor(() => expect(c).toHaveTextContent('You approved it.'))
    expect(within(c).queryByRole('button', { name: 'Approve' })).toBeNull()
    await waitFor(() => expect(listCalls().length).toBe(2))
    expect(changed).toHaveBeenCalled()
  })

  it('a head that moved under the open card: the click still sends the commit first shown, the refusal is said, and only the next click approves the new one', async () => {
    card()
    const c = await screen.findByTestId('ee-approve-card')
    // The 30-second poll brings a newer commit while the person reads.
    list = withApprove({ head_sha: fx.HEAD_58_MOVED, additions: 20 })
    await act(async () => { await client.invalidateQueries({ queryKey: needsYouKey(fx.REPO) }) })
    await waitFor(() => expect(c).toHaveTextContent('+20'))
    fetchMock.mockImplementationOnce(async () => json(409, { error: 'The head branch moved since this page last read it', code: 'review_conflict' }))

    await userEvent.click(within(c).getByRole('button', { name: 'Approve' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('!58 changed after you opened it. It was loaded again: look at it, then approve.')
    expect(sentHead(0)).toBe(fx.HEAD_58)
    expect(c).not.toHaveTextContent('You approved it.')

    await userEvent.click(within(c).getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
    expect(sentHead(1)).toBe(fx.HEAD_58_MOVED)
    await waitFor(() => expect(c).toHaveTextContent('You approved it.'))
  })

  it('a row without a commit offers no Approve and never reads as approved', async () => {
    list = withApprove({ head_sha: '' })
    card()
    const c = await screen.findByTestId('ee-approve-card')
    expect(within(c).queryByRole('button', { name: 'Approve' })).toBeNull()
    expect(c).not.toHaveTextContent('You approved it.')
  })

  it('a refusal with a sentence of its own is said that way and leaves the button', async () => {
    fetchMock.mockImplementationOnce(async () => json(403, { error: 'Your token was not brought to this gateway.', code: 'credential_not_carried' }))
    card()
    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Your own access token is not on this gateway. Do this on the code host, or add your token in the settings of the repository.')
    expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument()
  })

  it('what happened on one merge request does not show on the next one the page opens', async () => {
    fetchMock.mockImplementationOnce(async () => json(409, { error: 'moved', code: 'review_conflict' }))
    const view = card(58)
    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    view.rerender(<QueryClientProvider client={client}><Page number={61} /></QueryClientProvider>)
    const c = await screen.findByTestId('ee-approve-card')
    expect(c).toHaveTextContent('5 files +96 −12')
    expect(screen.queryByRole('alert')).toBeNull()
    await userEvent.click(within(c).getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toMatchObject({ number: 61, head_sha: fx.PAGE_APPROVE_61.approve!.head_sha })
  })

  it('a merge request that does not wait for an approval keeps the page\'s own summary card', async () => {
    card(60)
    await waitFor(() => expect(listCalls().length).toBe(1))
    expect(screen.getByTestId('page-summary').parentElement!.className).toBe('')
    expect(screen.queryByTestId('ee-approve-card')).toBeNull()
  })

  it('an approved merge request the merger cannot take is not offered for approval again', async () => {
    list = only({ ...fx.PAGE_APPROVE_58, kind: 'approved_blocked' })
    card()
    await waitFor(() => expect(listCalls().length).toBe(1))
    expect(screen.queryByTestId('ee-approve-card')).toBeNull()
  })
})

describe('the merge request list', () => {
  const Rail = () => <><NeedsYouFilterRow list="pulls" pick="needs_you" /><PrList /></>

  it('view 2: a card that waits for the person carries the chip, the others do not', async () => {
    wrap(<PrList />)
    expect(await screen.findAllByTestId('ee-needs-you-chip')).toHaveLength(2)
    for (const chip of screen.getAllByTestId('ee-needs-you-chip')) expect(chip).toHaveTextContent('needs you: approve')
    expect(screen.getByText('Paginate the orders export').closest('button')).not.toHaveTextContent('needs you')
  })

  it('view 2: the rail row shows its count and narrows the open list; a second click shows all again', async () => {
    wrap(<Rail />)
    const row = await screen.findByTestId('ee-filter-pulls-needs_you')
    expect(row).toHaveTextContent('Needs you2')
    expect(row).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByText('Paginate the orders export')).toBeInTheDocument()

    await userEvent.click(row)
    expect(row).toHaveAttribute('aria-pressed', 'true')
    expect(ctx.setPrStateFilter).toHaveBeenCalledWith('open')
    expect(ctx.openPulls).toHaveBeenCalled()
    await waitFor(() => expect(screen.queryByText('Paginate the orders export')).toBeNull())
    expect(screen.getByText('Show the app version in the footer')).toBeInTheDocument()
    expect(screen.getByText('Retry failed webhook deliveries')).toBeInTheDocument()

    await userEvent.click(row)
    expect(row).toHaveAttribute('aria-pressed', 'false')
    expect(await screen.findByText('Paginate the orders export')).toBeInTheDocument()
  })

  it('the count is the rows the narrowed list shows, also while an approved merge request cannot be merged', async () => {
    // The route counts three: two to approve and one that is approved and blocked, which has no chip here.
    list = {
      ...fx.PAGE_NEEDS_YOU, counts: { ...fx.PAGE_NEEDS_YOU.counts, pulls: 3 },
      groups: fx.PAGE_NEEDS_YOU.groups.map((g) => (g.key === 'approve'
        ? { ...g, count: 3, rows: [...g.rows, { ...fx.PAGE_APPROVE_58, kind: 'approved_blocked' as const, ref: { type: 'pull' as const, number: 64 } }] }
        : g)),
    }
    wrap(<Rail />)
    const row = await screen.findByTestId('ee-filter-pulls-needs_you')
    expect(row).toHaveTextContent('Needs you2')
    await userEvent.click(row)
    await waitFor(() => expect(screen.queryByText('Paginate the orders export')).toBeNull())
    expect(screen.getAllByTestId('ee-needs-you-chip')).toHaveLength(2)
    await userEvent.click(row) // the pick is kept per repository: leave it off for the next test
  })

  it('a tick for a bulk action does not stay on a merge request the row hides', async () => {
    ctx.checkedPulls = new Set([58, 60, 61])
    wrap(<Rail />)
    await userEvent.click(await screen.findByTestId('ee-filter-pulls-needs_you'))
    await waitFor(() => expect(ctx.togglePullChecked).toHaveBeenCalledWith(60))
    expect(ctx.togglePullChecked).not.toHaveBeenCalledWith(58)
    expect(ctx.togglePullChecked).not.toHaveBeenCalledWith(61)
    await userEvent.click(screen.getByTestId('ee-filter-pulls-needs_you'))
  })

  it('the pick narrows open merge requests only: on the merged list it is off and forgotten', async () => {
    const view = wrap(<Rail />)
    await userEvent.click(await screen.findByTestId('ee-filter-pulls-needs_you'))
    await waitFor(() => expect(screen.queryByText('Paginate the orders export')).toBeNull())
    ctx.prStateFilter = 'merged'
    view.rerender(<QueryClientProvider client={client}><Rail /></QueryClientProvider>)
    expect(await screen.findByText('Paginate the orders export')).toBeInTheDocument()
    expect(screen.getByTestId('ee-filter-pulls-needs_you')).toHaveAttribute('aria-pressed', 'false')
    ctx.prStateFilter = 'open'
    view.rerender(<QueryClientProvider client={client}><Rail /></QueryClientProvider>)
    expect(screen.getByText('Paginate the orders export')).toBeInTheDocument()
    expect(screen.getByTestId('ee-filter-pulls-needs_you')).toHaveAttribute('aria-pressed', 'false')
  })

  it('a list built from an old cache: the count is dimmed and says from when it is; with no cache at all it only dims', async () => {
    list = { ...fx.PAGE_NEEDS_YOU, stale: true }
    const view = wrap(<Rail />)
    const count = (await screen.findByTestId('ee-filter-pulls-needs_you')).lastElementChild!
    expect(count.className).toContain('opacity-40')
    expect(count.getAttribute('title')).toMatch(/^as of /)
    view.unmount()
    list = { ...fx.PAGE_NEEDS_YOU, stale: true, stale_reason: 'default_branch_unknown' }
    wrap(<Rail />)
    const unknown = (await screen.findByTestId('ee-filter-pulls-needs_you')).lastElementChild!
    expect(unknown.getAttribute('title')).toBe('Merge requests that wait for your approval are not listed yet: the merger has not run since this was set up.')
    cleanup()
    list = { ...fx.PAGE_NEEDS_YOU, stale: true, as_of: null }
    wrap(<Rail />)
    const bare = (await screen.findByTestId('ee-filter-pulls-needs_you')).lastElementChild!
    expect(bare.className).toContain('opacity-40')
    expect(bare.getAttribute('title')).toBeNull()
  })

  it('a gateway that cannot answer the list: no row, no chip, the whole list', async () => {
    list = new SetupApiError(404, '', '')
    wrap(<Rail />)
    await waitFor(() => expect(listCalls().length).toBe(1))
    expect(screen.queryByTestId('ee-filter-pulls-needs_you')).toBeNull()
    expect(screen.queryByTestId('ee-needs-you-chip')).toBeNull()
    expect(screen.getByText('Paginate the orders export')).toBeInTheDocument()
  })

  it('without a query client (upstream\'s own tests render the list so) nothing is asked and nothing breaks', () => {
    render(<Rail />)
    expect(screen.getByText('Paginate the orders export')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-filter-pulls-needs_you')).toBeNull()
    expect(call).not.toHaveBeenCalled()
  })
})

describe('needsYouApi and the copy', () => {
  it('asks the list for the repository, host included', async () => {
    await needsYouApi.list(fx.REPO)
    expect(call).toHaveBeenCalledWith('GET', `/needs-you?owner=northwind&repo=storefront&provider=gitlab&host=${fx.HOST}`)
  })

  it('finds the row of a merge request or an issue, a part as an issue', () => {
    expect(rowOf(fx.PAGE_NEEDS_YOU, 'pull', 58)).toBe(fx.PAGE_APPROVE_58)
    expect(rowOf(fx.PAGE_NEEDS_YOU, 'issue', 58)).toBeUndefined()
    expect(rowOf(undefined, 'pull', 58)).toBeUndefined()
    const part = { ...fx.PAGE_APPROVE_58, kind: 'answer' as const, ref: { type: 'part' as const, number: 150 } }
    expect(rowOf(only(part), 'issue', 150)).toBe(part)
  })

  it('names a tier label the way the mockup does', () => {
    expect(tierText('tier::1')).toBe('tier 1')
    expect(tierText('size/large')).toBe('size/large')
  })

  it('a refusal with no sentence of its own shows what the server said, else the general sentence', () => {
    expect(refusalText({ code: 'head_moved', message: 'server words' }, { ref: '!58' })).toContain('!58 changed after you opened it')
    expect(refusalText({ code: 'a_newer_code', message: 'what the server said' })).toBe('what the server said')
    for (const code of ['bad_request', 'repo_not_connected', 'repo_read_only', 'credential_not_carried', 'owner_only']) {
      const said = refusalText({ code, message: 'server words' })
      expect(said).not.toBe('server words')
      expect(said).not.toBe('This did not work. Try again.')
    }
    expect(refusalText({ code: 'owner_only', message: '' })).toBe('Only the owner of this dashboard can do this.')
    expect(refusalText({ code: 'repo_read_only', message: '' })).toBe('Your account cannot change this repository. Ask its owner for write access.')
    expect(refusalText({ code: '', message: '' })).toBe('This did not work. Try again.')
    // What only the route knows is said in its words; its fixed sentence only without them.
    expect(refusalText({ code: 'forge_error', message: 'the tier tier::1 is set, but the label could not be removed' })).toBe('the tier tier::1 is set, but the label could not be removed')
    expect(refusalText({ code: 'forge_error', message: '' })).toBe('The code host did not answer.')
  })
})

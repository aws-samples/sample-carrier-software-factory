/**
 * #271 (docs/designs/release-and-update.md, step 3 and section 6): the notice that a new
 * version of the factory is out, in the app's frame (#651).
 *
 *   - a newer version for this core: the version, the buttons and one line "What changed",
 *     closed; open, the note's "What changed" as Markdown (#651), the sha256, the bundle's
 *     address and the phrase of the upgrade
 *   - a newer version for another core: the line that says nothing will change here
 *   - nothing newer, or an unreadable channel: one grey line with "Check now", on the Overview
 *   - no channel, no look yet, or "Later": nothing
 *   - "Check now" and "Later" call the gateway and show its answer
 *   - #651: the fold, the Markdown, the whole section, a note cut at its limit, and no picture
 *     or script from the note; the notice on every page of the app (ReleaseFrame.test.tsx)
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

const setup = { releaseNotice: vi.fn(), releaseCheck: vi.fn(), releaseLater: vi.fn(), releaseUpdate: vi.fn(), gateway: vi.fn() }
const opened = vi.fn()
vi.mock('../apps/issue-radar-ee/ee/factoryStart', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/ee/factoryStart')>()
  return { ...real, openFactoryChat: async (_d: unknown, _n: unknown, title: string, message: () => Promise<string>) => { opened(title, await message()) } }
})
vi.mock('../apps/issue-radar-ee/ee/store', () => ({ useAppDispatch: () => vi.fn() }))
vi.mock('../apps/issue-radar-ee/ee/router', () => ({ useNavigate: () => vi.fn() }))
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, eeSetupApi: { ...real.eeSetupApi, ...setup } }
})

const { default: ReleaseNotice, ReleaseCheckLine } = await import('../apps/issue-radar-ee/ee/ReleaseNotice')

const OFFERED = {
  state: 'offered', checked_at: '2026-11-22T06:00:00Z', installed: 'v0.2.0', version: 'v0.3.0',
  sha256: 'a'.repeat(64), kirocrew: '0.12.1', core: '0.12.1',
  channel: 'https://gitlab.example.com/api/v4/projects/7/packages/generic/kirocrew-factory',
  bundle_url: 'https://gitlab.example.com/api/v4/projects/7/packages/generic/kirocrew-factory/v0.3.0/kirocrew-factory-bbbbbbbbbbbb.zip',
  changed: ['- The notice on the factory dashboard.', '- <b>not markup</b>'], note_error: null, error: null,
  phrase: 'upgrade my factory gateway to <zip>',
}

function wrap(node: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
})

/** #651: open "What changed". */
async function openFold() {
  const fold = await screen.findByTestId('ee-release-fold')
  expect(fold).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(fold)
  expect(fold).toHaveAttribute('aria-expanded', 'true')
}

describe('ReleaseNotice', () => {
  it('offers a newer version for this core with its note, sha256, bundle and the phrase', async () => {
    setup.releaseNotice.mockResolvedValue(OFFERED)
    wrap(<ReleaseNotice />)
    const box = await screen.findByTestId('ee-release-offered')
    expect(box).toHaveTextContent('Version v0.3.0 is out.')
    await openFold()
    expect(within(box).getByTestId('ee-release-changed')).toHaveTextContent('The notice on the factory dashboard.')
    // Raw HTML in the note is text: a tag in it is shown, never rendered (#651: Markdown is).
    expect(within(box).getByTestId('ee-release-changed')).toHaveTextContent('<b>not markup</b>')
    expect(box.querySelector('b')).toBeNull()
    expect(within(box).getByTestId('ee-release-sha')).toHaveTextContent(`sha256 ${'a'.repeat(64)}`)
    expect(within(box).getByTestId('ee-release-how')).toHaveTextContent('say "upgrade my factory gateway to <zip>"')
    expect(within(box).getByTestId('ee-release-bundle')).toHaveAttribute('href', OFFERED.bundle_url)
    expect(within(box).getByTestId('ee-release-bundle')).toHaveAttribute('rel', 'noreferrer noopener')
    // Step 4 (#272): the Update button, and the chat of the own gateway as the other way in.
    expect(within(box).getByTestId('ee-release-update')).toHaveTextContent('Update')
  })

  it('#632: shows the bundle as a link only for an http(s) address from the channel', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, bundle_url: 'javascript:alert(1)' })
    wrap(<ReleaseNotice />)
    const box = await screen.findByTestId('ee-release-offered')
    await openFold()
    expect(within(box).queryByTestId('ee-release-bundle')).toBeNull()
    expect(box.querySelector('a[href^="javascript"]')).toBeNull()
  })

  it('says a rehearsal version is one, and why it is offered', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, version: 'v0.3.0-test.1', rehearsal: true, from: 'release_channel' })
    wrap(<ReleaseNotice />)
    const box = await screen.findByTestId('ee-release-offered')
    await openFold()
    expect(within(box).getByTestId('ee-release-rehearsal')).toHaveTextContent(
      "This is a rehearsal version. It is offered because this gateway's setting release_channel points at a rehearsal channel")
  })

  it('says nothing of a rehearsal for a release', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, rehearsal: false, from: 'CHANNEL' })
    wrap(<ReleaseNotice />)
    await screen.findByTestId('ee-release-offered')
    await openFold()
    expect(screen.queryByTestId('ee-release-rehearsal')).toBeNull()
  })

  it('says when the note could not be read, and still offers the version', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, changed: null, note_error: 'the note answered HTTP 404' })
    wrap(<ReleaseNotice />)
    await openFold()
    expect(await screen.findByTestId('ee-release-note-error')).toHaveTextContent('the note answered HTTP 404')
    expect(screen.getByTestId('ee-release-how')).toBeInTheDocument()
  })

  it('says a version for another core changes nothing here', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'other_core', kirocrew: '0.13.0' })
    wrap(<ReleaseNotice />)
    const line = await screen.findByTestId('ee-release-other-core')
    expect(line).toHaveTextContent('Version v0.3.0 is out. It needs Kiro Crew 0.13.0; this gateway runs 0.12.1. Nothing will change here.')
    expect(screen.queryByTestId('ee-release-how')).toBeNull()
  })

  it('is one grey line with Check now when nothing is newer', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'current', version: 'v0.2.0', changed: null })
    wrap(<ReleaseCheckLine />)
    expect(await screen.findByTestId('ee-release-current')).toHaveTextContent('No newer version is out. This gateway runs v0.2.0.')
    expect(screen.getByTestId('ee-release-check')).toBeInTheDocument()
  })

  it('names the address and the reason when the channel cannot be read', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'unreadable', version: null, error: 'the channel answered HTTP 403' })
    wrap(<ReleaseCheckLine />)
    expect(await screen.findByTestId('ee-release-unreadable')).toHaveTextContent(
      `Could not read the release channel ${OFFERED.channel}: the channel answered HTTP 403`)
  })

  it('says there is no update channel and how to upgrade, on the Overview only (#692)', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'no_channel', channel: null, version: null, changed: null,
      error: 'no channel' })
    wrap(<><ReleaseNotice /><ReleaseCheckLine /></>)
    const line = await screen.findByTestId('ee-release-no_channel')
    expect(line).toHaveTextContent('This install has no update channel')
    expect(line).toHaveTextContent("install line at the newer release's tag (vX.Y.Z), then run carrier upgrade")
    expect(screen.getAllByTestId('ee-release-no_channel')).toHaveLength(1)
    expect(screen.queryByTestId('ee-release-frame')).toBeNull()
  })

  it.each(['none', 'later'])('shows nothing for %s', async (state) => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state })
    const { container } = wrap(<><ReleaseNotice /><ReleaseCheckLine /></>)
    await waitFor(() => { expect(setup.releaseNotice).toHaveBeenCalled() })
    expect(container).toBeEmptyDOMElement()
  })

  it('Check now looks at once and shows the answer', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'current', version: 'v0.2.0' })
    setup.releaseCheck.mockResolvedValue(OFFERED)
    wrap(<><ReleaseNotice /><ReleaseCheckLine /></>)
    // #651: nothing newer draws nothing in the frame, only the Overview's grey line.
    expect(await screen.findAllByTestId('ee-release-current')).toHaveLength(1)
    expect(screen.queryByTestId('ee-release-frame')).toBeNull()
    await userEvent.click(await screen.findByTestId('ee-release-check'))
    expect(await screen.findByTestId('ee-release-offered')).toBeInTheDocument()
    expect(screen.queryByTestId('ee-release-current')).toBeNull()
    expect(setup.releaseCheck).toHaveBeenCalledTimes(1)
  })

  it('Later hides the notice', async () => {
    setup.releaseNotice.mockResolvedValue(OFFERED)
    setup.releaseLater.mockResolvedValue({ ...OFFERED, state: 'later' })
    const { container } = wrap(<ReleaseNotice />)
    await userEvent.click(await screen.findByTestId('ee-release-later'))
    await waitFor(() => { expect(container).toBeEmptyDOMElement() })
    expect(setup.releaseLater).toHaveBeenCalledTimes(1)
  })

  // #651: folded, Markdown, the whole section, and nothing from the note that runs or calls out.
  it('#651: shows "What changed" closed; a click opens it, a second click closes it', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, first_gateway: true })
    wrap(<ReleaseNotice />)
    const box = await screen.findByTestId('ee-release-offered')
    // Closed: the version line with its buttons, the added gateways line, and "What changed".
    expect(within(box).getByTestId('ee-release-first')).toBeInTheDocument()
    expect(within(box).getByTestId('ee-release-update')).toBeInTheDocument()
    expect(within(box).getByTestId('ee-release-later')).toBeInTheDocument()
    expect(within(box).getByTestId('ee-release-fold')).toHaveTextContent('What changed')
    for (const id of ['ee-release-changed', 'ee-release-how', 'ee-release-bundle', 'ee-release-sha']) {
      expect(within(box).queryByTestId(id)).toBeNull()
    }
    await openFold()
    for (const id of ['ee-release-changed', 'ee-release-how', 'ee-release-bundle', 'ee-release-sha']) {
      expect(within(box).getByTestId(id)).toBeInTheDocument()
    }
    await userEvent.click(screen.getByTestId('ee-release-fold'))
    expect(screen.getByTestId('ee-release-fold')).toHaveAttribute('aria-expanded', 'false')
    expect(within(box).queryByTestId('ee-release-changed')).toBeNull()
    expect(within(box).queryByTestId('ee-release-sha')).toBeNull()
  })

  it.each([false, true])('#651: Update and Later work with "What changed" open: %s', async (opened) => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, first_gateway: false, update: null })
    setup.releaseUpdate.mockResolvedValue({ ...OFFERED, update: { to: 'v0.3.0', from: 'v0.2.0', result: null, lines: [], kind: 'updating', step: 'unpack' } })
    setup.releaseLater.mockResolvedValue({ ...OFFERED, state: 'later' })
    const view = wrap(<ReleaseNotice />)
    if (opened) await openFold()
    await userEvent.click(await screen.findByTestId('ee-release-update'))
    await userEvent.click(await screen.findByTestId('ee-release-mode-suits'))
    expect(setup.releaseUpdate).toHaveBeenCalledWith({ mode: 'when-it-suits' })
    view.unmount()
    const again = wrap(<ReleaseNotice />)
    if (opened) await openFold()
    await userEvent.click(await screen.findByTestId('ee-release-later'))
    await waitFor(() => { expect(again.container).toBeEmptyDOMElement() })
    expect(setup.releaseLater).toHaveBeenCalledTimes(1)
  })

  it('#651: renders the note as Markdown, with #123 linked to the factory\'s project', async () => {
    setup.releaseNotice.mockResolvedValue({
      ...OFFERED,
      repository: { provider: 'gitlab', host: 'gitlab.example.com', owner: 'ee', repo: 'factory' },
      changed: ['### AI review', '', '- The review reads `factory.yml` first (#123).', '- A line wrapped', '  in the middle of a sentence.',
        '', 'The phrase `upgrade my factory gateway to <zip>` stays as written, and so does `/factory', 'override <sha>` across a line.'],
    })
    const { container } = wrap(<ReleaseNotice />)
    await openFold()
    const note = screen.getByTestId('ee-release-changed')
    expect(within(note).getByRole('heading', { name: 'AI review' })).toBeInTheDocument()
    expect(within(note).getAllByRole('listitem')).toHaveLength(2)
    expect(within(note).getAllByRole('listitem')[1]).toHaveTextContent('A line wrapped in the middle of a sentence.')
    const code = [...note.querySelectorAll('code')].map((c) => c.textContent)
    expect(code).toEqual(['factory.yml', 'upgrade my factory gateway to <zip>', '/factory override <sha>'])
    expect(note.textContent).not.toContain('###')
    expect(note.textContent).not.toContain('`')
    expect(within(note).getByRole('link', { name: '#123' })).toHaveAttribute('href', 'https://gitlab.example.com/ee/factory/-/issues/123')
    expect(container.querySelector('pre')).toBeNull()
  })

  it('#651: shows a note of 120 lines whole', async () => {
    const lines = Array.from({ length: 120 }, (_v, i) => `- line ${i + 1} of the note`)
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, changed: lines })
    wrap(<ReleaseNotice />)
    await openFold()
    const items = within(screen.getByTestId('ee-release-changed')).getAllByRole('listitem')
    expect(items).toHaveLength(120)
    expect(items[119]).toHaveTextContent('line 120 of the note')
    expect(screen.queryByTestId('ee-release-goes-on')).toBeNull()
  })

  it('#651: a script and an image in the note neither run nor call another host', async () => {
    const fetched = vi.spyOn(globalThis, 'fetch')
    const ran = vi.fn()
    ;(globalThis as unknown as { ranFromNote: () => void }).ranFromNote = ran
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, changed: [
      '<script>window.ranFromNote()</script>',
      '![a picture](https://elsewhere.example.org/track.png)',
      '<img src="https://elsewhere.example.org/raw.png" onerror="window.ranFromNote()">',
      '<video poster="https://elsewhere.example.org/p.png"><source src="https://elsewhere.example.org/v.mp4"></video>',
      '[a link](https://elsewhere.example.org/page)',
    ] })
    const { container } = wrap(<ReleaseNotice />)
    await openFold()
    const note = screen.getByTestId('ee-release-changed')
    expect(container.querySelector('script, img, video, source, audio, picture, iframe')).toBeNull()
    expect(note).toHaveTextContent('<script>window.ranFromNote()</script>')
    // The picture is a link to it, which loads nothing until it is followed.
    expect(within(note).getByRole('link', { name: 'a picture' })).toHaveAttribute('href', 'https://elsewhere.example.org/track.png')
    expect(within(note).getByRole('link', { name: 'a link' })).toBeInTheDocument()
    await new Promise((r) => { setTimeout(r, 20) })
    expect(ran).not.toHaveBeenCalled()
    expect(fetched.mock.calls.filter(([u]) => String(u).includes('elsewhere.example.org'))).toEqual([])
    fetched.mockRestore()
  })

  // Review of !688, round 1: texts where reading the text and the renderer's parser disagree.
  const TRICKY: Array<[string, string[]]> = [
    ['an image after an escaped backslash', ['\\\\![a picture](https://elsewhere.example.org/b1.png)']],
    ['a fence the parser does not take (indented in a paragraph)', ['Some text', '    ```', '<img src="https://elsewhere.example.org/b2.png">', '```']],
    ['a fence that ends with its list item', ['- an item', '  ```', '  code', '<img src="https://elsewhere.example.org/b3.png">', '```']],
    ['a backtick in a link address', ['[a](https://x.example.org/`) <img src="https://elsewhere.example.org/b4.png"> `']],
    ['a backtick in a tag', ['<a title="`">x</a> b `c <img src="https://elsewhere.example.org/b5.png"> `']],
    ['an escaped backtick', ['\\`<img src="https://elsewhere.example.org/b6.png">`']],
    ['a reference image', ['![a picture][p]', '', '[p]: https://elsewhere.example.org/b7.png']],
  ]
  it.each(TRICKY)('#651: %s offers no picture and keeps no HTML', async (_name, changed) => {
    const { unsafeNodes, noteMarkdown } = await import('../apps/issue-radar-ee/ee/releaseNote')
    const md = noteMarkdown(changed, null)
    expect(md === null || unsafeNodes(md) === 0).toBe(true)
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, changed })
    const { container } = wrap(<ReleaseNotice />)
    await openFold()
    const note = screen.getByTestId('ee-release-changed')
    // No picture, and not even the renderer's "click to load" offer of one.
    expect(container.querySelector('img, video, audio, source, picture')).toBeNull()
    expect(note.querySelector('button[title*="elsewhere"]')).toBeNull()
    expect(note.querySelector('a[title="`"]')).toBeNull()
  })

  it('#651: a note cut at its limit ends with the line that it goes on, linked to the release', async () => {
    const release = 'https://gitlab.example.com/ee/factory/-/releases/v0.3.0'
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, changed_cut: true, release_url: release })
    const view = wrap(<ReleaseNotice />)
    await openFold()
    const link = within(screen.getByTestId('ee-release-goes-on')).getByRole('link')
    expect(link).toHaveTextContent('The note goes on: read it in the release')
    expect(link).toHaveAttribute('href', release)
    view.unmount()
    // A release address that is not http(s) is said without a link.
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, changed_cut: true, release_url: 'javascript:alert(1)' })
    wrap(<ReleaseNotice />)
    await openFold()
    expect(screen.getByTestId('ee-release-goes-on')).toHaveTextContent('The note goes on: read it in the release')
    expect(within(screen.getByTestId('ee-release-goes-on')).queryByRole('link')).toBeNull()
  })

  it('shows nothing without a query client', () => {
    const { container } = render(<ReleaseNotice />)
    expect(container).toBeEmptyDOMElement()
  })

  // #272: the update after the yes (design sections 7 to 9).
  const UPD = { to: 'v0.3.0', from: 'v0.2.0', result: null, lines: [] as string[] }

  it('Update sends the yes and shows that it runs', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, first_gateway: false, update: null })
    setup.releaseUpdate.mockResolvedValue({ ...OFFERED, update: { ...UPD, kind: 'updating', step: 'unpack' } })
    wrap(<ReleaseNotice />)
    expect(screen.queryByTestId('ee-release-first')).toBeNull()
    await userEvent.click(await screen.findByTestId('ee-release-update'))
    expect(setup.releaseUpdate).not.toHaveBeenCalled()
    await userEvent.click(await screen.findByTestId('ee-release-mode-suits'))
    expect(setup.releaseUpdate).toHaveBeenCalledWith({ mode: 'when-it-suits' })
    expect(await screen.findByTestId('ee-release-update-updating')).toHaveTextContent('Updating to v0.3.0 (unpack).')
    expect(screen.queryByTestId('ee-release-offered')).toBeNull()
  })

  it('on the first gateway, Update asks that the added gateways went first', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, first_gateway: true, update: null })
    setup.releaseUpdate.mockResolvedValue({ ...OFFERED, update: { ...UPD, kind: 'updating', step: 'unpack' } })
    wrap(<ReleaseNotice />)
    expect(await screen.findByTestId('ee-release-first')).toHaveTextContent('If this factory has added gateways, update them first.')
    await userEvent.click(screen.getByTestId('ee-release-update'))
    expect(setup.releaseUpdate).not.toHaveBeenCalled()
    await userEvent.click(await screen.findByRole('button', { name: 'They are: update' }))
    await userEvent.click(await screen.findByTestId('ee-release-mode-now'))
    await waitFor(() => { expect(setup.releaseUpdate).toHaveBeenCalledWith({ added_gateways_done: true, mode: 'now' }) })
  })

  it('Update asks how the factory stops, when it suits first, and Cancel sends nothing', async () => {
    // #340: the dialog offers both modes and says what each costs.
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, first_gateway: false, update: null })
    setup.gateway.mockResolvedValue({ merges: 1, problem: null, stopped: false, finishing: 2 })
    wrap(<ReleaseNotice />)
    await userEvent.click(await screen.findByTestId('ee-release-update'))
    const box = await screen.findByTestId('ee-release-mode')
    expect(await within(box).findByTestId('ee-release-mode-running')).toHaveTextContent('2 crew turns or steps run now.')
    const buttons = within(box).getAllByRole('button').map((b) => b.textContent)
    expect(buttons).toEqual(['When it suits', 'Right now', 'Cancel'])
    expect(box).toHaveTextContent('what they had not written is lost')
    await userEvent.click(within(box).getByTestId('ee-release-mode-cancel'))
    expect(screen.queryByTestId('ee-release-mode')).toBeNull()
    expect(setup.releaseUpdate).not.toHaveBeenCalled()
  })

  it('an ok result says so and offers the repository part', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'current', update: {
      ...UPD, kind: 'ok', result: 'ok', finish: [{ repository: 'ee/factory', message: 'finish the upgrade on ee/factory' }] } })
    wrap(<ReleaseNotice />)
    expect(await screen.findByTestId('ee-release-update-ok')).toHaveTextContent('This gateway runs v0.3.0.')
    await userEvent.click(screen.getByTestId('ee-release-finish'))
    await waitFor(() => { expect(opened).toHaveBeenCalledWith('Finish the upgrade on ee/factory', 'finish the upgrade on ee/factory') })
  })

  it('offers one button first to finish the upgrade on all repositories (#655)', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'current', update: {
      ...UPD, kind: 'ok', result: 'ok', finish: [
        { repository: 'all repositories', message: 'finish the upgrade on every repository this gateway serves' },
        { repository: 'ee/one', message: 'finish the upgrade on ee/one' },
        { repository: 'ee/two', message: 'finish the upgrade on ee/two' },
      ] } })
    wrap(<ReleaseNotice />)
    await screen.findByTestId('ee-release-update-ok')
    const buttons = screen.getAllByTestId('ee-release-finish')
    expect(buttons.map((b) => b.textContent)).toEqual([
      'Finish the upgrade on all repositories', 'Finish the upgrade on ee/one', 'Finish the upgrade on ee/two'])
    await userEvent.click(buttons[0])
    await waitFor(() => { expect(opened).toHaveBeenCalledWith(
      'Finish the upgrade on all repositories', 'finish the upgrade on every repository this gateway serves') })
  })

  it('a bundle that did not match changed nothing, and Update is offered again', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, update: { ...UPD, kind: 'unchanged', result: 'download' } })
    wrap(<ReleaseNotice />)
    expect(await screen.findByTestId('ee-release-update-unchanged')).toHaveTextContent(
      'The downloaded bundle does not match the published sha256. Nothing was changed.')
    expect(screen.getByTestId('ee-release-update')).toHaveTextContent('Update')
  })

  it('a download that failed for another reason says that reason, not the sha256', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, update: {
      ...UPD, kind: 'unchanged', result: 'download', reason: 'the bundle answered HTTP 404', lines: ['the bundle answered HTTP 404'] } })
    wrap(<ReleaseNotice />)
    const box = await screen.findByTestId('ee-release-update-unchanged')
    expect(box).toHaveTextContent('The update to v0.3.0 changed nothing: the bundle answered HTTP 404')
    expect(box).not.toHaveTextContent('sha256')
  })

  it('a failed step says the previous version runs, with the lines, and offers Try again', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, update: {
      ...UPD, kind: 'failed', result: 'verify', step: 'verify', lines: ['upgrade failed at step verify'] } })
    wrap(<ReleaseNotice />)
    expect(await screen.findByTestId('ee-release-update-failed')).toHaveTextContent(
      'The update to v0.3.0 failed at step verify. The previous version v0.2.0 runs again.')
    expect(screen.getByTestId('ee-release-update-lines')).toHaveTextContent('upgrade failed at step verify')
    expect(screen.getByTestId('ee-release-update')).toHaveTextContent('Try again')
  })

  it('a gateway left stopped says so, and nothing else', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, update: { ...UPD, kind: 'stopped', result: 'start', step: 'start' } })
    wrap(<ReleaseNotice />)
    expect(await screen.findByTestId('ee-release-update-stopped')).toHaveTextContent(
      'The factory gateway is stopped. The copy of v0.2.0 is kept; the next run puts it back first.')
    expect(screen.queryByTestId('ee-release-update')).toBeNull()
  })

  it('a Resume that was not taken says the new release runs and to press Resume', async () => {
    setup.releaseNotice.mockResolvedValue({ ...OFFERED, state: 'current', update: { ...UPD, kind: 'resume', result: 'resume' } })
    wrap(<ReleaseNotice />)
    expect(await screen.findByTestId('ee-release-update-resume')).toHaveTextContent(
      'This gateway runs v0.3.0, but the factory did not take its Resume: it stays paused until you press Resume.')
  })
})

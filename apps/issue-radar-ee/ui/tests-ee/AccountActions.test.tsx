/**
 * Issue Radar EE: the actions of the Accounts page (accounts plan, task U6), on
 * the backend's own list answers (`accountsListFixtures.ts`) and hand-written
 * answers of the renew and remove routes. Nothing here talks to a code host.
 *
 *   - view D2, now complete: "Renew" on the row that expires soon, "Remove" on the unused one;
 *   - view D3: "Manage" opens the row: the four facts, the actions, the line that explains them;
 *   - view D4: Remove says what stops and what happens on the code host before its red button;
 *   - the texts under the frames, and every refusal of the two routes.
 */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { Account, AccountsList, RemovePreview } from '../apps/issue-radar-ee/ee/accountsApi'
import * as fx from './eeown-accountsListFixtures'

/** Every call of the page's client module goes through `setupCall`. */
const call = vi.fn()
const setup = { storeSecret: vi.fn(), putGithubApp: vi.fn(), verifyCredential: vi.fn(), credentials: vi.fn(), forges: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  eeSetupApi: setup, setupCall: call,
}))
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ({}) }))
vi.mock('../apps/issue-radar-ee/components/CrewEditor', () => ({ default: () => null }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const AccountsPage = (await import('../apps/issue-radar-ee/ee/AccountsPage')).default
const { accountsApi, canRenew } = await import('../apps/issue-radar-ee/ee/accountsApi')
const copy = await import('../apps/issue-radar-ee/ee/setupCopy')

const TOKEN = 'glpat-SECRETVALUE1234567890'
function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}
/** What the gateway answers; `routes` keeps the latest answer per `METHOD path` (a function is called with the body). */
let routes: Record<string, unknown>
function gateway(list: AccountsList, more: Record<string, unknown> = {}) {
  routes = { 'GET /accounts': list, 'POST /accounts/check': list, ...more }
  call.mockImplementation(async (method: string, path: string, body?: unknown) => {
    let hit = routes[`${method} ${path}`]
    if (typeof hit === 'function') hit = await (hit as (b: unknown) => unknown)(body)
    if (hit instanceof Error) throw hit
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
  setup.forges.mockResolvedValue({ forges: { gl: { kind: 'gitlab', host: fx.GL_HOST, roles: {}, fallback: 'none' }, gh: { kind: 'github', host: 'github.com', roles: {}, fallback: 'none' } } })
  setup.credentials.mockResolvedValue({ credentials: list.accounts.map((a) => ({ ref: a.ref, kind: a.storage === 'vault' ? 'vault' : 'file', status: 'ok', used_by: [] })) })
}
const calls = (method: string, path: string) => call.mock.calls.filter((c) => c[0] === method && c[1] === path)
const row = (ref: string) => screen.getByTestId(`ee-account-${ref}`)
const panel = (ref: string) => screen.getByTestId(`ee-account-panel-${ref}`)
const manage = async (ref: string) => { await userEvent.click(await screen.findByTestId(`ee-account-manage-${ref}`)); return panel(ref) }
const preview = (ref: string, p: Partial<RemovePreview>): RemovePreview => ({ ref, login: null, stops: [], on_forge: 'revoke', ...p })
const stop = (project: string, as: string, effect: string, then = 'nothing') => ({ binding: project.split('/')[1], project, as, effect, then })
const without = (list: AccountsList, ref: string): AccountsList => ({ ...list, accounts: list.accounts.filter((a) => a.ref !== ref) })
const one = (ref: string, more: Partial<Account>): AccountsList => ({ ...fx.D1, accounts: fx.D1.accounts.map((a) => (a.ref === ref ? { ...a, ...more } as Account : a)) })

beforeEach(() => { for (const f of [call, ...Object.values(setup)]) f.mockReset() })

describe('view D3: "Manage" opens the row', () => {
  it('says what the account is, offers its four actions and explains them in one line', async () => {
    gateway(fx.D1)
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    expect(within(row('gl-crew-gamma')).getByTestId('ee-account-manage-gl-crew-gamma')).toHaveTextContent('Close')
    expect(p).toHaveTextContent('Role on GitLab: Developer, scopes api and write_repository')
    expect(p).toHaveTextContent('Created: by Issue Radar, Nov 11, 2026')
    expect(p).toHaveTextContent('Stored: in a file only you can read')
    expect(p).toHaveTextContent(/Last check: .+, signs in/)
    expect(within(p).getAllByRole('button').map((b) => b.textContent)).toEqual(['Check now', 'Renew', 'Replace', 'Remove'])
    expect(p).toHaveTextContent('Renew: a new token is made for this account with your own access token, and the old one is revoked.')
    expect(p).toHaveTextContent('The account then signs in as a new bot user')
    expect(p).toHaveTextContent('Replace: paste a token you made yourself.')
    // What happens on the code host is the preview's to say, not this line's.
    expect(p).toHaveTextContent(`Remove: delete it here; what stops, and whether the token is revoked on ${fx.GL_HOST}, is said before you confirm.`)
    // The keyboard is where the page changed.
    expect(p).toHaveFocus()
    // Opening a row asks the gateway for nothing and changes nothing.
    expect(call.mock.calls.filter((c) => c[0] === 'POST')).toHaveLength(0)
    await userEvent.click(within(row('gl-crew-gamma')).getByTestId('ee-account-manage-gl-crew-gamma'))
    expect(screen.queryByTestId('ee-account-panel-gl-crew-gamma')).toBeNull()
    expect(screen.getByTestId('ee-account-manage-gl-crew-gamma')).toHaveFocus()
  })

  it('your own token: Check now and Replace only; Issue Radar never renews or revokes a person\'s token', async () => {
    gateway(fx.D1)
    wrap(<AccountsPage />)
    const p = await manage('gl-you')
    expect(within(p).getAllByRole('button').map((b) => b.textContent)).toEqual(['Check now', 'Replace'])
    expect(p).toHaveTextContent('Issue Radar never renews or revokes a person’s own token.')
    expect(p).toHaveTextContent('Created: pasted by you, Nov 11, 2026')
    expect(p).toHaveTextContent('Role on GitLab: scope api')
    expect(p).not.toHaveTextContent('Remove:')
  })

  it('a GitHub App: Check now, Replace, Remove; nothing to renew, and Remove only forgets it here', async () => {
    gateway(fx.D1)
    wrap(<AccountsPage />)
    const p = await manage('gh-merger')
    expect(within(p).getAllByRole('button').map((b) => b.textContent)).toEqual(['Check now', 'Replace', 'Remove'])
    expect(p).toHaveTextContent('A GitHub App renews its own tokens: there is nothing to renew.')
    expect(p).toHaveTextContent("Stored: in Kiro Crew's secrets vault")
    expect(p).toHaveTextContent('Role on GitHub: a GitHub App; what it may do is set on GitHub')
    expect(p).toHaveTextContent('Replace: enter another App’s IDs and key.')
    expect(p).toHaveTextContent('Remove: forget it here. The App and its installation stay on GitHub: uninstall or delete it there.')
  })

  it('a token you pasted: no Renew, and the page says how it is renewed instead', async () => {
    gateway(one('gl-crew-gamma', { created_by: 'person' }))
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    expect(within(p).getAllByRole('button').map((b) => b.textContent)).toEqual(['Check now', 'Replace', 'Remove'])
    expect(p).toHaveTextContent('Only an account Issue Radar created is renewed here. For this one, paste a new token with Replace.')
    expect(p).toHaveTextContent('Created: pasted by you')
    expect(p).toHaveTextContent(`Remove: forget it here; what stops is said before you confirm. A token you pasted is not revoked on ${fx.GL_HOST}.`)
  })

  it('says "not known" where the list does not say, and "never" for an account never checked', async () => {
    gateway(one('gl-crew-gamma', { created_by: 'unknown', created_at: undefined, access: undefined, scopes: undefined, last_check: undefined, storage: 'other' }))
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    expect(p).toHaveTextContent('Role on GitLab: not known until it is checked')
    expect(p).toHaveTextContent('Created: not known')
    expect(p).toHaveTextContent('Stored: outside Issue Radar')
    expect(p).toHaveTextContent('Last check: never')
    // Kept outside the app: nothing to paste into from here.
    expect(within(p).queryByRole('button', { name: 'Replace' })).toBeNull()
    // So the line does not name a button the row does not have.
    expect(p).toHaveTextContent('Only an account Issue Radar created is renewed here.')
    expect(p).not.toHaveTextContent('Replace')
  })

  it('"Check now" checks this account only and reads the list again', async () => {
    gateway(fx.D1)
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Check now' }))
    await waitFor(() => expect(calls('POST', '/accounts/check').map((c) => c[2])).toEqual([{ ref: 'gl-crew-gamma' }]))
    await waitFor(() => expect(calls('GET', '/accounts').length).toBeGreaterThan(1))
  })

  it('"Replace" opens the paste fields; the token is typed once and is not left in the page', async () => {
    gateway(fx.D1)
    setup.storeSecret.mockResolvedValue({})
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Replace' }))
    const form = await screen.findByTestId('ee-account-paste-gl-crew-gamma')
    await userEvent.type(within(form).getByTestId('ee-account-paste-gl-crew-gamma-token'), TOKEN)
    await userEvent.click(within(form).getByRole('button', { name: 'Replace the token' }))
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalledTimes(1))
    expect(setup.storeSecret.mock.calls[0].slice(0, 2)).toEqual(['gl-crew-gamma', TOKEN])
    await waitFor(() => expect(document.body.innerHTML).not.toContain(TOKEN))
  })
})

describe('Renew', () => {
  const RENEWED = { ref: 'gl-crew-alpha', expires_at: '2027-11-11', login: 'project_11_bot_alpha2', old_revoked: true, recorded: true }

  it('view D2: the row that expires soon has "Renew…": it opens the row, which says what a renewal does; "Renew" there renews', async () => {
    gateway(fx.D2, { 'POST /accounts/gl-crew-alpha/renew': RENEWED })
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId('ee-account-renew-gl-crew-alpha'))
    const p = panel('gl-crew-alpha')
    expect(p).toHaveTextContent('The account then signs in as a new bot user')
    // Said before it runs: the row's button renews nothing.
    expect(calls('POST', '/accounts/gl-crew-alpha/renew')).toHaveLength(0)
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    await waitFor(() => expect(calls('POST', '/accounts/gl-crew-alpha/renew').map((c) => c[2])).toEqual([{}]))
    const said = await screen.findByTestId('ee-account-renewed-gl-crew-alpha')
    expect(said).toHaveTextContent('Renewed. The new token expires on Nov 11, 2027. It signs in as project_11_bot_alpha2 now.')
    expect(said).not.toHaveTextContent('could not')
    await waitFor(() => expect(calls('GET', '/accounts').length).toBeGreaterThan(1))
  })

  it('nothing is renewed by opening the page or the row', async () => {
    gateway(fx.D2, { 'POST /accounts/gl-crew-gamma/renew': RENEWED })
    wrap(<AccountsPage />)
    await manage('gl-crew-gamma')
    expect(call.mock.calls.filter((c) => String(c[1]).endsWith('/renew'))).toHaveLength(0)
  })

  it.each([
    [{ login: null }, 'Its first check did not pass: press Check now.'],
    [{ old_revoked: false }, `The old token could not be revoked: it stays valid on ${fx.GL_HOST} until its own expiry, unused. Delete it there under Settings → Access tokens.`],
    [{ recorded: false }, 'The renewal could not be noted as made by Issue Radar, so the account now reads as pasted: it is not renewed here again, and Remove will not revoke it.'],
  ])('a renewal that is only partly known says so (%o)', async (more, sentence) => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/renew': { ...RENEWED, ref: 'gl-crew-gamma', ...more } })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    expect(await screen.findByTestId('ee-account-renewed-gl-crew-gamma')).toHaveTextContent(sentence)
  })

  it.each([
    [new SetupApiError(409, 'renew_unsupported', 'a token the person pasted is not renewed here'), 'This account is not renewed here', 'a token the person pasted is not renewed here'],
    [new SetupApiError(400, 'credential_rejected', ''), 'The account was not renewed', `${fx.GL_HOST} refuses this account's token or your own`],
    [new SetupApiError(502, 'forge_error', '', { made: 'no' }), 'The account was not renewed', 'No new token was made. Try again.'],
    // Without the word: nothing is claimed about the token.
    [new SetupApiError(502, 'forge_error', ''), 'The account was not renewed', 'A token created just now may be left there, unused; the older one of that name is the one in use.'],
    // The gateway's sentence names the possible leftover by its creation time: shown as it is.
    [new SetupApiError(502, 'forge_error', 'A token created about 2026-11-11 14:02 UTC may be left; the older one is in use.', { made: 'unknown', left_token_created_at: '2026-11-11 14:02 UTC' }), 'The account was not renewed', 'A token created about 2026-11-11 14:02 UTC may be left; the older one is in use.'],
    // A sentence that names the leftover by name alone (an older gateway) is not shown as the instruction.
    [new SetupApiError(502, 'forge_error', 'if GitLab did create ee-crew-gamma, revoke it there', { made: 'unknown' }), 'The account was not renewed', 'A token created just now may be left there, unused; the older one of that name is the one in use.'],
    // Renew's own sentence, not create's.
    [new SetupApiError(500, 'account_not_stored', '', { revoked: true }), 'The account was not renewed', 'was revoked again. The old token is still in use and nothing changed.'],
    [new SetupApiError(500, 'account_not_stored', 'It was revoked again. What is stored here was changed meanwhile and was left as it is.', { revoked: true }), 'The account was not renewed', 'What is stored here was changed meanwhile and was left as it is.'],
    // Not revoked: the token is named by ID and creation time, in the gateway's words, never by name alone.
    [new SetupApiError(500, 'account_not_stored', 'delete the token with ID 58, created about 2026-11-11 14:02 UTC, and no other token of that name. The older one is the one in use: leave it.', { revoked: false }), 'The account was not renewed', 'delete the token with ID 58, created about 2026-11-11 14:02 UTC, and no other token of that name. The older one is the one in use: leave it.'],
    [new SetupApiError(500, 'account_not_stored', '', { revoked: false, left_token_id: 58, left_token_created_at: '2026-11-11 14:02 UTC' }), 'The account was not renewed', `On ${fx.GL_HOST}, delete the token with ID 58, created about 2026-11-11 14:02 UTC, and no other token of that name: the older one is the one in use.`],
    [new SetupApiError(500, 'account_not_stored', '', { stored: 'unknown' }), 'It is not known which token this account uses now', 'and neither it nor the old one was revoked. Delete neither yet: press Check now, then renew or replace.'],
    [new SetupApiError(409, 'account_create_refused', 'refused', { reason: 'token_scope', detail: 'your token lacks the api scope' }), 'The account was not renewed', 'Your access token does not have the api scope, so it cannot make the new token. You can make a token yourself and paste it with Replace.'],
    [new SetupApiError(409, 'account_create_refused', 'refused', { reason: 'forge_unsupported' }), 'The account was not renewed', `The address of ${fx.GL_HOST} is not one this gateway may call.`],
    [new SetupApiError(409, 'account_create_refused', 'refused', { reason: 'unknown', detail: 'Bot users are not allowed here' }), 'The account was not renewed', `No new token was made: the answer of ${fx.GL_HOST} is under Details.`],
    [new SetupApiError(409, 'account_create_refused', 'no access token of yours is stored for this code host', { reason: 'unknown' }), 'The account was not renewed', 'no access token of yours is stored for this code host You can make a token yourself and paste it with Replace.'],
    [new SetupApiError(404, 'credential_not_found', ''), 'This account is no longer here', 'The list was read again.'],
  ])('a renewal that did not happen says what is true now (%#)', async (error, title, fix) => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/renew': error })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    const failed = await screen.findByTestId('ee-account-renew-failed-gl-crew-gamma')
    expect(failed).toHaveTextContent(title)
    expect(failed).toHaveTextContent(fix)
    expect(screen.getByTestId('ee-account-renewed-gl-crew-gamma')).toBeEmptyDOMElement()
  })

  it('an old token that could not be revoked: the gateway\'s own sentence says which of the two to revoke, as it is', async () => {
    const message = `The old token could not be revoked. ${fx.GL_HOST} now lists two tokens named ee-crew-gamma under Settings → Access tokens: revoke the OLDER one, the one that was there before this renewal (ID 41, expires 2026-12-01). The one created today is the one in use: do not revoke it.`
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/renew': { ...RENEWED, ref: 'gl-crew-gamma', old_revoked: false, old_token: { id: 41, expires_at: '2026-12-01' }, message } })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    const said = await screen.findByTestId('ee-account-renewed-gl-crew-gamma')
    await waitFor(() => expect(said).toHaveTextContent(message))
    expect(said).not.toHaveTextContent('until its own expiry, unused')
  })

  it('a renewal that could not be recorded names both tokens by ID, for the person to revoke later', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/renew': { ...RENEWED, ref: 'gl-crew-gamma', recorded: false, old_token_id: 41, new_token_id: 58 } })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    await waitFor(() => expect(screen.getByTestId('ee-account-renewed-gl-crew-gamma')).toHaveTextContent(`On ${fx.GL_HOST} the new token has ID 58 (the old one: ID 41): when this account goes, revoke token 58 there yourself.`))
  })

  it('other live tokens of the same name are listed after a renewal, never called the app\'s, with no button that revokes them', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/renew': { ...RENEWED, ref: 'gl-crew-gamma', strays: { checked: true, found: [7, 9], held_known: false } } })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    const said = await screen.findByTestId('ee-account-renewed-gl-crew-gamma')
    // The gateway could not tell its own accounts apart: one of them may be this Kiro Crew's, so none is to be revoked yet.
    await waitFor(() => expect(said).toHaveTextContent('GitLab also lists 2 other live tokens named ee-crew-gamma (ID 7 and 9). One of them may belong to an account of this Kiro Crew: do not revoke any of them until it is known whose each is. Check your accounts first (Check now).'))
    expect(said).not.toHaveTextContent('that this app does not hold')
    expect(said).not.toHaveTextContent('revoke it on GitLab yourself')
    expect(within(p).getAllByRole('button').map((b) => b.textContent)).toEqual(['Check now', 'Renew', 'Replace', 'Remove'])
  })

  it('other live tokens the gateway could tell apart from its own: not this app\'s, and the person may revoke a leftover', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/renew': { ...RENEWED, ref: 'gl-crew-gamma', strays: { checked: true, found: [7, 9], held_known: true } } })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    const said = await screen.findByTestId('ee-account-renewed-gl-crew-gamma')
    await waitFor(() => expect(said).toHaveTextContent('GitLab also lists 2 other live tokens named ee-crew-gamma that this app does not hold (ID 7 and 9). They may belong to another Kiro Crew or to a person; if one is left over from a failed attempt, revoke it on GitLab yourself.'))
    expect(said).not.toHaveTextContent('Check your accounts first')
  })

  it('one other token the gateway could not tell apart from its own', () => {
    expect(copy.straysCopy({ checked: true, found: [3], held_known: false }, 'x')).toBe('GitLab also lists 1 other live token named x (ID 3). It may belong to an account of this Kiro Crew: do not revoke it until it is known whose it is. Check your accounts first (Check now).')
  })

  it('a new check takes the last renewal\'s answer off the screen', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/renew': new SetupApiError(500, 'account_not_stored', '', { stored: 'unknown' }) })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Renew' }))
    await screen.findByTestId('ee-account-renew-failed-gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Check now' }))
    await waitFor(() => expect(screen.queryByTestId('ee-account-renew-failed-gl-crew-gamma')).toBeNull())
  })

  it('a broken account is replaced in its own box: the opened row has neither Renew nor a second set of fields', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    const p = await manage('gl-merger')
    expect(within(p).queryByRole('button', { name: 'Renew' })).toBeNull()
    expect(within(p).queryByRole('button', { name: 'Replace' })).toBeNull()
    expect(p).toHaveTextContent('This account no longer signs in: the box above replaces it.')
  })

  it('an unused account also has "Manage": its facts and Check now are reachable', async () => {
    gateway(fx.D2)
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-beta')
    expect(within(p).getByRole('button', { name: 'Check now' })).toBeInTheDocument()
    expect(p).toHaveTextContent('Created:')
  })

  it('an App whose key is kept under another name: Replace says where to change it instead of opening nothing', async () => {
    gateway(fx.D1)
    setup.credentials.mockResolvedValue({ credentials: [{ ref: 'gh-merger', kind: 'vault', status: 'ok', used_by: [], private_key: 'some-other-key' }] })
    wrap(<AccountsPage />)
    const p = await manage('gh-merger')
    await userEvent.click(within(p).getByRole('button', { name: 'Replace' }))
    expect(await screen.findByTestId('ee-account-replace-elsewhere-gh-merger')).toHaveTextContent('change it on the Setup page')
    expect(screen.queryByTestId('ee-account-paste-gh-merger')).toBeNull()
  })

  it('is offered only for an account the app made, whatever the list\'s actions say', () => {
    expect(canRenew({ actions: ['check', 'renew'], created_by: 'app' })).toBe(true)
    expect(canRenew({ actions: ['check', 'renew'], created_by: 'person' })).toBe(false)
    expect(canRenew({ actions: ['check'], created_by: 'app' })).toBe(false)
  })
})

describe('view D4: Remove says what stops before anything happens', () => {
  it('a crew\'s account: what stops, where, what happens to the token, then "Revoke and remove"', async () => {
    gateway(fx.D1, {
      'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', { stops: [stop('northwind/mobile-api', 'crew Gamma', 'crew')] }),
      'POST /accounts/gl-crew-gamma/remove': () => { routes['GET /accounts'] = without(fx.D1, 'gl-crew-gamma'); return { removed: true, on_forge: 'revoked' } },
    })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    const b = await screen.findByTestId('ee-account-remove-box-gl-crew-gamma')
    expect(b).toHaveTextContent('Remove ee-crew-gamma?')
    await waitFor(() => expect(b).toHaveTextContent('Crew Gamma stops working in northwind/mobile-api: it can no longer push or open merge requests.'))
    // Before the click: which token is revoked on the code host, and that it may be none.
    expect(b).toHaveTextContent(`On ${fx.GL_HOST} Issue Radar revokes the access token ee-crew-gamma that Issue Radar made in northwind/mobile-api, and only that one.`)
    expect(b).toHaveTextContent(`and only that one. If it cannot show that the stored token is that one, it revokes nothing there and says so, with that token's ID. The account is deleted from this gateway.`)
    expect(b).not.toHaveTextContent('is revoked')
    expect(b).toHaveTextContent('This cannot be undone; you can create a new account later.')
    expect(within(b).getAllByRole('button').map((x) => x.textContent)).toEqual(['Cancel', 'Revoke and remove'])
    // Nothing is removed by opening the box.
    expect(calls('POST', '/accounts/gl-crew-gamma/remove')).toHaveLength(0)
    await userEvent.click(within(b).getByRole('button', { name: 'Revoke and remove' }))
    await waitFor(() => expect(calls('POST', '/accounts/gl-crew-gamma/remove').map((c) => c[2])).toEqual([{ confirm: 'gl-crew-gamma' }]))
    await waitFor(() => expect(screen.queryByTestId('ee-account-gl-crew-gamma')).toBeNull())
    // The row is gone; what the remove did is said where it stays.
    expect(screen.getByTestId('ee-accounts-removed')).toHaveTextContent(`Removed ee-crew-gamma. Its token is revoked on ${fx.GL_HOST}.`)
    // Nothing asked what stops again for an account that is gone.
    expect(calls('POST', '/accounts/gl-crew-gamma/remove/preview')).toHaveLength(1)
  })

  it('the red button is not there until the gateway has said what stops', async () => {
    let answer: (p: unknown) => void = () => {}
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/remove/preview': () => new Promise((r) => { answer = r }) })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    const b = await screen.findByTestId('ee-account-remove-box-gl-crew-gamma')
    expect(b).toHaveTextContent('Reading what stops…')
    expect(b).toHaveFocus()
    expect(within(b).getAllByRole('button').map((x) => x.textContent)).toEqual(['Cancel'])
    answer(preview('gl-crew-gamma', {}))
    expect(await within(b).findByRole('button', { name: 'Revoke and remove' })).toBeInTheDocument()
  })

  it('"Cancel" goes back to the opened row and removes nothing', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', {}) })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    await userEvent.click(within(await screen.findByTestId('ee-account-remove-box-gl-crew-gamma')).getByRole('button', { name: 'Cancel' }))
    expect(panel('gl-crew-gamma')).toBeInTheDocument()
    expect(call.mock.calls.filter((c) => String(c[1]).endsWith('/remove'))).toHaveLength(0)
  })

  it('view D2: an account nothing uses has "Remove" on its row; nothing stops', async () => {
    gateway(fx.D2, { 'POST /accounts/gl-crew-beta/remove/preview': preview('gl-crew-beta', {}) })
    wrap(<AccountsPage />)
    await userEvent.click(await screen.findByTestId('ee-account-remove-gl-crew-beta'))
    const b = await screen.findByTestId('ee-account-remove-box-gl-crew-beta')
    await waitFor(() => expect(b).toHaveTextContent(`Nothing uses it, so nothing stops. On ${fx.GL_HOST} Issue Radar revokes the access token ee-crew-beta that Issue Radar made`))
    await userEvent.click(within(b).getByRole('button', { name: 'Cancel' }))
    // Back to the row as it was: this one had no opened row before.
    expect(screen.queryByTestId('ee-account-remove-box-gl-crew-beta')).toBeNull()
    expect(screen.queryByTestId('ee-account-panel-gl-crew-beta')).toBeNull()
  })

  it.each([
    ['the merger', 'gl-merger', [stop('northwind/storefront', 'merger', 'merging'), stop('northwind/mobile-api', 'merger', 'merging')],
      'Merging stops in northwind/storefront and northwind/mobile-api: approved merge requests stay open until a new merger account exists.', `deleted from the vault.`],
    // The gateway says what acts in the account's place: the page does not say "stops" where something takes over.
    ['automation', 'gl-automation', [stop('northwind/storefront', 'automation', 'automation', 'owner_login'), stop('northwind/mobile-api', 'automation', 'automation', 'owner_login')],
      "The automatic steps in northwind/storefront and northwind/mobile-api then run under this computer's own sign-in, not as this account.", 'deleted from this gateway.'],
    ['automation that also triages', 'gl-automation', [stop('northwind/storefront', 'automation', 'automation', 'owner_login'), stop('northwind/storefront', 'triager', 'triage')],
      "The automatic steps in northwind/storefront then run under this computer's own sign-in, not as this account. Triage stops in northwind/storefront: new issues get no tier label until a new triager account exists.", 'deleted from this gateway.'],
    ['the triager', 'gl-triager', [stop('northwind/storefront', 'triager', 'triage', 'automation')],
      'Triage in northwind/storefront is then done by the automation account.', 'deleted from this gateway.'],
    ['a word a newer gateway uses', 'gl-triager', [stop('northwind/storefront', 'triager', 'triage', 'something_new')],
      'This account is no longer used in northwind/storefront.', 'deleted from this gateway.'],
    ['a use on the code host that no repository takes', 'gl-triager', [{ binding: null, project: null, as: 'fallback', effect: 'automation', then: 'owner_login' }],
      `Roles without an account of their own on ${fx.GL_HOST} no longer use it: what they did then runs under this computer's own sign-in.`, 'deleted from this gateway.'],
  ])('%s: what stops is said per role', async (_who, ref, stops, sentence, where) => {
    gateway(fx.D1, { [`POST /accounts/${ref}/remove/preview`]: preview(ref, { stops }) })
    wrap(<AccountsPage />)
    const p = await manage(ref)
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    const b = await screen.findByTestId(`ee-account-remove-box-${ref}`)
    await waitFor(() => expect(b).toHaveTextContent(sentence))
    expect(b).not.toHaveTextContent('null')
    expect(b).toHaveTextContent(`and only that one. If it cannot show that the stored token is that one, it revokes nothing there and says so, with that token's ID. The account is ${where}`)
  })

  it('an account that is only forgotten says so: the button is "Remove", and the token stays valid on the code host', async () => {
    gateway(one('gl-crew-gamma', { created_by: 'person' }), { 'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', { on_forge: 'none', stops: [stop('northwind/mobile-api', 'crew Gamma', 'crew')] }) })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    const b = await screen.findByTestId('ee-account-remove-box-gl-crew-gamma')
    await waitFor(() => expect(b).toHaveTextContent(`Nothing is revoked on ${fx.GL_HOST}: the token is deleted from this gateway and stays valid there until you revoke it there.`))
    expect(within(b).getAllByRole('button').map((x) => x.textContent)).toEqual(['Cancel', 'Remove'])
  })

  it('a GitHub App is forgotten here; its installation stays on GitHub', async () => {
    gateway(fx.D1, { 'POST /accounts/gh-merger/remove/preview': preview('gh-merger', { on_forge: 'none', stops: [stop('northwind-labs/web-checkout', 'merger', 'merging')] }) })
    wrap(<AccountsPage />)
    const p = await manage('gh-merger')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    const b = await screen.findByTestId('ee-account-remove-box-gh-merger')
    await waitFor(() => expect(b).toHaveTextContent("The App's key is deleted from the vault. The App and its installation stay on GitHub: uninstall or delete it there."))
    expect(b).not.toHaveTextContent('revoked')
  })

  it('your own token in use: the gateway will refuse, so there is no red button, only what to do instead', async () => {
    gateway({ ...fx.D1, accounts: fx.D1.accounts.map((a) => (a.ref === 'gl-you' ? { ...a, actions: ['check', 'replace', 'remove'] } as Account : a)) }, {
      'POST /accounts/gl-you/remove/preview': preview('gl-you', { on_forge: 'none', refused: 'operator_in_use', stops: [stop('northwind/storefront', 'operator', 'own_actions'), stop('northwind/mobile-api', 'operator', 'own_actions')] }),
    })
    wrap(<AccountsPage />)
    const p = await manage('gl-you')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    const b = await screen.findByTestId('ee-account-remove-box-gl-you')
    await waitFor(() => expect(b).toHaveTextContent('Your own token is in use in northwind/storefront and northwind/mobile-api, so it is not removed. Replace it instead.'))
    expect(within(b).getAllByRole('button').map((x) => x.textContent)).toEqual(['Cancel'])
  })

  it.each([
    [new SetupApiError(502, 'forge_error', 'the code host did not answer', { revokedWord: 'no' }), 'The token was not revoked', 'Nothing was removed here either. the code host did not answer', 'Revoke and remove'],
    [new SetupApiError(502, 'forge_error', '', { revokedWord: 'no' }), 'The token was not revoked', 'Nothing was removed here either. Try again later.', 'Revoke and remove'],
    [new SetupApiError(502, 'forge_error', '', { revokedWord: 'unknown' }), 'It is not known whether the token was revoked', `${fx.GL_HOST} did not answer, or answered with an error, and nothing was removed here. Try again later: removing again is safe.`, 'Revoke and remove'],
    // Without the word: not known, never "not revoked".
    [new SetupApiError(502, 'forge_error', ''), 'It is not known whether the token was revoked', 'removing again is safe', 'Revoke and remove'],
    [new SetupApiError(409, 'account_host_unknown', ''), 'The account was not removed', 'Assign the account to a role first, or delete the token on the code host.', 'Revoke and remove'],
    [new SetupApiError(409, 'account_record_unreadable', ''), 'The account was not removed', 'Press Check now in the row, then remove again.', 'Revoke and remove'],
    [new SetupApiError(400, 'config_invalid', 'the setup needs a merger'), 'The account was not removed', 'the setup needs a merger', 'Revoke and remove'],
    [new SetupApiError(409, 'operator_in_use', '', { on_forge: 'revoked' }), 'Your own token is in use', `Its token is revoked on ${fx.GL_HOST} already. Replace it instead.`, null],
    [new SetupApiError(500, 'account_not_removed', '', { on_forge: 'revoked' }), 'The account could not be removed here', `Its token is revoked on ${fx.GL_HOST} already. Press Remove again to finish.`, 'Remove again'],
    // The gateway refused: pressing again could only be refused again.
    [new SetupApiError(409, 'operator_in_use', ''), 'Your own token is in use', 'Replace it instead.', null],
    [new SetupApiError(404, 'credential_not_found', ''), 'This account is no longer here', 'The list was read again.', 'Revoke and remove'],
  ])('a remove that did not happen says what is true now (%#)', async (error, title, fix, button) => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', {}), 'POST /accounts/gl-crew-gamma/remove': error })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    await userEvent.click(await screen.findByTestId('ee-account-remove-confirm-gl-crew-gamma'))
    const failed = await screen.findByTestId('ee-account-remove-failed-gl-crew-gamma')
    expect(failed).toHaveTextContent(title)
    expect(failed).toHaveTextContent(fix)
    if (button) expect(screen.getByTestId('ee-account-remove-confirm-gl-crew-gamma')).toHaveTextContent(button)
    else expect(screen.queryByTestId('ee-account-remove-confirm-gl-crew-gamma')).toBeNull()
    expect(screen.getByTestId('ee-accounts-removed')).toBeEmptyDOMElement()
    // The account is still listed: nothing here says it is gone.
    expect(row('gl-crew-gamma')).toBeInTheDocument()
  })

  it('a preview that cannot be read offers no removal', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/remove/preview': new SetupApiError(500, 'internal', 'boom') })
    wrap(<AccountsPage />)
    const p = await manage('gl-crew-gamma')
    await userEvent.click(within(p).getByRole('button', { name: 'Remove' }))
    const failed = await screen.findByTestId('ee-account-preview-failed-gl-crew-gamma')
    expect(failed).toHaveTextContent('What stops could not be read')
    expect(failed).toHaveTextContent('boom Nothing was removed.')
    expect(screen.queryByTestId('ee-account-remove-confirm-gl-crew-gamma')).toBeNull()
    // "Try again" asks again; the button comes with the answer.
    routes['POST /accounts/gl-crew-gamma/remove/preview'] = preview('gl-crew-gamma', {})
    await userEvent.click(within(failed).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByTestId('ee-account-remove-confirm-gl-crew-gamma')).toHaveTextContent('Revoke and remove')
    expect(screen.queryByTestId('ee-account-preview-failed-gl-crew-gamma')).toBeNull()
  })

  it('a refusal the page does not know offers no removal and says which', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', { refused: 'something_new' }) })
    wrap(<AccountsPage />)
    await userEvent.click(within(await manage('gl-crew-gamma')).getByRole('button', { name: 'Remove' }))
    const b = await screen.findByTestId('ee-account-remove-box-gl-crew-gamma')
    await waitFor(() => expect(b).toHaveTextContent('Issue Radar will not remove this account (something_new).'))
    expect(b).not.toHaveTextContent('Your own token')
    expect(within(b).getAllByRole('button').map((x) => x.textContent)).toEqual(['Cancel'])
  })

  it('a token the app made that was NOT revoked is named after the remove, by its ID', async () => {
    gateway(fx.D1, {
      'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', {}),
      'POST /accounts/gl-crew-gamma/remove': () => { routes['GET /accounts'] = without(fx.D1, 'gl-crew-gamma'); return { removed: true, on_forge: 'none', left_token_id: 7 } },
    })
    wrap(<AccountsPage />)
    await userEvent.click(within(await manage('gl-crew-gamma')).getByRole('button', { name: 'Remove' }))
    await userEvent.click(await screen.findByTestId('ee-account-remove-confirm-gl-crew-gamma'))
    const said = screen.getByTestId('ee-accounts-removed')
    await waitFor(() => expect(said).toHaveTextContent(`Removed ee-crew-gamma. This app could not show that the token with ID 7 is the one it made, so it revoked nothing on ${fx.GL_HOST}. If ${fx.GL_HOST} still lists it, revoke it there. Before you revoke it, check that the token with ID 7 has the name ee-crew-gamma and that nothing else uses it.`))
    expect(said).not.toHaveTextContent('is revoked')
  })

  it('after a remove: where the token that was left is, and other live tokens of the name', async () => {
    gateway(fx.D1, {
      'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', {}),
      'POST /accounts/gl-crew-gamma/remove': () => {
        routes['GET /accounts'] = without(fx.D1, 'gl-crew-gamma')
        return { removed: true, on_forge: 'none', left_token_id: 7, left_token_place: 'projects/12', strays: { checked: false }, message: 'This app could not show that the token with ID 7 is the one it made, so it revoked nothing on the code host. If GitLab still lists it (under projects/12), revoke it there.' }
      },
    })
    wrap(<AccountsPage />)
    await userEvent.click(within(await manage('gl-crew-gamma')).getByRole('button', { name: 'Remove' }))
    await userEvent.click(await screen.findByTestId('ee-account-remove-confirm-gl-crew-gamma'))
    const said = screen.getByTestId('ee-accounts-removed')
    // The gateway's own sentence about that token, as it is.
    await waitFor(() => expect(said).toHaveTextContent('This app could not show that the token with ID 7 is the one it made, so it revoked nothing on the code host. If GitLab still lists it (under projects/12), revoke it there.'))
    expect(said).not.toHaveTextContent('is revoked')
    expect(said).toHaveTextContent('Issue Radar could not look on GitLab for other tokens named ee-crew-gamma.')
  })

  it('after the merger is removed: merging is off in the repositories the preview named', async () => {
    gateway(fx.D1, {
      'POST /accounts/gl-merger/remove/preview': preview('gl-merger', { stops: [stop('northwind/storefront', 'merger', 'merging'), stop('northwind/mobile-api', 'merger', 'merging')] }),
      'POST /accounts/gl-merger/remove': () => { routes['GET /accounts'] = without(fx.D1, 'gl-merger'); return { removed: true, on_forge: 'revoked' } },
    })
    wrap(<AccountsPage />)
    await userEvent.click(within(await manage('gl-merger')).getByRole('button', { name: 'Remove' }))
    await userEvent.click(await screen.findByTestId('ee-account-remove-confirm-gl-merger'))
    await waitFor(() => expect(screen.getByTestId('ee-accounts-removed')).toHaveTextContent(`Removed ee-merger. Its token is revoked on ${fx.GL_HOST}. Merging is now off in northwind/storefront and northwind/mobile-api; it stays off until you switch it on again with a new merger account.`))
  })

  it('an answer that says "none" where the preview said "revoke" is what the page says afterwards', async () => {
    gateway(fx.D1, {
      'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', {}),
      'POST /accounts/gl-crew-gamma/remove': () => { routes['GET /accounts'] = without(fx.D1, 'gl-crew-gamma'); return { removed: true, on_forge: 'none' } },
    })
    wrap(<AccountsPage />)
    await userEvent.click(within(await manage('gl-crew-gamma')).getByRole('button', { name: 'Remove' }))
    await userEvent.click(await screen.findByTestId('ee-account-remove-confirm-gl-crew-gamma'))
    await waitFor(() => expect(screen.getByTestId('ee-accounts-removed')).toHaveTextContent(`Removed ee-crew-gamma. Nothing was revoked on ${fx.GL_HOST}.`))
  })

  it('the row cannot be closed while the remove runs, so its answer is not lost', async () => {
    let answer: (e: unknown) => void = () => {}
    gateway(fx.D1, {
      'POST /accounts/gl-crew-gamma/remove/preview': preview('gl-crew-gamma', {}),
      'POST /accounts/gl-crew-gamma/remove': () => new Promise((_, reject) => { answer = reject }),
    })
    wrap(<AccountsPage />)
    await userEvent.click(within(await manage('gl-crew-gamma')).getByRole('button', { name: 'Remove' }))
    await userEvent.click(await screen.findByTestId('ee-account-remove-confirm-gl-crew-gamma'))
    expect(screen.getByTestId('ee-account-manage-gl-crew-gamma')).toBeDisabled()
    expect(screen.getByTestId('ee-account-remove-confirm-gl-crew-gamma')).toBeDisabled()
    answer(new SetupApiError(500, 'account_not_removed', '', { on_forge: 'revoked' }))
    expect(await screen.findByTestId('ee-account-remove-failed-gl-crew-gamma')).toHaveTextContent(`Its token is revoked on ${fx.GL_HOST} already.`)
    expect(screen.getByTestId('ee-account-manage-gl-crew-gamma')).toBeEnabled()
  })
})

describe('accountsApi and the copy', () => {
  it('names the three routes, with an empty body for renew and the reference repeated for remove', async () => {
    gateway(fx.D1, { 'POST /accounts/gl-merger/renew': {}, 'POST /accounts/gl-merger/remove/preview': {}, 'POST /accounts/gl-merger/remove': {} })
    await accountsApi.renew('gl-merger')
    await accountsApi.removePreview('gl-merger')
    await accountsApi.remove('gl-merger')
    expect(call.mock.calls.map((c) => [c[0], c[1], c[2]])).toEqual([
      ['POST', '/accounts/gl-merger/renew', {}], ['POST', '/accounts/gl-merger/remove/preview', {}], ['POST', '/accounts/gl-merger/remove', { confirm: 'gl-merger' }],
    ])
  })

  it('refuses a reference that is not one before any request', async () => {
    await expect(accountsApi.remove('../roles')).rejects.toBeInstanceOf(SetupApiError)
    expect(call).not.toHaveBeenCalled()
  })

  it('an effect a newer gateway names still gets a sentence, and an unknown refusal the server\'s words', () => {
    expect(copy.removeStopsCopy('something_new' as never, ['a/b'])).toBe('What this account does stops in a/b.')
    expect(copy.removeFailureCopy({ code: 'x', message: 'server words' }, 'h').fix).toBe('server words')
    expect(copy.renewFailureCopy({ code: 'x', message: '' }, 'h').fix).toBe('Try again.')
    // A word about the code host that this page does not know: nothing is claimed, never "is revoked".
    expect(copy.removedCopy({ on_forge: 'something_new' }, { name: 'x', kind: 'project-token', host: 'h' })).toBe('Removed x. What happened to it on h is not known here.')
    expect(copy.removedCopy({ on_forge: 'something_new' }, { name: 'x', kind: 'github-app', host: 'github.com' })).toBe('Removed x. What happened to it on GitHub is not known here.')
    // Never "is revoked" and "revoked nothing" in one line.
    expect(copy.removedCopy({ on_forge: 'revoked', left_token_id: 7 }, { name: 'x', kind: 'project-token', host: 'h' })).toBe('Removed x. Its token is revoked on h.')
    // Without the gateway's sentence: the ID and the place; then what to check before revoking it by hand.
    expect(copy.removedCopy({ on_forge: 'none', left_token_id: 7, left_token_place: 'groups/7' }, { name: 'x', kind: 'project-token', host: 'h' })).toBe('Removed x. This app could not show that the token with ID 7 is the one it made, so it revoked nothing on h. If h still lists it (under groups/7), revoke it there. Before you revoke it, check that the token with ID 7 has the name x and that nothing else uses it.')
    // A crew's account, or one whose work something takes over: no word about merging.
    expect(copy.removedCopy({ on_forge: 'revoked', merging_off: [] }, { name: 'x', kind: 'project-token', host: 'h' })).toBe('Removed x. Its token is revoked on h.')
    expect(copy.removeForgeCopy('something_new', { kind: 'project-token', storage: 'file', host: 'h' })).toBe('The account is deleted from this gateway. What happens to its token on h is not known here.')
    expect(copy.removeForgeCopy('revoke', { kind: 'project-token', storage: 'file', host: 'h', name: 'ee-x', scoped_to: 'northwind/api' })).toContain('revokes the access token ee-x that Issue Radar made in northwind/api, and only that one.')
    // No list of other tokens, or an empty one: nothing is said.
    expect(copy.straysCopy(undefined, 'x')).toBe('')
    expect(copy.straysCopy({ checked: true, found: [] }, 'x')).toBe('')
    expect(copy.straysCopy({ checked: true, found: [3] }, 'x')).toBe('GitLab also lists 1 other live token named x that this app does not hold (ID 3). It may belong to another Kiro Crew or to a person; if one is left over from a failed attempt, revoke it on GitLab yourself.')
    // A renewal without its date says no date.
    expect(copy.renewedCopy({ login: 'bot', old_revoked: true, recorded: true }, 'h')).toBe('Renewed. It signs in as bot now.')
    // A GitHub host of its own is not called GitLab.
    expect(copy.ACCOUNT_ACTIONS.role({ kind: 'pat', role: 'operator', host: 'github.example.com', storage: 'file', created_by: 'person', scopes: ['repo'] }, 'github')).toBe('Role on GitHub: scope repo')
    expect(copy.ACCOUNT_ACTIONS.role({ kind: 'pat', role: 'operator', host: 'code.example.com', storage: 'file', created_by: 'person' })).toBe('Role on code.example.com: not known until it is checked')
  })
})

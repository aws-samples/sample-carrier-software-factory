/**
 * Issue Radar EE (#496): "Merging and triage", one block per repository
 * (`ee/MergeTriageBlock.tsx`), on answers of `GET /bindings/{id}/roles`.
 */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { RoleRow } from '../apps/issue-radar-ee/ee/repoSetupApi'
import * as fx from './eeown-repoSetupFixtures'

const call = vi.fn()
const setup = { credentials: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  eeSetupApi: setup, setupCall: call,
}))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const MergeTriageBlock = (await import('../apps/issue-radar-ee/ee/MergeTriageBlock')).default

const BID = 'stand-calc'
const TOKEN = 'glpat-SECRETVALUE1234567890'
const row = (role: RoleRow['role'], more: Partial<RoleRow> = {}): RoleRow => ({
  role, ref: `stand-${role}`, holding: 'token', automation: false, held: true,
  account: { name: `EE ${role}`, login: `ee-${role}`, expires_at: '2027-01-01' },
  shared_with: [], readable: true, switch: true, on: true, why_off: null, ...more,
})

let routes: Record<string, unknown>
function gateway(rows: RoleRow[]) {
  routes = { [`GET /bindings/${BID}/roles`]: { id: BID, project: 'ee-probe/calc', rows } }
  call.mockImplementation(async (method: string, path: string, body?: unknown) => {
    let hit = routes[`${method} ${path}`]
    if (typeof hit === 'function') hit = await (hit as (b: unknown) => unknown)(body)
    if (hit === undefined) throw new SetupApiError(404, '', '')
    return hit
  })
}
const calls = (method: string, path: string) => call.mock.calls.filter((c) => c[0] === method && c[1] === path)

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}
const show = () => wrap(<MergeTriageBlock binding={BID} project="ee-probe/calc" forgeKind="gitlab" host="gl.test" />)
const rowOf = (role: string) => screen.findByTestId(`ee-merge-triage-${role}-row`)

beforeEach(() => {
  call.mockReset()
  setup.credentials.mockReset()
})

describe('MergeTriageBlock', () => {
  it('shows both rows: the account, a masked token, and the switch', async () => {
    gateway([row('merger'), row('triager')])
    show()
    expect(await screen.findByText('Merging and triage')).toBeInTheDocument()
    const merger = await rowOf('merger')
    expect(within(merger).getByTestId('ee-merge-triage-merger-account')).toHaveTextContent('EE merger (ee-merger) · token expires 2027-01-01')
    const field = within(merger).getByTestId('ee-merge-triage-merger-token')
    expect(field).toHaveAttribute('type', 'password')
    expect(field).not.toHaveValue(TOKEN)
    expect(within(merger).getByTestId('ee-merge-triage-merger-switch')).toBeChecked()
    expect(within(await rowOf('triager')).getByText('Triages here')).toBeInTheDocument()
    expect(calls('POST', `/bindings/${BID}/roles/merger/token/read`)).toHaveLength(0) // nothing read until asked
  })

  it('reads the token only on the eye or "Copy", once per click, and hides it again', async () => {
    gateway([row('merger'), row('triager')])
    routes[`POST /bindings/${BID}/roles/triager/token/read`] = { value: TOKEN }
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    show()
    const triager = await rowOf('triager')
    await userEvent.click(within(triager).getByTestId('ee-merge-triage-triager-eye'))
    const field = within(triager).getByTestId('ee-merge-triage-triager-token')
    await waitFor(() => expect(field).toHaveValue(TOKEN))
    expect(field).toHaveAttribute('type', 'text')
    await userEvent.click(within(triager).getByTestId('ee-merge-triage-triager-eye'))
    await waitFor(() => expect(field).toHaveAttribute('type', 'password'))
    expect(field).not.toHaveValue(TOKEN)
    await userEvent.click(within(triager).getByTestId('ee-merge-triage-triager-copy'))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(TOKEN))
    expect(field).not.toHaveValue(TOKEN) // copied, not shown
    expect(calls('POST', `/bindings/${BID}/roles/triager/token/read`)).toHaveLength(2)
  })

  it('on an added gateway: the row has no account, and "Save" checks a pasted one', async () => {
    const away = row('merger', { holding: 'none', held: false, account: undefined, readable: false, on: false,
      why_off: 'this gateway holds no token for it; paste one here' })
    gateway([away, row('triager')])
    routes[`PUT /bindings/${BID}/roles/merger/token`] = { id: BID, project: 'ee-probe/calc', rows: [] }
    show()
    const merger = await rowOf('merger')
    expect(within(merger).getByTestId('ee-merge-triage-merger-account')).not.toHaveTextContent('Not on this gateway')
    expect(within(merger).queryByTestId('ee-merge-triage-merger-eye')).toBeNull()
    expect(within(merger).getByTestId('ee-merge-triage-merger-switch')).toBeDisabled()
    expect(within(merger).getByTestId('ee-merge-triage-merger-why-off')).toHaveTextContent('paste one here')
    const paste = within(merger).getByTestId('ee-merge-triage-merger-paste')
    await userEvent.type(paste, TOKEN)
    await userEvent.click(within(merger).getByTestId('ee-merge-triage-merger-save'))
    await waitFor(() => expect(calls('PUT', `/bindings/${BID}/roles/merger/token`)).toEqual([
      ['PUT', `/bindings/${BID}/roles/merger/token`, { value: TOKEN }]]))
    await waitFor(() => expect(within(merger).getByTestId('ee-merge-triage-merger-paste')).toHaveValue('')) // the field kept nothing
  })

  it('names the other repositories of a shared token, and "Replace" asks once, naming them', async () => {
    gateway([row('merger'), row('triager', { shared_with: ['ee-probe/web', 'ee-probe/docs'], replaces_shared: true })])
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    show()
    const triager = await rowOf('triager')
    expect(within(triager).getByTestId('ee-merge-triage-triager-shared')).toHaveTextContent('Shared with ee-probe/web, ee-probe/docs')
    await userEvent.click(within(triager).getByTestId('ee-merge-triage-triager-replace'))
    await userEvent.type(within(triager).getByTestId('ee-merge-triage-triager-paste'), TOKEN)
    await userEvent.click(within(triager).getByTestId('ee-merge-triage-triager-save'))
    expect(confirm).toHaveBeenCalledWith('This triager token is also used by ee-probe/web, ee-probe/docs. Replace it for all of them?')
    expect(calls('PUT', `/bindings/${BID}/roles/triager/token`)).toHaveLength(0) // not confirmed: nothing sent
    routes[`PUT /bindings/${BID}/roles/triager/token`] = { id: BID, project: 'ee-probe/calc', rows: [] }
    confirm.mockReturnValue(true)
    await userEvent.click(within(triager).getByTestId('ee-merge-triage-triager-save'))
    await waitFor(() => expect(calls('PUT', `/bindings/${BID}/roles/triager/token`)).toEqual([
      ['PUT', `/bindings/${BID}/roles/triager/token`, { value: TOKEN }]]))
    confirm.mockRestore()
  })

  it('shows a GitHub App by its name and id, with "Replace key" and no eye or "Copy"', async () => {
    gateway([row('merger', { holding: 'github-app', readable: false, app: { id: 4242, name: 'Acme merger' } }), row('triager')])
    show()
    const merger = await rowOf('merger')
    expect(within(merger).getByTestId('ee-merge-triage-merger-app')).toHaveTextContent('GitHub App Acme merger (App ID 4242)')
    expect(within(merger).getByTestId('ee-merge-triage-merger-replace-key')).toBeInTheDocument()
    expect(within(merger).queryByTestId('ee-merge-triage-merger-eye')).toBeNull()
    expect(within(merger).queryByTestId('ee-merge-triage-merger-copy')).toBeNull()
  })

  it("switches the repository's own merger and triager", async () => {
    gateway([row('merger'), row('triager')])
    routes[`PUT /bindings/${BID}/merger`] = { id: BID, enabled: false }
    routes[`PUT /bindings/${BID}/triager`] = { id: BID, enabled: false }
    show()
    await userEvent.click(within(await rowOf('merger')).getByTestId('ee-merge-triage-merger-switch'))
    await userEvent.click(within(await rowOf('triager')).getByTestId('ee-merge-triage-triager-switch'))
    await waitFor(() => expect(calls('PUT', `/bindings/${BID}/merger`)).toEqual([['PUT', `/bindings/${BID}/merger`, { enabled: false }]]))
    await waitFor(() => expect(calls('PUT', `/bindings/${BID}/triager`)).toEqual([['PUT', `/bindings/${BID}/triager`, { enabled: false }]]))
  })

  it("shows the repository's own switch, and why the role does not run", async () => {
    gateway([row('merger', { on: false, why_off: 'name who approves merges first' }), row('triager')])
    routes[`PUT /bindings/${BID}/merger`] = { id: BID, enabled: false }
    show()
    const merger = await rowOf('merger')
    const box = within(merger).getByTestId('ee-merge-triage-merger-switch')
    expect(box).toBeChecked() // the repository's switch is on
    expect(within(merger).getByTestId('ee-merge-triage-merger-why-off')).toHaveTextContent('name who approves merges first')
    await userEvent.click(box)
    await waitFor(() => expect(calls('PUT', `/bindings/${BID}/merger`)).toEqual([['PUT', `/bindings/${BID}/merger`, { enabled: false }]]))
  })

  it('#517: shows the app account as a third row, without a switch', async () => {
    gateway([row('merger'), row('triager'), row('automation', { switch: null, can_rotate: true })])
    show()
    const auto = await rowOf('automation')
    expect(within(auto).getByText('App account (automation)')).toBeInTheDocument()
    expect(within(auto).getByTestId('ee-merge-triage-automation-account')).toHaveTextContent('EE automation (ee-automation)')
    expect(within(auto).queryByTestId('ee-merge-triage-automation-switch')).toBeNull()
    expect(within(auto).getByTestId('ee-merge-triage-automation-token')).toHaveAttribute('type', 'password')
  })

  it('#517: "Create" in a row without an account here makes one and reads the rows again', async () => {
    const none = row('automation', { ref: null, holding: 'none', held: true, account: undefined, readable: false, switch: null,
      on: false, can_create: true, why_off: "this gateway has no app account for this repository" })
    const away = row('merger', { holding: 'none', held: false, account: undefined, readable: false, on: false,
      switch: false, can_create: true })
    gateway([away, row('triager'), none])
    routes[`POST /bindings/${BID}/roles/automation/create`] = { id: BID, project: 'ee-probe/calc', rows: [] }
    routes[`POST /bindings/${BID}/roles/merger/create`] = { id: BID, project: 'ee-probe/calc', rows: [] }
    show()
    const auto = await rowOf('automation')
    expect(within(auto).getByTestId('ee-merge-triage-automation-paste')).toBeInTheDocument() // paste stays possible
    // Each "Create" says to a screen reader which account it makes.
    expect(within(auto).getByRole('button', { name: 'Create an app account for this repository' })).toBeInTheDocument()
    expect(within(await rowOf('merger')).getByRole('button', { name: 'Create a merger account for this repository' })).toBeInTheDocument()
    await userEvent.click(within(auto).getByTestId('ee-merge-triage-automation-create'))
    await waitFor(() => expect(calls('POST', `/bindings/${BID}/roles/automation/create`)).toEqual([
      ['POST', `/bindings/${BID}/roles/automation/create`, {}]]))
    await userEvent.click(within(await rowOf('merger')).getByTestId('ee-merge-triage-merger-create'))
    await waitFor(() => expect(calls('POST', `/bindings/${BID}/roles/merger/create`)).toHaveLength(1))
    await waitFor(() => expect(calls('GET', `/bindings/${BID}/roles`).length).toBeGreaterThanOrEqual(2))
  })

  it('#517: "Rotate" asks once in a dialog, and only a yes rotates', async () => {
    gateway([row('merger', { can_rotate: true }), row('triager')])
    routes[`POST /bindings/${BID}/roles/merger/rotate`] = { id: BID, project: 'ee-probe/calc', rows: [] }
    show()
    const merger = await rowOf('merger')
    expect(within(await rowOf('triager')).queryByTestId('ee-merge-triage-triager-rotate')).toBeNull()
    // Told apart from Replace, by name.
    expect(within(merger).getByRole('button', { name: "Rotate the merger's token: a new token for the same account, and the old one stops working" })).toBeInTheDocument()
    await userEvent.click(within(merger).getByTestId('ee-merge-triage-merger-rotate'))
    const ask = await screen.findByRole('dialog')
    expect(ask).toHaveTextContent("Rotate the merger's token?")
    expect(ask).toHaveTextContent('A copy of this token on another gateway stops working: paste the new one there.')
    await userEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
    expect(calls('POST', `/bindings/${BID}/roles/merger/rotate`)).toHaveLength(0)
    await userEvent.click(within(merger).getByTestId('ee-merge-triage-merger-rotate'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Rotate' }))
    await waitFor(() => expect(calls('POST', `/bindings/${BID}/roles/merger/rotate`)).toEqual([
      ['POST', `/bindings/${BID}/roles/merger/rotate`, {}]]))
    // Said under the row, as the expiry date may read the same as before.
    expect(await within(merger).findByTestId('ee-merge-triage-merger-rotated'))
      .toHaveTextContent('Rotated: the new token is behind the eye and Copy.')
  })

  it('#517: turning the merger or the triager on asks once that no other gateway does it', async () => {
    gateway([row('merger', { switch: false, on: false }), row('triager', { switch: false, on: false })])
    routes[`PUT /bindings/${BID}/merger`] = { id: BID, enabled: true }
    routes[`PUT /bindings/${BID}/triager`] = { id: BID, enabled: true }
    show()
    expect(within(await rowOf('merger')).getByTestId('ee-merge-triage-merger-switched-off'))
      .toHaveTextContent('Off for this repository on this gateway: it merges nothing here until you turn it on.')
    await userEvent.click(within(await rowOf('merger')).getByTestId('ee-merge-triage-merger-switch'))
    const ask = await screen.findByRole('dialog')
    expect(ask).toHaveTextContent('Only one gateway may merge ee-probe/calc. On the gateway that does it today, switch it off or remove the repository first.')
    await userEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
    expect(calls('PUT', `/bindings/${BID}/merger`)).toHaveLength(0)
    await userEvent.click(within(await rowOf('triager')).getByTestId('ee-merge-triage-triager-switch'))
    const ask2 = await screen.findByRole('dialog')
    expect(ask2).toHaveTextContent('Only one gateway may triage ee-probe/calc.')
    await userEvent.click(within(ask2).getByRole('button', { name: 'Triage here' }))
    await waitFor(() => expect(calls('PUT', `/bindings/${BID}/triager`)).toEqual([['PUT', `/bindings/${BID}/triager`, { enabled: true }]]))
  })

  it('#517: the link to the app account brings its row into view', async () => {
    gateway([row('merger'), row('triager'), row('automation', { switch: null })])
    const seen: string[] = []
    const scroll = vi.fn(function (this: HTMLElement) { seen.push(this.dataset.testid ?? '') })
    Element.prototype.scrollIntoView = scroll
    wrap(<MergeTriageBlock binding={BID} project="ee-probe/calc" forgeKind="gitlab" host="gl.test" showAppAccount />)
    await rowOf('automation')
    await waitFor(() => expect(seen).toEqual(['ee-merge-triage-automation-row']))
  })

  it('#708: Merges here where the factory is shows its plan first, and turns merging on after the yes', async () => {
    gateway([row('merger', { switch: false, on: false }), row('triager')])
    let step = 'builtin'
    routes[`PUT /bindings/${BID}/merger`] = () => (step === 'factory' ? { id: BID, enabled: true }
      : { id: BID, enabled: false, needs_yes: 'factory_merger' })
    routes[`POST /bindings/${BID}/factory-merger`] = (body: { apply?: boolean }) => {
      if (!body.apply) return fx.FACTORY_PLAN
      step = 'factory'
      return { ...fx.FACTORY_PLAN, applied: true }
    }
    show()
    await userEvent.click(within(await rowOf('merger')).getByTestId('ee-merge-triage-merger-switch'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Merge here' }))
    // nothing switched: the plan is read at once and shown under the row
    const plan = await within(await rowOf('merger')).findByTestId('ee-factory-merger-plan')
    expect(calls('POST', `/bindings/${BID}/factory-merger`).map((c) => c[2])).toEqual([{}])
    expect(within(plan).getByText('People whose approval counts, by factory.yml as a step last read it: maria.keller, tom.reyes.')).toBeInTheDocument()
    expect(calls('PUT', `/bindings/${BID}/merger`).map((c) => c[2])).toEqual([{ enabled: true }])
    // "Change it": the factory's merger is put in place, then merging is turned on
    await userEvent.click(within(plan).getByTestId('ee-factory-merger-apply'))
    await waitFor(() => expect(calls('PUT', `/bindings/${BID}/merger`).map((c) => c[2])).toEqual([{ enabled: true }, { enabled: true }]))
    expect(calls('POST', `/bindings/${BID}/factory-merger`).map((c) => c[2])).toEqual([{}, { apply: true, expected: fx.FACTORY_PLAN.digest }])
    await waitFor(() => expect(screen.queryByTestId('ee-merge-triage-merger-needs-yes')).toBeNull())
  })

  it('#708: Merges here asked for a yes can be closed, and nothing is turned on', async () => {
    gateway([row('merger', { switch: false, on: false }), row('triager')])
    routes[`PUT /bindings/${BID}/merger`] = { id: BID, enabled: false, needs_yes: 'factory_merger' }
    routes[`POST /bindings/${BID}/factory-merger`] = fx.FACTORY_PLAN
    show()
    await userEvent.click(within(await rowOf('merger')).getByTestId('ee-merge-triage-merger-switch'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Merge here' }))
    const plan = await within(await rowOf('merger')).findByTestId('ee-factory-merger-plan')
    await userEvent.click(within(plan).getByTestId('ee-factory-merger-cancel'))
    await waitFor(() => expect(screen.queryByTestId('ee-merge-triage-merger-needs-yes')).toBeNull())
    expect(calls('PUT', `/bindings/${BID}/merger`)).toHaveLength(1)
    expect(calls('POST', `/bindings/${BID}/factory-merger`).map((c) => c[2])).toEqual([{}])
  })

  it('#708: Triages here says the triage crew it made, or why it made none', async () => {
    gateway([row('merger'), row('triager', { switch: false, on: false })])
    routes[`PUT /bindings/${BID}/triager`] = { id: BID, enabled: true, triage_crew: { made: 'Triage', note: null } }
    show()
    await userEvent.click(within(await rowOf('triager')).getByTestId('ee-merge-triage-triager-switch'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Triage here' }))
    expect(await within(await rowOf('triager')).findByTestId('ee-merge-triage-triager-triage-crew'))
      .toHaveTextContent('Done: the crew Triage was made. It gives new issues their tier here.')
    routes[`PUT /bindings/${BID}/triager`] = { id: BID, enabled: true, triage_crew: { made: null, note: 'no_triage_prompt' } }
    await userEvent.click(within(await rowOf('triager')).getByTestId('ee-merge-triage-triager-switch'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Triage here' }))
    expect(await within(await rowOf('triager')).findByText(
      "Triage is on, but no crew triages yet: no triage crew was made, because the factory's triage prompt is not on the default branch. Upgrade the factory in this repository, which puts the prompt there, then turn Triages here off and on again.")).toBeInTheDocument()
    // a repository without the factory, or with a triager crew already: nothing to say
    routes[`PUT /bindings/${BID}/triager`] = { id: BID, enabled: true, triage_crew: { made: null, note: 'triager_exists' } }
    await userEvent.click(within(await rowOf('triager')).getByTestId('ee-merge-triage-triager-switch'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Triage here' }))
    await waitFor(() => expect(screen.queryByTestId('ee-merge-triage-triager-triage-crew')).toBeNull())
  })

  it('says nothing on a gateway without the route', async () => {
    gateway([])
    delete routes[`GET /bindings/${BID}/roles`]
    show()
    await waitFor(() => expect(calls('GET', `/bindings/${BID}/roles`)).toHaveLength(1))
    await waitFor(() => expect(screen.queryByTestId('ee-merge-triage')).toBeNull())
  })
})

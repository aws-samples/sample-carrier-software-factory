/**
 * Screenshot harness for the repository-setup views (mockup views 2, 8-12) and
 * the views of the accounts mockup: "create the accounts for me" (a1 = 01, a2 = 02,
 * b1 = 03, b2 = 04, b3 = 05, e1 = 13, e2 = 14) and the Accounts page (acc9 = 09,
 * acc10 = 10; d5, d5c, d7, d7b, d8h = the design card on the issue page; d9, d10, d10x, d10o, d10m = a handed-over
 * design's steps and its last merge request; accx = rows the mockup does not draw: a rejected fallback account, an
 * account that is not assigned, one whose code host is no longer set up), and for the
 * Overview of the issue screens (their mockup's views 1, 12, 13, here `i1`, `i12`,
 * `i13`, on the fixtures of `tests-ee/needsYouFixtures.ts`).
 * The merge request page and the issue page of the same mockup (views 2, 3, 4)
 * are `i2`, `i3`, `i4`. `k1` and `k2` are two places that read the fork's own
 * English (ee/forkEnglish.ts): a title change in an issue's timeline and the
 * account block of the General settings; `&fork=off` shows them without it.
 *
 * Mounts the fork's real page (`EeShell`) in the dashboard's dev server, on the
 * fixtures of `tests-ee/repoSetupFixtures.ts`, `tests-ee/accountsFixtures.ts` and
 * `tests-ee/accountsListFixtures.ts`:
 * every request to the app's routes is answered here, so no gateway and no code
 * host are involved. `ui/shots/README.md` says how to run it.
 *
 *   /ee-shots.html?view=9&theme=dark
 *
 * With `&bundle=1` the page is not the fork's source but the BUILT bundle, mounted as
 * the host mounts an app: the default export of `/ee-bundle/index.mjs` (the `ui/dist`
 * of a release build, copied to `public/ee-bundle/`), with the host's shared modules
 * (the dev server's own import map serves them) and inside the app-sdk provider. A bundle that carries its own copy of the host's
 * router or store fails here as it does on a gateway; the source does not.
 *
 * Views `48-github` and `48-gitlab` mount the setup page itself with one code host
 * of that kind and no account yet, so each role's card can show its how-to: the
 * permission lines built from the one table (#48).
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ComponentType } from 'react'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'

import './index.css'
// What the host registers for app bundles (`window.__kirocrew_modules`), and its provider for an app.
import './app-sdk/shared-modules'
import { AppApiProvider } from './app-sdk'
import EeShell from './apps/issue-radar-ee/ee/EeShell'
import { layForkEnglishUnderHost } from './apps/issue-radar-ee/ee/forkEnglish'
import SetupPage from './apps/issue-radar-ee/ee/SetupPage'
import type { RepoState } from './apps/issue-radar-ee/ee/repoSetupApi'
import { initI18n } from './i18n'
import { store } from './store'
import type { AccountsList } from './apps/issue-radar-ee/ee/accountsApi'
import * as ax from './test/eeown-accountsFixtures'
import * as gx from './test/eeown-githubPassFixtures'
import * as acc from './test/eeown-accountsListFixtures'
import type { Design } from './apps/issue-radar-ee/ee/designApi'
import * as dx from './test/eeown-designFixtures'
import * as nfx from './test/eeown-needsYouFixtures'
import * as rnx from './test/eeown-releaseNoticeFixtures'
import { MOCKUP_COVERAGE } from './test/eeown-freeHandsFixtures'
import * as route from './test/eeown-needsYouRouteFixtures'
import * as rx from './test/eeown-routeFixtures'
import { setPlaceParts } from './apps/issue-radar-ee/ee/placeStore'
import * as fx from './test/eeown-repoSetupFixtures'
import { ACTIVITY } from './test/eeown-activityFixtures'
import { ITEM_ACTIVITY } from './test/eeown-itemActivityFixtures'
import { NEEDS_YOU_ROLE_IDLE } from './test/eeown-roleIdleFixtures'

const q = new URLSearchParams(location.search)
const view = q.get('view') ?? '2'
// #586: the desktop app's preload says so on `window.kirocrew`.
if (view === '586-desktop') (window as unknown as { kirocrew?: unknown }).kirocrew = { isElectron: true, platform: 'darwin' }
document.documentElement.dataset.theme = q.get('theme') === 'dark' ? 'kiro-dark' : 'kiro-light'

const today = (h: number, m: number) => { const d = new Date(); d.setHours(h, m, 0, 0); return d.toISOString() }
const b = fx.binding
const STOREFRONT = b('northwind-storefront', 'northwind/storefront', { humans: ['maria.keller', 'tom.reyes'], crews: { c_alpha: 'gl-crew-alpha' } })
const MOBILE_DONE = b('northwind-mobile-api', 'northwind/mobile-api', { humans: ['maria.keller', 'tom.reyes'], crews: { c_gamma: 'gl-crew-gamma' } })
const MOBILE_9: RepoState = { ...fx.VIEW9 }
/** #570: the GitHub repository of view c4 with its access check run (*state*: done or bad). */
const GH_CHECKED = (state: 'done' | 'bad', detail: string): RepoState => ({
  ...gx.STATE_DONE, left: state === 'bad' ? 3 : 2,
  items: gx.STATE_DONE.items.map((i) => (i.key === 'access_check' ? { key: 'access_check', state, detail, ...(state === 'bad' ? { code: 'app_no_workflows' } : {}) } : i)),
})
const GH_570_LINK = 'https://github.com/organizations/northwind-labs/settings/apps/northwind-ee-crew-epsilon/permissions'
/** View u37 (#37): issue #142 with what GitLab writes for two attachments, a picture and a log file. */
const ISSUE_142_ATTACHED = {
  ...dx.ISSUE_142,
  detail: {
    ...dx.ISSUE_142.detail,
    body: 'The cart drops items when the phone goes offline.\n\n![cart after going offline](/uploads/3296e5a71309ba07e30ae5431cfd3109/cart-offline.png)\n\nThe sync log: [sync.log](/uploads/8883c3590507355deecc141835c7d1ac/sync.log)',
  },
}

/** View u659 (#659): merge request !58 with the same two attachments in its description. */
const PULL_58_ATTACHED = { ...nfx.PULL_58, detail: { ...nfx.PULL_58.detail, body: ISSUE_142_ATTACHED.detail.body } }

type AccountBody = { binding: string; role?: string; crew?: string }
/** An answer of `POST /accounts/create`: the account, a refusal, or `'never'` for a request still running. */
type CreateAnswer = unknown | { status: number; error: string; message: string } | 'never'
interface View {
  /** What `GET /accounts/github/pass` answers (the GitHub views c1 to c4); without it the route is missing. */
  pass?: unknown
  states: RepoState[]; open: RepoState; forge?: typeof fx.FORGE; bindings: unknown[]; crews?: { id: string; name: string }[]; verify?: unknown; tokens?: unknown[]
  /** What `POST /accounts/plan` answers; without it the route is missing, as on an older gateway. */
  plan?: (body: AccountBody) => unknown
  create?: (body: AccountBody) => CreateAnswer
  /** The Accounts page instead of the repository's settings page. */
  accounts?: AccountsList
  /** The page of issue #142 with this design (null: none yet) instead of a settings page. */
  design?: Design | null
  /** #79: the page opens on the Overview with this link to the accounts in the address (`ee/setupLink.ts`). */
  link?: string
}
// The Accounts views: three repositories on two code hosts in the rail.
const CHECKOUT: RepoState = { ...fx.STOREFRONT_WORKING, host: 'github.com', owner: 'northwind-labs', repo: 'web-checkout', binding: 'northwind-labs-web-checkout' }
const broken = (s: RepoState): RepoState => ({ ...s, status: 'problem' })
const NOW = new Date().toISOString()
const FIRST = { ...fx.VIEW2, connected_at: NOW }
const ONLY_STOREFRONT = [b('northwind-storefront', 'northwind/storefront')]
const SECOND = [STOREFRONT, b('northwind-mobile-api', 'northwind/mobile-api')]
const ROLES = ['automation', 'triager', 'merger']
/** The role accounts the harness "created" so far: the plan answers them as existing. */
const existing = new Set<string>()
const make = (body: AccountBody, hold?: string, fail?: string): CreateAnswer => {
  if (body.role === hold) return 'never'
  if (body.role === fail) return ax.MERGER_TIMEOUT
  existing.add(body.role ?? '')
  return ax.created(ax.ROLE_ACCOUNTS.find((a) => a.role === body.role)!)
}
/** #496: the rows of "Merging and triage" (`GET /bindings/{id}/roles`) per view; `mt-added` turns held once a token is saved. */
const roleRow = (role: 'merger' | 'triager' | 'automation', more: Record<string, unknown> = {}) => ({
  role, ref: `gl-${role}`, holding: 'token', automation: false, held: true,
  account: { name: role === 'merger' ? 'Northwind merger' : role === 'triager' ? 'Northwind triager' : 'Northwind automation', login: `project_11_bot_${role}`, expires_at: '2027-02-14', state: 'working' },
  shared_with: role === 'triager' ? ['northwind/mobile-api'] : [], readable: true, switch: true, on: true, why_off: null, ...more,
})
const AWAY = { holding: 'none', held: false, account: undefined, readable: false, on: false, shared_with: [],
  why_off: 'this gateway holds no account of its own for it; create one or paste one here' }
let mtSaved = false
/** #708: the yes to the factory's merger was given (`mt-708`), and triage was turned on. */
let mt708Yes = false
let mt708Triage = false
/** #517: the roles "Create" made in `mt-517` (an added gateway), in the order of the clicks. */
const mtMade = new Set<string>()
const NO_AUTO = { ref: null, holding: 'none', account: undefined, readable: false, switch: null, on: false, shared_with: [], can_create: true,
  why_off: "this gateway has no app account for this repository: Factory Costs and the app's background reads do not work; create one or paste one" }
const MADE_HERE = (role: 'merger' | 'triager' | 'automation') => ({
  ref: `${role}-northwind-storefront`, can_rotate: true, shared_with: [],
  account: { name: `ee-${role}`, login: `project_11_bot_${role}_2`, expires_at: '2027-11-29', state: 'working' },
  ...(role === 'automation' ? { switch: null } : { switch: false, on: false, why_off: null }),
})
const MT_ROWS: Record<string, () => unknown[]> = {
  // #517: an added gateway: no merger, no triager and no app account here, then "Create" in all three rows.
  'mt-517': () => [
    mtMade.has('merger') ? roleRow('merger', MADE_HERE('merger')) : roleRow('merger', { ...AWAY, switch: false, can_create: true }),
    mtMade.has('triager') ? roleRow('triager', MADE_HERE('triager')) : roleRow('triager', { ...AWAY, switch: false, can_create: true }),
    mtMade.has('automation') ? roleRow('automation', MADE_HERE('automation')) : roleRow('automation', NO_AUTO)],
  'mt-both': () => [roleRow('merger'), roleRow('triager')],
  // #687: the New Crew dialog of view 8 with "Merges here" off (before go-live) and on.
  c687off: () => [roleRow('merger', { switch: false, on: false, why_off: 'turned off for this repository' }), roleRow('triager')],
  c687on: () => [roleRow('merger'), roleRow('triager')],
  // #708: both switches off, the factory in the repository: Merges here asks the yes to the factory's merger first.
  'mt-708': () => [roleRow('merger', { switch: mt708Yes, on: mt708Yes }), roleRow('triager', { switch: mt708Triage, on: mt708Triage })],
  // #708: the plan is being read (it never answers here), and Triages here could make no crew.
  'mt-708n': () => [roleRow('merger', { switch: false, on: false }), roleRow('triager', { switch: mt708Triage, on: mt708Triage })],
  'mt-added': () => (mtSaved
    ? [roleRow('merger', { ref: 'merger-northwind-storefront', switch: false, on: false, why_off: 'turned off for this repository' }),
      roleRow('triager', AWAY)]
    : [roleRow('merger', AWAY), roleRow('triager', AWAY)]),
}
/** #579: the mobile-api repository whose copy of the factory is v0.2.8 on a gateway that runs v0.3.0. */
const COPY_579 = { ...fx.WITH_FACTORY, copy: { copy: 'v0.2.8', gateway: 'v0.3.0', phrase: 'finish the upgrade on northwind/mobile-api', message: 'finish the upgrade on northwind/mobile-api' } }
const COPY_579_NO_TAG = { ...COPY_579, copy: { ...COPY_579.copy, copy: null } }
/** #708: the factory is in the repository and this gateway does not merge it (Merges here off). */
const NOT_MERGED_HERE: RepoState = {
  ...fx.WITH_FACTORY, status: 'unfinished', left: 1,
  items: fx.WITH_FACTORY.items.map((i) => (i.key === 'merging' ? { key: 'merging', state: 'todo', code: 'merging_off', detail: 'Off. Approved merge requests stay open.' }
    : i.key === 'factory' ? { key: 'factory', state: 'done', detail: "Installed, as a step last read the default branch. This gateway does not merge it; turning on Merges here (Merging and triage) puts the factory's merger in place." } : i)),
  factory: { ...fx.WITH_FACTORY.factory!, merger_step: 'builtin', merger_here: false },
}
const VIEWS: Record<string, View> = {
  // #496: a repository's "Merging and triage": both rows set (the main gateway); an added gateway before and after a paste.
  'mt-both': { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT] },
  'mt-708': { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT] },
  'mt-708n': { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT] },
  'mt-added': { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT] },
  'mt-517': { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT] },
  // #80: a gateway with no repository yet, past the connect dialog and the setup page: "Setup" and
  // "New product on the factory" above upstream's welcome screen (shot after two clicks, shots.py).
  f80: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  // #686: a factory gateway with no repository: the choice page (f686c), then its configure card
  // after a press, with the gateway's message and Send and Cancel (f686p; shots.py clicks).
  f686c: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  f686p: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  // #389: the connect dialog for a GitLab behind single sign-on; shot after the first Connect (shots.py).
  c389: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  // #679: the connect dialog on a GitHub address: a first one (pull requests, the fine-grained
  // token and its rights), and one the stored token cannot read (no reach mark, a token field).
  c679g: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  c679n: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  c679u: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  // A token left off this gateway on purpose; and "+ Connect repo" beside a connected repository
  // of the same code host, which the replacing token must reach too.
  c679k: { states: [], open: fx.STOREFRONT_WORKING, bindings: [] },
  c679r: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT] },
  // The accounts mockup. b1 and b3 are shot after a click on "Create the accounts for me".
  a1: { states: [FIRST], open: FIRST, forge: fx.FORGE_OPERATOR_ONLY, bindings: ONLY_STOREFRONT, plan: () => ax.planGroup() },
  a2: { states: [FIRST], open: FIRST, forge: fx.FORGE_OPERATOR_ONLY, bindings: ONLY_STOREFRONT, plan: () => ax.PLAN_DEVELOPER },
  b1: { states: [FIRST], open: FIRST, forge: fx.FORGE_OPERATOR_ONLY, bindings: ONLY_STOREFRONT, plan: () => ax.planGroup([...existing]), create: (body) => make(body, 'triager') },
  b2: { states: [ax.viewCreated(today(14, 2))], open: fx.VIEW2, bindings: ONLY_STOREFRONT, plan: () => ax.planGroup(ROLES) },
  b3: { states: [fx.VIEW2], open: fx.VIEW2, forge: fx.FORGE_OPERATOR_ONLY, bindings: ONLY_STOREFRONT, plan: () => ax.planGroup([...existing]), create: (body) => make(body, undefined, 'merger') },
  // GitLab itself refuses the first create with a sentence of its own, shown under the page's (shot after a click).
  b4: { states: [fx.VIEW2], open: fx.VIEW2, forge: fx.FORGE_OPERATOR_ONLY, bindings: ONLY_STOREFRONT, plan: () => ax.planGroup(), create: () => ax.CREATE_REFUSALS.refused_by_gitlab },
  e1: { states: [fx.STOREFRONT_WORKING, { ...fx.VIEW8, connected_at: NOW }], open: fx.VIEW8, bindings: SECOND, plan: () => ax.planGroup(ROLES) },
  e2: {
    states: [fx.STOREFRONT_WORKING, ax.VIEW_CREW_NO_ACCOUNT], open: ax.VIEW_CREW_NO_ACCOUNT, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: SECOND,
    plan: (body) => (body.crew ? ax.PLAN_CREW_GAMMA : ax.planGroup(ROLES)),
  },
  // U4, for a recording: "Add a crew" opens the real crew editor; its save adds crew Gamma, and the
  // block then creates Gamma's account (the create answers after a moment, so the run is visible).
  u4: {
    states: [fx.STOREFRONT_WORKING, { ...fx.VIEW8, connected_at: NOW }], open: fx.VIEW8, bindings: SECOND,
    plan: (body) => (body.crew ? ax.PLAN_CREW_GAMMA : ax.planGroup(ROLES)),
    create: () => new Promise((done) => setTimeout(() => {
      v.bindings = [STOREFRONT, b('northwind-mobile-api', 'northwind/mobile-api', { crews: { c_gamma: 'gl-crew-gamma' } })]
      v.states = [fx.STOREFRONT_WORKING, { ...ax.VIEW_CREW_NO_ACCOUNT, left: 3, items: ax.VIEW_CREW_NO_ACCOUNT.items.map((i) => (i.key === 'crews' ? { key: 'crews', state: 'done' as const, detail: 'Gamma.' } : i)) }]
      done(ax.created(ax.PLAN_CREW_GAMMA.accounts[0]))
    }, 2500)),
  },
  2: { states: [fx.VIEW2], open: fx.VIEW2, forge: fx.FORGE_OPERATOR_ONLY, bindings: [b('northwind-storefront', 'northwind/storefront')] },
  8: { states: [fx.STOREFRONT_WORKING, { ...fx.VIEW8, connected_at: new Date().toISOString() }], open: fx.VIEW8, bindings: [STOREFRONT, b('northwind-mobile-api', 'northwind/mobile-api')] },
  c687off: { states: [fx.STOREFRONT_WORKING, { ...fx.VIEW8, connected_at: new Date().toISOString() }], open: fx.VIEW8, bindings: [STOREFRONT, b('northwind-mobile-api', 'northwind/mobile-api')] },
  c687on: { states: [fx.STOREFRONT_WORKING, { ...fx.VIEW8, connected_at: new Date().toISOString() }], open: fx.VIEW8, bindings: [STOREFRONT, b('northwind-mobile-api', 'northwind/mobile-api')] },
  9: {
    states: [fx.STOREFRONT_WORKING, MOBILE_9], open: MOBILE_9, crews: [{ id: 'c_gamma', name: 'Gamma' }],
    bindings: [STOREFRONT, b('northwind-mobile-api', 'northwind/mobile-api', { humans: ['maria.keller', 'tom.reyes'] })],
    verify: { ...fx.VERIFY_PROBLEM, at: today(13, 40) },
  },
  10: { states: [fx.STOREFRONT_WORKING, fx.VIEW10], open: fx.VIEW10, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  11: {
    states: [fx.STOREFRONT_WORKING, MOBILE_9, fx.VIEW11], open: fx.VIEW11, crews: [{ id: 'c_delta', name: 'Delta' }],
    bindings: [STOREFRONT, MOBILE_DONE, b('platform-billing', 'platform/billing', { humans: ['maria.keller'], crews: { c_delta: 'gl-crew-delta' } })],
    tokens: [{ ref: 'gl-merger', forge: fx.FORGE_ID, used_by: [], state: 'expired', expires_at: '2026-11-09' }],
  },
  12: { states: [fx.STOREFRONT_WORKING, fx.VIEW10, fx.VIEW12], open: fx.VIEW12, bindings: [STOREFRONT, MOBILE_DONE] },
  // The accounts mockup, GitHub: the pass that creates the Apps (views 06, 07, 08, 08b).
  c1: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON], pass: gx.PASS_C1 },
  // #79: the link to one repository's accounts, opened from the Overview (GitLab: create for me; GitHub: the pass).
  l79gl: { states: [FIRST], open: FIRST, forge: fx.FORGE_OPERATOR_ONLY, bindings: ONLY_STOREFRONT, plan: () => ax.planGroup(), link: 'setup=accounts&repo=northwind/storefront' },
  l79gh: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON], pass: gx.PASS_C1, link: `setup=accounts&repo=${gx.PROJECT}&host=github.com` },
  c2: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON], pass: gx.PASS_C2 },
  // C1 after the button: the gateway's form page was opened in a new tab (shot after the click).
  c1f: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON], pass: gx.PASS_C1 },
  // #800: the start answered that GitHub's hourly allowance of the machine's address is used up.
  g800: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON], pass: gx.PASS_C1 },
  // #687: view C1 with the crew's App asking for Workflows: Read and write, as the gateway gives it since #570.
  c687w: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON],
    pass: { ...gx.PASS_C1, apps: gx.PASS_C1.apps.map((a) => (a.role === 'crew' ? { ...a, permissions: `${a.permissions} · Workflows: Read and write` } : a)) } },
  // Under C2: a form for the next App is out and has not come back yet (what a reload shows meanwhile).
  c2n: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON], pass: gx.PASS_NOT_FINISHED },
  // Under C2: GitHub sent the person back and the key did not arrive; which App was made is not known.
  c2k: { states: [gx.STATE_OPEN], open: gx.STATE_OPEN, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING], crews: [gx.EPSILON], pass: gx.passKeyLost('exchange_failed', false) },
  c3: { states: [gx.STATE_REFUSED], open: gx.STATE_REFUSED, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_REFUSED], crews: [gx.EPSILON], pass: gx.PASS_C3 },
  c4: { states: [gx.STATE_DONE], open: gx.STATE_DONE, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_DONE], crews: [gx.EPSILON], pass: gx.PASS_C4 },
  // #586: a crew added later, in the desktop app (its one button opens the step in the browser),
  // and the stored state saying "done" while the pass has not answered (the line is checking).
  '586-desktop': { states: [gx.STATE_CREW_LATER], open: gx.STATE_CREW_LATER, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_DONE], crews: [gx.EPSILON], pass: gx.PASS_CREW_LATER },
  '586-header': { states: [gx.STATE_DONE], open: gx.STATE_DONE, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_DONE], crews: [gx.EPSILON], pass: gx.PASS_C4 },
  '586-checking': { states: [gx.STATE_DONE], open: gx.STATE_DONE, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_DONE], crews: [gx.EPSILON], pass: 'never' },
  // The set-up block and the factory in the repository: not read on this gateway (sf0), not installed (sf1 on
  // GitLab, sf1g on GitHub), and installed (sf2).
  sf0: { states: [fx.STOREFRONT_WORKING, fx.NOT_READ_HERE], open: fx.NOT_READ_HERE, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  sf1: { states: [fx.STOREFRONT_WORKING, fx.NO_FACTORY], open: fx.NO_FACTORY, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  sf1g: {
    states: [{ ...gx.STATE_DONE, status: 'unfinished', left: gx.STATE_DONE.left + 1, items: [...gx.STATE_DONE.items, fx.FACTORY_MISSING] }],
    open: gx.STATE_DONE, forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_DONE], crews: [gx.EPSILON], pass: gx.PASS_C4,
  },
  // "Use the factory's merger": the line with its button (uf1), the plan after a press (uf2), done after "Change it" (uf3).
  uf1: { states: [fx.STOREFRONT_WORKING, fx.USE_FACTORY], open: fx.USE_FACTORY, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  uf2: { states: [fx.STOREFRONT_WORKING, fx.USE_FACTORY], open: fx.USE_FACTORY, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  uf3: { states: [fx.STOREFRONT_WORKING, fx.USE_FACTORY], open: fx.USE_FACTORY, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  // The merger's App lacks the factory merger's rights: said in the plan (uf4) and, once it is the step and its runs fail, on the lines (uf5).
  uf4: { states: [fx.STOREFRONT_WORKING, fx.USE_FACTORY], open: fx.USE_FACTORY, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  uf6: { states: [fx.STOREFRONT_WORKING, fx.USE_FACTORY], open: fx.USE_FACTORY, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  uf5: { states: [fx.STOREFRONT_WORKING, fx.MERGER_FAILS], open: fx.MERGER_FAILS, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  // #570: GitHub, crew Epsilon's App made before Workflows: Read and write was a crew's own right. Before: the
  // check passed it (the right was an option); after: one problem naming the App, with its permissions page.
  '570-before': { states: [GH_CHECKED('done', `Passed at ${today(14, 2)}.`)], open: GH_CHECKED('done', `Passed at ${today(14, 2)}.`), forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_DONE], crews: [gx.EPSILON], pass: gx.PASS_C4, verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  '570-after': {
    states: [GH_CHECKED('bad', 'Checked 5 accounts, 1 problem.')], open: GH_CHECKED('bad', 'Checked 5 accounts, 1 problem.'), forge: fx.GITHUB_FORGE, bindings: [gx.GITHUB_BINDING_DONE], crews: [gx.EPSILON], pass: gx.PASS_C4,
    verify: { ...fx.VERIFY_PROBLEM, at: today(14, 2), problems: [{
      code: 'app_no_workflows', role: `crew:${gx.EPSILON.id}`, link: GH_570_LINK,
      detail: `\`northwind-ee-crew-epsilon\` has no Workflows: Read and write: it cannot push a change to \`.github/workflows/\`. Add it here: ${GH_570_LINK}` }] },
  },
  // #708: the factory in a repository this gateway does not merge: Merges here puts its merger in place.
  sf708on: { states: [fx.STOREFRONT_WORKING, NOT_MERGED_HERE], open: NOT_MERGED_HERE, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  sf708: { states: [fx.STOREFRONT_WORKING, NOT_MERGED_HERE], open: NOT_MERGED_HERE, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  sf2: { states: [fx.STOREFRONT_WORKING, fx.WITH_FACTORY], open: fx.WITH_FACTORY, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  // #579: sf2, and the repository's copy of the factory is older than the gateway's release.
  c579: { states: [fx.STOREFRONT_WORKING, COPY_579], open: COPY_579, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  // #579: the same, with a copy whose record names no release (one from before tags were written).
  c579n: { states: [fx.STOREFRONT_WORKING, COPY_579_NO_TAG], open: COPY_579_NO_TAG, crews: [{ id: 'c_gamma', name: 'Gamma' }], bindings: [STOREFRONT, MOBILE_DONE], verify: { ...fx.VERIFY_OK, at: today(14, 2) } },
  acc9: { states: [fx.STOREFRONT_WORKING, fx.VIEW10, CHECKOUT], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT, MOBILE_DONE], accounts: acc.D1 },
  acc10: {
    states: [broken(fx.STOREFRONT_WORKING), broken(fx.VIEW10), CHECKOUT], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT, MOBILE_DONE], accounts: acc.D2,
    plan: () => ax.planGroup(ROLES),
  },
  // The issues mockup, views 5, 7 and 8 as the issue page shows them; d5c is a chat at work, which the mockup does not draw.
  d5: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: null },
  // #37: the issue page of view d5 with a picture and a log file GitLab stores with the project. The picture is
  // loaded from `/api/apps/issue-radar-ee/upload`, which the dev server answers only when an image is put in
  // `public/api/apps/issue-radar-ee/upload` (README.md).
  u37: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: null },
  d5c: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.DESIGNING },
  // A design with chats that are not its own: what clearing does, and the button (d5o a chat at work, d7o a finished design).
  d5o: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.DESIGNING, other_chats: 2 } },
  d7o: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.PROPOSED, other_chats: 1 } },
  d7: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.PROPOSED },
  // Views 9 and 10 of the issues mockup, and after them: the gateway refuses to open the last merge request
  // (d10x, shot after a click), it is open (d10o), it is merged (d10m).
  d9: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.MOVING, handed_over_at: new Date(Date.now() - 3 * 3_600_000).toISOString() } },
  d10: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.BUILT },
  // A merger that does not report (issue #79): a step whose issue it closed reads "closed", and the page says why.
  d9n: {
    states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT],
    design: { ...dx.MOVING, merger_report: 'none', parts: dx.MOVING.parts.map((p, i) => (i === 0 ? { ...p, state: 'closed' as const, pull: null } : p)) },
  },
  d10x: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.BUILT },
  d10a: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.BUILT },
  d10o: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.FINAL_OPEN },
  // The last one, opened by the crew that built the steps (GitHub): the page names that account.
  d10g: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.FINAL_OPEN, final: { ...dx.FINAL_OPEN.final, opened_by: 'northwind-crew-gamma[bot]' } } },
  d10m: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.MERGED },
  // The last merge request as the gateway finds it on the code host, whoever opened it: opened by hand
  // and merged (d10h), closed without a merge (d10k), not known (d10u).
  d10h: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.MERGED_BY_HAND },
  d10k: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.FINAL_CLOSED },
  d10u: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.FINAL_UNKNOWN },
  // A finished design on a gateway without the hand-over (no digest), and a hand-over cut short.
  d7b: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.PROPOSED, digest: undefined } },
  // #580: four proposed steps with their order: 1 and 2 start at once, 3 waits for both, 4 waits for 3.
  d580: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.PROPOSED, parts: dx.PROPOSED.parts.map((p, i) => ({ ...p, after: [[], [], [1, 2], [3]][i] })) } },
  d8h: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: dx.HANDING_OVER },
  // #590: a design of 20 proposed steps. The card is tall; it belongs in the scrolling column, not
  // the header, so the rest of the issue is not left in a slit.
  d590: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.PROPOSED, total: 20, parts: Array.from({ length: 20 }, (_, i) => ({ n: i + 1, title: `Step ${i + 1} of the offline-cart design`, summary: `What step ${i + 1} builds, in one line of plain text.`, tier: null, issue: null, issue_url: null, state: 'proposed' as const })) } },
  // #768: a design ready whose step texts are written in Markdown, as each issue will show them.
  d768: { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT], design: { ...dx.PROPOSED, parts: dx.PROPOSED.parts.map((p, i) => (i < 2 ? { ...p, summary: [
    `**What this is about:** step ${i + 1} of the offline cart. The store is \`cartStore\`, read again after #12.`,
    '',
    '**Expected:**',
    '',
    '- the cart survives a reload',
    '- a line changed offline is sent once',
    '',
    '**Done when:** `npm test -- cart` passes.',
  ].join('\n') } : p)) } },
  // The Accounts page with a row opened and with its Remove box (views 11 and 12): the same list, shot after clicks.
  acc11: { states: [fx.STOREFRONT_WORKING, fx.VIEW10, CHECKOUT], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT, MOBILE_DONE], accounts: acc.D1 },
  acc11b: { states: [fx.STOREFRONT_WORKING, fx.VIEW10, CHECKOUT], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT, MOBILE_DONE], accounts: acc.D1 },
  acc12: { states: [fx.STOREFRONT_WORKING, fx.VIEW10, CHECKOUT], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT, MOBILE_DONE], accounts: acc.D1 },
  accx: {
    states: [fx.STOREFRONT_WORKING, fx.VIEW10, CHECKOUT], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT, MOBILE_DONE], plan: () => ax.planGroup(ROLES),
    accounts: { ...acc.D1, accounts: [...acc.D1.accounts, { ...acc.FALLBACK, ref: 'gl-fallback', name: 'ee-fallback', kind: 'group-token', scoped_to: 'northwind', state: 'rejected' }, acc.HOST_ONLY, acc.NEVER_USED] },
  },
}
/** The Overview of the issue screens: the needs-you list, its numbers, and whether one open issue has no tier. */
const NEEDS: Record<string, { list: unknown; numbers: unknown; untriaged: boolean }> = {
  i1: { list: nfx.VIEW1_REVIEWED, numbers: nfx.NUMBERS1, untriaged: true },
  // #140: view 1 after a visit to the Issues view left a search, a label and the closed list there.
  i140: { list: nfx.VIEW1_REVIEWED, numbers: nfx.NUMBERS1, untriaged: true },
  i12: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #686: view 12 on a factory gateway; "Set the factory up on an existing repository" pressed in the
  // bar above it: the message names the storefront, connected here (shots.py clicks).
  f686b: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #512: the free-hands panel under Needs you, on the gateway of the issue's mockup (f512b: before, no panel).
  f512: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  f512b: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #139: what an agent asked to do as the owner, waiting on the Overview.
  i139: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #632: the same request answered with a `javascript:` address (i632), and a release notice whose
  // bundle address is one (r632): neither becomes a link.
  i632: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  r632: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #651: the notice of v0.5.0 in the app's frame, above the Overview (r651) and an issue's page (r651i).
  r651: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #651: the same notice with a note cut at its size limit (r651c): the line that it goes on.
  r651c: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #692: a gateway with no update channel: the Overview's grey line says so and how to upgrade
  // (r692); before #692 the same gateway showed nothing there (r692b, state none).
  r692: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  r692b: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #101: the week's three tiles after In progress.
  iweek: { list: nfx.VIEW12, numbers: nfx.NUMBERS_WEEK, untriaged: false },
  iweek0: { list: nfx.VIEW12, numbers: nfx.NUMBERS_WEEK_NONE, untriaged: false },
  i13: { list: nfx.VIEW13, numbers: nfx.NUMBERS13, untriaged: false },
  // #618: the owner's case, one to answer and 14 to design; Design shows three rows and "Show 11 more".
  n618: { list: nfx.VIEW_LONG, numbers: nfx.NUMBERS12, untriaged: false },
  // The same three views on the answers the routes themselves give (their times are the backend test's).
  r1: { list: route.LIST1, numbers: route.NUMBERS1, untriaged: true },
  r12: { list: route.LIST12, numbers: route.NUMBERS12, untriaged: false },
  r13: { list: route.LIST13, numbers: route.NUMBERS13, untriaged: false },
  rstale: { list: route.DEFAULT_BRANCH_UNKNOWN, numbers: route.NUMBERS12, untriaged: false },
  // #50: a list built from an old cache, as after a gateway restart, reads the code host by itself (the read never answers here).
  n50ny: { list: nfx.STALE_EMPTY, numbers: route.NUMBERS12, untriaged: false },
  // A factory install, on the routes' own answers (issue #79): the Approve rows and the merged count read
  // from the merger's report (f1), and the same repository while its merger reports nothing (f1n).
  f1: { list: route.FACTORY_LIST, numbers: route.FACTORY_NUMBERS, untriaged: false },
  f1n: { list: route.SILENT_LIST, numbers: route.SILENT_NUMBERS, untriaged: false },
  // The merger says one change waits for an approval and the cached list has no row for it yet (the list is being read).
  f1w: { list: { ...nfx.VIEW12, counts: { total: 1, issues: 0, pulls: 1, stopped: 0 }, merger_report: 'ok', waiting_unlisted: 1 }, numbers: route.FACTORY_NUMBERS, untriaged: false },
  // A repository connected a minute ago: nothing in the list, and nobody takes issues yet.
  // #100: the Fix group, what no crew can clear (a review that failed twice, a crew's decision line).
  ifix: { list: nfx.VIEW_FIX, numbers: nfx.NUMBERS1, untriaged: false },
  isetup: { list: { ...nfx.VIEW12, working: { crews: 0, binding: false, setup_left: 5, setup_done: false, merging: false } }, numbers: route.NUMBERS12, untriaged: false },
  iunread: { list: { ...nfx.VIEW12, working: { ...nfx.WORKING, setup_left: null, setup_done: false } }, numbers: route.NUMBERS12, untriaged: false },
  // #347: the Needs you list with the route group, a row of each kind, after Fix and before Answer.
  rt1: { list: nfx.VIEW_ROUTE, numbers: nfx.NUMBERS1, untriaged: false },
  // #166: the Overview with Stop and Hard stop (gw-run, gw-hard-ask after a click on Hard stop) and stopped (gw-stopped).
  'gw-run': { list: route.LIST12, numbers: route.NUMBERS12, untriaged: false },
  'gw-hard-ask': { list: route.LIST12, numbers: route.NUMBERS12, untriaged: false },
  'gw-stopped': { list: route.LIST12, numbers: route.NUMBERS12, untriaged: false },
  // #790: the factory paused by a drain asked from a terminal: "the drain asked by a terminal on this machine (user maria)".
  'gw-drained': { list: route.LIST12, numbers: route.NUMBERS12, untriaged: false },
  // #517: the Overview while a repository of this gateway has no app account here.
  i517: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
  // #711: "Merges here" and "Triages here" on and nothing merging or triaging: two Stopped rows
  // (the backend's own answer, roleIdleFixtures.ts).
  n711: { list: NEEDS_YOU_ROLE_IDLE, numbers: nfx.NUMBERS12, untriaged: false },
  // #711: the free-hands panel with a row whose crews are all at their limit, and why it waits.
  f711: { list: nfx.VIEW12, numbers: nfx.NUMBERS12, untriaged: false },
}
/** #517: what `GET /setup/check` says in `i517`: one repository without an app account. */
const NO_APP_ACCOUNT = [{
  code: 'automation_missing', binding: 'northwind-storefront', project: 'northwind/storefront',
  link: '/apps/issue-radar-ee?setup=app-account&repo=northwind/storefront',
  message: "This gateway has no app account for northwind/storefront: Factory Costs and the app's background reads do not work. Create one or paste one",
}]
/** #711 (f711): the mockup gateway with Draco and Cocoon at their limit of 3: the tier::5 row's
 * hands are busy, and `why` is what `ee_coverage` answers then (tests/ee/test_ee_should.py). */
const COVERAGE_BUSY = (() => {
  const [tier, ...cuts] = MOCKUP_COVERAGE.cuts
  const rows = tier.rows.map((r) => (r.label === 'tier::5' ? { ...r, verdict: 'hands_busy' as const, waiting: 1, slots: { free: 0, total: 6 },
    why: 'Waiting: Draco is at its limit of 3, Cocoon is at its limit of 3.' } : r))
  const crews = MOCKUP_COVERAGE.crews.map((c) => (c.crews.join() === 'Draco,Cocoon' ? { ...c, slots: { free: 0, total: 6 } } : c))
  return { ...MOCKUP_COVERAGE, cuts: [{ ...tier, rows }, ...cuts], crews }
})()
const needs = NEEDS[view]
/** `GET /gateway` (#166): running everywhere, stopped with two turns still finishing in gw-stopped. */
const GATEWAY = {
  merges: 1, problem: null, file: '/Users/maria/.kirocrew/apps/issue-radar-ee/data/gateway-switches.json', written: true,
  stopped: false, stopped_by: null, stopped_at: null, finishing: 0, hard_stop: true,
  ...(view === 'gw-drained' ? { stopped: true, stopped_by: 'the drain asked by maria via ee-config', stopped_at: new Date(Date.now() - 4 * 60_000).toISOString().replace(/\.\d+Z$/, 'Z'), finishing: 0 } : {}),
  ...(view === 'gw-stopped' ? { stopped: true, stopped_by: 'maria.keller via dashboard', stopped_at: new Date(Date.now() - 4 * 60_000).toISOString().replace(/\.\d+Z$/, 'Z'), finishing: 2 } : {}),
}
/** The merge request page and the issue page of the issue screens: which page is open. */
const PAGES: Record<string, Record<string, unknown>> = {
  i2: { mainView: 'pulls', selectedPull: 58 },
  // #659: the merge request page with a picture and a log file: every link opens the code host.
  u659: { mainView: 'pulls', selectedPull: 58 },
  i3: { mainView: 'issues', selectedIssue: 131 },
  // #751: the address of a merged issue, #/issues/121, which the open list does not hold.
  a751: { mainView: 'issues' },
  // #662: the same issue page while crew Beta works on #131: "Beta's chat" beside "Open a chat".
  c662: { mainView: 'issues', selectedIssue: 131 },
  // #662: the merge request page of i2 while crew Alpha, which opened !58, works on it: "Alpha's chat" beside Review.
  c662m: { mainView: 'pulls', selectedPull: 58 },
  r651i: { mainView: 'issues', selectedIssue: 131 },
  i4: { mainView: 'issues', selectedIssue: 139 },
  // Two places whose words come from the fork's own English on a release whose
  // catalog lacks their keys (ee/forkEnglish.ts): a title change in an issue's
  // timeline, and the account block of the General settings.
  k1: { mainView: 'issues', selectedIssue: 131 },
  k2: { mainView: 'settings', settingsTarget: { kind: 'general', anchor: 'account' } },
  // #602: the general settings with the line for how often the gateway looks for a release (s602),
  // and the same page on a gateway without it (s602-before).
  s602: { mainView: 'settings', settingsTarget: { kind: 'general', anchor: 'account' } },
  's602-before': { mainView: 'settings', settingsTarget: { kind: 'general', anchor: 'account' } },
  // #50: the Merge Requests view just opened: its list came from the cache and the read of the code host has not answered.
  n50mr: { mainView: 'pulls' },
  // #380: crew Homer just clicked; its GET /crew has not answered (cr380) or has (cr380b).
  cr380: { mainView: 'crews' },
  cr380b: { mainView: 'crews' },
  // #347: the page of the parent #300 with its route and every state (rt2), the page of the step #304 (rt3), and the Graph on the route (rt4).
  rt2: { mainView: 'issues', selectedIssue: 300 },
  rt3: { mainView: 'issues', selectedIssue: 304 },
  // #494: the issue list with the route group's rows (VIEW_ROUTE) and the "Needs you" pick on.
  rt5: { mainView: 'issues' },
  rt4: { mainView: 'dashboard', dashboardTab: 'graph' },
  // #710: the dashboards' tab Activity on the backend's own answer (activityFixtures.ts).
  a710: { mainView: 'dashboard', dashboardTab: 'activity' },
  // #711: the newest Activity line on an issue whose crews cannot take it (i711), on one no scope
  // covers (i711n), and on a merge request that waits for an approval (m711): itemActivityFixtures.ts.
  i711: { mainView: 'issues', selectedIssue: 131 },
  i711n: { mainView: 'issues', selectedIssue: 136 },
  // #711: the tab Activity on the same answer: the "Setup checks" card on top, its lines, its filter.
  a711: { mainView: 'dashboard', dashboardTab: 'activity' },
  m711: { mainView: 'pulls', selectedPull: 58 },
  // #711: the page of #131 when the Activity log cannot be read: the line says so, with Try again.
  i711f: { mainView: 'issues', selectedIssue: 131 },
  // #540: a triage crew whose last wake could not read its instructions, beside a crew that works.
  cr540: { mainView: 'crews' },
  // #568: the triage crew's page after Wake now, refused: triage is off for the repository (w568off), or its triager row has no account (w568acct).
  w568off: { mainView: 'crews' },
  w568acct: { mainView: 'crews' },
  // #535: the roster with a crew whose scope factory.yml leaves partly out.
  cr535: { mainView: 'crews' },
  cr573: { mainView: 'crews' },
  // #584: a crew whose scope nests to the cap, for the AND/OR pill a split cannot use there.
  s584cap: { mainView: 'crews' },
  // #654: crew Homer's page just after Resume (r654); r654-before answers as a gateway before #654 did.
  r654: { mainView: 'crews' },
  'r654-before': { mainView: 'crews' },
}
/** #347: the issues of the design's example, as the code host lists them (open ones; #301 and #302 are done in rt3 and rt4). */
const ROUTE_DEPS = view === 'rt2' ? rx.ALL_STATES : rx.MID_RUN
const routeIssue = (number: number): typeof nfx.ISSUES[number] => ({
  ...nfx.ISSUES[0], number, title: rx.TITLES[number], url: `https://${nfx.HOST}/northwind/storefront/-/issues/${number}`,
  labels: ROUTE_DEPS.nodes[number]?.route_state === 'needs_you' ? [nfx.NEEDS_HUMAN] : number === 300 ? ['route: parent'] : ROUTE_DEPS.nodes[number]?.route_state === 'waits' ? ['route: waiting'] : [],
  author: 'maria.keller', updated_at: nfx.ago(number - 200), created_at: nfx.ago(500),
})
const ROUTE_ISSUES = Object.entries(ROUTE_DEPS.nodes).filter(([, n]) => n.state === 'open').map(([n]) => routeIssue(Number(n)))
/** #494: rt5 lists every issue its Needs-you count counts, so the count and the cards agree. */
const RT5_ISSUES = [...new Set(nfx.VIEW_ROUTE.groups.flatMap((g) => g.rows).filter((r) => r.ref && r.ref.type !== 'pull').map((r) => r.ref!.number))]
  .map((n) => nfx.ISSUES.find((i) => i.number === n) ?? routeIssue(n))
const routeDetail = (number: number) => ({
  ...nfx.ISSUE_131, number, timeline: [],
  detail: {
    ...nfx.ISSUE_131.detail, number, title: rx.TITLES[number], url: routeIssue(number).url, labels: routeIssue(number).labels.map((name) => ({ name, color: '6b7280', description: '' })),
    body: number === 300 ? 'Let customers export their orders as a CSV file from the orders page.\n\nThe steps are filed below, in the order of the route comment.' : `Step of the route of #300: ${rx.TITLES[number].toLowerCase()}.`,
  },
})
/** #380: the roster's record of crew Homer (GET /crews adds `status`), and its page. */
const CREW_380 = {
  schema: 1, id: 'c_homer', name: 'Homer', avatar_seed: 'Homer', avatar_variant: 4, agent: 'kirocrew', model: '',
  extra_prompt: '', labels: ['factory::urgent'], auto_resolve_conflicts: true, auto_merge: false, unattended: true,
  max_open: 3, worktree_root: '', slot_key: 'crew-c_homer', enabled: true, paused_reason: '',
  created_at: '2026-11-24T10:39:29Z', retired_at: null,
}
/** #540: the triage crew of the Crews page, with the reason its last wake read no instructions. */
const CREW_540 = {
  ...CREW_380, id: 'c_tri', name: 'Triage', avatar_seed: 'Triage', avatar_variant: 2, labels: ['!tier::*', '||', 'factory::for_triage'],
  slot_key: 'crew-c_tri',
  triage_note: 'Not read: git could not update the copy. Next wake retries.',
}
const CREW_380_PAGE = {
  crew: CREW_380, counts: { open: 1 }, events: [],
  items: [{ schema: 1, crew_id: 'c_homer', owner: 'northwind', repo: 'storefront', number: 131, phase: 'awaiting-ci',
    outcome: null, decision: '', why: '', next: 'Draft !58: pipeline running; when green, mark it ready', tried: [],
    worktree: '', branch: 'crew/homer/issue-131', base_sha: '', pr_number: 58, ci_state: {}, claim_comment_id: null,
    labels_applied: [], claimed_at: nfx.ago(40), last_progress_at: nfx.ago(5), finished_at: null }],
}
/** #535: two crews of a repository in own scope (`factory`): Vega's scope can take an issue
 * without `factory`, Deneb's cannot. `scope_problem` is the gateway's sentence. */
const CREWS_535 = [
  { ...CREW_380, id: 'c_vega', name: 'Vega', avatar_seed: 'Vega', avatar_variant: 2, labels: ['tier::2'], status: 'idle',
    scope_problem: "This repository works only issues labelled `factory`, and this crew can take one without it: "
      + '`tier::2` takes an issue without `factory`. Reviews and the merger skip the merge request of such an issue.' },
  { ...CREW_380, id: 'c_deneb', name: 'Deneb', avatar_seed: 'Deneb', avatar_variant: 5,
    labels: ['factory', 'tier::1', '||', 'factory', 'tier::2'], status: 'working', scope_problem: null },
]
/** #573: the triager the gateway narrowed, with its note, and Vega, whose scope "Fix scope" puts right. */
const CREWS_573 = [
  { ...CREW_380, id: 'c_tri', name: 'Triage', avatar_seed: 'Triage', avatar_variant: 3,
    labels: ['factory', '!tier::1', '!tier::2', '!tier::3', '||', 'factory', 'factory::for_triage'], status: 'idle', scope_problem: null,
    scope_note: 'Scope narrowed on 2026-11-30: this repository works only issues labelled `factory`. Was: `!tier::*`. '
      + 'Now: either (`factory`, `!tier::1`, `!tier::2`, `!tier::3`) OR (`factory`, `factory::for_triage`) -- one of these is '
      + 'enough; inside the brackets every one holds.' },
  CREWS_535[0],
  CREWS_535[1],
]
/** #584: a scope nested MAX_DEPTH (32) deep, its deepest group `b and c and d`. */
const DEEP_584 = ['a', ...Array.from({ length: 32 }, () => ['(', 'b']).flat(), 'c', 'd', ...Array(32).fill(')')]
const CREW_584 = { ...CREW_380, id: 'c_deep', name: 'Deep', avatar_seed: 'Deep', labels: DEEP_584, status: 'idle', scope_problem: null }
/** `k1`: issue 131 with a title change in its timeline. */
const ISSUE_131_RENAMED = {
  ...nfx.ISSUE_131,
  timeline: [...nfx.ISSUE_131.timeline, {
    kind: 'renamed' as const, actor: 'maria.keller', created_at: nfx.ago(25),
    rename: { from: 'CSV export loses letters', to: nfx.ISSUE_131.detail.title },
  }],
}
const page = PAGES[view]
const v = needs || page ? { states: [fx.STOREFRONT_WORKING], open: fx.STOREFRONT_WORKING, bindings: [STOREFRONT] } as View : VIEWS[view] ?? VIEWS[2]
/** The setup page's own views: the kind of its one code host. */
const setupKind = view === '48-github' || view === '688' ? 'github' : view === '48-gitlab' || view.startsWith('518-') || view === '539-runs' || view === '538' || view === '708-check' ? 'gitlab' : null
/** #539: the merger step of the storefront, its run log as `ee-gateway runs` reads it too. */
const RUN_539 = (i: number, summary: string) => ({
  run_id: `r_0000053${i}`, binding: 'northwind-storefront', step: 'merger', trigger: 'schedule', outcome: 'ok',
  login: 'northwind-storefront-merger[bot]', started_at: `2026-11-29T21:0${i}:00Z`, ended_at: `2026-11-29T21:0${i}:04Z`,
  exit_code: 0, summary,
})
const STEPS_539 = [{ binding: 'northwind-storefront', step: 'merger', kind: 'builtin', every_secs: 60, running: false,
  next_due_at: '2026-11-29T21:06:04Z', last_run: RUN_539(5, 'merger: merged none') }]
/** #688: a gateway with two repositories, an old GitLab one first and the GitHub one selected in the rail. */
const BINDINGS_688 = [
  { id: 'ee-calc', forge: fx.FORGE_ID, project: 'ee/calc', roles: {}, crews: {}, connected: true },
  { id: 'migh000-dogwalk', forge: 'github-com', project: 'migh000/DOGWALK', roles: {}, crews: {}, connected: true },
]
if (view === '688') localStorage.setItem('kc:issue-radar:active-repo', JSON.stringify({ owner: 'migh000', repo: 'DOGWALK', provider: 'github', host: 'github.com' }))
const SETUP_FORGE = view === '688'
  ? { [fx.FORGE_ID]: { kind: 'gitlab', host: fx.HOST, roles: {}, fallback: 'none' }, 'github-com': { kind: 'github', host: 'github.com', roles: {}, fallback: 'none' } }
  : setupKind === 'github'
  ? { 'github-com': { kind: 'github', host: 'github.com', roles: {}, fallback: 'none' } }
  : { [fx.FORGE_ID]: { kind: 'gitlab', host: fx.HOST, roles: {}, fallback: 'none' } }
const SETUP_CHECK = {
  core: { version: '0.12.0', install: 'pipx', agent_routes: true, core_patch: 'applied' }, app: { trusted: true, version: '0.1.0' },
  tools: { git: '/usr/bin/git', git_version: '2.39.5', glab: '/usr/local/bin/glab', gh: '/usr/local/bin/gh' },
  shims: { available: true, installed: true, first_on_path: true }, roles: { problem: null, forges: {}, tokens: [] }, problems: [], ok: true,
}
/** #518, #568: the setup check of a gateway that merges and triages no repository: before, its
 * normal state as warnings; after, one `as_expected` entry and no warning. */
const ADDED_LINES = [
  { code: 'merger_not_on_gateway', role: 'merger', detail: 'no merger account for this repository on this gateway: approved merge requests wait until one is set' },
  { code: 'factory_not_read_here', where: 'ee/calc', where_kind: 'repository', detail: "ee/calc: Not read here: no step of this repository runs on this gateway, so it has not read the repository's factory." },
]
const ADDED_CHECK: Record<string, unknown> = {
  '518-before': { ...SETUP_CHECK, warnings: ADDED_LINES },
  /** #538: a gateway with two repositories (GitLab ee/calc, GitHub migh000/DOGWALK): each warning names
   * its repository or code host, the gateway's own under their heading. */
  '538': { ...SETUP_CHECK, warnings: [
    { code: 'gateway_stopped', detail: 'the factory is stopped on this gateway by maria.keller via dashboard at 2026-11-29T20:00:00Z' },
    { code: 'factory_not_read_here', where: 'migh000/DOGWALK', where_kind: 'repository', fix: "Nothing to do if another gateway runs this repository's steps. To read it here, give the triager an account of its own in its row (Merging and triage).",
      detail: "migh000/DOGWALK: Not read here: no step of this repository runs on this gateway, so it has not read the repository's factory." },
    { code: 'forge_gate_missing', role: 'merger', where: 'ee/calc', where_kind: 'repository', detail: 'ee/calc: the default branch takes a merge without an approval' },
    { code: 'token_expiring', where: 'gitlab.example.com', where_kind: 'host', message: 'gl-automation (automation): the token expires on 2026-12-04 (5 days left)' },
  ] },
  /** #688: the approval rule of the GitHub repository, in GitHub's words. */
  '688': { ...SETUP_CHECK, warnings: [
    { code: 'forge_gate_missing', role: 'merger', where: 'migh000/DOGWALK', where_kind: 'repository', detail: 'migh000/DOGWALK: the default branch takes a merge without an approval' },
    { code: 'merger_not_on_gateway', role: 'merger', where: 'migh000/DOGWALK', where_kind: 'repository', detail: 'no merger account for this repository on this gateway' },
  ] },
  /** #708: a switch that is on and lacks what it then needs. */
  '708-check': { ...SETUP_CHECK, warnings: [
    { code: 'merger_step_missing', binding: 'calc', where: 'ee/calc', where_kind: 'repository', fix: "On the repository's settings page, say yes to the switch to the factory's merger.",
      detail: "ee/calc: Merges here is on and the factory is in the repository, but the factory's merger is not its merger step, so nothing is merged" },
    { code: 'triage_crew_missing', binding: 'calc', where: 'ee/calc', where_kind: 'repository', fix: "Turn Triages here off and on again on the repository's settings page: it makes the Triage crew, or says why it cannot.",
      detail: 'ee/calc: Triages here is on and the factory\'s triage prompt is in the repository, but no crew of it triages, so new issues get no tier' },
  ] },
  '518-after': { ...SETUP_CHECK, warnings: [], as_expected: [{ code: 'serves_no_repository',
    detail: "This gateway merges and triages no repository: each repository's Merging and triage block on that repository's settings page says who does. So it did not read the factory files (factory.yml and the merger) of those repositories; it reads them once it merges or triages one: turn on Merges here or Triages here there.",
    codes: ADDED_LINES.map((w) => w.code), lines: ADDED_LINES }] },
}
const ref = (s: RepoState) => ({ owner: s.owner, repo: s.repo, provider: s.host === 'github.com' ? 'github' : 'gitlab', host: s.host })

localStorage.setItem('kc:issue-radar:ui-state', JSON.stringify(v.design !== undefined
  ? { mainView: 'issues', selectedIssue: dx.NUMBER }
  : needs
  ? { mainView: 'dashboard', dashboardTab: 'overview', ...(view === 'i140' ? { query: 'refunds', selectedLabels: ['frontend'], stateFilter: 'closed' } : {}) }
  : { mainView: 'settings', settingsTarget: v.accounts ? { kind: 'accounts' } : { kind: 'repo', ...ref(v.open) } }))
if (view !== '688') localStorage.setItem('kc:issue-radar:active-repo', JSON.stringify(ref(v.open)))   // #688 selects its own
if (page) localStorage.setItem('kc:issue-radar:ui-state', JSON.stringify(page))
if (view === 'cr540' || view.startsWith('w568')) {
  localStorage.setItem('kc:issue-radar:crew-ui', JSON.stringify({ crewView: { kind: 'crew', id: 'c_tri' }, crewFilter: 'all', crewSortKey: 'status', crewSortDir: 'asc' }))
}
if (view.startsWith('cr380') || view.startsWith('r654')) {
  localStorage.setItem('kc:issue-radar:crew-ui', JSON.stringify({ crewView: { kind: 'crew', id: 'c_homer' }, crewFilter: 'all', crewSortKey: 'status', crewSortDir: 'asc' }))
}
if (view === 'a751') window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}#/issues/121`)
if (v.link) {
  localStorage.setItem('kc:issue-radar:ui-state', JSON.stringify({ mainView: 'dashboard', dashboardTab: 'overview' }))
  window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}&${v.link}`)
}

const API = '/api/apps/issue-radar-ee'
/** #654: whether Resume was pressed in view r654. */
let resumed654 = false
/** What the two pages read, on top of the answers below; undefined for every other route. */
let asked = new URLSearchParams()
function pageAnswer(path: string): unknown {
  if (view === 'a710' && path === '/activity') return ACTIVITY
  if (['i711', 'i711n', 'm711', 'a711'].includes(view) && path === '/activity') return ITEM_ACTIVITY
  if (view === 'i711f' && path === '/activity') return { status: 503, error: 'unavailable', message: 'The Activity log could not be read.' }
  if (view.startsWith('rt')) {
    if (path === '/deps') return ROUTE_DEPS
    if (path === '/issues') return { ...nfx.REPO, issues: asked.get('state') === 'closed' ? [] : view === 'rt5' ? RT5_ISSUES : ROUTE_ISSUES, from_cache: true }
    if (path === '/issue') return routeDetail(Number(asked.get('number')) || 300)
    if (path === '/needs-you') return view === 'rt5' ? nfx.VIEW_ROUTE : nfx.VIEW12
  }
  if (path === '/needs-you') return nfx.PAGE_NEEDS_YOU_REVIEWED
  if (path === '/acting-as') {
    return { ...nfx.REPO, per_role: true, tracker: '', you: { code_host: 'maria.keller' }, background: { code_host: 'ee-automation' }, merge: { code_host: 'ee-merger' }, crews: {} }
  }
  const open = asked.get('state') !== 'closed'
  if (path === '/pulls' && view === 'n50mr' && asked.get('poll') === '1') return 'never'
  if (path === '/pulls') return { ...nfx.REPO, pulls: open ? nfx.PULLS : [], from_cache: true }
  if (path === '/pull') return view === 'u659' ? PULL_58_ATTACHED : nfx.PULL_58
  if (path === '/pull/files') return nfx.FILES_58
  if (path === '/pull-ai') return { summary: nfx.SUMMARY_58, from_cache: true, generated_at: nfx.ago(18) }
  if (view === 'a751' && path === '/issues') return { ...nfx.REPO, issues: open ? nfx.ISSUES : [ISSUE_121_ROW], from_cache: true }
  if (view === 'a751' && path === '/issue') return ISSUE_121
  if (path === '/issues') return { ...nfx.REPO, issues: open ? nfx.ISSUES : [], from_cache: true }
  if (path === '/issue') return asked.get('number') === '139' ? nfx.ISSUE_139 : asked.get('number') === '136' ? nfx.ISSUE_136 : view === 'k1' ? ISSUE_131_RENAMED : nfx.ISSUE_131
  if (path === '/issue-ai') return { summary: nfx.ISSUE_SUMMARY[asked.get('number') ?? ''] ?? '', suggested_labels: [], from_cache: true, generated_at: nfx.ago(30) }
  if (path === '/labels') return { labels: nfx.LABELS }
  if (path === '/deps') return { schema: 1, edges: [], nodes: {} }
  return undefined
}
/** #751: #121, closed by the merger after !57 merged; the closed list holds it, the open one does not. */
const ISSUE_121_URL = `https://${nfx.HOST}/northwind/storefront/-/issues/121`
const ISSUE_121_ROW = { ...nfx.ISSUES[5], number: 121, title: 'Order mails show the shop currency, not the order currency',
  state: 'closed', url: ISSUE_121_URL, labels: ['factory', 'tier::2'], updated_at: nfx.ago(4) }
const ISSUE_121 = {
  ...nfx.ISSUE_131, number: 121, timeline: [],
  detail: { ...nfx.ISSUE_131.detail, number: 121, title: ISSUE_121_ROW.title, body: 'The confirmation mail of an order paid in CHF shows EUR.',
    state: 'closed', state_reason: 'completed', closed_at: nfx.ago(4), closed_by: 'ee-merger', url: ISSUE_121_URL, comments: 0,
    // One issue: the row's author and opening time, updated when it was closed.
    author: ISSUE_121_ROW.author, created_at: ISSUE_121_ROW.created_at, updated_at: nfx.ago(4),
    labels: [{ name: 'factory', color: '6b7280', description: '' }, { name: 'tier::2', color: '6b7280', description: '' }],
    closing_prs: [{ number: 57, state: 'merged', merged: true, url: `https://${nfx.HOST}/northwind/storefront/-/merge_requests/57`,
      ai_review: { verdict: 'pass' } }] },
}
/** #139: two requests an agent made with `ee-owner`. */
/** #632: a release notice whose bundle address is not http(s) (fixture). */
const RELEASE_632 = {
  state: 'offered', checked_at: '2026-12-02T06:00:00Z', installed: 'v0.3.0', version: 'v0.4.0',
  sha256: 'a'.repeat(64), kirocrew: '0.14.0', core: '0.14.0',
  channel: 'https://gitlab.example.test/api/v4/projects/7/packages/generic/kirocrew-factory',
  bundle_url: 'javascript:alert(1)', changed: ['- What changed, from the note.'], note_error: null, error: null,
  phrase: 'upgrade my factory gateway to <zip>',
}
const OWNER_REQUESTS = [
  { id: 'a1b2c3d4e5f6', state: 'pending', project: 'northwind/storefront', created: Date.now() / 1000 - 180,
    asked_from: '~/work/storefront',
    summary: 'Create an issue in northwind/storefront: "Refunds: the confirmation mail shows the wrong total" with the labels factory, tier::2',
    op: { kind: 'issue_create', title: 'Refunds: the confirmation mail shows the wrong total',
      body: '## Problem\n\nAfter a partial refund the mail shows the order total, not the refunded amount.\n\n## Expected\n\nThe mail shows the refunded amount and the new balance.',
      labels: ['factory', 'tier::2'] } },
  { id: 'f6e5d4c3b2a1', state: 'pending', project: 'northwind/storefront', created: Date.now() / 1000 - 40,
    summary: 'Labels on issue #131 in northwind/storefront: add tier::2; remove factory::for_triage',
    op: { kind: 'labels', target: 'issue', number: 131, add: ['tier::2'], remove: ['factory::for_triage'] } },
]

/** #686: what `POST /factory/configure` answers, with the address of a connected repository or none. */
const F686_TOOLS = '/home/maria/kirocrew-factory/apps/issue-radar-ee/data/package'
const F686_CONFIGURE = (address: string | null) => ({
  tools: F686_TOOLS, skill: `${F686_TOOLS}/skills/kirocrew-factory/configure.md`,
  prompt: 'Set the factory up on an existing repository.\n\n'
    + `The installer's tools of this factory gateway are in \`${F686_TOOLS}\` (skills, templates and the package, with their \`SHA256SUMS\`).\n`
    + `Read \`${F686_TOOLS}/skills/kirocrew-factory/configure.md\` and follow it. `
    + (address
      ? `This gateway already has \`${address}\` connected. First ask me whether to set the factory up on it or on another repository, and wait for my answer; then go on as it says.`
      : "First ask me for the repository's address on the code host, and wait for my answer; then go on as it says.")
    + ' While a question of yours is still to come, never tell me that I have nothing to do.',
})

function answer(method: string, path: string, body: AccountBody): unknown {
  // #140: the Overview's click opens the issue page, which reads what the issue pages read.
  const onPage = page || (view === 'i140' && !['/needs-you', '/needs-you/numbers', '/issues', '/labels'].includes(path))
    ? pageAnswer(path) : undefined
  if (onPage !== undefined) return onPage
  // #389: a new GitLab address that answers the connect with its sign-in page.
  if (view === 'c389' && path === '/repos/connect/preview') {
    return { host: 'gitlab.acme-labs.example', project: 'northwind/storefront', forge: null, host_allowed: true,
      operator: null, roles: [], already_connected: false }
  }
  if (view === 'c389' && path === '/repos/connect') {
    return { status: 502, error: 'sign_in_page',
      message: 'gitlab.acme-labs.example asks for a sign-in before it takes a token: it answered with a sign-in page or a redirect to one.' }
  }
  // #679: GitHub addresses; the preview's operator row is the read with the stored token.
  if (view === 'c679g' && path === '/repos/connect/preview') {
    return { host: 'github.com', project: 'northwind/storefront', forge: null, host_allowed: true,
      operator: null, roles: [], already_connected: false }
  }
  if (view === 'c679n' && path === '/repos/connect/preview') {
    return { host: 'github.com', project: 'northwind/coldtest', forge: 'github-com', host_allowed: true,
      operator: { login: 'maria-keller', reaches: false }, roles: [], already_connected: false }
  }
  // #679: the read with the stored token could not be done (the code host did not answer).
  if (view === 'c679u' && path === '/repos/connect/preview') {
    return { host: 'github.com', project: 'northwind/storefront', forge: 'github-com', host_allowed: true,
      operator: { login: 'maria-keller', reaches: null }, roles: [], already_connected: false }
  }
  if (view === 'c679k' && path === '/repos/connect/preview') {
    return { host: 'github.com', project: 'northwind/storefront', forge: 'github-com', host_allowed: true,
      operator: { login: null, not_carried: true }, roles: [], already_connected: false }
  }
  if (view === 'c679r' && path === '/repos/connect/preview') {
    return { host: fx.HOST, project: 'northwind/coldtest', forge: 'gitlab-example-com', host_allowed: true,
      operator: { login: 'maria.keller', reaches: false }, roles: [], already_connected: false }
  }
  // #686: a factory gateway (GET /factory) and the configure chat's message the gateway builds
  // (ee_factory_start.configure_prompt; the tools folder is a fixture).
  if (view.startsWith('f686')) {
    if (path === '/factory') return { factory: true, cards_off: false, trust: true }
    if (path === '/factory/configure') return F686_CONFIGURE(view === 'f686b' ? `https://${fx.HOST}/northwind/storefront` : null)
  }
  // #80 (f80) passes the setup page on its way to the welcome screen: it reads the same answers.
  if (setupKind || view === 'f80' || view === 'c389' || view === 'f686c' || view === 'f686p' || (view.startsWith('c679') && view !== 'c679r')) {
    if (path === '/setup/check') return view.startsWith('518-') || view === '538' || view === '688' || view === '708-check' ? ADDED_CHECK[view] : SETUP_CHECK
    if (path === '/shims') return SETUP_CHECK.shims
    if (path === '/forges') return { forges: SETUP_FORGE }
    if (path === '/credentials') return { credentials: [] }
    if (path === '/bindings') return { bindings: view === '688' ? BINDINGS_688 : [] }
    if (path === '/crews' && view === '688') return { crews: [], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
    if (path === '/acting-as' && view === '688') return { per_role: true, tracker: '', you: { code_host: 'maria.keller' }, background: { code_host: 'dogwalk-automation[bot]' }, merge: { code_host: 'dogwalk-merger[bot]' }, crews: {} }
    if (path === '/steps') return view === '539-runs' ? { steps: STEPS_539 } : { steps: [] }
    if (path === '/steps/runs' && view === '539-runs') {
      return { runs: [RUN_539(5, 'merger: merged none'), RUN_539(4, 'merger: merged !58'), RUN_539(3, 'merger: merged none')], next_offset: null }
    }
    if (path === '/gateway') return { merges: view.startsWith('518-') ? 0 : 1, problem: null }
    return {}
  }
  if (v.design !== undefined) {
    if (path === '/design') return { design: v.design }
    // d10a: the crew that would open it has auto-merge on (GitHub); d10x: the account may not open it.
    if (path === '/design/final') return view === 'd10a' ? dx.AUTO_MERGE_ON : dx.CANNOT_OPEN
    if (path === '/needs-you') {
      return !v.design || v.design.state === 'designing' || v.design.state === 'proposed' ? dx.needsYou(true)
        : v.design.state === 'handing_over' ? dx.needsYou(false)
          // The list keeps the gateway's own record (`built`) where the code host was asked (`final.known` is sent): as the route does.
          : dx.needsYouFor(v.design.final?.known !== undefined ? { ...v.design, state: 'built' } : v.design)
    }
    if (path === '/issues') return { ...dx.REPO, issues: dx.ISSUES, from_cache: true }
    if (path === '/issue') return view === 'u37' ? ISSUE_142_ATTACHED : dx.ISSUE_142
    if (path === '/issue-ai') return { summary: '', suggested_labels: [], from_cache: true }
    if (path === '/deps') return { schema: 1, edges: [], nodes: {} }
    if (path === '/gitlab/groups') return { groups: [] }
    if (path === '/investigation') return { ...dx.REPO, number: dx.NUMBER, investigation: null }
    if (path === '/acting-as') return { per_role: true, tracker: '', you: { code_host: 'maria.keller' }, background: { code_host: 'ee-automation' }, merge: { code_host: 'ee-merger' }, crews: {} }
  }
  if (path === '/accounts/plan') return v.plan ? v.plan(body) : 'no-route'
  // A start: the App that is next reads "not_finished" from that moment, as the gateway answers (view c1f).
  if (path === '/accounts/github/pass' && method === 'POST' && view === 'g800') {
    return { status: 429, error: 'github_rate_limited', limit: 'address', resets_at: '2026-12-14T11:33:53Z',
      message: "GitHub's hourly limit of calls of this machine's address is used up; it resets at 11:33 UTC" }
  }
  if (path === '/accounts/github/pass' && method === 'POST' && v.pass) {
    const out = gx.started(v.pass)
    const next = out.apps.findIndex((x) => x.state === 'todo' || x.state === 'not_finished')
    return { ...out, apps: out.apps.map((x, i) => (i === next ? { ...x, state: 'not_finished' } : x)) }
  }
  if (path === '/accounts/github/pass') return v.pass ?? 'no-route'
  if (path === '/accounts/create') return v.create ? v.create(body) : 'no-route'
  if (path === '/crews/names') return { suggestions: ['Gamma', 'Sombrero', 'Bode', 'Carina'] }
  if (path === '/crews' && method === 'POST') {
    // The crew editor's save: the crew exists from now on, without an account.
    v.crews = [{ id: 'c_gamma', name: 'Gamma' }]
    v.states = [fx.STOREFRONT_WORKING, ax.VIEW_CREW_NO_ACCOUNT]
    return { crew: { schema: 1, id: 'c_gamma', name: 'Gamma', avatar_seed: 'Gamma', avatar_variant: null, agent: '', model: '', extra_prompt: '', labels: [], auto_resolve_conflicts: true, auto_merge: false, unattended: true, max_open: 3, worktree_root: '', slot_key: 'crew-c_gamma', enabled: true, paused_reason: '', created_at: NOW, retired_at: null } }
  }
  if (path === '/repos') return { repos: v.states.map((s) => ({ ...ref(s), enabled: true, permissions: { admin: true, push: true, pull: true } })) }
  // #708: Merges here waits for the yes to the factory's merger plan; Triages here makes the Triage crew.
  if (view === 'sf708on' && /^\/bindings\/[^/]+\/merger$/.test(path)) return { id: 'northwind-mobile-api', enabled: false, needs_yes: 'factory_merger' }
  if (view === 'sf708on' && path.endsWith('/factory-merger')) return fx.FACTORY_PLAN
  if (view === 'mt-708' && /^\/bindings\/[^/]+\/merger$/.test(path)) {
    return mt708Yes ? { id: 'northwind-storefront', enabled: true } : { id: 'northwind-storefront', enabled: false, needs_yes: 'factory_merger' }
  }
  if (view === 'mt-708' && /^\/bindings\/[^/]+\/triager$/.test(path)) {
    mt708Triage = true
    return { id: 'northwind-storefront', enabled: true, triage_crew: { made: 'Triage', note: null } }
  }
  if (view === 'mt-708n' && /^\/bindings\/[^/]+\/merger$/.test(path)) return { id: 'northwind-storefront', enabled: false, needs_yes: 'factory_merger' }
  if (view === 'mt-708n' && /^\/bindings\/[^/]+\/triager$/.test(path)) {
    mt708Triage = true  // triage is on; only the crew could not be made
    return { id: 'northwind-storefront', enabled: true, triage_crew: { made: null, note: 'no_triage_prompt' } }
  }
  if (view === 'mt-708n' && path.endsWith('/factory-merger')) return 'never'
  if (view === 'mt-708' && path.endsWith('/factory-merger')) {
    if (!(body as { apply?: boolean }).apply) return fx.FACTORY_PLAN
    mt708Yes = true
    return { ...fx.FACTORY_PLAN, applied: true, text: fx.FACTORY_PLAN.text.replace('applied=false', 'applied=true') }
  }
  if (path.endsWith('/factory-merger')) {
    // uf4: the merger's GitHub App was made for the built-in merger, and the plan says what it lacks.
    // uf6: factory.yml counts the approval of one of the app's own accounts, and not every login is on record.
    if (!(body as { apply?: boolean }).apply && view === 'uf6') return { ...fx.FACTORY_PLAN, summary: { ...fx.FACTORY_PLAN.summary, notes: ['accounts_not_compared', 'own_accounts_unchecked'], decides: { ...fx.FACTORY_PLAN.summary.decides, humans: ['maria.keller', 'ee-crew-gamma'], own_accounts: ['ee-crew-gamma'] } } }
    if (!(body as { apply?: boolean }).apply) return view === 'uf4' ? { ...fx.FACTORY_PLAN, summary: { ...fx.FACTORY_PLAN.summary, merger_rights: fx.MERGER_RIGHTS } } : fx.FACTORY_PLAN
    // The change is made: from now on the repository's state is the done one.
    v.states = [fx.STOREFRONT_WORKING, fx.WITH_FACTORY]
    return { ...fx.FACTORY_PLAN, applied: true, text: fx.FACTORY_PLAN.text.replace('applied=false', 'applied=true') }
  }
  if (path === '/repos/state') return { repos: v.states }
  if (MT_ROWS[view] && /^\/bindings\/[^/]+\/roles$/.test(path)) return { id: 'northwind-storefront', project: 'northwind/storefront', rows: MT_ROWS[view]() }
  const made = MT_ROWS[view] && /^\/bindings\/[^/]+\/roles\/(merger|triager|automation)\/create$/.exec(path)
  if (made) { mtMade.add(made[1]); return { id: 'northwind-storefront', project: 'northwind/storefront', rows: MT_ROWS[view]() } }
  if (MT_ROWS[view] && /^\/bindings\/[^/]+\/roles\/(merger|triager|automation)\/rotate$/.test(path)) return { id: 'northwind-storefront', project: 'northwind/storefront', rows: MT_ROWS[view]() }
  if (MT_ROWS[view] && /^\/bindings\/[^/]+\/roles\/merger\/token$/.test(path)) { mtSaved = true; return { id: 'northwind-storefront', project: 'northwind/storefront', rows: MT_ROWS[view]() } }
  // Without the fixture: 404, as a backend without the route answers.
  if (path === '/accounts' || path === '/accounts/check') return v.accounts ?? null
  // A renewal of crew Gamma's account with two other live tokens of its name the gateway could not tell apart from its own (view 11b).
  if (path === '/accounts/gl-crew-gamma/renew') {
    return { ref: 'gl-crew-gamma', expires_at: '2027-11-11', login: 'project_11_bot_gamma2', old_revoked: true, recorded: true, strays: { checked: true, found: [7, 9], held_known: false } }
  }
  // What stops if crew Gamma's account is removed (view 12).
  if (path === '/accounts/gl-crew-gamma/remove/preview') {
    return { ref: 'gl-crew-gamma', login: null, on_forge: 'revoke', stops: [{ binding: 'mobile-api', project: 'northwind/mobile-api', as: 'crew Gamma', effect: 'crew', then: 'nothing' }] }
  }
  if (path === '/forges') return { forges: { [fx.FORGE_ID]: v.forge ?? fx.FORGE } }
  if (path === '/credentials') return { credentials: v.forge ? [fx.CREDENTIALS[0]] : fx.CREDENTIALS }
  // #586: the bindings have not answered: the block is checking.
  if (path === '/bindings' && view === '586-header') return 'never'
  if (path === '/bindings') return { bindings: v.bindings }
  if (path === '/setup/check') return { roles: { problem: null, forges: {}, tokens: v.tokens ?? [] }, problems: view === 'i517' ? NO_APP_ACCOUNT : [], ok: view !== 'i517' }
  if (/^\/bindings\/[^/]+\/verify$/.test(path) && method === 'GET') return v.verify ?? null
  if (path === '/crew/wake' && method === 'POST' && view.startsWith('w568')) {
    return view === 'w568off'
      ? { status: 409, error: 'triage_off', message: 'triage is off for this repository on this gateway' }
      : { status: 409, error: 'triager_no_account', message: 'the triager has no account of its own for this repository on this gateway' }
  }
  // #662: crew Beta of this gateway holds #131 (the crew the issue's question names).
  if (path === '/crews' && view === 'c662m') return { ...ref(v.open), crews: [{ ...CREW_380, id: 'c_alpha', name: 'Alpha', avatar_seed: 'Alpha', slot_key: 'crew-c_alpha', status: 'working' }], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crew/fabric' && view === 'c662m') {
    return { schema: 1, ...ref(v.open), phases: [], items: [{ number: 129, crew_id: 'c_alpha', title: '', next: '', pr_number: 58, phase: 'awaiting-merge', timeline: [] }] }
  }
  if (path === '/crews' && view === 'c662') return { ...ref(v.open), crews: [{ ...CREW_380, id: 'c_beta', name: 'Beta', avatar_seed: 'Beta', slot_key: 'crew-c_beta', status: 'working' }], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crew/fabric' && view === 'c662') {
    return { schema: 1, ...ref(v.open), phases: [], items: [{ number: 131, crew_id: 'c_beta', title: '', next: '', pr_number: null, phase: 'awaiting-reply', timeline: [] }] }
  }
  if (path === '/crews' && (view === 'cr540' || view.startsWith('w568'))) return { ...ref(v.open), crews: [{ ...CREW_380, status: 'working' }, { ...CREW_540, status: 'idle' }], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crew' && (view === 'cr540' || view.startsWith('w568'))) return { ...CREW_380_PAGE, crew: CREW_540, counts: { open: 0 }, items: [] }
  if (path === '/crews' && view === 'cr535') return { ...ref(v.open), crews: CREWS_535, settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crew' && view === 'cr535') return { crew: CREWS_535[0], items: [], events: [], counts: { open: 0 } }
  if (path === '/crews' && view === 's584cap') return { ...ref(v.open), crews: [CREW_584], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crew' && view === 's584cap') return { crew: CREW_584, items: [], events: [], counts: { open: 0 } }
  if (path === '/crews' && view === 'cr573') return { ...ref(v.open), crews: CREWS_573, settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crew' && view === 'cr573') return { crew: CREWS_573[0], items: [], events: [], counts: { open: 0 } }
  if (path === '/crew/scope-fix' && view === 'cr573') return { was: ['tier::2'], now: ['factory', 'tier::2'], label: 'factory' }
  // #654: Homer is paused until Resume; then the page reads it resumed. Before #654 the gateway
  // gave the resumed crew a turn at once and said so (`woken`).
  if (view.startsWith('r654')) {
    const homer = resumed654 ? CREW_380 : { ...CREW_380, enabled: false, paused_reason: 'paused from the dashboard' }
    if (path === '/crew/pause' && method === 'POST') {
      resumed654 = true
      return view === 'r654-before' ? { crew: CREW_380, woken: true } : { crew: CREW_380 }
    }
    if (path === '/crews') return { ...ref(v.open), crews: [{ ...homer, status: resumed654 ? 'idle' : 'paused' }], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
    if (path === '/crew') return { ...CREW_380_PAGE, crew: homer }
  }
  if (path === '/crews' && view.startsWith('cr380')) return { ...ref(v.open), crews: [{ ...CREW_380, status: 'working' }], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crew' && view.startsWith('cr380')) return view === 'cr380' ? 'never' : CREW_380_PAGE
  if (path === '/crews') return { ...ref(v.open), crews: v.crews ?? [], settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' }, counts: {} }
  if (path === '/crews/settings') return { settings: { claim_ttl_hours: 48, needs_human_label: 'crew: needs human' } }
  // #602: what `GET /release/look` answers; a gateway before #602 has no such route.
  if (path === '/release/look' && view === 's602') {
    return { every_secs: 180, set: false, default: 180, backoff_secs: 1800, choices: [0, 120, 180, 300, 600, 1800, 3600, 21600] }
  }
  if (path === '/me') return { login: 'maria.keller' }
  if (path === '/gateway') return GATEWAY
  if (path === '/owner-requests') return view === 'i139' || view === 'i632' ? { pending: OWNER_REQUESTS, recent: [] } : { pending: [], recent: [] }
  if (path.startsWith('/owner-requests/') && path.endsWith('/approve')) {
    const url = view === 'i632' ? 'javascript:alert(1)' : 'https://gitlab.example.test/northwind/storefront/-/issues/144'
    return { ...OWNER_REQUESTS[0], state: 'done', result: { number: 144, url } }
  }
  if (path === '/release/notice' && view === 'r632') return RELEASE_632
  if (path === '/release/notice' && view === 'r692') {
    return { state: 'no_channel', checked_at: '2026-12-12T01:00:00Z', installed: 'v0.5.0', channel: null, from: null,
      error: 'This install has no update channel', update: null, first_gateway: true }
  }
  // Every other view: no look yet, so no notice above the page (an empty answer would read as one).
  if (path === '/release/notice' && !['r651', 'r651i', 'r651c'].includes(view)) return { state: 'none' }
  if (path === '/release/notice' && (view === 'r651' || view === 'r651i')) return rnx.RELEASE_651
  if (path === '/release/notice' && view === 'r651c') return { ...rnx.RELEASE_651, changed_cut: true }
  if (path === '/needs-you') return needs?.list ?? null
  if (path === '/needs-you/numbers') return needs?.numbers ?? null
  if (path === '/crews/coverage') return view === 'f512' ? MOCKUP_COVERAGE : view === 'f711' ? COVERAGE_BUSY : null
  if (path === '/issues' && view === 'n50ny' && asked.get('refresh') === '1') return 'never'
  if (path === '/issues') return { issues: needs ? nfx.openIssues(needs.untriaged) : [] }
  if (path === '/pulls') return { pulls: [] }
  if (path === '/labels') return { labels: needs ? nfx.TIER_LABELS : [] }
  if (path === '/members') return { members: [] }
  if (path === '/gitlab-groups') return { groups: [] }
  return {}
}
const realFetch = window.fetch.bind(window)
window.fetch = async (input, init) => {
  const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
  const u = new URL(url, location.origin)
  if (!u.pathname.startsWith('/api/')) return realFetch(input, init)
  asked = u.searchParams
  const sent = typeof init?.body === 'string' ? JSON.parse(init.body) as AccountBody : { binding: '' }
  const body = await (u.pathname.startsWith(API) ? answer((init?.method ?? 'GET').toUpperCase(), u.pathname.slice(API.length), sent) : {})
  if (body === 'never') return new Promise<Response>(() => undefined)
  // A gateway without the accounts routes: a 404 with no code, as the dashboard answers a route it does not have.
  if (body === 'no-route') return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } })
  const refusal = body as { status?: number; error?: string } | null
  if (refusal && typeof refusal.status === 'number' && typeof refusal.error === 'string') {
    return new Response(JSON.stringify(refusal), { status: refusal.status, headers: { 'Content-Type': 'application/json' } })
  }
  if (body === null) return new Response(JSON.stringify({ error: 'not_found' }), { status: 404, headers: { 'Content-Type': 'application/json' } })
  return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
}

// As the bundle's entry does (ee/entry.tsx). `&fork=off` leaves it out: the page as
// it reads on a release whose catalog lacks the fork's keys, without this file.
if (q.get('fork') !== 'off') layForkEnglishUnderHost()
initI18n('en')
// #347: the Graph opens focused on the end-to-end test, the last step of the route.
if (view === 'rt4') setPlaceParts({ graphFocus: 306 })
const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
// The built bundle's page, or the fork's source.
const Page: ComponentType = q.get('bundle')
  ? (await import(/* @vite-ignore */ `${location.origin}/ee-bundle/index.mjs`) as { default: ComponentType }).default
  : EeShell
/** Where the app asked the host to go (the design chat opens `/chat?sid=…`); shown to a script as `data-navigated`. */
const navigated = (to: string) => { document.documentElement.dataset.navigated = to }
createRoot(document.getElementById('root')!).render(
  <Provider store={store}>
    <MemoryRouter>
      <QueryClientProvider client={client}>
        {/* As the host mounts an app: `ee/router.tsx` navigates through this provider, with the paths the app's
            manifest names. The built bundle gets the query client the host gives an installed app; the source
            views keep the one above (no retry), as before. */}
        <AppApiProvider
          appName="issue-radar-ee" allowedApiPaths={['/api/apps/issue-radar-ee', '/api/apps/issue-radar-ee/*']} navigateFn={navigated}
          origin={q.get('bundle') ? 'external' : 'builtin'}
        >
          <div className="h-full bg-bg text-text">{setupKind ? <div className="h-full overflow-auto"><SetupPage /></div> : <Page />}</div>
        </AppApiProvider>
      </QueryClientProvider>
    </MemoryRouter>
  </Provider>,
)

/**
 * Fixtures of the GitHub pass (`GET` and `POST /accounts/github/pass`, `POST
 * /accounts/github/pass/forget`) and of the repository state around it, one per
 * view C1 to C4 of the approved accounts mockup and the cases under their frames.
 * Used by `GithubApps.test.tsx` and by the screenshot harness. Hand-written from
 * the route contract: no answer here was recorded from github.com, and none
 * carries a key, a code or a token.
 */
import type { GithubPass, PassApp } from '../apps/issue-radar-ee/ee/githubPassApi'
import type { RepoState, RepoStateItem } from '../apps/issue-radar-ee/ee/repoSetupApi'
import * as fx from './eeown-repoSetupFixtures'

export const OWNER = 'northwind-labs'
export const REPO = 'web-checkout'
export const PROJECT = `${OWNER}/${REPO}`
export const BINDING = 'northwind-labs-web-checkout'
export const REF = { owner: OWNER, repo: REPO, provider: 'github' as const, host: 'github.com' }
export const EPSILON = { id: 'c_epsilon', name: 'Epsilon' }

const item = (key: string, state: RepoStateItem['state'], detail: string, code?: string): RepoStateItem => ({ key, state, detail, ...(code ? { code } : {}) })
const YOU = item('account', 'done', 'You act as maria-keller.')
const REST = [
  item('access_check', 'wait', 'Runs when the accounts above are saved.', 'accounts_missing'),
  item('approvers', 'todo', 'Nobody yet.', 'no_approvers'),
  item('merging', 'wait', 'Off. Approved pull requests stay open. Name who approves first.', 'no_approvers'),
]
const state = (left: number, items: RepoStateItem[]): RepoState =>
  ({ host: 'github.com', owner: OWNER, repo: REPO, binding: BINDING, connected_at: null, status: 'unfinished', left, items })

/** Views C1 to C3: no account yet, crew Epsilon added. */
export const STATE_OPEN = state(5, [
  YOU, item('role_accounts', 'todo', 'No account yet for: automation, triager, merger.', 'role_account_missing'),
  item('crews', 'todo', 'Crew Epsilon is added but has no account of its own, so it cannot start.', 'crew_no_account'), ...REST,
])
/** The same repository before a crew is added. */
export const STATE_NO_CREW = state(5, [
  YOU, item('role_accounts', 'todo', 'No account yet for: automation, triager, merger.', 'role_account_missing'),
  item('crews', 'todo', 'This repository has none yet.', 'no_crew'), ...REST,
])
/** View C4: all four Apps are the accounts. */
export const STATE_DONE = state(3, [
  YOU,
  { ...item('role_accounts', 'done', 'Automation acts as northwind-ee-automation[bot], triager as northwind-ee-triager[bot], merger as northwind-ee-merger[bot].'), created_at: new Date(Date.now() - 600_000).toISOString() },
  item('crews', 'done', 'Epsilon, acting as northwind-ee-crew-epsilon[bot].'),
  item('access_check', 'todo', 'Not run yet.', 'not_run'), REST[1], REST[2],
])
/** The three role Apps are set; crew Epsilon was added afterwards. */
export const STATE_CREW_LATER = state(4, [
  YOU, STATE_DONE.items[1],
  item('crews', 'todo', 'Crew Epsilon is added but has no account of its own, so it cannot start.', 'crew_no_account'), ...REST,
])

/** View C3: the crew's App is its account already; two role Apps are installed wrongly. */
export const STATE_REFUSED = state(4, [
  YOU, item('role_accounts', 'todo', 'No account yet for: triager, merger.', 'role_account_missing'),
  item('crews', 'done', 'Epsilon, acting as northwind-ee-crew-epsilon[bot].'), ...REST,
])

export const GITHUB_BINDING = fx.binding(BINDING, PROJECT)
export const GITHUB_BINDING_REFUSED = { ...fx.binding(BINDING, PROJECT, { crews: { [EPSILON.id]: 'gh-crew-epsilon' } }), roles: { automation: 'gh-automation' } }
export const GITHUB_BINDING_DONE = { ...GITHUB_BINDING, roles: { automation: 'gh-automation', triager: 'gh-triager', merger: 'gh-merger' } }

const app = (role: PassApp['role'], name: string, permissions: string, more: Partial<PassApp> = {}): PassApp => ({ role, name, permissions, state: 'todo', ...more })
const slug = (name: string) => ({ login: `${name}[bot]`, install_url: `https://github.com/apps/${name}/installations/new`, settings_url: `https://github.com/organizations/${OWNER}/settings/apps/${name}` })

const AUTOMATION = app('automation', 'northwind-ee-automation', 'Issues: Read-only · Pull requests: Read-only · Contents: Read-only · Checks: Read-only · Actions: Read-only')
const TRIAGER = app('triager', 'northwind-ee-triager', 'Issues: Read and write')
const MERGER = app('merger', 'northwind-ee-merger', 'Contents: Read and write · Pull requests: Read and write · Issues: Read and write · Workflows: Read and write · Checks: Read-only · Commit statuses: Read-only')
const CREW = app('crew', 'northwind-ee-crew-epsilon', 'Contents: Read and write · Pull requests: Read and write · Issues: Read and write', { crew: EPSILON })

const pass = (apps: PassApp[]): GithubPass =>
  ({ binding: BINDING, total: apps.length, created: apps.filter((a) => !['todo', 'not_finished'].includes(a.state)).length, apps })
const ready = (a: PassApp): PassApp => ({ ...a, state: 'ready', ...slug(a.name), at: new Date(Date.now() - 600_000).toISOString() })
const waiting = (a: PassApp): PassApp => ({ ...a, state: 'waiting_install', ...slug(a.name) })

/** View C1: nothing created yet. */
export const PASS_C1 = pass([AUTOMATION, TRIAGER, MERGER, CREW])
/** View C2: two created, the triager's waits for its install. */
export const PASS_C2 = pass([ready(AUTOMATION), waiting(TRIAGER), MERGER, CREW])
/** View C3: all created, two installs refused. */
export const PASS_C3 = pass([
  ready(AUTOMATION),
  { ...TRIAGER, state: 'refused_all_repos', ...slug(TRIAGER.name) },
  { ...MERGER, state: 'refused_other_repo', ...slug(MERGER.name), other_repos: [`${OWNER}/docs-site`] },
  ready(CREW),
])
/** View C4, as the pass sees it. */
export const PASS_C4 = pass([ready(AUTOMATION), ready(TRIAGER), ready(MERGER), ready(CREW)])
/** Under C2: the person came back without pressing "Create GitHub App". */
export const PASS_NOT_FINISHED = pass([ready(AUTOMATION), { ...TRIAGER, state: 'not_finished' }, MERGER, CREW])
/** Under C2: the App exists on GitHub and cannot be used here. */
export const passKeyLost = (problem: string, withSettings = true): GithubPass =>
  pass([ready(AUTOMATION), { ...TRIAGER, state: 'key_lost', problem, apps_url: APPS_URL, ...(withSettings ? slug(TRIAGER.name) : {}) }, MERGER, CREW])
/** The owner's list of Apps on GitHub, as the gateway gives it with every lost key. */
export const APPS_URL = `https://github.com/organizations/${OWNER}/settings/apps`
/** Under C3: an owner of the organization has to approve; and two repositories selected. */
export const PASS_OWNER = pass([ready(AUTOMATION), { ...TRIAGER, state: 'waiting_owner', ...slug(TRIAGER.name) }, MERGER, CREW])
export const PASS_TWO_REPOS = pass([
  ready(AUTOMATION), ready(TRIAGER),
  { ...MERGER, state: 'refused_other_repo', ...slug(MERGER.name), other_repos: [REPO, 'docs-site'] }, ready(CREW),
])
/** No crew yet: three Apps. */
export const PASS_THREE = pass([AUTOMATION, TRIAGER, MERGER])
/** A crew added after the three role Apps were set: its App alone is left. */
export const PASS_CREW_LATER = pass([ready(AUTOMATION), ready(TRIAGER), ready(MERGER), CREW])

/** What a start answers: the pass, and the form for the next App. Nothing in it is a secret. */
export const started = (p: GithubPass, state = 'st_1'): GithubPass => ({
  ...p,
  next: {
    action: `https://github.com/organizations/${OWNER}/settings/apps/new?state=${state}`,
    manifest: JSON.stringify({ name: p.apps.find((a) => a.state === 'todo' || a.state === 'not_finished')?.name, public: false, default_events: [] }),
    state,
  },
})

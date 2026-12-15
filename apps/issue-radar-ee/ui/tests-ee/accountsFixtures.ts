/**
 * Fixtures of the accounts routes (`POST /accounts/plan`, `POST /accounts/create`,
 * and what `GET /repos/state` adds for created accounts), one per view of the
 * approved accounts mockup. Used by `RepoSetup.test.tsx` and by the screenshot
 * harness. Hand-written from the route contract: no answer here was recorded from
 * a real code host, and none carries a token.
 */
import type { AccountsPlan, CreatedAccount, PlanAccount } from '../apps/issue-radar-ee/ee/accountsApi'
import type { RepoState } from '../apps/issue-radar-ee/ee/repoSetupApi'
import * as fx from './eeown-repoSetupFixtures'

export const EXPIRES = '2027-11-11'
const ME = { login: 'maria.keller', access: 'Owner' }

const account = (role: PlanAccount['role'], name: string, access: string, scopes = ['api'], exists = false): PlanAccount => ({ role, name, access, scopes, exists })
export const ROLE_ACCOUNTS: PlanAccount[] = [
  account('automation', 'ee-automation', 'Developer'), account('triager', 'ee-triager', 'Reporter'), account('merger', 'ee-merger', 'Maintainer'),
]

/** View 01: the person owns the group, so three group tokens can be made. `exists` marks the ones already there. */
export const planGroup = (exists: string[] = []): AccountsPlan => ({
  can_create: true, as: ME, scope: 'group', scoped_to: 'northwind', expires_at: EXPIRES,
  accounts: ROLE_ACCOUNTS.map((a) => ({ ...a, exists: exists.includes(a.role) })),
})
/** Under view 02: Maintainer of the project, not Owner of the group. */
export const PLAN_PROJECT: AccountsPlan = { ...planGroup(), as: { login: 'maria.keller', access: 'Maintainer' }, scope: 'project', scoped_to: 'northwind/storefront' }
/** View 02 and the reasons under it. The real plan sends `as` with the person's real role
 * whenever it read it (null for no role at all), and no `as` when the refusal came first. */
export const planCannot = (reason: string, as?: AccountsPlan['as']): AccountsPlan => ({ can_create: false, reason, ...(as ? { as } : {}), accounts: ROLE_ACCOUNTS })
export const PLAN_DEVELOPER = planCannot('not_maintainer', { login: 'maria.keller', access: 'Developer' })

const GAMMA = { id: 'c_gamma', name: 'Gamma' }
/** View 14: one project token for crew Gamma in the second repository. */
export const PLAN_CREW_GAMMA: AccountsPlan = {
  can_create: true, as: ME, scope: 'project', scoped_to: 'northwind/mobile-api', expires_at: EXPIRES,
  accounts: [{ ...account('crew', 'ee-crew-gamma', 'Developer', ['api', 'write_repository']), crew: GAMMA }],
}
export const PLAN_CREW_CANNOT: AccountsPlan = { can_create: false, reason: 'not_maintainer', as: { login: 'maria.keller', access: 'Developer' }, accounts: PLAN_CREW_GAMMA.accounts }

/** The real route's refusals before it knows the person: no `as`, and for a code host
 * that is not GitLab no accounts either. */
export const PLAN_UNKNOWN: AccountsPlan = { can_create: false, reason: 'unknown', accounts: ROLE_ACCOUNTS }
export const PLAN_NOT_GITLAB: AccountsPlan = { can_create: false, reason: 'forge_unsupported', accounts: [] }

/** What `POST /accounts/create` answers: names and dates, never the token. `login` is
 * null when the check after the create failed (the account stays). */
export const created = (a: PlanAccount, expires_at = EXPIRES, login: string | null = `group_42_bot_${a.name}`): CreatedAccount => ({
  ref: `gitlab-example-com-${a.crew ? `crew-${a.crew.name.toLowerCase()}` : a.role}`, role: a.role, ...(a.crew ? { crew: a.crew } : {}),
  login, name: a.name, kind: a.crew ? 'project-token' : 'group-token', scoped_to: a.crew ? 'northwind/mobile-api' : 'northwind', expires_at,
})

/** View 05: the code host could not be reached while the gateway read the plan for the
 * merger's create, so it is KNOWN that nothing was made (`made: "no"`). */
export const MERGER_TIMEOUT = { status: 502, error: 'forge_error', message: 'cannot reach gitlab.example.com (TimeoutError)', made: 'no' }
/** The create call itself got no answer, or a 5xx: the token may exist (`made: "unknown"`). */
export const MERGER_NO_ANSWER = { status: 502, error: 'forge_error', made: 'unknown', message: 'gitlab.example.com: no answer (TimeoutError). Nothing was stored here. If gitlab.example.com did create ee-automation, revoke it there under Settings → Access tokens' }
export const MERGER_5XX = { status: 502, error: 'forge_error', made: 'unknown', message: 'gitlab.example.com answered HTTP 504. Nothing was stored here. If gitlab.example.com did create ee-merger, revoke it there under Settings → Access tokens' }
/** The other refusals of the real create, with the status and words it answers. */
export const CREATE_REFUSALS: Record<string, { status: number; error: string; message: string; reason?: string; detail?: string }> = {
  credential_rejected: { status: 400, error: 'credential_rejected', message: 'gitlab.example.com refused your access token (HTTP 401)' },
  credential_unreadable: { status: 400, error: 'credential_unreadable', message: 'gitlab-example-com-merger could not be checked (CredentialError); replace it' },
  config_invalid: { status: 409, error: 'config_invalid', message: 'the accounts of this repository changed meanwhile; try again' },
  crew_not_found: { status: 404, error: 'crew_not_found', message: 'crew must be the id of a crew of this repository' },
  binding_not_found: { status: 404, error: 'binding_not_found', message: "binding must name a connected repository's binding" },
  // No secrets vault for the merger: the same code as an unreadable account, with status 409.
  no_vault: { status: 409, error: 'credential_unreadable', message: "this Kiro Crew has no secrets vault to keep the merger's token in, so the merger is not created here; create its token on GitLab and paste it" },
  // GitLab itself refused the create: `unknown`, with its own sentence. Status and words as a live
  // GitLab answered a Developer (the stand run of the accounts plan, task T1).
  refused_by_gitlab: { status: 409, error: 'account_create_refused', reason: 'unknown', message: 'gitlab.example.com refused to create ee-automation (HTTP 400)', detail: 'User does not have permission to create group access token' },
}

const item = (key: string, state: RepoState['items'][number]['state'], detail: string, code?: string) => ({ key, state, detail, ...(code ? { code } : {}) })

/** View 04: the three accounts were created by the app; the crew is next. */
export const viewCreated = (createdAt: string): RepoState => ({
  ...fx.VIEW2, left: 4,
  items: fx.VIEW2.items.map((i) => (i.key === 'role_accounts'
    // The sentence the real state writes right after the creates (no login is read yet).
    ? { ...item('role_accounts', 'done', 'Automation, triager and merger each have an account.'), shared_with: null, created_at: createdAt, expires_at: EXPIRES }
    : i.key === 'access_check' ? item('access_check', 'todo', 'Not run yet.', 'not_run') : i)),
})

/** View 14: a second repository whose crew has no account yet. */
export const VIEW_CREW_NO_ACCOUNT: RepoState = {
  ...fx.VIEW8,
  items: fx.VIEW8.items.map((i) => (i.key === 'crews'
    ? item('crews', 'todo', 'Crew Gamma is added but has no account of its own, so it cannot start.', 'crew_no_account')
    : i.key === 'access_check' ? item('access_check', 'wait', 'Runs when the accounts above are saved.', 'accounts_missing') : i)),
}

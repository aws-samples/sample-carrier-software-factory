/**
 * Issue Radar EE (#40): the setup page, the steps panel and their API calls.
 *
 *   - SetupPage   — problems as a sentence and a fix; shims; code host; a role's
 *                   token and GitHub App stored once and cleared; inputs checked
 *                   before anything is sent; binding verify problems.
 *   - StepsPanel  — last run, Run now, run log, "not available" on a 404 route.
 *   - eeSetupApi  — same-origin JSON writes, the secret only in the request body.
 *   - EeShell     — the setup page, opened from Settings and on an empty gateway.
 *   - GatewayBlock — this gateway's triager and merger switches (T22).
 */
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import type { BindingVerify, Forge, SetupCheck, Step } from '../apps/issue-radar-ee/ee/setupTypes'

const setup = {
  check: vi.fn(), shims: vi.fn(), installShims: vi.fn(), forges: vi.fn(), putForge: vi.fn(),
  credentials: vi.fn(), storeSecret: vi.fn(), putGithubApp: vi.fn(), verifyCredential: vi.fn(),
  bindings: vi.fn(), putBinding: vi.fn(), verifyBinding: vi.fn(), deleteCredential: vi.fn(),
  steps: vi.fn(), runStep: vi.fn(), stepRuns: vi.fn(), gateway: vi.fn(), setGateway: vi.fn(),
}
const api = { crews: vi.fn(), actingAs: vi.fn(), repos: vi.fn(), wakeCrew: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  issueRadarApi: api,
  eeSetupApi: setup,
}))
vi.mock('../apps/issue-radar-ee/IssueRadarPage', () => ({ default: () => <div data-testid="upstream-page" /> }))
// #80: the shell's "New product on the factory" navigates through the host (tests-ee/FactoryStart.test.tsx).
vi.mock('@kirocrew/app-sdk', async (importOriginal) => ({ ...(await importOriginal<typeof import('@kirocrew/app-sdk')>()), useNavigate: () => vi.fn() }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const SetupModule = await import('../apps/issue-radar-ee/ee/SetupPage')
const SetupPage = SetupModule.default
const { checkSecretForm, bindingRepoRef, forgeIdFor, accessName, refTakenBy, pickable, vaultNameFor, ForgeGatePanel } = SetupModule
const StepsModule = await import('../apps/issue-radar-ee/ee/StepsPanel')
const StepsPanel = StepsModule.default
const { problemCopy, knownProblemCodes, roleGuide, howToMatrix, gateHowTo } = await import('../apps/issue-radar-ee/ee/setupCopy')
const {
  ACCOUNT_STATE, CREATE_COPY, CREATE_ROW_WORD, accountDate, accountLevel, cannotCreateCopy, createFailureCopy, createOneButton, createSentence, forgeSaidCopy,
  createdLineCopy, creatingTitle, crewCreateSentence, missingAccountCopy, partlyCreatedTitle, pasteOneInstead, removeStopsCopy, shorterExpiryCopy,
} = await import('../apps/issue-radar-ee/ee/setupCopy')
const { actingAsText } = await import('../apps/issue-radar-ee/ee/ActingAsLine')
const EeShell = (await import('../apps/issue-radar-ee/ee/EeShell')).default
const { FACTORY_CHOICE, FACTORY_CONFIGURE, FACTORY_START, factoryStartApi } = await import('../apps/issue-radar-ee/ee/factoryStart')
const { resetGithubReturn } = await import('../apps/issue-radar-ee/ee/githubReturn')
const { openSetup } = await import('../apps/issue-radar-ee/ee/openSetup')
const WakeNowButton = (await import('../apps/issue-radar-ee/ee/WakeNowButton')).default
const real = await vi.importActual<typeof import('../apps/issue-radar-ee/api')>('../apps/issue-radar-ee/api')

const TOKEN = 'glpat-SECRETVALUE1234567890'

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

const EMPTY_CHECK: SetupCheck = {
  core: { version: '0.12.0', install: 'pipx', agent_routes: true, core_patch: 'applied' },
  app: { trusted: true, version: '0.1.0' },
  tools: { git: '/usr/bin/git', git_version: '2.39.5', glab: '/opt/homebrew/bin/glab', gh: null },
  shims: { available: true, installed: false, first_on_path: false },
  roles: { problem: null, forges: {} },
  problems: [{ code: 'shims_not_installed', message: 'POST /shims/install' }, { code: 'app_untrusted', message: 'issue-radar-ee is not in agent.apps_trusted' }],
  ok: false,
}
const FORGE: Forge = { kind: 'gitlab', host: 'gitlab.example.test', roles: {}, fallback: 'none' }

function emptyGateway(forges: Record<string, Forge> = {}) {
  setup.check.mockResolvedValue(EMPTY_CHECK)
  setup.shims.mockResolvedValue(EMPTY_CHECK.shims)
  setup.forges.mockResolvedValue({ forges })
  setup.credentials.mockResolvedValue({ credentials: [] })
  setup.bindings.mockResolvedValue({ bindings: [] })
  setup.steps.mockResolvedValue({ steps: [] })
  setup.gateway.mockResolvedValue({ merges: 0, problem: null })
}

beforeEach(() => {
  for (const f of [...Object.values(setup), ...Object.values(api)]) f.mockReset()
  resetGithubReturn()
})

describe('setup copy', () => {
  it('turns every code the routes answer into a sentence and a fix', () => {
    const codes = [
      'agent_routes_missing', 'crew_channel_missing', 'core_patch_mixed', 'core_patch_unknown', 'core_restart_pending', 'agent_not_ready', 'no_binding', 'app_untrusted', 'git_missing', 'glab_missing', 'gh_missing', 'git_too_old', 'shims_stale', 'shims_unavailable',
      'shims_not_installed', 'shims_not_first', 'shims_not_first_in_login_shell', 'roles_invalid', 'roles_policy',
      'automation_missing', 'owner_login', 'credential_not_found', 'credential_unreadable', 'credential_mode',
      'credential_rejected', 'credential_not_for_forge', 'credential_in_use', 'forge_error', 'forge_unsupported',
      'forge_required', 'config_invalid', 'unverified', 'role_too_privileged', 'role_cannot_label',
      'merger_cannot_merge', 'branch_unprotected', 'automation_can_push', 'role_login_shared', 'operator_login_shared', 'merger_secret_crew_readable', 'merger_not_on_gateway',
      'step_busy', 'triage_off', 'triager_no_account', 'merger_no_account', 'gateway_switches_invalid', 'gateway_stopped', 'merger_no_humans', 'head_mismatch', 'rules_missing', 'unverified_app', 'not_json',
      'forge_not_found', 'binding_not_found', 'binding_in_use', 'credential_kind_refused', 'tracker_unsupported',
      'shim_install_failed', 'owner_only', 'json_required', 'bad_request', 'step_not_found',
      'forge_gate_missing', 'forge_gate_unavailable', 'forge_gate_unverified', 'merger_secret_missing',
    ]
    for (const c of codes) {
      expect(knownProblemCodes()).toContain(c)
      const copy = problemCopy(c)
      expect(copy.title.length).toBeGreaterThan(10)
      expect(copy.fix.length).toBeGreaterThan(5)
    }
  })

  it('names the host in the fix and still reads for an unknown code', () => {
    expect(problemCopy('forge_unsupported', 'gitlab.stand.test').fix).toContain('["gitlab.stand.test"]')
    expect(problemCopy('no_such_code').title).toBe('Problem: no_such_code.')
    expect(problemCopy('').title).toBe('The gateway answered with an error.')
    expect(problemCopy('issue-radar is disabled').fix).toContain('kirocrew app enable issue-radar-ee')
  })

  it('tells what to create on each forge', () => {
    expect(roleGuide('gitlab', 'merger', 'gl.test').steps.join(' ')).toContain('Allowed to merge')
    expect(roleGuide('gitlab', 'crew', 'gl.test').steps.join(' ')).toContain('`write_repository`')
    expect(roleGuide('gitlab', 'operator', 'gl.test').steps.join(' ')).toContain('https://gl.test/-/user_settings/personal_access_tokens')
    expect(roleGuide('github', 'merger', 'github.com').steps.join(' ')).toContain('Contents: Read and write')
    expect(roleGuide('github', 'automation', 'github.com').app).toBe(true)
    // T21/T22: automation needs no push rights; agents cannot push as it.
    expect(roleGuide('github', 'automation', 'github.com').steps.join(' ')).toContain('Contents: Read-only')
    expect(roleGuide('github', 'automation', 'github.com').steps.join(' ')).not.toContain('Contents: Read and write')
    expect(roleGuide('gitlab', 'automation', 'gl.test').steps.join(' ')).toContain('agents cannot push or open merge requests as it')
  })

  it('gives the GitLab merger its role per edition, as step 7 needs it (T18c)', () => {
    const g = roleGuide('gitlab', 'merger', 'gl.test').variants.find((x) => x.id === 'group')!
    expect(g.summary).toContain('Role Maintainer on GitLab Free / Community Edition, Developer on Premium / Ultimate')
    const steps = g.steps.join(' ')
    expect(steps).toContain('GitLab Free / Community Edition: role Maintainer')
    expect(steps).toContain('GitLab Premium / Ultimate: role Developer instead')
    expect(steps).toContain('"Allowed to merge" = the merger\'s bot user only')
  })

  it('leads machine roles to access tokens and Apps, without admin rights (T10b)', () => {
    const v = (k: 'gitlab' | 'github', r: Parameters<typeof roleGuide>[1], id: string) =>
      roleGuide(k, r, 'gl.test').variants.find((x) => x.id === id)!.steps.join(' ')
    for (const [r, level] of [['automation', 'Developer'], ['crew', 'Developer'], ['triager', 'Reporter'], ['merger', 'Maintainer']] as const) {
      expect(roleGuide('gitlab', r, 'gl.test').variants.map((x) => x.id)).toEqual(['group', 'project', 'user'])
      const group = v('gitlab', r, 'group')
      expect(group).toContain('Settings → Access tokens')
      expect(group).toContain('Owner role')
      expect(group).toContain(`Role: ${level}`)
      expect(group).toContain('`api`')
      expect(group).toContain('group_<id>_bot_')
      expect(v('gitlab', r, 'project')).toContain('cannot reach any other project')
      expect(v('gitlab', r, 'user')).toContain('Admin area → Users')
      expect(roleGuide('gitlab', r, 'gl.test').account).toContain('access token')
    }
    expect(roleGuide('gitlab', 'operator', 'gl.test').steps.join(' ')).toContain('own GitLab account')
    expect(roleGuide('gitlab', 'operator', 'gl.test').steps.join(' ')).toContain('only approvals by people')
    for (const r of ['automation', 'triager', 'merger', 'crew'] as const) {
      const g = roleGuide('github', r, 'github.com')
      expect(g.app).toBe(true)
      expect(g.account).toContain('GitHub App')
      expect(g.variants.map((x) => [x.id, x.form])).toEqual([['app', 'app'], ['token', 'token']])
      expect(v('github', r, 'token')).toContain('second GitHub account')
    }
    expect(roleGuide('github', 'operator', 'github.com').steps.join(' ')).toContain('only approvals by people')
    for (const k of ['gitlab', 'github'] as const) expect(roleGuide(k, 'operator', 'h').note?.line).toMatch(/Developer|Write/)
    for (const c of ['token_expiring', 'token_expired', 'operator_privileged', 'app_refused', 'app_not_installed',
      'app_key_invalid', 'app_repo_missing', 'repo_not_visible', 'github_app_unsupported']) expect(knownProblemCodes()).toContain(c)
  })

  it('leads a GitHub App newcomer through every click and value (T10b)', () => {
    for (const r of ['automation', 'triager', 'merger', 'crew'] as const) {
      const app = roleGuide('github', r, 'github.com').variants[0].steps.join(' ')
      for (const want of ['https://github.com/settings/apps/new', 'Developer settings → GitHub Apps → New GitHub App',
        'GitHub App name:', 'Homepage URL', 'untick Active', 'Repository permissions:', 'Only on this account',
        'Create GitHub App', 'App ID', 'Generate a private key', '.pem', 'Install App', 'Only select repositories',
        '/installations/<number>', 'Installation ID', 'Verify']) expect(app).toContain(want)
    }
    expect(roleGuide('github', 'merger', 'github.com').steps.join(' ')).toContain('CODEOWNERS')
    expect(roleGuide('github', 'triager', 'github.com').steps.join(' ')).toContain('Issues: Read and write · Contents: Read-only')
  })

  it('has a how-to for every step, forge and variant, symmetric across forges (T10b)', () => {
    const rows = howToMatrix()
    for (const row of rows) {
      expect(row.steps.length, `${row.step} ${row.forge} ${row.variant}`).toBeGreaterThan(0)
      for (const line of row.steps) expect(line.length).toBeGreaterThan(10)
    }
    const keys = (f: string) => rows.filter((r) => r.forge === f).map((r) => r.step).filter((x, i, a) => a.indexOf(x) === i).sort()
    expect(keys('github')).toEqual(keys('gitlab'))
    for (const step of ['single-login', 'check', 'gateway', 'shims', 'forge', 'repository', 'crews', 'verify', 'acting', 'steps',
      'role:operator', 'role:automation', 'role:triager', 'role:merger', 'role:crew', 'role:operator:note']) {
      for (const f of ['gitlab', 'github']) expect(rows.some((r) => r.step === step && r.forge === f), `${step} ${f}`).toBe(true)
    }
  })
})

/** The texts of the approved accounts mockup (views 01 to 05, 12 to 14), word for word. */
describe('accounts copy: created for you', () => {
  const GROUP = { scope: 'group' as const, scopedTo: 'northwind', login: 'maria.keller', access: 'Owner', expiresAt: '2027-11-11' }
  const PROJECT = { scope: 'project' as const, scopedTo: 'northwind/storefront', login: 'maria.keller', access: 'Maintainer', expiresAt: '2027-11-11' }
  const MERGER = { role: 'merger' as const }

  it('says what is created, where, with whose rights and until when (view 01)', () => {
    expect(createSentence(3, GROUP)).toBe("Three group access tokens in the group northwind, made with your account (maria.keller, Owner). They work for every repository of that group and expire on Nov 11, 2027. Each token goes from GitLab straight into this machine's storage and is never shown.")
    expect(createSentence(3, PROJECT)).toContain('Three project access tokens in northwind/storefront, made with your account (maria.keller, Maintainer). They work for this repository only and expire on Nov 11, 2027.')
    expect(createSentence(1, PROJECT)).toBe("One project access token in northwind/storefront, made with your account (maria.keller, Maintainer). It works for this repository only and expires on Nov 11, 2027. The token goes from GitLab straight into this machine's storage and is never shown.")
    expect(CREATE_COPY.button).toBe('Create the accounts for me')
    expect(CREATE_COPY.pasteAll).toBe('I already have tokens: paste them instead')
    expect(accountLevel('Developer', ['api'])).toBe('Developer, scope api')
    expect(accountLevel('Developer', ['api', 'write_repository'])).toBe('Developer, scopes api and write_repository')
    // A date is a day: it reads the same in every time zone.
    expect(accountDate('2027-11-11')).toBe('Nov 11, 2027')
    expect(accountDate('soon')).toBe('soon')
  })

  it('gives each reason the paste fields stay its own sentence (view 02)', () => {
    const ctx = { project: 'northwind/storefront', count: 3, login: 'maria.keller' }
    const title = 'These accounts cannot be created for you here.'
    expect(cannotCreateCopy('not_maintainer', { ...ctx, access: 'Developer' })).toEqual({
      title, fix: 'Your account maria.keller is a Developer in northwind/storefront, and GitLab lets only a Maintainer or an Owner create access tokens. Ask one of them to create the three tokens, then paste them below.',
    })
    expect(cannotCreateCopy('not_maintainer', ctx)?.fix).toContain('Your account maria.keller is not a Maintainer or an Owner in northwind/storefront')
    expect(cannotCreateCopy('plan_has_no_tokens', ctx)?.fix).toBe('The group northwind is on the GitLab.com Free plan, which has no group or project access tokens. Use a separate GitLab user for each account and paste its token below.')
    expect(cannotCreateCopy('tokens_disabled', ctx)?.fix).toBe('The group northwind does not allow new access tokens (a setting of its Owner). Ask the Owner to allow them or to create the three tokens, then paste them below.')
    expect(cannotCreateCopy('operator_not_a_person', ctx)?.fix).toBe('You connected with an access token of a bot, not with your own account. GitLab does not let one access token create another. Replace it with your personal access token under "Your account", or paste the three tokens below.')
    // A token without the scope: the person makes the accounts by hand; nothing asks them to store a wider token.
    const scope = cannotCreateCopy('token_scope', ctx)
    expect(scope?.fix).toBe('Your access token may not create access tokens: it does not have the api scope. Create the three tokens on GitLab yourself, then paste them below.')
    for (const reason of ['unknown', 'something_new', undefined]) {
      const c = cannotCreateCopy(reason, ctx)
      expect(c?.title).toBe(title)
      expect(c?.fix).toContain('paste them below')
    }
    // One account (a crew's): the same reasons in the singular.
    const one = cannotCreateCopy('tokens_disabled', { ...ctx, count: 1 })
    expect(one?.title).toBe('This account cannot be created for you here.')
    expect(one?.fix).toContain('create the token, then paste it below')
    // GitHub Apps are not made this way: no box.
    expect(cannotCreateCopy('forge_unsupported', ctx)).toBeNull()
  })

  it('names the progress of each account (views 03 and 05)', () => {
    expect(creatingTitle(1, 3)).toBe('Creating the accounts: 1 of 3')
    expect(CREATE_COPY.stay).toBe('Stay on this page. This takes a few seconds.')
    expect(CREATE_ROW_WORD).toMatchObject({ done: 'created and stored', creating: 'creating…', next: 'next', failed: 'not created' })
    expect(partlyCreatedTitle(2, 3)).toBe('Two of three accounts are created')
    expect(partlyCreatedTitle(1, 3)).toBe('One of three accounts is created')
    expect(missingAccountCopy(MERGER)).toBe('The merger is missing. Nothing is merged without it.')
    expect(createOneButton(MERGER)).toBe('Create the merger account')
    expect(pasteOneInstead(MERGER)).toBe('Paste a merger token instead')
    expect(pasteOneInstead({ role: 'automation' })).toBe('Paste an automation token instead')
  })

  it('says for each failure what happened and what is left on GitLab (view 05)', () => {
    const ctx = { project: 'northwind/storefront' }
    // "Nothing was left" only when the route says nothing was made, and only about this try: GitLab keeps
    // listing revoked tokens and makes a second one under a name that exists, so "no such token exists" is never said.
    expect(createFailureCopy('forge_error', MERGER, { ...ctx, made: 'no' })).toEqual({
      title: "GitLab did not answer while the merger's account was being created.",
      fix: 'GitLab made no merger token this time, so nothing was left half-made. Try again in a moment.',
    })
    // "unknown" (and no field, from an older gateway): the token may exist; the one to revoke is the active one created just now.
    for (const made of [undefined, 'unknown']) {
      expect(createFailureCopy('forge_error', MERGER, { ...ctx, made, name: 'ee-merger' })).toEqual({
        title: "GitLab did not answer, or answered with an error, while the merger's account was being created.",
        fix: 'Nothing was stored here, but GitLab may have made the token. If GitLab lists an active token named ee-merger created just now (Settings → Access tokens), revoke it, then try again.',
      })
    }
    // Never "GitLab refused": the gateway's own plan refuses before GitLab is asked.
    const refused = createFailureCopy('account_create_refused', MERGER, { ...ctx, reason: 'not_maintainer' })
    expect(refused.title).toBe("The merger's account could not be created.")
    expect(refused.fix).toBe('Your account may not create access tokens there: that takes a Maintainer or an Owner. Ask an Owner of northwind to create it, or paste a merger token.')
    const why = (reason?: string) => createFailureCopy('account_create_refused', MERGER, { ...ctx, reason }).fix
    expect(why('plan_has_no_tokens')).toBe('The group northwind is on the GitLab.com Free plan, which has no group or project access tokens. Use a separate GitLab user and paste a merger token.')
    expect(why('tokens_disabled')).toBe('The group northwind does not allow new access tokens (a setting of its Owner). Ask the Owner to allow them, or paste a merger token.')
    expect(why('operator_not_a_person')).toBe('You connected with an access token of a bot, and GitLab does not let one access token create another. Paste a merger token.')
    expect(why('token_scope')).toBe('Your access token does not have the api scope. Create the token on GitLab yourself and paste it.')
    // A reason GitLab did not give (no secrets vault for the merger is one): not "GitLab refused".
    for (const reason of ['unknown', 'token_scope', 'operator_not_a_person', 'plan_has_no_tokens', 'tokens_disabled', undefined]) {
      expect(createFailureCopy('account_create_refused', MERGER, { ...ctx, reason }).title).toBe("The merger's account could not be created.")
    }
    for (const reason of ['unknown', undefined]) expect(why(reason)).toBe('Details say why. You can also paste a merger token.')
    // A refusal with no name of its own that carries GitLab's sentence: the page points at it, and shows it as one plain line.
    expect(createFailureCopy('account_create_refused', MERGER, { ...ctx, reason: 'unknown', detail: 'User does not have permission to create group access token' }).fix)
      .toBe("GitLab's answer is below. You can also paste a merger token.")
    expect(forgeSaidCopy('User does not have permission to create group access token')).toBe("GitLab's answer: User does not have permission to create group access token")
    expect(forgeSaidCopy('  two\n lines\tof   text ')).toBe("GitLab's answer: two lines of text")
    const long = forgeSaidCopy('x'.repeat(900))
    expect(long).toHaveLength("GitLab's answer: ".length + 301)
    expect(long.endsWith('…')).toBe(true)
    for (const none of [undefined, '', '   ']) expect(forgeSaidCopy(none)).toBe('')
    // A sentence of blanks only is no sentence: the page does not point at an empty line.
    expect(createFailureCopy('account_create_refused', MERGER, { ...ctx, reason: 'unknown', detail: ' \n ' }).fix).toBe('Details say why. You can also paste a merger token.')
    // The other refusals of the create route, each in words.
    const other = (code: string) => createFailureCopy(code, MERGER, ctx)
    for (const code of ['credential_rejected', 'credential_unreadable', 'config_invalid', 'crew_not_found', 'binding_not_found']) {
      expect(other(code).title, code).toBe("The merger's account was not created.")
    }
    expect(other('credential_rejected').fix).toBe('GitLab refused an access token this needs. Details say which: replace your own under "Your account", or paste a merger token.')
    expect(other('credential_unreadable').fix).toBe('An access token stored on this machine could not be read. Details name it: store it again, or paste a merger token.')
    // The same code with status 409: this gateway has no secrets vault for the merger. Not GitLab's refusal.
    expect(createFailureCopy('credential_unreadable', MERGER, { ...ctx, status: 409 })).toEqual({
      title: "The merger's account was not created.",
      fix: "This Kiro Crew has no secrets vault to keep the merger's token in, so it is not created here. Create the token on GitLab and paste it.",
    })
    expect(other('config_invalid').fix).toBe('The setup data of this gateway did not allow it. Details say why: if the accounts of this repository changed meanwhile, try again.')
    expect(other('crew_not_found').fix).toBe('This crew is not in this repository any more. Reload the page.')
    expect(other('binding_not_found').fix).toBe('This repository is not connected any more. Reload the page.')
    expect(createFailureCopy('account_not_stored', MERGER, { ...ctx, revoked: true })).toEqual({
      title: "The merger's token was created but could not be stored.",
      // After a revoke GitLab still lists the token (inactive) and keeps its bot user: "no working token", never "nothing".
      fix: "Kiro Crew's secrets vault did not take it, so the token was revoked on GitLab again: no working token is left there. Open Settings → Secrets, then try again.",
    })
    // Only the merger's token goes to the vault.
    const triager = createFailureCopy('account_not_stored', { role: 'triager' }, { ...ctx, revoked: true }).fix
    expect(triager).toBe("This machine's storage did not take it, so the token was revoked on GitLab again: no working token is left there. Try again.")
    // Not revoked: a working token is still there. Several tokens can carry one name, so the one meant is active and new.
    expect(createFailureCopy('account_not_stored', MERGER, { ...ctx, revoked: false, name: 'ee-merger' }).fix)
      .toBe('It could not be revoked on GitLab either, so a working token is still there. Revoke the active access token named ee-merger created just now on GitLab (Settings → Access tokens), then try again.')
    // The answer does not say whether it was revoked: no claim either way.
    expect(createFailureCopy('account_not_stored', MERGER, { ...ctx, name: 'ee-merger' }).fix)
      .toBe('It may still work on GitLab. Look there for an active access token named ee-merger created just now (Settings → Access tokens) and revoke it, then try again.')
    const crew = createFailureCopy('forge_error', { role: 'crew', crewName: 'Gamma' }, { ...ctx, made: 'no' })
    expect(crew.title).toBe("GitLab did not answer while crew Gamma's account was being created.")
    expect(crew.fix).toBe('GitLab made no token for crew Gamma this time, so nothing was left half-made. Try again in a moment.')
    // A code this list does not know still reads as a sentence.
    expect(createFailureCopy('owner_only', MERGER, ctx).title).toBe(problemCopy('owner_only').title)
    expect(shorterExpiryCopy(90, 3, '2027-02-09')).toBe('This GitLab allows tokens for 90 days at most, so the accounts expire on Feb 9, 2027.')
  })

  it('folds created accounts into one done line and words a crew account (views 04, 13, 14)', () => {
    expect(createdLineCopy('today at 14:02', ['ee-automation', 'ee-triager', 'ee-merger'], '2027-11-11'))
      .toBe('Created today at 14:02 and stored on this machine: ee-automation, ee-triager, ee-merger. They expire on Nov 11, 2027.')
    expect(createdLineCopy('today at 14:02', ['ee-crew-gamma'], null)).toBe('Created today at 14:02 and stored on this machine: ee-crew-gamma.')
    expect(CREATE_COPY.nothingToCreate).toBe('Nothing to create.')
    expect(CREATE_COPY.crewAccountComes).toBe('Its account is created with it.')
    expect(CREATE_COPY.crewButton).toBe('Create its account')
    expect(CREATE_COPY.pasteOne).toBe('I already have a token: paste it instead')
    expect(crewCreateSentence({ name: 'ee-crew-gamma', access: 'Developer', scopes: ['api', 'write_repository'] }, { scope: 'project', scopedTo: 'northwind/mobile-api', expiresAt: '2027-11-11' }))
      .toBe('One project access token in northwind/mobile-api named ee-crew-gamma: role Developer, scopes api and write_repository, expires on Nov 11, 2027.')
  })

  it('says what stops when an account is removed, per role (view 12), and names each state', () => {
    const both = ['northwind/storefront', 'northwind/mobile-api']
    expect(removeStopsCopy('crew', ['northwind/mobile-api'], 'Gamma')).toBe('Crew Gamma stops working in northwind/mobile-api: it can no longer push or open merge requests.')
    expect(removeStopsCopy('merging', both)).toBe('Merging stops in northwind/storefront and northwind/mobile-api: approved merge requests stay open until a new merger account exists.')
    expect(removeStopsCopy('automation', both)).toBe('Automatic steps stop in northwind/storefront and northwind/mobile-api: issues are no longer read or claimed.')
    expect(removeStopsCopy('triage', both)).toContain('Triage stops in northwind/storefront and northwind/mobile-api')
    expect(removeStopsCopy('own_actions', both)).toContain('Your own actions stop in')
    // An effect this page does not know still reads as a sentence.
    expect(removeStopsCopy('something_new' as never, both)).toBe('What this account does stops in northwind/storefront and northwind/mobile-api.')
    expect(removeStopsCopy(null, [])).toBe('Nothing uses it, so nothing stops.')
    expect(removeStopsCopy('crew', [])).toBe('Nothing uses it, so nothing stops.')
    expect(Object.fromEntries(Object.entries(ACCOUNT_STATE).map(([k, v]) => [k, v.word]))).toEqual({
      working: 'working', expiring: 'expires soon', expired: 'expired', rejected: 'rejected', unknown: 'not checked', unused: 'not used',
    })
  })
})

describe('checkSecretForm', () => {
  const base = { mode: 'token' as const, ref: 'stand-merger', token: TOKEN, appId: '', installationId: '', pem: '', existing: '' }

  it('accepts a token and refuses what must not be sent', () => {
    expect(checkSecretForm(base)).toBeNull()
    expect(checkSecretForm({ ...base, token: '  ' })).toMatch(/Paste the token/)
    expect(checkSecretForm({ ...base, token: 'two words' })).toMatch(/without spaces/)
    expect(checkSecretForm({ ...base, ref: 'Bad Ref' })).toMatch(/lowercase/)
  })

  it('checks a GitHub App before sending', () => {
    const app = { ...base, mode: 'app' as const, appId: '123', installationId: '456', pem: '-----BEGIN RSA PRIVATE KEY-----\nx\n-----END RSA PRIVATE KEY-----\n' }
    expect(checkSecretForm(app)).toBeNull()
    expect(checkSecretForm({ ...app, appId: 'abc' })).toMatch(/App ID/)
    expect(checkSecretForm({ ...app, pem: 'not a key' })).toMatch(/private key/)
  })

  it('refuses a reference another role already uses', () => {
    const creds = [
      { ref: 'gl-operator', kind: 'file', status: 'ok', used_by: ['forge gl: operator'] },
      { ref: 'gl-vault', kind: 'keychain', status: 'unchecked', used_by: [] },
      { ref: 'gh-app', kind: 'github-app', status: 'unchecked', used_by: [], private_key: 'gh-app-key' },
      { ref: 'gh-app-key', kind: 'file', status: 'ok', used_by: ['credential gh-app: private_key'] },
    ]
    expect(refTakenBy(creds, 'gl-operator', 'forge gl: automation')).toBe('forge gl: operator')
    expect(refTakenBy(creds, 'gl-operator', 'forge gl: operator')).toBeNull()
    expect(refTakenBy(creds, 'gl-vault', 'forge gl: merger')).toBe('a keychain reference')
    expect(refTakenBy(creds, 'new-ref', 'forge gl: merger')).toBeNull()
    expect(pickable(creds, 'gitlab').map((c) => c.ref)).toEqual(['gl-operator', 'gl-vault'])
    expect(pickable(creds, 'github').map((c) => c.ref)).toEqual(['gl-operator', 'gl-vault', 'gh-app'])
  })

  it("lets the person fill in their own token under a reference a bundle left out (T19)", () => {
    const creds = [
      { ref: 'gl-operator', kind: 'not-carried', status: 'not_carried', used_by: ['forge gl: operator'] },
      { ref: 'gl-automation', kind: 'file', status: 'ok', used_by: ['forge gl: automation'] },
    ]
    expect(refTakenBy(creds, 'gl-operator', 'forge gl: operator')).toBeNull()
    expect(refTakenBy(creds, 'gl-operator', 'forge gl: merger')).toBe('forge gl: operator')
    expect(pickable(creds, 'gitlab').map((c) => c.ref)).toEqual(['gl-automation'])
  })

  it('derives ids and repository refs', () => {
    expect(forgeIdFor('gitlab', 'd111111abcdef8.cloudfront.net')).toBe('d111111abcdef8-cloudfront-net')
    expect(forgeIdFor('github', 'github.com')).toBe('github')
    expect(bindingRepoRef({ project: 'grp/sub/calc' }, FORGE)).toEqual({ owner: 'grp/sub', repo: 'calc', provider: 'gitlab', host: 'gitlab.example.test' })
    expect(accessName(40, 'gitlab')).toBe('Maintainer')
    expect(accessName(30, 'github')).toBe('Write')
  })
})

describe('SetupPage', () => {
  it('heads the section of the merger and the triager "Background jobs": "Steps" on a screen means the steps of a design', async () => {
    emptyGateway()
    wrap(<SetupPage />)
    const section = await screen.findByTestId('ee-setup-steps')
    expect(within(section).getByRole('heading')).toHaveTextContent(/^9\. Background jobs$/)
  })

  it('walks an empty gateway: problems with their fix, shims, code host', async () => {
    emptyGateway()
    setup.installShims.mockResolvedValue({ available: true, installed: true, first_on_path: true })
    setup.putForge.mockResolvedValue({ id: 'gitlab-example-test', ...FORGE })
    wrap(<SetupPage />)
    const problems = await screen.findByTestId('ee-setup-check-problems')
    expect(problems).toHaveTextContent('The shims are not installed yet')
    expect(problems).toHaveTextContent('Fix: Press Install shims.')
    expect(problems).toHaveTextContent('Kiro Crew does not trust Issue Radar EE yet')
    expect(screen.getByTestId('ee-setup-check')).toHaveAttribute('data-state', 'warn')
    expect(screen.getByTestId('ee-setup-roles')).toHaveTextContent('Add the code host first.')

    await userEvent.click(screen.getByTestId('ee-shims-install'))
    await waitFor(() => expect(setup.installShims).toHaveBeenCalled())

    await userEvent.type(screen.getByTestId('ee-forge-host'), 'https://Gitlab.Example.Test/')
    await userEvent.click(screen.getByTestId('ee-forge-save'))
    await waitFor(() => expect(setup.putForge).toHaveBeenCalledWith('gitlab-example-test', {
      kind: 'gitlab', host: 'gitlab.example.test', roles: {}, fallback: 'none',
    }))
  })

  it('refuses a host that is not a host name without sending', async () => {
    emptyGateway()
    wrap(<SetupPage />)
    await userEvent.type(await screen.findByTestId('ee-forge-host'), 'not a host')
    await userEvent.click(screen.getByTestId('ee-forge-save'))
    expect(setup.putForge).not.toHaveBeenCalled()
    expect(screen.getByTestId('ee-forge-invalid')).toHaveTextContent('host name only')
  })

  it('stores a role token once, assigns the role, clears the field and never shows the value', async () => {
    emptyGateway({ gl: FORGE })
    setup.storeSecret.mockResolvedValue({ ref: 'gl-merger', kind: 'file', status: 'ok', used_by: [] })
    setup.putForge.mockResolvedValue({ id: 'gl', ...FORGE })
    const log = vi.spyOn(console, 'log')
    const err = vi.spyOn(console, 'error')
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-merger')
    expect(within(card).getByTestId('ee-role-merger-guide')).toHaveTextContent('Allowed to merge')
    const field = within(card).getByTestId('ee-role-merger-token')
    expect(field).toHaveAttribute('type', 'password')
    expect(field).toHaveAttribute('autocomplete', 'new-password')
    await userEvent.type(field, TOKEN)
    await userEvent.click(within(card).getByTestId('ee-role-merger-save'))
    await waitFor(() => expect(setup.putForge).toHaveBeenCalledWith('gl', { ...FORGE, roles: { merger: 'gl-merger' } }))
    // T18c: the merger's token goes into Kiro Crew's vault, which crews cannot read.
    expect(setup.storeSecret).toHaveBeenCalledWith('gl-merger', TOKEN, 'IR_EE_GL_MERGER')
    expect(setup.storeSecret).toHaveBeenCalledTimes(1)
    expect(document.body.innerHTML).not.toContain(TOKEN)
    for (const spy of [log, err]) for (const call of spy.mock.calls) expect(JSON.stringify(call)).not.toContain(TOKEN)
    log.mockRestore(); err.mockRestore()
  })

  it('sends nothing for a token with spaces or a bad reference name', async () => {
    emptyGateway({ gl: FORGE })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-operator')
    await userEvent.type(within(card).getByTestId('ee-role-operator-token'), 'two words')
    await userEvent.click(within(card).getByTestId('ee-role-operator-save'))
    expect(within(card).getByTestId('ee-role-operator-invalid')).toHaveTextContent('without spaces')
    const ref = within(card).getByTestId('ee-role-operator-ref')
    await userEvent.clear(ref)
    await userEvent.type(ref, 'Has_Caps')
    await userEvent.click(within(card).getByTestId('ee-role-operator-save'))
    expect(within(card).getByTestId('ee-role-operator-invalid')).toHaveTextContent('lowercase')
    expect(setup.storeSecret).not.toHaveBeenCalled()
  })

  it("will not overwrite another role's secret", async () => {
    emptyGateway({ gl: { ...FORGE, roles: { operator: 'gl-operator' } } })
    setup.credentials.mockResolvedValue({ credentials: [{ ref: 'gl-operator', kind: 'file', status: 'ok', used_by: ['forge gl: operator'] }] })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-automation')
    const ref = within(card).getByTestId('ee-role-automation-ref')
    await userEvent.clear(ref)
    await userEvent.type(ref, 'gl-operator')
    await userEvent.type(within(card).getByTestId('ee-role-automation-token'), TOKEN)
    await userEvent.click(within(card).getByTestId('ee-role-automation-save'))
    expect(within(card).getByTestId('ee-role-automation-invalid')).toHaveTextContent('already holds the secret of forge gl: operator')
    expect(setup.storeSecret).not.toHaveBeenCalled()
  })

  it('keeps crews and roles when a connected repository is connected again', async () => {
    const forge = { ...FORGE, roles: { operator: 'gl-operator' } }
    emptyGateway({ gl: forge })
    const bound = { id: 'calc', forge: 'gl', project: 'ee-probe/calc', roles: { merger: 'gl-merger' }, crews: { c_1: 'gl-crew' }, authors: {}, connected: false }
    setup.bindings.mockResolvedValue({ bindings: [bound] })
    setup.putBinding.mockResolvedValue({ ...bound, connected: true })
    api.crews.mockResolvedValue({ owner: 'ee-probe', repo: 'calc', crews: [], settings: {}, counts: {} })
    wrap(<SetupPage />)
    await userEvent.type(await screen.findByTestId('ee-binding-project'), 'ee-probe/calc')
    await userEvent.click(screen.getByTestId('ee-binding-save'))
    await waitFor(() => expect(setup.putBinding).toHaveBeenCalledWith('calc', {
      forge: 'gl', project: 'ee-probe/calc', roles: { merger: 'gl-merger' }, crews: { c_1: 'gl-crew' },
    }))
  })

  it('shows a refused secret as its problem and clears the field anyway', async () => {
    emptyGateway({ gl: FORGE })
    setup.storeSecret.mockRejectedValue(new SetupApiError(409, 'forge_required', 'add a forge first'))
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-automation')
    await userEvent.type(within(card).getByTestId('ee-role-automation-token'), TOKEN)
    await userEvent.click(within(card).getByTestId('ee-role-automation-save'))
    expect(await within(card).findByTestId('ee-setup-error')).toHaveTextContent('There is no code host yet.')
    expect(within(card).getByTestId('ee-role-automation-token')).toHaveValue('')
    expect(setup.putForge).not.toHaveBeenCalled()
  })

  it('stores a GitHub App as a key reference and an App reference', async () => {
    const gh: Forge = { kind: 'github', host: 'github.com', roles: {}, fallback: 'none' }
    emptyGateway({ github: gh })
    setup.storeSecret.mockResolvedValue({ ref: 'github-merger-key', kind: 'file', status: 'ok', used_by: [] })
    setup.putGithubApp.mockResolvedValue({ ref: 'github-merger', kind: 'github-app', status: 'unchecked', used_by: [] })
    setup.putForge.mockResolvedValue({ id: 'github', ...gh })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-merger')
    await userEvent.click(within(card).getByTestId('ee-role-merger-mode-app'))
    await userEvent.type(within(card).getByTestId('ee-role-merger-app-id'), '1234')
    await userEvent.type(within(card).getByTestId('ee-role-merger-inst-id'), '5678')
    const pem = '-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----'
    await userEvent.upload(within(card).getByTestId('ee-role-merger-pem'), new File([pem], 'merger.pem', { type: 'application/x-pem-file' }))
    expect(await within(card).findByTestId('ee-role-merger-pem-name')).toHaveTextContent('merger.pem read')
    await userEvent.click(within(card).getByTestId('ee-role-merger-save'))
    await waitFor(() => expect(setup.putForge).toHaveBeenCalledWith('github', { ...gh, roles: { merger: 'github-merger' } }))
    expect(setup.storeSecret).toHaveBeenCalledWith('github-merger-key', pem, 'IR_EE_GITHUB_MERGER_KEY')
    expect(setup.putGithubApp).toHaveBeenCalledWith('github-merger', {
      kind: 'github-app', app_id: 1234, installation_id: 5678, private_key: 'github-merger-key',
    })
    expect(document.body.innerHTML).not.toContain('MIIE')
  })

  it('verifies a set role and shows the login, never the value', async () => {
    emptyGateway({ gl: { ...FORGE, roles: { operator: 'gl-operator' } } })
    setup.credentials.mockResolvedValue({ credentials: [{ ref: 'gl-operator', kind: 'file', status: 'ok', used_by: ['forge gl: operator'] }] })
    setup.verifyCredential.mockResolvedValue({ ref: 'gl-operator', forge: 'gl', login: 'ee-operator', kind: 'pat', expires_at: '2026-12-01' })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-operator')
    expect(await within(card).findByTestId('ee-cred-state-gl-operator')).toHaveTextContent('set')
    await userEvent.click(within(card).getByTestId('ee-role-operator-verify'))
    expect(await within(card).findByTestId('ee-role-operator-verified')).toHaveTextContent('Signs in as ee-operator (personal token, expires 2026-12-01).')
    expect(setup.verifyCredential).toHaveBeenCalledWith('gl-operator', 'gl')
  })

  it('shows each role token expiry and warns before it ends (T10b)', async () => {
    emptyGateway({ gl: { ...FORGE, roles: { operator: 'gl-operator', automation: 'gl-automation', merger: 'gl-merger' } } })
    setup.check.mockResolvedValue({
      ...EMPTY_CHECK, problems: [{ code: 'token_expired', message: 'gl-merger (forge gl: merger): the token expired on 2026-11-01' }],
      warnings: [{ code: 'token_expiring', message: 'gl-automation (forge gl: automation): the token expires on 2026-11-15 (7 days left)' }],
      roles: { problem: null, forges: {}, tokens: [
        { ref: 'gl-operator', forge: 'gl', used_by: [], state: 'ok', expires_at: '2027-01-01', days_left: 54 },
        { ref: 'gl-automation', forge: 'gl', used_by: [], state: 'expiring', expires_at: '2026-11-15', days_left: 7 },
        { ref: 'gl-merger', forge: 'gl', used_by: [], state: 'expired', expires_at: '2026-11-01', days_left: -7 },
      ] },
    })
    setup.credentials.mockResolvedValue({ credentials: ['gl-operator', 'gl-automation', 'gl-merger'].map((ref) => ({ ref, kind: 'file', status: 'ok', used_by: [] })) })
    setup.verifyCredential.mockResolvedValue({ ref: 'gl-automation', forge: 'gl', login: 'group_7_bot_ab12', name: 'ee-automation', kind: 'group-token', expires_at: '2026-11-15' })
    wrap(<SetupPage />)
    expect(await screen.findByTestId('ee-role-automation-expiry')).toHaveTextContent('expires 2026-11-15 (7 days left)')
    expect(screen.getByTestId('ee-role-operator-expiry')).toHaveTextContent('expires 2027-01-01')
    expect(screen.getByTestId('ee-role-merger-expiry')).toHaveTextContent('expired on 2026-11-01')
    expect(screen.getByTestId('ee-setup-check-warnings')).toHaveTextContent('expires within 14 days')
    expect(screen.getByTestId('ee-setup-check-warnings')).toHaveTextContent('press Change on that role')
    expect(screen.getByTestId('ee-setup-check-problems')).toHaveTextContent('has expired')
    const card = screen.getByTestId('ee-role-automation')
    await userEvent.click(within(card).getByTestId('ee-role-automation-verify'))
    expect(await within(card).findByTestId('ee-role-automation-verified')).toHaveTextContent(
      'Signs in as ee-automation (group_7_bot_ab12) (group access token, expires 2026-11-15).')
  })

  it('counts a role set per repository and says so on its card (T10b)', async () => {
    emptyGateway({ gl: { ...FORGE, roles: { operator: 'gl-operator', automation: 'gl-automation' } } })
    setup.bindings.mockResolvedValue({ bindings: [{ id: 'calc', forge: 'gl', project: 'ee/calc', roles: { triager: 'calc-triager', merger: 'calc-merger' }, crews: {}, connected: true }] })
    api.crews.mockResolvedValue({ owner: 'ee', repo: 'calc', crews: [], settings: {}, counts: {} })
    api.actingAs.mockResolvedValue({ owner: 'ee', repo: 'calc', per_role: true, tracker: '', you: {}, background: {}, merge: {}, crews: {} })
    setup.check.mockResolvedValue({
      ...EMPTY_CHECK,
      roles: { problem: null, forges: {}, tokens: [
        { ref: 'gl-operator', forge: 'gl', used_by: [], state: 'ok', expires_at: '2027-01-01', days_left: 54 },
        { ref: 'calc-merger', forge: 'gl', used_by: [], state: 'expiring', expires_at: '2026-11-15', days_left: 7 },
      ] },
    })
    wrap(<SetupPage />)
    expect(await screen.findByTestId('ee-role-merger-override')).toHaveTextContent('For ee/calc this role uses its own reference calc-merger')
    await waitFor(() => expect(screen.getByTestId('ee-setup-roles')).toHaveAttribute('data-state', 'done'))
    // The card shows the expiry of the token this repository uses, not the code host's default.
    expect(await screen.findByTestId('ee-role-merger-expiry')).toHaveTextContent('expires 2026-11-15 (7 days left)')
  })

  it('shows a role set only per repository as set on that repository, not as not set (T10c)', async () => {
    emptyGateway({ gl: { ...FORGE, roles: { operator: 'gl-operator', automation: 'gl-automation' } } })
    setup.credentials.mockResolvedValue({ credentials: ['gl-operator', 'gl-automation', 'calc-triager', 'calc-merger'].map((ref) => ({ ref, kind: 'file', status: 'ok', used_by: [] })) })
    setup.bindings.mockResolvedValue({ bindings: [{ id: 'calc', forge: 'gl', project: 'ee/calc', roles: { triager: 'calc-triager', merger: 'calc-merger' }, crews: {}, connected: true }] })
    api.crews.mockResolvedValue({ owner: 'ee', repo: 'calc', crews: [], settings: {}, counts: {} })
    api.actingAs.mockResolvedValue({ owner: 'ee', repo: 'calc', per_role: true, tracker: '', you: {}, background: {}, merge: {}, crews: {} })
    wrap(<SetupPage />)
    for (const r of ['triager', 'merger']) {
      expect(await screen.findByTestId(`ee-cred-state-calc-${r}`)).toHaveTextContent('set on ee/calc')
      expect(screen.getByTestId(`ee-role-${r}`)).not.toHaveTextContent('not set')
      // Closed, like a set role; a code-host default can still be added on demand.
      await waitFor(() => expect(screen.queryByTestId(`ee-role-${r}-token`)).toBeNull())
      expect(screen.getByTestId(`ee-role-${r}-change`)).toHaveTextContent('Set a code-host default')
    }
    await userEvent.click(screen.getByTestId('ee-role-merger-change'))
    expect(screen.getByTestId('ee-role-merger-token')).toBeInTheDocument()
    // A role the code host sets keeps its plain state.
    expect(screen.getByTestId('ee-cred-state-gl-automation')).toHaveTextContent(/^set$/)
  })

  it('asks the gateway for fresh token expiries on Check again only (T10b)', async () => {
    emptyGateway({ gl: FORGE })
    wrap(<SetupPage />)
    await screen.findByTestId('ee-setup-env')
    expect(setup.check.mock.calls.every((c) => !c[0])).toBe(true)
    await userEvent.click(screen.getByTestId('ee-setup-refresh'))
    await waitFor(() => expect(setup.check).toHaveBeenCalledWith(true))
  })

  it('gives the merger App merge rights through Contents only, and names Workflows (T10b)', () => {
    for (const v of roleGuide('github', 'merger', 'github.com').variants) {
      const text = v.steps.join('\n')
      expect(text).toContain('Contents: Read and write · Pull requests: Read-only')
      // #48: Pull requests: Read and write is named only as what the factory merger adds.
      const writes = v.steps.filter((x) => x.includes('Pull requests: Read and write'))
      expect(writes).toHaveLength(1)
      expect(writes[0]).toMatch(/^With the factory merger .*: add Pull requests: Read and write · Issues: Read and write · Actions: Read-only\. Otherwise leave it off\.$/)
      expect(text).toContain('Workflows: Read and write')
    }
  })

  it('keeps every how-to closed until it is opened, and shows only the chosen way (T10b)', async () => {
    emptyGateway({ gl: FORGE })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-automation')
    const details = () => within(card).getByTestId('ee-role-automation-howto').querySelector('details')!
    expect(details().open).toBe(false)
    expect(within(card).getByTestId('ee-role-automation-guide')).toHaveTextContent('group_<id>_bot_')
    await userEvent.click(within(card).getByTestId('ee-role-automation-mode-project'))
    expect(within(card).getByTestId('ee-role-automation-guide')).toHaveTextContent('cannot reach any other project')
    expect(within(card).getByTestId('ee-role-automation-guide')).not.toHaveTextContent('group_<id>_bot_')
    await userEvent.click(within(card).getByTestId('ee-role-automation-howto-open'))
    expect(details().open).toBe(true)
    for (const step of ['check', 'shims', 'forge', 'verify', 'steps']) {
      expect(screen.getByTestId(`ee-howto-${step}`).querySelector('details')!.open).toBe(false)
    }
    expect(screen.getByTestId('ee-role-operator-note')).toHaveTextContent('Prefer an account with Developer rights')
  })

  it('makes full https addresses in a how-to clickable, but not ones with a <placeholder> (T10b)', () => {
    render(<SetupModule.HowTo testId="t" steps={['Open https://github.com/settings/apps/new (or https://github.com/organizations/<org>/settings/apps/new).']} />)
    const links = within(screen.getByTestId('t-steps')).getAllByRole('link')
    expect(links.map((a) => a.getAttribute('href'))).toEqual(['https://github.com/settings/apps/new'])
    expect(links[0]).toHaveAttribute('target', '_blank')
    expect(screen.getByTestId('t-steps')).toHaveTextContent('https://github.com/organizations/<org>/settings/apps/new')
  })

  it('walks a GitHub newcomer: App how-to, App errors in words, verify with Apps (T10b)', async () => {
    const gh: Forge = { kind: 'github', host: 'github.com', roles: { operator: 'github-operator', merger: 'github-merger' }, fallback: 'none' }
    emptyGateway({ github: gh })
    setup.credentials.mockResolvedValue({ credentials: [
      { ref: 'github-operator', kind: 'file', status: 'ok', used_by: [] },
      { ref: 'github-merger', kind: 'github-app', status: 'unchecked', used_by: [], app_id: 1, installation_id: 2, private_key: 'github-merger-key' },
      { ref: 'github-merger-key', kind: 'file', status: 'ok', used_by: [] },
    ] })
    setup.verifyCredential.mockRejectedValue(new SetupApiError(400, 'app_not_installed', 'github-merger: GitHub refused the installation token (HTTP 404)'))
    const bound = { id: 'fc', forge: 'github', project: 'acme/factorycrew', roles: {}, crews: {}, connected: true }
    setup.bindings.mockResolvedValue({ bindings: [bound] })
    api.crews.mockResolvedValue({ owner: 'acme', repo: 'factorycrew', crews: [], settings: {}, counts: {} })
    api.actingAs.mockResolvedValue({ owner: 'acme', repo: 'factorycrew', per_role: true, tracker: '', you: {}, background: {}, merge: {}, crews: {} })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-merger')
    expect(within(card).getByTestId('ee-cred-state-github-merger')).toHaveTextContent('set · GitHub App')
    await userEvent.click(within(card).getByTestId('ee-role-merger-verify'))
    const err = await within(card).findByTestId('ee-setup-error')
    expect(err).toHaveTextContent('GitHub found no App with this App ID')
    expect(err).toHaveTextContent('Only select repositories')
    setup.verifyBinding.mockResolvedValue({
      binding: 'fc', forge: 'github', project: 'acme/factorycrew', ok: false,
      roles: [
        { role: 'operator', ref: 'github-operator', login: 'migh000', access_level: 50 },
        { role: 'merger', ref: 'github-merger', login: 'acme-ee-merger[bot]', access_level: 'unverified', can_merge: 'unverified', token_renews: true },
        { role: 'triager', ref: 'github-triager', login: 'acme-ee-triager[bot]', error: 'app_repo_missing' },
      ],
      problems: [{ code: 'app_repo_missing', role: 'triager', detail: 'gh api repos/acme/factorycrew: HTTP 404' }],
      warnings: [{ code: 'operator_privileged', role: 'operator', detail: 'migh000 has access level 50' }, { code: 'unverified', role: 'merger', detail: 'could not read the merge rights' }],
    } satisfies BindingVerify)
    await userEvent.click(screen.getByTestId('ee-verify-run'))
    expect(await screen.findByTestId('ee-verify-problems')).toHaveTextContent('installed, but not on this repository')
    const warn = screen.getByTestId('ee-verify-warnings')
    expect(warn).toHaveTextContent('Your operator token has Maintainer or Owner (GitLab), Maintain or Admin (GitHub) rights')
    expect(warn).toHaveTextContent("cannot be read with its own token")
    expect(screen.getByTestId('ee-verify-expiry-merger')).toHaveTextContent('renews itself')
  })

  it('offers a GitHub App first for a GitHub machine role', async () => {
    emptyGateway({ github: { kind: 'github', host: 'github.com', roles: {}, fallback: 'none' } })
    wrap(<SetupPage />)
    const crewless = await screen.findByTestId('ee-role-triager')
    expect(within(crewless).getByTestId('ee-role-triager-mode-app')).toBeChecked()
    expect(within(screen.getByTestId('ee-role-operator')).getByTestId('ee-role-operator-mode-token')).toBeChecked()
  })

  it('connects the repository and shows binding verify problems with their fix', async () => {
    const forge = { ...FORGE, roles: { operator: 'gl-operator', automation: 'gl-automation' } }
    emptyGateway({ gl: forge })
    const bound = { id: "ee-probe-calc", forge: "gl", project: "ee-probe/calc", roles: {}, crews: {}, connected: true }
    setup.bindings.mockResolvedValueOnce({ bindings: [] }).mockResolvedValue({ bindings: [bound] })
    api.crews.mockResolvedValue({ owner: 'ee-probe', repo: 'calc', crews: [], settings: {}, counts: {} })
    api.actingAs.mockResolvedValue({ owner: 'ee-probe', repo: 'calc', per_role: true, tracker: '', you: { code_host: 'ee-operator' }, background: { code_host: 'ee-automation' }, merge: {}, crews: {} })
    setup.putBinding.mockResolvedValue({ id: 'ee-probe-calc', forge: 'gl', project: 'ee-probe/calc', roles: {}, crews: {}, connected: true })
    wrap(<SetupPage />)
    await userEvent.type(await screen.findByTestId('ee-binding-project'), 'https://gitlab.example.test/ee-probe/calc.git')
    await userEvent.click(screen.getByTestId('ee-binding-save'))
    await waitFor(() => expect(setup.putBinding).toHaveBeenCalledWith('ee-probe-calc', { forge: 'gl', project: 'ee-probe/calc', roles: {}, crews: {} }))

    const verify: BindingVerify = {
      binding: 'ee-probe-calc', forge: 'gl', project: 'ee-probe/calc', ok: false,
      roles: [
        { role: 'operator', ref: 'gl-operator', login: 'ee-operator', access_level: 30, expires_at: '2026-12-01' },
        { role: 'merger', ref: 'gl-merger', login: 'ee-crew-alpha', access_level: 40, can_merge: true },
        { role: 'crew:c_1', ref: 'gl-crew', login: 'ee-crew-alpha', access_level: 40 },
      ],
      problems: [
        { code: 'role_too_privileged', role: 'crew:c_1', detail: 'ee-crew-alpha has access level 40' },
        { code: 'role_login_shared', role: 'crew:c_1,merger', detail: 'both act as ee-crew-alpha' },
      ],
      warnings: [{ code: 'branch_unprotected', role: 'merger', detail: 'the default branch is not protected' }],
    }
    setup.verifyBinding.mockResolvedValue(verify)
    await waitFor(() => expect(screen.getByTestId("ee-verify-run")).toBeEnabled())
    await userEvent.click(screen.getByTestId("ee-verify-run"))
    const problems = await screen.findByTestId('ee-verify-problems')
    expect(problems).toHaveTextContent('Maintainer rights or more')
    expect(problems).toHaveTextContent('lower its project role to Developer')
    expect(problems).toHaveTextContent('Two roles act as the same account')
    expect(screen.getByTestId('ee-verify-warnings')).toHaveTextContent('Protected branches')
    expect(within(screen.getByTestId('ee-verify-table')).getAllByText(/^Maintainer/)).toHaveLength(2)
    expect(screen.getByTestId('ee-verify-expiry-operator')).toHaveTextContent('expires 2026-12-01')
    expect(await screen.findByTestId('ee-setup-acting-as')).toHaveTextContent('Your actions here are recorded as ee-operator (code host).')
  })
})

describe('SetupPage after review', () => {
  const forge = { ...FORGE, roles: { operator: 'gl-operator', automation: 'gl-automation', triager: 'gl-triager', merger: 'gl-merger' } }
  const bound = { id: 'calc', forge: 'gl', project: 'ee/calc', roles: {}, crews: {} as Record<string, string>, connected: true }
  const ACT = { owner: 'ee', repo: 'calc', per_role: true, tracker: '', you: { code_host: 'ee-operator' }, background: { code_host: 'ee-automation' }, merge: { code_host: 'ee-merger' } }

  it('names a crew without a working account, and reads acting-as again once it has one', async () => {
    emptyGateway({ gl: forge })
    setup.bindings.mockResolvedValue({ bindings: [bound] })
    api.crews.mockResolvedValue({ owner: 'ee', repo: 'calc', crews: [{ id: 'c_1', name: 'Alpha' }], settings: {}, counts: {} })
    api.actingAs.mockResolvedValueOnce({ ...ACT, crews: { c_1: { code_host: '' } } })
      .mockResolvedValue({ ...ACT, crews: { c_1: { code_host: 'ee-crew-alpha' } } })
    setup.storeSecret.mockResolvedValue({ ref: 'gl-crew-alpha', kind: 'file', status: 'ok', used_by: [] })
    setup.putBinding.mockResolvedValue({ ...bound, crews: { c_1: 'gl-crew-alpha' } })
    wrap(<SetupPage />)
    const line = await screen.findByTestId('ee-setup-acting-as')
    await waitFor(() => expect(line).toHaveTextContent('Crew Alpha: This crew has no working account on the code host yet'))
    const card = await screen.findByTestId('ee-crew-c_1')
    await userEvent.type(within(card).getByTestId('ee-crew-c_1-token'), TOKEN)
    await userEvent.click(within(card).getByTestId('ee-crew-c_1-save'))
    await waitFor(() => expect(screen.getByTestId('ee-setup-acting-as')).toHaveTextContent('Crew Alpha: This crew acts as ee-crew-alpha (code host).'))
  })

  it("explains a GitHub App's unreadable merge rights and names crews", async () => {
    const gh: Forge = { kind: 'github', host: 'github.com', roles: { operator: 'gh-op', merger: 'gh-merger' }, fallback: 'none' }
    emptyGateway({ github: gh })
    setup.credentials.mockResolvedValue({ credentials: [
      { ref: 'gh-merger', kind: 'github-app', status: 'unchecked', used_by: ['forge github: merger'] },
      { ref: 'gh-op', kind: 'file', status: 'ok', used_by: ['forge github: operator'] },
    ] })
    setup.bindings.mockResolvedValue({ bindings: [{ ...bound, forge: 'github', project: 'acme/calc' }] })
    api.crews.mockResolvedValue({ owner: 'acme', repo: 'calc', crews: [{ id: 'c_1', name: 'Alpha' }], settings: {}, counts: {} })
    api.actingAs.mockResolvedValue({ ...ACT, crews: {} })
    setup.verifyBinding.mockResolvedValue({
      binding: 'calc', forge: 'github', project: 'acme/calc', ok: true, problems: [],
      roles: [{ role: 'merger', ref: 'gh-merger', login: 'acme-merger[bot]', access_level: 'unverified', can_merge: 'unverified' },
              { role: 'crew:c_1', ref: 'gh-crew', login: 'acme-crew', access_level: 30 }],
      warnings: [{ code: 'unverified', role: 'merger', detail: 'could not read the merge rights' }],
    })
    wrap(<SetupPage />)
    await waitFor(() => expect(screen.getByTestId('ee-verify-run')).toBeEnabled())
    await screen.findByTestId('ee-crew-c_1')
    await userEvent.click(screen.getByTestId('ee-verify-run'))
    const warn = await screen.findByTestId('ee-verify-warnings')
    expect(warn).toHaveTextContent("A GitHub App's rights on the repository cannot be read")
    expect(warn.querySelector('[data-code="unverified_app"]')).not.toBeNull()
    expect(within(screen.getByTestId('ee-verify-table')).getByText('crew Alpha')).toHaveAttribute('title', 'crew:c_1')
  })

  it('keeps step 2 open while the check still flags the shims, and names the shim dir in the fix', async () => {
    emptyGateway()
    setup.check.mockResolvedValue({ ...EMPTY_CHECK, problems: [{ code: 'shims_not_first_in_login_shell', message: 'x' }] })
    setup.shims.mockResolvedValue({ available: true, installed: true, first_on_path: true, dir: '/Users/me/.issue-radar-ee/bin' })
    wrap(<SetupPage />)
    expect(await screen.findByTestId('ee-setup-check-problems')).toHaveTextContent('export PATH="/Users/me/.issue-radar-ee/bin:$PATH"')
    expect(screen.getByTestId('ee-setup-shims')).toHaveAttribute('data-state', 'todo')
  })

  // #538: a gateway with two repositories; each warning can be told apart by reading it.
  it('starts each warning with its repository or code host and lists the gateway ones under their own heading', async () => {
    emptyGateway()
    setup.check.mockResolvedValue({ ...EMPTY_CHECK, ok: true, problems: [], warnings: [
      { code: 'gateway_stopped', detail: 'the factory is stopped on this gateway by ada via dashboard at 2026-11-30T10:00:00Z' },
      { code: 'factory_not_read_here', where: 'migh000/DOGWALK', where_kind: 'repository', detail: 'migh000/DOGWALK: Not read here',
        fix: 'To read it here, give the triager an account of its own in its row (Merging and triage).' },
      { code: 'forge_gate_missing', role: 'merger', where: 'ee/calc', where_kind: 'repository', detail: 'ee/calc: open' },
      { code: 'token_expiring', where: 'gitlab.example.com', where_kind: 'host', message: 'auto: expires in 5 days' },
    ] })
    wrap(<SetupPage />)
    const scoped = await screen.findByTestId('ee-setup-check-warnings-scoped')
    const items = within(scoped).getAllByRole('listitem')
    // In the order of their names, each starting with it.
    expect(items.map((li) => within(li).getByTestId('ee-problem-where').textContent)).toEqual(
      ['Repository ee/calc', 'Code host gitlab.example.com', 'Repository migh000/DOGWALK'])
    // The role keeps its own place after the name's line.
    expect(items[0]).toHaveTextContent('Repository ee/calcmerger: The code host lets the merger merge')
    const unread = items[2]
    expect(unread).toHaveTextContent('No step of this repository runs on this gateway, so its factory files were not read here.')
    expect(unread).not.toHaveTextContent('Problem: factory_not_read_here')
    expect(unread).toHaveTextContent('Fix: To read it here, give the triager an account of its own in its row (Merging and triage).')
    expect(screen.getByTestId('ee-setup-check-warnings-gateway-heading')).toHaveTextContent('About this gateway as a whole')
    const gateway = screen.getByRole('list', { name: 'About this gateway as a whole' })
    expect(gateway).toHaveTextContent('stopped')
    expect(within(gateway).queryByTestId('ee-problem-where')).toBeNull()
  })

  it('shows the merger secret warning in step 1', async () => {
    emptyGateway()
    setup.check.mockResolvedValue({ ...EMPTY_CHECK, ok: true, problems: [],
      warnings: [{ code: 'merger_secret_crew_readable', role: 'merger', detail: 'stand-merger: file' }] })
    wrap(<SetupPage />)
    const box = await screen.findByTestId('ee-setup-check-warnings')
    expect(box).toHaveTextContent("The merger's token sits where a crew can read it")
    expect(box).toHaveTextContent('crew-vault')
    expect(screen.queryByText('Everything this page checks is in order.')).toBeNull()
  })

  it('collapses the add form once a code host exists and prints the normalized host in a refusal', async () => {
    emptyGateway({ gl: FORGE })
    setup.putForge.mockRejectedValue(new SetupApiError(400, 'forge_unsupported', 'not allowed'))
    wrap(<SetupPage />)
    await userEvent.click(await screen.findByTestId('ee-forge-add-another'))
    await userEvent.type(screen.getByTestId('ee-forge-host'), 'https://Other.Example.com/group')
    await userEvent.click(screen.getByTestId('ee-forge-save'))
    expect(await screen.findByTestId('ee-setup-error')).toHaveTextContent('\'["other.example.com"]\'')
  })

  it('drops a typed token when the card is closed without saving', async () => {
    emptyGateway({ gl: { ...FORGE, roles: { operator: 'gl-operator' } } })
    setup.credentials.mockResolvedValue({ credentials: [{ ref: 'gl-operator', kind: 'file', status: 'ok', used_by: ['forge gl: operator'] }] })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-operator')
    await userEvent.click(within(card).getByTestId('ee-role-operator-change'))
    await userEvent.type(within(card).getByTestId('ee-role-operator-token'), TOKEN)
    await userEvent.click(within(card).getByTestId('ee-role-operator-change'))
    await userEvent.click(within(card).getByTestId('ee-role-operator-change'))
    expect(within(card).getByTestId('ee-role-operator-token')).toHaveValue('')
    expect(setup.storeSecret).not.toHaveBeenCalled()
  })

  it('says a crew with an empty login has no working account', () => {
    expect(actingAsText({ ...ACT, owner: 'ee', repo: 'calc', crews: { c_1: { code_host: '' } } } as never, { crew: 'c_1' }))
      .toBe('This crew has no working account on the code host yet, so its calls there are refused.')
  })
})

describe('StepsPanel', () => {
  const STEP: Step = {
    binding: 'stand-calc', step: 'merger', kind: 'command', every_secs: 60, running: false,
    next_due_at: '2026-11-08T10:01:00+00:00',
    last_run: { run_id: 'r_1', binding: 'stand-calc', step: 'merger', outcome: 'ok', login: 'ee-merger', ended_at: '2026-11-08T10:00:04Z', summary: 'nothing to merge' },
  }

  it('shows the last run and runs now', async () => {
    setup.steps.mockResolvedValue({ steps: [STEP] })
    setup.runStep.mockResolvedValue({ run_id: 'r_2', started: true })
    wrap(<StepsPanel />)
    expect(await screen.findByTestId('ee-step-last-stand-calc-merger')).toHaveTextContent('ok2026-11-08T10:00:04Z as ee-merger · nothing to merge')
    await userEvent.click(screen.getByTestId('ee-step-run-stand-calc-merger'))
    expect(await screen.findByTestId('ee-step-started-stand-calc-merger')).toHaveTextContent('Started.')
    expect(setup.runStep).toHaveBeenCalledWith('stand-calc', 'merger')
  })

  it('says why Run now was refused', async () => {
    setup.steps.mockResolvedValue({ steps: [STEP] })
    setup.runStep.mockRejectedValue(new SetupApiError(409, 'step_busy', 'stand-calc/merger is running'))
    wrap(<StepsPanel />)
    await userEvent.click(await screen.findByTestId('ee-step-run-stand-calc-merger'))
    expect(await screen.findByTestId('ee-step-error-stand-calc-merger')).toHaveTextContent('This step is running right now.')
  })

  it('opens the run log with a refused run in words', async () => {
    setup.steps.mockResolvedValue({ steps: [STEP] })
    setup.stepRuns.mockResolvedValue({ runs: [
      { run_id: 'r_2', binding: 'stand-calc', step: 'merger', outcome: 'refused', error: 'head_mismatch', started_at: '2026-11-08T10:02:00Z', trigger: 'schedule' },
      STEP.last_run,
    ] })
    wrap(<StepsPanel />)
    await userEvent.click(await screen.findByTestId('ee-step-history-stand-calc-merger'))
    const runs = await screen.findByTestId('ee-step-runs-stand-calc-merger')
    expect(runs).toHaveTextContent('refused')
    expect(runs).toHaveTextContent('does not match the default branch')
    expect(setup.stepRuns).toHaveBeenCalledWith('stand-calc', 'merger', 10)
  })

  it('leads a refused run with its reason and keeps the runner summary', () => {
    expect(StepsModule.runText({ run_id: 'r', binding: 'b', step: 'merger', outcome: 'refused', error: 'step_dir_invalid', summary: 'runs is a link', ended_at: 'T' }))
      .toBe("T · The step's working directory under ~/.issue-radar-ee/steps is not safe to use (a link, or not yours). (runs is a link)")
  })

  it('says steps are not available when the route is missing', async () => {
    setup.steps.mockRejectedValue(new SetupApiError(404, '', ''))
    wrap(<StepsPanel />)
    expect(await screen.findByTestId('ee-steps-unavailable')).toHaveTextContent('not available')
  })

  it('says there are no steps yet', async () => {
    setup.steps.mockResolvedValue({ steps: [] })
    wrap(<StepsPanel />)
    expect(await screen.findByTestId('ee-steps-empty')).toHaveTextContent('No steps yet')
  })
})

describe('eeSetupApi', () => {
  const fetchMock = vi.fn()
  beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock) })
  afterEach(() => { vi.unstubAllGlobals() })

  it('sends the secret in a same-origin JSON body only', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ ref: 'gl-merger', kind: 'file', status: 'ok', used_by: [] })))
    await real.eeSetupApi.storeSecret('gl-merger', TOKEN)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/apps/issue-radar-ee/credentials/gl-merger/secret')
    expect(url).not.toContain(TOKEN)
    expect(init).toMatchObject({ method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' } })
    expect(JSON.parse(init.body)).toEqual({ value: TOKEN })
  })

  it('refuses a bad id before any request', async () => {
    await expect(real.eeSetupApi.storeSecret('../x', TOKEN)).rejects.toThrow(/lowercase/)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('keeps the error code and message apart', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: 'role_too_privileged', message: 'too much' }), { status: 400 }))
    const e = await real.eeSetupApi.verifyBinding('b').catch((x: unknown) => x)
    expect(e).toBeInstanceOf(real.SetupApiError)
    expect(e).toMatchObject({ status: 400, code: 'role_too_privileged', message: 'too much' })
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ method: 'POST', body: '{}' })
  })

  it('writes a Stop as a same-origin JSON PUT (T22, #166)', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ merges: 0, problem: null, stopped: true })))
    await expect(real.eeSetupApi.setGateway({ stopped: true })).resolves.toEqual({ merges: 0, problem: null, stopped: true })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/apps/issue-radar-ee/gateway')
    expect(init).toMatchObject({ method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' } })
    expect(JSON.parse(init.body)).toEqual({ stopped: true })
  })

  it('keeps the code and message of a refused wake (T22)', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: 'triage_off', message: 'triage is off for this repository on this gateway' }), { status: 409 }))
    const e = await real.issueRadarApi.wakeCrew({ owner: 'ee', repo: 'calc' }, 'c_1').catch((x: unknown) => x)
    expect(e).toMatchObject({ status: 409, code: 'triage_off', message: 'triage is off for this repository on this gateway' })
  })

  it('reads a missing route as a 404 without a code', async () => {
    fetchMock.mockResolvedValue(new Response('<html>not found</html>', { status: 404 }))
    const e = await real.eeSetupApi.steps().catch((x: unknown) => x)
    expect(StepsModule.stepsUnavailable(e)).toBe(true)
  })

  it('reads a page answered with 200 as a missing route', async () => {
    fetchMock.mockResolvedValue(new Response('<!doctype html><html></html>', { status: 200 }))
    const e = await real.eeSetupApi.steps().catch((x: unknown) => x)
    expect(e).toMatchObject({ code: 'not_json' })
    expect(StepsModule.stepsUnavailable(e)).toBe(true)
  })

  it('reads the dashboard catch-all 404 as a missing route, not a missing step', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: 'not found' }), { status: 404 }))
    const e = await real.eeSetupApi.steps().catch((x: unknown) => x)
    expect(StepsModule.stepsUnavailable(e)).toBe(true)
    expect(StepsModule.stepsUnavailable(new real.SetupApiError(404, 'step_not_found', ''))).toBe(false)
  })
})

describe('EeShell', () => {
  it('keeps the setup page one click away on a gateway with no repository', async () => {
    emptyGateway()
    api.repos.mockResolvedValue({ repos: [] })
    wrap(<EeShell />)
    // The connect dialog comes first (tests-ee/EeConnect.test.tsx); closing it opens the setup page.
    await screen.findByTestId('ee-shell-connect')
    await userEvent.click(screen.getByLabelText('Close the connect dialog'))
    expect(await screen.findByTestId('ee-setup-page')).toBeInTheDocument()
    // T10b: the Skip says what single-login mode gives up before it is taken.
    const single = screen.getByTestId('ee-setup-single-login')
    expect(single).toHaveTextContent('Single-login mode is degraded.')
    expect(single).toHaveTextContent("a crew's approval cannot be told from yours")
    expect(single).toHaveTextContent('the built-in merger stays off')
    await userEvent.click(screen.getByTestId('ee-setup-skip'))
    expect(await screen.findByTestId('upstream-page')).toBeInTheDocument()
    // Still no repository: upstream's welcome screen has no Settings rail, so the door is drawn above it.
    // #80: "New product on the factory" beside it (tests-ee/FactoryStart.test.tsx).
    expect(screen.getByTestId('ee-shell-factory-start')).toHaveTextContent('New product on the factory')
    // #299: and the configure chat for a repository that already exists.
    expect(screen.getByTestId('ee-shell-factory-configure')).toHaveTextContent('Set the factory up on an existing repository')
    await userEvent.click(screen.getByRole('button', { name: 'Setup' }))
    expect(await screen.findByTestId('ee-setup-page')).toBeInTheDocument()
  })

  it('a factory gateway with no repository shows the two start buttons first, with no dialog over them (#335)', async () => {
    emptyGateway()
    api.repos.mockResolvedValue({ repos: [] })
    const here = vi.spyOn(factoryStartApi, 'here').mockResolvedValue({ factory: true, cards_off: true, trust: false })
    try {
      wrap(<EeShell />)
      const choice = await screen.findByTestId('ee-shell-choice')
      expect(screen.queryByRole('dialog', { name: 'Connect a repository' })).not.toBeInTheDocument()
      expect(screen.queryByTestId('ee-setup-skip')).not.toBeInTheDocument()
      // Each button with the one line that says what it does.
      expect(within(choice).getByTestId('ee-choice-start')).toHaveTextContent(FACTORY_START.button)
      expect(choice).toHaveTextContent(FACTORY_CHOICE.start)
      expect(within(choice).getByTestId('ee-choice-configure')).toHaveTextContent(FACTORY_CONFIGURE.button)
      expect(choice).toHaveTextContent(FACTORY_CHOICE.configure)
      // Connecting a repository alone is one click away, and closing its dialog returns here.
      await userEvent.click(screen.getByTestId('ee-choice-connect'))
      expect(await screen.findByRole('dialog', { name: 'Connect a repository' })).toBeInTheDocument()
      await userEvent.click(screen.getByLabelText('Close the connect dialog'))
      expect(await screen.findByTestId('ee-shell-choice')).toBeInTheDocument()
      // So is the setup page, and Back from it returns to the choice.
      await userEvent.click(screen.getByTestId('ee-choice-setup'))
      expect(await screen.findByTestId('ee-setup-page')).toBeInTheDocument()
      await userEvent.click(screen.getByTestId('ee-shell-back'))
      expect(await screen.findByTestId('ee-shell-choice')).toBeInTheDocument()
    } finally {
      here.mockRestore()
    }
  })

  it('a factory gateway keeps the two start buttons above the workspace once a repository is connected (#335)', async () => {
    emptyGateway()
    api.repos.mockResolvedValue({ repos: [{ owner: 'a', repo: 'b' }] })
    const here = vi.spyOn(factoryStartApi, 'here').mockResolvedValue({ factory: true, cards_off: true, trust: false })
    try {
      wrap(<EeShell />)
      expect(await screen.findByTestId('upstream-page')).toBeInTheDocument()
      const bar = await screen.findByTestId('ee-shell-bar')
      expect(within(bar).getByTestId('ee-shell-factory-start')).toHaveTextContent(FACTORY_START.button)
      expect(within(bar).getByTestId('ee-shell-factory-configure')).toHaveTextContent(FACTORY_CONFIGURE.button)
      // Setup's door is the row in Settings once there is a rail.
      expect(screen.queryByTestId('ee-shell-open-setup')).not.toBeInTheDocument()
    } finally {
      here.mockRestore()
    }
  })

  it('shows the workspace with no Setup link above it, and opens the setup page when Settings asks', async () => {
    emptyGateway()
    api.repos.mockResolvedValue({ repos: [{ owner: 'a', repo: 'b' }] })
    wrap(<EeShell />)
    expect(await screen.findByTestId('upstream-page')).toBeInTheDocument()
    expect(screen.queryByText(/Setup: roles, accounts, steps/)).not.toBeInTheDocument()
    expect(screen.getByTestId('ee-shell-app').children).toHaveLength(1) // the workspace alone, no bar above it
    expect(screen.queryByTestId('ee-shell-open-setup')).not.toBeInTheDocument()
    // What the row "Setup" in Settings does (the row itself: tests-ee/SetupDoor.test.tsx).
    act(() => openSetup())
    expect(await screen.findByTestId('ee-setup-page')).toBeInTheDocument()
    await userEvent.click(screen.getByTestId('ee-shell-back'))
    expect(await screen.findByTestId('upstream-page')).toBeInTheDocument()
  })

  it('back from github.com without a repository: says how the return ended above the workspace, once', async () => {
    window.history.replaceState(null, '', '/apps/issue-radar-ee?apps=ignored')
    try {
      emptyGateway()
      api.repos.mockResolvedValue({ repos: [{ owner: 'a', repo: 'b' }] })
      wrap(<EeShell />)
      const said = await screen.findByTestId('ee-shell-gh-returned')
      expect(said).toHaveTextContent('That return from GitHub changed nothing.')
      expect(said).toHaveTextContent('It was not a return this dashboard was waiting for')
      expect(said).toHaveTextContent('Nothing was stored.')
      expect(window.location.search).toBe('')
      expect(screen.getByTestId('upstream-page')).toBeInTheDocument()
      await userEvent.click(within(said).getByRole('button', { name: /^Close/ }))
      expect(screen.queryByTestId('ee-shell-gh-returned')).toBeNull()
    } finally {
      window.history.replaceState(null, '', '/')
      resetGithubReturn()
    }
  })
})

describe('GatewayBlock (T22)', () => {
  // #496: the page has no gateway-wide switch; each repository's "Merging and triage" block has its own.
  it('shows no triager or merger switch, and says where they are, the how-to closed', async () => {
    emptyGateway()
    setup.gateway.mockResolvedValue({ merges: 1, problem: null })
    wrap(<SetupPage />)
    const block = await screen.findByTestId('ee-gateway')
    expect(screen.queryByTestId('ee-gateway-triager')).toBeNull()
    expect(screen.queryByTestId('ee-gateway-merger')).toBeNull()
    expect(within(block).queryByRole('checkbox')).toBeNull()
    expect(screen.getByTestId('ee-howto-gateway')).toHaveTextContent('Merging and triage')
    expect(screen.getByTestId('ee-howto-gateway-steps')).not.toBeVisible()
    expect(screen.queryByTestId('ee-gateway-problem')).toBeNull()
    expect(screen.queryByTestId('ee-gateway-off')).toBeNull()
    expect(screen.queryByTestId('ee-gateway-added')).toBeNull()  // #568: no "added gateway" line
    expect(setup.setGateway).not.toHaveBeenCalled()
  })

  // #518, #568: the normal state of a gateway that serves no repository is one plain line, not a warning.
  it('says the normal state of a gateway that serves no repository plainly, with no warning', async () => {
    emptyGateway()
    setup.gateway.mockResolvedValue({ merges: 0, problem: null })
    setup.check.mockResolvedValue({ ...EMPTY_CHECK, ok: true, problems: [], warnings: [],
      as_expected: [{ code: 'serves_no_repository',
        detail: "This gateway merges and triages no repository: each repository's Merging and triage block on that repository's settings page says who does.",
        codes: ['merger_not_on_gateway', 'factory_not_read_here'], lines: [] }] })
    wrap(<SetupPage />)
    const line = await screen.findByTestId('ee-gateway-as-expected')
    expect(line).toHaveTextContent("This gateway merges and triages no repository: each repository's Merging and triage block")
    expect(line).toHaveAttribute('title', expect.stringContaining('merger_not_on_gateway'))
    expect(screen.queryByTestId('ee-setup-check-warnings')).toBeNull()
    expect(screen.queryByTestId('ee-gateway-added')).toBeNull()
    expect(await screen.findByText('Everything this page checks is in order.')).toBeInTheDocument()
  })

  it('shows why the switches read as off', async () => {
    emptyGateway()
    setup.gateway.mockResolvedValue({ merges: 0, problem: 'gateway.json is not valid JSON' })
    wrap(<SetupPage />)
    expect(await screen.findByTestId('ee-gateway-problem')).toHaveTextContent('gateway.json is not valid JSON')
  })

  it('says nothing on a build without the /gateway route', async () => {
    emptyGateway()
    setup.gateway.mockRejectedValue(new SetupApiError(404, '', ''))
    wrap(<SetupPage />)
    await screen.findByTestId('ee-setup-env')
    await waitFor(() => expect(screen.queryByTestId('ee-gateway')).toBeNull())
  })

  it('reads the new codes as a sentence and a fix', () => {
    expect(problemCopy('triager_no_account').fix).toContain('Triager row')
    expect(problemCopy('merger_no_account').fix).toContain('Merger row')
    expect(problemCopy('gateway_switches_invalid').title).toContain('counts as stopped')
  })
})

describe('WakeNowButton refused by this gateway', () => {
  it('says the triager has no account here and gives the route message as the title', async () => {
    const msg = 'the triager has no account of its own for this repository on this gateway'
    api.wakeCrew.mockRejectedValue(new SetupApiError(409, 'triager_no_account', msg))
    wrap(<WakeNowButton repoRef={{ owner: 'ee', repo: 'calc' }} crewId="c_00000001" paused={false} />)
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    expect(await screen.findByText('No triager account')).toBeInTheDocument()
    expect(screen.getByTestId('crew-wake-now')).toHaveAttribute('title', msg)
  })

  it('says triage is off here when the repository switched it off (#568)', async () => {
    api.wakeCrew.mockRejectedValue(new SetupApiError(409, 'triage_off', 'triage is off for this repository'))
    wrap(<WakeNowButton repoRef={{ owner: 'ee', repo: 'calc' }} crewId="c_00000001" paused={false} />)
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    expect(await screen.findByText('Triage off here')).toBeInTheDocument()
  })

  it('says the shims did not start', async () => {
    api.wakeCrew.mockRejectedValue(new SetupApiError(409, 'shims_start_failed', 'the shims could not start'))
    wrap(<WakeNowButton repoRef={{ owner: 'ee', repo: 'calc' }} crewId="c_00000001" paused={false} />)
    await userEvent.click(screen.getByTestId('crew-wake-now'))
    expect(await screen.findByText('Shims did not start')).toBeInTheDocument()
  })
})

describe('the merger secret and the approval rule on the code host (T18c)', () => {
  it('names a vault entry for a merger reference and lets the card store it again', () => {
    expect(vaultNameFor('gl-merger')).toBe('IR_EE_GL_MERGER')
    expect(vaultNameFor('stand.merger-key')).toBe('IR_EE_STAND_MERGER_KEY')
    const creds = [{ ref: 'gl-merger', kind: 'crew-vault', status: 'unchecked', used_by: ['forge gl: merger'] }]
    expect(refTakenBy(creds as never, 'gl-merger', 'forge gl: merger')).toBeNull()
  })

  it('stores a typed automation token as a file, not in the vault', async () => {
    emptyGateway({ gl: FORGE })
    setup.storeSecret.mockResolvedValue({ ref: 'gl-automation', kind: 'file', status: 'ok', used_by: [] })
    setup.putForge.mockResolvedValue({ id: 'gl', ...FORGE })
    wrap(<SetupPage />)
    const card = await screen.findByTestId('ee-role-automation')
    await userEvent.type(within(card).getByTestId('ee-role-automation-token'), TOKEN)
    await userEvent.click(within(card).getByTestId('ee-role-automation-save'))
    await waitFor(() => expect(setup.storeSecret).toHaveBeenCalledWith('gl-automation', TOKEN, undefined))
    expect(within(await screen.findByTestId('ee-role-merger')).getByText(/secrets vault/)).toBeInTheDocument()
  })

  const gate = (state: 'enforced' | 'missing' | 'unavailable' | 'unverified', extra = {}) => ({
    binding: 'b1', forge: 'gl', kind: 'gitlab' as const, project: 'g/p', state, via: '', reasons: [], ...extra,
  })

  it('shows an enforced rule and its source, the how-to closed', () => {
    wrap(<ForgeGatePanel kind="github" gate={{ ...gate('enforced', { via: "ruleset 'protected-branches'", caveats: ['its bypass list is readable by admins only'] }), kind: 'github' }} />)
    expect(screen.getByTestId('ee-forge-gate-state')).toHaveTextContent('enforced by the code host')
    expect(screen.getByTestId('ee-forge-gate')).toHaveTextContent("Set by ruleset 'protected-branches'.")
    expect(screen.getByTestId('ee-forge-gate-caveats')).toHaveTextContent('Check by hand: its bypass list is readable by admins only')
    expect(screen.getByTestId('ee-forge-gate-howto-steps')).toHaveTextContent('Require review from Code Owners')
    expect(screen.getByTestId('ee-forge-gate-howto').querySelector('details')).not.toHaveAttribute('open')
    expect(screen.getByTestId('ee-forge-gate-howto-steps')).toHaveTextContent('Rulesets')
  })

  it('lists what is missing and opens GitLab steps on request', async () => {
    wrap(<ForgeGatePanel kind="gitlab" gate={gate('missing', { reasons: ['the author may approve their own merge request'] })} />)
    expect(screen.getByTestId('ee-forge-gate-reasons')).toHaveTextContent('the author may approve')
    await userEvent.click(screen.getByTestId('ee-forge-gate-howto-open'))
    expect(screen.getByTestId('ee-forge-gate-howto-steps')).toHaveTextContent('Prevent approval by merge request creator')
  })

  it('says on GitLab CE that the code host has no such rule, a known limit', () => {
    wrap(<ForgeGatePanel kind="gitlab" gate={gate('unavailable', { reasons: ['GitLab Community Edition has no approval rules'] })} />)
    expect(screen.getByTestId('ee-forge-gate-state')).toHaveTextContent('not available on this code host')
    expect(screen.getByTestId('ee-forge-gate-howto')).toHaveTextContent(gateHowTo('gitlab-ce').line)
    expect(screen.getByTestId('ee-forge-gate-howto-open')).toHaveTextContent('What does that mean?')
  })

  it('shows the gate of the bound repository from the check in step 7', async () => {
    emptyGateway({ gl: { ...FORGE, roles: { operator: 'gl-op' } } })
    setup.check.mockResolvedValue({ ...EMPTY_CHECK, roles: { ...EMPTY_CHECK.roles, forge_gates: [gate('unavailable')] } })
    setup.bindings.mockResolvedValue({ bindings: [{ id: 'b1', forge: 'gl', project: 'g/p', roles: {}, crews: {}, connected: true }] })
    api.crews.mockResolvedValue({ crews: [] })
    api.actingAs.mockResolvedValue({ per_role: true, crews: {} })
    wrap(<SetupPage />)
    const step = await screen.findByTestId('ee-setup-verify')
    await waitFor(() => expect(within(step).getByTestId('ee-forge-gate')).toHaveAttribute('data-state', 'unavailable'))
  })
})

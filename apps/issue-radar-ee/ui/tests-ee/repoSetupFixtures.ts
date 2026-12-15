/**
 * Fixtures of the repository-setup routes (`GET /repos/state` and the setup routes
 * the block reads), one per view of the approved mockup. Used by
 * `RepoSetup.test.tsx` and by the screenshot harness. Hand-written: no answer here
 * was recorded from a real code host. The lines and their texts are the ones
 * `backend/ee_repo_state.py` writes.
 */
import type { FactoryMergerPlan, RepoState, RepoStateItem, StoredVerify } from '../apps/issue-radar-ee/ee/repoSetupApi'
import type { Credential, Forge } from '../apps/issue-radar-ee/ee/setupTypes'

export const HOST = 'gitlab.example.com'
export const FORGE_ID = 'gitlab-example-com'

const item = (key: string, state: RepoStateItem['state'], detail: string, code?: string): RepoStateItem =>
  ({ key, state, detail, ...(code ? { code } : {}) })
const repo = (owner: string, name: string, binding: string | null, status: RepoState['status'], left: number, items: RepoStateItem[], host = HOST): RepoState =>
  ({ host, owner, repo: name, binding, connected_at: null, status, left, items })

const YOU = item('account', 'done', 'You act as maria.keller.')
const ROLES_DONE = item('role_accounts', 'done', 'Automation acts as ee-automation, triager as ee-triager, merger as ee-merger.')
/** The same two lines of a repository that shares its accounts with *other*. */
const shared = (i: RepoStateItem, other: string | null): RepoStateItem => ({ ...i, shared_with: other })
const FIRST = 'northwind/storefront'
const hoursAgo = (h: number) => new Date(Date.now() - h * 3_600_000).toISOString()
const NO_CREW = item('crews', 'todo', 'This repository has none yet.', 'no_crew')
const NOBODY = item('approvers', 'todo', 'Nobody yet.', 'no_approvers')
const OFF_WAIT = item('merging', 'wait', 'Off. Approved merge requests stay open. Name who approves first.', 'no_approvers')

const ALL_DONE = (crew: string, people: string, other: string | null, last: { ref: string; at: string } | null): RepoStateItem[] => [
  shared(YOU, other), shared(ROLES_DONE, other),
  item('crews', 'done', `${crew}, acting as ee-crew-${crew.toLowerCase()}.`),
  item('access_check', 'done', 'Passed at 2026-11-10T13:02:00+00:00.'),
  item('approvers', 'done', people),
  { ...item('merging', 'done', 'On.'), last_merge: last },
]

export const STOREFRONT_WORKING = repo('northwind', 'storefront', 'northwind-storefront', 'working', 0, ALL_DONE('Alpha', 'maria.keller, tom.reyes', null, { ref: '!31', at: hoursAgo(1) }))

/** View 2: the first repository right after connect. */
export const VIEW2 = repo('northwind', 'storefront', 'northwind-storefront', 'unfinished', 5, [
  shared(YOU, null),
  shared(item('role_accounts', 'todo', 'No account yet for: automation, triager, merger.', 'role_account_missing'), null),
  NO_CREW,
  item('access_check', 'wait', 'Runs when the accounts above are saved.', 'accounts_missing'),
  NOBODY, OFF_WAIT,
])

/** View 8: a second repository right after connect, accounts reused. */
export const VIEW8 = repo('northwind', 'mobile-api', 'northwind-mobile-api', 'unfinished', 4, [
  shared(YOU, FIRST), shared(ROLES_DONE, FIRST), NO_CREW, item('access_check', 'todo', 'Not run yet.', 'not_run'), NOBODY, OFF_WAIT,
])

/** View 9: partly done. */
export const VIEW9 = repo('northwind', 'mobile-api', 'northwind-mobile-api', 'unfinished', 3, [
  shared(YOU, FIRST), shared(ROLES_DONE, FIRST),
  item('crews', 'todo', 'Crew Gamma is added but has no account of its own, so it cannot start.', 'crew_no_account'),
  item('access_check', 'warn', 'Checked 4 accounts, 1 problem.', 'branch_unprotected'),
  item('approvers', 'done', 'maria.keller, tom.reyes'),
  item('merging', 'todo', 'Off. Approved merge requests stay open.', 'merging_off'),
])

/** View 10: all set. */
export const VIEW10 = repo('northwind', 'mobile-api', 'northwind-mobile-api', 'working', 0, ALL_DONE('Gamma', 'maria.keller, tom.reyes', FIRST, { ref: '!12', at: hoursAgo(2) }))

/** The factory's line, which the backend sends last: installed, and not installed (the files a step run did not find). */
export const FACTORY_DONE = item('factory', 'done', 'Installed, as a step last read the default branch.')
export const FACTORY_MISSING: RepoStateItem = {
  ...item('factory', 'todo', 'The factory is not installed in this repository: factory.yml and factory/factory-merger.py were not on the default branch when a step last read it; '
    + 'the Carrier factory installer puts it there (its README.md, "Use it").', 'factory_not_installed'),
  missing: ['factory.yml', 'factory/factory-merger.py'],
}
const NO_FILES = {
  state: 'missing' as const, read_here: true, config: 'absent' as const, merger_file: 'absent' as const,
  missing: ['factory.yml', 'factory/factory-merger.py'], unreadable: [], merger_step: 'builtin' as const,
}

const NOT_READ = "Not read here: no step of this repository runs on this gateway, so it has not read the repository's factory."
const ELSEWHERE = "If another gateway runs this repository's steps, look there."
/** The factory's line where no step of the repository runs on this gateway: here its merger step, with no merger account here (#568). */
export const FACTORY_NOT_READ = item('factory', 'wait', `${NOT_READ} To read it here, give the merger an account of its own in its row (Merging and triage). ${ELSEWHERE}`, 'factory_not_read_here')
const UNREAD = { state: 'unknown' as const, read_here: false, config: null, merger_file: null, missing: [], unreadable: [] }
/** Every other line done on a gateway where no step of the repository runs: it has not read the repository's factory. */
export const NOT_READ_HERE: RepoState = {
  ...VIEW10, status: 'unfinished', left: 1, items: [...VIEW10.items, FACTORY_NOT_READ],
  factory: { ...UNREAD, merger_step: 'builtin', steps: ['merger'], stopped_by: ['merger_no_account'] },
}
/** The same for a repository with no step at all in this gateway's config. */
export const NOT_READ_NO_STEPS: RepoState = {
  ...NOT_READ_HERE,
  items: [...VIEW10.items, item('factory', 'wait', `${NOT_READ} It has no triager or merger step in this gateway's config. ${ELSEWHERE}`, 'factory_not_read_here')],
  factory: { ...UNREAD, merger_step: null, steps: [], stopped_by: [] },
}

/** The approvers line where the factory's merger is the merger step: factory.yml decides, the line is read-only. */
export const FACTORY_DECIDES = {
  ...item('approvers', 'done', 'factory.yml on the default branch decides, not a list on this page. As a step last read it: maria.keller, tom.reyes. Merged with no approval: tier::1.', 'factory_decides'),
  factory_humans: ['maria.keller', 'tom.reyes'], factory_automerge: ['tier::1'],
}
const byFile = (items: RepoState['items']) => items.map((i) => (i.key === 'approvers' ? FACTORY_DECIDES : i))
/** All set, with the factory in the repository. */
export const WITH_FACTORY: RepoState = {
  ...VIEW10, items: [...byFile(VIEW10.items), FACTORY_DONE],
  factory: { state: 'installed', read_here: true, config: 'ok', merger_file: 'ok', missing: [], unreadable: [], merger_step: 'factory' },
}
/** The factory arrived in the repository and the binding still has the built-in merger, which merges nothing there (#708). */
export const USE_FACTORY: RepoState = {
  ...VIEW10, status: 'unfinished', left: 2,
  items: [
    ...VIEW10.items.map((i) => (i.key === 'merging'
      ? item('merging', 'warn', "On, but the last run merged nothing: merging waits for your yes. The factory is in this repository, so its own merger merges here, not the built-in rule: say yes to the switch under \"The factory in this repository\" (Switch to the factory's merger)", 'factory_waits') : i)),
    item('factory', 'todo', "Installed, as a step last read the default branch. This gateway merges it, and not with the factory's own merger, so nothing is merged until you say yes to the switch.", 'factory_merger_not_used'),
  ],
  factory: { state: 'installed', read_here: true, config: 'ok', merger_file: 'ok', missing: [], unreadable: [], merger_step: 'builtin', steps: ['merger'], stopped_by: [], merger_here: true },
}
/** What the plan says of a merger App made for the built-in merger. */
export const MERGER_RIGHTS = { login: 'northwind-merger[bot]', missing: 'Pull requests: Read and write · Issues: Read and write · Actions: Read-only' }
/** The factory's merger is the step, its GitHub App lacks the rights it uses, and its newest run failed. */
export const MERGER_FAILS: RepoState = {
  ...VIEW10, status: 'unfinished', left: 2,
  items: [
    ...byFile(VIEW10.items).map((i) => (i.key === 'merging'
      ? item('merging', 'warn', "On, but the merger's last run failed: HTTP 403 on PUT /repos/northwind/mobile-api/pulls/5/merge: Resource not accessible by integration", 'exit_1') : i)),
    item('factory', 'warn', `Installed, as a step last read the default branch. The merger's GitHub App ${MERGER_RIGHTS.login} had no ${MERGER_RIGHTS.missing} at the last access check. The factory's merger uses them, and its runs fail until the App has them. To fix it, grant this on GitHub: the App's settings, Permissions and events, Save changes; then accept the new permissions on the App's installation (Settings, Applications, Installed GitHub Apps). This app cannot change an App's permissions. Then check access again.`, 'factory_merger_rights'),
  ],
  factory: { state: 'installed', read_here: true, config: 'ok', merger_file: 'ok', missing: [], unreadable: [], merger_step: 'factory', steps: ['merger'], stopped_by: [] },
}
/** `POST /bindings/{id}/factory-merger` for it: the plan, as the gateway answers. */
export const FACTORY_PLAN: FactoryMergerPlan = {
  applied: false,
  changes: [
    { op: 'update', kind: 'settings', id: 'northwind-mobile-api', fields: ['crew_writable_labels'] },
    { op: 'create', kind: 'crew', id: 'northwind-mobile-api/Triage' },
    { op: 'update', kind: 'step', id: 'northwind-mobile-api/merger', fields: ['kind', 'run', 'rules_file', 'secrets'] },
  ],
  text: [
    'OP          KIND        ID                                DETAIL',
    'update      settings    northwind-mobile-api              crew_writable_labels',
    'create      crew        northwind-mobile-api/Triage',
    'update      step        northwind-mobile-api/merger       kind,run,rules_file,secrets',
    'counts create=1 update=2 noop=0 unmanaged=0 unsupported=0 error=0 applied=false', '',
  ].join('\n'),
  digest: 'a3f1c0de'.repeat(8),
  summary: {
    merger: {
      was: 'builtin',
      run: ['python3', '-I', 'factory/factory-merger.py', '--once', '--forge', 'gitlab', '--url', `https://${HOST}`, '--project', 'northwind/mobile-api', '--token-env', 'FACTORY_MERGER_TOKEN'],
    },
    triager: { name: 'Triage', scope: [1, 2, 3, 4].map((n) => `!tier::${n} || factory::for_triage`), prompt_file: 'factory/triage-prompt.md' },
    labels: ['tier::1', 'tier::2', 'tier::3', 'tier::4', 'factory::for_triage'],
    notes: ['accounts_not_compared'],
    decides: { humans: ['maria.keller', 'tom.reyes'], automerge: ['tier::1'], triager: ['ee-crew-triage'], feature_branches: 'feature/*', page_humans: ['maria.keller'], own_accounts: [] },
  },
}

/** Every other line done, and no factory in the repository. */
export const NO_FACTORY: RepoState = { ...VIEW10, status: 'unfinished', left: 1, items: [...VIEW10.items, FACTORY_MISSING], factory: NO_FILES }
/** The first repository right after connect, without the factory. */
export const NO_FACTORY_FIRST: RepoState = { ...VIEW2, left: 6, items: [...VIEW2.items, FACTORY_MISSING], factory: NO_FILES }

/** View 11: something is wrong (the merger's token expired). */
export const VIEW11 = repo('platform', 'billing', 'platform-billing', 'problem', 1, [
  // Its own merger: your account is the first repository's, the role accounts are not shared.
  ...ALL_DONE('Delta', 'maria.keller', null, { ref: '!47', at: hoursAgo(48) }).map((i) => (i.key === 'role_accounts'
    ? shared(item('role_accounts', 'bad', "The merger's access token expired on 2026-11-09.", 'token_expired'), null)
    : i.key === 'account' ? shared(i, FIRST) : i)),
])

/** View 12: connected the old way, no binding. */
export const VIEW12 = repo('northwind', 'docs-site', null, 'unfinished', 5, [
  shared(YOU, FIRST),
  shared(item('role_accounts', 'todo', 'No accounts are attached to this repository yet.', 'no_binding'), FIRST),
  item('crews', 'wait', 'None yet.'), item('access_check', 'wait', 'Not run yet.'),
  item('approvers', 'wait', 'Nobody yet.'), item('merging', 'wait', 'Off.'),
])

export const FORGE: Forge = {
  kind: 'gitlab', host: HOST, fallback: 'none',
  roles: { operator: 'gl-operator', automation: 'gl-automation', triager: 'gl-triager', merger: 'gl-merger' },
}
export const FORGE_OPERATOR_ONLY: Forge = { ...FORGE, roles: { operator: 'gl-operator' } }
export const GITHUB_FORGE: Forge = { kind: 'github', host: 'github.com', fallback: 'none', roles: { operator: 'gh-operator' } }

const cred = (ref: string, used_by: string[], status = 'ok'): Credential => ({ ref, kind: 'file', status, used_by })
export const CREDENTIALS: Credential[] = [
  cred('gl-operator', [`forge ${FORGE_ID}: operator`]), cred('gl-automation', [`forge ${FORGE_ID}: automation`]),
  cred('gl-triager', [`forge ${FORGE_ID}: triager`]), cred('gl-merger', [`forge ${FORGE_ID}: merger`]),
]

export const binding = (id: string, project: string, extra: { crews?: Record<string, string>; humans?: string[]; forge?: string } = {}) => ({
  id, forge: extra.forge ?? FORGE_ID, project, roles: {}, crews: extra.crews ?? {}, humans: extra.humans ?? [], connected: true,
})

export const VERIFY_PROBLEM: StoredVerify = {
  at: '2026-11-10T12:40:00+00:00', ok: false, stale: false,
  roles: [{ role: 'operator', login: 'maria.keller' }, { role: 'automation', login: 'ee-automation' }, { role: 'triager', login: 'ee-triager' }, { role: 'merger', login: 'ee-merger' }],
  problems: [{ code: 'branch_unprotected', detail: 'main is not protected' }], warnings: [],
}
export const VERIFY_OK: StoredVerify = { ...VERIFY_PROBLEM, at: '2026-11-10T13:02:00+00:00', ok: true, problems: [] }
/** A binding whose check never ran. */
export const VERIFY_NEVER: StoredVerify = { at: null, ok: null, stale: false, roles: [], problems: [], warnings: [] }

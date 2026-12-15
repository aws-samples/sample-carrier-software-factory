/** EE (#40): shapes of the setup and steps routes (`backend/ee_setup_routes.py`,
 *  `backend/ee_steps.py`). None of them carries a secret value. */

export type ForgeKind = 'gitlab' | 'github'
export type RoleName = 'operator' | 'automation' | 'triager' | 'merger'

/** One problem or warning: a code the page turns into a sentence and a fix. */
export interface SetupProblem {
  code: string
  /** `GET /setup/check` says `message`, binding verify says `detail`. */
  message?: string
  detail?: string
  role?: string
  /** #517, `automation_missing` of one repository: its binding, path and the address of its app-account row. */
  binding?: string
  project?: string
  link?: string
  /** #538, a warning of `GET /setup/check`: the one repository (`owner/name`) or code host it is
   * about; none when it is about the gateway as a whole. */
  where?: string
  /** What `where` names: a repository or a code host. */
  where_kind?: 'repository' | 'host'
  /** #538: the fix for this one warning when the backend knows it better than the code's text
   * (`factory_not_read_here`: the switch or step that keeps the repository's steps off). */
  fix?: string
}

/** #518: one line of `as_expected`, with the codes of the warnings it stands for. */
export interface SetupExpected {
  code: string
  detail: string
  codes: string[]
}

export interface SetupCheck {
  core: { version: string; install: string; agent_routes: boolean; core_patch: string; crew_channel?: string }
  app: { trusted: boolean; version: string }
  tools: { glab?: string | null; gh?: string | null; git?: string | null; git_version?: string | null }
  shims: ShimStatus
  roles: {
    problem: string | null
    forges: Record<string, { kind: string; host: string; automation: boolean }>
    /** Expiry of every token a role or crew uses (T10b); absent on older backends. */
    tokens?: TokenExpiry[]
    /** Per binding: whether the code host itself needs a person's approval (T18c). */
    forge_gates?: ForgeGate[]
  }
  problems: SetupProblem[]
  /** Not failures, `ok` stays true: a token that expires within 14 days, a merger secret crews can read. */
  warnings?: SetupProblem[]
  /** #518: the normal state of an added gateway, said once and never a warning; absent on older backends. */
  as_expected?: SetupExpected[]
  /** This gateway's Stop and Drain, and how many repositories it merges (#568); absent on older backends. */
  gateway?: GatewaySwitches
  ok: boolean
}

/** Whether the code host itself makes a person approve before the default branch
 * takes a merge, read as the merger (`ee_forge_gate.py`). */
export interface ForgeGate {
  binding: string
  forge: string
  kind: ForgeKind | null
  project: string
  state: 'enforced' | 'missing' | 'unavailable' | 'unverified'
  /** The rule that does it, when enforced. */
  via: string
  /** What is missing, or why it could not be read. */
  reasons: string[]
  /** With `enforced`: what could not be read and is left to the person. */
  caveats?: string[]
  read_as?: string
}

/** One role token's expiry as the code host reports it (`GET /setup/check`). */
export interface TokenExpiry {
  ref: string
  forge: string
  used_by: string[]
  /** `renews`: a GitHub App's token, issued again on use; `rejected`: the code host refused it. */
  state: 'ok' | 'expiring' | 'expired' | 'unknown' | 'renews' | 'rejected'
  expires_at: string | null
  days_left?: number | null
  /** Why an `unknown` expiry was not read (an error code), absent when the token has none. */
  reason?: string
}

export interface ShimStatus {
  available: boolean
  installed: boolean
  first_on_path: boolean
  dir?: string
  real?: Record<string, string>
}

/** A credential reference: where a secret is, never the secret. `status` is
 *  `ok`, `unchecked` or an error code. */
export interface Credential {
  ref: string
  kind: string
  status: string
  used_by: string[]
  app_id?: number
  installation_id?: number
  private_key?: string
}

export interface CredentialVerify {
  ref: string
  forge: string
  login: string | null
  /** Display name: for a GitLab access token's bot, the token's name. */
  name?: string | null
  kind: 'pat' | 'project-token' | 'group-token' | 'github-app'
  expires_at: string | null
}

/** A `PUT /credentials/{ref}` body for a GitHub App (the key is another reference). */
export interface GithubAppSpec {
  kind: 'github-app'
  app_id: number
  installation_id: number
  private_key: string
}

export interface Forge {
  kind: ForgeKind
  host: string
  roles: Partial<Record<RoleName, string>>
  fallback: string
}

export interface Binding {
  id: string
  forge: string
  project: string
  roles: Partial<Record<RoleName, string>>
  crews: Record<string, string>
  authors?: Record<string, { name?: string; email?: string }>
  connected: boolean
}

export interface BindingBody {
  forge: string
  project: string
  roles: Partial<Record<RoleName, string>>
  crews: Record<string, string>
  authors?: Record<string, { name?: string; email?: string }>
}

export interface RoleCheck {
  role: string
  ref?: string | null
  login?: string | null
  name?: string | null
  access_level?: number | 'unverified'
  expires_at?: string | null
  /** A GitHub App: its token is issued again on use. */
  token_renews?: boolean
  can_merge?: boolean | 'unverified'
  branch_protected?: boolean
  falls_back_to?: string
  owner_login?: boolean
  error?: string
}

export interface BindingVerify {
  binding: string
  forge: string
  project: string
  roles: RoleCheck[]
  problems: SetupProblem[]
  warnings: SetupProblem[]
  /** Absent on older backends. */
  forge_gate?: ForgeGate
  ok: boolean
}

/** One run of a step (`<app data>/steps/<binding>.<step>.jsonl`). */
export interface StepRun {
  run_id: string
  binding: string
  step: string
  kind?: string
  role?: string
  login?: string
  sha?: string
  trigger?: string
  started_at?: string
  ended_at?: string
  outcome: string
  error?: string
  exit_code?: number | null
  summary?: string
  actions?: string[]
}

export interface Step {
  binding: string
  step: string
  kind: string
  role?: string
  every_secs: number
  timeout_secs?: number
  running: boolean
  next_due_at: string | null
  last_run: StepRun | null
}

/** This gateway's state (`GET /gateway`). #568: there is no gateway-wide triager or merger
 * switch; each repository's Merging and triage block says who merges and who triages it.
 * *problem*: the switch file is unreadable, so the factory counts as stopped. */
export interface GatewaySwitches {
  problem: string | null
  /** #568: how many repositories this gateway merges; null when its role store cannot be read. */
  merges?: number | null
  /** #166: the factory is stopped on this gateway (also while *problem* is set). An
   * older backend sends none of these. */
  stopped?: boolean
  stopped_by?: string | null
  stopped_at?: string | null
  /** Crew turns and steps still running. */
  finishing?: number
  /** Whether this core can end a running turn (Hard stop). */
  hard_stop?: boolean
  /** Only in the answer to Hard stop. */
  hard_done?: boolean
  /** #393: the factory drains on this gateway: no new issue, then Stop. */
  draining?: boolean
  draining_by?: string | null
  draining_at?: string | null
  /** The issues this gateway's crews hold, counted only while draining. */
  held?: number | null
}

/** #602: how often this gateway looks at its release channel (`GET`/`PUT /release/look`, backend
 * `ee_release_notice.look_answer`): seconds, 0 being only at start and on "Check now". */
export interface ReleaseLook {
  every_secs: number
  /** Whether a person set it; without, `default` holds. */
  set: boolean
  default: number
  choices: number[]
  /** While the channel cannot be read, the looks wait at least this long. */
  backoff_secs: number
}

/** #271: what the last look at the release channel found (`GET /release/notice`,
 * backend `ee_release_notice.notice`). */
export interface ReleaseNotice {
  state: 'none' | 'offered' | 'other_core' | 'current' | 'unreadable' | 'no_channel' | 'later'
  checked_at: string | null
  installed: string | null
  version: string | null
  sha256: string | null
  /** The core the release is built for, and the one this gateway runs. */
  kirocrew: string | null
  core: string | null
  channel: string | null
  bundle_url: string | null
  /** The lines of the note's whole "What changed" section, as Markdown (#651). */
  changed: string[] | null
  /** #651: the note went on past its size limit inside that section. */
  changed_cut?: boolean
  /** #651: the release of this version on the code host, and the project the note's `#123`
   * names; null when the channel is not a GitLab project's package or the project was not read. */
  release_url?: string | null
  repository?: { provider: 'gitlab'; host: string; owner: string; repo: string } | null
  note_error: string | null
  error: string | null
  /** The phrase of the upgrade, said in the person's own Kiro Crew chat (until step 4). */
  phrase: string
  /** A rehearsal version (`-test.N`): offered only when the setting `release_channel` names
   * the address, and the notice says so. */
  rehearsal?: boolean
  from?: 'release_channel' | 'CHANNEL' | null
  /** #272: the update after the yes, and how it ended (design section 9); null when none was asked. */
  update?: ReleaseUpdate | null
  /** The factory's first gateway (it merges at least one repository, #568): Update asks that its added gateways went first. */
  first_gateway?: boolean
}

/** #272: `ee_release_update.result`. */
export interface ReleaseUpdate {
  kind: 'updating' | 'ok' | 'resume' | 'unchanged' | 'failed' | 'stopped'
  to: string | null
  from: string | null
  /** operation B's result (`factory.state.json`), or `download` when the bundle did not match. */
  result: string | null
  /** The step it runs or failed at. */
  step?: string | null
  reason?: string | null
  /** The last lines the upgrade printed. */
  lines: string[]
  requested_at?: string | null
  ended_at?: string | null
  /** On `ok` on the first gateway: one chat per repository for the repository part. */
  finish?: { repository: string; message: string }[]
}

/** `PUT /gateway`: Stop / Hard stop / Resume (#166) and Drain (#393); #568: no gateway-wide switch. */
export type GatewayBody =
  | { stopped: true; hard?: true }
  | { stopped: false }
  | { draining: true }

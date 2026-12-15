/**
 * EE: the routes behind the per-repository "what is left" block and the state
 * marks in the left rail. This file is the only place that names them, so a
 * change of the route contract is a change here.
 *
 *   GET  /repos/state                 every connected repository's setup state, no code-host calls
 *   GET  /bindings/{id}/verify        the last stored access check
 *   PUT  /bindings/{id}/approvers     who may approve merges
 *   PUT  /bindings/{id}/merger        merging after approval, on or off
 *   PUT  /bindings/{id}/triager       triage of this repository on this gateway, on or off (#496)
 *   GET  /bindings/{id}/roles         the merger's and the triager's rows of "Merging and triage" (#496)
 *   PUT  /bindings/{id}/roles/{role}/token       a pasted token, checked on the code host and stored
 *   POST /bindings/{id}/roles/{role}/token/read  the token itself, for the eye and "Copy" (owner only, audited)
 *   POST /bindings/{id}/roles/{role}/create      a new account for the role on this gateway, on GitLab (#517)
 *   POST /bindings/{id}/roles/{role}/rotate      a new token for the same account, the old one revoked (#517)
 *   POST /repos/connect               "Finish setup" for a repository connected without a binding
 */
import { useQuery } from '@tanstack/react-query'

import { eeId, setupCall, type RepoRef } from '../api'
import type { Binding, BindingVerify } from './setupTypes'

export type LineKey = 'account' | 'role_accounts' | 'crews' | 'access_check' | 'approvers' | 'merging'
export type LineState = 'done' | 'todo' | 'wait' | 'warn' | 'bad' | 'checking'

export interface RepoStateItem {
  /** One of `LineKey`; an unknown key is shown as it is. */
  key: string
  state: LineState
  detail: string
  code?: string
  /** On `account` and `role_accounts`: the repository connected earlier on this code host that uses the same account(s), or null. */
  shared_with?: string | null
  /** On `role_accounts` and `crews` when every account of the line was created by the app: when, and until when. */
  created_at?: string | null
  expires_at?: string | null
  /** On `merging` while it is on: the last merge, or null when there was none yet. */
  last_merge?: { ref: string; at: string } | null
  /** The crews line while a crew has no account of its own: how many crews can start (#56). */
  can_start?: number
  /** On `factory` with the code `factory_not_installed`: the factory's files that are not on the default branch. */
  missing?: string[]
  /** On `factory` with the code `factory_unreadable`: the factory's files that are there and cannot be used. */
  unreadable?: string[]
}

/** The code of the `factory` line where no step of the repository runs on this gateway, so the gateway has not read its factory. */
export const FACTORY_NOT_READ_HERE = 'factory_not_read_here'

/** The repository's counterpart of the app, as the last step run found it on the default branch. */
export interface FactoryState {
  /** `unknown`: not read on this gateway (`read_here` false), or no step run has looked yet. */
  state: 'installed' | 'missing' | 'unreadable' | 'unknown'
  /** Whether a step of the repository runs on this gateway, so that every run reads the files again. */
  read_here: boolean
  config: 'ok' | 'unreadable' | 'absent' | null
  merger_file: 'ok' | 'unreadable' | 'absent' | null
  missing: string[]
  unreadable: string[]
  /** What merges for this repository: the factory's own merger file, the built-in merger, another command, or no step. */
  merger_step: 'factory' | 'builtin' | 'other' | null
  /** The steps the repository has in this gateway's config, whether they run here or not. Absent on an older gateway. */
  steps?: string[]
  /** Why none of them runs here; empty when one does or there is none. */
  stopped_by?: ('shims_down' | 'triager_no_account' | 'merger_no_account' | 'merging_off' | 'triage_off')[]
  /** #708: this gateway merges the repository (Merges here on, an account of its own). Absent on an older gateway. */
  merger_here?: boolean
}

export interface RepoState {
  host: string
  owner: string
  repo: string
  /** Null for a repository connected without its accounts. */
  binding: string | null
  status: 'working' | 'unfinished' | 'problem'
  left: number
  items: RepoStateItem[]
  /** When its binding was first written; null without one, and for a binding older than this field. */
  connected_at?: string | null
  /** Absent on a gateway from before the factory was read. */
  factory?: FactoryState
  /** #579: the repository's copy of the factory when it is older than this gateway's release; null otherwise. */
  copy?: CopyBehind | null
}

/** #579: a copy of the factory older than the gateway's release, and the phrase that brings it there. */
export interface CopyBehind {
  /** The copy's release; null for a copy whose record names none. */
  copy: string | null
  gateway: string
  phrase: string
  message: string
}

/** `POST /bindings/{id}/factory-merger`: what would change (or did), as `ee-config` reports it. */
export interface FactoryMergerPlan {
  applied: boolean
  changes: { op: string; kind: string; id: string; fields?: string[]; error?: string; detail?: string }[]
  /** The same as the table `ee-config plan` prints. */
  text: string
  /** Sent back with the change: the gateway refuses when the plan is no longer this one. */
  digest: string
  summary: {
    merger: { was: 'builtin' | 'other' | null; run: string[] }
    /** What decides once the change is made: factory.yml's people and the tiers it merges with no approval, as the
     * last step run read them; the people this page named until now; the people that are accounts of this app. */
    decides: { humans: string[]; automerge: string[]; triager: string[]; feature_branches: string; page_humans: string[]; own_accounts: string[] }
    /** The merger's GitHub App, as the last access check read it, lacks these rights of the factory's merger. Absent when it lacks none or was not read. */
    merger_rights?: { login: string; missing: string }
    triager: { name: string; scope: string[]; prompt_file: string } | null
    /** The tier labels of factory.yml that become writable for crews. */
    labels: string[]
    notes: ('accounts_not_compared' | 'own_accounts_unchecked' | 'no_tier_labels' | 'no_triage_prompt' | 'triager_exists' | 'no_triager_account' | 'triage_name_taken' | 'triage_off_repo' | 'triager_scope_narrowed')[]
    /** #573: an existing triager whose scope can take an issue factory.yml leaves out gets the new triager's scope. */
    triager_scope?: { name: string; was: string[]; now: string[] }
    /** #573: every narrowed triager crew; `triager_scope` is the first of them. */
    triager_scopes?: { name: string; was: string[]; now: string[] }[]
  }
}

/** The stored result of the last access check, with when it ran; `at` is null when it never ran. */
export type StoredVerify = Pick<BindingVerify, 'problems' | 'warnings' | 'roles'> & { at: string | null; ok: boolean | null; stale?: boolean }

/** One row of "Merging and triage" (`GET /bindings/{id}/roles`, #496, #517). It never carries a token. */
export interface RoleRow {
  role: 'merger' | 'triager' | 'automation'
  /** The reference the role uses here; automation's when the role has none of its own (`automation`). */
  ref: string | null
  /** How it is held on this gateway: a token, a GitHub App, a placeholder of an added gateway, or nothing. */
  /** #568: a merger or triager with no account of its own here is `none`; it never acts as automation. */
  holding: 'token' | 'github-app' | 'none'
  automation: boolean
  /** Whether this gateway holds the role's secret for this repository. */
  held: boolean
  account?: { name: string | null; login: string | null; expires_at: string | null; days_left?: number | null; state?: string | null }
  app?: { id: number | null; name: string | null }
  /** The other repositories that use the same account for it (a group token, or one account on the code host). */
  shared_with: string[]
  /** Whether a token saved here replaces that shared account for all of them; else this repository gets its own. */
  replaces_shared?: boolean
  /** Whether the eye and "Copy" can show it: a token this gateway holds. */
  readable: boolean
  /** This repository's own switch for the role; null for the app's account, which has none. */
  switch: boolean | null
  /** #517: "Create" is offered (no account of its own on this gateway, on GitLab). */
  can_create?: boolean
  /** #517: "Rotate" is offered (a token of its own that this gateway holds, on GitLab). */
  can_rotate?: boolean
  /** Whether it runs here: held, switched on, and not off for the whole gateway. */
  on: boolean
  why_off: string | null
}

export interface RoleRows { id: string; project: string; rows: RoleRow[] }

/** #708: `PUT /bindings/{id}/merger`. Turned on where the factory is in the repository and its merger is
 * not the step yet, nothing is switched: `needs_yes` asks for a yes to the factory's merger plan first. */
export interface MergerSwitch { id: string; enabled: boolean; needs_yes?: 'factory_merger' }

/** #708: `PUT /bindings/{id}/triager`. Turned on, it makes the `Triage` crew where the factory and its
 * triage prompt are in the repository and no crew triages it: `made` names it, else `note` says why not. */
export interface TriagerSwitch { id: string; enabled: boolean; triage_crew?: { made: string | null; note: string | null } }

/** `GET /bindings` also says who approves merges. */
export type BindingWithHumans = Binding & { humans?: string[] }

export const repoSetupApi = {
  state: () => setupCall<{ repos: RepoState[] }>('GET', '/repos/state'),
  storedVerify: async (binding: string) =>
    setupCall<StoredVerify>('GET', `/bindings/${eeId(binding, 'Binding id')}/verify`),
  setApprovers: async (binding: string, humans: string[]) =>
    setupCall<unknown>('PUT', `/bindings/${eeId(binding, 'Binding id')}/approvers`, { humans }),
  setMerger: async (binding: string, enabled: boolean) =>
    setupCall<MergerSwitch>('PUT', `/bindings/${eeId(binding, 'Binding id')}/merger`, { enabled }),
  setTriager: async (binding: string, enabled: boolean) =>
    setupCall<TriagerSwitch>('PUT', `/bindings/${eeId(binding, 'Binding id')}/triager`, { enabled }),
  roles: async (binding: string) => setupCall<RoleRows>('GET', `/bindings/${eeId(binding, 'Binding id')}/roles`),
  /** The token goes in this one request body; the answer carries none. */
  saveToken: async (binding: string, role: RoleRow['role'], value: string) =>
    setupCall<RoleRows>('PUT', `/bindings/${eeId(binding, 'Binding id')}/roles/${role}/token`, { value }),
  /** Only on the person's click on the eye or "Copy": each call is one line in the gateway's audit log. */
  readToken: async (binding: string, role: RoleRow['role']) =>
    setupCall<{ value: string }>('POST', `/bindings/${eeId(binding, 'Binding id')}/roles/${role}/token/read`, {}),
  /** #517: a new account for the role, made on GitLab with the person's token; the answer carries no token. */
  createRole: async (binding: string, role: RoleRow['role']) =>
    setupCall<RoleRows>('POST', `/bindings/${eeId(binding, 'Binding id')}/roles/${role}/create`, {}),
  /** #517: a new token for the same account; GitLab revokes the old one. The answer carries no token. */
  rotateRole: async (binding: string, role: RoleRow['role']) =>
    setupCall<RoleRows>('POST', `/bindings/${eeId(binding, 'Binding id')}/roles/${role}/rotate`, {}),
  connect: (url: string) => setupCall<{ binding: string }>('POST', '/repos/connect', { url }),
  /** The plan of the factory's merger (#708: shown before it takes over); with the *digest* of a plan that was shown, the change itself. */
  factoryMerger: async (binding: string, digest?: string) =>
    setupCall<FactoryMergerPlan>('POST', `/bindings/${eeId(binding, 'Binding id')}/factory-merger`,
      digest ? { apply: true, expected: digest } : {}),
}

/** Under the setup key, so every setup write (which invalidates that key) reads the state again. */
export const REPOS_STATE_KEY = ['issue-radar-ee', 'setup', 'repos-state'] as const

/** One request for every repository; the rail rows and the block share it. */
export function useReposState() {
  return useQuery({ queryKey: REPOS_STATE_KEY, queryFn: () => repoSetupApi.state(), refetchInterval: 30_000, retry: false })
}

/** The entry of *ref*: host, owner and name, so one name on two hosts stays two repositories. */
export function stateOf(repos: RepoState[] | undefined, ref: RepoRef): RepoState | undefined {
  const fallback = ref.provider === 'gitlab' ? 'gitlab.com' : 'github.com'
  const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()
  return (repos ?? []).find((r) => same(r.host || fallback, ref.host || fallback) && same(r.owner, ref.owner) && same(r.repo, ref.repo))
}

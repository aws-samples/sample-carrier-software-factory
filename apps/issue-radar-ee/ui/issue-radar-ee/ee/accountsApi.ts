/**
 * EE: the accounts routes: the list behind the Accounts page (Settings → General →
 * Accounts) and the ones that create accounts on the code host for the person.
 * This file is the only place that names them, so a change of the route contract
 * is a change here.
 *
 *   GET  /accounts          every account, from stored state, no code-host calls
 *   POST /accounts/check    the same rows, freshly checked (one `ref`, or all)
 *   POST /accounts/plan     what "Create the accounts for me" would do, or why it cannot
 *   POST /accounts/create   create ONE account (the block calls it once per row);
 *                           with `replace`, a new token for a broken account
 *   POST /accounts/{ref}/renew            a new token for an account the app made; the old one is revoked
 *   POST /accounts/{ref}/remove/preview   what stops if the account is removed; nothing is changed
 *   POST /accounts/{ref}/remove           remove it (`confirm` repeats the reference)
 *
 * No request and no answer carries a token: the gateway stores what the code host
 * returns and answers with the account's name and expiry only.
 */
import { useQueries, useQuery } from '@tanstack/react-query'

import { eeId, setupCall } from '../api'
import type { RoleName } from './setupTypes'

export type AccountState = 'working' | 'expiring' | 'expired' | 'rejected' | 'unknown' | 'unused'
export type AccountKind = 'pat' | 'group-token' | 'project-token' | 'github-app' | 'unknown'

export interface Account {
  /** The credential reference: a name, never the secret. */
  ref: string
  /** For an account nothing uses: what it was last used as. `fallback`: named only as a code host's
   * fallback (in use, never `unused`; it answers for every role
   * without an account of its own on that code host, so `used_by` lists no repository). `unknown`: no use is known. */
  role: RoleName | 'crew' | 'fallback' | 'unknown'
  crew?: { id: string; name: string }
  /** The code host's id in the setup. Null for an account nothing names whose host has no entry in the setup
   * (then `host` may still be known), or that was never assigned and never checked (then `host` is null too). */
  forge: string | null
  host: string | null
  kind: AccountKind
  /** The group, project or organization the account belongs to. */
  scoped_to?: string
  /** The code host's user name (a generated one for a GitLab access token's bot); null before the first check. */
  login: string | null
  /** The token's name for a GitLab access token, else a display name. */
  name?: string
  /** One entry per repository, in the backend's order. Empty also for an account in use that no repository is listed for. */
  used_by: { binding: string; project: string; as: string }[]
  expires_at: string | null
  /** A GitHub App: its token is issued again on use. */
  renews: boolean
  days_left?: number
  state: AccountState
  storage: 'file' | 'vault' | 'other'
  created_by: 'app' | 'person' | 'unknown'
  created_at?: string
  access?: string
  scopes?: string[]
  last_check?: { at: string; ok: boolean; code?: string }
  actions: ('check' | 'renew' | 'replace' | 'remove')[]
}

export interface AccountsList {
  accounts: Account[]
  counts: { total: number; working: number; expiring: number; expired: number; rejected: number; unused: number }
}

export interface PlanAccount {
  role: RoleName | 'crew'
  crew?: { id: string; name: string }
  /** The token's name on the code host, for example `ee-merger`. */
  name: string
  access: string
  scopes: string[]
  /** Already created and working: nothing new is made for it. */
  exists: boolean
}

export interface AccountsPlan {
  can_create: boolean
  /** Why not: `not_maintainer`, `plan_has_no_tokens`, `tokens_disabled`, `operator_not_a_person`, `token_scope`, `forge_unsupported`, `unknown`. */
  reason?: string
  /** The person whose rights would create the accounts, with their real role there (null for none).
   * Absent when the plan refused before it read them. */
  as?: { login: string | null; access?: string | null }
  scope?: 'group' | 'project'
  scoped_to?: string
  expires_at?: string
  accounts: PlanAccount[]
}

export interface CreatedAccount {
  ref: string
  role: RoleName | 'crew'
  crew?: { id: string; name: string }
  /** Null when the check after the create could not read it; the account is there all the same. */
  login: string | null
  name: string
  kind: string
  scoped_to?: string
  expires_at?: string | null
}

export const accountsApi = {
  list: () => setupCall<AccountsList>('GET', '/accounts'),
  check: (ref?: string) => setupCall<AccountsList>('POST', '/accounts/check', ref ? { ref } : {}),
  plan: (binding: string, crew?: string) => setupCall<AccountsPlan>('POST', '/accounts/plan', crew ? { binding, crew } : { binding }),
  /** What is created is fixed on the server from the role: the body names a binding and a role or a crew, nothing else. */
  create: (binding: string, who: { role: string } | { crew: string }) => setupCall<CreatedAccount>('POST', '/accounts/create', { binding, ...who }),
  /** A new token for a broken account (the Accounts page). What is created is fixed on the server from the role. */
  createAgain: (binding: string, who: { role: string } | { crew: string }) =>
    setupCall<CreatedAccount>('POST', '/accounts/create', { binding, ...who, replace: true }),
  /** Only on the person's click. The body is empty: what is renewed is the account of the reference. */
  renew: async (ref: string) => setupCall<RenewedAccount>('POST', `/accounts/${eeId(ref, 'Reference name')}/renew`, {}),
  removePreview: async (ref: string) => setupCall<RemovePreview>('POST', `/accounts/${eeId(ref, 'Reference name')}/remove/preview`, {}),
  remove: async (ref: string) => setupCall<RemovedAccount>('POST', `/accounts/${eeId(ref, 'Reference name')}/remove`, { confirm: ref }),
}

export interface RenewedAccount {
  ref: string
  expires_at?: string | null
  /** The new bot's login; null when its first check did not pass. */
  login: string | null
  /** False: the old token could not be revoked and stays valid on the code host until its own expiry, unused. */
  old_revoked: boolean
  /** False: the renewal could not be noted as the app's; the account now reads as pasted. */
  recorded: boolean
  /** With `recorded: false`: the code host's IDs of both tokens, for the person to revoke there later. */
  old_token_id?: number
  new_token_id?: number
  /** With `old_revoked: false`: the older token, which the person has to revoke; `message` says which of the two. */
  old_token?: { id: number; expires_at: string | null }
  message?: string
  strays?: Strays
}

/** Other live tokens of the account's name on the code host that this app does not hold. Listed, never revoked. */
export interface Strays {
  /** False: the list could not be read. */
  checked: boolean
  /** The code host's IDs; no secret. */
  found?: number[]
  /** False: one of this gateway's accounts could not be told apart, so a token pasted here may be among them. */
  held_known?: boolean
}

export interface RemovePreview {
  ref: string
  login: string | null
  /** One entry per repository that uses the account, and one without a repository for a use on the code
   * host that no repository takes (the fallback account); empty for an account nothing uses.
   * `then`: what acts in its place afterwards (`nothing`, `automation`, `owner_login`). */
  stops: { binding: string | null; project: string | null; as: string; effect: string; then?: string }[]
  /** `revoke`: a token the app made, revoked on the code host. `none`: forgotten here only. */
  on_forge: 'revoke' | 'none'
  /** The person's own token while a repository uses it: remove will refuse. */
  refused?: string
}

export interface RemovedAccount {
  removed: boolean
  /** `none`: forgotten here only, also when the stored secret was not the token the app made. */
  on_forge: 'revoked' | 'none'
  /** The code host's ID (no secret) of a token the app made that was NOT revoked, and the group or project the record says it is in. */
  left_token_id?: number
  left_token_place?: string | null
  /** With `left_token_id`: the gateway's sentence about that token, shown as it is. */
  message?: string
  /** Not from the route: the repositories the preview named as losing their merger, kept by the page for the line after the remove. */
  merging_off?: string[]
  strays?: Strays
}

/** Renew is offered only for an account the app made: a pasted one is not renewed by the gateway. */
export function canRenew(a: Pick<Account, 'actions' | 'created_by'>): boolean {
  return a.actions.includes('renew') && a.created_by === 'app'
}

/** One row of the block: a role, or a crew by its id. */
export const accountKey = (a: Pick<PlanAccount, 'role' | 'crew'>) => (a.crew ? `crew:${a.crew.id}` : a.role)

/** Under the setup key, so every setup write (which invalidates that key) plans again.
 * A plan asks the code host, so it is not read again on focus. */
export const planQuery = (binding: string, crew?: string) => ({
  queryKey: ['issue-radar-ee', 'setup', 'accounts-plan', binding, crew ?? ''] as const,
  queryFn: () => accountsApi.plan(binding, crew),
  retry: false, refetchOnWindowFocus: false,
})

export function useAccountsPlan(binding: string | null | undefined, enabled: boolean) {
  return useQuery({ ...planQuery(binding ?? ''), enabled: enabled && !!binding })
}

/** One plan per crew that has no account yet. */
export function useCrewPlans(binding: string | null | undefined, crews: readonly string[], enabled: boolean) {
  return useQueries({ queries: crews.map((id) => ({ ...planQuery(binding ?? '', id), enabled: enabled && !!binding })) })
}

/** Under the setup key, so every setup write (which invalidates that key) reads the list again. */
export const ACCOUNTS_KEY = ['issue-radar-ee', 'setup', 'accounts'] as const

/** One request for the page and the rail's mark. */
export function useAccounts() {
  // No polling of a route that just failed (an older backend has none): the next setup write or "Try again" reads it.
  return useQuery({
    queryKey: ACCOUNTS_KEY, queryFn: () => accountsApi.list(), retry: false,
    refetchInterval: (q) => (q.state.status === 'error' ? false : 30_000),
  })
}

/** What "Signs in as" shows: a GitLab access token by its name, everything else by its login. */
export function signsInAs(a: Pick<Account, 'kind' | 'login' | 'name'>): string | null {
  return ((a.kind === 'group-token' || a.kind === 'project-token') && a.name) || a.login
}

/** An account whose last check could not be done (the code host did not answer, the secret could not be read): not the same as never checked. */
export function checkFailed(a: Pick<Account, 'state' | 'last_check'>): boolean {
  return a.state === 'unknown' && a.last_check?.ok === false
}

/** An account that no longer signs in: what the rail's mark and the row's box are for. */
export function isBroken(a: Pick<Account, 'state'>): boolean {
  return a.state === 'rejected' || a.state === 'expired'
}

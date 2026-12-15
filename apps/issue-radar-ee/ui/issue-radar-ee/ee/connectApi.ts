/**
 * EE: the three calls the connect dialog makes (`ee/EeConnectDialog.tsx`). They are
 * kept in this one file so the dialog and its tests depend on these shapes only.
 *
 * Owner-only routes: same-origin cookie, JSON on every write. The access token goes
 * in the body of `POST /repos/connect` once and nowhere else: not in a URL, not in
 * a log, not in an error. Nothing here logs a request or its body.
 */
import { SetupApiError, type RepoRef } from '../api'
import type { RoleName } from './setupTypes'

const API = '/api/apps/issue-radar-ee'

/** How far an account reaches: a group or project access token, a person's own
 * token, a GitHub App, or `unknown` when the code host did not say. */
export type AccountScope = 'group' | 'project' | 'user' | 'app' | 'unknown'

export interface ConnectPreviewRole {
  role: RoleName
  /** Null until the account's login has been read from the code host. */
  login: string | null
  /** Whether this account can work in the repository being connected. */
  reaches: boolean
  scope: AccountScope
  /** The group or project the account is tied to, when the code host names it. */
  scoped_to?: string
}

/** What connecting *url* would use, read before anything is written. */
export interface ConnectPreview {
  host: string
  project: string
  /** The code host entry this address already has, or null for a new one. */
  forge: string | null
  host_allowed: boolean
  /** The person's own account on that code host, or null when a token is needed.
   * `reaches` (#679): the repository was read with that stored token: true when it
   * read, false when the token may not see it, null (or absent, an older gateway)
   * when it could not be told. `not_carried`: left off this gateway on purpose. */
  operator: { login: string | null; reaches?: boolean | null; not_carried?: boolean } | null
  roles: ConnectPreviewRole[]
  already_connected: boolean
}

export interface ConnectResult {
  binding: string
  repo: RepoRef
}

export interface AllowHostResult {
  host: string
  /** The address is allowed, but only after Kiro Crew restarts. */
  restart_required?: boolean
}

async function call<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    let code = ''
    let message = ''
    try {
      const answer = (await r.json()) as { error?: unknown; message?: unknown }
      if (typeof answer.error === 'string') code = answer.error
      if (typeof answer.message === 'string') message = answer.message
    } catch { /* not JSON: a missing route or a proxy page */ }
    throw new SetupApiError(r.status, code, message)
  }
  try {
    return (await r.json()) as T
  } catch {
    // A 200 that is not JSON: the dashboard's page, not this route.
    throw new SetupApiError(r.status, 'not_json', '')
  }
}

export const eeConnectApi = {
  preview: (url: string) => call<ConnectPreview>('/repos/connect/preview', { url }),
  /** *operatorToken* is sent only when the person typed one; *via* (#389), the address of
   * the local sign-in proxy of a GitLab behind single sign-on, only when one was given. */
  connect: (url: string, operatorToken?: string, via?: string) =>
    call<ConnectResult>('/repos/connect', {
      url,
      ...(operatorToken ? { operator_token: operatorToken } : {}),
      ...(via ? { via } : {}),
    }),
  allowHost: (host: string) => call<AllowHostResult>('/forges/allow-host', { host }),
}

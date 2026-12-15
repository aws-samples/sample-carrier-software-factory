/** EE (U1): who an action in a repository is recorded as. `GET /acting-as`. */

/** A role's login on the code host and, when issues live elsewhere, on the tracker.
 *  An empty string means the login could not be read (shown as "unknown"). */
export interface RoleLogins {
  code_host: string
  tracker?: string
}

export interface ActingAs {
  owner: string
  repo: string
  provider?: string
  host?: string
  /** False when no per-role identities are configured: every action, a person's
   *  or a crew's, is then recorded under the one gateway login. */
  per_role: boolean
  /** `'redmine'` when this repository's issues live in a separate tracker. */
  tracker: string
  /** True when an ee-config bundle left the person's (operator) token out: their
   *  dashboard actions are refused on this gateway (T19). */
  you_not_carried?: boolean
  you: RoleLogins
  background: RoleLogins
  /** Empty when no merger identity is configured. */
  merge: Partial<RoleLogins>
  crews: Record<string, RoleLogins>
}

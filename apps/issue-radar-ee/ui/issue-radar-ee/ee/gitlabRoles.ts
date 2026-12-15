/**
 * EE (#127): a member's role in GitLab's own words. The backend maps GitLab's access
 * levels onto GitHub's role names (`gitlab_normalization._ACCESS_LEVEL_ROLES`: 50 admin,
 * 40 maintain, 30 write, 20 triage, 10 read), and the rest of the app reads those names
 * for permissions, so they stay as they are. Only the label changes: on GitLab a
 * Reporter showed as "Triage", which next to an issue's author read as if the Triage
 * crew had opened it, and the setup page already says Developer and Maintainer.
 */
import { createContext } from 'react'

import { isGitlab } from '../lib/links'
import type { RepoRef } from '../api'

/** The active repository, provided by `IssueRadarProvider` for the role badges. */
export const ActiveRepoCtx = createContext<RepoRef | null>(null)

const GITLAB_ROLE: Record<string, string> = {
  admin: 'Owner', maintain: 'Maintainer', write: 'Developer', triage: 'Reporter', read: 'Guest',
}

/** GitLab's name of *role* on a GitLab repository, else `null` (the caller's own label). */
export function gitlabRoleLabel(role: string, ref?: Pick<RepoRef, 'provider'> | null): string | null {
  return ref && isGitlab(ref) && Object.prototype.hasOwnProperty.call(GITLAB_ROLE, role) ? GITLAB_ROLE[role] : null
}

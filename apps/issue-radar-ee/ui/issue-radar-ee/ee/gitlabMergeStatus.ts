/**
 * EE (#131): GitLab's `detailed_merge_status` in words on a merge request's sidebar.
 * Upstream labels only GitHub's `mergeable_state` (clean, dirty, blocked, …), so on GitLab
 * every status read "Unknown", even `mergeable`, while the Merge button showed (the app
 * counts `mergeable` as ready, `lib/wireValues.ts` MERGE_READY_STATES). The backend passes
 * GitLab's status through as `mergeable_state` (`gitlab_client`, the merge request detail).
 * Statuses: https://docs.gitlab.com/api/merge_requests/#merge-status
 */
import { isGitlab } from '../lib/links'
import type { RepoRef } from '../api'

const GITLAB_MERGE_STATUS: Record<string, string> = {
  mergeable: 'Mergeable',
  not_approved: 'Needs approval',
  approvals_syncing: 'Checking',
  checking: 'Checking',
  unchecked: 'Checking',
  preparing: 'Checking',
  ci_must_pass: 'Pipeline must pass',
  ci_still_running: 'Pipeline running',
  conflict: 'Conflicting',
  need_rebase: 'Needs rebase',
  draft_status: 'Draft',
  discussions_not_resolved: 'Open threads',
  requested_changes: 'Changes requested',
  blocked_status: 'Blocked by another merge request',
  merge_request_blocked: 'Blocked by another merge request',
  not_open: 'Not open',
  broken_status: 'Cannot merge',
  external_status_checks: 'Status checks must pass',
  jira_association_missing: 'No Jira issue linked',
  security_policy_violations: 'Security policy',
  merge_time: 'Waits for its merge time',
  title_regex: 'Title does not match the rule',
  commits_status: 'Commits need a fix',
  locked_paths: 'Locked paths',
  locked_lfs_files: 'Locked LFS files',
  // The legacy `merge_status` of older GitLab servers (no `detailed_merge_status`): it says
  // only whether there are conflicts, so `can_be_merged` is not "Mergeable" (wireValues.ts).
  can_be_merged: 'No conflicts',
  cannot_be_merged: 'Conflicting',
  cannot_be_merged_recheck: 'Checking',
  cannot_be_merged_rechecking: 'Checking',
}

/** The words for *state* on a GitLab repository: a status this table does not know reads
 * as itself in words ("some_new_status" -> "some new status"), not "Unknown". `null` off
 * GitLab, where upstream's labels stay. */
export function gitlabMergeLabel(state: string, ref?: Pick<RepoRef, 'provider'> | null): string | null {
  if (!ref || !isGitlab(ref) || !state) return null
  const key = state.toLowerCase()
  if (Object.prototype.hasOwnProperty.call(GITLAB_MERGE_STATUS, key)) return GITLAB_MERGE_STATUS[key]
  const words = key.replace(/_/g, ' ').trim()
  return words ? words[0].toUpperCase() + words.slice(1) : null
}

/**
 * EE (#57): the issue list when the code host has none to show. Without this the
 * list said "No matching Issues. Try clearing a filter in the sidebar." to a
 * repository with no issues at all, where no filter is set to clear.
 *
 * Shown only when the list the code host gave is itself empty (:func:`showNoIssues`):
 * the context's `issues`, read for the chosen state before any search, sidebar
 * filter or "Needs you" row narrows it. A list that is empty only because of those
 * keeps the upstream words (`ListEmptyState`). The words name the state the list
 * shows ("No open issues", "No closed issues"): only that state's list is read, so
 * the page cannot tell an empty repository from one whose issues are all in the
 * other state. The link files one on the code host itself. GitHub and GitLab only:
 * Azure DevOps has work items and no `<issues>/new` page, so it keeps the upstream
 * words.
 */
import { CircleDashed } from 'lucide-react'

import type { RepoRef } from '../api'
import { issuesUrlFor, providerKeyOf, providerTerms } from '../lib/links'
import type { StateFilter } from '../lib/types'
import { NO_ISSUES } from './issuesCopy'

/** Whether the empty list is the code host's own, not a search's or a filter's. `updatedAt`
 * is when this state's list was last read (`issuesUpdatedAt`): 0 while the page still
 * shows the other state's list as a placeholder, which is not this state's answer. */
export function showNoIssues(o: {
  active: RepoRef | null | undefined; loading: boolean; error: unknown; issues: readonly unknown[] | undefined
  updatedAt: number
}): boolean {
  return Boolean(o.active) && providerKeyOf(o.active ?? undefined) !== 'azure' && !o.loading && !o.error
    && o.updatedAt > 0 && Array.isArray(o.issues) && o.issues.length === 0
}

/** Where a person files a new issue on GitHub or GitLab. */
export function newIssueUrl(ref: RepoRef): string {
  return `${issuesUrlFor(ref)}/new`
}

export default function NoIssuesYet({ active, state }: { active: RepoRef; state: StateFilter }) {
  const host = providerTerms(active).providerName
  return (
    <div data-testid="ee-no-issues" className="flex-1 min-h-0 flex flex-col items-center justify-center gap-2.5 text-center px-6">
      <CircleDashed size={26} className="text-muted opacity-50" strokeWidth={1.5} aria-hidden />
      <div className="text-[13px] text-muted">{NO_ISSUES.title[state]}</div>
      <div className="text-[11.5px] text-muted opacity-70">
        <a href={newIssueUrl(active)} target="_blank" rel="noreferrer" className="text-accent underline cursor-pointer">
          {NO_ISSUES.file(host)}
        </a>
      </div>
    </div>
  )
}

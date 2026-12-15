/**
 * EE (#126): the open merge request list when the code host has none open.
 * Without this the list said "No matching Merge Requests. Try clearing a filter in the
 * sidebar." where only the default "Open" filter is set and no merge request is open,
 * so there is no filter to clear. The issue list has the same rule (`NoIssuesYet`, #57).
 *
 * Shown only on the open tab, when the open list the code host gave is itself empty
 * (:func:`showNoPulls`), whatever search, label, draft, member or "Needs you" pick is
 * set: with no open merge request at all, "No open merge requests" is the true reason
 * the list is empty, and clearing a filter would show nothing more. A list that is
 * empty only because of those keeps the upstream words (`ListEmptyState`), and so does
 * a person filter (its rows come from a search, not the open list). Not on the merged
 * or closed tab: those read one page of the closed set (the 100 most recently
 * updated), so an empty tab does not mean none exist.
 */
import { CircleDashed } from 'lucide-react'

import type { PullRequest } from '../api'
import type { PrStateFilter } from '../lib/types'
import { NO_PULLS } from './issuesCopy'

/** Whether the open tab shows the code host's own empty open list (read in full). */
export function showNoPulls(o: {
  loading: boolean; error: unknown; pulls: readonly PullRequest[] | undefined; state: PrStateFilter
  personFilter: boolean; updatedAt: number
}): boolean {
  return o.state === 'open' && !o.loading && !o.error && !o.personFilter && o.updatedAt > 0
    && Array.isArray(o.pulls) && o.pulls.length === 0
}

export default function NoPullsYet({ state, plural }: { state: 'open'; plural: string }) {
  return (
    <div data-testid="ee-no-pulls" className="flex-1 min-h-0 flex flex-col items-center justify-center gap-2.5 text-center px-6">
      <CircleDashed size={26} className="text-muted opacity-50" strokeWidth={1.5} aria-hidden />
      <div className="text-[13px] text-muted">{NO_PULLS.title(state, plural)}</div>
    </div>
  )
}

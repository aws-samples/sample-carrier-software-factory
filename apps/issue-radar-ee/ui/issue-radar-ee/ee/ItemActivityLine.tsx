/**
 * EE (#711): on the page of an issue or a merge request, the newest line of the Activity log about
 * it ("Woken Cigar at 21:46 UTC: scope-label", "Waiting: Cigar is at its limit of 3, Butterfly is
 * paused.", "No crew takes this: no scope covers `factory, tier::2`."), with a link to the tab
 * "Activity" filtered to it (`#/activity?binding=<id>&number=<n>`).
 *
 * The line is the log's own (`GET /activity?number=<n>`, `backend/ee_activity.py`), written by the
 * process that saw it; the words of "what the gateway is set to do and cannot" are
 * `backend/ee_should.py`'s. The log's repositories (`repos`) tell which binding is this page's
 * repository, so a line of another repository with the same number is never shown. Nothing about
 * the item: no line. A read that failed says so, with "Try again". The text is shown as text.
 */
import { useQuery } from '@tanstack/react-query'
import { History } from 'lucide-react'

import type { RepoRef } from '../api'
import { activityApi, clock, REFRESH_MS, type ActivityAnswer, type ActivityRow } from './ActivityView'
import { formatAddress } from './hashPlace'

export const ITEM_ACTIVITY = {
  open: 'Activity',
  hint: 'Open the Activity tab filtered to this item',
  failed: 'The Activity log could not be read.',
  retry: 'Try again',
}

/** The bindings of the log's repositories that are *ref*'s repository. */
export function bindingsOf(ref: RepoRef | null | undefined, repos: ActivityAnswer['repos'] | undefined): string[] {
  if (!ref) return []
  const owner = ref.owner.toLowerCase(), repo = ref.repo.toLowerCase()
  return Object.entries(repos ?? {})
    .filter(([, r]) => r.owner.toLowerCase() === owner && r.repo.toLowerCase() === repo
      && (!ref.host || r.host.toLowerCase() === ref.host.toLowerCase())
      && (!ref.provider || r.provider === ref.provider))
    .map(([bid]) => bid)
}

/** The newest line about *kind* *number* of *ref*'s repository, or null. A line of the whole
 * repository (no item) is not one: it says nothing about this item. */
export function newestFor(answer: ActivityAnswer | undefined, ref: RepoRef | null | undefined,
  kind: 'issue' | 'mr', number: number): ActivityRow | null {
  const mine = new Set(bindingsOf(ref, answer?.repos))
  return (answer?.rows ?? []).find((r) => r.kind === kind && r.number === number && !!r.binding && mine.has(r.binding)) ?? null
}

export default function ItemActivityLine({ repoRef, kind, number }: {
  repoRef: RepoRef | null | undefined
  kind: 'issue' | 'mr'
  number: number
}) {
  const filters = { number: String(number) }
  const q = useQuery({
    queryKey: ['issue-radar-ee', 'activity', 'item', kind, number],
    queryFn: () => activityApi.read(filters),
    refetchInterval: REFRESH_MS,
    retry: false,
  })
  if (q.isError && q.data === undefined) {
    // The GPT review of 98643f8d: a read that failed says so, with a retry, rather than nothing.
    // A re-read that fails after a good one keeps the line it had (the next re-read tries again).
    return (
      <div className="mt-2 flex flex-wrap items-baseline gap-x-2 text-[12.5px] text-muted" data-testid="ee-item-activity-failed">
        <History size={12} className="shrink-0 self-center" aria-hidden />
        <span>{ITEM_ACTIVITY.failed}</span>
        <button type="button" onClick={() => void q.refetch()} className="text-accent underline" data-testid="ee-item-activity-retry">
          {ITEM_ACTIVITY.retry}
        </button>
      </div>
    )
  }
  const row = newestFor(q.data, repoRef, kind, number)
  if (!row) return null
  const href = formatAddress({ place: { view: 'dashboard', tab: 'activity' },
    query: { ...(row.binding ? { binding: row.binding } : {}), number: String(number) } })
  return (
    // A polite status: the 15-second re-read can change the line, and a screen reader says so.
    <div role="status" aria-live="polite" className="mt-2 flex flex-wrap items-baseline gap-x-2 text-[12.5px] text-muted" data-testid="ee-item-activity">
      <History size={12} className="shrink-0 self-center" aria-hidden />
      <span className="min-w-0 break-words" data-testid="ee-item-activity-text">
        {clock(row.at)} {row.text}
      </span>
      <a href={href} title={ITEM_ACTIVITY.hint} className="text-accent underline whitespace-nowrap" data-testid="ee-item-activity-link">
        {ITEM_ACTIVITY.open}
      </a>
    </div>
  )
}

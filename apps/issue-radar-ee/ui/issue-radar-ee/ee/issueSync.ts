/**
 * Issue Radar EE: the list row and the page of the open issue show the same issue (#36).
 *
 * The list (`['issue-radar-ee', 'issues', scopeKey, stateFilter]`, polled every 60 s, and
 * on a cold start its first page, `['issue-radar-ee', 'issues-first-page', scopeKey]`) and
 * the page (`['issue-radar-ee', 'issue', scopeKey, number]`, polled every 30 s) are caches
 * with their own reads. Whichever reads a newer state of the issue (a later `updated_at`)
 * writes the fields both show into the other at once, so the two never disagree for
 * longer than one render. Nothing in that sends a request.
 *
 * When a screen opens, `useOpenRead` reads the code host once (#40): the page of an
 * issue right after its first paint from the gateway's cache, the Issues view when the
 * person opens it. Until that read answers, the screen shows a refresh mark. The timed
 * polls and the refresh buttons stay as they were, and show no mark.
 */
import { useEffect, useRef, useState } from 'react'
import type { QueryClient } from '@tanstack/react-query'
import type { DetailLabel, Issue, IssueDetailData, IssueDetailResponse, IssuesResponse } from '../api'

/** The list caches of a repository that can hold the row of an issue. */
const LIST_PREFIXES = ['issues', 'issues-first-page'] as const

/** Whether `a` is a later time than `b`. A missing or unreadable time is never newer. */
export function isNewer(a: string | null | undefined, b: string | null | undefined): boolean {
  const ta = a ? Date.parse(a) : NaN
  const tb = b ? Date.parse(b) : NaN
  if (!Number.isFinite(ta)) return false
  return !Number.isFinite(tb) || ta > tb
}

/** The list row with the fields the page read. */
export function rowFromDetail(row: Issue, detail: IssueDetailData): Issue {
  return {
    ...row,
    title: detail.title,
    state: detail.state,
    labels: detail.labels.map((l) => l.name),
    assignees: [...detail.assignees],
    comments: detail.comments,
    updated_at: detail.updated_at,
  }
}

/** The page's issue with the fields the list row read. A label the page already knows
 * keeps its colour and description; a new one takes its colour from the repository's
 * labels, or grey when the repository's labels do not have it yet. The state is not
 * copied: the row has no `state_reason`, `closed_at` or `closed_by` to go with it, so the
 * page keeps its own until its next read. */
export function detailFromRow(
  detail: IssueDetailData, row: Issue, colorByName: ReadonlyMap<string, string>,
): IssueDetailData {
  const known = new Map(detail.labels.map((l) => [l.name, l]))
  const labels: DetailLabel[] = row.labels.map((name) =>
    known.get(name) ?? { name, color: colorByName.get(name) ?? '888888', description: '' })
  return {
    ...detail,
    title: row.title,
    labels,
    assignees: row.assignees ? [...row.assignees] : detail.assignees,
    comments: row.comments,
    updated_at: row.updated_at,
  }
}

/** Write a newer page read into every list cache of the repository that holds the row
 * (the open and the closed list, and the first page of a cold start). Rows that are as
 * new or newer stay, and no row is added. */
export function patchListsFromDetail(client: QueryClient, scopeKey: string, detail: IssueDetailData): void {
  for (const prefix of LIST_PREFIXES) {
    client.setQueriesData<IssuesResponse>({ queryKey: ['issue-radar-ee', prefix, scopeKey] }, (old) => {
      if (!old || !Array.isArray(old.issues)) return old
      let changed = false
      const issues = old.issues.map((row) => {
        if (row.number !== detail.number || !isNewer(detail.updated_at, row.updated_at)) return row
        changed = true
        return rowFromDetail(row, detail)
      })
      return changed ? { ...old, issues } : old
    })
  }
}

/** Write a newer list row into the page's cache. A page with nothing read yet stays
 * empty: it paints from the row anyway. */
export function patchDetailFromRow(
  client: QueryClient, detailKey: readonly unknown[], row: Issue, colorByName: ReadonlyMap<string, string>,
): void {
  client.setQueryData<IssueDetailResponse>(detailKey, (old) => {
    if (!old?.detail || old.detail.number !== row.number || !isNewer(row.updated_at, old.detail.updated_at)) return old
    return { ...old, detail: detailFromRow(old.detail, row, colorByName) }
  })
}

/** Keep the page of `row.number` and the list rows in step. */
export function useKeepIssueInStep(opts: {
  client: QueryClient
  scopeKey: string
  detailKey: readonly unknown[]
  row: Issue
  detail: IssueDetailData | undefined
  colorByName: ReadonlyMap<string, string>
}): void {
  const { client, scopeKey, detailKey, row, detail, colorByName } = opts
  // The page read something newer than the row: the list shows it too.
  useEffect(() => {
    if (detail && detail.number === row.number && isNewer(detail.updated_at, row.updated_at)) {
      patchListsFromDetail(client, scopeKey, detail)
    }
  }, [client, scopeKey, detail, row.number, row.updated_at])
  // The list read something newer than the page: the page shows it too.
  useEffect(() => {
    if (detail && detail.number === row.number && isNewer(row.updated_at, detail.updated_at)) {
      patchDetailFromRow(client, detailKey, row, colorByName)
    }
    // detailKey is rebuilt every render; its parts are scopeKey and row.number.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [client, scopeKey, row, detail, colorByName])
}

/**
 * Read the code host once when a screen opens, and say whether that read is still due
 * (#40). True while the screen shows what it had, false once the read answered.
 *
 * `openKey` names what is open, or null when nothing is: a new key is a new open.
 * After an open:
 * - a read in flight (the screen's own first read) is waited for. If it answered from
 *   the gateway's cache (`fromCache`), `read` runs once; if it read the code host, that
 *   was the read, and nothing more is sent;
 * - with nothing in flight and data on the screen (the list, kept from before), `read`
 *   runs at once.
 * What `read` sends is the caller's: the page forces a code-host read, the list sends
 * its probe-gated poll. A failed read ends the mark too; the poll tries again later.
 */
export function useOpenRead(opts: {
  openKey: string | null
  fetching: boolean
  hasData: boolean
  fromCache: boolean
  read: () => Promise<unknown>
}): boolean {
  const { openKey, fetching, hasData, fromCache, read } = opts
  const [due, setDue] = useState(false)
  const open = useRef<{ key: string | null; sawFetch: boolean; step: 'wait' | 'read' | 'done' }>(
    { key: null, sawFetch: false, step: 'done' })
  const readRef = useRef(read)
  readRef.current = read
  useEffect(() => {
    if (open.current.key !== openKey) {
      open.current = { key: openKey, sawFetch: false, step: openKey ? 'wait' : 'done' }
    }
    const o = open.current
    if (o.step !== 'wait') { setDue(o.step === 'read'); return }
    if (fetching) { o.sawFetch = true; setDue(true); return }
    if (!(o.sawFetch ? fromCache : hasData)) { o.step = 'done'; setDue(false); return }
    o.step = 'read'
    setDue(true)
    const key = o.key
    Promise.resolve()
      .then(() => readRef.current())
      .catch(() => undefined)
      .finally(() => {
        if (open.current.key === key && open.current.step === 'read') {
          open.current.step = 'done'
          setDue(false)
        }
      })
  }, [openKey, fetching, hasData, fromCache])
  return openKey !== null && due
}

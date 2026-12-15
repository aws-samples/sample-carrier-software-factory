/**
 * EE: the routes behind the Overview's needs-you list. This file is the only place
 * that names them, so a change of the route contract is a change here.
 *
 *   GET  /needs-you?<repo>            the grouped list; no code-host call, no AI text
 *   GET  /needs-you/numbers?<repo>    "On its own today" and the In progress tile
 *   POST /pull/review                 Approve, as the person, pinned to the head the row showed
 *   GET  /pull/files?<repo>&number=   the changed files of one merge request; one code-host call, cached
 *   POST /needs-you/answer            the person's answer; `release` hands the issue back to the crew
 *   POST /needs-you/tier              the tier the triager could not decide
 */
import { QueryClient, QueryClientContext, useQuery } from '@tanstack/react-query'
import { useContext } from 'react'

import { repoBody, repoQuery, setupCall, SetupApiError, type RepoRef } from '../api'
import type { ActionType, GroupKey, Headline, ReviewName, ReviewVerdict, RowKind, StoppedWho } from './issuesCopy'

export interface NeedsYouAction {
  type: ActionType
  label_key?: string
  /**
   * Where the action leads: a page of this app (`{view, number?, crew?}`), or for the
   * last merge request of a design an address on the code host.
   */
  target?: string | { view?: string; number?: number; crew?: string } | null
}

/** One review check of a merge request's head: a CI job or a commit status whose name says "review". */
export interface Review {
  /** `security` when the check's name says so, else `general`. */
  name: ReviewName
  /** The check's own name: who or what gave the verdict. */
  by?: string
  /** Null while the check has given none; `code` then says `running` or `not_run`. */
  verdict: ReviewVerdict | null
  code?: string
  /** The check's own one line; usually empty. */
  note?: string
  /** The check's page; may be on another host than the repository's. */
  url?: string
}

export interface ApproveFacts {
  /** The cached summary; absent when none is cached yet. */
  summary?: string
  /** The tier label of the issue the merge request closes. */
  tier?: string
  /** A size is null only together with `counts_error`. */
  changed_files: number | null
  additions: number | null
  deletions: number | null
  /** Why a size is not known: `forge_error`, `diff_too_large` (the files are known, the lines not), `not_read_yet`, or a credential code of the app's read account. */
  counts_error?: string
  checks: { passed: number; total: number; state?: 'success' | 'failure' | 'running' | 'other' | null }
  /** The head the facts describe; Approve is pinned to it. */
  head_sha: string
  /** The merge request's own address on the code host. */
  url: string
  /** The review checks of the head; `[]` when it has none, null when they could not be read (`evidence_error`). */
  reviews?: Review[] | null
  /** How many screenshots the merge request shows; null when not known. */
  screenshots?: number | null
  /** Where the screenshots are. The page never loads them: they may be on another host. */
  screenshot_urls?: string[] | null
  /** Why the reviews and screenshots are not known; `not_read_yet` when the next read will have them. */
  evidence_error?: string
}

export interface NeedsYouRow {
  kind: RowKind
  ref: { type: 'issue' | 'pull' | 'part'; number: number } | null
  /** The issue's or merge request's title; on a Stopped row who stands still ("Merger", "Crew Beta"). */
  title: string
  /** Why the row is here, as text from the code host or the gateway; on a Stopped row what is broken. Never markup. */
  reason: string
  at?: string
  /** On a merge request that is approved and not merged: the state of its checks; null when the list has no tally. */
  checks_state?: 'success' | 'failure' | 'running' | 'other' | null
  /** On an Answer and a Design row: the issue's tier label. */
  tier?: string
  crew?: { id: string; name: string }
  closes?: number
  action: NeedsYouAction
  approve?: ApproveFacts
  stopped?: { who: StoppedWho; consequence?: string; code?: string }
  /**
   * On a Fix row (#100): what a person fixes. `infra`, a review that failed twice for infrastructure;
   * `forge`, a merge the code host refused; `setup`, a CI variable or runner missing; `decision`, a
   * crew's `Decision for a person:` line; `route_labels` (#439), a route label of a step the forge
   * would not write. On a merge request also the head and its address.
   */
  fix?: { kind: string; head_sha?: string; url?: string }
  /**
   * On a Route row (#347): which of the route's rows this is. `kind` is `person_step`, `question`,
   * `dropped`, `held_pr`, `refused`, `finished`, `unnamed`, `gone`, `unposted`, `not_kept` or
   * `stalled`; `parent` and `step` are issue numbers or null; `line` is the line of a refused route.
   */
  route?: { kind: string; parent: number | null; step: number | null; line?: number | null; steps?: number[] }
}

export interface NeedsYouGroup {
  key: GroupKey
  count: number
  rows: NeedsYouRow[]
}

export interface NeedsYou {
  counts: { total: number; issues: number; pulls: number; stopped: number; fix?: number; route?: number }
  headline?: Headline | null
  /** In the order to draw them; a group with no rows is absent. */
  groups: NeedsYouGroup[]
  /**
   * Whether the repository is being worked: crews that take issues, accounts attached, setup lines
   * left (null when not known), merging on.
   */
  working: { crews: number; binding: boolean; setup_left: number | null; setup_done: boolean; merging: boolean }
  /** The tiers in force and the issues a crew holds now: read by the issue page and the issue list. */
  tiers?: { auto?: string[]; design?: string[]; part?: string | null }
  /** The label the factory works by (`scope.mode: own` in factory.yml): a design's steps get it too. */
  scope_label?: string | null
  with_crews?: number[]
  /** The handed-over designs, by the designed issue's number: where each stands. */
  designs?: Record<string, { state: string; merged: number; total: number }>
  /** Each step issue of a handed-over design -> the designed issue it is a step of. */
  parts?: Record<string, number>
  /** When the issue cache the list was built from was read; null when there is none. */
  as_of: string | null
  /** The list may miss something: show why, never "0 Need you". */
  stale: boolean
  /** With `stale`: the issue cache is missing or old, or the default branch is not known yet (then no Approve row is listed). */
  stale_reason?: 'no_cache' | 'cache_old' | 'default_branch_unknown'
  /** Whether the merger says what it does in fields; sent while merging is on. */
  merger_report?: MergerReport
  /** Changes the merger says wait for an approval that the list has no row for yet; the gateway is reading the list again. */
  waiting_unlisted?: number
}

/**
 * `ok`: the rows to approve and the merged counts are read from the merger's own report.
 * `none`: a merger that is a file of the repository ran and reports nothing; `unknown_version`: it
 * reports in a form this build cannot read. `words`: an older record of the app's own merger, read
 * from its words; `failed`: no run ended well; `no_runs`: it has not run yet.
 */
export type MergerReport = 'ok' | 'none' | 'unknown_version' | 'words' | 'failed' | 'no_runs'

/** The merger ran and its report cannot be read: a count of zero was not read from it. */
export const mergerSilent = (report: string | null | undefined) => report === 'none' || report === 'unknown_version'

export interface OnItsOwnItem {
  type: 'taken' | 'opened' | 'merged'
  number: number
  title: string
  /** The crew that took the issue or built the merge request; absent when no crew's work item names it. */
  crew?: { id: string; name: string }
  /** On a merged one: the issue its work item is for. */
  closes?: number
  at: string
}

export interface WeekNumber {
  median: number
  count: number
  items: { number: number; value: number }[]
}

export interface NeedsYouNumbers {
  on_its_own: { since: string; taken: number; opened: number; merged: number; items: OnItsOwnItem[] }
  in_progress: { total: number; coding: number; in_review: number; waiting_approval: number; approved_not_merged: number }
  /** #101: the 7-day medians; a metric is null with its reason in `why`. Absent from an older backend. */
  week?: {
    rounds: WeekNumber | null
    hours_to_merge: WeekNumber | null
    person_clicks: WeekNumber | null
    why?: Partial<Record<'rounds' | 'hours_to_merge' | 'person_clicks', string>>
  }
  merger_report?: MergerReport
}

const query = (ref: RepoRef) => new URLSearchParams(repoQuery(ref)).toString()

/** A 200 that is not the route's answer (another build's catch-all, a proxy page) is a failed read, never an empty list. */
function shaped<T>(answer: T, ok: (a: T) => boolean): T {
  let good = false
  try { good = !!answer && ok(answer) } catch { /* a field of the wrong type */ }
  if (!good) throw new SetupApiError(200, 'not_json', '')
  return answer
}

export interface PullFiles {
  /** The first files of the change; null when the code host gives no list (`code` says why). */
  files: { path: string; additions: number; deletions: number; binary?: boolean }[] | null
  /** How many more files the change has. */
  more: number
  code?: string
  /** The commit the list describes; absent from an older gateway. */
  head_sha?: string
}

export const needsYouApi = {
  list: async (ref: RepoRef) => shaped(
    await setupCall<NeedsYou>('GET', `/needs-you?${query(ref)}`),
    (a) => typeof a.counts.total === 'number' && Array.isArray(a.groups) && a.groups.every((g) => Array.isArray(g.rows)),
  ),
  numbers: async (ref: RepoRef) => shaped(
    await setupCall<NeedsYouNumbers>('GET', `/needs-you/numbers?${query(ref)}`),
    (a) => typeof a.in_progress.total === 'number' && Array.isArray(a.on_its_own.items),
  ),
  /** Approve as the person, pinned to the head the row showed. A refusal carries the route's code (`review_conflict` for a moved head). */
  approve: async (ref: RepoRef, number: number, headSha: string): Promise<void> => {
    await setupCall<unknown>('POST', '/pull/review', { ...repoBody(ref), number, event: 'approve', body: '', head_sha: headSha })
  },
  /** The files a merge request changes, asked when the person opens the card's details. */
  /** *refresh*: ask the code host again, past the answer the gateway kept. */
  files: (ref: RepoRef, number: number, refresh = false) =>
    setupCall<PullFiles>('GET', `/pull/files?${query(ref)}&number=${number}${refresh ? '&refresh=1' : ''}`),
  /**
   * Post *body* on the issue as the person; with *release* the issue then goes back to the crew.
   * *commentId* names an answer a half-done request already posted: the route then posts nothing
   * and only hands the issue back. `already_posted`: the answer was on the issue before this request.
   */
  answer: (ref: RepoRef, number: number, body: string, release: boolean, commentId?: number) =>
    setupCall<{ comment_id: number; url: string | null; released: boolean; already_posted?: boolean }>(
      'POST', '/needs-you/answer', { ...repoBody(ref), number, body, release, ...(commentId ? { comment_id: commentId } : {}) }),
  setTier: (ref: RepoRef, number: number, tier: string) =>
    setupCall<{ labels: { name: string }[] }>('POST', '/needs-you/tier', { ...repoBody(ref), number, tier }),
}

const scope = (ref: RepoRef | null | undefined) =>
  ref ? [ref.provider ?? '', ref.host ?? '', ref.owner, ref.repo].join('/').toLowerCase() : ''

export const needsYouKey = (ref: RepoRef | null | undefined) => ['issue-radar-ee', 'needs-you', scope(ref)] as const
export const needsYouNumbersKey = (ref: RepoRef | null | undefined) => ['issue-radar-ee', 'needs-you-numbers', scope(ref)] as const

/** The lists and the rail are also rendered without a query client (upstream's own tests do): nothing is asked there. */
const NO_CLIENT = new QueryClient()

/** One request for the tile, the list, the rail's counts, the chips and the cards; read again every 30 s and after an action. */
export function useNeedsYou(ref: RepoRef | null | undefined) {
  const client = useContext(QueryClientContext)
  return useQuery({
    queryKey: needsYouKey(ref), queryFn: () => needsYouApi.list(ref as RepoRef),
    enabled: !!client && !!ref?.owner, refetchInterval: 30_000, retry: false,
  }, client ?? NO_CLIENT)
}

export function useNeedsYouNumbers(ref: RepoRef | null | undefined) {
  return useQuery({
    queryKey: needsYouNumbersKey(ref), queryFn: () => needsYouApi.numbers(ref as RepoRef),
    enabled: !!ref, refetchInterval: 30_000, retry: false,
  })
}

/**
 * The row of one issue or merge request, when it waits for the person. A part of a design is an issue.
 * EE (#347): a Route row is not it. The route group comes before Answer, and its rows name the same
 * issues and merge requests (a question on a step, a held merge request), so the first row found would
 * be the route's and hide the Answer or Approve row that the cards of the pages are drawn from.
 */
export function rowOf(data: NeedsYou | undefined, type: 'issue' | 'pull', number: number): NeedsYouRow | undefined {
  for (const g of data?.groups ?? []) {
    if (g.key === 'route') continue
    const hit = g.rows.find((r) => r.kind !== 'route' && r.ref?.number === number && (r.ref.type === type || (type === 'issue' && r.ref.type === 'part')))
    if (hit) return hit
  }
  return undefined
}

/**
 * The row that asks for this issue's answer: its Answer row, or else (#347) the Route row of kind
 * `question`. The backend lists a crew's question on a step of a route in force in the route group
 * and leaves that step out of Answer, so the step's page reads both. Both carry `reason` (the question)
 * and `crew`; the route one has no tier, which the page does not use. Sending the answer is the same
 * request for either (`needsYouApi.answer`, which also hands the issue back to the crew).
 */
export function answerRowOf(data: NeedsYou | undefined, number: number): NeedsYouRow | undefined {
  const answer = rowOf(data, 'issue', number)
  if (answer?.kind === 'answer') return answer
  for (const g of data?.groups ?? []) {
    const hit = g.rows.find((r) => r.kind === 'route' && r.route?.kind === 'question' && r.ref?.type === 'issue' && r.ref.number === number)
    if (hit) return hit
  }
  return undefined
}

/**
 * #494: the first Route row that points at this issue or merge request, in the order the gateway
 * lists them. `rowOf` skips the route group; the lists use this for the rows that have no other row.
 */
export function routeRowOf(data: NeedsYou | undefined, type: 'issue' | 'pull', number: number): NeedsYouRow | undefined {
  for (const g of data?.groups ?? []) {
    const hit = g.rows.find((r) => r.kind === 'route' && r.ref?.type === type && r.ref.number === number)
    if (hit) return hit
  }
  return undefined
}

/** Whether a row asks the person to answer a crew: an Answer row, or a Route row of kind `question`. */
export const asksAnswer = (row: NeedsYouRow | undefined): boolean =>
  row?.kind === 'answer' || (row?.kind === 'route' && row.route?.kind === 'question')

/** The tiers "Set the tier" offers: the tiers in force that exist as labels on the repository, automatic first. */
export function tierOptions(tiers: NeedsYou['tiers'], repoLabels: string[]): string[] {
  const named = [...(tiers?.auto ?? []), ...(tiers?.design ?? [])]
  const onRepo = new Map(repoLabels.map((l) => [l.toLowerCase(), l]))
  return named.flatMap((t) => onRepo.get(t.toLowerCase()) ?? [])
}

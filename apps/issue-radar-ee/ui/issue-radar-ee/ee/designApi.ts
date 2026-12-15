/**
 * EE: the routes behind designing a large issue. This file is the only place that
 * names them, so a change of the route contract is a change here.
 *
 *   GET  /design?<repo>&number=    the design of one issue, or null; no code-host call
 *   POST /design/start             make or reuse the design clone; the chat's first message
 *   PUT  /design/session           link the chat the page opened (without it the chat publishes nothing)
 *   POST /design/handover          the person's click: the steps become issues the crews build;
 *                                  `{…repo, number, head, digest}`, both from the design the page shows
 *   POST /design/final             the person's click: the gateway opens the last merge request, from
 *                                  the design's branch into the default branch, as the automation account
 *                                  (on GitHub: as the crew that built the design's steps)
 *
 * Which labels need a design is `tiers` of `GET /needs-you` (`needsYouApi.ts`).
 *
 * No request and no answer carries a token.
 */
import { useQuery } from '@tanstack/react-query'

import { repoBody, repoQuery, setupCall, type RepoRef } from '../api'
import { providerDefaultHost } from '../lib/links'
import { useNeedsYou } from './needsYouApi'

/** `designing`: a chat is at work. `proposed`: the design file and its steps are published and wait
 * for the hand-over. From `handing_over` on the steps are issues. */
export type DesignState = 'designing' | 'proposed' | 'handing_over' | 'handed_over' | 'built' | 'final_open' | 'merged'

export interface DesignPart {
  n: number
  title: string
  summary?: string | null
  /** #348: the numbers of the steps this one comes after, `[]` when it waits for nothing; `null` for a
   * proposal recorded before steps had an order. */
  after?: number[] | null
  /** After the hand-over: the tier label of the step's issue, the issue and its address on the code host. */
  tier?: string | null
  issue?: number | null
  issue_url?: string | null
  /** `proposed` before the hand-over, then where the step stands (`waiting`, `building`, ... `merged`). */
  state?: string
  /** The crew that has the step. */
  crew?: { id: string; name: string } | null
  /** The step's merge request into the design's branch: open (`pull_open`) or merged. */
  pull?: number | null
}

/** The last merge request, from the design's branch into the default branch. */
export interface DesignFinal {
  /** The default branch, as the gateway recorded it; null while it is not known (never guessed). */
  target?: string | null
  /** Its number, whoever opened it. */
  pull?: number | null
  /** The account the gateway opened it as (the automation account; on GitHub the crew that built the steps). Absent when it was opened by hand. */
  opened_by?: string | null
  url?: string | null
  /** Where it stands, whenever `pull` is known: open, merged, or closed without a merge. */
  state?: 'open' | 'merged' | 'closed' | string
  /**
   * Sent only when the code host was asked (the design is `built`): true = the answer is certain
   * (without `pull`: there is none yet); false = whether there is one, and where it stands, is not known.
   */
  known?: boolean
  /** The code host's page for opening it by hand. */
  new_url?: string | null
}

export interface Design {
  number: number
  title?: string | null
  state: DesignState
  /** `feature/<name>`; null until the chat published for the first time. */
  branch: string | null
  /** The chat session the page linked; null before the first chat was opened. */
  session: string | null
  /** The person whose name the design is published under. */
  by?: string | null
  started_at?: string | null
  /** The published commit the steps were proposed for; the hand-over is pinned to it. */
  head?: string | null
  design_path?: string | null
  /** Where the design file is read on the code host, at `head`. */
  design_url?: string | null
  /** One value for what the proposal shows (branch, commit, file, steps); the hand-over sends it back. */
  digest?: string | null
  parts: DesignPart[]
  /** Steps merged, of all steps. */
  merged?: number
  /** Whether the merger says what it merged (`needsYouApi.MergerReport`). */
  merger_report?: string
  total?: number
  handed_over_at?: string | null
  /** The hand-over note on the issue, on the code host. */
  handover_note_url?: string | null
  final?: DesignFinal | null
  /** How many chats the gateway keeps as not the design's own (replaced, or refused a link); nothing is published while one is open. */
  other_chats?: number
}

export interface DesignStart {
  design: Design
  /** The design clone on the gateway's machine: the chat's working folder. */
  workspace_path: string
  /** The chat's first message, built on the server. */
  prompt: string
  acting_as: { login: string }
  resumed: boolean
}

/** The labels that are tiers in this repository (`GET /needs-you`). */
export interface Tiers { auto?: string[]; design?: string[]; part?: string | null }

/** The design tiers when the repository's own could not be read: the gateway's default. */
export const DEFAULT_DESIGN_TIERS = ['tier::3', 'tier::4', 'tier:T3', 'tier:T4']

const target = (ref: RepoRef, number: number) => ({ ...repoBody(ref), number })

export const designApi = {
  get: (ref: RepoRef, number: number) =>
    setupCall<{ design: Design | null }>('GET', `/design?${new URLSearchParams({ ...repoQuery(ref), number: String(number) })}`),
  start: (ref: RepoRef, number: number) => setupCall<DesignStart>('POST', '/design/start', target(ref, number)),
  linkSession: (ref: RepoRef, number: number, session: string) =>
    setupCall<{ design: Design }>('PUT', '/design/session', { ...target(ref, number), session }),
  /** Forget the chats that are not the design's own. Removes entries only: links nothing, publishes nothing. */
  clearOtherChats: (ref: RepoRef, number: number) => setupCall<{ design: Design }>('POST', '/design/session/clear', target(ref, number)),
  /** Pinned to what the person saw, the published commit and the digest of the proposal: a design that changed since is refused (`proposal_changed`). */
  handover: (ref: RepoRef, number: number, shown: { head: string; digest: string }) =>
    setupCall<{ design: Design }>('POST', '/design/handover', { ...target(ref, number), head: shown.head, digest: shown.digest }),
  /** Open the last merge request. The source and the target are the gateway's: the body names the issue only. */
  final: (ref: RepoRef, number: number) => setupCall<{ design: Design; opened: boolean }>('POST', '/design/final', target(ref, number)),
}

const scope = (ref: RepoRef) => [ref.provider ?? '', ref.host ?? '', ref.owner, ref.repo].join('/').toLowerCase()

export const designKey = (ref: RepoRef, number: number) => ['issue-radar-ee', 'design', scope(ref), number] as const

/** Designing is not on offer here: the repository is not set up for the crews, or the gateway has no design routes. */
export function designUnavailable(error: unknown): boolean {
  const e = (error ?? {}) as { code?: string; status?: number }
  return e.code === 'repo_not_bound' || (e.status === 404 && !e.code)
}

/** A design with nothing more to follow: its last merge request is merged. */
const settled = (design: Design | null | undefined) => design?.state === 'merged'

/**
 * How often the design is read again, in ms; false = not again. Every 15 s while something can
 * change, also after a failed read, and so also while every step is built: its last merge request
 * may be opened, merged or closed on the code host by hand. The gateway asks the code host at most
 * once a minute and answers from memory in between, so the code host is not asked more often.
 */
export function designPollMs(design: Design | null | undefined, error: unknown, watch: boolean): number | false {
  if (designUnavailable(error) || settled(design) || !(watch || !!design)) return false
  return 15_000
}

/** The design of one issue, read again as `designPollMs` says. */
export function useDesign(ref: RepoRef, number: number, watch: boolean) {
  return useQuery({
    queryKey: designKey(ref, number), queryFn: () => designApi.get(ref, number),
    enabled: !!ref.owner && number > 0, retry: false,
    refetchInterval: (q) => designPollMs(q.state.data?.design, q.state.error, watch),
  })
}

/** Which labels are tiers here: from the one `GET /needs-you` answer the Overview, the lists and the rail read. */
export function useTiers(ref: RepoRef): Tiers | undefined {
  return useNeedsYou(ref).data?.tiers
}

/** The label a design's steps get besides their tier (`scope.mode: own` in factory.yml), or ''. */
export function useScopeLabel(ref: RepoRef): string {
  return useNeedsYou(ref).data?.scope_label ?? ''
}

/** The design tier label among *labels*, or undefined: an issue with one is too large to build without a design. */
export function designTierOf(labels: readonly string[], tiers: Tiers | undefined): string | undefined {
  // By the exact name, as the gateway decides it at the start.
  const design = tiers?.design?.length ? tiers.design : DEFAULT_DESIGN_TIERS
  return labels.find((l) => design.includes(l))
}

/** A design the person still writes: the chat may publish and the steps are not issues yet. */
export const isDraft = (design: Design | null | undefined) => design?.state === 'designing' || design?.state === 'proposed'

/** A design past its hand-over: its steps are issues the crews build, up to the last merge request. */
export const isHandedOver = (design: Design | null | undefined) =>
  !!design && ['handed_over', 'built', 'final_open', 'merged'].includes(design.state)

/**
 * *url* when it is an https address on the repository's own code host, else null. An address from
 * the gateway is a link only there; anything else is shown as text or not at all.
 */
export function onRepoHost(url: string | null | undefined, ref: RepoRef): string | null {
  try {
    const u = new URL(url ?? '')
    const host = (ref.host || providerDefaultHost(ref)).toLowerCase()
    // No name or password in the address: such a link is not the code host's own.
    return u.protocol === 'https:' && u.host.toLowerCase() === host && !u.username && !u.password ? u.href : null
  } catch {
    return null
  }
}

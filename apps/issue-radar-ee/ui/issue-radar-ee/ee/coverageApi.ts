/**
 * EE (#512): the route behind the Overview's free-hands panel. This file is the only
 * place that names it.
 *
 *   GET /crews/coverage?<repo>   this gateway's crews against the open issues, cut by
 *                                each family the crews' scopes name; the page computes
 *                                nothing about scopes itself
 */
import { QueryClient, QueryClientContext, useQuery } from '@tanstack/react-query'
import { useContext } from 'react'

import { repoQuery, setupCall, type RepoRef } from '../api'

export type CoverageVerdict = 'hands_free' | 'hands_busy' | 'only_extra' | 'nobody'

export interface CoverageSlots { free: number; total: number }

export interface CoverageNote {
  /** `without`: without these labels only these crews take it; `with`: with them these crews also do. */
  kind: 'without' | 'with'
  labels: string[]
  crews: string[]
}

export interface CoverageRow {
  /** `label`: a label of the family; `none`: no label of the family; `own`: a kind of its own. */
  kind: 'label' | 'none' | 'own'
  label?: string
  family?: string
  /** For `own`: the labels the block requires (none: any open issue) and the ones it rules out. */
  labels?: string[]
  excludes?: string[]
  waiting: number
  in_progress: number
  no_crew: number
  /** The labels the main answer requires besides the row's own; null when nobody takes it. */
  also_needs: string[] | null
  crews: string[]
  notes: CoverageNote[]
  slots: CoverageSlots
  verdict: CoverageVerdict
  /** #711: why it waits ("Waiting: Cigar is at its limit of 3."), with `hands_busy`; else null. */
  why?: string | null
}

export interface CoverageCut { family: string | null; rows: CoverageRow[] }

export interface CoverageCrews {
  crews: string[]
  /** The scope as the crew's prompt words it; empty for any open issue. */
  scope: string
  state: 'running' | 'paused' | 'draining' | 'held'
  /** The scope is too long to cut into rows. */
  too_long: boolean
  slots: CoverageSlots
}

export interface Coverage {
  /** #568: no gateway-wide triager or merger switch; each repository's own rows say that. */
  gateway: { name: string; stopped: boolean }
  crews_running: number
  crews_total: number
  slots: CoverageSlots
  default_family: string | null
  cuts: CoverageCut[]
  crews: CoverageCrews[]
}

const query = (ref: RepoRef) => new URLSearchParams(repoQuery(ref)).toString()
const scope = (ref: RepoRef | null | undefined) =>
  ref ? [ref.provider ?? '', ref.host ?? '', ref.owner, ref.repo].join('/').toLowerCase() : ''

export const coverageApi = {
  read: async (ref: RepoRef) => await setupCall<Coverage>('GET', `/crews/coverage?${query(ref)}`),
}

export const coverageKey = (ref: RepoRef | null | undefined) => ['issue-radar-ee', 'crews-coverage', scope(ref)] as const

/** The Overview is also rendered without a query client (upstream's own tests do): nothing is asked there. */
const NO_CLIENT = new QueryClient()

/** Read every 30 s. */
export function useCoverage(ref: RepoRef | null | undefined) {
  const client = useContext(QueryClientContext)
  return useQuery({
    queryKey: coverageKey(ref), queryFn: () => coverageApi.read(ref as RepoRef),
    enabled: !!client && !!ref?.owner, refetchInterval: 30_000, retry: false,
  }, client ?? NO_CLIENT)
}

/** The cut a person chose for a repository, kept in the browser. */
const CUT_KEY = 'issue-radar-ee:coverage-cut:'

export function storedCut(ref: RepoRef | null | undefined): string | null {
  try {
    return ref ? window.localStorage.getItem(CUT_KEY + scope(ref)) : null
  } catch {
    return null
  }
}

export function storeCut(ref: RepoRef | null | undefined, family: string): void {
  try {
    if (ref) window.localStorage.setItem(CUT_KEY + scope(ref), family)
  } catch {
    // a browser that keeps nothing shows the default cut next time
  }
}

/**
 * EE (#710): the dashboards' tab "Activity": what the gateway's own processes did, newest first,
 * from the one log the gateway keeps (`GET /activity`, `backend/ee_activity.py`,
 * `docs/modules/activity.md`).
 *
 * The top says, per process (the watcher, the crew wakes, the step runs, the merger), when it last
 * ran and how it ended. Under it what holds now ("since 21:40, last seen 22:15"), then the lines.
 * Filters: process, repository, and an issue or merge request number. Each row links to what it
 * names: its issue or merge request, its crew, or its step's last runs. Read again every 15 seconds.
 *
 * Every string from the log is shown as text: a reason can quote the code host's words.
 */
import { useQuery } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import { useMemo, useState } from 'react'

import { setupCall } from '../api'
import { formatAddress, parseAddress } from './hashPlace'

// #711: `check` is what the gateway is set to do and cannot (`backend/ee_should.py`).
export type ActivityProcess = 'watcher' | 'wake' | 'step' | 'merger' | 'check'
export const PROCESSES: ActivityProcess[] = ['watcher', 'wake', 'step', 'merger', 'check']

/** One line of `activity.jsonl`, as `GET /activity` answers it. */
export interface ActivityRow {
  at: string
  process: ActivityProcess
  event: string
  text: string
  binding?: string
  kind?: 'issue' | 'mr'
  number?: number
  crew_id?: string
  reason?: string
  ref?: string
  since?: string
}

/** What holds now (`activity-open.json`). */
export interface ActivityOpen extends Omit<ActivityRow, 'at'> { since: string; seen_at: string }

export interface ActivityRepo { provider: string; host: string; owner: string; repo: string }

export interface ActivityAnswer {
  rows: ActivityRow[]
  open: ActivityOpen[]
  last: Record<ActivityProcess, { at: string; ok: boolean; text: string } | null>
  repos: Record<string, ActivityRepo>
}

export const PROCESS_LABEL: Record<ActivityProcess, string> = {
  watcher: 'Watcher', wake: 'Crew wakes', step: 'Step runs', merger: 'Merger', check: 'Setup checks',
}
export const REFRESH_MS = 15_000

export interface ActivityFilters { process?: ActivityProcess | ''; binding?: string; number?: string }

/** #711: the filters an address names (`#/activity?binding=<id>&number=<n>&process=<p>`), as the
 * issue and merge request pages link to the tab filtered to their item. */
export function filtersOf(query: Record<string, string>): ActivityFilters {
  const process = PROCESSES.includes(query.process as ActivityProcess) ? (query.process as ActivityProcess) : ''
  const number = numberOk(query.number) ? (query.number ?? '') : ''
  const binding = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(query.binding ?? '') ? query.binding : ''
  return { process, binding, number }
}

export function activityPath(f: ActivityFilters): string {
  const q = new URLSearchParams()
  if (f.process) q.set('process', f.process)
  if (f.binding) q.set('binding', f.binding)
  const n = (f.number ?? '').trim().replace(/^[#!]/, '')
  if (/^[1-9]\d{0,9}$/.test(n)) q.set('number', n)
  const s = q.toString()
  return `/activity${s ? `?${s}` : ''}`
}

/** Whether *text* is a number the read takes (`58`, `#58`, `!58`); empty is no filter. */
export function numberOk(text: string | undefined): boolean {
  const n = (text ?? '').trim().replace(/^[#!]/, '')
  return n === '' || /^[1-9]\d{0,9}$/.test(n)
}

/** What holds now, without a step whose last run is ok: that is no problem to look at. */
export function problems(open: ActivityOpen[]): ActivityOpen[] {
  return open.filter((e) => !(e.event === 'step_run' && e.reason === 'ok'))
}

export const activityApi = {
  read: (f: ActivityFilters) => setupCall<ActivityAnswer>('GET', activityPath(f)),
}

/** `HH:MM` of an ISO time in the person's own clock; the date too when it is not today. */
export function clock(iso: string | undefined, now: Date = new Date()): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const hm = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  return d.toDateString() === now.toDateString() ? hm : `${d.toLocaleDateString()} ${hm}`
}

/** Where a row links to, or null: its issue or merge request, else its crew, else its step's runs. */
export function rowLink(row: Pick<ActivityRow, 'binding' | 'kind' | 'number' | 'crew_id' | 'process' | 'text'>,
  repos: Record<string, ActivityRepo>): { href: string; label: string } | null {
  const repo = row.binding ? repos[row.binding] : undefined
  const query: Record<string, string> = repo ? { repo: `${repo.provider}:${repo.host}:${repo.owner}/${repo.repo}` } : {}
  if (row.kind && row.number) {
    const sigil = row.kind === 'mr' ? (repo?.provider === 'github' ? '#' : '!') : '#'
    return {
      href: formatAddress({ place: { view: row.kind === 'mr' ? 'pulls' : 'issues', item: row.number }, query }),
      label: `${sigil}${row.number}`,
    }
  }
  if (row.crew_id) return { href: formatAddress({ place: { view: 'crews', crew: row.crew_id }, query: {} }), label: `crew ${row.crew_id}` }
  const step = row.process === 'step' ? /^(merger|triager):/.exec(row.text)?.[1] : undefined
  if (step && row.binding) return { href: `?runs=${encodeURIComponent(`${row.binding}.${step}`)}#/setup`, label: `Open ${step} runs` }
  return null
}

function RowLink({ row, repos }: { row: ActivityRow | ActivityOpen; repos: Record<string, ActivityRepo> }) {
  const link = rowLink(row, repos)
  if (!link) return null
  return <a href={link.href} className="text-accent underline whitespace-nowrap">{link.label}</a>
}

const CELL = 'px-2 py-1.5 align-top text-[12.5px]'

export default function ActivityView() {
  // #711: an address of the item pages opens the tab filtered to that item.
  const [filters, setFilters] = useState<ActivityFilters>(() =>
    filtersOf(typeof window === 'undefined' ? {} : parseAddress(window.location.hash).query))
  const query = useQuery({
    queryKey: ['issue-radar-ee', 'activity', activityPath(filters)],
    queryFn: () => activityApi.read(filters),
    refetchInterval: REFRESH_MS,
    retry: false,
    // A new filter keeps the last answer on screen (and its repositories in the filter) until its own arrives.
    placeholderData: (previous) => previous,
  })
  const data = query.data
  const repos = data?.repos ?? {}
  const held = problems(data?.open ?? [])
  const filtered = !!(filters.process || filters.binding || (filters.number ?? '').trim())
  const badNumber = !numberOk(filters.number)
  const bindings = useMemo(() => Object.keys(repos).sort(), [repos])
  const set = (patch: Partial<ActivityFilters>) => setFilters((f) => ({ ...f, ...patch }))

  return (
    <div className="p-6 space-y-5" data-testid="ee-activity">
      <div className="flex items-center justify-between gap-3">
        <p className="m-0 text-[13px] text-muted">What this gateway's own processes did, newest first. The lines are changes only; a process's card shows its last run, also one that changed nothing. Read again every 15 seconds.</p>
        <button
          type="button"
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
          className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-[13px] text-text hover:bg-bg-hover disabled:opacity-50"
        >
          <RefreshCw size={14} aria-hidden="true" className={query.isFetching ? 'animate-spin' : undefined} />
          Refresh
        </button>
      </div>

      <ul className="m-0 p-0 list-none grid gap-2 sm:grid-cols-2 lg:grid-cols-4" aria-label="Each process" data-testid="ee-activity-last">
        {PROCESSES.map((p) => {
          const last = data?.last?.[p]
          return (
            <li key={p} className="rounded-md border border-border bg-bg-elevated px-3 py-2" data-testid={`ee-activity-last-${p}`}>
              <div className="text-[12px] font-semibold text-text">{PROCESS_LABEL[p]}</div>
              <div className={`text-[12px] ${last && !last.ok ? 'text-warn' : 'text-muted'}`}>
                {last ? `last ran ${clock(last.at)}, ${last.ok ? 'ok' : 'failed'}` : 'not run since the gateway started'}
              </div>
              {last?.text ? <div className="text-[11.5px] text-muted truncate" title={last.text}>{last.text}</div> : null}
            </li>
          )
        })}
      </ul>

      <div className="flex flex-wrap items-end gap-3" role="group" aria-label="Filters">
        <label className="flex flex-col gap-1 text-[11px] text-muted">
          Process
          <select value={filters.process} onChange={(e) => set({ process: e.target.value as ActivityProcess | '' })}
            className="rounded-md border border-border bg-bg text-text text-[12.5px] px-2 py-1">
            <option value="">All</option>
            {PROCESSES.map((p) => <option key={p} value={p}>{PROCESS_LABEL[p]}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-muted">
          Repository
          <select value={filters.binding} onChange={(e) => set({ binding: e.target.value })}
            className="rounded-md border border-border bg-bg text-text text-[12.5px] px-2 py-1">
            <option value="">All</option>
            {bindings.map((b) => <option key={b} value={b}>{`${repos[b].owner}/${repos[b].repo}`}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-muted">
          Issue or merge request
          <input value={filters.number} onChange={(e) => set({ number: e.target.value })} inputMode="numeric"
            placeholder="number" aria-invalid={badNumber || undefined} aria-describedby={badNumber ? 'ee-activity-number-hint' : undefined}
            className="w-28 rounded-md border border-border bg-bg text-text text-[12.5px] px-2 py-1" />
          {badNumber ? <span id="ee-activity-number-hint" className="text-warn">a number, such as 58 or !58</span> : null}
        </label>
      </div>

      {query.isPending ? (
        <p className="text-[13px] text-muted" role="status">Reading the activity…</p>
      ) : query.isError && !data ? (
        <p className="text-[13px] text-warn" role="alert" data-testid="ee-activity-error">
          The activity could not be read: {query.error instanceof Error ? query.error.message : String(query.error)}
        </p>
      ) : (
        <>
          {query.isError ? (
            <p className="m-0 text-[13px] text-warn" role="alert" data-testid="ee-activity-stale">
              The last read failed, so this is the activity as it was read before. Press Refresh to read it again.
            </p>
          ) : null}
          {held.length ? (
            <section aria-label="What holds now" data-testid="ee-activity-open">
              <h3 className="m-0 mb-1.5 text-[12px] font-semibold text-text">What holds now</h3>
              <ul className="m-0 p-0 list-none flex flex-col gap-1">
                {held.map((e, i) => (
                  <li key={i} className="flex flex-wrap gap-x-2 text-[12.5px] text-text">
                    <span className="text-muted">{PROCESS_LABEL[e.process] ?? e.process}</span>
                    <span>{e.text}</span>
                    <span className="text-muted">{`since ${clock(e.since)}, last seen ${clock(e.seen_at)}`}</span>
                    <RowLink row={e} repos={repos} />
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          {data && data.rows.length ? (
            <table className="w-full border-collapse" data-testid="ee-activity-rows">
              <thead>
                <tr className="text-left text-[11px] text-muted uppercase tracking-[.06em]">
                  <th className={CELL}>When</th><th className={CELL}>Process</th><th className={CELL}>What</th><th className={CELL}>Link</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r, i) => (
                  <tr key={`${r.at}-${i}`} className="border-t border-border" data-event={r.event}>
                    <td className={`${CELL} text-muted whitespace-nowrap`} title={r.at}>{clock(r.at)}</td>
                    <td className={`${CELL} text-muted whitespace-nowrap`}>{PROCESS_LABEL[r.process] ?? r.process}</td>
                    <td className={`${CELL} text-text`}>
                      {r.text}
                      {r.since ? <span className="text-muted">{` (since ${clock(r.since)})`}</span> : null}
                    </td>
                    <td className={CELL}><RowLink row={r} repos={repos} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-[13px] text-muted" data-testid="ee-activity-empty">
              {filtered ? 'No lines match these filters.' : 'Nothing yet: a process writes a line only when something changes.'}
            </p>
          )}
        </>
      )}
    </div>
  )
}

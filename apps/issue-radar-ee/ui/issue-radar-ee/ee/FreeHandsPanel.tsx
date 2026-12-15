/**
 * EE (#512): which kinds of issue have free hands on this gateway, on the Overview
 * under "Needs you". Everything comes from `GET /crews/coverage` (`coverageApi.ts`),
 * read every 30 s: the rows, the numbers and the verdicts are the route's, this file
 * only lays them out. One button per family the crews' scopes name; the choice is kept
 * per repository in the browser. Nothing is shown before the first answer, or when the
 * repository has no crew.
 */
import { useState, type ReactNode } from 'react'

import { i18nT } from '../../../i18n/t'
import { useIssueRadar } from '../context'
import { storeCut, storedCut, useCoverage, type CoverageCrews, type CoverageRow, type CoverageSlots } from './coverageApi'

const T = {
  title: 'apps.issueRadarEe.freeHands.title',
  cut_by: 'apps.issueRadarEe.freeHands.cut_by',
  this_gateway: 'apps.issueRadarEe.freeHands.this_gateway',
  running: 'apps.issueRadarEe.freeHands.running',
  slots: 'apps.issueRadarEe.freeHands.slots',
  only_here: 'apps.issueRadarEe.freeHands.only_here',
  col_issue: 'apps.issueRadarEe.freeHands.col_issue',
  col_waiting: 'apps.issueRadarEe.freeHands.col_waiting',
  col_in_progress: 'apps.issueRadarEe.freeHands.col_in_progress',
  col_no_crew: 'apps.issueRadarEe.freeHands.col_no_crew',
  col_also: 'apps.issueRadarEe.freeHands.col_also',
  col_take: 'apps.issueRadarEe.freeHands.col_take',
  col_their_slots: 'apps.issueRadarEe.freeHands.col_their_slots',
  col_verdict: 'apps.issueRadarEe.freeHands.col_verdict',
  no_label: 'apps.issueRadarEe.freeHands.no_label',
  any_issue: 'apps.issueRadarEe.freeHands.any_issue',
  nothing_else: 'apps.issueRadarEe.freeHands.nothing_else',
  note_without: 'apps.issueRadarEe.freeHands.note_without',
  note_with: 'apps.issueRadarEe.freeHands.note_with',
  note_also: 'apps.issueRadarEe.freeHands.note_also',
  note_only: 'apps.issueRadarEe.freeHands.note_only',
  verdict_hands_free: 'apps.issueRadarEe.freeHands.verdict_hands_free',
  verdict_hands_busy: 'apps.issueRadarEe.freeHands.verdict_hands_busy',
  verdict_only_extra: 'apps.issueRadarEe.freeHands.verdict_only_extra',
  verdict_nobody: 'apps.issueRadarEe.freeHands.verdict_nobody',
  legend: 'apps.issueRadarEe.freeHands.legend',
  crews_title: 'apps.issueRadarEe.freeHands.crews_title',
  col_crews: 'apps.issueRadarEe.freeHands.col_crews',
  col_takes: 'apps.issueRadarEe.freeHands.col_takes',
  col_state: 'apps.issueRadarEe.freeHands.col_state',
  col_slots: 'apps.issueRadarEe.freeHands.col_slots',
  too_long: 'apps.issueRadarEe.freeHands.too_long',
  state_running: 'apps.issueRadarEe.freeHands.state_running',
  state_paused: 'apps.issueRadarEe.freeHands.state_paused',
  state_draining: 'apps.issueRadarEe.freeHands.state_draining',
  state_held: 'apps.issueRadarEe.freeHands.state_held',
} as const

function Chip({ children }: { children: ReactNode }) {
  return <span className="inline-block font-mono text-[11px] rounded px-1.5 py-px border border-border bg-bg-hover text-text whitespace-nowrap">{children}</span>
}

function Chips({ labels }: { labels: string[] }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      {labels.map((l, n) => <span key={l} className="inline-flex items-center gap-1">{n > 0 && <span className="text-muted">+</span>}<Chip>{l}</Chip></span>)}
    </span>
  )
}

function Slots({ slots }: { slots: CoverageSlots }) {
  const pct = slots.total ? Math.round((100 * slots.free) / slots.total) : 0
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span className="inline-block w-12 h-1.5 rounded-full bg-bg-hover overflow-hidden" aria-hidden>
        <span className="block h-full bg-ok" style={{ width: `${pct}%` }} />
      </span>
      {i18nT(T.slots, { free: slots.free, total: slots.total })}
    </span>
  )
}

function Count({ n, warn }: { n: number; warn?: boolean }) {
  if (!n) return <span className="text-muted">0</span>
  return warn ? <b className="text-warn">{n}</b> : <span>{n}</span>
}

function rowName(row: CoverageRow): ReactNode {
  if (row.kind === 'label') return <Chip>{row.label}</Chip>
  if (row.kind === 'none') return <span className="text-muted">{i18nT(T.no_label, { family: row.family ?? '' })}</span>
  const parts = [...(row.labels ?? []), ...(row.excludes ?? []).map((x) => `!${x}`)]
  return parts.length ? <Chips labels={parts} /> : <span className="text-muted">{i18nT(T.any_issue)}</span>
}

function Verdict({ row }: { row: CoverageRow }) {
  const text = i18nT(T[`verdict_${row.verdict}`])
  if (row.verdict === 'hands_free') return <b className="text-ok">{text}</b>
  if (row.verdict === 'nobody') return <b className="text-danger">{text}</b>
  // #711: why it waits, the words the Activity log and the issue page use.
  return (
    <span className="text-warn">
      {text}
      {row.why ? <span className="block text-[11px] text-muted" data-testid="ee-free-hands-why">{row.why}</span> : null}
    </span>
  )
}

function Row({ row }: { row: CoverageRow }) {
  const nobody = row.also_needs === null
  return (
    <tr data-testid="ee-free-hands-row" className="border-t border-border align-top">
      <td className="py-1.5 pr-3">{rowName(row)}</td>
      <td className="py-1.5 pr-3 tabular-nums"><Count n={row.waiting} /></td>
      <td className="py-1.5 pr-3 tabular-nums"><Count n={row.in_progress} /></td>
      <td className="py-1.5 pr-3 tabular-nums"><Count n={row.no_crew} warn /></td>
      <td className="py-1.5 pr-3">
        {nobody ? <span className="text-muted">—</span>
          : row.also_needs!.length ? <Chips labels={row.also_needs!} /> : <span className="text-muted">{i18nT(T.nothing_else)}</span>}
      </td>
      <td className="py-1.5 pr-3">
        {nobody ? <span className="text-muted">—</span> : (
          <>
            <b>{row.crews.length}</b> <span className="text-muted">{row.crews.join(', ')}</span>
            {row.notes.map((n) => (
              <div key={`${n.kind}:${n.labels.join('+')}`} data-testid="ee-free-hands-note" className="text-[11px] text-muted mt-0.5 flex flex-wrap items-center gap-1">
                {i18nT(n.kind === 'with' ? T.note_with : T.note_without)} <Chips labels={n.labels} />{n.kind === 'with' && <> {i18nT(T.note_also)}</>}: {n.kind === 'without' ? i18nT(T.note_only, { crews: n.crews.join(', ') }) : n.crews.join(', ')}
              </div>
            ))}
          </>
        )}
      </td>
      <td className="py-1.5 pr-3">{nobody ? null : <Slots slots={row.slots} />}</td>
      <td className="py-1.5"><Verdict row={row} /></td>
    </tr>
  )
}

function CrewsTable({ groups }: { groups: CoverageCrews[] }) {
  return (
    <table className="w-full text-[12px]">
      <thead>
        <tr className="text-left text-muted">
          <th className="font-medium pb-1 pr-3">{i18nT(T.col_crews)}</th>
          <th className="font-medium pb-1 pr-3">{i18nT(T.col_takes)}</th>
          <th className="font-medium pb-1 pr-3">{i18nT(T.col_state)}</th>
          <th className="font-medium pb-1">{i18nT(T.col_slots)}</th>
        </tr>
      </thead>
      <tbody>
        {groups.map((g) => (
          <tr key={g.crews.join(',')} data-testid="ee-free-hands-crews-row" className="border-t border-border align-top">
            <td className="py-1.5 pr-3"><b>{g.crews.join(', ')}</b></td>
            <td className="py-1.5 pr-3 font-mono text-[11px]">
              {g.scope || i18nT(T.any_issue)}
              {g.too_long && <div className="font-sans text-muted">{i18nT(T.too_long)}</div>}
            </td>
            <td className={`py-1.5 pr-3 ${g.state === 'running' ? 'text-ok' : 'text-muted'}`}>{i18nT(T[`state_${g.state}`])}</td>
            <td className="py-1.5"><Slots slots={g.slots} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function FreeHandsPanel() {
  const { active } = useIssueRadar()
  const { data } = useCoverage(active)
  // The pick of this session, per repository; a repository not picked in it reads the browser's.
  const repoKey = [active?.provider, active?.host, active?.owner, active?.repo].join('/')
  const [picks, setPicks] = useState<Record<string, string>>({})
  const picked = picks[repoKey] ?? storedCut(active)
  if (!data || !data.crews_total) return null
  const cut = data.cuts.find((c) => c.family === picked) ?? data.cuts.find((c) => c.family === data.default_family) ?? data.cuts[0]
  const g = data.gateway
  const pick = (family: string) => { setPicks((p) => ({ ...p, [repoKey]: family })); storeCut(active, family) }
  return (
    <section data-testid="ee-free-hands" className="rounded-xl border border-border bg-bg-elevated shadow-sm p-4 flex flex-col gap-3 text-[12px] text-text">
      <div>
        <div data-testid="ee-free-hands-gateway" className="flex flex-wrap items-center gap-x-2 gap-y-1">
          {g.name && <><b>{g.name}</b>{' '}</>}
          <span className="text-muted">{i18nT(T.this_gateway)}</span>{' '}
          <span>· {i18nT(T.running, { running: data.crews_running, total: data.crews_total })}</span>{' '}
          <span>· <Slots slots={data.slots} /></span>{' '}
        </div>
        <div className="text-muted mt-1">{i18nT(T.only_here)}</div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="text-[12px] font-semibold text-muted uppercase tracking-[.05em]">{i18nT(T.title)}</div>
        {cut?.family != null && (
          <div role="group" aria-label={i18nT(T.cut_by)} className="flex flex-wrap items-center gap-1">
            <span className="text-muted">{i18nT(T.cut_by)}</span>
            {data.cuts.map((c) => c.family && (
              <button
                key={c.family} type="button" aria-pressed={c.family === cut.family} onClick={() => pick(c.family!)}
                className={`font-mono text-[11px] rounded-md px-2 py-0.5 border cursor-pointer ${c.family === cut.family ? 'border-accent bg-accent-subtle text-text' : 'border-border bg-bg-elevated text-muted hover:text-text'}`}
              >{c.family}</button>
            ))}
          </div>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="text-left text-muted">
              {([T.col_issue, T.col_waiting, T.col_in_progress, T.col_no_crew, T.col_also, T.col_take, T.col_their_slots]).map((c) => (
                <th key={c} className="font-medium pb-1 pr-3">{i18nT(c)}</th>
              ))}
              <th className="pb-1"><span className="sr-only">{i18nT(T.col_verdict)}</span></th>
            </tr>
          </thead>
          <tbody>{cut?.rows.map((r, n) => <Row key={n} row={r} />)}</tbody>
        </table>
      </div>
      <div className="text-muted">{i18nT(T.legend)}</div>
      <div>
        <div className="text-[12px] font-semibold text-muted uppercase tracking-[.05em] mb-1">{i18nT(T.crews_title)}</div>
        <CrewsTable groups={data.crews} />
      </div>
    </section>
  )
}

/**
 * EE (#26, #40): the steps panel. A step is a background job the app runs on a
 * schedule for one repository under its own role, without a model (the merger
 * every 60 s). The panel lists each step with its last run and offers Run now;
 * "Last runs" opens the run log (`GET /steps/runs`).
 *
 * A build without the step runner answers 404 on `/steps`: the panel then says
 * that steps are not available instead of showing an error.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Badge, Btn } from '../../../components/ui'
import { eeSetupApi, SetupApiError } from '../api'
import { problemCopy } from './setupCopy'
import { takeRunsLinkFor } from './stepsLink'
import type { Step, StepRun } from './setupTypes'

const KEY = ['issue-radar-ee', 'setup', 'steps'] as const

/** The route is missing (an older build, answered by the dashboard's catch-all), not a refused request. */
export function stepsUnavailable(e: unknown): boolean {
  return e instanceof SetupApiError && ((e.status === 404 && e.code !== 'step_not_found') || e.code === 'not_json')
}

/** An error answer as its sentence and fix, the details after. */
export function errorText(e: unknown): string {
  if (e instanceof SetupApiError) {
    const c = problemCopy(e.code)
    const detail = e.message && e.message !== e.code ? ` (${e.message})` : ''
    return `${c.title} ${c.fix}${detail}`
  }
  return e instanceof Error ? e.message : String(e)
}

const OUTCOME: Record<string, { label: string; variant: 'ok' | 'err' | 'warn' | 'muted' }> = {
  ok: { label: 'ok', variant: 'ok' },
  failed: { label: 'failed', variant: 'err' },
  timeout: { label: 'timed out', variant: 'err' },
  refused: { label: 'refused', variant: 'warn' },
  skipped_busy: { label: 'skipped: busy', variant: 'muted' },
  stopped: { label: 'stopped', variant: 'warn' }, // #166: ended by Hard stop, or not run after Stop
}

export function outcomeBadge(outcome: string) {
  return OUTCOME[outcome] ?? { label: outcome || 'unknown', variant: 'muted' as const }
}

/** One line about a run: what it did, or why it did not. */
export function runText(run: StepRun): string {
  const who = run.login ? ` as ${run.login}` : ''
  const when = run.ended_at || run.started_at || ''
  // A refused or failed run leads with its reason in words; the runner's summary follows.
  const why = run.error ? problemCopy(run.error).title : ''
  const what = why && run.summary ? `${why} (${run.summary})`
    : why || run.summary || (run.exit_code != null ? `exit code ${run.exit_code}` : '')
  return [when && `${when}${who}`, what].filter(Boolean).join(' · ')
}

function RunsList({ binding, step }: { binding: string; step: string }) {
  const runs = useQuery({ queryKey: [...KEY, 'runs', binding, step], queryFn: () => eeSetupApi.stepRuns(binding, step, 10) })
  if (runs.isLoading) return <div className="text-[12px] text-muted">Reading…</div>
  if (runs.error) return <div className="text-[12px] text-danger" data-testid="ee-step-runs-error">{errorText(runs.error)}</div>
  const list = runs.data?.runs ?? []
  if (!list.length) return <div className="text-[12px] text-muted" data-testid="ee-step-runs-empty">No runs yet.</div>
  return (
    <ul className="flex flex-col gap-1" data-testid={`ee-step-runs-${binding}-${step}`}>
      {list.map((r) => {
        const b = outcomeBadge(r.outcome)
        return (
          <li key={r.run_id} className="flex flex-wrap items-center gap-2 text-[12px]" data-outcome={r.outcome}>
            <Badge variant={b.variant}>{b.label}</Badge>
            <span className="text-muted">{r.trigger === 'manual' ? 'run now' : 'scheduled'}</span>
            <span className="min-w-0 break-words">{runText(r)}</span>
            {r.actions?.length ? <span className="text-muted">({r.actions.join(', ')})</span> : null}
          </li>
        )
      })}
    </ul>
  )
}

function StepRow({ s }: { s: Step }) {
  const qc = useQueryClient()
  // #539: `?runs=<binding>.<step>` opens this step's runs once, and brings the row into view.
  const [linked] = useState(() => takeRunsLinkFor(s.binding, s.step))
  const [open, setOpen] = useState(linked)
  const row = useRef<HTMLLIElement>(null)
  useEffect(() => {
    if (linked) row.current?.scrollIntoView?.({ block: 'start' })
  }, [linked])
  const run = useMutation({
    mutationFn: () => eeSetupApi.runStep(s.binding, s.step),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: KEY })
    },
  })
  const last = s.last_run
  const b = last ? outcomeBadge(last.outcome) : null
  // A new last run: the open run log reads it too.
  const lastId = last?.run_id
  useEffect(() => {
    if (lastId) void qc.invalidateQueries({ queryKey: [...KEY, 'runs', s.binding, s.step] })
  }, [lastId, qc, s.binding, s.step])
  const id = `${s.binding}-${s.step}`
  return (
    <li ref={row} className="rounded-lg border border-border bg-bg p-3" data-testid={`ee-step-${id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[14px] font-semibold text-text-strong">{s.step}</span>
        <span className="text-[12px] text-muted">{s.binding} · {s.kind} · every {s.every_secs} s</span>
        {s.running ? <Badge variant="aim">running</Badge> : null}
        <span className="flex-1" />
        <Btn onClick={() => run.mutate()} disabled={run.isPending || s.running} data-testid={`ee-step-run-${id}`}>
          <Play className="lucide-inline" />{run.isPending ? 'Starting…' : 'Run now'}
        </Btn>
        <Btn onClick={() => setOpen((o) => !o)} data-testid={`ee-step-history-${id}`}>{open ? 'Hide runs' : 'Last runs'}</Btn>
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-2 text-[12px]" data-testid={`ee-step-last-${id}`}>
        {last && b ? (
          <><span className="text-muted">Last run:</span><Badge variant={b.variant}>{b.label}</Badge><span className="break-words">{runText(last)}</span></>
        ) : <span className="text-muted">No runs yet.</span>}
        {s.next_due_at ? <span className="text-muted">· next {s.next_due_at}</span> : null}
      </div>
      {run.data?.started ? <div className="mt-1 text-[12px] text-ok" data-testid={`ee-step-started-${id}`}>Started.</div> : null}
      {run.error ? (
        <div className="mt-1 text-[12px] text-warn" data-testid={`ee-step-error-${id}`}>
          {errorText(run.error)}
        </div>
      ) : null}
      {open ? <div className="mt-2"><RunsList binding={s.binding} step={s.step} /></div> : null}
    </li>
  )
}

export default function StepsPanel() {
  const steps = useQuery({
    queryKey: KEY,
    queryFn: eeSetupApi.steps,
    // Keeps polling after a passing error; stops only when the route is missing.
    // Every 2 s while a step runs, so its result shows when it ends.
    refetchInterval: (q) => (stepsUnavailable(q.state.error) ? false
      : q.state.data?.steps.some((x) => x.running) ? 2_000 : 15_000),
    retry: false,
  })
  if (steps.isLoading) return <div className="text-[13px] text-muted">Reading the steps…</div>
  if (stepsUnavailable(steps.error)) {
    return <div className="text-[13px] text-muted" data-testid="ee-steps-unavailable">Steps are not available in this build of Issue Radar EE.</div>
  }
  if (steps.error) {
    return <div className="text-[13px] text-danger" data-testid="ee-steps-error">{errorText(steps.error)}</div>
  }
  const list = steps.data?.steps ?? []
  return (
    <div className="flex flex-col gap-2" data-testid="ee-steps-panel">
      <p className="text-[13px] text-text">
        Background jobs per repository, each under its own role and from the default branch only. The merger merges
        approved merge requests here.
      </p>
      {list.length ? (
        <ul className="flex flex-col gap-2">{list.map((s) => <StepRow key={`${s.binding}-${s.step}`} s={s} />)}</ul>
      ) : (
        <div className="text-[13px] text-muted" data-testid="ee-steps-empty">
          No steps yet. Without a merger step nothing is merged, even after a person approves. Steps are added with
          the config file: <code>bin/ee-config apply</code> (see <code>docs/modules/config.md</code>, &quot;steps&quot;).
        </div>
      )}
    </div>
  )
}

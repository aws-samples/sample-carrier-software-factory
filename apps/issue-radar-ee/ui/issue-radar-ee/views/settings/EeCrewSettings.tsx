/**
 * Issue Radar EE: the repository settings upstream does not have.
 *
 * - `crew_writable_labels` (U4): labels a crew in this repository MAY write beyond
 *   the claim and the needs-human label, e.g. a triage crew's `tier::1..3`.
 * - `crew_idle_secs` (U5): the fallback idle interval. With event wakes on, a day
 *   (86400) means a quiet crew costs no model turns.
 *
 * Saved with the same merge-one-key `PUT /crews/settings` the protocol block uses.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { Btn, Input } from '../../../../components/ui'
import { issueRadarApi, type RepoRef } from '../../api'
import { repoScopeKey } from '../../lib/links'

interface EeSettings {
  crew_writable_labels?: string[]
  crew_idle_secs?: number
}

export default function EeCrewSettings({ repoRef, settings }: { repoRef: RepoRef; settings: EeSettings | undefined }) {
  const qc = useQueryClient()
  const scope = repoScopeKey(repoRef)
  const [labels, setLabels] = useState('')
  const [idle, setIdle] = useState('')
  const [status, setStatus] = useState('')

  useEffect(() => {
    setLabels((settings?.crew_writable_labels ?? []).join(', '))
    setIdle(String(settings?.crew_idle_secs ?? ''))
  }, [settings?.crew_writable_labels, settings?.crew_idle_secs])

  const save = useMutation({
    mutationFn: (patch: Record<string, unknown>) =>
      issueRadarApi.putCrewSettings(repoRef, patch as never),
    onMutate: () => setStatus('Saving…'),
    onSuccess: () => {
      setStatus('Saved')
      void qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'crew-settings', scope] })
      void qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'crews', scope] })
    },
    onError: (e: unknown) => setStatus(`Not saved: ${e instanceof Error ? e.message : String(e)}`),
  })

  const submit = () => {
    const list = labels.split(',').map((s) => s.trim()).filter(Boolean)
    const n = Number(idle)
    if (!Number.isInteger(n) || n < 15 || n > 86400) {
      setStatus('Idle interval must be a whole number of seconds, 15–86400')
      return
    }
    save.mutate({ crew_writable_labels: list, crew_idle_secs: n })
  }

  return (
    <div className="mt-6 flex flex-col gap-4" data-testid="ee-crew-settings">
      <div className="flex flex-col gap-1.5">
        <label className="text-[13px] font-semibold text-text-strong" htmlFor="ee-writable-labels">
          Labels crews may write
        </label>
        <Input
          id="ee-writable-labels"
          value={labels}
          onChange={(e) => setLabels(e.target.value)}
          placeholder="tier::1, tier::2, tier::3"
          disabled={!settings}
          className="w-full"
          data-testid="ee-writable-labels"
        />
        <div className="text-[13px] text-muted">
          Comma-separated. On top of the claim and needs-human labels. A triage crew needs its tier labels here.
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <label className="text-[13px] font-semibold text-text-strong" htmlFor="ee-idle-secs">
          Fallback idle interval
        </label>
        <div className="flex items-center gap-2">
          <Input
            id="ee-idle-secs"
            type="number"
            min={15}
            max={86400}
            value={idle}
            onChange={(e) => setIdle(e.target.value)}
            disabled={!settings}
            className="max-w-[140px] flex-none"
            data-testid="ee-idle-secs"
          />
          <span className="text-[13px] text-muted">seconds</span>
        </div>
        <div className="text-[13px] text-muted">
          Crews wake on forge and tracker events; this timer only covers what the watcher misses. Every tick is a model turn.
        </div>
      </div>
      <div className="flex items-center gap-3">
        <Btn onClick={submit} disabled={!settings || save.isPending} data-testid="ee-settings-save">Save</Btn>
        <span aria-live="polite" className="text-[13px] text-muted" data-testid="ee-settings-status">{status}</span>
      </div>
    </div>
  )
}

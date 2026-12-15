/**
 * EE: "Wake now" (#18489) -- one crew turn right now, through the same wake a forge
 * signal uses. A wake can be declined without anything failing (the crew is
 * mid-turn or stopped), so the result is shown on the button, not as an error.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Zap } from 'lucide-react'

import { Btn } from '../../../components/ui'
import { issueRadarApi, type RepoRef } from '../api'
import { problemCopy } from './setupCopy'

export default function WakeNowButton({
  repoRef, crewId, paused, invalidateKey,
}: { repoRef: RepoRef; crewId: string; paused: boolean; invalidateKey?: readonly unknown[] }) {
  const qc = useQueryClient()
  const wake = useMutation({
    mutationFn: () => issueRadarApi.wakeCrew(repoRef, crewId),
    onSuccess: () => { if (invalidateKey) void qc.invalidateQueries({ queryKey: invalidateKey }) },
  })
  // A wake this gateway refuses on purpose (409, a SetupApiError): a short label, the route's message as the title.
  const code = (wake.error as { code?: unknown } | null)?.code
  const label = wake.isPending
    ? 'Waking…'
    : code === 'triage_off'
      ? 'Triage off here'
      : code === 'triager_no_account'
        ? 'No triager account'
      : code === 'shims_start_failed'
        ? 'Shims did not start'
        : code === 'gateway_stopped'
          ? 'Factory paused'
          : wake.isError
            ? 'Wake failed'
            : wake.data
              ? (wake.data.started ? 'Woken' : 'Busy — not woken')
              : 'Wake now'
  const title = paused
    ? 'Paused crews do not wake; resume it first'
    : code === 'gateway_stopped'
      ? problemCopy('gateway_stopped').title // #166: the 409's sentence
      : wake.isError
        ? String(wake.error instanceof Error ? wake.error.message : wake.error)
        : 'Give this crew one turn now'
  return (
    <Btn
      onClick={() => { wake.mutate() }}
      disabled={wake.isPending || paused}
      title={title}
      data-testid="crew-wake-now"
      data-state={wake.isPending ? 'pending' : wake.isError ? 'error' : wake.data ? (wake.data.started ? 'started' : 'declined') : 'idle'}
    >
      <Zap className="lucide-inline" />
      {label}
    </Btn>
  )
}

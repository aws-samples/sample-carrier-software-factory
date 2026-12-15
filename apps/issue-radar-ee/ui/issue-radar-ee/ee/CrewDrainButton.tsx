/**
 * EE (#393, docs/designs/gateway-drain.md): a crew's "Drain", beside Pause. A draining
 * crew takes no new issue, finishes the ones it holds, and is paused `drained` once it
 * holds none. While it drains the button says since when and ends the drain. Nothing on
 * a paused crew, or on a backend that sends no `draining_since`.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Hourglass } from 'lucide-react'

import { Btn } from '../../../components/ui'
import { fmtDateTime } from '../../../i18n/format'
import { i18nT } from '../../../i18n/t'
import { issueRadarApi, type RepoRef } from '../api'

export default function CrewDrainButton({
  repoRef, crewId, paused, drainingSince, invalidateKey,
}: {
  repoRef: RepoRef; crewId: string; paused: boolean; drainingSince?: string; invalidateKey?: readonly unknown[]
}) {
  const qc = useQueryClient()
  const drain = useMutation({
    mutationFn: (on: boolean) => issueRadarApi.setCrewDraining(repoRef, crewId, on),
    // The answer goes into the page's record, so the button follows that record alone: a
    // pause or a resume that ends the drain later shows Drain again (review of !413).
    onSuccess: (res) => {
      if (invalidateKey) {
        qc.setQueryData(invalidateKey, (prev: unknown) => {
          const p = prev as { crew?: object } | undefined
          return p && p.crew ? { ...p, crew: { ...p.crew, draining_since: res.crew.draining_since ?? '' } } : prev
        })
      }
    },
    onSettled: () => { if (invalidateKey) void qc.invalidateQueries({ queryKey: invalidateKey }) },
  })
  if (paused || drainingSince === undefined) return null
  const since = drainingSince
  if (since) {
    return (
      <span className="inline-flex items-center gap-2" data-testid="crew-draining">
        <span className="text-[12px] text-muted">
          {i18nT('apps.issueRadarEe.crews.draining_since', { time: fmtDateTime(since) })}
        </span>
        <Btn onClick={() => { drain.mutate(false) }} disabled={drain.isPending}
          title={i18nT('apps.issueRadarEe.crews.undrain_title')} data-testid="crew-undrain">
          {i18nT('apps.issueRadarEe.crews.undrain')}
        </Btn>
      </span>
    )
  }
  return (
    <Btn onClick={() => { drain.mutate(true) }} disabled={drain.isPending}
      title={i18nT('apps.issueRadarEe.crews.drain_title')} data-testid="crew-drain">
      <Hourglass className="lucide-inline" />{i18nT('apps.issueRadarEe.crews.drain')}
    </Btn>
  )
}

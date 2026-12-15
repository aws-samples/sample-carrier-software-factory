/**
 * EE (#602): how often this gateway looks for a new release of the factory, one line in the
 * "Refresh" section of the general Settings page (one mount line in
 * `views/settings/GeneralSettings.tsx`).
 *
 * The value is the gateway's, not the browser's: the look runs in the backend also when no
 * page is open (`ee_release_notice.py`). `GET /release/look` reads it with its choices,
 * `PUT /release/look` keeps it, and the backend's loop waits by the new value at once.
 * Nothing is shown on a backend without the route, or with no query client (upstream tests).
 */
import { QueryClientContext, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useContext } from 'react'

import SimpleSelect from '../../../components/SimpleSelect'
import { fmtUnit } from '../../../i18n/format'
import { i18nT } from '../../../i18n/t'
import { eeSetupApi } from '../api'
import type { ReleaseLook } from './setupTypes'

export const RELEASE_LOOK_KEY = ['issue-radar-ee', 'setup', 'release-look'] as const

export default function ReleaseLookSetting() {
  return useContext(QueryClientContext) ? <LookRow /> : null
}

/** A number of seconds as the select shows it; 0 is its own words (a mode, not a duration). */
export function lookLabel(secs: number): string {
  if (secs === 0) return i18nT('apps.issueRadarEe.release.look_off')
  if (secs % 3600 === 0) return fmtUnit(secs / 3600, 'hour', { unitDisplay: 'short' })
  if (secs % 60 === 0) return fmtUnit(secs / 60, 'minute', { unitDisplay: 'short' })
  return fmtUnit(secs, 'second', { unitDisplay: 'short' })
}

function LookRow() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: RELEASE_LOOK_KEY, queryFn: eeSetupApi.releaseLook, retry: false })
  const save = useMutation({
    mutationFn: (secs: number) => eeSetupApi.setReleaseLook(secs),
    onSuccess: (r: ReleaseLook) => { qc.setQueryData<ReleaseLook>(RELEASE_LOOK_KEY, r) },
  })
  const look = q.data
  if (!look || !Array.isArray(look.choices)) return null
  const label = i18nT('apps.issueRadarEe.release.look_label')
  const failed = save.error instanceof Error ? save.error.message : save.error ? String(save.error) : ''
  return (
    <div className="flex items-start justify-between gap-4" data-testid="release-look">
      <div className="min-w-0">
        <div className="text-[13px] font-medium">{label}</div>
        <div className="text-[12px] text-muted mt-0.5">
          {i18nT('apps.issueRadarEe.release.look_hint', { backoff: lookLabel(look.backoff_secs) })}
        </div>
        {failed && (
          <div className="text-[12px] text-danger mt-0.5" role="alert">
            {i18nT('apps.issueRadarEe.release.look_failed', { why: failed })}
          </div>
        )}
      </div>
      <SimpleSelect
        options={look.choices.map(s => String(s))}
        optionLabels={look.choices.map(s => lookLabel(s))}
        value={String(look.every_secs)}
        onChange={v => save.mutate(Number(v))}
        aria-label={label}
        busy={save.isPending}
        style={{ flexShrink: 0 }}
      />
    </div>
  )
}

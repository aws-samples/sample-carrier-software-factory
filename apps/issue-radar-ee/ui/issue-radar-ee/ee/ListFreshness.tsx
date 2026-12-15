/**
 * EE (#137): how old a cached list is. The watcher reads the open issues and merge
 * requests again every 10 minutes (`ee_reconcile`); when its last read failed, or the
 * rows are older than two of its passes, the list says when it was read, so old rows
 * are not passed off as current. Nothing shows for a fresh list.
 */
import { AlertTriangle } from 'lucide-react'

import { i18nT } from '../../../i18n/t'

/** Two watcher passes (`ee_reconcile.RECONCILE_SECS` is 600 s). */
export const OLD_LIST_SECS = 1200

export interface ListFreshnessData {
  from_cache?: boolean
  age_sec?: number
  reconcile_error?: string
}

export default function ListFreshness({ data, provider, testId, now = Date.now() }: {
  data: ListFreshnessData | undefined
  provider: string
  testId: string
  now?: number
}) {
  if (!data?.from_cache || typeof data.age_sec !== 'number') return null
  const error = (data.reconcile_error ?? '').trim()
  if (!error && data.age_sec < OLD_LIST_SECS) return null
  const time = new Date(now - data.age_sec * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (error) {
    const text = i18nT('apps.issueRadarEe.sync.read_failed', { provider, error, time })
    return (
      <span className="inline-flex items-center gap-1 text-warn" title={text} role="status" data-testid={testId}>
        <AlertTriangle size={11} aria-hidden="true" />
        {i18nT('apps.issueRadarEe.sync.as_of', { time })}
        <span className="sr-only">{text}</span>
      </span>
    )
  }
  return (
    <span className="text-muted" role="status" data-testid={testId}>
      {i18nT('apps.issueRadarEe.sync.as_of', { time })}
    </span>
  )
}

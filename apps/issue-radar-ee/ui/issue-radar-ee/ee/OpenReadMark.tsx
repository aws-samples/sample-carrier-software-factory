/**
 * EE: the small refresh mark of a screen that still shows what it had while it reads
 * the code host once on open (#40, `useOpenRead` in `ee/issueSync.ts`). In the issue's
 * header for the page, at the list's count for the Issues view.
 */
import { RefreshCw } from 'lucide-react'

import { i18nT } from '../../../i18n/t'

export default function OpenReadMark({ provider, testId }: { provider: string; testId: string }) {
  const text = i18nT('apps.issueRadarEe.sync.reading_now', { provider })
  return (
    <span className="inline-flex items-center text-muted" title={text} role="status" data-testid={testId}>
      <RefreshCw size={11} className="animate-spin motion-reduce:animate-none" aria-hidden="true" />
      <span className="sr-only">{text}</span>
    </span>
  )
}

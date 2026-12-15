/**
 * EE (#517): on the Overview, one notice while a repository of this gateway has no app
 * account (`automation`) here: the setup check's own sentence for each such repository,
 * with the link to its "App account (automation)" row (`?setup=app-account`,
 * ee/setupLink.ts). Read with `GET /setup/check` every 5 minutes; nothing while every
 * repository has one, while the check cannot be read, or on a backend that sends no
 * such problem.
 */
import { QueryClientContext, useQuery } from '@tanstack/react-query'
import { AlertTriangle } from 'lucide-react'
import { useContext } from 'react'

import { eeSetupApi } from '../api'
import { APP_ACCOUNT_NOTICE as T } from './setupCopy'

export const APP_ACCOUNT_KEY = ['issue-radar-ee', 'setup', 'check', 'app-account'] as const

/** Mounted on the Overview, which upstream tests may render with no query client:
 * there it shows nothing rather than fail. */
export default function AppAccountNotice() {
  return useContext(QueryClientContext) ? <Notice /> : null
}

/** Only an address of this app's own page is made a link. */
const ownLink = (link?: string) => (link && link.startsWith('/apps/issue-radar-ee?') ? link : null)

function Notice() {
  const q = useQuery({ queryKey: APP_ACCOUNT_KEY, queryFn: () => eeSetupApi.check(), refetchInterval: 5 * 60_000, retry: false })
  const missing = (q.data?.problems ?? []).filter((p) => p.code === 'automation_missing' && p.binding && p.message)
  if (!missing.length) return null
  return (
    <div role="status" data-testid="ee-app-account-notice"
      className="flex items-start gap-2 rounded-lg border border-warn bg-warn-subtle px-3 py-2 text-[13px] text-text">
      <AlertTriangle size={14} className="mt-0.5 shrink-0 text-warn" aria-hidden="true" />
      <ul className="min-w-0 flex-1">
        {missing.map((p) => {
          const link = ownLink(p.link)
          return (
            <li key={p.binding} data-testid={`ee-app-account-notice-${p.binding}`}>
              {p.message}.{' '}
              {link ? <a href={link} className="underline" data-testid={`ee-app-account-notice-${p.binding}-link`}>{T.open}</a> : null}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

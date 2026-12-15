/**
 * EE: a repository's setup state at the end of its row in the left rail: a green
 * dot when it works, "N left" while setup is not finished, a warning icon when
 * something is wrong. Nothing while the state is unknown.
 */
import { useQueryClient } from '@tanstack/react-query'
import { AlertTriangle } from 'lucide-react'

import type { RepoRef } from '../api'
import { stateOf, useReposState } from './repoSetupApi'

export default function RepoStateMark(props: { repoRef: RepoRef }) {
  // The rail is also rendered without a query client (upstream's own tests of
  // SettingsSection do): no state can be read there, so no mark.
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks -- a provider is there for the row's whole life, or never
    useQueryClient()
  } catch {
    return null
  }
  return <Mark {...props} />
}

function Mark({ repoRef }: { repoRef: RepoRef }) {
  const q = useReposState()
  const s = stateOf(q.data?.repos, repoRef)
  if (!s) return null
  // The last answer after a failed refresh: shown dimmed, it may be out of date.
  const old = q.isError ? ' opacity-50' : ''
  const stale = q.isError ? ' (could not be refreshed)' : ''
  if (s.status === 'problem') {
    return (
      <span className={`flex-shrink-0 text-danger${old}`} title={`Something is wrong${stale}`} data-testid="ee-repo-mark" data-status="problem">
        <AlertTriangle size={14} aria-hidden="true" />
        <span className="sr-only">Something is wrong</span>
      </span>
    )
  }
  if (s.status === 'working') {
    return (
      <span className={`flex-shrink-0 w-2 h-2 rounded-full bg-ok${old}`} title={`Working${stale}`} data-testid="ee-repo-mark" data-status="working">
        <span className="sr-only">Working</span>
      </span>
    )
  }
  const left = s.left || s.items.filter((i) => i.state !== 'done').length
  return (
    <span
      className={`flex-shrink-0 px-1.5 py-px rounded-full text-[11px] leading-[16px] font-medium bg-warn-subtle text-warn-text whitespace-nowrap${old}`}
      title={`Setup not finished${stale}`} data-testid="ee-repo-mark" data-status="unfinished"
    >{left ? `${left} left` : 'not finished'}</span>
  )
}

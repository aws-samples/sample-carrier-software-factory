/**
 * EE (U1): "this will be recorded as …", shown next to the actions BEFORE they run.
 *
 * Upstream Issue Radar runs every forge call under one gateway login, so the only
 * honest answer it could give is "the gateway's". Issue Radar EE gives each role
 * its own identity (see backend/identity.py); this line names the one the next
 * click will use, on the code host and, when issues live elsewhere, the tracker.
 */
import { useQuery } from '@tanstack/react-query'
import { UserCheck } from 'lucide-react'

import { issueRadarApi, type RepoRef } from '../api'
import { repoScopeKey } from '../lib/links'
import type { ActingAs, RoleLogins } from './actingAsTypes'

export function useActingAs(repoRef: RepoRef) {
  return useQuery({
    queryKey: ['issue-radar-ee', 'acting-as', repoScopeKey(repoRef)],
    queryFn: () => issueRadarApi.actingAs(repoRef),
    staleTime: 5 * 60_000,
  })
}

const name = (login: string | undefined) => (login ? login : 'unknown')

/** `ee-operator (code host) · operator (Redmine)` -- the tracker half only when there is one. */
export function describeLogins(l: RoleLogins | undefined, tracker: string): string {
  if (!l) return 'unknown'
  const parts = [`${name(l.code_host)} (code host)`]
  if (tracker && l.tracker !== undefined) parts.push(`${name(l.tracker)} (${tracker === 'redmine' ? 'Redmine' : tracker})`)
  return parts.join(' · ')
}

/** The sentence for one surface. Pure, so the copy is pinned by tests. */
export function actingAsText(data: ActingAs, who: 'you' | { crew: string }): string {
  if (!data.per_role) {
    return `All actions here, yours and the crews', are recorded as ${describeLogins(data.background, data.tracker)} — one shared login.`
  }
  if (who === 'you') {
    if (data.you_not_carried) {
      return 'Your actions are off on this gateway: your token was not brought here. Approve and comment on the code host; the merger counts it.'
    }
    const merge = data.merge?.code_host ? ` Merges land as ${data.merge.code_host} after a person approves.` : ''
    return `Your actions here are recorded as ${describeLogins(data.you, data.tracker)}.${merge}`
  }
  const own = data.crews[who.crew]
  if (!own) return `This crew has no identity of its own; it acts as ${describeLogins(data.background, data.tracker)}.`
  // An empty login: the crew's credential is missing or refused, so the code host refuses its calls.
  if (!own.code_host) return 'This crew has no working account on the code host yet, so its calls there are refused.'
  return `This crew acts as ${describeLogins(own, data.tracker)}.`
}

export default function ActingAsLine({ repoRef, who = 'you' }: { repoRef: RepoRef; who?: 'you' | { crew: string } }) {
  const q = useActingAs(repoRef)
  // #50: the line arrives a moment after the page. Until it does, an invisible
  // line of the same size holds its place, so the actions below do not move
  // under the pointer when it appears.
  if (q.isPending) {
    return (
      <div className="flex items-start gap-1.5 text-[12px] invisible" aria-hidden="true" data-testid="ee-acting-as-placeholder">
        <UserCheck className="lucide-inline mt-[2px] shrink-0" />
        <span>Your actions here are recorded as a login (code host).</span>
      </div>
    )
  }
  if (!q.data) return null
  const shared = !q.data.per_role
  const warn = shared || (who === 'you' && !!q.data.you_not_carried)
  return (
    <div
      className={`flex items-start gap-1.5 text-[12px] ${warn ? 'text-warn' : 'text-muted'}`}
      data-testid="ee-acting-as"
      data-shared={shared ? 'true' : 'false'}
    >
      <UserCheck className="lucide-inline mt-[2px] shrink-0" />
      <span>{actingAsText(q.data, who)}</span>
    </div>
  )
}

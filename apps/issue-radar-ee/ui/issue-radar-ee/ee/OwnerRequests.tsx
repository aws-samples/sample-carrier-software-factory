/**
 * EE (#139): what an agent asked to do as the owner (`ee-owner`), on the Overview.
 * Each request shows exactly what would be written: the issue's title, text and
 * labels, or the label change. Nothing runs until she presses Approve; Reject runs
 * nothing. Shown only while a request waits.
 *
 *   GET  /owner-requests               {pending}
 *   POST /owner-requests/{id}/approve  runs it as her
 *   POST /owner-requests/{id}/reject
 */
import { QueryClientContext, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useContext, useEffect, useState } from 'react'

import { Btn } from '../../../components/ui'
import { safeHttpUrl } from '../../../lib/safeUrl'
import { setupCall } from '../api'
import { takeOwnerRequest } from './needsLink'

export interface OwnerOp {
  kind: 'issue_create' | 'labels'
  title?: string
  body?: string
  labels?: string[]
  target?: 'issue' | 'mr'
  number?: number
  add?: string[]
  remove?: string[]
}

export interface OwnerRequest {
  id: string
  /** What the card shows, as one value; Approve sends it back, and a request that changed is refused. */
  digest?: string
  state: 'pending' | 'running' | 'done' | 'failed' | 'rejected' | 'expired'
  summary: string
  op: OwnerOp
  project?: string
  asked_from?: string
  created?: number
  result?: { number?: number; url?: string | null; labels?: string[] } | null
  error?: string
}

export interface OwnerRequestsApi {
  list: () => Promise<{ pending: OwnerRequest[] }>
  decide: (id: string, verb: 'approve' | 'reject', digest?: string) => Promise<OwnerRequest>
}

export const ownerRequestsApi: OwnerRequestsApi = {
  list: () => setupCall('GET', '/owner-requests'),
  decide: (id, verb, digest) => setupCall('POST', `/owner-requests/${encodeURIComponent(id)}/${verb}`,
    verb === 'approve' ? { digest } : {}),
}

export const POLL_MS = 5000
/** How long a request she decided here keeps its outcome on screen (#173). */
export const DECIDED_SHOWN_MS = 8000

function ago(created: number | undefined, now: number): string {
  if (!created) return ''
  const min = Math.max(0, Math.round((now - created * 1000) / 60000))
  return min < 1 ? 'just now' : min < 60 ? `${min} min ago` : `${Math.round(min / 60)} h ago`
}

function Labels({ names, sign }: { names?: string[]; sign?: string }) {
  if (!names?.length) return null
  return (
    <span className="inline-flex flex-wrap gap-1">
      {names.map((n) => (
        <code key={n} className="px-1.5 py-0.5 rounded text-xs" style={{ background: 'var(--bg-elevated)' }}>{sign}{n}</code>
      ))}
    </span>
  )
}

function Detail({ op }: { op: OwnerOp }) {
  if (op.kind === 'labels') {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm" data-testid="owner-request-labels">
        <Labels names={op.add} sign="+ " />
        <Labels names={op.remove} sign="− " />
      </div>
    )
  }
  // The whole text, always: what she approves is what is published (the gateway caps it at 64 KiB).
  const body = op.body ?? ''
  return (
    <div className="space-y-1 text-sm">
      <div className="font-medium" data-testid="owner-request-title">{op.title}</div>
      {body && (
        <pre className="whitespace-pre-wrap break-words max-h-96 overflow-auto rounded border border-border p-2 text-xs"
          data-testid="owner-request-body">
          {body}
        </pre>
      )}
      <Labels names={op.labels} />
    </div>
  )
}

function Row({ req, api, now, onDecided, linked = false }: {
  req: OwnerRequest; api: OwnerRequestsApi; now: number; onDecided: (r: OwnerRequest) => void; linked?: boolean
}) {
  const qc = useQueryClient()
  const decide = useMutation({
    mutationFn: (verb: 'approve' | 'reject') => api.decide(req.id, verb, req.digest),
    onSuccess: (r) => { onDecided(r) },
    onSettled: () => { void qc.invalidateQueries({ queryKey: ['ee', 'owner-requests'] }) },
  })
  const done = decide.data ?? (['done', 'failed', 'rejected', 'expired'].includes(req.state) ? req : undefined)
  const busy = decide.isPending || req.state === 'running'
  // #632: the address comes from the code host's answer; only http(s) becomes a link.
  const openUrl = done?.result?.url ? safeHttpUrl(done.result.url) : null
  return (
    <li className={`rounded-lg border p-3 space-y-2 ${linked ? 'border-accent' : 'border-border'}`} data-testid="owner-request"
      data-id={req.id} data-linked={linked ? 'true' : undefined} tabIndex={linked ? -1 : undefined}>
      <div className="text-sm" data-testid="owner-request-summary">{req.summary}</div>
      <Detail op={req.op} />
      <div className="text-xs text-muted">
        Asked {ago(req.created, now)}{req.asked_from ? ` from ${req.asked_from}` : ''}. Any agent can ask; check what it would write.
      </div>
      {done ? (
        <div className="text-sm" data-testid="owner-request-outcome">
          {done.state === 'done'
            ? <>Done as you.{openUrl ? <> <a href={openUrl} target="_blank" rel="noreferrer" className="underline">Open it</a></> : null}</>
            : done.state === 'rejected' ? 'Rejected. Nothing was written.'
              : done.state === 'expired' ? 'Expired. Nothing was written.' : `Failed: ${done.error ?? 'the code host refused it'}`}
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          {decide.isError && (
            // The request is still pending: she may try again, or reject it.
            <div className="w-full text-sm text-danger" data-testid="owner-request-error">
              {decide.error instanceof Error ? decide.error.message : 'The decision did not reach the gateway'}
            </div>
          )}
          <Btn primary disabled={busy} onClick={() => decide.mutate('approve')} data-testid="owner-request-approve">
            {busy ? 'Working…' : 'Approve and run as me'}
          </Btn>
          <Btn disabled={busy} onClick={() => decide.mutate('reject')} data-testid="owner-request-reject">Reject</Btn>
        </div>
      )}
    </li>
  )
}

/** Rendered without a query client too (upstream's own Overview tests do): nothing is asked there. */
export default function OwnerRequests(props: { api?: OwnerRequestsApi; now?: number }) {
  return useContext(QueryClientContext) ? <Waiting {...props} /> : null
}

function Waiting({ api = ownerRequestsApi, now = Date.now() }: { api?: OwnerRequestsApi; now?: number }) {
  const q = useQuery({ queryKey: ['ee', 'owner-requests'], queryFn: api.list, refetchInterval: POLL_MS, retry: false })
  // A request she decided here shows its outcome for DECIDED_SHOWN_MS, then leaves the
  // list (#173): before, it stayed until the page was reloaded, under a "(0)" header.
  const [decided, setDecided] = useState<Record<string, OwnerRequest>>({})
  const [decidedAt, setDecidedAt] = useState<Record<string, number>>({})
  useEffect(() => {
    const times = Object.values(decidedAt)
    if (!times.length) return undefined
    // One timer, for the oldest: each card leaves DECIDED_SHOWN_MS after its own decision.
    const wait = Math.max(0, Math.min(...times) + DECIDED_SHOWN_MS - Date.now())
    const t = setTimeout(() => {
      const cut = Date.now() - DECIDED_SHOWN_MS
      const keep = (id: string) => (decidedAt[id] ?? 0) > cut
      setDecided((m) => Object.fromEntries(Object.entries(m).filter(([id]) => keep(id))))
      setDecidedAt((m) => Object.fromEntries(Object.entries(m).filter(([id]) => keep(id))))
    }, wait)
    return () => { clearTimeout(t) }
  }, [decidedAt])
  const pending = q.data?.pending ?? []
  const rows = [...pending, ...Object.values(decided).filter((d) => !pending.some((p) => p.id === d.id))]
  // #173: `ee-owner` prints a link to this page with `request=<id>`: once the list has
  // that request, bring its card into view and mark it.
  const [linked] = useState(takeOwnerRequest)
  const [shown, setShown] = useState(false)
  const has = !!linked && pending.some((p) => p.id === linked)
  useEffect(() => {
    if (!has || shown) return
    const el = document.querySelector<HTMLElement>(`[data-testid="owner-request"][data-id="${linked}"]`)
    if (!el) return
    setShown(true)
    el.scrollIntoView?.({ block: 'center' })
    el.focus({ preventScroll: true })
  }, [has, shown, linked])
  if (!rows.length) return null
  return (
    <section className="rounded-xl border border-border p-4 space-y-3" style={{ background: 'var(--card)' }}
      data-testid="owner-requests" aria-label="Asked to act as you">
      <h2 className="text-sm font-semibold">Asked to act as you ({pending.length})</h2>
      <ul className="space-y-2">
        {rows.map((r) => (
          <Row key={r.id} req={decided[r.id] ?? r} api={api} now={now} linked={r.id === linked}
            onDecided={(d) => {
              setDecided((m) => ({ ...m, [d.id]: d }))
              setDecidedAt((m) => ({ ...m, [d.id]: Date.now() }))
            }} />
        ))}
      </ul>
    </section>
  )
}

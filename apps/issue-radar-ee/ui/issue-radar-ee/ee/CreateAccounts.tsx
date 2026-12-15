/**
 * EE: the pieces of "Create the accounts for me" in the repository block: one row
 * per account with its state, why nothing can be created, one failed account, and
 * the run that calls `POST /accounts/create` once per row.
 *
 * Nothing here ever holds a token: the gateway stores what the code host returns,
 * and the answers carry names and dates only.
 */
import { CheckCircle2, Circle, CircleAlert, CircleDashed, RefreshCw } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'

import { SetupApiError } from '../api'
import { accountKey, accountsApi, type AccountsPlan, type PlanAccount } from './accountsApi'
import { serial } from './SetupPage'
import {
  accountLevel, cannotCreateCopy, createFailureCopy, CREATE_ROW_WORD, forgeSaidCopy, shorterExpiryCopy,
  type AccountOwner, type CannotCreateContext, type CreateRowState,
} from './setupCopy'

const ROW_ICON: Record<CreateRowState, { Icon: typeof Circle; tone: string }> = {
  todo: { Icon: Circle, tone: 'text-muted' },
  next: { Icon: CircleDashed, tone: 'text-muted' },
  creating: { Icon: RefreshCw, tone: 'text-accent animate-spin' },
  done: { Icon: CheckCircle2, tone: 'text-ok' },
  failed: { Icon: CircleAlert, tone: 'text-danger' },
}

/** Who an account is for, as the sentences name it. */
export const ownerOf = (a: PlanAccount): AccountOwner => (a.crew ? { role: 'crew', crewName: a.crew.name } : { role: a.role as AccountOwner['role'] })

/** The account a crew's own plan would create: named by the crew's id, or the one
 * crew account a plan for one crew lists. Nothing when the plan refuses or the account exists. */
export function crewAccountOf(plan: AccountsPlan | undefined, crew: { id: string; name: string }): (PlanAccount & { crew: { id: string; name: string } }) | undefined {
  const listed = plan?.accounts ?? []
  const account = listed.find((a) => a.crew?.id === crew.id) ?? (listed.length === 1 && listed[0].role === 'crew' && !listed[0].crew ? listed[0] : undefined)
  return plan?.can_create && account && !account.exists ? { ...account, role: 'crew', crew: { id: crew.id, name: crew.name } } : undefined
}

export interface CreateRun {
  busy: boolean
  /** The rows this run touched, by `accountKey`. */
  states: Record<string, 'creating' | 'done' | 'failed'>
  /** The account the run stopped at, and why. */
  failed: { key: string; error: unknown } | null
  /** Set when the code host gave the accounts a shorter life than planned. */
  shorter: string | null
  /** Create *accounts* one after another; stops at the first that fails. */
  start: (accounts: PlanAccount[], plannedExpiry?: string) => Promise<void>
}

/** One run at a time per line; *onDone* reads the state again after it. */
export function useCreateRun(binding: string | null | undefined, onDone: () => unknown): CreateRun {
  const [states, setStates] = useState<CreateRun['states']>({})
  const [failed, setFailed] = useState<CreateRun['failed']>(null)
  const [shorter, setShorter] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const running = useRef(false)
  const start = useCallback(async (accounts: PlanAccount[], plannedExpiry?: string) => {
    if (!binding || running.current || !accounts.length) return
    running.current = true
    setBusy(true)
    setFailed(null)
    setShorter(null)
    setStates({})
    try {
      for (const a of accounts) {
        const key = accountKey(a)
        setStates((s) => ({ ...s, [key]: 'creating' }))
        try {
          // In the same queue as the paste fields' writes: the gateway assigns the new
          // account, and a paste writes back the whole repository entry it read before.
          const made = await serial(() => accountsApi.create(binding, a.crew ? { crew: a.crew.id } : { role: a.role }))
          setStates((s) => ({ ...s, [key]: 'done' }))
          // Dates compared as days, whatever time of day the answer adds.
          if (made.expires_at && plannedExpiry && made.expires_at.slice(0, 10) < plannedExpiry.slice(0, 10)) setShorter(made.expires_at)
        } catch (error) {
          setStates((s) => ({ ...s, [key]: 'failed' }))
          setFailed({ key, error })
          break
        }
      }
      // The plan and the state are read again before the rows stop saying what the run did.
      await onDone()
    } finally {
      running.current = false
      setBusy(false)
    }
  }, [binding, onDone])
  return { busy, states, failed, shorter, start }
}

/** What a row shows. While a run is on, what the run did; after it, only what the
 * plan says exists, and the account the run stopped at. */
export function rowState(run: CreateRun, a: PlanAccount): CreateRowState {
  const s = run.states[accountKey(a)]
  if (run.busy) return s === 'creating' ? 'creating' : a.exists || s === 'done' ? 'done' : 'next'
  return a.exists ? 'done' : s === 'failed' ? 'failed' : 'todo'
}

/** One row per account: its state, who it is for, its name on the code host, its role and scopes. */
export function AccountRows({ rows }: { rows: { account: PlanAccount; label: string; state: CreateRowState }[] }) {
  return (
    <div className="rounded-md border border-border bg-bg-elevated px-3 max-w-2xl" data-testid="ee-create-rows">
      {rows.map(({ account, label, state }, i) => {
        const { Icon, tone } = ROW_ICON[state]
        return (
          <div key={accountKey(account)} className={`flex flex-wrap items-center gap-2 py-1.5 text-[13px] ${i ? 'border-t border-border' : ''}`}
            data-testid={`ee-create-row-${accountKey(account)}`} data-state={state}>
            <Icon size={14} className={`shrink-0 ${tone}`} aria-hidden="true" />
            <span className="w-24 flex-shrink-0 font-medium text-text-strong">{label}</span>
            <span className="font-mono text-[12px] text-text">{account.name}</span>
            <span className="text-[12px] text-muted">{accountLevel(account.access, account.scopes)}</span>
            <span className="flex-1" />
            <span className={`text-[12px] ${state === 'failed' ? 'text-danger' : 'text-muted'}`}>{CREATE_ROW_WORD[state]}</span>
          </div>
        )
      })}
    </div>
  )
}

/** Why the paste fields stay, above them. */
export function CannotCreate({ reason, context }: { reason: string | undefined; context: CannotCreateContext }) {
  const copy = cannotCreateCopy(reason, context)
  if (!copy) return null
  return (
    <div className="rounded-md border border-border bg-bg-elevated p-3 text-[13px] max-w-2xl" data-testid="ee-create-cannot" data-reason={reason ?? 'unknown'}>
      <div className="text-text-strong font-medium">{copy.title}</div>
      <div className="text-text">{copy.fix}</div>
    </div>
  )
}

/** One account that was not created: what happened, what is left on the code host, and the raw answer behind "Details". */
export function CreateFailure({ error, account, project }: { error: unknown; account: PlanAccount; project: string }) {
  const api = error instanceof SetupApiError ? error : null
  const code = api?.code ?? ''
  const message = error instanceof Error ? error.message : ''
  const copy = createFailureCopy(code, ownerOf(account), { project, reason: api?.extra.reason, revoked: api?.extra.revoked, made: api?.extra.made, status: api?.status, detail: api?.extra.detail, name: account.name })
  // The code host's own sentence, in the open: without it a refusal with no name of its own says nothing a person can act on.
  // Only a refused create carries it: `detail` of any other answer is not presented as the code host's words.
  const forgeSaid = code === 'account_create_refused' ? forgeSaidCopy(api?.extra.detail) : ''
  // The gateway's reason. Never a secret: the routes do not echo one.
  const said = message !== code ? message : ''
  const raw = said && code ? `${said} (${code})` : said || code
  return (
    <div role="alert" className="flex items-start gap-2 rounded-md border border-danger bg-danger-subtle px-3 py-2.5 text-[13px] max-w-2xl" data-testid="ee-create-failure" data-code={code}>
      <CircleAlert size={15} className="mt-[2px] shrink-0 text-danger" aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <div className="text-text-strong font-medium">{copy.title}</div>
        <div className="text-text">{copy.fix}</div>
        {forgeSaid ? <div className="mt-1 text-text break-words" data-testid="ee-create-forge-said">{forgeSaid}</div> : null}
        {raw ? (
          <details className="mt-1 text-[12px] text-muted">
            <summary className="cursor-pointer select-none underline">Details</summary>
            <div className="font-mono break-words">{raw}</div>
          </details>
        ) : null}
      </div>
    </div>
  )
}

/** Not a failure: the accounts live shorter than asked for. */
export function ShorterExpiry({ expiresAt, count }: { expiresAt: string; count: number }) {
  const d = new Date(/^\d{4}-\d\d-\d\d$/.test(expiresAt) ? `${expiresAt}T00:00:00` : expiresAt)
  const days = Math.max(1, Math.round((d.getTime() - Date.now()) / 86_400_000))
  if (Number.isNaN(days)) return null
  return <div className="text-[12px] text-muted max-w-2xl" data-testid="ee-create-shorter">{shorterExpiryCopy(days, count, expiresAt)}</div>
}

/**
 * EE: the Accounts page (Settings → General → Accounts).
 *
 * Every account Issue Radar signs in as, grouped by code host, problems first:
 * who it is, what it signs in as, which repositories use it, when it expires and
 * its state. "Check all" asks the code hosts again. An account that no longer
 * signs in has a box under its row with the two ways to replace it. A pasted
 * secret replaces the stored one under the same reference, in the same place.
 *
 * The last column opens the row (`AccountActions.tsx`): what the account is, and
 * Check now, Renew, Replace and Remove, each said before it runs.
 *
 * Nothing here holds a secret. A pasted token goes through `RoleAccount`
 * (`SetupPage.tsx`): typed once, sent in one request body, cleared after it.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CircleAlert, Lock, RefreshCw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Badge, Btn } from '../../../components/ui'
import { ProviderLogo } from '../components/ProviderBadge'
import { eeSetupApi } from '../api'
import { accountsApi, checkFailed, isBroken, signsInAs, useAccounts, type Account, type AccountState } from './accountsApi'
import { SetupErrorBox } from './SetupPage'
import {
  accountBrokenCopy, accountCheckLine, accountExpiresText, accountKindText, accountRoleName, accountsAllWorking, accountsCountText,
  accountUsedByNoRepository, accountUsedByNothing, ACCOUNT_STATE, ACCOUNTS_PAGE as T,
} from './setupCopy'
import { AccountPanel, canPasteInto, PasteForm, RowAction, useAccountActions, type PanelMode } from './AccountActions'
import type { Forge, ForgeKind } from './setupTypes'

const KEY = ['issue-radar-ee', 'setup'] as const

/** The badges beside the title, in this order; `working` has none of its own. */
const COUNTED: AccountState[] = ['rejected', 'expired', 'expiring', 'unused', 'unknown']
const WIDTHS = ['13%', '30%', '24%', '12%', '12%', '9%']

/** The code host's kind: from the setup when it is read, else GitHub by its id, host or an App. */
function forgeKind(a: Pick<Account, 'forge' | 'kind' | 'host'>, forges?: Record<string, Forge>): ForgeKind {
  const known = a.forge ? forges?.[a.forge] : Object.values(forges ?? {}).find((f) => f.host === a.host)
  return known?.kind ?? (a.forge === 'github' || a.kind === 'github-app' || a.host === 'github.com' ? 'github' : 'gitlab')
}

/** The repositories these accounts are used in, once each, in the order given. */
const projects = (rows: Account[]) => [...new Set(rows.flatMap((a) => a.used_by.map((u) => u.project)))]

const rank = (a: Account) => (isBroken(a) ? 0 : a.state === 'expiring' ? 1 : 2)

/** Problems first (what no longer signs in, then what expires soon), the rest in the order given. */
function problemsFirst(rows: Account[]): Account[] {
  return rows.map((a, i) => ({ a, i })).sort((x, y) => rank(x.a) - rank(y.a) || x.i - y.i).map((x) => x.a)
}

/** The same for the code hosts: one with a problem comes first, the rest stay in the order given; accounts without a code host stay last. */
function hostsInOrder(hosts: Map<string, Account[]>): [string, Account[]][] {
  const worst = (rows: Account[]) => Math.min(...rows.map(rank))
  return [...hosts.entries()].map((h, i) => ({ h, i }))
    .sort((x, y) => Number(!x.h[0]) - Number(!y.h[0]) || worst(x.h[1]) - worst(y.h[1]) || x.i - y.i).map((x) => x.h)
}

/** The rail's mark on the Accounts row: a warning icon while an account is rejected or expired. */
export function AccountsMark() {
  // The rail is also rendered without a query client (upstream's own tests of
  // SettingsSection do): no state can be read there, so no mark.
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks -- a provider is there for the row's whole life, or never
    useQueryClient()
  } catch {
    return null
  }
  return <Mark />
}

function Mark() {
  const q = useAccounts()
  if (!q.data?.accounts?.some(isBroken)) return null
  return (
    <span className={`flex-shrink-0 text-danger${q.isError ? ' opacity-50' : ''}`} title={T.mark} data-testid="ee-accounts-mark">
      <AlertTriangle size={14} aria-hidden="true" />
      <span className="sr-only">{T.mark}</span>
    </span>
  )
}

function BrokenBox({ a, kind, serves }: { a: Account; kind: ForgeKind; serves: string[] }) {
  const qc = useQueryClient()
  const app = a.kind === 'github-app'
  const [paste, setPaste] = useState(false)
  const use = a.used_by[0]
  // What the server may create again: a role's or a crew's account; not the person's own token, not a fallback.
  const who = a.role === 'crew' ? (a.crew ? { crew: a.crew.id } : null) : a.role === 'operator' || a.role === 'fallback' || a.role === 'unknown' ? null : { role: a.role }
  const name = accountRoleName(a.role, a.crew)
  // Whether a new one can be made: only asked for an account the app could have made.
  const plan = useQuery({
    queryKey: [...KEY, 'accounts-plan', use?.binding ?? '', a.crew?.id ?? ''],
    queryFn: () => accountsApi.plan(use.binding, a.role === 'crew' ? a.crew?.id : undefined),
    enabled: kind === 'gitlab' && !!use && !!who, retry: false, refetchOnWindowFocus: false, staleTime: 60_000,
  })
  const create = useMutation({
    mutationFn: () => accountsApi.createAgain(use.binding, who!),
    onSettled: () => qc.invalidateQueries({ queryKey: KEY }),
  })
  // The stored references, for the form's own guard against overwriting another one's secret.
  const creds = useQuery({ queryKey: [...KEY, 'credentials'], queryFn: () => eeSetupApi.credentials(), enabled: paste })
  // The form stores a secret as a file or in the vault, and an App's key under `<ref>-key`: an account kept any other way is replaced on the setup page.
  const canPaste = canPasteInto(a, creds.data?.credentials)
  const copy = accountBrokenCopy({ ...a, projects: serves }, kind)
  return (
    <div role="group" aria-label={`${name}: ${T.brokenLabel}`} className="rounded-md border border-danger bg-danger-subtle px-3 py-2.5 text-[13px]" data-testid={`ee-account-broken-${a.ref}`}>
      <div className="flex flex-wrap items-start gap-2">
        <CircleAlert size={15} className="mt-[2px] shrink-0 text-danger" aria-hidden="true" />
        <div className="flex-1 min-w-0">
          <div className="text-text-strong font-medium break-words">{copy.title}</div>
          <div className="text-text break-words">{copy.fix}</div>
          {a.last_check?.code ? (
            <details className="mt-1 text-[12px] text-muted">
              <summary className="cursor-pointer select-none underline" aria-label={`${T.details}: ${name}`}>{T.details}</summary>
              <div className="font-mono break-words">{accountCheckLine(a.ref, a.host ?? '', a.last_check.code)}</div>
            </details>
          ) : null}
        </div>
        <div className="flex-shrink-0 flex items-center gap-2">
          {canPaste ? (
            <button
              type="button" onClick={() => setPaste((p) => !p)} aria-expanded={paste} data-testid={`ee-account-paste-toggle-${a.ref}`}
              aria-label={`${paste ? T.pasteClose : app ? T.pasteApp : T.paste}: ${name}`}
              className="text-[13px] text-accent underline cursor-pointer inline-flex items-center gap-1 bg-transparent"
            >{paste ? T.pasteClose : app ? T.pasteApp : T.paste}</button>
          ) : null}
          {plan.data?.can_create ? (
            // Disabled once it worked too: the row leaves this state with the next read of the list.
            <Btn primary onClick={() => create.mutate()} disabled={create.isPending || create.isSuccess} aria-label={`${T.createNew}: ${name}`} data-testid={`ee-account-create-${a.ref}`}>
              {create.isPending ? T.creating : T.createNew}
            </Btn>
          ) : null}
        </div>
      </div>
      {create.error ? <div className="mt-2"><SetupErrorBox error={create.error} host={a.host ?? undefined} /></div> : null}
      {paste && creds.error ? <div className="mt-2"><SetupErrorBox error={creds.error} host={a.host ?? undefined} /></div> : null}
      {paste && canPaste && creds.data ? <PasteForm a={a} kind={kind} project={use?.project ?? ''} credentials={creds.data.credentials} /> : null}
    </div>
  )
}

/** *serves*: the repositories the account works in; for a fallback account, those of its code host. */
function Row({ a, kind, serves, onRemoved }: { a: Account; kind: ForgeKind; serves: string[]; onRemoved: (text: string) => void }) {
  const [open, setOpen] = useState<PanelMode | null>(null)
  const act = useAccountActions(a, onRemoved)
  // Focus goes back to the row's own control when what it opened closes.
  const link = useRef<HTMLButtonElement>(null)
  const wasOpen = useRef(false)
  useEffect(() => {
    if (wasOpen.current && !open) link.current?.focus()
    wasOpen.current = !!open
  }, [open])
  const tone = a.state === 'expiring' ? 'text-warn-text font-medium' : a.state === 'expired' ? 'text-danger-text font-medium' : a.renews || !a.expires_at ? 'text-muted' : ''
  return (
    <>
      <tr className="border-t border-border align-top" data-testid={`ee-account-${a.ref}`} data-state={a.state}>
        <th scope="row" className="py-2 pr-3 font-medium text-text-strong break-words">{accountRoleName(a.role, a.crew)}</th>
        <td className="py-2 pr-3">
          {/* An access token's bot has a generated login; its name is the token's name. */}
          {signsInAs(a)
            ? <div className="font-mono text-[12px] text-text break-words" title={a.login && signsInAs(a) !== a.login ? a.login : undefined}>{signsInAs(a)}</div>
            : <div className="text-[12px] text-muted">{T.notSignedIn}</div>}
          <div className="text-[12px] text-muted">
            {/* Never checked: the line above says so already. */}
            {signsInAs(a) || a.kind !== 'unknown' ? accountKindText(a.kind, a.scoped_to) : null}
            {a.storage === 'vault' ? (
              <>{' '}<span className="inline-flex items-center gap-1 text-muted" title={T.vaultTitle}><Lock size={11} aria-hidden="true" />{T.vault}</span></>
            ) : null}
          </div>
        </td>
        <td className="py-2 pr-3 text-[12px] text-text break-words">
          {a.state !== 'unused' ? serves.map((p) => <div key={p}>{p}</div>) : null}
          {a.state === 'unused' ? <span className="text-muted">{accountUsedByNothing(a.role, a.crew)}</span>
            : !serves.length ? <span className="text-muted">{accountUsedByNoRepository(a.role)}</span>
              : a.role === 'fallback' ? <div className="text-muted">{T.fallbackServes}</div> : null}
        </td>
        <td className={`py-2 pr-3 whitespace-nowrap ${tone}`}>{accountExpiresText(a)}</td>
        <td className="py-2 pr-3">
          <Badge variant={checkFailed(a) ? 'warn' : ACCOUNT_STATE[a.state]?.badge ?? 'muted'} title={checkFailed(a) ? a.last_check?.code : undefined}>{checkFailed(a) ? T.checkFailed : ACCOUNT_STATE[a.state]?.word ?? a.state}</Badge>
        </td>
        <td className="py-2 text-right whitespace-nowrap">
          <RowAction a={a} open={open} act={act} onOpen={setOpen} linkRef={link} />
        </td>
      </tr>
      {isBroken(a) ? <tr><td colSpan={6} className="pb-3"><BrokenBox a={a} kind={kind} serves={serves} /></td></tr> : null}
      {open ? <tr><td colSpan={6} className="pb-3"><AccountPanel a={a} kind={kind} serves={serves} act={act} mode={open} onMode={setOpen} /></td></tr> : null}
    </>
  )
}

export default function AccountsPage() {
  const qc = useQueryClient()
  const list = useAccounts()
  // The check stores its result; the list is read again rather than taken from the answer.
  const check = useMutation({ mutationFn: () => accountsApi.check(), onSettled: () => qc.invalidateQueries({ queryKey: KEY }) })
  const rows = list.data?.accounts ?? []
  // What the last remove did: its row is gone, so it is said here.
  const [removed, setRemoved] = useState('')
  // Which code host is a GitLab and which a GitHub.
  const forges = useQuery({ queryKey: [...KEY, 'forges'], queryFn: () => eeSetupApi.forges() }).data?.forges

  const hosts = new Map<string, Account[]>()
  // An account with no code host (never assigned, never checked) comes after the code hosts.
  for (const a of [...rows.filter((r) => r.host), ...rows.filter((r) => !r.host)]) {
    // By host: an account nothing names can have a host without a forge id.
    const key = a.host ?? ''
    hosts.set(key, [...(hosts.get(key) ?? []), a])
  }
  const count = (s: AccountState) => rows.filter((a) => a.state === s && !checkFailed(a)).length
  const counted = COUNTED.filter((s) => count(s) > 0)
  const failed = rows.filter(checkFailed).length

  return (
    <div className="w-full max-w-6xl px-4 py-8 md:px-8" data-testid="ee-accounts">
      <div className="flex items-center gap-3 mb-1 flex-wrap">
        <h1 className="text-[22px] font-semibold">{T.title}</h1>
        {counted.map((s) => <Badge key={s} variant={ACCOUNT_STATE[s].badge} data-testid={`ee-accounts-count-${s}`}>{count(s)} {ACCOUNT_STATE[s].word}</Badge>)}
        {failed ? <Badge variant="warn" data-testid="ee-accounts-count-check-failed">{failed} {T.checkFailed}</Badge> : null}
        {rows.length && count('working') === rows.length ? <Badge variant="ok" data-testid="ee-accounts-count-working">{accountsAllWorking(rows.length)}</Badge> : null}
        <span className="ml-auto">
          <Btn onClick={() => check.mutate()} disabled={check.isPending || !list.data} data-testid="ee-accounts-check">
            <RefreshCw size={13} className={check.isPending ? 'animate-spin' : ''} aria-hidden="true" />{check.isPending ? T.checking : T.checkAll}
          </Btn>
        </span>
      </div>
      <p className="text-[13px] text-muted mb-4">{T.intro}</p>
      {check.error ? <div className="mb-4"><SetupErrorBox error={check.error} /></div> : null}
      {/* Mounted before it has words, so that they are announced when they come. */}
      <p role="status" className={removed ? 'text-[13px] text-text mb-4' : ''} data-testid="ee-accounts-removed">{removed || null}</p>
      {list.isError && list.data ? (
        <p className="text-[13px] text-warn mb-4" role="status" data-testid="ee-accounts-stale">
          {T.stale}{' '}
          <button type="button" className="text-[13px] text-accent underline cursor-pointer bg-transparent disabled:opacity-60" onClick={() => void list.refetch()} disabled={list.isFetching}>{T.tryAgain}</button>
        </p>
      ) : null}
      {list.isError && !list.data ? (
        <section className="rounded-xl border border-border bg-bg-elevated p-5 shadow-sm" data-testid="ee-accounts-error">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-[15px] font-semibold text-text-strong">{T.loadFailed}</h2>
            <span className="ml-auto"><Btn onClick={() => void list.refetch()} disabled={list.isFetching}><RefreshCw size={13} aria-hidden="true" />{T.tryAgain}</Btn></span>
          </div>
          <p className="text-[13px] text-muted">{T.loadFailedText}</p>
        </section>
      ) : null}
      {list.data && !rows.length ? <p className="text-[13px] text-muted" data-testid="ee-accounts-empty">{T.empty}</p> : null}
      {hostsInOrder(hosts).map(([key, accounts]) => {
        const kind = forgeKind(accounts[0], forges)
        const heading = `ee-accounts-heading-${key.replace(/[^a-z0-9-]/gi, '-')}`
        return (
        <section key={key} className="rounded-xl border border-border bg-bg-elevated p-5 shadow-sm mb-6" data-testid={`ee-accounts-host-${accounts[0].host ?? 'none'}`}>
          <div className="flex items-center gap-2 mb-2">
            {key ? <ProviderLogo repoRef={{ provider: kind }} size={16} /> : null}
            <h2 id={heading} className="text-[15px] font-semibold text-text-strong">{accounts[0].host ?? T.noHost}</h2>
            <span className="text-[12px] text-muted">{accountsCountText(accounts.length)}{key ? '' : `. ${T.noHostText}`}</span>
          </div>
          <div className="overflow-x-auto">
            <table aria-labelledby={heading} className="w-full table-fixed text-left text-[13px]" style={{ minWidth: 640 }}>
              <colgroup>{WIDTHS.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
              <thead className="text-[12px] text-muted">
                <tr>
                  {Object.values(T.columns).map((c) => <th key={c} scope="col" className="py-1 pr-3 font-normal">{c}</th>)}
                  <td className="py-1" />
                </tr>
              </thead>
              <tbody>{problemsFirst(accounts).map((a) => <Row key={a.ref} a={a} kind={kind} serves={a.role === 'fallback' ? projects(accounts) : projects([a])} onRemoved={setRemoved} />)}</tbody>
            </table>
          </div>
        </section>
        )
      })}
    </div>
  )
}

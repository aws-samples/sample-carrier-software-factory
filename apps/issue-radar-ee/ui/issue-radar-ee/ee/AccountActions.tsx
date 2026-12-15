/**
 * EE: the actions of one account on the Accounts page (accounts mockup, views D2
 * to D4): the row's last column, the opened row with what the account is, and
 * Check now, Renew, Replace and Remove.
 *
 * - Renew runs only on the person's click in the opened row, under the line that
 *   says what it does, and only for an account the app made.
 * - Remove says what stops, in which repositories, and what happens on the code
 *   host BEFORE its red button; the gateway's preview is where that comes from,
 *   and what the remove answered is said afterwards.
 * - Nothing here holds a secret: a pasted token goes through `RoleAccount`, and
 *   no answer of these routes carries one.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CircleAlert, RefreshCw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Btn } from '../../../components/ui'
import { eeSetupApi, SetupApiError } from '../api'
import { accountsApi, canRenew, isBroken, signsInAs, type Account, type RemovedAccount, type RemovePreview } from './accountsApi'
import { whenText } from './RepoSetupBlock'
import { RoleAccount, SetupErrorBox } from './SetupPage'
import {
  ACCOUNT_ACTIONS as A, accountHint, accountNewLabel, accountRoleName, ACCOUNTS_PAGE as T, previewFailureCopy, removedCopy, removeFailureCopy,
  removeForgeCopy, removeStopsCopy, removeStopsOnHostCopy, renewedCopy, renewFailureCopy, type RemoveEffect,
} from './setupCopy'
import type { Credential, ForgeKind } from './setupTypes'

const KEY = ['issue-radar-ee', 'setup'] as const
export type PanelMode = 'manage' | 'remove'
export const panelId = (ref: string) => `ee-account-panel-${ref}`

/** The fields that replace an account's secret under the same reference: a token, or an App's IDs and key. */
export function PasteForm({ a, kind, project, credentials, onDone }: { a: Account; kind: ForgeKind; project: string; credentials: Credential[]; onDone?: () => void }) {
  const app = a.kind === 'github-app'
  return (
    <div className="mt-2 rounded-md border border-border bg-bg p-3">
      <RoleAccount
        forgeId={a.forge ?? ''} forge={{ kind, host: a.host ?? '', roles: {}, fallback: '' }}
        // A fallback account is a plain token, as the person's own is.
        role={a.role === 'fallback' || a.role === 'unknown' ? 'operator' : a.role}
        label={accountNewLabel(a.role, a.crew, app)} defaultRef={a.ref} current={a.ref}
        // The new secret replaces the account's own, for every repository that uses
        // it, so its own users are not "another role" to the form's guard. Every
        // other reference keeps its users: none of them can be overwritten from here.
        credentials={credentials.map((c) => (c.ref === a.ref ? { ...c, used_by: [] } : c))}
        slot={`credential ${a.ref}: private_key`} testId={`ee-account-paste-${a.ref}`}
        // Stored where it is stored today: the vault stays the vault.
        vault={a.storage === 'vault'}
        // Nothing to assign again: the reference stays. The account is checked instead;
        // a check that fails is not a failed save, the list says what the account is now.
        onAssign={() => { onDone?.(); return accountsApi.check(a.ref).catch(() => undefined) }}
        compact={{ hint: a.role === 'fallback' || a.role === 'unknown' ? T.fallbackHint : accountHint(kind, a.role, project), button: app ? T.replaceApp : T.replaceToken }}
      />
    </div>
  )
}

/** Whether the fields can replace this account: one kept as a file or in the vault, and an App's key under `<ref>-key`. */
export function canPasteInto(a: Account, credentials?: Credential[]): boolean {
  const own = credentials?.find((c) => c.ref === a.ref)
  return (a.storage === 'file' || a.storage === 'vault') && !(own?.private_key && own.private_key !== `${a.ref}-key`)
}

/**
 * Check now, Renew and Remove of one row. They live with the row, not with its
 * opened panel, so closing the panel loses no answer; *onRemoved* gets the
 * sentence about a remove that worked, for a place that outlives the row.
 */
export function useAccountActions(a: Account, onRemoved?: (text: string) => void) {
  const qc = useQueryClient()
  // Each stores its result on the gateway; the list is read again rather than taken from the answer.
  const onSettled = () => qc.invalidateQueries({ queryKey: KEY })
  const check = useMutation({ mutationFn: () => accountsApi.check(a.ref), onSettled })
  const renew = useMutation({ mutationFn: () => accountsApi.renew(a.ref), onSettled })
  const remove = useMutation({
    // *mergingOff*: the repositories the preview named as losing their merger, said again once it is done.
    mutationFn: async (mergingOff: string[]) => ({ ...(await accountsApi.remove(a.ref)), merging_off: mergingOff }), onSettled,
    onSuccess: (r) => onRemoved?.(removedText(r, a)),
  })
  const busy = check.isPending || renew.isPending || remove.isPending
  return {
    check, renew, remove, busy,
    // A new action takes the last one's answer off the screen: it may no longer be true.
    runCheck: () => { renew.reset(); check.mutate() },
    runRenew: () => { check.reset(); renew.mutate() },
    forget: () => { check.reset(); renew.reset() },
  }
}
type Actions = ReturnType<typeof useAccountActions>

const removedText = (r: RemovedAccount, a: Account) => removedCopy(r, { name: a.name ?? signsInAs(a) ?? a.ref, kind: a.kind, host: a.host })

const LINK = 'text-[13px] text-accent underline cursor-pointer bg-transparent disabled:opacity-60 disabled:cursor-default'

/**
 * The row's last column: "Manage" on every row ("Close" while it is open), and before it a shortcut:
 * "Renew…" on an account that expires soon, "Remove" on one nothing uses. Both shortcuts only open the row.
 */
export function RowAction({ a, open, act, onOpen, linkRef }: {
  a: Account; open: PanelMode | null; act: Actions; onOpen: (mode: PanelMode | null) => void; linkRef?: React.Ref<HTMLButtonElement>
}) {
  const name = accountRoleName(a.role, a.crew)
  if (!a.actions.length && !open) return null
  const shortcut = open ? null
    : a.state === 'expiring' && canRenew(a) ? { mode: 'manage' as const, word: A.renewOpen, id: 'renew' }
      : a.state === 'unused' && a.actions.includes('remove') ? { mode: 'remove' as const, word: A.remove, id: 'remove' } : null
  return (
    <span className="inline-flex flex-col items-end gap-1">
      {shortcut ? (
        <Btn onClick={() => onOpen(shortcut.mode)} disabled={act.busy} aria-label={`${shortcut.word}: ${name}`} aria-expanded={false} aria-controls={panelId(a.ref)} data-testid={`ee-account-${shortcut.id}-${a.ref}`}>
          {shortcut.word}
        </Btn>
      ) : null}
      {/* Not closed while something runs: its answer is shown in the opened row. */}
      <button
        ref={linkRef} type="button" className={LINK} onClick={() => onOpen(open ? null : 'manage')} disabled={!!open && act.busy}
        aria-expanded={!!open} aria-controls={panelId(a.ref)} aria-label={`${open ? A.close : A.manage}: ${name}`} data-testid={`ee-account-manage-${a.ref}`}
      >
        {open ? A.close : A.manage}
      </button>
    </span>
  )
}

const errorOf = (e: unknown) => {
  const api = e instanceof SetupApiError ? e : null
  return { code: api?.code ?? '', message: e instanceof Error && e.message !== api?.code ? e.message : '', extra: api?.extra }
}

function Failure({ copy, error, testId, children }: { copy: { title: string; fix: string }; error: unknown; testId: string; children?: React.ReactNode }) {
  const { code, message, extra } = errorOf(error)
  // The gateway's own words, never a secret: the routes do not echo one. Not twice where the sentence above carries them.
  const said = extra?.detail || (message && !copy.fix.includes(message) ? message : '')
  const raw = [said, code ? `(${code})` : ''].filter(Boolean).join(' ')
  return (
    <div role="alert" className="mt-2 flex items-start gap-2 rounded-md border border-danger bg-danger-subtle px-3 py-2.5 text-[13px]" data-testid={testId} data-code={code}>
      <CircleAlert size={15} className="mt-[2px] shrink-0 text-danger" aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <div className="text-text-strong font-medium">{copy.title}</div>
        <div className="text-text break-words">{copy.fix}</div>
        {raw ? (
          <details className="mt-1 text-[12px] text-muted">
            <summary className="cursor-pointer select-none underline">{T.details}</summary>
            <div className="font-mono break-words">{raw}</div>
          </details>
        ) : null}
      </div>
      {children}
    </div>
  )
}

/** Focus goes to what just opened, so the keyboard and a screen reader are where the page changed. */
function useFocusOnOpen<E extends HTMLElement>() {
  const ref = useRef<E>(null)
  useEffect(() => { ref.current?.focus() }, [])
  return ref
}

/** The opened row: what the account is and its actions, or what removing it stops. */
export function AccountPanel({ a, kind, serves, act, mode, onMode }: {
  a: Account; kind: ForgeKind; serves: string[]; act: Actions; mode: PanelMode; onMode: (mode: PanelMode | null) => void
}) {
  return (
    <div id={panelId(a.ref)}>
      {mode === 'remove'
        ? <RemoveBox a={a} act={act} onCancel={() => onMode(a.state === 'unused' ? null : 'manage')} />
        : <Manage a={a} kind={kind} serves={serves} act={act} onRemove={() => onMode('remove')} />}
    </div>
  )
}

function Manage({ a, kind, serves, act, onRemove }: { a: Account; kind: ForgeKind; serves: string[]; act: Actions; onRemove: () => void }) {
  const [replacing, setReplacing] = useState(false)
  const box = useFocusOnOpen<HTMLDivElement>()
  const name = accountRoleName(a.role, a.crew)
  const app = a.kind === 'github-app'
  const broken = isBroken(a)
  // The stored references, for the form's own guard against overwriting another one's secret.
  const creds = useQuery({ queryKey: [...KEY, 'credentials'], queryFn: () => eeSetupApi.credentials(), enabled: replacing })
  const can = {
    // A broken account is replaced in its own box above: one set of fields for one secret, and nothing to renew with a token the code host refuses.
    renew: canRenew(a) && !broken,
    replace: a.actions.includes('replace') && !broken && canPasteInto(a),
    remove: a.actions.includes('remove'),
  }
  // Known only with the stored references: an App's key under another name cannot be replaced here.
  const elsewhere = replacing && !!creds.data && !canPasteInto(a, creds.data.credentials)
  return (
    <div ref={box} tabIndex={-1} className="rounded-md border border-border bg-bg p-3 text-[13px]" role="group" aria-label={`${A.manage}: ${name}`} data-testid={`ee-account-panel-${a.ref}`}>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 text-[12px] text-text">
        <div>{A.role(a, kind)}</div>
        <div>{A.created(a)}</div>
        <div>{A.stored(a)}</div>
        <div>{A.lastCheck(a, a.last_check ? whenText(a.last_check.at) : '')}</div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {a.actions.includes('check') ? (
          <Btn onClick={act.runCheck} disabled={act.busy} data-testid={`ee-account-check-${a.ref}`}>
            <RefreshCw size={13} className={act.check.isPending ? 'animate-spin' : ''} aria-hidden="true" />{act.check.isPending ? A.checking : A.checkNow}
          </Btn>
        ) : null}
        {can.renew ? <Btn onClick={act.runRenew} disabled={act.busy} data-testid={`ee-account-panel-renew-${a.ref}`}>{act.renew.isPending ? A.renewing : A.renew}</Btn> : null}
        {can.replace ? <Btn onClick={() => setReplacing((r) => !r)} disabled={act.busy} aria-expanded={replacing} data-testid={`ee-account-replace-${a.ref}`}>{replacing ? A.replaceClose : A.replace}</Btn> : null}
        <span className="flex-1" />
        {can.remove ? <Btn onClick={onRemove} disabled={act.busy} data-testid={`ee-account-panel-remove-${a.ref}`}>{A.remove}</Btn> : null}
      </div>
      <p className="mt-2 text-[12px] text-muted">
        {can.renew ? <><b className="font-medium text-text">{A.renew}:</b> {A.explainRenew} </> : <>{A.noRenew(a, { replace: can.replace, broken })} </>}
        {can.replace ? <><b className="font-medium text-text">{A.replace}:</b> {A.explainReplace(app)} </> : null}
        {can.remove ? <><b className="font-medium text-text">{A.remove}:</b> {A.explainRemove(a)}</> : null}
      </p>
      {act.check.error ? <div className="mt-2"><SetupErrorBox error={act.check.error} host={a.host ?? undefined} /></div> : null}
      {/* Mounted before it has words, so that they are announced when they come. */}
      <div role="status" className={act.renew.isSuccess ? 'mt-2 text-[13px] text-text' : ''} data-testid={`ee-account-renewed-${a.ref}`}>
        {act.renew.isSuccess ? renewedCopy(act.renew.data, a.host, a.name ?? signsInAs(a) ?? a.ref) : null}
      </div>
      {act.renew.error ? <Failure copy={renewFailureCopy(errorOf(act.renew.error), a.host)} error={act.renew.error} testId={`ee-account-renew-failed-${a.ref}`} /> : null}
      {replacing && creds.error ? <div className="mt-2"><SetupErrorBox error={creds.error} host={a.host ?? undefined} /></div> : null}
      {elsewhere ? <p className="mt-2 text-[12px] text-text" role="status" data-testid={`ee-account-replace-elsewhere-${a.ref}`}>{A.replaceElsewhere}</p> : null}
      {replacing && can.replace && creds.data && !elsewhere
        ? <PasteForm a={a} kind={kind} project={a.used_by[0]?.project ?? serves[0] ?? ''} credentials={creds.data.credentials} onDone={act.forget} /> : null}
    </div>
  )
}

/** One sentence per thing that stops or changes hands, repositories with the same one together. */
function stopsText(p: RemovePreview, a: Account): string {
  const kinds = [...new Set(p.stops.map((s) => `${s.effect}\n${s.then ?? ''}`))]
  if (!kinds.length) return removeStopsCopy(null, [])
  return kinds.map((k) => {
    const [effect, then] = k.split('\n')
    const same = p.stops.filter((s) => s.effect === effect && (s.then ?? '') === then)
    const projects = [...new Set(same.map((s) => s.project).filter((x): x is string => !!x))]
    return [
      projects.length ? removeStopsCopy(effect as RemoveEffect, projects, a.crew?.name, then || undefined) : '',
      // A use on the code host that no repository takes.
      same.some((s) => !s.project) ? removeStopsOnHostCopy(a.host, then || undefined) : '',
    ].filter(Boolean).join(' ')
  }).join(' ')
}

function RemoveBox({ a, act, onCancel }: { a: Account; act: Actions; onCancel: () => void }) {
  const box = useFocusOnOpen<HTMLDivElement>()
  const remove = act.remove
  // Asked every time the box opens, and not again once the remove runs (the account is then gone).
  // Its key is its own: another action's fresh read of the setup does not ask again under an open box.
  const preview = useQuery({
    queryKey: ['issue-radar-ee', 'account-remove-preview', a.ref], queryFn: () => accountsApi.removePreview(a.ref),
    retry: false, gcTime: 0, enabled: !remove.isPending && !remove.isSuccess,
  })
  // Only an answer of this moment counts: a preview that then failed to read is not what the button stands on.
  const p = preview.isError ? undefined : preview.data
  const code = remove.error instanceof SetupApiError ? remove.error.code : ''
  const title = A.removeTitle(signsInAs(a) ?? a.ref)
  const projects = (p?.stops ?? []).map((s) => s.project).filter((x): x is string => !!x)
  const mergingOff = [...new Set((p?.stops ?? []).filter((s) => s.effect === 'merging' && (s.then ?? 'nothing') === 'nothing').map((s) => s.project).filter((x): x is string => !!x))]
  return (
    <div ref={box} tabIndex={-1} role="group" aria-label={title} className="rounded-md border border-danger bg-danger-subtle px-3 py-2.5 text-[13px]" data-testid={`ee-account-remove-box-${a.ref}`}>
      <div className="flex flex-wrap items-start gap-2">
        <AlertTriangle size={15} className="mt-[2px] shrink-0 text-danger" aria-hidden="true" />
        <div className="flex-1 min-w-[240px]">
          <div className="text-text-strong font-medium">{title}</div>
          {/* Mounted before the answer, so that what stops is announced when it comes. */}
          <div aria-live="polite" className="text-text break-words" data-testid={`ee-account-remove-text-${a.ref}`}>
            {remove.isSuccess ? removedText(remove.data, a)
              : preview.isLoading ? <span className="text-muted">{A.previewing}</span>
                : p?.refused ? (p.refused === 'operator_in_use' ? A.removeOperator([...new Set(projects)]) : A.removeRefused(p.refused))
                  : p ? `${stopsText(p, a)} ${removeForgeCopy(p.on_forge, a)} ${A.cannotUndo}` : null}
          </div>
        </div>
        <div className="flex-shrink-0 flex items-center gap-2">
          <Btn onClick={onCancel} disabled={remove.isPending}>{remove.isSuccess ? A.close : A.cancel}</Btn>
          {/* No red button until the gateway has said what stops, and none for an account it refuses to remove. */}
          {p && !p.refused && !remove.isSuccess && code !== 'operator_in_use' ? (
            <button
              type="button" onClick={() => remove.mutate(mergingOff)} disabled={act.busy} data-testid={`ee-account-remove-confirm-${a.ref}`}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all bg-danger text-danger-fg border-danger whitespace-nowrap disabled:opacity-60"
            >{remove.isPending ? A.removing : code === 'account_not_removed' ? A.removeAgain : p.on_forge === 'revoke' ? A.revokeAndRemove : A.remove}</button>
          ) : null}
        </div>
      </div>
      {preview.error && !remove.isSuccess ? (
        <Failure copy={previewFailureCopy(errorOf(preview.error))} error={preview.error} testId={`ee-account-preview-failed-${a.ref}`}>
          <Btn onClick={() => void preview.refetch()} disabled={preview.isFetching}>{A.tryAgain}</Btn>
        </Failure>
      ) : null}
      {remove.error ? <Failure copy={removeFailureCopy(errorOf(remove.error), a.host)} error={remove.error} testId={`ee-account-remove-failed-${a.ref}`} /> : null}
    </div>
  )
}

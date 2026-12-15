/**
 * EE (#496, #517): "Merging and triage", one block per repository on its settings page.
 * Who merges and who triages this repository on this gateway, and the app's own account
 * here: three rows, Merger, Triager and App account (automation), each with its account
 * and its token; the first two with this repository's own switch.
 *
 * - The token field is masked. The eye reads the token (`POST .../token/read`, the
 *   owner's route, one audit line per read) and shows it until it is hidden again;
 *   "Copy" reads it and puts it on the clipboard without showing it. Neither keeps
 *   it anywhere but the field's own state while it is shown.
 * - A row with no account on this gateway (#568) has an empty field
 *   and "Save"; a row that has one has "Replace". Both check the token on the code
 *   host before it is stored.
 * - A GitHub App shows its id and name and "Replace key"; it has no eye and no
 *   "Copy": a person makes a new key on github.com.
 * - An account several repositories use says so, and "Replace" asks once, naming them.
 * - The switch is this repository's, on this gateway: the merger's is "Merging on/off"
 *   (`PUT /bindings/{id}/merger`), the triager's `PUT /bindings/{id}/triager`. Turning
 *   either on asks once that no other gateway does it (#517).
 * - #517: a row without an account of its own here has "Create" (on GitLab: a new account
 *   for this gateway, made with the person's token; a merger or a triager made so starts
 *   switched off); a row with a token of its own has "Rotate" (a new token for the same
 *   account, the old one revoked), which asks once first.
 * - #517: the link to the app account (`?setup=app-account`, ee/setupLink.ts) brings that
 *   row into view once.
 * - #708: "Merges here" turned on where the factory is in the repository switches nothing
 *   yet: the gateway asks for a yes (`needs_yes`), and the plan of the factory's merger opens
 *   under the row (`FactoryMerger`); its "Change it" puts that merger in place and then turns
 *   merging on. "Triages here" turned on says the triage crew it made, or why it made none.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Eye, EyeOff } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { useConfirm } from '../../../components/ConfirmDialog'
import { Btn, Input } from '../../../components/ui'
import { eeSetupApi, SetupApiError } from '../api'
import { PasteForm } from './AccountActions'
import { useAccounts } from './accountsApi'
import FactoryMerger from './FactoryMerger'
import { repoSetupApi, type RoleRow } from './repoSetupApi'
import { SetupErrorBox } from './SetupPage'
import { MERGE_TRIAGE as T } from './setupCopy'
import { copyToClipboard } from '../../../utils/clipboard'
import type { ForgeKind } from './setupTypes'

const KEY = ['issue-radar-ee', 'setup'] as const
const noop = () => undefined

export default function MergeTriageBlock({ binding, project, forgeKind, host, showAppAccount }: {
  binding: string; project: string; forgeKind: ForgeKind; host?: string
  /** Opened by the link to this repository's app account: that row is brought into view once. */
  showAppAccount?: boolean
}) {
  const q = useQuery({ queryKey: [...KEY, 'roles', binding], queryFn: () => repoSetupApi.roles(binding), retry: false })
  const box = useRef<HTMLDivElement>(null)
  const shown = useRef(false)
  useEffect(() => {
    if (!showAppAccount || shown.current || !q.data) return
    const at = box.current?.querySelector<HTMLElement>('[data-testid="ee-merge-triage-automation-row"]')
    if (!at) return
    shown.current = true
    at.scrollIntoView?.({ block: 'start' })
  }, [showAppAccount, q.data])
  // An older backend has no such route: say nothing.
  if (q.error instanceof SetupApiError && q.error.status === 404 && !q.error.code) return null
  return (
    <div ref={box} className="mt-4 rounded-lg border border-border bg-bg p-3" data-testid="ee-merge-triage">
      <div className="mb-2 text-[13px] font-semibold text-text-strong">{T.title}</div>
      {q.isLoading ? <div className="text-[13px] text-muted">Reading…</div> : null}
      <SetupErrorBox error={q.error} host={host} />
      <div className="flex flex-col gap-3">
        {(q.data?.rows ?? []).map((row) => (
          <RoleLine key={row.role} binding={binding} project={project} forgeKind={forgeKind} host={host} row={row} />
        ))}
      </div>
    </div>
  )
}

function RoleLine({ binding, project, forgeKind, host, row }: {
  binding: string; project: string; forgeKind: ForgeKind; host?: string; row: RoleRow
}) {
  const qc = useQueryClient()
  const refresh = () => qc.invalidateQueries({ queryKey: KEY })
  const [shown, setShown] = useState<string | null>(null)
  const [paste, setPaste] = useState('')
  const [pasting, setPasting] = useState(!row.held && row.holding !== 'github-app')
  const [copied, setCopied] = useState<'yes' | 'no' | null>(null)
  const id = (s: string) => `ee-merge-triage-${row.role}-${s}`

  const read = useMutation({ mutationFn: () => repoSetupApi.readToken(binding, row.role) })
  const save = useMutation({
    mutationFn: (value: string) => repoSetupApi.saveToken(binding, row.role, value),
    onSuccess: () => { setPaste(''); setShown(null); setPasting(false) },
    onSettled: refresh,
  })
  // #708: what turning a switch on answered beyond on or off: a yes the factory's merger waits for, the triage crew made.
  const [askYes, setAskYes] = useState(false)
  const [crewNote, setCrewNote] = useState<string | null>(null)
  const [crewMade, setCrewMade] = useState(false)
  const toggle = useMutation({
    mutationFn: async (on: boolean) => {
      if (row.role === 'merger') {
        const out = await repoSetupApi.setMerger(binding, on)
        setAskYes(on && out.needs_yes === 'factory_merger')
        return
      }
      const out = await repoSetupApi.setTriager(binding, on)
      const made = on ? out.triage_crew : undefined
      setCrewMade(!!made?.made)
      setCrewNote(!made || made.note === 'triager_exists' || made.note === 'factory_not_installed' ? null
        : made.made ? T.triageCrewMade(made.made) : T.triageCrewNotMade(made.note))
    },
    onSettled: refresh,
  })
  const create = useMutation({
    mutationFn: () => repoSetupApi.createRole(binding, row.role),
    onSuccess: () => { setPaste(''); setPasting(false) },
    onSettled: refresh,
  })
  const rotate = useMutation({ mutationFn: () => repoSetupApi.rotateRole(binding, row.role), onSettled: refresh })
  // #517: the two questions are the host's own dialog, which names what the yes does.
  const { confirm, confirmDialog } = useConfirm()
  const turn = async (on: boolean) => {
    // Only one gateway may merge (triage) a repository: asked once, when it is turned on.
    if (on && row.role !== 'automation' && !(await confirm({
      title: T.switchOnTitle(row.role), body: T.switchOnAsk(row.role, project), confirmLabel: T.switchOnConfirm(row.role), danger: false,
    }))) return
    toggle.mutate(on)
  }
  const doRotate = async () => {
    if (!(await confirm({ title: T.rotateTitle(row.role), body: T.rotateAsk, confirmLabel: T.rotate }))) return
    setShown(null)
    rotate.mutate()
  }

  // The answer is not kept in the mutation's state either: it is reset once used.
  const eye = async () => {
    if (shown !== null) { setShown(null); return }
    const { value } = await read.mutateAsync()
    read.reset()
    setShown(value)
  }
  const copy = async () => {
    const { value } = await read.mutateAsync()
    read.reset()
    // The host's copy, with its fallback where the page is not served over HTTPS; a failure is said.
    setCopied(await copyToClipboard(value) ? 'yes' : 'no')
  }
  const submit = () => {
    if (!paste.trim()) return
    // A token several repositories use is replaced for all of them: asked once, naming them.
    if (row.held && row.replaces_shared && !window.confirm(T.replaceShared(row.role, row.shared_with))) return
    save.mutate(paste)
  }

  const app = row.holding === 'github-app'
  const label = row.role === 'merger' ? T.merger : row.role === 'triager' ? T.triager : T.automation
  const account = row.account
  return (
    <div className="flex flex-col gap-1" data-testid={id('row')} data-held={row.held ? 'yes' : 'no'}>
      <div className="flex flex-wrap items-center gap-2 text-[13px] text-text">
        <span className={`${row.role === 'automation' ? '' : 'w-16 '}font-medium text-text-strong`}>{label}</span>
        {app ? (
          <span data-testid={id('app')}>{T.app(row.app?.name ?? null, row.app?.id ?? null)}</span>
        ) : account ? (
          <span data-testid={id('account')}>{T.account(account.name, account.login, account.expires_at)}</span>
        ) : (
          <span className="text-muted" data-testid={id('account')}>{T.none}</span>
        )}
        {row.role !== 'automation' && row.switch !== null ? (
          <label className="ml-auto flex items-center gap-2" data-testid={id('switch-row')}>
            <input
              // The repository's own switch: it is what a click writes. Whether the role runs here (`on`) is said below it.
              type="checkbox" checked={row.held && !!row.switch} disabled={toggle.isPending || !row.held}
              onChange={(e) => void turn(e.target.checked)} data-testid={id('switch')}
            />
            {T.switchLabel(row.role)}
          </label>
        ) : null}
      </div>
      {row.shared_with.length ? <div className="text-[12px] text-muted" data-testid={id('shared')}>{T.shared(row.shared_with)}</div> : null}
      {app ? (
        pasting ? <AppKeyForm row={row} project={project} forgeKind={forgeKind} onDone={() => { setPasting(false); void refresh() }} /> : (
          <div><Btn onClick={() => setPasting(true)} data-testid={id('replace-key')}>{T.replaceKey}</Btn></div>
        )
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          {row.readable && !pasting ? (
            <>
              <Input
                type={shown === null ? 'password' : 'text'} readOnly value={shown ?? '••••••••••••••••'} aria-label={T.tokenOf(row.role)}
                spellCheck={false} autoComplete="off" data-1p-ignore="" data-lpignore="true" data-bwignore="" className="w-72 font-mono"
                data-testid={id('token')}
              />
              <Btn onClick={() => void eye()} disabled={read.isPending} aria-label={shown === null ? T.show : T.hide} data-testid={id('eye')}>
                {shown === null ? <Eye size={13} aria-hidden="true" /> : <EyeOff size={13} aria-hidden="true" />}
              </Btn>
              <Btn onClick={() => void copy()} disabled={read.isPending} data-testid={id('copy')}><Copy size={13} aria-hidden="true" />{copied === 'yes' ? T.copied : copied === 'no' ? T.copyFailed : T.copy}</Btn>
              <Btn onClick={() => { setShown(null); setPasting(true) }} title={T.replaceHint} data-testid={id('replace')}>{T.replace}</Btn>
              {row.can_rotate ? (
                <Btn onClick={() => void doRotate()} disabled={rotate.isPending} aria-label={T.rotateFor(row.role)} title={T.rotateFor(row.role)} data-testid={id('rotate')}>{rotate.isPending ? T.rotating : T.rotate}</Btn>
              ) : null}
            </>
          ) : (
            <>
              <Input
                type="password" value={paste} onChange={(e) => setPaste(e.target.value)} placeholder={T.pastePlaceholder}
                aria-label={T.tokenOf(row.role)} autoComplete="new-password" data-1p-ignore="" data-lpignore="true" data-bwignore=""
                spellCheck={false} className="w-72" data-testid={id('paste')}
              />
              <Btn primary onClick={submit} disabled={save.isPending || !paste.trim()} data-testid={id('save')}>{save.isPending ? T.checking : T.save}</Btn>
              {row.can_create && !row.readable ? (
                <Btn onClick={() => create.mutate()} disabled={create.isPending} aria-label={T.createFor(row.role)} data-testid={id('create')}>{create.isPending ? T.creating : T.create}</Btn>
              ) : null}
              {row.readable ? <Btn onClick={() => { setPaste(''); setPasting(false) }} data-testid={id('cancel')}>{T.cancel}</Btn> : null}
            </>
          )}
        </div>
      )}
      {row.why_off && !row.on ? <div className="text-[12px] text-muted" data-testid={id('why-off')}>{row.why_off}</div> : null}
      {row.role !== 'automation' && row.held && row.switch === false && !row.why_off ? (
        // #517: a merger or a triager made with "Create" starts off; turning it on is its own step.
        <div className="text-[12px] text-muted" data-testid={id('switched-off')}>{T.switchedOff(row.role)}</div>
      ) : null}
      {rotate.isSuccess ? <div className="text-[12px] text-muted" role="status" data-testid={id('rotated')}>{T.rotated}</div> : null}
      {crewNote ? (
        // A crew not made is a setup that is not finished: said as a warning, not as a quiet status.
        <div className={`text-[12px] ${crewMade ? 'text-muted' : 'font-medium text-danger-text'}`} role={crewMade ? 'status' : 'alert'}
          data-testid={id('triage-crew')}>{crewNote}</div>
      ) : null}
      {askYes ? (
        // Announced: the switch's dialog closed and a second decision now waits here.
        <div className="mt-1" role="region" aria-live="polite" aria-label={T.needsYesLabel} data-testid={id('needs-yes')}>
          <FactoryMerger binding={binding} autoStart onHold={noop} onClose={() => setAskYes(false)}
            afterApply={() => repoSetupApi.setMerger(binding, true)} onDone={() => { setAskYes(false); void refresh() }} />
        </div>
      ) : null}
      {confirmDialog}
      <SetupErrorBox error={read.error || save.error || toggle.error || create.error || rotate.error} host={host} />
    </div>
  )
}

/** "Replace key" of a GitHub App: the Accounts page's fields for the account, under the same reference. */
function AppKeyForm({ row, project, forgeKind, onDone }: { row: RoleRow; project: string; forgeKind: ForgeKind; onDone: () => void }) {
  const accounts = useAccounts()
  const creds = useQuery({ queryKey: [...KEY, 'credentials'], queryFn: () => eeSetupApi.credentials() })
  const a = accounts.data?.accounts.find((x) => x.ref === row.ref)
  if (!a || !creds.data) {
    return accounts.isLoading || creds.isLoading ? <div className="text-[13px] text-muted">Reading…</div> : <SetupErrorBox error={accounts.error || creds.error} />
  }
  return <PasteForm a={a} kind={forgeKind} project={project} credentials={creds.data.credentials} onDone={onDone} />
}

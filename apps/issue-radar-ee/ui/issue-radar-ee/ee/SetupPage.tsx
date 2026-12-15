/**
 * EE (#40): the setup page. Leads a person who has never seen Issue Radar EE from
 * an empty gateway to a repository whose every role acts under its own account:
 *
 *   1 check the gateway (and its triager / merger switches)   2 install the shims   3 add the code host
 *   4 one account per role   5 connect the repository   6 crew accounts
 *   7 verify   8 who acts as whom   9 steps (StepsPanel)
 *
 * It calls the same setup routes as `ee-config` (`backend/ee_setup_routes.py`).
 * Secrets: typed once into a password field, sent in one request body to the
 * owner-only `POST /credentials/{ref}/secret`, cleared from the form right after,
 * and never shown again: the page only says that a reference is set.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, Circle, RefreshCw } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'

import { Badge, Btn, Input } from '../../../components/ui'
import { EE_ID_RE, eeSetupApi, issueRadarApi, SetupApiError, type RepoRef } from '../api'
import { actingAsText, useActingAs } from './ActingAsLine'
import { gateHowTo, problemCopy, ROLE_ORDER, roleGuide, stepHowTo, type HowToStep } from './setupCopy'
import type {
  Binding, Credential, CredentialVerify, Forge, ForgeGate, ForgeKind, RoleCheck, RoleName, SetupExpected, SetupProblem, TokenExpiry,
} from './setupTypes'
import StepsPanel from './StepsPanel'
import { loadActiveRepo, patchUiState, saveActiveRepo } from '../lib/format'
import type { ActiveRepo } from '../lib/types'
import GatewayStopButtons, { useGateway } from './GatewayStopButtons' // #166
import GatewayStoppedLine from './GatewayStoppedLine' // #166

const KEY = ['issue-radar-ee', 'setup'] as const
const ACTING_AS = ['issue-radar-ee', 'acting-as'] as const

/** Role and crew assignments read the forge or binding, then write it whole: one
 * at a time, so two cards saved together cannot drop each other's role. */
let writes: Promise<unknown> = Promise.resolve()
export function serial<T>(fn: () => Promise<T>): Promise<T> {
  const next = writes.then(fn, fn)
  writes = next.catch(() => undefined)
  return next
}

/** A pasted value that looks like a token or key, where a name is expected. */
const VALUE_SHAPED = /(glpat-|gldt-|glptt-|glrt-|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|-----BEGIN)/

export function slug(s: string, max = 40): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, max).replace(/-+$/, '')
}

export function forgeIdFor(kind: ForgeKind, host: string): string {
  return kind === 'github' ? 'github' : slug(host) || 'gitlab'
}

/** `group/sub/name` → the repository identity the rest of the app uses. */
/** #688: the binding of the repository selected in the rail (*active*), matched by its project
 * and its forge's kind and host; undefined when none matches (no selection, another gateway's). */
export function bindingForRepo(
  active: ActiveRepo | null, forges: Record<string, Pick<Forge, 'kind' | 'host'>>, bindings: Binding[],
): Binding | undefined {
  if (!active) return undefined
  const project = `${active.owner}/${active.repo}`.toLowerCase()
  const kind = active.provider ?? 'github'
  return bindings.find((b) => {
    const f = forges[b.forge]
    if (!f || b.project.toLowerCase() !== project || f.kind !== kind) return false
    return !active.host || f.host.toLowerCase() === active.host.toLowerCase()
  })
}

export function bindingRepoRef(binding: Pick<Binding, 'project'>, forge: Pick<Forge, 'kind' | 'host'>): RepoRef {
  const i = binding.project.lastIndexOf('/')
  return { owner: binding.project.slice(0, i), repo: binding.project.slice(i + 1), provider: forge.kind, host: forge.host }
}

/** What the form would send, or why it must not be sent. Pure, so it is tested. */
export function checkSecretForm(f: SecretFormValues): string | null {
  if (!EE_ID_RE.test(f.ref)) return 'The reference name must be lowercase letters, digits and dashes (up to 63).'
  if (f.mode === 'token') {
    const v = f.token.trim()
    if (!v) return 'Paste the token.'
    if (/\s/.test(v)) return 'A token is one word without spaces; paste only the token.'
    if (v.length > 4096) return 'That is too long for a token.'
    return null
  }
  if (f.mode === 'app') {
    if (f.ref.length > 59) return 'Keep the reference name to 59 characters for a GitHub App.'
    if (!/^[1-9]\d{0,11}$/.test(f.appId.trim())) return 'The App ID is a number from the App\'s settings page.'
    if (!/^[1-9]\d{0,14}$/.test(f.installationId.trim())) return 'The installation ID is the number at the end of the installation page address.'
    if (!/-----BEGIN [A-Z ]*PRIVATE KEY-----/.test(f.pem) || !/-----END [A-Z ]*PRIVATE KEY-----/.test(f.pem)) {
      return 'Paste the whole private key file (.pem), from -----BEGIN to -----END.'
    }
    return null
  }
  if (!f.existing) return 'Pick a reference.'
  return null
}

export interface SecretFormValues {
  mode: 'token' | 'app' | 'existing'
  ref: string
  token: string
  appId: string
  installationId: string
  pem: string
  /** Name of the .pem file read into `pem`; the key itself is never displayed. */
  pemName?: string
  existing: string
}

/** Which other role already uses *ref* (from `used_by`), or null when it is free
 * or used only by *slot* (this card's own `forge <id>: <role>` / `binding <id>: crew <id>`). */
export function refTakenBy(credentials: Credential[], ref: string, slot: string): string | null {
  const c = credentials.find((x) => x.ref === ref)
  if (!c) return null
  const other = c.used_by.find((u) => u !== slot)
  if (other) return other
  // A person's token a bundle left out (T19): the person fills in the same name here.
  return c.kind === 'file' || c.kind === 'crew-vault' || c.kind === 'github-app' || c.kind === 'not-carried' ? null : `a ${c.kind} reference`
}

/** The vault entry a typed merger secret goes under (`gl-merger` → `IR_EE_GL_MERGER`):
 * Kiro Crew's vault is hidden from the crews' sandbox, a file is not. */
export function vaultNameFor(ref: string): string {
  return `IR_EE_${ref.toUpperCase().replace(/[^A-Z0-9]/g, '_')}`
}

/** References a role may be pointed at on this forge: not a GitHub App's private
 * key, no GitHub App on GitLab, and not a person's token a bundle left out (it gives no token). */
export function pickable(credentials: Credential[], kind: ForgeKind): Credential[] {
  const keys = new Set(credentials.map((c) => c.private_key).filter(Boolean))
  return credentials.filter((c) => !keys.has(c.ref) && c.kind !== 'not-carried' && (kind === 'github' || c.kind !== 'github-app'))
}

function errorCode(e: unknown): { code: string; message: string } {
  if (e instanceof SetupApiError) return { code: e.code, message: e.code && e.message === e.code ? '' : e.message }
  return { code: '', message: e instanceof Error ? e.message : String(e) }
}

/** A role token's expiry in words (`GET /setup/check` → `roles.tokens`). */
export function expiryText(t: Pick<TokenExpiry, 'state' | 'expires_at' | 'days_left' | 'reason'>): string {
  switch (t.state) {
    case 'renews': return 'GitHub App: renews its own token'
    case 'rejected': return 'refused by the code host (expired or revoked?)'
    case 'expired': return `expired on ${t.expires_at}`
    case 'expiring': return `expires ${t.expires_at} (${t.days_left ? `${t.days_left} days left` : 'less than a day left'})`
    case 'ok': return `expires ${t.expires_at}`
    default: return t.reason ? 'expiry not read' : 'no expiry date'
  }
}

export function ProblemList({ problems, host, testId, shimDir, roleName, labelledBy, kindOf }: {
  problems: SetupProblem[]; host?: string; testId?: string; shimDir?: string
  /** #688: the code host a problem is about, so its text speaks that host's words. */
  kindOf?: (p: SetupProblem) => ForgeKind | undefined
  /** The id of the heading that names this list (#538). */
  labelledBy?: string
  /** A role as people read it (`crew:c_1` → `crew Alpha`). */
  roleName?: (role: string) => string
}) {
  if (!problems.length) return null
  return (
    <ul className="flex flex-col gap-2" data-testid={testId} aria-labelledby={labelledBy}>
      {problems.map((p, i) => {
        const c = problemCopy(p.code, host, shimDir, kindOf?.(p))
        const detail = p.message || p.detail
        return (
          <li key={`${p.code}-${p.role ?? ''}-${i}`} className="rounded-md border border-border bg-bg p-3" data-code={p.code}>
            {/* #538: what it is about, on a line of its own, before the role and the sentence. */}
            {p.where ? (
              <div className="mb-1 text-[12px] font-bold text-text-strong" data-testid="ee-problem-where">
                {p.where_kind === 'host' ? 'Code host' : 'Repository'} {p.where}
              </div>
            ) : null}
            <div className="flex items-start gap-2 text-[13px] text-text-strong">
              <AlertTriangle className="lucide-inline mt-[2px] shrink-0 text-warn" />
              <span>{p.role ? <b>{roleName ? p.role.split(',').map(roleName).join(', ') : p.role}: </b> : null}{c.title}</span>
            </div>
            <div className="mt-1 pl-6 text-[13px] text-text">Fix: <Md text={p.fix || c.fix} /></div>
            {detail ? (
              <details className="mt-1 pl-6 text-[12px] text-muted">
                <summary className="cursor-pointer select-none underline" aria-label={`Details: ${c.title}`}>Details</summary>
                <div className="break-words">{detail}</div>
              </details>
            ) : null}
          </li>
        )
      })}
    </ul>
  )
}

/** #538: the warnings of step 1. Each about one repository or code host starts with its name
 * (`where`), in the order of those names; those about the gateway as a whole come after, under a
 * heading of their own. */
export function CheckWarnings({ warnings, kindOf }: { warnings: SetupProblem[]; kindOf?: (p: SetupProblem) => ForgeKind | undefined }) {
  if (!warnings.length) return null
  const scoped = warnings.filter((w) => w.where).sort((a, b) => (a.where ?? '').localeCompare(b.where ?? ''))
  const gateway = warnings.filter((w) => !w.where)
  return (
    <div className="flex flex-col gap-2" data-testid="ee-setup-check-warnings">
      <ProblemList problems={scoped} testId="ee-setup-check-warnings-scoped" kindOf={kindOf} />
      {gateway.length ? (
        <>
          <h4 id="ee-setup-check-warnings-gateway-heading" className="text-[13px] font-bold text-text-strong" data-testid="ee-setup-check-warnings-gateway-heading">About this gateway as a whole</h4>
          <ProblemList problems={gateway} testId="ee-setup-check-warnings-gateway" labelledBy="ee-setup-check-warnings-gateway-heading" kindOf={kindOf} />
        </>
      ) : null}
    </div>
  )
}

/** #688, step 4 on GitHub: the repository's page makes the Apps in one pass, so it comes first;
 * the cards for Apps the person already has (*children*) wait under "I already have Apps".
 * *repoRef* is the connected repository, or null before step 5. */
export function GithubAppsFirst({ repoRef, onOpen, own, children }: {
  repoRef: RepoRef | null; onOpen?: () => void
  /** The person's own token card (the operator), shown outside the disclosure. */
  own?: ReactNode
  children: ReactNode
}) {
  const open = () => {
    if (!repoRef) return
    const repo = { owner: repoRef.owner, repo: repoRef.repo, provider: repoRef.provider, host: repoRef.host }
    saveActiveRepo(repo)
    patchUiState({ mainView: 'settings', settingsTarget: { kind: 'repo', ...repo }, selectedIssue: null, selectedPull: null })
    onOpen?.()
  }
  return (
    <div className="flex flex-col gap-2" data-testid="ee-setup-github-apps">
      {repoRef ? (
        <div className="flex flex-wrap items-center gap-2">
          <span>This repository&apos;s settings page here makes its GitHub Apps for you, with two buttons on github.com for each.</span>
          <Btn primary onClick={open} data-testid="ee-setup-github-apps-open">Go to {repoRef.owner}/{repoRef.repo}&apos;s settings here to create its GitHub Apps</Btn>
          <span className="text-[12px] text-muted" data-testid="ee-setup-github-apps-back">Back here: Settings → Setup.</span>
        </div>
      ) : (
        <p data-testid="ee-setup-github-apps-later">Connect the repository in step 5: its settings page here then makes its GitHub Apps for you, with two buttons on github.com for each.</p>
      )}
      {own}
      <details data-testid="ee-setup-github-apps-have">
        <summary className="cursor-pointer select-none text-[12px] text-muted underline">I already have Apps</summary>
        <div className="mt-2 flex flex-col gap-2">{children}</div>
      </details>
    </div>
  )
}

/** An error answer of a setup route, as a problem with its fix. */
export function SetupErrorBox({ error, host }: { error: unknown; host?: string }) {
  if (!error) return null
  const { code, message } = errorCode(error)
  return <ProblemList problems={[{ code, message }]} host={host} testId="ee-setup-error" />
}

/** One short line, and the how-to behind "How do I get this?", closed until opened. */
export function HowTo({ line, steps, testId, listTestId, summary = 'How do I get this?', context }: {
  line?: string; steps: string[]; testId: string; listTestId?: string; summary?: string
  /** What the disclosure is about, for screen readers ("Automation", "Step 3"). */
  context?: string
}) {
  return (
    <div className="flex flex-col gap-1 text-[13px]" data-testid={testId}>
      {line ? <div className="text-text">{line}</div> : null}
      <details>
        <summary className="cursor-pointer select-none text-[12px] text-muted underline" aria-label={context ? `${context}: ${summary}` : undefined} data-testid={`${testId}-open`}>{summary}</summary>
        <ol className="mt-2 list-decimal pl-5 text-[13px] text-text" data-testid={listTestId ?? `${testId}-steps`}>
          {steps.map((s) => <li key={s} className="mb-1"><Md text={s} /></li>)}
        </ol>
      </details>
    </div>
  )
}

/** `code` spans and plain https links only; recorded text is never parsed as markup. */
function Md({ text }: { text: string }) {
  return <>{text.split('`').map((part, i) => (i % 2 ? <code key={i}>{part}</code> : <span key={i}><Links text={part} /></span>))}</>
}

/** A full https address becomes a link that opens in a new tab; one with a <placeholder> stays text. */
function Links({ text }: { text: string }) {
  const parts = text.split(/(https:\/\/[^\s()<>]*[^\s()<>.,:;])/)
  return <>{parts.map((part, i) => (
    i % 2 && !parts[i + 1]?.startsWith('<')
      ? <a key={i} href={part} target="_blank" rel="noreferrer noopener" className="underline">{part}</a>
      : part
  ))}</>
}

type SectionState = 'done' | 'todo' | 'warn'

function Section({ n, title, state, children, testId }: { n: number; title: string; state: SectionState; children: ReactNode; testId: string }) {
  const Icon = state === 'done' ? CheckCircle2 : state === 'warn' ? AlertTriangle : Circle
  const tone = state === 'done' ? 'text-ok' : state === 'warn' ? 'text-warn' : 'text-muted'
  return (
    <section className="rounded-xl border border-border bg-bg-elevated p-5 shadow-sm" data-testid={testId} data-state={state}>
      <h2 className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-text-strong">
        <Icon className={`lucide-inline ${tone}`} />
        <span>{n}. {title}</span>
      </h2>
      <div className="flex flex-col gap-3 text-[13px] text-text">{children}</div>
    </section>
  )
}

function Field({ label, htmlFor, children, hint }: { label: string; htmlFor: string; children: ReactNode; hint?: string }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={htmlFor} className="text-[12px] font-semibold text-text-strong">{label}</label>
      {children}
      {hint ? <div className="text-[12px] text-muted">{hint}</div> : null}
    </div>
  )
}

/** *on*: the repository that sets this role itself, when the code host has no default for it. */
function CredentialState({ cred, on }: { cred: Credential | undefined; on?: string }) {
  if (!cred) return <Badge variant="muted">not set</Badge>
  if (cred.status === 'not_carried') return <Badge variant="muted" data-testid={`ee-cred-state-${cred.ref}`}>not on this gateway</Badge>
  const bad = cred.status !== 'ok' && cred.status !== 'unchecked'
  const set = on ? `set on ${on}` : 'set'
  return (
    <Badge variant={bad ? 'err' : 'ok'} data-testid={`ee-cred-state-${cred.ref}`}>
      {bad ? `${set} · ${cred.status}` : cred.kind === 'github-app' ? `${set} · GitHub App` : set}
    </Badge>
  )
}

/** Enter one role's secret (or pick an existing reference), then verify it. */
export function RoleAccount({
  forgeId, forge, role, label, defaultRef, current, credentials, onAssign, testId, slot, token, override, perRepo, compact, vault: toVault, onEdit,
}: {
  forgeId: string
  forge: Forge
  role: RoleName | 'crew'
  label: string
  defaultRef: string
  current: string | undefined
  credentials: Credential[]
  onAssign: (ref: string) => Promise<unknown>
  testId: string
  /** How `used_by` names this card's own use of a reference. */
  slot: string
  /** The expiry of *current* on this forge, from `GET /setup/check`. */
  token?: TokenExpiry
  /** Set when the repository's binding names its own reference for this role. */
  override?: string
  /** That reference and the repository, for the state badge when the code host sets none. */
  perRepo?: { ref: string; project: string }
  /** One line (the repository's "what is left" block): the label, the secret and a
   * button, under the default reference name. The whole card opens if that name is taken. */
  compact?: { hint: string; button?: string }
  /** Where a typed secret goes when the role does not say it: the Accounts page replaces a secret where it is stored today. */
  vault?: boolean
  /** A crew's card only: opens that crew's settings in the crew editor (#432). */
  onEdit?: () => void
}) {
  const qc = useQueryClient()
  const [full, setFull] = useState(!compact)
  const guide = roleGuide(forge.kind, role, forge.host)
  const inVault = toVault ?? role === 'merger'
  const storedWhere = inVault
    ? "Stored in Kiro Crew's secrets vault (Settings → Secrets), which crews cannot read."
    : 'Stored in a file only you can read (0600).'
  // The way this role's login is given: the stored credential's kind, else the recommended one.
  const currentKind = credentials.find((c) => c.ref === current)?.kind
  const startVariant = currentKind === 'github-app' ? 'app'
    : current && forge.kind === 'github' && guide.variants.some((v) => v.id === 'token') ? 'token' : guide.variants[0].id
  const [variant, setVariant] = useState(startVariant)
  const [picked, setPicked] = useState(false)
  // The credentials list may arrive after the card: follow it until a way is picked by hand.
  useEffect(() => {
    if (picked) return
    setVariant(startVariant)
    setForm((f) => ({ ...f, mode: guide.variants.find((v) => v.id === startVariant)?.form ?? 'token' }))
  }, [startVariant, picked]) // eslint-disable-line react-hooks/exhaustive-deps
  const chosen = guide.variants.find((v) => v.id === variant)
  const [open, setOpen] = useState(!current && !override)
  // The binding may load after the card: a role the repository sets itself starts closed then too.
  const [opened, setOpened] = useState(false)
  useEffect(() => {
    if (override && !current && !opened) setOpen(false)
  }, [override, current, opened])
  const [form, setForm] = useState<SecretFormValues>({
    // GitHub machine roles: a GitHub App first (no second account needed).
    mode: guide.variants.find((v) => v.id === startVariant)?.form ?? 'token',
    ref: current ?? defaultRef, token: '', appId: '', installationId: '', pem: '', pemName: '', existing: '',
  })
  const [invalid, setInvalid] = useState<string | null>(null)
  const cred = credentials.find((c) => c.ref === current)
  // The form being sent, held outside react-query: a mutation's variables stay in
  // its cache for minutes, and they would hold the token.
  const pending = useRef<SecretFormValues | null>(null)

  const save = useMutation({
    gcTime: 0,
    mutationFn: async () => {
      const f = pending.current
      if (!f) throw new SetupApiError(0, 'bad_request', 'nothing to save')
      // The merger's secret goes into the vault: with it a crew could merge unapproved work.
      const vault = (ref: string) => (inVault ? vaultNameFor(ref) : undefined)
      if (f.mode === 'token') await eeSetupApi.storeSecret(f.ref, f.token.trim(), vault(f.ref))
      if (f.mode === 'app') {
        const keyRef = `${f.ref}-key`
        await eeSetupApi.storeSecret(keyRef, f.pem, vault(keyRef))
        await eeSetupApi.putGithubApp(f.ref, {
          kind: 'github-app', app_id: Number(f.appId), installation_id: Number(f.installationId), private_key: keyRef,
        })
      }
      const ref = f.mode === 'existing' ? f.existing : f.ref
      await onAssign(ref)
      return ref
    },
    onSuccess: () => { setOpen(false); verify.reset() },
    onSettled: () => {
      // The secret leaves the form whatever the answer was.
      pending.current = null
      setForm((f) => ({ ...f, token: '', pem: '', pemName: '' }))
      void qc.invalidateQueries({ queryKey: KEY })
      // Who acts as whom changes with every role or crew account.
      void qc.invalidateQueries({ queryKey: ACTING_AS })
    },
  })
  const verify = useMutation({ mutationFn: (ref: string) => eeSetupApi.verifyCredential(ref, forgeId) })

  const submit = () => {
    const why = checkSecretForm(form)
    setInvalid(why)
    if (why) return
    if (form.mode !== 'existing' && VALUE_SHAPED.test(form.ref)) { setInvalid('That looks like a token; the reference is only a name.'); return }
    if (form.mode !== 'existing') {
      // Storing a secret rewrites the reference for every role that uses it.
      const taken = refTakenBy(credentials, form.ref, slot)
        || (form.mode === 'app' ? refTakenBy(credentials, `${form.ref}-key`, `credential ${form.ref}: private_key`) : null)
      if (taken) { setFull(true); setOpen(true); setInvalid(`${form.ref} already holds the secret of ${taken}; choose another name.`); return }
    }
    pending.current = form
    save.mutate()
  }
  const set = (patch: Partial<SecretFormValues>) => setForm((f) => ({ ...f, ...patch }))
  const id = (s: string) => `${testId}-${s}`
  const others = pickable(credentials, forge.kind)
  const readPem = (file: File | undefined) => {
    if (!file) return
    if (file.size > 16_384) { setInvalid('That file is too large for a private key.'); return }
    void file.text().then((pem) => set({ pem, pemName: file.name }))
  }

  if (compact && !full) {
    return (
      <div className="flex flex-col gap-1" data-testid={testId}>
        <label htmlFor={id(form.mode === 'app' ? 'app-id' : 'token')} className="text-[12px] font-semibold text-text-strong">{label}</label>
        <div className="flex flex-wrap items-center gap-2 max-w-xl">
          {form.mode === 'app' ? (
            <>
              <Input id={id('app-id')} inputMode="numeric" placeholder="App ID" aria-label={`${label}: App ID`} value={form.appId} onChange={(e) => set({ appId: e.target.value })} data-testid={id('app-id')} />
              <Input inputMode="numeric" placeholder="Installation ID" aria-label={`${label}: installation ID`} value={form.installationId} onChange={(e) => set({ installationId: e.target.value })} data-testid={id('inst-id')} />
              <input
                type="file" accept=".pem,application/x-pem-file" aria-label={`${label}: private key (.pem)`}
                onChange={(e) => { readPem(e.target.files?.[0]); e.target.value = '' }}
                className="text-[12px] text-text" data-testid={id('pem')}
              />
              {form.pemName ? <span className="text-[12px] text-muted" data-testid={id('pem-name')}>{form.pemName} read</span> : null}
            </>
          ) : (
            <Input id={id('token')} type="password" placeholder="Paste the access token" value={form.token} onChange={(e) => set({ token: e.target.value })} autoComplete="new-password" data-1p-ignore="" data-lpignore="true" data-bwignore="" spellCheck={false} data-testid={id('token')} />
          )}
          <Btn primary={!!compact.button} onClick={submit} disabled={save.isPending} data-testid={id('save')}>{save.isPending ? 'Saving…' : compact.button ?? 'Save'}</Btn>
        </div>
        <div className="text-[12px] text-muted">{compact.hint}</div>
        {invalid ? <div className="text-[13px] text-danger" role="alert" data-testid={id('invalid')}>{invalid}</div> : null}
        <SetupErrorBox error={save.error} host={forge.host} />
      </div>
    )
  }

  return (
    <div className="rounded-lg border border-border bg-bg p-4" data-testid={testId}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[14px] font-semibold text-text-strong">{label}</span>
        {!current && perRepo
          ? <CredentialState cred={credentials.find((c) => c.ref === perRepo.ref)} on={perRepo.project} />
          : <CredentialState cred={cred} />}
        {/* The reference whose expiry is shown: the repository's own one when it sets it. */}
        {token?.ref || current ? <code className="text-[12px] text-muted">{token?.ref || current}</code> : null}
        {token ? (
          <Badge variant={token.state === 'expired' || token.state === 'rejected' ? 'err' : token.state === 'expiring' ? 'warn' : 'muted'} data-testid={id('expiry')}>
            {expiryText(token)}
          </Badge>
        ) : null}
        <span className="flex-1" />
        {current ? (
          <Btn onClick={() => verify.mutate(current)} disabled={verify.isPending} data-testid={id('verify')}>
            {verify.isPending ? 'Verifying…' : 'Verify'}
          </Btn>
        ) : null}
        {current || perRepo ? (
          <Btn
            onClick={() => { if (open) setForm((f) => ({ ...f, token: '', pem: '', pemName: '' })); setOpened(true); setOpen((o) => !o) }}
            data-testid={id('change')}
          >{open ? 'Close' : current ? 'Change' : 'Set a code-host default'}</Btn>
        ) : null}
        {onEdit ? <Btn onClick={onEdit} data-testid={id('edit')}>Edit</Btn> : null}
      </div>
      <div className="mt-1 text-[12px] text-muted">{guide.what} Suggested account: {guide.account}.</div>
      {override ? <div className="mt-1 text-[12px] text-muted" data-testid={id('override')}>{override}</div> : null}
      {cred && cred.status !== 'ok' && cred.status !== 'unchecked' && !verify.error ? (
        <div className="mt-2"><ProblemList problems={[{ code: cred.status }]} host={forge.host} testId={id('status')} /></div>
      ) : null}
      {guide.note ? <HowTo line={guide.note.line} steps={guide.note.steps} testId={id('note')} summary="Why?" context={label} /> : null}
      {verify.data ? <VerifyLine v={verify.data} testId={id('verified')} /> : null}
      <SetupErrorBox error={verify.error} host={forge.host} />
      {open ? (
        <div className="mt-3 flex flex-col gap-3">
          <div className="flex flex-wrap gap-3 text-[13px]" role="radiogroup" aria-label={`${label}: how to give the login`}>
            {[...guide.variants.map((v) => ({ id: v.id, label: v.label })), ...(others.length ? [{ id: 'existing', label: 'Use a reference already here' }] : [])].map((m) => (
              <label key={m.id} className="flex items-center gap-1">
                <input
                  type="radio" name={id('mode')} checked={variant === m.id}
                  onChange={() => {
                    setVariant(m.id)
                    setPicked(true)
                    set({ mode: m.id === 'existing' ? 'existing' : guide.variants.find((v) => v.id === m.id)!.form, token: '', pem: '', pemName: '' })
                  }}
                  data-testid={id(`mode-${m.id}`)}
                />
                {m.label}
              </label>
            ))}
          </div>
          {chosen ? (
            <HowTo line={chosen.summary} steps={chosen.steps} testId={id('howto')} listTestId={id('guide')} context={`${label}, ${chosen.label}`} />
          ) : null}
          {form.mode === 'existing' ? (
            <Field label="Reference" htmlFor={id('existing')}>
              <select id={id('existing')} className="rounded-md border border-border bg-bg px-2 py-1 text-[13px] text-text" value={form.existing} onChange={(e) => set({ existing: e.target.value })} data-testid={id('existing')}>
                <option value="">Pick one…</option>
                {others.map((c) => <option key={c.ref} value={c.ref}>{c.ref} ({c.kind})</option>)}
              </select>
            </Field>
          ) : (
            <Field label="Reference name" htmlFor={id('ref')} hint="Only a name for where the secret is kept on this machine. Not the secret.">
              <Input id={id('ref')} value={form.ref} onChange={(e) => set({ ref: e.target.value.trim() })} spellCheck={false} autoComplete="off" data-testid={id('ref')} />
            </Field>
          )}
          {form.mode === 'token' ? (
            <Field label="Token" htmlFor={id('token')} hint={current ? 'A new token replaces the stored one. The stored one is never shown.' : `${storedWhere} Never shown again.`}>
              <Input id={id('token')} type="password" value={form.token} onChange={(e) => set({ token: e.target.value })} autoComplete="new-password" data-1p-ignore="" data-lpignore="true" data-bwignore="" spellCheck={false} data-testid={id('token')} />
            </Field>
          ) : null}
          {form.mode === 'app' ? (
            <>
              <div className="flex flex-wrap gap-3">
                <Field label="App ID" htmlFor={id('app-id')}>
                  <Input id={id('app-id')} inputMode="numeric" value={form.appId} onChange={(e) => set({ appId: e.target.value })} data-testid={id('app-id')} />
                </Field>
                <Field label="Installation ID" htmlFor={id('inst-id')}>
                  <Input id={id('inst-id')} inputMode="numeric" value={form.installationId} onChange={(e) => set({ installationId: e.target.value })} data-testid={id('inst-id')} />
                </Field>
              </div>
              <Field label="Private key (.pem)" htmlFor={id('pem')} hint={`Pick the .pem file GitHub downloaded. It is read in this browser, stored as its own reference, and never shown. ${storedWhere}`}>
                <input
                  id={id('pem')} type="file" accept=".pem,application/x-pem-file"
                  onChange={(e) => { readPem(e.target.files?.[0]); e.target.value = '' }}
                  className="text-[12px] text-text" data-testid={id('pem')}
                />
                {form.pemName ? <span className="text-[12px] text-muted" data-testid={id('pem-name')}>{form.pemName} read</span> : null}
              </Field>
            </>
          ) : null}
          <div className="flex items-center gap-3">
            <Btn primary onClick={submit} disabled={save.isPending} data-testid={id('save')}>{save.isPending ? 'Saving…' : 'Save'}</Btn>
            {invalid ? <span className="text-[13px] text-danger" data-testid={id('invalid')}>{invalid}</span> : null}
          </div>
          <SetupErrorBox error={save.error} host={forge.host} />
        </div>
      ) : null}
    </div>
  )
}

function VerifyLine({ v, testId }: { v: CredentialVerify; testId: string }) {
  const kind = { 'github-app': 'GitHub App', 'project-token': 'project access token', 'group-token': 'group access token', pat: 'personal token' }[v.kind] ?? v.kind
  // A GitHub App's installation token lasts an hour and is issued again on use.
  const expiry = v.kind === 'github-app' ? ', renews itself' : v.expires_at ? `, expires ${v.expires_at}` : ''
  return (
    <div className="mt-2 text-[13px] text-ok" data-testid={testId}>
      Signs in as <b>{displayLogin(v)}</b> ({kind}{expiry}).
    </div>
  )
}

/** `ee-crew-alpha (group_7_bot_…)` for an access token's bot, whose display name
 * is the token's name; just the login when the name says nothing more. */
export function displayLogin(v: { login?: string | null; name?: string | null }): string {
  const login = v.login ?? 'unknown'
  return v.name && v.name !== login && /^(group|project)_\d+_bot/.test(login) ? `${v.name} (${login})` : login
}

const LEVELS: Record<number, string> = { 10: 'Guest/Read', 20: 'Reporter/Triage', 30: 'Developer/Write', 40: 'Maintainer/Maintain', 50: 'Owner/Admin' }

export function accessName(level: RoleCheck['access_level'], kind: ForgeKind): string {
  if (level === undefined) return '—'
  if (level === 'unverified') return 'not readable'
  const both = LEVELS[level]
  if (!both) return String(level)
  const [gl, gh] = both.split('/')
  return kind === 'github' ? gh : gl
}

function VerifyTable({ checks, kind, roleName }: { checks: RoleCheck[]; kind: ForgeKind; roleName: (role: string) => string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-[13px]" data-testid="ee-verify-table">
        <thead className="text-[12px] text-muted">
          <tr><th className="py-1 pr-3">Role</th><th className="py-1 pr-3">Acts as</th><th className="py-1 pr-3">Access</th><th className="py-1 pr-3">Token</th><th className="py-1">Note</th></tr>
        </thead>
        <tbody>
          {checks.map((c) => (
            <tr key={c.role} className="border-t border-border" data-role={c.role}>
              <td className="py-1 pr-3 font-medium text-text-strong" title={c.role}>{roleName(c.role)}</td>
              <td className="py-1 pr-3">{c.owner_login ? 'the gateway owner' : c.login ? displayLogin(c) : '—'}</td>
              <td className="py-1 pr-3">{accessName(c.access_level, kind)}{c.role === 'merger' && c.can_merge === true ? ', can merge' : ''}</td>
              <td className="py-1 pr-3" data-testid={`ee-verify-expiry-${c.role}`}>{c.token_renews ? 'renews itself' : c.expires_at ? `expires ${c.expires_at}` : c.login ? 'no expiry date' : '—'}</td>
              <td className="py-1 text-muted">{[c.falls_back_to ? `no own account: acts as ${c.falls_back_to}` : '', c.error ? problemCopy(c.error).title : ''].filter(Boolean).join('. ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const GATE_STATE: Record<ForgeGate['state'], { text: string; variant: 'ok' | 'warn' | 'muted' }> = {
  enforced: { text: 'enforced by the code host', variant: 'ok' },
  missing: { text: 'not set on the code host', variant: 'warn' },
  unavailable: { text: 'not available on this code host', variant: 'muted' },
  unverified: { text: 'could not be read', variant: 'warn' },
}

/** Whether the code host itself needs a person's approval before a merge, and how
 * to set that up there (closed until opened). */
export function ForgeGatePanel({ gate, kind }: { gate: ForgeGate | undefined; kind: ForgeKind }) {
  // GitLab Free / CE answers "unavailable": show what holds there instead of steps it cannot follow.
  const how = gateHowTo(kind === 'gitlab' && gate?.state === 'unavailable' ? 'gitlab-ce' : kind)
  const s = gate ? GATE_STATE[gate.state] : undefined
  return (
    <div className="rounded-lg border border-border bg-bg p-3" data-testid="ee-forge-gate" data-state={gate?.state ?? 'unknown'}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-semibold text-text-strong">Approval rule on the code host</span>
        {s ? <Badge variant={s.variant} data-testid="ee-forge-gate-state">{s.text}</Badge> : <Badge variant="muted">not checked yet</Badge>}
      </div>
      <div className="mt-1 text-[12px] text-muted">
        The backstop if a crew changes this gateway&apos;s code: the code host refuses the merger&apos;s merge until a person approves.
        {gate?.state === 'enforced' && gate.via ? ` Set by ${gate.via}.` : ''}
      </div>
      {gate && gate.state !== 'enforced' && gate.reasons.length ? (
        <ul className="mt-1 list-disc pl-5 text-[12px] text-text" data-testid="ee-forge-gate-reasons">
          {gate.reasons.map((r) => <li key={r}>{r}</li>)}
        </ul>
      ) : null}
      {gate?.state === 'enforced' && gate.caveats?.length ? (
        <ul className="mt-1 list-disc pl-5 text-[12px] text-muted" data-testid="ee-forge-gate-caveats">
          {gate.caveats.map((r) => <li key={r}>Check by hand: {r}</li>)}
        </ul>
      ) : null}
      <div className="mt-2">
        <HowTo line={how.line} steps={how.steps} testId="ee-forge-gate-howto"
          summary={gate?.state === 'unavailable' ? 'What does that mean?' : 'How do I add the approval rule?'} context="Approval rule on the code host" />
      </div>
    </div>
  )
}

/** "This gateway": Stop, Hard stop and Resume for the factory here (#166). Who merges and who
 * triages each repository is that repository's own block, "Merging and triage" (#496, #568):
 * there is no gateway-wide switch and no "added gateway" line. */
export function GatewayBlock({ onChanged, asExpected = [] }: { onChanged: () => void; asExpected?: SetupExpected[] }) {
  const sw = useGateway() // the same query as the stopped line: [...KEY, 'gateway']
  // An older backend has no /gateway route: say nothing.
  if (sw.error instanceof SetupApiError && sw.error.status === 404 && !sw.error.code) return null
  return (
    <div className="rounded-lg border border-border bg-bg p-3" data-testid="ee-gateway">
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-semibold text-text-strong">This gateway</span>
        <GatewayStopButtons onChanged={onChanged} runningOnly />
      </div>
      <div className="mb-1 empty:hidden"><GatewayStoppedLine onChanged={onChanged} /></div>
      {/* #518: the setup check's lines for this state, plain, with no warning sign. */}
      {asExpected.map((e) => (
        <div key={e.code} className="mb-1 text-[12px] text-muted" data-testid="ee-gateway-as-expected" title={e.codes.join(', ')}>{e.detail}</div>
      ))}
      {sw.data?.problem ? <div className="mt-1 text-[12px] text-warn" data-testid="ee-gateway-problem">{sw.data.problem}</div> : null}
      <div className="mt-1">
        <HowTo line="Each repository's settings page says who merges and who triages it here, in its block Merging and triage."
          steps={stepHowTo('gateway', 'gitlab')} testId="ee-howto-gateway" summary="How does this work?" context="This gateway" />
      </div>
      <SetupErrorBox error={sw.error} />
    </div>
  )
}

function ActingAsSummary({ repoRef, crewName }: { repoRef: RepoRef; crewName: (id: string) => string }) {
  const q = useActingAs(repoRef)
  if (q.isLoading) return <div className="text-muted">Reading…</div>
  if (q.error) return <SetupErrorBox error={q.error} host={repoRef.host} />
  if (!q.data) return null
  const crews = Object.keys(q.data.crews)
  return (
    <ul className="flex flex-col gap-1" data-testid="ee-setup-acting-as">
      <li className={q.data.per_role ? '' : 'text-warn'}>{actingAsText(q.data, 'you')}</li>
      {crews.map((c) => <li key={c} title={c}>Crew {crewName(c)}: {actingAsText(q.data!, { crew: c })}</li>)}
    </ul>
  )
}

export default function SetupPage({ onDone, onSkip }: { onDone?: () => void; onSkip?: () => void }) {
  const qc = useQueryClient()
  // The check reads each role token's expiry from the code host: not on every window focus.
  const check = useQuery({ queryKey: [...KEY, 'check'], queryFn: () => eeSetupApi.check(), refetchOnWindowFocus: false })
  const shims = useQuery({ queryKey: [...KEY, 'shims'], queryFn: eeSetupApi.shims })
  const forges = useQuery({ queryKey: [...KEY, 'forges'], queryFn: eeSetupApi.forges })
  const creds = useQuery({ queryKey: [...KEY, 'credentials'], queryFn: eeSetupApi.credentials })
  const bindings = useQuery({ queryKey: [...KEY, 'bindings'], queryFn: eeSetupApi.bindings })
  const refresh = () => Promise.all([
    qc.invalidateQueries({ queryKey: KEY }), qc.invalidateQueries({ queryKey: ACTING_AS }),
  ])
  // "Check again": token expiries read from the code host now (the gateway caches them for an hour).
  const checkAgain = async () => {
    await eeSetupApi.check(true).catch(() => undefined)
    await refresh()
  }

  const forgeMap = forges.data?.forges ?? {}
  const forgeIds = Object.keys(forgeMap).sort()
  // #688: the page opens on the repository selected in the rail, not on the first binding.
  const [active] = useState(() => loadActiveRepo())
  const picked = bindings.data ? bindingForRepo(active, forgeMap, bindings.data.bindings) : undefined
  const [forgeId, setForgeId] = useState('')
  const [kind, setKind] = useState<ForgeKind>('gitlab')
  const [host, setHost] = useState('')
  // It waits while the bindings load; when their read fails, the first code host, as before.
  useEffect(() => {
    if (forgeId || !forgeIds.length || bindings.isPending) return
    setForgeId(picked?.forge ?? forgeIds[0])
  }, [forgeId, forgeIds, picked, bindings.isPending])
  const forge = forgeId ? forgeMap[forgeId] : undefined
  const credentials = creds.data?.credentials ?? []

  const onForge = (bindings.data?.bindings ?? []).filter((b) => b.forge === forgeId)
  const [bindingId, setBindingId] = useState('')
  useEffect(() => {
    if (!bindingId && onForge.length) setBindingId(picked?.forge === forgeId ? picked.id : onForge[0].id)
  }, [bindingId, onForge, picked, forgeId])
  const binding = onForge.find((b) => b.id === bindingId)
  const repoRef = useMemo(() => (binding && forge ? bindingRepoRef(binding, forge) : null), [binding, forge])

  const installShims = useMutation({ mutationFn: eeSetupApi.installShims, onSettled: refresh })

  const [forgeInvalid, setForgeInvalid] = useState<string | null>(null)
  const [triedHost, setTriedHost] = useState('')
  const [addingForge, setAddingForge] = useState(false)
  const [projectInvalid, setProjectInvalid] = useState<string | null>(null)
  const addForge = useMutation({
    mutationFn: ({ id, k, h }: { id: string; k: ForgeKind; h: string }) =>
      eeSetupApi.putForge(id, { kind: k, host: h, roles: forgeMap[id]?.roles ?? {}, fallback: forgeMap[id]?.fallback ?? 'none' }),
    onSuccess: (_r, v) => { setForgeId(v.id); setAddingForge(false); setHost('') },
    onSettled: refresh,
  })
  const submitForge = () => {
    const h = kind === 'github' ? 'github.com' : host.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/.*$/, '')
    if (!/^[a-z0-9.-]+(:\d+)?$/.test(h) || !h.includes('.')) { setForgeInvalid("Enter the host name only, for example gitlab.example.com."); return }
    setForgeInvalid(null)
    setTriedHost(h)
    addForge.mutate({ id: forgeIdFor(kind, h), k: kind, h })
  }

  /** Point *role* of the forge at *ref*, keeping the other roles. */
  const assignRole = (role: RoleName) => (ref: string) => serial(async () => {
    const latest = (await eeSetupApi.forges()).forges[forgeId]
    if (!latest) throw new SetupApiError(404, 'forge_not_found', '')
    return eeSetupApi.putForge(forgeId, { ...latest, roles: { ...latest.roles, [role]: ref } })
  })

  const [project, setProject] = useState('')
  const connect = useMutation({
    // Connecting a repository that already has a binding keeps its roles, crews
    // and authors: a PUT replaces the whole binding.
    mutationFn: ({ id, p }: { id: string; p: string }) => serial(async () => {
      const old = (await eeSetupApi.bindings()).bindings.find((b) => b.id === id)
      return eeSetupApi.putBinding(id, {
        forge: forgeId, project: p, roles: old?.roles ?? {}, crews: old?.crews ?? {},
        ...(old?.authors && Object.keys(old.authors).length ? { authors: old.authors } : {}),
      })
    }),
    onSuccess: (b) => {
      setBindingId(b.id)
      setProject('')
      void qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'repos'] })
    },
    onSettled: refresh,
  })
  const submitBinding = () => {
    const p = project.trim().replace(/^https?:\/\/[^/]+\//, '').replace(/\.git$/, '').replace(/\/+$/, '')
    if (!/^[A-Za-z0-9_.-]+(\/[A-Za-z0-9_.-]+)+$/.test(p) || (forge?.kind === 'github' && p.split('/').length !== 2)) {
      setProjectInvalid(forge?.kind === 'github' ? 'Enter owner/name, for example acme/factorycrew.' : 'Enter the project path, for example group/name.')
      return
    }
    setProjectInvalid(null)
    // The same project under an id made elsewhere (ee-config) keeps that id.
    const same = onForge.find((b) => b.project.toLowerCase() === p.toLowerCase())
    connect.mutate({ id: same?.id ?? (slug(p, 63) || 'repo'), p })
  }

  const crews = useQuery({
    queryKey: ['issue-radar-ee', 'crews', repoRef ? `${repoRef.host}/${repoRef.owner}/${repoRef.repo}` : ''],
    queryFn: () => issueRadarApi.crews(repoRef!),
    enabled: !!repoRef && !!binding?.connected,
  })
  const assignCrew = (crewId: string) => (ref: string) => serial(async () => {
    const latest = (await eeSetupApi.bindings()).bindings.find((b) => b.id === bindingId)
    if (!latest) throw new SetupApiError(404, 'binding_not_found', '')
    return eeSetupApi.putBinding(bindingId, {
      forge: latest.forge, project: latest.project, roles: latest.roles, crews: { ...latest.crews, [crewId]: ref },
      ...(latest.authors && Object.keys(latest.authors).length ? { authors: latest.authors } : {}),
    })
  })

  const verify = useMutation({
    mutationFn: (id: string) => eeSetupApi.verifyBinding(id),
    onSettled: () => { void qc.invalidateQueries({ queryKey: ACTING_AS }) },
  })
  const crewNames = new Map((crews.data?.crews ?? []).map((c) => [c.id, c.name]))
  const crewName = (id: string) => crewNames.get(id) ?? id
  const roleName = (role: string) => (role.startsWith('crew:') ? `crew ${crewName(role.slice(5))}` : role)
  const refKind = new Map(credentials.map((c) => [c.ref, c.kind]))
  /** An App's merge rights cannot be read with its own token: say that, not the generic fix. */
  const explain = (list: SetupProblem[], checks: RoleCheck[]) => list.map((p) => {
    const c = checks.find((x) => x.role === p.role)
    const app = (c?.ref && refKind.get(c.ref) === 'github-app') || !!c?.login?.endsWith('[bot]')
    return p.code === 'unverified' && app ? { ...p, code: 'unverified_app' } : p
  })

  const checkProblems = check.data?.problems ?? []
  const SHIM_CODES = ['shims_stale', 'shims_not_installed', 'shims_not_first', 'shims_not_first_in_login_shell', 'shims_other_gateway', 'shims_start_failed']
  const shimOk = !!shims.data?.installed && !!shims.data?.first_on_path
    && !checkProblems.some((p) => SHIM_CODES.includes(p.code))
  // A role set per repository (the binding's own reference, e.g. from ee-config) counts too.
  const rolesSet = !!forge && ROLE_ORDER.every((r) => forge.roles[r] || binding?.roles[r])
  const kindNow: ForgeKind = forge?.kind ?? kind
  const how = (step: HowToStep, line?: string) => <HowTo line={line} steps={stepHowTo(step, kindNow)} testId={`ee-howto-${step}`} summary="How does this work?" context={step} />
  const loadError = check.error || forges.error || creds.error || bindings.error
  const tokenOf = (ref: string | undefined) => (ref ? check.data?.roles.tokens?.find((t) => t.ref === ref && t.forge === forgeId) : undefined)
  const roleCard = (r: RoleName) => forge ? (
    <RoleAccount
      key={`${forgeId}-${r}`}
      forgeId={forgeId} forge={forge} role={r} label={roleGuide(forge.kind, r, forge.host).label}
      defaultRef={`${forgeId.slice(0, 40)}-${r}`} current={forge.roles[r]} credentials={credentials}
      onAssign={assignRole(r)} testId={`ee-role-${r}`} slot={`forge ${forgeId}: ${r}`}
      // The token this repository really uses: its own reference when it sets one.
      token={tokenOf(binding?.roles[r] || forge.roles[r])}
      override={binding?.roles[r] && binding.roles[r] !== forge.roles[r]
        ? `For ${binding.project} this role uses its own reference ${binding.roles[r]} (set per repository).` : undefined}
      perRepo={binding?.roles[r] ? { ref: binding.roles[r], project: binding.project } : undefined}
    />
  ) : null
  const roleCards = ROLE_ORDER.map(roleCard)
  // #688: which code host a warning is about, so its fix speaks that host's words.
  const warningKind = (w: SetupProblem): ForgeKind | undefined => {
    if (!w.where) {   // about the gateway: in the words of its one kind of code host, when it has one
      const kinds = new Set(Object.values(forgeMap).map((f) => f.kind))
      return kinds.size === 1 ? [...kinds][0] : undefined
    }
    if (w.where_kind === 'host') return Object.values(forgeMap).find((f) => f.host === w.where)?.kind
    // A path two code hosts hold names no one host: then the text names both (review of !735).
    const kinds = new Set((bindings.data?.bindings ?? []).filter((x) => x.project === w.where).map((x) => forgeMap[x.forge]?.kind))
    return kinds.size === 1 ? [...kinds][0] : undefined
  }

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 px-4 py-8" data-testid="ee-setup-page">
      <header className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-[22px] font-semibold text-text-strong">Set up Issue Radar EE</h1>
          <p className="text-[13px] text-muted">
            Every role gets its own login on the code host, so it shows who did what, crews never merge, and a merge
            happens only after a person approves. No admin rights needed: machine roles are group or project access
            tokens on GitLab and GitHub Apps on GitHub; you stay on your own account.
          </p>
        </div>
        <Btn onClick={() => void checkAgain()} data-testid="ee-setup-refresh"><RefreshCw className="lucide-inline" />Check again</Btn>
        {onDone && onForge.some((b) => b.connected) ? <Btn primary onClick={onDone} data-testid="ee-setup-done">Open the repository</Btn> : null}
      </header>
      {onSkip ? (
        <div className="rounded-lg border border-border bg-bg p-3 text-[12px] text-muted" data-testid="ee-setup-single-login">
          <div className="font-semibold text-text-strong">Single-login mode is degraded.</div>
          <HowTo
            line="Nothing is attributed to a role, a crew's approval cannot be told from yours, and the built-in merger stays off."
            steps={stepHowTo('single-login', kindNow)} testId="ee-howto-single-login" summary="What does that mean?" context="Single-login mode"
          />
          <button type="button" className="mt-1 text-[12px] text-muted underline" onClick={onSkip} data-testid="ee-setup-skip">
            Skip: use single-login mode (no separate accounts, no built-in merger)
          </button>
        </div>
      ) : null}
      <SetupErrorBox error={loadError} />

      <Section n={1} title="Check this gateway" state={check.data ? (check.data.ok && !check.data.warnings?.length ? 'done' : 'warn') : 'todo'} testId="ee-setup-check">
        {how('check')}
        {check.data ? (
          <>
            <div className="text-muted" data-testid="ee-setup-env">
              Kiro Crew {check.data.core.version} · app {check.data.app.version || 'not installed as an app'} · git {check.data.tools.git_version ?? 'missing'} ·
              glab {check.data.tools.glab ? 'found' : 'missing'} · gh {check.data.tools.gh ? 'found' : 'missing'}
            </div>
            {check.data.ok && !check.data.warnings?.length ? <div className="text-ok">Everything this page checks is in order.</div> : null}
            <ProblemList problems={checkProblems} testId="ee-setup-check-problems" shimDir={shims.data?.dir} />
            <CheckWarnings warnings={check.data.warnings ?? []} kindOf={warningKind} />
          </>
        ) : check.isLoading ? <div className="text-muted">Checking…</div> : null}
        <GatewayBlock onChanged={() => { void qc.invalidateQueries({ queryKey: [...KEY, 'check'] }) }} asExpected={check.data?.as_expected ?? []} />
      </Section>

      <Section n={2} title="Install the shims" state={shimOk ? 'done' : 'todo'} testId="ee-setup-shims">
        {how('shims', 'Small glab, gh and git programs that give each crew and step its own login, never yours.')}
        <div className="flex flex-wrap items-center gap-3">
          <Badge variant={shimOk ? 'ok' : 'warn'} data-testid="ee-shim-state">
            {!shims.data ? 'unknown' : !shims.data.available ? 'not in this build' : shimOk ? 'installed, first on PATH' : shims.data.installed ? 'installed, not first on PATH' : 'not installed'}
          </Badge>
          {shims.data?.dir ? <code className="text-[12px] text-muted">{shims.data.dir}</code> : null}
          <Btn onClick={() => installShims.mutate()} disabled={installShims.isPending || shims.data?.available === false} data-testid="ee-shims-install">
            {installShims.isPending ? 'Installing…' : shims.data?.installed ? 'Reinstall shims' : 'Install shims'}
          </Btn>
        </div>
        <SetupErrorBox error={installShims.error} />
      </Section>

      <Section n={3} title="Add the code host" state={forge ? 'done' : 'todo'} testId="ee-setup-forge">
        {forgeIds.length ? (
          <Field label="Code host" htmlFor="ee-forge-pick">
            <select id="ee-forge-pick" className="max-w-sm rounded-md border border-border bg-bg px-2 py-1 text-[13px] text-text" value={forgeId} onChange={(e) => { setForgeId(e.target.value); setBindingId('') }} data-testid="ee-forge-pick">
              {forgeIds.map((f) => <option key={f} value={f}>{forgeMap[f].kind === 'github' ? 'GitHub' : 'GitLab'} · {forgeMap[f].host}</option>)}
            </select>
          </Field>
        ) : <p>Where does the repository live?</p>}
        {how('forge')}
        {forgeIds.length && !addingForge ? (
          <button type="button" className="self-start text-[12px] text-muted underline" onClick={() => setAddingForge(true)} data-testid="ee-forge-add-another">
            Add another code host
          </button>
        ) : (
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex gap-3 text-[13px]" role="radiogroup" aria-label="Code host kind">
            {(['gitlab', 'github'] as const).map((k) => (
              <label key={k} className="flex items-center gap-1">
                <input type="radio" name="ee-forge-kind" checked={kind === k} onChange={() => setKind(k)} data-testid={`ee-forge-kind-${k}`} />
                {k === 'gitlab' ? 'GitLab' : 'GitHub (github.com)'}
              </label>
            ))}
          </div>
          {kind === 'gitlab' ? (
            <Field label="GitLab host" htmlFor="ee-forge-host">
              <Input id="ee-forge-host" placeholder="gitlab.example.com" value={host} onChange={(e) => setHost(e.target.value)} spellCheck={false} data-testid="ee-forge-host" />
            </Field>
          ) : null}
          <Btn onClick={submitForge} disabled={addForge.isPending} data-testid="ee-forge-save">Add</Btn>
        </div>
        )}
        {forgeInvalid ? <div className="text-danger" data-testid="ee-forge-invalid">{forgeInvalid}</div> : null}
        <SetupErrorBox error={addForge.error} host={triedHost} />
      </Section>

      <Section n={4} title="Give each role its own account" state={!forge ? 'todo' : rolesSet ? 'done' : 'warn'} testId="ee-setup-roles">
        {forge ? (
          <>
            <p>
              One login per role on {forge.host}: {forge.kind === 'gitlab' ? 'an access token' : 'a GitHub App'} for each machine
              role, your own token for you. {forge.kind === 'gitlab' ? 'Each card says how to get it.' : null}
            </p>
            {/* #688: on GitHub the repository's page makes the Apps in one pass; the cards come after it. */}
            {forge.kind === 'github' ? (
              // Your own token is no App and step 5 needs it: its card stays out of "I already have Apps" (review of !735).
              <GithubAppsFirst repoRef={binding?.connected ? repoRef : null} onOpen={onDone} own={roleCard('operator')}>
                {ROLE_ORDER.filter((r) => r !== 'operator').map(roleCard)}
              </GithubAppsFirst>
            ) : roleCards}
          </>
        ) : <p className="text-muted">Add the code host first.</p>}
      </Section>

      <Section n={5} title="Connect the repository" state={binding?.connected ? 'done' : 'todo'} testId="ee-setup-binding">
        {!forge ? <p className="text-muted">Add the code host first.</p> : (
          <>
            {onForge.length ? (
              <Field label="Repository" htmlFor="ee-binding-pick">
                <select id="ee-binding-pick" className="max-w-sm rounded-md border border-border bg-bg px-2 py-1 text-[13px] text-text" value={bindingId} onChange={(e) => setBindingId(e.target.value)} data-testid="ee-binding-pick">
                  {onForge.map((b) => <option key={b.id} value={b.id}>{b.project}{b.connected ? '' : ' (not connected)'}</option>)}
                </select>
              </Field>
            ) : null}
            {how('repository')}
            {!forge.roles.operator ? <p>The repository is read with your operator account, so add that one in step 4 first.</p> : null}
            <div className="flex flex-wrap items-end gap-3">
              <Field label={forge.kind === 'github' ? 'Repository (owner/name)' : 'Project path'} htmlFor="ee-binding-project">
                <Input id="ee-binding-project" placeholder={forge.kind === 'github' ? 'acme/factorycrew' : 'group/name'} value={project} onChange={(e) => setProject(e.target.value)} spellCheck={false} data-testid="ee-binding-project" />
              </Field>
              <Btn onClick={submitBinding} disabled={connect.isPending || !forge.roles.operator} data-testid="ee-binding-save">
                {connect.isPending ? 'Connecting…' : 'Connect'}
              </Btn>
            </div>
            {projectInvalid ? <div className="text-danger" data-testid="ee-binding-invalid">{projectInvalid}</div> : null}
            <SetupErrorBox error={connect.error} host={forge.host} />
          </>
        )}
      </Section>

      <Section n={6} title="Crew accounts" state={!binding ? 'todo' : Object.keys(binding.crews).length ? 'done' : 'warn'} testId="ee-setup-crews">
        {!binding || !forge ? <p className="text-muted">Connect the repository first.</p> : (
          <>
            {how('crews', 'Each crew writes code under its own login; a crew without one is refused, never run as you.')}
            {crews.data?.crews.length ? crews.data.crews.map((c) => (
              <RoleAccount
                key={`${binding.id}-${c.id}`}
                forgeId={forgeId} forge={forge} role="crew" label={`Crew ${c.name}`}
                defaultRef={`${forgeId.slice(0, 30)}-crew-${slug(c.name, 20) || slug(c.id, 20)}`}
                current={binding.crews[c.id]} credentials={credentials}
                onAssign={assignCrew(c.id)} testId={`ee-crew-${c.id}`} slot={`binding ${binding.id}: crew ${c.id}`} token={tokenOf(binding.crews[c.id])}
              />
            )) : <p className="text-muted" data-testid="ee-setup-no-crews">No crews in this repository yet.</p>}
          </>
        )}
      </Section>

      <Section n={7} title="Verify" state={verify.data ? (verify.data.ok ? 'done' : 'warn') : 'todo'} testId="ee-setup-verify">
        {how('verify', 'Signs in as every role and checks its rights: crews below Maintainer, the merger able to merge, no two roles on one login.')}
        <div><Btn primary onClick={() => binding && verify.mutate(binding.id)} disabled={!binding || verify.isPending} data-testid="ee-verify-run">{verify.isPending ? 'Verifying…' : 'Verify the repository'}</Btn></div>
        {binding && forge ? (
          <ForgeGatePanel
            kind={forge.kind}
            gate={verify.data?.binding === binding.id && verify.data.forge_gate
              ? verify.data.forge_gate : check.data?.roles.forge_gates?.find((g) => g.binding === binding.id)}
          />
        ) : null}
        {verify.data && forge ? (
          <>
            {verify.data.ok ? <div className="text-ok" data-testid="ee-verify-ok">Every role checks out.</div> : null}
            <VerifyTable checks={verify.data.roles} kind={forge.kind} roleName={roleName} />
            <ProblemList problems={explain(verify.data.problems, verify.data.roles)} host={forge.host} testId="ee-verify-problems" roleName={roleName} />
            {verify.data.warnings.length ? <div className="text-[12px] font-semibold text-muted">Warnings</div> : null}
            <ProblemList problems={explain(verify.data.warnings, verify.data.roles)} host={forge.host} testId="ee-verify-warnings" roleName={roleName} />
          </>
        ) : null}
        <SetupErrorBox error={verify.error} host={forge?.host} />
      </Section>

      <Section n={8} title="Who acts as whom" state={repoRef && binding?.connected ? 'done' : 'todo'} testId="ee-setup-acting">
        {how('acting')}
        {repoRef && binding?.connected ? <ActingAsSummary repoRef={repoRef} crewName={crewName} /> : <p className="text-muted">Connect the repository first.</p>}
      </Section>

      <Section n={9} title="Background jobs" state="todo" testId="ee-setup-steps">
        {how('steps')}
        <StepsPanel />
      </Section>
    </div>
  )
}

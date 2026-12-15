/**
 * EE: the "Connect a repository" dialog. It connects a repository together with
 * the accounts Issue Radar EE works under (`POST /repos/connect`), where the
 * upstream dialog (`ConnectRepoModal`, no longer mounted in EE) only added the
 * repository to the list.
 *
 * What it shows comes from `POST /repos/connect/preview` for the typed address:
 *   - no account for that code host yet: a field for the person's own access token;
 *   - accounts already set up: the list of them, each marked as reaching this
 *     repository or not, and no token field. The person's own row is marked only
 *     when the gateway read the repository with their stored token (#679); when
 *     that token cannot see it, the dialog says so and asks for a token that can;
 *   - a GitLab address that is not allowed yet: "Allow this address", and Connect
 *     stays off until it is allowed.
 *
 * The access token: typed into a password field that React does not control, read
 * once when Connect is pressed and cleared in the same step, sent in one request
 * body. It is never in component state, a URL, browser storage, a query cache or a
 * log.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import { AlertTriangle, Check, RefreshCw, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'

import { fetchDashboardConfig } from '../../../api/dashboardConfigQuery'
import Clickable from '../../../components/Clickable'
import GithubLogo from '../../../components/icons/GithubLogo'
import GitlabLogo from '../../../components/icons/GitlabLogo'
import SimpleSelect from '../../../components/SimpleSelect'
import { useDialogFocusTrap } from '../../../hooks/useDialogFocusTrap'
import { SetupApiError } from '../api'
import { EXPANDED_CARD, gitlabHostOptions, parseRepoRef, withSchemeIfHostLike } from '../ConnectPanel'
import { useIssueRadar } from '../context'
import { patchUiState } from '../lib/format'
import type { ActiveRepo } from '../lib/types'
import { eeConnectApi, type ConnectPreview, type ConnectPreviewRole } from './connectApi'
import ConnectError, { ROW_BUTTON } from './ConnectError'
import { ALLOW_BY_HAND, allowByHandWithoutCommand, allowHostCommand, connectTokenSource, tokenNotReached, type ConnectErrorAction } from './setupCopy'
import type { ForgeKind } from './setupTypes'

const PROVIDERS: { id: ForgeKind; label: string; icon: ReactNode }[] = [
  { id: 'github', label: 'GitHub', icon: <GithubLogo size={18} /> },
  { id: 'gitlab', label: 'GitLab', icon: <GitlabLogo size={18} /> },
]
const ROLE_LABEL: Record<string, string> = { automation: 'Automation', triager: 'Triager', merger: 'Merger' }
const LABEL = 'text-[11px] font-semibold text-muted uppercase tracking-[.08em] opacity-70'
const FIELD = 'w-full box-border text-[12.5px] px-3 py-2 rounded-md bg-bg text-text border border-border font-mono'
/** Below this card width the two columns stack (the same limit as upstream's panel). */
const STACK_BELOW_PX = 640
const PREVIEW_DELAY_MS = 350

export interface ConnectTarget {
  host: string
  /** `group/sub/name`. */
  project: string
  /** The canonical address sent to the gateway: no `.git`, no trailing slash. */
  url: string
  repo: ActiveRepo
}

/** The host the typed text names, or null for a bare `group/name`. */
function typedHost(text: string): string | null {
  const t = withSchemeIfHostLike(text)
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(t)) return null
  try {
    const u = new URL(t)
    const name = u.hostname.toLowerCase().replace(/\.+$/, '').replace(/^www\.(github|gitlab)\.com$/, '$1.com')
    return u.port ? `${name}:${u.port}` : name
  } catch {
    return null
  }
}

/** What the typed text addresses on *kind*, or null while it is not a repository
 * address. A bare `group/name` is read on *selectedHost*. Pure, so it is tested. */
export function connectTarget(text: string, kind: ForgeKind, selectedHost: string): ConnectTarget | null {
  // Only web addresses: an `ssh://` or `http://` one would silently become another address.
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(text.trim()) && !/^https:\/\//i.test(text.trim())) return null
  const host = kind === 'github' ? 'github.com' : typedHost(text) ?? selectedHost
  if (!host) return null
  const ref = parseRepoRef(text, kind, host)
  if (!ref) return null
  const project = `${ref.owner}/${ref.repo}`
  return { host, project, url: `https://${host}/${project}`, repo: { ...ref, provider: kind, host } }
}

/** A failed call as the dialog keeps it. *token* is cut out of the reason. */
function failure(e: unknown, token: string): Failure {
  const code = e instanceof SetupApiError ? e.code : ''
  const raw = e instanceof SetupApiError ? (code && e.message === code ? '' : e.message) : e instanceof Error ? e.message : String(e)
  return { code, message: token ? raw.split(token).join('•••') : raw, status: e instanceof SetupApiError ? e.status : 0 }
}

interface Failure { code: string; message: string; status: number }

/** The gateway has no `POST /forges/allow-host` (an older build): the dashboard's
 * own 404 (`not found`) or a 405, never an answer that carries a code of the route. */
function allowRouteAbsent(e: unknown): boolean {
  return e instanceof SetupApiError && (e.status === 404 || e.status === 405) && (e.code === '' || e.code === 'not found')
}

function count(n: number): string {
  return ['No', 'One', 'Two', 'Three', 'Four'][n] ?? String(n)
}

/** What a row of the "already set up" list says after the login. */
export function roleNote(r: ConnectPreviewRole): string {
  if (r.scope === 'unknown') return 'could not be checked'
  if (!r.reaches) {
    if (r.scope === 'app') return 'not installed here'
    return r.scoped_to ? `${r.scoped_to} only` : 'does not reach this repository'
  }
  return { group: 'group token', project: 'project token', app: 'GitHub App', user: 'personal token' }[r.scope] ?? ''
}

/** The sentence about the accounts that do not reach the repository, or '' when all do. */
export function unreachedText(roles: ConnectPreviewRole[]): string {
  const out = roles.filter((r) => !r.reaches && r.scope !== 'unknown')
  if (!out.length) return ''
  const one = out.length === 1
  const n = `${count(out.length)} ${one ? 'account' : 'accounts'}`
  if (out.every((r) => r.scope === 'app')) {
    return `${n} ${one ? 'is a GitHub App that is' : 'are GitHub Apps that are'} not installed on this repository. You install ${one ? 'it' : 'them'} on it after connecting.`
  }
  const scope = out[0].scope
  const owner = out[0].scoped_to
  if ((scope === 'project' || scope === 'group') && owner && out.every((r) => r.scope === scope && r.scoped_to === owner)) {
    return `${n} ${one ? `is a ${scope} token` : `are ${scope} tokens`} of ${owner} and ${one ? 'does' : 'do'} not reach this repository. You add tokens for it after connecting.`
  }
  return `${n} ${one ? 'does' : 'do'} not reach this repository. You add accounts for it after connecting.`
}

/** The sentence under a list where every account reaches the repository. */
export function reusedText(roles: ConnectPreviewRole[]): string {
  if (!roles.length) return ''
  if (roles.every((r) => r.scope === 'app')) return 'These GitHub Apps are installed on this repository too.'
  const group = roles[0].scoped_to
  if (group && roles.every((r) => r.scope === 'group' && r.scoped_to === group)) {
    return `These accounts belong to the group ${group}, so they reach this repository too.`
  }
  return 'These accounts reach this repository too.'
}

/** #679: the code host the dialog opens on before an address is typed (a typed
 * address picks its own, `typeUrl`). The repositories already connected decide
 * when they are all on one; with none, a gateway that lists a GitLab address of
 * its own opens on GitLab, any other on GitHub. Pure, so it is tested. */
export function openingKind(knownHosts: string[], configuredGitlab: readonly unknown[] | undefined): ForgeKind {
  if (knownHosts.length) return knownHosts.every((h) => h === 'github.com') ? 'github' : 'gitlab'
  return gitlabHostOptions(configuredGitlab).some((h) => h !== 'gitlab.com') ? 'gitlab' : 'github'
}

/** #679: what the person's own row says, from the read with their stored token. */
export function operatorNote(reaches: boolean | null | undefined, notCarried = false): string | undefined {
  if (notCarried) return 'left off this gateway'
  if (reaches === true) return undefined
  return reaches === false ? 'does not reach this repository' : 'could not be checked; Connect checks it again'
}

function AccountRow({ ok, label, login, note }: { ok: boolean; label: string; login: string; note?: string }) {
  return (
    <li className="flex items-center gap-2.5 px-2.5 h-8 flex-shrink-0 rounded-md border border-border" data-testid={`ee-connect-account-${label.toLowerCase()}`}>
      {ok
        ? <Check size={14} className="flex-shrink-0 text-ok" role="img" aria-label="reaches this repository" />
        : <AlertTriangle size={14} className="flex-shrink-0 text-warn" role="img" aria-label="warning" />}
      <span className="w-[92px] flex-shrink-0 text-[12.5px] text-muted">{label}</span>
      <span className="flex-1 min-w-0 text-[12.5px] text-text truncate font-mono" title={login}>{login}</span>
      {note ? <span className="min-w-0 truncate text-[11.5px] text-muted" title={note}>{note}</span> : null}
    </li>
  )
}

export default function EeConnectDialog({ first = false, knownHosts = [], connected = [], onConnected, onOpenRepo, onClose, onPending }: {
  /** No repository is connected yet: ask for the person's token before any preview. */
  first?: boolean
  /** Hosts of the repositories already connected (for the wording of the token hint). */
  knownHosts?: string[]
  /** #679: the repositories already connected, `{host, project}`: a token that replaces
   * the stored one on a host must reach them too. */
  connected?: { host: string; project: string }[]
  onConnected: (repo: ActiveRepo) => void
  /** "Open <repository>" on a repository that is already connected. */
  onOpenRepo?: (repo: ActiveRepo) => void
  onClose: () => void
  /** Told while a connect is under way, so the host can hold what would unmount the dialog. */
  onPending?: (pending: boolean) => void
}) {
  const qc = useQueryClient()
  // Null until the person picks a code host or types an address with one (#679).
  const [kindPicked, setKind] = useState<ForgeKind | null>(null)
  const [url, setUrl] = useState('')
  const [pickedHost, setPickedHost] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<Failure | null>(null)
  const [allowing, setAllowing] = useState(false)
  /** The host that is allowed only after a restart. */
  const [restartFor, setRestartFor] = useState('')
  /** This gateway cannot allow an address from the page: the row shows the terminal command. */
  const [routeMissing, setRouteMissing] = useState(false)
  /** The host "Allow this address" was pressed for when no preview could be read. */
  const [manualFor, setManualFor] = useState('')
  /** What the last "Check again" found, said in the row. */
  const [checkNote, setCheckNote] = useState('')
  const [replaceToken, setReplaceToken] = useState(false)
  /** Whether the token field holds something. The value itself stays in the DOM field. */
  const [hasToken, setHasToken] = useState(false)
  /** #389: the host whose answer was its sign-in page, so the proxy field is shown for it. */
  const [proxyFor, setProxyFor] = useState('')
  /** The address of the local sign-in proxy, as typed. Not a secret. */
  const [proxy, setProxy] = useState('')
  const tokenRef = useRef<HTMLInputElement>(null)
  const busy = useRef(false)
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])

  const dashCfg = useQuery<{ gitlab_hosts?: unknown[] }>({ queryKey: ['dashboardConfig'], queryFn: fetchDashboardConfig, staleTime: 30_000 })
  const allowedHosts = useMemo(() => gitlabHostOptions(dashCfg.data?.gitlab_hosts), [dashCfg.data?.gitlab_hosts])
  const kind = kindPicked ?? openingKind(knownHosts, dashCfg.data?.gitlab_hosts)
  const selectedHost = pickedHost || allowedHosts[0]
  const target = useMemo(() => connectTarget(url, kind, selectedHost), [url, kind, selectedHost])
  const host = kind === 'github' ? 'github.com' : target?.host ?? typedHost(url) ?? selectedHost
  const hostOptions = allowedHosts.includes(host) ? allowedHosts : [host, ...allowedHosts]

  // The preview follows the typed address after a short pause, not every keystroke.
  const [previewUrl, setPreviewUrl] = useState('')
  useEffect(() => {
    const next = target?.url ?? ''
    if (!next) { setPreviewUrl(''); return }
    const t = setTimeout(() => setPreviewUrl(next), PREVIEW_DELAY_MS)
    return () => clearTimeout(t)
  }, [target?.url])
  const previewQuery = useQuery<ConnectPreview>({
    queryKey: ['issue-radar-ee', 'connect-preview', previewUrl],
    queryFn: () => eeConnectApi.preview(previewUrl),
    enabled: !!previewUrl,
    retry: false,
    staleTime: 0,
    gcTime: 0,
  })
  const current = !!target && previewUrl === target.url
  const preview = current ? previewQuery.data : undefined
  const previewFailed = current && previewQuery.isError
  const previewing = !!target && (!current || previewQuery.isFetching)

  const needsAllow = kind === 'gitlab' && !!preview && !preview.host_allowed
  const needsRestart = !!restartFor && restartFor === host
  const allowByHand = kind === 'gitlab' && routeMissing && !needsRestart && (needsAllow || (manualFor === host && !preview))
  // The hosts as the settings hold them, so the command keeps every one of them.
  const listedHosts = dashCfg.isSuccess ? (dashCfg.data?.gitlab_hosts ?? []).filter((h): h is string => typeof h === 'string') : null
  const allowCommand = allowByHand && listedHosts ? allowHostCommand(host, listedHosts) : null
  const alreadyConnected = !!preview?.already_connected
  // Whether this code host still needs the person's token. The last answer for the
  // same host is kept while the next preview is read, so the token field (and what
  // is typed in it) does not vanish on every edit of the address.
  const [known, setKnown] = useState<{ host: string; noAccount: boolean } | null>(null)
  useEffect(() => { if (preview) setKnown({ host: preview.host, noAccount: !preview.operator }) }, [preview])
  const noAccount = preview ? !preview.operator : known && known.host === host ? known.noAccount : first
  // #679: the stored token was read against this repository and cannot see it.
  const unreachedBy = preview?.operator && !preview.operator.not_carried && !preview.already_connected && preview.operator.reaches === false ? preview.operator : null
  const showToken = noAccount || replaceToken || !!unreachedBy
  const otherHost = knownHosts.find((h) => h !== host)
  const roles = preview?.roles ?? []
  const showAccounts = !!preview && !error && !alreadyConnected && (!!preview.operator || roles.length > 0)
  const allReused = roles.every((r) => r.reaches && r.scope !== 'unknown') && (!preview?.operator || preview.operator.reaches === true)
  const showProxy = kind === 'gitlab' && !!proxyFor && proxyFor === host
  const canConnect = !!target && !pending && !previewing && !needsAllow && !needsRestart && !alreadyConnected && (!showToken || hasToken)
    && (!showProxy || proxy.trim() !== '')

  useEffect(() => { if (!showToken) setHasToken(false) }, [showToken])
  useEffect(() => { onPending?.(pending) }, [pending, onPending])
  // A token belongs to one code host: it is dropped when the address moves to another.
  const tokenHost = useRef(host)
  useEffect(() => {
    if (tokenHost.current === host) return
    tokenHost.current = host
    if (tokenRef.current) tokenRef.current.value = ''
    setHasToken(false)
    // So is the proxy address: it reaches one code host.
    setProxyFor('')
    setProxy('')
  }, [host])

  const edited = () => { setError(null); setReplaceToken(false) }
  const clearToken = () => {
    if (tokenRef.current) tokenRef.current.value = ''
    setHasToken(false)
  }

  const submit = useCallback(async () => {
    if (busy.current || !canConnect || !target) return
    busy.current = true
    // Read once and clear at once: from here the token exists only in the request.
    const token = tokenRef.current?.value.trim() ?? ''
    if (tokenRef.current) tokenRef.current.value = ''
    setHasToken(false)
    setError(null)
    setPending(true)
    let repo: ActiveRepo | null = null
    try {
      const answer = showProxy
        ? await eeConnectApi.connect(target.url, token || undefined, proxy.trim())
        : await eeConnectApi.connect(target.url, token || undefined)
      repo = answer.repo?.owner && answer.repo?.repo ? { ...target.repo, ...answer.repo } : target.repo
    } catch (e) {
      // Should a reason ever repeat the token, it is not shown or kept.
      if (alive.current) {
        setError(failure(e, token))
        // The code host answered with its sign-in: from here the window asks for the proxy.
        if (e instanceof SetupApiError && e.code === 'sign_in_page') {
          setProxyFor(target.host)
          setTimeout(() => {
            // Into view as well: the dialog's body scrolls.
            const field = document.getElementById('ee-connect-proxy')
            field?.focus({ preventScroll: true })
            field?.scrollIntoView?.({ block: 'nearest' })
          }, 0)
        }
      }
    } finally {
      busy.current = false
      if (alive.current) setPending(false)
    }
    if (!repo) return
    void qc.invalidateQueries({ queryKey: ['issue-radar-ee'] })
    // Unmounted meanwhile: the repository is connected and listed, nothing is opened.
    if (alive.current) onConnected(repo)
  }, [canConnect, target, qc, onConnected, showProxy, proxy])

  const allow = async () => {
    if (allowing || !host) return
    setAllowing(true)
    try {
      const answer = await eeConnectApi.allowHost(host)
      if (!alive.current) return
      setError(null)
      if (answer.restart_required) setRestartFor(host)
      void qc.invalidateQueries({ queryKey: ['dashboardConfig'] })
      await qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'connect-preview'] })
    } catch (e) {
      if (!alive.current) return
      if (e instanceof SetupApiError && e.code === 'restart_required') { setError(null); setRestartFor(host) }
      else if (allowRouteAbsent(e)) {
        setError(null)
        setRouteMissing(true)
        setManualFor(host)
        setCheckNote('')
        // The command is built from the list as it is now.
        void qc.invalidateQueries({ queryKey: ['dashboardConfig'] })
      }
      else setError(failure(e, ''))
    } finally {
      if (alive.current) setAllowing(false)
    }
  }

  /** After the person allowed the address in a terminal: read the allowlist and the preview again. */
  const checkAgain = async () => {
    if (allowing) return
    setAllowing(true)
    setCheckNote('')
    try {
      await qc.invalidateQueries({ queryKey: ['dashboardConfig'] })
      const answer = await previewQuery.refetch()
      if (!alive.current) return
      if (answer.isError) setCheckNote('Kiro Crew is not answering yet. Try again in a moment.')
      else if (answer.data && !answer.data.host_allowed) setCheckNote('Not allowed yet.')
      // Allowed: the row goes away, so the focus moves to the address field.
      else document.getElementById('ee-connect-url')?.focus({ preventScroll: true })
    } finally {
      if (alive.current) setAllowing(false)
    }
  }

  const onErrorAction = (action: ConnectErrorAction) => {
    // A try that needs the token again goes to the token field first.
    if (action === 'retry') { if (showToken && !hasToken) tokenRef.current?.focus(); else void submit() }
    if (action === 'allow-host') void allow()
    if (action === 'open-repo' && target) (onOpenRepo ?? onConnected)(target.repo)
    if (action === 'replace-token') {
      setReplaceToken(true)
      // The field is rendered by this state change; focus it once it exists.
      setTimeout(() => tokenRef.current?.focus(), 0)
    }
  }

  const pickKind = (next: ForgeKind) => {
    if (next === kind || pending) return
    setKind(next)
    // An address that names a host belongs to the other code host; a bare
    // `group/name` reads the same on both and is kept.
    if (typedHost(url)) setUrl('')
    clearToken()
    edited()
  }
  const pickHost = (next: string) => {
    if (pending) return
    setPickedHost(next)
    if (typedHost(url)) setUrl(target ? `https://${next}/${target.project}` : '')
    edited()
  }
  const typeUrl = (typed: string) => {
    // `https://name:secret@host/…`: the part before @ is a credential, not the address.
    const text = typed.replace(/^(\s*[a-z][a-z0-9+.-]*:\/\/)[^/@\s]*@/i, '$1')
    setUrl(text)
    // The code host it opened on is kept from the first key on (#679): a dashboard setting
    // read later must not switch it under what is typed.
    if (kindPicked === null) setKind(kind)
    const h = typedHost(text)
    // A pasted address picks its own code host.
    if (h === 'github.com' && kind !== 'github') { setKind('github'); clearToken() }
    if (h && h !== 'github.com' && kind !== 'gitlab') { setKind('gitlab'); clearToken() }
    edited()
  }

  // Closing only unmounts the dialog: it would not stop a connect that is under way.
  const requestClose = useCallback(() => { if (!pending) onClose() }, [pending, onClose])
  const dialogRef = useRef<HTMLDivElement>(null)
  useDialogFocusTrap(dialogRef, requestClose)
  // Start in the address field, not on the close button.
  useEffect(() => { document.getElementById('ee-connect-url')?.focus({ preventScroll: true }) }, [])

  const bodyRef = useRef<HTMLDivElement>(null)
  const [stacked, setStacked] = useState(false)
  useEffect(() => {
    const el = bodyRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(() => setStacked(el.clientWidth > 0 && el.clientWidth < STACK_BELOW_PX))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const stored = 'Stored on this computer only. Never shown again.'
  const tokenHint = noAccount && otherHost
    ? `Tokens from ${otherHost} do not work here. ${stored}`
    : `${connectTokenSource(kind)} ${stored}`
  const unreachedSaid = unreachedBy && target
    ? tokenNotReached(host, target.project, unreachedBy.login, connected.filter((c) => c.host === host && c.project.toLowerCase() !== target.project.toLowerCase()).map((c) => c.project))
    : ''
  const unreached = showAccounts ? unreachedText(roles) : ''
  const footnote = error || alreadyConnected || unreachedBy ? ''
    : noAccount
      ? otherHost
        ? 'Automation, triager and merger accounts for this address are added after connecting.'
        : 'After connecting you add the accounts crews and the merger work under.'
      : unreached
  const errorContext = { kind, host, project: target?.project ?? url.trim(), login: preview?.operator?.login ?? undefined, status: error?.status, message: error?.message }

  return (
    <AnimatePresence>
      <div className="absolute inset-0 z-50 flex items-center justify-center p-3" data-testid="ee-connect-dialog">
        <Clickable className="absolute inset-0 bg-bg/50 backdrop-blur-xs" onClick={requestClose} aria-label="Close the connect dialog" />
        <motion.div
          ref={dialogRef}
          role="dialog"
          aria-modal="true"
          aria-label="Connect a repository"
          tabIndex={-1}
          initial={{ opacity: 0, y: 8, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 8, scale: 0.98 }}
          transition={{ duration: 0.18, ease: 'easeOut' }}
          className={`relative border border-border rounded-[14px] bg-card flex flex-col items-center justify-between p-10 shadow-2xl outline-hidden ${EXPANDED_CARD}`}
          onKeyDown={(e) => e.stopPropagation()}
        >
          <button
            type="button"
            onClick={requestClose}
            disabled={pending}
            aria-label="Close"
            className="absolute top-3 right-3 p-1.5 rounded-md text-muted hover:text-text hover:bg-bg-hover cursor-pointer bg-transparent border-0 disabled:opacity-30 disabled:cursor-default"
          >
            <X size={16} />
          </button>

          <div className="flex-1 min-h-0 overflow-y-auto flex flex-col items-center gap-3.5 w-full justify-start">
            <div className="flex flex-col w-full text-left gap-4 flex-1 min-h-0">
              <div className="text-center flex-shrink-0">
                <div className="text-[20px] font-bold text-text tracking-[-0.2px]">Connect a repository</div>
                <div className="text-[13.5px] text-muted leading-[1.7] mt-1.5">Issues and {kind === 'github' ? 'pull requests' : 'merge requests'} of this repository go through Issue Radar EE.</div>
              </div>

              <div ref={bodyRef} className={`flex flex-1 min-h-0 ${stacked ? 'flex-col gap-4 overflow-y-auto' : 'gap-5'}`}>
                <div className={`w-full max-w-[200px] flex flex-col gap-1.5 ${stacked ? 'flex-shrink-0' : 'min-w-[180px] self-start'}`}>
                  {PROVIDERS.map((p) => {
                    const selected = p.id === kind
                    return (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => pickKind(p.id)}
                        aria-pressed={selected}
                        disabled={pending}
                        className={`w-full flex items-center gap-3 px-3 h-10 flex-shrink-0 rounded-md border text-left cursor-pointer transition-colors ${
                          selected ? 'border-accent bg-accent-subtle' : 'border-border bg-transparent hover:bg-bg-hover'
                        }`}
                      >
                        <span className={`flex-shrink-0 w-[18px] flex justify-center ${selected ? 'text-accent' : 'text-text'}`}>{p.icon}</span>
                        <span className="flex-1 min-w-0 text-center text-[13px] font-semibold text-text truncate">{p.label}</span>
                        <span className="flex-shrink-0 w-[18px] flex justify-center">{selected && <Check size={14} className="text-accent" />}</span>
                      </button>
                    )
                  })}
                </div>

                <div className={`flex-1 min-w-0 flex flex-col gap-3 ${stacked ? 'border-t border-border pt-4 min-h-[220px]' : 'min-h-0 border-l border-border pl-5 overflow-y-auto'}`}>
                  {kind === 'gitlab' ? (
                    <div className="flex flex-col gap-1 flex-shrink-0">
                      <span aria-hidden="true" className={LABEL}>GitLab address</span>
                      <SimpleSelect aria-label="GitLab address" options={hostOptions} value={host} onChange={pickHost} className="w-full" />
                    </div>
                  ) : null}

                  {needsAllow || needsRestart || allowByHand ? (
                    <div className="flex items-center gap-2.5 px-2.5 py-2 flex-shrink-0 rounded-md border border-border" role="status" data-testid="ee-connect-allow">
                      <AlertTriangle size={14} className="flex-shrink-0 text-warn" aria-hidden="true" />
                      {allowByHand ? (
                        // This gateway cannot allow an address from the page: the person does it in a terminal.
                        <span className="flex-1 min-w-0 flex flex-col gap-1 text-[12.5px] text-text">
                          <span>{allowCommand ? ALLOW_BY_HAND : allowByHandWithoutCommand(host)}</span>
                          {allowCommand ? (
                            <code tabIndex={0} aria-label="Command that allows this address" className="select-all break-all font-mono text-[11.5px] text-muted" data-testid="ee-connect-allow-command">{allowCommand}</code>
                          ) : null}
                          {checkNote ? <span className="text-muted">{checkNote}</span> : null}
                        </span>
                      ) : (
                        <span className="flex-1 min-w-0 text-[12.5px] text-text">
                          {needsRestart
                            ? 'This address is allowed now. Restart Kiro Crew to finish, then connect.'
                            : 'This address is new. Issue Radar EE only talks to addresses you allow.'}
                        </span>
                      )}
                      {needsRestart ? null : allowByHand ? (
                        <button type="button" className={ROW_BUTTON} onClick={() => void checkAgain()} disabled={allowing || pending}>Check again</button>
                      ) : (
                        <button type="button" className={ROW_BUTTON} onClick={() => void allow()} disabled={allowing || pending}>Allow this address</button>
                      )}
                    </div>
                  ) : null}

                  <div className="flex flex-col gap-1 flex-shrink-0">
                    <label htmlFor="ee-connect-url" className={LABEL}>Repository address</label>
                    <input
                      id="ee-connect-url"
                      type="text"
                      value={url}
                      onChange={(e) => typeUrl(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) void submit() }}
                      // Kept as typed while connecting (read-only, not greyed out).
                      readOnly={pending}
                      spellCheck={false}
                      autoComplete="off"
                      placeholder={`https://${host}/${kind === 'github' ? 'owner/repository' : 'group/project'}`}
                      aria-describedby={url.trim() && !target ? 'ee-connect-url-hint' : undefined}
                      className={FIELD}
                    />
                    {url.trim() && !target ? (
                      <span id="ee-connect-url-hint" className="text-[11.5px] text-muted leading-[1.6]">
                        Type the repository's web address, for example https://{host}/{kind === 'github' ? 'owner/repository' : 'group/project'}.
                      </span>
                    ) : null}
                  </div>

                  {showProxy ? (
                    <div className="flex flex-col gap-1 flex-shrink-0">
                      <label htmlFor="ee-connect-proxy" className={LABEL}>Local sign-in proxy</label>
                      <input
                        id="ee-connect-proxy"
                        value={proxy}
                        onChange={(e) => { setProxy(e.target.value); setError(null) }}
                        onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) void submit() }}
                        readOnly={pending}
                        spellCheck={false}
                        autoComplete="off"
                        inputMode="url"
                        aria-describedby="ee-connect-proxy-hint"
                        placeholder="http://127.0.0.1:9000"
                        className={FIELD}
                      />
                      <span id="ee-connect-proxy-hint" className="text-[11.5px] text-muted leading-[1.6]">
                        The address of the program on this computer that signs you in to {host}. Your token goes to {host} through it.
                      </span>
                    </div>
                  ) : null}

                  {unreachedSaid && !error ? (
                    <div className="flex items-start gap-2.5 px-2.5 py-2 flex-shrink-0 rounded-md border border-border" role="status" data-testid="ee-connect-not-reached">
                      <AlertTriangle size={14} className="flex-shrink-0 mt-[3px] text-warn" aria-hidden="true" />
                      <span className="flex-1 min-w-0 text-[12.5px] text-text leading-[1.6]">{unreachedSaid}</span>
                    </div>
                  ) : null}

                  {showToken ? (
                    <div className="flex flex-col gap-1 flex-shrink-0">
                      <label htmlFor="ee-connect-token" className={LABEL}>{noAccount && otherHost ? 'Your access token on this address' : 'Your access token'}</label>
                      <input
                        id="ee-connect-token"
                        ref={tokenRef}
                        type="password"
                        onChange={(e) => setHasToken(e.target.value.trim() !== '')}
                        onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) void submit() }}
                        readOnly={pending}
                        autoComplete="new-password"
                        data-1p-ignore=""
                        data-lpignore="true"
                        data-bwignore=""
                        spellCheck={false}
                        aria-describedby="ee-connect-token-hint"
                        placeholder={error ? 'Paste the token again' : 'Paste your personal access token'}
                        className={FIELD}
                      />
                      <span id="ee-connect-token-hint" className="text-[11.5px] text-muted leading-[1.6]">{tokenHint}</span>
                    </div>
                  ) : null}

                  {showAccounts && preview ? (
                    <div className="flex flex-col gap-1.5">
                      <span id="ee-connect-accounts" className={LABEL}>
                        {allReused ? `Already set up for ${preview.host}, reused` : `Already set up for ${preview.host}`}
                      </span>
                      <ul aria-labelledby="ee-connect-accounts" className="m-0 p-0 list-none flex flex-col gap-1.5">
                        {preview.operator ? <AccountRow ok={preview.operator.reaches === true} label="You" login={preview.operator.login || '—'} note={operatorNote(preview.operator.reaches, !!preview.operator.not_carried)} /> : null}
                        {roles.map((r, i) => (
                          <AccountRow key={`${r.role}-${i}`} ok={r.reaches && r.scope !== 'unknown'} label={ROLE_LABEL[r.role] ?? r.role} login={r.login || '—'} note={roleNote(r)} />
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {pending && target ? (
                    <p role="status" className="m-0 text-xs text-text flex-shrink-0">
                      Reading {target.project}{preview?.operator ? ` as ${preview.operator.login}` : ''}…
                    </p>
                  ) : showAccounts && allReused && roles.length ? (
                    <p className="m-0 text-xs text-muted flex-shrink-0">{reusedText(roles)}</p>
                  ) : null}
                </div>
              </div>

              {error ? (
                <ConnectError code={error.code} message={error.message} context={errorContext} onAction={onErrorAction} busy={allowing || pending} />
              ) : alreadyConnected ? (
                <ConnectError code="already_connected" context={errorContext} onAction={onErrorAction} />
              ) : previewFailed && !preview && !pending && !allowByHand ? (
                <p role="status" className="m-0 text-xs text-muted flex-shrink-0">The accounts for this address could not be read. You can still connect.</p>
              ) : null}
            </div>
          </div>

          <div className="flex items-center justify-end w-full pt-3 min-h-[34px] flex-shrink-0">
            {footnote ? <span className="mr-auto pr-4 text-[12px] text-muted text-left">{footnote}</span> : null}
            <button
              type="button"
              onClick={() => void submit()}
              disabled={!canConnect}
              className="flex-shrink-0 min-w-[84px] inline-flex items-center justify-center gap-1 px-4 py-1.5 rounded-md border border-accent text-accent bg-transparent text-xs font-semibold cursor-pointer hover:bg-accent-subtle disabled:opacity-30"
            >
              <RefreshCw size={12} className={pending ? 'animate-spin' : ''} aria-hidden="true" />
              {pending ? 'Connecting…' : error ? 'Try again' : 'Connect'}
            </button>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  )
}

/** The dialog inside the workspace ("+ Connect repo"): on success it switches to
 * the new repository and opens its settings page, where the rest of its setup is. */
export function EeConnectInApp({ onConnected, onClose }: { onConnected: (repo: ActiveRepo) => void; onClose: () => void }) {
  const { repos, switchRepo, openSettings, setStateFilter } = useIssueRadar()
  const open = (typed: ActiveRepo) => {
    // The stored record, when there is one: its spelling is the one the list knows.
    const name = (r: ActiveRepo) => `${r.host ?? ''}/${r.owner}/${r.repo}`.toLowerCase()
    const repo = repos.find((r) => name({ ...r, host: r.host || typed.host }) === name(typed)) ?? typed
    const target = { kind: 'repo' as const, owner: repo.owner, repo: repo.repo, ...(repo.provider ? { provider: repo.provider } : {}), ...(repo.host ? { host: repo.host } : {}) }
    switchRepo(repo)
    setStateFilter('open')
    openSettings(target)
    // Also stored: the page's own handler stores "issues", and a view that does not
    // change (Settings is where the button is) would not be written again.
    patchUiState({ mainView: 'settings', settingsTarget: target })
  }
  return (
    <EeConnectDialog
      knownHosts={repos.map((r) => r.host || (r.provider === 'gitlab' ? 'gitlab.com' : 'github.com'))}
      connected={repos.map((r) => ({ host: r.host || (r.provider === 'gitlab' ? 'gitlab.com' : 'github.com'), project: `${r.owner}/${r.repo}` }))}
      onConnected={(repo) => { onConnected(repo); open(repo) }}
      onOpenRepo={(repo) => { open(repo); onClose() }}
      onClose={onClose}
    />
  )
}

/**
 * EE: "what is left" for one repository, at the top of its settings page.
 *
 * Every line of `GET /repos/state` with its state and its one action: your
 * account, the role accounts, crews, the access check, who approves merges,
 * merging on or off, and whether the factory is in the repository. A repository
 * connected without its accounts says so and offers "Finish setup".
 *
 * A repository without the factory (the line `factory`, code
 * `factory_not_installed`) is never called set up: the block says the factory is
 * not installed and where it comes from, and leaves out what only holds with the
 * factory's rules ("a crew can never merge"). Nothing is disabled for it.
 *
 * What the block says about merging comes from the `merging` line only: it never
 * calls merging off while that line is not `todo` or `wait`, and never on while
 * it is not `done`.
 *
 * Secrets go through `RoleAccount` (`SetupPage.tsx`): typed once, sent in one
 * request body, cleared after the request, never kept in state, a URL or storage.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, Circle, CircleAlert, CircleDashed, ExternalLink, Plus, RefreshCw } from 'lucide-react'
import { Children, useEffect, useId, useRef, useState, type ReactNode } from 'react'

import { Badge, Btn, Input } from '../../../components/ui'
import { i18nT } from '../../../i18n/t'
import { eeSetupApi, issueRadarApi, SetupApiError, type Crew, type RepoRef } from '../api'
import CrewEditor from '../components/CrewEditor'
import { useIssueRadar } from '../context'
import { providerTerms, repoScopeKey, repoWebUrl, sameRepoRef } from '../lib/links'
import {
  FACTORY_NOT_READ_HERE, repoSetupApi, stateOf, useReposState,
  type BindingWithHumans, type CopyBehind, type LineState, type RepoState, type RepoStateItem, type StoredVerify,
} from './repoSetupApi'
import { planQuery, useAccountsPlan, useCrewPlans, type AccountsPlan, type PlanAccount } from './accountsApi'
import ConnectError from './ConnectError'
import FactoryMerger from './FactoryMerger'
import MergeTriageBlock from './MergeTriageBlock'
import { FinishButton } from './ReleaseNotice'
import { crewsWaitText, githubDoneLine, githubLine } from './GithubApps'
import { useGithubPass } from './githubPassApi'
import { takeAccountsLinkFor } from './setupLink'
import { AccountRows, CannotCreate, CreateFailure, crewAccountOf, ownerOf, rowState, ShorterExpiry, useCreateRun, type CreateRun } from './CreateAccounts'
import { expiryText, RoleAccount, serial, SetupErrorBox, slug } from './SetupPage'
import {
  accountHint, CREATE_COPY, CREATED_ROLE_NAMES, createdLineCopy, createOneButton, createSentence, creatingTitle, crewCreateSentence, missingAccountCopy,
  missingAccountsCopy, partlyCreatedTitle, pasteOneInstead, problemCopy, ROLE_ORDER, whereToCreateAccounts, type CreateWhere,
} from './setupCopy'
import type { Credential, RoleName, SetupProblem, TokenExpiry } from './setupTypes'

const KEY = ['issue-radar-ee', 'setup'] as const
const MACHINE_ROLES = ROLE_ORDER.filter((r) => r !== 'operator')
const ROLE_LABEL: Record<RoleName, string> = { operator: 'Your access token', automation: 'Automation', triager: 'Triager', merger: 'Merger' }

const ICON: Record<LineState, { Icon: typeof Circle; tone: string; word: string }> = {
  done: { Icon: CheckCircle2, tone: 'text-ok', word: 'Done' },
  // #586: what a line says while the requests it is built from have not all answered.
  checking: { Icon: CircleDashed, tone: 'text-muted', word: 'Checking' },
  todo: { Icon: Circle, tone: 'text-muted', word: 'To do' },
  wait: { Icon: CircleDashed, tone: 'text-muted', word: 'Waiting' },
  warn: { Icon: AlertTriangle, tone: 'text-warn', word: 'Warning' },
  bad: { Icon: CircleAlert, tone: 'text-danger', word: 'Problem' },
}

const TITLE: Record<string, string> = {
  account: 'Your account', role_accounts: 'Accounts', crews: 'Crews', access_check: 'Access check',
  approvers: 'Who approves merges', merging: 'Merging after approval',
}
const ROLE_LINE_TITLE = 'Accounts for automation, triager and merger'
const CHECKING_DETAIL = 'Checking the accounts and crews of this repository…'
/** An older gateway has no accounts routes: a 404 without a code. Not a failed plan. */
/** #708: the plan opened by "Turn on" is not the factory line's, which keeps its own open. */
const noHold = () => undefined
const routeMissing = (e: unknown) => e instanceof SetupApiError && e.status === 404 && !e.code

/** What stops while an account is broken, per role. */
const STOPS: Record<string, string> = {
  operator: 'Your own actions in this repository fail until it is replaced.',
  automation: 'Automatic steps in this repository do not run until it is replaced.',
  triager: 'New issues in this repository are not triaged until it is replaced.',
  merger: 'Approved merge requests in this repository are not merged until it is replaced.',
  crew: 'This crew cannot work until it is replaced.',
}

/** `maria.keller, @tom.reyes` → the logins, or why they cannot be saved. */
export function parseApprovers(text: string): { humans: string[]; error: string | null } {
  const humans = [...new Set(text.split(/[\s,]+/).map((s) => s.replace(/^@/, '')).filter(Boolean))]
  if (!humans.length) return { humans, error: 'Name at least one person. To stop merging, turn merging off.' }
  const bad = humans.find((h) => !/^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$/.test(h))
  return { humans, error: bad ? `"${bad.slice(0, 40)}" is not a user name.` : null }
}

/** `today at 14:02`, `yesterday at 09:10`, `on Nov 9 at 14:02`. */
export function whenText(at: string, now = new Date()): string {
  const d = new Date(at)
  if (Number.isNaN(d.getTime())) return 'at an unknown time'
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
  const days = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
    - new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) / 86_400_000)
  if (days === 0) return `today at ${time}`
  if (days === 1) return `yesterday at ${time}`
  return `on ${d.toLocaleDateString([], { month: 'short', day: 'numeric' })} at ${time}`
}

/** `2 hours ago`, `3 days ago`, `a moment ago`. */
export function agoText(at: string, now = new Date()): string {
  const mins = Math.floor((now.getTime() - new Date(at).getTime()) / 60_000)
  if (Number.isNaN(mins)) return 'at an unknown time'
  if (mins < 2) return 'a moment ago'
  const [n, unit] = mins < 60 ? [mins, 'minute'] : mins < 1440 ? [Math.floor(mins / 60), 'hour'] : [Math.floor(mins / 1440), 'day']
  return `${n} ${unit}${n === 1 ? '' : 's'} ago`
}

/** A line as the block shows it: a state line, possibly two folded into one. */
export type ShownLine = RepoStateItem & { title?: string; roles?: RoleName[] }

/**
 * The lines to show. The backend always sends "your account" and "role accounts"
 * apart; when both are in order and shared with another repository they are one
 * line, "Accounts: Reused from <repository>", and count as one. Beside a broken
 * role account, the line of the accounts that work names them.
 */
export function shownLines(st: RepoState): ShownLine[] {
  const account = st.items.find((i) => i.key === 'account')
  const roles = st.items.find((i) => i.key === 'role_accounts')
  if (!account || !roles || account.state !== 'done') return st.items
  // Both lines name the same earlier repository, or (without a binding) the one whose accounts it would get.
  const shared = roles.shared_with && (!st.binding || roles.shared_with === account.shared_with) ? roles.shared_with : null
  const all = 'you, automation, triager, merger'
  const one = (detail: string): ShownLine[] => st.items.filter((i) => i !== account).map((i) => (i === roles ? { ...roles, detail } : i))
  if (shared && roles.state === 'done') return one(`Reused from ${shared}: ${all}.`)
  // #586: checking: one line still, saying it checks, not what it will find.
  if (shared && roles.state === 'checking') return one(roles.detail)
  if (shared && !st.binding && roles.state === 'todo') return one(`Can be reused from ${shared}: ${all}.`)
  if (st.binding && roles.state === 'bad') {
    const broken = MACHINE_ROLES.filter((r) => new RegExp(`\\b${r}\\b`, 'i').test(roles.detail))
    const fine = MACHINE_ROLES.filter((r) => !broken.includes(r))
    if (broken.length && fine.length) {
      return st.items.map((i) => (i === account
        ? { ...account, title: 'Accounts', detail: `You, ${fine.join(', ')}.`, roles: ['operator', ...fine] as RoleName[] } : i))
    }
  }
  return st.items
}

/** A fix written for both code hosts ("GitLab: … GitHub: …"): the half for this one. */
export function fixFor(fix: string, kind: 'gitlab' | 'github'): string {
  const m = /^GitLab: (.*?) GitHub: (.*)$/.exec(fix)
  return m ? m[kind === 'gitlab' ? 1 : 2] : fix
}

/** Where a problem of the access check is fixed on the code host. */
function fixLink(code: string, ref: RepoRef): { label: string; href: string } | null {
  const gitlab = ref.provider === 'gitlab'
  const name = providerTerms(ref).providerName
  const base = repoWebUrl(ref)
  if (['branch_unprotected', 'automation_can_push', 'merger_cannot_merge'].includes(code)) {
    return { label: `Open branch settings on ${name}`, href: gitlab ? `${base}/-/settings/repository` : `${base}/settings/branches` }
  }
  if (['role_too_privileged', 'role_cannot_label'].includes(code)) {
    return { label: `Open members on ${name}`, href: gitlab ? `${base}/-/project_members` : `${base}/settings/access` }
  }
  return null
}

/** #570: an App's own permissions page on github.com, which the access check names for it. */
function appPermissionsLink(p: { code: string; link?: string }): { label: string; href: string } | null {
  return p.code === 'app_no_workflows' && p.link && /^https:\/\/github\.com\/(?:organizations\/[^/]+\/)?settings\/apps\/[^/]+\/permissions$/.test(p.link)
    ? { label: "Open the App's permissions on GitHub", href: p.link }
    : null
}

function Line({ item, title, detail, action, children }: {
  item: RepoStateItem; title: string; detail: string; action?: ReactNode; children?: ReactNode
}) {
  const { Icon, tone, word } = ICON[item.state] ?? ICON.todo
  return (
    <li className="rounded-md border border-border bg-bg p-3" data-testid={`ee-repo-line-${item.key}`} data-state={item.state}>
      <div className="flex flex-wrap items-start gap-2 text-[13px]">
        <Icon size={16} className={`mt-[2px] shrink-0 ${tone}`} aria-hidden="true" />
        <span className="sr-only">{word}:</span>
        <div className="flex-1 min-w-0 break-words">
          <div className={item.state === 'done' ? 'text-text' : 'text-text-strong font-medium'}>{title}</div>
          {detail ? <div className="text-[13px] text-muted" data-testid={`ee-repo-detail-${item.key}`}>{detail}</div> : null}
          {Children.toArray(children).length ? <div className="mt-2 flex flex-col gap-2">{children}</div> : null}
        </div>
        {action ? <div className="flex-shrink-0 flex items-center gap-2">{action}</div> : null}
      </div>
    </li>
  )
}

function LinkBtn({ children, ...rest }: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" className="text-[13px] text-accent underline cursor-pointer inline-flex items-center gap-1 bg-transparent disabled:opacity-60" {...rest}>{children}</button>
}

/** Whether the last step run found the repository without the factory's files. */
export const lacksFactory = (st: RepoState | undefined) =>
  !!st?.items.some((i) => i.key === 'factory' && i.code === 'factory_not_installed')

/** The `factory` line when this gateway has not read the repository's factory: no step of the repository
 * runs here, or one runs and has not looked yet. Whether the factory is installed is then not known here. */
export const unreadFactory = (st: RepoState | undefined) =>
  st?.items.find((i) => i.key === 'factory' && (i.code === FACTORY_NOT_READ_HERE || i.code === 'factory_unread'))

/** #687: the steps the header counts, by name, each done one marked so. */
export function stepList(lines: ShownLine[]): string {
  const name = (i: ShownLine) => i.title ?? (i.key === 'factory' ? i18nT('apps.issueRadarEe.setup.factory_title') : TITLE[i.key]) ?? i.key
  return `Steps: ${lines.map((i) => (i.state === 'done' ? `${name(i)} (done)` : name(i))).join(', ')}.`
}

function header(st: RepoState, lines: ShownLine[], mr: string, provider: string): { title: string; badge: ReactNode; text: string } {
  const done = lines.filter((i) => i.state === 'done').length
  const bad = lines.filter((i) => i.state === 'bad').length
  const merging = st.items.find((i) => i.key === 'merging')?.state
  const crewLine = st.items.find((i) => i.key === 'crews')
  const crews = crewLine?.state
  const count = `${done} of ${lines.length} done`
  // "Nothing is merged" only while the merging line itself says it is off, and
  // "issues are not picked up" only while the crews line is open and no crew can
  // start: a crew without its own account keeps the line open while the others work (#56).
  const off = merging === 'todo' || merging === 'wait'
  const idle = (crews === 'todo' || crews === 'wait') && !((crewLine?.can_start ?? 0) > 0)
  if (st.binding && st.status === 'problem') {
    const rest = done + bad === lines.length ? ' The rest keeps working.' : ''
    return {
      title: 'Something is wrong',
      badge: <Badge variant="err" data-testid="ee-repo-setup-badge">{bad === 1 ? '1 problem' : `${bad || 'A'} problem${bad ? 's' : ''}`}</Badge>,
      text: `${bad === 1 ? 'One line needs you.' : 'The marked lines need you.'}${rest}`,
    }
  }
  if (!st.binding) {
    return {
      title: 'This repository was connected without its accounts',
      badge: <Badge variant="warn" data-testid="ee-repo-setup-badge">{count}</Badge>,
      text: off ? `Its issues and ${mr} show up here, but no crew works on it and nothing is merged.`
        : `Its issues and ${mr} show up here, but no crew works on it.`,
    }
  }
  if (lacksFactory(st)) {
    return {
      title: i18nT('apps.issueRadarEe.setup.factory_missing_title'),
      badge: <Badge variant="warn" data-testid="ee-repo-setup-badge">{count}</Badge>,
      text: i18nT('apps.issueRadarEe.setup.factory_missing', { provider }),
    }
  }
  const unread = unreadFactory(st)
  // Every other line done: the block would read "Set up and working" for a repository whose factory
  // nobody read on this gateway. With other lines open, "Finish setting up" below says it, and the line itself.
  if (unread && lines.every((i) => i.key === 'factory' || i.state === 'done')) {
    return {
      title: i18nT('apps.issueRadarEe.setup.factory_not_read_title'),
      badge: <Badge variant="warn" data-testid="ee-repo-setup-badge">{count}</Badge>,
      text: i18nT(unread.code === FACTORY_NOT_READ_HERE ? 'apps.issueRadarEe.setup.factory_not_read_here_header' : 'apps.issueRadarEe.setup.factory_unread_header', { provider }),
    }
  }
  // #586: while a line is still checking, the block claims nothing about it.
  if (lines.some((i) => i.state === 'checking')) {
    return {
      title: 'Checking this repository',
      badge: <Badge variant="muted" data-testid="ee-repo-setup-badge">{count}</Badge>,
      text: CHECKING_DETAIL,
    }
  }
  // Never for a repository whose factory this gateway has not read, whatever the route calls its status,
  // nor while no crew can start (#586: the live crews may say so before the stored state does).
  if (st.status === 'working' && !unread && !idle) {
    return {
      title: 'Set up and working',
      badge: <Badge variant="ok" data-testid="ee-repo-setup-badge">{count}</Badge>,
      text: merging === 'done' ? `Crews pick up new issues. ${mr.charAt(0).toUpperCase()}${mr.slice(1)} are merged after a person approves.` : 'Crews pick up new issues.',
    }
  }
  // Said only for the first minutes after the connect.
  const age = st.connected_at ? Date.now() - new Date(st.connected_at).getTime() : NaN
  const fresh = age >= 0 && age < 5 * 60_000 ? 'Connected a moment ago. ' : ''
  return {
    title: 'Finish setting up this repository',
    badge: <Badge variant="warn" data-testid="ee-repo-setup-badge">{count}</Badge>,
    text: fresh + (idle && off ? 'Issues are not picked up and nothing is merged until every line is done.'
      : off ? 'Nothing is merged until every line is done.'
        : idle ? 'Issues are not picked up until every line is done.'
          : 'Setup is not finished: see the open lines below.'),
  }
}

/**
 * #586: the Crews and Accounts lines of *st* as the live answers say. The repositories'
 * state is re-read every 30 seconds and the crews and bindings come on their own, so a
 * line the stored state calls done is "checking" (no tick) until *crews* is known (null:
 * the crews or the bindings have not answered), and the Crews line is open while a crew
 * of the live list has no account in *binding*.
 */
export function liveLines(st: RepoState, binding: { crews: Record<string, unknown> } | undefined, crews: readonly Crew[] | null): RepoState {
  const items = st.items.map((item) => {
    if (item.state !== 'done' || (item.key !== 'crews' && item.key !== 'role_accounts')) return item
    if (crews === null || !binding) return { ...item, state: 'checking' as const, detail: CHECKING_DETAIL }
    if (item.key !== 'crews') return item
    const without = crews.filter((c) => !binding.crews[c.id])
    if (!without.length) return item
    return {
      ...item, state: 'todo' as const, code: 'crew_no_account', can_start: crews.length - without.length,
      detail: `Crew ${without[0].name || without[0].id} is added but has no account of its own, so it cannot start.`,
    }
  })
  return { ...st, items }
}

/** #579: the repository's copy of the factory is older than this gateway's release: both releases,
 * and the button that opens the chat of the repository part with its phrase (`upgrade.md`). */
function CopyBehindLine({ copy, project }: { copy: CopyBehind; project: string }) {
  const from = copy.copy ?? i18nT('apps.issueRadarEe.setup.copy_no_tag')
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2 rounded-lg border border-warn bg-bg px-3 py-2 text-[13px] text-text"
      role="status" data-testid="ee-repo-copy-behind">
      <span className="flex w-full items-start gap-2">
        <AlertTriangle size={14} className="mt-[3px] shrink-0 text-warn" aria-hidden="true" />
        <span>{i18nT('apps.issueRadarEe.setup.copy_behind', { copy: from, release: copy.gateway })}</span>
      </span>
      <FinishButton repository={project} message={copy.message} />
    </div>
  )
}

export default function RepoSetupBlock({ repoRef }: { repoRef: RepoRef }) {
  const qc = useQueryClient()
  const { active, switchRepo } = useIssueRadar()
  const terms = providerTerms(repoRef)
  const states = useReposState()
  const stored = stateOf(states.data?.repos, repoRef)
  const bound = !!stored?.binding
  const storedHas = (key: string, ...s: LineState[]) => !!stored?.items.some((i) => i.key === key && s.includes(i.state))

  const forges = useQuery({ queryKey: [...KEY, 'forges'], queryFn: () => eeSetupApi.forges(), enabled: bound })
  const creds = useQuery({ queryKey: [...KEY, 'credentials'], queryFn: () => eeSetupApi.credentials(), enabled: bound })
  const bindings = useQuery({ queryKey: [...KEY, 'bindings'], queryFn: () => eeSetupApi.bindings(), enabled: bound })
  const crews = useQuery({ queryKey: ['issue-radar-ee', 'crews', repoScopeKey(repoRef)], queryFn: () => issueRadarApi.crews(repoRef), enabled: bound })
  // Which token is the broken one: only read when a line about accounts says "problem".
  const brokenAccount = storedHas('account', 'bad') || storedHas('role_accounts', 'bad') || storedHas('crews', 'bad')
  const check = useQuery({ queryKey: [...KEY, 'check'], queryFn: () => eeSetupApi.check(), enabled: bound && brokenAccount, refetchOnWindowFocus: false })
  const storedCheck = useQuery({
    queryKey: [...KEY, 'verify', stored?.binding ?? ''], queryFn: () => repoSetupApi.storedVerify(stored!.binding!),
    enabled: bound && storedHas('access_check', 'done', 'warn', 'bad'), retry: false,
  })

  const all = (bindings.data?.bindings ?? []) as BindingWithHumans[]
  const binding = all.find((b) => b.id === stored?.binding)
  const forgeId = binding?.forge ?? ''
  const forge = forgeId ? forges.data?.forges[forgeId] : undefined
  const credentials = creds.data?.credentials ?? []
  const crewList = crews.data?.crews ?? []
  // #586: the lines as the requests they are built from say, never "done" before they all answered.
  // A request that failed is not waited for: the lines then say what the stored state says.
  // A request that failed and has no earlier answer is not waited for: the lines then say what
  // the stored state says. One that failed again keeps its earlier answer, which still counts.
  const failed = (bindings.isError && !bindings.data) || (crews.isError && !crews.data)
  const live = stored && bound && !failed ? liveLines(stored, binding, bindings.data && crews.data ? crewList : null) : stored
  const liveHas = (key: string, ...s: LineState[]) => !!live?.items.some((i) => i.key === key && s.includes(i.state))
  const refresh = () => qc.invalidateQueries({ queryKey: KEY })

  // "Create the accounts for me": GitLab only. The plan says whether the person's own
  // account may create them; the paste fields stay reachable either way.
  const canPlan = bound && forge?.kind === 'gitlab'
  const rolePlan = useAccountsPlan(live?.binding, canPlan && (liveHas('role_accounts', 'todo') || liveHas('crews', 'todo')))
  const crewsWithout = binding ? crewList.filter((c) => !binding.crews[c.id]) : []
  const crewPlans = useCrewPlans(live?.binding, crewsWithout.map((c) => c.id), canPlan && liveHas('crews', 'todo'))
  const afterCreate = () => Promise.all([refresh(), qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'acting-as'] })])
  const roleRun = useCreateRun(live?.binding, afterCreate)
  const crewRun = useCreateRun(live?.binding, afterCreate)
  // GitHub: each account is a GitHub App, created in one pass (ee/GithubApps.tsx). Read only while an account is missing.
  const ghPass = useGithubPass(live?.binding, bound && forge?.kind === 'github' && (liveHas('role_accounts', 'todo') || liveHas('crews', 'todo')), afterCreate)
  // #586: on GitHub a crew without an account waits for the pass: until it is read, the Crews line
  // is checking, in the lines the header reads too.
  const passPending = forge?.kind === 'github' && ghPass.loading && crewsWithout.length > 0
  const st = live && passPending
    ? { ...live, items: live.items.map((i) => (i.key === 'crews' && i.state === 'todo' ? { ...i, state: 'checking' as const, detail: CHECKING_DETAIL } : i)) }
    : live
  const has = (key: string, ...s: LineState[]) => !!st?.items.some((i) => i.key === key && s.includes(i.state))

  const [open, setOpen] = useState<Record<string, boolean>>({})
  const toggle = (key: string) => setOpen((o) => ({ ...o, [key]: !o[key] }))
  const [adding, setAdding] = useState(false)
  /** The crew the editor opened on (its row's Edit, #432); null while it adds one. */
  const [editingCrew, setEditingCrew] = useState<Crew | null>(null)
  const [factoryHeld, setFactoryHeld] = useState(false)
  /** The crew the open crew editor saved, as the editor itself reports it. */
  const savedCrew = useRef<{ id: string; name: string } | null>(null)
  const [people, setPeople] = useState<string | null>(null)
  const [peopleInvalid, setPeopleInvalid] = useState<string | null>(null)
  const mergeNote = useId()
  // Opened by the link to this repository's accounts (ee/setupLink.ts): the accounts line is brought into view once.
  const [linked] = useState(() => takeAccountsLinkFor(repoRef))
  const sectionRef = useRef<HTMLElement>(null)
  const linkShown = useRef(false)
  useEffect(() => {
    if (linked !== 'accounts' || linkShown.current || !st) return
    const at = sectionRef.current?.querySelector<HTMLElement>('[data-testid="ee-repo-line-role_accounts"]') ?? sectionRef.current
    if (!at) return
    linkShown.current = true
    at.scrollIntoView?.({ block: 'start' })
  }, [linked, st])

  const finish = useMutation({
    mutationFn: () => repoSetupApi.connect(repoWebUrl(repoRef)),
    onSettled: () => { void refresh(); void qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'repos'] }) },
  })
  const verify = useMutation({
    mutationFn: (id: string) => eeSetupApi.verifyBinding(id),
    onSettled: () => { void refresh(); void qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'acting-as'] }) },
  })
  const approvers = useMutation({
    mutationFn: (humans: string[]) => repoSetupApi.setApprovers(st!.binding!, humans),
    onSuccess: () => { setPeople(null); setOpen((o) => ({ ...o, approvers: false })) },
    onSettled: refresh,
  })
  // #708: turned on where the factory is in the repository, the gateway switches nothing yet and asks for a yes to its merger's plan.
  const [askYes, setAskYes] = useState(false)
  const merger = useMutation({
    mutationFn: (enabled: boolean) => repoSetupApi.setMerger(st!.binding!, enabled),
    onSuccess: (out, enabled) => setAskYes(enabled && out.needs_yes === 'factory_merger'),
    onSettled: refresh,
  })

  if (!st) {
    // An older backend has no /repos/state; a repository removed meanwhile has no entry.
    const e = states.error as { status?: number; code?: string } | null
    if (!e || (e.status === 404 && !e.code)) return null
    return (
      <section className="rounded-xl border border-border bg-bg-elevated p-5 shadow-sm mb-6" data-testid="ee-repo-setup" data-status="unknown">
        <div className="flex items-center gap-2 flex-wrap">
          <h2 className="text-[15px] font-semibold text-text-strong">The setup state of this repository could not be read</h2>
          <span className="ml-auto"><Btn onClick={() => void states.refetch()} disabled={states.isFetching} data-testid="ee-repo-setup-retry"><RefreshCw size={13} />Try again</Btn></span>
        </div>
        <p className="text-[13px] text-muted">Whether it is set up, and whether anything is merged, is not known right now.</p>
      </section>
    )
  }

  /** Point *role* at *ref* where it is set today: on the repository if it has its own, else on the code host. */
  const assignRole = (role: RoleName) => (ref: string) => serial(async () => {
    const b = (await eeSetupApi.bindings()).bindings.find((x) => x.id === st.binding)
    if (!b) throw new SetupApiError(404, 'binding_not_found', '')
    if (b.roles[role]) {
      return eeSetupApi.putBinding(b.id, {
        forge: b.forge, project: b.project, roles: { ...b.roles, [role]: ref }, crews: b.crews,
        ...(b.authors && Object.keys(b.authors).length ? { authors: b.authors } : {}),
      })
    }
    const f = (await eeSetupApi.forges()).forges[forgeId]
    if (!f) throw new SetupApiError(404, 'forge_not_found', '')
    return eeSetupApi.putForge(forgeId, { ...f, roles: { ...f.roles, [role]: ref } })
  })
  const assignCrew = (crewId: string) => (ref: string) => serial(async () => {
    const b = (await eeSetupApi.bindings()).bindings.find((x) => x.id === st.binding)
    if (!b) throw new SetupApiError(404, 'binding_not_found', '')
    return eeSetupApi.putBinding(b.id, {
      forge: b.forge, project: b.project, roles: b.roles, crews: { ...b.crews, [crewId]: ref },
      ...(b.authors && Object.keys(b.authors).length ? { authors: b.authors } : {}),
    })
  })

  const roleRef = (r: RoleName) => binding?.roles[r] || forge?.roles[r]
  const tokenOf = (ref: string | undefined): TokenExpiry | undefined =>
    (ref ? check.data?.roles.tokens?.find((t) => t.ref === ref && t.forge === forgeId) : undefined)
  const broken = (ref: string | undefined) => {
    const t = tokenOf(ref)
    const c = credentials.find((x: Credential) => x.ref === ref)
    return t?.state === 'expired' || t?.state === 'rejected' || (!!c && !['ok', 'unchecked'].includes(c.status))
  }
  const thing = forge?.kind === 'github' ? 'App' : 'token'
  const project = binding?.project ?? `${repoRef.owner}/${repoRef.repo}`
  /** Where the planned accounts are made, and with whose rights. */
  const whereOf = (plan: Pick<AccountsPlan, 'scope' | 'scoped_to' | 'as' | 'expires_at'>): CreateWhere => {
    const scope = plan.scope ?? 'project'
    return {
      scope, scopedTo: plan.scoped_to ?? (scope === 'group' ? project.split('/').slice(0, -1).join('/') : project),
      login: plan.as?.login ?? undefined, access: plan.as?.access ?? undefined, expiresAt: plan.expires_at,
    }
  }
  /** Who the plan read, for the reason box: the login and the real role, when the plan sent them. */
  const asOf = (plan: AccountsPlan | undefined) => ({ login: plan?.as?.login ?? undefined, access: plan?.as?.access ?? undefined })
  const createButton = (run: CreateRun, label: string, accounts: PlanAccount[], expiry: string | undefined, testId: string) => (
    <Btn primary disabled={run.busy} onClick={() => void run.start(accounts, expiry)} data-testid={testId}>
      {run.busy ? <><RefreshCw size={13} className="animate-spin" aria-hidden="true" />{CREATE_COPY.creating}</> : label}
    </Btn>
  )
  /** The account the run stopped at, unless it exists by now (pasted meanwhile). */
  const failureOf = (run: CreateRun, accounts: PlanAccount[]) => {
    const a = run.failed ? accounts.find((x) => !x.exists && rowState(run, x) === 'failed') : undefined
    return a && run.failed ? <CreateFailure error={run.failed.error} account={a} project={project} /> : null
  }

  const roleRow = (r: RoleName, mode: 'compact' | 'replace' | 'full') => (binding && forge ? (
    <RoleAccount
      key={`${binding.id}-${r}-${mode}`} forgeId={forgeId} forge={forge} role={r}
      label={mode === 'replace' ? (r === 'operator' ? `Your new access ${thing}` : `New ${r} ${thing}`) : mode === 'full' ? ROLE_LABEL[r].replace('Your access token', 'You') : ROLE_LABEL[r]}
      defaultRef={`${forgeId.slice(0, 40)}-${r}`} current={roleRef(r)} credentials={credentials}
      onAssign={assignRole(r)} testId={mode === 'full' ? `ee-repo-card-${r}` : `ee-repo-role-${r}`}
      slot={binding.roles[r] ? `binding ${binding.id}: ${r}` : `forge ${forgeId}: ${r}`}
      compact={mode === 'full' ? undefined : { hint: accountHint(forge.kind, r, binding.project), button: mode === 'replace' ? `Replace the ${thing}` : undefined }}
    />
  ) : null)
  const crewRow = (c: Crew, mode: 'compact' | 'replace' | 'full') => (binding && forge ? (
    <RoleAccount
      key={`${binding.id}-${c.id}-${mode}`} forgeId={forgeId} forge={forge} role="crew"
      label={mode === 'replace' ? `New ${thing} for crew ${c.name}` : `Crew ${c.name}`}
      defaultRef={`${forgeId.slice(0, 30)}-crew-${slug(c.name, 20) || slug(c.id, 20)}`}
      current={binding.crews[c.id]} credentials={credentials}
      onAssign={assignCrew(c.id)} testId={mode === 'full' ? `ee-repo-card-crew-${c.id}` : `ee-repo-crew-${c.id}`} slot={`binding ${binding.id}: crew ${c.id}`}
      compact={mode === 'full' ? undefined : { hint: accountHint(forge.kind, 'crew', binding.project), button: mode === 'replace' ? `Replace the ${thing}` : undefined }}
      onEdit={mode === 'full' ? () => openCrewEditor(c) : undefined}
    />
  ) : null)
  /** The raw reason behind a broken account, one click deeper. */
  const rawReason = (item: RepoStateItem, refs: (string | undefined)[]) => {
    const lines = refs.filter(Boolean).map((ref) => {
      const t = tokenOf(ref)
      const c = credentials.find((x) => x.ref === ref)
      return `${ref} on ${forge?.host ?? 'the code host'}: ${t ? expiryText(t) : c?.status ?? 'unknown'}`
    })
    if (!lines.length && !item.code) return null
    return (
      <details className="text-[12px] text-muted">
        <summary className="cursor-pointer select-none underline" aria-label={`Details: ${item.detail || TITLE[item.key] || item.key}`}>Details</summary>
        <div className="font-mono break-words">{[...lines, item.code ? `(${item.code})` : ''].filter(Boolean).join(' ')}</div>
      </details>
    )
  }

  /** No crew: add one. A crew: edit it, as the Crews page does (#432). */
  const openCrewEditor = (crew: Crew | null = null) => {
    // The crew editor works in the repository the app has open.
    if (!sameRepoRef(active, repoRef)) switchRepo(repoRef)
    savedCrew.current = null
    setEditingCrew(crew)
    setAdding(true)
  }
  /** The crew this editor saved (never one it did not: not on cancel, not a crew
   * someone else added meanwhile) gets its account at once, where its plan allows it.
   * A refusal or a failure leaves the crews line as it is for a crew without an account. */
  const closeCrewEditor = async () => {
    const edited = editingCrew
    setAdding(false)
    setEditingCrew(null)
    const crew = savedCrew.current
    savedCrew.current = null
    void refresh()
    // An edited crew keeps the account it has; only a new one gets one here.
    if (edited || !canPlan || !st.binding || !crew) return
    // The same query the crews line reads, so the code host is asked once.
    const plan = await qc.fetchQuery(planQuery(st.binding, crew.id)).catch(() => undefined)
    const account = crewAccountOf(plan, crew)
    if (account) await crewRun.start([account], plan?.expires_at)
  }

  const lines = shownLines(st)
  // "A crew can never merge" holds by the factory's rules in the repository: not said where it has none,
  // nor where this gateway has not read whether it has.
  const noFactory = lacksFactory(st) || !!unreadFactory(st)
  const accountsWhy = noFactory ? i18nT('apps.issueRadarEe.setup.accounts_why', { provider: terms.providerName })
    : `Each works under its own account, so ${terms.providerName} shows who did what and a crew can never merge.`
  const line = (raw: ShownLine, i: number): ReactNode => {
    // A line the backend states in a few words gets the full sentence here.
    const longer: Record<string, string> = {
      role_account_missing: accountsWhy,
      // The files the last step run did not find; a gateway that names none keeps its own words.
      factory_not_installed: raw.missing?.length
        ? i18nT('apps.issueRadarEe.setup.factory_files_missing', { count: raw.missing.length, files: raw.missing.join(' and '), provider: terms.providerName })
        : raw.detail,
      factory_unread: i18nT('apps.issueRadarEe.setup.factory_unread'),
      factory_merger_no_report: i18nT('apps.issueRadarEe.setup.factory_merger_no_report'),
      no_crew: `A crew takes issues and opens ${terms.changeRequestPlural}. This repository has none yet.`,
      not_run: 'Signs in as every account and checks what it may do in this repository.',
      no_approvers: raw.key === 'approvers' ? 'Nothing is merged until one of these people approves.' : raw.detail,
    }
    const item = bound && raw.code && longer[raw.code] ? { ...raw, detail: longer[raw.code] } : raw
    const title = item.title ?? (item.key === 'factory' ? i18nT('apps.issueRadarEe.setup.factory_title') : TITLE[item.key]) ?? item.key
    const isBad = item.state === 'bad'
    const ready = !!binding && !!forge
    const key = `${item.key}-${i}`

    if (!bound) return <Line key={key} item={item} title={title} detail={item.detail} />
    // #586: a line still checking offers nothing to press: what it would offer is not known yet.
    if (item.state === 'checking') return <Line key={key} item={item} title={title} detail={item.detail} />

    if (item.key === 'account' || item.key === 'role_accounts') {
      const mine = item.key === 'account'
      // "Accounts" stands for all four when there is no separate "Your account" line.
      // #568: every role has its row on every gateway; none runs "on another gateway".
      const roles: RoleName[] = item.roles ?? (mine ? ['operator'] : lines.some((x) => x.key === 'account') ? MACHINE_ROLES : ROLE_ORDER)
      if (item.state === 'done') {
        // Accounts the app created say when, which, and until when. `created_at` is there only when the
        // app made every account of the line, and the app names them itself: nothing is read out of a sentence.
        // A repository that reuses another's accounts keeps "Reused from …" (the line `shownLines` folded).
        const created = !mine && item.created_at && !item.detail.startsWith('Reused from ') 
          // GitHub: the Apps' names are the route's, as the line states them; they do not expire.
          ? forge?.kind === 'github' ? githubDoneLine(whenText(item.created_at), [...item.detail.matchAll(/\bas ([\w.-]*\w)/g)].map((x) => x[1])) : createdLineCopy(whenText(item.created_at), CREATED_ROLE_NAMES, item.expires_at)
          : null
        // Where accounts are created for the person, a new repository (no crew yet) that reuses them says so.
        const reused = canPlan && !mine && item.detail.startsWith('Reused from ') && st.items.some((i) => i.key === 'crews' && i.code === 'no_crew')
        return (
          <Line key={key} item={item} title={created ? ROLE_LINE_TITLE : title} detail={created ?? (reused ? `${item.detail} ${CREATE_COPY.nothingToCreate}` : item.detail)}
            action={<LinkBtn onClick={() => toggle(key)} aria-expanded={!!open[key]} data-testid={`ee-repo-toggle-${item.key}`}>{open[key] ? 'Hide' : roles.length === 1 ? 'Change' : 'Show'}</LinkBtn>}>
            {open[key] && ready ? roles.map((r) => roleRow(r, 'full')) : null}
          </Line>
        )
      }
      if (isBad) {
        // The broken one: by its token's state, else the role the sentence names, else every role of the line.
        const hit = roles.filter((r) => broken(roleRef(r)))
        const named = roles.filter((r) => new RegExp(`\\b${r}\\b`, 'i').test(item.detail))
        const rows = check.isLoading ? [] : hit.length ? hit : named.length ? named : roles.filter((r) => roleRef(r))
        return (
          <Line key={key} item={item} title={item.detail || title} detail={rows.length === 1 ? STOPS[rows[0]] : 'What this account does in this repository stops until it is replaced.'}>
            {ready ? rows.map((r) => roleRow(r, 'replace')) : null}
            {rawReason(item, rows.map(roleRef))}
          </Line>
        )
      }
      const unset = roles.filter((r) => !roleRef(r))
      const lineTitle = mine ? title : ROLE_LINE_TITLE
      const why = item.detail || (mine ? 'The repository is read with your own account.' : accountsWhy)
      const where = ready && !mine ? (
        <details className="text-[12px] text-muted">
          <summary className="cursor-pointer select-none underline">Where do I create these {forge.kind === 'github' ? 'Apps' : 'tokens'}?</summary>
          <div>{whereToCreateAccounts(forge.kind, binding.project)}</div>
        </details>
      ) : null
      // GitHub: the Apps are created in one pass; the fields for Apps the person already has stay under it.
      if (!mine && ghPass.loading) return <Line key={key} item={item} title={lineTitle} detail={why} />
      const gh = !mine && ready ? githubLine(ghPass, {
        mode: 'accounts', owner: repoRef.owner, repo: repoRef.repo, host: repoRef.host,
        why: noFactory ? i18nT('apps.issueRadarEe.setup.github_apps_why') : undefined,
        paste: <>{(unset.length ? unset : roles).map((r) => roleRow(r, 'compact'))}{crewsWithout.map((c) => crewRow(c, 'compact'))}{where}</>,
      }) : null
      if (gh) return <Line key={key} item={item} title={gh.title} detail={gh.detail} action={gh.action}>{gh.body}</Line>
      const planned = !mine && ready && canPlan
      // Nothing under the line until the plan answers: no fields that turn into a button.
      if (planned && rolePlan.isLoading) return <Line key={key} item={item} title={lineTitle} detail={why} />
      const plan = planned ? rolePlan.data : undefined
      const accounts = (plan?.accounts ?? []).filter((a) => !a.crew && (MACHINE_ROLES as string[]).includes(a.role))
      // The roles a token can be pasted for: the ones not set, whatever the plan lists.
      const shown = unset.length ? unset : roles
      if (plan?.can_create && accounts.length) {
        const rows = accounts.map((a) => ({ account: a, label: ROLE_LABEL[a.role as RoleName], state: rowState(roleRun, a) }))
        const done = rows.filter((r) => r.state === 'done').length
        const missing = rows.filter((r) => r.state !== 'done').map((r) => r.account)
        const one = missing.length === 1 ? ownerOf(missing[0]) : null
        const partly = !roleRun.busy && done > 0 && missing.length > 0
        const failure = failureOf(roleRun, accounts)
        return (
          <Line key={key} item={item}
            title={roleRun.busy ? creatingTitle(done, rows.length) : partly ? partlyCreatedTitle(done, rows.length) : lineTitle}
            detail={roleRun.busy ? CREATE_COPY.stay : !partly ? why : one ? missingAccountCopy(one) : missingAccountsCopy(missing.length)}
            action={missing.length ? createButton(roleRun, !partly ? CREATE_COPY.button : one ? createOneButton(one) : CREATE_COPY.missingButton, missing, plan.expires_at, 'ee-repo-create-accounts') : undefined}>
            <AccountRows rows={rows} />
            {failure}
            {roleRun.shorter ? <ShorterExpiry expiresAt={roleRun.shorter} count={rows.length} /> : null}
            {!roleRun.busy && missing.length && !failure ? <div className="text-[12px] text-muted max-w-2xl" data-testid="ee-create-sentence">{createSentence(missing.length, whereOf(plan))}</div> : null}
            {/* The paste fields stay reachable whatever the plan and the run say; away only while a run writes. */}
            {!roleRun.busy ? (
              <details className="text-[12px] text-muted" data-testid="ee-create-paste">
                <summary className="cursor-pointer select-none underline">{one ? pasteOneInstead(one) : CREATE_COPY.pasteAll}</summary>
                <div className="mt-2 flex flex-col gap-2">{shown.map((r) => roleRow(r, 'compact'))}{where}</div>
              </details>
            ) : null}
          </Line>
        )
      }
      // A plan that failed is said; a gateway without the route shows the fields as before.
      const reason = plan && !plan.can_create ? plan.reason : planned && rolePlan.isError && !routeMissing(rolePlan.error) ? 'unknown' : null
      return (
        <Line key={key} item={item} title={lineTitle} detail={why}>
          {reason !== null ? <CannotCreate reason={reason} context={{ project, count: shown.length, ...asOf(plan) }} /> : null}
          {ready ? shown.map((r) => roleRow(r, 'compact')) : null}
          {where}
        </Line>
      )
    }

    if (item.key === 'crews') {
      const without = crewList.filter((c) => !binding?.crews[c.id])
      if (item.state === 'done') {
        return (
          <Line key={key} item={item} title={title} detail={item.detail}
            action={<LinkBtn onClick={() => toggle(key)} aria-expanded={!!open[key]} data-testid="ee-repo-toggle-crews">{open[key] ? 'Hide' : 'Change'}</LinkBtn>}>
            {open[key] && ready ? (
              <>
                {crewList.map((c) => crewRow(c, 'full'))}
                <div><Btn onClick={() => openCrewEditor()} data-testid="ee-repo-add-crew"><Plus size={13} />Add a crew</Btn></div>
              </>
            ) : null}
          </Line>
        )
      }
      if (isBad) {
        const hit = crewList.filter((c) => broken(binding?.crews[c.id]))
        const named = crewList.filter((c) => item.detail.includes(`Crew ${c.name}`))
        const rows = check.isLoading ? [] : hit.length ? hit : named.length ? named : crewList.filter((c) => binding?.crews[c.id])
        return (
          <Line key={key} item={item} title={item.detail || title} detail={STOPS.crew}>
            {ready ? rows.map((c) => crewRow(c, 'replace')) : null}
            {rawReason(item, rows.map((c) => binding?.crews[c.id]))}
          </Line>
        )
      }
      // Crews are known once their list has loaded: no "Add a crew" over a list still loading.
      const none = crews.isSuccess && !crewList.length
      const text = item.detail || (none ? `A crew takes issues and opens ${terms.changeRequestPlural}. This repository has none yet.` : 'A crew without an account of its own cannot start.')
      // One primary action on the page: on GitLab not this one while the accounts line is still open.
      const addCrew = none || (crews.isSuccess && !without.length)
        ? <Btn primary={none && !(canPlan && has('role_accounts', 'todo'))} onClick={() => openCrewEditor()} data-testid="ee-repo-add-crew"><Plus size={13} />Add a crew</Btn> : undefined
      // GitHub: a crew's App is created in the pass: with the others while the accounts line is open, else here.
      if (ready && without.length && ghPass.data) {
        const waits = has('role_accounts', 'todo') ? crewsWaitText(ghPass) : null
        if (waits) return <Line key={key} item={{ ...item, state: 'wait' }} title={title} detail={waits} action={<Badge variant="muted">waiting</Badge>} />
        const gh = githubLine(ghPass, { mode: 'crews', owner: repoRef.owner, repo: repoRef.repo, host: repoRef.host, paste: without.map((c) => crewRow(c, 'compact')) })
        if (gh) return <Line key={key} item={item} title={gh.title} detail={gh.detail} action={gh.action}>{gh.body}</Line>
      }
      if (!ready || !canPlan || !without.length) {
        return (
          <Line key={key} item={item} title={title} detail={none && canPlan && rolePlan.data?.can_create ? `${text} ${CREATE_COPY.crewAccountComes}` : text} action={addCrew}>
            {ready && without.length ? without.map((c) => crewRow(c, 'compact')) : null}
          </Line>
        )
      }
      if (crewPlans.some((p) => p.isLoading)) return <Line key={key} item={item} title={title} detail={text} />
      // Each crew by its own plan: created for the person where that is allowed, pasted where it is not.
      const planned = without.map((c, n) => {
        const plan = crewPlans[n]?.data
        return { crew: c, plan, account: crewAccountOf(plan, c) }
      })
      const can = planned.filter((p) => p.account)
      const cannot = planned.filter((p) => !p.account)
      const accounts = can.map((p) => p.account!)
      const refused = cannot.filter((p) => p.plan && !p.plan.can_create)
      return (
        <Line key={key} item={item} title={title} detail={text}
          action={can.length ? createButton(crewRun, can.length === 1 ? CREATE_COPY.crewButton : CREATE_COPY.crewsButton, accounts, can[0].plan?.expires_at, 'ee-repo-create-crew-accounts') : addCrew}>
          {/* Several crews: one row each with its state, as on the accounts line. */}
          {can.length > 1 ? <AccountRows rows={accounts.map((a) => ({ account: a, label: a.crew.name, state: rowState(crewRun, a) }))} /> : null}
          {can.map((p) => <div key={p.crew.id} className="text-[12px] text-muted max-w-2xl" data-testid={`ee-create-crew-sentence-${p.crew.id}`}>{crewCreateSentence(p.account!, whereOf(p.plan!))}</div>)}
          {failureOf(crewRun, accounts)}
          {crewRun.shorter ? <ShorterExpiry expiresAt={crewRun.shorter} count={accounts.length} /> : null}
          {can.length && !crewRun.busy ? (
            <details className="text-[12px] text-muted" data-testid="ee-create-crew-paste">
              <summary className="cursor-pointer select-none underline">{can.length === 1 ? CREATE_COPY.pasteOne : CREATE_COPY.pasteAll}</summary>
              <div className="mt-2 flex flex-col gap-2">{can.map((p) => crewRow(p.crew, 'compact'))}</div>
            </details>
          ) : null}
          {refused.length ? <CannotCreate reason={refused[0].plan!.reason} context={{ project, count: refused.length, ...asOf(refused[0].plan) }} /> : null}
          {cannot.map((p) => crewRow(p.crew, 'compact'))}
        </Line>
      )
    }

    if (item.key === 'access_check') {
      const result: (StoredVerify & { at: string }) | undefined = storedCheck.data?.at ? { ...storedCheck.data, at: storedCheck.data.at } : undefined
      const problems: SetupProblem[] = result ? [...result.problems, ...result.warnings] : []
      const run = () => st.binding && verify.mutate(st.binding)
      const busy = verify.isPending
      if (item.state === 'wait') {
        return <Line key={key} item={item} title={title} detail={item.detail || 'Runs when the accounts above are saved.'} action={<Badge variant="muted">waiting</Badge>} />
      }
      if (item.state === 'done') {
        // When it passed, in words: from the stored result, else from the time the line itself carries.
        const at = result?.at ?? /(\d{4}-\d\d-\d\dT[\d:.]+(?:Z|[+-]\d\d:\d\d)?)/.exec(item.detail)?.[1]
        return (
          <Line key={key} item={item} title={title} detail={at ? `Passed ${whenText(at)}.` : item.detail}
            action={<LinkBtn onClick={run} disabled={busy} data-testid="ee-repo-verify">{busy ? 'Checking…' : 'Check again'}</LinkBtn>}>
            {verify.error ? <SetupErrorBox error={verify.error} host={forge?.host} /> : null}
          </Line>
        )
      }
      const ran = item.state !== 'todo'
      return (
        <Line key={key} item={item} title={title}
          detail={item.detail || (ran ? 'The last check found a problem.' : 'Signs in as every account and checks what it may do in this repository.')}
          action={<Btn onClick={run} disabled={busy} data-testid="ee-repo-verify"><RefreshCw size={13} />{busy ? 'Checking…' : ran ? 'Check again' : 'Check access'}</Btn>}>
          {ran && problems.length ? problems.map((p, n) => {
            const c = problemCopy(p.code, forge?.host)
            const link = fixLink(p.code, repoRef) ?? appPermissionsLink(p)
            const who = p.role?.split(',').map((r) => (r.startsWith('crew:') ? `crew ${crewList.find((x) => x.id === r.slice(5))?.name ?? r.slice(5)}` : r)).join(', ')
            return (
              <div key={`${p.code}-${n}`} className="rounded-md border border-border bg-bg-elevated p-3 text-[13px]" data-code={p.code} data-testid="ee-repo-verify-problem">
                <div className="text-text-strong font-medium">{who ? `${who}: ` : ''}{c.title}</div>
                <div className="text-text">{fixFor(c.fix, repoRef.provider === 'gitlab' ? 'gitlab' : 'github')}</div>
                {link ? (
                  <div className="mt-1">
                    <a href={link.href} target="_blank" rel="noreferrer noopener" className="text-[13px] text-accent underline cursor-pointer inline-flex items-center gap-1">
                      {link.label}<ExternalLink className="lucide-inline" aria-hidden="true" />
                    </a>
                  </div>
                ) : null}
              </div>
            )
          }) : null}
          {ran && result ? <div className="text-[12px] text-muted" data-testid="ee-repo-verify-when">Checked {whenText(result.at)}.</div> : null}
          {verify.error ? <SetupErrorBox error={verify.error} host={forge?.host} /> : null}
        </Line>
      )
    }

    // The factory's merger is the merger step: factory.yml decides who approves, so the line is read-only.
    if (item.key === 'approvers' && item.code === 'factory_decides') {
      return <Line key={key} item={item} title={title} detail={item.detail} />
    }

    if (item.key === 'approvers') {
      const humans = binding?.humans ?? []
      const other = all.find((b) => b.id !== st.binding && b.forge === forgeId && (b.humans ?? []).length)
      const editing = item.state !== 'done' || !!open[key]
      // What the binding names today; the line's own text may differ (a rule file can narrow it).
      const value = people ?? humans.join(', ')
      const save = () => {
        const p = parseApprovers(value)
        setPeopleInvalid(p.error)
        if (!p.error) approvers.mutate(p.humans)
      }
      return (
        <Line key={key} item={item} title={item.state === 'bad' ? item.detail || title : title}
          detail={item.state === 'done' ? item.detail || humans.join(', ') : item.state === 'bad' ? 'Nothing is merged until a person who can approve is named.' : item.detail || 'Nothing is merged until one of these people approves.'}
          action={item.state === 'done'
            ? <LinkBtn onClick={() => { setPeople(null); setPeopleInvalid(null); toggle(key) }} aria-expanded={!!open[key]} data-testid="ee-repo-toggle-approvers">{open[key] ? 'Close' : 'Change'}</LinkBtn>
            : other && !humans.length ? <Btn onClick={() => approvers.mutate(other.humans ?? [])} disabled={approvers.isPending} data-testid="ee-repo-approvers-same">Use the same as {other.project}</Btn> : undefined}>
          {editing && ready ? (
            <div className="flex flex-col gap-1">
              <label htmlFor="ee-repo-approvers" className="text-[12px] font-semibold text-text-strong">People whose approval counts</label>
              <div className="flex items-center gap-2 max-w-xl">
                <Input id="ee-repo-approvers" value={value} onChange={(e) => setPeople(e.target.value)} spellCheck={false} autoComplete="off"
                  placeholder={`${terms.providerName} user names, separated by commas`} data-testid="ee-repo-approvers" />
                <Btn onClick={save} disabled={approvers.isPending} data-testid="ee-repo-approvers-save">{approvers.isPending ? 'Saving…' : 'Save'}</Btn>
              </div>
              <div className="text-[12px] text-muted">Crews and the merger never count.</div>
              {peopleInvalid ? <div className="text-[13px] text-danger" role="alert" data-testid="ee-repo-approvers-invalid">{peopleInvalid}</div> : null}
            </div>
          ) : null}
          {approvers.error ? <SetupErrorBox error={approvers.error} host={forge?.host} /> : null}
        </Line>
      )
    }

    if (item.key === 'merging') {
      const busy = merger.isPending
      const error = merger.error ? <SetupErrorBox error={merger.error} host={forge?.host} /> : null
      if (item.state === 'done') {
        return (
          <Line key={key} item={item} title={title}
            detail={item.last_merge ? `On. Last merge: ${item.last_merge.ref}, ${agoText(item.last_merge.at)}.` : item.detail || 'On.'}
            action={<LinkBtn onClick={() => merger.mutate(false)} disabled={busy} data-testid="ee-repo-merging-off">Turn off</LinkBtn>}>{error}</Line>
        )
      }
      if (item.state === 'todo' || item.state === 'wait') {
        const blocked = item.state === 'wait' || !has('approvers', 'done', 'warn')
        const why = 'Name who approves first.'
        const detail = item.detail || `Off. Approved ${terms.changeRequestPlural} stay open.`
        return (
          <Line key={key} item={item} title={title}
            detail={blocked && !has('approvers', 'done', 'warn') && !detail.includes(why) ? `${detail} ${why}` : detail}
            action={(
              <>
                <span id={mergeNote} className="sr-only">{blocked ? (has('approvers', 'done', 'warn') ? item.detail || 'Finish the lines above first.' : why) : ''}</span>
                {/* `primary` only for its disabled look: a muted, borderless button. */}
                <Btn primary={blocked} onClick={() => merger.mutate(true)} disabled={blocked || busy || askYes} aria-describedby={mergeNote}
                  title={blocked ? (has('approvers', 'done', 'warn') ? item.detail || 'Finish the lines above first.' : why) : undefined} data-testid="ee-repo-merging-on">Turn on</Btn>
              </>
            )}>{error}{askYes && st.binding ? (
              <FactoryMerger binding={st.binding} autoStart onHold={noHold} onClose={() => setAskYes(false)}
                afterApply={() => repoSetupApi.setMerger(st.binding!, true)} onDone={() => { setAskYes(false); void refresh() }} />
            ) : null}</Line>
        )
      }
      // Warning or problem: whether it merges is what the line says; turning it off is always safe.
      return (
        <Line key={key} item={item} title={item.state === 'bad' ? item.detail || title : title}
          detail={item.state === 'bad' ? 'Turn merging off until this is fixed, or fix it and check again.' : item.detail}
          action={<Btn onClick={() => merger.mutate(false)} disabled={busy} data-testid="ee-repo-merging-off">Turn off</Btn>}>{error}</Line>
      )
    }

    // #708: the factory arrived in a repository this gateway merges by the built-in rule, and nothing
    // merges until a yes: "Switch to the factory's merger". Elsewhere "Merges here" asks the same yes.
    // Kept open while its plan or result is shown: a partial change turns the line under it.
    if (item.key === 'factory' && st.binding && (item.code === 'factory_merger_not_used' || factoryHeld)) {
      return <Line key={key} item={item} title={title} detail={item.detail}><FactoryMerger binding={st.binding} onDone={refresh} onHold={setFactoryHeld} /></Line>
    }
    return <Line key={key} item={item} title={isBad ? item.detail || title : title} detail={isBad ? '' : item.detail} />
  }

  const h = header(st, lines, terms.changeRequestPlural, terms.providerName)
  // Problems first, the rest in the order given.
  const items = lines.map((item, i) => ({ item, i })).sort((a, b) => Number(b.item.state === 'bad') - Number(a.item.state === 'bad'))
  const loadError = forges.error || creds.error || bindings.error || crews.error

  return (
    <section ref={sectionRef} className="rounded-xl border border-border bg-bg-elevated p-5 shadow-sm mb-6" data-testid="ee-repo-setup" data-status={st.binding ? st.status : 'unbound'} data-linked={linked ? 'accounts' : undefined}>
      <div className="flex items-center gap-2 mb-1 flex-wrap">
        <h2 className="text-[15px] font-semibold text-text-strong">{h.title}</h2>
        {h.badge}
        {!st.binding ? (
          <span className="ml-auto flex items-center gap-2">
            <Btn primary onClick={() => finish.mutate()} disabled={finish.isPending} data-testid="ee-repo-finish">{finish.isPending ? 'Finishing…' : 'Finish setup'}</Btn>
          </span>
        ) : null}
      </div>
      <p className="text-[13px] text-muted mb-3">{h.text}</p>
      {/* #687: the counter's steps by name, so "1 of 7 done" says which seven. */}
      <p className="text-[12px] text-muted mb-3" data-testid="ee-repo-steps">{stepList(lines)}</p>
      {st.copy ? <CopyBehindLine copy={st.copy} project={project} /> : null}
      {states.isError ? (
        <p className="text-[13px] text-warn mb-3" role="status" data-testid="ee-repo-setup-stale">
          The state could not be refreshed, so the lines below may be out of date.{' '}
          <LinkBtn onClick={() => void states.refetch()} disabled={states.isFetching}>Try again</LinkBtn>
        </p>
      ) : null}
      {finish.error ? (
        // The same words the connect dialog uses for a refused connect.
        <div className="mb-3">
          <ConnectError
            code={finish.error instanceof SetupApiError ? finish.error.code : ''} message={finish.error.message}
            context={{
              kind: repoRef.provider === 'gitlab' ? 'gitlab' : 'github', host: repoRef.host || (repoRef.provider === 'gitlab' ? 'gitlab.com' : 'github.com'),
              project: `${repoRef.owner}/${repoRef.repo}`, status: finish.error instanceof SetupApiError ? finish.error.status : undefined,
            }}
          />
        </div>
      ) : null}
      {loadError ? <div className="mb-3"><SetupErrorBox error={loadError} host={repoRef.host} /></div> : null}
      <ul className="flex flex-col gap-2">{items.map(({ item, i }) => line(item, i))}</ul>
      {st.binding && forge ? <MergeTriageBlock binding={st.binding} project={project} forgeKind={forge.kind} host={forge.host}
        showAppAccount={linked === 'app-account'} /> : null}
      {adding ? <CrewEditor open onClose={() => void closeCrewEditor()} onSaved={(c) => { savedCrew.current = { id: c.id, name: c.name } }} crew={editingCrew} /> : null}
    </section>
  )
}

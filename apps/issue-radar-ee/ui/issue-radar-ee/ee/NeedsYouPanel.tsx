/**
 * EE: what needs the person, on the Overview. Three pieces, each mounted with one
 * line in `views/OverviewView.tsx`:
 *
 *   NeedYouTile       the count, and in one line what it means (or what has stopped)
 *   NeedsYouPanel     the list grouped by what the person does (Stopped, Approve,
 *                     Answer, Design), one action per row, and "On its own today";
 *                     Approve and "Set the tier" act in the row (#143)
 *   useInProgressTile the In progress tile of the numbers row
 *
 * Everything is read from `GET /needs-you` and `GET /needs-you/numbers`
 * (`needsYouApi.ts`); every sentence comes from `issuesCopy.ts`. Text that came
 * from the code host is rendered as text.
 */
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ChevronDown, CircleAlert, CircleCheck, CircleDot, FileDiff, GitMerge, GitPullRequest, Image as ImageIcon,
  Loader2, MessageSquare, PencilRuler, Route, ThumbsUp, Wrench, type LucideIcon,
} from 'lucide-react'

import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '../../../components/ui/dropdown-menu'

import { safeHttpUrl } from '../../../lib/safeUrl'
import { issueRadarApi, SetupApiError } from '../api'
import { useIssueRadar } from '../context'
import { relativeTimeOrDate, resolveAiLanguage } from '../lib/format'
import { providerTerms } from '../lib/links'
import { onRepoHost } from './designApi'
import { takeNeedsRoute, takeNeedsRow } from './needsLink'
import * as copy from './issuesCopy'
import OpenReadMark from './OpenReadMark'
import RouteChatButton from './RouteChatButton'
import { ReviewsLine } from './ReviewLines'
import type { GroupKey } from './issuesCopy'
import {
  mergerSilent, needsYouApi, needsYouKey, needsYouNumbersKey, tierOptions, useNeedsYou, useNeedsYouNumbers,
  type NeedsYouGroup, type NeedsYouRow, type OnItsOwnItem,
} from './needsYouApi'
import { i18nT } from '../../../i18n/t'
import { setPlaceParts, usePlacePart } from './placeStore'
import { showNeedsYouRow } from './needsYouFilter'

/** The list's element: the tile moves focus to it. */
const LIST_ID = 'ee-needs-you-list'

const GROUP_ICONS: Record<GroupKey, LucideIcon> = {
  stopped: Wrench, approve: ThumbsUp, fix: CircleAlert, route: Route, answer: MessageSquare, design: PencilRuler,
}

/** `14:05`, and with the day when that is not today: `Nov 9, 14:05`. */
const clock = (at: string | null) => {
  const d = new Date(at ?? '')
  if (Number.isNaN(d.getTime())) return ''
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
  return d.toDateString() === new Date().toDateString() ? time : `${d.toLocaleDateString([], { month: 'short', day: 'numeric' })}, ${time}`
}

/** The first row of the Overview: how many things wait for the person. */
export function NeedYouTile() {
  const { active, refresh, refreshing, openSettings } = useIssueRadar()
  const q = useNeedsYou(active)
  const numbers = useNeedsYouNumbers(active)
  // Whether crews run on a finished setup: the list's own `working`. Before the list is read the tile says nothing about the crews.
  const setup = copy.setupStateOf(q.data?.working)
  // The list is built from the issue cache: once a refresh of the issues has ended
  // (this tile's Refresh or the page's own button), read both routes again.
  const wasRefreshing = useRef(false)
  useEffect(() => {
    if (wasRefreshing.current && !refreshing) { void q.refetch(); void numbers.refetch() }
    wasRefreshing.current = refreshing
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshing])
  const d = q.data
  // #50 (the rule of #40): a list built from an old cache, as after a gateway restart,
  // reads the code host once by itself when the Overview opens, with the refresh mark
  // until that read answers. Once per repository and opening; a failed read stays as it was.
  // The mark belongs to that read only: it goes when the read ends, and a refresh the
  // person starts afterwards shows none.
  const autoRead = useRef<string | null>(null)
  const [reading, setReading] = useState(false)
  const repoKey = `${active?.owner ?? ''}/${active?.repo ?? ''}`
  useEffect(() => {
    if (!d?.stale || refreshing || autoRead.current === repoKey) return
    autoRead.current = repoKey
    setReading(true)
    refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [d?.stale, repoKey])
  const autoStarted = useRef(false)
  useEffect(() => {
    if (!reading) { autoStarted.current = false; return }
    if (refreshing) autoStarted.current = true
    else if (autoStarted.current) setReading(false)
  }, [reading, refreshing])
  // Out of date: built from an old cache, or the last read failed and this is the one before.
  const old = !!d && (d.stale || q.isError)
  const unfinished = !!d && !old && !d.headline && setup !== 'done' && setup !== 'unknown'
  const tone = !d || old ? 'text-muted' : d.headline ? 'text-danger' : unfinished ? 'text-warn'
    : d.counts.total > 0 ? 'text-accent' : setup === 'done' ? 'text-ok' : 'text-muted'
  let sub: ReactNode = ''
  if (d && old) {
    // An old list may hide what needs the person: say how old, never "nothing".
    sub = (
      <>
        {d.headline ? `${copy.tileSub(d.counts.total, d.headline, setup)} · ` : ''}
        {copy.staleReasonText(q.isError ? undefined : d.stale_reason, clock(d.as_of), providerTerms(active))}{' · '}
        <span className="text-accent underline">{copy.OVERVIEW.refresh}</span>
      </>
    )
  } else if (d) sub = copy.tileSub(d.counts.total, d.headline, setup)
  else if (q.isError) sub = copy.OVERVIEW.unavailable
  // Pressing the tile reads an old list again, opens the settings of a repository whose
  // setup is not finished, or moves to the list when there is one.
  // With neither it stays a button that does nothing (`aria-disabled`, not `disabled`
  // and not another element: focus stays where it is when the list changes).
  const press = d && old
    ? () => { if (!refreshing) refresh(); void q.refetch() }
    : unfinished
      ? () => openSettings({ kind: 'repo', ...active })
      : d && d.counts.total > 0
        ? () => { setPlaceParts({ needsYou: true }); document.getElementById(LIST_ID)?.focus() }  // #142: `#/overview/needs-you`
        : null
  return (
    <button
      type="button" data-testid="ee-need-you-tile" onClick={() => press?.()}
      aria-disabled={!press || undefined} aria-busy={refreshing || q.isFetching || undefined}
      title={d && old ? copy.OVERVIEW.refresh : unfinished ? copy.actionLabel({ type: 'repair', label_key: 'open_settings' }) : press ? copy.OVERVIEW.toList : undefined}
      className={`flex-1 text-left rounded-xl border border-border bg-bg-elevated shadow-sm p-4 flex items-center gap-4 transition-colors ${
        press ? 'cursor-pointer hover:border-border-strong' : 'cursor-default'}`}
    >
      <span className={`text-[26px] font-bold leading-none tabular-nums ${tone}`}>{d ? d.counts.total : '–'}</span>
      <span className="block">
        <span className="block text-[13px] font-medium text-text">
          {copy.OVERVIEW.tileTitle}
          {reading && <> <OpenReadMark provider={providerTerms(active).providerName} testId="ee-need-you-open-read" /></>}
        </span>
        <span className="block text-[11px] text-muted mt-0.5">{sub}</span>
      </span>
    </button>
  )
}

/** The In progress tile, shaped like the other tiles of the numbers row. */
export function useInProgressTile() {
  const { active } = useIssueRadar()
  const n = useNeedsYouNumbers(active).data?.in_progress
  return { key: 'in_progress', label: copy.OVERVIEW.inProgress, value: n ? n.total : '–', sub: n ? copy.inProgressText(n) : '' }
}

const WEEK_METRICS: copy.WeekMetric[] = ['rounds', 'hours_to_merge', 'person_clicks']

/** The week's numbers (#101): three tiles after In progress, each the 7-day median. Hovering
 *  a tile, or tapping it, opens the list of the merge requests behind it, each with its value. */
export function WeekTiles() {
  const ctx = useIssueRadar()
  const terms = providerTerms(ctx.active)
  const week = useNeedsYouNumbers(ctx.active).data?.week
  const [open, setOpen] = useState<copy.WeekMetric | null>(null)
  if (!week) return null
  return (
    <>
      {WEEK_METRICS.map((metric) => {
        const n = week[metric]
        const shown = open === metric && !!n?.items.length
        return (
          <div
            key={metric}
            data-testid={`ee-week-${metric}`}
            className="relative"
            onMouseEnter={() => setOpen(metric)}
            onMouseLeave={() => setOpen((o) => (o === metric ? null : o))}
          >
            <button
              type="button"
              aria-expanded={shown}
              onClick={() => setOpen(metric)}
              className="w-full h-full text-left rounded-xl border border-border bg-bg-elevated shadow-sm p-4 hover:border-border-strong cursor-pointer transition-colors"
            >
              <div className="text-[26px] font-bold text-text leading-none tabular-nums">{n ? n.median : '–'}</div>
              <div className="text-[12px] text-muted mt-1.5">{copy.WEEK_LABEL[metric]}</div>
              <div className="text-[11px] text-muted opacity-60 mt-0.5">{copy.weekText(n ? n.count : null, week.why?.[metric], terms)}</div>
            </button>
            {shown && n && (
              <ul
                data-testid={`ee-week-${metric}-list`}
                className="absolute z-20 left-0 top-full mt-1 min-w-full max-h-64 overflow-y-auto rounded-lg border border-border bg-bg-elevated text-text shadow-lg p-2 flex flex-col gap-1 text-[12px]"
              >
                {n.items.map((item) => (
                  <li key={item.number}>
                    <button
                      type="button"
                      onClick={() => { ctx.setSelectedPull(item.number); ctx.openPulls() }}
                      className="w-full flex items-center justify-between gap-3 cursor-pointer hover:text-accent"
                    >
                      <span className="font-bold text-accent">{terms.sigil}{item.number}</span>
                      <span className="tabular-nums text-muted">{copy.weekValue(metric, item.value)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )
      })}
    </>
  )
}

/** The merger runs about once a minute: after two, an approval that did not merge needs a word. */
const NOT_COUNTED_AFTER_MS = 120_000

/**
 * #618: a group shows its first rows and "Show N more", so one long group does not push the
 * others off the screen. Stopped is always whole: its rows say what keeps the factory from working.
 */
const FOLD = 3
const folds = (g: NeedsYouGroup) => g.key !== 'stopped' && g.rows.length > FOLD

/**
 * The groups the person opened, kept in the browser. Its storage belongs to the page's address,
 * so each gateway keeps its own.
 */
const OPEN_KEY = 'issue-radar-ee:needs-you-open'

function loadOpen(): Set<string> {
  try {
    const raw: unknown = JSON.parse(window.localStorage.getItem(OPEN_KEY) ?? '[]')
    return new Set(Array.isArray(raw) ? raw.filter((k): k is string => typeof k === 'string') : [])
  } catch {
    return new Set()
  }
}

function storeOpen(open: Set<string>): void {
  try {
    window.localStorage.setItem(OPEN_KEY, JSON.stringify([...open]))
  } catch {
    // a browser that keeps nothing shows every group folded next time
  }
}

/** How a bell's address names a row (`needsLink.ts`): `pull-61` or `issue-131`, and a route row by its key. */
const needsRefOf = (row: NeedsYouRow) => (row.ref ? `${row.ref.type === 'pull' ? 'pull' : 'issue'}-${row.ref.number}` : undefined)
const routeKeyOf = (row: NeedsYouRow) => (row.route ? `${row.route.kind}:${row.route.parent ?? 0}:${row.route.step ?? 0}` : undefined)

const BUTTON = 'flex-shrink-0 whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all'
const PRIMARY = 'bg-accent text-accent-fg border-accent'
const PLAIN = 'border-border bg-transparent text-text'

/** The list and the "On its own today" line. */
export default function NeedsYouPanel() {
  const ctx = useIssueRadar()
  const { active } = ctx
  const terms = providerTerms(active)
  const q = useNeedsYou(active)
  const numbers = useNeedsYouNumbers(active).data
  const d = q.data

  // Approve: what was approved here and when (by number and head), what is being sent, what was refused.
  const [approved, setApproved] = useState<Record<string, number>>({})
  const [busy, setBusy] = useState<number | null>(null)
  const sending = useRef(false) // two fast clicks see the same render: the ref stops the second
  const [errors, setErrors] = useState<Record<number, string>>({})
  const sigilOf = (row: NeedsYouRow) => (row.ref?.type === 'pull' ? terms.sigil : '#')

  const approve = async (row: NeedsYouRow) => {
    if (!row.ref || !row.approve || sending.current) return
    const number = row.ref.number
    sending.current = true
    setBusy(number)
    setErrors(({ [number]: _gone, ...rest }) => rest)
    try {
      await needsYouApi.approve(active, number, row.approve.head_sha)
      setApproved((a) => ({ ...a, [`${number}:${row.approve?.head_sha}`]: Date.now() }))
    } catch (e) {
      const code = e instanceof SetupApiError ? e.code : ''
      setErrors((x) => ({ ...x, [number]: copy.errorCopy(code, { ref: `${sigilOf(row)}${number}`, words: terms }) }))
    } finally {
      sending.current = false
      setBusy(null)
      // Also after a refusal: a moved head shows its new facts.
      void q.refetch()
    }
  }

  // Set the tier (#143): the same call as the issue's page, made from the row; the page stays where it is.
  // The row says it is being set, then that it is set, until the list read again no longer has it.
  const client = useQueryClient()
  const [tiering, setTiering] = useState<number | null>(null)
  const [tiered, setTiered] = useState<Record<number, string>>({})
  const tierSending = useRef(false)
  const setTier = async (row: NeedsYouRow, tier: string) => {
    if (row.ref?.type !== 'issue' || tierSending.current) return
    const number = row.ref.number
    tierSending.current = true
    setTiering(number)
    setErrors(({ [number]: _gone, ...rest }) => rest)
    try {
      await needsYouApi.setTier(active, number, tier)
      setTiered((t) => ({ ...t, [number]: tier }))
    } catch (e) {
      // In the words of the issue's page. The tier set with the label left: picking it again finishes it.
      const said = e instanceof SetupApiError
        ? e.code === 'tier_set_label_kept' ? copy.PAGE_COPY.tierKept(copy.tierText(e.extra?.tier ?? tier)) : copy.refusalText(e)
        : copy.errorCopy('')
      setErrors((x) => ({ ...x, [number]: said }))
    } finally {
      tierSending.current = false
      setTiering(null)
      // Also after a refusal: the list, its counts and the issues read again.
      void client.invalidateQueries({ queryKey: needsYouKey(active) })
      void client.invalidateQueries({ queryKey: needsYouNumbersKey(active) })
      void client.invalidateQueries({ queryKey: ['issue-radar-ee', 'issues'] })
    }
  }
  const tiers = tierOptions(d?.tiers, (ctx.repoLabels ?? []).map((l) => l.name))

  /**
   * EE (#347): the issue or merge request a row leads to. A route row that names none of its own ("the
   * route is gone", "the routes of this repository are not kept") leads to the step it is about, else the
   * task's parent.
   */
  const refOf = (row: NeedsYouRow) => {
    if (row.ref) return row.ref
    const number = row.route ? (row.route.step ?? row.route.parent) : null
    return number != null ? { type: 'issue' as const, number } : null
  }
  const openRef = (row: NeedsYouRow) => {
    const ref = refOf(row)
    if (!ref) return
    // #140: the list opens on this section's items, whatever filters the last visit left.
    showNeedsYouRow(ctx, { kind: row.kind, ref, route: row.route })
  }

  /** The one action of a row; Approve acts here (and Set the tier, beside Open), every other one opens the page where it is done. */
  const act = (row: NeedsYouRow) => {
    if (row.action.type === 'approve') return void approve(row)
    if (row.action.type === 'repair') {
      const target = row.action.target
      const crewId = (typeof target === 'object' && target?.crew) || row.crew?.id
      if (row.kind === 'crew_paused') return ctx.openCrews(crewId ? { kind: 'crew', id: crewId } : undefined)
      return ctx.openSettings({ kind: 'repo', ...active })
    }
    openRef(row)
  }

  const summaries = useSummaries()

  // The bell's note names a row (`?needs=pull-61`, needs_you_notify.py): once the list has it, bring it into view.
  // #347: a route row is named by its key (`route=question:300:304`), because several route rows can name one issue;
  // the key wins over `needs`. A key the list does not have brings nothing into view.
  const wantedRoute = useRef(takeNeedsRoute())
  const wanted = useRef(takeNeedsRow())
  // #618: the groups opened past their first rows. A group a link opens is not stored: the stored
  // choice stays the person's own.
  const [opened, setOpened] = useState<Set<string>>(loadOpen)
  const toggle = (key: string) => {
    const open = !opened.has(key)
    // Only the clicked group changes in what is kept: a group a link opened stays out of it.
    const kept = loadOpen()
    if (open) kept.add(key)
    else kept.delete(key)
    storeOpen(kept)
    setOpened((o) => {
      const next = new Set(o)
      if (open) next.add(key)
      else next.delete(key)
      return next
    })
  }
  useEffect(() => {
    if (!d || !(wantedRoute.current || wanted.current)) return
    // A row the address names may be one a folded group hides: open the group, then find the row.
    const asked = (row: NeedsYouRow) => (wantedRoute.current ? routeKeyOf(row) === wantedRoute.current : needsRefOf(row) === wanted.current)
    const hiding = d.groups.find((g) => folds(g) && !opened.has(g.key) && g.rows.slice(FOLD).some(asked))
    if (hiding) {
      setOpened((o) => new Set(o).add(hiding.key))
      return
    }
    const el = wantedRoute.current
      ? document.querySelector<HTMLElement>(`[data-route-key="${wantedRoute.current}"]`)
      : document.querySelector<HTMLElement>(`[data-needs-ref="${wanted.current}"]`)
    if (!el) return
    wanted.current = null
    wantedRoute.current = null
    el.scrollIntoView?.({ block: 'center' })
    el.focus({ preventScroll: true })
  }, [d, opened])

  const groups = d?.groups.filter((g) => g.rows.length > 0) ?? []
  // #142: opened by `#/overview/needs-you`, the list is where the page goes.
  const [askedList] = usePlacePart('needsYou')
  const hasList = !!d && groups.length > 0
  useEffect(() => { if (askedList && hasList) document.getElementById(LIST_ID)?.focus() }, [askedList, hasList])
  const first = groups[0]?.rows[0]
  const view = (g: NeedsYouGroup) => (
    <Group
      key={g.key} group={g} hidden={folds(g) ? g.rows.length - FOLD : 0} open={opened.has(g.key)}
      onToggle={() => toggle(g.key)}
    >
      {(folds(g) && !opened.has(g.key) ? g.rows.slice(0, FOLD) : g.rows).map((row, i) => {
        const label = copy.actionLabel(row.action, { kind: row.kind, words: terms })
        const href = row.action.type === 'open_final' && typeof row.action.target === 'string' ? onRepoHost(row.action.target, active) : null
        const tone = row === first ? PRIMARY : PLAIN
        const approvedAt = row.ref && row.approve ? approved[`${row.ref.number}:${row.approve.head_sha}`] : undefined
        const done = approvedAt !== undefined
        const button = done
          ? <span className="flex-shrink-0 inline-flex items-center gap-1 text-[12px] text-ok"><CircleCheck size={13} />{copy.APPROVE_CARD.approved}</span>
          : href
            ? <a href={href} target="_blank" rel="noreferrer" className={`${BUTTON} ${tone}`}>{label}</a>
            : (
              // Only Approve waits for an approval in flight; the other rows stay usable.
              <button type="button" onClick={() => act(row)} aria-disabled={(row.action.type === 'approve' && busy !== null) || undefined} className={`${BUTTON} ${tone} aria-disabled:opacity-60`}>
                {row.ref && busy === row.ref.number ? copy.APPROVE_CARD.approving : label}
              </button>
            )
        const leadRef = refOf(row)
        const lead = leadRef
          ? <button type="button" onClick={() => openRef(row)} className="font-bold text-accent flex-shrink-0 cursor-pointer">{leadRef.type === 'pull' ? terms.sigil : '#'}{leadRef.number}</button>
          : <span className="font-bold text-accent flex-shrink-0">{row.title || copy.stoppedWho(row.stopped?.who)}</span>
        const key = `${row.kind}:${row.ref?.number ?? ''}:${i}`
        const tierRow = row.action.type === 'set_tier' && row.ref?.type === 'issue' ? row.ref.number : null
        const actions = tierRow === null ? button : (
          <div className="flex-shrink-0 flex items-center gap-2">
            {tiered[tierRow] !== undefined
              ? <span role="status" className="inline-flex items-center gap-1 text-[12px] text-ok"><CircleCheck size={13} aria-hidden />{copy.PAGE_COPY.tierSet(copy.tierText(tiered[tierRow]), (d?.tiers?.design ?? []).some((t) => t.toLowerCase() === tiered[tierRow].toLowerCase()))}</span>
              : tiering === tierRow
                ? <span role="status" className="inline-flex items-center gap-1 text-[12px] text-muted"><Loader2 size={13} className="animate-spin" aria-hidden />{copy.TIER_CARD.setting}</span>
                : (
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <button type="button" aria-disabled={tiering !== null || undefined} className={`${BUTTON} ${tone} aria-disabled:opacity-60`}>
                        {label}<ChevronDown size={13} aria-hidden="true" />
                      </button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      {tiers.length === 0 && <DropdownMenuItem disabled>{copy.PAGE_COPY.noTiers}</DropdownMenuItem>}
                      {tiers.map((t) => (
                        <DropdownMenuItem key={t} onSelect={() => void setTier(row, t)}>{copy.tierText(t)}</DropdownMenuItem>
                      ))}
                    </DropdownMenuContent>
                  </DropdownMenu>
                )}
            <button type="button" onClick={() => openRef(row)} className={`${BUTTON} ${PLAIN}`}>{copy.TIER_CARD.open}</button>
          </div>
        )
        if (row.kind === 'approve' && row.approve) {
          return (
            <ApproveCard
              key={key} row={row} lead={lead} button={button} error={row.ref ? errors[row.ref.number] : undefined}
              summary={row.approve.summary ?? summaries.text(row)}
              summarizing={summaries.asking(row)} onSummarize={() => summaries.ask(row)} onOpen={() => openRef(row)}
              // Approved here, and the merger had its time: the row is still listed, so say why.
              note={approvedAt !== undefined && Date.now() - approvedAt > NOT_COUNTED_AFTER_MS ? copy.APPROVE_CARD.notCounted(row.reason) : undefined}
            />
          )
        }
        // A Stopped row: who (in place of a number), what is broken, what stands still,
        // each as the route sends it.
        const stopped = row.stopped
        const line = stopped
          ? stopped.consequence || copy.stoppedConsequence(stopped.who, terms)
          : copy.rowReason(row.kind, {
            reason: row.reason, crew: copy.crewLabel(row.crew?.name), tier: row.tier, line: row.route?.line,
            checks: row.checks_state ?? row.approve?.checks?.state,
          })
        return (
          <div key={key} data-testid={`ee-needs-you-row-${row.kind}`} data-needs-ref={needsRefOf(row)} data-route-kind={row.route?.kind} data-route-key={routeKeyOf(row)} tabIndex={-1} className="rounded-lg border border-border bg-card p-3 flex items-center gap-3 focus:outline-none focus:ring-2 focus:ring-accent">
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-1.5 text-[12px] text-muted">{lead}</div>
              <div className="text-[13px] leading-snug text-text truncate">{stopped ? row.reason : row.title}</div>
              {line && <div className="text-[12px] text-muted leading-snug">{line}</div>}
              {tierRow !== null && errors[tierRow] && <div role="alert" className="text-[12px] text-danger leading-snug">{errors[tierRow]}</div>}
            </div>
            {actions}
            {/* EE (#441): a chat about the issue this row names, and its route. A `part` ref (a step of a handed-over design) is an issue on the forge, as `issue` is; only a `pull` ref is a merge request, which has no route. */}
            {leadRef && leadRef.type !== 'pull' && (
              <RouteChatButton
                key={`route-chat-${leadRef.number}`} repoRef={active} testId={`ee-row-route-chat-${leadRef.number}`}
                target={{ number: leadRef.number, title: row.ref && row.ref.type !== 'pull' ? row.title : undefined }}
              />
            )}
          </div>
        )
      })}
    </Group>
  )

  // Something has stopped: one column, the broken part first. Otherwise the cards
  // to approve on the left and the shorter rows on the right.
  const approveGroup = groups.find((g) => g.key === 'approve')
  const rest = groups.filter((g) => g.key !== 'approve')
  const twoColumns = !!approveGroup && rest.length > 0 && !groups.some((g) => g.key === 'stopped')

  return (
    <>
      {d && groups.length > 0 && (
        <section id={LIST_ID} tabIndex={-1} aria-label={copy.OVERVIEW.panelTitle} data-testid="ee-needs-you" className="rounded-xl border border-border bg-bg-elevated shadow-sm p-4 flex flex-col focus:outline-none">
          <div className="flex items-baseline justify-between gap-2 mb-3">
            <div className="text-[12px] font-semibold text-muted uppercase tracking-[.05em]">{copy.OVERVIEW.panelTitle}</div>
            <div className="text-[11px] text-muted opacity-60 truncate">
              {copy.panelHint(d.counts.total, groups.some((g) => g.key === 'stopped'))}
            </div>
          </div>
          {twoColumns ? (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-5 gap-y-4">
              {view(approveGroup)}
              <div className="flex flex-col gap-4">{rest.map(view)}</div>
            </div>
          ) : <div className="flex flex-col gap-4">{groups.map(view)}</div>}
        </section>
      )}
      {d && !!d.waiting_unlisted && (
        <div role="status" data-testid="ee-waiting-unlisted" className="rounded-xl border border-border bg-bg-elevated shadow-sm px-4 py-3 text-[12.5px] text-text flex items-center gap-1.5">
          <ThumbsUp size={13} className="text-accent flex-shrink-0" aria-hidden />
          {i18nT(d.waiting_unlisted === 1 ? 'apps.issueRadarEe.mergerReport.waiting_unlisted_one' : 'apps.issueRadarEe.mergerReport.waiting_unlisted_other',
            { count: d.waiting_unlisted, changeRequest: providerTerms(active).changeRequest, changeRequestPlural: providerTerms(active).changeRequestPlural })}
        </div>
      )}
      {d && mergerSilent(d.merger_report) && (
        <div role="status" data-testid="ee-merger-no-rows" className="rounded-xl border border-border bg-bg-elevated shadow-sm px-4 py-3 text-[12.5px] text-warn flex items-center gap-1.5">
          <CircleAlert size={13} className="flex-shrink-0" aria-hidden />
          {i18nT('apps.issueRadarEe.mergerReport.approve_rows', { changeRequestPlural: providerTerms(active).changeRequestPlural })}
        </div>
      )}
      {numbers && <OnItsOwn numbers={numbers.on_its_own} report={numbers.merger_report} />}
    </>
  )
}

/** A group of the list. `hidden` is how many rows it hides while folded (0: it never folds); the
 *  count beside the title is every row, folded or open. */
function Group({ group, hidden, open, onToggle, children }: {
  group: NeedsYouGroup; hidden: number; open: boolean; onToggle: () => void; children: ReactNode
}) {
  const Icon = GROUP_ICONS[group.key] ?? CircleDot
  const { title, hint } = copy.GROUPS[group.key] ?? { title: group.key }
  return (
    <div data-testid={`ee-needs-you-group-${group.key}`}>
      <div className="flex items-center gap-1.5 mb-1.5 text-[12px] font-semibold text-text">
        <Icon size={13} className="text-accent flex-shrink-0" aria-hidden />
        {title}
        <span className="text-muted font-normal">{group.rows.length}</span>
        {hint && <span className="ml-1 text-[11px] font-normal text-muted">{hint}</span>}
      </div>
      <div className="flex flex-col gap-2">{children}</div>
      {hidden > 0 && (
        <button
          type="button" onClick={onToggle} aria-expanded={open} data-testid={`ee-needs-you-more-${group.key}`}
          className="mt-1.5 text-[12px] text-accent hover:underline cursor-pointer"
        >
          {open ? copy.OVERVIEW.showFewer : copy.showMore(hidden)}
        </button>
      )}
    </div>
  )
}

const FACTS = 'flex items-center flex-wrap gap-x-3 gap-y-1 text-[12px]'
const FACT = 'inline-flex items-center gap-1 whitespace-nowrap'

/** A merge request that waits only for the person: what it is, what to decide by, Approve. */
function ApproveCard({ row, lead, button, summary, summarizing, onSummarize, onOpen, note, error }: {
  row: NeedsYouRow; lead: ReactNode; button: ReactNode; summary?: string
  summarizing: boolean; onSummarize: () => void; onOpen: () => void; note?: string; error?: string
}) {
  const { active } = useIssueRadar()
  const a = row.approve
  if (!a) return null
  // The route sends the merge request's own address; its changes are one page further.
  const page = safeHttpUrl(a.url)
  const url = page && `${page.replace(/\/+$/, '')}/${active.provider === 'gitlab' ? 'diffs' : 'files'}`
  const size = copy.sizeNote(a.counts_error)
  const evidence = copy.evidenceNote(a.evidence_error)
  const allPassed = a.checks.total > 0 ? a.checks.passed === a.checks.total : a.checks.state === 'success'
  return (
    <div data-testid="ee-needs-you-row-approve" data-needs-ref={row.ref ? `pull-${row.ref.number}` : undefined} tabIndex={-1} className="rounded-lg border border-border bg-card p-3 flex flex-col focus:outline-none focus:ring-2 focus:ring-accent">
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-1.5 text-[12px] text-muted">
            {lead}
            <span className="truncate">
              {copy.approveMeta({ closes: row.closes, crew: copy.crewLabel(row.crew?.name), ago: row.at ? relativeTimeOrDate(row.at) : '' })}
            </span>
          </div>
          <div className="text-[13px] leading-snug text-text truncate">{row.title}</div>
          {summary
            ? <div className="text-[12px] text-muted leading-snug line-clamp-2">{summary}</div>
            : (
              // No summary is cached: it is AI text, written only when the person asks for it.
              <button type="button" onClick={onSummarize} aria-disabled={summarizing || undefined} className="text-[12px] text-accent underline cursor-pointer aria-disabled:opacity-60">
                {summarizing ? copy.APPROVE_CARD.summarizing : copy.APPROVE_CARD.summarize}
              </button>
            )}
        </div>
        {button}
      </div>
      <div className={`mt-1.5 ${FACTS} text-muted`}>
        {a.tier && <span className="text-[10px] px-1.5 py-0.5 rounded-full border border-border text-muted">{copy.tierText(a.tier)}</span>}
        {/* A size that is not known is left out and said why: "0 files" would be a claim. */}
        {a.changed_files != null && (
          <span className="whitespace-nowrap">
            {copy.filesText(a.changed_files)}
            {a.additions != null && a.deletions != null && (
              <> <span className="text-ok">{copy.additionsText(a.additions)}</span>{' '}
                <span className="text-danger">{copy.deletionsText(a.deletions)}</span></>
            )}
          </span>
        )}
        {size && <span className="whitespace-nowrap">{size}</span>}
        <span className={FACT}>
          {allPassed ? <CircleCheck size={13} className="text-ok" aria-hidden /> : <CircleAlert size={13} className="text-warn" aria-hidden />}
          {copy.checksText(a.checks.passed, a.checks.total, a.checks.state)}
        </span>
      </div>
      {/* #339: why a person is needed, in the merger's words (the tier, or the gate path it names). */}
      {row.reason && !note && <div data-testid="ee-approve-reason" className="mt-1 text-[12px] text-muted leading-snug">{row.reason}</div>}
      <ReviewsLine reviews={a.reviews} own={a.url} host={active.host} className="mt-1" />
      {evidence && <div className="mt-1 text-[12px] text-muted">{evidence}</div>}
      {(url || (!!a.screenshots && !!row.ref)) && (
        <div className={`mt-1.5 ${FACTS}`}>
          {url && (
            <a href={url} target="_blank" rel="noreferrer" className={`${FACT} text-accent underline cursor-pointer`}>
              <FileDiff size={13} aria-hidden />{copy.OVERVIEW.viewChanges}
            </a>
          )}
          {/* The pictures are never loaded here, and may be on any host: this opens the merge request, where they are. */}
          {!!a.screenshots && !!row.ref && (
            <button type="button" onClick={onOpen} className={`${FACT} text-accent underline cursor-pointer bg-transparent`}>
              <ImageIcon size={13} aria-hidden />{copy.screenshotsText(a.screenshots)}
            </button>
          )}
        </div>
      )}
      {note && <div role="status" className="mt-1.5 text-[12px] text-warn">{note}</div>}
      {error && <div role="alert" className="mt-1.5 text-[12px] text-danger">{error}</div>}
    </div>
  )
}

/**
 * The summary of an Approve row the list came without. `GET /needs-you` never
 * generates one, and neither does opening the page: it is AI text, so `/pull-ai` is
 * asked only when the person presses "Summarize the changes" on a card. Kept by
 * number and head: a summary describes one head, and Approve is pinned to the head shown.
 */
function useSummaries() {
  const { active, aiLanguage } = useIssueRadar()
  const scope = `${active.host ?? ''}/${active.owner}/${active.repo}`
  const [texts, setTexts] = useState<Record<string, string>>({})
  const [asking, setAsking] = useState<string | null>(null)
  const keyOf = (row: NeedsYouRow) => `${scope}#${row.ref?.number}:${row.approve?.head_sha}`
  return {
    text: (row: NeedsYouRow): string | undefined => texts[keyOf(row)],
    asking: (row: NeedsYouRow) => asking === keyOf(row),
    ask: async (row: NeedsYouRow) => {
      if (!row.ref || asking) return
      const key = keyOf(row)
      setAsking(key)
      try {
        const answer = await issueRadarApi.pullAi(active, row.ref.number, resolveAiLanguage(aiLanguage))
        if (answer.summary) setTexts((t) => ({ ...t, [key]: answer.summary }))
      } catch { /* the card stands without a summary */ } finally {
        setAsking(null)
      }
    },
  }
}

const OWN_ICONS: Record<OnItsOwnItem['type'], LucideIcon> = { taken: CircleDot, opened: GitPullRequest, merged: GitMerge }

/** What the crews did today without the person; "Show them" opens the list. */
function OnItsOwn({ numbers, report }: { numbers: { taken: number; opened: number; merged: number; items: OnItsOwnItem[] }; report?: string }) {
  const { active } = useIssueRadar()
  const terms = providerTerms(active)
  return (
    <details data-testid="ee-on-its-own" className="group rounded-xl border border-border bg-bg-elevated shadow-sm px-4 py-3 text-[12.5px] text-muted">
      <summary className="list-none [&::-webkit-details-marker]:hidden flex items-center gap-5 flex-wrap cursor-pointer">
        <span className="text-[12px] font-semibold text-muted uppercase tracking-[.05em]">{copy.OVERVIEW.onItsOwnTitle}</span>
        {(['taken', 'opened', 'merged'] as const).map((type) => {
          const Icon = OWN_ICONS[type]
          // A zero is shown only when a merger said it: one that does not report gets words, not "0 merged".
          if (type === 'merged' && numbers.merged === 0 && mergerSilent(report)) {
            return (
              <span key={type} className="inline-flex items-center gap-1.5 text-warn" data-testid="ee-merger-no-report">
                <CircleAlert size={13} className="flex-shrink-0" aria-hidden />
                {i18nT('apps.issueRadarEe.mergerReport.merged_count')}
              </span>
            )
          }
          return (
            <span key={type} className="inline-flex items-center gap-1.5">
              <Icon size={13} className="text-ok flex-shrink-0" aria-hidden />
              <span className="text-text">{numbers[type]}</span> {copy.onItsOwnText(type, numbers[type], terms)}
            </span>
          )
        })}
        {numbers.items.length > 0 && <span className="ml-auto text-accent underline">{copy.OVERVIEW.showThem}</span>}
      </summary>
      {numbers.items.length > 0 && (
        <ul className="mt-2 flex flex-col gap-1">
          {numbers.items.map((item, i) => {
            const Icon = OWN_ICONS[item.type] ?? CircleDot
            return (
              <li key={`${item.type}:${item.number}:${i}`} className="flex items-center gap-1.5 min-w-0">
                <Icon size={12} className="text-ok flex-shrink-0" aria-hidden />
                <span className="font-bold text-accent flex-shrink-0">{item.type === 'taken' ? '#' : terms.sigil}{item.number}</span>
                <span className="text-text truncate">{item.title}</span>
                <span className="flex-shrink-0">
                  {[copy.ON_ITS_OWN_ITEM[item.type], copy.approveMeta({ closes: item.closes, crew: copy.crewLabel(item.crew?.name), ago: relativeTimeOrDate(item.at) })].filter(Boolean).join(' · ')}
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </details>
  )
}

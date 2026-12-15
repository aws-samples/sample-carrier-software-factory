// Factory Costs page. Layout and components follow design-system/DESIGN.md:
// one focal burn panel, secondary KPI tiles, ranked single-hue bars, tables with
// right-aligned tabular numbers, status chips with a dot and a label.
import { useAppApi } from '@kirocrew/app-sdk'
import { PageHeader } from '@kirocrew/app-sdk/ui'
import { createContext, Fragment, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { MouseEvent, ReactNode, RefObject } from 'react'
import css from './styles.css?inline'
import paletteCss from './palettes.css?inline'
import { PALETTES } from './palettes'
import type { Palette } from './palettes'

const BASE = '/api/apps/factory-costs'
const POLL_MS = 60_000

type Ranked = { key: string; credits: number; attempts: number; ms: number; folded?: number; id?: string }
type Run = { id: string; ts: number; end: number; outcome: string; credits: number; metered: boolean; agent_ms: number
  issue: number | null; stage: string; source: string; model: string }
type RunsQuery = { title: string; query: string }
type Stage = { stage: string; running_ms: number; waiting_ms: number; credits: number; attempts: number }
type Outcome = { outcome: string; attempts: number; ms: number; credits: number; unmetered: number }
/** #606: the idle (patrol) spend split by what the crew was waiting on. */
type IdleRow = { wait: string; turns: number; credits: number; usd: number }
type IssueRow = {
  issue: number | null; repo?: string | null; key?: string; label?: string; title: string; state: string; tier: string; url: string
  credits: number; usd: number; wasted_credits: number; wasted_usd: number
  /** #606: idle spend of turns that only polled this issue, shown apart from its work cost. */
  polling_credits?: number; polling_usd?: number
  agent_ms: number; waiting_ms: number | null; ci_ms: number | null; lead_ms: number | null
  attempts: number; human: number; mrs: number[]; merged_mrs: number[]; runaway: boolean; incomplete?: boolean; unmetered: number
  /** #608: no crew turn of it was collected here (only the code host's review runs): listed apart. */
  review_only?: boolean; polling_only?: boolean
  /** #608: its AI review runs, the most rounds one reviewer took, and the runs the timeout cut. */
  review_runs?: number; review_rounds?: number; review_timed_out?: number
}
type Tier = { tier: string; issues: number; credits: number; agent_ms: number; lead_ms: number; lead_n: number
  human: number; done: number; median_credits: number; max_credits: number }
type Summary = {
  generated_at: number; window_days: number; usd_per_credit: number; budget_usd: number; tz: string
  day?: string; since?: number; until?: number
  daily?: Record<'model' | 'stage' | 'agent' | 'source', ({ day: string } & Record<string, number | string>)[]>
  kpis: { credits: number; usd: number; today_credits: number; today_usd: number; last_hour_usd: number
    last_hour_credits: number; agent_ms: number; attempts: number; wasted_credits: number; wasted_usd: number
    attributed_share: number; issues: number; merged_mrs: number | null; usd_per_merged_mr: number | null
    resolved_by_crews?: number
    human_interventions: number | null; unmetered_attempts: number
    patrol_credits?: number; patrol_usd?: number; patrol_turns?: number
    patrol_timer_turns?: number; patrol_signal_turns?: number; stalled_wakes?: number
    active_days?: number; unattributed?: { patrol: number; chat: number; helpers: number; other: number }
    /** #547: the repository's design and setup chats; the spend of runs of no repository (several, none chosen). */
    upkeep_credits?: number; no_repo_credits?: number | null
    /** #608: the days every number covers, the last 7 days, rework and the review-only rows. */
    covered_since?: number; window_since?: number; last7_usd?: number; last7_days?: number
    rework_usd?: number; rework_review_usd?: number; rework_crew_usd?: number; review_only_issues?: number }
  burn: { step_s: number; points: { t: number; credits: number }[] }
  breakdown: Record<'model' | 'stage' | 'agent' | 'source', Ranked[]>
  stages: Stage[]; outcomes: Outcome[]; issues: IssueRow[]; tiers: Tier[]; idle?: IdleRow[]
  coverage: { sources: string[]; forge: string; forge_error: string; forge_unread?: boolean; forge_cause?: string; forge_fix?: string; forge_mrs_reach?: number | null; forge_review?: { runs: number; jobs: number; no_cost: number; no_cost_usd: number | null; full_from: string | null; short: number; not_started: number } | null; radar_events: number; unmetered_attempts: number
    forge_first_read?: FirstRead[]; forge_read_at?: number | null
    repos?: Repo[]; repos_reason?: string; repo?: string }
}
/** #319: a repository the radar serves on this gateway, and whether its code host answered. */
type Repo = { binding: string; project: string; kind: string; unread: boolean; error: string; fix?: string; first_read?: boolean }
/** #569: a repository whose first background read has not ended, and how far it got. */
type FirstRead = { repo: string; mrs: number; mrs_total: number; ci: number; ci_total: number }
type Settings = { usd_per_credit: number | string; budget_usd: number | string; old_connection?: boolean; old_bot_users?: boolean }

// ---- formatting (fixed locale so a shared screen reads the same everywhere) ----
const NF = (min: number, max: number) => new Intl.NumberFormat('en-US', { minimumFractionDigits: min, maximumFractionDigits: max })
const nf0 = NF(0, 0), nf1 = NF(0, 1), nf2 = NF(2, 2)
const money = (v: number | null | undefined) => v == null ? '—' : '$' + (Math.abs(v) >= 1000 ? nf0.format(v) : nf2.format(v))
const credits = (v: number) => (v >= 100 ? nf0.format(v) : nf1.format(v))
const pct = (v: number) => nf0.format(v * 100) + '%'
const daysWord = (n: number) => `${n} ${n === 1 ? 'day' : 'days'}`
function dur(ms: number | null | undefined): string {
  if (!ms) return '—'
  const m = Math.round(ms / 60000)
  if (m < 1) return '<1m'
  if (m < 60) return `${m}m`
  const h = Math.floor(m / 60)
  return h < 48 ? `${h}h ${m % 60}m` : `${Math.floor(h / 24)}d ${h % 24}h`
}
const clock = (t: number) => new Date(t * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
// #322: how far back the merge requests reach, when not the whole window was read.
const reachText = (t: number, _now: number) => `Merge requests are read back to ${new Date(t * 1000).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}. `
const dayLabel = (t: number) => new Date(t * 1000).toLocaleDateString('en-GB', { day: '2-digit', month: 'short' })
// #607: a YYYY-MM-DD day of the backend (UTC), shown as that day wherever the viewer is.
const utcDay = (d: string) => new Date(d + 'T12:00:00Z').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', timeZone: 'UTC' })
/** 'YYYY-MM-DD' (a local day from the backend) as '18 Oct'. */
const dayName = (key: string) => key ? new Date(`${key}T12:00:00`).toLocaleDateString('en-GB', { day: '2-digit', month: 'short' }) : ''
const safeHref = (u: string) => (/^https?:\/\//i.test(u) ? u : undefined)

// ---- host integration ----
/** Light or dark, read from the host theme: Kiro Crew writes the resolved polarity to
 * data-mode; color-scheme and the theme name are fallbacks for older hosts. */
function useHostMode(): 'light' | 'dark' {
  return useHostAttr(() => {
    const el = document.documentElement
    if (el.dataset.mode === 'dark' || el.dataset.mode === 'light') return el.dataset.mode
    const scheme = getComputedStyle(el).colorScheme || ''
    if (scheme.includes('dark')) return 'dark'
    if (scheme.includes('light')) return 'light'
    return /dark/.test(el.dataset.theme || '') ? 'dark' : 'light'
  })
}

/** The built-in Kiro Crew palette the host wears ('dark' / 'light' are emerald), or '' for a theme pack. */
function useHostPalette(): string {
  return useHostAttr(() => {
    const t = document.documentElement.dataset.theme || ''
    const slug = t === 'dark' || t === 'light' ? 'emerald' : t.replace(/-(light|dark)$/, '')
    return PALETTES.some(p => p.slug === slug) ? slug : ''
  })
}

function useHostAttr<T>(read: () => T): T {
  const [v, setV] = useState<T>(read)
  useEffect(() => {
    const obs = new MutationObserver(() => setV(read()))
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-mode', 'class', 'style'] })
    return () => obs.disconnect()
  }, [])
  return v
}

/** 'host' follows the Kiro Crew theme, 'factory' is the orange console, any other value is a palette slug. */
type Theme = string
const THEME_KEY = 'factory-costs:theme'
const isTheme = (t: string | null): t is Theme => t === 'host' || t === 'factory' || PALETTES.some(p => p.slug === t)
/** The page theme, a per-browser view preference. */
function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    try { const t = localStorage.getItem(THEME_KEY); return isTheme(t) ? t : 'host' } catch { return 'host' }
  })
  const set = (t: Theme) => { setTheme(t); try { localStorage.setItem(THEME_KEY, t) } catch { /* storage blocked */ } }
  return [theme, set]
}

function useWidth<T extends HTMLElement>(): [RefObject<T>, number] {
  const ref = useRef<T>(null)
  const [w, setW] = useState(0)
  useLayoutEffect(() => {
    if (!ref.current) return
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e.contentRect.width)))
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [])
  return [ref, w]
}

function niceMax(v: number): number {
  if (v <= 0) return 1
  const p = Math.pow(10, Math.floor(Math.log10(v)))
  const f = v / p
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p
}
const tickLabel = (v: number, max: number) => {
  const step = max / 4
  return '$' + v.toFixed(step < 1 ? 2 : Number.isInteger(step) ? 0 : 1)
}

// ---- small pieces ----
function Chip({ tone, children, title, onClick, pressed }: { tone?: 'ok' | 'hot' | 'warn' | 'danger'; children: ReactNode; title?: string
  onClick?: () => void; pressed?: boolean }) {
  if (onClick) return <button type="button" className="fc-chip fc-chip-btn" data-tone={tone} title={title} aria-pressed={pressed} onClick={onClick}>{children}</button>
  return <span className="fc-chip" data-tone={tone} title={title}>{children}</span>
}

function Seg<T extends string | number>({ value, options, onChange, label }: {
  value: T; options: readonly (readonly [T, string])[]; onChange: (v: T) => void; label: string
}) {
  return (
    <div className="fc-seg" role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={String(v)} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{text}</button>
      ))}
    </div>
  )
}

// #307: what stands in place of a number the code host would give, when it could not be read.
const NEEDS_HOST = 'Needs the code host'
/** #569: "not read yet" while the first background read of the code host runs. */
const FirstReading = createContext(false)
function Needs() {
  const first = useContext(FirstReading)
  return first ? <span className="fc-dash" title="The first read of the code host has not ended yet">not read yet</span>
    : <span className="fc-dash" title="The code host could not be read">needs the code host</span>
}
/** #569: the one notice of a first read: "First read of <repository>: merge requests N of M, CI records N of M." */
function firstReadText(f: FirstRead): string {
  const of = (n: number, m: number) => m ? `${n} of ${m}` : 'not counted yet'
  return `First read of ${f.repo}: merge requests ${of(f.mrs, f.mrs_total)}, CI records ${of(f.ci, f.ci_total)}.`
}

/** #307: why the code host could not be read, and what to do, in one plain sentence each. */
function unreadText(host: string, cause: string, error: string): string {
  switch (cause) {
    case 'sign_in': return `${host} answered with a sign-in page instead of data (${error}): the sign-in in front of it has expired. Sign in again the way you do for your own work, then press Refresh.`
    case 'token': return `${host} refused the token (${error}). It is the radar's read account: check it on Issue Radar EE's Setup page; it may have expired, been revoked, or lack read access to the project.`
    case 'not_found': return `${host} does not know the project, or the radar's read account cannot see it (${error}). Check the repository on Issue Radar EE's Setup page.`
    case 'radar': return `${error}. Factory Costs reads each repository the way Issue Radar EE does: fix it on the radar's Setup page.`
    case 'timeout': return `${host} did not answer in time (${error}). Check that this computer can reach it, then press Refresh.`
    default: return `${error || 'It gave no answer'}. Factory Costs reads each repository the way Issue Radar EE does: check it on the radar's Setup page.`
  }
}

/** #517: the radar's own sentence and a link to the row where it is put right (its address is a
 * path of the radar's page, checked by the backend), in place of "fix it on the Setup page". */
function RadarFix({ error, fix }: { error: string; fix: string }) {
  return <>{error}. <a href={fix}>Open the repository's app account row</a> (Issue Radar EE).</>
}

function Tile({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="fc-tile">
      <div className="fc-tile-label">{label}</div>
      <div className="fc-tile-value">{value}</div>
      {sub && <div className="fc-tile-sub">{sub}</div>}
    </div>
  )
}

function Panel({ title, note, actions, children, className = '' }: {
  title: string; note?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string
}) {
  return (
    <section className={`fc-panel ${className}`} aria-label={title}>
      <div className="fc-panel-head">
        <div><h3 className="fc-panel-title">{title}</h3>{note && <div className="fc-panel-note">{note}</div>}</div>
        {actions}
      </div>
      {children}
    </section>
  )
}

// ---- the window: Today, Yesterday, 7 days, 30 days (#647) ----
type Win = 'today' | 'yesterday' | 7 | 30
/** The local calendar day *offset* days from today, 'YYYY-MM-DD' in the viewer's zone. */
const localDay = (offset: number) => {
  const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() + offset)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
/** The summary's window of days: Today is one day; Yesterday is the first day of two. */
const winDays = (w: Win) => w === 'today' ? 1 : w === 'yesterday' ? 2 : w
const winDay = (w: Win) => w === 'yesterday' ? localDay(-1) : ''
const winPhrase = (w: Win) => w === 'today' ? 'today' : w === 'yesterday' ? 'yesterday' : `in the last ${w} days`
const winLabel = (w: Win) => w === 'today' ? 'Today' : w === 'yesterday' ? 'Yesterday' : `${w} days`

// ---- burn: the focal panel ----
function BurnPanel({ d, win, sel, flag, onFlag, onSetBudget }: {
  d: Summary; win: Win; sel?: Summary | null; flag?: boolean; onFlag?: () => void; onSetBudget: () => void
}) {
  const budget = d.budget_usd
  if (sel) {
    // One day picked on the chart: the panel shows that day against the daily budget.
    const v = sel.kpis.usd
    const top = (sel.breakdown.stage || []).slice(0, 3)
    return (
      <section className="fc-panel fc-burn" aria-label={`Spend on ${dayName(sel.day || '')}`}>
        <div className="fc-panel-head">
          <h3 className="fc-panel-title">Spent on {dayName(sel.day || '')}</h3>
          {budget > 0 && <Chip tone={v > budget ? 'danger' : 'ok'}>{v > budget ? `Over budget by ${money(v - budget)}` : 'Within budget'}</Chip>}
        </div>
        <p className="fc-burn-value">{money(v)}</p>
        <div className="fc-burn-sub">{credits(sel.kpis.credits)} credits at ${d.usd_per_credit} per credit</div>
        <dl className="fc-facts">
          {top.map(r => <Fragment key={r.key}><dt>{r.key}</dt><dd>{money(r.credits * d.usd_per_credit)}</dd></Fragment>)}
          {budget > 0 && <><dt>Daily budget</dt><dd>{money(budget)}</dd></>}
        </dl>
      </section>
    )
  }
  // #647: one tile for every window. The large number is the window's spend; the daily budget
  // keeps its own meter and row: today's spend, or yesterday's in the Yesterday window.
  const k = d.kpis
  const several = win !== 'today' && win !== 'yesterday'
  const meterUsd = win === 'yesterday' ? k.usd : k.today_usd
  const used = budget ? meterUsd / budget : 0
  const rate = k.last_hour_usd
  let lasts = '—'
  if (budget && win === 'today') {
    if (k.today_usd >= budget) lasts = 'spent'
    else if (rate <= 0) lasts = 'no spend in the last hour'
    else {
      const until = d.generated_at + ((budget - k.today_usd) / rate) * 3600
      const midnight = new Date(d.generated_at * 1000); midnight.setHours(24, 0, 0, 0)
      lasts = until * 1000 >= midnight.getTime() ? 'past midnight' : clock(until)
    }
  }
  const dayUsd = d.burn.points.map(p => p.credits * d.usd_per_credit)
  const over = several && budget ? dayUsd.filter(v => v > budget).length : 0
  // #308, #608: over the days the factory ran in the window, not the whole window.
  const ran = several ? (k.active_days ?? dayUsd.length) : 1
  const avg = ran ? k.usd / ran : 0
  const title = win === 'today' ? 'Spent today' : win === 'yesterday' ? 'Spent yesterday'
    : ran < d.window_days ? `Spent, last ${ran} of ${d.window_days} days` : `Spent, last ${d.window_days} days`
  const label = several && ran < d.window_days
    ? `${title}: Factory Costs has records for the last ${daysWord(ran)} only` : title
  return (
    <section className="fc-panel fc-burn" aria-label={label}>
      <div className="fc-panel-head">
        <h3 className="fc-panel-title">{title}</h3>
        {!budget ? <button type="button" className="fc-btn" onClick={onSetBudget}>Set a budget</button>
          : several ? (over
            ? <Chip tone="danger" onClick={onFlag} pressed={flag} title="Highlight these days on the chart">{over} of {dayUsd.length} days over budget</Chip>
            : <Chip tone="ok">Every day within budget</Chip>)
          : <Chip tone={used >= 1 ? 'danger' : used >= 0.8 ? 'hot' : 'ok'}>{used >= 1 ? 'Over budget' : used >= 0.8 ? 'Near budget' : 'Within budget'}</Chip>}
      </div>
      {several && ran < d.window_days && <p className="fc-bar-meta">Factory Costs has records for the last {daysWord(ran)} only: every number on the page covers those days.</p>}
      <p className="fc-burn-value">{money(k.usd)}</p>
      <div className="fc-burn-sub">{credits(k.credits)} credits at ${d.usd_per_credit} per credit</div>
      {budget > 0 && (
        <>
          <div className="fc-meter" data-tone={used >= 1 ? 'danger' : undefined} role="meter" aria-valuemin={0}
            aria-valuemax={budget} aria-valuenow={meterUsd} aria-label={win === 'yesterday' ? 'Budget used yesterday' : 'Budget used today'}>
            <span style={{ width: `${Math.min(100, used * 100)}%` }} />
          </div>
          <div className="fc-meter-legend"><span>{several ? 'Today: ' : ''}{pct(used)} of {money(budget)}</span><span>{money(Math.max(0, budget - meterUsd))} {win === 'yesterday' ? 'unspent' : several ? 'left today' : 'left'}</span></div>
        </>
      )}
      <dl className="fc-facts">
        {several && <><dt>Average per day</dt><dd>{money(avg)} <span className="fc-bar-meta">over {daysWord(ran)}</span></dd></>}
        {/* #608: the last 7 days beside the window's average, so a recent change shows */}
        {several && k.last7_days != null && k.last7_days < ran && k.last7_usd != null &&
          <><dt>Last {k.last7_days} days</dt><dd>{money(k.last7_usd / k.last7_days)} <span className="fc-bar-meta">a day</span></dd></>}
        {budget > 0 && <><dt>{win === 'yesterday' ? 'Yesterday' : 'Today'}</dt><dd>{money(meterUsd)} of {money(budget)}</dd></>}
        {!budget && several && <><dt>Today</dt><dd>{money(k.today_usd)}</dd></>}
        {win !== 'yesterday' && <><dt>Last hour</dt><dd>{money(rate)}/h</dd></>}
        {budget > 0 && win === 'today' && <><dt>Budget lasts until</dt><dd>{lasts}</dd></>}
      </dl>
    </section>
  )
}

function BurnChart({ d, win, day = '', flag = false, onPick }: {
  d: Summary; win: Win; day?: string; flag?: boolean; onPick?: (day: string) => void
}) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const rate = d.usd_per_credit
  const hourly = d.burn.step_s === 3600
  // Hourly (Today, Yesterday): cumulative spend hour by hour, the same span as the tiles and
  // tables below: today from midnight to now, yesterday over its 24 hours (#647). Daily: spend
  // per day. The daily budget lives in the burn panel.
  const pts = useMemo(() => {
    let run = 0
    return d.burn.points.map(p => { run += p.credits * rate; return { t: p.t, v: p.credits * rate, cum: run } })
  }, [d, rate])
  const H = 220, padL = 44, padR = 12, padT = 12, padB = 26
  const W = Math.max(width, 280)
  const startT = pts[0]?.t ?? d.generated_at - 86400
  const endT = hourly ? (win === 'yesterday' ? startT + 86400 : d.generated_at) : (pts.at(-1)?.t ?? 0) + 86400
  const last = pts.at(-1)
  const budget = hourly ? 0 : d.budget_usd
  const keys = (d.daily?.stage || []).map(r => r.day)
  const keyOf = (i: number) => keys[i] || ''
  // Top three stages of one day, for the tooltip.
  const topOf = (i: number) => Object.entries(d.daily?.stage?.[i] || {})
    .filter(([k, v]) => k !== 'day' && typeof v === 'number' && v > 0)
    .sort((a, b) => (b[1] as number) - (a[1] as number)).slice(0, 3)
    .map(([k, v]) => [k, (v as number) * rate] as const)
  const yMax = niceMax(Math.max(hourly ? last?.cum ?? 0 : Math.max(0, ...pts.map(p => p.v)), budget) * 1.05)
  const x = (t: number) => padL + ((t - startT) / Math.max(1, endT - startT)) * (W - padL - padR)
  const y = (v: number) => padT + (1 - v / yMax) * (H - padT - padB)
  const ticks = [0, 0.25, 0.5, 0.75, 1].map(f => f * yMax)
  // #647 (review of !677): the first hour is always a tick, so a chart before 06:00 has a label.
  const xTicks = hourly ? pts.filter((p, i) => i === 0 || new Date(p.t * 1000).getHours() % 6 === 0).map(p => p.t)
    : pts.filter((_, i) => i % Math.ceil(pts.length / 8) === 0).map(p => p.t)
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${x(Math.min(p.t + 3600, endT))},${y(p.cum)}`).join(' ')
  const startPath = pts.length ? `M${x(startT)},${y(0)} L` + line.slice(1) : ''
  const bw = hourly ? 0 : Math.max(4, (W - padL - padR) / Math.max(1, pts.length) - 6)
  const hp = hover != null ? pts[hover] : null
  const at = (e: MouseEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const f = (e.clientX - box.left) / Math.max(1, box.width)
    // Daily: each day owns one equal slot, so the pointer picks the slot it is in, not the
    // nearest bar start (which took the right half of a bar for the next day).
    if (!hourly) return Math.max(0, Math.min(pts.length - 1, Math.floor(f * pts.length)))
    const t = startT + f * (endT - startT)
    let best = 0
    pts.forEach((p, i) => { if (Math.abs(p.t - t) < Math.abs(pts[best].t - t)) best = i })
    return best
  }
  const onMove = (e: MouseEvent<SVGRectElement>) => { if (pts.length) setHover(at(e)) }
  const title = hourly ? (win === 'yesterday' ? 'Spend yesterday' : 'Spend today') : 'Spend per day'
  const summary = hourly
    ? `${money(last?.cum ?? 0)} spent ${winPhrase(win)}.`
    : `${pts.length} days, ${money(pts.reduce((s, p) => s + p.v, 0))} in total.`
  return (
    <Panel title={title} note={hourly ? 'Cumulative, hour by hour' : budget ? 'Red: over the daily budget · click a day to filter the page' : 'Click a day to filter the page'}
      actions={<div className="fc-legend" aria-hidden="true">
        <span><i />{hourly ? 'Spent' : 'Per day'}</span>
        {budget > 0 && <span><i data-kind="over" />Over budget</span>}
      </div>}>
      <div className="fc-chart" ref={ref}>
        <svg width={W} height={H} role="img" aria-label={`${title}. ${summary}`}>
          {ticks.map(v => (
            <g key={v}>
              <line x1={padL} x2={W - padR} y1={y(v)} y2={y(v)} className="fc-gridline" stroke="var(--fc-grid)" />
              <text x={padL - 8} y={y(v) + 4} textAnchor="end">{tickLabel(v, yMax)}</text>
            </g>
          ))}
          {xTicks.map(t => {
            const on = !hourly && day && keyOf(pts.findIndex(p => p.t === t)) === day
            return <text key={t} x={x(t) + (hourly ? 0 : bw / 2)} y={H - 6} textAnchor="middle" className={on ? 'fc-tick-on' : undefined}>{hourly ? clock(t) : dayLabel(t)}</text>
          })}
          {hourly && startPath && <path d={startPath} fill="none" stroke="var(--fc-accent)" strokeWidth={2} strokeLinejoin="round" />}
          {hourly && last && <circle cx={x(Math.min(d.generated_at, endT))} cy={y(last.cum)} r={4} fill="var(--fc-accent)" stroke="var(--fc-surface)" strokeWidth={2} />}
          {!hourly && pts.map((p, i) => {
            const over = budget > 0 && p.v > budget
            const picked = !!day && keyOf(i) === day
            const dim = (day && !picked) || (flag && !over) || (!day && !flag && hover != null && hover !== i)
            return (
              <rect key={p.t} x={x(p.t) + 3} y={y(p.v)} width={bw} height={Math.max(0, y(0) - y(p.v))} rx={3}
                fill={over ? 'var(--fc-danger)' : i === pts.length - 1 ? 'var(--fc-accent)' : 'var(--fc-chart-1)'}
                opacity={dim ? 0.3 : 1} stroke={picked ? 'var(--fc-fg)' : 'none'} strokeWidth={2} />
            )
          })}
          {budget > 0 && <>
            <line x1={padL} x2={W - padR} y1={y(budget)} y2={y(budget)} stroke="var(--fc-danger)" strokeWidth={1.5} strokeDasharray="6 4" />
            <text x={padL + 6} y={y(budget) - 6} textAnchor="start" className="fc-budget-label">budget {money(budget)}/day</text>
          </>}
          {hp && hourly && <line x1={x(Math.min(hp.t + 3600, endT))} x2={x(Math.min(hp.t + 3600, endT))} y1={padT} y2={H - padB} stroke="var(--fc-muted)" strokeDasharray="2 3" />}
          <rect x={padL} y={padT} width={Math.max(0, W - padL - padR)} height={H - padT - padB} fill="transparent"
            style={{ cursor: !hourly && onPick ? 'pointer' : undefined }}
            onMouseMove={onMove} onMouseLeave={() => setHover(null)}
            onClick={e => {
              // #308: the bar under the pointer, also when no mouse move came first (a tap, a test).
              if (hourly || !onPick || !pts.length) return
              const i = at(e)
              if (pts[i].v > 0) { onPick(keyOf(i)); setHover(null) }
            }} />
        </svg>
        {hp && (
          <div className="fc-tooltip" style={{ left: x(hourly ? Math.min(hp.t + 3600, endT) : hp.t) + (hourly ? 0 : bw / 2), top: y(hourly ? hp.cum : hp.v) }}>
            {hourly ? <>{clock(hp.t)}–{clock(hp.t + 3600)} · <b>{money(hp.v)}</b> · {money(hp.cum)} so far</> : <>
              <div><b>{dayLabel(hp.t)} · {money(hp.v)}</b>{budget > 0 && hp.v > budget ? ` · over by ${money(hp.v - budget)}` : ''}</div>
              {topOf(hover!).map(([k, v]) => <div key={k} className="fc-tip-row"><span>{k}</span><span>{money(v)}</span></div>)}
              {onPick && hp.v > 0 && <div className="fc-tip-hint">{keyOf(hover!) === day ? 'Click to show the whole window' : 'Click to filter the page'}</div>}
            </>}
          </div>
        )}
        {!hourly && onPick && (
          <div className="fc-sr" role="group" aria-label="Filter the page to one day">
            {pts.map((p, i) => p.v > 0 && <button key={p.t} type="button" aria-pressed={keyOf(i) === day} onClick={() => onPick(keyOf(i))}>{dayLabel(p.t)}, {money(p.v)}</button>)}
          </div>
        )}
        <table className="fc-sr"><caption>{title}</caption><thead><tr><th>{hourly ? 'Hour' : 'Day'}</th><th>Spend</th><th>Cumulative</th></tr></thead>
          <tbody>{pts.map(p => <tr key={p.t}><td>{hourly ? clock(p.t) : dayLabel(p.t)}</td><td>{money(p.v)}</td><td>{money(p.cum)}</td></tr>)}</tbody></table>
      </div>
    </Panel>
  )
}

// ---- ranked breakdowns ----
function RankedBars({ rows, rate, total }: { rows: Ranked[]; rate: number; total: number }) {
  const max = Math.max(1e-9, ...rows.map(r => r.credits))
  if (!rows.length) return <p className="fc-panel-note">No spend in this window.</p>
  return (
    <ul className="fc-bars">
      {rows.map(r => (
        <li key={r.key} className="fc-bar" title={`${r.key}${r.id ? ` (crew id ${r.id})` : ''}: ${credits(r.credits)} credits, ${r.attempts} turns, ${dur(r.ms)} agent time`}>
          <span className="fc-bar-label">{r.key}{r.folded ? <span className="fc-bar-meta"> ({r.folded})</span> : null}</span>
          <span className="fc-bar-track"><span className="fc-bar-fill" data-other={r.key === 'Other'} style={{ width: `${(r.credits / max) * 100}%`, display: 'block' }} /></span>
          <span className="fc-bar-value">{money(r.credits * rate)} <span className="fc-bar-meta">{total ? pct(r.credits / total) : ''}</span></span>
        </li>
      ))}
    </ul>
  )
}

const TIER_HINT: Record<string, string> = { T1: 'small fix', T2: 'small addition', T3: 'behaviour change', T4: 'new concept', T5: 'factory rules' }

function TierBars({ tiers, rate, unread }: { tiers: Tier[]; rate: number; unread?: boolean }) {
  // #307: the tiers are the code host's issue labels: with nothing read, every issue would be one untiered bar.
  const first = useContext(FirstReading)
  if (unread) return <p className="fc-panel-note">{first ? 'Not read yet' : NEEDS_HOST}: the tiers are its issue labels (tier::1, tier::2 …).</p>
  if (!tiers.length) return <p className="fc-panel-note">No issue-attributed spend yet. Tiers come from issue labels (tier::1, tier::2 …).</p>
  const max = Math.max(1e-9, ...tiers.map(t => t.max_credits))
  return (
    <ul className="fc-bars">
      {tiers.map(t => (
        <li key={t.tier} className="fc-bar" title={`${t.tier}: median ${money(t.median_credits * rate)}, max ${money(t.max_credits * rate)}, ${t.issues} issues`}>
          <span className="fc-bar-label"><span className="fc-tier">{t.tier === 'untiered' ? '—' : t.tier}</span> <span className="fc-bar-meta">{TIER_HINT[t.tier] || 'no tier label'} · n={t.issues}</span></span>
          <span className="fc-bar-track" style={{ position: 'relative' }}>
            <span className="fc-bar-fill" style={{ width: `${(t.median_credits / max) * 100}%`, display: 'block' }} />
            {t.issues > 1 && <span aria-hidden="true" style={{ position: 'absolute', top: -2, bottom: -2, left: `calc(${(t.max_credits / max) * 100}% - 1px)`, width: 2, background: 'var(--fc-muted)' }} />}
          </span>
          <span className="fc-bar-value">{money(t.median_credits * rate)}</span>
        </li>
      ))}
    </ul>
  )
}

// ---- tables ----
type SortKey = 'issue' | 'tier' | 'state' | 'usd' | 'credits' | 'agent_ms' | 'waiting_ms' | 'lead_ms' | 'human' | 'wasted_usd' | 'polling_usd' | 'mrs' | 'review_runs'
type Dir = 'asc' | 'desc'
const stateRank = (r: IssueRow) => r.merged_mrs.length ? 0 : r.state === 'closed' ? 1 : r.state ? 2 : 3
const TIER_RANK: Record<string, number> = { T1: 1, T2: 2, T3: 3, T4: 4, T5: 5 }
/** The value a column sorts by; null sorts last in both directions. */
const SORT_VALUE: Record<SortKey, (r: IssueRow) => number | string | null> = {
  issue: r => r.issue, tier: r => TIER_RANK[r.tier] ?? null, state: stateRank,
  usd: r => r.usd, credits: r => r.credits, agent_ms: r => r.agent_ms, waiting_ms: r => r.waiting_ms,
  lead_ms: r => r.lead_ms, human: r => r.human, wasted_usd: r => r.wasted_usd,
  polling_usd: r => r.polling_usd ?? null, review_runs: r => r.review_runs ?? 0,
  mrs: r => r.mrs.length ? Math.min(...r.mrs) : null,
}
/** First click direction: identifiers and ordinal columns ascend, amounts descend. */
const FIRST_DIR: Record<SortKey, Dir> = { issue: 'asc', tier: 'asc', state: 'asc', mrs: 'asc',
  usd: 'desc', credits: 'desc', agent_ms: 'desc', waiting_ms: 'desc', lead_ms: 'desc', human: 'desc', wasted_usd: 'desc',
  polling_usd: 'desc', review_runs: 'desc' }

function IssueTable({ rows, total, onRuns, unread, repoName }: { rows: IssueRow[]; total: number; onRuns?: (r: IssueRow) => void; unread?: boolean
  repoName?: (binding: string) => string }) {
  const [sort, setSort] = useState<{ key: SortKey; dir: Dir }>({ key: 'usd', dir: 'desc' })
  const [all, setAll] = useState(false)
  const [showReview, setShowReview] = useState(false)
  const value = SORT_VALUE[sort.key]
  const order = (a: IssueRow, b: IssueRow) => {
    const va = value(a), vb = value(b)
    if (va === vb) return (b.usd - a.usd) || ((a.issue ?? 0) - (b.issue ?? 0))
    if (va === null) return 1
    if (vb === null) return -1
    const c = typeof va === 'string' ? va.localeCompare(String(vb)) : va - (vb as number)
    return sort.dir === 'asc' ? c : -c
  }
  // #608: an issue with no crew turn here (only the code host's review runs) is not a task's
  // cost: it is listed apart, folded, and the counts and tiers leave it out.
  const attributed = rows.filter(r => r.issue !== null && !r.review_only).sort(order)
  const reviewOnly = rows.filter(r => r.issue !== null && r.review_only).sort(order)
  const reviewOnlyUsd = reviewOnly.reduce((t, r) => t + r.usd, 0)
  const none = rows.find(r => r.issue === null && !r.label)
  const patrol = rows.find(r => r.issue === null && r.label === 'crew patrol')
  const shown = all ? attributed : attributed.slice(0, 25)
  const th = (key: SortKey, label: string, right = true) => (
    <th className={right ? 'fc-r' : undefined} scope="col"
      aria-sort={sort.key === key ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button type="button" onClick={() => setSort(s => s.key === key ? { key, dir: s.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: FIRST_DIR[key] })}>
        {label}{sort.key === key ? (sort.dir === 'asc' ? ' ↑' : ' ↓') : ''}</button>
    </th>
  )
  const reviews = (r: IssueRow) => r.review_runs
    ? <span title={`${r.review_runs} AI review ${r.review_runs === 1 ? 'run' : 'runs'} in CI; the most rounds one reviewer took: ${r.review_rounds ?? 0}${r.review_timed_out ? `; ${r.review_timed_out} cut by the timeout` : ''}`}>
      {`${r.review_runs} AI ${r.review_runs === 1 ? 'review' : 'reviews'} · ${r.review_rounds ?? 0} ${r.review_rounds === 1 ? 'round' : 'rounds'}`}
      {r.review_timed_out ? <> · <span className="fc-warn-text">{r.review_timed_out} timed out</span></> : null}</span>
    : <span className="fc-dash">—</span>
  const issueRow = (r: IssueRow) => (
            <tr key={r.key ?? r.issue} data-tone={r.runaway ? 'hot' : r.review_only ? 'dim' : undefined} className={onRuns ? 'fc-row-btn' : undefined}
              tabIndex={onRuns ? 0 : undefined} title={onRuns ? `Show the runs of #${r.issue}` : undefined}
              onClick={() => onRuns && r.issue != null && onRuns(r)}
              onKeyDown={e => {
                // Enter on the issue's link opens the issue, not the runs.
                if (e.target !== e.currentTarget) return
                if (onRuns && r.issue != null && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onRuns(r) }
              }}>
              <td className="fc-issue">
                {repoName && r.repo && <span className="fc-bar-meta">{repoName(r.repo)} </span>}
                {safeHref(r.url) ? <a className="fc-link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer" title={r.title} onClick={e => e.stopPropagation()}>
                  <span className="fc-num">#{r.issue}</span> <span className="fc-title">{r.title}</span></a>
                  : <><span className="fc-num">#{r.issue}</span> <span className="fc-title" title={r.title}>{r.title}</span></>}
                {r.runaway && <> <Chip tone="hot" title="More than 2.5x its tier's median cost">runaway</Chip></>}
                {r.incomplete && <> <Chip tone="warn" title="A read of one of its merge requests stopped before the end (an error, the time, or the page bound): its cost may be higher">cost may be higher: some merge request data was not read</Chip></>}
              </td>
              <td>{unread ? <Needs /> : r.tier ? <span className="fc-tier">{r.tier}</span> : <span className="fc-dash">—</span>}</td>
              <td>{unread ? <Needs /> : r.merged_mrs.length ? <Chip tone="ok">merged</Chip> : r.state === 'closed' ? <Chip tone="ok">closed</Chip>
                : r.state ? <Chip>{r.state === 'opened' ? 'open' : r.state}</Chip> : <span className="fc-dash">—</span>}</td>
              <td className="fc-r"><b>{money(r.usd)}</b></td>
              <td className="fc-r fc-reviews">{reviews(r)}</td>
              <td className="fc-r">{credits(r.credits)}</td>
              <td className="fc-r">{dur(r.agent_ms)}</td>
              <td className="fc-r">{r.waiting_ms == null && unread ? <Needs /> : dur(r.waiting_ms)}</td>
              <td className="fc-r">{unread ? <Needs /> : dur(r.lead_ms)}</td>
              <td className="fc-r">{r.human || <span className="fc-dash">0</span>}</td>
              <td className="fc-r">{r.wasted_usd ? money(r.wasted_usd) : <span className="fc-dash">—</span>}</td>
              <td className="fc-r" title="Idle polling while this issue waited — not part of its work cost">{r.polling_usd != null ? money(r.polling_usd) : <span className="fc-dash">—</span>}</td>
              <td className="fc-num">{r.mrs.length ? r.mrs.map(m => '!' + m).join(' ') : <span className="fc-dash">—</span>}</td>
            </tr>
  )
  return (
    <div className="fc-table-wrap">
      <table className="fc-table">
        <thead><tr>
          {th('issue', 'Issue', false)}{th('tier', 'Tier', false)}{th('state', 'State', false)}
          {th('usd', 'Cost')}{th('review_runs', 'Reviews')}
          {th('credits', 'Credits')}{th('agent_ms', 'Agent time')}
          {th('waiting_ms', 'Waiting')}{th('lead_ms', 'Lead time')}{th('human', 'Human')}{th('wasted_usd', 'Wasted')}
          {th('polling_usd', 'Polling')}
          {th('mrs', 'MRs', false)}
        </tr></thead>
        <tbody>
          {shown.map(r => issueRow(r))}
          {patrol && (
            <tr data-tone="dim">
              <td colSpan={3} title="Idle turns: a crew woke, changed no issue's phase and edited nothing — sweeping the queue, or polling an issue it holds while it waits for CI, approval or the reporter">Crew patrol, idle <span className="fc-bar-meta">· queue sweeps and polling{total ? ` · ${pct(patrol.credits / total)} of spend` : ''}</span></td>
              <td className="fc-r">{money(patrol.usd)}</td><td /><td className="fc-r">{credits(patrol.credits)}</td><td className="fc-r">{dur(patrol.agent_ms)}</td>
              <td className="fc-r" colSpan={3} /><td className="fc-r">{patrol.wasted_usd ? money(patrol.wasted_usd) : '—'}</td><td /><td />
            </tr>
          )}
          {none && (
            <tr data-tone="dim">
              <td colSpan={3}>No issue <span className="fc-bar-meta">· chats, warm-up, gateway background{total ? ` · ${pct(none.credits / total)} of spend` : ''}</span></td>
              <td className="fc-r">{money(none.usd)}</td><td /><td className="fc-r">{credits(none.credits)}</td><td className="fc-r">{dur(none.agent_ms)}</td>
              <td className="fc-r" colSpan={3} /><td className="fc-r">{none.wasted_usd ? money(none.wasted_usd) : '—'}</td><td /><td />
            </tr>
          )}
          {reviewOnly.length > 0 && (
            <tr data-tone="dim" data-testid="fc-review-only">
              <td colSpan={3} title="Issues only the code host's AI review runs reached in this window: no crew turn of theirs was collected here (worked before the window, or by a gateway this page does not read). They are not in Issues worked, the tier medians or the runaway mark.">
                <button type="button" className="fc-link-btn" aria-expanded={showReview} onClick={() => setShowReview(v => !v)}>
                  {showReview ? 'Hide' : 'Show'} {reviewOnly.length} review-only {reviewOnly.length === 1 ? 'issue' : 'issues'}</button>
                <span className="fc-bar-meta"> · review only, crew spend not collected: only AI review ran here, no crew turn was recorded · the amount is in the total spend · not in Issues worked, the tier medians or the runaway mark</span></td>
              <td className="fc-r">{money(reviewOnlyUsd)}</td><td colSpan={9} />
            </tr>
          )}
          {showReview && reviewOnly.map(r => issueRow(r))}
        </tbody>
      </table>
      {attributed.length > 25 && <button type="button" className="fc-btn" style={{ marginTop: 8 }} onClick={() => setAll(!all)}>
        {all ? 'Show top 25' : `Show all ${attributed.length}`}</button>}
    </div>
  )
}

function StageTime({ stages }: { stages: Stage[] }) {
  // #308: two labelled columns, each on its own scale; longest agent time first; no dash
  // where a stage has no waiting.
  const rows = stages.filter(s => s.running_ms + s.waiting_ms > 0)
    .sort((a, b) => (b.running_ms - a.running_ms) || (b.waiting_ms - a.waiting_ms)).slice(0, 10)
  if (!rows.length) return <p className="fc-panel-note">No agent time in this window.</p>
  const maxRun = Math.max(1, ...rows.map(s => s.running_ms))
  const maxWait = Math.max(1, ...rows.map(s => s.waiting_ms))
  const cell = (ms: number, max: number, other: boolean) => ms > 0 ? (
    <span className="fc-stage-cell">
      <span className="fc-bar-track" style={{ height: 7 }}><span className="fc-bar-fill" data-other={other || undefined}
        style={{ display: 'block', width: `${(ms / max) * 100}%` }} /></span>
      <span className="fc-bar-value">{dur(ms)}</span>
    </span>) : null
  return (
    <table className="fc-table fc-stage-table">
      <thead><tr><th scope="col">Stage</th><th scope="col">Agent working</th><th scope="col">Waiting</th></tr></thead>
      <tbody>{rows.map(s => (
        <tr key={s.stage}><td>{s.stage}</td><td>{cell(s.running_ms, maxRun, false)}</td><td>{cell(s.waiting_ms, maxWait, true)}</td></tr>
      ))}</tbody>
    </table>
  )
}

function Outcomes({ rows, rate, onRuns }: { rows: Outcome[]; rate: number; onRuns?: (outcome: string) => void }) {
  if (!rows.length) return <p className="fc-panel-note">No failed, cancelled or cut-off runs in this window.</p>
  return (
    <table className="fc-table">
      <thead><tr><th scope="col">Outcome</th><th className="fc-r" scope="col">Runs</th><th className="fc-r" scope="col">Agent time</th><th className="fc-r" scope="col">Cost</th></tr></thead>
      <tbody>{rows.map(o => (
        <tr key={o.outcome} className={onRuns ? 'fc-row-btn' : undefined} tabIndex={onRuns ? 0 : undefined}
          title={onRuns ? `Show the ${o.outcome.replace('_', ' ')} runs` : undefined}
          onClick={() => onRuns?.(o.outcome)}
          onKeyDown={e => { if (onRuns && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onRuns(o.outcome) } }}>
          <td><Chip tone={o.outcome === 'failed' ? 'danger' : 'warn'}>{o.outcome.replace('_', ' ')}</Chip></td>
          <td className="fc-r">{o.attempts} {o.attempts === 1 ? 'run' : 'runs'}</td><td className="fc-r">{dur(o.ms)}</td>
          <td className="fc-r">{o.unmetered >= o.attempts ? <span className="fc-bar-meta">not reported</span>
            : <>{money(o.credits * rate)}{o.unmetered ? <span className="fc-bar-meta"> + {o.unmetered} not reported</span> : null}</>}</td>
        </tr>
      ))}</tbody>
    </table>
  )
}

// ---- the runs behind a badge or a row (#308) ----
/** A run's stage as "Where the credits go" names it (metrics.stage_of): a run with no stage of its own
 *  is named by its source, and a person's chat session is "Chat", never the raw word "session". */
const SOURCE_STAGE: Record<string, string> = { subagent: 'Subagent', background: 'Overhead', cron: 'Cron', ci: 'CI agent' }
const runStage = (r: Run) => r.stage || SOURCE_STAGE[r.source] || 'Chat'

function RunsPanel({ q, days, day, tz, rate, onClose }: { q: RunsQuery; days: number; day: string; tz: string; rate: number
  onClose: () => void }) {
  const api = useAppApi()
  const [runs, setRuns] = useState<Run[] | null>(null)
  const [total, setTotal] = useState(0)
  const [err, setErr] = useState('')
  useEffect(() => {
    let live = true
    setRuns(null); setErr('')
    // The same bounds as the rows it opened from: the window, or the picked day.
    api.get<{ attempts: Run[]; total?: number }>(`${BASE}/attempts?days=${days}&tz=${encodeURIComponent(tz)}${day ? `&day=${day}` : ''}&${q.query}`)
      .then(r => { if (live) { setRuns(r.attempts); setTotal(r.total ?? r.attempts.length) } }).catch(e => { if (live) setErr(String((e as Error).message || e)) })
    return () => { live = false }
  }, [api, q.query, days, day, tz])
  const shown = (runs || []).slice().reverse()
  return (
    <Panel title={q.title} note={!runs ? undefined : total > runs.length
      ? `The newest ${runs.length} of ${total} runs, newest first` : `${runs.length} ${runs.length === 1 ? 'run' : 'runs'}, newest first`}
      actions={<button type="button" className="fc-btn" onClick={onClose}>Close</button>}>
      {err ? <p className="fc-panel-note" role="alert">{err}</p> : !runs ? <p className="fc-panel-note">Loading…</p>
        : !runs.length ? <p className="fc-panel-note">No such run in this window.</p> : (
        <div className="fc-table-wrap"><table className="fc-table">
          <thead><tr><th scope="col">Ended</th><th scope="col">Issue</th><th scope="col">Stage</th><th scope="col">Outcome</th>
            <th className="fc-r" scope="col">Agent time</th><th className="fc-r" scope="col">Cost</th></tr></thead>
          <tbody>{shown.map(r => (
            <tr key={r.id}>
              <td>{dayLabel(r.end)} {clock(r.end)}</td>
              <td>{r.issue != null ? <span className="fc-num">#{r.issue}</span> : <span className="fc-dash">—</span>}</td>
              <td>{runStage(r)}</td>
              <td>{r.outcome.replace('_', ' ')}</td>
              <td className="fc-r">{dur(r.agent_ms)}</td>
              <td className="fc-r">{r.metered ? money(r.credits * rate) : <span className="fc-bar-meta">not reported</span>}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </Panel>
  )
}

// ---- settings ----
function ThemePicker({ theme, onTheme, mode, hostPalette }: { theme: Theme; onTheme: (t: Theme) => void
  mode: 'light' | 'dark'; hostPalette: string }) {
  const host = PALETTES.find(p => p.slug === hostPalette)
  const factory = { light: { bg: '#F2F4F7', card: '#FFFFFF', accent: '#ED7100' }, dark: { bg: '#111821', card: '#18212C', accent: '#F08A24' } }
  const option = (value: Theme, label: string, sw: Palette['light'] | undefined, note?: string) => (
    <button key={value} type="button" role="radio" aria-checked={theme === value} className="fc-theme" onClick={() => onTheme(value)}
      title={note}>
      <span className="fc-theme-sw" aria-hidden="true" style={sw ? { background: sw.bg } : undefined}>
        <i style={sw ? { background: sw.card } : undefined} /><b style={sw ? { background: sw.accent } : undefined} />
      </span>
      <span className="fc-theme-label">{label}</span>
    </button>
  )
  return (
    <div className="fc-themes" role="radiogroup" aria-label="Theme">
      {option('host', 'Kiro Crew theme', host?.[mode], 'Follows the theme picked in Kiro Crew')}
      {option('factory', 'Factory', factory[mode], 'The orange cost-console look')}
      {PALETTES.map(p => option(p.slug, `${p.emoji} ${p.label}`, p[mode]))}
    </div>
  )
}

function SettingsPanel({ value, onSave, onClose, theme, onTheme, mode, hostPalette, focus }: { value: Settings
  onSave: (s: Settings) => Promise<string>; onClose: () => void; theme: Theme; onTheme: (t: Theme) => void
  mode: 'light' | 'dark'; hostPalette: string; focus?: 'budget' }) {
  const [s, setS] = useState(value)
  // #308: "Set a budget" opens the panel at the budget field.
  useEffect(() => {
    if (focus !== 'budget') return
    const el = document.getElementById('fc-budget_usd') as HTMLInputElement | null
    el?.scrollIntoView?.({ block: 'center' }); el?.focus(); el?.select?.()
  }, [focus])
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const rate = Number(s.usd_per_credit), budget = Number(s.budget_usd || 0)
  const rateBad = !(rate >= 0 && rate < 10), budgetBad = !(budget >= 0)
  const field = (key: keyof Settings, label: string, hint: string, extra: Record<string, unknown> = {}) => (
    <div className="fc-field">
      <label htmlFor={`fc-${key}`}>{label}</label>
      <input id={`fc-${key}`} value={String(s[key] ?? '')} onChange={e => setS({ ...s, [key]: e.target.value })}
        aria-describedby={`fc-${key}-hint`} {...extra} />
      <small id={`fc-${key}-hint`}>{hint}</small>
    </div>
  )
  const save = async () => {
    setBusy(true)
    const err = await onSave({ ...s, usd_per_credit: rate, budget_usd: budget })
    setMsg(err || 'Saved.')
    setBusy(false)
  }
  return (
    <Panel title="Settings" actions={<button type="button" className="fc-btn" onClick={onClose}>Close</button>}>
      <div className="fc-form">
        {field('budget_usd', 'Budget per day (USD)', '0 = no budget. The burn panel compares today’s spend with it.',
          { type: 'number', min: 0, step: 1, inputMode: 'decimal', 'aria-invalid': budgetBad })}
        {field('usd_per_credit', 'USD per credit', 'Kiro Power: $200 per 10,000 credits = 0.02.',
          { type: 'number', min: 0, max: 10, step: 0.001, inputMode: 'decimal', 'aria-invalid': rateBad })}
        <div className="fc-field">
          <span className="fc-field-label">Repositories</span>
          <small>The repositories Issue Radar EE serves on this gateway. Factory Costs reads each one the way the radar does, with nothing to set here.{s.old_connection ? ' The code host connection set here before (Forge, Forge URL, Project, Token file) is not used any more.' : ''}</small>
        </div>
        {/* #548: the accounts that are not people come from the radar, per repository. */}
        <div className="fc-field">
          <span className="fc-field-label">Accounts that are not people</span>
          <small>The factory's own accounts that comment on issues and merge requests (its crews, triager, merger and app account). Issue Radar EE names them for each repository, so nothing is set here, and their comments do not count as a person's.{s.old_bot_users ? ' The bot accounts typed here before are not used any more.' : ''}</small>
        </div>
      </div>
      <div className="fc-toolbar" style={{ marginTop: 12 }}>
        <button type="button" className="fc-btn fc-btn-primary" disabled={busy || rateBad || budgetBad} onClick={save}>{busy ? 'Saving…' : 'Save'}</button>
        {msg && <span role="status" className="fc-panel-note">{msg}</span>}
      </div>
      <div className="fc-field" style={{ marginTop: 16 }}>
        <span className="fc-field-label">Theme</span>
        <ThemePicker theme={theme} onTheme={onTheme} mode={mode} hostPalette={hostPalette} />
        <small>Every built-in Kiro Crew theme, in the current light or dark mode; Factory is the orange cost-console look. Applies at once, saved in this browser.</small>
      </div>
    </Panel>
  )
}

// ---- states ----
function Skeleton() {
  return (
    <div aria-busy="true" aria-label="Loading" style={{ display: 'grid', gap: 16 }}>
      <div className="fc-hero"><div className="fc-skel" style={{ height: 290 }} /><div className="fc-skel" style={{ height: 290 }} /></div>
      <div className="fc-kpis">{[0, 1, 2, 3, 4].map(i => <div key={i} className="fc-skel" style={{ height: 84 }} />)}</div>
      <div className="fc-skel" style={{ height: 320 }} />
    </div>
  )
}

// ---- page ----
/** #308: the hint of the badge "N% of the spend was work on a task": where the rest went. */
function restOfSpend(k: Summary['kpis'], rate: number): string {
  const u = k.unattributed
  if (!u) return 'The rest was spent outside any task.'
  const part = (label: string, v: number) => v > 0 ? `${label} ${money(v * rate)} (${pct(k.credits ? v / k.credits : 0)})` : ''
  const parts = [part('crews that woke, checked the tracker, found nothing to take and stopped:', u.patrol),
    part('your own chats:', u.chat), part('helper agents with no task:', u.helpers), part('other runs with no task:', u.other)].filter(Boolean)
  return parts.length ? `The rest: ${parts.join('; ')}.` : 'All of the spend was work on a task.'
}

/** #308: "11 runs failed or were cut off today"; *period* carries its preposition. */
function failedNote(rows: Outcome[], period: string): string {
  const n = rows.reduce((t, o) => t + o.attempts, 0)
  return n ? `${n} ${n === 1 ? 'run' : 'runs'} failed or ${n === 1 ? 'was' : 'were'} cut off ${period} · choose a row for its runs`
    : `None ${period}`
}

export default function FactoryCosts() {
  const api = useAppApi()
  const mode = useHostMode()
  const [theme, setTheme] = useTheme()
  const hostPalette = useHostPalette()
  const palette = theme === 'factory' ? undefined : theme === 'host' ? hostPalette || undefined : theme
  // #647: the window the switch names; the summary's days and, for Yesterday, its one day.
  const [win, setWinRaw] = useState<Win>('today')
  const days = winDays(win)
  const fixed = winDay(win)
  const [day, setDay] = useState('')          // 'YYYY-MM-DD' picked on the chart, '' = whole window
  const [flag, setFlag] = useState(false)     // highlight days over budget
  const [dayData, setDayData] = useState<Summary | null>(null)
  const setWin = (v: Win) => { setWinRaw(v); setDay(''); setFlag(false) }
  const pickDay = (v: string) => { setFlag(false); setDay(cur => cur === v ? '' : v) }
  const [dim, setDim] = useState<'model' | 'stage' | 'agent' | 'source'>('model')
  const [data, setData] = useState<Summary | null>(null)
  const [err, setErr] = useState('')
  const [settings, setSettings] = useState<Settings | null>(null)
  const [showSettings, setShowSettings] = useState<false | 'all' | 'budget'>(false)
  const [runs, setRuns] = useState<RunsQuery | null>(null)   // #308: the runs behind a badge or a row
  const [repo, setRepo] = useState('')   // #319: '' = every repository of the radar
  const inflight = useRef(false)
  const reqId = useRef(0)
  const tz = useMemo(() => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || '' } catch { return '' } }, [])

  // #569: the end time of the last read when Refresh was pressed; "Reading…" until a later read ended.
  const [readBefore, setReadBefore] = useState<number | null>(null)
  const load = useCallback(async (force = false) => {
    if (inflight.current && !force) return
    if (!force && document.visibilityState === 'hidden') return
    inflight.current = true
    const id = ++reqId.current
    try {
      const q = `${BASE}/summary?days=${days}&tz=${encodeURIComponent(tz)}${repo ? `&repo=${encodeURIComponent(repo)}` : ''}`
      const main = fixed ? `${q}&day=${fixed}` : q
      // The week stays loaded for the chart; a picked day is a second, cut-down summary.
      const [res, one] = await Promise.all([api.get<Summary>(main), day ? api.get<Summary>(`${q}&day=${day}`) : Promise.resolve(null)])
      if (id === reqId.current) { setData(res); setDayData(one && one.day === day ? one : null); setErr('') }
    } catch (e) {
      if (id === reqId.current) setErr(String((e as Error).message || e))
    } finally {
      if (id === reqId.current) inflight.current = false
    }
  }, [api, days, fixed, day, tz, repo])

  useEffect(() => { load(true); const t = setInterval(() => load(), POLL_MS); return () => clearInterval(t) }, [load])
  useEffect(() => { api.get<Settings>(`${BASE}/settings`).then(setSettings).catch(() => {}) }, [api])
  // #546: a picked repository the radar no longer lists goes back to all, never "Loading" for good;
  // only on a list the radar gave (no repos_reason), so a radar that cannot list for a while keeps it.
  const listed = (data?.coverage.repos?.length ?? 0) > 0 && !data?.coverage.repos_reason
  useEffect(() => { if (repo && data && listed && !(data.coverage.repos ?? []).some(r => r.binding === repo)) setRepo('') }, [data, repo, listed])

  const saveSettings = async (s: Settings) => {
    try { setSettings(await api.put<Settings>(`${BASE}/settings`, s)); await load(true); return '' }
    catch (e) { return String((e as Error).message || e) }
  }

  // Everything below the chart follows the picked day; the chart and the window panel keep the window.
  const view = (day && dayData) || data
  const k = view?.kpis
  const cov = view?.coverage
  // #608: the days every number covers: from the first gateway turn in the window (one for a day).
  const ran = day || fixed ? 1 : (k?.active_days || days)
  // #517: on a page cut to one repository, only that repository's rows say what to fix.
  // #546: the one just picked, also while its numbers are on their way.
  const cut = repo || cov?.repo || ''
  const covRepos = cut ? (cov?.repos ?? []).filter(r => r.binding === cut) : (cov?.repos ?? [])
  // #546: another repository (or all of them) was picked and its numbers have not arrived, or
  // the refresh failed: the numbers on screen are not the picked repository's either way.
  const repoStale = !!data && listed && (data.coverage.repo ?? '') !== repo
  // The window was switched (or a day picked) and its data has not arrived: the panels still show the old view.
  const stale = repoStale || (!!data && !err && (data.window_days !== days || (data.day || '') !== fixed || (!!day && dayData?.day !== day)))
  // #546: the page shows all of several repositories, so each warning starts with its repository.
  const several = (cov?.repos?.length ?? 0) > 1 && !cut
  const repoLabel = repo ? (data?.coverage.repos?.find(r => r.binding === repo)?.project || repo) : 'all repositories'
  // #569: a repository whose first read has not ended shows one notice, no "partial" and no review count.
  const firstReads = cov?.forge_first_read ?? []
  const firstOnly = !!cov?.forge_unread && cov.forge_cause === 'first_read'
  const forgeChip = !cov || repoStale ? null : !cov.forge ? <Chip title="No CI time, lead time or approval wait">Forge not configured</Chip>
    : firstOnly ? <Chip>{cov.forge} first read</Chip>
    : cov.forge_unread ? <Chip tone="warn" title={cov.forge_error}>{cov.forge} not read</Chip>
    : cov.forge_error ? <Chip tone="warn" title={cov.forge_error}>{cov.forge} partial</Chip> : <Chip tone="ok">{cov.forge} connected</Chip>
  // #322: the review agents' spend is read from their CI jobs' kiro-usage artifacts. #607: the chip
  // says how many review runs have no cost here and about what they cost, and from which day 90%
  // of runs have a record; short runs (the job skipped itself) and jobs that never started are apart.
  const rv = cov?.forge_review
  const reviewChip = !rv || repoStale || firstOnly ? null : <Chip tone={rv.no_cost ? 'warn' : undefined}
    title={`Over everything the code host read (its whole read window, whatever days are picked): ${rv.jobs} of ${rv.runs} review runs have a usage record. The amount is those without one at the mean of the recorded runs, and no total on this page includes it. 90% recorded from: the first day from which 9 in 10 runs have a record. Not counted as runs: ${rv.short} short (the job skipped itself before a model ran) and ${rv.not_started} that never started.`}>
    {rv.no_cost ? <>{rv.no_cost} of {rv.runs} review runs have no cost here{rv.no_cost_usd != null ? `, about ${money(rv.no_cost_usd)} not counted` : ''}{rv.full_from ? ` · 90% recorded from ${utcDay(rv.full_from)}` : ''}</>
      : <>Review spend from {rv.runs} review {rv.runs === 1 ? 'run' : 'runs'}</>}</Chip>

  return (
    <FirstReading.Provider value={firstOnly}>
    <div className="fc" data-fc-theme={theme === 'factory' ? 'factory' : 'kiro'} data-fc-palette={palette} data-fc-mode={mode} style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <style>{css + paletteCss}</style>
      <PageHeader title="Factory Costs" subtitle="Kiro credits the factory spends, per task, stage and model"
        actions={<div className="fc-toolbar">
          <Seg<Win> label="Window" value={win} onChange={setWin} options={[['today', 'Today'], ['yesterday', 'Yesterday'], [7, '7 days'], [30, '30 days']] as const} />
          {(data?.coverage.repos?.length ?? 0) > 1 && <label className="fc-field-label fc-toolbar-field">Repository
            <select value={repo} onChange={e => setRepo(e.target.value)} aria-label="Repository">
              <option value="">All repositories</option>
              {data!.coverage.repos!.map(r => <option key={r.binding} value={r.binding}>{r.project || r.binding}</option>)}
            </select></label>}
          {day && <span className="fc-daychip">{dayName(day)}<button type="button" aria-label={`Show the whole window, not only ${dayName(day)}`} onClick={() => setDay('')}>×</button></span>}
          <button type="button" className="fc-btn" onClick={() => {
            // #569: Refresh only wakes the gateway's read; "Reading…" stays until a read ended after it.
            const before = data?.coverage.forge_read_at ?? null
            api.post(`${BASE}/refresh`, {}).then(() => { setReadBefore(before); return load(true) },
              () => setErr('The gateway did not get the request to read now. Check the connection to the gateway, then press Refresh again.'))
          }}
            title="The gateway reads the code hosts by itself every few minutes; Refresh asks it to read now">Refresh</button>
          <button type="button" className="fc-btn" aria-expanded={!!showSettings} onClick={() => setShowSettings(showSettings ? false : 'all')}>Settings</button>
        </div>} />
      <div className="fc-page" data-loading={stale || undefined} aria-busy={(stale && !err) || undefined}>
        {data && cov && k && (
          <div className="fc-toolbar" aria-label="Data coverage">
            {stale && !err && <Chip tone="warn">Loading {repoStale ? repoLabel : day ? dayName(day) : winLabel(win)}…</Chip>}
            {forgeChip}
            {!repoStale && readBefore != null && cov.forge && !firstOnly && cov.forge_read_at === readBefore && <span role="status"><Chip
              title="Refresh asked the gateway to read the code host now; the numbers change once that read has ended">Reading {cov.forge}…</Chip></span>}
            {reviewChip}
            {!repoStale && k.unmetered_attempts > 0 && <Chip tone="warn" onClick={() => setRuns({ title: 'Runs that ended before a cost was reported', query: 'unmetered=1' })}
              title="Each of these runs broke off before Kiro reported what it cost: it failed before the model answered, was interrupted or cancelled, or a tool stalled. Their cost is unknown and is not counted in any amount on this page. Choose to list them.">
              {k.unmetered_attempts} {k.unmetered_attempts === 1 ? 'run' : 'runs'} ended before a cost was reported</Chip>}
            {!repoStale && k.credits > 0 && <Chip tone={k.attributed_share < 0.7 ? 'warn' : undefined} title={restOfSpend(k, view!.usd_per_credit)}>
              {pct(k.attributed_share)} of the spend was work on a task</Chip>}
            {/* #547: a repository's own setup and upkeep, beside its tasks' work; all repositories: what is no repository's. */}
            {!repoStale && !several && (k.upkeep_credits ?? 0) > 0 && <Chip
              title="This repository's design chats (known from Issue Radar's design records) and the chats that set its factory up (from the moment they named the repository), apart from its crews' work. A design chat's runs on an issue are also in the share of work on a task.">
              Setup and factory upkeep {money(k.upkeep_credits! * view!.usd_per_credit)}</Chip>}
            {!repoStale && several && (k.no_repo_credits ?? 0) > 0 && <Chip
              title="Runs that belong to no repository: chats that are no design chat and named none, their helpers, the gateway's own calls. They are in this total and on no repository's page.">
              No repository {money(k.no_repo_credits! * view!.usd_per_credit)}</Chip>}
            {!repoStale && <span className="fc-panel-note" title="When the gateway's last read of the code host ended">Updated {clock(cov.forge_read_at ?? data.generated_at)}{data.tz !== 'UTC' ? ` · ${data.tz}` : ''}</span>}
          </div>
        )}
        {err && <div className="fc-banner" data-tone="danger" role="alert"><strong>Refresh failed.</strong>
          <span>{data ? `Showing data${repoStale ? ` of ${data.coverage.repo ? (data.coverage.repos?.find(r => r.binding === data.coverage.repo)?.project || data.coverage.repo) : 'all repositories'}` : ''} from ${clock(data.coverage.forge_read_at ?? data.generated_at)}. ` : ''}{err}</span></div>}
        {cov && (cov.repos?.length ?? 0) === 0 && cov.repos_reason && <div className="fc-banner" role="status"><strong>No repository to read.</strong>
          <span>{cov.repos_reason}. Spend is counted from this gateway's own records; every number that needs the code host says so.</span></div>}
        {!repoStale && firstReads.map(f => <div key={f.repo} className="fc-banner" role="status"><strong>{firstReadText(f)}</strong>
          <span>The gateway reads the code host by itself; this page shows the numbers once the read has ended.</span></div>)}
        {cov && (cov.repos?.length ?? 0) > 1 && covRepos.filter(r => r.unread && !r.first_read && (!cov.forge_unread || (r.fix && !cov.forge_fix))).map(r =>
          <div key={r.binding} className="fc-banner" role="status"><strong>{r.project || r.binding} could not be read.</strong>
            <span>{r.fix ? <RadarFix error={r.error} fix={r.fix} /> : unreadText(r.project || r.binding, 'radar', r.error)} Its tasks show every number that needs the code host as unknown.</span></div>)}
        {cov?.forge_unread && !firstOnly && !repoStale && <div className="fc-banner" role="status"><strong>{cov.forge || 'The code host'} could not be read.</strong>
          <span>{cov.forge_fix ? <RadarFix error={cov.forge_error} fix={cov.forge_fix} />
            : cov.forge_cause === 'radar' && covRepos.some(r => r.unread) && covRepos.filter(r => r.unread).every(r => r.fix) ? 'Each repository below says why and where to put it right.'
            : unreadText(cov.forge || 'The code host', cov.forge_cause || '', cov.forge_error)} The review agents' spend in CI is not counted in any amount here, and each number that needs the code host says so.</span></div>}
        {cov?.forge_error && !cov.forge_unread && !repoStale && !several && <div className="fc-banner" role="status"><strong>{cov.forge || 'Forge'} data is partial.</strong>
          <span>{cov.forge_error}. {cov.forge_mrs_reach != null && data
            ? reachText(cov.forge_mrs_reach, data.generated_at)
            : ''}CI time, lead time, MR links and the review agents' spend in CI may be missing.</span></div>}
        {/* #546: with several repositories each partial one has its own banner, starting with its name; an unread one has its banner above. */}
        {cov?.forge_error && !cov.forge_unread && !repoStale && several && covRepos.filter(r => r.error && !r.unread).map((r, i, partial) =>
          <div key={r.binding} className="fc-banner" role="status"><strong>{r.project || r.binding}: data is partial.</strong>
            <span>{r.error}. {/* the reach covers them all: said once, on the last */ i === partial.length - 1 && cov.forge_mrs_reach != null && data
              ? reachText(cov.forge_mrs_reach, data.generated_at) : ''}CI time, lead time, MR links and the review agents' spend in CI may be missing.</span></div>)}

        {showSettings && settings && <SettingsPanel value={settings} onSave={saveSettings} onClose={() => setShowSettings(false)} theme={theme} onTheme={setTheme} mode={mode} hostPalette={hostPalette}
          focus={showSettings === 'budget' ? 'budget' : undefined} />}
        {runs && view && <RunsPanel q={repo ? { ...runs, query: `${runs.query}&repo=${encodeURIComponent(repo)}` } : runs}
          days={days} day={day || fixed} tz={tz} rate={view.usd_per_credit} onClose={() => setRuns(null)} />}

        {!data || !view ? (err ? null : <Skeleton />) : data.kpis.attempts === 0 ? (
          <section className="fc-panel"><div className="fc-empty">
            <div className="fc-empty-title">No agent turns in this window</div>
            <div>Nothing has spent credits {winPhrase(win)}. {win === 'yesterday' ? 'Widen the window.' : 'Run a task, or widen the window.'}</div>
            {win !== 30 && <button type="button" className="fc-btn" onClick={() => setWin(win === 7 ? 30 : 7)}>Show {win === 7 ? '30' : '7'} days</button>}
          </div></section>
        ) : (
          <>
            <div className="fc-hero">
              <BurnPanel d={data} win={win} sel={day ? dayData : null} flag={flag} onFlag={() => setFlag(f => !f)} onSetBudget={() => setShowSettings('budget')} />
              <BurnChart d={data} win={win} day={day} flag={flag} onPick={pickDay} />
            </div>

            <div className="fc-kpis">
              {/* #608: every tile covers the same days, from the first gateway turn in the window */}
              <Tile label="Cost per merged MR" value={cov!.forge_unread || (k!.merged_mrs === null && !!cov!.forge) ? <Needs /> : money(k!.usd_per_merged_mr)}
                sub={cov!.forge_unread ? 'merge requests are read from the code host' : k!.merged_mrs === null ? 'a repository could not be read' : k!.merged_mrs ? `${k!.merged_mrs} merged in ${daysWord(ran)} · all spend / merged MRs` : cov!.forge ? 'no MR merged in this window' : 'needs the forge'} />
              <Tile label="Wasted" value={<span title="Adds only the runs whose cost was reported; a run that ended before its cost was reported counts as unknown, not as zero">{money(k!.wasted_usd)}</span>}
                sub={`${k!.credits ? pct(k!.wasted_credits / k!.credits) : '0%'} of spend · failed or cut-off runs, known costs only`} />
              <Tile label="Rework" value={<span title="AI review runs of a merge request after each reviewer's first run of it, and the crew turns that fixed a review finding or a merge conflict">{money(k!.rework_usd ?? 0)}</span>}
                sub={`${k!.usd && k!.rework_usd != null ? pct(k!.rework_usd / k!.usd) : '0%'} of spend · review rounds after the first ${money(k!.rework_review_usd ?? 0)} · crew fixes ${money(k!.rework_crew_usd ?? 0)}`} />
              <Tile label="Issues worked" value={k!.issues} sub={cov!.forge_unread
                ? <>{k!.resolved_by_crews ?? 0} finished, from the crews' own records · with a merged MR: <Needs /></>
                : `${view.issues.filter(r => r.merged_mrs.length && !r.review_only).length} with a merged MR${k!.review_only_issues ? ` · ${k!.review_only_issues} review only, listed apart` : ''}`} />
              <Tile label="Agent time" value={dur(k!.agent_ms)} sub={`${nf0.format(k!.attempts)} turns`} />
              <Tile label="Approvals, overrides and messages" value={k!.human_interventions ?? <Needs />}
                sub={cov!.forge_unread ? <>a person's messages only · approvals and overrides: <Needs /></>
                  : `a person's chat messages, MR approvals, and overrides of an AI review (/factory override) · ${daysWord(ran)}`} />
              <Tile label="Crew patrol, idle" value={money(k!.patrol_usd ?? 0)}
                sub={<>
                  {`${nf0.format(k!.patrol_turns ?? 0)} idle turns (${nf0.format(k!.patrol_timer_turns ?? 0)} by the timer, ${nf0.format(k!.patrol_signal_turns ?? 0)} by a signal, ${nf0.format(Math.max(0, (k!.patrol_turns ?? 0) - (k!.patrol_timer_turns ?? 0) - (k!.patrol_signal_turns ?? 0)))} other)${k!.credits ? ` · ${pct((k!.patrol_credits ?? 0) / k!.credits)} of spend` : ''} · ${nf0.format(k!.stalled_wakes ?? 0)} stalled wakes`}
                  {view.idle && view.idle.length > 1 && <><br />{view.idle.map((r, i) => <span key={r.wait} className="fc-bar-meta">{i ? ' · ' : ''}{r.wait}: {money(r.usd)}</span>)}</>}
                </>} />
            </div>

            <div className="fc-grid-2">
              <Panel title="Cost per task, by tier" note="Median cost per issue; the tick marks the most expensive one">
                <TierBars tiers={view.tiers} rate={view.usd_per_credit} unread={cov!.forge_unread} />
              </Panel>
              <Panel title="Where the credits go" note="Top 8, the rest folded into Other"
                actions={<Seg label="Group by" value={dim} onChange={setDim}
                  options={[['model', 'Model'], ['stage', 'Stage'], ['agent', 'Agent'], ['source', 'Source']] as const} />}>
                <RankedBars rows={view.breakdown[dim]} rate={view.usd_per_credit} total={k!.credits} />
              </Panel>
            </div>

            <Panel title="Cost per issue" note={`${k!.issues} ${k!.issues === 1 ? 'issue' : 'issues'} · choose a row for its runs · click a column to sort, again to reverse · ${cov!.forge_unread ? 'no row is marked runaway while the tiers are unknown' : 'runaway = over 2.5x its tier median'} · Polling = idle time checking the issue while it waited, apart from its work cost · Reviews = AI review runs in CI · rounds = the most runs one reviewer made of one MR · timed out = runs the timeout cut · Human = approvals, overrides and messages, as the tile counts`}>
              <IssueTable rows={view.issues} total={k!.credits} unread={cov!.forge_unread}
                repoName={(cov!.repos?.length ?? 0) > 1 && !cov!.repo ? (b => cov!.repos!.find(x => x.binding === b)?.project || b) : undefined}
                onRuns={r => setRuns({ title: `Runs of #${r.issue}`, query: `issue=${encodeURIComponent(r.repo ? r.key ?? String(r.issue) : String(r.issue))}` })} />
            </Panel>

            <div className="fc-grid-2">
              <Panel title="Time by stage" note={`Agent working: the agents' own time. Waiting: for CI, for a person's approval, or for the reporter's answer.${cov!.forge_unread ? " Waiting counts only what the crews recorded: the CI queue and the approvals the code host would add need the code host." : ''}`}>
                <StageTime stages={view.stages} /></Panel>
              <Panel title="Failed and cut-off runs" note={failedNote(view.outcomes, day ? `on ${dayName(day)}` : winPhrase(win))}>
                <Outcomes rows={view.outcomes} rate={view.usd_per_credit}
                  onRuns={o => setRuns({ title: `${o.replace('_', ' ')} runs`.replace(/^./, c => c.toUpperCase()), query: `outcome=${encodeURIComponent(o)}` })} /></Panel>
            </div>

            <ul className="fc-coverage" aria-label="How these numbers are made">
              <li>{nf0.format(k!.attempts)} agent turns from {cov!.sources.join(', ')}</li>
              <li>{money(view.usd_per_credit)} per credit</li>
              <li>Days follow {view.tz}</li>
              <li>{cov!.radar_events} Issue Radar records</li>
              <li>Runs that ended before a cost was reported count as unknown, not zero</li>
            </ul>
          </>
        )}
      </div>
    </div>
    </FirstReading.Provider>
  )
}

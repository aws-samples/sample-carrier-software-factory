import { Fragment, useMemo, type ReactNode } from 'react'
import { RefreshCw, MessageSquare, ThumbsUp } from 'lucide-react'
import { relativeDate, readableText } from '../lib/format'
import { providerTerms } from '../lib/links'
import { useIssueRadar } from '../context'
import type { Issue } from '../api'
import ErrorNotice from '../../../components/ErrorNotice'

import { i18nT } from '../../../i18n/t'
// EE: the needs-you tile and list and the In progress tile; their logic is in ee/.
import NeedsYouPanel, { NeedYouTile, useInProgressTile, WeekTiles } from '../ee/NeedsYouPanel'
import OwnerRequests from '../ee/OwnerRequests'
import GatewayStopButtons from '../ee/GatewayStopButtons' // EE (#166): Stop, Hard stop, Resume
import GatewayStoppedLine from '../ee/GatewayStoppedLine' // EE (#166)
import { ReleaseCheckLine } from '../ee/ReleaseNotice' // EE (#271, #651): the grey line; the notice is the frame's
import FreeHandsPanel from '../ee/FreeHandsPanel' // EE (#512): which kinds of issue have free hands
import AppAccountNotice from '../ee/AppAccountNotice' // EE (#517): a repository without an app account here
// Overview — the triage command center. A full-width bento of "what's true
// right now": headline KPIs, the issues most in need of action, label mix,
// backlog age, recent activity, and discussion hotspots. Overview stays a
// snapshot. Every number/row is a shortcut into the (filtered) issue list.
//
// All signals are derived client-side from data the backend already fetches
// (labels, comments, assignees, created/updated timestamps, thumbs-up reactions,
// author association) — no extra round-trips.

const DAY = 86400000

/** Whole days since an ISO timestamp (0 for missing/invalid). */
function ageDays(iso?: string): number {
  if (!iso) return 0
  const t = new Date(iso).getTime()
  if (isNaN(t)) return 0
  return Math.max(0, Math.floor((Date.now() - t) / DAY))
}

/** Epoch-ms for a created/updated timestamp (0 when missing) — for sorting. */
function ts(iso?: string): number {
  const t = new Date(iso ?? 0).getTime()
  return isNaN(t) ? 0 : t
}

export default function OverviewView() {
  const {
    issues, sortedRepoLabels, countByLabel,
    openIssues, setSelectedIssue, toggleLabel,
    refresh, refreshing, issuesLoading, issuesError,
    needsTriage, active,
  } = useIssueRadar()
  // The refresh tooltip names the source, which is not always GitHub.
  const terms = providerTerms(active)

  // ── headline signals + backlog-age histogram, one pass over the issues ──
  const stats = useMemo(() => {
    let untriaged = 0, unanswered = 0, stale = 0, fresh = 0
    const ageBuckets = [0, 0, 0, 0] // <1w · 1–4w · 1–6mo · >6mo
    for (const i of issues) {
      if (needsTriage(i)) untriaged++
      if (i.comments === 0) unanswered++
      if (ageDays(i.updated_at) > 30) stale++
      const age = ageDays(i.created_at)
      if (age <= 7) fresh++
      if (age < 7) ageBuckets[0]++
      else if (age < 30) ageBuckets[1]++
      else if (age < 180) ageBuckets[2]++
      else ageBuckets[3]++
    }
    return { untriaged, unanswered, stale, fresh, ageBuckets }
  }, [issues, needsTriage])

  const open = issues.length
  const pct = (n: number) => (open ? Math.round((n / open) * 100) : 0)

  const inProgress = useInProgressTile() // EE: in place of Unassigned
  const tiles = [
    { key: 'open', label: i18nT('apps.issueRadar.views.overviewView.open_issues'), value: open, sub: '' },
    inProgress,
    { key: 'untriaged', label: i18nT('apps.issueRadar.views.overviewView.untriaged'), value: stats.untriaged, sub: open ? `${pct(stats.untriaged)}% of open` : '' },
    { key: 'unanswered', label: i18nT('apps.issueRadar.views.overviewView.unanswered'), value: stats.unanswered, sub: i18nT('apps.issueRadar.views.overviewView.0_comments') },
    { key: 'stale', label: i18nT('apps.issueRadar.views.overviewView.stale'), value: stats.stale, sub: i18nT('apps.issueRadar.views.overviewView.30d_idle') },
    { key: 'fresh', label: i18nT('apps.issueRadar.views.overviewView.new_this_week'), value: stats.fresh, sub: i18nT('apps.issueRadar.views.overviewView.last_7_days') },
  ]

  const topLabels = useMemo(
    () => sortedRepoLabels
      .map((l) => ({ ...l, count: countByLabel.get(l.name) ?? 0 }))
      .filter((l) => l.count > 0)
      .slice(0, 8),
    [sortedRepoLabels, countByLabel],
  )
  const maxLabel = topLabels[0]?.count ?? 1

  const recentlyUpdated = useMemo(
    () => [...issues].sort((a, b) => ts(b.updated_at) - ts(a.updated_at)).slice(0, 6),
    [issues],
  )

  const hotspots = useMemo(
    () => [...issues]
      .sort((a, b) => (b.comments - a.comments) || ((b.thumbs_up ?? 0) - (a.thumbs_up ?? 0)))
      .slice(0, 6),
    [issues],
  )

  const openDetail = (n: number) => { setSelectedIssue(n); openIssues() }

  if (issuesLoading && open === 0) {
    return <div className="h-full flex items-center justify-center text-muted text-[14px]">{i18nT('apps.issueRadar.views.overviewView.loading_overview')}</div>
  }

  const maxAge = Math.max(1, ...stats.ageBuckets)
  const ageRows = [
    { label: i18nT('apps.issueRadar.views.overviewView.1_week'), n: stats.ageBuckets[0] },
    { label: i18nT('apps.issueRadar.views.overviewView.1_4_weeks'), n: stats.ageBuckets[1] },
    { label: i18nT('apps.issueRadar.views.overviewView.1_6_months'), n: stats.ageBuckets[2] },
    { label: i18nT('apps.issueRadar.views.overviewView.6_months'), n: stats.ageBuckets[3] },
  ]

  // Narrow-first gutter: bare `px-2` is the phone value and `md:px-6` adds the
  // desktop one, flipping at the same 768px `useIsMobile` uses to turn the rail
  // into a top bar. 24px at every width is what this was, and it stacks on the
  // 16px inset of every card below it, so body text started 40px in on a 390px
  // screen. It also made this page the outlier inside its own app: the issue
  // and PR list columns have run an 8px gutter at every width all along.
  return (
    <div className="px-4 md:px-6 pt-4 pb-6 flex flex-col gap-4">
      <GatewayStoppedLine />{/* EE (#166) */}
      <ReleaseCheckLine />{/* EE (#271, #651) */}
      <AppAccountNotice />{/* EE (#517) */}
      {/* First row: what needs you (EE) + a compact refresh, flush to the top. */}
      <div className="flex items-start gap-3">
        <NeedYouTile />
        <GatewayStopButtons runningOnly />{/* EE (#166) */}
        <button
          onClick={() => { if (!refreshing) refresh() }}
          // Inert while a refresh runs, so the name carries the reason: an
          // inert "Refresh issues" reads as unavailable, not busy.
          // `aria-disabled` plus the guard above, NOT `disabled`, which leaves
          // the tab order and drops a keyboard user's focus to the page.
          aria-disabled={refreshing || undefined}
          aria-label={refreshing ? i18nT('apps.issueRadar.views.overviewView.refreshing_issues') : i18nT('apps.issueRadar.views.overviewView.refresh_issues')}
          title={refreshing ? i18nT('apps.issueRadar.views.overviewView.refreshing_issues') : i18nT('apps.issueRadar.views.overviewView.re_fetch_issues_and_labels_from', { provider: terms.providerName })}
          className="flex-shrink-0 inline-flex items-center justify-center h-9 w-9 rounded-lg border border-border text-muted hover:text-text hover:border-border-strong aria-disabled:opacity-40 aria-disabled:cursor-default cursor-pointer"
        >
          <RefreshCw size={14} className={refreshing ? 'animate-spin' : ''} />
        </button>
      </div>

      {/* A failed refresh keeps the cached numbers below, so say it failed. */}
      <ErrorNotice message={issuesError?.message} askAgent />
      <OwnerRequests />
      <NeedsYouPanel />
      <FreeHandsPanel />{/* EE (#512) */}

      {/* KPI strip — fills the width; each tile jumps into the issue list. */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
        {tiles.map((t) => (
          <Fragment key={t.key}>
          <button
            onClick={openIssues}
            className="text-left rounded-xl border border-border bg-bg-elevated shadow-sm p-4 hover:border-border-strong cursor-pointer transition-colors"
          >
            <div className="text-[26px] font-bold text-text leading-none">{t.value}</div>
            <div className="text-[12px] text-muted mt-1.5">{t.label}</div>
            {t.sub && <div className="text-[11px] text-muted opacity-60 mt-0.5">{t.sub}</div>}
          </button>
          {t.key === 'in_progress' && <WeekTiles />}{/* EE: the week's numbers (#101) */}
          </Fragment>
        ))}
      </div>

      {/* Distributions: label mix + backlog age, side by side. */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
        <Panel title={i18nT('apps.issueRadar.views.overviewView.label_distribution')} className="h-80">
          {topLabels.length === 0 ? (
            <Empty>{i18nT('apps.issueRadar.views.overviewView.no_labels_in_use')}</Empty>
          ) : (
            <div className="flex-1 min-h-0 overflow-y-auto scrollbar-none" style={{ scrollbarWidth: 'none' }}>
              <div className="flex flex-col gap-2.5">
                {topLabels.map((l) => (
                  <button key={l.name} onClick={() => toggleLabel(l.name)} aria-label={i18nT('apps.issueRadar.views.overviewView.filter_by_label', { name: l.name })} className="text-left cursor-pointer">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span
                        className="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium max-w-full truncate"
                        style={{ backgroundColor: `#${l.color}`, color: readableText(l.color) }}
                      >
                        {l.name}
                      </span>
                      <span className="text-[11px] text-muted flex-shrink-0 tabular-nums">{l.count} · {pct(l.count)}%</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-bg-hover overflow-hidden">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${(l.count / maxLabel) * 100}%`, backgroundColor: 'color-mix(in srgb, var(--muted) 45%, transparent)' }}
                      />
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </Panel>

        <Panel title={i18nT('apps.issueRadar.views.overviewView.backlog_age')} hint={i18nT('apps.issueRadar.views.overviewView.by_creation_date')} className="h-80">
          <div className="flex flex-col gap-2.5">
            {ageRows.map((r) => (
              <div key={r.label}>
                <div className="flex items-center justify-between text-[11px] text-muted mb-1">
                  <span>{r.label}</span>
                  <span className="tabular-nums">{r.n} · {pct(r.n)}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-bg-hover overflow-hidden">
                  <div className="h-full rounded-full" style={{ width: `${(r.n / maxAge) * 100}%`, backgroundColor: 'color-mix(in srgb, var(--muted) 45%, transparent)' }} />
                </div>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      {/* Activity: recently updated + discussion hotspots, side by side. */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
        <Panel title={i18nT('apps.issueRadar.views.overviewView.recently_updated')}>
          {recentlyUpdated.length === 0 ? <Empty>{i18nT('apps.issueRadar.views.overviewView.no_activity')}</Empty> : (
            <div className="flex flex-col">
              {recentlyUpdated.map((i) => (
                <IssueRow
                  key={i.number}
                  iss={i}
                  onClick={() => openDetail(i.number)}
                  right={<span className="text-[11px] text-muted flex-shrink-0">{relativeDate(i.updated_at)}</span>}
                />
              ))}
            </div>
          )}
        </Panel>

        <Panel title={i18nT('apps.issueRadar.views.overviewView.discussion_hotspots')} hint={i18nT('apps.issueRadar.views.overviewView.most_comments_upvotes')}>
          {hotspots.length === 0 ? <Empty>{i18nT('apps.issueRadar.views.overviewView.no_discussion_yet')}</Empty> : (
            <div className="flex flex-col">
              {hotspots.map((i) => (
                <IssueRow
                  key={i.number}
                  iss={i}
                  onClick={() => openDetail(i.number)}
                  right={
                    <span className="flex items-center gap-2 text-[11px] text-muted flex-shrink-0">
                      <span className="inline-flex items-center gap-0.5"><MessageSquare size={11} /> {i.comments}</span>
                      {(i.thumbs_up ?? 0) > 0 && (
                        <span className="inline-flex items-center gap-0.5"><ThumbsUp size={11} /> {i.thumbs_up}</span>
                      )}
                    </span>
                  }
                />
              ))}
            </div>
          )}
        </Panel>
      </div>
    </div>
  )
}

// ── local presentational helpers (kept in-file so the view stays a single,
// independently-owned unit) ──

function Panel({ title, hint, className = '', children }: {
  title: string; hint?: string; className?: string; children: ReactNode
}) {
  return (
    <section className={`rounded-xl border border-border bg-bg-elevated shadow-sm p-4 flex flex-col ${className}`}>
      <div className="flex items-baseline justify-between gap-2 mb-3">
        <div className="text-[12px] font-semibold text-muted uppercase tracking-[.05em]">{title}</div>
        {hint && <div className="text-[11px] text-muted opacity-60 truncate">{hint}</div>}
      </div>
      {children}
    </section>
  )
}

function Empty({ children }: { children: ReactNode }) {
  return <div className="text-[13px] text-muted py-2">{children}</div>
}

/** One compact issue row for the activity list panels (Recently updated /
 * Discussion hotspots): #number · author, title, and a right-side metric. */
function IssueRow({ iss, onClick, right }: {
  iss: Issue; onClick: () => void; right?: ReactNode
}) {
  return (
    <button
      onClick={onClick}
      className="w-full text-left rounded-lg px-2 -mx-2 py-2 hover:bg-bg-hover cursor-pointer transition-colors flex items-start gap-2"
    >
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5 text-[12px] mb-0.5">
          <span className="font-bold text-accent flex-shrink-0">#{iss.number}</span>
          {iss.author && <span className="text-muted truncate">{iss.author}</span>}
        </div>
        <div className="text-[13px] leading-snug text-text line-clamp-1">{iss.title}</div>
      </div>
      {right && <div className="pt-0.5 flex-shrink-0">{right}</div>}
    </button>
  )
}

/**
 * EE: the "Needs you" and "With the crews" rows of the rail's filters, the list
 * they narrow, and the "needs you: …" chips on the list's cards. All three read
 * the one `/needs-you` answer, and a row's count is counted from the same rows
 * its list keeps, so a count always equals the rows under it. The
 * pick lives here, not in the upstream context: one choice per repository and list.
 */
import { useEffect, useSyncExternalStore } from 'react'

import { useIssueRadar } from '../context'
import { providerTerms, repoScopeKey } from '../lib/links'
import { CHIPS, needsYouChip, RAIL, staleReasonText } from './issuesCopy'
import { answerRowOf, asksAnswer, routeRowOf, rowOf, useNeedsYou, type NeedsYou, type NeedsYouRow } from './needsYouApi'

type ListName = 'issues' | 'pulls'
export type Pick = 'needs_you' | 'with_crews'

const picks = new Map<string, Pick>()
const listeners = new Set<() => void>()
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn) } }
function setPick(key: string, pick: Pick | undefined) {
  if (pick) picks.set(key, pick)
  else picks.delete(key)
  listeners.forEach((fn) => fn())
}

/** #142: the pick of a repository's list, for the address (`PlaceInAddress.tsx`): read, set, and followed. */
export const pickKey = (scope: string, list: ListName) => `${scope}|${list}`
export const pickOf = (key: string): Pick | undefined => picks.get(key)
export const putPick = (key: string, pick: Pick | undefined) => { if (picks.get(key) !== pick) setPick(key, pick) }
export const usePicks = () => useSyncExternalStore(subscribe, () => picksVersion, () => picksVersion)
let picksVersion = 0
listeners.add(() => { picksVersion += 1 })

/** What the chip of a row says, or nothing for a row that has no chip in this version. */
function markOf(row: NeedsYouRow | undefined): 'approve' | 'answer' | 'design' | 'open_final' | 'route' | undefined {
  if (!row) return undefined
  if (row.kind === 'approve') return 'approve'
  if (row.kind === 'answer' || row.kind === 'set_tier') return 'answer'
  // #347: a crew's question on a step of a route in force is a Route row of kind `question`.
  if (asksAnswer(row)) return 'answer'
  // #494: every other Route row that points at an issue or a merge request (a dropped step, a refused,
  // stalled or finished route, a held merge request, ...): the lists keep and count it as the Overview does.
  if (row.kind === 'route' && row.ref) return 'route'
  // A design that waits for its hand-over is still the person's to design.
  if (row.kind === 'design' || row.kind === 'handover') return 'design'
  // Every step is built: the person opens the last merge request.
  if (row.kind === 'final_merge') return 'open_final'
  return undefined
}

/** The numbers a pick keeps, or null while the answer that says so is not there. */
function kept(data: NeedsYou | undefined, list: ListName, pick: Pick): Set<number> | null {
  if (!data) return null
  if (pick === 'with_crews') return data.with_crews ? new Set(data.with_crews) : null
  const out = new Set<number>()
  for (const g of data.groups ?? []) {
    for (const r of g.rows ?? []) if (r.ref && (r.ref.type === 'pull') === (list === 'pulls') && markOf(r)) out.add(r.ref.number)
  }
  return out
}

/** The pick of the active repository's list, and whether that list shows open items (the picks narrow those only). */
function usePick(list: ListName) {
  const ctx = useIssueRadar()
  const key = `${ctx.active ? repoScopeKey(ctx.active) : ''}|${list}`
  const pick = useSyncExternalStore(subscribe, () => picks.get(key))
  const open = (list === 'pulls' ? ctx.prStateFilter : ctx.stateFilter) === 'open'
  const q = useNeedsYou(ctx.active)
  return { ctx, key, pick: open ? pick : undefined, stored: pick, open, data: q.data }
}

/**
 * One row of the rail's filters, with its count. Picking it shows the open list
 * narrowed to it. Not drawn while the gateway has not said what the row holds.
 */
export function NeedsYouFilterRow({ list, pick: mine, onNavigate }: { list: ListName; pick: Pick; onNavigate?: () => void }) {
  const { ctx, key, pick, data } = usePick(list)
  // The rows the narrowed list keeps, not the route's own total: that one also counts rows this
  // version draws no chip for (a merge request that is approved and cannot be merged).
  const count = kept(data, list, mine)?.size
  if (count === undefined) return null
  const active = pick === mine
  const toggle = () => {
    setPick(key, active ? undefined : mine)
    if (active) return
    if (list === 'pulls') { ctx.setPrStateFilter('open'); ctx.setSelectedPull(null); ctx.openPulls() }
    else { ctx.setStateFilter('open'); ctx.setSelectedIssue(null); ctx.openIssues() }
    onNavigate?.()
  }
  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={active}
      data-testid={`ee-filter-${list}-${mine}`}
      className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-md text-[13px] text-left cursor-pointer transition-colors ${active ? 'bg-accent-subtle text-text font-medium' : 'text-muted hover:bg-bg-hover'}`}
    >
      <span className="flex-1">{mine === 'with_crews' ? RAIL.withCrews : RAIL.needsYou}</span>
      {/* A list built from an old cache: the count is dimmed and says from when it is. */}
      <span
        className={`flex-shrink-0 text-[12px] text-muted tabular-nums ${data?.stale ? 'opacity-40' : 'opacity-80'}`}
        title={data?.stale && (data.as_of || data.stale_reason === 'default_branch_unknown') ? staleReasonText(data.stale_reason, data.as_of ? new Date(data.as_of).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '') : undefined}
      >{count}</span>
    </button>
  )
}

/**
 * A click on a Needs-you row of the Overview (#140): the list of its kind opens on the
 * items of that section, with the clicked one selected. The open state and the "Needs
 * you" pick are set (the pick only for a row the pick keeps), and every other filter of
 * that list is cleared (labels, search, the person filters), so what the last visit left
 * there cannot hide the row.
 */
export function showNeedsYouRow(ctx: ReturnType<typeof useIssueRadar>, row: { kind: NeedsYouRow['kind']; ref: { type: 'issue' | 'pull' | 'part'; number: number }; route?: NeedsYouRow['route'] }) {
  const { ref } = row
  const list: ListName = ref.type === 'pull' ? 'pulls' : 'issues'
  // The pick keeps only the rows that have a chip (`markOf`): a Fix row or an approved merge
  // request that cannot merge is not among them, so for those the list opens without a pick,
  // or it would hide the item it was opened for.
  setPick(`${ctx.active ? repoScopeKey(ctx.active) : ''}|${list}`, markOf(row as NeedsYouRow) ? 'needs_you' : undefined)
  if (list === 'pulls') {
    ctx.setPrStateFilter('open'); ctx.clearPrFilters(); ctx.setPrQuery('')
    ctx.setSelectedPull(ref.number); ctx.openPulls()
  } else {
    ctx.setStateFilter('open'); ctx.clearFilters(); ctx.setQuery('')
    ctx.setSelectedIssue(ref.number); ctx.openIssues()
  }
}

/** The list's filtered and sorted rows, both narrowed to the pick; as they are when nothing is picked. */
export function useNeedsYouLists<T extends { number: number }>(list: ListName, filtered: T[], sorted: T[]): [T[], T[]] {
  const { ctx, key, pick, stored, open, data } = usePick(list)
  const keep = pick ? kept(data, list, pick) : null
  // Leaving the open list drops the pick, so coming back shows every open item again.
  useEffect(() => { if (!open && stored) setPick(key, undefined) }, [open, stored, key])
  // A tick for a bulk action never reaches a merge request the pick hides.
  const checked: Set<number> | undefined = list === 'pulls' ? ctx.checkedPulls : undefined
  useEffect(() => {
    if (!keep || !checked?.size) return
    for (const n of checked) if (!keep.has(n)) ctx.togglePullChecked(n)
  })
  if (!keep) return [filtered, sorted]
  const narrow = (rows: T[]) => rows.filter((r) => keep.has(r.number))
  return [narrow(filtered), narrow(sorted)]
}

const CHIP = 'text-[10px] px-1.5 py-0.5 rounded-full border border-border text-muted'

/** The chips of one card: "no tier" where triage could not decide, then what the person is asked for. */
export function NeedsYouChips({ list, number }: { list: ListName; number: number }) {
  const { active } = useIssueRadar()
  const data = useNeedsYou(active).data
  // In this order, the first row that has a chip: a row without one (an approved merge request
  // that cannot merge) does not hide the Route row the pick kept the card for (#494).
  const rows = list === 'issues'
    ? [rowOf(data, 'issue', number), answerRowOf(data, number), routeRowOf(data, 'issue', number)]
    : [rowOf(data, 'pull', number), routeRowOf(data, 'pull', number)]
  const row = rows.find((r) => markOf(r)) ?? rows.find(Boolean)
  const mark = markOf(row)
  // A handed-over design that asks nothing of the person: how far its steps are, as the gateway counts them.
  const design = list === 'issues' && !mark ? data?.designs?.[String(number)] : undefined
  const moving = design?.state === 'handed_over' ? CHIPS.handedOver(design.merged, design.total) : null
  if (!mark && !moving) return null
  const terms = providerTerms(active)
  const words = { changeRequest: terms.changeRequest, changeRequestPlural: terms.changeRequestPlural }
  return (
    <div className="flex items-center gap-1.5 mt-1.5 flex-wrap">
      {row?.kind === 'set_tier' && <span className={CHIP}>{CHIPS.noTier}</span>}
      {mark ? <span className={CHIP} data-testid="ee-needs-you-chip">{mark === 'open_final' ? CHIPS.openFinal(words) : row?.kind === 'handover' ? CHIPS.handOver : needsYouChip(mark)}</span> : null}
      {moving ? <span className={CHIP} data-testid="ee-design-chip">{moving}</span> : null}
    </div>
  )
}

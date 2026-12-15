/**
 * EE (#142): the app's place in the address after `#`, and Back and Forward inside the
 * app. Mounted once inside the app's context (one line in `IssueRadarPage.tsx`).
 *
 * - The app's state (the context, and `placeStore` for what one component holds) is
 *   written into the address: a new place adds a history entry (`pushState`); a change
 *   of the query only (filters, sort, repository) replaces the entry (`replaceState`).
 *   The first write of a page load replaces, so Back from the place a person entered
 *   the app at leaves the app.
 * - At mount and on `popstate` the address is read (`hashPlace.ts`) and put into the
 *   state. Until the state shows that place (or half a second has passed) nothing is
 *   written, so the steps of putting it in add no entries of their own.
 * - A place that came from the address and names nothing (an unknown path, an issue or
 *   merge request not in the list, a crew not on the roster) shows a line that says so.
 *
 * The set-up page is the shell's, outside this context: `useSetupInAddress` there.
 */
import { useEffect, useMemo, useRef, useState } from 'react'

import { Btn } from '../../../components/ui'
import { i18nT } from '../../../i18n/t'
import { useIssueRadar } from '../context'
import { providerTerms, repoScopeKey } from '../lib/links'
import type { GeneralAnchor, SettingsTarget } from '../lib/types'
import { formatAddress, parseAddress, parsePath, placePath, type Address, type Place, type PlaceQuery } from './hashPlace'
import { setPlaceParts, usePlaceParts, type PlaceParts } from './placeStore'
import { pickKey, pickOf, putPick, usePicks } from './needsYouFilter'

const ANCHOR_SECTION: Record<GeneralAnchor, 'account' | 'repos' | 'gitlab-groups'> = {
  account: 'account', repos: 'repos', gitlabGroups: 'gitlab-groups',
}
const SECTION_ANCHOR: Record<string, GeneralAnchor> = { account: 'account', repos: 'repos', 'gitlab-groups': 'gitlabGroups' }

type Ctx = ReturnType<typeof useIssueRadar>

/** Whether the Pipeline page opens on its Lanes tab here (`views/PipelineDashboardView.tsx`: off GitHub). */
export function lanesByDefault(ctx: Ctx): boolean {
  const { active, repos } = ctx
  return (active.provider ?? repos.find((r) => r.owner === active.owner && r.repo === active.repo)?.provider ?? 'github') !== 'github'
}

/** The place the state shows now. */
export function currentPlace(ctx: Ctx, parts: PlaceParts): Place {
  if (parts.connect) return { view: 'connect' }
  switch (ctx.mainView) {
    case 'issues':
      return ctx.selectedIssue ? { view: 'issues', item: ctx.selectedIssue } : { view: 'issues' }
    case 'pulls':
      return ctx.selectedPull ? { view: 'pulls', item: ctx.selectedPull } : { view: 'pulls' }
    case 'crews':
      if (parts.crewDialog?.kind === 'new') return { view: 'crews', dialog: 'new' }
      // An edit of a crew the read roster does not have is no dialog (`Workspace.tsx` opens none).
      if (parts.crewDialog?.kind === 'edit' && (ctx.crewsLoading || ctx.crews.some((c) => c.id === (parts.crewDialog as { id: string }).id)))
        return { view: 'crews', crew: parts.crewDialog.id, dialog: 'edit' }
      return ctx.crewView.kind === 'crew' ? { view: 'crews', crew: ctx.crewView.id } : { view: 'crews' }
    case 'settings':
      return settingsPlace(ctx.settingsTarget, parts)
    default: {
      const tab = ctx.dashboardTab
      if (tab === 'overview' && parts.needsYou) return { view: 'dashboard', tab, needsYou: true }
      if (tab === 'graph' && parts.graphFocus) return { view: 'dashboard', tab, focus: parts.graphFocus }
      // None chosen yet is the forge's default, as the page shows it: Lanes off GitHub.
      if (tab === 'pipeline' && (parts.pipelineLanes ?? lanesByDefault(ctx))) return { view: 'dashboard', tab, lanes: true }
      return { view: 'dashboard', tab }
    }
  }
}

function settingsPlace(target: SettingsTarget, parts: PlaceParts): Place {
  if (target.kind === 'accounts') return { view: 'settings', section: 'accounts' }
  if (target.kind === 'repo') return parts.merger ? { view: 'settings', section: 'repo', merger: true } : { view: 'settings', section: 'repo' }
  return { view: 'settings', section: ANCHOR_SECTION[target.anchor ?? 'account'] }
}

/** The query the state shows now: the repository when there is more than one, and the shown list's filters and sort. */
export function currentQuery(ctx: Ctx, place: Place): PlaceQuery {
  const q: PlaceQuery = {}
  // A repository's settings name the repository shown, which may not be the active one.
  const shown = place.view === 'settings' && place.section === 'repo' && ctx.settingsTarget.kind === 'repo' ? ctx.settingsTarget : ctx.active
  if (shown && (ctx.repos.length > 1 || (ctx.active && repoScopeKey(shown) !== repoScopeKey(ctx.active)))) q.repo = repoScopeKey(shown)
  const scope = ctx.active ? repoScopeKey(ctx.active) : ''
  if (place.view === 'issues') {
    q.q = ctx.query
    if (ctx.stateFilter !== 'open') q.state = ctx.stateFilter
    if (ctx.sortKey !== 'number') q.sort = ctx.sortKey
    if (ctx.sortDir !== 'desc') q.dir = ctx.sortDir
    q.labels = joinList([...ctx.selectedLabels])
    q.me = joinList(ISSUE_ME.filter(([, on]) => on(ctx)).map(([name]) => name))
    q.pick = pickOf(pickKey(scope, 'issues')) ?? ''
  } else if (place.view === 'pulls') {
    q.q = ctx.prQuery
    if (ctx.prStateFilter !== 'open') q.state = ctx.prStateFilter
    if (ctx.prSortKey !== 'number') q.sort = ctx.prSortKey
    if (ctx.prSortDir !== 'desc') q.dir = ctx.prSortDir
    q.labels = joinList([...ctx.prSelectedLabels])
    q.me = joinList(PULL_ME.filter(([, on]) => on(ctx)).map(([name]) => name))
    q.pick = pickOf(pickKey(scope, 'pulls')) ?? ''
  }
  return q
}

/** A list of names in one query value: each escaped, joined by commas, in a fixed order. */
const joinList = (names: string[]) => names.map(encodeURIComponent).sort().join(',')
const splitList = (value: string | undefined) => new Set((value ?? '').split(',').filter(Boolean).map((n) => {
  try { return decodeURIComponent(n) } catch { return n }
}))

type Toggle = [name: string, on: (c: Ctx) => boolean, toggle: (c: Ctx) => void]
/** The person filters of the issue list and of the merge request list, by their name in the address. */
const ISSUE_ME: Toggle[] = [
  ['requested', (c) => c.requestedByMe, (c) => c.toggleRequestedByMe()],
  ['assigned', (c) => c.assignedToMe, (c) => c.toggleAssignedToMe()],
  ['member', (c) => c.createdByMember, (c) => c.toggleCreatedByMember()],
]
const PULL_ME: Toggle[] = [
  ['authored', (c) => c.prAuthoredByMe, (c) => c.togglePrAuthoredByMe()],
  ['assigned', (c) => c.prAssignedToMe, (c) => c.togglePrAssignedToMe()],
  ['review', (c) => c.prReviewRequestedByMe, (c) => c.togglePrReviewRequestedByMe()],
  ['draft', (c) => c.prDraftOnly, (c) => c.togglePrDraftOnly()],
  ['member', (c) => c.prCreatedByMember, (c) => c.togglePrCreatedByMember()],
]

/** Put a list's filters from the address: labels, person filters and the Needs-you pick, each only where it differs. */
function applyFilters(ctx: Ctx, list: 'issues' | 'pulls', query: PlaceQuery, scope: string, switched: boolean) {
  // A repository switch clears the filters (context.tsx `switchRepo`): from none, then.
  const want = splitList(query.labels)
  const have: Set<string> = switched ? new Set() : list === 'issues' ? ctx.selectedLabels : ctx.prSelectedLabels
  const toggleLabel = list === 'issues' ? ctx.toggleLabel : ctx.togglePrLabel
  for (const name of new Set([...want, ...have])) if (want.has(name) !== have.has(name)) toggleLabel(name)
  const me = splitList(query.me)
  for (const [name, on, toggle] of list === 'issues' ? ISSUE_ME : PULL_ME) if (me.has(name) !== (!switched && on(ctx))) toggle(ctx)
  putPick(pickKey(scope, list), query.pick === 'needs_you' || query.pick === 'with_crews' ? query.pick : undefined)
}

/** Put *address* into the state. */
export function applyAddress(ctx: Ctx, { place, query }: Address): void {
  // The repository the address names, once: the switch and a repository's settings page both take it.
  // A repository's settings page opens on its repository without switching the active one,
  // as the rail's settings rows do; every other place is in the active repository.
  let repo = ctx.active
  let switched = false
  if (query.repo && ctx.active && query.repo !== repoScopeKey(ctx.active)) {
    const r = ctx.repos.find((x) => repoScopeKey(x) === query.repo)
    if (r) {
      repo = { owner: r.owner, repo: r.repo, ...(r.provider ? { provider: r.provider } : {}), ...(r.host ? { host: r.host } : {}) }
      if (!(place.view === 'settings' && place.section === 'repo')) { ctx.switchRepo(repo); switched = true }
    }
  }
  const parts: Partial<PlaceParts> = {
    connect: place.view === 'connect',
    needsYou: place.view === 'dashboard' && !!place.needsYou,
    merger: place.view === 'settings' && !!place.merger,
    crewDialog: place.view === 'crews' && place.dialog === 'new' ? { kind: 'new' }
      : place.view === 'crews' && place.dialog === 'edit' && place.crew ? { kind: 'edit', id: place.crew } : null,
  }
  if (place.view === 'dashboard') {
    if (place.tab === 'graph') parts.graphFocus = place.focus ?? null
    if (place.tab === 'pipeline') parts.pipelineLanes = !!place.lanes
  }
  setPlaceParts(parts)
  switch (place.view) {
    case 'connect':
      return
    case 'dashboard':
      ctx.openDashboard(place.tab)
      return
    case 'issues':
      ctx.openIssues()
      ctx.setSelectedIssue(place.item ?? null)
      if (query.q !== undefined || ctx.query) ctx.setQuery(query.q ?? '')
      ctx.setStateFilter(query.state === 'closed' ? 'closed' : 'open')
      applyFilters(ctx, 'issues', query, repo ? repoScopeKey(repo) : '', switched)
      return
    case 'pulls':
      ctx.openPulls()
      ctx.setSelectedPull(place.item ?? null)
      if (query.q !== undefined || ctx.prQuery) ctx.setPrQuery(query.q ?? '')
      ctx.setPrStateFilter(query.state === 'closed' || query.state === 'merged' ? query.state : 'open')
      applyFilters(ctx, 'pulls', query, repo ? repoScopeKey(repo) : '', switched)
      return
    case 'crews': {
      // The roster's rule (context.tsx): with the roster read, a crew it does not have opens its
      // first crew instead (the line says so), as does no crew at all.
      // After a switch the roster at hand is the previous repository's: the new one's roster decides
      // (its own effect, once it is read), so the crew is passed through as named.
      const unread = switched || ctx.crewsLoading
      const known = !place.crew || unread || ctx.crews.some((c) => c.id === place.crew)
      const id = place.crew && known ? place.crew : unread ? place.crew : ctx.crews[0]?.id
      ctx.openCrews(id ? { kind: 'crew', id } : { kind: 'none' })
      return
    }
    case 'settings':
      if (place.section === 'accounts') ctx.openSettings({ kind: 'accounts' })
      else if (place.section === 'repo' && repo) ctx.openSettings({ kind: 'repo', ...repo })
      else ctx.openSettings({ kind: 'general', anchor: SECTION_ANCHOR[place.section] ?? 'account' })
      return
    case 'setup':
      return  // the shell's page: `useSetupInAddress`
  }
}

const SETTLE_MS = 500

export default function PlaceInAddress() {
  const ctx = useIssueRadar()
  const parts = usePlaceParts()
  usePicks()  // the Needs-you pick of a list is in its address
  const place = currentPlace(ctx, parts)
  const address = formatAddress({ place, query: currentQuery(ctx, place) })
  /** The address being put into the state, and until when to wait for it. */
  const applying = useRef<{ hash: string; until: number } | null>(null)
  const wrote = useRef(false)
  const ctxRef = useRef(ctx)
  ctxRef.current = ctx
  /** The path that came from the address, for the not-found line. */
  const [fromAddress, setFromAddress] = useState<From | null>(null)

  useEffect(() => {
    const take = () => {
      const parsed = parseAddress(window.location.hash)
      // The set-up page is the shell's: it takes that address, and this one is unmounted meanwhile.
      if (!window.location.hash || window.location.hash === '#' || parsed.place.view === 'setup') return false
      // A repository the address names that is not connected here: its item would be another one with the same
      // number in the active repository, so only the view opens, with the line.
      const c = ctxRef.current
      const lost = !!parsed.query.repo && !!c.active && parsed.query.repo !== repoScopeKey(c.active)
        && !c.repos.some((r) => repoScopeKey(r) === parsed.query.repo)
      const repoOfAddress = parsed.query.repo ?? null
      if (lost) {
        parsed.place = withoutItem(parsed.place)
        delete parsed.query.repo
      }
      const mark = { hash: formatAddress(parsed), until: Date.now() + SETTLE_MS }
      applying.current = mark
      setFromAddress({ path: placePath(parsed.place), unknown: parsed.unknown, repo: lost ? repoOfAddress : null,
        closed: parsed.place.view === 'issues' && !!parsed.place.item && !parsed.query.state })
      applyAddress(ctxRef.current, parsed)
      // Settled or not, the marker ends: the entry then holds what the state shows (a replace), and the
      // next change of place adds an entry again, also when putting the address in changed nothing.
      window.setTimeout(() => { if (applying.current === mark) { applying.current = null; writeRef.current(true) } }, SETTLE_MS)
      return true
    }
    take()
    const onPop = () => { take() }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  useEffect(() => {
    const busy = applying.current
    if (busy) {
      if (address !== busy.hash) return  // still being put in: the marker's own timer writes if it never gets there
      applying.current = null
      write(true)
      return
    }
    write(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `write` reads the latest address through its closure.
  }, [address])

  const writeRef = useRef<(replace: boolean) => void>(() => undefined)
  writeRef.current = (replace: boolean) => write(replace)
  function write(replace: boolean) {
    if (window.location.hash === address) { wrote.current = true; return }
    const url = `${window.location.pathname}${window.location.search}${address}`
    const before = parseAddress(window.location.hash)
    if (!wrote.current || replace || placePath(before.place) === placePath(place)) window.history.replaceState(window.history.state, '', url)
    else window.history.pushState(window.history.state, '', url)
    wrote.current = true
  }

  // The line is about the place the address named: once the person is in another view, it is over.
  useEffect(() => {
    if (fromAddress && parsePath(fromAddress.path).place.view !== place.view) setFromAddress(null)
  }, [fromAddress, place.view])

  // #751: an address of an issue the open list does not hold (and that named no state) switches to the
  // closed list, which holds a closed or merged issue; the issue stays open in the detail. Once only:
  // when the closed list does not hold it either, the line says so.
  useEffect(() => {
    if (!fromAddress?.closed || fromAddress.path !== placePath(place) || !issueMissing(ctx, place)) return
    setFromAddress({ ...fromAddress, closed: false })
    if (ctx.stateFilter === 'open') ctx.setStateFilter('closed')
  }, [fromAddress, place, ctx])

  // An edit of a crew the read roster does not have is over: nothing is open, so nothing stays in the store.
  useEffect(() => {
    const d = parts.crewDialog
    if (d?.kind === 'edit' && !ctx.crewsLoading && !ctx.crews.some((c) => c.id === d.id)) setPlaceParts({ crewDialog: null })
  }, [parts.crewDialog, ctx.crewsLoading, ctx.crews])

  // The Needs-you list was asked for on the Overview only: elsewhere the ask is over.
  useEffect(() => {
    if (parts.needsYou && !(place.view === 'dashboard' && place.tab === 'overview')) setPlaceParts({ needsYou: false })
  }, [parts.needsYou, place])

  const missing = useMemo(() => notFound(ctx, place, fromAddress), [ctx, place, fromAddress])
  if (!missing) return null
  return (
    <div role="status" data-testid="ee-place-not-found"
      className="absolute left-1/2 top-2 z-20 -translate-x-1/2 flex items-center gap-3 rounded-lg border border-border bg-bg-elevated px-3 py-2 text-[13px] text-text shadow-sm">
      <span>{missing}</span>
      <Btn onClick={() => setFromAddress(null)} data-testid="ee-place-not-found-close">{i18nT('apps.issueRadarEe.place.close')}</Btn>
    </div>
  )
}

/** What came from the address, for the line: its path, what was not understood, a repository not connected here.
 * `closed`: #751, the address names an issue and no state, so the closed list is tried before the line says
 * the issue is not there (a merged issue's address, `#/issues/5`, opens in the open list). */
interface From { path: string; unknown: string | null; repo: string | null; closed?: boolean }

/** #751: the address's issue, while the list shown is read and does not hold it. */
function issueMissing(ctx: Ctx, place: Place): boolean {
  // A list that is only its newest page (`issuesPartial`, the cold first paint) or the previous
  // list's rows (`issuesStale`) cannot say an issue is not in it.
  return place.view === 'issues' && !!place.item && !ctx.issuesLoading && !ctx.issuesPartial && !ctx.issuesStale
    && !ctx.issues.some((i) => i.number === place.item)
}

/** The place an address opens when its repository is not connected here: the view, without its item. */
function withoutItem(place: Place): Place {
  switch (place.view) {
    case 'issues': return { view: 'issues' }
    case 'pulls': return { view: 'pulls' }
    case 'crews': return { view: 'crews' }
    case 'settings': return place.section === 'repo' ? { view: 'settings', section: 'repos' } : place
    case 'dashboard': return { view: 'dashboard', tab: place.tab }
    default: return place
  }
}

/** The line for a place from the address that names nothing, or null. */
function notFound(ctx: Ctx, place: Place, from: From | null): string | null {
  if (!from) return null
  if (from.repo) return i18nT('apps.issueRadarEe.place.no_repo', { repo: from.repo })
  if (from.unknown) return placePath(place) === from.path ? i18nT('apps.issueRadarEe.place.unknown', { address: `#${from.unknown}` }) : null
  if (from.path !== placePath(place)) {
    const named = parsePath(from.path).place
    // A crew the address named that is not on the roster: the roster opens its first crew, or none, instead.
    if (named.view === 'crews' && named.crew && place.view === 'crews' && place.crew !== named.crew && !ctx.crewsLoading
        && !ctx.crews.some((c) => c.id === named.crew)) return i18nT('apps.issueRadarEe.place.no_crew', { id: named.crew })
    return null
  }
  if (place.view === 'issues' && place.item && issueMissing(ctx, place)) {
    // #751: the closed list is tried first (the effect in PlaceInAddress switches to it).
    if (from.closed && ctx.stateFilter === 'open') return null
    return i18nT('apps.issueRadarEe.place.no_issue', { number: place.item })
  }
  if (place.view === 'pulls' && place.item && !ctx.pullsLoading && !ctx.pulls.some((p) => p.number === place.item))
    return i18nT('apps.issueRadarEe.place.no_pull', { item: providerTerms(ctx.active).changeRequest, number: place.item })
  if (place.view === 'crews' && place.crew && !ctx.crewsLoading && !ctx.crews.some((c) => c.id === place.crew))
    return i18nT('apps.issueRadarEe.place.no_crew', { id: place.crew })
  return null
}

/** The shell's set-up page (outside the app's context) in the address: `#/setup`. */
export function useSetupInAddress(setup: boolean, open: () => void, close: () => void): void {
  const first = useRef(true)
  useEffect(() => {
    if (first.current) {
      first.current = false
      if (parseAddress(window.location.hash).place.view === 'setup') { if (!setup) open(); return }
    }
    const isSetup = parseAddress(window.location.hash).place.view === 'setup'
    if (setup && !isSetup) window.history.pushState(window.history.state, '', `${window.location.pathname}${window.location.search}#/setup`)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- open/close are the shell's setters.
  }, [setup])
  useEffect(() => {
    const onPop = () => {
      const isSetup = parseAddress(window.location.hash).place.view === 'setup'
      if (isSetup && !setup) open()
      else if (!isSetup && setup) close()
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [setup, open, close])
}

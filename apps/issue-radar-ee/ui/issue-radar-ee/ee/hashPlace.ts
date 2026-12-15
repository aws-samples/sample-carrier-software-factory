/**
 * EE (#142): where a person is in the app, as the part of the address after `#`.
 *
 * The host mounts an app at exactly `/apps/:name`, so a longer path never reaches the
 * app; the part after `#` never reaches the host's router, and the browser keeps
 * history for it by itself. This file is the pure half: a place to a string and back.
 * `PlaceInAddress.tsx` ties it to the app's state and to the browser's history.
 *
 *   #/overview                       #/issues            #/crews
 *   #/overview/needs-you             #/issues/141        #/crews/<id>
 *   #/graph   #/graph/focus/<n>                          #/crews/new   #/crews/<id>/edit
 *   #/tagging #/ci-runs #/reviews    #/pulls             #/settings    #/settings/repos
 *   #/activity (#710)
 *   #/pipeline  #/pipeline/lanes     #/pulls/12          #/settings/gitlab-groups
 *   #/setup   #/connect                                  #/settings/repo  #/settings/accounts
 *                                                         #/settings/repo/merger (the preview of the factory's merger plan)
 *
 * After the path, a query: `repo=<provider>:<host>:<owner>/<repo>` (the repository
 * the place is in; without it, the active one) and the filters and sort of the list
 * the place shows (`q`, `state`, `sort`, `dir`). The query changes the address without
 * a new history entry; the path adds one.
 */

export const DASHBOARDS = ['overview', 'graph', 'tagging', 'pipeline', 'ci-runs', 'reviews', 'activity'] as const
export type Dashboard = (typeof DASHBOARDS)[number]
export const SETTINGS_SECTIONS = ['account', 'repos', 'gitlab-groups', 'repo', 'accounts'] as const
export type SettingsSection = (typeof SETTINGS_SECTIONS)[number]

export type Place =
  | { view: 'dashboard'; tab: Dashboard; needsYou?: boolean; focus?: number; lanes?: boolean }
  | { view: 'issues'; item?: number }
  | { view: 'pulls'; item?: number }
  | { view: 'crews'; crew?: string; dialog?: 'new' | 'edit' }
  | { view: 'settings'; section: SettingsSection; merger?: boolean }
  | { view: 'setup' }
  | { view: 'connect' }

/** The query after the path: the repository and the list's filters and sort. */
export type PlaceQuery = Record<string, string>

export interface Address { place: Place; query: PlaceQuery }

/** What parse could not read: the address named a place that does not exist. */
export interface Parsed extends Address { unknown: string | null }

export const HOME: Place = { view: 'dashboard', tab: 'overview' }

const num = (s: string | undefined): number | null => (s && /^[1-9]\d{0,9}$/.test(s) ? Number(s) : null)

/** The path of *place*, without `#` or query. */
export function placePath(place: Place): string {
  switch (place.view) {
    case 'dashboard':
      if (place.tab === 'overview' && place.needsYou) return '/overview/needs-you'
      if (place.tab === 'graph' && place.focus) return `/graph/focus/${place.focus}`
      if (place.tab === 'pipeline' && place.lanes) return '/pipeline/lanes'
      return `/${place.tab}`
    case 'issues':
      return place.item ? `/issues/${place.item}` : '/issues'
    case 'pulls':
      return place.item ? `/pulls/${place.item}` : '/pulls'
    case 'crews':
      if (place.dialog === 'new') return '/crews/new'
      if (!place.crew) return '/crews'
      return `/crews/${encodeURIComponent(place.crew)}${place.dialog === 'edit' ? '/edit' : ''}`
    case 'settings':
      if (place.section === 'repo' && place.merger) return '/settings/repo/merger'
      return place.section === 'account' ? '/settings' : `/settings/${place.section}`
    case 'setup':
      return '/setup'
    case 'connect':
      return '/connect'
  }
}

/** `#<path>[?<query>]`; the query's keys in a fixed order, empty values left out. */
export function formatAddress({ place, query }: Address): string {
  const q = new URLSearchParams()
  for (const key of Object.keys(query).sort()) if (query[key]) q.set(key, query[key])
  const s = q.toString()
  return `#${placePath(place)}${s ? `?${s}` : ''}`
}

/** The place of a path; the nearest place and what was not understood when it names nothing. */
export function parsePath(path: string): { place: Place; unknown: string | null } {
  const parts = path.split('/').filter(Boolean).map((p) => {
    try { return decodeURIComponent(p) } catch { return p }
  })
  const [head, a, b, c] = parts
  const nope = (place: Place) => ({ place, unknown: path })
  const ok = (place: Place) => ({ place, unknown: null })
  if (!head) return ok(HOME)
  if ((DASHBOARDS as readonly string[]).includes(head)) {
    const tab = head as Dashboard
    if (!a) return ok({ view: 'dashboard', tab })
    if (tab === 'overview' && a === 'needs-you' && !b) return ok({ view: 'dashboard', tab, needsYou: true })
    if (tab === 'graph' && a === 'focus' && num(b) && !c) return ok({ view: 'dashboard', tab, focus: num(b)! })
    if (tab === 'pipeline' && a === 'lanes' && !b) return ok({ view: 'dashboard', tab, lanes: true })
    return nope({ view: 'dashboard', tab })
  }
  if (head === 'issues') {
    if (!a) return ok({ view: 'issues' })
    const n = num(a)
    if (!n) return nope({ view: 'issues' })
    if (!b) return ok({ view: 'issues', item: n })
    return nope({ view: 'issues', item: n })
  }
  if (head === 'pulls') {
    if (!a) return ok({ view: 'pulls' })
    const n = num(a)
    if (!n || b) return nope(n ? { view: 'pulls', item: n } : { view: 'pulls' })
    return ok({ view: 'pulls', item: n })
  }
  if (head === 'crews') {
    if (!a) return ok({ view: 'crews' })
    if (a === 'new' && !b) return ok({ view: 'crews', dialog: 'new' })
    if (!b) return ok({ view: 'crews', crew: a })
    if (b === 'edit' && !c) return ok({ view: 'crews', crew: a, dialog: 'edit' })
    return nope({ view: 'crews', crew: a })
  }
  if (head === 'settings') {
    if (!a) return ok({ view: 'settings', section: 'account' })
    if ((SETTINGS_SECTIONS as readonly string[]).includes(a) && a !== 'account' && !b)
      return ok({ view: 'settings', section: a as SettingsSection })
    if (a === 'repo' && b === 'merger' && !c) return ok({ view: 'settings', section: 'repo', merger: true })
    return nope({ view: 'settings', section: 'account' })
  }
  if (head === 'setup' && !a) return ok({ view: 'setup' })
  if (head === 'connect' && !a) return ok({ view: 'connect' })
  return nope(HOME)
}

/** The address of a `location.hash` (with or without its `#`). */
export function parseAddress(hash: string): Parsed {
  const raw = hash.startsWith('#') ? hash.slice(1) : hash
  const at = raw.indexOf('?')
  const path = at < 0 ? raw : raw.slice(0, at)
  const query: PlaceQuery = {}
  if (at >= 0) new URLSearchParams(raw.slice(at + 1)).forEach((v, k) => { query[k] = v })
  return { ...parsePath(path), query }
}

/** Every kind of place, one example each: the table `ui.md` lists and the test walks. */
export const EVERY_PLACE: Place[] = [
  { view: 'dashboard', tab: 'overview' },
  { view: 'dashboard', tab: 'overview', needsYou: true },
  { view: 'dashboard', tab: 'graph' },
  { view: 'dashboard', tab: 'graph', focus: 141 },
  { view: 'dashboard', tab: 'tagging' },
  { view: 'dashboard', tab: 'pipeline' },
  { view: 'dashboard', tab: 'pipeline', lanes: true },
  { view: 'dashboard', tab: 'ci-runs' },
  { view: 'dashboard', tab: 'reviews' },
  { view: 'dashboard', tab: 'activity' },
  { view: 'issues' },
  { view: 'issues', item: 141 },
  { view: 'pulls' },
  { view: 'pulls', item: 12 },
  { view: 'crews' },
  { view: 'crews', crew: 'c_ab12cd34' },
  { view: 'crews', dialog: 'new' },
  { view: 'crews', crew: 'c_ab12cd34', dialog: 'edit' },
  ...SETTINGS_SECTIONS.map((section) => ({ view: 'settings', section }) as Place),
  { view: 'settings', section: 'repo', merger: true },
  { view: 'setup' },
  { view: 'connect' },
]

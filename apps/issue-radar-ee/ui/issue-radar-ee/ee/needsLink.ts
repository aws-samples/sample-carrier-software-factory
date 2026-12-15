/**
 * EE: the address of a bell note that names a needs-you row (#100, backend/needs_you_notify.py):
 *
 *   /apps/issue-radar-ee?owner=<o>&repo=<r>&provider=<p>&host=<h>&needs=pull-61
 *
 * The app's own page (backend/app_page.py, #192): the built-in radar's `/issue-radar` reads none of it.
 *
 * Read once, then taken out of the address, so a reload does not jump again. The page
 * (`IssueRadarPage`) opens the Overview of that repository when it is connected, and the
 * list (`NeedsYouPanel`) brings the row into view once it has it.
 *
 * A route row (#347) also carries `&route=<kind>:<parent or 0>:<step or 0>` (`route=question:300:304`,
 * `route=not_kept:0:0`): several route rows can name one issue, so the row is found by that key.
 * `needs` may still be there; the key wins, and a note for a row with no issue has only the key.
 *
 * `ee-owner` (#173) prints the same address with `request=<id>` instead of `needs`: the
 * Overview opens, and `OwnerRequests` brings that request's card into view.
 */
import type { ActiveRepo } from '../lib/types'

const ROW = /^(pull|issue)-\d{1,9}$/
/** #173: `ee-owner` prints `...&request=<id>`, the card of what an agent asked to do as her. */
const REQUEST = /^[0-9a-f]{12}$/
/** #347: `<route kind>:<parent or 0>:<step or 0>`, the `data-route-key` of a route row. */
const ROUTE = /^[a-z_]{1,32}:\d{1,9}:\d{1,9}$/
let read = false
let repo: ActiveRepo | null = null
let row: string | null = null
let request: string | null = null
let route: string | null = null

function take() {
  if (read) return
  read = true
  const params = new URLSearchParams(window.location.search)
  const needs = params.get('needs') ?? ''
  const asked = params.get('request') ?? ''
  const keyed = params.get('route') ?? ''
  if (ROUTE.test(keyed)) route = keyed
  if (ROW.test(needs)) row = needs
  else if (!route && REQUEST.test(asked)) request = asked
  else if (!route) return
  const owner = params.get('owner'), name = params.get('repo')
  if (owner && name) {
    const provider = params.get('provider'), host = params.get('host')
    repo = { owner, repo: name, ...(provider ? { provider: provider as ActiveRepo['provider'] } : {}), ...(host ? { host } : {}) }
  }
  const url = new URL(window.location.href)
  for (const k of ['owner', 'repo', 'provider', 'host', 'needs', 'route', 'request']) url.searchParams.delete(k)
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
}

/** The repository the note names, once; null when the address names none. */
export function takeNeedsRepo(): ActiveRepo | null {
  take()
  const r = repo
  repo = null
  return r
}

/** The row the note names (`pull-61`, `issue-145`), once. */
export function takeNeedsRow(): string | null {
  take()
  const r = row
  row = null
  return r
}

/** The route row the note names (`question:300:304`), once. */
export function takeNeedsRoute(): string | null {
  take()
  const r = route
  route = null
  return r
}

/** The owner request the link names (`ee-owner`'s line, #173), once. */
export function takeOwnerRequest(): string | null {
  take()
  const r = request
  request = null
  return r
}

/** For tests: forget what was read. */
export function resetNeedsLink() { read = false; repo = null; row = null; request = null; route = null }

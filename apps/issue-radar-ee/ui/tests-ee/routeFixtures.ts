/**
 * Fixtures of a route in force (#347, routes design section 7), written by hand to
 * `contract.md` of the build: the `routes` of `GET /deps`, `route_state` and `route_parent` on
 * its nodes, and the route group of `GET /needs-you`. They carry the design's example:
 *
 *   parent #300 "CSV export"
 *   #301 the export format (crew)      #302 Masha reads the format (person, after #301)
 *   #303 the writer, #304 the download button (crew, both after #302)
 *   #305 Masha creates a bucket and credentials (person, waits for nothing)
 *   #306 the end-to-end test (crew, after #303, #304 and #305)
 *
 * Used by `Routes.test.tsx` and by the screenshot harness (`ui/shots`). No answer here was
 * recorded from a gateway: `needsYouRouteFixtures.ts` is the one written from the backend's tests.
 */
import type { DepNode, DepRoute, DepsResponse, Issue, RouteState } from '../apps/issue-radar-ee/api'

// The repository of the other hand-written fixtures (`needsYouFixtures.ts`); not imported, because
// the staging renames each fixture file and a path between two of them would not follow.
const HOST = 'gitlab.example.com'
export const REPO = { owner: 'northwind', repo: 'storefront', provider: 'gitlab' as const, host: HOST }
export const PARENT = 300
export const TITLES: Record<number, string> = {
  300: 'CSV export',
  301: 'The export format',
  302: 'Masha reads the format',
  303: 'The CSV writer',
  304: 'The download button',
  305: 'Masha creates a bucket and credentials',
  306: 'The end-to-end test',
  307: 'A progress bar for the export',
}

/** The route as the gateway sends it: `[earlier, later]` pairs. */
export const ROUTE: DepRoute = {
  parent: PARENT,
  steps: [301, 302, 303, 304, 305, 306],
  edges: [[301, 302], [302, 303], [302, 304], [303, 306], [304, 306], [305, 306]],
  held: null,
}

type States = Partial<Record<number, RouteState>>

/** A `/deps` answer for the example, with each step in the state given. `dropped` is a step taken out of the route. */
export function depsWith(states: States, extra: Partial<DepsResponse> = {}): DepsResponse {
  const nodes: Record<string, DepNode> = {
    [PARENT]: { kind: 'issue', state: 'open', title: TITLES[PARENT] },
  }
  for (const [n, s] of Object.entries(states)) {
    nodes[n] = {
      kind: 'issue', state: s === 'done' ? 'closed' : 'open', title: TITLES[Number(n)],
      route_state: s, route_parent: PARENT,
    }
  }
  return {
    schema: 1,
    edges: ROUTE.edges.map(([blocker, blocked]) => ({ blocker, blocked, source: 'route' as const })),
    nodes,
    routes: [ROUTE],
    ...extra,
  }
}

/** Day one: #301 is free for a crew, #305 for Masha; the rest wait. */
export const DAY_ONE = depsWith({ 301: 'free', 302: 'waits', 303: 'waits', 304: 'waits', 305: 'needs_you', 306: 'waits' })

/** Later: the format is merged and read; the writer has a merge request, the button is taken by a crew. #307 was dropped. */
export const MID_RUN = depsWith(
  { 301: 'done', 302: 'done', 303: 'pr_open', 304: 'taken', 305: 'needs_you', 306: 'waits', 307: 'dropped' },
)

/**
 * Every state on one page, for the screenshot. A person's step is always `needs_you` while it is
 * open, so #305 shown as `free` is made up here, to get all seven states in one picture.
 */
export const ALL_STATES = depsWith(
  { 301: 'done', 302: 'needs_you', 303: 'pr_open', 304: 'taken', 305: 'free', 306: 'waits', 307: 'dropped' },
)

/** Where the first-day page of the parent is read: the list rows the app has loaded (open issues only). */
export const issuesFor = (deps: DepsResponse): Issue[] =>
  Object.entries(deps.nodes)
    .filter(([, n]) => n.state === 'open')
    .map(([n, node]) => ({ number: Number(n), title: node.title, state: 'open' }) as unknown as Issue)

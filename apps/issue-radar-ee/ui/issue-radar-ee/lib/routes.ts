// EE (#347, routes design sections 4 and 7): the pure half of the route drawing.
//
// The Graph view and an issue's dependency section both draw a route in force: its steps in the
// order the person set, each with its state. Everything here is free of React and the DOM, like
// `lib/deps.ts`, so the order of the columns and the reading of the payload are unit-tested.

import type { DepRoute, DepsResponse, RouteState } from '../api'

/** The seven states of a step, in the order the page lists them. */
export const ROUTE_STATES: readonly RouteState[] = ['waits', 'free', 'taken', 'pr_open', 'needs_you', 'dropped', 'done']

/** The theme variable a state is painted with (never a fixed colour; light and dark come from the theme). */
export const ROUTE_TONE: Record<RouteState, string> = {
  waits: '--muted',
  free: '--accent',
  taken: '--accent',
  pr_open: '--accent',
  needs_you: '--warn',
  dropped: '--danger',
  done: '--ok',
}

/** A value of `route_state` this build knows; anything else (a newer gateway) is not drawn as a state. */
export const isRouteState = (v: unknown): v is RouteState => ROUTE_STATES.includes(v as RouteState)

/** The route a number belongs to: its own (a parent), or the one its node names (a step, or a dropped step). */
export function routeOf(deps: DepsResponse | null, number: number): DepRoute | null {
  const routes = deps?.routes
  if (!routes || routes.length === 0) return null
  const own = routes.find((r) => r.parent === number)
  if (own) return own
  const parent = deps?.nodes[String(number)]?.route_parent
  const named = parent === undefined ? undefined : routes.find((r) => r.parent === parent)
  return named ?? routes.find((r) => r.steps.includes(number)) ?? null
}

/**
 * The route to draw on the page of `number`, or null when the number is no part of one. A step
 * dropped from its route (`route: dropped`) is no step of it any more, but it still has its node
 * with `route_parent`, so the picture shows it beside the steps, with its state: the page of
 * that issue shows it under its parent even when no route is in force.
 */
export function routeToDraw(deps: DepsResponse | null, number: number): DepRoute | null {
  if (!deps) return null
  const named = (parent: number) => Object.entries(deps.nodes)
    .filter(([key, node]) => node.route_parent === parent && node.route_state !== undefined && Number(key) !== parent)
    .map(([key]) => Number(key))
  const parent = routeOf(deps, number)?.parent
    ?? deps.nodes[String(number)]?.route_parent
    ?? (named(number).length > 0 ? number : undefined)
  if (parent === undefined) return null
  const route = deps.routes?.find((r) => r.parent === parent) ?? { parent, steps: [], edges: [], held: null }
  const left = named(parent).filter((n) => !route.steps.includes(n)).sort((a, b) => a - b)
  return left.length > 0 ? { ...route, steps: [...route.steps, ...left] } : route
}

/** The state a step shows, from its node; undefined when the gateway sent none. */
export function stepState(deps: DepsResponse, step: number): RouteState | undefined {
  const s = deps.nodes[String(step)]?.route_state
  return isRouteState(s) ? s : undefined
}

export const STEP = { W: 206, H: 46, ROWGAP: 8, INDENT: 18, LANE: 6, PAD: 6 } as const

export interface StepBox { step: number; col: number; row: number; x: number; y: number }
export interface RouteEdgeLine { from: number; to: number; d: string }
export interface RouteLayout { boxes: StepBox[]; lines: RouteEdgeLine[]; width: number; height: number }

/**
 * One step per row, in the order of the route (by the longest chain of steps before it, then by
 * number), each indented by that chain's length. A pane beside an issue is narrow, so the picture
 * grows downwards, never across. Each arrow leaves the left edge of the earlier step, runs down its
 * own lane in the gutter and enters the left edge of the later step, so no two arrows share a
 * segment and none crosses a box. An arrow that names a number outside the route's steps is kept:
 * the step is drawn too, so no arrow of a route in force is dropped from the picture.
 */
export function layoutRoute(route: DepRoute): RouteLayout {
  const ids = [...new Set([...route.steps, ...route.edges.flat()])].sort((a, b) => a - b)
  const before = new Map<number, number[]>(ids.map((n) => [n, []]))
  for (const [a, b] of route.edges) before.get(b)?.push(a)
  const depth = new Map<number, number>()
  const colOf = (n: number, seen: Set<number>): number => {
    const memo = depth.get(n)
    if (memo !== undefined) return memo
    if (seen.has(n)) return 0 // a cycle never reaches here from an accepted route; never hang on one
    seen.add(n)
    const d = Math.max(-1, ...(before.get(n) ?? []).map((m) => colOf(m, seen))) + 1
    seen.delete(n)
    depth.set(n, d)
    return d
  }
  // A step no arrow names (one dropped from the route, or a step the order does not touch) stands after the ordered ones.
  const named = new Set(route.edges.flat())
  const apart = new Set(named.size > 0 ? ids.filter((n) => !named.has(n)) : [])
  const ordered = ids.map((n) => ({ n, col: colOf(n, new Set()) }))
    .sort((a, b) => Number(apart.has(a.n)) - Number(apart.has(b.n)) || a.col - b.col || a.n - b.n)
  const gutter = STEP.PAD + route.edges.length * STEP.LANE + 6
  const boxes: StepBox[] = ordered.map(({ n, col }, row) => ({
    step: n, col, row,
    x: gutter + col * STEP.INDENT,
    y: STEP.PAD + row * (STEP.H + STEP.ROWGAP),
  }))
  const at = new Map(boxes.map((b) => [b.step, b]))
  const lines = route.edges.flatMap(([a, b], i) => {
    const from = at.get(a)
    const to = at.get(b)
    if (!from || !to) return []
    const lane = STEP.PAD + (i + 0.5) * STEP.LANE
    const sy = from.y + STEP.H / 2, ty = to.y + STEP.H / 2
    return [{ from: a, to: b, d: `M ${from.x} ${sy} H ${lane} V ${ty} H ${to.x}` }]
  })
  const deepest = Math.max(0, ...boxes.map((b) => b.col))
  const width = gutter + deepest * STEP.INDENT + STEP.W + STEP.PAD
  const height = STEP.PAD * 2 + Math.max(1, boxes.length) * (STEP.H + STEP.ROWGAP) - STEP.ROWGAP
  return { boxes, lines, width, height }
}

/** The steps before `step` in the route, by number: what the step waits for, in words. */
export const stepsBefore = (route: DepRoute, step: number): number[] =>
  route.edges.filter(([, b]) => b === step).map(([a]) => a).sort((a, b) => a - b)

/** Whether the page must say that "taken" is known to one gateway only: a taken step is shown, or a free one could be. */
export const needsTakenNote = (states: Array<RouteState | undefined>): boolean =>
  states.some((s) => s === 'taken' || s === 'free')

// EE (#347, routes design section 7): a route in force, drawn on the page of its parent and on the
// page of each of its steps. Each step is a box with its state in words and a mark; the order is
// drawn as solid arrows, never hidden: a step that is done keeps its arrows too.
//
// Colours come from the theme's variables (`lib/routes.ts` ROUTE_TONE), so light and dark both read.
import { useId } from 'react'
import { Ban, Circle, CircleCheck, CircleDot, GitPullRequest, Hand, Lock, type LucideIcon } from 'lucide-react'
import type { DepRoute, DepsResponse, RouteState } from '../api'
import { i18nT } from '../../../i18n/t'
import { routeStateWord } from '../lib/routeWords'
import { layoutRoute, needsTakenNote, ROUTE_TONE, STEP, stepState, stepsBefore } from '../lib/routes'

/** The mark of a state: a different shape for each, so the word is never the only sign. */
const MARKS: Record<RouteState, LucideIcon> = {
  waits: Lock, free: Circle, taken: CircleDot, pr_open: GitPullRequest, needs_you: Hand, dropped: Ban, done: CircleCheck,
}

export interface RouteBlockProps {
  route: DepRoute
  deps: DepsResponse
  /** The number of the page this is drawn on, marked in the picture. */
  current: number
  titleOf: (n: number) => string
  changeRequest: string
  onOpen: (n: number) => void
}

export default function RouteBlock({ route, deps, current, titleOf, changeRequest, onOpen }: RouteBlockProps) {
  const arrow = useId()
  const layout = layoutRoute(route)
  const states = layout.boxes.map((b) => stepState(deps, b.step))
  return (
    <div data-testid="route-block" data-route-parent={route.parent} className="mb-2.5">
      <div className="text-[10.5px] text-muted opacity-80 mb-1.5 flex items-center gap-1.5 flex-wrap">
        <span>{i18nT('apps.issueRadarEe.routes.title', { parent: route.parent })}</span>
        {titleOf(route.parent) && (
          <button
            type="button"
            onClick={() => onOpen(route.parent)}
            data-testid="route-parent"
            className="text-accent underline cursor-pointer bg-transparent border-none p-0 text-[10.5px] text-left"
          >
            {titleOf(route.parent)}
          </button>
        )}
      </div>
      {route.held && (
        <div data-testid="route-held" className="text-[11.5px] text-warn mb-1.5">
          {i18nT('apps.issueRadarEe.routes.route_held', { reason: route.held })}
        </div>
      )}
      <div className="overflow-x-auto pb-1">
        <div
          role="group"
          aria-label={i18nT('apps.issueRadarEe.routes.picture_aria', { parent: route.parent, count: route.steps.length })}
          className="relative"
          style={{ width: layout.width, height: layout.height }}
        >
          <svg width={layout.width} height={layout.height} className="absolute inset-0 pointer-events-none" aria-hidden="true">
            <defs>
              <marker id={arrow} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M 0 0 L 8 4 L 0 8 z" fill="var(--muted-strong)" />
              </marker>
            </defs>
            {layout.lines.map((l) => (
              <path
                key={`${l.from}>${l.to}`}
                d={l.d}
                data-testid={`route-edge-${l.from}-${l.to}`}
                data-source="route"
                fill="none"
                stroke="var(--muted-strong)"
                strokeWidth={1.6}
                markerEnd={`url(#${arrow})`}
              >
                <title>{i18nT('apps.issueRadarEe.routes.edge_aria', { from: l.from, to: l.to })}</title>
              </path>
            ))}
          </svg>
          {layout.boxes.map((b) => {
            const state = stepState(deps, b.step)
            const Mark = state ? MARKS[state] : Circle
            const tone = state ? `var(${ROUTE_TONE[state]})` : 'var(--muted)'
            const word = routeStateWord(state, changeRequest)
            const title = titleOf(b.step)
            const before = stepsBefore(route, b.step)
            return (
              <button
                key={b.step}
                type="button"
                onClick={() => onOpen(b.step)}
                data-testid={`route-step-${b.step}`}
                data-state={state ?? 'unknown'}
                aria-current={b.step === current ? 'true' : undefined}
                aria-label={i18nT('apps.issueRadarEe.routes.step_aria', { number: b.step, title, state: word })}
                title={i18nT('apps.issueRadarEe.routes.open_step', { number: b.step })}
                className={`absolute flex flex-col justify-center gap-0.5 rounded-lg border bg-card px-2.5 text-left cursor-pointer hover:border-accent/50 transition-colors ${b.step === current ? 'border-accent' : 'border-border'}`}
                style={{ left: b.x, top: b.y, width: STEP.W, height: STEP.H }}
              >
                <span className="flex items-center gap-1.5 text-[11.5px] min-w-0">
                  <Mark size={13} className="flex-shrink-0" style={{ color: tone }} aria-hidden />
                  <span className="font-mono text-text flex-shrink-0">#{b.step}</span>
                  <span className="truncate font-medium" style={{ color: tone }} data-testid={`route-state-${b.step}`}>{word}</span>
                </span>
                <span className="text-[11.5px] text-text leading-snug truncate">{title}</span>
                {before.length > 0 && <span className="sr-only">{i18nT('apps.issueRadarEe.routes.after', { refs: before.map((n) => `#${n}`).join(', ') })}</span>}
              </button>
            )
          })}
        </div>
      </div>
      {needsTakenNote(states) && (
        <div data-testid="route-taken-note" className="mt-1.5 text-[11px] text-muted leading-snug">
          {i18nT('apps.issueRadarEe.routes.taken_note', { changeRequest })}
        </div>
      )}
    </div>
  )
}

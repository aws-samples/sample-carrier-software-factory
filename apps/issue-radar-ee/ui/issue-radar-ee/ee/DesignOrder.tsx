/**
 * #580: the order of a design's steps as a flowchart, next to "Hand over to the factory", so the
 * person sees which steps start at once and which wait before the hand-over. The same boxes and
 * arrows the design file draws and the hand-over posts as the route: a box per step, an arrow
 * from each step to a step that comes after it. Steps that wait for nothing are in the first
 * column; each other step is one column right of the latest step it comes after.
 */
import type { DesignPart } from './designApi'

const BOX_W = 150
const BOX_H = 40
const COL_GAP = 32
const ROW_GAP = 12
const PAD = 4

/** Each step's column: 0 when it waits for nothing, else one more than the latest step it comes after. */
export function columnsOf(parts: readonly Pick<DesignPart, 'n' | 'after'>[]): Map<number, number> {
  const after = new Map(parts.map((p) => [p.n, Array.isArray(p.after) ? p.after : []]))
  const col = new Map<number, number>()
  // Each step is worked out once; one on the path being worked out (a circle, which the gateway
  // refuses and does not pass on) counts as column 0, so no record can make this loop or blow up.
  const onPath = new Set<number>()
  const visit = (n: number): number => {
    const known = col.get(n)
    if (known !== undefined) return known
    if (onPath.has(n)) return 0
    onPath.add(n)
    const earlier = (after.get(n) ?? []).filter((e) => after.has(e))
    const c = earlier.length ? 1 + Math.max(...earlier.map((e) => visit(e))) : 0
    onPath.delete(n)
    col.set(n, c)
    return c
  }
  for (const p of parts) visit(p.n)
  return col
}

/** The order in one sentence a screen reader says: what starts at once and what waits for what. */
export function orderWords(parts: readonly Pick<DesignPart, 'n' | 'after'>[]): string {
  const first = parts.filter((p) => !p.after?.length).map((p) => p.n)
  const waits = parts.filter((p) => p.after?.length).map((p) => `step ${p.n} waits for ${p.after!.join(' and ')}`)
  const start = first.length === 1 ? `Step ${first[0]} starts first` : `Steps ${first.join(', ')} start at once`
  return [start, ...waits].join('; ') + '.'
}

function short(text: string, max = 21): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}

export default function DesignOrder({ parts }: { parts: readonly DesignPart[] }) {
  // At most the 24 steps a proposal takes (ee_design.MAX_PARTS); anything else is not drawn.
  if (parts.length < 2 || parts.length > 24 || !parts.every((p) => Array.isArray(p.after))) return null
  const col = columnsOf(parts)
  const rows = new Map<number, number>() // column -> how many boxes so far
  const at = new Map<number, { x: number; y: number }>()
  for (const p of parts) {
    const c = col.get(p.n) ?? 0
    const r = rows.get(c) ?? 0
    rows.set(c, r + 1)
    at.set(p.n, { x: PAD + c * (BOX_W + COL_GAP), y: PAD + r * (BOX_H + ROW_GAP) })
  }
  const width = PAD * 2 + (Math.max(...col.values()) + 1) * (BOX_W + COL_GAP) - COL_GAP
  const height = PAD * 2 + Math.max(...rows.values()) * (BOX_H + ROW_GAP) - ROW_GAP
  return (
    <div className="mt-3 overflow-x-auto" data-testid="ee-design-order">
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={orderWords(parts)}
           style={{ color: 'var(--muted-strong)' }}>
        <defs>
          <marker id="ee-design-order-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" fill="currentColor" />
          </marker>
        </defs>
        {parts.flatMap((p) => (p.after ?? []).filter((e) => at.has(e)).map((e) => {
          const a = at.get(e)!, b = at.get(p.n)!
          return (
            <line key={`${e}-${p.n}`} x1={a.x + BOX_W} y1={a.y + BOX_H / 2} x2={b.x - 2} y2={b.y + BOX_H / 2}
                  stroke="currentColor" strokeWidth={1.2} markerEnd="url(#ee-design-order-arrow)"
                  data-testid={`ee-design-order-arrow-${e}-${p.n}`} />
          )
        }))}
        {parts.map((p) => {
          const { x, y } = at.get(p.n)!
          return (
            <g key={p.n} data-testid={`ee-design-order-step-${p.n}`}>
              <rect x={x} y={y} width={BOX_W} height={BOX_H} rx={6} fill="var(--card)" stroke="var(--border)" strokeWidth={1} />
              <text x={x + 10} y={y + BOX_H / 2 + 4} fill="var(--text)" fontSize={12}>
                <tspan fill="var(--muted-strong)">{p.n}</tspan>{'  '}{short(typeof p.title === 'string' ? p.title : '')}
              </text>
              <title>{`${p.n}. ${p.title}`}</title>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

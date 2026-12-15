/**
 * Issue Radar EE (#345): an arrow of a route in force is the person's own statement, like a
 * native dependency, so the Graph's transitive reduction keeps it even when a longer path
 * implies it; only inferred edges are reduced.
 */
import type { DepEdge } from '../apps/issue-radar-ee/apiTypes'
import { reduceInferred } from '../apps/issue-radar-ee/lib/deps'

describe('route arrows in the graph', () => {
  it('keeps a route arrow that a longer path implies', () => {
    const edges: DepEdge[] = [
      { blocked: 2, blocker: 1, source: 'inferred' },
      { blocked: 3, blocker: 2, source: 'inferred' },
      { blocked: 3, blocker: 1, source: 'route' },
    ]
    expect(reduceInferred(edges)).toEqual(edges)
  })

  it('still drops an inferred arrow that route arrows imply', () => {
    const route: DepEdge[] = [
      { blocked: 2, blocker: 1, source: 'route' },
      { blocked: 3, blocker: 2, source: 'route' },
    ]
    expect(reduceInferred([...route, { blocked: 3, blocker: 1, source: 'inferred' }])).toEqual(route)
  })
})

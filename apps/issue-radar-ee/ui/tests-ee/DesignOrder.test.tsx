/**
 * #580: the design card shows the order of the steps as a flowchart before the hand-over:
 * a box per step, an arrow per "after", steps that wait for nothing in the first column.
 */
import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import DesignOrder, { columnsOf, orderWords } from '../apps/issue-radar-ee/ee/DesignOrder'

const parts = [
  { n: 1, title: 'Web export preset', after: [] },
  { n: 2, title: 'Build in CI', after: [] },
  { n: 3, title: 'Publish the build', after: [1, 2] },
  { n: 4, title: 'Write the docs', after: [3] },
]

describe('the order of a design before the hand-over (#580)', () => {
  it('puts a step one column right of the latest step it comes after', () => {
    expect([...columnsOf(parts).entries()]).toEqual([[1, 0], [2, 0], [3, 1], [4, 2]])
  })

  it('says the order in words for a screen reader', () => {
    expect(orderWords(parts)).toBe('Steps 1, 2 start at once; step 3 waits for 1 and 2; step 4 waits for 3.')
  })

  it('draws a box per step and an arrow per after', () => {
    render(<DesignOrder parts={parts} />)
    expect(screen.getByRole('img').getAttribute('aria-label')).toBe(orderWords(parts))
    for (const n of [1, 2, 3, 4]) expect(screen.getByTestId(`ee-design-order-step-${n}`)).toBeTruthy()
    const arrows = [...document.querySelectorAll('[data-testid^="ee-design-order-arrow-"]')].map((e) => e.getAttribute('data-testid'))
    expect(arrows.sort()).toEqual(['ee-design-order-arrow-1-3', 'ee-design-order-arrow-2-3', 'ee-design-order-arrow-3-4'])
  })

  it('draws nothing for one step or a proposal recorded before steps had an order', () => {
    const { container } = render(<DesignOrder parts={[parts[0]]} />)
    expect(container.innerHTML).toBe('')
    const old = render(<DesignOrder parts={[{ n: 1, title: 'a', after: null }, { n: 2, title: 'b', after: null }]} />)
    expect(old.container.innerHTML).toBe('')
  })

  it('a circle or too many steps in an agent-written record never loops and draws nothing (#583)', () => {
    const circle = [{ n: 1, after: [3] }, { n: 2, after: [1] }, { n: 3, after: [2] }]
    expect([...columnsOf(circle).keys()].sort()).toEqual([1, 2, 3])
    // Every step after every other: worked out once each, not once per path.
    const dense = Array.from({ length: 24 }, (_, i) => ({ n: i + 1, after: Array.from({ length: 24 }, (_, j) => j + 1).filter((j) => j !== i + 1) }))
    const started = performance.now()
    expect(columnsOf(dense).size).toBe(24)
    expect(performance.now() - started).toBeLessThan(5000)
    const many = Array.from({ length: 25 }, (_, i) => ({ n: i + 1, title: `Step ${i + 1}`, summary: '', after: [] as number[] }))
    const { container } = render(<DesignOrder parts={many as never} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('a title the gateway sends as none draws an empty box, not a broken page (#583)', () => {
    const odd = [{ n: 1, title: null, summary: '', after: [] }, { n: 2, title: 'Build', summary: '', after: [1] }]
    render(<DesignOrder parts={odd as never} />)
    expect(screen.getByTestId('ee-design-order')).toBeInTheDocument()
  })

  it('takes its colours from the theme, with no fill- or stroke- class (#601)', () => {
    // The box, title, number and arrows read theme variables, as the app's other diagrams do;
    // the old `fill-bg-accent`/`fill-text`/`stroke-border` classes are in no stylesheet the host
    // ships, so the browser painted the boxes and titles black.
    const { container } = render(<DesignOrder parts={parts} />)
    const rect = container.querySelector('rect')!
    expect(rect.getAttribute('fill')).toBe('var(--card)')
    expect(rect.getAttribute('stroke')).toBe('var(--border)')
    expect(container.querySelector('text')!.getAttribute('fill')).toBe('var(--text)')
    expect(container.querySelector('tspan')!.getAttribute('fill')).toBe('var(--muted-strong)')
    // The arrows follow the svg's own colour, set to the theme's muted-strong.
    expect((container.querySelector('svg') as SVGElement).style.color).toBe('var(--muted-strong)')
    expect(container.querySelector('line')!.getAttribute('stroke')).toBe('currentColor')
    // Nothing in the diagram carries a fill-/stroke- utility class.
    for (const el of container.querySelectorAll('*')) {
      expect(el.getAttribute('class') || '').not.toMatch(/\b(?:fill|stroke)-/)
    }
  })
})

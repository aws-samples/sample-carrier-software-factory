/**
 * Issue Radar EE: the blocks the edition puts on the issue page each have a key of their own.
 *
 * `components/IssueDetail.tsx` mounts the design card, the needs-you card and the crew's
 * question with a key per issue, so that what was typed or pressed for one issue never
 * carries to the next (`ee/IssueNeedsYouCard.tsx`, `ee/DesignCard.tsx`). Two of them were
 * siblings with the SAME key, `issue.number`: the design card and the needs-you card in the
 * header's `extra`, and the question beside the upstream comment box in `<main>`. React
 * cannot tell such siblings apart, so on the next issue it kept the old issue's blocks and
 * drew them again (#35: the Tier 3 card on a `tier::1` issue, the question twice).
 *
 * This reads the source: rendering the whole page needs the host's providers and every
 * route of the app, and the cards' own tests render each card alone, where one key per
 * card is always unique.
 */
const SOURCE = Object.values(
  import.meta.glob('../apps/issue-radar-ee/components/IssueDetail.tsx', { query: '?raw', import: 'default', eager: true }),
)[0] as string

/** Every `key={…}` of the file, in order, with the element it is on: `['DesignCard', '`design-${issue.number}`']`. */
function keys(text: string): Array<[string, string]> {
  const code = text.replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/\/\*[\s\S]*?\*\//g, '')
  return [...code.matchAll(/<([A-Z][A-Za-z0-9.]*)\b[^<>]*?\bkey=\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g)].map((m) => [m[1], m[2].trim()])
}

const EE_BLOCKS = ['DesignCard', 'IssueNeedsYouCard', 'IssueQuestion']

describe('the keys of the EE blocks on the issue page', () => {
  it('reads the page', () => {
    expect(SOURCE).toContain('export default function IssueDetail')
    const named = keys(SOURCE).map(([el]) => el)
    expect(named).toEqual(expect.arrayContaining([...EE_BLOCKS, 'CommentBatchProvider']))
  })

  it('gives each EE block a key that no other element of the page uses', () => {
    const all = keys(SOURCE)
    for (const block of EE_BLOCKS) {
      const mine = all.filter(([el]) => el === block)
      expect(mine, block).toHaveLength(1)
      const [, key] = mine[0]
      expect(key, block).toContain('issue.number') // still one per issue
      const others = all.filter(([el, k]) => el !== block && k === key).map(([el]) => el)
      expect(others, `${block} shares its key ${key}`).toEqual([])
    }
  })
})

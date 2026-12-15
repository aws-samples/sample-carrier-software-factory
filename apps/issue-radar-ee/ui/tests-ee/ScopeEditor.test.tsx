/**
 * Issue Radar EE (#147, #381): the crew editor's scope is a tree of groups joined by AND
 * or OR, nested to any depth. The rule (`ee/scope.ts`) and the editor that builds the
 * stored list and reads it back.
 */
import { useState } from 'react'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const api = vi.hoisted(() => ({ issues: vi.fn() }))
vi.mock('../apps/issue-radar-ee/api', () => ({ issueRadarApi: api }))
vi.mock('../apps/issue-radar-ee/context', () => ({
  useIssueRadar: () => ({ active: { owner: 'northwind', repo: 'mobile-api', provider: 'gitlab', host: 'gitlab.example.com' } }),
}))

const scope = await import('../apps/issue-radar-ee/ee/scope')
const ScopeEditor = (await import('../apps/issue-radar-ee/ee/ScopeEditor')).default

const ISSUES = [
  { number: 1, labels: ['c'] },
  { number: 2, labels: ['a', 'b'] },
  { number: 3, labels: ['a'] },
]
type Node = import('../apps/issue-radar-ee/ee/scope').Node
let issues: { number: number; labels: string[] }[] = ISSUES

function mount(initial: string[]) {
  const seen: string[][] = []
  function Host() {
    const [value, setValue] = useState(initial)
    return <ScopeEditor value={value} labels={['a', 'b', 'c']} onChange={(v) => { seen.push(v); setValue(v) }} />
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={client}><Host /></QueryClientProvider>)
  return seen
}

beforeEach(() => {
  api.issues.mockReset()
  issues = ISSUES
  api.issues.mockImplementation(async () => ({ issues }))
})

describe('the scope rule (#147)', () => {
  it('a AND b OR c', () => {
    const s = ['a', 'b', '||', 'c']
    expect(scope.allows(s, ['c'])).toBe(true)
    expect(scope.allows(s, ['a', 'b'])).toBe(true)
    expect(scope.allows(s, ['a'])).toBe(false)
    expect(scope.allows([], [])).toBe(true)
    expect(scope.allows(['a', '||'], ['x'])).toBe(false)   // a stray OR never means "every issue"
  })

  it('a scope in the form before #147 converts with the same answers', () => {
    const old = ['tier::1 || tier::2', '!crew: in progress', 'a || b']
    const rows = scope.toRows(old)
    expect(scope.isRows(rows)).toBe(true)
    const labels = ['tier::1', 'tier::2', 'crew: in progress', 'a', 'b', 'x']
    for (let mask = 0; mask < 1 << labels.length; mask++) {
      const on = labels.filter((_, i) => mask & (1 << i))
      expect(scope.allows(rows, on)).toBe(scope.allows(old, on))
    }
    expect(scope.toRows(['!T1 || R', '!T2 || R'])).toEqual(['!T1', '!T2', '||', 'R'])
  })

  it('the stored form reads the same in a release before #147 (#154)', () => {
    // How such a release reads it: every entry holds, ` || ` inside one is "any of", `||` alone is a label.
    const before147 = (s: string[], on: string[]) =>
      s.every((e) => e.split(' || ').map((a) => a.trim()).filter(Boolean).some((a) => scope.allows([a], on)))
    const scopes = [['a', 'b', '||', 'c'], ['!T1', '!T2', '||', 'R'], ['a', '||', 'b', '||', 'c', 'd'], ['a', 'b'], ['x || y', 'z'], ['a', '!b', '||', '!a', 'b']]
    const labels = ['a', 'b', 'c', 'd', 'x', 'y', 'z', 'T1', 'T2', 'R']
    for (const s of scopes) {
      const stored = scope.toStored(s)
      expect(stored).not.toContain(scope.OR)
      expect(scope.toStored(stored)).toEqual(stored)
      for (let mask = 0; mask < 1 << labels.length; mask++) {
        const on = labels.filter((_, i) => mask & (1 << i))
        expect(scope.allows(stored, on)).toBe(scope.allows(s, on))
        expect(before147(stored, on)).toBe(scope.allows(s, on))
      }
    }
    expect(scope.toStored(['!T1', '!T2', '||', 'R'])).toEqual(['!T1 || R', '!T2 || R'])
    // too long before #147 (65 entries): the new form is kept
    const wide = Array.from({ length: 65 }, (_, n) => [...(n ? ['||'] : []), `a${n}`, `b${n}`]).flat()
    expect(scope.toStored(wide)).toEqual(scope.toRows(wide))
    expect(scope.sameScope(['a || c', 'b || c'], ['a', 'b', '||', 'c'])).toBe(true)
    expect(scope.sameScope(['a'], ['a', '||', 'b'])).toBe(false)
  })

  it('names a scope no issue can match', () => {
    expect(scope.neverMatches(['bug', '!bug'])).toMatch(/excludes it/)
    expect(scope.neverMatches(['bug', '!bug', '||', 'ui'])).toBeNull()
    expect(scope.neverMatches(['tier::1', 'tier::2'])).toMatch(/an issue carries one tier:: label/)
    // a `key:value` family is exclusive by convention only, as the backend says: "if"
    expect(scope.neverMatches(['tier:T1', 'tier:T2'])).toMatch(/if an issue carries one tier: label/)
  })
})

/** The tree's answer the obvious way; a group with no condition says nothing. */
function plain(node: Node, labels: Set<string>): boolean | null {
  if (typeof node === 'string') {
    const neg = node.startsWith('!')
    const name = neg ? node.slice(1) : node
    const hit = name.endsWith('*') ? [...labels].some((l) => l.startsWith(name.slice(0, -1))) : labels.has(name)
    return neg ? !hit : hit
  }
  const vals = node.kids.map((k) => plain(k, labels)).filter((v): v is boolean => v !== null)
  if (!vals.length) return null
  return node.op === 'and' ? vals.every(Boolean) : vals.some(Boolean)
}

const G = (op: 'and' | 'or', ...kids: Node[]): Node => ({ op, kids })
const CASES: [string, Node][] = [
  ['one condition', G('and', 'a')],
  ['all AND', G('and', 'a', 'b', 'c')],
  ['all OR', G('or', 'a', 'b', 'c')],
  ['(A and B) or C', G('or', G('and', 'a', 'b'), 'c')],
  ['A and (B or C or D)', G('and', 'a', G('or', 'b', 'c', 'd'))],
  ['A and (B or (C or D))', G('and', 'a', G('or', 'b', G('or', 'c', 'd')))],
  ['A and (B or (C or (D and E)))', G('and', 'a', G('or', 'b', G('or', 'c', G('and', 'd', 'e'))))],
  ['a negation inside a nested group', G('and', 'a', G('or', 'b', G('and', '!c', 'd')))],
  ['a prefix inside a nested group', G('or', 'e', G('and', 'a', G('or', 'b*', '!d')))],
  ['an empty group', G('and', 'a', G('or'))],
]

/** Every set of the names a to e (and b1, for the prefix), as sample issues. */
const SAMPLE = Array.from({ length: 64 }, (_, n) => ({
  number: n + 1, labels: ['a', 'b', 'c', 'd', 'e', 'b1'].filter((_, i) => n & (1 << i)),
}))

/** Builds *node* in the group at *path* ('' is the top) by clicks, as a person would. */
function build(node: Node, path: string) {
  const gp = path || 'root'
  const at = (i: number) => (path ? `${path}.${i}` : `${i}`)
  const kids = typeof node === 'string' ? [node] : node.kids
  const op = typeof node === 'string' ? 'and' : node.op
  // #584: a click on a pill of three or more items splits the group, so the word is set
  // while the top group holds two rows of its own, removed again after.
  if (!path && op !== screen.getByTestId('scope-group-root').getAttribute('data-op') && kids.length > 1) {
    fireEvent.click(screen.getByTestId('scope-editor-add'))
    fireEvent.click(screen.getByTestId('scope-editor-add'))
    fireEvent.click(screen.getByTestId('scope-op-root-0'))
    fireEvent.click(screen.getByTestId('scope-remove-0'))
    fireEvent.click(screen.getByTestId('scope-remove-0'))
  }
  // a new group comes with one empty row: its kids go after it, and it goes at the end
  const offset = path ? 1 : 0
  kids.forEach((kid, j) => {
    const i = j + offset
    if (typeof kid === 'string') {
      fireEvent.click(screen.getByTestId(path ? `scope-add-${path}` : 'scope-editor-add'))
      fireEvent.change(screen.getByTestId(`scope-label-${at(i)}`), { target: { value: kid.replace(/^!/, '') } })
      if (kid.startsWith('!')) fireEvent.click(screen.getByTestId(`scope-not-${at(i)}`))
    } else {
      fireEvent.click(screen.getByTestId(path ? `scope-add-group-${path}` : 'scope-editor-add-group'))
      build(kid, at(i))
    }
  })
  if (path) fireEvent.click(screen.getByTestId(`scope-remove-${path}.0`))
  if (screen.getByTestId(`scope-group-${gp}`).getAttribute('data-op') !== op) {
    fireEvent.click(screen.getByTestId(`scope-op-${gp}-0`))
  }
}

/** #584: a group inside a group of the same word cannot be made by clicks any more (a click
 * merges it); such a case is opened from its stored form. */
const sameWordInside = (node: Node, parent: 'and' | 'or' | null = null): boolean =>
  typeof node !== 'string' && (node.op === parent || node.kids.some((k) => sameWordInside(k, node.op)))

/** The groups the editor shows, as a tree of their joiners and labels. */
function shown(el: Element): Node {
  const kids: Node[] = []
  for (const child of el.querySelectorAll(':scope > [data-testid^="scope-row-"], :scope > [data-testid^="scope-group-"]')) {
    if (child.getAttribute('data-testid')!.startsWith('scope-group-')) kids.push(shown(child))
    else {
      const label = (child.querySelector('input') as HTMLInputElement).value
      const not = child.querySelector('[data-testid^="scope-not-"]')!.textContent!.match(/without/i)
      kids.push(not ? `!${label}` : label)
    }
  }
  return { op: el.getAttribute('data-op') as 'and' | 'or', kids }
}

describe('ScopeEditor (#381)', () => {
  it.each(CASES)('%s: entered, saved, reloaded, shown as entered, the same issues match', async (_, node) => {
    issues = SAMPLE
    let stored: string[]
    if (sameWordInside(node)) {
      stored = scope.entries(node)
    } else {
      const seen = mount([])
      build(node, '')
      stored = seen.at(-1) ?? []
    }
    expect(scope.tree(stored)).toEqual(scope.tree(scope.entries(node)))
    expect(stored).toEqual(scope.entries(node))
    cleanup()
    mount(stored)  // reload
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(scope.tree(stored))
    const words = scope.treeWords(node)
    expect(screen.getByTestId('scope-editor-words').textContent).toContain(words || 'every open issue')
    const want = SAMPLE.filter((i) => plain(node, new Set(i.labels)) !== false).length
    for (const i of SAMPLE) expect(scope.allows(stored, i.labels)).toBe(plain(node, new Set(i.labels)) !== false)
    await waitFor(() => expect(screen.getByTestId('scope-editor-count').textContent).toMatch(new RegExp(`^${want} open issue`)))
  })

  it('a top-level OR of one condition is stored as that condition', () => {
    expect(scope.entries(G('or', 'a'))).toEqual(['a'])
  })

  it('the example of the issue reads as written, and as before #147', () => {
    expect(scope.entries(G('and', 'factory::urgent', G('or', 'tier::1', 'tier::2', 'tier::3'))))
      .toEqual(['factory::urgent', 'tier::1 || tier::2 || tier::3'])
    expect(scope.entries(G('and', 'a', G('or', 'b', G('and', 'c', 'd'))))).toEqual(['a', '(', 'b', '||', 'c', 'd', ')'])
    expect(scope.treeWords(scope.tree(['a', '(', 'b', '||', 'c', 'd', ')']))).toBe('a and (b or (c and d))')
  })

  it('a flat scope stored before #381 shows as the tree it means', () => {
    mount(['a', 'b', '||', 'c'])
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('or', G('and', 'a', 'b'), 'c'))
    cleanup()
    mount(['x || y', 'z'])
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('and', G('or', 'x', 'y'), 'z'))
  })

  /** The picture of the tree, and the same picture once the stored scope is opened again. */
  const reloads = (seen: string[][], want: Node) => {
    const stored = seen.at(-1) ?? []
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(want)
    cleanup()
    mount(stored)
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(want)
    cleanup()
  }

  it('#584: a click on an operator of three rows splits the group at that place', () => {
    const seen = mount(['a || b || c'])
    fireEvent.click(screen.getByTestId('scope-op-root-1'))
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('and', G('or', 'a', 'b'), 'c'))
    expect(screen.getByTestId('scope-editor-words').textContent).toContain('(a or b) and c')
    expect(screen.getByTestId('scope-op-0-0').textContent).toMatch(/or/i)   // the first pill still says OR
    expect(screen.getByTestId('scope-op-root-0').textContent).toMatch(/and/i)
    reloads(seen, G('and', G('or', 'a', 'b'), 'c'))
  })

  it('#584: the same click again gives the three rows back, with no group', () => {
    const seen = mount(['a || b || c'])
    fireEvent.click(screen.getByTestId('scope-op-root-1'))
    fireEvent.click(screen.getByTestId('scope-op-root-0'))   // the same place, now between the group and c
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('or', 'a', 'b', 'c'))
    expect(screen.queryByTestId('scope-group-0')).toBeNull()
    expect(seen.at(-1)).toEqual(['a || b || c'])
    reloads(seen, G('or', 'a', 'b', 'c'))
  })

  it('#584: two rows switch their operator and make no group', () => {
    const seen = mount(['a', 'b'])
    fireEvent.click(screen.getByTestId('scope-op-root-0'))
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('or', 'a', 'b'))
    expect(screen.queryByTestId('scope-group-0')).toBeNull()
    reloads(seen, G('or', 'a', 'b'))
  })

  it('#584: a click on the first pill of four rows gives the first row and a group of the other three', () => {
    const seen = mount(['a || b || c || d'])
    fireEvent.click(screen.getByTestId('scope-op-root-0'))
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('and', 'a', G('or', 'b', 'c', 'd')))
    reloads(seen, G('and', 'a', G('or', 'b', 'c', 'd')))
  })

  it('#584: the owner\'s case, (without tier::* or with factory::for_triage) and with factory', () => {
    const seen = mount(['!tier::*', '||', 'factory::for_triage', '||', 'factory'])
    fireEvent.click(screen.getByTestId('scope-op-root-1'))
    const want = G('and', G('or', '!tier::*', 'factory::for_triage'), 'factory')
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(want)
    reloads(seen, want)
  })

  it('#584: a pill whose split would nest past the cap is disabled and says why', () => {
    const nested = (n: number) => ['a', ...Array.from({ length: n }, () => ['(', 'b']).flat(), ...Array(n).fill(')')]
    const seen = mount(nested(scope.MAX_DEPTH))
    const deepest = Array.from({ length: scope.MAX_DEPTH }, () => '1').join('.')
    fireEvent.click(screen.getByTestId(`scope-add-${deepest}`))
    fireEvent.change(screen.getByTestId(`scope-label-${deepest}.1`), { target: { value: 'c' } })
    fireEvent.click(screen.getByTestId(`scope-add-${deepest}`))
    fireEvent.change(screen.getByTestId(`scope-label-${deepest}.2`), { target: { value: 'd' } })
    const before = seen.at(-1)
    const pill = screen.getByTestId(`scope-op-${deepest}-0`)
    // aria-disabled, so it stays focusable; the reason is beside it and describes it
    expect(pill).not.toBeDisabled()
    expect(pill.getAttribute('aria-disabled')).toBe('true')
    const why = screen.getByTestId(`scope-op-why-${deepest}-0`)
    expect(why.textContent).toBe('No deeper groups here: move a condition out first')
    expect(pill.getAttribute('aria-describedby')).toBe(why.id)
    expect(pill.getAttribute('aria-label')).toBe('and: No deeper groups here: move a condition out first')
    expect(pill.getAttribute('title')).toBe(pill.getAttribute('aria-label'))
    fireEvent.click(pill)
    expect(seen.at(-1)).toEqual(before)
  })

  it('#584 (review of !615): two clicks on a separator inside a group give the scope back', () => {
    const seen = mount(['x', 'a || b || c'])   // x and (a or b or c)
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('and', 'x', G('or', 'a', 'b', 'c')))
    fireEvent.click(screen.getByTestId('scope-op-1-0'))
    // the clicked group stays a group, so the separator stays where it was clicked
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('and', 'x', G('and', 'a', G('or', 'b', 'c'))))
    fireEvent.click(screen.getByTestId('scope-op-1-0'))
    expect(shown(screen.getByTestId('scope-group-root'))).toEqual(G('and', 'x', G('or', 'a', 'b', 'c')))
    expect(seen.at(-1)).toEqual(['x', 'a || b || c'])
  })

  it('drags a row into a group, and a group into another group', () => {
    const seen = mount(['a', '(', 'b', '||', 'c', ')', 'd'])  // a and (b or c) and d
    fireEvent.dragStart(screen.getByTestId('scope-row-2'))
    fireEvent.drop(screen.getByTestId('scope-group-1'))
    expect(seen.at(-1)).toEqual(['a', 'b || c || d'])
    fireEvent.dragStart(screen.getByTestId('scope-row-0'))
    fireEvent.drop(screen.getByTestId('scope-row-1.0'))     // before b
    expect(seen.at(-1)).toEqual(['a || b || c || d'])
    cleanup()
    const seen2 = mount(['a', '(', 'b', '||', 'c', ')', '(', 'd', '||', 'e', ')'])
    fireEvent.dragStart(screen.getByTestId('scope-group-2'))
    fireEvent.drop(screen.getByTestId('scope-group-1'))
    expect(seen2.at(-1)).toEqual(['a', '(', 'b', '||', '(', 'c', ')', '||', '(', 'd', '||', 'e', ')', ')'])
    fireEvent.dragStart(screen.getByTestId('scope-group-1'))
    fireEvent.drop(screen.getByTestId('scope-group-1.2'))   // a group never goes into itself
    expect(seen2.at(-1)).toEqual(['a', '(', 'b', '||', '(', 'c', ')', '||', '(', 'd', '||', 'e', ')', ')'])
  })

  it('switches with and without, removes a row, and warns when nothing can match', () => {
    const seen = mount(['bug', 'ui'])
    fireEvent.change(screen.getByTestId('scope-label-1'), { target: { value: 'bug' } })
    fireEvent.click(screen.getByTestId('scope-not-1'))
    expect(seen.at(-1)).toEqual(['bug', '!bug'])
    expect(screen.getByTestId('scope-editor-never').textContent).toMatch(/excludes it/)
    fireEvent.click(screen.getAllByRole('button', { name: /remove this condition/i })[1])
    expect(seen.at(-1)).toEqual(['bug'])
    expect(screen.queryByTestId('scope-editor-never')).toBeNull()
  })

  it('warns on an impossible scope inside a group, and on a legacy any-of scope', () => {
    mount(['x', '(', '!x', ')'])
    expect(screen.getByTestId('scope-editor-never').textContent).toMatch(/excludes it/)
    cleanup()
    mount(['x', '!x || !x'])
    expect(screen.getByTestId('scope-editor-never').textContent).toMatch(/excludes it/)
  })

  it('groups nest up to the cap; a deeper scope takes nothing and says so', () => {
    const nested = (n: number) => ['a', ...Array.from({ length: n }, () => ['(', 'b']).flat(), ...Array(n).fill(')')]
    expect(scope.depth(nested(scope.MAX_DEPTH))).toBe(scope.MAX_DEPTH)
    expect(scope.allows(nested(scope.MAX_DEPTH), ['a', 'b'])).toBe(true)
    for (const n of [scope.MAX_DEPTH + 1, 5000]) {
      expect(scope.allows(nested(n), ['a', 'b'])).toBe(false)
      expect(scope.toRows(nested(n))).toEqual(nested(n))
      expect(scope.neverMatches(nested(n))).toMatch(/deeper than/)
    }
    mount(nested(5000))
    expect(screen.getByTestId('scope-editor-never').textContent).toMatch(/deeper than/)
    expect(screen.queryByTestId('scope-editor-words')).toBeNull()
    cleanup()
    // at the cap, the deepest group offers no "+ group"
    const seen = mount(nested(scope.MAX_DEPTH))
    const deepest = Array.from({ length: scope.MAX_DEPTH }, () => '1').join('.')
    expect(screen.getByTestId(`scope-add-${deepest}`)).toBeTruthy()
    expect(screen.queryByTestId(`scope-add-group-${deepest}`)).toBeNull()
    // an OR of three there would store its middle child one level deeper: the edit is ignored
    fireEvent.click(screen.getByTestId(`scope-add-${deepest}`))
    fireEvent.change(screen.getByTestId(`scope-label-${deepest}.1`), { target: { value: 'c' } })
    fireEvent.click(screen.getByTestId(`scope-add-${deepest}`))
    fireEvent.change(screen.getByTestId(`scope-label-${deepest}.2`), { target: { value: 'd' } })
    fireEvent.click(screen.getByTestId(`scope-op-${deepest}-0`))
    expect(seen.at(-1)).toBeDefined()
    expect(scope.tooDeep(seen.at(-1)!)).toBe(false)
    expect(screen.getByTestId(`scope-group-${deepest}`).getAttribute('data-op')).toBe('and')
  })

  it('a release between #147 and #381 never takes more than the stored tree', () => {
    // it splits at every `||` and takes a bracket for a label no issue carries
    const old = (st: string[], on: string[]) => {
      const bs = scope.blocks(st)
      return !bs.length || bs.some((bl) => bl.every((row) => row.some((a) => a !== '(' && a !== ')' && scope.allows([a], on))))
    }
    const deep = G('and', 'a', G('or', 'b', G('and', 'c', 'd'), 'e'))
    expect(scope.entries(deep)).toEqual(['a', '(', 'b', '||', '(', 'c', 'd', ')', '||', 'e', ')'])
    expect(scope.tree(scope.entries(deep))).toEqual(deep)
    for (const [, node] of CASES) {
      const st = scope.entries(node)
      for (const i of SAMPLE) if (old(st, i.labels)) expect(scope.allows(st, i.labels)).toBe(true)
    }
  })

  it('random trees up to depth 6 read as a plain evaluation says', () => {
    let seed = 381
    const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648)
    const names = ['a', 'b', 'c', 'd', 'e', 'a1', 'x']
    const pick = <T,>(xs: T[]) => xs[Math.floor(rnd() * xs.length)]
    const gen = (depth: number): Node => {
      if (depth <= 0 || rnd() < 0.3) {
        const n = pick([...names, 'a*'])
        return rnd() < 0.5 ? n : `!${n}`
      }
      return { op: pick(['and', 'or'] as const), kids: Array.from({ length: Math.floor(rnd() * 4) }, () => gen(depth - 1)) }
    }
    for (let n = 0; n < 400; n++) {
      const node = gen(6)
      const stored = scope.entries(node)
      const back = scope.tree(stored)
      for (let k = 0; k < 12; k++) {
        const labels = new Set(names.filter(() => rnd() < 0.5))
        const want = plain(node, labels)
        expect(scope.allows(stored, labels)).toBe(want !== false)
        expect(plain(back, labels)).toBe(want)
      }
      for (const i of SAMPLE) {
        const bs = scope.blocks(stored)
        const oldTakes = !bs.length || bs.some((bl) => bl.every((row) => row.some((a) => a !== '(' && a !== ')' && scope.allows([a], i.labels))))
        if (oldTakes) expect(scope.allows(stored, i.labels)).toBe(true)
      }
      const rows = scope.toRows(stored)
      if (scope.isRows(rows)) {
        for (let m = 0; m < 64; m++) {
          const on = ['a', 'b', 'c', 'd', 'e', 'a1'].filter((_, i) => m & (1 << i))
          expect(scope.allows(rows, on)).toBe(scope.allows(stored, on))
        }
      }
    }
  })
})

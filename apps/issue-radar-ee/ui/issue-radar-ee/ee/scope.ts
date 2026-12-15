/**
 * EE (#147): a crew's scope -- which issues it takes -- as the backend's `crew_scope.py`
 * reads it. One copy of the rule for the pages: the editor, the crew list and page
 * (`scopeText.ts`) and the merger screen read a scope through this file only.
 *
 * The store keeps a list of strings. A row is `x` (the issue carries label `x`), `!x`
 * (it does not), a trailing `*` is a prefix. The string `||` on its own (exactly) is an
 * OR between the rows around it; rows with no `||` between them are joined by AND, and
 * AND binds tighter: `['a', 'b', '||', 'c']` is `(a AND b) OR c`. An entry written
 * before #147 may hold alternatives joined by ` || ` ("any of"); it is read where it
 * stands, and `toRows` spreads it out with the same answer for every issue.
 * An empty scope (or one with no condition) is every open issue. A block left empty by
 * a stray `||` is dropped, never read as "every issue".
 *
 * #381: a scope is a tree. `(` and `)` on their own bracket a group, nested to any depth:
 * `['a', '(', 'b', '||', 'c', ')']` is `a AND (b OR c)`. `tree` reads any stored scope as
 * its tree; `entries` writes a tree back as entered, in the form before #147 when that
 * form says it as entered. A group with no condition is dropped like an empty block.
 */

export const OR = '||'
export const OPEN = '('
export const CLOSE = ')'
const ANY = ' || '
/** #381: groups nest at most this deep (`crew_scope.MAX_DEPTH`); a deeper scope takes no issue. */
export const MAX_DEPTH = 32
const MAX_BLOCKS = 64

/** One block: rows that all must hold; a row is its alternatives (one in the new form). */
export type Block = string[][]

export function alternatives(entry: string): string[] {
  if (entry === OR) return []
  return entry.split(ANY).map((a) => a.trim()).filter(Boolean)
}

export function blocks(scope: readonly string[]): Block[] {
  const out: Block[] = []
  let cur: Block = []
  for (const raw of scope) {
    const entry = String(raw)
    if (entry === OR) {
      if (cur.length) out.push(cur)
      cur = []
      continue
    }
    const alts = alternatives(entry)
    if (alts.length) cur.push(alts)
  }
  if (cur.length) out.push(cur)
  return out
}

function has(pattern: string, labels: ReadonlySet<string>): boolean {
  const p = pattern.toLowerCase()
  if (p.endsWith('*')) {
    const head = p.slice(0, -1)
    for (const l of labels) if (l.startsWith(head)) return true
    return false
  }
  return labels.has(p)
}

const holds = (cond: string, labels: ReadonlySet<string>) =>
  cond.startsWith('!') ? !has(cond.slice(1), labels) : has(cond, labels)

/** Whether an issue with *labels* is in *scope*; names compare case-insensitively. */
export function allows(scope: readonly string[], labels: Iterable<string>): boolean {
  if (tooDeep(scope)) return false
  const set = new Set([...labels].map((l) => l.toLowerCase()))
  return evalNode(tree(scope), set) !== false
}

function absorb(rows: string[][]): string[][] {
  const sets = rows.map((r) => new Set(r.map((c) => c.toLowerCase())))
  const sub = (a: Set<string>, b: Set<string>) => [...a].every((x) => b.has(x))
  return rows.filter((_, i) => !sets.some((s, j) => j !== i && sub(s, sets[i]) && (s.size !== sets[i].size || j < i)))
}

class TooLong extends Error {}

/** *node* as blocks joined by OR; null for a group with no condition. */
function dnf(node: Node): string[][] | null {
  if (typeof node === 'string') return [[node]]
  const parts = node.kids.map(dnf).filter((d): d is string[][] => d !== null)
  if (!parts.length) return null
  let out: string[][]
  if (node.op === 'or') out = absorb(parts.flat())
  else {
    out = [[]]
    for (const d of parts) {
      out = absorb(out.flatMap((p) => d.map((b) => [...new Set([...p, ...b])])))
      if (out.length > MAX_BLOCKS) throw new TooLong()
    }
  }
  if (out.length > MAX_BLOCKS) throw new TooLong()
  return out
}

/** *scope* in the new form (rows and `||` only), the same answer for every issue;
 * kept as it is when that would need more than 64 blocks. A group (#381) is spread out too. */
export function toRows(scope: readonly string[]): string[] {
  const clean = scope.map(String).filter((x) => x.trim())
  if (tooDeep(clean)) return clean
  let all: string[][]
  try { all = dnf(tree(clean)) ?? [] } catch (e) { if (e instanceof TooLong) return clean; throw e }
  return all.flatMap((b, i) => (i ? [OR, ...b] : b))
}

/** Whether every entry of *scope* is a plain row or `||` (nothing written before #147). */
export const isRows = (scope: readonly string[]) =>
  scope.every((x) => x === OR || (x !== OPEN && x !== CLOSE && alternatives(x).length <= 1))

/** The blocks of the new form as sorted lower-case keys, or null when it would be too long. */
function meaning(scope: readonly string[]): string[] | null {
  const rows = toRows(scope)
  if (!isRows(rows)) return null
  return [...new Set(blocks(rows).map((b) => [...new Set(b.flat().map((c) => c.toLowerCase()))].sort().join('\n')))].sort()
}

/** Whether two stored scopes take the same issues, whichever form each is in. */
export function sameScope(a: readonly string[], b: readonly string[]): boolean {
  const ca = a.map(String).filter((x) => x.trim()), cb = b.map(String).filter((x) => x.trim())
  const ma = meaning(ca), mb = meaning(cb)
  if (!ma || !mb) return ca.length === cb.length && ca.every((x, i) => x === cb[i])
  return ma.length === mb.length && ma.every((x, i) => x === mb[i])
}

/** *scope* as the store keeps it (#154, `crew_scope.to_stored`): in the form before #147
 * whenever that says the same, so a release before #147, which reads `||` as a label,
 * takes the same issues after a roll back. Rows with no OR stay as they are; rows with
 * an OR become entries that all must hold, each "any of" (`a, b, ||, c` ->
 * `a || c`, `b || c`). Only a scope that would need more than 64 such entries keeps
 * the new form. */
export function toStored(scope: readonly string[]): string[] {
  const rows = toRows(scope)
  if (!rows.includes(OR) || !isRows(rows)) return rows
  let clauses: string[][] = [[]]
  for (const block of blocks(rows)) {
    clauses = absorb(clauses.flatMap((c) => block.map((row) => [...new Set([...c, row[0]])])))
    if (clauses.length > MAX_BLOCKS) return rows
  }
  const old = clauses.map((c) => c.join(ANY))
  return sameScope(old, rows) ? old : rows
}

const family = (label: string) => label.slice(0, label.lastIndexOf(':') + 1)

/** Why no issue can hold every row of one block, as far as the names show, or null. */
function blockDead(block: Block): string | null {
  const plain = block.filter((alts) => alts.length === 1).map((alts) => alts[0])
  const required = plain.filter((e) => !e.startsWith('!'))
  const excluded = plain.filter((e) => e.startsWith('!')).map((e) => e.slice(1))
  const covers = (pattern: string, label: string) => {
    const p = pattern.toLowerCase(), l = label.toLowerCase()
    return p.endsWith('*') ? l.startsWith(p.slice(0, -1)) : p === l
  }
  const dead = (alt: string): string | null => {
    if (alt.startsWith('!')) {
      const hit = required.find((r) => covers(alt.slice(1), r))
      return hit ? `${hit} is required and ${alt} excludes it` : null
    }
    const hit = excluded.find((x) => covers(x, alt))
    if (hit) return `${alt} is required and !${hit} excludes it`
    const fam = family(alt.toLowerCase())
    if (fam && !alt.endsWith('*')) {
      const other = required.find((r) => r.toLowerCase() !== alt.toLowerCase() && !r.endsWith('*') && family(r.toLowerCase()) === fam)
      // Only a `key::value` family is exclusive for certain (GitLab scoped labels): "if" for any other.
      if (other && fam.endsWith('::')) return `${alt} and ${other} are both required, and an issue carries one ${fam} label`
      if (other) return `${alt} and ${other} are both required; if an issue carries one ${fam} label, none has both`
    }
    return null
  }
  for (const alts of block) {
    const reasons = alts.map(dead)
    if (alts.length && reasons.every(Boolean)) return reasons[0]
  }
  return null
}

/** Why no issue can be in *scope*, or null: every block between the ORs is ruled out. */
export function neverMatches(scope: readonly string[]): string | null {
  if (tooDeep(scope)) return `its groups nest deeper than ${MAX_DEPTH}, and such a scope takes no issue`
  if (hasGroups(scope)) {
    scope = toRows(scope)
    if (!isRows(scope)) return null
  }
  const bs = blocks(scope)
  if (!bs.length) return null
  const reasons = bs.map(blockDead)
  if (!reasons.every(Boolean)) return null
  return bs.length === 1 ? reasons[0] : reasons.join('; ')
}

/** One block in words. With no "without" in it, the labels as they are: "tier::1 and
 * bug"; once a row is negated, each says "with" or "without", so "not a or b" cannot be
 * read as "neither a nor b". An any-of row written before #147 reads "a or b" (in
 * brackets when the block has more rows). */
export function blockWords(block: Block): string {
  const negated = block.some((alts) => alts.some((a) => a.startsWith('!')))
  const word = (c: string) => (c.startsWith('!') ? `without ${c.slice(1).trim()}` : negated ? `with ${c}` : c)
  const row = (alts: string[]) => {
    if (alts.length === 1) return word(alts[0])
    const text = alts.map(word).join(negated ? ', or ' : ' or ')
    return block.length > 1 ? `(${text})` : text
  }
  return block.map(row).join(' and ')
}

/** The whole scope in words, empty when it has no condition: blocks joined by ", or ". */
export function scopeWords(scope: readonly string[]): string {
  return blocks(scope).map(blockWords).join(', or ')
}

/** #381: the tree. A node is a condition (`x`, `!x`, `x*`) or a group joining its kids. */
export interface Group { op: 'and' | 'or'; kids: Node[] }
export type Node = string | Group

const isGroup = (n: Node | null): n is Group => typeof n === 'object' && n !== null

export const hasGroups = (scope: readonly string[]) => scope.some((x) => x === OPEN || x === CLOSE)

/** How deep the brackets of *scope* nest, counted without recursion (`crew_scope.depth`). */
export function depth(scope: readonly string[]): number {
  let level = 0
  let deepest = 0
  for (const x of scope) {
    if (x === OPEN) deepest = Math.max(deepest, ++level)
    else if (x === CLOSE && level) level--
  }
  return deepest
}

export const tooDeep = (scope: readonly string[]) => depth(scope) > MAX_DEPTH

/** The tree's top group: a lone condition is an AND of one, a group of one group is it. */
function root(node: Node): Group {
  if (typeof node === 'string') return { op: 'and', kids: [node] }
  while (node.kids.length === 1 && isGroup(node.kids[0])) node = node.kids[0] as Group
  return node
}

/** *scope* as its tree, whatever form it is stored in (the backend's `crew_scope.tree`).
 * A `(` with no `)` closes at the end, a `)` with no `(` is skipped. */
export function tree(scope: readonly string[]): Group {
  const items = scope.map(String).filter((x) => x.trim())
  // A deeper scope takes no issue (`allows`) and is shown as none: read past the cap it
  // could exhaust the stack.
  if (tooDeep(items)) return { op: 'and', kids: [] }
  let pos = 0
  let depth = 0
  const expr = (): Node | null => {
    const terms = [term()]
    while (pos < items.length && items[pos] === OR) { pos++; terms.push(term()) }
    const sawOr = terms.length > 1
    // a stray "||" makes no group; a bracketed lone condition between ORs is that condition (`tokens`)
    const kept = terms.filter((t): t is Node => t !== null).map((t) =>
      sawOr && isGroup(t) && t.op === 'and' && t.kids.length === 1 && typeof t.kids[0] === 'string' ? t.kids[0] : t)
    if (sawOr && depth && kept.length < 2) return { op: 'or', kids: kept }
    if (!kept.length) return null
    return kept.length === 1 ? kept[0] : { op: 'or', kids: kept }
  }
  const term = (): Node | null => {
    const factors: Node[] = []
    while (pos < items.length && items[pos] !== OR) {
      const item = items[pos]
      if (item === CLOSE) {
        if (depth) break
        pos++
        continue
      }
      pos++
      if (item === OPEN) {
        depth++
        const inner = expr()
        depth--
        if (pos < items.length && items[pos] === CLOSE) pos++
        factors.push(isGroup(inner) ? inner : { op: 'and', kids: inner === null ? [] : [inner] })
        continue
      }
      const alts = alternatives(item)
      if (alts.length === 1) factors.push(alts[0])
      else if (alts.length) factors.push({ op: 'or', kids: alts })
    }
    if (!factors.length) return null
    return factors.length === 1 ? factors[0] : { op: 'and', kids: factors }
  }
  const out = expr()
  return out === null ? { op: 'and', kids: [] } : root(out)
}

/** Whether *child* reads back as itself without brackets inside a *op* group. */
const bareIn = (child: Node, op: Group['op']) =>
  typeof child === 'string' || (op === 'or' && child.op === 'and' && child.kids.length > 1)

/** *node* as entries. Inside brackets (*nested*), every child of an OR but the first and
 * the last is bracketed too, so a release between #147 and #381, which splits the list
 * at every `||`, reads a bracket (a label no issue carries) in each such piece and never
 * takes an issue the tree does not (`crew_scope._tokens`). */
function tokens(node: Node, nested = false): string[] {
  if (typeof node === 'string') return [node]
  const out: string[] = []
  node.kids.forEach((kid, i) => {
    if (i && node.op === 'or') out.push(OR)
    const middle = nested && node.op === 'or' && i > 0 && i < node.kids.length - 1
    out.push(...(bareIn(kid, node.op) && !middle ? tokens(kid, nested) : [OPEN, ...tokens(kid, true), CLOSE]))
  })
  if (nested && node.op === 'or' && node.kids.length < 2) out.push(OR)  // keeps the joiner of a bracketed OR of one or none
  return out
}

/** The tree as the store keeps it, as entered (`crew_scope.entries`): in the form before
 * #147 when that form says this tree as it is, so a roll back reads it too (#154). */
export function entries(node: Node): string[] {
  const top = root(node)
  const plain = (k: Node): k is string => typeof k === 'string'
  if (top.op === 'or' && top.kids.length > 1 && top.kids.every(plain)) return [top.kids.join(ANY)]
  if (top.op === 'and' && top.kids.every((k) => plain(k) || (k.op === 'or' && k.kids.length > 1 && k.kids.every(plain)))) {
    return top.kids.map((k) => (plain(k) ? k : (k as Group).kids.join(ANY)))
  }
  return tokens(top)
}

function evalNode(node: Node, labels: ReadonlySet<string>): boolean | null {
  if (typeof node === 'string') return holds(node, labels)
  const vals = node.kids.map((k) => evalNode(k, labels)).filter((v): v is boolean => v !== null)
  if (!vals.length) return null
  return node.op === 'and' ? vals.every(Boolean) : vals.some(Boolean)
}

/** A tree in words, with brackets around a group of more than one inside another:
 * "factory::urgent and (tier::1 or tier::2)". Once a condition is negated, each says
 * "with" or "without" (as `blockWords`). Empty groups are left out. */
export function treeWords(node: Node): string {
  const negated = JSON.stringify(node).includes('"!')
  const go = (n: Node, top: boolean): string => {
    if (typeof n === 'string') return n.startsWith('!') ? `without ${n.slice(1).trim()}` : negated ? `with ${n}` : n
    const kids = n.kids.map((k) => go(k, false)).filter(Boolean)
    if (!kids.length) return ''
    const text = kids.join(n.op === 'and' ? ' and ' : ' or ')
    return top || kids.length === 1 ? text : `(${text})`
  }
  return go(root(node), true)
}

/** The editor's model (#381): a group of rows and groups, each with an id for React. */
export interface ERow { kind: 'row'; id: number; not: boolean; label: string }
export interface EGroup { kind: 'group'; id: number; op: 'and' | 'or'; kids: (ERow | EGroup)[] }

let nextId = 1
export const newRow = (): ERow => ({ kind: 'row', id: nextId++, not: false, label: '' })
export const newGroup = (op: 'and' | 'or' = 'and', kids: (ERow | EGroup)[] = []): EGroup =>
  ({ kind: 'group', id: nextId++, op, kids })

/** A stored scope as the editor's tree. */
export function toEditor(scope: readonly string[]): EGroup {
  const go = (n: Node): ERow | EGroup =>
    typeof n === 'string'
      ? { ...newRow(), not: n.startsWith('!'), label: n.startsWith('!') ? n.slice(1).trim() : n }
      : newGroup(n.op, n.kids.map(go))
  return go(tree(scope)) as EGroup
}

/** The editor's tree as a tree of conditions; a row with no label is left out. */
export function editorNode(g: EGroup): Group {
  const go = (n: ERow | EGroup): Node | null => {
    if (n.kind === 'row') {
      const label = n.label.trim()
      return label ? (n.not ? `!${label}` : label) : null
    }
    return { op: n.op, kids: n.kids.map(go).filter((k): k is Node => k !== null) }
  }
  return go(g) as Group
}

/** The editor's tree as the store keeps it, as entered. */
export const fromEditor = (g: EGroup): string[] => entries(editorNode(g))

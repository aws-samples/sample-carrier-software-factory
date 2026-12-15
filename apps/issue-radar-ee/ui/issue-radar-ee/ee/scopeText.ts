/**
 * EE (#132, #147): a crew's scope in words, for the crew list and the crew page, read
 * through `scope.ts` (the backend's `crew_scope.py` rule). The pages showed the stored
 * form. Here:
 *   ["tier::1 || tier::2"]                    -> "tier::1 or tier::2"
 *   ["!tier::*"]                              -> "without tier::*"
 *   ["!tier::1", "!tier::2", "||", "factory::for_triage"]
 *                                             -> "without tier::1 and without tier::2", "with factory::for_triage"
 * #381: the scope is read as its tree (`scope.ts`, `tree`), as the crew editor shows it:
 * the line prints the tree with brackets ("a and (b or c)"), and the crew page gives one
 * text per side of a top-level OR.
 *   ["a", "b", "||", "c"]                     -> "(a and b) or c"
 *   ["!T1 || R", "!T2 || R"]                  -> "(without T1 or with R) and (without T2 or with R)"
 */
import { alternatives, blockWords, tree, treeWords } from './scope'

/** One stored entry in words (an entry written before #147 may hold alternatives). */
export function scopeText(entry: string): string {
  const alts = alternatives(entry)
  return alts.length ? blockWords([alts]) : ''
}

/** The scope in words, one text per side of the tree's top-level OR (one text otherwise). */
export function scopeBlockTexts(labels: readonly string[]): string[] {
  const top = tree(labels)
  const sides = top.op === 'or' ? top.kids.map((k) => treeWords({ op: 'and', kids: [k] })) : [treeWords(top)]
  return sides.filter(Boolean)
}

/** The whole scope in one line, the tree with brackets. */
export function scopeLine(labels: readonly string[]): string {
  return treeWords(tree(labels))
}

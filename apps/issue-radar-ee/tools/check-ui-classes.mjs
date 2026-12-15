/**
 * #601: fail when the Issue Radar EE UI puts a class in a `className` that the core's stylesheet
 * does not ship, so the class does nothing at run time (the design-order diagram was drawn black
 * because `fill-bg-accent` and friends are in no stylesheet the host has).
 *
 * The EE bundle ships no stylesheet of its own: every class it names must be one the core's
 * compiled stylesheet already has -- because the core uses it too, or because it is in the core's
 * adopted-app safelist (`src/tailwind-adopted-app-classes.css`). This script compiles the core's
 * own stylesheet (core sources + that safelist, WITHOUT the EE sources), collects the classes it
 * defines, then reads every class the EE UI names in a `className` and reports the ones the core
 * does not ship. Each is dead on a real gateway.
 *
 *   node check-ui-classes.mjs <core website dir> <ee ui dir>
 *
 *   <core website dir>  a website/ of the CORE commit with node_modules (the `ee-ui` job has one).
 *   <ee ui dir>         apps/issue-radar-ee/ui/issue-radar-ee (the EE UI sources).
 *
 * Exit 0 and "no unknown classes" when clean; exit 1 and one line per class (`class  files`) when
 * not. A class produced at run time (a `${...}` in a template) is left out, as are the app's own
 * `<style>`/`.css` classes (the app ships none today). Run so `@tailwindcss/*` resolve from the
 * website; this script loads them from there itself.
 */
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join, relative, resolve } from 'node:path'

const [websiteDir, eeUiDir] = process.argv.slice(2).map((p) => p && resolve(p))
if (!websiteDir || !eeUiDir) {
  console.error('usage: node check-ui-classes.mjs <core website dir> <ee ui dir>')
  process.exit(2)
}
const req = createRequire(join(websiteDir, 'package.json'))
const { compile } = req('@tailwindcss/node')
const { Scanner } = req('@tailwindcss/oxide')

/** Every class selector a compiled stylesheet defines, unescaped (`.hover\:p-2` -> `hover:p-2`). */
function definedClasses(css) {
  const out = new Set()
  for (const m of css.matchAll(/(?<![\w\\-])\.((?:\\.|[\w-])+)/g)) out.add(m[1].replace(/\\(.)/g, '$1'))
  return out
}

/** Compile the core's own stylesheet and read back the classes it ships. The EE fork staged into
 * the website (`src/apps/issue-radar-ee`, by `port-tests.sh`) is excluded from the scan: on a real
 * gateway the EE bundle is not in the core's sources, so its classes must not count as shipped --
 * otherwise a class the branch adds would compile here and hide itself. */
async function coreClasses() {
  const entry = join(websiteDir, 'src', 'index.css')
  const compiler = await compile(readFileSync(entry, 'utf-8'), { base: dirname(entry), onDependency: () => {} })
  const sources = [...compiler.sources, { base: join(websiteDir, 'src'), pattern: 'apps/issue-radar-ee/**', negated: true }]
  return definedClasses(compiler.build(new Scanner({ sources }).scan()))
}

/** The EE UI's `.ts`/`.tsx` files. */
function eeFiles(dir) {
  const out = []
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) out.push(...eeFiles(p))
    else if (/\.tsx?$/.test(p)) out.push(p)
  }
  return out
}

// A `className={...}` expression holds string literals that are not all classes -- a comparison
// value (`variant === 'primary'`), an i18n key (`crew.triage_note`), a constant. A Tailwind
// utility is lower-case, carries a `-`, `:` or `[` (prefix-value, variant, or arbitrary value),
// and outside its `[...]` part uses only utility punctuation -- no `.`, `,`, `_` or capitals. That
// shape keeps the real utilities and drops the bare words and keys.
function looksLikeUtility(t) {
  if (!t || t.includes('${') || /[A-Z]/.test(t) || !/[a-z0-9]/.test(t) || !/[-:[]/.test(t)) return false
  // An arbitrary-variant or arbitrary-property class leads with `[` (`[&::marker]:hidden`,
  // `[flex-shrink:9999]`): its own selector or property stands on its own, the host ships no
  // utility for it, and it cannot become an inline style. That is a separate matter from a
  // utility the core should ship; this check is the latter -- `prefix-value`, arbitrary value
  // included (`basis-[320px]`). So only a token whose `[` is not first.
  if (t.startsWith('[')) return false
  const outside = t.replace(/\[[^\]]*\]/g, '') // the arbitrary-value parts may hold . , etc.
  return outside.length > 0 && /^[a-z0-9:/%!#()&>~*+-]+$/.test(outside)
}

/** Classes the app declares itself -- in a `<style>` block or a `.css` file under the UI tree.
 * Those are not the host's to ship, so they are allowed. */
function appDeclaredClasses(files, uiDir) {
  const out = new Set()
  const take = (css) => { for (const c of definedClasses(css)) out.add(c) }
  for (const f of files) {
    const text = readFileSync(f, 'utf-8')
    for (const m of text.matchAll(/<style[^>]*>([^]*?)<\/style>/g)) take(m[1])
  }
  const cssFiles = (dir) => readdirSync(dir).flatMap((n) => {
    const p = join(dir, n)
    return statSync(p).isDirectory() ? cssFiles(p) : p.endsWith('.css') ? [p] : []
  })
  for (const f of cssFiles(uiDir)) take(readFileSync(f, 'utf-8'))
  return out
}

/** The class tokens a file names in `className=`/`class=`, the static ones only. */
function classTokensOf(text) {
  const tokens = new Map() // token -> count (presence)
  const re = /\bclass(?:Name)?\s*=\s*/g
  let m
  while ((m = re.exec(text))) {
    let i = re.lastIndex
    const ch = text[i]
    let value = ''
    if (ch === '"' || ch === "'") {
      const end = text.indexOf(ch, i + 1)
      if (end === -1) continue
      value = text.slice(i + 1, end)
      re.lastIndex = end + 1
    } else if (ch === '{') {
      // read to the matching brace, then take the string literals inside
      let depth = 0, j = i
      for (; j < text.length; j++) {
        if (text[j] === '{') depth++
        else if (text[j] === '}' && --depth === 0) break
      }
      const expr = text.slice(i + 1, j)
      re.lastIndex = j + 1
      // The static class text only: a `${...}` in a template is dropped (it holds JS -- a
      // ternary `? 'a' : 'b'` would otherwise leak a lone `:`), its own class result cannot be
      // read statically.
      value = [...expr.matchAll(/`([^`]*)`|'([^']*)'|"([^"]*)"/g)]
        .map((s) => (s[1] ?? s[2] ?? s[3]).replace(/\$\{[^}]*\}/g, ' ')).join(' ')
    } else {
      continue
    }
    for (const raw of value.split(/\s+/)) {
      if (looksLikeUtility(raw)) tokens.set(raw, true)
    }
  }
  return [...tokens.keys()]
}

const core = await coreClasses()
const files = eeFiles(eeUiDir)
const appDeclared = appDeclaredClasses(files, eeUiDir)
const dead = new Map() // class -> Set(files)
for (const file of files) {
  const rel = relative(eeUiDir, file)
  for (const c of classTokensOf(readFileSync(file, 'utf-8'))) {
    if (core.has(c) || appDeclared.has(c)) continue
    if (!dead.has(c)) dead.set(c, new Set())
    dead.get(c).add(rel)
  }
}

if (dead.size === 0) {
  console.log(`check-ui-classes: no unknown classes (${core.size} core classes over ${files.length} EE files)`)
  process.exit(0)
}
console.error(`check-ui-classes: ${dead.size} class(es) the core stylesheet does not ship:`)
for (const [c, where] of [...dead].sort((a, b) => a[0].localeCompare(b[0]))) {
  console.error(`  ${c}  (${[...where].sort().join(', ')})`)
}
console.error('Use a class the host ships, an inline style, or a theme variable. The rule and this check: docs/areas/ci-and-test-selection.md, "What ee-ui runs on a merge request".')
process.exit(1)

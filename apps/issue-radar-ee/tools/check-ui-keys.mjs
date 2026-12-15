#!/usr/bin/env node
// Check that every catalog key the Issue Radar EE frontend reads has a text.
//
//   node tools/check-ui-keys.mjs <website dir> [<ui source dir>]
//
// <website dir> is the `website/` of the Kiro Crew release the bundle is built
// in, with `npm ci` done: the bundle carries THAT catalog (src/i18n/locales/en.json
// and en.manual.json), and the source is read with that website's TypeScript.
// A key the catalog lacks must be in the fork's own English
// (ui/issue-radar-ee/ee/forkEnglish.json, laid under the host's catalog by
// ee/forkEnglish.ts); a key in neither is shown to the person as the key itself.
// tools/build-release.sh runs this before the bundle is built and stops on a
// failure; ui/port-tests.sh runs it against the checkout it is run in.
//
// What counts as a key. The source is parsed, so comments, JSX text, regular
// expressions, import paths and types are not read. A string literal (also one
// inside `${...}` of a template) is a key when it is a dotted path of names and
//   - it is given to a translator: the first argument of `i18nT(...)` / `t(...)`
//     or the value of `i18nKey=`, also as one choice of `a ? k1 : k2`, `x ?? k`,
//     `x || k`. Two names are enough here, and the first name may be anything
//     (a mistyped top level is a missing key); or
//   - it has three or more names and its first name is a top level of either
//     catalog, wherever it stands. That covers a key kept in a table and looked
//     up at run time (`i18nT(ROLE_LABEL_KEY[role])`), which is how the source
//     holds every key it chooses at run time. A key of TWO names kept in a table
//     is not seen (two names are too common in other strings).
// A literal that names a GROUP of the catalog is not a key. A literal that looks
// like a key and is none (a host name under a top level such as `api`) fails the
// check until it is listed in NOT_KEYS below.
//
// The text must exist in what the bundle will have: the host's catalog with the
// fork's English under it. Where the two disagree on a shape (a text against a
// group) the host's stays, so the fork's entry does not count there. A plural
// key counts when any of its forms exists.
//
// A key BUILT at run time cannot be checked and fails the check unless its text
// is listed in DYNAMIC below with the reason it is safe. Seen as built: a
// template whose text before the first `${` is a catalog path or the start of
// one (`apps.x.status_${s}`); a literal that ends in a dot (`'apps.x.'`,
// wherever it stands); a key or the start of one joined with `+` or `+=`.
// NOT seen: a path whose start is itself a value (`${prefix}.title`, a
// `keyPrefix` option), and names put together another way (`.concat`, `.join`).
// The source has none; a new one must be written as a table of whole literals.
//
// Exit 0: every key has a text. Exit 1: the keys without a text and the built
// keys, one per line with file:line. Exit 2: wrong use.
import fs from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

// file (relative to the ui source dir) -> the texts of its literals that are
// built into a key at run time and are safe, each with the reason beside it.
const DYNAMIC = new Map([
  // none: the fork builds no catalog key at run time.
])
// file -> the texts of its literals that look like a key and are none (a host
// name such as 'api.example.com' under a catalog's top level `api`).
const NOT_KEYS = new Map([
  // none.
])

const isBranch = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)

/** Deep merge; the later argument wins on a leaf (the host's own merge of its two English files). */
export function merge(a, b) {
  const out = { ...a }
  for (const [k, v] of Object.entries(b)) out[k] = isBranch(v) && isBranch(out[k]) ? merge(out[k], v) : v
  return out
}

/** *own* laid UNDER *host*, as ee/forkEnglish.ts does: only what the host lacks is added. */
export function layUnder(host, own) {
  const out = { ...host }
  for (const [k, v] of Object.entries(own)) {
    if (!(k in host)) out[k] = v
    else if (isBranch(v) && isBranch(host[k])) out[k] = layUnder(host[k], v)
  }
  return out
}

const PLURAL = ['zero', 'one', 'two', 'few', 'many', 'other']
/** Whether *catalog* has a text for *key*: the key itself, or its plural forms. */
function has(catalog, key) {
  const names = key.split('.')
  let at = catalog
  for (let i = 0; i < names.length; i++) {
    if (!isBranch(at)) return false
    if (!(names[i] in at)) {
      return i === names.length - 1 && PLURAL.some((form) => typeof at[`${names[i]}_${form}`] === 'string')
    }
    at = at[names[i]]
  }
  return typeof at === 'string'
}
function isGroup(catalog, key) {
  let at = catalog
  for (const name of key.split('.')) {
    if (!isBranch(at) || !(name in at)) return false
    at = at[name]
  }
  return isBranch(at)
}

const KEY = /^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$/
// A path that stops at a dot, or in the middle of a name at an underscore.
const START = /^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+(\.|_)$/
const TRANSLATORS = new Set(['i18nT', 't'])

/**
 * The keys of *sources* without a text and the keys built at run time.
 * *ts* is the TypeScript module; *sources* is `[{ name, text }]`.
 * Returns `{ read, missing, built }`; the two lists hold `name:line  what`.
 */
export function findProblems(ts, host, own, sources, dynamic = DYNAMIC, notKeys = NOT_KEYS) {
  const catalog = layUnder(host, own)
  const roots = new Set([...Object.keys(host), ...Object.keys(own)])
  const underRoot = (value) => roots.has(value.split('.')[0])
  const missing = []
  const built = []
  let read = 0

  for (const { name, text } of sources) {
    const kind = name.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS
    const file = ts.createSourceFile(name, text, ts.ScriptTarget.Latest, true, kind)
    const lineOf = (node) => file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1
    const safe = new Set(dynamic.get(name) ?? [])
    const none = new Set(notKeys.get(name) ?? [])
    const isBuilt = (node, value, shown) => {
      if (!safe.has(value)) built.push(`${name}:${lineOf(node)}  ${shown}`)
    }
    /** Whether *node* is (one of the choices of) the first argument of `i18nT(...)` /
     * `x.t(...)` or the value of `i18nKey=`: through brackets, `as`, `?:`, `??`, `||`. */
    const givenToATranslator = (node) => {
      let at = node
      for (;;) {
        const p = at.parent
        if (ts.isParenthesizedExpression(p) || ts.isAsExpression(p) || ts.isNonNullExpression(p)
            || (ts.isSatisfiesExpression && ts.isSatisfiesExpression(p))) at = p
        else if (ts.isConditionalExpression(p) && p.condition !== at) at = p
        else if (ts.isBinaryExpression(p) && [ts.SyntaxKind.QuestionQuestionToken, ts.SyntaxKind.BarBarToken]
          .includes(p.operatorToken.kind)) at = p
        else break
      }
      const p = at.parent
      if (ts.isCallExpression(p) && p.arguments[0] === at) {
        const callee = ts.isPropertyAccessExpression(p.expression) ? p.expression.name : p.expression
        return ts.isIdentifier(callee) && TRANSLATORS.has(callee.text)
      }
      const attr = ts.isJsxExpression(p) ? p.parent : p
      return ts.isJsxAttribute(attr) && attr.name.getText(file) === 'i18nKey'
    }
    const joined = (node) => ts.isBinaryExpression(node.parent)
      && [ts.SyntaxKind.PlusToken, ts.SyntaxKind.PlusEqualsToken].includes(node.parent.operatorToken.kind)
    /** An import or export path, or a type: never a key. */
    const notCode = (node) => {
      const p = node.parent
      return ts.isImportDeclaration(p) || ts.isExportDeclaration(p) || ts.isExternalModuleReference(p)
        || ts.isLiteralTypeNode(p)
    }

    const visit = (node) => {
      if (ts.isTemplateExpression(node)) {
        const head = node.head.text
        const names = head.split('.').length
        if ((KEY.test(head) || START.test(head)) && !none.has(head)
            && (givenToATranslator(node) || (underRoot(head) && names >= 3))) {
          isBuilt(node, head, `\`${head}\${…}\``)
        }
      } else if ((ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) && !notCode(node)) {
        const value = node.text
        const given = givenToATranslator(node)
        if ((KEY.test(value) || START.test(value)) && !none.has(value) && (given || underRoot(value))) {
          const names = value.split('.').length
          if (value.endsWith('.') && (given || names >= 3)) {
            // The start of a path: something is joined to it, here or elsewhere.
            isBuilt(node, value, `'${value}' + …`)
          } else if (joined(node) && names >= 3) {
            isBuilt(node, value, `'${value}' + …`)
          } else if (KEY.test(value) && !isGroup(catalog, value) && (names >= 3 || given)) {
            read += 1
            if (!has(catalog, value)) missing.push(`${name}:${lineOf(node)}  ${value}`)
          }
        }
      }
      ts.forEachChild(node, visit)
    }
    visit(file)
  }
  return { read, missing, built }
}

function main() {
  const [website, uiArg] = process.argv.slice(2)
  if (!website) {
    console.error('usage: node tools/check-ui-keys.mjs <website dir> [<ui source dir>]')
    return 2
  }
  const here = path.dirname(fileURLToPath(import.meta.url))
  const ui = path.resolve(uiArg ?? path.join(here, '..', 'ui', 'issue-radar-ee'))
  const readJson = (file) => JSON.parse(fs.readFileSync(file, 'utf8'))
  const locales = path.join(website, 'src', 'i18n', 'locales')
  let host
  let own
  let ts
  try {
    host = merge(readJson(path.join(locales, 'en.json')), readJson(path.join(locales, 'en.manual.json')))
    own = readJson(path.join(ui, 'ee', 'forkEnglish.json'))
    ts = createRequire(path.resolve(website, 'package.json'))('typescript')
  } catch (err) {
    console.error(`check-ui-keys: ${err.message}`)
    console.error(`${website} must be a website/ with npm ci done, and ${ui} the fork's source`)
    return 2
  }

  const sources = []
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name)
      if (entry.isDirectory()) walk(full)
      else if (/\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name)) {
        sources.push({ name: path.relative(ui, full).split(path.sep).join('/'), text: fs.readFileSync(full, 'utf8') })
      }
    }
  }
  walk(ui)
  sources.sort((a, b) => (a.name < b.name ? -1 : 1))

  const { read, missing, built } = findProblems(ts, host, own, sources)
  if (missing.length) {
    console.error(`${missing.length} catalog key(s) the UI reads have no text in ${locales} and none in ee/forkEnglish.json:`)
    for (const row of missing) console.error(`  ${row}`)
    console.error('Add English for each to ui/issue-radar-ee/ee/forkEnglish.json.')
  }
  if (built.length) {
    console.error(`${built.length} catalog key(s) are built at run time and cannot be checked:`)
    for (const row of built) console.error(`  ${row}`)
    console.error('Keep the keys in a table of whole literals, or list the text in DYNAMIC (tools/check-ui-keys.mjs).')
  }
  if (missing.length || built.length) return 1
  console.log(`ui keys: ${read} references, every one has a text (host catalog or ee/forkEnglish.json)`)
  return 0
}

// Run when this file is the program, also when it is reached through a link
// (macOS temp directories are links): the real path of both sides is compared.
const program = process.argv[1] ? fs.realpathSync(process.argv[1]) : ''
if (program && fs.realpathSync(fileURLToPath(import.meta.url)) === program) process.exit(main())

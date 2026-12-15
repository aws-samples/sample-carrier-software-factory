#!/usr/bin/env node
// Regenerates the files derived from tokens.css and checks the package against the
// Open Design contract shipped inside the Open Design desktop app (read-only):
//   * every TOKEN_SCHEMA token is declared in :root; extra tokens are documented C-extensions;
//   * text and status colours clear WCAG AA (4.5:1) on their surfaces, light and dark;
//   * components.html carries the current token blocks;
//   * design-tokens.json, tailwind-v4.css and components.manifest.json are rebuilt;
//   * manifest.json passes validateDesignSystemProjectManifest.
//
//   node scripts/build.mjs            # rebuild and check
//   node scripts/build.mjs --check    # check only; exit 1 if a derived file is stale
//
// OD_RESOURCES overrides the Open Design resources path (default: the macOS app bundle).
import { readFileSync, writeFileSync, existsSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const OD = process.env.OD_RESOURCES || '/Applications/Open Design.app/Contents/Resources'
const CONTRACTS = join(OD, 'app/node_modules/@open-design/contracts/dist/design-systems')
const SCHEMA_TS = join(OD, 'open-design/design-systems/_schema/manifest.schema.ts')
const CHECK = process.argv.includes('--check')
// Brand-specific tokens outside the shared schema (see DESIGN.md section 2).
const EXTENSIONS = ['--accent-text', '--chart-1', '--chart-2', '--chart-3', '--chart-4', '--chart-5', '--chart-6',
  '--chart-other', '--chart-grid', '--chart-axis']
const EXTENSION_PREFIXES = ['--tag-bg-']
const GENERATED_AT = '2026-10-17T00:00:00.000Z' // fixed, so rebuilds do not churn

const fail = []
const read = f => readFileSync(join(ROOT, f), 'utf8')
const write = (f, text) => {
  const old = existsSync(join(ROOT, f)) ? read(f) : ''
  if (old === text) return
  if (CHECK) fail.push(`${f} is stale: run node scripts/build.mjs`)
  else writeFileSync(join(ROOT, f), text)
}

if (!existsSync(CONTRACTS)) {
  console.error(`Open Design contracts not found at ${CONTRACTS}; set OD_RESOURCES`)
  process.exit(2)
}
const { TOKEN_SCHEMA } = await import(pathToFileURL(join(CONTRACTS, 'token-schema.mjs')))
const { TAILWIND_V4_THEME_BINDINGS } = await import(pathToFileURL(join(CONTRACTS, 'derived-token-outputs.mjs')))
const { extractComponentsManifest } = await import(pathToFileURL(join(CONTRACTS, 'components-manifest.mjs')))

// ---- tokens ----
const tokensCss = read('tokens.css')
const blocks = [...tokensCss.matchAll(/(:root(?:\[data-theme="dark"\])?)\s*\{([\s\S]*?)\n\}/g)]
const parse = body => {
  const out = new Map()
  const lines = body.split('\n')
  for (const [i, line] of lines.entries()) {
    const m = /^\s*(--[a-z0-9-]+)\s*:\s*(.+?);\s*$/i.exec(line)
    if (m) out.set(m[1], { value: m[2], line: i })
  }
  return out
}
const light = parse(blocks.find(b => b[1] === ':root')?.[2] ?? '')
const dark = new Map([...light, ...parse(blocks.find(b => b[1] !== ':root')?.[2] ?? '')])
const lineOf = name => tokensCss.split('\n').findIndex(l => l.trim().startsWith(name + ':')) + 1

const schemaNames = TOKEN_SCHEMA.map(t => t.name)
for (const n of schemaNames) if (!light.has(n)) fail.push(`tokens.css :root is missing ${n}`)
for (const n of light.keys()) {
  if (!schemaNames.includes(n) && !EXTENSIONS.includes(n) && !EXTENSION_PREFIXES.some(p => n.startsWith(p))) {
    fail.push(`tokens.css declares ${n}, which is neither in TOKEN_SCHEMA nor a documented extension`)
  }
}

// ---- contrast ----
const hex = v => (/^#[0-9a-f]{6}$/i.test(v) ? v : null)
const lum = h => {
  const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(x => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05) }
const PAIRS = [['--fg', '--surface'], ['--fg', '--bg'], ['--fg-2', '--surface'], ['--muted', '--surface'], ['--muted', '--bg'],
  ['--muted', '--surface-warm'], ['--success', '--surface'], ['--warn', '--surface'], ['--danger', '--surface'],
  ['--accent-text', '--surface'], ['--accent-on', '--accent'], ['--success', '--tag-bg-ok'], ['--warn', '--tag-bg-warn'],
  ['--danger', '--tag-bg-danger'], ['--accent-text', '--tag-bg-hot'], ['--chart-axis', '--surface']]
const report = []
for (const [mode, map] of [['light', light], ['dark', dark]]) {
  for (const [fg, bg] of PAIRS) {
    const a = hex(map.get(fg)?.value ?? ''), b = hex(map.get(bg)?.value ?? '')
    if (!a || !b) continue // translucent tints in dark mode sit on --surface; checked by eye in preview
    const r = ratio(a, b)
    report.push(`${mode.padEnd(5)} ${fg} on ${bg}: ${r.toFixed(2)}`)
    if (r < 4.5) fail.push(`${mode}: ${fg} on ${bg} is ${r.toFixed(2)}:1, below 4.5:1`)
  }
}

// ---- components.html: paste the token blocks between the markers ----
const fixture = read('components.html')
const begin = '/* tokens:begin (copied from tokens.css by scripts/build.mjs, do not edit here) */'
const end = '/* tokens:end */'
const i = fixture.indexOf(begin), j = fixture.indexOf(end)
if (i < 0 || j < i) fail.push('components.html lost its tokens:begin / tokens:end markers')
const indent = s => s.split('\n').map(l => (l ? '      ' + l : l)).join('\n')
const pasted = i < 0 ? fixture : fixture.slice(0, i + begin.length) + '\n' + indent(blocks.map(b => b[0]).join('\n\n')) + '\n      ' + fixture.slice(j)
write('components.html', pasted)

// ---- derived files ----
const type = n => (n.startsWith('--chart-') || n.startsWith('--tag-bg-') || ['--bg', '--surface', '--surface-warm', '--fg', '--fg-2',
  '--muted', '--meta', '--border', '--border-soft', '--accent', '--accent-on', '--accent-hover', '--accent-active', '--success',
  '--warn', '--danger', '--accent-text'].includes(n)) ? 'color'
  : n.startsWith('--font-') ? 'fontFamily' : n.startsWith('--leading-') ? 'number' : n === '--ease-standard' ? 'cubicBezier'
  : n.startsWith('--motion-') ? 'duration' : (n.startsWith('--elev-') || n === '--focus-ring') ? 'shadow'
  : /^--(text|space|section-y|radius|container|tracking)-/.test(n) ? 'dimension' : 'other'
const layerOf = n => TOKEN_SCHEMA.find(t => t.name === n)?.layer ?? 'C-extension'
const tokens = [...light.entries()].map(([name, { value }]) => ({
  name, value, type: type(name), layer: layerOf(name), confidence: 'high',
  reason: 'Authored in tokens.css from the repo house palette (docs/pippin-style.md); chart slots validated with the dataviz palette validator.',
  sources: [`tokens.css:${lineOf(name)}`], sourceName: name,
  ...(dark.get(name)?.value !== value ? { dark: dark.get(name).value } : {}),
}))
const counts = {}
for (const t of tokens) counts[t.layer] = (counts[t.layer] ?? 0) + 1
const schemaDeclared = tokens.filter(t => t.layer !== 'C-extension').length
write('design-tokens.json', JSON.stringify({
  schemaVersion: 1, format: 'od-design-tokens/v1', contract: 'TOKEN_SCHEMA', generatedAt: GENERATED_AT,
  source: { tokensCss: 'tokens.css' },
  summary: { totalTokens: schemaNames.length, declaredTokens: schemaDeclared, sourceBackedTokens: schemaDeclared,
    extensionTokens: tokens.length - schemaDeclared, layerCounts: counts,
    score: Math.round((100 * schemaDeclared) / schemaNames.length), recommendRebuild: false },
  tokens,
}, null, 2) + '\n')

const tw = ['/* Derived from tokens.css by scripts/build.mjs. Keep tokens.css as the source of truth. */',
  '@import "tailwindcss";', '@import "./tokens.css";', '', '@theme {']
for (const [twName, od] of TAILWIND_V4_THEME_BINDINGS) if (light.has(od)) tw.push(`  ${twName}: var(${od});`)
for (const n of light.keys()) if (n.startsWith('--chart-') || n.startsWith('--tag-bg-') || n === '--accent-text') tw.push(`  --color-${n.slice(2)}: var(${n});`)
tw.push('}', '')
write('tailwind-v4.css', tw.join('\n'))

const manifestCache = extractComponentsManifest({ brandId: 'factory-costs', fixtureHtml: CHECK ? fixture : pasted, tokensCss })
write('components.manifest.json', JSON.stringify(manifestCache, null, 2) + '\n')
if (manifestCache.tokens.undeclaredReferenced.length) fail.push(`components.html uses undeclared tokens: ${manifestCache.tokens.undeclaredReferenced.join(', ')}`)

// ---- manifest.json ----
const manifest = JSON.parse(read('manifest.json'))
try {
  const { validateDesignSystemProjectManifest } = await import(pathToFileURL(SCHEMA_TS))
  const res = validateDesignSystemProjectManifest(manifest)
  if (!res.ok) fail.push(...res.errors.map(e => `manifest.json: ${e}`))
} catch (e) {
  fail.push(`could not load ${SCHEMA_TS} (needs Node 22.6+ type stripping): ${e.message}`)
}
for (const p of [manifest.usage, manifest.componentsManifest, ...Object.values(manifest.files), ...(manifest.preview?.pages ?? []).map(x => x.path)]) {
  if (p && !existsSync(join(ROOT, p))) fail.push(`manifest.json points at a missing file: ${p}`)
}

console.log(report.join('\n'))
if (fail.length) { console.error('\nFAIL\n- ' + fail.join('\n- ')); process.exit(1) }
console.log(`\nOK: ${schemaDeclared}/${schemaNames.length} schema tokens, ${tokens.length - schemaDeclared} extensions, ${manifestCache.groups.filter(g => g.present).length} component groups`)

/**
 * Issue Radar EE: no file under `ee/` reaches for the host's router or store.
 *
 * The app is a third-party bundle: a module it imports is copied into it. Its own
 * copy of `react-router-dom` finds no <Router> (the host's copy made that), and its
 * own copy of the host store is a second, empty store. The files taken from upstream
 * are kept byte-identical, so the bundle build swaps those imports for the app's
 * stand-ins (`ee/router.tsx`, `ee/store.ts`, `ee/chatSlice.ts`; `hostSeamShims` in
 * `ui/vite.ee.config.ts`). It does NOT swap them in `ee/`: a file there has to import
 * the stand-ins by name. One that did not (`ee/designSession.ts`) passed every test,
 * because the tests mocked the router and the store, and crashed the whole page on a
 * real gateway as soon as an issue had a design tier.
 *
 * This reads the sources; the bundle build refuses the same thing in what is built
 * (`refuseHostSeams` in `ui/vite.ee.config.ts`).
 */
/** The files of `ee/` as text, by their path under the fork: `ee/designSession.ts`. */
const SOURCES: Record<string, string> = Object.fromEntries(
  Object.entries(import.meta.glob('../apps/issue-radar-ee/ee/**/*.{ts,tsx,mts,js,jsx,mjs}', { query: '?raw', import: 'default', eager: true }))
    .map(([file, text]) => [file.replace('../apps/issue-radar-ee/', ''), text as string]),
)

/** *spec* as a path under the dashboard's `src/`, for a file of the fork: `store/chatSlice`. Null for a package. */
function underSrc(spec: string, file: string): string | null {
  if (spec.startsWith('@/')) return spec.slice(2)
  if (!spec.startsWith('.')) return null
  const at = ['apps', 'issue-radar-ee', ...file.split('/').slice(0, -1)]
  for (const part of spec.split('/')) {
    if (part === '..') at.pop()
    else if (part !== '.' && part !== '') at.push(part)
  }
  return at.join('/')
}

/** Every module a source text asks for: `from '…'`, `import '…'`, `import('…')`, `require('…')`. */
function specifiers(text: string): string[] {
  const code = text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/.*$/gm, '$1')
  const found = [
    ...code.matchAll(/\bfrom\s*['"]([^'"]+)['"]/g),
    ...code.matchAll(/\bimport\s*['"]([^'"]+)['"]/g),
    ...code.matchAll(/\b(?:import|require)\s*\(\s*['"`]([^'"`]+)['"`]/g),
  ]
  return found.map((m) => m[1])
}

/** Why *spec*, imported by *file*, may not be in a file of `ee/`; '' when it may. */
function refused(spec: string, file: string): string {
  if (/^react-router(-dom)?(\/|$)/.test(spec)) return "the host's router: import ./router"
  if (/^(react-redux|@reduxjs\/toolkit|redux)(\/|$)/.test(spec)) return 'a store of its own: the host store is not reachable from a bundle'
  const target = underSrc(spec, file)
  if (target === 'store' || target?.startsWith('store/')) return "the host's store: import ./store and ./chatSlice"
  return ''
}

describe('the host seams of ee/', () => {
  it('reads the files of ee/', () => {
    const names = Object.keys(SOURCES)
    expect(names.length).toBeGreaterThan(30)
    expect(names).toEqual(expect.arrayContaining(['ee/designSession.ts', 'ee/DesignCard.tsx', 'ee/router.tsx', 'ee/store.ts', 'ee/chatSlice.ts', 'ee/entry.tsx']))
  })

  it('no file of ee/ imports the host router, the host store or a store library', () => {
    // No file is excepted: the three stand-ins do not import what they stand in for either.
    const hits = Object.entries(SOURCES).flatMap(([file, text]) => specifiers(text)
      .map((spec) => ({ spec, why: refused(spec, file) }))
      .filter((h) => h.why)
      .map((h) => `${file} imports '${h.spec}' (${h.why})`))
    expect(hits).toEqual([])
  })

  it('finds each way of importing them, and lets the stand-ins and other host modules through', () => {
    const file = 'ee/x.ts'
    const bad = [
      "import { useNavigate } from 'react-router-dom'",
      "import { Link }\n  from \"react-router-dom\"",
      "import { useAppDispatch } from '../../../store'",
      "import { useAppDispatch } from '../../../store/index'",
      "import { switchSlot } from '../../../store/chatSlice'",
      "import type { RootState } from '@/store'",
      "export { createSlot } from '@/store/chatSlice'",
      "const m = await import('../../../store/chat/messages')",
      "import '../../../store/streamFlush'",
      "import { useSelector } from 'react-redux'",
      "const { configureStore } = require('@reduxjs/toolkit')",
    ]
    for (const line of bad) expect(specifiers(line).map((s) => refused(s, file)).filter(Boolean), line).toHaveLength(1)
    const good = [
      "import { useNavigate } from './router'",
      "import { useAppDispatch } from './store'",
      "import { createSlot } from './chatSlice'",
      "import { api } from '../../../api/client'",
      "import { Btn } from '../../../components/ui'",
      "import { useNavigate } from '@kirocrew/app-sdk'",
      "// import { useNavigate } from 'react-router-dom'",
      "/* the build swaps '../../../store' in the upstream files */",
    ]
    for (const line of good) expect(specifiers(line).map((s) => refused(s, file)).filter(Boolean), line).toEqual([])
  })
})

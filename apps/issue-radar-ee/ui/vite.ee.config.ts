/**
 * Issue Radar EE UI bundle. Built INSIDE a KiroCrew `website/` checkout of the
 * same version the fork was taken from, so the Issue Radar source's relative
 * imports of host modules (i18n, components/ui, api/client, ...) resolve to that
 * version's files and are bundled in. What the host already provides through its
 * import map stays external: react, react-dom, react-query, lucide, app-sdk.
 *
 *   KIROCREW_EE_OUT=/abs/out npx vite build -c vite.ee.config.ts
 */
import fs from 'node:fs'
import path from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const EXTERNAL = [
  '@tanstack/react-query', 'lucide-react', '@kirocrew/app-sdk', '@kirocrew/app-sdk/ui',
]

// React is NOT left external: CommonJS packages in the bundle `require('react')`,
// which an ESM bundle cannot resolve at runtime. Aliasing React to the host's own
// vendor stubs (public/vendor/*.mjs read window.__kirocrew_modules) bundles a few
// lines that hand back the HOST's React, so ESM imports and CJS requires alike get
// the one React instance hooks need.
const VENDOR = (f: string) => path.resolve(__dirname, 'public/vendor', f)
const REACT_ALIASES = [
  { find: /^react\/jsx-runtime$/, replacement: VENDOR('react-jsx-runtime.mjs') },
  { find: /^react\/jsx-dev-runtime$/, replacement: VENDOR('react-jsx-runtime.mjs') },
  { find: /^react-dom\/client$/, replacement: VENDOR('react-dom-client.mjs') },
  { find: /^react-dom$/, replacement: VENDOR('react-dom.mjs') },
  { find: /^react$/, replacement: VENDOR('react.mjs') },
]

/**
 * #624: THIRD-PARTY-NOTICES.txt in the built UI: every npm package whose code is in the bundle,
 * with its version, its licence and the text of its licence file, from node_modules as the
 * lockfile installed it. THIRD-PARTY-LICENSES.md at the repository root lists the same packages,
 * and tests/test_bundle.py fails when one is missing there.
 */
// A package that ships no licence file (review of !638): the MIT text its package.json names, with
// the author it names as the copyright holder. Any other licence with no file stops the build.
const MIT = `Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial
portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT
LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO
EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
USE OR OTHER DEALINGS IN THE SOFTWARE.`
function spdxText(meta: { author?: string | { name?: string } }, licence: string, dir: string): string {
  const author = typeof meta.author === 'string' ? meta.author.replace(/\s*[<(].*$/, '') : meta.author?.name
  if (licence !== 'MIT' || !author) {
    throw new Error(`third-party notices: ${dir} ships no licence file and names no MIT author to write one for`)
  }
  return `MIT License\n\nCopyright (c) ${author}\n\n${MIT}\n\n(The package ships no licence file: this is the MIT License its package.json names, with the author it names.)`
}
function thirdPartyNotices() {
  const pkgOf = (id: string): string | null => {
    const clean = id.replace(/^\0/, '').split('?')[0]
    const at = clean.lastIndexOf('/node_modules/')
    if (at < 0) return null
    const rest = clean.slice(at + '/node_modules/'.length).split('/')
    const name = rest[0].startsWith('@') ? rest.slice(0, 2).join('/') : rest[0]
    return clean.slice(0, at + '/node_modules/'.length) + name
  }
  return {
    name: 'ee-third-party-notices',
    generateBundle(_options: unknown, bundle: Record<string, { type: string; modules?: Record<string, unknown> }>) {
      const dirs = new Set<string>()
      for (const chunk of Object.values(bundle)) {
        for (const id of Object.keys(chunk.modules ?? {})) {
          const dir = pkgOf(id)
          if (dir) dirs.add(dir)
        }
      }
      const rows = [...dirs].map((dir) => {
        const meta = JSON.parse(fs.readFileSync(path.join(dir, 'package.json'), 'utf8'))
        const file = fs.readdirSync(dir).filter((f) => /^(licen[cs]e|copying)(\.|$|-)/i.test(f)).sort()[0]
        const licence = typeof meta.license === 'string' ? meta.license : meta.license?.type ?? 'UNKNOWN'
        const text = file ? fs.readFileSync(path.join(dir, file), 'utf8').trim() : spdxText(meta, licence, dir)
        return { name: String(meta.name), version: String(meta.version), licence, text }
      })
      const seen = new Set<string>()
      const unique = rows.filter((r) => !seen.has(`${r.name}@${r.version}`) && seen.add(`${r.name}@${r.version}`))
      unique.sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : a.version < b.version ? -1 : 1))
      const body = unique.length === 0 ? 'No third-party npm package is bundled here.\n' : unique.map((r) => `${r.name} ${r.version} ${r.licence}\n\n${r.text}\n`).join('\n' + '-'.repeat(72) + '\n\n')
      this.emitFile({ type: 'asset', fileName: 'THIRD-PARTY-NOTICES.txt', source: body })
    },
  }
}

function editionLanguagesStub() {
  const ID = 'virtual:kirocrew-edition-languages'
  return {
    name: 'ee-edition-languages-stub',
    enforce: 'pre' as const,
    resolveId: (id: string) => (id === ID ? '\0' + ID : null),
    load: (id: string) => (id === '\0' + ID ? 'export default []\n' : null),
  }
}

/**
 * The host seams a third-party bundle cannot share, swapped at BUILD time so the
 * forked source stays byte-identical to upstream (and upstream's tests, which mock
 * `react-router-dom` and the store, keep testing it unchanged):
 *
 *   react-router-dom        -> ee/router.tsx   (navigation via @kirocrew/app-sdk)
 *   src/store (index)       -> ee/store.ts     (a dispatch that runs the thunks below)
 *   src/store/chatSlice     -> ee/chatSlice.ts (the same REST calls the host thunks make)
 */
function hostSeamShims() {
  const EE = path.resolve(__dirname, 'src/apps/issue-radar-ee')
  const SHIM = path.join(EE, 'ee')
  const STORE = path.resolve(__dirname, 'src/store')
  const fromFork = (importer?: string) => !!importer && importer.startsWith(EE) && !importer.startsWith(SHIM)
  return {
    name: 'ee-host-seam-shims',
    enforce: 'pre' as const,
    resolveId(source: string, importer?: string) {
      // #664: `heic-to/csp` (LGPL-3.0, a ~3 MB WebAssembly HEIC converter) is pulled
      // in by the host's upload path, which no Issue Radar EE screen reaches. Swap it
      // for a stub so it never enters the bundle. The importer is a host module, so
      // this is matched before the fromFork gate.
      if (source === 'heic-to/csp' || source === 'heic-to') return path.join(SHIM, 'noImageConversion.ts')
      if (!fromFork(importer)) return null
      if (source === 'react-router-dom') return path.join(SHIM, 'router.tsx')
      if (!source.startsWith('.')) return null
      const target = path.resolve(path.dirname(importer as string), source)
      if (target === STORE || target === path.join(STORE, 'index')) return path.join(SHIM, 'store.ts')
      if (target === path.join(STORE, 'chatSlice')) return path.join(SHIM, 'chatSlice.ts')
      return null
    },
  }
}

/**
 * The build fails when the bundle would carry the host's router or the host's store.
 * Either means a module imported one where `hostSeamShims` does not swap it: a file
 * in `ee/` (which must import `./router`, `./store`, `./chatSlice` by name), a file of
 * the fork that reaches a store file the swap does not know, or a host module that
 * pulls one in. The page then throws on a real gateway ("useNavigate() may be used
 * only in the context of a <Router>") although every test passes, because tests mock
 * those modules.
 *
 * Looked at: every module of the build, used or not, imported statically or by
 * `import()`. The one store file let through is `src/store/instancesSlice.ts`: the
 * image viewer of the host's markdown renderer takes an action creator from it and
 * reads the store through a context it treats as optional. A worker's own build has
 * no plugins of this config and is not looked at; the app has no worker of its own.
 */
function refuseHostSeams() {
  const posix = (id: string) => id.split('?')[0].replace(/\\/g, '/')
  const SRC = posix(path.resolve(__dirname, 'src'))
  const ALLOWED = `${SRC}/store/instancesSlice.ts`
  const REFUSED = [
    { what: "the host's router", test: (id: string) => /\/node_modules\/react-router(-dom)?\//.test(id) },
    { what: "the host's store", test: (id: string) => id.startsWith(`${SRC}/store/`) && id !== ALLOWED },
  ]
  const refused = (id: string) => REFUSED.find((r) => r.test(posix(id)))
  return {
    name: 'ee-refuse-host-seams',
    buildEnd(this: {
      getModuleIds(): IterableIterator<string>
      getModuleInfo(id: string): { importers: readonly string[]; dynamicImporters: readonly string[] } | null
      error(message: string): never
    }) {
      const found: string[] = []
      for (const id of this.getModuleIds()) {
        const hit = refused(id)
        if (!hit) continue
        const info = this.getModuleInfo(id)
        // Named: the modules that bring it in, not the library's or the store's own files.
        const by = [...(info?.importers ?? []), ...(info?.dynamicImporters ?? [])].filter((i) => !refused(i))
        const all = [...(info?.importers ?? []), ...(info?.dynamicImporters ?? [])]
        if (by.length || !all.length) {
          found.push(`Error: ${hit.what}: ${path.relative(__dirname, id)} is imported by ${by.map((i) => path.relative(__dirname, i)).join(', ') || 'the build itself'}`)
        }
      }
      if (found.length) {
        this.error('Error: the EE bundle would carry a copy of a host module it cannot share:\n  ' + found.join('\n  ')
          + '\nError: a file of the app imports ./router, ./store and ./chatSlice of ee/ instead (ui/vite.ee.config.ts, hostSeamShims).')
      }
    },
  }
}

export default defineConfig({
  plugins: [react(), editionLanguagesStub(), hostSeamShims(), refuseHostSeams(), thirdPartyNotices()],
  publicDir: false,
  resolve: {
    alias: [
      ...REACT_ALIASES,
      { find: /^@\//, replacement: path.resolve(__dirname, './src') + '/' },
    ],
  },
  define: {
    __APP_VERSION__: JSON.stringify('ee'),
    'process.env.NODE_ENV': JSON.stringify('production'),
  },
  worker: { format: 'es' },
  build: {
    lib: {
      entry: path.resolve(__dirname, 'src/apps/issue-radar-ee/ee/entry.tsx'),
      formats: ['es'],
      fileName: () => 'index.mjs',
    },
    outDir: process.env.KIROCREW_EE_OUT || 'dist-ee',
    emptyOutDir: true,
    sourcemap: false,
    cssCodeSplit: false,
    rollupOptions: {
      external: (id: string) => EXTERNAL.includes(id),
      // The gateway serves an app UI file only up to 8 MiB (routes_static
      // `_UI_MAX_BYTES`), so the bundle is split: one chunk per npm package and
      // one for the host modules, each well under the cap.
      output: {
        chunkFileNames: 'chunks/[name]-[hash].mjs',
        manualChunks(id: string) {
          const nm = id.split('node_modules/')[1]
          if (nm) {
            const parts = nm.split('/')
            const pkgName = parts[0].startsWith('@') ? `${parts[0]}-${parts[1]}` : parts[0]
            // Grammars and themes are lazily imported one file each; grouping them
            // makes one 8+ MiB chunk the gateway will not serve.
            if (pkgName.startsWith('@shikijs')) return undefined
            return `npm-${pkgName.replace('@', '')}`
          }
          if (id.includes('/src/i18n/locales/')) return `i18n-${id.split('/').pop()?.replace('.json', '')}`
          if (id.includes('/src/apps/issue-radar-ee/')) return undefined
          return 'host'
        },
      },
    },
  },
})

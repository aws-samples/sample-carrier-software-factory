import fs from 'node:fs'
import path from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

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

export default defineConfig({
  plugins: [react(), thirdPartyNotices()],
  build: {
    lib: {
      entry: 'src/App.tsx',
      formats: ['es'],
      fileName: () => 'index.mjs',
    },
    outDir: 'dist', emptyOutDir: true,
    rollupOptions: {
      external: [
        'react', 'react-dom', 'react/jsx-runtime',
        '@kirocrew/app-sdk', '@kirocrew/app-sdk/ui', 'lucide-react',
      ],
    },
  },
})

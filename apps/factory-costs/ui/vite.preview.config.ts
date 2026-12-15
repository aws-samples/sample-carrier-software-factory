// Builds the local preview harness (preview/ -> preview/dist/), not the app bundle.
// The SDK imports resolve to stubs that serve dev/fixture.py output. FC_APP points
// at another App.tsx (e.g. an older revision) for before/after screenshots.
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'node:path'

export default defineConfig({
  root: resolve(__dirname, 'preview'),
  base: './',
  plugins: [react()],
  resolve: {
    alias: [
      { find: '@kirocrew/app-sdk/ui', replacement: resolve(__dirname, 'preview/ui-stub.tsx') },
      { find: '@kirocrew/app-sdk', replacement: resolve(__dirname, 'preview/sdk-stub.ts') },
      { find: 'fc-app', replacement: process.env.FC_APP || resolve(__dirname, 'src/App.tsx') },
    ],
  },
  build: { outDir: resolve(__dirname, 'preview/dist'), emptyOutDir: true },
})

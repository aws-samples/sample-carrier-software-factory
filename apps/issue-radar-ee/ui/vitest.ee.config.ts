/**
 * Vitest config for the Issue Radar EE frontend tests: the dashboard's own test
 * config, plus the one module the EE bundle takes from the host at runtime through
 * the import map -- `@kirocrew/app-sdk` -- resolved to the host source the import
 * map points at, so the upstream Issue Radar tests run unchanged against the fork.
 */
import path from 'node:path'
import { mergeConfig } from 'vite'
import base from './vite.config'

const config = mergeConfig(base, {
  // After the dashboard's own setup: the fork's English under the host's catalog,
  // as the bundle's entry lays it (issue-radar-ee/ee/forkEnglish.ts).
  // #142: and each test starts with no place in the address (ee/placeStore.setup.ts).
  test: { setupFiles: ['src/apps/issue-radar-ee/ee/forkEnglish.setup.ts', 'src/apps/issue-radar-ee/ee/placeStore.setup.ts'] },
  resolve: {
    alias: [
      { find: /^@kirocrew\/app-sdk$/, replacement: path.resolve(__dirname, 'src/app-sdk/index.ts') },
    ],
  },
})
// Only the tests port-tests.sh stages: the ported upstream ones and the fork's own. The
// full run names the same set; `vitest related` (a merge request, port-tests.sh) then
// builds the import graph of these files only, not of every dashboard test (2 min).
// Set after the merge: mergeConfig would append to the dashboard's list.
config.test = {
  ...config.test,
  include: ['src/test/ee-*.test.{ts,tsx}', 'src/test/eeown-*.test.tsx', 'src/apps/issue-radar-ee/**/*.test.{ts,tsx}'],
}
export default config

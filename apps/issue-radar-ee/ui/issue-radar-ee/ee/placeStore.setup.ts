// Test setup (ui/vitest.ee.config.ts), EE (#142): each test starts with no place in the
// address and none in `placeStore`, as a page load does. Both are module- and
// window-wide, so a place one test opened (a Graph focus, the Lanes tab, the set-up
// page) would otherwise be where the next test starts.
import { afterEach } from 'vitest'

import { resetPlaceParts } from './placeStore'

afterEach(() => {
  resetPlaceParts()
  if (typeof window !== 'undefined' && window.location.hash) {
    window.history.replaceState(null, '', window.location.pathname + window.location.search)
  }
})

/**
 * EE (#539): the address that opens one step's last runs on the Setup page.
 *
 *   /apps/issue-radar-ee?runs=<binding>.<step>#/setup
 *
 * The factory's chat reads a step's runs itself (`ee-gateway runs <binding> <step>`); it gives
 * the person this address only when the door refuses. `#/setup` opens the Setup page, and the
 * steps panel opens the "Last runs" of that step and brings it into view. The words are read
 * once and taken out of the address, so a reload does not open the runs again. Nothing here is
 * a secret.
 */

export interface RunsLink { binding: string; step: string }

/** A binding id as the gateway writes it, a dot, and a step name (the step is its role). */
const RUNS = /^([a-z0-9][a-z0-9-]{0,62})\.(merger|triager)$/

let waiting: RunsLink | null = null
let readFrom: string | null = null

/** Read the address once: the word is taken out of it. Safe to run twice. */
export function readRunsLink(): RunsLink | null {
  const search = window.location.search
  if (readFrom === search) return waiting
  readFrom = search
  const params = new URLSearchParams(search)
  const value = params.get('runs')
  if (value === null) return waiting
  const m = RUNS.exec(value.trim())
  waiting = m ? { binding: m[1], step: m[2] } : null
  const url = new URL(window.location.href)
  url.searchParams.delete('runs')
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
  readFrom = window.location.search
  return waiting
}

/** For the row of one step of one binding: whether the address asked for its runs, once. */
export function takeRunsLinkFor(binding: string, step: string): boolean {
  const link = readRunsLink()
  if (!link || link.binding !== binding || link.step !== step) return false
  waiting = null
  return true
}

/** For tests: forget what was read. */
export function resetRunsLink() { waiting = null; readFrom = null }

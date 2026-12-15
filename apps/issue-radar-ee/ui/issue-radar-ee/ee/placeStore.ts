/**
 * EE (#142): the parts of a place that live in one component instead of the app's
 * context: the Graph's focus view, the Pipeline's tab, the crew dialog, the connect
 * dialog, the merger preview, the Needs-you list. Each of those
 * components keeps its value here instead of in its own `useState` (one line each),
 * so `PlaceInAddress` can write it into the address and set it from the address.
 */
import { useCallback, useSyncExternalStore } from 'react'

export interface PlaceParts {
  /** Graph: the focus view on this issue; null for the frontier. */
  graphFocus: number | null
  /** Pipeline: the Lanes tab; null until the page picks its default. */
  pipelineLanes: boolean | null
  /** The crew dialog: a new crew, or the crew being edited. */
  crewDialog: { kind: 'new' } | { kind: 'edit'; id: string } | null
  /** The "Connect a repository" dialog. */
  connect: boolean
  /** The preview of the factory's merger plan on a repository's settings (#708). */
  merger: boolean
  /** The Overview's Needs-you list asked for (scrolled to). */
  needsYou: boolean
}

const INITIAL: PlaceParts = {
  graphFocus: null, pipelineLanes: null, crewDialog: null, connect: false, merger: false, needsYou: false,
}

let parts: PlaceParts = { ...INITIAL }
const listeners = new Set<() => void>()

export function getPlaceParts(): PlaceParts { return parts }

export function setPlaceParts(patch: Partial<PlaceParts>): void {
  let changed = false
  for (const key of Object.keys(patch) as (keyof PlaceParts)[]) {
    if (JSON.stringify(parts[key]) !== JSON.stringify(patch[key])) changed = true
  }
  if (!changed) return
  parts = { ...parts, ...patch }
  listeners.forEach((l) => l())
}

export function subscribePlaceParts(listener: () => void): () => void {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

/** For a test: back to the start. */
export function resetPlaceParts(): void { parts = { ...INITIAL }; listeners.forEach((l) => l()) }

/** One part as `[value, set]`, the shape of the `useState` it replaces. */
export function usePlacePart<K extends keyof PlaceParts>(key: K): [PlaceParts[K], (v: PlaceParts[K]) => void] {
  const value = useSyncExternalStore(subscribePlaceParts, () => parts[key], () => parts[key])
  const set = useCallback((v: PlaceParts[K]) => setPlaceParts({ [key]: v } as Partial<PlaceParts>), [key])
  return [value, set]
}

/** The whole store, for `PlaceInAddress`. */
export function usePlaceParts(): PlaceParts {
  return useSyncExternalStore(subscribePlaceParts, getPlaceParts, getPlaceParts)
}

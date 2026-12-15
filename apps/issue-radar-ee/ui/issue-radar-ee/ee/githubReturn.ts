/**
 * EE: the way back from github.com. The gateway's return route sends the browser
 * to this app with `?apps=ignored` or `?apps=failed`, and with `&binding=<id>`
 * when it knows which repository the return was for. That is a full page load.
 *
 * The two words are read once and taken out of the address. With a repository
 * that is connected here, the shell opens that repository's settings and its
 * setup block says the outcome above the pass; otherwise the shell says it, with
 * what is known about why there is no repository. Nothing of this is a secret,
 * and nothing but the view to open is kept in the browser's storage.
 */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { patchUiState, saveActiveRepo } from '../lib/format'
import type { ActiveRepo } from '../lib/types'
import { repoSetupApi, REPOS_STATE_KEY, stateOf } from './repoSetupApi'

export type ReturnWord = 'ignored' | 'failed'
/** Why the shell says it: the return names no repository; its repository is not connected here; that could not be read. */
export type ReturnWhere = 'unnamed' | 'gone' | 'unread'
interface Return { word: ReturnWord; binding: string | null }

/** The return of this page load that the shell has not routed yet. */
let waiting: Return | null = null
/** A return the shell routed to the block of one repository; only that block takes it. */
let forBlock: { word: ReturnWord; binding: string } | null = null
let readFrom: string | null = null
/** What the shell took from the address, and whether it has routed it: a shell mounted again routes nothing twice. */
let shellGot: Return | null | undefined
let routed = false
/** A shell is there to route returns; without one (a block on its own) the block takes a return for its repository. */
let shell = false

/** Read the address once: the words are taken out of it, so a reload does not say them again. Safe to run twice. */
function read(): Return | null {
  const search = window.location.search
  if (readFrom === search) return waiting
  readFrom = search
  const params = new URLSearchParams(search)
  const word = params.get('apps')
  if (word !== 'ignored' && word !== 'failed') return waiting
  waiting = { word, binding: params.get('binding') || null }
  const url = new URL(window.location.href)
  url.searchParams.delete('apps')
  url.searchParams.delete('binding')
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
  readFrom = window.location.search
  return waiting
}

/** The word for the block of *binding*, once. Null for another repository's return. */
export function takeReturnFor(binding: string): ReturnWord | null {
  if (forBlock) {
    if (forBlock.binding !== binding) return null
    const { word } = forBlock
    forBlock = null
    return word
  }
  // Under a shell, only what it routed here. On its own, the block says a return that names its repository.
  if (shell) return null
  const got = read()
  if (!got || got.binding !== binding) return null
  waiting = null
  return got.word
}

/** For tests: forget what was read. */
export function resetGithubReturn() { waiting = null; forBlock = null; readFrom = null; shell = false; shellGot = undefined; routed = false }

/**
 * For the shell, before the workspace is mounted. `pending`: the repository of the
 * return is being looked up, so the workspace waits and then opens on its settings.
 * `said`: a return the shell says itself, until `dismiss`.
 *
 * *repos*: the connected repositories; undefined while they are read, null when
 * they could not be read.
 */
export function useGithubReturn(repos: readonly ActiveRepo[] | null | undefined): {
  pending: boolean; said: { word: ReturnWord; where: ReturnWhere } | null; dismiss: () => void
} {
  // Taken from the address once (a render may run twice), and not again by a shell mounted later in the same page load.
  const [got] = useState(() => {
    shell = true
    if (routed) return null
    if (shellGot === undefined) { shellGot = read(); waiting = null }
    return shellGot
  })
  useEffect(() => { if (got && !got.binding) routed = true }, [got])
  const [settled, setSettled] = useState(!got?.binding)
  const [said, setSaid] = useState<{ word: ReturnWord; where: ReturnWhere } | null>(got && !got.binding ? { word: got.word, where: 'unnamed' } : null)
  // The same query (and cache entry) the setup block reads.
  const states = useQuery({ queryKey: REPOS_STATE_KEY, queryFn: () => repoSetupApi.state(), retry: false, enabled: !settled })
  useEffect(() => {
    if (settled || !got?.binding || repos === undefined || states.isLoading) return
    const repo = states.data && repos ? repos.find((r) => stateOf(states.data.repos, r)?.binding === got.binding) : undefined
    if (repo) {
      // Where the workspace opens: this repository's settings, where its setup block is. The block says the
      // outcome. Only the view is set: what the person searched for and selected stays.
      saveActiveRepo(repo)
      patchUiState({ mainView: 'settings', settingsTarget: { ...repo, kind: 'repo' } })
      forBlock = { word: got.word, binding: got.binding }
    } else {
      // "Not connected here" only when both lists were read and it is in neither.
      setSaid({ word: got.word, where: states.data && repos ? 'gone' : 'unread' })
    }
    routed = true
    setSettled(true)
  }, [settled, repos, states.isLoading, states.data, got])
  return { pending: !settled, said, dismiss: () => setSaid(null) }
}

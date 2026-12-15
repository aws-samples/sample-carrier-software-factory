/**
 * EE (#79): the address that opens the accounts of one repository.
 *
 *   /apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>[&host=<code host>]
 *   /apps/issue-radar-ee?setup=app-account&repo=<owner>/<name>[&host=<code host>]
 *
 * #517: `app-account` brings the "App account (automation)" row of "Merging and
 * triage" into view instead (the setup check, the Overview's notice and Factory Costs
 * give this address for a repository without an app account on this gateway).
 *
 * The factory's agent gives the person this address (design #24, step 14). The
 * workspace opens on that repository's settings, and its setup block brings the
 * accounts line into view: on GitLab the line with "Create the accounts for me",
 * on GitHub the pass that creates the GitHub Apps, with its one button. The pass
 * is not started by the address itself: its start opens a tab for github.com,
 * which a browser allows only in the person's click.
 *
 * The words are read once and taken out of the address, so a reload does not
 * open the line again. `host` is needed only when two connected repositories on
 * different code hosts share the path. Nothing here is a secret, and nothing but
 * the view to open is kept in the browser's storage.
 */
import { useEffect, useState } from 'react'

import { patchUiState, saveActiveRepo } from '../lib/format'
import { repoScopeKey } from '../lib/links'
import type { ActiveRepo } from '../lib/types'

/** Why the shell says it: no repository connected here has that path, or more than one has. */
export type LinkWhere = 'gone' | 'many' | 'unread'
/** What the link opens on the repository's settings: the accounts line, or the app-account row (#517). */
export type LinkTo = 'accounts' | 'app-account'
export interface AccountsLink { repo: string; host: string | null; to?: LinkTo }

let waiting: AccountsLink | null = null
let readFrom: string | null = null
/** The block the shell routed the link to, by its repository's scope key; only that block takes it. */
let forBlock: string | null = null
let forBlockTo: LinkTo = 'accounts'
let shellGot: AccountsLink | null | undefined
let routed = false

/** `group/sub/name`: a path with an owner and a name, nothing else. */
const PATH = /^[\w.-]+(?:\/[\w.-]+)+$/

/** Read the address once: the words are taken out of it. Safe to run twice. */
export function readAccountsLink(): AccountsLink | null {
  const search = window.location.search
  if (readFrom === search) return waiting
  readFrom = search
  const params = new URLSearchParams(search)
  const to = params.get('setup')
  if (to !== 'accounts' && to !== 'app-account') return waiting
  const repo = (params.get('repo') ?? '').trim().replace(/^\/+|\/+$/g, '')
  const host = (params.get('host') ?? '').trim().toLowerCase() || null
  waiting = PATH.test(repo) ? { repo, host, to } : { repo: '', host, to }
  const url = new URL(window.location.href)
  for (const k of ['setup', 'repo', 'host']) url.searchParams.delete(k)
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
  readFrom = window.location.search
  return waiting
}

/** The connected repositories the link names: by path, and by code host when it gives one. */
export function reposOf(link: AccountsLink, repos: readonly ActiveRepo[]): ActiveRepo[] {
  if (!link.repo) return []
  const want = link.repo.toLowerCase()
  return repos.filter((r) => `${r.owner}/${r.repo}`.toLowerCase() === want
    && (!link.host || (r.host || (r.provider === 'gitlab' ? 'gitlab.com' : 'github.com')).toLowerCase() === link.host))
}

/** For the block of *repo*: what the shell sent the link to it for, once; false when it did not. */
export function takeAccountsLinkFor(repo: ActiveRepo): false | LinkTo {
  if (forBlock === null || forBlock !== repoScopeKey(repo)) return false
  forBlock = null
  return forBlockTo
}

/** For tests: forget what was read. */
export function resetAccountsLink() { waiting = null; readFrom = null; forBlock = null; forBlockTo = 'accounts'; shellGot = undefined; routed = false }

/**
 * For the shell, before the workspace is mounted. `pending`: the connected
 * repositories are being read, so the workspace waits and then opens on the
 * settings of the one the link names. `said`: a link the shell says itself.
 *
 * *repos*: the connected repositories; undefined while they are read, null when
 * they could not be read.
 */
export function useAccountsLink(repos: readonly ActiveRepo[] | null | undefined): {
  pending: boolean; said: { repo: string; where: LinkWhere } | null; dismiss: () => void
} {
  const [got] = useState(() => {
    if (routed) return null
    if (shellGot === undefined) { shellGot = readAccountsLink(); waiting = null }
    return shellGot
  })
  const [settled, setSettled] = useState(!got)
  const [said, setSaid] = useState<{ repo: string; where: LinkWhere } | null>(null)
  useEffect(() => {
    if (settled || !got || repos === undefined) return
    const hit = repos ? reposOf(got, repos) : []
    if (hit.length === 1) {
      const repo = hit[0]
      // Where the workspace opens: this repository's settings, where its setup block is.
      saveActiveRepo(repo)
      patchUiState({ mainView: 'settings', settingsTarget: { ...repo, kind: 'repo' } })
      forBlock = repoScopeKey(repo)
      forBlockTo = got.to ?? 'accounts'
    } else {
      setSaid({ repo: got.repo, where: repos === null ? 'unread' : hit.length ? 'many' : 'gone' })
    }
    routed = true
    setSettled(true)
  }, [settled, repos, got])
  return { pending: !settled, said, dismiss: () => setSaid(null) }
}

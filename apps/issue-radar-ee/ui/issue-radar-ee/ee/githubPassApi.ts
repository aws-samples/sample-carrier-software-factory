/**
 * EE: the pass that creates a repository's GitHub Apps, one after another. This
 * file is the only place that names its routes, so a change of the route contract
 * is a change here.
 *
 *   GET  /accounts/github/pass?binding=   where the pass stands (polled while an App waits)
 *   POST /accounts/github/pass            start or go on: the form to send to github.com for the next App
 *   POST /accounts/github/pass/forget     drop what the gateway keeps about one App that is not in use
 *   GET  /accounts/github/form?binding=   the gateway's own page with the form for github.com (opened in a tab)
 *
 * No request and no answer carries a key, a code or a token: GitHub sends the
 * browser to the gateway, which stores the App's key itself.
 *
 * This page sends nothing to github.com. The dashboard may send a form only to
 * the gateway (its Content-Security-Policy says `form-action 'self'`), and an
 * empty tab a page opens inherits that rule, so a form sent from such a tab is
 * dropped by the browser without a word. The form is therefore on a page of the
 * gateway's own, which may send it to github.com: this page opens that page in
 * the new tab, and the person presses its one button.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'

import { setupCall, SetupApiError } from '../api'
import { takeReturnFor } from './githubReturn'

export type PassAppState =
  | 'todo' | 'not_finished' | 'waiting_install' | 'waiting_owner'
  | 'refused_all_repos' | 'refused_other_repo' | 'ready' | 'key_lost'

export interface PassApp {
  role: 'automation' | 'triager' | 'merger' | 'crew'
  crew?: { id: string; name: string }
  /** The App's name on GitHub. */
  name: string
  /** What the App may do, as one line. */
  permissions: string
  state: PassAppState
  /** `<slug>[bot]`, once the App exists. */
  login?: string
  /** The App's install page on GitHub. */
  install_url?: string
  /** The App's settings page on GitHub, where it can be deleted. */
  settings_url?: string
  /** With `refused_other_repo`: where it is installed. */
  other_repos?: string[]
  /** With `key_lost`: why the App cannot be used here. */
  problem?: string
  /** With `key_lost`: the owner's list of Apps on GitHub, where the App is found also when which one it is is not known. */
  apps_url?: string
  at?: string
}

export interface GithubPass {
  binding: string
  created: number
  total: number
  apps: PassApp[]
  /** In the answer of a start only, while an App is still to be created. */
  next?: { action: string; manifest: string; state: string }
}

export const githubPassApi = {
  read: (binding: string) => setupCall<GithubPass>('GET', `/accounts/github/pass?binding=${encodeURIComponent(binding)}`),
  /** `origin` is the address this page is open at: GitHub sends the browser back to it. */
  start: (binding: string, origin: string) => setupCall<GithubPass>('POST', '/accounts/github/pass', { binding, origin }),
  forget: (binding: string, who: { role: string } | { crew: string }) =>
    setupCall<GithubPass>('POST', '/accounts/github/pass/forget', { binding, ...who }),
}

/** One row of the pass: a role, or a crew by its id. */
export const passKey = (a: Pick<PassApp, 'role' | 'crew'>) => (a.crew ? `crew:${a.crew.id}` : a.role)
/** What `forget` is told. */
export const passWho = (a: Pick<PassApp, 'role' | 'crew'>) => (a.crew ? { crew: a.crew.id } : { role: a.role })

/** The gateway's page that carries the form of the App that is next. Only the binding is in its address. */
export const formPageUrl = (binding: string) =>
  `/api/apps/issue-radar-ee/accounts/github/form?binding=${encodeURIComponent(binding)}`

/** A lost key whose own sentence already says what to do: which App was made is not known. */
export const exchangeLost = (a: Pick<PassApp, 'problem'>) => a.problem === 'exchange_failed' || a.problem === 'exchange_refused'

/** A lost key that comes right by itself once the cause is gone on GitHub. */
export const healsByItself = (a: Pick<PassApp, 'state' | 'problem'>) =>
  a.state === 'key_lost' && (a.problem === 'app_refused' || a.problem === 'permissions_differ')

const FAST = 3000
const SLOW = 10_000
/** How long after a form went out the page looks often for its App, and how long at all (GitHub's hour). */
const SOON_MS = 120_000
const FORM_MS = 3_600_000

/**
 * When to ask again, or false. Often while the person is on github.com for an App
 * (its install, or a form that just went out); slowly while only someone else or a
 * setting on GitHub can move it; not at all when nothing can change there.
 */
export function pollEvery(apps: readonly PassApp[], startedAt: number | null, now = Date.now()): number | false {
  const out = startedAt !== null && apps.some((a) => a.state === 'todo' || a.state === 'not_finished') ? now - startedAt : null
  if (apps.some((a) => a.state === 'waiting_install') || (out !== null && out < SOON_MS)) return FAST
  const slow = apps.some((a) => a.state === 'waiting_owner' || a.state === 'refused_all_repos' || a.state === 'refused_other_repo' || healsByItself(a))
  return slow || (out !== null && out < FORM_MS) ? SLOW : false
}

/**
 * #586: this page runs in the Kiro Crew desktop app. Its window-open handler sends a link
 * to the person's own browser and gives the page no tab, so the pass (tied by a cookie to
 * the browser it starts in) is handed to that browser instead. Read when asked, not at load.
 */
export function inDesktopApp(): boolean {
  return !!(window as unknown as { kirocrew?: { isElectron?: unknown } }).kirocrew?.isElectron
}

/** #586: this page's address for the accounts line of one repository (ee/setupLink.ts reads it). */
export function accountsPageUrl(owner: string, repo: string, host?: string | null): string {
  const url = new URL(window.location.pathname, window.location.origin)
  url.searchParams.set('setup', 'accounts')
  url.searchParams.set('repo', `${owner}/${repo}`)
  // Two connected repositories on two code hosts may share the path: the host says which.
  if (host) url.searchParams.set('host', host)
  return url.toString()
}

export interface PassRun {
  /** The pass, or undefined while it is read, on a gateway without the route, or for a repository that has none. */
  data: GithubPass | undefined
  loading: boolean
  /** The last read failed; what is shown is the read before it. */
  stale: boolean
  /** A start is on its way to the gateway. */
  busy: boolean
  /** Why the last start or forget did nothing, and which of the two it was. */
  error: SetupApiError | Error | null
  errorFrom: 'start' | 'forget' | null
  /** The gateway's form page was opened in a tab from this page since it was opened. */
  started: boolean
  /** #531: the Apps (by `passKey`) whose form this page opened in a tab; a line says a form is out only for these. */
  opened: ReadonlySet<string>
  /** Ask the gateway to start the next App and open the gateway's form page for it in a new tab. */
  start: () => void
  forget: (app: PassApp) => void
  /** #586: the pass was handed to the person's browser: read it again until its Apps are there. */
  handOff: () => void
  /** The App a forget is on its way for, by `passKey`. */
  forgetting: string | null
  /** How the gateway ended a return from github.com that brought the browser to this page: `ignored` or `failed`. */
  returned: string | null
}

/** How the gateway ended a return from github.com for this repository (`githubReturn.ts`); said by its block, once. */
function useReturnWord(binding: string | null | undefined): string | null {
  // Kept with its repository: a block that is given another repository does not say it there.
  const [got, setGot] = useState<{ binding: string; word: string } | null>(null)
  useEffect(() => {
    if (!binding) return
    const word = takeReturnFor(binding)
    if (word) setGot({ binding, word })
  }, [binding])
  return got && got.binding === binding ? got.word : null
}

/**
 * The pass of one repository. *onReady* runs once each time another App became the
 * role's account, so the block reads its lines again.
 */
export function useGithubPass(binding: string | null | undefined, enabled: boolean, onReady: () => unknown): PassRun {
  const qc = useQueryClient()
  const key = ['issue-radar-ee', 'setup', 'github-pass', binding ?? ''] as const
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [opened, setOpened] = useState<ReadonlySet<string>>(() => new Set())
  const [error, setError] = useState<PassRun['error']>(null)
  const [errorFrom, setErrorFrom] = useState<PassRun['errorFrom']>(null)
  const returned = useReturnWord(enabled ? binding : null)
  const q = useQuery({
    queryKey: key, queryFn: () => githubPassApi.read(binding ?? ''),
    enabled: enabled && !!binding, retry: false,
    // #586: back from the browser the pass was handed to, the line reads it again at once.
    refetchOnWindowFocus: 'always',
    refetchInterval: (query) => {
      // A gateway without the route, or a repository it has no pass for: never asked again.
      if (!query.state.data) return false
      const every = pollEvery(query.state.data.apps ?? [], startedAt)
      // A read that failed is tried again, slowly, while there is something to wait for.
      return every && query.state.status === 'error' ? SLOW : every
    },
  })
  const ready = (q.data?.apps ?? []).filter((a) => a.state === 'ready').length
  const seen = useRef<number | null>(null)
  useEffect(() => {
    if (!q.data) return
    if (seen.current !== null && ready > seen.current) void onReady()
    seen.current = ready
  // eslint-disable-next-line react-hooks/exhaustive-deps -- runs on the count alone
  }, [ready, !!q.data])

  // Never kept: `next` (its address carries the one-time state) is not used by this page and is dropped.
  const write = (pass: GithubPass) => { qc.setQueryData(key, { ...pass, next: undefined }) }
  // The tab opened in the click; a ref, so no cache holds a handle on it. One start at a time.
  const tabRef = useRef<Window | null>(null)
  const starting = useRef(false)
  const begin = useMutation({
    mutationFn: async () => {
      const tab = tabRef.current
      tabRef.current = null
      // Checked before the gateway is asked: a start hands out a form, and there would be no tab to show it in.
      if (!tab) throw new Error('popup_blocked')
      // The page that loads in the tab gets no handle on this one.
      tab.opener = null
      let sent = false
      try {
        const pass = await githubPassApi.start(binding ?? '', window.location.origin)
        if (pass.next) {
          if (tab.closed) throw new Error('tab_closed')
          // The gateway's form page, never a form of this page's own: see the head of this file.
          tab.location.replace(formPageUrl(binding ?? ''))
          sent = true
        }
        return { pass: { ...pass, next: undefined } as GithubPass, sent }
      } finally {
        if (!sent) tab.close()
      }
    },
    onMutate: () => setError(null),
    onSuccess: ({ pass, sent }) => {
      write(pass)
      if (!sent) return
      setStartedAt(Date.now())
      // The App the form was for: the one that reads "not_finished" from that moment (else the first to create).
      const apps = pass.apps ?? []
      const forApp = apps.find((a) => a.state === 'not_finished') ?? apps.find((a) => a.state === 'todo')
      if (forApp) setOpened((was) => new Set([...was, passKey(forApp)]))
    },
    onError: (e) => { setError(e as Error); setErrorFrom('start') },
    onSettled: () => { starting.current = false },
  })
  const drop = useMutation({
    mutationFn: (app: PassApp) => githubPassApi.forget(binding ?? '', passWho(app)),
    onMutate: () => setError(null),
    onSuccess: write,
    // A refusal means the list here is not what the gateway has: read it again.
    onError: (e) => { setError(e as Error); setErrorFrom('forget'); void qc.invalidateQueries({ queryKey: key }) },
  })
  return {
    data: q.data, loading: q.isLoading, stale: q.isError && !!q.data, busy: begin.isPending, error, errorFrom: error ? errorFrom : null, started: startedAt !== null, opened, returned,
    start: () => {
      if (starting.current || !binding) return
      starting.current = true
      // The tab is opened inside the click, before the gateway answers: a browser lets
      // a page open a tab only then. It shows nothing until the gateway's form page loads in it.
      tabRef.current = window.open('', '_blank')
      begin.mutate()
    },
    forget: (app) => { if (!drop.isPending && binding) drop.mutate(app) },
    // The browser starts the pass: from now on this page waits for a form as if it had opened one.
    handOff: () => { setStartedAt(Date.now()); void qc.invalidateQueries({ queryKey: key }) },
    forgetting: drop.isPending && drop.variables ? passKey(drop.variables) : null,
  }
}

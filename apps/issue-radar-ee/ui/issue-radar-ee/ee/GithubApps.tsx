/**
 * EE: the accounts line of a GitHub repository in the setup block: the pass that
 * creates its GitHub Apps one after another (accounts mockup, views C1 to C4).
 *
 * The person presses two buttons on github.com per App, Create and then Install;
 * everything else is the gateway's. This file draws where the pass stands and
 * offers the one next step. It never sees a key: GitHub hands it to the gateway.
 * What it shows is what the route says, no more: an App is "set" when the route
 * says the role has its account, and nothing here guesses how it got there.
 */
import { CheckCircle2, Circle, CircleAlert, CircleDashed, ExternalLink, RefreshCw } from 'lucide-react'
import type { ReactNode } from 'react'

import { Badge, Btn } from '../../../components/ui'
import { SetupApiError } from '../api'
import { accountsPageUrl, exchangeLost, healsByItself, inDesktopApp, passKey, type PassApp, type PassAppState, type PassRun } from './githubPassApi'
import { GITHUB_PASS, githubPassTitle, keyLostCopy, passAppLabel, passErrorCopy } from './setupCopy'

const ICON: Record<PassAppState, { Icon: typeof Circle; tone: string; word: string }> = {
  todo: { Icon: Circle, tone: 'text-muted', word: 'To do' },
  not_finished: { Icon: RefreshCw, tone: 'text-muted', word: 'Waiting for GitHub' },
  waiting_install: { Icon: RefreshCw, tone: 'text-accent', word: 'Waiting for the install' },
  waiting_owner: { Icon: CircleDashed, tone: 'text-muted', word: 'Waiting for an owner' },
  refused_all_repos: { Icon: CircleAlert, tone: 'text-danger', word: 'Problem' },
  refused_other_repo: { Icon: CircleAlert, tone: 'text-danger', word: 'Problem' },
  ready: { Icon: CheckCircle2, tone: 'text-ok', word: 'Done' },
  key_lost: { Icon: CircleAlert, tone: 'text-danger', word: 'Problem' },
}
const REFUSED: PassAppState[] = ['refused_all_repos', 'refused_other_repo']

/** An address the gateway gave for github.com, or nothing: no other place is linked from here. */
export function githubUrl(url: string | undefined): string | undefined {
  try {
    const u = new URL(url ?? '')
    return u.protocol === 'https:' && u.hostname === 'github.com' ? u.href : undefined
  } catch { return undefined }
}

const NEW_TAB = <><ExternalLink size={12} aria-hidden="true" /><span className="sr-only"> {GITHUB_PASS.newTab}</span></>
const LINK_BTN = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all'
/** A link to github.com that looks like the block's buttons; opens in a new tab that gets no handle on this page. */
function GithubLink({ href, primary, children, testId, about }: { href: string; primary?: boolean; children: string; testId?: string; about?: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" data-testid={testId}
      aria-label={about ? `${children}: ${about} ${GITHUB_PASS.newTab}` : undefined}
      className={`${LINK_BTN} ${primary ? 'bg-accent text-accent-fg border-accent' : 'border-border bg-transparent text-text'}`}>
      {children}{NEW_TAB}
    </a>
  )
}

/** #586: the desktop app's one way into the pass: this repository's accounts line in the person's browser. */
function InBrowserLink({ href, onOpen }: { href: string; onOpen: () => void }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" onClick={onOpen} data-testid="ee-gh-in-browser"
      className={`${LINK_BTN} bg-accent text-accent-fg border-accent`}>
      {GITHUB_PASS.inBrowserButton} <span className="text-[12px] opacity-80">{GITHUB_PASS.opensBrowser}</span>
    </a>
  )
}

/** A sentence whose odd parts are what to press or pick on GitHub. */
const steps = (parts: readonly string[]) => parts.map((p, i) => (i % 2 ? <b key={i} className="font-medium text-text-strong">{p}</b> : p))

function AppRow({ app, untouched, started, owner, repo, project, primaryChange, forgetting, onForget }: {
  app: PassApp; untouched: boolean; started: boolean; owner: string; repo: string; project: string; primaryChange: boolean; forgetting: boolean; onForget: () => void
}) {
  // An App whose turn has not come, once the pass is under way: the dashed circle of "next".
  const { Icon, tone, word } = app.state === 'todo' && !untouched ? { ...ICON.todo, Icon: CircleDashed } : ICON[app.state] ?? ICON.todo
  const install = githubUrl(app.install_url)
  const settings = githubUrl(app.settings_url)
  const list = githubUrl(app.apps_url)
  const many = (app.other_repos ?? []).length > 1
  let text: ReactNode
  let action: ReactNode = null
  switch (app.state) {
    case 'ready':
      text = GITHUB_PASS.ready(app.login)
      break
    case 'waiting_install':
      text = <>{GITHUB_PASS.waitingInstall(app.name, project)} {steps(GITHUB_PASS.waitingInstallHow(repo))}</>
      break
    case 'waiting_owner':
      text = <>{GITHUB_PASS.waitingOwner(owner, app.name)} {GITHUB_PASS.waitingOwnerHow}</>
      break
    case 'refused_all_repos':
      text = <><span className="text-danger">{GITHUB_PASS.refusedAll(owner)}</span> {steps(GITHUB_PASS.refusedAllHow(repo))}</>
      break
    case 'refused_other_repo':
      text = <><span className="text-danger">{GITHUB_PASS.refusedOther(app.other_repos ?? [])}</span> {steps(GITHUB_PASS.refusedOtherHow(repo, many))}</>
      break
    case 'key_lost':
      text = <><span className="text-danger">{keyLostCopy(app.problem, app.name)}</span>{exchangeLost(app) ? null : <> {healsByItself(app) ? GITHUB_PASS.keyLostHeals : GITHUB_PASS.keyLostHow}</>}</>
      action = (
        <>
          {settings ? <GithubLink href={settings} testId={`ee-gh-open-${passKey(app)}`} about={app.name}>{GITHUB_PASS.openApp}</GithubLink>
            // Which App it is is not known: the owner's list of Apps is where it is found.
            : list ? <GithubLink href={list} testId={`ee-gh-list-${passKey(app)}`} about={app.name}>{GITHUB_PASS.openApps}</GithubLink> : null}
          <Btn onClick={onForget} disabled={forgetting} aria-label={`${GITHUB_PASS.deleted}: ${app.name}`} data-testid={`ee-gh-forget-${passKey(app)}`}>
            {forgetting ? GITHUB_PASS.forgetting : GITHUB_PASS.deleted}
          </Btn>
        </>
      )
      break
    case 'not_finished':
      text = GITHUB_PASS.notFinished(started)
      break
    default:
      text = untouched ? app.permissions : GITHUB_PASS.next(app.permissions)
  }
  // #687: the one wide right of an App, said where its permissions are listed.
  const workflows = (app.role === 'merger' || app.role === 'crew') && /Workflows/.test(app.permissions) && app.state === 'todo'
    ? GITHUB_PASS.workflowsWhy(app.role) : null
  if (REFUSED.includes(app.state) && install) {
    action = <GithubLink href={install} primary={primaryChange} testId={`ee-gh-change-${passKey(app)}`} about={app.name}>{GITHUB_PASS.changeButton}</GithubLink>
  }
  return (
    <div className="rounded-md border border-border bg-bg-elevated px-3 py-2 text-[13px] max-w-2xl" data-testid={`ee-gh-app-${passKey(app)}`} data-state={app.state}>
      <div className="flex flex-wrap items-start gap-2">
        <Icon size={14} className={`mt-[3px] shrink-0 ${tone}`} aria-hidden="true" />
        <span className="sr-only">{word}:</span>
        <div className="flex-1 min-w-[200px]">
          <div><span className="font-medium text-text-strong">{passAppLabel(app)}</span> <span className="font-mono text-[12px] text-text">{app.name}</span></div>
          <div className="text-[12px] text-muted">{text}</div>
          {workflows ? <div className="text-[12px] text-muted" data-testid={`ee-gh-why-workflows-${passKey(app)}`}>{workflows}</div> : null}
        </div>
        {action ? <div className="flex-shrink-0 flex flex-wrap items-center gap-2">{action}</div> : null}
      </div>
    </div>
  )
}

function Notice({ title, fix, testId }: { title: string; fix: string; testId: string }) {
  return (
    <div role="alert" className="rounded-md border border-border bg-bg-elevated p-3 text-[13px] max-w-2xl" data-testid={testId}>
      <div className="text-text-strong font-medium">{title}</div>
      <div className="text-text">{fix}</div>
    </div>
  )
}

export interface GithubLine { title: string; detail: string; action?: ReactNode; body: ReactNode }

/**
 * What the block's line shows for the pass. `accounts`: every App of the repository.
 * `crews`: only the crews' Apps, for a crew added after the others were set.
 * Null while there is no pass to show (the paste fields are shown then, as before).
 */
export function githubLine(pass: PassRun, o: { mode: 'accounts' | 'crews'; owner: string; repo: string; host?: string | null; paste: ReactNode; why?: string }): GithubLine | null {
  const all = pass.data?.apps ?? []
  const apps = o.mode === 'crews' ? all.filter((a) => a.crew && a.state !== 'ready') : all
  if (!pass.data || !apps.length) return null
  const project = `${o.owner}/${o.repo}`
  const ready = apps.filter((a) => a.state === 'ready').length
  const toCreate = apps.filter((a) => a.state === 'todo' || a.state === 'not_finished')
  // The whole pass is counted by the route; a part of it (the crews' Apps) by its rows.
  const total = o.mode === 'accounts' ? pass.data.total : apps.length
  const created = o.mode === 'accounts' ? pass.data.created : apps.length - toCreate.length
  const waiting = apps.find((a) => a.state === 'waiting_install' && githubUrl(a.install_url))
  const refused = apps.filter((a) => REFUSED.includes(a.state))
  // Before the first App: what the person is about to see. After it: where the pass stands.
  // #531: a form opened from this page counts for the App it was opened for, not for every line.
  const mine = (a: PassApp) => pass.opened.has(passKey(a))
  const untouched = created === 0 && !apps.some(mine) && !apps.some((a) => a.state === 'not_finished')
  // A form went out from this page for one of these Apps and it is not known yet: pressing again makes a new form.
  const formOut = toCreate.some(mine) && !waiting
  const crewNames = apps.filter((a) => a.crew).map((a) => a.crew!.name)

  let action: ReactNode
  // #586: the desktop app gives no tab, so a start there would only say a tab was blocked.
  const desktop = inDesktopApp()
  if (desktop && !pass.busy && !waiting && toCreate.length) {
    action = <InBrowserLink href={accountsPageUrl(o.owner, o.repo, o.host)} onOpen={pass.handOff} />
  } else if (pass.busy) {
    action = <Btn primary disabled data-testid="ee-gh-start"><RefreshCw size={13} className="animate-spin" aria-hidden="true" />{GITHUB_PASS.starting}</Btn>
  } else if (untouched) {
    action = (
      <Btn primary onClick={pass.start} data-testid="ee-gh-start">
        {o.mode === 'crews' ? GITHUB_PASS.crewButton(apps.length) : GITHUB_PASS.createButton(toCreate.length)}{NEW_TAB}
      </Btn>
    )
  } else if (waiting) {
    // The App that waits for its install comes before the next one is created.
    action = <GithubLink href={githubUrl(waiting.install_url)!} primary testId="ee-gh-continue">{GITHUB_PASS.continueButton}</GithubLink>
  } else if (toCreate.length) {
    action = <Btn primary={!formOut} onClick={pass.start} data-testid="ee-gh-start">{formOut ? GITHUB_PASS.againButton : GITHUB_PASS.continueButton}{NEW_TAB}</Btn>
  }

  const code = pass.error instanceof SetupApiError ? pass.error.code : pass.error?.message ?? ''
  const failed = pass.error
    ? passErrorCopy(code, pass.errorFrom ?? 'start', pass.error instanceof SetupApiError ? pass.error.extra : {})
    : null
  // "Its row below says why" is said only where there is such a row.
  const back = pass.returned && (pass.returned !== 'failed' || apps.some((a) => a.state === 'key_lost')) ? GITHUB_PASS.returned[pass.returned] : null
  const body = (
    <>
      {back ? <Notice title={back.title} fix={back.fix} testId="ee-gh-returned" /> : null}
      {failed ? <Notice title={failed.title} fix={failed.fix} testId="ee-gh-error" /> : null}
      {/* Read out when the gateway finds another App, since the rows change without a click. */}
      <div aria-live="polite" className="flex flex-wrap items-center gap-2">
        <Badge variant={refused.length ? 'warn' : 'muted'} data-testid="ee-gh-count">{GITHUB_PASS.count(created, ready, total)}</Badge>
        {o.mode === 'accounts' ? <span className="text-[12px] text-muted" data-testid="ee-gh-count-note">{GITHUB_PASS.countNote}</span> : null}
      </div>
      {pass.stale ? <div className="text-[12px] text-muted max-w-2xl" data-testid="ee-gh-stale">{GITHUB_PASS.staleRead}</div> : null}
      {desktop && toCreate.length ? <div className="text-[12px] text-muted max-w-2xl" data-testid="ee-gh-in-browser-note">{GITHUB_PASS.inBrowserNote}</div> : null}
      {formOut && !pass.busy ? <div className="text-[12px] text-muted max-w-2xl" data-testid="ee-gh-again">{GITHUB_PASS.againNote}</div> : null}
      {untouched ? (
        <div className="rounded-md border border-border bg-bg-elevated p-3 text-[13px] max-w-2xl" data-testid="ee-gh-what">
          <div className="font-medium text-text-strong">{GITHUB_PASS.seeTitle(toCreate.length)}</div>
          <ol className="list-decimal pl-5 text-text">
            <li>{steps(GITHUB_PASS.seeForm)}</li>
            <li>{steps(GITHUB_PASS.seeCreate(o.owner))}</li>
            <li>{steps(GITHUB_PASS.seeInstall(o.repo))}</li>
          </ol>
          <div className="mt-1 text-[12px] text-muted">{GITHUB_PASS.seeNote}</div>
        </div>
      ) : null}
      {apps.map((a) => (
        <AppRow key={passKey(a)} app={a} untouched={untouched} started={mine(a)} owner={o.owner} repo={o.repo} project={project}
          primaryChange={!action && refused[0] === a} forgetting={pass.forgetting === passKey(a)} onForget={() => pass.forget(a)} />
      ))}
      {refused.length ? <div className="text-[12px] text-muted max-w-2xl" data-testid="ee-gh-refused-note">{GITHUB_PASS.refusedNote}</div> : null}
      {/* The fields for Apps the person already has stay reachable whatever the pass says. */}
      <details className="text-[12px] text-muted" data-testid="ee-gh-paste">
        <summary className="cursor-pointer select-none underline">{GITHUB_PASS.paste}</summary>
        <div className="mt-2 flex flex-col gap-2">{o.paste}</div>
      </details>
    </>
  )
  return {
    title: o.mode === 'crews' ? 'Crews' : githubPassTitle(apps),
    detail: o.mode === 'crews' ? GITHUB_PASS.crewWhy(crewNames) : o.why ?? GITHUB_PASS.why,
    action, body,
  }
}

/** The done line of a repository whose Apps this app created. */
export const githubDoneLine = GITHUB_PASS.doneLine

/** The crews line while the accounts line above creates the crews' Apps too. Null when the pass names no crew that waits. */
export function crewsWaitText(pass: PassRun): string | null {
  const names = (pass.data?.apps ?? []).filter((a) => a.crew && a.state !== 'ready').map((a) => a.crew!.name)
  return names.length ? GITHUB_PASS.crewWaits(names) : null
}

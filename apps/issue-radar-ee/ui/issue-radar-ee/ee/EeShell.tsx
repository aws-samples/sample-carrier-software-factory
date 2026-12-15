/**
 * EE (#40): the page the bundle mounts. Upstream's Issue Radar page, plus two EE
 * doors: the connect dialog, shown first on a gateway with no repository yet, and
 * the setup page, opened from the row "Setup" in Settings (and, on a gateway with
 * no repository, by closing the connect dialog). Kept outside IssueRadarPage so
 * upstream's page and its ported tests stay as they are.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ShieldCheck } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'

import IssueRadarPage from '../IssueRadarPage'
import { issueRadarApi } from '../api'
import { patchUiState, saveActiveRepo } from '../lib/format'
import type { ActiveRepo } from '../lib/types'
import EeConnectDialog from './EeConnectDialog'
import { FactoryChoice, FactoryConfigureButton, FactoryStartButton, factoryStartApi } from './factoryStart'
import { useGithubReturn } from './githubReturn'
import ReleaseNotice from './ReleaseNotice'
import { SETUP_NAV, useOpenSetup } from './openSetup'
import { ACCOUNTS_LINK, GITHUB_PASS } from './setupCopy'
import { useAccountsLink } from './setupLink'
import SetupPage from './SetupPage'
import { useSetupInAddress } from './PlaceInAddress'

type Mode = 'auto' | 'setup' | 'app'

export default function EeShell() {
  const qc = useQueryClient()
  const [mode, setMode] = useState<Mode>('auto')
  // A first connect under way: leaving for the setup page would hide how it ends.
  const connecting = useRef(false)
  useOpenSetup(useCallback(() => { if (!connecting.current) setMode('setup') }, []))
  // The same query (and cache entry) IssueRadarPage reads.
  const repos = useQuery({ queryKey: ['issue-radar-ee', 'repos'], queryFn: () => issueRadarApi.repos() })
  const empty = repos.isSuccess && (repos.data?.repos ?? []).length === 0
  // #335: a factory gateway (both start modes' tools are here) shows the two start buttons
  // first, and keeps them reachable once a repository is connected. A gateway that cannot
  // say (an older backend) is no factory gateway: the connect dialog comes first, as before.
  const here = useQuery({ queryKey: ['issue-radar-ee', 'factory'], queryFn: () => factoryStartApi.here(), retry: false, staleTime: 60_000 })
  const factory = here.data?.factory === true
  // The connect dialog asked for from the factory's first view; closing it goes back there.
  const [connectAsked, setConnectAsked] = useState(false)
  // #142: the set-up page is in the address (`#/setup`); Back from it returns to the app.
  useSetupInAddress(mode === 'setup', useCallback(() => setMode('setup'), []), useCallback(() => setMode(empty ? 'auto' : 'app'), [empty]))
  // Back from github.com: the workspace opens on the repository the return was for, or the outcome is said here.
  const back = useGithubReturn(repos.isSuccess ? repos.data?.repos ?? [] : repos.isError ? null : undefined)
  const said = back.said ? GITHUB_PASS.returnedHere(back.said.word, back.said.where) : null
  // The link to one repository's accounts (#79): the workspace opens on its settings, or the shell says why not.
  const link = useAccountsLink(repos.isSuccess ? repos.data?.repos ?? [] : repos.isError ? null : undefined)
  const linkSaid = link.said ? ACCOUNTS_LINK.notOpened(link.said.repo, link.said.where) : null
  // Above whatever the shell shows: the first-run page and the setup page too.
  // #651: the release notice too, once, above every view of the app.
  const notice = (
    <>
      {said ? (
        <div role={back.said?.word === 'failed' ? 'alert' : 'status'} className="flex items-start gap-3 border-b border-border bg-bg-elevated px-4 py-2 text-[13px] text-text" data-testid="ee-shell-gh-returned">
          <div className="flex-1 min-w-0"><span className="font-medium text-text-strong">{said.title}.</span> {said.fix}</div>
          <button type="button" className="text-[13px] text-accent underline cursor-pointer bg-transparent" onClick={back.dismiss} aria-label={`${GITHUB_PASS.returnedClose}: ${said.title}`}>{GITHUB_PASS.returnedClose}</button>
        </div>
      ) : null}
      {linkSaid ? (
        <div role="status" className="flex items-start gap-3 border-b border-border bg-bg-elevated px-4 py-2 text-[13px] text-text" data-testid="ee-shell-accounts-link">
          <div className="flex-1 min-w-0"><span className="font-medium text-text-strong">{linkSaid.title}.</span> {linkSaid.fix}</div>
          <button type="button" className="text-[13px] text-accent underline cursor-pointer bg-transparent" onClick={link.dismiss} aria-label={`${ACCOUNTS_LINK.close}: ${linkSaid.title}`}>{ACCOUNTS_LINK.close}</button>
        </div>
      ) : null}
      <ReleaseNotice />
    </>
  )

  // The first repository: the workspace is not mounted yet, so where it opens is
  // stored for it to restore (the repository's settings page, where the rest of
  // its setup is).
  const onFirstConnected = (repo: ActiveRepo) => {
    saveActiveRepo(repo)
    patchUiState({ mainView: 'settings', settingsTarget: { kind: 'repo', ...repo }, selectedIssue: null, selectedPull: null, query: '', prQuery: '' })
    // Listed at once, so the workspace opens on it and not on upstream's first-run screen.
    qc.setQueryData(['issue-radar-ee', 'repos'], { repos: [repo] })
    setMode('app')
    void qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'repos'] })
  }

  if ((mode === 'auto' && (repos.isLoading || (empty && here.isLoading))) || (mode !== 'setup' && (back.pending || link.pending))) return <div className="flex h-full items-center justify-center text-xs text-muted">Loading…</div>
  if (mode === 'setup') {
    return (
      <div className="h-full overflow-y-auto bg-bg text-text" data-testid="ee-shell-setup">
        {notice}
        <button type="button" className="mx-4 mt-4 flex items-center gap-1 text-[13px] text-muted hover:text-text" onClick={() => setMode(empty ? 'auto' : 'app')} data-testid="ee-shell-back">
          <ArrowLeft className="lucide-inline" />{empty ? (factory ? 'Back to the start' : 'Back to connecting a repository') : 'Back to Issue Radar'}
        </button>
        <SetupPage
          onDone={() => { setMode('app'); void qc.invalidateQueries({ queryKey: ['issue-radar-ee', 'repos'] }) }}
          onSkip={empty ? () => setMode('app') : undefined}
        />
      </div>
    )
  }
  const first = mode === 'auto' && empty
  if (first && factory && !connectAsked) {
    // #335: the choice itself, with no dialog over it and no "Skip" link before it.
    return (
      <div className="flex h-full flex-col" data-testid="ee-shell-first">
        {notice}
        <div className="min-h-0 flex-1">
          <FactoryChoice onConnect={() => setConnectAsked(true)} onSetup={() => setMode('setup')} />
        </div>
      </div>
    )
  }
  return (
    <div className="flex h-full flex-col" data-testid={first ? 'ee-shell-connect' : 'ee-shell-app'}>
      {notice}
      {first ? (
        <div className="relative min-h-0 flex-1 bg-bg text-text">
          {/* Closing it opens the setup page (on a factory gateway: the choice again); the dialog itself does not close while a connect is under way. */}
          <EeConnectDialog first onConnected={onFirstConnected} onClose={() => { if (factory) setConnectAsked(false); else setMode('setup') }} onPending={(pending) => { connecting.current = pending }} />
        </div>
      ) : (
        <>
          {/* No repository yet: upstream's welcome screen has no Settings rail, so the door is here.
              #335: on a factory gateway the two start buttons stay here with repositories too. */}
          {(empty || factory) && (
            <div className="flex flex-wrap items-center justify-end gap-x-3 border-b border-border px-3 py-1" data-testid="ee-shell-bar">
              {/* #80: a new project's start chat in this gateway, beside Setup. */}
              <FactoryStartButton />
              {/* #299: the configure chat for a repository that already exists. */}
              <FactoryConfigureButton />
              {empty && (
                <button type="button" className="flex items-center gap-1 text-[12px] text-muted hover:text-text" onClick={() => setMode('setup')} data-testid="ee-shell-open-setup">
                  <ShieldCheck className="lucide-inline" />{SETUP_NAV}
                </button>
              )}
            </div>
          )}
          <div className="min-h-0 flex-1"><IssueRadarPage /></div>
        </>
      )}
    </div>
  )
}

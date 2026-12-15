/**
 * EE (#271, step 3 of docs/designs/release-and-update.md, section 6): the notice that a new
 * version of the factory is out, on the factory dashboard. #651: drawn once in the app's frame
 * (`EeShell`), above whatever view is open, so the bell's note, which opens the app, shows it.
 *
 * The gateway looks at its release channel at its start and every 3 minutes (#602)
 * (`ee_release_notice.py`); this reads what the last look found (`GET /release/notice`)
 * every 5 minutes, and "Check now" looks at once (`POST /release/check`).
 *
 * - A newer version for this core: the version, when it was checked, the added gateways line
 *   and the buttons; under them one line "What changed" that opens and closes on a click
 *   (#651), closed when the notice appears. Open: the note's whole "What changed" rendered as
 *   Markdown (`releaseNote.ts`), the phrase of the upgrade with the bundle's link, and the
 *   sha256. "Later" hides it until the next version.
 * - A newer version for another core: one line that says so; nothing will change here.
 * - Nothing newer, or a channel that cannot be read: one grey line with "Check now", on the
 *   Overview only (`ReleaseCheckLine`), not on every page.
 * - No channel (#692: the first release on GitHub, a stand build): the same grey line says this
 *   install has no update channel and how to upgrade, with the install line at a newer tag.
 * - No look yet: nothing.
 */
import { QueryClientContext, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, ChevronRight, Download, PackageCheck, RefreshCw } from 'lucide-react'
import { useContext, useMemo, useState, type ReactNode } from 'react'

import { useConfirm } from '../../../components/ConfirmDialog'
import MarkdownRenderer from '../../../components/MarkdownRenderer'
import { Btn } from '../../../components/ui'
import { fmtDateTime } from '../../../i18n/format'
import { i18nT } from '../../../i18n/t'
import { safeHttpUrl } from '../../../lib/safeUrl'
import { eeSetupApi } from '../api'
import { factoryStartError, openFactoryChat } from './factoryStart'
import { GATEWAY_KEY } from './GatewayStopButtons'
import { noteMarkdown } from './releaseNote'
import { useNavigate } from './router'
import { useAppDispatch } from './store'
import type { ReleaseNotice as Notice, ReleaseUpdate } from './setupTypes'

export const RELEASE_KEY = ['issue-radar-ee', 'setup', 'release-notice'] as const

/** #340: how the factory stops for the update. */
type UpdateMode = 'when-it-suits' | 'now'

/** #651: mounted once in the app's frame (`EeShell`): a newer version, and the update's result.
 * With no query client (an upstream test) it shows nothing rather than fail. */
export default function ReleaseNotice() {
  return useContext(QueryClientContext) ? <NoticeBlock place="frame" /> : null
}

/** #651: the frame's room above the view; nothing at all while the notice draws nothing. */
function Frame({ children }: { children: ReactNode }) {
  return <div className="px-2 py-2 md:px-4" data-testid="ee-release-frame">{children}</div>
}

/** #651: on the Overview only, the grey line of a channel with nothing newer, or that cannot be
 * read, with "Check now"; the notice of a newer version is the frame's. */
export function ReleaseCheckLine() {
  return useContext(QueryClientContext) ? <NoticeBlock place="overview" /> : null
}

function NoticeBlock({ place }: { place: 'frame' | 'overview' }) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: RELEASE_KEY,
    queryFn: eeSetupApi.releaseNotice,
    // #272: every 5 s while an update runs (the gateway restarts in between), else every 5 min.
    refetchInterval: (qq) => ((qq.state.data as Notice | undefined)?.update?.kind === 'updating' ? 5_000 : 5 * 60_000),
    retry: false,
  })
  const put = (r: Notice) => { qc.setQueryData<Notice>(RELEASE_KEY, r) }
  const check = useMutation({ mutationFn: eeSetupApi.releaseCheck, onSuccess: put })
  const later = useMutation({ mutationFn: eeSetupApi.releaseLater, onSuccess: put })
  const update = useMutation({
    mutationFn: (body: { added_gateways_done?: boolean; mode: UpdateMode }) => eeSetupApi.releaseUpdate(body), onSuccess: put,
  })
  const { confirm, confirmDialog } = useConfirm()
  // #340: after Update the person says how the factory stops; `null` while not asked yet.
  const [asking, setAsking] = useState<{ added_gateways_done?: boolean } | null>(null)
  // #651: "What changed" and the lines under it, closed when the notice appears.
  const [open, setOpen] = useState(false)
  // While it asks, how many crew turns run now (`finishing` of GET /gateway), so the choice is
  // made knowing what right now would cut.
  const gw = useQuery({ queryKey: GATEWAY_KEY, queryFn: eeSetupApi.gateway, enabled: asking !== null, retry: false })
  const running = asking !== null ? gw.data?.finishing : undefined
  const d = q.data
  // #632: the bundle's address comes from the release channel; only http(s) becomes a link.
  const bundle = d?.bundle_url ? safeHttpUrl(d.bundle_url) : null
  const u = d?.update ?? null
  // #651: the section as Markdown, images and raw HTML made inert, #123 linked to the factory's project.
  const note = useMemo(() => (d?.changed?.length ? noteMarkdown(d.changed, d.repository) : null), [d?.changed, d?.repository])
  const release = d?.release_url ? safeHttpUrl(d.release_url) : null
  const grey = d?.state === 'current' || d?.state === 'unreadable' || d?.state === 'no_channel'
  // #651: the Overview draws only the grey line; the frame draws everything else.
  if (place === 'overview' && !grey) return null
  // Section 9: while it runs, when it ended ok, and when it left the gateway stopped, the result
  // is the whole notice; a result that changed nothing or failed stands above the offer again.
  const result = u && place === 'frame' ? <Frame><UpdateResult u={u} /></Frame> : null
  if (u && (u.kind === 'updating' || u.kind === 'ok' || u.kind === 'resume' || u.kind === 'stopped')) return result
  if (!d || d.state === 'none' || d.state === 'later') return result

  const askUpdate = async () => {
    if (d.first_gateway) {
      const ok = await confirm({
        title: i18nT('apps.issueRadarEe.release.first_ask_title'),
        body: i18nT('apps.issueRadarEe.release.first_ask', { version: d.version ?? '' }),
        confirmLabel: i18nT('apps.issueRadarEe.release.first_ask_confirm'),
      })
      if (ok) setAsking({ added_gateways_done: true })
      return
    }
    setAsking({})
  }
  const choose = (mode: UpdateMode) => {
    if (!asking) return
    update.mutate({ ...asking, mode })
    setAsking(null)
  }
  const updateError = update.error
    ? <span className="text-[12px] text-warn" data-testid="ee-release-update-error">
        {i18nT('apps.issueRadarEe.release.update_failed', { error: factoryStartError(update.error) ?? '' })}
      </span>
    : null

  const checkNow = (
    <button type="button" onClick={() => { check.mutate() }} disabled={check.isPending}
      className="inline-flex items-center gap-1 text-[12px] text-accent hover:underline disabled:opacity-60"
      data-testid="ee-release-check">
      <RefreshCw size={12} className={check.isPending ? 'animate-spin' : ''} />
      {i18nT('apps.issueRadarEe.release.check_now')}
    </button>
  )
  const rehearsal = d.rehearsal
    ? <div className="text-[12px] font-medium text-warn" data-testid="ee-release-rehearsal">
        {i18nT('apps.issueRadarEe.release.rehearsal')}
      </div>
    : null
  const checked = d.checked_at ? ` ${i18nT('apps.issueRadarEe.release.checked', { time: fmtDateTime(d.checked_at) })}` : ''
  const failed = check.error
    ? <span className="text-[12px] text-warn" data-testid="ee-release-check-error">
        {i18nT('apps.issueRadarEe.release.check_failed', { error: check.error instanceof Error ? check.error.message : String(check.error) })}
      </span>
    : null

  if (grey && place === 'frame') return result
  if (d.state === 'current' || d.state === 'unreadable' || d.state === 'no_channel') {
    const text = d.state === 'no_channel'
      ? i18nT('apps.issueRadarEe.release.no_channel')
      : d.state === 'unreadable'
      ? i18nT('apps.issueRadarEe.release.unreadable', { channel: d.channel ?? '', error: d.error ?? '' })
      : d.installed
        ? i18nT('apps.issueRadarEe.release.current', { version: d.installed })
        : i18nT('apps.issueRadarEe.release.current_unknown')
    return (
      <div className="flex flex-wrap items-center gap-2 text-[12px] text-muted" data-testid={`ee-release-${d.state}`}>
        {/* #692: the no-channel sentence wraps at words; an address in the other lines may break anywhere. */}
        <span className={`min-w-0 ${d.state === 'no_channel' ? 'break-words' : 'break-all'}`}>{text}{checked}</span>
        {checkNow}{failed}
      </div>
    )
  }

  if (d.state === 'other_core') {
    return (
      <Frame>
      <div role="status" data-testid="ee-release-other-core"
        className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-bg-elevated px-3 py-2 text-[13px] text-text">
        <PackageCheck size={14} className="text-muted" />
        <span className="min-w-0 flex-1">
          {i18nT('apps.issueRadarEe.release.other_core', { version: d.version ?? '', needs: d.kirocrew ?? '', runs: d.core ?? '' })}
          <span className="text-muted">{checked}</span>
          {rehearsal}
        </span>
        {checkNow}
        <Btn onClick={() => { later.mutate() }} disabled={later.isPending}
          title={i18nT('apps.issueRadarEe.release.later_title')} data-testid="ee-release-later">
          {i18nT('apps.issueRadarEe.release.later')}
        </Btn>
        {failed}
      </div>
      </Frame>
    )
  }

  return (
    <Frame>
    {u ? <div className="mb-2"><UpdateResult u={u} /></div> : null}
    <div role="status" data-testid="ee-release-offered"
      className="flex flex-col gap-2 rounded-lg border border-accent bg-accent-subtle px-3 py-2 text-[13px] text-text">
      <div className="flex flex-wrap items-center gap-2">
        <PackageCheck size={14} className="text-accent" />
        {/* #651: wide enough for the version line, so a narrow screen puts the buttons under it. */}
        <span className="min-w-[14rem] flex-1 font-medium">
          {i18nT('apps.issueRadarEe.release.offered', { version: d.version ?? '' })}
          <span className="font-normal text-muted">{checked}</span>
        </span>
        {checkNow}
        <Btn onClick={() => { void askUpdate() }} disabled={update.isPending}
          title={i18nT('apps.issueRadarEe.release.update_title')} data-testid="ee-release-update">
          <Download className="lucide-inline" />
          {i18nT(u && u.kind === 'failed' ? 'apps.issueRadarEe.release.try_again' : 'apps.issueRadarEe.release.update')}
        </Btn>
        <Btn onClick={() => { later.mutate() }} disabled={later.isPending}
          title={i18nT('apps.issueRadarEe.release.later_title')} data-testid="ee-release-later">
          {i18nT('apps.issueRadarEe.release.later')}
        </Btn>
      </div>
      {asking
        ? <div className="flex flex-col gap-2 rounded-md border border-border bg-bg-elevated px-3 py-2" data-testid="ee-release-mode">
            <div className="text-[13px] font-medium text-text">{i18nT('apps.issueRadarEe.release.mode_ask')}</div>
            <div className="flex flex-wrap items-center gap-2">
              <Btn onClick={() => { choose('when-it-suits') }} disabled={update.isPending}
                title={i18nT('apps.issueRadarEe.release.mode_suits_title')} data-testid="ee-release-mode-suits">
                {i18nT('apps.issueRadarEe.release.mode_suits')}
              </Btn>
              <Btn onClick={() => { choose('now') }} disabled={update.isPending}
                title={i18nT('apps.issueRadarEe.release.mode_now_title')} data-testid="ee-release-mode-now">
                {i18nT('apps.issueRadarEe.release.mode_now')}
              </Btn>
              <Btn onClick={() => { setAsking(null) }} data-testid="ee-release-mode-cancel">
                {i18nT('apps.issueRadarEe.release.mode_cancel')}
              </Btn>
            </div>
            <div className="text-[12px] text-muted">{i18nT('apps.issueRadarEe.release.mode_help')}</div>
            {typeof running === 'number'
              ? <div className="text-[12px] text-muted" data-testid="ee-release-mode-running">
                  {i18nT('apps.issueRadarEe.release.mode_running', { count: running })}
                </div>
              : null}
          </div>
        : null}
      {d.first_gateway
        ? <div className="text-[12px] font-medium" data-testid="ee-release-first">{i18nT('apps.issueRadarEe.release.first_line')}</div>
        : null}
      <button type="button" onClick={() => { setOpen((o) => !o) }} aria-expanded={open}
        className="inline-flex items-center gap-1 self-start text-[12px] font-medium text-text hover:underline"
        data-testid="ee-release-fold">
        {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        {i18nT('apps.issueRadarEe.release.changed')}
      </button>
      {open
        ? <div className="flex flex-col gap-2" data-testid="ee-release-open">
            {rehearsal}
            {d.changed?.length
              ? <div className="max-h-[60vh] overflow-y-auto text-[13px] text-text" data-testid="ee-release-changed">
                  {note !== null
                    ? <MarkdownRenderer content={note} />
                    // A note that cannot be made inert (releaseNote.ts) is shown as the text it is.
                    : <pre className="whitespace-pre-wrap break-words font-sans text-[12px]" data-testid="ee-release-changed-text">{d.changed.join('\n')}</pre>}
                  {d.changed_cut
                    ? <div className="text-[12px]" data-testid="ee-release-goes-on">
                        {release
                          ? <a href={release} target="_blank" rel="noreferrer noopener" className="text-accent hover:underline"
                              data-testid="ee-release-release">{i18nT('apps.issueRadarEe.release.note_goes_on')}</a>
                          : i18nT('apps.issueRadarEe.release.note_goes_on')}
                      </div>
                    : null}
                </div>
              : d.note_error
                ? <div className="text-[12px] text-muted" data-testid="ee-release-note-error">
                    {i18nT('apps.issueRadarEe.release.note_error', { error: d.note_error })}
                  </div>
                : null}
            <div className="text-[12px]" data-testid="ee-release-how">
              {i18nT('apps.issueRadarEe.release.how', { phrase: d.phrase })}
              {bundle
                ? <> <a href={bundle} target="_blank" rel="noreferrer noopener" className="whitespace-nowrap text-accent hover:underline"
                    data-testid="ee-release-bundle">{i18nT('apps.issueRadarEe.release.bundle')}</a></>
                : null}
            </div>
            {d.sha256
              ? <code className="break-all text-[11px] text-muted" data-testid="ee-release-sha">
                  {i18nT('apps.issueRadarEe.release.sha256', { sha: d.sha256 })}
                </code>
              : null}
          </div>
        : null}
      {failed}{updateError}
    </div>
    {confirmDialog}
    </Frame>
  )
}

/** ``ee_release.download``'s reason for a bundle whose sha256 is not the index's. */
const SHA_MISMATCH = 'the downloaded bundle does not match the published sha256'

/** Section 9: how the update ended, or that it runs. */
function UpdateResult({ u }: { u: ReleaseUpdate }) {
  const text = (() => {
    switch (u.kind) {
      case 'updating': return i18nT('apps.issueRadarEe.release.updating', { version: u.to ?? '', step: u.step ?? '' })
      case 'ok': return i18nT('apps.issueRadarEe.release.ok', { version: u.to ?? '' })
      case 'resume': return i18nT('apps.issueRadarEe.release.resume', { version: u.to ?? '' })
      // The sha256 text only for a mismatch; another download failure (an answer, an expired
      // sign-in) says its own reason.
      case 'unchanged': return u.result === 'download' && (!u.reason || u.reason === SHA_MISMATCH)
        ? i18nT('apps.issueRadarEe.release.download')
        : i18nT('apps.issueRadarEe.release.unchanged', { version: u.to ?? '', reason: unchangedReason(u) })
      case 'stopped': return `${i18nT('apps.issueRadarEe.release.failed_at', { version: u.to ?? '', step: u.step ?? '' })} ${
        i18nT('apps.issueRadarEe.release.stopped', { previous: u.from ?? '' })}`
      default: return `${i18nT('apps.issueRadarEe.release.failed_at', { version: u.to ?? '', step: u.step ?? '' })} ${
        i18nT('apps.issueRadarEe.release.failed', { previous: u.from ?? '' })}`
    }
  })()
  const tone = u.kind === 'ok' || u.kind === 'updating' ? 'border-accent bg-accent-subtle' : 'border-warn bg-warn-subtle'
  return (
    <div role="status" data-testid={`ee-release-update-${u.kind}`}
      className={`flex flex-col gap-2 rounded-lg border ${tone} px-3 py-2 text-[13px] text-text`}>
      <span className="font-medium">{text}</span>
      {u.kind !== 'updating' && u.kind !== 'ok' && u.lines.length
        ? <details data-testid="ee-release-update-lines">
            <summary className="cursor-pointer text-[12px]">{i18nT('apps.issueRadarEe.release.lines')}</summary>
            <pre className="whitespace-pre-wrap break-words text-[11px] text-muted">{u.lines.join('\n')}</pre>
          </details>
        : null}
      {u.kind === 'ok' && u.finish?.length
        ? <div className="flex flex-wrap gap-2">{u.finish.map((f) => <FinishButton key={f.repository} {...f} />)}</div>
        : null}
    </div>
  )
}

function unchangedReason(u: ReleaseUpdate): string {
  if (u.result === 'quiet') return i18nT('apps.issueRadarEe.release.reason_quiet')
  if (u.result === 'in_progress') return i18nT('apps.issueRadarEe.release.reason_in_progress')
  if (u.result === 'called_off') return i18nT('apps.issueRadarEe.release.reason_called_off')
  return u.lines[u.lines.length - 1] ?? u.reason ?? ''
}

/** Decision A on #272: the repository part of the update in a chat of this gateway, opened
 * the way "New product on the factory" opens its chat, with the message the gateway built. */
export function FinishButton({ repository, message }: { repository: string; message: string }) {
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const label = i18nT('apps.issueRadarEe.release.finish', { repository })
  return (
    <span className="inline-flex items-center gap-2">
      <Btn disabled={busy} data-testid="ee-release-finish"
        onClick={() => {
          setBusy(true)
          setError(null)
          openFactoryChat(dispatch, navigate, label, async () => message)
            .catch((e: unknown) => { setError(e) })
            .finally(() => { setBusy(false) })
        }}>
        {label}
      </Btn>
      {error ? <span role="alert" className="text-[12px] text-danger">{factoryStartError(error)}</span> : null}
    </span>
  )
}

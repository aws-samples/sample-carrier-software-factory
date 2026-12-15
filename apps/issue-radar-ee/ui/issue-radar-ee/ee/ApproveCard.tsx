/**
 * EE: the card on a merge request that waits only for the person's approval: why
 * it waits, what the person decides by (summary, tier, size, checks, a link to
 * the changes) and the one action, Approve.
 *
 * Approve is pinned to the commit the card showed when it opened. The list is
 * read again every 30 seconds and may then describe a newer commit; the click
 * still sends the first one, so the server refuses it (`head_moved`), the card
 * says so, and only the next click approves the commit now shown.
 *
 * It stands under the page's header row, which stays on screen on a phone: there
 * only the reason and the button show, and the page keeps its own summary card
 * (`UnlessWaitsForApproval`) in place of the card's lower half.
 *
 * Mount it with `key={number}`: nothing typed or answered for one merge request
 * may show on the next.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, ChevronRight, CircleSlash, FileDiff, Image as ImageIcon, Loader2, ThumbsUp, XCircle } from 'lucide-react'
import { useRef, useState, type ReactNode } from 'react'

import MarkdownRenderer from '../../../components/MarkdownRenderer'
import { safeHttpUrl } from '../../../lib/safeUrl'
import type { PrCheck, SetupApiError } from '../api'
import { useIssueRadar } from '../context'
import { providerKeyOf } from '../lib/links'
import { additionsText, APPROVE_CARD, checksText, crewLabel, deletionsText, evidenceNote, filesText, OVERVIEW, PAGE_COPY, refusalText, screenshotsText, sizeNote, tierText } from './issuesCopy'
import { ReviewNotes, ReviewsLine } from './ReviewLines'
import { needsYouApi, needsYouKey, rowOf, useNeedsYou, type NeedsYou, type NeedsYouRow } from './needsYouApi'

const CHECK_ICON = {
  success: { Icon: CheckCircle2, color: 'text-ok', word: 'passed' },
  failure: { Icon: XCircle, color: 'text-danger', word: 'failed' },
  running: { Icon: Loader2, color: 'text-accent', word: 'running' },
  other: { Icon: CircleSlash, color: 'text-muted', word: 'skipped' },
} as const

const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all bg-accent text-accent-fg border-accent aria-disabled:opacity-60 aria-disabled:cursor-default'

/** Files named open on the card, every binary file besides; the rest are "and N more". The page's Changes tab has them all. */
export const CARD_FILES = 10

interface Props {
  number: number
  /** The page's own read of the checks, listed under the card. */
  checks: PrCheck[]
  /** The page's summary; the row's cached one is used until it is there. */
  summary?: string
  /** The page's summary was written before the newest change. */
  summaryStale?: boolean
  /** After an approval or a refusal: the page reads the merge request again. */
  onChanged: () => void
}

const approveRow = (data: NeedsYou | undefined, number: number) => {
  const row = rowOf(data, 'pull', number)
  return row?.kind === 'approve' && row.approve ? row : undefined
}

export default function ApproveCard(props: Props) {
  const { active } = useIssueRadar()
  const row = approveRow(useNeedsYou(active).data, props.number)
  return row ? <Card row={row} {...props} /> : null
}

function Card({ row, number, checks, summary, summaryStale, onChanged }: Props & { row: NeedsYouRow }) {
  const { active } = useIssueRadar()
  const client = useQueryClient()
  const a = row.approve!
  // The commit an Approve is sent for: the one shown first, then the one shown after a refusal.
  const [pinned, setPinned] = useState(a.head_sha)
  const [approved, setApproved] = useState('')
  const approve = useMutation({
    mutationFn: (head: string) => needsYouApi.approve(active, number, head),
    onSuccess: (_d, head) => setApproved(head),
    onSettled: async () => {
      onChanged()
      await client.invalidateQueries({ queryKey: needsYouKey(active) })
      setPinned(approveRow(client.getQueryData<NeedsYou>(needsYouKey(active)), number)?.approve?.head_sha ?? '')
    },
  })

  const text = summary || a.summary
  const checkIcon = CHECK_ICON[a.checks?.state as keyof typeof CHECK_ICON] ?? CHECK_ICON.other
  const tab = { gitlab: '/diffs', github: '/files', azure: '' }[providerKeyOf(active)]
  const changes = safeHttpUrl(a.url ? a.url.replace(/\/$/, '') + tab : '')
  const mergeRequest = safeHttpUrl(a.url ?? '')
  const evidence = evidenceNote(a.evidence_error)
  const error = approve.error as SetupApiError | null
  const done = Boolean(approved) && approved === a.head_sha
  // The files are one read of the code host, made when the card shows (#53): the person
  // approves by them, so they stand open on the card, not behind the details.
  // "Read again": the next read, and only that one, goes past the gateway's kept answer.
  const [again, setAgain] = useState(0)
  const past = useRef(false)
  const files = useQuery({
    queryKey: ['issue-radar-ee', 'pull-files', needsYouKey(active)[2], number, a.head_sha, again],
    queryFn: () => { const refresh = past.current; past.current = false; return needsYouApi.files(active, number, refresh) },
    retry: false, staleTime: 60_000,
  })
  // The card's own commit comes from the list and may be the side that lags: that is read again too.
  const readFilesAgain = () => {
    past.current = true
    setAgain((n) => n + 1)
    void client.invalidateQueries({ queryKey: needsYouKey(active) })
  }
  // A list of another commit is not shown as this one's; a gateway that does not name the commit is trusted.
  // Which of the two is newer is not known here: the card's commit comes from the list cache and can lag.
  const older = Boolean(files.data?.head_sha) && files.data?.head_sha !== a.head_sha
  const failed = files.isError || (!!files.data && !older && files.data.files === null && files.data.code === 'forge_error')
  const readAgain = (
    <button type="button" className="ml-1.5 text-accent underline cursor-pointer bg-transparent" onClick={readFilesAgain}>
      {PAGE_COPY.filesReadAgain}
    </button>
  )
  const listed = files.data && !older ? files.data.files ?? [] : []
  // Folded: the first CARD_FILES, and every binary file after them too (a binary is what the
  // person must not miss). Unfolded: every listed file. The owner's choice on !84.
  const [allFiles, setAllFiles] = useState(false)
  const folded = listed.filter((f, i) => i < CARD_FILES || f.binary)
  const shown = allFiles ? listed : folded
  const foldable = folded.length < listed.length
  const notShown = files.data && !older ? listed.length - shown.length + files.data.more : 0
  const note = sizeNote(a.counts_error)
  const crew = crewLabel(row.crew?.name) || undefined

  return (
    <div className="mt-3 rounded-lg border border-border bg-warn-subtle px-3 py-2.5 text-[13px]" data-testid="ee-approve-card">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="flex-1 min-w-[240px]">
          <div className="font-medium text-text-strong">{APPROVE_CARD.title}</div>
          <div className="text-text" role="status">
            {done ? PAGE_COPY.approved : a.checks?.state === 'success' ? APPROVE_CARD.body(crew) : PAGE_COPY.approveBodyNotGreen(crew)}
          </div>
        </div>
        {/* No button without a commit to pin the approval to. */}
        {!done && pinned && (
          <div className="flex-shrink-0 flex items-center gap-2">
            <button
              type="button"
              className={BUTTON}
              aria-disabled={approve.isPending || undefined}
              onClick={() => { if (!approve.isPending) approve.mutate(pinned) }}
            >
              {approve.isPending ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <ThumbsUp size={13} aria-hidden="true" />}
              {approve.isPending ? APPROVE_CARD.approving : APPROVE_CARD.approve}
            </button>
          </div>
        )}
      </div>
      {error && <div role="alert" className="mt-2 text-danger">{refusalText(error, { ref: `!${number}` })}</div>}
      {/* On a phone the lower half is the page's own card: the review checks still stand beside Approve. */}
      <div className="sm:hidden">
        <ReviewsLine reviews={a.reviews} own={a.url} host={active.host} className="mt-2" />
        {evidence && <div className="mt-2 text-[12px] text-muted">{evidence}</div>}
      </div>
      <div className="hidden sm:block mt-2.5 pt-2.5 border-t border-border">
        {/* The summary the page shows in its own card on other merge requests, drawn the same way. */}
        {text && <div className="text-text"><MarkdownRenderer content={text} /></div>}
        {text && summaryStale && <div className="mt-1 text-[12px] text-warn">{PAGE_COPY.summaryStale}</div>}
        <div className="mt-2 flex items-center flex-wrap gap-x-3 gap-y-1 text-[12px] text-muted">
          {a.tier && <span className="text-[10px] px-1.5 py-0.5 rounded-full border border-border text-muted">{tierText(a.tier)}</span>}
          {/* A size the list could not read is left out: the files alone when the change is too large to count its lines. */}
          {a.changed_files != null && (
            <span className="whitespace-nowrap">
              {filesText(a.changed_files)}
              {a.additions != null && a.deletions != null && (
                <> <span className="text-ok">{additionsText(a.additions)}</span> <span className="text-danger">{deletionsText(a.deletions)}</span></>
              )}
            </span>
          )}
          {note && <span>{note}</span>}
          {a.checks && (
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <checkIcon.Icon size={12} className={checkIcon.color} aria-hidden="true" />
              {checksText(a.checks.passed, a.checks.total, a.checks.state)}
            </span>
          )}
        </div>
        <ReviewsLine reviews={a.reviews} own={a.url} host={active.host} className="mt-1" />
        {evidence && <div className="mt-1 text-[12px] text-muted">{evidence}</div>}
        {changes && (
          <div className="mt-2 flex items-center flex-wrap gap-x-3 gap-y-1 text-[12px]">
            <a href={changes} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent underline cursor-pointer whitespace-nowrap">
              <FileDiff size={12} aria-hidden="true" />{OVERVIEW.viewChanges}
            </a>
            {/* The pictures are never loaded here, and may be on any host: this opens the merge request itself, on the repository's own host. */}
            {!!a.screenshots && mergeRequest && (
              <a href={mergeRequest} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent underline cursor-pointer whitespace-nowrap">
                <ImageIcon size={12} aria-hidden="true" />{screenshotsText(a.screenshots)}
              </a>
            )}
          </div>
        )}
      </div>
      {/* The files the person approves (#53), at every width: on a phone too, where the rest of the
          wide half is the page's own card. Open on the card, folded to the first CARD_FILES, a binary file marked. */}
      <div className="mt-2 text-[12px] text-text" data-testid="ee-approve-files">
          {(files.isLoading || (files.isFetching && (older || failed))) && <div className="py-0.5 text-muted">{PAGE_COPY.filesLoading}</div>}
          {!files.isFetching && failed && <div className="py-0.5 text-muted">{PAGE_COPY.filesFailed}{readAgain}</div>}
          {!files.isFetching && files.data && older && <div className="py-0.5 text-muted">{PAGE_COPY.filesOther}{readAgain}</div>}
          {files.data && !older && files.data.files === null && files.data.code !== 'forge_error' && (
            <div className="py-0.5 text-muted">{PAGE_COPY.filesUnknown}</div>
          )}
          {shown.map((f) => (
            <div key={f.path} className="flex items-center gap-2 py-0.5">
              <code className="flex-1 min-w-0 truncate text-[12px]" title={f.path}>{f.path}</code>
              <span className="flex-shrink-0 text-[12px]">
                {f.binary
                  ? <span className="text-warn">{PAGE_COPY.fileBinary}</span>
                  : <><span className="text-ok">{additionsText(f.additions)}</span> <span className="text-danger">{deletionsText(f.deletions)}</span></>}
              </span>
            </div>
          ))}
          {notShown > 0 && <div className="py-0.5 text-muted">{PAGE_COPY.filesMore(notShown)}</div>}
          {foldable && (
            <button type="button" aria-expanded={allFiles} onClick={() => setAllFiles((v) => !v)}
              className="py-0.5 text-accent underline cursor-pointer bg-transparent">
              {allFiles ? PAGE_COPY.filesFewer : PAGE_COPY.filesAll(listed.length)}
            </button>
          )}
      </div>
      <div className="hidden sm:block">
        {(!!a.reviews?.length || checks.length > 0) && (
          <details className="group mt-2 text-[12px] text-text">
            <summary className="inline-flex items-center gap-1 cursor-pointer text-muted select-none list-none [&::-webkit-details-marker]:hidden">
              <ChevronRight size={12} className="transition-transform group-open:rotate-90" aria-hidden="true" />
              {a.reviews?.length ? APPROVE_CARD.details : PAGE_COPY.approveDetails}
            </summary>
            {/* Capped: the header does not scroll, so a long list must not push the page out. */}
            <div className="mt-1.5 pt-1.5 border-t border-border max-h-48 overflow-y-auto">
              <ReviewNotes reviews={a.reviews} own={a.url} host={active.host} />
              {checks.map((c, i) => {
                const v = CHECK_ICON[c.bucket] ?? CHECK_ICON.other
                return (
                  <div key={`${c.name}-${i}`} className="flex items-start gap-2 py-1">
                    <v.Icon size={13} className={`mt-[3px] flex-shrink-0 ${v.color}`} aria-hidden="true" />
                    <div className="flex-1 min-w-0">
                      <span className="font-medium text-text-strong">{c.name}</span>
                      <span className="sr-only"> {v.word}</span>
                      {c.summary && <> <span className="text-muted">{c.summary}</span></>}
                    </div>
                  </div>
                )
              })}
            </div>
          </details>
        )}
      </div>
    </div>
  )
}

/** The page's own summary card: hidden at the widths where the Approve card shows the summary itself. */
export function UnlessWaitsForApproval({ number, children }: { number: number; children: ReactNode }) {
  const { active } = useIssueRadar()
  const waits = Boolean(approveRow(useNeedsYou(active).data, number))
  return <div className={waits ? 'sm:hidden' : undefined}>{children}</div>
}

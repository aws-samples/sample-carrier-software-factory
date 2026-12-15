/**
 * EE: the card on an issue that waits for the person, under the page's header row:
 *
 *   - a crew asked a question: why it waits and "Answer", which leads to the
 *     answer box (`IssueQuestion`, at the top of the page's body);
 *   - triage could not decide a tier: the reason, "Set the tier" with the
 *     repository's tiers, and "Ask the reporter".
 *
 * Each is one action: the answer is posted as the person and the issue goes back
 * to the crew; the tier is set and the issue is picked up on its own.
 *
 * Mount both with `key={number}`: an answer typed for one issue must never be
 * sent to the next one the page shows.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, Loader2, MessageSquare } from 'lucide-react'
import { useState, type ReactNode } from 'react'

import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '../../../components/ui/dropdown-menu'
import type { SetupApiError } from '../api'
import { useIssueRadar } from '../context'
import { relativeTimeOrDate } from '../lib/format'
import { safeHttpUrl } from '../../../lib/safeUrl'
import { ANSWER_CARD, crewLabel, errorCopy, FIX_CARD, PAGE_COPY, refusalText, TIER_CARD, tierText } from './issuesCopy'
import { answerRowOf, asksAnswer, needsYouApi, needsYouKey, rowOf, tierOptions, useNeedsYou } from './needsYouApi'

const ANSWER_BOX_ID = 'ee-answer-box'
const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all bg-accent text-accent-fg border-accent aria-disabled:opacity-60 aria-disabled:cursor-default'
const INPUT = 'bg-bg-elevated border border-border rounded-md px-3 py-2 text-text text-sm font-body outline-hidden flex-1 min-w-[240px] transition-colors focus:border-accent'

function Card({ title, body, children }: { title: string; body: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <div className="flex-1 min-w-[240px] text-[13px]">
        <div className="font-medium text-text-strong">{title}</div>
        {/* Text from the code host is shown as plain text. */}
        <div className="text-text">{body}</div>
      </div>
      <div className="flex-shrink-0 flex items-center gap-2">{children}</div>
    </div>
  )
}

/** What both halves do after a write: the list, the issue's row and the page read again. */
function useAfterWrite(onChanged: () => void) {
  const { active } = useIssueRadar()
  const client = useQueryClient()
  return () => {
    void client.invalidateQueries({ queryKey: needsYouKey(active) })
    void client.invalidateQueries({ queryKey: ['issue-radar-ee', 'issues'] })
    onChanged()
  }
}

/** A one-line box that posts a comment as the person; the text is cleared only after it was sent. */
function SendBox({ id, number, release, placeholder, label, onChanged }: {
  id?: string; number: number; release: boolean; placeholder: string; label: string; onChanged: () => void
}) {
  const { active } = useIssueRadar()
  const [text, setText] = useState('')
  const after = useAfterWrite(onChanged)
  // The answer is posted and only the crew was not told. The text is locked from here on: the retry
  // sends exactly what was posted and names the posted comment, so the route posts nothing and only
  // hands the issue back. Without an id (the code host gave none) the route finds the comment by its text.
  const [posted, setPosted] = useState<{ url: string | null; body: string; commentId?: number } | null>(null)
  // #632: the comment's address comes from the code host; only http(s) becomes a link.
  const postedUrl = posted?.url ? safeHttpUrl(posted.url) : null
  const send = useMutation({
    // The text is taken when it is sent: what is typed after that is not what was posted.
    mutationFn: (v: { body: string; commentId?: number }) => needsYouApi.answer(active, number, v.body, release, v.commentId),
    onSuccess: () => setText(''),
    onError: (e: SetupApiError, v) => {
      if (e.code === 'comment_posted_label_kept') {
        // A later 502 may name the comment where the first could not. Its address is the issue's, so the
        // first one (the comment's own, on GitHub) is kept.
        setPosted((was) => ({ url: was?.url ?? safeHttpUrl(e.extra.url ?? ''), body: v.body, commentId: e.extra.comment_id ?? was?.commentId }))
      } else if (e.code === 'comment_not_matched') {
        // The comment named is not this answer: that id is not sent again. The text is the person's to send anew.
        setPosted(null)
        setText(v.body)
      }
    },
    onSettled: after,
  })
  const [empty, setEmpty] = useState(false)
  const error = send.error
  const locked = send.isPending || !!posted
  const submit = () => {
    if (send.isPending) return
    if (posted) { send.mutate({ body: posted.body, commentId: posted.commentId }); return }
    setEmpty(!text.trim())
    if (text.trim()) send.mutate({ body: text.trim() })
  }
  // The list is built from caches and may show the row a little longer: the box goes once the answer is sent.
  if (send.isSuccess && release) {
    return <div role="status" className="text-[13px] text-muted">{send.data.already_posted ? PAGE_COPY.answeredAlready : PAGE_COPY.answered}</div>
  }
  return (
    <>
      {/* In a narrow column the button drops under the box instead of squeezing it. */}
      <div className="flex flex-wrap items-center gap-2">
        <input
          id={id}
          type="text"
          value={posted ? posted.body : text}
          // Locked while it is sent and after a half-done answer: the retry must carry exactly what was posted.
          onChange={(e) => { if (!locked) setText(e.target.value) }}
          readOnly={locked}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) submit() }}
          placeholder={placeholder}
          aria-label={placeholder}
          className={INPUT}
        />
        <button type="button" className={BUTTON} aria-disabled={send.isPending || undefined} onClick={submit}>
          {send.isPending ? ANSWER_CARD.sending : posted ? PAGE_COPY.tellCrew : label}
        </button>
      </div>
      {postedUrl && !empty && (
        <a href={postedUrl} target="_blank" rel="noreferrer" className="mt-2 inline-block text-[13px] text-accent underline">{PAGE_COPY.postedAnswer}</a>
      )}
      {empty
        ? <div role="alert" className="mt-2 text-[13px] text-danger">{errorCopy('body_required')}</div>
        : error && <div role="alert" className="mt-2 text-[13px] text-danger">{refusalText(error)}</div>}
      {send.isSuccess && <div role="status" className="mt-2 text-[13px] text-muted">{PAGE_COPY.asked}</div>}
    </>
  )
}

export default function IssueNeedsYouCard({ number, onChanged }: { number: number; onChanged: () => void }) {
  const { active, repoLabels } = useIssueRadar()
  const data = useNeedsYou(active).data
  // #347: a crew's question on a step of a route in force is a Route row, and the card is the Answer card all the same.
  const row = rowOf(data, 'issue', number) ?? answerRowOf(data, number)
  const [asking, setAsking] = useState(false)
  const after = useAfterWrite(onChanged)
  // The tier is on the issue and only the label that asks for a person is still there. The list, read
  // again, shows the row as an answer (or not at all), so the tier menu is gone: the button that
  // finishes it comes from this, the route's own answer, and sends the same request again.
  const [kept, setKept] = useState<string | null>(null)
  const setTier = useMutation({
    mutationFn: (tier: string) => needsYouApi.setTier(active, number, tier),
    onSuccess: () => setKept(null),
    onError: (e: SetupApiError, tier) => {
      if (e.code === 'tier_set_label_kept') setKept(e.extra.tier ?? tier)
      // The route will not finish these from the same request: no button is left to press.
      else if (['tier_not_checked', 'already_tiered', 'not_a_tier'].includes(e.code)) setKept(null)
    },
    onSettled: after,
  })
  const shell = 'mt-3 rounded-lg border border-border bg-warn-subtle px-3 py-2.5'
  // A refused "Set the tier" is said even when the list, read again, no longer asks for a tier here:
  // the route's words would be lost. While the finish button stands, the sentence beside it says it.
  // "Send answer" is named only where the page shows it (the row waits for an answer).
  const tierError = setTier.error
  const tierRefusal = tierError && !(kept && tierError.code === 'tier_set_label_kept')
    ? (
      <div role="alert" className="mt-2 text-[13px] text-danger">
        {tierError.code === 'tier_not_checked' && asksAnswer(row) ? PAGE_COPY.tierNotCheckedAnswer : refusalText(tierError)}
      </div>
    )
    : null
  // Said while the list still shows the issue as a tier row, or no longer at all. A row that has
  // turned into a question of a crew gets its own card instead.
  if (setTier.isSuccess && !asksAnswer(row)) {
    return (
      <div className={shell} data-testid="ee-issue-needs-you">
        <div role="status" className="text-[13px] text-text">
          {PAGE_COPY.tierSet(tierText(setTier.variables), (data?.tiers?.design ?? []).some((t) => t.toLowerCase() === setTier.variables.toLowerCase()))}
        </div>
      </div>
    )
  }
  if (kept && !setTier.isSuccess) {
    return (
      <div className={shell} data-testid="ee-issue-needs-you">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div role="status" className="flex-1 min-w-[240px] text-[13px] text-text">{PAGE_COPY.tierKept(tierText(kept))}</div>
          <button type="button" className={BUTTON} aria-disabled={setTier.isPending || undefined} onClick={() => { if (!setTier.isPending) setTier.mutate(kept) }}>
            {setTier.isPending && <Loader2 size={13} className="animate-spin" aria-hidden="true" />}
            {setTier.isPending ? PAGE_COPY.tierFinishing : PAGE_COPY.tierFinish}
          </button>
        </div>
        {tierRefusal}
      </div>
    )
  }
  if (row?.kind === 'fix') {
    // #100 / #48 item 3: a crew wrote "Decision for a person: <what>". Nothing to answer: the <what> is the task.
    return (
      <div className={shell} data-testid="ee-issue-needs-you">
        <Card title={FIX_CARD.title(crewLabel(row.crew?.name) || undefined)} body={row.reason}>{null}</Card>
        {tierRefusal}
      </div>
    )
  }
  if (!asksAnswer(row) && row?.kind !== 'set_tier') {
    return tierRefusal ? <div className={shell} data-testid="ee-issue-needs-you">{tierRefusal}</div> : null
  }

  if (row && asksAnswer(row)) {
    return (
      <div className={shell} data-testid="ee-issue-needs-you">
        <Card title={ANSWER_CARD.title(crewLabel(row.crew?.name) || undefined)} body={ANSWER_CARD.body}>
          <button type="button" className={BUTTON} onClick={() => document.getElementById(ANSWER_BOX_ID)?.focus()}>
            <MessageSquare size={13} aria-hidden="true" />{ANSWER_CARD.answer}
          </button>
        </Card>
        {tierRefusal}
      </div>
    )
  }

  if (!row) return null
  const tiers = tierOptions(data?.tiers, repoLabels.map((l) => l.name))
  return (
    <div className={shell} data-testid="ee-issue-needs-you">
      <Card title={TIER_CARD.title} body={TIER_CARD.body(row.reason)}>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button type="button" className={BUTTON} aria-disabled={setTier.isPending || undefined}>
              {setTier.isPending && <Loader2 size={13} className="animate-spin" aria-hidden="true" />}
              {TIER_CARD.setTier}<ChevronDown size={13} aria-hidden="true" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {tiers.length === 0 && <DropdownMenuItem disabled>{PAGE_COPY.noTiers}</DropdownMenuItem>}
            {tiers.map((t) => (
              <DropdownMenuItem key={t} onSelect={() => { if (!setTier.isPending) setTier.mutate(t) }}>{tierText(t)}</DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <button type="button" className="text-[13px] text-accent underline cursor-pointer bg-transparent" aria-expanded={asking} onClick={() => setAsking((v) => !v)}>
          {TIER_CARD.askReporter}
        </button>
      </Card>
      {tierRefusal}
      {asking && (
        <div className="mt-2.5 pt-2.5 border-t border-border">
          <SendBox number={number} release={false} placeholder={PAGE_COPY.askPlaceholder} label={PAGE_COPY.sendQuestion} onChanged={onChanged} />
        </div>
      )}
    </div>
  )
}

/** The crew's question and the answer box, first in the page's body. Nothing on any other issue. */
export function IssueQuestion({ number, onChanged }: { number: number; onChanged: () => void }) {
  const { active } = useIssueRadar()
  const row = answerRowOf(useNeedsYou(active).data, number)
  if (!row) return null
  return (
    <div className="mb-6 flex flex-col gap-3" data-testid="ee-issue-question">
      {row.reason && (
        <div className="rounded-xl border border-accent bg-bg-elevated shadow-sm p-4">
          <div className="flex items-center gap-2 text-[13px]">
            <span className="font-semibold text-text-strong">{crewLabel(row.crew?.name) || PAGE_COPY.someCrew}</span>
            <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-accent-subtle text-accent">{PAGE_COPY.crewMark}</span>
            {row.at && <span className="text-muted text-[12px]">· {relativeTimeOrDate(row.at)}</span>}
          </div>
          {/* Text from the code host: plain text, never markup. */}
          <div className="mt-2 text-[13.5px] leading-[1.7] text-text whitespace-pre-line">{row.reason}</div>
        </div>
      )}
      <div className="rounded-xl border border-border bg-bg-elevated shadow-sm p-3">
        <SendBox id={ANSWER_BOX_ID} number={number} release placeholder={PAGE_COPY.answerPlaceholder(row.crew?.name)} label={ANSWER_CARD.send} onChanged={onChanged} />
      </div>
    </div>
  )
}

/**
 * EE: the card on an issue that is too large to build without a design, under the
 * page's header row. It follows the design of the issue (`GET /design`):
 *
 *   - no design yet: why it needs the person and "Design in chat" (in place of
 *     Investigate, which such an issue does not have);
 *   - a chat is at work: whom the chat acts as, and "Open the design chat";
 *   - design ready: the design file, its branch, the numbered steps, and the one
 *     button "Hand over to the factory";
 *   - the hand-over under way: the steps that are issues already, and "Continue";
 *   - handed over: `DesignProgressCard` (`DesignPartsPanel.tsx`) takes over.
 *
 * The chat is the ordinary chat page (`designSession.ts`). The hand-over is the
 * person's click here, pinned to the published commit this card showed; it is never
 * something typed in the chat, and nothing is written into the chat after it. A step's
 * title comes from the chat and is shown as plain text; its text is the issue's whole
 * text and is shown as Markdown, with the renderer of an issue's description (#768).
 *
 * Not shown, and Investigate stays: an issue without a design tier and without a
 * design; a closed issue whose design was not handed over; a repository that is not
 * set up for the crews.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Circle, FileText, Loader2, Send, Sparkles, UserCheck } from 'lucide-react'
import type { ReactNode } from 'react'

import type { RepoRef } from '../api'
import RefMarkdown from '../components/RefMarkdown'
import { useIssueRadar } from '../context'
import { designApi, designKey, designTierOf, designUnavailable, isDraft, isHandedOver, onRepoHost, useDesign, useScopeLabel, useTiers, type Design } from './designApi'
import DesignOtherChats from './DesignOtherChats'
import DesignOrder from './DesignOrder'
import { DesignProgressCard } from './DesignPartsPanel'
import { useDesignChat } from './designSession'

/** #583: a step's text is its whole issue, Markdown. The card shows it in full (the text the
 *  hand-over posts as the person), as written; a value that is not text shows nothing. */
function stepText(text: unknown): string {
  return typeof text === 'string' ? text.replace(/\r\n/g, '\n').trim() : ''
}
import { needsYouKey } from './needsYouApi'
import { DESIGN_CARD, DESIGN_CHAT, DESIGN_READY, designRefusal, HANDED_OVER, tierText } from './issuesCopy'

const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all'
const PRIMARY = `${BUTTON} bg-accent text-accent-fg border-accent aria-disabled:opacity-60 aria-disabled:cursor-default`
const PLAIN = `${BUTTON} border-border bg-transparent text-text hover:bg-bg-hover aria-disabled:opacity-60 aria-disabled:cursor-default`
const PILL = 'text-[10px] px-1.5 py-0.5 rounded-full border border-border text-muted whitespace-nowrap'

/** What the card shows for this issue, or null for no card. One rule for the card and for hiding Investigate. */
function useShown(ref: RepoRef, number: number, labels: readonly string[], state: string) {
  const tiers = useTiers(ref)
  const scope = useScopeLabel(ref)
  const tier = designTierOf(labels, tiers)
  const open = state === 'open'
  const query = useDesign(ref, number, open && !!tier)
  const design = query.data?.design ?? null
  if (designUnavailable(query.error)) return null
  // A closed issue is not designed any further; what was handed over stays.
  const shown = open ? !!design || !!tier : !!design && !isDraft(design)
  // #167: with `scope.mode: own` the steps also get the factory's label; the card names it.
  const scopeLabel = scope && scope.toLowerCase() !== (tiers?.part ?? '').toLowerCase() ? scope : ''
  return shown ? { query, design, tier, partTier: tiers?.part ? tierText(tiers.part) : '', scopeLabel } : null
}

/** Whether the issue is designed, not investigated. */
export function useIsDesignIssue(ref: RepoRef, number: number, labels: readonly string[], state: string): boolean {
  return useShown(ref, number, labels, state) !== null
}

function ActsAs({ login, repo }: { login: string; repo: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 px-2 py-[2px] rounded-full text-[12px] font-medium bg-accent-subtle text-accent max-w-full" data-testid="ee-design-acts-as">
      <UserCheck size={12} className="shrink-0" aria-hidden="true" /><span className="truncate">{DESIGN_CHAT.actsAs(login, repo)}</span>
    </span>
  )
}

/** The design file and its branch: one line, as text. */
function FileLine({ design }: { design: Design }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-[13px] text-text">
      <FileText size={14} className="shrink-0 text-accent" aria-hidden="true" />
      <code className="break-all">{design.design_path}</code>
      <span className="text-muted">{DESIGN_READY.onBranch}</span>
      <code className="break-all">{design.branch}</code>
    </div>
  )
}

/** A step's issue: its number, a link when the gateway's address for it is on the repository's own code host. */
function IssueRef({ number, url, repoRef }: { number: number; url?: string | null; repoRef: RepoRef }) {
  const href = onRepoHost(url, repoRef)
  return href
    ? <a href={href} target="_blank" rel="noreferrer noopener" className="font-bold text-accent hover:underline">#{number}</a>
    : <span className="font-bold text-accent">#{number}</span>
}

/** What a refused action says; *during* is the action that was refused. */
function Refusal({ error, during = 'chat' }: { error: unknown; during?: 'chat' | 'handover' }) {
  const { active, openSettings } = useIssueRadar()
  if (!error) return null
  // No token of the person's (#32): the refusal leads to the line that takes it, "Your account"
  // in the repository's settings, which is not green in that case either.
  const addToken = (error as { code?: string }).code === 'operator_missing' && active && openSettings
  return (
    <div role="alert" className="mt-2 text-[13px] text-danger" data-testid="ee-design-error">
      {designRefusal(error, during)}
      {addToken ? (
        <>{' '}
          <button type="button" className="underline text-accent cursor-pointer" data-testid="ee-design-add-token"
            onClick={() => openSettings({ kind: 'repo', ...active })}>{DESIGN_CHAT.addToken}</button>
        </>
      ) : null}
    </div>
  )
}

export default function DesignCard({ repoRef, number, title, labels, state }: {
  repoRef: RepoRef; number: number; title: string; labels: readonly string[]; state: string
}) {
  const shown = useShown(repoRef, number, labels, state)
  // Not known yet whether a design exists: nothing to press. A read that failed still offers the
  // chat: the start reuses a design that exists and its chat.
  if (!shown || shown.query.isPending) return null
  // Only an issue with a card reaches the chat: the page is also rendered where there is no chat
  // store. Keyed by the repository too: what was pressed for one issue never carries to another.
  return (
    <Card
      key={designKey(repoRef, number).join(' ')} repoRef={repoRef} number={number} title={title} design={shown.design} tier={shown.tier}
      partTier={shown.partTier} scopeLabel={shown.scopeLabel} refetch={() => { void shown.query.refetch() }}
    />
  )
}

function Card({ repoRef, number, title, design, tier, partTier, scopeLabel, refetch }: {
  repoRef: RepoRef; number: number; title: string; design: Design | null; tier: string | undefined; partTier: string; scopeLabel: string
  refetch: () => void
}) {
  const client = useQueryClient()
  const chat = useDesignChat()
  const repo = `${repoRef.owner}/${repoRef.repo}`

  const handover = useMutation({
    // Pinned to what the card showed when the button was pressed.
    mutationFn: (shown: { head: string; digest: string }) => designApi.handover(repoRef, number, shown),
    onSuccess: (answer) => {
      client.setQueryData(designKey(repoRef, number), answer)
      // The steps are issues now: the list and the needs-you rows are read again.
      void client.invalidateQueries({ queryKey: needsYouKey(repoRef) })
      void client.invalidateQueries({ queryKey: ['issue-radar-ee', 'issues'] })
    },
    // A design that changed, or a hand-over cut short: read what is there now.
    onError: refetch,
  })

  // A new chat is started only while the design is still written.
  const openChat = () => { if (!chat.busy) void chat.open(repoRef, number, title, design, !design || isDraft(design)) }
  const chatButton = (label: string, primary: boolean, icon?: ReactNode) => (
    <button type="button" className={primary ? PRIMARY : PLAIN} aria-disabled={chat.busy || undefined} aria-busy={chat.busy || undefined} onClick={openChat} data-testid="ee-design-chat">
      {chat.busy ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : icon}{chat.busy ? DESIGN_CHAT.opening : label}
    </button>
  )

  if (!design) {
    return (
      <div className="mt-3 rounded-lg border border-border bg-accent-subtle px-3 py-2.5" data-testid="ee-design-card" data-state="none">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div className="flex-1 min-w-[240px] text-[13px]">
            <div className="font-medium text-text-strong">{DESIGN_CARD.title}</div>
            <div className="text-text">{DESIGN_CARD.body(tier)}</div>
          </div>
          <div className="flex-shrink-0 flex items-center gap-2">{chatButton(DESIGN_CARD.design, true, <Sparkles size={13} aria-hidden="true" />)}</div>
        </div>
        <Refusal error={chat.error} />
      </div>
    )
  }

  // Past the hand-over: the steps and the last merge request.
  if (isHandedOver(design)) {
    return (
      <DesignProgressCard
        repoRef={repoRef} number={number} design={design}
        chat={chatButton(DESIGN_CHAT.open, false)} chatError={<Refusal error={chat.error} />}
      />
    )
  }

  const login = design.by || ''
  // While the chat can still publish (the design is written, or waits for its hand-over): the chats
  // that are not the design's own, and the button that forgets them.
  const others = <DesignOtherChats repoRef={repoRef} number={number} design={design} />
  if (design.state === 'designing') {
    return (
      <div className="mt-3 rounded-lg border border-border bg-accent-subtle px-3 py-2.5" data-testid="ee-design-card" data-state="designing">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div className="flex-1 min-w-[240px] text-[13px]">
            <div className="font-medium text-text-strong">{DESIGN_CHAT.designingTitle}</div>
            <div className="text-text">{DESIGN_CHAT.designingBody}</div>
          </div>
          <div className="flex-shrink-0 flex items-center gap-2">{chatButton(DESIGN_CHAT.open, true, <Sparkles size={13} aria-hidden="true" />)}</div>
        </div>
        {login ? <div className="mt-2"><ActsAs login={login} repo={repo} /></div> : null}
        <Refusal error={chat.error} />
        {others}
      </div>
    )
  }

  // What the hand-over is pinned to. No commit: nothing is published. A commit without a digest:
  // this gateway has no hand-over yet.
  const shown = design.head && design.digest ? { head: design.head, digest: design.digest } : null
  const whyNot = shown ? '' : design.head ? DESIGN_READY.noHandover : DESIGN_READY.notPublished
  const url = onRepoHost(design.design_url, repoRef)
  const read = url ? (
    <a href={url} target="_blank" rel="noreferrer noopener" className={PLAIN} data-testid="ee-design-read">
      <FileText size={13} aria-hidden="true" />{DESIGN_READY.readDesign}
    </a>
  ) : null

  if (design.state === 'proposed') {
    const busy = handover.isPending
    return (
      <div className="mt-3 rounded-xl border border-border bg-bg-elevated shadow-sm p-4" data-testid="ee-design-card" data-state="proposed">
        <div className="flex flex-wrap items-center gap-2 mb-2">
          <div className="text-[13px] font-semibold text-text-strong">{DESIGN_READY.title}</div>
          {login ? <span className="ml-auto min-w-0"><ActsAs login={login} repo={repo} /></span> : null}
        </div>
        <FileLine design={design} />
        <div className="mt-3 text-[12px] text-muted mb-1">{DESIGN_READY.steps(design.parts.length)}</div>
        {/* role: a list without markers is still a list to a screen reader. */}
        <ol role="list">
          {design.parts.map((p) => (
            <li key={p.n} className="py-1.5 border-t border-border text-[13px]">
              <div className="flex items-center gap-2">
                <span className="text-muted w-5 shrink-0">{p.n}</span>
                <span className="flex-1 min-w-0 text-text break-words">{p.title}</span>
                {/* #348: the order the hand-over posts as the route. */}
                {Array.isArray(p.after) ? <span className="text-[12px] text-muted shrink-0" data-testid="ee-design-after">{DESIGN_READY.after(p.after)}</span> : null}
                {partTier ? <span className={PILL}>{partTier}</span> : null}
                {scopeLabel ? <span className={PILL}>{scopeLabel}</span> : null}
              </div>
              {/* #583, !612 GPT round 10: the hand-over posts each step's whole text as the person, so the
                  card shows it in full here, before the button, not only its first paragraph. #768: as
                  Markdown, with the renderer of an issue's description, so it reads as the issue will. */}
              {stepText(p.summary) ? (
                <div
                  className="mt-1 max-h-60 overflow-auto break-words text-[12px] text-muted"
                  style={{ marginLeft: '1.75rem' }}
                  data-testid="ee-design-step-text" tabIndex={0} role="region" aria-label={DESIGN_READY.stepText(p.n)}
                ><RefMarkdown content={stepText(p.summary)} /></div>
              ) : null}
            </li>
          ))}
        </ol>
        {/* #580: the order as a flowchart, the same the hand-over posts as the route, before the hand-over. */}
        <DesignOrder parts={design.parts} />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {/* Without a published commit there is nothing to pin the hand-over to. */}
          <button
            type="button" className={PRIMARY} aria-disabled={busy || !shown || undefined} aria-busy={busy || undefined} data-testid="ee-design-handover"
            title={whyNot || undefined} onClick={() => { if (!busy && shown) handover.mutate(shown) }}
          >
            {busy ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Send size={13} aria-hidden="true" />}
            {busy ? DESIGN_READY.handingOver : DESIGN_READY.handOver}
          </button>
          {read}
          {chatButton(DESIGN_READY.change, false)}
        </div>
        {whyNot ? <div className="mt-2 text-[12px] text-muted" data-testid="ee-design-why-not">{whyNot}</div> : null}
        {handover.error ? <Refusal error={handover.error} during="handover" /> : <Refusal error={chat.error} />}
        {others}
      </div>
    )
  }

  // The hand-over is under way, or stopped part of the way: some steps are issues already.
  return (
    <div className="mt-3 rounded-xl border border-border bg-bg-elevated shadow-sm p-4" data-testid="ee-design-card" data-state={design.state}>
      <div className="text-[13px] font-semibold text-text-strong mb-2">{HANDED_OVER.titleUnderWay}</div>
      <FileLine design={design} />
      <ul role="list" className="mt-3">
        {design.parts.map((p) => (
          <li key={p.n} className="flex items-center gap-2.5 py-1.5 border-t border-border text-[13px]">
            <Circle size={14} className="shrink-0 text-muted" aria-hidden="true" />
            {p.issue ? <IssueRef number={p.issue} url={p.issue_url} repoRef={repoRef} /> : null}
            <span className="flex-1 min-w-0 text-text break-words">{p.title}</span>
            {p.tier ? <span className={PILL}>{tierText(p.tier)}</span> : null}
          </li>
        ))}
      </ul>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button" className={PRIMARY} aria-disabled={handover.isPending || !shown || undefined} aria-busy={handover.isPending || undefined} data-testid="ee-design-handover"
          onClick={() => { if (!handover.isPending && shown) handover.mutate(shown) }}
        >
          {handover.isPending ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : null}
          {handover.isPending ? DESIGN_READY.handingOver : HANDED_OVER.continue}
        </button>
        {read}
        {chatButton(DESIGN_CHAT.open, false)}
      </div>
      {handover.error ? <Refusal error={handover.error} during="handover" /> : null}
      {/* Without a refusal: what the design itself shows is left to do. */}
      {!handover.error && !handover.isPending ? (
        <div role="status" className="mt-2 text-[13px] text-text" data-testid="ee-design-unfinished">
          {design.parts.some((p) => !p.issue) ? HANDED_OVER.stepsLeft : HANDED_OVER.unfinished}
        </div>
      ) : null}
      {handover.error ? null : <Refusal error={chat.error} />}
    </div>
  )
}

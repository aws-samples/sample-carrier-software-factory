/**
 * EE: a handed-over design on its issue's page, until its last merge request.
 *
 *   - `DesignProgressCard`, under the page's header row: "With the crews" while the
 *     steps are built; "All N steps are built" with the ONE button that asks the
 *     gateway to open the last merge request; then that merge request, open; then
 *     merged.
 *   - `DesignPartsPanel` (default), first in the page's body: the steps in the order
 *     the gateway gives them, each with its issue, its crew, its state and its
 *     merge request.
 *
 * Both read the one `GET /design` answer. Nothing here is counted or concluded on
 * the page: a step is merged, all steps are built, the last merge request is open
 * or merged only when the gateway says so. The page offers neither an approval nor
 * a merge: the last merge request is merged after a named person approves it, like
 * any other, and that happens on its own page.
 *
 * An address from the gateway is a link only when it is on the repository's own
 * code host (`onRepoHost`); text from the code host (a step's title, a crew's name)
 * is shown as text.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Circle, CircleAlert, CircleCheck, CircleDashed, CircleSlash, FileText, GitPullRequest, Loader2, LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'

import type { RepoRef } from '../api'
import { useIssueRadar } from '../context'
import { changeUrlFor, providerDefaultHost, providerTerms } from '../lib/links'
import { designApi, designKey, isHandedOver, onRepoHost, useDesign, type Design, type DesignPart } from './designApi'
import { DESIGN_FINAL, DESIGN_PARTS, DESIGN_READY, finalRefusal, partState, type PartState, type Words } from './issuesCopy'
import { mergerSilent } from './needsYouApi'
import { i18nT } from '../../../i18n/t'
import { needsYouKey } from './needsYouApi'
import { agoText } from './RepoSetupBlock'

const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all'
const PRIMARY = `${BUTTON} bg-accent text-accent-fg border-accent aria-disabled:opacity-60 aria-disabled:cursor-default`
const PLAIN = `${BUTTON} border-border bg-transparent text-text hover:bg-bg-hover`
const LINK = 'text-accent hover:underline'
/** How long the answer of `POST /design/final` stands against an older reading: the gateway's cache of the code host, and one more read. */
const FRESH_MS = 120_000

const ICON: Record<PartState, { Icon: typeof Circle; tone: string }> = {
  proposed: { Icon: Circle, tone: 'text-muted' },
  waiting: { Icon: CircleDashed, tone: 'text-muted' },
  building: { Icon: LoaderCircle, tone: 'text-accent' },
  pull_open: { Icon: GitPullRequest, tone: 'text-accent' },
  needs_you: { Icon: CircleAlert, tone: 'text-warn' },
  merged: { Icon: CircleCheck, tone: 'text-ok' },
  closed: { Icon: CircleSlash, tone: 'text-muted' },
}

/** The words of this code host: "merge request" on GitLab, "pull request" on GitHub. */
function wordsOf(ref: RepoRef): Words {
  const terms = providerTerms(ref)
  return { changeRequest: terms.changeRequest, changeRequestPlural: terms.changeRequestPlural }
}

/** A box under the header row: what stands, and at most one action beside it. */
function Box({ tone, state, final, title, body, children, below }: {
  tone: string; state: string; final?: string; title: string; body: string; children?: ReactNode; below?: ReactNode
}) {
  return (
    <div className={`mt-3 rounded-lg border border-border ${tone} px-3 py-2.5`} data-testid="ee-design-progress" data-state={state} data-final={final}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="flex-1 min-w-0 text-[13px]" style={{ flexBasis: 320 }}>
          <div className="font-medium text-text-strong">{title}</div>
          <div className="text-text break-words">{body}</div>
        </div>
        {/* In a narrow window the buttons go under the text, and under each other where one row is too narrow (`10d`). */}
        {children ? <div className="max-w-full flex flex-wrap items-center gap-2">{children}</div> : null}
      </div>
      {below}
    </div>
  )
}

/** The card of a design past its hand-over. *chat* is the "Open the design chat" button of the design card, *chatError* what its last press said. */
export function DesignProgressCard({ repoRef, number, design: polled, chat, chatError }: {
  repoRef: RepoRef; number: number; design: Design; chat: ReactNode; chatError?: ReactNode
}) {
  const client = useQueryClient()
  const ctx = useIssueRadar()
  const words = wordsOf(repoRef)
  const sigil = providerTerms(repoRef).sigil

  const open = useMutation({
    mutationFn: () => designApi.final(repoRef, number),
    onSuccess: async (answer) => {
      // A reading that left before the answer must not put the older state back.
      await client.cancelQueries({ queryKey: designKey(repoRef, number) })
      client.setQueryData(designKey(repoRef, number), { design: answer.design })
      // The new merge request is a row of the lists now.
      void client.invalidateQueries({ queryKey: needsYouKey(repoRef) })
      void client.invalidateQueries({ queryKey: ['issue-radar-ee', 'pulls'] })
    },
    // What the gateway refused may have changed what stands: read it again.
    onError: () => { void client.invalidateQueries({ queryKey: designKey(repoRef, number) }) },
  })

  // The gateway answered that the last merge request is open. Its `GET /design` keeps what it read
  // from the code host for up to a minute, so for a while a reading can still say "built": nothing
  // yet, an older one closed, or not known. For two minutes after the answer such a reading does not
  // replace it; one about this merge request or a newer one, or one that says open or merged, does.
  const opened = open.data?.design
  const openedPull = opened?.final?.pull ?? 0
  const fresh = Date.now() - open.submittedAt < FRESH_MS
  const design = opened?.state === 'final_open' && polled.state === 'built' && fresh && (polled.final?.pull ?? 0) < openedPull ? opened : polled
  const branch = design.branch || DESIGN_FINAL.branch
  const main = design.final?.target || DESIGN_FINAL.defaultBranch
  const pull = design.final?.pull ?? null
  const ref = pull ? `${sigil}${pull}` : ''

  const designUrl = onRepoHost(design.design_url, repoRef)
  const read = designUrl ? (
    <a href={designUrl} target="_blank" rel="noreferrer noopener" className={PLAIN} data-testid="ee-design-read">
      <FileText size={13} aria-hidden="true" />{DESIGN_READY.readDesign}
    </a>
  ) : null

  if (design.state === 'merged') {
    return (
      <Box tone="bg-ok-subtle" state="merged" title={DESIGN_FINAL.mergedTitle(main)} body={DESIGN_FINAL.mergedBody(ref, words)} below={chatError}>
        {read}{chat}
      </Box>
    )
  }

  if (design.state === 'final_open') {
    // The approval happens on the merge request's own page, not here.
    // The list of open ones holds it, whatever the list showed last. One opened by hand may not be in
    // the list the app read last: the list is read again.
    const show = () => {
      if (!pull) return
      void client.invalidateQueries({ queryKey: ['issue-radar-ee', 'pulls'] })
      ctx.setPrStateFilter('open'); ctx.setSelectedPull(pull); ctx.openPulls()
    }
    return (
      <Box tone="bg-warn-subtle" state="final_open" title={DESIGN_FINAL.openTitle(words)} body={DESIGN_FINAL.openBody(ref || DESIGN_FINAL.unnamed(words), branch, main, words, design.final?.opened_by)} below={chatError}>
        {pull ? <button type="button" className={PRIMARY} onClick={show} data-testid="ee-design-final-show">{DESIGN_FINAL.open(ref)}</button> : null}
        {chat}
      </Box>
    )
  }

  if (design.state === 'built') {
    const error = open.error as { code?: string } | null
    // Where the gateway could not open it: the code host's own page for it, on the repository's host only.
    const byHand = ['automation_cannot_open', 'no_step_crew', 'crew_auto_merge_on'].includes(error?.code ?? '') ? onRepoHost(design.final?.new_url, repoRef) : null
    const host = repoRef.host || providerDefaultHost(repoRef)
    const title = typeof design.total === 'number' ? DESIGN_PARTS.builtTitle(design.total) : DESIGN_FINAL.builtTitleNoCount
    // The gateway asked the code host and could not tell whether a last merge request exists or
    // where it stands: the page says so, calls nothing merged and asks nothing of the person.
    if (design.final?.known === false) {
      return (
        <Box tone="bg-warn-subtle" state="built" final="unknown" title={title} body={DESIGN_FINAL.unknownBody(branch, main, host, words)} below={chatError}>
          {chat}
        </Box>
      )
    }
    // One was closed without a merge: opening a new one is the person's again.
    const closed = design.final?.state === 'closed' && !!ref
    // The code host was not asked (an older gateway, or no default branch recorded yet): one opened by
    // hand may exist, so the page does not say that there is none.
    const unchecked = !closed && design.final?.known !== true
    return (
      <Box
        tone="bg-warn-subtle" state="built" final={closed ? 'closed' : unchecked ? 'unchecked' : 'none'} title={title}
        body={closed ? DESIGN_FINAL.closedBody(ref, branch, main, words) : unchecked ? DESIGN_FINAL.uncheckedBody(branch, main, words) : DESIGN_FINAL.builtBody(branch, main, words)}
        below={(
          <>
            {error ? (
              <div role="alert" className="mt-2 text-[13px] text-danger" data-testid="ee-design-final-error">
                {finalRefusal(error, words)}
                {byHand ? <>{' '}<a href={byHand} target="_blank" rel="noreferrer noopener" className="underline text-accent" data-testid="ee-design-final-by-hand">{DESIGN_FINAL.openByHand(host, words)}</a></> : null}
              </div>
            ) : null}
            {chatError}
          </>
        )}
      >
        <button
          type="button" className={PRIMARY} aria-disabled={open.isPending || undefined} aria-busy={open.isPending || undefined}
          onClick={() => { if (!open.isPending) open.mutate() }} data-testid="ee-design-final"
        >
          {open.isPending ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <GitPullRequest size={13} aria-hidden="true" />}
          {open.isPending ? DESIGN_FINAL.opening : DESIGN_PARTS.openFinal(main, words)}
        </button>
        {chat}
      </Box>
    )
  }

  // Handed over: the crews build the steps.
  // Without a time of the hand-over the sentence that states it is left out.
  const body = design.handed_over_at
    ? DESIGN_PARTS.withCrewsBody(agoText(design.handed_over_at), branch, main, words)
    : DESIGN_FINAL.crewsBody(branch, main, words)
  return (
    <Box tone="bg-ok-subtle" state="handed_over" title={DESIGN_PARTS.withCrewsTitle} body={body} below={chatError}>
      {read}{chat}
    </Box>
  )
}

function PartRow({ part, repoRef, words, sigil }: { part: DesignPart; repoRef: RepoRef; words: Words; sigil: string }) {
  // A state the gateway did not send, or one this version does not know, is not given a meaning.
  const state = part.state as PartState
  const known = !!part.state && Object.hasOwn(ICON, part.state)
  const { Icon, tone } = known ? ICON[state] : { Icon: Circle, tone: 'text-muted' }
  const issueUrl = onRepoHost(part.issue_url, repoRef)
  // Built here from the repository's own address, as for any merge request.
  const pullUrl = part.pull ? onRepoHost(changeUrlFor(repoRef, part.pull), repoRef) : null
  return (
    <li className="flex flex-wrap items-center gap-x-2.5 gap-y-1 py-2 border-t border-border text-[13px]" data-testid={`ee-design-part-${part.n}`} data-state={part.state ?? ''}>
      <Icon size={15} className={`shrink-0 ${tone}`} aria-hidden="true" />
      {part.issue ? (
        issueUrl
          ? <a href={issueUrl} target="_blank" rel="noreferrer noopener" className={`font-bold flex-shrink-0 ${LINK}`}>#{part.issue}</a>
          : <span className="font-bold text-accent flex-shrink-0">#{part.issue}</span>
      ) : null}
      <span className="flex-1 min-w-[160px] text-text leading-snug break-words">{part.title}</span>
      {/* The crew and the state stay together: beside the title where there is room, under it where there is not. */}
      <span className="ml-auto flex-shrink-0 flex items-baseline gap-x-4 text-[12px] text-muted">
        {part.crew?.name ? <span>{DESIGN_FINAL.crew(part.crew.name)}</span> : null}
        <span className="text-right" style={{ minWidth: 130 }}>
          {known ? partState(state, words) : DESIGN_FINAL.stateUnknown}
          {part.pull ? (
            <>{' '}{pullUrl
              ? <a href={pullUrl} target="_blank" rel="noreferrer noopener" className={LINK}>{sigil}{part.pull}</a>
              : <span>{sigil}{part.pull}</span>}</>
          ) : null}
        </span>
      </span>
    </li>
  )
}

/** The steps of a handed-over design. Nothing on any other issue. */
export default function DesignPartsPanel({ repoRef, number }: { repoRef: RepoRef; number: number }) {
  const query = useDesign(repoRef, number, false)
  const design = query.data?.design
  if (!design || !isHandedOver(design)) return null
  const words = wordsOf(repoRef)
  return (
    <section className="mb-6 rounded-xl border border-border bg-bg-elevated shadow-sm p-4 flex flex-col" data-testid="ee-design-parts" aria-label={DESIGN_PARTS.panelTitle}>
      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
        <h2 className="text-[12px] font-semibold text-muted uppercase tracking-[.05em]">{DESIGN_PARTS.panelTitle}</h2>
        <div className="text-[11px] text-muted truncate" data-testid="ee-design-parts-hint">
          {DESIGN_FINAL.hint(design.merged, design.total, design.branch)}
        </div>
      </div>
      {query.isError ? <div role="status" className="mb-2 text-[12px] text-warn" data-testid="ee-design-parts-stale">{DESIGN_FINAL.stale}</div> : null}
      {/* "Closed without a merge" is a wrong state when nothing told the app what was merged. */}
      {mergerSilent(design.merger_report) && design.parts.some((p) => p.state === 'closed')
        ? <div role="status" className="mb-2 text-[12px] text-warn" data-testid="ee-design-parts-no-report">{i18nT('apps.issueRadarEe.mergerReport.closed_step')}</div>
        : null}
      <ol role="list" className="flex flex-col">
        {design.parts.map((p) => <PartRow key={p.n} part={p} repoRef={repoRef} words={words} sigil={providerTerms(repoRef).sigil} />)}
      </ol>
    </section>
  )
}

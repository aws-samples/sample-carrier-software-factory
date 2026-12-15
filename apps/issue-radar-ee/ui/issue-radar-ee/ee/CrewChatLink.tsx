/**
 * EE (#662): "<crew>'s chat" on the page of an issue or a merge request that a crew of this
 * gateway works on. A click switches to that crew's chat, the same switch as the crew's page
 * (`views/CrewPageView.tsx`, `openSession`): it sends no message, makes no chat and writes
 * nothing to the code host. When the crew's chat no longer exists it says so, as that page does.
 *
 * Which crew: the crews' work items of this repository on this gateway (`GET /crew/fabric`,
 * the Pipeline's own read), an item in a live phase whose issue is the page's (`number`) or
 * whose merge request is the page's (`pr_number`); the crew from the crew list of the same
 * repository (`useIssueRadar().crews`), not retired. A crew of another gateway is in neither,
 * so there is no button: this gateway does not know where its chat is.
 *
 * As `RouteChatButton`: the host's hooks (the store, `useNavigate`) are read only by `Run`,
 * which the press mounts, so the pages render outside the host too (their upstream tests).
 */
import { useQuery } from '@tanstack/react-query'
import { Bot, Loader2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { i18nT } from '../../../i18n/t'
import { TERMINAL_PHASES, type Crew, type RepoRef } from '../api'
import { useIssueRadar } from '../context'
import { repoScopeKey } from '../lib/links'
import { autoTriagePipelineApi, type CrewFabricItem } from '../pipeline/api'
import { switchSlot } from './chatSlice'
import { useNavigate } from './router'
import { useAppDispatch } from './store'

export const CREW_CHAT = {
  button: (name: string) => `${name}'s chat`,
  hint: (name: string) => `Open the chat of crew ${name}, which works on this. Nothing is sent to it.`,
  opening: 'Opening…',
}

/** The crew of this gateway that works on the page's issue (`kind: 'issue'`) or merge
 * request (`kind: 'pull'`), or `null`. */
export function crewOnIt(items: readonly CrewFabricItem[] | undefined, crews: readonly Crew[] | undefined,
  kind: 'issue' | 'pull', number: number): Crew | null {
  const live = (items ?? []).filter((it) => !TERMINAL_PHASES.has(it.phase)
    && (kind === 'issue' ? it.number === number : it.pr_number === number))
  for (const it of live) {
    const crew = (crews ?? []).find((c) => c.id === it.crew_id && !c.retired_at && c.slot_key)
    if (crew) return crew
  }
  return null
}

const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all border-border bg-transparent text-text hover:bg-bg-hover aria-disabled:opacity-60 aria-disabled:cursor-default'

/** Switches to the crew's chat once, when mounted. Draws nothing. */
function Run({ slot, onDone }: { slot: string; onDone: (gone: boolean) => void }) {
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const started = useRef(false) // a development remount must not switch twice
  useEffect(() => {
    if (started.current) return
    started.current = true
    dispatch(switchSlot(slot)).unwrap()
      .then(() => { navigate('/chat'); onDone(false) }, () => { onDone(true) })
    // The press is what starts it: the props are those of that press.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return null
}

export default function CrewChatLink({ repoRef, kind, number, testId = 'ee-crew-chat' }: {
  repoRef: RepoRef; kind: 'issue' | 'pull'; number: number; testId?: string
}) {
  const { crews } = useIssueRadar()
  const fabric = useQuery({
    queryKey: ['issue-radar-pipeline', 'fabric', repoScopeKey(repoRef)],
    queryFn: () => autoTriagePipelineApi.crewFabric(repoRef),
    staleTime: 30_000,
  })
  const [run, setRun] = useState<number | null>(null)
  const [gone, setGone] = useState(false)
  const crew = crewOnIt(fabric.data?.items, crews, kind, number)
  if (!crew) return null
  const busy = run !== null
  return (
    <span className="inline-flex flex-col items-start">
      <button
        type="button" className={BUTTON} title={CREW_CHAT.hint(crew.name)} data-testid={testId}
        aria-disabled={busy || undefined} aria-busy={busy || undefined}
        onClick={() => { if (!busy) { setGone(false); setRun((n) => (n ?? 0) + 1) } }}
      >
        {busy ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Bot size={13} aria-hidden="true" />}
        {busy ? CREW_CHAT.opening : CREW_CHAT.button(crew.name)}
      </button>
      {run !== null ? <Run key={run} slot={crew.slot_key} onDone={(g) => { setGone(g); setRun(null) }} /> : null}
      {gone
        ? <span role="alert" className="mt-1 text-[12px] text-danger" data-testid={`${testId}-gone`}>
            {i18nT('apps.issueRadar.views.crews.page.session_gone')}
          </span>
        : null}
    </span>
  )
}

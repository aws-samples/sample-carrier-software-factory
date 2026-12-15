/**
 * EE (#660): "Chat about this MR", beside Review on an open merge request.
 *
 * It opens an ordinary chat of this gateway, the way "Finish the upgrade" opens one
 * (`openFactoryChat`): the chat acts as the person, not as a crew. The gateway builds its title
 * and first message (`POST /pull/chat`, backend `ee_mr_chat.py`): the repository, the merge
 * request and its link, its branches, the issue it closes and the AI review, then what the
 * agent does: its own copy of the source branch, the repository's own way to run it, and edits
 * pushed to the source branch as the person. Not on a merged or closed merge request.
 *
 * As `RouteChatButton`: the host's hooks (`useNavigate`, the store) are read only by `Run`,
 * which the press mounts, so the merge request page renders outside the host too (its
 * upstream tests).
 */
import { Loader2, MessagesSquare } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { setupCall, type RepoRef } from '../api'
import { providerTerms } from '../lib/links'
import { factoryStartError, openFactoryChat } from './factoryStart'
import { useNavigate } from './router'
import { useAppDispatch } from './store'

export interface MrChat { prompt: string; title: string; number: number; url: string | null }

export const mrChatApi = {
  build: (repo: RepoRef, number: number) => setupCall<MrChat>('POST', '/pull/chat', {
    owner: repo.owner, repo: repo.repo, ...(repo.provider ? { provider: repo.provider } : {}),
    ...(repo.host ? { host: repo.host } : {}), number,
  }),
}

export const MR_CHAT = {
  button: (abbr: string) => `Chat about this ${abbr}`,
  hint: (subject: string) => `Open a chat that brings this ${subject.toLowerCase()} up for you to try, and pushes the edits you agree to its branch as you`,
  opening: 'Opening the chat…',
}

/** An open merge request: the code host says open, and it is not merged. */
export const isOpenMr = (state: string | null | undefined, merged: boolean | null | undefined) => state === 'open' && !merged

const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all border-border bg-transparent text-text hover:bg-bg-hover aria-disabled:opacity-60 aria-disabled:cursor-default'

/** Asks the gateway for the message and opens the chat once, when mounted. Draws nothing. */
function Run({ repoRef, number, onDone }: { repoRef: RepoRef; number: number; onDone: (error: unknown) => void }) {
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const started = useRef(false) // a development remount must not open two chats
  useEffect(() => {
    if (started.current) return
    started.current = true
    // The gateway's answer first: it names the chat, and a refusal (a merge request merged
    // meanwhile) makes no session at all.
    mrChatApi.build(repoRef, number)
      .then((chat) => openFactoryChat(dispatch, navigate, chat.title, async () => chat.prompt))
      .then(() => { onDone(null) }, (e: unknown) => { onDone(e) })
    // The press is what starts it: the props are those of that press.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return null
}

export default function MrChatButton({ repoRef, number, state, merged }: {
  repoRef: RepoRef; number: number; state: string | null | undefined; merged: boolean | null | undefined
}) {
  const [run, setRun] = useState<number | null>(null)
  const [error, setError] = useState<unknown>(null)
  if (!isOpenMr(state, merged)) return null
  const busy = run !== null
  const abbr = repoRef.provider === 'gitlab' ? 'MR' : 'PR'
  return (
    <span className="inline-flex flex-col items-start">
      <button
        type="button" className={BUTTON} title={MR_CHAT.hint(providerTerms(repoRef).changeRequestTitle)}
        aria-disabled={busy || undefined} aria-busy={busy || undefined} data-testid="ee-mr-chat"
        onClick={() => { if (!busy) { setError(null); setRun((n) => (n ?? 0) + 1) } }}
      >
        {busy ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <MessagesSquare size={13} aria-hidden="true" />}
        {busy ? MR_CHAT.opening : MR_CHAT.button(abbr)}
      </button>
      {run !== null ? <Run key={run} repoRef={repoRef} number={number} onDone={(e) => { setError(e); setRun(null) }} /> : null}
      {error ? <span role="alert" className="mt-1 text-[12px] text-danger" data-testid="ee-mr-chat-error">{factoryStartError(error)}</span> : null}
    </span>
  )
}

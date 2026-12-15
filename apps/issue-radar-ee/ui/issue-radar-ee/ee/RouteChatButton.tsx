/**
 * EE (#441): "Open a chat", on an issue's page and on each row of the needs-you list that names an
 * issue. It opens a chat on this gateway about that issue and the route it belongs to
 * (`routeChat.ts`); the first message is built there from the issue and the deps.
 *
 * The hook that opens the chat reads the host's app context (`useNavigate`), which pages rendered
 * outside the host (the upstream tests of the issue page, the Overview) do not have. So the button
 * itself uses no host hook: the press mounts `Run`, which does, and which opens the chat once.
 */
import { Loader2, MessageSquare } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import type { RepoRef } from '../api'
import { ROUTE_CHAT } from './issuesCopy'
import { useRouteChat, type RouteChatTarget } from './routeChat'

const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all border-border bg-transparent text-text hover:bg-bg-hover aria-disabled:opacity-60 aria-disabled:cursor-default'

/** Opens the chat once, when mounted, and says how it went. Draws nothing. */
function Run({ repoRef, target, onDone }: { repoRef: RepoRef; target: RouteChatTarget; onDone: (failed: boolean) => void }) {
  const chat = useRouteChat()
  const started = useRef(false) // a development remount must not open two chats
  useEffect(() => {
    if (started.current) return
    started.current = true
    void chat.open(repoRef, target).then((ok) => onDone(!ok))
    // The press is what starts it: the props are those of that press.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return null
}

export default function RouteChatButton({ repoRef, target, className = '', testId = 'ee-route-chat' }: {
  repoRef: RepoRef; target: RouteChatTarget; className?: string; testId?: string
}) {
  const [run, setRun] = useState<number | null>(null)
  const [failed, setFailed] = useState(false)
  const busy = run !== null
  return (
    <span className={`inline-flex flex-col items-start ${className}`}>
      <button
        type="button" className={BUTTON} title={ROUTE_CHAT.hint} aria-disabled={busy || undefined} aria-busy={busy || undefined}
        data-testid={testId} onClick={() => { if (!busy) { setFailed(false); setRun((n) => (n ?? 0) + 1) } }}
      >
        {busy ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <MessageSquare size={13} aria-hidden="true" />}
        {busy ? ROUTE_CHAT.opening : ROUTE_CHAT.open}
      </button>
      {run !== null ? <Run key={run} repoRef={repoRef} target={target} onDone={(bad) => { setFailed(bad); setRun(null) }} /> : null}
      {failed ? <span role="alert" className="mt-1 text-[12px] text-danger" data-testid={`${testId}-error`}>{ROUTE_CHAT.failed}</span> : null}
    </span>
  )
}

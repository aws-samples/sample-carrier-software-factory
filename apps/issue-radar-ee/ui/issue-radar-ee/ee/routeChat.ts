/**
 * EE (#441, routes design section 5): open a chat about one issue and its route. It is the
 * ordinary Kiro Crew chat page: this module opens a session and leaves; it builds no chat.
 *
 * The chat is expendable (design D16): everything it does is on the code host. No record is
 * kept for it, so pressing the button again opens another chat. The issue's Investigate record
 * is the Investigate chat's and is never written here (as in `designSession.ts`).
 *
 * What it does, in order:
 *   1. read the deps of the repository (the route and the state of each step), through the
 *      page's own cache; a read that fails leaves the route out, it never stops the chat;
 *   2. build the first message (`routeChat.prompt.ts`) from the issue and that route;
 *   3. a session in the repository's folder of chats, in the person's trusted mode (#304);
 *   4. the first message, then the chat page. A session that took no message is removed.
 *
 * Navigation and the chat thunks come from the app's own stand-ins (`./router`, `./store`,
 * `./chatSlice`), as in `designSession.ts`.
 */
import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useState } from 'react'

import { sendTurn } from '../../../chat-core/transport/sendTurn'
import { settleSeedReceipt } from '../../../utils/seedReceipt'
import { issueRadarApi, type DepsResponse, type Issue, type RepoRef } from '../api'
import { useIssueRadar } from '../context'
import { repoChatFolder, truncate } from '../lib/agentSession'
import { providerDefaultHost, providerTerms, issueUrlFor, repoScopeKey } from '../lib/links'
import { routeStateWord } from '../lib/routeWords'
import { routeToDraw, stepState } from '../lib/routes'
import { createSlot, deleteSlot, requestSlotFolderOpen, switchSlot } from './chatSlice'
import { trustChat } from './factoryStart'
import { ROUTE_CHAT } from './issuesCopy'
import { buildRouteChatPrompt, type RouteChatInput, type RouteChatRoute } from './routeChat.prompt'
import { useNavigate } from './router'
import { useAppDispatch } from './store'

/** What the page knows of the issue it was pressed on; what it lacks is read from the loaded list. */
export interface RouteChatTarget {
  number: number
  title?: string
  state?: string
  labels?: readonly string[]
  url?: string
}

/** The route of *number* as the message tells it, or null when the issue is part of none. */
export function routeForPrompt(
  deps: DepsResponse | null, number: number, titleOf: (n: number) => string, changeRequest: string,
): RouteChatRoute | null {
  if (!deps) return null
  const route = routeToDraw(deps, number)
  if (!route) return null
  const edgeSteps = route.edges.flat()
  const steps = [...new Set([...route.steps, ...edgeSteps])]
  return {
    parent: route.parent,
    parentTitle: titleOf(route.parent),
    steps: steps.map((n) => ({ number: n, title: titleOf(n), state: routeStateWord(stepState(deps, n), changeRequest) })),
    edges: route.edges.map(([a, b]) => [a, b] as [number, number]),
    held: route.held,
  }
}

/** The whole input of the message for *target*. */
export function routeChatInput(
  ref: RepoRef, target: RouteChatTarget, known: readonly Issue[], deps: DepsResponse | null,
): RouteChatInput {
  const terms = providerTerms(ref)
  const listed = known.find((i) => i.number === target.number)
  const node = deps?.nodes[String(target.number)]
  const titleOf = (n: number) => {
    if (n === target.number && (target.title ?? listed?.title)) return (target.title ?? listed?.title) as string
    return deps?.nodes[String(n)]?.title ?? known.find((i) => i.number === n)?.title ?? ''
  }
  return {
    providerName: terms.providerName,
    changeRequest: terms.changeRequest,
    provider: ref.provider ?? 'github',
    host: ref.host || providerDefaultHost(ref),
    owner: ref.owner,
    repo: ref.repo,
    issue: {
      number: target.number,
      title: titleOf(target.number) || node?.title || '',
      url: target.url ?? listed?.url ?? issueUrlFor(ref, target.number),
      state: target.state ?? listed?.state ?? node?.state ?? 'open',
      labels: target.labels ?? listed?.labels ?? [],
    },
    route: routeForPrompt(deps, target.number, titleOf, terms.changeRequest),
  }
}

export function useRouteChat() {
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const client = useQueryClient()
  const { issues, repoSettings } = useIssueRadar()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  /** Open a chat about *target*. Resolves true once the chat page is open. */
  const open = useCallback(async (ref: RepoRef, target: RouteChatTarget): Promise<boolean> => {
    setBusy(true)
    setError(null)
    let empty: string | null = null // a session made here that holds no message yet
    try {
      // Without the deps the chat still opens, on the issue alone.
      const deps = await client.fetchQuery({
        queryKey: ['issue-radar-ee', 'deps', repoScopeKey(ref)],
        queryFn: () => issueRadarApi.deps(ref),
        staleTime: 30_000,
      }).catch(() => null)
      const input = routeChatInput(ref, target, issues ?? [], deps)
      const folder = await repoChatFolder(ref)
      const slot = await dispatch(createSlot({
        folder_id: folder, title: truncate(ROUTE_CHAT.title(target.number, input.issue.title)), memory_mode: 'persistent',
        project: repoSettings?.workspace_path || null, sessionFolder: false,
      })).unwrap()
      empty = slot.key
      await trustChat(slot.key) // #304: the person's chat starts in the trusted mode
      const sent = sendTurn({ message: buildRouteChatPrompt(input), slot: slot.key })
      empty = null
      const verdict = await settleSeedReceipt(await sent, slot.key)
      if (!verdict.ran) {
        await dispatch(deleteSlot(slot.key)).unwrap().catch(() => {})
        throw new Error(verdict.reason)
      }
      await dispatch(switchSlot(slot.key)).unwrap().catch(() => {})
      void dispatch(requestSlotFolderOpen({ key: slot.key, folder_id: folder, onlyIfActive: true }))
      navigate('/chat')
      return true
    } catch (e) {
      if (empty) await dispatch(deleteSlot(empty)).unwrap().catch(() => {})
      setError(e)
      return false
    } finally {
      setBusy(false)
    }
  }, [client, dispatch, navigate, issues, repoSettings?.workspace_path])

  return { open, busy, error }
}

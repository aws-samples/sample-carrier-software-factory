/**
 * EE: open the design chat of an issue. It is the ordinary Kiro Crew chat page: this
 * module opens a session in the design clone and leaves; it builds no chat.
 *
 * A design has one chat. When the design already names a session that is still
 * there, that session is opened again and nothing is started. Otherwise:
 *
 *   1. `POST /design/start`: the gateway makes or reuses the design clone and builds
 *      the first message (the page never builds it);
 *   2. a new chat session in that clone;
 *   3. `PUT /design/session`: the session is linked to the design BEFORE the first
 *      message is sent, because the gateway publishes nothing for a design without a
 *      linked chat. A link that fails removes the empty session and is shown on the
 *      issue page, where the person still is. A link refused because the design has a
 *      chat that is open (`session_live`) removes the empty session too and opens that
 *      chat, when this dashboard has it. An empty session that could not be removed is
 *      said so, and nothing is opened: left open, it stops the design from publishing;
 *   4. the first message, then the chat page.
 *
 * The session is not written into the issue's investigation record: that record is
 * the Investigate chat's.
 *
 * Navigation and the chat thunks come from the app's own stand-ins (`./router`,
 * `./store`, `./chatSlice`), imported by name. The build swaps the host's router and
 * store for them only in the files taken from upstream, never in `ee/`: a file here
 * that imported `react-router-dom` or the host store would carry its own copy of
 * them into the bundle and break the page (`useNavigate()` outside a Router).
 * `tests-ee/EeHostSeams.test.tsx` and the bundle build refuse that.
 */
import { useCallback, useState } from 'react'

import { api } from '../../../api/client'
import { sendTurn } from '../../../chat-core/transport/sendTurn'
import { settleSeedReceipt } from '../../../utils/seedReceipt'
import { isMissingSlotError } from '../../../utils/thunkError'
import type { RepoRef } from '../api'
import { repoChatFolder, truncate } from '../lib/agentSession'
import { createSlot, deleteSlot, requestSlotFolderOpen, switchSlot } from './chatSlice'
import { designApi, type Design } from './designApi'
import { trustChat } from './factoryStart'
import { DESIGN_CHAT } from './issuesCopy'
import { useNavigate } from './router'
import { useAppDispatch } from './store'

export function useDesignChat() {
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  /** Whether *session* is still a chat that can be opened. A failed read is not "gone": it throws. */
  const live = useCallback(async (session: string) => {
    try {
      await api.chatSlotDetail(session, 1)
      return true
    } catch (e) {
      if (!isMissingSlotError(e)) throw e
      return false
    }
  }, [])

  /**
   * Open the design chat of issue *number*; *design* is what `GET /design` last said. Resolves true once the chat page is open.
   * With *mayStart* false a chat that is gone is not replaced (a handed-over design takes no more writes).
   */
  const open = useCallback(async (ref: RepoRef, number: number, title: string, design: Design | null, mayStart = true): Promise<boolean> => {
    setBusy(true)
    setError(null)
    let empty: string | null = null // a session made here that holds no message yet
    try {
      if (design?.session && await live(design.session)) {
        await dispatch(switchSlot(design.session)).unwrap()
        navigate('/chat')
        return true
      }
      if (!mayStart) throw new Error(DESIGN_CHAT.gone)
      const start = await designApi.start(ref, number)
      // Another tab may have linked a chat since the page last read the design.
      const linked = start.design.session
      if (linked && linked !== design?.session && await live(linked)) {
        await dispatch(switchSlot(linked)).unwrap()
        navigate('/chat')
        return true
      }
      // The folder the app's other chats of this repository are filed in (`lib/agentSession.ts`).
      const folder = await repoChatFolder(ref)
      const slot = await dispatch(createSlot({
        folder_id: folder, title: truncate(DESIGN_CHAT.title(number, title)), memory_mode: 'persistent',
        project: start.workspace_path, sessionFolder: false,
      })).unwrap()
      empty = slot.key
      await designApi.linkSession(ref, number, slot.key)
      await trustChat(slot.key) // #304: the person's chat starts in the trusted mode
      // From here the first message may be running: the session is no longer removed on a failure.
      const sent = sendTurn({ message: start.prompt, slot: slot.key })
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
      let leftover = false // the empty session is still there
      if (empty) await dispatch(deleteSlot(empty)).unwrap().catch(() => { leftover = true })
      // The design has a chat that is open: that one is the design's, so it is opened.
      if ((e as { code?: string } | null)?.code === 'session_live') {
        if (leftover) {
          // The person has to close the chat this page made: said on the issue page, where they still are.
          setError(Object.assign(e as object, { leftover: true }))
          return false
        }
        try {
          const linked = (await designApi.get(ref, number)).design?.session
          if (linked && await live(linked)) {
            await dispatch(switchSlot(linked)).unwrap()
            navigate('/chat')
            return true
          }
        } catch {
          // The linked chat could not be read or opened: the refusal is shown, which names it.
        }
      }
      setError(e)
      return false
    } finally {
      setBusy(false)
    }
  }, [dispatch, navigate, live])

  return { open, busy, error }
}

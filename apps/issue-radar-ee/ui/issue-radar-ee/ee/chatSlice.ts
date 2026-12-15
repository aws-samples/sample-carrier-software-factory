/**
 * Issue Radar EE: stand-in for the three chat-store thunks Issue Radar dispatches.
 *
 * The host's redux store is not reachable from a third-party bundle (a bundled
 * copy would be a second, empty store). Each thunk is re-expressed as the REST call
 * the host thunk itself makes, and "switch to this session" becomes the URL the
 * host reads (`/chat?sid=`), handed to the router shim.
 */
import { api } from '../../../api/client'
import { isMissingSlotError } from '../../../utils/thunkError'

let pendingSlot: string | null = null

export function takePendingSlot(): string | null {
  const s = pendingSlot
  pendingSlot = null
  return s
}

type Thunk<T> = () => Promise<T>

export function switchSlot(key: string): Thunk<void> {
  return async () => {
    pendingSlot = key
  }
}

/** A session that is already gone counts as removed, as in the host's thunk. */
export function deleteSlot(key: string): Thunk<void> {
  return async () => {
    try {
      await api.deleteChatSlot(key)
    } catch (e) {
      if (!isMissingSlotError(e)) throw e
    }
  }
}

interface CreateOpts {
  folder_id?: string | null
  title?: string
  memory_mode?: string
  project?: string | null
  sessionFolder?: boolean
}

export function createSlot(opts: CreateOpts): Thunk<{ key: string }> {
  return async () => {
    const skipSessionFolder = !!opts.project || opts.sessionFolder === false
    const slot = await api.createChatSlot(
      undefined, undefined, undefined, undefined, opts.memory_mode, opts.title, undefined,
      opts.folder_id || undefined, undefined, skipSessionFolder, undefined, false,
    )
    if (opts.project) {
      try {
        await api.chatSlotProject(slot.key, opts.project)
      } catch (e) {
        await api.deleteChatSlot(slot.key).catch(() => {})
        throw e
      }
    }
    return { key: slot.key }
  }
}

/** Upstream opens the session's folder in the host sidebar through the host store,
 * which a bundle cannot reach: a no-op here (the session still opens via `?sid=`).
 * shortcut: the folder stays collapsed; upgrade if the app SDK gains a reveal call. */
export function requestSlotFolderOpen(_req: { key: string; folder_id?: string | null; onlyIfActive?: boolean }): Thunk<void> {
  return async () => {}
}

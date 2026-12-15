/**
 * EE (#80, step 15 of `docs/designs/factory-lifecycle.md`): "New product on the factory".
 *
 * The button beside Setup above the welcome screen opens an ordinary Kiro Crew chat in
 * this gateway, the factory gateway, whose first message starts a new project. The
 * gateway builds that message (`POST /factory/start`): it names the installer's tools
 * next to the radar and the factory skill's start mode (`skills/kirocrew-factory/start.md`),
 * whose opening message is then the agent's first reply. The page never builds it, as for
 * the design chat (`designSession.ts`), and it opens the chat the same way: a session in
 * the app's chat folder, the first message, then the chat page.
 *
 * #299: "Set the factory up on an existing repository" beside it opens the same kind of chat
 * for a repository the person already has; its first message (`POST /factory/configure`) names
 * the skill's configure mode (`skills/kirocrew-factory/configure.md`) and asks for the address.
 * #686: that button first shows the gateway's message on the page, with Send and Cancel: the
 * message goes in the person's name, so nothing is sent before they read it and press Send.
 *
 * Navigation and the chat thunks are the app's own stand-ins (`./router`, `./store`,
 * `./chatSlice`): a file in `ee/` never imports the host's router or store.
 */
import { GitBranch, Rocket, ShieldCheck } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'

import { api } from '../../../api/client'
import { useDialogFocusTrap } from '../../../hooks/useDialogFocusTrap'
import { sendTurn } from '../../../chat-core/transport/sendTurn'
import { ensureChatFolder } from '../../../utils/ensureChatFolder'
import { settleSeedReceipt } from '../../../utils/seedReceipt'
import { setupCall } from '../api'
import { createSlot, deleteSlot, switchSlot } from './chatSlice'
import { refusalText } from './issuesCopy'
import { SETUP_NAV } from './openSetup'
import { useNavigate } from './router'
import { useAppDispatch } from './store'

export interface FactoryStart { tools: string; skill: string; prompt: string }

export const factoryStartApi = {
  start: () => setupCall<FactoryStart>('POST', '/factory/start', {}),
  configure: () => setupCall<FactoryStart>('POST', '/factory/configure', {}),
  here: () => setupCall<FactoryHere>('GET', '/factory'),
}

/** #335: `GET /factory`. `factory`: both start modes' tools are here; `trust`: set a new chat to Trust. */
export interface FactoryHere { factory: boolean; cards_off: boolean; trust: boolean }

export const FACTORY_START = {
  button: 'New product on the factory',
  starting: 'Opening the chat…',
  title: 'New product on the factory',
  folder: 'Issue Radar - factory',
}

/** #299: the second button, for a repository that already exists. */
export const FACTORY_CONFIGURE = {
  button: 'Set the factory up on an existing repository',
  starting: 'Opening the chat…',
  title: 'Set the factory up on an existing repository',
  /** #686: what the page shows before anything is sent. */
  reading: 'Reading the message…',
  lead: 'This message goes to the factory\u2019s agent in your name. Read it, then send it or cancel.',
  send: 'Send',
  cancel: 'Cancel',
}

type Dispatch = ReturnType<typeof useAppDispatch>

/** #304, the owner's decision of 2026-11-22: a chat the person talks in starts in the trusted
 * mode, so no approval card waits in it. Set on the new session before its first message
 * (`POST /api/chat/mode`, the core's own call). A refusal (a policy) does not stop the chat:
 * it opens in the mode it has, with its cards.
 * #335: not on a gateway whose config turns every card off (`GET /factory`, its `trust` field): there
 * every chat is already without cards, and the core ends that grant for every other chat
 * on any mode change. A gateway without the route is asked as before. */
export async function trustChat(slot: string): Promise<void> {
  try {
    let mode: FactoryHere | null = null
    try {
      mode = await factoryStartApi.here()
    } catch (e) {
      // Only a gateway without the route (an older backend) is asked as before; any other
      // failure leaves the mode alone, so a passing error never ends Without cards.
      const { status, code } = e as { status?: unknown; code?: unknown }
      if (status !== 404 && status !== 405 && code !== 'not_json') return
    }
    if (mode && mode.trust === false) return
    await api.chatMode('trust', slot)
  } catch {
    // the chat opens in the mode it has
  }
}

/** A chat of this gateway in the app's chat folder, titled *title*, whose first message is
 * *message* (built by the gateway, never by the page), then the chat page. A session made here
 * that took no message is deleted again. #272 opens the repository part of an update this way. */
export async function openFactoryChat(dispatch: Dispatch, navigate: (to: string) => void,
  title: string, message: () => Promise<string>): Promise<void> {
  let empty: string | null = null // a session made here that holds no message yet
  try {
    const prompt = await message()
    const folder = await ensureChatFolder({
      list: () => api.chatFolders(), create: (name) => api.createChatFolder(name), name: FACTORY_START.folder,
    })
    if (!folder) throw new Error('Chat folder create returned no id')
    const slot = await dispatch(createSlot({
      folder_id: folder, title, memory_mode: 'persistent', sessionFolder: false,
    })).unwrap()
    empty = slot.key
    await trustChat(slot.key)
    const sent = sendTurn({ message: prompt, slot: slot.key })
    empty = null
    const verdict = await settleSeedReceipt(await sent, slot.key)
    if (!verdict.ran) {
      await dispatch(deleteSlot(slot.key)).unwrap().catch(() => {})
      throw new Error(verdict.reason)
    }
    await dispatch(switchSlot(slot.key)).unwrap().catch(() => {})
    navigate('/chat')
  } catch (e) {
    if (empty) await dispatch(deleteSlot(empty)).unwrap().catch(() => {})
    throw e
  }
}

export function useFactoryStart(kind: 'start' | 'configure' = 'start') {
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const open = useCallback(async (): Promise<boolean> => {
    setBusy(true)
    setError(null)
    try {
      const title = kind === 'configure' ? FACTORY_CONFIGURE.title : FACTORY_START.title
      await openFactoryChat(dispatch, navigate, title, async () => (await factoryStartApi[kind]()).prompt)
      return true
    } catch (e) {
      setError(e)
      return false
    } finally {
      setBusy(false)
    }
  }, [dispatch, navigate, kind])

  /** #686: the configure chat's message, shown before it is sent (null: not asked for). */
  const [draft, setDraft] = useState<string | null>(null)
  const ask = useCallback(async (): Promise<void> => {
    setBusy(true)
    setError(null)
    try {
      setDraft((await factoryStartApi.configure()).prompt)
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }, [])
  const send = useCallback(async (): Promise<boolean> => {
    if (draft === null) return false
    setBusy(true)
    setError(null)
    try {
      await openFactoryChat(dispatch, navigate, FACTORY_CONFIGURE.title, async () => draft)
      setDraft(null)
      return true
    } catch (e) {
      setError(e)
      return false
    } finally {
      setBusy(false)
    }
  }, [dispatch, navigate, draft])
  const cancel = useCallback(() => { setDraft(null); setError(null) }, [])

  return { open, busy, error, draft, ask, send, cancel }
}

/** #686: the configure chat's first message on the page, with Send and Cancel. Nothing is
 * sent before Send: the message speaks in the person's name and a chat costs credits. */
function ConfigurePreview({ prompt, busy, onSend, onCancel }: {
  prompt: string; busy: boolean; onSend: () => void; onCancel: () => void
}) {
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-bg p-3 text-text" role="group"
      aria-label={FACTORY_CONFIGURE.title} data-testid="ee-configure-preview">
      <p className="text-[13px] text-muted">{FACTORY_CONFIGURE.lead}</p>
      {/* Focusable: a keyboard reaches and scrolls the whole message, and a dialog's focus lands on it first, not on Send. */}
      <pre className="max-h-[240px] overflow-y-auto whitespace-pre-wrap break-words rounded bg-bg-elevated p-2 text-[12px] text-text"
        tabIndex={0} aria-label={FACTORY_CONFIGURE.lead} data-testid="ee-configure-preview-text">{prompt}</pre>
      <div className="flex items-center gap-2">
        <button type="button"
          className="rounded-md bg-accent text-accent-fg px-3 py-1.5 text-[13px] font-medium hover:opacity-90 aria-disabled:opacity-60"
          aria-disabled={busy || undefined} onClick={() => { if (!busy) onSend() }} data-testid="ee-configure-send">
          {busy ? FACTORY_CONFIGURE.starting : FACTORY_CONFIGURE.send}
        </button>
        <button type="button" className="text-[13px] text-muted hover:text-text bg-transparent aria-disabled:opacity-60"
          aria-disabled={busy || undefined} onClick={() => { if (!busy) onCancel() }} data-testid="ee-configure-cancel">
          {FACTORY_CONFIGURE.cancel}
        </button>
      </div>
    </div>
  )
}

/** What a failed start says: the route's refusal as a sentence, or what went wrong. */
export function factoryStartError(e: unknown): string | null {
  if (!e) return null
  const code = (e as { code?: unknown }).code
  if (typeof code === 'string' && code) return refusalText(e as { code: string; message: string })
  return String((e as Error).message || e)
}

/** The button beside Setup above the welcome screen, and what a failed start says. */
export function FactoryStartButton() {
  const factory = useFactoryStart()
  const said = factoryStartError(factory.error)
  return (
    <>
      {said && <span role="alert" className="mr-auto text-[12px] text-danger" data-testid="ee-shell-factory-error">{said}</span>}
      <button
        type="button"
        className="flex items-center gap-1 text-[12px] text-muted hover:text-text aria-disabled:opacity-60"
        aria-disabled={factory.busy || undefined}
        onClick={() => { if (!factory.busy) void factory.open() }}
        data-testid="ee-shell-factory-start"
      >
        <Rocket className="lucide-inline" />{factory.busy ? FACTORY_START.starting : FACTORY_START.button}
      </button>
    </>
  )
}

/** #335: what the first view of a factory gateway says. */
export const FACTORY_CHOICE = {
  title: 'Start the factory',
  lead: 'Choose how this factory gateway starts. Each opens a chat with the factory\u2019s agent, which leads from there.',
  start: 'A new project: the agent writes its first version and the factory\u2019s rules into an empty repository.',
  configure: 'A repository you already have: the agent reads it, asks for its address and sets the factory up on it.',
  connect: 'Connect a repository',
  // #686: when to take the link, for a person another chat sent here.
  connectLine: 'Take this when the setup chat on your own gateway told you to connect a repository. That chat goes on after it.',
}

/** One of the two choices: a button and the line that says what it does. */
function ChoiceCard({ kind, line }: { kind: 'start' | 'configure'; line: string }) {
  const factory = useFactoryStart(kind)
  const said = factoryStartError(factory.error)
  const label = kind === 'configure' ? FACTORY_CONFIGURE : FACTORY_START
  const Icon = kind === 'configure' ? GitBranch : Rocket
  // #686: the configure button shows its message first; Send opens the chat.
  const press = kind === 'configure' ? factory.ask : factory.open
  const waiting = factory.busy && factory.draft === null
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-border bg-bg-elevated p-4 text-text">
      <button
        type="button"
        className="flex items-center gap-2 self-start rounded-md bg-accent text-accent-fg px-3 py-2 text-[14px] font-medium hover:opacity-90 aria-disabled:opacity-60"
        aria-disabled={factory.busy || factory.draft !== null || undefined}
        onClick={() => { if (!factory.busy && factory.draft === null) void press() }}
        data-testid={`ee-choice-${kind}`}
      >
        <Icon className="lucide-inline" />{waiting ? (kind === 'configure' ? FACTORY_CONFIGURE.reading : label.starting) : label.button}
      </button>
      <p className="text-[13px] text-muted">{line}</p>
      {factory.draft !== null && (
        <ConfigurePreview prompt={factory.draft} busy={factory.busy}
          onSend={() => { void factory.send() }} onCancel={factory.cancel} />
      )}
      {said && <p role="alert" className="text-[12px] text-danger" data-testid={`ee-choice-${kind}-error`}>{said}</p>}
    </div>
  )
}

/** #335: the first thing a factory gateway with no repository shows. The two start buttons,
 * each with what it does, and nothing over them; connecting a repository alone and the setup
 * page stay one click away below. */
export function FactoryChoice({ onConnect, onSetup }: { onConnect: () => void; onSetup: () => void }) {
  return (
    <div className="h-full overflow-y-auto bg-bg text-text" data-testid="ee-shell-choice">
      <div className="mx-auto flex max-w-[640px] flex-col gap-4 px-6 py-10">
        <h1 className="text-[20px] font-bold text-text-strong">{FACTORY_CHOICE.title}</h1>
        <p className="text-[13px] text-muted">{FACTORY_CHOICE.lead}</p>
        <ChoiceCard kind="start" line={FACTORY_CHOICE.start} />
        <ChoiceCard kind="configure" line={FACTORY_CHOICE.configure} />
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pt-2 text-[13px]">
          <button type="button" className="text-accent underline bg-transparent" onClick={onConnect} data-testid="ee-choice-connect">{FACTORY_CHOICE.connect}</button>
          <span className="text-muted">{FACTORY_CHOICE.connectLine}</span>
        </div>
        <button type="button" className="flex items-center gap-1 self-start text-[13px] text-muted hover:text-text bg-transparent" onClick={onSetup} data-testid="ee-choice-setup">
          <ShieldCheck className="lucide-inline" />{SETUP_NAV}
        </button>
      </div>
    </div>
  )
}

/** #686: the bar's dialog around the message. A modal dialog: focus moves in when it opens
 * (onto the message) and back to the button when it closes, Tab stays inside, and Escape is
 * Cancel, except while the chat is opening (the shared `useDialogFocusTrap`). */
function ConfigureDialog({ prompt, busy, said, onSend, onCancel }: {
  prompt: string; busy: boolean; said: string | null; onSend: () => void; onCancel: () => void
}) {
  const dialogRef = useRef<HTMLDivElement>(null)
  useDialogFocusTrap(dialogRef, () => { if (!busy) onCancel() })
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center p-6" data-testid="ee-configure-overlay">
      <div className="absolute inset-0 bg-bg/50 backdrop-blur-xs" aria-hidden="true" />
      <div ref={dialogRef} tabIndex={-1}
        className="relative w-full max-w-[560px] rounded-lg border border-border bg-bg-elevated p-4 text-text shadow-2xl outline-hidden"
        role="dialog" aria-modal="true" aria-label={FACTORY_CONFIGURE.title}>
        <p className="mb-2 text-[14px] font-medium text-text-strong">{FACTORY_CONFIGURE.title}</p>
        <ConfigurePreview prompt={prompt} busy={busy} onSend={onSend} onCancel={onCancel} />
        {said && <p role="alert" className="mt-2 text-[12px] text-danger" data-testid="ee-configure-overlay-error">{said}</p>}
      </div>
    </div>
  )
}

/** #299: the button beside "New product on the factory", for a repository that exists. */
export function FactoryConfigureButton() {
  const factory = useFactoryStart('configure')
  const said = factoryStartError(factory.error)
  return (
    <>
      {said && factory.draft === null && <span role="alert" className="mr-auto text-[12px] text-danger" data-testid="ee-shell-configure-error">{said}</span>}
      <button
        type="button"
        className="flex items-center gap-1 text-[12px] text-muted hover:text-text aria-disabled:opacity-60"
        aria-disabled={factory.busy || factory.draft !== null || undefined}
        onClick={() => { if (!factory.busy && factory.draft === null) void factory.ask() }}
        data-testid="ee-shell-factory-configure"
      >
        <GitBranch className="lucide-inline" />{factory.busy && factory.draft === null ? FACTORY_CONFIGURE.reading : FACTORY_CONFIGURE.button}
      </button>
      {/* #686: the message on the page before anything is sent, over the bar. */}
      {factory.draft !== null && (
        <ConfigureDialog prompt={factory.draft} busy={factory.busy} said={said}
          onSend={() => { void factory.send() }} onCancel={factory.cancel} />
      )}
    </>
  )
}

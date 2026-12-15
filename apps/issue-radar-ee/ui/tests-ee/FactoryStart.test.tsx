/**
 * Issue Radar EE (#80, step 15 of the life-cycle design): "New product on the factory".
 * The button opens a chat in this gateway whose first message is the one the gateway
 * built (`POST /factory/start`): the tools' folder and the start mode of the factory
 * skill. As in `Design.test.tsx`, only the host's chat REST client, `sendTurn` and the
 * seed receipt are mocked; the app's own router and store stand-ins run as in the bundle.
 */
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

const call = vi.fn()
const navigate = vi.fn()
const chat = { chatFolders: vi.fn(), createChatFolder: vi.fn(), createChatSlot: vi.fn(), chatSlotProject: vi.fn(), deleteChatSlot: vi.fn(), chatMode: vi.fn() }
const sendTurn = vi.fn()
const settle = vi.fn()

vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()), setupCall: call,
}))
vi.mock('@kirocrew/app-sdk', () => ({ useNavigate: () => navigate }))
vi.mock('../api/client', () => ({ api: chat }))
vi.mock('../chat-core/transport/sendTurn', () => ({ sendTurn }))
vi.mock('../utils/ensureChatFolder', () => ({ ensureChatFolder: async () => 'folder-1' }))
vi.mock('../utils/seedReceipt', () => ({ settleSeedReceipt: settle }))

const { SetupApiError } = await import('../apps/issue-radar-ee/api')
const { FactoryChoice, FactoryConfigureButton, FactoryStartButton, FACTORY_CHOICE, FACTORY_CONFIGURE, FACTORY_START } = await import('../apps/issue-radar-ee/ee/factoryStart')

const TOOLS = '/home/maria/kirocrew-factory/apps/issue-radar-ee/data/package'
const START = {
  tools: TOOLS, skill: `${TOOLS}/skills/kirocrew-factory/start.md`,
  prompt: `Start a new project on the factory.\n\nThe installer's tools of this factory gateway are in \`${TOOLS}\`. Read \`${TOOLS}/skills/kirocrew-factory/start.md\` and follow it from step 1.`,
}

beforeEach(() => {
  for (const f of [call, navigate, sendTurn, settle, ...Object.values(chat)]) f.mockReset()
  chat.createChatSlot.mockResolvedValue({ key: 'start-session-1' })
  chat.deleteChatSlot.mockResolvedValue(undefined)
  chat.chatMode.mockResolvedValue({ ok: true })
  sendTurn.mockResolvedValue({ status: 'accepted' })
  settle.mockResolvedValue({ ran: true })
})

describe('New product on the factory (#80)', () => {
  it('opens a chat whose first message is the start the gateway built, with the tools folder in it', async () => {
    call.mockResolvedValue(START)
    render(<FactoryStartButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_START.button }))
    // The app's router stand-in opens the session by its address (`ee/router.tsx`).
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(call).toHaveBeenCalledWith('POST', '/factory/start', {})
    // A session in the app's folder, titled as the button, not under a project.
    const args = chat.createChatSlot.mock.calls[0]
    expect({ memory_mode: args[4], title: args[5], folder_id: args[7], skipSessionFolder: args[9] })
      .toEqual({ memory_mode: 'persistent', title: 'New product on the factory', folder_id: 'folder-1', skipSessionFolder: true })
    expect(chat.chatSlotProject).not.toHaveBeenCalled()
    expect(sendTurn).toHaveBeenCalledWith({ message: START.prompt, slot: 'start-session-1' })
    // #304: the person's chat is in the trusted mode before its first message.
    expect(chat.chatMode).toHaveBeenCalledWith('trust', 'start-session-1')
    expect(chat.chatMode.mock.invocationCallOrder[0]).toBeLessThan(sendTurn.mock.invocationCallOrder[0])
    expect(sendTurn.mock.calls[0][0].message).toContain(TOOLS)
    expect(sendTurn.mock.calls[0][0].message).toContain('skills/kirocrew-factory/start.md')
    expect(chat.deleteChatSlot).not.toHaveBeenCalled()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('a refused trusted mode still opens the chat (#304)', async () => {
    call.mockResolvedValue(START)
    chat.chatMode.mockRejectedValue(new Error('403 a policy forbids it'))
    render(<FactoryStartButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_START.button }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(sendTurn).toHaveBeenCalledWith({ message: START.prompt, slot: 'start-session-1' })
  })

  it('a gateway whose config turns every card off keeps its chat mode: no Trust that would end it (#335)', async () => {
    call.mockImplementation(async (_m: string, path: string) =>
      path === '/factory' ? { cards_off: true, trust: false } : START)
    render(<FactoryStartButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_START.button }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(call).toHaveBeenCalledWith('GET', '/factory')
    expect(chat.chatMode).not.toHaveBeenCalled()
    expect(sendTurn).toHaveBeenCalledWith({ message: START.prompt, slot: 'start-session-1' })
  })

  it('a passing failure of GET /factory leaves the mode alone, so it never ends Without cards (#335)', async () => {
    call.mockImplementation(async (_m: string, path: string) => {
      if (path === '/factory') throw new SetupApiError(503, 'gateway_busy', 'try again')
      return START
    })
    render(<FactoryStartButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_START.button }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(chat.chatMode).not.toHaveBeenCalled()
    expect(sendTurn).toHaveBeenCalledWith({ message: START.prompt, slot: 'start-session-1' })
  })

  it('a gateway without the GET /factory route sets Trust as before (#335)', async () => {
    call.mockImplementation(async (_m: string, path: string) => {
      if (path === '/factory') throw new SetupApiError(404, 'not_found', 'no route')
      return START
    })
    render(<FactoryStartButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_START.button }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(chat.chatMode).toHaveBeenCalledWith('trust', 'start-session-1')
  })

  it('a gateway without the tools says so beside the button and opens no chat', async () => {
    call.mockRejectedValue(new SetupApiError(409, 'factory_tools_missing',
      'this gateway has no factory tools: a new product starts in a factory gateway, which `install.sh factory` makes'))
    render(<FactoryStartButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_START.button }))
    expect(await screen.findByRole('alert')).toHaveTextContent('install.sh factory')
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(sendTurn).not.toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
  })

  it('a first message the chat did not take removes the empty session and says why', async () => {
    call.mockResolvedValue(START)
    settle.mockResolvedValue({ ran: false, reason: 'The chat did not start: the agent is not signed in.' })
    render(<FactoryStartButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_START.button }))
    expect(await screen.findByRole('alert')).toHaveTextContent('the agent is not signed in')
    expect(chat.deleteChatSlot).toHaveBeenCalledWith('start-session-1')
    expect(navigate).not.toHaveBeenCalled()
  })
})

describe('Set the factory up on an existing repository (#299)', () => {
  const CONFIGURE = {
    tools: TOOLS, skill: `${TOOLS}/skills/kirocrew-factory/configure.md`,
    prompt: `Set the factory up on an existing repository.\n\nThe installer's tools of this factory gateway are in \`${TOOLS}\`. Read \`${TOOLS}/skills/kirocrew-factory/configure.md\` and follow it. First ask me for the repository's address on the code host, and wait for my answer; then go on as it says.`,
  }

  it('opens a chat whose first message is the configure message the gateway built', async () => {
    call.mockResolvedValue(CONFIGURE)
    render(<FactoryConfigureButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_CONFIGURE.button }))
    // #686: the message is on the page first; only Send opens the chat.
    expect(await screen.findByTestId('ee-configure-preview-text')).toHaveTextContent("First ask me for the repository's address")
    await userEvent.click(screen.getByRole('button', { name: FACTORY_CONFIGURE.send }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(call).toHaveBeenCalledWith('POST', '/factory/configure', {})
    const args = chat.createChatSlot.mock.calls[0]
    expect({ title: args[5], folder_id: args[7] })
      .toEqual({ title: 'Set the factory up on an existing repository', folder_id: 'folder-1' })
    expect(chat.chatMode).toHaveBeenCalledWith('trust', 'start-session-1')
    expect(sendTurn).toHaveBeenCalledWith({ message: CONFIGURE.prompt, slot: 'start-session-1' })
    expect(sendTurn.mock.calls[0][0].message).toContain('skills/kirocrew-factory/configure.md')
    expect(sendTurn.mock.calls[0][0].message).toContain("First ask me for the repository's address")
  })

  it('a press shows the message and sends nothing until Send; Cancel sends nothing at all (#686)', async () => {
    call.mockResolvedValue(CONFIGURE)
    render(<FactoryConfigureButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_CONFIGURE.button }))
    const dialog = await screen.findByRole('dialog', { name: FACTORY_CONFIGURE.title })
    // The whole message, as the gateway built it, with what it is.
    expect(screen.getByTestId('ee-configure-preview-text').textContent).toBe(CONFIGURE.prompt)
    expect(dialog).toHaveTextContent(FACTORY_CONFIGURE.lead)
    expect(call).toHaveBeenCalledWith('POST', '/factory/configure', {})
    // Nothing made, nothing sent, nowhere gone.
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(chat.chatMode).not.toHaveBeenCalled()
    expect(sendTurn).not.toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: FACTORY_CONFIGURE.cancel }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(sendTurn).not.toHaveBeenCalled()
    // A second press asks the gateway again and Send sends that message once.
    await userEvent.click(screen.getByRole('button', { name: FACTORY_CONFIGURE.button }))
    await userEvent.click(await screen.findByRole('button', { name: FACTORY_CONFIGURE.send }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(sendTurn).toHaveBeenCalledTimes(1)
    expect(sendTurn).toHaveBeenCalledWith({ message: CONFIGURE.prompt, slot: 'start-session-1' })
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('the dialog of the bar takes the keyboard: focus on the message, Tab stays inside, Escape cancels (#686)', async () => {
    call.mockResolvedValue(CONFIGURE)
    render(<><button type="button">behind</button><FactoryConfigureButton /></>)
    const opener = screen.getByRole('button', { name: FACTORY_CONFIGURE.button })
    await userEvent.click(opener)
    const dialog = await screen.findByRole('dialog', { name: FACTORY_CONFIGURE.title })
    await waitFor(() => expect(screen.getByTestId('ee-configure-preview-text')).toHaveFocus())
    for (let i = 0; i < 4; i++) {
      await userEvent.tab()
      expect(dialog).toContainElement(document.activeElement as HTMLElement)
    }
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(opener).toHaveFocus()
    expect(sendTurn).not.toHaveBeenCalled()
    expect(chat.createChatSlot).not.toHaveBeenCalled()
  })

  it('the configure card of the choice page shows the message in the card and sends it only on Send (#686)', async () => {
    call.mockImplementation(async (_m: string, path: string) =>
      path === '/factory' ? { factory: true, cards_off: false, trust: true } : CONFIGURE)
    render(<FactoryChoice onConnect={() => {}} onSetup={() => {}} />)
    await userEvent.click(screen.getByTestId('ee-choice-configure'))
    expect(await screen.findByTestId('ee-configure-preview')).toHaveTextContent(CONFIGURE.prompt.split('\n')[0])
    expect(sendTurn).not.toHaveBeenCalled()
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    await userEvent.click(screen.getByTestId('ee-configure-send'))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/chat?sid=start-session-1'))
    expect(sendTurn).toHaveBeenCalledWith({ message: CONFIGURE.prompt, slot: 'start-session-1' })
  })

  it('a chat that did not start keeps the message on the page and says why (#686)', async () => {
    call.mockResolvedValue(CONFIGURE)
    settle.mockResolvedValue({ ran: false, reason: 'The chat did not start: the agent is not signed in.' })
    render(<FactoryConfigureButton />)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_CONFIGURE.button }))
    await userEvent.click(await screen.findByRole('button', { name: FACTORY_CONFIGURE.send }))
    expect(await screen.findByRole('alert')).toHaveTextContent('the agent is not signed in')
    expect(screen.getByTestId('ee-configure-preview-text').textContent).toBe(CONFIGURE.prompt)
    expect(chat.deleteChatSlot).toHaveBeenCalledWith('start-session-1')
    expect(navigate).not.toHaveBeenCalled()
  })

  it('the link to connect a repository says when to take it (#686)', () => {
    render(<FactoryChoice onConnect={() => {}} onSetup={() => {}} />)
    expect(FACTORY_CHOICE.connectLine).toBe(
      'Take this when the setup chat on your own gateway told you to connect a repository. That chat goes on after it.')
    expect(screen.getByTestId('ee-shell-choice')).toHaveTextContent(FACTORY_CHOICE.connectLine)
    expect(screen.getByTestId('ee-choice-connect')).toHaveTextContent(FACTORY_CHOICE.connect)
  })

  it('a gateway without the tools says so beside its own button and opens no chat', async () => {
    call.mockRejectedValue(new SetupApiError(409, 'factory_tools_missing',
      'this gateway has no factory tools: the factory is set up on a repository in a factory gateway, which `install.sh factory` makes'))
    render(<><FactoryStartButton /><FactoryConfigureButton /></>)
    await userEvent.click(screen.getByRole('button', { name: FACTORY_CONFIGURE.button }))
    expect(await screen.findByTestId('ee-shell-configure-error')).toHaveTextContent('install.sh factory')
    expect(screen.queryByTestId('ee-shell-factory-error')).toBeNull()
    expect(chat.createChatSlot).not.toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
  })
})

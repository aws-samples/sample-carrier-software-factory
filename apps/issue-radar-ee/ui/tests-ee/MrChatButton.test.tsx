/**
 * #660: "Chat about this MR" beside Review on an open merge request.
 *
 *   - on an open merge request, absent on a merged or closed one
 *   - a click asks the gateway for the first message (`POST /pull/chat`) and opens the chat
 *     with the gateway's title and message, the way "Finish the upgrade" does
 *   - a refusal says why, and opens no chat
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

const setupCall = vi.fn()
const opened = vi.fn()
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/api')>()
  return { ...real, setupCall }
})
vi.mock('../apps/issue-radar-ee/ee/factoryStart', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apps/issue-radar-ee/ee/factoryStart')>()
  return { ...real, openFactoryChat: async (_d: unknown, _n: unknown, title: string, message: () => Promise<string>) => { opened(title, await message()) } }
})
vi.mock('../apps/issue-radar-ee/ee/store', () => ({ useAppDispatch: () => vi.fn() }))
vi.mock('../apps/issue-radar-ee/ee/router', () => ({ useNavigate: () => vi.fn() }))

const { default: MrChatButton, isOpenMr } = await import('../apps/issue-radar-ee/ee/MrChatButton')

const GITLAB = { owner: 'ee', repo: 'app', provider: 'gitlab' as const, host: 'gitlab.example.com' }
const GITHUB = { owner: 'ee', repo: 'app', provider: 'github' as const, host: 'github.com' }

beforeEach(() => { vi.clearAllMocks() })

describe('Chat about this MR (#660)', () => {
  it('is on an open merge request and absent on a merged or closed one', () => {
    expect(isOpenMr('open', false)).toBe(true)
    expect(isOpenMr('closed', true)).toBe(false)
    expect(isOpenMr('closed', false)).toBe(false)
    expect(isOpenMr('open', true)).toBe(false)
    const view = render(<MrChatButton repoRef={GITLAB} number={33} state="open" merged={false} />)
    expect(screen.getByTestId('ee-mr-chat')).toHaveTextContent('Chat about this MR')
    view.unmount()
    for (const [state, merged] of [['closed', true], ['closed', false]] as const) {
      const { container, unmount } = render(<MrChatButton repoRef={GITLAB} number={33} state={state} merged={merged} />)
      expect(container).toBeEmptyDOMElement()
      unmount()
    }
  })

  it('says PR on GitHub', () => {
    render(<MrChatButton repoRef={GITHUB} number={7} state="open" merged={false} />)
    expect(screen.getByTestId('ee-mr-chat')).toHaveTextContent('Chat about this PR')
  })

  it('opens the chat with the first message and the title the gateway built', async () => {
    setupCall.mockResolvedValue({ prompt: 'Help me check merge request !33 of ee/app', title: 'Check app !33', number: 33, url: null })
    render(<MrChatButton repoRef={GITLAB} number={33} state="open" merged={false} />)
    await userEvent.click(screen.getByTestId('ee-mr-chat'))
    await waitFor(() => { expect(opened).toHaveBeenCalledWith('Check app !33', 'Help me check merge request !33 of ee/app') })
    expect(setupCall).toHaveBeenCalledWith('POST', '/pull/chat',
      { owner: 'ee', repo: 'app', provider: 'gitlab', host: 'gitlab.example.com', number: 33 })
  })

  it('says why when the gateway refuses, and opens no chat', async () => {
    setupCall.mockRejectedValue(Object.assign(new Error('the merge request is merged or closed'), { code: 'not_open', status: 409 }))
    render(<MrChatButton repoRef={GITLAB} number={33} state="open" merged={false} />)
    await userEvent.click(screen.getByTestId('ee-mr-chat'))
    expect(await screen.findByTestId('ee-mr-chat-error')).toHaveTextContent(/merged or closed/)
    expect(opened).not.toHaveBeenCalled()
  })
})

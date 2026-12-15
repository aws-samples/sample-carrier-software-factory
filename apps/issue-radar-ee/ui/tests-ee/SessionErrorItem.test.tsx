/**
 * Issue Radar EE: the session hook names the item a failed start belongs to, so
 * the buttons can keep the error off the next item (SessionErrorScope.test.tsx).
 */
import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const { dispatch, apiMock, sendTurn, saveInvestigation, getInvestigation, chatFolder } = vi.hoisted(() => ({
  chatFolder: vi.fn(),
  dispatch: vi.fn(),
  apiMock: { chatFolders: vi.fn(), createChatFolder: vi.fn(), chatSlotDetail: vi.fn() },
  sendTurn: vi.fn(),
  saveInvestigation: vi.fn(),
  getInvestigation: vi.fn(),
}))

vi.mock('../store', () => ({ useAppDispatch: () => dispatch }))
vi.mock('../store/chatSlice', () => ({
  createSlot: (arg: unknown) => ({ type: 'createSlot', arg }),
  switchSlot: (arg: unknown) => ({ type: 'switchSlot', arg }),
  deleteSlot: (arg: unknown) => ({ type: 'deleteSlot', arg }),
  requestSlotFolderOpen: (arg: unknown) => ({ type: 'requestSlotFolderOpen', arg }),
}))
vi.mock('react-router-dom', () => ({ useNavigate: () => vi.fn() }))
vi.mock('../api/client', () => ({ api: apiMock }))
vi.mock('../chat-core/transport/sendTurn', () => ({ sendTurn }))
vi.mock('../apps/issue-radar-ee/api', () => ({ issueRadarApi: { saveInvestigation, getInvestigation, chatFolder } }))

import { itemKey, useAgentSession } from '../apps/issue-radar-ee/lib/agentSession'

const REF = { owner: 'acme', repo: 'widget', provider: 'gitlab', host: 'gitlab.example.com' } as never

beforeEach(() => {
  vi.resetAllMocks()
  dispatch.mockImplementation((action: { type: string; arg?: { folder_id?: string } }) => ({
    unwrap: () => Promise.resolve(action.type === 'createSlot' ? { key: 'slot-1', folder_id: action.arg?.folder_id ?? '' } : undefined),
  }))
  chatFolder.mockResolvedValue({ folder_id: 'f1' })
  sendTurn.mockResolvedValue({ status: 'dispatched', body: {} })
  saveInvestigation.mockResolvedValue({ investigation: { slot_key: 'slot-1' } })
})

describe('a failed start', () => {
  it('names its item, and the next start clears it', async () => {
    const { result } = renderHook(() => useAgentSession())
    const open = (number: number, kind: 'issue' | 'pull') => act(async () => {
      await result.current.openSession({ repoRef: REF, number, kind, title: `#${number}`, prompt: 'seed', existing: null })
    })
    expect(result.current.errorFor).toBeNull()

    saveInvestigation.mockRejectedValueOnce(new Error('the gateway refused the request'))
    await open(14, 'issue')
    expect(result.current.error?.message).toBe('the gateway refused the request')
    expect(result.current.errorFor).toBe(itemKey(REF, 14, 'issue'))

    chatFolder.mockRejectedValueOnce(new Error('no folders'))
    await open(58, 'pull')
    expect(result.current.errorFor).toBe(itemKey(REF, 58, 'pull'))

    await open(13, 'issue')
    expect(result.current.error).toBeNull()
    expect(result.current.errorFor).toBeNull()
  })
})

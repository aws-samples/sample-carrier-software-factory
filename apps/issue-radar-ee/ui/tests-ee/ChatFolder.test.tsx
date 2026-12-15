/**
 * Issue Radar EE (#566): the folder of the person's chats of a repository is the one the
 * gateway keeps by its id (`POST /chat-folder`), not a folder found by its name in the
 * browser, so two repositories of one name do not share it and a renamed folder is
 * still the one used.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'

import { repoChatFolder } from '../apps/issue-radar-ee/lib/agentSession'

const REF = { owner: 'acme', repo: 'calc', provider: 'gitlab', host: 'gitlab.example.com' } as never

afterEach(() => vi.unstubAllGlobals())

describe('repoChatFolder', () => {
  it('asks the gateway for the repository and files into the id it answers', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ folder_id: 'kept-7' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(repoChatFolder(REF)).resolves.toBe('kept-7')
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/apps/issue-radar-ee/chat-folder')
    expect(init.method).toBe('POST')
    expect(JSON.parse(String(init.body))).toMatchObject({ owner: 'acme', repo: 'calc', provider: 'gitlab', host: 'gitlab.example.com' })
  })

  it('surfaces a refusal and never answers an empty id', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ error: 'the chat folder could not be made; try again' }), { status: 503 })))
    await expect(repoChatFolder(REF)).rejects.toThrow('the chat folder could not be made')
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ folder_id: '' }), { status: 200 })))
    await expect(repoChatFolder(REF)).rejects.toThrow('Chat folder create returned no id')
  })
})

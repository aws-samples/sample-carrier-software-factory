// Preview stand-in for @kirocrew/app-sdk: useAppApi serves fixture JSON written by
// dev/fixture.py instead of calling the gateway.
const FIXTURE: Record<string, string> = {
  summary: './summary.json',
  settings: './settings.json',
}

async function fetchFixture<T>(path: string): Promise<T> {
  const name = path.split('?')[0].split('/').pop() || ''
  const url = FIXTURE[name]
  if (!url) throw new Error(`no fixture for ${path}`)
  // #546: a page cut to one repository (dev/fixture.py --cut) has a file of its own.
  const repo = new URLSearchParams(path.split('?')[1] || '').get('repo')
  const cut = repo ? await fetch(url.replace('.json', `-${repo}.json`)) : null
  if (cut?.ok) return cut.json() as Promise<T>
  const res = await fetch(url)
  if (!res.ok) throw new Error(`fixture ${url}: HTTP ${res.status}`)
  return res.json() as Promise<T>
}

const api = {
  get: <T,>(path: string) => fetchFixture<T>(path),
  put: async <T,>(_path: string, body: unknown) => body as T,
  post: async <T,>(_path: string, body: unknown) => body as T,
}

export function useAppApi() {
  return api
}

export function useAppEvents() {
  return { subscribe: () => () => {} }
}

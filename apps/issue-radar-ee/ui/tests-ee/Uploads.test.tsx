/**
 * Issue Radar EE: a file GitLab stores with the project shows on the issue page (#37).
 *
 * GitLab writes an attachment as `![shot](/uploads/<secret>/<file>)` or
 * `[log](/uploads/<secret>/<file>)`. The dashboard's markdown read that path as a file
 * on this computer and said "Image file no longer exists"; it also does not load a
 * picture from a gateway route. `ee/uploads.ts` turns each attachment of the active
 * GitLab repository into a link to the gateway's `GET /upload` (backend
 * `ee_uploads.py`, tested there), and `RefMarkdown`'s link override draws a picture
 * link as the picture itself (`ee/UploadLink.tsx`). Rendered here with the dashboard's
 * real markdown.
 *
 * #659: the route is for `<img src>` only. Every link a person clicks opens the file on
 * the code host; a tab in another browser has no dashboard session and got
 * "Token required" from the route.
 */
import { describe, it, expect, vi } from 'vitest'
import { fireEvent, render, waitFor } from '@testing-library/react'

const ctx = { value: {} as Record<string, unknown> }
vi.mock('../apps/issue-radar-ee/context', () => ({ useIssueRadar: () => ctx.value }))

const { uploadsToGateway, uploadUrl, readUploadLink, codeHostUrl, PICTURE, ROUTE } = await import('../apps/issue-radar-ee/ee/uploads')
const RefMarkdown = (await import('../apps/issue-radar-ee/components/RefMarkdown')).default

const GL = { owner: 'team', repo: 'app', provider: 'gitlab' as const, host: 'gitlab.example.test' }
const GH = { owner: 'team', repo: 'app', provider: 'github' as const, host: 'github.com' }
const P = '/uploads/3296e5a71309ba07e30ae5431cfd3109/6.png'
const LOG = '/uploads/3296e5a71309ba07e30ae5431cfd3109/run.log'
const url = (p: string) => `/api/apps/issue-radar-ee/upload?owner=team&repo=app&provider=gitlab&host=gitlab.example.test&path=${encodeURIComponent(p)}`
/** #659: the file's own address on the code host, which a click opens. */
const host = (p: string) => `https://gitlab.example.test/team/app${p}`

/** The body as the page draws it, once the markdown has drawn every block. */
async function page(content: string, active = GL) {
  ctx.value = { active }
  const view = render(<RefMarkdown content={content} />)
  await waitFor(() => expect(view.container.textContent).toContain('end'))
  return view.container
}

describe('uploadsToGateway', () => {
  it('turns a picture of the project into a picture link to the gateway', () => {
    expect(uploadUrl(GL, P)).toBe(url(P))
    expect(uploadsToGateway(`before ![6](${P}) after`, GL)).toBe(`before [6](<${url(P)}${PICTURE}>) after`)
    expect(uploadsToGateway(`![6](${P} "title")`, GL)).toBe(`[6](<${url(P)}${PICTURE}>)`)
    expect(uploadsToGateway(`![](<${P}>)`, GL)).toBe(`[6.png](<${url(P)}${PICTURE}>)`)
  })

  it('turns an <img src> of the project into a picture link, keeping its alt', () => {
    expect(uploadsToGateway(`<img width="300" alt="the bug" src="${P}">`, GL)).toBe(`[the bug](<${url(P)}${PICTURE}>)`)
    expect(uploadsToGateway(`<img src=${P}>`, GL)).toBe(`[6.png](<${url(P)}${PICTURE}>)`)
  })

  it('points a link to any other file at the gateway, as a link', () => {
    expect(uploadsToGateway(`see [the log](${LOG})`, GL)).toBe(`see [the log](${url(LOG)})`)
    expect(uploadsToGateway(`[the log](<${LOG}>)`, GL)).toBe(`[the log](<${url(LOG)}>)`)
  })

  it('leaves other paths, other hosts and other forges as they were', () => {
    for (const text of [
      '![x](/uploads/not-hex/6.png)', '![x](/uploads/3296e5a71309ba07e30ae5431cfd3109/a/b.png)',
      `![x](https://gitlab.example.test/team/app${P})`, '![x](https://example.com/a.png)',
      'plain text with /uploads/ in it',
    ]) expect(uploadsToGateway(text, GL)).toBe(text)
    expect(uploadsToGateway(`![6](${P})`, GH)).toBe(`![6](${P})`)
  })

  it('leaves attachment markdown inside code as written', () => {
    for (const text of [
      `write \`![6](${P})\` for a picture`,
      `a \`\` span with \` and [the log](${LOG}) \`\` here`,
      `\`\`\`md\n![6](${P})\n[the log](${LOG})\n\`\`\`\n`,
      `~~~~\n<img src="${P}">\n~~~\nstill code\n~~~~`,
      `\`\`\`\n![6](${P}) in a block never closed`,
    ]) expect(uploadsToGateway(text, GL)).toBe(text)
    expect(uploadsToGateway(`\`![6](${P})\` shows ![6](${P})`, GL))
      .toBe(`\`![6](${P})\` shows [6](<${url(P)}${PICTURE}>)`)
    expect(uploadsToGateway(`\`\`\`\ncode\n\`\`\`\nsee [the \`log\`](${LOG})`, GL))
      .toBe(`\`\`\`\ncode\n\`\`\`\nsee [the \`log\`](${url(LOG)})`)
    // A lone backtick opens no span: the link after it is still a link.
    expect(uploadsToGateway(`it\`s [the log](${LOG})`, GL)).toBe(`it\`s [the log](${url(LOG)})`)
  })

  it('reads back only links to the gateway route, with the code host address to open', () => {
    expect(codeHostUrl(GL, P)).toBe(host(P))
    expect(readUploadLink(`${url(P)}${PICTURE}`, GL)).toEqual({ url: url(P), link: host(P), picture: true })
    expect(readUploadLink(url(LOG), GL)).toEqual({ url: url(LOG), link: host(LOG), picture: false })
    expect(readUploadLink('https://example.com/a.png', GL)).toBeNull()
    expect(readUploadLink('/api/file-raw?path=x', GL)).toBeNull()
  })

  it('reads back no route link this page did not make: another repository, host or path', () => {
    const other = { ...GL, host: 'evil.example' }
    expect(readUploadLink(uploadUrl(other, P), GL)).toBeNull()
    expect(readUploadLink(uploadUrl({ ...GL, repo: 'other' }, LOG), GL)).toBeNull()
    expect(readUploadLink(`${ROUTE}?owner=team&repo=app&provider=gitlab&host=gitlab.example.test&path=%2Fetc%2Fpasswd`, GL)).toBeNull()
    expect(readUploadLink(`${url(P)}&extra=1`, GL)).toBeNull()
  })
})

describe('the issue page body', () => {
  it('draws a GitLab picture in place, from the gateway, not "no longer exists"', async () => {
    const body = await page(`Screenshot:\n\n![the bug](${P})\n\nend`)
    const img = body.querySelector('img')
    expect(img?.getAttribute('src')).toBe(url(P))
    expect(img?.getAttribute('alt')).toBe('the bug')
    // A click opens the picture on the code host, never the gateway's route (#659).
    expect(body.querySelector('[data-testid="ee-upload-picture"]')?.getAttribute('href')).toBe(host(P))
    expect(body.textContent).not.toContain('no longer exists')
    expect(body.textContent).not.toContain('Media not loaded')
  })

  it('makes a link to another attachment open on the code host', async () => {
    const body = await page(`The log: [run.log](${LOG}), see [the docs](https://example.com/docs)\n\nend`)
    const link = body.querySelector('[data-testid="ee-upload-link"]')
    expect(link?.getAttribute('href')).toBe(host(LOG))
    // Looks like every other link of the body, not like plain text.
    const plain = body.querySelector('a:not([data-testid])')
    expect(link?.className).toContain('text-accent')
    expect(link?.className).toContain('underline')
    if (plain) expect(link?.className).toBe(plain.className)
    expect(body.querySelector('img')).toBeNull()
  })

  it('shows a picture the gateway refuses as its link', async () => {
    const body = await page(`![the bug](${P})\n\nend`)
    fireEvent.error(body.querySelector('img')!)
    await waitFor(() => expect(body.querySelector('img')).toBeNull())
    const link = body.querySelector('[data-testid="ee-upload-link"]')
    expect(link?.getAttribute('href')).toBe(host(P))
    expect(link?.textContent).toBe('the bug')
  })

  it('leaves no link a person can click pointing at the gateway route (#659)', async () => {
    const body = await page(`![the bug](${P})\n\n<img alt="b" src="${P}">\n\n[run.log](${LOG})\n\nend`)
    expect(body.querySelectorAll('img').length).toBe(2)
    for (const img of body.querySelectorAll('img')) expect(img.getAttribute('src')).toBe(url(P))
    const links = [...body.querySelectorAll('a')]
    expect(links.length).toBe(3)
    for (const a of links) expect(a.getAttribute('href') ?? '').not.toMatch(/^\/api\/apps\/issue-radar-ee\/upload/)
  })
})

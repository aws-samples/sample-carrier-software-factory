/**
 * Issue Radar EE: files GitLab stores with the project, on the issue and merge request
 * pages (#37).
 *
 * GitLab writes an attachment into a description or a comment as a path relative to
 * the project: `![shot](/uploads/<secret>/<file>)` for a picture, `[log](/uploads/…)`
 * for any other file. Rendered as it is, the dashboard reads that path as a file on
 * this computer and says "Image file no longer exists", and the link goes nowhere.
 *
 * Here each such path of the ACTIVE GitLab repository is pointed at the gateway's
 * `GET /upload` (backend `ee_uploads.py`), which reads the file from GitLab with the
 * repository's read account. The dashboard's own markdown does not load a picture from
 * a gateway route, so a picture becomes a LINK marked with {@link PICTURE}, and
 * `components/RefMarkdown.tsx` draws that link as the picture itself, in place
 * (`ee/UploadLink.tsx`). Paths of another shape, other repositories and other forges
 * stay as they were.
 *
 * The route is for drawing only (#659): it answers the dashboard's session, and a tab
 * opened in another browser (the desktop app opens links in the system one) has none, so
 * it got "Token required". Every link a person clicks, on a picture or on any other
 * file, opens the file's own address on the code host ({@link codeHostUrl}), where the
 * person's own sign-in opens it. {@link readUploadLink} hands the page both addresses.
 */
import { repoQuery, type RepoRef } from '../api'
import { repoWebUrl } from '../lib/links'

export const ROUTE = '/api/apps/issue-radar-ee/upload'
/** The fragment that marks a link to the route as a picture to draw. The route never
 * sees it: a browser does not send the fragment. */
export const PICTURE = '#ee-picture'
/** The path GitLab writes, as the backend's `UPLOAD_RE`. */
const UPLOAD = String.raw`/uploads/[0-9a-f]{8,64}/[A-Za-z0-9._%-]{1,255}(?![A-Za-z0-9._%/-])`
/** `![alt](path "title")`, the path optionally in `<…>`. */
const IMAGE = new RegExp(String.raw`!\[([^\]\n]{0,500})\]\([ \t]{0,100}<?(${UPLOAD})>?(?:[ \t]+"[^"\n]{0,500}")?[ \t]{0,100}\)`, 'g')
/** `<img … src=path …>`, quoted or not. */
const IMG_TAG = new RegExp(String.raw`<img\s[^>\n]{0,500}?\bsrc[ \t]{0,10}=[ \t]{0,10}["']?(${UPLOAD})["']?[^>\n]{0,500}>`, 'gi')
const ALT = /\balt[ \t]{0,10}=[ \t]{0,10}(?:"([^"\n]{0,500})"|'([^'\n]{0,500})'|([^\s>]{1,500}))/i
/** `[text](path…)`, not a picture: the `!` before it is not part of the match. */
const LINK = new RegExp(String.raw`(^|[^!])(\[[^\]\n]{0,500}\]\([ \t]{0,100}<?)(${UPLOAD})`, 'g')

/** The gateway's address for the attachment `path` of `ref`. */
export function uploadUrl(ref: RepoRef, path: string): string {
  return `${ROUTE}?${new URLSearchParams({ ...repoQuery(ref), path }).toString()}`
}

/** The attachment's own address on the code host: the project's page, then the path
 * GitLab wrote (`https://<host>/<owner>/<repo>/uploads/<secret>/<file>`). */
export function codeHostUrl(ref: RepoRef, path: string): string {
  return `${repoWebUrl(ref)}${path}`
}

/** The file's own name, for a picture without words of its own. */
function fileName(path: string): string {
  const last = path.slice(path.lastIndexOf('/') + 1)
  try { return decodeURIComponent(last) } catch { return last }
}

/** A link text cannot hold `[`, `]` or a line break. */
const label = (text: string) => text.replace(/[[\]\\]/g, '').trim()

/** Stands for one piece of code while the attachments are pointed at the gateway. */
const HOLD = /\uE000(\d+)\uE001/g
/** A fence line: up to three spaces, then three or more backticks or tildes. */
const FENCE = /^ {0,3}(`{3,}|~{3,})/

/** `content` with each fenced block and inline code span replaced by a {@link HOLD}
 * marker, and the pieces it took out. Code shows its text as written, so an
 * attachment path in it stays a literal (CommonMark: a span closes at the next run of
 * the same number of backticks; a fence at a line of the same mark, at least as long). */
function holdCode(content: string): { text: string; held: string[] } {
  const held: string[] = []
  const hold = (code: string) => `\uE000${held.push(code) - 1}\uE001`
  const lines = content.split(/(?<=\n)/)
  const out: string[] = []
  let prose = ''
  for (let i = 0; i < lines.length; i++) {
    const open = FENCE.exec(lines[i])
    if (!open) { prose += lines[i]; continue }
    const mark = open[1]
    let j = i + 1
    while (j < lines.length) {
      const close = /^ {0,3}(`{3,}|~{3,})[ \t]*\r?\n?$/.exec(lines[j])
      if (close && close[1][0] === mark[0] && close[1].length >= mark.length) break
      j++
    }
    out.push(holdSpans(prose, hold), hold(lines.slice(i, j + 1).join('')))
    prose = ''
    i = j
  }
  out.push(holdSpans(prose, hold))
  return { text: out.join(''), held }
}

function holdSpans(prose: string, hold: (code: string) => string): string {
  let out = ''
  let at = 0
  const runs = /`+/g
  let m: RegExpExecArray | null
  while ((m = runs.exec(prose))) {
    const n = m[0].length
    const end = new RegExp(String.raw`(?<!\`)\`{${n}}(?!\`)`, 'g')
    end.lastIndex = m.index + n
    const close = end.exec(prose)
    if (!close) continue // no closing run: these backticks are plain text
    out += prose.slice(at, m.index) + hold(prose.slice(m.index, close.index + n))
    at = runs.lastIndex = close.index + n
  }
  return out + prose.slice(at)
}

/** `content` with every attachment of `ref`'s own project pointed at the gateway;
 * code (fenced blocks, inline spans) stays as written. */
export function uploadsToGateway(content: string, ref: RepoRef): string {
  if (ref.provider !== 'gitlab' || !content.includes('/uploads/')) return content
  const { text, held } = holdCode(content)
  return pointAtGateway(text, ref).replace(HOLD, (m, i: string) => held[Number(i)] ?? m)
}

function pointAtGateway(content: string, ref: RepoRef): string {
  const picture = (alt: string, path: string) => `[${label(alt) || fileName(path)}](<${uploadUrl(ref, path)}${PICTURE}>)`
  return content
    .replace(IMAGE, (_m, alt: string, path: string) => picture(alt, path))
    .replace(IMG_TAG, (tag: string, path: string) => {
      const m = ALT.exec(tag)
      return picture(m ? m[1] ?? m[2] ?? m[3] ?? '' : '', path)
    })
    .replace(LINK, (_m, lead: string, open: string, path: string) => lead + open + uploadUrl(ref, path))
}

/** For a link the page drew from {@link uploadsToGateway}: the gateway's address to draw
 * a picture from (`url`), the code host's address a click opens (`link`), and whether it
 * is a picture. `null` for any other link, and for a link to the route that names another
 * repository than `ref` or a path GitLab does not write: only what this page pointed at
 * the route is read back, so a link typed into the text cannot choose the host. */
export function readUploadLink(href: string, ref: RepoRef): { url: string; link: string; picture: boolean } | null {
  if (!href.startsWith(`${ROUTE}?`)) return null
  const picture = href.endsWith(PICTURE)
  const url = picture ? href.slice(0, -PICTURE.length) : href
  const query = new URLSearchParams(url.slice(ROUTE.length + 1))
  const path = query.get('path') ?? ''
  if (!new RegExp(`^${UPLOAD}$`).test(path) || url !== uploadUrl(ref, path)) return null
  return { url, link: codeHostUrl(ref, path), picture }
}

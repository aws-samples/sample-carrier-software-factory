/**
 * Issue Radar EE: one GitLab attachment on the issue or merge request page (#37), as
 * `ee/uploads.ts` rewrote it: a picture drawn in place, any other file a link.
 *
 * Drawn here and not by the dashboard's markdown, which does not load a picture from
 * a gateway route. The picture is drawn from the gateway's own `GET /upload` (`url`).
 * Every link, on the picture and on any other file, opens the file's address on the
 * code host (`link`, #659): the route answers only this page's session, and a tab in
 * another browser would get "Token required".
 */
import { isValidElement, useState, type ReactNode } from 'react'

/** The plain text of a link's children: the picture's words, for `alt`. */
function textOf(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(textOf).join('')
  if (isValidElement<{ children?: ReactNode }>(node)) return textOf(node.props.children)
  return ''
}

export default function UploadLink({ url, link, picture, children }: { url: string; link: string; picture: boolean; children: ReactNode }) {
  const [broken, setBroken] = useState(false)
  if (!picture || broken) {
    // The class of a link the dashboard's markdown draws (components/MarkdownRenderer.tsx).
    return (
      <a href={link} target="_blank" rel="noopener noreferrer" data-testid="ee-upload-link"
        className="text-accent underline underline-offset-2 decoration-accent/40 hover:decoration-accent">{children}</a>
    )
  }
  // A click opens the picture at full size, on the code host.
  return (
    <a href={link} target="_blank" rel="noopener noreferrer" data-testid="ee-upload-picture" className="inline-block max-w-full">
      <img src={url} alt={textOf(children)} loading="lazy" className="max-w-full rounded" onError={() => setBroken(true)} />
    </a>
  )
}

/**
 * EE (#651): the note's "What changed" as the Markdown the notice renders.
 *
 * The section is rendered with the dashboard's Markdown renderer, as an issue's description is.
 * Before that, two kinds of node are made inert, where the renderer's own parser finds them:
 *
 * - an image (`![alt](address)`, `![alt][ref]`) becomes a link to it: a `\` before its `!`;
 * - raw HTML (`<img>`, `<video>`, `<script>`, ...) becomes text: each `<` in it becomes `&lt;`.
 *
 * The nodes are found by parsing, not by reading the text: the same remark parser and plugins
 * as the renderer (`REMARK_BASE_PLUGINS` and remark-math), on the text the renderer parses
 * (its own `fixCodeFences`, `capWhitespaceRuns`, `fixUnencodedLinkDestinations`,
 * `fixCjkAutolinkBoundaries`). So code (a fence, an inline span, math) is kept as written, and
 * a text that only looks like code to a reader of the text is not. Making one node inert can
 * change how the rest parses (a backtick that a tag hid now opens a code span), so it parses
 * again until no such node is left; a note that still has one after `MAX_PASSES` is not
 * rendered as Markdown at all (`null`: the notice shows it as plain text).
 *
 * The renderer itself also loads no picture, video or sound from another host before a click
 * (its remote-media gate); this step keeps such a note from even offering one.
 * `#123` becomes a link to that issue of the factory's repository (`repository` of
 * `GET /release/notice`), as `linkifyIssueRefs` does for an issue's description.
 */
import remarkMath from 'remark-math'
import remarkParse from 'remark-parse'
import { unified } from 'unified'
import { visit } from 'unist-util-visit'
import type { Node } from 'unist'

import { fixCjkAutolinkBoundaries, fixCodeFences, fixUnencodedLinkDestinations } from '../../../components/MarkdownRenderer'
import { REMARK_BASE_PLUGINS } from '../../../components/markdown/remarkBase'
import { capWhitespaceRuns } from '../../../utils/markdownDepthBound'
import type { RepoRef } from '../api'
import { linkifyIssueRefs } from '../lib/refLinks'

/** The renderer's parse: its base plugins and remark-math as it configures it. */
const parser = unified().use(remarkParse).use(REMARK_BASE_PLUGINS).use(remarkMath, { singleDollarTextMath: false })

const UNSAFE = new Set(['html', 'image', 'imageReference'])
export const MAX_PASSES = 8

type Edit = { at: number; end: number; kind: 'html' | 'image' }

function unsafeIn(text: string): Edit[] {
  const tree = parser.runSync(parser.parse(text)) as Node
  const out: Edit[] = []
  visit(tree, (node: Node) => {
    if (!UNSAFE.has(node.type)) return
    const at = node.position?.start.offset
    const end = node.position?.end.offset
    // A node with no place in the text cannot be edited: count it, so the note is not rendered.
    out.push({ at: at ?? -1, end: end ?? -1, kind: node.type === 'html' ? 'html' : 'image' })
  })
  return out
}

/** The text the renderer parses for *text* (MarkdownRenderer, before `ParsedMarkdown`). */
function asRendered(text: string): string {
  return fixCjkAutolinkBoundaries(fixUnencodedLinkDestinations(fixCodeFences(capWhitespaceRuns(text))))
}

/** For a test: the images and raw HTML the renderer's parser finds in *text*. */
export function unsafeNodes(text: string): number {
  return unsafeIn(asRendered(text)).length
}

function inert(text: string, edits: Edit[]): string | null {
  let out = text
  for (const e of [...edits].sort((a, b) => b.at - a.at)) {
    if (e.at < 0 || e.end < e.at) return null
    out = e.kind === 'image'
      ? `${out.slice(0, e.at)}\\${out.slice(e.at)}`
      : `${out.slice(0, e.at)}${out.slice(e.at, e.end).replaceAll('<', '&lt;')}${out.slice(e.end)}`
  }
  return out
}

/** The Markdown to render, or `null` when it cannot be made inert (show it as plain text). */
export function noteMarkdown(lines: readonly string[], repository: RepoRef | null | undefined): string | null {
  const source = lines.join('\n')
  let text: string | null = repository ? linkifyIssueRefs(source, repository) : source
  for (let pass = 0; pass < MAX_PASSES && text !== null; pass++) {
    const edits = unsafeIn(text)
    if (edits.length === 0) break
    text = inert(text, edits)
  }
  // The renderer parses its own preparation of the text: nothing may be left there either.
  return text !== null && unsafeNodes(text) === 0 ? text : null
}

// Markdown body (issue/PR description or comment) whose SAME-REPO issue and PR
// references open inside the app instead of in the browser.
//
// Drop-in replacement for <MarkdownRenderer content={…} /> at the body call
// sites of the two detail panes. Two things happen here:
//
//   1. Bare `#123` shorthand is rewritten into a real markdown link, because the
//      raw markdown GitHub's API returns carries it as plain text (GitHub's own
//      web UI linkifies it at render time).
//   2. Every rendered anchor that resolves to a reference into the ACTIVE repo is
//      rendered as <RefLink> instead of a plain anchor, via MarkdownRenderer's
//      `LinkOverrideCtx` seam.
//
// The markdown pipeline itself is untouched, and no rendered DOM is mutated after
// the fact: every link the app does NOT claim (other repos, other hosts, docs,
// commits) renders exactly as before.
import { useCallback, useMemo } from 'react'
import MarkdownRenderer, { LinkOverrideCtx, type LinkOverride } from '../../../components/MarkdownRenderer'
import { useIssueRadar } from '../context'
import { linkifyIssueRefs, parseRepoRef } from '../lib/refLinks'
import { readUploadLink, uploadsToGateway } from '../ee/uploads'
import UploadLink from '../ee/UploadLink'
import RefLink from './RefLink'

export default function RefMarkdown({ content }: { content: string }) {
  const { active } = useIssueRadar()

  // EE: GitLab's own attachments are read through the gateway (#37).
  const linkified = useMemo(() => linkifyIssueRefs(uploadsToGateway(content, active), active), [content, active])

  const override = useCallback<LinkOverride>(({ href, children }) => {
    const upload = readUploadLink(href, active)  // EE: drawn by EE, a picture in place (#37)
    if (upload) return <UploadLink url={upload.url} link={upload.link} picture={upload.picture}>{children}</UploadLink>
    const target = parseRepoRef(href, active)
    if (!target) return null
    return <RefLink target={target} href={href}>{children}</RefLink>
  }, [active])

  return (
    <LinkOverrideCtx.Provider value={override}>
      <MarkdownRenderer content={linkified} />
    </LinkOverrideCtx.Provider>
  )
}

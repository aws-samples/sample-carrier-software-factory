/**
 * EE (#130): the item a "referenced this in …" timeline row names, for the issue and the
 * merge request pages. Upstream wrote the change-request sign for both kinds, with no
 * space: on GitLab an issue read "issue!2", which is how GitLab writes merge request 2.
 * Here an issue is "issue #2" everywhere, a merge request carries the code host's sign
 * ("MR !2" on GitLab, "PR #2" on GitHub), and a reference the code host gave no address
 * for is plain text rather than a link that goes nowhere (GitLab's system notes carry
 * none, and one may name another project's item, so none is guessed).
 */
import { providerTerms } from '../lib/links'
import { safeHttpUrl } from '../../../lib/safeUrl'
import type { RepoRef } from '../api'

export function crossRefLabel(source: { is_pr?: boolean | null; number?: number | null } | null | undefined,
  ref: Pick<RepoRef, 'provider'> | undefined): string {
  const terms = providerTerms(ref)
  return source?.is_pr ? `${terms.changeRequestShort} ${terms.sigil}${source?.number ?? ''}` : `issue #${source?.number ?? ''}`
}

export default function CrossRef({ source, repoRef }: {
  source: { is_pr?: boolean | null; number?: number | null; url?: string | null } | null | undefined
  repoRef: Pick<RepoRef, 'provider'> | undefined
}) {
  const href = safeHttpUrl(source?.url ?? '')
  const text = crossRefLabel(source, repoRef)
  return href
    ? <a href={href} target="_blank" rel="noreferrer" className="text-accent hover:underline">{text}</a>
    : <span className="text-accent" data-testid="ee-cross-ref-text">{text}</span>
}

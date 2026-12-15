/**
 * EE (#661): the code host's own closing links, shown under the title.
 *
 * On a merge request page: "Closes #24" for each issue the code host says this
 * merge request closes (`detail.closing_issues`). On an issue page: "Closed by
 * !33" for each merge request the code host says closes it (`detail.closing_prs`),
 * with the change-request sigil of the provider (`!` on GitLab, `#` on GitHub).
 *
 * These are the code host's own links (`closes_issues`/`closed_by` on GitLab,
 * the closing references on GitHub), NOT the mentions in "Linked merge requests
 * & issues". A click opens the item on the code host, with the person's own
 * sign-in, the same way a cross-reference row does. No line when there is none.
 */
import { providerTerms } from '../lib/links'
import { safeHttpUrl } from '../../../lib/safeUrl'
import { i18nT } from '../../../i18n/t'
import type { ClosingRef, RepoRef } from '../api'

/** The code host's own state words, normalized and localized (#661, the review's
 * advisory): GitLab `opened` and GitHub `open` are one "open" state, so the same
 * lifecycle never shows two different words. An unknown state falls back to its
 * raw text rather than being hidden. */
function stateLabel(state: string): string {
  const s = state.toLowerCase()
  if (s === 'open' || s === 'opened') return i18nT('apps.issueRadarEe.closing.state_open')
  if (s === 'merged') return i18nT('apps.issueRadarEe.closing.state_merged')
  if (s === 'closed') return i18nT('apps.issueRadarEe.closing.state_closed')
  return state
}

/** The factory AI review verdict beside a closing merge request (#661, Expected
 * point 2): the colour the rest of the app gives a pass, a block and a run, and
 * the catalog key of its word. Whole literal keys (not a key built at run time),
 * so the key check sees each. */
const REVIEW: Record<'pass' | 'block' | 'running', { tone: string; key: string }> = {
  pass: { tone: 'text-ok', key: 'apps.issueRadarEe.closing.review_pass' },
  block: { tone: 'text-danger', key: 'apps.issueRadarEe.closing.review_block' },
  running: { tone: 'text-muted', key: 'apps.issueRadarEe.closing.review_running' },
}

export default function ClosingRefs({ refs, kind, repoRef }: {
  refs: ClosingRef[] | undefined
  /** `issue` on a merge request page (it closes issues), `pr` on an issue page
   * (merge requests close it). */
  kind: 'issue' | 'pr'
  repoRef: Pick<RepoRef, 'provider'> | undefined
}) {
  if (!refs || refs.length === 0) return null
  const terms = providerTerms(repoRef)
  const sigil = kind === 'pr' ? terms.sigil : '#'
  const label = kind === 'pr'
    ? i18nT('apps.issueRadarEe.closing.closedBy')
    : i18nT('apps.issueRadarEe.closing.closes')
  return (
    <div
      className="basis-full flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[12px]"
      data-testid={kind === 'pr' ? 'ee-issue-closed-by' : 'ee-pr-closes'}
    >
      <span className="text-muted">{label}</span>
      {refs.map((r) => {
        const href = safeHttpUrl(r.url ?? '') ?? undefined
        const text = `${sigil}${r.number}`
        const verdict = kind === 'pr' ? r.ai_review?.verdict : undefined
        return (
          <span key={r.number} className="inline-flex items-center gap-1">
            {href
              ? <a href={href} target="_blank" rel="noreferrer" className="font-mono text-accent hover:underline">{text}</a>
              : <span className="font-mono text-accent" data-testid="ee-closing-ref-text">{text}</span>}
            <span className="text-muted">{stateLabel(r.state)}</span>
            {verdict && (
              <span className={REVIEW[verdict].tone} data-testid="ee-closing-ref-review">
                · {i18nT('apps.issueRadarEe.closing.review')} {i18nT(REVIEW[verdict].key)}
              </span>
            )}
          </span>
        )
      })}
    </div>
  )
}

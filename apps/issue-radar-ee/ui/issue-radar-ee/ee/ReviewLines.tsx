/**
 * EE: the review checks of a merge request that waits for the person's approval,
 * as the Approve cards draw them (the Overview's list and the merge request page).
 *
 * A review line is the result of a CI check, known by the check's NAME: the route
 * calls it "security" when the name says so and "general" otherwise. So every line
 * shows that name beside the verdict, and a line exists only for a check that
 * exists. A check without a verdict says that it is still running or did not run;
 * it never reads as an approval.
 *
 * The name and the address come from the code host and may be written by anyone
 * who can add a check. The name is set apart from the verdict (its own box, cut
 * when long), so a check cannot write a verdict into its own name. A line links
 * only to an https address on the repository's own host, and names any other host
 * as text.
 */
import { CircleAlert, CircleCheck, CircleDashed, CircleX, type LucideIcon } from 'lucide-react'

import { safeHttpUrl } from '../../../lib/safeUrl'
import { reviewHostText, reviewText } from './issuesCopy'
import type { Review } from './needsYouApi'

type Tone = 'ok' | 'danger' | 'warn' | 'muted'
const TONES: Record<Tone, { Icon: LucideIcon; color: string }> = {
  ok: { Icon: CircleCheck, color: 'text-ok' },
  danger: { Icon: CircleX, color: 'text-danger' },
  warn: { Icon: CircleAlert, color: 'text-warn' },
  muted: { Icon: CircleDashed, color: 'text-muted' },
}

/** Green only for an approval the route named; anything else is not one. */
export function toneOf(r: Pick<Review, 'verdict' | 'code'>): Tone {
  if (r.verdict === 'approve') return 'ok'
  if (r.verdict === 'reject') return 'danger'
  return !r.verdict && r.code === 'running' ? 'warn' : 'muted'
}

const parsed = (address: string | null | undefined): URL | null => {
  try { return new URL(address ?? '') } catch { return null }
}

/**
 * The origin a review may link to: the https origin of the merge request's own
 * address (*own*, which the route keeps to the repository's host), and only when
 * it is the active repository's host where that is known. Empty when there is none.
 */
export function ownOrigin(own: string | null | undefined, host?: string | null): string {
  const u = parsed(safeHttpUrl(own ?? ''))
  if (!u || u.protocol !== 'https:') return ''
  if (host && u.host.toLowerCase() !== host.toLowerCase()) return ''
  return u.origin
}

/** The check's name, set apart from the verdict: its page as a link on the own origin, another host as text. */
function Check({ review, origin }: { review: Review; origin: string }) {
  const u = parsed(safeHttpUrl(review.url ?? ''))
  const name = review.by ?? ''
  const box = 'inline-block max-w-[220px] truncate align-bottom font-mono text-[11px] px-1 rounded border border-border'
  if (u && origin && u.protocol === 'https:' && u.origin === origin) {
    return <a href={u.href} target="_blank" rel="noreferrer" title={name} className={`${box} text-accent underline cursor-pointer`}>{name || u.host}</a>
  }
  return (
    <>
      {name && <span title={name} className={box}>{name}</span>}
      {u && u.host && <> {reviewHostText(u.host)}</>}
    </>
  )
}

interface Props {
  reviews: Review[] | null | undefined
  /** The merge request's own address. */
  own: string
  /** The active repository's host, when it has one of its own. */
  host?: string | null
}

/** One short line: every review check with its verdict and the check's own name. */
export function ReviewsLine({ reviews, own, host, className = '' }: Props & { className?: string }) {
  if (!reviews?.length) return null
  const origin = ownOrigin(own, host)
  return (
    <div className={`flex items-center flex-wrap gap-x-3 gap-y-1 text-[12px] text-muted ${className}`} data-testid="ee-reviews-line">
      {reviews.map((r, i) => {
        const tone = toneOf(r)
        const { Icon, color } = TONES[tone]
        return (
          <span key={`${r.by ?? r.name}:${i}`} className="inline-flex items-center gap-1 whitespace-nowrap" data-tone={tone}>
            <Icon size={13} className={color} aria-hidden="true" />
            {reviewText(r.name, r.verdict, r.code)}
            {(r.by || r.url) && <Check review={r} origin={origin} />}
          </span>
        )
      })}
    </div>
  )
}

/** One row per review check, with its note when it has one: the "review notes" of the card's details. */
export function ReviewNotes({ reviews, own, host }: Props) {
  if (!reviews?.length) return null
  const origin = ownOrigin(own, host)
  return (
    <>
      {reviews.map((r, i) => {
        const tone = toneOf(r)
        const { Icon, color } = TONES[tone]
        return (
          <div key={`${r.by ?? r.name}:${i}`} className="flex items-start gap-2 py-1" data-testid="ee-review-note" data-tone={tone}>
            <Icon size={13} className={`mt-[3px] flex-shrink-0 ${color}`} aria-hidden="true" />
            <div className="flex-1 min-w-0">
              <span className="font-medium text-text-strong">{reviewText(r.name, r.verdict, r.code)}</span>
              {(r.by || r.url) && <> <Check review={r} origin={origin} /></>}
              {/* The check's own one line, as text. */}
              {r.note && <div className="text-muted">{r.note}</div>}
            </div>
          </div>
        )
      })}
    </>
  )
}

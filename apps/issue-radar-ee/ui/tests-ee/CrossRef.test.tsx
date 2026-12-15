/**
 * Issue Radar EE (#130): a "referenced this in …" row names an issue as "issue #N" and a
 * merge request with the code host's sign, and a reference without an address is text.
 */
import { cleanup, render, screen } from '@testing-library/react'

const { default: CrossRef, crossRefLabel } = await import('../apps/issue-radar-ee/ee/CrossRef')
const GITLAB = { provider: 'gitlab' } as never
const GITHUB = { provider: 'github' } as never

describe('cross references (#130)', () => {
  it('an issue is "issue #N" on every host; a merge request carries the host\'s sign', () => {
    expect(crossRefLabel({ is_pr: false, number: 2 }, GITLAB)).toBe('issue #2')
    expect(crossRefLabel({ is_pr: true, number: 2 }, GITLAB)).toBe('MR !2')
    expect(crossRefLabel({ is_pr: true, number: 2 }, GITHUB)).toBe('PR #2')
  })

  it('links only an address the code host gave', () => {
    render(<CrossRef source={{ is_pr: false, number: 2, url: null }} repoRef={GITLAB} />)
    expect(screen.getByTestId('ee-cross-ref-text').textContent).toBe('issue #2')
    expect(screen.queryByRole('link')).toBeNull()
    cleanup()
    render(<CrossRef source={{ is_pr: true, number: 7, url: 'https://gitlab.example/-/merge_requests/7' }} repoRef={GITLAB} />)
    expect(screen.getByRole('link', { name: 'MR !7' }).getAttribute('href')).toBe('https://gitlab.example/-/merge_requests/7')
    cleanup()
  })

  it('the issue page\'s timeline row uses it (GitLab showed "issue!2" there)', async () => {
    const { eventVisual } = await import('../apps/issue-radar-ee/components/IssueDetail')
    const ev = { kind: 'cross-referenced', actor: 'bot', created_at: '2026-11-12T00:00:00Z',
      source: { number: 2, title: null, url: null, state: null, is_pr: false } } as never
    render(<>{eventVisual(ev, { owner: 'ee-probe', repo: 'night-1115', provider: 'gitlab' } as never, new Map()).body}</>)
    expect(screen.getByTestId('ee-cross-ref-text').textContent).toBe('issue #2')
    cleanup()
  })
})

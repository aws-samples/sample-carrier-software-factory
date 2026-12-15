/**
 * Issue Radar EE (#661): the code host's own closing links under the title.
 * A merge request page shows "Closes #N" for each issue it closes; an issue page
 * shows "Closed by !N" (GitLab sign) for each merge request that closes it. The
 * link is the code host's own address; there is no line when there is none.
 */
import { cleanup, render, screen } from '@testing-library/react'

const { default: ClosingRefs } = await import('../apps/issue-radar-ee/ee/ClosingRefs')
const GITLAB = { provider: 'gitlab' } as never
const GITHUB = { provider: 'github' } as never

describe('closing links (#661)', () => {
  it('a merge request page lists the issues it closes, linked to the code host', () => {
    render(<ClosingRefs kind="issue" repoRef={GITLAB} refs={[
      { number: 24, state: 'opened', url: 'https://g.example/grp/app/-/issues/24' },
      { number: 25, state: 'closed', url: 'https://g.example/grp/app/-/issues/25' },
    ]} />)
    const box = screen.getByTestId('ee-pr-closes')
    const links = screen.getAllByRole('link')
    expect(links.map((l) => l.textContent)).toEqual(['#24', '#25'])
    expect(links[0].getAttribute('href')).toBe('https://g.example/grp/app/-/issues/24')
    // State is normalized and localized: GitLab's "opened" shows as "open".
    expect(box.textContent).toContain('open')
    expect(box.textContent).not.toContain('opened')
    expect(box.textContent).toContain('closed')
    cleanup()
  })

  it('an issue page lists the merge requests that close it, with the host sign', () => {
    render(<ClosingRefs kind="pr" repoRef={GITLAB} refs={[
      { number: 33, state: 'merged', merged: true, url: 'https://g.example/grp/app/-/merge_requests/33' },
    ]} />)
    expect(screen.getByTestId('ee-issue-closed-by')).toBeTruthy()
    const link = screen.getByRole('link', { name: '!33' })
    expect(link.getAttribute('href')).toBe('https://g.example/grp/app/-/merge_requests/33')
    cleanup()
    // GitHub uses `#` for a pull request too, and its "open" matches GitLab's "opened".
    render(<ClosingRefs kind="pr" repoRef={GITHUB} refs={[
      { number: 7, state: 'open', url: 'https://github.com/grp/app/pull/7' },
    ]} />)
    expect(screen.getByRole('link', { name: '#7' }).getAttribute('href')).toBe('https://github.com/grp/app/pull/7')
    expect(screen.getByTestId('ee-issue-closed-by').textContent).toContain('open')
    cleanup()
  })

  it('an issue page shows each closing merge request\'s AI review result (Expected 2)', () => {
    render(<ClosingRefs kind="pr" repoRef={GITLAB} refs={[
      { number: 31, state: 'opened', url: 'https://g.example/grp/app/-/merge_requests/31', ai_review: { verdict: 'pass' } },
      { number: 32, state: 'opened', url: 'https://g.example/grp/app/-/merge_requests/32', ai_review: { verdict: 'block' } },
      { number: 33, state: 'opened', url: 'https://g.example/grp/app/-/merge_requests/33', ai_review: { verdict: 'running' } },
      { number: 34, state: 'merged', merged: true, url: 'https://g.example/grp/app/-/merge_requests/34' },
    ]} />)
    const reviews = screen.getAllByTestId('ee-closing-ref-review')
    // One per ref that carries a verdict; the merged one without a verdict shows none.
    expect(reviews.map((r) => r.textContent?.replace(/\s+/g, ' ').trim())).toEqual([
      '· AI review passed', '· AI review blocked', '· AI review running',
    ])
    cleanup()
  })

  it('the AI review result is the issue page only, never the merge request page', () => {
    render(<ClosingRefs kind="issue" repoRef={GITLAB} refs={[
      { number: 24, state: 'opened', url: 'https://g.example/grp/app/-/issues/24', ai_review: { verdict: 'block' } },
    ]} />)
    expect(screen.queryByTestId('ee-closing-ref-review')).toBeNull()
    cleanup()
  })

  it('shows no line when there is no closing link', () => {
    const { container: a } = render(<ClosingRefs kind="issue" repoRef={GITLAB} refs={[]} />)
    expect(a.firstChild).toBeNull()
    cleanup()
    const { container: b } = render(<ClosingRefs kind="pr" repoRef={GITLAB} refs={undefined} />)
    expect(b.firstChild).toBeNull()
    cleanup()
  })

  it('a reference with no code-host address is plain text, not a dead link', () => {
    render(<ClosingRefs kind="issue" repoRef={GITLAB} refs={[{ number: 9, state: 'opened', url: null }]} />)
    expect(screen.getByTestId('ee-closing-ref-text').textContent).toBe('#9')
    expect(screen.queryByRole('link')).toBeNull()
    cleanup()
  })
})

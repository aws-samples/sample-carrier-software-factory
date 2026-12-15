/**
 * Issue Radar EE (#137): a cached issue or merge request list says when it was read
 * when the watcher's last read failed or the rows are older than two of its passes,
 * and says nothing for a fresh list.
 */
import { render, screen } from '@testing-library/react'

import ListFreshness, { OLD_LIST_SECS } from '../apps/issue-radar-ee/ee/ListFreshness'

const NOW = new Date(2026, 10, 19, 23, 0, 0).getTime()

describe('ListFreshness', () => {
  it('shows nothing for a fresh cached list or a live answer', () => {
    const { container, rerender } = render(
      <ListFreshness data={{ from_cache: true, age_sec: 30, reconcile_error: '' }} provider="GitLab" testId="f" now={NOW} />)
    expect(container).toBeEmptyDOMElement()
    rerender(<ListFreshness data={{ from_cache: false }} provider="GitLab" testId="f" now={NOW} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('says when an old list was read', () => {
    render(<ListFreshness data={{ from_cache: true, age_sec: OLD_LIST_SECS + 600 }} provider="GitLab" testId="f" now={NOW} />)
    expect(screen.getByTestId('f')).toHaveTextContent(/as of 22:30|as of 10:30/)
  })

  it('says that the last read failed, with the error', () => {
    render(<ListFreshness data={{ from_cache: true, age_sec: 60, reconcile_error: 'pulls: OSError' }} provider="GitLab" testId="f" now={NOW} />)
    const mark = screen.getByTestId('f')
    expect(mark).toHaveTextContent(/as of/)
    expect(mark.getAttribute('title')).toContain('The last read of GitLab failed (pulls: OSError)')
  })
})

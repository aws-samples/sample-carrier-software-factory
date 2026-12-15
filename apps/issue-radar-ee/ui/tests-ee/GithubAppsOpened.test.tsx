/**
 * Issue Radar EE (#531): "a form is open" belongs to the App it was opened for. A line whose Apps had no form
 * opened from this page shows its main button and no sentence about a tab; the line whose App had one shows
 * "Open the form again". The line itself (`githubLine`), on the pass fixtures.
 */
import { render, screen, within } from '@testing-library/react'
import { githubLine } from '../apps/issue-radar-ee/ee/GithubApps'
import type { PassRun } from '../apps/issue-radar-ee/ee/githubPassApi'
import * as gx from './eeown-githubPassFixtures'

function run(data: PassRun['data'], opened: string[]): PassRun {
  return {
    data, loading: false, stale: false, busy: false, error: null, errorFrom: null, started: opened.length > 0,
    opened: new Set(opened), returned: null, start: vi.fn(), forget: vi.fn(), handOff: vi.fn(), forgetting: null,
  }
}

function show(pass: PassRun, mode: 'accounts' | 'crews') {
  const line = githubLine(pass, { mode, owner: gx.OWNER, repo: gx.REPO, paste: null })!
  render(<div data-testid="line">{line.action}{line.body}</div>)
  return screen.getByTestId('line')
}

describe('a form opened from this page counts for its own App (#531)', () => {
  it('the crews line of a new crew shows its main button although a form went out for a role before', () => {
    // The roles' Apps were made through forms this page opened; the crew's App never had one.
    const line = show(run(gx.PASS_CREW_LATER, ['automation', 'triager', 'merger']), 'crews')
    expect(within(line).getByRole('button', { name: /Create its App on GitHub/ })).toBeInTheDocument()
    expect(within(line).queryByRole('button', { name: /Open the form again/ })).toBeNull()
    expect(within(line).queryByTestId('ee-gh-again')).toBeNull()
    expect(within(line).getByTestId('ee-gh-what')).toBeInTheDocument()
  })

  it('the line whose App had its form opened here says so, and offers to open it again', () => {
    const out = { ...gx.PASS_C1, apps: gx.PASS_C1.apps.map((a, i) => (i === 0 ? { ...a, state: 'not_finished' as const } : a)) }
    const line = show(run(out, ['automation']), 'accounts')
    expect(within(line).getByRole('button', { name: /Open the form again/ })).toBeInTheDocument()
    expect(within(line).getByTestId('ee-gh-again')).toHaveTextContent('A tab with the form for the next App was opened.')
  })

  it('a form handed out by the gateway after an Install, not by this page, is no tab of this page', () => {
    // GitHub's return made the triager's form ready for the page after Install (#531): this page opened none.
    const line = show(run({ ...gx.PASS_NOT_FINISHED }, []), 'accounts')
    expect(within(line).queryByTestId('ee-gh-again')).toBeNull()
    expect(within(line).getByRole('button', { name: /Continue on GitHub/ })).toBeInTheDocument()
  })
})

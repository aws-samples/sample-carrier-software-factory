/**
 * Issue Radar EE (#127): on GitLab a member's badge says GitLab's role name (Reporter,
 * Developer, …), not GitHub's ("Triage", "Write"); elsewhere the upstream label stays.
 */
import { cleanup, render, screen } from '@testing-library/react'

const MemberBadge = (await import('../apps/issue-radar-ee/components/MemberBadge')).default
const { ActiveRepoCtx, gitlabRoleLabel } = await import('../apps/issue-radar-ee/ee/gitlabRoles')
type Ref = Parameters<typeof gitlabRoleLabel>[1]

describe('GitLab role names (#127)', () => {
  it('maps every normalized role to its GitLab name on GitLab only', () => {
    const gl = { provider: 'gitlab' } as Ref
    expect(['admin', 'maintain', 'write', 'triage', 'read'].map((r) => gitlabRoleLabel(r, gl)))
      .toEqual(['Owner', 'Maintainer', 'Developer', 'Reporter', 'Guest'])
    expect(gitlabRoleLabel('triage', { provider: 'github' } as Ref)).toBeNull()
    expect(gitlabRoleLabel('toString', gl)).toBeNull()
    expect(gitlabRoleLabel('triage', null)).toBeNull()
  })

  it('the badge next to an author', () => {
    const gitlab = { owner: 'ee-probe', repo: 'ka-boo', provider: 'gitlab' } as never
    render(<ActiveRepoCtx.Provider value={gitlab}><MemberBadge role="triage" /></ActiveRepoCtx.Provider>)
    expect(screen.getByText('Reporter')).toBeTruthy()
    expect(screen.queryByText('Triage')).toBeNull()
    cleanup()
    const github = { owner: 'octo', repo: 'app', provider: 'github' } as never
    render(<ActiveRepoCtx.Provider value={github}><MemberBadge role="triage" /></ActiveRepoCtx.Provider>)
    expect(screen.queryByText('Reporter')).toBeNull()
    expect(screen.getByText(/triage/i)).toBeTruthy()  // upstream's label
    cleanup()
  })
})

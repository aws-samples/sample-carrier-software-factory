/**
 * Issue Radar EE (#131): a GitLab merge request's sidebar says GitLab's merge status in
 * words, not "Unknown"; off GitLab upstream's labels stay.
 */
const { gitlabMergeLabel } = await import('../apps/issue-radar-ee/ee/gitlabMergeStatus')
const GITLAB = { provider: 'gitlab' } as never

describe('GitLab merge status (#131)', () => {
  it('names the statuses GitLab sends', () => {
    expect(['mergeable', 'not_approved', 'ci_must_pass', 'conflict', 'need_rebase', 'draft_status']
      .map((s) => gitlabMergeLabel(s, GITLAB)))
      .toEqual(['Mergeable', 'Needs approval', 'Pipeline must pass', 'Conflicting', 'Needs rebase', 'Draft'])
    expect(gitlabMergeLabel('MERGEABLE', GITLAB)).toBe('Mergeable')
    expect(gitlabMergeLabel('can_be_merged', GITLAB)).toBe('No conflicts')  // legacy merge_status: not "ready"
  })

  it('a status it does not know reads as itself, never "Unknown"', () => {
    expect(gitlabMergeLabel('some_new_status', GITLAB)).toBe('Some new status')
    expect(gitlabMergeLabel('toString', GITLAB)).toBe('Tostring')
  })

  it('off GitLab, upstream labels stay', () => {
    expect(gitlabMergeLabel('mergeable', { provider: 'github' } as never)).toBeNull()
    expect(gitlabMergeLabel('mergeable', null)).toBeNull()
  })
})

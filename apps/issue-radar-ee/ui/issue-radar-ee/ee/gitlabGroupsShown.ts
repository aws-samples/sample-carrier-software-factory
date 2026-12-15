/**
 * EE (#688): when "GitLab groups" shows. With a GitLab repository connected; and also while a
 * group is followed (the "Review requests" dashboard lists its merge requests, and these settings
 * are the only place to unfollow it, review of !735), or when the settings are opened at that
 * section. On a gateway with GitHub repositories only and no followed group, it is not shown.
 */
import { QueryClientContext } from '@tanstack/react-query'
import { useContext, useEffect, useState } from 'react'

import type { GitLabGroup } from '../api'
import { GITLAB_GROUPS_QUERY_KEY } from '../lib/gitlabGroups'

export function gitlabGroupsShown(
  repos: readonly { provider?: string }[], followed: number, openedAtGroups: boolean,
): boolean {
  return openedAtGroups || followed > 0 || repos.some((r) => r.provider === 'gitlab')
}

/** How many groups are followed, from the shared cache entry the rail's dashboards fill; 0 when
 * no query client is mounted (a rail rendered on its own) or nothing was read yet. It asks
 * nothing itself. */
export function useFollowedGitlabGroups(): number {
  const client = useContext(QueryClientContext)
  const read = () => (client?.getQueryData<GitLabGroup[]>(GITLAB_GROUPS_QUERY_KEY) ?? []).length
  const [count, setCount] = useState(read)
  useEffect(() => {
    if (!client) return undefined
    setCount(read())
    return client.getQueryCache().subscribe(() => setCount(read()))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `read` closes over `client` only
  }, [client])
  return count
}

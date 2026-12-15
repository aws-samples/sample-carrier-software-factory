// #48: one table of what each role may read and write (backend/ee_permissions.py).
// The setup page's texts are built from the file generated from it; this test
// fails when a text states a level, a scope or a GitHub permission the table does not.
import { describe, expect, it } from 'vitest'

import { PERMISSIONS } from '../apps/issue-radar-ee/ee/permissions.generated'
import { accountHint, problemCopy, roleGuide } from '../apps/issue-radar-ee/ee/setupCopy'

const ROLES = ['operator', 'automation', 'triager', 'merger', 'crew'] as const
type Perms = Record<string, string>
const names = PERMISSIONS.github_names as Perms
const access = PERMISSIONS.github_access as Perms
const line = (perms: Perms) => Object.entries(perms).map(([k, v]) => `${names[k]}: ${access[v]}`).join(' · ')
/** Every "<Permission>: <Access>" a text states. */
const stated = (text: string) => [...text.matchAll(new RegExp(`(${Object.values(names).join('|')}): (Read and write|Read-only)`, 'g'))].map((m) => m[0])

describe('the permission texts equal the one table (#48)', () => {
  it.each(ROLES)('GitHub, %s: the permission line and the "add only when" lines', (role) => {
    const row = PERMISSIONS.roles[role]
    for (const v of roleGuide('github', role, 'github.com').variants) {
      const text = v.steps.join('\n')
      expect(text).toContain(line(row.github as Perms))
      for (const o of row.options as readonly { when: string; github: Perms }[]) {
        expect(v.steps).toContain(`${o.when}: add ${line(o.github)}. Otherwise leave it off.`)
      }
      // Nothing else: every permission the guide states is the table's, base or option.
      const allowed = new Set([...stated(line(row.github as Perms)),
        ...(row.options as readonly { github: Perms }[]).flatMap((o) => stated(line(o.github)))])
      // The merger's and the operator's notes name a permission in a sentence, not as a grant.
      const grants = v.steps.filter((x) => !x.startsWith('Verify shows') && !x.startsWith('GitHub counts') && !x.startsWith('Issues is Read and write so'))
      for (const s of stated(grants.join('\n'))) expect(allowed).toContain(s)
    }
  })

  it.each(ROLES)('GitLab, %s: the role and the token scopes', (role) => {
    const g = PERMISSIONS.roles[role].gitlab
    const scopes = g.scopes.map((s) => `\`${s}\``).join(' and ')
    for (const v of roleGuide('gitlab', role, 'gitlab.example.com').variants) {
      const text = v.steps.join('\n')
      expect(text).toContain(`Scopes: ${scopes}.`)
      if (role !== 'operator') expect(text).toMatch(new RegExp(`[Rr]ole:? ${g.level_name}\\b`))
      // No scope the table does not list.
      for (const s of ['api', 'read_api', 'write_repository', 'read_repository']) {
        if (!(g.scopes as readonly string[]).includes(s)) expect(text).not.toContain(`\`${s}\``)
      }
    }
    const hint = accountHint('gitlab', role, 'northwind/mobile-api')
    expect(hint).toContain(`scope${g.scopes.length > 1 ? 's' : ''} ${g.scopes.join(' and ')}.`)
    if (role !== 'operator') expect(hint).toContain(`role ${g.level_name},`)
  })

  it('the merger is the only role with two GitLab levels, and the guide names both', () => {
    const g = PERMISSIONS.roles.merger.gitlab
    const steps = roleGuide('gitlab', 'merger', 'gitlab.example.com').steps.join('\n')
    expect(steps).toContain(`GitLab Free / Community Edition: role ${g.level_name}`)
    expect(steps).toContain(`GitLab Premium / Ultimate: role ${g.premium_level_name} instead`)
  })

  it('the fixes of the access check name the same levels and permissions', () => {
    const P = PERMISSIONS.roles
    // These sentences are written out in setupCopy.ts (the problem texts); they must say what the table says.
    expect(problemCopy('role_too_privileged').fix).toContain(
      `lower its project role to ${P.crew.gitlab.level_name} (crews, automation) or ${P.triager.gitlab.level_name} (triager)`)
    expect(P.automation.gitlab.level_name).toBe(P.crew.gitlab.level_name)
    expect(problemCopy('role_cannot_label').fix).toContain(`at least ${P.triager.gitlab.level_name} on GitLab`)
    expect(problemCopy('role_cannot_label').fix).toContain('an App: Issues read and write')
    expect(P.triager.github.issues).toBe('write')
    expect(problemCopy('merger_cannot_merge').fix).toContain(`make it ${P.merger.gitlab.level_name}`)
    expect(problemCopy('merger_cannot_merge').fix).toContain('an App: Contents read and write')
    expect(P.merger.github.contents).toBe('write')
    // The two codes of the table check have a sentence of their own.
    expect(problemCopy('app_extra_permissions').title).toBe('This GitHub App can write more than its role needs.')
    expect(problemCopy('app_missing_permissions').title).toBe('This GitHub App lacks a permission its role uses.')
  })

  it('automation writes issues and nothing else, and the guide says why', () => {
    const writes = Object.entries(PERMISSIONS.roles.automation.github).filter(([, v]) => v === 'write').map(([k]) => k)
    expect(writes).toEqual(['issues'])
    expect(PERMISSIONS.roles.automation.options).toHaveLength(0)
    expect(roleGuide('github', 'automation', 'github.com').steps.join('\n')).toContain('so that a chat outside a crew can comment on an issue')
  })
})

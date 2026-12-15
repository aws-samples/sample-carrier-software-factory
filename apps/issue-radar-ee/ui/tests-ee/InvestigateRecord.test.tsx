/**
 * Issue Radar EE (INV-012): the Investigate chat is told to store its findings
 * with the app's own command and the ticket of its issue, never with the core's
 * tool, and to say so when that did not work.
 */
import { newInvestigationTicket, recordFindingsInstruction } from '../apps/issue-radar-ee/ee/investigateRecord.prompt'
import { buildInvestigationPrompt } from '../apps/issue-radar-ee/lib/investigate.prompt'
import type { Issue, RepoRef } from '../apps/issue-radar-ee/api'

const REF = { owner: 'acme', repo: 'widget', provider: 'gitlab', host: 'gitlab.example.com' } as RepoRef
const ISSUE = {
  number: 12, title: 'The last page is empty', labels: [], state: 'open', author: 'ann',
  url: 'https://gitlab.example.com/acme/widget/-/issues/12',
} as unknown as Issue
const TICKET = 'ab'.repeat(16)

describe('the ticket', () => {
  it('is 32 hex characters and new each time', () => {
    const a = newInvestigationTicket()
    expect(a).toMatch(/^[0-9a-f]{32}$/)
    expect(newInvestigationTicket()).not.toBe(a)
  })
})

describe('the instruction', () => {
  const text = recordFindingsInstruction(REF, 12, TICKET)

  it('names the command, the item and the ticket', () => {
    expect(text).toContain("ee-crew investigation <<'EE_FINDINGS'")
    expect(text).toContain(
      `{"owner":"acme","repo":"widget","provider":"gitlab","host":"gitlab.example.com","kind":"issue","number":12,"ticket":"${TICKET}","status":"resolved"`,
    )
  })

  it('promises a stored result only on OK and says what to say otherwise', () => {
    expect(text).toContain('stored ONLY when the command\'s output starts with `OK`')
    expect(text).toContain('the findings were NOT stored')
    expect(text).toContain('"The findings were not stored"')
    expect(text).toContain('it is not known whether the findings were stored')
    expect(text).toContain('Never say they were stored otherwise')
  })
})

describe('the Investigate prompt', () => {
  const prompt = buildInvestigationPrompt(REF, 'acme', 'widget', ISSUE, '', TICKET)

  it('carries the instruction and no longer names the core tool', () => {
    expect(prompt).toContain(recordFindingsInstruction(REF, 12, TICKET))
    expect(prompt).not.toContain('issue_radar_record_investigation')
  })
})

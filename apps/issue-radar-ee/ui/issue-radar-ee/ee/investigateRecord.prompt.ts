// EE (INV-012): how an Investigate chat stores its findings in this app.
//
// The chat is an ordinary agent session and holds no dashboard credential, so it
// cannot PUT /investigation. Upstream's prompt named the core's
// `issue_radar_record_investigation` tool; on a stock Kiro Crew release that tool
// belongs to the built-in radar and never reaches this app. The chat runs the
// app's own command instead, `ee-crew investigation`, with a ticket that ties
// the write to the one item this chat was opened for
// (backend/ee_investigate.py). The page sends the same ticket with its own
// request that links the session.
//
// Model-facing text (`*.prompt.ts`): it is functional payload, not UI copy.
import { type RepoRef } from '../api'
import { recordIdentityJson } from '../lib/links'

/** A new ticket: 32 hex characters, random. */
export function newInvestigationTicket(): string {
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

/** The sentence(s) that tell the chat how to record its findings, and what to
 * say when that did not work: no stored result is promised. */
export function recordFindingsInstruction(repoRef: RepoRef, number: number, ticket: string): string {
  return `record it by running the app's own command in your shell, with the JSON on standard input, exactly in this form:

ee-crew investigation <<'EE_FINDINGS'
{${recordIdentityJson(repoRef)},"number":${number},"ticket":"${ticket}","status":"resolved","verdict":"…","root_cause":"…","suggested_labels":["…"],"next_action":"…","summary":"one plain-language sentence on what the issue is about, then one paragraph of detail"}
EE_FINDINGS

Keep "owner", "repo", "provider", "host", "kind", "number" and "ticket" exactly as given: the ticket is for this one issue. The findings are stored ONLY when the command's output starts with \`OK\`. If the command is not found, is refused or prints an error, the findings were NOT stored: say exactly that in your reply ("The findings were not stored") and give me the summary in chat. If it says the outcome is unknown, say that it is not known whether the findings were stored. Never say they were stored otherwise. Do not try another tool, curl or a raw HTTP request instead — an agent session holds no dashboard credential, so those are refused or write somewhere else.`
}

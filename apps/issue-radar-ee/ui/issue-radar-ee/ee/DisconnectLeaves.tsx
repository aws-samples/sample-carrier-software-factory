/**
 * EE (#335, the stand check of v0.2.5): what upstream's Disconnect leaves on this gateway.
 * It removes the repository from Issue Radar's list and its cache only; the repository's EE
 * binding, its crews, its steps and the role accounts made for it stay, and only
 * `ee-config remove` takes them away, while the factory on this gateway is stopped (#202).
 * One mount line in `views/settings/RepoSettings.tsx`, under upstream's sentence.
 */
export const DISCONNECT_LEAVES = {
  title: 'What stays on this gateway.',
  body: 'Disconnect does not remove the factory\u2019s setup for this repository: its crews, its steps and the accounts made for it stay. To remove those too, choose Pause on this gateway first, then run in a terminal:',
  command: 'bash <ee>/app/issue-radar-ee/bin/ee-config remove <binding> --home <home>',
  where: '<ee> is the Issue Radar EE folder of the bundle, <home> this gateway\u2019s home, and <binding> the repository\u2019s name in `ee-config export`. It prints what it removed, and names any account it could not delete on the code host.',
}

export default function DisconnectLeaves() {
  return (
    <div className="mb-3 text-[12px] text-muted" data-testid="ee-disconnect-leaves">
      <p><span className="font-medium text-text">{DISCONNECT_LEAVES.title}</span> {DISCONNECT_LEAVES.body}</p>
      <code className="my-1 block rounded bg-bg-elevated px-2 py-1 text-text">{DISCONNECT_LEAVES.command}</code>
      <p>{DISCONNECT_LEAVES.where}</p>
    </div>
  )
}

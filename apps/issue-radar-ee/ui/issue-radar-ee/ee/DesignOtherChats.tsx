/**
 * EE: the chats of a design that are not its own.
 *
 * A design has one chat. The gateway remembers the chats it replaced and the ones
 * whose link it refused (`design.other_chats`, a number), and publishes nothing
 * for the design while one of them is open. A chat on that list that the person
 * cannot find any more would stop the design for good, so the owner can clear the
 * list: `POST /design/session/clear`. It removes entries only; it links nothing
 * and publishes nothing.
 *
 * Shown only while the list has entries and the chat can still publish (not once
 * the hand-over began), and the sentence that says what clearing does stands
 * before the button, not after the press.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Loader2 } from 'lucide-react'

import type { RepoRef } from '../api'
import { designApi, designKey, type Design } from './designApi'
import { clearRefusal, DESIGN_OTHER_CHATS } from './issuesCopy'

const BUTTON = 'whitespace-nowrap inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-border bg-transparent text-text hover:bg-bg-hover text-[13px] cursor-pointer font-body transition-all aria-disabled:opacity-60 aria-disabled:cursor-default'

export default function DesignOtherChats({ repoRef, number, design }: { repoRef: RepoRef; number: number; design: Design }) {
  const client = useQueryClient()
  const clear = useMutation({
    mutationFn: () => designApi.clearOtherChats(repoRef, number),
    onSuccess: async (answer) => {
      // A reading that left before the answer must not put the list back.
      await client.cancelQueries({ queryKey: designKey(repoRef, number) })
      client.setQueryData(designKey(repoRef, number), { design: answer.design })
    },
    // What was refused may have changed what stands: read it again.
    onError: () => { void client.invalidateQueries({ queryKey: designKey(repoRef, number) }) },
  })
  const count = typeof design.other_chats === 'number' ? design.other_chats : 0
  if (count <= 0) return null
  return (
    <div className="mt-3 pt-3 border-t border-border text-[13px]" data-testid="ee-design-other-chats">
      <div className="text-text">{DESIGN_OTHER_CHATS.body(count)}</div>
      <div className="mt-1 text-text" data-testid="ee-design-other-chats-warning">{DESIGN_OTHER_CHATS.warning}</div>
      <div className="mt-2">
        <button
          type="button" className={BUTTON} aria-disabled={clear.isPending || undefined} aria-busy={clear.isPending || undefined}
          onClick={() => { if (!clear.isPending) clear.mutate() }} data-testid="ee-design-other-chats-clear"
        >
          {clear.isPending ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : null}
          {clear.isPending ? DESIGN_OTHER_CHATS.clearing : DESIGN_OTHER_CHATS.clear}
        </button>
      </div>
      {clear.error ? <div role="alert" className="mt-2 text-danger" data-testid="ee-design-other-chats-error">{clearRefusal(clear.error)}</div> : null}
    </div>
  )
}

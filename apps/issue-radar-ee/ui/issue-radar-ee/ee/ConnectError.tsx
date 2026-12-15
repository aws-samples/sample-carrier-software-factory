/**
 * EE: one refused connect, as the connect dialog shows it: what is wrong, the one
 * thing to do, at most one button, and the code host's own words behind "Details".
 * `role="alert"` so a screen reader says it when it appears.
 */
import { AlertTriangle } from 'lucide-react'

import { connectErrorCopy, type ConnectErrorAction, type ConnectErrorContext } from './setupCopy'

export const ROW_BUTTON = 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[13px] cursor-pointer font-body transition-all border-border bg-transparent text-text hover:bg-bg-hover disabled:opacity-30 disabled:cursor-default'

export default function ConnectError({ code, message, context, onAction, busy }: {
  code: string
  /** The raw reason from the gateway. Never a secret: the routes do not echo one. */
  message?: string
  context: ConnectErrorContext
  onAction?: (kind: ConnectErrorAction) => void
  busy?: boolean
}) {
  const copy = connectErrorCopy(code, context)
  const raw = message && code ? `${message} (${code})` : message || code
  return (
    <div role="alert" data-testid="ee-connect-error" className="flex items-start gap-2 rounded-md border border-danger bg-danger-subtle px-3 py-2.5 text-[13px] flex-shrink-0">
      <AlertTriangle size={14} className="mt-[2px] shrink-0 text-danger" aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <div className="font-medium text-text-strong break-words">{copy.title}</div>
        {copy.fix ? <div className="mt-0.5 text-text">{copy.fix}</div> : null}
        {raw && code !== 'already_connected' ? (
          <details className="mt-1 text-[12px] text-muted">
            <summary className="cursor-pointer select-none underline">Details</summary>
            <div className="break-words font-mono">{raw}</div>
          </details>
        ) : null}
      </div>
      {copy.action && onAction ? (
        <div className="flex-shrink-0 max-w-[200px]">
          <button type="button" className={`${ROW_BUTTON} max-w-full`} disabled={busy} title={copy.action.label} onClick={() => onAction(copy.action!.kind)}>
            <span className="truncate">{copy.action.label}</span>
          </button>
        </div>
      ) : null}
    </div>
  )
}

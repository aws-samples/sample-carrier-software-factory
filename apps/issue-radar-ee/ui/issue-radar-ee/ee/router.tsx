/**
 * Issue Radar EE: stand-in for `react-router-dom`.
 *
 * A third-party app bundle carries its own copy of every module it imports, so a
 * bundled react-router would look for a <Router> context that only the HOST's copy
 * provides and throw. The host hands apps navigation through `@kirocrew/app-sdk`
 * instead; these two names are the only router API Issue Radar uses.
 */
import { useNavigate as useHostNavigate } from '@kirocrew/app-sdk'
import { forwardRef, useCallback, type AnchorHTMLAttributes, type MouseEvent } from 'react'

import { takePendingSlot } from './chatSlice'

/** `navigate('/chat')` right after a `switchSlot` opens THAT session: the host
 * picks the active chat from `?sid=`, so the pending slot is folded into the URL. */
export function useNavigate(): (to: string) => void {
  const nav = useHostNavigate()
  return useCallback(
    (to: string) => {
      const sid = to === '/chat' ? takePendingSlot() : null
      nav(sid ? `/chat?sid=${encodeURIComponent(sid)}` : to)
    },
    [nav],
  )
}

type LinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'href'> & { to: string }

export const Link = forwardRef<HTMLAnchorElement, LinkProps>(function Link({ to, onClick, ...rest }, ref) {
  const navigate = useNavigate()
  const handle = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e)
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    navigate(to)
  }
  return <a ref={ref} href={to} onClick={handle} {...rest} />
})

/**
 * EE: the door to the setup page. The page is mounted by `EeShell`, above the
 * workspace; its one entry is the row "Setup" in Settings, deep inside the
 * workspace. The row calls `openSetup()`, the shell listens.
 */
import { useEffect } from 'react'

/** The row's word in the Settings rail. */
export const SETUP_NAV = 'Setup'

const EVENT = 'issue-radar-ee:open-setup'

export const openSetup = () => { window.dispatchEvent(new Event(EVENT)) }

/** Calls *open* each time the row is pressed. */
export function useOpenSetup(open: () => void) {
  useEffect(() => {
    window.addEventListener(EVENT, open)
    return () => window.removeEventListener(EVENT, open)
  }, [open])
}

/**
 * EE (#688): the version the rail shows is the installed app's, read from its `app.json` by
 * `GET /setup/app`: the number Setup's step 1 shows, not a constant of the UI's source. An
 * answer that does not come (another caller than the owner, an older gateway) shows no number.
 *
 * One read per page load, shared by every rail that asks; no query client is needed, so the
 * rail renders where none is mounted.
 */
import { useEffect, useState } from 'react'

import { eeSetupApi } from '../api'

let read: Promise<string> | null = null

function appVersion(): Promise<string> {
  read ??= eeSetupApi.appVersion().then((r) => (typeof r?.version === 'string' ? r.version : ''), () => '')
  return read
}

/** Forget the read (tests). */
export function resetAppVersion(): void {
  read = null
}

export function useAppVersion(): string {
  const [version, setVersion] = useState('')
  useEffect(() => {
    let live = true
    void appVersion().then((v) => { if (live) setVersion(v) })
    return () => { live = false }
  }, [])
  return version
}

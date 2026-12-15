/**
 * Issue Radar EE: the fork's own English, laid UNDER the host's catalog.
 *
 * The bundle carries the catalog of the Kiro Crew release it is built in
 * (docs/modules/ui.md, "Build"). The fork's source is on another upstream commit
 * and reads a few keys that a release does not have, and a missing key is shown
 * as the key itself. `forkEnglish.json` holds English for every such key, plus
 * the keys the fork owns (`apps.issueRadarEe.*`).
 *
 * Only the leaves the host's English LACKS are registered, so a host key always
 * wins and nothing of the host is replaced. English is the fallback language, so
 * in another language a key the host lacks reads this English, never the raw key.
 *
 * `tools/check-ui-keys.mjs` fails the release build when the fork reads a key
 * that neither the host's catalog nor this file has.
 */
import { registerCatalogs } from '../../../i18n'
import { EN_TRANSLATION } from '../../../i18n/enCatalog'
import forkEnglish from './forkEnglish.json'

type Catalog = Record<string, unknown>
const isBranch = (v: unknown): v is Catalog => v !== null && typeof v === 'object' && !Array.isArray(v)

/** The part of *own* that *host* has nothing for, or undefined when there is none.
 * Where the two disagree on a shape (text against a group), the host's stays. */
export function missingFromHost(host: Catalog, own: Catalog): Catalog | undefined {
  const out: Catalog = {}
  for (const [key, value] of Object.entries(own)) {
    if (!(key in host)) out[key] = value
    else if (isBranch(value) && isBranch(host[key])) {
      const below = missingFromHost(host[key] as Catalog, value)
      if (below) out[key] = below
    }
  }
  return Object.keys(out).length ? out : undefined
}

/** Register the fork's English for the keys the host's English lacks. Safe before
 * and after the host's `initI18n()`, and safe to call again. */
export function layForkEnglishUnderHost(): void {
  const missing = missingFromHost(EN_TRANSLATION, forkEnglish as Catalog)
  if (missing) registerCatalogs({ en: { translation: missing } })
}

/**
 * Issue Radar EE: the ESM bundle entry the host mounts (`ui.entry`).
 *
 * The host renders this module's default export inside its own <QueryClientProvider>
 * (react-query is shared through the import map) and the app-sdk provider. i18n is
 * a bundled copy of the host's catalog module: initialised here with the language
 * the host stored (the same `readStoredLanguage` the host reads), English catalog
 * as the fallback, so labels match the dashboard.
 */
import { initI18n } from '../../../i18n'

import EeShell from './EeShell'
import { layForkEnglishUnderHost } from './forkEnglish'

// Before the catalog is read: English for the keys this release's catalog lacks.
layForkEnglishUnderHost()
initI18n()

export default EeShell

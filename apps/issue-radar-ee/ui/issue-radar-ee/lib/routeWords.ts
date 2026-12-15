// EE (#347, routes design section 7): the words of a step's state, one place for the Graph view and
// the dependency section. Each key is written out, so `tools/check-ui-keys.mjs` reads every one;
// the texts are in `ee/forkEnglish.json`, which every language reads where it has none of its own.
import type { RouteState } from '../api'
import { i18nT } from '../../../i18n/t'

/** "waits", "free", "taken", "merge request open", "needs you", "dropped", "done". */
export function routeStateWord(state: RouteState | undefined, changeRequest: string): string {
  switch (state) {
    case 'waits': return i18nT('apps.issueRadarEe.routes.state_waits')
    case 'free': return i18nT('apps.issueRadarEe.routes.state_free')
    case 'taken': return i18nT('apps.issueRadarEe.routes.state_taken')
    case 'pr_open': return i18nT('apps.issueRadarEe.routes.state_pr_open', { changeRequest })
    case 'needs_you': return i18nT('apps.issueRadarEe.routes.state_needs_you')
    case 'dropped': return i18nT('apps.issueRadarEe.routes.state_dropped')
    case 'done': return i18nT('apps.issueRadarEe.routes.state_done')
    default: return i18nT('apps.issueRadarEe.routes.state_unknown')
  }
}

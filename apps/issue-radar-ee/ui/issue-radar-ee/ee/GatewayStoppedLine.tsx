/**
 * EE (#166): while the factory is stopped on this gateway, one line that says so,
 * by whom and since when, how many crew turns and steps are still finishing, and a
 * Resume button. Nothing while it runs, or on a backend without Stop.
 *
 * #393: while it drains, the same line says so, by whom and since when, and how many
 * issues its crews still hold, with Resume, Stop and Hard stop.
 */
import { QueryClientContext } from '@tanstack/react-query'
import { AlertTriangle, Hourglass } from 'lucide-react'
import { useContext } from 'react'

import { fmtDateTime } from '../../../i18n/format'
import { i18nT } from '../../../i18n/t'
import GatewayStopButtons, { useGateway } from './GatewayStopButtons'

/** Mounted in upstream screens, which their own tests may render with no query client:
 * there it shows nothing rather than fail. */
export default function GatewayStoppedLine({ onChanged }: { onChanged?: () => void }) {
  return useContext(QueryClientContext) ? <StoppedLine onChanged={onChanged} /> : null
}

/** #337: the record's `<who> via dashboard` or `<who> via ee-config` as a person reads it:
 * where the Stop was made, not the tool's name. */
export function stoppedBy(raw: string): string {
  // #790: the Stop a drain makes when the crews hold nothing is recorded as
  // `the drain asked by <who> via <where>` (ee_gateway.py): the drain's words go before
  // the person, who is read as any other record, so they never stand where a name belongs.
  const drain = /^the drain asked by (.*)$/.exec(raw)
  if (drain) return i18nT('apps.issueRadarEe.gateway.by_drain', { who: stoppedBy(drain[1]) })
  const m = /^(.*) via (dashboard|ee-config)$/.exec(raw)
  if (!m) return raw
  return m[2] === 'dashboard'
    ? i18nT('apps.issueRadarEe.gateway.by_dashboard', { who: m[1] })
    : i18nT('apps.issueRadarEe.gateway.by_terminal', { who: m[1] })
}

function StoppedLine({ onChanged }: { onChanged?: () => void }) {
  const gw = useGateway()
  const d = gw.data
  if (d?.draining && !d.stopped) return <DrainingLine onChanged={onChanged} by={d.draining_by} at={d.draining_at} held={d.held} />
  if (!d?.stopped) return null
  const said = d.stopped_by && d.stopped_at
    ? i18nT('apps.issueRadarEe.gateway.stopped_line', { who: stoppedBy(d.stopped_by), time: fmtDateTime(d.stopped_at) })
    : i18nT('apps.issueRadarEe.gateway.stopped_line_unknown')
  const left = d.finishing ? ` ${i18nT('apps.issueRadarEe.gateway.finishing', { count: d.finishing })}` : ''
  return (
    <div role="status" data-testid="ee-gateway-stopped"
      className="flex flex-wrap items-center gap-2 rounded-lg border border-warn bg-warn-subtle px-3 py-2 text-[13px] text-text">
      <AlertTriangle size={14} className="text-warn" />
      <span className="min-w-0 flex-1">{said}{left}</span>
      <GatewayStopButtons onChanged={onChanged} />
    </div>
  )
}

function DrainingLine({ onChanged, by, at, held }: {
  onChanged?: () => void; by?: string | null; at?: string | null; held?: number | null
}) {
  const said = i18nT('apps.issueRadarEe.gateway.draining_line', {
    who: by ? stoppedBy(by) : '?', time: at ? fmtDateTime(at) : '?',
  })
  const left = typeof held === 'number' ? ` ${i18nT('apps.issueRadarEe.gateway.held', { count: held })}` : ''
  return (
    <div role="status" data-testid="ee-gateway-draining"
      className="flex flex-wrap items-center gap-2 rounded-lg border border-warn bg-warn-subtle px-3 py-2 text-[13px] text-text">
      <Hourglass size={14} className="text-warn" />
      <span className="min-w-0 flex-1">{said}{left}</span>
      <GatewayStopButtons onChanged={onChanged} />
    </div>
  )
}

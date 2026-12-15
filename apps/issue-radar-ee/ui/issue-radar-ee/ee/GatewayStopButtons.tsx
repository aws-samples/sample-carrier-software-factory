/**
 * EE (#166, docs/designs/gateway-stop.md): Stop, Hard stop and Resume for the
 * factory on this gateway (`PUT /gateway`). "Stop" and "Hard stop" while it runs,
 * "Resume" while it is stopped. Hard stop asks once, and is hidden on a core that
 * cannot end a running turn (`hard_stop: false`).
 *
 * #393 (docs/designs/gateway-drain.md): "Drain" beside them while it runs (asks once);
 * while it drains, "Resume", "Stop" and "Hard stop".
 *
 * `useGateway` is the one read of `GET /gateway` the setup page's "This gateway"
 * block shares (`[...KEY, 'gateway']`): every 5 s while something is still
 * finishing, otherwise every 30 s.
 */
import { QueryClientContext, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useContext } from 'react'
import { Hourglass, Octagon, Play, Square } from 'lucide-react'

import { Btn } from '../../../components/ui'
import { useConfirm } from '../../../components/ConfirmDialog'
import { i18nT } from '../../../i18n/t'
import { eeSetupApi, SetupApiError } from '../api'
import { problemCopy } from './setupCopy'
import type { GatewayBody, GatewaySwitches } from './setupTypes'

export const GATEWAY_KEY = ['issue-radar-ee', 'setup', 'gateway'] as const

export function useGateway() {
  return useQuery({
    queryKey: GATEWAY_KEY,
    queryFn: eeSetupApi.gateway,
    refetchInterval: (q) => ((q.state.data as GatewaySwitches | undefined)?.finishing ? 5_000 : 30_000),
    retry: false,
  })
}

export function useGatewayAction(onSettled?: () => void) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: GatewayBody) => eeSetupApi.setGateway(body),
    onSuccess: (r) => { qc.setQueryData<GatewaySwitches>(GATEWAY_KEY, r) },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: GATEWAY_KEY })
      onSettled?.()
    },
  })
}

type Props = { onChanged?: () => void; runningOnly?: boolean }

/** *runningOnly*: nothing while stopped or draining, where the line next to it carries Resume.
 * Nothing without a query client (an upstream screen's own test). */
export default function GatewayStopButtons(props: Props) {
  return useContext(QueryClientContext) ? <Buttons {...props} /> : null
}

/** A refused or failed action, as a sentence. */
function ActionError({ error }: { error: unknown }) {
  if (!error) return null
  const text = error instanceof SetupApiError
    ? `${problemCopy(error.code).title}${error.message && error.message !== error.code ? ` (${error.message})` : ''}`
    : error instanceof Error ? error.message : String(error)
  return <span className="text-[12px] text-warn" data-testid="ee-gateway-action-error">{text}</span>
}

function Buttons({ onChanged, runningOnly = false }: Props) {
  const gw = useGateway()
  const act = useGatewayAction(onChanged)
  const { confirm, confirmDialog } = useConfirm()
  if (!gw.data || gw.data.stopped === undefined || (runningOnly && (gw.data.stopped || gw.data.draining))) return null
  const busy = act.isPending
  if (gw.data.stopped) {
    return (
      <span className="inline-flex items-center gap-2" data-testid="ee-gateway-stop-buttons">
        <Btn onClick={() => { act.mutate({ stopped: false }) }} disabled={busy}
          title={i18nT('apps.issueRadarEe.gateway.resume_title')} data-testid="ee-gateway-resume">
          <Play className="lucide-inline" />{i18nT('apps.issueRadarEe.gateway.resume')}
        </Btn>
        <ActionError error={act.error} />
        {confirmDialog}
      </span>
    )
  }
  const askHard = async () => {
    const ok = await confirm({
      title: i18nT('apps.issueRadarEe.gateway.hard_ask_title'),
      body: i18nT('apps.issueRadarEe.gateway.hard_ask'),
      confirmLabel: i18nT('apps.issueRadarEe.gateway.hard_stop'),
    })
    if (ok) act.mutate({ stopped: true, hard: true })
  }
  const askDrain = async () => {
    const ok = await confirm({
      title: i18nT('apps.issueRadarEe.gateway.drain_ask_title'),
      body: i18nT('apps.issueRadarEe.gateway.drain_ask'),
      confirmLabel: i18nT('apps.issueRadarEe.gateway.drain'),
    })
    if (ok) act.mutate({ draining: true })
  }
  const draining = gw.data.draining === true
  return (
    <span className="inline-flex items-center gap-2" data-testid="ee-gateway-stop-buttons">
      {draining ? (
        <Btn onClick={() => { act.mutate({ stopped: false }) }} disabled={busy}
          title={i18nT('apps.issueRadarEe.gateway.resume_title')} data-testid="ee-gateway-resume">
          <Play className="lucide-inline" />{i18nT('apps.issueRadarEe.gateway.resume')}
        </Btn>
      ) : gw.data.draining === false ? (
        <Btn onClick={() => { void askDrain() }} disabled={busy}
          title={i18nT('apps.issueRadarEe.gateway.drain_title')} data-testid="ee-gateway-drain">
          <Hourglass className="lucide-inline" />{i18nT('apps.issueRadarEe.gateway.drain')}
        </Btn>
      ) : null}
      <Btn onClick={() => { act.mutate({ stopped: true }) }} disabled={busy}
        title={i18nT('apps.issueRadarEe.gateway.stop_title')} data-testid="ee-gateway-stop">
        <Square className="lucide-inline" />{i18nT('apps.issueRadarEe.gateway.stop')}
      </Btn>
      {gw.data.hard_stop ? (
        <Btn onClick={() => { void askHard() }} disabled={busy}
          title={i18nT('apps.issueRadarEe.gateway.hard_stop_title')} data-testid="ee-gateway-hard-stop">
          <Octagon className="lucide-inline" />{i18nT('apps.issueRadarEe.gateway.hard_stop')}
        </Btn>
      ) : null}
      <ActionError error={act.error} />
      {confirmDialog}
    </span>
  )
}

/**
 * EE: the factory's merger taking over a repository's merging (#708). Two places show it:
 *
 * - "Merges here" turned on (the merger's row of Merging and triage, the set-up block's
 *   "Turn on") where the factory is in the repository: the gateway switches nothing and
 *   answers `needs_yes`, and this opens with its plan read at once (`autoStart`). After the
 *   change it turns merging on (`afterApply`), so the factory's merger is the step before
 *   anything merges.
 * - "Switch to the factory's merger" on the factory line, when the factory arrived in a
 *   repository this gateway merges by the built-in rule: until the yes nothing is merged.
 *
 * One press reads the plan (`POST /bindings/{id}/factory-merger`, nothing is
 * written) and shows what would change: the merger step, the triager crew, the
 * labels crews may write, and the plan as `ee-config plan` prints it. "Change
 * it" sends the plan's digest back: the gateway makes the change only when the
 * plan is still the one shown, by the code `ee-config apply` runs. Owner only
 * (the gateway refuses anyone else); no account and no other repository is named.
 */
import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'

import { Btn } from '../../../components/ui'
import { i18nT } from '../../../i18n/t'
import { repoSetupApi, type FactoryMergerPlan } from './repoSetupApi'
import { blocks, toRows } from './scope'
import { scopeLine } from './scopeText'
import { usePlacePart } from './placeStore'
import { SetupErrorBox } from './SetupPage'

/** Who approves and what merges with no approval once the change is made: factory.yml's, with the names and tiers it holds. */
function decides(plan: FactoryMergerPlan): string[] {
  const d = plan.summary.decides
  return [
    i18nT('apps.issueRadarEe.factoryMerger.decides'),
    d.humans.length ? i18nT('apps.issueRadarEe.factoryMerger.decides_humans', { people: d.humans.join(', ') }) : i18nT('apps.issueRadarEe.factoryMerger.decides_nobody'),
    d.automerge.length ? i18nT('apps.issueRadarEe.factoryMerger.decides_automerge', { tiers: d.automerge.join(', ') }) : i18nT('apps.issueRadarEe.factoryMerger.decides_no_automerge'),
    i18nT('apps.issueRadarEe.factoryMerger.decides_feature', { branches: d.feature_branches }),
    d.triager.length ? i18nT('apps.issueRadarEe.factoryMerger.decides_triager', { accounts: d.triager.join(', ') }) : i18nT('apps.issueRadarEe.factoryMerger.decides_no_triager'),
    d.page_humans.length ? i18nT('apps.issueRadarEe.factoryMerger.decides_page', { people: d.page_humans.join(', ') }) : i18nT('apps.issueRadarEe.factoryMerger.decides_page_nobody'),
    ...(plan.summary.notes.includes('own_accounts_unchecked') ? [i18nT('apps.issueRadarEe.factoryMerger.own_accounts_unchecked')] : []),
  ]
}

/** What the plan changes, one sentence each, from the gateway's summary. */
function sentences(plan: FactoryMergerPlan): string[] {
  const s = plan.summary
  const out = [s.merger.was === 'builtin' ? i18nT('apps.issueRadarEe.factoryMerger.merger_builtin')
    : s.merger.was === 'other' ? i18nT('apps.issueRadarEe.factoryMerger.merger_other')
      : i18nT('apps.issueRadarEe.factoryMerger.merger_none')]
  out.push(...decides(plan))
  // The merger's GitHub App lacks rights the factory's merger uses: said first among the rest, with where to grant them.
  if (s.merger_rights) out.push(i18nT('apps.issueRadarEe.factoryMerger.merger_rights', { login: s.merger_rights.login, rights: s.merger_rights.missing }))
  if (s.triager) {
    // #147 (scope.ts): "no tier label" is the block of "without" rows, and since #88 a
    // block of one label, "|| factory::for_triage", is the request for a new triage.
    const bs = blocks(toRows(s.triager.scope))
    const tiers = bs.find((b) => b.every(([c]) => c.startsWith('!'))) ?? []
    out.push(i18nT('apps.issueRadarEe.factoryMerger.triager_new', {
      name: s.triager.name, file: s.triager.prompt_file, labels: tiers.map(([c]) => c.slice(1)).join(', '),
    }))
    const retriage = bs.find((b) => b.length === 1 && !b[0][0].startsWith('!'))?.[0][0] ?? null
    if (retriage) out.push(i18nT('apps.issueRadarEe.factoryMerger.triager_retriage', { label: retriage }))
  }
  if (s.notes.includes('triage_off_repo')) out.push(i18nT('apps.issueRadarEe.factoryMerger.triage_off_repo'))
  const narrowed = s.triager_scopes ?? (s.triager_scope ? [s.triager_scope] : [])
  if (s.notes.includes('triager_scope_narrowed') && narrowed.length) {
    for (const n of narrowed) {
      out.push(i18nT('apps.issueRadarEe.factoryMerger.triager_scope_narrowed', {
        name: n.name, was: scopeLine(n.was) || i18nT('apps.issueRadar.views.crews.sub_any_issue'),
        now: scopeLine(n.now),
      }))
    }
  } else if (s.notes.includes('triager_exists')) out.push(i18nT('apps.issueRadarEe.factoryMerger.triager_exists'))
  if (s.notes.includes('no_triager_account')) out.push(i18nT('apps.issueRadarEe.factoryMerger.no_triager_account'))
  if (s.notes.includes('triage_name_taken')) out.push(i18nT('apps.issueRadarEe.factoryMerger.triage_name_taken'))
  if (s.notes.includes('no_triage_prompt')) out.push(i18nT('apps.issueRadarEe.factoryMerger.no_triage_prompt'))
  if (s.notes.includes('no_tier_labels')) out.push(i18nT('apps.issueRadarEe.factoryMerger.no_tier_labels'))
  else out.push(s.labels.length ? i18nT('apps.issueRadarEe.factoryMerger.labels', { labels: s.labels.join(', ') }) : i18nT('apps.issueRadarEe.factoryMerger.labels_none'))
  if (s.notes.includes('accounts_not_compared')) out.push(i18nT('apps.issueRadarEe.factoryMerger.accounts_not_compared'))
  return out
}

/** *onHold*: true while a plan or a result is on screen, so the block keeps this open while the line changes under it.
 * #708: *autoStart* reads the plan at once; *afterApply* runs once the change went through (merging turned on),
 * before *onDone*; *onClose* is called when the person closes it without a change. */
export default function FactoryMerger({ binding, onDone, onHold, autoStart, afterApply, onClose }: {
  binding: string; onDone: () => unknown; onHold: (open: boolean) => void
  autoStart?: boolean; afterApply?: () => Promise<unknown>; onClose?: () => void
}) {
  const plan = useMutation({ mutationFn: () => repoSetupApi.factoryMerger(binding) })
  // A change that went through is read again at once; one that did not (or did in part) stays on
  // screen with its plan until it is closed, and the block is read again then.
  const apply = useMutation({
    mutationFn: async (digest: string) => {
      const out = await repoSetupApi.factoryMerger(binding, digest)
      // #708: merging is turned on only after the factory's merger is the step.
      if (out.applied && afterApply) await afterApply()
      return out
    },
  })
  const change = (digest: string) => {
    apply.mutateAsync(digest).then((out) => {
      if (!out.applied) return
      plan.reset()
      apply.reset()
      void onDone()
    }, () => undefined)  // the error is shown from apply.error
  }
  const shown = apply.data ?? plan.data
  const held = !!shown || !!apply.error
  useEffect(() => { onHold(held) }, [held, onHold])
  // A plan that changed meanwhile is read again by the same button.
  const start = () => { apply.reset(); plan.mutate() }
  // #708: opened by "Merges here": the plan is what the person is asked, so it is read at once.
  useEffect(() => {
    if (autoStart) start()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when it opens.
  }, [])
  // #142: an open preview is in the address (`#/settings/repo/merger`). Opened by that address
  // it reads the plan again, so it never shows an old one; Back from it closes it.
  const [inAddress, setInAddress] = usePlacePart('merger')
  const prevHeld = useRef(held)
  useEffect(() => { if (prevHeld.current !== held) { prevHeld.current = held; setInAddress(held) } }, [held, setInAddress])
  // Gone from the page (another page, another repository): no preview is open any more.
  useEffect(() => () => setInAddress(false), [setInAddress])
  useEffect(() => {
    if (inAddress && !shown && !plan.isPending && !plan.isError) start()
    if (!inAddress && prevHeld.current && shown && !apply.isPending) {
      // As Close does: a result on screen (a change made, or not in full) reads the block again.
      const wrote = !!apply.data || !!apply.error
      plan.reset(); apply.reset()
      if (wrote) void onDone()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only a change of the address opens or closes it.
  }, [inAddress])
  if (!shown) {
    return (
      <>
        {autoStart ? <div className="text-[13px] text-text">{i18nT('apps.issueRadarEe.factoryMerger.asked')}</div> : null}
        <div className="flex items-center gap-2"><Btn primary onClick={start} disabled={plan.isPending} data-testid="ee-factory-merger">{plan.isPending ? i18nT('apps.issueRadarEe.factoryMerger.reading') : i18nT('apps.issueRadarEe.factoryMerger.button')}</Btn>
          {autoStart && onClose ? <Btn onClick={onClose} disabled={plan.isPending} data-testid="ee-factory-merger-cancel">{i18nT('apps.issueRadarEe.factoryMerger.cancel')}</Btn> : null}</div>
        <SetupErrorBox error={plan.error} />
      </>
    )
  }
  const failed = !!apply.data && !apply.data.applied
  return (
    <div className="flex flex-col gap-2" data-testid="ee-factory-merger-plan">
      <div className="text-[13px] text-text-strong">{failed ? i18nT('apps.issueRadarEe.factoryMerger.failed') : i18nT('apps.issueRadarEe.factoryMerger.preview_title')}</div>
      {failed || !shown.summary.decides.own_accounts.length ? null : (
        <div className="text-[13px] font-medium text-danger-text" role="alert" data-testid="ee-factory-merger-own">
          {i18nT('apps.issueRadarEe.factoryMerger.decides_own', { people: shown.summary.decides.own_accounts.join(', ') })}
        </div>
      )}
      {failed ? null : <ul className="list-disc pl-5 text-[13px] text-text flex flex-col gap-1">{sentences(shown).map((t) => <li key={t}>{t}</li>)}</ul>}
      <details className="text-[12px] text-muted" open={failed}>
        <summary className="cursor-pointer select-none underline">{i18nT('apps.issueRadarEe.factoryMerger.plan_caption')}</summary>
        <pre className="mt-1 overflow-x-auto whitespace-pre rounded-md border border-border bg-bg p-2 text-[12px] text-text" data-testid="ee-factory-merger-text">{shown.text}</pre>
      </details>
      <SetupErrorBox error={apply.error} />
      <div className="flex items-center gap-2">
        {apply.data || apply.error
          ? <Btn onClick={start} disabled={plan.isPending} data-testid="ee-factory-merger">{i18nT('apps.issueRadarEe.factoryMerger.again')}</Btn>
          : <Btn primary onClick={() => change(shown.digest)} disabled={apply.isPending} data-testid="ee-factory-merger-apply">{apply.isPending ? i18nT('apps.issueRadarEe.factoryMerger.applying') : i18nT('apps.issueRadarEe.factoryMerger.apply')}</Btn>}
        <Btn onClick={() => { const wrote = !!apply.data || !!apply.error; plan.reset(); apply.reset(); if (wrote) void onDone(); onClose?.() }} disabled={apply.isPending} data-testid="ee-factory-merger-cancel">{i18nT(apply.data || apply.error ? 'apps.issueRadarEe.factoryMerger.close' : 'apps.issueRadarEe.factoryMerger.cancel')}</Btn>
      </div>
    </div>
  )
}

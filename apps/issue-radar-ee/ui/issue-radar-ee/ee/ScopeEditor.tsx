/**
 * EE (#147, #381): the crew editor's scope, as a tree of groups.
 *
 * A row is "with" or "without" a label, the label picked from the repository's labels
 * or typed, a trailing `*` for "any label that starts so". A group joins its rows and
 * groups by AND or by OR: the pill between two of them reads the group's word. A click on
 * a pill changes that one place (#584): in a group of two it switches the word; in a longer
 * group what stands above the pill and what stands below it become groups of the old word,
 * joined by the other one, and groups no longer needed inside the clicked group go away
 * (`splitAt`), so a second click on the same separator gives back what was there. A group can hold groups to any depth ("+ group"),
 * and a row or a group is dragged onto a row (it goes before it) or onto a group's
 * box (it goes last in it). Under the tree: the scope in words, how many open issues
 * match now, the warning when no issue can match, and what a change does to the wakes.
 *
 * The rule itself is `scope.ts` (the backend's `crew_scope.py`); the store keeps the
 * tree as entered (`entries`). Mounted in `components/CrewEditor.tsx` with one line,
 * because that file is taken from upstream.
 */
import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { GripVertical, Plus, X } from 'lucide-react'
import { IconButton, Input } from '../../../components/ui'
import { issueRadarApi } from '../api'
import { useIssueRadar } from '../context'
import { repoScopeKey } from '../lib/links'
import {
  MAX_DEPTH, OR, allows, fromEditor, neverMatches, newGroup, newRow, toEditor, toRows, tooDeep, tree, treeWords,
  type EGroup, type ERow,
} from './scope'

export interface ScopeEditorProps {
  /** The stored scope (`crew.labels`). */
  value: string[]
  onChange: (next: string[]) => void
  /** Label names to offer: the repository's, then any the crew has that it does not list. */
  labels: string[]
}

type ENode = ERow | EGroup

const same = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((x, i) => x === b[i])

/** The tree with *fn* applied to the node *id*; `null` from *fn* removes it. */
function mapNode(g: EGroup, id: number, fn: (n: ENode) => ENode | null): EGroup {
  const kids: ENode[] = []
  for (const k of g.kids) {
    if (k.id === id) {
      const next = fn(k)
      if (next) kids.push(next)
    } else kids.push(k.kind === 'group' ? mapNode(k, id, fn) : k)
  }
  return { ...g, kids }
}

function find(g: EGroup, id: number): ENode | null {
  if (g.id === id) return g
  for (const k of g.kids) {
    if (k.id === id) return k
    if (k.kind === 'group') {
      const hit = find(k, id)
      if (hit) return hit
    }
  }
  return null
}

/** *node* put into the group *into*, before the kid *before* (last when null). */
function insert(g: EGroup, into: number, before: number | null, node: ENode): EGroup {
  if (g.id === into) {
    const at = before === null ? -1 : g.kids.findIndex((k) => k.id === before)
    const kids = [...g.kids]
    kids.splice(at < 0 ? kids.length : at, 0, node)
    return { ...g, kids }
  }
  return { ...g, kids: g.kids.map((k) => (k.kind === 'group' ? insert(k, into, before, node) : k)) }
}

/** The group that holds *id*. */
function parentOf(g: EGroup, id: number): EGroup | null {
  for (const k of g.kids) {
    if (k.id === id) return g
    if (k.kind === 'group') {
      const hit = parentOf(k, id)
      if (hit) return hit
    }
  }
  return null
}

const other = (o: 'and' | 'or'): 'and' | 'or' => (o === 'and' ? 'or' : 'and')

/** A group a person just added with "+ group" and has not filled yet: left as it is. */
const unfinished = (g: EGroup) => g.kids.every((k) => k.kind === 'row' && !k.label.trim())

/** #584: groups no longer needed go away, around the place a click changed: in *g*, a kid
 * group of one item becomes that item and a kid group with *g*'s word is merged into it. A
 * group just added with "+ group" and not filled yet is left as it is. */
function tidyKids(g: EGroup): EGroup {
  const kids: ENode[] = []
  for (const k of g.kids) {
    let c: ENode = k
    while (c.kind === 'group' && c.kids.length === 1 && !unfinished(c)) c = c.kids[0]
    if (c.kind === 'group' && c.op === g.op && !unfinished(c)) kids.push(...c.kids)
    else kids.push(c)
  }
  return { ...g, kids }
}

/** #584: the click on the pill after kid *i* of group *gid*. Two items: the word switches.
 * More: what stands above the pill and what stands below it become groups of the old word
 * (a side of one item stays that item), joined by the other word. Then the groups no longer
 * needed inside the clicked group go away (and, at the top, a top group that holds one group
 * becomes it). The clicked group itself stays a group even when it now has its parent's word:
 * merging it would move the separator just clicked, and a second click there would not give
 * back what was there (review of !615). Nothing else in the tree changes. */
export function splitAt(root: EGroup, gid: number, i: number): EGroup {
  const at = (g: EGroup): EGroup => {
    if (g.kids.length <= 2) return tidyKids({ ...g, op: other(g.op) })
    const side = (kids: ENode[]): ENode => (kids.length === 1 ? kids[0] : newGroup(g.op, kids))
    return tidyKids({ ...g, op: other(g.op), kids: [side(g.kids.slice(0, i + 1)), side(g.kids.slice(i + 1))] })
  }
  if (root.id === gid) {
    let top = at(root)
    while (top.kids.length === 1 && top.kids[0].kind === 'group') top = { ...top.kids[0], id: root.id }
    return top
  }
  return mapNode(root, gid, (n) => at(n as EGroup))
}

/** How deep the editor's groups nest under the top group (the top group is level 0). */
function levels(g: EGroup): number {
  let most = 0
  for (const k of g.kids) if (k.kind === 'group') most = Math.max(most, 1 + levels(k))
  return most
}

/** A pill: the AND/OR of a group and the with/without of a row. */
function Pill({ on, onClick, children, label, testId, wide, disabled, describedBy }: {
  on?: boolean; onClick: () => void; children: React.ReactNode; label: string; testId?: string; wide?: boolean
  disabled?: boolean; describedBy?: string
}) {
  // A pill that cannot act stays focusable (aria-disabled), so a keyboard or touch user
  // reaches it and its reason, shown beside it (review of !615).
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      data-testid={testId}
      onClick={disabled ? undefined : onClick}
      aria-disabled={disabled || undefined}
      aria-describedby={describedBy}
      className={`inline-flex shrink-0 items-center ${wide ? 'w-[5.5rem] justify-center' : ''} rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide transition-colors focus-ring aria-disabled:cursor-not-allowed aria-disabled:opacity-50 ${
        on ? 'border-accent bg-accent-subtle text-accent' : `border-border bg-bg text-muted ${disabled ? '' : 'hover:border-border-strong hover:text-text'}`
      }`}
    >
      {children}
    </button>
  )
}

export default function ScopeEditor({ value, onChange, labels }: ScopeEditorProps) {
  const { t } = useTranslation()
  const { active } = useIssueRadar()
  const scopeKey = repoScopeKey(active)
  const listId = `scope-editor-labels-${scopeKey.replace(/[^a-z0-9]/gi, '-')}`

  // The tree lives here, not only in `value`: a row just added has no label yet and is
  // not in the stored form, and must not vanish while the person picks one.
  const [model, setModel] = useState<EGroup>(() => toEditor(value))
  useEffect(() => {
    setModel((m) => (same(fromEditor(m), value) ? m : toEditor(value)))
  }, [value])

  const update = (next: EGroup) => {
    // Never past MAX_DEPTH: the stored form brackets an OR's middle children, one level
    // more than the editor draws, so an edit near the cap can go over it.
    if (tooDeep(fromEditor(next))) return
    setModel(next)
    // #381: kept as entered; in the form before #147 when that says it as entered (#154).
    const stored = fromEditor(next)
    if (!same(stored, value)) onChange(stored)
  }

  const issuesQuery = useQuery({
    queryKey: ['issue-radar-ee', 'issues', scopeKey, 'open'],
    queryFn: () => issueRadarApi.issues(active, { state: 'open' }),
  })
  const matching = useMemo(() => {
    const issues = issuesQuery.data?.issues
    return Array.isArray(issues) ? issues.filter((i) => allows(value, i.labels ?? [])).length : null
  }, [issuesQuery.data, value])

  const drag = useRef<number | null>(null)
  // The offered names: each once, without the stored form's "!", "||" and brackets.
  const options = useMemo(
    () => [...new Set(labels.filter((l) => l !== OR && l !== '(' && l !== ')').map((l) => l.replace(/^!/, '').trim()).filter(Boolean))],
    [labels],
  )

  const setRow = (id: number, row: Partial<ERow>) => update(mapNode(model, id, (n) => ({ ...n, ...row }) as ERow))
  const remove = (id: number) => update(mapNode(model, id, () => null))
  /** #584: the tree a click on the pill after kid *i* of *g* gives, or null when it would
   * nest past the cap (the pill is disabled then). */
  const splitOf = (g: EGroup, i: number): EGroup | null => {
    const next = splitAt(model, g.id, i)
    return levels(next) > MAX_DEPTH || tooDeep(fromEditor(next)) ? null : next
  }
  const add = (g: EGroup, node: ENode) => update(insert(model, g.id, null, node))
  /** Moves the dragged node into the group *into*, before *before*; never into itself. */
  const drop = (into: number, before: number | null) => {
    const id = drag.current
    drag.current = null
    if (id === null || id === before) return
    const node = find(model, id)
    if (!node || (node.kind === 'group' && find(node, into))) return
    update(insert(mapNode(model, id, () => null), into, before, node))
  }

  const opWord = (o: 'and' | 'or') => t(o === 'and' ? 'apps.issueRadarEe.scopeEditor.and' : 'apps.issueRadarEe.scopeEditor.or')
  const dragProps = (id: number) => ({
    draggable: true,
    onDragStart: (e: React.DragEvent) => { e.stopPropagation(); drag.current = id },
  })

  const renderRow = (row: ERow, path: string) => (
    <div
      className="flex items-center gap-2 py-0.5"
      data-testid={`scope-row-${path}`}
      {...dragProps(row.id)}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); e.stopPropagation(); drop(parentOf(model, row.id)?.id ?? model.id, row.id) }}
    >
      <span className="cursor-grab text-muted" aria-hidden="true"><GripVertical size={14} /></span>
      <Pill wide on={row.not} label={t('apps.issueRadarEe.scopeEditor.switch_not')}
        onClick={() => setRow(row.id, { not: !row.not })} testId={`scope-not-${path}`}>
        {t(row.not ? 'apps.issueRadarEe.scopeEditor.without' : 'apps.issueRadarEe.scopeEditor.with')}
      </Pill>
      <Input
        aria-label={t('apps.issueRadarEe.scopeEditor.label_input')}
        data-testid={`scope-label-${path}`}
        list={listId}
        className="min-w-0 flex-1 py-1 font-mono text-[12px]"
        placeholder={t('apps.issueRadarEe.scopeEditor.label_placeholder')}
        value={row.label}
        onChange={(e) => setRow(row.id, { label: e.target.value })}
      />
      <IconButton aria-label={t('apps.issueRadarEe.scopeEditor.remove')} data-testid={`scope-remove-${path}`} onClick={() => remove(row.id)}>
        <X size={14} className="lucide-inline" />
      </IconButton>
    </div>
  )

  const renderGroup = (g: EGroup, path: string, level = 0): React.ReactNode => {
    const top = g.id === model.id
    const gp = top ? 'root' : path
    const at = (i: number) => (top ? `${i}` : `${path}.${i}`)
    return (
      <div
        role="group"
        aria-labelledby={top ? 'scope-editor-label' : undefined}
        aria-label={top ? undefined : t('apps.issueRadarEe.scopeEditor.group', { op: opWord(g.op) })}
        data-testid={`scope-group-${gp}`}
        data-op={g.op}
        className={top ? 'flex flex-col' : 'flex flex-col rounded-lg border border-border bg-bg-elevated px-2.5 py-1.5'}
        {...(top ? {} : dragProps(g.id))}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); e.stopPropagation(); drop(g.id, null) }}
      >
        {!top && (
          <div className="mb-0.5 flex items-center gap-2">
            <span className="cursor-grab text-muted" aria-hidden="true"><GripVertical size={14} /></span>
            <span className="flex-1 text-[11px] uppercase tracking-wide text-muted">
              {t(g.op === 'and' ? 'apps.issueRadarEe.scopeEditor.all_of' : 'apps.issueRadarEe.scopeEditor.any_of')}
            </span>
            <IconButton aria-label={t('apps.issueRadarEe.scopeEditor.remove_group')} data-testid={`scope-remove-${path}`}
              onClick={() => remove(g.id)}>
              <X size={14} className="lucide-inline" />
            </IconButton>
          </div>
        )}
        {g.kids.map((k, i) => {
          const next = i > 0 ? splitOf(g, i - 1) : null
          return (
          <Fragment key={k.id}>
            {i > 0 && (
              <div className="flex items-center gap-2 py-0.5 pl-7">
                <Pill on={g.op === 'or'} onClick={() => { if (next) update(next) }} testId={`scope-op-${gp}-${i - 1}`}
                  disabled={!next} describedBy={next ? undefined : `scope-op-why-${gp}-${i - 1}`}
                  label={next ? t(g.op === 'and' ? 'apps.issueRadarEe.scopeEditor.switch_to_or' : 'apps.issueRadarEe.scopeEditor.switch_to_and')
                    : `${opWord(g.op)}: ${t('apps.issueRadarEe.scopeEditor.split_too_deep')}`}>
                  {opWord(g.op)}
                </Pill>
                {!next && (
                  <span id={`scope-op-why-${gp}-${i - 1}`} data-testid={`scope-op-why-${gp}-${i - 1}`} className="text-[11px] text-muted">
                    {t('apps.issueRadarEe.scopeEditor.split_too_deep')}
                  </span>
                )}
              </div>
            )}
            {k.kind === 'row' ? renderRow(k, at(i)) : renderGroup(k, at(i), level + 1)}
          </Fragment>
          )
        })}
        <div className="mt-1.5 flex gap-1.5">
          <button
            type="button"
            onClick={() => add(g, newRow())}
            data-testid={top ? 'scope-editor-add' : `scope-add-${path}`}
            className="inline-flex w-fit items-center gap-1 rounded-full border border-dashed border-border px-2.5 py-1 text-[12px] text-muted transition-colors hover:border-border-strong hover:text-text focus-ring"
          >
            <Plus size={12} className="lucide-inline" />
            {t('apps.issueRadarEe.scopeEditor.add')}
          </button>
          {level < MAX_DEPTH - 1 && <button
            type="button"
            onClick={() => add(g, newGroup(g.op === 'and' ? 'or' : 'and', [newRow()]))}
            data-testid={top ? 'scope-editor-add-group' : `scope-add-group-${path}`}
            className="inline-flex w-fit items-center gap-1 rounded-full border border-dashed border-border px-2.5 py-1 text-[12px] text-muted transition-colors hover:border-border-strong hover:text-text focus-ring"
          >
            <Plus size={12} className="lucide-inline" />
            {t('apps.issueRadarEe.scopeEditor.add_group')}
          </button>}
        </div>
      </div>
    )
  }

  const words = treeWords(tree(value))
  // A legacy any-of scope is checked in rows, as before #381 (an any-of row is not
  // checked against another); a scope too deep to read says so.
  const dead = tooDeep(value) ? neverMatches(value) : neverMatches(toRows(value))

  return (
    <div data-testid="scope-editor">
      <span className="mb-1.5 block text-[13px] font-semibold text-text" id="scope-editor-label">
        {t('apps.issueRadarEe.scopeEditor.title')}
      </span>
      <datalist id={listId}>
        {options.map((name) => <option key={name} value={name} />)}
      </datalist>
      {renderGroup(model, '')}
      <div className="mt-2 space-y-1 text-[12px] leading-relaxed text-muted">
        {!tooDeep(value) && (
          <p data-testid="scope-editor-words">
            {words ? t('apps.issueRadarEe.scopeEditor.words', { words }) : t('apps.issueRadarEe.scopeEditor.every_issue')}
          </p>
        )}
        {matching !== null && (
          <p data-testid="scope-editor-count">{t('apps.issueRadarEe.scopeEditor.count', { count: matching })}</p>
        )}
        {dead && (
          <p className="text-warn-text" role="status" data-testid="scope-editor-never">
            {t('apps.issueRadarEe.scopeEditor.never', { why: dead })}
          </p>
        )}
        <p>{t('apps.issueRadarEe.scopeEditor.wake_note')}</p>
      </div>
    </div>
  )
}

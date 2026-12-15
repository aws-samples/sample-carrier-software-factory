/**
 * Issue Radar EE: `tools/check-ui-keys.mjs`, the release build's check that every
 * catalog key the frontend reads has a text, in the host's catalog or in the
 * fork's own English (`ui/port-tests.sh` stages the script beside this test).
 */
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import { EN_TRANSLATION } from '../i18n/enCatalog'
import forkEnglish from '../apps/issue-radar-ee/ee/forkEnglish.json'
import { missingFromHost } from '../apps/issue-radar-ee/ee/forkEnglish'
import { findProblems, layUnder, merge } from './eeown-check-ui-keys.mjs'

const HOST = {
  app: { collapse: 'Collapse' },
  apps: { radar: { panel: { title: 'Title', row_one: '{{count}} row', row_other: '{{count}} rows', group: { inner: 'Inner' } } } },
}
const check = (text: string, own: Record<string, unknown> = {}, name = 'Panel.tsx') =>
  findProblems(ts, HOST, own, [{ name, text }])

describe('a key that has a text', () => {
  it('passes: a direct call, a plural, a key of two names, a JSX attribute', () => {
    const done = check(`
      const a = i18nT('apps.radar.panel.title'); const b = t("apps.radar.panel.row", { count })
      const c = i18nT('app.collapse'); const d = <Trans i18nKey="apps.radar.panel.title" />`)
    expect(done).toEqual({ read: 4, missing: [], built: [] })
  })

  it('may come from the fork\'s own English', () => {
    const own = { apps: { radar: { panel: { gone: 'Gone' } }, radarEe: { note: { pill: 'A {{sigil}}N pill' } } } }
    expect(check("i18nT('apps.radar.panel.gone'); i18nT('apps.radarEe.note.pill', { sigil })", own).missing).toEqual([])
  })
})

describe('a key without a text', () => {
  it('fails with its file and line', () => {
    expect(check("const a = 1\nconst b = i18nT('apps.radar.panel.gone')\n", {}, 'views/Panel.tsx').missing)
      .toEqual(['views/Panel.tsx:2  apps.radar.panel.gone'])
  })

  it('is found in a table that is read at run time', () => {
    const done = check("const LABEL = { a: 'apps.radar.panel.title', b: 'apps.radar.panel.lost' }\ni18nT(LABEL[kind])\n")
    expect(done.missing).toEqual(['Panel.tsx:1  apps.radar.panel.lost'])
  })

  it('is found inside the ${…} of a template', () => {
    expect(check("const s = `${count} ${i18nT('apps.radar.panel.lost')}`").missing).toEqual(['Panel.tsx:1  apps.radar.panel.lost'])
  })

  it('is found after a regular expression and JSX text with quotes and backticks', () => {
    const done = check("const re = /[`'\"]+`/g\nconst x = <p>don't `quote` this</p>\nconst k = i18nT('apps.radar.panel.lost')\n")
    expect(done.missing).toEqual(['Panel.tsx:3  apps.radar.panel.lost'])
  })

  it('is found when it has two names and is given to a translator', () => {
    expect(check("i18nT('app.lost'); const file = 'app.json'").missing).toEqual(['Panel.tsx:1  app.lost'])
  })

  it('is found as one choice of a translator\'s argument, with two names too', () => {
    const done = check(`
      i18nT(a ? 'app.lost' : 'app.collapse'); i18nT(LABEL[k] ?? 'app.gone'); i18nT(('app.away' as const))
      const x = <Trans i18nKey={c ? 'app.missing' : 'app.collapse'} />`)
    expect(done.missing.map((row) => row.split('  ')[1])).toEqual(['app.lost', 'app.gone', 'app.away', 'app.missing'])
    expect(done.read).toBe(6)
  })

  it('is found under a top level no catalog has, when it is given to a translator', () => {
    expect(check("i18nT('appz.radar.panel.title'); t('radar.panel.title')").missing)
      .toEqual(['Panel.tsx:1  appz.radar.panel.title', 'Panel.tsx:1  radar.panel.title'])
  })

  it('is not covered by the fork\'s English where the host has a group there', () => {
    // The host's shape stays at run time (ee/forkEnglish.ts), so the fork's text is never read.
    const own = { apps: { radar: { panel: { group: 'A text' } } } }
    expect(layUnder(HOST, own)).toEqual(HOST)
    expect(check("i18nT('apps.radar.panel.title.more')", { apps: { radar: { panel: { title: { more: 'More' } } } } }).missing)
      .toEqual(['Panel.tsx:1  apps.radar.panel.title.more'])
  })
})

describe('a key built at run time', () => {
  it.each([
    ['i18nT(`apps.radar.panel.status_${state}`)', '`apps.radar.panel.status_${…}`'],
    ["i18nT('apps.radar.panel.status_' + state)", "'apps.radar.panel.status_' + …"],
    ["i18nT('apps.radar.panel.' + name)", "'apps.radar.panel.' + …"],
    ["i18nT('apps.radar.panel.title' + suffix)", "'apps.radar.panel.title' + …"],
    ["const P = 'apps.radar.panel.'", "'apps.radar.panel.' + …"],
    ["let k = base; k += 'apps.radar.panel.title'", "'apps.radar.panel.title' + …"],
    ['i18nT(`app.status_${s}`)', '`app.status_${…}`'],
  ])('%s fails, because it cannot be checked', (call, shown) => {
    const done = check(call)
    expect(done.built).toEqual([`Panel.tsx:1  ${shown}`])
    expect(done.missing).toEqual([])
  })

  it('passes when it is listed with the script', () => {
    const done = findProblems(ts, HOST, {}, [{ name: 'Panel.tsx', text: 'i18nT(`apps.radar.panel.status_${state}`)' }],
      new Map([['Panel.tsx', ['apps.radar.other_', 'apps.radar.panel.status_']]]))
    expect(done.built).toEqual([])
  })
})

describe('what is not a key', () => {
  it('a comment, a group\'s name, another dotted string, a two-name string outside a translator', () => {
    const done = check(`
      // i18nT('apps.radar.panel.only_in_a_comment')
      /** relative to \`apps.radar.panel\` */
      const group = 'apps.radar.panel'; const url = 'https://gitlab.example.com/a.b.c'
      const other = 'other.thing.here'; const file = 'app.json'`)
    expect(done).toEqual({ read: 0, missing: [], built: [] })
  })

  it('an import path and a type', () => {
    const done = check("import x from 'app.config.ts'\nexport * from 'apps.radar.panel.lost'\ntype K = 'apps.radar.panel.lost'\n")
    expect(done).toEqual({ read: 0, missing: [], built: [] })
  })

  it('a host name under a catalog\'s top level, once it is listed with the script', () => {
    const text = "const host = 'apps.example.com'"
    expect(check(text).missing).toEqual(['Panel.tsx:1  apps.example.com'])
    expect(findProblems(ts, HOST, {}, [{ name: 'Panel.tsx', text }], new Map(), new Map([['Panel.tsx', ['apps.example.com']]])))
      .toEqual({ read: 0, missing: [], built: [] })
  })
})

describe('with this checkout\'s catalog', () => {
  it('lays the fork\'s English under the host as the page does', () => {
    // What the page registers: the host's English with the missing part merged in.
    const laid = layUnder(EN_TRANSLATION, forkEnglish)
    const missing = missingFromHost(EN_TRANSLATION, forkEnglish) ?? {}
    expect(laid).toEqual(merge(EN_TRANSLATION, missing))
    expect((laid.apps as Record<string, unknown>).issueRadarEe).toEqual(forkEnglish.apps.issueRadarEe)
  })
})

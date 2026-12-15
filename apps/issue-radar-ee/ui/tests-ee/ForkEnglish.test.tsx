/**
 * Issue Radar EE: the fork's own English lies UNDER the host's catalog
 * (ee/forkEnglish.ts). A key the release's catalog lacks reads the fork's English,
 * in every language; a key the host has is the host's.
 */
import { describe, expect, it } from 'vitest'
import { i18next, registerCatalogs } from '../i18n'
import { EN_TRANSLATION } from '../i18n/enCatalog'
import { i18nT } from '../i18n/t'
import forkEnglish from '../apps/issue-radar-ee/ee/forkEnglish.json'
import { layForkEnglishUnderHost, missingFromHost } from '../apps/issue-radar-ee/ee/forkEnglish'

type Catalog = Record<string, unknown>
const leaves = (node: unknown, at = ''): Array<[string, string]> =>
  typeof node === 'string'
    ? [[at, node]]
    : Object.entries(node as Catalog).flatMap(([k, v]) => leaves(v, at ? `${at}.${k}` : k))
const textAt = (catalog: Catalog, key: string): unknown =>
  key.split('.').reduce<unknown>((at, name) => (at && typeof at === 'object' ? (at as Catalog)[name] : undefined), catalog)

const OWN = leaves(forkEnglish)
const VARS = { sigil: '!', changeRequest: 'MR', provider: 'GitLab' }

describe('what is laid under the host', () => {
  it('is only what the host lacks; the host keeps its text and its shape', () => {
    const host = { a: { kept: 'host', group: { x: 'host x' }, text: 'host text' } }
    const own = { a: { kept: 'fork', added: 'fork added', group: 'fork text', text: { y: 'fork y' } }, b: { c: 'fork c' } }
    expect(missingFromHost(host, own)).toEqual({ a: { added: 'fork added' }, b: { c: 'fork c' } })
    expect(missingFromHost(host, { a: { kept: 'fork' } })).toBeUndefined()
  })

  it('can be laid again without changing a text', () => {
    const before = OWN.map(([key]) => i18next.t(key, VARS))
    layForkEnglishUnderHost()
    expect(OWN.map(([key]) => i18next.t(key, VARS))).toEqual(before)
  })
})

describe('a key the fork reads', () => {
  it.each(OWN)('%s has a text, the host\'s when the host has one', (key, own) => {
    const host = textAt(EN_TRANSLATION, key)
    expect(i18nT(key)).not.toBe(key)
    expect(i18next.t(key, { skipInterpolation: true })).toBe(typeof host === 'string' ? host : own)
  })

  it('reads the fork\'s English in another language, never the key', () => {
    const key = 'apps.issueRadarEe.pipeline.note_2'
    // A German catalog that has other words and none for the fork's keys.
    registerCatalogs({ de: { translation: { apps: { issueRadar: { issueRadarPage: { loading: 'Lädt' } } } } } })
    expect(i18next.t('apps.issueRadar.issueRadarPage.loading', { lng: 'de' })).toBe('Lädt')
    expect(i18next.t(key, { ...VARS, lng: 'de' })).toBe("A !N pill is the item's MR; a lane with no MR shows no !N pill.")
    for (const [each] of OWN) expect(i18next.t(each, { ...VARS, lng: 'de' })).not.toBe(each)
  })
})

describe('the note about the pill on the pipeline board', () => {
  it.each([
    ['!', 'MR', "A !N pill is the item's MR; a lane with no MR shows no !N pill."],
    ['#', 'PR', "A #N pill is the item's PR; a lane with no PR shows no #N pill."],
  ])('is worded for the code host (%sN, %s)', (sigil, changeRequest, words) => {
    expect(i18nT('apps.issueRadarEe.pipeline.note_2', { sigil, changeRequest })).toBe(words)
  })
})

/**
 * Issue Radar EE (#142): every place of the app has an address after `#`, and the
 * address reads back as the same place.
 */
const hp = await import('../apps/issue-radar-ee/ee/hashPlace')

describe('the address of a place (#142)', () => {
  it('every place reads back from its address', () => {
    for (const place of hp.EVERY_PLACE) {
      const address = hp.formatAddress({ place, query: {} })
      const back = hp.parseAddress(address)
      expect(back.unknown, address).toBeNull()
      expect(hp.placePath(back.place), address).toBe(hp.placePath(place))
    }
  })

  it('no two places share an address', () => {
    const paths = hp.EVERY_PLACE.map(hp.placePath)
    expect(new Set(paths).size).toBe(paths.length)
  })

  it('the forms the issue names', () => {
    expect(hp.formatAddress({ place: { view: 'issues', item: 141 }, query: {} })).toBe('#/issues/141')
    expect(hp.parseAddress('#/issues/141').place).toEqual({ view: 'issues', item: 141 })
    expect(hp.parseAddress('').place).toEqual(hp.HOME)
    expect(hp.parseAddress('#/').place).toEqual(hp.HOME)
  })

  it('the query carries the repository and the filters, in a fixed order', () => {
    const address = hp.formatAddress({
      place: { view: 'issues' },
      query: { state: 'closed', repo: 'gitlab:gitlab.example.com:northwind/mobile-api', q: 'login bug', sort: '' },
    })
    expect(address).toBe('#/issues?q=login+bug&repo=gitlab%3Agitlab.example.com%3Anorthwind%2Fmobile-api&state=closed')
    expect(hp.parseAddress(address).query).toEqual({
      q: 'login bug', repo: 'gitlab:gitlab.example.com:northwind/mobile-api', state: 'closed',
    })
  })

  it('an address that names nothing opens the nearest place and says what was not found', () => {
    expect(hp.parseAddress('#/issues/abc')).toMatchObject({ place: { view: 'issues' }, unknown: '/issues/abc' })
    expect(hp.parseAddress('#/settings/nowhere')).toMatchObject({ place: { view: 'settings', section: 'account' } })
    expect(hp.parseAddress('#/nowhere').place).toEqual(hp.HOME)
    expect(hp.parseAddress('#/overview/needs-you/nothing').unknown).toBe('/overview/needs-you/nothing')
    expect(hp.parseAddress('#/overview/needs-you').place).toEqual({ view: 'dashboard', tab: 'overview', needsYou: true })
  })

  it('a crew id is escaped in the path', () => {
    const address = hp.formatAddress({ place: { view: 'crews', crew: 'a/b c' }, query: {} })
    expect(address).toBe('#/crews/a%2Fb%20c')
    expect(hp.parseAddress(address).place).toEqual({ view: 'crews', crew: 'a/b c' })
  })
})

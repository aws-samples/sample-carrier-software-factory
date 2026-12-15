/**
 * Issue Radar EE (#517): the Overview's notice of a repository without an app account on
 * this gateway (`ee/AppAccountNotice.tsx`), on answers of `GET /setup/check`.
 */
import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const setup = { check: vi.fn() }
vi.mock('../apps/issue-radar-ee/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../apps/issue-radar-ee/api')>()),
  eeSetupApi: setup,
}))

const AppAccountNotice = (await import('../apps/issue-radar-ee/ee/AppAccountNotice')).default

const LINK = '/apps/issue-radar-ee?setup=app-account&repo=ee-probe/calc'
const SAID = "This gateway has no app account for ee-probe/calc: Factory Costs and the app's background reads do not work. Create one or paste one"

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><AppAccountNotice /></QueryClientProvider>)
}

beforeEach(() => setup.check.mockReset())

describe('AppAccountNotice', () => {
  it("says the setup check's sentence with the link to the repository's row", async () => {
    setup.check.mockResolvedValue({ problems: [
      { code: 'automation_missing', binding: 'stand-calc', project: 'ee-probe/calc', link: LINK, message: SAID },
      { code: 'git_missing', message: 'no git found' },
    ] })
    show()
    const line = await screen.findByTestId('ee-app-account-notice-stand-calc')
    expect(line).toHaveTextContent(`${SAID}. Open the repository's app account row`)
    expect(screen.getByTestId('ee-app-account-notice-stand-calc-link')).toHaveAttribute('href', LINK)
    expect(screen.getByTestId('ee-app-account-notice')).not.toHaveTextContent('no git found')
  })

  it('shows nothing while every repository has one', async () => {
    setup.check.mockResolvedValue({ problems: [{ code: 'automation_missing', message: 'forge stand has no automation credential' }] })
    show()
    await waitFor(() => expect(setup.check).toHaveBeenCalled())
    expect(screen.queryByTestId('ee-app-account-notice')).toBeNull()
  })

  it('makes no link of an address that is not this app\'s page', async () => {
    setup.check.mockResolvedValue({ problems: [
      { code: 'automation_missing', binding: 'b', project: 'x/y', link: 'https://evil.example/', message: SAID }] })
    show()
    expect(await screen.findByTestId('ee-app-account-notice-b')).toHaveTextContent(SAID)
    expect(screen.queryByTestId('ee-app-account-notice-b-link')).toBeNull()
  })

  it('shows nothing without a query client', () => {
    render(<AppAccountNotice />)
    expect(screen.queryByTestId('ee-app-account-notice')).toBeNull()
  })
})

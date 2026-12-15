/**
 * Issue Radar EE (#335): under upstream's Disconnect, what stays on this gateway and the one
 * command that removes it (`ee-config remove`, after Pause).
 */
import { render, screen } from '@testing-library/react'

const { default: DisconnectLeaves, DISCONNECT_LEAVES } = await import('../apps/issue-radar-ee/ee/DisconnectLeaves')

describe('What Disconnect leaves (#335)', () => {
  it('says what stays and gives the command that removes it, after Pause', () => {
    render(<DisconnectLeaves />)
    const line = screen.getByTestId('ee-disconnect-leaves')
    expect(line).toHaveTextContent('Disconnect does not remove the factory\u2019s setup for this repository')
    expect(line).toHaveTextContent('its crews, its steps and the accounts made for it stay')
    expect(line).toHaveTextContent('choose Pause on this gateway first')
    expect(line).toHaveTextContent(DISCONNECT_LEAVES.command)
    expect(DISCONNECT_LEAVES.command).toContain('ee-config remove <binding> --home <home>')
  })
})

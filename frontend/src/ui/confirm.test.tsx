import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { renderPage } from '../test/render'
import { confirmAction } from './confirm'

vi.unmock('./confirm')

function Probe({ onConfirm, danger }: { onConfirm: () => void; danger?: boolean }) {
  return <button onClick={() => confirmAction({ title: 'Record this payment?', confirm: 'Record payment', danger, onConfirm })}>Save</button>
}

describe('confirmAction', () => {
  it('does nothing until the person confirms', async () => {
    const onConfirm = vi.fn()
    renderPage(<Probe onConfirm={onConfirm} />)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    const dialog = await screen.findByRole('dialog', { name: 'Record this payment?' })
    expect(onConfirm).not.toHaveBeenCalled()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Record payment' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)
  })

  it('cancelling leaves the record alone', async () => {
    const onConfirm = vi.fn()
    renderPage(<Probe onConfirm={onConfirm} danger />)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(onConfirm).not.toHaveBeenCalled()
  })
})

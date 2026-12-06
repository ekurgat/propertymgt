import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { renderPage } from '../../test/render'
import { composeLabel, UnitModal } from './UnitModal'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
const mocked = vi.mocked(api)

beforeEach(() => {
  mocked.mockReset()
  mocked.mockResolvedValue({ id: 1 })
})

describe('UnitModal', () => {
  it('composes labels', () => {
    expect(composeLabel(' A ', 1, 'before')).toBe('A1')
    expect(composeLabel('A', 1, 'after')).toBe('1A')
    expect(composeLabel('Shop', '', 'before')).toBe('Shop')
    expect(composeLabel('', 7, 'after')).toBe('7')
  })

  it('adds a unit with the text as a suffix', async () => {
    renderPage(<UnitModal propertyId={3} unit={null} opened onClose={() => {}} />)
    await userEvent.type(await screen.findByLabelText(/label text/i), 'B')
    await userEvent.type(screen.getByLabelText(/^number/i), '12')
    await userEvent.click(screen.getByText('As a suffix (1B)'))
    expect(screen.getByText('Label: 12B')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText(/default rent/i), '19000')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/properties/3/units', {
        method: 'POST',
        json: { label: '12B', unit_type: 'one_bedroom', default_rent: '19000.00', water_meter_number: null },
      }),
    )
  })

  it('needs text or a number', async () => {
    renderPage(<UnitModal propertyId={3} unit={null} opened onClose={() => {}} />)
    await userEvent.type(await screen.findByLabelText(/default rent/i), '19000')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findAllByText('Enter label text, a number, or both')).not.toHaveLength(0)
    expect(mocked).not.toHaveBeenCalled()
  })
})

import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { renderPage } from '../../test/render'
import { BulkUnitsModal, bulkLabels } from './BulkUnitsModal'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
const mocked = vi.mocked(api)

beforeEach(() => mocked.mockReset())

describe('BulkUnitsModal', () => {
  it('builds numbered labels', () => {
    expect(bulkLabels(' A ', 8, 3)).toEqual(['A8', 'A9', 'A10'])
  })

  it('previews and posts the batch', async () => {
    mocked.mockResolvedValue(Array.from({ length: 10 }, (_, i) => ({ id: i })))
    const onClose = vi.fn()
    renderPage(<BulkUnitsModal propertyId={4} opened onClose={onClose} />)
    await userEvent.type(await screen.findByLabelText(/label prefix/i), 'B')
    await userEvent.type(screen.getByLabelText(/default rent/i), '19000')
    expect(screen.getByText(/Creates 10 units: B1, B2 … B10/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Add 10 units' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/properties/4/units/bulk', {
        method: 'POST',
        json: { prefix: 'B', start: 1, count: 10, unit_type: 'bedsitter', default_rent: '19000.00' },
      }),
    )
    await waitFor(() => expect(onClose).toHaveBeenCalled())
  })

})

import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { PortalWater } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { PortalWaterPage } from './PortalWaterPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe('tenant') }) }))

const mocked = vi.mocked(api)
let data: PortalWater
beforeEach(() => {
  data = {
    total_consumption: '12.00',
    tenancies: [
      {
        tenancy_id: 7, property_name: 'Elim Springs', unit_label: 'A1', start_date: '2026-10-01', end_date: null, total_consumption: '12.00',
        readings: [
          { reading_date: '2026-10-01', value: '100.00', consumption: null },
          { reading_date: '2026-10-27', value: '110.00', consumption: '10.00' },
          { reading_date: '2026-11-27', value: '112.00', consumption: '2.00' },
        ],
      },
    ],
  }
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/portal/water') return data
    throw new Error(`unexpected ${path}`)
  })
})

describe('PortalWaterPage', () => {
  it('shows total consumption and the readings table', async () => {
    renderPage(<PortalWaterPage />, '/portal/water')
    const stat = (await screen.findByText('Total consumption', { selector: 'p' })).closest('.tenms-stat')!
    expect(stat).toHaveTextContent('12.00 m³')
    expect(stat).toHaveTextContent('Across 3 readings')
    const table = screen.getByRole('table', { name: 'Meter readings, A1' })
    const rows = within(table).getAllByRole('row')
    expect(rows[1]).toHaveTextContent('27 Nov 2026112.00 m³2.00 m³')
    expect(rows[3]).toHaveTextContent('1 Oct 2026100.00 m³—')
  })

  it('no readings yet: empty state', async () => {
    data = { total_consumption: '0.00', tenancies: [] }
    renderPage(<PortalWaterPage />, '/portal/water')
    expect(await screen.findByText('No meter readings yet')).toBeInTheDocument()
  })
})

import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import type { Property, ReadingsGridRow } from '../../api/types'
import { todayISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { ReadingsPage } from './ReadingsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const property: Property = { id: 1, name: 'Elim Springs', location: null, water_rate_override: null, is_active: true, unit_count: 2, occupied_count: 2 }
const base = { tenancy_id: 5, meter_number: null, current: null, consumption: null, flags: [] }
const rows: ReadingsGridRow[] = [
  { ...base, unit_id: 10, unit_label: 'A1', tenant_name: 'Steve Otieno', previous: { id: 1, reading_date: '2026-11-01', value: '127.00' }, average_consumption: '10.00' },
  { ...base, unit_id: 11, unit_label: 'A2', tenant_name: 'Mary Wanjiru', previous: { id: 2, reading_date: '2026-11-01', value: '300.50' }, average_consumption: null },
]

let bulk: (body: unknown) => unknown
beforeEach(() => {
  mocked.mockReset()
  bulk = () => [{ id: 9, unit_id: 10, reading_date: todayISO(), value: '139.00' }]
  mocked.mockImplementation(async (path: string, init?: { json?: unknown }) => {
    if (path === '/properties') return [property, { ...property, id: 2, name: 'Kahawa Court' }]
    if (path === `/properties/2/readings-grid?date=${todayISO()}`) return []
    if (path === `/properties/1/readings-grid?date=${todayISO()}`) return rows
    if (path === '/readings/bulk') return bulk(init?.json)
    throw new Error(`unexpected ${path}`)
  })
})

const row = (label: string) => screen.getByRole('textbox', { name: `Reading for ${label}` }).closest('tr')!

describe('ReadingsPage', () => {
  it('computes consumption as values are typed and submits the bulk payload', async () => {
    const user = userEvent.setup()
    renderPage(<ReadingsPage />)
    const a1 = await screen.findByRole('textbox', { name: 'Reading for A1' })
    await user.type(a1, '139')
    expect(within(row('A1')).getByText('12.00 m³')).toBeInTheDocument()
    await user.type(screen.getByRole('textbox', { name: 'Reading for A2' }), '300.6')
    expect(within(row('A2')).getByText('0.10 m³')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Save 2 readings' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/readings/bulk', {
        method: 'POST',
        json: { reading_date: todayISO(), readings: [{ unit_id: 10, value: '139.00' }, { unit_id: 11, value: '300.60' }] },
      }),
    )
  })

  it('shows an unsaved indicator and registers beforeunload only while dirty', async () => {
    const user = userEvent.setup()
    const add = vi.spyOn(window, 'addEventListener')
    const remove = vi.spyOn(window, 'removeEventListener')
    const count = (spy: typeof add) => spy.mock.calls.filter((c) => c[0] === 'beforeunload').length
    renderPage(<ReadingsPage />)
    const a1 = await screen.findByRole('textbox', { name: 'Reading for A1' })
    expect(screen.queryByText('Unsaved readings')).not.toBeInTheDocument()
    expect(count(add)).toBe(0)
    await user.type(a1, '139')
    expect(screen.getByText('Unsaved readings')).toBeInTheDocument()
    expect(count(add)).toBeGreaterThan(0)
    await user.clear(a1)
    expect(screen.queryByText('Unsaved readings')).not.toBeInTheDocument()
    expect(count(remove)).toBeGreaterThan(0)
    add.mockRestore()
    remove.mockRestore()
  })

  it('warns on unload while dirty, and not any more once saved', async () => {
    const user = userEvent.setup()
    renderPage(<ReadingsPage />)
    const a1 = await screen.findByRole('textbox', { name: 'Reading for A1' })
    const leave = () => {
      const e = new Event('beforeunload', { cancelable: true }) as BeforeUnloadEvent
      window.dispatchEvent(e)
      return e
    }
    expect(leave().defaultPrevented).toBe(false)
    await user.type(a1, '139')
    const dirty = leave()
    expect(dirty.defaultPrevented).toBe(true)
    await user.click(screen.getByRole('button', { name: 'Save readings' }))
    await waitFor(() => expect(screen.queryByText('Unsaved readings')).not.toBeInTheDocument())
    expect(leave().defaultPrevented).toBe(false)
  })

  it('flags a lower reading and saves it only after confirmation', async () => {
    const user = userEvent.setup()
    renderPage(<ReadingsPage />)
    await user.type(await screen.findByRole('textbox', { name: 'Reading for A1' }), '100')
    expect(within(row('A1')).getByText('Lower than previous')).toBeInTheDocument()
    expect(within(row('A1')).getByText('-27.00 m³')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Save readings' }))
    expect(await screen.findByText(/A1 reads lower than the previous reading/)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/readings/bulk', expect.anything())
    await user.click(screen.getByRole('button', { name: 'Save anyway' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/readings/bulk', {
        method: 'POST',
        json: { reading_date: todayISO(), readings: [{ unit_id: 10, value: '100.00' }], allow_lower: true },
      }),
    )
  })

  it('shows a server error on the row it names', async () => {
    const user = userEvent.setup()
    bulk = () => {
      throw new ApiError(422, 'reading_above_next', { unit_id: 11 })
    }
    renderPage(<ReadingsPage />)
    await user.type(await screen.findByRole('textbox', { name: 'Reading for A2' }), '310')
    await user.click(screen.getByRole('button', { name: 'Save readings' }))
    const a2 = screen.getByRole('textbox', { name: 'Reading for A2' })
    await waitFor(() => expect(a2).toHaveAccessibleDescription('The meter reading is higher than a later reading for this unit.'))
    expect(screen.getByRole('textbox', { name: 'Reading for A1' })).not.toHaveAttribute('aria-invalid', 'true')
  })

  it('clears row errors when a retry succeeds', async () => {
    const user = userEvent.setup()
    let fail = true
    bulk = () => {
      if (fail) throw new ApiError(409, 'reading_conflict', { unit_id: 10 })
      return [{ id: 9, unit_id: 10, reading_date: todayISO(), value: '139.00' }]
    }
    renderPage(<ReadingsPage />)
    const a1 = await screen.findByRole('textbox', { name: 'Reading for A1' })
    await user.type(a1, '139')
    await user.click(screen.getByRole('button', { name: 'Save readings' }))
    await waitFor(() => expect(a1).toHaveAttribute('aria-invalid', 'true'))
    fail = false
    await user.click(screen.getByRole('button', { name: 'Save readings' }))
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Reading for A1' })).not.toHaveAttribute('aria-invalid', 'true'))
  })

  it('announces consumption in one live region', async () => {
    const user = userEvent.setup()
    renderPage(<ReadingsPage />)
    await user.type(await screen.findByRole('textbox', { name: 'Reading for A1' }), '139')
    expect(screen.getByText('A1: 12.00 m³ used')).toHaveAttribute('aria-live', 'polite')
  })

  it('asks before discarding unsaved readings when the property changes', async () => {
    const user = userEvent.setup()
    renderPage(<ReadingsPage />)
    await user.type(await screen.findByRole('textbox', { name: 'Reading for A1' }), '139')
    await user.click(screen.getByRole('combobox', { name: 'Property' }))
    await user.click(await screen.findByRole('option', { name: 'Kahawa Court', hidden: true }))
    expect(await screen.findByText('Discard unsaved readings?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Keep editing' }))
    expect(screen.getByRole('combobox', { name: 'Property' })).toHaveValue('Elim Springs')
    expect(screen.getByRole('textbox', { name: 'Reading for A1' })).toHaveValue('139')

    await user.click(screen.getByRole('combobox', { name: 'Property' }))
    await user.click(await screen.findByRole('option', { name: 'Kahawa Court', hidden: true }))
    await user.click(await screen.findByRole('button', { name: 'Discard readings' }))
    expect(await screen.findByText('No units in this property')).toBeInTheDocument()
  })
})

import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { makeMe, renderPage } from '../../test/render'
import { PropertiesPage } from './PropertiesPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

// The real map needs a laid-out canvas; the stand-in exposes a button that picks a point.
vi.mock('./PropertyMap', () => ({
  default: ({ onPick, value }: { onPick?: (p: { lat: number; lng: number }) => void; value: { lat: number; lng: number } | null }) => (
    <button type="button" data-testid="map" data-pin={value ? `${value.lat},${value.lng}` : ''} onClick={() => onPick?.({ lat: -1.2921, lng: 36.7856 })}>
      map
    </button>
  ),
}))
vi.mock('./place', async (orig) => ({
  ...(await orig<typeof import('./place')>()),
  reverseGeocode: vi.fn(async () => ({ county: 'Nairobi', subCounty: 'Westlands', display: null })),
  searchPlaces: vi.fn(async () => []),
  suggestPlaces: vi.fn(async () => [{ label: 'Kilimani, Nairobi, Kenya', magicKey: 'k1' }, { label: 'Kilimani Estate, Nairobi, Kenya', magicKey: 'k2' }]),
  resolvePlace: vi.fn(async () => ({ lat: -1.3, lng: 36.8 })),
}))

const mocked = vi.mocked(api)
const elim = { id: 1, name: 'Elim Springs Apartment', location: 'Nairobi', water_rate_override: null, is_active: true, unit_count: 3, occupied_count: 1 }

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (init?.method === 'POST') return { ...elim, id: 2 }
    if (path.startsWith('/properties')) return [elim]
    return undefined
  })
})

describe('PropertiesPage', () => {
  it('lists properties and creates one', async () => {
    renderPage(<PropertiesPage />)
    expect(await screen.findByText('Elim Springs Apartment')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /new property/i }))
    await userEvent.type(await screen.findByLabelText(/^name/i), 'Kilimani Court')
    await userEvent.type(screen.getByLabelText('Location'), 'Nairobi')
    await userEvent.click(screen.getByRole('button', { name: /^create$/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/properties', {
        method: 'POST',
        json: { name: 'Kilimani Court', location: 'Nairobi' },
      }),
    )
  })

  it('fills county and sub-county from the map pin and saves the place details', async () => {
    renderPage(<PropertiesPage />)
    await userEvent.click(await screen.findByRole('button', { name: /new property/i }))
    await userEvent.type(await screen.findByLabelText(/^name/i), 'Kilimani Court')
    expect(screen.queryByTestId('map')).not.toBeInTheDocument() // the map is opt-in
    await userEvent.click(screen.getByRole('button', { name: 'Pick on the map' }))
    await userEvent.click(await screen.findByTestId('map'))
    await waitFor(() => expect(screen.getByLabelText('County')).toHaveValue('Nairobi'))
    expect(screen.getByLabelText('Sub-county')).toHaveValue('Westlands')
    expect(screen.getByText('Pin at -1.29210, 36.78560')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Estate'), 'Kilimani Estate')
    await userEvent.type(screen.getByLabelText('Place description'), 'Blue gate')
    await userEvent.click(screen.getByRole('button', { name: /^create$/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/properties', {
        method: 'POST',
        json: { name: 'Kilimani Court', location: '', county: 'Nairobi', sub_county: 'Westlands', estate: 'Kilimani Estate', notes: 'Blue gate', latitude: -1.2921, longitude: 36.7856 },
      }),
    )
  })

  it('searches the map and drops the pin on the chosen place', async () => {
    renderPage(<PropertiesPage />)
    await userEvent.click(await screen.findByRole('button', { name: /new property/i }))
    await userEvent.click(await screen.findByRole('button', { name: 'Pick on the map' }))
    // suggestions arrive while typing, with no Enter or Search click
    await userEvent.type(await screen.findByLabelText(/find on the map/i), 'Kili')
    expect(await screen.findByText('Kilimani Estate, Nairobi, Kenya')).toBeInTheDocument()
    await userEvent.click(await screen.findByText('Kilimani, Nairobi, Kenya'))
    await waitFor(() => expect(screen.getByTestId('map')).toHaveAttribute('data-pin', '-1.3,36.8'))
    await userEvent.click(screen.getByRole('button', { name: 'Remove pin' }))
    expect(screen.getByTestId('map')).toHaveAttribute('data-pin', '')
    expect(screen.getByLabelText('County')).toHaveValue('Nairobi') // typed or filled text is kept
  })

  it('edits a property with the same fields, clearing what is emptied', async () => {
    mocked.mockImplementation(async (_path: string, init?: { method?: string }) => {
      if (init?.method === 'PATCH') return elim
      return [{ ...elim, county: 'Kiambu', sub_county: 'Ruaka', estate: 'Old Estate', notes: 'Green gate', latitude: -1.2, longitude: 36.7 }]
    })
    renderPage(<PropertiesPage />)
    await userEvent.click(await screen.findByRole('button', { name: 'Edit Elim Springs Apartment' }))
    expect(await screen.findByRole('dialog', { name: 'Edit Elim Springs Apartment' })).toBeInTheDocument()
    expect(screen.getByLabelText(/^name/i)).toHaveValue('Elim Springs Apartment')
    expect(screen.getByLabelText('Place description')).toHaveValue('Green gate')
    // a saved pin opens the map on it; picking again refills the county
    expect(await screen.findByTestId('map')).toHaveAttribute('data-pin', '-1.2,36.7')
    await userEvent.click(screen.getByTestId('map'))
    await waitFor(() => expect(screen.getByLabelText('County')).toHaveValue('Nairobi'))
    await userEvent.clear(screen.getByLabelText('Estate'))
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/properties/1', {
        method: 'PATCH',
        json: { name: 'Elim Springs Apartment', location: 'Nairobi', latitude: -1.2921, longitude: 36.7856, county: 'Nairobi', sub_county: 'Westlands', estate: null, notes: 'Green gate' },
      }),
    )
  })

  it('archives after confirm modal', async () => {
    renderPage(<PropertiesPage />)
    await screen.findByText('Elim Springs Apartment')
    await userEvent.click(screen.getByRole('button', { name: /archive elim springs/i }))
    await userEvent.click(await screen.findByRole('button', { name: /^archive$/i }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/properties/1/archive', { method: 'POST' }))
  })
})

import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { makeMe, renderPage } from '../../test/render'
import { PropertiesPage } from './PropertiesPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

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
    await userEvent.type(await screen.findByLabelText(/name/i), 'Kilimani Court')
    await userEvent.type(screen.getByLabelText(/location/i), 'Nairobi')
    await userEvent.click(screen.getByRole('button', { name: /^create$/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/properties', {
        method: 'POST',
        json: { name: 'Kilimani Court', location: 'Nairobi' },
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

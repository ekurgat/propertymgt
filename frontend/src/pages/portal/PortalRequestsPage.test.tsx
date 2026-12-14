import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import type { PortalMaintenanceRequest } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { PortalRequestsPage } from './PortalRequestsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe('tenant') }) }))

const mocked = vi.mocked(api)
const request: PortalMaintenanceRequest = {
  id: 9, kind: 'maintenance', category: 'water', priority: 'normal', title: 'No water since morning', description: 'Taps are dry',
  status: 'in_progress', created_at: '2026-12-05T07:30:00', resolution_note: null,
}
let rows: PortalMaintenanceRequest[]
let postResult: () => unknown

beforeEach(() => {
  rows = [request]
  postResult = () => ({ ...request, id: 10 })
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/portal/maintenance/seen') return undefined
    if (path === '/portal/maintenance' && init?.method === 'POST') return postResult()
    if (path === '/portal/maintenance') return rows
    throw new Error(`unexpected ${path}`)
  })
})

async function fillAndSend(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Report an issue' }))
  const dialog = await screen.findByRole('dialog', { name: 'Report an issue' })
  await user.click(within(dialog).getByRole('radio', { name: 'Complaint' }))
  await user.click(within(dialog).getByRole('combobox', { name: 'Category' }))
  await user.click(await screen.findByRole('option', { name: 'Noise', hidden: true }))
  await user.type(within(dialog).getByRole('textbox', { name: 'Title' }), 'Loud music at night')
  await user.type(within(dialog).getByRole('textbox', { name: 'What is wrong?' }), 'Unit B4 plays music past midnight')
  await user.click(within(dialog).getByRole('button', { name: 'Send' }))
}

describe('PortalRequestsPage', () => {
  it("lists the tenant's requests", async () => {
    renderPage(<PortalRequestsPage />, '/portal/requests')
    const table = await screen.findByRole('table', { name: 'Your requests' })
    expect(table).toHaveTextContent('No water since morning')
    expect(table).toHaveTextContent('Maintenance · Water')
    expect(table).toHaveTextContent('In progress')
  })

  it('marks office updates as seen when the page is opened, and flags the updated request', async () => {
    rows = [{ ...request, unseen_update: true }, { ...request, id: 8, title: 'Gate light', unseen_update: false }]
    renderPage(<PortalRequestsPage />, '/portal/requests')
    const table = await screen.findByRole('table', { name: 'Your requests' })
    expect(within(table).getByText(', new update from the office')).toBeInTheDocument()
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/portal/maintenance/seen', { method: 'POST' }))
  })

  it('does not call seen when nothing is new', async () => {
    renderPage(<PortalRequestsPage />, '/portal/requests')
    await screen.findByRole('table', { name: 'Your requests' })
    expect(mocked).not.toHaveBeenCalledWith('/portal/maintenance/seen', expect.anything())
  })

  it('reports an issue with POST /portal/maintenance', async () => {
    const user = userEvent.setup()
    renderPage(<PortalRequestsPage />, '/portal/requests')
    await screen.findByRole('table', { name: 'Your requests' })
    await fillAndSend(user)
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/portal/maintenance', {
        method: 'POST',
        json: { kind: 'complaint', category: 'noise', title: 'Loud music at night', description: 'Unit B4 plays music past midnight' },
      }),
    )
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Report an issue' })).not.toBeInTheDocument())
  })

  it('explains a 409 no_active_tenancy', async () => {
    const user = userEvent.setup()
    rows = []
    postResult = () => {
      throw new ApiError(409, 'no_active_tenancy')
    }
    renderPage(<PortalRequestsPage />, '/portal/requests')
    expect(await screen.findByText('No requests yet')).toBeInTheDocument()
    await fillAndSend(user)
    expect(await screen.findByText(/no active tenancy to report an issue against/)).toBeInTheDocument()
  })
})

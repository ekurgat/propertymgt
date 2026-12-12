import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, apiBlob } from '../../api/client'
import type { TenancyAgreement, TenancyOut, TenantDetail } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { TenancyTab } from './TenancyTab'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const mockedBlob = vi.mocked(apiBlob)
const agreement: TenancyAgreement = { filename: 'Lease 2026.pdf', content_type: 'application/pdf', size: 245_760, uploaded_at: '2026-11-16T09:00:00Z' }
const tenancy: TenancyOut = {
  id: 7, tenant_id: 42, unit_id: 10, unit_label: 'A1', property_id: 1, property_name: 'Elim Springs',
  start_date: '2026-11-16', end_date: null, monthly_rent: '19000.00', deposit_amount: '19000.00', account_number: 'A1001',
  status: 'active', charges: [], balance: '0.00', deposit_held: '19000.00', agreement,
}
const tenant: TenantDetail = {
  id: 42, title: null, full_name: 'Steve Otieno', email: null, phone: null, id_number: null,
  emergency_name: null, emergency_phone: null, vehicles: [], has_portal_account: false, tenancies: [tenancy],
}

let uploadFails: ApiError | null

beforeEach(() => {
  uploadFails = null
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/tenancies/7/agreement' && init?.method === 'PUT') {
      if (uploadFails) throw uploadFails
      return { ...agreement, filename: 'scan.png', content_type: 'image/png' }
    }
    if (path === '/tenancies/7/agreement' && init?.method === 'DELETE') return undefined
    return []
  })
  mockedBlob.mockReset()
  mockedBlob.mockResolvedValue({ blob: new Blob(['%PDF-1.7'], { type: 'application/pdf' }), filename: 'Lease 2026.pdf' })
  URL.createObjectURL = vi.fn(() => 'blob:http://localhost/doc-1')
  URL.revokeObjectURL = vi.fn()
})

const show = (t: TenancyOut = tenancy) => renderPage(<TenancyTab tenant={{ ...tenant, tenancies: [t] }} tenancy={t} />)
const card = async () => (await screen.findByRole('heading', { name: 'Tenancy agreement' })).closest('section') as HTMLElement
const fileInput = (el: HTMLElement) => el.querySelector('input[type="file"]') as HTMLInputElement

describe('Tenancy agreement card', () => {
  it('shows the agreement and previews it before download', async () => {
    const user = userEvent.setup()
    show()
    const c = await card()
    expect(within(c).getByText('Lease 2026.pdf')).toBeInTheDocument()
    expect(within(c).getByText(/240 KB/)).toBeInTheDocument()
    await user.click(within(c).getByRole('button', { name: 'View' }))
    expect(await screen.findByTitle('Tenancy agreement PDF')).toBeInTheDocument()
    expect(mockedBlob).toHaveBeenCalledWith('/tenancies/7/agreement')
    expect(screen.getByRole('link', { name: 'Download PDF' })).toHaveAttribute('download', 'Lease 2026.pdf')
  })

  it('replaces the agreement with a new file', async () => {
    const user = userEvent.setup()
    show()
    const c = await card()
    const file = new File(['\x89PNG'], 'scan.png', { type: 'image/png' })
    await user.upload(fileInput(c), file)
    expect(await screen.findByText('Agreement replaced')).toBeInTheDocument()
    const call = mocked.mock.calls.find(([p, i]) => p === '/tenancies/7/agreement' && i?.method === 'PUT')!
    expect((call[1]!.body as FormData).get('file')).toBe(file)
  })

  it('shows why an upload failed', async () => {
    uploadFails = new ApiError(415, 'unsupported_file_type')
    const user = userEvent.setup()
    show()
    await user.upload(fileInput(await card()), new File(['x'], 'scan.png', { type: 'image/png' }))
    expect(await screen.findByText('Upload the agreement as a PDF, PNG or JPEG file.')).toBeInTheDocument()
  })

  it('removes the agreement after confirming', async () => {
    const user = userEvent.setup()
    show()
    await user.click(within(await card()).getByRole('button', { name: 'Remove' }))
    await user.click(await screen.findByRole('button', { name: 'Remove agreement' }))
    expect(await screen.findByText('Agreement removed')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/tenancies/7/agreement', { method: 'DELETE' })
  })

  it('offers an upload when none is attached, also on an ended tenancy', async () => {
    const user = userEvent.setup()
    show({ ...tenancy, status: 'ended', end_date: '2026-11-30', agreement: null })
    const c = await card()
    expect(within(c).getByText('No agreement attached.')).toBeInTheDocument()
    expect(within(c).queryByRole('button', { name: 'View' })).not.toBeInTheDocument()
    expect(within(c).getByRole('button', { name: 'Upload agreement' })).toBeInTheDocument()
    await user.upload(fileInput(c), new File(['%PDF'], 'lease.pdf', { type: 'application/pdf' }))
    expect(await screen.findByText('Agreement uploaded')).toBeInTheDocument()
  })
})

import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import { todayISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { EnrolTenantPage } from './EnrolTenantPage'
import { enrolPayload, type EnrolValues } from './enrol'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
let mode: 'prorated' | 'full' = 'prorated'
let agreementFails = false
const property = { id: 1, name: 'Elim Springs', location: null, water_rate_override: null, is_active: true, unit_count: 2, occupied_count: 1 }
const unit = { id: 10, property_id: 1, label: 'A1', unit_type: 'bedsitter', default_rent: '19000.00', water_meter_number: 'WM-7', is_active: true, occupied: false, tenant_name: null, tenancy_id: null, tenant_id: null }
const taken = { ...unit, id: 11, label: 'A2', occupied: true, tenant_name: 'Someone', tenancy_id: 3, tenant_id: 4 }

beforeEach(() => {
  mode = 'prorated'
  agreementFails = false
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/tenancies/7/agreement') {
      if (agreementFails) throw new ApiError(415, 'unsupported_file_type')
      return { filename: 'lease.pdf', content_type: 'application/pdf', size: 9, uploaded_at: '2026-12-07T10:00:00Z' }
    }
    if (path === '/tenants/enrol') return { tenant_id: 42, tenancy_id: 7, account_number: 'A1001', invoice_id: 9, invoice_number: 'INV1001KE', invitation_id: null }
    if (path === '/properties') return [property]
    if (path === '/properties/1/units') return [unit, taken]
    if (path === '/company') return { move_in_charge_mode: mode }
    if (path === '/billing-runs') return []
    return undefined
  })
})

function renderEnrol() {
  renderPage(
    <Routes>
      <Route path="/tenants/new" element={<EnrolTenantPage />} />
      <Route path="/tenants/:id" element={<p>Tenant detail page</p>} />
    </Routes>,
    '/tenants/new?property=1&unit=10',
  )
}

describe('EnrolTenantPage', () => {
  it('walks the steps and submits the enrol payload', async () => {
    const user = userEvent.setup()
    renderEnrol()
    await user.type(screen.getByLabelText(/full name/i), 'Steve Otieno')
    await user.type(screen.getByLabelText(/^phone/i), '0712 000 000')
    await user.click(screen.getByRole('button', { name: 'Next' }))

    // Step 2: the unit picked on the property page fills rent and deposit.
    await waitFor(() => expect(screen.getByLabelText(/monthly rent/i)).toHaveValue('19000.00'))
    expect(screen.getByLabelText(/^deposit/i)).toHaveValue('19000.00')
    await user.click(screen.getByRole('button', { name: /add charge/i }))
    await user.type(screen.getByRole('textbox', { name: 'Charge 1 monthly amount' }), '2000')
    await user.click(screen.getByRole('button', { name: 'Next' }))

    await user.type(await screen.findByLabelText(/opening water reading/i), '100')
    await user.click(screen.getByRole('button', { name: 'Next' }))

    expect(await screen.findByText('Move-in invoice (estimate)')).toBeInTheDocument()
    expect(screen.getByText('Estimated total')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Enrol tenant' }))

    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/tenants/enrol', {
        method: 'POST',
        json: {
          full_name: 'Steve Otieno',
          phone: '0712 000 000',
          unit_id: 10,
          start_date: todayISO(),
          monthly_rent: '19000.00',
          deposit_amount: '19000.00',
          charges: [{ category: 'internet', name: 'Internet', amount: '2000.00' }],
          opening_reading: '100.00',
          invite: false,
        },
      }),
    )
    const body = mocked.mock.calls.find(([p]) => p === '/tenants/enrol')![1]!.json as Record<string, unknown>
    expect(body).not.toHaveProperty('account_number')
    expect(body).not.toHaveProperty('email')
    expect(await screen.findByText('Tenant detail page')).toBeInTheDocument()
    expect(screen.getByText(/move-in invoice INV1001KE issued/i)).toBeInTheDocument()
    // no agreement chosen: nothing uploaded
    expect(mocked.mock.calls.some(([p]) => p === '/tenancies/7/agreement')).toBe(false)
  })

  async function toReview(user: ReturnType<typeof userEvent.setup>) {
    renderEnrol()
    await user.type(screen.getByLabelText(/full name/i), 'Steve Otieno')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(screen.getByLabelText(/monthly rent/i)).toHaveValue('19000.00'))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(await screen.findByRole('button', { name: 'Next' }))
    await screen.findByText('Move-in invoice (estimate)')
  }

  const lease = () => new File(['%PDF-1.7 x'], 'lease.pdf', { type: 'application/pdf' })
  const fileInput = () => document.querySelector('input[type="file"]') as HTMLInputElement

  it('uploads the chosen agreement after enrolling', async () => {
    const user = userEvent.setup()
    await toReview(user)
    expect(screen.getByText('Tenancy agreement')).toBeInTheDocument()
    const file = lease()
    await user.upload(fileInput(), file)
    await user.click(screen.getByRole('button', { name: 'Enrol tenant' }))
    expect(await screen.findByText('Tenant detail page')).toBeInTheDocument()
    const call = mocked.mock.calls.find(([p]) => p === '/tenancies/7/agreement')!
    expect(call[1]!.method).toBe('PUT')
    expect((call[1]!.body as FormData).get('file')).toBe(file)
    const order = mocked.mock.calls.map(([p]) => p)
    expect(order.indexOf('/tenants/enrol')).toBeLessThan(order.indexOf('/tenancies/7/agreement'))
    expect(screen.getByText(/agreement attached/i)).toBeInTheDocument()
  })

  it('keeps the enrolment and warns when the agreement upload fails', async () => {
    agreementFails = true
    const user = userEvent.setup()
    await toReview(user)
    await user.upload(fileInput(), lease())
    await user.click(screen.getByRole('button', { name: 'Enrol tenant' }))
    expect(await screen.findByText('Tenant detail page')).toBeInTheDocument()
    expect(screen.getByText('Tenant enrolled, but the agreement was not uploaded — add it from the tenancy page.')).toBeInTheDocument()
  })

  it('refuses an agreement over 10 MB before enrolling', async () => {
    const user = userEvent.setup()
    await toReview(user)
    const big = new File(['x'], 'big.pdf', { type: 'application/pdf' })
    Object.defineProperty(big, 'size', { value: 10 * 1024 * 1024 + 1 })
    await user.upload(fileInput(), big)
    expect(await screen.findByText('The agreement is too large. The limit is 10 MB.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Enrol tenant' }))
    await new Promise((r) => setTimeout(r, 50))
    expect(mocked.mock.calls.some(([p]) => p === '/tenants/enrol')).toBe(false)
  })

  it('does not leave step 1 without a name', async () => {
    renderEnrol()
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText('Full name is required')).toBeInTheDocument()
    expect(screen.queryByLabelText(/monthly rent/i)).not.toBeInTheDocument()
  })

  it('keeps a cleared rent cleared instead of refilling it', async () => {
    const user = userEvent.setup()
    renderEnrol()
    await user.type(screen.getByLabelText(/full name/i), 'Steve Otieno')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    const rent = screen.getByLabelText(/monthly rent/i)
    await waitFor(() => expect(rent).toHaveValue('19000.00'))
    await user.clear(rent)
    await new Promise((r) => setTimeout(r, 50))
    expect(rent).toHaveValue('')
    await user.type(rent, '17500')
    expect(rent).toHaveValue('17500')
  })

  it("estimates the full first month when the company's move-in mode is full", async () => {
    mode = 'full'
    const user = userEvent.setup()
    renderEnrol()
    await user.type(screen.getByLabelText(/full name/i), 'Steve Otieno')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(screen.getByLabelText(/monthly rent/i)).toHaveValue('19000.00'))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(await screen.findByRole('button', { name: 'Next' }))
    expect(await screen.findByText(/bills the full first month/i)).toBeInTheDocument()
    const month = new Date(`${todayISO()}T00:00:00`).toLocaleString('en-GB', { month: 'long', year: 'numeric' })
    expect(screen.getByText(`Rent ${month}`)).toBeInTheDocument() // no pro-rating suffix
    expect(screen.getByText('KSh 38,000.00')).toBeInTheDocument() // deposit + full rent
  })
})

describe('enrolPayload', () => {
  const values: EnrolValues = {
    title: '', full_name: ' Ann ', email: '  ', phone: '', id_number: '', emergency_name: '', emergency_phone: '', vehicles: [],
    property_id: '1', unit_id: '10', start_date: '2026-12-05', monthly_rent: '19000', deposit_amount: '',
    account_number: ' a77 ', charges: [], opening_reading: '', invite: true,
  }

  it('drops the invite when the email is blank', () => {
    expect(enrolPayload(values)).toEqual({
      full_name: 'Ann', unit_id: 10, start_date: '2026-12-05', monthly_rent: '19000.00', deposit_amount: '0.00',
      account_number: 'A77', charges: [], invite: false,
    })
    expect(enrolPayload({ ...values, email: 'ann@example.com' })).toMatchObject({ email: 'ann@example.com', invite: true })
  })
})

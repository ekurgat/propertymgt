import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { PlatformBilling } from '../../api/types'
import { renderPage } from '../../test/render'
import { PlatformBillingPage } from './PlatformBillingPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
const mocked = vi.mocked(api)
const blob = vi.mocked(apiBlob)

const DATA: PlatformBilling = {
  as_at: '2026-12-12',
  companies: [
    { company_id: 1, company_name: 'Kilima Homes', company_status: 'active', onboarding_fee: '5000.00', rate_1_10: '500.00', rate_11_20: '400.00', rate_21_plus: '300.00', invoice_day: 10, billing_enabled: true, units: 14, unit_rate: '400.00', monthly: '5600.00', custom: false, onboarding_billed: true, outstanding: '10600.00' },
  ],
  invoices: [
    { id: 7, company_id: 1, company_name: 'Kilima Homes', number: 'TMS00007', period: '2026-12-01', unit_count: 14, unit_rate: '400.00', subscription: '5600.00', onboarding_fee: '5000.00', total: '10600.00', status: 'sent', issued_on: '2026-12-10', due_on: '2026-12-17', paid_on: null, paid_method: null, paid_reference: null, void_reason: null, read: false, email_subject: 'TenMS invoice TMS00007 for December 2026', email_body: 'Hello Kilima Homes,\n\nTotal due: KSh 10,600.00' },
  ],
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => (path === '/platform/billing' ? DATA : { raised: 2 }) as never)
})

describe('PlatformBillingPage', () => {
  it('shows each company\'s charges on the Charges tab', async () => {
    renderPage(<PlatformBillingPage />)
    const plans = within(await screen.findByRole('table', { name: 'Company charges' }))
    expect(plans.getByText('Kilima Homes')).toBeInTheDocument()
    expect(plans.getByText('5,600.00')).toBeInTheDocument()
    expect(plans.getByText('10th')).toBeInTheDocument()
    expect(screen.getByText('Monthly subscriptions')).toBeInTheDocument()
    expect(screen.queryByRole('table', { name: 'Platform invoices' })).not.toBeInTheDocument()
  })

  it('shows the invoices sent on the Invoices tab', async () => {
    const user = userEvent.setup()
    renderPage(<PlatformBillingPage />)
    await user.click(await screen.findByRole('tab', { name: 'Invoices' }))
    const invoices = within(await screen.findByRole('table', { name: 'Platform invoices' }))
    expect(invoices.getByText('TMS00007')).toBeInTheDocument()
    expect(invoices.getByText('Unpaid')).toBeInTheDocument()
    expect(screen.getByText('1 invoice, 0 overdue')).toBeInTheDocument()
    expect(screen.queryByRole('table', { name: 'Company charges' })).not.toBeInTheDocument()
    blob.mockResolvedValue({ blob: new Blob(['%PDF-1.4'], { type: 'application/pdf' }), filename: 'Invoice-TMS00007.pdf' })
    URL.createObjectURL = vi.fn(() => 'blob:invoice')
    URL.revokeObjectURL = vi.fn()
    await user.click(screen.getByRole('button', { name: 'View invoice TMS00007' }))
    expect(await screen.findByRole('dialog', { name: 'Invoice TMS00007' })).toBeInTheDocument()
    expect(blob).toHaveBeenCalledWith('/platform/billing/invoices/7/pdf')
  })

  it('shows the email that carried an invoice', async () => {
    const user = userEvent.setup()
    renderPage(<PlatformBillingPage />, '/platform/billing?tab=invoices')
    await user.click(await screen.findByRole('button', { name: 'View email for TMS00007' }))
    expect(await screen.findByText('TenMS invoice TMS00007 for December 2026')).toBeInTheDocument()
    expect(screen.getByText(/Total due: KSh 10,600.00/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Invoice-TMS00007.pdf' })).toBeInTheDocument()
  })

  it('saves a company\'s charges', async () => {
    const user = userEvent.setup()
    renderPage(<PlatformBillingPage />)
    await user.click(await screen.findByRole('button', { name: 'Edit charges for Kilima Homes' }))
    const day = await screen.findByLabelText(/Invoice day/)
    await user.clear(day)
    await user.type(day, '5')
    await user.click(screen.getByRole('button', { name: 'Save charges' }))
    expect(mocked).toHaveBeenCalledWith('/platform/billing/plans/1', {
      method: 'PUT',
      json: { onboarding_fee: '5000', rate_1_10: '500', rate_11_20: '400', rate_21_plus: '300', invoice_day: 5, billing_enabled: true },
    })
  })

  it('sends the due invoices and marks one paid', async () => {
    const user = userEvent.setup()
    renderPage(<PlatformBillingPage />, '/platform/billing?tab=invoices')
    await user.click(await screen.findByRole('button', { name: 'Send due invoices' }))
    expect(mocked).toHaveBeenCalledWith('/platform/billing/run', { method: 'POST' })
    expect(await screen.findByText('2 invoices sent')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Mark TMS00007 paid' }))
    await user.type(await screen.findByLabelText('Reference'), 'QWE123')
    await user.click(screen.getByRole('button', { name: 'Mark paid' }))
    const call = mocked.mock.calls.find(([p]) => p === '/platform/billing/invoices/7/pay')
    expect(call?.[1]).toMatchObject({ method: 'POST', json: { method: 'M-Pesa', reference: 'QWE123' } })
  })
})

import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { PortalOverview } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { invoiceRow, portalPayment, tenancy } from './fixtures'
import { PortalOverviewPage } from './PortalOverviewPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe('tenant') }) }))

const mocked = vi.mocked(api)
const overview = (over: Partial<PortalOverview> = {}): PortalOverview => ({
  tenant: { id: 3, title: 'Mr', full_name: 'Steve Otieno', email: 'steve@example.com', phone: '0712 000 111', id_number: '12345678', emergency_name: 'Jane', emergency_phone: '0722 000 222' },
  company: { name: 'Elim Homes', email: 'office@elim.example', phone: '0700 000 000', paybill: '247247', token_paybill: null, has_logo: false },
  tenancies: [tenancy],
  balance: '2800.00',
  open_invoices: [invoiceRow()],
  recent_payments: [portalPayment()],
  ...over,
})

let data = overview()
beforeEach(() => {
  // "Next due" vs "Overdue since" depends on today (Nairobi): pin it before the fixture's due date
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-01T09:00:00+03:00'))
  data = overview()
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/portal/overview') return data
    throw new Error(`unexpected ${path}`)
  })
})

afterEach(() => {
  vi.useRealTimers()
})

const stat = (label: string) => screen.getByText(label, { selector: 'p' }).closest('.tenms-stat')!

describe('PortalOverviewPage', () => {
  it('shows the welcome, balance, tenancy and PayBill details, and copies the account number', async () => {
    const user = userEvent.setup()
    renderPage(<PortalOverviewPage />)
    expect(await screen.findByRole('heading', { name: 'Welcome, Steve' })).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/portal/overview')
    expect(stat('Balance')).toHaveTextContent('KSh 2,800.00')
    expect(stat('Open invoices')).toHaveTextContent('1')
    expect(stat('Open invoices')).toHaveTextContent('Next due 6 Dec 2026')
    expect(stat('Tenancies')).toHaveTextContent('1')

    const card = screen.getByRole('heading', { name: 'A1, Elim Springs' }).closest('section')!
    expect(within(card).getByText('A1001')).toBeInTheDocument()
    expect(within(card).getByText('247247')).toBeInTheDocument()
    expect(within(card).getByText('KSh 19,000.00')).toBeInTheDocument()
    expect(within(card).getByText('1 Oct 2026')).toBeInTheDocument()

    await user.click(within(card).getByRole('button', { name: 'Copy account number' }))
    expect(await navigator.clipboard.readText()).toBe('A1001')
    expect(await within(card).findByRole('button', { name: 'account number copied' })).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Copy PayBill number' }))
    expect(await navigator.clipboard.readText()).toBe('247247')

    expect(screen.getByRole('link', { name: 'INV1005KE' })).toHaveAttribute('href', '/portal/invoices?invoice=30')
    expect(screen.getByText('SLK4ABC123')).toBeInTheDocument()
    expect(screen.getByText('12345678')).toBeInTheDocument()
  })

  it('says an unpaid invoice is overdue once its due date has passed', async () => {
    vi.setSystemTime(new Date('2026-12-08T09:00:00+03:00'))
    renderPage(<PortalOverviewPage />)
    expect(await screen.findByText('Overdue since 6 Dec 2026')).toBeInTheDocument()
  })

  it('a credit balance prints CR', async () => {
    data = overview({ balance: '-500.00' })
    renderPage(<PortalOverviewPage />)
    await screen.findByRole('heading', { name: 'Welcome, Steve' })
    expect(stat('Balance')).toHaveTextContent('KSh 500.00 CR')
  })

  it('a new tenant without a tenancy, invoices or payments sees empty states', async () => {
    data = overview({ tenancies: [], balance: '0.00', open_invoices: [], recent_payments: [] })
    renderPage(<PortalOverviewPage />)
    expect(await screen.findByText('No tenancy yet')).toBeInTheDocument()
    expect(screen.getByText('No open invoices')).toBeInTheDocument()
    expect(screen.getByText('No payments yet')).toBeInTheDocument()
    expect(stat('Balance')).toHaveTextContent('Nothing owed right now')
  })

  it('previews the statement of account PDF', async () => {
    const user = userEvent.setup()
    vi.mocked(apiBlob).mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'statement.pdf' })
    const createObjectURL = vi.fn(() => 'blob:portal-statement')
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }))
    renderPage(<PortalOverviewPage />, '/portal')
    await user.click(await screen.findByRole('button', { name: 'Statement (PDF)' }))
    expect(await screen.findByTitle('Statement of account PDF')).toHaveAttribute('src', 'blob:portal-statement')
    expect(apiBlob).toHaveBeenCalledWith('/portal/statement?format=pdf')
    vi.unstubAllGlobals()
  })

  it('no active tenancy: no statement button', async () => {
    data = overview({ tenancies: [] })
    renderPage(<PortalOverviewPage />, '/portal')
    expect(await screen.findByText('No tenancy yet')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Statement (PDF)' })).not.toBeInTheDocument()
  })
})

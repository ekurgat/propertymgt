import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api } from '../../api/client'
import { todayISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { payment, statement, tenantItem, unmatched } from './fixtures'
import { PaymentsPage } from './PaymentsPage'
import { StatementPage } from './StatementPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
let committed = false

beforeEach(() => {
  committed = false
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/payments' && init?.method === 'POST') return payment({ source: 'manual' })
    if (path === '/payments?status=unmatched') return [unmatched]
    if (path === '/payments') return [payment(), unmatched]
    if (path.startsWith('/tenants?')) return [tenantItem, { ...tenantItem, id: 8, tenancy_id: null, full_name: 'No Tenancy' }]
    if (path === '/payments/51/assign') return { ...unmatched, status: 'matched', tenant_name: 'Mary Wanjiru' }
    if (path === '/payments/50/reverse') return payment({ status: 'reversed' })
    if (path === '/statements') return statement
    if (path === '/statements/12') return committed ? { ...statement, status: 'committed' } : statement
    if (path === '/statements/12/commit') {
      committed = true
      return { ...statement, status: 'committed', committed_at: '2026-12-05T08:05:00+03:00' }
    }
    throw new Error(`unexpected ${path}`)
  })
})

const renderPayments = (path = '/payments') =>
  renderPage(
    <Routes>
      <Route path="/payments" element={<PaymentsPage />} />
      <Route path="/payments/statements/:id" element={<StatementPage />} />
    </Routes>,
    path,
  )

async function pickTenant(user: ReturnType<typeof userEvent.setup>, dialog: HTMLElement) {
  await user.type(within(dialog).getByRole('combobox', { name: /tenant/i }), 'mary')
  await waitFor(() => expect(mocked).toHaveBeenCalledWith('/tenants?status=all&q=mary'))
  // tenants without a tenancy are not offered
  expect(screen.queryByRole('option', { name: /No Tenancy/, hidden: true })).not.toBeInTheDocument()
  await user.click(await screen.findByRole('option', { name: /Mary Wanjiru/, hidden: true }))
}

describe('PaymentsPage', () => {
  it('records a payment with the right payload and blocks an amount of zero', async () => {
    const user = userEvent.setup()
    renderPayments()
    await user.click(await screen.findByRole('button', { name: 'Record payment' }))
    const dialog = await screen.findByRole('dialog', { name: 'Record payment' })
    await pickTenant(user, dialog)
    const amount = within(dialog).getByRole('textbox', { name: /amount/i })
    await user.type(amount, '0')
    await user.click(within(dialog).getByRole('button', { name: 'Record payment' }))
    expect(await within(dialog).findByText('Enter an amount greater than zero')).toBeInTheDocument()
    expect(within(dialog).getByText('Enter the M-Pesa receipt number')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/payments', expect.objectContaining({ method: 'POST' }))

    await user.clear(amount)
    await user.type(amount, '19,000.5')
    await user.type(within(dialog).getByRole('textbox', { name: /reference/i }), ' SLK4H7XQ2P ')
    await user.click(within(dialog).getByRole('button', { name: 'Record payment' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payments', expect.objectContaining({ method: 'POST' })))
    const body = mocked.mock.calls.find(([p, i]) => p === '/payments' && i?.method === 'POST')![1]!.json as Record<string, unknown>
    expect(body).toMatchObject({ tenancy_id: 31, amount: '19000.50', method: 'mpesa', reference: 'SLK4H7XQ2P' })
    expect(body.paid_at).toMatch(new RegExp(`^${todayISO()}T\\d\\d:\\d\\d:\\d\\d$`))
    expect(await screen.findByText(/KSh 19,000.00 recorded for Mary Wanjiru/)).toBeInTheDocument()
  })

  it.each([
    ['duplicate_reference', 409, 'A payment with this reference has already been recorded.', /reference/i],
    ['paid_at_in_future', 422, 'The payment date cannot be in the future.', /date paid/i],
  ])('shows %s on its field', async (code, status, message, field) => {
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (path === '/payments' && init?.method === 'POST') throw new ApiError(status, code)
      if (path.startsWith('/payments')) return []
      if (path.startsWith('/tenants?')) return [tenantItem]
      throw new Error(`unexpected ${path}`)
    })
    const user = userEvent.setup()
    renderPayments()
    await user.click(await screen.findByRole('button', { name: 'Record payment' }))
    const dialog = await screen.findByRole('dialog', { name: 'Record payment' })
    await pickTenant(user, dialog)
    await user.type(within(dialog).getByRole('textbox', { name: /amount/i }), '100')
    await user.type(within(dialog).getByRole('textbox', { name: /reference/i }), 'SLK1')
    await user.click(within(dialog).getByRole('button', { name: 'Record payment' }))
    const input = within(dialog).getByRole('textbox', { name: field })
    await waitFor(() => expect(input).toHaveAccessibleDescription(expect.stringContaining(message)))
    expect(input).toHaveAttribute('aria-invalid', 'true')
  })

  it('searches tenants only after two characters', async () => {
    const user = userEvent.setup()
    renderPayments()
    await user.click(await screen.findByRole('button', { name: 'Record payment' }))
    const dialog = await screen.findByRole('dialog', { name: 'Record payment' })
    await user.type(within(dialog).getByRole('combobox', { name: /tenant/i }), 'm')
    expect(await screen.findByText(/Type at least 2 letters/)).toBeInTheDocument()
    expect(mocked.mock.calls.some(([p]) => p.startsWith('/tenants'))).toBe(false)
    await user.type(within(dialog).getByRole('combobox', { name: /tenant/i }), 'a')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/tenants?status=all&q=ma'))
  })

  it('shows an upload error such as a file over 5 MB in the upload dialog', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/statements') throw new ApiError(413, 'file_too_large')
      if (path.startsWith('/payments')) return []
      throw new Error(`unexpected ${path}`)
    })
    const user = userEvent.setup()
    renderPayments()
    await user.click(await screen.findByRole('button', { name: 'Upload statement' }))
    const dialog = await screen.findByRole('dialog', { name: 'Upload M-Pesa statement' })
    await user.upload(dialog.querySelector('input[type="file"]') as HTMLInputElement, new File(['x'], 'big.xlsx'))
    await user.click(within(dialog).getByRole('button', { name: 'Preview' }))
    expect(await within(dialog).findByText('The file is too large. The limit is 5 MB.')).toBeInTheDocument()
  })

  it('assigns a suspense payment to the picked tenancy', async () => {
    const user = userEvent.setup()
    renderPayments('/payments?tab=suspense')
    await user.click(await screen.findByRole('button', { name: 'Assign SLM9P2RT4K' }))
    const dialog = await screen.findByRole('dialog', { name: 'Assign payment' })
    expect(dialog).toHaveTextContent('B9999')
    await pickTenant(user, dialog)
    await user.click(within(dialog).getByRole('button', { name: 'Assign' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payments/51/assign', { method: 'POST', json: { tenancy_id: 31 } }))
  })

  it('reverses only matched payments, and requires a reason', async () => {
    const user = userEvent.setup()
    renderPayments()
    expect(await screen.findByRole('button', { name: 'Reverse SLK4H7XQ2P' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Reverse SLM9P2RT4K' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'INV1042KE' })).toHaveAttribute('href', '/invoices/90')
    expect(screen.getByRole('link', { name: 'Mary Wanjiru' })).toHaveAttribute('href', '/tenants/7')

    await user.click(screen.getByRole('button', { name: 'Reverse SLK4H7XQ2P' }))
    const dialog = await screen.findByRole('dialog', { name: 'Reverse payment' })
    await user.click(within(dialog).getByRole('button', { name: 'Reverse payment' }))
    expect(await within(dialog).findByText('Say why the payment is being reversed')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/payments/50/reverse', expect.anything())
    await user.type(within(dialog).getByRole('textbox', { name: /reason/i }), 'Cheque bounced')
    await user.click(within(dialog).getByRole('button', { name: 'Reverse payment' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payments/50/reverse', { method: 'POST', json: { reason: 'Cheque bounced' } }))
  })

  it('uploads a statement, previews the counts and commits after confirmation', async () => {
    const user = userEvent.setup()
    renderPayments()
    await user.click(await screen.findByRole('button', { name: 'Upload statement' }))
    const dialog = await screen.findByRole('dialog', { name: 'Upload M-Pesa statement' })
    const file = new File(['Receipt No.,Completion Time\n'], 'paybill-nov.csv', { type: 'text/csv' })
    await user.upload(dialog.querySelector('input[type="file"]') as HTMLInputElement, file)
    await user.click(within(dialog).getByRole('button', { name: 'Preview' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/statements', expect.objectContaining({ method: 'POST' })))
    const body = mocked.mock.calls.find(([p]) => p === '/statements')![1]!.body as FormData
    expect((body.get('file') as File).name).toBe('paybill-nov.csv')

    expect(await screen.findByRole('heading', { name: 'Check statement' })).toBeInTheDocument()
    const stat = (label: string) => screen.getAllByText(label).map((e) => e.closest('.tenms-stat')).find(Boolean)!
    expect(stat('Matched')).toHaveTextContent('2')
    expect(stat('Unmatched')).toHaveTextContent('1')
    expect(stat('Duplicates')).toHaveTextContent('1')
    expect(stat('Invalid')).toHaveTextContent('0')
    expect(screen.getByText('Reference already recorded')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Import payments' }))
    expect(await screen.findByText(/2 payments will be posted to tenant statements/)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/statements/12/commit', expect.anything())
    await user.click(screen.getByRole('button', { name: 'Import 3 payments' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/statements/12/commit', { method: 'POST' }))
    expect(await screen.findByRole('heading', { name: 'Statement imported' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Assign suspense payments' })).toHaveAttribute('href', '/payments?tab=suspense')
  })

  it('opens the record dialog when arriving with ?record=1 (the dashboard link)', async () => {
    renderPayments('/payments?record=1')
    expect(await screen.findByRole('dialog', { name: 'Record payment' })).toBeInTheDocument()
  })

  it('shows the suggested owner of a suspense payment', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/payments?status=unmatched')
        return [
          {
            ...unmatched,
            suggested_match: { tenant_id: 7, tenant_name: 'Mary Wanjiru', account_number: 'A1001', unit_label: 'B2', invoice_id: 90, invoice_number: 'INV1042KE', reason: 'one digit off' },
          },
        ]
      throw new Error(`unexpected ${path}`)
    })
    renderPayments('/payments?tab=suspense')
    const table = await screen.findByRole('table', { name: 'Suspense payments' })
    expect(within(table).getByText('Suggested: A1001 · Mary Wanjiru (one digit off)')).toBeInTheDocument()
  })
})

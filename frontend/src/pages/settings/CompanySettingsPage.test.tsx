import { QueryClient } from '@tanstack/react-query'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { MembershipRole } from '../../api/types'
import { api } from '../../api/client'
import { ordinal } from '../../format'
import { friendlyError } from '../auth/errors'
import { makeMe, renderPage } from '../../test/render'
import { CompanySettingsPage } from './CompanySettingsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
let role: MembershipRole = 'company_staff'
let hr = false
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe(role, false, hr) }) }))

const mocked = vi.mocked(api)
const company = {
  id: 5, status: 'active', name: 'Co', email: null, phone: null, po_box: null, address: null,
  paybill: null, token_paybill: null, water_rate: '150.00', billing_day: 1, due_day: 5, move_in_charge_mode: 'prorated',
  invoice_number_format: 'INV{n}KE', account_number_format: 'A{n}',
  late_penalty_rate: null, late_penalty_since: null, late_penalty_grace_days: 3,
}

beforeEach(() => {
  hr = false
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => (path === '/company' ? company : undefined))
  globalThis.fetch = vi.fn().mockResolvedValue(new Response(null, { status: 404 }))
  URL.createObjectURL = vi.fn()
})

describe('CompanySettingsPage', () => {
  it('staff sees read-only form', async () => {
    role = 'company_staff'
    renderPage(<CompanySettingsPage />)
    const name = await screen.findByLabelText(/company name/i)
    expect(name).toBeDisabled()
    expect(screen.getByLabelText(/billing day/i)).toBeDisabled()
    expect(screen.queryByRole('button', { name: /save/i })).not.toBeInTheDocument()
  })

  it('billing day above 28 shows error and does not submit', async () => {
    role = 'company_admin'
    renderPage(<CompanySettingsPage />)
    const day = await screen.findByLabelText(/billing day/i)
    await userEvent.clear(day)
    await userEvent.type(day, '30')
    await userEvent.click(screen.getByRole('button', { name: /save/i }))
    expect(await screen.findByText(/between 1 and 28/i)).toBeInTheDocument()
    await waitFor(() => expect(mocked).not.toHaveBeenCalledWith('/company', expect.objectContaining({ method: 'PUT' })))
  })

  it('submits the paybills and number formats, and checks the {n} placeholder', async () => {
    role = 'company_admin'
    const user = userEvent.setup()
    renderPage(<CompanySettingsPage />)
    const invoiceFmt = await screen.findByLabelText(/invoice number format/i)
    expect(invoiceFmt).toHaveValue('INV{n}KE')
    expect(screen.getByText('Prints like INV1001KE')).toBeInTheDocument()

    const accountFmt = screen.getByLabelText(/account number format/i)
    await user.clear(accountFmt)
    await user.type(accountFmt, 'ACC')
    await user.click(screen.getByRole('button', { name: /save/i }))
    expect(await screen.findByText(/Include \{n\} exactly once/)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/company', expect.objectContaining({ method: 'PUT' }))

    await user.type(accountFmt, '-{{n}')
    await user.clear(invoiceFmt)
    await user.type(invoiceFmt, ' INV/{{n}/KE ')
    await user.type(screen.getByLabelText(/^paybill/i), '400200')
    await user.type(screen.getByLabelText(/token paybill/i), '888880')
    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/company', {
        method: 'PUT',
        json: expect.objectContaining({
          paybill: '400200', token_paybill: '888880', invoice_number_format: 'INV/{n}/KE', account_number_format: 'ACC-{n}',
        }),
      }),
    )
  })

  it('turning the penalty on sends the rate, off sends null', async () => {
    role = 'company_admin'
    const user = userEvent.setup()
    renderPage(<CompanySettingsPage />)
    const sw = await screen.findByRole('switch', { name: /charge a late payment penalty/i })
    expect(screen.queryByLabelText(/penalty rate/i)).not.toBeInTheDocument()
    await user.click(sw)
    expect(screen.getByText(/rent still unpaid at the end of the due day \(the 5th\)/)).toBeInTheDocument()
    expect(screen.getByText(/Only months due on or after the day you switch this on are charged\./)).toBeInTheDocument()
    expect(screen.queryByText(/Charging since/)).not.toBeInTheDocument()
    await user.type(screen.getByLabelText(/penalty rate/i), '10')
    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/company', {
        method: 'PUT',
        json: expect.objectContaining({ late_penalty_rate: '10.00' }),
      }),
    )
    await user.click(sw)
    mocked.mockClear()
    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/company', {
        method: 'PUT',
        json: expect.objectContaining({ late_penalty_rate: null }),
      }),
    )
  })

  it('shows since when the penalty has been charged', async () => {
    role = 'company_admin'
    mocked.mockImplementation(async (path: string) =>
      path === '/company' ? { ...company, late_penalty_rate: '10.00', late_penalty_since: '2026-10-01' } : undefined,
    )
    renderPage(<CompanySettingsPage />)
    expect(await screen.findByText('Charging since 1 Oct 2026')).toBeInTheDocument()
    expect(screen.getByLabelText(/penalty rate/i)).toHaveValue('10.00')
  })

  it('sends the grace days and shows when charging happens', async () => {
    role = 'company_admin'
    const user = userEvent.setup()
    renderPage(<CompanySettingsPage />)
    await user.click(await screen.findByRole('switch', { name: /charge a late payment penalty/i }))
    const grace = screen.getByLabelText(/days to wait before charging/i)
    expect(grace).toHaveValue('3')
    expect(screen.getByText(/charged on the 9th/)).toBeInTheDocument()
    await user.clear(grace)
    await user.type(grace, '0')
    expect(screen.getByText(/charged on the 6th/)).toBeInTheDocument()
    await user.type(screen.getByLabelText(/penalty rate/i), '10')
    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/company', {
        method: 'PUT',
        json: expect.objectContaining({ late_penalty_rate: '10.00', late_penalty_grace_days: 0 }),
      }),
    )
  })

  describe('opening cash balance', () => {
    const withOpening = { ...company, opening_cash_balance: '100000.00', opening_cash_date: '2026-12-01' }
    beforeEach(() => {
      role = 'company_admin'
      mocked.mockImplementation(async (path: string) => (path === '/company' ? withOpening : undefined))
    })

    it('shows the saved pair and sends both fields when saving', async () => {
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      const balance = await screen.findByLabelText(/opening cash balance/i)
      expect(balance).toHaveValue('100000.00')
      expect(screen.getByLabelText(/at the start of/i)).toHaveValue('1 Dec 2026')
      expect(screen.getByText("Cash in hand and at the bank at the start of this day, before that day's receipts and payments.")).toBeInTheDocument()
      expect(screen.queryByLabelText(/as at/i)).not.toBeInTheDocument()
      await user.clear(balance)
      await user.type(balance, '250,000')
      await user.click(screen.getByRole('button', { name: /save/i }))
      await waitFor(() =>
        expect(mocked).toHaveBeenCalledWith('/company', {
          method: 'PUT',
          json: expect.objectContaining({ opening_cash_balance: '250000.00', opening_cash_date: '2026-12-01' }),
        }),
      )
    })

    it('clearing both fields sends nulls', async () => {
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      await user.clear(await screen.findByLabelText(/opening cash balance/i))
      await user.clear(screen.getByLabelText(/at the start of/i))
      await user.click(screen.getByRole('button', { name: /save/i }))
      await waitFor(() =>
        expect(mocked).toHaveBeenCalledWith('/company', {
          method: 'PUT',
          json: expect.objectContaining({ opening_cash_balance: null, opening_cash_date: null }),
        }),
      )
    })

    it('one without the other shows "Enter both the balance and its date" and does not submit', async () => {
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      await user.clear(await screen.findByLabelText(/opening cash balance/i))
      await user.click(screen.getByRole('button', { name: /save/i }))
      expect(await screen.findAllByText('Enter both the balance and its date')).not.toHaveLength(0)
      expect(mocked).not.toHaveBeenCalledWith('/company', expect.objectContaining({ method: 'PUT' }))
    })

    it('accepts a negative (overdrawn) balance', async () => {
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      const balance = await screen.findByLabelText(/opening cash balance/i)
      await user.clear(balance)
      await user.type(balance, '-2,500.5')
      await user.click(screen.getByRole('button', { name: /save/i }))
      await waitFor(() =>
        expect(mocked).toHaveBeenCalledWith('/company', {
          method: 'PUT',
          json: expect.objectContaining({ opening_cash_balance: '-2500.50' }),
        }),
      )
    })

    it('saving refreshes the cached reports', async () => {
      const spy = vi.spyOn(QueryClient.prototype, 'invalidateQueries')
      mocked.mockImplementation(async (path: string) => (path === '/company' ? withOpening : undefined))
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      await screen.findByLabelText(/opening cash balance/i)
      await user.click(screen.getByRole('button', { name: /save/i }))
      await waitFor(() => expect(spy).toHaveBeenCalledWith({ queryKey: ['reports'] }))
      spy.mockRestore()
    })

    it('the server code opening_cash_incomplete has the same sentence', async () => {
      expect(friendlyError({ code: 'opening_cash_incomplete' })).toBe('Enter both the balance and its date')
    })
  })

  describe('statutory numbers', () => {
    beforeEach(() => {
      role = 'company_admin'
    })

    it('saves statutory numbers', async () => {
      hr = true
      mocked.mockImplementation(async (path: string) => (path === '/company' ? { ...company, kra_pin: 'P051234567Q', nssf_employer_number: null, sha_employer_code: null } : undefined))
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      const pin = await screen.findByLabelText(/kra pin/i)
      expect(pin).toHaveValue('P051234567Q')
      await user.clear(pin)
      await user.type(pin, 'a123456789z')
      await user.type(screen.getByLabelText(/nssf employer number/i), '12345')
      await user.type(screen.getByLabelText(/sha employer code/i), 'SHA-9')
      await user.click(screen.getByRole('button', { name: /save/i }))
      await waitFor(() =>
        expect(mocked).toHaveBeenCalledWith('/company', {
          method: 'PUT',
          json: expect.objectContaining({ kra_pin: 'A123456789Z', nssf_employer_number: '12345', sha_employer_code: 'SHA-9' }),
        }),
      )
    })

    it('says where the statutory numbers are printed', async () => {
      hr = true
      mocked.mockImplementation(async (path: string) => (path === '/company' ? company : undefined))
      renderPage(<CompanySettingsPage />)
      expect(await screen.findByText('Printed on the monthly returns summary and on P9s. They are not written into the upload files.')).toBeInTheDocument()
    })

    it('shows an invalid KRA PIN on the field', async () => {
      hr = true
      const { ApiError } = await import('../../api/client')
      mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
        if (path === '/company' && init?.method === 'PUT') throw new ApiError(422, 'invalid_kra_pin')
        return path === '/company' ? company : undefined
      })
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      await user.type(await screen.findByLabelText(/kra pin/i), 'bad')
      await user.click(screen.getByRole('button', { name: /save/i }))
      expect(await screen.findByText('The KRA PIN must be 11 characters, like A123456789Z.')).toBeInTheDocument()
    })

    it('leaves the statutory numbers out of the save when HR is off', async () => {
      mocked.mockImplementation(async (path: string) => (path === '/company' ? { ...company, kra_pin: 'P051234567Q', nssf_employer_number: '1', sha_employer_code: 'S' } : undefined))
      const user = userEvent.setup()
      renderPage(<CompanySettingsPage />)
      await screen.findByLabelText(/company name/i)
      await user.click(screen.getByRole('button', { name: /save/i }))
      await waitFor(() => expect(mocked).toHaveBeenCalledWith('/company', expect.objectContaining({ method: 'PUT' })))
      const put = mocked.mock.calls.find((c) => c[0] === '/company' && (c[1] as { method?: string } | undefined)?.method === 'PUT')!
      const json = (put[1] as { json: Record<string, unknown> }).json
      for (const k of ['kra_pin', 'nssf_employer_number', 'sha_employer_code']) expect(json).not.toHaveProperty(k)
    })

    it('hides the group when HR is off', async () => {
      renderPage(<CompanySettingsPage />)
      await screen.findByLabelText(/company name/i)
      expect(screen.queryByLabelText(/kra pin/i)).not.toBeInTheDocument()
    })
  })

  it('ordinal gives 1st, 2nd, 3rd, 11th, 21st', () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 28].map(ordinal)).toEqual([
      '1st', '2nd', '3rd', '4th', '11th', '12th', '13th', '21st', '22nd', '23rd', '28th',
    ])
  })
})

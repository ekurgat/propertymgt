import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ImportRow, MembershipRole, PortfolioImport, PortfolioImportItem } from '../../api/types'
import { api } from '../../api/client'
import { makeMe, renderPage } from '../../test/render'
import { ImportPage } from './ImportPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
let role: MembershipRole = 'company_admin'
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe(role) }) }))

const mocked = vi.mocked(api)

const data = (over: Record<string, string | null> = {}): Record<string, string | null> => ({
  property: 'Elim Springs', unit: 'A1', unit_type: 'studio', tenant_name: 'Steve Otieno', email: 'steve@x.com',
  start_date: '2025-03-01', monthly_rent: '19000', deposit_held: '19000', opening_balance: '4500', account_number: 'OLD-001', ...over,
})
const row = (over: Partial<ImportRow> = {}): ImportRow => ({
  line: 2, data: data(), errors: [], new_property: true, new_unit: true, new_tenant: true, tenancy_id: null, account_number: null, ...over,
})
const summary = (over = {}) => ({
  rows: 2, valid: 2, invalid: 0, new_properties: 1, new_units: 2, new_tenants: 2, opening_balance: '4000.00', deposit_held: '19000.00', ...over,
})
const imp = (over: Partial<PortfolioImport> = {}): PortfolioImport => ({
  id: 7, filename: 'portfolio.csv', status: 'preview', created_at: '2026-12-05T08:00:00+03:00', committed_at: null, rolled_back_at: null,
  uploaded_by_name: 'Ann', summary: summary(), rollback_blocked: null,
  rows: [row(), row({ line: 3, data: data({ unit: 'A2', tenant_name: 'Jane', email: null, opening_balance: '-500' }), new_property: false })],
  ...over,
})
const invalid = imp({
  summary: summary({ valid: 1, invalid: 1 }),
  rows: [
    row(),
    row({ line: 3, data: data({ start_date: '2027-01-01', account_number: 'acc-1' }), errors: [
      { field: 'start_date', code: 'date_in_future' },
      { field: 'account_number', code: 'duplicate_account_number' },
    ] }),
  ],
})

let uploaded: PortfolioImport
let past: PortfolioImportItem[]

beforeEach(() => {
  role = 'company_admin'
  uploaded = imp()
  past = []
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/imports' && init?.method === 'POST') return uploaded
    if (path === '/imports') return past
    if (path === '/imports/7') return uploaded
    if (path === '/imports/7/commit') return { ...uploaded, status: 'committed', committed_at: '2026-12-05T08:05:00+03:00' }
    if (path === '/imports/4/rollback') return { ...imp({ id: 4 }), status: 'rolled_back', rolled_back_at: '2026-12-05T09:00:00+03:00' }
    throw new Error(`unexpected ${path}`)
  })
})

async function uploadFile(user: ReturnType<typeof userEvent.setup>) {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement
  await user.upload(input, new File(['property,unit\n'], 'portfolio.csv', { type: 'text/csv' }))
  await user.click(screen.getByRole('button', { name: 'Preview' }))
  await waitFor(() => expect(mocked).toHaveBeenCalledWith('/imports', expect.objectContaining({ method: 'POST' })))
  const body = mocked.mock.calls.find(([p, i]) => p === '/imports' && i?.method === 'POST')![1]!.body as FormData
  expect((body.get('file') as File).name).toBe('portfolio.csv')
}

describe('ImportPage', () => {
  it('links the template download', async () => {
    renderPage(<ImportPage />)
    const link = await screen.findByRole('link', { name: /download the template/i })
    expect(link).toHaveAttribute('href', '/api/imports/template.csv')
    expect(link).toHaveAttribute('download')
    expect(await screen.findByText('No imports yet')).toBeInTheDocument()
  })

  it('shows row errors and keeps commit disabled while any row is invalid', async () => {
    uploaded = invalid
    const user = userEvent.setup()
    renderPage(<ImportPage />)
    await uploadFile(user)
    expect(await screen.findByText('Start date: in the future')).toBeInTheDocument()
    expect(screen.getByText('Account number: already used by another tenancy')).toBeInTheDocument()
    expect(screen.getByText('1 row with errors')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Commit import' })).toBeDisabled()
    expect(mocked).not.toHaveBeenCalledWith('/imports/7/commit', expect.anything())
  })

  it('commits a valid preview after confirmation', async () => {
    const user = userEvent.setup()
    renderPage(<ImportPage />)
    await uploadFile(user)
    const table = await screen.findByRole('table', { name: 'Import rows' })
    expect(within(table).getAllByText('Ready')).toHaveLength(2)
    expect(within(table).getByText('500.00 CR')).toBeInTheDocument()
    const commit = screen.getByRole('button', { name: 'Commit import' })
    expect(commit).toBeEnabled()
    await user.click(commit)
    const dialog = await screen.findByRole('dialog', { name: 'Import 2 tenancies?' })
    expect(within(dialog).getByText(/No invoices are created/)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/imports/7/commit', expect.anything())
    await user.click(within(dialog).getByRole('button', { name: 'Import' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/imports/7/commit', { method: 'POST' }))
    expect(await screen.findByText('Import complete')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Commit import' })).not.toBeInTheDocument()
  })

  it('rolls back a past import after confirmation; disabled with the reason when blocked', async () => {
    const item = (over: Partial<PortfolioImportItem>): PortfolioImportItem => {
      const { rows: _rows, ...rest } = imp({ status: 'committed', committed_at: '2026-12-05T08:05:00+03:00', ...over } as Partial<PortfolioImport>)
      return rest
    }
    past = [item({ id: 5, filename: 'old.csv', rollback_blocked: 'import_has_activity' }), item({ id: 4, filename: 'new.csv' })]
    const user = userEvent.setup()
    renderPage(<ImportPage />)
    const table = await screen.findByRole('table', { name: 'Past imports' })
    const [blocked, open] = within(table).getAllByRole('button', { name: 'Roll back' })
    expect(blocked).toBeDisabled()
    expect(within(table).getByText('Billing or tenancy records exist')).toBeInTheDocument()
    await user.click(open)
    const dialog = await screen.findByRole('dialog', { name: 'Roll back this import?' })
    expect(within(dialog).getByText(/imported from new.csv/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Roll back' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/imports/4/rollback', { method: 'POST' }))
    expect(mocked).not.toHaveBeenCalledWith('/imports/5/rollback', expect.anything())
  })

  it('is for those whose role includes importing', async () => {
    role = 'company_staff'
    mocked.mockImplementation(async (path: string) => (path === '/roles/mine' ? { permissions: ['payments.view'] } : undefined))
    renderPage(<ImportPage />)
    expect(await screen.findByText(/does not include importing a portfolio/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Preview' })).not.toBeInTheDocument()
    expect(mocked.mock.calls.map((c) => c[0])).toEqual(['/roles/mine'])
  })
})

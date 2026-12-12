import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiBlobPost } from '../api/client'
import { renderPage } from '../test/render'
import { DataTable, Money, RowKey, type DataColumn } from '.'
import { toCsv } from './tableExport'

vi.mock('../api/client', async (orig) => ({ ...(await orig<typeof import('../api/client')>()), apiBlobPost: vi.fn() }))
const posted = vi.mocked(apiBlobPost)

interface Row {
  id: number
  unit: string
  tenant: string | null
  rent: string
}
const rows: Row[] = Array.from({ length: 12 }, (_, i) => ({ id: i + 1, unit: `A${i + 1}`, tenant: i === 1 ? null : `Tenant ${i + 1}`, rent: '19000.00' }))
const columns: DataColumn<Row>[] = [
  { key: 'unit', label: 'Unit', render: (r) => <RowKey>{r.unit}</RowKey> },
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) =>
      r.tenant ? (
        <>
          <div>{r.tenant}</div>
          <div>0712 000 000</div>
        </>
      ) : (
        '—'
      ),
  },
  { key: 'rent', label: 'Rent', numeric: true, render: (r) => <Money value={r.rent} /> },
  { key: 'actions', label: 'Actions', hideLabel: true, render: () => <button>Edit</button> },
]

let saved: { blob: Blob; name: string }[] = []
beforeEach(() => {
  saved = []
  posted.mockReset()
  posted.mockResolvedValue({ blob: new Blob(['x']), filename: 'units-2026-12-12.xlsx' })
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:x'), revokeObjectURL: vi.fn() }))
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saved.push({ blob: vi.mocked(URL.createObjectURL).mock.lastCall?.[0] as Blob, name: this.download })
  })
})
afterEach(() => vi.restoreAllMocks())

async function pick(format: string) {
  const button = screen.getByRole('button', { name: 'Download Units' })
  await userEvent.click(button)
  // Under a loaded test run the menu can miss the first click; open it again if it did.
  await waitFor(
    async () => {
      if (button.getAttribute('aria-expanded') !== 'true') await userEvent.click(button)
      expect(screen.getByRole('menuitem', { name: format, hidden: true })).toBeInTheDocument()
    },
    { timeout: 8000 },
  )
  await userEvent.click(screen.getByRole('menuitem', { name: format, hidden: true }))
}

describe('table numbering and downloads', () => {
  it('numbers rows and counts on across pages', async () => {
    renderPage(<DataTable columns={columns} rows={rows} rowKey={(r) => r.id} caption="Units" layout="table" />)
    const body = screen.getAllByRole('row').slice(1)
    expect(within(body[0]).getAllByRole('cell')[0]).toHaveTextContent('1')
    await userEvent.click(screen.getByRole('button', { name: 'Page 2' }))
    expect(within(screen.getAllByRole('row')[1]).getAllByRole('cell')[0]).toHaveTextContent('11')
  })

  it('can leave the numbers out', () => {
    renderPage(<DataTable columns={columns} rows={rows} rowKey={(r) => r.id} caption="Units" layout="table" numbered={false} />)
    expect(screen.queryByRole('columnheader', { name: '#' })).not.toBeInTheDocument()
  })

  it('downloads every row as CSV, without the action column', async () => {
    renderPage(<DataTable columns={columns} rows={rows} rowKey={(r) => r.id} caption="Units" layout="table" />)
    await pick('CSV')
    expect(saved).toHaveLength(1)
    expect(saved[0].name).toMatch(/^units-\d{4}-\d{2}-\d{2}\.csv$/)
    const lines = (await saved[0].blob.text()).replace('﻿', '').trim().split('\r\n')
    expect(lines).toHaveLength(13)
    expect(lines[0]).toBe('#,Unit,Tenant,Rent')
    expect(lines[1]).toMatch(/^1,A1,Tenant 1 0712 000 000,/)
    expect(lines[2]).toMatch(/^2,A2,,/)
    expect(lines[12]).toMatch(/^12,A12,Tenant 12 0712 000 000,/)
  })

  it('asks the server for an Excel file', async () => {
    renderPage(<DataTable columns={columns} rows={rows} rowKey={(r) => r.id} caption="Units" layout="table" />)
    await pick('Excel')
    await waitFor(() => expect(saved).toHaveLength(1))
    const [path, body] = posted.mock.calls[0] as [string, { format: string; title: string; columns: { label: string; numeric: boolean }[]; rows: string[][] }]
    expect(path).toBe('/exports/table')
    expect(body.format).toBe('xlsx')
    expect(body.title).toBe('Units')
    expect(body.columns).toEqual([
      { label: '#', numeric: true },
      { label: 'Unit', numeric: false },
      { label: 'Tenant', numeric: false },
      { label: 'Rent', numeric: true },
    ])
    expect(body.rows).toHaveLength(12)
    expect(saved[0].name).toBe('units-2026-12-12.xlsx')
  })

  it('opens the PDF in the preview', async () => {
    posted.mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'units.pdf' })
    renderPage(<DataTable columns={columns} rows={rows} rowKey={(r) => r.id} caption="Units" layout="table" />)
    await pick('PDF')
    await waitFor(() => expect(posted).toHaveBeenCalledWith('/exports/table', expect.objectContaining({ format: 'pdf', title: 'Units' })))
    expect(await screen.findByRole('link', { name: /Download PDF/ })).toHaveAttribute('download', 'units.pdf')
  })

  it('offers no download for an empty or unpaged table', () => {
    renderPage(<DataTable columns={columns} rows={[]} rowKey={(r) => r.id} caption="Units" layout="table" />)
    expect(screen.queryByRole('button', { name: 'Download Units' })).not.toBeInTheDocument()
    renderPage(<DataTable columns={columns} rows={rows} rowKey={(r) => r.id} caption="Lines" layout="table" pageSize={0} />)
    expect(screen.queryByRole('button', { name: 'Download Lines' })).not.toBeInTheDocument()
  })
})

describe('toCsv', () => {
  it('quotes commas and quotes, and defuses formulas', () => {
    const csv = toCsv({
      columns: [{ label: 'Name', numeric: false }, { label: 'Balance', numeric: true }],
      rows: [['Otieno, "Steve"', '-300.00'], ['=SUM(A1)', '+254700'], ['-x', '1,200.00']],
    })
    expect(csv).toBe('﻿Name,Balance\r\n"Otieno, ""Steve""",-300.00\r\n\'=SUM(A1),\'+254700\r\n\'-x,"1,200.00"\r\n')
  })
})

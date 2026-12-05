import { screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderPage } from '../test/render'
import { DataTable, Money, RowKey, type DataColumn } from '.'

interface Row {
  id: number
  unit: string
  tenant: string
  rent: string
  type: string
}
const rows: Row[] = [{ id: 1, unit: 'A1', tenant: 'Steve Otieno', rent: '19000.00', type: 'Bedsitter' }]
const columns: DataColumn<Row>[] = [
  { key: 'unit', label: 'Unit', render: (r) => <RowKey>{r.unit}</RowKey> },
  { key: 'tenant', label: 'Tenant', render: (r) => r.tenant },
  { key: 'type', label: 'Type', render: (r) => r.type, hideOnMobile: true },
  { key: 'rent', label: 'Rent', numeric: true, render: (r) => <Money value={r.rent} /> },
  { key: 'phone_only', label: 'Phone only', mobileOnly: true, render: () => 'shown on phones' },
  { key: 'actions', label: 'Actions', hideLabel: true, render: () => <button>Edit</button> },
]

function setViewport(phone: boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: phone && query.includes('max-width'),
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }))
}

afterEach(() => vi.unstubAllGlobals())

describe('DataTable', () => {
  it('renders a table with headers on wide screens', () => {
    setViewport(false)
    renderPage(<DataTable caption="Units" rows={rows} rowKey={(r) => r.id} columns={columns} />)
    const table = screen.getByRole('table')
    expect(within(table).getByRole('columnheader', { name: 'Rent' })).toBeInTheDocument()
    expect(within(table).getByRole('cell', { name: 'Bedsitter' })).toBeInTheDocument()
    expect(within(table).queryByText('Phone only')).not.toBeInTheDocument()
  })

  it('stacks rows as label: value pairs on narrow screens', () => {
    setViewport(true)
    renderPage(<DataTable caption="Units" rows={rows} rowKey={(r) => r.id} columns={columns} />)
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    const item = within(screen.getByRole('list', { name: 'Units' })).getByRole('listitem')
    expect(within(item).getByText('A1')).toBeInTheDocument() // the run-in key leads, unlabelled
    const terms = within(item).getAllByRole('term').map((t) => t.textContent)
    const defs = within(item).getAllByRole('definition').map((d) => d.textContent)
    expect(terms).toEqual(['Tenant', 'Rent', 'Phone only']) // hideOnMobile dropped; the action carries no label
    expect(defs).toEqual(['Steve Otieno', 'KSh 19,000.00', 'shown on phones'])
    expect(within(item).queryByText('Bedsitter')).not.toBeInTheDocument()
    expect(within(item).getByRole('button', { name: 'Edit' })).toBeInTheDocument()
  })
})

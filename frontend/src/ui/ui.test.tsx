import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderPage } from '../test/render'
import { CardLink, DataTable, Money, StatCard, StatusBadge } from '.'

describe('Money', () => {
  it('formats via formatKsh and marks negatives as debit', () => {
    renderPage(<Money value="-1500.5" />)
    const el = screen.getByText('-KSh 1,500.50')
    expect(el).toHaveAttribute('data-tone', 'debit')
  })

  it('prints a negative balance as a credit', () => {
    renderPage(<Money value="-500.00" kind="balance" />)
    expect(screen.getByText('KSh 500.00 CR')).toHaveAttribute('data-tone', 'credit')
  })

  it('prints negative zero as plain zero, untoned', () => {
    renderPage(<Money value="-0.00" kind="balance" />)
    expect(screen.getByText('KSh 0.00')).not.toHaveAttribute('data-tone')
  })
})

describe('StatusBadge', () => {
  it('labels known statuses and passes unknown ones through', () => {
    renderPage(
      <>
        <StatusBadge status="unmatched" />
        <StatusBadge status="weird_state" />
      </>,
    )
    expect(screen.getByText('Unmatched')).toBeInTheDocument()
    expect(screen.getByText('weird_state')).toBeInTheDocument()
  })
})

describe('StatCard', () => {
  it('keeps the plain label, figure and hint form', () => {
    renderPage(<StatCard label="Arrears" value="KSh 1.00" hint="2 tenants" tone="debit" />)
    const card = screen.getByText('Arrears').closest('.tenms-stat')!
    expect(card).toHaveTextContent('KSh 1.00')
    expect(card.querySelector('.tenms-stat-footer')).toHaveTextContent('2 tenants')
  })

  it('adds a chip, a progress bar, a footer action and an accent edge', () => {
    renderPage(
      <StatCard
        label="Occupancy"
        value="3 of 4"
        badge={<span>75% let</span>}
        progress={{ value: 75, label: '75% of units let' }}
        hint="1 unit vacant"
        action={<CardLink to="/properties">Manage units</CardLink>}
        accent="orange"
      />,
    )
    const card = screen.getByText('Occupancy').closest('.tenms-stat')!
    expect(card).toHaveAttribute('data-accent', 'orange')
    expect(screen.getByText('75% let')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: '75% of units let' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Manage units' })).toHaveAttribute('href', '/properties')
  })
})

describe('DataTable row tint', () => {
  it('marks tinted rows', () => {
    renderPage(
      <DataTable
        caption="Rows"
        layout="table"
        rows={[{ id: 1, s: 'unmatched' }, { id: 2, s: 'matched' }]}
        rowKey={(r) => r.id}
        columns={[{ key: 's', label: 'Status', render: (r) => r.s }]}
        rowTint={(r) => (r.s === 'unmatched' ? 'orange' : undefined)}
      />,
    )
    expect(screen.getByText('unmatched').closest('tr')).toHaveAttribute('data-tint', 'orange')
    expect(screen.getByText('matched').closest('tr')).not.toHaveAttribute('data-tint')
  })
})

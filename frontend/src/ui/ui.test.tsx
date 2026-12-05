import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderPage } from '../test/render'
import { Money, StatusBadge } from '.'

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

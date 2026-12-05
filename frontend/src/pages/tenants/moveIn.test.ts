import { describe, expect, it } from 'vitest'
import { moveInPreview } from './moveIn'

const charges = [
  { category: 'internet' as const, name: 'Internet', amount: '2000.00' },
  { category: 'service_charge' as const, name: 'Service charge', amount: '800.00' },
]

describe('moveInPreview', () => {
  it('pro-rates rent and charges by the days left in the month (backend test case)', () => {
    const { lines, total } = moveInPreview({ startDate: '2026-11-16', monthlyRent: '19000.00', deposit: '19000.00', charges, mode: 'prorated' })
    expect(lines.map((l) => [l.category, l.amount])).toEqual([
      ['deposit', '19000.00'],
      ['rent', '9500.00'],
      ['internet', '1000.00'],
      ['service_charge', '400.00'],
    ])
    expect(lines[1].description).toBe('Rent November 2026 (16–30 Nov, 15/30 days)')
    expect(total).toBe('29900.00')
  })

  it('rounds half-up to 2dp', () => {
    // 21/31 × 1000 = 677.419… → 677.42; 15/29 × 19000 = 9827.586… → 9827.59
    expect(moveInPreview({ startDate: '2026-12-11', monthlyRent: '1000.00', deposit: '0', charges: [], mode: 'prorated' }).total).toBe('677.42')
    expect(moveInPreview({ startDate: '2028-02-15', monthlyRent: '19000.00', deposit: '0.00', charges: [], mode: 'prorated' }).total).toBe('9827.59')
  })

  it('charges the full month in full mode or on the 1st', () => {
    expect(moveInPreview({ startDate: '2026-11-16', monthlyRent: '19000.00', deposit: '0', charges: [], mode: 'full' }).total).toBe('19000.00')
    expect(moveInPreview({ startDate: '2026-11-01', monthlyRent: '19000.00', deposit: '0', charges: [], mode: 'prorated' }).lines[0].description).toBe('Rent November 2026')
  })

  it('adds full lines for later months already billed', () => {
    const { total } = moveInPreview({
      startDate: '2026-10-16', monthlyRent: '19000.00', deposit: '0', charges: [], mode: 'prorated',
      issuedPeriods: ['2026-10-01', '2026-11-01', '2026-12-01'],
    })
    expect(total).toBe('47806.45') // 9806.45 + 19000 + 19000
  })
})

import { describe, expect, it } from 'vitest'
import type { PayrollRun } from '../../api/types'
import { defaultP9Year } from './returns'

const run = (year: number, status: PayrollRun['status'] = 'approved'): PayrollRun =>
  ({ id: year, year, month: 3, kind: 'regular', sequence: 1, status, statutory_rate_id: 1, totals: null, approved_at: null, created_at: '' }) as PayrollRun

describe('defaultP9Year', () => {
  const feb = new Date(2027, 1, 10)
  const jun = new Date(2027, 5, 10)

  it('February: the previous year when it has approved or paid runs', () => {
    expect(defaultP9Year([run(2027), run(2026, 'paid')], feb)).toBe(2026)
  })
  it('February: the current year when the previous year has none', () => {
    expect(defaultP9Year([run(2027), run(2026, 'draft')], feb)).toBe(2027)
  })
  it('June: the current year', () => {
    expect(defaultP9Year([run(2027), run(2026)], jun)).toBe(2027)
  })
  it('otherwise the latest year with approved runs, or null', () => {
    expect(defaultP9Year([run(2025)], jun)).toBe(2025)
    expect(defaultP9Year([], jun)).toBeNull()
  })
})

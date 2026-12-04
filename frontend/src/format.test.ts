import { describe, expect, it } from 'vitest'
import { formatKsh, toMoneyString } from './format'

describe('format', () => {
  it('formats KSh', () => {
    expect(formatKsh('19000')).toBe('KSh 19,000.00')
    expect(formatKsh('0.5')).toBe('KSh 0.50')
    expect(formatKsh('1234567.891')).toBe('KSh 1,234,567.89')
  })
  it('normalises money input', () => {
    expect(toMoneyString('19000')).toBe('19000.00')
    expect(toMoneyString('180.5')).toBe('180.50')
    expect(toMoneyString('abc')).toBeNull()
    expect(toMoneyString('1.234')).toBeNull()
  })
})

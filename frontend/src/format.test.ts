import { describe, expect, it } from 'vitest'
import { formatKsh, multiplyMoney, toMoneyString, toSignedMoneyString } from './format'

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
  it('normalises signed money input', () => {
    expect(toSignedMoneyString('-500')).toBe('-500.00')
    expect(toSignedMoneyString('1,200.5')).toBe('1200.50')
    expect(toSignedMoneyString('-0')).toBe('0.00')
    expect(toSignedMoneyString('--1')).toBeNull()
  })
  it('multiplies quantity by rate exactly, half-up', () => {
    expect(multiplyMoney('12.00', '180.00')).toBe('2160.00')
    expect(multiplyMoney('0.10', '0.20')).toBe('0.02')
    expect(multiplyMoney('0.05', '0.10')).toBe('0.01')
    expect(multiplyMoney('3.33', '0.15')).toBe('0.50')
  })
})

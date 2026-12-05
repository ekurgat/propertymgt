import { describe, expect, it } from 'vitest'
import type { InvoiceLine } from '../../api/types'
import { emptyLine, lineCreateBody, lineErrors, linePatchBody, lineToDraft } from './lines'

const draft = (over: Partial<ReturnType<typeof emptyLine>>) => ({ ...emptyLine(), description: 'Line', ...over })

describe('invoice line rules', () => {
  it('rejects negative amounts except on other and damages lines', () => {
    expect(lineErrors(draft({ category: 'rent', amount: '-500' })).amount).toMatch(/Rent cannot be negative/)
    expect(lineErrors(draft({ category: 'water', amount: '-1' })).amount).toMatch(/cannot be negative/)
    expect(lineErrors(draft({ category: 'other', amount: '-500' }))).toEqual({})
    expect(lineErrors(draft({ category: 'damages', amount: '-500' }))).toEqual({})
  })

  it('rejects zero except on water lines, and needs an amount or quantity × rate', () => {
    expect(lineErrors(draft({ category: 'rent', amount: '0' })).amount).toMatch(/cannot be zero/)
    expect(lineErrors(draft({ category: 'water', quantity: '0', rate: '180' }))).toEqual({})
    expect(lineErrors(draft({ category: 'rent', quantity: '2' })).amount).toMatch(/both a quantity and a rate/)
    expect(lineErrors(draft({ description: ' ', amount: '10' })).description).toBeTruthy()
  })

  it('builds create and patch bodies, leaving a blank amount to the server', () => {
    expect(lineCreateBody(draft({ category: 'other', description: ' Discount ', amount: '-250' }))).toEqual({
      category: 'other', description: 'Discount', quantity: null, rate: null, amount: '-250.00',
    })
    expect(linePatchBody(draft({ category: 'water', quantity: '12.5', rate: '180' }))).toEqual({ description: 'Line', quantity: '12.50', rate: '180.00' })
  })

  it('edits a computed line with a blank amount so quantity changes recompute it', () => {
    const line: InvoiceLine = { id: 1, category: 'water', description: 'Water', quantity: '12.00', rate: '180.00', amount: '2160.00', meta: null, flags: [] }
    expect(lineToDraft(line).amount).toBe('')
    expect(lineToDraft({ ...line, amount: '2000.00' }).amount).toBe('2000.00')
  })
})

import type { InvoiceKind, InvoiceLine, InvoiceLineIn, InvoiceLinePatch, LineCategory } from '../../api/types'
import { multiplyMoney, toCents, toMoneyString, toSignedMoneyString } from '../../format'

export const LINE_CATEGORIES: { value: LineCategory; label: string }[] = [
  { value: 'rent', label: 'Rent' },
  { value: 'water', label: 'Water' },
  { value: 'power', label: 'Power' },
  { value: 'internet', label: 'Internet' },
  { value: 'service_charge', label: 'Service charge' },
  { value: 'garbage', label: 'Garbage' },
  { value: 'deposit', label: 'Deposit' },
  { value: 'damages', label: 'Damages' },
  { value: 'other', label: 'Other' },
]

export const lineCategoryLabel = (v: string) => LINE_CATEGORIES.find((c) => c.value === v)?.label ?? v

export const KIND_LABELS: Record<InvoiceKind, string> = { move_in: 'Move-in', monthly: 'Monthly', final: 'Final' }

/** Kind label; an unknown kind (a newer backend) prints as sent rather than blank. */
export const kindLabel = (kind: string) => KIND_LABELS[kind as InvoiceKind] ?? kind

/** Credits and discounts: the only categories whose amount may be negative (backend rule G2). */
const NEGATIVE_OK: LineCategory[] = ['other', 'damages']

/** A line in the add/edit form. Blank amount means quantity × rate. */
export interface LineDraft {
  category: LineCategory
  description: string
  quantity: string
  rate: string
  amount: string
}

export const emptyLine = (): LineDraft => ({ category: 'other', description: '', quantity: '', rate: '', amount: '' })

/** Edit form values for a line; the amount stays blank when it is just quantity × rate. */
export function lineToDraft(l: InvoiceLine): LineDraft {
  const computed = l.quantity !== null && l.rate !== null && toCents(multiplyMoney(l.quantity, l.rate)) === toCents(l.amount)
  return {
    category: l.category,
    description: l.description,
    quantity: l.quantity ?? '',
    rate: l.rate ?? '',
    amount: computed ? '' : l.amount,
  }
}

/** The amount the line will have, or null when it cannot be worked out yet. */
export function effectiveAmount(d: LineDraft): string | null {
  if (d.amount.trim()) return toSignedMoneyString(d.amount)
  const q = toMoneyString(d.quantity)
  const r = toMoneyString(d.rate)
  return q && r ? multiplyMoney(q, r) : null
}

/** Field errors, keyed by field. Mirrors the backend: non-zero (water may be 0); only other and damages may be negative. */
export function lineErrors(d: LineDraft): Partial<Record<keyof LineDraft, string>> {
  const errors: Partial<Record<keyof LineDraft, string>> = {}
  if (!d.description.trim()) errors.description = 'Describe the line, e.g. "Rent December 2026"'
  if (d.quantity.trim() && !toMoneyString(d.quantity)) errors.quantity = 'Enter a quantity like 12 or 12.5'
  if (d.rate.trim() && !toMoneyString(d.rate)) errors.rate = 'Enter a rate like 180'
  if (d.amount.trim() && !toSignedMoneyString(d.amount)) {
    errors.amount = 'Enter an amount like 2000 or -500'
    return errors
  }
  const amount = effectiveAmount(d)
  if (amount === null) {
    if (!errors.quantity && !errors.rate) errors.amount = 'Enter an amount, or both a quantity and a rate'
    return errors
  }
  const cents = toCents(amount)
  if (cents < 0 && !NEGATIVE_OK.includes(d.category)) {
    errors.amount = `${lineCategoryLabel(d.category)} cannot be negative. Use an "Other" line for a credit.`
  } else if (cents === 0 && d.category !== 'water') {
    errors.amount = 'The amount cannot be zero'
  }
  return errors
}

const opt = (v: string) => toMoneyString(v) ?? null

/** POST /api/invoices/{id}/lines body. A blank amount is omitted so the server uses quantity × rate. */
export function lineCreateBody(d: LineDraft): InvoiceLineIn {
  const body: InvoiceLineIn = { category: d.category, description: d.description.trim(), quantity: opt(d.quantity), rate: opt(d.rate) }
  if (d.amount.trim()) body.amount = toSignedMoneyString(d.amount)
  return body
}

/** PATCH /api/invoice-lines/{id} body. Without an amount the server recomputes quantity × rate. */
export function linePatchBody(d: LineDraft): InvoiceLinePatch {
  const body: InvoiceLinePatch = { description: d.description.trim(), quantity: opt(d.quantity), rate: opt(d.rate) }
  if (d.amount.trim()) body.amount = toSignedMoneyString(d.amount)
  return body
}

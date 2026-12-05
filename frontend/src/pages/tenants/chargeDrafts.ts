import { randomId } from '@mantine/hooks'
import type { ChargeCategory, ChargeIn } from '../../api/types'
import { toMoneyString } from '../../format'

export const CHARGE_CATEGORIES: { value: ChargeCategory; label: string }[] = [
  { value: 'internet', label: 'Internet' },
  { value: 'service_charge', label: 'Service charge' },
  { value: 'power', label: 'Power' },
  { value: 'garbage', label: 'Garbage' },
  { value: 'other', label: 'Other' },
]

export const categoryLabel = (v: string) =>
  CHARGE_CATEGORIES.find((c) => c.value === v)?.label ?? v.charAt(0).toUpperCase() + v.slice(1).replace(/_/g, ' ')

/** One recurring-charge row being edited. `key` is a client-only React key. */
export interface ChargeDraft {
  key: string
  category: ChargeCategory
  name: string
  amount: string
}

export const newCharge = (category: ChargeCategory = 'internet'): ChargeDraft => ({
  key: randomId(),
  category,
  name: categoryLabel(category),
  amount: '',
})

export const toDraft = (c: { category: ChargeCategory; name: string; amount: string }): ChargeDraft => ({
  key: randomId(),
  category: c.category,
  name: c.name,
  amount: c.amount,
})

export const toChargesIn = (drafts: ChargeDraft[]): ChargeIn[] =>
  drafts.map((c) => ({ category: c.category, name: c.name.trim(), amount: toMoneyString(c.amount) ?? c.amount }))

/** Field errors for a list of drafts, keyed like Mantine form paths (`charges.0.amount`). */
export function chargeErrors(drafts: ChargeDraft[], path = 'charges'): Record<string, string> {
  const errors: Record<string, string> = {}
  drafts.forEach((c, i) => {
    if (!c.name.trim()) errors[`${path}.${i}.name`] = 'Name is required'
    if (!toMoneyString(c.amount)) errors[`${path}.${i}.amount`] = 'Enter an amount like 2000'
  })
  return errors
}

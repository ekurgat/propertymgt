import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { MoveOutCharge } from '../../api/types'
import { fromCents, toCents } from '../../format'

export const moveOutChargesKey = (tenancyId: number) => ['tenancy', tenancyId, 'move-out-charges']

/** The tenancy's move-out charges (pending and billed). */
export function useMoveOutCharges(tenancyId: number, enabled = true) {
  return useQuery({
    queryKey: moveOutChargesKey(tenancyId),
    queryFn: () => api<MoveOutCharge[]>(`/tenancies/${tenancyId}/move-out-charges`),
    enabled,
  })
}

/** Pending charges (not yet on a final invoice) and their total as a money string. */
export function pendingCharges(charges: MoveOutCharge[] | undefined) {
  const pending = (charges ?? []).filter((c) => c.invoice_id === null)
  return { pending, total: fromCents(pending.reduce((s, c) => s + toCents(c.amount), 0)) }
}

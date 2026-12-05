import type { QueryClient } from '@tanstack/react-query'
import { toCents, toMoneyString } from '../../format'
import type { PaymentMethod, PaymentSource, StatementRowReason } from '../../api/types'

export const METHOD_LABELS: Record<PaymentMethod, string> = { mpesa: 'M-Pesa', bank: 'Bank', cash: 'Cash', other: 'Other' }
export const methodLabel = (m: string) => METHOD_LABELS[m as PaymentMethod] ?? m

export const SOURCE_LABELS: Record<PaymentSource, string> = { manual: 'Entered', statement: 'Statement', daraja: 'M-Pesa API', import: 'Import' }

export const REASON_LABELS: Record<StatementRowReason, string> = {
  reference_exists: 'Reference already recorded',
  repeated_in_file: 'Repeated in this file',
  missing_reference: 'No receipt number',
  invalid_date: 'Date not recognised',
  invalid_amount: 'Amount not valid',
}

/** A payment changes balances, invoices, the dashboard and the reports: refresh all of them. */
export function invalidatePaymentData(qc: QueryClient) {
  for (const key of ['payments', 'tenant', 'tenants', 'tenancy', 'invoices', 'invoice', 'dashboard', 'reports']) {
    void qc.invalidateQueries({ queryKey: [key] })
  }
}

export const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n === 1 ? word : many}`

/** Amount must be a 2-decimal money string greater than zero (checked in cents, no floats). */
export function amountError(v: string): string | null {
  const m = toMoneyString(v)
  return m && toCents(m) > 0 ? null : 'Enter an amount greater than zero'
}

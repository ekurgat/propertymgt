import type { PaymentRow, StatementImport, TenantListItem } from '../../api/types'

export const tenantItem: TenantListItem = {
  id: 7, full_name: 'Mary Wanjiru', email: null, phone: '0712000000', tenancy_id: 31, tenancy_status: 'active',
  account_number: 'A1001', unit_id: 4, unit_label: 'B2', property_id: 1, property_name: 'Elim Springs', balance: '19000.00',
}

export const payment = (over: Partial<PaymentRow> = {}): PaymentRow => ({
  id: 50, amount: '19000.00', paid_at: '2026-12-02T09:15:00+03:00', method: 'mpesa', reference: 'SLK4H7XQ2P', account_ref: 'A1001',
  payer_name: 'MARY WANJIRU', payer_phone: '254712000000', source: 'statement', status: 'matched', reversal_reason: null,
  statement_import_id: null, created_at: '2026-12-02T09:20:00+03:00', tenancy_id: 31, account_number: 'A1001', tenant_id: 7,
  tenant_name: 'Mary Wanjiru', unit_label: 'B2', property_name: 'Elim Springs', invoice_id: 90, invoice_number: 'INV1042KE',
  ...over,
})

export const unmatched = payment({
  id: 51, amount: '5000.00', reference: 'SLM9P2RT4K', account_ref: 'B9999', payer_name: 'JOHN KAMAU', status: 'unmatched',
  tenancy_id: null, account_number: null, tenant_id: null, tenant_name: null, unit_label: null, property_name: null,
  invoice_id: null, invoice_number: null,
})

export const statement: StatementImport = {
  id: 12, filename: 'paybill-nov.csv', status: 'preview', created_at: '2026-12-05T08:00:00+03:00', committed_at: null,
  counts: { total: 4, matched: 2, unmatched: 1, duplicate: 1, invalid: 0 },
  rows: [
    { line: 7, reference: 'SLK1', paid_at: '2026-11-30T10:00:00+03:00', amount: '19000.00', account_ref: 'A1001', payer_name: 'MARY', payer_phone: null, details: null, status: 'matched', reason: null, tenancy_id: 31, tenant_name: 'Mary Wanjiru', account_number: 'A1001', unit_label: 'B2', payment_id: null },
    { line: 8, reference: 'SLK2', paid_at: '2026-11-30T11:00:00+03:00', amount: '21000.00', account_ref: 'A1002', payer_name: 'PETER', payer_phone: null, details: null, status: 'matched', reason: null, tenancy_id: 32, tenant_name: 'Peter Otieno', account_number: 'A1002', unit_label: 'B3', payment_id: null },
    { line: 9, reference: 'SLK3', paid_at: '2026-11-30T12:00:00+03:00', amount: '5000.00', account_ref: 'B9999', payer_name: 'JOHN', payer_phone: null, details: null, status: 'unmatched', reason: null, tenancy_id: null, tenant_name: null, account_number: null, unit_label: null, payment_id: null },
    { line: 10, reference: 'SLK0', paid_at: '2026-11-29T12:00:00+03:00', amount: '700.00', account_ref: 'A1001', payer_name: 'MARY', payer_phone: null, details: null, status: 'duplicate', reason: 'reference_exists', tenancy_id: 31, tenant_name: 'Mary Wanjiru', account_number: 'A1001', unit_label: 'B2', payment_id: null },
  ],
}

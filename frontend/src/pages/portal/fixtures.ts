import type { PortalInvoiceDetail, PortalInvoiceRow, PortalPayment, PortalTenancy } from '../../api/types'

/*
 * One consistent tenancy (A1, account A1001):
 *   Nov INV1004KE: B/F 0.00 + charges 23,100.00 = 23,100.00; paid 23,300.00 (RKT9XYZ001) -> due -200.00 (credit)
 *   Dec INV1005KE: B/F -200.00 + charges 23,100.00 = 22,900.00; paid 20,100.00 (SLK4ABC123) -> due 2,800.00
 *   Charges each month: rent 19,000 + water 1,300 (13 m³ × 100) + internet 2,000 + service 800.
 *   Totals: invoiced 46,200.00 (new charges only), paid 43,400.00, outstanding = balance = 2,800.00.
 */
export const tenancy: PortalTenancy = {
  id: 7, property_id: 1, property_name: 'Elim Springs', unit_id: 10, unit_label: 'A1', monthly_rent: '19000.00',
  start_date: '2026-10-01', end_date: null, status: 'active', account_number: 'A1001', paybill: '247247', balance: '2800.00',
}

const charges = { rent: '19000.00', water: '1300.00', internet: '2000.00', service_charge: '800.00', other: '0.00', charges: '23100.00' }

export const invoiceRow = (over: Partial<PortalInvoiceRow> = {}): PortalInvoiceRow => ({
  id: 30, number: 'INV1005KE', kind: 'monthly', status: 'open', period: '2026-12-01', billed_on: '2026-11-27', due_on: '2026-12-06',
  tenancy_id: 7, account_number: 'A1001', property_name: 'Elim Springs', unit_label: 'A1', ...charges,
  balance_bf: '-200.00', total: '22900.00', paid: '20100.00', balance_due: '2800.00', ...over,
})

export const novRow: PortalInvoiceRow = invoiceRow({
  id: 29, number: 'INV1004KE', status: 'closed', period: '2026-11-01', billed_on: '2026-10-27', due_on: '2026-11-06',
  balance_bf: '0.00', total: '23100.00', paid: '23300.00', balance_due: '-200.00',
})

export const portalPayment = (over: Partial<PortalPayment> = {}): PortalPayment => ({
  id: 90, paid_at: '2026-12-02T09:15:00', amount: '20100.00', method: 'mpesa', reference: 'SLK4ABC123', tenancy_id: 7,
  property_name: 'Elim Springs', unit_label: 'A1', invoice_id: 30, invoice_number: 'INV1005KE', for_month: '2026-12-01', ...over,
})

export const novPayment: PortalPayment = portalPayment({
  id: 89, paid_at: '2026-11-03T08:00:00', amount: '23300.00', reference: 'RKT9XYZ001', invoice_id: 29, invoice_number: 'INV1004KE', for_month: '2026-11-01',
})

export const invoiceDetail: PortalInvoiceDetail = {
  id: 30, number: 'INV1005KE', kind: 'monthly', status: 'open', period: '2026-12-01', billed_on: '2026-11-27', due_on: '2026-12-06',
  issued_at: '2026-11-27T10:00:00', account_number: 'A1001', tenant_name: 'Steve Otieno', property_name: 'Elim Springs', unit_label: 'A1',
  paybill: '247247', token_paybill: null,
  lines: [
    { category: 'rent', description: 'Rent December 2026', quantity: null, rate: null, amount: '19000.00' },
    { category: 'water', description: 'Water 112 → 125', quantity: '13.00', rate: '100.00', amount: '1300.00' },
    { category: 'internet', description: 'Internet', quantity: null, rate: null, amount: '2000.00' },
    { category: 'service_charge', description: 'Service charge', quantity: null, rate: null, amount: '800.00' },
  ],
  payments: [{ amount: '20100.00', paid_at: '2026-12-02T09:15:00', method: 'mpesa', reference: 'SLK4ABC123' }],
  charges: '23100.00', balance_bf: '-200.00', total: '22900.00', paid: '20100.00', balance_due: '2800.00',
}

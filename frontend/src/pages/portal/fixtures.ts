import type { PortalInvoiceDetail, PortalInvoiceRow, PortalPayment, PortalTenancy } from '../../api/types'

export const tenancy: PortalTenancy = {
  id: 7, property_id: 1, property_name: 'Elim Springs', unit_id: 10, unit_label: 'A1', monthly_rent: '19000.00',
  start_date: '2026-03-01', end_date: null, status: 'active', account_number: 'A1001', paybill: '247247', balance: '2800.00',
}

export const invoiceRow = (over: Partial<PortalInvoiceRow> = {}): PortalInvoiceRow => ({
  id: 30, number: 'INV1005KE', kind: 'monthly', status: 'open', period: '2026-12-01', billed_on: '2026-11-27', due_on: '2026-12-06',
  tenancy_id: 7, account_number: 'A1001', property_name: 'Elim Springs', unit_label: 'A1', rent: '19000.00', water: '1300.00',
  internet: '2000.00', service_charge: '800.00', other: '0.00', charges: '23100.00', balance_bf: '-200.00', total: '22900.00',
  paid: '20100.00', balance_due: '2800.00', ...over,
})

export const portalPayment = (over: Partial<PortalPayment> = {}): PortalPayment => ({
  id: 90, paid_at: '2026-12-02T09:15:00', amount: '20100.00', method: 'mpesa', reference: 'SLK4ABC123', tenancy_id: 7,
  property_name: 'Elim Springs', unit_label: 'A1', invoice_id: 30, invoice_number: 'INV1005KE', for_month: '2026-12-01', ...over,
})

export const invoiceDetail: PortalInvoiceDetail = {
  id: 30, number: 'INV1005KE', kind: 'monthly', status: 'open', period: '2026-12-01', billed_on: '2026-11-27', due_on: '2026-12-06',
  issued_at: '2026-11-27T10:00:00', account_number: 'A1001', tenant_name: 'Steve Otieno', property_name: 'Elim Springs', unit_label: 'A1',
  paybill: '247247', token_paybill: null,
  lines: [
    { category: 'rent', description: 'Rent December 2026', quantity: null, rate: null, amount: '19000.00' },
    { category: 'water', description: 'Water 112 → 125', quantity: '13.00', rate: '100.00', amount: '1300.00' },
  ],
  payments: [{ amount: '20100.00', paid_at: '2026-12-02T09:15:00', method: 'mpesa', reference: 'SLK4ABC123' }],
  charges: '20300.00', balance_bf: '-200.00', total: '20100.00', paid: '20100.00', balance_due: '0.00',
}

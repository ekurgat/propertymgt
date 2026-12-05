import { describe, expect, it } from 'vitest'
import type { ArrearsRow } from '../../api/types'
import { arrearsTotals } from './arrears'

const row = (status: ArrearsRow['tenancy_status'], buckets: [string, string, string, string], deposit: string): ArrearsRow => ({
  tenancy_id: 1, tenant_id: 1, tenant_name: 'T', account_number: 'A1', tenancy_status: status, unit_id: 1, unit_label: 'U', property_id: 1,
  property_name: 'P', balance: '0.00', days_0_30: buckets[0], days_31_60: buckets[1], days_61_90: buckets[2], days_90_plus: buckets[3],
  deposit_outstanding: deposit,
})

describe('arrearsTotals', () => {
  it('splits active and moved-out arrears and totals deposits apart, exactly in cents', () => {
    const t = arrearsTotals([
      row('active', ['0.10', '0.20', '0.00', '13000.00'], '5000.00'),
      row('active', ['9300.05', '0.00', '0.00', '0.00'], '0.00'),
      row('ended', ['0.00', '0.00', '0.00', '10000.00'], '2500.50'),
    ])
    expect(t).toEqual({ active: '22300.35', movedOut: '10000.00', deposits: '7500.50', activeCount: 2, movedOutCount: 1 })
  })
})

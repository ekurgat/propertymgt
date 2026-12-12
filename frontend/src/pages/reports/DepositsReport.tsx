import { Group, SegmentedControl, SimpleGrid, Stack } from '@mantine/core'
import { IconPigMoney } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { DepositRow, RegisterStatus } from '../../api/types'
import { formatKsh, fromCents, toCents } from '../../format'
import { DataTable, EmptyState, Money, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { ReportActions, ReportBody, TableSearch } from './shared'
import { matches, pct, reportPath, sumCents } from './paths'

const columns: DataColumn<DepositRow>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => (
      <Group gap={6} wrap="nowrap">
        <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>
        {r.status === 'ended' && <StatusBadge status="ended" label="Moved out" />}
      </Group>
    ),
  },
  { key: 'account', label: 'Account', render: (r) => r.account_number },
  { key: 'unit', label: 'Unit', render: (r) => r.unit_label },
  { key: 'property', label: 'Property', hideOnMobile: true, render: (r) => r.property_name },
  { key: 'required', label: 'Required', numeric: true, render: (r) => <Money value={r.deposit_required} bare /> },
  { key: 'paid', label: 'Paid', numeric: true, render: (r) => <Money value={r.deposit_paid} bare /> },
  { key: 'outstanding', label: 'Unpaid', numeric: true, render: (r) => <Money value={r.deposit_outstanding} kind="arrears" bare /> },
  { key: 'applied', label: 'Applied', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.deposit_applied} bare /> },
  { key: 'refunded', label: 'Refunded', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.deposit_refunded} bare /> },
  { key: 'held', label: 'Held', numeric: true, render: (r) => <Money value={r.deposit_held} bare /> },
]

export function DepositsReport({ propertyId }: { propertyId: string | null }) {
  const [status, setStatus] = useState<RegisterStatus>('all')
  const path = reportPath('/reports/deposits', { status, property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'deposits', { status, propertyId }], queryFn: () => api<DepositRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const [q, setQ] = useState('')
  const shown = rows.filter((r) => matches(q, r.tenant_name, r.account_number, r.unit_label, r.property_name))
  const required = sumCents(rows, (r) => r.deposit_required)
  const paid = sumCents(rows, (r) => r.deposit_paid)
  const unpaid = rows.filter((r) => toCents(r.deposit_outstanding) > 0)
  const covered = pct(toCents(paid), toCents(required))
  return (
    <Stack gap="md">
      {rows.length > 0 && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <StatCard label="Held now" value={<Money value={sumCents(rows, (r) => r.deposit_held)} />} hint="Paid, less applied to final bills and refunded" />
          <StatCard
            label="Paid of required"
            value={<Money value={paid} />}
            progress={covered !== null ? { value: Math.min(100, covered), color: 'brand', label: `${covered}% of required deposits paid` } : undefined}
            hint={`Of ${formatKsh(required)} required${covered !== null ? ` (${covered}%)` : ''}`}
          />
          <StatCard
            label="Unpaid"
            value={<Money value={sumCents(rows, (r) => r.deposit_outstanding)} />}
            tone={unpaid.length ? 'debit' : 'default'}
            hint={unpaid.length ? `Still due from ${plural(unpaid.length, 'tenant')}` : 'Every deposit is paid'}
          />
          <StatCard label="Applied and refunded" value={<Money value={fromCents(rows.reduce((t, r) => t + toCents(r.deposit_applied) + toCents(r.deposit_refunded), 0))} />} hint={`Applied ${formatKsh(sumCents(rows, (r) => r.deposit_applied))}, refunded ${formatKsh(sumCents(rows, (r) => r.deposit_refunded))}`} />
        </SimpleGrid>
      )}
    <SectionCard
      flush
      title="Security deposits"
      description={
        rows.length
          ? `Required ${formatKsh(sumCents(rows, (r) => r.deposit_required))}, paid ${formatKsh(sumCents(rows, (r) => r.deposit_paid))}, unpaid ${formatKsh(sumCents(rows, (r) => r.deposit_outstanding))}, held ${formatKsh(sumCents(rows, (r) => r.deposit_held))}.`
          : 'Deposits required, paid, applied to final bills, refunded and still held.'
      }
      actions={<ReportActions path={path} title="Security deposits" />}
    >
      <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
        <TableSearch value={q} onChange={setQ} label="Filter deposits" placeholder="Tenant, account or unit" />
        <SegmentedControl
          size="xs"
          aria-label="Tenancy status"
          value={status}
          onChange={(v) => setStatus(v as RegisterStatus)}
          data={[
            { value: 'all', label: 'All' },
            { value: 'active', label: 'Active' },
            { value: 'ended', label: 'Moved out' },
          ]}
        />
      </Group>
      <ReportBody query={query} cols={7} empty={<EmptyState icon={<IconPigMoney size={20} stroke={1.75} />} title="No deposits" description="No tenancy with a deposit matches this status." />}>
        {() =>
          shown.length ? <DataTable caption="Security deposits" minWidth={900} nowrap rows={shown} rowKey={(x) => x.tenancy_id} columns={columns} /> : <EmptyState title="No matching deposits" description="Clear the search to see every deposit." />
        }
      </ReportBody>
    </SectionCard>
    </Stack>
  )
}

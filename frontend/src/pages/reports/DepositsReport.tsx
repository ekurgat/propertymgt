import { Group, SegmentedControl, Stack, Text } from '@mantine/core'
import { IconPigMoney } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { DepositRow, RegisterStatus } from '../../api/types'
import { formatKsh } from '../../format'
import { DataTable, EmptyState, Money, RowKey, SectionCard, StatusBadge, type DataColumn } from '../../ui'
import { ReportActions, ReportBody } from './shared'
import { reportPath, sumCents } from './paths'

const columns: DataColumn<DepositRow>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => (
      <Stack gap={0} align="flex-start">
        <Group gap={6} wrap="nowrap">
          <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>
          {r.status === 'ended' && <StatusBadge status="ended" label="Moved out" />}
        </Group>
        <Text size="xs" c="dimmed">
          {r.account_number} · {r.unit_label}, {r.property_name}
        </Text>
      </Stack>
    ),
  },
  { key: 'required', label: 'Required', numeric: true, render: (r) => <Money value={r.deposit_required} /> },
  { key: 'paid', label: 'Paid', numeric: true, render: (r) => <Money value={r.deposit_paid} /> },
  { key: 'outstanding', label: 'Unpaid', numeric: true, render: (r) => <Money value={r.deposit_outstanding} kind="arrears" /> },
  { key: 'applied', label: 'Applied', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.deposit_applied} /> },
  { key: 'refunded', label: 'Refunded', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.deposit_refunded} /> },
  { key: 'held', label: 'Held', numeric: true, render: (r) => <Money value={r.deposit_held} /> },
]

export function DepositsReport() {
  const [status, setStatus] = useState<RegisterStatus>('all')
  const path = reportPath('/reports/deposits', { status })
  const query = useQuery({ queryKey: ['reports', 'deposits', { status }], queryFn: () => api<DepositRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  return (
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
      <Group className="tenms-section-head" gap="sm" px="md" py="xs">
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
        {(r) => <DataTable caption="Security deposits" minWidth={900} rows={r} rowKey={(x) => x.tenancy_id} columns={columns} />}
      </ReportBody>
    </SectionCard>
  )
}

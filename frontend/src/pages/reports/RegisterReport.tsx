import { Group, SegmentedControl, Stack, Text } from '@mantine/core'
import { IconUsers } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { RegisterStatus, TenantRegisterRow } from '../../api/types'
import { formatDate } from '../../dates'
import { formatKsh } from '../../format'
import { Dash, DataTable, EmptyState, Money, RowKey, SectionCard, StatusBadge, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { ReportActions, ReportBody } from './shared'
import { reportPath, sumCents } from './paths'

const columns: DataColumn<TenantRegisterRow>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => (
      <Stack gap={0} align="flex-start">
        <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>
        <Text size="xs" c="dimmed">
          {[r.phone, r.email].filter(Boolean).join(' · ') || 'No contact details'}
        </Text>
      </Stack>
    ),
  },
  { key: 'unit', label: 'Unit', render: (r) => (r.unit_label ? `${r.unit_label}, ${r.property_name}` : <Dash />) },
  { key: 'account', label: 'Account', render: (r) => r.account_number ?? <Dash /> },
  { key: 'id', label: 'ID number', hideOnMobile: true, render: (r) => r.id_number ?? <Dash /> },
  {
    key: 'dates',
    label: 'Tenancy',
    hideOnMobile: true,
    render: (r) => (r.start_date ? `${formatDate(r.start_date)} – ${r.end_date ? formatDate(r.end_date) : 'now'}` : <Dash />),
  },
  { key: 'rent', label: 'Rent', numeric: true, render: (r) => (r.monthly_rent ? <Money value={r.monthly_rent} /> : <Dash />) },
  { key: 'deposit', label: 'Deposit', numeric: true, hideOnMobile: true, render: (r) => (r.deposit_amount ? <Money value={r.deposit_amount} /> : <Dash />) },
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" /> },
]

export function RegisterReport() {
  const [status, setStatus] = useState<RegisterStatus>('active')
  const path = reportPath('/reports/tenant-register', { status })
  const query = useQuery({ queryKey: ['reports', 'tenant-register', { status }], queryFn: () => api<TenantRegisterRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  return (
    <SectionCard
      flush
      title="Tenant register"
      description={
        rows.length
          ? `${plural(rows.length, 'row')}: monthly rent ${formatKsh(sumCents(rows, (r) => r.monthly_rent))}, balance ${formatKsh(sumCents(rows, (r) => r.balance))}.`
          : 'Every tenant with their unit, contacts, rent and balance.'
      }
      actions={<ReportActions path={path} title="Tenant register" />}
    >
      <Group className="tenms-section-head" gap="sm" px="md" py="xs">
        <SegmentedControl
          size="xs"
          aria-label="Tenancy status"
          value={status}
          onChange={(v) => setStatus(v as RegisterStatus)}
          data={[
            { value: 'active', label: 'Active' },
            { value: 'ended', label: 'Moved out' },
            { value: 'all', label: 'All' },
          ]}
        />
      </Group>
      <ReportBody query={query} cols={7} empty={<EmptyState icon={<IconUsers size={20} stroke={1.75} />} title="No tenants" description="No tenancies match this status." />}>
        {(r) => <DataTable caption="Tenant register" minWidth={1080} rows={r} rowKey={(x) => `${x.tenant_id}-${x.tenancy_id ?? 'none'}`} columns={columns} />}
      </ReportBody>
    </SectionCard>
  )
}

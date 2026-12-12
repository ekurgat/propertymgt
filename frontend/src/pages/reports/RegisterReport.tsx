import { Group, SegmentedControl, SimpleGrid, Stack } from '@mantine/core'
import { IconUsers } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { RegisterStatus, TenantRegisterRow } from '../../api/types'
import { formatDate } from '../../dates'
import { formatKsh, toCents } from '../../format'
import { Dash, DataTable, EmptyState, Money, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { ReportActions, ReportBody, TableSearch } from './shared'
import { matches, reportPath, sumCents } from './paths'

const columns: DataColumn<TenantRegisterRow>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>,
  },
  { key: 'phone', label: 'Phone', render: (r) => r.phone ?? <Dash /> },
  { key: 'email', label: 'Email', render: (r) => r.email ?? <Dash /> },
  { key: 'unit', label: 'Unit', render: (r) => (r.unit_label ? `${r.unit_label}, ${r.property_name}` : <Dash />) },
  { key: 'account', label: 'Account', render: (r) => r.account_number ?? <Dash /> },
  { key: 'id', label: 'ID number', hideOnMobile: true, render: (r) => r.id_number ?? <Dash /> },
  {
    key: 'dates',
    label: 'Since',
    hideOnMobile: true,
    render: (r) => (r.start_date ? `${formatDate(r.start_date)}${r.end_date ? ` – ${formatDate(r.end_date)}` : ''}` : <Dash />),
  },
  { key: 'rent', label: 'Rent', numeric: true, render: (r) => (r.monthly_rent ? <Money value={r.monthly_rent} bare /> : <Dash />) },
  { key: 'deposit', label: 'Deposit', numeric: true, hideOnMobile: true, render: (r) => (r.deposit_amount ? <Money value={r.deposit_amount} bare /> : <Dash />) },
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" bare /> },
]

export function RegisterReport({ propertyId }: { propertyId: string | null }) {
  const [status, setStatus] = useState<RegisterStatus>('active')
  const path = reportPath('/reports/tenant-register', { status, property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'tenant-register', { status, propertyId }], queryFn: () => api<TenantRegisterRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const [q, setQ] = useState('')
  const shown = rows.filter((r) => matches(q, r.tenant_name, r.phone, r.email, r.account_number, r.id_number, r.unit_label, r.property_name))
  const owing = rows.filter((r) => toCents(r.balance) > 0)
  const active = rows.filter((r) => r.status === 'active').length
  const ended = rows.filter((r) => r.status === 'ended').length
  return (
    <Stack gap="md">
      {rows.length > 0 && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <StatCard label="Tenants" value={rows.length} hint={[active && `${active} active`, ended && `${ended} moved out`, rows.length - active - ended && `${rows.length - active - ended} without a tenancy`].filter(Boolean).join(', ')} />
          <StatCard label="Monthly rent" value={<Money value={sumCents(rows, (r) => r.monthly_rent)} />} hint="Rent of the tenancies listed" />
          <StatCard
            label="Balance owed"
            value={<Money value={sumCents(owing, (r) => r.balance)} />}
            tone={owing.length ? 'debit' : 'default'}
            hint={owing.length ? `Owed by ${plural(owing.length, 'tenant')}` : 'Nobody listed owes'}
          />
          <StatCard label="Paid up" value={rows.length - owing.length} hint={`Of ${plural(rows.length, 'tenant')}, with nothing owing`} />
        </SimpleGrid>
      )}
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
      <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
        <TableSearch value={q} onChange={setQ} label="Filter tenants" placeholder="Name, phone, account or unit" />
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
        {() =>
          shown.length ? <DataTable caption="Tenant register" minWidth={1080} nowrap rows={shown} rowKey={(x) => `${x.tenant_id}-${x.tenancy_id ?? 'none'}`} columns={columns} /> : <EmptyState title="No matching tenants" description="Clear the search to see everyone." />
        }
      </ReportBody>
    </SectionCard>
    </Stack>
  )
}

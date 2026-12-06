import { Group, Select, Stack, Text } from '@mantine/core'
import { IconBuildingCommunity } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { Property, RentRollRow } from '../../api/types'
import { formatKsh } from '../../format'
import { unitTypeLabel } from '../../lib'
import { Dash, DataTable, EmptyState, Money, RowKey, SectionCard, StatusBadge, type DataColumn } from '../../ui'
import { ReportActions, ReportBody } from './shared'
import { reportPath, sumCents } from './paths'

const columns: DataColumn<RentRollRow>[] = [
  {
    key: 'unit',
    label: 'Unit',
    render: (r) => (
      <Stack gap={0} align="flex-start">
        <RowKey to={`/properties/${r.property_id}`}>{r.unit_label}</RowKey>
        <Text size="xs" c="dimmed">
          {r.property_name} · {unitTypeLabel(r.unit_type)}
        </Text>
      </Stack>
    ),
  },
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) =>
      r.occupied && r.tenant_name ? (
        <Stack gap={0} align="flex-start">
          {r.tenant_id ? <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey> : r.tenant_name}
          {r.account_number && (
            <Text size="xs" c="dimmed">
              {r.account_number}
            </Text>
          )}
        </Stack>
      ) : (
        <StatusBadge status="vacant" />
      ),
  },
  { key: 'rent', label: 'Rent', numeric: true, render: (r) => (r.occupied ? <Money value={r.monthly_rent} /> : <Dash />) },
  { key: 'charges', label: 'Other charges', numeric: true, hideOnMobile: true, render: (r) => (r.occupied ? <Money value={r.recurring_charges} /> : <Dash />) },
  { key: 'expected', label: 'Expected / month', numeric: true, render: (r) => (r.occupied ? <Money value={r.expected_monthly} /> : <Dash />) },
  { key: 'asking', label: 'Asking rent', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.default_rent} /> },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" /> },
]

export function RentRollReport() {
  const [propertyId, setPropertyId] = useState<string | null>(null)
  const properties = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })
  const path = reportPath('/reports/rent-roll', { property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'rent-roll', { propertyId }], queryFn: () => api<RentRollRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const occupied = rows.filter((r) => r.occupied)
  const vacant = rows.filter((r) => !r.occupied)
  return (
    <SectionCard
      flush
      title="Rent roll"
      description={
        rows.length
          ? `${occupied.length} of ${rows.length} units let. Expected ${formatKsh(sumCents(rows, (r) => r.expected_monthly))} a month (rent ${formatKsh(sumCents(rows, (r) => r.monthly_rent))}); balance ${formatKsh(sumCents(rows, (r) => r.balance))}. Vacant potential ${formatKsh(sumCents(vacant, (r) => r.default_rent))}.`
          : 'Every active unit with its tenant, rent, recurring charges and balance.'
      }
      actions={<ReportActions path={path} title="Rent roll" />}
    >
      <Group className="tenms-section-head" gap="sm" px="md" py="xs">
        <Select
          size="xs"
          aria-label="Property"
          placeholder="All properties"
          clearable
          value={propertyId}
          onChange={setPropertyId}
          data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
          w={220}
        />
      </Group>
      <ReportBody query={query} cols={6} empty={<EmptyState icon={<IconBuildingCommunity size={20} stroke={1.75} />} title="No units" description="Add units to a property to build the rent roll." />}>
        {(r) => <DataTable caption="Rent roll" minWidth={960} rows={r} rowKey={(x) => x.unit_id} columns={columns} />}
      </ReportBody>
    </SectionCard>
  )
}

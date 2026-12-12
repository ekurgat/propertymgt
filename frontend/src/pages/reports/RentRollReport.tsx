import { Group, SegmentedControl, SimpleGrid, Stack } from '@mantine/core'
import { IconBuildingCommunity } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { RentRollRow } from '../../api/types'
import { formatKsh, toCents } from '../../format'
import { unitTypeLabel } from '../../lib'
import { Dash, DataTable, EmptyState, Money, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { ReportActions, ReportBody, TableSearch } from './shared'
import { matches, pct, reportPath, sumCents } from './paths'

const columns: DataColumn<RentRollRow>[] = [
  {
    key: 'unit',
    label: 'Unit',
    render: (r) => <RowKey to={`/properties/${r.property_id}`}>{r.unit_label}</RowKey>,
  },
  { key: 'property', label: 'Property', render: (r) => r.property_name },
  { key: 'type', label: 'Type', hideOnMobile: true, render: (r) => unitTypeLabel(r.unit_type) },
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) =>
      r.occupied && r.tenant_name ? (
        r.tenant_id ? (
          <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>
        ) : (
          r.tenant_name
        )
      ) : (
        <StatusBadge status="vacant" />
      ),
  },
  { key: 'account', label: 'Account', render: (r) => (r.occupied && r.account_number ? r.account_number : <Dash />) },
  { key: 'rent', label: 'Rent', numeric: true, render: (r) => (r.occupied ? <Money value={r.monthly_rent} bare /> : <Dash />) },
  { key: 'charges', label: 'Other charges', numeric: true, hideOnMobile: true, render: (r) => (r.occupied ? <Money value={r.recurring_charges} bare /> : <Dash />) },
  { key: 'expected', label: 'Expected / month', numeric: true, render: (r) => (r.occupied ? <Money value={r.expected_monthly} bare /> : <Dash />) },
  { key: 'asking', label: 'Asking rent', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.default_rent} bare /> },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" bare /> },
]

export function RentRollReport({ propertyId }: { propertyId: string | null }) {
  const path = reportPath('/reports/rent-roll', { property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'rent-roll', { propertyId }], queryFn: () => api<RentRollRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const occupied = rows.filter((r) => r.occupied)
  const vacant = rows.filter((r) => !r.occupied)
  const [q, setQ] = useState('')
  const [which, setWhich] = useState<'all' | 'let' | 'vacant'>('all')
  const shown = rows.filter((r) => (which === 'all' || (which === 'let') === r.occupied) && matches(q, r.unit_label, r.property_name, r.tenant_name, r.account_number))
  const let_ = pct(occupied.length, rows.length)
  const owing = rows.filter((r) => toCents(r.balance) > 0)
  return (
    <Stack gap="md">
      {rows.length > 0 && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <StatCard
            label="Units let"
            value={`${occupied.length} of ${rows.length}`}
            progress={let_ !== null ? { value: let_, label: `${let_}% of units let` } : undefined}
            hint={vacant.length ? `${plural(vacant.length, 'unit')} vacant` : 'Fully let'}
          />
          <StatCard label="Expected a month" value={<Money value={sumCents(rows, (r) => r.expected_monthly)} />} tone="credit" hint={`Rent ${formatKsh(sumCents(rows, (r) => r.monthly_rent))} plus ${formatKsh(sumCents(rows, (r) => r.recurring_charges))} other charges`} />
          <StatCard label="Vacant potential" value={<Money value={sumCents(vacant, (r) => r.default_rent)} />} hint={vacant.length ? `Asking rent of ${plural(vacant.length, 'vacant unit')}, a month` : 'No vacant units'} />
          <StatCard
            label="Balance owed"
            value={<Money value={sumCents(owing, (r) => r.balance)} />}
            tone={owing.length ? 'debit' : 'default'}
            hint={owing.length ? `Across ${plural(owing.length, 'unit')}` : 'Every let unit is paid up'}
          />
        </SimpleGrid>
      )}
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
      {rows.length > 0 && (
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
          <TableSearch value={q} onChange={setQ} label="Filter units" placeholder="Unit, tenant or account" />
          <SegmentedControl
            size="xs"
            aria-label="Units"
            value={which}
            onChange={(v) => setWhich(v as typeof which)}
            data={[
              { value: 'all', label: 'All' },
              { value: 'let', label: 'Let' },
              { value: 'vacant', label: 'Vacant' },
            ]}
          />
        </Group>
      )}
      <ReportBody query={query} cols={6} empty={<EmptyState icon={<IconBuildingCommunity size={20} stroke={1.75} />} title="No units" description="Add units to a property to build the rent roll." />}>
        {() =>
          shown.length ? <DataTable caption="Rent roll" minWidth={960} nowrap rows={shown} rowKey={(x) => x.unit_id} columns={columns} /> : <EmptyState title="No matching units" description="Clear the filter to see every unit." />
        }
      </ReportBody>
    </SectionCard>
    </Stack>
  )
}

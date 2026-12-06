import { Button, Group, SimpleGrid, Stack, Tabs, Text } from '@mantine/core'
import { MonthPickerInput } from '@mantine/dates'
import { IconChartBar } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { ArrearsRow, CollectionsRow, OccupancyRow } from '../../api/types'
import { formatMonth, todayISO } from '../../dates'
import { formatKsh, toCents } from '../../format'
import { plural } from '../payments/payments'
import { arrearsTotals } from './arrears'
import { DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { DepositsReport } from './DepositsReport'
import { ExecutiveReport } from './ExecutiveReport'
import { MaintenanceReport } from './MaintenanceReport'
import { RegisterReport } from './RegisterReport'
import { RentRollReport } from './RentRollReport'
import { ReportActions, ReportBody } from './shared'
import { sumCents } from './paths'


const TABS = [
  { value: 'register', label: 'Tenant register' },
  { value: 'rent-roll', label: 'Rent roll' },
  { value: 'collections', label: 'Collections' },
  { value: 'arrears', label: 'Arrears' },
  { value: 'occupancy', label: 'Occupancy' },
  { value: 'deposits', label: 'Deposits' },
  { value: 'maintenance', label: 'Maintenance' },
  { value: 'executive', label: 'Executive summary' },
] as const
type ReportTab = (typeof TABS)[number]['value']
/** Arrears stays the landing tab: the dashboard links to it and it is the report staff open most. */
const DEFAULT_TAB: ReportTab = 'arrears'

const arrearsColumns: DataColumn<ArrearsRow>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => (
      <Stack gap={0} align="flex-start">
        <Group gap={6} wrap="nowrap">
          <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>
          {r.tenancy_status === 'ended' && <StatusBadge status="ended" label="Moved out" />}
        </Group>
        <Text size="xs" c="dimmed">
          {r.account_number} · {r.unit_label}, {r.property_name}
        </Text>
      </Stack>
    ),
  },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" /> },
  { key: 'd0', label: '0–30 days', numeric: true, render: (r) => <Money value={r.days_0_30} /> },
  { key: 'd31', label: '31–60 days', numeric: true, render: (r) => <Money value={r.days_31_60} /> },
  { key: 'd61', label: '61–90 days', numeric: true, render: (r) => <Money value={r.days_61_90} /> },
  { key: 'd90', label: 'Over 90 days', numeric: true, render: (r) => <Money value={r.days_90_plus} kind="arrears" /> },
  { key: 'deposit', label: 'Deposit unpaid', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.deposit_outstanding} /> },
]

function ArrearsReport() {
  const query = useQuery({ queryKey: ['reports', 'arrears'], queryFn: () => api<ArrearsRow[]>('/reports/arrears') })
  const t = query.data && arrearsTotals(query.data)
  return (
    <Stack gap="md">
      {t && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }} spacing="sm">
          <StatCard
            label="Active tenancies"
            value={<Money value={t.active} />}
            tone={toCents(t.active) > 0 ? 'debit' : 'default'}
            hint={`Unpaid charges of ${plural(t.activeCount, 'current tenant')}, deposits excluded`}
          />
          <StatCard label="Moved out" value={<Money value={t.movedOut} />} hint={`Left owed by ${plural(t.movedOutCount, 'former tenant')}, deposits excluded`} />
          <StatCard label="Deposits unpaid" value={<Money value={t.deposits} />} hint="Deposits billed but not yet covered by payments" />
        </SimpleGrid>
      )}
      <SectionCard
        flush
        title="Arrears"
        description="Tenancies that owe money, aged by the date of the unpaid charge. Payments clear the oldest charges first; unpaid deposits are shown apart."
        actions={<ReportActions path="/reports/arrears" title="Arrears and ageing" />}
      >
        <ReportBody query={query} cols={6} empty={<EmptyState icon={<IconChartBar size={20} stroke={1.75} />} title="No arrears" description="Every tenancy is paid up." />}>
          {(r) => <DataTable caption="Arrears" minWidth={920} rows={r} rowKey={(x) => x.tenancy_id} columns={arrearsColumns} />}
        </ReportBody>
      </SectionCard>
    </Stack>
  )
}

const collectionsColumns: DataColumn<CollectionsRow>[] = [
  { key: 'month', label: 'Month', render: (r) => <RowKey>{formatMonth(r.month)}</RowKey> },
  { key: 'property', label: 'Property', render: (r) => r.property_name },
  { key: 'billed', label: 'Billed', numeric: true, render: (r) => <Money value={r.billed} /> },
  { key: 'collected', label: 'Collected', numeric: true, render: (r) => <Money value={r.collected} /> },
]

function CollectionsReport() {
  const thisMonth = dayjs(todayISO()).startOf('month')
  const [from, setFrom] = useState<string | null>(thisMonth.subtract(5, 'month').format('YYYY-MM-DD'))
  const [to, setTo] = useState<string | null>(thisMonth.format('YYYY-MM-DD'))
  const params = new URLSearchParams()
  if (from) params.set('from', from)
  if (to) params.set('to', to)
  const path = `/reports/collections${params.toString() ? `?${params}` : ''}`
  const query = useQuery({ queryKey: ['reports', 'collections', { from, to }], queryFn: () => api<CollectionsRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  return (
    <SectionCard
      flush
      title="Collections"
      description={
        rows.length
          ? `Billed ${formatKsh(sumCents(rows, (r) => r.billed))}, collected ${formatKsh(sumCents(rows, (r) => r.collected))}. Billed counts new charges by invoice month, deposits excluded.`
          : 'Billed and collected per property and month.'
      }
      actions={<ReportActions path={path} title="Rent collection" />}
    >
      <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
        <MonthPickerInput size="xs" label="From" valueFormat="MMM YYYY" value={from} onChange={setFrom} maxDate={to ?? undefined} clearable w={160} />
        <MonthPickerInput size="xs" label="To" valueFormat="MMM YYYY" value={to} onChange={setTo} minDate={from ?? undefined} clearable w={160} />
      </Group>
      <ReportBody query={query} cols={4} empty={<EmptyState title="Nothing billed or collected" description="Pick a different range of months." />}>
        {(r) => <DataTable caption="Collections" minWidth={640} rows={r} rowKey={(x) => `${x.month}-${x.property_id}`} columns={collectionsColumns} />}
      </ReportBody>
    </SectionCard>
  )
}

const occupancyColumns: DataColumn<OccupancyRow>[] = [
  { key: 'property', label: 'Property', render: (r) => <RowKey to={`/properties/${r.property_id}`}>{r.property_name}</RowKey> },
  { key: 'units', label: 'Units', numeric: true, render: (r) => r.total_units },
  { key: 'occupied', label: 'Occupied', numeric: true, render: (r) => r.occupied },
  { key: 'vacant', label: 'Vacant', numeric: true, render: (r) => r.vacant },
  { key: 'rate', label: 'Occupancy', numeric: true, render: (r) => `${r.occupancy_rate}%` },
]

function OccupancyReport() {
  const query = useQuery({ queryKey: ['reports', 'occupancy'], queryFn: () => api<OccupancyRow[]>('/reports/occupancy') })
  const rows = query.data ?? []
  const occupied = rows.reduce((s, r) => s + r.occupied, 0)
  const total = rows.reduce((s, r) => s + r.total_units, 0)
  return (
    <SectionCard
      flush
      title="Occupancy"
      description={rows.length ? `${occupied} of ${total} active units let across ${plural(rows.length, 'property', 'properties')}.` : 'Let and vacant units per active property.'}
      actions={<ReportActions path="/reports/occupancy" title="Occupancy and vacancy" />}
    >
      <ReportBody
        query={query}
        cols={5}
        empty={
          <EmptyState
            title="No properties yet"
            description="Add a property and its units to see occupancy."
            action={
              <Button component={Link} to="/properties" variant="default">
                Properties
              </Button>
            }
          />
        }
      >
        {(r) => <DataTable caption="Occupancy" minWidth={560} rows={r} rowKey={(x) => x.property_id} columns={occupancyColumns} />}
      </ReportBody>
    </SectionCard>
  )
}

export function ReportsPage() {
  const [params, setParams] = useSearchParams()
  const requested = params.get('tab')
  const tab: ReportTab = TABS.find((t) => t.value === requested)?.value ?? DEFAULT_TAB
  return (
    <>
      <PageHeader title="Reports" description="Company-wide reports. Each one previews as a PDF with the filters you set, and most download as CSV." />
      <Tabs value={tab} onChange={(v) => setParams({ tab: v ?? DEFAULT_TAB }, { replace: true })} keepMounted={false}>
        <Tabs.List mb="sm">
          {TABS.map((t) => (
            <Tabs.Tab key={t.value} value={t.value}>
              {t.label}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        <Tabs.Panel value="register">
          <RegisterReport />
        </Tabs.Panel>
        <Tabs.Panel value="rent-roll">
          <RentRollReport />
        </Tabs.Panel>
        <Tabs.Panel value="collections">
          <CollectionsReport />
        </Tabs.Panel>
        <Tabs.Panel value="arrears">
          <ArrearsReport />
        </Tabs.Panel>
        <Tabs.Panel value="occupancy">
          <OccupancyReport />
        </Tabs.Panel>
        <Tabs.Panel value="deposits">
          <DepositsReport />
        </Tabs.Panel>
        <Tabs.Panel value="maintenance">
          <MaintenanceReport />
        </Tabs.Panel>
        <Tabs.Panel value="executive">
          <ExecutiveReport />
        </Tabs.Panel>
      </Tabs>
    </>
  )
}
